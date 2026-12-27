// The animation of the transformation in battle ([Content] transform = 3; docs/re/more_outfits.md 13.13): our own poses of
// chest, head, arms and knees (transform_poses.inc, from tools/anim/transform_poses.py) on the stance of the officer.
//
// The clip is his stance file with new curves behind its end for the joints that move; all others (cloth, hands, face)
// go on as in the stance. So it begins and ends in the pose of the stance with every moveset and needs no file.
// Thigh and shin of every officer are equally long: the bend of the knees is worked out in that length alone, with the
// feet where the stance has them.
#include "game/transform_clip.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <iterator>

namespace dw6::game {
namespace {

struct Key {
  int frame;
  bool posed;   // false: the stance
  bool sudden;  // fast from the key before
  float dip;
  float turn[11][4];
};
#include "game/transform_poses.inc"

constexpr int kStep = 3, kKnots = kTransformFrames / kStep;  // a knot every three frames
static_assert(kKeys[std::size(kKeys) - 1].frame == kTransformFrames);
constexpr int kHip = 1, kPelvis = 2, kSpine = 19, kChest = 20;
constexpr int kLegs[2][3] = {{5, 11, 15}, {6, 12, 16}};
constexpr float kRestOfLeg = 26;  // hips and ankles, about the same in every officer: only the depth of the dip needs it

struct V3 { float x, y, z; };
struct Quat { float x, y, z, w; };
V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
float Dot(Quat a, Quat b) { return a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w; }
V3 Cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
V3 Unit(V3 a) { const float l = std::sqrt(Dot(a, a)); return {a.x / l, a.y / l, a.z / l}; }
Quat Unit(Quat a) { const float l = std::sqrt(Dot(a, a)); return {a.x / l, a.y / l, a.z / l, a.w / l}; }
Quat Inverse(Quat a) { return {-a.x, -a.y, -a.z, a.w}; }
Quat operator*(Quat a, Quat b) {
  return {a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
          a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w, a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z};
}
V3 Turn(Quat q, V3 v) {
  const Quat r = q * Quat{v.x, v.y, v.z, 0} * Inverse(q);
  return {r.x, r.y, r.z};
}
Quat About(V3 axis, float angle) {
  const float s = std::sin(angle / 2);
  return {axis.x * s, axis.y * s, axis.z * s, std::cos(angle / 2)};
}
Quat Arc(V3 a, V3 b) {  // the shortest turn from a to b
  a = Unit(a), b = Unit(b);
  const V3 c = Cross(a, b);
  return Unit(Quat{c.x, c.y, c.z, 1 + Dot(a, b)});
}
Quat Between(Quat a, Quat b, float t) {
  float d = Dot(a, b);
  if (d < 0) b = {-b.x, -b.y, -b.z, -b.w}, d = -d;
  float s = 1 - t;
  if (d < 0.9995f) {
    const float o = std::acos(d);
    s = std::sin(s * o), t = std::sin(t * o);
  }
  return Unit(Quat{a.x * s + b.x * t, a.y * s + b.y * t, a.z * s + b.z * t, a.w * s + b.w * t});
}

// A G1A file (docs/formats/g1a.md). Every read is checked against its size once, in Open.
class Clip {
 public:
  bool Open(const uint8_t* data, size_t size) {
    data_ = data, size_ = size;
    if (size < 0x30 || std::memcmp(data, "_A1G2400", 8) || !data[0xE]) return false;
    group_ = (U32(0x20) + 2ull) * 16;
    if (group_ + 4 > size) return false;
    count_ = U16(group_);
    if (group_ + 4 + 8ull * count_ > size) return false;
    for (const int joint : {kHip, kPelvis, kSpine}) if (!Good(joint)) return false;
    for (const int joint : kPosed) if (!Good(joint)) return false;
    for (const auto& leg : kLegs) for (const int joint : leg) if (!Good(joint)) return false;
    return U32(Track(kHip)) == 4;
  }
  float Length() const { return F32(0x10); }
  size_t Track(int joint) const {  // where its curves are described: the kind, then {count, place} of each
    for (size_t i = 0; i < count_; ++i)
      if (U32(group_ + 4 + 8 * i) == static_cast<uint32_t>(joint)) return group_ + U32(group_ + 8 + 8 * i) * 16ull;
    return 0;
  }
  Quat Rotation(int joint, float time) const {
    const size_t t = Track(joint);
    return Unit(Quat{Value(t, 0, time), Value(t, 1, time), Value(t, 2, time), Value(t, 3, time)});
  }
  V3 Position(int joint, float time) const {
    const size_t t = Track(joint);
    return {Value(t, 4, time), Value(t, 5, time), Value(t, 6, time)};
  }

 private:
  uint32_t U32(size_t at) const { uint32_t v; std::memcpy(&v, data_ + at, 4); return v; }
  uint32_t U16(size_t at) const { uint16_t v; std::memcpy(&v, data_ + at, 2); return v; }
  float F32(size_t at) const { float v; std::memcpy(&v, data_ + at, 4); return v; }
  bool Good(int joint) const {  // kind 2: four curves of the rotation, kind 4: and three of the position
    const size_t t = Track(joint);
    if (!t || t + 4 > size_) return false;
    const uint32_t kind = U32(t), curves = kind == 2 ? 4 : kind == 4 ? 7 : 0;
    if (!curves || t + 4 + 8 * curves > size_) return false;
    for (uint32_t c = 0; c < curves; ++c) {
      const uint64_t n = U32(t + 4 + 8 * c), at = t + U32(t + 8 + 8 * c) * 16ull;
      if (!n || n > 0x10000 || at + 20 * n > size_) return false;
    }
    return true;
  }
  float Value(size_t track, int curve, float time) const {
    const uint32_t n = U32(track + 4 + 8 * curve);
    const size_t keys = track + U32(track + 8 + 8 * curve) * size_t{16}, times = keys + 16 * n;
    uint32_t k = 0;
    while (k + 1 < n && F32(times + 4 * k) <= time) ++k;
    const float from = k ? F32(times + 4 * (k - 1)) : 0, to = F32(times + 4 * k);
    const float u = to > from ? std::clamp((time - from) / (to - from), 0.0f, 1.0f) : 0;
    return ((F32(keys + 16 * k) * u + F32(keys + 16 * k + 4)) * u + F32(keys + 16 * k + 8)) * u + F32(keys + 16 * k + 12);
  }

  const uint8_t* data_ = nullptr;
  size_t size_ = 0, group_ = 0;
  uint32_t count_ = 0;
};

struct Pose {  // the joints that move, at one moment
  Quat body[std::size(kPosed)], leg[2][3];
  V3 hips;
};

Pose At(const Clip& stance, int frame) {
  const float time = std::min(frame / 60.0f, stance.Length());
  size_t k = 0;
  while (k + 2 < std::size(kKeys) && kKeys[k + 1].frame <= frame) ++k;
  const Key &from = kKeys[k], &to = kKeys[k + 1];
  const float x = static_cast<float>(frame - from.frame) / static_cast<float>(to.frame - from.frame);
  const float w = to.sudden ? 1 - (1 - x) * (1 - x) * (1 - x) : x * x * (3 - 2 * x);

  Pose p;
  const Quat root = stance.Rotation(kHip, time), spine = root * stance.Rotation(kSpine, time);
  for (size_t j = 0; j < std::size(kPosed); ++j) {
    const bool chest = kPosed[j] == kChest;
    Quat own = stance.Rotation(kPosed[j], time);
    if (chest) own = spine * own;
    const auto turn = [&](const Key& key) {
      const float* t = key.turn[j];
      return key.posed ? Quat{t[0], t[1], t[2], t[3]} : own;
    };
    p.body[j] = Between(turn(from), turn(to), w);
    if (chest) p.body[j] = Inverse(spine) * p.body[j];
  }

  const float dip = from.dip + (to.dip - from.dip) * w;
  const Quat pelvis = root * stance.Rotation(kPelvis, time);
  float height = 0;
  for (int i = 0; i < 2; ++i) {
    const auto& along = kAlong[i];
    const Quat thigh = pelvis * stance.Rotation(kLegs[i][0], time), shin = thigh * stance.Rotation(kLegs[i][1], time);
    const Quat foot = shin * stance.Rotation(kLegs[i][2], time);
    const V3 a = Turn(thigh, {along[0][0], along[0][1], along[0][2]}), b = Turn(shin, {along[1][0], along[1][1], along[1][2]});
    const V3 way = a + b, want = {way.x, way.y + dip, way.z};  // from the hip to the ankle: now, and with lower hips
    height -= way.y / 2;
    // Of the knee. The two directions give it, but not when the leg is straight: there the thigh has the say.
    const V3 knee = Turn(thigh, {kKnee[i][0], kKnee[i][1], kKnee[i][2]}), bent = Cross(a, b);
    V3 axis = {bent.x + knee.x * 0.2f, bent.y + knee.y * 0.2f, bent.z + knee.z * 0.2f};
    const float along_way = Dot(axis, way) / Dot(way, way);
    axis = Unit(V3{axis.x - way.x * along_way, axis.y - way.y * along_way, axis.z - way.z * along_way});
    const auto bend = [](V3 v) { return std::acos(std::min(1.0f, std::sqrt(Dot(v, v)) / 2)); };  // half of the knee's
    const float more = bend(want) - bend(way);
    const Quat swing = Arc(way, want), upper = swing * About(axis, -more) * thigh, lower = swing * About(axis, more) * shin;
    p.leg[i][0] = Inverse(pelvis) * upper;
    p.leg[i][1] = Inverse(upper) * lower;
    p.leg[i][2] = Inverse(lower) * foot;
  }
  p.hips = stance.Position(kHip, time);
  if (height > 0.5f) p.hips.y -= dip * std::max(0.0f, p.hips.y - kRestOfLeg) / height;
  return p;
}

class Writer {
 public:
  explicit Writer(std::vector<uint8_t>& out) : out_(out) {}
  // Curve number `curve` of the track at `track` becomes a smooth line through the knots.
  void Curve(size_t track, int curve, const float (&v)[kKnots + 1]) {
    const size_t at = out_.size();
    out_.resize(at + (16 + 4) * kKnots + (16 - 4 * kKnots % 16) % 16);
    for (int i = 0; i < kKnots; ++i) {
      const float in = i ? (v[i + 1] - v[i - 1]) / 2 : v[1] - v[0];
      const float end = i + 2 <= kKnots ? (v[i + 2] - v[i]) / 2 : v[i + 1] - v[i];
      const float d = v[i + 1] - v[i], key[4] = {in + end - 2 * d, 3 * d - 2 * in - end, in, v[i]};
      const float time = static_cast<float>((i + 1) * kStep) / 60;
      std::memcpy(&out_[at + 16 * i], key, 16);
      std::memcpy(&out_[at + 16 * kKnots + 4 * i], &time, 4);
    }
    const uint32_t entry[2] = {kKnots, static_cast<uint32_t>((at - track) / 16)};
    std::memcpy(&out_[track + 4 + 8 * curve], entry, 8);
  }

 private:
  std::vector<uint8_t>& out_;
};

}  // namespace

std::vector<uint8_t> MakeTransformClip(const uint8_t* stance, size_t size) {
  Clip clip;
  if (!clip.Open(stance, size)) return {};
  Pose poses[kKnots + 1];
  for (int i = 0; i <= kKnots; ++i) poses[i] = At(clip, i * kStep);

  std::vector<uint8_t> out(stance, stance + size);
  out.resize((size + 15) & ~size_t{15});
  Writer write(out);
  const auto rotation = [&](int joint, auto of) {
    Quat q[kKnots + 1];
    for (int i = 0; i <= kKnots; ++i) {
      q[i] = of(poses[i]);
      if (i && Dot(q[i], q[i - 1]) < 0) q[i] = {-q[i].x, -q[i].y, -q[i].z, -q[i].w};
    }
    for (int c = 0; c < 4; ++c) {
      float v[kKnots + 1];
      for (int i = 0; i <= kKnots; ++i) v[i] = (&q[i].x)[c];
      write.Curve(clip.Track(joint), c, v);
    }
  };
  for (size_t j = 0; j < std::size(kPosed); ++j) rotation(kPosed[j], [&](const Pose& p) { return p.body[j]; });
  for (int i = 0; i < 2; ++i)
    for (int k = 0; k < 3; ++k) rotation(kLegs[i][k], [&](const Pose& p) { return p.leg[i][k]; });
  for (int c = 0; c < 3; ++c) {
    float v[kKnots + 1];
    for (int i = 0; i <= kKnots; ++i) v[i] = (&poses[i].hips.x)[c];
    write.Curve(clip.Track(kHip), 4 + c, v);
  }
  const uint32_t blocks = static_cast<uint32_t>(out.size() / 16);
  const float length = kTransformFrames / 60.0f;
  std::memcpy(&out[8], &blocks, 4);
  std::memcpy(&out[0x10], &length, 4);
  return out;
}

}  // namespace dw6::game
