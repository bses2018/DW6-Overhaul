// The energy flames of the evolved outfit, the game side (docs/re/evolved_glow.md). The device side is
// gfx/aura_glow_core.h, whose they are and in which colours comes from game/evolved_aura.cpp.
//
// Which draws are the player's: every model draw of the game goes through FUN_006654d0 (rigid) or FUN_00665650 (cloth),
// and their context names the object that is drawn. It is compared with the object of the player's own unit. So weapon,
// afterimages and everybody else stay out by themselves, and no shader address plays a part. The horse under a player is
// known in the same way: it hides the parts of the rider behind it.
//
// Only draws between FUN_005060d0 (the characters of the 3D scene) and FUN_00584200 (its effects) count: the same
// functions also draw the shadow maps. The aura is put into the scene just before the effects, so it is there for the
// post effects of the game, is smoothed by MSAA and lies under the sparks of a hit.
//
// The hooks go in at the first Present with the flames switched on. Until then the game's code is untouched.
#include "gfx/aura_glow.h"

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <iterator>

#include "aura_glow_Blur_ps.h"
#include "aura_glow_Body_ps.h"
#include "aura_glow_Look_ps.h"
#include "aura_glow_Scene_ps.h"
#include "aura_glow_Seed_ps.h"
#include "aura_glow_Smoke_ps.h"
#include "aura_glow_White_ps.h"
#include "aura_glow_vs.h"
#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/evolved_aura.h"
#include "game/game.h"
#include "gfx/aura_glow_core.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/scene_msaa.h"

namespace dw6::gfx::aura_glow {

int g_player = -1;

namespace {

// In FUN_0040b410, the 3D scene of one view: mov eax, ebx (the view); call 0x5060D0 (edi = the characters).
constexpr uintptr_t kCharactersCall = 0x0040B478, kCharacters = 0x005060D0;
constexpr uint8_t kCharactersBytes[] = {0x8B, 0xC3, 0xE8, 0x53, 0xAC, 0x0F, 0x00};
// push ebx (the view); call 0x584200 (eax = the effect manager), ret 4.
constexpr uintptr_t kEffectsCall = 0x0040B50B, kEffects = 0x00584200;
constexpr uint8_t kEffectsBytes[] = {0x53, 0xE8, 0xF0, 0x8C, 0x17, 0x00, 0x5F, 0x5E};
// thiscall (renderer, shader), ret 8. this: [0] mesh, [1] model data + 4, [2] the record of the draw; record+0x18 = object.
constexpr uintptr_t kDrawRigid = 0x006654D0, kDrawCloth = 0x00665650;
constexpr uint8_t kDrawRigidBytes[] = {0x83, 0xEC, 0x10, 0x55, 0x56, 0x8B, 0xF1, 0x8B, 0x46, 0x08, 0x57, 0x33, 0xFF, 0x66, 0x39, 0x78};
constexpr uint8_t kDrawClothBytes[] = {0x83, 0xEC, 0x14, 0x55, 0x56, 0x8B, 0xF1, 0x8B, 0x46, 0x08, 0x57, 0x33, 0xFF, 0x66, 0x39, 0x78};
constexpr uint8_t kRecordBytes[] = {0x8B, 0x48, 0x04, 0x53, 0x57, 0x8B, 0x79, 0x18};  // 0x48E540: record = pair[1], +0x18

glow::Core g_core;
bool g_installed = false, g_unusable = false;
bool g_on = false;         // as of the last Present
DWORD g_tid = 0;
IDirect3DDevice9* g_dev = nullptr;

int g_view = -1;           // while the characters of a view are drawn
bool g_has[2] = {};
game::EvolvedGlow g_glow[2];

// For the log, once each: that the flames are really drawn, or why not although a player should have them.
struct Report {
  uint32_t views = 0, draws = 0, refused = 0, busy = 0;  // since the last picture with flames
  bool good = false, bad = false;
  void Drawn() {
    if (!good) LOG("aura_glow: the first flames are drawn");
    good = true;
    views = draws = refused = busy = 0;
  }
  void Missing() {
    if (++views < 600 || bad) return;
    bad = true;
    LOG("aura_glow: no flames in %u pictures: %u draws of the body found, %u of them not repeated, engine busy %u times", views,
        draws, refused, busy);
  }
};
Report g_report;

void CoreLog(const char* line) { LOG("aura_glow: %s", line); }

double Seconds() {
  static LARGE_INTEGER f = {}, start = {};
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  if (!f.QuadPart) QueryPerformanceFrequency(&f), start = t;
  return static_cast<double>(t.QuadPart - start.QuadPart) / static_cast<double>(f.QuadPart);
}

void __cdecl BeforeCharacters(int view) {
  g_view = -1;
  if (!g_on || GetCurrentThreadId() != g_tid || view < 0 || view > 1) return;
  g_core.ForgetMask();
  for (int i = 0; i < 2; ++i) g_has[i] = game::EvolvedGlowPlayer(i, view, g_glow[i]);
  if (g_has[0] || g_has[1]) g_view = view;
}

void __cdecl BeforeEffects(int view) {
  const int drawn = g_view;
  g_view = -1;
  if (drawn < 0 || drawn != view) return;
  if (!g_core.Marked(0) && !g_core.Marked(1)) return g_report.Missing();
  if (scene_msaa::EngineDevice() != g_dev || !scene_msaa::SyncEngine()) {
    ++g_report.busy;
    return g_report.Missing();
  }
  const double now = Seconds();
  for (int i = 0; i < 2; ++i) {
    if (!g_has[i] || !g_core.Marked(i)) continue;
    const game::EvolvedGlow& g = g_glow[i];
    glow::Scene scene;
    std::memcpy(scene.viewproj, g.viewproj, sizeof scene.viewproj);
    std::memcpy(scene.eye, g.eye, sizeof scene.eye);
    std::memcpy(scene.hips, g.hips, sizeof scene.hips);
    scene.feet = std::clamp(g.feet, g.hips[1] - 320, g.hips[1] - 5);
    glow::Look look;
    look.tones = glow::MakeTones(g.colour.r << 16 | g.colour.g << 8 | g.colour.b, g.colour.flame);
    look.strength = g.colour.strength / 100.0f * std::clamp(g.visible, 0.0f, 1.0f) * g.level;
    g_core.Compose(g_dev, view, i, scene, look, now);
  }
  g_core.ForgetMask();
  if (!g_core.failed()) g_report.Drawn();
}

const void* g_characters = reinterpret_cast<const void*>(kCharacters);
const void* g_effects = reinterpret_cast<const void*>(kEffects);

__declspec(naked) void CharactersThunk() {
  __asm {
    pushad
    push eax
    call BeforeCharacters
    add esp, 4
    popad
    jmp dword ptr [g_characters]
  }
}

__declspec(naked) void EffectsThunk() {
  __asm {
    pushad
    push dword ptr [esp + 0x24]  // the view: 8 registers and the return address lie over it
    call BeforeEffects
    add esp, 4
    popad
    jmp dword ptr [g_effects]
  }
}

using PFN_Draw = void(__fastcall*)(uintptr_t*, void*, void*, void*);
PFN_Draw o_DrawRigid = nullptr, o_DrawCloth = nullptr;

void Draw(PFN_Draw original, uintptr_t* context, void* renderer, void* shader) {
  if (g_view >= 0 && context[2]) {
    const uintptr_t object = *reinterpret_cast<const uintptr_t*>(context[2] + 0x18);
    for (int i = 0; i < 2; ++i)
      if (g_has[i] && object == g_glow[i].object) g_player = i;
      else if (g_has[i] && g_glow[i].horse && object == g_glow[i].horse) g_player = glow::kHorse;
  }
  original(context, nullptr, renderer, shader);
  g_player = -1;
}
void __fastcall Hook_DrawRigid(uintptr_t* context, void*, void* renderer, void* shader) {
  Draw(o_DrawRigid, context, renderer, shader);
}
void __fastcall Hook_DrawCloth(uintptr_t* context, void*, void* renderer, void* shader) {
  Draw(o_DrawCloth, context, renderer, shader);
}

HRESULT STDMETHODCALLTYPE SetRT(IDirect3DDevice9* d, DWORD i, IDirect3DSurface9* s) { return d->SetRenderTarget(i, s); }
HRESULT STDMETHODCALLTYPE SetDS(IDirect3DDevice9* d, IDirect3DSurface9* s) { return d->SetDepthStencilSurface(s); }

bool PatchCall(uintptr_t at, const void* to) {
  return hooks::WriteValue<uint32_t>(at + 1, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(to) - (at + 5)));
}

void Install(IDirect3DDevice9* dev) {
  if (g_installed || g_unusable) return;
  g_tid = GetCurrentThreadId();
  g_dev = dev;
  g_core.api.SetRenderTarget = &SetRT;  // through scene_msaa.cpp's hooks, which know what the game has bound
  g_core.api.SetDepthStencilSurface = &SetDS;
  g_core.api.SetSampler = &SetSamplerStateDirect;
  g_core.api.log = &CoreLog;
  g_core.api.vs = reinterpret_cast<const DWORD*>(kGlowVS);
  const BYTE* const ps[] = {kGlowWhitePS, kGlowSeedPS, kGlowBlurPS, kGlowSmokePS, kGlowLookPS, kGlowScenePS, kGlowBodyPS};
  static_assert(std::size(ps) == glow::Api::kShaders);
  for (size_t i = 0; i < std::size(ps); ++i) g_core.api.ps[i] = reinterpret_cast<const DWORD*>(ps[i]);
  // The calls last: before them the two detours only hand calls on.
  const bool ok = scene_msaa::EngineIsKnown() &&
                  hooks::Matches(kCharactersCall - 2, kCharactersBytes, std::size(kCharactersBytes)) &&
                  hooks::Matches(kEffectsCall - 1, kEffectsBytes, std::size(kEffectsBytes)) &&
                  hooks::Matches(kDrawRigid, kDrawRigidBytes, std::size(kDrawRigidBytes)) &&
                  hooks::Matches(kDrawCloth, kDrawClothBytes, std::size(kDrawClothBytes)) &&
                  hooks::Matches(0x0048E540, kRecordBytes, std::size(kRecordBytes)) &&
                  hooks::Detour(reinterpret_cast<void*>(kDrawRigid), &Hook_DrawRigid,
                                reinterpret_cast<void**>(&o_DrawRigid), "aura_glow: model draw") &&
                  hooks::Detour(reinterpret_cast<void*>(kDrawCloth), &Hook_DrawCloth,
                                reinterpret_cast<void**>(&o_DrawCloth), "aura_glow: cloth draw") &&
                  PatchCall(kEffectsCall, &EffectsThunk) && PatchCall(kCharactersCall, &CharactersThunk);
  if (!ok) {
    g_unusable = true;
    LOG("aura_glow: unavailable, the game code is not the known one");
    return;
  }
  g_installed = true;
  LOG("aura_glow: energy flames ready");
}

}  // namespace

void RepeatDraw(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, INT base, UINT min_index, UINT num_vertices, UINT start,
                UINT count) {
  const int player = g_player;
  if (GetCurrentThreadId() != g_tid) return;
  g_player = -1;  // the repeated draw comes through the same hook
  const bool body = player != glow::kHorse;
  g_report.draws += body;
  if (g_core.MaskBegin(dev, player, body ? g_glow[player].visible : 1.0f)) {
    dev->DrawIndexedPrimitive(type, base, min_index, num_vertices, start, count);
    g_core.MaskEnd(dev);
  } else {
    g_report.refused += body;
  }
  g_player = player;
}

void OnPresent(IDirect3DDevice9* dev) {
  const bool want = (config::Get().evolved_aura & 2) != 0;
  if (want) Install(dev);
  const bool on = want && g_installed && dev == g_dev;
  if (g_on && !on) {
    g_core.Release();
    g_core.ClearFailure();  // turning it off and on again is a new try
  }
  g_on = on;
  g_view = -1;
}

void OnBeforeReset() {
  if (g_installed) g_core.Release();
}

}  // namespace dw6::gfx::aura_glow
