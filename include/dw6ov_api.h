/* DW6 Overhaul public C API.
 *
 * Exported by the core DLL (dinput8.dll in the game folder). Other modules in
 * the same process - in particular the RenoDX HDR addon (renodx-dynastywarriors6.addon32) -
 * resolve these with GetModuleHandleW(L"dinput8.dll") + GetProcAddress, so that
 * the game's own options menu remains the single place where settings change.
 */
#ifndef DW6OV_API_H
#define DW6OV_API_H

#include <stdint.h>

#define DW6OV_API_VERSION 1u

#ifdef __cplusplus
extern "C" {
#endif

typedef enum DW6OV_WindowMode {
  DW6OV_WINDOW_FULLSCREEN = 0,
  DW6OV_WINDOW_BORDERLESS = 1,
  DW6OV_WINDOW_WINDOWED = 2
} DW6OV_WindowMode;

typedef enum DW6OV_PromptStyle {
  DW6OV_PROMPTS_AUTO = 0, /* follow the last-used controller */
  DW6OV_PROMPTS_XBOX = 1,
  DW6OV_PROMPTS_PLAYSTATION = 2,
  DW6OV_PROMPTS_KEYBOARD = 3,
  DW6OV_PROMPTS_NINTENDO = 4  /* appended: Switch glyphs (B/A positions, ZL/ZR) */
} DW6OV_PromptStyle;

/* Live settings block. Read-only for consumers; change it with DW6OV_SetSetting.
 * `generation` increments on every change so consumers can poll cheaply. */
typedef struct DW6OV_Settings {
  uint32_t struct_size;
  volatile uint32_t generation;

  /* display */
  uint32_t width, height, refresh_hz;
  uint32_t window_mode;     /* DW6OV_WindowMode */
  uint32_t vsync;           /* 0/1 */
  uint32_t fps_limit;       /* 0 = unlimited, otherwise 30..240 */

  /* image quality */
  uint32_t anisotropy;      /* 0 = game default, else 2..16 */
  uint32_t msaa;            /* 0, 2, 4, 8 */
  float render_scale;       /* 1.0 = native; >1 supersamples */
  float draw_distance;      /* stage props draw/LOD distance: 1 stock, 2 High, 3 Ultra (draw_distance.cpp) */

  /* HDR (consumed by the RenoDX addon) */
  uint32_t hdr_enabled;     /* 0/1 */
  float hdr_peak_nits;      /* 400..10000 */
  float hdr_paper_white_nits; /* 80..500 */
  float hdr_ui_nits;        /* reserved: DW6 draws HUD and scene into one buffer, so the HUD uses paper white */

  /* input */
  uint32_t prompt_style;    /* DW6OV_PromptStyle */
  float stick_deadzone;     /* 0..0.5 */

  /* quality, appended (check struct_size) */
  float shadow_scale;       /* shadow map size = 1024 x this (stock 1), 1..8 */
  /* input, appended */
  uint32_t console_layout;  /* 1: A/Cross jumps and B/Circle is Musou in battle, as on console; menus keep A = confirm */
  /* quality, appended */
  uint32_t post_aa;         /* 0 off, 1 FXAA, 2 SMAA 1x on the 3D scene (before the HUD) */
  /* display, appended */
  uint32_t frame_decouple;  /* unused since high_refresh (appended below) */
  /* content, appended */
  uint32_t ps2_roster;      /* 1: saves get the PS2 starting roster (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying); only with ps2_content 3 */
  uint32_t ps2_content;     /* PS2 stories/scenarios engine extension, test stages: 0 off, 1 verify sites, 2 + table relocations, 3 all */
  uint32_t ps2_select_all;  /* debug: Musou select shows new stories even when their scenarios are missing (do not start those) */
  /* display, appended */
  uint32_t frame_interp;    /* unused since high_refresh; the blend level is the ini key [Display] hfr_interp */
  /* content, appended */
  uint32_t ps2_maps;        /* PS2 maps 24-28 and battles 25-29 (files in mods\ps2\): 0 off, 1 verify sites, 2 on */
  /* quality, appended (bloom: applied by the RenoDX addon's bright-pass replacement, HDR on or off) */
  float bloom_strength;     /* scale on the bloom and star layers, 1.0 = vanilla, 0 = off; 0..2 */
  float bloom_threshold;    /* added to each map's bright-pass threshold, 0 = vanilla; 0..0.8 */
  /* HDR, appended */
  float hdr_highlight_strength; /* scene overrange added above paper white in linear light, 0 = SDR clip; 0..3 */
  /* quality, appended */
  uint32_t texture_replace;     /* 1: bind mods\textures\<crc>_<fmt>_<w>x<h>.dds in place of game textures (D3D9 hook; read at device creation, 0 later shows stock) */
  uint32_t texture_replace_log; /* 0 counts only, 1 + each hit/miss once, 2 + hash every texture (key discovery) */
  /* quality, appended */
  uint32_t renbu_aura;          /* glow around the player at Renbu level 1-3: 0 off, 1 stock, 2 enhanced (mods\renbu_aura texture; live) */
  /* draw distance, appended (docs/re/draw_distance.md; applied at each stage load) */
  uint32_t crowd_detail;        /* character model LOD: 0 stock, 1 high (no crowd low-model shortcut, LOD 2k/4k), 2 ultra (4k/8k) */
  float fog_scale;              /* fog end distance scale, 1.0 = stock; 1..2 */
  /* quality, appended (docs/re/movies.md; live) */
  uint32_t movie_filter;        /* FMV upscale: 0 stock bilinear stretch, 1 AMD FSR 1 (EASU + RCAS) */
  float movie_sharpness;        /* FSR 1 RCAS strength on movies, 0 = none .. 1 = max; 0..1 */
  /* quality, appended (docs/re/antialiasing.md) */
  uint32_t shadow_stable;        /* 1: uniform battle shadow map with a fixed, texel-snapped projection (no camera shimmer); live */
  /* audio, appended (docs/re/voices.md) */
  uint32_t voice_language;       /* 0 English, 1 Japanese (mods\sound\voice_jp\ bank; English if absent); applied at game start */
  /* player effects and Renbu, appended (docs/re/renbu_musou.md; live) */
  uint32_t musou_glow;           /* blue glow around the player while the Musou gauge is full: 0 off, 1 stock */
  uint32_t tome_aura;            /* enraged aura around the player while a Tome special attack is active: 0 off, 1 rage level 3, 2 rage level 2; 3/4 the same, always on */
  uint32_t renbu_mode;           /* 0 stock (built by hits, decays), 1 held at the highest unlocked Renbu level */
  /* menu, appended (overlay.cpp) */
  uint32_t menu_pause;           /* 1: the battle is paused while the overhaul menu (L3+R3 / F10) is open */
  /* display, appended (docs/re/aspect_ratio.md; live) */
  float fov_scale;               /* field of view multiplier, 1.0 = stock (16:9 horizontal view kept at any aspect); 0.75..1.5 */
  uint32_t hud_mode;             /* screens not 16:9: 0 HUD/menus kept 16:9 and centred, 1 stretched to fill */
  /* menu, appended (overlay.cpp; live) */
  uint32_t menu_position;        /* overhaul menu: 0 centred window, 1 left side bar, 2 right side bar */
  /* display, appended (docs/re/framerate.md 11) */
  uint32_t high_refresh;         /* live battle above 60 fps, simulation kept at 60 ticks/s and blended: 0 off (stock 60), 1 match the display (refresh - 3, or V-Sync), 61..1000 = that frame rate; switching on needs a restart */
  /* loading, appended (game/loading.cpp; live) */
  uint32_t fast_loading;         /* 1: the archive loader does not pause after each 1 MB it reads (stock: up to 50 ms) */
  /* rendering, appended (gfx/d3d9_hooks.cpp; live) */
  uint32_t fast_buffer_locks;    /* 1: the game's batch and effect vertex buffers are filled without waiting for the GPU (NOOVERWRITE / DISCARD) */
  /* frame pacing, appended (game/framerate.cpp; live) */
  uint32_t unpin_main_thread;    /* 1: the game's main thread may run on any processor (stock: pinned to processor 0 every frame) */
  /* rendering, appended (gfx/scene_msaa.cpp, docs/re/antialiasing.md 7; live) */
  uint32_t scene_msaa;           /* multisampling of the 3D battle view: 0 off, 2, 4, 8 (`msaa` above only edits a back buffer the game never multisamples) */
  /* guest characters, appended (game/slot42.cpp; all three apply at the next game start) */
  uint32_t menghuo;                 /* 1: Meng Huo is a playable officer; needs his files (installer, Mods tab) */
  uint32_t menghuo_level50;         /* 1: he is level 50 with every skill; save_guests.dat keeps what he has earned */
  uint32_t menghuo_unlock_in_battle; /* 1: he is unlocked by a target of Han Zhong (Shu side), 0: there right away */
} DW6OV_Settings;

typedef uint32_t(__cdecl* PFN_DW6OV_GetApiVersion)(void);
typedef const DW6OV_Settings*(__cdecl* PFN_DW6OV_GetSettings)(void);
/* key is the INI key name, e.g. "hdr_peak_nits". Returns 1 if applied. */
typedef int(__cdecl* PFN_DW6OV_SetSetting)(const char* key, double value);
/* Legacy: always 0 since the built-in menu (L3+R3 / F10) became the overhaul's menu, so add-ons that
 * poll it no longer open ReShade's overlay on a pad chord. Kept so older add-ons still resolve it. */
typedef int(__cdecl* PFN_DW6OV_PollMenuChord)(void);
/* The add-on reports ReShade's overlay state (Home key); pads read neutral while open. */
typedef void(__cdecl* PFN_DW6OV_SetMenuOpen)(int open);
/* Appended (docs/re/framerate.md 9.7). The add-on reports every ReShade present event: api 9 for the
 * game's D3D9 swap chain, 11 for the D3D11 swap chain that is shown; native_device is that device
 * (IDirect3DDevice9* / ID3D11Device*). With [Display] hdr_single_present=1 the core then skips the
 * host D3D9 Present of a frame the D3D11 swap chain has presented. Optional: older cores lack it. */
typedef void(__cdecl* PFN_DW6OV_OnAddonPresent)(int api, void* native_device);
/* A third api code (docs/re/framerate.md 10), sent right after 11 at the same event: native_device is
 * then the D3D11 swap chain (IDXGISwapChain*). The core reads its frame statistics for the frame-time
 * log. Cores that do not know the code ignore it. */
#define DW6OV_ADDON_API_SWAPCHAIN 1011

#ifdef DW6OV_BUILDING_CORE
__declspec(dllexport) uint32_t __cdecl DW6OV_GetApiVersion(void);
__declspec(dllexport) const DW6OV_Settings* __cdecl DW6OV_GetSettings(void);
__declspec(dllexport) int __cdecl DW6OV_SetSetting(const char* key, double value);
__declspec(dllexport) void __cdecl DW6OV_OnAddonPresent(int api, void* native_device);
#endif

#ifdef __cplusplus
}
#endif
#endif /* DW6OV_API_H */
