// For the offline checks that run code of the game itself: the exe's sections at 0x400000, stand-ins for the file reader
// and the memory heap, and the game's own loader for body files.
#pragma once
#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up
static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);

template <typename T>
static T& At(const void* p, size_t offset) {
  return *reinterpret_cast<T*>(reinterpret_cast<uintptr_t>(p) + offset);
}

// ---- stand-ins -----------------------------------------------------------------------------------------------
struct Reader {
  void** vtable;
  const uint8_t* data;
  uint32_t size, at;
};
static uint32_t __fastcall Skip(Reader* r, void*, int32_t n) {
  if (n < 0 || r->at + static_cast<uint32_t>(n) > r->size) return ~0u;
  r->at += n;
  return n;
}
static uint32_t __fastcall Read(Reader* r, void*, uint8_t* to, uint32_t offset, uint32_t n) {
  if (r->at + n > r->size) return ~0u;
  std::memcpy(to + offset, r->data + r->at, n);
  r->at += n;
  return n;
}
struct Block {
  uint8_t* data;
  uint32_t size;
};
static std::vector<Block> g_blocks;
constexpr uint8_t kFill = 0xCD;
constexpr uint32_t kGuard = 0x1000;
static void* __fastcall Allocate(void*, void*, uint32_t size) {
  auto* p = static_cast<uint8_t*>(VirtualAlloc(nullptr, size + 2 * kGuard, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  std::memset(p, kFill, size + 2 * kGuard);
  g_blocks.push_back({p + kGuard, size});
  return p + kGuard;
}
static void __fastcall Free(void*, void*, void*) {}
static bool GuardsWhole() {
  bool good = true;
  for (const Block& b : g_blocks)
    for (uint32_t i = 0; i < kGuard; ++i) good &= b.data[-1 - static_cast<int>(i)] == kFill && b.data[b.size + i] == kFill;
  return good;
}
struct HeapObject {
  void** vtable;
};
static HeapObject* Heap() {
  static void* table[12] = {};
  table[5] = reinterpret_cast<void*>(Allocate);
  table[10] = reinterpret_cast<void*>(Free);
  static HeapObject heap{table};
  return &heap;
}

struct Loader {
  uint32_t pad[4];
  HeapObject heap;  // +0x10
  uint32_t pad2[11];
  int32_t shaders[64];  // +0x40: hashes of the known names
  uint32_t pad3[0x100];
};
static_assert(offsetof(Loader, heap) == 0x10 && offsetof(Loader, shaders) == 0x40 && sizeof(Loader) > 0x43C);

// The game's loader, FUN_00665f00.  Null when it refuses the file; the first of g_blocks is the model's.
static void* LoadBody(const char* path) {
  std::ifstream f(path, std::ios::binary);
  const std::vector<uint8_t> file{std::istreambuf_iterator<char>(f), {}};
  static void* read_table[8] = {};
  read_table[2] = reinterpret_cast<void*>(Skip);
  read_table[4] = reinterpret_cast<void*>(Read);
  static Loader loader = {};
  loader.heap = *Heap();
  int n = 0;
  for (const char* name : {"STD", "SHADOW", "CSTD", "SDCTH"}) {
    char field[16] = {};
    std::memcpy(field, name, std::strlen(name));
    loader.shaders[n++] = reinterpret_cast<int32_t(__cdecl*)(const char*)>(0x663B20)(field);
  }
  Reader reader{read_table, file.data(), static_cast<uint32_t>(file.size()), 0};
  g_blocks.clear();
  void* model = reinterpret_cast<void*(__thiscall*)(Loader*, Reader*, uint32_t)>(0x665F00)(&loader, &reader, 0);
  if (!model || reader.at != reader.size) {
    std::printf("%s: %s at %#x of %#x\n", path, model ? "STOPPED" : "REFUSED", reader.at, reader.size);
    return nullptr;
  }
  return model;
}

// ---- the exe's address range is often taken by the time main runs: reserve it in a suspended copy first ---------
static int RunChild() {
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::wstring cmd = std::wstring(GetCommandLineW()) + L" child";
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(self, cmd.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 2;
    const bool ok = VirtualAllocEx(pi.hProcess, kExe, kImage, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE) != nullptr;
    DWORD code = 2;
    if (ok) {
      ResumeThread(pi.hThread);
      WaitForSingleObject(pi.hProcess, INFINITE);
      GetExitCodeProcess(pi.hProcess, &code);
    } else {
      TerminateProcess(pi.hProcess, 2);
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if (ok) return static_cast<int>(code);
  }
  return std::printf("0x400000 could not be reserved\n"), 2;
}
static LONG WINAPI Crash(EXCEPTION_POINTERS* e) {
  std::printf("FAIL: crash at %08lX, address %08lX\n", e->ContextRecord->Eip,
              static_cast<unsigned long>(e->ExceptionRecord->ExceptionInformation[1]));
  TerminateProcess(GetCurrentProcess(), 3);
  return EXCEPTION_EXECUTE_HANDLER;
}
static void __stdcall OtherImport() {
  std::printf("FAIL: the code calls a function outside the exe that this test does not provide\n");
  TerminateProcess(GetCurrentProcess(), 3);
}

// Copies the sections and connects the functions of kernel32 (locks and counters).
static bool MapExe(const char* path) {
  AddVectoredExceptionHandler(1, Crash);
  std::ifstream ef(path, std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(ef), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), false;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), false;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  const uint32_t imports = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
  for (auto* d = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(kExe + imports); imports && d->Name; ++d) {
    const bool kernel = _stricmp(reinterpret_cast<const char*>(kExe + d->Name), "kernel32.dll") == 0;
    const auto* names = reinterpret_cast<const uint32_t*>(kExe + (d->OriginalFirstThunk ? d->OriginalFirstThunk : d->FirstThunk));
    auto* slots = reinterpret_cast<FARPROC*>(kExe + d->FirstThunk);
    for (; *names; ++names, ++slots) {
      FARPROC f = kernel && !(*names >> 31)
                      ? GetProcAddress(GetModuleHandleW(L"kernel32.dll"), reinterpret_cast<const char*>(kExe + *names + 2))
                      : nullptr;
      *slots = f ? f : reinterpret_cast<FARPROC>(OtherImport);
    }
  }
  return true;
}
