// High refresh rate ([Display] high_refresh, match the display by default; docs/re/framerate.md
// sections 5, 7 and 11): in live battle the game's simulation keeps its 60 Hz
// tick and rendering runs at the display's rate; frame_interp.cpp blends the
// state the renderer reads between the last two ticks. Everywhere else (menus,
// preparation and pause screens, loading, movies) the stock loop runs untouched.
//
// Main loop FUN_0040ce50, per iteration:
//   update  call [vtbl+0x10] -> FUN_0040cd60   returns to 0x40CEC9
//   limiter FUN_00612290(1), ESI = 0x755028     returns to 0x40CEDC
//   Present, message pump
//   pad poll FUN_00616a50                        returns to 0x40D1BD
//   render  call [vtbl+0x14]
// While active (decided at every pad poll: setting on, app state 0, battle
// scene sub-state 0):
//   - the limiter at that call site runs with doLimit = 0 (timer bookkeeping
//     only, no 1/60 s wait); the overhaul's Present limiter paces frames at
//     the resolved cap (HighRefreshPacing);
//   - an own QPC accumulator decides, at the pad poll, whether a 60 Hz tick
//     is due. Only then does the poll run (so a button edge is never
//     overwritten by a second poll before an update consumes it), and the
//     next update runs the owed ticks: 0x75504C (float ticks owed) is set to
//     that count, so below 60 fps FUN_0040b9b0 batches its usual catch-up
//     (hidden ticks, input re-polled between them) and game speed holds;
//   - otherwise the poll and the update are skipped and only render+Present
//     run.
// Other loops that call the limiter (loading, movies) are untouched.
// The legacy ini keys frame_decouple / frame_interp / fps_limit no longer
// switch any of this on.
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kLimiter = 0x00612290;
constexpr uintptr_t kPadPoll = 0x00616A50;
constexpr uintptr_t kUpdate = 0x0040CD60;
constexpr uintptr_t kRetAfterLimiter = 0x0040CEDC;

void* g_orig_limiter = nullptr;
void* g_orig_poll = nullptr;
void* g_orig_update = nullptr;

// Read by the thunks.
volatile uint8_t g_active = 0;
volatile uint8_t g_run_poll = 1;
volatile uint8_t g_tick_pending = 0;
volatile float g_ticks_owed = 0.f;  // written to 0x75504C before a tick
// The overhaul menu is open over live battle (overlay.cpp): the main loop's
// update is skipped, render and Present keep running (framerate.md 5.1: the
// render path tolerates frames without an update).
volatile uint8_t g_menu_pause = 0;

int64_t g_freq = 0, g_last = 0;
double g_acc = 0;

// ---- high refresh: mode, cap, proof counters ----
volatile uintptr_t g_app = 0;       // the app object (ECX of the main-loop update)
bool g_started_on = false;          // high_refresh was on when the game started (the blend hooks exist)
uint32_t g_mode_resolved = ~0u;     // the high_refresh value g_cap / g_cap_ok were resolved for
uint32_t g_vsync_resolved = ~0u;
bool g_cap_ok = false;
uint32_t g_cap = 0;                 // render frames per second while active
uint32_t g_display_hz = 0;
uint32_t g_loop_ticks = 0;          // ticks the update of this loop iteration executed
uint32_t g_w_ticks = 0, g_w_updates = 0, g_w_batches = 0, g_w_renders = 0, g_w_late = 0, g_w_owed = 0;
int64_t g_w_start = 0, g_w_longest = 0;

// 0 and 2..60 = off, 1 = match the display, 61.. = that many frames per second.
bool ModeOn(uint32_t mode) { return mode == 1 || mode > 60; }

// The render cap for `mode`. False when the mode cannot run (a 60 Hz display with "match the display").
bool ResolveCap(uint32_t mode, uint32_t vsync) {
  DEVMODEW dm{};
  dm.dmSize = sizeof(dm);
  g_display_hz = EnumDisplaySettingsW(nullptr, ENUM_CURRENT_SETTINGS, &dm) ? dm.dmDisplayFrequency : 0;
  if (mode > 60) {
    g_cap = mode;
    return true;
  }
  if (g_display_hz < 70) return false;
  // V-Sync off (G-Sync / FreeSync): stay 3 fps under the refresh rate so every frame lands inside
  // the variable-refresh range. V-Sync on: the refresh rate itself. Never uncapped: with the HDR
  // add-on the V-Sync setting does not pace anything (framerate.md 9.7).
  g_cap = vsync ? g_display_hz : g_display_hz - 3;
  return true;
}

void ReportHighRefresh(int64_t now) {
  const double secs = static_cast<double>(now - g_w_start) / static_cast<double>(g_freq);
  if (secs > 0.5 && g_w_renders) {
    char cap[48];
    std::snprintf(cap, sizeof(cap), "cap %u fps", static_cast<unsigned>(g_cap));
    LOG("pacing: high refresh: %.1f s in live battle: %u sim ticks executed (%.1f/s) in %u updates (%u catch-up "
        "batches, %u ticks owed), %u frames rendered (%.1f/s), %s; %u frames longer than 1.5x the target, longest "
        "%.2f ms",
        secs, g_w_ticks, g_w_ticks / secs, g_w_updates, g_w_batches, g_w_owed, g_w_renders, g_w_renders / secs, cap,
        g_w_late, 1000.0 * static_cast<double>(g_w_longest) / static_cast<double>(g_freq));
  }
  g_w_ticks = g_w_updates = g_w_batches = g_w_renders = g_w_late = g_w_owed = 0;
  g_w_longest = 0;
  g_w_start = now;
}

// Called at the main-loop pad poll. Decides whether this iteration carries a
// 60 Hz tick.
void __cdecl DecideTick() {
  pacing::Mark(pacing::kPhRender);  // the pump is done: input, then render, follow
  const auto& s = config::Get();
  const uint32_t mode = s.high_refresh;
  const uintptr_t app = g_app;
  bool want = g_started_on && ModeOn(mode) && InterpReady() && app != 0 &&
              *reinterpret_cast<const volatile int*>(app + 0x10) == 0 && InLiveBattle();
  if (want && (mode != g_mode_resolved || s.vsync != g_vsync_resolved)) {
    g_mode_resolved = mode;
    g_vsync_resolved = s.vsync;
    g_cap_ok = ResolveCap(mode, s.vsync);
    if (!g_cap_ok)
      LOG("framerate: high_refresh=1 (match the display) but the display runs at %u Hz - staying at the stock 60 fps",
          g_display_hz);
  }
  want = want && g_cap_ok;
  if (!g_freq) {
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    g_freq = f.QuadPart;
  }
  LARGE_INTEGER now;
  QueryPerformanceCounter(&now);
  if (want != (g_active != 0)) {
    if (g_active) ReportHighRefresh(now.QuadPart);
    g_active = want ? 1 : 0;
    g_acc = 0;
    g_last = 0;
    g_w_start = now.QuadPart;
    InterpReset();
    // The limiter kept adding to the game's tick accumulator while it ran without its wait: the
    // next update, whichever mode runs it, starts from none owed (framerate.md 1.2).
    *reinterpret_cast<volatile float*>(0x0075504C) = 0.f;
    g_ticks_owed = 1.f;
    g_tick_pending = 1;
    if (want)
      LOG("framerate: high refresh on (live battle): simulation 60 ticks/s, rendering capped at %u fps (setting %u, "
          "display %u Hz, V-Sync %u)",
          g_cap, mode, g_display_hz, s.vsync);
    else
      LOG("framerate: high refresh off (%s): stock 60 fps loop",
          ModeOn(mode) ? "not in live battle" : "setting");
  }
  if (!g_active) {
    g_run_poll = 1;
    g_tick_pending = 1;
    return;
  }
  ++g_w_renders;
  if (g_menu_pause) {  // no tick will run: draw the newest state, start afresh on resume
    InterpOnDecide(1.0);
    g_acc = 1.0;
    g_last = 0;
    g_run_poll = 1;
    return;
  }
  InterpOnDecide(g_acc);  // alpha for this iteration's render (framerate.md 7.9)
  if (g_last) {
    const int64_t d = now.QuadPart - g_last;
    g_acc += static_cast<double>(d) * 60.0 / static_cast<double>(g_freq);
    if (d > g_w_longest) g_w_longest = d;
    const uint32_t target = g_cap;
    if (target && d * static_cast<int64_t>(target) * 2 > g_freq * 3) ++g_w_late;
  } else {
    g_acc = 1.0;
  }
  g_last = now.QuadPart;
  if (g_acc > 4.0) g_acc = 1.0;  // long stall (loading): don't try to catch up
  if (g_acc >= 1.0) {
    const int owed = static_cast<int>(g_acc);  // 1..4 after the stall clamp
    g_acc -= owed;
    g_ticks_owed = static_cast<float>(owed);
    g_run_poll = 1;
    g_tick_pending = 1;
    g_w_owed += static_cast<uint32_t>(owed);
  } else {
    g_run_poll = 0;
  }
  if (now.QuadPart - g_w_start >= 10 * g_freq) ReportHighRefresh(now.QuadPart);
}

// After an update that ran while high refresh is active: the ticks it really executed.
// FUN_0040b9b0 leaves 0x755058 = 1 and the count in 0x755054 for a catch-up batch, else it ran
// one tick whatever was owed (FRAME SKIP nonzero or battle flags & 0x3E0: framerate.md 1.2, 8.1).
void __cdecl AfterTick() {
  uint32_t n = 1;
  if (*reinterpret_cast<volatile uint8_t*>(0x00755058) != 0) {
    const float f = *reinterpret_cast<volatile float*>(0x00755054);
    n = f >= 1.f && f < 64.f ? static_cast<uint32_t>(f) : 1;
  }
  g_loop_ticks = n;
  g_w_ticks += n;
  ++g_w_updates;
  if (n > 1) ++g_w_batches;
  g_tick_since_render = 1;
  InterpAfterUpdate(static_cast<float>(n));
}

// Frame-time diagnostic (core/pacing.cpp). Main-loop limiter call: its wait
// time, and the sim ticks the update before it ran. FUN_0040b9b0 leaves the
// count in 0x755054 (float) and 0x755058 = 1 for a catch-up batch (1.2); read
// before the main loop's reset after the limiter. Only meaningful in battle.
volatile uint8_t g_stats_on = 0;
volatile uint8_t g_limiter_spin = 0;     // [Display] limiter_spin, see Hook_Sleep
volatile uint8_t g_in_main_limiter = 0;  // between LimiterEnter and LimiterExit
DWORD g_main_tid = 0;
int64_t g_limiter_t0 = 0;
bool g_limiter_scope = false;
uint32_t g_limiter_ticks = 0;

void __cdecl UpdateEnter() { pacing::Mark(pacing::kPhUpdate); }  // the render before it is done

void __cdecl LimiterEnter() {
  pacing::Mark(pacing::kPhLimiter);  // the update is done
  g_main_tid = GetCurrentThreadId();
  g_in_main_limiter = 1;
  g_limiter_scope = pacing::Enter();
  g_limiter_t0 = pacing::Now();
  if (g_active) {
    g_limiter_ticks = g_loop_ticks;  // what this iteration's update executed; 0 on a render-only loop
    g_loop_ticks = 0;
  } else if (*reinterpret_cast<volatile uint8_t*>(0x00755058) != 0) {
    const float n = *reinterpret_cast<volatile float*>(0x00755054);
    g_limiter_ticks = n >= 1.f && n < 64.f ? static_cast<uint32_t>(n) : 1;
  } else {
    g_limiter_ticks = 1;
  }
}

void __cdecl LimiterExit() {
  g_in_main_limiter = 0;
  pacing::Leave(pacing::kLimiter, g_limiter_t0, g_limiter_scope);
  pacing::OnMainLoop(g_limiter_ticks);
}

void __cdecl LimiterOther() { pacing::OnOtherLimiter(); }

// FUN_00612290: limiter, char doLimit on the stack (callee pops it: ret 4),
// timer struct in ESI.
__declspec(naked) void Hook_Limiter() {
  __asm {
    cmp dword ptr [esp], 0x0040CEDC
    jne other
    cmp byte ptr [g_active], 0
    je main_loop
    mov byte ptr [esp + 4], 0
  main_loop:
    cmp byte ptr [g_stats_on], 0
    je pass
    pushad
    call LimiterEnter
    popad
    push dword ptr [esp + 4]  // doLimit again; ESI untouched
    call dword ptr [g_orig_limiter]
    pushad
    call LimiterExit
    popad
    ret 4
  other:
    cmp byte ptr [g_stats_on], 0
    je pass
    pushad
    call LimiterOther
    popad
  pass:
    jmp dword ptr [g_orig_limiter]
  }
}

// FUN_00616a50: pad poll, no arguments. Every poll is followed by
// AfterPadPoll (controls.cpp); the main-loop poll may be skipped instead.
__declspec(naked) void Hook_PadPoll() {
  __asm {
    cmp dword ptr [esp], 0x0040D1BD
    jne poll
    pushad
    call DecideTick
    popad
    cmp byte ptr [g_run_poll], 0
    jne poll
    ret
  poll:
    call dword ptr [g_orig_poll]
    pushad
    call AfterPadPoll
    popad
    ret
  }
}

// FUN_0040cd60: app update (thiscall, no stack arguments).
__declspec(naked) void Hook_Update() {
  __asm {
    cmp dword ptr [esp], 0x0040CEC9
    jne pass
    mov dword ptr [g_app], ecx
    cmp byte ptr [g_stats_on], 0
    je no_stats
    pushad
    call UpdateEnter
    popad
  no_stats:
    cmp byte ptr [g_menu_pause], 0
    jne skip
    cmp byte ptr [g_active], 0
    je pass
    // The state can change after the poll that decided (FUN_0040aca0 runs after render): any
    // state but battle always updates.
    cmp dword ptr [ecx + 0x10], 0
    jne pass
    cmp byte ptr [g_tick_pending], 0
    jne tick
  skip:
    ret
  tick:
    mov byte ptr [g_tick_pending], 0
    mov eax, dword ptr [g_ticks_owed]  // FUN_0040cd60 starts with mov eax, ecx
    mov dword ptr ds:[0x0075504C], eax
    call dword ptr [g_orig_update]
    pushad
    call AfterTick  // executed tick count; frame_interp snapshots the state the tick produced
    popad
    ret
  pass:
    jmp dword ptr [g_orig_update]
  }
}

// ---- frame-time diagnostic: the game's waits on the main thread (framerate.md 9.2) ----
// The pose-job joins (FUN_006870e0, three per tick) poll with Sleep(0); loaders wait on events.
// Timed only on the render thread and outside every other timed call (the limiter's own Sleep
// belongs to the limiter).
using PFN_Sleep = VOID(WINAPI*)(DWORD);
using PFN_WaitForSingleObject = DWORD(WINAPI*)(HANDLE, DWORD);
using PFN_SetThreadAffinityMask = DWORD_PTR(WINAPI*)(HANDLE, DWORD_PTR);
PFN_Sleep o_Sleep = nullptr;
PFN_WaitForSingleObject o_WaitForSingleObject = nullptr;
PFN_SetThreadAffinityMask o_SetThreadAffinityMask = nullptr;

// [Display] limiter_spin=1 (ini only, default 0; framerate.md 9.4): the main-loop limiter's
// Sleep(0) polls become a pause instruction. Sleep(0) hands the processor to any ready thread of
// the same priority; pinned to processor 0, the main thread then waits out that thread's time
// slice and the frame is late (seen: a limiter wait of 11.7 ms where 8.6 was due).
VOID WINAPI Hook_Sleep(DWORD ms) {
  if (ms == 0 && g_in_main_limiter && g_limiter_spin && GetCurrentThreadId() == g_main_tid) {
    YieldProcessor();
    return;
  }
  if (!pacing::TopLevel()) {
    o_Sleep(ms);
    return;
  }
  const pacing::Scope timed(pacing::kSleep);
  o_Sleep(ms);
}

DWORD WINAPI Hook_WaitForSingleObject(HANDLE h, DWORD ms) {
  if (!pacing::TopLevel()) return o_WaitForSingleObject(h, ms);
  const pacing::Scope timed(pacing::kWait);
  return o_WaitForSingleObject(h, ms);
}

// [Display] unpin_main_thread (live, default 0; framerate.md 9.4). The limiter pins the main
// thread to processor 0 on every call (SetThreadAffinityMask(GetCurrentThread(), 1), its only
// caller in the exe). Pinned, the thread cannot move when another program's thread holds that
// processor: every Sleep(0) of the worker joins and every wait can cost it a time slice. With the
// setting on, the first such call gives the thread the process mask instead and later ones do
// nothing, so Windows places the thread; switched off, the next call pins it again (stock).
DWORD_PTR g_process_mask = 0;
bool g_unpinned = false;  // main thread only (the limiter's caller)

// Where the main thread ran, sampled at each limiter call (for the 10 s block).
volatile LONG g_on_cpu0 = 0, g_off_cpu0 = 0, g_cpu_seen = 0;

void ReportAffinity(double) {
  const LONG on0 = InterlockedExchange(&g_on_cpu0, 0), off0 = InterlockedExchange(&g_off_cpu0, 0),
             seen = InterlockedExchange(&g_cpu_seen, 0);
  if (on0 + off0 == 0) return;
  int n = 0;
  for (LONG m = seen; m; m &= m - 1) ++n;
  LOG("pacing:   main thread: unpin_main_thread=%u; at %ld limiter calls it was on processor 0 %ld times, on "
      "another %ld times (%d processors of the first 32 seen)",
      config::Get().unpin_main_thread, on0 + off0, on0, off0, n);
}

DWORD_PTR WINAPI Hook_SetThreadAffinityMask(HANDLE thread, DWORD_PTR mask) {
  if (mask == 1 && thread == GetCurrentThread() && g_process_mask != 0) {
    const DWORD cpu = GetCurrentProcessorNumber();
    InterlockedIncrement(cpu == 0 ? &g_on_cpu0 : &g_off_cpu0);
    if (cpu < 32) InterlockedOr(&g_cpu_seen, static_cast<LONG>(1u << cpu));
    if (config::Get().unpin_main_thread) {
      if (!g_unpinned) {
        g_unpinned = true;
        return o_SetThreadAffinityMask(thread, g_process_mask);
      }
      return g_process_mask;  // the "previous mask"
    }
    g_unpinned = false;
  }
  return o_SetThreadAffinityMask(thread, mask);
}

void InstallWaitHooks() {
  HMODULE exe = GetModuleHandleW(nullptr);
  const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
  const bool spin = GetPrivateProfileIntW(L"Display", L"limiter_spin", 0, ini.c_str()) != 0;
  if (pacing::Level() != 0 || spin) {
    if (hooks::PatchIat(exe, "kernel32.dll", "Sleep", reinterpret_cast<void*>(&Hook_Sleep),
                        reinterpret_cast<void**>(&o_Sleep)))
      g_limiter_spin = spin ? 1 : 0;
  }
  if (pacing::Level() != 0)
    hooks::PatchIat(exe, "kernel32.dll", "WaitForSingleObject", reinterpret_cast<void*>(&Hook_WaitForSingleObject),
                    reinterpret_cast<void**>(&o_WaitForSingleObject));
  LOG("framerate: limiter_spin=%d ([Display]; 1 = the main-loop limiter waits without giving up its processor)",
      g_limiter_spin ? 1 : 0);
  // The hook goes in either way, so the setting is live; with it off the call passes through.
  DWORD_PTR process = 0, system = 0;
  if (GetProcessAffinityMask(GetCurrentProcess(), &process, &system) && process != 0 && process != 1 &&
      hooks::PatchIat(exe, "kernel32.dll", "SetThreadAffinityMask", reinterpret_cast<void*>(&Hook_SetThreadAffinityMask),
                      reinterpret_cast<void**>(&o_SetThreadAffinityMask)))
    g_process_mask = process;
  if (g_process_mask) pacing::AddExtraReport(&ReportAffinity);
  LOG("framerate: unpin_main_thread=%u ([Display], live; 0 = the game pins its main thread to processor 0 (stock), "
      "1 = any processor)%s",
      config::Get().unpin_main_thread, g_process_mask ? "" : " - hook not installed (one processor, or it failed)");
}

}  // namespace

volatile uint8_t g_tick_since_render = 0;  // read and cleared by frame_interp.cpp's render hook

bool FrameDecoupleActive() { return g_active != 0; }

bool HighRefreshPacing(uint32_t* cap) {
  if (!g_active) return false;
  *cap = g_cap;
  return true;
}

int HighRefreshStatus(uint32_t* cap) {
  const uint32_t mode = config::Get().high_refresh;
  if (cap) *cap = g_cap;
  if (!ModeOn(mode)) return 0;
  if (!g_started_on) return 1;
  if (!InterpReady() || (g_mode_resolved == mode && !g_cap_ok)) return 3;
  return g_active ? 4 : 2;
}

void SetMenuPause(bool pause) {
  if ((g_menu_pause != 0) == pause) return;
  g_menu_pause = pause ? 1 : 0;
  LOG("framerate: battle %s (overhaul menu)", pause ? "paused" : "resumed");
}

void InstallFrameRatePatches() {
  static const uint8_t sig_limiter[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x38, 0x53, 0x57};
  static const uint8_t sig_poll[] = {0x83, 0xEC, 0x14, 0x53, 0x55, 0x33, 0xDB, 0x38, 0x1D, 0xFD, 0xC5, 0x75};
  static const uint8_t sig_update[] = {0x8B, 0xC1, 0x8B, 0x48, 0x10, 0x83, 0xF9, 0x05, 0x77};
  static const uint8_t ret_limiter[] = {0xE8};  // call at 0x40CED7
  if (!hooks::Matches(kLimiter, sig_limiter, sizeof(sig_limiter)) ||
      !hooks::Matches(kPadPoll, sig_poll, sizeof(sig_poll)) ||
      !hooks::Matches(kUpdate, sig_update, sizeof(sig_update)) ||
      !hooks::Matches(kRetAfterLimiter - 5, ret_limiter, 1)) {
    LOG("framerate: patches skipped (signature mismatch)");
    return;
  }
  InstallWaitHooks();
  const auto& s = config::Get();
  g_started_on = ModeOn(s.high_refresh);
  LOG("framerate: high_refresh=%u ([Display]; 0 = stock 60 fps, 1 = match the display, 61.. = that many frames per "
      "second; live battle only, simulation stays at 60 ticks/s)%s",
      s.high_refresh, g_started_on ? "" : " - off");
  if (s.frame_decouple || s.frame_interp)
    LOG("framerate: the old frame_decouple / frame_interp keys do nothing any more; high_refresh replaces them");
  g_stats_on = pacing::Level() != 0 || g_limiter_spin ? 1 : 0;  // the limiter is wrapped for either
  hooks::Detour(reinterpret_cast<void*>(kLimiter), reinterpret_cast<void*>(&Hook_Limiter), &g_orig_limiter,
                "FrameLimiter60");
  hooks::Detour(reinterpret_cast<void*>(kPadPoll), reinterpret_cast<void*>(&Hook_PadPoll), &g_orig_poll, "PadPoll");
  hooks::Detour(reinterpret_cast<void*>(kUpdate), reinterpret_cast<void*>(&Hook_Update), &g_orig_update,
                "AppUpdate");
}

}  // namespace dw6::game
