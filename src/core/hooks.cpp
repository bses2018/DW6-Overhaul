#include "core/hooks.h"

#include <MinHook.h>

#include <cstring>
#include <mutex>
#include <set>

#include "core/log.h"

namespace dw6::hooks {
namespace {
std::mutex g_mutex;
std::set<void*> g_hooked_targets;
bool g_init = false;
}  // namespace

bool Init() {
  std::lock_guard lock(g_mutex);
  if (g_init) return true;
  MH_STATUS s = MH_Initialize();
  g_init = (s == MH_OK || s == MH_ERROR_ALREADY_INITIALIZED);
  if (!g_init) LOG("hooks: MH_Initialize failed (%d)", s);
  return g_init;
}

void Shutdown() {
  std::lock_guard lock(g_mutex);
  if (!g_init) return;
  MH_DisableHook(MH_ALL_HOOKS);
  MH_Uninitialize();
  g_init = false;
}

bool Detour(void* target, void* detour, void** original, const char* name) {
  if (!Init()) return false;
  std::lock_guard lock(g_mutex);
  if (g_hooked_targets.count(target)) return true;
  MH_STATUS s = MH_CreateHook(target, detour, original);
  if (s == MH_OK) s = MH_EnableHook(target);
  if (s != MH_OK) {
    LOG("hooks: failed to hook %s at %p (%s)", name, target, MH_StatusToString(s));
    return false;
  }
  g_hooked_targets.insert(target);
  LOG("hooks: %s hooked at %p", name, target);
  return true;
}

bool DetourVtable(void* com_object, int index, void* detour, void** original, const char* name) {
  if (!com_object) return false;
  void** vtable = *reinterpret_cast<void***>(com_object);
  return Detour(vtable[index], detour, original, name);
}

bool PatchIat(HMODULE module, const char* dll, const char* func, void* replacement, void** original) {
  auto* base = reinterpret_cast<uint8_t*>(module);
  auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(base);
  auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
  const auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  if (!dir.VirtualAddress) return false;
  for (auto* imp = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + dir.VirtualAddress); imp->Name; ++imp) {
    if (_stricmp(reinterpret_cast<char*>(base + imp->Name), dll) != 0) continue;
    auto* thunk = reinterpret_cast<IMAGE_THUNK_DATA*>(base + imp->FirstThunk);
    // Some descriptors (USER32/GDI32/SHELL32/ole32 in DW6_WIN.exe) are bound
    // and have no OriginalFirstThunk: there is no name table, so match the
    // resolved address instead.
    void* by_address = nullptr;
    if (!imp->OriginalFirstThunk) {
      HMODULE target = GetModuleHandleA(dll);
      by_address = target ? reinterpret_cast<void*>(GetProcAddress(target, func)) : nullptr;
      if (!by_address) break;
    }
    auto* orig = reinterpret_cast<IMAGE_THUNK_DATA*>(base + (imp->OriginalFirstThunk ? imp->OriginalFirstThunk
                                                                                      : imp->FirstThunk));
    for (; orig->u1.AddressOfData; ++orig, ++thunk) {
      if (by_address) {
        if (reinterpret_cast<void*>(thunk->u1.Function) != by_address) continue;
      } else {
        if (IMAGE_SNAP_BY_ORDINAL(orig->u1.Ordinal)) continue;
        auto* by_name = reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + orig->u1.AddressOfData);
        if (std::strcmp(reinterpret_cast<char*>(by_name->Name), func) != 0) continue;
      }
      if (original) *original = reinterpret_cast<void*>(thunk->u1.Function);
      auto value = reinterpret_cast<ULONG_PTR>(replacement);
      if (!WriteMemory(&thunk->u1.Function, &value, sizeof(value))) return false;
      LOG("hooks: IAT %s!%s patched", dll, func);
      return true;
    }
  }
  LOG("hooks: IAT %s!%s not found", dll, func);
  return false;
}

bool WriteMemory(void* address, const void* data, size_t size) {
  DWORD old;
  if (!VirtualProtect(address, size, PAGE_EXECUTE_READWRITE, &old)) return false;
  std::memcpy(address, data, size);
  VirtualProtect(address, size, old, &old);
  FlushInstructionCache(GetCurrentProcess(), address, size);
  return true;
}

bool Matches(uintptr_t address, const uint8_t* expected, size_t size) {
  __try {
    return std::memcmp(reinterpret_cast<const void*>(address), expected, size) == 0;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

}  // namespace dw6::hooks
