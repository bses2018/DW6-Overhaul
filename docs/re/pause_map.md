# Pause-menu map on maps 24-28 (2026-12-18)

User report: on the new maps the pause menu's map page shows nothing, neither the map nor the player
marker. Stock maps work. Static analysis only (DW6_WIN.exe, Ghidra + `text.asm`).

## 1. What the pause map is

The pause map is **the same 3D briefing battlefield as the preparation OVERVIEW**: the briefing object
`[0x75C450]`, loaded by `FUN_0048b890` (ps2_maps.md §10). It is drawn through a map-view sub-object at
`menu + 0x16780` of the camp/pause menu `[0x75C5EC]` (0x75000 bytes). [proven]

| Step | Address | What it does |
|---|---|---|
| create | `FUN_005f8d30` → `FUN_005f98d0` | Allocates `[0x75C5EC]`, then stores `[menu+0]` = flow+0x694, **`[menu+4]` = flow+0x6AC (the true battle map, 0x5F98F0)** and `[menu+8]`. Then it calls `FUN_0048b890` (eax = `[0x75C450]`), which loads the briefing set. X-BRIEF serves maps 24-28 through host map 1 (the log shows "briefing set: own (5 of 5 files)" for all five). [proven] |
| open | `FUN_005f8e30` (eax = mode, arg = menu; called from 0x40AA82 and 0x40CA99) | Sets `[menu+0xC]` = mode (0 = preparation, 1/2 = pause [inferred from the menu item lists in `FUN_005f9930`]), then calls **`FUN_005f3710` (ecx = menu+0x16780, eax = menu)** at 0x5F8EC7. [proven] |
| map-view init | `FUN_005f3710` | `view+0xD24` = `0x754C00[map].w * 0.5`, `view+0xD28` = `0x754C00[map].h * 0.5` (map = `[menu+4]`; reads at **0x5F3720** `mov ecx,[eax*8+0x754C00]` and **0x5F372D** `mov edx,[eax*8+0x754C04]`). These are the map centre, in briefing units (world / 100). It also sets distance +0xD2C = 1200, height +0xD30 = 500, yaw +0xD34 = π/8 (0x3EC90FDB), target offset +0xD3C..+0xD44 = 0, then `FUN_005f3260`. [proven] |
| input | `FUN_005fa0f0` (from `FUN_005fab20`, the map page state) | Right stick (0x75BF10 / 0x75BF08, stride 0x140) and keys: yaw `menu+0x174B4` (= view+0xD34) ± 0.01227; distance `menu+0x174AC` (= view+0xD2C) ± 12, clamped 600..1200; height `menu+0x174B0` (= view+0xD30) ∓ 26, clamped 500..1800. Input only, no drawing. [proven] |
| per frame | 0x5F93E8 (menu update) → `FUN_005f3a70` (eax = menu+0x16780) | Animates the view, then `FUN_005f29f0` and `FUN_005f3f90`. [proven] |
| camera | `FUN_005f29f0` | eye = **centre (D24, D28)** + (dist·cos/sin(yaw), height) + target offset; look-at = **centre** + target offset (`FUN_00662b90` / `FUN_00662bc0` / `FUN_00663240`). [proven] |
| draw | `FUN_005f3f90` | `FUN_0048bca0([0x75C450], view+0xDAC)` draws the ground and base slabs. Then `FUN_005f3e50` runs over the marker arrays (`FUN_005f31f0`: groups at view+0x3F4 / 0x7E4 / 0xBD4 / 0xC0C / 0xCEC, stride 0x1C), and `FUN_0048c9b0` flushes. [proven] |
| markers | `FUN_005f3e50` | Marker at (x·0.01, HIMP height, z·0.01): `FUN_0048cb50` samples the HIMP, `FUN_0048c910` draws. Markers sit at absolute briefing coordinates; only the camera uses the centre. The preparation pan `FUN_005f3060` subtracts the centre (0x5F3164 / 0x5F31A9). [proven] |
| marker records | `FUN_005f3260` (from `FUN_005f3710`, 0x5F37F9) | Officer markers: 3 forces × 36 entries, with officer ids from menu+0x88 (count) / +0x94 (list). Each position is the battle-state officer record `[0x75C430] + 0x2A0 + id·0xF8` (+0x18 x, +0x20 z, +0x3C kind). Players are menu+0x74 / +0x78 (< 0x50): one marker each from the same records, plus (modes ≠ 0 only, i.e. in battle) a kind-5 **player marker** whose position and yaw come from **`FUN_004e7700`** (eax = officer index, edi = out). That is the live actor's +0x14 position and +0x28 yaw via `FUN_004e76a0`, or the 0x260EC + i·0x20 record of `FUN_0060e550` when battle flag bit 18 is set. **No map-keyed read and no use of D24/D28.** [proven] |

No LINKDATA entry is computed here. The only files are the five briefing families (0x314/0x326/0x338/0x34A/0x35C +
map) loaded by `FUN_0048b890`, which X-BRIEF already handles. `FUN_0048bca0` uses `[obj+0x4340]` (= 1 for a served
new map), whose special cases are maps 0, 2, 3, 7, 10, 12, 13 and 14 only. Its other indexed reads
(0x48BD74 `cmp ebx,0x14`, 0x74EC18) are keyed by base index, not by map. [proven]

## 2. Cause: table 0x754C00 has 18 rows [proven]

`0x754C00` (.data) is `f32 {W, H}[18]`, the map extent in briefing units. Rows 0-17:

| map | W, H | map | W, H | map | W, H |
|---|---|---|---|---|---|
| 0 | 640, 640 | 6 | 800, 800 | 12 | 800, 640 |
| 1 | 800, 800 | 7 | 800, 800 | 13 | 800, 960 |
| 2 | 640, 640 | 8 | 800, 800 | 14 | 800, 800 |
| 3 | 800, 800 | 9 | 800, 640 | 15 | 640, 640 |
| 4 | 800, 960 | 10 | 800, 800 | 16 | 800, 800 |
| 5 | 640, 800 | 11 | 800, 800 | 17 | 960, 800 |

On all 18 maps, every row equals the minimap row's cell grid (0x753B70 +0x14/+0x18) × 2.5, which is also (HIMP w-1)·10, (h-1)·10 of
`S##-HeightMap.bin` (checked with `pm/mm.py` and `pm/h.py` in the scratchpad). [proven]

Past row 17 the read lands in unrelated float constants (0x754C90: 2π, 2^-23, FLT_MAX, 1/96000, 0.00025, 0.001,
0.004, repeating), so the map-view centre becomes:

| map | row read | centre |
|---|---|---|
| 24 | (0.001, 0.004) | ≈ (0, 0): the camera looks at the map's corner |
| 25 | (2π, 1.2e-7) | (3.1, 0): corner |
| 26 | (FLT_MAX, 1.0e-5) | (1.7e38, 0): the camera is far off; nothing is drawn |
| 27 | (0.00025, 0.001) | corner |
| 28 | (0.004, 2π) | corner |

These centre values come from the exe's file bytes. No direct-address store into 0x754C90..0x754CFF exists in
`.text` (every operand there is a read), so they are constants [proven for direct operands]. On Tong Gate (26) the
camera ends up near 1.7e38, so the view is empty: no ground and no markers, as reported [high]. On the other four,
the camera orbits the (0, 0) corner at 6,000-12,000 world units, so at most a corner of the map is in view,
off-centre [inferred for the visual result]. The same object and table serve the preparation OVERVIEW (mode 0), so it shows the same fault
[inferred]. ps2_maps.md §10.1's "none of `[0x75c5ec]+4`'s readers checked has a map-bound table" missed this
reader.

The only references to 0x754C00..0x754C8F in the exe are these two disp32s (file scan for every dword in that
range: hits at 0x5F3723 and 0x5F3730. The one other hit, 0x754C20 at VA 0x71D931, falls inside a string). 0x754C90+ is
read elsewhere (0x6DFDE0..), so the table cannot be extended in place. [proven]

### 2.1 Other indexed tables in the menu module (0x5E0000-0x5FFFFF) [proven for the bounds]

A scan of every `[k*reg + 0x6xxxxx/0x7xxxxx]` operand in the module found no other map-keyed table:

| Operand | Table | Index |
|---|---|---|
| 0x5F3720 / 0x5F372D | 0x754C00 | **map** (this bug) |
| 0x5F262C | 0x7222F8 | a 0/1 toggle (`[edi+0xE008]` + 1 mod 2) |
| 0x5FC069 | 0x750940 | name id, bound `cmp edi,0x3E` |
| 0x5E946F, 0x5F4298 | 0x750558 | weapon names (weapon_ui.md) |
| 0x5E439F, 0x5EE38A | 0x70EB6C | bound `cmp eax,0x31` |
| 0x5E53B8 | 0x74FCB0 | bound 0xC1 |
| 0x5E95FC / 0x5E9613, 0x5F0385 / 0x5F039B | 0x750168 / 0x7500E8 | bound 0x20 |
| 0x5E9734, 0x5F04A7 | 0x70E9B0 | loop counter |
| 0x5EB2D0 / 0x5EB320 / 0x5EB3D7, 0x5EB366 | 0x716D80, 0x716E50 | bound `cmp ecx,0x28` (scenario-sized, not map; not followed further here) |
| 0x5EB414 etc., 0x5EB67B / 0x5ECF57 | 0x74F3C8, 0x74F9F0 | scenario tables (scenario_port.md, battle_ids.md) |

`ps2maps.cpp` has no relocation or site for 0x754C00 (its `kRelocs` and `kSites` were checked).

## 3. Fix (DLL, `ps2maps.cpp` style)

Relocate the table, as T-MINIMAP is:

```cpp
constexpr uintptr_t kTabBrSize = 0x754C00;  // f32 {W, H}[18] world/100 extent; FUN_005f3710 map-view centre
float g_brsize[kMapSlots][2];
constexpr Disp kBrSizeSites[] = {{0x5F3723, 0x754C00}, {0x5F3730, 0x754C04}};
    RELOC("T-BRSIZE", kTabBrSize, g_brsize, kBrSizeSites),
// BuildTables():
std::memcpy(g_brsize, reinterpret_cast<const void*>(kTabBrSize), 24 * 8);  // rows 0-17 + the vanilla
                                                                             // overrun bytes for 18-23
for (int n = 0; n < kNewMaps; ++n) {
  g_brsize[kFirstNewMap + n][0] = kNew[n].mm_w * 2.5f;
  g_brsize[kFirstNewMap + n][1] = kNew[n].mm_h * 2.5f;
}
```

Rows 24-28 (from the NoEnter grid, matching the built HIMP headers 81×65, 65×65, 81×65, 65×81, 81×81):

| map | W, H |
|---|---|
| 24 | 800, 640 |
| 25 | 640, 640 |
| 26 | 800, 640 |
| 27 | 640, 800 |
| 28 | 800, 800 |

The 24-row memcpy is deliberate and differs from the other tables, which copy `kVanillaMaps` rows and set row 23 from
row 0: the exe has only 18 real rows, so rows 18-23 keep the exact bytes a vanilla overrun read. Rows 18-22 (Challenge arenas) keep the vanilla bytes. They have no briefing set (FUN_0048b890 skips map > 17).
`tools/re/verify_ps2maps.py` should pick up the new `Disp`s and recheck that no other operand points into
the old range.

**No assets need building.** The view draws only the briefing set (`S##-Briefing*.bin/.g1t`,
`S##-HeightMap.bin`, built by `tools/stage/briefing.py` and already served). The marker heights come from the
HIMP. The minimap (`mmNN.lzp`) is not used here.

## 4. Open

- Untested in game. After the fix, check that the preparation OVERVIEW and the pause map are centred on all five maps
  and the player marker sits on the terrain.
- Prediction to check: the preparation OVERVIEW (same object, mode 0, same `FUN_005f3710`) is equally empty on Tong
  Gate today. If it looks right there, the table is not the whole story.
