// Offline test of game/loose_files.cpp: the game's own archive reader over files placed past the BIN end, up to
// 4 GB.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\loose_files_test.cpp
//      src\game\loose_files.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   loose_files_test.exe <game folder> <empty work folder> <mode>
//     real   the installed mods, everything appended placed from 2 GB up; also every stock entry and voice clip
//     normal the installed mods where they normally go
//     cross  a made-up file across 0x80000000
//     end    a made-up file that ends exactly at 0xFFFFF800, and one that must be refused
//
// Maps the exe's sections at 0x400000, routes its kernel32 imports through the hooks and calls FUN_004026a0
// (archive read: entry, buffer, offset, size). The game folder is only read.
#include <windows.h>

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"

namespace fs = std::filesystem;

static std::wstring g_dir;
static int g_fail = 0;
static std::string g_log;
#define CHECK(c) \
  do { \
    if (!(c)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);

// The exe's import slot for a kernel32 function.
static void** Slot(const char* func) {
  const auto* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(kExe + *reinterpret_cast<LONG*>(kExe + 0x3C));
  auto* imp = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(
      kExe + nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
  for (; imp->Name; ++imp) {
    if (_stricmp(reinterpret_cast<char*>(kExe + imp->Name), "kernel32.dll") != 0) continue;
    const auto* names = reinterpret_cast<uint32_t*>(kExe + imp->OriginalFirstThunk);
    for (int i = 0; names[i]; ++i)
      if (!(names[i] & 0x80000000) && std::strcmp(reinterpret_cast<char*>(kExe + names[i] + 2), func) == 0)
        return reinterpret_cast<void**>(kExe + imp->FirstThunk) + i;
  }
  return nullptr;
}

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
}
namespace dw6::log {
void Write(const char* fmt, ...) {
  char line[1024];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_log += line;
  g_log += '\n';
}
}
namespace dw6::hooks {
bool PatchIat(HMODULE, const char*, const char* func, void* replacement, void** original) {
  void** slot = Slot(func);
  if (!slot) return false;
  *original = *slot;
  *slot = replacement;
  return true;
}
}
namespace dw6::pacing {
uint32_t Level() { return 1; }
int64_t Now() { return 0; }
bool Enter() { return false; }
void Leave(Cost, int64_t, bool) {}
bool Nested() { return false; }
}
namespace dw6::game {
bool UseJapaneseVoices() { return false; }
bool UseJapaneseSoundBank() { return false; }
}

struct Entry {
  uint32_t size, offset, zsize, chunk_table, loaded;
};
constexpr uint32_t kEntries = 1572, kVoice = 1571, kVoiceIdx = 3, kSpare = 0x46F;
constexpr uint32_t kChunk = 0x100000;
static Entry* const table = reinterpret_cast<Entry*>(0x775808 + 0x240);

// A read that fails is retried forever by the game: end the test instead.
static volatile LONG g_ticks = 0;
static DWORD WINAPI Watchdog(void*) {
  for (LONG last = -1;;) {
    Sleep(10000);
    if (g_ticks == last) {
      std::printf("FAIL: a read did not come back (10 s), read %ld\n", last);
      TerminateProcess(GetCurrentProcess(), 3);
    }
    last = g_ticks;
  }
}

static bool GameRead(uint32_t entry, void* buf, uint32_t off, uint32_t size) {  // FUN_004026a0
  InterlockedIncrement(&g_ticks);
  return reinterpret_cast<void*(__cdecl*)(uint32_t, void*, uint32_t, uint32_t)>(0x4026A0)(entry, buf, off, size) != nullptr;
}

static std::vector<uint8_t> g_got, g_want;

// Reads `size` bytes of the entry in steps and compares them with `file` from `at` on.
static bool SameAs(uint32_t entry, const fs::path& file, uint64_t at, uint32_t size, uint32_t step = kChunk) {
  std::ifstream f(file, std::ios::binary);
  if (!f) return false;
  f.seekg(static_cast<std::streamoff>(at));
  for (uint32_t off = 0; off < size; off += step) {
    const uint32_t n = std::min(step, size - off);
    g_got.assign(n, 0xCD);
    g_want.assign(n, 0);
    if (!f.read(reinterpret_cast<char*>(g_want.data()), n) || !GameRead(entry, g_got.data(), off, n) || g_got != g_want) {
      std::printf("  differs: %ls at %08X\n", file.c_str(), off);
      return false;
    }
  }
  return true;
}

static uint32_t VirtualSize() {
  HANDLE h = reinterpret_cast<decltype(&CreateFileA)>(*Slot("CreateFileA"))(
      reinterpret_cast<const char*>(0x775808 + 0x18), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  const uint32_t n = reinterpret_cast<decltype(&GetFileSize)>(*Slot("GetFileSize"))(h, nullptr);
  reinterpret_cast<decltype(&CloseHandle)>(*Slot("CloseHandle"))(h);
  return n;
}

static fs::path MakeFile(const wchar_t* name, uint32_t size, uint32_t seed) {
  const fs::path p = fs::path(g_dir) / name;
  fs::create_directories(p.parent_path());
  std::vector<uint32_t> d(size / 4 + 1);
  for (auto& v : d) v = seed = seed * 1664525 + 1013904223;
  std::ofstream(p, std::ios::binary).write(reinterpret_cast<char*>(d.data()), size);
  return p;
}

static void SetStart(const std::wstring& work, int mb) {
  WritePrivateProfileStringW(L"Debug", L"append_start_mb", std::to_wstring(mb).c_str(), (work + L"dw6overhaul.ini").c_str());
}

static void Installed(const std::wstring& game, const std::wstring& work, bool high) {
  const std::vector<Entry> stock(table, table + kEntries);
  g_dir = game;
  dw6::game::InstallLooseFileOverrides();
  struct Virtual { int id; fs::path path; };
  std::vector<Virtual> files;
  for (const wchar_t* sub : {L"mods\\ps2", L"mods\\guests"})
    if (fs::is_directory(game + sub))
      for (const auto& e : fs::recursive_directory_iterator(game + sub))
        if (e.is_regular_file() && e.file_size())
          files.push_back({dw6::game::RegisterVirtualFile(e.path().wstring()), e.path()});
  g_dir = work;  // the ini comes from here
  SetStart(work, high ? 2048 : 0);
  std::printf("end of the archive %08X\n", VirtualSize());

  int moved = 0, above = 0, plain = 0, clips = 0, placed = 0;
  const auto* names = reinterpret_cast<const char* const*>(0x750C20);
  const fs::path bin = game + L"LINKDATA_UK.BIN";
  for (uint32_t i = 0; i < kEntries; ++i) {
    // By the log: a replacement of the stock size leaves the table as it was.
    const bool replaced = g_log.find("mods: entry " + std::to_string(i) + " <- ") != std::string::npos;
    CHECK(replaced || std::memcmp(&table[i], &stock[i], 16) == 0);
    if (replaced) {
      ++moved;
      above += table[i].offset >= 0x80000000;
      const fs::path p = fs::path(game + L"mods") / names[i];
      CHECK(fs::file_size(p) == table[i].size);
      CHECK(SameAs(i, p, 0, table[i].size));
    } else if (high && table[i].zsize == 0 && table[i].size) {
      ++plain;
      CHECK(SameAs(i, bin, table[i].offset, table[i].size));
    }
  }
  for (const auto& v : files) {
    uint32_t off = 0, size = 0;
    CHECK(v.id >= 0 && dw6::game::VirtualFileRange(v.id, &off, &size));
    if (!size) continue;
    ++placed;
    above += off >= 0x80000000;
    const Entry keep = table[kSpare];
    table[kSpare] = {size, off, 0, 0, 0};
    CHECK(SameAs(kSpare, v.path, 0, size));
    table[kSpare] = keep;
  }
  // Every voice clip as the game reads it: {offset, size} from voiceidx.bin, within the voice.bin entry.
  if (table[kVoice].size != stock[kVoice].size && table[kVoiceIdx].zsize == 0) {
    std::vector<uint32_t> idx(table[kVoiceIdx].size / 4);
    CHECK(GameRead(kVoiceIdx, idx.data(), 0, table[kVoiceIdx].size));
    const fs::path voice = fs::path(game + L"mods") / names[kVoice];
    std::ifstream f(voice, std::ios::binary);
    for (size_t id = 0; 3 + 2 * id < idx.size(); ++id) {
      const uint32_t off = idx[2 + 2 * id], size = idx[3 + 2 * id];
      if (!size || static_cast<uint64_t>(off) + size > table[kVoice].size) continue;
      g_got.assign(size, 0xCD);
      g_want.assign(size, 0);
      f.seekg(off);
      f.read(reinterpret_cast<char*>(g_want.data()), size);
      const bool same = GameRead(kVoice, g_got.data(), off, size) && g_got == g_want;
      CHECK(same);
      ++clips;
      if (!same) break;
    }
  }
  std::printf("%d replaced entries, %d virtual files (%d of all these above 2 GB), %d stock entries, %d voice clips\n", moved,
              placed, above, plain, clips);
  CHECK(moved > 0 && placed == static_cast<int>(files.size()) && clips > 0);
  CHECK(high == (above > 0));
  CHECK(g_log.find("no address space left") == std::string::npos);
}

static void Cross(const std::wstring& work) {
  g_dir = work;
  SetStart(work, 2047);
  const auto big = MakeFile(L"mods\\ui\\name_e.lzp", 3 * kChunk + 123, 1);  // entry 8: 0x7FF00000..0x8020007B
  const auto next = MakeFile(L"virtual.bin", 2 * kChunk + 5, 2);
  dw6::game::InstallLooseFileOverrides();
  const int id = dw6::game::RegisterVirtualFile(next.wstring());
  VirtualSize();
  CHECK(table[8].offset == 0x7FF00000 && table[8].size == 3 * kChunk + 123);
  CHECK(SameAs(8, big, 0, table[8].size));
  CHECK(SameAs(8, big, 0, table[8].size, 0x7FF));      // steps that straddle 0x80000000
  CHECK(SameAs(8, big, 0, table[8].size, 4 * kChunk));  // the whole file in one call
  uint32_t off = 0, size = 0;
  CHECK(dw6::game::VirtualFileRange(id, &off, &size) && off == 0x80200800);
  table[kSpare] = {size, off, 0, 0, 0};
  CHECK(SameAs(kSpare, next, 0, size));
}

static void End(const std::wstring& work) {
  g_dir = work;
  SetStart(work, 4095);
  const auto last = MakeFile(L"mods\\ui\\name_e.lzp", 0xFF800, 3);  // 0xFFF00000..0xFFFFF800
  const auto extra = MakeFile(L"virtual.bin", 1, 4);
  dw6::game::InstallLooseFileOverrides();
  const int id = dw6::game::RegisterVirtualFile(extra.wstring());
  CHECK(VirtualSize() == 0xFFFFF800);
  CHECK(table[8].offset == 0xFFF00000 && table[8].size == 0xFF800);
  CHECK(SameAs(8, last, 0, table[8].size));
  CHECK(SameAs(8, last, 0, table[8].size, 0x800));
  CHECK(!dw6::game::VirtualFileRange(id, nullptr, nullptr));
  CHECK(g_log.find("no address space left for virtual") != std::string::npos);
}

constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up

// The exe's address range is often taken by the time main runs: start a suspended copy of this program and
// reserve the range there first.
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

int wmain(int argc, wchar_t** argv) {
  if (argc == 4) return RunChild();
  if (argc != 5) return 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  std::wstring game = argv[1], work = fs::absolute(argv[2]).wstring(), mode = argv[3];
  if (game.back() != L'\\') game += L'\\';
  if (work.back() != L'\\') work += L'\\';

  std::ifstream ef(game + L"DW6_WIN.exe", std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(ef), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  std::memcpy(kExe, exe.data(), nt->OptionalHeader.SizeOfHeaders);
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  for (const char* f : {"CreateFileA", "ReadFile", "CloseHandle", "GetFileSizeEx", "GetFileSize", "SetFilePointer",
                        "GetLastError", "Sleep"}) {
    void** slot = Slot(f);
    if (!slot) { std::printf("the exe does not import %s\n", f); continue; }
    *slot = reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), f));
  }

  // The reader's side calls: the "quit" and "disc error" checks (they draw) say no, the two settings objects
  // are all zero. The read path itself is untouched.
  static uint8_t zeros[0x1000];
  for (uint32_t a : {0x401080u, 0x402B70u, 0x402BE0u}) std::memcpy(reinterpret_cast<void*>(a), "\x32\xC0\xC3", 3);
  for (uint32_t a : {0x4035B0u, 0x407820u}) {
    auto* p = reinterpret_cast<uint8_t*>(a);
    const uint8_t* z = zeros;
    p[0] = 0xB8;
    std::memcpy(p + 1, &z, 4);
    p[5] = 0xC3;
  }
  *reinterpret_cast<uint32_t*>(0x75C3E4) = 0x775808;  // the archive object
  *reinterpret_cast<uint8_t*>(0x75C40C) = 1;          // no 50 ms pause per block
  *reinterpret_cast<uint32_t*>(0x775808 + 0x10) = ~0u;
  char path[MAX_PATH];
  WideCharToMultiByte(CP_ACP, 0, (game + L"LINKDATA_UK.BIN").c_str(), -1, path, MAX_PATH, nullptr, nullptr);
  strcpy_s(reinterpret_cast<char*>(0x775808 + 0x18), 0x104, path);

  // The entry table as FUN_00401c80 builds it.
  std::ifstream xf(game + L"LINKDATA_UK.IDX", std::ios::binary);
  uint32_t offset = 0;
  for (uint32_t i = 0; i < kEntries; ++i) {
    uint32_t r[3] = {};
    xf.read(reinterpret_cast<char*>(r), sizeof r);
    table[i] = {r[0], offset, r[1], r[2], 0};
    offset += ((r[1] ? r[1] : r[0]) + 0x7FF) & ~0x7FFu;
  }
  CHECK(offset == 0x668A9000);

  CloseHandle(CreateThread(nullptr, 0, Watchdog, nullptr, 0, nullptr));
  const DWORD t0 = GetTickCount();
  if (mode == L"real") Installed(game, work, true);
  else if (mode == L"normal") Installed(game, work, false);
  else if (mode == L"cross") Cross(work);
  else if (mode == L"end") End(work);
  else return 2;
  std::printf("%ls: %ld reads, %.1f s, %s\n", mode.c_str(), g_ticks, (GetTickCount() - t0) / 1000.0,
              g_fail ? "FAILED" : "all checks passed");
  if (g_fail) std::printf("%s", g_log.c_str());
  return g_fail != 0;
}
