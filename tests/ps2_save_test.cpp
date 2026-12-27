// SPDX-License-Identifier: GPL-2.0-or-later
// Test of bringing over a save of the PS2 game (launcher/src/ps2_card.cpp, save_ps2.inc) without a window.
//
//   cl /nologo /std:c++20 /EHsc /O1 /W4 /MT /utf-8 /DUNICODE /D_UNICODE /DNOMINMAX /DWIN32_LEAN_AND_MEAN /D_CRT_SECURE_NO_WARNINGS /I launcher\src
//      tests\ps2_save_test.cpp launcher\src\save_edit.cpp launcher\src\ps2_card.cpp launcher\src\core.cpp /link shell32.lib ole32.lib advapi32.lib   (x64)
//   ps2_save_test.exe <game folder> <empty work folder> <memory card with a save> <folder with a save.dat> [more of them]
//
// A played PS2 save is made here from each save of the PC, with the layout of docs/formats/save.md 4 written once more. That tests
// the program, not the layout: what the fields mean was read in the code of both games. Nothing but the work folder is written.
#include <windows.h>

#include <algorithm>
#include <bit>
#include <cstdio>
#include <cstring>
#include <random>

#include "ps2_card.h"
#include "save_edit.h"

using namespace save_edit;
static int g_bad = 0, g_checks = 0;
#define CHECK(...) (++g_checks, (__VA_ARGS__) ? true : (++g_bad, std::printf("FAIL line %d: %s\n", __LINE__, #__VA_ARGS__), false))
using Bytes = std::array<std::string, 5>;
static GameFiles g_game;
static fs::path g_work;

static uint32_t U32(const std::string& s, size_t at) {
  uint32_t v;
  std::memcpy(&v, s.data() + at, 4);
  return v;
}
static void Put32(std::string& s, size_t at, uint32_t v) { std::memcpy(s.data() + at, &v, 4); }
static Bytes Load(const fs::path& folder) {
  Bytes b;
  for (size_t i = 0; i < 5; ++i) ReadFile(folder / kSaveFiles[i], b[i]);
  return b;
}
static void Store(const fs::path& folder, const Bytes& b) {
  fs::create_directories(folder);
  for (size_t i = 0; i < 5; ++i)
    if (!b[i].empty()) WriteFileAtomic(folder / kSaveFiles[i], b[i]);
}
static Set SetOf(const Bytes& b, const std::string& name) {
  Store(g_work / name, b);
  return Read(g_work / name);
}

// The PS2 save with the progress of a PC save. `fresh` gives everything else.
static std::string Played(const std::string& fresh, const Bytes& pc) {
  std::string s = fresh;
  for (size_t o = 0; o < 41; ++o) s.replace(0x1320 + o * 0xB0, 0xA8, pc[0], 0xB58 + o * 0xA8, 0xA8);
  const auto battle = [&](size_t n, const std::string& f, size_t at) {
    const size_t to = 0x2F50 + n * 0x1C;
    s.replace(to, 12, f, at, 12);
    if (!U32(s, to + 8)) Put32(s, to + 8, 324000);
    Put32(s, to + 12, uint8_t(f[at + 12])), s[to + 16] = f[at + 13], Put32(s, to + 20, uint8_t(f[at + 16]));
  };
  const auto row = [&](size_t n, const std::string& f, size_t at) { Put32(s, 0x3634 + n * 12, uint8_t(f[at])), Put32(s, 0x3638 + n * 12, uint8_t(f[at + 1])); };
  for (size_t n = 0; n < 45; ++n) battle(n, pc[0], 0x2640 + n * 0x14);
  for (size_t n = 0; n < 17; ++n) row(n, pc[0], 0x29C4 + n * 4);
  if (!pc[1].empty()) {
    for (size_t n = 50; n < 63; ++n) battle(n, pc[1], 116 + (n + 1) * 0x14);
    for (size_t n = 17; n < 23; ++n) row(n, pc[1], 20 + (n + 1) * 4);
  }
  s.replace(0x3748, 8 * 0x3C, pc[0], 0x2A08, 8 * 0x3C);
  return s;
}
static std::string Japanese(std::string s) {
  s.resize(0x29348);
  Put32(s, s.size() - 4, 0x08081500);
  return s;
}

static bool Holds(const std::vector<Weapon>& list, const Weapon& w) { return std::find(list.begin(), list.end(), w) != list.end(); }

// What must be true whatever came from the PS2.
static void NothingLost(const Set& a, const Set& b, const char* what) {
  bool good = b.problem.empty() && a.file[4] == b.file[4];
  for (int o = 0; o < kOfficers; ++o) {
    const Officer &x = a.officer[size_t(o)], &y = b.officer[size_t(o)];
    good &= y.level >= x.level && y.experience >= x.experience && y.unlocked >= x.unlocked && (y.state != State::kStrange || x.state == State::kStrange);
    for (const Weapon& w : x.weapons) good &= Holds(y.weapons, w) || w == Weapon{RowOf(o, 0), 0, 3, 0};
    for (const Weapon& w : y.weapons) good &= Holds(x.weapons, w) || KindOf(o, w) == Kind::kOrdinary;
    if (y.state != State::kNoRecord && y.state != State::kStrange) good &= y.level - 1 == std::popcount(y.skills) && !y.weapons.empty();
    if (o >= kStock) good &= x.weapons == y.weapons && x.level == y.level;
  }
  for (size_t i = 0; i < 8; ++i) {
    const size_t at = 0x2A08 + i * 0x3C;
    if (U32(a.file[0], at) < 6) good &= U32(b.file[0], at) == U32(a.file[0], at) && U32(b.file[0], at + 24) >= U32(a.file[0], at + 24);
    if (U32(a.file[0], at + 36) != U32(b.file[0], at + 36)) good &= U32(b.file[0], at + 36) < 2048;
  }
  ++g_checks;
  if (!good) ++g_bad, std::printf("FAIL: something was lost or got in: %s\n", what);
}

static void Files(const std::string& card, const std::string& save) {
  using namespace ps2_card;
  const auto one = [&](const Result& r, bool japanese, const std::string& bytes) { return r.problem.empty() && r.saves.size() == 1 && r.saves[0].japanese == japanese && r.saves[0].bytes == bytes; };
  CHECK(one(Search(card), false, save) && Search(card).saves[0].when.size() == 10);
  // The same card without the check bytes of its pages, as some programs keep it.
  const size_t pages = card.size() / 528;
  std::string bare;
  for (size_t i = 0; i < pages; ++i) bare.append(card, i * 528, 512);
  CHECK(one(Search(bare), false, save));
  CHECK(one(Search(save), false, save) && one(Search(Japanese(save)), true, Japanese(save)));
  const std::string head(1536, 'x'), tail(640, '\0');
  CHECK(one(Search(head + save + tail), false, save) && one(Search(head + Japanese(save) + tail), true, Japanese(save)));
  CHECK(Search(head + save + tail + head + Japanese(save)).saves.size() == 2);
  std::string other = save;
  Put32(other, other.size() - 4, 0x08090100);
  CHECK(Search(other).saves.empty() && Search(other).problem.find("version") != std::string::npos);
  for (const std::string& f : {std::string(), std::string("Ps2PowerSave...."), std::string("CFU\0....", 8), std::string(5000, 'a'), save.substr(0, 60000), card.substr(0, 1 << 20)})
    CHECK(Search(f).saves.empty() && !Search(f).problem.empty());
  // Damaged cards: an answer, whatever it is.
  std::mt19937 dice(6);
  int still = 0;
  for (int round = 0; round < 400; ++round) {
    std::string f = card;
    const size_t area = round & 1 ? 0x400 : 100000;
    for (int k = 0; k < 1 + round % 40; ++k) f[dice() % area] = char(dice());
    if (round % 5 == 0) f.resize(dice() % f.size());
    const Result r = Search(f);
    still += !r.saves.empty();
    if (r.saves.empty() == r.problem.empty()) CHECK(!"no answer");
  }
  std::printf("files: cards, single saves, both versions; of 400 damaged cards %d can still be read\n", still);
}

static int g_imported = 0;
static void Bring(const Bytes& mine, const Bytes& source, const std::string& fresh, const std::string& name) {
  const Set now = SetOf(mine, name), from = SetOf(source, name + "_source");
  if (!now.problem.empty() || !from.problem.empty()) return;
  for (const bool japanese : {false, true}) {
    const std::string ps2 = japanese ? Japanese(Played(fresh, source)) : Played(fresh, source);
    const Ps2Plan p = PlanPs2(now, g_game.tree, ps2);
    if (!CHECK(p.problem.empty())) return std::printf("  %s: %s\n", name.c_str(), p.problem.c_str()), void();
    NothingLost(now, p.after, name.c_str());
    const std::string &a = p.after.file[0], &s = source[0];
    for (int o = 0; o < kStock; ++o) {
      const Officer &was = now.officer[size_t(o)], &x = from.officer[size_t(o)], &y = p.after.officer[size_t(o)];
      if (was.state == State::kInBattle || was.state == State::kStrange || x.state == State::kStrange) continue;
      CHECK(y.unlocked == (was.unlocked || x.unlocked) && y.level == std::max(was.level, x.level) && y.experience == std::max(was.experience, x.experience));
      if (x.experience > was.experience) CHECK(y.skills == x.skills && U32(a, 0xB58 + size_t(o) * 0xA8 + 0x90) == U32(s, 0xB58 + size_t(o) * 0xA8 + 0x90));
      int missing = 0;
      for (const Weapon& w : x.weapons)
        if (KindOf(o, w) == Kind::kOrdinary && !(w == Weapon{RowOf(o, 0), 0, 3, 0})) missing += !Holds(y.weapons, w);
      CHECK(!missing || y.weapons.size() == 8);
    }
    const auto battle = [&](const std::string& was, const std::string& src, const std::string& out, size_t at) {
      CHECK(U32(out, at) == std::max(U32(was, at), U32(src, at)) && U32(out, at + 4) == std::max(U32(was, at + 4), U32(src, at + 4)));
      CHECK((out[at + 12] != 0) == (was[at + 12] || src[at + 12]) && (out[at + 13] & 7) == ((was[at + 13] | src[at + 13]) & 7) && (out[at + 16] != 0) == (was[at + 16] || src[at + 16]));
      const auto time = [](uint32_t t) { return t ? t : 324000; };
      CHECK(time(U32(out, at + 8)) == std::min(time(U32(was, at + 8)), time(U32(src, at + 8))));
    };
    for (size_t n = 0; n < 45; ++n) battle(mine[0], s, a, 0x2640 + n * 0x14);
    for (size_t n = 0; n < 17; ++n) CHECK((a[0x29C5 + n * 4] != 0) == (mine[0][0x29C5 + n * 4] || s[0x29C5 + n * 4]));
    if (!mine[1].empty() && !source[1].empty()) {
      for (size_t n = 51; n < 64; ++n) battle(mine[1], source[1], p.after.file[1], 116 + n * 0x14);
      for (size_t n = 18; n < 24; ++n) CHECK((p.after.file[1][21 + n * 4] != 0) == (mine[1][21 + n * 4] || source[1][21 + n * 4]));
    }
    const Ps2Plan again = PlanPs2(p.after, g_game.tree, ps2);
    CHECK(again.problem.empty() && again.after.file == p.after.file);
    if (!japanese) Store(g_work / ("imported_" + std::to_string(g_imported++)), p.after.file);  // for save_edit_dll_test
  }
}

static void Cheats(const Bytes& mine, const std::string& played) {
  const Set now = SetOf(mine, "cheats");
  std::string s = played;
  for (size_t o = 0; o < 41; ++o) {
    const size_t at = 0x1320 + o * 0xB0;
    Put32(s, at + 8, uint32_t(o * 3)), Put32(s, at + 12, 90), Put32(s, at + 16, 0), Put32(s, at + 20, 0x5A4D00FF);  // a mythic weapon
    Put32(s, at + 24, uint32_t((o + 1) % 41 * 3)), Put32(s, at + 40, 0xAE);                                       // another officer's
  }
  for (size_t i = 0; i < 8; ++i) Put32(s, 0x3748 + i * 0x3C + 36, 0x5A0A0049), Put32(s, 0x3748 + i * 0x3C + 40, 600);  // king horses
  const Ps2Plan p = PlanPs2(now, g_game.tree, s);
  CHECK(p.problem.empty() && !p.gain.horses);
  NothingLost(now, p.after, "a save with cheats");
  std::mt19937 dice(5);
  int good = 0;
  for (int round = 0; round < 3000; ++round) {
    std::string f = played;
    for (int k = 0; k < 1 + round % 60; ++k) {
      const size_t at = 0x1320 + dice() % (0x3928 - 0x1320);
      if (k & 1) f[at] = char(dice());
      else Put32(f, at & ~size_t(3), dice() % 7 ? dice() % 200 : dice());
    }
    for (uint32_t o = 0; o < 41; ++o) Put32(f, 0x1320 + o * 0xB0 + 0x88, o);
    const Ps2Plan q = PlanPs2(now, g_game.tree, f);
    if (q.problem.empty()) ++good, NothingLost(now, q.after, "random damage");
  }
  CHECK(good > 2900);
  std::printf("cheats and damage: 3000 broken saves, %d of them still bring something good over\n", good);
}

static void Writing(const Bytes& mine, const std::string& ps2) {
  Folders f;
  f.saves = g_work / "write", f.backups = g_work / "write_backups";
  Store(f.saves, mine);
  const Set seen = Read(f.saves);
  CHECK(!BringPs2(f, seen, g_game.tree, ps2, [] { return true; }).ok && Load(f.saves) == mine);
  CHECK(!BringPs2(f, seen, g_game.tree, "nothing", [] { return false; }).ok && Load(f.saves) == mine);
  const Outcome o = BringPs2(f, seen, g_game.tree, ps2, [] { return false; });
  if (!CHECK(o.ok && o.changed)) std::printf("  %s\n", o.message.c_str());
  CHECK(Load(o.backup) == mine && Read(f.saves).file == PlanPs2(seen, g_game.tree, ps2).after.file);
  CHECK(!BringPs2(f, seen, g_game.tree, ps2, [] { return false; }).ok);  // not what was shown any more
  std::printf("writing: a backup first, then all files\n");
}

int wmain(int argc, wchar_t** argv) {
  if (argc < 5) return std::printf("ps2_save_test <game folder> <empty work folder> <memory card> <save folder> ...\n"), 2;
  setvbuf(stdout, nullptr, _IONBF, 0);
  g_work = argv[2];
  if (!fs::exists(g_work) || !fs::is_empty(g_work)) return std::printf("the work folder must be there and empty\n"), 2;
  Ini ini;
  g_game = ReadGame(argv[1], ini);
  std::string card;
  CHECK(ReadFile(argv[3], card));
  const ps2_card::Result r = ps2_card::Open(argv[3]);
  if (!CHECK(r.saves.size() == 1)) return std::printf("%s\n", r.problem.c_str()), 1;
  const std::string fresh = r.saves[0].bytes;
  Files(card, fresh);
  std::vector<Bytes> sets;
  for (int i = 4; i < argc; ++i)
    if (const Bytes b = Load(argv[i]); !b[0].empty()) sets.push_back(b);
  const auto sum = [](const Bytes& b) {
    uint64_t n = 0;
    for (size_t o = 0; o < 41; ++o) n += U32(b[0], 0xB58 + o * 0xA8 + 0x98);
    return n;
  };
  std::stable_sort(sets.begin(), sets.end(), [&](const Bytes& a, const Bytes& b) { return sum(a) < sum(b); });
  std::printf("%zu saves, experience from %llu to %llu\n", sets.size(), sum(sets.front()), sum(sets.back()));
  for (size_t i = 0; i < sets.size(); ++i) {
    const std::string n = std::to_string(i);
    Bring(sets[i], sets.back(), fresh, "from_best_" + n), Bring(sets.front(), sets[i], fresh, "to_first_" + n), Bring(sets.back(), sets[i], fresh, "to_best_" + n);
  }
  // The real save of the card, as it is.
  for (const bool best : {false, true}) {
    const Set now = SetOf(best ? sets.back() : sets.front(), best ? "real_best" : "real_first");
    const Ps2Plan p = PlanPs2(now, g_game.tree, fresh);
    CHECK(p.problem.empty());
    NothingLost(now, p.after, "the real card");
    std::printf("the real card: %d unlocked, %d levels, %d weapons, %d horses, %d stories, %d battles\n", p.gain.unlocked, p.gain.levels, p.gain.weapons, p.gain.horses, p.gain.stories, p.gain.battles);
  }
  Cheats(sets.front(), Played(fresh, sets.back())), Cheats(sets.back(), Played(fresh, sets.back()));
  Writing(sets.front(), Played(fresh, sets.back()));
  std::printf("%d checks, %d FAILED\n", g_checks, g_bad);
  return g_bad != 0;
}
