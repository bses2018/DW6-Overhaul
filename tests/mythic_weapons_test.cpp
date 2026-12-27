// Offline test of game/mythic_weapons.cpp with the game's own functions: a player's attack at battle start and at a level-up,
// one hit, the interim save, the weapon card, the three weapon lists, the model tables, the looks of mods\mythic, and the weapon after a won battle.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\mythic_weapons_test.cpp
//      src\game\mythic_weapons.cpp src\game\full_stats.cpp src\game\challenges.cpp src\game\king_horses.cpp src\game\slot42.cpp src\game\slot42_content.cpp
//      src\game\slot42_voice.cpp src\game\guest_bullets.cpp src\game\movesets.cpp src\game\weapon_kinds.cpp
//      src\game\weapon_models.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   mythic_weapons_test.exe <DW6_WIN.exe> <common\skill.bin> <game folder> <empty work folder> [file for the quads of the cards]
//
// Two processes: the 41 officers of the game alone, and with everybody and every moveset set that the game folder has. The
// game folder is only read; the exe's sections are mapped at 0x400000. Replaced in the image: sprintf (needs a running C
// library), the text layout (needs the fonts), and the two functions that load weapon models from the archive.
#include <windows.h>
#include <intrin.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/challenges.h"
#include "game/full_stats.h"
#include "game/game.h"
#include "game/movesets.h"
#include "game/mythic_weapons.h"
#include "game/own_files.h"
#include "game/ps2content.h"
#include "game/slot42.h"
#include "game/slot42_content.h"
#include "game/weapon_models.h"

using namespace dw6::game;

static int g_fail = 0, g_checks = 0;
static std::string g_log, g_toast;
static std::wstring g_dir, g_work;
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
}  // namespace dw6::config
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
}  // namespace dw6::log
namespace dw6::overlay {
void Toast(const char* fmt, ...) {
  char line[512];
  va_list a;
  va_start(a, fmt);
  std::vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_toast = line;
}
}  // namespace dw6::overlay
static __declspec(naked) void Return8() { __asm ret 8 }
static __declspec(naked) void Return4() { __asm ret 4 }
namespace dw6::hooks {
bool WriteMemory(void* at, const void* data, size_t size) { return std::memcpy(at, data, size) != nullptr; }
bool Matches(uintptr_t at, const uint8_t* want, size_t size) {
  return std::memcmp(reinterpret_cast<const void*>(at), want, size) == 0;
}
bool Detour(void* target, void* detour, void** original, const char*) {
  // Whole instructions without relative operands.
  const auto t = reinterpret_cast<uint32_t>(target);
  const int n = t == 0x4EF840 ? 10 : t == 0x423C10 ? 7 : t == 0x60DE10 ? 8 : t == 0x4EF5D0 || t == 0x502110 ? 5 : t == 0x4F7F10 ? 8 : t == 0x56F140 || t == 0x570580 ? 9 : 6;
  auto* tramp = static_cast<uint8_t*>(VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  std::memcpy(tramp, target, n);
  const auto jump = [](uint8_t* at, uint32_t to) {
    at[0] = 0xE9;
    *reinterpret_cast<uint32_t*>(at + 1) = to - reinterpret_cast<uint32_t>(at) - 5;
  };
  jump(tramp + n, t + n);
  jump(static_cast<uint8_t*>(target), reinterpret_cast<uint32_t>(detour));
  *original = t == 0x4EEAB0 ? reinterpret_cast<void*>(&Return8) : t == 0x4EED40 ? reinterpret_cast<void*>(&Return4) : tramp;
  return true;
}
}  // namespace dw6::hooks
namespace dw6::game {
static std::vector<std::wstring> g_paths;
int RegisterVirtualFile(const std::wstring& path) { return g_paths.push_back(path), static_cast<int>(g_paths.size()) - 1; }
bool VirtualFileRange(int id, uint32_t* offset, uint32_t* size) { return *offset = 0x10000u * (id + 1), *size = 100u + id, true; }
static std::vector<void (*)()> g_when_opened;
void OnArchiveOpened(void (*call)()) { g_when_opened.push_back(call); }
bool InstallOfficerSites() { return true; }
bool SaveHooksInstalled() { return true; }
std::wstring SaveFolderFile(const wchar_t* n) { return g_work + n; }
uint32_t SaveCrc32(const void*, size_t) { return 1; }
}  // namespace dw6::game

template <typename T>
static T& At(uintptr_t at) { return *reinterpret_cast<T*>(at); }
template <typename T>
static T& At(void* p, size_t off) { return *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + off); }
static uint32_t Address(const void* p) { return reinterpret_cast<uint32_t>(p); }

static uint8_t* const kExe = reinterpret_cast<uint8_t*>(0x400000);
constexpr size_t kImage = 0x3F4000;  // SizeOfImage rounded up
constexpr uint32_t kSave = 0x7B2A88, kFlow = 0x775018;
constexpr int kStock = 41, kAll = kStock + static_cast<int>(std::size(kGuestTable));
static bool g_full = false;

// The battle as far as these functions look at it.
static uint8_t g_players[0x400], g_desc[0x100], g_root[0x20], g_world[0x80000], g_moves[0x40], g_zero[0x8000];
static uint8_t g_tables[0x40], g_skills[0x100], g_results[0x200];
static uint8_t g_record[2][0xA8];
static uint8_t g_unused_vtable[0x200];

static bool __fastcall NoSkill(void*, void*, int) { return false; }

static uint8_t* Player(int i) { return g_world + 0xE30 + i * 0x2F0; }
static uint8_t* Enemy() { return g_world + 0x1410; }

static void InitActor(uint8_t* a, bool player) {
  std::memset(a, 0, 0x2D8);
  At<void*>(a, 0) = g_unused_vtable;
  At<uint32_t>(a, 0xE8) = player ? 1 : 0;
  At<void*>(a, 0x15C) = g_tables;
  At<uint8_t>(a, 0x3A) = 1;
}

static void Officer(int player, int officer, int level, uint32_t row, uint32_t bonus, bool all_skills = false) {
  uint8_t* r = g_record[player];
  std::memset(r, 0, sizeof g_record[0]);
  for (int i = 0; i < 8; ++i) {
    const uint32_t none[4] = {0xAE, 0, 3, 0};
    std::memcpy(r + 8 + 16 * i, none, sizeof none);
  }
  const uint32_t w[4] = {row, bonus, 1, 0x3F};
  std::memcpy(r + 8 + 16 * 2, w, sizeof w);  // the third weapon is the one carried
  if (all_skills) At<uint64_t>(r, 0) = (1ull << 49) - 1;
  At<uint32_t>(r, 0x88) = officer;
  At<uint32_t>(r, 0x94) = level - 1;
  At<uint32_t>(r, 0xA0) = 2;
}

// FUN_004feb70: eax = the unit's stats, stdcall(actor, skill bits, unit).
static void Spawn(void* actor, void* skills, int unit, void* stats) {
  __asm {
    push unit
    push skills
    push actor
    mov eax, stats
    mov ecx, 0x4FEB70
    call ecx
  }
}

// FUN_00538f40 from its call on: edi = actor, FUN_004feee0(player, 1, 0). The byte after the call is a ret here.
static void LevelUp(void* actor, int player) {
  __asm {
    push edi
    push ebx
    mov edi, actor
    push offset back
    push 0
    push 1
    push player
    mov ecx, 0x538F8B
    jmp ecx
  back:
    pop ebx
    pop edi
  }
}

static float Getter(void* actor) { return reinterpret_cast<float(__fastcall*)(void*, void*)>(0x4E1B50)(actor, nullptr); }

// FUN_004daa80: eax = victim, ecx = move, stdcall(result, moves, attacker, id, flag).
static float Damage(void* attacker, void* victim, uint8_t power) {
  uint32_t result[4] = {};
  void* res = result;
  void* moves = g_moves;
  g_moves[0x0F] = power;
  __asm {
    push 0
    push 0x100
    push attacker
    push moves
    push res
    mov eax, victim
    xor ecx, ecx
    mov edx, 0x4DAA80
    call edx
  }
  return *reinterpret_cast<float*>(&result[1]);
}

static std::vector<uint8_t> Interim() {
  std::vector<uint8_t> out(0x8000, 0xCD);
  reinterpret_cast<void(__stdcall*)(void*)>(0x4F5DA0)(out.data());
  return out;
}

struct Run {
  float attack, level_up, getter, damage;
  std::vector<uint8_t> interim, actor;
};

// Battle start, one hit and the interim save, then a level-up, of player `p`; no byte of the records may change.
static Run Battle(int p) {
  std::vector<uint8_t> record(std::begin(g_record[p]), std::end(g_record[p]));
  std::vector<uint8_t> players(std::begin(g_players), std::end(g_players));
  uint8_t* a = Player(p);
  InitActor(a, true);
  Spawn(a, g_skills, 0x1D1 + p, g_results);
  Run r = {};
  r.attack = At<float>(a, 0x130);
  r.getter = Getter(a);
  r.damage = Damage(a, Enemy(), 40);
  r.interim = Interim();
  r.actor.assign(a, a + 0x2D8);
  LevelUp(a, p);
  r.level_up = At<float>(a, 0x130);
  CHECK(std::memcmp(record.data(), g_record[p], record.size()) == 0);
  CHECK(std::memcmp(players.data(), g_players, players.size()) == 0);
  return r;
}

static int RunChild(const wchar_t* mode) {
  wchar_t self[MAX_PATH];
  GetModuleFileNameW(nullptr, self, MAX_PATH);
  for (int attempt = 0; attempt < 20; ++attempt) {
    std::wstring cmd = std::wstring(GetCommandLineW()) + L" child:" + mode;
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

static std::vector<uint8_t> Load(const wchar_t* path) {
  std::ifstream f(path, std::ios::binary);
  return {std::istreambuf_iterator<char>(f), {}};
}


static bool There(int officer) { return officer < kStock || Slot42GuestActive(officer); }
static WeaponLook Look(int officer, int rank) {
  WeaponLook look;
  CHECK(LookUpWeapon(officer, rank, &look));
  return look;
}
static void JumpTo(uint32_t at, void* to) {
  At<uint8_t>(at) = 0xE9;
  At<uint32_t>(at + 1) = Address(to) - at - 5;
}
static WeaponRecord Unmarked(WeaponRecord w) { return w.attributes &= 0xFFFF, w; }

// --- card and lists ---------------------------------------------------------------------------------------------------
struct Quad { uint32_t link; uint8_t flags, mode, pad[2]; uint32_t texture; float uv[4]; uint8_t color[4]; float rect[4]; uint32_t rest; };
static_assert(sizeof(Quad) == 0x34);
constexpr uint32_t kCardBytes = 0xDEC, kBlock = 0x20000;
struct Text { uint32_t offset; std::string text; };
static std::vector<Text> g_texts;
static uint8_t *g_card, *g_quads_from;
static const wchar_t* g_quads = nullptr;

static int __cdecl Sprintf(char* to, const char* fmt, ...) {
  va_list a;
  va_start(a, fmt);
  const int n = std::vsprintf(to, fmt, a);
  va_end(a);
  g_texts.push_back({0, to});  // numbers are drawn as pictures of digits: only sprintf sees them as text
  return n;
}
// As the real one: every letter gets its texture, place and colour again, also those behind the end.
static void __stdcall OnText(const char* text, uint8_t* quads, uint32_t count) {
  g_texts.push_back({static_cast<uint32_t>(quads - g_quads_from), text});
  for (uint32_t i = 0; i < count; ++i) {
    Quad q = At<Quad>(quads, i * 0x34);
    q.texture = 0;
    for (float& f : q.uv) f = 0;
    for (float& f : q.rect) f = 0;
    q.rest = 0;
    std::memset(q.color, 0xFF, 4);
    At<Quad>(quads, i * 0x34) = q;
  }
}
static __declspec(naked) void TextStub() {  // eax = text; stdcall(quads, count, 1)
  __asm {
    push ecx
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    push eax
    call OnText
    pop ecx
    mov eax, 1
    ret 12
  }
}

static uint32_t g_sheets = 46;  // textures in the interface bank
static uint32_t g_object[2][0x100];
static void Pictures() {
  static uint32_t textures[2][64], bank[2][8];
  for (int i = 0; i < 2; ++i) {
    for (int t = 0; t < 64; ++t) textures[i][t] = 0x1000 * (i + 1) + t;
    bank[i][2] = g_sheets;
    bank[i][4] = Address(textures[i]);
    g_object[i][0] = Address(bank[i]);
  }
  At<uint32_t*>(0x75C53C) = g_object[0];
  At<uint32_t*>(0x75C588) = g_object[1];
}
static void Clear(uint8_t* p, uint32_t n, uint32_t base) {  // `base`: where a row of quads begins
  std::memset(p, 0, n);
  for (uint32_t o = base % 0x34; o + 0x34 <= n; o += 0x34) At<Quad>(p, o).flags = 0x80, std::memset(At<Quad>(p, o).color, 0xFF, 4);
}
static void NewCard() {
  if (!g_card) g_card = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x2000, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  Clear(g_card, 0x2000, 0x4C8);
}
static void DrawCard(const WeaponRecord& w) {  // FUN_00570580: ecx = the menu pack, esi = quads, stdcall(pictures, weapon, sprite, position, equipped)
  Pictures();
  g_texts.clear();
  g_quads_from = g_card;
  static const float position[2] = {40, 40};
  const void *pictures = g_object[1], *weapon = &w, *pack = reinterpret_cast<const void*>(g_object[0][0]), *at = position, *card = g_card, *sprite = reinterpret_cast<const void*>(0x713850 + w.row % 3 * 16);
  uint32_t before, after, kept_b, kept_d;
  __asm {
    push ebx
    push esi
    push edi
    mov before, esp
    mov ebx, 0x11111111
    mov edi, 0x33333333
    push 1
    push at
    push sprite
    push weapon
    push pictures
    mov esi, card
    mov ecx, pack
    mov eax, 0x570580
    call eax
    mov after, esp
    mov kept_b, ebx
    mov kept_d, edi
    pop edi
    pop esi
    pop ebx
  }
  CHECK(before == after && kept_b == 0x11111111 && kept_d == 0x33333333);
}
static bool Same(const std::vector<uint8_t>& a, const std::vector<uint8_t>& b) {
  static int s_told = 0;
  for (size_t i = 0; i < a.size(); ++i)
    if (a[i] != b[i] && s_told++ < 12) std::printf("  differs at +%zX (quad +%zX): %02X, was %02X\n", i, i % 0x34, a[i], b[i]);
  return a == b;
}
static std::vector<uint8_t> CardBytes() { return {g_card, g_card + 0x2000}; }
static int Count(uint32_t offset, const std::string& text) {
  return static_cast<int>(std::count_if(g_texts.begin(), g_texts.end(), [&](const Text& t) { return t.offset == offset && t.text == text; }));
}
static void Dump(const char* name) {
  if (!g_quads) return;
  FILE* f = nullptr;
  if (_wfopen_s(&f, g_quads, L"a") || !f) return;
  std::fprintf(f, "card %s\n", name);
  for (uint32_t o = 0; o + 0x34 <= 0x1000; o += 4) {
    const auto& q = At<Quad>(g_card, o);
    if (q.flags & 0x80 || !(q.texture >> 12 >= 1 && q.texture >> 12 <= 2 && (q.texture & 0xFFF) < 64)) continue;
    std::fprintf(f, "quad %x %d %x %g %g %g %g %d %d %d %d %g %g %g %g\n", o, q.mode, q.texture, q.uv[0], q.uv[1], q.uv[2], q.uv[3],
                 q.color[0], q.color[1], q.color[2], q.color[3], q.rect[0], q.rect[1], q.rect[2], q.rect[3]);
  }
  for (const Text& t : g_texts) std::fprintf(f, "text %x %s\n", t.offset, t.text.c_str());
  std::fclose(f);
}

static void CardTest() {
  // Both strengths, and the seven attributes with attack 150 that the test setting gave before there were two.
  constexpr MythicStrength kAllStrengths[] = {kChaosWeapon, kMasterWeapon, {150, 7}};
  struct Case { int officer; MythicStrength strength; WeaponRecord mythic; std::vector<uint8_t> plain; };
  std::vector<Case> cases;
  NewCard();
  for (int o = 0; o < kAll; ++o) {
    if (!There(o)) continue;
    for (const MythicStrength& s : kAllStrengths) {
      Case c = {o, s, MakeMythicWeapon(o, 77 * o, s), {}};
      CHECK(IsMythic(c.mythic) && !IsMythic(Unmarked(c.mythic)) && MythicAttack(c.mythic) == s.attack && !MythicAttack(Unmarked(c.mythic)));
      NewCard();
      DrawCard(Unmarked(c.mythic));
      CHECK(Count(0, "100") == 1 && Count(0x4C8, Look(o, 0).name) == 1);
      c.plain = CardBytes();
      cases.push_back(c);
    }
  }
  for (const Case& c : cases) {
    const std::string name = MythicWeaponName(c.officer), stock = Look(c.officer, 0).name;
    CHECK(!name.empty() && name.size() <= 24 && name == Look(c.officer, 3).name);
    for (g_sheets = 50; g_sheets >= 45; g_sheets -= g_sheets == 50 ? 4 : 1) {
      DrawCard(c.mythic);
      // The picture: golden, from the own sheets, in the place of the stock one. Each set has a picture of its own.
      const auto& picture = At<Quad>(g_card, 0xB7C);
      const auto& plain_picture = *reinterpret_cast<const Quad*>(c.plain.data() + 0xB7C);
      CHECK(!std::memcmp(picture.rect, plain_picture.rect, 16) && !(picture.flags & 0x80));
      if (g_sheets == 50) {
        int place = c.officer;
        constexpr int kSets[][2] = {{16, 52}, {44, 53}, {33, 54}, {0, 55}, {32, 56}, {1, 57}, {6, 58}, {28, 59},
                                       {31, 61}, {18, 60},
                                       {41, 63}, {35, 62}, {7, 64}, {23, 65}, {27, 66}, {38, 67}, {26, 68}};
        for (const auto& s : kSets) if (c.officer == s[0] && ActiveMoveset(s[0])) place = s[1];
        const float h = place < 48 ? 336 / 2048.0f : 336 / 1024.0f;
        const int sheet = place < 48 ? place / 24 : place < 60 ? 2 : 3, on = place < 48 ? place % 24 : place % 12;
        CHECK(picture.texture == 0x2000u + 46 + sheet && picture.uv[0] == place % 4 / 4.0f && picture.uv[2] == picture.uv[0] + 0.25f);
        CHECK(std::fabs(picture.uv[1] - on / 4 * h) < 1e-5f && std::fabs(picture.uv[3] - picture.uv[1] - h) < 1e-5f && picture.uv[3] <= 1);
      } else {
        CHECK(picture.texture == plain_picture.texture && !std::memcmp(picture.uv, plain_picture.uv, 16));
      }
      CHECK(Count(0, std::to_string(c.strength.attack)) == 1 && Count(0x4C8, name) == 1 && (Count(0x4C8, stock) == 1) == (name == stock));
      const auto& marker = At<Quad>(g_card, 0xB48);
      const auto& plain_marker = *reinterpret_cast<const Quad*>(c.plain.data() + 0xB48);
      CHECK(!(marker.flags & 0x80) && !std::memcmp(marker.rect, plain_marker.rect, 16));
      if (g_sheets >= 46) CHECK(marker.texture == 0x2000 + 45 && marker.color[2] == 255);
      else CHECK(marker.texture == plain_marker.texture && !std::memcmp(marker.uv, plain_marker.uv, 16) && marker.color[2] < 128);
      CHECK(At<Quad>(g_card, 0x4C8).color[2] < 128);
      // Seven or eight attributes: inside the card, none over another or over what else is there. They need the last three
      // of the name's 32 letters; the longest name has less than 29.
      std::vector<Quad> rows;
      for (uint32_t at : {0xCE8u, 0xD1Cu, 0xD50u, 0xD84u, 0xDB8u, 0x4C8 + 29 * 0x34u, 0x4C8 + 30 * 0x34u, 0x4C8 + 31 * 0x34u}) rows.push_back(At<Quad>(g_card, at));
      if (c.strength.attributes == 7) {  // the third letter is not used then
        CHECK(!std::memcmp(&rows[7], c.plain.data() + 0x4C8 + 31 * 0x34, 4));
        rows.pop_back();
      }
      for (size_t r = 0; r < rows.size(); ++r) {
        CHECK(!(rows[r].flags & 0x80) && rows[r].mode == rows[0].mode && rows[r].texture == rows[0].texture && !std::memcmp(rows[r].color, rows[0].color, 4));
        CHECK(rows[r].rect[2] - rows[r].rect[0] == 128 && rows[r].rect[3] - rows[r].rect[1] == 32);
        for (size_t o = 0; o < r; ++o) {
          CHECK(rows[o].rect[0] >= rows[r].rect[2] || rows[o].rect[2] <= rows[r].rect[0] || rows[o].rect[1] >= rows[r].rect[3] || rows[o].rect[3] <= rows[r].rect[1]);
          CHECK(std::memcmp(rows[o].uv, rows[r].uv, 16));
        }
        const auto& title = At<Quad>(g_card, 0xCB4);  // "Effects"
        CHECK(rows[r].rect[1] >= title.rect[3] || rows[r].rect[0] >= title.rect[2]);
        CHECK(rows[r].rect[0] >= 40 && rows[r].rect[2] <= 540 && rows[r].rect[3] <= 296);
        CHECK(rows[r].rect[0] >= picture.rect[2] - 24 || rows[r].rect[1] >= picture.rect[3] - 8);   // the edge of the picture is clear there
      }
      if (g_sheets == 50 && (c.officer == 10 || c.officer == 16 || c.officer == 42)) Dump((name + " " + std::to_string(c.strength.attack) + " " + std::to_string(c.strength.attributes)).c_str());
      // The normal weapon on the same card: every byte as it was, and the name table too.
      DrawCard(Unmarked(c.mythic));
      CHECK(Count(0x4C8, stock) == 1 && Same(CardBytes(), c.plain));
    }
    g_sheets = 46;
  }
  // Other weapons with or without a marker that is not ours.
  const WeaponRecord strength = {31, 36, 1, 0x3F}, foreign = {31, 90, 1, 0x5A4D007F}, none = {174, 0, 3, 0x5A4D0000};
  CHECK(!IsMythic(strength) && !IsMythic(foreign) && !IsMythic(none));
  NewCard();
  DrawCard(strength);
  CHECK(Count(0, "100") == 1);
  Dump("Strength, stock");
}

// The three lists of weapons. x, y and the last argument as the screens give them.
static void DrawList(uint32_t fn, uint8_t* screen, int mode, int place) {
  Pictures();
  g_texts.clear();
  g_quads_from = screen;
  uint32_t before, after;
  __asm mov before, esp
  reinterpret_cast<void(__fastcall*)(void*, void*, int, int, int, float, float, uint32_t)>(fn)(screen, nullptr, mode, 1, place, 100.0f, 200.0f, 0);
  __asm mov after, esp
  CHECK(before == after);
}
static void ListTest() {
  auto* screen = static_cast<uint8_t*>(VirtualAlloc(nullptr, kBlock, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  auto* inner = static_cast<uint8_t*>(VirtualAlloc(nullptr, kBlock, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
  const int officer = g_full ? 42 : 10;
  auto* record = const_cast<uint8_t*>(g_full ? Slot42Records() : reinterpret_cast<uint8_t*>(kSave + 0xB58)) + officer * 0xA8;
  struct List { uint32_t fn; int mode; uint8_t* weapons; uint32_t letters, marker; };
  const List lists[] = {{0x569100, 0, inner + 0x8484, 0x20B8 + 0x6E8, 0x20B8 + 0x6E8 + 0x680},
                        {0x5E9320, 2, record + 8, 0x204C + 0x9C0, 0x8B94 + 0x34},
                        {0x5F4160, 0, reinterpret_cast<uint8_t*>(kFlow + 0xA8 + 8), 0x2050 + 0x6E8, 0x2050 + 0x6E8 + 0x680}};
  const std::vector<uint8_t> keep(record, record + 0xA8);
  const WeaponRecord mythic = MakeMythicWeapon(officer, 5), none = {174, 0, 3, 0};
  for (const List& l : lists) {
    std::memset(inner, 0, kBlock);
    Clear(screen, kBlock, l.letters);
    std::memset(At<Quad>(screen, l.marker).color, 0xFF, 4);
    At<uint8_t*>(screen, 0x1CEC) = inner;
    At<uint32_t>(inner, 0x50) = 1;  // the second player
    At<uint32_t>(screen, 0x8B8C) = officer;
    auto* weapons = reinterpret_cast<WeaponRecord*>(l.weapons);
    for (int i = 0; i < 8; ++i) weapons[i] = i == 2 ? mythic : i == 3 ? Unmarked(mythic) : i == 4 ? none : WeaponRecord{Look(officer, 1).row + 0u, 5, 1, 3};
    const std::vector<WeaponRecord> before(weapons, weapons + 8);
    const auto bytes = [&] { return std::vector<uint8_t>(screen, screen + kBlock); };
    DrawList(l.fn, screen, l.mode, 3);
    CHECK(Count(l.letters, Look(officer, 0).name) == 1);
    const auto plain = bytes();
    for (g_sheets = 46; g_sheets >= 45; --g_sheets) {
      DrawList(l.fn, screen, l.mode, 2);
      CHECK(Count(l.letters, MythicWeaponName(officer)) == 1 && g_texts.size() == 1);
      CHECK(At<Quad>(screen, l.letters).color[2] < 128 && At<Quad>(screen, l.letters + 31 * 0x34).color[2] < 128);
      const auto& marker = At<Quad>(screen, l.marker);
      CHECK(!(marker.flags & 0x80) && (g_sheets == 46 ? marker.texture == 0x2000 + 45 : marker.color[2] < 128));
      DrawList(l.fn, screen, l.mode, 3);
      CHECK(Same(bytes(), plain));
      DrawList(l.fn, screen, l.mode, 2);
      DrawList(l.fn, screen, l.mode, 4);  // an empty place
      DrawList(l.fn, screen, l.mode, 1);
      CHECK(Count(l.letters, Look(officer, 1).name) == 1 && At<Quad>(screen, l.marker).texture != 0x2000 + 45 && At<Quad>(screen, l.marker).color[2] == 255);
      DrawList(l.fn, screen, l.mode, 3);
      CHECK(Same(bytes(), plain));
    }
    g_sheets = 46;
    CHECK(!std::memcmp(before.data(), weapons, 8 * sizeof(WeaponRecord)));
  }
  std::copy(keep.begin(), keep.end(), record);
}

// The weapon of the officer on the page of the battle preparation: the piece of FUN_005edf20 from 0x5EE3B5 to the end of the
// call. esi = record, ebx = page, [esp + 0x10] = position (4 less here, before the call).
static __declspec(naked) void __stdcall PreparedLine(uint8_t* /*record*/, uint8_t* /*page*/) {
  __asm {
    push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    mov esi, [ebp + 8]
    mov ebx, [ebp + 12]
    sub esp, 0x80
    mov dword ptr [esp + 0x0C], 0x42C80000
    mov dword ptr [esp + 0x10], 0x43480000
    movss xmm0, dword ptr [esp + 0x10]
    mov eax, 0x5EE3B5
    call eax   // the `ret` that is put at 0x5EE3F4 comes back
    add esp, 0x80
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret 8
  }
}
static void PreparedTest() {
  static uint8_t page[0x4000];
  constexpr uint32_t kLine = 0x1B80, kLetters = kLine + 0x34;
  const int officer = g_full ? 42 : 10;
  auto* record = const_cast<uint8_t*>(g_full ? Slot42Records() : reinterpret_cast<uint8_t*>(kSave + 0xB58)) + officer * 0xA8;
  const std::vector<uint8_t> keep(record, record + 0xA8);
  const uint8_t after = At<uint8_t>(0x5EE3F4);
  At<uint8_t>(0x5EE3F4) = 0xC3;
  auto* weapons = reinterpret_cast<WeaponRecord*>(record + 8);
  const WeaponRecord mythic = MakeMythicWeapon(officer, 5);
  for (int i = 0; i < 8; ++i) weapons[i] = i == 2 ? mythic : i == 3 ? Unmarked(mythic) : WeaponRecord{Look(officer, 1).row + 0u, 5, 1, 3};
  Pictures();
  Clear(page, sizeof page, kLetters);
  const auto draw = [&](uint32_t equipped) {
    At<uint32_t>(record, 0xA0) = equipped;
    g_texts.clear();
    g_quads_from = page;
    PreparedLine(record, page);
    return std::vector<uint8_t>(page, page + sizeof page);
  };
  const auto plain = draw(3);
  CHECK(Count(kLetters, Look(officer, 0).name) == 1 && g_texts.size() == 1 && At<Quad>(page, kLetters).color[2] == 255);
  draw(2);
  CHECK(Count(kLetters, MythicWeaponName(officer)) == 1 && g_texts.size() == 1);
  CHECK(At<Quad>(page, kLetters).color[2] < 128 && At<Quad>(page, kLetters + 31 * 0x34).color[2] < 128 && !(At<Quad>(page, kLetters).flags & 0x80));
  CHECK(draw(3) == plain);
  draw(1);
  CHECK(Count(kLetters, Look(officer, 1).name) == 1 && At<Quad>(page, kLetters).color[2] == 255);
  std::swap(weapons[0], weapons[2]);
  draw(9);  // out of the eight: the first, as the game takes it
  CHECK(Count(kLetters, MythicWeaponName(officer)) == 1);
  At<uint8_t>(0x5EE3F4) = after;
  std::copy(keep.begin(), keep.end(), record);
}

// 117-119 have a chain, 180-182 are Sima Yi's (0x502311, the only test of a number between 0xB2 and 0xBF), from 0xC0 on other tables
static bool Forbidden(int n) { return n < 0x36 || (n >= 117 && n <= 119) || (n >= 0xB4 && n <= 0xB6) || n >= 0xC0; }
static bool IsPair(int o) { return g_full && GetFileAttributesW(MovesetFile(o, L"weapon_d2.g1m").c_str()) != INVALID_FILE_ATTRIBUTES; }  // another model in each hand
static bool HasLook(int o) {  // a weapon_d in his set, or without a set that brings a weapon in his own folder
  if (!g_full) return false;
  std::wstring path = MovesetFile(o, L"weapon_d.g1m");
  if (path.empty() && o < kStock) path = g_dir + L"mods\\mythic\\" + OfficerKey(o) + L"\\weapon_d.g1m";
  else if (path.empty()) path = g_dir + L"mods\\guests\\" + kGuestTable[o - kStock].folder + L"\\weapon_d.g1m";
  return !path.empty() && GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES;
}

// --- models -----------------------------------------------------------------------------------------------------------
static void BattleModels(uint8_t* bank, int players) { reinterpret_cast<void(__stdcall*)(void*, int)>(0x4EEAB0)(bank, players); }
static void MenuModels(uint8_t* bank, int officer) {
  __asm {
    push bank
    mov eax, officer
    mov ecx, 0x4EED40
    call ecx
  }
}
static void ModelTest() {
  static uint8_t bank[0x200], table[256 * 16], stock[256 * 16], boxes[0xC3 * 32];
  At<uint8_t*>(bank, 0x9C) = g_full ? boxes : nullptr;  // without the boxes no look gets a number
  for (size_t i = 0; i < sizeof table; ++i) table[i] = static_cast<uint8_t>(i * 7);
  for (int o = 0; o < kAll; ++o)
    for (int rank = 0; rank < 2; ++rank) table[Look(o, rank).row * 16] = IsPair(o) ? 0x21 : o % 3 ? 0xFF : 0x20, table[Look(o, rank).row * 16 + 1] = 0x20;
  std::memcpy(stock, table, sizeof table);
  At<uint8_t*>(bank, 0x98) = nullptr;
  BattleModels(bank, 2);  // the table is not loaded yet
  At<uint8_t*>(bank, 0x98) = table;
  int own = 0;
  auto* records = const_cast<uint8_t*>(g_full ? Slot42Records() : reinterpret_cast<uint8_t*>(kSave + 0xB58));
  const std::vector<uint8_t> keep(records, records + kAll * 0xA8);
  for (int o = 0; o < (g_full ? kAll : kStock); ++o) {
    if (!There(o)) continue;
    const WeaponLook look = Look(o, 3);
    CHECK(look.row == Look(o, 0).row);
    std::vector<uint8_t> want(stock, stock + sizeof stock);
    int number = -1;
    const auto shown = [&] {  // the first time: the number that he got, the same one in both hands but for a pair
      if (number >= 0) return true;
      const uint8_t* hands = &table[look.row * 16];
      number = hands[1];
      for (int h = 0; h < 2; ++h)
        if (uint8_t& hand = want[look.row * 16 + h]; hand != 0xFF) hand = static_cast<uint8_t>(number);
      if (IsPair(o)) {
        want[look.row * 16] = hands[0];
        CHECK(hands[0] != hands[1] && hands[0] != 0x21 && !Forbidden(hands[0]));
      }
      const bool his = number != 0x20;
      own += his;
      return his == HasLook(o) && (!his || !Forbidden(number)) && !std::memcmp(hands, &want[look.row * 16], 2);
    };
    const auto is = [&](const auto& w) { return !std::memcmp(table, &w[0], sizeof table); };
    // In battle: the second player carries it, then puts it away.
    Officer(0, 3, 1, 9, 0);
    Officer(1, o, 1, look.row, 0);
    At<WeaponRecord>(g_record[1], 8 + 16 * 2) = MakeMythicWeapon(o, o);
    BattleModels(bank, 1);
    CHECK(is(stock));
    BattleModels(bank, 2);
    CHECK(shown() && is(want));
    BattleModels(bank, 2);
    CHECK(is(want));
    At<uint32_t>(g_record[1], 0xA0) = 1;
    BattleModels(bank, 2);
    CHECK(is(stock));
    // Both players with the same officer, one with it.
    Officer(0, o, 1, look.row, 0);
    At<uint32_t>(g_record[1], 0xA0) = 2;
    BattleModels(bank, 2);
    CHECK(is(want));
    // In the menus: this officer, then another.
    auto* record = records + o * 0xA8;
    At<WeaponRecord>(record, 8) = MakeMythicWeapon(o, 9);
    At<uint32_t>(record, 0xA0) = 0;
    CHECK(OwnedMythicAttack(o));
    MenuModels(bank, o);
    CHECK(is(want));
    At<WeaponRecord>(record, 8) = Unmarked(MakeMythicWeapon(o, 9));
    CHECK(!OwnedMythicAttack(o));
    MenuModels(bank, o == 5 ? 6 : 5);
    CHECK(is(stock));
    // The game loads the table again while it is shown: the fresh row stays.
    At<WeaponRecord>(record, 8) = MakeMythicWeapon(o, 9);
    MenuModels(bank, o);
    std::memcpy(table, stock, sizeof table);
    MenuModels(bank, o == 5 ? 6 : 5);
    CHECK(is(stock));
    std::copy(keep.begin(), keep.end(), records);
  }
  std::printf("  %d officers have a model for it\n", own);
  CHECK(g_full ? own >= 4 : own == 0);
}

// --- looks of the officers of the game: mods\\mythic ----------------------------------------------------------------------
static uint8_t g_look_rows[255 * 16], g_look_boxes[0xC3 * 32], g_look_bank[0x200];
static int g_held[2][3 * 0xC3];
static std::vector<uint32_t> g_joints;
static uint32_t* __stdcall JointStub(uint32_t joint) {  // in place of FUN_00501020
  static uint32_t matrix[16];
  return g_joints.push_back(joint), matrix;
}
static const wchar_t* const kLookKeys[] = {L"zhaoyun", L"lubu", L"xiaoqiao", L"liubei", L"simayi", L"sunshangxiang", L"diaochan", L"zhenji", L"dianwei", L"xuzhu", L"guanyu"};
static void FakeFile(const std::wstring& path, const char* magic, bool whole = true) {
  uint32_t head[8] = {0, 0, whole ? 32u : 33u};
  std::memcpy(head, magic, 8);
  std::ofstream(path, std::ios::binary).write(reinterpret_cast<const char*>(head), sizeof head);
}
static void MakeLooks() {
  CreateDirectoryW((g_work + L"mods").c_str(), nullptr);
  CreateDirectoryW((g_work + L"mods\\mythic").c_str(), nullptr);
  for (const wchar_t* key : kLookKeys) {
    const std::wstring dir = g_work + L"mods\\mythic\\" + key;
    CreateDirectoryW(dir.c_str(), nullptr);
    for (const wchar_t* name : {L"\\weapon_d", L"\\weapon_d2"}) {
      if (name[9] && std::wcscmp(key, L"liubei") && std::wcscmp(key, L"simayi")) continue;
      FakeFile(dir + name + L".g1m", "_M1G2300");
      FakeFile(dir + name + L".g1t", "GT1G0500", std::wcscmp(key, L"guanyu") != 0);  // Guan Yu's is cut short
    }
  }
}
static void EmptyBank() {
  std::fill(&g_held[0][0], &g_held[0][0] + 6 * 0xC3, 0);
  for (auto& list : g_held)
    for (int i = 0; i < 0xC3; ++i) list[3 * i + 1] = -1;
}
static void Hold(int slot, int number) { g_held[0][3 * slot + 1] = g_held[1][3 * slot + 1] = number; }
static std::vector<uint32_t> Joints(int model) {
  static uint8_t instance[0x600];
  std::memset(instance, 0, sizeof instance);
  At<uint16_t>(instance, 0x564) = 2, instance[0x566] = static_cast<uint8_t>(model), instance[0x56C] = 3;
  g_joints.clear();
  reinterpret_cast<void(__stdcall*)(void*)>(0x502110)(instance);
  CHECK(instance[0x566] == model);
  return g_joints;
}
// The three places that ask whether a chain hangs on a weapon: the slot of the chain with its kind, and two flags.
static uint32_t Chain(int model) {
  static uint8_t object[0xA0], slot[0x504];
  std::memset(object, 0, sizeof object), std::memset(slot, 0, sizeof slot);
  slot[0x500] = 1, slot[0x501] = 9, At<void*>(object, 0x94) = slot;
  const uint32_t target = 0x4FDFAA + At<uint32_t>(0x4FDFA6);
  __asm {
    push esi
    mov esi, offset object
    mov eax, model
    call target
    pop esi
  }
  return slot[0x500] | slot[0x501] << 8;
}
static bool HasChain(uint32_t n) { return n - 3 < 3 || n - 0x30 < 3 || n - 0x75 < 3; }
static uint32_t Flags(int model) {
  static uint8_t object[0x10];
  object[0xA] = static_cast<uint8_t>(model);
  const uint32_t first = 0x507702 + At<uint32_t>(0x5076FE), second = 0x507C3A + At<uint32_t>(0x507C36);
  uint32_t a = 0, b = 0, below = 0, place = 0;
  __asm {
    push ebx
    push esi
    mov esi, offset object
    mov ebx, 0x100
    mov eax, model
    call first
    mov a, eax
    mov place, ebx
    call second
    mov b, eax
    setl al
    movzx eax, al
    mov below, eax
    pop esi
    pop ebx
  }
  CHECK(place == 0 && below == (b < 3 ? 1u : 0u));
  return (HasChain(a) ? 1u : 0u) + (HasChain(b) ? 2u : 0u);
}
static void LookTest(const std::wstring& tables) {
  const auto rows = Load((tables + L"WeaponData.bin").c_str()), boxes = Load((tables + L"WeaponModelData.bin").c_str());
  CHECK(rows.size() == 174 * 16 && boxes.size() == 0xC3 * 32 - 64);
  std::memcpy(g_look_rows, rows.data(), std::min(rows.size(), sizeof g_look_rows));
  std::memcpy(g_look_boxes, boxes.data(), std::min(boxes.size(), sizeof g_look_boxes));
  const std::vector<uint8_t> stock(g_look_rows, g_look_rows + sizeof g_look_rows);
  At<void*>(g_look_bank, 0x98) = g_look_rows, At<void*>(g_look_bank, 0x9C) = g_look_boxes;
  At<int>(g_look_bank, 0x4C) = At<int>(g_look_bank, 0x60) = 0xC3;
  At<void*>(g_look_bank, 0x54) = g_held[0], At<void*>(g_look_bank, 0x68) = g_held[1];
  JumpTo(0x501020, reinterpret_cast<void*>(&JointStub));
  EmptyBank();
  Officer(1, 3, 1, 9, 0);
  int numbers = 0;
  for (int o = 0; o < kStock; ++o) {
    Officer(0, o, 1, o * 3, 0);
    At<WeaponRecord>(g_record[0], 8 + 16 * 2) = MakeMythicWeapon(o, 7);
    BattleModels(g_look_bank, 2);
    const uint8_t *now = g_look_rows + o * 48, *was = &stock[o * 48];
    const bool ours = o == 10 || o == 16 || o == 39 || o == 14 || o == 2 || o == 7 || o == 17 || o == 1 || o == 15 || o == 38;
    CHECK((now[0] != was[0] || now[1] != was[1]) == ours);
    CHECK(!std::memcmp(now + 2, was + 2, 46));  // grip, power, and the other ranks
    for (int h = 0; h < 2 && ours; ++h) {
      CHECK((now[h] == was[h]) == (was[h] == 0xFF || was[h] == 162));
      if (now[h] == was[h]) continue;
      ++numbers;
      CHECK(!Forbidden(now[h]) && (o != 39 || now[h] == 121));
      for (int r = 0; r < 174; ++r) CHECK(stock[r * 16] != now[h] && stock[r * 16 + 1] != now[h]);
      const int best = was[16 + h];
      CHECK(!std::memcmp(g_look_boxes + now[h] * 32, &boxes[best * 32], 32));
      for (const uint32_t f : {0x4EF760u, 0x4EF7D0u}) {  // model number -> the player's file
        const uint32_t model = now[h];
        uint32_t entry = 0;
        __asm {
          mov eax, model
          call f
          mov entry, eax
        }
        const auto& e = *reinterpret_cast<const LinkEntry*>(0u + Address(ArchiveEntries()) + entry * 20);
        CHECK((entry & 0x80000000) && e.offset >= 0x10000 && e.size >= 100);
      }
      CHECK(Joints(now[h]) == Joints(best));
      CHECK(Chain(now[h]) == Chain(best) && Flags(now[h]) == Flags(best) && Flags(best) == (o == 1 || o == 15 || o == 38 ? 3u : 0u));
    }
    if (ours) CHECK((now[0] == now[1]) == (was[0] == was[1]));
    BattleModels(g_look_bank, 2);  // the same number again
    CHECK((std::memcmp(now, was, 2) != 0) == ours);
    At<uint32_t>(g_record[0], 0xA0) = 0;
    BattleModels(g_look_bank, 2);
    CHECK(!std::memcmp(g_look_rows, stock.data(), stock.size()));
  }
  CHECK(Joints(7).size() == 6 && Joints(40).size() == 11 && Joints(30).empty());
  // Two players with different ones at once.
  for (int p = 0; p < 2; ++p) Officer(p, p ? 14 : 16, 1, 30, 0), At<WeaponRecord>(g_record[p], 8 + 16 * 2) = MakeMythicWeapon(p ? 14 : 16, 7);
  BattleModels(g_look_bank, 2);
  const uint8_t three[] = {g_look_rows[16 * 48], g_look_rows[14 * 48], g_look_rows[14 * 48 + 1]};
  CHECK(three[0] != three[1] && three[0] != three[2] && three[1] != three[2] && three[0] == g_look_rows[16 * 48 + 1]);
  for (int p = 0; p < 2; ++p) At<uint32_t>(g_record[p], 0xA0) = 0;
  BattleModels(g_look_bank, 2);
  CHECK(!std::memcmp(g_look_rows, stock.data(), stock.size()));
  std::printf("  %d models of %d officers in mods\\mythic\n", numbers, 10);
}
// More looks than numbers: as when a player looks at all the mythic weapons in the camp. The bank never holds a number twice.
static std::vector<int> g_many;
static void ManyLooks() {
  EmptyBank();
  At<void*>(g_look_bank, 0x9C) = g_look_boxes;
  At<int>(g_look_bank, 0x4C) = At<int>(g_look_bank, 0x60) = 0xC3;
  At<void*>(g_look_bank, 0x54) = g_held[0], At<void*>(g_look_bank, 0x68) = g_held[1];
  int held = 0;
  for (const int look : g_many) {
    const int n = ShowWeaponLook(look, 30, -1, g_look_bank);
    if (n < 0) break;
    for (int i = 0; i < held; ++i) CHECK(g_held[0][3 * i + 1] != n);
    CHECK(!Forbidden(n) && ShowWeaponLook(look, 30, -1, g_look_bank) == n);
    Hold(held++, n);
  }
  std::printf("  %d looks at once in one bank besides the added officers and the sets\n", held);
  // Each set keeps numbers for its weapons, so there is less left with many of them on. The game shows two officers at once.
  CHECK(held >= 4 && ShowWeaponLook(g_many.back(), 30, -1, g_look_bank) == -1);
  EmptyBank();  // the bank lets go: every number again
  for (size_t i = 1; i < g_many.size(); ++i) {  // both hands of a pair, before the game has loaded either
    const uint8_t first[] = {static_cast<uint8_t>(ShowWeaponLook(g_many[i - 1], 30, -1, g_look_bank))};
    CHECK(ShowWeaponLook(g_many[i], 30, -1, g_look_bank, first) != first[0] && ShowWeaponLook(g_many[i - 1], 30, -1, g_look_bank) == first[0]);
  }
  for (int k = 0; k < 2; ++k)
    for (const int look : g_many) CHECK(ShowWeaponLook(look, 30, -1, g_look_bank) >= 0);
}

// --- battle -----------------------------------------------------------------------------------------------------------
struct Case { const char* name; int player, officer, level, rank; uint32_t bonus; bool all; uint32_t mythic; };
constexpr Case kCases[] = {
    {"Zhao Yun, mythic", 0, 10, 50, 0, 90, true, 150},      {"Zhao Yun, mythic, player 2", 1, 10, 50, 0, 90, true, 150},
    {"Zhao Yun, mythic, level 1", 0, 10, 1, 0, 90, false, 150}, {"Zhao Yun, without the marker", 0, 10, 50, 0, 90, true, 0},
    {"Zhao Yun, Strength 100", 0, 10, 50, 1, 36, true, 0}, {"Lu Bu, mythic", 0, 16, 50, 0, 90, true, 150},
    {"Lu Bu, Standard 60", 1, 16, 1, 0, 0, false, 0},    {"Orochi, mythic", 0, 42, 50, 0, 90, true, 150},
    {"Zhao Yun, of Master", 0, 10, 50, 0, 90, true, 120},      {"Orochi, of Master, player 2", 1, 42, 1, 0, 90, false, 120}};
static Run Fight(const Case& c, uint32_t mythic) {
  Officer(0, 16, 1, 48, 0);
  Officer(1, 16, 1, 48, 0);
  Officer(c.player, c.officer, c.level, Look(c.officer, c.rank).row, c.bonus, c.all);
  if (mythic) At<WeaponRecord>(g_record[c.player], 8 + 16 * 2) = MakeMythicWeapon(c.officer, 3, mythic == 120 ? kMasterWeapon : kChaosWeapon);
  auto& w = At<WeaponRecord>(g_record[c.player], 8 + 16 * 2);  // the same attributes for the comparison
  w.attributes = (w.attributes & 0xFFFF0000) | 0x3F, w.element = 1;
  return Battle(c.player);
}
static void BattleTest(const std::vector<Run>& stock) {
  for (size_t i = 0; i < std::size(kCases); ++i) {
    const Case& c = kCases[i];
    if (!There(c.officer)) continue;
    const Run& w = stock[i];
    const Run r = Fight(c, c.mythic);
    std::printf("  %-30s attack %5.0f -> %5.0f, one hit %7.2f -> %7.2f\n", c.name, w.attack, r.attack, w.damage, r.damage);
    CHECK(r.interim == w.interim);
    if (!c.mythic) {
      CHECK(r.actor == w.actor && r.level_up == w.level_up && r.getter == w.getter && r.damage == w.damage);
      continue;
    }
    uint32_t raw[7];  // the attack before the weapon
    const void* rec = g_record[c.player];
    void* stats = raw;
    __asm {
      push esi
      mov esi, stats
      push rec
      mov eax, 0x60DE10
      call eax
      pop esi
    }
    CHECK(r.attack == static_cast<float>(raw[2] * c.mythic / 100) && r.level_up == r.attack && r.getter == r.attack && r.attack > w.attack);
    const float ratio = (r.attack / w.attack) * (r.attack / w.attack);
    CHECK(std::fabs(r.damage / w.damage - ratio) < 0.001f || r.damage == 1000.0f);
    Run x = r;  // only the attack differs in the whole actor
    std::memcpy(&x.actor[0x130], &w.actor[0x130], 4);
    CHECK(x.actor == w.actor);
  }
  // The computer's Zhao Yun has the attack of the unit's own stats, whatever the player carries.
  float stats[0x20] = {};
  stats[5] = stats[6] = 500.0f, stats[7] = 730.0f, stats[8] = 600.0f;
  uint8_t* ai = Enemy() + 0x2D8;
  InitActor(ai, false);
  Spawn(ai, g_skills, 10, stats);
  CHECK(At<float>(ai, 0x130) == 730.0f);
  std::memset(ai, 0, 0x2D8);
}

// --- the reward for Master: stats of 1,000 -----------------------------------------------------------------------------
static std::vector<uint32_t> Stats(int officer, int level, bool all) {
  Officer(0, officer, level, Look(officer, 0).row, 0, all);
  std::vector<uint32_t> v(7);
  const void* rec = g_record[0];
  void* values = v.data();
  uint32_t b = 0, d = 0, back = 0, stack = 0;
  __asm {
    push ebx
    push esi
    push edi
    mov ebx, 0x11
    mov edi, 0x22
    mov esi, values
    mov stack, esp
    push rec
    mov eax, 0x60DE10
    call eax
    sub stack, esp
    mov back, eax
    mov b, ebx
    mov d, edi
    pop edi
    pop esi
    pop ebx
  }
  CHECK(b == 0x11 && d == 0x22 && stack == 0 && back == Address(values));
  return v;
}
static void StatsTest() {
  auto& test = dw6::config::Get().test_full_stats;
  std::vector<std::vector<uint32_t>> before;
  for (int o = 0; o < kAll; ++o) before.push_back(There(o) ? Stats(o, 5, false) : std::vector<uint32_t>(7));
  At<uint8_t>(0x60DE12) ^= 1;
  InstallFullStats();
  CHECK(At<uint8_t>(0x60DE10) == 0x83);
  At<uint8_t>(0x60DE12) ^= 1;
  InstallFullStats();
  CHECK(At<uint8_t>(0x60DE10) == 0xE9);
  SetFullStats(-1, true), SetFullStats(64, true);
  for (int o = 0; o < kAll; ++o) {
    if (!There(o)) continue;
    CHECK(Stats(o, 5, false) == before[o]);
    const std::vector<uint8_t> record(g_record[0], g_record[0] + 0xA8);
    std::vector<uint32_t> want = before[o];
    CHECK(want[2] < 1000);
    std::fill(want.begin(), want.begin() + 4, 1000u);
    SetFullStats(o, true);
    CHECK(Stats(o, 5, false) == want && !std::memcmp(record.data(), g_record[0], record.size()));
    CHECK(Stats(o == 3 ? 4 : 3, 5, false) == before[o == 3 ? 4 : 3]);
    SetFullStats(o, false);
    test = 1;
    CHECK(Stats(o, 5, false) == want);
    test = 0;
    CHECK(Stats(o, 5, false) == before[o]);
  }
  // In a battle, with a normal and with the mythic weapon.
  SetFullStats(10, true);
  Officer(1, 16, 1, 48, 0);
  Officer(0, 10, 1, 30, 40, false);
  CHECK(Battle(0).attack == 1000.0f);
  At<WeaponRecord>(g_record[0], 8 + 16 * 2) = MakeMythicWeapon(10, 3);
  CHECK(Battle(0).attack == 1500.0f);
  At<WeaponRecord>(g_record[0], 8 + 16 * 2) = MakeMythicWeapon(10, 3, kMasterWeapon);
  CHECK(Battle(0).attack == 1200.0f);
  SetFullStats(10, false);
  CHECK(Battle(0).attack < 1000.0f);
}

// --- a won battle -----------------------------------------------------------------------------------------------------
static uint8_t g_won[0x600];
static int g_drops = 0;
static void __cdecl MakeResults(uint8_t* results) {  // in place of FUN_0042cb20
  std::memset(results, 0, sizeof g_won);
  for (int p = 0; p < 2; ++p)
    for (int i = 0; i < 7; ++i) At<WeaponRecord>(results, 0x68 + p * 0x70 + i * 16) = {i < g_drops ? 30u + i % 3 : 174u, 10u + i, 1, 3};
  for (int i = 0; i < 4; ++i) At<uint32_t>(results, 0x148 + i * 0x3C) = 6;  // no horses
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
  const uint32_t target = 0x40CB79 + At<uint32_t>(0x40CB75);
  uint8_t* results = g_won;
  __asm {
    push ebx
    push esi
    push edi
    mov eax, results
    call target
    pop edi
    pop esi
    pop ebx
  }
}
static void WinTest() {
  InstallChallenges();
  JumpTo(0x42CB20, reinterpret_cast<void*>(&MakeResultsStub));
  CHECK(g_log.find("challenges: installed") != std::string::npos);
  auto& on = dw6::config::Get().test_mythic_weapon;
  auto* records = const_cast<uint8_t*>(g_full ? Slot42Records() : reinterpret_cast<uint8_t*>(kSave + 0xB58));
  const int who[2] = {g_full ? 42 : 10, 16};
  for (int p = 0; p < 2; ++p) Officer(p, who[p], 1, Look(who[p], 0).row, 0);
  uint8_t want[sizeof g_won];
  for (int players = 1; players <= 2; ++players)
    for (g_drops = 0; g_drops <= 7; ++g_drops) {
      At<uint32_t>(g_players, 0x1F0) = players;
      for (int p = 0; p < 2; ++p) At<uint32_t>(kFlow + 0x69C + 4 * p) = who[p];
      MakeResults(want);
      on = 0, g_toast.clear();
      Win();
      CHECK(!std::memcmp(g_won, want, sizeof want) && g_toast.empty());
      on = 1;
      Win();
      for (int p = 0; p < 2; ++p) {
        const auto* drops = reinterpret_cast<const WeaponRecord*>(g_won + 0x68 + p * 0x70);
        const auto* was = reinterpret_cast<const WeaponRecord*>(want + 0x68 + p * 0x70);
        if (p >= players) {
          CHECK(!std::memcmp(drops, was, 0x70));
          continue;
        }
        CHECK(IsMythic(drops[0]) && drops[0].row == static_cast<uint32_t>(Look(who[p], 0).row) && !std::memcmp(drops + 1, was, 6 * 16));
      }
      CHECK(!std::memcmp(g_won, want, 0x68) && !std::memcmp(g_won + 0x148, want + 0x148, sizeof want - 0x148) && !g_toast.empty());
      // Owned: no second one.
      auto& owned = At<WeaponRecord>(records, who[0] * 0xA8 + 8 + 5 * 16);
      const WeaponRecord keep = owned;
      owned = MakeMythicWeapon(who[0], 1);
      Win();
      CHECK(!std::memcmp(g_won + 0x68, want + 0x68, 0x70));
      owned = keep;
    }
  std::printf("%s\n", g_toast.c_str());
  on = 0;

  // The same through a rule of the challenges, for the second player: every officer who is there, on Master and on Chaos,
  // with nothing, with the weapon of Master and with an old one of the test setting (attack 150, seven attributes).
  dw6::config::Get().challenges = 1;
  At<uint32_t>(kFlow + 0x6B0) = 2;
  uint8_t* battle = At<uint8_t*>(0x75C4DC);
  const uint32_t was = At<uint32_t>(battle, 0x18);
  g_drops = 2;
  int given = 0;
  for (int o = 0; o < kAll; ++o) {
    if (!There(o)) continue;
    const Challenge rule = {0, o, 2, 3, 0, 0, false, 0, {}};
    UseChallenges(&rule, 1);
    At<uint32_t>(kFlow + 0x69C) = o == 10 ? 14 : 10, At<uint32_t>(kFlow + 0x6A0) = o;
    auto& owned = At<WeaponRecord>(records, o * 0xA8 + 8 + 5 * 16);
    const WeaponRecord keep = owned;
    for (const uint32_t has : {0u, 120u, 150u}) {
      owned = has ? MakeMythicWeapon(o, 1, {has, 7}) : keep;
      CHECK(OwnedMythicAttack(o) == has);
      for (const uint32_t difficulty : {2u, 3u, 4u}) {
        At<uint32_t>(battle, 0x18) = difficulty;
        g_toast.clear();
        Win();
        MakeResults(want);
        const uint32_t attack = difficulty == 2 ? 0 : difficulty == 3 ? 120 : 150;
        const auto* drops = reinterpret_cast<const WeaponRecord*>(g_won + 0x68 + 0x70);
        if (attack <= has) {
          CHECK(!std::memcmp(g_won, want, sizeof want) && g_toast.empty());
          continue;
        }
        CHECK(MythicAttack(drops[0]) == attack && drops[0].row == static_cast<uint32_t>(Look(o, 0).row));
        CHECK(!std::memcmp(g_won, want, 0x68 + 0x70) && !std::memcmp(drops + 1, want + 0x68 + 0x70, 6 * 16));
        CHECK(g_toast.find(MythicWeaponName(o)) != std::string::npos);
        ++given;
      }
      // In the list of this battle already, given by the test setting: the rule adds none.
      if (has) continue;
      on = 1;
      Win();
      CHECK(MythicAttack(reinterpret_cast<const WeaponRecord*>(g_won + 0xD8)[0]) == 150 && !MythicAttack(reinterpret_cast<const WeaponRecord*>(g_won + 0xD8)[1]));
      on = 0;
    }
    owned = keep;
  }
  std::printf("%d weapons given through rules, the last message:\n%s\n", given, g_toast.c_str());
  At<uint32_t>(battle, 0x18) = was;
  dw6::config::Get().challenges = 0;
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
  if (std::wcsncmp(argv[argc - 1], L"child:", 6)) {
    if (argc < 5) return 2;
    const int a = RunChild(L"stock"), b = RunChild(L"full");
    return std::printf(a | b ? "FAILED\n" : "every part passed\n"), a | b;
  }
  g_full = !std::wcscmp(argv[argc - 1], L"child:full");
  SetUnhandledExceptionFilter(OnCrash);
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc == 7) g_quads = argv[5];
  const auto slash = [](std::wstring s) { return s.back() == L'\\' ? s : s + L'\\'; };
  g_work = slash(argv[4]), g_dir = g_full ? slash(argv[3]) : g_work;
  const auto exe = Load(argv[1]), skills = Load(argv[2]);
  if (exe.size() < 0x1000 || skills.empty()) return std::printf("a file is missing\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  std::printf("%s\n", g_full ? "with the added officers and the sets of the game folder" : "the officers of the game");

  // Singletons that are made at first use, as made; the game's C library does not run here.
  At<uint32_t>(0x75C600) = kSave;
  for (uint32_t a : {0x7E67A0u, 0x7756D8u, 0x774FA8u, 0x774EECu, 0x772F80u}) At<uint32_t>(a) |= 1;
  for (uint32_t o = 0; o < 41; ++o) {  // {41; {offset, 49} per officer}, one byte per node
    const auto* head = reinterpret_cast<const uint32_t*>(skills.data());
    for (uint32_t n = 0; n < 49; ++n) At<uint32_t>(0x772F88 + o * 0xC4 + n * 4) = skills.at(head[1 + 2 * o] + n);
  }
  At<void*>(0x75C4DC) = g_desc;
  At<void*>(0x75C434) = g_players;
  At<void*>(0x75C4BC) = g_root;
  At<void*>(g_root, 8) = g_world;
  At<void*>(g_tables, 0x14) = g_zero;
  At<void*>(g_tables, 0x18) = g_zero;
  for (size_t i = 0; i < sizeof g_unused_vtable; i += 4) At<void*>(g_unused_vtable, i) = &NoSkill;
  At<uint32_t>(g_players, 0x1F0) = 2;
  for (int i = 0; i < 2; ++i) {
    At<void*>(g_players, i * 0xF8 + 0x88) = g_record[i];
    At<uint32_t>(g_players, i * 0xF8 + 0x90) = i;
    At<uint16_t>(g_world, i * 0x2F0 + 0x1118) = 100;  // no horse
    At<uint16_t>(g_world, 0x46E48 + 2 * i) = 0x7FFF;
    InitActor(Player(i), true);
  }
  InitActor(Enemy(), false);
  At<float>(Enemy(), 0x134) = 400.0f;
  At<uint8_t>(0x538F90) = 0xC3;
  JumpTo(0x6AB50A, reinterpret_cast<void*>(&Sprintf));
  JumpTo(0x557E20, reinterpret_cast<void*>(&TextStub));

  if (g_full) {
    auto& s = dw6::config::Get();
    s.menghuo = s.orochi = s.jiangwei = s.daqiao = s.orochix = s.daji = s.kiyomori = s.wukong = s.tadakatsu = s.keiji = 1;
    InstallMovesets();
    InstallSlot42();
    CHECK(Slot42Records() != nullptr);
    if (!Slot42Records()) return std::printf("%s", g_log.c_str()), 1;
    reinterpret_cast<void(__stdcall*)(void*)>(0x60E330)(reinterpret_cast<void*>(kSave));
    Slot42OnNewSave(reinterpret_cast<uint8_t*>(kSave));
  } else {
    reinterpret_cast<void(__stdcall*)(void*)>(0x60E330)(reinterpret_cast<void*>(kSave));
  }
  std::vector<Run> stock;
  for (const Case& c : kCases) stock.push_back(There(c.officer) ? Fight(c, false) : Run{});

  // Unexpected bytes: nothing goes in.
  for (uint32_t a : {0x4FEBA6u, 0x538F8Cu, 0x4FEEE3u, 0x60DE12u, 0x570584u, 0x5709CEu, 0x5692ADu, 0x5F42FBu, 0x5EE3B6u, 0x5EE3F0u, 0x56EE3Du, 0x4EEAB4u, 0x4EED44u}) {
    At<uint8_t>(a) ^= 1;
    g_log.clear();
    InstallMythicWeapons();
    CHECK(g_log.find("not installed") != std::string::npos && At<uint8_t>(0x570580) == 0x55 && At<uint8_t>(0x5709C8) == 0x83);
    At<uint8_t>(a) ^= 1;
  }
  CHECK(!AddWeapon(g_won, 0, MakeMythicWeapon(10, 1)));  // no hooks: no such weapon
  g_log.clear();
  InstallKingHorses();  // in the order of dllmain.cpp
  g_log.clear();
  if (!g_full) MakeLooks();
  InstallMythicWeapons();
  const std::string want = g_full ? "mythic weapons: installed\n" : "mythic weapons: 12 models\nmythic weapons: installed\n";
  CHECK(g_log.size() >= want.size() && !g_log.compare(g_log.size() - want.size(), want.size(), want));
  CHECK((g_log.find("guanyu\\weapon_d is not usable") != std::string::npos) == !g_full);
  if (g_log.find("weapons: installed") == std::string::npos) return std::printf("%s", g_log.c_str()), 1;
  if (g_full) {
    FakeFile(g_work + L"look.g1m", "_M1G2300"), FakeFile(g_work + L"look.g1t", "GT1G0500");
    for (int i = 0; i < 60; ++i) g_many.push_back(AddWeaponLook(g_work + L"look.g1m", g_work + L"look.g1t"));
  }
  for (auto* call : g_when_opened) call();

  // The records.
  for (int o = 0; o < kAll; ++o) {
    if (!There(o)) continue;
    uint32_t seen = 0, elements = 0;
    for (uint32_t seed = 0; seed < 2000; ++seed) {
      const bool master = seed % 2 != 0;
      const WeaponRecord w = master ? MakeMythicWeapon(o, seed * 7919, kMasterWeapon) : MakeMythicWeapon(o, seed * 7919);
      CHECK(IsMythic(w) && w.row == static_cast<uint32_t>(Look(o, 0).row) && w.bonus == (master ? 60u : 90u) && w.element < 3);
      CHECK(__popcnt(w.attributes & 0xFFFF) == (master ? 7u : 8u) && !(w.attributes & 0xFC00));
      seen |= w.attributes & 0xFFFF, elements |= 1u << w.element;
    }
    CHECK(seen == 0x3FF && elements == 7);
    std::printf("  %2d %-20s %s\n", o + 1, Look(o, 0).name, MythicWeaponName(o));
  }
  BattleTest(stock);
  CardTest();
  ListTest();
  PreparedTest();
  ModelTest();
  if (g_full) ManyLooks();
  else LookTest(std::wstring(argv[2]).substr(0, std::wstring(argv[2]).size() - 16) + L"action\\weapon\\model\\");
  StatsTest();
  WinTest();
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
