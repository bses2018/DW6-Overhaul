// Does the overhaul take the saves that the launcher's save editor has written? Runs the DLL's own loading code
// (src/game/slot42.cpp, included here so that its state can be looked at) and the game's own level code on them.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /D_CRT_SECURE_NO_WARNINGS /I src /I include tests\save_edit_dll_test.cpp
//      /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   save_edit_dll_test.exe <DW6_WIN.exe> <work folder of save_edit_test.exe, or of ps2_save_test.exe>
//
// The DLL answers a side file that does not fit only with a line in its log (it drops the notes about officer numbers and goes
// on), so the lines are what is checked here, with a set that does not fit as the counter-test. All added officers count as installed.
#include "../src/game/slot42.cpp"

#include <cstdarg>
#include <cstdio>
#include <fstream>
#include <vector>

using namespace dw6::game;
static int g_fail = 0;
static std::wstring g_dir;
static std::string g_log;
static DW6OV_Settings g_settings = {};
#define CHECK(...) \
  do { \
    if (!(__VA_ARGS__)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #__VA_ARGS__); } \
  } while (0)

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
DW6OV_Settings& Get() { return g_settings; }
}
namespace dw6::log {
void Write(const char* fmt, ...) {
  char line[1024];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_log += std::string(line) + "\n";
}
}
namespace dw6::hooks {
bool WriteMemory(void* p, const void* d, size_t n) { return std::memcpy(p, d, n), true; }
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return !std::memcmp(reinterpret_cast<void*>(a), e, n); }
bool Detour(void*, void*, void**, const char*) { return false; }
}
namespace dw6::game {
bool SaveHooksInstalled() { return true; }
bool InstallOfficerSites() { return true; }
void InstallYiJiName() {}
std::wstring SaveFolderFile(const wchar_t* n) { return g_dir + n; }
uint32_t SaveCrc32(const void* data, size_t n) {
  uint32_t c = ~0u;
  for (size_t i = 0; i < n; ++i) {
    c ^= static_cast<const uint8_t*>(data)[i];
    for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
  }
  return ~c;
}
bool Slot42GuestActive(int officer) { return officer >= kStockOfficers && officer < kStockOfficers + kGuests; }
int Slot42LastOfficer() { return kStockOfficers + kGuests - 1; }
uint32_t Slot42GuestsInstalled(uint32_t guests) { return guests; }
bool InstallSlot42Content(uint32_t) { return true; }
}

static auto* const live = reinterpret_cast<uint8_t*>(0x7B2A88);
static auto* const staging = reinterpret_cast<uint8_t*>(0x77EAA8);

static std::vector<char> Load(const std::wstring& p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}

// FUN_0060e100: gives the officer the level that belongs to the experience. 1: a new one. The record is in esi.
static int LevelUp(uint8_t* record) {
  int r;
  __asm {
    push esi
    mov esi, record
    mov eax, 0x0060E100
    call eax
    pop esi
    mov r, eax
  }
  return r & 0xFF;  // al
}

static bool ReadSet(const std::wstring& folder, bool spoil = false) {
  g_dir = folder;
  const auto save = Load(folder + L"save.dat");
  if (save.size() != kSaveSize) return std::printf("%ls: no save.dat\n", folder.c_str()), ++g_fail, false;
  std::memcpy(staging, save.data(), save.size());
  if (spoil) staging[0x2BE8] ^= 1;  // a letter of the player's name
  g_log.clear();
  Slot42OnSaveRead(staging);
  const std::string read = g_log;
  std::memcpy(live, staging, kSaveSize);
  Slot42OnSaveLoaded(live);
  g_log = read;
  return true;
}

// The sets of ps2_save_test, with a PS2 save brought over: the DLL has nothing to say, and every level is the one of its experience.
static int Imported(const std::wstring& work) {
  int sets = 0, officers = 0;
  for (; GetFileAttributesW((work + L"\\imported_" + std::to_wstring(sets)).c_str()) != INVALID_FILE_ATTRIBUTES; ++sets) {
    if (!ReadSet(work + L"\\imported_" + std::to_wstring(sets) + L"\\")) continue;
    std::string log;  // a player without added officers has no file of them: the DLL notes that, and nothing else
    for (const char* file : {"save_guests.dat", "save_guests2.dat"})
      if (Load(g_dir + std::wstring(file, file + std::strlen(file))).empty()) log += std::string("slot42: no usable ") + file + " (missing) - its officers start fresh\n";
    CHECK(g_log == log);
    if (g_log != log) std::printf("  set %d: %s\n", sets, g_log.c_str());
    const uint32_t crc = SaveCrc32(staging, kSaveSize);
    if (!Load(g_dir + L"save_guests.dat").empty()) CHECK(g_staging[0].save_crc == crc);
    for (int o = 0; o < kStockOfficers; ++o) {
      uint8_t copy[kOfficerRecord];
      const uint8_t* r = live + 0xB58 + o * kOfficerRecord;
      std::memcpy(copy, r, sizeof copy);
      CHECK(LevelUp(copy) == 0 && !std::memcmp(copy, r, sizeof copy));
      if (!Field(copy, kRecLevel)) continue;
      const uint32_t level = Field(copy, kRecLevel);
      Field(copy, kRecLevel) = 0, Field(copy, kRecTitle) = 0;
      CHECK(LevelUp(copy) == 1 && Field(copy, kRecLevel) == level);
      ++officers;
    }
  }
  if (sets) std::printf("%d sets with a PS2 save brought over, %d officers above level 1\n", sets, officers);
  return sets;
}

static void Test(const std::wstring& work) {
  g_active = true, g_nobody = kStockOfficers + kGuests;
  if (Imported(work)) return;
  // The counter-test: the line that must not come.
  if (!ReadSet(work + L"\\dll_after\\", true)) return;
  CHECK(g_log.find("save.dat is not the one save_guests.dat") != std::string::npos && g_log.find("not the one save_guests2.dat") != std::string::npos);

  if (!ReadSet(work + L"\\dll_before\\")) return;
  CHECK(g_log.empty());
  static uint8_t before[sizeof g_records];
  std::memcpy(before, g_records, sizeof before);

  if (!ReadSet(work + L"\\dll_after\\")) return;
  std::printf("the DLL's log after the edited set: \"%s\"\n", g_log.c_str());
  CHECK(g_log.empty());
  const uint32_t crc = SaveCrc32(staging, kSaveSize);
  for (const GuestFile& f : g_staging) CHECK(f.save_crc == crc);
  const struct { int officer; uint32_t level; } edited[] = {{3, 9}, {23, 20}, {43, 9}, {48, 33}, {49, 50}};
  for (int o = 0; o < kStockOfficers + kGuests; ++o) {
    uint8_t* r = g_records + o * kOfficerRecord;
    uint32_t level = 0;
    for (const auto& e : edited)
      if (e.officer == o) level = e.level;
    if (!level) {
      CHECK(!std::memcmp(r, before + o * kOfficerRecord, kOfficerRecord));
      continue;
    }
    CHECK(Field(r, kRecLevel) == level - 1 && r[kRecOpen]);
    // The game's own rule: the experience gives this level and no other; with one point less than the next step nothing
    // happens, at the step the officer goes up by one.
    uint8_t copy[kOfficerRecord];
    std::memcpy(copy, r, sizeof copy);
    CHECK(LevelUp(copy) == 0 && !std::memcmp(copy, r, sizeof copy));
    if (level > 1) {
      std::memcpy(copy, r, sizeof copy);
      Field(copy, kRecLevel) = 0, Field(copy, kRecTitle) = 0;
      CHECK(LevelUp(copy) == 1 && Field(copy, kRecLevel) == level - 1);
      Field(copy, kRecLevel) = 0, Field(copy, kRecTitle) = 0, Field(copy, kRecExp) = Field(r, kRecExp) - 1;
      LevelUp(copy);
      CHECK(Field(copy, kRecLevel) == level - 2);
    }
  }
  // Saved again by the DLL without a change: the same bytes in the files of the added officers.
  const auto one = Load(g_dir + L"save_guests.dat"), two = Load(g_dir + L"save_guests2.dat"), save = Load(g_dir + L"save.dat");
  const auto store = [&] {
    Slot42BeforeStore(live), std::memcpy(staging, live, kSaveSize), Slot42AfterStore(staging);
    Slot42OnSaveWritten(staging);
    CHECK(!std::memcmp(staging, save.data(), kSaveSize));
    const auto one_now = Load(g_dir + L"save_guests.dat"), two_now = Load(g_dir + L"save_guests2.dat");
    for (int o = 41; o < 41 + kGuests; ++o) {  // the "unlocked" flag may be set by now
      const auto &was = o < 49 ? one : two, &is = o < 49 ? one_now : two_now;
      const size_t at = 0x4C + (o - 41) % 8 * kOfficerRecord;
      CHECK(!std::memcmp(&was[at + 0x10], &is[at + 0x10], kRecOpen - 0x10));
    }
    CHECK(!std::memcmp(one.data(), one_now.data(), 0x4C) && !std::memcmp(two.data(), two_now.data(), 0x4C));
  };
  store();
}

static int RunChild() {
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int attempt = 0; attempt < 20; ++attempt) {  // the exe's addresses are often taken by the time main runs
    std::wstring cmd = std::wstring(GetCommandLineW()) + L" child";
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(self, cmd.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) return 2;
    const bool ok = VirtualAllocEx(pi.hProcess, reinterpret_cast<void*>(0x400000), 0x3F4000, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE) != nullptr;
    DWORD code = 2;
    if (ok) ResumeThread(pi.hThread), WaitForSingleObject(pi.hProcess, INFINITE), GetExitCodeProcess(pi.hProcess, &code);
    else TerminateProcess(pi.hProcess, 2);
    CloseHandle(pi.hThread), CloseHandle(pi.hProcess);
    if (ok) return static_cast<int>(code);
  }
  return std::printf("0x400000 could not be reserved\n"), 2;
}

int wmain(int argc, wchar_t** argv) {
  if (argc == 3) return RunChild();
  if (argc != 4) return std::printf("save_edit_dll_test <DW6_WIN.exe> <work folder of save_edit_test or ps2_save_test>\n"), 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  const auto exe = Load(argv[1]);
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(reinterpret_cast<void*>(0x400000 + sec[i].VirtualAddress), &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  Test(argv[2]);
  std::printf(g_fail ? "%d check(s) FAILED\n" : "all checks passed\n", g_fail);
  return g_fail != 0;
}
