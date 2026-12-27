#pragma once
// Moveset sets: another way to fight for one officer, moves and all his weapons together (docs/content_contract.md,
// sections 2 and 3; docs/re/moveset_sets.md). mods\movesets\<officer key>\<set key>\, chosen in [Movesets] of
// dw6overhaul.ini. Read once at the start. With no set chosen nothing of the game is touched.

#include <cstdint>
#include <string>
#include <vector>

namespace dw6::game {

// After InstallPs2WeaponNames and before InstallSlot42, which copies the weapon names and asks for the guests' files.
void InstallMovesets();

// 0-40 the game's officers, 41 and up the added ones. Null: no set, he fights his own way.
const char* ActiveMoveset(int officer);
bool AnyMoveset();

// The path of one file of the officer's active set, or empty: then his own file counts. The weapon files belong
// together: a set with a weapon.g1m brings all of them, also those it lacks.
std::wstring MovesetFile(int officer, const wchar_t* name);

// kMoves... (slot42_guests.h) that the active set of whoever uses this motion set asks for, 0 without one.
uint32_t MovesetMoves(int motion_set);

// For who borrows a stock officer's file: the entry as it was before a set took its place.
uint32_t EntryWithoutSet(uint32_t entry);

// Hands the sounds.bin of each active set to `install` (InstallSetSounds, slot42_voice.h).  After InstallSlot42.  A set whose
// set.ini says sounds=1 and that has none gets a line in the log.
void InstallMovesetSounds(bool (*install)(const char* who, const std::wstring& path));

// Folders with replacement textures of the active sets (texture_replace.cpp).
std::vector<std::wstring> MovesetTextureFolders();

// ---- weapons --------------------------------------------------------------------------------------------------
// The one place that knows how a weapon looks and what it is called: officer, his active set, rank 0-3 (Standard,
// Strength, Skill, mythic). What a weapon is (power, attributes, that it is the mythic one) is in the save.
struct WeaponLook {
  int row;           // WeaponData row with the hands, the grip and the model of ranks 0-2; for rank 3 the one of rank 0
  const char* name;  // never null
  std::wstring card;  // rank 3: a picture for its card (card_d.dds), or empty. Ranks 0-2: in his menu pack, by rank
};
// False: no such officer or rank. Right after InstallSlot42.  The model of rank 3 has no number: mythic_weapons.cpp.
bool LookUpWeapon(int officer, int rank, WeaponLook* out);
// The officer's folder below mods\movesets and mods\mythic, for the 41 of the game. Else null.
const wchar_t* OfficerKey(int officer);
// For the mythic weapons: the name for an officer whose active set has none.
void SetMythicWeapon(int officer, const char* name);

}  // namespace dw6::game
