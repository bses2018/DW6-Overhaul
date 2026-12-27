/*
 * Dynasty Warriors 6 HDR for the DW6 Overhaul.
 * SPDX-License-Identifier: MIT
 *
 * Built inside the RenoDX tree (tools/build_hdr_addon.ps1 copies this folder to
 * external/renodx/src/games/dynastywarriors6). This addon also carries a copy of
 * the overhaul's settings on a page in the ReShade overlay (Home); the main
 * menu is the overhaul's own (L3+R3 / F10, src/gfx/overlay.cpp). Values live
 * in dinput8.dll (DW6OV_GetSettings / DW6OV_SetSetting) and dw6overhaul.ini.
 */

#define ImTextureID ImU64

#define RENODX_MODS_SWAPCHAIN_VERSION 2

#include <cstddef>
#include <filesystem>
#include <vector>

#include <deps/imgui/imgui.h>
#include <include/reshade.hpp>

#include <embed/shaders.h>

#include "../../mods/shader.hpp"
#include "../../mods/swapchain.hpp"
#include "../../utils/platform.hpp"
#include "../../utils/settings.hpp"
#include "../../utils/swapchain.hpp"
#include "./dw6ov_api.h"
#include "./shared.h"

namespace {

ShaderInjectData shader_injection = {
    .hdr_enabled = 1.f,
    .peak_white_nits = 1000.f,
    .paper_white_nits = 203.f,
    .sdr_white_nits = 80.f,
    .hdr_highlight_strength = 1.f,
};

bool windows_hdr_enabled = false;
float windows_sdr_white_nits = 80.f;

// Bloom bright pass (0x8E2D6485.ps_2_0.hlsl). The FP16 upgrade below also
// catches the 1/4 and 1/8 bloom targets whatever the HDR toggle says, so this
// one is replaced in both modes to restore vanilla's 8-bit clamp, and it
// carries the bloom settings. They reach the ps_2_0 shader through c31, which
// no game pixel shader uses; zero there means vanilla.
constexpr uint32_t kBrightPassHash = 0x8E2D6485;
constexpr uint32_t kBloomRegister = 31;
float bloom_constants[4] = {0.f, 0.f, 0.f, 0.f};  // x = strength - 1, y = threshold offset

bool OnReplaceBrightPass(reshade::api::command_list* cmd_list) {
  // Layout 0, parameter 5 is D3D9's pixel float constants: SetPixelShaderConstantF(kBloomRegister).
  cmd_list->push_constants(reshade::api::shader_stage::pixel, reshade::api::pipeline_layout{0}, 5,
                           kBloomRegister * 4, 4, bloom_constants);
  return true;
}

// The composites only move the SDR clip; with HDR off the stock shaders run.
renodx::mods::shader::CustomShaders custom_shaders = [] {
  renodx::mods::shader::CustomShaders shaders = {__ALL_CUSTOM_SHADERS};
  for (auto& [hash, shader] : shaders) {
    if (hash == kBrightPassHash) {
      shader.on_replace = &OnReplaceBrightPass;
    } else {
      shader.on_replace = [](reshade::api::command_list*) { return shader_injection.hdr_enabled != 0.f; };
    }
  }
  return shaders;
}();

// ---- Overhaul settings ------------------------------------------------------
// The overhaul's settings, also on this page (ReShade overlay, Home key); the
// overhaul's own menu (L3+R3 / F10) has every one of them as well.
// dinput8.dll owns the values and dw6overhaul.ini; this page shows them and
// forwards edits through DW6OV_SetSetting. Index-style settings (a label list)
// are converted between list index and stored value here.

HMODULE OverhaulModule() {
  wchar_t exe_path[MAX_PATH] = {};
  GetModuleFileNameW(nullptr, exe_path, MAX_PATH);
  // The system dinput8.dll is also loaded (the overhaul forwards to it), so
  // resolve the one in the game folder by full path.
  const auto overhaul_path = std::filesystem::path(exe_path).parent_path() / L"dinput8.dll";
  return GetModuleHandleW(overhaul_path.c_str());
}

PFN_DW6OV_GetSettings overhaul_get = nullptr;
PFN_DW6OV_SetSetting overhaul_set = nullptr;
PFN_DW6OV_SetMenuOpen overhaul_set_menu_open = nullptr;
PFN_DW6OV_OnAddonPresent overhaul_on_present = nullptr;  // null with an older dinput8.dll
bool overlay_open = false;
bool focus_page = false;  // bring the DW6 tab to the front on the next overlay frame

constexpr float kAf[] = {0, 2, 4, 8, 16};
constexpr float kHighRefresh[] = {0, 1, 90, 120, 144, 165, 240};  // DW6OV_Settings::high_refresh per list entry
constexpr float kShadow[] = {1, 2, 4, 8};
constexpr float kSceneMsaa[] = {0, 2, 4, 8};

void Forward(const char* key, float value) {
  if (overhaul_set != nullptr) overhaul_set(key, value);
}

renodx::utils::settings::Setting* MakeSetting(renodx::utils::settings::Setting s) {
  return new renodx::utils::settings::Setting(std::move(s));
}

bool OverhaulMissing() { return overhaul_get == nullptr; }

// Fields appended to DW6OV_Settings exist only in a dinput8.dll at least that new.
#define DW6OV_FIELD_END(field) (offsetof(DW6OV_Settings, field) + sizeof(DW6OV_Settings::field))
bool OverhaulHas(const DW6OV_Settings* o, size_t field_end) { return o != nullptr && o->struct_size >= field_end; }

renodx::utils::settings::Settings settings = {
    MakeSetting({
        .value_type = renodx::utils::settings::SettingValueType::TEXT,
        .label = "dinput8.dll from the DW6 Overhaul is not loaded: only HDR is available.",
        .section = "Dynasty Warriors 6 Overhaul",
        .is_visible = [] { return OverhaulMissing(); },
    }),
    // Display
    MakeSetting({
        .key = "ov_window_mode",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Window mode",
        .section = "Display",
        .tooltip = "Applies on the next resolution change or restart. With HDR the game always runs borderless.",
        .labels = {"Exclusive fullscreen", "Borderless", "Windowed"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("window_mode", v); },
    }),
    MakeSetting({
        .key = "ov_vsync",
        .value_type = renodx::utils::settings::SettingValueType::BOOLEAN,
        .default_value = 0.f,
        .can_reset = false,
        .label = "V-Sync",
        .section = "Display",
        .tooltip = "Applies on the next resolution change or restart.",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("vsync", v); },
    }),
    MakeSetting({
        .key = "ov_fov_scale",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 1.f,
        .label = "Field of view",
        .section = "Display",
        .tooltip = "1.00 = stock. The 16:9 horizontal view is kept at every aspect ratio; this scales it.",
        .min = 0.75f,
        .max = 1.5f,
        .format = "x%.2f",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("fov_scale", v); },
    }),
    MakeSetting({
        .key = "ov_hud_mode",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "HUD on wide screens",
        .section = "Display",
        .tooltip = "Ultrawide, 32:9, 16:10 and Steam Deck: keep the HUD and menus 16:9 and centred, or stretch them.\n"
                   "Movies always keep 16:9.",
        .labels = {"16:9, centred", "Stretch to fill"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("hud_mode", v); },
    }),
    MakeSetting({
        .key = "ov_high_refresh",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Battle frame rate",
        .section = "Display",
        .tooltip = "Battles above 60 fps. 60 fps: the game as shipped. The other choices keep the game's speed and\n"
                   "rules as they are (60 steps a second) and draw in-between frames, so the camera, officers,\n"
                   "horses and soldiers move at your display's rate. Match the display: just under its refresh\n"
                   "rate (G-Sync / FreeSync), or exactly at it with V-Sync on. Costs: more CPU and GPU, about one frame (17 ms)\n"
                   "more input delay; effects, cloth and the HUD still animate at 60. Menus, preparation and\n"
                   "pause screens and movies stay at 60 fps.\n"
                   "Switching it on needs a game restart; the rate, and switching it off, apply at once.",
        .labels = {"60 fps (as shipped)", "Match the display", "90 fps", "120 fps", "144 fps", "165 fps", "240 fps"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("high_refresh", kHighRefresh[static_cast<int>(v)]); },
    }),
    MakeSetting({
        .key = "ov_fast_loading",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Fast loading",
        .section = "Display",
        .tooltip = "Shorter loading. The game's loader pauses after every 1 MB it reads (up to 50 ms each,\n"
                   "meant for the slow DVD drives of 2008); On skips that pause. Off: as shipped.\n"
                   "Applies at once, from the next thing the game loads.",
        .labels = {"Off", "On"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("fast_loading", v); },
    }),
    MakeSetting({
        .key = "ov_fps_limit",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Frame rate limit",
        .section = "Display",
        .tooltip = "0 = unlimited (recommended): DW6 keeps its own 60 fps pacing.\nDW6 runs one simulation step per frame, so a cap below 60 slows the game down,\nand a cap above 60 changes nothing. For more than 60 fps in battle use Battle frame rate.",
        .min = 0.f,
        .max = 240.f,
        .format = "%d fps",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("fps_limit", v); },
    }),
    MakeSetting({
        .key = "ov_fast_buffer_locks",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Fast effect drawing",
        .section = "Display",
        .tooltip = "Smoother frames. Each frame the game refills a few small vertex buffers (batched sprites,\n"
                   "particles and effects) and waits for the graphics card to finish with them first, up to\n"
                   "about 4 ms a frame. On: it writes to the part the card is not using and goes on at once.\n"
                   "Off: as shipped. Applies at once.",
        .labels = {"Off", "On"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("fast_buffer_locks", v); },
    }),
    MakeSetting({
        .key = "ov_unpin_main_thread",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Use any CPU core",
        .section = "Display",
        .tooltip = "Fewer random stutters on busy PCs. The game ties its main thread to your first CPU core\n"
                   "every frame, so when another program or a driver is busy on that core the game waits for\n"
                   "it. On: Windows may run the game on any core. Off: as shipped. Applies at once.",
        .labels = {"Off", "On"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("unpin_main_thread", v); },
    }),
    // Graphics
    MakeSetting({
        .key = "ov_post_aa",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 2.f,
        .can_reset = false,
        .label = "Anti-aliasing",
        .section = "Graphics",
        .tooltip = "Post-process AA on the 3D scene, applied before the HUD so text stays sharp. Works with HDR.\n"
                   "SMAA keeps textures sharper than FXAA and cleans long edges better; FXAA also softens\n"
                   "single-pixel detail. Neither fixes shimmering shadows: use Stable shadows for that.\n"
                   "The game's own AA option stays greyed out (KOEI disabled it on GeForce and in window mode).\n"
                   "For more, also pick a resolution above your monitor's in Options > Graphics (supersampling).",
        .labels = {"Off", "FXAA", "SMAA"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("post_aa", v); },
    }),
    MakeSetting({
        .key = "ov_scene_msaa",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Battle MSAA",
        .section = "Graphics",
        .tooltip = "True multisampling of the 3D battle view: steadier edges on characters, weapons and buildings,\n"
                   "with less crawling in motion than FXAA or SMAA. It smooths outlines, not leaves, hair strands\n"
                   "or shimmer inside textures, so keep Anti-aliasing above on SMAA as well.\n"
                   "Costs graphics card time and video memory: at 4K with HDR about 0.2 GB for 2x, 0.4 GB for 4x\n"
                   "and 0.8 GB for 8x; try 4x first. HUD and menus are not touched. Off: as shipped.\n"
                   "Applies at once.",
        .labels = {"Off", "2x", "4x", "8x"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("scene_msaa", kSceneMsaa[static_cast<int>(v)]); },
    }),
    MakeSetting({
        .key = "ov_anisotropy",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 4.f,
        .can_reset = false,
        .label = "Texture filter",
        .section = "Graphics",
        .tooltip = "Keeps ground, wall and road textures sharp when seen at an angle.\n"
                   "Game default: blurry, as shipped. 2x to 16x: sharper; 16x is recommended and practically free\n"
                   "on any modern GPU. Applies at once.",
        .labels = {"Game default", "2x", "4x", "8x", "16x"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("anisotropy", kAf[static_cast<int>(v)]); },
    }),
    MakeSetting({
        .key = "ov_shadow_scale",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 2.f,
        .can_reset = false,
        .label = "Shadow quality",
        .section = "Graphics",
        .tooltip = "Battle shadow map size (stock 1024). Applies from the next game start.",
        .labels = {"1024 (original)", "2048", "4096", "8192"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("shadow_scale", kShadow[static_cast<int>(v)]); },
    }),
    MakeSetting({
        .key = "ov_shadow_stable",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Stable shadows",
        .section = "Graphics",
        .tooltip = "Stops battle shadows shimmering when the camera moves.\n"
                   "Uses the game's uniform shadow map with a fixed, texel-snapped projection instead of the\n"
                   "camera-warped one. Near shadows can look slightly softer: pair it with 4096 or 8192.\n"
                   "Applies instantly.",
        .labels = {"Off", "On"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("shadow_stable", v); },
    }),
    MakeSetting({
        .key = "ov_draw_distance",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 2.f,
        .can_reset = false,
        .label = "Draw distance",
        .section = "Graphics",
        .tooltip = "How far stage objects (trees, walls, buildings, props) are drawn and when they switch to\n"
                   "their lower-detail models. Stock pops them in at 5,000-10,000 units.\n"
                   "High doubles every distance; Ultra draws buildings to 90,000, trees to 12,000, and keeps\n"
                   "full-detail models to 30,000 (watch for objects missing on dense maps).\n"
                   "The ground and hills keep their fine textures to 7,000 (Stock), 11,000 or 15,000.\n"
                   "Applies from the next battle.",
        .labels = {"Original", "High", "Ultra"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("draw_distance", v + 1.f); },
    }),
    MakeSetting({
        .key = "ov_crowd_detail",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 2.f,
        .can_reset = false,
        .label = "Crowd detail",
        .section = "Graphics",
        .tooltip = "Original: soldiers drop to their low-detail model when more than 20 are on screen,\n"
                   "and every character switches down at 1,000 / 2,000 units.\n"
                   "High: no crowd shortcut, switches at 2,000 / 4,000. Ultra: 6,000 / 12,000 (most CPU).\n"
                   "Characters are drawn to 10,000 (stock), 15,000 (High) or 20,000 (Ultra).\n"
                   "Applies from the next battle.",
        .labels = {"Original", "High", "Ultra"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("crowd_detail", v); },
    }),
    MakeSetting({
        .key = "ov_fog_scale",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 3.f,
        .label = "Fog distance",
        .section = "Graphics",
        .tooltip = "Pushes the distance haze back. 1.00 = as shipped; 2.00 reaches the Ultra draw distance.\n"
                   "Applies from the next battle.",
        .min = 1.f,
        .max = 3.f,
        .format = "x%.2f",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("fog_scale", v); },
    }),
    // Bloom: applied by this add-on's bright-pass replacement, HDR on or off.
    // Without dinput8.dll the slider values here are used directly.
    MakeSetting({
        .key = "ov_bloom_strength",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 0.f,
        .label = "Bloom strength",
        .section = "Graphics",
        .tooltip = "The glow the game adds around bright areas (and the Musou star flash).\n"
                   "1.00 = as KOEI shipped it, 0 = off. Needs Options > Graphics > LIGHTING on.",
        .min = 0.f,
        .max = 2.f,
        .format = "%.2f",
        .on_change_value = [](float, float v) { Forward("bloom_strength", v); },
    }),
    MakeSetting({
        .key = "ov_bloom_threshold",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 0.f,
        .label = "Bloom threshold",
        .section = "Graphics",
        .tooltip = "Raises how bright a pixel must be before it glows. 0 = as shipped:\n"
                   "most maps start glowing at 15% brightness, which reads as haze and softness.\n"
                   "+0.30 to +0.50 keeps the glow on highlights only.",
        .min = 0.f,
        .max = 0.8f,
        .format = "+%.2f",
        .on_change_value = [](float, float v) { Forward("bloom_threshold", v); },
    }),
    MakeSetting({
        .key = "ov_movie_filter",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Movie upscaling",
        .section = "Graphics",
        .tooltip = "How the cutscene movies are scaled to your resolution, live while they play.\n"
                   "Bilinear: the game's own stretch (soft at 1440p and 4K).\n"
                   "FSR 1: AMD FidelityFX Super Resolution 1 (edge-aware upscale + sharpening).\n"
                   "No re-encoding needed; applies at once. Works with HDR (movies stay at SDR brightness).",
        .labels = {"Bilinear (original)", "FSR 1"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("movie_filter", v); },
    }),
    MakeSetting({
        .key = "ov_movie_sharpness",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 0.6f,
        .label = "Movie sharpness",
        .section = "Graphics",
        .tooltip = "FSR 1 sharpening (RCAS) on the upscaled movies. 0 = none, 1 = strongest.\n"
                   "Higher values also sharpen the movies' compression noise. Used only with FSR 1.",
        .min = 0.f,
        .max = 1.f,
        .format = "%.2f",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("movie_sharpness", v); },
    }),
    // Graphics: HDR
    MakeSetting({
        .value_type = renodx::utils::settings::SettingValueType::TEXT,
        .label = "Windows HDR is off for this display: the game is shown in SDR.",
        .section = "Graphics: HDR",
        .tint = 0xFF9040,
        .is_visible = [] { return !windows_hdr_enabled; },
    }),
    MakeSetting({
        .key = "ov_hdr_enabled",
        .value_type = renodx::utils::settings::SettingValueType::BOOLEAN,
        .default_value = 1.f,
        .can_reset = false,
        .label = "HDR",
        .section = "Graphics: HDR",
        .tooltip = "HDR output: brighter highlights and richer colour on an HDR display.\n"
                   "Needs Windows HDR on for this display (Settings > System > Display > Use HDR).\n"
                   "Off: the normal SDR picture. Applies at once.",
        .on_change_value = [](float, float v) { Forward("hdr_enabled", v); },
    }),
    MakeSetting({
        .key = "ov_hdr_peak_nits",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 1000.f,
        .label = "Peak brightness",
        .section = "Graphics: HDR",
        .tooltip = "Your display's peak brightness (Windows HDR Calibration app or the display's spec).",
        .min = 400.f,
        .max = 4000.f,
        .format = "%.0f nits",
        .on_change_value = [](float, float v) { Forward("hdr_peak_nits", v); },
    }),
    MakeSetting({
        .key = "ov_hdr_paper_white_nits",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 203.f,
        .label = "Paper white",
        .section = "Graphics: HDR",
        .tooltip = "Overall scene and HUD brightness. 203 nits is the reference.",
        .min = 80.f,
        .max = 500.f,
        .format = "%.0f nits",
        .on_change_value = [](float, float v) { Forward("hdr_paper_white_nits", v); },
    }),
    MakeSetting({
        .key = "ov_hdr_highlight_strength",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 1.f,
        .label = "Highlights",
        .section = "Graphics: HDR",
        .tooltip = "How far sunlit surfaces that vanilla clipped to white may rise above paper white.\n"
                   "0 = clipped exactly like SDR. Bloom always stays within SDR white, as in vanilla.",
        .min = 0.f,
        .max = 3.f,
        .format = "%.2f",
        .on_change_value = [](float, float v) { Forward("hdr_highlight_strength", v); },
    }),
    // Gameplay
    MakeSetting({
        .key = "ov_renbu_mode",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Renbu rank",
        .section = "Gameplay",
        .tooltip = "Off (stock): the Renbu (combo) gauge is built by hitting enemies and decays.\n"
                   "On: your Renbu rank stays at the highest rank your officer has unlocked, with no build-up,\n"
                   "no decay and no loss when hit. Base officers have ranks 1-2; the skill tree unlocks rank 3\n"
                   "and the highest rank. AI officers are unchanged. Applies at once.",
        .labels = {"Off (original)", "On (unlocked maximum)"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("renbu_mode", v); },
    }),
    MakeSetting({
        .key = "ov_keep_life_bars",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Names and life bars",
        .section = "Gameplay",
        .tooltip = "The original game hides the names and life bars above enemies until the next battle when you press\n"
                   "Back/View (Share/Create on a PlayStation controller). Always on: that button no longer hides them.\n"
                   "Applies at once.",
        .labels = {"Button (original)", "Always on"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("keep_life_bars", v); },
    }),
    MakeSetting({
        .key = "ov_renbu_aura",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Renbu aura",
        .section = "Gameplay",
        .tooltip = "The glow around your officer while the Renbu (combo) gauge is at level 1 to 3.\n"
                   "Off: no aura (the Renbu gauge itself stays). Original: as shipped.\n"
                   "Enhanced: the aura's smoke texture rebuilt at 4x (mods\\renbu_aura; stock if missing).\n"
                   "Off and Original apply at once; Enhanced from the next battle if the game started without it.",
        .labels = {"Off", "Original", "Enhanced"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("renbu_aura", v); },
    }),
    MakeSetting({
        .key = "ov_musou_glow",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Full Musou glow",
        .section = "Gameplay",
        .tooltip = "The blue glow around your officer while the Musou gauge is full.\n"
                   "Off: no glow (the gauge and its sound stay). Original: as shipped. Applies at once.",
        .labels = {"Off", "Original"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("musou_glow", v); },
    }),
    MakeSetting({
        .key = "ov_tome_aura",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Tome aura",
        .section = "Gameplay",
        .tooltip = "The enraged aura that scenario events give officers (Lu Bu at Hu Lao Gate, Xiahou Yuan at\n"
                   "Tong Gate), shown around your officer while a Tome special attack (True Speed, Swift Attack,\n"
                   "Volley, Fire, Rockfall) is active, or always with the \"always on\" choices.\n"
                   "Visual only: no stat change. Applies at once.",
        .labels = {"Off", "Level 3 (Lu Bu)", "Level 2 (Xiahou Yuan)", "Level 3, always on", "Level 2, always on"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("tome_aura", v); },
    }),
    MakeSetting({
        .key = "ov_evolved_aura",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Aura",
        .section = "Gameplay: Evolved outfits",
        .tooltip = "The evolved outfit (number 8 of the extra outfits) glows in battle, as in Strikeforce, and so do Orochi and\n"
                   "Orochi X in every outfit. Lightning: sparks\n"
                   "run over your officer's body. Energy flames: a cloud of burning energy wraps the whole body, from the feet\n"
                   "to over the head, and trails behind when you move. Both: the two together. It is a look only and gives no\n"
                   "strength. Enraged enemies keep their red aura. The colours are in aura.txt next to the outfit; white\n"
                   "without it. For Orochi and Orochi X an aura.txt in their folder in mods\\guests replaces their own colours.\n"
                   "Applies at once.",
        .labels = {"Off", "Lightning", "Energy flames", "Both"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("evolved_aura", v); },
    }),
    MakeSetting({
        .key = "ov_evolved_aura_when",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Aura shows",
        .section = "Gameplay: Evolved outfits",
        .tooltip = "When the evolved outfit has its aura. Always: in the whole battle. Full Musou or Tome only: it comes when\n"
                   "your Musou gauge is full, stays through the Musou attack, and burns as long as the special attack of a\n"
                   "Tome lasts. Applies at once.",
        .labels = {"Always", "Full Musou or Tome only"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("evolved_aura_when", v); },
    }),
    MakeSetting({
        .key = "ov_voice_language",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Voice language",
        .section = "Gameplay: Voices",
        .tooltip = "Language of the battle dialogue, the Musou mode narration and the battle shouts and grunts.\n"
                   "Applies the next time the game starts.\n"
                   "Japanese needs the Japanese voice files in mods\\sound\\voice_jp\\ and mods\\sound\\se_jp\\\n"
                   "(English is used without them). Subtitles, and sounds your Japanese copy does not have, stay English.\n"
                   "Added officers use their own voice in this language, or in the other one when only that is installed.",
        .labels = {"English", "Japanese"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("voice_language", v); },
    }),
    // Controls
    MakeSetting({
        .key = "ov_prompt_style",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 0.f,
        .can_reset = false,
        .label = "Button icons",
        .section = "Controls",
        .tooltip = "The button icons in the game's prompts and in the overhaul menu.\n"
                   "Automatic: follows the controller or keyboard you used last (recommended).\n"
                   "Xbox, PlayStation, Nintendo Switch (B/A, Y/X, ZL/ZR) or Keyboard: always that set. Applies at once.",
        .labels = {"Automatic", "Xbox", "PlayStation", "Keyboard", "Nintendo Switch"},  // index = stored value
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("prompt_style", v); },
    }),
    MakeSetting({
        .key = "ov_console_layout",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 1.f,
        .can_reset = false,
        .label = "Battle buttons",
        .section = "Controls",
        .tooltip = "Console: A/Cross jumps and B/Circle is Musou, as on PS2/Xbox 360.\n"
                   "PC original: A/Cross is Musou and B/Circle jumps.\n"
                   "Menus confirm with A/Cross either way.",
        .labels = {"PC original", "Console"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("console_layout", v); },
    }),
    MakeSetting({
        .key = "ov_stick_deadzone",
        .value_type = renodx::utils::settings::SettingValueType::FLOAT,
        .default_value = 0.15f,
        .label = "Stick dead zone",
        .section = "Controls",
        .tooltip = "Ignores small stick movement around the centre. Raise it if your officer walks or the camera\n"
                   "turns on its own; lower it for finer control. Applies at once.",
        .min = 0.f,
        .max = 0.4f,
        .format = "%.2f",
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("stick_deadzone", v); },
    }),
    MakeSetting({
        .key = "ov_menu_position",
        .value_type = renodx::utils::settings::SettingValueType::INTEGER,
        .default_value = 2.f,
        .can_reset = false,
        .label = "Menu position",
        .section = "Controls",
        .tooltip = "Where the overhaul's own menu (L3+R3 / F10) appears.\n"
                   "Right or Left side bar: docked to that edge at full height, the battle stays visible beside it.\n"
                   "Centre: a window in the middle. With the HUD kept 16:9 on a wider screen, the bar docks to the\n"
                   "edge of the 16:9 area. Applies at once.",
        .labels = {"Centre", "Left side bar", "Right side bar"},
        .is_enabled = [] { return !OverhaulMissing(); },
        .on_change_value = [](float, float v) { Forward("menu_position", v); },
    }),
};

renodx::utils::settings::Setting* FindSetting(const char* key) {
  for (auto* s : settings)
    if (s->key == key) return s;
  return nullptr;
}

int IndexOf(const float* table, int n, float value) {
  for (int i = 0; i < n; ++i)
    if (table[i] >= value - 0.01f) return i;
  return n - 1;
}

// dinput8.dll is the source of truth: show its values (RenoDX may have loaded
// stale ones from ReShade.ini).
void PullOverhaulSettings() {
  const DW6OV_Settings* o = overhaul_get();
  auto set = [](const char* key, float v) {
    if (auto* s = FindSetting(key)) s->Set(v);
  };
  set("ov_window_mode", static_cast<float>(o->window_mode));
  set("ov_vsync", static_cast<float>(o->vsync));
  set("ov_fps_limit", static_cast<float>(o->fps_limit));
  set("ov_anisotropy", static_cast<float>(IndexOf(kAf, 5, static_cast<float>(o->anisotropy))));
  if (o->struct_size > offsetof(DW6OV_Settings, shadow_scale))
    set("ov_shadow_scale", static_cast<float>(IndexOf(kShadow, 4, o->shadow_scale)));
  set("ov_hdr_enabled", static_cast<float>(o->hdr_enabled));
  set("ov_hdr_peak_nits", o->hdr_peak_nits);
  set("ov_hdr_paper_white_nits", o->hdr_paper_white_nits);
  set("ov_prompt_style", static_cast<float>(o->prompt_style));
  set("ov_stick_deadzone", o->stick_deadzone);
  if (o->struct_size >= offsetof(DW6OV_Settings, console_layout) + sizeof(o->console_layout))
    set("ov_console_layout", static_cast<float>(o->console_layout));
  if (o->struct_size >= offsetof(DW6OV_Settings, post_aa) + sizeof(o->post_aa))
    set("ov_post_aa", static_cast<float>(o->post_aa));
  if (OverhaulHas(o, DW6OV_FIELD_END(shadow_stable)))
    set("ov_shadow_stable", static_cast<float>(o->shadow_stable));
  if (OverhaulHas(o, DW6OV_FIELD_END(voice_language)))
    set("ov_voice_language", static_cast<float>(o->voice_language));
  if (OverhaulHas(o, DW6OV_FIELD_END(renbu_mode))) {
    set("ov_musou_glow", static_cast<float>(o->musou_glow));
    set("ov_tome_aura", static_cast<float>(o->tome_aura));
    set("ov_renbu_mode", static_cast<float>(o->renbu_mode));
  }
  if (OverhaulHas(o, DW6OV_FIELD_END(bloom_threshold))) {
    set("ov_bloom_strength", o->bloom_strength);
    set("ov_bloom_threshold", o->bloom_threshold);
  }
  if (OverhaulHas(o, DW6OV_FIELD_END(hdr_highlight_strength)))
    set("ov_hdr_highlight_strength", o->hdr_highlight_strength);
  if (OverhaulHas(o, DW6OV_FIELD_END(renbu_aura))) set("ov_renbu_aura", static_cast<float>(o->renbu_aura));
  if (OverhaulHas(o, DW6OV_FIELD_END(movie_sharpness))) {
    set("ov_movie_filter", static_cast<float>(o->movie_filter));
    set("ov_movie_sharpness", o->movie_sharpness);
  }
  if (OverhaulHas(o, DW6OV_FIELD_END(hud_mode))) {
    set("ov_fov_scale", o->fov_scale);
    set("ov_hud_mode", static_cast<float>(o->hud_mode));
  }
  if (OverhaulHas(o, DW6OV_FIELD_END(menu_position))) set("ov_menu_position", static_cast<float>(o->menu_position));
  if (OverhaulHas(o, DW6OV_FIELD_END(high_refresh))) {
    int idx = 0;  // the highest list entry not above the stored rate; 1 = match the display
    for (int i = 1; i < 7; ++i)
      if (o->high_refresh == 1 ? i == 1 : (o->high_refresh > 60 && i >= 2 && static_cast<float>(o->high_refresh) >= kHighRefresh[i]))
        idx = i;
    set("ov_high_refresh", static_cast<float>(idx));
  }
  if (OverhaulHas(o, DW6OV_FIELD_END(fast_loading))) set("ov_fast_loading", static_cast<float>(o->fast_loading));
  if (OverhaulHas(o, DW6OV_FIELD_END(fast_buffer_locks)))
    set("ov_fast_buffer_locks", static_cast<float>(o->fast_buffer_locks));
  if (OverhaulHas(o, DW6OV_FIELD_END(unpin_main_thread)))
    set("ov_unpin_main_thread", static_cast<float>(o->unpin_main_thread));
  if (OverhaulHas(o, DW6OV_FIELD_END(evolved_aura))) set("ov_evolved_aura", static_cast<float>(o->evolved_aura));
  if (OverhaulHas(o, DW6OV_FIELD_END(evolved_aura_when)))
    set("ov_evolved_aura_when", static_cast<float>(o->evolved_aura_when));
  if (OverhaulHas(o, DW6OV_FIELD_END(keep_life_bars)))
    set("ov_keep_life_bars", static_cast<float>(o->keep_life_bars));
  if (OverhaulHas(o, DW6OV_FIELD_END(scene_msaa)))
    set("ov_scene_msaa", static_cast<float>(IndexOf(kSceneMsaa, 4, static_cast<float>(o->scene_msaa))));
}

void RefreshDisplayState(HWND hwnd) {
  windows_hdr_enabled = false;
  windows_sdr_white_nits = 80.f;
  const auto path = renodx::utils::platform::GetPathInfo(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST));
  if (!path.has_value()) return;
  windows_hdr_enabled = renodx::utils::swapchain::GetHDREnabled(path.value());
  if (!windows_hdr_enabled) return;

  DISPLAYCONFIG_SDR_WHITE_LEVEL white_level = {};
  white_level.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SDR_WHITE_LEVEL;
  white_level.header.size = sizeof(white_level);
  white_level.header.adapterId = path->targetInfo.adapterId;
  white_level.header.id = path->targetInfo.id;
  if (DisplayConfigGetDeviceInfo(&white_level.header) == ERROR_SUCCESS) {
    windows_sdr_white_nits = static_cast<float>(white_level.SDRWhiteLevel) / 1000.f * 80.f;  // From wingdi.h.
  }
}

void OnPresent(
    reshade::api::command_queue* /*queue*/,
    reshade::api::swapchain* swapchain,
    const reshade::api::rect* /*source_rect*/,
    const reshade::api::rect* /*dest_rect*/,
    uint32_t /*dirty_rect_count*/,
    const reshade::api::rect* /*dirty_rects*/) {
  // Display mode changes are rare; QueryDisplayConfig is not free.
  static uint32_t frames_until_display_check = 0;
  if (frames_until_display_check-- == 0) {
    frames_until_display_check = 120;
    const bool was_hdr = windows_hdr_enabled;
    RefreshDisplayState(static_cast<HWND>(swapchain->get_hwnd()));
    if (was_hdr != windows_hdr_enabled) {
      reshade::log::message(reshade::log::level::info,
                            windows_hdr_enabled ? "DW6 HDR: Windows HDR is on" : "DW6 HDR: Windows HDR is off, presenting SDR");
    }
  }

  static bool resolved = false;
  if (!resolved) {
    resolved = true;
    if (HMODULE m = OverhaulModule()) {
      overhaul_get = reinterpret_cast<PFN_DW6OV_GetSettings>(GetProcAddress(m, "DW6OV_GetSettings"));
      overhaul_set = reinterpret_cast<PFN_DW6OV_SetSetting>(GetProcAddress(m, "DW6OV_SetSetting"));
      overhaul_set_menu_open = reinterpret_cast<PFN_DW6OV_SetMenuOpen>(GetProcAddress(m, "DW6OV_SetMenuOpen"));
      overhaul_on_present = reinterpret_cast<PFN_DW6OV_OnAddonPresent>(GetProcAddress(m, "DW6OV_OnAddonPresent"));
    }
    if (overhaul_get != nullptr) PullOverhaulSettings();
  }
  // Both swap chains raise this event: the game's D3D9 one, and inside its present the D3D11 one
  // that is shown. dinput8.dll uses the pair to present once per frame (hdr_single_present).
  if (overhaul_on_present != nullptr) {
    auto* device = swapchain->get_device();
    const auto api = device->get_api();
    const int kind = api == reshade::api::device_api::d3d9 ? 9 : api == reshade::api::device_api::d3d11 ? 11 : 0;
    if (kind != 0) overhaul_on_present(kind, reinterpret_cast<void*>(static_cast<uintptr_t>(device->get_native())));
    // The shown swap chain itself (IDXGISwapChain*), for the core's display statistics (framerate.md 10).
    if (kind == 11) {
      overhaul_on_present(DW6OV_ADDON_API_SWAPCHAIN,
                          reinterpret_cast<void*>(static_cast<uintptr_t>(swapchain->get_native())));
    }
  }
  const DW6OV_Settings* overhaul = (overhaul_get != nullptr) ? overhaul_get() : nullptr;
  // The overhaul's own menu (L3+R3 / F10) edits the same values: follow every
  // change so this page never shows stale ones. Setting::Set fires no callbacks.
  static uint32_t pulled_generation = 0;
  if (overhaul != nullptr && overhaul->generation != pulled_generation) {
    pulled_generation = overhaul->generation;
    PullOverhaulSettings();
  }
  if (overhaul != nullptr) {
    shader_injection.hdr_enabled = (overhaul->hdr_enabled != 0u && windows_hdr_enabled) ? 1.f : 0.f;
    shader_injection.peak_white_nits = overhaul->hdr_peak_nits;
    shader_injection.paper_white_nits = overhaul->hdr_paper_white_nits;
  } else {
    // Overhaul not installed: HDR with RenoDX's usual defaults.
    shader_injection.hdr_enabled = windows_hdr_enabled ? 1.f : 0.f;
  }
  shader_injection.sdr_white_nits = windows_sdr_white_nits;

  // dinput8.dll's values when it has them, else this page's own sliders.
  const auto local = [](const char* key, float fallback) {
    const auto* s = FindSetting(key);
    return s != nullptr ? s->GetValue() : fallback;
  };
  const bool has_bloom = OverhaulHas(overhaul, DW6OV_FIELD_END(bloom_threshold));
  bloom_constants[0] = (has_bloom ? overhaul->bloom_strength : local("ov_bloom_strength", 1.f)) - 1.f;
  bloom_constants[1] = has_bloom ? overhaul->bloom_threshold : local("ov_bloom_threshold", 0.f);
  shader_injection.hdr_highlight_strength = OverhaulHas(overhaul, DW6OV_FIELD_END(hdr_highlight_strength))
                                                ? overhaul->hdr_highlight_strength
                                                : local("ov_hdr_highlight_strength", 1.f);
}

// ReShade's overlay state goes to dinput8.dll, which keeps the game's pads
// neutral while it is open. (A pad chord no longer opens it: the overhaul's
// own menu, L3+R3, is the controller menu now.)
void SetOverlayOpen(bool open) {
  if (open && !overlay_open) focus_page = true;
  overlay_open = open;
  if (overhaul_set_menu_open != nullptr) overhaul_set_menu_open(open ? 1 : 0);
}

// With the device proxy there are two runtimes: the game's D3D9 one, whose
// output is never shown, and the D3D11 one on the swap chain that is. The menu
// belongs on the shown one. Once a D3D11 runtime has presented, the D3D9 one
// never opens its overlay; a Home press it sees is passed on as a toggle.
bool seen_d3d11 = false;
bool pending_toggle = false;
// Both runtimes read the same keyboard, in either order. The shown one
// toggling marks the key press as handled, so the hidden one's copy of it
// arriving a frame later is dropped instead of toggling back.
DWORD shown_toggle_tick = 0;

bool IsShownRuntime(reshade::api::effect_runtime* runtime) {
  return runtime->get_device()->get_api() == reshade::api::device_api::d3d11 || !seen_d3d11;
}

void ToggleOverlay(reshade::api::effect_runtime* runtime, reshade::api::input_source source) {
  const bool want = !overlay_open;
  // ReShade does not send reshade_open_overlay back to the add-on that
  // called open_overlay, so record the new state here.
  if (runtime->open_overlay(want, source)) SetOverlayOpen(want);
}

void OnReshadePresent(reshade::api::effect_runtime* runtime) {
  const bool is_d3d11 = runtime->get_device()->get_api() == reshade::api::device_api::d3d11;
  if (is_d3d11 && !seen_d3d11) {
    seen_d3d11 = true;
    reshade::log::message(reshade::log::level::info, "DW6: ReShade menu on the D3D11 runtime");
  }
  if (!IsShownRuntime(runtime)) return;
  // Runs after this runtime handled its own input this frame: a toggle the
  // hidden runtime saw and this one did not is applied here.
  if (pending_toggle) {
    pending_toggle = false;
    ToggleOverlay(runtime, reshade::api::input_source::keyboard);
  }
}

// The menu exists for the overhaul's settings, so it opens on that tab.
void OnReshadeOverlay(reshade::api::effect_runtime* runtime) {
  if (!focus_page || !IsShownRuntime(runtime)) return;
  focus_page = false;
  ImGui::SetWindowFocus(renodx::utils::settings::overlay_title.c_str());
}

bool OnReshadeOpenOverlay(reshade::api::effect_runtime* runtime, bool open, reshade::api::input_source /*source*/) {
  if (!IsShownRuntime(runtime)) {
    // The hidden runtime's overlay is always closed, so this is a key press.
    if (open && GetTickCount() - shown_toggle_tick > 250) pending_toggle = true;
    return open;  // veto opening it
  }
  pending_toggle = false;  // the shown runtime saw the key itself
  shown_toggle_tick = GetTickCount();
  SetOverlayOpen(open);
  return false;  // allow
}

}  // namespace

extern "C" __declspec(dllexport) constexpr const char* NAME = "RenoDX";
extern "C" __declspec(dllexport) constexpr const char* DESCRIPTION = "RenoDX for Dynasty Warriors 6 (DW6 Overhaul)";

BOOL APIENTRY DllMain(HMODULE h_module, DWORD fdw_reason, LPVOID lpv_reserved) {
  switch (fdw_reason) {
    case DLL_PROCESS_ATTACH:
      if (!reshade::register_addon(h_module)) return FALSE;

      renodx::utils::settings::use_presets = false;
      renodx::utils::settings::overlay_title = "DW6 Overhaul";
      renodx::utils::settings::global_name = "DW6Overhaul";

      renodx::mods::shader::force_pipeline_cloning = true;

      renodx::mods::swapchain::expected_constant_buffer_index = 13;
      renodx::mods::swapchain::expected_constant_buffer_space = 50;
      // The overhaul owns window mode (borderless by default); exclusive
      // fullscreen cannot carry HDR through the proxy anyway.
      renodx::mods::swapchain::force_borderless = false;
      renodx::mods::swapchain::prevent_full_screen = true;
      renodx::mods::swapchain::force_screen_tearing = false;
      renodx::mods::swapchain::use_resource_cloning = true;
      renodx::mods::swapchain::set_color_space = false;
      renodx::mods::swapchain::use_device_proxy = true;
      renodx::mods::swapchain::swap_chain_proxy_vertex_shader = __swap_chain_proxy_vertex_shader_dx11;
      renodx::mods::swapchain::swap_chain_proxy_pixel_shader = __swap_chain_proxy_pixel_shader_dx11;

      // Screen-shaped 8-bit targets (scene, tonemap output, bloom chain) to
      // FP16 so values above SDR white survive between passes. The engine's
      // format table (0x70E2F0) offers A8B8G8R8, A8R8G8B8 and X8R8G8B8.
      for (const auto format : {reshade::api::format::r8g8b8a8_unorm,
                                reshade::api::format::b8g8r8a8_unorm,
                                reshade::api::format::b8g8r8x8_unorm}) {
        renodx::mods::swapchain::resource_upgrade_infos.push_back({
            .old_format = format,
            .new_format = reshade::api::format::r16g16b16a16_float,
            .aspect_ratio = renodx::utils::resource::ResourceUpgradeInfo::BACK_BUFFER,
            .aspect_ratio_tolerance = 0.01f,
            // Only GPU-written targets. CPU-filled textures (the WMV movie
            // frame is LockRect'ed as BGRA bytes) must keep their format, or
            // the bytes land in an fp16 surface and the movie shows black.
            .usage_include = reshade::api::resource_usage::render_target,
        });
      }

      reshade::register_event<reshade::addon_event::present>(OnPresent);
      reshade::register_event<reshade::addon_event::reshade_present>(OnReshadePresent);
      reshade::register_event<reshade::addon_event::reshade_open_overlay>(OnReshadeOpenOverlay);
      reshade::register_event<reshade::addon_event::reshade_overlay>(OnReshadeOverlay);
      break;
    case DLL_PROCESS_DETACH:
      reshade::unregister_event<reshade::addon_event::present>(OnPresent);
      reshade::unregister_event<reshade::addon_event::reshade_present>(OnReshadePresent);
      reshade::unregister_event<reshade::addon_event::reshade_open_overlay>(OnReshadeOpenOverlay);
      reshade::unregister_event<reshade::addon_event::reshade_overlay>(OnReshadeOverlay);
      reshade::unregister_addon(h_module);
      break;
  }

  renodx::utils::settings::Use(fdw_reason, &settings);
  renodx::mods::swapchain::Use(fdw_reason, &shader_injection);
  renodx::mods::shader::Use(fdw_reason, custom_shaders);

  return TRUE;
}
