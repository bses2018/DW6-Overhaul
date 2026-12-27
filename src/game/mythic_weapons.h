// The mythic weapons, a fourth weapon for every officer, in two strengths. docs/re/mythic_weapons.md.
#pragma once
#include <cstdint>

namespace dw6::game {

// One weapon of an officer record (8 at +8) and of the drop list of a won battle (7 for each player at results + 0x68).
struct WeaponRecord {
  uint32_t row;         // of WeaponData; 174 and more in the drop list, 174 in the officer record: no weapon
  uint32_t bonus;       // on top of the base attack of the row
  uint32_t element;     // 0 fire, 1 ice, 2 lightning, 3 none
  uint32_t attributes;  // bits 0-9; a mythic weapon also has its marker in bits 16-31
};
static_assert(sizeof(WeaponRecord) == 16);

// The same weapon, name and look. The attack is what tells them apart in a save.
struct MythicStrength {
  uint32_t attack;
  int attributes;
};
constexpr MythicStrength kMasterWeapon = {120, 7}, kChaosWeapon = {150, 8};

bool IsMythic(const WeaponRecord& weapon);
uint32_t MythicAttack(const WeaponRecord& weapon);  // 0: not a mythic weapon
// The officer's own, element and attributes by chance. How it looks and what it is called is not in it (movesets.h).
WeaponRecord MakeMythicWeapon(int officer, uint32_t seed, const MythicStrength& strength = kChaosWeapon);
const char* MythicWeaponName(int officer);  // empty: there is none, the officer or a set is not installed
uint32_t OwnedMythicAttack(int officer);    // of the strongest one in the save; 0: none

// Puts a weapon at the front of a player's drop list. The game's results screen then shows its card, asks for a place
// when all 8 are taken, and saves it.
bool AddWeapon(uint8_t* results, uint32_t player, const WeaponRecord& weapon);

// After InstallSlot42, and before the archive is opened: it brings models.
void InstallMythicWeapons();

}  // namespace dw6::game
