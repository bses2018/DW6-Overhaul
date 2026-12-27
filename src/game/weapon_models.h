#pragma once
// Weapon models of the player's own files, under numbers that no weapon of the game has.
//
// A weapon row (WeaponData, archive entry 0x603) names its models by a number below 0xC3, and the number leads to the
// files and to the box that hits (WeaponModelData, 0x604). Many numbers have a file but no weapon that uses them. Such
// a number is given out here to whoever brings a model: a moveset set (movesets.cpp) and the mythic weapons.
// No save holds such a number, so who gets which one may change from start to start.
//
// A set that brings all three weapons of a stock officer also frees the numbers of his own ones: no other row has them.
//
// Never given out: the numbers of the added officers (docs/content_contract.md), and those that the exe makes a chain
// for (3-5, 48-50, 117-119: FUN_004f95a0). Those that the weapons of the PS2 use (64, 65, 70, 71, 73, 74, 85, 86, 94, 95)
// only for a set of the officer who has them: with them in place a row of WeaponData names each of these.
#include <cstdint>
#include <span>
#include <string>

namespace dw6::game {

struct NewWeaponModel {
  std::wstring g1m, g1t;
  const float* box;  // corner x, y, z and size of the part that hits, in the space of the weapon
  int number;        // out
};
enum class WeaponModels { kAdded, kNoNumbers, kBadFile };
// At the start, before the archive is opened: a number for each of them, or nothing is done. `group`: whose three rows they
// replace, all of them (SetWeaponRow); his own numbers are used first, and what is left of them serves the next ones.
WeaponModels AddWeaponModels(int group, std::span<NewWeaponModel> models);
// How many numbers are left. Some more are kept back for the looks below.
int FreeWeaponModels();

// Other models for a stock row, from the next time that the game loads the table. 0xFF: this hand is empty.
// `left` and `right` are the bytes as they stand in the row. style 0: as it was.
void SetWeaponRow(int row, uint8_t left, uint8_t right, uint8_t style);

// ---- looks of the mythic weapons: files without a number of their own, because there are more of them than free numbers.
// A look gets one when it is shown.
int AddWeaponLook(const std::wstring& g1m, const std::wstring& g1t);  // at the start; -1: a file is not usable
// Just before the game loads weapons into `bank`. The number, or -1: none is free. `like`: the stock model that it stands
// for. It hits like that one, and what the exe does for that number alone it does for the look too. `fixed`: this number and
// no other, or -1. `given`: numbers of other looks that are shown at the same time and not in the bank yet; once every number
// has had a look, one of them would be taken away again (the other hand of a pair, the second player).
int ShowWeaponLook(int look, int like, int fixed, const uint8_t* bank, std::span<const uint8_t> given = {});

// Whether a look has its files: from the moment that the archive is open.
bool WeaponLookReady(int look);

}  // namespace dw6::game
