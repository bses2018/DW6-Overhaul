# The overhaul's in-game menu

Opened with **L3+R3** (both sticks clicked) or **F10**. Five pages: Display, Graphics, Gameplay, Controls, Challenges (seven until 2026-12-27: the aura of Strikeforce and the voices are now on Gameplay, and how outfits unlock is only in the launcher). Rebuilt 2026-12-25 to look like a screen of Dynasty Warriors 6 itself and to hold only what a player wants to change while playing. What is installed (added officers, extra outfits) is not a setting of this menu any more: the launcher will set it (section 3).

Code: `src/gfx/menu_items.cpp` (pages, settings, words), `menu_draw.cpp` (the look), `overlay.cpp` (focus, input, layout, Present). Values, defaults and limits stay in `src/core/config.cpp`. The settings page of the HDR add-on (`src/hdr/addon.cpp`) has the same settings under the same page names.

## 1. Use

| Input | Action |
|---|---|
| L3+R3, F10 | open / close |
| up / down (d-pad, left stick, arrows) | move; from the last row to the first and back |
| left / right | change the setting; a number held down gets faster after 1.2 s |
| A / Cross / Enter | next choice (round and round); unfold "Advanced"; "Default" |
| **X / Square / Del** | **put this setting back to its default** |
| LB / RB, PgUp / PgDn | previous / next page |
| B / Circle / Esc, Start | close |
| mouse | choices, arrows, blocks (can be pulled), page names, the hints at the bottom; the wheel scrolls |

- The panel at the bottom explains the setting in focus, names its default and says when a change applies.
- **"next start"** or **"next battle"** behind a name: when a change is seen. It turns into an orange **"restart"** while a changed value waits for the next start, and back when the value is as it was.
- **Restart the game** (2026-12-27): a row right under the setting that waits, or under the last one of the page. It asks once. The ini is written, a second copy of the game is started, and this one ends as after "Yes" to its own "Quit to Windows?" (`src/core/restart.cpp`). The second copy waits in the DLL's start until the first has ended (20 s at most), because the game leaves when it finds the window of another copy. If the second copy cannot be started, the game goes on and says so.
- The page **Challenges** has no settings (2026-12-26). It lists the personal battles of `docs/re/challenges.md`: officer, battle and side, and what is won (Not yet, Master, Chaos). The panel says the conditions. Officers and PS2 battles that are not installed are left out. While `[Content] challenges` is 0 it says so. The rows and words come from the rules themselves (`menu::Challenges`, `game::Conditions`).
- Where the page names do not fit at a readable size (a narrow menu at 1280x720), those furthest from the current page are left out.
- The row **Default** at the end of a page resets that page, after asking once more: its grey and advanced settings too. Other pages are left alone.
- Grey settings cannot be changed now; the panel says why.
- Changes apply at once and are written to `dw6overhaul.ini` half a second after the last one, and on closing.

## 2. Where everything went

Nothing was removed from `dw6overhaul.ini`, no default changed, and an ini from before works as it is.

| Setting (ini key) | Old place | New place |
|---|---|---|
| Window mode (`window_mode`) | Display | Display > Picture |
| V-Sync (`vsync`) | Display | Display > Picture |
| Field of view (`fov_scale`) | Display | Display > Picture |
| HUD on wide screens (`hud_mode`) | Display | Display > Picture |
| Battle frame rate (`high_refresh`) | Display, "High frame rate in battle" | Display > Frame rate |
| Fast loading (`fast_loading`) | Display | Display > Loading |
| Frame rate limit (`fps_limit`) | Display | Display > **Advanced**: below 60 it slows the game down, above it does nothing |
| Fast effect drawing (`fast_buffer_locks`) | Display, "Fast buffer uploads" | Display > **Advanced**: right for everybody; only to rule it out as a cause |
| Use any CPU core (`unpin_main_thread`) | Display, "Free main thread" | Display > **Advanced**: the same |
| Names and life bars (`keep_life_bars`) | Display | Gameplay > Battle |
| Anti-aliasing (`post_aa`) | Image Quality | Graphics > Image quality |
| Battle MSAA (`scene_msaa`) | Image Quality, "MSAA (battle view)" | Graphics > Image quality |
| Texture filter (`anisotropy`) | Image Quality, "Anisotropic filtering" | Graphics > Image quality |
| Shadow quality (`shadow_scale`) | Image Quality, "Shadow resolution" | Graphics > Shadows |
| Stable shadows (`shadow_stable`) | Image Quality | Graphics > Shadows |
| Draw distance (`draw_distance`) | Image Quality | Graphics > Distance |
| Crowd detail (`crowd_detail`) | Image Quality, "Character detail distance" | Graphics > Distance |
| Fog distance (`fog_scale`) | Image Quality | Graphics > Distance |
| Bloom strength, threshold (`bloom_strength`, `bloom_threshold`) | Image Quality | Graphics > Bloom |
| Movie upscaling, sharpness (`movie_filter`, `movie_sharpness`) | Image Quality | Graphics > Movies |
| HDR, Peak brightness, Paper white, Highlights (`hdr_enabled`, `hdr_peak_nits`, `hdr_paper_white_nits`, `hdr_highlight_strength`) | page HDR | Graphics > HDR |
| Renbu rank (`renbu_mode`) | Gameplay, "Renbu overhaul" | Gameplay > Battle |
| Renbu aura (`renbu_aura`) | Image Quality | Gameplay > Auras of your officer |
| Full Musou glow (`musou_glow`) | Image Quality, "Musou-full glow" | Gameplay > Auras of your officer |
| Tome aura (`tome_aura`) | Image Quality, "Enraged aura during Tome attacks" | Gameplay > Auras of your officer |
| Unlock outfits (`outfit_unlock`) | Gameplay, "Outfits open at" | not in the menu: launcher, Content > Outfits |
| Aura (`evolved_aura`) | Gameplay, "Aura of the evolved outfit" | Gameplay > Evolved outfits |
| Aura shows (`evolved_aura_when`) | Gameplay, "The aura shows" | Gameplay > Evolved outfits |
| Button icons (`prompt_style`) | Controls, "Button prompts" | Controls > Controller |
| Battle buttons (`console_layout`) | Controls | Controls > Controller |
| Stick dead zone (`stick_deadzone`) | Controls | Controls > Controller |
| Menu position (`menu_position`) | Controls | Controls > This menu |
| Pause the battle (`menu_pause`) | Controls | Controls > This menu (not in the add-on, as before) |
| Connected controllers | Controls | Controls |
| Voice language (`voice_language`) | Audio, "Voices" | Gameplay > Voices, and the launcher, Content > Voices and music |
| Notices: RivaTuner, resolution | Display | Display |
| Notices: add-on missing, Windows HDR off | page HDR | Graphics > HDR; settings that need the add-on are grey and say so |

## 3. Not in the menu any more

These choose what is installed, or are tests. They are in neither the menu nor the add-on's page. The keys and the code are unchanged. The launcher (docs/launcher.md) sets those that choose what is installed; the tests are changed in `dw6overhaul.ini` in the game folder, **with the game closed** (the overhaul writes the file while it runs). All apply at the next start.

| Key | Section | Meaning | Other way |
|---|---|---|---|
| `menghuo` | `[Content]` | 1: Meng Huo is playable | launcher, Content > Officers |
| `menghuo_unlock_in_battle` | `[Content]` | 1: he has to be unlocked in the Battle of Han Zhong | launcher, Content > Officers |
| `orochi` | `[Content]` | 1: Orochi is playable (needs his files) | launcher, Content > Officers |
| `jiangwei` | `[Content]` | 1: Jiang Wei is playable (needs his files) | launcher, Content > Officers |
| `daqiao` | `[Content]` | 1: Da Qiao is playable (needs her files) | launcher, Content > Officers |
| `orochix` | `[Content]` | 1: Orochi X is playable (needs his files) | launcher, Content > Officers |
| `daji` | `[Content]` | 1: Da Ji is playable (needs her files) | launcher, Content > Officers |
| `kiyomori` | `[Content]` | 1: Kiyomori Taira is playable (needs his files) | launcher, Content > Officers |
| `wukong` | `[Content]` | 1: Sun Wukong is playable (needs his files) | launcher, Content > Officers |
| `tadakatsu` | `[Content]` | 1: Tadakatsu Honda is playable (needs his files) | launcher, Content > Officers |
| `keiji` | `[Content]` | 1: Keiji Maeda is playable (needs his files) | launcher, Content > Officers |
| `challenges` | `[Content]` | 1: personal battles bring the mythic weapon or a True king horse (re/challenges.md) | launcher, Content > Officers |
| `music_menu` | `[Content]` | 1: the music of a battle can be chosen on its loading screen, also from Warriors Orochi 3 if `mods\bgm\orochi3.g1l` is there (re/music_menu.md) | launcher, Content > Voices and music |
| `<officer>=<set>` | `[Movesets]` | the moveset an officer fights with: a folder of `mods\movesets\<officer>` | launcher, Content > Movesets |
| `extra_outfits` | `[Content]` | 1: outfits 3 to 9 from `mods\outfits`; 0 also greys out Gameplay > Evolved outfits (unless Orochi or Orochi X is there) | launcher, Content > Outfits |
| `outfit_unlock` | `[Content]` | when the further outfits open: 1 from the start, 0 level by level, 2 all at level 25 | launcher, Content > Outfits |
| `test_orochi_chain`, `test_mythic_weapon`, `test_full_stats` | `[Tests]` | 1: tests of planned features | none |
| `test_true_horse` | `[Tests]` | 1-9: the next won battle brings this horse: 1 True Red Hare, 2 Hex Mark, 3 Shadow Runner, 4 Ebon, 5 Dapple, 6 Auburn, 7 Frost, 8 Demonic Red Hare, 9 Matsukaze | none |

Keys that never were in the menu (`texture_replace`, `ps2_*`, `hdr_single_present`, `hdr_sync_handoff`, `hfr_*`, `[Debug]`) are as before.

## 4. The look

Taken from screens of the running game (Options, Graphics, Personal, Select Character), not from its picture files, and **drawn with lines and gradients**: no picture of the game is in the DLL or in this repository, and none is loaded.

- **Heading:** the page's name in small slanted capitals, dark violet to indigo with a white edge, on a teal brush stroke; a white line runs from it to the right, with the name of the menu at its end.
- **Bow:** the silver crescent on the left. Rows start at it, and a light on it marks the row in focus.
- **Rows:** teal bands with fine lines, white above, running out to the right. White slanted capitals. In focus: a cream glow, the name in yellow to red with a white edge.
- **Values:** side by side if they fit (at most four), the one that is set in orange with a glow, On left of Off as in the game; otherwise one between two arrows. Numbers are the 15 rising blocks of the game's volume settings.
- **Explanation:** the pale panel with double lines of the game's information screens.
- **Banner at the start:** the heading "Dynasty Warriors 6 / Overhaul" on a dark teal band at the top left, with how to open the menu. It slides in, stays for 8 seconds and fades; opening the menu ends it. Other messages appear below it. (`DrawBanner` in `overlay.cpp`, drawn new after the banner of the author's DW8 port.)
- **Bottom:** the teal strip with the buttons, in the icons of the controller in use.

Note on colours: the dumps of the UI banks (`tools/g1t/g1t_dump.py`) have red and blue exchanged for uncompressed textures. The game's selection is **orange-red** on the screen; the blue of the menu of 2026-12-21 came from such a dump.

Fonts come with Windows and are loaded from there: Palatino Linotype Bold Italic (heading), Trebuchet MS Bold Italic (rows), Segoe UI (text), each with two replacements, then ImGui's own. A second look, pale like the Personal screen, was drawn for comparison and not chosen: over a dark battle, and at paper white in HDR, a white bar of full height is glaring.

## 5. How it works

- **One table.** `menu_items.cpp` has a line for every setting: page, section, key, name, help, choices or range, when it applies, whether it is advanced, why it may be blocked, and a note that can change. To add a setting: a line there, a field in `config.cpp`. A new section (the planned transformation of the Strikeforce outfits, colours of their aura) appears by itself when its first setting has it.
- **No ImGui windows.** ImGui supplies fonts, draw lists and the state of keys and mouse. Rows, focus and scrolling are the menu's own, so only whole rows are shown and nothing is cut off. Pads become ImGui keys in `PollPads`, which needs `ImGuiBackendFlags_HasGamepad`.
- **Places** (`[Menu] menu_position`): right (default) and left are bars of the full height, 35.5 % of the 16:9 area wide but at least 615 px x scale, docked to the edge of the 16:9 area on wider screens unless the HUD is stretched. Centre is 1160 x 900 px x scale. Scale = height of the back buffer / 1080, at least 0.75.
- **The panel at the bottom** is as high as the longest explanation of the page needs, so rows do not move. A help text has at most 330 letters (checked by the test).
- **Cost** (menu_test, one processor thread): 0.1 ms a frame while open, 0.002 ms closed, with stand-ins for the game and the pads. Closed, nothing is drawn and no state is saved or restored, as before.
- Input isolation, pause, HDR path and device resets are unchanged: `docs/re/ui.md`, "Overhaul menu".

## 6. Tests

`cmake --build build/x86 --config Release --target menu_test` (and `menu_device_test`). Neither needs the game. Both write `dw6overhaul.ini` next to themselves and delete it.

- `menu_test src/hdr/addon.cpp`: every ini key of the version before is read and written back unchanged; every setting has a help text, a default and a range the ini takes; removed settings are on no page and still in the ini; with the pad alone every setting is reached, changed and reset; keyboard, mouse, page reset, saving, input latch; and at seven sizes from 1280x720 to 5120x2880, in all three places and four states, with the focus on every row and every value, no text is cut, shrunk below 88 %, outside the menu or on top of another. The same at three sizes with the first choice of each font missing, and with none of them: there text may shrink to 65 %. The names and sections of the add-on's page are compared with the menu's.
- `menu_test pictures <folder> <background.png> 1920x1080 3840x2160:left:Graphics 1920x1080:banner ...`: PNG of the pages or of the banner, filled in by the processor.
- `menu_device_test`: a small hidden Direct3D 9 device draws the menu through `OnPresent`, before and after two resets with the menu open, and compares it with the picture of the processor.
