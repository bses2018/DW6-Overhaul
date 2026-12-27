// Offline test of game/evolved_aura.cpp (the auras of the evolved outfit) with game/renbu_musou.cpp and
// game/extra_outfits.cpp against the real game code.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\evolved_aura_test.cpp
//      src\game\renbu_musou.cpp src\game\transform_clip.cpp src\game\outfit_diamonds.cpp src\game\outfit_files.cpp
//      gdiplus.lib d3d9.lib user32.lib /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   evolved_aura_test.exe <DW6_WIN.exe> <extracted/pc/effect> <empty work folder> [folder with <officer>/8/aura.txt]
//
// Maps the exe's sections at 0x400000, builds the real pools of effects 170 and 171 from effg1e.bin with the game's own
// loader, and runs the game's code for the slots: the opener FUN_00574310, the update pass FUN_00576920, the closing
// FUN_00574140, the spawn FUN_0058D790 and the particle step. PlayerFrame is called at the address that the patch at
// 0x57DE74 calls. Stand-ins are the memory heap, rand, the slope of the ground, the model (one bone table) and the release of an instance whose
// particles are gone. Colours are read from the particles.
#include <windows.h>

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

// Both files have a helper of this name.
#define At ExtraAt
#include "game/extra_outfits.cpp"
#undef At
#define At AuraAt
#include "game/evolved_aura.cpp"
#undef At

static std::wstring g_dir;
static std::string g_log;
static std::string g_colours;  // a folder with colour files, if there is one to check
static int g_fail = 0, g_checks = 0;
#define CHECK(c) \
  do { \
    ++g_checks; \
    if (!(c)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

namespace dw6::config {
const std::wstring& GameDir() { return g_dir; }
DW6OV_Settings& Get() {
  static DW6OV_Settings s = {};
  return s;
}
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
bool Matches(uintptr_t at, const uint8_t* want, size_t n) { return !std::memcmp(reinterpret_cast<void*>(at), want, n); }
bool WriteMemory(void* at, const void* data, size_t n) { return std::memcpy(at, data, n) != nullptr; }
bool Detour(void*, void*, void**, const char*) { return true; }
}
namespace dw6::game {
const uint8_t* Slot42Records() { return nullptr; }
bool Slot42GuestActive(int officer) { return officer > kStockOfficers && officer < kStockOfficers + 10; }  // all but Meng Huo
std::wstring SaveFolderFile(const wchar_t* name) { return g_dir + name; }
uint32_t SaveCrc32(const void*, uint32_t) { return 0; }
}

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;
template <typename T>
static T& Mem(uintptr_t a) { return *reinterpret_cast<T*>(a); }
static uint32_t Adr(const void* p) { return reinterpret_cast<uint32_t>(p); }

// ---- the made-up world ------------------------------------------------------------------------------------------
static uint8_t g_manager[0x10000];              // [0x75C594]
static uint8_t* const g_slots = g_manager + 0x2F84;  // the attached effects: 150 slots of 0x30 bytes at +4
static uint8_t g_battle[0x100], g_units[0x8000], g_flow[0x1000];
static uint8_t* Unit(int i) { return g_units + 0xE30 + i * 0x2F0; }  // 0 and 1: the players' places
static std::vector<uint8_t> g_fix;
static std::vector<uint32_t> g_pool[2];
constexpr uint32_t kIds[2] = {170, 171};

static std::vector<void*> g_memory;  // of the present pools
static void* New(size_t n) { return g_memory.emplace_back(std::calloc(1, n + 16)); }
static void* __fastcall Alloc(void*, void*, uint32_t n) { return New(n); }
static void __fastcall Release(void*, void*, void*) {}
static int __cdecl Rand() { return std::rand(); }
static void* g_heap_table[16];
static void** g_heap = g_heap_table;

static std::vector<uint8_t> Load(const std::string& p) {
  std::ifstream f(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}

static uint32_t MakeInstance(uint32_t id, const std::vector<uint8_t>& record) {
  auto* object = static_cast<uint8_t*>(New(0x20 + 0xA0));
  Mem<uint32_t>(Adr(object) + 0x18) = 1;
  Mem<uint32_t>(Adr(object) + 0x20) = 0x6E5A68;
  auto* page = static_cast<uint8_t*>(New(0x20 + (1 << 22)));
  Mem<void*>(Adr(page) + 0x18) = &g_heap;
  page[0x20] = 22, page[0x22] = 1;
  Mem<uint32_t>(Adr(page) + 0x24) = 1u << 22;
  reinterpret_cast<void*(__thiscall*)(void*, const void*, void*, void*)>(0x6300F0)(object + 0x20, &record[0x14], &g_heap,
                                                                                 page + 0x20);
  auto* instance = static_cast<uint8_t*>(New(0x40));
  Mem<uint32_t>(Adr(instance) + 4) = id;
  Mem<void*>(Adr(instance) + 0x14) = object;
  return Adr(instance);
}

static std::vector<uint8_t> g_record[2];
static void MakePools() {
  for (void* p : g_memory) std::free(p);
  g_memory.clear();
  for (int e = 0; e < 2; ++e) {
    const uint32_t id = kIds[e], count = Mem<uint32_t>(Adr(&g_fix[0x200]) + id * 8);
    g_pool[e].clear();
    for (uint32_t i = 0; i < count; ++i) g_pool[e].push_back(MakeInstance(id, g_record[e]));
    Mem<uint32_t*>(Adr(g_manager) + 0x500 + id * 4) = g_pool[e].data();
  }
}

static uint32_t Effect(uint32_t instance) {
  return Mem<uint32_t>(Mem<uint32_t>(Mem<uint32_t>(instance + 0x14) + 0x20 + 0x68));
}
static uint32_t Item(uint32_t base, int i) {
  const uint32_t at = base + Mem<int>(base) + 4 * i;
  return at + Mem<int>(at);
}
static uint32_t Header(uint32_t instance, int sprite) {
  const uint32_t s = Item(Mem<uint32_t>(Effect(instance) + 0x70) + 0x20, sprite);
  return s + 0x14 + Mem<int>(s + 0x14);
}
static uint32_t Base(uint32_t instance, int sprite) { return Mem<uint32_t>(Header(instance, sprite) + 0x20); }

static std::vector<uint32_t> Records(uint32_t s) {
  std::vector<uint32_t> out;
  for (uint32_t pool = Mem<uint32_t>(s + 0x104); pool; pool = Mem<uint32_t>(pool + 0x14))
    for (uint32_t q = Mem<uint32_t>(pool + 0x1C); q; q = Mem<uint32_t>(q + 0xC)) out.push_back(q);
  return out;
}
static std::vector<uint32_t> Particles(uint32_t instance, int sprite) {
  auto out = Records(Item(Mem<uint32_t>(Effect(instance) + 0x70) + 0x20, sprite));
  for (uint32_t& q : out) q = Mem<uint32_t>(q + 0x20);
  return out;
}

// The colours of the live particles are those of `base` times the stage's tint.
static bool Shows(uint32_t instance, const uint32_t (&base)[4]) {
  const uint32_t def = Mem<uint32_t>(Effect(instance) + 0x70);
  size_t seen = 0;
  for (int s = 0; s < 4; ++s) {
    const uint32_t emitter = Item(def + 0x18, s / 2);
    for (uint32_t colour : Particles(instance, s)) {
      ++seen;
      for (int c = 0; c < 3; ++c) {  // blue, green, red
        double want = (base[s] >> 8 * c & 255) * Mem<float>(emitter + 0x24 + 4 * (2 - c));
        if (want > 255) want = 255;
        const double got = colour >> 8 * c & 255;
        if (got < want - 2 || got > want + 2) return false;
      }
    }
  }
  return seen > 0;
}

constexpr uint32_t kRed[4] = {0xDC80FFD2, 0x64FF4040, 0xDCFF4040, 0xDCFF4040};
constexpr uint32_t kWhite[4] = {0xDC000000, 0x64FFFFFF, 0xDCFFFFFF, 0xDCFFFFFF};

static int Slots(const uint8_t* unit, uint32_t type) {
  int n = 0;
  for (int i = 0; i < 150; ++i)
    n += Mem<uint32_t>(Adr(g_slots) + 4 + i * 0x30) == type && Mem<const uint8_t*>(Adr(g_slots) + 8 + i * 0x30) == unit;
  return n;
}
static uint32_t InstanceOf(const uint8_t* unit, uint32_t type) {
  for (int i = 0; i < 150; ++i)
    if (const uint32_t s = Adr(g_slots) + 4 + i * 0x30; Mem<uint32_t>(s) == type && Mem<const uint8_t*>(s + 4) == unit)
      for (int e = 0; e < 2; ++e)
        if (kIds[e] == (Mem<uint32_t>(s + 0xC) & 0xFFFF)) return g_pool[e][Mem<uint32_t>(s + 0xC) >> 16];
  return 0;
}

static bool Open(uint8_t* unit, uint32_t slot_type) {  // FUN_00574310, as the game does at 0x57493D
  bool ok;
  uint8_t* slots = g_slots;
  __asm {
    push edi
    mov edi, slot_type
    push unit
    push slots
    mov eax, 0x574310
    call eax
    mov ok, al
    pop edi
  }
  return ok;
}

static int g_players = 2, g_units_used = 8;
static bool (__cdecl* g_player_frame)(uint8_t*, uint8_t*);

static void Frame() {
  for (int i = 0; i < g_players; ++i)
    if (Mem<uint32_t>(Adr(Unit(i)) + 0x34)) g_player_frame(Unit(i), g_slots);
  for (int i = g_players; i < g_units_used; ++i)  // an enraged officer's aura comes with his next motion
    if (const int type = reinterpret_cast<int(__stdcall*)(const uint8_t*)>(0x576D80)(Unit(i)); type >= 11) Open(Unit(i), type);
  reinterpret_cast<void(__stdcall*)(uint8_t*)>(0x576920)(g_slots);
  for (auto& pool : g_pool)
    for (uint32_t instance : pool) {
      if (!(Mem<uint32_t>(instance + 8) & 1)) continue;
      const uint32_t e = Effect(instance);
      (*reinterpret_cast<void(__thiscall**)(uint32_t, float)>(Mem<uint32_t>(e) + 0x18))(e, 1.0f);
      size_t live = 0;
      for (int s = 0; s < 4; ++s) live += Particles(instance, s).size();
      if (Mem<uint32_t>(instance + 8) & 2 && !live) Mem<uint32_t>(instance + 8) &= ~7u;
    }
}
static void Frames(int n) { while (n--) Frame(); }

static float g_bones[0x100];  // all have the same model; bone 1 has matrix 1
static uint8_t g_camera[0x1000];
static float* Eye(int view) { return &Mem<float>(Adr(g_camera) + 0x3C + 0x280 * view); }

static uint8_t g_unit_stock[0x2F0 * 8];
static void SetUnit(int i, int officer, int rage, bool human) {
  static uint16_t bone_table[0x20] = {0, 0, 0, 8, 0, 0, 0, 1, 2, 3, 4, 5};
  static void *l0 = bone_table, *meshes = &l0, *l1[4] = {nullptr, nullptr, nullptr, &meshes}, *l2[0x10];
  static uint8_t model[0x600];
  Mem<float>(Adr(model) + 0x52C) = 1.0f, Mem<float>(Adr(model) + 0x53C) = 0.25f;
  l2[0xC] = l1;
  Mem<void*>(Adr(model) + 0x3C) = l2;
  Mem<void*>(Adr(model) + 0x40) = g_bones;
  uint8_t* u = Unit(i);
  std::memset(u, 0, 0x2F0);
  Mem<uint8_t>(Adr(u) + 0xA) = static_cast<uint8_t>(officer);
  Mem<void*>(Adr(u) + 0x34) = model;
  Mem<uint32_t>(Adr(u) + 0xE8) = human ? 1u << i : 0;
  Mem<float>(Adr(u) + 0x104) = 500.0f;
  Mem<uint8_t>(Adr(u) + 0xFC) = static_cast<uint8_t>(rage);
}

static void NewBattle(int players) {  // new pools and slots, as FUN_00406700 makes them
  MakePools();
  std::memset(g_slots, 0xFF, 4 + 150 * 0x30);
  for (int i = 0; i < 150; ++i)  // as FUN_00574140 leaves a slot
    for (int o : {4, 8, 0x28, 0x2C}) Mem<uint32_t>(Adr(g_slots) + 4 + i * 0x30 + o) = 0;
  std::memset(g_manager + 0x98C, 0, 0x123 * 4);
  std::memset(g_units, 0, sizeof g_units);
  g_players = players;
  for (int i = 0; i < 8; ++i) SetUnit(i, i == 0 ? 10 : i == 1 ? 12 : 20 + i, 0, i < players);
  dw6::game::g_battle[0] = 8;
  dw6::game::g_battle[1] = 8;
}

static void Aura(int officer, const char* text) {
  wchar_t name[40];
  swprintf_s(name, L"mods\\outfits\\%02d\\8", officer);
  std::filesystem::create_directories(g_dir + name);
  const std::wstring file = g_dir + name + L"\\aura.txt";
  if (!text) {
    std::filesystem::remove(file);
    return;
  }
  std::ofstream(file, std::ios::binary) << text;
}

static void ParserTest() {
  using dw6::game::AuraColour;
  const auto parse = [](const std::string& s, AuraColour& c) { return dw6::game::ParseAura(s.data(), s.size(), c); };
  AuraColour c;
  CHECK(!parse("# x\r\n\r\n color = 9fD8FF \r\nstrength=60", c) && c.r == 0x9F && c.g == 0xD8 && c.b == 0xFF && c.strength == 60);
  CHECK(!parse("\xEF\xBB\xBF" "color=010203", c) && c.r == 1 && c.g == 2 && c.b == 3 && c.strength == 100 && !c.flame);
  CHECK(!parse("flame = 0A5bFF\ncolor=010203", c) && c.r == 1 && c.g == 2 && c.b == 3 && c.flame == 0x0A5BFF);
  CHECK(!parse("color=0000FF\nstrength=30\nflame=000100", c) && c.b == 255 && c.strength == 30 && c.flame == 0x100);
  CHECK(!c.lightning && !c.lightning_strength);
  CHECK(!parse("lightning=FFFFFF\ncolor=0000FF\nlightning_strength = 70", c) && c.lightning == 0xFFFFFF && c.r == 0 &&
        c.b == 255 && c.strength == 100 && c.lightning_strength == 70);
  for (const char* bad : {"", "\n", "color", "color=", "color=12345", "color=1234567", "color=12345g", "color=000000",
                          "color=112233\ncolor=112233", "colour=112233", "Color=112233", "strength=50", "color=112233\nstrength=9",
                          "color=112233\nstrength=101", "color=112233\nstrength=-5", "color=112233\nstrength=0100",
                          "color=112233\nstrength=50\nstrength=50", "color=112233 x", "color=#112233", "color=112233\nfoo=1",
                          "color=112233\n# \xC3\xA4", "color=112233\x01", "flame=112233", "color=112233\nflame=000000",
                          "color=112233\nflame=11223", "color=112233\nflame=", "color=112233\nflame=1\nflame=112233",
                          "flame=112233\ncolor=112233\nflame=112233", "color=112233\nFlame=112233",
                          "lightning=112233", "color=112233\nlightning=000000", "color=112233\nlightning=1234567",
                          "color=112233\nlightning=112233\nlightning=112233", "color=112233\nlightning_strength=9",
                          "color=112233\nlightning_strength=101", "color=112233\nlightning_strength=",
                          "color=112233\nlightning_strength=50\nlightning_strength=50", "color=112233\nlightning strength=50"}) {
    AuraColour kept;
    kept.r = 7;
    CHECK(parse(bad, kept) && kept.r == 7);
  }
  CHECK(parse(std::string("color=112233\0", 13), c));
  CHECK(!parse("color=112233\n" + std::string(1011, '#'), c) && parse("color=112233\n" + std::string(1012, '#'), c));
}

static void Test() {
  auto& set = dw6::config::Get();
  set.evolved_aura = 1;
  set.musou_glow = 1;

  // A changed byte: nothing goes in, and there is no aura.
  for (uint32_t a : {0x5743E6u, 0x5743EAu, 0x5797B8u, 0x5845BCu, 0x57789Au}) {
    Mem<uint8_t>(a) ^= 1;
    dw6::game::InstallEvolvedAura();
    CHECK(!dw6::game::g_installed && g_log.find("signature mismatch") != std::string::npos);
    g_log.clear();
    Mem<uint8_t>(a) ^= 1;
  }
  dw6::game::InstallRenbuMusou();
  dw6::game::InstallEvolvedAura();
  CHECK(dw6::game::g_installed && g_log.find("mismatch, tome") == std::string::npos);
  CHECK(Mem<uint8_t>(0x57DE74 + 15) == 0xE8);
  g_player_frame = reinterpret_cast<bool(__cdecl*)(uint8_t*, uint8_t*)>(0x57DE74 + 20 + Mem<int>(0x57DE74 + 16));

  constexpr uint32_t kIce[4] = {0xDC5F2600, 0x649FD8FF, 0xDC9FD8FF, 0xDC9FD8FF};
  Aura(10, "color = 9FD8FF\n");
  Aura(12, nullptr);

  // Nobody else: other outfits, a computer officer with the same number, no battle.
  NewBattle(1);
  dw6::game::g_battle[0] = 7;
  SetUnit(3, 10, 0, false);
  Frames(10);
  CHECK(!Slots(Unit(0), 12) && !Slots(Unit(1), 12) && !Slots(Unit(3), 12));
  dw6::game::g_battle[0] = 0;
  Frames(5);
  CHECK(!Slots(Unit(0), 12));

  // The player in outfit 8, from the first frame and for a long time, with nothing else about him changed.
  NewBattle(1);
  std::memcpy(g_unit_stock, Unit(0), sizeof g_unit_stock);
  Frame();
  CHECK(Slots(Unit(0), 12) == 1 && !Slots(Unit(1), 12));
  const uint32_t first = InstanceOf(Unit(0), 12);
  for (int i = 0; i < 300; ++i) {
    CHECK(Shows(first, kIce));
    Frame();
  }
  CHECK(InstanceOf(Unit(0), 12) == first);
  CHECK(!std::memcmp(g_unit_stock, Unit(0), sizeof g_unit_stock));  // +0xFC, stats and all others
  CHECK(g_log.find("player 1, officer 10: colour 9FD8FF, strength 100\n") != std::string::npos);

  // An enraged enemy at the same time: red, and still red in an instance that was ours.
  SetUnit(2, 5, 3, false);
  Frames(40);
  CHECK(Shows(InstanceOf(Unit(2), 12), kRed) && Shows(InstanceOf(Unit(0), 12), kIce));
  set.evolved_aura = 0;  // live
  Frame();
  CHECK(!Slots(Unit(0), 12));
  Frames(400);
  for (uint32_t i : g_pool[1]) CHECK(Base(i, 1) == kRed[1] && Base(i, 0) == kRed[0]);  // given back
  for (int i = 3; i < 7; ++i) SetUnit(i, 5, 3, false);
  Frames(40);  // all five are red now
  for (int i = 2; i < 7; ++i) CHECK(Shows(InstanceOf(Unit(i), 12), kRed));

  // Six auras for five instances: the game takes one from an enemy. Both ways the new owner has his colour.
  set.evolved_aura = 1;
  Frames(200);
  CHECK(Shows(InstanceOf(Unit(0), 12), kIce));
  NewBattle(1);
  Frames(30);
  for (int i = 2; i < 7; ++i) SetUnit(i, 5, 3, false);
  Frames(200);
  int red = 0;
  for (int i = 2; i < 7; ++i) red += Shows(InstanceOf(Unit(i), 12), kRed);
  std::printf("five enraged enemies and the player: %d enemies red, player %s\n", red,
              Shows(InstanceOf(Unit(0), 12), kIce) ? "blue" : "red (his instance was taken)");
  CHECK(red == 5);

  // Tome aura, always on: with the setting the outfit's colour, without it the red one; the change is live.
  for (uint32_t tome : {3u, 4u, 1u}) {
    NewBattle(1);
    set.tome_aura = tome;
    set.evolved_aura = 0;
    Mem<float>(Adr(Unit(0)) + 0xE0) = 100.0f;  // a Tome is running
    const uint32_t type = tome == 4 ? 11 : 12;
    Frames(30);
    CHECK(Slots(Unit(0), type) == 1 && (type == 11 || Shows(InstanceOf(Unit(0), 12), kRed)));
    for (int n = 0; n < 3; ++n) {
      set.evolved_aura = 1;
      Frames(3);
      CHECK(Slots(Unit(0), 12) == 1 && !Slots(Unit(0), 11));
      Frames(60);
      CHECK(Shows(InstanceOf(Unit(0), 12), kIce));
      set.evolved_aura = 0;
      Frames(3);
      CHECK(Slots(Unit(0), type) == 1 && !Slots(Unit(0), 23 - type));
      Frames(60);
      CHECK(type == 11 || Shows(InstanceOf(Unit(0), 12), kRed));
    }
    set.evolved_aura = 1;
    set.tome_aura = 0;
    Mem<float>(Adr(Unit(0)) + 0xE0) = 0.0f;
  }

  // The player really enraged by a scenario: one aura, ours; red again when the setting goes off.
  for (int level = 1; level <= 3; ++level) {
    NewBattle(1);
    SetUnit(0, 10, level, true);
    Frames(60);
    CHECK(Slots(Unit(0), 12) == 1 && !Slots(Unit(0), 11) && Shows(InstanceOf(Unit(0), 12), kIce));
    CHECK(Unit(0)[0xFC] == level);
  }
  set.evolved_aura = 0;
  Frame();
  Open(Unit(0), 12);
  Frames(60);
  CHECK(Slots(Unit(0), 12) == 1 && Shows(InstanceOf(Unit(0), 12), kRed));
  set.evolved_aura = 1;

  // Dead: it goes. No model: no aura and no crash. Alive again: it is back.
  NewBattle(1);
  Frames(20);
  Mem<float>(Adr(Unit(0)) + 0x104) = 0.0f;
  Frame();
  CHECK(!Slots(Unit(0), 12));
  Frames(50);
  CHECK(!Slots(Unit(0), 12));
  void* const model = Mem<void*>(Adr(Unit(0)) + 0x34);
  Mem<void*>(Adr(Unit(0)) + 0x34) = nullptr;
  Mem<float>(Adr(Unit(0)) + 0x104) = 10.0f;
  Frames(5);
  CHECK(!Slots(Unit(0), 12));
  Mem<void*>(Adr(Unit(0)) + 0x34) = model;
  Frames(50);
  CHECK(Slots(Unit(0), 12) == 1 && Shows(InstanceOf(Unit(0), 12), kIce));

  // Two players with their own colours; then the second in another outfit.
  Aura(12, "color=FF8000\nstrength=50\n");
  constexpr uint32_t kOrange[4] = {0x6E007FFF, 0x32FF8000, 0x6EFF8000, 0x6EFF8000};
  NewBattle(2);
  Frames(60);
  CHECK(Shows(InstanceOf(Unit(0), 12), kIce) && Shows(InstanceOf(Unit(1), 12), kOrange));
  for (int s = 0; s < 4; ++s) CHECK(Base(InstanceOf(Unit(1), 12), s) == kOrange[s]);
  dw6::game::g_battle[1] = 5;
  Frame();
  CHECK(Slots(Unit(0), 12) == 1 && !Slots(Unit(1), 12));

  // Colours for the flames do not touch the lightning: with lines of its own it is the same to the bit as with the file
  // that had only `color` and `strength`, and as without a file.
  {
    const auto look = [](const char* text) {
      Aura(10, text);
      NewBattle(1);
      Frames(60);
      std::vector<uint32_t> out;
      for (int s = 0; s < 4; ++s) out.push_back(Base(InstanceOf(Unit(0), 12), s));
      return out;
    };
    const auto zhao_yun = look("color = 9FD8FF\nstrength = 70\n"), none = look(nullptr);
    CHECK(zhao_yun[1] == 0x469FD8FF && none[1] == 0x64FFFFFF);
    CHECK(look("color = 9FD8FF\nlightning_strength = 70\n") == zhao_yun);
    CHECK(look("color = FF1010\nflame = 102030\nlightning = 9FD8FF\nstrength = 40\nlightning_strength = 70\n") == zhao_yun);
    CHECK(look("color = FFD060\nflame = FF2810\nlightning = FFFFFF\n") == none);
    CHECK(look("color = FFD060\nstrength = 50\nlightning = FFFFFF\nlightning_strength = 100\n") == none);
    CHECK(look("color = FFD060\nflame = FF2810\n") != none);
    if (!g_colours.empty()) {  // the files of tools/strikeforce/aura_colours.py
      int files = 0;
      for (int officer = 0; officer < 100; ++officer) {
        char path[24];
        std::snprintf(path, sizeof path, "/%02d/8/aura.txt", officer);
        const auto data = Load(g_colours + path);
        if (data.empty()) continue;
        ++files;
        g_log.clear();
        const bool same = look(std::string(data.begin(), data.end()).c_str()) == (officer == 10 ? zhao_yun : none);
        CHECK(same && g_log.find("not used") == std::string::npos);
      }
      std::printf("%d colour files read, the lightning is as before\n", files);
      CHECK(files > 0);
    }
  }

  // The file is read again with every new aura; a bad one or none gives white, with a line in the log for the bad one.
  for (const char* text : {static_cast<const char*>(nullptr), "color=red"}) {
    Aura(10, text);
    g_log.clear();
    NewBattle(1);
    Frames(60);
    CHECK(Shows(InstanceOf(Unit(0), 12), kWhite));
    CHECK((g_log.find("aura.txt not used") != std::string::npos) == (text != nullptr));
  }

  // The battle ends with painted instances, and there is no effect manager in the menus.
  Aura(10, "color = 9FD8FF\n");
  NewBattle(1);
  Frames(5);
  Mem<void*>(0x75C594) = nullptr;
  dw6::game::EvolvedAuraFrame();
  Mem<void*>(0x75C594) = g_manager;
  Mem<void*>(0x75C4BC) = nullptr;
  CHECK(!dw6::game::EvolvedAuraWanted(Unit(0)) && dw6::game::EvolvedAuraFits(Unit(0)));
  Mem<void*>(0x75C4BC) = g_battle;
  NewBattle(1);
  SetUnit(2, 5, 3, false);
  Frames(60);
  CHECK(Shows(InstanceOf(Unit(2), 12), kRed) && Shows(InstanceOf(Unit(0), 12), kIce));
}

// ---- the energy flames ------------------------------------------------------------------------------------------
// What gfx/aura_glow.cpp gets to know; the picture itself has its own test (aura_glow_test.cpp).
static void FlameTest() {
  auto& set = dw6::config::Get();
  dw6::game::EvolvedGlow glow = {};
  const auto wears = [&](int player, int view) { return dw6::game::EvolvedGlowPlayer(player, view, glow); };
  Aura(10, "color = 9FD8FF\nflame = 2040FF\n");
  Aura(12, "color = FF8000\nstrength=50\n");
  g_bones[12] = 990, g_bones[13] = 20, g_bones[14] = -510;       // the root, on the ground
  g_bones[28] = 1000, g_bones[29] = 118, g_bones[30] = -500;     // the hips
  for (int view = 0; view < 2; ++view) {
    Eye(view)[0] = 7.0f + view, Eye(view)[1] = 300, Eye(view)[2] = 100;
    for (int i = 0; i < 16; ++i) Mem<float>(Adr(g_camera) + 0x38 + 0x280 * view + 0xF4 + 4 * i) = 100.0f * view + i;
  }

  // The flames open no slot of the game, alone or with the lightning, and the change is live.
  NewBattle(1);
  std::memcpy(g_unit_stock, Unit(0), sizeof g_unit_stock);
  for (uint32_t mode : {2u, 3u, 0u, 1u, 2u}) {
    set.evolved_aura = mode;
    Frames(30);
    CHECK(Slots(Unit(0), 12) == static_cast<int>(mode & 1) && !Slots(Unit(0), 11));
  }
  CHECK(!std::memcmp(g_unit_stock, Unit(0), sizeof g_unit_stock));

  g_log.clear();
  CHECK(wears(0, 0) && !wears(1, 0) && !wears(2, 0) && !wears(-1, 0) && !wears(0, 2) && wears(0, 0));
  const uint32_t model = Mem<uint32_t>(Adr(Unit(0)) + 0x34);
  CHECK(glow.object == model + 0x30 && glow.visible == 1.0f && glow.feet == 20);
  CHECK(glow.hips[0] == 1000 && glow.hips[1] == 118 && glow.hips[2] == -500);
  CHECK(glow.eye[0] == 7 && glow.eye[1] == 300 && glow.eye[2] == 100 && glow.viewproj[15] == 15);
  CHECK(glow.colour.r == 0x9F && glow.colour.b == 0xFF && glow.colour.strength == 100 && glow.colour.flame == 0x2040FF);
  CHECK(wears(0, 1) && glow.visible == 0.25f && glow.eye[0] == 8 && glow.viewproj[0] == 100);
  const auto lines = [] {
    size_t n = 0;
    for (size_t at = 0; (at = g_log.find("energy flames", at)) != std::string::npos; ++at) ++n;
    return n;
  };
  CHECK(lines() == 1);  // the file is read at the start of the aura, not with every picture
  CHECK(g_log.find("player 1, officer 10: energy flames 9FD8FF and a colour of their own, strength 100\n") != std::string::npos);

  // Other outfit, dead, no model, no battle.
  dw6::game::g_battle[0] = 7;
  CHECK(!wears(0, 0));
  dw6::game::g_battle[0] = 8;
  Mem<float>(Adr(Unit(0)) + 0x104) = 0.0f;
  CHECK(!wears(0, 0));
  Mem<float>(Adr(Unit(0)) + 0x104) = 10.0f;
  Mem<uint32_t>(Adr(Unit(0)) + 0x34) = 0;
  CHECK(!wears(0, 0));
  Mem<uint32_t>(Adr(Unit(0)) + 0x34) = model;
  Mem<void*>(0x75C4BC) = nullptr;
  CHECK(!wears(0, 0));
  Mem<void*>(0x75C4BC) = g_battle;
  CHECK(wears(0, 0));

  // Two players; a file that is wrong gives white and a line in the log.
  NewBattle(2);
  CHECK(wears(1, 0) && glow.colour.r == 0xFF && glow.colour.b == 0 && glow.colour.strength == 50 && !glow.colour.flame);
  SetUnit(1, 14, 0, true);
  Aura(14, "color=1");
  CHECK(wears(1, 0) && glow.colour.r == 255 && glow.colour.b == 255);
  CHECK(g_log.find("officer 14: energy flames FFFFFF, strength 100; aura.txt not used: color is not") != std::string::npos);
  Aura(14, nullptr);

  // On horseback the root bone is in the saddle: the ground is the horse's, and the drawing learns which object it is.
  NewBattle(1);
  CHECK(wears(0, 0) && !glow.horse && glow.feet == 20);
  static float horse_bones[0x100];
  static uint8_t horse[0x300], horse_model[0x600];
  std::memcpy(horse_model, reinterpret_cast<void*>(model), sizeof horse_model);
  Mem<void*>(Adr(horse_model) + 0x40) = horse_bones;
  Mem<void*>(Adr(horse) + 0x34) = horse_model;
  Mem<void*>(Adr(Unit(0)) + 0x26C) = horse;
  g_bones[13] = 117, horse_bones[13] = -140;
  CHECK(wears(0, 0) && glow.horse == Adr(horse_model) + 0x30 && glow.feet == -140 && glow.hips[1] == 118);
  horse_bones[13] = 300;  // never above his own root
  CHECK(wears(0, 0) && glow.feet == 117);
  Mem<void*>(Adr(horse) + 0x34) = nullptr;
  CHECK(wears(0, 0) && !glow.horse && glow.feet == 117);
  Mem<void*>(Adr(Unit(0)) + 0x26C) = nullptr;
  g_bones[13] = 20;

  // evolved_aura_when 1: a full gauge, a Musou attack or a Tome. The flames fade; the lightning opens and closes.
  float& most = Mem<float>(Adr(Unit(0)) + 0x10C);
  float& now = Mem<float>(Adr(Unit(0)) + 0x110);
  float& tome = Mem<float>(Adr(Unit(0)) + 0xE0);
  int16_t& action = Mem<int16_t>(Adr(Unit(0)) + 0x58);
  set.evolved_aura = 3, set.evolved_aura_when = 1;
  const auto settled = [&] {  // what is there when nothing changes any more
    for (int i = 0; i < 10; ++i) wears(0, 0), Sleep(90);
    Frames(30);
    const bool flames = wears(0, 0);
    CHECK(!flames || glow.level == 1.0f);
    CHECK(flames == (Slots(Unit(0), 12) == 1) && flames == dw6::game::EvolvedAuraWanted(Unit(0)));
    return flames;
  };
  CHECK(!settled());  // no gauge at all
  most = 1000, now = 999;
  CHECK(!settled());
  now = 1000;
  wears(0, 0), Sleep(100);
  CHECK(wears(0, 0) && glow.level > 0.1f && glow.level < 0.9f);  // on the way
  CHECK(settled());
  now = 600, action = 0x186;
  CHECK(settled());
  action = 0x140;
  wears(0, 0), Sleep(100);
  CHECK(wears(0, 0) && glow.level > 0.5f && glow.level < 1.0f);
  CHECK(!settled());
  tome = 50;
  CHECK(settled());
  tome = 0;
  CHECK(!settled());
  const auto fresh = [&] { action = 0x140, dw6::game::EvolvedAuraWanted(Unit(0)); };
  for (int a = 0x140; a <= 0x1FF; ++a) {
    fresh();
    action = static_cast<int16_t>(a);
    const bool musou = (a >= 0x185 && a <= 0x191) || a == 0x194 || (a >= 0x198 && a <= 0x19A) || a == 0x1A4 ||
                       a == 0x1A5 || (a >= 0x1C1 && a <= 0x1C6);
    CHECK(dw6::game::EvolvedAuraWanted(Unit(0)) == musou);
  }
  // The closing blow some move sets have in 0x1C7-0x1CE: part of the Musou only when it follows one.
  for (int a = 0x1C7; a <= 0x1CE; ++a) {
    fresh();
    action = 0x194;
    CHECK(dw6::game::EvolvedAuraWanted(Unit(0)));
    action = static_cast<int16_t>(a);
    CHECK(dw6::game::EvolvedAuraWanted(Unit(0)) && dw6::game::EvolvedAuraWanted(Unit(0)));
    fresh();
    CHECK(!dw6::game::EvolvedAuraWanted(Unit(0)));
    action = static_cast<int16_t>(a);
    CHECK(!dw6::game::EvolvedAuraWanted(Unit(0)));
  }
  fresh();
  set.evolved_aura_when = 0;
  CHECK(settled());
  // The transformation in battle: in outfit 1 or 2 the auras come and go with the evolved body, and only for that player.
  const int worn = dw6::game::g_battle[0];
  for (const uint32_t when : {0u, 1u}) {
    set.evolved_aura_when = when, action = when ? 0x186 : 0x140;
    dw6::game::g_battle[0] = 0;
    CHECK(!settled());
    dw6::game::g_transform[1].on = true;
    CHECK(!settled());
    dw6::game::g_transform[1].on = false;
    dw6::game::g_transform[0].on = true;
    CHECK(settled());
    dw6::game::g_transform[0].on = false;
    CHECK(!settled());
  }
  dw6::game::g_battle[0] = worn;
  set.evolved_aura_when = 0, action = 0x140;
  CHECK(settled());
  set.evolved_aura = 2;
}

// Orochi and Orochi X have no evolved outfit: they have an aura of their own in every outfit, the other guests in none.
static void OwnTest() {
  auto& set = dw6::config::Get();
  set.evolved_aura = 3, set.evolved_aura_when = 0;
  dw6::game::EvolvedGlow glow = {};
  const auto wears = [&] { return dw6::game::EvolvedGlowPlayer(0, 0, glow); };
  const auto play = [&](int officer, int outfit, bool human = true) {
    NewBattle(1);
    const int guest = officer - dw6::game::kStockOfficers;  // an added officer has a model number of his own
    SetUnit(0, dw6::game::Slot42GuestActive(officer) ? dw6::game::ModelOf(guest) : officer, 0, human);
    dw6::game::g_battle[0] = outfit;
    Frames(60);
  };
  constexpr uint32_t kOrochi[2] = {0x64FF2030, 0x7010F0}, kOrochiX[2] = {0x64FFFFFF, 0x00B8E8};
  for (int outfit : {0, 1, 3, 8})
    for (int officer : {42, 45}) {
      const uint32_t* want = officer == 42 ? kOrochi : kOrochiX;
      play(officer, outfit);
      CHECK(wears() && glow.colour.flame == want[1]);
      CHECK(Slots(Unit(0), 12) == 1 && Base(InstanceOf(Unit(0), 12), 1) == want[0]);
    }
  for (int officer = 0; officer < 60; ++officer) {
    if (officer == 42 || officer == 45) continue;
    play(officer, 0);
    CHECK(!wears() && !Slots(Unit(0), 12));
  }
  play(42, 0, false);  // the computer's
  CHECK(!wears() && !Slots(Unit(0), 12));

  // The file of the guest wins; a bad one leaves his built-in colours and a line in the log.
  const std::wstring folder = g_dir + L"mods\\guests\\orochi";
  std::filesystem::create_directories(folder);
  const auto file = [&](const char* text) { std::ofstream(folder + L"\\aura.txt", std::ios::binary) << text; };
  file("color = 102030\nflame = 405060\nlightning = 708090\n");
  play(42, 0);
  CHECK(wears() && glow.colour.r == 0x10 && glow.colour.flame == 0x405060);
  CHECK(Base(InstanceOf(Unit(0), 12), 1) == 0x64708090);
  play(45, 0), wears();  // somebody else in between: the flames' colours of the same player are kept for two seconds
  g_log.clear();
  file("color = red\n");
  play(42, 0);
  CHECK(wears() && glow.colour.flame == kOrochi[1] && g_log.find("aura.txt not used") != std::string::npos);
  std::filesystem::remove(folder + L"\\aura.txt");

  // With the author's settings it waits for a full gauge as the evolved outfit's does.
  set.evolved_aura_when = 1;
  play(45, 0);
  CHECK(!dw6::game::EvolvedAuraWanted(Unit(0)));
  Mem<float>(Adr(Unit(0)) + 0x10C) = Mem<float>(Adr(Unit(0)) + 0x110) = 1000;
  CHECK(dw6::game::EvolvedAuraWanted(Unit(0)));
  set.evolved_aura_when = 0;
}

static LONG WINAPI Crash(EXCEPTION_POINTERS* e) {
  std::printf("CRASH %08lx at %08lx\n%s", e->ExceptionRecord->ExceptionCode, e->ContextRecord->Eip, g_log.c_str());
  TerminateProcess(GetCurrentProcess(), 3);
  return 0;
}

static int RunChild() {  // 0x400000 must be free: a child gets it before anything else runs in it
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int a = 0; a < 20; ++a) {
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
  return 2;
}

int main(int argc, char** argv) {
  if (argc < 4) return std::printf("usage: evolved_aura_test <DW6_WIN.exe> <effect folder> <work folder>\n"), 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  SetUnhandledExceptionFilter(Crash);
  g_dir = std::filesystem::absolute(argv[3]).wstring() + L"\\";
  if (argc > 5) g_colours = argv[4];  // the last one is "child"

  auto exe = Load(argv[1]);
  auto* nt = reinterpret_cast<IMAGE_NT_HEADERS32*>(&exe[Mem<LONG>(Adr(&exe[0x3C]))]);
  std::memcpy(kExe, exe.data(), 0x1000);
  auto* section = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + section[i].VirtualAddress, &exe[section[i].PointerToRawData], section[i].SizeOfRawData);
  auto* imp = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(kExe + nt->OptionalHeader.DataDirectory[1].VirtualAddress);
  for (; imp->Name; ++imp) {
    if (_stricmp(reinterpret_cast<char*>(kExe + imp->Name), "kernel32.dll")) continue;
    auto* names = reinterpret_cast<uint32_t*>(kExe + imp->OriginalFirstThunk);
    auto* to = reinterpret_cast<uint32_t*>(kExe + imp->FirstThunk);
    for (int i = 0; names[i]; ++i)
      if (!(names[i] >> 31))
        if (auto p = GetProcAddress(GetModuleHandleW(L"kernel32"), reinterpret_cast<char*>(kExe + names[i] + 2)))
          to[i] = reinterpret_cast<uint32_t>(p);
  }
  const auto jump = [](uint32_t at, const void* to) { Mem<uint8_t>(at) = 0xE9, Mem<uint32_t>(at + 1) = Adr(to) - at - 5; };
  jump(0x6AEECA, reinterpret_cast<void*>(&Rand));
  jump(0x67E730, reinterpret_cast<void*>(&Rand));
  jump(0x6AFE15, reinterpret_cast<void*>(&std::malloc));
  jump(0x6AFBDB, reinterpret_cast<void*>(&std::free));
  std::memcpy(kExe + 0x184C40, "\x31\xC0\xC2\x0C\x00", 5);  // xor eax, eax; ret 12: no slope of the ground
  g_heap_table[5] = reinterpret_cast<void*>(&Alloc);
  g_heap_table[10] = reinterpret_cast<void*>(&Release);
  static uint8_t lock[0x100];
  InitializeCriticalSection(reinterpret_cast<CRITICAL_SECTION*>(lock + 8));
  Mem<void*>(0x759C80) = lock;

  const std::string dir = argv[2];
  const auto index = Load(dir + "/effg1eidx.bin"), data = Load(dir + "/effg1e.bin");
  g_fix = Load(dir + "/efffix.bin");
  for (int e = 0; e < 2; ++e) {
    const uint32_t at = Mem<uint32_t>(Adr(&index[8 + 8 * kIds[e]])), size = Mem<uint32_t>(Adr(&index[12 + 8 * kIds[e]]));
    g_record[e].assign(data.begin() + at, data.begin() + at + size);
  }
  Mem<void*>(0x75C414) = g_camera;
  Mem<void*>(0x75C594) = g_manager;
  Mem<void*>(Adr(g_manager) + 0xE24) = &g_fix[0x200];
  Mem<void*>(Adr(g_manager) + 0xE28) = &g_fix[0xB18];
  Mem<uint32_t>(0x775018 + 0x6AC) = 2;  // a stage; its tint
  Mem<uint32_t>(0x7756D8) = 1;
  Mem<void*>(0x75C4BC) = g_battle;
  Mem<void*>(0x75C434) = g_flow;
  Mem<void*>(Adr(g_battle) + 8) = g_units;

  ParserTest();
  Test();
  FlameTest();
  OwnTest();
  std::printf("%s: %d checks, %d failed\n", g_fail ? "FAILED" : "ok", g_checks, g_fail);
  return g_fail != 0;
}
