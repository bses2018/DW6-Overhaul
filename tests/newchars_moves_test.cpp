// Offline test of the motion files of tools/newchars (Jiang Wei, Da Qiao, the sets): the game's own button code with the hooks
// of game/test_orochi.cpp, played frame by frame.  The files stand in for motion set 16, for which the hooks act.
//
//   cl /nologo /std:c++20 /EHsc /W4 /wd4505 /MT /DNOMINMAX /DUNICODE /I src /I include tests\newchars_moves_test.cpp
//      src\game\test_orochi.cpp src\game\weapon_kinds.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   newchars_moves_test.exe <game folder> <moves.bin> [more] -
//
// The machinery is that of test_orochi_test.cpp; the characters use the same slots, so one table serves them.
#define wmain orochi_wmain
#include "test_orochi_test.cpp"
#undef wmain

static const char* kChain[4] = {
    // square alone: 4, 6 and 9 hits and the link back to the first (its action goes on to 0x140 by itself, which this
    // test does not follow; the stock files read the same here); rank 4: the endless pair 14C 14D
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 14F -",
    " 140 141 142 143 144 145 146 147 148 150 -",
    " 140 141 142 143 144 145 146 147 151 14C 14D 14C 14D 14C"};
static const char* kLubuChain[4] = {  // his own: 4, 7, 9 and one more before the endless pair
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 14F -",
    " 140 141 142 143 144 145 146 147 148 150 -",
    " 140 141 142 143 144 145 146 147 148 151 14C 14D 14C 14D"};

static const char* kXiahouDunChain[4] = {  // his own: 4, 8 and 10; the endless pair follows the tenth
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 147 14F -",
    " 140 141 142 143 144 145 146 147 148 149 150 -",
    " 140 141 142 143 144 145 146 147 148 149 14C 14D 14C 14D"};
static const char* kDianWeiChain[4] = {  // his own: 4, 8 and 10; then an endless pair, which he does not have
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 147 14F -",
    " 140 141 142 143 144 145 146 147 148 149 150 -",
    " 140 141 142 143 144 145 146 147 148 151 14C 14D 14C 14D"};

static const char* kLuXunChain[4] = {  // his own: 4, 7 and 12; then the cut that leads into the endless pair
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 14F -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 150 -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 151 14C"};

static const char* kSunCeChain[4] = {  // his own: 4, 8 and 11; then the lunge that leads into the endless pair
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 147 14F -",
    " 140 141 142 143 144 145 146 147 148 149 14A 150 -",
    " 140 141 142 143 144 145 146 147 148 149 14A 151 14C 14D"};

static const char* kArcherChain[4] = {  // Huang Zhong, Xiahou Yuan and Zhou Tai: 4, 8 and 12; the endless pair follows the twelfth
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 147 14F -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 150 -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 14C 14D"};

static const char* kWheelsChain[4] = {  // Sun Shang Xiang: 4, 8 and 12; then the dash that leads into the endless pair
    " 140 141 142 143 14E -",
    " 140 141 142 143 144 145 146 147 14F -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 150 -",
    " 140 141 142 143 144 145 146 147 148 149 14A 14B 151 14C"};

static std::string Squares(Set& s, int rank, int n) { return Play(s, 0, rank, std::string(n, 's').c_str()); }

static void TestFile(const wchar_t* path) {
  Set s;
  CHECK(Load(s, path, 16));
  std::printf("%ls\n", path);
  // Lu Bu's set (tools/newchars/lubu_halberd.py) keeps the lengths of his own chain
  const auto len2 = Ref<uint16_t>(const_cast<uint8_t*>(s.Attack(0x14F)), 8), len3 = Ref<uint16_t>(const_cast<uint8_t*>(s.Attack(0x150)), 8);
  // and so do Lu Xun's (luxun_twinswords.py), whose second length is the same, and Sun Ce's (sunce_tonfa.py)
  // Huang Zhong's (huangzhong_bow.py) has the third length of Lu Xun's and the second of Xiahou Dun's
  const bool archer = len3 == 0x14B && len2 == 0x147;
  // Meng Huo's (menghuo_gauntlets.py) are the same, but C3, C4 and C6 (1E0 1E1, 1E2 1E3, 1E5 1E6) go on without another press
  const bool menghuo = archer && Ref<uint16_t>(s.act, 0x1E0 * 0x40 + 12) == 0x1E1;
  // Sun Shang Xiang's (sunshangxiang_wheels.py) as well; C2, C3 and C6 (1DF 1E0, 1E1 1E2, 1E5 1E6) go on without another press
  // and Ling Tong's (lingtong_nunchaku.py), with C2, C4, C5 (1DF 1E0, 1E2 1E3, 1E4 1E5) and C6 (1E6 1E7 1E8)
  // and Zhen Ji's (zhenji_flute.py), with C2, C4 (1DF 1E0, 1E2 1E3) and C6 (1E5 1E6)
  // and Zhou Tai's (zhoutai_curvedsword.py), with C2 (1DF 1E0), C3 (1E1 to 1E4), C4 (1E5 1E6) and C6 (1E8 1E9)
  const bool wheels = archer && Ref<uint16_t>(s.act, 0x1DF * 0x40 + 12) == 0x1E0, pairs = wheels && Ref<uint16_t>(s.act, 0x1E2 * 0x40 + 12) == 0x1E3;
  const bool sticks = pairs && Ref<uint16_t>(s.act, 0x1E4 * 0x40 + 12) == 0x1E5;
  const bool curved = pairs && Ref<uint16_t>(s.act, 0x1E3 * 0x40 + 12) == 0x1E4, flute = pairs && !sticks && !curved;
  // Dong Zhuo's (dongzhuo_bomb.py) are Sun Ce's, but C3 has three parts, C4 and C5 two (1E0 1E1 1E2, 1E3 1E4, 1E5 1E6)
  const bool dong = len3 == 0x14A && Ref<uint16_t>(s.act, 0x1E0 * 0x40 + 12) == 0x1E1 && Ref<uint16_t>(s.act, 0x1E3 * 0x40 + 12) == 0x1E4;
  const bool xun = len3 == 0x14B && !archer, sunce = len3 == 0x14A && !dong;
  // Taishi Ci (taishici_rods.py) has the chain of Sun Ce and the triangle attacks of Lu Xun
  const bool rods = sunce && Ref<uint16_t>(s.act, 0x1E0 * 0x40 + 12) == 0x1E1;
  const bool lubu = !xun && len2 == 0x146;
  // and Xiahou Dun's (xiahoudun_podao.py) and Dian Wei's (dianwei_axe.py) those of theirs; they part after the tenth hit
  const bool ten = !sunce && !dong && !archer && len2 == 0x147;
  const bool dianwei = ten && Squares(s, 3, 10).find(" 151") != std::string::npos;
  const bool dun = ten && !dianwei;
  for (int rank = 0; rank < 4; ++rank) {
    const std::string line = Squares(s, rank, 14);
    std::printf("  rank %d squares:%s\n", rank + 1, line.c_str());
    CHECK(line == (wheels && !curved ? kWheelsChain : archer ? kArcherChain : xun ? kLuXunChain : sunce || dong ? kSunCeChain : dun ? kXiahouDunChain : dianwei ? kDianWeiChain : lubu ? kLubuChain : kChain)[rank]);
  }
  // Tadakatsu has the lengths of Lu Bu's chain, but C3 and C4 of two blows that need no second press: 1E0 1E1 and 1E2 1E3
  const bool alone = lubu && !(s.Attack(0x1E0)[1] & 1);
  // From him on: every press of triangle goes on in the combo of the source, at every rank, to its last blow.
  const bool full = alone && (s.Attack(0x1DF)[1] & 1);
  for (int rank = 0; full && rank < 4; ++rank) {
    CHECK(Play(s, 0, rank, "stttttt").ends_with(" 1DF 1EB 1EC -"));
    CHECK(Play(s, 0x1E3, rank, "tttttttt") == " 1E6 1E7 1E8 1E9 -");  // C4 comes to 1E3 by itself, 1E9 goes on to 1EA
    CHECK(Ref<uint16_t>(s.act, 0x1E2 * 0x40 + 12) == 0x1E3 && Ref<uint16_t>(s.act, 0x1E9 * 0x40 + 12) == 0x1EA);
    for (int slot : {0x1EC, 0x1EA}) CHECK(Play(s, slot, rank, "t") == " -");
  }
  // Keiji: every combo of triangle is whole at every rank, each press one more part.  `next` = what follows without a press.
  const bool keiji = Ref<uint16_t>(const_cast<uint8_t*>(s.Attack(0x1EB)), 8) == 0x144;
  const auto next = [&](int slot) { return Ref<uint16_t>(s.act, slot * 0x40 + 12); };
  for (int rank = 0; keiji && rank < 4; ++rank) {
    if (!rank) for (const char* line : {"sttttttt", "ssttttttt", "sssttttttt", "ssssttttt", "sssssttttt", "ttttttttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    CHECK(Play(s, 0, rank, "sttttttt").ends_with(" 140 1DF 1E0 1E1 -"));
    CHECK(Play(s, 0, rank, "ssttttttt").ends_with(" 141 1E2 1E3 1E4 -"));
    CHECK(Play(s, 0, rank, "sssttttttt").ends_with(" 142 1E5 1E6 1E7 1E8 -"));
    CHECK(Play(s, 0, rank, "ssssttttt").ends_with(" 143 1EA -"));
    CHECK(Play(s, 0, rank, "ttttttttt") == " 154 155 156 -");
    for (int slot : {0x156, 0x1E1, 0x1E4, 0x1E9, 0x1EA, 0x1EC}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
    for (int slot : {0x1E5, 0x1E6, 0x1E7, 0x1E8}) CHECK(next(slot) == 0x1E9);
    CHECK(next(0x1EB) == 0x1EC);
  }
  if (keiji) std::printf("  every combo of triangle to its end, at every rank\n");
  // Xiahou Dun: C2 and C3 go on with each press, their last part from rank 3; 1E1 goes on to 1E2 without one
  for (int rank = 0; dun && rank < 4; ++rank) {
    const bool more = rank >= 2;
    if (rank == 3) for (const char* line : {"stttttt", "sstttttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    CHECK(Play(s, 0, rank, "stttttt") == (more ? " 140 1DF 1E0 1E1 -" : " 140 1DF 1E0 -"));
    CHECK(Play(s, 0, rank, "sstttttt") == (more ? " 140 141 1E3 1E4 1E5 -" : " 140 141 1E3 1E4 -"));
    CHECK(Play(s, 0, rank, "ssstttt") == " 140 141 142 1E6 -");
    CHECK(Play(s, 0, rank, "sssstttt") == " 140 141 142 143 1E7 -");
    if (rank) CHECK(Play(s, 0, rank, "ssssstttt") == " 140 141 142 143 144 1E8 -");
    CHECK(next(0x1E1) == 0x1E2);
    for (int slot : {0x1E2, 0x1E5, 0x1E6, 0x1E7, 0x1E8}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Lu Xun: one press for each of C2 to C6; C3 (1E0 1E1 1E2) and C6 (1E5 1E6) go on without another
  for (int rank = 0; (xun || rods) && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E0", "1E3", "1E4", "1E5"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E0) == 0x1E1 && next(0x1E1) == 0x1E2 && next(0x1E5) == 0x1E6);
    for (int slot : {0x1DF, 0x1E2, 0x1E3, 0x1E4, 0x1E6}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Sun Ce: the same; C4 (1E1 1E2) and C6 (1E4 1E5) go on without another press
  for (int rank = 0; sunce && !rods && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E0", "1E1", "1E3", "1E4"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E1) == 0x1E2 && next(0x1E4) == 0x1E5);
    for (int slot : {0x1DF, 0x1E0, 0x1E2, 0x1E3, 0x1E5}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Dong Zhuo
  for (int rank = 0; dong && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E0", "1E3", "1E5", "1E7"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E1) == 0x1E2 && next(0x1E3) == 0x1E4 && next(0x1E5) == 0x1E6);
    for (int slot : {0x1DF, 0x1E2, 0x1E4, 0x1E6, 0x1E7}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Meng Huo
  for (int rank = 0; menghuo && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E0", "1E2", "1E4", "1E5"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E0) == 0x1E1 && next(0x1E2) == 0x1E3 && next(0x1E5) == 0x1E6);
    for (int slot : {0x1DF, 0x1E1, 0x1E3, 0x1E4, 0x1E6}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Sun Shang Xiang
  for (int rank = 0; wheels && !pairs && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E1", "1E3", "1E4", "1E5"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E1) == 0x1E2 && next(0x1E5) == 0x1E6);
    for (int slot : {0x1E0, 0x1E2, 0x1E3, 0x1E4, 0x1E6}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Ling Tong
  for (int rank = 0; sticks && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E1", "1E2", "1E4", "1E6"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E4) == 0x1E5 && next(0x1E6) == 0x1E7 && next(0x1E7) == 0x1E8);
    for (int slot : {0x1E0, 0x1E1, 0x1E3, 0x1E5, 0x1E8}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Zhen Ji
  for (int rank = 0; flute && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E1", "1E2", "1E4", "1E5"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E5) == 0x1E6);
    for (int slot : {0x1E0, 0x1E1, 0x1E3, 0x1E4, 0x1E6}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Zhou Tai
  for (int rank = 0; curved && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E1", "1E5", "1E7", "1E8"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    CHECK(next(0x1E1) == 0x1E2 && next(0x1E5) == 0x1E6 && next(0x1E8) == 0x1E9);
    for (int slot : {0x1E0, 0x1E4, 0x1E6, 0x1E7, 0x1E9}) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // Huang Zhong: one press for each of C2 to C6, each a single attack.  Xiahou Yuan (xiahouyuan_bowrod.py) has the same chain, but
  // all save C4 go on in 1E4 to 1E7 without another press
  const bool yuan = archer && !menghuo && next(0x1DF) == 0x1E4;
  for (int rank = 0; archer && !menghuo && !wheels && rank < 4; ++rank) {
    if (rank == 3) for (const char* line : {"stttt", "sstttt", "ssstttt", "sssstttt", "ssssstttt"}) std::printf("  %s:%s\n", line, Play(s, 0, 3, line).c_str());
    static constexpr const char* kFirst[5] = {"1DF", "1E0", "1E1", "1E2", "1E3"};
    for (int hits = 1; hits <= (rank ? 5 : 4); ++hits)
      CHECK(Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str()) == Squares(s, rank, hits) + " " + kFirst[hits - 1] + " -");
    if (yuan) CHECK(next(0x1E0) == 0x1E5 && next(0x1E2) == 0x1E6 && next(0x1E3) == 0x1E7);
    for (int slot = 0x1DF; slot <= (yuan ? 0x1E7 : 0x1E3); ++slot)
      if (!yuan || slot == 0x1E1 || slot > 0x1E3) CHECK(Play(s, slot, rank, "t") == " -" && !next(slot));
  }
  // triangle after hit 1-5, then more triangles
  for (int hits = 1; hits <= 5 && !dun && !xun && !sunce && !dong && !archer; ++hits)
    for (int rank = 0; rank < 4; ++rank) {
      if (hits == 5 && !rank) continue;  // rank 1 has four hits
      const std::string line = Play(s, 0, rank, (std::string(hits, 's') + "tttt").c_str());
      static constexpr const char* kFirstOf[5][5] = {
          {"1DF", "1E0", "1E4", "1E5", "1E6"}, {"1DF", "1E0", "1E3", "1E4", "1E6"}, {"1DF", "1E0", "1E2", "1E4", "1E5"},
          {"1DF", "1E2", "1E5", "1EA", "1EB"}, {"1DF", "1E0", "1E3", "1E5", "1E6"}};
      const std::string want = Squares(s, rank, hits) + " " + kFirstOf[dianwei ? 4 : keiji ? 3 : lubu + alone][hits - 1];
      CHECK(line.starts_with(want));
      // only the flurry of C3 goes on: once at rank 2, twice from rank 3; Lu Bu's one step earlier
      const bool third = Ref<uint16_t>(const_cast<uint8_t*>(s.Attack(0x1E2)), 8) == 0x1E1;  // not with Da Qiao's staff
      if (keiji || (full && hits == 1)) continue;
      CHECK(line.substr(want.size()) == (hits != 2 || alone || dianwei || !(rank + lubu) ? " -" : rank + lubu == 1 || !third ? " 1E1 -" : " 1E1 1E2 -"));
    }
  static constexpr const char* kStrong[4] = {" 154 155 -", " 154 156 157 -", " 154 156 158 159 -", " 154 156 158 15A 15B -"};
  static constexpr const char* kHeld[4] = {" 15C -", " 1A6 -", " 1A7 -", " 1A8 -"};
  for (int rank = 0; rank < 4; ++rank) {
    if (!keiji) CHECK(Play(s, 0, rank, "ttttttt") == kStrong[rank]);
    CHECK(Play(s, 0, rank, "httt") == kHeld[rank]);
  }
  // triangle after a later square hit, also in the endless pair: no branch, so the strong chain
  for (int rank = 1; rank < 4; ++rank)
    for (int hits = 6; hits <= (rank == 1 ? 6 + lubu + xun + 2 * (ten + sunce + dong + archer) : rank == 2 ? 9 + ten + 3 * (xun + archer) + 2 * (sunce + dong) : 14); ++hits) {
      const std::string line = Play(s, 0, rank, (std::string(hits, 's') + "t").c_str());
      const bool good = line == Squares(s, rank, hits) + " 154";
      CHECK(good);
      if (!good) std::printf("  rank %d, triangle after hit %d:%s\n", rank + 1, hits, line.c_str());
    }
  // extra presses in the last triangle attack: they start nothing before it is over, square still cancels
  int played = 0, dropped = 0, cancelled = 0, follows = 0;
  for (const char* line : {"st", "sst", "sstt", "ssttt", "ssst", "sssst", "ssssst", "tttttt"})
    for (int rank = 0; rank < 4; ++rank)
      for (char button : {'t', 's'})
        for (int first : {2, 10, 20, 30})
          for (int presses : {1, 2, 5}) {
            const Played p = PlayFrames(s, rank, line, first, presses, button);
            if (!p.last) continue;  // the rank ends the line earlier
            ++played;
            const uint8_t* a = s.Attack(p.last);
            if (button == 't' && (a[1] & 1) && a[10] != 0xFF) {
              ++follows;
            } else if (button == 't') {
              CHECK(p.after == -1);
              ++dropped;
            } else if (Ref<uint32_t>(s.act, p.last * 0x40) & 1) {
              CHECK(p.after == 0x140 || (a[1] & 1));
              ++cancelled;
            }
          }
  // taps that go on after the attack: nothing for half a second (kLongest), then the strong chain; the first press after a pause works
  int tapped = 0, paused = 0;
  for (const char* line : {"st", "ssst", "sssst", "tttttt"})
    for (int rank = 0; rank < 4; ++rank) {
      const int last = PlayFrames(s, rank, line, 1, 0).last;
      const uint8_t* a = s.Attack(last);
      if ((a[1] & 1) && a[10] != 0xFF) continue;  // it has a follow-up
      const int end = static_cast<int>(*reinterpret_cast<float*>(&s.objects[last * 9 + 8]));
      const int begin = std::min(30, end - 9);  // C2 of Sun Shang Xiang is over in frame 29
      const Played on = PlayFrames(s, rank, line, begin, 60);
      CHECK(on.over > 0 && on.after == -1 && on.again - on.over >= 25 && on.again - on.over <= 45);
      ++tapped;
      const int extra = (end - begin) / 6 + 2;  // the last tap comes just after the end
      for (int late : {6, 12, 17, 19, 25, 40}) {
        const Played p = PlayFrames(s, rank, line, begin, extra, 't', late);
        CHECK(p.after == -1 && (p.again >= 0) == (late >= 15));
        ++paused;
      }
      // one early press in the attack, then one right after its end: that is no tapping
      const Played q = PlayFrames(s, rank, line, 10, 1, 't', end + 4 - 10);
      CHECK(q.again > 0);
    }
  CHECK(tapped >= (keiji ? 8 : 12));
  std::printf("  taps after the attack: %d lines, %d with one more press after a pause\n", tapped, paused);
  std::printf("  extra presses: %d lines; %d end in idle, %d cancelled by square, %d follow-ups\n", played, dropped, cancelled, follows);
  // the dash with triangle, and the second blow behind it if the set has one: from rank 2 on, as with Lu Bu
  for (int rank = 0; rank < 4; ++rank) {
    const bool second = Ref<uint16_t>(const_cast<uint8_t*>(s.Attack(0x15F)), 8) == 0x15E;
    CHECK(Play(s, 0x15E, rank, "tt") == (second && rank ? " 15F -" : " -"));
  }
  // every slot, rank, player and button: the code finds all it reads
  Every([&](const State& t) { Run(s, t, kTriangle), Run(s, t, kSquare); });
  for (const auto& f : g_faults) std::printf("  needs more of the game: address %X in slot %X\n", f.first, f.second);
}

int wmain(int argc, wchar_t** argv) {
  const bool child = std::wstring(argv[argc - 1]) == L"child";
  if (argc < 4) return std::printf("usage: newchars_moves_test <game folder> <moves.bin> [more] -\n"), 2;
  if (!child) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  std::ifstream ef(std::wstring(argv[1]) + L"\\DW6_WIN.exe", std::ios::binary);
  const std::vector<uint8_t> exe{std::istreambuf_iterator<char>(ef), {}};
  if (exe.size() < 0x1000) return std::printf("no exe\n"), 2;
  const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
  if (nt->OptionalHeader.SizeOfImage > kImage) return std::printf("the image is larger than expected\n"), 2;
  const auto* sec = IMAGE_FIRST_SECTION(nt);
  for (int i = 0; i < nt->FileHeader.NumberOfSections; ++i)
    std::memcpy(kExe + sec[i].VirtualAddress, &exe[sec[i].PointerToRawData], sec[i].SizeOfRawData);
  g_vtable[0xB0 / 4] = 0x4E21A0;
  const std::filesystem::path root = std::filesystem::temp_directory_path() / L"dw6_newchars_test";
  std::filesystem::create_directories(root / L"mods\\tests\\orochi_chain\\action\\unit\\motion");
  std::ofstream(root / L"mods\\tests\\orochi_chain\\action\\unit\\motion\\16Ryofu.bin") << "x";
  g_dir = root.wstring() + L"\\";
  dw6::config::Get().test_orochi_chain = 1;
  dw6::game::InstallTestOrochi();
  std::filesystem::remove_all(root);
  CHECK(g_writes == 3);
  for (int i = 2; i < argc - 2; ++i) TestFile(argv[i]);
  std::printf("%d checks, %s\n", g_checks, g_fail ? "FAILED" : "all passed");
  return g_fail != 0;
}
