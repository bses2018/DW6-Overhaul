// See movie_surface.h.
#include "video/movie_surface.h"

#include <cstring>

#include "core/log.h"
#include "movie_yuv_ps.h"
#include "movie_yuv_vs.h"

namespace dw6::video {
namespace {

template <typename T>
void Drop(T*& p) {
  if (p) p->Release();
  p = nullptr;
}

}  // namespace

bool MovieSurface::Create(IDirect3DDevice9* dev, const MovieInfo& info) {
  Release();
  info_ = info;
  const UINT w = info.width, h = info.height;
  const D3DFORMAT luma = info.ten_bit ? D3DFMT_L16 : D3DFMT_L8;
  const D3DFORMAT chroma = info.ten_bit ? D3DFMT_G16R16 : D3DFMT_A8L8;
  HRESULT hr = dev->CreateTexture(w, h, 1, D3DUSAGE_DYNAMIC, luma, D3DPOOL_DEFAULT, &luma_, nullptr);
  if (SUCCEEDED(hr)) hr = dev->CreateTexture(w / 2, h / 2, 1, D3DUSAGE_DYNAMIC, chroma, D3DPOOL_DEFAULT, &chroma_, nullptr);
  // 10 bits per channel keep the conversion's precision. The HDR add-on also upgrades screen-shaped 8-bit
  // render targets to FP16, which this one has no use for: 66 MB at 4K instead of 33.
  if (SUCCEEDED(hr)) {
    hr = dev->CreateTexture(w, h, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A2R10G10B10, D3DPOOL_DEFAULT, &rgb_, nullptr);
    if (FAILED(hr)) hr = dev->CreateTexture(w, h, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &rgb_, nullptr);
  }
  if (SUCCEEDED(hr)) hr = dev->CreateVertexShader(reinterpret_cast<const DWORD*>(kMovieYuvVS), &vs_);
  if (SUCCEEDED(hr)) hr = dev->CreatePixelShader(reinterpret_cast<const DWORD*>(kMovieYuvPS), &ps_);
  if (SUCCEEDED(hr)) {
    const D3DVERTEXELEMENT9 elems[] = {{0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
                                       {0, 16, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
                                       D3DDECL_END()};
    hr = dev->CreateVertexDeclaration(elems, &decl_);
  }
  if (SUCCEEDED(hr)) hr = dev->CreateStateBlock(D3DSBT_ALL, &state_);
  IDirect3DSurface9* target = nullptr;
  if (SUCCEEDED(hr)) hr = rgb_->GetSurfaceLevel(0, &target);
  if (SUCCEEDED(hr)) hr = dev->ColorFill(target, nullptr, D3DCOLOR_ARGB(255, 0, 0, 0));
  Drop(target);
  if (SUCCEEDED(hr)) return true;
  LOG("movie: cannot create the %ux%u movie textures (%08lX)", w, h, static_cast<unsigned long>(hr));
  Release();
  return false;
}

void MovieSurface::Release() {
  Drop(luma_);
  Drop(chroma_);
  Drop(rgb_);
  Drop(vs_);
  Drop(ps_);
  Drop(decl_);
  Drop(state_);
}

bool MovieSurface::Upload(IDirect3DTexture9* texture, const uint8_t* src, int pitch, int rows) {
  D3DLOCKED_RECT lock;
  if (FAILED(texture->LockRect(0, &lock, nullptr, D3DLOCK_DISCARD))) return false;
  auto* dst = static_cast<uint8_t*>(lock.pBits);
  if (lock.Pitch == pitch) {
    std::memcpy(dst, src, static_cast<size_t>(pitch) * rows);
  } else {
    for (int y = 0; y < rows; ++y) std::memcpy(dst + static_cast<ptrdiff_t>(lock.Pitch) * y, src + static_cast<size_t>(pitch) * y, pitch);
  }
  texture->UnlockRect(0);
  return true;
}

bool MovieSurface::Update(IDirect3DDevice9* dev, const MovieFrame& frame) {
  if (!rgb_) return false;
  if (!Upload(luma_, frame.luma, frame.pitch, info_.height) ||
      !Upload(chroma_, frame.chroma, frame.pitch, info_.height / 2))
    return false;

  IDirect3DSurface9* target = nullptr;
  IDirect3DSurface9* old_target = nullptr;
  IDirect3DSurface9* old_depth = nullptr;
  IDirect3DPixelShader9* old_ps = nullptr;
  if (FAILED(rgb_->GetSurfaceLevel(0, &target))) return false;
  if (FAILED(dev->GetRenderTarget(0, &old_target))) {
    Drop(target);
    return false;
  }
  dev->GetDepthStencilSurface(&old_depth);  // may be none
  dev->GetPixelShader(&old_ps);
  D3DVIEWPORT9 old_viewport;
  dev->GetViewport(&old_viewport);
  state_->Capture();

  // The movie texture may be bound already (the game's sprite batcher did it): unbind it before drawing into it.
  dev->SetTexture(0, luma_);
  dev->SetTexture(1, chroma_);
  dev->SetRenderTarget(0, target);  // also sets the viewport to all of it
  dev->SetDepthStencilSurface(nullptr);
  for (const auto& [state, value] : {std::pair{D3DRS_ZENABLE, 0u}, {D3DRS_ZWRITEENABLE, 0u}, {D3DRS_ALPHABLENDENABLE, 0u},
                                     {D3DRS_SEPARATEALPHABLENDENABLE, 0u}, {D3DRS_ALPHATESTENABLE, 0u},
                                     {D3DRS_STENCILENABLE, 0u}, {D3DRS_CULLMODE, static_cast<unsigned>(D3DCULL_NONE)},
                                     {D3DRS_FILLMODE, static_cast<unsigned>(D3DFILL_SOLID)}, {D3DRS_COLORWRITEENABLE, 0xFu},
                                     {D3DRS_SRGBWRITEENABLE, 0u}, {D3DRS_SCISSORTESTENABLE, 0u}, {D3DRS_FOGENABLE, 0u},
                                     {D3DRS_CLIPPLANEENABLE, 0u}})
    dev->SetRenderState(state, value);
  for (DWORD s = 0; s < 2; ++s) {
    const DWORD filter = s ? D3DTEXF_LINEAR : D3DTEXF_POINT;
    dev->SetSamplerState(s, D3DSAMP_MINFILTER, filter);
    dev->SetSamplerState(s, D3DSAMP_MAGFILTER, filter);
    dev->SetSamplerState(s, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
    dev->SetSamplerState(s, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
    dev->SetSamplerState(s, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
    dev->SetSamplerState(s, D3DSAMP_SRGBTEXTURE, FALSE);
    dev->SetSamplerState(s, D3DSAMP_MAXMIPLEVEL, 0);
  }
  float c[4][4] = {};
  YuvToRgb(info_.matrix, info_.full_range, info_.ten_bit, reinterpret_cast<float(*)[4]>(c));
  c[3][0] = 0.5f / info_.width;
  c[3][1] = info_.ten_bit ? 1.f : 0.f;
  dev->SetVertexDeclaration(decl_);
  dev->SetVertexShader(vs_);
  dev->SetPixelShader(ps_);
  dev->SetPixelShaderConstantF(0, &c[0][0], 4);
  // Half-pixel shift of Direct3D 9, and v upside down: the frame's top row goes to the target's bottom row.
  const float dx = 1.f / info_.width, dy = 1.f / info_.height;
  const float quad[4][6] = {{-1 - dx, 1 + dy, 0, 1, 0, 1},
                            {1 - dx, 1 + dy, 0, 1, 1, 1},
                            {-1 - dx, -1 + dy, 0, 1, 0, 0},
                            {1 - dx, -1 + dy, 0, 1, 1, 0}};
  const HRESULT hr = dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(quad[0]));

  dev->SetRenderTarget(0, old_target);
  dev->SetDepthStencilSurface(old_depth);
  dev->SetViewport(&old_viewport);
  state_->Apply();
  dev->SetPixelShader(old_ps);  // through the vtable, for the hooks that track the bound shader (post_aa)
  Drop(old_ps);
  Drop(old_depth);
  Drop(old_target);
  Drop(target);
  return SUCCEEDED(hr);
}

}  // namespace dw6::video
