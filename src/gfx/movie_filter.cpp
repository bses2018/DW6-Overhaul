// Live FMV upscaling (movie_filter, movie_sharpness). See docs/re/movies.md.
//
// The game's movie player decodes each frame into an engine texture through its own
// DirectShow renderer filter (the DirectX SDK "Texture3D9" design). It then
// draws the texture as one fixed-function sprite quad, stretched bilinearly to
// the screen: FUN_006230e0 calls the sprite batcher's quad routine
// FUN_00626ff0 at 0x006231C1, and that is the only movie draw. This module
// redirects that call. With movie_filter = 1 the quad is drawn at once with
// AMD FidelityFX FSR 1 instead (shaders/movie_fsr.hlsl): EASU upscales the
// frame into an offscreen target the size of the quad, and RCAS sharpens it
// into the game's render target. With sharpness 0, EASU writes straight to the
// render target. The pending batch is flushed first, so draw order is
// unchanged, and the device state is restored afterwards. Any failure, and any
// quad no larger than the video, falls back to the stock draw.
//
// An MP4 movie (video/movie_shell.cpp) shows itself to the game with the same objects:
// its current frame is put into the movie texture here, just before the draw, and both
// paths then work as for a WMV.
#include "gfx/movie_filter.h"

#include <windows.h>
#include <d3d9.h>

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/aspect.h"
#include "movie_easu_ps.h"
#include "movie_fsr_vs.h"
#include "movie_rcas_ps.h"
#include "video/movie_shell.h"

namespace dw6::gfx::movie_filter {
namespace {

constexpr uintptr_t kQuadCall = 0x006231C1;  // call FUN_00626ff0 in FUN_006230e0 (movie draw)
constexpr uintptr_t kQuad = 0x00626FF0;      // sprites->Quad(int rect[4], float uv[4], D3DCOLOR, float z), thiscall
constexpr uintptr_t kFlush = 0x00627CE0;     // sprites->Flush(): draws the pending batch, thiscall
constexpr uintptr_t kMovieSlot = 0x0075C63C;  // -> slot holding the movie player (null when none)

// Sprite batcher (DAT_0075c650).
constexpr size_t kSpritesScreen = 0x08;    // screen descriptor, read by FUN_00623770
constexpr size_t kSpritesPending = 0xC0;   // locked vertex pointer: non-null while quads are batched
constexpr size_t kSpritesDevice = 0xF8;    // IDirect3DDevice9*
// Screen descriptor: a non-zero origin selects the transformed path of
// FUN_00623770 (world matrix 2/w, -2/h, so coordinates are relative to the
// viewport and scaled by its size), else the quad is pre-transformed pixels.
constexpr size_t kScreenOriginX = 0x24, kScreenOriginY = 0x28, kScreenW = 0x2C, kScreenH = 0x30;
// Movie player -> renderer filter (vtable 0x724554) -> engine texture.
constexpr size_t kPlayerRenderer = 0x18;
constexpr size_t kRendererTexture = 0x160, kRendererVideoW = 0x164, kRendererVideoH = 0x168;
constexpr size_t kTextureD3D = 0x08;  // IDirect3DTexture9* (X8R8G8B8 bytes, LockRect'ed by FUN_006226a0)

using QuadFn = void(__fastcall*)(void* sprites, void* edx, const int* rect, const float* uv, uint32_t color, float z);
using FlushFn = void(__fastcall*)(void* sprites, void* edx);

// Render thread only.
bool g_failed = false;
IDirect3DVertexShader9* g_vs = nullptr;
IDirect3DPixelShader9* g_easu = nullptr;
IDirect3DPixelShader9* g_rcas = nullptr;
IDirect3DVertexDeclaration9* g_decl = nullptr;
IDirect3DStateBlock9* g_state = nullptr;
IDirect3DTexture9* g_target = nullptr;
UINT g_target_w = 0, g_target_h = 0;
D3DFORMAT g_target_fmt = D3DFMT_UNKNOWN;
uint32_t g_logged_key = 0;
uint32_t g_logged_fallbacks = 0;
bool g_hooked = false;

// Logs why the stock quad is used, once per reason: the log is the only
// diagnostic until someone has watched it in game.
bool Fallback(int reason, const char* why) {
  if (!(g_logged_fallbacks & (1u << reason))) {
    g_logged_fallbacks |= 1u << reason;
    LOG("movie_filter: stock quad (%s)", why);
  }
  return false;
}

template <typename T>
T Read(const void* base, size_t offset) {
  return *reinterpret_cast<const T*>(static_cast<const uint8_t*>(base) + offset);
}

IDirect3DTexture9* MovieTexture(int* video_w, int* video_h) {
  auto* slot = *reinterpret_cast<void**>(kMovieSlot);
  if (!slot) return nullptr;
  void* player = *static_cast<void**>(slot);
  if (!player) return nullptr;
  void* renderer = Read<void*>(player, kPlayerRenderer);
  if (!renderer) return nullptr;
  void* texture = Read<void*>(renderer, kRendererTexture);
  if (!texture) return nullptr;
  *video_w = Read<int>(renderer, kRendererVideoW);
  *video_h = Read<int>(renderer, kRendererVideoH);
  return Read<IDirect3DTexture9*>(texture, kTextureD3D);
}

bool EnsureShaders(IDirect3DDevice9* dev) {
  if (!g_vs && FAILED(dev->CreateVertexShader(reinterpret_cast<const DWORD*>(kMovieFsrVS), &g_vs))) return false;
  if (!g_easu && FAILED(dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kMovieEasuPS), &g_easu))) return false;
  if (!g_rcas && FAILED(dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kMovieRcasPS), &g_rcas))) return false;
  if (!g_decl) {
    const D3DVERTEXELEMENT9 elems[] = {
        {0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
        {0, 16, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
        D3DDECL_END()};
    if (FAILED(dev->CreateVertexDeclaration(elems, &g_decl))) return false;
  }
  if (!g_state && FAILED(dev->CreateStateBlock(D3DSBT_ALL, &g_state))) return false;
  return true;
}

// Offscreen EASU output, in the render target's format when it can be a
// texture (the HDR add-on's FP16 upgrade included), else A8R8G8B8.
bool EnsureTarget(IDirect3DDevice9* dev, UINT w, UINT h, D3DFORMAT fmt) {
  if (g_target && g_target_w == w && g_target_h == h && g_target_fmt == fmt) return true;
  if (g_target) g_target->Release(), g_target = nullptr;
  HRESULT hr = dev->CreateTexture(w, h, 1, D3DUSAGE_RENDERTARGET, fmt, D3DPOOL_DEFAULT, &g_target, nullptr);
  if (FAILED(hr) && fmt != D3DFMT_A8R8G8B8)
    hr = dev->CreateTexture(w, h, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &g_target, nullptr);
  if (FAILED(hr)) {
    g_target = nullptr;
    LOG("movie_filter: cannot create a %ux%u target (format %d): %08lX", w, h, static_cast<int>(fmt), hr);
    return false;
  }
  g_target_w = w;
  g_target_h = h;
  g_target_fmt = fmt;
  return true;
}

struct Vertex {
  float x, y, z, w;
  float u, v, sx, sy;  // movie-frame position (texels, top-down); render-target pixel
};

// Quad edges in render-target pixels (D3D9 convention: pixel i is centred on
// i), clip space taken against the area (ox, oy, w, h).
void MakeQuad(Vertex out[4], const float edge[4], float src_w, float src_h, float ox, float oy, float w, float h) {
  for (int k = 0; k < 4; ++k) {
    const float sx = (k & 1) ? edge[2] : edge[0];
    const float sy = (k & 2) ? edge[3] : edge[1];
    out[k] = {(sx - ox) / w * 2.f - 1.f, 1.f - (sy - oy) / h * 2.f, 0.f, 1.f,
              (k & 1) ? src_w : 0.f, (k & 2) ? src_h : 0.f, sx, sy};
  }
}

void PointClamp(IDirect3DDevice9* dev) {
  dev->SetSamplerState(0, D3DSAMP_MINFILTER, D3DTEXF_POINT);
  dev->SetSamplerState(0, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
  dev->SetSamplerState(0, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
  dev->SetSamplerState(0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
  dev->SetSamplerState(0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
  dev->SetSamplerState(0, D3DSAMP_SRGBTEXTURE, FALSE);
  dev->SetSamplerState(0, D3DSAMP_MAXMIPLEVEL, 0);
}

// Draws the movie quad with FSR 1. False: nothing was drawn, use the stock quad.
bool DrawFsr(uint8_t* sprites, const int* rect, const float* uv) {
  auto* dev = Read<IDirect3DDevice9*>(sprites, kSpritesDevice);
  int video_w = 0, video_h = 0;
  IDirect3DTexture9* frame = MovieTexture(&video_w, &video_h);
  if (!dev || !frame) return Fallback(0, "no movie texture");
  D3DSURFACE_DESC fd;
  if (FAILED(frame->GetLevelDesc(0, &fd))) return Fallback(1, "GetLevelDesc failed");
  // The video area of the (possibly power-of-two) texture, from the quad's uv.
  const float du = uv[2] - uv[0], dv = uv[3] - uv[1];
  const int src_w = static_cast<int>(std::lround(std::fabs(du) * fd.Width));
  const int src_h = static_cast<int>(std::lround(std::fabs(dv) * fd.Height));
  if (src_w < 4 || src_h < 4) return Fallback(2, "video area too small");

  // The stock quad's vertices are rect - 0.5 on every side, which leaves the
  // last column and row (rect[2], rect[3]) uncovered; this one covers them.
  float edge[4] = {rect[0] - 0.5f, rect[1] - 0.5f, rect[2] + 0.5f, rect[3] + 0.5f};
  D3DVIEWPORT9 vp;
  if (FAILED(dev->GetViewport(&vp)) || vp.Width == 0 || vp.Height == 0) return Fallback(3, "no viewport");
  const void* screen = Read<void*>(sprites, kSpritesScreen);
  const bool transformed =
      screen && (Read<int>(screen, kScreenOriginX) != 0 || Read<int>(screen, kScreenOriginY) != 0);
  if (transformed) {
    const int sw = Read<int>(screen, kScreenW), sh = Read<int>(screen, kScreenH);
    if (sw <= 0 || sh <= 0) return Fallback(4, "bad screen descriptor");
    for (int k = 0; k < 4; k += 2) {
      edge[k] = vp.X + edge[k] * vp.Width / sw;
      edge[k + 1] = vp.Y + edge[k + 1] * vp.Height / sh;
    }
  }
  // Pixels whose centres the quad covers, clipped to the viewport.
  const int px0 = (std::max)(static_cast<int>(std::ceil(edge[0])), static_cast<int>(vp.X));
  const int py0 = (std::max)(static_cast<int>(std::ceil(edge[1])), static_cast<int>(vp.Y));
  const int px1 = (std::min)(static_cast<int>(std::ceil(edge[2])), static_cast<int>(vp.X + vp.Width));
  const int py1 = (std::min)(static_cast<int>(std::ceil(edge[3])), static_cast<int>(vp.Y + vp.Height));
  const int out_w = px1 - px0, out_h = py1 - py0;
  if (out_w <= 0 || out_h <= 0) return Fallback(5, "quad outside the viewport");
  // FSR 1 only upscales.
  if (out_w <= src_w && out_h <= src_h) {
    if (!(g_logged_fallbacks & (1u << 6)))
      LOG("movie_filter: %dx%d video on a %dx%d quad is not an upscale", src_w, src_h, out_w, out_h);
    return Fallback(6, "not an upscale");
  }

  if (!EnsureShaders(dev)) {
    g_failed = true;
    return Fallback(7, "disabled: shader setup failed");
  }
  IDirect3DSurface9* rt = nullptr;
  if (FAILED(dev->GetRenderTarget(0, &rt)) || !rt) return Fallback(8, "no render target");
  D3DSURFACE_DESC rd;
  rt->GetDesc(&rd);
  const float sharpness = config::Get().movie_sharpness;
  const bool rcas = sharpness > 0.f;
  if (rcas && !EnsureTarget(dev, out_w, out_h, rd.Format)) {
    rt->Release();
    return Fallback(9, "no offscreen target");
  }

  const uint32_t key = (static_cast<uint32_t>(src_w) * 2654435761u) ^ (static_cast<uint32_t>(out_w) << 16) ^
                       static_cast<uint32_t>(out_h) ^ (transformed ? 0x80000000u : 0u);
  if (key != g_logged_key) {
    g_logged_key = key;
    LOG("movie_filter: FSR 1 %dx%d (texture %ux%u fmt %d, renderer says %dx%d) -> %dx%d at %d,%d; viewport "
        "%lu,%lu %lux%lu; RT %ux%u fmt %d ms %d; %s quad; sharpness %.2f",
        src_w, src_h, fd.Width, fd.Height, static_cast<int>(fd.Format), video_w, video_h, out_w, out_h, px0, py0,
        vp.X, vp.Y, vp.Width, vp.Height, rd.Width, rd.Height, static_cast<int>(rd.Format),
        static_cast<int>(rd.MultiSampleType), transformed ? "transformed" : "pre-transformed", sharpness);
  }

  // Draw everything batched before the movie first, as the stock quad would.
  if (Read<void*>(sprites, kSpritesPending) != nullptr) reinterpret_cast<FlushFn>(kFlush)(sprites, nullptr);

  IDirect3DSurface9* ds = nullptr;
  dev->GetDepthStencilSurface(&ds);  // may be none
  IDirect3DPixelShader9* game_ps = nullptr;
  dev->GetPixelShader(&game_ps);

  g_state->Capture();
  dev->SetRenderState(D3DRS_ZENABLE, FALSE);
  dev->SetRenderState(D3DRS_ZWRITEENABLE, FALSE);
  dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
  dev->SetRenderState(D3DRS_SEPARATEALPHABLENDENABLE, FALSE);
  dev->SetRenderState(D3DRS_ALPHATESTENABLE, FALSE);
  dev->SetRenderState(D3DRS_STENCILENABLE, FALSE);
  dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_NONE);
  dev->SetRenderState(D3DRS_FILLMODE, D3DFILL_SOLID);
  dev->SetRenderState(D3DRS_COLORWRITEENABLE, 0xF);
  dev->SetRenderState(D3DRS_SRGBWRITEENABLE, FALSE);
  dev->SetRenderState(D3DRS_SCISSORTESTENABLE, FALSE);
  dev->SetRenderState(D3DRS_FOGENABLE, FALSE);
  dev->SetRenderState(D3DRS_CLIPPLANEENABLE, 0);
  dev->SetVertexDeclaration(g_decl);
  dev->SetVertexShader(g_vs);

  // EASU: the movie frame -> offscreen target (or the render target).
  Vertex quad[4];
  IDirect3DSurface9* target = nullptr;
  if (rcas && SUCCEEDED(g_target->GetSurfaceLevel(0, &target))) {
    dev->SetRenderTarget(0, target);
    dev->SetDepthStencilSurface(nullptr);
    const D3DVIEWPORT9 tvp = {0, 0, static_cast<DWORD>(out_w), static_cast<DWORD>(out_h), 0.f, 1.f};
    dev->SetViewport(&tvp);
    MakeQuad(quad, edge, static_cast<float>(src_w), static_cast<float>(src_h), static_cast<float>(px0),
             static_cast<float>(py0), static_cast<float>(out_w), static_cast<float>(out_h));
  } else {
    MakeQuad(quad, edge, static_cast<float>(src_w), static_cast<float>(src_h), static_cast<float>(vp.X),
             static_cast<float>(vp.Y), static_cast<float>(vp.Width), static_cast<float>(vp.Height));
  }
  dev->SetTexture(0, frame);
  PointClamp(dev);
  dev->SetPixelShader(g_easu);
  const float easu_c[8] = {static_cast<float>(src_w), static_cast<float>(src_h), static_cast<float>(src_w - 1),
                           static_cast<float>(src_h - 1), uv[0], uv[1], du / src_w, dv / src_h};
  dev->SetPixelShaderConstantF(0, easu_c, 2);
  dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(Vertex));

  // RCAS: offscreen target -> the game's render target, in its viewport.
  if (target) {
    dev->SetRenderTarget(0, rt);
    dev->SetDepthStencilSurface(ds);
    dev->SetViewport(&vp);
    MakeQuad(quad, edge, static_cast<float>(src_w), static_cast<float>(src_h), static_cast<float>(vp.X),
             static_cast<float>(vp.Y), static_cast<float>(vp.Width), static_cast<float>(vp.Height));
    dev->SetTexture(0, g_target);
    PointClamp(dev);
    dev->SetPixelShader(g_rcas);
    const float rcas_c[8] = {1.f / out_w, 1.f / out_h, static_cast<float>(px0), static_cast<float>(py0),
                             (std::min)(sharpness, 1.f), 0.f, 0.f, 0.f};
    dev->SetPixelShaderConstantF(0, rcas_c, 2);
    dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(Vertex));
    target->Release();
  }

  g_state->Apply();
  // Through the vtable again, so the hooks that track the bound pixel shader
  // (post_aa) see the game's, not ours.
  dev->SetPixelShader(game_ps);
  if (game_ps) game_ps->Release();
  if (ds) ds->Release();
  rt->Release();
  return true;
}

// Any aspect ratio (game/aspect.cpp): the movie keeps a centred 16:9 picture, pillarboxed
// on wider screens and letterboxed on taller ones, for both the FSR and the stock path.
// The rect is in render-target pixels, or relative to the screen descriptor's size on
// the transformed path (see DrawFsr), so it is scaled about the centre of that space.
const int* FitMovieRect(const uint8_t* sprites, const int* rect, int out[4]) {
  float fx, fy, w, h;
  game::aspect::MovieFit(&fx, &fy);
  if (!rect || (fx == 1.f && fy == 1.f)) return rect;
  game::aspect::ScreenSize(&w, &h);
  const void* screen = Read<void*>(sprites, kSpritesScreen);
  if (screen && (Read<int>(screen, kScreenOriginX) != 0 || Read<int>(screen, kScreenOriginY) != 0)) {
    w = static_cast<float>(Read<int>(screen, kScreenW));
    h = static_cast<float>(Read<int>(screen, kScreenH));
  }
  if (w <= 0.f || h <= 0.f) return rect;
  for (int k = 0; k < 4; k += 2) {
    out[k] = static_cast<int>(std::lround((rect[k] - w / 2) * fx + w / 2));
    out[k + 1] = static_cast<int>(std::lround((rect[k + 1] - h / 2) * fy + h / 2));
  }
  return out;
}

void __fastcall Hook_Quad(void* sprites, void* edx, const int* rect, const float* uv, uint32_t color, float z) {
  if (video::PrepareQuad(Read<IDirect3DDevice9*>(sprites, kSpritesDevice)) == video::QuadState::kNothing) return;
  int fitted[4];
  rect = FitMovieRect(static_cast<const uint8_t*>(sprites), rect, fitted);
  // The movie quad is always opaque white (FUN_006230e0); anything else goes the stock way.
  if (config::Get().movie_filter == 1 && !g_failed && color == 0xFFFFFFFFu && rect && uv &&
      DrawFsr(static_cast<uint8_t*>(sprites), rect, uv))
    return;
  reinterpret_cast<QuadFn>(kQuad)(sprites, edx, rect, uv, color, z);
}

}  // namespace

void Install() {
  static const uint8_t sig[] = {0xE8};
  const auto rel = static_cast<int32_t>(kQuad - (kQuadCall + 5));
  if (!hooks::Matches(kQuadCall, sig, 1) || *reinterpret_cast<const int32_t*>(kQuadCall + 1) != rel) {
    LOG("movie_filter: call site mismatch, FSR movie upscaling disabled");
    return;
  }
  const auto new_rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Hook_Quad) - (kQuadCall + 5));
  if (hooks::WriteValue(kQuadCall + 1, new_rel)) {
    g_hooked = true;
    LOG("movie_filter: movie quad hooked (filter %u)", config::Get().movie_filter);
  }
}

bool Hooked() { return g_hooked; }

void OnBeforeReset() {
  if (g_target) g_target->Release(), g_target = nullptr;
  if (g_state) g_state->Release(), g_state = nullptr;
  g_target_w = g_target_h = 0;
  video::OnBeforeReset();  // an MP4 movie's textures
}

}  // namespace dw6::gfx::movie_filter
