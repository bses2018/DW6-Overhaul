#pragma once
// The added officers, one row each (docs/re/character_import.md, sections 11 and 12). Data only.
//
// A new officer is a new row at the end, plus his setting. No row ever changes its place: save_guests.dat stores the
// officer numbers. Officer, model, motion set and textures follow from the row.

#include <cstdint>

#include "dw6ov_api.h"

namespace dw6::game {

constexpr int kStockOfficers = 41;  // 0-40; also the stock "nobody"
constexpr int kMaxGuests = 16;      // what every table made for them has room for

constexpr int kFirstModel = 73, kFirstMotionSet = 65, kFirstTexture = 200;
constexpr int OfficerOf(int guest) { return kStockOfficers + guest; }
constexpr int ModelOf(int guest) { return kFirstModel + guest; }  // up to 95: the weapons' sort keys start at 96
constexpr int MotionSetOf(int guest) { return kFirstMotionSet + guest; }
constexpr int TextureOf(int guest) { return kFirstTexture + 2 * guest; }

// Moves that need code besides the officer's own moves.bin.
enum : uint32_t {
  kMovesTriangleBranch = 1,    // triangle after a square hit gives the attack that belongs to that hit
  kMovesTriangleDropLast = 2,  // triangle during the last triangle attack does nothing
  kMovesOnePieceWeapon = 4,    // no second blade: one trail, reach at one end
  kMovesOwnBullets = 8,        // his attacks name rows of his own bullets.bin: locked without that file
  kMovesOwnVoice = 16,         // a voice group of his own: silent without a voice file. Unset: his stand-in's voice then
};

// A weapon model of an added row: which hands hold it, and the box that hits.
struct AddedWeapon {
  bool left;      // the same model in the left hand as well
  uint8_t style;  // byte 2 of a weapon row: 3 with the stock rows of Lu Bu and Xiao Qiao, 4 with Zhao Yun's
  float box[6];   // corner x, y, z and size, in the space of the weapon
};

// Pictures: a cell of the stock sheets, or, from the third added officer on, of the sheets that hold them alone. Those
// are four more textures of station_e.lzp (tools/newchars/art.py), each like the stock one of its kind, and the cell
// in all four is OwnCell. A station_e.lzp without them: the stand-in's cells.
enum { kOwnSheet = 0x80, kFirstOnOwnSheet = 2, kSheetIcon = 41, kSheetFace, kSheetStrip, kSheetPlate };
constexpr uint8_t OwnCell(int guest) { return static_cast<uint8_t>(guest - kFirstOnOwnSheet); }

struct GuestInfo {
  uint32_t DW6OV_Settings::*setting;
  const char* key;    // of the setting, and the start of his log lines
  const char* name;   // shown by the game
  const wchar_t* folder;   // below mods\guests
  const wchar_t* ui_pack;  // his menu pictures, in that folder; may be missing
  uint8_t stand_in;   // the officer who lends what he does not have
  uint8_t kingdom;    // row of the officer list, 3 = Other
  uint8_t weapon_group;     // his weapon rows / 3. From 59 on the rows are added ones (58 holds "no weapon", row 174)
  uint8_t weapon_model[3];  // of those rows. Added rows: models that no stock row has, one per rank
  const wchar_t* weapon_file;  // stock rows: the loose file that must be there. Null: weapon*.g1m/.g1t in his folder
  const char* weapon_names[4];  // Standard, Strength, Skill; the fourth is for the mythic weapon, which has no rank yet
  uint8_t icon, face, strip;  // his cells of station_e.lzp, or all three kOwnSheet; the name plate is the cell of his number
  uint16_t portrait[4];       // charasel_e.lzp: texture, id, x, y
  float portrait_x;
  uint16_t name_picture;      // name_e.lzp: texture * 80 + cell
  float height;               // 0: the stand-in's
  int16_t values[12];         // unittype.bin, fields 6-17: attack, defence, life, musou, AI, speed. All 0: the stand-in's
  uint32_t moves;             // kMoves...
  AddedWeapon weapon;         // only with added rows
};

// Weapon names of the officers from Warriors Orochi: docs/re/new_characters.md, section 8.
inline constexpr GuestInfo kGuestTable[] = {
    // 41. Weapon rows 144-146 and model 147 are stock ("Soldier Rapier", which no unit of the game carries). Values
    // from the PSP Special, as SM5MOD has them; so are the names of his weapons (Koei wiki, Meng Huo/Weapons).
    {&DW6OV_Settings::menghuo, "menghuo", "Meng Huo", L"menghuo", L"chara41.lzp", 17, 3, 48, {147, 147, 147},
     L"action\\weapon\\model\\W147_SoldierRapier0.g1m", {"Earth Shaker", "Storm Shaker", "Bane Shaker"}, 61, 61, 42, {8, 43, 1360, 512}, 0.477f, 41,
     117.645f, {296, 290, 300, 240, 155, 130, 90, 1, 15, 4, 6, 0}, 0, {}},
    // 42
    {&DW6OV_Settings::orochi, "orochi", "Orochi", L"orochi", L"chara42.lzp", 16, 3, 59, {160, 161, 163}, nullptr, {"Sickle", "Life Drainer", "Spirit Reaper", "Eternal Agony"}, 62, 62, 43,
     {9, 44, 0, 0}, 0.477f, 332, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOnePieceWeapon | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-48.0f, -4.0f, -15.0f, 255.0f, 8.0f, 90.0f}}},
    // 43. One spear, as his stand-in has it.
    {&DW6OV_Settings::jiangwei, "jiangwei", "Jiang Wei", L"jiangwei", L"chara43.lzp", 10, 2, 60, {139, 140, 142}, nullptr, {"Trident", "Great Trident", "Vapor", "Blink"},
     kOwnSheet, kOwnSheet, kOwnSheet, {9, 45, 680, 0}, 0.477f, 333, 0.0f, {}, kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets,
     {false, 4, {-50.0f, -17.0f, -18.0f, 300.0f, 34.0f, 36.0f}}},
    // 44. A fan in each hand. The 14th officer of Wu (slot42_lists.h).
    {&DW6OV_Settings::daqiao, "daqiao", "Da Qiao", L"daqiao", L"chara44.lzp", 39, 1, 61, {143, 148, 149}, nullptr, {"Twin Fans", "Violet Fans", "True Beauty", "Qiao Beauty"},
     kOwnSheet, kOwnSheet, kOwnSheet, {9, 46, 1360, 0}, 0.477f, 334, 0.0f, {}, kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets,
     {true, 3, {0.0f, -4.0f, -55.0f, 58.0f, 8.0f, 110.0f}}},
    // 45-50: the places are permanent (docs/content_contract.md, section 1). A row whose officer has no files yet is locked;
    // the officer who stands in and the box of the weapon become final with the files.
    // 45
    {&DW6OV_Settings::orochix, "orochix", "Orochi X", L"orochix", L"chara45.lzp", 16, 3, 62, {97, 98, 100}, nullptr, {"Sickle", "Life Drainer", "Spirit Reaper", "Eternal Agony"},
     kOwnSheet, kOwnSheet, kOwnSheet, {9, 47, 0, 512}, 0.477f, 335, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOnePieceWeapon | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-48.0f, -4.0f, -15.0f, 255.0f, 8.0f, 90.0f}}},
    // 46
    {&DW6OV_Settings::daji, "daji", "Da Ji", L"daji", L"chara46.lzp", 39, 3, 63, {101, 103, 104}, nullptr, {"Marbles of Chaos", "Globes of Atrophy", "Spheres of Decay", "Orbs of Ruin"},
     kOwnSheet, kOwnSheet, kOwnSheet, {9, 48, 680, 512}, 0.477f, 336, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets | kMovesOwnVoice,
     {true, 3, {-20.0f, -20.0f, -20.0f, 40.0f, 40.0f, 40.0f}}},
    // 47
    {&DW6OV_Settings::kiyomori, "kiyomori", "Kiyomori", L"kiyomori", L"chara47.lzp", 1, 3, 64, {106, 107, 109}, nullptr, {"Malevolence", "Subterfuge", "Iniquity", "Tyranny"},
     kOwnSheet, kOwnSheet, kOwnSheet, {9, 49, 1360, 512}, 0.477f, 337, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-10.0f, -25.0f, -50.0f, 160.0f, 50.0f, 100.0f}}},
    // 48
    {&DW6OV_Settings::wukong, "wukong", "Sun Wukong", L"wukong", L"chara48.lzp", 5, 3, 65, {110, 112, 113}, nullptr, {"Wooden Stick", "Golden Staff", "Nyoi-bo", "Jingu Staff"},
     kOwnSheet, kOwnSheet, kOwnSheet, {10, 50, 0, 0}, 0.477f, 338, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-120.0f, -6.0f, -6.0f, 240.0f, 12.0f, 12.0f}}},
    // 49
    {&DW6OV_Settings::tadakatsu, "tadakatsu", "Tadakatsu", L"tadakatsu", L"chara49.lzp", 16, 3, 66, {115, 116, 127}, nullptr, {"Great Spear", "Tiger Slayer", "War Trident", "Tonbo-giri"},
     kOwnSheet, kOwnSheet, kOwnSheet, {10, 51, 680, 0}, 0.477f, 339, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-60.0f, -17.0f, -18.0f, 365.0f, 34.0f, 36.0f}}},
    // 50
    {&DW6OV_Settings::keiji, "keiji", "Keiji", L"keiji", L"chara50.lzp", 16, 3, 67, {128, 130, 131}, nullptr, {"Double Pike", "Snake Tongue", "Ogre Horn", "Divine Mandible"},
     kOwnSheet, kOwnSheet, kOwnSheet, {10, 52, 1360, 0}, 0.477f, 340, 0.0f, {},
     kMovesTriangleBranch | kMovesTriangleDropLast | kMovesOwnBullets | kMovesOwnVoice,
     {false, 3, {-75.0f, -17.0f, -20.0f, 355.0f, 34.0f, 40.0f}}},
#ifdef DW6OV_TEST_GUESTS  // slot42_test.cpp fills the table to its end
#include "../../tests/slot42_test_guests.inc"
#endif
};
constexpr int kGuests = static_cast<int>(sizeof(kGuestTable) / sizeof(kGuestTable[0]));
static_assert(kGuests <= kMaxGuests);

constexpr int kFirstAddedGroup = 59;
constexpr bool HasAddedWeapon(int guest) { return kGuestTable[guest].weapon_group >= kFirstAddedGroup; }

// The motion set of a stock officer: his number, but Xiao Qiao's is behind the officers.
constexpr int StockMotionSetOf(int officer) { return officer == 39 ? 47 : officer; }

constexpr uint32_t GuestMoves(int motion_set) {
  const int guest = motion_set - kFirstMotionSet;
  return guest >= 0 && guest < kGuests ? kGuestTable[guest].moves : 0;
}

// `guests`: a bit per row of the table. Officers are numbered through, so a missing one in between keeps his number.
constexpr int CountUpTo(uint32_t guests) {
  int n = 0;
  for (; guests; guests >>= 1) ++n;
  return n;
}
constexpr int NobodyFor(uint32_t guests) { return kStockOfficers + CountUpTo(guests); }

}  // namespace dw6::game
