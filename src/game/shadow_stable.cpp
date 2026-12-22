// Stable battle shadows (shadow_stable setting, docs/re/antialiasing.md §4).
//
// The battle shadow map is ksg2::CLSPShadowMapper (vtable 0x6E7608), a
// light-space perspective shadow map (LiSPSM). Every frame it re-fits a
// perspective-warped light frustum to the camera: the light-space axes turn
// with the camera's yaw, the warp changes with pitch and the fit box moves
// continuously, with no rounding. The texel grid therefore swims across the
// ground whenever the camera moves, which shows as shimmering shadow edges at
// any map size.
//
// With the setting on:
//  1. The LiSPSM gate threshold (+0x4C0, stock 0.99 from 0x6E7600) is set to 0
//     before vtable[3] (FUN_0066E260) and vtable[4] (FUN_0066E870) run, so
//     both take the game's own uniform path (light dir + world up basis, ortho
//     fit in FUN_00673530). Its axes are fixed in the world.
//  2. After vtable[4] has written the final light matrix (this+0x18, row
//     vectors: clip_j = p . m[j,4+j,8+j] + m[12+j]), the x/y extents are
//     quantised (steps of 2^(1/4), grow at once, shrink only below 0.6x) and
//     the centre is snapped to whole shadow-map texels. The z column (depth
//     range, bias) is left as the game fitted it. The caster pass
//     (FUN_00672E30) and the receiver bind (FUN_00674410) both read this+0x18
//     later, so they stay consistent.
// With it off the threshold is put back to 0.99 (stock).
// Both methods are thiscall with no stack arguments (plain ret at 0x66E79C /
// tail jmp 0x674360; 0x66E870 ret / tail jmp 0x6743B0) and read only ECX.
// The mapper is built by FUN_00410580 (0x4105FE call 0x66D9B0) from
// FUN_0040EE60, the battle shadow setup.
#include <windows.h>

#include <cmath>
#include <cstdint>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kVtable = 0x006E7608;
constexpr uintptr_t kSlotPrepare = kVtable + 3 * 4;  // 0x6E7614 -> 0x0066E260
constexpr uintptr_t kSlotFinish = kVtable + 4 * 4;   // 0x6E7618 -> 0x0066E870
constexpr uintptr_t kPrepare = 0x0066E260;
constexpr uintptr_t kFinish = 0x0066E870;
constexpr uint32_t kOffThreshold = 0x4C0;
constexpr uint32_t kOffMatrix = 0x18;
constexpr uint32_t kOffColourRt = 0x100;  // ksg2 texture wrapper, u16 width at +0x20
constexpr float kStockThreshold = 0.99f;

using PFN_Method = void(__fastcall*)(uint8_t* self);  // thiscall, no stack arguments, plain ret
PFN_Method g_prepare = nullptr;
PFN_Method g_finish = nullptr;

float g_extent[2] = {0, 0};  // quantised half extents, world units
bool g_logged_fit = false;
bool g_logged_skip = false;
// Latched in vtable[3] so vtable[4] of the same frame takes the same path
// (a toggle between the two would run the uniform fit without its prepare).
bool g_active = false;

void SetThreshold(uint8_t* self) {
  *reinterpret_cast<float*>(self + kOffThreshold) = g_active ? 0.0f : kStockThreshold;
}

uint32_t MapSize(uint8_t* self) {
  const uint8_t* rt = *reinterpret_cast<uint8_t**>(self + kOffColourRt);
  if (!rt) return 0;
  const uint32_t w = *reinterpret_cast<const uint16_t*>(rt + 0x20);
  return (w >= 256 && w <= 16384) ? w : 0;
}

float Quantise(float h) { return std::exp2(std::ceil(std::log2(h * 1.02f) * 4.0f) / 4.0f); }

void Stabilise(uint8_t* self) {
  float* m = reinterpret_cast<float*>(self + kOffMatrix);
  // Only the uniform (orthographic) result: no perspective column.
  if (std::fabs(m[3]) > 1e-6f || std::fabs(m[7]) > 1e-6f || std::fabs(m[11]) > 1e-6f ||
      std::fabs(m[15] - 1.0f) > 1e-4f) {
    if (!g_logged_skip) {
      g_logged_skip = true;
      LOG("shadow_stable: light matrix not orthographic (m3 %g m7 %g m11 %g m15 %g, light type %d): not snapped",
          m[3], m[7], m[11], m[15], *reinterpret_cast<int32_t*>(self + 0x104));
    }
    return;
  }
  const uint32_t size = MapSize(self);
  if (!size) {
    if (!g_logged_skip) {
      g_logged_skip = true;
      LOG("shadow_stable: shadow map size unreadable: not snapped");
    }
    return;
  }
  float u[2][3], h[2], c[2];
  for (int j = 0; j < 2; ++j) {
    const float ax = m[j], ay = m[4 + j], az = m[8 + j];
    const float len = std::sqrt(ax * ax + ay * ay + az * az);
    if (!(len > 1e-9f) || !std::isfinite(len)) return;
    h[j] = 1.0f / len;
    u[j][0] = ax * h[j];
    u[j][1] = ay * h[j];
    u[j][2] = az * h[j];
    c[j] = -m[12 + j] * h[j];  // centre along u_j, world units
    if (!std::isfinite(c[j])) return;
  }
  if (!g_logged_fit) {
    g_logged_fit = true;
    LOG("shadow_stable: first fit %ux%u map, half extents %.0f x %.0f, centre (%.0f, %.0f)", size, size, h[0], h[1],
        c[0], c[1]);
  }
  for (int j = 0; j < 2; ++j) {
    float& H = g_extent[j];
    if (H <= 0.0f || h[j] > H || h[j] < H * 0.6f) {
      const float old = H;
      H = Quantise(h[j]);
      static int changes = 0;
      if (++changes <= 32) LOG("shadow_stable: axis %d extent %.0f -> %.0f (fit %.0f)", j, old, H, h[j]);
    }
    const float texel = 2.0f * H / static_cast<float>(size);
    const float cs = std::floor(c[j] / texel + 0.5f) * texel;
    m[j] = u[j][0] / H;
    m[4 + j] = u[j][1] / H;
    m[8 + j] = u[j][2] / H;
    m[12 + j] = -cs / H;
  }
}

void __fastcall Hook_Prepare(uint8_t* self) {
  static bool first = true;
  if (first) {
    first = false;
    LOG("shadow_stable: mapper %p active, light type %d, setting %s", static_cast<void*>(self),
        *reinterpret_cast<int32_t*>(self + 0x104), config::Get().shadow_stable ? "on" : "off");
  }
  g_active = config::Get().shadow_stable != 0;
  SetThreshold(self);
  g_prepare(self);
}

void __fastcall Hook_Finish(uint8_t* self) {
  SetThreshold(self);
  g_finish(self);
  if (g_active) Stabilise(self);
}

}  // namespace

void InstallShadowStabiliser() {
  // Vtable slots still hold the stock methods, and the ctor still loads the
  // 0.99 threshold (66DA8A fld [0x6E7600]; 0x6E7600 = 0.99f).
  static const uint8_t sig_ctor[] = {0xD9, 0x05, 0x00, 0x76, 0x6E, 0x00, 0xD9, 0x96, 0xC0, 0x04, 0x00, 0x00};
  const auto slot3 = *reinterpret_cast<const uintptr_t*>(kSlotPrepare);
  const auto slot4 = *reinterpret_cast<const uintptr_t*>(kSlotFinish);
  if (slot3 != kPrepare || slot4 != kFinish || !hooks::Matches(0x0066DA8A, sig_ctor, sizeof(sig_ctor)) ||
      *reinterpret_cast<const float*>(0x006E7600) != kStockThreshold) {
    LOG("shadow_stable: signature mismatch, not installed");
    return;
  }
  g_prepare = reinterpret_cast<PFN_Method>(kPrepare);
  g_finish = reinterpret_cast<PFN_Method>(kFinish);
  const uintptr_t prepare = reinterpret_cast<uintptr_t>(&Hook_Prepare);
  const uintptr_t finish = reinterpret_cast<uintptr_t>(&Hook_Finish);
  hooks::WriteValue(kSlotPrepare, prepare);
  hooks::WriteValue(kSlotFinish, finish);
  LOG("shadow_stable: installed (currently %s)", config::Get().shadow_stable ? "on" : "off");
}

}  // namespace dw6::game
