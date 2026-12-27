// Offline test: how do the effects of an officer's own bullets lie and move in the game?  His attacks are played with his
// joints as in attack_bullets_test; the bullets, their effects and the matrix that an effect gets from its bullet in every
// frame all come from the game's own code, and the effects are the real records of the mod:
//   FUN_0051e240 and FUN_004fadf0 (bullets), FUN_004fc1b0 and FUN_0057fc30 (start), FUN_0058d790, FUN_005843b0 with
//   FUN_0057fb70 (angles and place), FUN_00630020 (particles), FUN_0057fd60 (end)
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /I src /I include tests\bullet_effects_test.cpp
//      src\game\guest_bullets.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   bullet_effects_test.exe <game folder> <BulletData.bin> <moves.bin> <bullets.bin> <hands> <effect folder>
//      <empty work folder> [<folder for the particles> [action in hex]]
//     hands: the joints of his attacks, from "orochi_bullets.py hands" or "newchars/kit.py hands"
//
// FAIL: the effect of a row that starts on the ground (flag 0) or lies still does not stand upright on its own axis, or an
// effect does not look where the officer looks (rows with flag 10 or 11 follow the hand).  Heights are printed, not judged.
// With a folder it writes one text file for each attack and row: the particles in each frame, for a renderer.
#define ATTACK_BULLETS_MAIN attack_bullets_main
#include "attack_bullets_test.cpp"

#include <cstdlib>
#include <memory>

constexpr int kCopies = 16;
struct Instance {  // the game's: +4 number, +8 flags, +0x14 the parts
  uint32_t pad, number, flags, flags2, pad2, parts, rest[58];
  int row = 0, born = 0, stopped = -1;
  float place[3] = {}, angles[3] = {}, end[3] = {};
};
static std::vector<std::unique_ptr<Instance>> g_all;
static Bytes g_records, g_index;
static uint32_t g_made_places[0x124][kCopies], g_made_count[0x124], g_counts[2 * 0x124];
static uint8_t* g_bullet;  // whose effect is about to start
static int g_frame;

static int __cdecl Random() { return std::rand(); }
static void* __fastcall Zeroed(void*, void*, uint32_t size) { return std::calloc(1, size + 64); }
static uint32_t Parts(const Instance& e) { return Ref<uint32_t>(e.parts + 0x18); }
static uint32_t Part(const Instance& e, uint32_t k) { return e.parts + 0x20 + 0xA0 * k; }

static uint32_t __fastcall MakeReal(uint32_t number) {  // -> handle
  const uint32_t copy = g_made_count[number]++ % kCopies;
  auto e = std::make_unique<Instance>();
  const uint8_t* record = &g_records[At<uint32_t>(g_index.data(), 8 + 8 * number)];
  const uint32_t parts = At<uint32_t>(record, 12);
  e->number = number, e->flags = 1;
  e->parts = Ptr(static_cast<uint8_t*>(std::calloc(1, 0x20 + 0xA0 * parts)));
  Ref<uint32_t>(e->parts + 0x18) = parts;
  static void* table[12];
  table[5] = reinterpret_cast<void*>(Zeroed), table[10] = reinterpret_cast<void*>(Free);
  static HeapObject heap{table};
  auto* pages = static_cast<uint8_t*>(std::calloc(1, 0x30 + (1u << 20)));
  At<uint32_t>(pages, 0x18) = Ptr(&heap);
  pages[0x20] = 20, pages[0x22] = 1, At<uint32_t>(pages, 0x24) = 1u << 20;
  for (uint32_t k = 0; k < parts; ++k) {
    // not with Call(), which is on the way already
    reinterpret_cast<void(__thiscall*)(uint32_t)>(0x62FA10)(Part(*e, k));
    reinterpret_cast<uint32_t(__thiscall*)(uint32_t, const void*, void*, void*)>(0x6300F0)(
        Part(*e, k), record + At<uint32_t>(record, 16 + 4 * k), &heap, pages + 0x20);
  }
  std::memcpy(e->place, g_bullet, 12);
  std::memcpy(e->angles, g_bullet + 0x10, 8);
  e->angles[2] = At<float>(g_bullet, 0x88);
  e->row = At<uint16_t>(g_bullet, 0x74), e->born = g_frame;
  g_made_places[number][copy] = Ptr(e.get());
  g_all.push_back(std::move(e));
  return copy << 16 | number;
}
static __declspec(naked) void MakeRealHook() {  // FUN_00584570, ecx = number: [first argument] = eax = handle of a free one
  __asm {
    push ecx
    call MakeReal
    pop ecx
    mov edx, [esp + 4]
    mov [edx], eax
    mov eax, edx
    ret 4
  }
}
static __declspec(naked) void NoteBullet() { __asm { mov g_bullet, esi } __asm { ret } }  // in place of FUN_0057fe90
static __declspec(naked) void TakeRandom() { __asm { jmp Random } }

struct Particle { int type, blend, texture; uint32_t colour; const float* f; };
template <typename F>
static void EachParticle(const Instance& e, F&& f) {
  const auto item = [](uint32_t list, int i) { const uint32_t at = list + Ref<int>(list) + 4 * i; return at + Ref<int>(at); };
  for (uint32_t k = 0; k < Parts(e); ++k)
    for (int c = 0; c < Ref<int>(Part(e, k) + 0x6C); ++c) {
      const uint32_t child = Ref<uint32_t>(Ref<uint32_t>(Part(e, k) + 0x68) + 4 * c);
      std::vector<uint32_t> todo{Ref<uint32_t>(child + 0x70)};
      while (!todo.empty()) {
        const uint32_t p = todo.back();
        todo.pop_back();
        for (int i = 0; i < Ref<int>(p + 0x10); ++i) {
          const uint32_t s = item(p + 0x20, i), m = s + 0x14 + Ref<int>(s + 0x14);
          const int type = Ref<int>(s + 4);
          if (type == 3) todo.push_back(s + 0x130);
          if (type > 2) continue;
          for (uint32_t pool = Ref<uint32_t>(s + 0x104); pool; pool = Ref<uint32_t>(pool + 0x14))
            for (uint32_t q = Ref<uint32_t>(pool + 0x1C); q; q = Ref<uint32_t>(q + 0xC))
              f(Particle{type, Ref<uint16_t>(m + 0x18), Ref<uint16_t>(m + 0x1C), Ref<uint32_t>(q + 0x20), &Ref<float>(q + 0x24)});
        }
      }
    }
}

struct Sum {
  float low = 1e9f, high = -1e9f, all = 0, weight = 0, tilt_low = 1e9f, tilt_high = -1e9f;
  void Add(float height, float w) { low = std::min(low, height), high = std::max(high, height), all += height * w, weight += w; }
};

// One attack of an officer who stands at (400, 0, -700) and looks in the direction `yaw`.
static void Show(int action, int yaw, const std::string& folder) {
  constexpr float kX = 400, kZ = -700;
  const float a = yaw / 57.29578f, cs = std::cos(a), sn = std::sin(a);
  std::srand(1);
  // There is no weapon object here.  A bullet from the weapon starts at the joint that holds it (the game: at the middle of
  // its hit box), so the right hand takes the place of that joint for this attack.
  uint8_t* record = g_attacks[1] + (action - 0x140) * 0x40;
  const uint8_t types[2] = {record[0x0C], record[0x1A]};
  int weapon = 0;
  for (int at : {0x0C, 0x1A})
    if (record[at] < 8 && record[at == 0x0C ? 0x28 : 0x2B] != 0xFF) weapon = record[at] & 1 ? 41 : 42, record[at] = 9;
  SetActor(1, 0);
  std::memset(g_list, 0, sizeof g_list);
  for (int i = 0; i < 100; ++i) EffectList()[3 * i] = EffectList()[3 * i + 2] = 0xFFFFFFFF, EffectList()[3 * i + 1] = 0;
  g_all.clear();
  std::map<int, FILE*> files;
  std::map<int, Sum> planes, points;
  std::vector<float> speed;
  int last = 0;
  for (int f = 0; f < 300 && f - last < 60; ++f) {
    g_frame = f;
    const auto j = g_joints.find({action, f});
    static float m[64][16];
    if (j != g_joints.end()) {
      last = f;
      std::memcpy(m, j->second->m, sizeof m);
      const float hx = m[1][12], hz = m[1][14];
      for (auto& row : m)
        for (int k = 0; k < 16; k += 4) {
          float x = row[k], z = row[k + 2];
          if (k == 12) x -= hx, z -= hz;
          row[k] = x * cs + z * sn + (k == 12 ? kX : 0), row[k + 2] = z * cs - x * sn + (k == 12 ? kZ : 0);
        }
      if (weapon) std::memcpy(m[39], m[weapon], sizeof m[39]);
      At<uint32_t>(g_skeleton, 0x40) = Ptr(m);
      At<float>(g_actor.raw, 0x14) = kX, At<float>(g_actor.raw, 0x1C) = kZ, At<float>(g_actor.raw, 0x28) = a;
      SetFrame(action, static_cast<float>(f));
      if (Opens()) {
        Attack(kFromBody);
      }
    }
    g_first_enemy = 12;
    Tick();
    Call(0x5843B0, {Ptr(g_effect_manager)});
    int number = 0;
    for (auto& one : g_all) {
      Instance& e = *one;
      if (e.flags & 2 && e.stopped < 0) e.stopped = f;
      if (e.stopped < 0) std::memcpy(e.end, &Ref<float>(e.parts + 0x70), 12);
      for (uint32_t k = 0; k < Parts(e); ++k) Call(0x630020, {0, Part(e, k)}, {0x3C888889});  // 1/60
      FILE*& out = files[e.row];
      if (!out && !folder.empty()) {
        char name[64];
        std::snprintf(name, sizeof name, "\\%X_%d_%d.txt", action, static_cast<int>(e.number), yaw);
        out = std::fopen((folder + name).c_str(), "w");
      }
      EachParticle(e, [&](const Particle& p) {
        last = f;
        const float* c = p.type == 2 ? p.f + 19 : p.f + 7;
        const float w = (p.colour >> 24) * p.f[0] * p.f[1];
        if (w > 0) (p.type == 2 ? planes : points)[e.row].Add(c[1], w);
        if (p.type == 2 && w > 0) {
          const float *u = p.f + 7, *v = p.f + 11;
          const float n[3] = {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
          const float t = std::acos(std::min(1.0f, std::fabs(n[1]) / std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]))) * 57.29578f;
          planes[e.row].tilt_low = std::min(planes[e.row].tilt_low, t), planes[e.row].tilt_high = std::max(planes[e.row].tilt_high, t);
        }
        if (!out) return;
        std::fprintf(out, "%d %d 0 %d %d %d 0 %08x", f, number, p.type, p.blend, p.texture, p.colour);
        for (int k = 0; k < 35; ++k) std::fprintf(out, " %.6g", p.f[k] - (p.type == 2 ? (k == 19 ? kX : k == 21 ? kZ : 0) : k == 7 ? kX : k == 9 ? kZ : 0));
        std::fprintf(out, "\n");
      });
      ++number;
    }
  }
  record[0x0C] = types[0], record[0x1A] = types[1];
  std::map<int, bool> told;
  for (const auto& one : g_all) {
    const Instance& e = *one;
    const uint32_t flags = Ref<uint32_t>(Ptr(Table()) + e.row * kRow + 0x40);
    const float pitch = e.angles[0] * 57.29578f, turn = e.angles[1] * 57.29578f;
    float off = std::fabs(turn - yaw);
    while (off > 180) off = std::fabs(off - 360);
    const bool free = !(flags >> 18 & 1), follows = free || (flags >> 10 & 3);  // a free one is not turned at all
    if (!follows && (std::fabs(pitch) > 0.1f || std::fabs(e.angles[2]) > 0.01f || off > 0.1f)) {
      ++g_fail;
      if (!told[e.row]) std::printf("FAIL: the effect of row %d is not level or looks another way than the officer\n", e.row);
    }
    const Sum &p = planes[e.row], &q = points[e.row];
    const bool again = told[e.row];
    told[e.row] = true;
    const auto side = [&](const float* p) { return (p[0] - kX) * cs - (p[2] - kZ) * sn; };
    const auto front = [&](const float* p) { return (p[0] - kX) * sn + (p[2] - kZ) * cs; };
    std::printf("action %X, he looks %3d, row %d effect %d: frame %2d to %2d, starts at %.0f %.0f %.0f, pitch %.0f, yaw %.0f", action, yaw,
                e.row < 256 ? e.row : e.row - 256, e.number, e.born, e.stopped, side(e.place), e.place[1], front(e.place), pitch, turn);
    if (weapon) std::printf(" at the weapon");
    if (free) std::printf(", free");
    else if (std::fabs(e.end[0] - e.place[0]) + std::fabs(e.end[1] - e.place[1]) + std::fabs(e.end[2] - e.place[2]) > 1)
      std::printf(", flies to %.0f %.0f %.0f", side(e.end), e.end[1], front(e.end));
    if (again) { std::printf("\n"); continue; }
    if (p.weight > 0) std::printf("; discs lean %.0f to %.0f degrees, %.0f to %.0f high, mean %.0f", p.tilt_low, p.tilt_high, p.low, p.high, p.all / p.weight);
    if (q.weight > 0) std::printf("; sprites %.0f to %.0f high, mean %.0f", q.low, q.high, q.all / q.weight);
    std::printf("\n");
  }
  for (auto& [row, out] : files) if (out) std::fclose(out);
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 8) return std::printf("arguments\n"), 2;
  if (std::strcmp(argv[argc - 1], "child")) return RunChild();
  --argc;
  if (!MapExe((std::string(argv[1]) + "\\DW6_WIN.exe").c_str())) return 2;
  uint8_t start[10], end[10];
  std::memcpy(start, reinterpret_cast<void*>(0x4FC1B0), 10), std::memcpy(end, reinterpret_cast<void*>(0x57FD60), 10);
  MakeScene();
  std::memcpy(reinterpret_cast<void*>(0x4FC1B0), start, 10), std::memcpy(reinterpret_cast<void*>(0x57FD60), end, 10);
  // the battle table with his rows behind it
  Bytes table = ReadAll(argv[2]);
  const Bytes moves = ReadAll(argv[3]), joints_file = ReadAll(argv[5]);
  if (table.size() != 256 * kRow) return std::printf("not the expected files\n"), 2;
  static uint8_t zeros[0x1000];
  for (uint32_t a : {0x401080u, 0x402B70u, 0x402BE0u}) Put(a, {0x32, 0xC0, 0xC3});
  for (uint32_t a : {0x4035B0u, 0x407820u}) Put(a, {0xB8, 0, 0, 0, 0, 0xC3}), Ref<uint32_t>(a + 1) = Ptr(zeros);
  Ref<uint32_t>(0x75C3E4) = kArchive;
  Ref<uint8_t>(0x75C40C) = 1;
  const std::string file = argv[4], archive = std::string(argv[7]) + "\\archive.bin";
  if (!dw6::game::AddGuestBullets(kGuestSet, std::wstring(file.begin(), file.end()))) return std::printf("bullets.bin is not good\n"), 1;
  WriteAll(archive, table);
  MakeHeap(0x200000);
  OpenArchive(archive);
  const uint32_t e[4] = {static_cast<uint32_t>(table.size()), 0, 0, 0};
  std::memcpy(Entry(), e, sizeof e);
  LoadBattle();
  if (!Table()) return std::printf("the table was not loaded\n"), 1;
  std::memcpy(g_attacks[1], &moves[32 + At<uint32_t>(moves.data(), 4)], sizeof g_attacks[1]);
  if (!LoadJoints(joints_file)) return std::printf("not a file of joints\n"), 2;

  // the effects
  const std::string effects = argv[6];
  g_records = ReadAll(effects + "\\effg1e.bin"), g_index = ReadAll(effects + "\\effg1eidx.bin");
  const Bytes counts = ReadAll(effects + "\\efffix.bin");
  if (counts.size() < 0xB18 || g_index.size() < 8 + 8 * 0x123) return std::printf("no effects\n"), 2;
  for (uint32_t i = 0; i < 0x123; ++i) {
    g_counts[2 * i] = kCopies, g_counts[2 * i + 1] = At<uint32_t>(counts.data(), 0x200 + 8 * i + 4);
    g_effect_manager[0x500 / 4 + i] = Ptr(g_made_places[i]);
  }
  g_effect_manager[0xE24 / 4] = Ptr(g_counts), g_effect_manager[0xE28 / 4] = Ptr(counts.data()) + 0xB18;
  Ref<uint32_t>(0x75C594) = Ptr(g_effect_manager);
  static uint8_t camera[0x1000];
  Ref<uint32_t>(0x75C414) = Ptr(camera);
  Ref<uint32_t>(0x7756C4) = 2, Ref<uint32_t>(0x7756D8) = 1;
  Jump(0x57FE90, NoteBullet);  // an extra effect of the game's arrows, not in these rows
  Jump(0x584570, MakeRealHook);
  Put(0x584C40, {0x31, 0xC0, 0xC2, 0x0C, 0x00});  // slope of the ground: there is no map
  Jump(0x6AEECA, TakeRandom), Jump(0x67E730, TakeRandom);
  Jump(0x6AFE15, reinterpret_cast<void*>(static_cast<void*(__cdecl*)(size_t)>(&std::malloc)));
  Jump(0x6AFBDB, reinterpret_cast<void*>(static_cast<void(__cdecl*)(void*)>(&std::free)));
  static struct { uint32_t pad[2]; CRITICAL_SECTION lock; } lock;
  InitializeCriticalSection(&lock.lock);
  Ref<uint32_t>(0x759C80) = Ptr(&lock);

  const std::string folder = argc > 8 ? argv[8] : "";
  const int only = argc > 9 ? std::strtol(argv[9], nullptr, 16) : 0;
  int before = 0;
  for (const auto& [key, joints] : g_joints) {
    if (key.first == before || (only && key.first != only)) continue;
    before = key.first;
    for (int yaw : {0, 90, 180, 270}) Show(before, yaw, yaw == 0 ? folder : "");
  }
  std::printf("%d effects are not as they must be\n", g_fail);
  std::fflush(stdout);
  TerminateProcess(GetCurrentProcess(), g_fail != 0);
}
