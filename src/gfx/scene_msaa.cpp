// Scene MSAA, the game side (setting scene_msaa; docs/re/antialiasing.md section 7). The device side
// is gfx/scene_msaa_core.h.
//
// FUN_0040bc20 renders the battle, per view: bind and clear the scene target (FUN_00625390), prepare
// the post effects, FUN_0040b410 = the whole 3D scene, FUN_0058f230 = the post effects, FUN_0054c760 =
// the icons over units' heads, unbind. The two calls that need the scene's depth run multisampled;
// everything else works on the game's own, resolved targets. Menus, movies, shadow maps and the
// interface never come through here.
//
// The hooks go in at the first Present with the setting on, so with it off nothing is hooked. The
// idea of wrapping this one call and never binding a depth surface of another sample count comes from
// SM5MOD (MIT, THIRD_PARTY_NOTICES.md); addresses and bytes are from our own executable.
#include "gfx/scene_msaa.h"

#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <iterator>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/scene_msaa_core.h"
#include "scene_msaa_ps.h"
#include "scene_msaa_vs.h"

namespace dw6::gfx::scene_msaa {

bool g_active = false;

namespace {

constexpr int kDev_StretchRect = 34;
constexpr int kDev_SetRenderTarget = 37;
constexpr int kDev_SetDepthStencilSurface = 39;

// void __stdcall(int view)
constexpr uintptr_t kDrawScene = 0x0040B410;
constexpr uint8_t kDrawSceneBytes[] = {0x51, 0xA1, 0x6C, 0xC4, 0x75, 0x00, 0x53, 0x8B, 0x5C, 0x24, 0x0C, 0x56, 0x57};
// void, EAX = view
constexpr uintptr_t kDrawIcons = 0x0054C760;
constexpr uint8_t kDrawIconsBytes[] = {0x51, 0x56, 0x57, 0x8B, 0xF0, 0xE8, 0x96, 0xBF, 0xFD, 0xFF, 0x8B, 0x40, 0x0C};
// The engine applies a changed target at the next draw (EAX = device object) and gathers 2D primitives
// into batches (ECX = device object): both have to be on the device before a pass starts or ends.
constexpr uintptr_t kApplyTargets = 0x006251B0;
constexpr uint8_t kApplyTargetsBytes[] = {0x51, 0x53, 0x55, 0x56, 0x57, 0x8B, 0xF8, 0xE8, 0x74, 0xFE, 0xFF, 0xFF};
constexpr uintptr_t kFlushBatch = 0x00627CE0;
constexpr uint8_t kFlushBatchBytes[] = {0x53, 0x56, 0x8B, 0xF1, 0x33, 0xDB, 0x38, 0x9E, 0x91, 0x00, 0x00, 0x00};
constexpr uintptr_t kDeviceObject = 0x0075C650;

msaa::Core g_core;
bool g_installed = false;
bool g_unusable = false;  // the hooks could not be installed
DWORD g_tid = 0;
IDirect3DDevice9* g_dev = nullptr;
UINT g_bb_w = 0, g_bb_h = 0;
uint32_t g_setting = 0;  // as of the last Present

void CoreLog(const char* line) { LOG("scene_msaa: %s", line); }

uint32_t Wanted() {
  const uint32_t v = config::Get().scene_msaa;
  return v >= 8 ? 8 : v >= 4 ? 4 : v >= 2 ? 2 : 0;
}

// ---- GPU time of the scene and of its resolve, from TIMESTAMP queries read a few frames later ----
struct Timing {
  static constexpr int kRing = 8;
  struct Slot {
    IDirect3DQuery9* q[3] = {};  // before the scene, after it, after the resolve
    bool pending = false;
  } slot[kRing];
  int next = 0;
  int state = 0;  // 0 not created, 1 ready, -1 unavailable
  double ticks_per_ms = 0;
  double scene_ms = 0, resolve_ms = 0;
  uint32_t n = 0;

  void Release() {
    for (Slot& s : slot) {
      for (auto*& q : s.q)
        if (q) q->Release(), q = nullptr;
      s.pending = false;
    }
    state = 0;
  }
  void Create(IDirect3DDevice9* dev) {
    state = -1;
    IDirect3DQuery9* f = nullptr;
    if (FAILED(dev->CreateQuery(D3DQUERYTYPE_TIMESTAMPFREQ, &f)) || !f) return;
    UINT64 freq = 0;
    f->Issue(D3DISSUE_END);
    for (int i = 0; i < 1000 && f->GetData(&freq, sizeof(freq), D3DGETDATA_FLUSH) == S_FALSE; ++i) Sleep(0);
    f->Release();
    if (!freq) return;
    ticks_per_ms = static_cast<double>(freq) / 1000.0;
    for (Slot& s : slot)
      for (auto*& q : s.q)
        if (FAILED(dev->CreateQuery(D3DQUERYTYPE_TIMESTAMP, &q))) return;
    state = 1;
  }
  // The slot for this scene pass, or null while the ring is full.
  Slot* Begin(IDirect3DDevice9* dev) {
    if (state == 0) Create(dev);
    if (state != 1) return nullptr;
    Slot& s = slot[next];
    if (s.pending) {
      UINT64 t[3] = {};
      for (int i = 2; i >= 0; --i)
        if (s.q[i]->GetData(&t[i], sizeof(t[i]), 0) != S_OK) return nullptr;
      s.pending = false;
      if (t[2] >= t[1] && t[1] >= t[0]) {
        const double a = static_cast<double>(t[1] - t[0]) / ticks_per_ms;
        const double b = static_cast<double>(t[2] - t[1]) / ticks_per_ms;
        if (a < 1000 && b < 1000) scene_ms += a, resolve_ms += b, ++n;
      }
    }
    next = (next + 1) % kRing;
    s.q[0]->Issue(D3DISSUE_END);
    return &s;
  }
} g_timing;

// ---- the engine's device object ----
__declspec(naked) void __fastcall CallApplyTargets(uintptr_t) {
  __asm {
    mov eax, ecx
    mov edx, 0x006251B0
    jmp edx
  }
}

void BackBufferSize(IDirect3DDevice9* dev) {
  IDirect3DSurface9* bb = nullptr;
  if (FAILED(dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb)) || !bb) return;
  D3DSURFACE_DESC d;
  if (SUCCEEDED(bb->GetDesc(&d))) g_bb_w = d.Width, g_bb_h = d.Height;
  bb->Release();
}

bool Ready() {
  return g_installed && g_setting && !g_core.failed() && GetCurrentThreadId() == g_tid && g_dev &&
         EngineDevice() == g_dev;
}

// ---- the two calls ----
using PFN_DrawScene = void(__stdcall*)(int);
PFN_DrawScene o_DrawScene = nullptr;
void* o_DrawIcons = nullptr;

void __stdcall Hook_DrawScene(int view) {
  Timing::Slot* timed = nullptr;
  if (Ready() && SyncEngine()) {
    if (!g_bb_w) BackBufferSize(g_dev);
    g_active = g_core.BeginScene(g_dev, g_setting, g_bb_w, g_bb_h);
    if (g_active && view == 0) timed = g_timing.Begin(g_dev);
  }
  o_DrawScene(view);
  if (!g_active) return;
  SyncEngine();
  if (timed) timed->q[1]->Issue(D3DISSUE_END);
  g_core.End(g_dev);
  g_active = false;
  if (timed) {
    timed->q[2]->Issue(D3DISSUE_END);
    timed->pending = true;
  }
}

// Will FUN_0054c760 draw anything? The lists it appends (0x563a30, 0x562d80, 0x55b080) and the list it
// then draws; it skips some of them on further conditions, so this never says no wrongly.
bool IconsWaiting(uint32_t view) {
  if (view > 1) return false;
  const auto rd = [](uintptr_t a) { return a ? *reinterpret_cast<const uint32_t*>(a) : 0u; };
  const uintptr_t a = rd(0x0075C568 + view * 4);
  const uintptr_t b = rd(0x0075C55C + view * 4);
  const uintptr_t c = rd(0x0075C548);
  const uintptr_t icons = c ? rd(c + 0x68 + view * 4) : 0;
  const uintptr_t list = rd(0x0075C52C);
  return (a && *reinterpret_cast<const uint8_t*>(a + 0x34)) || (b && (rd(b + 0x7A50) || rd(b + 0x7A54))) ||
         rd(0x0075C564) || (icons && rd(icons + 0x754)) || (list && rd(list + 0x2014));
}

void __cdecl BeforeIcons(uint32_t view) {
  if (Ready() && IconsWaiting(view) && SyncEngine()) g_active = g_core.BeginIcons(g_dev);
}

void __cdecl AfterIcons() {
  if (!g_active) return;
  SyncEngine();
  g_core.End(g_dev);
  g_active = false;
}

// EAX is the function's argument; every register is handed through on both sides.
__declspec(naked) void Hook_DrawIcons() {
  __asm {
    pushad
    push eax
    call BeforeIcons
    add esp, 4
    popad
    call dword ptr [o_DrawIcons]
    pushad
    call AfterIcons
    popad
    ret
  }
}

// ---- the device ----
HRESULT STDMETHODCALLTYPE Hook_SetRenderTarget(IDirect3DDevice9* dev, DWORD index, IDirect3DSurface9* surf) {
  if (GetCurrentThreadId() != g_tid) return g_core.api.SetRenderTarget(dev, index, surf);
  return g_core.OnSetRenderTarget(dev, index, surf);
}

HRESULT STDMETHODCALLTYPE Hook_SetDepthStencilSurface(IDirect3DDevice9* dev, IDirect3DSurface9* surf) {
  if (GetCurrentThreadId() != g_tid) return g_core.api.SetDepthStencilSurface(dev, surf);
  return g_core.OnSetDepthStencilSurface(dev, surf);
}

HRESULT STDMETHODCALLTYPE Hook_StretchRect(IDirect3DDevice9* dev, IDirect3DSurface9* src, const RECT* sr,
                                           IDirect3DSurface9* dst, const RECT* dr, D3DTEXTUREFILTERTYPE filter) {
  if (GetCurrentThreadId() != g_tid) return g_core.api.StretchRect(dev, src, sr, dst, dr, filter);
  return g_core.OnStretchRect(dev, src, sr, dst, dr, filter);
}

void Install(IDirect3DDevice9* dev) {
  if (g_installed || g_unusable) return;
  g_core.api.log = &CoreLog;
  g_core.api.SetSampler = &SetSamplerStateDirect;
  g_core.api.vs = reinterpret_cast<const DWORD*>(kSceneMsaaVS);
  g_core.api.ps = reinterpret_cast<const DWORD*>(kSceneMsaaPS);
  g_tid = GetCurrentThreadId();
  g_dev = dev;
  // The two game functions last: without them the device hooks only pass calls on.
  const bool ok =
      game::IsSupportedBuild() && hooks::Matches(kDrawScene, kDrawSceneBytes, std::size(kDrawSceneBytes)) &&
      hooks::Matches(kDrawIcons, kDrawIconsBytes, std::size(kDrawIconsBytes)) &&
      EngineIsKnown() &&
      hooks::DetourVtable(dev, kDev_SetRenderTarget, &Hook_SetRenderTarget,
                          reinterpret_cast<void**>(&g_core.api.SetRenderTarget), "IDirect3DDevice9::SetRenderTarget") &&
      hooks::DetourVtable(dev, kDev_SetDepthStencilSurface, &Hook_SetDepthStencilSurface,
                          reinterpret_cast<void**>(&g_core.api.SetDepthStencilSurface),
                          "IDirect3DDevice9::SetDepthStencilSurface") &&
      hooks::DetourVtable(dev, kDev_StretchRect, &Hook_StretchRect, reinterpret_cast<void**>(&g_core.api.StretchRect),
                          "IDirect3DDevice9::StretchRect") &&
      hooks::Detour(reinterpret_cast<void*>(kDrawIcons), &Hook_DrawIcons, &o_DrawIcons, "scene_msaa: overhead icons") &&
      hooks::Detour(reinterpret_cast<void*>(kDrawScene), &Hook_DrawScene, reinterpret_cast<void**>(&o_DrawScene),
                    "scene_msaa: 3D scene");
  if (!ok) {
    g_unusable = true;
    LOG("scene_msaa: unavailable: the game code or the device could not be hooked");
    return;
  }
  g_core.Attach(dev);
  g_installed = true;
}

// What happened in the last ten seconds, if the battle view was drawn.
void Report() {
  static ULONGLONG t0 = 0;
  static uint32_t frames = 0;
  ++frames;
  const ULONGLONG now = GetTickCount64();
  if (!t0) t0 = now;
  if (now - t0 < 10000) return;
  const msaa::Stats& s = g_core.stats;
  if (s.scene_passes || s.skipped) {
    char gpu_ms[96] = "GPU time not available";
    if (g_timing.n)
      std::snprintf(gpu_ms, sizeof(gpu_ms), "GPU scene %.2f ms + resolve %.2f ms", g_timing.scene_ms / g_timing.n,
                    g_timing.resolve_ms / g_timing.n);
    LOG("scene_msaa: %ux on %ux%u (format %d), %u frames: %u scene + %u icon passes, %.1f resolves per frame, %s",
        g_core.samples(), g_core.width(), g_core.height(), static_cast<int>(g_core.format()), frames, s.scene_passes,
        s.icon_passes, static_cast<double>(s.resolves) / frames, gpu_ms);
    if (s.mid_resolves || s.skipped || s.borrowed_depth || s.foreign_depth)
      LOG("scene_msaa:   scene read while drawing %u, passes left alone %u, other targets with the scene's depth %u, "
          "scene with another depth %u",
          s.mid_resolves, s.skipped, s.borrowed_depth, s.foreign_depth);
  }
  g_core.stats = {};
  g_timing.scene_ms = g_timing.resolve_ms = 0;
  g_timing.n = 0;
  frames = 0;
  t0 = now;
}

}  // namespace

// Everything the engine has queued goes to the device. False while the engine cannot draw (device
// lost, or inside a 2D batch: then no pass can start).
bool SyncEngine() {
  const uintptr_t ksg = *reinterpret_cast<const uintptr_t*>(kDeviceObject);
  if (!ksg || !*reinterpret_cast<const uint8_t*>(ksg + 0x92) || *reinterpret_cast<const uint8_t*>(ksg + 0xB4))
    return false;
  if (*reinterpret_cast<const uint32_t*>(ksg + 0xC0))
    reinterpret_cast<void(__fastcall*)(uintptr_t)>(kFlushBatch)(ksg);  // applies the targets first
  if (*reinterpret_cast<const uint8_t*>(ksg + 0x91)) CallApplyTargets(ksg);
  return true;
}

IDirect3DDevice9* EngineDevice() {
  const uintptr_t ksg = *reinterpret_cast<const uintptr_t*>(kDeviceObject);
  return ksg ? *reinterpret_cast<IDirect3DDevice9* const*>(ksg + 0xF8) : nullptr;
}

bool EngineIsKnown() {
  static const bool known = game::IsSupportedBuild() &&
                            hooks::Matches(kApplyTargets, kApplyTargetsBytes, std::size(kApplyTargetsBytes)) &&
                            hooks::Matches(kFlushBatch, kFlushBatchBytes, std::size(kFlushBatchBytes));
  return known;
}

void OnPresent(IDirect3DDevice9* dev) {
  const uint32_t want = Wanted();
  if (want != g_setting) {
    g_setting = want;
    if (!want && g_installed) {
      g_core.Release();
      g_timing.Release();
      g_core.ClearFailure();  // turning it off and on again is a new try
      LOG("scene_msaa: off");
    }
  }
  if (!want) return;
  Install(dev);
  if (!g_installed) return;
  g_core.OnFrame();
  if (g_core.failed()) {
    g_core.Release();
    g_timing.Release();
    return;
  }
  Report();
}

void OnBeforeReset() {
  if (!g_installed) return;
  g_core.Release();
  g_timing.Release();
  g_bb_w = g_bb_h = 0;
}

void OnSetTextureSlow(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex) {
  if (GetCurrentThreadId() == g_tid) g_core.OnSetTexture(dev, tex);
}

void Status(char* out, size_t size) {
  if (size) out[0] = 0;
  if (!g_setting) return;
  if (g_unusable)
    std::snprintf(out, size, "MSAA is not available with this game version.");
  else if (g_core.failed())
    std::snprintf(out, size, "MSAA switched itself off: %s.", g_core.fail_reason());
  else if (g_core.samples() && g_core.samples() != g_setting)
    std::snprintf(out, size, "MSAA runs at %ux, the most this graphics card allows here.", g_core.samples());
}

}  // namespace dw6::gfx::scene_msaa
