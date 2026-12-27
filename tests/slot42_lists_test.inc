// Part 6 of slot42_test.cpp: the lists of officers (game/slot42_lists.h). The game's own code for officer select, the
// strip of faces and the gallery runs on made-up screens, with the buttons and what it calls outside replaced.

static uint8_t g_screen[0x14000];
static int& At(uint32_t offset) { return *reinterpret_cast<int*>(g_screen + offset); }
static uint8_t* Code(uint32_t va) { return reinterpret_cast<uint8_t*>(va); }
static Regs Call(uint32_t function, Regs in, uint32_t arg = 0) {
  ResetStack();
  g_stack[0] = reinterpret_cast<uint32_t>(&ToExit);
  g_stack[1] = arg;
  g_io = in;
  g_target = function;
  Run();
  return g_io;
}
static void Return(uint32_t va, uint8_t args, int al = -1) {
  uint8_t* c = Code(va);
  if (al >= 0) *c++ = 0xB0, *c++ = static_cast<uint8_t>(al);
  *c++ = 0xC2, *c++ = args, *c = 0;
}
enum { kEax = 0x05, kEdx = 0x15, kEsi = 0x35 };
static void Note(uint32_t va, uint8_t reg, int* to, uint8_t args) {  // mov [to],reg; mov al,1; ret args
  uint8_t* c = Code(va);
  *c++ = 0x89, *c++ = reg, *reinterpret_cast<int**>(c) = to;
  Return(va + 6, args, 1);
}

// ---- what the lists should be, worked out on its own ------------------------------------------------------------
static std::vector<int> g_table[4];  // officers of a kingdom, in the order of the table
static bool g_long;
static bool Open(int officer) { return LiveRecord(officer)[0xA4] != 0; }
static void ExpectLists() {
  int all = 0;
  for (int k = 0; k < 4; ++k) {
    g_table[k].clear();
    for (int i = 0; i < 13; ++i) if (Code(0x716A2C)[k * 13 + i] < 41) g_table[k].push_back(Code(0x716A2C)[k * 13 + i]), ++all;
  }
  for (int g = 0; g < g_top; ++g) {
    auto& row = g_table[kGuestTable[g].kingdom];
    if (On(g) && row.size() < 16 && all < 52) row.push_back(41 + g), ++all;
  }
  g_long = false;
  for (const auto& row : g_table) g_long |= row.size() > 13;
}
static int KingdomOf(int officer) {
  for (int k = 0; k < 4; ++k) for (int o : g_table[k]) if (o == officer) return k;
  return 4;
}
struct Rows { std::vector<int> kingdom; std::vector<std::vector<int>> officer; };
static Rows SelectExpected(int other) {
  Rows r;
  for (int o = 0; o < g_nobody; ++o) {
    const int k = KingdomOf(o);
    if (o == other || k == 4 || !Open(o)) continue;
    size_t row = std::find(r.kingdom.begin(), r.kingdom.end(), k) - r.kingdom.begin();
    if (row == r.kingdom.size()) r.kingdom.push_back(k), r.officer.emplace_back();
    r.officer[row].push_back(o);
  }
  return r;
}
static bool SameRows(const Rows& r, uint32_t rows, uint32_t counts, uint32_t cells) {
  bool same = At(rows) == static_cast<int>(r.officer.size());
  for (size_t i = 0, start = 0; same && i < r.officer.size(); start += r.officer[i++].size()) {
    same = At(counts + i * 4) == static_cast<int>(r.officer[i].size());
    for (size_t j = 0; same && j < r.officer[i].size(); ++j)
      same = At(cells + ((g_long ? start : i * 13) + j) * 4) == r.officer[i][j];
  }
  return same;
}

// ---- officer select ------------------------------------------------------------------------------------------------
constexpr uint32_t kStrip = 0x8334;
static int g_shown, g_named, g_model, g_asked, g_other_look, g_info;
static uint32_t g_steps;
static void Press(int player, uint32_t held, uint32_t pressed, uint32_t repeat) {
  for (int p = 0; p < 2; ++p) {
    const uint32_t at = 0x75BEE8 + p * 0x140;
    *reinterpret_cast<uint32_t*>(at) = p == player ? held : 0x1000;  // the other player's buttons do nothing
    *reinterpret_cast<uint32_t*>(at + 0x10) = p == player ? pressed : 8;
    *reinterpret_cast<uint32_t*>(at + 0x18) = p == player ? repeat : 0x4000;
  }
  At(kStrip + 0x480) = 2;
  g_shown = g_named = g_model = g_asked = g_other_look = g_info = -1;
  Call(0x5A7C50, {1, 2, 3, 4, 5, 6, 7, 0}, reinterpret_cast<uint32_t>(g_screen));
  CHECK(g_out_esp == g_saved_esp - 128 + 8 && g_io.edi == 1 && g_io.esi == 2 && g_io.ebp == 3 && g_io.ebx == 4);
  ++g_steps;
}
static Rows OpenSelect(int player, int first, int second) {
  std::memset(g_screen, 0xA5, sizeof(g_screen));
  At(0x14) = 2, At(0x18) = first, At(0x1C) = second, At(0x2C) = 0, At(0x30) = player;
  Call(0x5A7AA0, {reinterpret_cast<uint32_t>(g_screen), 2, 3, 4, 5, 6, 7, 0});
  const Rows r = SelectExpected(player ? first : g_nobody);
  const bool same = SameRows(r, 0x34, 0x38, 0x58) && SameRows(r, kStrip + 0x48C, kStrip + 0x7B0, kStrip + 0x7C0);
  CHECK(same);
  for (size_t i = 0; i < r.kingdom.size(); ++i) CHECK(At(0x48 + i * 4) == r.kingdom[i] && At(kStrip + 0x490 + i * 4) == r.kingdom[i]);
  CHECK(At(kStrip + 0x4A0) == At(0x128) && At(kStrip + 0x890) == At(0x12C + At(0x128) * 4) && At(kStrip + 0x480) == 0);
  // It opens on this player's officer, or on Zhao Yun if he is not in the lists.
  const int own = player ? second : first, wanted = KingdomOf(own) != 4 && Open(own) && !(player && own == first) ? own : 10;
  const int row = At(0x128);
  CHECK(row < static_cast<int>(r.officer.size()));
  if (Open(wanted) && !(player && first == wanted)) CHECK(r.officer[row][At(0x12C + row * 4)] == wanted);
  // The second half of the opening shows him.
  At(0x2C) = 0x28;
  Call(0x5A7AA0, {reinterpret_cast<uint32_t>(g_screen), 2, 3, 4, 5, 6, 7, 0});
  CHECK(At(0x68C8) == r.officer[row][At(0x12C + row * 4)] && At(0x28) == 1);
  return r;
}
static void SelectTest() {
  Return(0x4097C0, 0, 1);
  for (uint32_t va : {0x59C290u, 0x559AF0u, 0x409810u}) Return(va, va == 0x409810 ? 0 : 4);
  for (uint32_t va : {0x59D7A0u, 0x59BC50u, 0x5A9160u, 0x550500u}) Return(va, 0);
  Note(0x5A88C0, kEdx, &g_shown, 0);
  Note(0x5A7A10, kEax, &g_named, 8);
  Note(0x5A8B80, kEax, &g_model, 0);
  Note(0x5A8460, kEsi, &g_asked, 0);
  Note(0x5A8490, kEax, &g_other_look, 0);
  Note(0x5A84E0, kEax, &g_info, 0);
  g_steps = 0;
  int longest = 0, screens = 0;
  const auto walk = [&](const Rows& r, int player) {
    const int rows = static_cast<int>(r.officer.size());
    const auto place = [&] { return At(0x12C + At(0x128) * 4); };
    const auto now = [&] { return r.officer[At(0x128)][place()]; };
    for (int i = 0; i < rows; ++i) {
      const int row = At(0x128), n = static_cast<int>(r.officer[row].size());
      longest = std::max(longest, n);
      for (const uint32_t way : {0x4000u, 0x2000u})
        for (int step = 0; step < n + 2; ++step) {  // once around, and over both ends
          const int want = (place() + (way == 0x4000 ? 1 : n - 1)) % n;
          Press(player, 0, 0, way);
          CHECK(At(0x128) == row && place() == want && At(kStrip + 0x890) == want && At(kStrip + 0x4A0) == row);
          if (n > 1) CHECK(g_shown == r.officer[row][want] && g_named == g_shown);
        }
      // From the last place to the next kingdom, which may have fewer officers.
      for (int j = 0; j < n && place() != n - 1; ++i) Press(player, 0, 0, 0x4000);
      const int last = now();
      Press(player, 0, 2, 0);
      CHECK(g_asked == last && g_other_look == last && g_model == last);
      Press(player, 0, 1, 0);
      CHECK(g_info == last && g_named == last && g_shown == g_nobody && At(0x28) == 3);
      Press(player, 0, 8, 0);
      CHECK(At(0x18 + player * 4) == last && At(0x28) == 2);
      const int next = (row + 1) % rows;
      Press(player, 0x1000, 0, 0);
      CHECK(At(0x128) == next && g_shown == now() && g_named == now() && At(kStrip + 0x4A0) == next && At(kStrip + 0x890) == place());
      Press(player, 0x800, 0, 0);
      CHECK(At(0x128) == row && now() == last && g_shown == last);
      Press(player, 0x1000, 0, 0);
    }
  };
  std::vector<uint8_t> locks;
  for (int o = 0; o < g_nobody; ++o) locks.push_back(LiveRecord(o)[0xA4]), LiveRecord(o)[0xA4] = o < 41 || On(o - 41);
  walk(OpenSelect(0, 10, 0), 0), ++screens;
  // Two players: the first one's officer is not in the second one's lists.
  for (int o = 0; o < g_nobody; ++o) {
    if (KingdomOf(o) == 4) continue;
    walk(OpenSelect(0, o, 0), 0);
    walk(OpenSelect(1, o, o == 0 ? 1 : 0), 1);
    screens += 2;
  }
  // Fewer unlocked: every length of the longest row, and kingdoms with one officer or with none.
  for (int k = 0; k < 4; ++k) {
    for (size_t gone = 1; gone <= g_table[k].size(); ++gone) {
      if (g_table[k][gone - 1] == 10) break;
      LiveRecord(g_table[k][gone - 1])[0xA4] = 0;
      walk(OpenSelect(0, g_table[k].back(), 0), 0);
      walk(OpenSelect(1, 10, g_table[k].back()), 1);
      screens += 2;
    }
    for (int o : g_table[k]) LiveRecord(o)[0xA4] = 1;
  }
  size_t most = 0;
  for (const auto& row : g_table) most = std::max(most, row.size());
  CHECK(longest == static_cast<int>(most));
  std::printf("officer select: %d screens, %u buttons, longest row %d\n", screens, g_steps, longest);

  // With nobody added in the lists: as the game's own function does it.
  if (g_long) {
    static uint8_t stock[0x200];
    for (int o = 41; o < g_nobody; ++o) LiveRecord(o)[0xA4] = 0;
    for (int player = 0; player < 2; ++player)
      for (int o = 0; o < 41; ++o) {
        for (int c = 0; c < 41; ++c) LiveRecord(c)[0xA4] = c == 10 || (c * 7 + o) % 5 != 0;
        for (int own = 0; own < 2; ++own) {
          std::memset(g_screen, 0xA5, sizeof(g_screen));
          At(0x18) = own ? 7 : o, At(0x1C) = own ? o : 7, At(0x30) = player;
          Call(0x5A7890, {1, reinterpret_cast<uint32_t>(g_screen), 3, 4, 5, 6, 7, 0});
          std::memcpy(stock, g_screen, sizeof(stock));
          At(0x2C) = 0;
          Call(0x5A7AA0, {reinterpret_cast<uint32_t>(g_screen), 2, 3, 4, 5, 6, 7, 0});
          CHECK(!std::memcmp(stock + 0x34, g_screen + 0x34, 0x24) && !std::memcmp(stock + 0x128, g_screen + 0x128, 0x18 - 4));
          int start = 0;
          for (int row = 0; row < At(0x34); start += At(0x38 + row++ * 4))
            CHECK(!std::memcmp(stock + 0x58 + row * 52, g_screen + 0x58 + start * 4, At(0x38 + row * 4) * 4));
        }
      }
  }
  for (int o = 0; o < g_nobody; ++o) LiveRecord(o)[0xA4] = locks[o];
}

// Every place that reads a cell: as before with full rows, and the sum of the rows before with any other.
static void CellSites() {
  if (!g_long) {  // not one byte is changed then
    for (const auto& s : kListSites) CHECK(!std::memcmp(Code(s.va), s.bytes, s.len));
    CHECK(*Code(0x423490) == 0x53);
    return;
  }
  for (const auto& s : kListSites) {
    const std::string name = s.name;
    const bool select = !name.rfind("SELECTCELL", 0), gallery = !name.rfind("GALLERYCELL", 0);
    if (!select && !gallery && name != "STRIPFILL" && name != "STRIPROW") continue;
    const uint32_t counts = select ? 0x38 : name == "GALLERYCELL1" ? 0x2510 : gallery ? 0x9BC : 0x7B0;
    for (int variant = 0; variant < 3; ++variant)
      for (int row = 0; row < 4; ++row) {
        static const int kCounts[3][4] = {{13, 13, 13, 13}, {11, 16, 9, 14}, {15, 0, 1, 16}};
        std::memset(g_screen, 0, 0x3000);
        for (int i = 0; i < 4; ++i) At(counts + i * 4) = kCounts[variant][i];
        int start = 0;
        for (int i = 0; i < row; ++i) start += kCounts[variant][i];
        const auto base = reinterpret_cast<uint32_t>(g_screen), r = static_cast<uint32_t>(row);
        static int cell = 77;
        Regs in = {base, base, base, 4, r, r, r, 0};
        const uint8_t* b = reinterpret_cast<const uint8_t*>(s.bytes);
        const bool from_ecx = b[0] == 0x8B && b[1] == 0xC1;  // mov eax,ecx
        if (from_ecx) in.eax = 99;
        else if (select || gallery) in.ecx = 99;
        if (b[0] == 0x6B && select) in.eax = 5;              // imul edx,edx,13; add eax,edx
        if (name == "STRIPFILL") in = {r, 2, 3, 4, reinterpret_cast<uint32_t>(&cell), 6, base, 0};
        if (name == "STRIPROW") in = {base, 2, 3, 4, 5, 6, r, 0};
        ResetStack();
        const Regs now = RunSite(s, false, in);
        CHECK(g_out_esp == g_saved_esp - 128 && g_stack[0] == 0x1000 && g_stack[9] == 0x1009);
        Regs old = RunSite(s, true, in);
        const uint32_t was = 13 * r, is = static_cast<uint32_t>(start);
        for (uint32_t* reg : {&old.edi, &old.edx, &old.ecx, &old.eax})  // the stock result, with the other start
          if (*reg == was && !(reg == &old.edi && name != "STRIPFILL") && (from_ecx || name == "STRIPROW" ? reg == &old.eax
              : name == "STRIPFILL" ? reg == &old.edi : b[0] == 0x6B ? reg == &old.edx : reg == &old.ecx)) *reg = is;
        if (b[0] == 0x6B && select) old.eax = 5 + is;
        if (std::memcmp(&now, &old, 28)) ++g_fail, std::printf("FAIL %s row %d of %d\n", s.name, row, variant);
      }
  }
}

// ---- the strip of faces ----------------------------------------------------------------------------------------------
struct Quad { uint8_t head[4], flags, kind, pad[2]; uint32_t texture; float u0, v0, u1, v1; uint8_t colour[3], alpha; float x0, y0, x1, y1, more; };
struct Strip {
  alignas(16) uint8_t b[0x900];
  int& at(uint32_t o) { return *reinterpret_cast<int*>(b + o); }
  void Set(const std::vector<int>& officers) {
    std::memset(b, 0xAB, sizeof(b));
    b[0x488] = 1;
    at(0x48C) = 2, at(0x490) = 1, at(0x494) = 2;
    at(0x7B0) = 5, at(0x7B4) = static_cast<int>(officers.size()), at(0x7B8) = at(0x7BC) = 0;
    for (int i = 0; i < 52; ++i) at(0x7C0 + i * 4) = 41;
    for (size_t i = 0; i < officers.size(); ++i) at(0x7C0 + (5 + i) * 4) = officers[i];
    at(0x4A0) = 1;
  }
  std::vector<Quad> Draw() {
    static struct { uint8_t before[0x2010]; uint32_t* end; int count; } list, *shared = &list;
    static uint32_t pairs[64];
    *reinterpret_cast<void**>(0x75C52C) = shared;
    std::memset(pairs, 0xEE, sizeof(pairs));
    list.end = pairs, list.count = 0;
    Call(0x55C960, {1, 2, 3, 4, 5, 6, reinterpret_cast<uint32_t>(b), 0});
    Call(0x55CA30, {1, 2, 3, 4, reinterpret_cast<uint32_t>(b), 6, 7, 0});
    std::vector<Quad> drawn;
    CHECK((!list.count || *list.end == 0) && list.end == pairs + 2 * list.count);
    if (at(0x480) == 11) {
      CHECK(list.count == 0);
      return drawn;
    }
    CHECK(list.count == (at(0x7B4) > 13 ? 3 : 2) && pairs[0] == reinterpret_cast<uint32_t>(b));
    CHECK(pairs[2 * list.count - 2] == reinterpret_cast<uint32_t>(b) + 0x4A4 && pairs[2 * list.count - 1] == reinterpret_cast<uint32_t>(b) + 0x7B0);
    for (int i = 1; i < list.count; ++i)
      for (auto* q = reinterpret_cast<Quad*>(pairs[2 * i]); q != reinterpret_cast<Quad*>(pairs[2 * i + 1]); ++q)
        if (!(q->flags & 0x80)) drawn.push_back(*q);
    return drawn;
  }
};
static_assert(sizeof(Quad) == 0x34);
static uint32_t g_textures[64];
static void WriteStrip(const wchar_t* name, const std::vector<Quad>& drawn) {
  std::ofstream f(g_dir + name);
  for (const Quad& q : drawn)
    f << q.texture - 0x1000 << ' ' << q.u0 << ' ' << q.v0 << ' ' << q.u1 << ' ' << q.v1 << ' ' << q.x0 << ' ' << q.y0 << ' ' << q.x1 << ' ' << q.y1
      << ' ' << static_cast<int>(q.alpha) << ' ' << static_cast<int>(q.kind) << '\n';
}
static void StripTest() {
  static struct { uint32_t f[8]; } pack, *packs = &pack;
  for (uint32_t i = 0; i < 64; ++i) g_textures[i] = 0x1000 + i;
  pack.f[4] = reinterpret_cast<uint32_t>(g_textures);
  *reinterpret_cast<void**>(0x75C588) = &packs;
  // The part of its tick after the faces' background: push ebp; mov ebp,esp; push ebx/esi/edi; mov edi,eax; jmp 55D386
  const uint8_t begin[] = {0x55, 0x8B, 0xEC, 0x53, 0x56, 0x57, 0x8B, 0xF8};
  std::memcpy(Code(0x55CAD0), begin, sizeof(begin));
  Jump(Code(0x55CAD0) + sizeof(begin), Code(0x55D386));
  static Strip all, part;
  if (!g_long) return;
  std::vector<int> wu;
  for (const auto& row : g_table) if (row.size() > 13) wu = row;
  for (int o = 0; wu.size() < 16; ++o) if (std::find(wu.begin(), wu.end(), o) == wu.end()) wu.push_back(o);
  uint32_t frames = 0, quads = 0;
  for (const uint32_t textures : {45u, 41u})
    for (int n = 14; n <= 16; ++n)
      for (const int from : {0, n - 13}) {  // the first 13 of them, and the last 13, as a row of the game's own
        pack.f[2] = textures;
        const std::vector<int> officers(wu.begin(), wu.begin() + n);
        all.Set(officers);
        part.Set({officers.begin() + from, officers.begin() + from + 13});
        const float step = 44.0f * 12 / static_cast<float>(n - 1);
        const auto choose = [&](int place) {
          all.at(0x890) = place;
          part.at(0x890) = place >= from && place < from + 13 ? place - from : 13;
        };
        const auto frame = [&](float open) {
          ++frames;
          std::vector<Quad> a = all.Draw(), b = part.Draw(), seen;
          std::vector<bool> places(n);
          CHECK(all.at(0x480) == part.at(0x480) && all.at(0x484) == part.at(0x484) && all.at(0x8C8) == part.at(0x8C8));
          const int state = all.at(0x480), chosen = all.at(0x890);
          if (state == 11) {
            CHECK(a.empty() && b.empty());
            return;
          }
          // Every place has one face; the chosen one is the last, before its frame.
          CHECK(a.size() == static_cast<size_t>(n) + (state == 2 && chosen < n));
          quads += static_cast<uint32_t>(a.size());
          for (const Quad& q : a) {
            const float x = (q.x0 + q.x1) / 2;
            const int place = static_cast<int>(std::lround((x - 300) / step / open));
            CHECK(place >= 0 && place < n && std::fabs(x - 300 - static_cast<float>(place) * step * open) < 0.01f);
            if (place < 0 || place >= n) return;
            const bool is_frame = state == 2 && &q == &a.back() && chosen < n;
            if (is_frame) {
              CHECK(place == chosen && a[a.size() - 2].x0 > q.x0 && a[a.size() - 2].x1 < q.x1);
            } else {
              CHECK(!places[place]);
              places[place] = true;
            }
            if (place < from || place >= from + 13) continue;
            const float move = 300 + static_cast<float>(place - from) * 44 * open - x;
            seen.push_back(q);
            seen.back().x0 += move, seen.back().x1 += move;
          }
          bool same = seen.size() == b.size();
          for (size_t i = 0; same && i < b.size(); ++i) {
            Quad q = seen[i];
            same = std::fabs(q.x0 - b[i].x0) < 0.02f && std::fabs(q.x1 - b[i].x1) < 0.02f;
            q.x0 = b[i].x0, q.x1 = b[i].x1;
            for (float Quad::* f : {&Quad::u0, &Quad::v0, &Quad::u1, &Quad::v1, &Quad::y0, &Quad::y1}) {
              same &= std::fabs(q.*f - b[i].*f) < 0.0005f * std::max(1.0f, std::fabs(q.*f));
              q.*f = b[i].*f;
            }
            same &= std::abs(q.alpha - b[i].alpha) <= 1;
            q.alpha = b[i].alpha;
            same &= !std::memcmp(&q, &b[i], sizeof(q));
          }
          if (!same && ++g_fail < 20)
            std::printf("FAIL strip: %d officers from %d, state %d, time %d, chosen %d\n", n, from, state, all.at(0x484), chosen);
        };
        const auto opening = [&](int state, int first) {
          for (Strip* s : {&all, &part}) {
            s->at(0x480) = state, s->at(0x484) = first, s->at(0x8C8) = 0;
            std::memset(s->b + 0x894, 0, 52);
          }
          choose(n - 1);
        };
        const auto sine = [](int t) { return std::sin(static_cast<float>(t) / 14 * 1.5707964f); };
        opening(0, 0x22);  // before that everything is in one place: not told apart here
        for (int t = 0x23; t < 0x30; ++t) frame(sine(t - 0x22));
        for (int turn = 0; turn < 3; ++turn)
          for (int i = 0; i < n; ++i) {
            choose(turn == 1 ? n - 1 - i : (i * 5) % n);
            for (int t = 0; t < (turn == 2 ? 20 : 3); ++t) frame(1);
          }
        if (n == 14 && from == 0 && textures == 45) {
          choose(13);
          for (int t = 0; t < 30; ++t) frame(1);
          WriteStrip(L"wu14.txt", all.Draw()), part.Draw();
          choose(6);
          for (int t = 0; t < 30; ++t) frame(1);
          WriteStrip(L"wu14b.txt", all.Draw()), WriteStrip(L"wu13.txt", part.Draw());
        }
        for (Strip* s : {&all, &part}) s->at(0x480) = 1, s->at(0x484) = 0;
        for (int t = 1; t < 26; ++t) frame(1);
        opening(10, 0);
        for (int t = 1; t < 14; ++t) frame(sine(t));
        for (int t = 0; t < 3; ++t) frame(1);
        // At the first moment of both openings they are all at the first place.
        opening(10, -1);
        for (const Quad& q : all.Draw()) CHECK(std::fabs((q.x0 + q.x1) / 2 - 300) < 0.01f && q.alpha == 0);
        opening(0, 5);
        for (const Quad& q : all.Draw()) CHECK(std::fabs((q.x0 + q.x1) / 2 - 300) < 0.01f && q.alpha == 0);
      }
  // A row of the game's own behind the 14 of Wu is drawn by its own code, from the cells behind them.
  all.Set({wu.begin(), wu.begin() + 14});
  all.at(0x7B8) = 3, all.at(0x48C) = 3, all.at(0x4A0) = 2, all.at(0x480) = 2, all.at(0x890) = 13, all.at(0x8C8) = 0;
  for (int i = 0; i < 3; ++i) all.at(0x7C0 + (19 + i) * 4) = 20 + i;
  std::memset(all.b + 0x894, 0, 52);
  const int keep = all.at(0x7B4);
  all.at(0x7B4) = 13;  // Draw() counts the lists by it
  all.at(0x7B0) = 6;
  const auto drawn = all.Draw();
  CHECK(drawn.size() == 3 && keep == 14);
  for (int i = 0; i < static_cast<int>(drawn.size()); ++i) CHECK(drawn[i].u0 == static_cast<float>(i) * 0.25f && drawn[i].texture == 0x1000 + 33);
  std::printf("strip of faces: %u frames, %u faces\n", frames, quads);
}

// ---- gallery -----------------------------------------------------------------------------------------------------------
static int g_viewed;
static void GalleryTest() {
  if (g_top <= 2) {  // Meng Huo and Orochi alone: nothing in the gallery is changed
    CHECK(*Code(0x5E25B0) == 0x8B && *Code(0x5E3500) == 0x53 && *Code(0x5E20ED + 1) == 0x0E);
    return;
  }
  constexpr uint32_t kViewer = 0x1B54;
  const auto base = reinterpret_cast<uint32_t>(g_screen);
  std::vector<uint8_t> locks;
  for (int o = 0; o < g_nobody; ++o) locks.push_back(LiveRecord(o)[0xA4]), LiveRecord(o)[0xA4] = o < 41 || On(o - 41);
  Return(0x5A4D10, 0);  // and EAX stays 0: no second button
  uint8_t normal[16];
  std::memcpy(normal, Code(0x5E2440), 16);
  int opened = 0;
  g_steps = 0;
  for (int locked = -1; locked < g_nobody; ++locked) {
    if (locked == 10) continue;
    if (locked >= 0) LiveRecord(locked)[0xA4] = 0;
    Rows r;
    for (int k = 0; k < 4; ++k) {
      r.officer.emplace_back();
      for (int o : g_table[k]) if (Open(o)) r.officer[k].push_back(o);
    }
    for (int first = 0; first < g_nobody; ++first) {
      if (KingdomOf(first) == 4 || !Open(first)) continue;
      if (locked >= 0 && first != 10 && first != (locked + 1) % 41) continue;
      std::memset(g_screen, 0xA5, sizeof(g_screen));
      At(0x1B48) = 0;
      std::memcpy(Code(0x5E2440), normal, 16);
      Call(0x5E2E20, {base, 2, 3, 4, 5, 6, static_cast<uint32_t>(first), 0});
      CHECK(g_out_esp == g_saved_esp - 128 + 4 && g_io.edi == base && g_io.esi == 2 && g_io.ebx == 4);
      const int row = At(kViewer + 0x8D4), place = At(kViewer + 0x8D8 + row * 4);
      if (!SameRows(r, kViewer + 0x9B8, kViewer + 0x9BC, kViewer + 0x8E8) || !SameRows(r, kViewer + 0x48C, kViewer + 0x7B0, kViewer + 0x7C0))
        ++g_fail, std::printf("FAIL gallery lists, %d locked\n", locked);
      CHECK(r.officer[row][place] == first && At(kViewer + 0x4A0) == row && At(kViewer + 0x890) == place && At(0x1B50) == first);
      CHECK(At(kViewer + 0x480) == 0 && g_screen[kViewer + 0x8CC] == 1 && At(kViewer + 0x8C4) == 0);
      ++opened;
      if (locked >= 0 || (first != 10 && first < 41)) continue;
      // Around every row and through the kingdoms.
      Note(0x5E2440, kEax, &g_viewed, 0);
      At(0x1301C) = 1, At(0x2424) = 2;
      const auto press = [&](uint32_t held, uint32_t repeat) {
        *reinterpret_cast<uint32_t*>(0x75BEE8) = held, *reinterpret_cast<uint32_t*>(0x75BEF8) = 0, *reinterpret_cast<uint32_t*>(0x75BF00) = repeat;
        At(kViewer + 0x480) = 2;
        g_viewed = -1;
        Call(0x5E2EB0, {1, 2, 3, 4, 5, 6, base, 0});
        CHECK(g_out_esp == g_saved_esp - 128 + 4 && g_io.edi == 1 && g_io.esi == 2 && g_io.ebp == 3 && g_io.ebx == 4);
        ++g_steps;
      };
      for (int k = 0; k < 8; ++k) {
        const int at = At(kViewer + 0x8D4), n = static_cast<int>(r.officer[at].size());
        for (int i = 0; i < n; ++i) {
          const int was = At(kViewer + 0x8D8 + at * 4), want = k < 4 ? was + 1 : was - 1;  // this screen stops at the ends
          press(0, k < 4 ? 0x4000 : 0x2000);
          const int is = At(kViewer + 0x8D8 + at * 4);
          CHECK(g_viewed == (want < 0 || want >= n ? -1 : r.officer[at][want]) && is == std::clamp(want, 0, n - 1) && At(kViewer + 0x890) == is);
        }
        press(0x1000, 0);
        const int to = (at + 1) % 4;
        CHECK(At(kViewer + 0x8D4) == to && g_viewed == r.officer[to][At(kViewer + 0x8D8 + to * 4)] && At(kViewer + 0x4A0) == to);
      }
    }
    if (locked >= 0) LiveRecord(locked)[0xA4] = 1;
  }
  std::memcpy(Code(0x5E2440), normal, 16);

  // The pages: every officer in the lists once, forwards and back, as the game goes through its own.
  LiveRecord(5)[0xA4] = LiveRecord(g_table[1].back())[0xA4] = 0;
  std::memset(g_screen, 0xA5, sizeof(g_screen));
  const uint32_t site = 0x5E20ED;
  Call(site + 5 + *reinterpret_cast<uint32_t*>(Code(site) + 1), {1, 2, 3, 4, 5, 6, 7, 0}, base);
  CHECK(g_out_esp == g_saved_esp - 128 + 8 && At(0x131A8) == static_cast<int>(0xA5A5A5A5));
  std::vector<int> flat;
  for (const auto& row : g_table) flat.insert(flat.end(), row.begin(), row.end());
  for (int page = 0; page < 6; ++page) {
    std::vector<int> there;
    for (int o : flat) if (Open(o) && (o < 41 ? At(0x13104 + o * 4) >> page & 1 : page < 4)) there.push_back(o);
    CHECK(there.size() >= 1 || page == 5);
    At(0x13014) = page;
    for (size_t i = 0; i < there.size(); ++i)
      for (uint32_t forward : {1u, 0u, 0xCC00u}) {
        At(0x13020) = there[i];
        const Regs out = Call(0x5E25B0, {1, base, 3, 4, 5, 6, 7, 0}, forward);
        CHECK(static_cast<int>(out.eax) == there[(i + (forward & 0xFF ? 1 : there.size() - 1)) % there.size()]);
        CHECK(g_out_esp == g_saved_esp - 128 + 8 && out.edi == 1 && out.esi == base && out.ebp == 3 && out.ebx == 4);
      }
  }
  static uint8_t menu[0x1B00];
  // The menu of his pages: like that of an officer with the same ones, and officer 0's stay.
  for (int g = 0; g < g_top; ++g) {
    if (KingdomOf(41 + g) == 4) continue;
    uint8_t his[0x10], same[0x10];
    const int zero = At(0x13104);
    std::memset(g_screen + 0x13050, 0xA5, 16);
    *reinterpret_cast<uint8_t**>(g_screen + 0x1300C) = menu;
    Call(0x5E3500, {1, 2, 3, 4, base, 6, static_cast<uint32_t>(41 + g), 0});
    CHECK(At(0x13104) == zero && g_out_esp == g_saved_esp - 128 + 4 && g_io.edi == 1 && g_io.esi == 2 && g_io.ebp == 3 && g_io.ebx == 4);
    std::memcpy(his, g_screen + 0x13050, 16);
    std::memset(g_screen + 0x13050, 0xA5, 16);
    At(0x13104 + 5 * 4) = Open(41 + g) ? 0x0F : 0;
    Call(0x5E3500, {1, 2, 3, 4, base, 6, 5, 0});
    std::memcpy(same, g_screen + 0x13050, 16);
    CHECK(!std::memcmp(his, same, 16));
  }
  for (int o = 0; o < g_nobody; ++o) LiveRecord(o)[0xA4] = locks[o];
  std::printf("gallery: %d times opened, %u buttons, %zu officers in the pages\n", opened, g_steps, flat.size());
}

static void ListsTest() {
  ExpectLists();
  *reinterpret_cast<uint8_t**>(0x75C600) = live;
  size_t in_lists = 0;
  for (const auto& row : g_table) in_lists += row.size();
  std::printf("officer lists: %zu + %zu + %zu + %zu = %zu\n", g_table[0].size(), g_table[1].size(), g_table[2].size(), g_table[3].size(), in_lists);
  for (int o = 0; o < g_nobody + 2; ++o) CHECK(Kingdom(o) == KingdomOf(o));
  CellSites();
  SelectTest();
  StripTest();
  GalleryTest();
}
