#pragma once
// The energy aura of the evolved outfit, the device side (docs/re/evolved_glow.md). Knows nothing about the game: it is
// told when a draw of the player's body has just been made and is about to be repeated (MaskBegin .. MaskEnd), and when
// all bodies of a view are drawn (Compose). tests/aura_glow_test.cpp runs this file on a real device.
//
// The outline: the body's draws once more into a small square picture, marked in its stencil. Shaders, textures, matrices
// and the alpha test stay those of the game, so cloth, hair and cut-out textures give the right outline by themselves.
// The horse is drawn into it as well, with depth: what it hides of the rider glows no longer, in whatever order they come.
#include <d3d9.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

namespace dw6::gfx::glow {

constexpr UINT kMaskSize = 2048, kBoxSize = 256, kBlurSize = 128, kLookSize = 512, kNoiseSize = 256;
constexpr float kSide = 420.0f;       // units: the box; an officer is about 175 tall
constexpr float kMiddle = 45.0f;      // the middle of the box over the hips
constexpr float kFollow = 0.70f;      // the part of the player's way that the smoke goes along
constexpr float kStep = 1.0f / 80;    // seconds: the smoke moves at most that often
constexpr int kSheets = 3;
constexpr int kHorse = 2;             // in place of a player's number: a horse, which only hides

struct Tones {
  float hot[4], mid[4], deep[4];
};

// Three colours from one, or from a second one for the flames (bytes, RRGGBB). Raising a colour to a power keeps its
// strongest part and lets the others fall: light blue, blue, dark blue; yellow, orange, red.
inline Tones MakeTones(uint32_t colour, uint32_t flame = 0) {
  const auto split = [](uint32_t rgb, float (&f)[3]) {
    for (int i = 0; i < 3; ++i) f[i] = static_cast<float>(rgb >> (16 - 8 * i) & 255) / 255.0f;
  };
  float c[3], s[3];
  split(colour, c);
  split(flame ? flame : colour, s);
  if (!flame) {
    const float low = std::min({s[0], s[1], s[2]}) * 0.95f;
    for (float& v : s) v -= low;
  }
  const float top = std::max({s[0], s[1], s[2], 1.0f / 255});
  Tones t = {};
  for (int i = 0; i < 3; ++i) {
    const float v = s[i] / top;
    t.hot[i] = 0.30f * c[i] + 0.70f * std::min(1.0f, 0.55f + 0.6f * c[i]);
    t.mid[i] = flame ? s[i] : std::pow(v, 2.0f);
    t.deep[i] = std::pow(v, flame ? 2.0f : 4.0f) * (flame ? 0.75f * top : 0.75f);
  }
  // A pure red, green or blue has no lighter and darker shades once it is bright: some of the hot colour gives them back.
  const float second = std::max(std::min(t.mid[0], t.mid[1]), std::min(std::max(t.mid[0], t.mid[1]), t.mid[2]));
  const float some = std::clamp((0.35f - second) * 1.4f, 0.0f, 0.5f);
  for (int i = 0; i < 3; ++i) t.mid[i] += (std::max(c[i], 0.35f) - t.mid[i]) * some;
  // White and grey light every part of the picture at once: less of it, or the cloud is one white area.
  const float even = std::min({t.mid[0], t.mid[1], t.mid[2]}) / std::max({t.mid[0], t.mid[1], t.mid[2], 1.0f / 255});
  const float grey = std::max(0.0f, even - 0.25f) / 0.75f;
  for (int i = 0; i < 3; ++i) t.mid[i] *= 1 - 0.72f * grey, t.deep[i] *= 1 - 0.55f * grey;
  return t;
}

struct Look {
  Tones tones;
  float strength = 1;   // of everything, 0..1
  float body = 1;       // of the light on the body
};

struct Scene {
  float viewproj[16];   // row vectors: clip = (x, y, z, 1) * viewproj
  float eye[3];
  float hips[3];        // the player, as drawn in this frame
  float feet;           // y of the ground under them
};

struct Api {
  HRESULT(STDMETHODCALLTYPE* SetRenderTarget)(IDirect3DDevice9*, DWORD, IDirect3DSurface9*) = nullptr;
  HRESULT(STDMETHODCALLTYPE* SetDepthStencilSurface)(IDirect3DDevice9*, IDirect3DSurface9*) = nullptr;
  long (*SetSampler)(IDirect3DDevice9*, unsigned long, unsigned long, unsigned long) = nullptr;
  void (*log)(const char*) = nullptr;
  const DWORD* vs = nullptr;
  enum Shader { kWhite, kSeed, kBlur, kSmoke, kLook, kScene, kBody, kShaders };
  const DWORD* ps[kShaders] = {};
};

class Core {
 public:
  Api api;

  bool failed() const { return failed_; }
  void ClearFailure() { failed_ = false; }

  // A draw of `player`'s body (0 or 1), or of a horse (kHorse), comes again. False: do not draw it.
  bool MaskBegin(IDirect3DDevice9* dev, int player, float visible) {
    if (failed_ || in_mask_ || !Ensure(dev)) return false;
    IDirect3DSurface9* second = nullptr;
    if (SUCCEEDED(dev->GetRenderTarget(1, &second)) && second) {
      second->Release();
      return false;  // more than one target: not a draw that we know
    }
    if (!Hold(dev)) return false;
    for (size_t i = 0; i < std::size(kMaskStates); ++i) dev->GetRenderState(kMaskStates[i], &old_[i]);
    Bind(dev, mask_rt_, mask_ds_);
    if (!cleared_) dev->Clear(0, nullptr, D3DCLEAR_STENCIL | D3DCLEAR_ZBUFFER, 0, 1.0f, 0);
    cleared_ = true;
    const DWORD bit = 1u << player;
    marked_ |= bit;
    const bool blends = old_[kBlends] != FALSE;
    const DWORD set[] = {TRUE, TRUE, TRUE, FALSE, D3DCMP_ALWAYS, bit, 0xFFFFFFFF, 0xFF, D3DSTENCILOP_KEEP,
                         D3DSTENCILOP_KEEP, D3DSTENCILOP_REPLACE, 0, FALSE,
                         // a see-through part counts where it covers a good third
                         blends ? TRUE : old_[13], blends ? static_cast<DWORD>(90 * std::clamp(visible, 0.02f, 1.0f)) : old_[14],
                         blends ? static_cast<DWORD>(D3DCMP_GREATEREQUAL) : old_[15], old_[kBlends], D3DCMP_LESSEQUAL};
    static_assert(std::size(set) == std::size(kMaskStates));
    for (size_t i = 0; i < std::size(set); ++i)
      if (set[i] != old_[i]) dev->SetRenderState(kMaskStates[i], set[i]);
    const D3DVIEWPORT9 vp = {0, 0, kMaskSize, kMaskSize, 0.0f, 1.0f};
    dev->SetViewport(&vp);
    std::memcpy(set_, set, sizeof set);
    in_mask_ = true;
    return true;
  }

  void MaskEnd(IDirect3DDevice9* dev) {
    if (!in_mask_) return;
    in_mask_ = false;
    for (size_t i = 0; i < std::size(set_); ++i)
      if (set_[i] != old_[i]) dev->SetRenderState(kMaskStates[i], old_[i]);
    GiveBack(dev);
  }

  bool Marked(int player) const { return (marked_ >> player & 1) != 0; }
  void ForgetMask() { marked_ = 0, cleared_ = false; }

  // Draws the aura of `player` as seen in `view` (0 or 1, split screen). The scene's own depth is bound.
  void Compose(IDirect3DDevice9* dev, int view, int player, const Scene& scene, const Look& look, double seconds) {
    Smoke& s = smoke_[(view & 1) * 2 + (player & 1)];
    if (failed_ || !Marked(player) || !Ensure(dev) || !EnsureSmoke(dev, s)) return;
    Corner box[4];
    if (!Box(scene, box) || !Hold(dev)) return;
    block_->Capture();
    States(dev);

    float dt = s.fresh ? 0.0f : static_cast<float>(seconds - s.last);
    s.last = seconds;
    if (!(dt >= 0) || dt > 0.5f) s.fresh = true, dt = 0;
    dt = std::min(dt, 0.05f);
    // How far the box has moved over the smoke, in box coordinates.
    float moved[2] = {0, 0};
    if (!s.fresh) {
      float d[3];
      for (int i = 0; i < 3; ++i) d[i] = scene.hips[i] - s.hips[i];
      if (Dot(d, d) > 250.0f * 250.0f) s.fresh = true;  // put somewhere else
      moved[0] = Dot(d, right_) / kSide, moved[1] = -Dot(d, up_) / kSide;
    }
    std::memcpy(s.hips, scene.hips, sizeof s.hips);
    if (s.fresh) s.age = 0, s.shift[0] = s.shift[1] = 0, moved[0] = moved[1] = 0;
    s.age += dt;
    for (int i = 0; i < 2; ++i) {
      s.shift[i] += moved[i] * (1 - kFollow);
      s.place[i] = std::fmod(s.place[i] + moved[i] * (1 - kFollow) * kSide / 256.0f, 20.0f);  // see g_place
    }
    s.clock += dt;
    if (s.clock > 400) s.clock -= 400;  // see g_time

    // the outline of this player in red, what can be seen of a horse in green
    Bind(dev, mask_rt_, mask_ds_);
    Viewport(dev, kMaskSize, kMaskSize);
    dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0, 1.0f, 0);
    dev->SetRenderState(D3DRS_STENCILENABLE, TRUE);
    dev->SetRenderState(D3DRS_STENCILFUNC, D3DCMP_EQUAL);
    dev->SetRenderState(D3DRS_STENCILMASK, 0xFF);
    dev->SetRenderState(D3DRS_STENCILPASS, D3DSTENCILOP_KEEP);
    for (const int who : {player, kHorse}) {
      if (!Marked(who)) continue;
      dev->SetRenderState(D3DRS_STENCILREF, 1u << who);
      dev->SetRenderState(D3DRS_COLORWRITEENABLE, who == kHorse ? D3DCOLORWRITEENABLE_GREEN : D3DCOLORWRITEENABLE_RED);
      Full(dev, Api::kWhite, kMaskSize);
    }
    dev->SetRenderState(D3DRS_COLORWRITEENABLE, 0xF);
    dev->SetRenderState(D3DRS_STENCILENABLE, FALSE);

    dev->SetVertexShader(vs_);
    const float time[4] = {static_cast<float>(s.clock), look.strength, look.body * look.strength, kSide};
    dev->SetPixelShaderConstantF(1, time, 1);
    dev->SetPixelShaderConstantF(2, look.tones.hot, 1);
    dev->SetPixelShaderConstantF(3, look.tones.mid, 1);
    dev->SetPixelShaderConstantF(4, look.tones.deep, 1);
    const float place[4] = {s.place[0], s.place[1], 1.0f / kSheets, 0};
    dev->SetPixelShaderConstantF(5, place, 1);

    // into the box, and blurred twice
    Corner in_box[4];
    for (int i = 0; i < 4; ++i) {
      in_box[i] = box[i];
      const float c[4] = {box[i].box[0] * 2 - 1, 1 - box[i].box[1] * 2, 0, 1};
      std::memcpy(in_box[i].pos, c, sizeof c);
    }
    dev->SetTexture(0, mask_);
    Target(dev, blur_rt_[0], kBlurSize);
    Draw(dev, Api::kSeed, in_box, kBlurSize);
    for (int pass = 0; pass < 2; ++pass) {
      const float step[4] = {pass ? 0.0f : 1.0f / kBlurSize, pass ? 1.0f / kBlurSize : 0.0f, 0, 0};
      dev->SetPixelShaderConstantF(0, step, 1);
      dev->SetTexture(1, nullptr);
      Target(dev, blur_rt_[1 - pass], kBlurSize);
      dev->SetTexture(1, blur_[pass]);
      Draw(dev, Api::kBlur, in_box, kBlurSize);
    }
    dev->SetTexture(1, blur_[0]);
    dev->SetTexture(3, noise_);

    // the smoke: at first some steps at once, so that the aura is there when a stage starts
    int steps = s.fresh ? 24 : s.age >= kStep ? 1 : 0;
    float age = s.fresh ? 1.0f / 40 : s.age;
    for (int i = 0; i < steps; ++i) {
      const float step[4] = {age, s.shift[0], s.shift[1], s.fresh ? 1.0f : 0.0f};
      dev->SetPixelShaderConstantF(0, step, 1);
      dev->SetTexture(2, nullptr);
      Target(dev, s.rt[1 - s.now], kBoxSize);
      dev->SetTexture(2, s.tex[s.now]);
      Draw(dev, Api::kSmoke, in_box, kBoxSize);
      s.now = 1 - s.now;
      s.age = 0, s.shift[0] = s.shift[1] = 0;
      s.fresh = false;
    }
    dev->SetTexture(2, s.tex[s.now]);

    const float rest[4] = {0, s.shift[0], s.shift[1], 0};
    dev->SetPixelShaderConstantF(0, rest, 1);
    dev->SetTexture(4, nullptr);
    Target(dev, look_rt_, kLookSize);
    Draw(dev, Api::kLook, in_box, kLookSize);
    dev->SetTexture(4, look_);

    // over the scene, with its own depth
    Bind(dev, held_rt_, held_ds_);
    dev->SetViewport(&held_vp_);
    dev->SetScissorRect(&held_scissor_);
    dev->SetRenderState(D3DRS_ZENABLE, held_ds_ ? TRUE : FALSE);
    dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    dev->SetRenderState(D3DRS_ALPHABLENDENABLE, TRUE);
    dev->SetRenderState(D3DRS_COLORWRITEENABLE, 7);
    const UINT w = held_vp_.Width;
    for (int i = 0; i < kSheets; ++i) {
      Corner sheet[6];
      Sheet(scene, (static_cast<float>(i) - 0.5f * (kSheets - 1)) * 22.0f, sheet);
      dev->SetPixelShader(ps_[Api::kScene]);
      Half(dev, w, held_vp_.Height);
      dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 4, sheet, sizeof(Corner));
    }
    // the light on the body lies in front of it, so that the body does not hide it from itself
    Corner front[4];
    std::memcpy(front, box, sizeof front);
    Front(scene, front);
    const float edge[4] = {EdgeWidth(scene, 0), EdgeWidth(scene, 1), 0, 0};
    dev->SetPixelShaderConstantF(6, edge, 1);
    dev->SetPixelShader(ps_[Api::kBody]);
    dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, front, sizeof(Corner));

    for (DWORD i = 0; i < 5; ++i) dev->SetTexture(i, nullptr);
    block_->Apply();
    Unhold();
  }

  // Everything in video memory. Before a Reset, and when the aura is switched off.
  void Release() {
    Unhold();
    for (Smoke& s : smoke_) {
      for (int i = 0; i < 2; ++i) Drop(s.rt[i]), Drop(s.tex[i]);
      s = {};
    }
    for (int i = 0; i < 2; ++i) Drop(blur_rt_[i]), Drop(blur_[i]);
    Drop(look_rt_), Drop(look_), Drop(mask_rt_), Drop(mask_), Drop(mask_ds_), Drop(noise_), Drop(block_);
    ready_ = false;
    in_mask_ = false;
    ForgetMask();
  }
  void ReleaseShaders() {
    Drop(vs_), Drop(decl_);
    for (auto*& p : ps_) Drop(p);
  }

 private:
  struct Corner {
    float pos[4], box[2], scr[4];
  };
  struct Smoke {
    IDirect3DTexture9* tex[2] = {};
    IDirect3DSurface9* rt[2] = {};
    int now = 0;
    bool fresh = true;
    double last = 0, clock = 0;
    float hips[3] = {}, age = 0, shift[2] = {}, place[2] = {};
  };
  static constexpr D3DRENDERSTATETYPE kMaskStates[] = {
      D3DRS_ZENABLE,           D3DRS_ZWRITEENABLE,    D3DRS_STENCILENABLE, D3DRS_TWOSIDEDSTENCILMODE,
      D3DRS_STENCILFUNC,       D3DRS_STENCILREF,      D3DRS_STENCILMASK,   D3DRS_STENCILWRITEMASK,
      D3DRS_STENCILFAIL,       D3DRS_STENCILZFAIL,    D3DRS_STENCILPASS,   D3DRS_COLORWRITEENABLE,
      D3DRS_SCISSORTESTENABLE, D3DRS_ALPHATESTENABLE, D3DRS_ALPHAREF,      D3DRS_ALPHAFUNC,
      D3DRS_ALPHABLENDENABLE,  D3DRS_ZFUNC};
  static constexpr size_t kBlends = 16;

  template <typename T>
  static void Drop(T*& p) {
    if (p) p->Release(), p = nullptr;
  }
  static float Dot(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  static bool Unit(float* v) {
    const float l = std::sqrt(Dot(v, v));
    if (!(l > 1e-4f)) return false;
    for (int i = 0; i < 3; ++i) v[i] /= l;
    return true;
  }
  static void Cross(const float* a, const float* b, float* out) {
    out[0] = a[1] * b[2] - a[2] * b[1], out[1] = a[2] * b[0] - a[0] * b[2], out[2] = a[0] * b[1] - a[1] * b[0];
  }
  static void Clip(const Scene& s, const float* p, float* out) {
    for (int i = 0; i < 4; ++i)
      out[i] = p[0] * s.viewproj[i] + p[1] * s.viewproj[4 + i] + p[2] * s.viewproj[8 + i] + s.viewproj[12 + i];
  }

  bool Fail(const char* what, HRESULT hr) {
    char line[160];
    std::snprintf(line, sizeof line, "%s (%08lX), no energy aura", what, static_cast<unsigned long>(hr));
    if (api.log) api.log(line);
    Release();
    failed_ = true;
    return false;
  }

  // ---- the target and the depth surface of the scene ----
  bool Hold(IDirect3DDevice9* dev) {
    Unhold();
    if (FAILED(dev->GetRenderTarget(0, &held_rt_)) || !held_rt_) return false;
    if (FAILED(dev->GetDepthStencilSurface(&held_ds_))) held_ds_ = nullptr;
    dev->GetViewport(&held_vp_);
    dev->GetScissorRect(&held_scissor_);
    return true;
  }
  void Unhold() { Drop(held_rt_), Drop(held_ds_); }
  // Depth off first: the two never differ in size or samples while both are bound (scene_msaa.cpp counts on it).
  void Bind(IDirect3DDevice9* dev, IDirect3DSurface9* rt, IDirect3DSurface9* ds) {
    api.SetDepthStencilSurface(dev, nullptr);
    api.SetRenderTarget(dev, 0, rt);
    if (ds) api.SetDepthStencilSurface(dev, ds);
  }
  void GiveBack(IDirect3DDevice9* dev) {
    Bind(dev, held_rt_, held_ds_);
    dev->SetViewport(&held_vp_);  // a new target resets both
    dev->SetScissorRect(&held_scissor_);
    Unhold();
  }

  // ---- drawing ----
  static void Viewport(IDirect3DDevice9* dev, UINT w, UINT h) {
    const D3DVIEWPORT9 vp = {0, 0, w, h, 0.0f, 1.0f};
    dev->SetViewport(&vp);
  }
  void Target(IDirect3DDevice9* dev, IDirect3DSurface9* rt, UINT size) {
    Bind(dev, rt, nullptr);
    Viewport(dev, size, size);
  }
  static void Half(IDirect3DDevice9* dev, UINT w, UINT h) {
    const float half[4] = {-1.0f / static_cast<float>(w), 1.0f / static_cast<float>(h), 0, 0};
    dev->SetVertexShaderConstantF(0, half, 1);
  }
  void Draw(IDirect3DDevice9* dev, Api::Shader ps, const Corner (&q)[4], UINT size) {
    Half(dev, size, size);
    dev->SetPixelShader(ps_[ps]);
    dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, q, sizeof(Corner));
  }
  void Full(IDirect3DDevice9* dev, Api::Shader ps, UINT size) {
    Corner q[4] = {};
    for (int i = 0; i < 4; ++i) q[i].pos[0] = i & 1 ? 1.0f : -1.0f, q[i].pos[1] = i & 2 ? -1.0f : 1.0f, q[i].pos[3] = 1;
    dev->SetVertexShader(vs_);
    Draw(dev, ps, q, size);
  }
  void States(IDirect3DDevice9* dev) {
    static const struct { D3DRENDERSTATETYPE rs; DWORD v; } kStates[] = {
        {D3DRS_ZENABLE, FALSE},          {D3DRS_ZWRITEENABLE, FALSE},
        {D3DRS_ALPHABLENDENABLE, FALSE}, {D3DRS_SEPARATEALPHABLENDENABLE, FALSE},
        {D3DRS_SRCBLEND, D3DBLEND_ONE},  {D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA},
        {D3DRS_BLENDOP, D3DBLENDOP_ADD}, {D3DRS_ALPHATESTENABLE, FALSE},
        {D3DRS_STENCILENABLE, FALSE},    {D3DRS_TWOSIDEDSTENCILMODE, FALSE},
        {D3DRS_CULLMODE, D3DCULL_NONE},  {D3DRS_FILLMODE, D3DFILL_SOLID},
        {D3DRS_COLORWRITEENABLE, 0xF},   {D3DRS_SRGBWRITEENABLE, FALSE},
        {D3DRS_SCISSORTESTENABLE, FALSE},{D3DRS_FOGENABLE, FALSE},
        {D3DRS_CLIPPLANEENABLE, 0},      {D3DRS_MULTISAMPLEMASK, 0xFFFFFFFF},
        {D3DRS_DEPTHBIAS, 0},            {D3DRS_SLOPESCALEDEPTHBIAS, 0}};
    for (const auto& s : kStates) dev->SetRenderState(s.rs, s.v);
    dev->SetVertexDeclaration(decl_);
    for (DWORD i = 0; i < 5; ++i) {
      dev->SetTexture(i, nullptr);
      api.SetSampler(dev, i, D3DSAMP_MINFILTER, D3DTEXF_LINEAR);
      api.SetSampler(dev, i, D3DSAMP_MAGFILTER, D3DTEXF_LINEAR);
      api.SetSampler(dev, i, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
      api.SetSampler(dev, i, D3DSAMP_ADDRESSU, i == 3 ? D3DTADDRESS_WRAP : D3DTADDRESS_CLAMP);
      api.SetSampler(dev, i, D3DSAMP_ADDRESSV, i == 3 ? D3DTADDRESS_WRAP : D3DTADDRESS_CLAMP);
      api.SetSampler(dev, i, D3DSAMP_SRGBTEXTURE, FALSE);
      api.SetSampler(dev, i, D3DSAMP_MAXMIPLEVEL, 0);
    }
  }

  // ---- the box in the world ----
  // `out`: its four corners. False if the player is behind the camera or it stands on them.
  bool Box(const Scene& s, Corner (&out)[4]) {
    static constexpr float kUp[3] = {0, 1, 0};
    for (int i = 0; i < 3; ++i) towards_[i] = s.eye[i] - s.hips[i];
    distance_ = std::sqrt(Dot(towards_, towards_));
    if (!Unit(towards_) || distance_ < 30) return false;
    Cross(kUp, towards_, right_);
    if (!Unit(right_)) return false;
    float camera_up[3];
    Cross(towards_, right_, camera_up);
    for (int i = 0; i < 3; ++i) up_[i] = kUp[i] * 0.6f + camera_up[i] * 0.4f;  // seen from above it still has a height
    if (!Unit(up_)) return false;
    for (int i = 0; i < 4; ++i) Point(s, static_cast<float>(i & 1), static_cast<float>(i >> 1), out[i]);
    for (const Corner& c : out)
      if (c.pos[3] < 5) return false;
    // +x of the box is +x of the screen
    return out[1].scr[0] / out[1].scr[3] > out[0].scr[0] / out[0].scr[3];
  }
  void World(const Scene& s, float x, float y, float* p) const {
    const float a = (x - 0.5f) * kSide, b = (0.5f - y) * kSide + kMiddle;
    for (int i = 0; i < 3; ++i) p[i] = s.hips[i] + right_[i] * a + up_[i] * b;
  }
  void Point(const Scene& s, float x, float y, Corner& c) const {
    float p[3];
    World(s, x, y, p);
    Clip(s, p, c.pos);
    std::memcpy(c.scr, c.pos, sizeof c.scr);
    c.box[0] = x, c.box[1] = y;
  }
  // The same place on the screen with the depth of a point that is `d` units nearer to the camera.
  static void Nearer(const Scene& s, const float* p, float d, Corner& c) {
    float to[3] = {s.eye[0] - p[0], s.eye[1] - p[1], s.eye[2] - p[2]};
    const float l = std::sqrt(Dot(to, to));
    d = std::min(d, l * 0.6f) / l;
    float q[3], clip[4];
    for (int i = 0; i < 3; ++i) q[i] = p[i] + to[i] * d;
    Clip(s, q, clip);
    c.pos[2] = clip[2] / clip[3] * c.pos[3];
  }
  // One sheet of the aura as two rows: upright behind the player, and below their feet along the ground towards the
  // camera. `d`: this sheet's distance from the middle one.
  void Sheet(const Scene& s, float d, Corner (&out)[6]) const {
    const float foot = std::clamp(0.5f - (s.feet + 6 - s.hips[1] - kMiddle * up_[1]) / (kSide * std::max(up_[1], 0.2f)),
                                  0.4f, 0.95f);
    for (int i = 0; i < 6; ++i) {
      const float x = static_cast<float>(i & 1), y = i < 2 ? 0.0f : i < 4 ? foot : 1.0f;
      Point(s, x, y, out[i]);
      float p[3];
      World(s, x, y, p);
      if (i >= 4) {  // where the line from the eye meets the ground
        const float fall = s.eye[1] - p[1], ground = s.feet + 6;
        if (fall > 1 && s.eye[1] > ground + 1) {
          const float t = (s.eye[1] - ground) / fall;
          if (t < 1)
            for (int k = 0; k < 3; ++k) p[k] = s.eye[k] + (p[k] - s.eye[k]) * t;
        }
      }
      Nearer(s, p, d, out[i]);
    }
  }
  void Front(const Scene& s, Corner (&out)[4]) const {
    for (Corner& c : out) {
      float p[3];
      World(s, c.box[0], c.box[1], p);
      Nearer(s, p, 75, c);
    }
  }
  // 2.2 units at the player's distance, on the screen (0..1), sideways and upwards.
  float EdgeWidth(const Scene& s, int axis) const {
    float a[4], b[4], p[3];
    Clip(s, s.hips, a);
    for (int i = 0; i < 3; ++i) p[i] = s.hips[i] + (axis ? up_[i] : right_[i]) * 2.2f;
    Clip(s, p, b);
    return std::max(std::fabs(b[axis] / b[3] - a[axis] / a[3]) * 0.5f, 0.75f / kMaskSize);
  }

  // ---- resources ----
  static HRESULT MakeTarget(IDirect3DDevice9* dev, UINT size, D3DFORMAT format, IDirect3DTexture9** tex,
                            IDirect3DSurface9** rt) {
    const HRESULT hr = dev->CreateTexture(size, size, 1, D3DUSAGE_RENDERTARGET, format, D3DPOOL_DEFAULT, tex, nullptr);
    return FAILED(hr) ? hr : (*tex)->GetSurfaceLevel(0, rt);
  }

  bool Ensure(IDirect3DDevice9* dev) {
    if (ready_) return true;
    if (failed_) return false;
    HRESULT hr = S_OK;
    if (!vs_) hr = dev->CreateVertexShader(api.vs, &vs_);
    for (int i = 0; i < Api::kShaders && SUCCEEDED(hr); ++i)
      if (!ps_[i]) hr = dev->CreatePixelShader(api.ps[i], &ps_[i]);
    if (FAILED(hr)) return Fail("cannot create the shaders", hr);
    if (!decl_) {
      const D3DVERTEXELEMENT9 elems[] = {
          {0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
          {0, 16, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
          {0, 24, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 1},
          D3DDECL_END()};
      if (FAILED(hr = dev->CreateVertexDeclaration(elems, &decl_))) return Fail("cannot create the vertex format", hr);
    }
    hr = MakeTarget(dev, kMaskSize, D3DFMT_A8R8G8B8, &mask_, &mask_rt_);
    if (SUCCEEDED(hr))
      hr = dev->CreateDepthStencilSurface(kMaskSize, kMaskSize, D3DFMT_D24S8, D3DMULTISAMPLE_NONE, 0, FALSE, &mask_ds_,
                                          nullptr);
    for (int i = 0; i < 2 && SUCCEEDED(hr); ++i) hr = MakeTarget(dev, kBlurSize, D3DFMT_A8R8G8B8, &blur_[i], &blur_rt_[i]);
    if (SUCCEEDED(hr)) hr = MakeTarget(dev, kLookSize, D3DFMT_A16B16G16R16F, &look_, &look_rt_);
    if (SUCCEEDED(hr)) hr = MakeNoise(dev);
    if (SUCCEEDED(hr)) hr = dev->CreateStateBlock(D3DSBT_ALL, &block_);
    if (FAILED(hr)) return Fail("cannot create the textures", hr);
    ready_ = true;
    return true;
  }
  bool EnsureSmoke(IDirect3DDevice9* dev, Smoke& s) {
    if (s.rt[1]) return true;
    for (int i = 0; i < 2; ++i)
      if (const HRESULT hr = MakeTarget(dev, kBoxSize, D3DFMT_A16B16G16R16F, &s.tex[i], &s.rt[i]); FAILED(hr))
        return Fail("cannot create the smoke", hr);
    s.fresh = true;
    return true;
  }

  // Four clouds of five octaves each, which repeat at the borders.
  HRESULT MakeNoise(IDirect3DDevice9* dev) {
    std::vector<float> v(kNoiseSize * kNoiseSize);
    std::vector<uint32_t> out(v.size(), 0);
    uint32_t seed = 0x2F6E2B1;
    for (int channel = 0; channel < 4; ++channel) {
      std::fill(v.begin(), v.end(), 0.0f);
      float gain = 1;
      for (UINT cells = 4; cells <= 64; cells *= 2, gain *= 0.52f) {
        std::vector<float> g(cells * cells * 2);
        for (size_t i = 0; i < g.size(); i += 2) {
          seed = seed * 1664525u + 1013904223u;
          const float a = static_cast<float>(seed >> 8) * (6.2831853f / 16777216.0f);
          g[i] = std::cos(a), g[i + 1] = std::sin(a);
        }
        const float scale = static_cast<float>(cells) / kNoiseSize;
        for (UINT y = 0; y < kNoiseSize; ++y)
          for (UINT x = 0; x < kNoiseSize; ++x) {
            const float fx = static_cast<float>(x) * scale, fy = static_cast<float>(y) * scale;
            const UINT ix = static_cast<UINT>(fx), iy = static_cast<UINT>(fy);
            const float ax = fx - static_cast<float>(ix), ay = fy - static_cast<float>(iy);
            const auto corner = [&](UINT cx, UINT cy) {
              const size_t i = 2 * (((iy + cy) % cells) * cells + (ix + cx) % cells);
              return g[i] * (ax - static_cast<float>(cx)) + g[i + 1] * (ay - static_cast<float>(cy));
            };
            const auto ease = [](float t) { return t * t * t * (t * (t * 6 - 15) + 10); };
            const float sx = ease(ax), sy = ease(ay);
            const float top = corner(0, 0) + (corner(1, 0) - corner(0, 0)) * sx;
            const float low = corner(0, 1) + (corner(1, 1) - corner(0, 1)) * sx;
            v[y * kNoiseSize + x] += gain * (top + (low - top) * sy);
          }
      }
      for (size_t i = 0; i < v.size(); ++i)
        out[i] |= static_cast<uint32_t>(std::clamp(v[i] * 0.72f + 0.5f, 0.0f, 1.0f) * 255 + 0.5f) << 8 * channel;
    }
    // Through a copy in system memory: a device of the newer kind (9Ex) has no managed textures.
    IDirect3DTexture9* from = nullptr;
    HRESULT hr = dev->CreateTexture(kNoiseSize, kNoiseSize, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_SYSTEMMEM, &from, nullptr);
    if (SUCCEEDED(hr))
      hr = dev->CreateTexture(kNoiseSize, kNoiseSize, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &noise_, nullptr);
    D3DLOCKED_RECT r;
    if (SUCCEEDED(hr) && SUCCEEDED(hr = from->LockRect(0, &r, nullptr, 0))) {
      for (UINT y = 0; y < kNoiseSize; ++y)
        std::memcpy(static_cast<uint8_t*>(r.pBits) + y * r.Pitch, &out[y * kNoiseSize], kNoiseSize * 4);
      from->UnlockRect(0);
      hr = dev->UpdateTexture(from, noise_);
    }
    if (from) from->Release();
    return hr;
  }

  bool failed_ = false, ready_ = false, in_mask_ = false;
  uint32_t marked_ = 0;  // bit per player and for horses: the outline has something
  bool cleared_ = false;
  DWORD old_[std::size(kMaskStates)] = {}, set_[std::size(kMaskStates)] = {};
  IDirect3DSurface9 *held_rt_ = nullptr, *held_ds_ = nullptr;
  D3DVIEWPORT9 held_vp_ = {};
  RECT held_scissor_ = {};
  IDirect3DTexture9 *mask_ = nullptr, *blur_[2] = {}, *look_ = nullptr, *noise_ = nullptr;
  IDirect3DSurface9 *mask_rt_ = nullptr, *mask_ds_ = nullptr, *blur_rt_[2] = {}, *look_rt_ = nullptr;
  Smoke smoke_[4];
  IDirect3DVertexShader9* vs_ = nullptr;
  IDirect3DPixelShader9* ps_[Api::kShaders] = {};
  IDirect3DVertexDeclaration9* decl_ = nullptr;
  IDirect3DStateBlock9* block_ = nullptr;
  float right_[3] = {}, up_[3] = {}, towards_[3] = {}, distance_ = 0;
};

}  // namespace dw6::gfx::glow
