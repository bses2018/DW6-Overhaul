// Host test of gfx/aura_glow_core.h (the energy aura of the evolved outfit) on a real Direct3D 9 device, without the
// game: that it leaves the device as it was, that nearer things hide it, how it works inside the pass of the scene MSAA
// core, and pictures of it. Needs a Direct3D 9 graphics card. The figure for the checks is made of boxes; pictures can
// show a body file that a script has made from an outfit (the file stays outside the repository).
//   cl /nologo /std:c++20 /EHsc /W4 /O2 /MT /DNOMINMAX /DUNICODE /I src /I include /I build\x86\src\shaders
//      tests\aura_glow_test.cpp d3d9.lib user32.lib d3dcompiler.lib        (x86, after a build of the DLL)
//   aura_glow_test                                            the checks
//   aura_glow_test cost <body>                                what it costs with this body, MSAA 0 and 8
//   aura_glow_test picture <body> <out.bmp> <RRGGBB> ...      see Usage()
#include <windows.h>
#include <d3d9.h>
#include <d3dcompiler.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "aura_glow_Blur_ps.h"
#include "aura_glow_Body_ps.h"
#include "aura_glow_Look_ps.h"
#include "aura_glow_Scene_ps.h"
#include "aura_glow_Seed_ps.h"
#include "aura_glow_Smoke_ps.h"
#include "aura_glow_White_ps.h"
#include "aura_glow_vs.h"
#include "gfx/aura_glow_core.h"
#include "gfx/scene_msaa_core.h"
#include "scene_msaa_ps.h"
#include "scene_msaa_vs.h"

namespace glow = dw6::gfx::glow;
namespace msaa = dw6::gfx::msaa;

namespace {
int g_checks = 0, g_failures = 0;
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

IDirect3DDevice9* g_dev = nullptr;
msaa::Core g_msaa;
glow::Core g_glow;
int g_logged = 0;

// The device as the glow sees it in the game: the two calls go through the hooks of the MSAA pass.
HRESULT STDMETHODCALLTYPE DevRT(IDirect3DDevice9* d, DWORD i, IDirect3DSurface9* s) { return d->SetRenderTarget(i, s); }
HRESULT STDMETHODCALLTYPE DevDS(IDirect3DDevice9* d, IDirect3DSurface9* s) { return d->SetDepthStencilSurface(s); }
HRESULT STDMETHODCALLTYPE DevStretch(IDirect3DDevice9* d, IDirect3DSurface9* s, const RECT* sr, IDirect3DSurface9* t,
                                     const RECT* tr, D3DTEXTUREFILTERTYPE f) {
  return d->StretchRect(s, sr, t, tr, f);
}
HRESULT STDMETHODCALLTYPE GameRT(IDirect3DDevice9* d, DWORD i, IDirect3DSurface9* s) {
  return g_msaa.OnSetRenderTarget(d, i, s);
}
HRESULT STDMETHODCALLTYPE GameDS(IDirect3DDevice9* d, IDirect3DSurface9* s) {
  return g_msaa.OnSetDepthStencilSurface(d, s);
}
long SetSampler(IDirect3DDevice9* d, unsigned long s, unsigned long t, unsigned long v) {
  return d->SetSamplerState(s, static_cast<D3DSAMPLERSTATETYPE>(t), v);
}
void Log(const char* line) {
  ++g_logged;
  std::printf("    log: %s\n", line);
}

// ---- matrices, row vectors ----
struct M {
  float m[16];
};
M Mul(const M& a, const M& b) {
  M r;
  for (int i = 0; i < 4; ++i)
    for (int j = 0; j < 4; ++j) {
      r.m[i * 4 + j] = 0;
      for (int k = 0; k < 4; ++k) r.m[i * 4 + j] += a.m[i * 4 + k] * b.m[k * 4 + j];
    }
  return r;
}
void Unit(float* v) {
  const float l = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
  for (int i = 0; i < 3; ++i) v[i] /= l;
}
M Camera(const float* eye, const float* at, float fov, float aspect) {  // right-handed, as the game's
  float z[3] = {eye[0] - at[0], eye[1] - at[1], eye[2] - at[2]};
  Unit(z);
  float x[3] = {z[2], 0, -z[0]};
  Unit(x);
  const float y[3] = {z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]};
  const auto dot = [&](const float* a) { return -(a[0] * eye[0] + a[1] * eye[1] + a[2] * eye[2]); };
  const M view = {{x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, dot(x), dot(y), dot(z), 1}};
  const float h = 1 / std::tan(fov / 2), n = 10, f = 20000;
  const M proj = {{h / aspect, 0, 0, 0, 0, h, 0, 0, 0, 0, f / (n - f), -1, 0, 0, n * f / (n - f), 0}};
  return Mul(view, proj);
}

// ---- the "game" ----
struct Vertex {
  float p[3], n[3], uv[2];
};
struct Part {
  uint32_t texture, first, count;
};
struct Body {
  std::vector<IDirect3DTexture9*> textures;
  std::vector<Part> parts;
  struct Frame {
    float hips[3];
    std::vector<Vertex> v;
  };
  std::vector<Frame> frames;
};

const char kGameShaders[] = R"(
float4x4 vp : register(c0); float4 g : register(c4); sampler2D s : register(s0);
struct O { float4 p : POSITION; float3 n : TEXCOORD0; float2 uv : TEXCOORD1; float3 w : TEXCOORD2; };
O VS(float3 p : POSITION, float3 n : NORMAL, float2 uv : TEXCOORD0) {
  O o; o.w = p + g.xyz; o.p = mul(float4(o.w, 1), vp); o.n = n; o.uv = uv; return o; }
float4 PS(O i) : COLOR {
  float4 t = tex2D(s, i.uv); float3 n = normalize(i.n);
  return float4(t.rgb * (0.38 + 0.62 * saturate(dot(n, normalize(float3(-0.4, 0.7, 0.6))))), t.a); }
float4 c0 : register(c0);
float4 GroundPS(O i) : COLOR {
  float2 q = i.w.xz / 60; float2 f = abs(frac(q) - 0.5); float l = 0.86 + 0.14 * step(0.46, max(f.x, f.y));
  return float4(c0.rgb * l * (0.8 + 0.2 * sin(i.w.x / 37) * cos(i.w.z / 51)), 1); }
)";
IDirect3DVertexShader9* g_vs = nullptr;
IDirect3DPixelShader9 *g_ps = nullptr, *g_ground = nullptr;
IDirect3DVertexDeclaration9* g_decl = nullptr;

bool GameShaders() {
  const auto compile = [](const char* entry, const char* target) -> ID3DBlob* {
    ID3DBlob *code = nullptr, *errors = nullptr;
    if (FAILED(D3DCompile(kGameShaders, sizeof kGameShaders - 1, nullptr, nullptr, nullptr, entry, target, 0, 0, &code,
                          &errors)))
      std::printf("%s\n", errors ? static_cast<const char*>(errors->GetBufferPointer()) : "compiler");
    return code;
  };
  ID3DBlob *a = compile("VS", "vs_3_0"), *b = compile("PS", "ps_3_0"), *c = compile("GroundPS", "ps_3_0");
  if (!a || !b || !c) return false;
  g_dev->CreateVertexShader(static_cast<const DWORD*>(a->GetBufferPointer()), &g_vs);
  g_dev->CreatePixelShader(static_cast<const DWORD*>(b->GetBufferPointer()), &g_ps);
  g_dev->CreatePixelShader(static_cast<const DWORD*>(c->GetBufferPointer()), &g_ground);
  const D3DVERTEXELEMENT9 e[] = {{0, 0, D3DDECLTYPE_FLOAT3, 0, D3DDECLUSAGE_POSITION, 0},
                                 {0, 12, D3DDECLTYPE_FLOAT3, 0, D3DDECLUSAGE_NORMAL, 0},
                                 {0, 24, D3DDECLTYPE_FLOAT2, 0, D3DDECLUSAGE_TEXCOORD, 0},
                                 D3DDECL_END()};
  g_dev->CreateVertexDeclaration(e, &g_decl);
  return g_vs && g_ps && g_ground && g_decl;
}

IDirect3DTexture9* Texture(UINT w, UINT h, const uint8_t* rgba) {
  IDirect3DTexture9* t = nullptr;
  if (FAILED(g_dev->CreateTexture(w, h, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &t, nullptr))) return nullptr;
  D3DLOCKED_RECT r;
  t->LockRect(0, &r, nullptr, 0);
  for (UINT y = 0; y < h; ++y)
    for (UINT x = 0; x < w; ++x) {
      const uint8_t* p = rgba + (y * w + x) * 4;
      static_cast<uint32_t*>(r.pBits)[y * r.Pitch / 4 + x] =
          static_cast<uint32_t>(p[3]) << 24 | p[0] << 16 | p[1] << 8 | p[2];
    }
  t->UnlockRect(0);
  return t;
}

bool LoadBody(const char* path, Body& b) {
  FILE* f = nullptr;
  if (fopen_s(&f, path, "rb") || !f) return false;
  const auto u32 = [&] {
    uint32_t v = 0;
    std::fread(&v, 4, 1, f);
    return v;
  };
  if (u32() != 0x59444F42) return std::fclose(f), false;
  for (uint32_t n = u32(); n--;) {
    const uint32_t w = u32(), h = u32();
    std::vector<uint8_t> px(static_cast<size_t>(w) * h * 4);
    std::fread(px.data(), 1, px.size(), f);
    b.textures.push_back(Texture(w, h, px.data()));
  }
  const uint32_t frames = u32(), parts = u32();
  uint32_t total = 0;
  for (uint32_t i = 0; i < parts; ++i) {
    const uint32_t t = u32(), n = u32();
    b.parts.push_back({t, total, n});
    total += n;
  }
  b.frames.resize(frames);
  for (auto& fr : b.frames) {
    std::fread(fr.hips, 4, 3, f);
    fr.v.resize(total);
    std::fread(fr.v.data(), sizeof(Vertex), total, f);
  }
  std::fclose(f);
  return total != 0;
}

void Cube(std::vector<Vertex>& out, float x0, float y0, float z0, float x1, float y1, float z1) {
  const float lo[3] = {x0, y0, z0}, hi[3] = {x1, y1, z1};
  for (int axis = 0; axis < 3; ++axis)
    for (int side = 0; side < 2; ++side) {
      const int u = (axis + 1) % 3, v = (axis + 2) % 3;
      Vertex q[4] = {};
      for (int i = 0; i < 4; ++i) {
        q[i].p[axis] = side ? hi[axis] : lo[axis];
        q[i].p[u] = i & 1 ? hi[u] : lo[u];
        q[i].p[v] = i & 2 ? hi[v] : lo[v];
        q[i].n[axis] = side ? 1.0f : -1.0f;
      }
      for (const int i : {0, 1, 2, 2, 1, 3}) out.push_back(q[i]);
    }
}
Body Figure() {
  Body b;
  const uint8_t grey[4] = {120, 120, 120, 255};
  b.textures.push_back(Texture(1, 1, grey));
  Body::Frame f = {{0, 90, 0}, {}};
  Cube(f.v, -14, 0, -8, -3, 88, 8), Cube(f.v, 3, 0, -8, 14, 88, 8), Cube(f.v, -20, 85, -10, 20, 145, 10);
  Cube(f.v, -9, 148, -9, 9, 172, 9), Cube(f.v, -75, 128, -6, 75, 140, 6);
  b.parts.push_back({0, 0, static_cast<uint32_t>(f.v.size())});
  b.frames.push_back(std::move(f));
  return b;
}

struct Shot {
  UINT w = 640, h = 640;
  D3DFORMAT format = D3DFMT_A8R8G8B8;
  uint32_t samples = 0;
  float yaw = 0.35f, pitch = 0.16f, distance = 560, fov = 0.70f;
  uint32_t sky = 0x0A0C12, ground = 0x1E221E;
};
struct Game {
  Shot s;
  IDirect3DTexture9* tex = nullptr;
  IDirect3DSurface9 *rt = nullptr, *ds = nullptr, *back = nullptr;
  M vp = {};
  float eye[3] = {};

  bool Create(const Shot& shot) {
    s = shot;
    return SUCCEEDED(g_dev->CreateTexture(s.w, s.h, 1, D3DUSAGE_RENDERTARGET, s.format, D3DPOOL_DEFAULT, &tex, nullptr)) &&
           SUCCEEDED(tex->GetSurfaceLevel(0, &rt)) &&
           SUCCEEDED(g_dev->CreateDepthStencilSurface(s.w, s.h, D3DFMT_D24S8, D3DMULTISAMPLE_NONE, 0, FALSE, &ds, nullptr)) &&
           SUCCEEDED(g_dev->CreateOffscreenPlainSurface(s.w, s.h, s.format, D3DPOOL_SYSTEMMEM, &back, nullptr));
  }
  ~Game() {
    if (back) back->Release();
    if (ds) ds->Release();
    if (rt) rt->Release();
    if (tex) tex->Release();
  }

  void Look(const float* at) {
    const float d = s.distance;
    eye[0] = at[0] + d * std::sin(s.yaw) * std::cos(s.pitch);
    eye[1] = at[1] + 25 + d * std::sin(s.pitch);
    eye[2] = at[2] + d * std::cos(s.yaw) * std::cos(s.pitch);
    const float to[3] = {at[0], at[1] + 25, at[2]};
    vp = Camera(eye, to, s.fov, static_cast<float>(s.w) / static_cast<float>(s.h));
  }
  void States() {
    g_dev->SetRenderState(D3DRS_ZENABLE, TRUE);
    g_dev->SetRenderState(D3DRS_ZWRITEENABLE, TRUE);
    g_dev->SetRenderState(D3DRS_ZFUNC, D3DCMP_LESSEQUAL);
    g_dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
    g_dev->SetRenderState(D3DRS_LIGHTING, FALSE);
    g_dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
    g_dev->SetRenderState(D3DRS_ALPHATESTENABLE, TRUE);
    g_dev->SetRenderState(D3DRS_ALPHAREF, 100);
    g_dev->SetRenderState(D3DRS_ALPHAFUNC, D3DCMP_GREATEREQUAL);
    g_dev->SetSamplerState(0, D3DSAMP_MINFILTER, D3DTEXF_LINEAR);
    g_dev->SetSamplerState(0, D3DSAMP_MAGFILTER, D3DTEXF_LINEAR);
    g_dev->SetVertexDeclaration(g_decl);
    g_dev->SetVertexShader(g_vs);
    M t;
    for (int i = 0; i < 4; ++i)
      for (int j = 0; j < 4; ++j) t.m[i * 4 + j] = vp.m[j * 4 + i];
    g_dev->SetVertexShaderConstantF(0, t.m, 4);
  }
  static void Move(float x, float y, float z) {
    const float g[4] = {x, y, z, 0};
    g_dev->SetVertexShaderConstantF(4, g, 1);
  }
  void Begin() {
    GameRT(g_dev, 0, rt);
    GameDS(g_dev, ds);
    g_dev->BeginScene();
    g_dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | D3DCLEAR_STENCIL, 0xFF000000 | s.sky, 1.0f, 0);
    if (s.samples) CHECK(g_msaa.BeginScene(g_dev, s.samples, s.w, s.h), "no MSAA pass at %u", s.samples);
    States();
  }
  static void Colour(uint32_t c) {
    const float f[4] = {(c >> 16 & 255) / 255.0f, (c >> 8 & 255) / 255.0f, (c & 255) / 255.0f, 1};
    g_dev->SetPixelShaderConstantF(0, f, 1);
  }
  void Ground(const float* at) {
    std::vector<Vertex> v;
    Cube(v, -2500, -10, -2500, 2500, 0, 2500);
    Move(std::floor(at[0] / 300) * 300, 0, std::floor(at[2] / 300) * 300);
    g_dev->SetPixelShader(g_ground);
    Colour(s.ground);
    g_dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, static_cast<UINT>(v.size() / 3), v.data(), sizeof(Vertex));
  }
  void Block(uint32_t colour, float x0, float y0, float z0, float x1, float y1, float z1) {
    std::vector<Vertex> v;
    Cube(v, x0, y0, z0, x1, y1, z1);
    Move(0, 0, 0);
    g_dev->SetPixelShader(g_ground);
    Colour(colour);
    g_dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, static_cast<UINT>(v.size() / 3), v.data(), sizeof(Vertex));
  }
  void Horse(bool marked) {  // between the camera and the rider's legs
    const auto draw = [&] { Block(0x30C050, -26, 20, 14, 26, 100, 90); };
    draw();
    if (marked && g_glow.MaskBegin(g_dev, glow::kHorse, 1.0f)) {
      draw();
      g_glow.MaskEnd(g_dev);
    }
  }
  void Player(const Body& b, size_t frame, const float* at, int player) {  // player < 0: no aura
    const auto& f = b.frames[frame % b.frames.size()];
    Move(at[0], at[1], at[2]);
    g_dev->SetPixelShader(g_ps);
    for (const Part& p : b.parts) {
      g_dev->SetTexture(0, b.textures[p.texture % b.textures.size()]);
      const auto draw = [&] {
        for (uint32_t i = 0; i < p.count; i += 3000)
          g_dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST, (p.count - i < 3000 ? p.count - i : 3000) / 3, &f.v[p.first + i],
                                 sizeof(Vertex));
      };
      draw();
      if (player >= 0 && g_glow.MaskBegin(g_dev, player, 1.0f)) {
        draw();
        g_glow.MaskEnd(g_dev);
      }
    }
  }
  void Aura(const Body& b, size_t frame, const float* at, int player, const glow::Look& look, double t, int view = 0) {
    glow::Scene sc;
    std::memcpy(sc.viewproj, vp.m, sizeof sc.viewproj);
    std::memcpy(sc.eye, eye, sizeof eye);
    for (int i = 0; i < 3; ++i) sc.hips[i] = at[i] + b.frames[frame % b.frames.size()].hips[i];
    sc.feet = at[1];
    g_glow.Compose(g_dev, view, player, sc, look, t);
  }
  void End() {
    if (s.samples) g_msaa.End(g_dev);
    g_dev->EndScene();
  }
  std::vector<uint32_t> Read() {
    std::vector<uint32_t> out(static_cast<size_t>(s.w) * s.h);
    if (FAILED(g_dev->GetRenderTargetData(rt, back))) return out;
    D3DLOCKED_RECT r;
    if (FAILED(back->LockRect(&r, nullptr, D3DLOCK_READONLY))) return out;
    const auto unhalf = [](uint16_t h) {
      const int e = h >> 10 & 31;
      const float m = static_cast<float>(h & 1023) / 1024.0f, v = e ? std::ldexp(1 + m, e - 15) : std::ldexp(m, -14);
      return static_cast<uint32_t>((h & 0x8000 ? 0.0f : v > 1 ? 1.0f : v) * 255 + 0.5f);
    };
    for (UINT y = 0; y < s.h; ++y) {
      const uint8_t* row = static_cast<const uint8_t*>(r.pBits) + y * r.Pitch;
      for (UINT x = 0; x < s.w; ++x) {
        if (s.format == D3DFMT_A8R8G8B8) {
          out[y * s.w + x] = reinterpret_cast<const uint32_t*>(row)[x] & 0xFFFFFF;
        } else {
          const uint16_t* p = reinterpret_cast<const uint16_t*>(row) + x * 4;
          out[y * s.w + x] = unhalf(p[0]) << 16 | unhalf(p[1]) << 8 | unhalf(p[2]);
        }
      }
    }
    back->UnlockRect();
    return out;
  }
};

bool SaveBmp(const char* path, const std::vector<uint32_t>& px, UINT w, UINT h) {
  FILE* f = nullptr;
  if (fopen_s(&f, path, "wb") || !f) return false;
  BITMAPFILEHEADER fh = {0x4D42, static_cast<DWORD>(54 + w * h * 4), 0, 0, 54};
  BITMAPINFOHEADER ih = {40, static_cast<LONG>(w), -static_cast<LONG>(h), 1, 32, BI_RGB, w * h * 4, 0, 0, 0, 0};
  std::fwrite(&fh, 14, 1, f), std::fwrite(&ih, 40, 1, f), std::fwrite(px.data(), 4, px.size(), f);
  std::fclose(f);
  return true;
}

int Picture(int argc, char** argv) {
  if (argc < 5) {
    std::printf("picture <body> <out.bmp> <RRGGBB[/RRGGBB flames]> [key=value ...]\n"
                "  yaw pitch distance (units), w h, sky ground (RRGGBB), aura=0, warm=<frames before>, shots=<n> every=<frames>,\n"
                "  anim=1 the body goes through its frames, frame=<n>, run=<units per second>, fps=<n>, hdr=1, msaa=<n>, strength=<10-100>\n");
    return 2;
  }
  Body body;
  if (!LoadBody(argv[2], body)) return std::printf("cannot read %s\n", argv[2]), 1;
  Shot s;
  float strength = 1;
  int aura = 1, warm = 60, shots = 1, every = 6, anim = 0, frame = 0;
  float run = 0, fps = 60;
  for (int i = 5; i < argc; ++i) {
    const std::string a = argv[i];
    const size_t eq = a.find('=');
    if (eq == std::string::npos) continue;
    const std::string k = a.substr(0, eq), v = a.substr(eq + 1);
    const float f = static_cast<float>(std::atof(v.c_str()));
    const uint32_t hex = std::strtoul(v.c_str(), nullptr, 16);
    if (k == "yaw") s.yaw = f; else if (k == "pitch") s.pitch = f; else if (k == "distance") s.distance = f;
    else if (k == "w") s.w = static_cast<UINT>(f); else if (k == "h") s.h = static_cast<UINT>(f);
    else if (k == "sky") s.sky = hex; else if (k == "ground") s.ground = hex; else if (k == "aura") aura = static_cast<int>(f);
    else if (k == "warm") warm = static_cast<int>(f); else if (k == "shots") shots = static_cast<int>(f);
    else if (k == "every") every = static_cast<int>(f); else if (k == "anim") anim = static_cast<int>(f);
    else if (k == "frame") frame = static_cast<int>(f); else if (k == "run") run = f; else if (k == "fps") fps = f;
    else if (k == "hdr") s.format = f ? D3DFMT_A16B16G16R16F : D3DFMT_A8R8G8B8;
    else if (k == "msaa") s.samples = static_cast<uint32_t>(f);
    else if (k == "strength") strength = f / 100;
    else std::printf("unknown: %s\n", k.c_str());
  }
  char* slash = nullptr;
  const uint32_t colour = std::strtoul(argv[4], &slash, 16);
  glow::Look look;
  look.tones = glow::MakeTones(colour, slash && *slash == '/' ? std::strtoul(slash + 1, nullptr, 16) : 0);
  look.strength = strength;
  Game g;
  if (!g.Create(s)) return std::printf("cannot create the targets\n"), 1;
  std::vector<uint32_t> sheet(static_cast<size_t>(s.w) * shots * s.h);
  for (int i = 0, n = 0; n < shots; ++i) {
    const size_t at_frame = frame + (anim ? static_cast<size_t>(static_cast<float>(i) * 60 / fps) : 0);
    const float at[3] = {run * static_cast<float>(i) / fps, 0, 0};
    const float hips[3] = {at[0], 90, 0};
    g.Look(hips);
    g.Begin();
    g.Ground(at);
    g.Player(body, at_frame, at, aura ? 0 : -1);
    if (aura) g.Aura(body, at_frame, at, 0, look, 10 + i / static_cast<double>(fps));
    g_glow.ForgetMask();
    g.End();
    if (i >= warm && (i - warm) % every == 0) {
      const auto px = g.Read();
      for (UINT y = 0; y < s.h; ++y) std::memcpy(&sheet[y * s.w * shots + n * s.w], &px[y * s.w], s.w * 4);
      ++n;
    }
  }
  SaveBmp(argv[3], sheet, s.w * shots, s.h);
  return 0;
}
// ---- checks ----
struct State {
  std::vector<DWORD> v;
  std::vector<void*> objects;
  std::vector<float> f;
  bool operator==(const State&) const = default;
};
State Take() {
  State s;
  for (int i = 7; i <= 209; ++i) {
    DWORD v = 0;
    g_dev->GetRenderState(static_cast<D3DRENDERSTATETYPE>(i), &v);
    s.v.push_back(v);
  }
  for (DWORD i = 0; i < 8; ++i) {
    for (int k = 1; k <= 13; ++k) {
      DWORD v = 0;
      g_dev->GetSamplerState(i, static_cast<D3DSAMPLERSTATETYPE>(k), &v);
      s.v.push_back(v);
    }
    IDirect3DBaseTexture9* t = nullptr;
    g_dev->GetTexture(i, &t);
    s.objects.push_back(t);
    if (t) t->Release();
  }
  const auto keep = [&](auto* p) {
    s.objects.push_back(p);
    if (p) p->Release();
  };
  IDirect3DVertexShader9* vs = nullptr;
  IDirect3DPixelShader9* ps = nullptr;
  IDirect3DVertexDeclaration9* decl = nullptr;
  IDirect3DSurface9 *rt = nullptr, *ds = nullptr;
  g_dev->GetVertexShader(&vs), g_dev->GetPixelShader(&ps), g_dev->GetVertexDeclaration(&decl);
  g_dev->GetRenderTarget(0, &rt), g_dev->GetDepthStencilSurface(&ds);
  keep(vs), keep(ps), keep(decl), keep(rt), keep(ds);
  D3DVIEWPORT9 vp;
  RECT sc;
  g_dev->GetViewport(&vp), g_dev->GetScissorRect(&sc);
  for (const DWORD v : {vp.X, vp.Y, vp.Width, vp.Height}) s.v.push_back(v);
  for (const LONG v : {sc.left, sc.top, sc.right, sc.bottom}) s.v.push_back(static_cast<DWORD>(v));
  s.f.resize((256 + 224) * 4 + 2);
  g_dev->GetVertexShaderConstantF(0, s.f.data(), 256);
  g_dev->GetPixelShaderConstantF(0, s.f.data() + 1024, 224);
  s.f[1920] = vp.MinZ, s.f[1921] = vp.MaxZ;
  return s;
}

struct Test {
  Shot shot;
  int frames = 40;
  float fps = 60;
  bool aura = true, wall = false, other = false, state = false, faded = false;
  int horse = 0;         // 1 drawn before the rider, 2 after
  bool marked = true;    // the aura is told about it
};
std::vector<uint32_t> Draw(const Body& body, const Test& t) {
  Game g;
  CHECK(g.Create(t.shot), "targets");
  glow::Look look;
  look.tones = glow::MakeTones(0x9FD8FF);
  const float at[3] = {0, 0, 0}, beside[3] = {130, 0, -40}, hips[3] = {0, 90, 0};
  g_glow.Release();
  std::vector<uint32_t> out;
  for (int i = 0; i < t.frames; ++i) {
    g.Look(hips);
    g.Begin();
    g.Ground(at);
    if (t.wall) g.Block(0x707070, -300, 0, 110, 0, 400, 130);
    if (t.state) {  // what the engine may have set, to be found again
      g_dev->SetRenderState(D3DRS_STENCILREF, 77);
      g_dev->SetRenderState(D3DRS_STENCILWRITEMASK, 0x5A);
      g_dev->SetRenderState(D3DRS_COLORWRITEENABLE, 7);
      const RECT r = {3, 4, 200, 220};
      g_dev->SetScissorRect(&r);
      const D3DVIEWPORT9 vp = {10, 20, 300, 280, 0.1f, 0.9f};
      g_dev->SetViewport(&vp);
      const float c[8] = {1, 2, 3, 4, 5, 6, 7, 8};
      g_dev->SetPixelShaderConstantF(1, c, 2);
      g_dev->SetVertexShaderConstantF(9, c, 2);
      g_dev->SetSamplerState(3, D3DSAMP_ADDRESSU, D3DTADDRESS_MIRROR);
      g_dev->SetSamplerState(1, D3DSAMP_MAXANISOTROPY, 4);
      g_dev->SetTexture(4, body.textures[0]);
      const State a = Take();
      CHECK(g_glow.MaskBegin(g_dev, 0, 1.0f), "no outline");
      g_glow.MaskEnd(g_dev);
      CHECK(a == Take(), "the outline changed the state of the device");
    }
    if (t.horse == 1) g.Horse(t.aura && t.marked);
    g.Player(body, 0, at, t.aura ? 0 : -1);
    if (t.horse == 2) g.Horse(t.aura && t.marked);
    if (t.other) g.Player(body, 0, beside, t.aura ? 1 : -1);
    if (t.aura) {
      const State a = t.state ? Take() : State();
      g.Aura(body, 0, at, 0, look, 5 + i / static_cast<double>(t.fps));
      if (t.other) g.Aura(body, 0, beside, 1, look, 5 + i / static_cast<double>(t.fps));
      if (t.state) CHECK(a == Take(), "the aura changed the state of the device");
    }
    g_glow.ForgetMask();
    g.End();
    if (i == t.frames - 1) out = g.Read();
  }
  return out;
}

struct Sum {
  double all = 0;       // mean difference per pixel of the region, all channels, 0..765
  int most = 0;
};
Sum Diff(const std::vector<uint32_t>& a, const std::vector<uint32_t>& b, UINT w, UINT x0, UINT y0, UINT x1, UINT y1) {
  Sum s;
  for (UINT y = y0; y < y1; ++y)
    for (UINT x = x0; x < x1; ++x) {
      int d = 0;
      for (int k = 0; k < 24; k += 8)
        d += std::abs(static_cast<int>(a[y * w + x] >> k & 255) - static_cast<int>(b[y * w + x] >> k & 255));
      s.all += d;
      if (d > s.most) s.most = d;
    }
  s.all /= static_cast<double>(x1 - x0) * (y1 - y0);
  return s;
}

void Checks() {
  const Body body = Figure();
  Test plain;
  plain.shot.w = 640, plain.shot.h = 480;  // the MSAA pass takes no smaller scene
  plain.shot.yaw = 0, plain.shot.sky = 0x323232;  // the pass starts with the engine's own clear colour
  Test none = plain;
  none.aura = false, none.frames = 1;
  const UINT w = plain.shot.w, h = plain.shot.h;
  const auto a = Draw(body, plain), b = Draw(body, none);
  const Sum all = Diff(a, b, w, 0, 0, w, h), over_head = Diff(a, b, w, 270, 125, 370, 170),
            corner = Diff(a, b, w, 0, 0, 60, h);
  CHECK(over_head.all > 40, "no flames over the head: %.1f", over_head.all);
  CHECK(corner.most <= 2, "something far from the player: %d", corner.most);
  // The body stays readable: a grey box is not painted over.
  const uint32_t chest = a[240 * w + 320], before = b[240 * w + 320];
  CHECK(std::abs(static_cast<int>(chest >> 8 & 255) - static_cast<int>(before >> 8 & 255)) < 70, "chest %06X, was %06X",
        chest, before);

  std::printf("state of the device\n");
  Test state = plain;
  state.frames = 3, state.state = true;
  Draw(body, state);

  std::printf("a wall in front\n");
  Test wall = plain, wall_none = none;
  wall.wall = wall_none.wall = true;
  const auto c = Draw(body, wall), d = Draw(body, wall_none);
  const Sum hidden = Diff(c, d, w, 150, 50, 300, 360), beside = Diff(c, d, w, 340, 70, 440, 360);
  CHECK(hidden.most <= 2, "the aura shines through the wall: %d", hidden.most);
  CHECK(beside.all > 10, "nothing beside the wall: %.1f", beside.all);

  std::printf("a horse under the rider\n");
  for (const uint32_t samples : {0u, 4u})
    for (const int order : {1, 2}) {
      Test ride = plain, ride_none = none;
      ride.horse = ride_none.horse = order;
      ride.shot.samples = ride_none.shot.samples = samples;
      const auto still = Draw(body, ride_none);
      const auto on_horse = [&](const std::vector<uint32_t>& px) {  // the strongest change where the horse is seen
        const auto horse = [&](UINT x, UINT y) { return (still[y * w + x] >> 8 & 255) > (still[y * w + x] >> 16 & 255) * 2; };
        int most = 0, seen = 0;
        for (UINT y = 2; y + 2 < h; ++y)
          for (UINT x = 2; x + 2 < w; ++x) {
            bool all_of_it = true;
            for (int k = 0; k < 9; ++k) all_of_it &= horse(x + (k % 3 - 1) * 2, y + (k / 3 - 1) * 2);
            if (!all_of_it) continue;
            ++seen;
            for (int k = 0; k < 24; k += 8)
              most = std::max(most, std::abs(static_cast<int>(px[y * w + x] >> k & 255) - static_cast<int>(still[y * w + x] >> k & 255)));
          }
        CHECK(seen > 1500, "the horse is not in the picture: %d", seen);
        return most;
      };
      const auto with = Draw(body, ride);
      const int most = on_horse(with);
      CHECK(most <= 2, "the aura shines through the horse: %d (order %d, %ux)", most, order, samples);
      const Sum above = Diff(with, still, w, 270, 125, 370, 170);
      CHECK(above.all > 40, "no flames over the rider: %.1f", above.all);
      if (!samples) SaveBmp(order == 1 ? "aura_horse.bmp" : "aura_horse2.bmp", with, w, h);
      ride.marked = false;  // so it was before: this test must see it
      CHECK(on_horse(Draw(body, ride)) > 40, "the test would not see an aura on the horse");
    }

  std::printf("two players\n");
  Test two = plain, two_none = none;
  two.other = two_none.other = true;
  const Sum second = Diff(Draw(body, two), Draw(body, two_none), w, 404, 96, 476, 240);
  CHECK(second.all > 20, "no aura for player 2: %.1f", second.all);

  std::printf("30, 60, 120 and 240 pictures a second\n");
  for (const float fps : {30.0f, 120.0f, 240.0f}) {
    Test other = plain;
    other.fps = fps, other.frames = static_cast<int>(40 * fps / 60);
    const Sum s = Diff(Draw(body, other), b, w, 0, 0, w, h);
    CHECK(s.all > all.all * 0.75 && s.all < all.all * 1.25, "%.0f: %.2f, with 60: %.2f", fps, s.all, all.all);
  }

  std::printf("inside the pass of scene_msaa, and on a floating point scene\n");
  for (const D3DFORMAT format : {D3DFMT_A8R8G8B8, D3DFMT_A16B16G16R16F})
    for (const uint32_t samples : {0u, 2u, 4u, 8u}) {
      if (samples && msaa::Core::Supported(g_dev, format, D3DFMT_D24S8, samples) != samples) continue;
      Test m = plain;
      m.shot.format = format, m.shot.samples = samples, m.wall = true, m.state = samples == 4;
      g_msaa.stats = {};
      g_logged = 0;
      if (m.state) m.frames = 2;
      const auto e = Draw(body, m);
      CHECK(!g_msaa.failed() && !g_msaa.stats.skipped && !g_msaa.stats.mid_resolves && !g_msaa.stats.foreign_depth,
            "format %d, %ux: %s", format, samples, g_msaa.fail_reason());
      if (g_msaa.failed()) return;
      CHECK(!samples || g_msaa.stats.scene_passes == static_cast<uint32_t>(m.frames), "%u passes", g_msaa.stats.scene_passes);
      if (m.state) continue;
      const Sum s = Diff(e, c, w, 0, 0, w, h), edge = Diff(e, d, w, 150, 50, 296, 360);
      CHECK(s.all < all.all * 0.35 + 1.5, "format %d, %ux: %.2f from the plain picture", format, samples, s.all);
      CHECK(edge.most <= 4, "format %d, %ux: through the wall %d", format, samples, edge.most);
    }
  CHECK(!g_glow.failed(), "failed");

  std::printf("a lost device\n");
  g_glow.Release();
  g_msaa.Release();
  for (IDirect3DTexture9* t : body.textures) t->AddRef();
  D3DPRESENT_PARAMETERS pp = {};
  pp.Windowed = TRUE, pp.SwapEffect = D3DSWAPEFFECT_DISCARD, pp.BackBufferWidth = pp.BackBufferHeight = 64;
  pp.BackBufferFormat = D3DFMT_X8R8G8B8;
  for (DWORD i = 0; i < 8; ++i) g_dev->SetTexture(i, nullptr);
  CHECK(SUCCEEDED(g_dev->Reset(&pp)), "Reset refused: something in video memory was kept");
  CHECK(Diff(Draw(body, plain), b, w, 0, 0, w, h).all > 5, "no aura after a Reset");

  std::printf("colours\n");
  const glow::Tones blue = glow::MakeTones(0x9FD8FF), gold = glow::MakeTones(0xFFD060), white = glow::MakeTones(0xFFFFFF),
                    pair = glow::MakeTones(0x9FD8FF, 0xFF4020);
  CHECK(blue.mid[2] > 0.95f && blue.mid[0] < 0.1f && blue.deep[1] < blue.mid[1], "blue");
  CHECK(gold.mid[0] > 0.95f && gold.deep[1] < gold.mid[1] * 0.7f, "gold turns to red");
  CHECK(white.deep[0] == white.deep[1] && white.deep[1] == white.deep[2] && white.deep[0] > 0.2f && white.mid[0] < 0.5f,
        "white stays white, and is not one bright area");
  CHECK(pair.mid[0] > 0.8f && pair.mid[2] < pair.mid[0] * 0.5f && pair.deep[2] < 0.1f && pair.hot[2] > 0.9f,
        "a second colour");
  CHECK(glow::MakeTones(0xFFD060, 0xFF2810).mid[1] > 0.3f, "a pure red has an orange step to the hot colour");
}

// What the aura costs, at the size of a 4K screen: a few frames only. The body's draws are measured with and without
// their second time; the difference is the outline.
void Cost(const Body& body, uint32_t samples) {
  Shot s;
  s.w = 3840, s.h = 2160, s.distance = 420, s.samples = samples;
  Game g;
  if (!g.Create(s)) return;
  IDirect3DQuery9 *q[4] = {}, *f = nullptr;
  if (FAILED(g_dev->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &f)) || !f) return;
  for (auto*& x : q)
    if (FAILED(g_dev->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &x))) return;
  const auto read = [](IDirect3DQuery9* x) {
    UINT64 v = 0;
    for (int i = 0; i < 500 && x->GetData(&v, sizeof v, D3DGETDATA_FLUSH) == S_FALSE; ++i) Sleep(1);
    return static_cast<double>(v);
  };
  const auto now = [] {
    LARGE_INTEGER t, per_s;
    QueryPerformanceCounter(&t), QueryPerformanceFrequency(&per_s);
    return 1000.0 * static_cast<double>(t.QuadPart) / static_cast<double>(per_s.QuadPart);
  };
  f->Issue(D3DISSUE_END);
  const double per_ms = read(f) / 1000;
  glow::Look look;
  look.tones = glow::MakeTones(0x9FD8FF);
  const float at[3] = {0, 0, 0}, hips[3] = {0, 90, 0};
  double gpu[3] = {}, cpu[3] = {};  // body alone, body with outline, aura
  int n[3] = {};
  for (int i = 0; i < 24; ++i) {
    const bool with = i % 2 != 0;
    g.Look(hips);
    g.Begin();
    g.Ground(at);
    q[0]->Issue(D3DISSUE_END);
    const double c0 = now();
    g.Player(body, 0, at, with ? 0 : -1);
    const double c1 = now();
    q[1]->Issue(D3DISSUE_END);
    if (with) g.Aura(body, 0, at, 0, look, 5 + i / 60.0);
    const double c2 = now();
    q[2]->Issue(D3DISSUE_END);
    g_glow.ForgetMask();
    g.End();
    const double t2 = read(q[2]), t1 = read(q[1]), t0 = read(q[0]);
    if (i < 6 || t1 < t0 || t2 < t1) continue;
    gpu[with] += (t1 - t0) / per_ms, cpu[with] += c1 - c0, ++n[with];
    if (with) gpu[2] += (t2 - t1) / per_ms, cpu[2] += c2 - c1, ++n[2];
  }
  for (int i = 0; i < 3; ++i)
    if (n[i]) gpu[i] /= n[i], cpu[i] /= n[i];
  std::printf("3840x2160, MSAA %u, %zu draws: outline %.2f ms, aura %.2f ms on the graphics card; %.2f and %.2f ms on the "
              "processor\n", samples, body.parts.size(), gpu[1] - gpu[0], gpu[2], cpu[1] - cpu[0], cpu[2]);
  for (auto* x : q) x->Release();
  f->Release();
}
}  // namespace

int main(int argc, char** argv) {
  const HWND window = CreateWindowW(L"STATIC", L"", WS_POPUP, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
  IDirect3D9* d3d = Direct3DCreate9(D3D_SDK_VERSION);
  D3DPRESENT_PARAMETERS pp = {};
  pp.Windowed = TRUE, pp.SwapEffect = D3DSWAPEFFECT_DISCARD, pp.hDeviceWindow = window;
  pp.BackBufferWidth = pp.BackBufferHeight = 64, pp.BackBufferFormat = D3DFMT_X8R8G8B8;
  if (!d3d || FAILED(d3d->CreateDevice(D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, window,
                                       D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE, &pp, &g_dev)))
    return std::printf("no Direct3D 9 device\n"), 1;
  g_msaa.api.SetRenderTarget = &DevRT;
  g_msaa.api.SetDepthStencilSurface = &DevDS;
  g_msaa.api.StretchRect = &DevStretch;
  g_msaa.api.SetSampler = &SetSampler;
  g_msaa.api.log = &Log;
  g_msaa.api.vs = reinterpret_cast<const DWORD*>(kSceneMsaaVS);
  g_msaa.api.ps = reinterpret_cast<const DWORD*>(kSceneMsaaPS);
  g_msaa.Attach(g_dev);
  g_glow.api.SetRenderTarget = &GameRT;
  g_glow.api.SetDepthStencilSurface = &GameDS;
  g_glow.api.SetSampler = &SetSampler;
  g_glow.api.log = &Log;
  g_glow.api.vs = reinterpret_cast<const DWORD*>(kGlowVS);
  const BYTE* const ps[] = {kGlowWhitePS, kGlowSeedPS, kGlowBlurPS, kGlowSmokePS, kGlowLookPS, kGlowScenePS, kGlowBodyPS};
  for (int i = 0; i < glow::Api::kShaders; ++i) g_glow.api.ps[i] = reinterpret_cast<const DWORD*>(ps[i]);
  if (!GameShaders()) return 1;
  if (argc > 1 && !std::strcmp(argv[1], "picture")) return Picture(argc, argv);
  if (argc > 2 && !std::strcmp(argv[1], "cost")) {
    Body body;
    if (!LoadBody(argv[2], body)) return std::printf("cannot read %s\n", argv[2]), 1;
    for (uint32_t samples : {0u, 8u}) Cost(body, samples);
    return 0;
  }
  Checks();
  Cost(Figure(), 0);
  std::printf("%d checks, %d failed\n", g_checks, g_failures);
  return g_failures != 0;
}
