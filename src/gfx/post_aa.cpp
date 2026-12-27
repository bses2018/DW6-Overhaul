// Post-process anti-aliasing (post_aa setting: 0 off, 1 FXAA, 2 SMAA 1x).
//
// DW6 ends its 3D frame with one of four "final composite" pixel shaders
// (scene, + bloom, + star, + both; the same shaders src/hdr replaces for HDR).
// They draw the scene into the back buffer, and the HUD is drawn on top
// afterwards. Right after that draw, the frame is copied to a texture and
// filtered back into the render target, so the 3D scene is anti-aliased and
// the HUD and text are not:
//  - FXAA: one FXAA-style pass (shaders/post_aa.hlsl).
//  - SMAA: the three SMAA 1x passes (shaders/smaa_passes.hlsl): edges and
//    blend weights into two screen-size targets, then neighbourhood blending
//    into the frame. If its setup fails it falls back to FXAA.
// Both read gamma-encoded values with overrange above 1.0 when the HDR add-on
// has upgraded the render target to floating point.
//
// The composite shaders are recognised at CreatePixelShader by the CRC32 of
// their bytecode, the same hash RenoDX uses for the src/hdr file names.
//
// Only a composite into a target of the back buffer's size is the frame. Some
// battles also run a composite into a quarter-size target (482x272, 960x540,
// 962x542 at 4K, often every few frames) and an older build saw one into the
// 8192x8192 shadow map. Filtering those used to resize the frame copy and both SMAA targets on
// every switch, i.e. release and recreate three 4K render targets, sometimes
// every frame (a hitch each time), and left the real frame without AA because
// the one pass per frame was spent (framerate.md 8.3).
//
// The game creates its shaders anew for every battle and frees them after it, so
// a later shader can get the address of an old composite shader. An address is
// forgotten as soon as another shader is created there (Hook_CreatePixelShader).
// Without that, the pass ran after the draw of some effect in the middle of the
// scene and, with scene_msaa on, the life bars vanished (antialiasing.md 7.8).
#include "gfx/post_aa.h"

#include <windows.h>
#include <d3d9.h>

#include <cstdint>
#include <cstring>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "gfx/aura_glow.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/scene_msaa.h"
#include "gfx/shaders/smaa/AreaTex.h"
#include "gfx/shaders/smaa/SearchTex.h"
#include "post_aa_ps.h"
#include "post_aa_vs.h"
#include "smaa_Blend_ps.h"
#include "smaa_Blend_vs.h"
#include "smaa_Edge_ps.h"
#include "smaa_Edge_vs.h"
#include "smaa_Neighbor_ps.h"
#include "smaa_Neighbor_vs.h"

namespace dw6::gfx::post_aa {
namespace {

constexpr int kDev_DrawPrimitive = 81;
constexpr int kDev_DrawIndexedPrimitive = 82;
constexpr int kDev_DrawPrimitiveUP = 83;
constexpr int kDev_CreatePixelShader = 106;
constexpr int kDev_SetPixelShader = 107;

constexpr uint32_t kCompositeHashes[] = {0xE24E04AC, 0x54C57EB4, 0xF3A84187, 0x4C56B154};

using PFN_DrawPrimitive = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, D3DPRIMITIVETYPE, UINT, UINT);
using PFN_DrawIndexedPrimitive = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, D3DPRIMITIVETYPE, INT, UINT, UINT,
                                                             UINT, UINT);
using PFN_DrawPrimitiveUP = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, D3DPRIMITIVETYPE, UINT, const void*,
                                                        UINT);
using PFN_CreatePixelShader = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, const DWORD*,
                                                          IDirect3DPixelShader9**);
using PFN_SetPixelShader = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, IDirect3DPixelShader9*);
PFN_DrawPrimitive o_DrawPrimitive = nullptr;
PFN_DrawIndexedPrimitive o_DrawIndexedPrimitive = nullptr;
PFN_DrawPrimitiveUP o_DrawPrimitiveUP = nullptr;
PFN_CreatePixelShader o_CreatePixelShader = nullptr;
PFN_SetPixelShader o_SetPixelShader = nullptr;

// Render thread only.
IDirect3DPixelShader9* g_current_ps = nullptr;
bool g_current_is_composite = false;
bool g_done_this_frame = false;
bool g_in_pass = false;
bool g_failed = false;
bool g_smaa_failed = false;

IDirect3DTexture9* g_copy = nullptr;
UINT g_copy_w = 0, g_copy_h = 0;
D3DFORMAT g_copy_fmt = D3DFMT_UNKNOWN;
IDirect3DStateBlock9* g_state = nullptr;
IDirect3DVertexDeclaration9* g_decl = nullptr;
IDirect3DVertexShader9* g_vs = nullptr;
IDirect3DPixelShader9* g_ps = nullptr;
UINT g_bb_w = 0, g_bb_h = 0;  // back buffer size; 0 = query again (after Reset)

// SMAA: two screen-size targets (D3DPOOL_DEFAULT, released on Reset), the two
// lookup tables (also DEFAULT, filled through a SYSTEMMEM copy so this works
// on D3D9Ex too) and three shader pairs (kept across Reset).
IDirect3DTexture9* g_edges = nullptr;
IDirect3DTexture9* g_blend = nullptr;
UINT g_smaa_w = 0, g_smaa_h = 0;
IDirect3DTexture9* g_area = nullptr;
IDirect3DTexture9* g_search = nullptr;
IDirect3DVertexShader9* g_smaa_vs[3] = {};
IDirect3DPixelShader9* g_smaa_ps[3] = {};

uint32_t Crc32(const uint8_t* p, size_t n) {
  static uint32_t table[256] = {};
  if (table[1] == 0) {
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
      table[i] = c;
    }
  }
  uint32_t c = 0xFFFFFFFFu;
  for (size_t i = 0; i < n; ++i) c = table[(c ^ p[i]) & 0xFF] ^ (c >> 8);
  return c ^ 0xFFFFFFFFu;
}

// Byte size of SM2+ shader bytecode (version token .. end token).
size_t ShaderSize(const DWORD* code) {
  const DWORD* p = code + 1;
  for (int guard = 0; guard < 65536; ++guard) {
    const DWORD t = *p;
    if (t == 0x0000FFFF) return static_cast<size_t>(p + 1 - code) * 4;
    if ((t & 0xFFFF) == 0xFFFE) {
      p += 1 + ((t >> 16) & 0x7FFF);  // comment block
    } else {
      p += 1 + ((t >> 24) & 0xF);  // instruction length (SM2+)
    }
  }
  return 0;
}

template <typename T>
void SafeRelease(T*& p) {
  if (p) p->Release(), p = nullptr;
}

void ReleaseResources() {
  SafeRelease(g_copy);
  SafeRelease(g_state);
  SafeRelease(g_edges);
  SafeRelease(g_blend);
  SafeRelease(g_area);
  SafeRelease(g_search);
  g_copy_w = g_copy_h = 0;
  g_smaa_w = g_smaa_h = 0;
  g_bb_w = g_bb_h = 0;
}

// Is `rt` the frame, i.e. about the back buffer's size (a 16:9 viewport inside
// a taller back buffer allowed)? Off-screen composites are left alone.
bool IsFrameTarget(IDirect3DDevice9* dev, const D3DSURFACE_DESC& rt) {
  if (!g_bb_w) {
    IDirect3DSurface9* bb = nullptr;
    if (SUCCEEDED(dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb)) && bb) {
      D3DSURFACE_DESC d;
      if (SUCCEEDED(bb->GetDesc(&d))) {
        g_bb_w = d.Width;
        g_bb_h = d.Height;
      }
      bb->Release();
    }
    if (!g_bb_w) return true;  // unknown: as before
  }
  const bool frame = rt.Width <= g_bb_w && rt.Height <= g_bb_h && rt.Width * 4 >= g_bb_w * 3 &&
                     rt.Height * 4 >= g_bb_h * 3;
  if (!frame) {
    static uint32_t logged[8] = {};
    const uint32_t key = (rt.Width << 16) ^ rt.Height;
    for (uint32_t& k : logged) {
      if (k == key) break;
      if (k == 0) {
        k = key;
        LOG("post_aa: composite into a %ux%u target (back buffer %ux%u) is an off-screen pass - not filtered",
            rt.Width, rt.Height, g_bb_w, g_bb_h);
        break;
      }
    }
  }
  return frame;
}

bool EnsureResources(IDirect3DDevice9* dev, const D3DSURFACE_DESC& rt) {
  if (!g_vs && FAILED(dev->CreateVertexShader(reinterpret_cast<const DWORD*>(kPostAaVS), &g_vs))) return false;
  if (!g_ps && FAILED(o_CreatePixelShader(dev, reinterpret_cast<const DWORD*>(kPostAaPS), &g_ps))) return false;
  if (!g_decl) {
    const D3DVERTEXELEMENT9 elems[] = {
        {0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
        {0, 16, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
        D3DDECL_END()};
    if (FAILED(dev->CreateVertexDeclaration(elems, &g_decl))) return false;
  }
  if (!g_state && FAILED(dev->CreateStateBlock(D3DSBT_ALL, &g_state))) return false;
  if (!g_copy || g_copy_w != rt.Width || g_copy_h != rt.Height || g_copy_fmt != rt.Format) {
    pacing::Scope timed(pacing::kPostAa);
    SafeRelease(g_copy);
    if (FAILED(dev->CreateTexture(rt.Width, rt.Height, 1, D3DUSAGE_RENDERTARGET, rt.Format, D3DPOOL_DEFAULT,
                                  &g_copy, nullptr))) {
      LOG("post_aa: cannot create a %ux%u copy in format %d", rt.Width, rt.Height, static_cast<int>(rt.Format));
      return false;
    }
    g_copy_w = rt.Width;
    g_copy_h = rt.Height;
    g_copy_fmt = rt.Format;
    LOG("post_aa: frame copy %ux%u, format %d", rt.Width, rt.Height, static_cast<int>(rt.Format));
  }
  return true;
}

// A lookup table as a DEFAULT-pool texture. `fmt` first; if the device
// refuses it, A8R8G8B8 with the first channel in RGB and the second in A, which
// the shaders read the same way (.ra for AreaTex, .r for SearchTex).
IDirect3DTexture9* CreateLut(IDirect3DDevice9* dev, UINT w, UINT h, D3DFORMAT fmt, const unsigned char* bytes,
                             int channels) {
  for (D3DFORMAT f : {fmt, D3DFMT_A8R8G8B8}) {
    IDirect3DTexture9* sys = nullptr;
    if (FAILED(dev->CreateTexture(w, h, 1, 0, f, D3DPOOL_SYSTEMMEM, &sys, nullptr))) continue;
    D3DLOCKED_RECT lr;
    if (FAILED(sys->LockRect(0, &lr, nullptr, 0))) {
      sys->Release();
      continue;
    }
    for (UINT y = 0; y < h; ++y) {
      const unsigned char* src = bytes + static_cast<size_t>(y) * w * channels;
      auto* dst = static_cast<unsigned char*>(lr.pBits) + static_cast<size_t>(y) * lr.Pitch;
      if (f == fmt) {
        // A8L8 is little-endian L, A: the R8G8 bytes as stored; L8 is one byte.
        std::memcpy(dst, src, static_cast<size_t>(w) * channels);
      } else {
        for (UINT x = 0; x < w; ++x) {
          const unsigned char a = src[x * channels], b = channels > 1 ? src[x * channels + 1] : a;
          dst[x * 4 + 0] = a;  // B
          dst[x * 4 + 1] = a;  // G
          dst[x * 4 + 2] = a;  // R
          dst[x * 4 + 3] = b;  // A
        }
      }
    }
    sys->UnlockRect(0);
    IDirect3DTexture9* tex = nullptr;
    HRESULT hr = dev->CreateTexture(w, h, 1, 0, f, D3DPOOL_DEFAULT, &tex, nullptr);
    if (SUCCEEDED(hr)) hr = dev->UpdateTexture(sys, tex);
    sys->Release();
    if (SUCCEEDED(hr)) return tex;
    SafeRelease(tex);
  }
  return nullptr;
}

bool EnsureSmaa(IDirect3DDevice9* dev, const D3DSURFACE_DESC& rt) {
  static const DWORD* const kVs[3] = {reinterpret_cast<const DWORD*>(kSmaaEdgeVS),
                                      reinterpret_cast<const DWORD*>(kSmaaBlendVS),
                                      reinterpret_cast<const DWORD*>(kSmaaNeighborVS)};
  static const DWORD* const kPs[3] = {reinterpret_cast<const DWORD*>(kSmaaEdgePS),
                                      reinterpret_cast<const DWORD*>(kSmaaBlendPS),
                                      reinterpret_cast<const DWORD*>(kSmaaNeighborPS)};
  for (int i = 0; i < 3; ++i) {
    if (!g_smaa_vs[i] && FAILED(dev->CreateVertexShader(kVs[i], &g_smaa_vs[i]))) return false;
    if (!g_smaa_ps[i] && FAILED(o_CreatePixelShader(dev, kPs[i], &g_smaa_ps[i]))) return false;
  }
  if (!g_area) g_area = CreateLut(dev, AREATEX_WIDTH, AREATEX_HEIGHT, D3DFMT_A8L8, areaTexBytes, 2);
  if (!g_search) g_search = CreateLut(dev, SEARCHTEX_WIDTH, SEARCHTEX_HEIGHT, D3DFMT_L8, searchTexBytes, 1);
  if (!g_area || !g_search) {
    LOG("post_aa: cannot create the SMAA lookup textures");
    return false;
  }
  if (!g_edges || !g_blend || g_smaa_w != rt.Width || g_smaa_h != rt.Height) {
    pacing::Scope timed(pacing::kPostAa);
    SafeRelease(g_edges);
    SafeRelease(g_blend);
    // 8-bit targets; the HDR add-on may upgrade them to FP16 (screen-shaped),
    // which changes nothing for the passes.
    if (FAILED(dev->CreateTexture(rt.Width, rt.Height, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT,
                                  &g_edges, nullptr)) ||
        FAILED(dev->CreateTexture(rt.Width, rt.Height, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT,
                                  &g_blend, nullptr))) {
      LOG("post_aa: cannot create the SMAA targets (%ux%u)", rt.Width, rt.Height);
      SafeRelease(g_edges);
      SafeRelease(g_blend);
      return false;
    }
    g_smaa_w = rt.Width;
    g_smaa_h = rt.Height;
    LOG("post_aa: SMAA 1x on %ux%u, frame format %d", rt.Width, rt.Height, static_cast<int>(rt.Format));
  }
  return true;
}

bool IsFloatFormat(D3DFORMAT f) {
  return f == D3DFMT_A16B16G16R16F || f == D3DFMT_A32B32G32R32F || f == D3DFMT_G16R16F || f == D3DFMT_R16F;
}

void Sampler(IDirect3DDevice9* dev, DWORD stage, D3DTEXTUREFILTERTYPE filter) {
  // Below the forced-anisotropy hook: SMAA's searches rely on exact bilinear weights.
  SetSamplerStateDirect(dev, stage, D3DSAMP_MINFILTER, filter);
  SetSamplerStateDirect(dev, stage, D3DSAMP_MAGFILTER, filter);
  SetSamplerStateDirect(dev, stage, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
  SetSamplerStateDirect(dev, stage, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
  SetSamplerStateDirect(dev, stage, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
  SetSamplerStateDirect(dev, stage, D3DSAMP_SRGBTEXTURE, FALSE);
  SetSamplerStateDirect(dev, stage, D3DSAMP_MAXMIPLEVEL, 0);
}

// Full-screen pass state shared by FXAA and SMAA. The caller captured g_state.
void SetPassState(IDirect3DDevice9* dev, const D3DSURFACE_DESC& desc) {
  const D3DVIEWPORT9 vp = {0, 0, desc.Width, desc.Height, 0.f, 1.f};
  dev->SetViewport(&vp);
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
  const float w = static_cast<float>(desc.Width), h = static_cast<float>(desc.Height);
  const float vs_c0[4] = {-1.f / w, 1.f / h, 0.f, 0.f};
  dev->SetVertexShaderConstantF(0, vs_c0, 1);
}

void DrawQuad(IDirect3DDevice9* dev) {
  struct V {
    float x, y, z, w, u, v;
  };
  const V quad[4] = {{-1, 1, 0, 1, 0, 0}, {1, 1, 0, 1, 1, 0}, {-1, -1, 0, 1, 0, 1}, {1, -1, 0, 1, 1, 1}};
  g_in_pass = true;
  o_DrawPrimitiveUP(dev, D3DPT_TRIANGLESTRIP, 2, quad, sizeof(V));
  g_in_pass = false;
}

void RunFxaa(IDirect3DDevice9* dev, const D3DSURFACE_DESC& desc) {
  g_state->Capture();
  SetPassState(dev, desc);
  dev->SetTexture(0, g_copy);
  Sampler(dev, 0, D3DTEXF_LINEAR);
  dev->SetVertexShader(g_vs);
  o_SetPixelShader(dev, g_ps);
  const float w = static_cast<float>(desc.Width), h = static_cast<float>(desc.Height);
  const float ps_c[8] = {1.f / w, 1.f / h, IsFloatFormat(desc.Format) ? 1.f : 0.f, 0.75f,  // subpixel amount
                         0.125f, 0.0312f, 0.f, 0.f};                                         // thresholds
  dev->SetPixelShaderConstantF(0, ps_c, 2);
  DrawQuad(dev);
  g_state->Apply();
}

// SMAA 1x into `rt`. g_copy already holds the frame. False if setup failed.
bool RunSmaa(IDirect3DDevice9* dev, IDirect3DSurface9* rt, const D3DSURFACE_DESC& desc) {
  if (!EnsureSmaa(dev, desc)) return false;
  IDirect3DSurface9* edges = nullptr;
  IDirect3DSurface9* blend = nullptr;
  g_edges->GetSurfaceLevel(0, &edges);
  g_blend->GetSurfaceLevel(0, &blend);
  if (!edges || !blend) {
    SafeRelease(edges);
    SafeRelease(blend);
    return false;
  }
  // Render targets and depth are not part of a state block: saved by hand.
  IDirect3DSurface9* depth = nullptr;
  if (FAILED(dev->GetDepthStencilSurface(&depth))) depth = nullptr;

  g_state->Capture();
  SetPassState(dev, desc);
  dev->SetDepthStencilSurface(nullptr);
  const float w = static_cast<float>(desc.Width), h = static_cast<float>(desc.Height);
  const float metrics[4] = {1.f / w, 1.f / h, w, h};
  const float luma_mode[4] = {IsFloatFormat(desc.Format) ? 1.f : 0.f, 0.f, 0.f, 0.f};
  dev->SetVertexShaderConstantF(4, metrics, 1);
  dev->SetPixelShaderConstantF(4, metrics, 1);
  dev->SetPixelShaderConstantF(5, luma_mode, 1);
  for (DWORD s = 0; s < 5; ++s) Sampler(dev, s, s == 3 ? D3DTEXF_POINT : D3DTEXF_LINEAR);
  const D3DVIEWPORT9 vp = {0, 0, desc.Width, desc.Height, 0.f, 1.f};

  // 1. Edges.
  dev->SetRenderTarget(0, edges);
  dev->SetViewport(&vp);  // SetRenderTarget resets it
  dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0, 1.f, 0);
  dev->SetTexture(0, g_copy);
  dev->SetVertexShader(g_smaa_vs[0]);
  o_SetPixelShader(dev, g_smaa_ps[0]);
  DrawQuad(dev);

  // 2. Blending weights.
  dev->SetRenderTarget(0, blend);
  dev->SetViewport(&vp);  // SetRenderTarget resets it
  dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0, 1.f, 0);
  dev->SetTexture(0, nullptr);
  dev->SetTexture(1, g_edges);
  dev->SetTexture(2, g_area);
  dev->SetTexture(3, g_search);
  dev->SetVertexShader(g_smaa_vs[1]);
  o_SetPixelShader(dev, g_smaa_ps[1]);
  DrawQuad(dev);

  // 3. Neighbourhood blending into the frame.
  dev->SetRenderTarget(0, rt);
  dev->SetViewport(&vp);  // SetRenderTarget resets it
  dev->SetTexture(1, nullptr);
  dev->SetTexture(2, nullptr);
  dev->SetTexture(3, nullptr);
  dev->SetTexture(0, g_copy);
  dev->SetTexture(4, g_blend);
  dev->SetVertexShader(g_smaa_vs[2]);
  o_SetPixelShader(dev, g_smaa_ps[2]);
  DrawQuad(dev);
  dev->SetTexture(4, nullptr);

  dev->SetDepthStencilSurface(depth);
  g_state->Apply();  // viewport, textures, samplers, shaders, render states
  SafeRelease(depth);
  edges->Release();
  blend->Release();
  return true;
}

// False when the composite went to an off-screen target (the frame's pass is
// still to come); true once this frame's pass ran or cannot run.
bool RunPass(IDirect3DDevice9* dev) {
  IDirect3DSurface9* rt = nullptr;
  if (FAILED(dev->GetRenderTarget(0, &rt)) || rt == nullptr) return true;
  D3DSURFACE_DESC desc;
  rt->GetDesc(&desc);
  if (!IsFrameTarget(dev, desc)) {
    rt->Release();
    return false;
  }
  if (!EnsureResources(dev, desc)) {
    g_failed = true;
    LOG("post_aa: disabled (setup failed)");
    rt->Release();
    return true;
  }
  IDirect3DSurface9* copy = nullptr;
  g_copy->GetSurfaceLevel(0, &copy);
  const HRESULT hr = dev->StretchRect(rt, nullptr, copy, nullptr, D3DTEXF_NONE);
  copy->Release();
  if (FAILED(hr)) {
    rt->Release();
    return true;
  }
  bool done = false;
  if (config::Get().post_aa == 2 && !g_smaa_failed) {
    done = RunSmaa(dev, rt, desc);
    if (!done) {
      g_smaa_failed = true;
      LOG("post_aa: SMAA setup failed, using FXAA");
    }
  }
  if (!done) RunFxaa(dev, desc);
  rt->Release();
  return true;
}

void AfterDraw(IDirect3DDevice9* dev) {
  if (!g_current_is_composite || g_done_this_frame || g_in_pass || g_failed) return;
  if (config::Get().post_aa == 0) return;
  if (scene_msaa::g_active) return;  // never the composite: that comes after the scene pass, before the icons
  if (RunPass(dev)) g_done_this_frame = true;
}

// The composite shaders by address, the latest 16 (four per battle).
IDirect3DPixelShader9* g_composite[16] = {};
int g_composite_next = 0;

bool IsComposite(IDirect3DPixelShader9* ps) {
  for (IDirect3DPixelShader9* c : g_composite)
    if (c == ps) return true;
  return false;
}

// A new shader at `ps`: whatever was known about that address is over. True if it was a composite shader's.
bool Forget(IDirect3DPixelShader9* ps) {
  bool known = false;
  for (IDirect3DPixelShader9*& c : g_composite)
    if (c == ps) c = nullptr, known = true;
  if (g_current_ps == ps) g_current_ps = nullptr, g_current_is_composite = false;
  return known;
}

HRESULT STDMETHODCALLTYPE Hook_CreatePixelShader(IDirect3DDevice9* dev, const DWORD* code,
                                                 IDirect3DPixelShader9** out) {
  HRESULT hr;
  {
    const pacing::GameScope timed(pacing::kD3dCreate);  // [Debug] frame_stats
    hr = o_CreatePixelShader(dev, code, out);
  }
  if (SUCCEEDED(hr) && code != nullptr && out != nullptr && *out != nullptr) {
    bool reused = Forget(*out);
    const size_t size = ShaderSize(code);
    const uint32_t crc = size ? Crc32(reinterpret_cast<const uint8_t*>(code), size) : 0;
    for (uint32_t h : kCompositeHashes) {
      if (crc == h) {
        g_composite[g_composite_next] = *out;
        g_composite_next = (g_composite_next + 1) % 16;
        LOG("post_aa: composite shader 0x%08X", crc);
        reused = false;
      }
    }
    if (reused) LOG("post_aa: shader 0x%08X has the address of an earlier battle's composite shader", crc);
  }
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_SetPixelShader(IDirect3DDevice9* dev, IDirect3DPixelShader9* ps) {
  if (ps != g_current_ps) {
    g_current_ps = ps;
    g_current_is_composite = ps != nullptr && IsComposite(ps);
  }
  return o_SetPixelShader(dev, ps);
}

HRESULT STDMETHODCALLTYPE Hook_DrawPrimitive(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, UINT start, UINT count) {
  const HRESULT hr = o_DrawPrimitive(dev, type, start, count);
  pacing::OnDraw(count);  // per-frame draw-call and primitive counts ([Debug] frame_stats)
  AfterDraw(dev);
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_DrawIndexedPrimitive(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, INT base,
                                                    UINT min_index, UINT num_vertices, UINT start, UINT count) {
  const HRESULT hr = o_DrawIndexedPrimitive(dev, type, base, min_index, num_vertices, start, count);
  aura_glow::OnDrawIndexed(dev, type, base, min_index, num_vertices, start, count);  // the evolved outfit's outline
  pacing::OnDraw(count);
  AfterDraw(dev);
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_DrawPrimitiveUP(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, UINT count,
                                               const void* data, UINT stride) {
  const HRESULT hr = o_DrawPrimitiveUP(dev, type, count, data, stride);
  pacing::OnDraw(count);
  AfterDraw(dev);
  return hr;
}

}  // namespace

void HookDevice(IDirect3DDevice9* dev) {
  hooks::DetourVtable(dev, kDev_CreatePixelShader, &Hook_CreatePixelShader,
                      reinterpret_cast<void**>(&o_CreatePixelShader), "IDirect3DDevice9::CreatePixelShader");
  hooks::DetourVtable(dev, kDev_SetPixelShader, &Hook_SetPixelShader, reinterpret_cast<void**>(&o_SetPixelShader),
                      "IDirect3DDevice9::SetPixelShader");
  hooks::DetourVtable(dev, kDev_DrawPrimitive, &Hook_DrawPrimitive, reinterpret_cast<void**>(&o_DrawPrimitive),
                      "IDirect3DDevice9::DrawPrimitive");
  hooks::DetourVtable(dev, kDev_DrawIndexedPrimitive, &Hook_DrawIndexedPrimitive,
                      reinterpret_cast<void**>(&o_DrawIndexedPrimitive), "IDirect3DDevice9::DrawIndexedPrimitive");
  hooks::DetourVtable(dev, kDev_DrawPrimitiveUP, &Hook_DrawPrimitiveUP, reinterpret_cast<void**>(&o_DrawPrimitiveUP),
                      "IDirect3DDevice9::DrawPrimitiveUP");
}

void OnBeforeReset() { ReleaseResources(); }

void OnPresent() { g_done_this_frame = false; }

}  // namespace dw6::gfx::post_aa
