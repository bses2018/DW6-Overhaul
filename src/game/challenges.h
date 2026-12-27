// Personal stages: an officer who wins a certain battle under certain conditions gets the mythic weapon or a True king
// horse. The rules are the table of docs/re/challenges.md, made into challenge_table.inc by tools/challenge_table.py.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace dw6::game {

constexpr uint32_t kNever = UINT32_MAX;
constexpr int kBattleOfficers = 36;   // places for officers in a scenario; 0 and 1 are the players' own
constexpr int kMaxRivals = 6;

struct StageResult {
  uint32_t scenario;    // the side is part of the number
  uint32_t mode;        // 2 Musou, 3 Free
  uint32_t difficulty;  // 3 Master, 4 Chaos
  uint32_t players;
  uint32_t officer[2];
  uint32_t kos[2];
  uint32_t targets;     // bits; 7 = all three met
  uint32_t ticks;       // 60 per second
  uint32_t life[2];     // the lowest in this battle, in percent
  uint32_t beaten[2][kBattleOfficers];   // when this player defeated that officer, in ticks; kNever: not at all
  uint32_t again[2][kBattleOfficers];    // the same for an officer who had been defeated before and came back
};

StageResult ReadStageResult(const uint8_t* results);

struct Rival {
  const char* name;
  int place;            // in the scenario of the rule
  uint32_t minutes;     // from the start of the battle; 0: any time
  uint32_t returns;     // number of the script's event that brings this officer back: only the defeat after it counts; 0: any
};

// One stage. Several rules may give the same reward: whichever is met first.
struct Challenge {
  int horse;            // number of the True horse; 0: the officer's mythic weapon, as strong as the difficulty gives it
  int officer;
  int scenario;
  uint32_t difficulty;  // this one or a harder one
  uint32_t kos;         // by the player with this officer; 0: any
  uint32_t minutes;     // for the whole battle; 0: any
  bool targets;         // all three
  uint32_t life;        // never below, in percent; 0: any
  Rival rivals[kMaxRivals];   // to be defeated by the player with this officer; name null: none
  uint32_t returns_end; // the event after which nobody comes back any more who has not begun to; 0: none
  const char* hint;     // for the player, with the conditions; null: none
  const char* name;     // of the officer
  const char* stage;
};

// Which rules there are, for the menu. Conditions: one per line.
size_t ChallengeCount();
const Challenge& ChallengeAt(size_t n);
std::string Conditions(const Challenge& rule);

// Whether the player with the rule's officer has met it. Not met: *missing is the first condition that failed, in words
// for the player.
bool Judge(const Challenge& rule, const StageResult& result, uint32_t player, std::string* missing);

// Other rules than those of the table: for the tests.
void UseChallenges(const Challenge* rules, size_t count);

}  // namespace dw6::game
