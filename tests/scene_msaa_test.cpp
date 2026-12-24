// Host test of the scene MSAA core (src/gfx/scene_msaa_core.h) on a real Direct3D 9 device, without
// the game: synthetic passes shaped like the game's frame (docs/re/antialiasing.md 7), pixels checked
// by reading them back.
//   scene_msaa_test            all checks at 1280x720
//   scene_msaa_test bench [level [fp16]]   also memory, address space and GPU times at 3840x2160, for
//                                          one level and format (clean memory figures) or for all
#include <windows.h>
#include <d3d9.h>
#include <dxgi1_4.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "gfx/scene_msaa_core.h"
#include "scene_msaa_ps.h"
#include "scene_msaa_vs.h"

using dw6::gfx::msaa::Core;

namespace {

int g_failures = 0;
int g_checks = 0;
#define CHECK(cond, ...)                          \
  do {                                            \
    ++g_checks;                                   \
    if (!(cond)) {                                \
      ++g_failures;                               \
      std::printf("  FAILED line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                   \
      std::printf("\n");                          \
    }                                             \
  } while (0)

HWND g_wnd;
IDirect3D9* g_d3d;
IDirect3DDevice9* g_dev;
D3DPRESENT_PARAMETERS g_pp;
char g_last_log[512];
bool g_quiet = false;

void LogLine(const char* s) {
  std::snprintf(g_last_log, sizeof(g_last_log), "%s", s);
  if (!g_quiet) std::printf("    log: %s\n", s);
}

template <typename T>
void Drop(T*& p) {
  if (p) p->Release(), p = nullptr;
}

template <typename Fn>
Fn Slot(int i) {
  return reinterpret_cast<Fn>((*reinterpret_cast<void***>(g_dev))[i]);
}

// ---- the HDR add-on's behaviour: S is redirected to a floating point copy when it is bound or copied ----
IDirect3DSurface9* g_from[2] = {};
IDirect3DSurface9* g_to[2] = {};
bool g_fail_resolve = false;
bool g_fail_ms_bind = false;
IDirect3DSurface9* g_steal_ms = nullptr;  // bound instead of a multisampled target
IDirect3DSurface9* Redirect(IDirect3DSurface9* s) {
  for (int i = 0; i < 2; ++i)
    if (s && s == g_from[i]) return g_to[i];
  return s;
}

HRESULT STDMETHODCALLTYPE DevSetRT(IDirect3DDevice9* d, DWORD i, IDirect3DSurface9* s) {
  if ((g_fail_ms_bind || g_steal_ms) && s) {
    D3DSURFACE_DESC desc;
    s->GetDesc(&desc);
    if (desc.MultiSampleType) return g_steal_ms ? d->SetRenderTarget(i, g_steal_ms) : D3DERR_INVALIDCALL;
  }
  return d->SetRenderTarget(i, Redirect(s));
}
HRESULT STDMETHODCALLTYPE DevStretch(IDirect3DDevice9* d, IDirect3DSurface9* s, const RECT* sr, IDirect3DSurface9* t,
                                     const RECT* tr, D3DTEXTUREFILTERTYPE f) {
  if (g_fail_resolve) return D3DERR_INVALIDCALL;
  return d->StretchRect(Redirect(s), sr, Redirect(t), tr, f);
}
HRESULT STDMETHODCALLTYPE DevSetDS(IDirect3DDevice9* d, IDirect3DSurface9* s) { return d->SetDepthStencilSurface(s); }
long SetSampler(IDirect3DDevice9* d, unsigned long s, unsigned long t, unsigned long v) {
  return d->SetSamplerState(s, static_cast<D3DSAMPLERSTATETYPE>(t), v);
}

// ---- the "game" ----
struct Color {
  float r, g, b, a;
};
constexpr Color kRed{1, 0, 0, 1}, kGreen{0, 1, 0, 1}, kBlue{0, 0, 1, 1}, kWhite{1, 1, 1, 1};

uint16_t Half(float v) {
  if (v <= 0) return 0;
  int e;
  const float m = std::frexp(v, &e);  // m in [0.5, 1)
  return static_cast<uint16_t>(((e + 14) << 10) | static_cast<int>((m * 2 - 1) * 1024 + 0.5f));
}
float Unhalf(uint16_t h) {
  const int e = (h >> 10) & 31, m = h & 1023;
  const float v = e ? std::ldexp(1.f + static_cast<float>(m) / 1024.f, e - 15) : std::ldexp(static_cast<float>(m), -24);
  return h & 0x8000 ? -v : v;
}

struct Frame {  // read back
  UINT w = 0, h = 0;
  std::vector<Color> px;
  const Color& at(UINT x, UINT y) const { return px[y * w + x]; }
};
bool Near(const Color& a, const Color& b, float e = 0.004f) {
  return std::fabs(a.r - b.r) <= e && std::fabs(a.g - b.g) <= e && std::fabs(a.b - b.b) <= e;
}

struct Game {
  UINT w, h;
  D3DFORMAT fmt;
  IDirect3DTexture9* tex[3] = {};
  IDirect3DSurface9* rt[3] = {};  // 0 the scene, 1 the composite, 2 an off-screen pass
  IDirect3DSurface9* d = nullptr;
  IDirect3DSurface9* dx = nullptr;  // the off-screen pass's own depth
  IDirect3DVertexShader9* vs = nullptr;
  IDirect3DPixelShader9* ps = nullptr;
  IDirect3DVertexDeclaration9* decl = nullptr;
  Core* core = nullptr;  // null: the plain device

  bool Create(UINT width, UINT height, D3DFORMAT f) {
    w = width, h = height, fmt = f;
    for (int i = 0; i < 3; ++i) {
      if (FAILED(g_dev->CreateTexture(w, h, 1, D3DUSAGE_RENDERTARGET, fmt, D3DPOOL_DEFAULT, &tex[i], nullptr))) return false;
      tex[i]->GetSurfaceLevel(0, &rt[i]);
    }
    if (FAILED(g_dev->CreateDepthStencilSurface(w, h, D3DFMT_D24S8, D3DMULTISAMPLE_NONE, 0, FALSE, &d, nullptr))) return false;
    if (FAILED(g_dev->CreateDepthStencilSurface(w, h, D3DFMT_D24S8, D3DMULTISAMPLE_NONE, 0, FALSE, &dx, nullptr))) return false;
    g_dev->CreateVertexShader(reinterpret_cast<const DWORD*>(kSceneMsaaVS), &vs);
    g_dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kSceneMsaaPS), &ps);
    const D3DVERTEXELEMENT9 e[] = {{0, 0, D3DDECLTYPE_FLOAT4, 0, D3DDECLUSAGE_POSITION, 0},
                                   {0, 16, D3DDECLTYPE_FLOAT2, 0, D3DDECLUSAGE_TEXCOORD, 0},
                                   D3DDECL_END()};
    g_dev->CreateVertexDeclaration(e, &decl);
    return vs && ps && decl;
  }
  void Destroy() {
    g_dev->SetTexture(0, nullptr);
    IDirect3DSurface9* bb = nullptr;
    g_dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb);
    g_dev->SetRenderTarget(0, bb);
    g_dev->SetDepthStencilSurface(nullptr);
    Drop(bb);
    for (auto*& s : rt) Drop(s);
    for (auto*& t : tex) Drop(t);
    Drop(d), Drop(dx), Drop(vs), Drop(ps), Drop(decl);
  }

  HRESULT RT(DWORD i, IDirect3DSurface9* s) { return core ? core->OnSetRenderTarget(g_dev, i, s) : DevSetRT(g_dev, i, s); }
  HRESULT DS(IDirect3DSurface9* s) { return core ? core->OnSetDepthStencilSurface(g_dev, s) : DevSetDS(g_dev, s); }
  HRESULT Copy(IDirect3DSurface9* s, const RECT* sr, IDirect3DSurface9* t, const RECT* tr, D3DTEXTUREFILTERTYPE f) {
    return core ? core->OnStretchRect(g_dev, s, sr, t, tr, f) : DevStretch(g_dev, s, sr, t, tr, f);
  }

  void State(bool ztest) {
    g_dev->SetVertexDeclaration(decl);
    g_dev->SetVertexShader(vs);
    g_dev->SetPixelShader(ps);
    const float c[4] = {-1.f / static_cast<float>(w), 1.f / static_cast<float>(h), 0, 0};
    g_dev->SetVertexShaderConstantF(0, c, 1);
    g_dev->SetRenderState(D3DRS_ZENABLE, ztest);
    g_dev->SetRenderState(D3DRS_ZWRITEENABLE, ztest);
    g_dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    g_dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
    g_dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
    g_dev->SetRenderState(D3DRS_LIGHTING, FALSE);
  }
  // A triangle in clip space in one colour (a 1x1 floating point texture, so values above 1.0 work).
  void Tri(const float (&p)[6], float z, Color c, bool ztest = true) {
    IDirect3DTexture9* t = nullptr;
    g_dev->CreateTexture(1, 1, 1, 0, D3DFMT_A16B16G16R16F, D3DPOOL_MANAGED, &t, nullptr);
    D3DLOCKED_RECT lr;
    t->LockRect(0, &lr, nullptr, 0);
    const uint16_t v[4] = {Half(c.r), Half(c.g), Half(c.b), Half(c.a)};
    std::memcpy(lr.pBits, v, 8);
    t->UnlockRect(0);
    State(ztest);
    g_dev->SetTexture(0, t);
    const float vtx[3][6] = {{p[0], p[1], z, 1, 0, 0}, {p[2], p[3], z, 1, 0, 0}, {p[4], p[5], z, 1, 0, 0}};
    CHECK(SUCCEEDED(g_dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, 1, vtx, sizeof(vtx[0]))), "draw");
    t->Release();
  }

  // The engine's order when it applies a target: depth first, then colour.
  void Bind(IDirect3DSurface9* color, IDirect3DSurface9* depth, bool depth_first = true) {
    if (depth_first) DS(depth), RT(0, color);
    else RT(0, color), DS(depth);
  }
  void BeginFrame() {
    CHECK(SUCCEEDED(g_dev->BeginScene()), "BeginScene");
    Bind(rt[0], d);
    g_dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | D3DCLEAR_STENCIL, 0xFF323232, 1.f, 0);
  }

  Frame Read(IDirect3DSurface9* raw) {
    Frame f;
    D3DSURFACE_DESC desc;
    raw->GetDesc(&desc);
    f.w = desc.Width, f.h = desc.Height, f.px.resize(static_cast<size_t>(f.w) * f.h);
    IDirect3DSurface9* sys = nullptr;
    g_dev->CreateOffscreenPlainSurface(f.w, f.h, desc.Format, D3DPOOL_SYSTEMMEM, &sys, nullptr);
    const HRESULT hr = g_dev->GetRenderTargetData(raw, sys);
    CHECK(SUCCEEDED(hr), "GetRenderTargetData %08lX", hr);
    D3DLOCKED_RECT lr;
    if (SUCCEEDED(sys->LockRect(&lr, nullptr, D3DLOCK_READONLY))) {
      for (UINT y = 0; y < f.h; ++y) {
        const uint8_t* row = static_cast<const uint8_t*>(lr.pBits) + static_cast<size_t>(y) * lr.Pitch;
        for (UINT x = 0; x < f.w; ++x) {
          Color& c = f.px[static_cast<size_t>(y) * f.w + x];
          if (desc.Format == D3DFMT_A16B16G16R16F) {
            const auto* v = reinterpret_cast<const uint16_t*>(row) + x * 4;
            c = {Unhalf(v[0]), Unhalf(v[1]), Unhalf(v[2]), Unhalf(v[3])};
          } else {
            const uint8_t* v = row + x * 4;
            c = {v[2] / 255.f, v[1] / 255.f, v[0] / 255.f, v[3] / 255.f};
          }
        }
      }
      sys->UnlockRect();
    }
    sys->Release();
    return f;
  }
  IDirect3DSurface9* Real(int i) { return Redirect(rt[i]); }
};

void InitCore(Core* c) {
  c->api.SetRenderTarget = &DevSetRT;
  c->api.SetDepthStencilSurface = &DevSetDS;
  c->api.StretchRect = &DevStretch;
  c->api.SetSampler = &SetSampler;
  c->api.vs = reinterpret_cast<const DWORD*>(kSceneMsaaVS);
  c->api.ps = reinterpret_cast<const DWORD*>(kSceneMsaaPS);
  c->api.log = &LogLine;
  c->Attach(g_dev);
}

// Shapes, in clip space: a slanted big triangle, and one behind it that sticks out on the right.
constexpr float kFront[6] = {-0.8f, -0.7f, -0.1f, 0.83f, 0.35f, -0.55f};
constexpr float kBehind[6] = {-0.3f, -0.61f, 0.9f, 0.37f, 0.8f, -0.8f};
constexpr float kIconHidden[6] = {-0.2f, 0.1f, 0.0f, 0.1f, -0.1f, -0.2f};  // inside kFront
constexpr float kIconSeen[6] = {-0.95f, 0.95f, -0.6f, 0.95f, -0.8f, 0.5f};

const Color kBg{50 / 255.f, 50 / 255.f, 50 / 255.f, 1};

UINT Mixed(const Frame& f, Color a, Color b, Color c) {
  UINT n = 0;
  for (const Color& p : f.px)
    if (!Near(p, a) && !Near(p, b) && !Near(p, c)) ++n;
  return n;
}
Color AtClip(const Frame& f, float x, float y) {
  return f.at(static_cast<UINT>((x * .5f + .5f) * f.w), static_cast<UINT>((.5f - y * .5f) * f.h));
}

// One frame as the game draws it. Returns what the screen would show (the composite target).
Frame DrawFrame(Game& g, uint32_t samples, Color front, bool depth_first, bool detour, Frame* scene) {
  D3DVIEWPORT9 vp0, vp1;
  g.BeginFrame();
  g_dev->GetViewport(&vp0);
  const bool on = g.core && g.core->BeginScene(g_dev, samples, g.w, g.h);
  g_dev->GetViewport(&vp1);
  CHECK(std::memcmp(&vp0, &vp1, sizeof(vp0)) == 0, "viewport changed by BeginScene");
  g.Tri(kFront, 0.4f, front);
  if (detour) {  // an off-screen pass with its own depth in the middle of the scene
    g.Bind(g.rt[2], g.dx, depth_first);
    g_dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | D3DCLEAR_STENCIL, 0xFF000000, 1.f, 0);
    g.Tri(kFront, 0.4f, kBlue);
    g.Bind(g.rt[0], g.d, depth_first);
  }
  g.Tri(kBehind, 0.7f, kGreen);  // hidden where kFront is
  if (on) g.core->End(g_dev);
  IDirect3DSurface9* s = nullptr;
  g_dev->GetRenderTarget(0, &s);
  CHECK(s == g.Real(0), "after the scene the game's target is not bound");
  Drop(s);
  g_dev->GetDepthStencilSurface(&s);
  CHECK(s == g.d, "after the scene the game's depth surface is not bound");
  Drop(s);
  if (scene) *scene = g.Read(g.Real(0));
  // "Composite": the scene copied to the second target, which then gets the icons.
  CHECK(SUCCEEDED(g.Copy(g.rt[0], nullptr, g.rt[1], nullptr, D3DTEXF_NONE)), "copy of the scene");
  g.Bind(g.rt[1], g.d, depth_first);
  const bool icons = on && g.core->BeginIcons(g_dev);
  CHECK(icons == on, "the icon pass did not start");
  g.Tri(kIconHidden, 0.6f, kWhite);  // behind kFront
  g.Tri(kIconSeen, 0.6f, kWhite);
  if (icons) g.core->End(g_dev);
  g_dev->EndScene();
  return g.Read(g.Real(1));
}

void TestFrame(D3DFORMAT fmt, const char* name, uint32_t samples, bool depth_first, bool redirect) {
  std::printf("%s, %ux, %s first%s\n", name, samples, depth_first ? "depth" : "colour",
              redirect ? ", target redirected to a floating point copy" : "");
  Game g;
  CHECK(g.Create(1280, 720, fmt), "targets");
  Core core;
  InitCore(&core);
  g.core = &core;
  for (int i = 0; redirect && i < 2; ++i) {
    IDirect3DTexture9* copy = nullptr;
    g_dev->CreateTexture(g.w, g.h, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A16B16G16R16F, D3DPOOL_DEFAULT, &copy, nullptr);
    copy->GetSurfaceLevel(0, &g_to[i]);
    copy->Release();
    g_from[i] = g.rt[i];
  }
  const bool hdr = fmt == D3DFMT_A16B16G16R16F || redirect;
  const Color front = hdr ? Color{4, 0.25f, 0, 1} : kRed;
  Frame scene, plain_scene;
  g.core = nullptr;
  const Frame plain = DrawFrame(g, 0, front, depth_first, true, &plain_scene);
  g.core = &core;
  const Frame out = DrawFrame(g, samples, front, depth_first, true, &scene);
  CHECK(!core.failed(), "switched off: %s", core.fail_reason());
  CHECK(core.samples() == samples, "%u samples", core.samples());
  CHECK(core.stats.resolves == 3, "%u resolves (probe, scene, icons)", core.stats.resolves);
  CHECK(core.stats.skipped == 0, "skipped %u", core.stats.skipped);
  if (depth_first)  // the counters assume the engine's order; the other one passes through both states
    CHECK(core.stats.foreign_depth == 0 && core.stats.borrowed_depth == 0, "foreign depth %u, borrowed %u",
          core.stats.foreign_depth, core.stats.borrowed_depth);

  const UINT mixed0 = Mixed(plain_scene, kBg, front, kGreen), mixed = Mixed(scene, kBg, front, kGreen);
  std::printf("    edge pixels with a mixed colour: %u without, %u with\n", mixed0, mixed);
  CHECK(mixed0 == 0 && mixed > 500, "edges");
  CHECK(Near(AtClip(scene, -0.1f, 0.0f), front), "inside the front triangle");
  CHECK(Near(AtClip(scene, 0.0f, -0.3f), front), "the hidden triangle shows (depth lost over the off-screen pass)");
  CHECK(Near(AtClip(scene, 0.7f, 0.0f), kGreen), "the second triangle");
  CHECK(Near(AtClip(scene, -0.9f, 0.0f), kBg), "background");
  CHECK(Near(AtClip(g.Read(g.rt[2]), -0.1f, 0.0f), kBlue), "the off-screen pass");
  // Icons: drawn in the open, hidden behind the scene, and nothing else changed.
  CHECK(Near(AtClip(out, -0.8f, 0.85f), kWhite), "icon in the open");
  CHECK(Near(AtClip(out, -0.1f, -0.05f), front), "icon behind the scene shows through");
  CHECK(Near(AtClip(plain, -0.1f, -0.05f), front), "(plain) icon behind the scene");
  UINT differ = 0;
  for (UINT y = out.h / 3; y < out.h; ++y)  // below the visible icon
    for (UINT x = 0; x < out.w; ++x)
      if (!Near(out.at(x, y), scene.at(x, y), 0.f)) ++differ;
  CHECK(differ == 0, "%u pixels of the frame changed by the icon pass", differ);

  // Away from edges both frames are the same; that is all but a few pixels.
  UINT off = 0;
  for (size_t i = 0; i < out.px.size(); ++i) off += !Near(out.px[i], plain.px[i]);
  CHECK(off < out.px.size() / 100, "%u pixels differ from the plain frame", off);

  g.Destroy();
  core.Destroy();
  for (int i = 0; i < 2; ++i) Drop(g_to[i]), g_from[i] = nullptr;
}

// Copies from and to the scene target, a second target, and passes that borrow the scene depth.
void TestConsumers() {
  std::printf("reads and writes of the scene target during the scene\n");
  Game g;
  g.Create(1280, 720, D3DFMT_A8R8G8B8);
  Core core;
  InitCore(&core);
  g.core = &core;

  g.BeginFrame();
  CHECK(core.BeginScene(g_dev, 4, g.w, g.h), "begin");
  g.Tri(kFront, 0.4f, kRed);
  const RECT r = {400, 200, 700, 400};
  CHECK(SUCCEEDED(g.Copy(g.rt[0], &r, g.rt[1], &r, D3DTEXF_POINT)), "copy of a part, point filter");
  CHECK(core.stats.mid_resolves == 1, "mid resolves %u", core.stats.mid_resolves);
  CHECK(Near(AtClip(g.Read(g.rt[1]), -0.1f, 0.0f), kRed), "the copy has the scene so far");
  core.OnSetTexture(g_dev, g.tex[0]);
  CHECK(core.stats.mid_resolves == 2, "texture read");
  // Another target with the scene's depth: the game's own (empty) depth surface, a valid combination.
  g.Bind(g.rt[2], g.d);
  g_dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0xFF000000, 1.f, 0);
  g.Tri(kBehind, 0.9f, kBlue);
  g.Bind(g.rt[0], g.d);
  CHECK(core.stats.borrowed_depth == 1, "borrowed depth %u", core.stats.borrowed_depth);
  g.Tri(kBehind, 0.7f, kGreen);
  core.End(g_dev);
  g_dev->EndScene();
  CHECK(Near(AtClip(g.Read(g.rt[2]), 0.7f, 0.0f), kBlue), "the pass with the borrowed depth drew");
  CHECK(Near(AtClip(g.Read(g.rt[0]), 0.0f, -0.3f), kRed), "scene depth kept");
  CHECK(!core.failed(), "failed: %s", core.fail_reason());

  std::printf("  written during the scene: off, frame kept\n");
  g.BeginFrame();
  CHECK(core.BeginScene(g_dev, 4, g.w, g.h), "begin");
  g.Tri(kFront, 0.4f, kRed);
  const RECT corner = {0, 0, 100, 100};
  CHECK(SUCCEEDED(g.Copy(g.rt[2], &corner, g.rt[0], &corner, D3DTEXF_NONE)), "copy into the scene");
  CHECK(core.failed() && !core.in_pass(), "should be off");
  g.Tri(kIconSeen, 0.1f, kWhite);  // the rest of the frame goes to the game's target
  core.End(g_dev);                 // must do nothing now
  g_dev->EndScene();
  const Frame f = g.Read(g.rt[0]);
  CHECK(Near(AtClip(f, -0.1f, 0.0f), kRed) && Near(AtClip(f, -0.8f, 0.85f), kWhite), "frame lost");
  g.BeginFrame();
  CHECK(!core.BeginScene(g_dev, 4, g.w, g.h), "stays off");
  g_dev->EndScene();

  std::printf("  second render target: off, frame kept\n");
  core.ClearFailure();
  g.BeginFrame();
  CHECK(core.BeginScene(g_dev, 4, g.w, g.h), "begin again");
  g.Tri(kFront, 0.4f, kRed);
  CHECK(SUCCEEDED(g.RT(1, g.rt[2])), "second target");
  CHECK(core.failed(), "should be off");
  g.RT(1, nullptr);
  g_dev->EndScene();
  CHECK(Near(AtClip(g.Read(g.rt[0]), -0.1f, 0.0f), kRed), "frame lost");
  g.Destroy();
  core.Destroy();
}

void TestFailures() {
  std::printf("failures: the game's own frame, then off\n");
  Game g;
  g.Create(1280, 720, D3DFMT_A8R8G8B8);
  for (int k = 0; k < 3; ++k) {
    Core core;
    InitCore(&core);
    g.core = &core;
    g.BeginFrame();
    g_fail_resolve = k == 0;
    g_fail_ms_bind = k == 1;
    g_steal_ms = k == 2 ? g.rt[2] : nullptr;
    CHECK(!core.BeginScene(g_dev, 4, g.w, g.h) && core.failed(), "failure %d not noticed", k);
    g_fail_ms_bind = g_fail_resolve = false;
    g_steal_ms = nullptr;
    g.Tri(kFront, 0.4f, kRed);
    g.Tri(kBehind, 0.7f, kGreen);
    g_dev->EndScene();
    const Frame f = g.Read(g.rt[0]);
    CHECK(Near(AtClip(f, 0.0f, -0.3f), kRed) && Near(AtClip(f, 0.7f, 0.0f), kGreen), "failure %d: frame wrong", k);
    core.Destroy();
  }
  // Not the scene: a square target, a small one, a different depth size.
  Core core;
  InitCore(&core);
  g.core = &core;
  g.BeginFrame();
  CHECK(!core.BeginScene(g_dev, 4, 3840, 2160) && !core.failed() && core.stats.skipped == 1, "small target");
  CHECK(core.BeginScene(g_dev, 4, 1280, 1440), "half of a split screen");
  core.End(g_dev);
  g_quiet = true;
  for (int i = 0; i < 120; ++i) core.BeginScene(g_dev, 4, 3840, 2160);
  g_quiet = false;
  CHECK(core.failed(), "never matching should switch off");
  g_dev->EndScene();
  g.Destroy();
  core.Destroy();
}

void TestReset() {
  std::printf("device Reset and a change of size and level\n");
  Core core;
  InitCore(&core);
  for (int round = 0; round < 3; ++round) {
    Game g;
    const UINT w = round == 1 ? 1920 : 1280, h = round == 1 ? 1080 : 720;
    CHECK(g.Create(w, h, D3DFMT_A8R8G8B8), "targets round %d", round);
    g.core = &core;
    const uint32_t n = round == 2 ? 2 : 4;
    Frame scene;
    DrawFrame(g, n, kRed, true, false, &scene);
    CHECK(core.samples() == n && core.width() == w && !core.failed(), "round %d: %ux at %u (%s)", round, core.samples(),
          core.width(), core.fail_reason());
    CHECK(Mixed(scene, kBg, kRed, kGreen) > 300, "round %d: edges", round);
    g.Destroy();
    if (round == 0) {
      const HRESULT hr = g_dev->Reset(&g_pp);
      CHECK(FAILED(hr), "Reset with the surfaces alive should fail (else this test shows nothing)");
    }
    core.Release();
    const HRESULT hr = g_dev->Reset(&g_pp);
    CHECK(SUCCEEDED(hr), "Reset %08lX", hr);
    core.Attach(g_dev);
  }
  core.Destroy();
}

double FreeVa() {
  MEMORYSTATUSEX m = {sizeof(m)};
  GlobalMemoryStatusEx(&m);
  return static_cast<double>(m.ullAvailVirtual) / 1048576.0;
}

// Video memory this process uses, from DXGI (covers Direct3D 9 too; its own counter ignores samples).
double UsedVram() {
  static IDXGIAdapter3* adapter = [] {
    IDXGIFactory1* f = nullptr;
    IDXGIAdapter1* a = nullptr;
    IDXGIAdapter3* a3 = nullptr;
    if (SUCCEEDED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&f))) &&
        SUCCEEDED(f->EnumAdapters1(0, &a)))
      a->QueryInterface(__uuidof(IDXGIAdapter3), reinterpret_cast<void**>(&a3));
    Drop(a), Drop(f);
    return a3;
  }();
  DXGI_QUERY_VIDEO_MEMORY_INFO i = {};
  if (adapter) adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &i);
  return static_cast<double>(i.CurrentUsage) / 1048576.0;
}

struct GpuTimer {
  IDirect3DQuery9 *a = nullptr, *b = nullptr, *f = nullptr;
  GpuTimer() {
    g_dev->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &a);
    g_dev->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &b);
    g_dev->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &f);
  }
  ~GpuTimer() { Drop(a), Drop(b), Drop(f); }
  static UINT64 Get(IDirect3DQuery9* q) {
    UINT64 v = 0;
    while (q->GetData(&v, sizeof(v), D3DGETDATA_FLUSH) == S_FALSE) Sleep(0);
    return v;
  }
  double Ms() {
    f->Issue(D3DISSUE_END);
    const UINT64 hz = Get(f), t0 = Get(a), t1 = Get(b);
    return hz ? 1000.0 * static_cast<double>(t1 - t0) / static_cast<double>(hz) : 0;
  }
};

// One level of one format per process gives a clean memory figure: the driver frees a level's surfaces
// only some time after their release.
void Bench(int level, bool fp16) {
  std::printf("\n3840x2160: format, level, video memory used, address space used, GPU ms (64 full-screen layers), resolve ms, "
              "icon pass ms\n");
  g_quiet = true;
  for (D3DFORMAT fmt : {D3DFMT_A8R8G8B8, D3DFMT_A16B16G16R16F}) {
    Game g;
    if (!g.Create(3840, 2160, fmt)) {
      std::printf("  cannot create the targets\n");
      return;
    }
    for (uint32_t n : {0u, 2u, 4u, 8u}) {
      Core core;
      InitCore(&core);
      g.core = &core;
      if (level >= 0 && (static_cast<uint32_t>(level) != n || fp16 != (fmt == D3DFMT_A16B16G16R16F))) continue;
      const double mem0 = UsedVram();
      const double va0 = FreeVa();
      GpuTimer scene, resolve, icons;
      double ts = 0, tr = 0, ti = 0;
      constexpr int kRounds = 20;
      for (int i = 0; i < kRounds; ++i) {
        g.BeginFrame();
        const bool on = n && core.BeginScene(g_dev, n, g.w, g.h);
        const float full[6] = {-1, 3, -1, -1, 3, -1};
        scene.a->Issue(D3DISSUE_END);
        for (int k = 0; k < 64; ++k) g.Tri(full, 0.9f - 0.01f * static_cast<float>(k), kGreen);
        scene.b->Issue(D3DISSUE_END);
        resolve.a->Issue(D3DISSUE_END);
        if (on) core.End(g_dev);
        resolve.b->Issue(D3DISSUE_END);
        icons.a->Issue(D3DISSUE_END);
        if (on && core.BeginIcons(g_dev)) core.End(g_dev);
        icons.b->Issue(D3DISSUE_END);
        g_dev->EndScene();
        const double a = scene.Ms(), b = resolve.Ms(), c = icons.Ms();
        if (i >= 4) ts += a, tr += b, ti += c;
      }
      std::printf("  %-7s %ux  %5.0f MB  %6.1f MB  %6.2f  %5.3f  %5.3f%s\n", fmt == D3DFMT_A8R8G8B8 ? "RGBA8" : "RGBA16F",
                  core.samples(), UsedVram() - mem0,
                  va0 - FreeVa(), ts / (kRounds - 4), tr / (kRounds - 4), ti / (kRounds - 4),
                  core.failed() ? core.fail_reason() : "");
      core.Destroy();
    }
    g.Destroy();
  }
  g_quiet = false;
}

}  // namespace

int main(int argc, char** argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  g_wnd = CreateWindowA("STATIC", "scene_msaa_test", WS_POPUP, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
  g_d3d = Direct3DCreate9(D3D_SDK_VERSION);
  g_pp.Windowed = TRUE;
  g_pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
  g_pp.BackBufferFormat = D3DFMT_X8R8G8B8;
  g_pp.BackBufferWidth = g_pp.BackBufferHeight = 64;
  g_pp.hDeviceWindow = g_wnd;
  g_pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
  // As the game: hardware vertex processing, multithreaded.
  if (!g_d3d || FAILED(g_d3d->CreateDevice(0, D3DDEVTYPE_HAL, g_wnd, D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_MULTITHREADED,
                                           &g_pp, &g_dev))) {
    std::printf("no Direct3D 9 device\n");
    return 2;
  }
  D3DADAPTER_IDENTIFIER9 id;
  g_d3d->GetAdapterIdentifier(0, 0, &id);
  std::printf("%s\n", id.Description);
  for (D3DFORMAT f : {D3DFMT_A8R8G8B8, D3DFMT_A16B16G16R16F})
    std::printf("  format %d with D24S8: highest level %ux\n", static_cast<int>(f), Core::Supported(g_dev, f, D3DFMT_D24S8, 8));
  CHECK(Core::Supported(g_dev, D3DFMT_A8R8G8B8, D3DFMT_D24S8, 4) == 4, "want is a ceiling");

  for (uint32_t n : {2u, 4u, 8u}) {
    TestFrame(D3DFMT_A8R8G8B8, "8 bit", n, true, false);
    TestFrame(D3DFMT_A16B16G16R16F, "FP16", n, true, false);
  }
  TestFrame(D3DFMT_A8R8G8B8, "8 bit", 4, false, false);
  TestFrame(D3DFMT_A8R8G8B8, "8 bit", 4, true, true);
  TestConsumers();
  TestFailures();
  TestReset();
  if (argc > 1 && std::strcmp(argv[1], "bench") == 0)
    Bench(argc > 2 ? std::atoi(argv[2]) : -1, argc > 3);

  std::printf("%d checks, %d failed\n", g_checks, g_failures);
  g_dev->Release();
  g_d3d->Release();
  return g_failures != 0;
}
