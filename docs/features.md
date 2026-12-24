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
- A menu page plus the ini key, for example "Image Quality > Anti-aliasing (`post_aa`)". The overhaul menu opens with L3+R3 or F10. With the HDR add-on installed, the same settings also sit on the DW6 Overhaul tab of ReShade's overlay (Home key).
- "ini only": a key in `dw6overhaul.ini` with no menu entry.
- "always on": no switch.

**Default** is the value in `src/core/config.cpp` (what a fresh ini gets). The author's own ini differs for some keys (see open question 1).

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
| Hi-res textures | `mods\textures` (9.3 GB, 3,620 DDS + `aliases.txt`), `mods\renbu_aura` | At device creation | GPU run or pack | `texture_replace=1`, `renbu_aura=2` |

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
| DW6 Overhaul menu | Own in-game menu, with or without ReShade. Pages: Display, Image Quality, HDR, Controls, Gameplay, Audio. LB/RB changes page, left/right changes a value, A selects, B/Start closes. A help line and the footer show the controller's buttons. | Nothing | L3+R3 or F10 | on | Confirmed | `src/gfx/overlay.cpp`, re/ui.md |
| Pause the battle while the menu is open | Freezes the battle while the menu shows. | Nothing | Controls > Pause the battle while this menu is open (`menu_pause`) | off | Untested (menu confirmed; the option itself not reported) | TODO §2 |
| ReShade overlay tab | The same settings on the "DW6 Overhaul" tab of ReShade's overlay. | ReShade | ReShade's Home key | on when ReShade is present | Untested (the author tested the own menu with ReShade) | `src/hdr/addon.cpp` |
| Graphics auto-detect fix | KOEI's GPU check only knew 2008 cards, so a modern GPU got MEDIUM and "HIGH" turned things down. Modern GPUs now count as high-end. A first run and the DEFAULT buttons choose every graphics option at maximum plus Native resolution. Existing saves are untouched. | PC game | always on | on | Confirmed (verified with `save.dat` set aside) | TODO §3 |
| Anisotropic filtering 16x | Forces 16x on every sampler. | Nothing | Image Quality > Anisotropic filtering (`anisotropy`: Game default / 2x / 4x / 8x / 16x) | 16x | Confirmed | TODO §3 |
| Loose-file loader | Files in `mods\` replace archive files by path. Served from the file pointer, so any size fits (growth capped at about 400 MB), and `voice.bin` grows in place past the archive end. | PC game | always on | on | Confirmed (the PS2 content relies on it) | README, re/map_extension.md |
| Address-space guard | Logs "no address space left" instead of crashing when mods exceed the archive window: 4 GB, of which the game's own archive takes 1.6 GB. | PC game | always on | on | Confirmed (the author: menu, a stock and a PS2 stage with every appended file above 2 GB) | TODO §0 |
| Fast loading | The archive loader's pause after each 1 MB chunk (50 ms outside battle setup) becomes Sleep(0); load waits of 0.25 s or more are logged. | PC game | Display > Fast loading (`[Loading] fast_loading`) | on | Confirmed (the author: loads are near-instant) | `src/game/loading.cpp`, re/sm5mod_review.md |
| Fast buffer uploads | The game's batch sprite and effect vertex buffers are locked with NOOVERWRITE / DISCARD instead of waiting for the GPU (three exe call sites, DYNAMIC buffers only). | PC game | Display > Fast buffer uploads (`[Display] fast_buffer_locks`) | on | Confirmed (battle A/B: lock wait 2.5-2.9 -> 0.04 ms per frame, busy time about 3 ms lower, no artefacts) | `src/gfx/d3d9_hooks.cpp`, re/sm5mod_review.md |
| Free main thread | The frame limiter's per-frame `SetThreadAffinityMask(main thread, 1)` is skipped, so Windows may run the game's main thread on any core instead of only CPU 0. | PC game | Display > Free main thread (`[Display] unpin_main_thread`) | on | Likely (battle A/B with a busy GPU: on CPU 0 100% -> 8%, p99 13.5-18.8 -> 10.7-14.6 ms, worst frame 16-95 -> 11-17 ms) | `src/game/framerate.cpp` |
| Engine fixes (from SM5MOD) | All 24 area entries of a stage are read (stock 20), a shadow caster without a model no longer ends the shadow pass, the per-viewport stage byte, a guard for undefined camps, six world-to-grid clamps (out-of-range ones logged), an empty base spawn row no longer reads before its cell list, and the battle effect pool is 24 MB (stock 12 MB; the game arena has about 130 MB spare in battle). | PC game | always on | on | Confirmed (Jie Ting shadows) | `src/game/engine_fixes.cpp`, re/sm5mod_review.md |
| Frame-time diagnostic | Writes frame-time percentiles and a limiter warning to `dw6overhaul.log`. | Nothing | ini only: `[Debug] frame_stats` | 1 (0 off, 2 also a line per hitch) | Confirmed (pacing p99 18.6 ms, max 19 ms in the 2026-12-21 log) | re/framerate.md §8 |
| Debug switches | `watch_unit_list` (hardware write watch), `freemode_all_ps2` (lists every PS2 scenario), `ps2_select_all`, `texture_replace_log`, `append_start_mb` (where mod files past the archive end start, in MB; 0 = right after it). For testing only. | PC game | ini only | off | Experimental | TODO |

## Component 2: Display and graphics

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Resolution list up to 5K | The game's own Options > Display list holds Native (any shape), 1280x800 (Steam Deck), 1080p, 1920x1200, 2560x1080, 1440p, 3440x1440, 3840x1080, 4K, 5120x1440 and 5K. Older saved choices carry over. Modes above the monitor are downsampled. | PC game | game's Options > Display | Native | Confirmed (ultrawide tested) | README, `src/game/resolution.cpp` |
| Ultrawide, super-ultrawide, 16:10 and Steam Deck view | Shows more of the battlefield instead of black bars. HUD, menus and movies stay in a centred 16:9 frame. Based on TLin-Y's DW6_ARFix (MIT). | PC game | always on at those aspect ratios | on | Confirmed (ultrawide; 16:10 / 1280x800 not reported) | re/aspect_ratio.md |
| Field of view | Multiplier on the horizontal view (0.75 to 1.5). | PC game | Display > Field of view (`fov_scale`) | x1.00 | Confirmed | re/aspect_ratio.md |
| HUD on wide / tall screens | Keep the HUD 16:9 and centred, or stretch it. | PC game | Display > HUD on wide / tall screens (`hud_mode`) | 16:9, centred | Confirmed (ultrawide; stretch mode not reported separately) | re/aspect_ratio.md |
| Window mode | Exclusive fullscreen, borderless or windowed. With the HDR add-on the game always runs borderless. | Nothing | Display > Window mode (`window_mode`) | Borderless | Confirmed | README |
| V-Sync | | Nothing | Display > V-Sync (`vsync`) | off | Untested | |
| Frame rate limit | Precise extra limiter. Leave at 0 (unlimited): DW6 runs one simulation step per frame, so a cap below 60 slows the game; above 60 it changes nothing (use High frame rate in battle). | Nothing | Display > Frame rate limit (`fps_limit`, 0 = unlimited) | 0 | Confirmed (60) | re/framerate.md |
| High frame rate in battle | Live battle at the display's rate (or 90-240 fps): the simulation stays at 60 ticks/s and the camera, officers, horses and soldiers are blended between ticks. Menus, preparation, pause and movies stay at 60. About 17 ms more input delay; effects, cloth and HUD animate at 60. Switching on needs a restart. Replaces the old `frame_decouple` / `frame_interp` keys. | PC game | Display > High frame rate in battle (`high_refresh`: 0 off, 1 match the display, 61+ = fps); ini only: `hfr_interp`, `hfr_effect_camera`, `hfr_hud_markers` | match the display (stays 60 on a 60 Hz screen) | Confirmed in game 2026-12-21 (speed, Musou, cutscenes) | re/framerate.md §11 |
| Anti-aliasing | Post-process AA on the 3D scene before the HUD, so text stays sharp. Works with HDR. | Nothing | Image Quality > Anti-aliasing (`post_aa`: Off / FXAA / SMAA) | FXAA | FXAA confirmed; SMAA untested | re/antialiasing.md |
| MSAA of the battle view | True multisampling of the 3D battle scene (characters, weapons, buildings), resolved before the post effects and the HUD; combine with SMAA. Not for foliage and hair cut-outs. At 4K with HDR about 0.2 / 0.4 / 0.8 GB of video memory for 2x / 4x / 8x. Applies at once. | Nothing | Image Quality > MSAA (battle view) (`scene_msaa`: 0, 2, 4, 8) | off | Confirmed by the author at 4x and 8x (4K HDR) | re/antialiasing.md §7 |
| Off-screen composite fix | AA no longer filters off-screen composites (a 4K thrash that hitched). | Nothing | always on | on | Confirmed (pacing log) | re/framerate.md §8 |
| Supersampling | A resolution above the monitor's is downsampled automatically. `render_scale` and `msaa` keys exist but do nothing (the game asks for 0 samples); real MSAA is `scene_msaa`. | PC game | pick a larger resolution | n/a | Confirmed (downsampled modes); the keys are experimental | re/antialiasing.md |
| Shadow resolution | Battle shadow map 1024 (stock), 2048, 4096 or 8192. | Nothing | Image Quality > Shadow resolution (`shadow_scale`) | 4096 | Untested | re/antialiasing.md |
| Stable shadows | Fixed, texel-snapped shadow projection so shadows stop shimmering. | Nothing | Image Quality > Stable shadows (`shadow_stable`) | off | Untested | re/antialiasing.md §4 |
| Draw distance | Stage objects draw and switch to low detail farther away (Stock / High / Ultra). Applies from the next battle. | PC game | Image Quality > Draw distance (`draw_distance`) | High | Partly confirmed ("Ultra looks better", trees much better). Pop-in and LOD still judged poor. | re/draw_distance.md |
| Character detail distance | Soldiers keep full models and the character cull distance is raised (Stock / High / Ultra). Includes the officer pool policy: on High/Ultra in single player, spare pool ids are reserved for squad leaders so officers pop in less. | PC game | Image Quality > Character detail distance (`crowd_detail`) | High | Untested (pool policy watched in the log; author sees officers pop in mostly at 8-10k) | re/draw_distance.md §2.7 |
| Fog distance | Pushes the distance haze back (x1.00 to x3.00). Applies from the next battle. | PC game | Image Quality > Fog distance (`fog_scale`) | x1.00 | Confirmed (author: x2-3 "looks a lot better") | re/draw_distance.md |
| Palette-arena fix for trees | Larger arenas on High/Ultra stop a Xia Pi crash. | PC game | always on with High/Ultra | on | Untested | TODO |
| Bloom strength / threshold | Scales the glow around bright areas and sets how bright a pixel must be to glow. Needs the HDR add-on and LIGHTING on in Options. Fixes the bloom running too hot after the FP16 upgrade. | HDR add-on | Image Quality > Bloom strength (`bloom_strength`), Bloom threshold (`bloom_threshold`) | 1.00 / +0.00 | Untested (tuning still open) | re/lighting.md §7 |
| Texture replacement hook | Binds `mods\textures\<crc>_<fmt>_<w>x<h>.dds` in place of game textures (read on a background thread). Only does something when the hi-res pack exists (component 9). | Hi-res textures | ini only: `texture_replace` | off in code | Untested (author runs it on) | re/texture_upscale.md §3 |
| 4K UI textures | Upscaled menu and HUD textures through the override. | Hi-res textures | with component 9 | n/a | Untested | TODO §3 |

## Component 3: HDR

Needs ReShade with add-on support (Direct3D 9, installed as `d3d9.dll`) and Windows HDR on. ReShade is not bundled.

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| HDR output | RenoDX add-on replaces 8 post-process shaders, upgrades render targets to FP16, and presents scRGB through a D3D11 swap chain. With HDR off the game runs its stock shaders. | ReShade + add-on | HDR > HDR (`hdr_enabled`) | off | Confirmed (toggle works in the menu) | README, `src/hdr` |
| HDR frame handoff sync | The HDR add-on's copy of each frame waits until the graphics card has finished it, so no frame is shown twice in place of the next (was "120 fps that feels like 60"). About 0.5-2 ms per frame. | ReShade + HDR add-on | `[Display] hdr_sync_handoff` (ini only; 0 off, 1 wait, 2 also flush early) | 1 | Confirmed (2026-12-23: 0 unfinished frames, the author: "looks good") | `src/gfx/d3d9_hooks.cpp`, re/framerate.md §10 |
| Peak brightness | Display peak in nits. | HDR | HDR > Peak brightness (`hdr_peak_nits`) | 1000 | Confirmed | README |
| Paper white | Scene and HUD brightness (203 nits reference). The menu itself is drawn at paper white. | HDR | HDR > Paper white (`hdr_paper_white_nits`) | 203 | Confirmed | README |
| Highlights | How far sunlit surfaces vanilla clipped may rise above paper white. | HDR | HDR > Highlights (`hdr_highlight_strength`) | 1.00 | Untested | re/lighting.md |
| HDR warnings | The HDR page says when the add-on is not loaded or Windows HDR is off. | HDR | always on | on | Confirmed (page shown) | `src/gfx/overlay.cpp` |
| ReShade controller navigation | `install.ps1` sets `GamepadNavigation=1`, resets a stale ReShade layout and raises the font on 4K screens. | ReShade | installer | on | Confirmed | TODO §2 |
| RTSS frame-cap warning | With HDR every frame presents twice, so a global RivaTuner limit halves the frame rate. The log warns. The user fix is an RTSS profile for `DW6_WIN.exe` with limit 0. | HDR | always on (log) | on | Confirmed (cause known; the warning stands on the author's PC) | README |

## Component 4: Controls and UI

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Controller support (SDL3) | Xbox 360/One/Series, DualShock 4, DualSense, Switch Pro and most others, up to 4 pads, hot-plug, rumble. The game sees them as its own Xbox 360 pad, so no rebinding. | Nothing | always on | on | Confirmed | README, `src/input` |
| Console battle buttons | Square/X attack, Triangle/Y charge, Cross/A jump, Circle/B Musou, with A/Cross still confirming in menus. | PC game | Controls > Battle buttons (`console_layout`: PC original / Console) | Console | Confirmed | TODO §1 |
| Button prompt icons | Menu prompt bars show PlayStation, Xbox, Nintendo Switch or keyboard icons, following the last device used. Not covered: battle tutorials. | PC game | Controls > Button prompts (`prompt_style`: Automatic / Xbox / PlayStation / Nintendo Switch / Keyboard) | Automatic | PlayStation confirmed (prompts on show-model, outfits, weapons screens). Switch icons untested. | re/ui.md |
| D-pad menus | D-pad navigates menus. In live battle it does nothing (Down is the horse call). | PC game | always on | on | Untested (in-battle rule) | TODO §1 |
| Pause-map rotate on the right stick | The pause map rotates and tilts with the right stick; the key caps are repainted as stick arrows. | PC game | always on | on | Confirmed | TODO §1 |
| Stick deadzone | Ignores small stick movement. | Nothing | Controls > Stick deadzone (`stick_deadzone`) | 0.15 | Untested | |
| Connected controllers list | Shows each connected pad. | Nothing | Controls page | on | Untested | |
| Keyboard and mouse | Mouse-look and default binds. | n/a | not built | n/a | Not built | README Roadmap |
| Movie upscaling filter | See component 8. | | | | | |

## Component 5: Gameplay tweaks

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Renbu overhaul (toggle) | Your Renbu rank stays at the highest rank your officer has unlocked. No build-up, no decay, no loss on hits. AI officers unchanged. | PC game | Gameplay > Renbu overhaul (`renbu_mode`: 0 Off / 1 On) | On | Confirmed (on PC and, since the fix, PS2 maps; held at max on map 27) | re/renbu_musou.md |
| Renbu aura | The glow around your officer at Renbu rank 1-3: Off, Stock, or Enhanced (smoke texture rebuilt at 4x). | Hi-res textures for Enhanced | Image Quality > Renbu aura (`renbu_aura`) | Enhanced | Untested | re/texture_upscale.md §9 |
| Musou-full glow | The blue glow while the Musou gauge is full. Off keeps the gauge and its sound. | PC game | Image Quality > Musou-full glow (`musou_glow`: Off / Stock) | Off | Confirmed | re/renbu_musou.md |
| Enraged aura (Tome attacks) | Plays the enraged aura that officers like Lu Bu (Hu Lao Gate) and Xiahou Yuan (Tong Gate) show, around the player during a Tome special attack. Choices: Off, Level 3, Level 2, Level 3 always on, Level 2 always on. | PC game | Image Quality > Enraged aura (`tome_aura`) | Off | Confirmed (aura works; the "always on" choices were added after that test and are untested) | re/renbu_musou.md §3 |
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
| Six PS2 movesets | PS2 attacks, animations, hit boxes, weapons and effects for Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying. One kit; remove or install it whole. | PS2 ISO | `ps2_content=3` | off | Partly confirmed: Ma Chao's moveset loads and attacks hit (2026-12-12), Zhang He's weapon shows. The other four untested. | re/movesets.md, re/moveset_tables.md |
| Empires effects | The six PS2 characters' real attack effects from Dynasty Warriors 6: Empires instead of the closest PC ones. | Empires PS3 disc (BLES-00540), the PS2 content | installer, Mods tab | off | Works on the author's install; built by the Mods tab: not yet tried in game | re/character_import.md 10, installer_pipeline.md 9 |
| Meng Huo | A 42nd playable officer from Empires with his own model, moveset, pictures, skill tree and voice. Progress in `save_guests.dat`, next to `save.dat`. Options: start at level 50, unlock him in battle. | Empires PS3 disc (BLES-00540), the PS2 content | installer, Mods tab; Gameplay > Meng Huo (after a restart) | off | He is confirmed in game; the options and the Mods tab are not yet tried in game | re/character_import.md 11, installer_pipeline.md 9 |
| Ling Tong staff hit test | Three-section staff hit chain. | PS2 ISO | `ps2_content=3` | off | Experimental (never run) | re/weapons_hits_effects.md §9 |
| Zhang He claw hits | Claw hits connect (short claws by design). | PS2 ISO | n/a | n/a | Confirmed (author, 2026-12-22) | re/weapons_hits_effects.md §9 |
| PS2 weapon cards and names | Weapon art, narration art and names for the six. | PS2 ISO | with `ps2_content` | off | Untested | re/weapon_ui.md |
| Officer names | Name rows and `name_e.lzp` for PS2-only officers, including Han Sui's five generals' own names. | PS2 ISO | `ps2_content=3` | off | Confirmed (Han Sui's generals) | re/officer_names.md |
| Character versions of 16 shared stages | PS2 dialogue for the new characters at stages like Xia Pi (Cao Pi). | PS2 ISO | `ps2_content=3` | off | Confirmed for Cao Pi at Xia Pi; others untested | re/scenario_char_variants.md |
| Seven PS2 battles on existing maps | Scenarios 52, 55, 56, 60-63 (Guan Du with Lu Bu and so on). | PS2 ISO | `ps2_content=3` | off | Confirmed: Guan Du with Lu Bu; Xu Chang forces scenario | re/scenario_port.md |
| PS2 voices | 924 PS2 voice clips as ids 4017-4940. | PS2 ISO + ffmpeg | with `ps2_content` | off | Confirmed in part (the narration clips play) | re/voices.md |
| Musou narration voice | The PS2 briefing narration of the six PS2 characters' Musou modes, voiced (PS2 clips LNKV 4529-4600 = PC voice ids 4869-4940, C-NARRVOICE). | PS2 ISO | with `ps2_content` | on with the PS2 content | Confirmed (Zhang He's story, author) | re/voices.md §7 |

### 6c. Maps and scenarios

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Five PS2 maps | Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting, rebuilt from PC assets on the PS2 layout. Includes terrain, objects, cells, minimap, briefing set, victory cameras, water and the six new-map scenarios. | PS2 ISO | `ps2_maps=2` with `ps2_content=3` | off | Confirmed: Jiang Dong plays well; He Bei and Tong Gate play through; Ru Xu Kou playable and completable; Xu Chang works. Jie Ting not specifically confirmed. | re/ps2_maps.md, re/map_extension.md |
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
| Japanese voices | Battle dialogue from the Japanese release: bank `mods\sound\voice_jp\`. Falls back to English if the files are absent. Applies at game start. Without a PS2 disc the bank holds the 4,016 PC lines; with the PS2 voices it also holds the PS2-only lines, in English, or in Japanese with the Japanese PS2 disc (built, not run in game). The Japanese PS2 disc alone is enough: every Japanese clip is then converted from it (22 kHz source; 8 of the 4,016 PC lines stay English, re/voices.md; built, not run in game). | JP PC files or the JP PS2 disc (with both: the PC clips for the PC lines, the disc for the PS2-only ones) | Audio > Voices (`voice_language`: English / Japanese) | English | Confirmed on PC stages (the PS2-disc bank); the bank without a PS2 disc is untested in game | re/voices.md |
| Japanese battle shouts and grunts | The officers' attack shouts and grunts and the soldier voices in Japanese: a second sound-effect bank, `mods\sound\se_jp\`. From the Japanese PS2 disc 680 of the 755 clips are Japanese: all of the 41 officers, part of the generic officers and soldiers (those are 11 kHz recordings and sound duller). The other sound effects are unchanged. Falls back to English if the files are absent. | JP PC files or the JP PS2 disc (with both: the PC clips first) | Audio > Voices (the same setting) | English | Confirmed by the author with the PS2 clips; the JP PC bank (all 755 clips, 48 kHz) is built and not yet run in game | re/voices.md, "Battle shouts and grunts" |
| PS2 battle themes | Tong Gate, Ru Xu Kou and Jie Ting play their own PS2 tracks (43 streams in `mods\bgm\BGMLink.g1l`). Stand-in tracks return if the pack is removed. | PS2 ISO + ffmpeg | none | on if the pack exists | Menu and stock stages still play and the pack loads (confirmed). Each map's theme untested. | re/stages.md |
| PS2 sound set for Tong Gate | `sndstg22.bin`, needed by the flood movie. | PS2 ISO | none | on with maps | Confirmed (flood movie plays) | re/ps2_maps.md |

## Component 8: Movies

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| 360 HD movies | 192 Xbox 360 FMVs (1280x720, 2-5x the bitrate, 5.1 audio, 4.5 GB) in place of the PC ones. The disc's own WMV files. | 360 ISO | none; delete `mods\movie` to go back | on if copied | Untested | README |
| PS2 movie conversion | The PS2 story movies for rows 18-23 (193-252) and the Tong Gate movies (253-255), converted to WMV2. | PS2 ISO + ffmpeg | none | on if built | Untested for 193-252 (WMV2 through the game's DirectShow path unproven); Tong Gate flood movie 254 confirmed | formats/ps2_movies.md, re/movies.md |
| AI-upscaled PS2 movies | Real-ESRGAN x4plus to 1080p WMV2. Only 254 is done. The other 62 are not planned: the author found AI upscaling takes out too much detail (2026-12-23). | PS2 ISO + GPU run (or pack) | none | n/a | 254 confirmed; the rest not run | TODO §0a |
| Movie upscaling (FSR 1) | Scales cutscenes to your resolution with AMD FSR 1 plus sharpening, instead of a bilinear stretch. | Nothing | Image Quality > Movie upscaling (`movie_filter`), Movie sharpness (`movie_sharpness`) | FSR 1, 0.25 | Untested | re/movies.md |
| MP4 movies | `mods\movie\movieNNN.mp4` plays in place of the WMV: H.264, or HEVC where Windows has the extension, up to 4K, SDR. A file that cannot be played falls back to the WMV. | Nothing (Windows' own decoders) | none; delete the .mp4 to go back | on if a file is there | Untested in the game; tested with `movie_player_test` | re/movies.md §6 |

## Component 9: Hi-res textures

| Feature | What it does | Needs | Switch | Default | Status | Docs |
|---|---|---|---|---|---|---|
| Hi-res texture pack | Real-ESRGAN upscales of the PC textures (3,620 DDS, 9.3 GB), including stages, officers, weapons, UI and effects. | GPU run (a few hours) or the pack | `texture_replace` (ini only) | off in code | Installed on the author's machine; no confirmation recorded | re/texture_upscale.md |
| Hi-res PS2 art | Upscaled select ring, banners, weapon cards, narration art and the five briefing grounds. | GPU run or pack (else CPU builds) | with component 6 | n/a | Briefing grounds redone from corrected pictures; sharpness not yet reported for the other four maps | re/texture_upscale.md, re/ps2_maps.md §10.6 |
| Enhanced Renbu aura texture | `mods\renbu_aura`. | GPU run or pack | `renbu_aura=2` | Enhanced | Untested | re/texture_upscale.md §9 |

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

The manager's components (installer_pipeline.md §8.2) map onto this catalogue: `core` = components 1-5 (all runtime features), `hdr` = component 3's add-on, `ps2_content` = 6a-6c, `ps2_voices` / `ps2_music` / `voice_jp` = component 7 (the Tong Gate sound set comes with the maps), `movies_x360` / `movies_ps2` = component 8, `textures_pack` / `textures_gpu` = component 9.

## Known behaviour (faithful to the PS2, not bugs)

- **PS2 stages use timers to trigger some story events.** Several PS2 scenarios bring in reinforcements or the next phase only after a timer runs out, when the faster trigger (an officer meeting, a base, a defeat) can no longer happen. Example: in the Battle of He Bei, if both of Yuan Shao's sons are defeated before "Yuan Xi sighted", Yuan Xi arrives when a 5:00 timer runs out (docs/re/scenario_port.md §9.6). The PS2 version waits the same way; we keep it. (A non-PS2 option exists in the converter, `ps2_to_pc.py 52 --hebei-early-yuan-xi`, but it is not used.)
- **Defaults.** A fresh install uses the author's own settings (decided 2026-12-21), except HDR and its brightness values, resolution and window mode, which each player sets. The ini written by the game holds the player's choices afterwards.

