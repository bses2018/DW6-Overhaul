# Feature catalogue: everything the overhaul adds

Written 2026-12-21 for the installer / mod-manager design ([distribution.md](distribution.md), [installer_pipeline.md](installer_pipeline.md)). It lists every feature, fix and content addition, grouped into installer components. Sources: README.md, the author's private test notes (up to the 2026-12-21 test), `src/core/config.cpp` (settings), `src/gfx/overlay.cpp` and `src/hdr/addon.cpp` (menu labels), and the `docs/re/*.md` notes.

## How to read this

**Needs** (what the player must have):
- *Nothing*: the DLL alone.
- *PC game*: the English PC release, identified by its exe: `DW6_WIN.exe` with PE timestamp `0x48B40000` (see the inputs table).
- *PS2 ISO*: the US disc, SLUS-21774: the disc image, or a folder of the disc's files (for the movies the folder needs `LINKMOV0.BIN` and `LINKMOV1.BIN`).
- *360 ISO*: the Xbox 360 disc: the image, or the extracted disc folder (`default.xex`, `movie\`).
- *JP PC files*: files from the Japanese PC release (voice bank, sound-effect bank).
- *JP PS2 disc*: the Japanese PS2 release, Shin Sangoku Musou 5 Special (its voice and sound archives).
- *GPU run*: a local Real-ESRGAN pass on the player's GPU (hours).
- *Pack*: a prebuilt download (not hosted yet).
- *ffmpeg*: ffmpeg for the voice, BGM and movie conversions. The release bundles it (`bin\ffmpeg.exe`, an LGPL build), so the player never provides it.

**Switch** (where the player turns it on or off):
- A menu page plus the ini key, for example "Graphics > Anti-aliasing (`post_aa`)". The overhaul menu opens with L3+R3 or F10. With the HDR add-on installed, the same settings also sit on the DW6 Overhaul tab of ReShade's overlay (Home key).
- "ini only": a key in `dw6overhaul.ini` with no menu entry.
- "always on": no switch.

**Default** is the value in `src/core/config.cpp` (what a fresh ini gets). `python -I tools/release/check_settings.py` compares this file with the code: every setting must be named here, and the defaults of the menu must agree.

**Status:**
- **Confirmed**: the author tested it in game and said it works (2026-12-12 to 2026-12-21).
- **Untested**: installed or built, but no result recorded.
- **Experimental**: works as a test only, off by default, or has a known problem.

"Docs" are paths under `docs/`. Everything the author has not explicitly confirmed is marked untested, even if the log looked right.

## What the installer writes and what the player toggles

Two layers exist.

1. **Code, switched at run time.** Almost every feature is code inside `dinput8.dll` (and the HDR add-on). The player switches it in the overhaul menu while playing. The settings are saved in `DW6 PC\dw6overhaul.ini`. Nothing needs installing per feature. The installer only decides the initial values in that ini. A fresh ini gets the defaults in the tables below.
2. **Data packs, built or copied once.** Everything under `DW6 PC\mods\` is data. The DLL reads it in place of archive files. The installer's job is to decide which packs to build or copy, and then to set the ini keys that make the DLL look at them.

Installer-written files and what controls each:

| Written by the installer | Folder or file | Read when | Needs | Linked ini key |
|---|---|---|---|---|
| The DLL and the add-on | `dinput8.dll`, `renodx-dynastywarriors6.addon32` | Always | Nothing | n/a |
| ReShade (download, not bundled) | `d3d9.dll` | HDR only | Nothing | n/a |
| Large Address Aware flag on the exe (backup `DW6_WIN.exe.pre-laa.bak`) | `DW6_WIN.exe` | Always | PC game | none; needed by the PS2 maps and hi-res textures. `install.ps1` does not do it yet |
| PS2 content pack | `mods\ps2`, `mods\action`, `mods\ui`, `mods\common`, `mods\camera`, `mods\scenario`, `mods\effect` (about 330 MB) | At each load | PS2 ISO | `ps2_content=3` and `ps2_maps=2` (code defaults are 0) |
| PS2 voice and BGM packs | `mods\sound\voice`, `mods\sound\sndstg`, `mods\bgm` (about 540 MB with Japanese voices) | At each load | PS2 ISO + ffmpeg | none (a missing file falls back to stock) |
| Japanese voices | `mods\sound\voice_jp` | At game start | JP PC files or the JP PS2 disc (with the PS2 voices, the PS2 lines are added: in Japanese from the Japanese PS2 disc when it is given, else in English) | `voice_language=1` |
| Japanese battle shouts | `mods\sound\se_jp` (69-72 MB) | At game start | JP PC files or the JP PS2 disc (+ ffmpeg) | `voice_language=1` |
| Movies | `mods\movie\movieNNN.wmv` or `.mp4` (7.9 GB) | At each movie | 360 ISO (000-191) and/or PS2 ISO + ffmpeg (193-255) | none |
| Hi-res textures | `mods\textures` (9.3 GB, 3,620 DDS + `aliases.txt`), `mods\renbu_aura` | At device creation | GPU run or pack | `texture_replace=1` (the default); the enhanced Renbu smoke shows with `renbu_aura=2` |

A player who builds nothing under `mods\` still gets every runtime feature below that says "Needs: nothing".

Known interactions an installer must respect:
- Some `mods\` files are interdependent: "all six files go in or out together" for the Ru Xu Kou set (TODO). The kit tables for the six PS2 moveset characters are merged, so "remove the whole kit, not single characters" (TODO). Ship these as one component.
- The PS2 content has two code switches (`ps2_content`, `ps2_maps`) and several debug switches. A pack built but not enabled in the ini does nothing.
- The hi-res PS2 art (`btl25-29_e.lzp`, `camp_e`, `chara*`, `stsel_e`, the five `*-BriefingGround.g1t`, DDS `9871ba54`) comes with the texture option (distribution.md §6.5). Without it the installer keeps the plain CPU builds.

## Component 1: Core (required)

DLL, menu and bug fixes. Needs the PC game unless stated.

| Feature (player wording) | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Overhaul DLL (`dinput8.dll`) | Loads in front of the game, hooks Direct3D 9, DirectInput and the exe's fixed addresses. An unknown exe build only gets the generic D3D9 / DirectInput features. | PC game | always on | on | Confirmed | README, `src/core` |
| Settings file | `dw6overhaul.ini`. Keys added by a newer build are written back on start. | Nothing | file | n/a | Confirmed | `src/core/config.cpp` |
| DW6 Overhaul menu | Own in-game menu, with or without ReShade. Looks like a screen of the game. Pages: Display, Graphics, Gameplay, Controls, Challenges. What waits for a restart gets a button "Restart the game" right under it. LB/RB changes page, left/right changes a value, X puts it back to its default, B/Start closes. Every setting is explained; the footer shows the controller's buttons. | Nothing | L3+R3 or F10 | on | The menu before 2026-12-25 was confirmed; the new one is tested offline only | [overhaul_menu.md](overhaul_menu.md), re/ui.md |
| Pause the battle while the menu is open | Freezes the battle while the menu shows. | Nothing | Controls > Pause the battle (`menu_pause`) | off | Untested (menu confirmed; the option itself not reported) | TODO §2 |
| Place of the menu | Left or right: a bar at that side, with the battle beside it. Centre: in the middle of the screen. | Nothing | Controls > Menu position (`menu_position`: Left / Centre / Right) | Right | Untested | overhaul_menu.md |
| ReShade overlay tab | The same settings on the "DW6 Overhaul" tab of ReShade's overlay. | ReShade | ReShade's Home key | on when ReShade is present | Untested (the author tested the own menu with ReShade) | `src/hdr/addon.cpp` |
| Graphics auto-detect fix | KOEI's GPU check only knew 2008 cards, so a modern GPU got MEDIUM and "HIGH" turned things down. Modern GPUs now count as high-end. A first run and the DEFAULT buttons choose every graphics option at maximum plus Native resolution. Existing saves are untouched. | PC game | always on | on | Confirmed (verified with `save.dat` set aside) | TODO §3 |
| Anisotropic filtering 16x | Forces 16x on every sampler. | Nothing | Graphics > Texture filter (`anisotropy`: Original / 2x / 4x / 8x / 16x) | 16x | Confirmed | TODO §3 |
| Loose-file loader | Files in `mods\` replace archive files by path. Served from the file pointer, so any size fits (growth capped at about 400 MB), and `voice.bin` grows in place past the archive end. | PC game | always on | on | Confirmed (the PS2 content relies on it) | README, re/map_extension.md |
| Address-space guard | Logs "no address space left" instead of crashing when mods exceed the archive window: 4 GB, of which the game's own archive takes 1.6 GB. | PC game | always on | on | Confirmed (the author: menu, a stock and a PS2 stage with every appended file above 2 GB) | TODO §0 |
| Names and life bars | The game's button that hides the names and life bars above units until the next battle (Back/View, Share/Create) does nothing. | PC game | Gameplay > Names and life bars (`[Display] keep_life_bars`) | Always on | Untested | `src/game/life_bars.cpp`, re/ui.md |
| Fast loading | The archive loader's pause after each 1 MB chunk (50 ms outside battle setup) becomes Sleep(0); load waits of 0.25 s or more are logged. | PC game | Display > Fast loading (`[Loading] fast_loading`) | on | Confirmed (the author: loads are near-instant) | `src/game/loading.cpp`, re/sm5mod_review.md |
| Fast buffer uploads | The game's batch sprite and effect vertex buffers are locked with NOOVERWRITE / DISCARD instead of waiting for the GPU (three exe call sites, DYNAMIC buffers only). | PC game | Display > Advanced > Fast effect drawing (`[Display] fast_buffer_locks`) | on | Confirmed (battle A/B: lock wait 2.5-2.9 -> 0.04 ms per frame, busy time about 3 ms lower, no artefacts) | `src/gfx/d3d9_hooks.cpp`, re/sm5mod_review.md |
| Free main thread | The frame limiter's per-frame `SetThreadAffinityMask(main thread, 1)` is skipped, so Windows may run the game's main thread on any core instead of only CPU 0. | PC game | Display > Advanced > Use any CPU core (`[Display] unpin_main_thread`) | on | Likely (battle A/B with a busy GPU: on CPU 0 100% -> 8%, p99 13.5-18.8 -> 10.7-14.6 ms, worst frame 16-95 -> 11-17 ms) | `src/game/framerate.cpp` |
| Engine fixes (from SM5MOD) | All 24 area entries of a stage are read (stock 20), a shadow caster without a model no longer ends the shadow pass, the per-viewport stage byte, a guard for undefined camps, six world-to-grid clamps (out-of-range ones logged), an empty base spawn row no longer reads before its cell list, leaving a battle no longer crashes when one of its files was empty (He Bei of the PS2 content), and the battle effect pool is 24 MB (stock 12 MB; the game arena has about 130 MB spare in battle). | PC game | always on | on | Confirmed (Jie Ting shadows) | `src/game/engine_fixes.cpp`, re/sm5mod_review.md |
| Frame-time diagnostic | Writes frame-time percentiles and a limiter warning to `dw6overhaul.log`. | Nothing | ini only: `[Debug] frame_stats` | 1 (0 off, 2 also a line per hitch) | Confirmed (pacing p99 18.6 ms, max 19 ms in the 2026-12-21 log) | re/framerate.md §8 |
| Debug switches | `watch_unit_list` (hardware write watch), `freemode_all_ps2` (lists every PS2 scenario), `ps2_select_all`, `texture_replace_log`, `ps2_diag` (more lines about the PS2 content in the log), `limiter_spin` (the 60 fps limiter waits without giving up the processor), `test_orochi_chain` (Lu Bu with Orochi's square chain), `append_start_mb` (where mod files past the archive end start, in MB; 0 = right after it). For testing only. | PC game | ini only | off | Experimental | TODO |
| Keys for special cases | `width`, `height` (written for the log only; the size is chosen in the game's Options > Graphics), `refresh_hz` (rate of real full screen; 0 = that of the desktop), `hdr_single_present` (with HDR each frame is shown once, so frame counters are right; 0 = as before 1.0), `hdr_ui_nits` (kept for old files; the HUD follows Paper white). | Nothing | ini only | as they should be | n/a | re/framerate.md 9.7 |

## Component 2: Display and graphics

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Resolution list up to 5K | The game's own Options > Graphics list holds Native (any shape), 1280x800 (Steam Deck), 1080p, 1920x1200, 2560x1080, 1440p, 3440x1440, 3840x1080, 4K, 5120x1440 and 5K. Older saved choices carry over. Modes above the monitor are downsampled. | PC game | game's Options > Graphics | Native | Confirmed (ultrawide tested) | README, `src/game/resolution.cpp` |
| Ultrawide, super-ultrawide, 16:10 and Steam Deck view | Shows more of the battlefield instead of black bars. HUD, menus and movies stay in a centred 16:9 frame. Based on TLin-Y's DW6_ARFix (MIT). | PC game | always on at those aspect ratios | on | Confirmed (ultrawide; 16:10 / 1280x800 not reported) | re/aspect_ratio.md |
| Field of view | Multiplier on the horizontal view (0.75 to 1.5). | PC game | Display > Field of view (`fov_scale`) | x1.00 | Confirmed | re/aspect_ratio.md |
| HUD on wide / tall screens | Keep the HUD 16:9 and centred, or stretch it. | PC game | Display > HUD on wide screens (`hud_mode`) | 16:9, centred | Confirmed (ultrawide; stretch mode not reported separately) | re/aspect_ratio.md |
| Window mode | Exclusive fullscreen, borderless or windowed. With the HDR add-on the game always runs borderless. | Nothing | Display > Window mode (`window_mode`) | Borderless | Confirmed | README |
| V-Sync | On: no torn picture, with a little more input delay. Off: the least delay; best with a G-Sync or FreeSync display. | Nothing | Display > V-Sync (`vsync`) | off | Untested | |
| Frame rate limit | Precise extra limiter. Leave at 0 (unlimited): DW6 runs one simulation step per frame, so a cap below 60 slows the game; above 60 it changes nothing (use Battle frame rate). | Nothing | Display > Advanced > Frame rate limit (`fps_limit`, 0 = unlimited) | 0 | Confirmed (60) | re/framerate.md |
| High frame rate in battle | Live battle at the display's rate (or 90-240 fps): the simulation stays at 60 ticks/s and the camera, officers, horses and soldiers are blended between ticks. Menus, preparation, pause and movies stay at 60. About 17 ms more input delay; effects, cloth and HUD animate at 60. Switching on needs a restart. Replaces the old `frame_decouple` / `frame_interp` keys. | PC game | Display > Battle frame rate (`high_refresh`: 0 off, 1 match the display, 61+ = fps); ini only: `hfr_interp`, `hfr_effect_camera`, `hfr_hud_markers` | match the display (stays 60 on a 60 Hz screen) | Confirmed in game 2026-12-21 (speed, Musou, cutscenes) | re/framerate.md §11 |
| Anti-aliasing | Post-process AA on the 3D scene before the HUD, so text stays sharp. Works with HDR. | Nothing | Graphics > Anti-aliasing (`post_aa`: Off / FXAA / SMAA) | SMAA | FXAA confirmed; SMAA looked fine to the author | re/antialiasing.md |
| MSAA of the battle view | True multisampling of the 3D battle scene (characters, weapons, buildings), resolved before the post effects and the HUD; combine with SMAA. Not for foliage and hair cut-outs. At 4K with HDR about 0.2 / 0.4 / 0.8 GB of video memory for 2x / 4x / 8x. Applies at once. | Nothing | Graphics > Battle MSAA (`scene_msaa`: 0, 2, 4, 8) | off | Confirmed by the author at 4x and 8x (4K HDR) | re/antialiasing.md §7 |
| Off-screen composite fix | AA no longer filters off-screen composites (a 4K thrash that hitched). | Nothing | always on | on | Confirmed (pacing log) | re/framerate.md §8 |
| Supersampling | A resolution above the monitor's is downsampled automatically. `render_scale` and `msaa` keys exist but do nothing (the game asks for 0 samples); real MSAA is `scene_msaa`. | PC game | pick a larger resolution | n/a | Confirmed (downsampled modes); the keys are experimental | re/antialiasing.md |
| Shadow resolution | Battle shadow map 1024 (stock), 2048, 4096 or 8192. | Nothing | Graphics > Shadow quality (`shadow_scale`) | 4096 | Untested | re/antialiasing.md |
| Stable shadows | Fixed, texel-snapped shadow projection so shadows stop shimmering. | Nothing | Graphics > Stable shadows (`shadow_stable`) | on | Untested | re/antialiasing.md §4 |
| Draw distance | Stage objects draw and switch to low detail farther away (Stock / High / Ultra); ground and hills keep their fine textures farther out. Applies from the next battle. | PC game | Graphics > Draw distance (`draw_distance`) | Ultra | Partly confirmed ("Ultra looks better", trees much better). Pop-in and LOD still judged poor. | re/draw_distance.md |
| Character detail distance | Soldiers keep full models and the character cull distance is raised (Stock / High / Ultra). Includes the officer pool policy: on High/Ultra in single player, spare pool ids are reserved for squad leaders so officers pop in less. | PC game | Graphics > Crowd detail (`crowd_detail`) | Ultra | Untested (pool policy watched in the log; author sees officers pop in mostly at 8-10k) | re/draw_distance.md §2.7 |
| Fog distance | Pushes the distance haze back (x1.00 to x3.00). Applies from the next battle. | PC game | Graphics > Fog distance (`fog_scale`) | x3.00 | Confirmed (author: x2-3 "looks a lot better") | re/draw_distance.md |
| Palette-arena fix for trees | Larger arenas on High/Ultra stop a Xia Pi crash. | PC game | always on with High/Ultra | on | Untested | TODO |
| Bloom strength / threshold | Scales the glow around bright areas and sets how bright a pixel must be to glow. Needs the HDR add-on and LIGHTING on in Options. Fixes the bloom running too hot after the FP16 upgrade. | HDR add-on | Graphics > Bloom strength (`bloom_strength`), Graphics > Bloom threshold (`bloom_threshold`) | 0 (off) / +0.00 | Untested (tuning still open) | re/lighting.md §7 |
| Texture replacement hook | Binds `mods\textures\<crc>_<fmt>_<w>x<h>.dds` in place of game textures (read on a background thread). Only does something when the hi-res pack exists (component 9). | Hi-res textures | ini only: `texture_replace` | on (does nothing without the pack) | Untested (author runs it on) | re/texture_upscale.md §3 |
| 4K UI textures | Upscaled menu and HUD textures through the override. | Hi-res textures | with component 9 | n/a | Untested | TODO §3 |

## Component 3: HDR

Needs ReShade with add-on support (Direct3D 9, installed as `d3d9.dll`) and Windows HDR on. ReShade is not bundled.

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| HDR output | RenoDX add-on replaces 8 post-process shaders, upgrades render targets to FP16, and presents scRGB through a D3D11 swap chain. With HDR off the game runs its stock shaders. | ReShade + add-on | Graphics > HDR (`hdr_enabled`) | off | Confirmed (toggle works in the menu) | README, `src/hdr` |
| HDR frame handoff sync | The HDR add-on's copy of each frame waits until the graphics card has finished it, so no frame is shown twice in place of the next (was "120 fps that feels like 60"). About 0.5-2 ms per frame. | ReShade + HDR add-on | `[Display] hdr_sync_handoff` (ini only; 0 off, 1 wait, 2 also flush early) | 1 | Confirmed (2026-12-23: 0 unfinished frames, the author: "looks good") | `src/gfx/d3d9_hooks.cpp`, re/framerate.md §10 |
| Peak brightness | Display peak in nits. | HDR | Graphics > Peak brightness (`hdr_peak_nits`) | 1000 | Confirmed | README |
| Paper white | Scene and HUD brightness (203 nits reference). The menu itself is drawn at paper white. | HDR | Graphics > Paper white (`hdr_paper_white_nits`) | 203 | Confirmed | README |
| Highlights | How far sunlit surfaces vanilla clipped may rise above paper white. | HDR | Graphics > Highlights (`hdr_highlight_strength`) | 1.00 | Untested | re/lighting.md |
| HDR warnings | The Graphics page says when the add-on is not loaded or Windows HDR is off. | HDR | always on | on | Confirmed (page shown) | `src/gfx/overlay.cpp` |
| ReShade controller navigation | `install.ps1` sets `GamepadNavigation=1`, resets a stale ReShade layout and raises the font on 4K screens. | ReShade | installer | on | Confirmed | TODO §2 |
| RTSS frame-cap warning | With HDR every frame presents twice, so a global RivaTuner limit halves the frame rate. The log warns. The user fix is an RTSS profile for `DW6_WIN.exe` with limit 0. | HDR | always on (log) | on | Confirmed (cause known; the warning stands on the author's PC) | README |

## Component 4: Controls and UI

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Controller support (SDL3) | Xbox 360/One/Series, DualShock 4, DualSense, Switch Pro and most others, up to 4 pads, hot-plug, rumble. The game sees them as its own Xbox 360 pad, so no rebinding. | Nothing | always on | on | Confirmed | README, `src/input` |
| Console battle buttons | Square/X attack, Triangle/Y charge, Cross/A jump, Circle/B Musou, with A/Cross still confirming in menus. | PC game | Controls > Battle buttons (`console_layout`: PC original / Console) | Console | Confirmed | TODO §1 |
| Button prompt icons | Menu prompt bars show PlayStation, Xbox, Nintendo Switch or keyboard icons, following the last device used. Not covered: battle tutorials. | PC game | Controls > Button icons (`prompt_style`: Automatic / Xbox / PlayStation / Nintendo Switch / Keyboard) | Automatic | PlayStation confirmed (prompts on show-model, outfits, weapons screens). Switch icons untested. | re/ui.md |
| D-pad menus | D-pad navigates menus. In live battle it does nothing (Down is the horse call). | PC game | always on | on | Untested (in-battle rule) | TODO §1 |
| Pause-map rotate on the right stick | The pause map rotates and tilts with the right stick; the key caps are repainted as stick arrows. | PC game | always on | on | Confirmed | TODO §1 |
| Stick deadzone | Ignores small stick movement. | Nothing | Controls > Stick dead zone (`stick_deadzone`) | 0.15 | Untested | |
| Connected controllers list | Shows each connected pad. | Nothing | Controls page | on | Untested | |
| Keyboard and mouse | Mouse-look and default binds. | n/a | not built | n/a | Not built | README Roadmap |
| Movie upscaling filter | See component 8. | | | | | |

## Component 5: Gameplay tweaks

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Renbu overhaul (toggle) | Your Renbu rank stays at the highest rank your officer has unlocked. No build-up, no decay, no loss on hits. AI officers unchanged. | PC game | Gameplay > Renbu rank (`renbu_mode`: 0 Original / 1 Always highest) | Always highest | Confirmed (on PC and, since the fix, PS2 maps; held at max on map 27) | re/renbu_musou.md |
| Renbu aura | The glow around your officer at Renbu rank 1-3: Off, Stock, or Enhanced (smoke texture rebuilt at 4x). | Hi-res textures for Enhanced | Gameplay > Renbu aura (`renbu_aura`) | Off | Untested | re/texture_upscale.md §9 |
| Musou-full glow | The blue glow while the Musou gauge is full. Off keeps the gauge and its sound. | PC game | Gameplay > Full Musou glow (`musou_glow`: Original / Off) | Off | Confirmed | re/renbu_musou.md |
| Enraged aura (Tome attacks) | Plays the enraged aura that officers like Lu Bu (Hu Lao Gate) and Xiahou Yuan (Tong Gate) show, around the player during a Tome special attack. Choices: Off, Level 3, Level 2, Level 3 always on, Level 2 always on. | PC game | Gameplay > Tome aura (`tome_aura`) | Level 3 (Lu Bu) | Confirmed (aura works; the "always on" choices were added after that test and are untested) | re/renbu_musou.md §3 |
| Aura of the evolved outfit | A coloured aura around your officer while you wear outfit 8 (evolved), and around Orochi and Orochi X in every outfit, in their own colours: Off, Lightning, Energy flames (a burning cloud around the whole body), or Both. A look only, no strength. Colours from `aura.txt` next to the outfit, else white. | Extra outfits, or Orochi or Orochi X | Gameplay > Aura (`evolved_aura`) | Lightning | Both seen in the game | re/renbu_musou.md §3.3, re/evolved_glow.md |
| Transformation in battle | In outfit 1 or 2 your officer turns into his evolved look (outfit 8), with its aura, during a Musou attack, or also while a Tome special attack lasts, and back afterwards. Or you call it up: with a full gauge the first press of the Musou button turns him, with a move of its own and at no cost, the second one is the attack, and he turns back when it is over. On foot only. A look only, no strength. A level he needs for it can be set. | Extra outfits with the evolved ones | ini only: `[Content] transform` (0 never, 1 Musou, 2 Musou and Tome, 3 called up with the Musou button), `transform_level` (0-50) | Off | 1 tried in the game, 3 not yet | re/more_outfits.md §13.12, 13.13 |
| When the aura shows | Always, or Full Musou or Tome only: it comes with a full Musou gauge, stays through the Musou attack, and burns while a Tome special attack lasts. | Extra outfits | Gameplay > Aura shows (`evolved_aura_when`) | Always | Untested | re/evolved_glow.md |
| Spawn and pop-in policy | See Character detail distance in component 2. | | | | | |

## Component 6: PS2 content

Everything here needs the PS2 ISO (US, SLUS-21774) and the PC game. It runs only when `ps2_content=3` and `ps2_maps=2` are set (code defaults are 0), and the data is built into `mods\`. Hi-res variants of the art belong to component 9.

### 6a. Roster and Musou modes

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| PS2 starting roster | With the PS2 content (`ps2_content=3`), new and existing saves get the six PS2 characters (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying) as starters, as on PS2. Stored at the next save, and the PS2 rows go in a side file `save_ps2.dat` (back it up with `save.dat`). Without the PS2 content the six keep their PC unlock conditions (stock behaviour). The flags only go from locked to unlocked, so a save never loses a character it has. | PS2 ISO (the PS2 content) | Content > `ps2_roster` (ini only; the manager does not write it) | on with the PS2 content | Confirmed (character select shows them) | re/unlocks.md |
| Six Musou modes (rows 18-23) | Story select, Musou rings (7 stories per kingdom on the 5-slot ring), art, banners, chapter order, all as the PS2. | PS2 ISO | `ps2_content` (ini only; 3 = all) | off | Partly confirmed: Yue Ying's and Ma Chao's rows load, Musou rings show for unlocked rows. Other rows untested. | re/story_select.md, re/engine_extension.md |
| Story, narration and loading text | Extended stsel / snsel / narration / loading `.mes` text for the new rows and scenarios. | PS2 ISO | with `ps2_content` | off | Confirmed for Xu Chang label and blurb; the rest untested | re/story_text.md |
| Chapter movies for the new rows | The 60 story movies of rows 18-23 play under their PC ids (see component 8). | PS2 ISO + ffmpeg | with `ps2_content` | off | Untested | re/engine_extension.md, formats/ps2_movies.md |
| Story-end recap fix | Stops the crash after Cao Pi's story (battle-keyed thumbnail table). | PS2 ISO | with `ps2_content` | off | Untested | re/story_end.md |
| Unlock progression | PS2 rules: the six are starters, later chapters unlock by clearing the previous Musou chapter, Free Mode clears unlock nothing. | PS2 ISO | with `ps2_content` | off | Untested | re/unlocks.md |
| Free Mode list | 32 columns, 24 battles in the PS2 order. Labels like "Cao Pi's Forces Scenario" for the Wei sides of Shi Ting and Xu Chang. | PS2 ISO | with `ps2_content` | off | Confirmed (24 battles; Xu Chang label and blurb) | re/unlocks.md §4, re/battle_ids.md |
| Free Mode preview art | Stage pictures for battles 25-29 in `snsel_e.lzp`. | PS2 ISO | with `ps2_maps` | off | Untested | TODO |

### 6b. Characters and movesets

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Mythic weapons: a look of their own in battle | The fourth weapon of each of the 41 officers: his Strength weapon in gold and dark steel with red ribbons, made from your own files. Zhao Yun, Guan Yu, Lu Meng, Zhou Tai and Cao Cao can have theirs from Warriors Orochi 3. Without the files the Standard weapon is shown. | None; five of them better with Warriors Orochi 3 Ultimate Definitive Edition | launcher, Content > Picture; the five from Warriors Orochi 3 only with `tools/weapon/mythic_looks.py --wo3u` | on with the files | Not yet tried in game | re/mythic_weapons.md 5.7 |
| Stats of 1,000 (test) | Life, Musou, attack and defence of the players' officers are 1,000. The planned reward for an officer's stage on Master; it cannot be earned yet. The save does not change. | None | `[Tests] test_full_stats` | off | Not yet tried in game | re/mythic_weapons.md 7 |
| Six PS2 movesets | PS2 attacks, animations, hit boxes, weapons and effects for Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying. One kit; remove or install it whole. | PS2 ISO | `ps2_content=3` | off | Partly confirmed: Ma Chao's moveset loads and attacks hit (2026-12-12), Zhang He's weapon shows. The other four untested. | re/movesets.md, re/moveset_tables.md |
| Empires effects | The six PS2 characters' real attack effects from Dynasty Warriors 6: Empires instead of the closest PC ones. | Empires PS3 disc (BLES-00540), the PS2 content | launcher, Content > Stories and maps | off | Works on the author's install; built by the installer: not yet tried in game | re/character_import.md 10, installer_pipeline.md 9 |
| Meng Huo | A 42nd playable officer from Empires with his own model, moveset, pictures, skill tree and voice. Progress in `save_guests.dat`, next to `save.dat`. Option: unlock him in battle. | Empires PS3 disc (BLES-00540), the PS2 content | launcher, Content > Officers (`[Content] menghuo`, from the next start) | off | He is confirmed in game; the options and an install by the launcher are not yet tried in game | re/character_import.md 11, installer_pipeline.md 9 |
| Orochi, Jiang Wei, Da Qiao | Added officers with their own models, outfits, moves, weapons, pictures and voices. Progress in `save_guests.dat`. | Orochi: Warriors Orochi 3 Ultimate Definitive Edition (better with Warriors Orochi 2 and Musou Orochi Z). Jiang Wei: Dynasty Warriors 8, Warriors Orochi 3 Ultimate Definitive Edition, Musou Orochi Z. Da Qiao: the first two (her fans: Musou Orochi Z). None needs the PS2 content | launcher, Content > Officers (`[Content] orochi`, `jiangwei`, `daqiao`) | off | Work on the author's hand install; the installer makes them with the same converters, its own install is not yet tried in game | re/import_orochi.md, installer_pipeline.md 9 |
| Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu, Keiji | Six more added officers with their own models, moves, weapons, effects, pictures and voices. Progress in `save_guests.dat`, Tadakatsu's and Keiji's in `save_guests2.dat`. | Warriors Orochi 3 Ultimate Definitive Edition (no PS2 content needed); better with Warriors Orochi 2 (English voice) and Musou Orochi Z (true effects) | launcher, Content > Officers (`[Content] orochix`, `daji`, `kiyomori`, `wukong`, `tadakatsu`, `keiji`) | off | The installer's files are the same as those of the converters run by hand (Orochi X: compared with the author's install); its own install is not yet tried in game | re/new_characters.md, installer_pipeline.md 9 |
| Added officers: unlocking | Meng Huo can first have to be unlocked in the Battle of Han Zhong (`menghuo_unlock_in_battle`). Levels are changed with the save editor of the launcher; the old options for level 50 are gone. | Meng Huo | launcher, Content > Officers (`[Content]`) | off: there from the start | not yet tried in game | re/character_import.md 11 |
| Movesets: Dian Wei's axe | The axe instead of the ball on a chain, with its moves, four weapons and cards. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `dianwei=axe`) | off | Offline tests only, not yet played | re/moveset_sets.md 12 |
| Movesets: Lu Bu's halberd, Da Qiao's staff, Guan Ping's great sword, Wei Yan's double voulge, Xiahou Dun's podao, Lu Xun's twin swords, Sun Ce's tonfas | Another weapon with its moves, four weapons and cards. | Dynasty Warriors 8; the staff: Da Qiao | launcher, Content > Movesets (`[Movesets]`) | off | On the author's hand install; an install by the launcher is not yet tried in game | re/moveset_sets.md |
| Movesets: Huang Zhong's bow | A bow instead of the blade: most attacks are shots. With its moves, four weapons and cards. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `huangzhong=bow`) | off | Offline tests only, not yet played | re/moveset_sets.md 15 |
| Movesets: Xiahou Yuan's bow and rod | A bow and a rod instead of the blade: he strikes with the rod and shoots it off as an arrow. With its moves, four weapons and cards. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `xiahouyuan=bowrod`) | off | Offline tests only, not yet played | re/moveset_sets.md 18 |
| Movesets: Meng Huo's gauntlets | **Experimental, not ready** (author): he jumps from place to place and many blows miss. Iron gauntlets on both fists instead of the pillar. With its moves, four weapons and cards. | Dynasty Warriors 8 and Meng Huo as an officer | launcher, Content > Movesets (`[Movesets]`, `menghuo=gauntlets`) | off | Played, not ready; left as it is for now | re/moveset_sets.md 16 |
| Movesets: Dong Zhuo's bombs | He throws bombs that burst instead of swinging the club. With his moves, four weapons and cards. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `dongzhuo=bomb`) | off | Offline tests only, not yet played | re/moveset_sets.md 17 |
| Movesets: Sun Shang Xiang's wheels | Two bladed wheels instead of the bow: she cuts with them, throws them and catches them again. With its moves, four weapons and cards. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `sunshangxiang=wheels`) | off | Offline tests only, not yet played | re/moveset_sets.md 19 |
| Movesets: Taishi Ci's twin rods | A heavy rod in each hand, quick and flowing. With its moves, four weapons and cards. His rods of DW6 Special stay the default choice. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `taishici=rods`) | off | Offline tests only, not yet played | re/moveset_sets.md 20 |
| Movesets: Ling Tong's nunchaku | Two sticks on a chain, fast blows and high kicks. With its moves, four weapons and cards. His staff of DW6 Special stays the default choice. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `lingtong=nunchaku`) | off | Offline tests only, not yet played | re/moveset_sets.md 21 |
| Movesets: Zhen Ji's flute | The flute of the other games: music that strikes everybody around her, and high kicks. With its moves, four weapons and cards. Her whip stays the default choice. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `zhenji=flute`) | off | Offline tests only, not yet played | re/moveset_sets.md 22 |
| Movesets: Zhou Tai's curved sword | A long curved sword that he draws for each cut and puts back into its scabbard. With its moves, four weapons and cards. His own sword and moves stay the default choice. | Dynasty Warriors 8 | launcher, Content > Movesets (`[Movesets]`, `zhoutai=curvedsword`) | off | Offline tests only, not yet played | re/moveset_sets.md 23 |
| Outfits of other games | Up to six more outfits per officer: Dynasty Warriors 3, 4, 5, 7, 8 and the evolved ones of Strikeforce. | Warriors Orochi 3 Ultimate Definitive Edition for all but 8; Dynasty Warriors 8 for 8. Instead of the first: Dynasty Warriors 8 (3-5: its costume packs) and Strikeforce | launcher, Content > Outfits (`[Content] extra_outfits`) | off | On the author's hand install; an install by the launcher is not yet tried in game | re/more_outfits.md, re/import_dw8_outfits.md |
| When the further outfits open | From the start; level by level (number 2 at level 5, then 10, 15, 20, 25, 30, 40, number 9 at level 50); or all at level 25, as the second outfit in the original game. | Extra outfits | launcher, Content > Outfits (`outfit_unlock`) | From the start | Untested | re/more_outfits.md |
| King horses: pictures, and the bodies of the Demonic Red Hare and Matsukaze | Golden, red and violet walls on the cards; own bodies for these two. | None; the bodies: Warriors Orochi 3 Ultimate Definitive Edition | launcher, Content > Picture | pictures on | Not yet tried in game | re/king_horses.md |
| Challenges | A personal battle for every officer, the added ones too: won on Master or Chaos under its conditions (K.O.s and officers to defeat yourself), it brings the mythic weapon, the stronger one on Chaos; ten officers can also win a True king horse on Master, against the clock. Conditions and result are shown in the corner of the screen; the page Challenges of the overhaul menu lists all battles, what they take and what is won. The rewards are in the save. | None | launcher, Content > Officers (`[Content] challenges`, live) | off | The author approved the rules for the weapons; tested offline only, never run in the game | re/challenges.md |
| True king horses and mythic weapons | Nine horses with six abilities, above the 500 of the original game: 550 in every stat when won on Master (silver bars), 600 on Chaos (gold bars). The Red Hares run another 10 % faster (Wind Spirit), and the Demonic one has 650 attack and destruction. And a fourth weapon for every officer: attack 120 and seven attributes when won on Master, attack 150 and eight attributes on Chaos. Players win them with the challenges above. For a test, the next won battle brings one: `test_true_horse` = 1-9 (True Red Hare, Hex Mark, Shadow Runner, Ebon, Dapple, Auburn, White, Demonic Red Hare, Matsukaze) or `test_mythic_weapon` = 1 (the weapon of Chaos). They are saved. Without the overhaul they are a normal king horse and a normal weapon. | PC game | `dw6overhaul.ini` only: `[Tests]` | 0 | Seen in game by the author: mythic weapon, Demonic Red Hare | re/king_horses.md, re/mythic_weapons.md |
| Progress from the PS2 | Brings officers (level, skills, weapons), horses, finished battles and stories and the records of a PS2 save into the PC save. Only adds: the higher level counts, nothing gets lost. Reads PCSX2 memory cards and single saves. | A save of Dynasty Warriors 6 (USA) or Shin Sangoku Musou 5 Special (Japan) | launcher, Saves > From the PS2 | n/a | Offline tests; one real American card with little progress. No real Japanese card yet, and not yet loaded in the game | launcher.md, formats/save.md 4 |
| Save editor | The level of every officer, the added ones too, and their ordinary weapons: kind, attack, element, abilities. As good as the game itself gives them, not better. Mythic weapons and king horses cannot be made or changed. All save files are backed up first. | PC game | launcher, Save editor | n/a | Offline tests only, not yet loaded in the game | launcher.md, formats/save.md |
| Ling Tong staff hit test | Three-section staff hit chain. | PS2 ISO | `ps2_content=3` | off | Experimental (never run) | re/weapons_hits_effects.md §9 |
| Zhang He claw hits | Claw hits connect (short claws by design). | PS2 ISO | n/a | n/a | Confirmed (author, 2026-12-22) | re/weapons_hits_effects.md §9 |
| PS2 weapon cards and names | Weapon art, narration art and names for the six. | PS2 ISO | with `ps2_content` | off | Untested | re/weapon_ui.md |
| Officer names | Name rows and `name_e.lzp` for PS2-only officers, including Han Sui's five generals' own names. | PS2 ISO | `ps2_content=3` | off | Confirmed (Han Sui's generals) | re/officer_names.md |
| Character versions of 16 shared stages | PS2 dialogue for the new characters at stages like Xia Pi (Cao Pi). | PS2 ISO | `ps2_content=3` | off | Confirmed for Cao Pi at Xia Pi; others untested | re/scenario_char_variants.md |
| Seven PS2 battles on existing maps | Scenarios 52, 55, 56, 60-63 (Guan Du with Lu Bu and so on). | PS2 ISO | `ps2_content=3` | off | Confirmed: Guan Du with Lu Bu; Xu Chang forces scenario | re/scenario_port.md |
| PS2 voices | 924 PS2 voice clips as ids 4017-4940; the 74 lines and 16 shouts of Ma Chao, Taishi Ci and Yue Ying that were recorded again for the PS2, with their words. | PS2 ISO + ffmpeg | with `ps2_content` | off | Confirmed in part (the narration clips play) | re/voices.md |
| Musou narration voice | The PS2 briefing narration of the six PS2 characters' Musou modes, voiced (PS2 clips LNKV 4529-4600 = PC voice ids 4869-4940, C-NARRVOICE). | PS2 ISO | with `ps2_content` | on with the PS2 content | Confirmed (Zhang He's story, author) | re/voices.md §7 |

### 6c. Maps and scenarios

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Five PS2 maps | Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting, rebuilt from PC assets on the PS2 layout. Includes terrain, objects, cells, minimap, briefing set, victory cameras, water and the six new-map scenarios. | PS2 ISO | `ps2_maps=2` with `ps2_content=3` | off | Confirmed: Jiang Dong plays well; He Bei and Tong Gate play through; Ru Xu Kou playable and completable; Xu Chang works. Jie Ting not specifically confirmed. | re/ps2_maps.md, re/map_extension.md |
| Finer ground of the five PS2 maps | Layers, blend maps, colours and distant ground of Jiang Dong, He Bei, Tong Gate and Ru Xu Kou from Dynasty Warriors 6: Empires, of Jie Ting from Warriors Orochi 3 Ultimate Definitive Edition. Heights, bases, gates and collision stay. Without them: the painting made after the PS2 disc, near and far equally bright since 2026-12-26. | The PS2 content; Empires PS3 disc (BLES-00540); Jie Ting: Warriors Orochi 3 Ultimate Definitive Edition and the PS2 ISO | launcher, Content > Stories and maps (two entries) | on where the game is given | On the author's hand install, approved; the installer makes the same files, an install by the launcher is not yet tried in game | re/sm5mod_ps3maps.md 9-12, installer_pipeline.md 9 |
| Slides and slopes on the maps | Slopes slide as on the PS2. | PS2 ISO | with `ps2_maps` | off | Confirmed on Ru Xu Kou; the other maps not yet checked | re/ps2_maps.md §22 |
| Ru Xu Kou set pieces | Ships and boulders, surprise attack, main force, Gan Ning. | PS2 ISO | with `ps2_maps` | off | Confirmed | re/ps2_maps.md §21 |
| Ru Xu Kou walkways and bridges | Under-bridge road, cliffs and tunnels. | PS2 ISO | with `ps2_maps` | off | Confirmed fine by the author (2026-12-22); round 1 ground with the rails | re/ps2_maps.md §22 |
| Tong Gate floodgate and flood | Floodgate with a health bar, a flood movie, low river, wading rules. | PS2 ISO | with `ps2_maps` | off | Confirmed (floodgate lock, upscaled flood movie plays). Rail pieces still slightly off. | re/tong_gate.md, re/ps2_maps.md §16-17 |
| Gates, boats and camps | Gates take damage; camp boats. | PS2 ISO | with `ps2_maps` | off | Untested | re/ps2_maps.md §14-15 |
| Pause-menu (briefing) maps | Own briefing set and sharp ground picture per map. | PS2 ISO (+ pack for the sharp ESRGAN ground) | with `ps2_maps` | off | Confirmed on all five (author, 2026-12-22) | re/pause_map.md |
| Minimap | Per-map art and base glyphs. | PS2 ISO | with `ps2_maps` | off | Untested | re/ps2_maps.md §19 |
| Banners, battle names | Names and overview cameras for battles 25-29. | PS2 ISO | with `ps2_maps` | off | Confirmed (banners load) | re/battle_ids.md |
| Pots, crates and base-capture items | One crate per map gives a saddle; pots and captured bases give health. | PS2 ISO | with `ps2_maps` | off | Not working yet (author report, work in progress) | TODO §0000 |
| He Bei Yuan Xi arrival | Reinforcement arrives too late (about 4-5 minutes). | PS2 ISO | with `ps2_maps` | off | Known issue | TODO §0000 |

## Component 7: Audio

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Japanese voices | Battle dialogue from the Japanese release: bank `mods\sound\voice_jp\`. Falls back to English if the files are absent. Applies at game start. Without a PS2 disc the bank holds the 4,016 PC lines; with the PS2 voices it also holds the PS2-only lines, in English, or in Japanese with the Japanese PS2 disc (built, not run in game). The Japanese PS2 disc alone is enough: every Japanese clip is then converted from it (22 kHz source; 8 of the 4,016 PC lines stay English, re/voices.md; built, not run in game). | JP PC files or the JP PS2 disc (with both: the PC clips for the PC lines, the disc for the PS2-only ones) | Gameplay > Voice language (`voice_language`: English / Japanese) | English | Confirmed on PC stages (the PS2-disc bank); the bank without a PS2 disc is untested in game | re/voices.md |
| Japanese battle shouts and grunts | The officers' attack shouts and grunts and the soldier voices in Japanese: a second sound-effect bank, `mods\sound\se_jp\`. From the Japanese PS2 disc 680 of the 755 clips are Japanese: all of the 41 officers, part of the generic officers and soldiers (those are 11 kHz recordings and sound duller). The other sound effects are unchanged. Falls back to English if the files are absent. | JP PC files or the JP PS2 disc (with both: the PC clips first) | Gameplay > Voice language (`voice_language`, the same setting) | English | Confirmed by the author with the PS2 clips; the JP PC bank (all 755 clips, 48 kHz) is built and not yet run in game | re/voices.md, "Battle shouts and grunts" |
| Voices of added officers | Own shouts and spoken lines, English and Japanese (`voice.bin`, `voice_jp.bin` next to the officer's other files). Follows the voice language, takes the other language when only that is installed, and is never a condition for an officer. Kits: Orochi, Jiang Wei, Da Qiao. | Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu, Keiji: the Warriors Orochi 2 Xbox 360 disc (English), Warriors Orochi 3 Ultimate Definitive Edition (Japanese; Musou Orochi Z only fills its gaps). Jiang Wei, Da Qiao: Dynasty Warriors 8 (English), its Japanese voice pack | Gameplay > Voice language (the same setting) | with the files | Offline tests only: not listened to, not run in game | re/guest_voices.md |
| PS2 battle themes | Tong Gate, Ru Xu Kou and Jie Ting play their own PS2 tracks (43 streams in `mods\bgm\BGMLink.g1l`). Stand-in tracks return if the pack is removed. | PS2 ISO + ffmpeg | none | on if the pack exists | Menu and stock stages still play and the pack loads (confirmed). Each map's theme untested. | re/stages.md |
| Choose the battle music | On the loading screen before a battle, Tab or the north button of the pad (Y, Triangle) opens a list in the look of the preparation menu: the stage's own music, Random, 22 battle themes, and the three PS2 themes if their pack is installed, with the names of the game's gallery. With the music of Warriors Orochi 3 (next row) each game has a heading, and L1/R1 jump from one to the other. Once the battle is loaded, the marked track plays as a preview. The choice plays in that battle. The themes of Lu Bu, of a rival, of a zone of influence and of a commander still cut in when the battle asks for them. The choice plays again when the battle goes back to its usual music. Every battle begins with the stage's own music again. The first entry changes nothing, and loading takes no longer. | None | launcher, Content > Voices and music (`[Content] music_menu`, on at the next start, off live) | on | The list works in the game; its new look and the themes that cut in are tested offline only | re/music_menu.md |
| Warriors Orochi 3 music | 129 more tracks for the list above, with their titles and a random entry of their own, at the volume of the game's battle themes. Converted from the player's own copy to `mods\bgm\orochi3.g1l` (320 MB). Without it the list has the game's own music and looks as before; a battle that remembers one of these tracks plays the stage's own music until the file is back. | Warriors Orochi 3 Ultimate Definitive Edition (Steam) + ffmpeg | none | on when the game is found | tested offline only | re/music_menu.md 7 |
| PS2 sound set for Tong Gate | `sndstg22.bin`, needed by the flood movie. | PS2 ISO | none | on with maps | Confirmed (flood movie plays) | re/ps2_maps.md |

## Component 8: Movies

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| 360 HD movies | 192 Xbox 360 FMVs (1280x720 at 60 frames a second instead of mostly 1024x576 at 30, 5.1 audio, 4.5 GB; most files are only about 18 % larger) in place of the PC ones. The disc's own WMV files. | 360 ISO | none; delete `mods\movie` to go back | on if copied | Untested | README |
| PS2 movie conversion | The PS2 story movies for rows 18-23 (193-252) and the Tong Gate movies (253-255), converted to WMV2. | PS2 ISO + ffmpeg | none | on if built | Untested for 193-252 (WMV2 through the game's DirectShow path unproven); Tong Gate flood movie 254 confirmed | formats/ps2_movies.md, re/movies.md |
| AI-upscaled PS2 movies | Real-ESRGAN x4plus to 1080p WMV2. Only 254 is done. The other 62 are not planned: the author found AI upscaling takes out too much detail (2026-12-23). | PS2 ISO + GPU run (or pack) | none | n/a | 254 confirmed; the rest not run | TODO §0a |
| Movie upscaling (FSR 1) | Scales cutscenes to your resolution with AMD FSR 1 plus sharpening, instead of a bilinear stretch. | Nothing | Graphics > Movie upscaling (`movie_filter`), Graphics > Movie sharpness (`movie_sharpness`) | FSR 1, 0.60 | Untested | re/movies.md |
| MP4 movies | `mods\movie\movieNNN.mp4` plays in place of the WMV: H.264, or HEVC where Windows has the extension, up to 4K, SDR. A file that cannot be played falls back to the WMV. | Nothing (Windows' own decoders) | none; delete the .mp4 to go back | on if a file is there | Untested in the game; tested with `movie_player_test` | re/movies.md §6 |

## Component 9: Hi-res textures

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| HD textures | Real-ESRGAN upscales of the PC textures (3,466 of 3,592; the rest gains nothing), of the PS2 content and of what was added: stages, officers, weapons, UI and effects. | The page HD pack (`mgr_hd.py`, the player's graphics card) or the pack | `texture_replace` (page HD pack) | on | The pack is installed on the author's machine; the page is tested with a stand-in for the graphics card | re/texture_upscale.md |
| Hi-res PS2 art | Upscaled select ring, banners, weapon cards, narration art and the five briefing grounds. | GPU run or pack (else CPU builds) | with component 6 | n/a | Briefing grounds redone from corrected pictures; sharpness not yet reported for the other four maps | re/texture_upscale.md, re/ps2_maps.md §10.6 |
| Enhanced Renbu aura texture | `mods\renbu_aura`. | GPU run or pack | `renbu_aura=2` | Off | Untested | re/texture_upscale.md §9 |

## External inputs

| Input | Used for | Known good | Why it is pinned |
|---|---|---|---|
| `DW6_WIN.exe` (the English PC release, uses `LINKDATA_UK.IDX/.BIN`) | Everything | PE timestamp `0x48B40000` (`kPeTimestamp` in `src/game/game.h`). An unknown build only gets generic features (D3D9, DirectInput, no patches). | The DLL patches fixed addresses (VA `0x4xxxxx` sites). |
| PS2 ISO (or the disc's files in a folder) | Component 6, PS2 voices and BGM, PS2 movies | US release, SLUS-21774 (`SLUS_217.74` ELF, dual layer; a folder needs `LINKMOV1.BIN` from layer 1 for the movies) | See below. |
| Xbox 360 ISO (or the extracted disc folder) | 360 movies | Any build that matches the 192 sizes (`tools/x360/extract_movies.py`) | Entry sizes are checked ("size must match"). The region is not documented. |
| Japanese PC release | Japanese voices | The installed game folder: LINKDATA (1,571 entries), entry 1570 (bank) and entry 3 (index); the sound-effect bank is found by its content | `tools/audio/jp_extract.py` takes them out of the player's own copy (installer_pipeline.md §5.1); checked on a synthetic LINKDATA only. The voices are not redistributed. |
| Japanese PS2 disc (or a folder with its `LINKVOI.IDX/.BIN`) | The Japanese voices: all of them without the Japanese PC release, else the PS2-only lines (optional) | Shin Sangoku Musou 5 Special, either disc (SLPM-55082/55083, BOOT2 `SLPM_550.82`; both carry the same `LINKVOI`, index sha256 `f0301cd9…`) | Only the voice archive is read (`tools/audio/jp_extract.py ps2extract`), and `LINKSE.IDX/.BIN` for the battle shouts (`ps2seextract`; optional in a folder); `voice_port.py jpbank --jp-ps2` checks its layout against the Japanese PC bank before using it (re/voices.md, "Japanese PS2 voices"); without the PC release (`--jp-ps2-only`) against the index hash and the English bank ("Japanese voices from the PS2 disc alone"). Never accepted as the main PS2 disc. |
| ReShade with full add-on support | HDR | Direct3D 9 build | Installed as `d3d9.dll`. |
| ffmpeg, Python | Voices, BGM, movies; the converters | Pin one build each: the release bundles both (ffmpeg n9.1 static LGPL from BtbN, CPython 3.12.10) | Outputs are byte-stable only on the same build. The manifest's `encoder` sizes come from an msys2 ffmpeg 9.0.2: with the bundled build the Vorbis voice and music sizes matched on the clips compared, a PS2 movie differed by about 0.01% (a note in verify, not a failure). |
| Real-ESRGAN, GPU | Hi-res textures | `realesrgan-ncnn-vulkan` | Output is not reproducible across GPUs. |

**Why only the US PS2 release is known to work.** The tools read the PS2 disc through hard-coded offsets into the `SLUS_217.74` ELF and numbered LINKDATA entries. Another region's ELF would have different offsets and possibly different entry numbers. No document records a test of another region, so none is known to work. Examples:
- `tools/text/build_story_text.py`, `tools/scenario/extract_text.py` and `tools/scenario/merge_char_events.py`: `PS2_MUSOU = 0x2AFD10`, the file offset of the u8[23][6] table mapping each Musou row to its six scenarios.
- `tools/scenario/ps2_to_pc.py` and `docs/formats/ps2_census.md`: the u8[63] table mapping scenario to stage at file offset `0x2AFAD0` (VA `0x3AF2D0`).
- Other fixed ELF offsets: character names `0x2B0528` (pointer table `0x278F70`), stage titles `0x2B19F0` (pointer table `0x2795F0`), the weapon-name pointer table `0x27A220` (file = VA - `0xFF800`), BGM gallery names `0x378E70`, the Act layout code `0x187010`, the animation decoder `0x153750`, the skeleton loader `0x1606F0`, and the movie player call site `0x17D16C` (`tools/ps2/movie_ids.py`).
- LINKDATA entries on the PS2 disc: stage geometry `1032+k`, ground slop `1116+k`, minimap art `1445`, baked ground `976+k`, narration and select-ring art `1437`-`1439`, place names `1438`, free mode names `1442`, encyclopedia `1450`, story text `1459`-`1461`, KSEF effect pool `1175`, effect table `1350`, victory cameras `1353+41*mode+char`, animations `157+set` and `222+set` (157-353).
- Separate disc files: `LINKVOI.IDX/BIN` (voices), `LINKBGM.IDX/BIN` (music), `LINKMOV0/1` (movies). `tools/ps2/disc_extract.py` copies the root files. The movie id table is read from the ELF.
- The PC side reads `LINKDATA_UK` entry numbers from `DW6_WIN.exe` (1,572 records, voice bank entry 1571).

## Items that fit no component

- Large Address Aware patch of the exe (backup `DW6_WIN.exe.pre-laa.bak`): needed by components 6 and 9, but a Core installer step. Not yet in `install.ps1`.
- `tools/` (Python converters) and the manifest `tools/manifest.tsv` (4,092 expected files): installer plumbing, not features.
- Experimental frame decoupling and interpolation (component 2).

## Release questions (status 2026-12-21)

Decided:
1. **Defaults.** A fresh install uses the author's settings (Known behaviour, below). The manager writes `ps2_content=3`, `ps2_maps=2` and `texture_replace=1` only when it installs the matching component, and restores them on uninstall.
2. **PS2 roster without a PS2 ISO.** Tied to the PS2 content: without it the six keep their PC unlock conditions; flags only go from 0 to 1, so nothing a save has unlocked is locked again (`roster.cpp`, re/unlocks.md §2).
3. **Component 6** installs as one block (the kit tables, the Ru Xu Kou files and the maps index each other).
4. **PS2 region.** North American SLUS-21774 only for the first release; other regions are refused with their serial.
5. **Xbox 360 ISO.** Optional; only the tested disc is known to work (sizes are compared).
6. **Japanese voices.** Built from the player's own Japanese PC release or Japanese PS2 disc, never redistributed; no North American PS2 disc needed (re/voices.md).
7. **ReShade.** Not bundled; the manager and README point to reshade.me (add-on support build).
8. **Hosting.** GitHub repository and Releases for the code and the manager; a Nexus Mods page for the texture pack in parts under 2 GB (distribution.md §6.4). MIT licence, fresh public history, credit "DW6 Overhaul".
9. **Large Address Aware.** The manager's `laa` component patches `DW6_WIN.exe` with a backup and clears the flag on uninstall.
10. **Experimental keys.** `frame_decouple` / `frame_interp` are replaced by `high_refresh` (on by default, "Match the display"); `hfr_*`, `msaa`, `render_scale` and every `[Debug]` switch stay ini-only.
11. **Unconfirmed items.** SMAA and the shadows were looked at and looked fine to the author; FSR on the movies is no better than bilinear on the PS2 sources. The Switch icons have no in-game result.
13. **Earning the six characters.** PS2-faithful: open from the start with the PS2 content.

Open:
12. **Beta label.** Answered: the release is 1.0 (author, 2026-12-22). The Ru Xu Kou ground and Zhang He's claws are confirmed fine; the Jiang Dong boats are not checked yet.
14. **Presets.** A "recommended" preset in the manager (confirmed items only) is not built; the shipped defaults already are the author's.

The manager's components (installer_pipeline.md §8.2) map onto this catalogue: `core` = components 1-5 (all runtime features), `hdr` = component 3's add-on, `ps2_content` = 6a-6c, `ps2_voices` / `ps2_music` / `wo3u_music` / `voice_jp` = component 7 (the Tong Gate sound set comes with the maps), `movies_x360` / `movies_ps2` = component 8, `textures_pack` / `textures_gpu` = component 9.

## Known behaviour (faithful to the PS2, not bugs)

- **PS2 stages use timers to trigger some story events.** Several PS2 scenarios bring in reinforcements or the next phase only after a timer runs out, when the faster trigger (an officer meeting, a base, a defeat) can no longer happen. Example: in the Battle of He Bei, if both of Yuan Shao's sons are defeated before "Yuan Xi sighted", Yuan Xi arrives when a 5:00 timer runs out (docs/re/scenario_port.md §9.6). The PS2 version waits the same way; we keep it. (A non-PS2 option exists in the converter, `ps2_to_pc.py 52 --hebei-early-yuan-xi`, but it is not used.)
- **Defaults.** A fresh install uses the author's own settings (decided 2026-12-21), except HDR and its brightness values, resolution and window mode, which each player sets. The ini written by the game holds the player's choices afterwards.

