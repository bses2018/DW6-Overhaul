// The mythic weapons (docs/re/mythic_weapons.md): attack 120 with seven attributes or 150 with eight, a name and a look of
// their own.
//
// Such a weapon is a record of the stock game: the officer's Standard weapon with bonus 60 or 90 and a marker in attribute
// bits 16-31, which the game never reads. A save without the mod has a normal weapon with attack 100 in it. Which officer
// owns it says the row; its look and name come from LookUpWeapon(officer, 3), so they follow a moveset set.
// What is above the stock limits exists only here:
//   FUN_004feee0  fills a player's actor from the officer record, at battle start (called at 0x4FEBA5) and at a
//                 level-up (0x538F8B), and for nobody else. Stock: attack = FUN_0060de10's attack x the weapon's
//                 attack (cut at 100) / 100, cut at 1,000, stored as a float at actor+0x130. Both calls go through
//                 PlayerStats, which writes the new total there afterwards. The battle actor is not saved: the interim
//                 save's part of it (FUN_004f5da0) leaves out the attack and a resume works it out again.
//   FUN_00570580  draws every weapon card. The cut of the number at 0x5709C8 becomes a call; name, marker and the
//                 attributes, which stop at five, are corrected afterwards.
//   0x5692AC, 0x5E948D, 0x5F42A6 and the marker calls after them: the lists of the weapon screens.
//   FUN_004eeab0, FUN_004eed40  load the weapon of a player's officer for a battle and for the menus. The model comes from
//                 WeaponData, by row, here and wherever the weapon is put into the hand. So the officer's Standard row
//                 gets the other model while the mythic weapon is the one in use.
// The models: weapon_d.g1m, .g1t of the officer's moveset set (nothing but that, when the set brings a weapon), of an added
// officer's folder, or for the game's 41 of mods\mythic\<officer key>, made on the player's PC by
// tools/weapon/mythic_looks.py; weapon_d2 where the second hand holds another piece. The key: movesets.cpp.
#include "game/mythic_weapons.h"

#include <windows.h>

#include <algorithm>
#include <cstring>
#include <iterator>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/movesets.h"
#include "game/own_files.h"
#include "game/slot42.h"
#include "game/slot42_content.h"
#include "game/weapon_models.h"

namespace dw6::game {
namespace {

constexpr uint32_t kMarker = 0x5A4D0000, kMarkerMask = 0xFFFF0000, kStockLimit = 100, kNoWeapon = 174;
constexpr uint32_t kBaseAttack = 60;  // of every Standard weapon
constexpr int kStockOfficers = 41, kOfficers = kStockOfficers + static_cast<int>(std::size(kGuestTable));

constexpr uintptr_t kSave = 0x007B2A88, kSaveReady = 0x0075C600;  // FUN_0060e550
constexpr uint32_t kSaveOfficers = 0xB58;
constexpr uint32_t kDrops = 0x68, kDropsOfPlayer = 0x70, kMaxDrops = 7;

constexpr uintptr_t kPlayerStats = 0x004FEEE0;                   // edi = actor, stdcall(player, level-up, interim)
constexpr uintptr_t kStatsCalls[2] = {0x004FEBA5, 0x00538F8B};  // its only two calls
constexpr uintptr_t kOfficerStats = 0x0060DE10;                  // esi = uint32_t[7], stdcall(record)
constexpr uintptr_t kBattlePlayers = 0x0075C434;                 // [p] + i * 0xF8 + 0x88 = the officer record
constexpr uint32_t kPlayerSize = 0xF8, kPlayerRecord = 0x88;
constexpr uint32_t kRecWeapons = 8, kRecOfficer = 0x88, kRecEquipped = 0xA0, kActorAttack = 0x130;

constexpr uintptr_t kCard = 0x00570580;        // esi = quads, ecx too; stdcall(pictures, weapon, sprite, position, equipped)
constexpr uintptr_t kCardCut = 0x005709C8;     // eax = attack, edx = weapon
constexpr uintptr_t kNameOperand = 0x00570742; // mov eax, [eax * 4 + names]; slot42_content.cpp may have changed the table
constexpr uintptr_t kLabel = 0x0056DAF0;       // ecx = quad, eax = label, edi = position; stdcall(pictures)
constexpr uintptr_t kText = 0x00557E20;        // eax = text, ecx = its settings; stdcall(quads, count, 1)
constexpr uintptr_t kMarkerCall = 0x0056DA60;  // ecx = quad, eax = Standard, Strength, Skill, edi = position; stdcall(pictures, alpha)
constexpr uintptr_t kPreparedLine = 0x0056EC90; // ecx = line, eax = pictures; stdcall(row of the weapon, position)
constexpr uintptr_t kPictures = 0x0075C588;
constexpr uintptr_t kBattleModels = 0x004EEAB0, kMenuModels = 0x004EED40;

// For the officers of the game. Those of the added ones are in slot42_guests.h, those of a set in its weapon.bin.
constexpr const char* kNames[kStockOfficers] = {
    "Kirin Fang",         "Raging Bull Flail", "Oblivion Claws",  "Twin Tigers",       "Wrath of Heaven",  "Crimson Inferno",
    "Vermilion Phoenix",  "Empress Bow",       "Raging Tide",     "Savage Tiger",      "Fierce Dragon",    "Blue Moon Dragon",
    "Great Serpent",      "Peacock Feather",   "Gold Moon Dragon", "Moon Goddess",     "Sky Scorcher",     "Mountain Crusher",
    "Heavens Conqueror",  "Devastator",        "Magnificence",    "Tiger Claw",        "Ruin",             "Tempest Trident",
    "Glory",              "Ocean Cleaver",     "Moonstrike",      "Thunder Nimbus",    "Overlord Strike",  "Emperor's Might",
    "Stallion Fury",      "Oracle Blade",      "Doomhowl",        "Golden Dragon Ji",  "Tornado Staff",    "Tyrant Club",
    "Sword of Heroes",    "Volcano Staff",     "Enchantment",     "True Bliss",        "Emerald Storm"};

bool g_installed = false;

// By row of WeaponData: the officer whose Standard weapon it is, plus 1. Filled at the start; the cards are drawn often.
uint8_t g_officer_of_row[256];
int OfficerOfRow(uint32_t row) { return row < std::size(g_officer_of_row) ? g_officer_of_row[row] - 1 : -1; }
void FillRows() {
  WeaponLook look;
  for (int o = 0; o < kOfficers; ++o)
    if (LookUpWeapon(o, 3, &look) && look.row >= 0 && look.row < static_cast<int>(std::size(g_officer_of_row)))
      g_officer_of_row[look.row] = static_cast<uint8_t>(o + 1);
}

const uint8_t* OfficerRecord(int officer) {
  if (officer < 0 || officer >= kOfficers) return nullptr;
  if (const uint8_t* all = Slot42Records()) return all + officer * kOfficerRecord;
  if (officer >= kStockOfficers || !*reinterpret_cast<const uint32_t*>(kSaveReady)) return nullptr;
  return reinterpret_cast<const uint8_t*>(kSave + kSaveOfficers) + officer * kOfficerRecord;
}

const WeaponRecord& InHand(const uint8_t* record) {
  const uint32_t equipped = *reinterpret_cast<const uint32_t*>(record + kRecEquipped);
  return reinterpret_cast<const WeaponRecord*>(record + kRecWeapons)[equipped > 7 ? 0 : equipped];  // as FUN_00431360
}

const uint8_t* PlayerRecord(uint32_t player) {
  const auto* players = *reinterpret_cast<const uint8_t* const*>(kBattlePlayers);
  return *reinterpret_cast<const uint8_t* const*>(players + player * kPlayerSize + kPlayerRecord);
}

// --- battle -----------------------------------------------------------------------------------------------------------
__declspec(naked) void __stdcall OfficerStats(const uint8_t* /*record*/, uint32_t* /*out*/) {
  __asm {
    push esi
    mov esi, [esp + 12]
    push dword ptr [esp + 8]
    mov eax, kOfficerStats
    call eax
    pop esi
    ret 8
  }
}

// After the game filled `actor` from the officer record of `player`.
void __stdcall RaiseAttack(uint8_t* actor, uint32_t player, uint32_t level_up) {
  const uint8_t* record = PlayerRecord(player);
  if (!IsMythic(InHand(record))) return;
  uint32_t stats[7] = {};
  OfficerStats(record, stats);
  const uint32_t total = std::max<uint32_t>(stats[2] * MythicAttack(InHand(record)) / 100, 1);
  auto& attack = *reinterpret_cast<float*>(actor + kActorAttack);
  if ((level_up & 0xFF) == 0)
    LOG("mythic weapons: player %u carries the %s, attack %.0f -> %u", player + 1,
        MythicWeaponName(OfficerOfRow(InHand(record).row)), attack, total);
  attack = static_cast<float>(total);
}

// In place of FUN_004feee0 at its two calls; edi (the actor) and the stack arguments are passed on.
__declspec(naked) void PlayerStats() {
  __asm {
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    mov eax, kPlayerStats
    call eax
    push dword ptr [esp + 8]
    push dword ptr [esp + 8]
    push edi
    call RaiseAttack
    ret 12
  }
}

// --- card and lists ---------------------------------------------------------------------------------------------------
struct Quad {
  uint32_t link;
  uint8_t flags, mode, pad[2];  // flags bit 7 = hidden
  uint32_t texture;
  float u0, v0, u1, v1;
  uint8_t color[4];  // red, green, blue, alpha; multiplies the texture
  float x0, y0, x1, y1;
  uint32_t rest;
};
static_assert(sizeof(Quad) == 0x34);
struct Bank {
  uint32_t unknown[2], count, unknown2;
  const uint32_t* textures;
};
using Pictures = const Bank* const*;

constexpr uint32_t kCardName = 0x4C8, kCardMarker = 0xB48, kCardLabels = 0xCE8, kStockLabels = 5, kMaxLabels = 8, kLetters = 32;
constexpr uint32_t kFirstLabel = 0x47;
constexpr float kColumn = 134, kRow = 32;
constexpr uint8_t kGold[3] = {255, 214, 96}, kGoldMarker[3] = {255, 208, 72};

// The marker is on the sheet of tools/ui/horse_cards.py, in the last of its 5 x 3 places: 128 x 64 in 2048 x 1024.
constexpr uint32_t kSheet = 45;
constexpr float kMarkerU = 1600.0f / 2048, kMarkerV = 672.0f / 1024, kMarkerW = 128.0f / 2048, kMarkerH = 64.0f / 1024;

__declspec(naked) void __stdcall DrawLabel(Quad* /*quad*/, uint32_t /*label*/, const float* /*position*/, Pictures /*pictures*/) {
  __asm {
    push edi
    mov ecx, [esp + 8]
    mov eax, [esp + 12]
    mov edi, [esp + 16]
    push dword ptr [esp + 20]
    mov edx, kLabel
    call edx
    pop edi
    ret 16
  }
}

void GoldName(Quad* letters) {
  for (uint32_t i = 0; i < kLetters; ++i) std::memcpy(letters[i].color, kGold, 3);
}

// `quad` shows the Standard marker, which the game draws in the colour that the quad has.
void MarkMythic(Quad* quad, Pictures pictures, bool mythic) {
  static struct Golden {
    Quad* quad;
    uint8_t color[3];
  } s_golden[8];
  Golden* const end = std::end(s_golden);
  Golden* const mine = std::find_if(std::begin(s_golden), end, [quad](const Golden& g) { return g.quad == quad; });
  if (mine != end) {
    if (!std::memcmp(quad->color, kGoldMarker, 3)) std::memcpy(quad->color, mine->color, 3);  // else the card was made again
    mine->quad = nullptr;
  }
  if (!mythic) return;
  const Bank* bank = *pictures;
  if (bank->count > kSheet) {
    quad->texture = bank->textures[kSheet];
    quad->u0 = kMarkerU, quad->v0 = kMarkerV, quad->u1 = kMarkerU + kMarkerW, quad->v1 = kMarkerV + kMarkerH;
    return;
  }
  Golden* const place = std::find_if(std::begin(s_golden), end, [](const Golden& g) { return !g.quad; });
  if (place == end) return;
  place->quad = quad;
  std::memcpy(place->color, quad->color, 3);
  std::memcpy(quad->color, kGoldMarker, 3);
}

// The golden pictures of tools/ui/mythic_cards.py: 24 on each of the two sheets behind that one, 512 x 336 in 2048 x 2048,
// and 12 on each of the next two, which are half as high. The last of the four is missing in an older station_e.
// Places: the officer's number, or that of a set which brings a weapon.
constexpr uint32_t kCardPicture = 0xB7C, kLargeSheets = 2, kOnSheet = 24, kOnSmall = 12;
struct SetPlace {
  int officer;
  const char* set;
  uint32_t place;
};
constexpr SetPlace kSetPlaces[] = {{16, "halberd", 52}, {kStockOfficers + 3, "staff", 53},
                                    {33, "greatsword", 54}, {0, "podao", 55}, {32, "voulge", 56}, {1, "axe", 57},
                                    {6, "twinswords", 58}, {28, "tonfa", 59},
                                    {31, "bow", 61}, {18, "bowrod", 60},
                                    {kStockOfficers, "gauntlets", 63},
                                    {35, "bomb", 62}, {7, "wheels", 64}, {23, "rods", 65}, {27, "nunchaku", 66},
                                    {38, "flute", 67}, {26, "curvedsword", 68}};
// Lu Bu, Da Qiao, Guan Ping, Xiahou Dun, Wei Yan, Dian Wei, Lu Xun, Sun Ce; Huang Zhong, Xiahou Yuan; Meng Huo; Dong Zhuo; Sun Shang Xiang, Taishi Ci, Ling Tong, Zhen Ji, Zhou Tai

void GoldPicture(Quad* quad, Pictures pictures, int officer) {
  const Bank* bank = *pictures;
  if (officer < 0) return;
  uint32_t place = static_cast<uint32_t>(officer);
  if (const char* set = ActiveMoveset(officer); set && !MovesetFile(officer, L"weapon.g1m").empty()) {
    const auto it = std::find_if(std::begin(kSetPlaces), std::end(kSetPlaces),
                                 [&](const SetPlace& s) { return s.officer == officer && !std::strcmp(s.set, set); });
    if (it == std::end(kSetPlaces)) return;  // a set that the tool does not know: its Standard picture
    place = it->place;
  }
  const bool half = place >= kLargeSheets * kOnSheet;
  const uint32_t from = half ? place - kLargeSheets * kOnSheet : place, each = half ? kOnSmall : kOnSheet;
  const uint32_t sheet = from / each + (half ? kLargeSheets : 0), n = from % each;
  if (bank->count <= kSheet + 1 + sheet) return;
  const float h = 336.0f / (half ? 1024 : 2048);
  quad->texture = bank->textures[kSheet + 1 + sheet];
  quad->u0 = n % 4 * 0.25f, quad->v0 = n / 4 * h, quad->u1 = quad->u0 + 0.25f, quad->v1 = quad->v0 + h;
}

const char** NameSlot(uint32_t row) { return *reinterpret_cast<const char***>(kNameOperand) + row; }

// The game has one column of five. The last three letters of the name, which is never that long, are the others: beside the
// fourth and the fifth, where the picture has its cut corner, and to the left of that one, below the picture.
constexpr struct { int left, up; } kMoreLabels[kMaxLabels - kStockLabels] = {{1, 1}, {1, 0}, {2, 0}};   // from the fifth
void DrawAttributes(Pictures pictures, uint8_t* card, uint32_t attributes) {
  auto* rows = reinterpret_cast<Quad*>(card + kCardLabels);
  auto* spare = reinterpret_cast<Quad*>(card + kCardName) + kLetters - (kMaxLabels - kStockLabels);
  const float x = rows[0].x0, y = rows[0].y0;
  uint32_t n = 0;
  for (uint32_t bit = 0; bit < 10 && n < kMaxLabels; ++bit) {
    if (!(attributes >> bit & 1)) continue;
    if (n >= kStockLabels) {  // the first five are drawn
      Quad* quad = spare + (n - kStockLabels);
      const auto& place = kMoreLabels[n - kStockLabels];
      const float at[2] = {x - place.left * kColumn, y + (kStockLabels - 1 - place.up) * kRow};
      DrawLabel(quad, kFirstLabel + bit, at, pictures);
      std::memcpy(quad->color, rows[0].color, sizeof quad->color);
      quad->rest = rows[0].rest;
    }
    ++n;
  }
}

const char* g_stock_name = nullptr;
void __stdcall BeforeCard(const WeaponRecord* weapon) {
  if (!IsMythic(*weapon)) return;
  const char** slot = NameSlot(weapon->row);
  g_stock_name = *slot;
  *slot = MythicWeaponName(OfficerOfRow(weapon->row));
}
void __stdcall AfterCard(uint8_t* card, Pictures pictures, const WeaponRecord* weapon) {
  const bool mythic = IsMythic(*weapon);
  MarkMythic(reinterpret_cast<Quad*>(card + kCardMarker), pictures, mythic);
  if (!mythic) return;
  *NameSlot(weapon->row) = g_stock_name;
  GoldName(reinterpret_cast<Quad*>(card + kCardName));
  GoldPicture(reinterpret_cast<Quad*>(card + kCardPicture), pictures, OfficerOfRow(weapon->row));
  DrawAttributes(pictures, card, weapon->attributes);
}

void* g_card = nullptr;
__declspec(naked) void Hook_Card() {
  __asm {
    push ebp
    mov ebp, esp
    push ecx
    push dword ptr [ebp + 12]
    call BeforeCard
    pop ecx
    push dword ptr [ebp + 24]
    push dword ptr [ebp + 20]
    push dword ptr [ebp + 16]
    push dword ptr [ebp + 12]
    push dword ptr [ebp + 8]
    call dword ptr [g_card]
    push dword ptr [ebp + 12]
    push dword ptr [ebp + 8]
    push esi
    call AfterCard
    pop ebp
    ret 20
  }
}

uint32_t __stdcall CardAttack(uint32_t attack, const WeaponRecord* weapon) {
  const uint32_t mythic = MythicAttack(*weapon);
  return mythic ? mythic : std::min(attack, kStockLimit);
}
// In place of `cmp eax,100; jb +5; mov eax,100`. The code after it reads only eax, ebx, esi, edi, ebp and memory.
__declspec(naked) void CardCut() {
  __asm {
    push edx
    push eax
    call CardAttack
    ret
  }
}

// The lists: the name first, then the marker of the same weapon.
bool g_list_mythic = false;
const WeaponRecord* __stdcall InHandOf(const uint8_t* record) { return &InHand(record); }
const char* __stdcall ListName(const WeaponRecord* weapon, const char* stock) {
  g_list_mythic = IsMythic(*weapon);
  return g_list_mythic ? MythicWeaponName(OfficerOfRow(weapon->row)) : stock;
}
void __stdcall ListNameDrawn(Quad* letters) {
  if (g_list_mythic) GoldName(letters);
}
// eax = text, ecx = settings, [esp + 4] = quads, and the weapon on top of the stack in front of all that
__declspec(naked) void DrawListName() {
  __asm {
    // [esp] weapon, [esp + 4] back, [esp + 8] quads, [esp + 12] count, [esp + 16] 1
    pop edx
    push ecx
    push eax
    push edx
    call ListName
    pop ecx
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    mov edx, kText
    call edx
    push dword ptr [esp + 4]
    call ListNameDrawn
    ret 12
  }
}
// How far the weapon is from the start of each screen's own data; ebp + 0x10 = its place among the eight.
__declspec(naked) void Hook_NameA() {  // the results' list: [esp + 0x1C] before the three arguments = the screen
  __asm {
    mov edx, [esp + 0x2C]
    mov edx, [edx + 0x1CEC]
    push dword ptr [ebp + 0x10]
    shl dword ptr [esp], 4
    add edx, 0x8484
    add [esp], edx
    jmp DrawListName
  }
}
__declspec(naked) void Hook_NameB() {  // [esp + 0x28] before the arguments = the officer record
  __asm {
    mov edx, [esp + 0x38]
    push dword ptr [ebp + 0x10]
    shl dword ptr [esp], 4
    lea edx, [edx + 8]
    add [esp], edx
    jmp DrawListName
  }
}
__declspec(naked) void Hook_NameC() {  // ebx = the officer record; a place above seven counts as the first
  __asm {
    mov edx, [ebp + 0x10]
    cmp edx, 8
    jb inside
    xor edx, edx
  inside:
    shl edx, 4
    lea edx, [edx + ebx + 8]
    push edx
    jmp DrawListName
  }
}
// The line "weapon" of the officer in the battle preparation. FUN_0056ec90 gets only the row of the weapon: esi = the
// officer record, and FUN_005edf20 has just taken the weapon in his hand from it.
const WeaponRecord* g_prepared = nullptr;
__declspec(naked) void Hook_PreparedLine() {  // eax and ecx are arguments
  __asm {
    push eax
    push ecx
    push esi
    call InHandOf
    mov g_prepared, eax
    pop ecx
    pop eax
    mov edx, kPreparedLine
    jmp edx
  }
}
__declspec(naked) void Hook_NameD() {
  __asm {
    push g_prepared
    jmp DrawListName
  }
}
void __stdcall ListMarkerDrawn(Quad* quad, Pictures pictures) { MarkMythic(quad, pictures, g_list_mythic); }
__declspec(naked) void Hook_ListMarker() {
  __asm {
    push ecx
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    mov edx, kMarkerCall
    call edx
    pop ecx
    push dword ptr [esp + 4]
    push ecx
    call ListMarkerDrawn
    ret 8
  }
}

// --- models -----------------------------------------------------------------------------------------------------------
int g_looks[kOfficers][2];          // AddWeaponLook, first and second piece; plus 1, 0: none
constexpr int kXiaoQiao = 39, kFanNumber = 121;  // 0x5076A0 makes the fans' instance by the numbers 120-122
constexpr uint8_t kArrow = 162;                  // of the bows, in the right hand

// The model of an officer's mythic weapon for one hand of his Standard row, or what is there. `rows` is not changed.
uint8_t LookOfHand(const uint8_t* bank, const uint8_t* rows, int officer, int row, int hand, std::span<const uint8_t> given) {
  const uint8_t* now = rows + row * 16;
  if (now[hand] == 0xFF || now[hand] == kArrow) return now[hand];
  const bool second = hand == 1 && now[0] != 0xFF && now[0] != now[1];
  const int look = g_looks[officer][second] - 1;
  if (look < 0) return now[hand];
  const uint8_t best = rows[(row + 1) * 16 + hand];  // it reaches as far as his Strength weapon, which it is made from
  const bool fans = officer == kXiaoQiao && MovesetFile(officer, L"weapon.g1m").empty();
  const int number = ShowWeaponLook(look, best == 0xFF ? now[hand] : best, fans ? kFanNumber : -1, bank, given);
  return number < 0 ? now[hand] : static_cast<uint8_t>(number);
}

struct Shown {
  const uint8_t* table;  // where the row was changed; null: nowhere
  uint8_t hands[2], ours[2];
};
Shown g_shown[kOfficers];

// `records`: the officers that are loaded now. Everybody else gets the Standard weapon back.
void ShowModels(const uint8_t* bank, const uint8_t* const* records, uint32_t count) {
  auto* rows = *reinterpret_cast<uint8_t* const*>(bank + 0x98);
  if (!rows) return;
  WeaponLook look;
  for (int o = 0; o < kOfficers; ++o) {
    Shown& s = g_shown[o];
    if (s.table != rows || !LookUpWeapon(o, 3, &look)) continue;
    uint8_t* hands = rows + look.row * 16;
    if (!std::memcmp(hands, s.ours, 2)) std::memcpy(hands, s.hands, 2);  // else the table was loaded again
    s.table = nullptr;
  }
  uint8_t given[4];  // to the players' hands so far
  size_t hand = 0;
  for (uint32_t i = 0; i < std::min(count, 2u); ++i) {
    if (!records[i]) continue;
    const WeaponRecord& weapon = InHand(records[i]);
    if (!IsMythic(weapon)) continue;
    const int o = OfficerOfRow(weapon.row);
    if (o < 0 || g_shown[o].table || !LookUpWeapon(o, 3, &look)) continue;
    if (!WeaponLookReady(g_looks[o][0] - 1) && !WeaponLookReady(g_looks[o][1] - 1)) continue;
    uint8_t* hands = rows + look.row * 16;  // left, right; 0xFF = empty
    Shown& s = g_shown[o];
    std::memcpy(s.hands, hands, 2);
    for (int h = 0; h < 2; ++h) {
      s.ours[h] = LookOfHand(bank, rows, o, look.row, h, {given, hand});
      given[hand++] = s.ours[h];
    }
    std::memcpy(hands, s.ours, 2);
    s.table = rows;
  }
}

void __stdcall BeforeBattleModels(const uint8_t* bank, uint32_t players) {
  const uint8_t* records[2] = {};
  players = std::min<uint32_t>(players, 2);
  for (uint32_t i = 0; i < players; ++i) records[i] = PlayerRecord(i);
  ShowModels(bank, records, players);
}
void __stdcall BeforeMenuModels(int officer, const uint8_t* bank) {
  const uint8_t* record = OfficerRecord(officer);
  ShowModels(bank, &record, 1);
}

void* g_battle_models = nullptr;
__declspec(naked) void Hook_BattleModels() {  // stdcall(bank, players)
  __asm {
    push dword ptr [esp + 8]
    push dword ptr [esp + 8]
    call BeforeBattleModels
    jmp dword ptr [g_battle_models]
  }
}
void* g_menu_models = nullptr;
__declspec(naked) void Hook_MenuModels() {  // eax = officer, stdcall(bank)
  __asm {
    push eax
    push dword ptr [esp + 8]
    push eax
    call BeforeMenuModels
    pop eax
    jmp dword ptr [g_menu_models]
  }
}

// The folder with weapon_d of this officer now; empty: he has none.
std::wstring FolderOf(int o) {
  std::wstring file = MovesetFile(o, L"weapon_d.g1m");  // a set with a weapon: its own, or its Standard one is shown
  const std::wstring mods = config::GameDir() + L"mods\\";
  if (file.empty() && o < kStockOfficers) file = mods + L"mythic\\" + OfficerKey(o) + L"\\weapon_d.g1m";
  else if (file.empty() && Slot42GuestActive(o)) file = mods + L"guests\\" + kGuestTable[o - kStockOfficers].folder + L"\\weapon_d.g1m";
  return file.substr(0, file.rfind(L'\\') + 1);
}
void AddModels() {
  int looks = 0;
  for (int o = 0; o < kOfficers; ++o) {
    if (o < kStockOfficers) SetMythicWeapon(o, kNames[o]);
    const std::wstring folder = FolderOf(o);
    for (int piece = 0; piece < 2 && !folder.empty(); ++piece) {
      const std::wstring file = folder + (piece ? L"weapon_d2" : L"weapon_d");
      if (!FileExists(file + L".g1m")) continue;
      g_looks[o][piece] = AddWeaponLook(file + L".g1m", file + L".g1t") + 1;
      if (g_looks[o][piece]) ++looks;
      else LOG("mythic weapons: %ls is not usable - the officer's Standard weapon is shown", file.c_str());
    }
  }
  if (looks) LOG("mythic weapons: %d models", looks);
  SetMythicWeapon(kStockOfficers, "King of Beasts");  // Meng Huo: slot42_guests.h has three names for him
}

// --- patches ----------------------------------------------------------------------------------------------------------
struct Bytes {
  uintptr_t at;
  uint8_t size;
  uint8_t bytes[16];
};
constexpr Bytes kStock[] = {
    {0x004FEBA5, 5, {0xE8, 0x36, 0x03, 0x00, 0x00}},  // call FUN_004feee0
    {0x00538F8B, 5, {0xE8, 0x50, 0x5F, 0xFC, 0xFF}},  // call FUN_004feee0
    {0x004FEEE0, 14, {0x83, 0xEC, 0x24, 0x53, 0x55, 0x8B, 0x6C, 0x24, 0x38, 0x56, 0x8B, 0x74, 0x24, 0x34}},
    {0x004FEF6F, 8, {0xF3, 0x0F, 0x11, 0x8F, 0x30, 0x01, 0x00, 0x00}},  // movss [edi+0x130],xmm1
    {0x004FF51E, 3, {0xC2, 0x0C, 0x00}},                                // ret 12
    {0x0060DE10, 14, {0x83, 0xEC, 0x1C, 0x53, 0x8B, 0x5C, 0x24, 0x24, 0x8B, 0x83, 0x88, 0x00, 0x00, 0x00}},
    {0x0060DF03, 3, {0xC2, 0x04, 0x00}},  // ret 4
    {kCard, 9, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x78}},
    {0x0057073F, 3, {0x8B, 0x04, 0x85}},                                     // mov eax,[eax*4+names]
    {0x0057074A, 6, {0x8D, 0xBE, 0xC8, 0x04, 0x00, 0x00}},                   // lea edi,[esi+0x4C8]
    {0x00570796, 6, {0x8D, 0x8E, 0x48, 0x0B, 0x00, 0x00}},                   // lea ecx,[esi+0xB48]
    {0x005709C3, 5, {0x8B, 0x42, 0x04, 0x03, 0xC1}},                         // mov eax,[edx+4]; add eax,ecx
    {kCardCut, 11, {0x83, 0xF8, 0x64, 0x72, 0x05, 0xB8, 0x64, 0x00, 0x00, 0x00, 0x50}},
    {kLabel, 9, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x0C}},
    {0x0056931F, 10, {0x8B, 0x4C, 0x24, 0x1C, 0x8B, 0x91, 0xEC, 0x1C, 0x00, 0x00}},  // the screen of Hook_NameA
    {0x005E94F8, 10, {0x8B, 0x44, 0x24, 0x28, 0x39, 0x90, 0xA0, 0x00, 0x00, 0x00}},  // the record of Hook_NameB
    {0x005F4302, 6, {0x39, 0x8B, 0xA0, 0x00, 0x00, 0x00}},                           // the record of Hook_NameC
    {0x005EE3B5, 6, {0x8B, 0x86, 0xA0, 0x00, 0x00, 0x00}},                           // the record of Hook_PreparedLine
    {kBattleModels, 9, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x14}},
    {kMenuModels, 9, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x14}},
};
struct Call {
  uintptr_t at, stock;
  void (*ours)();
};
constexpr Call kListCalls[] = {
    {0x005692AC, kText, Hook_NameA}, {0x0056931A, kMarkerCall, Hook_ListMarker}, {0x005E948D, kText, Hook_NameB},
    {0x005E94F0, kMarkerCall, Hook_ListMarker}, {0x005F42A6, kText, Hook_NameC}, {0x005F42FA, kMarkerCall, Hook_ListMarker},
    {0x005EE3EF, kPreparedLine, Hook_PreparedLine}, {0x0056EE3C, kText, Hook_NameD}};

uint32_t Distance(uintptr_t at, uintptr_t to) { return static_cast<uint32_t>(to - (at + 5)); }

bool PutCall(uintptr_t at, void (*target)(), size_t length) {
  uint8_t code[10];
  std::fill(std::begin(code), std::end(code), static_cast<uint8_t>(0x90));
  code[0] = 0xE8;
  const uint32_t distance = Distance(at, reinterpret_cast<uintptr_t>(target));
  std::memcpy(code + 1, &distance, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(at), code, length);
}

bool Expected() {
  for (const Bytes& b : kStock)
    if (!hooks::Matches(b.at, b.bytes, b.size)) {
      LOG("mythic weapons: unexpected code at 0x%08X - not installed", static_cast<unsigned>(b.at));
      return false;
    }
  for (const Call& c : kListCalls) {
    uint8_t code[5] = {0xE8};
    const uint32_t distance = Distance(c.at, c.stock);
    std::memcpy(code + 1, &distance, 4);
    if (hooks::Matches(c.at, code, sizeof code)) continue;
    LOG("mythic weapons: unexpected code at 0x%08X - not installed", static_cast<unsigned>(c.at));
    return false;
  }
  return true;
}

}  // namespace

bool IsMythic(const WeaponRecord& weapon) {
  return (weapon.attributes & kMarkerMask) == kMarker && OfficerOfRow(weapon.row) >= 0;
}

uint32_t MythicAttack(const WeaponRecord& weapon) {
  return IsMythic(weapon) ? std::min(kBaseAttack + weapon.bonus, kChaosWeapon.attack) : 0;
}

const char* MythicWeaponName(int officer) {
  WeaponLook look;
  return LookUpWeapon(officer, 3, &look) ? look.name : "";
}

WeaponRecord MakeMythicWeapon(int officer, uint32_t seed, const MythicStrength& strength) {
  WeaponRecord w = {kNoWeapon, 0, 3, 0};
  WeaponLook look;
  if (!LookUpWeapon(officer, 3, &look)) return w;
  const auto below = [&seed](uint32_t n) {
    seed = seed * 0x41C64E6D + 0x3039;
    return (seed >> 16) % n;
  };
  w.row = look.row;
  w.bonus = strength.attack - kBaseAttack;
  w.element = below(3);
  w.attributes = kMarker;
  for (int left = strength.attributes; left;) {
    const uint32_t bit = 1u << below(10);
    if (w.attributes & bit) continue;
    w.attributes |= bit;
    --left;
  }
  return w;
}

uint32_t OwnedMythicAttack(int officer) {
  const uint8_t* record = OfficerRecord(officer);
  if (!record) return 0;
  uint32_t best = 0;
  for (int i = 0; i < 8; ++i) best = std::max(best, MythicAttack(reinterpret_cast<const WeaponRecord*>(record + kRecWeapons)[i]));
  return best;
}

bool AddWeapon(uint8_t* results, uint32_t player, const WeaponRecord& weapon) {
  if (!g_installed || player > 1 || weapon.row == kNoWeapon) return false;
  // The list ends at its first empty place; with seven weapons in it the last one gives way.
  auto* drops = reinterpret_cast<WeaponRecord*>(results + kDrops + player * kDropsOfPlayer);
  std::copy_backward(drops, drops + kMaxDrops - 1, drops + kMaxDrops);
  drops[0] = weapon;
  return true;
}

void InstallMythicWeapons() {
  if (!Expected()) return;
  FillRows();
  AddModels();
  const auto detour = [](uintptr_t target, void (*hook)(), void** original, const char* name) {
    return hooks::Detour(reinterpret_cast<void*>(target), reinterpret_cast<void*>(hook), original, name);
  };
  if (!detour(kCard, &Hook_Card, &g_card, "weapon card") ||
      !detour(kBattleModels, &Hook_BattleModels, &g_battle_models, "battle weapon models") ||
      !detour(kMenuModels, &Hook_MenuModels, &g_menu_models, "menu weapon models"))
    return;
  bool ok = PutCall(kCardCut, &CardCut, 10);
  for (const uintptr_t at : kStatsCalls) ok &= PutCall(at, &PlayerStats, 5);
  for (const Call& c : kListCalls) ok &= PutCall(c.at, c.ours, 5);
  g_installed = ok;
  LOG("mythic weapons: %s", ok ? "installed" : "patch failed");
}

}  // namespace dw6::game
