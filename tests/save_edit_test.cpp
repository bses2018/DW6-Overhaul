// SPDX-License-Identifier: GPL-2.0-or-later
// Test of the save editor (launcher/src/save_edit.cpp) without a window, on copies of real save sets.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /DWIN32_LEAN_AND_MEAN /D_CRT_SECURE_NO_WARNINGS /I launcher\src
//      tests\save_edit_test.cpp launcher\src\save_edit.cpp launcher\src\core.cpp /link shell32.lib ole32.lib advapi32.lib   (x64)
//   save_edit_test.exe <repository> <game folder> <empty work folder> <folder with a save.dat> [more of them]
//
// The save folders and the game folder are only read: everything happens on copies in the work folder. The last set
// that has both files of added officers is used for the tests that need them. What the overhaul itself says about the result:
// save_edit_dll_test.cpp, which reads the folders "dll_..." this test leaves behind.
#include <windows.h>

#include <bit>
#include <cstdio>
#include <cstring>
#include <set>

#include "save_edit.h"
#include "save_names.h"

using namespace save_edit;

static int g_bad = 0, g_checks = 0;
#define CHECK(...) (++g_checks, (__VA_ARGS__) ? true : (++g_bad, std::printf("FAIL line %d: %s\n", __LINE__, #__VA_ARGS__), false))

using Bytes = std::array<std::string, 5>;
static fs::path g_work;
static GameFiles g_game;
static const auto kClosed = [] { return false; };

// ---- of its own, not from save_edit.cpp --------------------------------------------------------------------------------------
static uint32_t U32(const std::string& s, size_t at) {
  uint32_t v;
  std::memcpy(&v, s.data() + at, 4);
  return v;
}
static uint64_t U64(const std::string& s, size_t at) { return U32(s, at) | uint64_t(U32(s, at + 4)) << 32; }
static void Put32(std::string& s, size_t at, uint32_t v) { std::memcpy(s.data() + at, &v, 4); }
static uint32_t Zip(const char* p, size_t n) {
  static uint32_t table[256];
  if (!table[1])
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = c & 1 ? c >> 1 ^ 0xEDB88320u : c >> 1;
      table[i] = c;
    }
  uint32_t c = 0xFFFFFFFF;
  while (n--) c = table[(c ^ uint8_t(*p++)) & 255] ^ c >> 8;
  return ~c;
}
static bool OwnCrcGood(const std::string& s) { return U32(s, s.size() - 4) == Zip(s.data(), s.size() - 4); }
static void Seal(std::string& s) { Put32(s, s.size() - 4, Zip(s.data(), s.size() - 4)); }
static bool TieGood(const Bytes& b, size_t guests) { return U32(b[guests], 16) == Zip(b[0].data(), b[0].size()); }
static size_t RecordAt(int o) { return o < 41 ? 0xB58 + size_t(o) * 0xA8 : 0x4C + size_t((o - 41) % 8) * 0xA8; }
static size_t FileOf(int o) { return o < 41 ? 0 : o < 49 ? 2 : 3; }

static Bytes Load(const fs::path& folder) {
  Bytes b;
  for (size_t i = 0; i < 5; ++i) ReadFile(folder / kSaveFiles[i], b[i]);
  return b;
}
static void Store(const fs::path& folder, const Bytes& b) {
  fs::create_directories(folder);
  for (size_t i = 0; i < 5; ++i) {
    DeleteFileW((folder / kSaveFiles[i]).c_str());
    if (!b[i].empty()) WriteFileAtomic(folder / kSaveFiles[i], b[i]);
  }
}
static Folders Place(const std::string& name) {
  Folders f;
  f.saves = g_work / name, f.backups = g_work / (name + "_backups");
  fs::create_directories(f.saves);
  return f;
}
static size_t BackupsOf(const Folders& f) { return Backups(f.backups).size(); }
static Outcome Do(const Folders& f, const std::vector<Change>& c) { return Save(f, Read(f.saves), g_game.tree, c, kClosed); }
static bool Refused(const Folders& f, const Change& c, const char* what) {
  const Bytes before = Load(f.saves);
  const size_t backups = BackupsOf(f);
  const Outcome o = Do(f, {c});
  ++g_checks;
  if (!o.ok && !o.changed && Load(f.saves) == before && BackupsOf(f) == backups) return true;
  ++g_bad, std::printf("FAIL: %s was not refused (%s)\n", what, o.message.c_str());
  return false;
}
static Change Weapons(const Set& s, int officer) {
  Change c;
  c.officer = officer, c.change_weapons = true, c.weapons = s.officer[size_t(officer)].weapons, c.equipped = s.officer[size_t(officer)].equipped;
  return c;
}
static Change Level(int officer, int level) {
  Change c;
  c.officer = officer, c.level = level;
  return c;
}

// The game's rule for a skill, written once more from FUN_005b7d60: false if nothing is left to learn although a skill is due.
static bool CanGoOn(int officer, uint64_t skills) {
  const auto* n = reinterpret_cast<const uint8_t*>(g_game.tree.nodes.data()) + size_t(officer) * 392;
  while (std::popcount(skills) < 49) {
    bool any = false;
    for (int i = 0; i < 49 && !any; ++i) {
      if (skills >> i & 1) continue;
      bool root = true, next = false;
      for (int k = 0; k < 3; ++k)
        if (n[i * 8 + k] != 0xFF) root = false, next |= (skills >> n[i * 8 + k] & 1) != 0;
      if (root || next) skills |= 1ull << i, any = true;
    }
    if (!any) return false;
  }
  return true;
}

// ---- the tests ---------------------------------------------------------------------------------------------------------------
static void Trees() {
  CHECK(g_game.problem.empty());
  CHECK(g_game.tree.Has(kStock - 1));
  int rows = 0;
  for (int o = 0; o < kOfficers && g_game.tree.Has(o); ++o, ++rows)
    for (int level = 1; level <= kTopLevel; ++level) {
      const uint64_t up = SkillsFor(g_game.tree, o, 0, level), down = SkillsFor(g_game.tree, o, (1ull << 49) - 1, level);
      if (std::popcount(up) != level - 1 || std::popcount(down) != level - 1 || !CanGoOn(o, up) || !CanGoOn(o, down)) CHECK(!"skills of a level");
      const uint64_t more = SkillsFor(g_game.tree, o, up, kTopLevel), less = SkillsFor(g_game.tree, o, up, (level + 1) / 2);
      if (more != (1ull << 49) - 1 || (less & ~up) || !CanGoOn(o, less)) CHECK(!"skills up and down again");
      g_checks += 2;
    }
  std::printf("skill trees: %d officers, all 50 levels\n", rows);
}

static void RoundTrip(const fs::path& from, int number) {
  const Folders f = Place("round_" + std::to_string(number));
  const Bytes b = Load(from);
  Store(f.saves, b);
  const Set s = Read(f.saves);
  if (!CHECK(s.problem.empty())) return std::printf("  %s\n", s.problem.c_str()), void();
  Outcome o = Do(f, {});
  CHECK(o.ok && !o.changed && Load(f.saves) == b && !BackupsOf(f));
  std::vector<Change> same;
  int open = 0;
  for (int i = 0; i < kOfficers; ++i) {
    if (s.officer[size_t(i)].state != State::kOpen) continue;
    Change c = Weapons(s, i);
    c.level = s.officer[size_t(i)].level;
    same.push_back(c), ++open;
  }
  o = Do(f, same);
  CHECK(o.ok && !o.changed && Load(f.saves) == b && !BackupsOf(f));
  CHECK(open > 0);
  // Everybody one level elsewhere and another weapon, then only the weapons back: those bytes are the old ones again.
  std::vector<Change> there, back;
  for (Change c : same) {
    back.push_back(c), back.back().level = 0;
    if (c.weapons.size() < kSlots) c.weapons.push_back({RowOf(c.officer, 1), 20, 0, 3});
    else if (KindOf(c.officer, c.weapons[7]) == Kind::kBeyond || KindOf(c.officer, c.weapons[7]) == Kind::kOrdinary) c.weapons[7] = {RowOf(c.officer, 2), 1, 1, 0};
    c.level = c.level == 50 ? 49 : c.level + 1;
    there.push_back(c);
  }
  // A weapon beyond the limits can be let go but not brought back: that is the point. One that stays is not looked at, and
  // only the last of eight was let go above.
  bool ordinary = true;
  for (const Change& c : back)
    if (c.weapons.size() == kSlots) ordinary &= KindOf(c.officer, c.weapons[7]) != Kind::kBeyond;
  o = Do(f, there);
  CHECK(o.ok && o.changed && BackupsOf(f) == 1);
  const Set mid = Read(f.saves);
  CHECK(mid.problem.empty());
  const Outcome again = Do(f, back);
  CHECK(again.ok == ordinary);
  const Bytes after = Load(f.saves);
  for (const Change& c : back) {
    const size_t at = RecordAt(c.officer), file = FileOf(c.officer);
    // An added officer nobody has played has a stand-in there, and gets the first weapon for it (save.md 2).
    const bool stand_in = c.officer > kStock && U32(b[file], at + 8) == 144 + 3 * uint32_t(c.officer - kStock);
    if (ordinary && stand_in) CHECK(U32(after[file], at + 8) == RowOf(c.officer, 0));
    else if (ordinary) CHECK(!after[file].compare(at + 8, 128, b[file], at + 8, 128) && U32(after[file], at + 0xA0) == U32(b[file], at + 0xA0));
    const uint32_t level = U32(after[file], at + 0x94);
    CHECK(std::popcount(U64(after[file], at)) == int(level) && CanGoOn(c.officer, U64(after[file], at)));
  }
  for (size_t g : {size_t(2), size_t(3)})
    if (!b[g].empty()) CHECK(OwnCrcGood(after[g]) && TieGood(after, g) == TieGood(b, g));
  CHECK(after[1] == b[1] && after[4] == b[4]);
  CHECK(!after[0].compare(0, 0xB58, b[0], 0, 0xB58) && !after[0].compare(0x2640, std::string::npos, b[0], 0x2640, std::string::npos));
}

static void Levels(const Bytes& b) {
  const Folders f = Place("levels");
  for (const int o : {16, 23, 37, 40, 43, 50})  // Lu Bu, Taishi Ci (PS2), Zhang Jiao (a title of his own), Yue Ying (PS2), Jiang Wei, Keiji
    for (const int level : {1, 2, 17, 25, 33, 49, 50}) {
      Store(f.saves, b);
      const Set s = Read(f.saves);
      const Outcome out = Do(f, {Level(o, level)});
      if (!CHECK(out.ok)) std::printf("  officer %d, level %d: %s\n", o, level, out.message.c_str());
      const Bytes a = Load(f.saves);
      const std::string& r = a[FileOf(o)];
      const size_t at = RecordAt(o);
      CHECK(U32(r, at + 0x94) == uint32_t(level - 1));
      if (s.officer[size_t(o)].level != level) {
        CHECK(std::popcount(U64(r, at)) == level - 1);
        // From the table at 0x70EB6C, by hand.
        const uint32_t from = level == 1 ? 0 : level == 2 ? 1000 : level == 17 ? 16000 : level == 25 ? 32000 : level == 33 ? 48000 : level == 49 ? 96000 : 99999;
        CHECK(U32(r, at + 0x98) == from);
        CHECK(level < 50 || U32(r, at + 0x90) == (o == 37 ? 154u : 153u));
      }
      CHECK(TieGood(a, 2) && TieGood(a, 3) && OwnCrcGood(a[2]) && OwnCrcGood(a[3]));
      // Nothing but this record, the tie and the checksums.
      Bytes x = a, y = b;
      for (Bytes* z : {&x, &y}) {
        for (size_t k : {0, 0x90, 0x94, 0x98}) std::memset((*z)[FileOf(o)].data() + at + k, 0, k ? 4 : 8);
        for (size_t g : {2, 3}) Put32((*z)[g], 16, 0), Put32((*z)[g], 1420, 0);
      }
      if (o > 41 && U32(b[FileOf(o)], at + 8) == 144 + 3 * uint32_t(o - 41)) Put32(y[FileOf(o)], at + 8, RowOf(o, 0));
      CHECK(x == y);
    }
  std::printf("levels: six officers, seven levels each\n");
}

static void WeaponRules(const Bytes& b) {
  const Folders f = Place("weapons");
  Bytes start = b;
  for (const int o : {5, 23, 44}) {  // to a clean start: one ordinary weapon
    std::string& r = start[FileOf(o)];
    for (size_t i = 0; i < 8; ++i)
      for (size_t k = 0; k < 4; ++k) Put32(r, RecordAt(o) + 8 + i * 16 + k * 4, i ? (k == 0 ? 0xAE : k == 2 ? 3 : 0) : (k == 0 ? RowOf(o, 0) : k == 2 ? 3 : 0));
    Put32(r, RecordAt(o) + 0xA0, 0);
  }
  for (size_t g : {2, 3}) Put32(start[g], 16, Zip(start[0].data(), start[0].size())), Seal(start[g]);
  for (const int o : {5, 23, 44}) {
    Store(f.saves, start);
    const Set s = Read(f.saves);
    if (!CHECK(s.problem.empty() && s.officer[size_t(o)].state == State::kOpen)) return;
    const Weapon best = {RowOf(o, 1), 36, 0, 0x1F}, plain = {RowOf(o, 2), 0, 3, 0};
    CHECK(KindOf(o, best) == Kind::kOrdinary && AttackOf(o, best) == 100 && AttackOf(o, plain) == 56);
    Change c = Weapons(s, o);
    c.weapons.push_back(best), c.weapons.push_back(plain), c.equipped = 1;
    CHECK(Do(f, {c}).ok);
    const Set now = Read(f.saves);
    CHECK(now.officer[size_t(o)].weapons == c.weapons && now.officer[size_t(o)].equipped == 1);
    c.weapons.erase(c.weapons.begin()), c.equipped = 0;  // the first one goes, the hand follows
    CHECK(Do(f, {c}).ok && Read(f.saves).officer[size_t(o)].weapons == c.weapons);

    const auto with = [&](Weapon w) { Change x = c; x.weapons.push_back(w); return x; };
    for (const int rank : {0, 1, 2}) Refused(f, with({RowOf(o, rank), MostBonus(rank) + 1, 0, 0}), "attack 101");
    Refused(f, with({RowOf(o, 1), 0xFFFFFFFF, 0, 0}), "attack beyond every number");
    Refused(f, with({RowOf(o, 0), 60, 0, 0x7F}), "a mythic weapon without its mark, 120");
    Refused(f, with({RowOf(o, 0), 90, 0, 0xFF}), "a mythic weapon without its mark, 150");
    Refused(f, with({RowOf(o, 0), 60, 0, 0x5A4D007F}), "a mythic weapon, 120");
    Refused(f, with({RowOf(o, 0), 90, 0, 0x5A4D00FF}), "a mythic weapon, 150");
    Refused(f, with({RowOf(o, 0), 0, 3, 0x5A4D0000}), "the mark of a mythic weapon alone");
    Refused(f, with({RowOf(o, 0), 0, 0, 0x3F}), "six attributes");
    Refused(f, with({RowOf(o, 0), 0, 0, 0x400}), "an attribute that does not exist");
    Refused(f, with({RowOf(o, 0), 0, 0, 0x80000000}), "a high bit");
    Refused(f, with({RowOf(o, 0), 0, 3, 2}), "Mystic Seal without an element");
    Refused(f, with({RowOf(o, 0), 0, 4, 0}), "a fourth element");
    Refused(f, with({RowOf(o, 0) + 3, 0, 3, 0}), "the weapon of somebody else");
    Refused(f, with({177, 0, 3, 0}), "a weapon that does not exist");
    Refused(f, with({kNoWeapon, 0, 3, 0}), "an empty place");
    Change x = c;
    x.weapons.clear();
    Refused(f, x, "no weapon at all");
    x = c, x.equipped = 2;
    Refused(f, x, "an empty hand");
    x = c, x.equipped = -1;
    Refused(f, x, "a hand below the first");
    x = c;
    while (x.weapons.size() < 9) x.weapons.push_back(plain);
    Refused(f, x, "nine weapons");
    x.weapons.pop_back();
    CHECK(Do(f, {x}).ok && Read(f.saves).officer[size_t(o)].weapons.size() == 8);
    // Every single weapon that the limits allow, and the first one behind each of them.
    for (int rank = 0; rank < 3; ++rank)
      for (uint32_t bonus = 0; bonus <= 50; ++bonus)
        for (uint32_t bits = 0; bits < 1024; ++bits)
          for (uint32_t element = 0; element < 4; ++element) {
            const bool good = bonus <= (rank == 0 ? 40u : rank == 1 ? 36u : 44u) && std::popcount(bits) <= 5 && (element != 3 || !(bits & 2));
            if ((KindOf(o, {RowOf(o, rank), bonus, element, bits}) == Kind::kOrdinary) != good) CHECK(!"limits");
          }
  }
  std::printf("weapons: three officers\n");
}

static void Prizes(const Bytes& b) {
  const Folders f = Place("prizes");
  const int o = 10;
  const Weapon prize = {RowOf(o, 0), 90, 1, 0x5A4D00FF}, beyond = {RowOf(o, 0), 42, 0, 0x3FF}, plain = {RowOf(o, 2), 5, 3, 1}, odd = {RowOf(o, 1), 0, 3, 0x12340000};
  Bytes start = b;
  const std::vector<Weapon> list = {plain, prize, beyond, prize, odd};
  for (size_t i = 0; i < 8; ++i) {
    const Weapon w = i < list.size() ? list[i] : Weapon{};
    const uint32_t v[4] = {w.row, w.bonus, w.element, w.attributes};
    for (size_t k = 0; k < 4; ++k) Put32(start[0], RecordAt(o) + 8 + i * 16 + k * 4, v[k]);
  }
  Put32(start[0], RecordAt(o) + 0xA0, 1);
  // Horses as the challenges give them: a True one, a Demonic one and a king of the ordinary kind (docs/re/king_horses.md).
  for (size_t h = 0; h < 8; ++h) Put32(start[0], 0x2A08 + h * 0x3C + 36, h % 2 ? 0x5A000000u | uint32_t(h) << 16 | 0x7FF : 0x7FF);
  for (size_t g : {2, 3}) Put32(start[g], 16, Zip(start[0].data(), start[0].size())), Seal(start[g]);
  const std::string horses = start[0].substr(0x2A08, 8 * 0x3C);
  Store(f.saves, start);
  Set s = Read(f.saves);
  if (!CHECK(s.problem.empty() && s.officer[size_t(o)].weapons == list)) return;
  CHECK(KindOf(o, prize) == Kind::kPrize && KindOf(o, beyond) == Kind::kBeyond && KindOf(o, odd) == Kind::kUnknown && KindOf(o, MakeOrdinary(o, beyond)) == Kind::kOrdinary);
  CHECK(MakeOrdinary(o, prize) == prize);

  const Change c = Weapons(s, o);
  const auto edit = [&](const char* what, auto change) { Change x = c; change(x); Refused(f, x, what); };
  edit("a prize thrown away", [](Change& x) { x.weapons.erase(x.weapons.begin() + 1); });
  edit("both prizes thrown away", [](Change& x) { x.weapons.resize(1), x.equipped = 0; });
  edit("a prize copied", [&](Change& x) { x.weapons.push_back(prize); });
  edit("a prize with another element", [](Change& x) { x.weapons[1].element = 2; });
  edit("a prize with more attributes", [](Change& x) { x.weapons[1].attributes |= 0x100; });
  edit("a prize with less attack", [](Change& x) { x.weapons[1].bonus = 60; });
  edit("a prize without its mark", [](Change& x) { x.weapons[1].attributes &= 0xFFFF; });
  edit("a prize turned into an ordinary weapon", [&](Change& x) { x.weapons[1] = plain; });
  edit("an unknown weapon thrown away", [](Change& x) { x.weapons.pop_back(); });
  edit("a weapon beyond the limits, copied", [&](Change& x) { x.weapons.push_back(beyond); });
  edit("a weapon beyond the limits, made stronger", [](Change& x) { x.weapons[2].bonus = 44; });
  edit("a weapon beyond the limits, a little weaker", [](Change& x) { x.weapons[2].bonus = 41; });
  edit("an ordinary weapon made mythic", [](Change& x) { x.weapons[0].attributes = 0x5A4D00FF, x.weapons[0].bonus = 90; });

  // "All to level 50" and an ordinary change beside them: prizes and horses byte for byte.
  std::vector<Change> all;
  for (int i = 0; i < kOfficers; ++i)
    if (s.officer[size_t(i)].state == State::kOpen) all.push_back(Level(i, 50));
  for (Change& x : all)
    if (x.officer == o) x.change_weapons = true, x.weapons = {prize, MakeOrdinary(o, beyond), prize, odd}, x.equipped = 0;
  CHECK(Do(f, all).ok);
  const Bytes a = Load(f.saves);
  CHECK(a[0].substr(0x2A08, 8 * 0x3C) == horses);
  s = Read(f.saves);
  CHECK(s.officer[size_t(o)].weapons == all[size_t(o)].weapons);
  int fifty = 0, prizes = 0;
  for (const Officer& x : s.officer) fifty += x.state == State::kOpen && x.level == 50;
  CHECK(fifty == int(all.size()));
  for (int i = 0; i < kOfficers; ++i) {  // every prize of the real set as well
    const Bytes& old = start;
    std::multiset<std::string> was, is;
    for (size_t k = 0; k < 8; ++k)
      for (const auto& [set, bytes] : {std::pair{&was, &old}, {&is, &a}})
        if (const std::string w = (*bytes)[FileOf(i)].substr(RecordAt(i) + 8 + k * 16, 16); U32(w, 12) >> 16 == 0x5A4D) set->insert(w);
    CHECK(was == is);
    prizes += int(was.size());
  }
  std::printf("prizes: %d mythic weapons and 8 horses untouched, %d officers at level 50\n", prizes, fifty);
}

// The check itself, with sets that no page would make.
static void Direct(const Bytes& b) {
  const Folders f = Place("direct");
  Store(f.saves, b);
  const Set before = Read(f.saves);
  const auto fix = [](Set& s) {
    for (size_t g : {2, 3}) Put32(s.file[g], 16, Zip(s.file[0].data(), s.file[0].size())), Seal(s.file[g]);
  };
  CHECK(Forbidden(before, before).empty());
  int refused = 0, tried = 0;
  const auto flip = [&](size_t file, size_t at) {
    Set s = before;
    s.file[file][at] ^= 0x10;
    if (file == 0 || file >= 2) fix(s);
    ++tried, refused += !Forbidden(before, s).empty();
  };
  for (size_t at = 0; at < before.file[0].size(); at += at >= 0x2640 && at < 0x3400 ? 1 : 211)
    if (at < 0xB58 || at >= 0x2640) flip(0, at);
  for (size_t at = 0; at < 0x4C; ++at)
    if (at < 16 || at >= 20) flip(2, at), flip(3, at);
  for (size_t at = 0x4C + 2 * 0xA8; at < 1420; at += 3) flip(3, at);  // records of officers there are none of
  for (size_t at = 0; at < 1396; at += 7) flip(1, at);
  for (size_t at = 0; at < 84; ++at) flip(4, at);
  for (int o = 0; o < kOfficers; ++o)
    for (size_t k : {0x88, 0x8C, 0x90, 0x94, 0x9C, 0xA0, 0xA4, 0xA7}) flip(FileOf(o), RecordAt(o) + k);
  CHECK(refused == tried);
  std::printf("direct: %d of %d single bytes refused\n", refused, tried);
  Set s = before;
  Put32(s.file[0], 0x2A08 + 36, 0x5A010000);
  fix(s);
  CHECK(!Forbidden(before, s).empty());  // a True king horse
  s = before;
  s.there[2] = false;
  CHECK(!Forbidden(before, s).empty());
  s = before, s.file[0].resize(100);
  CHECK(!Forbidden(before, s).empty());
  s = before, s.officer[0].level = 7;  // what the caller says about the bytes does not count
  CHECK(Forbidden(before, s).empty() && Load(f.saves) == b);
}

static void Damage(const Bytes& b) {
  const Folders f = Place("damage");
  int n = 0;
  const auto broken = [&](Bytes x, bool sealed) {
    if (sealed) for (size_t g : {2, 3}) Seal(x[g]);
    Store(f.saves, x);
    const Set s = Read(f.saves);
    CHECK(!s.problem.empty());
    const Outcome o = Save(f, s, g_game.tree, {Level(0, 7)}, kClosed);
    CHECK(!o.ok && Load(f.saves) == x && !BackupsOf(f));
    ++n;
  };
  for (size_t i = 0; i < 5; ++i) {
    if (b[i].empty()) continue;
    Bytes x = b;
    x[i].pop_back();
    broken(x, false);
    x = b, x[i] += '\0';
    broken(x, false);
  }
  Bytes x = b;
  x[0][0x33D14] ^= 1;
  broken(x, false);
  for (size_t i = 1; i < 5; ++i) {
    if (b[i].empty()) continue;
    x = b, x[i][40] ^= 1;
    broken(x, false);
  }
  x = b, x[2][8] = 2;
  broken(x, true);
  x = b, x[3][0] = 'X';
  broken(x, true);
  Store(f.saves, {});
  CHECK(!Read(f.saves).problem.empty());
  std::printf("damage: %d damaged sets left alone\n", n);

  // A side file from another save.dat: accepted, and it stays one from another save.dat.
  x = b, x[2][16] ^= 1, Seal(x[2]);
  Store(f.saves, x);
  CHECK(Read(f.saves).problem.empty() && Do(f, {Level(3, 9), Level(43, 9)}).ok);
  Bytes a = Load(f.saves);
  CHECK(U32(a[2], 16) == U32(x[2], 16) && OwnCrcGood(a[2]) && !TieGood(a, 2) && TieGood(a, 3) && OwnCrcGood(a[3]));
  // Without the side files.
  x = b, x[1].clear(), x[2].clear(), x[3].clear(), x[4].clear();
  Store(f.saves, x);
  const Set s = Read(f.saves);
  CHECK(s.problem.empty() && s.officer[45].state == State::kNoRecord);
  Refused(f, Level(45, 9), "an officer without a record");
  CHECK(Do(f, {Level(3, 9)}).ok && !Exists(f.saves / kSaveFiles[2]));
  // A record that is not as it should be.
  const auto strange = [&](size_t at, uint32_t v, const char* what) {
    Bytes y = b;
    Put32(y[0], RecordAt(3) + at, v);
    for (size_t g : {2, 3}) Put32(y[g], 16, Zip(y[0].data(), y[0].size())), Seal(y[g]);
    Store(f.saves, y);
    CHECK(Read(f.saves).officer[3].state != State::kOpen);
    Refused(f, Level(3, 9), what);
    CHECK(Do(f, {Level(4, 9)}).ok);
    CHECK(!Load(f.saves)[0].compare(RecordAt(3), 0xA8, y[0], RecordAt(3), 0xA8));
  };
  strange(0x94, 50, "a level beyond the last"), strange(0x88, 4, "somebody else's number"), strange(0xA0, 9, "a hand beyond the places");
  strange(4, 0x80000000, "a skill there is none of"), strange(8, 0xAE, "a free place before a weapon"), strange(0xA4, 0, "an officer still locked");
}

static void Interim(const Bytes& b) {
  const Folders f = Place("interim");
  Bytes x = b;
  Put32(x[0], 0x33D08, 1), Put32(x[0], 0x335C, 4), Put32(x[0], 0x3360, 41);
  x[3][21 + 1] = 50;  // the second player is Keiji
  for (size_t g : {2, 3}) Put32(x[g], 16, Zip(x[0].data(), x[0].size())), Seal(x[g]);
  Store(f.saves, x);
  Set s = Read(f.saves);
  CHECK(s.problem.empty() && s.officer[4].state == State::kInBattle && s.officer[50].state == State::kInBattle && s.officer[5].state == State::kOpen);
  CHECK(s.officer[41].state == State::kOpen);  // 41 is "nobody" in save.dat, not Meng Huo
  Refused(f, Level(4, 9), "an officer in the interrupted battle");
  Bytes meng = x;
  meng[2][20 + 1] = 41, Seal(meng[2]);  // with a note it is
  Store(f.saves, meng);
  CHECK(Read(f.saves).officer[41].state == State::kInBattle);
  Store(f.saves, x);
  Refused(f, Level(50, 9), "an added officer in the interrupted battle");
  CHECK(Do(f, {Level(5, 9)}).ok);
  // The overhaul hides an interrupted battle with an added officer from the stock game, with a note in its own file.
  x = b, x[2][73] = 1, x[2][21] = 45, Seal(x[2]);
  Store(f.saves, x);
  s = Read(f.saves);
  CHECK(s.officer[45].state == State::kInBattle && s.officer[44].state == State::kOpen);
  const Bytes a = (Do(f, {Level(5, 9), Level(44, 9)}), Load(f.saves));
  CHECK(!a[2].compare(20, 56, x[2], 20, 56) && TieGood(a, 2));
  std::printf("interrupted battles: their officers are locked\n");
}

// Nobody has played this one: his weapon is the one of an empty place.
static void Placeholder(const Bytes& b) {
  const Folders f = Place("placeholder");
  Bytes x = b;
  std::string& r = x[2];
  const size_t at = RecordAt(47);
  std::memset(r.data() + at, 0, 0xA8);
  for (size_t i = 0; i < 8; ++i) Put32(r, at + 8 + i * 16, i ? 0xAE : 144 + 3 * 6), Put32(r, at + 16 + i * 16, 3);
  Put32(r, at + 0x88, 47), Seal(r);
  Store(f.saves, x);
  const Set s = Read(f.saves);
  CHECK(s.officer[47].state == State::kOpen && s.officer[47].weapons == std::vector<Weapon>{{192, 0, 3, 0}});
  CHECK(!Do(f, {Level(46, s.officer[46].level)}).changed && Load(f.saves) == x);
  CHECK(Do(f, {Level(47, 5)}).ok && U32(Load(f.saves)[2], at + 8) == 192);
  std::printf("an officer nobody has played gets his first weapon\n");
}

static void Writing(const Bytes& b) {
  const Folders f = Place("writing");
  const std::vector<Change> both = {Level(3, 9), Level(43, 9), Level(50, 9)};
  const auto unchanged = [&] {
    CHECK(Load(f.saves) == b);
    for (const char* name : kSaveFiles) CHECK(!Exists(f.saves / (std::string(name) + ".new")) || fs::is_directory(f.saves / (std::string(name) + ".new")));
  };
  // A file somebody else holds open cannot be replaced: first, second, third in the row.
  for (const char* name : {"save.dat", "save_guests.dat", "save_guests2.dat"}) {
    Store(f.saves, b);
    const HANDLE h = CreateFileW((f.saves / name).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    CHECK(h != INVALID_HANDLE_VALUE);
    const Outcome o = Do(f, both);
    CloseHandle(h);
    CHECK(!o.ok && o.message.find(name) != std::string::npos && !o.backup.empty() && Load(o.backup) == b);
    unchanged();
  }
  // No room for the new file.
  for (const char* name : {"save.dat", "save_guests2.dat"}) {
    Store(f.saves, b);
    const fs::path in_the_way = f.saves / (std::string(name) + ".new");
    fs::create_directories(in_the_way);
    CHECK(!Do(f, both).ok);
    unchanged();
    fs::remove(in_the_way);
  }
  // The backup cannot be made: nothing is written.
  Folders g = f;
  g.backups = f.saves / "save.dat" / "x";
  Store(f.saves, b);
  CHECK(!Do(g, both).ok);
  unchanged();
  // The game runs, or starts while the files are being made ready.
  const Set s = Read(f.saves);
  CHECK(!Save(f, s, g_game.tree, both, [] { return true; }).ok);
  unchanged();
  int asked = 0;
  CHECK(!Save(f, s, g_game.tree, both, [&] { return ++asked > 1; }).ok && asked == 2);
  unchanged();
  // The saves are not the ones that were shown.
  Bytes x = b;
  x[4][30] ^= 1, Seal(x[4]);
  Store(f.saves, x);
  CHECK(!Save(f, s, g_game.tree, both, kClosed).ok && Load(f.saves) == x);
  // Backups: one before the first change, none for the next ones, a new one after somebody else wrote.
  const Folders h = Place("backups");
  Store(h.saves, b);
  const Outcome one = Do(h, both);
  CHECK(one.ok && BackupsOf(h) == 1 && Load(one.backup) == b);
  const Outcome two = Do(h, {Level(3, 11)});
  CHECK(two.ok && BackupsOf(h) == 1 && two.backup == one.backup);
  Bytes played = Load(h.saves);
  Put32(played[0], RecordAt(7) + 0x9C, 12345);
  for (size_t i : {2, 3}) Put32(played[i], 16, Zip(played[0].data(), played[0].size())), Seal(played[i]);
  Store(h.saves, played);
  const Outcome three = Do(h, {Level(3, 12)});
  CHECK(three.ok && BackupsOf(h) == 2 && Load(three.backup) == played);
  for (int i = 0; i < 21; ++i) {
    std::string text;
    CHECK(BackUpSaves(h, "", "start", &text));
  }
  CHECK(PruneBackups(h.backups, 20) == 1 && BackupsOf(h) == 22 && Load(one.backup) == b && Load(three.backup) == played);  // the launcher's tidying up
  std::printf("writing: every failure leaves the old set\n");
}

// The names this program repeats are the ones the overhaul uses.
static void Names(const fs::path& repo) {
  const auto in_order = [&](const char* file, const std::vector<std::string>& words, const char* from) {
    std::string text;
    ReadFile(repo / "src" / "game" / file, text);
    size_t at = text.find(from);
    for (const std::string& w : words)
      if (at != std::string::npos) at = text.find("\"" + w + "\"", at);
    if (!CHECK(at != std::string::npos)) std::printf("  %s\n", file);
  };
  std::vector<std::string> keys, mythic;
  for (const Named& n : kStockNames) keys.push_back(n.key), mythic.push_back(n.mythic);
  in_order("movesets.cpp", keys, "kKeys[");
  in_order("mythic_weapons.cpp", mythic, "kNames[");
  for (const AddedNames& n : kAddedNames) {
    std::vector<std::string> words = {n.key};
    for (int i = 0; i < (n.group == 48 ? 3 : 4); ++i) words.push_back(n.names[i]);
    in_order("slot42_guests.h", words, "kGuestTable[]");
  }
  in_order("mythic_weapons.cpp", {kAddedNames[0].names[3]}, "SetMythicWeapon(kStockOfficers");
  for (const Ps2Names& n : kPs2Names) in_order("weapon_names.cpp", {n.names[0], n.names[1], n.names[2]}, "constexpr Officer kOfficers");
  bool all = true;
  for (int o = 0; o < kOfficers; ++o)
    for (size_t i = 0; i < 4; ++i) all &= !g_game.names[size_t(o)][i].empty() && g_game.names[size_t(o)][i] != "Standard weapon";
  CHECK(all);
}

// A game folder without anything of the overhaul: the trees come from the archive, and nobody has another name for his weapon.
static void StockFolder(const fs::path& game) {
  const fs::path plain = g_work / "plain_game";
  fs::create_directories(plain);
  fs::copy_file(game / "DW6_WIN.exe", plain / "DW6_WIN.exe"), fs::copy_file(game / "LINKDATA_UK.IDX", plain / "LINKDATA_UK.IDX");
  {
    std::string some(96u << 20, '\0');  // the entry lies below 81 MB
    FILE *in = _wfopen((game / "LINKDATA_UK.BIN").c_str(), L"rb"), *out = _wfopen((plain / "LINKDATA_UK.BIN").c_str(), L"wb");
    CHECK(in && out && std::fread(some.data(), 1, some.size(), in) == some.size() && std::fwrite(some.data(), 1, some.size(), out) == some.size());
    if (in) std::fclose(in);
    if (out) std::fclose(out);
  }
  const GameFiles g = ReadGame(plain, {});
  CHECK(g.problem.empty() && g.tree.nodes.size() == 41 * 392 && !g.tree.nodes.compare(0, std::string::npos, g_game.tree.nodes, 0, 41 * 392));
  int differ = 0;
  for (size_t o = 0; o < 41; ++o) differ += g.names[o][0] != g_game.names[o][0], CHECK(g.names[o][0] != "Standard weapon");
  std::printf("a game folder without the overhaul: the same skill trees; %d officers have another weapon with it\n", differ);
  fs::remove(plain / "LINKDATA_UK.BIN");
  CHECK(!ReadGame(plain, {}).problem.empty() && !ReadGame(g_work, {}).problem.empty());
}

int wmain(int argc, wchar_t** argv) {
  if (argc < 5) return std::printf("save_edit_test <repository> <game folder> <empty work folder> <save folder> ...\n"), 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  g_work = argv[3];
  if (!fs::exists(g_work) || !fs::is_empty(g_work)) return std::printf("the work folder must be there and empty\n"), 2;
  Ini ini;
  ini.Load(fs::path(argv[2]) / L"dw6overhaul.ini");
  g_game = ReadGame(argv[2], ini);
  Trees();
  Names(argv[1]);
  StockFolder(argv[2]);
  Bytes full;
  int sets = 0, with_guests = 0;
  for (int i = 4; i < argc; ++i) {
    const Bytes b = Load(argv[i]);
    if (b[0].empty()) continue;
    RoundTrip(argv[i], ++sets);
    if (std::none_of(b.begin(), b.end(), [](const std::string& s) { return s.empty(); }) && TieGood(b, 2) && TieGood(b, 3)) full = b, ++with_guests;
  }
  std::printf("round trip: %d save sets, %d with all five files\n", sets, with_guests);
  if (CHECK(with_guests > 0)) {
    Levels(full), WeaponRules(full), Prizes(full), Direct(full), Damage(full), Interim(full), Placeholder(full), Writing(full);
    // For save_edit_dll_test.cpp: before and after.
    Store(g_work / "dll_before", full);
    const Folders f = Place("dll_after");
    Store(f.saves, full);
    Change c = Weapons(Read(f.saves), 48);
    if (c.weapons.size() == kSlots) c.weapons.pop_back(), c.equipped = 0;
    c.level = 33, c.weapons.push_back({RowOf(48, 1), 36, 2, 0x1F});
    CHECK(Do(f, {Level(3, 9), Level(23, 20), Level(43, 9), c, Level(49, 50)}).ok);
  }
  std::printf("%d checks, %d FAILED\n", g_checks, g_bad);
  return g_bad != 0;
}
