# Any aspect ratio and field of view

Code: `src/game/aspect.cpp` (hooks), `src/game/resolution.cpp` (mode list, view height), `src/gfx/movie_filter.cpp` (movie fit), `src/gfx/d3d9_hooks.cpp` (back-buffer size, borderless window shape).
Settings: `[Display] fov_scale` (0.75..1.5, default 1.0) and `[Display] hud_mode` (0 = HUD and menus 16:9 and centred, 1 = stretched). Both are live and appear in the overlay's Display tab and the add-on's Display section.
Origin: a port of TLin-Y's MIT-licensed DW6_ARFix (`THIRD_PARTY_NOTICES.md`). Their DLL is not shipped or loaded; the patterns, fit rules and camera formula were rewritten for this DLL.

Status: statically verified only (every site checked against the disassembly of `DW6_WIN.exe`, PE timestamp 0x48B40000). Nothing has been run in the game yet.

## 1. How the game sizes its screen

- The resolution getters `FUN_0060d830` (width), `FUN_0060d8a0` ("view height") and `FUN_0060d910` (height) are detoured by `resolution.cpp`. They take the options pointer in EAX. **[proven]**
- `FUN_00407f00` sizes the back buffer from them:
  - Windowed (game option `[options+0xD4] == 1`, copied to `cfg+0x60`): back buffer = width x view height. It first walks the slots from 10 down to 1 and keeps the first one whose width and view height fit `GetSystemMetrics(SM_CXSCREEN / SM_CYSCREEN)`. `FUN_004080a0` then sizes and centres the window for that client size. **[proven]**
  - Fullscreen: back buffer = width x height, picture offset `cfg+0xC4 = (bbW - width)/2`, `cfg+0xC8 = (bbH - view height)/2` (the letterbox). **[proven]**
- The 2D canvas is 1280x720 units scaled by width/1280 and view height/720 (for example the clip rect in `FUN_005677A0` and the line caller at 0x5665D2). **[proven]**
- The stock view height is the 16:9 height, so taller screens were letterboxed and wider ones were never offered.

**Full view.** When every site in section 3 verifies, `resolution.cpp` sets view height = height and stops clamping wide modes to 16:9. The 3D view, its screen-size render targets and the 2D canvas then fill the back buffer at any shape, and `aspect.cpp` restores the proportions. If any site fails, the legacy letterbox list is kept and the log says so.

`FUN_004085f0` (the window-mode switch) has inlined copies of the width and view-height switches (stock immediates, jump tables 0x4089C8 / 0x4089F4). It passes them to `FUN_00405430` as `{x, y, width, view height}`. Our detours never saw them, so this was a latent bug with the overhaul's list. Both copies now `call` the getters (`PatchInlinedGetters`, 0x408834 / 0x408877). This is what the reference's "width / picture height lists" rewrite did at those addresses.

The reference also forces `FUN_00408330` (is (w, h) in the mode table?) to return true. That is not needed here: it calls `FillResolutionTable` (our detour, every slot available, w/h from the same table as the getters) before searching.

## 2. Resolution list (11 slots)

The menu has exactly 11 slots: `cfg +0x241 u8[11]`, `+0x24C u32[11]` and `+0x278 u32[11]` sit back to back, and every index is bounded by `cmp 0xa`/`0xb`. Growing the menu would mean relocating the arrays and patching every bound, so the list is curated instead (list version 2):

| Slot | Mode | Shape |
|---|---|---|
| 0 | Native (desktop, exact size) | any |
| 1 | 1280x800 | 16:10, Steam Deck |
| 2 | 1920x1080 | 16:9 |
| 3 | 1920x1200 | 16:10 |
| 4 | 2560x1080 | 21:9 |
| 5 | 2560x1440 | 16:9 |
| 6 | 3440x1440 | 21:9 |
| 7 | 3840x1080 | 32:9 |
| 8 | 3840x2160 | 16:9 |
| 9 | 5120x1440 | 32:9 |
| 10 | 5120x2880 | 16:9, supersampling on 4K |

- Dropped from version 1: 1280x720, 1600x900, 2560x1600, 3200x1800 and 3840x2400. Slot 0 covers a desktop of any of those sizes, and of 3840x1600, 5120x2160 or 7680x2160.
- Pixel budget: 5120x2880 (14.7 MP) was already offered. 7680x2160 (16.6 MP) is not listed, but Native allows it on a desktop that size. 8K (33 MP) is out because of the 32-bit address space.
- Slots ascend by width, because the windowed fit check walks down from slot 10.
- Saved index: `MigrateSavedIndex` maps the stock list (`resolution_migrated = 0`) or version 1 (`resolution_migrated = 1`, no `resolution_list`) by w x h to the new slot, or to Native if there is no match. It then writes `[Internal] resolution_list = 2`.

## 3. Sites

Every reference pattern was scanned over the whole image: exactly one hit each. Each is checked at that address before patching, plus the rel32 of every redirected call.

| Site | Address | Patch | Registers / stack (verified) |
|---|---|---|---|
| Camera | pattern 0x663187, call 0x66319B -> `FUN_00662E40` (its only caller) | call redirected | `FUN_00663090` perspective branch (`[esi+0x14C] == 0`). In the thunk: `[esp+4]` lens (esi+0xB4), `[esp+8]` fov (= camera+0x13C), `[esp+0xC]` aspect (+0x140). Only the stacked copies change. |
| Sprites | 0x6272A0 (entry) | MinHook | EAX = 4 corners (x, y floats), ESI = batcher. Callers: 0x5499C6, 0x56628A, 0x5663C6; no pointer to it exists. |
| Quads | 0x627130 (entry) | MinHook | ECX = 4 corners, ESI = batcher. Caller: 0x566536. |
| Lines | 0x6277D0 (entry) | MinHook | `[esp+4..+0x10]` = x0, y0, x1, y1 (caller 0x566619 stores them). |
| Clip rect | pattern 0x5678A8, call 0x5678BA -> `FUN_00405430` | call redirected | ESI = int {x, y, w, h} at `[esp+0x18]` of `FUN_005677A0`. The reference edits 3 bytes earlier (`push edx`); this is equivalent. The other callers of `FUN_00405430` are untouched. |
| World HUD | pattern 0x4124F1, call 0x4124F6 -> `FUN_00411040` | call redirected | `FUN_00412350`: EAX = camera+0x198 (viewport matrix), and all 16 stores are done. Camera +0x218 = viewport origin, +0x220 = size. |
| Soldier bounds | 0x562437 | jmp + 2 nops (7 bytes) | `FUN_00562060` (`sub esp,0x158` + 4 pushes). `[esp+0x18]` = camera (0x5620C6), `[esp+0xAC]` / `[esp+0xB4]` = camera +0x220 / +0x224, the high bounds. XMM7 = 0, the low bound. Displaced: `comiss xmm7,xmm2`, `cvtss2sd xmm1,xmm1`. |
| Officer bounds | 0x562AB3 | jmp + 2 nops (7 bytes) | Same function and stack. The 3 pushes at 0x562961 are popped at 0x5629FB. Displaced: `comiss xmm7,xmm1`, `cvtss2sd xmm3,xmm3`. |
| Movies | 0x6231C1 (already `movie_filter`'s call) | none new | `Hook_Quad` fits a copy of the rect before the FSR and the stock paths. |

**Thunks** (`DW6_CALL_WITH_REGS`):
- They save `pushad`, `pushfd` and XMM0-7 as one block, call `handler(Regs*)`, and restore the registers, keeping the handler's edits.
- The bounds thunks run the two displaced instructions after the restore. `comiss` sets the flags for the `ja` that follows, and nothing after it writes flags. They then jump back to site + 7. They are entered by `jmp`, so `Regs.esp` is the game's esp. The call-site thunks see one extra return address.
- No branch in the image targets any replaced byte (0x408834-0x40883A, 0x408877-0x40887D, 0x562437-0x56243D, 0x562AB3-0x562AB9).
- `draw_distance.cpp` patches other culling sites (0x4E9C41, 0x4D6D57 and others), none of these.
- `frame_interp.cpp` hooks `FUN_00663240`, not `FUN_00663090`.

## 4. Fit rules (as in the reference)

- `ratio` = back-buffer width / height, taken from every successful CreateDevice / Reset (`OnBackBuffer`, logged).
- `fit`: `fit.y = ratio / (16/9)` on narrower screens, `fit.x = (16/9) / ratio` on wider ones, else 1.
- **Camera:**
  - A lens whose aspect is `ratio` or `2 x ratio` (the split-screen halves) is a battle view. One at 16:9 is a menu scene, which gets aspect = `ratio`. Any other aspect is left alone (render-to-texture views).
  - FOV becomes `min(2 atan(tan(fov/2) * max(1, (16/9)/ratio)) * fov_scale, 2.96)`.
  - Wider screens therefore see more at the sides; narrower ones see more above and below, keeping the 16:9 horizontal view.
  - The FOV setting applies to every matched lens, including menu scenes, as in the reference.
  - While letterboxed (legacy), the camera sees 16:9 and only `fov_scale` applies.
- **HUD** (sprites and quads drawn to the back buffer, plus lines and clip rects): points are scaled about the screen centre by `fit`, except:
  - backdrops: a quad spanning the screen on one axis and touching an edge (or covering 20% or more) on the other keeps its on-edge corners, so fades and full-screen passes still cover everything;
  - 256-unit background tiles keep their place.
  - The render target is the batcher's screen descriptor +0x18/+0x1C. Batches drawn to other targets are left alone.
- **World HUD:** the viewport matrix gets `[0][0] /= fit.x`, `[1][1] /= fit.y` and the centre un-fitted, so markers land on their units after the sprite fit. The marker culling bounds are widened the same way.
- **Movies:** always fitted (pillarbox or letterbox), whatever `hud_mode` is, on both the FSR 1 and the stock path. The rect is scaled about the centre of its own space: the render target, or the screen descriptor size on the transformed path.
- `hud_mode = 1` turns off the HUD fit, the world-HUD undo and the bounds widening together.

## 5. Window modes and testing on a 16:9 monitor

Two flags are involved:
- The game's own window flag: options +0xD4, copied to `cfg+0x60`. It is toggled through `FUN_004085f0`, called from the options menu code at 0x5C488F / 0x5C4CA5 / 0x5D0FFE. It picks the branch in `FUN_00407f00` and `FUN_004080a0`.
- The overhaul's Window mode. It only sets `pp->Windowed`, and in Borderless it also places the window (`MakeBorderless` / `Hook_SetWindowPos`).

| Game flag | Overhaul mode | Back buffer | Window (3440x1440 on a 3840x2160 desktop) | Step-down loop |
|---|---|---|---|---|
| windowed | Windowed | width x view height (= height in full view) | `FUN_004080a0`: the client area is sized to the back buffer (`AdjustWindowRect`-style) and centred: a 3440x1440 window | yes: slots that do not fit the desktop fall back to the largest slot that does (5120x1440 -> 3840x2160) |
| windowed | Borderless | same | aspect-kept band 3840x1607, centred | yes |
| full screen | Borderless | width x height | aspect-kept band 3840x1607, centred | no (5120x1440 runs, scaled down) |
| full screen | Windowed | width x height | `FUN_004080a0` leaves the window alone when `cfg+0x60 == 0` (jumps to its epilogue at 0x408159), so the window keeps its creation size: **not a test setup** | no |
| any | Exclusive | as above | only modes the monitor has; others fall back to borderless (unchanged) | as above |

- **Borderless** now keeps the back buffer's shape, centred on the monitor (the reference's `FillScreen`). Before this change, modes of another shape were stretched. The desktop shows around the window.
- **For ultrawide on a 16:9 monitor:** turn on the game's own window option and set the overhaul's Window mode to Windowed (a true 3440x1440 or 2560x1080 window), or use Borderless (a letterboxed band).
- **Steam Deck / Wine / Proton:** the DLL loads as `dinput8.dll`, so set the launch options to `WINEDLLOVERRIDES="dinput8=n,b" %command%`. Then pick Native (1280x800) or slot 1.

## 6. Interactions

- **Prompt glyphs** (`prompt_glyphs.cpp`) repaint cells of the UI atlas and draw nothing themselves, so they follow the HUD fit.
- **Post AA** (`post_aa.cpp`) sets an RT-sized viewport and filters the whole render target after the final composite draw. Whether that draw goes through the sprite batcher (and so through the backdrop rule) was not checked. Its pixel shader is the game's, and its quad already covers the full screen.
- **HDR add-on:** RenoDX upgrades targets whose aspect matches the back buffer (`addon.cpp`). In full view the scene targets have the back buffer's shape at every ratio. With the old letterbox, a 16:10 back buffer had 16:9 scene targets.
- **ImGui overlay:** draws on its own and is unaffected.
- **Our own pause-map, briefing and PS2-map code** (`ps2maps.cpp`, `controls.cpp` and others) draws nothing in screen space. A grep of `src/` for the canvas constants, the resolution getters and `SetViewport` finds only `post_aa.cpp`, `movie_filter.cpp` and `resolution.cpp`. These screens are the game's own sprites, so they follow the HUD fit.
- **FOV and the camera object:** the FOV and aspect change only the stacked arguments of the projection call. The camera object keeps the stock FOV, so anything that sizes or culls from it is unchanged. That includes `FUN_00412350`'s `+0x258` = (width / 2) / tan(...), which grows with the width. This is unverified at 16:10 and at `fov_scale > 1`.
- **Unverified in game:**
  - the pause map: a 3D view inside the menu. It probably goes through the clip rect and the menu-lens rule [conjecture];
  - the briefing screens;
  - the minimap;
  - 2-player split screen;
  - 32:9 at 5120x1440: draw distance, crowd LOD and memory.
