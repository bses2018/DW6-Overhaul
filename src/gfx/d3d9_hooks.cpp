// Direct3D 9 layer: presentation (borderless / windowed / exclusive, vsync,
// MSAA level, resolutions beyond the monitor), forced anisotropic filtering and
// a precise frame limiter.
//
// We patch the game's import of Direct3DCreate9, so whatever d3d9.dll Windows
// resolved (system, or ReShade for the RenoDX HDR addon) sits *below* us and
// sees the already-adjusted parameters.
#include "gfx/d3d9_hooks.h"

#include <windows.h>
#include <d3d9.h>
#include <dxgi.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <intrin.h>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/aspect.h"
#include "game/game.h"
#include "gfx/debug_capture.h"
#include "gfx/overlay.h"
#include "gfx/movie_filter.h"
#include "gfx/post_aa.h"
#include "gfx/prompt_glyphs.h"
#include "gfx/aura_glow.h"
#include "gfx/scene_msaa.h"
#include "gfx/texture_replace.h"

namespace dw6::gfx {
namespace {

// ---- vtable slots --------------------------------------------------------
constexpr int kD3D9_CheckDeviceMultiSampleType = 11;
constexpr int kD3D9_CreateDevice = 16;
constexpr int kDev_Reset = 16;
constexpr int kDev_Present = 17;
constexpr int kDev_CreateVertexBuffer = 26;
constexpr int kDev_CreateIndexBuffer = 27;
constexpr int kDev_CreateVertexShader = 91;
constexpr int kBuf_Lock = 11;  // IDirect3DVertexBuffer9 and IDirect3DIndexBuffer9
constexpr int kDev_SetTexture = 65;
constexpr int kDev_SetSamplerState = 69;

using PFN_Direct3DCreate9 = IDirect3D9*(WINAPI*)(UINT);
using PFN_CreateDevice = HRESULT(STDMETHODCALLTYPE*)(IDirect3D9*, UINT, D3DDEVTYPE, HWND, DWORD,
                                                      D3DPRESENT_PARAMETERS*, IDirect3DDevice9**);
using PFN_Reset = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, D3DPRESENT_PARAMETERS*);
using PFN_Present = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, const RECT*, const RECT*, HWND, const RGNDATA*);
using PFN_SetSamplerState = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, DWORD, D3DSAMPLERSTATETYPE, DWORD);
using PFN_SetWindowPos = BOOL(WINAPI*)(HWND, HWND, int, int, int, int, UINT);
using PFN_SetWindowLongA = LONG(WINAPI*)(HWND, int, LONG);
using PFN_CreateWindowExA = HWND(WINAPI*)(DWORD, LPCSTR, LPCSTR, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE,
                                          LPVOID);

PFN_Direct3DCreate9 o_Direct3DCreate9 = nullptr;
PFN_CreateDevice o_CreateDevice = nullptr;
PFN_Reset o_Reset = nullptr;
PFN_Present o_Present = nullptr;
PFN_SetSamplerState o_SetSamplerState = nullptr;
using PFN_SetTexture = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, DWORD, IDirect3DBaseTexture9*);
PFN_SetTexture o_SetTexture = nullptr;
PFN_SetWindowPos o_SetWindowPos = nullptr;
PFN_SetWindowLongA o_SetWindowLongA = nullptr;
PFN_CreateWindowExA o_CreateWindowExA = nullptr;

IDirect3D9* g_d3d = nullptr;
std::atomic<HWND> g_game_hwnd{nullptr};
std::atomic<bool> g_borderless_active{false};

// ---- window management ----------------------------------------------------
RECT MonitorRectFor(HWND hwnd) {
  MONITORINFO mi{sizeof(mi)};
  HMONITOR mon = MonitorFromWindow(hwnd ? hwnd : GetDesktopWindow(), MONITOR_DEFAULTTOPRIMARY);
  GetMonitorInfoW(mon, &mi);
  return mi.rcMonitor;
}

// Back buffer of the last CreateDevice / Reset. A borderless window keeps that shape,
// centred on the monitor (as DW6_ARFix's FillScreen does), so a mode of another aspect
// ratio than the monitor (e.g. 21:9 on a 16:9 screen) is not stretched.
std::atomic<UINT> g_bb_w{0}, g_bb_h{0};

RECT BorderlessRectFor(HWND hwnd) {
  RECT r = MonitorRectFor(hwnd);
  const UINT bw = g_bb_w, bh = g_bb_h;
  const int mw = r.right - r.left, mh = r.bottom - r.top;
  if (!bw || !bh || mw <= 0 || mh <= 0) return r;
  const double scale = (std::min)(static_cast<double>(mw) / bw, static_cast<double>(mh) / bh);
  const int w = static_cast<int>(std::lround(bw * scale)), h = static_cast<int>(std::lround(bh * scale));
  if (std::abs(w - mw) <= 2 && std::abs(h - mh) <= 2) return r;  // same shape: the whole monitor
  r.left += (mw - w) / 2;
  r.top += (mh - h) / 2;
  r.right = r.left + w;
  r.bottom = r.top + h;
  return r;
}

void MakeBorderless(HWND hwnd) {
  if (!hwnd) return;
  RECT r = BorderlessRectFor(hwnd);
  LONG style = GetWindowLongA(hwnd, GWL_STYLE);
  style = (style & ~(WS_OVERLAPPEDWINDOW | WS_BORDER | WS_DLGFRAME)) | WS_POPUP | WS_VISIBLE;
  o_SetWindowLongA ? o_SetWindowLongA(hwnd, GWL_STYLE, style) : SetWindowLongA(hwnd, GWL_STYLE, style);
  LONG ex = GetWindowLongA(hwnd, GWL_EXSTYLE) & ~(WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_DLGMODALFRAME);
  (o_SetWindowLongA ? o_SetWindowLongA : SetWindowLongA)(hwnd, GWL_EXSTYLE, ex);
  (o_SetWindowPos ? o_SetWindowPos : SetWindowPos)(hwnd, HWND_TOP, r.left, r.top, r.right - r.left,
                                                   r.bottom - r.top, SWP_FRAMECHANGED | SWP_SHOWWINDOW);
}

BOOL WINAPI Hook_SetWindowPos(HWND hwnd, HWND after, int x, int y, int cx, int cy, UINT flags) {
  if (g_borderless_active && hwnd == g_game_hwnd) {
    RECT r = BorderlessRectFor(hwnd);
    x = r.left;
    y = r.top;
    cx = r.right - r.left;
    cy = r.bottom - r.top;
    flags &= ~(SWP_NOMOVE | SWP_NOSIZE);
  }
  return o_SetWindowPos(hwnd, after, x, y, cx, cy, flags);
}

LONG WINAPI Hook_SetWindowLongA(HWND hwnd, int index, LONG value) {
  if (g_borderless_active && hwnd == g_game_hwnd && index == GWL_STYLE)
    value = (value & ~(WS_OVERLAPPEDWINDOW | WS_BORDER | WS_DLGFRAME)) | WS_POPUP;
  return o_SetWindowLongA(hwnd, index, value);
}

HWND WINAPI Hook_CreateWindowExA(DWORD ex, LPCSTR cls, LPCSTR name, DWORD style, int x, int y, int w, int h,
                                 HWND parent, HMENU menu, HINSTANCE inst, LPVOID param) {
  HWND hwnd = o_CreateWindowExA(ex, cls, name, style, x, y, w, h, parent, menu, inst, param);
  if (hwnd && !parent && !g_game_hwnd) {
    g_game_hwnd = hwnd;
    LOG("d3d9: game window %p (%dx%d)", hwnd, w, h);
  }
  return hwnd;
}

// ---- presentation parameters ------------------------------------------------
bool AdapterHasMode(IDirect3D9* d3d, UINT adapter, UINT w, UINT h, UINT* best_hz) {
  UINT n = d3d->GetAdapterModeCount(adapter, D3DFMT_X8R8G8B8);
  bool found = false;
  *best_hz = 0;
  for (UINT i = 0; i < n; ++i) {
    D3DDISPLAYMODE m;
    if (SUCCEEDED(d3d->EnumAdapterModes(adapter, D3DFMT_X8R8G8B8, i, &m)) && m.Width == w && m.Height == h) {
      found = true;
      if (m.RefreshRate > *best_hz) *best_hz = m.RefreshRate;
    }
  }
  return found;
}

void AdjustPresentParams(IDirect3D9* d3d, UINT adapter, HWND hwnd, D3DPRESENT_PARAMETERS* pp) {
  const DW6OV_Settings& s = config::Get();
  const UINT w = pp->BackBufferWidth, h = pp->BackBufferHeight;
  LOG("d3d9: game requested %ux%u fmt=%d count=%u msaa=%d swap=%d windowed=%d depth=%d/%d flags=%#lx hz=%u "
      "interval=%#x",
      w, h, pp->BackBufferFormat, pp->BackBufferCount, pp->MultiSampleType, pp->SwapEffect, pp->Windowed,
      pp->EnableAutoDepthStencil, pp->AutoDepthStencilFormat, pp->Flags, pp->FullScreen_RefreshRateInHz,
      pp->PresentationInterval);
  if (!g_game_hwnd && (pp->hDeviceWindow || hwnd)) g_game_hwnd = pp->hDeviceWindow ? pp->hDeviceWindow : hwnd;
  g_bb_w = w;
  g_bb_h = h;

  uint32_t mode = s.window_mode;
  UINT hz = 0;
  const bool hdr_addon = HdrAddonInstalled();
  if (mode == DW6OV_WINDOW_FULLSCREEN && hdr_addon) {
    LOG("d3d9: HDR addon installed, using borderless instead of exclusive fullscreen");
    mode = DW6OV_WINDOW_BORDERLESS;
  }
  if (mode == DW6OV_WINDOW_FULLSCREEN && !AdapterHasMode(d3d, adapter, w, h, &hz)) {
    LOG("d3d9: %ux%u is not a native display mode, using borderless + scaling", w, h);
    mode = DW6OV_WINDOW_BORDERLESS;
  }

  if (mode == DW6OV_WINDOW_FULLSCREEN) {
    pp->Windowed = FALSE;
    pp->FullScreen_RefreshRateInHz = s.refresh_hz ? s.refresh_hz : hz;
    g_borderless_active = false;
  } else {
    pp->Windowed = TRUE;
    pp->FullScreen_RefreshRateInHz = 0;
    g_borderless_active = (mode == DW6OV_WINDOW_BORDERLESS);
    if (g_borderless_active) MakeBorderless(g_game_hwnd);
  }

  pp->PresentationInterval = s.vsync ? D3DPRESENT_INTERVAL_ONE : D3DPRESENT_INTERVAL_IMMEDIATE;

  // MSAA: the game's own anti-aliasing toggle decides on/off; our setting picks
  // the sample count (the game only knows 4x). Left alone under the HDR addon,
  // whose FP16 backbuffer clone is unproven beyond the game's own 4x.
  // Note (docs/re/antialiasing.md): this only multisamples the back buffer. With
  // LIGHTING on, the 3D scene is drawn into non-multisampled texture targets, and
  // the game's AA option is greyed out on GeForce and in window mode anyway.
  if (pp->MultiSampleType != D3DMULTISAMPLE_NONE && s.msaa >= 2 && !hdr_addon) {
    auto want = static_cast<D3DMULTISAMPLE_TYPE>(s.msaa);
    DWORD q = 0;
    if (SUCCEEDED(d3d->CheckDeviceMultiSampleType(adapter, D3DDEVTYPE_HAL, pp->BackBufferFormat, pp->Windowed, want,
                                                  &q))) {
      pp->MultiSampleType = want;
      pp->MultiSampleQuality = 0;
      pp->SwapEffect = D3DSWAPEFFECT_DISCARD;
    }
  }
  LOG("d3d9: present %ux%u windowed=%d borderless=%d hz=%u interval=%#x msaa=%d", pp->BackBufferWidth,
      pp->BackBufferHeight, pp->Windowed, g_borderless_active.load(), pp->FullScreen_RefreshRateInHz,
      pp->PresentationInterval, pp->MultiSampleType);
}

// ---- frame limiter -----------------------------------------------------------
class FrameLimiter {
 public:
  void Wait(uint32_t fps) {
    if (!fps) {
      last_ = 0;
      return;
    }
    if (!freq_) {
      LARGE_INTEGER f;
      QueryPerformanceFrequency(&f);
      freq_ = f.QuadPart;
      timer_ = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
    }
    const int64_t period = freq_ / fps;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    if (last_) {
      int64_t target = last_ + period;
      int64_t remaining = target - now.QuadPart;
      // Sleep on the high-resolution timer until ~1 ms before the deadline, then spin.
      if (timer_ && remaining > freq_ / 1000) {
        LARGE_INTEGER due;
        due.QuadPart = -((remaining - freq_ / 1000) * 10000000LL / freq_);
        SetWaitableTimerEx(timer_, &due, 0, nullptr, nullptr, nullptr, 0);
        WaitForSingleObject(timer_, INFINITE);
      }
      do {
        YieldProcessor();
        QueryPerformanceCounter(&now);
      } while (now.QuadPart < target);
      // Don't accumulate debt after a long frame (loading screens).
      last_ = (now.QuadPart - target > period) ? now.QuadPart : target;
    } else {
      last_ = now.QuadPart;
    }
  }

 private:
  int64_t freq_ = 0, last_ = 0;
  HANDLE timer_ = nullptr;
};
FrameLimiter g_limiter;

// ---- device hooks --------------------------------------------------------------
HRESULT STDMETHODCALLTYPE Hook_SetSamplerState(IDirect3DDevice9* dev, DWORD sampler, D3DSAMPLERSTATETYPE type,
                                               DWORD value) {
  const uint32_t af = config::Get().anisotropy;
  if (af >= 2 && sampler < 16) {
    if (type == D3DSAMP_MAXANISOTROPY) {
      value = af;
    } else if (type == D3DSAMP_MINFILTER && (value == D3DTEXF_LINEAR || value == D3DTEXF_ANISOTROPIC)) {
      o_SetSamplerState(dev, sampler, D3DSAMP_MAXANISOTROPY, af);
      value = D3DTEXF_ANISOTROPIC;
    }
  }
  return o_SetSamplerState(dev, sampler, type, value);
}

HRESULT STDMETHODCALLTYPE Hook_SetTexture(IDirect3DDevice9* dev, DWORD stage, IDirect3DBaseTexture9* tex) {
  if (tex != nullptr) {
    prompts::OnSetTexture(tex);
    debug::OnSetTexture(stage, tex);
    scene_msaa::OnSetTexture(dev, tex);
    tex = texreplace::OnSetTexture(dev, tex);  // after the observers: they keep seeing the game's texture
  }
  return o_SetTexture(dev, stage, tex);
}

// ---- GPU side of a frame, and the D3D9 -> D3D11 handoff of the HDR add-on (framerate.md 10) ----
// The frame-time log only sees the CPU. Here, with frame_stats >= 1:
//  - two TIMESTAMP queries per frame (Present-hook entry, just before Present), read back kGpuRing
//    frames later without a flush: when the GPU reached the end of each frame;
//  - one EVENT query per frame, issued just before Present and polled twice: had the GPU finished
//    the D3D9 frame when the add-on's D3D11 device was about to copy it, and when Present returned.
// The add-on's device proxy hands the frame over without synchronisation: StretchRect into a
// shared texture, a flush, then the D3D11 device copies that texture and presents. If the D3D11
// copy runs on the GPU before the D3D9 frame is finished, it shows the previous frame again.
// [Display] hdr_sync_handoff (ini only, default 1 since 2026-12-23): 1 = wait (bounded) for the GPU to finish the
// D3D9 frame at the D3D11 present event, before the copy; 2 = also flush the D3D9 queue when the
// update ends, so most of the frame is done on the GPU during the limiter's wait (needs
// frame_stats >= 1, which provides that call).
namespace gpu {
constexpr int kRing = 4;
constexpr double kSyncTimeoutMs = 100.0;
constexpr int kMaxTimeouts = 30;  // consecutive: then the wait is switched off for the session

struct Slot {
  IDirect3DQuery9* t_entry;
  IDirect3DQuery9* t_end;
  int64_t qpc_end;
  bool issued;
};

IDirect3DDevice9* dev = nullptr;  // the device the queries belong to (not owned)
int state = 0;                    // 0 not created, 1 created, -1 no EVENT queries on this device
bool have_ts = false;
double ts_to_ms = 0;
Slot ring[kRing] = {};
IDirect3DQuery9* e_end = nullptr;    // this frame's end
IDirect3DQuery9* e_sync = nullptr;   // hdr_sync_handoff's wait
IDirect3DQuery9* e_flush = nullptr;  // hdr_sync_handoff=2's flush
bool e_end_issued = false;
uint32_t frame = 0;
UINT64 prev_end = 0;
bool prev_valid = false;
bool in_present = false;
DWORD tid = 0;
int sync = -1;  // the setting; -1 = not read yet
int timeouts = 0;
int said = 0;
int64_t freq = 0;

double Ms(int64_t ticks) { return 1000.0 * static_cast<double>(ticks) / static_cast<double>(freq); }

void Release() {
  for (Slot& s : ring) {
    if (s.t_entry) s.t_entry->Release();
    if (s.t_end) s.t_end->Release();
    s = Slot{};
  }
  for (IDirect3DQuery9** q : {&e_end, &e_sync, &e_flush}) {
    if (*q) (*q)->Release();
    *q = nullptr;
  }
  e_end_issued = prev_valid = have_ts = false;
  state = 0;
  dev = nullptr;
}

bool Pending(IDirect3DQuery9* q, DWORD flags) {
  BOOL done = FALSE;
  return q->GetData(&done, sizeof(done), flags) == S_FALSE;
}

void Create(IDirect3DDevice9* d) {
  if (state != 0 && dev != d) Release();  // another device: the old queries keep the old one alive
  if (state != 0) return;
  dev = d;
  const bool stats = pacing::Level() != 0;
  if (!stats && sync <= 0) {
    state = 1;
    return;
  }
  if (FAILED(d->CreateQuery(D3DQUERYTYPE_EVENT, &e_sync)) || FAILED(d->CreateQuery(D3DQUERYTYPE_EVENT, &e_flush)) ||
      (stats && FAILED(d->CreateQuery(D3DQUERYTYPE_EVENT, &e_end)))) {
    Release();
    dev = d;
    state = -1;
    if (said++ < 3) LOG("d3d9: gpu timing: EVENT queries not available; no GPU lines, hdr_sync_handoff does nothing");
    return;
  }
  state = 1;
  if (!stats) return;
  // Timestamps: optional (the driver decides).
  UINT64 hz = 0;
  IDirect3DQuery9* fq = nullptr;
  const HRESULT hr_ts = d->CreateQuery(D3DQUERYTYPE_TIMESTAMP, nullptr);
  const HRESULT hr_fq = d->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &fq);
  if (SUCCEEDED(hr_ts) && SUCCEEDED(hr_fq) && fq != nullptr) {
    fq->Issue(D3DISSUE_END);
    const int64_t t0 = pacing::Now();
    while (fq->GetData(&hz, sizeof(hz), D3DGETDATA_FLUSH) == S_FALSE && Ms(pacing::Now() - t0) < 50.0) Sleep(0);
  }
  if (fq) fq->Release();
  if (hz != 0) {
    have_ts = true;
    for (Slot& s : ring)
      have_ts = have_ts && SUCCEEDED(d->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &s.t_entry)) &&
                SUCCEEDED(d->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &s.t_end));
    ts_to_ms = 1000.0 / static_cast<double>(hz);
  }
  if (said++ < 3)
    LOG("d3d9: gpu timing: EVENT queries ok; TIMESTAMP queries %s (CreateQuery %08lX, frequency query %08lX, %llu "
        "ticks/s); read back %d frames later",
        have_ts ? "ok" : "NOT available, the gpu line will have no timestamps", hr_ts, hr_fq,
        static_cast<unsigned long long>(hz), kRing);
}

// Present-hook entry: read back the frame that used this ring slot, mark the start of our passes.
void FrameBegin(IDirect3DDevice9* d) {
  if (sync < 0) {
    const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
    sync = static_cast<int>(GetPrivateProfileIntW(L"Display", L"hdr_sync_handoff", 1, ini.c_str()));
    if (sync < 0 || sync > 2) sync = 1;
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    freq = f.QuadPart ? f.QuadPart : 1;
    LOG("d3d9: hdr_sync_handoff=%d ([Display]; 1 = the HDR add-on's D3D11 copy waits for the GPU to finish the "
        "D3D9 frame, 2 = and the D3D9 queue is flushed when the update ends)",
        sync);
  }
  tid = GetCurrentThreadId();
  Create(d);
  if (state != 1 || !have_ts) return;
  Slot& s = ring[frame % kRing];
  if (s.issued) {
    UINT64 a = 0, b = 0;
    const HRESULT ha = s.t_entry->GetData(&a, sizeof(a), 0), hb = s.t_end->GetData(&b, sizeof(b), 0);
    if (ha == S_OK && hb == S_OK) {
      const double interval = prev_valid && b >= prev_end ? static_cast<double>(b - prev_end) * ts_to_ms : -1.0;
      const double post = b >= a ? static_cast<double>(b - a) * ts_to_ms : -1.0;
      pacing::OnGpuTimes(interval, post, static_cast<double>(b) * ts_to_ms - Ms(s.qpc_end));
      prev_end = b;
      prev_valid = true;
    } else {
      pacing::OnGpuMiss();
      prev_valid = false;
    }
    s.issued = false;
  }
  s.t_entry->Issue(D3DISSUE_END);
}

// Just before Present: the end of the D3D9 frame (the game's draws and ours).
void FrameEnd() {
  in_present = true;
  if (state != 1) return;
  if (have_ts) {
    Slot& s = ring[frame % kRing];
    s.t_end->Issue(D3DISSUE_END);
    s.qpc_end = pacing::Now();
    s.issued = true;
  }
  ++frame;
  if (e_end) {
    e_end->Issue(D3DISSUE_END);
    e_end_issued = true;
  }
}

// The add-on's D3D11 present event, raised inside the D3D9 Present: the frame has been copied to
// the shared texture and flushed; the proxy's handler, which runs after the add-on's (registered
// first), is about to copy that texture on the D3D11 device.
void AtHandoff() {
  if (!in_present || state != 1 || GetCurrentThreadId() != tid) return;
  const bool pending = e_end_issued && Pending(e_end, 0);
  double waited = -1.0;
  bool timed_out = false;
  if (sync > 0 && e_sync != nullptr) {
    pacing::Scope timed(pacing::kGpuSync);
    const int64_t t0 = pacing::Now();
    e_sync->Issue(D3DISSUE_END);  // after the proxy's StretchRect: covers it too
    BOOL done = FALSE;
    while (e_sync->GetData(&done, sizeof(done), D3DGETDATA_FLUSH) == S_FALSE) {
      if (Ms(pacing::Now() - t0) > kSyncTimeoutMs) {
        timed_out = true;
        break;
      }
      YieldProcessor();
    }
    waited = Ms(pacing::Now() - t0);
    timeouts = timed_out ? timeouts + 1 : 0;
    if (timeouts >= kMaxTimeouts) {
      sync = 0;
      LOG("d3d9: hdr_sync_handoff: the GPU did not finish within %.0f ms in %d frames running, switched off",
          kSyncTimeoutMs, kMaxTimeouts);
    }
  }
  pacing::OnGpuHandoff(pending, waited, timed_out);
}

void AfterPresent() {
  in_present = false;
  if (state == 1 && e_end_issued) pacing::OnGpuAfterPresent(Pending(e_end, 0));
  e_end_issued = false;
}

// The update is done and the limiter's wait follows (pacing::Mark): with hdr_sync_handoff=2,
// submit what the frame has queued so the GPU works on it during that wait.
void UpdateDone() {
  if (sync != 2 || state != 1 || e_flush == nullptr || GetCurrentThreadId() != tid) return;
  e_flush->Issue(D3DISSUE_END);
  Pending(e_flush, D3DGETDATA_FLUSH);
}
}  // namespace gpu

HRESULT STDMETHODCALLTYPE Hook_Present(IDirect3DDevice9* dev, const RECT* src, const RECT* dst, HWND wnd,
                                       const RGNDATA* dirty) {
  pacing::OnPresent();  // closes the frame that ends here ([Debug] frame_stats)
  gpu::FrameBegin(dev);
  {
    pacing::Scope timed(pacing::kHookWork);  // our own work between the limiter and the real Present
    post_aa::OnPresent();
    scene_msaa::OnPresent(dev);
    aura_glow::OnPresent(dev);
    texreplace::OnPresent(dev);
    debug::OnPresent(dev);
    prompts::OnPresent(g_game_hwnd);
    game::ChallengesFrame(game::BattleScreenState(nullptr));
    overlay::OnPresent(dev, g_game_hwnd);
  }
  gpu::FrameEnd();
  // Timing breakdown while the frame-rate experiment runs (dev aid).
  static LARGE_INTEGER freq, t_prev, t_sum_present, t_sum_frame;
  static int n = 0;
  LARGE_INTEGER t0, t1;
  QueryPerformanceCounter(&t0);
  HRESULT hr;
  {
    pacing::Scope timed(pacing::kPresent);
    hr = o_Present(dev, src, dst, wnd, dirty);
  }
  gpu::AfterPresent();
  QueryPerformanceCounter(&t1);
  uint32_t fps = config::Get().fps_limit;
  game::HighRefreshPacing(&fps);  // live battle with high_refresh on: its cap replaces fps_limit (framerate.md 11)
  if (fps) {
    pacing::Scope timed(pacing::kFpsLimit);
    g_limiter.Wait(fps);
  } else {
    g_limiter.Wait(0);
  }
  pacing::Mark(pacing::kPhPump);  // Present is done: the message pump follows
  if (config::Get().frame_decouple) {
    if (!freq.QuadPart) QueryPerformanceFrequency(&freq);
    if (t_prev.QuadPart) {
      t_sum_present.QuadPart += t1.QuadPart - t0.QuadPart;
      t_sum_frame.QuadPart += t0.QuadPart - t_prev.QuadPart;
      if (++n == 300) {
        LOG("d3d9: avg frame %.2f ms, of which Present %.2f ms", 1000.0 * t_sum_frame.QuadPart / n / freq.QuadPart,
            1000.0 * t_sum_present.QuadPart / n / freq.QuadPart);
        n = 0;
        t_sum_present.QuadPart = t_sum_frame.QuadPart = 0;
      }
    }
    t_prev = t0;
  }
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_Reset(IDirect3DDevice9* dev, D3DPRESENT_PARAMETERS* pp) {
  if (pp && g_d3d) AdjustPresentParams(g_d3d, D3DADAPTER_DEFAULT, pp->hDeviceWindow, pp);
  gpu::Release();  // queries are recreated at the next Present
  overlay::OnBeforeReset();
  post_aa::OnBeforeReset();
  scene_msaa::OnBeforeReset();
  aura_glow::OnBeforeReset();
  movie_filter::OnBeforeReset();
  texreplace::OnBeforeReset();
  HRESULT hr = o_Reset(dev, pp);
  LOG("d3d9: Reset -> %08lX", hr);
  if (SUCCEEDED(hr) && pp) game::aspect::OnBackBuffer(pp->BackBufferWidth, pp->BackBufferHeight);
  if (SUCCEEDED(hr)) overlay::OnAfterReset(dev);
  return hr;
}

// ---- frame-time diagnostic: resource creation and buffer locks (framerate.md 9.2) ----
// Timed, never changed. CreateTexture and CreatePixelShader are timed in the hooks that
// already own those slots (debug_capture.cpp, post_aa.cpp).
using PFN_CreateVertexBuffer = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, UINT, DWORD, DWORD, D3DPOOL,
                                                            IDirect3DVertexBuffer9**, HANDLE*);
using PFN_CreateIndexBuffer = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, UINT, DWORD, D3DFORMAT, D3DPOOL,
                                                           IDirect3DIndexBuffer9**, HANDLE*);
using PFN_CreateVertexShader = HRESULT(STDMETHODCALLTYPE*)(IDirect3DDevice9*, const DWORD*, IDirect3DVertexShader9**);
using PFN_BufferLock = HRESULT(STDMETHODCALLTYPE*)(void*, UINT, UINT, void**, DWORD);
PFN_CreateVertexBuffer o_CreateVertexBuffer = nullptr;
PFN_CreateIndexBuffer o_CreateIndexBuffer = nullptr;
PFN_CreateVertexShader o_CreateVertexShader = nullptr;

// Vertex and index buffers, and possibly their dynamic and managed kinds, have their own Lock
// implementations: each one seen at a creation is detoured, up to kMaxLockImpl.
constexpr int kMaxLockImpl = 6;
void* g_lock_impl[kMaxLockImpl] = {};
PFN_BufferLock o_lock[kMaxLockImpl] = {};
int g_lock_impls = 0;

// ---- fast buffer locks ([Display] fast_buffer_locks, live, on by default; docs/re/sm5mod_review.md section 2) ----
// Battle A/B 2026-12-23 (same save, 4K 116 fps cap): lock wait 2.5-2.9 -> 0.03-0.04 ms per frame, busy time
// p50 6.6-7.5 -> 2.9-4.6 ms, p99 9.5-10.9 -> 5.7-8.0 ms; ~60k locks changed per 10 s, none below the last
// append, no visible artefacts.
// Three of the game's lock sites lock a D3DUSAGE_DYNAMIC buffer with flags 0, so the driver waits
// until the GPU is done with the whole buffer:
//  - the KsgDX9Device batch buffers (FUN_00623910): the VB append (call at 0x62396A) and the IB
//    append (0x6239D0) lock the free tail [count, capacity) of the batch VB (1024 x 28 bytes) and
//    IB (1536 x 2 bytes). The wrap (VB 0x6239B3, IB 0x6239D0 again) locks both with DISCARD and
//    resets the counts. The tail was not drawn since that DISCARD: NOOVERWRITE is the right flag.
//  - the effect vertex buffer ring (FUN_0062efb0, call at 0x62F34F): each lock refills one slot's
//    buffer from vertex 0 and only what it writes is drawn: DISCARD is the right flag.
// A site is known by the return address into DW6_WIN.exe (supported build only). The flags change
// only when they are 0 and the buffer is DYNAMIC (GetDesc). An append below the last one since the
// wrap would mean the tail had been drawn: it keeps flags 0 and is counted in the log.
constexpr uintptr_t kRetBatchVb = 0x62396C, kRetBatchVbWrap = 0x6239B5, kRetBatchIb = 0x6239D2,
                    kRetEffectVb = 0x62F351;
constexpr int kBuf_GetDesc = 13;
bool g_lock_sites_known = false;  // the supported exe (set when the device hooks go in)

DWORD BufferUsage(void* buffer) {
  // D3DVERTEXBUFFER_DESC, or D3DINDEXBUFFER_DESC (the same fields without FVF): Usage is the third.
  struct {
    DWORD format, type, usage, pool, size, fvf;
  } desc{};
  using PFN_GetDesc = HRESULT(STDMETHODCALLTYPE*)(void*, void*);
  const auto get = reinterpret_cast<PFN_GetDesc>((*reinterpret_cast<void***>(buffer))[kBuf_GetDesc]);
  return SUCCEEDED(get(buffer, &desc)) ? desc.usage : 0;
}

// The last append offset of the batch VB [0] and IB [1] since their wrap (render thread only).
struct AppendTrack {
  void* buffer;
  UINT last;
};
AppendTrack g_append[2] = {};
std::atomic<uint32_t> g_append_back{0}, g_lock_changed{0}, g_lock_not_dynamic{0};

DWORD FastLockFlags(void* self, uintptr_t ret, UINT offset, DWORD flags) {
  int track = -1;
  DWORD want = 0;
  if (ret == kRetBatchVb) {
    track = 0;
    want = D3DLOCK_NOOVERWRITE;
  } else if (ret == kRetBatchIb) {
    track = 1;
    want = D3DLOCK_NOOVERWRITE;
  } else if (ret == kRetEffectVb) {
    want = D3DLOCK_DISCARD;
  } else if (ret == kRetBatchVbWrap) {
    g_append[0] = {self, 0};
    return flags;
  } else {
    return flags;
  }
  if (track >= 0 && (flags & D3DLOCK_DISCARD)) {  // the IB's wrap shares the append's call
    g_append[track] = {self, 0};
    return flags;
  }
  if (flags != 0) return flags;
  if (!(BufferUsage(self) & D3DUSAGE_DYNAMIC)) {
    g_lock_not_dynamic.fetch_add(1, std::memory_order_relaxed);
    return flags;
  }
  if (track >= 0) {
    AppendTrack& t = g_append[track];
    if (t.buffer != self) {
      t = {self, offset};  // first append seen on this buffer: no wrap seen yet, keep stock
      return flags;
    }
    if (offset < t.last) {
      g_append_back.fetch_add(1, std::memory_order_relaxed);
      t.last = offset;
      return flags;
    }
    t.last = offset;
  }
  g_lock_changed.fetch_add(1, std::memory_order_relaxed);
  return want;
}

// Lock time by caller, for the frame-time log ([Debug] frame_stats >= 1).
struct LockSite {
  std::atomic<uintptr_t> ret{0};
  std::atomic<uint32_t> n{0}, flags_in{0}, flags_out{0}, usage{0};
  std::atomic<int64_t> ticks{0};
};
constexpr int kLockSites = 32;
LockSite g_lock_sites[kLockSites];
std::atomic<uint32_t> g_lock_sites_full{0};

void CountLock(void* self, uintptr_t ret, DWORD in, DWORD out, int64_t ticks) {
  for (LockSite& s : g_lock_sites) {
    uintptr_t cur = s.ret.load(std::memory_order_acquire);
    if (cur == 0) {
      if (s.ret.compare_exchange_strong(cur, ret)) {
        s.usage.store(BufferUsage(self), std::memory_order_relaxed);
        cur = ret;
      }
    }
    if (cur != ret) continue;
    s.n.fetch_add(1, std::memory_order_relaxed);
    s.ticks.fetch_add(ticks, std::memory_order_relaxed);
    s.flags_in.fetch_or(in, std::memory_order_relaxed);
    s.flags_out.fetch_or(out, std::memory_order_relaxed);
    return;
  }
  g_lock_sites_full.fetch_add(1, std::memory_order_relaxed);
}

void ReportLockSites(double secs) {
  static const double freq = [] {
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    return static_cast<double>(f.QuadPart);
  }();
  struct Row {
    uintptr_t ret;
    uint32_t n, in, out, usage;
    int64_t ticks;
  };
  Row rows[kLockSites];
  int count = 0;
  int64_t total = 0;
  uint32_t locks = 0;
  for (LockSite& s : g_lock_sites) {
    const uintptr_t ret = s.ret.load();
    if (!ret) break;
    Row r{ret, s.n.exchange(0), s.flags_in.exchange(0), s.flags_out.exchange(0), s.usage.load(), s.ticks.exchange(0)};
    if (!r.n) continue;
    total += r.ticks;
    locks += r.n;
    rows[count++] = r;
  }
  const uint32_t changed = g_lock_changed.exchange(0), back = g_append_back.exchange(0),
                 not_dyn = g_lock_not_dynamic.exchange(0), full = g_lock_sites_full.exchange(0);
  if (!count) return;
  std::sort(rows, rows + count, [](const Row& a, const Row& b) { return a.ticks > b.ticks; });
  LOG("pacing:   buffer locks: %u in %.1f s, %.2f ms per second; fast_buffer_locks=%u changed %u, kept "
      "(append below the last) %u, not dynamic %u%s",
      locks, secs, total * 1000.0 / freq / secs, config::Get().fast_buffer_locks, changed, back, not_dyn,
      full ? ", some callers not listed (table full)" : "");
  for (int i = 0; i < count && i < 8; ++i) {
    const Row& r = rows[i];
    LOG("pacing:     from %p: %u locks, %.2f ms per second (%.1f us each), flags %#lx -> %#lx, usage %#lx%s",
        reinterpret_cast<void*>(r.ret), r.n, r.ticks * 1000.0 / freq / secs, r.ticks * 1e6 / freq / r.n,
        static_cast<unsigned long>(r.in), static_cast<unsigned long>(r.out), static_cast<unsigned long>(r.usage),
        r.ret == kRetBatchVb    ? " (batch VB append)"
        : r.ret == kRetBatchIb  ? " (batch IB append / wrap)"
        : r.ret == kRetBatchVbWrap ? " (batch VB wrap)"
        : r.ret == kRetEffectVb ? " (effect VB)"
                                : "");
  }
}

template <int N>
HRESULT STDMETHODCALLTYPE Hook_BufferLock(void* self, UINT offset, UINT size, void** data, DWORD flags) {
  const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
  const DWORD use = g_lock_sites_known && config::Get().fast_buffer_locks ? FastLockFlags(self, ret, offset, flags)
                                                                           : flags;
  if (pacing::Level() == 0) return o_lock[N](self, offset, size, data, use);
  pacing::GameScope timed(pacing::kD3dLock);
  const int64_t t0 = pacing::Now();
  const HRESULT hr = o_lock[N](self, offset, size, data, use);
  CountLock(self, ret, flags, use, pacing::Now() - t0);
  return hr;
}
constexpr PFN_BufferLock kLockHooks[kMaxLockImpl] = {&Hook_BufferLock<0>, &Hook_BufferLock<1>, &Hook_BufferLock<2>,
                                                     &Hook_BufferLock<3>, &Hook_BufferLock<4>, &Hook_BufferLock<5>};

void WatchBufferLock(void* buffer, const char* kind, DWORD usage, D3DPOOL pool) {
  void* fn = (*reinterpret_cast<void***>(buffer))[kBuf_Lock];
  for (int i = 0; i < g_lock_impls; ++i)
    if (g_lock_impl[i] == fn) return;
  if (g_lock_impls == kMaxLockImpl) {
    static bool said = false;
    if (!said) LOG("d3d9: more than %d buffer Lock implementations; %s Lock at %p is not timed", kMaxLockImpl, kind, fn);
    said = true;
    return;
  }
  const int n = g_lock_impls++;
  g_lock_impl[n] = fn;
  const bool ok = hooks::Detour(fn, reinterpret_cast<void*>(kLockHooks[n]), reinterpret_cast<void**>(&o_lock[n]),
                                "buffer Lock");
  LOG("d3d9: %s buffer Lock implementation %d at %p (first seen with usage %#lx, pool %d): %s", kind, n, fn, usage,
      static_cast<int>(pool), ok ? "timed as d3d lock" : "NOT timed");
}

HRESULT STDMETHODCALLTYPE Hook_CreateVertexBuffer(IDirect3DDevice9* dev, UINT length, DWORD usage, DWORD fvf,
                                                  D3DPOOL pool, IDirect3DVertexBuffer9** out, HANDLE* shared) {
  HRESULT hr;
  {
    pacing::GameScope timed(pacing::kD3dCreate);
    hr = o_CreateVertexBuffer(dev, length, usage, fvf, pool, out, shared);
  }
  if (SUCCEEDED(hr) && out && *out) WatchBufferLock(*out, "vertex", usage, pool);
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_CreateIndexBuffer(IDirect3DDevice9* dev, UINT length, DWORD usage, D3DFORMAT fmt,
                                                 D3DPOOL pool, IDirect3DIndexBuffer9** out, HANDLE* shared) {
  HRESULT hr;
  {
    pacing::GameScope timed(pacing::kD3dCreate);
    hr = o_CreateIndexBuffer(dev, length, usage, fmt, pool, out, shared);
  }
  if (SUCCEEDED(hr) && out && *out) WatchBufferLock(*out, "index", usage, pool);
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_CreateVertexShader(IDirect3DDevice9* dev, const DWORD* code,
                                                  IDirect3DVertexShader9** out) {
  pacing::GameScope timed(pacing::kD3dCreate);
  return o_CreateVertexShader(dev, code, out);
}

void HookDeviceTiming(IDirect3DDevice9* dev) {
  // The buffer hooks also carry fast_buffer_locks (live), so they go in on the supported exe even
  // with frame_stats=0; everything else here is timing only.
  g_lock_sites_known = game::IsSupportedBuild();
  if (pacing::Level() != 0 || g_lock_sites_known) {
    hooks::DetourVtable(dev, kDev_CreateVertexBuffer, &Hook_CreateVertexBuffer,
                        reinterpret_cast<void**>(&o_CreateVertexBuffer), "IDirect3DDevice9::CreateVertexBuffer");
    hooks::DetourVtable(dev, kDev_CreateIndexBuffer, &Hook_CreateIndexBuffer,
                        reinterpret_cast<void**>(&o_CreateIndexBuffer), "IDirect3DDevice9::CreateIndexBuffer");
    pacing::AddExtraReport(&ReportLockSites);
  }
  if (pacing::Level() == 0) return;
  hooks::DetourVtable(dev, kDev_CreateVertexShader, &Hook_CreateVertexShader,
                      reinterpret_cast<void**>(&o_CreateVertexShader), "IDirect3DDevice9::CreateVertexShader (timing)");
}

// ---- HDR add-on: one present per game frame (framerate.md 9.7) ----
// With the add-on a frame is presented twice on the same window: the add-on's D3D11 flip swap
// chain (shown), then, about half a millisecond later, the game's own D3D9 device (a windowed
// copy-model present whose image is never shown). With [Display] hdr_single_present=1 the second
// one is skipped: this hook sits on the real device's Present, below ReShade's wrapper, and
// returns without presenting when the D3D11 swap chain has presented since the last call.
PFN_Present o_RealPresent = nullptr;
std::atomic<uint32_t> g_proxy_presents{0};
uint32_t g_proxy_seen = 0;
int g_single_present = -1;  // the setting; -1 = not read yet
bool g_real_present_hooked = false;
std::atomic<bool> g_single_active{false};

HRESULT STDMETHODCALLTYPE Hook_RealPresent(IDirect3DDevice9* dev, const RECT* src, const RECT* dst, HWND wnd,
                                           const RGNDATA* dirty) {
  const uint32_t n = g_proxy_presents.load(std::memory_order_relaxed);
  const bool shown = n != g_proxy_seen;
  g_proxy_seen = n;
  if (!shown) {  // the D3D11 swap chain did not present this frame (start-up, proxy rebuilt, add-on off)
    if (g_single_active.exchange(false)) LOG("d3d9: single present: the D3D11 swap chain stopped presenting, D3D9 presents again");
    return o_RealPresent(dev, src, dst, wnd, dirty);
  }
  if (!g_single_active.exchange(true))
    LOG("d3d9: single present: the host D3D9 Present is skipped while the HDR add-on's D3D11 swap chain presents");
  // Present would also have submitted what is still queued (ReShade's own D3D9 work after the
  // proxy's flush): an event query does that, as ReShade's flush_immediate_command_list does.
  IDirect3DQuery9* query = nullptr;
  if (SUCCEEDED(dev->CreateQuery(D3DQUERYTYPE_EVENT, &query)) && query != nullptr) {
    query->Issue(D3DISSUE_END);
    query->GetData(nullptr, 0, D3DGETDATA_FLUSH);
    query->Release();
  }
  // Present is also where the game learns of a lost device.
  const HRESULT state = dev->TestCooperativeLevel();
  return state == D3DERR_DEVICELOST || state == D3DERR_DEVICENOTRESET ? D3DERR_DEVICELOST : D3D_OK;
}

void HookDevice(IDirect3DDevice9* dev) {
  debug::HookDevice(dev);
  HookDeviceTiming(dev);
  post_aa::HookDevice(dev);
  hooks::DetourVtable(dev, kDev_Reset, &Hook_Reset, reinterpret_cast<void**>(&o_Reset), "IDirect3DDevice9::Reset");
  hooks::DetourVtable(dev, kDev_Present, &Hook_Present, reinterpret_cast<void**>(&o_Present),
                      "IDirect3DDevice9::Present");
  hooks::DetourVtable(dev, kDev_SetSamplerState, &Hook_SetSamplerState,
                      reinterpret_cast<void**>(&o_SetSamplerState), "IDirect3DDevice9::SetSamplerState");
  hooks::DetourVtable(dev, kDev_SetTexture, &Hook_SetTexture, reinterpret_cast<void**>(&o_SetTexture),
                      "IDirect3DDevice9::SetTexture");
  texreplace::HookDevice(dev);
}

HRESULT STDMETHODCALLTYPE Hook_CreateDevice(IDirect3D9* d3d, UINT adapter, D3DDEVTYPE type, HWND focus,
                                            DWORD flags, D3DPRESENT_PARAMETERS* pp, IDirect3DDevice9** out) {
  if (pp) AdjustPresentParams(d3d, adapter, focus, pp);
  HRESULT hr = o_CreateDevice(d3d, adapter, type, focus, flags, pp, out);
  if (FAILED(hr) && pp && pp->MultiSampleType != D3DMULTISAMPLE_NONE) {
    LOG("d3d9: CreateDevice failed (%08lX), retrying without MSAA override", hr);
    pp->MultiSampleType = D3DMULTISAMPLE_4_SAMPLES;
    hr = o_CreateDevice(d3d, adapter, type, focus, flags, pp, out);
  }
  LOG("d3d9: CreateDevice -> %08lX (behavior flags %#lx)", hr, flags);
  if (SUCCEEDED(hr) && pp) game::aspect::OnBackBuffer(pp->BackBufferWidth, pp->BackBufferHeight);
  if (SUCCEEDED(hr) && out && *out) HookDevice(*out);
  return hr;
}

IDirect3D9* WINAPI Hook_Direct3DCreate9(UINT sdk) {
  IDirect3D9* d3d = o_Direct3DCreate9(sdk);
  LOG("d3d9: Direct3DCreate9(%u) -> %p", sdk, d3d);
  if (d3d) {
    g_d3d = d3d;
    hooks::DetourVtable(d3d, kD3D9_CreateDevice, &Hook_CreateDevice, reinterpret_cast<void**>(&o_CreateDevice),
                        "IDirect3D9::CreateDevice");
  }
  return d3d;
}

}  // namespace

void InstallD3D9Hooks() {
  HMODULE exe = GetModuleHandleW(nullptr);
  hooks::PatchIat(exe, "d3d9.dll", "Direct3DCreate9", reinterpret_cast<void*>(&Hook_Direct3DCreate9),
                  reinterpret_cast<void**>(&o_Direct3DCreate9));
  hooks::PatchIat(exe, "user32.dll", "SetWindowPos", reinterpret_cast<void*>(&Hook_SetWindowPos),
                  reinterpret_cast<void**>(&o_SetWindowPos));
  hooks::PatchIat(exe, "user32.dll", "SetWindowLongA", reinterpret_cast<void*>(&Hook_SetWindowLongA),
                  reinterpret_cast<void**>(&o_SetWindowLongA));
  hooks::PatchIat(exe, "user32.dll", "CreateWindowExA", reinterpret_cast<void*>(&Hook_CreateWindowExA),
                  reinterpret_cast<void**>(&o_CreateWindowExA));
  (void)kD3D9_CheckDeviceMultiSampleType;
}

void OnAddonPresent(int api, void* native_device) {
  if (api == 11) {
    g_proxy_presents.fetch_add(1, std::memory_order_relaxed);
    gpu::AtHandoff();
    return;
  }
  if (api == kAddonApiSwapChain) {  // native_device is the D3D11 swap chain (IDXGISwapChain*), before its Present
    if (pacing::Level() == 0 || native_device == nullptr || !gpu::in_present || GetCurrentThreadId() != gpu::tid)
      return;
    DXGI_FRAME_STATISTICS st = {};
    const HRESULT hr = static_cast<IDXGISwapChain*>(native_device)->GetFrameStatistics(&st);
    static int said = 0;
    if (said < 2 && (said == 0 || FAILED(hr)) && ++said)
      LOG("d3d9: display statistics: IDXGISwapChain::GetFrameStatistics -> %08lX (present count %u, refresh count "
          "%u)",
          hr, st.PresentCount, st.SyncRefreshCount);
    pacing::OnDisplayStats(SUCCEEDED(hr), st.PresentCount, st.PresentRefreshCount, st.SyncRefreshCount,
                           st.SyncQPCTime.QuadPart);
    return;
  }
  if (api != 9 || native_device == nullptr || g_real_present_hooked) return;
  if (g_single_present < 0) {
    const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
    g_single_present = GetPrivateProfileIntW(L"Display", L"hdr_single_present", 1, ini.c_str()) != 0 ? 1 : 0;
    LOG("d3d9: hdr_single_present=%d ([Display]; 1 = skip the host D3D9 Present of a frame the HDR add-on's D3D11 "
        "swap chain has presented)",
        g_single_present);
  }
  if (g_single_present == 0) return;
  g_real_present_hooked = true;  // one attempt
  // Without a wrapper in between this is the slot Hook_Present already owns: Detour then leaves it alone.
  hooks::DetourVtable(native_device, kDev_Present, &Hook_RealPresent, reinterpret_cast<void**>(&o_RealPresent),
                      "IDirect3DDevice9::Present (real device, single present)");
  if (o_RealPresent == nullptr) LOG("d3d9: single present: no separate real device Present to hook, not installed");
}

void OnUpdateDone() { gpu::UpdateDone(); }
static_assert(kAddonApiSwapChain == DW6OV_ADDON_API_SWAPCHAIN, "the add-on sends this code");

int PresentsPerFrame() {
  if (!HdrAddonInstalled()) return 1;
  return g_single_active.load(std::memory_order_relaxed) ? 1 : 2;
}

long SetSamplerStateDirect(IDirect3DDevice9* dev, unsigned long sampler, unsigned long type, unsigned long value) {
  const auto t = static_cast<D3DSAMPLERSTATETYPE>(type);
  return o_SetSamplerState ? o_SetSamplerState(dev, sampler, t, value) : dev->SetSamplerState(sampler, t, value);
}

bool HdrAddonInstalled() {
  static const bool installed =
      GetFileAttributesW((config::GameDir() + kHdrAddonFile).c_str()) != INVALID_FILE_ATTRIBUTES;
  return installed;
}

}  // namespace dw6::gfx
