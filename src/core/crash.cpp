// First-chance fault logger: writes the faulting address, registers and the
// likely return addresses on the stack to dw6overhaul.log, so a crash report
// names its own cause. It never handles the exception (CONTINUE_SEARCH), so the
// game's own SEH and the normal crash path are unchanged.
#include "core/crash.h"

#include <windows.h>

#include <atomic>

#include "core/log.h"

namespace dw6::crash {
namespace {

std::atomic<int> g_reports{0};
constexpr int kMaxReports = 8;
constexpr unsigned kFlushMs = 2000;

// "DW6_WIN.exe+0x2AB39" style name for an address, or "" if it is in no module.
void Describe(uintptr_t addr, char* out, size_t n) {
  out[0] = 0;
  HMODULE mod = nullptr;
  if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                          reinterpret_cast<LPCSTR>(addr), &mod) ||
      !mod)
    return;
  char path[MAX_PATH] = {};
  if (!GetModuleFileNameA(mod, path, MAX_PATH)) return;
  const char* name = path;
  for (const char* p = path; *p; ++p)
    if (*p == '\\' || *p == '/') name = p + 1;
  wsprintfA(out, "%s+0x%X", name, static_cast<unsigned>(addr - reinterpret_cast<uintptr_t>(mod)));
  (void)n;
}

bool IsCode(uintptr_t addr) {
  MEMORY_BASIC_INFORMATION mbi;
  if (!VirtualQuery(reinterpret_cast<void*>(addr), &mbi, sizeof(mbi))) return false;
  return mbi.State == MEM_COMMIT && mbi.Type == MEM_IMAGE &&
         (mbi.Protect & (PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY));
}

LONG CALLBACK Handler(EXCEPTION_POINTERS* ep) {
  const DWORD code = ep->ExceptionRecord->ExceptionCode;
  // Faults only: skip C++ throws, debugger strings, thread naming, guard pages.
  if (code != EXCEPTION_ACCESS_VIOLATION && code != EXCEPTION_ILLEGAL_INSTRUCTION &&
      code != EXCEPTION_INT_DIVIDE_BY_ZERO && code != EXCEPTION_STACK_OVERFLOW && code != EXCEPTION_PRIV_INSTRUCTION &&
      code != EXCEPTION_ARRAY_BOUNDS_EXCEEDED && code != EXCEPTION_IN_PAGE_ERROR)
    return EXCEPTION_CONTINUE_SEARCH;
  if (g_reports.fetch_add(1) >= kMaxReports) return EXCEPTION_CONTINUE_SEARCH;

  const CONTEXT* c = ep->ContextRecord;
  char where[MAX_PATH + 32];
  Describe(c->Eip, where, sizeof(where));
  if (code == EXCEPTION_ACCESS_VIOLATION && ep->ExceptionRecord->NumberParameters >= 2) {
    const ULONG_PTR kind = ep->ExceptionRecord->ExceptionInformation[0];
    LOG("crash: %08X at %08X %s (%s %08X), first-chance", code, c->Eip, where,
        kind == 0 ? "read" : kind == 1 ? "write" : "execute",
        static_cast<unsigned>(ep->ExceptionRecord->ExceptionInformation[1]));
  } else {
    LOG("crash: %08X at %08X %s, first-chance", code, c->Eip, where);
  }
  // The process may end at any moment from here: write each part at once.
  log::Flush(kFlushMs);
  LOG("crash: eax=%08X ebx=%08X ecx=%08X edx=%08X esi=%08X edi=%08X ebp=%08X esp=%08X", c->Eax, c->Ebx, c->Ecx,
      c->Edx, c->Esi, c->Edi, c->Ebp, c->Esp);
  log::Flush(kFlushMs);

  // Stack scan: any dword that points into executable image memory is a
  // candidate return address (no unwinding; the game has no frame pointers).
  const auto* sp = reinterpret_cast<const uintptr_t*>(c->Esp);
  int found = 0;
  for (int i = 0; i < 256 && found < 16; ++i) {
    uintptr_t v;
    if (IsBadReadPtr(sp + i, sizeof(v))) break;
    v = sp[i];
    if (!IsCode(v)) continue;
    Describe(v, where, sizeof(where));
    LOG("crash:   [esp+%03X] %08X %s", i * 4, static_cast<unsigned>(v), where);
    ++found;
  }
  log::Flush(kFlushMs);
  return EXCEPTION_CONTINUE_SEARCH;
}

}  // namespace

void Install() {
  // Install runs on the game's main thread (DllMain). A stack overflow there leaves the handler no stack to log
  // with, and the process dies with no crash line (seen: a fault in __alloca_probe, 2026-12-22). Keep 64 KB back.
  ULONG guarantee = 64 * 1024;
  const bool reserved = SetThreadStackGuarantee(&guarantee) != 0;
  if (AddVectoredExceptionHandler(1, Handler))
    LOG("crash: fault logger installed%s", reserved ? " (64 KB kept for a stack overflow)" : "");
}

}  // namespace dw6::crash
