// Host test of gfx/post_aa.cpp together with the scene MSAA core (gfx/scene_msaa_core.h) on a real Direct3D 9
// device, without the game: how the passes find the game's composite shaders over several battles, and that the icons
// and life bars over units' heads survive (docs/re/antialiasing.md 7.8). Needs a Direct3D 9 graphics card.
//
// Every battle the game creates its shaders anew and frees them at the end, so a later shader can get the address of
// an old composite shader. The frames here are shaped like the game's: scene, composite, icons with a depth test.
#include <windows.h>
#include <d3d9.h>

#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "gfx/post_aa.cpp"
#include "gfx/scene_msaa.h"
#include "gfx/scene_msaa_core.h"
#include "scene_msaa_ps.h"
#include "scene_msaa_vs.h"

namespace {
int g_checks = 0, g_failures = 0;
DW6OV_Settings g_settings = {};
#define CHECK(cond, ...)                           \
  do {                                             \
    ++g_checks;                                    \
    if (!(cond)) {                                 \
      ++g_failures;                                \
      std::printf("  FAILED line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                    \
      std::printf("\n");                           \
    }                                              \
  } while (0)
}  // namespace

// ---- what the DLL's other files provide ----
namespace dw6::log {
void Write(const char* fmt, ...) {
  va_list args;
  va_start(args, fmt);
  std::printf("    log: ");
  std::vprintf(fmt, args);
  std::printf("\n");
  va_end(args);
}
}  // namespace dw6::log
namespace dw6::config {
DW6OV_Settings& Get() { return g_settings; }
}  // namespace dw6::config
namespace dw6::pacing {
int64_t Now() { return 0; }
bool Enter() { return false; }
void Leave(Cost, int64_t, bool) {}
bool Nested() { return false; }
void OnDraw(uint32_t) {}
}  // namespace dw6::pacing
namespace dw6::hooks {
bool DetourVtable(void* object, int index, void* detour, void** original, const char*) {
  void** slot = *reinterpret_cast<void***>(object) + index;
  DWORD old;
  if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old)) return false;
  *original = *slot;
  *slot = detour;
  VirtualProtect(slot, sizeof(void*), old, &old);
  return true;
}
}  // namespace dw6::hooks
namespace dw6::gfx {
long SetSamplerStateDirect(IDirect3DDevice9* d, unsigned long s, unsigned long t, unsigned long v) {
  return d->SetSamplerState(s, static_cast<D3DSAMPLERSTATETYPE>(t), v);
}
namespace scene_msaa {
bool g_active = false;
}
namespace aura_glow {
int g_player = -1;
void RepeatDraw(IDirect3DDevice9*, D3DPRIMITIVETYPE, INT, UINT, UINT, UINT, UINT) {}
}
}  // namespace dw6::gfx

namespace {
using dw6::gfx::scene_msaa::g_active;
namespace aa = dw6::gfx::post_aa;

constexpr UINT kW = 1280, kH = 720;
IDirect3DDevice9* g_dev;
dw6::gfx::msaa::Core g_core;

// ---- the device hooks of gfx/scene_msaa.cpp ----
HRESULT STDMETHODCALLTYPE SetRT(IDirect3DDevice9* d, DWORD i, IDirect3DSurface9* s) {
  return g_core.OnSetRenderTarget(d, i, s);
}
HRESULT STDMETHODCALLTYPE SetDS(IDirect3DDevice9* d, IDirect3DSurface9* s) {
  return g_core.OnSetDepthStencilSurface(d, s);
}
HRESULT STDMETHODCALLTYPE Stretch(IDirect3DDevice9* d, IDirect3DSurface9* s, const RECT* sr, IDirect3DSurface9* t,
                                  const RECT* tr, D3DTEXTUREFILTERTYPE f) {
  return g_core.OnStretchRect(d, s, sr, t, tr, f);
}
void CoreLog(const char* line) { std::printf("    log: scene_msaa: %s\n", line); }

template <typename T>
void Drop(T*& p) {
  if (p) p->Release(), p = nullptr;
}

// ---- the game's shaders ----
// One of our own shaders with a comment in front, whose four bytes are chosen so that the CRC32 is `want`: that is how
// post_aa.cpp recognises a composite shader.
std::vector<DWORD> WithCrc(uint32_t want) {
  uint32_t table[256];
  for (uint32_t i = 0; i < 256; ++i) {
    uint32_t c = i;
    for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
    table[i] = c;
  }
  const auto* code = reinterpret_cast<const DWORD*>(kSceneMsaaPS);
  std::vector<DWORD> v = {code[0], 0x0001FFFE, 0};  // version, comment of one DWORD, its content
  const size_t size = aa::ShaderSize(code) / 4;
  v.insert(v.end(), code + 1, code + size);
  const auto back = [&](uint32_t c, uint8_t byte) {  // the CRC state before `byte`
    for (uint32_t i = 0; i < 256; ++i)
      if ((table[i] >> 24) == (c >> 24)) return ((c ^ table[i]) << 8) | (i ^ byte);
    return 0u;
  };
  const auto* bytes = reinterpret_cast<const uint8_t*>(v.data());
  uint32_t end = want ^ 0xFFFFFFFFu;
  for (size_t i = v.size() * 4; i-- > 12;) end = back(end, bytes[i]);
  for (int i = 0; i < 4; ++i) end = back(end, 0);
  uint32_t start = 0xFFFFFFFFu;
  for (size_t i = 0; i < 8; ++i) start = table[(start ^ bytes[i]) & 0xFF] ^ (start >> 8);
  v[2] = start ^ end;
  return v;
}

struct Battle {
  IDirect3DPixelShader9* composite[4] = {};
  void Load() {
    for (int i = 0; i < 4; ++i) {
      const auto code = WithCrc(aa::kCompositeHashes[i]);
      g_dev->CreatePixelShader(code.data(), &composite[i]);
    }
  }
  void Unload() {
    g_dev->SetPixelShader(nullptr);
    for (auto*& s : composite) Drop(s);
  }
};

// ---- the frame ----
struct Game {
  IDirect3DTexture9* tex[2] = {};
  IDirect3DSurface9* rt[2] = {};  // the scene, the composite
  IDirect3DSurface9* d = nullptr;
  IDirect3DVertexShader9* vs = nullptr;
  IDirect3DPixelShader9* ps = nullptr;
  IDirect3DVertexDeclaration9* decl = nullptr;
  IDirect3DSurface9* back = nullptr;

  void Create() {
    for (int i = 0; i < 2; ++i) {
      g_dev->CreateTexture(kW, kH, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &tex[i], nullptr);
      tex[i]->GetSurfaceLevel(0, &rt[i]);
    }
    g_dev->CreateDepthStencilSurface(kW, kH, D3DFMT_D24S8, D3DMULTISAMPLE_NONE, 0, FALSE, &d, nullptr);
    g_dev->CreateVertexShader(reinterpret_cast<const DWORD*>(kSceneMsaaVS), &vs);
    g_dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kSceneMsaaPS), &ps);
    const D3DVERTEXELEMENT9 e[] = {{0, 0, D3DDECLTYPE_FLOAT4, 0, D3DDECLUSAGE_POSITION, 0},
                                   {0, 16, D3DDECLTYPE_FLOAT2, 0, D3DDECLUSAGE_TEXCOORD, 0},
                                   D3DDECL_END()};
    g_dev->CreateVertexDeclaration(e, &decl);
    g_dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back);
  }
  void Quad(IDirect3DPixelShader9* with, IDirect3DTexture9* t, float x0, float y0, float x1, float y1, float z,
            bool ztest) {
    g_dev->SetVertexDeclaration(decl);
    g_dev->SetVertexShader(vs);
    g_dev->SetPixelShader(with);
    const float c[4] = {-1.f / kW, 1.f / kH, 0, 0};
    g_dev->SetVertexShaderConstantF(0, c, 1);
    g_dev->SetRenderState(D3DRS_ZENABLE, ztest);
    g_dev->SetRenderState(D3DRS_ZWRITEENABLE, ztest);
    g_dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    g_dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
    g_dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
    g_dev->SetTexture(0, t);
    const float v[4][6] = {{x0, y1, z, 1, 0, 0}, {x1, y1, z, 1, 1, 0}, {x0, y0, z, 1, 0, 1}, {x1, y0, z, 1, 1, 1}};
    g_dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, v, sizeof(v[0]));
  }
  void Fill(IDirect3DPixelShader9* with, DWORD colour, float x0, float y0, float x1, float y1, float z) {
    IDirect3DTexture9* t = nullptr;
    g_dev->CreateTexture(1, 1, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &t, nullptr);
    D3DLOCKED_RECT lr;
    t->LockRect(0, &lr, nullptr, 0);
    *static_cast<DWORD*>(lr.pBits) = colour;
    t->UnlockRect(0);
    Quad(with, t, x0, y0, x1, y1, z, true);
    g_dev->SetTexture(0, nullptr);
    t->Release();
  }
  DWORD Pixel(int target, float x, float y) {
    IDirect3DSurface9* sys = nullptr;
    g_dev->CreateOffscreenPlainSurface(kW, kH, D3DFMT_A8R8G8B8, D3DPOOL_SYSTEMMEM, &sys, nullptr);
    g_dev->GetRenderTargetData(rt[target], sys);
    D3DLOCKED_RECT lr;
    sys->LockRect(&lr, nullptr, D3DLOCK_READONLY);
    const auto px = static_cast<UINT>((x * .5f + .5f) * kW), py = static_cast<UINT>((.5f - y * .5f) * kH);
    const DWORD c = *reinterpret_cast<const DWORD*>(static_cast<const uint8_t*>(lr.pBits) + py * lr.Pitch + px * 4);
    sys->UnlockRect();
    sys->Release();
    return c & 0xFFFFFF;
  }
};
Game g;

struct Result {
  bool icon_pass;          // the icons got the scene's depth
  bool bar;                // the life bar in front of everything is on the screen
  bool hidden_bar;         // the bar behind a wall is not
  bool effect;             // the swing's effect is on the screen
  bool filtered;           // the composite was anti-aliased
  uint32_t draw_errors;
};

// One frame. `effect_ps` draws something in the middle of the scene; `during` runs there as well.
Result Frame(const Battle& b, IDirect3DPixelShader9* effect_ps, uint32_t samples, void (*during)() = nullptr) {
  Result r = {};
  g_dev->BeginScene();
  // The engine binds a surface only when its own record of what is bound differs. D is bound here for the whole frame.
  g_dev->SetDepthStencilSurface(g.d);
  g_dev->SetRenderTarget(0, g.rt[0]);
  g_dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | D3DCLEAR_STENCIL, 0xFF323232, 1.f, 0);
  g_active = samples && g_core.BeginScene(g_dev, samples, kW, kH);
  g.Fill(g.ps, 0xFFFF0000, -0.5f, -0.5f, 0.5f, 0.5f, 0.4f);  // a wall
  g.Fill(effect_ps, 0xFF0000FF, -0.9f, -0.9f, -0.7f, -0.7f, 0.3f);
  if (during) during();
  g.Fill(g.ps, 0xFF00FF00, 0.4f, -0.5f, 0.9f, 0.5f, 0.6f);  // partly behind the wall
  if (g_active) g_core.End(g_dev);
  g_active = false;
  // The composite.
  g_dev->SetRenderTarget(0, g.rt[1]);
  const bool done_before = aa::g_done_this_frame;
  g.Quad(b.composite[0], g.tex[0], -1, -1, 1, 1, 0, false);
  r.filtered = !done_before && aa::g_done_this_frame;
  g_dev->SetTexture(0, nullptr);
  // The names and life bars.
  g_active = r.icon_pass = samples && g_core.BeginIcons(g_dev);
  g.Fill(g.ps, 0xFFFFFFFF, -0.9f, 0.7f, -0.6f, 0.8f, 0.5f);
  g.Fill(g.ps, 0xFFFFFFFF, -0.2f, 0.0f, 0.2f, 0.1f, 0.5f);
  if (g_active) g_core.End(g_dev);
  g_active = false;
  // The interface on the back buffer.
  g_dev->SetRenderTarget(0, g.back);
  g_dev->EndScene();
  g_core.OnFrame();
  aa::OnPresent();
  r.bar = g.Pixel(1, -0.75f, 0.75f) == 0xFFFFFF;
  r.hidden_bar = g.Pixel(1, 0.f, 0.05f) == 0xFF0000;
  r.effect = g.Pixel(1, -0.8f, -0.8f) == 0x0000FF;
  std::printf("    icon pass %d, bar %d, wall hides bar %d, effect %d, composite filtered %d\n", r.icon_pass, r.bar,
              r.hidden_bar, r.effect, r.filtered);
  return r;
}

void CheckGood(const Result& r, bool msaa, const char* what) {
  CHECK(r.icon_pass == msaa, "%s: the icons did not get the scene's depth", what);
  CHECK(r.bar, "%s: the life bar is missing", what);
  CHECK(!msaa || r.hidden_bar, "%s: a bar shows through the wall", what);
  CHECK(r.effect, "%s: the effect is missing", what);
  CHECK(r.filtered, "%s: the composite was not anti-aliased", what);
}

// A shader at an address where one of `old` was; null if Direct3D does not give one out again.
IDirect3DPixelShader9* Reuse(IDirect3DPixelShader9* const (&old)[4], std::vector<IDirect3DPixelShader9*>* others) {
  for (int i = 0; i < 400; ++i) {
    IDirect3DPixelShader9* s = nullptr;
    g_dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kSceneMsaaPS), &s);
    for (auto* o : old)
      if (s == o) {
        std::printf("  shader %d created after the battle has the address of a freed composite shader\n", i + 1);
        return s;
      }
    others->push_back(s);
  }
  return nullptr;
}

// What an add-on or an overlay does: note what is bound, draw elsewhere, put it back.
void SaveAndRestore() {
  IDirect3DSurface9 *rt = nullptr, *ds = nullptr;
  g_dev->GetRenderTarget(0, &rt);
  g_dev->GetDepthStencilSurface(&ds);
  g_dev->SetDepthStencilSurface(nullptr);
  g_dev->SetRenderTarget(0, g.back);
  g_dev->SetRenderTarget(0, rt);
  g_dev->SetDepthStencilSurface(ds);
  D3DVIEWPORT9 vp = {0, 0, kW, kH, 0.f, 1.f};
  g_dev->SetViewport(&vp);
  rt->Release();
  ds->Release();
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  HWND wnd = CreateWindowA("STATIC", "post_aa_test", WS_POPUP, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
  IDirect3D9* d3d = Direct3DCreate9(D3D_SDK_VERSION);
  D3DPRESENT_PARAMETERS pp = {};
  pp.Windowed = TRUE;
  pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
  pp.BackBufferFormat = D3DFMT_X8R8G8B8;
  pp.BackBufferWidth = kW, pp.BackBufferHeight = kH;
  pp.hDeviceWindow = wnd;
  if (!d3d || FAILED(d3d->CreateDevice(0, D3DDEVTYPE_HAL, wnd, D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_MULTITHREADED,
                                       &pp, &g_dev))) {
    std::printf("no Direct3D 9 device\n");
    return 2;
  }
  g_settings.post_aa = 2;
  aa::HookDevice(g_dev);
  auto& api = g_core.api;
  dw6::hooks::DetourVtable(g_dev, 37, &SetRT, reinterpret_cast<void**>(&api.SetRenderTarget), "");
  dw6::hooks::DetourVtable(g_dev, 39, &SetDS, reinterpret_cast<void**>(&api.SetDepthStencilSurface), "");
  dw6::hooks::DetourVtable(g_dev, 34, &Stretch, reinterpret_cast<void**>(&api.StretchRect), "");
  api.SetSampler = &dw6::gfx::SetSamplerStateDirect;
  api.vs = reinterpret_cast<const DWORD*>(kSceneMsaaVS);
  api.ps = reinterpret_cast<const DWORD*>(kSceneMsaaPS);
  api.log = &CoreLog;
  g_core.Attach(g_dev);
  g.Create();

  std::printf("first battle\n");
  Battle b;
  b.Load();
  for (auto* s : b.composite) CHECK(s, "the made-up composite shader does not load");
  CheckGood(Frame(b, g.ps, 8), true, "first battle, MSAA");
  CheckGood(Frame(b, g.ps, 0), false, "first battle, no MSAA");

  std::printf("something saves and restores the targets during the scene\n");
  CheckGood(Frame(b, g.ps, 8, &SaveAndRestore), true, "save and restore");

  std::printf("second battle: an effect's shader where a composite shader was\n");
  IDirect3DPixelShader9* old[4];
  std::memcpy(old, b.composite, sizeof(old));
  b.Unload();
  std::vector<IDirect3DPixelShader9*> others;
  IDirect3DPixelShader9* effect = Reuse(old, &others);
  CHECK(effect, "Direct3D gave no address out again: the case is not tested");
  b.Load();
  if (effect) {
    CheckGood(Frame(b, g.ps, 8), true, "second battle, effect not drawn");
    CheckGood(Frame(b, effect, 8), true, "second battle, effect drawn");
    CheckGood(Frame(b, g.ps, 8), true, "second battle, effect over");
    CheckGood(Frame(b, effect, 0), false, "second battle, effect drawn, no MSAA");
  }

  std::printf("ten more battles\n");
  for (int i = 0; i < 10; ++i) {
    std::vector<IDirect3DPixelShader9*> now;  // keep the addresses moving
    b.Unload();
    for (int k = 0; k < 6; ++k) {
      IDirect3DPixelShader9* s = nullptr;
      g_dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kSceneMsaaPS), &s);
      others.push_back(s);
    }
    b.Load();
  }
  CheckGood(Frame(b, g.ps, 8), true, "battle 12");

  std::printf("%d checks, %d failed\n", g_checks, g_failures);
  return g_failures != 0;
}
