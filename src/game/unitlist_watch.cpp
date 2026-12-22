// Debug: who corrupts the battle unit-type list header?
//
// A converted scenario crashed at 0x42AB39 (FUN_0042aa90 walking the list at
// state+0x71E3C) with a bad list pointer (docs/re/scenario_port.md section 8).
// The pointer (+0x71E3C) and cap (+0x71E40) are written only by the state
// constructor (0x427952) and the reset (0x429FBB/0x429FC1): adds touch only the
// count. So hardware write breakpoints on those two dwords name any other
// writer.
//
// Enabled by [Debug] watch_unit_list=1 in dw6overhaul.ini (off by default).
//   - FUN_004093e0 (creates the battle state, [0x75C430]) -> arm DR0/DR1 on
//     every thread of the process;
//   - FUN_0042aa90 entry (the preload that crashed) -> log the header, disarm.
// Each hit logs the written value, the writing EIP and code addresses on the
// stack. Legitimate hits (the reset) are expected once per battle.

#include <windows.h>
#include <tlhelp32.h>

#include <cstdint>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kCreateState = 0x4093E0;  // plain ret, sets [0x75C430]
constexpr uintptr_t kPreload = 0x42AA90;      // (state, out, out), cdecl
constexpr uintptr_t kStateGlobal = 0x75C430;
constexpr uint32_t kListPtr = 0x71E3C, kListCap = 0x71E40, kListCount = 0x71E44, kListInline = 0x71E4C;
constexpr DWORD kDr7Mask = 0x00FF000F;  // L0/G0/L1/G1 + RW/LEN 0 and 1
constexpr DWORD kDr7Arm = 0x00DD0005;   // L0, L1; write, 4 bytes

void* g_orig_create = nullptr;
void* g_orig_preload = nullptr;
volatile LONG g_hits = 0;
uintptr_t g_watched = 0;  // state being watched

struct DrReq {
  uintptr_t a0, a1;
  bool arm;
  int threads;
};

DWORD WINAPI DrWorker(LPVOID p) {
  auto* r = static_cast<DrReq*>(p);
  const DWORD self = GetCurrentThreadId(), pid = GetCurrentProcessId();
  HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
  if (snap == INVALID_HANDLE_VALUE) return 0;
  THREADENTRY32 te{};
  te.dwSize = sizeof(te);
  for (BOOL ok = Thread32First(snap, &te); ok; ok = Thread32Next(snap, &te)) {
    if (te.th32OwnerProcessID != pid || te.th32ThreadID == self) continue;
    HANDLE h = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_SET_CONTEXT, FALSE, te.th32ThreadID);
    if (!h) continue;
    if (SuspendThread(h) != static_cast<DWORD>(-1)) {
      CONTEXT c{};
      c.ContextFlags = CONTEXT_DEBUG_REGISTERS;
      if (GetThreadContext(h, &c)) {
        c.Dr7 &= ~kDr7Mask;
        c.Dr6 = 0;
        if (r->arm) {
          c.Dr0 = r->a0;
          c.Dr1 = r->a1;
          c.Dr7 |= kDr7Arm;
        } else {
          c.Dr0 = c.Dr1 = 0;
        }
        if (SetThreadContext(h, &c)) ++r->threads;
      }
      ResumeThread(h);
    }
    CloseHandle(h);
  }
  CloseHandle(snap);
  return 0;
}

// Runs the worker on its own thread: a thread cannot set its own debug registers.
int SetDebugRegs(uintptr_t a0, uintptr_t a1, bool arm) {
  DrReq r{a0, a1, arm, 0};
  HANDLE t = CreateThread(nullptr, 0, DrWorker, &r, 0, nullptr);
  if (!t) return -1;
  WaitForSingleObject(t, 5000);
  CloseHandle(t);
  return r.threads;
}

void Describe(uintptr_t addr, char* out, size_t n) {
  HMODULE mod = nullptr;
  if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                         reinterpret_cast<LPCSTR>(addr), &mod) && mod) {
    char path[MAX_PATH] = {};
    GetModuleFileNameA(mod, path, MAX_PATH);
    const char* name = path;
    for (const char* q = path; *q; ++q)
      if (*q == '\\' || *q == '/') name = q + 1;
    wsprintfA(out, "%s+0x%X", name, static_cast<unsigned>(addr - reinterpret_cast<uintptr_t>(mod)));
  } else {
    wsprintfA(out, "%08X", static_cast<unsigned>(addr));
  }
  (void)n;
}

LONG CALLBACK WatchHandler(EXCEPTION_POINTERS* ep) {
  if (ep->ExceptionRecord->ExceptionCode != EXCEPTION_SINGLE_STEP) return EXCEPTION_CONTINUE_SEARCH;
  CONTEXT* c = ep->ContextRecord;
  const DWORD which = c->Dr6 & 3;
  if (!which) return EXCEPTION_CONTINUE_SEARCH;
  c->Dr6 = 0;
  if (InterlockedIncrement(&g_hits) <= 64) {
    const uintptr_t at = (which & 1) ? c->Dr0 : c->Dr1;
    char eip[96], s0[96] = "-", s1[96] = "-";
    Describe(c->Eip, eip, sizeof(eip));
    // Return-address candidates: the first two stack dwords that point into a module.
    int found = 0;
    for (int i = 0; i < 64 && found < 2; ++i) {
      const uintptr_t v = reinterpret_cast<const uintptr_t*>(c->Esp)[i];
      HMODULE m = nullptr;
      if (v > 0x10000 && GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                                                GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                            reinterpret_cast<LPCSTR>(v), &m) && m)
        Describe(v, found++ ? s1 : s0, 96);
    }
    LOG("watch: %s (state+0x%X) <- %08X by %s (tid %u), stack %s %s", (which & 1) ? "list ptr" : "list cap",
        static_cast<unsigned>(at - g_watched), *reinterpret_cast<const uint32_t*>(at), eip, GetCurrentThreadId(),
        s0, s1);
  }
  return EXCEPTION_CONTINUE_EXECUTION;
}

void __cdecl OnStateCreated() {
  const uintptr_t st = *reinterpret_cast<const uintptr_t*>(kStateGlobal);
  if (!st) return;
  g_watched = st;
  const int n = SetDebugRegs(st + kListPtr, st + kListCap, true);
  LOG("watch: battle state %08X created; list ptr/cap watched on %d threads", static_cast<unsigned>(st), n);
}

void __cdecl OnPreload(uintptr_t st) {
  if (st) {
    const auto rd = [st](uint32_t off) { return *reinterpret_cast<const uint32_t*>(st + off); };
    LOG("watch: preload state %08X (watched %08X): ptr %08X (inline %08X) cap %X count %X", static_cast<unsigned>(st),
        static_cast<unsigned>(g_watched), rd(kListPtr), static_cast<unsigned>(st + kListInline), rd(kListCap),
        rd(kListCount));
  }
  if (g_watched) {
    const int n = SetDebugRegs(0, 0, false);
    LOG("watch: disarmed on %d threads (%ld hits)", n, static_cast<long>(g_hits));
    g_watched = 0;
  }
}

__declspec(naked) void Hook_CreateState() {
  __asm {
    call dword ptr [g_orig_create]
    pushad
    call OnStateCreated
    popad
    ret
  }
}

__declspec(naked) void Hook_Preload() {
  __asm {
    pushad
    push dword ptr [esp + 36]
    call OnPreload
    add esp, 4
    popad
    jmp dword ptr [g_orig_preload]
  }
}

}  // namespace

void InstallUnitListWatch() {
  const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
  if (GetPrivateProfileIntW(L"Debug", L"watch_unit_list", 0, ini.c_str()) == 0) return;
  static const uint8_t kCreate[] = {0x6A, 0xFF, 0x68, 0xDB, 0x03, 0x6D, 0x00};
  static const uint8_t kPre[] = {0x6A, 0xFF, 0x68, 0xBB, 0x07, 0x6D, 0x00};
  if (!hooks::Matches(kCreateState, kCreate, sizeof(kCreate)) || !hooks::Matches(kPreload, kPre, sizeof(kPre))) {
    LOG("watch: prologues do not match - unit list watch off");
    return;
  }
  if (!AddVectoredExceptionHandler(1, WatchHandler)) return;
  const bool ok = hooks::Detour(reinterpret_cast<void*>(kCreateState), reinterpret_cast<void*>(&Hook_CreateState),
                                &g_orig_create, "watch:create_state") &&
                  hooks::Detour(reinterpret_cast<void*>(kPreload), reinterpret_cast<void*>(&Hook_Preload),
                                &g_orig_preload, "watch:preload");
  LOG("watch: unit list watch %s ([Debug] watch_unit_list=1)", ok ? "installed" : "FAILED");
}

}  // namespace dw6::game
