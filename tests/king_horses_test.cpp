// Offline test of game/king_horses.cpp and game/challenges.cpp with the game's own functions: the horse of a player at
// battle start, the speed getter and the dash, the horse card, and the end of a won battle.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\king_horses_test.cpp
//      src\game\king_horses.cpp src\game\challenges.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   king_horses_test.exe <game folder> [file for the quads of the drawn cards]
//
// Maps the exe's sections at 0x400000. The save and the flow object are the game's own statics, filled here. Two
// functions are replaced in the mapped image: sprintf (0x6AB50A, needs a running C library) and the text layout
// (0x557E20, needs the fonts); the texts are recorded instead.
#include <windows.h>
#include <intrin.h>

#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <functional>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/challenges.h"
#include "game/game.h"
#include "game/king_horses.h"
#include "game/mythic_weapons.h"

static int g_fail = 0, g_checks = 0, g_detours = 0;
static std::string g_log;
#define CHECK(c) \
  do { \
    ++g_checks; \
    if (!(c)) { ++g_fail; std::printf("FAIL line %d: %s\n", __LINE__, #c); } \
  } while (0)

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up

namespace dw6::config {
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
bool WriteMemory(void* a, const void* d, size_t n) { std::memcpy(a, d, n); return true; }
bool Matches(uintptr_t a, const uint8_t* e, size_t n) { return std::memcmp(reinterpret_cast<void*>(a), e, n) == 0; }
bool Detour(void* target, void* detour, void** original, const char*) {
  ++g_detours;
  // Whole instructions without relative operands: 0x4F7F10 four, 0x56F140 four, 0x430AE0 four.
  const uint32_t t = reinterpret_cast<uint32_t>(target);
  const int n = t == 0x4F7F10 ? 8 : t == 0x56F140 ? 9 : 6;
  auto* tramp = static_cast<uint8_t*>(VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  std::memcpy(tramp, target, n);
  const auto jump = [](uint8_t* at, uint32_t to) {
    at[0] = 0xE9;
    *reinterpret_cast<uint32_t*>(at + 1) = to - reinterpret_cast<uint32_t>(at) - 5;
  };
  jump(tramp + n, reinterpret_cast<uint32_t>(target) + n);
  jump(static_cast<uint8_t*>(target), reinterpret_cast<uint32_t>(detour));
  *original = tramp;
  return true;
}
}

template <typename T>
static T& Ref(uint8_t* p, uint32_t off) { return *reinterpret_cast<T*>(p + off); }
template <typename T>
static T& Img(uint32_t a) { return *reinterpret_cast<T*>(a); }

using GetFn = float(__fastcall*)(const uint8_t*);
static std::string g_toast;
namespace dw6::overlay {
void Toast(const char* fmt, ...) {
  char line[512];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_toast = line;
}
}

// The other reward of challenges.cpp: mythic_weapons_test.cpp.
namespace dw6::game {
static int g_owns_weapon = -1;            // the officer who has it
static uint32_t g_owned_attack = 150, g_given_attack;
static std::vector<std::pair<uint32_t, uint32_t>> g_weapons;   // given: player, officer
uint32_t MythicAttack(const WeaponRecord& w) { return w.attributes >> 16 ? w.bonus + 60 : 0; }
WeaponRecord MakeMythicWeapon(int officer, uint32_t, const MythicStrength& s) { return {static_cast<uint32_t>(officer), s.attack - 60, 0, 1u << 16}; }
const char* MythicWeaponName(int officer) { return officer == 40 ? "" : "Mythic"; }   // 40: not installed
uint32_t OwnedMythicAttack(int officer) { return officer == g_owns_weapon ? g_owned_attack : 0; }
bool AddWeapon(uint8_t*, uint32_t player, const WeaponRecord& w) { return g_given_attack = MythicAttack(w), g_weapons.push_back({player, w.row}), true; }
}  // namespace dw6::game

static float Run(uint8_t* horse) { return reinterpret_cast<GetFn>(Ref<uint32_t*>(horse, 0)[0x58 / 4])(horse); }
static float Dash(uint8_t* horse) { return reinterpret_cast<GetFn>(0x4E1D00)(horse); }

static bool __fastcall NoSkill(void*, void*, int) { return false; }
static bool __fastcall WindSpirit(void*, void*, int skill) { return skill == 0x10; }

using dw6::game::HorseRecord;
constexpr uint32_t kSave = 0x7B2A88, kFlow = 0x775018, kRows = 0x774EF0;
static HorseRecord* Owned() { return reinterpret_cast<HorseRecord*>(kSave + 0x2A08); }
static const wchar_t* g_quads = nullptr;

static uint32_t Bits(float f) { uint32_t u; std::memcpy(&u, &f, 4); return u; }
static bool Near(float a, double b) { return a > b - 0.001 && a < b + 0.001; }
static int Lines(const char* what) {
  int n = 0;
  for (size_t p = 0; (p = g_log.find(what, p)) != std::string::npos; ++p) ++n;
  return n;
}
static void JumpTo(uint32_t at, void* to) {
  Img<uint8_t>(at) = 0xE9;
  Img<uint32_t>(at + 1) = reinterpret_cast<uint32_t>(to) - at - 5;
}

// --- made-up memory -----------------------------------------------------------------
static uint8_t *g_stats, *g_battle, *g_rider, *g_horse;
static uint8_t* Block(size_t n) { return static_cast<uint8_t*>(VirtualAlloc(nullptr, n, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)); }

static HorseRecord StockKing(uint32_t breed, uint32_t model, uint32_t title) {
  HorseRecord h = {};
  h.breed = breed; h.name2 = 3; h.name1 = 4; h.growth_kind = 3; h.growth_bits = 0xF; h.title = title; h.experience = 5000;
  h.model = model; h.element = 1; h.abilities = 1u << (5 + breed) | 5; h.speed = 500; h.slow_gait = 161; h.attack = 491;
  h.jump = 492; h.destruction = 493;
  return h;
}
static HorseRecord Unmarked(HorseRecord h) { h.abilities &= 0xFFFF; h.name1 = 4; h.name2 = 3; return h; }

static void Build() {
  g_stats = Block(0x1000); g_battle = Block(0x1000); g_rider = Block(0x1000); g_horse = Block(0x1000);
  // The game's statics count as made; its C library does not run here.
  Img<uint32_t>(0x75C600) = kSave;
  for (uint32_t a : {0x7E67A0u, 0x7756D8u, 0x774FA8u, 0x774EECu, 0x772F80u}) Img<uint32_t>(a) |= 1;
  Img<uint8_t*>(0x75C434) = g_stats;
  Img<uint8_t*>(0x75C4DC) = g_battle;
  for (int i = 0; i < 8; ++i) Owned()[i].breed = 6;
  for (int i = 0; i < 2; ++i) {
    uint8_t* record = Block(0x1000);
    Ref<uint32_t>(record, 0x88) = 15;    // Lu Bu
    for (int w = 0; w < 8; ++w) Ref<uint32_t>(record, 8 + w * 16) = 0xAE;
    std::memcpy(g_stats + i * 0xF8 + 0x88, &record, 4);
    Ref<uint32_t>(g_stats, i * 0xF8 + 0x90) = i;
  }
}

// --- battle start ---------------------------------------------------------------------
struct Row { uint8_t b[14]; };
static Row& PlayerRow(int i) { return *reinterpret_cast<Row*>(kRows + (11 + i) * 14); }
static void StartBattle(int players, uint32_t horse0, uint32_t horse1) {
  Img<uint32_t>(kFlow + 0x6A4) = horse0;
  Img<uint32_t>(kFlow + 0x6A8) = horse1;
  Ref<uint32_t>(g_stats, 0x1F0) = players;
  for (int i = 0; i < 2; ++i) std::memset(&PlayerRow(i), 0xCC, 14);
  reinterpret_cast<void(__stdcall*)(uint8_t*)>(0x431500)(g_stats);
}
static std::vector<uint8_t> Abilities(int i) { return {g_stats + i * 0xF8 + 0x7C, g_stats + i * 0xF8 + 0x86}; }

static float g_run, g_dash;
static void Ride(int model, float own, bool skill, bool slowed, bool rider = true, int colour = 0) {
  static uint32_t vt[2][0x40];
  for (int i = 0; i < 2; ++i) vt[i][0xAC / 4] = reinterpret_cast<uint32_t>(i ? &WindSpirit : &NoSkill);
  Ref<uint32_t*>(g_rider, 0) = vt[skill];
  Ref<float>(g_rider, 0xF4) = slowed ? 120.0f : 0.0f;
  Ref<uint32_t>(g_horse, 0) = 0x71F7FC;
  g_horse[0x0A] = static_cast<uint8_t>(model);
  g_horse[0x0D] = static_cast<uint8_t>(colour);
  Ref<float>(g_horse, 0x138) = own;
  Ref<uint8_t*>(g_horse, 0x2F8) = rider ? g_rider : nullptr;
  g_run = Run(g_horse);
  g_dash = Dash(g_horse);
}

// --- card -----------------------------------------------------------------------------
struct Quad { uint32_t link; uint8_t flags, mode, pad[2]; uint32_t texture; float uv[4]; uint8_t color[4]; float rect[4]; uint32_t rest; };
static_assert(sizeof(Quad) == 0x34);
constexpr uint32_t kCardBytes = 0x305C;
struct Text { uint32_t offset; std::string text; };
static std::vector<Text> g_texts;
static uint8_t* g_card;

static int __cdecl Sprintf(char* to, const char* fmt, ...) {
  va_list a;
  va_start(a, fmt);
  const int n = std::vsprintf(to, fmt, a);
  va_end(a);
  g_texts.push_back({0, to});   // numbers are drawn as pictures of digits: only sprintf sees them as text
  return n;
}
static void __stdcall OnText(const char* text, uint8_t* quads) { g_texts.push_back({static_cast<uint32_t>(quads - g_card), text}); }
static __declspec(naked) void TextStub() {   // eax = text; stdcall(quads, count, 1)
  __asm {
    push ecx
    push dword ptr [esp + 8]
    push eax
    call OnText
    pop ecx
    mov eax, 1
    ret 12
  }
}

static uint32_t g_sheets = 46;   // textures in the interface bank
static void DrawCard(const HorseRecord& h) {
  static uint32_t textures[2][64], bank[2][8], object[2][0x100];   // the game keeps its text settings in the object
  for (int i = 0; i < 2; ++i) {
    for (int t = 0; t < 64; ++t) textures[i][t] = 0x1000 * (i + 1) + t;
    bank[i][2] = g_sheets;
    bank[i][4] = reinterpret_cast<uint32_t>(textures[i]);
    object[i][0] = reinterpret_cast<uint32_t>(bank[i]);
  }
  Img<uint32_t*>(0x75C53C) = object[0];
  Img<uint32_t*>(0x75C588) = object[1];
  g_texts.clear();
  static const float position[2] = {40, 40};
  using Fn = void(__fastcall*)(void*, void*, uint8_t*, const HorseRecord*, const float*, uint32_t);
  uint32_t before, after;
  __asm mov before, esp
  reinterpret_cast<Fn>(0x56F140)(object[1], nullptr, g_card, &h, position, 2);
  __asm mov after, esp
  CHECK(before == after);
}
static void NewCard() {
  if (!g_card) g_card = Block(0x4000);
  std::memset(g_card, 0, 0x4000);
  for (uint32_t o = 0; o + 0x34 <= kCardBytes; o += 0x34) {
    auto& q = Ref<Quad>(g_card, o);
    q.flags = 0x80;
    std::memset(q.color, 0xFF, 4);
  }
}
static std::vector<uint8_t> CardBytes() { return {g_card, g_card + 0x4000}; }
static bool HasText(const std::string& t) {
  for (const Text& x : g_texts) if (x.text.find(t) != std::string::npos) return true;
  return false;
}
// The name as each of the five readers prints it: the list of a won battle, the question what to replace, the card, the
// stable, the choice before a battle.
static std::vector<std::string> Names(const HorseRecord& h) {
  static uint8_t* screen = Block(0x40000);
  static uint8_t* won = Block(0x10000);
  std::memset(screen, 0, 0x40000);
  Ref<uint8_t*>(screen, 0x1CEC) = won;
  *reinterpret_cast<HorseRecord*>(won + 0xAF94 + 3 * 0x3C) = h;
  const HorseRecord kept = Owned()[3];
  Owned()[3] = h;
  std::vector<std::string> out;
  const auto name = [&] { out.push_back(g_texts.empty() ? "-" : g_texts.front().text); };
  using ListFn = void(__fastcall*)(void*, void*, int, int, int, float, float);
  for (const uint32_t reader : {0x568400u, 0x5E9320u, 0x5F0310u}) {
    g_texts.clear();
    reinterpret_cast<ListFn>(reader)(screen, nullptr, reader == 0x5E9320 ? 1 : 0, 0, 3, 10.0f, 20.0f);
    name();
  }
  g_texts.clear();
  static const float position[2] = {40, 40};
  using BoxFn = void(__fastcall*)(void*, void*, void*, uint32_t, uint32_t, const float*);
  reinterpret_cast<BoxFn>(0x56EA70)(screen, nullptr, Img<void*>(0x75C53C), h.name1, h.name2, position);
  name();
  NewCard();
  DrawCard(h);
  name();
  Owned()[3] = kept;
  return out;
}
static void Dump(const char* name) {
  if (!g_quads) return;
  FILE* f = nullptr;
  if (_wfopen_s(&f, g_quads, L"a") || !f) return;
  std::fprintf(f, "card %s\n", name);
  // Parts with their own headers lie between the quads: find those with a texture by its made-up address, the bars by
  // their place.
  for (uint32_t o = 0; o + 0x34 <= kCardBytes; o += 4) {
    const auto& q = Ref<Quad>(g_card, o);
    bool bar = false;
    for (uint32_t b = 0; b < 4; ++b) bar |= o == 0x15D8 + b * 0x16C || o == 0x15D8 + 0x34 + b * 0x16C;
    if (q.flags & 0x80 || !(bar || (q.texture >> 12 >= 1 && q.texture >> 12 <= 2 && (q.texture & 0xFFF) < 64))) continue;
    std::fprintf(f, "quad %x %d %x %g %g %g %g %d %d %d %d %g %g %g %g\n", o, q.mode, q.texture, q.uv[0], q.uv[1], q.uv[2], q.uv[3],
                 q.color[0], q.color[1], q.color[2], q.color[3], q.rect[0], q.rect[1], q.rect[2], q.rect[3]);
  }
  for (const Text& t : g_texts) std::fprintf(f, "text %x %s\n", t.offset, t.text.c_str());
  std::fclose(f);
}
static const Quad* Bar(int i) { return reinterpret_cast<const Quad*>(g_card + 0x15D8 + i * 0x16C); }

static void ChallengeTest();

// --- results --------------------------------------------------------------------------
static uint8_t g_results[0x600];
static int g_stock_drops = 0;
static void __cdecl MakeResults(uint8_t* results) {   // in place of FUN_0042cb20
  std::memset(results, 0, sizeof g_results);
  Ref<uint32_t>(results, 0) = 912;
  Ref<uint32_t>(results, 0x0C) = 5;
  Ref<uint32_t>(results, 0x1C) = 60 * 754;
  auto* drops = reinterpret_cast<HorseRecord*>(results + 0x148);
  for (int i = 0; i < 4; ++i) {
    drops[i] = StockKing(0, 0x3C, 1);
    drops[i].name1 = 10 + i;
    if (i >= g_stock_drops) drops[i].breed = 6;
  }
}
static __declspec(naked) void MakeResultsStub() {
  __asm {
    push eax
    call MakeResults
    add esp, 4
    ret
  }
}
static void Win() {
  const uint32_t target = 0x40CB79 + Img<uint32_t>(0x40CB75);
  uint8_t* results = g_results;
  uint32_t b = 0, s = 0, d = 0;
  __asm {
    push ebx
    push esi
    push edi
    mov ebx, 0x11111111
    mov esi, 0x22222222
    mov edi, 0x33333333
    mov eax, results
    call target
    mov b, ebx
    mov s, esi
    mov d, edi
    pop edi
    pop esi
    pop ebx
  }
  CHECK(b == 0x11111111 && s == 0x22222222 && d == 0x33333333);
}

static void Test() {
  using namespace dw6::game;
  Build();
  JumpTo(0x6AB50A, reinterpret_cast<void*>(&Sprintf));
  JumpTo(0x557E20, reinterpret_cast<void*>(&TextStub));

  // The records: inside the stock limits, each recognised, none of them after a small change.
  uint32_t seen[kTrueHorses + 1] = {};
  for (int n = 1; n <= kTrueHorses; ++n)
    for (uint32_t seed = 0; seed < 5000; ++seed) {
      HorseRecord h = MakeTrueHorse(n, seed * 7919, seed & 1 ? kMasterHorse : kChaosHorse);
      CHECK(TrueHorseStat(h) == (n == 8 || !(seed & 1) ? 600u : 550u) && !TrueHorseStat(Unmarked(h)));
      const uint32_t bits = h.abilities & 0xFFFF;
      CHECK(TrueHorseNumber(h) == n && h.breed < 6 && h.title < 0x24 && h.experience == 5000 && h.model >= 0x3C && h.model <= 0x40);
      CHECK(h.speed == 500 && h.attack >= 490 && h.attack <= 500 && h.jump >= 490 && h.jump <= 500 && h.destruction >= 490 && h.destruction <= 500);
      CHECK(h.element < 3 && __popcnt(bits) == 6 && h.name1 == 31u + n && h.name2 == 26 && bits < 0x800 && h.growth_kind < 4 && h.growth_bits < 16 && !(h.abilities & 0x80000000));
      seen[n] |= bits;
      if (seed) continue;
      HorseRecord other = h;
      other.breed ^= 1;
      CHECK(!TrueHorseNumber(other) && !TrueHorseNumber(Unmarked(h)));
      other = h;
      other.abilities ^= 0x01000000;
      CHECK(!TrueHorseNumber(other));
      other = h;
      other.abilities = (h.abilities & 0xFF00FFFF) | 0x000A0000;
      CHECK(!TrueHorseNumber(other));
      CHECK(std::string(TrueHorseName(n)).size() <= 24 && std::string(TrueHorseName(n)).ends_with(" King") == (n < 8));
    }
  const uint32_t own[] = {0, 10, 8, 9, 6, 5, 7, 0, 10, 7};
  const char* const names[] = {"True Red Hare King", "True Hex Mark King", "True Shadow Runner King", "True Ebon King", "True Dapple King", "True Auburn King", "True Frost King", "Demonic Red Hare", "Matsukaze"};
  const char* const titles[] = {"Red Hare King", "Hex Mark King", "Shadow Runner King", "Ebon King", "Dapple King", "Auburn King", "Frost King", "Red Hare King", "Pine Wind King"};
  for (int n = 1; n <= kTrueHorses; ++n) CHECK(seen[n] == (0xFFu | 1u << own[n]));

  // Stock, before the hooks: battle start and card of every horse without the marker.
  std::vector<HorseRecord> horses;
  for (int n = 1; n <= kTrueHorses; ++n) horses.push_back(MakeTrueHorse(n, 1234 * n));
  for (int n = 1; n <= kTrueHorses; ++n) horses.push_back(MakeTrueHorse(n, 1234 * n, kMasterHorse));
  std::vector<HorseRecord> plain;
  for (const auto& h : horses) plain.push_back(Unmarked(h));
  const HorseRecord king = StockKing(5, 0x40, 0x23);
  plain.push_back(king);
  HorseRecord young = StockKing(0, 0x3C, 0);
  young.speed = 312; young.attack = 40; young.experience = 200; young.abilities = 0; young.growth_kind = 0; young.growth_bits = 1;
  plain.push_back(young);
  struct Stock { Row row; std::vector<uint8_t> abilities, card; };
  std::vector<Stock> stock;
  for (const auto& h : plain) {
    Owned()[2] = h;
    StartBattle(1, 2, 8);
    NewCard();
    DrawCard(h);
    stock.push_back({PlayerRow(0), Abilities(0), CardBytes()});
  }
  CHECK(Ref<uint16_t>(stock[0].row.b, 4) == 500);
  struct Speeds { float run, dash; };
  std::vector<Speeds> speeds;
  const auto each = [&](auto f) {
    for (int model : {0x3C, 0x3D, 0x3E, 0x3F, 0x40})
      for (float speed : {15.0f, 25.0f, 27.5f, 30.0f})
        for (int k = 0; k < 8; ++k) { Ride(model, speed, k & 1, (k & 2) != 0, (k & 4) == 0); f(model, speed, k); }
  };
  each([&](int, float, int) { speeds.push_back({g_run, g_dash}); });

  DrawCard(king);   // sets the banks of the screens
  const std::vector<std::string> stock_names = Names(king);
  std::printf("%s | %s | %s | %s | %s\n", stock_names[0].c_str(), stock_names[1].c_str(), stock_names[2].c_str(), stock_names[3].c_str(), stock_names[4].c_str());

  // Unexpected bytes: nothing goes in.
  for (uint32_t a : {0x430AF6u, 0x430B8Bu, 0x4F7F17u, 0x4F7F85u, 0x72500Eu, 0x56F147u, 0x56F6D9u, 0x56FA63u, 0x56DAF9u, 0x4FF7F1u, 0x57220Au, 0x5684FCu, 0x568509u, 0x56EB7Fu, 0x56F24Fu, 0x56F25Du, 0x5E9609u, 0x5F0391u, 0x5F039Eu, 0x56851Au, 0x56EB9Du, 0x56F26Fu, 0x5E9627u, 0x5F03AEu}) {
    Img<uint8_t>(a) ^= 1;
    g_log.clear();
    InstallKingHorses();
    CHECK(g_detours == 0 && Lines("not installed") == 1 && Lines("\n") == 1);
    Img<uint8_t>(a) ^= 1;
  }
  for (uint32_t a : {0x40CB76u, 0x42CB24u}) {
    Img<uint8_t>(a) ^= 1;
    g_log.clear();
    InstallChallenges();
    CHECK(Lines("not installed") == 1 && Img<uint8_t>(0x40CB74) == 0xE8);
    Img<uint8_t>(a) ^= 1;
  }
  g_log.clear();
  InstallKingHorses();
  InstallChallenges();
  CHECK(g_detours == 3 && Lines(": installed") == 2 && Lines("\n") == 2);

  // Battle start: 600 or 550 for a True horse and nothing else changed, stock for all others; the save stays as it is.
  for (size_t i = 0; i < plain.size(); ++i) {
    Owned()[2] = plain[i];
    StartBattle(1, 2, 8);
    CHECK(!std::memcmp(&PlayerRow(0), &stock[i].row, 14) && Abilities(0) == stock[i].abilities);
  }
  for (size_t i = 0; i < horses.size(); ++i) {
    Owned()[2] = horses[i];
    const std::vector<uint8_t> save(kExe + kSave - 0x400000, kExe + kSave - 0x400000 + 0x33D18);
    StartBattle(1, 2, 8);
    Row want = stock[i].row;
    const size_t k = i % kTrueHorses;
    for (int at : {4, 8, 10, 12}) Ref<uint16_t>(want.b, at) = i < kTrueHorses || k == 7 ? 600 : 550;
    if (k == 7) Ref<uint16_t>(want.b, 8) = Ref<uint16_t>(want.b, 12) = 650;
    if (k == 7) want.b[1] = dw6::game::kDemonicColour;  // his own look; the texture number of model 0x40 leaves it out
    if (k == 8) want.b[1] = dw6::game::kMatsukazeColour;
    CHECK(!std::memcmp(&PlayerRow(0), &want, 14) && Abilities(0) == stock[i].abilities);
    CHECK(!std::memcmp(save.data(), kExe + kSave - 0x400000, save.size()));
    CHECK(PlayerRow(1).b[4] == 0xCC);
  }
  Owned()[5] = horses[0];
  Owned()[2] = plain[1];
  StartBattle(2, 2, 5);
  CHECK(Ref<uint16_t>(PlayerRow(0).b, 4) == 500 && Ref<uint16_t>(PlayerRow(1).b, 4) == 600);
  StartBattle(2, 5, 5);
  CHECK(Ref<uint16_t>(PlayerRow(0).b, 4) == 600 && Ref<uint16_t>(PlayerRow(1).b, 4) == 600);
  StartBattle(1, 8, 8);   // on foot
  CHECK(PlayerRow(0).b[4] == 0xCC);

  // Attack: 650 in battle too. The cut is the instruction that the game runs for every horse.
  CHECK(Img<uint16_t>(0x4FF7F1) == 650 && Img<uint32_t>(0x4FF7F9) == 650 && Img<uint8_t>(0x4FF7F8) == 0xB8);
  CHECK(Img<uint8_t>(0x57220A) == 5);

  // Speed: only a Red Hare above the limit differs from the stock getter.
  size_t n = 0;
  each([&](int model, float speed, int k) {
    if (model == 0x40 && speed > 26) {
      const bool rider = (k & 4) == 0;
      const double want = (speed * 1.1 + (rider && (k & 1) ? 3 : 0)) * (rider && (k & 2) ? 0.8 : 1);
      CHECK(Near(g_run, want) && Near(g_dash, want * 5 / 3));
    } else {
      CHECK(Bits(g_run) == Bits(speeds[n].run) && Bits(g_dash) == Bits(speeds[n].dash));
    }
    ++n;
  });
  for (const int colour : {0, 5, 0x44, 0x45})
    for (int k = 0; k < 8; ++k) {
      Ride(0x40, 30.0f, k & 1, (k & 2) != 0, (k & 4) == 0, colour);
      const bool rider = (k & 4) == 0;
      const double want = ((colour == 0x45 ? 30 : 33) + (rider && (k & 1) ? 3 : 0)) * (rider && (k & 2) ? 0.8 : 1);
      CHECK(Near(g_run, want) && Near(g_dash, want * 5 / 3));   // Matsukaze: 600 and not a step more
    }

  // Cards. Stock horses: every byte as before, also right after a True horse on the same quads.
  for (size_t i = 0; i < plain.size(); ++i) {
    NewCard();
    DrawCard(plain[i]);
    CHECK(CardBytes() == stock[i].card);
  }
  const char* const stock_title = Img<const char*>(0x7501E8 + 4 * 0x23);
  for (size_t i = 0; i < horses.size(); ++i) {
    NewCard();
    DrawCard(plain[i]);
    const auto texts = g_texts;
    DrawCard(horses[i]);
    CHECK(g_texts.size() == texts.size() && names[i % 9] == std::string(TrueHorseName(static_cast<int>(i % 9) + 1)));
    int found = 0, number = 0;
    for (const Text& t : g_texts) {
      found |= t.offset == 0x4C8 && t.text == names[i % 9] ? 1 : t.offset == 0xD1C && t.text == titles[i % 9] ? 2 : 0;
      number += t.text == "600" ? 1 : t.text == "650" ? 100 : t.text == "550" ? 10 : 0;
    }
    CHECK(found == 3 && number == (i % 9 == 7 ? 202 : i < 9 ? 4 : 40));
    for (int b = 0; b < 4; ++b) {
      const int blue = i < 9 || i % 9 == 7 ? 48 : 226;   // gold, silver
      CHECK(Bar(b)[2].rect[2] <= Bar(b)[1].rect[2] && Bar(b)[2].rect[2] > Bar(b)[2].rect[0]);
      CHECK(Bar(b)[2].color[2] == blue && Bits(Bar(b)[2].rect[2]) == Bits(Bar(b)[1].rect[2]));
    }
    // The picture from the own sheet, in the place of the stock one.
    const auto& picture = Ref<Quad>(g_card, 0xC80);
    const auto& stock_picture = *reinterpret_cast<const Quad*>(stock[i].card.data() + 0xC80);
    CHECK(picture.texture == 0x2000 + 45 && !std::memcmp(picture.rect, stock_picture.rect, 16) && !(picture.flags & 0x80));
    CHECK(Near(picture.uv[0], i % 9 % 5 * 400 / 2048.0) && Near(picture.uv[1], i % 9 / 5 * 336 / 1024.0) && Near(picture.uv[2], (i % 9 % 5 + 1) * 400 / 2048.0) && Near(picture.uv[3], (i % 9 / 5 + 1) * 336 / 1024.0));
    // Six abilities, none over another, all inside the card, in the order of their bits.
    std::vector<Quad> rows;
    for (uint32_t o : {0x1B88u, 0x1BBCu, 0x1BF0u, 0x1C24u, 0xD1C + 30 * 0x34u, 0xD1C + 31 * 0x34u}) rows.push_back(Ref<Quad>(g_card, o));
    for (size_t r = 0; r < rows.size(); ++r) {
      CHECK(!(rows[r].flags & 0x80) && rows[r].mode == 0 && rows[r].texture == rows[0].texture && !std::memcmp(rows[r].color, rows[0].color, 4));
      CHECK(rows[r].rect[0] >= 40 + 200 && rows[r].rect[2] <= 40 + 480 && rows[r].rect[3] <= 40 + 384);
      for (size_t o = 0; o < r; ++o) {
        CHECK(rows[o].rect[0] >= rows[r].rect[2] || rows[o].rect[2] <= rows[r].rect[0] || rows[o].rect[1] >= rows[r].rect[3] || rows[o].rect[3] <= rows[r].rect[1]);
        CHECK(std::memcmp(rows[o].uv, rows[r].uv, 16));
      }
    }
    // The frame of the card as in the stock game.
    CHECK(!std::memcmp(g_card, stock[i].card.data(), 18 * 0x34));
    Dump((TrueHorseName(static_cast<int>(i % 9) + 1) + std::string(i < 9 ? "" : ", Master")).c_str());
    // Without the sheet: the stock picture.
    g_sheets = 45;
    DrawCard(horses[i]);
    CHECK(!std::memcmp(&Ref<Quad>(g_card, 0xC80), &stock_picture, 0x34));
    g_sheets = 46;
    DrawCard(horses[i]);
    // A stock horse on the same quads. The two letters at the end of the title come back with the text, which is not drawn here.
    DrawCard(plain[i]);
    std::memcpy(g_card + 0xD1C + 30 * 0x34, stock[i].card.data() + 0xD1C + 30 * 0x34, 2 * 0x34);
    CHECK(!std::memcmp(g_card, stock[i].card.data(), kCardBytes));
  }
  CHECK(Img<const char*>(0x7501E8 + 4 * 0x23) == stock_title);
  NewCard();
  DrawCard(king);
  Dump("Red Hare King, stock");
  NewCard();
  DrawCard(young);
  Dump("a young horse, stock");
  // The name, in all five places. Every record has King as the second word, also that of the Demonic Red Hare; his is not shown.
  CHECK(horses[7].name2 == 26);
  for (size_t i = 0; i < horses.size(); ++i) CHECK(Names(horses[i]) == std::vector<std::string>(5, names[i % 9]));
  CHECK(Names(king) == stock_names && stock_names.size() == 5 && stock_names[0] == stock_names[4] && stock_names[0].size() > 3);
  // An edited save: 700 without the marker stays in the frame.
  HorseRecord edited = king;
  edited.speed = edited.jump = 700;
  NewCard();
  DrawCard(edited);
  CHECK(HasText("700"));
  for (int b = 0; b < 4; ++b) CHECK(Bar(b)[2].rect[2] <= Bar(b)[1].rect[2]);

  // The end of a won battle.
  JumpTo(0x42CB20, reinterpret_cast<void*>(&MakeResultsStub));
  auto& test = dw6::config::Get().test_true_horse;
  auto* drops = reinterpret_cast<HorseRecord*>(g_results + 0x148);
  for (int i = 0; i < 8; ++i) Owned()[i] = plain[1];
  Img<uint32_t>(kFlow + 0x6B0) = 2;
  Img<uint32_t>(kFlow + 0x694) = 3;
  Img<uint32_t>(kFlow + 0x69C) = 15;
  Ref<uint32_t>(g_battle, 0x18) = 4;
  Ref<uint32_t>(g_stats, 0x1F0) = 1;
  uint8_t expected[sizeof g_results];
  for (g_stock_drops = 0; g_stock_drops <= 4; ++g_stock_drops) {
    MakeResults(expected);
    const auto* was = reinterpret_cast<const HorseRecord*>(expected + 0x148);
    test = 0;
    g_log.clear();
    g_toast.clear();
    Win();
    CHECK(!std::memcmp(g_results, expected, sizeof expected) && g_toast.empty());
    CHECK(Lines("battle won: scenario 2, mode 3, difficulty 4, officer 15, 912 K.O.s, targets 101, 12:34") == 1);
    for (uint32_t number = 1; number <= kTrueHorses; ++number) {
      test = number;
      Win();
      CHECK(TrueHorseNumber(drops[0]) == static_cast<int>(number) && TrueHorseStat(drops[0]) == 600 && !g_toast.empty());
      CHECK(!std::memcmp(drops + 1, was, 3 * sizeof(HorseRecord)));
      CHECK(!std::memcmp(g_results, expected, 0x148) && !std::memcmp(drops + 4, expected + 0x148 + 4 * 0x3C, sizeof expected - 0x148 - 4 * 0x3C));
      for (int i = 1; i < 4; ++i) CHECK(drops[i].breed > 5 || drops[i].name1 != drops[0].name1 || drops[i].name2 != drops[0].name2);
      for (int i = 0; i < 8; ++i) CHECK(Owned()[i].name1 != drops[0].name1 || Owned()[i].name2 != drops[0].name2);
      // Owned now: no second one.
      const HorseRecord keep = Owned()[6];
      Owned()[6] = drops[0];
      Win();
      CHECK(!std::memcmp(g_results, expected, sizeof expected));
      Owned()[6] = keep;
    }
  }
  std::printf("%s\n", g_toast.c_str());
  ChallengeTest();
}

// --- challenges -----------------------------------------------------------------------
using dw6::game::Challenge;
using dw6::game::ChallengesFrame;
static uint8_t* g_units;
static uint8_t* Unit(uint32_t place) { return g_units + 0x2A0 + place * 0xF8; }
static uint32_t& PlayerLife(uint32_t player) { return Ref<uint32_t>(g_units, 0x5020 + (20 + player) * 0x268 + 0x38); }
static void Time(uint32_t minutes, uint32_t seconds) { Ref<uint32_t>(g_battle, 0x20) = (minutes * 60 + seconds) * 60; }
static uint32_t OwnPlace(int player) { return Ref<uint32_t>(g_stats, player * 0xF8 + 0x98); }
static void Defeat(uint32_t place, int player) {   // -1: an ally
  // The game's own function: flags and killer. Then the mask, as 0x53B582-0x53B5C0.
  const uint32_t killer = player >= 0 ? OwnPlace(player) : 40;
  __asm {
    pushad
    push killer
    mov eax, place
    mov edx, 0x525BF0
    call edx
    add esp, 4
    popad
  }
  if (player >= 0 && !(Ref<uint16_t>(Unit(place), 0x5C) & 0x10)) Ref<uint32_t>(g_stats, player * 0xF8 + place / 32 * 4) |= 1u << place % 32;
}
// The two ways to come back: by the script (FUN_00526260 makes the unit new with this function), and by chance under
// another leader (FUN_00525d00).
static void ScriptReturn(uint32_t place) {
  uint8_t* unit = Unit(place);
  __asm {
    pushad
    mov esi, unit
    mov eax, 0x50
    mov edx, 0x424C90
    call edx
    popad
  }
}
static void ChanceReturn(uint32_t place) { Ref<uint16_t>(Unit(place), 0x5C) = 0x10; }
static uint8_t* g_events;
static void Event(uint32_t n) { Ref<uint32_t>(g_events, 0x1984 + n / 32 * 4) |= 1u << n % 32; }
// The game's condition 90 (life of the players, comparison 2: equal) and 60 (officer defeated by a player).
static bool GameLifeIs(uint32_t player, uint32_t percent) {
  uint32_t condition[5] = {90, 0, 36, percent, 2}, place = Ref<uint32_t>(g_stats, player * 0xF8 + 0x98);
  uint8_t yes = 0;
  __asm {
    push edi
    lea edi, condition
    mov eax, place
    mov edx, 0x53BED0
    call edx
    mov yes, al
    pop edi
  }
  return yes != 0;
}
static bool GameDefeated(uint32_t place) {
  uint32_t condition[3] = {60, 0, place}, state = 9;
  __asm {
    lea eax, state
    lea ecx, condition
    push eax
    mov edx, 0x53BB70
    call edx
  }
  return state == 3;
}

// A battle from its start; each test changes one thing.
static void NewBattle(uint32_t scenario, uint32_t difficulty, uint32_t officer0, uint32_t officer1 = 0x29) {
  ChallengesFrame(-1);
  std::memset(g_units, 0, 0x5020 + 40 * 0x268);
  for (uint32_t i = 0; i < 2; ++i) {
    static uint16_t squads[2][2] = {{7, 20}, {7, 21}};
    Ref<uint32_t>(g_stats, i * 0xF8 + 0x98) = i;
    std::memset(g_stats + i * 0xF8, 0, 8);
    Ref<uint32_t>(Unit(i), 0x4C) = 1;
    Ref<uint32_t>(Unit(i), 0xF0) = 2;
    Ref<uint16_t*>(Unit(i), 0xE8) = squads[i];
    PlayerLife(i) = 1000;
  }
  std::memset(g_events, 0, 0x2000);
  Img<uint32_t>(kFlow + 0x6B0) = scenario;
  Img<uint32_t>(kFlow + 0x694) = 3;
  Img<uint32_t>(kFlow + 0x69C) = officer0;
  Img<uint32_t>(kFlow + 0x6A0) = officer1;
  Ref<uint32_t>(g_battle, 0x18) = difficulty;
  Ref<uint32_t>(g_stats, 0x1F0) = officer1 == 0x29 ? 1 : 2;
  Time(0, 0);
  g_log.clear();
  g_toast.clear();
  dw6::game::g_weapons.clear();
}
static uint32_t g_kos[2], g_targets;
static void __cdecl MakeResults2(uint8_t* results) {
  std::memset(results, 0, sizeof g_results);
  for (int i = 0; i < 2; ++i) Ref<uint32_t>(results, i * 0x34) = g_kos[i];
  Ref<uint32_t>(results, 0x0C) = g_targets;
  Ref<uint32_t>(results, 0x1C) = Ref<uint32_t>(g_battle, 0x20);
  for (int i = 0; i < 4; ++i) Ref<uint32_t>(results, 0x148 + i * 0x3C) = i < g_stock_drops ? 1 : 6;
  for (int i = 0; i < 14; ++i) Ref<uint32_t>(results, 0x68 + i * 0x10) = 174;
}
static __declspec(naked) void MakeResults2Stub() {
  __asm {
    push eax
    call MakeResults2
    add esp, 4
    ret
  }
}
// The horse and the number of weapons that this win brings.
static int WonHorse() {
  Win();
  return dw6::game::TrueHorseNumber(*reinterpret_cast<HorseRecord*>(g_results + 0x148));
}

static uint32_t Flags(uint32_t place) { return Ref<uint16_t>(Unit(place), 0x5C); }
// Officers who come back, and Lu Bu's rule with the numbers of the real stage: 7 Cao Cao, 8-12 the others, 23 the end of
// the first phase, 52 the event of the return, 56-64 one for each. Lu Bu holds place 2 there.
static void SecondDefeatTest() {
  using namespace dw6::game;
  const Challenge plain = {0, 10, 27, 3, 0, 0, false, 0, {{"Zhang He", 15}}};
  UseChallenges(&plain, 1);
  for (const bool script : {true, false}) {
    NewBattle(27, 3, 10);
    ChallengesFrame(0);
    Time(2, 0), Defeat(15, -1);
    ChallengesFrame(0);
    CHECK(g_toast == "Mythic can no longer be won:\nsomebody else defeated Zhang He");
    Time(3, 0), Ref<uint16_t>(Unit(15), 0x5C) |= 4;
    ChallengesFrame(0);
    g_toast.clear();
    Time(4, 0), script ? ScriptReturn(15) : ChanceReturn(15);
    ChallengesFrame(0);
    CHECK(script ? g_toast.find("Mythic can be won again:") == 0 : g_toast.empty());
    Time(5, 0), Defeat(15, 0);
    ChallengesFrame(0);
    CHECK((ReadStageResult(g_results).beaten[0][15] == 5 * 3600) == script);
    Win();
    CHECK(g_weapons.size() == size_t{script} && Lines("lost at") == 1 && Lines("open again at 4:00") == int{script});
  }

  static const Challenge table[] = {
#include "game/challenge_table.inc"
  };
  const Challenge* lubu = std::find_if(std::begin(table), std::end(table), [](const Challenge& c) { return c.officer == 16 && !c.horse; });
  CHECK(lubu->returns_end == 23 && lubu->kos == 1200 && lubu->scenario == 2 && lubu->difficulty == 3 && !lubu->rivals[0].returns);
  for (int k = 1; k < 6; ++k) CHECK(lubu->rivals[k].place == 7 + k && lubu->rivals[k].returns == 54u + 2 * k);
  g_kos[0] = 1200;
  // Alone, and with the whole table: there the rule of the Red Hare runs in the same battle.
  for (const bool alone : {true, false}) {
  alone ? UseChallenges(lubu, 1) : UseChallenges(table, std::size(table));
  // Steps: 0 start, 1 before the first defeats, 2 the events have run, 3 they are back, 4 before the last one falls, 5 before the win.
  const auto play = [&](const std::function<void(int)>& change, bool last_frame = true) {
    NewBattle(2, 3, 16);
    Ref<uint32_t>(g_stats, 0x98) = 2;
    Ref<uint32_t>(Unit(2), 0x4C) = 1, Ref<uint32_t>(Unit(2), 0xF0) = 2, Ref<uint16_t*>(Unit(2), 0xE8) = Ref<uint16_t*>(Unit(0), 0xE8);
    Ref<uint16_t>(Unit(7), 0x5C) = 1;
    change(0);
    ChallengesFrame(0);
    CHECK((g_toast.find("Challenge: Mythic\nattack 120, seven attributes\nOn Chaos") == 0) == alone && g_toast.find("Challenge: Mythic\n") != std::string::npos);
    Time(5, 0);
    change(1);
    for (uint32_t p = 8; p <= 12; ++p) if (!(Flags(p) & 2)) Defeat(p, p % 2 ? 0 : -1);   // whoever is first
    ChallengesFrame(0);
    CHECK(ReadStageResult(g_results).again[0][9] == kNever);
    Time(6, 0);
    for (uint32_t p = 8; p <= 12; ++p) if (Flags(p) & 2) Ref<uint16_t>(Unit(p), 0x5C) |= 4;
    Ref<uint16_t>(Unit(7), 0x5C) = 0;
    ChallengesFrame(0);
    Time(7, 0);
    Event(23);
    for (uint32_t p = 8; p <= 12; ++p) if (Flags(p) & 4) Event(p * 2 + 40);
    change(2);
    ChallengesFrame(0);   // the event has run, the unit still shows its first defeat
    for (uint32_t p = 8; p <= 12; ++p) CHECK(ReadStageResult(g_results).again[0][p] == kNever);
    Ref<uint32_t>(g_battle, 0x20) += 60;
    for (uint32_t p = 8; p <= 12; ++p) if (Flags(p) & 4) ScriptReturn(p);
    change(3);
    ChallengesFrame(0);
    Time(9, 0);
    ChallengesFrame(0);
    Time(9, 1);
    for (uint32_t p = 7; p <= 11; ++p) if (!(Flags(p) & 2)) Defeat(p, 0);
    ChallengesFrame(0);
    Time(10, 0);
    change(4);
    if (!(Flags(12) & 2)) Defeat(12, 0);
    if (last_frame) ChallengesFrame(0);
    change(5);
    Win();
    return g_weapons.size();
  };
  CHECK(play([](int n) { if (n == 1) std::printf("%s\n", g_toast.c_str()); }) == 1 && Lines("the second time at") == 5 && (!alone || Lines("lost at") == 0) && g_given_attack == 120);
  CHECK(play([](int) {}, false) == 1);   // the last hit after the last frame
  CHECK(play([](int n) { if (n == 5) Img<uint8_t*>(0x75C430) = nullptr; }) == 1);   // the units are gone already
  Img<uint8_t*>(0x75C430) = g_units;
  CHECK(play([](int n) { if (n == 5) g_kos[0] = 1199; }) == 0 && g_toast.ends_with("Mythic not won: 1,199 of 1,200 K.O.s"));
  g_kos[0] = 1200;
  CHECK(play([](int n) { if (n == 4) Defeat(12, -1); }) == 0 && Lines("somebody else defeated Zhang Jiao the second time") == 1);
  CHECK(g_toast.ends_with("Mythic not won: Zhang Jiao not defeated by you the second time"));
  CHECK(play([](int n) { if (n == 3) Defeat(7, -1); }) == 0 && Lines("somebody else defeated Cao Cao") == 1);
  // Cao Cao's camp entered while Yuan Shao still stood: he stays on the field and never comes back.
  CHECK(play([](int n) {
    static uint16_t keep;
    if (n == 2) keep = static_cast<uint16_t>(Flags(11)), Ref<uint16_t>(Unit(11), 0x5C) = 0, Ref<uint32_t>(g_events, 0x1984 + 4) &= ~(1u << (62 - 32));
  }) == 0 && Lines("lost at 9:00, Yuan Shao will not come back") == 1);
  // The event of the return ran, but the unit stays as it was.
  CHECK(play([](int n) { if (n == 3) Ref<uint16_t>(Unit(11), 0x5C) = 6; }) == 0 && Lines("lost at 9:00, Yuan Shao will not come back") == 1);
  // Resumed: all back and Liu Bei beaten the second time, by the player or by an ally.
  for (const int first : {0, -1}) {
    NewBattle(2, 3, 16);
    Ref<uint32_t>(g_stats, 0x98) = 2;
    Time(12, 0);
    Event(23);
    for (uint32_t p = 8; p <= 12; ++p) Event(p * 2 + 40);
    Defeat(8, first);
    ChallengesFrame(0);
    Time(13, 0);
    for (uint32_t p = 7; p <= 12; ++p) if (p != 8) Defeat(p, 0);
    ChallengesFrame(0);
    Win();
    CHECK(g_weapons.size() == (first == 0 ? 1u : 0u));
  }
  // Another try after a battle in which they had come back: nothing of it is left.
  CHECK(play([](int) {}) == 1);
  NewBattle(2, 3, 16);
  Ref<uint32_t>(g_stats, 0x98) = 2;
  ChallengesFrame(0);
  for (uint32_t p = 7; p <= 12; ++p) Defeat(p, 0);   // the first time only
  Time(3, 0);
  ChallengesFrame(0);
  Win();
  CHECK(g_weapons.empty());
  }
}

// Which weapon the difficulty gives, and to whom.
static void StrengthTest() {
  using namespace dw6::game;
  const Challenge rule = {0, 10, 27, 3, 0, 0, false, 0, {}};
  UseChallenges(&rule, 1);
  for (const uint32_t owned : {0u, 120u, 150u})
    for (const uint32_t difficulty : {2u, 3u, 4u}) {
      g_owns_weapon = owned ? 10 : -1, g_owned_attack = owned;
      NewBattle(27, difficulty, 10);
      ChallengesFrame(0);
      const std::string start = g_toast;
      const uint32_t attack = difficulty == 4 ? 150 : 120;
      const bool open = difficulty >= 3 && owned < attack;
      CHECK((start.find("Challenge: Mythic\n" + std::string(difficulty == 4 ? "attack 150, eight" : "attack 120, seven")) == 0) == open);
      if (difficulty == 3 && owned == 120) CHECK(start.find("You have the Mythic with attack 120.\nOn Chaos you can win the stronger one here:") == 0);
      else if (!open) CHECK(start.empty());
      if (difficulty >= 3) std::printf("-- owned %u, difficulty %u\n%s\n", owned, difficulty, start.c_str());
      g_toast.clear();
      Win();
      CHECK(g_weapons.size() == size_t{open} && (!open || g_given_attack == attack));
      CHECK(open ? g_toast.find("Challenge won: Mythic, attack " + std::to_string(attack)) == 0 : g_toast.empty());
    }
  g_owns_weapon = -1, g_owned_attack = 150;
  // An officer whose mythic weapon is not there: a line in the log, nothing else.
  const Challenge missing = {0, 40, 27, 3, 0, 0, false, 0, {}};
  UseChallenges(&missing, 1);
  NewBattle(27, 4, 40);
  ChallengesFrame(0);
  Win();
  CHECK(g_weapons.empty() && g_toast.empty() && Lines("officer 40 has no mythic weapon") == 1);
}

static uint32_t WonStat() { return dw6::game::TrueHorseStat(*reinterpret_cast<dw6::game::HorseRecord*>(g_results + 0x148)); }

static void ChallengeTest() {
  using namespace dw6::game;
  g_units = Block(0x5020 + 300 * 0x268);
  g_events = Block(0x2000);
  Img<uint8_t*>(0x75C430) = g_units;
  Img<uint8_t*>(0x75C438) = Block(80 * 0x90);
  Img<uint8_t*>(0x75C4F0) = g_events;
  JumpTo(0x42CB20, reinterpret_cast<void*>(&MakeResults2Stub));
  auto& on = dw6::config::Get().challenges;
  dw6::config::Get().test_true_horse = 0;
  g_stock_drops = 0;
  for (int i = 0; i < 8; ++i) Owned()[i] = StockKing(0, 0x3C, 1);
  g_targets = 7;

  // Life and defeated officers as the game's own conditions see them.
  NewBattle(27, 4, 10, 16);
  for (uint32_t life = 1; life <= 1000; ++life) {
    NewBattle(27, 4, 10, 16);
    PlayerLife(0) = life, PlayerLife(1) = 1001 - life;
    on = 1;
    ChallengesFrame(0);
    const StageResult r = ReadStageResult(g_results);
    CHECK(GameLifeIs(0, r.life[0]) && GameLifeIs(1, r.life[1]));
  }
  for (uint32_t place = 2; place < 36; ++place)
    for (int player = -1; player < 2; ++player) {
      NewBattle(27, 4, 10, 16);
      ChallengesFrame(0);
      Time(3, 7);
      Defeat(place, player);
      ChallengesFrame(0);
      Time(4, 0);
      ChallengesFrame(0);
      const StageResult r = ReadStageResult(g_results);
      for (int i = 0; i < 2; ++i)
        for (uint32_t k = 2; k < 36; ++k) CHECK(r.beaten[i][k] == (k == place && i == player ? 187u * 60 : kNever));
      CHECK(GameDefeated(place) == (player >= 0));
    }

  // One officer, one stage: K.O.s, time, stage, difficulty.
  const Challenge first[] = {{7, 10, 27, 3, 700, 20, false, 0, {}}};
  UseChallenges(first, 1);
  const auto play = [&](uint32_t scenario, uint32_t difficulty, uint32_t officer, uint32_t kos, uint32_t ticks) {
    NewBattle(scenario, difficulty, officer);
    ChallengesFrame(0);
    Ref<uint32_t>(g_battle, 0x20) = ticks;
    ChallengesFrame(0);
    g_kos[0] = kos;
    return WonHorse();
  };
  constexpr uint32_t k20 = 20 * 3600;
  on = 0;
  CHECK(play(27, 3, 10, 700, k20) == 0 && g_toast.empty() && Lines("challenges") == 0);
  on = 1;
  for (g_stock_drops = 0; g_stock_drops <= 4; ++g_stock_drops) {
    CHECK(play(27, 3, 10, 700, k20) == 7 && Lines("won") >= 1 && g_toast.find("Challenge won: True Frost King, 550 in every stat\n") == 0 && WonStat() == 550);
    for (int i = 1; i < 4; ++i) CHECK((Ref<uint32_t>(g_results, 0x148 + i * 0x3C) == 1) == (i <= g_stock_drops));
  }
  g_stock_drops = 0;
  CHECK(play(27, 4, 10, 9999, 1) == 7 && WonStat() == 600 && g_toast.find("Challenge won: True Frost King, 600 in every stat\n") == 0);
  CHECK(play(27, 3, 10, 699, k20) == 0 && g_toast == "True Frost King not won: 699 of 700 K.O.s");
  CHECK(play(27, 3, 10, 700, k20 + 1) == 0 && g_toast == "True Frost King not won: 20:00 instead of 20 minutes");
  CHECK(play(27, 2, 10, 700, k20) == 0 && g_toast.empty() && Lines("only on Master or harder") == 1);
  CHECK(play(26, 3, 10, 700, k20) == 0 && g_toast.empty() && Lines("challenges") == 0);
  CHECK(play(27, 3, 11, 700, k20) == 0 && g_toast.empty() && Lines("challenges") == 0);
  // Owned already: in the save, and in the list of this battle.
  Owned()[3] = MakeTrueHorse(7, 5, kMasterHorse);
  CHECK(play(27, 3, 10, 700, k20) == 0 && Lines("owned already") == 2 && g_log.find("stronger one here: 600 in every stat") == std::string::npos);
  NewBattle(27, 3, 10);
  ChallengesFrame(0);
  CHECK(g_toast == "You have the True Frost King with 550 in every stat.\nOn Chaos you can win the stronger one here: 600 in every stat");
  CHECK(play(27, 4, 10, 700, k20) == 7 && WonStat() == 600);   // the better one, beside the first
  Owned()[3] = MakeTrueHorse(7, 5);
  CHECK(play(27, 4, 10, 700, k20) == 0 && g_toast.empty() && Lines("owned already") == 2);
  CHECK(play(27, 3, 10, 700, k20) == 0 && g_toast.empty() && Lines("owned already") == 2);
  Owned()[3] = MakeTrueHorse(6, 5);
  CHECK(play(27, 3, 10, 700, k20) == 7);
  Owned()[3] = StockKing(0, 0x3C, 1);
  dw6::config::Get().test_true_horse = 7;
  CHECK(play(27, 3, 10, 700, k20) == 7 && Ref<uint32_t>(g_results, 0x148 + 0x3C) == 6 && Lines("owned already") == 1);
  dw6::config::Get().test_true_horse = 0;

  // Two players: each with their own K.O.s; two rules for one horse give one horse.
  const Challenge two[] = {{7, 10, 27, 3, 700, 0, false, 0, {}}, {7, 29, 27, 3, 700, 0, false, 0, {}}, {0, 29, 27, 4, 500, 0, false, 0, {}}};
  UseChallenges(two, 3);
  for (uint32_t a : {699u, 700u})
    for (uint32_t b : {499u, 699u, 700u}) {
      NewBattle(27, 4, 10, 29);
      ChallengesFrame(0);
      g_kos[0] = a, g_kos[1] = b;
      CHECK(WonHorse() == (a == 700 || b == 700 ? 7 : 0));
      CHECK(Ref<uint32_t>(g_results, 0x148 + 0x3C) == 6);
      CHECK(g_weapons == (b >= 500 ? std::vector<std::pair<uint32_t, uint32_t>>{{1, 29}} : std::vector<std::pair<uint32_t, uint32_t>>{}));
    }
  g_owns_weapon = 29;
  NewBattle(27, 4, 10, 29);
  Win();
  CHECK(g_weapons.empty());
  g_owns_weapon = -1;

  // Everything at once. change: what differs from a perfect battle.
  const Challenge all[] = {{0, 10, 27, 4, 700, 30, true, 30, {{"Zhang He", 15, 10}, {"Xu Huang", 17, 0}}}};
  UseChallenges(all, 1);
  g_kos[0] = 700;
  const auto feat = [&](const std::function<void(int)>& change) {   // called before each step with its number
    NewBattle(27, 4, 10);
    g_targets = 7;
    change(0);
    ChallengesFrame(0);
    Time(10, 0);
    change(1);
    if (!(Ref<uint16_t>(Unit(15), 0x5C) & 2)) Defeat(15, 0);
    ChallengesFrame(0);
    Time(29, 0);
    change(2);
    if (!(Ref<uint16_t>(Unit(17), 0x5C) & 2)) Defeat(17, 0);
    change(3);
    Win();
    return g_weapons.size();
  };
  CHECK(feat([](int) {}) == 1);
  std::printf("%s\n", g_log.c_str());
  CHECK(feat([](int n) { if (n == 0) ChallengesFrame(0), std::printf("%s\n", g_toast.c_str()); }) == 1);
  CHECK(feat([](int n) { if (n == 1) Time(10, 1); }) == 0 && g_toast == "Mythic not won: Zhang He defeated at 10:01 instead of 10 minutes");
  CHECK(feat([](int n) { if (n == 1) Defeat(15, -1); }) == 0 && g_log.find("lost at 10:00, somebody else defeated Zhang He") != std::string::npos);
  CHECK(feat([](int n) { if (n == 2) Defeat(17, -1); }) == 0 && g_toast == "Mythic not won: Xu Huang not defeated by you");
  CHECK(feat([](int n) { if (n == 3) g_targets = 6; }) == 0 && g_toast == "Mythic not won: not all three targets met");
  CHECK(feat([](int n) { if (n == 1) PlayerLife(0) = 300; if (n == 2) PlayerLife(0) = 900; }) == 1);
  CHECK(feat([](int n) { if (n == 1) PlayerLife(0) = 299; if (n == 2) PlayerLife(0) = 900; }) == 0 && g_toast == "Mythic not won: life was at 29 %, below 30 %");
  CHECK(Lines("lost at") == 1);
  CHECK(feat([](int n) { if (n == 0) PlayerLife(0) = 0; if (n == 1) PlayerLife(0) = 500; }) == 1);   // not there yet in the first frames
  // The battle before still shows in the first frame: its defeats and its life do not count.
  CHECK(feat([](int n) {
    if (n == 0) Ref<uint32_t>(g_stats, 0) |= 1u << 15, PlayerLife(0) = 100, ChallengesFrame(0), Ref<uint32_t>(g_stats, 0) = 0, PlayerLife(0) = 1000;
    if (n == 1) Defeat(15, -1);
  }) == 0);
  CHECK(feat([](int n) { if (n == 0) PlayerLife(0) = 100, ChallengesFrame(0), PlayerLife(0) = 1000; }) == 1);
  // Pause and preparation do not start the battle again; the main menu between two battles does.
  CHECK(feat([](int n) { if (n == 2) ChallengesFrame(1), ChallengesFrame(2); }) == 1 && Lines("can be won in this battle") == 1);
  CHECK(feat([](int) {}) == 1 && Lines("can be won in this battle") == 1);
  // Resumed at 12:00 with Zhang He defeated: too late. At 9:00: in time.
  for (uint32_t minute : {12u, 9u}) {
    NewBattle(27, 4, 10);
    Time(minute, 0);
    Defeat(15, 0);
    ChallengesFrame(0);
    Time(20, 0);
    Defeat(17, 0);
    ChallengesFrame(0);
    Win();
    CHECK(g_weapons.size() == (minute == 9 ? 1u : 0u));
  }
  // The mod never saw the battle: no reward for what it cannot know.
  NewBattle(27, 4, 10);
  Defeat(15, 0), Defeat(17, 0);
  Win();
  CHECK(g_weapons.empty());
  // Challenge Mode: nothing is shown.
  NewBattle(27, 4, 10);
  Img<uint32_t>(kFlow + 0x694) = 4;
  ChallengesFrame(0);
  CHECK(g_toast.empty() && g_log.empty());

  // Every rule of the table: met exactly, then each condition missed by one.
  static const Challenge table[] = {
#include "game/challenge_table.inc"
  };
  SecondDefeatTest();
  StrengthTest();
  for (const Challenge& rule : table) {
    UseChallenges(&rule, 1);
    const auto run = [&](int miss) {   // 1 K.O.s, 2 time, 3 targets, 4 life, 5 difficulty, 6-11 an officer
      NewBattle(rule.scenario, rule.difficulty - (miss == 5), rule.officer);
      ChallengesFrame(0);
      Time(0, 1);
      PlayerLife(0) = std::max(1u, rule.life * 10 - (miss == 4));
      ChallengesFrame(0);
      uint32_t latest = 0;
      for (int k = 0; k < kMaxRivals; ++k) {
        if (!rule.rivals[k].name) break;
        if (rule.rivals[k].returns) {
          Time(1, 0), Defeat(rule.rivals[k].place, 0), ChallengesFrame(0);
          Event(rule.rivals[k].returns), ScriptReturn(rule.rivals[k].place), ChallengesFrame(0);
        }
        const uint32_t at = (rule.rivals[k].minutes ? rule.rivals[k].minutes * 3600 : 60) + (miss == 6 + k && rule.rivals[k].minutes);
        Ref<uint32_t>(g_battle, 0x20) = latest = std::max(latest, at);   // the clock never runs back within a battle
        Defeat(rule.rivals[k].place, miss == 6 + k && !rule.rivals[k].minutes ? -1 : 0);
        ChallengesFrame(0);
      }
      Ref<uint32_t>(g_battle, 0x20) = rule.minutes ? rule.minutes * 3600 + (miss == 2) : latest + 1;
      ChallengesFrame(0);
      g_kos[0] = rule.kos - (miss == 1);
      g_targets = miss == 3 ? 3 : 7;
      const int horse = WonHorse();
      return rule.horse ? horse == rule.horse : !g_weapons.empty();
    };
    CHECK(rule.officer >= 0 && rule.officer <= 50 && rule.name && rule.stage && (rule.officer == 40) != run(0));
    CHECK(!rule.kos || !run(1));
    CHECK(!rule.minutes || !run(2));
    CHECK(!rule.targets || !run(3));
    CHECK(!rule.life || !run(4));
    CHECK(!run(5));
    for (int k = 0; k < kMaxRivals; ++k) CHECK(!rule.rivals[k].name || !run(6 + k));
  }
  on = 0;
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

static LONG WINAPI OnCrash(EXCEPTION_POINTERS* e) {
  std::printf("CRASH %08lX at %p, address %08X\n", e->ExceptionRecord->ExceptionCode, e->ExceptionRecord->ExceptionAddress,
              static_cast<unsigned>(e->ExceptionRecord->ExceptionInformation[1]));
  const auto* sp = reinterpret_cast<const uint32_t*>(e->ContextRecord->Esp);
  for (int i = 0; i < 200; ++i)
    if (i < 12 || (sp[i] > 0x401000 && sp[i] < 0x6E3000)) std::printf("  %X", sp[i]);
  std::printf("\n");
  return EXCEPTION_EXECUTE_HANDLER;
}

int wmain(int argc, wchar_t** argv) {
  if (std::wstring(argv[argc - 1]) != L"child") return argc < 2 ? 2 : RunChild();
  if (argc == 4) g_quads = argv[2];
  SetUnhandledExceptionFilter(OnCrash);
  setvbuf(stdout, nullptr, _IONBF, 0);
  std::ifstream ef(std::wstring(argv[1]) + L"\\DW6_WIN.exe", std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(ef), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  Test();
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
