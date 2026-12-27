// Own outfit files: reading and checking. The rules hold for all 41 stock officer bodies (tests/extra_outfits_test.cpp);
// formats: docs/formats/g1m_weapon.md, tools/g1t/g1t_dump.py; moving cloth and strings: docs/re/more_outfits.md 17.
#include "game/outfit_files.h"

#include <windows.h>

#include <cmath>
#include <cstring>
#include <new>
#include <utility>
#include <vector>

namespace dw6::game {
namespace {

constexpr uint32_t kMaxFile = 16u << 20;

// A range of a file. Every read is checked; after a bad one `ok` stays false and reads give 0.
struct View {
  const uint8_t* p;
  uint32_t size;
  uint32_t at = 0;
  bool ok = true;

  const uint8_t* Take(uint64_t n) {
    if (!ok || n > size - at) {
      ok = false;
      return nullptr;
    }
    const uint8_t* r = p + at;
    at += static_cast<uint32_t>(n);
    return r;
  }
  uint32_t U32() {
    uint32_t v = 0;
    if (const uint8_t* r = Take(4)) std::memcpy(&v, r, 4);
    return v;
  }
  uint16_t U16() {
    uint16_t v = 0;
    if (const uint8_t* r = Take(2)) std::memcpy(&v, r, 2);
    return v;
  }
  float F32() {
    float v = 0;
    if (const uint8_t* r = Take(4)) std::memcpy(&v, r, 4);
    if (!std::isfinite(v)) ok = false;
    return v;
  }
  View Sub(uint32_t n) {
    const uint8_t* r = Take(n);
    return {r, r ? n : 0, 0, r != nullptr};
  }
  bool Done() const { return ok && at == size; }
};

struct Skeleton {
  std::vector<uint16_t> number;  // joint number -> joint
  std::vector<int32_t> parent;
  std::vector<uint32_t> layer;  // highest number of each layer's own joints
};
struct Cloth {
  uint32_t points, palette, highest_place;
};
struct Counts {
  uint32_t base = kOfficerJoints;  // joints before those of cloth and strings
  uint32_t joints = 0, matrices = 0, pages = 0;
  std::vector<Skeleton> skeletons;
  std::vector<Cloth> cloths;
  uint32_t strings = 0;
  uint32_t sum[32] = {};  // what FM1G must say
};

// Sizes of the arrays in the game's cloth shaders (ActionRCSTD*.g1s, ActionCSHADOW*.g1s): vCtrl[40], mL2W[24] rows.
constexpr uint32_t kClothPoints = 40, kClothMatrices = 8;
constexpr float kMostSteps = 1000;  // of cloth or strings per second; stock has 120 and 180

const char* CheckTexture(View f, Counts& n) {
  const uint8_t* magic = f.Take(8);
  if (!magic || std::memcmp(magic, "GT1G0500", 8) != 0) return "texture.g1t is not a DW6 PC texture file";
  if (f.U32() != f.size) return "texture.g1t is cut off";
  const uint32_t table = f.U32(), count = f.U32();
  if (!f.ok || count < 1 || count > 8 || table != 28 + 4 * count) return "texture.g1t: bad header";
  f.at = table;
  uint32_t offset[8] = {};
  for (uint32_t i = 0; i < count; ++i) offset[i] = f.U32();
  uint32_t end = 4 * count;
  for (uint32_t i = 0; i < count; ++i) {
    if (!f.ok || offset[i] != end) return "texture.g1t: bad offsets";
    const uint8_t* h = f.Take(8);
    if (!h) return "texture.g1t is cut off";
    const uint32_t mips = h[0] >> 4, w = h[2] & 15, high = h[2] >> 4;
    const uint32_t block = h[1] == 6 ? 8 : h[1] == 8 ? 16 : 0;
    if (!block) return "texture.g1t: only DXT1 and DXT5 are allowed";
    if (w < 2 || high < 2 || w > 12 || high > 12 || mips < 1 || mips > (w > high ? w : high) + 1)
      return "texture.g1t: bad picture size";
    uint32_t bytes = 0;
    for (uint32_t m = 0; m < mips; ++m) {
      const uint32_t x = (1u << w) >> m, y = (1u << high) >> m;
      bytes += ((x + 3) / 4 ? (x + 3) / 4 : 1) * ((y + 3) / 4 ? (y + 3) / 4 : 1) * block;
    }
    if (!f.Take(bytes)) return "texture.g1t is cut off";
    end += 8 + bytes;
  }
  if (!f.Done()) return "texture.g1t: size does not fit its pictures";
  n.pages = count;
  return nullptr;
}

const char* CheckSkeleton(View c, Counts& n) {
  Skeleton s;
  const uint32_t first = c.U32();
  c.U32();
  const uint32_t joints = c.U16(), indices = c.U16(), layers = c.U16();
  c.U16();
  if (!c.ok || joints < n.base || joints > 256 || indices < n.base || indices > 256 || layers < 1 || layers > 16)
    return "body.g1m: bad skeleton header";
  for (uint32_t i = 0; i < indices; ++i) {
    s.number.push_back(c.U16());
    if (s.number.back() >= joints) return "body.g1m: bad joint table";  // stock Zhang He's has a hole
  }
  // The game counts the base joints as all joints without the later layers (0x664081), and the pose buffer on its
  // stack holds 128 of them (FUN_00687160).
  uint32_t base = joints;
  for (uint32_t i = 0; i < layers; ++i) {
    s.layer.push_back(c.U16());
    if (i) base -= s.layer[i] + 1;
  }
  if (s.layer[0] != n.base - 1 || base != n.base)
    return n.base == kOfficerJoints ? "body.g1m: the skeleton must have 128 base joints"
                                    : "body.g1m: the skeleton must have 40 base joints";
  if (first < 12 || first - 12 < c.at || first - 12 + 0x30 * joints != c.size) return "body.g1m: bad skeleton size";
  for (uint32_t i = 0; i < joints; ++i) {
    c.at = first - 12 + 0x30 * i + 12;
    const auto parent = static_cast<int32_t>(c.U32());
    if (parent >= static_cast<int32_t>(i) || (parent < 0 && i > 0)) return "body.g1m: bad joint parent";
    s.parent.push_back(parent);
  }
  if (n.joints && n.joints != joints) return "body.g1m: its two skeletons differ";
  n.joints = joints;

  n.sum[0] += layers;
  n.sum[1] += joints;
  n.sum[2] += 1;
  n.sum[31] += indices;
  n.skeletons.push_back(std::move(s));
  return nullptr;
}

// The game looks numbers of joints up without a check (FUN_006574b0, FUN_00653af0, FUN_00659cf0).
bool IsJoint(uint32_t number, const Counts& n) {
  for (const Skeleton& s : n.skeletons)
    if (number >= s.number.size()) return false;
  return true;
}

// Collision shapes (FUN_00665c60).
const char* CheckShapes(View c, Counts& n) {
  if (c.U32() != 1 || c.U32() != 0x20001 || c.U32() != c.size - 4) return "body.g1m: bad collision chunk";
  const uint32_t groups = c.U32();
  for (uint32_t i = 0; i < groups && c.ok; ++i) {
    c.U32();
    const uint32_t shapes = c.U32();
    for (uint32_t k = 0; k < shapes && c.ok; ++k) {
      const uint32_t type = c.U32();
      if (type != 0 && type != 1 && type != 3) return "body.g1m: a collision shape of an unknown type";
      if (!IsJoint(c.U32(), n)) return "body.g1m: a collision shape on a joint that is not there";
      c.Take(8);
      for (uint32_t a = 0; a < 4; ++a) {
        const float size = c.F32();
        if (a < 3 && c.ok && !(size > 0)) return "body.g1m: a collision shape without a size";
      }
      for (uint32_t row = 0; row < 4; ++row) {  // the game makes the first three as long as the sizes (FUN_006650a0)
        const float x = c.F32(), y = c.F32(), z = c.F32();
        c.F32();
        if (row < 3 && c.ok && !(x * x + y * y + z * z > 1e-6f)) return "body.g1m: a flat collision shape";
      }
      ++n.sum[22];
    }
    ++n.sum[21];
  }
  return c.Done() ? nullptr : "body.g1m: bad collision chunk";
}

// The numbers of the collision groups that a cloth or string uses; FUN_00654440 looks them up without a check.
bool CheckGroups(View& c, uint32_t count, const Counts& n) {
  for (uint32_t i = 0; i < count && c.ok; ++i)
    if (c.U32() >= n.sum[21]) return false;
  return true;
}

// Steps per second, and the time (in steps of its own) that the game runs after a reset: `for (t = 0; t < time; t +=
// step)`, which must end (0x65B1D0, 0x657850).
bool CheckSteps(float rate, uint32_t times, float time, float step) {
  return rate > 0 && times > 0 && rate * times >= 1 && rate * times <= kMostSteps && step > 0 &&
         (time <= 0 || time / step <= kMostSteps);
}

const char* CheckCloth(View& c, Counts& n) {
  const uint32_t parent = c.U32(), points = c.U32(), pinned = c.U32(), along = c.U32(), across = c.U32(),
                 groups = c.U32();
  c.F32(), c.F32();
  const uint32_t palette = c.U32();
  for (uint32_t i = 9; i < 17; ++i) c.F32();
  const float rate = c.F32();
  const uint32_t times = c.U16();
  c.U16();
  const float time = c.F32(), step = c.F32();
  if (!c.ok) return "body.g1m: a cloth has a setting that is not a number";
  if (!IsJoint(parent, n)) return "body.g1m: a cloth on a joint that is not there";
  if (points < 1 || points > kClothPoints) return "body.g1m: a cloth must have 1 to 40 points";
  if (pinned < 1 || pinned > points) return "body.g1m: a cloth with a wrong number of fixed points";
  if (along > points || across > points) return "body.g1m: a cloth with a wrong list of chains";
  if (!CheckSteps(rate, times, time, step)) return "body.g1m: a cloth with a wrong step";

  float place[kClothPoints][3];
  uint32_t link[kClothPoints][4];  // before and after across, before and after along
  constexpr uint32_t kNone = ~0u;
  for (uint32_t i = 0; i < points; ++i) {
    for (float& v : place[i]) v = c.F32();
    c.F32();
  }
  if (!c.ok) return "body.g1m: a cloth has bad points";
  const auto apart = [&place](uint32_t a, uint32_t b) {
    float d = 0;
    for (uint32_t k = 0; k < 3; ++k) d += (place[a][k] - place[b][k]) * (place[a][k] - place[b][k]);
    return d > 1e-6f;
  };
  for (uint32_t i = 0; i < points; ++i) {
    for (uint32_t& v : link[i]) v = c.U32();
    const float length[2] = {c.F32(), c.F32()};
    if (!c.ok) return "body.g1m: a cloth has bad links";
    for (uint32_t k = 0; k < 4; ++k) {
      if (link[i][k] == kNone) continue;
      if (link[i][k] >= points) return "body.g1m: a cloth link to a point that is not there";
      // The game divides by the lengths (FUN_006609f0, FUN_0065a2c0).
      if (!apart(i, link[i][k])) return "body.g1m: a cloth link without a length";
    }
    for (uint32_t k = 0; k < 2; ++k) {
      const uint32_t before = link[i][2 * k], after = link[i][2 * k + 1];
      if (after != kNone && !(length[k] > 0)) return "body.g1m: a cloth link without a length";
      if (before == kNone || after == kNone) continue;
      if (!apart(before, after)) return "body.g1m: a cloth link without a length";
      // The game makes room for this spring only if a neighbour lies beyond the first free point (FUN_00658640), but
      // makes the spring in any case (FUN_0065a4a0).
      if (i >= pinned && before <= pinned && after <= pinned) return "body.g1m: a free cloth point between fixed ones";
    }
  }
  for (uint32_t i = 0; i < points; ++i) {
    for (const uint32_t next : {1u, 3u}) {
      uint32_t at = i;
      for (uint32_t steps = 0; link[at][next] != kNone; at = link[at][next])
        if (++steps >= points) return "body.g1m: a cloth with a ring of links";  // the game would follow it for ever
    }
  }
  uint32_t highest = 0;
  for (uint32_t i = 0; i < pinned; ++i) {
    for (uint32_t k = 0; k < 8; ++k) c.F32();
    const uint32_t weights = c.U32();
    const uint8_t* places = c.Take(4);
    c.Take(8);
    if (!c.ok || weights < 1 || weights > 4) return "body.g1m: a cloth has a bad fixed point";
    for (uint32_t k = 0; k < weights; ++k)
      if (places[k] > highest) highest = places[k];
  }
  for (uint32_t i = 0; i < along + across; ++i)
    if (c.U32() >= points) return "body.g1m: a cloth with a wrong list of chains";
  if (!CheckGroups(c, groups, n)) return "body.g1m: a cloth names collision shapes that are not there";
  if (!c.ok) return "body.g1m: bad cloth";
  n.cloths.push_back({points, palette, highest});
  n.sum[26] += 1;
  n.sum[27] += groups;
  n.sum[28] += points;
  n.sum[29] += pinned;
  n.sum[30] += along + across;
  return nullptr;
}

// A string's points are joints of their own: layer 1 + its number in the skeleton, one below the other.
const char* CheckString(View& c, Counts& n, uint32_t* first_joint) {
  const uint32_t parent = c.U32(), end = c.U32(), points = c.U32(), groups = c.U32();
  for (uint32_t i = 4; i < 12; ++i) c.F32();
  const float rate = c.F32();
  const uint8_t* bytes = c.Take(4);
  const float time = c.F32(), step = c.F32();
  if (!c.ok) return "body.g1m: a string has a setting that is not a number";
  if (!IsJoint(parent, n) || (end != ~0u && !IsJoint(end, n))) return "body.g1m: a string on a joint that is not there";
  if (points < 1 || points > n.joints) return "body.g1m: a string without points";
  if (!CheckSteps(rate, bytes[0], time, step)) return "body.g1m: a string with a wrong step";
  const uint32_t layer = ++n.strings;
  for (const Skeleton& s : n.skeletons)
    if (layer >= s.layer.size() || s.layer[layer] != points - 1)
      return "body.g1m: a string without its own layer of joints";
  for (uint32_t i = 0; i < points; ++i, ++*first_joint) {
    const uint32_t number = c.U32();
    c.Take(12);
    const float length = c.F32(), width = c.F32(), thickness = c.F32();
    c.F32();
    // The last point of a horse's reins hangs on the end joint and has no size in the game's own files.
    const bool held = end != ~0u && i + 1 == points && width == 0 && thickness == 0;
    if (!c.ok || !(length > 0) || (!held && (!(width > 0) || !(thickness > 0)))) return "body.g1m: a string point without a size";
    if (!IsJoint(number, n)) return "body.g1m: a string on a joint that is not there";
    for (const Skeleton& s : n.skeletons) {
      const uint32_t joint = s.number[number];
      if (joint != *first_joint || s.parent[joint] != static_cast<int32_t>(i ? joint - 1 : s.number[parent]))
        return "body.g1m: a string whose joints do not follow each other";
    }
  }
  if (!CheckGroups(c, groups, n)) return "body.g1m: a string names collision shapes that are not there";
  if (!c.ok) return "body.g1m: bad string";
  n.sum[23] += 1;
  n.sum[24] += groups;
  n.sum[25] += points;
  return nullptr;
}

// Moving cloth and strings (FUN_006649b0).
const char* CheckMoving(View c, Counts& n) {
  const uint32_t kinds = c.U32();
  bool have[2] = {};
  uint32_t joint = n.base;
  for (uint32_t i = 0; i < kinds && c.ok; ++i) {
    const uint32_t kind = (c.U32() & 0xFFFF) - 1, size = c.U32();  // the game does not look at the upper half
    if (!c.ok || kind > 1 || have[kind] || size < 12) return "body.g1m: bad cloth and string chunk";
    have[kind] = true;
    View list = c.Sub(size - 8);
    const uint32_t count = list.U32();
    for (uint32_t k = 0; k < count && list.ok; ++k)
      if (const char* bad = kind ? CheckString(list, n, &joint) : CheckCloth(list, n)) return bad;
    if (!list.Done()) return "body.g1m: bad cloth and string chunk";
  }
  return c.Done() ? nullptr : "body.g1m: bad cloth and string chunk";
}

const char* CheckMesh(View c, Counts& n) {
  const uint8_t* platform = c.Take(4);
  if (!platform || std::memcmp(platform, "DX9", 4) != 0) return "body.g1m: the mesh is not for PC";
  c.Take(4 + 24);
  if (c.U32() != 9) return "body.g1m: the mesh must have 9 sections";
  View s[10];
  uint32_t count[10] = {};
  for (uint32_t i = 1; i <= 9; ++i) {
    if (c.U32() != 0x10000 + i) return "body.g1m: mesh sections out of order";
    const uint32_t size = c.U32();
    if (!c.ok || size < 12) return "body.g1m: bad mesh section";
    count[i] = c.U32();
    s[i] = c.Sub(size - 12);
    if (!s[i].ok) return "body.g1m is cut off";
  }
  if (!c.Done()) return "body.g1m: bad mesh size";

  s[1].U32();
  if (s[1].Take(64ull * count[1]); !s[1].Done()) return "body.g1m: bad light list";
  for (uint32_t i = 0; i < count[2] && s[2].ok; ++i) {
    s[2].U32();
    const uint32_t textures = s[2].U32();
    if (textures > 8) return "body.g1m: a material with more than 8 pictures";  // the game has room for 8 (0x664220)
    s[2].Take(8);
    for (uint32_t t = 0; t < textures && s[2].ok; ++t) {
      if (s[2].U16() >= n.pages) return "body.g1m asks for a picture that texture.g1t does not have";
      s[2].Take(10);
    }
  }
  if (!s[2].Done()) return "body.g1m: bad material list";
  for (uint32_t i = 0; i < count[3] && s[3].ok; ++i)
    if (s[3].U32() != 0) return "body.g1m: extra shader settings are not supported";
  if (!s[3].Done()) return "body.g1m: bad shader settings";

  struct Layout {
    uint32_t buffer = 0, vertices = ~0u;
    bool cloth = false;
    uint32_t weights = 0, weights_at = 0, matrices_at = ~0u;  // of an ordinary vertex
  };
  std::vector<uint32_t> vertices, stride, matrices, indices;
  std::vector<const uint8_t*> data;
  std::vector<Layout> layouts;
  std::vector<bool> numbered;  // all joints of the palette are joint numbers too
  for (uint32_t i = 0; i < count[4] && s[4].ok; ++i) {
    s[4].U32();
    stride.push_back(s[4].U32());
    vertices.push_back(s[4].U32());
    if (stride.back() > 256) return "body.g1m: bad vertex size";
    data.push_back(s[4].Take(static_cast<uint64_t>(stride.back()) * vertices.back()));
  }
  if (!s[4].Done()) return "body.g1m: bad vertices";
  for (uint32_t i = 0; i < count[5] && s[5].ok; ++i) {
    const uint32_t buffers = s[5].U32();
    Layout layout;
    uint32_t smallest = 256, net = 0;
    for (uint32_t b = 0; b < buffers && s[5].ok; ++b) {
      const uint32_t v = s[5].U32();
      if (v >= stride.size()) return "body.g1m: bad vertex layout";
      if (stride[v] < smallest) smallest = stride[v];
      if (vertices[v] < layout.vertices) layout.vertices = vertices[v];
      layout.buffer = v;
    }
    const uint32_t attributes = s[5].U32();
    for (uint32_t a = 0; a < attributes && s[5].ok; ++a) {
      s[5].U16();
      const uint32_t offset = s[5].U16();
      const uint32_t type = s[5].U16();
      const uint32_t use = s[5].U16();
      if (type != 0xFF && offset >= smallest) return "body.g1m: bad vertex layout";
      // The two slopes and the four rows of the cloth net, see check_cloth.
      static constexpr uint32_t kNet[6][3] = {{36, 3, 7}, {52, 3, 0x10A}, {68, 5, 2},
                                              {72, 5, 4}, {76, 5, 11},    {80, 5, 0x505}};
      for (const auto& f : kNet) net += offset == f[0] && type == f[1] && use == f[2];
      if (buffers == 1 && use == 1 && type <= 3) layout.weights = type + 1, layout.weights_at = offset;
      if (buffers == 1 && use == 2 && type == 5) layout.matrices_at = offset;
      if (type != 0xFF && (use == 1 ? 4 * (type + 1) : 4) + offset > smallest && use <= 2)
        return "body.g1m: bad vertex layout";
    }
    layout.cloth = buffers == 1 && smallest == 108 && net == 6;
    layouts.push_back(layout);
    n.sum[12] += buffers;
  }
  if (!s[5].Done()) return "body.g1m: bad vertex layout";
  for (uint32_t i = 0; i < count[6] && s[6].ok; ++i) {
    matrices.push_back(s[6].U32());
    if (matrices.back() > 32) return "body.g1m: more than 32 joints in one palette";
    numbered.push_back(true);
    for (uint32_t j = 0; j < matrices.back() && s[6].ok; ++j) {
      const uint32_t matrix = s[6].U32();
      s[6].U32();
      const uint32_t joint = s[6].U32();
      if (matrix >= n.matrices || joint >= n.joints) return "body.g1m: a palette names a joint that is not there";
      if (!IsJoint(joint, n)) numbered.back() = false;
    }
    n.sum[14] += matrices.back();
  }
  if (!s[6].Done()) return "body.g1m: bad palettes";
  std::vector<View> lists;
  for (uint32_t i = 0; i < count[7] && s[7].ok; ++i) {
    indices.push_back(s[7].U32());
    if (s[7].U32() != 16) return "body.g1m: indices must have 16 bits";
    if (indices.back() > kMaxFile) return "body.g1m: bad indices";
    lists.push_back(s[7].Sub((2 * indices.back() + 3) & ~3u));
  }
  if (!s[7].Done()) return "body.g1m: bad indices";
  struct Part {
    uint32_t layout, palette, weights, list, from, count;  // `weights` is one less than their number
  };
  std::vector<Part> parts;
  for (uint32_t i = 0; i < count[8] && s[8].ok; ++i) {
    uint32_t w[14];
    for (uint32_t& v : w) v = s[8].U32();
    if (!s[8].ok) break;
    // Bit 0 of the first word: the light list is this body's own; without it the game takes that of another model.
    if (!(w[0] & 1) || w[1] >= layouts.size() || w[2] >= matrices.size() || w[3] >= count[1] || w[4] > 3 ||
        w[5] >= count[3] || w[6] >= count[2] || w[7] >= indices.size())
      return "body.g1m: a mesh part names something that is not there";
    if (w[8] != 1) return "body.g1m: a mesh part must be drawn in one go";
    const uint32_t most = layouts[w[1]].vertices;
    if (static_cast<uint64_t>(w[10]) + w[11] > most || static_cast<uint64_t>(w[12]) + w[13] > indices[w[7]])
      return "body.g1m: a mesh part goes past its vertices or indices";
    View& list = lists[w[7]];
    for (uint32_t k = 0; k < w[13]; ++k) {
      list.at = 2 * (w[12] + k);
      if (list.U16() >= most) return "body.g1m: an index goes past the vertices";
    }
    parts.push_back({w[1], w[2], w[4], w[7], w[12], w[13]});
  }
  if (!s[8].Done()) return "body.g1m: bad mesh parts";

  for (const Cloth& cloth : n.cloths) {
    // The fixed points hang on this palette, by joint number (FUN_00659cf0).
    if (cloth.palette >= matrices.size() || cloth.highest_place >= matrices[cloth.palette] || !numbered[cloth.palette])
      return "body.g1m: a cloth whose fixed points hang on nothing";
  }
  // Weights that are finite, not negative and make 1 together; a point with others flies off towards the map's origin.
  const auto weighed = [](const uint8_t* at, uint32_t number, bool all) {
    float sum = 0;
    for (uint32_t i = 0; i < number; ++i) {
      float x;
      std::memcpy(&x, at + 4 * i, 4);
      if (!(x >= 0 && x <= 1.001f)) return false;
      sum += x;
    }
    return sum <= 1.001f && (!all || sum >= 0.999f);
  };
  // The shader of the cloth (ActionRCSTD) tells its vertices apart by the four bytes at 72. If any is set, the vertex lies
  // on the net and names 4 x 4 points. Otherwise its place counts as it is, with its fourth value, and all four weights and
  // matrices (times 3) are used, whatever the part says. The shadow's shader uses as many as the part says.
  const auto check_cloth = [&](const Part& part, uint32_t points) -> const char* {
    const Layout& layout = layouts[part.layout];
    if (!layout.cloth) return "body.g1m: a cloth part without cloth vertices";
    if (matrices[part.palette] > kClothMatrices) return "body.g1m: more than 8 joints in the palette of a cloth part";
    View list = lists[part.list];
    list.at = 2 * part.from;
    for (uint32_t k = 0; k < part.count; ++k) {
      const uint8_t* v = data[layout.buffer] + 108 * list.U16();
      if (v[72] | v[73] | v[74] | v[75]) {
        for (uint32_t b = 68; b < 84; ++b)
          if (v[b] >= points) return "body.g1m: a cloth vertex names a point that is not there";
        continue;
      }
      for (uint32_t b = 68; b < 72; ++b)
        if (v[b] % 3 || v[b] / 3u >= matrices[part.palette])
          return "body.g1m: a fixed cloth vertex names a joint that is not there";
      float one;
      std::memcpy(&one, v + 12, 4);
      if (!(one > 0.999f && one < 1.001f) || !weighed(v + 16, 4, true) || !weighed(v + 16, part.weights + 1, true))
        return "body.g1m: a fixed cloth vertex whose weights do not make 1";
    }
    return nullptr;
  };
  // The other shaders work out the last weight themselves, so only wrong ones among those before it do harm.
  const auto check_plain = [&](const Part& part) -> const char* {
    const Layout& layout = layouts[part.layout];
    if (layout.matrices_at == ~0u || layout.weights < part.weights) return "body.g1m: a mesh part without weights";
    View list = lists[part.list];
    list.at = 2 * part.from;
    for (uint32_t k = 0; k < part.count; ++k) {
      const uint8_t* v = data[layout.buffer] + stride[layout.buffer] * list.U16();
      for (uint32_t b = 0; b <= part.weights; ++b)
        if (v[layout.matrices_at + b] % 3 || v[layout.matrices_at + b] / 3u >= matrices[part.palette])
          return "body.g1m: a vertex names a joint that is not there";
      if (!weighed(v + layout.weights_at, part.weights, false)) return "body.g1m: a vertex with bad weights";
    }
    return nullptr;
  };
  // Near and far, each with its shadow: the game takes the far one for any officer without looking (0x50777E).
  static constexpr uint32_t kGroups[4][3] = {{0, 0, 0}, {1, 0, 1}, {0, 1, 0}, {1, 1, 1}};
  if (count[9] != 4) return "body.g1m must have two detail levels, each with its shadow";
  for (const auto& group : kGroups) {
    for (const uint32_t want : group)
      if (s[9].U32() != want) return "body.g1m must have two detail levels, each with its shadow";
    const uint64_t entries = static_cast<uint64_t>(s[9].U32()) + s[9].U32();
    if (entries == 0) return "body.g1m: an empty detail level";
    for (uint64_t e = 0; e < entries && s[9].ok; ++e) {
      const uint8_t* shader = s[9].Take(16);
      const uint32_t type = s[9].U32(), number = s[9].U32(), size = s[9].U32();
      if (!s[9].ok) break;
      // The game does not load a body with a shader that it does not know (FUN_006645c0).
      const auto is = [shader](const char* name) {
        return std::strncmp(reinterpret_cast<const char*>(shader), name, 16) == 0;
      };
      if (type == 1 ? !is("CSTD") && !is("SDCTH") : !is("STD") && !is("SHADOW"))
        return "body.g1m: a detail level with the wrong shader";
      if (type > 2) return "body.g1m: a detail level with an unknown kind of parts";
      if ((type == 1 && number >= n.cloths.size()) || (type == 2 && number >= n.strings))
        return "body.g1m: a detail level names a cloth or string that is not there";
      for (uint32_t k = 0; k < size && s[9].ok; ++k) {
        const uint32_t part = s[9].U32();
        if (part >= parts.size()) return "body.g1m: a detail level names a mesh part that is not there";
        if (const char* bad = type == 1 ? check_cloth(parts[part], n.cloths[number].points) : check_plain(parts[part]))
          return bad;
      }
      ++n.sum[19];
      n.sum[20] += size;
    }
  }
  if (!s[9].Done()) return "body.g1m: bad detail levels";
  // 7 to 9 are the extra shader settings, their names and values; 17 the draws of the mesh parts, one each.
  static constexpr uint32_t kSection[][2] = {{4, 1},  {5, 2},  {6, 3},  {10, 4}, {11, 5},
                                             {13, 6}, {15, 7}, {16, 8}, {17, 8}, {18, 9}};
  for (const auto& w : kSection) n.sum[w[0]] = count[w[1]];
  return nullptr;
}

const char* CheckBody(View f, Counts& n) {
  const uint8_t* magic = f.Take(8);
  if (!magic || std::memcmp(magic, "_M1G2300", 8) != 0) return "body.g1m is not a DW6 PC model";
  if (f.U32() != f.size) return "body.g1m is cut off";
  const uint32_t first = f.U32();
  f.U32();
  const uint32_t chunks = f.U32();
  if (!f.ok || first != 24 || chunks > 16) return "body.g1m: bad header";
  View counts{}, mesh{}, shapes{}, moving{};
  for (uint32_t i = 0; i < chunks; ++i) {
    const uint8_t* id = f.Take(8);
    const uint32_t size = f.U32();
    if (!id || size < 12) return "body.g1m: bad chunk";
    View c = f.Sub(size - 12);
    if (!c.ok) return "body.g1m is cut off";
    const auto is = [id](const char* what) { return std::memcmp(id, what, 8) == 0; };
    if (is("FM1G0200") != (i == 0)) return "body.g1m must begin with one chunk of counts";
    if (i == 0) {
      counts = c;
    } else if (is("SM1G1300")) {
      if (mesh.p) return "body.g1m: a skeleton after the mesh";  // the game ties the detail levels to it at once
      if (const char* bad = CheckSkeleton(c, n)) return bad;
    } else if (is("MM1G0200")) {
      if (n.matrices) return "body.g1m: two lists of joint matrices";
      n.matrices = c.U32();
      if (n.matrices > 1024 || (c.Take(64 * n.matrices), !c.Done())) return "body.g1m: bad joint matrices";
    } else {
      View* const chunk = is("GM1G0400") ? &mesh : is("LLOC2100") ? &shapes : is("ONUN3200") ? &moving : nullptr;
      if (!chunk) return "body.g1m: a chunk that DW6 does not know";
      if (chunk->p) return "body.g1m: two meshes or two chunks of cloth or shapes";
      *chunk = c;
    }
  }
  if (!f.Done()) return "body.g1m: bad size";
  if (n.skeletons.size() != 2 || !n.matrices || !mesh.p) return "body.g1m: skeletons, matrices or mesh missing";
  if (shapes.p)
    if (const char* bad = CheckShapes(shapes, n)) return bad;
  if (moving.p)
    if (const char* bad = CheckMoving(moving, n)) return bad;
  for (const Skeleton& s : n.skeletons)  // nothing else gives the joints of these layers a pose
    if (s.layer.size() != 1 + n.strings) return "body.g1m: a layer of joints without its string";
  if (const char* bad = CheckMesh(mesh, n)) return bad;
  // The game takes the size of its memory block from these numbers (FUN_006699a0) and then fills it from the chunks.
  n.sum[3] = n.matrices;
  if (counts.size != sizeof n.sum || std::memcmp(counts.p, n.sum, sizeof n.sum) != 0)
    return "body.g1m: its counts (FM1G) do not match its chunks";
  return nullptr;
}

const char* Read(const std::wstring& path, OutfitFile& out) {
  const HANDLE h =
      CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
  if (h == INVALID_HANDLE_VALUE) return "body.g1m or texture.g1t is missing";
  LARGE_INTEGER size = {};
  const char* bad = nullptr;
  DWORD got = 0;
  if (!GetFileSizeEx(h, &size) || size.QuadPart < 1 || size.QuadPart > kMaxFile) {
    bad = "a file is empty or larger than 16 MB";
  } else {
    out.size = static_cast<uint32_t>(size.QuadPart);
    out.data.reset(new (std::nothrow) uint8_t[out.size]);
    if (!out.data) bad = "not enough memory";
    else if (!ReadFile(h, out.data.get(), out.size, &got, nullptr) || got != out.size) bad = "a file cannot be read";
  }
  CloseHandle(h);
  return bad;
}

}  // namespace

const char* CheckOutfit(const uint8_t* body, uint32_t body_size, const uint8_t* texture, uint32_t texture_size,
                        uint32_t base_joints) {
  Counts n;
  n.base = base_joints;
  if (const char* bad = CheckTexture({texture, texture_size}, n)) return bad;
  return CheckBody({body, body_size}, n);
}

const char* ReadOutfit(const std::wstring& folder, OutfitFiles& out, uint32_t base_joints) {
  if (const char* bad = Read(folder + L"body.g1m", out.body)) return bad;
  if (const char* bad = Read(folder + L"texture.g1t", out.texture)) return bad;
  return CheckOutfit(out.body.data.get(), out.body.size, out.texture.data.get(), out.texture.size, base_joints);
}

}  // namespace dw6::game
