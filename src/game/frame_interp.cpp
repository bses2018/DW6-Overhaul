// Render-frame interpolation for the high refresh mode ([Display] high_refresh,
// off by default; framerate.cpp). docs/re/framerate.md sections 7 and 10.
//
// The simulation keeps its fixed 60 Hz tick (framerate.cpp). After every
// update that ran a tick, the state the renderer reads is snapshotted: the
// camera records, the node matrices / skin palettes of every model object,
// and the crowd soldiers' palettes. Before each battle render the blend
// lerp(prev, cur, alpha) is written into game memory, the original render
// runs, and the tick values are put back, so the simulation never sees a
// blended value. The picture is one tick behind the simulation.
//
// The hooks are installed only when high_refresh is on at game start.
// Levels ([Display] hfr_interp, ini only, default 4; for isolating a fault):
//   0 nothing is captured or written (duplicated frames).
//   1 capture + log only: snapshots, a dry-run blend (cost) and per-10 s
//     counts in the log; game memory is never written.
//   2 + camera, 3 + model objects, 4 + crowd palettes.
// With the camera (level 2+), two more writes, each with its own ini switch:
//   hfr_effect_camera (default 1): the effect display list draws with its own
//     copy of the tick camera (framerate.md 7.5, 10.2); the blended camera
//     block is written into the slot being drawn, and put back after.
//   hfr_hud_markers (default 1): the world-anchored HUD markers are projected
//     in the update; FUN_0054c540 is run again with the blended camera.
// Every pass runs under SEH: a fault turns the feature off (the game then
// runs its stock 60 fps loop) and is logged.
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <string>
#include <unordered_map>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {

volatile uint8_t g_interp_on = 0;  // read by Hook_Update (framerate.cpp)

namespace {

constexpr uintptr_t kAppRender = 0x0040CDF0;     // app vtable +0x14, thiscall, plain ret
constexpr uintptr_t kPaletteBuild = 0x00667820;  // ECX = CMO, plain ret
constexpr uintptr_t kCameraBasePtr = 0x0075C414;
constexpr uintptr_t kCamStride = 0x280;
constexpr uintptr_t kSplitFlagFn = 0x00528700;
constexpr uintptr_t kCamUpdateMatrices = 0x00663240;  // thiscall(cam, char view, char proj), ret 8
constexpr uintptr_t kMatInverse = 0x004115B0;         // cdecl(out, in)
constexpr uintptr_t kMatMul = 0x00411040;             // cdecl(out, a, b)
constexpr uint32_t kMaxListWalk = 4096;

struct CamOff {
  static constexpr int kEye = 0x04, kTarget = 0x14, kUp = 0x24;
  static constexpr int kViewRoll = 0x74, kViewProj = 0xF4;
  static constexpr int kFov = 0x13C, kRoll = 0x144;
  static constexpr int kInvView = 0x158, kTexBias = 0x198, kTexProj = 0x1D8;
};

int g_level = 0;
bool g_fx_camera = true, g_hud_markers = true;
DWORD g_main_thread = 0;
volatile float g_alpha = 1.f;
void* g_orig_render = nullptr;
void* g_orig_palette = nullptr;

// ---------------------------------------------------------------------------
// Math
// ---------------------------------------------------------------------------
struct V3 { float x, y, z; };
struct Q { float x, y, z, w; };

V3 Lerp(const V3& a, const V3& b, float t) { return {a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t}; }
float Dist2(const V3& a, const V3& b) {
  const float dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
  return dx * dx + dy * dy + dz * dz;
}
V3 Load3(const uint8_t* p) { V3 v; std::memcpy(&v, p, 12); return v; }
void Store3(uint8_t* p, const V3& v) { std::memcpy(p, &v, 12); }

Q QuatFromRows(const float r[3][3]) {
  Q q;
  const float tr = r[0][0] + r[1][1] + r[2][2];
  if (tr > 0.f) {
    const float s = std::sqrt(tr + 1.f) * 2.f;
    q = {(r[1][2] - r[2][1]) / s, (r[2][0] - r[0][2]) / s, (r[0][1] - r[1][0]) / s, 0.25f * s};
  } else if (r[0][0] > r[1][1] && r[0][0] > r[2][2]) {
    const float s = std::sqrt(1.f + r[0][0] - r[1][1] - r[2][2]) * 2.f;
    q = {0.25f * s, (r[1][0] + r[0][1]) / s, (r[2][0] + r[0][2]) / s, (r[1][2] - r[2][1]) / s};
  } else if (r[1][1] > r[2][2]) {
    const float s = std::sqrt(1.f + r[1][1] - r[0][0] - r[2][2]) * 2.f;
    q = {(r[1][0] + r[0][1]) / s, 0.25f * s, (r[2][1] + r[1][2]) / s, (r[2][0] - r[0][2]) / s};
  } else {
    const float s = std::sqrt(1.f + r[2][2] - r[0][0] - r[1][1]) * 2.f;
    q = {(r[2][0] + r[0][2]) / s, (r[2][1] + r[1][2]) / s, 0.25f * s, (r[0][1] - r[1][0]) / s};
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

Q Slerp(Q a, Q b, float t) {
  float d = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
  if (d < 0.f) { b = {-b.x, -b.y, -b.z, -b.w}; d = -d; }
  float ka, kb;
  if (d > 0.95f) {  // under 36 degrees in one tick: normalised lerp is within a fraction of a degree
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

// Affine row-major 4x4 blend: translation and scale lerp, rotation slerp; a
// degenerate or mirrored basis takes b unchanged.
void BlendAffine(const float* a, const float* b, float t, float* out) {
  float ra[3][3], rb[3][3], sa[3], sb[3];
  for (int i = 0; i < 3; ++i) {
    sa[i] = std::sqrt(a[i * 4] * a[i * 4] + a[i * 4 + 1] * a[i * 4 + 1] + a[i * 4 + 2] * a[i * 4 + 2]);
    sb[i] = std::sqrt(b[i * 4] * b[i * 4] + b[i * 4 + 1] * b[i * 4 + 1] + b[i * 4 + 2] * b[i * 4 + 2]);
    if (!(sa[i] > 1e-6f) || !(sb[i] > 1e-6f)) { std::memcpy(out, b, 64); return; }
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
    out[i * 4 + 3] = a[i * 4 + 3] + (b[i * 4 + 3] - a[i * 4 + 3]) * t;
  }
  for (int j = 0; j < 4; ++j) out[12 + j] = a[12 + j] + (b[12 + j] - a[12 + j]) * t;
}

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

// ---------------------------------------------------------------------------
// Model enumeration (framerate.md 7.3)
// ---------------------------------------------------------------------------
template <typename T> T Rd(uintptr_t a) { return *reinterpret_cast<const T*>(a); }

struct ModelRef {
  uintptr_t obj, data, nodes;
  uint32_t count;
  uintptr_t palette;
  uint32_t pal_count;
};

bool ReadCmo(uintptr_t cmo, ModelRef& r) {
  const uintptr_t data = Rd<uintptr_t>(cmo + 0x0C);
  const uintptr_t nodes = Rd<uintptr_t>(cmo + 0x10);
  if (!data || !nodes) return false;
  const uint32_t idx = Rd<uint32_t>(cmo + 0x04);
  const uintptr_t tab = Rd<uintptr_t>(data + 0x30);
  if (!tab || idx > 4096) return false;
  const uintptr_t table = Rd<uintptr_t>(tab + 0x0C);
  if (!table) return false;
  const uintptr_t entry = Rd<uintptr_t>(table + idx * 4);
  if (!entry || !Rd<uintptr_t>(entry)) return false;
  const int16_t n = Rd<int16_t>(Rd<uintptr_t>(entry) + 4);
  if (n <= 0 || n > 512) return false;
  r = {cmo, data, nodes, static_cast<uint32_t>(n), Rd<uintptr_t>(cmo + 0x28), Rd<uint32_t>(entry + 0x10)};
  if (r.pal_count < 2 || r.pal_count > 255) r.palette = 0;
  return true;
}

uint32_t g_walk_capped = 0;

void EnumerateModels(std::vector<ModelRef>& out) {
  uintptr_t holder = Rd<uintptr_t>(0x0075C4BC);
  if (!holder) holder = Rd<uintptr_t>(0x0075C4D0);
  if (!holder) return;
  const uintptr_t scene = Rd<uintptr_t>(holder + 0x0C);
  if (!scene) return;
  ModelRef r;
  uint32_t k = 0;
  for (uintptr_t i = Rd<uintptr_t>(scene + 0xF7F78); i; i = Rd<uintptr_t>(i + 0x6C)) {
    if (++k > kMaxListWalk) { ++g_walk_capped; break; }
    if (ReadCmo(i + 0x30, r)) out.push_back(r);
  }
  k = 0;
  for (uintptr_t i = Rd<uintptr_t>(scene + 0xF94B0); i; i = Rd<uintptr_t>(i + 0x74)) {
    if (++k > kMaxListWalk) { ++g_walk_capped; break; }
    if (ReadCmo(i + 0x80, r)) out.push_back(r);
  }
}

// ---------------------------------------------------------------------------
// Snapshots
// ---------------------------------------------------------------------------
struct MatArray {
  uintptr_t live = 0;
  uint32_t count = 0, stride = 0;  // stride in floats: 16 (nodes) or 12 (palette)
  std::vector<float> prev, cur, blended;
  bool has_prev = false;
};

struct ModelSnap { uint32_t seen = 0; uintptr_t data = 0; MatArray nodes, palette; };
struct CrowdKey {
  uintptr_t soldier;
  uint32_t viewport;
  bool operator==(const CrowdKey& o) const { return soldier == o.soldier && viewport == o.viewport; }
};
struct CrowdKeyHash { size_t operator()(const CrowdKey& k) const { return k.soldier * 31u + k.viewport; } };
struct CrowdSnap { uint32_t seen = 0; MatArray palette; };

struct State {
  uint32_t tick = 0;
  bool cam_valid[2][2] = {};  // [prev/cur][viewport]
  uint8_t cam[2][2][kCamStride];
  uint8_t cam_saved[2][kCamStride];
  bool cam_applied[2] = {};
  bool cam_cut[2] = {};          // decided once per tick, at capture
  float cam_step[2][2] = {};     // last tick's eye / target step per viewport
  uintptr_t fx_slot[2] = {};     // effect display-list slot this render will draw (0 = none)
  uintptr_t fx_block[2] = {};    // its camera copy, once written this render
  uint8_t fx_cam[2][0x150];      // the blended camera block for it
  uint8_t fx_saved[2][0x150];
  std::unordered_map<uintptr_t, ModelSnap> models;
  std::unordered_map<CrowdKey, CrowdSnap, CrowdKeyHash> crowd;
  bool applied = false;
} g;

struct Stats {
  uint32_t ticks = 0, renders = 0, batches = 0, models = 0, nodes = 0, pals = 0, crowd = 0, crowd_offthread = 0;
  uint32_t cams = 0, cam_cuts = 0, arrays = 0, changed = 0, teleports = 0, still = 0;
  uint32_t fx = 0, fx_mismatch = 0, hud = 0, ramp = 0;
  float max_cam_step = 0, max_model_step = 0;  // largest per-tick steps that were blended
  double cap_ms = 0, apply_ms = 0;
  DWORD report_at = 0;
} st;

int64_t g_qpf = 0;
double NowMs() {
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return static_cast<double>(t.QuadPart) * 1000.0 / static_cast<double>(g_qpf);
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

uintptr_t Cam(int p) { return Rd<uintptr_t>(kCameraBasePtr) + 0x38 + p * kCamStride; }
int ViewportCount() {
  using Fn = uint8_t*(__cdecl*)();
  const uint8_t* f = reinterpret_cast<Fn>(kSplitFlagFn)();
  return (f && (*f & 1)) ? 2 : 1;
}

// A camera cut between two ticks: never blended. An absolute jump (the old guess of 300 units;
// characters are roughly 170 tall), a jump several times last tick's step, or the view direction
// turning by more than 20 degrees in one tick. A false positive only costs one tick of blending.
constexpr float kCamCutDist = 300.f;
constexpr float kCamCutRelFloor = 40.f, kCamCutRel = 8.f;
constexpr float kCamCutCos = 0.94f;
constexpr float kTeleportDist = 200.f;

bool DetectCameraCut(int p) {
  const uint8_t* a = g.cam[0][p];
  const uint8_t* b = g.cam[1][p];
  const V3 ea = Load3(a + CamOff::kEye), eb = Load3(b + CamOff::kEye);
  const V3 ta = Load3(a + CamOff::kTarget), tb = Load3(b + CamOff::kTarget);
  const float step[2] = {std::sqrt(Dist2(ea, eb)), std::sqrt(Dist2(ta, tb))};
  bool cut = false;
  for (int i = 0; i < 2; ++i) {
    const float before = g.cam_step[p][i] > 1.f ? g.cam_step[p][i] : 1.f;
    cut |= step[i] > kCamCutDist || (step[i] > kCamCutRelFloor && step[i] > kCamCutRel * before);
  }
  const V3 da{ta.x - ea.x, ta.y - ea.y, ta.z - ea.z}, db{tb.x - eb.x, tb.y - eb.y, tb.z - eb.z};
  const float la = std::sqrt(da.x * da.x + da.y * da.y + da.z * da.z);
  const float lb = std::sqrt(db.x * db.x + db.y * db.y + db.z * db.z);
  if (la > 1e-3f && lb > 1e-3f) cut |= (da.x * db.x + da.y * db.y + da.z * db.z) / (la * lb) < kCamCutCos;
  g.cam_step[p][0] = step[0];
  g.cam_step[p][1] = step[1];
  if (!cut) st.max_cam_step = (std::max)(st.max_cam_step, (std::max)(step[0], step[1]));
  return cut;
}

void Capture(int owed) {
  ++g.tick;
  ++st.ticks;
  if (owed > 1) ++st.batches;
  if (Rd<uintptr_t>(kCameraBasePtr)) {
    const int n = ViewportCount();
    for (int p = 0; p < 2; ++p) {
      g.cam_valid[0][p] = g.cam_valid[1][p];
      std::memcpy(g.cam[0][p], g.cam[1][p], kCamStride);
      g.cam_valid[1][p] = p < n;
      if (p < n) std::memcpy(g.cam[1][p], reinterpret_cast<void*>(Cam(p)), kCamStride);
      g.cam_cut[p] = false;
      if (g.cam_valid[0][p] && g.cam_valid[1][p]) {
        g.cam_cut[p] = DetectCameraCut(p);
        if (g.cam_cut[p]) ++st.cam_cuts;
      } else {
        g.cam_step[p][0] = g.cam_step[p][1] = 0;
      }
    }
  }
  static std::vector<ModelRef> refs;
  refs.clear();
  EnumerateModels(refs);
  for (const auto& r : refs) {
    ModelSnap& s = g.models[r.obj];
    // Another body on the same object (extra_outfits.cpp, the transformation): the two are never blended.
    const bool continuous = s.seen + 1 == g.tick && s.data == r.data;
    s.data = r.data;
    CaptureArray(s.nodes, r.nodes, r.count, 16, continuous);
    if (r.palette) CaptureArray(s.palette, r.palette, r.pal_count, 12, continuous);
    else s.palette = MatArray{};
    s.seen = g.tick;
    st.nodes += r.count;
    if (r.palette) st.pals += r.pal_count;
  }
  st.models += static_cast<uint32_t>(refs.size());
  for (auto it = g.models.begin(); it != g.models.end();)
    it = (it->second.seen != g.tick) ? g.models.erase(it) : std::next(it);
  for (auto it = g.crowd.begin(); it != g.crowd.end();)
    it = (it->second.seen != g.tick) ? g.crowd.erase(it) : std::next(it);
  st.crowd += static_cast<uint32_t>(g.crowd.size());
  if (owed > 1) {  // catch-up batch: prev is several ticks old, draw cur
    for (auto& kv : g.models) kv.second.nodes.has_prev = kv.second.palette.has_prev = false;
    for (auto& kv : g.crowd) kv.second.palette.has_prev = false;
    g.cam_valid[0][0] = g.cam_valid[0][1] = false;
  }
}

void CrowdPalette(uintptr_t soldier, uintptr_t cmo, uint32_t viewport) {
  if (GetCurrentThreadId() != g_main_thread) { ++st.crowd_offthread; return; }
  ModelRef r;
  if (!Rd<uintptr_t>(cmo + 0x28) || !ReadCmo(cmo, r) || !r.palette) return;
  CrowdSnap& s = g.crowd[{soldier, viewport & 1}];
  // Runs inside the update, before Capture bumps g.tick.
  CaptureArray(s.palette, r.palette, r.pal_count, 12, s.seen == g.tick);
  s.seen = g.tick + 1;
}

// ---------------------------------------------------------------------------
// Apply / restore
// ---------------------------------------------------------------------------
void RebuildCameraMatrices(uintptr_t cam) {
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

// Blend into a.blended; write to game memory only if `write` and the memory
// still holds exactly the captured tick values.
bool ApplyArray(MatArray& a, float t, bool write) {
  if (!a.has_prev || !a.live) return false;
  ++st.arrays;
  const size_t bytes = a.count * a.stride * sizeof(float);
  if (std::memcmp(a.prev.data(), a.cur.data(), bytes) == 0) { ++st.still; return false; }  // did not move
  if (std::memcmp(reinterpret_cast<void*>(a.live), a.cur.data(), bytes) != 0) { ++st.changed; return false; }
  a.blended.resize(a.count * a.stride);
  float ma[16], mb[16], mo[16];
  for (uint32_t i = 0; i < a.count; ++i) {
    const float* pa = &a.prev[i * a.stride];
    const float* pb = &a.cur[i * a.stride];
    float* po = &a.blended[i * a.stride];
    if (std::memcmp(pa, pb, a.stride * sizeof(float)) == 0) {
      std::memcpy(po, pb, a.stride * sizeof(float));
    } else if (a.stride == 16) {
      BlendAffine(pa, pb, t, po);
    } else {
      Pal12To16(pa, ma);
      Pal12To16(pb, mb);
      BlendAffine(ma, mb, t, mo);
      Pal16To12(mo, po);
    }
  }
  if (!write) { a.blended.clear(); return false; }
  std::memcpy(reinterpret_cast<void*>(a.live), a.blended.data(), bytes);
  return true;
}

void RestoreArray(MatArray& a) {
  if (a.blended.empty()) return;
  std::memcpy(reinterpret_cast<void*>(a.live), a.cur.data(), a.count * a.stride * sizeof(float));
  a.blended.clear();
}

bool Teleported(const MatArray& n) {
  if (n.prev.size() < 16 || n.cur.size() < 16) return true;
  const V3 a{n.prev[12], n.prev[13], n.prev[14]}, b{n.cur[12], n.cur[13], n.cur[14]};
  const float d2 = Dist2(a, b);
  if (d2 > kTeleportDist * kTeleportDist) return true;
  if (d2 > st.max_model_step * st.max_model_step) st.max_model_step = std::sqrt(d2);
  return false;
}

// Crowd palettes are 4x3 skin matrices (transposed columns): the translation is elements 3, 7, 11.
bool PaletteTeleported(const MatArray& n) {
  if (n.prev.size() < 12 || n.cur.size() < 12) return true;
  const V3 a{n.prev[3], n.prev[7], n.prev[11]}, b{n.cur[3], n.cur[7], n.cur[11]};
  return Dist2(a, b) > kTeleportDist * kTeleportDist;
}

// The effect display list of viewport p draws with a copy of the camera block (cam+4, 0x150
// bytes) taken in the tick, at slot+0xE0 (framerate.md 11.2): mgr = [0x75C594], list =
// [mgr+0x10+p*0x14], slot = [list+0x2C] + [list+0x28]*0x270, ring size [list+0x24] (2). A worker
// thread reads that copy while it fills the slot's vertices (slot state [slot+0xC] == 1) and the
// game's draw FUN_0062ecf0 waits for that before it calls FUN_00630b70(slot, ...). So the blended
// block is only prepared here; the hook on FUN_00630b70 writes it (the fill is over by then), and
// only when the copy is byte for byte the tick camera we captured. Restore puts it back.
constexpr uintptr_t kEffectMgrPtr = 0x0075C594;
constexpr uintptr_t kEffectDraw = 0x00630B70;  // thiscall(effsys+0x78; slot, shader, env, 0)
constexpr size_t kCamBlock = 0x150;
void* g_orig_fxdraw = nullptr;

void PrepareEffectCamera(int p, const uint8_t* live) {
  const uintptr_t mgr = Rd<uintptr_t>(kEffectMgrPtr);
  if (!mgr) return;
  const uintptr_t dl = Rd<uintptr_t>(mgr + 0x10 + p * 0x14);
  if (!dl) return;
  const uintptr_t ring = Rd<uintptr_t>(dl + 0x2C);
  const uint32_t idx = Rd<uint32_t>(dl + 0x28), size = Rd<uint32_t>(dl + 0x24);
  if (!ring || size == 0 || size > 8 || idx >= size) return;
  std::memcpy(g.fx_cam[p], live + 4, kCamBlock);
  g.fx_slot[p] = ring + idx * 0x270;
}

void WriteEffectCamera(uintptr_t slot) {
  for (int p = 0; p < 2; ++p) {
    if (g.fx_slot[p] != slot || g.fx_block[p]) continue;
    uint8_t* block = reinterpret_cast<uint8_t*>(slot + 0xE0);
    if (std::memcmp(block, g.cam[1][p] + 4, kCamBlock) != 0) { ++st.fx_mismatch; continue; }
    std::memcpy(g.fx_saved[p], block, kCamBlock);
    std::memcpy(block, g.fx_cam[p], kCamBlock);
    g.fx_block[p] = reinterpret_cast<uintptr_t>(block);
    ++st.fx;
  }
}

// FUN_0054c540 (EAX = viewport, no stack arguments, plain ret): projects the world-anchored HUD
// markers of one viewport through the live camera's cam+0x1D8 / cam+0xF4. It only writes its
// outputs (10.2), so it can run again with the blended camera; the next update redoes it.
constexpr uintptr_t kHudProject = 0x0054C540;
__declspec(naked) void __cdecl CallHudProject(uint32_t /*viewport*/) {
  __asm {
    pushad
    mov eax, dword ptr [esp + 0x24]
    mov ecx, 0x0054C540
    call ecx
    popad
    ret
  }
}

void Apply(float t) {
  ++st.renders;
  if (t >= 0.999f) return;  // live state == cur
  g.applied = true;
  if (Rd<uintptr_t>(kCameraBasePtr)) {
    for (int p = 0; p < ViewportCount(); ++p) {
      g.cam_applied[p] = false;
      if (!g.cam_valid[0][p] || !g.cam_valid[1][p] || g.cam_cut[p]) continue;
      const uint8_t* a = g.cam[0][p];
      const uint8_t* b = g.cam[1][p];
      ++st.cams;
      if (g_level < 2) continue;
      uint8_t* live = reinterpret_cast<uint8_t*>(Cam(p));
      std::memcpy(g.cam_saved[p], live, kCamStride);
      g.cam_applied[p] = true;
      Store3(live + CamOff::kEye, Lerp(Load3(a + CamOff::kEye), Load3(b + CamOff::kEye), t));
      Store3(live + CamOff::kTarget, Lerp(Load3(a + CamOff::kTarget), Load3(b + CamOff::kTarget), t));
      const V3 up = Lerp(Load3(a + CamOff::kUp), Load3(b + CamOff::kUp), t);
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
      if (g_fx_camera) PrepareEffectCamera(p, live);
      if (g_hud_markers) {
        CallHudProject(static_cast<uint32_t>(p));
        ++st.hud;
      }
    }
  }
  const bool models = g_level >= 3, crowd = g_level >= 4;
  for (auto& kv : g.models) {
    ModelSnap& s = kv.second;
    if (s.nodes.has_prev && Teleported(s.nodes)) { ++st.teleports; continue; }
    ApplyArray(s.nodes, t, models);
    ApplyArray(s.palette, t, models);
  }
  for (auto& kv : g.crowd) {
    MatArray& a = kv.second.palette;
    if (a.has_prev && PaletteTeleported(a)) { ++st.teleports; continue; }
    ApplyArray(a, t, crowd);
  }
}

void Restore() {
  if (!g.applied) return;
  for (int p = 0; p < 2; ++p) {
    if (g.fx_block[p]) {
      std::memcpy(reinterpret_cast<void*>(g.fx_block[p]), g.fx_saved[p], kCamBlock);
      g.fx_block[p] = 0;
    }
    g.fx_slot[p] = 0;
    if (g.cam_applied[p]) {
      std::memcpy(reinterpret_cast<void*>(Cam(p)), g.cam_saved[p], kCamStride);
      g.cam_applied[p] = false;
    }
  }
  for (auto& kv : g.models) {
    RestoreArray(kv.second.nodes);
    RestoreArray(kv.second.palette);
  }
  for (auto& kv : g.crowd) RestoreArray(kv.second.palette);
  g.applied = false;
}

void Report() {
  const DWORD now = GetTickCount();
  if (static_cast<int32_t>(now - st.report_at) < 0) return;
  if (st.report_at && st.ticks) {
    LOG("interp L%d: %u ticks (%u batches), %u renders; per tick %u models, %u nodes, %u pal mats, %u crowd; "
        "camera blends %u (cut ticks %u, largest blended step %.1f), arrays %u (still %u, changed since capture "
        "%u), teleports %u (largest blended model step %.1f), crowd off-thread %u, walk caps %u; effect camera "
        "writes %u (slot not holding the tick camera %u), HUD marker passes %u, screen-ramp rewinds %u; "
        "capture %.3f ms/tick, blend %.3f ms/render",
        g_level, st.ticks, st.batches, st.renders, st.models / st.ticks, st.nodes / st.ticks, st.pals / st.ticks,
        st.crowd / st.ticks, st.cams, st.cam_cuts, st.max_cam_step, st.arrays, st.still, st.changed, st.teleports,
        st.max_model_step, st.crowd_offthread, g_walk_capped, st.fx, st.fx_mismatch, st.hud, st.ramp,
        st.cap_ms / st.ticks, st.renders ? st.apply_ms / st.renders : 0.0);
  }
  const DWORD keep = now + 10000;
  st = Stats{};
  st.report_at = keep;
}

// ---------------------------------------------------------------------------
// SEH wrappers (no C++ objects with destructors in these frames)
// ---------------------------------------------------------------------------
void Disable(const char* where, DWORD code) {
  g_interp_on = 0;
  g_level = 0;
  LOG("interp: exception 0x%08lX in %s - interpolation and the high refresh mode are off for this session", code,
      where);
}

// The screen-effect ramp FUN_0058f3f0 (first call of the effect draw FUN_0058f230) counts render
// calls: [[0x75C59C]+0x54] runs 0..29, the call uses the value it finds and stores value + 1
// (-1 = idle or done). The first render after an update runs it as stock; its value before and
// after that render is kept, and a render with no update in between starts from the same value
// and ends on the same one, so the ramp keeps its 30 ticks (10.1). Nothing is assumed about how
// often the render calls it.
int g_ramp_pre = -1, g_ramp_post = -1;
bool g_ramp_tick_frame = false, g_ramp_rewound = false, g_ramp_open = false;

void ScreenRamp(bool before, bool tick_frame) {
  __try {
    const uintptr_t mgr = Rd<uintptr_t>(0x0075C59C);
    if (!mgr) return;
    volatile int* count = reinterpret_cast<volatile int*>(mgr + 0x54);
    if (before) {
      g_ramp_tick_frame = tick_frame;
      g_ramp_rewound = false;
      if (tick_frame) {
        g_ramp_pre = *count;
      } else if (g_ramp_pre >= 0 && g_ramp_pre < 30 && g_ramp_post != g_ramp_pre && *count == g_ramp_post) {
        *count = g_ramp_pre;
        g_ramp_rewound = true;
        ++st.ramp;
      }
    } else if (g_ramp_tick_frame) {
      g_ramp_post = *count;
    } else if (g_ramp_rewound) {
      *count = g_ramp_post;
    }
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("screen ramp", GetExceptionCode());
  }
}

void SafeCapture(int owed) {
  __try {
    const double t0 = NowMs();
    Capture(owed);
    st.cap_ms += NowMs() - t0;
    Report();
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("capture", GetExceptionCode());
  }
}

void SafeApply(float t) {
  __try {
    const double t0 = NowMs();
    Apply(t);
    st.apply_ms += NowMs() - t0;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("blend", GetExceptionCode());
  }
}

void SafeRestore() {
  __try {
    Restore();
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("restore", GetExceptionCode());
  }
}

void SafeCrowd(uintptr_t soldier, uintptr_t cmo, uint32_t viewport) {
  __try {
    CrowdPalette(soldier, cmo, viewport);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("crowd capture", GetExceptionCode());
  }
}

// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------
void __cdecl BeforeRender(uintptr_t app) {
  if (!g_interp_on || !FrameDecoupleActive()) return;
  if (*reinterpret_cast<const int*>(app + 0x10) != 0) return;  // battle state only
  const bool tick_frame = g_tick_since_render != 0;
  g_tick_since_render = 0;
  ScreenRamp(true, tick_frame);
  g_ramp_open = true;
  if (g_level > 0) SafeApply(g_alpha);
}

void __cdecl AfterRender() {
  if (g_ramp_open) {
    g_ramp_open = false;
    ScreenRamp(false, false);
  }
  if (g.applied) SafeRestore();
}

void __cdecl OnEffectDraw(uintptr_t slot) {
  if (!g.applied || slot == 0 || (g.fx_slot[0] != slot && g.fx_slot[1] != slot)) return;
  if (GetCurrentThreadId() != g_main_thread) return;
  __try {
    WriteEffectCamera(slot);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    Disable("effect camera", GetExceptionCode());
  }
}

// FUN_00630b70 (ECX = effect system + 0x78, first stack argument = display-list slot). Every
// register and the stack are as the caller left them when the original runs.
__declspec(naked) void Hook_EffectDraw() {
  __asm {
    pushad
    push dword ptr [esp + 0x24]
    call OnEffectDraw
    add esp, 4
    popad
    jmp dword ptr [g_orig_fxdraw]
  }
}

void __cdecl OnCrowdPalette(uintptr_t soldier, uintptr_t cmo, uint32_t viewport) {
  if (g_interp_on && g_level > 0 && FrameDecoupleActive()) SafeCrowd(soldier, cmo, viewport);
}

// FUN_0040cdf0 (ECX = app, no stack args, plain ret). Only the main-loop call
// (return address 0x40D1EE) is wrapped; all registers are preserved around
// the C calls.
__declspec(naked) void Hook_AppRender() {
  __asm {
    cmp dword ptr [esp], 0x0040D1EE
    jne pass
    pushad
    push ecx
    call BeforeRender
    add esp, 4
    popad
    call dword ptr [g_orig_render]
    pushad
    call AfterRender
    popad
    ret
  pass:
    jmp dword ptr [g_orig_render]
  }
}

// FUN_00667820 (ECX = CMO, no stack args, plain ret). Callers other than the
// three crowd sites in FUN_00495d80 (EBP = soldier, ESI/ECX = CMO, EDI =
// viewport) pass straight through with every register untouched.
__declspec(naked) void Hook_PaletteBuild() {
  __asm {
    cmp dword ptr [esp], 0x00496063
    je crowd
    cmp dword ptr [esp], 0x004961AD
    je crowd
    cmp dword ptr [esp], 0x004962B6
    je crowd
    jmp dword ptr [g_orig_palette]
  crowd:
    push ecx
    call dword ptr [g_orig_palette]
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

}  // namespace

void InterpOnDecide(double acc_entry) {
  if (!g_interp_on) return;
  g_alpha = static_cast<float>(acc_entry < 0.0 ? 0.0 : (acc_entry > 1.0 ? 1.0 : acc_entry));
}

void __cdecl InterpAfterUpdate(float ticks) {
  if (!g_interp_on || g_level <= 0) return;
  g_main_thread = GetCurrentThreadId();
  SafeCapture(static_cast<int>(ticks));
}

bool InterpReady() { return g_interp_on != 0; }

void InterpReset() {
  if (!g_interp_on) return;
  g.models.clear();
  g.crowd.clear();
  for (int p = 0; p < 2; ++p) {
    g.cam_valid[0][p] = g.cam_valid[1][p] = false;
    g.cam_cut[p] = false;
    g.cam_step[p][0] = g.cam_step[p][1] = 0;
  }
  g_alpha = 1.f;
}

void InstallFrameInterp() {
  const auto& s = config::Get();
  if (!(s.high_refresh == 1 || s.high_refresh > 60)) return;  // off at game start: no hooks
  const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
  g_level = static_cast<int>(GetPrivateProfileIntW(L"Display", L"hfr_interp", 4, ini.c_str()));
  g_level = g_level < 0 ? 0 : g_level > 4 ? 4 : g_level;
  g_fx_camera = GetPrivateProfileIntW(L"Display", L"hfr_effect_camera", 1, ini.c_str()) != 0;
  g_hud_markers = GetPrivateProfileIntW(L"Display", L"hfr_hud_markers", 1, ini.c_str()) != 0;
  static const uint8_t sig_render[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x8B, 0x41, 0x10, 0x83, 0xF8, 0x05};
  static const uint8_t sig_palette[] = {0x81, 0xEC, 0xB0, 0x00, 0x00, 0x00, 0x8B, 0xD1};
  static const uint8_t sig_cam[] = {0x56, 0x8B, 0xF1, 0x32, 0xC0, 0x38, 0x86, 0x54, 0x01, 0x00, 0x00};
  static const uint8_t sig_inv[] = {0x81, 0xEC, 0xB0, 0x00, 0x00, 0x00, 0x8B, 0x84, 0x24, 0xB8, 0x00, 0x00, 0x00};
  static const uint8_t sig_mul[] = {0x8B, 0x44, 0x24, 0x04, 0x81, 0xEC, 0x80, 0x00, 0x00, 0x00};
  static const uint8_t sig_split[] = {0xA1, 0xDC, 0xC4, 0x75, 0x00};
  static const uint8_t call_eax[] = {0xFF, 0xD0};  // 0x40D1EC
  static const uint8_t call_pal[] = {0xE8};        // 0x49605E, 0x4961A8, 0x4962B1
  static const uint8_t sig_hud[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x51, 0x56, 0x8B, 0xF0, 0xE8};
  static const uint8_t sig_ramp[] = {0x8B, 0x41, 0x54, 0x85, 0xC0, 0x7C, 0x7F, 0x83, 0xF8, 0x0A};
  static const uint8_t sig_fx_draw[] = {0x8B, 0x73, 0x28, 0x69, 0xF6, 0x70, 0x02, 0x00, 0x00};  // 0x62ECF4
  if (g_hud_markers && !hooks::Matches(kHudProject, sig_hud, sizeof(sig_hud))) {
    LOG("interp: HUD marker projection not recognised - hfr_hud_markers off");
    g_hud_markers = false;
  }
  static const uint8_t sig_fx_fn[] = {0x83, 0xEC, 0x18, 0x55, 0x56, 0x8B, 0xF1, 0x8B, 0x8E, 0xC0, 0x00, 0x00, 0x00};
  static const uint8_t sig_fx_call[] = {0x56, 0xE8, 0x1A, 0x1E, 0x00, 0x00};  // 0x62ED50: push esi (slot); call
  if (g_fx_camera && (!hooks::Matches(0x0062ECF4, sig_fx_draw, sizeof(sig_fx_draw)) ||
                      !hooks::Matches(kEffectDraw, sig_fx_fn, sizeof(sig_fx_fn)) ||
                      !hooks::Matches(0x0062ED50, sig_fx_call, sizeof(sig_fx_call)))) {
    LOG("interp: effect display-list draw not recognised - hfr_effect_camera off");
    g_fx_camera = false;
  }
  if (!hooks::Matches(0x0058F3F0, sig_ramp, sizeof(sig_ramp)) ||
      !hooks::Matches(kAppRender, sig_render, sizeof(sig_render)) ||
      !hooks::Matches(kPaletteBuild, sig_palette, sizeof(sig_palette)) ||
      !hooks::Matches(kCamUpdateMatrices, sig_cam, sizeof(sig_cam)) ||
      !hooks::Matches(kMatInverse, sig_inv, sizeof(sig_inv)) || !hooks::Matches(kMatMul, sig_mul, sizeof(sig_mul)) ||
      !hooks::Matches(kSplitFlagFn, sig_split, sizeof(sig_split)) ||
      !hooks::Matches(0x0040D1EC, call_eax, sizeof(call_eax)) || !hooks::Matches(0x0049605E, call_pal, 1) ||
      !hooks::Matches(0x004961A8, call_pal, 1) || !hooks::Matches(0x004962B1, call_pal, 1)) {
    LOG("interp: signature mismatch - off");
    g_level = 0;
    return;
  }
  LARGE_INTEGER f;
  QueryPerformanceFrequency(&f);
  g_qpf = f.QuadPart;
  bool ok = hooks::Detour(reinterpret_cast<void*>(kAppRender), reinterpret_cast<void*>(&Hook_AppRender), &g_orig_render,
                          "AppRender");
  ok = ok && hooks::Detour(reinterpret_cast<void*>(kPaletteBuild), reinterpret_cast<void*>(&Hook_PaletteBuild),
                           &g_orig_palette, "PaletteBuild");
  if (!ok) {
    LOG("interp: detour failed - off");
    g_level = 0;
    return;
  }
  if (g_fx_camera && !hooks::Detour(reinterpret_cast<void*>(kEffectDraw), reinterpret_cast<void*>(&Hook_EffectDraw),
                                    &g_orig_fxdraw, "EffectDraw")) {
    LOG("interp: effect draw detour failed - hfr_effect_camera off");
    g_fx_camera = false;
  }
  g_interp_on = 1;
  LOG("interp: hfr_interp=%d (%s), hfr_effect_camera=%d, hfr_hud_markers=%d ([Display])", g_level,
      g_level == 0   ? "nothing blended: duplicated frames"
      : g_level == 1 ? "capture + log only"
      : g_level == 2 ? "camera"
      : g_level == 3 ? "camera + models"
                     : "camera + models + crowd",
      g_fx_camera ? 1 : 0, g_hud_markers ? 1 : 0);
}

}  // namespace dw6::game
