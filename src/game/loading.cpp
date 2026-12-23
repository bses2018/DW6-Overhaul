// Fast loading and load-time measurement (docs/re/sm5mod_review.md section 3, "F1"/"F3"; docs/re/loading.md).
//
// The archive loader FUN_00402270 reads an uncompressed entry (zsize 0: every mods\ override is served that way,
// loose_files.cpp) in 1 MB chunks and, after EVERY chunk, the last one included, calls Sleep:
//   0x4024F0  Sleep(1)   if [0x75C5B8] != 0
//   0x4024FD  Sleep(50)  else if byte [0x75C40C] == 0 (0x75C40C is 1 only inside the battle setup FUN_00406700)
//   0x402501  Sleep(0)   else
// all through the one `call [Sleep]` at 0x402503 (return address 0x402509). [Loading] fast_loading=1 makes that
// call Sleep(0): the loader still yields, without the pause. The decision is made per call, so the setting applies
// at once. The other Sleep(1) SM5MOD changes (0x4010A3, a main-thread wait loop) is left as it is.
//
// Measurement: the exe's Sleep and WaitForSingleObject imports are hooked (after framerate.cpp's, which then run
// inside these). Every main-thread WaitForSingleObject of 250 ms or more is logged with the loader sleeps made
// during it (by kind, and whether they were skipped), so a load can be timed with the setting on and off.
//
// Windows 11 timer throttling: with the setting on at start, the process opts out of ignoring its timer resolution
// while minimised or covered (SetProcessInformation, ProcessPowerThrottling, IGNORE_TIMER_RESOLUTION), so the
// 1 ms timer the gamepad thread requests keeps applying.
#include <intrin.h>
#include <windows.h>

#include <cstdint>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

#pragma intrinsic(_ReturnAddress)

namespace dw6::game {
namespace {

constexpr uintptr_t kLoaderSleepRet = 0x402509;

using PFN_Sleep = VOID(WINAPI*)(DWORD);
using PFN_WaitForSingleObject = DWORD(WINAPI*)(HANDLE, DWORD);
PFN_Sleep o_Sleep = nullptr;
PFN_WaitForSingleObject o_Wait = nullptr;
DWORD g_main_tid = 0;
LARGE_INTEGER g_freq{};

// Loader sleeps since start, by requested length, and how many were made Sleep(0). Main-thread ones separately:
// a chunked read on the main thread is a hitch, not a loading-screen cost.
volatile LONG g_n50 = 0, g_n1 = 0, g_n0 = 0, g_skipped = 0, g_main = 0;

VOID WINAPI Hook_Sleep(DWORD ms) {
  if (reinterpret_cast<uintptr_t>(_ReturnAddress()) == kLoaderSleepRet) {
    InterlockedIncrement(ms >= 50 ? &g_n50 : ms != 0 ? &g_n1 : &g_n0);
    if (GetCurrentThreadId() == g_main_tid) InterlockedIncrement(&g_main);
    if (ms != 0 && config::Get().fast_loading) {
      InterlockedIncrement(&g_skipped);
      ms = 0;
    }
  }
  o_Sleep(ms);
}

DWORD WINAPI Hook_Wait(HANDLE h, DWORD ms) {
  if (GetCurrentThreadId() != g_main_tid) return o_Wait(h, ms);
  const auto caller = reinterpret_cast<uintptr_t>(_ReturnAddress());
  const LONG n50 = g_n50, n1 = g_n1, n0 = g_n0, skipped = g_skipped;
  LARGE_INTEGER t0, t1;
  QueryPerformanceCounter(&t0);
  const DWORD r = o_Wait(h, ms);
  QueryPerformanceCounter(&t1);
  const double s = static_cast<double>(t1.QuadPart - t0.QuadPart) / static_cast<double>(g_freq.QuadPart);
  if (s >= 0.25) {
    const LONG d50 = g_n50 - n50, d1 = g_n1 - n1, d0 = g_n0 - n0, dsk = g_skipped - skipped;
    LOG("loading: main thread waited %.2f s (caller 0x%08X); loader chunk sleeps meanwhile: %ld x 50 ms, %ld x 1 ms, "
        "%ld x 0 ms; %ld made 0 ms (fast_loading=%u; at most %.2f s saved)",
        s, static_cast<unsigned>(caller), d50, d1, d0, dsk, config::Get().fast_loading,
        (d50 * 50.0 + d1 * 1.0) / 1000.0);
  }
  return r;
}

void OptOutTimerThrottling() {
  using PFN_SetProcessInformation = BOOL(WINAPI*)(HANDLE, PROCESS_INFORMATION_CLASS, LPVOID, DWORD);
  const auto set = reinterpret_cast<PFN_SetProcessInformation>(
      GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "SetProcessInformation"));
  PROCESS_POWER_THROTTLING_STATE st{};
  st.Version = PROCESS_POWER_THROTTLING_CURRENT_VERSION;
  st.ControlMask = PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION;
  st.StateMask = 0;  // controlled, and off: the timer resolution is honoured
  const bool ok = set && set(GetCurrentProcess(), ProcessPowerThrottling, &st, sizeof(st));
  LOG("loading: Windows timer-resolution throttling %s", ok ? "opted out" : "opt-out not available (Windows 10)");
}

}  // namespace

void InstallLoadingPatches() {
  g_main_tid = GetCurrentThreadId();  // DllMain: dinput8 is loaded by the main thread at start
  QueryPerformanceFrequency(&g_freq);
  HMODULE exe = GetModuleHandleW(nullptr);
  const bool sleep_ok = hooks::PatchIat(exe, "kernel32.dll", "Sleep", reinterpret_cast<void*>(&Hook_Sleep),
                                        reinterpret_cast<void**>(&o_Sleep));
  const bool wait_ok = hooks::PatchIat(exe, "kernel32.dll", "WaitForSingleObject", reinterpret_cast<void*>(&Hook_Wait),
                                       reinterpret_cast<void**>(&o_Wait));
  if (config::Get().fast_loading) OptOutTimerThrottling();
  LOG("loading: fast_loading=%u ([Loading]; 1 = the archive loader does not pause after each 1 MB read)%s%s",
      config::Get().fast_loading, sleep_ok ? "" : " - Sleep hook failed, no effect",
      wait_ok ? "" : " - no load timing (WaitForSingleObject hook failed)");
}

}  // namespace dw6::game
