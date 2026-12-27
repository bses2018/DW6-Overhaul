// Offline test of the third part of game/test_orochi.cpp (Orochi's one-piece weapon for Lu Bu): runs the game's own
// swing-trail code FUN_0058b340 with its builders for every weapon family, both pieces, before and after the patch.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\test_orochi_weapon_test.cpp
//      src\game\test_orochi.cpp src\game\weapon_kinds.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   test_orochi_weapon_test.exe <game folder> <overlay folder of orochi_weapon.py> <stock WeaponModelData.bin>
#include <windows.h>

#include <cmath>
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
#include "game/game.h"
#include "game/slot42_content.h"

static int g_fail = 0, g_checks = 0, g_writes = 0;
static std::string g_log;
static std::wstring g_dir;
#define CHECK(c) \
  do { \
    ++g_checks; \
    if (!(c)) { if (++g_fail < 20) std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;

namespace dw6::game {
bool Slot42GuestActive(int) { return false; }
bool AnyMoveset() { return false; }
uint32_t MovesetMoves(int) { return 0; }
}
namespace dw6::config {
DW6OV_Settings& Get() {
  static DW6OV_Settings s = {};
  return s;
}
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
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
bool WriteMemory(void* a, const void* d, size_t n) {
  ++g_writes;
  std::memcpy(a, d, n);
  return true;
}
}

template <typename T>
static T& Ref(void* p, uint32_t off) { return *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + off); }

// ---- what a trail builder asks for: FUN_0058cd70(variant, frame, joint, place, length, extra)
struct Trail { float x, length; };
static std::vector<Trail> g_trails;
static void __cdecl Record(const float* place, float length) { g_trails.push_back({place[0], length}); }
__declspec(naked) static void Stub_Trail() {
  __asm {
    mov eax, [esp + 10h]
    push dword ptr [esp + 14h]
    push eax
    call Record
    add esp, 8
    mov al, 1
    ret 18h
  }
}
__declspec(naked) static void Stub_Glow() { __asm { ret 14h } }
__declspec(naked) static void Stub_Variant() { __asm { xor eax, eax
    ret } }
__declspec(naked) static void Three() { __asm { mov eax, 3
    ret } }

static void Jump(uint32_t from, void* to) {
  kExe[from - 0x400000] = 0xE9;
  Ref<uint32_t>(kExe, from - 0x400000 + 1) = reinterpret_cast<uint32_t>(to) - (from + 5);
}

static uint8_t g_attacks[0x3000], g_actor[0x300], g_piece[2][0x100], g_model[0x700], g_list[0x1000];
static uint32_t g_vtable[0x40], g_data[16], g_tables[0x40], g_manager[4], g_mm[4];

// The trail for hit type `type`. Returns al of FUN_0058b340.
static int Swing(int row, int type, bool second_piece, bool long_reach) {
  g_trails.clear();
  std::memset(g_attacks, 0xFF, sizeof g_attacks);
  uint8_t* rec = g_attacks;
  Ref<uint32_t>(rec, 0) = long_reach ? 1u << 27 : 0;
  rec[0x0C] = static_cast<uint8_t>(type);
  std::memset(g_actor, 0, sizeof g_actor);
  std::memset(g_list, 0, sizeof g_list);
  Ref<uint32_t*>(g_actor, 0) = g_vtable;
  Ref<int16_t>(g_actor, 0x58) = 0x140;
  Ref<uint32_t*>(g_actor, 0x15C) = g_data;
  Ref<uint8_t>(g_actor, 0x1EA) = static_cast<uint8_t>(row);
  Ref<uint8_t*>(g_actor, 0x264) = g_piece[0];
  if (second_piece) Ref<uint8_t*>(g_actor, 0x268) = g_piece[1];
  for (auto& p : g_piece) {
    std::memset(p, 0, sizeof p);
    p[10] = static_cast<uint8_t>(row >= 48 && row < 51 ? row + 3 : 30);
    Ref<uint8_t*>(p, 0x34) = g_model;
  }
  int result = 0;
  uint8_t *list = g_list, *actor = g_actor;
  __asm {
    pushad
    push actor
    push list
    xor eax, eax
    mov edx, 0x58B340
    call edx
    movzx eax, al
    mov result, eax
    popad
  }
  return result;
}

static bool Is(size_t i, float from, float to) {
  return i < g_trails.size() && std::fabs(g_trails[i].x - from) < 0.01f &&
         std::fabs(g_trails[i].x + g_trails[i].length - to) < 0.01f;
}
static void Print(const char* what) {
  std::printf("%-44s", what);
  for (const Trail& t : g_trails) std::printf(" %.0f to %.0f", t.x, t.x + t.length);
  std::printf("%s\n", g_trails.empty() ? " none" : "");
}

static std::vector<uint8_t> Read(const std::filesystem::path& p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}

static void Test(const std::filesystem::path& overlay, const wchar_t* stock_boxes) {
  const std::filesystem::path weapons = L"action\\weapon\\model";
  std::vector<uint8_t> stock = Read(stock_boxes), boxes = Read(overlay / weapons / L"WeaponModelData.bin");
  const std::vector<uint8_t> table = Read(overlay / weapons / L"WeaponData.bin");
  CHECK(stock.size() == 0x1820 && boxes.size() == 0x1820 && table.size() == 0xAE0);
  if (g_fail) return;

  // ---- when is the patch made?
  const std::filesystem::path root = std::filesystem::temp_directory_path() / L"dw6_test_orochi_weapon";
  std::filesystem::remove_all(root);
  const std::filesystem::path test = root / L"mods\\tests\\orochi_chain";
  std::filesystem::create_directories(test / L"action\\unit\\motion");
  std::filesystem::create_directories(test / weapons);
  std::ofstream(test / L"action\\unit\\motion\\16Ryofu.bin") << "x";
  g_dir = root.wstring() + L"\\";
  const std::vector<uint8_t> image(kExe, kExe + kImage);
  const auto write_table = [&](const std::vector<uint8_t>& d) {
    std::ofstream(test / weapons / L"WeaponData.bin", std::ios::binary)
        .write(reinterpret_cast<const char*>(d.data()), static_cast<std::streamsize>(d.size()));
  };
  const auto install = [&](int on) {  // -> number of changed bytes; the image is as before afterwards
    dw6::config::Get().test_orochi_chain = on;
    g_log.clear();
    dw6::game::InstallTestOrochi();
    int n = 0;
    for (size_t i = 0; i < kImage; ++i) n += kExe[i] != image[i];
    return n;
  };
  const auto restore = [&] { std::memcpy(kExe, image.data(), kImage); };
  write_table(table);
  CHECK(install(0) == 0 && g_writes == 0);
  std::filesystem::remove(test / weapons / L"WeaponData.bin");
  const int hook = install(1);  // the jump and the call of the triangle attacks alone
  CHECK(hook > 0 && hook <= 14);
  restore();
  std::vector<uint8_t> bad = table;
  bad[49 * 16] = 0x34;  // one of the three weapons still has two pieces
  write_table(bad);
  CHECK(install(1) == hook);
  restore();
  bad = table;
  bad.pop_back();
  write_table(bad);
  CHECK(install(1) == hook);
  restore();
  write_table(table);
  for (uint32_t a : {0x58B3F2u, 0x58B3F8u, 0x51C84Bu, 0x51C84Du, 0x51D607u}) {
    kExe[a - 0x400000] ^= 1;
    install(1);
    CHECK(g_log.find("does not match") != std::string::npos && g_log.find("one piece") == std::string::npos);
    restore();
  }

  // ---- the trails
  g_vtable[200 / 4] = reinterpret_cast<uint32_t>(&Three);
  g_data[6] = reinterpret_cast<uint32_t>(g_attacks);
  g_manager[1] = reinterpret_cast<uint32_t>(g_tables);
  Ref<uint32_t*>(kExe, 0x75C4BC - 0x400000) = g_manager;
  const auto use = [&](std::vector<uint8_t>& b) { Ref<uint8_t*>(g_tables, 0x9C) = b.data(); };
  const auto stubs = [] {
    Jump(0x58CD70, &Stub_Trail);
    Jump(0x58C920, &Stub_Glow);
    Jump(0x58CCE0, &Stub_Variant);
  };
  stubs();
  constexpr float kFrom = -48.0f, kTo = 207.0f;  // the box of the weapon

  use(stock);
  CHECK(Swing(49, 1, true, false) == 1 && g_trails.size() == 2);
  Print("stock weapon, stock code");
  CHECK(Swing(49, 0, false, false) == 0 && g_trails.empty());  // a missing piece gives nothing, and no crash
  use(boxes);
  CHECK(Swing(49, 1, false, false) == 1 && g_trails.size() == 2);  // the fault: a trail at the rear end too
  Print("Orochi's weapon, stock code");

  // every other family must be the same after the patch (1, 2, 13, 15, 38 build chains of their own: not run)
  const auto others = [&] {
    std::vector<Trail> all;
    for (int family = 0; family < 58; ++family) {
      if (family == 1 || family == 2 || family == 13 || family == 15 || family == 16 || family == 38) continue;
      for (int type = 0; type < 8; ++type)
        for (int far_ = 0; far_ < 2; ++far_)
          for (int second = 0; second < 2; ++second) {
            all.push_back({static_cast<float>(Swing(family * 3 + 1, type, second != 0, far_ != 0)), 0});
            all.insert(all.end(), g_trails.begin(), g_trails.end());
          }
    }
    return all;
  };
  const auto before = others();
  g_writes = 0;
  install(1);
  CHECK(g_writes == 6 && g_log.find("one piece") != std::string::npos);
  const auto after = others();
  CHECK(before.size() == after.size() && !std::memcmp(before.data(), after.data(), before.size() * sizeof(Trail)));

  for (int row = 48 + 1; row < 51; ++row)
    for (int type : {1, 7}) {
      CHECK(Swing(row, type, false, false) == 1 && g_trails.size() == 1 && Is(0, kTo - 0.6f * (kTo - kFrom), kTo));
      if (type == 1 && row == 49) Print("Orochi's weapon, patched");
      CHECK(Swing(row, type, false, true) == 1 && g_trails.size() == 1);
      CHECK(std::fabs(g_trails[0].x + g_trails[0].length - (kTo + 100)) < 0.01f);  // extra reach only in front
      if (type == 1 && row == 49) Print("  the same, attack with 100 more reach");
      CHECK(Swing(row, type - 1, false, false) == 0 && g_trails.empty());
    }

  // the two compares of the hit tests ask the table now (slot42_test.cpp, EndsTest, goes through all its values)
  CHECK(kExe[0x51C849 - 0x400000] == 0xE8 && kExe[0x51D605 - 0x400000] == 0xE8);
  std::filesystem::remove_all(root);
  std::printf("%s", g_log.c_str());
}

// The exe's address range is often taken by the time main runs: start a suspended copy of this program and reserve
// the range there first.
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
  const std::vector<uint8_t> exe = Read(std::filesystem::path(argv[1]) / L"DW6_WIN.exe");
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  Test(argv[2], argv[3]);
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
