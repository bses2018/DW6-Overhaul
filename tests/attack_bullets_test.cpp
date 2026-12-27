// Offline test of a motion file: which bullets do its attacks really make, and in which frame?  Every action from 0x140
// is played frame by frame through the game's own code: FUN_00520010 opens the channels, FUN_0051e240 makes the bullets.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\attack_bullets_test.cpp
//      src\game\guest_bullets.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   attack_bullets_test.exe <game folder> <BulletData.bin> <moves.bin> [step]
//     step: frames per tick, 1 without it
//   attack_bullets_test.exe <game folder> <BulletData.bin> <moves.bin> <bullets.bin> <hands> <empty work folder>
//     hands: the joints of the attacks, made by a kit tool (tools/wo3u/orochi_bullets.py hands)
//     - for <bullets.bin>: a set that shoots with rows of the game (tools/newchars/kit.py hands); without the part on pictures
//
// FAIL: a record names a bullet for an open channel and the officer makes none.  The scene is the one of
// guest_bullets_test.  The first form has one bone, so it says nothing about places and directions, and the row is the
// game's.  The second form also flies the bullets of each attack that the file `hands` knows: where they start, where
// they go, and how far from the officer they still hit, in 24 directions (0 = where he looks, 90 = to his left, +x).
// It also runs the game's code that starts and ends the picture of each own row, with and without flag 18: the bullets
// and their hits must stay the same, and no picture may be left when the bullet has ended, in whatever way.
#define main guest_bullets_main
#include "guest_bullets_test.cpp"
#undef main

#include <cmath>
#include <map>

static float g_step = 1.0f;
static void SetFrame(int action, float frame) {
  At<int16_t>(g_actor.raw, 0x58) = static_cast<int16_t>(action);
  At<float>(g_actor.raw, 0x50) = g_step;
  At<float>(g_actor.raw, 0x48) = frame;
}
static bool Opens() { return Call(0x520010, {Ptr(&g_actor), 0, 0, 0, 0, 0}, {Ptr(g_context)}) & 0xFF; }

static int CountAll() {
  int named = 0, dead = 0;
  for (int i = 0; i < 192; ++i) {
    uint8_t* r = g_attacks[1] + i * 0x40;
    if (r[0x28] == 0xFF && r[0x2B] == 0xFF) continue;
    uint8_t old[0x40];
    std::memcpy(old, r, sizeof old);
    // The weapons (types 0-7) and the partner of a throw (27) need objects: a body part instead, the frames stay the same.
    for (int at : {0x0C, 0x1A})
      if (r[at] < 8 || r[at] == 0x1B) r[at] = 0x18;
    SetActor(1, 0);
    std::string line[2];
    int count[2] = {};
    for (int tick = 0; tick * g_step < 256; ++tick) {
      SetFrame(0x140 + i, tick * g_step);
      if (!Opens()) continue;
      for (int c = 0; c < 2; ++c) {  // one channel at a time tells whose bullet it is
        const uint8_t open = g_context[0x14 + c], rest = g_context[0x15 - c];
        if (!open) continue;
        g_context[0x15 - c] = 0;
        std::memset(g_list, 0, sizeof g_list);
        Attack(kFromBody);
        g_context[0x15 - c] = rest;
        for (int b = 0; Bullet(b); ++b, ++count[c]) {
          CHECK(NumberOf(b) == r[c ? 0x2B : 0x28] || NumberOf(b) > 256);
          if (count[c] < 8) line[c] += " " + std::to_string(tick * g_step).substr(0, 5);
        }
      }
    }
    for (int c = 0; c < 2; ++c) {
      const int row = r[c ? 0x2B : 0x28];
      if (row == 0xFF) continue;
      ++named, dead += !count[c];
      std::printf("%s action %X channel %d row %3d: %d in frame%s%s\n", count[c] ? "    " : "FAIL", 0x140 + i, c + 1, row, count[c],
                  line[c].c_str(), count[c] > 8 ? " ..." : "");
    }
    std::memcpy(r, old, sizeof old);
  }
  std::printf("%d named, %d made, %d without a bullet\n", named, named - dead, dead);
  return dead;
}

// ---- with his joints -----------------------------------------------------------------------------------------------
struct Joints { float m[64][16]; };
static std::map<std::pair<int, int>, const Joints*> g_joints;
static void __fastcall Thin(Actor* e, void*, float* out) {  // so that only the size of the bullet counts
  std::memcpy(out, e->raw + 0x14, 16);
  out[4] = 180.0f, out[5] = 1.0f;
}
static bool LoadJoints(const Bytes& d) {
  constexpr size_t kOne = 4 + sizeof(Joints);
  if (d.size() < 4 || d.size() != 4 + At<uint32_t>(d.data(), 0) * kOne) return false;
  for (size_t p = 4; p < d.size(); p += kOne)
    g_joints[{At<uint16_t>(d.data(), p), At<uint16_t>(d.data(), p + 2)}] = reinterpret_cast<const Joints*>(&d[p + 4]);
  static int16_t bones[6 + 64] = {};
  bones[3] = 64;
  for (int i = 0; i < 64; ++i) bones[6 + i] = static_cast<int16_t>(i);
  uint32_t p = At<uint32_t>(g_skeleton, 0x3C);
  for (uint32_t at : {0x30u, 0xCu, 0u}) p = Ref<uint32_t>(p + at);
  Ref<uint32_t>(p) = Ptr(bones);
  g_vtable[0xF4 / 4] = Ptr(&Thin);
  return true;
}

// The whole attack; the officer stands where his hips are.  Lists each new bullet when `print` is set.
// Returns the hits on the one enemy; stops at the first one unless `all` is set.
static int Play(int action, float x, float z, bool print, bool all = false) {
  SetActor(1, 0);
  std::memset(g_list, 0, sizeof g_list);
  At<float>(g_enemies[11].raw, 0x18) = 0.0f;
  g_hits.clear();
  float from_x = 0, from_z = 0;
  bool started = false;
  for (int f = 0; f < 400; ++f) {
    const auto j = g_joints.find({action, f});
    if (j == g_joints.end() && !Bullet(0)) break;
    if (j != g_joints.end()) {
      const float(*m)[16] = j->second->m;
      At<uint32_t>(g_skeleton, 0x40) = Ptr(m);
      At<float>(g_actor.raw, 0x14) = m[1][12], At<float>(g_actor.raw, 0x1C) = m[1][14];
      SetFrame(action, static_cast<float>(f));
      if (Opens()) {
        const int before = Bullets();
        Attack(kFromBody);
        for (int b = before; Bullet(b); ++b) {
          if (!started) started = true, from_x = m[1][12], from_z = m[1][14];
          if (!print) continue;
          const float* p = reinterpret_cast<const float*>(Bullet(b));
          float at[3] = {p[0], p[1], p[2]};
          g_first_enemy = 12;
          Tick();
          const float* q = reinterpret_cast<const float*>(Bullet(b));
          const float d[3] = {q[0] - at[0], q[1] - at[1], q[2] - at[2]};
          const float speed = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
          std::printf("  frame %2d number %d: %4.0f to his left, %4.0f high, %4.0f in front", f, NumberOf(b), at[0] - from_x, at[1], at[2] - from_z);
          if (speed > 0.01f)
            std::printf("; %.0f a frame, %4.0f degrees to his left, %3.0f up", speed, std::atan2(d[0], d[2]) * 57.2958f, std::asin(d[1] / speed) * 57.2958f);
          std::printf("\n");
        }
        if (print) { std::memset(g_list, 0, sizeof g_list); continue; }
      }
    }
    At<float>(g_enemies[11].raw, 0x14) = from_x + x, At<float>(g_enemies[11].raw, 0x1C) = from_z + z;
    g_first_enemy = 11;
    Tick();
    if (!g_hits.empty() && !all) return 1;
  }
  return static_cast<int>(g_hits.size());
}

static void FlyAll() {
  int last = 0;
  for (const auto& [key, joints] : g_joints) {
    const int action = key.first;
    if (action == last) continue;
    last = action;
    std::printf("action %X\n", action);
    Play(action, 1e6f, 0, true);
    std::printf("  reach");
    for (int dir = 0; dir < 24; ++dir) {
      const float a = dir * 0.2617994f;
      int far_hit = -1;
      for (int d = 2600; d >= 0 && far_hit < 0; d -= d > 700 ? 50 : 10)
        if (Play(action, std::sin(a) * d, std::cos(a) * d, false)) far_hit = d;
      std::printf(" %d", far_hit);
    }
    std::printf("\n  hits on one enemy in front, at 50, 100, 200, 300, 400:");
    for (const float d : {50.0f, 100.0f, 200.0f, 300.0f, 400.0f}) std::printf(" %d", Play(action, 0, d, false, true));
    std::printf("\n");
  }
}

// ---- pictures -------------------------------------------------------------------------------------------------------
// The game's own code that starts the effect of a bullet (FUN_004fc1b0, FUN_0057fc30) and ends it (FUN_0057fd60); only the
// effects themselves are made up: 292 numbers with 8 copies each.
struct Effect { uint32_t pad[2], flags, more[2], live, rest[2]; };  // +8 flags, +0x14 what FUN_0058d200 fades out
static Effect g_effects[0x124][8];
static uint32_t g_effect_manager[0xE30 / 4 + 1 + 300 + 8], g_free_effects, g_made;
static uint32_t __fastcall MakeEffect(uint32_t number) {  // -> handle
  for (uint32_t i = 0; i < 8; ++i)
    if (!g_effects[number][i].live || (g_effects[number][i].flags & 2)) {  // a stopped one is gone at once here
      g_effects[number][i].flags = 0;
      g_effects[number][i].live = 1;
      ++g_made;
      return i << 16 | number;
    }
  return 0xFFFF;
}
static __declspec(naked) void MakeEffectHook() {  // ecx number, esi place of the handle -> eax the effect
  __asm {
    push edx
    push ecx
    call MakeEffect
    pop ecx
    pop edx
    cmp eax, 0xFFFF
    je none
    mov [esi], eax
    push ecx
    shr eax, 16
    shl ecx, 3
    add eax, ecx
    shl eax, 5
    add eax, offset g_effects
    pop ecx
    ret
  none:
    xor eax, eax
    ret
  }
}
static uint32_t __fastcall FreeEffect(uint32_t, void*, float) { return ++g_free_effects; }
static int Alive() {
  int n = 0;
  for (auto& number : g_effects) for (auto& e : number) n += e.live && !(e.flags & 2);
  return n;
}
static uint32_t* EffectList() { return g_effect_manager + 0xE30 / 4 + 1; }  // number, bullet, handle
static int Listed() { int n = 0; for (int i = 0; i < 100; ++i) n += EffectList()[3 * i + 1] != 0; return n; }
static void NoEffects() {
  std::memset(g_effects, 0, sizeof g_effects);
  for (int i = 0; i < 100; ++i) EffectList()[3 * i] = EffectList()[3 * i + 2] = 0xFFFFFFFF, EffectList()[3 * i + 1] = 0;
  g_free_effects = g_made = 0;
}

static void Pictures(const Bytes& file, const uint8_t (&start)[10], const uint8_t (&end)[10]) {
  static uint32_t counts[2 * 0x124], places[0x124][8];
  for (uint32_t i = 0; i < 0x124; ++i) {
    counts[2 * i] = 8;
    g_effect_manager[0x500 / 4 + i] = Ptr(places[i]);
    for (uint32_t k = 0; k < 8; ++k) places[i][k] = Ptr(&g_effects[i][k]);
  }
  g_effect_manager[0xE24 / 4] = Ptr(counts);
  Ref<uint32_t>(0x75C594) = Ptr(g_effect_manager);
  Put(0x57FE90, {0xC3});                          // an extra effect of the game's arrows, not in these rows
  Put(0x580300, {0x8B, 0x44, 0x24, 0x04, 0xC2, 0x04, 0x00});  // its place
  Put(0x58D790, {0xC2, 0x08, 0x00});              // its size
  Put(0x58D200, {0xC2, 0x04, 0x00});              // fades out: the caller sets flag 1 of the effect
  Jump(0x584610, MakeEffectHook);
  Jump(0x580040, FreeEffect);
  const auto real = [&](bool on) {
    if (on) std::memcpy(reinterpret_cast<void*>(0x4FC1B0), start, 10), std::memcpy(reinterpret_cast<void*>(0x57FD60), end, 10);
    else Put(0x4FC1B0, {0xC3}), Put(0x57FD60, {0xC2, 0x04, 0x00});
  };
  g_vtable[0xF4 / 4] = Ptr(&Body);
  for (size_t at = 8; at + 8 + kRow <= file.size(); at += 8 + kRow) {
    const int number = file[at];
    const int named = file[at + 4] | file[at + 5] << 8;   // 0: what the row says
    const int effect = named ? named : file[at + 8 + 0x51] == 0xFF ? 0 : file[at + 8 + 0x51] + 0x7C;
    const bool leaves = file[at + 8 + 0x42] & 1;    // another row follows, whose effect may be a free one
    real(false);
    std::memset(g_list, 0, sizeof g_list);
    SetActor(1, 0);
    SetAttack(1, number, -1);
    Attack(kFromBody);
    uint32_t& flags = Ref<uint32_t>(At<uint32_t>(Bullet(0), 0x70) + 0x40);  // of his row in the table of the battle
    const uint32_t was = flags;
    uint64_t hash[3];
    int made = 0, left[2] = {};
    for (int form = 0; form < 3; ++form) {        // no picture; its picture, free; its picture, belonging to the bullet
      real(form > 0);
      flags = form == 2 ? was | 1u << 18 : was & ~(1u << 18);
      NoEffects();
      for (int first : {0, 11}) {                 // among enemies, and with nobody in reach
        g_first_enemy = first;
        SetActor(1, 0);
        SetAttack(1, number, -1);
        const Run r = Fly(kFromBody);
        CHECK(!r.numbers.empty() && !Bullet(0));
        hash[form] = first ? hash[form] * 31 + r.hash : r.hash;
      }
      if (form == 1) made = g_free_effects;
      if (form == 2) left[0] = Alive(), left[1] = Listed();
      if (form == 2) CHECK(!g_free_effects || leaves);
    }
    CHECK(hash[0] == hash[1] && hash[0] == hash[2]);   // the flag changes nothing but the picture
    CHECK((made == (effect ? 2 : 0) || leaves) && !left[0] && !left[1]);
    // the officer is gone in the middle of it; the list of effects is full
    NoEffects();
    std::memset(g_list, 0, sizeof g_list);
    SetActor(1, 0, 5);
    SetAttack(1, number, -1);
    g_first_enemy = 12;
    std::memset(g_units, 0, sizeof g_units);
    At<int16_t>(g_units, 0x46E48) = At<int16_t>(g_units, 0x46E4A) = -1;
    uint8_t& there = g_units[5 * 0x2D8 + 0x1410 + 0x3A];
    there = 1;
    Attack(kFromBody);
    Tick();
    CHECK(Bullet(0) && Alive() == (effect != 0));
    CHECK(!effect || g_effects[effect][0].live);
    there = 0;
    Tick();
    CHECK(!Bullet(0) && !Alive() && !Listed());
    std::printf("  number %d: effect %d, flag 18 %s; with it nothing is left, bullets and hits are the same\n", number,
                effect, was >> 18 & 1 ? "set" : "clear");
    SetActor(1, 0);
    for (int i = 0; i < 100; ++i) EffectList()[3 * i] = 200, EffectList()[3 * i + 1] = 1;
    Attack(kFromBody);
    CHECK(Bullet(0) && !Alive());
    std::memset(g_list, 0, sizeof g_list);
    flags = was;
  }
  // Two officers name each row ten times, every 40 frames (row 254, under a runner, comes in every frame: every 8 here): a picture without hits stays the same one until its time is over.
  // They are 7 units further each time, and the picture comes along.
  g_first_enemy = 12;
  static float joints[1 + 64][16];                // all at his place; the bone of this attack is number -1
  for (auto& m : joints) m[0] = m[5] = m[10] = m[15] = 1.0f, m[13] = 100.0f;
  const uint32_t joints_before = At<uint32_t>(g_skeleton, 0x40);
  At<uint32_t>(g_skeleton, 0x40) = Ptr(joints[1]);
  for (size_t at = 8; at + 8 + kRow <= file.size(); at += 8 + kRow) {
    const uint8_t* row = &file[at + 8];
    const bool picture = (At<uint32_t>(const_cast<uint8_t*>(row), 0x40) & (1u << 18 | 1u << 4)) == (1u << 18 | 1u << 4) && !row[0x49];
    const uint32_t shown = (row[0x51] != 0xFF || file[at + 4]) && (row[0x42] >> 2 & 1), life = row[0xE];
    const int every = file[at] == 254 ? 8 : 40;
    std::memset(g_list, 0, sizeof g_list);
    std::memset(g_units, 0, sizeof g_units);
    At<int16_t>(g_units, 0x46E48) = At<int16_t>(g_units, 0x46E4A) = -1;
    for (int officer : {5, 6}) g_units[officer * 0x2D8 + 0x1410 + 0x3A] = 1;
    NoEffects();
    int after = 0, gaps = 0;
    for (int t = 0; t < 10 * every; ++t) {
      if (t % every == 0)
        for (int officer : {5, 6}) {
          SetActor(1, 0, officer);
          const float x = 100.0f * officer + 7 * (t / every), z = 3.0f * (t / every);
          for (auto& m : joints) m[12] = x, m[14] = z;
          At<float>(g_actor.raw, 0x14) = x, At<float>(g_actor.raw, 0x1C) = z;
          SetAttack(1, file[at], -1);
          Attack(kFromBody);
          for (int i = 0; picture && Bullet(i); ++i)
            if (At<int16_t>(Bullet(i), 0x78) == officer) CHECK(At<float>(Bullet(i), 0) == x && At<float>(Bullet(i), 8) == z);
        }
      Tick();
      gaps += !Bullet(0);
      if (picture) CHECK(Bullets() == 2);
    }
    CHECK(picture ? g_made == 2 * shown && !gaps : g_made == 20 * shown);   // one that flies: each attack its own
    for (; Bullet(0) && after < 300; ++after) Tick();
    CHECK(!Alive() && !Listed() && (!picture || (after >= static_cast<int>(life) - every && after <= static_cast<int>(life) - every + 2)));
    if (picture) std::printf("  number %d: one picture for ten attacks, over %d frames after the last attack\n", file[at], after + every);
  }
  At<uint32_t>(g_skeleton, 0x40) = joints_before;
  // more bullets than the list holds
  real(true);
  NoEffects();
  std::memset(g_list, 0, sizeof g_list);
  SetActor(1, 0);
  SetAttack(1, file[8], -1);
  for (int i = 0; i < 130; ++i) Attack(kFromBody);
  CHECK(Bullets() == 100 && Alive() <= 100);
  for (int i = 0; i < 400 && Bullet(0); ++i) Tick();
  CHECK(!Bullet(0) && !Alive() && !Listed());
  real(false);
}

#ifndef ATTACK_BULLETS_MAIN  // bullet_effects_test.cpp has its own
#define ATTACK_BULLETS_MAIN main
#endif
int ATTACK_BULLETS_MAIN(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 4) return std::printf("arguments\n"), 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  const bool own = argc > 7;
  if (argc == 6) g_step = static_cast<float>(std::atof(argv[4]));
  if (g_step <= 0 || !MapExe((std::string(argv[1]) + "\\DW6_WIN.exe").c_str())) return 2;
  uint8_t picture_start[10], picture_end[10];
  std::memcpy(picture_start, reinterpret_cast<void*>(0x4FC1B0), 10);
  std::memcpy(picture_end, reinterpret_cast<void*>(0x57FD60), 10);
  MakeScene();
  Bytes table = ReadAll(argv[2]);
  const Bytes moves = ReadAll(argv[3]), joints = own ? ReadAll(argv[5]) : Bytes();
  const auto word = [&](size_t i) { return At<uint32_t>(moves.data(), 4 * i); };
  if (table.size() != 256 * kRow || moves.size() < 32 || word(1) > moves.size() || word(2) != sizeof g_attacks[0] ||
      moves.size() - word(1) < 32 + sizeof g_attacks[0])
    return std::printf("not the expected files\n"), 2;
  if (!own) {
    g_res[0xA0 / 4] = Ptr(table.data());
  } else if (!std::strcmp(argv[4], "-")) {
    g_res[0xA0 / 4] = Ptr(table.data());
  } else {  // the table as a battle loads it, with his rows behind it
    static uint8_t zeros[0x1000];
    for (uint32_t a : {0x401080u, 0x402B70u, 0x402BE0u}) Put(a, {0x32, 0xC0, 0xC3});
    for (uint32_t a : {0x4035B0u, 0x407820u}) Put(a, {0xB8, 0, 0, 0, 0, 0xC3}), Ref<uint32_t>(a + 1) = Ptr(zeros);
    Ref<uint32_t>(0x75C3E4) = kArchive;
    Ref<uint8_t>(0x75C40C) = 1;
    const std::string file = argv[4], archive = std::string(argv[6]) + "\\archive.bin";
    if (!dw6::game::AddGuestBullets(kGuestSet, std::wstring(file.begin(), file.end()))) return std::printf("bullets.bin is not good\n"), 1;
    WriteAll(archive, table);
    MakeHeap(0x200000);
    OpenArchive(archive);
    const uint32_t e[4] = {static_cast<uint32_t>(table.size()), 0, 0, 0};
    std::memcpy(Entry(), e, sizeof e);
    LoadBattle();
    if (!Table() || std::memcmp(Table(), table.data(), table.size())) return std::printf("the table was not loaded\n"), 1;
  }
  std::memcpy(g_attacks[1], &moves[32 + word(1)], sizeof g_attacks[1]);

  const int dead = CountAll();
  if (own && !std::strcmp(argv[4], "-")) {
    if (!LoadJoints(joints)) return std::printf("not a file of joints\n"), 2;
    FlyAll();
  } else if (own) {
    Pictures(ReadAll(argv[4]), picture_start, picture_end);
    std::memcpy(g_attacks[1], &moves[32 + word(1)], sizeof g_attacks[1]);
    if (!LoadJoints(joints)) return std::printf("not a file of joints\n"), 2;
    FlyAll();
  }
  return g_fail || dead;
}
