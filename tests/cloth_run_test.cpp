// Offline run of a body's cloth and strings (hair, capes, sashes) with the game's own code: the loader FUN_00665f00, the
// creation FUN_00654a20 and the per-frame update FUN_00653340 + FUN_00654c70.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE tests\cloth_run_test.cpp
//      /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED                                                    (x86)
//   cloth_run_test.exe <DW6_WIN.exe> <body.g1m> <frames in> <points out> [step] [free]
//
// frames in:  u32 frames, u32 joints, then per frame and joint a 4 x 4 float matrix, joint to world, 60 frames per second
// points out: u32 frames, u32 joints, u32 cloth points, then per frame all joint matrices as the game leaves them (the
//             string joints are the result) and all cloth points (3 floats each, world)
// step: use every n-th frame, each lasting n/60 s.  free: no collision, to see what the collision does.
//
// Not covered: how the drawing binds the mesh to the cloth's points.
#include <cmath>

#include "game_exe.h"

struct Matrix {
  float m[16];
};
struct Pose {  // what the game's CModelObject holds from +4 on
  uint32_t level;
  uint32_t pad;
  void* model;
  Matrix* joints;
  Pose* second;
};
struct ModelObject {
  uint32_t vtable;
  Pose pose;
  uint32_t pad[32];
};
static_assert(offsetof(ModelObject, pose) == 4);

// The update starts a cloth or string afresh by itself when the body speeds up too much.  Its two calls for that go here.
static uint32_t g_jumps = 0;
static void __fastcall StringJump(void* self, void*, void* buffer) {
  ++g_jumps;
  reinterpret_cast<void(__thiscall*)(void*, void*)>(0x657850)(self, buffer);
}
static void __fastcall ClothJump(void* self, void*, void* pinned, void* buffer) {
  ++g_jumps;
  reinterpret_cast<void(__thiscall*)(void*, void*, void*)>(0x65B1D0)(self, pinned, buffer);
}
static void Divert(uint32_t function, uint32_t callee, const void* to) {
  for (uint32_t at = function; at < function + 0x80; ++at)
    if (At<uint8_t>(nullptr, at) == 0xE8 && at + 5 + At<uint32_t>(nullptr, at + 1) == callee) {
      At<uint32_t>(nullptr, at + 1) = reinterpret_cast<uint32_t>(to) - (at + 5);
      return;
    }
  std::printf("FAIL: call of %#x not found\n", callee);
  std::exit(1);
}

int main(int argc, char** argv) {
  if (argc < 5) return 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(argv[1])) return 2;
  uint32_t step = 1;
  bool free_of_collision = false;
  for (int i = 5; i < argc - 1; ++i) {
    if (std::strcmp(argv[i], "free") == 0) free_of_collision = true;
    else step = std::max(1, std::atoi(argv[i]));
  }
  Divert(0x657DE0, 0x657850, reinterpret_cast<const void*>(StringJump));
  Divert(0x65AC10, 0x65B1D0, reinterpret_cast<const void*>(ClothJump));
  At<uint32_t>(nullptr, 0x759DC4) |= 1;  // the static scratch memory of 655a40 counts as set up: no atexit
  std::ifstream f(argv[3], std::ios::binary);
  const std::vector<char> in{std::istreambuf_iterator<char>(f), {}};
  if (in.size() < 8) return std::printf("no frames\n"), 2;
  const uint32_t frames = At<uint32_t>(in.data(), 0), joints = At<uint32_t>(in.data(), 4);
  if (in.size() != 8 + size_t{frames} * joints * sizeof(Matrix)) return std::printf("bad frames file\n"), 2;
  const auto* source = reinterpret_cast<const Matrix*>(in.data() + 8);

  void* model = LoadBody(argv[2]);
  if (!model) return 1;
  // skeleton of the finest level: +4 = joints
  const uint8_t* skeleton = *At<const uint8_t**>(At<uint8_t*>(At<uint8_t*>(model, 0x30), 0xC), 0);
  const int count = At<int16_t>(skeleton, 4);
  if (static_cast<uint32_t>(count) != joints) return std::printf("%d joints in the body, %u in the frames\n", count, joints), 2;
  std::vector<Matrix> matrices(count + 1);  // [0] is what an unknown joint number gives
  for (int i = 0; i < 4; ++i) matrices[0].m[5 * i] = 1;
  ModelObject object = {0x6F4F04, {0, 0, model, matrices.data() + 1, nullptr}, {}};
  std::memcpy(&matrices[1], source, joints * sizeof(Matrix));

  const auto memory = [] {
    uint32_t sum = 0;
    for (const Block& b : g_blocks) sum += b.size;
    return sum;
  };
  const uint32_t before = memory();
  void* all = reinterpret_cast<void*(__cdecl*)(Pose*, ModelObject*, HeapObject*, uint32_t, uint32_t)>(0x654A20)(
      &object.pose, &object, Heap(), 0, 0);
  if (!all) return std::printf("%s: no cloth and no strings\n", argv[2]), 0;
  const uint32_t cloths = At<uint32_t>(all, 0xC), strings = At<uint32_t>(all, 0x10);
  std::vector<uint8_t*> parts;
  uint32_t points = 0;
  for (uint32_t i = 0; i < cloths + strings; ++i) {
    auto* p = i < cloths ? At<uint8_t**>(all, 0x14)[i] : At<uint8_t**>(all, 0x18)[i - cloths];
    parts.push_back(p);
    const void* record = At<void*>(p, i < cloths ? 0x140 : 0x13C);
    const uint32_t n = At<uint32_t>(record, i < cloths ? 4 : 8);
    if (i < cloths) points += n;
    std::printf("  %s: on joint %u, %u points, %u collision shapes, flags %#x, not on levels %#x\n",
                i < cloths ? "cloth" : "string", At<uint32_t>(p, 0xB4), n, At<uint32_t>(p, 0xFC), At<uint32_t>(p, 0xB0),
                At<uint32_t>(p, 0xC));
    if (free_of_collision) At<uint32_t>(p, 0xBC) = 0;
  }

  std::ofstream out(argv[4], std::ios::binary);
  const uint32_t done = frames / step, head[3] = {done, joints, points};
  out.write(reinterpret_cast<const char*>(head), sizeof(head));
  const float dt = static_cast<float>(step) / 60.0f;
  uint32_t resets = 0;
  bool good = true;
  for (uint32_t k = 0; k < done; ++k) {
    std::memcpy(&matrices[1], source + size_t{k} * step * joints, joints * sizeof(Matrix));
    reinterpret_cast<void(__thiscall*)(void*, uint32_t)>(0x654820)(all, 1);
    for (uint8_t* p : parts) {
      reinterpret_cast<void(__thiscall*)(void*, Pose*)>(0x653340)(p, &object.pose);
      resets += At<uint32_t>(p, 0xB0) & 1;
    }
    reinterpret_cast<void(__thiscall*)(void*, uint32_t, float)>(0x654C70)(all, 0, dt);
    out.write(reinterpret_cast<const char*>(&matrices[1]), joints * sizeof(Matrix));
    for (uint32_t i = 0; i < cloths; ++i) {
      const float* m = At<Matrix>(parts[i], 0x10).m;
      const float* at = At<const float*>(parts[i], 0x158);
      for (uint32_t v = 0; v < At<uint32_t>(At<void*>(parts[i], 0x140), 4); ++v, at += 4) {
        float w[3];
        for (int c = 0; c < 3; ++c) w[c] = at[0] * m[c] + at[1] * m[4 + c] + at[2] * m[8 + c] + m[12 + c];
        out.write(reinterpret_cast<const char*>(w), sizeof(w));
        good &= std::isfinite(w[0]) && std::isfinite(w[1]) && std::isfinite(w[2]);
      }
    }
    for (const Matrix& m : matrices)
      for (float x : m.m) good &= std::isfinite(x);
  }
  good &= GuardsWhole();
  std::printf("  %u bytes for the body, %u for cloth and strings\n", before, memory() - before);
  std::printf("%s: %s, %u frames of 1/%u s, %u cloths, %u strings, %u starts, %u more after jumps\n", argv[2],
              good ? "ran" : "FAIL", done, 60 / step, cloths, strings, resets, g_jumps);
  return !good;
}
