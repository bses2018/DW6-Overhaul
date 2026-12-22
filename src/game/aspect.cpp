// Any aspect ratio + field of view (docs/re/aspect_ratio.md).
//
// The game builds a 2D canvas of width x "view height" from the resolution
// getters (resolution.cpp). The stock view height is the 16:9 height, so a
// taller back buffer is letterboxed and a wider one was never offered. With
// every site below verified, resolution.cpp reports view height = back-buffer
// height instead, so the 3D view, its render targets and the 2D canvas fill
// the back buffer at any shape, and this file puts things back in proportion:
//  - camera: the projection call gets the real aspect (menu scenes are built
//    for 16:9) and, on screens narrower than 16:9, a wider vertical FOV that
//    keeps the 16:9 horizontal view (extra view above and below). The FOV
//    setting scales it. Wider screens get the extra view at the sides.
//  - HUD and menus: sprites, quads, lines and clip rects are scaled about the
//    screen centre by fit (16:9 / ratio on one axis), so the 1280x720 layout
//    stays a centred 16:9 frame. Full-screen backdrops and the 256-px
//    background tiles keep their size. [Display] hud_mode = 1 stretches.
//  - world HUD (names / gauges over units): the camera's viewport matrix gets
//    the inverse fit, so after the sprite fit the markers land on their units;
//    the on-screen culling bounds of soldier and officer markers are widened
//    the same way.
//  - movies: the movie quad keeps 16:9 (movie_filter.cpp calls MovieFit, so
//    both the FSR 1 path and the stock quad are fitted).
//
// The logic is a port of DW6_ARFix by TLin-Y (patterns, the fit rules and the
// camera formula), rewritten for this DLL's fixed-address, verified-site style
// and made live (it follows the back buffer of every CreateDevice / Reset):
//
//   MIT License
//
//   Copyright (c) 2026 TLin-Y
//
//   Permission is hereby granted, free of charge, to any person obtaining a copy
//   of this software and associated documentation files (the "Software"), to deal
//   in the Software without restriction, including without limitation the rights
//   to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
//   copies of the Software, and to permit persons to whom the Software is
//   furnished to do so, subject to the following conditions:
//
//   The above copyright notice and this permission notice shall be included in all
//   copies or substantial portions of the Software.
//
//   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
//   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
//   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
//   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
//   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
//   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
//   SOFTWARE.
//
// (Also in THIRD_PARTY_NOTICES.md.)
#include "game/aspect.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "gfx/movie_filter.h"

namespace dw6::game::aspect {
namespace {

constexpr float kNative = 16.f / 9.f;
constexpr float kWidestFov = 2.96f;  // radians; the projection degenerates near pi
constexpr float kCanvasW = 1280.f, kCanvasH = 720.f;

// ---- sites (DW6_WIN.exe, PE timestamp 0x48B40000) ---------------------------------
// Each is the reference's pattern, checked at the one address where it occurs in this
// exe (each pattern was scanned over the whole image: exactly one hit), plus the rel32
// of every call that is redirected.
//
// Camera: FUN_00663090 (lens, ecx) takes its perspective branch when [esi+0x14C] == 0
// (0x66315D; the other branch calls FUN_00662F10 and is left alone), pushes the
// projection's arguments and calls FUN_00662E40 (7 dwords, `add esp,0x1c` after): [esp] = lens object (esi), [esp+4] = fov
// ([esi+0x88]), [esp+8] = aspect ([esi+0x8C]), then near/far/... The call at 0x66319B
// is redirected; in the thunk the return address adds 4: fov = [esp+8], aspect =
// [esp+0xC]. Only the stacked copies change, never the camera object. FUN_00662E40
// has no other caller.
constexpr uintptr_t kCameraPat = 0x00663187;
constexpr char kCameraBytes[] = "D9 86 8C 00 00 00 D9 5C 24 04 D9 86 88 00 00 00 D9 1C 24 56";
constexpr uintptr_t kCameraCall = 0x0066319B, kPerspective = 0x00662E40;
// HUD batcher entries (int3-padded function starts, only direct callers: sprite
// 0x5499C6/0x56628A/0x5663C6, quad 0x566536, line 0x566619; no pointer to any of them
// exists in the image). Register arguments at entry: sprite EAX = 4 corners (float
// x,y), quad ECX = 4 corners, both ESI = batcher (DAT_0075c650 layout: +0x08 screen
// descriptor, whose +0x18/+0x1C are the target size). Line: [esp+4..+0x10] = x0,y0,x1,y1.
// MinHook relocates the first 7 / 7 / 6 bytes (sub esp + movss / mov).
constexpr uintptr_t kSprite = 0x006272A0;
constexpr char kSpriteBytes[] = "83 EC 30 F3 0F 10 00 D9 44 24 3C 0F 5A C8";
constexpr uintptr_t kQuad = 0x00627130;
constexpr char kQuadBytes[] = "83 EC 34 F3 0F 10 01 0F 5A C8";
constexpr uintptr_t kLine = 0x006277D0;
constexpr char kLineBytes[] = "8B 86 A0 00 00 00 03 86 A4 00 00 00 57 3D FE 03 00 00 BF 02 00 00 00 7F 08";
// Clip rect: FUN_005677A0 builds int {x, y, w, h} at [esp+0x18] from canvas units
// (x * width / 1280 + ..., y * view height / 720), sets ESI to it (0x5678A8), and
// passes it to FUN_00405430 at 0x5678BA (`mov edx,esi; push edx; mov ecx,ebx; call`).
// The reference edits it 3 bytes earlier; ESI and the rect are the same at the call.
// FUN_00405430's other callers (0x4085A8, 0x4088BC: resolution change) are untouched.
constexpr uintptr_t kClipPat = 0x005678A8;
constexpr char kClipBytes[] = "8D 74 24 18 89 44 24 24 E8 ?? ?? ?? ?? 8B D6 52 8B CB";
constexpr uintptr_t kClipCall = 0x005678BA, kSetClip = 0x00405430;
// World HUD: FUN_00412350 (camera update, esi = player camera) writes the 16 floats of
// the viewport matrix at camera+0x198 through EAX (0x41242F `lea eax,[esi+0x198]`),
// the last at 0x4124F1, then calls FUN_00411040 (matrix multiply into camera+0x1D8)
// at 0x4124F6. Redirected there: EAX is still camera+0x198 and every store is done.
// Camera +0x218 viewport origin, +0x220 viewport size (also read at 0x41241F).
constexpr uintptr_t kWorldPat = 0x004124F1;
constexpr char kWorldBytes[] = "F3 0F 11 40 10 E8 ?? ?? ?? ?? 83 C4 14 5E 8B E5 5D C3";
constexpr uintptr_t kWorldCall = 0x004124F6, kMatMul = 0x00411040;
// Marker culling in FUN_00562060 (sub esp,0x158 + 4 pushes; [esp+0x18] = player
// camera = [0x75C414] + 0x38 + 0x280 * split index (0x5620C6), [esp+0xAC] / [esp+0xB4]
// = camera +0x220 / +0x224 (0x5620B5 / 0x562100), the high bounds; XMM7 = 0, the low
// bound (xorps at 0x56208A / 0x562536 / 0x562A3C)). Soldier test at 0x562437, officer
// test at 0x562AB3; the stack is balanced at both (the 3 pushes at 0x562961 are
// popped at 0x5629FB). Each site's 7 bytes (comiss + cvtss2sd) become `jmp thunk` +
// 2 nops; the thunk runs the handler, then the two displaced instructions (comiss
// last of the flag writers: its flags feed the `ja` that follows), then jumps back.
// No branch in the image targets the displaced bytes.
constexpr uintptr_t kSoldier = 0x00562437;
constexpr char kSoldierBytes[] =
    "0F 2F FA F3 0F 5A C9 F2 0F 59 E5 F2 0F 59 C1 66 0F 5A DB F2 0F 5A E4 66 0F 5A C0 F3 0F 11 54 24 78";
constexpr uintptr_t kOfficer = 0x00562AB3;
constexpr char kOfficerBytes[] =
    "0F 2F F9 F3 0F 5A DB F2 0F 59 D4 F2 0F 59 D8 F2 0F 5A D2 F2 0F 5A C3 0F 87 ?? ?? ?? ?? F3 0F 5A 9C 24 AC 00 00 "
    "00";
constexpr size_t kBoundsDisplaced = 7;

// Trampolines / continuation addresses the thunks jump through.
uintptr_t g_perspective = kPerspective;
uintptr_t g_set_clip = kSetClip;
uintptr_t g_mat_mul = kMatMul;
void* g_tramp_sprite = nullptr;
void* g_tramp_quad = nullptr;
void* g_tramp_line = nullptr;
uintptr_t g_soldier_back = kSoldier + kBoundsDisplaced;
uintptr_t g_officer_back = kOfficer + kBoundsDisplaced;

enum Hook : uint32_t {
  kHookCamera = 1u << 0,
  kHookSprite = 1u << 1,
  kHookQuad = 1u << 2,
  kHookLine = 1u << 3,
  kHookClip = 1u << 4,
  kHookWorld = 1u << 5,
  kHookSoldier = 1u << 6,
  kHookOfficer = 1u << 7,
  kHookHudAll = kHookSprite | kHookQuad | kHookLine | kHookClip | kHookWorld | kHookSoldier | kHookOfficer,
};
uint32_t g_hooks = 0;
bool g_active = false;

// Live screen state (render thread; DW6 creates the device and draws on its one thread).
struct Screen {
  uint32_t bb_w = 0, bb_h = 0;
  float w = 0.f, h = 0.f;
  float ratio = kNative;  // what the camera is fitted to (16:9 while letterboxed)
  float fit_x = 1.f, fit_y = 1.f;
};
Screen g_screen;

struct Pt {
  float x, y;
};

// Registers as the thunks leave them on the stack (see DW6_CALL_WITH_REGS).
struct Regs {
  float xmm[8][4];  // xmm0..xmm7
  uint32_t eflags;
  uint32_t edi, esi, ebp, esp, ebx, edx, ecx, eax;  // pushad order; esp = esp at thunk entry
};
static_assert(sizeof(Regs) == 0x80 + 4 + 32, "Regs must mirror the thunk's stack");

// ---- verification ------------------------------------------------------------------------
bool MatchPattern(uintptr_t at, const char* pattern) {
  const auto* p = reinterpret_cast<const uint8_t*>(at);
  for (const char* s = pattern; *s;) {
    if (*s == ' ') {
      ++s;
      continue;
    }
    if (s[0] == '?') {
      s += 2;
      ++p;
      continue;
    }
    const auto hex = [](char c) { return c <= '9' ? c - '0' : (c | 0x20) - 'a' + 10; };
    if (*p++ != static_cast<uint8_t>(hex(s[0]) * 16 + hex(s[1]))) return false;
    s += 2;
  }
  return true;
}

bool CallsTo(uintptr_t site, uintptr_t target) {
  return *reinterpret_cast<const uint8_t*>(site) == 0xE8 &&
         *reinterpret_cast<const int32_t*>(site + 1) == static_cast<int32_t>(target - (site + 5));
}

bool RedirectCall(uintptr_t site, void* thunk) {
  return hooks::WriteValue(site + 1, static_cast<int32_t>(reinterpret_cast<uintptr_t>(thunk) - (site + 5)));
}

bool JumpFrom(uintptr_t site, void* thunk, size_t length) {
  uint8_t code[16];
  code[0] = 0xE9;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(thunk) - (site + 5));
  std::memcpy(code + 1, &rel, 4);
  for (size_t i = 5; i < length; ++i) code[i] = 0x90;
  return hooks::WriteMemory(reinterpret_cast<void*>(site), code, length);
}

// ---- fit helpers (the reference's rules) --------------------------------------------------
float ScaleFromCenter(float value, float length, float scale) { return (value - length / 2) * scale + length / 2; }

// The HUD fit: 1,1 when stretching, letterboxed (legacy) or 16:9.
bool HudFit(float* fx, float* fy) {
  if (!g_active || config::Get().hud_mode == 1) return false;
  *fx = g_screen.fit_x;
  *fy = g_screen.fit_y;
  return *fx != 1.f || *fy != 1.f;
}

constexpr float kEdgeTolerance = 1.0f;
constexpr float kBackdropShare = 0.2f;
constexpr float kLargestBackdrop = 1.1f;

struct Span {
  float low, high;
  bool MatchesScreen(float length) const {
    return low <= kEdgeTolerance && high >= length - kEdgeTolerance && high - low <= length * kLargestBackdrop;
  }
  bool IsBackdropSide(float length) const {
    return low <= kEdgeTolerance || high >= length - kEdgeTolerance || high - low >= length * kBackdropShare;
  }
};

Span SpanX(const Pt* p, int n) {
  Span s{p[0].x, p[0].x};
  for (int i = 1; i < n; ++i) s = {(std::min)(s.low, p[i].x), (std::max)(s.high, p[i].x)};
  return s;
}
Span SpanY(const Pt* p, int n) {
  Span s{p[0].y, p[0].y};
  for (int i = 1; i < n; ++i) s = {(std::min)(s.low, p[i].y), (std::max)(s.high, p[i].y)};
  return s;
}

// A quad that spans the screen on one axis and touches an edge (or is large) on the
// other: a backdrop / fade / full-screen pass. Its on-edge corners stay put.
bool IsBackdrop(const Pt* p, int n) {
  const Span x = SpanX(p, n), y = SpanY(p, n);
  return (x.MatchesScreen(g_screen.w) && y.IsBackdropSide(g_screen.h)) ||
         (y.MatchesScreen(g_screen.h) && x.IsBackdropSide(g_screen.w));
}

// Menu backgrounds are tiled from 256x256 canvas-unit cells; they keep tiling the screen.
bool IsTileSide(Span side, float canvas, float screen) {
  constexpr float kTile = 256.0f, kTolerance = 0.1f;
  const float low = side.low * canvas / screen, high = side.high * canvas / screen;
  return std::fabs(high - low - kTile) < kTolerance && std::fabs(std::remainder(low, kTile)) < kTolerance;
}
bool IsBackgroundTile(const Pt* p, int n) {
  return IsTileSide(SpanX(p, n), kCanvasW, g_screen.w) && IsTileSide(SpanY(p, n), kCanvasH, g_screen.h);
}

float FitPosition(float value, float length, float scale, bool stays_on_edge) {
  const bool on_edge = value <= kEdgeTolerance || value >= length - kEdgeTolerance;
  return stays_on_edge && on_edge ? value : ScaleFromCenter(value, length, scale);
}

void FitPoints(Pt* p, int n, float fx, float fy) {
  const bool backdrop = IsBackdrop(p, n);
  for (int i = 0; i < n; ++i) {
    p[i].x = FitPosition(p[i].x, g_screen.w, fx, backdrop);
    p[i].y = FitPosition(p[i].y, g_screen.h, fy, backdrop);
  }
}

// Only batches drawn to the back buffer (or with no target): render-to-texture HUD
// pieces (minimap and the like) keep their own coordinates.
bool DrawsToScreen(uintptr_t batcher) {
  const auto target = *reinterpret_cast<const uintptr_t*>(batcher + 0x08);
  if (!target) return true;
  return *reinterpret_cast<const uint32_t*>(target + 0x18) == g_screen.bb_w &&
         *reinterpret_cast<const uint32_t*>(target + 0x1C) == g_screen.bb_h;
}

void FitCorners(uintptr_t corners, uintptr_t batcher) {
  float fx, fy;
  if (!corners || !batcher || !HudFit(&fx, &fy)) return;
  auto* p = reinterpret_cast<Pt*>(corners);
  if (DrawsToScreen(batcher) && !IsBackgroundTile(p, 4)) FitPoints(p, 4, fx, fy);
}

Pt UndoFit(Pt at, Pt viewport, float fx, float fy) {
  return {ScaleFromCenter(viewport.x + at.x, g_screen.w, 1.f / fx) - viewport.x,
          ScaleFromCenter(viewport.y + at.y, g_screen.h, 1.f / fy) - viewport.y};
}

bool Near(float a, float b) { return std::fabs(a - b) < 0.01f; }

// ---- handlers (called by the thunks with the saved registers) -------------------------------
void __cdecl OnCamera(Regs* r) {
  if (g_screen.w <= 0.f) return;
  auto* lens = reinterpret_cast<float*>(r->esp + 8);  // [0] fov, [1] aspect
  const float ratio = g_screen.ratio;
  const bool battle = Near(lens[1], ratio) || Near(lens[1], 2.f * ratio);  // 2x: split screen halves
  const bool menu_scene = Near(lens[1], kNative);
  if (!battle && !menu_scene) return;  // render-to-texture views with their own shape
  const float keep_width = (std::max)(1.f, kNative / ratio);
  const float scale = std::clamp(config::Get().fov_scale, 0.5f, 2.f);
  if (keep_width != 1.f || scale != 1.f)
    lens[0] = (std::min)(2.f * std::atan(std::tan(lens[0] / 2.f) * keep_width) * scale, kWidestFov);
  if (!battle) lens[1] = ratio;
}

void __cdecl OnSprite(Regs* r) { FitCorners(r->eax, r->esi); }
void __cdecl OnQuad(Regs* r) { FitCorners(r->ecx, r->esi); }

void __cdecl OnLine(Regs* r) {
  float fx, fy;
  if (HudFit(&fx, &fy)) FitPoints(reinterpret_cast<Pt*>(r->esp + 4), 2, fx, fy);
}

void __cdecl OnClip(Regs* r) {
  float fx, fy;
  if (!r->esi || !HudFit(&fx, &fy)) return;
  auto* rect = reinterpret_cast<int32_t*>(r->esi);  // x, y, width, height
  Pt c[2] = {{static_cast<float>(rect[0]), static_cast<float>(rect[1])},
             {static_cast<float>(rect[0] + rect[2]), static_cast<float>(rect[1] + rect[3])}};
  FitPoints(c, 2, fx, fy);
  rect[0] = std::lround(c[0].x);
  rect[1] = std::lround(c[0].y);
  rect[2] = std::lround(c[1].x) - rect[0];
  rect[3] = std::lround(c[1].y) - rect[1];
}

void __cdecl OnWorldHud(Regs* r) {
  float fx, fy;
  if (!r->eax || !HudFit(&fx, &fy)) return;
  auto* m = reinterpret_cast<float*>(r->eax);  // camera+0x198, row-major 4x4
  const auto camera = r->eax - 0x198;
  const Pt viewport = *reinterpret_cast<const Pt*>(camera + 0x218);
  m[0] /= fx;   // [0][0]
  m[5] /= fy;   // [1][1]
  const Pt centre = UndoFit({m[12], m[13]}, viewport, fx, fy);  // [3][0], [3][1]
  m[12] = centre.x;
  m[13] = centre.y;
}

void __cdecl OnBounds(Regs* r) {
  float fx, fy;
  if (!HudFit(&fx, &fy)) return;
  const auto camera = *reinterpret_cast<const uintptr_t*>(r->esp + 0x18);
  if (!camera) return;
  const Pt viewport = *reinterpret_cast<const Pt*>(camera + 0x218);
  const Pt size = *reinterpret_cast<const Pt*>(camera + 0x220);
  const Pt low = UndoFit({0.f, 0.f}, viewport, fx, fy), high = UndoFit(size, viewport, fx, fy);
  r->xmm[7][0] = (std::min)(low.x, low.y);
  *reinterpret_cast<float*>(r->esp + 0xAC) = high.x;
  *reinterpret_cast<float*>(r->esp + 0xB4) = high.y;
}

// ---- thunks ---------------------------------------------------------------------------------
// Saves every general register, EFLAGS and XMM0-7 as a Regs block, calls handler(Regs*), and
// restores them (with the handler's edits; ESP is not restored from the block). The x87
// stack is empty at every site (call boundaries / SSE-only code), so the handlers may use it.
#define DW6_CALL_WITH_REGS(handler)   \
  __asm pushad                        \
  __asm pushfd                        \
  __asm sub esp, 0x80                 \
  __asm movups [esp], xmm0            \
  __asm movups [esp + 0x10], xmm1     \
  __asm movups [esp + 0x20], xmm2     \
  __asm movups [esp + 0x30], xmm3     \
  __asm movups [esp + 0x40], xmm4     \
  __asm movups [esp + 0x50], xmm5     \
  __asm movups [esp + 0x60], xmm6     \
  __asm movups [esp + 0x70], xmm7     \
  __asm push esp                      \
  __asm call handler                  \
  __asm add esp, 4                    \
  __asm movups xmm0, [esp]            \
  __asm movups xmm1, [esp + 0x10]     \
  __asm movups xmm2, [esp + 0x20]     \
  __asm movups xmm3, [esp + 0x30]     \
  __asm movups xmm4, [esp + 0x40]     \
  __asm movups xmm5, [esp + 0x50]     \
  __asm movups xmm6, [esp + 0x60]     \
  __asm movups xmm7, [esp + 0x70]     \
  __asm add esp, 0x80                 \
  __asm popfd                         \
  __asm popad

// Redirected calls: the return address is on the stack; continue into the original callee.
__declspec(naked) void Thunk_Camera() {
  DW6_CALL_WITH_REGS(OnCamera)
  __asm jmp dword ptr [g_perspective]
}
__declspec(naked) void Thunk_Clip() {
  DW6_CALL_WITH_REGS(OnClip)
  __asm jmp dword ptr [g_set_clip]
}
__declspec(naked) void Thunk_WorldHud() {
  DW6_CALL_WITH_REGS(OnWorldHud)
  __asm jmp dword ptr [g_mat_mul]
}
// MinHook entry detours: continue into the trampoline (relocated prologue).
__declspec(naked) void Thunk_Sprite() {
  DW6_CALL_WITH_REGS(OnSprite)
  __asm jmp dword ptr [g_tramp_sprite]
}
__declspec(naked) void Thunk_Quad() {
  DW6_CALL_WITH_REGS(OnQuad)
  __asm jmp dword ptr [g_tramp_quad]
}
__declspec(naked) void Thunk_Line() {
  DW6_CALL_WITH_REGS(OnLine)
  __asm jmp dword ptr [g_tramp_line]
}
// Jumped to (not called): Regs.esp is the game's esp. Displaced instructions run last.
__declspec(naked) void Thunk_Soldier() {
  DW6_CALL_WITH_REGS(OnBounds)
  __asm comiss xmm7, xmm2
  __asm cvtss2sd xmm1, xmm1
  __asm jmp dword ptr [g_soldier_back]
}
__declspec(naked) void Thunk_Officer() {
  DW6_CALL_WITH_REGS(OnBounds)
  __asm comiss xmm7, xmm1
  __asm cvtss2sd xmm3, xmm3
  __asm jmp dword ptr [g_officer_back]
}
#undef DW6_CALL_WITH_REGS

std::string HookNames(uint32_t mask) {
  static const char* kNames[] = {"camera", "sprites", "quads", "lines", "clips", "world-hud", "soldier-bounds",
                                 "officer-bounds"};
  std::string s;
  for (int i = 0; i < 8; ++i)
    if (mask & (1u << i)) s += (s.empty() ? "" : ",") + std::string(kNames[i]);
  return s.empty() ? "none" : s;
}

}  // namespace

bool Install() {
  static bool done = false;
  if (done) return g_active;
  done = true;

  const bool camera = MatchPattern(kCameraPat, kCameraBytes) && CallsTo(kCameraCall, kPerspective);
  bool hud = true;
  const struct {
    const char* name;
    bool ok;
  } checks[] = {
      {"sprites", MatchPattern(kSprite, kSpriteBytes)},
      {"quads", MatchPattern(kQuad, kQuadBytes)},
      {"lines", MatchPattern(kLine, kLineBytes)},
      {"clips", MatchPattern(kClipPat, kClipBytes) && CallsTo(kClipCall, kSetClip)},
      {"world-hud", MatchPattern(kWorldPat, kWorldBytes) && CallsTo(kWorldCall, kMatMul)},
      {"soldier-bounds", MatchPattern(kSoldier, kSoldierBytes)},
      {"officer-bounds", MatchPattern(kOfficer, kOfficerBytes)},
  };
  for (const auto& c : checks) {
    if (!c.ok) LOG("aspect: %s site mismatch, not applied", c.name);
    hud &= c.ok;
  }
  if (!camera) LOG("aspect: camera site mismatch, not applied (no FOV setting)");

  if (camera && RedirectCall(kCameraCall, &Thunk_Camera)) g_hooks |= kHookCamera;
  // The HUD set is all or nothing: a partial fit would misplace HUD pieces.
  if (camera && hud) {
    if (hooks::Detour(reinterpret_cast<void*>(kSprite), &Thunk_Sprite, &g_tramp_sprite, "aspect sprites"))
      g_hooks |= kHookSprite;
    if (hooks::Detour(reinterpret_cast<void*>(kQuad), &Thunk_Quad, &g_tramp_quad, "aspect quads"))
      g_hooks |= kHookQuad;
    if (hooks::Detour(reinterpret_cast<void*>(kLine), &Thunk_Line, &g_tramp_line, "aspect lines"))
      g_hooks |= kHookLine;
    if (RedirectCall(kClipCall, &Thunk_Clip)) g_hooks |= kHookClip;
    if (RedirectCall(kWorldCall, &Thunk_WorldHud)) g_hooks |= kHookWorld;
    if (JumpFrom(kSoldier, &Thunk_Soldier, kBoundsDisplaced)) g_hooks |= kHookSoldier;
    if (JumpFrom(kOfficer, &Thunk_Officer, kBoundsDisplaced)) g_hooks |= kHookOfficer;
  } else if (!hud) {
    LOG("aspect: HUD sites incomplete; keeping the 16:9 letterbox");
  }
  // Every handler is a no-op while fit is 1 (inactive), so a partial install is harmless.
  g_active = (g_hooks & kHookCamera) && (g_hooks & kHookHudAll) == kHookHudAll;
  LOG("aspect: installed %s -> %s", HookNames(g_hooks).c_str(),
      g_active ? "full view at any aspect ratio" : "16:9 letterbox (legacy)");
  return g_active;
}

bool Active() { return g_active; }

void OnBackBuffer(uint32_t width, uint32_t height) {
  if (!width || !height) {
    LOG("aspect: back buffer size unknown (%ux%u), fit unchanged", width, height);
    return;
  }
  Screen s;
  s.bb_w = width;
  s.bb_h = height;
  s.w = static_cast<float>(width);
  s.h = static_cast<float>(height);
  const float ratio = s.w / s.h;
  if (g_active) {
    s.ratio = ratio;
    if (ratio < kNative - 0.001f) s.fit_y = ratio / kNative;
    else if (ratio > kNative + 0.001f) s.fit_x = kNative / ratio;
  }  // else: the game letterboxes to 16:9 itself; camera sees 16:9, nothing is fitted
  g_screen = s;
  const DW6OV_Settings& cfg = config::Get();
  LOG("aspect: back buffer %ux%u ratio %.4f (%s) fit %.4f x %.4f; HUD %s; FOV x%.2f; hooks %s; movies %s", width,
      height, ratio, g_active ? "full view" : "letterboxed to 16:9", s.fit_x, s.fit_y,
      cfg.hud_mode == 1 ? "stretched" : "16:9 centred", cfg.fov_scale, HookNames(g_hooks).c_str(),
      gfx::movie_filter::Hooked() ? (g_active ? "fitted to 16:9" : "stock") : "NOT hooked (stretched)");
}

void MovieFit(float* fx, float* fy) {
  *fx = g_active ? g_screen.fit_x : 1.f;
  *fy = g_active ? g_screen.fit_y : 1.f;
}

void ScreenSize(float* w, float* h) {
  *w = g_screen.w;
  *h = g_screen.h;
}

}  // namespace dw6::game::aspect
