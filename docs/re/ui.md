# UI textures (PC)

## Containers

The menus and the HUD live in `ui/*.lzp` (archive entries 5-46 and 90-113). Each file is an LZP2-compressed G1T texture bank. [tools/g1t/g1t_dump.py](../../tools/g1t/g1t_dump.py) converts any bank to PNG; add `--preview` for white-on-alpha atlases.

G1T v0500 layout, as DW6 PC uses it:

```
0x00 "GT1G0500"  u32 file_size  u32 table_offset  u32 count  u32 platform  u32 0  u32 flags[count]
table_offset: u32 offsets[count]           // relative to table_offset
texture: u8 mips<<4, u8 format, u8 log2(h)<<4 | log2(w), u8 0, u32 0x00011000, then pixel data
format: 0x01 RGBA8 (byte order R,G,B,A), 0x06 DXT1, 0x08 DXT5
```

Every texture size is a power of two, up to 2048x2048. These were authored for 720p. A 4K UI pass means replacing textures with versions at 2-4x the size. That works through the `mods\` loose-file override only if the engine samples by UV rather than by texel. This is unverified; test with one bank first.

## Notable atlases

| Bank[index] | Contents |
|---|---|
| `option_e[4]` RGBA8 1024x2048 | Every label in the native Options menu, in normal and highlighted pairs: DISPLAY SETTINGS, RESOLUTION, FULL-SCREEN, ANTI-ALIASING, TEXTURE FILTER, FOG DISTANCE, **FRAME SKIP** and the rest, plus the value words ON/OFF/HIGH/... The lower-right area is empty, so new native rows (HDR, peak, paper white) can draw their labels from here once the menu code (FUN_005c4180) is extended. |
| `station_e[28]` DXT5 1024x2048 | Camp and pause menu labels, skill icons, digit fonts, LEVEL UP |
| `station_e[30]` | Officer portraits |
| `ascii.lzp[0]` DXT5 512x512 | Small text font |
| `ui/battle/btlNN_e` | Per-stage banners ("Han Forces" and so on) |
| `ui/chara/charaNN` [0] DXT5 1024x1024 | Portrait, name plate and the three weapon cards (sprite table 0x713840). See [weapon_ui.md](weapon_ui.md). |
| `camp_e[3+NN]` DXT5 256x512 | Second copy of each officer's three weapon cards (sprite table 0x70f178). See [weapon_ui.md](weapon_ui.md). |

## Button prompts

**Where the caps are [proven].** The prompt key caps are sprites of `station_e[26]`, an A8R8G8B8 1024x1024 atlas (sprite table 0x712CA8, 16-byte records `{tex, id, x, y, w, h, atlas w, atlas h}`, see weapon_ui.md). `src/gfx/prompt_glyphs.cpp` recognises the texture on first bind (checksum of the Enter cap) and repaints cells with pad glyphs; a key press restores the stock caps. The game itself has no pad glyphs: with a pad it still draws the keyboard caps.

| Sprite id | Cell (x,y w×h) | Cap | Pad glyph |
|---|---|---|---|
| 35, 36, 34 | 936,648 / 936,712 / 824,800 (32×32) | Enter | Cross / A / B (Nintendo) |
| 38, 39, 37 | 968,648 / 936,680 / 968,712 | Esc | Circle / B / A |
| 43, 44, 42 | 968,680 / 792,768 / 792,800 | arrows | d-pad |
| 47, 48 | 936,520 / 936,456 (60×32; painted 64 wide) | Home, End | pause map page: right stick ↓ ↑; elsewhere L2 R2 (LT RT, ZL ZR) |
| 45, 46 | 936,552 / 936,584 | Delete, PgDn | right stick ← → everywhere |
| 40 | 992,776 (32×32) | Tab | north face button: Triangle / Y / X (outfit change; user 2026-12-20) |
| 41 | 936,488 (60×32; painted 64 wide) | Shift | west face button: Square / X / Y (select screen model view) |
| 49, 50-52 | 968,616 F12, blanks | not repainted | |

The wide caps are not one-to-one with pad buttons. Home/End/Delete/PgDn set the same input bits as LT/RT/LB/RB (0x80/0x40/0x20/0x10 at 0x75BEE8, measured), and screens that test those bits take the shoulders (the Weapons tab: End = R2, user report). Three screens instead read the DIK key bytes directly together with the second stick, which controls.cpp feeds from the right stick and which the shoulders do not touch:
- the pause map `FUN_005FA0F0` (Home 0x75AF7F, End 0x75AF87, PgDn 0x75AF89, Delete 0x75AF8B; key array base 0x75AEB8 + DIK; stick X and Y);
- the select screen's model preview `FUN_005a8120` (state 0xB: PgDn/Delete or stick X → `FUN_005a93c0` rotate);
- `FUN_005e27c0` (PgDn/Delete or stick X; screen not identified, near the camp_e weapon screens).

So Delete/PgDn are always right-stick ←/→. Home/End are right-stick ↓/↑ on the map page (`game::PauseMapActive`, below) and L2/R2 elsewhere, chosen each time the atlas is bound. 2026-12-19: before this all four always showed stick arrows, hence "R up" on the Weapons tab.

Styles: **Button prompts** = Automatic (0), Xbox (1), PlayStation (2), Keyboard (3), Nintendo Switch (4, appended 2026-12-20; `DW6OV_PROMPTS_NINTENDO`). Automatic picks Nintendo for a Switch Pro pad. Nintendo glyphs are positional, like SDL's buttons: south (Enter, confirm) = **B**, east (Esc) = **A**, west (Shift) = **Y**, north (Tab) = **X**, triggers ZL/ZR, right stick "R" with an arrow, d-pad as for the others. Every cell in the table has a Nintendo drawing; the atlas has no Start/Select or shoulder caps, so +/−/L/R never appear in the game's own prompts.

Face caps: Enter / Esc / Tab / Shift = Cross / Circle / Triangle / Square. The user confirmed Tab = Triangle (outfit change, 2026-12-20); Shift = Square (model view) follows from that and the user's report, not traced.

## Game state for input and prompts [proven statically]

Used by `game::InLiveBattle` and `game::PauseMapActive` (`src/game/controls.cpp`).

- **Current scene.** The scene manager is the singleton `[0x75C408]` (`FUN_00407820`; static object 0x77E658). The scene factory `FUN_00406b30` destroys the old scene and stores the new one at **mgr+0x30** (0x4071DB), and its id at scene+8. The battle scene is a 0x50-byte object with **vtable 0x7175A4** (factory case at 0x406F60; the Free Mode start at 0x4048EE passes id 4, probably this case). Its slot +0x10 is the update `FUN_0040cd60` and +0x14 the render `FUN_0040cdf0`.
- **Battle sub-state, scene+0x10.** `FUN_0040cd60` switches on it:
  - 0: `FUN_0040bbe0`, which runs the sim ticks `FUN_0040b9b0`. It is the only caller of `FUN_0040b9b0`, so 0 is live gameplay (including in-battle event scenes).
  - 1: `FUN_0040c440`, which runs the camp/pause menu `FUN_005f9150([0x75C5EC])`.
  - 2: `FUN_0040c610`, which runs the same menu while battle flag bit 14 is clear, otherwise `FUN_005b0890`.
  - 3: `FUN_0040c2b0` (`FUN_005aac60`).
  - 4 and 5: other screens.
- **Transitions.** The main loop (0x40D1DE) calls `FUN_0040ac00`, which picks the wanted sub-state from the battle flags `[[0x75C4DC]]` (`FUN_00528700`). The mapping is bit 7 → 1, bit 8 → 3, bits 5-6 → 2, bit 9 → 4, bit 19 → 5, otherwise 0. `FUN_0040aca0` then applies it. 0x40CA6E also sets 1 directly and opens the menu (0x40CA99 → `FUN_005f8e30`). The pad poll (0x40D1B8) runs before the update in the same frame.
- **InLiveBattle** = battle scene and sub-state 0. Every menu, the pause/camp menu, results, title and select screens are other scenes or other sub-states.
- **PauseMapActive** = battle scene, sub-state 1 (or 2 with flag bit 14 clear), and camp menu page `[[0x75C5EC]+0x18] == 1`. The page jump table is at 0x5F94A0, and page 1 is `FUN_005fab20`, the top page that calls the map input `FUN_005FA0F0` (0x5FAC6E).

### D-pad in battle (2026-12-19)

`virtual_pad.cpp` folds the d-pad into the left stick (menus navigate with the stick only in profile 10) and also reports it as POV. In battle, POV Down sets action bit 29 (0x20000000 at 0x75BEE8, measured), which the user saw call the horse. The d-pad is now cleared while `InLiveBattle()`, so it gives neither stick movement nor POV there; everywhere else it behaves as before. When the state flips with a direction held, the POV diff sends a centred event, so no direction sticks.

**Not traced:** whether profile 10 binds any pad button besides POV Down to bit 29. If none does, the pad has no horse call in battle now unless it is rebound in CONTROLLER > BUTTONS.

## Overhaul menu (src/gfx/overlay.cpp)

The overhaul's own in-game menu, "DW6 Overhaul", is Dear ImGui drawn in our `IDirect3DDevice9::Present` hook. Until 2026-12-20 it switched itself off whenever the RenoDX add-on was loaded (the settings then lived only on ReShade's overlay), which is why F10 and Select+Start did nothing for the user. It now always runs; ReShade's overlay (Home) keeps its DW6 Overhaul tab, and both edit the same settings through `config::Set`.

**Controls.**

| Input | Action |
|---|---|
| **L3+R3** (both sticks clicked, any pad) or **F10** | open / close |
| Start | close |
| B / Circle / Nintendo A (east), Esc | back out of an open list or an active slider; close when there is nothing to cancel |
| d-pad or left stick up/down, arrows | move |
| d-pad or left stick **left/right**, arrows | change the focused setting directly: slider steps (1/100 of the range; the frame rate limit 5 fps; x5 after 1 s held), list entries, checkboxes |
| A / Cross / Nintendo B (south), Enter | open a list, toggle, or activate a slider for ImGui's own fine tweak |
| LB/RB (L1/R1, L/R), PgUp/PgDn | previous / next page |
| mouse | works after it moves (ImGui draws its cursor); side bar: page buttons and an X in the header |

The footer draws these with the glyphs of the active prompt style (`prompts::ActiveStyle()`: setting, or the last-used device under Automatic); a help line above it explains the focused setting. Back+Start no longer opens anything: Start alone opens the game's pause menu, and the first of the two buttons always reached the game.

**The game's NAME/LIFE switch.** Action 13 (bit 0x200 at 0x75BEE8, table 0x758230) turns the overhead names and life bars on or off in battle: `FUN_00562000` flips the byte at +0x7A4C of the object at [0x75C55C + 4*player], `FUN_00562060` draws the bars only while it is set, `FUN_00561FC0` / `FUN_00561E80` set it again for the next battle. With it off, officer names still show for a moment, bars never. The Xbox 360 profile (table 0x74C9D8 + 10*0x30, entry 0x74CA00 = 6) has it on button 6, **Back/View (Create/Share)**. Nothing in the overhaul writes the byte or presses that button.

**Input isolation.**
- While the menu is open, `overlay::BlocksInput()` makes the virtual pads (virtual_pad.cpp `Fill`) and the keyboard proxy (dinput_proxy.cpp) read neutral, the window procedure swallows keyboard/mouse messages, and controls.cpp skips the right-stick feed.
- **Release latch:** closing sets `g_block_until_release`; the game stays neutral until no pad button and none of Esc/Enter/Space/F10 is held, so the B, Start or L3+R3 that closed the menu never lands in the game. Closing ReShade's overlay sets the same latch (`DW6OV_SetMenuOpen`).
- **Stick clicks:** the two clicks of the chord never land on the same poll. `FilterStickClicks` (virtual_pad.cpp) reports a lone L3 or R3 to the game 120 ms late; if the other stick is clicked meanwhile, neither is reported until both are released. A click shorter than 120 ms is reported for 50 ms after release. L3/R3 game functions, if profile 10 binds any (not traced), therefore react 120 ms late.
- Only d-pad, A, B and the left stick go to ImGui's navigation. X/Y/L1/R1 are ImGui's window switcher, text input and slider-speed keys, and the Win32 backend's own XInput polling is compiled out (`IMGUI_IMPL_WIN32_DISABLE_GAMEPAD`): it also cleared `ImGuiBackendFlags_HasGamepad` every frame when XInput slot 0 was empty, which disabled pad navigation.

**Pause (opt-in).** With `[Menu] menu_pause=1` (Controls page; **default 0**) and the menu open over live battle (`game::InLiveBattle`), framerate.cpp's `Hook_Update` returns without calling the main-loop update `FUN_0040cd60`; render and Present keep running. Render-only frames were seen to work only **without** the HDR add-on (framerate.md 5.1, frame_decouple at 120 fps); with the add-on the decouple test never produced one (RTSS capped it at one render per tick), so this is untested with the add-on and stays off by default. The game's limiter zeroes the tick accumulator each frame, so resuming should run one normal tick. Menus, movies and loading are never paused. Sound probably keeps playing (untested).

**HDR.** The menu is drawn into the game's D3D9 back buffer (bound explicitly, previous render target and depth surface restored) before ReShade's `Present`. With the add-on's device proxy, RenoDX copies that buffer to its D3D11 R16G16B16A16_FLOAT scRGB swap chain in the D3D9 `present` event, through `swap_chain_proxy_pixel_shader` (input gamma-encoded SDR, 1.0 -> paper white). So the menu needs no encoding of its own and shows at paper white like the HUD; with HDR off it goes through the same shader's SDR branch. There is no HDR10/PQ path in this add-on. The log says once which case applies: `overlay: HDR add-on loaded: menu drawn into the D3D9 back buffer (WxH, format F) before the add-on's scRGB encode ...` or `overlay: SDR: ...`.

**Layout.** Laid out in back-buffer pixels (ImGui's `DisplaySize` is set from the back buffer, mouse positions are scaled from client pixels), so it stays centred when the resolution is above the monitor's. Sizes and the Segoe UI font (19 px at 1080p) scale with back-buffer height (x2 at 2160p, floor x0.75, so x0.75 on the Steam Deck's 800 lines). A start-up toast says "L3+R3 ... or F10" for 8 s.

**Position (2026-12-21).** `[Menu] menu_position` (Controls page, "Menu position"; add-on: Controls > "Overhaul menu position"; live): 0 Centre, 1 Left side bar, **2 Right side bar (default)**.
- **Centre:** the window as before: 820 px wide (x scale, at most 95 % of the width), auto height up to 94 %, centred, ImGui tab bar for the pages.
- **Side bar:** full back-buffer height, docked to an edge. Width = max(31 % of the 16:9 area's width, 500 px x scale), at most the screen width. The 16:9 area is the HUD's: with `hud_mode = 0` on a screen wider than 16:9, the bar docks to the edge of the centred 16:9 area (where the game's own HUD and menus end), not the screen edge; with a stretched HUD, or on 16:9 / 16:10 / Deck, it docks to the screen edge. Sizes:

  | Back buffer | Scale | Bar width | Docked at |
  |---|---|---|---|
  | 1920x1080 | 1.0 | 595 | screen edge |
  | 3840x2160 | 2.0 | 1190 | screen edge |
  | 1280x800 (Deck) | 0.75 | 397 (16:9 area 1280 wide) | screen edge |
  | 2560x1440 | 1.33 | 794 | screen edge |
  | 3440x1440 (21:9) | 1.33 | 794 | x 440 / 3000 (16:9 area 2560 wide) |
  | 5120x1440 (32:9) | 1.33 | 794 | x 1280 / 3840 |
  | 2560x1080 (21:9) | 1.0 | 595 | x 320 / 2240 |

  Top to bottom: title "DW6 OVERHAUL", an X for the mouse, the six pages as a 3x2 grid of buttons (mouse only: `ImGuiItemFlags_NoNav`, LB/RB on a pad; the current page is blue), a rule; the page in a child window that scrolls (`ImGuiChildFlags_NavFlattened`, so d-pad navigation crosses into it from the root and ImGui scrolls it to the focused setting; the root issues the nav-init request, which the child's first item takes; the scroll is reset to the top on open and on a page switch); then pinned at the bottom a rule, the help box (as tall as the longest help text at this width: about 5 lines at 1080p, up to about 6 on the Deck; the longest text is about 300 characters), a rule and the footer in two rows (move / select / back, then page / close). In the side bar each label is on its own line above a full-width widget (checkboxes keep their label on the right). Opening slides it in from its edge over 150 ms (ease-out); changing the position, or any other setting, does not animate. The game keeps rendering beside it; the bar is slightly more transparent towards the game and casts a soft shadow onto it. Docked to the 16:9 area of an ultrawide screen, the game also shows beyond its outer edge, so both edges get the olive and gold lines.
- **Changing the position while open:** the settings move to another window, so the focus is put back on "Menu position" (`g_focus_position`: the Controls page's settings above it are pushed with `ImGuiItemFlags_NoNavDefaultFocus` for that frame's nav-init). Switching to Centre: an ImGui tab bar shows its old page (on its first submission, the first page) and selects a `SetSelected` tab a frame later, so `g_tab_force` keeps `Tab()` from drawing or adopting any other page until the requested one is visible; the centre window is therefore empty (and auto-sized small) for that one frame.

**Look (2026-12-21).** Restyled after DW6's own menus rather than the earlier DW8-style crimson. Colours sampled from the PC UI textures (`ui/option_e.lzp`, `camp_e.lzp`, `title_e.lzp`, decoded with tools/g1t/g1t_dump.py): pale gold lines `FFF086` (option-screen callouts), dark callout lines `5A554A`, weapon-card frame olive `393421`, title-screen selection band `322D0F` (50 % there), selected-value blue `0084FF` / `10507D`, volume-bar orange `FF9423`; the stock panels are black at 72 % with soft edges (here 89-96 %, over a live battle). Applied as:
- panel: near-black `100E0B`, drawn on ImGui's background draw list (window backgrounds are transparent) so the focus band can sit between it and the widgets. Centre: chamfered corners with an olive outer line and a pale gold inner line (the weapon cards' frame), the title on a dark olive band. Side bar: an olive band behind the header fading downwards, an olive and a gold line on the inner edge;
- rules: pale gold lines fading out at both ends (the title screen's) instead of ImGui separators;
- focus: a dark gold band across the focused setting's row (label included in the side bar), fading to the right, with a gold bar at its left, under ImGui's gold focus frame;
- selected list entries, the selected tab and the side bar's current page: blue; slider grabs orange; check marks gold; text warm white `F4EEDF`, notes `B3A98F`;
- titles (window title, side-bar title) in Georgia Bold Italic, the Windows face closest to the stock title cells (bold italic flared-serif capitals); `georgiaz.ttf` ships with Windows; without it (e.g. Proton) the body font is used. Body text stays Segoe UI.
No game textures are drawn: the game's archives are not loaded by the overlay and decoded KOEI art is not shipped in the DLL.

**Help texts.** Every setting has one (overlay.cpp `kHelp`): what it does, what each choice means, the cost, when it applies (at once / next battle / next start / next resolution change), and a recommendation where there is one. The add-on's tooltips cover the same settings.

**Parity with the add-on page.** The add-on page re-reads every value when `DW6OV_Settings::generation` changes, so edits in either menu show in the other. Every add-on setting is in the menu: window mode, V-Sync, frame rate limit, field of view, HUD on wide screens, anisotropy, shadow resolution (added 2026-12-20), stable shadows, anti-aliasing, Renbu aura, Musou-full glow, Tome aura, draw distance, character detail distance, fog distance, movie upscaling and sharpness, bloom strength and threshold, HDR, peak brightness, paper white, highlights, button prompts, stick deadzone, battle buttons (added 2026-12-20), menu position (added 2026-12-21), Renbu mode, voices. The add-on has no settings of its own beyond these (presets are off). Only in the menu: pause while open.

**USER TEST (2026-12-20).**
1. With ReShade + the add-on and HDR on: L3+R3 opens the menu; it is readable at 4K, centred, and its whites match the HUD (not dim, not blown out). The log has the `overlay: HDR add-on loaded` line.
2. L3+R3 in battle does not trigger anything in the game (lone L3/R3 still work if the game uses them). F10 opens and closes it too.
3. LB/RB switch pages; the gold focus box is visible at once; left/right changes a slider, a list (e.g. Draw distance) and a checkbox; A opens a list, B closes the list and a second B closes the menu; Start closes it.
4. Closing with B or Start does not make the character jump/Musou or open the pause menu.
5. Without the pause option the battle keeps running behind the menu, but your officer stands still. Then turn on Controls > "Pause the battle while this menu is open": the battle freezes while the menu is open and resumes normally (watch for flicker, bloom or HUD oddities while frozen with HDR on).
6. Button prompts: Nintendo Switch shows B/A/Y/X/ZL/ZR caps in the game's prompt bars and in the menu footer.
7. Home still opens ReShade's overlay; while it is open the game ignores the pad. A value changed in our menu shows on ReShade's DW6 Overhaul tab too.

**USER TEST (2026-12-21, side bar and look).**
1. Default (Right side bar): L3+R3 slides a full-height bar in from the right within a blink; the battle keeps running and stays visible to its left. The first setting of the page has the gold band and frame.
2. LB/RB switch pages and the blue page button follows; d-pad down through Image Quality: the page scrolls so the focused setting stays visible, down to Shadow resolution; the help box at the bottom shows the whole text of every setting without clipping and does not change height; the footer is two rows.
3. Controls > Menu position: change it with d-pad left/right to Left side bar, then Centre, then back to Right. Each change moves the menu at once (no slide), and the focus stays on "Menu position" so the next left/right keeps working. Centre looks and works as before apart from the new colours (tab bar, X close button).
4. Mouse: the page buttons and the X work; the mouse wheel scrolls the page.
5. 4K: everything twice the 1080p size and sharp (title in Georgia Bold Italic). Steam Deck 1280x800: bar about a third of the screen wide, the page grid labels fit ("Image Quality" not cut), footer two rows. 21:9 / 32:9 with "HUD on wide screens" = 16:9, centred: the bar sits at the edge of the centred 16:9 area; with Stretch it moves to the screen edge.
6. HDR on: the bar's text is paper white, the gold lines and blue selection are not oversaturated, the panel is not grey.
