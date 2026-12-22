// Development aids for the D3D9 layer.
//
// 1. Render target log: every distinct render target / depth surface the game
//    creates (size, format, usage) is logged once. This shows which passes run
//    at a fixed size instead of the back buffer's (shadow maps, fog, blur...).
// 2. Back buffer capture: create <game>\dw6ov_shot.txt and the next frame's
//    back buffer is written to <game>\shots\shot_<n>.png at full resolution,
//    before the HDR add-on touches it. Uses the game's own d3dx9_36.dll.
// 3. Texture dump: create <game>\dw6ov_texdump.txt and every texture bound
//    during the next frame is written once to <game>\shots\tex\ as PNG
//    (UI atlases, glyphs, world textures), to find what a screen draws.
#include "gfx/debug_capture.h"

#include <windows.h>
#include <d3d9.h>

#include <atomic>
#include <cstdio>
#include <mutex>
#include <set>
#include <unordered_set>
#include <string>
#include <tuple>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"

namespace dw6::gfx::debug {
namespace {

constexpr int kDev_CreateTexture = 23;
constexpr int kDev_CreateRenderTarget = 28;
constexpr int kDev_CreateDepthStencilSurface = 29;

using PFN_CreateTexture = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, UINT, UINT, UINT, DWORD, D3DFORMAT, D3DPOOL,
                                                      IDirect3DTexture9**, HANDLE*);
using PFN_CreateRenderTarget = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, UINT, UINT, D3DFORMAT,
                                                           D3DMULTISAMPLE_TYPE, DWORD, BOOL, IDirect3DSurface9**,
                                                           HANDLE*);
using PFN_CreateDepthStencilSurface = PFN_CreateRenderTarget;
PFN_CreateTexture o_CreateTexture = nullptr;
PFN_CreateRenderTarget o_CreateRenderTarget = nullptr;
PFN_CreateDepthStencilSurface o_CreateDepthStencilSurface = nullptr;

using PFN_D3DXSaveTextureToFileW = HRESULT(WINAPI*)(LPCWSTR, DWORD, IDirect3DBaseTexture9*, const PALETTEENTRY*);
std::atomic<int> g_dump_frames{0};  // >0 while a texture dump is running
std::unordered_set<IDirect3DBaseTexture9*> g_dumped;
int g_dump_index = 0;

void DumpTexture(DWORD stage, IDirect3DBaseTexture9* tex) {
  if (tex->GetType() != D3DRTYPE_TEXTURE || !g_dumped.insert(tex).second) return;
  static PFN_D3DXSaveTextureToFileW save = [] {
    HMODULE m = LoadLibraryW(L"d3dx9_36.dll");
    return m ? reinterpret_cast<PFN_D3DXSaveTextureToFileW>(GetProcAddress(m, "D3DXSaveTextureToFileW")) : nullptr;
  }();
  if (!save) return;
  D3DSURFACE_DESC d;
  if (FAILED(static_cast<IDirect3DTexture9*>(tex)->GetLevelDesc(0, &d))) return;
  if (d.Usage & (D3DUSAGE_RENDERTARGET | D3DUSAGE_DEPTHSTENCIL)) return;  // render passes, not assets
  const std::wstring dir = config::GameDir() + L"shots\\tex";
  CreateDirectoryW((config::GameDir() + L"shots").c_str(), nullptr);
  CreateDirectoryW(dir.c_str(), nullptr);
  wchar_t path[MAX_PATH];
  swprintf_s(path, L"%s\\t%04d_%ux%u_f%d_s%lu.png", dir.c_str(), g_dump_index++, d.Width, d.Height,
             static_cast<int>(d.Format), stage);
  const HRESULT hr = save(path, 3 /*D3DXIFF_PNG*/, tex, nullptr);
  if (FAILED(hr)) LOG("texdump: %ls failed %08lX", path, hr);
}



std::mutex g_seen_mutex;
std::set<std::tuple<int, UINT, UINT, int, DWORD>> g_seen;

void Note(int kind, UINT w, UINT h, D3DFORMAT fmt, DWORD usage, UINT levels) {
  std::lock_guard lock(g_seen_mutex);
  if (!g_seen.emplace(kind, w, h, static_cast<int>(fmt), usage).second) return;
  static const char* kKinds[] = {"texture", "rendertarget", "depthstencil"};
  // Caller chain inside DW6_WIN.exe, so the code that picked the size can be found.
  void* frames[24];
  const USHORT n = CaptureStackBackTrace(2, 24, frames, nullptr);
  char chain[160] = {};
  size_t len = 0;
  for (USHORT i = 0; i < n && len < sizeof(chain) - 12; ++i) {
    const auto a = reinterpret_cast<uintptr_t>(frames[i]);
    if (a >= 0x400000 && a < 0x800000) len += std::snprintf(chain + len, sizeof(chain) - len, " %06zX", a);
  }
  LOG("rt: %s %ux%u fmt=%d usage=%#lx levels=%u from%s", kKinds[kind], w, h, static_cast<int>(fmt), usage, levels,
      chain);
}

HRESULT STDMETHODCALLTYPE Hook_CreateTexture(IDirect3DDevice9* dev, UINT w, UINT h, UINT levels, DWORD usage,
                                             D3DFORMAT fmt, D3DPOOL pool, IDirect3DTexture9** out, HANDLE* shared) {
  if (usage & (D3DUSAGE_RENDERTARGET | D3DUSAGE_DEPTHSTENCIL)) Note(0, w, h, fmt, usage, levels);
  const pacing::GameScope timed(pacing::kD3dCreate);  // [Debug] frame_stats
  return o_CreateTexture(dev, w, h, levels, usage, fmt, pool, out, shared);
}
HRESULT STDMETHODCALLTYPE Hook_CreateRenderTarget(IDirect3DDevice9* dev, UINT w, UINT h, D3DFORMAT fmt,
                                                  D3DMULTISAMPLE_TYPE ms, DWORD q, BOOL lockable,
                                                  IDirect3DSurface9** out, HANDLE* shared) {
  Note(1, w, h, fmt, ms, 1);
  return o_CreateRenderTarget(dev, w, h, fmt, ms, q, lockable, out, shared);
}
HRESULT STDMETHODCALLTYPE Hook_CreateDepthStencilSurface(IDirect3DDevice9* dev, UINT w, UINT h, D3DFORMAT fmt,
                                                         D3DMULTISAMPLE_TYPE ms, DWORD q, BOOL discard,
                                                         IDirect3DSurface9** out, HANDLE* shared) {
  Note(2, w, h, fmt, ms, 1);
  return o_CreateDepthStencilSurface(dev, w, h, fmt, ms, q, discard, out, shared);
}

using PFN_D3DXSaveSurfaceToFileW = HRESULT(WINAPI*)(LPCWSTR, DWORD, IDirect3DSurface9*, const PALETTEENTRY*,
                                                    const RECT*);

void Capture(IDirect3DDevice9* dev) {
  static PFN_D3DXSaveSurfaceToFileW save = [] {
    HMODULE m = LoadLibraryW(L"d3dx9_36.dll");
    return m ? reinterpret_cast<PFN_D3DXSaveSurfaceToFileW>(GetProcAddress(m, "D3DXSaveSurfaceToFileW")) : nullptr;
  }();
  if (!save) {
    LOG("shot: d3dx9_36 unavailable");
    return;
  }
  IDirect3DSurface9* bb = nullptr;
  if (FAILED(dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb))) return;
  D3DSURFACE_DESC d;
  bb->GetDesc(&d);
  IDirect3DSurface9* sys = nullptr;
  HRESULT hr = dev->CreateOffscreenPlainSurface(d.Width, d.Height, d.Format, D3DPOOL_SYSTEMMEM, &sys, nullptr);
  if (SUCCEEDED(hr)) hr = dev->GetRenderTargetData(bb, sys);
  static int n = 0;
  const std::wstring dir = config::GameDir() + L"shots";
  CreateDirectoryW(dir.c_str(), nullptr);
  wchar_t path[MAX_PATH];
  swprintf_s(path, L"%s\\shot_%03d.png", dir.c_str(), n++);
  if (SUCCEEDED(hr)) hr = save(path, 3 /*D3DXIFF_PNG*/, sys, nullptr, nullptr);
  LOG("shot: %ls %ux%u fmt=%d -> %08lX", path, d.Width, d.Height, static_cast<int>(d.Format), hr);
  if (sys) sys->Release();
  bb->Release();
}

}  // namespace

void HookDevice(IDirect3DDevice9* dev) {
  hooks::DetourVtable(dev, kDev_CreateTexture, &Hook_CreateTexture, reinterpret_cast<void**>(&o_CreateTexture),
                      "IDirect3DDevice9::CreateTexture");
  hooks::DetourVtable(dev, kDev_CreateRenderTarget, &Hook_CreateRenderTarget,
                      reinterpret_cast<void**>(&o_CreateRenderTarget), "IDirect3DDevice9::CreateRenderTarget");
  hooks::DetourVtable(dev, kDev_CreateDepthStencilSurface, &Hook_CreateDepthStencilSurface,
                      reinterpret_cast<void**>(&o_CreateDepthStencilSurface),
                      "IDirect3DDevice9::CreateDepthStencilSurface");
}

void OnSetTexture(DWORD stage, IDirect3DBaseTexture9* tex) {
  if (tex != nullptr && g_dump_frames.load(std::memory_order_relaxed) > 0) DumpTexture(stage, tex);
}

void OnPresent(IDirect3DDevice9* dev) {
  // A dump covers exactly one frame: armed at one Present, ends at the next.
  if (g_dump_frames > 0 && --g_dump_frames == 0) LOG("texdump: %d textures written", g_dump_index);
  static uint32_t frame = 0;
  if (++frame % 15) return;
  static const std::wstring dump_trigger = config::GameDir() + L"dw6ov_texdump.txt";
  if (GetFileAttributesW(dump_trigger.c_str()) != INVALID_FILE_ATTRIBUTES) {
    DeleteFileW(dump_trigger.c_str());
    g_dumped.clear();
    g_dump_index = 0;
    g_dump_frames = 1;
    LOG("texdump: armed");
  }
  static const std::wstring trigger = config::GameDir() + L"dw6ov_shot.txt";
  if (GetFileAttributesW(trigger.c_str()) == INVALID_FILE_ATTRIBUTES) return;
  DeleteFileW(trigger.c_str());
  Capture(dev);
}

}  // namespace dw6::gfx::debug
