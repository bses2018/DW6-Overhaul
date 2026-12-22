// In-game resolution menu: replaces the 11 hard-coded 2008-era modes with a
// modern list so resolution is chosen in the game's own Display menu.
//
// With the aspect-ratio sites verified (aspect.cpp, docs/re/aspect_ratio.md),
// the "view height" getter returns the full back-buffer height: the 3D view
// fills any shape (ultrawide, 32:9, 16:10, Steam Deck) and the HUD, menus and
// movies stay a centred 16:9 frame. Otherwise the stock behaviour is kept: the
// game renders a 16:9 image, letterboxed when the back buffer is taller, and
// wider modes are clamped to 16:9.
//
// The menu has exactly 11 slots (cfg +0x241 u8[11], +0x24C u32[11], +0x278
// u32[11], back to back; indices bounded by `cmp 0xa` in the getters), so the
// list is curated; slot 0 is the exact desktop size, whatever its shape.
#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/aspect.h"
#include "game/game.h"

namespace dw6::game {
namespace {

DisplayMode g_modes[kModeCount];
char* g_labels[kModeCount];

// Slots 1-10 (list version 2). Ascending width: the game's windowed-mode check
// (FUN_00407f00) walks the slots from 10 down and keeps the first that fits the
// desktop. Pixel budget: the largest, 5120x2880 (14.7 MP), was already offered
// for supersampling a 4K screen; 7680x2160 (16.6 MP) is left to the Native slot of
// a desktop that size, and 8K (33 MP) is out: DW6 is a 32-bit process and its
// screen-size render targets would risk the address space. Dropped from version
// 1: 1280x720, 1600x900, 2560x1600, 3200x1800, 3840x2400 (Native covers a
// desktop of any of them). Index stability: MigrateSavedIndex.
constexpr struct {
  uint32_t w, h;
} kFixedModes[kModeCount - 1] = {
    {1280, 800},   // 16:10, Steam Deck
    {1920, 1080},  // 16:9
    {1920, 1200},  // 16:10
    {2560, 1080},  // 21:9 (64:27)
    {2560, 1440},  // 16:9
    {3440, 1440},  // 21:9 (43:18)
    {3840, 1080},  // 32:9
    {3840, 2160},  // 16:9 4K
    {5120, 1440},  // 32:9
    {5120, 2880},  // 16:9 5K (supersampling on 4K)
};
constexpr uint32_t kModeListVersion = 2;

void BuildModeList(bool full_view) {
  // Slot 0 is the desktop resolution so "native" is always selectable.
  int dw = GetSystemMetrics(SM_CXSCREEN), dh = GetSystemMetrics(SM_CYSCREEN);
  auto fill = [full_view](DisplayMode& m, uint32_t w, uint32_t h, const char* prefix) {
    if (!full_view && w * 9 > h * 16) w = (h * 16) / 9;  // legacy: the largest 16:9 that fits
    m.width = w;
    m.height = h;
    // Full view: the whole back buffer. Legacy: a 16:9 viewport, letterboxed.
    m.view_height = full_view ? h : std::min<uint32_t>(h, (w * 9) / 16);
    std::snprintf(m.label, sizeof(m.label), "%s%ux%u", prefix, w, h);
  };
  fill(g_modes[0], dw, dh, "Native ");
  for (int i = 1; i < kModeCount; ++i) fill(g_modes[i], kFixedModes[i - 1].w, kFixedModes[i - 1].h, "");
}

const DisplayMode& ModeFromOptions(const uint8_t* options) {
  uint32_t idx = *reinterpret_cast<const uint32_t*>(options + addr::OptResolutionIndex);
  return g_modes[idx < kModeCount ? idx : 0];
}

// ---- replacements for the EAX-convention getters -------------------------
extern "C" uint32_t __cdecl ResWidth(const uint8_t* o) { return ModeFromOptions(o).width; }
extern "C" uint32_t __cdecl ResHeight(const uint8_t* o) { return ModeFromOptions(o).height; }
extern "C" uint32_t __cdecl ResViewHeight(const uint8_t* o) { return ModeFromOptions(o).view_height; }

// The originals take the options pointer in EAX, return in EAX and touch no
// other register, so preserve ECX/EDX around the C call.
#define EAX_GETTER(name, impl)                     \
  __declspec(naked) void name() {                  \
    __asm push ecx                                 \
    __asm push edx                                 \
    __asm push eax                                 \
    __asm call impl                                \
    __asm add esp, 4                               \
    __asm pop edx                                  \
    __asm pop ecx                                  \
    __asm ret                                      \
  }
EAX_GETTER(Hook_ResWidth, ResWidth)
EAX_GETTER(Hook_ResHeight, ResHeight)
EAX_GETTER(Hook_ResViewHeight, ResViewHeight)

void* g_orig_fill = nullptr;
void* g_orig_w = nullptr;
void* g_orig_h = nullptr;
void* g_orig_vh = nullptr;

// cfg layout (display settings object): +0x241 u8 available[11],
// +0x24C u32 width[11], +0x278 u32 height[11].
// Saved games store the menu index. Indices meant the stock list before the
// mod was installed (resolution_migrated = 0), or this mod's list version 1
// (resolution_migrated = 1, no resolution_list), so translate once (old w/h ->
// matching slot of the current list, else native) and remember that in
// dw6overhaul.ini. Slot 0 (native) stays slot 0.
void MigrateSavedIndex() {
  static bool done = false;
  if (done) return;
  done = true;
  const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
  if (GetPrivateProfileIntW(L"Internal", L"resolution_list", 0, ini.c_str()) >= static_cast<int>(kModeListVersion))
    return;
  const bool from_v1 = GetPrivateProfileIntW(L"Internal", L"resolution_migrated", 0, ini.c_str()) != 0;
  static const uint32_t stock_w[kModeCount] = {640, 800, 1024, 1280, 1280, 1280, 1280, 1600, 1600, 1920, 1920};
  static const uint32_t stock_h[kModeCount] = {480, 600, 768, 720, 768, 960, 1024, 900, 1200, 1080, 1200};
  static const uint32_t v1_w[kModeCount] = {0, 1280, 1600, 1920, 1920, 2560, 2560, 3200, 3840, 3840, 5120};
  static const uint32_t v1_h[kModeCount] = {0, 720, 900, 1080, 1200, 1440, 1600, 1800, 2160, 2400, 2880};
  const uint32_t* old_w = from_v1 ? v1_w : stock_w;
  const uint32_t* old_h = from_v1 ? v1_h : stock_h;
  auto* idx = reinterpret_cast<uint32_t*>(addr::OptionsSingleton + addr::OptResolutionIndex);
  uint32_t from = *idx < kModeCount ? *idx : 0, to = 0;
  for (int i = 1; i < kModeCount; ++i)
    if (g_modes[i].width == old_w[from] && g_modes[i].height == old_h[from]) to = i;
  LOG("resolution: migrating saved index %u (%s list, %ux%u) -> %u (%s)", from, from_v1 ? "overhaul v1" : "stock",
      old_w[from], old_h[from], to, g_modes[to].label);
  *idx = to;
  WritePrivateProfileStringW(L"Internal", L"resolution_migrated", L"1", ini.c_str());
  WritePrivateProfileStringW(L"Internal", L"resolution_list", std::to_wstring(kModeListVersion).c_str(), ini.c_str());
}

// FUN_004085f0 (window-mode switch) has inlined copies of the width and view-height
// getters (switch on [options+0xD0] with the stock immediates, jump tables 0x4089C8 /
// 0x4089F4) for the rect {x, y, width, view height} it passes to FUN_00405430. Our
// detoured getters do not see them, so they reported stock sizes for our slots. Each
// `mov eax,[eax+0xD0]` (EAX = options, just returned by FUN_0060e550) becomes
// `call getter` + `jmp` to the store that follows the switch; the getters take EAX
// and return EAX like the inlined code. Nothing branches into the replaced bytes.
void PatchInlinedGetters() {
  struct Site {
    uintptr_t at, getter, resume;
    const char* name;
  };
  static const Site kSites[] = {{0x408834, addr::ResolutionWidth, 0x40886E, "width"},
                                {0x408877, addr::ResolutionViewH, 0x4088B1, "view height"}};
  static const uint8_t sig_w[] = {0x8B, 0x80, 0xD0, 0x00, 0x00, 0x00, 0x83, 0xF8, 0x0A, 0x77, 0x2A,
                                  0xFF, 0x24, 0x85, 0xC8, 0x89, 0x40, 0x00};
  static const uint8_t sig_h[] = {0x8B, 0x80, 0xD0, 0x00, 0x00, 0x00, 0x83, 0xF8, 0x0A, 0x77, 0x2A,
                                  0xFF, 0x24, 0x85, 0xF4, 0x89, 0x40, 0x00};
  // The stores the switch falls into: mov [esp+0x18],eax / lea edx,[esp+0x10] + mov [esp+0x20],eax.
  static const uint8_t sig_rw[] = {0x89, 0x44, 0x24, 0x18};
  static const uint8_t sig_rh[] = {0x8D, 0x54, 0x24, 0x10};
  if (!hooks::Matches(kSites[0].at, sig_w, sizeof(sig_w)) || !hooks::Matches(kSites[1].at, sig_h, sizeof(sig_h)) ||
      !hooks::Matches(kSites[0].resume, sig_rw, sizeof(sig_rw)) ||
      !hooks::Matches(kSites[1].resume, sig_rh, sizeof(sig_rh))) {
    LOG("resolution: inlined getters in FUN_004085f0 mismatch, left alone");
    return;
  }
  for (const Site& s : kSites) {
    uint8_t code[7] = {0xE8, 0, 0, 0, 0, 0xEB, 0};
    const auto rel = static_cast<int32_t>(s.getter - (s.at + 5));
    std::memcpy(code + 1, &rel, 4);
    code[6] = static_cast<uint8_t>(s.resume - (s.at + 7));
    hooks::WriteMemory(reinterpret_cast<void*>(s.at), code, sizeof(code));
  }
  LOG("resolution: inlined width / view-height getters in FUN_004085f0 routed to the getters");
}

void __stdcall Hook_FillResolutionTable(uint8_t* cfg, void* /*IDirect3D9*/) {
  MigrateSavedIndex();
  for (int i = 0; i < kModeCount; ++i) {
    // Every mode is offered: modes the monitor cannot display natively are
    // rendered at that size and scaled to the window by the D3D9 layer
    // (i.e. supersampling).
    cfg[0x241 + i] = 1;
    *reinterpret_cast<uint32_t*>(cfg + 0x24C + i * 4) = g_modes[i].width;
    *reinterpret_cast<uint32_t*>(cfg + 0x278 + i * 4) = g_modes[i].height;
  }
}

}  // namespace

const DisplayMode& Mode(int index) { return g_modes[std::clamp(index, 0, kModeCount - 1)]; }

bool CurrentMode(DisplayMode* out) {
  if (!IsSupportedBuild()) return false;
  *out = ModeFromOptions(reinterpret_cast<const uint8_t*>(addr::OptionsSingleton));
  return true;
}

void InstallResolutionPatches() {
  static const uint8_t sig_fill[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x51, 0x53, 0x56, 0x33, 0xC0, 0x57};
  static const uint8_t sig_get[] = {0x8B, 0x80, 0xD0, 0x00, 0x00, 0x00, 0x83, 0xF8, 0x0A, 0x77};
  if (!hooks::Matches(addr::FillResolutionTable, sig_fill, sizeof(sig_fill)) ||
      !hooks::Matches(addr::ResolutionWidth, sig_get, sizeof(sig_get)) ||
      !hooks::Matches(addr::ResolutionViewH, sig_get, sizeof(sig_get)) ||
      !hooks::Matches(addr::ResolutionHeight, sig_get, sizeof(sig_get))) {
    LOG("resolution: signature mismatch, menu patch skipped");
    return;
  }
  const bool full_view = aspect::Install();
  BuildModeList(full_view);
  PatchInlinedGetters();
  for (int i = 0; i < kModeCount; ++i) {
    g_labels[i] = g_modes[i].label;
    LOG("resolution: slot %d = %ux%u (viewport %u)", i, g_modes[i].width, g_modes[i].height,
        g_modes[i].view_height);
  }
  hooks::WriteMemory(reinterpret_cast<void*>(addr::ResolutionLabels), g_labels, sizeof(g_labels));
  hooks::Detour(reinterpret_cast<void*>(addr::FillResolutionTable), &Hook_FillResolutionTable, &g_orig_fill,
                "FillResolutionTable");
  hooks::Detour(reinterpret_cast<void*>(addr::ResolutionWidth), &Hook_ResWidth, &g_orig_w, "ResolutionWidth");
  hooks::Detour(reinterpret_cast<void*>(addr::ResolutionHeight), &Hook_ResHeight, &g_orig_h, "ResolutionHeight");
  hooks::Detour(reinterpret_cast<void*>(addr::ResolutionViewH), &Hook_ResViewHeight, &g_orig_vh,
                "ResolutionViewHeight");
}

bool IsSupportedBuild() {
  static int cached = -1;
  if (cached < 0) {
    auto* base = reinterpret_cast<uint8_t*>(GetModuleHandleW(nullptr));
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + reinterpret_cast<IMAGE_DOS_HEADER*>(base)->e_lfanew);
    cached = (nt->FileHeader.TimeDateStamp == kPeTimestamp && reinterpret_cast<uintptr_t>(base) == 0x400000) ? 1 : 0;
    LOG("game: exe timestamp %08lX -> %s", nt->FileHeader.TimeDateStamp, cached ? "supported" : "UNKNOWN build");
  }
  return cached == 1;
}

}  // namespace dw6::game
