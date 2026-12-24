#include "core/config.h"

#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "core/log.h"

namespace dw6::config {
namespace {

DW6OV_Settings g_settings{};
std::wstring g_dir;
std::wstring g_ini;

enum class Kind { U32, F32 };
struct Field {
  const char* key;
  const char* section;
  Kind kind;
  size_t offset;
  double def, lo, hi;
};

#define U(k, sec, d, lo, hi) {#k, sec, Kind::U32, offsetof(DW6OV_Settings, k), d, lo, hi}
#define F(k, sec, d, lo, hi) {#k, sec, Kind::F32, offsetof(DW6OV_Settings, k), d, lo, hi}
// Width/height 0 = use the desktop resolution on first run.
const Field kFields[] = {
    U(width, "Display", 0, 0, 16384),
    U(height, "Display", 0, 0, 16384),
    U(refresh_hz, "Display", 0, 0, 1000),
    U(window_mode, "Display", DW6OV_WINDOW_BORDERLESS, 0, 2),
    U(vsync, "Display", 0, 0, 1),
    // DW6 advances one simulation tick per rendered frame (FUN_0040ce50), so the
    // safe default is 60. Higher values speed the game up until the tick is decoupled.
    U(fps_limit, "Display", 0, 0, 1000),
    U(anisotropy, "Quality", 16, 0, 16),
    U(msaa, "Quality", 4, 0, 8),
    F(render_scale, "Quality", 1.0, 0.5, 4.0),
    F(draw_distance, "Quality", 3.0, 1.0, 3.0),
    U(hdr_enabled, "HDR", 0, 0, 1),
    F(hdr_peak_nits, "HDR", 1000, 80, 10000),
    F(hdr_paper_white_nits, "HDR", 203, 80, 1000),
    F(hdr_ui_nits, "HDR", 203, 80, 1000),
    U(prompt_style, "Input", DW6OV_PROMPTS_AUTO, 0, 4),  // 4 = Nintendo (appended)
    F(stick_deadzone, "Input", 0.15, 0.0, 0.5),
    F(shadow_scale, "Quality", 4.0, 1.0, 8.0),
    U(console_layout, "Input", 1, 0, 1),
    U(post_aa, "Quality", 2, 0, 2),  // 0 off, 1 FXAA, 2 SMAA
    U(frame_decouple, "Display", 0, 0, 1),
    U(ps2_roster, "Content", 1, 0, 1),
    U(ps2_content, "Content", 0, 0, 3),
    U(ps2_select_all, "Content", 0, 0, 1),
    U(frame_interp, "Display", 0, 0, 4),
    U(ps2_maps, "Content", 0, 0, 2),
    // Bloom (docs/re/lighting.md section 7): defaults are vanilla.
    F(bloom_strength, "Quality", 0.0, 0.0, 2.0),
    F(bloom_threshold, "Quality", 0.0, 0.0, 0.8),
    F(hdr_highlight_strength, "HDR", 1.0, 0.0, 3.0),
    // Texture replacement (docs/re/texture_upscale.md 3.2): off by default.
    U(texture_replace, "Quality", 1, 0, 1),
    U(texture_replace_log, "Quality", 0, 0, 2),
    // Renbu aura (texture_upscale.md 9): 0 off, 1 stock, 2 enhanced texture (mods\renbu_aura).
    U(renbu_aura, "Quality", 0, 0, 2),
    // Draw distance (docs/re/draw_distance.md): draw_distance 1 stock / 2 High / 3 Ultra stage props.
    U(crowd_detail, "Quality", 2, 0, 2),
    F(fog_scale, "Quality", 3.0, 1.0, 3.0),
    // FMV upscaling (docs/re/movies.md): 0 stock bilinear, 1 FSR 1; RCAS strength.
    U(movie_filter, "Quality", 1, 0, 1),
    F(movie_sharpness, "Quality", 0.6, 0.0, 1.0),
    // Stable shadows (docs/re/antialiasing.md 4): off = stock LiSPSM.
    U(shadow_stable, "Quality", 1, 0, 1),
    // Voice language (docs/re/voices.md, Japanese PC voices): 0 English, 1 Japanese (mods\sound\voice_jp); at start.
    U(voice_language, "Audio", 0, 0, 1),
    // Player effects and Renbu (docs/re/renbu_musou.md), live: Musou-full glow 0 off / 1 stock;
    // enraged aura while a Tome special attack runs 0 off / 1 rage level 3 / 2 rage level 2;
    // Renbu 0 stock / 1 held at the unlocked max.
    U(musou_glow, "Quality", 0, 0, 1),
    U(tome_aura, "Quality", 1, 0, 4),
    U(renbu_mode, "Gameplay", 1, 0, 1),  // on by default: the user asked for it (2026-12-20)
    // Overhaul menu (overlay.cpp): pause live battle while it is open. Opt-in until tested with the HDR add-on.
    U(menu_pause, "Menu", 0, 0, 1),
    // Any aspect ratio (docs/re/aspect_ratio.md), live: FOV multiplier; HUD 0 = 16:9 centred, 1 = stretched.
    F(fov_scale, "Display", 1.0, 0.75, 1.5),
    U(hud_mode, "Display", 0, 0, 1),
    // Overhaul menu (overlay.cpp), live: 0 centred window, 1 left side bar, 2 right side bar.
    U(menu_position, "Menu", 2, 0, 2),
    // High refresh rate (docs/re/framerate.md 11): 0 stock 60 fps, 1 match the display, 61.. = that cap.
    // Off by default; switching it on needs a restart (the blend hooks are installed at start).
    U(high_refresh, "Display", 1, 0, 1000),
    // Fast loading (game/loading.cpp), live: 0 stock, 1 the loader skips its pause after each 1 MB read.
    U(fast_loading, "Loading", 1, 0, 1),
    // Fast buffer locks (gfx/d3d9_hooks.cpp), live: 0 stock, 1 NOOVERWRITE / DISCARD at three game lock sites.
    // On by default since the 2026-12-23 battle A/B (lock wait 2.5-2.9 -> 0.04 ms per frame, no artefacts).
    U(fast_buffer_locks, "Display", 1, 0, 1),
    // Main-thread affinity (game/framerate.cpp), live: 0 stock (pinned to processor 0), 1 any processor.
    U(unpin_main_thread, "Display", 1, 0, 1),
    // Multisampling of the 3D battle view (gfx/scene_msaa.cpp), live: 0 off, 2, 4, 8. Not the old `msaa` key: that
    // one never did anything and every existing ini holds msaa=4, which would switch this on for everyone.
    U(scene_msaa, "Quality", 0, 0, 8),
    // Meng Huo (game/slot42.cpp), at start. `menghuo` was [Debug] officer_slot42 before: see Load.
    U(menghuo, "Content", 0, 0, 1),
    U(menghuo_level50, "Content", 0, 0, 1),
    U(menghuo_unlock_in_battle, "Content", 0, 0, 1),
};
#undef U
#undef F

void Store(const Field& f, double v) {
  v = std::clamp(v, f.lo, f.hi);
  auto* p = reinterpret_cast<char*>(&g_settings) + f.offset;
  if (f.kind == Kind::U32)
    *reinterpret_cast<uint32_t*>(p) = static_cast<uint32_t>(v + 0.5);
  else
    *reinterpret_cast<float*>(p) = static_cast<float>(v);
}

double Fetch(const Field& f) {
  auto* p = reinterpret_cast<const char*>(&g_settings) + f.offset;
  return f.kind == Kind::U32 ? *reinterpret_cast<const uint32_t*>(p) : *reinterpret_cast<const float*>(p);
}

}  // namespace

const std::wstring& GameDir() {
  if (g_dir.empty()) {
    wchar_t buf[MAX_PATH];
    GetModuleFileNameW(nullptr, buf, MAX_PATH);
    g_dir = buf;
    g_dir.resize(g_dir.find_last_of(L"\\/") + 1);
  }
  return g_dir;
}

void Load() {
  g_ini = GameDir() + L"dw6overhaul.ini";
  g_settings.struct_size = sizeof(DW6OV_Settings);
  bool missing = false;  // a key added by a newer build: write the file back so it appears
  for (const Field& f : kFields) {
    wchar_t sec[32], key[64], buf[64];
    MultiByteToWideChar(CP_UTF8, 0, f.section, -1, sec, 32);
    MultiByteToWideChar(CP_UTF8, 0, f.key, -1, key, 64);
    GetPrivateProfileStringW(sec, key, L"", buf, 64, g_ini.c_str());
    double def = f.def;
    if (std::strcmp(f.key, "menghuo") == 0) def = GetPrivateProfileIntW(L"Debug", L"officer_slot42", 0, g_ini.c_str());
    Store(f, buf[0] ? _wtof(buf) : def);
    missing |= !buf[0];
  }
  if (!g_settings.width || !g_settings.height) {
    g_settings.width = GetSystemMetrics(SM_CXSCREEN);
    g_settings.height = GetSystemMetrics(SM_CYSCREEN);
  }
  LOG("config: %ux%u@%u mode=%u vsync=%u fps=%u af=%u msaa=%u hdr=%u peak=%.0f pw=%.0f", g_settings.width,
      g_settings.height, g_settings.refresh_hz, g_settings.window_mode, g_settings.vsync, g_settings.fps_limit,
      g_settings.anisotropy, g_settings.msaa, g_settings.hdr_enabled, g_settings.hdr_peak_nits,
      g_settings.hdr_paper_white_nits);
  if (missing) Save();
}

void Save() {
  for (const Field& f : kFields) {
    wchar_t sec[32], key[64], buf[64];
    MultiByteToWideChar(CP_UTF8, 0, f.section, -1, sec, 32);
    MultiByteToWideChar(CP_UTF8, 0, f.key, -1, key, 64);
    if (f.kind == Kind::U32)
      swprintf(buf, 64, L"%u", static_cast<unsigned>(Fetch(f)));
    else
      swprintf(buf, 64, L"%g", Fetch(f));
    WritePrivateProfileStringW(sec, key, buf, g_ini.c_str());
  }
}

DW6OV_Settings& Get() { return g_settings; }

void Changed() { InterlockedIncrement(reinterpret_cast<volatile LONG*>(&g_settings.generation)); }

bool Set(const char* key, double value) {
  for (const Field& f : kFields) {
    if (std::strcmp(f.key, key) == 0) {
      Store(f, value);
      Changed();
      return true;
    }
  }
  return false;
}

}  // namespace dw6::config
