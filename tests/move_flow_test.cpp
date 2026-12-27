// Offline test of a motion file: which clip and which frame does the game show in each tick?  The game's own code does
// the choosing (FUN_00510730: square, triangle, Musou, on foot and on a horse), the clock and the blends (FUN_004ed0d0
// with its four handlers) and the fall (FUN_005117b0, FUN_00514bb0).  tools/moveset/check_flow.py makes the poses of it.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\move_flow_test.cpp
//      src\game\guest_bullets.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   move_flow_test.exe <game folder> <moves.bin> [frames per tick]
//
// One line per tick: T tick, action, frame, length of the blend, frame in which the new clip waits, action and frame it
// comes out of, the third pose of a blend in a blend with its share, height.  A frame below 0 is the rest of a blend.
#define main guest_bullets_main
#include "guest_bullets_test.cpp"
#undef main

constexpr uint32_t kSquare = 1, kTriangle = 2, kMusou = 8, kMusouHeld = 0x400000;
static float g_clip_data[0x200][8];
static uint32_t g_clips[0x200][4], g_table[0x46];
static uint8_t g_no_skills[0x100], g_attack[0x40], g_move[0x40];
static uint32_t g_move_table[0x20];
static float g_height, g_step = 1.0f, g_gauge = 100.0f;

static float& F(uint32_t o) { return At<float>(g_actor.raw, o); }
static int16_t& S(uint32_t o) { return At<int16_t>(g_actor.raw, o); }
static float Length(int action) { return At<float>(reinterpret_cast<void*>(At<uint32_t>(g_actions, action * 64 + 8)), 0xC) != 0 ? g_clip_data[(At<uint32_t>(g_actions, action * 64 + 8) - Ptr(g_clips)) / 16][4] : 0; }
static void __fastcall Nothing(void*) {}

static bool LoadMoves(const Bytes& d) {
  const auto word = [&](size_t at) { return At<uint32_t>(d.data(), at); };
  if (d.size() < 32 + 0x8000 + 0x3000 || word(4) != 0x8000 || word(8) != 0x3000) return false;
  std::memcpy(g_actions, &d[32], 0x8000);
  std::memcpy(g_attacks[0], &d[32 + 0x8000], 0x3000);
  const size_t bank = 32 + 0x8000 + 0x3000;
  const uint32_t count = word(bank);
  size_t at = bank + ((count + 4) & ~3u) * 4;
  for (uint32_t i = 0; i < 0x200; ++i) {
    const uint32_t size = i < count ? word(bank + 4 + 4 * i) : 0;
    g_clips[i][3] = Ptr(g_clip_data[i]);
    g_clip_data[i][4] = size ? At<float>(d.data(), at + 0x10) * 60.0f : 0.0f;  // the loader counts in frames too
    at += size;
  }
  for (int a = 0; a < 0x200; ++a) At<uint32_t>(g_actions, a * 64 + 8) = Ptr(g_clips[At<uint32_t>(g_actions, a * 64 + 8) & 0x1FF]);
  return at <= d.size() + 0x1000;
}

static void Begin(int action, float frame, float height = 0) {
  std::memset(&g_actor, 0, sizeof g_actor);
  At<uint32_t>(g_actor.raw, 0) = Ptr(g_table);
  At<uint32_t>(g_actor.raw, 0x15C) = Ptr(g_motion[0]);
  At<uint32_t>(g_actor.raw, 0x14C) = Ptr(g_no_skills);
  At<uint32_t>(g_actor.raw, 0x158) = 1;                         // a played officer
  g_actor.raw[0xC] = 16, g_actor.raw[0x11D] = 3, g_actor.raw[0x76] = 1, g_actor.raw[0x17E] = 1;
  for (int o : {0x178, 0x17A, 0x17C, 0x74, 0x8C}) S(o) = -1;
  for (int o : {0x164, 0x16C, 0x170, 0x174}) F(o) = -1.0f;
  F(0x50) = g_step, F(0x104) = F(0x108) = 100.0f, F(0x10C) = F(0x110) = g_gauge;  // life and gauge full
  F(0x18) = F(0x184) = height, F(0x1D8) = 1.0f, F(0x1DC) = -1e6f, F(0xA8) = 360.0f;
  S(0x58) = static_cast<int16_t>(action);
  At<uint32_t>(g_actor.raw, 0x44) = At<uint32_t>(g_actions, action * 64 + 8);
  F(0x48) = frame, F(0x4C) = g_clip_data[(At<uint32_t>(g_actor.raw, 0x44) - Ptr(g_clips)) / 16][4];
  std::memset(g_attack, 0, sizeof g_attack);
  At<uint32_t>(g_attack, 4) = At<uint32_t>(g_move, 4) = Ptr(&g_actor);
}

static void Line(int tick) {
  std::printf("T %d %X %.2f %.2f %.2f %X %.2f %X %.2f %.3f %.1f\n", tick, S(0x58) & 0xFFFF, F(0x48), F(0x5C), F(0x60),
              F(0x48) < 0 ? S(0x74) & 0xFFFF : 0xFFFF, F(0x6C), F(0x48) < 0 ? S(0x8C) & 0xFFFF : 0xFFFF, F(0x7C), F(0x80), g_height);
}
static void Clock() { Call(0x4ED0D0, {0, Ptr(&g_actor)}); }
static void Buttons(uint32_t b) {
  At<uint32_t>(g_actor.raw, 0x98) = b;
  At<uint32_t>(g_actor.raw, 0x80 + 0x14) = b;
  static uint8_t musou;
  if (F(0x48) < F(0x4C)) Call(0x510730, {0, Ptr(g_attack)}, {Ptr(&musou)});  // as the game: not in the last tick
}

// Buttons of one tick, by its number.
template <typename Press>
static void Play(const char* name, int action, float frame, int ticks, Press press) {
  std::printf("S %s\n", name);
  Begin(action, frame);
  for (int t = 0; t < ticks; ++t) {
    Line(t);
    Buttons(press(t));
    Clock();
  }
}

// Triangle or square in the air, at `height` over the ground; the ground is `drop` lower once he has jumped off a ledge.
static constexpr uint32_t kDive = 0x5117B0, kAirBlow = 0x5116D0;
static void Fall(const char* name, float height, float drop, float speed, float frame = 0, uint32_t attack = kDive) {
  std::printf("S %s\n", name);
  Begin(speed > 0 ? 0x17 : 0x18, frame, height);
  F(0x208) = speed, F(0x204) = 5.0f, F(0x1D0) = -drop;
  Call(attack, {Ptr(g_attack)});
  g_height = height;
  int landed = -1;
  for (int t = 0; t < 900; ++t) {
    Line(t);
    if (landed >= 0 && t > landed + 60) break;
    Call(0x514AB0, {0, Ptr(g_move)});
    Call(0x514BB0, {0, Ptr(g_move)});
    Clock();
    if (landed < 0) {
      g_height += F(0x208) * g_step;
      if (S(0x17C) == 0x167 || S(0x17C) == 0x164 || S(0x58) == 0x167 || S(0x58) == 0x164 || S(0x58) == 0) landed = t, g_height = -drop;
    }
    F(0x18) = F(0x184) = g_height;
  }
  g_height = 0;
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 3) return std::printf("arguments\n"), 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  if (!MapExe((std::string(argv[1]) + "\\DW6_WIN.exe").c_str())) return 2;
  if (argc > 4) g_step = static_cast<float>(std::atof(argv[3]));
  if (!LoadMoves(ReadAll(argv[2]))) return std::printf("not a motion file\n"), 2;
  g_motion[0][5] = Ptr(g_actions), g_motion[0][6] = Ptr(g_attacks[0]);
  Ref<float>(0x75C4CC) = g_step;
  Put(0x4FDE20, {0xC2, 0x0C, 0x00});                            // trail of the weapon
  Put(0x4E7CA0, {0xC3});                                        // counts the use of a Musou
  std::memcpy(g_table, reinterpret_cast<void*>(0x71EB44), sizeof g_table);  // the table of a played officer
  g_table[0x44 / 4] = Ptr(&Nothing);                            // his way over the ground
  std::memcpy(g_move_table, reinterpret_cast<void*>(0x71FCD4), 0x54);
  g_move_table[0x28 / 4] = g_move_table[0x2C / 4] = Ptr(&ReturnZero0);  // walls and ledges
  At<uint32_t>(g_move, 0) = Ptr(g_move_table);

  const auto hold = [](uint32_t b) { return [b](int) { return b; }; };
  const auto tap = [](uint32_t b, int every) { return [=](int t) { return t % every ? 0u : b; }; };
  Play("horse square held", 0x44, 20, 400, hold(kSquare));
  for (const int n : {6, 10, 15, 20, 24, 28, 32, 36, 40, 45, 50}) Play(("horse square every " + std::to_string(n)).c_str(), 0x44, 20, 400, tap(kSquare, n));
  Play("horse triangle", 0x44, 20, 150, tap(kTriangle, 1000));
  for (const int n : {1, 2, 3, 4})
    Play(("horse " + std::to_string(n) + " square, triangle").c_str(), 0x44, 20, 300, [=](int t) {
      static int seen, last;
      if (!t) seen = 0, last = 0x44;
      if (S(0x58) != last) last = S(0x58), seen += last >= 0x181 && last <= 0x183;
      return seen >= n ? kTriangle : kSquare;
    });
  // A triangle attack after square hits, triangle pressed again and again: how far does it go?
  for (int a = 0x1C0; a < 0x200; ++a) {
    const uint8_t* r = g_attacks[0] + (a - 0x140) * 64;
    const int parent = At<uint16_t>(const_cast<uint8_t*>(r), 8);
    if (!Length(a) || !(r[0] & 0x40) || parent < 0x140 || parent > 0x14D) continue;
    for (const int n : {4, 8, 12, 20, 30}) {
      char name[64];
      std::snprintf(name, sizeof name, "%X, triangle every %d", a, n);
      Play(name, a, 0, 700, tap(kTriangle, n));
    }
  }
  const auto musou = [](int until) { return [=](int t) { return t < until ? kMusou | kMusouHeld : 0u; }; };
  for (const int n : {1, 20, 60, 100, 200, 2000}) Play(("Musou held " + std::to_string(n)).c_str(), 0, 5, 1400, musou(n));
  for (const int n : {1, 60, 150}) Play(("horse Musou held " + std::to_string(n)).c_str(), 0x44, 5, 700, musou(n));
  g_gauge = 700;
  Play("Musou, long gauge", 0, 5, 1400, musou(2000));
  Play("horse Musou, long gauge", 0x44, 5, 1400, musou(2000));
  g_gauge = 100;
  Fall("low", 30, 0, 0);
  Fall("jump, going up", 60, 0, 12);
  Fall("jump, top", 170, 0, 0);
  Fall("jump, coming down", 60, 0, -12);
  Fall("ledge 600", 170, 600, 0);
  Fall("ledge 3000", 170, 3000, 0);
  for (const int f : {4, 8, 14, 20}) Fall(("jump, frame " + std::to_string(f)).c_str(), 60.0f + 7 * f, 0, 12.0f - f / 2, static_cast<float>(f));
  for (const int f : {0, 4, 8, 14, 20})
    Fall(("jump, square in frame " + std::to_string(f)).c_str(), 60.0f + 7 * f, 0, 12.0f - f / 2, static_cast<float>(f), kAirBlow);
  Fall("jump, square coming down", 60, 0, -12, 0, kAirBlow);
  // From every action: what comes by itself, with square, triangle and the Musou button held?
  for (int a = 0; a < 0x200; ++a) {
    if (!Length(a)) continue;
    const std::pair<const char*, uint32_t> kinds[] = {{"alone", 0}, {"square", kSquare}, {"triangle", kTriangle}, {"musou", kMusouHeld}};
    for (const auto& [kind, buttons] : kinds) {
      if (buttons && a < 0x140) continue;
      std::printf("E %X %s\n", a, kind);
      Begin(a, 0);
      for (int t = 0; t < 700; ++t) {
        Buttons(buttons);
        const float before = F(0x48);
        Clock();
        if (S(0x58) != a || F(0x48) < before) {
          Line(t);
          std::printf("B %.2f\n", before);
          break;
        }
      }
    }
  }
  std::fflush(stdout);
  return 0;
}
