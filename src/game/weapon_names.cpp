// PS2 weapon names for the six PS2-ported officers.
//
// Weapon names are exe strings reached through the .data pointer table
// char* name[123] at VA 0x750558, indexed by WeaponData row (3 * officer slot +
// variant). Exactly the 18 rows of Zhang He, Cao Pi, Taishi Ci, Ling Tong,
// Ma Chao and Yue Ying differ on the PS2 (docs/re/weapon_ui.md §2; data from
// extracted/port/ui/weapon_names.csv). Saves store the row, so every menu,
// card and drop picks the new names up at once.
//
// An officer gets the PS2 names only when his PS2 weapon model is installed
// as a loose file (mods\action\weapon\model\W0NN_<name>0.g1m): with the PC
// clone weapon the PC names stay correct. Each slot is checked against the
// PC string before it is replaced.

#include <windows.h>

#include <cstdint>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kNameTable = 0x750558;

struct Officer {
  const char* name;
  const wchar_t* model;  // relative to the game dir
  int first_row;
  const char* pc[3];
  const char* ps2[3];
};

constexpr Officer kOfficers[] = {
    {"Zhang He", L"mods\\action\\weapon\\model\\W063_Choukou0.g1m", 60,
     {"Splendor", "Mystery", "Ostentation"}, {"Phoenix Talons", "Dragon's Claws", "White Tiger"}},
    {"Cao Pi", L"mods\\action\\weapon\\model\\W069_Souhi0.g1m", 66,
     {"Havoc", "Mayhem", "Chaos"}, {"Heaven's Blade", "Kingdom's Pride", "Leader of Men"}},
    {"Taishi Ci", L"mods\\action\\weapon\\model\\W072_Taishiji0.g1m", 69,
     {"Rage Trident", "Savage Trident", "Tsunami Trident"}, {"Wolf Slayer", "Tiger Slayer", "Apollyon"}},
    {"Ling Tong", L"mods\\action\\weapon\\model\\W084_Ryoutou0.g1m", 81,
     {"Flying Nimbus", "Rising Nimbus", "Lofting Nimbus"}, {"Cyclone", "Typhoon", "Hurricane"}},
    {"Ma Chao", L"mods\\action\\weapon\\model\\W093_Bachou0.g1m", 90,
     {"Ironhorse Glaive", "Dragonrun Glaive", "Warsteed Glaive"}, {"Ruination", "Storm Breaker", "Mountain Mover"}},
    {"Yue Ying", L"mods\\action\\weapon\\model\\W123_Getsuei0.g1m", 120,
     {"Emerald Dew", "Emerald Veil", "Emerald Mist"}, {"Jade Crescent", "Sapphire Crescent", "Opal Crescent"}},
};

bool Exists(const std::wstring& path) {
  const DWORD a = GetFileAttributesW(path.c_str());
  return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

// The current string of a slot, or nullptr if the slot is not readable text.
const char* SlotString(int row) {
  const char* s = *reinterpret_cast<const char* const*>(kNameTable + 4 * row);
  if (!s || IsBadStringPtrA(s, 64)) return nullptr;
  return s;
}

}  // namespace

void InstallPs2WeaponNames() {
  int applied = 0;
  for (const Officer& o : kOfficers) {
    if (!Exists(config::GameDir() + o.model)) continue;
    bool ok = true;
    for (int v = 0; v < 3 && ok; ++v) {
      const char* cur = SlotString(o.first_row + v);
      ok = cur && std::strcmp(cur, o.pc[v]) == 0;
    }
    if (!ok) {
      LOG("weapons: %s names left as is (table rows %d-%d are not the PC strings)", o.name, o.first_row,
          o.first_row + 2);
      continue;
    }
    for (int v = 0; v < 3; ++v)
      *reinterpret_cast<const char**>(kNameTable + 4 * (o.first_row + v)) = o.ps2[v];
    LOG("weapons: %s uses the PS2 weapon names (%s / %s / %s)", o.name, o.ps2[0], o.ps2[1], o.ps2[2]);
    ++applied;
  }
  if (!applied) LOG("weapons: no PS2 weapon models installed - PC weapon names kept");
}

}  // namespace dw6::game
