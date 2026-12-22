// PROTOTYPE, NOT WIRED. Not part of the build (lives under docs/, not src/).
//
// Render-frame interpolation for DW6_WIN.exe on top of the frame_decouple
// experiment (src/game/framerate.cpp). See docs/re/framerate.md section 7.
//
// Idea: the simulation keeps its fixed 60 Hz tick. After every update call
// that ran at least one tick we snapshot the state that the renderer reads
// (camera block, model node matrices). Before each battle render we write
// lerp(prev, cur, alpha) into the live game memory, render, and then put the
// tick values back so the next tick starts from exactly the state it left.
// The picture is therefore one tick (16.7 ms) behind the simulation, which is
// the usual cost of interpolation.
//
// Every VA below is quoted in framerate.md section 7 with its bytes and how
// confident the claim is. Items marked TODO(runtime) need an in-game check.
//
// Build notes if this is ever wired: MSVC x86, same style as framerate.cpp
// (naked thunks, hooks::Detour, hooks::Matches). No D3D work is needed: the
// game rebuilds every palette from the live node matrices at draw time.

#include <windows.h>

#include <cmath>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <unordered_map>
#include <vector>

namespace dw6::interp_proto {

// ---------------------------------------------------------------------------
// Addresses (DW6_WIN.exe, base 0x400000)
// ---------------------------------------------------------------------------
constexpr uintptr_t kAppRender = 0x0040CDF0;       // app vtable +0x14, thiscall ECX = app
constexpr uintptr_t kRetAfterRender = 0x0040D1EE;  // main loop: 40D1EC call eax
constexpr uintptr_t kAppUpdate = 0x0040CD60;       // app vtable +0x10 (already detoured)
constexpr uintptr_t kRetAfterUpdate = 0x0040CEC9;  // main loop: 40CEC7 call edx
constexpr uintptr_t kCameraBasePtr = 0x0075C414;   // DAT_0075c414; cameras at +0x38 + p*0x280
constexpr uintptr_t kCamStride = 0x280;
constexpr uintptr_t kSplitFlagFn = 0x00528700;     // returns byte*; bit 0 = split screen
constexpr uintptr_t kCamUpdateMatrices = 0x00663240;  // thiscall(ECX=cam, char view, char proj), ret 8
constexpr uintptr_t kMatInverse = 0x004115B0;      // cdecl(float out[16], const float in[16])
constexpr uintptr_t kMatMul = 0x00411040;          // cdecl(out, a, b): out = a * b

// Bytes we expect at the detour sites (verify with hooks::Matches).
const uint8_t kSigAppRender[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x8B, 0x41, 0x10, 0x83, 0xF8, 0x05};
const uint8_t kSigCamUpdate[] = {0x56, 0x8B, 0xF1, 0x32, 0xC0, 0x38, 0x86, 0x54, 0x01, 0x00, 0x00};

// ksg2::CCamera layout as used here (framerate.md section 4 + section 7.2).
struct CamOff {
  static constexpr int kEye = 0x04, kTarget = 0x14, kUp = 0x24;  // vec4 each
  static constexpr int kView = 0x34, kViewRoll = 0x74, kProj = 0xB4, kViewProj = 0xF4;
  static constexpr int kNear = 0x134, kFar = 0x138, kFov = 0x13C, kAspect = 0x140, kRoll = 0x144;
  static constexpr int kDirtyView = 0x154, kDirtyProj = 0x155;
  static constexpr int kInvView = 0x158;    // FUN_004115b0(cam+0x158, cam+0x74)
  static constexpr int kTexBias = 0x198;    // filled by FUN_00412350
  static constexpr int kTexProj = 0x1D8;    // = bias(0x198) * viewproj(0xF4)
};

// ---------------------------------------------------------------------------
// Small math
// ---------------------------------------------------------------------------
struct V3 { float x, y, z; };
struct Q { float x, y, z, w; };

inline V3 Lerp(const V3& a, const V3& b, float t) {
  return {a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t};
}
inline float Dist2(const V3& a, const V3& b) {
  const float dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
  return dx * dx + dy * dy + dz * dz;
}
inline V3 Load3(const uint8_t* p) { V3 v; std::memcpy(&v, p, 12); return v; }
inline void Store3(uint8_t* p, const V3& v) { std::memcpy(p, &v, 12); }

// Rotation part of a row-major D3D matrix (row-vector convention: rows 0-2
// are the basis, row 3 is the translation) to a quaternion. Scale is removed
// first by the caller.
Q QuatFromRows(const float r[3][3]) {
  Q q;
  const float tr = r[0][0] + r[1][1] + r[2][2];
  if (tr > 0.f) {
    const float s = std::sqrt(tr + 1.f) * 2.f;
    q.w = 0.25f * s;
    q.x = (r[1][2] - r[2][1]) / s;
    q.y = (r[2][0] - r[0][2]) / s;
    q.z = (r[0][1] - r[1][0]) / s;
  } else if (r[0][0] > r[1][1] && r[0][0] > r[2][2]) {
    const float s = std::sqrt(1.f + r[0][0] - r[1][1] - r[2][2]) * 2.f;
    q.w = (r[1][2] - r[2][1]) / s;
    q.x = 0.25f * s;
    q.y = (r[1][0] + r[0][1]) / s;
    q.z = (r[2][0] + r[0][2]) / s;
  } else if (r[1][1] > r[2][2]) {
    const float s = std::sqrt(1.f + r[1][1] - r[0][0] - r[2][2]) * 2.f;
    q.w = (r[2][0] - r[0][2]) / s;
    q.x = (r[1][0] + r[0][1]) / s;
    q.y = 0.25f * s;
    q.z = (r[2][1] + r[1][2]) / s;
  } else {
    const float s = std::sqrt(1.f + r[2][2] - r[0][0] - r[1][1]) * 2.f;
    q.w = (r[0][1] - r[1][0]) / s;
    q.x = (r[2][0] + r[0][2]) / s;
    q.y = (r[2][1] + r[1][2]) / s;
    q.z = 0.25f * s;
  }
  return q;
}

void RowsFromQuat(const Q& q, float r[3][3]) {
  const float xx = q.x * q.x, yy = q.y * q.y, zz = q.z * q.z;
  const float xy = q.x * q.y, xz = q.x * q.z, yz = q.y * q.z;
  const float wx = q.w * q.x, wy = q.w * q.y, wz = q.w * q.z;
  r[0][0] = 1 - 2 * (yy + zz); r[0][1] = 2 * (xy + wz);     r[0][2] = 2 * (xz - wy);
  r[1][0] = 2 * (xy - wz);     r[1][1] = 1 - 2 * (xx + zz); r[1][2] = 2 * (yz + wx);
  r[2][0] = 2 * (xz + wy);     r[2][1] = 2 * (yz - wx);     r[2][2] = 1 - 2 * (xx + yy);
}

// Shortest-arc slerp; falls back to nlerp for nearly equal rotations.
Q Slerp(Q a, Q b, float t) {
  float d = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
  if (d < 0.f) { b = {-b.x, -b.y, -b.z, -b.w}; d = -d; }
  float ka, kb;
  if (d > 0.9995f) {
    ka = 1.f - t; kb = t;
  } else {
    const float th = std::acos(d), s = std::sin(th);
    ka = std::sin((1.f - t) * th) / s;
    kb = std::sin(t * th) / s;
  }
  Q r{a.x * ka + b.x * kb, a.y * ka + b.y * kb, a.z * ka + b.z * kb, a.w * ka + b.w * kb};
  const float n = std::sqrt(r.x * r.x + r.y * r.y + r.z * r.z + r.w * r.w);
  return {r.x / n, r.y / n, r.z / n, r.w / n};
}

// Blend two affine 4x4 row-major matrices: T lerp, S lerp, R slerp. Falls back
// to "take b" when a basis is degenerate (scale ~0, e.g. hidden parts) or
// mirrored (det < 0), where decomposition is unreliable.
void BlendAffine(const float* a, const float* b, float t, float* out) {
  float ra[3][3], rb[3][3], sa[3], sb[3];
  for (int i = 0; i < 3; ++i) {
    sa[i] = std::sqrt(a[i * 4] * a[i * 4] + a[i * 4 + 1] * a[i * 4 + 1] + a[i * 4 + 2] * a[i * 4 + 2]);
    sb[i] = std::sqrt(b[i * 4] * b[i * 4] + b[i * 4 + 1] * b[i * 4 + 1] + b[i * 4 + 2] * b[i * 4 + 2]);
    if (sa[i] < 1e-6f || sb[i] < 1e-6f) { std::memcpy(out, b, 64); return; }
    for (int j = 0; j < 3; ++j) { ra[i][j] = a[i * 4 + j] / sa[i]; rb[i][j] = b[i * 4 + j] / sb[i]; }
  }
  auto det = [](const float m[3][3]) {
    return m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) +
           m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
  };
  if (det(ra) <= 0.f || det(rb) <= 0.f) { std::memcpy(out, b, 64); return; }
  float rr[3][3];
  RowsFromQuat(Slerp(QuatFromRows(ra), QuatFromRows(rb), t), rr);
  for (int i = 0; i < 3; ++i) {
    const float s = sa[i] + (sb[i] - sa[i]) * t;
    for (int j = 0; j < 3; ++j) out[i * 4 + j] = rr[i][j] * s;
    out[i * 4 + 3] = a[i * 4 + 3] + (b[i * 4 + 3] - a[i * 4 + 3]) * t;  // normally 0
  }
  for (int j = 0; j < 4; ++j) out[12 + j] = a[12 + j] + (b[12 + j] - a[12 + j]) * t;
}

// ---------------------------------------------------------------------------
// Model enumeration (framerate.md 7.3). Officers, horses, weapons and scene
// objects live in two intrusive lists of the model scene; each instance
// embeds a ksg2::CModelObject (CMO). The node and palette buffers come from a
// ping-pong arena that changes every tick (FUN_00505740), so the key is the
// CMO address and the buffer pointers are re-read every capture.
//
//   scene = *(( *(u32*)0x75C4BC ? *(u32*)0x75C4BC : *(u32*)0x75C4D0) + 0xC)
//   characters: head scene+0xF7F78, next +0x6C, CMO at +0x30
//   rigid objs: head scene+0xF94B0, next +0x74, CMO at +0x80
//   CMO +0x04 model index
//       +0x0C CModelData*
//       +0x10 node world matrices, 0x40 each   (written in the tick)
//       +0x28 4x3 skin palette, 0x30 each, or 0 (written in the tick)
//   entry = (*(u32**)(*(u32*)(CModelData+0x30) + 0xC))[model index]
//   node count    = *(i16*)(*(u32*)entry + 4)
//   palette count = *(u32*)(entry + 0x10)   (skinned when 2..255)
// ---------------------------------------------------------------------------
struct ModelRef {
  uintptr_t obj;      // CMO address (key)
  uintptr_t nodes;    // CMO+0x10
  uint32_t count;     // nodes
  uintptr_t palette;  // CMO+0x28; 0 = rigid, palette is built from nodes at draw time
  uint32_t pal_count;
};

template <typename T> T Rd(uintptr_t a) { return *reinterpret_cast<const T*>(a); }

bool ReadCmo(uintptr_t cmo, ModelRef& r) {
  const uintptr_t data = Rd<uintptr_t>(cmo + 0x0C);
  const uintptr_t nodes = Rd<uintptr_t>(cmo + 0x10);
  if (!data || !nodes) return false;
  const uint32_t idx = Rd<uint32_t>(cmo + 0x04);
  const uintptr_t table = Rd<uintptr_t>(Rd<uintptr_t>(data + 0x30) + 0x0C);
  const uintptr_t entry = Rd<uintptr_t>(table + idx * 4);
  const int16_t n = Rd<int16_t>(Rd<uintptr_t>(entry) + 4);
  if (n <= 0 || n > 512) return false;
  r = {cmo, nodes, static_cast<uint32_t>(n), Rd<uintptr_t>(cmo + 0x28), Rd<uint32_t>(entry + 0x10)};
  if (r.pal_count < 2 || r.pal_count > 255) r.palette = 0;
  return true;
}

void EnumerateModels(std::vector<ModelRef>& out) {
  uintptr_t holder = Rd<uintptr_t>(0x0075C4BC);
  if (!holder) holder = Rd<uintptr_t>(0x0075C4D0);
  if (!holder) return;
  const uintptr_t scene = Rd<uintptr_t>(holder + 0x0C);
  if (!scene) return;
  ModelRef r;
  for (uintptr_t i = Rd<uintptr_t>(scene + 0xF7F78); i; i = Rd<uintptr_t>(i + 0x6C))
    if (ReadCmo(i + 0x30, r)) out.push_back(r);
  for (uintptr_t i = Rd<uintptr_t>(scene + 0xF94B0); i; i = Rd<uintptr_t>(i + 0x74))
    if (ReadCmo(i + 0x80, r)) out.push_back(r);
}

// ---------------------------------------------------------------------------
// Snapshot state
// ---------------------------------------------------------------------------
struct CamSnap {
  bool valid = false;
  uint8_t block[kCamStride];  // whole 0x280 camera record
};

// One blendable matrix array: node matrices (16 floats each) or a 4x3 skin
// palette (12 floats each, stored transposed: three rows = the first three
// columns of the 4x4).
struct MatArray {
  uintptr_t live = 0;  // address in game memory at the last capture
  uint32_t count = 0;
  uint32_t stride = 0;  // floats per matrix: 16 or 12
  std::vector<float> prev, cur, blended;
  bool has_prev = false;
};

struct ModelSnap {
  uint32_t seen_tick = 0;
  MatArray nodes, palette;
};

// Crowd soldiers (7.4): palette built in the update stage per viewport,
// keyed by (soldier struct, viewport).
struct CrowdKey {
  uintptr_t soldier;
  uint32_t viewport;
  bool operator==(const CrowdKey& o) const { return soldier == o.soldier && viewport == o.viewport; }
};
struct CrowdKeyHash {
  size_t operator()(const CrowdKey& k) const { return k.soldier * 31u + k.viewport; }
};
struct CrowdSnap {
  uint32_t seen_tick = 0;
  MatArray palette;
};

struct State {
  uint32_t tick = 0;  // increments per captured update
  CamSnap cam_prev[2], cam_cur[2];
  uint8_t cam_live[2][kCamStride];
  std::unordered_map<uintptr_t, ModelSnap> models;
  std::unordered_map<CrowdKey, CrowdSnap, CrowdKeyHash> crowd;
} g;

// Alpha for the coming render, set by DecideTick (framerate.cpp), see
// framerate.md 7.9: g_alpha = g_acc as it stands ON ENTRY to DecideTick,
// before the new elapsed time is added, clamped to [0,1]. Loop order is
// update -> limiter -> Present -> poll -> render, and a tick decided at a
// poll only runs at the next update, so this gives uniform steps (latency:
// one tick plus one frame). 0 = draw prev, 1 = draw cur.
volatile float g_alpha = 1.f;
volatile uint8_t g_ticks_this_update = 0;  // owed ticks handed to the update

// 4x3 transposed <-> 4x4 row-major.
void Pal12To16(const float* p, float* m) {
  for (int c = 0; c < 3; ++c)
    for (int r = 0; r < 4; ++r) m[r * 4 + c] = p[c * 4 + r];
  m[3] = m[7] = m[11] = 0.f;
  m[15] = 1.f;
}
void Pal16To12(const float* m, float* p) {
  for (int c = 0; c < 3; ++c)
    for (int r = 0; r < 4; ++r) p[c * 4 + r] = m[r * 4 + c];
}

void CaptureArray(MatArray& a, uintptr_t live, uint32_t count, uint32_t stride, bool continuous) {
  const bool same = continuous && a.count == count && a.stride == stride && !a.cur.empty();
  if (same) a.prev.swap(a.cur);
  a.has_prev = same;
  const float* src = reinterpret_cast<const float*>(live);
  a.cur.assign(src, src + count * stride);
  a.live = live;
  a.count = count;
  a.stride = stride;
}

// ---------------------------------------------------------------------------
// Capture (after an update that ran >= 1 tick)
// ---------------------------------------------------------------------------
uintptr_t Cam(int p) { return Rd<uintptr_t>(kCameraBasePtr) + 0x38 + p * kCamStride; }

int ViewportCount() {
  using Fn = uint8_t*(__cdecl*)();
  return (*reinterpret_cast<Fn>(kSplitFlagFn)() & 1) ? 2 : 1;
}

void CaptureCameras() {
  for (int p = 0; p < ViewportCount(); ++p) {
    g.cam_prev[p] = g.cam_cur[p];
    std::memcpy(g.cam_cur[p].block, reinterpret_cast<void*>(Cam(p)), kCamStride);
    g.cam_cur[p].valid = true;
  }
}

void CaptureModels() {
  static std::vector<ModelRef> refs;
  refs.clear();
  EnumerateModels(refs);
  for (const auto& r : refs) {
    ModelSnap& s = g.models[r.obj];
    const bool continuous = s.seen_tick + 1 == g.tick;
    CaptureArray(s.nodes, r.nodes, r.count, 16, continuous);
    if (r.palette)
      CaptureArray(s.palette, r.palette, r.pal_count, 12, continuous);
    else
      s.palette = MatArray{};
    s.seen_tick = g.tick;
  }
  for (auto it = g.models.begin(); it != g.models.end();)
    it = (it->second.seen_tick != g.tick) ? g.models.erase(it) : std::next(it);
}

// Crowd: called right after FUN_00667820 returns at the three crowd sites in
// FUN_00495d80 (EBP = soldier, ESI = CMO record, EDI = viewport index).
void __cdecl OnCrowdPalette(uintptr_t soldier, uintptr_t cmo, uint32_t viewport) {
  const uintptr_t pal = Rd<uintptr_t>(cmo + 0x28);
  ModelRef r;
  if (!pal || !ReadCmo(cmo, r) || !r.palette) return;
  CrowdSnap& s = g.crowd[{soldier, viewport}];
  // This runs inside the update, before OnUpdateDone bumps g.tick, so an
  // entry captured in the previous update carries seen_tick == g.tick.
  CaptureArray(s.palette, pal, r.pal_count, 12, s.seen_tick == g.tick);
  s.seen_tick = g.tick + 1;
}

// Called from the update hook after the original update returns.
void OnUpdateDone() {
  if (g_ticks_this_update == 0) return;
  ++g.tick;
  CaptureCameras();
  CaptureModels();
  for (auto it = g.crowd.begin(); it != g.crowd.end();)
    it = (it->second.seen_tick != g.tick) ? g.crowd.erase(it) : std::next(it);
  // A catch-up batch (>1 tick) means prev is several ticks old: draw cur.
  if (g_ticks_this_update > 1) {
    for (auto& kv : g.models) kv.second.nodes.has_prev = kv.second.palette.has_prev = false;
    for (auto& kv : g.crowd) kv.second.palette.has_prev = false;
  }
}

// ---------------------------------------------------------------------------
// Apply / restore around one battle render
// ---------------------------------------------------------------------------
constexpr float kCamCutDist = 300.f;   // TODO(runtime): world units; tune
constexpr float kTeleportDist = 200.f; // TODO(runtime)

bool CameraCut(const uint8_t* a, const uint8_t* b) {
  return Dist2(Load3(a + CamOff::kEye), Load3(b + CamOff::kEye)) > kCamCutDist * kCamCutDist ||
         Dist2(Load3(a + CamOff::kTarget), Load3(b + CamOff::kTarget)) > kCamCutDist * kCamCutDist;
}

void RebuildCameraMatrices(uintptr_t cam) {
  // Same as FUN_00412350 minus its state-advancing parts (FUN_00412a60 shake
  // integration, fov/aspect recompute): view/proj/viewproj, inverse view,
  // projective-texture matrix.
  using Upd = void(__thiscall*)(uintptr_t, char, char);
  using Inv = void(__cdecl*)(void*, const void*);
  using Mul = void*(__cdecl*)(void*, const void*, const void*);
  reinterpret_cast<Upd>(kCamUpdateMatrices)(cam, 1, 1);
  reinterpret_cast<Inv>(kMatInverse)(reinterpret_cast<void*>(cam + CamOff::kInvView),
                                     reinterpret_cast<void*>(cam + CamOff::kViewRoll));
  reinterpret_cast<Mul>(kMatMul)(reinterpret_cast<void*>(cam + CamOff::kTexProj),
                                 reinterpret_cast<void*>(cam + CamOff::kTexBias),
                                 reinterpret_cast<void*>(cam + CamOff::kViewProj));
}

// Blend one array into game memory, but only if the game memory still holds
// exactly the captured tick values (otherwise something rewrote it after the
// capture and we leave it alone).
bool ApplyArray(MatArray& a, float t) {
  if (!a.has_prev || !a.live) return false;
  const size_t bytes = a.count * a.stride * sizeof(float);
  if (std::memcmp(reinterpret_cast<void*>(a.live), a.cur.data(), bytes) != 0) return false;
  a.blended.resize(a.count * a.stride);
  float ma[16], mb[16], mo[16];
  for (uint32_t i = 0; i < a.count; ++i) {
    const float* pa = &a.prev[i * a.stride];
    const float* pb = &a.cur[i * a.stride];
    float* po = &a.blended[i * a.stride];
    if (a.stride == 16) {
      BlendAffine(pa, pb, t, po);
    } else {
      Pal12To16(pa, ma);
      Pal12To16(pb, mb);
      BlendAffine(ma, mb, t, mo);
      Pal16To12(mo, po);
    }
  }
  std::memcpy(reinterpret_cast<void*>(a.live), a.blended.data(), bytes);
  return true;
}

void RestoreArray(MatArray& a) {
  if (a.blended.empty()) return;
  std::memcpy(reinterpret_cast<void*>(a.live), a.cur.data(), a.count * a.stride * sizeof(float));
  a.blended.clear();
}

// Teleport guard: compare the translation of node 0 (root) between ticks.
bool Teleported(const MatArray& n) {
  if (n.prev.size() < 16 || n.cur.size() < 16) return true;
  const V3 a{n.prev[12], n.prev[13], n.prev[14]}, b{n.cur[12], n.cur[13], n.cur[14]};
  return Dist2(a, b) > kTeleportDist * kTeleportDist;
}

bool g_applied = false;
bool g_cam_applied[2] = {false, false};

void ApplyBlend() {
  g_applied = false;
  const float t = g_alpha;
  if (t >= 0.999f) return;  // live state == cur already
  for (int p = 0; p < ViewportCount(); ++p) {
    g_cam_applied[p] = false;
    if (!g.cam_prev[p].valid || !g.cam_cur[p].valid) continue;
    const uint8_t* a = g.cam_prev[p].block;
    const uint8_t* b = g.cam_cur[p].block;
    if (CameraCut(a, b)) continue;
    uint8_t* live = reinterpret_cast<uint8_t*>(Cam(p));
    std::memcpy(g.cam_live[p], live, kCamStride);
    Store3(live + CamOff::kEye, Lerp(Load3(a + CamOff::kEye), Load3(b + CamOff::kEye), t));
    Store3(live + CamOff::kTarget, Lerp(Load3(a + CamOff::kTarget), Load3(b + CamOff::kTarget), t));
    V3 up = Lerp(Load3(a + CamOff::kUp), Load3(b + CamOff::kUp), t);
    const float n = std::sqrt(up.x * up.x + up.y * up.y + up.z * up.z);
    if (n > 1e-6f) Store3(live + CamOff::kUp, {up.x / n, up.y / n, up.z / n});
    for (int off : {CamOff::kFov, CamOff::kRoll}) {
      float fa, fb;
      std::memcpy(&fa, a + off, 4);
      std::memcpy(&fb, b + off, 4);
      const float f = fa + (fb - fa) * t;
      std::memcpy(live + off, &f, 4);
    }
    RebuildCameraMatrices(reinterpret_cast<uintptr_t>(live));
    g_cam_applied[p] = true;
  }
  for (auto& kv : g.models) {
    ModelSnap& s = kv.second;
    if (Teleported(s.nodes)) continue;
    ApplyArray(s.nodes, t);    // rigid models: draw path rebuilds the palette from these
    ApplyArray(s.palette, t);  // skinned models: draw path uploads this as is
  }
  for (auto& kv : g.crowd) ApplyArray(kv.second.palette, t);
  g_applied = true;
}

void RestoreTickState() {
  if (!g_applied) return;
  for (int p = 0; p < 2; ++p)
    if (g_cam_applied[p]) {
      std::memcpy(reinterpret_cast<void*>(Cam(p)), g.cam_live[p], kCamStride);
      g_cam_applied[p] = false;
    }
  for (auto& kv : g.models) {
    RestoreArray(kv.second.nodes);
    RestoreArray(kv.second.palette);
  }
  for (auto& kv : g.crowd) RestoreArray(kv.second.palette);
  g_applied = false;
}

// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------
void* g_orig_render = nullptr;
volatile uint8_t g_enabled = 0;

void __cdecl BeforeRender(uintptr_t app) {
  if (!g_enabled) return;
  if (*reinterpret_cast<int*>(app + 0x10) != 0) return;  // state 0 = battle only
  ApplyBlend();
}
void __cdecl AfterRender() { RestoreTickState(); }

// FUN_0040cdf0, thiscall ECX = app, no stack args, plain ret.
// Detour at its entry (55 8B EC 83 E4 F8, 6 bytes, no relative operands).
__declspec(naked) void Hook_AppRender() {
  __asm {
    cmp dword ptr [esp], 0x0040D1EE   // only the main-loop call
    jne pass
    push ecx
    push ecx
    call BeforeRender
    add esp, 4
    pop ecx
    call dword ptr [g_orig_render]     // returns here; ECX clobbered is fine
    pushad
    call AfterRender
    popad
    ret
  pass:
    jmp dword ptr [g_orig_render]
  }
}

// FUN_00667820 (palette builder, ECX = CMO, no stack args, plain ret; first
// bytes 81 EC B0 00 00 00 = sub esp,0xB0, 6 bytes, safe to detour). Only the
// three crowd call sites in FUN_00495d80 are captured; there EBP = soldier,
// ESI = CMO record (same as ECX), EDI = viewport. Other callers (officer jobs
// on worker threads 0x686C43/0x687378, crowd variants at 0x49577A, 0x495CE3,
// 0x496668, 0x49687F, 0x496B29) pass through; check their registers before
// adding them.
void* g_orig_palette = nullptr;
__declspec(naked) void Hook_PaletteBuild() {
  __asm {
    mov eax, [esp]
    cmp eax, 0x00496063   // after 49605E call
    je crowd
    cmp eax, 0x004961AD   // after 4961A8 call
    je crowd
    cmp eax, 0x004962B6   // after 4962B1 call
    je crowd
    jmp dword ptr [g_orig_palette]
  crowd:
    push ecx
    call dword ptr [g_orig_palette]   // ret lands on the next instruction
    pop ecx
    pushad
    push edi
    push ecx
    push ebp
    call OnCrowdPalette
    add esp, 12
    popad
    ret
  }
}

// The existing Hook_Update in framerate.cpp tail-jumps into the original.
// For capture it must become a call so OnUpdateDone runs afterwards:
//
//   tick:
//     mov byte ptr [g_tick_pending], 0
//     mov eax, [g_ticks_owed]; mov ds:[0x75504C], eax
//     call [g_orig_update]          ; ECX still = app
//     pushad; call OnUpdateDone; popad
//     ret
//
// and DecideTick sets g_ticks_this_update = owed (0 on render-only frames)
// and g_alpha as described next to g_alpha above.
//
// TODO(runtime), effects (framerate.md 7.5): the effect display list draws
// with its own copy of the TICK camera at slot+0xE0 (0x150 bytes = cam+4..),
// slot = dl + 0x2C + idx*0x270, idx at dl+0x28, dl = *(DAT_0075c594 +
// (vp*5+4)*4) [inferred]. ApplyBlend should also copy the blended cam+4 block
// there (and RestoreTickState put it back) once it is known which idx is the
// slot being drawn. Also check that the effect workers signalled in
// FUN_00584010 are joined before render; otherwise this races with them.

}  // namespace dw6::interp_proto
