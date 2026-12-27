// Offline test of game/slot42.cpp against the real game code and a real save.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /I src /I include tests\slot42_test.cpp src\game\slot42.cpp
//      src\game\slot42_content.cpp src\game\slot42_voice.cpp src\game\guest_bullets.cpp
//      src\game\movesets.cpp src\game\weapon_kinds.cpp src\game\weapon_models.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   slot42_test.exe <DW6_WIN.exe> <copy of save.dat> <empty work folder> <extracted/pc> <voice.bin>
//                   [<copy of save_guests.dat> [<Orochi's mods folder> [<folder with jiangwei\mods, daqiao\mods>]]]
//
// <voice.bin> is the installed one (mods\guests\menghuo): the PS2 battles are read from the same mods folder.
// Two more ways to build it: /BASE:0x90000000 with /LARGEADDRESSAWARE (everything of ours above 2 GB), and
// /DDW6OV_TEST_GUESTS (16 added officers; only the parts for them run then).
// And one for a player without the PlayStation 2 disc: /DDW6OV_TEST_NO_PS2 with src\game\ps2content.cpp and
// shell32.lib added to the command above.
// Every part then runs with [Content] ps2_content=0 and without the PS2 battles, on the hooks InstallOfficerSites puts in, and
// slot42_no_ps2_test.inc runs these. The work folder must be an absolute path.
//
// Maps the exe's sections at 0x400000 in this process, installs the slot, then runs the game's own save
// constructor, record getter, player loader and kingdom lookup, and a load -> save -> load round trip. The
// settings are read once, so each combination of them gets a process of its own (slot42_options_test.inc).
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/ps2content.h"
#include "game/movesets.h"
#include "game/own_files.h"
#include "game/slot42.h"
#include "game/slot42_content.h"
#include "game/weapon_kinds.h"
#include "game/weapon_models.h"

static std::wstring g_dir;
static int g_fail = 0;
static DW6OV_Settings g_settings = {};
#define CHECK(c) \
  do { \
    if (!(c)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
DW6OV_Settings& Get() { return g_settings; }
}
namespace dw6::log {
char g_last[512];  // the last line
void Write(const char* fmt, ...) {
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(g_last, sizeof(g_last), fmt, a);
  std::printf("  log: ");
  std::vprintf(fmt, a);
  std::printf("\n");
  va_end(a);
}
}
#ifdef DW6OV_TEST_NO_PS2
static bool SaveFileDetour(void* target, void* detour, void** original);
#endif
namespace dw6::hooks {
bool WriteMemory(void* p, const void* d, size_t n) { std::memcpy(p, d, n); return true; }
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
// Every function detoured here starts with whole position-independent instructions.
bool Detour(void* target, void* detour, void** original, const char*) {
  const auto t = reinterpret_cast<uint32_t>(target);
#ifdef DW6OV_TEST_NO_PS2
  if (t == 0x610830 || t == 0x610880) return SaveFileDetour(target, detour, original);
#endif
  const int n = t == 0x4EF840 ? 10 : t == 0x423C10 ? 7 : t == 0x4EF5D0 ? 5 : 6;
  auto* tramp = static_cast<uint8_t*>(VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  std::memcpy(tramp, target, n);
  const auto jump = [](uint8_t* at, uint32_t to) {
    at[0] = 0xE9;
    *reinterpret_cast<uint32_t*>(at + 1) = to - reinterpret_cast<uint32_t>(at) - 5;
  };
  jump(tramp + n, t + n);
  jump(static_cast<uint8_t*>(target), reinterpret_cast<uint32_t>(detour));
  *original = tramp;
  return true;
}
}
namespace dw6::game {
static std::vector<std::wstring> g_paths42;
int RegisterVirtualFile(const std::wstring& path) { return g_paths42.push_back(path), static_cast<int>(g_paths42.size()) - 1; }
bool VirtualFileRange(int id, uint32_t* off, uint32_t* size) {
  *off = 0x10000u * (id + 1);
  *size = 100u + id;
  return true;
}
static std::vector<void (*)()> g_when_opened42;
void OnArchiveOpened(void (*call)()) { g_when_opened42.push_back(call); }
bool SaveHooksInstalled() { return true; }
#ifdef DW6OV_TEST_NO_PS2
bool Ps2MapPlayable(int) { return false; }
}
#include "slot42_no_ps2_test.inc"
#else
bool InstallOfficerSites() { return true; }
std::wstring SaveFolderFile(const wchar_t* n) { return g_dir + n; }
uint32_t SaveCrc32(const void* data, size_t n) {
  uint32_t c = ~0u;
  for (size_t i = 0; i < n; ++i) {
    c ^= static_cast<const uint8_t*>(data)[i];
    for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
  }
  return ~c;
}
}
#endif

using namespace dw6::game;
constexpr uint32_t kSize = 0x33D18;
static uint8_t* const live = reinterpret_cast<uint8_t*>(0x7B2A88);
static uint8_t* const staging = reinterpret_cast<uint8_t*>(0x77EAA8);
static uint8_t* const flow = reinterpret_cast<uint8_t*>(0x775018);

static std::vector<uint8_t> Load(const wchar_t* p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}
static uint32_t& U32(uint8_t* p, uint32_t o) { return *reinterpret_cast<uint32_t*>(p + o); }

static uint8_t* RecordOf(int officer) {  // FUN_0060e870
  uint8_t* r;
  __asm {
    mov eax, officer
    mov ecx, 0x7B2A88
    mov edx, 0x60E870
    call edx
    mov r, eax
  }
  return r;
}
static void Commit(uint8_t* src, uint8_t* result, uint8_t* options) {  // FUN_0042cb60, up to 0x42CC94
  __asm {
    push options
    push result
    mov eax, src
    mov edx, 0x42CB60
    call edx
    add esp, 8
  }
}
static int Kingdom(int c) { return reinterpret_cast<int(__cdecl*)(int)>(0x423490)(c); }

#ifdef DW6OV_TEST_NO_PS2
static void ReadSave() { CHECK(CallSaveFile(0x610830, 0) == 0); }
static void WriteSave() { CHECK(CallSaveFile(0x610880, 0) == 0); }
static void DoStore() { CopyAtSite(staging, live, kSize); }
#else
static void ReadSave() { Slot42OnSaveRead(staging); }
static void WriteSave() { Slot42OnSaveWritten(staging); }
static void DoStore() { Slot42BeforeStore(live); std::memcpy(staging, live, kSize); Slot42AfterStore(staging); }
#endif
static void DoLoad() { std::memcpy(live, staging, kSize); Slot42OnSaveLoaded(live); }

#include "slot42_content_test.inc"
#include "slot42_options_test.inc"
#include "slot42_guests_test.inc"

constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up

// The exe's address range is often taken by the time main runs: start a suspended copy of this program and
// reserve the range there first.
static int RunChild(const wchar_t* mode) {
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::wstring cmd = std::wstring(GetCommandLineW()) + L" child:" + mode;
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(self, cmd.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 2;
    const bool ok = VirtualAllocEx(pi.hProcess, reinterpret_cast<void*>(0x400000), kImage, MEM_RESERVE | MEM_COMMIT,
                                   PAGE_EXECUTE_READWRITE) != nullptr;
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
  const std::wstring last = argc > 5 ? argv[argc - 1] : L"";
  if (last.rfind(L"child:", 0) != 0) {
    if (argc < 6 || argc > 9) return 2;
    int bad = 0;
    // InstallSets leaves an ini that switches the sets on: not for the parts after it, nor for the next run in this folder.
    const auto no_sets = [&] { DeleteFileW((std::wstring(argv[3]) + L"\\dw6overhaul.ini").c_str()); };
    no_sets();
    if (g_only_orochi)
      for (const wchar_t* mode : {L"base", L"0", L"1", L"off"}) bad |= RunChild(mode);
    if (g_only_orochi && GetEnvironmentVariableW(L"DW6_REAL_SETS", nullptr, 0)) bad |= RunChild(L"sets");
    if (argc >= 8) {
      for (const wchar_t* mode : {L"orochi", L"both"}) bad |= RunChild(mode);
      if (g_only_orochi && argc == 9)  // the third and fourth, in every mix with the first two; a bit per officer
        for (const wchar_t* mode : {L"m4", L"m5", L"m6", L"m7", L"m8", L"m9", L"m10", L"m11", L"m12", L"m13", L"m14", L"m15",
                                     L"off1", L"back15", L"off2", L"back15", L"off4", L"off7", L"back15", L"off15", L"back15", L"m496", L"m511", L"m512", L"m516", L"m1008", L"m1023"})
          bad |= RunChild(mode);
      if (g_only_orochi && argc == 9)  // moveset sets for Lu Bu, and for Lu Bu and the fourth
        for (const wchar_t* mode : {L"s2", L"s15", L"t15"}) bad |= RunChild(mode);
      no_sets();
      // Own voices: v<who is on>/<who has his file>, hexadecimal, a bit per officer; the letter: see OwnVoicesTest.
      for (const wchar_t* mode : {L"v3/3", L"v3/1", L"v3/2", L"v2/2", L"v2/0", L"v3/1d", L"v3/2d", L"v3/3j", L"v3/3e", L"v3/3k", L"v3/3x"}) bad |= RunChild(mode);
      if (g_only_orochi && argc == 9)  // the third and fourth with their stand-ins' voices, or their own
        for (const wchar_t* mode : {L"vF/3", L"vF/1", L"vE/2", L"vF/3d", L"vF/F", L"v4/4", L"vC/8", L"vF/Fj", L"vF/Fk", L"v1FF/3", L"v1FF/1FF", L"v1F0/1F0j", L"v3FF/3", L"v3FF/3FF", L"v3F0/3F0j"}) bad |= RunChild(mode);
      if (g_only_orochi)
        for (const wchar_t* mode : {L"without", L"damaged", L"none", L"alone"}) bad |= RunChild(mode);
    }
    std::printf(bad ? "FAILED\n" : "every part passed\n");
    return bad;
  }
  const std::wstring mode = last.substr(6);
  setvbuf(stdout, nullptr, _IONBF, 0);
  g_dir = argv[3];
  if (g_dir.back() != L'\\') g_dir += L'\\';
  const auto exe = Load(argv[1]), save = Load(argv[2]);
  if (save.size() < kSize) return std::printf("save.dat is %zu bytes\n", save.size()), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(reinterpret_cast<void*>(0x400000 + sec[i].VirtualAddress), &exe[sec[i].PointerToRawData],
                sec[i].SizeOfRawData);
#ifdef DW6OV_TEST_NO_PS2
  SetSaveFolder();
#endif
  const auto done = [] {
#ifdef DW6OV_TEST_NO_PS2
    SitesTest();
#endif
    std::printf(g_fail ? "%d check(s) FAILED\n" : "all checks passed\n", g_fail);
    return g_fail != 0;
  };
  g_settings.menghuo = 1;
  for (const wchar_t* f : {L"mods\\guests\\menghuo\\body.g1m", L"mods\\guests\\menghuo\\voice.bin", L"save_guests.dat"})
    DeleteFileW((g_dir + f).c_str());
  if (mode == L"sets") {
    wchar_t real[MAX_PATH] = {};
    GetEnvironmentVariableW(L"DW6_REAL_SETS", real, MAX_PATH);
    g_data = argv[4];
    RealSetsTest(real);
    return done();
  }
  if (mode != L"base") {
    if (argc >= 9) {
      if (argc == 10) g_new = argv[8];
      g_kit = argv[7], g_data = argv[4], g_ps2_battles = argv[5];
      for (int up = 0; up < 3; ++up) g_ps2_battles.resize(g_ps2_battles.find_last_of(L"\\/"));
      g_ps2_battles += L"\\ps2\\scenario";
#ifdef DW6OV_TEST_NO_PS2
      g_ps2_battles = L"none";
#endif
      g_units = Load((g_data + L"\\common\\unittype.bin").c_str());
    }
    for (int u = 0; u < 394; ++u) g_old_names.push_back(reinterpret_cast<const char* const*>(0x74F3C8)[u]);
    if (mode == L"both" || mode == L"orochi")
      GuestsTest(save, mode == L"both" ? 3 : 2, argv[6]);
    else if (mode.rfind(L"off", 0) == 0 && mode.size() > 3)
      OffOnTest(_wtoi(mode.c_str() + 3), false);
    else if (mode.rfind(L"back", 0) == 0)
      OffOnTest(_wtoi(mode.c_str() + 4), true);
    else if (mode[0] == L'v')
    {
      wchar_t* end;
      const uint32_t on = wcstoul(&mode[1], &end, 16);
      const std::wstring rest = end + 1;  // a small letter after the number: 'd', 'e' would be digits of it
      const size_t digits = rest.find_first_of(L"dejkx");
      const uint32_t files = wcstoul(rest.substr(0, digits).c_str(), nullptr, 16);
      OwnVoicesTest(on, files, argv[5], digits == std::wstring::npos ? 0 : rest[digits]);
    }
    else if (mode[0] == L's' || mode[0] == L't')
      g_set_lubu = true, g_set_fourth = mode[0] == L't', GuestsTest(save, _wtoi(mode.c_str() + 1), argv[6]);
    else if (mode[0] == L'm')
      GuestsTest(save, _wtoi(mode.c_str() + 1), argv[6]);
    else if (mode == L"without" || mode == L"damaged")
      WithoutTest(true, mode == L"damaged");
    else if (mode == L"none" || mode == L"alone")
      WithoutTest(false, mode != L"none");
    else if (mode == L"off")
      SlotOffTest(Load((std::wstring(argv[4]) + L"\\common\\unittype.bin").c_str()));
    else
      OptionsTest(save, mode[0] == L'1', argc >= 8 ? argv[6] : nullptr);
    return done();
  }
  int before[41];
  for (int c = 0; c < 41; ++c) before[c] = Kingdom(c);

  InstallMovesets();
  InstallSlot42();
  const uint8_t* rec = Slot42Records();
  if (!rec) return std::printf("not installed\n"), 1;

  for (int c = 0; c < 41; ++c) CHECK(Kingdom(c) == before[c]);
  CHECK(Kingdom(41) == 4 && Kingdom(42) == 4);

  *reinterpret_cast<uint8_t**>(0x75C600) = live;  // what FUN_0060e550 returns once the save object exists
  // The game's own constructor on both save objects.
  for (uint8_t* s : {staging, live}) {
    reinterpret_cast<void(__stdcall*)(void*)>(0x60E330)(s);
    Slot42OnNewSave(s);
  }
  int empty = 0;
  for (int i = 0; i < 50; ++i) {  // the constructor ranks stock officers by default
    const uint8_t l = live[0x2BF6 + i * 4 + 2], s = staging[0x2BF6 + i * 4 + 2];
    CHECK(l == s ? l < 41 : l == 42 && s == 41);
    empty += l == 42;
  }
  std::printf("constructor: %d empty ranking lines\n", empty);
  std::printf("constructor: unlocked %u, 1P %u, 2P %u\n", U32(live, 0x334C), U32(live, 0x335C), U32(live, 0x3360));
  CHECK(U32(live, 0x334C) == 42 && U32(staging, 0x334C) == 41);
  CHECK(U32(live, 0x3360) == 42 && U32(staging, 0x3360) == 41);
  CHECK(!std::memcmp(rec, live + 0xB58, 41 * 0xA8));
  CHECK(U32(const_cast<uint8_t*>(rec), 41 * 0xA8 + 8) == 144 && rec[41 * 0xA8 + 0xA4] == 0);
  CHECK(U32(const_cast<uint8_t*>(rec), 41 * 0xA8 + 0x88) == 41);

  // Record getter: every officer in the new table, "none" still falls back to officer 0.
  for (int c = 0; c < 42; ++c) CHECK(RecordOf(c) == rec + c * 0xA8);
  CHECK(RecordOf(42) == rec);

  // The real save: load, check, save again without playing -> the same bytes.
  std::memcpy(staging, save.data(), kSize);
  ReadSave();
  DoLoad();
  CHECK(!std::memcmp(rec, save.data() + 0xB58, 41 * 0xA8));
  std::printf("real save: unlocked %u, 1P %u, 2P %u\n", U32(live, 0x334C), U32(live, 0x335C), U32(live, 0x3360));
  CHECK(U32(live, 0x3360) != 41 && U32(live, 0x334C) != 41);
  for (int i = 0; i < 50; ++i) CHECK(live[0x2BF6 + i * 4 + 2] != 41);
  DoStore();
  CHECK(!std::memcmp(staging, save.data(), kSize));

  // FUN_00404200 loads a player's record from the table: an officer, the added one, none.
  const auto load_player = reinterpret_cast<void(__stdcall*)(void*, int)>(0x404200);
  uint8_t* w = const_cast<uint8_t*>(rec);
  w[41 * 0xA8 + 4] = 77;
  for (int c : {0, 22, 40, 41}) {
    std::memset(flow, 0xCC, 0x150);
    U32(flow, 0x69C) = c;
    load_player(flow, 0);
    CHECK(!std::memcmp(flow, rec + c * 0xA8, 0xA8));
  }
  U32(flow, 0x6A0) = 42;
  load_player(flow, 1);
  CHECK(U32(flow, 0xA8 + 0x88) == 0 && U32(flow, 0x6A8) == 8);

  // Play progress lands in the table only; the save gets it at the next store. Officer 41 as player 1, player
  // 2 absent, a ranking line of his and a truly empty one survive save.dat, which itself holds stock values.
  w[22 * 0xA8 + 0x94] ^= 1;
  // Mythic weapons (mythic_weapons.h): the marker in the upper half of the attributes has to survive a save and a load.
  const uint32_t mythic[2][4] = {{22 * 3, 90, 2, 0x5A4D02DF}, {144, 90, 0, 0x5A4D01FD}};
  for (int i = 0; i < 2; ++i) std::memcpy(w + (i ? 41 : 22) * 0xA8 + 8 + 5 * 16, mythic[i], 16);
  U32(live, 0x335C) = 41;
  live[0x2BF6 + 2] = 41;
  live[0x2BF6 + 4 + 2] = 42;
  DoStore();
  CHECK(staging[0xB58 + 22 * 0xA8 + 0x94] == rec[22 * 0xA8 + 0x94]);
  CHECK(U32(staging, 0x335C) == 41 && U32(staging, 0x3360) == 41 && staging[0x2BF6 + 6] == 41);
  WriteSave();
  std::vector<uint8_t> disk(staging, staging + kSize);
  w[41 * 0xA8 + 4] = 0;
  std::memset(live, 0, kSize);
  ReadSave();
  DoLoad();
  // His files are not there in this half, so his numbers read as "none" (ContentTest has the other half).
  CHECK(U32(live, 0x335C) == 42 && U32(live, 0x3360) == 42);
  CHECK(live[0x2BF6 + 2] == 42 && live[0x2BF6 + 6] == 42 && rec[41 * 0xA8 + 0xA4] == 0);
  CHECK(rec[41 * 0xA8 + 4] == 77);
  for (int i = 0; i < 2; ++i) CHECK(!std::memcmp(rec + (i ? 41 : 22) * 0xA8 + 8 + 5 * 16, mythic[i], 16));

  // The result screen's commit (cut after the part that writes officer records): both players' records go back
  // to the table, and the newly unlocked officer's flag too.
  {
    static const uint8_t kGetFlow[] = {0xB8, 0x18, 0x50, 0x77, 0x00, 0xC3};       // mov eax, flow; ret
    static const uint8_t kEnd[] = {0x5F, 0x5E, 0x5D, 0x5B, 0x59, 0xC3};           // the function's pops; ret
    std::memcpy(reinterpret_cast<void*>(0x404110), kGetFlow, sizeof(kGetFlow));
    std::memcpy(reinterpret_cast<void*>(0x42CC94), kEnd, sizeof(kEnd));
    static uint8_t game[0x400], src[0x400], result[0x600], options[0x400];
    *reinterpret_cast<uint8_t**>(0x75C434) = game;
    U32(game, 0x1F0) = 2;
    std::memset(src, 0x5A, sizeof(src));
    U32(src, 0x88) = 41;
    U32(src, 0xA8 + 0x88) = 7;
    U32(result, 0x4B8) = 18;
    w[18 * 0xA8 + 0xA4] = 0;
    uint8_t zero[0xA8];
    std::memcpy(zero, rec, sizeof(zero));
    Commit(src, result, options);
    CHECK(!std::memcmp(rec + 41 * 0xA8, src, 0xA8) && !std::memcmp(rec + 7 * 0xA8, src + 0xA8, 0xA8));
    CHECK(!std::memcmp(flow, src, 2 * 0xA8));
    CHECK(rec[18 * 0xA8 + 0xA4] == 1 && !std::memcmp(zero, rec, sizeof(zero)));
    U32(result, 0x4B8) = 42;  // nothing unlocked
    std::vector<uint8_t> all(rec, rec + 42 * 0xA8);
    Commit(src, result, options);
    CHECK(!std::memcmp(all.data(), rec, all.size()));
  }

  // Another save.dat (a backup): his progress stays, the notes about numbers do not.
  std::memcpy(staging, save.data(), kSize);
  U32(staging, 0x335C) = 41;
  staging[0x100] ^= 1;
  ReadSave();
  DoLoad();
  CHECK(U32(live, 0x335C) == 42 && rec[41 * 0xA8 + 4] == 77);

  // A damaged side file is ignored.
  {
    std::fstream f(g_dir + L"save_guests.dat", std::ios::in | std::ios::out | std::ios::binary);
    f.seekp(200);
    f.put('\x55');
  }
  ReadSave();
  DoLoad();
  CHECK(rec[41 * 0xA8 + 4] == 0);

  ContentTest(exe, argv[4], argv[5]);
  return done();
}
