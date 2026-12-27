#pragma once
// Scene MSAA, the device side: everything that needs only Direct3D 9, so tests/scene_msaa_test.cpp
// runs the same code without the game. gfx/scene_msaa.cpp decides when a pass starts and ends
// (docs/re/antialiasing.md section 7).
//
// Direct3D 9 has no multisampled textures. During a pass the game's target S (a texture) is replaced
// on the device by a multisampled surface of the same size and format, and the game's depth surface D
// by a multisampled D24S8. The game never learns of it: SetRenderTarget and SetDepthStencilSurface
// are answered as if S and D were bound. At the end the samples are resolved (StretchRect) into the
// surface the device really had bound for S. That is not always S: the HDR add-on redirects
// screen-shaped targets to floating point copies, and only GetRenderTarget names the copy.
//
// Two kinds of pass per view:
//  - the scene: S and D were just cleared, so the pair is cleared the same way;
//  - the overhead icons, drawn after the post effects with a depth test against the scene. D itself
//    only ever holds its clear, so they get the multisampled depth again, over a copy of the frame.
#include <windows.h>
#include <d3d9.h>

#include <cstdarg>
#include <cstdint>
#include <cstdio>

namespace dw6::gfx::msaa {

struct Api {
  // The device's own methods, below any hook that calls back into Core.
  HRESULT(STDMETHODCALLTYPE* SetRenderTarget)(IDirect3DDevice9*, DWORD, IDirect3DSurface9*) = nullptr;
  HRESULT(STDMETHODCALLTYPE* SetDepthStencilSurface)(IDirect3DDevice9*, IDirect3DSurface9*) = nullptr;
  HRESULT(STDMETHODCALLTYPE* StretchRect)(IDirect3DDevice9*, IDirect3DSurface9*, const RECT*, IDirect3DSurface9*,
                                          const RECT*, D3DTEXTUREFILTERTYPE) = nullptr;
  // SetSamplerState below the forced-anisotropy hook.
  long (*SetSampler)(IDirect3DDevice9*, unsigned long, unsigned long, unsigned long) = nullptr;
  const DWORD* vs = nullptr;  // shaders/scene_msaa.hlsl
  const DWORD* ps = nullptr;
  void (*log)(const char* line) = nullptr;
};

// The engine's clear of the scene target (FUN_0040bc20, FUN_0058efb0).
constexpr D3DCOLOR kSceneClear = 0xFF323232;

struct Stats {
  uint32_t scene_passes = 0;     // scene passes that ran multisampled
  uint32_t icon_passes = 0;      // overhead-icon passes
  uint32_t resolves = 0;         // all resolves
  uint32_t mid_resolves = 0;     // of those, forced by a read of S inside a pass
  uint32_t skipped = 0;          // passes left to the game's own targets
  uint32_t borrowed_depth = 0;   // other targets bound with the scene depth, which is empty meanwhile
  uint32_t foreign_depth = 0;    // S used with a depth surface other than D (drawn without depth)
};

class Core {
 public:
  Api api;
  Stats stats;

  bool failed() const { return failed_; }
  const char* fail_reason() const { return reason_; }
  void ClearFailure() { failed_ = false, reason_[0] = 0, skips_ = 0, skip_logged_ = nullptr; }
  bool in_pass() const { return in_pass_; }
  uint32_t samples() const { return ms_ ? samples_ : 0; }
  UINT width() const { return w_; }
  UINT height() const { return h_; }
  D3DFORMAT format() const { return fmt_; }

  // Hooks were just installed: what is bound now. The depth surface and the extra targets are known
  // from here on; target 0 only once the game sets it (the device may name a copy of it).
  void Attach(IDirect3DDevice9* dev) {
    IDirect3DSurface9* s = nullptr;
    if (SUCCEEDED(dev->GetDepthStencilSurface(&s)) && s) req_ds_ = s, s->Release();
    for (DWORD i = 1; i < 4; ++i) {
      s = nullptr;
      if (SUCCEEDED(dev->GetRenderTarget(i, &s)) && s) mrt_ |= 1u << i, s->Release();
    }
  }

  // Everything in D3DPOOL_DEFAULT: before a Reset, and when the setting is turned off.
  void Release() {
    Drop(tex_s_), Drop(tex_r_), Drop(resolve_);
    Drop(ms_), Drop(msd_), Drop(block_);
    in_pass_ = cur_ms_ = depth_valid_ = false;
    w_ = h_ = 0;
  }
  // Also what survives a Reset (tests; the DLL never unloads).
  void Destroy() {
    Release();
    Drop(vs_), Drop(ps_), Drop(decl_);
  }

  void OnFrame() { depth_valid_ = false; }

  void Disable(const char* why) {
    if (failed_) return;
    failed_ = true;
    std::snprintf(reason_, sizeof(reason_), "%s", why);
    Log("off for this session: %s", why);
  }

  // The scene pass. `want` is 2, 4 or 8. False: nothing changed, the game draws as always.
  bool BeginScene(IDirect3DDevice9* dev, uint32_t want, UINT bb_w, UINT bb_h) {
    depth_valid_ = false;
    if (failed_ || in_pass_ || want < 2) return false;
    D3DSURFACE_DESC rd, dd;
    if (!Identify(dev, &rd, &dd)) return false;
    // The view: the back buffer's size, or half of it in split screen. Not a shadow map or a small copy.
    if (bb_w && (rd.Width * 4 < bb_w * 3 || rd.Height * 8 < bb_h * 3 || rd.Width == rd.Height))
      return Undo(), Skip("the scene target is not the size of the screen");
    if (!Ensure(dev, rd, dd, want)) return Undo(), false;
    Enter(dev);

    D3DVIEWPORT9 vp;
    RECT scissor;
    DWORD scissor_on = FALSE;
    dev->GetViewport(&vp);
    dev->GetScissorRect(&scissor);
    dev->GetRenderState(D3DRS_SCISSORTESTENABLE, &scissor_on);
    HRESULT hr = BindMs(dev);
    if (SUCCEEDED(hr)) {
      if (scissor_on) dev->SetRenderState(D3DRS_SCISSORTESTENABLE, FALSE);
      const bool stencil = ds_fmt_ == D3DFMT_D24S8 || ds_fmt_ == D3DFMT_D24FS8 || ds_fmt_ == D3DFMT_D24X4S4 ||
                           ds_fmt_ == D3DFMT_D15S1;
      hr = dev->Clear(0, nullptr, D3DCLEAR_TARGET | D3DCLEAR_ZBUFFER | (stencil ? D3DCLEAR_STENCIL : 0), kSceneClear,
                      1.f, 0);
      if (scissor_on) dev->SetRenderState(D3DRS_SCISSORTESTENABLE, TRUE);
    }
    // First use of a new pair: is it really what is bound (an add-on may put its own copy there, and the
    // resolve would then read an empty surface), and does the resolve work? The frame is still empty.
    if (SUCCEEDED(hr) && !probed_) {
      IDirect3DSurface9* bound = nullptr;
      dev->GetRenderTarget(0, &bound);
      hr = bound == ms_ ? Resolve(dev) : E_UNEXPECTED;
      if (bound) bound->Release();
      probed_ = SUCCEEDED(hr);
    }
    if (FAILED(hr)) {
      Leave(dev);
      dev->SetViewport(&vp);
      dev->SetScissorRect(&scissor);
      Fail("cannot draw into the multisampled target", hr);
      return false;
    }
    dev->SetViewport(&vp);
    dev->SetScissorRect(&scissor);
    ++stats.scene_passes;
    skips_ = 0;
    icons_ = false;
    return true;
  }

  // The icon pass after the scene pass of the same view: the frame as it is now, with the scene's depth.
  bool BeginIcons(IDirect3DDevice9* dev) {
    if (failed_ || in_pass_ || !depth_valid_) return false;
    if (req_ds_ != scene_ds_) return Skip("the overhead icons use another depth surface");
    D3DSURFACE_DESC rd, dd;
    if (!Identify(dev, &rd, &dd)) return false;
    if (rd.Width != w_ || rd.Height != h_ || rd.Format != fmt_)
      return Undo(), Skip("the overhead icons use another kind of target");
    if (!EnsureQuad(dev)) {
      Undo();
      Disable("cannot create the copy shaders");
      return false;
    }
    Enter(dev);
    // Pixel shader set through the device, so the hook in post_aa.cpp stays right about what is bound.
    IDirect3DPixelShader9* old_ps = nullptr;
    dev->GetPixelShader(&old_ps);
    block_->Capture();
    HRESULT hr = BindMs(dev);
    if (SUCCEEDED(hr)) hr = DrawFrame(dev);
    if (FAILED(hr)) Leave(dev);
    block_->Apply();  // viewport, scissor, render states, shaders, textures
    dev->SetPixelShader(old_ps);
    if (old_ps) old_ps->Release();
    if (FAILED(hr)) {
      Fail("cannot copy the frame into the multisampled target", hr);
      return false;
    }
    ++stats.icon_passes;
    icons_ = true;
    return true;
  }

  // End of a pass: resolve, and hand the device back with the game's own surfaces bound.
  void End(IDirect3DDevice9* dev) {
    if (!in_pass_) return;
    NoteForeign();
    const HRESULT hr = Resolve(dev);
    const bool valid = SUCCEEDED(hr) && !icons_;
    if (cur_ms_) {
      D3DVIEWPORT9 vp;
      RECT scissor;
      dev->GetViewport(&vp);
      dev->GetScissorRect(&scissor);
      Leave(dev);
      dev->SetViewport(&vp);
      dev->SetScissorRect(&scissor);
    } else {
      Leave(dev);
    }
    depth_valid_ = valid;
    if (FAILED(hr)) Fail("resolve failed", hr);
  }

  // ---- the game's calls, from the hooks ----
  // Code that notes what is bound and puts it back names the multisampled pair during a pass: that means S and D.
  HRESULT OnSetRenderTarget(IDirect3DDevice9* dev, DWORD index, IDirect3DSurface9* surf) {
    if (in_pass_ && index == 0 && surf && surf == ms_) surf = scene_rt_;
    if (index != 0) {
      if (in_pass_ && surf && cur_ms_) Abort(dev, "a second render target was bound during the scene");
      const HRESULT hr = api.SetRenderTarget(dev, index, surf);
      if (SUCCEEDED(hr) && index < 4) mrt_ = surf ? mrt_ | (1u << index) : mrt_ & ~(1u << index);
      return hr;
    }
    if (!in_pass_) {
      const HRESULT hr = api.SetRenderTarget(dev, 0, surf);
      if (SUCCEEDED(hr)) req_rt_ = surf;
      return hr;
    }
    if (IsScene(surf)) {
      NoteForeign();
      if (!cur_ms_) SetDepth(dev, nullptr);  // never a target and a depth surface of different sample counts
      const HRESULT hr = api.SetRenderTarget(dev, 0, ms_);  // also when bound: it resets the viewport
      if (FAILED(hr)) {
        Abort(dev, "the multisampled target could not be bound again");
        return OnSetRenderTarget(dev, 0, surf);
      }
      req_rt_ = surf;
      cur_ms_ = true;
      SetDepth(dev, MappedDepth());
      foreign_pending_ = req_ds_ && req_ds_ != scene_ds_;
      return hr;
    }
    foreign_pending_ = false;  // depth first, then the target: S never saw that depth surface
    if (cur_ms_) SetDepth(dev, nullptr);
    const HRESULT hr = api.SetRenderTarget(dev, 0, surf);
    if (FAILED(hr)) {
      SetDepth(dev, MappedDepth());
      return hr;
    }
    req_rt_ = surf;
    cur_ms_ = false;
    SetDepth(dev, req_ds_);
    if (req_ds_ && req_ds_ == scene_ds_) ++stats.borrowed_depth;
    return hr;
  }

  HRESULT OnSetDepthStencilSurface(IDirect3DDevice9* dev, IDirect3DSurface9* surf) {
    if (in_pass_ && surf && surf == msd_) surf = scene_ds_;
    if (!in_pass_ || !cur_ms_) {
      const HRESULT hr = api.SetDepthStencilSurface(dev, surf);
      if (SUCCEEDED(hr)) {
        req_ds_ = surf;
        if (in_pass_) cur_ds_ = surf;
      }
      return hr;
    }
    NoteForeign();
    req_ds_ = surf;
    const HRESULT hr = SetDepth(dev, MappedDepth());
    foreign_pending_ = surf && surf != scene_ds_;
    return hr;
  }

  HRESULT OnStretchRect(IDirect3DDevice9* dev, IDirect3DSurface9* src, const RECT* sr, IDirect3DSurface9* dst,
                        const RECT* dr, D3DTEXTUREFILTERTYPE filter) {
    if (in_pass_) {
      if (IsScene(dst)) {
        Abort(dev, "something was copied into the scene target during the scene");
      } else if (IsScene(src)) {
        ++stats.mid_resolves;
        if (FAILED(Resolve(dev))) Abort(dev, "resolve failed");
      }
    }
    return api.StretchRect(dev, src, sr, dst, dr, filter);
  }

  // The game reads the scene texture during the pass (no known case): give it the pixels so far.
  void OnSetTexture(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex) {
    if (!in_pass_ || !tex || (tex != tex_s_ && tex != tex_r_) || own_draw_) return;
    ++stats.mid_resolves;
    if (FAILED(Resolve(dev))) Abort(dev, "resolve failed");
  }

  // The highest of 8, 4, 2 up to `want` that the device takes for both formats; 0 = none.
  static uint32_t Supported(IDirect3DDevice9* dev, D3DFORMAT color, D3DFORMAT depth, uint32_t want) {
    IDirect3D9* d3d = nullptr;
    if (FAILED(dev->GetDirect3D(&d3d)) || !d3d) return 0;
    D3DDEVICE_CREATION_PARAMETERS cp = {};
    dev->GetCreationParameters(&cp);
    uint32_t best = 0;
    for (uint32_t n = 8; n >= 2 && !best; n /= 2) {
      if (n > want) continue;
      const auto type = static_cast<D3DMULTISAMPLE_TYPE>(n);
      // Windowed: the game's device is, and off-screen surfaces do not care.
      if (SUCCEEDED(d3d->CheckDeviceMultiSampleType(cp.AdapterOrdinal, cp.DeviceType, color, TRUE, type, nullptr)) &&
          SUCCEEDED(d3d->CheckDeviceMultiSampleType(cp.AdapterOrdinal, cp.DeviceType, depth, TRUE, type, nullptr)))
        best = n;
    }
    d3d->Release();
    return best;
  }

 private:
  template <typename T>
  static void Drop(T*& p) {
    if (p) p->Release(), p = nullptr;
  }

  void Log(const char* fmt, ...) {
    if (!api.log) return;
    char line[512];
    va_list args;
    va_start(args, fmt);
    std::vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);
    api.log(line);
  }

  void Fail(const char* what, HRESULT hr) {
    char why[160];
    std::snprintf(why, sizeof(why), "%s (%08lX)", what, static_cast<unsigned long>(hr));
    Disable(why);
  }

  // A pass that does not look like the scene is left alone. One can happen around a Reset; if it goes
  // on, the assumption about the frame is wrong.
  bool Skip(const char* why) {
    ++stats.skipped;
    if (skip_logged_ != why) {
      skip_logged_ = why;
      Log("pass left alone: %s", why);
    }
    if (++skips_ >= 120) Disable(why);
    return false;
  }

  bool IsScene(IDirect3DSurface9* s) const { return s && (s == scene_rt_ || s == resolve_); }
  IDirect3DSurface9* MappedDepth() const { return req_ds_ && req_ds_ == scene_ds_ ? msd_ : nullptr; }

  void NoteForeign() {
    if (foreign_pending_) ++stats.foreign_depth;
    foreign_pending_ = false;
  }

  // The surface that is really bound (resolve_), its texture, and the game's depth surface.
  bool Identify(IDirect3DDevice9* dev, D3DSURFACE_DESC* rd, D3DSURFACE_DESC* dd) {
    if (!req_rt_) return Skip("the game's target is not known yet");
    if (!req_ds_) return Skip("no depth surface");
    if (mrt_) return Skip("more than one render target is bound");
    if (FAILED(dev->GetRenderTarget(0, &resolve_)) || !resolve_) return Skip("no render target");
    IDirect3DSurface9* ds = nullptr;
    if (FAILED(dev->GetDepthStencilSurface(&ds)) || !ds) return Undo(), Skip("no depth surface");
    ds->GetDesc(dd);
    ds->Release();
    resolve_->GetDesc(rd);
    if (rd->MultiSampleType != D3DMULTISAMPLE_NONE || dd->MultiSampleType != D3DMULTISAMPLE_NONE)
      return Undo(), Skip("the game's own target is multisampled");
    if (rd->Width != dd->Width || rd->Height != dd->Height)
      return Undo(), Skip("target and depth surface differ in size");
    resolve_->GetContainer(__uuidof(IDirect3DTexture9), reinterpret_cast<void**>(&tex_r_));
    req_rt_->GetContainer(__uuidof(IDirect3DTexture9), reinterpret_cast<void**>(&tex_s_));
    if (!tex_r_) return Undo(), Skip("the target is not a texture");
    return true;
  }
  void Undo() { Drop(tex_s_), Drop(tex_r_), Drop(resolve_); }

  bool Ensure(IDirect3DDevice9* dev, const D3DSURFACE_DESC& rd, const D3DSURFACE_DESC& dd, uint32_t want) {
    if (ms_ && msd_ && w_ == rd.Width && h_ == rd.Height && fmt_ == rd.Format && ds_fmt_ == dd.Format &&
        want_ == want)
      return true;
    Drop(ms_), Drop(msd_);
    w_ = rd.Width, h_ = rd.Height, fmt_ = rd.Format, ds_fmt_ = dd.Format, want_ = want;
    probed_ = false;
    const uint32_t best = Supported(dev, rd.Format, dd.Format, want);
    if (!best) {
      char why[128];
      std::snprintf(why, sizeof(why), "the graphics driver has no MSAA for target format %d with depth format %d",
                    static_cast<int>(rd.Format), static_cast<int>(dd.Format));
      Disable(why);
      return false;
    }
    if (best != want) Log("%ux asked, %ux is the most these formats allow", want, best);
    HRESULT hr = E_FAIL;
    for (uint32_t n = best; n >= 2; n /= 2) {
      const auto type = static_cast<D3DMULTISAMPLE_TYPE>(n);
      hr = dev->CreateRenderTarget(w_, h_, fmt_, type, 0, FALSE, &ms_, nullptr);
      if (SUCCEEDED(hr)) hr = dev->CreateDepthStencilSurface(w_, h_, ds_fmt_, type, 0, FALSE, &msd_, nullptr);
      if (SUCCEEDED(hr)) {
        samples_ = n;
        MEMORYSTATUSEX ms = {sizeof(ms)};
        GlobalMemoryStatusEx(&ms);
        // By the samples: GetAvailableTextureMem counts such a surface as if it had one.
        const uint64_t bytes = static_cast<uint64_t>(w_) * h_ * n * ((fmt_ == D3DFMT_A16B16G16R16F ? 8 : 4) + 4);
        Log("%ux on %ux%u, target format %d, depth format %d, about %llu MB of video memory; free address space %llu MB",
            n, w_, h_, static_cast<int>(fmt_), static_cast<int>(ds_fmt_), bytes >> 20, ms.ullAvailVirtual >> 20);
        return true;
      }
      Drop(ms_), Drop(msd_);
      Log("%ux: cannot create the surfaces (%08lX)", n, static_cast<unsigned long>(hr));
    }
    Fail("cannot create the multisampled surfaces", hr);
    return false;
  }

  void Enter(IDirect3DDevice9* dev) {
    dev->GetRenderState(D3DRS_MULTISAMPLEANTIALIAS, &old_msaa_rs_);
    if (!old_msaa_rs_) dev->SetRenderState(D3DRS_MULTISAMPLEANTIALIAS, TRUE);
    scene_rt_ = req_rt_;
    scene_ds_ = req_ds_;
    cur_ds_ = req_ds_;
    cur_ms_ = false;
    foreign_pending_ = false;
    in_pass_ = true;
  }

  HRESULT BindMs(IDirect3DDevice9* dev) {
    HRESULT hr = SetDepth(dev, nullptr);
    if (SUCCEEDED(hr)) hr = api.SetRenderTarget(dev, 0, ms_);
    if (SUCCEEDED(hr)) {
      cur_ms_ = true;
      hr = SetDepth(dev, msd_);
    }
    return hr;
  }

  HRESULT SetDepth(IDirect3DDevice9* dev, IDirect3DSurface9* s) {
    if (s == cur_ds_) return D3D_OK;
    const HRESULT hr = api.SetDepthStencilSurface(dev, s);
    if (SUCCEEDED(hr)) cur_ds_ = s;
    return hr;
  }

  HRESULT Resolve(IDirect3DDevice9* dev) {
    ++stats.resolves;
    return api.StretchRect(dev, ms_, nullptr, resolve_, nullptr, D3DTEXF_NONE);
  }

  // The device back to what the game asked for. The viewport is the caller's business.
  void Leave(IDirect3DDevice9* dev) {
    if (cur_ms_) {
      SetDepth(dev, nullptr);
      api.SetRenderTarget(dev, 0, req_rt_);
      cur_ms_ = false;
    }
    SetDepth(dev, req_ds_);
    if (!old_msaa_rs_) dev->SetRenderState(D3DRS_MULTISAMPLEANTIALIAS, FALSE);
    in_pass_ = false;
    Undo();
  }

  // Mid-pass: keep what is drawn so far, let the game finish the frame on its own targets (this one
  // frame without the depth drawn so far), and stay off.
  void Abort(IDirect3DDevice9* dev, const char* why) {
    D3DVIEWPORT9 vp;
    dev->GetViewport(&vp);
    Resolve(dev);
    Leave(dev);
    dev->SetViewport(&vp);
    depth_valid_ = false;
    Disable(why);
  }

  bool EnsureQuad(IDirect3DDevice9* dev) {
    if (!vs_ && FAILED(dev->CreateVertexShader(api.vs, &vs_))) return false;
    if (!ps_ && FAILED(dev->CreatePixelShader(api.ps, &ps_))) return false;
    if (!decl_) {
      const D3DVERTEXELEMENT9 elems[] = {
          {0, 0, D3DDECLTYPE_FLOAT4, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_POSITION, 0},
          {0, 16, D3DDECLTYPE_FLOAT2, D3DDECLMETHOD_DEFAULT, D3DDECLUSAGE_TEXCOORD, 0},
          D3DDECL_END()};
      if (FAILED(dev->CreateVertexDeclaration(elems, &decl_))) return false;
    }
    return block_ || SUCCEEDED(dev->CreateStateBlock(D3DSBT_ALL, &block_));
  }

  // resolve_'s texture over the whole multisampled target; depth and stencil untouched.
  HRESULT DrawFrame(IDirect3DDevice9* dev) {
    static const struct { D3DRENDERSTATETYPE rs; DWORD v; } kStates[] = {
        {D3DRS_ZENABLE, FALSE},          {D3DRS_ZWRITEENABLE, FALSE},
        {D3DRS_ALPHABLENDENABLE, FALSE}, {D3DRS_SEPARATEALPHABLENDENABLE, FALSE},
        {D3DRS_ALPHATESTENABLE, FALSE},  {D3DRS_STENCILENABLE, FALSE},
        {D3DRS_CULLMODE, D3DCULL_NONE},  {D3DRS_FILLMODE, D3DFILL_SOLID},
        {D3DRS_COLORWRITEENABLE, 0xF},   {D3DRS_SRGBWRITEENABLE, FALSE},
        {D3DRS_SCISSORTESTENABLE, FALSE},{D3DRS_FOGENABLE, FALSE},
        {D3DRS_CLIPPLANEENABLE, 0},      {D3DRS_MULTISAMPLEMASK, 0xFFFFFFFF}};
    for (const auto& s : kStates) dev->SetRenderState(s.rs, s.v);
    const D3DVIEWPORT9 vp = {0, 0, w_, h_, 0.f, 1.f};
    dev->SetViewport(&vp);
    dev->SetVertexDeclaration(decl_);
    dev->SetVertexShader(vs_);
    dev->SetPixelShader(ps_);
    const float half[4] = {-1.f / static_cast<float>(w_), 1.f / static_cast<float>(h_), 0.f, 0.f};
    dev->SetVertexShaderConstantF(0, half, 1);
    own_draw_ = true;
    dev->SetTexture(0, tex_r_);
    own_draw_ = false;
    api.SetSampler(dev, 0, D3DSAMP_MINFILTER, D3DTEXF_POINT);
    api.SetSampler(dev, 0, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
    api.SetSampler(dev, 0, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
    api.SetSampler(dev, 0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
    api.SetSampler(dev, 0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
    api.SetSampler(dev, 0, D3DSAMP_SRGBTEXTURE, FALSE);
    api.SetSampler(dev, 0, D3DSAMP_MAXMIPLEVEL, 0);
    struct V {
      float x, y, z, w, u, v;
    };
    static const V quad[4] = {{-1, 1, 0, 1, 0, 0}, {1, 1, 0, 1, 1, 0}, {-1, -1, 0, 1, 0, 1}, {1, -1, 0, 1, 1, 1}};
    return dev->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, quad, sizeof(V));
  }

  // What the game last asked for. Compared, and handed back while the game itself holds them.
  IDirect3DSurface9* req_rt_ = nullptr;
  IDirect3DSurface9* req_ds_ = nullptr;
  uint32_t mrt_ = 0;  // bits 1..3: extra targets bound

  IDirect3DSurface9* ms_ = nullptr;   // the multisampled pair
  IDirect3DSurface9* msd_ = nullptr;
  UINT w_ = 0, h_ = 0;
  D3DFORMAT fmt_ = D3DFMT_UNKNOWN, ds_fmt_ = D3DFMT_UNKNOWN;
  uint32_t want_ = 0, samples_ = 0;
  bool probed_ = false;

  // The pass.
  bool in_pass_ = false;
  bool icons_ = false;
  bool cur_ms_ = false;                   // the multisampled target is bound
  IDirect3DSurface9* cur_ds_ = nullptr;   // the depth surface really bound
  IDirect3DSurface9* scene_rt_ = nullptr; // S and D as the game knows them
  IDirect3DSurface9* scene_ds_ = nullptr;
  IDirect3DSurface9* resolve_ = nullptr;  // where S's pixels really are (held during the pass)
  IDirect3DTexture9* tex_s_ = nullptr;    // their textures (held during the pass)
  IDirect3DTexture9* tex_r_ = nullptr;
  DWORD old_msaa_rs_ = TRUE;
  bool foreign_pending_ = false;
  bool own_draw_ = false;
  bool depth_valid_ = false;  // msd_ holds the depth of the scene pass that just ended

  IDirect3DVertexShader9* vs_ = nullptr;
  IDirect3DPixelShader9* ps_ = nullptr;
  IDirect3DVertexDeclaration9* decl_ = nullptr;
  IDirect3DStateBlock9* block_ = nullptr;

  bool failed_ = false;
  char reason_[160] = {};
  int skips_ = 0;
  const char* skip_logged_ = nullptr;
};

}  // namespace dw6::gfx::msaa
