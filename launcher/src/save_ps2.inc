// SPDX-License-Identifier: GPL-2.0-or-later
// Progress from the PlayStation 2. Part of save_edit.cpp, inside its namespace. The two saves hold the same things in the same
// units (docs/formats/save.md, 4); only the lengths of the records differ, and the numbers of what only the PS2 has.
namespace {

namespace ps2 {
constexpr size_t kRecordsAt = 0x1320, kRecord = 0xB0;  // the first 0xA8 bytes are the record of the PC
constexpr size_t kBattlesAt = 0x2F50, kBattle = 0x1C, kRowsAt = 0x3634, kRow = 12, kHorsesAt = 0x3748;
constexpr int kOwnBattle = 50, kBattles = 63, kOwnRow = 17, kRows = 23;  // from kOwn... on: not in the PC game
}  // namespace ps2
constexpr size_t kKosAt = 0x9C;
constexpr size_t kBattlesAt = 0x2640, kBattle = 0x14, kStoryRowsAt = 0x29C4, kStoryRow = 4, kHorsesAt = 0x2A08, kHorse = 0x3C;
constexpr int kStockBattles = 45, kStockRows = 17, kHorses = 8;
// save_ps2.dat: 24 rows, then 64 battles. The PS2's own are one further on there.
constexpr size_t kSideRowsAt = 20, kSideBattlesAt = kSideRowsAt + 24 * kStoryRow;
constexpr uint32_t kTopScore = 99999, kTopKos = 9999, kTopTime = 324000, kTopAllKos = 99999999;

struct Horse {
  std::array<uint32_t, kHorse / 4> v{};
  bool There() const { return v[0] < 6; }
  bool King() const { return (v[9] >> 24) == 0x5A; }  // won in a challenge of the overhaul (king_horses.md)
  bool Same(const Horse& o) const { return v[0] == o.v[0] && v[1] == o.v[1] && v[2] == o.v[2]; }  // breed and both words of the name
};
Horse HorseAt(const std::string& s, size_t list, int i) {
  Horse h;
  std::memcpy(h.v.data(), s.data() + list + size_t(i) * kHorse, kHorse);
  return h;
}
void PutHorse(std::string& s, int i, const Horse& h) { std::memcpy(s.data() + kHorsesAt + size_t(i) * kHorse, h.v.data(), kHorse); }
bool GoodHorse(const Horse& h) {
  bool good = h.v[0] < 6 && h.v[1] < 32 && h.v[2] < 32 && h.v[3] < 4 && h.v[4] < 16 && h.v[5] < 36 && h.v[6] <= 5000 && h.v[7] >= 0x3C && h.v[7] <= 0x40 && h.v[8] <= 3 && h.v[9] < (1u << 11);
  for (size_t i = 10; i < 15; ++i) good &= h.v[i] <= 500;
  return good;
}

int Worth(int officer, const Weapon& w) { return AttackOf(officer, w) + 5 * CountAttributes(w) + (w.element != kNoElement ? 2 : 0); }
bool Plain(int officer, const Weapon& w) { return w == Weapon{RowOf(officer, 0), 0, kNoElement, 0}; }  // what everybody starts with

// The officer as the PS2 save has him, brought into the limits. false: this record makes no sense.
bool OfficerFromPs2(const std::string& s, const Tree& tree, int officer, Officer* o, uint32_t* title) {
  const size_t at = ps2::kRecordsAt + size_t(officer) * ps2::kRecord;
  const uint32_t level = Get(s, at + kLevelAt), equipped = Get(s, at + kEquippedAt);
  o->experience = Get(s, at + kExperienceAt);
  if (Get(s, at + kNumberAt) != uint32_t(officer) || level >= kTopLevel || o->experience > kTopExperience) return false;
  o->level = int(level) + 1;
  o->experience = std::max(o->experience, ExperienceFor(o->level));
  o->skills = SkillsFor(tree, officer, GetLong(s, at + kSkillsAt), o->level);
  if (std::popcount(o->skills) != int(level)) return false;
  *title = Get(s, at + kTitleAt);
  const uint32_t first = TitleFor(officer, o->level), many = o->level < kTopLevel ? kTitles[level] : 1;
  if (*title < first || *title >= first + many) *title = first;
  o->unlocked = Get(s, at + kOpenAt) != 0;
  o->equipped = -1;
  for (int i = 0; i < kSlots; ++i) {
    Weapon w = WeaponAt(s, at, i);
    if (w.row == kNoWeapon) break;
    w.attributes &= kKnownBits;  // nothing from outside may look like a mythic weapon
    w = MakeOrdinary(officer, w);
    if (KindOf(officer, w) != Kind::kOrdinary) continue;
    if (uint32_t(i) == equipped) o->equipped = int(o->weapons.size());
    o->weapons.push_back(w);
  }
  return true;
}

void BringOfficer(const std::string& from, const Tree& tree, int officer, const Officer& was, std::string* save, Ps2Gain* gain) {
  Officer o;
  uint32_t title = 0;
  if (was.state == State::kStrange || was.state == State::kNoRecord || !OfficerFromPs2(from, tree, officer, &o, &title)) return;
  const bool better = o.experience > was.experience && o.level >= was.level;
  if (was.state == State::kInBattle) {
    gain->busy += better || o.weapons.size() > 1;
    return;
  }
  const size_t at = kRecordsAt + size_t(officer) * kRecord;
  if (o.unlocked && !was.unlocked) (*save)[at + kOpenAt] = 1, ++gain->unlocked;
  const uint32_t kos = std::min(Get(from, ps2::kRecordsAt + size_t(officer) * ps2::kRecord + kKosAt), kTopAllKos);
  if (kos > Get(*save, at + kKosAt)) Put(*save, at + kKosAt, kos), gain->records = true;
  if (better) {
    std::memcpy(save->data() + at + kSkillsAt, &o.skills, sizeof o.skills);
    Put(*save, at + kLevelAt, uint32_t(o.level - 1)), Put(*save, at + kExperienceAt, o.experience), Put(*save, at + kTitleAt, title);
    gain->levels += o.level > was.level;
    gain->records = true;
  }
  // Weapons: each that is not there yet, the best first, while there is room. A plain start weapon makes room.
  std::vector<Weapon> list = was.weapons, had = was.weapons, news;
  for (const Weapon& w : o.weapons) {
    if (const auto same = std::find(had.begin(), had.end(), w); same != had.end()) had.erase(same);
    else if (!Plain(officer, w)) news.push_back(w);
  }
  std::stable_sort(news.begin(), news.end(), [&](const Weapon& a, const Weapon& b) { return Worth(officer, a) > Worth(officer, b); });
  int hand = was.equipped;
  const bool plain_hand = Plain(officer, list[size_t(hand)]);
  for (const Weapon& w : news) {
    const auto start = std::find_if(list.begin(), list.end(), [&](const Weapon& x) { return Plain(officer, x); });
    if (list.size() < size_t(kSlots)) list.push_back(w);
    else if (start != list.end()) *start = w;
    else {
      ++gain->weapons_left;
      continue;
    }
    ++gain->weapons;
  }
  if (plain_hand && o.equipped >= 0)
    if (const auto same = std::find(list.begin(), list.end(), o.weapons[size_t(o.equipped)]); same != list.end()) hand = int(same - list.begin());
  if (list == was.weapons && hand == was.equipped) return;
  for (int i = 0; i < kSlots; ++i) PutWeapon(*save, at, i, size_t(i) < list.size() ? list[size_t(i)] : Weapon{});
  Put(*save, at + kEquippedAt, uint32_t(hand));
}

// One battle: most points, most K.O.s, the best time, won, the three marks, open.
void BringBattle(const std::string& from, int n, std::string* to, size_t at, Ps2Gain* gain) {
  const size_t a = ps2::kBattlesAt + size_t(n) * ps2::kBattle;
  const auto most = [&](size_t off, uint32_t top) {
    const uint32_t v = Get(from, a + off);
    if (v <= top && v > Get(*to, at + off)) Put(*to, at + off, v), gain->records = true;
  };
  most(0, kTopScore), most(4, kTopKos);
  const uint32_t time = Get(from, a + 8);
  if (time && time < Get(*to, at + 8)) Put(*to, at + 8, time), gain->records = true;
  const auto mark = [&](size_t off, bool on) {
    if (!on || (*to)[at + off]) return false;
    (*to)[at + off] = 1;
    return true;
  };
  gain->battles += mark(12, Get(from, a + 12) != 0);
  const char ranks = char((*to)[at + 13] | (from[a + 16] & 7));
  if (ranks != (*to)[at + 13]) (*to)[at + 13] = ranks, gain->records = true;
  if (mark(16, Get(from, a + 20) != 0)) gain->records = true;
}
void BringRow(const std::string& from, int n, std::string* to, size_t at, Ps2Gain* gain) {
  const size_t a = ps2::kRowsAt + size_t(n) * ps2::kRow;
  if (Get(from, a) && !(*to)[at]) (*to)[at] = 1, gain->records = true;
  if (Get(from, a + 4) && !(*to)[at + 1]) (*to)[at + 1] = 1, ++gain->stories;
}

void BringHorses(const std::string& from, std::string* save, Ps2Gain* gain) {
  std::vector<Horse> news;
  for (int i = 0; i < kHorses; ++i)
    if (const Horse h = HorseAt(from, ps2::kHorsesAt, i); GoodHorse(h)) news.push_back(h);
  std::stable_sort(news.begin(), news.end(), [](const Horse& a, const Horse& b) { return a.v[6] > b.v[6]; });
  for (const Horse& h : news) {
    int free = -1, same = -1;
    for (int i = kHorses - 1; i >= 0; --i) {
      const Horse mine = HorseAt(*save, kHorsesAt, i);
      if (!mine.There()) free = i;
      else if (!mine.King() && mine.Same(h)) same = i;
    }
    if (same >= 0) {
      if (h.v[6] > HorseAt(*save, kHorsesAt, same).v[6]) PutHorse(*save, same, h), ++gain->horses;
    } else if (free >= 0) {
      PutHorse(*save, free, h), ++gain->horses;
    } else if (h.v[6] || h.v[0] != h.v[1] || h.v[0] != h.v[2]) {  // not one of the first three, never ridden: nobody misses those
      ++gain->horses_left;
    }
  }
}

}  // namespace

Ps2Plan PlanPs2(const Set& now, const Tree& tree, const std::string& from) {
  Ps2Plan p;
  p.after = now;
  if (!now.problem.empty()) return p.problem = now.problem, p;
  if (const auto v = ps2_card::VersionOf(from.data(), from.size()); v != ps2_card::Version::kEnglish && v != ps2_card::Version::kJapanese)
    return p.problem = "This is no save of Dynasty Warriors 6 for the PlayStation 2.", p;
  if (!tree.Has(kStock - 1)) return p.problem = "The skill trees were not found in the game folder, so the levels cannot be brought over.", p;
  std::string& save = p.after.file[kSave];
  for (int o = 0; o < kStock; ++o) BringOfficer(from, tree, o, now.officer[size_t(o)], &save, &p.gain);
  for (int n = 0; n < kStockBattles; ++n) BringBattle(from, n, &save, kBattlesAt + size_t(n) * kBattle, &p.gain);
  for (int n = 0; n < kStockRows; ++n) BringRow(from, n, &save, kStoryRowsAt + size_t(n) * kStoryRow, &p.gain);
  BringHorses(from, &save, &p.gain);
  // What the PC game does not have is kept by the PS2 content.
  if (now.there[kPs2]) {
    std::string& side = p.after.file[kPs2];
    for (int n = ps2::kOwnBattle; n < ps2::kBattles; ++n) {
      const size_t at = kSideBattlesAt + size_t(n + 1) * kBattle;
      if (!Get(side, at + 8)) Put(side, at + 8, kTopTime);  // a battle nobody has played has no time there
      BringBattle(from, n, &side, at, &p.gain);
      if (Get(side, at + 8) == kTopTime && !Get(now.file[kPs2], at + 8)) Put(side, at + 8, 0);
    }
    for (int n = ps2::kOwnRow; n < ps2::kRows; ++n) BringRow(from, n, &side, kSideRowsAt + size_t(n + 1) * kStoryRow, &p.gain);
    if (side != now.file[kPs2]) Put(side, kPs2Size - 4, OwnCrc(side));
  } else {
    for (int n = ps2::kOwnBattle; n < ps2::kBattles; ++n) p.gain.extra_left |= Get(from, ps2::kBattlesAt + size_t(n) * ps2::kBattle + 12) != 0;
  }
  Retie(now, &p.after);
  Understand(p.after);
  if (p.problem = p.after.problem; p.problem.empty())
    if (const std::string why = ForbiddenPs2(now, p.after); !why.empty()) p.problem = "This save cannot be brought over: " + why + ".";
  return p;
}

std::string ForbiddenPs2(const Set& before, const Set& after) {
  for (size_t i = 0; i < 5; ++i)
    if (after.there[i] != before.there[i] || after.file[i].size() != before.file[i].size()) return "a file has another size";
  if (after.file[kOutfits] != before.file[kOutfits]) return "the outfits were changed";
  const std::string &a = before.file[kSave], &b = after.file[kSave];
  const auto same = [&](size_t from, size_t to) { return !a.compare(from, to - from, b, from, to - from); };
  if (!same(0, kRecordsAt) || !same(kStoryRowsAt + kStockRows * kStoryRow, kHorsesAt) || !same(kHorsesAt + kHorses * kHorse, a.size())) return "something else in save.dat was changed";
  Set was = before, now = after;
  Understand(was), Understand(now);
  if (!was.problem.empty() || !now.problem.empty()) return "the saves are damaged";
  for (int o = 0; o < kStock; ++o) {
    const size_t at = PlaceOf(o).at;
    if (!a.compare(at, kRecord, b, at, kRecord)) continue;
    const Officer &x = was.officer[size_t(o)], &y = now.officer[size_t(o)];
    if (x.state == State::kStrange || x.state == State::kInBattle) return "an officer who must be left alone was changed";
    if (y.state == State::kStrange) return "an officer would be damaged";
    if (y.level < x.level || y.experience < x.experience || (x.unlocked && !y.unlocked)) return "an officer would lose something";
    if (std::popcount(y.skills) != y.level - 1 || y.experience < ExperienceFor(y.level)) return "the skills do not fit the level";
    if (Get(a, at + 0x8C) != Get(b, at + 0x8C)) return "an outfit was changed";
    std::vector<Weapon> old = x.weapons;
    for (const Weapon& w : y.weapons) {
      if (const auto it = std::find(old.begin(), old.end(), w); it != old.end()) old.erase(it);
      else if (KindOf(o, w) != Kind::kOrdinary) return "a weapon is not one the game can make";
    }
    if (std::any_of(old.begin(), old.end(), [&](const Weapon& w) { return !Plain(o, w); })) return "a weapon would be lost";
  }
  for (int i = 0; i < kHorses; ++i) {
    const Horse x = HorseAt(a, kHorsesAt, i), y = HorseAt(b, kHorsesAt, i);
    if (x.v == y.v) continue;
    if (!GoodHorse(y)) return "a horse is not one the game can have";
    if (x.There() && (x.King() || !x.Same(y) || y.v[6] < x.v[6])) return "a horse would be lost";
  }
  if (before.there[kPs2]) {
    const std::string &c = before.file[kPs2], &d = after.file[kPs2];
    if (c.compare(0, kSideRowsAt, d, 0, kSideRowsAt)) return "the progress of the PS2 officers would be damaged";
  }
  for (const int g : {kGuests, kGuests2}) {
    if (!before.there[size_t(g)]) continue;
    std::string x = before.file[size_t(g)];
    const std::string& y = after.file[size_t(g)];
    Put(x, kTieAt, Tied(before, g) ? Crc(b) : Get(x, kTieAt)), Put(x, kGuestSize - 4, OwnCrc(x));
    if (x != y && before.file[size_t(g)] != y) return "the added officers were changed";
    if (Tied(before, g) != Tied(after, g)) return "the added officers would not fit the save any more";
  }
  return {};
}

Outcome BringPs2(const Folders& folders, const Set& seen, const Tree& tree, const std::string& from, const std::function<bool()>& game_runs) {
  const auto no = [](std::string why) { return Outcome{false, false, std::move(why), {}}; };
  if (game_runs()) return no("The game is running. Close it first.");
  const Set now = Read(folders.saves);
  if (!now.problem.empty()) return no(now.problem);
  if (now.there != seen.there || now.file != seen.file) return no("Your saves have changed since they were shown here. Nothing was written: look at them again.");
  const Ps2Plan plan = PlanPs2(now, tree, from);
  if (!plan.problem.empty()) return no(plan.problem);
  return Commit(folders, now, plan.after, "before the PS2 save", game_runs);
}
