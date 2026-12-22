#pragma once
#include <windows.h>

#include <cstdint>

namespace dw6::hooks {

bool Init();
void Shutdown();

// Detour `target` with MinHook; `original` receives the trampoline.
bool Detour(void* target, void* detour, void** original, const char* name);

// Detour the function in slot `index` of a COM object's vtable. Affects every
// object sharing that vtable. Idempotent per (vtable slot).
bool DetourVtable(void* com_object, int index, void* detour, void** original, const char* name);

// Replace an import address table entry of `module`. Returns the previous
// function in *original. dll match is case-insensitive.
bool PatchIat(HMODULE module, const char* dll, const char* func, void* replacement, void** original);

// Overwrite bytes in the game image (handles page protection).
bool WriteMemory(void* address, const void* data, size_t size);

template <typename T>
bool WriteValue(uintptr_t address, const T& value) {
  return WriteMemory(reinterpret_cast<void*>(address), &value, sizeof(T));
}

// Compare bytes at `address` against `expected` - used to verify the exe build
// before any game-specific patch is applied.
bool Matches(uintptr_t address, const uint8_t* expected, size_t size);

}  // namespace dw6::hooks
