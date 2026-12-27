// SPDX-License-Identifier: GPL-2.0-or-later
// The save editor without its page: reads the save set, changes levels and ordinary weapons, writes the set back.
// What the files hold is in docs/formats/save.md. Everything the player must not get here (mythic weapons, king horses,
// values the game itself cannot make) is refused by Save(), whatever the page asks for.
#pragma once
#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "core.h"

namespace save_edit {

constexpr int kStock = 41, kOfficers = 51;  // the officers of the game, and with the added ones
constexpr int kSlots = 8, kTopLevel = 50;
constexpr uint32_t kNoWeapon = 0xAE, kNoElement = 3, kMysticSeal = 2;  // Mystic Seal as a bit of Weapon::attributes
constexpr int kBaseAttack[3] = {60, 64, 56};  // Standard, Strength, Skill
// The game counts and shows an attack of at most 100. A drop (FUN_0042bb50) has up to 36 on top of the base, so 96, 100 and
// 92; the author wants 100 for every kind. The attributes are as many as a drop can have.
constexpr int kMostAttack = 100;
constexpr uint32_t MostBonus(int rank) { return uint32_t(kMostAttack - kBaseAttack[rank]); }
constexpr int kMostAttributes = 5, kAttributes = 10;

struct Weapon {
  uint32_t row = kNoWeapon, bonus = 0, element = kNoElement, attributes = 0;
  bool operator==(const Weapon&) const = default;
};
enum class Kind {
  kNone,
  kOrdinary,  // inside the limits above
  kBeyond,    // an ordinary weapon with more than that, from another editor: stays, goes, or is made ordinary
  kPrize,     // a mythic weapon
  kUnknown,   // nothing this program knows
};
uint32_t RowOf(int officer, int rank);           // rank: 0 Standard, 1 Strength, 2 Skill
int RankOf(int officer, const Weapon& weapon);   // -1: not one of this officer's
Kind KindOf(int officer, const Weapon& weapon);
int CountAttributes(const Weapon& weapon);
int AttackOf(int officer, const Weapon& weapon);  // as the game shows it
Weapon MakeOrdinary(int officer, Weapon weapon);  // only for kBeyond: cut to what the game can make

enum class State {
  kOpen,
  kNoRecord,  // the side file is not there yet
  kLocked,    // not unlocked in the game
  kInBattle,  // in the battle that was interrupted: its copy of the officer would come back over ours
  kStrange,   // a record that does not look as it should
};
struct Officer {
  State state = State::kNoRecord;
  int level = 1;
  uint32_t experience = 0;
  uint64_t skills = 0;
  std::vector<Weapon> weapons;
  int equipped = 0;
  bool unlocked = false;  // as the file says; an added officer can be there without it
};

// The save set as it is on disk. Nothing in it can be changed from outside but through Save().
struct Set {
  std::array<std::string, 5> file;  // as kSaveFiles
  std::array<bool, 5> there{};
  std::string problem;  // not empty: it is not touched, and why
  std::array<Officer, kOfficers> officer;
};
Set Read(const fs::path& folder);

// The skill tree of each officer: 49 nodes of 8 bytes.
struct Tree {
  std::string nodes;
  bool Has(int officer) const;
};
// The skills after a change of the level: as many as the level gives, added in the order in which the game's own cursor
// offers them, taken away so that the rest still hangs together. `level` counts from 1.
uint64_t SkillsFor(const Tree& tree, int officer, uint64_t had, int level);
uint32_t ExperienceFor(int level);  // the least that the level needs

// What only the player's game folder knows.
struct GameFiles {
  Tree tree;
  std::array<std::array<std::string, 4>, kOfficers> names;  // of the weapons: Standard, Strength, Skill, mythic
  std::string problem;
};
GameFiles ReadGame(const fs::path& game, const Ini& ini);
const char* KeyOf(int officer);  // as in dw6overhaul.ini and the catalogue

struct Change {
  int officer = 0;
  int level = 0;  // 0: as it is
  bool change_weapons = false;
  std::vector<Weapon> weapons;  // all of them, in their order; prizes must be among them as they were
  int equipped = 0;
};
struct Outcome {
  bool ok = false, changed = false;
  std::string message;
  fs::path backup;
};
// The only way into the files. `seen` is what the player was shown: if the disk has something else by now, nothing happens.
// `game_runs` is asked before anything is done and once more before the files take their places.
Outcome Save(const Folders& folders, const Set& seen, const Tree& tree, const std::vector<Change>& changes, const std::function<bool()>& game_runs);

// Compares two sets byte by byte and says what about the second one must not be: empty, if it differs from the first only in
// what this editor may change and only by values it may give. Save() asks it before it writes; it changes nothing itself.
std::string Forbidden(const Set& before, const Set& after);

// ---- progress from the PlayStation 2 --------------------------------------------------------------------------------------
// A save of the PS2 game (found by ps2_card.h) comes on top of the save here, and nothing here gets worse: of each officer the
// higher level counts, weapons and horses are added where there is room, and what was cleared or unlocked in one is so here.
// Doing it twice changes nothing more.
struct Ps2Gain {
  int unlocked = 0, levels = 0, weapons = 0, horses = 0, stories = 0, battles = 0;
  int weapons_left = 0, horses_left = 0;  // no room
  int busy = 0;                           // officers who are in an interrupted battle here
  bool extra_left = false;                // stories only the PS2 has, and save_ps2.dat is not there to take them
  bool records = false;                   // best scores, best times, K.O.s
};
struct Ps2Plan {
  std::string problem;
  Ps2Gain gain;
  Set after;
};
Ps2Plan PlanPs2(const Set& now, const Tree& tree, const std::string& ps2);
Outcome BringPs2(const Folders& folders, const Set& seen, const Tree& tree, const std::string& ps2, const std::function<bool()>& game_runs);
// The counterpart of Forbidden(): what bringing it over must never do, whatever the file from the PS2 says.
std::string ForbiddenPs2(const Set& before, const Set& after);

}  // namespace save_edit
