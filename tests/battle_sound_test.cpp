// Offline test of a battle's sound loading: the game's own FUN_00598910 with the player's real sound files.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /I src /I include tests\battle_sound_test.cpp
//      src\game\slot42_voice.cpp src\game\battle_sound.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   battle_sound_test.exe <game folder> <extracted/pc> [stock | sounds.bin of a moveset set [alone]]
//
// Loads the sound of every battle one after the other in one process, as in one long session: with each added
// officer as the player and without any. Checks that each voice bank of the battle is there and complete, that the
// stage sounds are there, and that nothing leaks. Then the same with loads that fail (game/battle_sound.cpp).
// "stock": without battle_sound.cpp, only the first part.  "alone": no added officers, so only the set changes the sound code.
#include "game_exe.h"

#include <cstdarg>
#include <map>
#include <set>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#ifndef NO_GUARD
#include "game/battle_sound.h"
#else
static bool InstallBattleSound() { return true; }
#endif
#include "game/game.h"
#include "game/slot42_guests.h"
#include "game/slot42_voice.h"

static std::wstring g_dir;
static DW6OV_Settings g_settings = {};
static int g_fail = 0;
static std::string g_log;
static bool g_quiet = false;
#define CHECK(c) \
  do { \
    if (!(c) && ++g_fail < 40) std::printf("FAIL line %d: %s\n", __LINE__, #c); \
  } while (0)

using Bytes = std::vector<uint8_t>;
static Bytes Load(const std::wstring& path) {
  std::ifstream f(path, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}
struct FileInArchive {
  Bytes data;
  uint32_t offset;
};
static std::vector<FileInArchive> g_files;  // the guests' voice files, one behind the other past 2 GB like in the game

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
DW6OV_Settings& Get() { return g_settings; }
}
namespace dw6::log {
void Write(const char* fmt, ...) {
  char line[1024];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof(line), fmt, a);
  va_end(a);
  g_log += line, g_log += '\n';
  if (!g_quiet) std::printf("  log: %s\n", line);
}
}
namespace dw6::hooks {
bool WriteMemory(void* p, const void* d, size_t n) { return std::memcpy(p, d, n), true; }
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return !std::memcmp(reinterpret_cast<void*>(a), e, n); }
}
namespace dw6::game {
int RegisterVirtualFile(const std::wstring& path) {
  const uint32_t at = g_files.empty() ? 0x82100800 : (g_files.back().offset + uint32_t(g_files.back().data.size()) + 0x7FF) & ~0x7FFu;
  g_files.push_back({Load(path), at});
  return static_cast<int>(g_files.size()) - 1;
}
bool VirtualFileRange(int id, uint32_t* offset, uint32_t* size) {
  *offset = g_files[id].offset, *size = static_cast<uint32_t>(g_files[id].data.size());
  return true;
}
static void (*g_opened)() = nullptr;
void OnArchiveOpened(void (*call)()) { g_opened = call; }
}

// ---- stand-ins for the archive, the sound pool and the sound player ----------------------------------------------
struct LinkEntry {
  uint32_t size, offset, packed, extra, unused;
};
static LinkEntry* const g_table = reinterpret_cast<LinkEntry*>(0x775808 + 0x240);
static std::map<uint32_t, Bytes> g_entries;  // the stock files that are needed
static int g_reads = 0;
static std::set<int> g_bad_reads;            // which of the following reads fail
static bool g_all_reads_fail = false;
static void* __cdecl ReadEntry(uint32_t entry, void* to, uint32_t offset, uint32_t size) {
  const int n = g_reads++;
  if (g_all_reads_fail || g_bad_reads.count(n)) return nullptr;
  if (offset >= g_table[entry].size) offset = 0;
  const uint32_t left = g_table[entry].size - offset;
  if (!size || size > left) size = left;
  const uint8_t* from = nullptr;
  if (const auto it = g_entries.find(entry); it != g_entries.end()) {
    from = it->second.data() + offset;
  } else {
    const uint32_t at = g_table[entry].offset + offset;
    for (const auto& f : g_files)
      if (at >= f.offset && at + size <= f.offset + f.data.size()) from = f.data.data() + (at - f.offset);
  }
  if (!from) {
    ++g_fail;
    std::printf("FAIL: read outside every file: entry %#x, offset %#x, size %#x\n", entry, offset, size);
    return nullptr;
  }
  if (!to) to = std::malloc(size);
  return std::memcpy(to, from, size);
}
static void __cdecl FreeTemporary(void* p) { std::free(p); }

constexpr uint32_t kPool = 0x3080000;
static std::map<uint8_t*, uint32_t> g_used;  // first fit, like a heap that never moves a block
static uint8_t* g_pool;
static uint32_t g_most = 0;
static uint32_t Used() {
  uint32_t n = 0;
  for (const auto& [p, size] : g_used) n += size;
  return n;
}
static void* __fastcall PoolAllocate(void*, void*, uint32_t size) {
  size = (size + 0x2F) & ~0x1Fu;
  uint8_t* at = g_pool;
  for (const auto& [p, n] : g_used) {
    if (static_cast<uint32_t>(p - at) >= size) break;
    at = p + n;
  }
  if (at + size > g_pool + kPool) return nullptr;
  g_used[at] = size;
  g_most = (std::max)(g_most, Used());
  return at;
}
static void __fastcall PoolFree(void*, void*, void* p) {
  if (!g_used.erase(static_cast<uint8_t*>(p))) ++g_fail, std::printf("FAIL: %p is not from the sound pool\n", p);
}

// What the player holds: two objects per place; it counts itself as a user of both.
struct Sound {
  void** vtable;
  int users;
  void* unused;
  uint8_t* data;
};
static Sound* g_playing[6][16][2];
static void Drop(Sound* s) {
  if (s && --s->users == 0) reinterpret_cast<void(__thiscall*)(Sound*)>(s->vtable[1])(s);
}
static char __fastcall Register(void*, void*, uint32_t port, uint32_t slot, Sound* head, Sound* data) {
  CHECK(port < 6 && slot < 16 && !g_playing[port][slot][0]);
  g_playing[port][slot][0] = head, g_playing[port][slot][1] = data;
  ++head->users, ++data->users;
  return 1;
}
static char __fastcall Unregister(void*, void*, uint32_t port, uint32_t slot) {
  for (Sound*& s : g_playing[port][slot]) Drop(s), s = nullptr;
  return 1;
}
static uint32_t Ptr32(const void* p) { return reinterpret_cast<uint32_t>(p); }
static void __cdecl Nothing() {}
static void __stdcall Nothing1(uint32_t) {}

static void Jump(uint32_t va, const void* to) {
  auto* p = reinterpret_cast<uint8_t*>(va);
  p[0] = 0xE9;
  *reinterpret_cast<uint32_t*>(p + 1) = reinterpret_cast<uint32_t>(to) - va - 5;
}

// ---- the battles -------------------------------------------------------------------------------------------------
static int32_t (*const g_units)[18] = reinterpret_cast<int32_t(*)[18]>(0x76AC28);
static uint32_t g_manager[0x800];
static uint32_t*& g_battle = *reinterpret_cast<uint32_t**>(0x75C5A0);
struct Battle {
  int number;
  std::vector<uint32_t> units;
};
static std::vector<Battle> Battles(const std::wstring& stock) {
  std::vector<Battle> all;
  for (int n = 0; n < 64; ++n) {
    wchar_t name[32];
    swprintf_s(name, L"%02dsn_e.bin", n);
    Bytes d = Load(g_dir + L"mods\\ps2\\scenario\\" + name);
    if (n < 51) d = Load(g_dir + L"mods\\scenario\\" + name);
    if (d.empty()) d = Load(stock + L"\\scenario\\" + name);
    if (d.size() < 64) continue;
    const auto at = [&](uint32_t o) { return *reinterpret_cast<const uint32_t*>(&d[o]); };
    Battle b{n, {}};
    for (uint32_t i = 0; i < 36; ++i)
      for (uint32_t k = 12; k < 32; k += 2)
        if (const uint32_t u = at(at(12) + i * 128 + k * 4); u < 467) b.units.push_back(u);
    all.push_back(b);
  }
  return all;
}
static void Start(const std::vector<uint32_t>& units, int map) {
  static std::vector<uint8_t> state(0x80000);
  static std::vector<uint32_t> list;
  list = units;
  *reinterpret_cast<uint8_t**>(0x75C430) = state.data();
  *reinterpret_cast<uint32_t*>(&state[0x71E44]) = static_cast<uint32_t>(list.size());
  *reinterpret_cast<uint32_t**>(&state[0x71E3C]) = list.data();
  *reinterpret_cast<int*>(0x775018 + 0x6AC) = map;
  reinterpret_cast<void (*)()>(0x598910)();
}
static void End() {  // as the game calls it, so with Hook_END once that is there
  reinterpret_cast<void (*)()>(*reinterpret_cast<int32_t*>(0x40A18B) + 0x40A18F)();
  PoolFree(nullptr, nullptr, g_battle);  // its owner does that
  g_battle = nullptr;
}
static int Place(uint32_t bank) {
  for (int i = 3 * 16; i < 6 * 16; ++i) if (g_manager[3 + i] == bank) return i;
  return -1;
}
static bool Whole(uint32_t bank) {  // registered, and the sizes in its two files are those of the files
  const int i = Place(bank);
  if (i < 0) return false;
  Sound* const* s = g_playing[i / 16][i % 16];
  return s[0] && s[1] && s[0]->data && s[1]->data && *reinterpret_cast<uint16_t*>(s[0]->data + 2) != 0xCDCD;
}
static bool Voiced(int guest) {  // an added officer without a voice file is silent and has no bank
  uint32_t offset, size;
  return dw6::game::VoiceBankSource(13 + dw6::game::VoiceGroupOf(guest), 0, &offset, &size);
}
static bool Silent(int32_t group) {
  for (int g = 0; g < dw6::game::kGuests; ++g) if (group == dw6::game::VoiceGroupOf(g)) return !Voiced(g);
  return false;
}
static bool g_set_sounds = false;
static std::set<uint32_t> BanksOf(const std::vector<uint32_t>& units) {
  std::set<uint32_t> want;
  if (g_set_sounds) want.insert(dw6::game::kSetSoundBank);
  for (const uint32_t u : units) {
    const int32_t g = g_units[u][2];
    if (g >= 0 && g != 51 && g != 54 && !Silent(g)) want.insert(13 + g);
  }
  return want;
}

// Each cue of a set leads to a sound in its bank, which goes at the end of the battle.
static void SetCues(const std::vector<uint32_t>& units) {
  Start(units, 0);
  const int at = Place(dw6::game::kSetSoundBank);
  CHECK(at >= 5 * 16);
  const uint8_t* const head = g_playing[at / 16][at % 16][0]->data;
  int found = 0;
  for (uint32_t cue = 0x102; cue <= 0x104; ++cue) {
    uint32_t sound = 0, place[5] = {};
    uint8_t ok = 0;
    __asm {
      pushad
      mov eax, cue
      mov ecx, dword ptr ds:[0x59E330]
      mov eax, [ecx + eax * 4]
      mov sound, eax
      lea ecx, place
      mov edi, esp
      push ecx
      push eax
      mov eax, offset g_manager
      mov edx, 0x59CB90
      call edx
      mov esp, edi
      mov ok, al
      popad
    }
    if (sound == 0x53E) continue;
    ++found;
    const uint32_t record = *reinterpret_cast<const uint32_t*>(head + 8 + 4 * place[2]);
    CHECK(ok && place[0] == uint32_t(at / 16) && place[1] == uint32_t(at % 16) && place[2] < *reinterpret_cast<const uint16_t*>(head + 2) && record);
    std::printf("cue %#x: sound %u, port %u, slot %u, place %u, %u bytes at %u Hz, volume %d\n", cue, sound, place[0], place[1], place[2],
                *reinterpret_cast<const uint32_t*>(head + record + 24), *reinterpret_cast<const uint16_t*>(head + record + 4),
                *reinterpret_cast<const int16_t*>(head + record + 34));
  }
  CHECK(found > 0);
  End();
  CHECK(Place(dw6::game::kSetSoundBank) < 0);
}

int main(int argc, char** argv) {
  if (argc < 3) return 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  const bool stock = argc > 4 && !std::strcmp(argv[3], "stock");
  const std::string game = argv[1], pc = argv[2];
  g_dir = std::wstring(game.begin(), game.end()) + L"\\";
  const std::wstring files(pc.begin(), pc.end());
  if (!MapExe((game + "\\DW6_WIN.exe").c_str())) return 2;

  // The archive: se.bin is entry 2, its index entry 1, the stage sounds from 0x385 on.
  g_entries[1] = Load(g_dir + L"mods\\sound\\se\\seidx.bin");  // the index belongs to its se.bin
  if (g_entries[1].empty()) g_entries[1] = Load(files + L"\\sound\\se\\seidx.bin");
  g_entries[2] = Load(g_dir + L"mods\\sound\\se\\se.bin");
  if (g_entries[2].empty()) g_entries[2] = Load(files + L"\\sound\\se\\se.bin");
  for (uint32_t map = 0; map < 23; ++map) {
    wchar_t name[32];
    swprintf_s(name, L"sndstg%02u.bin", map);
    Bytes d = Load(g_dir + L"mods\\sound\\sndstg\\" + name);
    if (d.empty()) d = Load(files + L"\\sound\\sndstg\\" + name);
    g_entries[0x385 + map] = d;
  }
  *reinterpret_cast<uint32_t*>(0x77D634) |= 1;
  *reinterpret_cast<uint32_t*>(0x75C3E4) = 0x775808;
  for (const auto& [n, d] : g_entries) {
    if (d.empty()) return std::printf("no file for entry %#x\n", n), 2;
    g_table[n] = {static_cast<uint32_t>(d.size()), 0, 0, 0, 0};
  }
  // The sound pool ([0x75A070] + 0xC) and the sound player.
  g_pool = static_cast<uint8_t*>(VirtualAlloc(nullptr, kPool, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  static void* pool_table[12] = {};
  pool_table[5] = pool_table[7] = reinterpret_cast<void*>(PoolAllocate);
  pool_table[10] = reinterpret_cast<void*>(PoolFree);
  static uint32_t owner[16];
  owner[3] = reinterpret_cast<uint32_t>(pool_table);
  *reinterpret_cast<uint32_t**>(0x75A070) = owner;
  Jump(0x4026A0, &ReadEntry), Jump(0x4E7BA0, &FreeTemporary);
  Jump(0x686600, &Register), Jump(0x6866D0, &Unregister);
  Jump(0x59B310, &Nothing1), Jump(0x59D2F0, &Nothing1), Jump(0x59F040, &Nothing), Jump(0x59E620, &Nothing);
  *reinterpret_cast<uint8_t*>(0x7756D8) |= 1;  // the scenario state is constructed
  *reinterpret_cast<uint8_t*>(0x772F80) |= 1;  // so is the unit table
  *reinterpret_cast<uint32_t*>(0x75C408) = 0x77E658;  // the application object: +0x48 = closing

  // The officers, as slot42_content.cpp sets them up.
  const Bytes units = Load(g_dir + L"mods\\common\\unittype.bin");
  std::memcpy(g_units, units.data(), (std::min)(units.size(), size_t{467 * 72}));
  using namespace dw6::game;
  const bool alone = argc > 5 && !std::strcmp(argv[4], "alone");
  const uint32_t guests = alone ? 0 : (1u << kGuests) - 1;
  CHECK(InstallSlot42Voice(guests) == !alone);
  if (!stock) CHECK(InstallBattleSound());
  for (int g = 0; g < kGuests; ++g) {
    std::memcpy(g_units[41 + g], g_units[kGuestTable[g].stand_in], 72);
    g_units[41 + g][2] = Slot42VoiceGroup(g, g_units, 467, kGuestTable[g].stand_in);
    std::printf("%s: group %d\n", kGuestTable[g].key, g_units[41 + g][2]);
  }

  if (argc > 4 && !stock) {
    const std::string sounds = argv[3];
    g_set_sounds = InstallSetSounds("test", std::wstring(sounds.begin(), sounds.end()));
    CHECK(g_set_sounds && g_opened);
    CHECK(!InstallSetSounds("another", std::wstring(sounds.begin(), sounds.end())));  // one at a time
    if (g_opened) g_opened();
  }

  // As at the start of the game: the index, then the banks that always stay.
  std::memset(g_manager, 0xFF, 0x60 * 4 + 12);
  g_manager[1] = 0x1000, g_manager[2] = reinterpret_cast<uint32_t>(g_entries[1].data());
  *reinterpret_cast<uint32_t**>(0x75C5A8) = g_manager;
  reinterpret_cast<void(__stdcall*)(uint32_t*)>(0x59CB20)(g_manager);
  const uint32_t at_start = Used();
  std::printf("sound pool: %.1f of %.1f MB after the start\n", at_start / 1048576.0, kPool / 1048576.0);
  g_quiet = true;

  const auto battles = Battles(files);
  CHECK(battles.size() > 50);
  int done = 0;
  std::set<uint32_t> stay;  // the added officers' banks stay for the session
  const auto check = [&](const std::vector<uint32_t>& list, const char* what) {
    bool good = g_battle && g_battle[0x98 / 4];
    if (!good) std::printf("  %s: no stage sounds\n", what);
    for (const uint32_t bank : BanksOf(list))
      if (!Whole(bank)) good = false, std::printf("  %s: voice bank %u is missing\n", what, bank);
    CHECK(good);
    ++done;
  };
  for (int player = -1; player < (alone ? 0 : kGuests); ++player)
    for (const Battle& b : battles) {
      auto list = b.units;
      if (player >= 0) list.insert(list.begin(), 41 + player);
      Start(list, b.number % 23);
      check(list, ("battle " + std::to_string(b.number) + " with " + (player < 0 ? "nobody" : kGuestTable[player].key)).c_str());
      End();
    }
  std::printf("%d battles, at most %.1f MB of the pool, %.1f MB stay\n", done, g_most / 1048576.0, Used() / 1048576.0);
  if (g_set_sounds) SetCues(battles[0].units);
  CHECK(Used() == at_start || stock);
  g_log.clear();
#ifndef NO_GUARD
  if (!stock && !alone) {
#include "battle_sound_fail_test.inc"
  }
#endif
  std::printf(g_fail ? "%d check(s) FAILED\n" : "all checks passed\n", g_fail);
  return g_fail != 0;
}
