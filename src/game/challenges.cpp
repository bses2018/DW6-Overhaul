// The end of a won battle: the place where challenges are judged and their rewards go into the game's own drop lists.
//
// FUN_0040cac0 calls FUN_0042cb20 at 0x40CB74 with the results (flow + 0x1D4) in eax. It gets there only after a win,
// in Musou and Free Mode, not in Challenge Mode. FUN_0042cb20 fills the K.O.s, the targets and the drops; the results
// screens read them afterwards. A resumed battle passes here too, with its K.O.s, targets and time restored. A lost
// battle and one that was left never come here, so they cannot bring a reward.
//
// The rewards are in the save, and only there: whoever still has the horse, or a weapon at least as strong as the
// difficulty gives, gets no second one. Whoever gave it away can win it again, with other attributes.
//
// During the battle ChallengesFrame looks at the players once a frame, for what the results do not hold: the lowest life
// (condition 90, FUN_0053bed0) and when a player defeated an officer, with the last hit. It changes nothing in the game.
//   The mask at player + 0 (condition 60 of the event scripts) says who was defeated by the player at least once.
//   An officer comes back in two ways. The script's (actions 200, 210) makes the unit new, with all flags at 0 and no
//   killer: a player who then defeats the officer gets the bit, whoever was first. The other one (FUN_00525d00, by
//   chance) leaves flag 0x10 and gives the unit to another leader: the bit is not set for that one.
//   For a second defeat the mask says too little. There unit + 0xC8, the place of the killer, is read after the return.
#include "game/challenges.h"

#include <windows.h>

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <iterator>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/king_horses.h"
#include "game/mythic_weapons.h"
#include "gfx/overlay.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kResultsCall = 0x0040CB74;   // E8: call FUN_0042cb20
constexpr uintptr_t kMakeResults = 0x0042CB20;   // eax = results
constexpr uintptr_t kFlow = 0x00775018;          // FUN_00404110
constexpr uintptr_t kBattleState = 0x0075C4DC;
constexpr uintptr_t kPlayerStats = 0x0075C434;   // two of 0xF8: +0 officers defeated, 64 bits, +0x98 own place, +0xB0 K.O.s
constexpr uintptr_t kBattleUnits = 0x0075C430;   // + 0x2A0: officers of 0xF8; + 0x5020: squads of 0x268
constexpr uintptr_t kEvents = 0x0075C4F0;        // + 0x1984: a bit per event of the script that has run
constexpr uint32_t kUnitFlags = 0x5C, kUnitKiller = 0xC8;
constexpr uint32_t kNotThere = 1, kBeaten = 2, kGone = 4, kNewLeader = 0x10;
constexpr uint32_t kNoWeapon = 174;

constexpr uint8_t kSigCall[] = {0x05, 0xD4, 0x01, 0x00, 0x00, 0xE8, 0xA7, 0xFF, 0x01, 0x00};   // add eax, 0x1D4 first
constexpr uint8_t kSigMake[] = {0x57, 0x8B, 0xF8, 0xE8, 0xB8, 0xFD, 0xFF, 0xFF};

constexpr Challenge kTable[] = {
#include "game/challenge_table.inc"
};
const Challenge* g_rules = kTable;
size_t g_count = std::size(kTable);
bool g_installed = false;   // without the hook of a won battle nothing is announced

constexpr const char* kDifficulties[] = {"Easy", "Normal", "Hard", "Master", "Chaos"};

uint32_t At(const uint8_t* p, uint32_t off) { return *reinterpret_cast<const uint32_t*>(p + off); }
const uint8_t* Object(uintptr_t pointer) { return *reinterpret_cast<const uint8_t* const*>(pointer); }

// --- the battle that runs ---------------------------------------------------------------------------------------------
struct Watch {
  bool on = false;                 // the values below belong to the battle that runs or has just been won
  uint32_t ticks = 0;
  uint32_t life[2] = {kNever, kNever};   // the lowest, 0-1000
  uint32_t beaten[2][kBattleOfficers], again[2][kBattleOfficers];
  bool seen = false;                       // the script's events have been looked at
  bool back[kBattleOfficers] = {};         // came back by the script
  uint32_t returns_end = kNever;           // when the rule's returns_end was first seen
  enum Told : uint8_t { kNothing, kOpen, kLost, kNotHere } told[std::size(kTable) + 8] = {};
};
Watch g_watch;
constexpr uint32_t kReturnTakes = 5 * 60;  // ticks from returns_end until everybody is there who comes back

const uint8_t* Officer(uint32_t place) { return Object(kBattleUnits) + 0x2A0 + place * 0xF8; }

// As FUN_0053bed0: life of the officer's first squad, 0-1000. 0: not known; a player at 0 has lost the battle.
uint32_t Life(uint32_t player) {
  const uint8_t* units = Object(kBattleUnits);
  const uint8_t* stats = Object(kPlayerStats);
  if (!units || !stats) return 0;
  const uint32_t place = At(stats, player * 0xF8 + 0x98);
  if (place >= 80) return 0;
  const uint8_t* officer = Officer(place);
  const uint32_t flags = officer[kUnitFlags];
  if (flags & (kBeaten | kNewLeader)) return 0;
  if (flags & kNotThere) return 1000;
  const uint32_t first = At(officer, 0x4C);
  const auto* squads = *reinterpret_cast<const uint16_t* const*>(officer + 0xE8);
  if (!squads || first >= At(officer, 0xF0)) return 0;
  const uint32_t squad = squads[first];
  return squad < 300 ? At(units, 0x5020 + squad * 0x268 + 0x38) : 0;
}

bool Defeated(uint32_t player, uint32_t place) {
  const uint8_t* stats = Object(kPlayerStats);
  return stats && At(stats, player * 0xF8 + place / 32 * 4) >> place % 32 & 1;
}

bool EventRan(uint32_t n) {
  const uint8_t* events = Object(kEvents);
  return events && At(events, 0x1984 + n / 32 * 4) >> n % 32 & 1;
}

// The place of whoever gave this officer the last hit, if the officer is defeated now; -1: not defeated.
int Killer(uint32_t place) {
  const uint8_t* officer = Officer(place);
  return officer[kUnitFlags] & kBeaten ? static_cast<int>(At(officer, kUnitKiller)) : -1;
}

// A battle that is resumed starts here with officers defeated already: they count as defeated now, too late rather than
// too early. The first frames may still show the battle before: a defeat counts only as long as the game's mask has it, and
// life from the second second on.
void LookAtBattle(uint32_t ticks, uint32_t players, bool life) {
  if (!g_watch.on || ticks < g_watch.ticks) {
    g_watch = {};
    g_watch.on = true;
    std::fill_n(g_watch.beaten[0], 2 * kBattleOfficers, kNever);
    std::fill_n(g_watch.again[0], 2 * kBattleOfficers, kNever);
  }
  g_watch.ticks = ticks;
  for (uint32_t i = 0; i < players && i < 2; ++i) {
    if (life && ticks < 60) g_watch.life[i] = kNever;
    if (const uint32_t now = life ? Life(i) : 0; now) g_watch.life[i] = std::min(g_watch.life[i], now);
    for (uint32_t place = 2; place < kBattleOfficers; ++place) {
      uint32_t& at = g_watch.beaten[i][place];
      if (!Defeated(i, place)) at = kNever;
      else if (at == kNever) at = ticks;
    }
  }
}

// The second defeats that a rule asks for. An event has run some frames before its officer stands on the field, and until
// then the unit shows the first defeat: it counts as back only once it was seen there. In a resumed battle that was
// before, if the event had run then.
void LookAtReturns(const Challenge& rule, uint32_t player) {
  const uint8_t* stats = Object(kPlayerStats);
  if (!rule.returns_end || !stats || !Object(kBattleUnits) || !Object(kEvents)) return;   // another rule of the same battle
  if (!EventRan(rule.returns_end)) g_watch.returns_end = kNever;
  else if (g_watch.returns_end == kNever) g_watch.returns_end = g_watch.ticks;
  for (const Rival& rival : rule.rivals) {
    if (!rival.name) break;
    if (!rival.returns) continue;
    bool& back = g_watch.back[rival.place];
    const uint32_t flags = Officer(rival.place)[kUnitFlags];
    if (flags & kNewLeader) continue;
    const bool there = !(flags & (kNotThere | kBeaten | kGone));
    back = EventRan(rival.returns) && (back || there || !g_watch.seen);
    uint32_t& at = g_watch.again[player][rival.place];
    if (!back || there) at = kNever;
    else if (at == kNever && Killer(rival.place) == static_cast<int>(At(stats, player * 0xF8 + 0x98))) at = g_watch.ticks;
  }
}

// [Tests] test_true_horse = 1-9: any won battle brings that True horse, once: not while the player owns it.
void TestHorse(uint8_t* results) {
  const int number = static_cast<int>(config::Get().test_true_horse);
  if (number < 1 || number > kTrueHorses) return;
  if (OwnedTrueHorse(number) >= kChaosHorse) {
    LOG("test_true_horse: %s is owned already, none added", TrueHorseName(number));
    return;
  }
  const uint32_t seed = static_cast<uint32_t>(GetTickCount64());
  if (!AddHorse(results, MakeTrueHorse(number, seed))) return;
  LOG("test_true_horse: %s added to the horses of this battle", TrueHorseName(number));
  overlay::Toast("%s has joined you.\nIt is on the results screen, with your new horses.", TrueHorseName(number));
}

// [Tests] test_mythic_weapon = 1: any won battle brings each player's officer the mythic weapon of Chaos, once.
void TestWeapon(uint8_t* results, const StageResult& r) {
  if (!config::Get().test_mythic_weapon) return;
  for (uint32_t i = 0; i < r.players && i < 2; ++i) {
    const int officer = static_cast<int>(r.officer[i]);
    const char* name = MythicWeaponName(officer);
    if (OwnedMythicAttack(officer) >= kChaosWeapon.attack) {
      LOG("test_mythic_weapon: %s is owned already, none added", name);
      continue;
    }
    if (!AddWeapon(results, i, MakeMythicWeapon(officer, static_cast<uint32_t>(GetTickCount64()) + i))) continue;
    LOG("test_mythic_weapon: %s added to the weapons of player %u", name, i + 1);
    overlay::Toast("The mythic weapon %s is yours.\nIt is on the results screen, with your new weapons.", name);
  }
}

bool HasHorse(const uint8_t* results, int number, uint32_t stat) {
  if (OwnedTrueHorse(number) >= stat) return true;
  const auto* drops = reinterpret_cast<const HorseRecord*>(results + 0x148);
  for (int i = 0; i < 4 && drops[i].breed < 6; ++i)
    if (TrueHorseNumber(drops[i]) == number && TrueHorseStat(drops[i]) >= stat) return true;
  return false;
}

// The rows of added officers are behind "no weapon".
bool HasWeapon(const uint8_t* results, uint32_t player, int officer, uint32_t attack) {
  if (OwnedMythicAttack(officer) >= attack) return true;
  const auto* drops = reinterpret_cast<const WeaponRecord*>(results + 0x68 + player * 0x70);
  for (int i = 0; i < 7 && drops[i].row != kNoWeapon; ++i)
    if (MythicAttack(drops[i]) >= attack) return true;
  return false;
}

// Which horse and which weapon this difficulty gives.
uint32_t HorseStat(uint32_t difficulty) { return difficulty >= 4 ? kChaosHorse : kMasterHorse; }
const MythicStrength& Strength(uint32_t difficulty) { return difficulty >= 4 ? kChaosWeapon : kMasterWeapon; }

const char* RewardName(const Challenge& rule) {
  return rule.horse ? TrueHorseName(rule.horse) : MythicWeaponName(rule.officer);
}

std::string Text(const char* format, ...) {
  char text[512];
  va_list args;
  va_start(args, format);
  std::vsnprintf(text, sizeof text, format, args);
  va_end(args);
  return text;
}

void Line(std::string& to, const std::string& line) {
  if (!to.empty()) to += '\n';
  to += line;
}

std::string Thousands(uint32_t n) { return n < 1000 ? Text("%u", n) : Text("%u,%03u", n / 1000, n % 1000); }

// "A, B and C", three to a line.
std::string Names(const std::vector<const char*>& names) {
  std::string all;
  for (size_t i = 0; i < names.size(); ++i) {
    if (i) all += i + 1 == names.size() ? " and" : ",";
    if (i) all += i % 3 ? ' ' : '\n';
    all += names[i];
  }
  return all;
}

std::string WeaponText(const MythicStrength& s) { return Text("attack %u, %s attributes", s.attack, s.attributes == 8 ? "eight" : "seven"); }

std::string HorseText(uint32_t stat) { return Text("%u in every stat", stat); }

// What the start of a battle says about the reward.
std::string RewardText(const Challenge& rule, uint32_t difficulty) {
  const std::string name = RewardName(rule);
  if (rule.horse) {
    const uint32_t stat = HorseStat(difficulty);
    std::string text = "Challenge: " + name + "\n" + HorseText(stat);
    if (stat < kChaosHorse) Line(text, "On Chaos you get the stronger one: " + HorseText(kChaosHorse));
    else if (OwnedTrueHorse(rule.horse)) Line(text, "It is stronger than the one you have");
    return text;
  }
  const MythicStrength& s = Strength(difficulty);
  std::string text = "Challenge: " + name + "\n" + WeaponText(s);
  if (s.attack < kChaosWeapon.attack) Line(text, "On Chaos you get the stronger one: " + WeaponText(kChaosWeapon));
  else if (OwnedMythicAttack(rule.officer)) Line(text, "It is stronger than the one you have");
  return text;
}

// What can no longer be made good in the battle that runs: empty as long as the rule can still be met. Only an officer
// whom somebody else defeated may come back and open it again.
std::string Lost(const Challenge& rule, const StageResult& r, uint32_t player) {
  if (rule.minutes && r.ticks > rule.minutes * 3600) return Text("more than %u minutes", rule.minutes);
  if (rule.life && r.life[player] < rule.life) return Text("life below %u %%", rule.life);
  for (const Rival& rival : rule.rivals) {
    if (!rival.name) break;
    const uint32_t at = (rival.returns ? r.again : r.beaten)[player][rival.place];
    if (at != kNever && !(rival.minutes && at > rival.minutes * 3600)) continue;
    if (rival.minutes && r.ticks > rival.minutes * 3600) return Text("%s not defeated within %u minutes", rival.name, rival.minutes);
    if (rival.returns && !g_watch.back[rival.place]) {
      if (g_watch.returns_end != kNever && r.ticks > g_watch.returns_end + kReturnTakes)
        return Text("%s will not come back", rival.name);
      continue;
    }
    if (Officer(rival.place)[kUnitFlags] & (kBeaten | kNewLeader))
      return Text(rival.returns ? "somebody else defeated %s the second time" : "somebody else defeated %s", rival.name);
  }
  return {};
}

// The rules of both players' officers for this battle: f(rule, its number, player).
template <typename F>
void EachRule(const StageResult& r, F f) {
  for (size_t n = 0; n < g_count; ++n)
    for (uint32_t i = 0; i < r.players && i < 2; ++i)
      if (g_rules[n].officer == static_cast<int>(r.officer[i]) && g_rules[n].scenario == static_cast<int>(r.scenario)) f(g_rules[n], n, i);
}

// One message for all of them: the corner of the screen holds one.
void JudgeRules(uint8_t* results, const StageResult& r) {
  if (!config::Get().challenges) return;
  std::string won, missed;
  EachRule(r, [&](const Challenge& rule, size_t, uint32_t i) {
    const char* name = RewardName(rule);
    if (!*name) return;
    const MythicStrength& strength = Strength(r.difficulty);
    if (rule.horse ? HasHorse(results, rule.horse, HorseStat(r.difficulty)) : HasWeapon(results, i, rule.officer, strength.attack)) {
      LOG("challenges: %s, player %u: owned already", name, i + 1);
      return;
    }
    std::string missing;
    if (!Judge(rule, r, i, &missing)) {
      LOG("challenges: %s, player %u: not won, %s", name, i + 1, missing.c_str());
      if (r.difficulty >= rule.difficulty) Line(missed, std::string(name) + " not won: " + missing);
      return;
    }
    const uint32_t seed = static_cast<uint32_t>(GetTickCount64()) + i;
    if (!(rule.horse ? AddHorse(results, MakeTrueHorse(rule.horse, seed, HorseStat(r.difficulty))) : AddWeapon(results, i, MakeMythicWeapon(rule.officer, seed, strength)))) {
      LOG("challenges: %s, player %u: won, but it could not be added to the results", name, i + 1);
      return;
    }
    LOG("challenges: %s, player %u: won", name, i + 1);
    Line(won, Text("Challenge won: %s", name) + ", " + (rule.horse ? HorseText(HorseStat(r.difficulty)) : WeaponText(strength)));
  });
  if (!won.empty()) Line(won, "The results screen shows it with your new weapons and horses.");
  if (!missed.empty()) Line(won, missed);
  if (!won.empty()) overlay::Toast("%s", won.c_str());
}

// What the running battle and the finished one have in common.
StageResult ReadBattle() {
  const auto* flow = reinterpret_cast<const uint8_t*>(kFlow);
  const uint8_t* battle = Object(kBattleState);
  const uint8_t* stats = Object(kPlayerStats);
  StageResult r = {};
  r.scenario = At(flow, 0x6B0);
  r.mode = At(flow, 0x694);
  r.difficulty = battle ? At(battle, 0x18) : 0;
  r.players = stats ? At(stats, 0x1F0) : 1;
  r.ticks = battle ? At(battle, 0x20) : 0;
  for (uint32_t i = 0; i < 2; ++i) {
    r.officer[i] = At(flow, 0x69C + i * 4);
    r.life[i] = g_watch.on && g_watch.life[i] != kNever ? g_watch.life[i] / 10 : 0;
    for (int place = 0; place < kBattleOfficers; ++place) {
      r.beaten[i][place] = g_watch.on ? g_watch.beaten[i][place] : kNever;
      r.again[i][place] = g_watch.on ? g_watch.again[i][place] : kNever;
    }
  }
  return r;
}

void __cdecl OnStageWon(uint8_t* results) {
  // The last hit may be younger than the last frame. The players' values are still there; the units and the script are, or
  // their pointers are null (FUN_0040a170).
  if (g_watch.on) {
    const StageResult now = ReadBattle();
    LookAtBattle(now.ticks, now.players, false);
    EachRule(now, [](const Challenge& rule, size_t, uint32_t i) { LookAtReturns(rule, i); });
  }
  const StageResult r = ReadStageResult(results);
  LOG("battle won: scenario %u, mode %u, difficulty %u, officer %u%s, %u K.O.s, targets %u%u%u, %u:%02u", r.scenario, r.mode,
      r.difficulty, r.officer[0], r.players > 1 ? " and a second player" : "", r.kos[0], r.targets & 1, r.targets >> 1 & 1,
      r.targets >> 2 & 1, r.ticks / 3600, r.ticks / 60 % 60);
  TestHorse(results);
  TestWeapon(results, r);
  JudgeRules(results, r);
}

__declspec(naked) void ResultsHook() {
  __asm {
    push eax
    mov ecx, kMakeResults
    call ecx
    call OnStageWon
    add esp, 4
    ret
  }
}

}  // namespace

StageResult ReadStageResult(const uint8_t* results) {
  StageResult r = ReadBattle();
  for (uint32_t i = 0; i < 2; ++i) r.kos[i] = i < r.players ? At(results, i * 0x34) : 0;
  r.targets = At(results, 0x0C);
  r.ticks = At(results, 0x1C);
  return r;
}

void ChallengesFrame(int battle_screen) {
  static bool left = true;
  if (battle_screen != 0) {
    left |= battle_screen < 0;
    return;
  }
  if (!g_installed || !config::Get().challenges || !Object(kBattleState) || !Object(kPlayerStats) || !Object(kBattleUnits)) return;
  if (left) g_watch.on = left = false;
  const bool starts = !g_watch.on;
  const uint32_t before = g_watch.ticks;
  StageResult r = ReadBattle();
  LookAtBattle(r.ticks, r.players, true);
  if (r.mode != 2 && r.mode != 3) return;
  EachRule(r, [](const Challenge& rule, size_t, uint32_t i) { LookAtReturns(rule, i); });
  g_watch.seen = true;
  r = ReadBattle();
  std::string message;
  EachRule(r, [&](const Challenge& rule, size_t n, uint32_t i) {
    if (n >= std::size(g_watch.told) || g_watch.told[n] == Watch::kNotHere) return;
    auto& told = g_watch.told[n];
    const char* name = RewardName(rule);
    if (told == Watch::kNothing) {
      told = Watch::kNotHere;
      if (!*name) return LOG("challenges: officer %d has no mythic weapon here, the files are missing", rule.officer);
      if (r.difficulty < rule.difficulty) return LOG("challenges: %s, player %u: only on %s", name, i + 1, kDifficulties[rule.difficulty]);
      if (rule.horse ? OwnedTrueHorse(rule.horse) >= HorseStat(r.difficulty) : OwnedMythicAttack(rule.officer) >= Strength(r.difficulty).attack) {
        LOG("challenges: %s, player %u: owned already", name, i + 1);
        if (const uint32_t stat = rule.horse ? OwnedTrueHorse(rule.horse) : 0; stat && stat < kChaosHorse)
          Line(message, Text("You have the %s with %s.\nOn Chaos you can win the stronger one here: ", name, HorseText(stat).c_str()) + HorseText(kChaosHorse));
        if (!rule.horse && OwnedMythicAttack(rule.officer) < kChaosWeapon.attack)
          Line(message, Text("You have the %s with attack %u.\nOn Chaos you can win the stronger one here:\n", name, OwnedMythicAttack(rule.officer)) + WeaponText(kChaosWeapon));
        return;
      }
      told = Watch::kOpen;
      LOG("challenges: %s, player %u: can be won in this battle", name, i + 1);
      Line(message, RewardText(rule, r.difficulty));
      Line(message, Conditions(rule));
    }
    for (const Rival& rival : rule.rivals) {
      if (!rival.name) break;
      if (starts || (rival.returns ? r.again : r.beaten)[i][rival.place] != r.ticks || r.ticks == before) continue;
      LOG("challenges: player %u defeated %s%s at %u:%02u", i + 1, rival.name, rival.returns ? " the second time" : "",
          r.ticks / 3600, r.ticks / 60 % 60);
    }
    const std::string lost = Lost(rule, r, i);
    if (lost.empty() == (told == Watch::kOpen)) return;
    told = lost.empty() ? Watch::kOpen : Watch::kLost;
    LOG("challenges: %s, player %u: %s at %u:%02u%s%s", name, i + 1, lost.empty() ? "open again" : "lost", r.ticks / 3600,
        r.ticks / 60 % 60, lost.empty() ? "" : ", ", lost.c_str());
    if (lost.empty()) Line(message, Text("%s can be won again:\nwhoever somebody else had defeated is back", name));
    else Line(message, Text("%s can no longer be won:\n%s", name, lost.c_str()));
  });
  if (!message.empty()) overlay::Toast("%s", message.c_str());
}

std::string Conditions(const Challenge& rule) {
  std::string all;
  if (rule.kos) Line(all, Thousands(rule.kos) + " K.O.s");
  if (rule.targets) Line(all, "All three targets");
  if (rule.minutes) Line(all, Text("Win within %u minutes", rule.minutes));
  if (rule.life) Line(all, Text("Never below %u %% of your life", rule.life));
  std::vector<const char*> once, again;
  for (const Rival& rival : rule.rivals) {
    if (!rival.name) break;
    if (rival.minutes) Line(all, Text("Defeat %s yourself within %u minutes", rival.name, rival.minutes));
    else (rival.returns ? again : once).push_back(rival.name);
  }
  if (!once.empty()) Line(all, "Defeat " + Names(once) + " yourself");
  if (!again.empty()) Line(all, "Defeat these yourself after they have come back:\n" + Names(again));
  if (rule.hint) Line(all, rule.hint);
  return all;
}

size_t ChallengeCount() { return g_count; }
const Challenge& ChallengeAt(size_t n) { return g_rules[n]; }

bool Judge(const Challenge& rule, const StageResult& r, uint32_t player, std::string* missing) {
  const auto fail = [missing](std::string why) { return *missing = std::move(why), false; };
  if (player >= r.players || player > 1 || rule.officer != static_cast<int>(r.officer[player])) return fail("another officer");
  if (rule.scenario != static_cast<int>(r.scenario)) return fail("another battle");
  if (r.difficulty < rule.difficulty) return fail(Text("only on %s", kDifficulties[rule.difficulty]) + (rule.difficulty < 4 ? " or harder" : ""));
  if (r.kos[player] < rule.kos) return fail(Thousands(r.kos[player]) + " of " + Thousands(rule.kos) + " K.O.s");
  if (rule.minutes && r.ticks > rule.minutes * 3600)
    return fail(Text("%u:%02u instead of %u minutes", r.ticks / 3600, r.ticks / 60 % 60, rule.minutes));
  if (rule.targets && (r.targets & 7) != 7) return fail("not all three targets met");
  if (r.life[player] < rule.life) return fail(Text("life was at %u %%, below %u %%", r.life[player], rule.life));
  for (const Rival& rival : rule.rivals) {
    if (!rival.name) break;
    const uint32_t at = (rival.returns ? r.again : r.beaten)[player][rival.place];
    if (at == kNever) return fail(Text(rival.returns ? "%s not defeated by you the second time" : "%s not defeated by you", rival.name));
    if (rival.minutes && at > rival.minutes * 3600)
      return fail(Text("%s defeated at %u:%02u instead of %u minutes", rival.name, at / 3600, at / 60 % 60, rival.minutes));
  }
  return true;
}

void UseChallenges(const Challenge* rules, size_t count) {
  g_rules = rules;
  g_count = count;
}

void InstallChallenges() {
  if (!hooks::Matches(kResultsCall - 5, kSigCall, sizeof kSigCall) || !hooks::Matches(kMakeResults, kSigMake, sizeof kSigMake)) {
    LOG("challenges: the results code is not the expected one, not installed");
    return;
  }
  hooks::WriteValue<uint32_t>(kResultsCall + 1, reinterpret_cast<uint32_t>(&ResultsHook) - (kResultsCall + 5));
  g_installed = true;
  LOG("challenges: installed");
}

}  // namespace dw6::game
