# Porting the five PS2-only maps to PC: feasibility study

Static analysis only, 2026-12-12; the prop pairing and the layout prototype (§6) the converter for the PS2-only props (§7), the terrain compiler (§8) and the remaining per-map files (§9) were added on 2026-12-13. Nothing was run in the game. The maps are Jiang Dong (k = 23), He Bei (24), Tong Gate (25), Ru Xu Kou (26) and Jie Ting (27). PS2 entry ids are in [ps2_census.md](../formats/ps2_census.md#the-five-new-stages). The PC loaders and archive ids are in [stages.md](stages.md#2-per-map-file-families-and-their-loaders).

Format mappings were tested against maps that exist on both versions wherever a test was possible; rows marked "not compared" or "—" were not tested. Hu Lao Gate (1) and Chi Bi (7) were the main test cases; 0, 4, 9, 12, 13, 17, 21 and 22 were spot-checked.

## Tools (standard library only, `python -I`)

| Script | What it does |
|---|---|
| `tools/stage/terrain.py` | PC `stageNN.sdf` chunk reader. PS2 heightfield reader (geometry entry part 0). OBJ export in PC world units. PS2↔PC height fit. PS2↔PS2 and PS2↔PC terrain similarity. Exact terrain-piece reuse search (`reuse`). |
| `tools/stage/ps2_geom.py` | PS2 geometry pack: part table, part-3 model table and VIF decoder, a model sheet as OBJ, and geometry-only model reuse (`georeuse`). |
| `tools/stage/reuse.py` | Texture-bank TIM2 reuse and byte-level model reuse between stages. |
| `tools/stage/ps2_families.py` | STEP, `ACT `/`POIN`/`Opl2` placements, WinCamera transform, area/alg identity, minimap, texture bank, and per-map counts. |
| `tools/stage/pc_stage.py` | PC `S##-Opl2.bin` parser and writer (byte-exact round trip on all 23 maps), KLDM packs, G1M stats (vertex/index counts, material textures), `COLK` split and build. |
| `tools/stage/pairing.py` | PS2 part-7 instance decoder. PS2 group → PC placement matching on the shared maps (`base`), leave-one-map-out validation (`holdout`), and the pairing tables for maps 23-27 (`new`). |
| `tools/stage/stage_layout.py` | Prototype: writes a PC object layout (Opl2, merged ModelH/M/L/C/R, Coll, G1T) for a PS2 map, plus `--verify` against a real PC map. On maps 23-27 it also places the converted PS2-only props (§7). |
| `tools/stage/sdf.py` | PC `stageNN.sdf` parser, writer and loader-invariant checker (`test`: byte-exact round trip on all 37 stock files; `check FILE`) (§8). |
| `tools/stage/sdf_compile.py` | SDF compiler: `stock N\|all` rebuilds stock maps from their own heights for validation; `ps2 K` / `new` compile maps 24-28 from the PS2 heights with a PC donor's layers and blend data (§8). |
| `tools/stage/stage_cells.py` | Cell files (NoEnter, Slope, SoukaArea, SlopeCell, BurnedCell, step) for maps 24-28 from the PS2 walk codes and STEP, plus their validation on the stock maps (§9). |
| `tools/stage/stage_logic.py` | Ground g1t copies, area, alg, Act, WinCamera, gimmickpac, sndstg and the per-map `files.tsv` (§9). |
| `tools/stage/minimap.py` | `mmNN.lzp` writer (LZP2-wrapped RGBA8 G1T) and its validation (§9). |
| `tools/stage/stage_water.py` | PC water (`Opl2w` + `ModelR`): reader, writer and stock check (17 maps, 1,478 G1Ms byte-exact). Builds Tong Gate's water from PS2 sheet 180, and validates it (§11). |
| `tools/stage/stage_wet.py` | Shallow water of maps 24-28 from the PS2 STEP wet codes: bodies, BurnedCell bit 3, carve; validated on the stock maps (§13). |
| `tools/stage/ground_paint.py` | Ground blend maps, SDFC/SDFT and low bake of maps 24-28 painted from the PS2 STEP and briefing ground (§13). |
| `tools/stage/stage_setpieces.py` | Ru Xu Kou's ships and rockslide as 72xx show / hide gimmicks (hooked into `stage_layout.build`), the PS2 part-11 Act table decoder (`ps2act`) and a validator (§21). |
| `tools/stage/ps2_props.py` | PS2-only props → PC: stage G1M writer (H/L/C), `COLK` entries, DXT5 textures, sec4 records. Also the self-tests against stock data, the texture-link proof, a validator for the written files, and OBJ export (§7). |

The prototype outputs are in `extracted/port/stage/`:
- PS2 and PC terrain for map 1 and map 7, in the same space: `ps2_stage01_terrain.obj`, `pc_stage01_terrain.obj`, `ps2_stage07_terrain.obj`, `pc_stage07_terrain.obj`.
- Tong Gate terrain: `ps2_stage25_terrain.obj`.
- Tong Gate's 222 object models laid out on a grid: `ps2_stage25_models.obj`.

## Summary

- **Terrain on both versions is a regular heightfield.** PS2 uses a 500-unit grid. PC uses a 250-unit grid over the same area. Only the rows are stored in opposite order; the world transform is otherwise exact.
  - The PC ground of the 18 base maps is the PS2 ground, resampled to 2× (mostly smoothed) and locally re-sculpted. Correlation is 0.90-0.999, with no xz shift on any of the 8 maps tested.
  - A converted PS2 heightfield is therefore exactly the kind of data the PC terrain format holds.
- **The five maps are original terrain.** No piece of their ground occurs in any other map, in any orientation or shift. The tool does detect the two known reuses:
  - Challenge HAVOC (21) is 74% Chi Bi.
  - Challenge SPEED RUN (20) is 66% Cheng Du.

  So the earlier 0.58 STEP similarity between Tong Gate and map 21 was noise.
- **Their props and textures are mostly shared.**
  - 86-95% of each new map's object models have geometry identical to a model in a base map. Only 10-21 models per map are unique.
  - 60-76% of their textures are byte-identical to textures in base-map banks.
  - About 50 of them are a common pool found in 5 or more banks. Only two maps have a clear donor: He Bei takes 79 of its non-common textures from Hu Lao, and Jiang Dong takes 23 from Jing. Tong Gate, Ru Xu Kou and Jie Ting have none.
- **The PS2 prop → PC model pairing is proven statically (§6).**
  - PS2 part 7 is the instance list, and one PS2 instance group is one PC `Opl2` model.
  - On the 23 shared maps, 25,289 of 31,528 PS2 groups (80%) sit within 2 units of a PC placement with the mirrored rotation.
  - Leave-one-map-out prediction:
    - The "confident" class (≥ 80% of votes for one PC asset) is 93.8% correct.
    - The other picks are about 49% correct.
    - End to end, about 67% of the rebuilt placements on S01/S07 are the exact PC asset.
  - On the five new maps:
    - The confident class covers 52-66% of the placed PS2 groups.
    - With likely and ambiguous picks included, 88-95% get a PC model.
    - Only 61 distinct meshes (about 23,000 vertices) have no PC counterpart. That count used a decoder that drops each model's last chunk (§7.2); the converted meshes have 14,020 triangles (14,122 with Tong Gate's sheet 180).
  - **The PS2-only props are now converted (§7).** 62 of the 63 unpaired groups, 493 instances in all, become PC models with mesh, normals, collision and their real PS2 textures. Every PS2 group of the five maps now has a placement except Tong Gate's water-like sheet 180, left out by default (§7.6). The PS2 per-chunk texture index → bank link is proven.
  - A prototype writes the full PC object file set for each new map. It is byte-exact when it rebuilds a PC map from that map's own data.
- **Most other families convert directly or are derived from the terrain.** The exceptions are the PC-only cell masks, the minimap art and the briefing, which must be generated or rebuilt.
- **The hard part is the engine, not the data.** New map ids have no archive slots. The 23-entry tables need relocating and code patches. Ids for map ≥ 23 and scenario ≥ 50 alias real entries such as `algo/algdata.bin`. A DLL resolver therefore has to work per loader call site; it cannot work per id.

## 1. PS2 stage data per family, and the PC equivalent

The world transform PS2 → PC is `x_pc = x`, `y_pc = −y`, `z_pc = rows·500 − z`, where `rows` is the PS2 grid height (160 for k = 1). It is confirmed in three ways:
- It reproduces the PC `WinCamera##.bin` exactly on 11 maps.
- It puts PS2 `ACT `/`POIN` points on PC `Opl2` placements.
- It is the best fit of the PS2 heightfield onto the PC SDF (§3).

In grid form, PC cell (R, C) = PS2 cell (rows−1−R//2, C//2).

| Family | PS2 entry, format | PC equivalent | Shared-map test | Verdict |
|---|---|---|---|---|
| **Terrain** | Geometry entry 1032+k, OFS part 0: `u32 cx, cz, 0, 0, 0x30014, 0`, then (cx+1)(cz+1) × 24-byte vertices `{rgba2, f32 y, 0, 0, u32 flags, rgba}`, then a 912-byte texture-patch table | `stage/ground/stageNN.sdf` (`SDFV` heights, see §2) | k7: r = 0.999, y_pc = 0.999·(−y_ps2) + 5, rms 76 at co-located vertices. k1 r = 0.987; k4 0.992; k13 0.981. | **Convert** (2× upsample, re-quantise to 12 bits) |
| **Object models** | Part 3: a table of 48-byte records `{off, 0, flags, 0, bbmin[4], bbmax[4]}`, then VIF streams. Each batch is `UNPACK V4-32` {tex id + GIFtag (PRIM 0x7C strip / 0x7B list, REGS 0x412)}, `V3-32` positions, `V4-32` vertex colours, `V2-32` UVs. Rigid, model space, y down. All decoded models fit their bbox (k1 230/230, k7 218/218, k25 209/209; empty slots have offset 0). | `stage/obj/S##-ModelH/M/L/C/R.bin` (`KLDM` = concatenated G1M, LOD H/M/L; R is often a 16-byte empty pack) + `S##-Model.g1t` | Decoder written; Tong Gate sheet exported | **Convert** the 10-21 unique ones; **borrow** the rest (§4) |
| **Object placement** | **Decoded (§6).** Part 7 is a list of groups, each a 48-byte header {world bbox, count, kind, …} followed by count × 144-byte instances {world bbox, 3×3 rotation, translation, rotY, part-5 collision offset, **part-3 model index**, flags, colour}. A spatial index follows the groups. Part 1 is a 24×24 sector index. Base structures are in `ACT ` (1060+k) and `POIN` ARCH/CORP (1088+k): 32/28-byte `{id = base<<8\|part, 0, rotY, 0, x, y, z}`. | `S##-Opl2.bin` (`MDL `: model table + placements `{pos, rot, group = base·100+part or −1, model}`) | ACT k1: 183/230 positions on an `Opl2` placement, 80 with the exact group; POIN CORP 100%, ARCH 24/37. Part-7 instances: 1,191 of 1,399 (k1) and 1,154 of 1,253 (k7) lie within 150 units of an `Opl2` placement, mostly scenery (group −1). | **Convert.** One PS2 group = one PC `Opl2` model: same position, ry_pc = −ry_ps2, model axes (x, −y, −z). 80% of groups land on a PC placement over 23 maps. The pairing table and an `Opl2` writer exist (§6). |
| **Object collision** | Part 5, per instance: a triangle soup or a cylinder primitive (§7.2). Parts 6 and 7 hold world-space pieces. | `S##-Coll.bin` (`COLK`, fully derived from the `ModelC` G1M, §7.3) | `Opl2` sec4 word 3 indexes both `ModelC` and `Coll`, so paired PC models bring their own collision (§6). PS2 part 5 = PC `ModelC` on 463 of 1,254 twins; the rest are PC remakes. | **Borrow** for paired props; **converted** from part 5 for the PS2-only ones (§7) |
| **STEP** (surface) | 1144+k: `STEP`, u16 w, h, 8 zero bytes, 1 byte per cell | `stage/cell/S##-step.bin` (`PETS`, 2× per axis) | Row flip. Match k1 0.88, k7 0.88, k22 1.00 (all maps: 0.14-1.00, pooled 0.59, §9.4). The PC adds codes 0x33/0x55. | **Convert** (done, §9). Tong Gate's `step2` (1174) has no PC slot pattern (only maps 2 and 12 have `step2`). |
| **`slop`** | 1116+k: `slop`, 1, w, h, 4 bits per PS2 cell (sparse direction flags) | `S##-SlopeCell.bin`, `stageNN-Slope.celbin` (u16 w, h + 1 byte per PC cell, 0 blocked / 1 walk / 2-5 slope direction) | No clean mapping | **Superseded (§9, §18.2):** stock SlopeCell = NoEnter ∪ this grid (3 bits per cell, two cells per byte; `stage_cells.ps2_slop`). The build uses SlopeCell = NoEnter from the PS2 walk codes, because the steep-cell rule does not help with PS2 heights. `Slope.celbin` is never loaded. |
| **Walk masks** | **Found (§9.2):** the last rgba byte & 0x7F of each part-0 vertex is the walk code 0-5 (stock NoEnter agreement 0.963 pooled). | `stageNN-NoEnter.celbin`, `-SoukaArea.celbin`, `S##-BurnedCell.bin` | — | **Convert** NoEnter; **author** SoukaArea (all 1); **derive** BurnedCell bits 1/2 from `Coll` (§9) |
| **AI / area** | `alg` 129+k, `area` 37+k | `algo/algNN.bin`, `area/areaNN.bin` | area 20/23 byte-identical; alg grids are row-flipped (0.93/0.96 after the flip, §9.4) | **Copy** area, **convert** alg |
| **Gimmicks** | `gimmickpac` entry 11, sub-file k (1,720 B) | `common/gimmickpac.bin` (TBL of 23) | 19/23 identical | **Append** 5 sub-files |
| **Act table** | None | `stage/action/S##-Act.bin` (4-byte records) | — | **Author** (16-byte minimum, like S01) |
| **Textures** | 1004+k: `u32 n`, n × 16-byte records, n TIM2, all 4-bit, mostly 128² (max 256²); 89-131 per map | `S##-Model.g1t` (k1: 306 DXT5, mostly 256²); `stageNN.g1t` (12 ground layers 512² + maps); `stageNNlow.g1t` (one 2048² bake) | 60-76% of new-map textures exist in base banks (§4) | **Convert + upscale** the 29-49 new ones per map; take PC versions of shared ones |
| **Sky / env** | Geometry part 4 (3,136 B light/fog table), parts 9-10 (24×24 light grid) | `stage/env/stg_env.bin`: 10 presets × 256 B. The preset per map is a code switch in `FUN_0049bfc0` (0:0 1:2 2:4 3:1 4:5 5:1 6:6 7:5 8:4 9:3 10:8 11:7 12:3 13:7 14:9 15:0 16:4 17:5 18:0 19:1 20:4 21:5 22:4). Sky textures are shared. | — | **Borrow** a preset (default 0 needs no patch; any other needs a patch to the switch) |
| **Minimap** | 976+k: 256² 8-bit grey TIM2, top-down | `ui/minimap/mmNN.lzp` (G1T 512² RGBA atlas, 1 px per PC cell, stylised) | Same layout, no flip; colour r ≈ 0 because the PC art is redrawn | **Rebuild** (generate from height + `NoEnter` + bases) |
| **Briefing** | 920+k: per-base VIF meshes (1/100 scale). 948+k: 256² TIM2 + mesh + 20×20 height grid. | `stage/briefing/S##-BriefingBase/Ground.bin/.g1t`, `-HeightMap.bin` (`HIMP`, rows/4+1, bytes, scale 10) | Height grid against `HIMP` r 0.37-0.93 | **Built (§10):** `briefing.py` rebuilds the set from the PS2 data and the SDF. The gates `map < 18` are bypassed by serving it through map 1's entries (X-BRIEF). |
| **Camera** | 889+k: 24 × i32 | `action/location/WinCamera##.bin` | Transform reproduces PC exactly | **Convert** |
| **Sound** | No per-map block | `sound/sndstg/sndstgNN.bin` (ambient emitters) | — | **Borrow** the 24-byte empty file (maps 0, 1, 18, 19, 22) |
| **Scenario** | 65+n (n = 50, 52, 53, 56, 57, 58) | `scenario/NNsn_e.bin` (same 11-section TBL) | See [stages.md §4](stages.md#4-battle-definition) | **Convert**: PS2 officer ids ≥ 43 become id − 2; PS2 ids 41-42 have no PC record and need substitutes |

Counts for the new maps (from `ps2_families.py counts`):

| k | Map | PS2 grid → PC | ACT bases/parts/SIEG | POIN ARCH/ENGI/CORP/LADD | TIM2 | Models (unique geometry) |
|---|---|---|---|---|---|---|
| 23 | Jiang Dong | 160×128 → 320×256 | 9/69/0 | 26/24/12/26 | 119 | 160 (12) |
| 24 | He Bei | 128×128 → 256×256 | 12/81/17 | 32/33/17/37 | 131 | 234 (11) |
| 25 | Tong Gate | 160×128 → 320×256 | 9/73/14 | 27/32/14/29 | 125 | 209 (12) |
| 26 | Ru Xu Kou | 128×160 → 256×320 | 9/84/0 | 21/28/13/27 | 89 | 129 (13) |
| 27 | Jie Ting | 160×160 → 320×320 | 13/114/0 | 40/36/20/40 | 115 | 146 (21) |

## 2. What the PC needs per map

### `stage/ground/stageNN.sdf`: a chunked heightfield terrain, not a G1M

The loader is `FUN_004a9e30`. It reads the chunks in this order:

| Chunk | Content |
|---|---|
| `SDF_0050` | Total size, 0x14 |
| `SDFL0020` | 0, `dyn` (the second word; not a far flag, see §8), 0x200, 0x200 (blend texture size; 0x80/0x100 on small maps), cells x, cells z, **f32 cell size 250.0**, **patch vertices 33** (32-cell patches), **LOD count 2**, **f32 height scale**. The height scale is stored at terrain +0x7C; `FUN_004a9320` multiplies the u16 height by it. |
| `SDFX0010` | n ground layers (12 on large maps): `{f32 u tile, f32 v tile, 0x100, layer}` |
| `SDFT0010` | One record per 32×32 patch (100 on a 320² map): the layer ids used by the patch |
| `SDFB0010` / `SDFM0010` | Blend-map header (1024², n layers) and material floats |
| `SDFC0050` | 2 bytes per cell (blend/paint data) |
| `SDFV0010` | `u32 n = (cx+1)(cz+1)`, then `{u32 height 0-4095, f32 normal[3], u8 rgba}`. World y = height × scale, and the scale is chosen so that 4095 = the map maximum (k1: 1.903 × 4095 = 7,792 against a PS2 maximum of 7,757). All five new maps have flipped heights from 0 to their maximum (10,150-17,034), so they fit with no rebasing. |
| `SDFI0010` × (patches × 6) | `u32 count, u32 flag` then u32 **local** indices (0-1088 in the 33×33 patch), stored as u16 by the loader. The loader loops levels outermost (SDFL says 2). Per level it reads, for every patch, two lists (`FUN_004a9620`), then one more list per patch (`FUN_004a9720`). That gives 2 × 3 × 100 = 600 on a 320² map. On k1 the first level averages 575 strip and 53 list indices per patch, and the second 1,480 and 14. Counts vary per patch (836, 892, 770 …), so this is a **height-adaptive** triangulation. It differs on every map, even between maps of the same size. |

**Consequence** (superseded by §8, where the compiler, the third list = skirt and the engine limits are settled): a new SDF must be compiled, not patched. The simplest valid output emits a full regular grid strip per patch and level, with no decimation; a full 33×33 strip is about 2,200 indices, close to the 2,790-2,905 already seen. The role of the third list per patch (112-248 indices; probably edge stitching) must be understood first. The engine's index-buffer limits are unknown, so that is a risk. `stageNNfar.sdf` is optional: the per-map "has far terrain" flag at 0x74EB5C is 0 for maps 0, 2, 9, 12, 16 and 18-22 (read from the exe bytes).

### Other per-map PC files

| File | Notes |
|---|---|
| `stageNN.g1t` | Ground layers |
| `stageNNlow.g1t` | One 2048² baked ground image |
| `stageNNfar.g1t` | Far terrain; skipped when the far flag is 0 |
| `S##-ModelH/M/L/C/R.bin` | `KLDM0060`, u32 count, two-letter tag, then concatenated G1Ms. A 16-byte pack is empty. S22 ships an empty M and R; L and C are real on every map. |
| `S##-Model.g1t` | All object textures |
| `S##-Opl2.bin` | Five sections (layout in `pc_stage.py`): model table, placements, model → parts (sec3), parts → H/M/L/C indices (sec4), and global object slots → ModelH (sec5) |
| `S##-Opl2w.bin` | Optional; water placements |
| `S##-Coll.bin` | `COLK` collision |

### Minimum viable set for a loadable map

This set is inferred from the Challenge maps 18, 19 and 22, which are the smallest real families. It has not been tested in game.

| Group | Files | Source |
|---|---|---|
| **Ground** | `stageNN.sdf`, `stageNN.g1t`, `stageNNlow.g1t` | Compiled (§2); layers can be borrowed |
| **Objects** | `S##-ModelH.bin`, `S##-Model.g1t`, `S##-Opl2.bin`, `S##-Coll.bin`, plus `ModelM/L/C/R` | M and R can be 16-byte empty packs, as on S22. Every map ships a real L and C (C is probably collision or culling geometry), so provide them until tested. |
| **Cells** | `S##-step.bin`, `SlopeCell`, `BurnedCell`, `stageNN-NoEnter/Slope/SoukaArea.celbin` | All the size of the PC grid. Derived from the converted data. |
| **Logic** | `area/areaNN.bin`, `algo/algNN.bin`, `S##-Act.bin` (16 B), `WinCamera##.bin`, `gimmickpac` sub-file | PS2 copy or convert |
| **UI and sound** | `ui/minimap/mmNN.lzp`, `sound/sndstg/sndstgNN.bin` (24-byte empty) | Rebuild / borrow |

Not needed:
- `stageNNfar.*`.
- The briefing set (gated `map < 18`). Without it a new map shows its donor's briefing; with it, X-BRIEF serves the new set through map 1's entries (§10).

These can be borrowed without change:
- Shaders: `stage/shader/*.g1s` are global, not per map.
- Sky: `stage/env/*.g1t`, `stg_env.bin` preset 0.
- Water: `StreamWater.g1t`.
- `stageNNfar.g1t` is not needed at all when the far flag is 0. Every copy is 710,036 bytes, and 8 of them are byte-identical.

That makes **23 archive entries per map**: 3 ground, 8 object, 6 cell, 4 logic, 2 UI/sound. Briefing adds 5 and `Opl2w`/far files are optional. For all five maps that is about 115-140 entries, plus 6 scenarios and 5 `btl` banners.

## 3. Geometry prototype: Hu Lao, Chi Bi and Tong Gate

`terrain.py fit k` compares every PC vertex with the bilinear PS2 surface after the transform above:

| Map | PS2 → PC grid | Best shift | r (full res) | y_pc = a·(−y_ps2) + b | rms co-located / in-between vertices |
|---|---|---|---|---|---|
| 7 Chi Bi | 161² → 321² | 0, 0 | 0.998 | a 1.004, b −16 | 77 / 133 (126 if the PS2 grid is smoothed first) |
| 1 Hu Lao | 161² → 321² | 0, 0 | 0.987 | a 0.982, b 76 | 224 / 179 (175 smoothed) |
| 4 Guan Du | 161×193 → 321×385 | 0, 0 | 0.992 | a 0.995, b 25 | 207 / 147 (143 smoothed) |
| 13 Yi Ling | 161×193 → 321×385 | 0, 0 | 0.981 | a 0.977, b 88 | 255 / 173 |
| 21 HAVOC | 129×161 → 257×321 | 0, 0 | 0.995 | a 0.998, b 18 | 190 / 169 |
| 17 Wu Zhang | 193×161 → 385×321 | 0, 0 | 0.968 | a 0.941, b 397 | 504 / 311 (271 smoothed) |
| 0 Yellow Turban | 129² → 257² | 0, 0 | 0.962 | a 0.892, b 486 | 415 / 333 (302 smoothed) |
| 9 Jing | 161×129 → 321×257 | 0, 0 | 0.900 | a 0.786, b 1460 | 601 / 480 (453 smoothed) |

- **Transform:** identity in xz (the row flip is only storage order), y negated, scale 1. Every map aligns at zero shift.
- **Level of detail:** PC has 4× the vertices (250 against 500 units) and 12-bit heights. On 7 of the 8 maps the in-between PC vertices fit the PS2 surface *better* than the co-located ones. Fitting against a PS2 grid smoothed with a [1 2 1]² kernel lowers the co-located rms on 5 of the 6 maps tried (Hu Lao 223 → 175, Wu Zhang 500 → 271). So the PC ground is a smoothed 2× resample of the PS2 ground. Chi Bi is the exception: it was copied almost exactly (77 units; smoothing makes it worse, 126).
- **Local edits:** on Hu Lao the error is concentrated in a few 1/10-map blocks (up to 950 units rms), which means local re-sculpting by the PC team, not a global difference.
- **Jing and Yellow Turban:** the low fits (scale 0.79 and 0.89) are **unexplained**. Neither map has PS2 heights below zero, so clamping is ruled out. Smoothing helps (r 0.93 and 0.97), and the rest looks like broader re-sculpting.

**Tong Gate:** `ps2_stage25_terrain.obj`, 161×129 vertices, height 0-17,034 units after the flip. Its 222 models (209 with geometry) are in `ps2_stage25_models.obj`, on a 3,000-unit grid, in PC axes. Instance placement is not decoded, so the models are not yet positioned on the terrain.

## 4. Is any new map built from an existing one?

**Terrain:** no.
- `terrain.py reuse` searches every exact local shape (8×8-cell height differences) in all 8 orientations, at any shift and vertical offset.
- New maps: 0.4-3.9% scattered hits with no dominant shift.
- Calibration: HAVOC = 74% Chi Bi at one shift (×7,196), and SPEED RUN = 66% Cheng Du (×8,695).
- `simps2` full-grid correlation also tops out at 0.48-0.71, the same level as unrelated story maps.

**Models:** `ps2_geom.py georeuse` (positions and primitive type; texture ids ignored):

| Map | Models | Geometry found in a base map | Top source maps |
|---|---|---|---|
| Jiang Dong | 160 | 148 (92%) | Shi Ting 100, Jing 89, Wu 87 |
| He Bei | 234 | 223 (95%) | Xia Pi 159, Guan Du 153, Hu Lao 139 |
| Tong Gate | 209 | 197 (94%) | Guan Du 153, Xia Pi 136, Xu Chang 129 |
| Ru Xu Kou | 129 | 116 (90%) | Shi Ting 89, Han Zhong 84, Chang Ban 83 |
| Jie Ting | 146 | 125 (86%) | Shi Ting 86, Han Zhong 81, He Fei 77 |

Calibration: base maps score 72-95% too. The props are one shared kit; byte-identical blobs drop to 13-22% only because texture ids differ per bank.

**Correction (2026-12-13):** the earlier finding "PC bboxes match PS2 ones for only 15/230" compared single PS2 models with PC models. That was the wrong unit. A PC model is a whole PS2 group, in axes (x, −y, −z). For example, Hu Lao models 0 + 1 = S01 model 182, which has bbox (−272, −100, −366)…(261, 1005, 333) exactly. Matched pairs agree on at least 5 of the 6 bounds in 54% of cases (13,769 / 25,289). The rest are PC remakes that are slightly larger, usually on one side. The pairing in §6 still comes from placements, and the bbox is used as a second metric.

**Textures:** `reuse.py tex` (pixel data):

| Map | Textures | Common pool (≥ 5 base banks) | In 1-4 base banks | New | Donor of the non-common ones |
|---|---|---|---|---|---|
| Jiang Dong | 119 | 53 | 37 | 29 | Jing 23 |
| He Bei | 131 | 12 | 80 | 39 | **Hu Lao 79** |
| Tong Gate | 125 | 54 | 22 | 49 | weak (Chi Bi 14, HAVOC 14, He Fei Castle 12) |
| Ru Xu Kou | 87 | 50 | 11 | 26 | weak (Guan Du 8) |
| Jie Ting | 115 | 61 | 12 | 42 | none |

So 26-49 textures per map are new.

## 5. Recommendation

All three routes share an **engine extension**. Design only:
- Relocate the 23/50-entry tables: 0x716A60/A94/AC8/B60/B94, 0x753B70, 0x74EB5C, 0x715660.
- Patch the inline per-map tables (`FUN_0058fc90`, `FUN_00591900`, `FUN_00598300`), the env switch in `FUN_0049bfc0`, and the `< 0x17` bounds.
- Add a side save.

**Archive design.** `base + map` for map ≥ 23 lands on the next family's entries, for example area(23) = 0xC9 = scenario 00. Scenario ids ≥ 50 land on `algo/algdata.bin` (251) and `alg00..`, and those are loaded in every battle. So the DLL **cannot** remap inside `FUN_00402270` by id. It must hook each per-map loader's `lea reg,[map+base]` (about 30 sites, listed in stages.md §2) and pass the pair (family, index) to a resolver. The resolver returns a real id below 1,572 or a virtual entry served from loose files. The estimate for this is 3-5 weeks and it is the largest risk; nothing is proven in game yet.

| Rank | Route | Work beyond the engine | Effort (5 maps) | Main risks |
|---|---|---|---|---|
| **1** | **(b) Rebuild from PC assets with the PS2 layout.** Ground from the PS2 heightfield. Props from the PC kit, matched through the shared-kit identity. **The pairing is now proven statically (§6):** placement decode, the pairing table and a merged object-file writer exist. The revised estimate is in §6.5. | SDF compiler (2-3 wk). ~~PS2 placement decode~~ and ~~pairing table~~ done. KLDM/G1M/G1T/COLK merge: prototype done; in-game validation remains (1 wk). Convert 61 meshes (2-3 wk). Review the ambiguous picks (0.5 wk). Cells, minimap, scenario per map (1 wk each). | **~11-14 wk** (+ engine; was 15-20) | Building the model correspondence; G1M material remap; generating `COLK` collision; SDFI index limits; ground layer painting (SDFT/SDFC semantics only partly decoded) |
| 2 | **(c) Host the new battles on similar PC maps** | Re-author scenario base and event coordinates onto the host map. Hosts supported by the texture data: He Bei → Hu Lao, Jiang Dong → Jing. The others are guesses (Tong Gate → Guan Du, Ru Xu Kou → He Fei, Jie Ting → Ding Jun). No new map ids, so only scenario slots are needed. | **~4-8 wk** (+ the scenario half of the engine work) | Wrong geography and gimmicks (Tong Gate gates and walls, Jie Ting hill); `algdata` alias for scenarios ≥ 50 still applies. Best as a first milestone: it exercises the same infrastructure as the seven PS2 scenarios on existing maps. |
| 3 | **(a) Convert PS2 geometry directly**, with upscaled textures | SDF compiler (2-3 wk). VIF → G1M converter for all ~880 models (3-4 wk). PS2 collision → `COLK` (2 wk). Upscale about 580 4-bit textures (579 in the five banks) (1-2 wk). Placement decode, cells, minimap (3 wk). | **~12-16 wk** (+ engine) | Visibly PS2-grade props (vertex-lit, 128² sources) next to the PC maps; no normal or specular data for the PC shaders. Its converter is still needed by (b) for the unique models. |

**Suggested order:**
1. The engine resolver plus route (c) for one battle.
2. The SDF compiler, first validated by round-tripping a PC map with its own heights.
3. Route (b) for Tong Gate.
4. The remaining four maps.

**Confidence:**

| Level | Claims |
|---|---|
| High | Formats and transforms for terrain, STEP, camera, ACT/POIN; asset-reuse figures |
| Medium | Minimum file set; SDF chunk semantics beyond `SDFL`/`SDFV`/`SDFI` |
| Low | Effort estimates (nothing was run in game) |

## 6. Prop pairing and the layout prototype (2026-12-13)

### 6.1 How a PS2 object becomes a PC model

- **PS2 part 7** (geometry entry 1032+k) is the instance list.
  - Each group is 48 bytes: {world bbox, u32 count, u32 kind, u32, u32}. It is followed by count × 144-byte instances: {world bbox (the part-5 collision bbox, transformed), 3×3 rotation rows, translation ×2, (0, ry, 0, 0), u32 part-5 offset, **u32 part-3 model index**, u32 flags, rgba}.
  - The model index is never out of range on any of the 28 maps.
  - Ids that point at empty part-3 slots are collision-only objects: invisible walls with 0 vertices.
  - Groups of kind 0x80000000 sit at the map origin. They are the same 4-6 templates on every map (spawned gimmicks). ~~On PC they correspond to the global object slots in `Opl2` sec5 and are not placed.~~ **Wrong (2026-12-14):** on PC the templates are ordinary `Opl2` models placed at (0, 0, 0). The layout did not copy them, and that crashed He Bei (§12).
  - After the groups comes a spatial index with no further instances (checked by pattern search on maps 1, 7 and 25).
- **One PS2 group = one PC `Opl2` model.** Group members are the PC model's sec3 "parts".
  - PC placement position = (t0.x, −t0.y, rows·500 − t0.z).
  - ry_pc = −ry_ps2. On PC, x and z rotation are always 0.
  - Model axes are PC (x, y, z) = PS2 (x, −y, −z).
- **PC `Opl2`, fully sectioned** (`pc_stage.py check`: byte-exact parse → rebuild on all 23 maps; every index is in range):
  - The model table ids are a permutation, not in id order.
  - Placements are sorted in runs.
  - sec3: model → part list, with part-local transforms.
  - sec4: 960-byte parts {H, M, L, **C** = index into both `ModelC` and `Coll`, type 0-249, …}.
    - From +512 there are n float xyz points (attach or emitter points, n = high half of the word at +24).
    - From +896 there are n small integer codes (≤ 25). These are read as type codes; it is not proven that they are not indices. They are copied unchanged.
  - KLDM tags are IH, IM, **OL**, OC and IR on every map.
  - `ModelR` is non-empty exactly on the 17 maps that ship `Opl2w`, and its count equals the `Opl2w` count. It holds the water meshes; Tong Gate's are built by `stage_water.py` (§11).
  - sec5: {a, b, u32 arr[b] → ModelH indices not used by sec4, 250, a 250 × 100-byte table identical on all maps}.
  - `COLK`: {count = ModelC count, header size, offsets}.

### 6.2 Evidence on the 23 shared maps (`pairing.py base`, `holdout`)

| Test | Result |
|---|---|
| PS2 groups with a PC placement within 2 units (one-to-one) | 25,289 / 31,528 (80%). 527 of these have the wrong rotation and are excluded from the votes. |
| Bounds agreement of the matched pairs | 3,178 exact (≤ 5 units); 13,769 (54%) agree on ≥ 5 of 6 bounds |
| PC placements with no PS2 group | 27,577 scenery + 967 structure. These are **PC-only scenery**: on Hu Lao, 545 of 779 are more than 500 units from any PS2 object. The PC maps have about 1.7× as many placements as the PS2 maps have groups (54,742 against 31,528). |
| Leave-one-map-out: predict map k's PC asset (bbox + vertex + index count) from the other 22 maps | 22,306 / 24,762 groups predicted (90%). **79.2% correct** (81.6% same bbox). The **confident** class (≥ 80% of votes for one asset) is **93.8% correct** (14,064 / 14,994). Other predictions are about 49% correct. |
| Writer end to end: `stage_layout.py 1 --holdout --verify` (S01 rebuilt without its own votes) | 1,295 placements written. 1,084 coincide with a real S01 placement; of those, 722 are the same asset (808 the same bbox). Structure groups: 106 / 169 right, 40 false. Chi Bi (S07): 736 of 1,081 the same asset; structure groups 75 / 144 right, 56 false. Kinds 19-21, 27, 33, 102, 111 and 112 never carry a structure id, so they are gated off. |
| Merge path alone: `stage_layout.py K --identity` (real placements and models of map K through the merge writer) | **Byte-identical** `Opl2`, `ModelH/M/L/C`, `Coll` and `Model.g1t` on maps 0, 1, 2, 7, 12, 18 and 22. `ModelR` differs only on the water maps, because R is left empty. `pc_stage.py check`: `Opl2`, `COLK` and G1T split → build round trips on all 23 maps. |

### 6.3 Pairing tables for the new maps (`pairing.py new`)

The output is in `extracted/port/stage_maps/`:
- `pairing_KK.tsv`: one row per distinct PS2 group. Columns: PS2 members, instances, class, PC stage and model (+ split-off extras), votes and share, PS2 and PC bbox (PC axes) with the bounds agreement, PS2 vertices and triangles against PC vertices and indices, PC texture ids, the closest PC model by bbox when unpaired, and alternatives.
- `pairing_summary.json`.

Counts are PS2 group instances; distinct groups are in brackets.

| k | Map | Confident | Likely (≥ 50%) | Ambiguous | No PC model | Templates | Top donors (instances) |
|---|---|---|---|---|---|---|---|
| 23 | Jiang Dong | 774 (61) | 149 (18) | 160 (12) | 86 (14) | 3 | S13 177, S10 133, S01 133, S11 105 |
| 24 | He Bei | 607 (86) | 236 (22) | 266 (17) | 64 (11) | 8 | S11 143, S17 131, S01 98, S02 90 |
| 25 | Tong Gate | 522 (72) | 249 (24) | 159 (11) | 52 (10) | 6 | S05 102, S08 99, S01 99, S17 98 |
| 26 | Ru Xu Kou | 809 (59) | 193 (16) | 193 (8) | 168 (10) | 8 | S13 176, S10 158, S17 149, S11 131 |
| 27 | Jie Ting | 955 (65) | 202 (15) | 180 (11) | 124 (18) | 12 | S01 226, S10 183, S11 177, S17 137 |

- **Ambiguous rows** are mostly generic pieces: flat road and edge strips (2,000 × 10 × 120) and wall segments. The PC has several near-identical variants of these on different maps. Any of the candidates listed is a plausible substitute, but each should be checked visually.
- **Texture similarity** is reported on the PC side only (the texture ids of each PC model). The PS2 batch texture id (1-17) is not yet linked to the bank (see Open items), so a PS2-vs-PC pixel comparison was not possible. The bank-level reuse in §4 is the texture evidence that exists.

### 6.4 Props that need conversion

There are **61 distinct meshes**, about 23,100 vertices and 12,500 triangles in total. Three of them are shared between new maps:
- One 272-vertex prop appears on He Bei (17 instances), Tong Gate (26) and Jie Ting (28).
- One 72-vertex prop appears on Jiang Dong and Tong Gate.
- One 99-vertex prop appears on He Bei and Ru Xu Kou.

PS2 part-3 indices of new geometry, with instance counts where they are large:

| k | Meshes | Models (instances) |
|---|---|---|
| 23 | 12 | 37 (39), 42 (8), 109 (7), 38-41, 43, 50, 103, 112, 131 |
| 24 | 11 | 186 (17), 85 (16), 73 (15), 118 (7), 74, 76, 103, 119, 143, 149, 193 |
| 25 | 12 | 87 (26), 163 (14), 52-58 (the Tong Gate gate and walls: 1-2 each, up to 1,396 vertices), 168, 169, 180 |
| 26 | 10 | 27 (61), 73 (49), 71 (23), 72 (21), 42 (8), 0, 4, 61, 74, 120 |
| 27 | 20 | 48 (28), 36 (15), 46 (12), 125-127, 138 (9 each), 56, 57, 108 (7 each), 37-40, 54, 55, 58, 74, 75, 135 |

- Per map, `missing.tsv` lists every unpaired group. It also includes groups that mix new and known members.
- Collision-only groups need only `COLK` entries: Jiang Dong 148 and 158, Tong Gate 173.
- Every conversion needs a VIF → G1M mesh, LODs, a `ModelC` mesh, a `COLK` entry and 4-bit textures upscaled to DXT. **Done in §7.**
  - PS2 batches carry normals in about 30% of the triangles; the rest are computed.
  - The vertex counts in this subsection come from the truncated decoder (§7.2) and are too low.

**What each map still needs beyond objects** (from §2):
- **Ground:** an SDF compiled from the PS2 heightfield. The PS2 provides no layer painting (`SDFT`/`SDFC`/`SDFB`/`SDFM`), no normals, and no adaptive index lists.
- **Ground textures:** `stageNN.g1t` and `stageNNlow.g1t`.
- **Cells:** STEP (convert), `SlopeCell`/`-Slope` (derive), `NoEnter`/`SoukaArea`/`BurnedCell` (derive or author; no PS2 source).
- **Logic and UI:** `area` and `alg` (copy), `Act.bin` (author), the minimap (rebuild), `WinCamera` (convert), and a `gimmickpac` sub-file.

**What the PC format needs that the PS2 does not provide:**
- PC-only scenery (about 1.7× the placements).
- About half of the structure group ids. ACT and POIN supply 807 of 1,604 on 5 maps; the rest are unknown.
- Normals, LODs and DXT textures for converted meshes.
- The `Opl2` header word at +8. It is copied from the donor; its meaning is unknown.

### 6.5 Prototype: PC object files for each new map

`python -I tools/stage/stage_layout.py K` writes `extracted/port/stage_maps/ps2_KK/`, named for PC map K+1:
- `S##-Opl2.bin`, `S##-ModelH/M/L/C/R.bin`, `S##-Coll.bin`, `S##-Model.g1t`.
- `manifest.tsv`: new model → donor stage and model; every G1M and texture → its donor.
- `missing.tsv`.

How the files are built:
- Models come from 18-20 donor stages.
- sec3 and sec4 records are copied with their part, G1M and C indices remapped.
- G1M material texture indices are patched into one merged G1T; byte-identical textures are stored once.
- sec5 comes from the primary donor, with its ModelH indices remapped.
- Structure groups come from ACT/POIN points within 2 units.
- Self-checks pass: every written `Opl2` round-trips; every H/M/L/C and texture index is in range; placements are run-sorted.
- The layout places every pick, down to a 0.16 vote share. `manifest.tsv` gives the class of each model (confident, likely or ambiguous) so that weak picks can be reviewed.

| k → PC | Placed groups | PC models | Donor stages (primary) | H/M/L/C G1Ms | Textures | Missing groups (instances) |
|---|---|---|---|---|---|---|
| 23 → S24 | 1,083 / 1,169 | 88 | 19 (S13) | 425/60/93/129 | 242 | 14 (86) |
| 24 → S25 | 1,109 / 1,173 | 123 | 20 (S11) | 355/70/117/166 | 297 | 11 (64) |
| 25 → S26 | 930 / 982 | 105 | 20 (S05) | 412/74/114/151 | 270 | 10 (52) |
| 26 → S27 | 1,195 / 1,363 | 82 | 18 (S13) | 395/52/66/94 | 187 | 10 (168) |
| 27 → S28 | 1,337 / 1,461 | 90 | 18 (S01) | 358/53/76/94 | 243 | 18 (124) |

Test files for the next step:
- `identity_01/`: real S01, rebuilt through the merge path.
- `holdout_01/` and `holdout_07/`: S01 and S07 rebuilt from the PS2 layout and other maps' models.

**Not proven:** nothing was loaded in the game. Open questions:
- Whether `COLK` entries are self-contained.
- Whether sec5 from one donor is valid with models from others.
- The `Opl2` +8 word.

**Revised effort for route (b), 5 maps, excluding the engine extension:**

| Item | Estimate |
|---|---|
| Pairing table | Done (was 2 wk) |
| Placement decode | Done (was 1-2 wk) |
| Object-file merge | Done statically (byte-exact identity rebuild); ~1 wk of in-game validation |
| Ambiguous-pick review | 0.5 wk |
| 61-mesh VIF → G1M/ModelC/COLK converter, with normals and texture upscale | 2-3 wk |
| SDF compiler | 2-3 wk |
| Ground layer painting | 1-2 wk |
| Cells, minimap, Act, scenario | ~1 wk per map |

Total: **about 11-14 weeks**, against 15-20 before. Confidence: medium on the pairing (validated statically), low on the effort (nothing has run).

### 6.6 Next steps

1. **First in-game tests, needing no engine work.** The user does these; the tools never write under `DW6 PC\`.
   - `identity_01/` is byte-identical to the shipped files, so it only confirms that `mods\stage\obj\` overrides load.
   - Then put `holdout_01/S01-*` into `DW6 PC\mods\stage\obj\` and load Hu Lao. Expect the PS2-era layout, built from 18 other maps' models, with collision, and sec5 from S11.
   - This is the first test of the cross-donor merge. If it fails, rebuild with a single donor plus S01's own sec5 to isolate the cause.
2. Fix whatever (1) shows. Then decide per ambiguous row in `pairing_KK.tsv`, using the alternatives column and the PC textures.
3. ~~Write the VIF → G1M converter for the 61 meshes.~~ Done (§7). The PS2 normals are used where present; `ModelC` and `COLK` come from part 5. In-game checks for these props: visibility from both sides (culling), L distance, and the voted `type`.
4. ~~Write the SDF compiler~~ done (§8; `extracted/port/stage/sdf/stage24-28.sdf`, not run in game). Still to do: the cell derivations (`step`, `SlopeCell`, `BurnedCell`, `.celbin`), the logic files and the ground textures (copies of the donor's `stageNN.g1t`/`low.g1t`). After that, Tong Gate (S26) is the first complete map, pending the engine resolver.
5. Optionally, decide whether to match the PC's scenery density (about 1.7×), for example by scattering the donor maps' PC-only scenery models by terrain type.

## 7. Converting the PS2-only props (2026-12-13)

`tools/stage/ps2_props.py` converts every PS2 group of maps 23-27 that has no PC model: mesh, normals, collision and textures. `stage_layout.py K` calls it and places the result. `missing.tsv` is empty on four maps; on Tong Gate it holds only the water-like sheet 180, which is left out on purpose (§7.6). Everything here is static; nothing was loaded in the game.

Status labels in this section:
- **Proven**: tested against data on both versions, with a control where one applies.
- **Inferred**: consistent with the data, but not tested.

### 7.1 Commands

```
python -I tools/stage/ps2_props.py selftest              # G1M writer + COLK builder vs every stock file (maps 0-22)
python -I tools/stage/ps2_props.py texlink               # texture index -> bank proof
python -I tools/stage/ps2_props.py crosscheck            # converter vs PC twins on the shared maps
python -I tools/stage/stage_layout.py 23                 # likewise 24, 25, 26, 27; --no-props = old donor-only output
python -I tools/stage/ps2_props.py validate              # structural check of ps2_23..ps2_27
python -I tools/stage/ps2_props.py obj 25 --top 3        # or: obj 25 56,57,58 180 (ps2_members of converted.tsv)
```

- Converted textures are cached in `extracted/port/stage_maps/cache/ps2_props/tex/`. The type votes, and the stock (H present, C present) combinations of each type, are cached in `cache/ps2_props/types3.json`.
- With a warm cache, one map rebuilds in a few seconds. The first run of a map builds its textures (about 20 s for Tong Gate).
- `--tex-scale N` sets the texture upscale factor (default 2, capped at 512).
- `stage_layout.py K --sheets` also converts flat water-like sheets without collision (Tong Gate 180) and places them as ordinary props.

### 7.2 PS2 formats

| Claim | Evidence | Status |
|---|---|---|
| A part-3 model is a list of **chunks**, one per texture. Each chunk starts with a header {u32 size in bytes (0xFFFFFFFF on the last chunk), **u32 texture = index into bank 1004+k**, u32 n, 0}, followed by its VIF batches and an MSCAL. | Geometry-identical chunks on different maps differ only in this word. With the index as read, the referenced TIM2 has the same size in 8,065 of 8,065 cross-map pairs and the same pixels in 34%. Shifted by ±1, those figures drop to 47-48% and 10-12%. On PC twins, the PS2 chunk texture against the texture of the matching PC submesh gives a median luma r of 0.456 (197 of 442 above 0.5); a random PC texture gives 0.008 (2 of 442). | **Proven** |
| The per-batch word 1-17, earlier read as a texture id, is not a texture. | It equals the chunk's batch count in 5,971 of 10,936 chunks; its meaning is unknown. | Proven (not a texture) |
| Bank 1004+k: u32 n, then n × 20-byte records with the TIM2 offset at +4. | A TIM2 sits at every one of the 3,002 offsets on the 28 maps. The other record fields are read as {w, h, …, u16 TBP, u16 index}. | Offsets proven; other fields inferred |
| Part 2 holds one 64-byte GS A+D setup per bank texture (MIPTBP1, TEX1, CLAMP_1, TEX0 = index). | The count equals n on all 28 maps. CLAMP_1 (repeat or clamp) is used to wrap or clamp when upscaling. | Count proven; register reading inferred |
| `ps2_geom.decode_model()` loses the last chunk of a model. The 0xFFFFFFFF header parses as an UNPACK and skips 2,044 bytes. | The full decode finds 1,041,261 vertices against 947,132, on 2,439 of 5,012 models. All 5,012 fully decoded models fit their part-3 bbox. | **Proven** |
| When a batch's V3-32 count is 2·nv, the second half holds **unit normals**. | 83,923 batches, all unit length. They agree with the PC winding below on 63,757 of 63,803 triangles (maps 0, 3, …, 27); the other 46 are perpendicular. | **Proven** |
| **Winding:** a PS2 strip triangle (a, b, c) becomes PC (a, c, b). The PC normal is cross(b−a, c−a). | On PC twins over 23 maps, 18,943 triangles are reversed and 22 are the same. Converted output against the PC twins: 21,195 same winding, 36 reversed. On stock PC meshes (600 H G1Ms of S01 and S13), cross(b−a, c−a) agrees with the stored normals for 143,165 of 143,591 triangles. | **Proven** |
| Instance rotations are pure y rotations: rows (cos, 0, −sin), (0, 1, 0), (sin, 0, cos), with no scale. | 10,493 of 10,493 instances on maps 1 and 23-27. | Proven |
| UVs are unchanged. Vertex colour: PC rgb = PS2 rgb clamped to 255; PS2 alpha 0x80 becomes 255. | Matched corners on 24 exact twins (maps 1, 4, 7, 13): UV difference 0 (the mode); median rgb ratio 1.00; alpha 128 → 255 on 2,005 of 2,005 corners. Some greys are 2-4% brighter on PC (239 → 247). | Medium |
| **Part 5 (collision)** is addressed by the instance `coll_off`; 0x80000000 means none. Layout: {bbmin xyz1, bbmax xyz1, u32 ntri, u32 nvert, 0, 0, ntri × {f32 n[3], 1, f32 d, 0, 0, 0}, nvert × xyz1}. With nvert = 3·ntri it is a triangle soup, already in PC order after the axis flip. With ntri 1 and nvert 0 it is a primitive {cx, 0, cz, 1}, {f32 r, u32 2, 0, 0}, a vertical cylinder. | Soup orientation: 6,905 same, 0 reversed. On single-part twins: soup ↔ PC has a C mesh (1,273 / 1,275); none ↔ no C (21 / 21); primitive ↔ the PC has a 16-vertex, 8-triangle open box over the bbox (109 / 110). | **Proven** (the meaning of `d` is not needed) |

**Consequence for §4 and §6:**
- The vertex counts in `pairing_KK.tsv` and `missing.tsv`, and the "23,100 vertices / 12,500 triangles" figure, come from the truncated decode and are too low. The converted meshes have 14,020 triangles.
- The pairing keys are unaffected, because both sides of every comparison use the same decode.
- `decode_model()` is left unchanged so that `cache/pairs*.json` stays valid. `ps2_props.decode_chunks()` is the complete decoder.

### 7.3 PC formats

| Claim | Evidence | Status |
|---|---|---|
| Stage G1Ms use the rigid weapon layout family. **H/M/L** vertices are 36 bytes (f32 pos, f32 normal, u8×4 colour, f32 uv). **ModelC** vertices are 28 bytes (no UV). There is one joint, the MM1G is the identity, and there is one vertex buffer and one index buffer (16-bit strip) per opaque or alpha group. Submesh word 3 is the lighting block and **word 6 is the material**. Flags: 0x37 opaque, 0x3F alpha, 0x17 collision. Lighting flags: 0x133 for H/M/L, 0x33 for C. The materials of C are {0, 0, 0, −1} with no texture. Mesh groups STD and SHADOW have one entry per buffer. | All 20,399 stock stage G1Ms parse and write back byte-exact with `g1m_write`. `build_stage()` rebuilds 19,536 of the 19,543 36- and 28-byte G1Ms byte-exact from their decoded meshes; the 7 outliers are on S09-S11. FM1G is derived correctly for 20,392 of 20,399. 856 G1Ms use a 48-byte "sway" layout (extra f32×3, groups STD-B1/SM-B1c); it is not written. | **Proven** |
| **COLK entry** = {u32 nv, ni, ntri, align8(ni), 0x20, 0x40, 0x40 + 16·nv, off_planes}, then bbox max xyz1, bbox min xyz1, then nv × trunc(C position) xyz1, then ni u16 strip indices (zero-padded to 16 bytes), then ntri planes {n, −n·a}, one per non-degenerate strip triangle. It is fully derived from the ModelC G1M with the same index. | `colk_entry()` on all 4,838 stock entries: header, bbox, vertices and indices byte-exact on all; planes within 1e-5 on all; whole entry byte-exact on 94 (plane float rounding). | **Proven** (so a COLK entry has no cross-file reference) |
| **ModelC** = the PS2 part-5 soup: flat face normals, white, welded by (position, normal). | The triangle set is identical (to 1 unit) on 463 of 1,254 PC twins; the rest are PC remakes. | Proven |
| Stage textures are all DXT5 with mips down to 4 pixels. The record header is `.. 08 dims 00 00 10 21 00`, and the per-texture G1T flag is 2. The alpha convention is the weapons' one: opaque texels 128-160 act as a specular mask; cut-out texels are below 128. | 731 of 731 textures on S01, S07 and S13. | Proven |
| M and L are optional per part. | Stock combinations: (H, −, L, C) 1,486; (H, −, −, −) 728; (H, −, −, C) 362. 80 of the 478 parts wider than 3,000 units have no L. The stock L has a median of 14% of H's vertices; M has 67%. | Proven that they are optional; the engine's distance behaviour is unknown |
| The sec4 `type` (241 values) is a PC asset class that indexes the 250 × 100-byte sec5 table. It is **not** the PS2 group kind. | Kind = type in 0 of 5,013 pairs. (kind, instance flags) predicts it 71% of the time. | Inferred |
| 4,762 of the 4,872 stock parts without points share one 928-byte sec4 body. | Survey of all 23 maps. | Proven |
| A `type` goes with a fixed (H present, C present) combination: e.g. 240 and 37 are C-only, 66 and 113 H-only, 103 and 119 H + C. | 222 of the 241 types use one combination on every stock part; 11 types are mixed below 90% (36, 76, 78, 80, 143, 232, …). | Proven (survey); what the engine does with a mismatch is unknown |
| The PC tops of primitive collision boxes are authored, not copied from the PS2. | On the 88 paired primitives, the PS2 top is 4,000 (83) or 2,000 (5); the PC top ranges 594-2,000. A PS2 top of 2,000 is kept 5 of 5 times; a top of 4,000 is never kept, and becomes 1,500 in 21 of 83 cases. Neither the H mesh top nor min(PS2, H) predicts it (exact on 2-11 of 88). The PC box sides match the PS2 bbox in x/z on 74 of 90 and its bottom on 79 of 90. | Proven that it is authored; the converter's rule is inferred |
| Alpha buffers: a PS2 texture with any texel below 0x78 goes to an alpha (0x08) submesh on PC. | Same `texlink_pc` pairing, 442 PS2 chunks matched to a PC submesh: PS2 cut-out and PC alpha 27; PS2 cut-out and PC opaque 0; PS2 opaque and PC alpha 15 (the PC added cut-outs); both opaque 400. The same at thresholds 0.1%, 1% and 5% of texels. | Proven in this direction (no false alpha); the PC uses more alpha than the PS2 |

### 7.4 What the converter writes

- **One PC model per PS2 group**, with one part per member. Each member is baked into member 0's frame (exact, since the rotations are pure y rotations), so the sec3 part transforms are the identity. A group with a collision-only member gets a C-only part.
- **H:**
  - One material per PS2 texture.
  - Opaque and alpha buffers are split by texture alpha (any texel below 0x78; checked against the PC in §7.3). On the new maps, 26 of the 92 textures are cut-outs, with 5.7-85.8% of their texels transparent, and they make 33 of the 91 buffers.
  - Normals are the PS2 normals where the batch has them (about 30% of corners). Elsewhere they are area-weighted face normals with a 60° crease.
  - 15 triangles whose PS2 normals oppose the winding are flipped to follow the normals.
  - 84 triangles keep PS2 normals perpendicular to the face, as the PS2 artists lit them.
- **L** is the same G1M as H. The PS2 meshes are already low-poly, so a copy keeps them visible at L distance whatever the engine does without an L. **M** is −1.
- **C and Coll:**
  - Built from part 5. A primitive becomes the PC's open 4-sided box over the PS2 bbox, facing outward. A PS2 top of 4,000 is written as 1,500, the most common PC value (8 boxes on the new maps; inferred, §7.3). Against the 88 paired PC boxes, this rule gets the top exact on 26 (PS2 top kept: 5), median error 373 units, p90 896.
  - Triangles that turn degenerate after the COLK truncation are dropped.
  - ModelC and Coll come from the same strip.
- **sec4:**
  - The common body is used, with `type` voted from the shared maps in the order (kind, flags), then flags, then global.
  - Votes come only from pairs whose PC part has the same (H present, C present) combination as the converted part, and only types whose most common stock combination it is are kept. So every C-only part gets a C-only type (37 or 240), every H-only part an H-only type (66, 83, 113, 120, 135) and every H + C part an H + C type. Types 84, 83, 113 and 120 rest on only 1, 2, 2 and 3 stock parts.
  - The share of the vote is recorded. Of the 76 parts, 42 are voted by (kind, flags), 12 by flags, and 22 fall back to the global vote (12 on Ru Xu Kou, 8 on Jie Ting, 2 on Tong Gate).
- **Textures:**
  - 2× Lanczos-3 on premultiplied colour, wrapping the repeat axes, as in the part-2 CLAMP_1.
  - DXT5 with mips down to 4. Opaque texels get alpha 144; PS2 alpha below 0x80 is kept raw.
  - `validate` checks every texture record (DXT5, power-of-two size); `obj` decodes the exported ones to PNG.
- **Merge order:**
  - The converted models, parts, G1Ms, COLK entries and textures are a pseudo-donor appended after every real donor, and they are never the primary.
  - Their G1Ms and textures are numbered after sec5's.
  - So the `--no-props` output (byte-identical to the 2026-12-13 prototype files) is a byte prefix of every new pack, of the COLK and of the G1T. The model table, sec4 and sec5 are prefixes or identical too.

| k → PC | Placed groups before → after | Converted groups (instances) | H / L / C G1Ms | Textures | Triangles (collision) | Opl2 / H / L / C / Coll / G1T bytes |
|---|---|---|---|---|---|---|
| 23 → S24 | 1,083 → **1,169 / 1,169** | 14 (86) | 12 / 12 / 8 | 25 | 2,319 (58) | 255,044 / 5,634,228 / 553,256 / 239,304 / 128,288 / 23,270,044 |
| 24 → S25 | 1,109 → **1,173 / 1,173** | 11 (64) | 11 / 11 / 11 | 28 | 2,009 (130) | 312,180 / 6,195,708 / 783,040 / 320,052 / 175,376 / 27,339,196 |
| 25 → S26 | 930 → **981 / 982** | 9 (51) | 11 / 11 / 8 | 9 | 2,638 (154) | 286,488 / 6,373,488 / 703,280 / 283,488 / 153,952 / 24,826,636 |
| 26 → S27 | 1,195 → **1,363 / 1,363** | 10 (168) | 10 / 10 / 13 | 11 | 3,393 (277) | 233,492 / 5,204,732 / 504,836 / 169,884 / 84,272 / 16,896,780 |
| 27 → S28 | 1,337 → **1,461 / 1,461** | 18 (124) | 20 / 20 / 12 | 19 | 3,661 (146) | 259,528 / 5,467,224 / 619,892 / 163,376 / 79,392 / 21,705,212 |

The totals exclude the template groups, which become sec5 global slots. The one unplaced group is Tong Gate 180 (§7.6). All five maps: 62 groups, 493 instances, 14,020 triangles. `ModelM` and `ModelR` are unchanged. Per map, `converted.tsv` lists every converted group:
- new model id and PS2 members;
- new H/L/C and texture indices;
- PS2 and H bounding boxes;
- the types and how each was voted;
- the collision kind and notes.

### 7.5 Validation (static)

- **`validate`** runs 43,559 checks on the five maps, and none fail:
  - `Opl2` round trip; index ranges for sec3/sec4/placements/H/M/L/C/G1T; KLDM sizes and tags.
  - Every G1M parses and writes back byte-exact, with FM1G derived correctly.
  - Vertex-buffer sizes; submesh ranges, with indices inside their submesh; bbox equal to the vertex bounds.
  - Each Coll entry is byte-identical to the one derived from its ModelC; Opl2 bboxes cover the meshes.
  - The H bbox lies inside the PS2 group bbox; in fact it equals it on every model but one: a Ru Xu Kou group (gap 494 units) whose collision-only member widens the PS2 box.
  - Every converted triangle's stored normals agree with its winding (H/L 13,936 agree, 84 perpendicular, 0 opposed; C 765 of 765).
  - Every texture is DXT5 with power-of-two dimensions.
- **Regression:**
  - `stage_layout.py K --identity` is still byte-identical on maps 0, 1, 2, 7, 12, 18 and 22 (R differs only on the water maps, as before). Against the previous run, every binary is the same; only `missing.tsv` gained its `reason` column.
  - With `--no-props`, every pack, the COLK, the G1T, the model table and sec4 are byte prefixes of the default output, and sec5 is identical, on all five maps.
  - `pc_stage.py check` passes on 23 of 23 maps.
  - The S01 hold-out figures are unchanged (722 same asset, 106/169 structure groups).
- **`crosscheck`** runs the converter on the shared maps' PS2 props that have a PC twin:
  - H: 1,605 models; 21,195 converted triangles found in the PC mesh with the same winding and 36 reversed. The rest are PC remakes.
  - Normals at matched corners: median 0.0°, p90 39.9°, because the PC smooths differently.
  - C: identical triangle sets on 463 of 1,254 twins; 9 twins have a PC C where the PS2 has none, and 1 the reverse.
- **OBJ exports** (decoded back from the written files, with MTL and PNG) are in `ps2_KK/obj/`:
  - the 3 most-placed props of each map;
  - Tong Gate's gate (56-58), towers (52), group 168-169 and collision-only 173;
  - Jie Ting 125-127 and 135;
  - Jiang Dong collision-only 148 and 158.

### 7.6 Open points and doubtful objects

- **Tong Gate 180** is a flat 15,000 × 13,500 sheet at PC y = 8,500, placed at the map origin. The terrain under it is a basin with its floor at 8,000, so it is almost certainly a **water surface**. The PC puts water in `Opl2w` + `ModelR` with the water shaders. It is the only PS2 group kind 34 on all 28 maps, and no shared map has a flat sheet without collision, so there is no PC precedent. It is **not converted by default**: `missing.tsv` gives the reason, and `--sheets` places it as an ordinary opaque prop with no collision. The proper fix is an `Opl2w` + `ModelR` water entry. **Done (2026-12-14, §11):** `stage_water.py` builds it.
- **Jie Ting 135** is a 2 × 2-unit quad placed 3 times. It may be a marker or an effect anchor; it is harmless.
- **Collision-only groups** (Jiang Dong 148 and 158, Tong Gate 173) are flat walkable or blocking sheets. They are converted to C-only parts.
- **Tong Gate gates 52 and 53** have no PS2 collision. They may be gimmick-driven; that is not checked.
- **Unknown engine behaviour, not testable statically:**
  - backface culling. Stock PC meshes are not double-sided: 0.04% of triangles have a reversed twin. PS2 single-sided planes therefore stay single-sided.
  - what a missing L does (L = H copy chosen).
  - the meaning of `type`.
- **Textures are PS2-grade:** 4-bit, upscaled 2×. A PC remaster exists for many of them (§4). The texture link proven here would allow swapping in the PC texture where a twin exists; this is not done.

## 8. The PC terrain: SDF decode and compiler (2026-12-13)

`tools/stage/sdf.py` parses and writes `stage/ground/stageNN.sdf` and `stageNNfar.sdf`, and checks the loader invariants. `tools/stage/sdf_compile.py` compiles a new SDF from a heightfield. Everything here is static: the loader `FUN_004a9e30` and its callees in `DW6_WIN.exe`, plus the 37 shipped files (23 `stageNN.sdf`, 14 `stageNNfar.sdf`). Nothing was run in the game.

Confidence tags: **[high]** means read in the code and true on all 37 files. **[med]** means consistent with the data, or read in the code without a data check. **[low]** means a fit or a guess.

This section supersedes these rows of the §2 table:
- `SDFL`: the second word is not a far flag.
- `SDFX`: the record order is wrong.
- `SDFB`/`SDFC`: the meanings are given below.
- `SDFI`: the third list is the skirt, not stitching.

It also resolves the §2 risk "the engine's index-buffer limits are unknown" (§8.3).

### 8.1 Commands

```
python -I tools/stage/sdf.py test                    # parse -> write on all 37 stock files + loader invariants
python -I tools/stage/sdf.py info 07 [--far]         # chunk summary of one file
python -I tools/stage/sdf.py check FILE...           # loader invariants on any SDF, compiled ones included
python -I tools/stage/sdf_compile.py stock 07 [--far] [--keep-normals]   # recompile a stock map, compare with the shipped file
python -I tools/stage/sdf_compile.py stock all
python -I tools/stage/sdf_compile.py new [--smooth] [--obj]   # stage24-28.sdf + manifest.tsv in extracted/port/stage/sdf/
python -I tools/stage/sdf_compile.py ps2 25 [--donor NN] [--smooth]   # one map by PS2 k (25 = Tong Gate -> stage26.sdf), any donor
python -I tools/stage/sdf_compile.py holes new|NN... [--list]   # terrain pit / hole scan against NoEnter (§8.6)
```

**Round trip:** 37 of 37 files are byte-exact, and the loader invariants hold on 37 of 37.

### 8.2 Chunks

Every chunk is `tag[8], u32 size (the whole chunk), u32 0, body`. The loader reads the chunks in a fixed order and checks only the tags. It reads each body by its own counts and does not use `size`. [high]

| Chunk | Layout and meaning | Conf. |
|---|---|---|
| `SDF_0050` | u32 file size, 0x14, 0 (20 bytes). | [high] |
| `SDFL0020` | u32 `dyn`, tex_w, tex_h, cells x, cells z, f32 cell (250; 2,000 on far files), u32 pv (33; 65 on far files), u32 lods (2), f32 height scale. patches_x = round(cells_x / (pv − 1)). | [high] |
| `SDFL` `dyn` | Non-zero sets Landscape+6. The loader then reads **no** `SDFI` and the patches use the runtime tessellator. It is 0 on all 37 files, including the far files. Untested; keep it 0. | [med] |
| `SDFL` tex_w/h | 2^⌈log2(max cells)⌉: 128 / 256 / 512 on near files, 128 on far files. The blend-map UV is the cell position divided by tex_w, not the position scaled to the grid (see `SDFB`). | [high] for the values; [med] for the UV |
| `SDFX0010` | u32 n, then n × `{u32 id, f32 u_tile, f32 v_tile, u32 0x100}`. Tiling is 3.0 on near files and 12.0 on far files. `FUN_004a9820` copies id, u and v per patch layer. | [high] |
| `SDFT0010` | u32 npatch (row-major), then `{u32 k, u32 layer[k]}`: the `SDFX` layers the patch draws, in draw order. The loader reads it into an n × 4-byte buffer, so k ≤ n and each layer must be < n. On every file, `SDFT` ⊆ the union of the `SDFC` layer bits in the patch. The layers left out cover at most 5% of the patch. The order is not by coverage. | [high] structure; [med] selection rule |
| `SDFB0010` | u32 w, u32 h, f32 1.0, f32 1.0, u32 nlayer (not stored). On near files w = h = 2 × tex_w, which is the size of the **blend maps in `stageNN.g1t`**; on far files both are 128 (not traced). That bank holds the n layer textures and then ⌈n/3⌉ blend maps (G1T format 7, w × h). Layer L uses blend map L // 3, channel L % 3 (R, G, B), at 2 texels per cell from texel (0, 0), rows not flipped. Proof on the five donors (Hu Lao, Guan Du, Jing, He Fei, Ding Jun; 60 layers): channel L % 3 of map L // 3 has mean weight 83-228 where the `SDFC` bit is set and 0-5 where it is clear. The control with rows flipped fails (clear-cell means 2-47). Guan Du and Jing are non-square, which also rules out an x/z swap. Alpha is an aggregate of the three channels, not a layer. On a 320² map only 640² of the 1,024² map is painted. | [high] |
| `SDFM0010` | 13 f32 read straight into Landscape+0x40..+0x73. The values are mostly: 6 × (1.0, 1.2, 1.8 or 2.0); 3 × 0.0-1.0; 3 × 0.0; one of 4, 8, 10 or 20. They are probably colour and strength multipliers and a power. The meaning is not traced. | [low] |
| `SDFC0050` | u32 n = cx × cz, u16 0, then u16 per cell, row-major. Bits 0-11 are the layer mask: bit L means layer L has blend weight in or next to the cell. On Hu Lao, the bit matches "weight > 0 in the 4 × 4 texel footprint" for 97.5% of cell-layer pairs (not exact, probably because it was computed before DXT compression). Layer pass L draws only the cells with bit L. 0x4000 = solid; clear = hole, with no triangles in any level. (v & 0x3000) == 0x2000 selects the diagonal (c, r)-(c+1, r+1); otherwise the diagonal is (c+1, r)-(c, r+1) (`FUN_004a2e40`). Any 0x3000 bit, or 0x4000 clear, forces full subdivision of the cell in the runtime LOD mask (`FUN_004aaf70` → `FUN_004a1350`). Stock high nibbles: 4 (plain), 5 (0x1000, default diagonal, kept fine), 6 (other diagonal), 0 (hole). On every file, every solid cell has at least one layer bit and no bit ≥ n. | [high] (diagonal, hole, mask); [med] (bit ↔ weight rule) |
| `SDFV0010` | u32 n = (cx+1)(cz+1), then `{u32 height, f32 normal[3], u8 rgba[4]}`. The patch vertex packs col (10 bits), row (10 bits) and height (12 bits), so height ≤ 4,095 and the grid is at most 1,024 per axis. The low u16 is also kept for height queries. | [high] |
| `SDFV` normal | The unweighted mean of the unit face normals around the vertex, using each cell's own diagonal. The compiler reproduces stock to a median of 0.00-0.09° and a p99 below 0.4° on 36 of 37 files (stage18: p99 12°). | [high] |
| `SDFV` rgba | Baked vertex colour; the vertex shader multiplies it with cDiff and cAmb. Fitted from the PS2 part-0 rgba on maps 0-17, per channel in the same order: 0.717·x + 69.7, 0.747·x + 67.2, 0.793·x + 64.5 (r ≈ 0.68-0.70 pooled over the maps; 0.42-0.71 within one map). | [med] meaning; [low] fit |
| `SDFI0010` | u32 count, u32 flag, then count × u32 indices, stored as u16. **The flag is never read**: stock uses 0 for the strip and skirt and 1 for the list. Order, per level (outermost loop): for each patch, a **strip** (`FUN_004a9620` slot 0, `D3DPT_TRIANGLESTRIP`, count − 2 primitives, drawn only if count > 2) and a **list** (slot 1, `TRIANGLELIST`, count / 3); then, for each patch, the **skirt** strip (`FUN_004a9720`). Strip and list indices are patch-local row × pv + col, < pv². Every stock triangle has negative signed area in (col, row). | [high] |
| Third list = **skirt** | The patch vertex buffer holds (pv + 8) × pv vertices. `FUN_004a9320` fills the pv² grid. `FUN_004a3640` (called from `FUN_004ab0e0` after load) adds 4 edges × pv vertex pairs at pv² + 2(e·pv + i) + {0 top, 1 bottom}, where the bottom vertex is the top one at height 0. Edge order: e0 = row 0, col i; e1 = col pv−1, row i; e2 = row pv−1, col pv−1−i; e3 = col 0, row pv−1−i. The skirt is a vertical curtain down to y = 0 that hides cracks between patches at different levels. The rule that reproduces all 37 files: walk the edges in order and emit the pair of each edge vertex the patch's triangles use. The corners are always emitted, and emitted twice when used. | [high] |
| Levels | Level 0 is a power-of-2 quadtree decimation (k1: 575 strip + 53 list indices per patch). Level 1 is the **full grid, with each cell's own diagonal, except the map's outer ring of cells**: there, on all 37 files, the outermost row and column keep only their even vertices. Each pair of edge cells gets one large triangle (outer 2j, inner 2j+1, outer 2j+2) plus two unit triangles to the inner row; the corner cells are covered by the two large triangles. Every non-ring solid cell is a unit pair on all 37 files. Near patches also get up to 4 **layer passes** (`FUN_004ab000` tests `SDFC` bits 3k..3k+2). Their index buffers are built at run time per cell (`FUN_004a31d0`/`FUN_004a2e40`): solid cells only, each with its own diagonal, at most 25 patch slots per frame, and 6,144 indices each. So the level that is drawn near must coincide with that per-cell mesh, or the passes z-fight. This explains why stock level 1 is full resolution with the same diagonals. The ring cells carry layer bits too, so stock itself does not coincide there; the inference therefore stays [med]. | [high] code and ring pattern; [med] which level is near |
| Geomorph | The vertex shaders lerp by 4 morph bytes per vertex (+0x18, initialised to 0x7f). `FUN_004a2840` computes them at run time from a per-vertex activity mask (`FUN_004a1220`/`1350`/`19a0`). Nothing in the file feeds it except `SDFC`. | [med] |

### 8.3 Engine limits

All are [high] unless marked otherwise.
- **Indices:** each `SDFI` list gets its own index buffer of exactly count × 2 bytes (`FUN_00626700(0, count*2, 1, 0)`), filled through a lock. There is no fixed per-patch cap beyond u16 indices.
- **Index ranges:** strip and list indices < pv²; skirt indices in [pv², pv² + 8pv); the list count is a multiple of 3.
- **Grid:** pv = 2^k + 1; cells are a multiple of pv − 1; at most 1,024 vertices per axis; heights 0-4,095.
- **Levels:** up to 8 level slots per patch and 4 morph bytes, so lods ≤ 4. Stock uses 2. [med]
- **Layers:** k ≤ n per `SDFT` record, and layer ids < n.
- **Runtime only, not set by the file:** 25 near-patch pass slots per frame, and a 6,144-index pass buffer per slot (1,024 cells × 6).
- **Memory:** a compiled full-grid file needs about 2× the stock index memory (level 0 is not decimated): about 1 MB of u16 per 320² map. [med]

### 8.4 Compiler

`compile_sdf()` takes a template SDF, cells x/z, u16 heights, the height scale, `SDFC` cells, `SDFT` and rgba. From the template it keeps the `SDFL` constants (tex size, cell, pv, lods) and `SDFX`/`SDFB`/`SDFM`.

Both levels are a copy of the stock fine-level layout: the full grid, the same as the runtime per-cell pass mesh except on the border ring.
- Each row of solid interior cells is split into runs with the same diagonal. Each run becomes a strip segment wound like stock.
- Segments are joined by degenerate triangles, with a parity fix.
- Holes get nothing.
- The map's outer ring uses the stock border pattern, in the list slot (`border_ring()`). An empty list (count 0) is also accepted by the loader.
- The skirt uses the stock rule.
- Normals are recomputed with the stock rule.

**Validation: `stock all` recompiles every shipped file from its own heights, `SDFC` and layers, then compares it with the stock file.**

| Check | Result |
|---|---|
| Heights; `SDFL`/`SDFX`/`SDFT`/`SDFB`/`SDFM`/`SDFC` bytes | identical on 37 / 37 |
| Loader invariants, plus no overlapping triangles (4 samples per cell) | clean on 37 / 37 |
| Fine-level triangle set (unordered, global vertex ids) | **identical to stock on 37 / 37**: every interior cell has the same diagonal and every border-ring triangle matches. Stock cells made of 2 unit triangles: 2,092,405 of 2,092,405 identical. All triangles have the stock winding. |
| Hole cells (33,183) | 0 compiled triangles (stock fine level: 0) |
| Solid half-cell samples not covered | 0 |
| Surface vs stock level 1 (4 samples per cell) | 0 samples differ on 37 / 37. Without the border pattern, 0-2.1% differed, up to 2,452 units at the stage07 corner, whose skipped vertex is at height 0. |
| Normals vs stock | median 0.00-0.09°, p90 ≤ 0.21°, p99 ≤ 0.36° (stage18: p99 12°) |
| Indices per patch and level (max per file) | compiled: 2,326-3,742 (near files) and 8,758-9,628 (pv = 65 far files). Stock strip + list: 2,813-3,339 and 10,965-11,518. |

### 8.5 The five new SDFs

Output is in `extracted/port/stage/sdf/`: `stage24.sdf` … `stage28.sdf`, plus `manifest.tsv`. All five pass `sdf.py check`, round-trip byte-exact, have no overlaps, and have full cover.

| PC | PS2 k | Map | Donor | Cells | Height scale | Max y | Layers per patch | Donor hole cells made solid |
|---|---|---|---|---|---|---|---|---|
| 24 | 23 | Jiang Dong | 9 Jing | 320 × 256 | 3.666 | 15,014 | 2-11 | 496 |
| 25 | 24 | He Bei | 1 Hu Lao | 256 × 256 | 3.640 | 14,905 | 2-11 | 1,066 |
| 26 | 25 | Tong Gate | 4 Guan Du | 320 × 256 | 4.160 | 17,034 | 3-11 | 406 |
| 27 | 26 | Ru Xu Kou | 10 He Fei | 256 × 320 | 2.923 | 11,969 | 2-11 | 536 |
| 28 | 27 | Jie Ting | 11 Ding Jun | 320 × 320 | 2.479 | 10,150 | 2-10 | 424 |

The donors are the route (c) hosts of §5.

**Derived from the PS2 data:**
- **Heights:** part 0, flipped, y = 0 sentinels filled (§8.6), and 2× bilinear. `--smooth` adds a [1 2 1]² pass; the default output is unsmoothed. No PS2 vertex is below 0. The height scale is max / 4,095, which gives a quantisation error of 1.2-2.1 units.
  - **Check of the same path on maps with both versions** (`ps2_heightfield(k)` against stock heights × scale at the same vertex): r = 0.988 / 0.998 / 0.962 / 0.982 on maps 1, 7, 0 and 13, with a median |dy| of 1-10 units. Row-flipped controls give r = 0.30-0.66. The residue is the PC re-sculpting (§3). [high]
- **Normals:** computed from the heights.
- **rgba:** the fit above, with alpha 255. Per map, it correlates with the stock rgba at r = 0.42-0.71 (maps 1, 7, 0, 13), so the PC lighting bake is only partly predicted. [low]
- **Cell flags:** every cell is solid. Cells whose PS2 walk code is 2/3 get SDFC 0x2000 (the other diagonal; 192-368 per map), codes 4/5 the default; the rule holds on stock for 4,875 of 4,892 code-2/3 cells and every code-4/5 cell [high]. Codes 0/1 keep the default diagonal (stock sets 0x2000 on about 5% of them, which the PS2 data cannot predict). The outer ring uses the stock border pattern.
- **Triangulation and skirts:** compiled.

**Borrowed from the donor:**
- `SDFL` tex size, cell, pv and lods.
- `SDFX`, `SDFB`, `SDFM`.
- The `SDFC` layer bits and `SDFT`, **cropped at the same absolute cell and patch, not rescaled**, so that they agree with the donor's blend maps. Every new map fits inside its donor.

**Requirements and risks for the first in-game test:**
- **The ground textures must come from the same donor.** `stage24..28.g1t` must be copies of the donor's `stageNN.g1t`: layer ids index its textures, and the blend maps sit at absolute cell positions. `stageNNlow.g1t` (one baked 2,048² ground image) should also be the donor's. The painting therefore follows the donor's geography, not the PS2 one: roads and fields will not line up with the new relief. Re-painting would mean new blend maps, plus `SDFC` bits derived from them with the 4 × 4 footprint rule (97.5% agreement) and a matching `SDFT`. [high] dependency; visual quality untested
- **Donor hole cells** (406-1,066 per map) become solid. They already carry layer bits in the donor (no filling was needed). Every one has non-zero total blend weight, and 94-99.5% of their assigned layers have weight in the 4 × 4 footprint, which is the same agreement as on solid cells (checked on donors 1, 4, 9, 10 and 11). They should not render black. [med]
- **No holes.** The PS2 part-0 flags do not predict the PC holes: on maps 1, 4, 7 and 13, hole cells carry the same flag values (1, 5, 65, 209) as solid cells. The ground is therefore drawn under every prop. [med]
- **Level 0 is full resolution.** This doubles the index memory and draws about 2× the stock triangles for far patches. The limits above allow it; the frame-time cost is untested. Adaptive level 0 (a quadtree like stock) is the optional next step. [med]
- **Which level the engine draws near is inferred** (level 1 = near, from the z-fight argument). Both compiled levels are identical, so this cannot break the new maps. [med]
- **`SDFM` and the rgba fit** are borrowed or approximate, so expect a brightness or tint mismatch against the props. [low]
- **No far terrain:** no `stageNNfar.sdf` is written. The new map ids need far flag 0 at 0x74EB5C (§2) when that table is relocated.
- **He Bei (stage25)** is 256² but keeps Hu Lao's tex_w 512 and `SDFB` 1,024, because its blend maps are Hu Lao's. No stock file has that combination (the stock 256² maps use 256 / 512); only the painted 512² corner of the blend maps is used. [med]

**Not updated, because of the edit scope of this pass:** the Tools table (add `sdf.py`, `sdf_compile.py`), the §2 SDF rows and "Consequence" paragraph (superseded by §8.2-8.3), and §6.6 item 4 (the compiler is written; the cell derivations are not).

### 8.6 Terrain holes on the new maps (2026-12-13)

**In-game report.** On Tong Gate (S26) and He Bei (S25), units walked into visible holes in the ground and stuck there; the only way out was the start menu. Everything below is static; nothing was run in the game.

**Cause: PS2 y = 0 sentinels.** PS2 part 0 stores y = 0.0 exactly at vertices that have no ground of their own. [high]
- Most of these vertices have walk code 0 and per-vertex flag 0; the common flag is 1.
- They come in 8-connected components of 1 to 131 vertices.
- On maps 23-27 every component's rim is at 3,100 units or more. None touches the map edge, and no other vertex is below 100.
- `ps2_heightfield()` copied them as-is and upsampled them 2× bilinear. Each one became a crater about 4 × 4 cells wide and as deep as its rim (3,100-12,800 units), on walkable NoEnter cells.
- The SDF itself was sound: every cell solid, full cover, heights in range. Ground height queries read the `SDFV` heights, so a unit followed the crater down.
- On the stock maps the PC sets these vertices to rim height:
  - Measured on maps 0-17 except 6: 3,136 vertices.
  - Against a harmonic fill from the rim: median |PC − fill| 53 units, with the PC about 40 above. Left at 0 they would be 2,000-5,700 units deep.
  - Enclosed non-zero islands inside a component keep their PS2 value on the PC.
  - Exceptions: map 6's blocked edge components stay at 0 on the PC; one map 7 corner vertex stays at 0 (rim 6,738); a map 18 hollow is at 279 on the PC (rim −342 to 717).
  - Where a sentinel band crosses a low channel, the PC keeps the channel low under the band. On He Fei (map 10) it does this under a bridge.

**Fix** (`sdf_compile.fill_sentinels`, called by `ps2_heightfield(fill=True)`):
- Every zero component whose whole rim is above 100 is filled from the rim. The fill is an onion-peel start followed by 300 Gauss-Seidel Laplace sweeps on the PS2 grid, before the upsample.
- **Breach (`_breach`):** a harmonic fill dams a sentinel band that lies between two low areas, which leaves a closed pit. For every local pit deeper than 100 that touches a filled vertex:
  - A path is searched from the pit bottom to lower genuine ground. It may cross at most 16 filled vertices, within 32 steps, and genuine vertices no higher than the bottom.
  - The filled vertices on the path are lowered linearly along it and fixed.
  - The rest of the fill is relaxed again. Genuine PS2 heights never change.
- Filled: 496 / 326 / 333 / 1,091 / 567 vertices on S24-S28; no component is left unfilled. Breached: 0 / 0 / 1 / 9 / 0.
- **Score against stock** (maps 0-17 without 6, 3,136 sentinel vertices, |PC − result| at the vertex):
  - Fill alone: median 52.9, mean 96.5.
  - With the breach: median 52.4, mean 95.2.
  - The breach acts on maps 8, 10 and 16 and improves each of them (map 10 mean 201 → 193). It changes nothing elsewhere.
- Only `SDFV` changes: heights within ±1 PC vertex of a sentinel, and normals. The height scale, `SDFC`, `SDFI` and file sizes are unchanged.
- `manifest.tsv` gains the columns `sentinels`, `zero_kept`, `carved`, `pits`, `walk_pits` and `walk_pit_cells`.

**Scan** (`sdf_compile.py holes`): a closed local pit deeper than 300 units, found by flooding upward from each local minimum. A flood that spills within 16 vertices is a pit; a larger one is a basin and is ignored. Counts are against NoEnter ≠ 1. The installed files are the "before" state.

| Map | Pits on walkable cells, before → after (walkable cells) | Free cells steeper than stock's maximum (relief > 3,149), before → after | Free-cell relief max, after |
|---|---|---|---|
| S24 Jiang Dong | 186 (3,550) → 1 (5, on the rim) | 2,122 → 0 | 884 |
| S25 He Bei | 139 (2,952) → 0 | 1,327 → 0 | 768 |
| S26 Tong Gate | 76 (1,526) → 0 | 1,107 → 0 | 562 |
| S27 Ru Xu Kou | 249 (6,361) → 0 | 594 → 0 | 1,090 |
| S28 Jie Ting | 189 (3,639) → 0 | 921 → 0 | 890 |
| Stock 0, 1, 4, 9, 10, 11, 13 (control) | 0 | — | stock free cells: p99 700, max 3,149 |
| Stock 7 (Chi Bi, re-made on PC) | 3 (52) | — | — |

The one pit left that touches walkable cells is genuine PS2 relief: none of its vertices lies over a sentinel.
- **S24, vertex (224, 196), world (49,000, 56,000):** a natural bowl 1,298 deep in blocked ground.
- Its 5 walkable cells (rows 214-215, cols 199-201, code 0) are on the lip, within about 100 of the spill level. It is not a trap.

Without the breach, S27 kept one fill-made pit:
- **Where:** vertex (150, 64), world (16,000, 37,500), 918 deep, 79 walkable cells.
- **How it formed:** a 4,000-level island of 4 PS2 vertices sits inside a sentinel area, under the converted fort (model 88, PS2 groups 4-7, placed at y 4,000). The fill rose between the island and the 4,000 lowland to the west.
- **Fix:** the breach opens it with 9 carved vertices.

Most stock "hole" cells (`0x4000` clear) are NoEnter-walkable: 424-11,098 per map on the maps scanned. They are not drawn, but their `SDFV` heights stay valid, so they are not traps. They probably lie under walk-through props. [low] The new maps have none.

**Other checks:**
- **Enclosed walkable pockets:** S27 has 3 regions outside the main one (8 cells, x 51,000-52,000, z 60,750-62,250). They are bordered only by half codes 4/5 and blocked cells, and probably connect to the main region through the free halves, so they are not traps. [med] The other maps have 1 region each.
- **Coll against SDF:** the placements' COLK triangles were cast vertically at every sentinel vertex. 82-96% of sentinel vertices have no collision surface above or below them, so the terrain is the only floor there. The fill rises more than 300 above the highest collision hit at 8 vertices (S25 6, S27 2), where terrain may show through a prop. [med] The rotation sense of placements was not settled, because both senses scored the same on stock.
- **NoEnter:** no change. All sentinels are fillable (`zero_kept` = 0) and mostly carry walk code 0, so blocking them would wall off intended ground.

## 9. The remaining per-map files: cells, logic, minimap and sound (2026-12-13)

This pass builds the 12 files per map that §6-8 did not cover. With them, each new map has the full set of 23 archive files from §2. Everything was checked statically; nothing was run in the game. Each map folder `extracted/port/stage_maps/ps2_KK/` (KK = 23-27) uses the PC archive names with the PC map number (24-28) and holds a `files.tsv`. The table lists all 23 files plus extras, with the archive path, size, SHA-1 prefix, method (copy / convert / derive / borrow / author), source and confidence.

### 9.1 Commands

| Script | Command | What it does |
|---|---|---|
| `tools/stage/stage_cells.py` | `build [K…]` | Writes the six cell files (plus `S26-step2.bin` for Tong Gate) |
| | `validate stock` | Re-derives every stock map's cells from that map's own PS2 data and scores them against the PC files |
| | `validate new` | Checks the new maps: grid sizes against the SDF, relief on free and blocked cells, alg against NoEnter, base points on free cells, connected regions |
| `tools/stage/stage_logic.py` | `build` | Copies the donor ground g1t pair and the SDF; writes area, alg, Act, WinCamera, the gimmickpac sub-file and sndstg; assembles `extracted/port/stage_maps/gimmickpac.bin` |
| | `validate` | Scores the alg/area/WinCamera/gimmickpac conversions on the 23 shared maps and checks the ground g1t pair against each SDF |
| | `files` | Writes `files.tsv` |
| `tools/stage/minimap.py` | `build` | Writes `mmNN.lzp` (and a `mmNN.png` preview) |
| | `validate` | Rebuilds the 23 stock minimaps byte-exact, then scores the registration and the alpha rule |

Run order: `stage_layout.py` (Opl2 + Coll, which `stage_cells.py` reads for BurnedCell), `sdf_compile.py new`, `stage_cells.py build`, `stage_logic.py build`, `minimap.py build` (it reads the NoEnter files), then `stage_logic.py files`.

### 9.2 Formats decoded

**Cell struct.** `FUN_00492ae0` calls the loader `FUN_004825e0` with ESI = `[0x75c440]` and EDI = map. It fills:

| Offset | File | Archive id |
|---|---|---|
| +0 | `stageNN-NoEnter.celbin` | 0x281 + map |
| +4 | `stageNN-SoukaArea.celbin` | 0x2AF + map |
| +8 | `S##-SlopeCell.bin` | 0x2DF + map |
| +0xC | `S02_2` / `S12_2` SlopeCell (maps 2 and 12 only) | — |
| +0x10 | `S##-BurnedCell.bin` | 0x2C6 + map |
| +0x14 | second BurnedCell (maps 2 and 12 only) | — |
| +0x18 | `S##-step.bin` | 0x2F8 + map |
| +0x1C | `step2` (maps 2 and 12 only) | 0x30F / 0x310 |

[high]

**`stageNN-Slope.celbin` (0x298 + map) is never loaded.** No code computes that archive id. A byte scan for 0x298 finds only struct-offset uses (in `FUN_004674d0`, `FUN_004cc460` and `FUN_004cda50`). stages.md's statement that `FUN_004674d0` loads the file is therefore wrong. The file is built anyway, because it is part of the archive set. [high]

**celbin** (NoEnter, SoukaArea, Slope, and SlopeCell, which has the same layout):
- Layout: u16 w, u16 h, then one byte per PC cell.
- Grid: the SDF cell grid (2× the PS2 grid), row-major, with rows running +z. Cell = floor(x / 250), floor(z / 250).

**Walk codes** (`FUN_004828e0`, `FUN_00482b00`). lx and lz are the local position in the cell (0-250).

| Code | Blocked where |
|---|---|
| 0 | Never (free) |
| 1 | Everywhere |
| 2 | lx ≤ lz |
| 3 | lx > lz |
| 4 | lx + lz < 250 |
| 5 | lx + lz ≥ 250 |

- Movement (`FUN_004ad220`, through `FUN_00482820` / `FUN_00482880`) tests NoEnter, so NoEnter is the walk blocker.
- `FUN_00482a60` returns true where SoukaArea = 0.
- On stock maps, codes 2/3 occur only on SDFC 0x2000 (other-diagonal) cells, and codes 4/5 on default-diagonal cells. The test itself is purely geometric. [high]

**BurnedCell:**
- Layout: no header, w·h bytes, one bit field per cell. It is queried by `FUN_00482d40` / `FUN_00482e10` with the bit in ECX. The code uses bits 1, 2, 3, 4 and 6.
- **Bit 3 = water.** `FUN_00485210` then returns the water height. It reads a global at +0x164ec+0x74, or calls `FUN_00488b50` on maps 6, 8, 11 and 16.
- The other bits are object footprints. Visually: bit 1 = walls and fences, bits 2 and 5 = broad building footprints, bit 4 = small props, bit 7 = fence outlines.
- The PS2 vertex data does not predict them.

[med]

**BurnedCell gates object collision (2026-12-14).** The object-collision queries first test a BurnedCell bit. If the bit is clear, they skip the object hash (`DAT_00760d3c`, 4,096 buckets, filled by `FUN_004b0d30` from `FUN_00493610`'s Opl2/Coll parts).
- **Bit 1 (0x02)**, `FUN_00482d40` with ECX = 1, gates the floor/height queries on objects: 0x41af9e → `FUN_004b24b0`; 0x41b09e, 0x42d045, 0x4635b1, 0x463779, 0x4d91f0, 0x584cad → `FUN_004b1070`.
- **Bit 2 (0x04)**, `FUN_00482e10` with argument 2, gates the wall push. It tests the cells at both ends of the move segment: `FUN_004b17c0` at 0x4b1898, and `FUN_00484970` at 0x48498a → `FUN_004b1ec0`.
- **Bit 2 or bit 1 on any cell along the segment** (`FUN_00483140`) gates the segment casts: `FUN_00485de0` → `FUN_004b26e0`, and `FUN_00486070` → `FUN_004b2100`.
- `FUN_004b1470` (called at 0x52df5d and 0x52fefe) reaches the hash with no gate. Its purpose is not traced.
- Bit 6 (ECX = 6) gates `FUN_004b12c0` (0x41b01d, 0x4d8d17), whose purpose is not traced. Bit 4 gates `FUN_00485170` (0x485192), the weapon-hit query on breakable objects (§15). Bit 7 makes `FUN_004b1070` return its first hit instead of the highest (0x4b10b9).
- The hash keys are unbounded: cells are 625·2ⁿ units, hashed into 4,096 buckets. The separate draw grid (`FUN_00487bb0`) clamps to 0-79,999 units. The largest new grid, 320 cells × 250 = 80,000, just fits.
- **Consequence:** with an all-zero BurnedCell, every prop on maps 24-28 was a ghost. The player walked through walls and could not stand on bridges or stairs (in-game report of 2026-12-14). The Opl2/ModelC/Coll data was correct: every C index is in range; every COLK entry is derived from its ModelC; and the C bbox overlaps the H bbox on 100% of the H+C parts, on new and stock maps alike.
- **Rule** (`stage_cells.burned_cells`):
  - Bit 1 = cells under the Coll triangles with |n·y| > 0.5.
  - Bit 2 = cells under any Coll triangle.
  - Every part that `FUN_00493610` inserts into the hash counts (sec5 type row +0x10 or +0x14 ≠ 0). A spare bit costs one hash probe; a missing bit makes a ghost prop.
  - Check on the five new maps: every cell under a Coll triangle of an inserted part carries its bit (0 missing, 20-unit sampling).
  - Both bits are dilated by one cell.
  - Rotation: x' = x·cos ry + z·sin ry, z' = −x·sin ry + z·cos ry, for both placement and part. The other sense scores S01 bit-1 recall 0.67 instead of 0.94.
- **Against the 23 stock maps** (`stage_cells.py validate burned`):
  - Bit 1: P 0.91, R 0.85 at dilation 0; R 0.96 at dilation 1.
  - Bit 2: P 0.85 at dilation 0. Stock bit 2 also covers ground away from any Coll, so its recall saturates at 0.62-0.64.
- Bits 3 (water), 4, 6 and 7 stay 0. Bit 3 is now set from the PS2 wet cells (§13). Bit 4 must be set too: it is the breakable-object mask (§15).

[high] gates (static); [med] rule

**STEP** (`S##-step.bin`):
- Layout: `PETS`, u16 w, u16 h, 8 zero bytes, then 1 byte per cell.
- The bytes are ground-material codes. Their use (footstep sound, dust) is assumed, not traced. [low]
- The PS2 codes 0xBB, 0x7B and 0x8B never occur in a PC file. They are remapped to 0x00, 0x70 and 0x82 (the global majority PC code at those cells).

[high] layout; [med] meaning

**`alg`:**
- A TBL of 4 sections: 18,432 + 18,432 + 100 + 256 bytes.
- Sections 0 and 1 are 384 × 384 1-bit grids, 48 bytes per row, LSB = lowest x, 1 = blocked. These are the AI grid and the walk grid.
- The PC row z is PS2 row H−1−z, where H is the PS2 grid height. Rows ≥ H are 0xFF on both versions.
- Sections 2 and 3 are the same on PS2 and PC.

[high]

**area:** a TBL of 5 sections (896, 3,072, 46,080, 60 and 24 bytes). It needs no transform. [high]

**WinCamera:** 24 × i32 world coordinates. The conversion is (x, −y, rows·500 − z), and −1 entries are kept. [high]

**`S##-Act.bin`:** 4-byte records. The empty form is `00ffffff 01ffffff 02ffffff 03ffffff`, shipped by maps 1, 6, 8, 17, 19 and 21. [med]

**gimmickpac** (`common/gimmickpac.bin`):
- A TBL of 23 records of 1,720 bytes each (PS2 entry 11 has 28).
- A record is 40 × 43-byte entries; the field layout inside an entry is not decoded [low]. An empty record is all 0xFF.

[high] layout

**sndstg:** the empty form is 24 bytes, `01000000 0c000000 0c000000 01000000 0c000000 00000000`, shipped by maps 0, 1, 5, 18, 19 and 22. [high]
The file is one sub-file (`count, offset, size`); the sub-file is `set count, {offset, size} per set` with 16-byte emitter records. Set 0 is the dry stage, set 1 the flooded one: FUN_0059A5E0 picks set 1 when the gimmick manager's flood is on (+0x70) and its state (+0x74) is 2, and FUN_0059A6C0 reads the same set. The empty form has only set 0, so Tong Gate's flood read past the 24-byte file. The bytes it read depend on the heap layout: the flood movie (movie254) crashed at 0x59A662, 2026-12-18. Since then `mods/sound/sndstg/sndstg22.bin` (which the new maps borrow through X-SNDSTG) holds a 32-byte two-set empty form, `01000000 0c000000 14000000 02000000 14000000 00000000 14000000 00000000`. [high]

**Minimap** (`ui/minimap/mmNN.lzp`):
- **Container:** one LZP2 block that holds the whole G1T, with no trailing 0x800 pad.
- **G1T:**
  - Header: `GT1G0500`, size, table offset 0x20, count 1, two zero words, flags[0] = 1, then the offset table (4).
  - Texture header: `10 01 <log2 dims> 00 00 10 01 00`.
  - Pixels: RGBA8, bytes in B, G, R, A order (corrected in §13.4; this said R, G, B, A).
- **Texture size:** a power of two ≥ the cell grid. Stock files use 128², 256 × 512, 512 × 256 and 512²; some have spare room for the glyphs (the 256² maps 0, 2, 15 and 20 use 512 × 256). The writer is byte-exact on both non-square shapes. The new maps use the smallest fit, which gives one new shape, 256² for S25.
- **Map placement:** at texel (0, 0), 1 texel per PC cell, not flipped. Alpha is 0 or 255, and alpha > 0 where the stock NoEnter code ≠ 1.
- **Exe table at 0x753B70**, one row per map: {n gimmick glyphs, n base glyphs, map rect index, first gimmick rect, first base rect, f32 W, f32 H}.
- **Rect table at 0x713910**, 16-byte records: {u16 0, sub, x, y, w, h, tex w, tex h}, 272 entries (0-271). The same atlas also carries the base and gimmick glyphs on stock maps.

[high] container and G1T; [med] the tables

**PS2 sources:**
- **Walk codes:** the PS2 walk code of PS2 cell (r, c) is the **last rgba byte & 0x7F** of the part-0 vertex record (geometry entry 1032+k) at that cell. Bit 7 is set on most cells, and its meaning is unknown. This corrects §1, which says "None found".
- **Code transform:** with the row flip, one PS2 cell becomes a 2 × 2 PC block. The block's codes, in the order (0,0), (0,1), (1,0), (1,1):

| PS2 code | PC block |
|---|---|
| 0 | 0, 0, 0, 0 |
| 1 | 1, 1, 1, 1 |
| 2 | 2, 0, 1, 2 |
| 3 | 3, 1, 0, 3 |
| 4 | 1, 4, 4, 0 |
| 5 | 0, 5, 5, 1 |

[high]
- **Other PS2 entries:** STEP is 1144+k, `alg` 129+k, area 37+k, WinCamera 889+k, the minimap 976+k (256² 8-bit; it covers the whole map stretched, u = x·256/W, with no flip), and gimmickpac entry 11, sub-file k.

### 9.3 Decision per file

| # | File | Method | Source | Why | Conf. |
|---|---|---|---|---|---|
| 2 | `stageNN.g1t` | copy | Donor's `stageNN.g1t` (§8.5) | `SDFX`/`SDFT`/`SDFC` layer ids and `SDFB` blend maps are the donor's. Checked: 16 textures (12 DXT5 512² layers + 4 format-7 1024² blend maps); `SDFX`/`SDFB`/`SDFM` match the donor's; every layer id is in range. | high |
| 3 | `stageNNlow.g1t` | copy | Donor's | One baked 2048² image of the donor's geography; drawn only far away | med |
| 12 | `S##-step.bin` | convert | PS2 STEP 1144+k | 2×, rows flipped, three PS2-only codes remapped. The PC re-painted many codes, so stock agreement is moderate (9.4). | med |
| 13 | `S##-SlopeCell.bin` | convert | PS2 walk codes | = NoEnter. The relief refinement helps only with PC heights (9.4). | med |
| 14 | `S##-BurnedCell.bin` | derive | `Opl2` + `Coll` footprints | Bits 1 (floor gate) and 2 (wall gate) from the placed Coll triangles, 1-cell dilation (§9, BurnedCell gates). All zero disables every prop collision. Bit 3 (water) stays 0. | med |
| 15 | `stageNN-NoEnter.celbin` | convert | PS2 walk codes | The PS2 data is the walk mask (9.4) | high |
| 16 | `stageNN-Slope.celbin` | convert | Same as SlopeCell | Never loaded; written for completeness | med |
| 17 | `stageNN-SoukaArea.celbin` | author | All 1 | All-1 is the stock form on maps 0, 1, 5, 15, 18, 19 and 22. The zeros correlate with the water maps (3, 6, 7, 21). | med |
| 18 | `area/areaNN.bin` | copy | PS2 37+k | PS2 = PC on 20/23 maps; no transform | high |
| 19 | `algo/algNN.bin` | convert | PS2 129+k | Rows flipped within H (9.4). Not a copy, unlike §1's verdict. | high |
| 20 | `S##-Act.bin` | author | Stock empty form | The PS2 has no Act table | med |
| 21 | `WinCameraNN.bin` | convert | PS2 889+k | Exact on 23/23 | high |
| — | gimmickpac sub-file | copy | PS2 11, sub-file k | PS2 = PC on 19/23. Records 24-28 of a 29-record `extracted/port/stage_maps/gimmickpac.bin`. Index 23 is an all-0xFF filler, because PC map 23 does not exist. | high |
| 22 | `ui/minimap/mmNN.lzp` | convert | PS2 976+k + NoEnter | RGB = PS2 minimap, bilinear-stretched to the cell grid; alpha = NoEnter code ≠ 1. A map-only atlas (no glyphs). | med |
| 23 | `sound/sndstg/sndstgNN.bin` | borrow | PC `sndstg00.bin` | Stock 24-byte empty form | high |

The other 8 files (rows 1 and 4-11) are §6-8's outputs, copied into the same folders. Tong Gate also gets `S26-step2.bin` from PS2 1174. It has no PC slot: `step2` is hard-coded to maps 2 and 12.

Per-map sizes: S24 320 × 256 (38.0% of NoEnter cells free), S25 256 × 256 (43.8%), S26 320 × 256 (41.7%), S27 256 × 320 (46.7%), S28 320 × 320 (47.8%). Minimap textures: 512 × 256, 256², 512 × 256, 256 × 512 and 512².

### 9.4 Validation

Each derivation was rerun on the 23 shared maps from those maps' own PS2 data and scored against the stock PC file:

| File | Agreement with stock PC (per map, then pooled) | Notes |
|---|---|---|
| NoEnter (exact code) | 0.96-1.00 on 21/23 maps; map 7 0.712, map 21 0.832; pooled 0.963 (blocked-vs-free 0.966) | Maps 7 and 21 (Chi Bi, HAVOC) were re-made on the PC. No unknown codes. [high] |
| SlopeCell | 0.925 pooled (0.73 on map 7, 0.73 on 21) | See the relief test below. [med] |
| step | 0.14-1.00, pooled 0.588 | Codes 0x33/0x55 were added on the PC and many cells re-painted. A (layer mask → code) table scores 0.81 in a half-split test, but it is not used: the donor layers sit at the donor's positions. [med] |
| alg sections 0/1 | Pooled bit agreement 0.933 / 0.964 (as-is copy: 0.67-0.97) | Maps 7 and 21 0.76-0.84. Rows ≥ H match on 23/23. Sections 2/3 match on all except map 7 section 2. Map 22 matches whole-file. [high] |
| area | 20/23 byte-identical (7, 9, 12 differ) | [high] |
| WinCamera | 23/23 exact | [high] |
| gimmickpac | 19/23 identical (7, 12, 14, 16 differ) | [high] |
| Minimap G1T/LZP2 writer | 23/23 stock files rebuilt byte-exact from their decoded pixels | [high] |
| Minimap alpha rule | Stock alpha against stock NoEnter: 0.92-0.99 (map 19 0.82). Against the PS2-derived NoEnter: about the same, except map 7 (0.70) and 21 (0.82). | [high] |
| Minimap registration (PS2 grey against walkability, r; flips and offsets up to ±12 cells searched) | No flip and zero offset is the best fit on k0 (0.57), k1 (0.72 / 0.64), k4 (0.41), k9 (0.60 / 0.61) and k17 (0.56). k13 is best at dx −6 (0.35 / 0.44; 0.23 / 0.33 at zero offset), about one PS2 minimap texel. The second value is a non-monotone score, r against −\|grey − median walkable grey\|. It suits maps whose walkable ground is mid-grey between dark water and bright cliffs. | No consistent offset (k13 −6, k23 +6), and 320 × 256 k9 fits at 0, so the stretch model holds. The PC art is redrawn, so the RGB is only a guide. [med] |

**SlopeCell relief test.**
- Stock SlopeCell = NoEnter plus extra steep cells. Stock NoEnter as-is scores 0.953.
- Adding stock-SDF relief (max − min of the 4 corners) > 160 raises it to 0.973. A leave-one-out fit picks T = 160 on every map.
- With the PS2-derived heights the same rule made things worse: 0.925 → 0.920 (better on 7 of 23 maps; smoothed heights 0.907). The build therefore uses SlopeCell = NoEnter. That figure predates the sentinel fill (§8.6). With the filled heights the rule now helps: 0.925 → 0.934 pooled, at the same T = 160. The build still uses SlopeCell = NoEnter, so this is an open option.
- On the stock maps, Slope.celbin free ⊆ SlopeCell free holds with 0 violations.

**New maps** (`stage_cells.py validate new`, `minimap.py validate`):

| PC | k | Grids = SDF | Median relief free / blocked | alg sec1 against NoEnter (flipped / not) | ACT+POIN points on free cells | Free regions | Minimap r (no flip, offset 0; linear / non-monotone) |
|---|---|---|---|---|---|---|---|
| 24 | 23 | yes | 22 / 183 | 0.960 / 0.783 | 107/107 | 1 | 0.28 / 0.32 (0.31 / 0.38 at dx 6) |
| 25 | 24 | yes | 11 / 207 | 0.971 / 0.804 | 147/147 | 1 | 0.47 |
| 26 | 25 | yes | 0 / 158 | 0.989 / 0.793 | 127/128 | 1 | 0.03 / 0.24 (best of all flips and offsets) |
| 27 | 26 | yes | 18 / 170 | 0.918 / 0.841 | 118/118 | 4 | 0.57 |
| 28 | 27 | yes | 0 / 188 | 0.961 / 0.764 | 174/174 | 1 | 0.51 |

- Blocked cells sit on steep ground and free cells on flat ground.
- The independent PS2 `alg` grid agrees with the derived NoEnter only after the row flip.
- Every base and structure point lies in the main free region. The one exception is a Tong Gate point that sits on a blocked cell next to the main region.
- The Tong Gate minimap's grey spans a narrow, dark range: dark water, mid-grey plain, bright cliffs. The linear score is therefore about 0. The non-monotone score is best at no flip and zero offset (0.24; every other orientation ≤ 0.16). The visual check agrees: the central plain and the south-west castle line up. [med]

### 9.5 What the engine side must supply

- **Archive slots** for the 23 files per map, at the PC ids of §2 / stages.md (map 24-28). The cell ids are 0x281 / 0x2AF / 0x2DF / 0x2C6 / 0x2F8 + map; 0x298 + map is never read.
- **gimmickpac:** resolved (map_extension.md §2.3): the loader copies exactly 23 sub-files and both readers index by map id, so the 29-record pack cannot work; the DLL reads `mods\ps2\common\gimmickpac-NN.bin` per map (`gimmickpac.bin` here is obsolete). The live records of maps 24/26/27 reference Act ids, and the Act files are empty, so the first test runs without them (`install_new_maps.py` installs them only with `--gimmicks`).
- **Minimap tables:** resolved (map_extension.md §2.2): a rect cannot be appended past 271 (the same index reads the runtime position table 0x7655E8), so each new map reuses a stock rect of the same size (135, 261, 135, 270, 15). `minimap.py` sizes each texture to that rect (mm25 is 512×256). Superseded for the glyphs by §19: the DLL now relocates both tables and appends the base glyph rects past 271; the row is `(0, N, R, 272 + 20n, 272 + 20n, W, H)`.
- **Water height** is never queried, because BurnedCell bit 3 is 0. The water-height code in `FUN_00485210` (special cases for maps 6, 8, 11 and 16) therefore needs no entry. The water flag itself is now set for Tong Gate, because it ships `Opl2w` (§11.3).
- **Far flag 0, env preset and briefing gate:** as in §2 and §8.5.

### 9.6 Risks for the first in-game load

- **Act / gimmick mismatch.** The Act file is the empty form, but the gimmickpac records of Jiang Dong, Tong Gate and Ru Xu Kou are live. How a gimmick record uses the Act table was not traced, so a gimmick (gate, ladder, rock) may do nothing or misbehave. This is the first thing to watch. [med]
- ~~**BurnedCell all zero.**~~ **Wrong, and the cause of the walk-through props (2026-12-14):** bits 1 and 2 gate all object collision. They are now derived from Coll (§9, BurnedCell gates). Bits 4 and 6 stay 0; what they gate is untraced. [high]
- **NoEnter is the PS2 mask.** It is the best-supported file (0.96+ on the stock maps). It ignores PC prop changes, but the new maps' props are the PS2 ones.
- **SlopeCell = NoEnter** has no extra steep cells, so units may climb a little more than on stock maps.
- **step** codes are moderately reliable: footstep sounds and dust may be wrong on some surfaces.
- **Ground painting is the donor's geography** (§8.5). The minimap RGB is the PS2 art, so the two will not match.
- **The 0x753B70 / 0x713910 rows are not in the exe.** Without them the minimap reads past the tables.
- **gimmickpac index 23** is a filler. If the engine keeps 23 records and maps new ids some other way, use the per-map sub-files instead.
- **S26-step2** is unused unless the engine adds Tong Gate to the `step2` maps; nothing depends on it.

## 10. The briefing set (2026-12-14)

The preparation screen's OVERVIEW / BATTLEGROUND INFO page draws a small 3D battlefield: ground mesh, base slabs coloured by owner, and unit markers placed by a height lookup. `tools/stage/briefing.py` builds this set for maps 24-28 from the PS2 briefing data. The DLL serves it through the X-BRIEF site.

### 10.1 Engine path

- `FUN_0048b890` (only caller `FUN_005f98d0`) reads the map at 0x48B8AD (`mov esi,[eax+0x6ac]`) and stores it in `[obj+0x4340]`. The gates `cmp esi,0x11` at 0x48B8B3 and 0x48CE51 skip the load for map > 17. Every later read takes the map from esi or `[obj+0x4340]`: `FUN_0048ce50` loads the two KLDM packs, `FUN_0048d150` the two G1Ts, `FUN_0048d280` `briefing_light.bin` (0x313) and `FUN_0048d2e0` the HIMP. `[obj+0x4340]*0x60` also indexes the light file at 0x48BA0D, so the value must stay ≤ 17. The 18 light rows are identical.
- Ids (18 entries per family, so base + 22 is another family's file): 0x314+m `S##-BriefingBase.bin`, 0x326+m `-BriefingGround.bin`, 0x338+m `-BriefingBase.g1t`, 0x34A+m `-BriefingGround.g1t`, 0x35C+m `-HeightMap.bin`. Shared: 0x311 `BriefingMarker.bin`, 0x312 `BriefingMarker.g1t`, 0x313 `briefing_light.bin`.
- The draw code special-cases maps 0, 2, 3, 7, 10, 12, 13 and 14 (from 0x48BDCA, plus map 0 at 0x48C740). These are exactly the stock maps whose ground pack has more than one G1M. The base loop at 0x48BD0F draws, for base b < count/3, G1M `3*b + owner` (owner from the live base table `[0x75c430]+0x656f4`, stride 0x2a4).
- The HIMP sampler `FUN_0048cb50` reads cell (int(x*0.1), int(z*0.1)), clamped, as a **signed** byte (`movsx`).
- `[0x75c5ec]+4` (stored at 0x5F98F0) also holds the map, but none of its readers checked has a map-bound table.

**Before this change:** X-BRIEF was `S_DONOR`, so a new map showed its donor's complete briefing set (24→9, 25→1, 26→4, 27→10, 28→11). That meant the donor's terrain and base outlines, coloured by the new battle's base owners, with markers at the new map's coordinates. The screen was neither blank nor crashing.

**Now (`S_BRIEF`, `BriefResolve`):** for a new map with all five files registered, the DLL points the entries base + `kBriefHost` (1, Hu Lao Gate: one ground G1M, no special case) at the new files and returns 1. Size and offset are replaced, and zsize and chunk_table are set to 0. The originals are saved once and restored at the next X-BRIEF call. Any other new map still gets its donor, logged once. Vanilla maps are unchanged. While the host entries point at the new files, anything else reading ids 0x315/0x327/0x339/0x34B/0x35D would get them; only the briefing loader reads these ids.

### 10.2 Stock PC format (`briefing.py stock`: all 683 stock G1Ms rebuilt byte-exact)

- **KLDM** `KLDM0060`, u32 count, tag (`RG\0\0` ground, `AB\0\0` bases), then the G1Ms back to back. The archive stores the ground pack lzp2-compressed; the new files are served raw (zsize 0), like every other virtual file.
- **G1M:** stride 36, attributes position (float3), normal (float3), colour (D3DCOLOR) and uv (float2). The group holds STD meshes only. Each material is one texture with mode 4 (ground) or 2 (bases). Light blocks have flags 0x133.
- **Ground G1M 0:**
  - main submesh: 1024² DXT5 texture, with u = x/W and v = z/H; the vertex colours follow the SDF colours (≈ 255 - (255 - g)·0.5);
  - skirt down to y = 0: 256×128 texture;
  - walls: 64×32 texture;
  - optional water.
- **Bases:** 3 G1Ms per base, textures 0/1/2 (blue/red/yellow 8×8). `BriefingBase.g1t` is byte-identical on every map.
- **G1T** `GT1G0500`.
- **HIMP:** `HIMP`, u16 w = cells_x/4+1, u16 h = cells_z/4+1, f32 10.0, u32 0, then bytes. Units are 1/100 of world units. The values match the ground mesh at (10c, 10r) (stock rms 1.5-3), and every stock value is ≤ 127.

### 10.3 PS2 source and the build

- 948+k part 0 is the 256² TIM2 ground texture, with the same UV convention as the PC. Part 3 is the ground triangle list and part 5 the walls (no uv). 920+k holds one VIF mesh per base, in base order; a trailing record with offset 0 means no base, which the PC also drops (as on map 16).
- PS2 → PC transform: (x, -y, H - z). The PS2 briefing ground equals SDF/100 + b, with b = -0.6 to -1.2 on these maps.
- `briefing.py build [K]` writes `extracted/port/stage_maps/ps2_KK/S##-Briefing*.{bin,g1t}` and `S##-HeightMap.bin`:
  - **Ground:** a grid every 2 cells sampled from the installed SDF (`extracted/port/stage/sdf`), with normals from central differences. It adds a skirt on four sides and the PS2 part-5 walls (double-sided, box UVs, S04's 64×32 wall texture), and uses S04's light blocks.
  - **Main texture:** the PS2 TIM2, Lanczos-upscaled to 512², alpha 150, DXT5. When `brief/up/gKK.png` (a Real-ESRGAN x4 of `export-ground`'s `brief/in/gKK.png`) exists and its 4× box reduction is within `UP_MIN_PSNR` (24 dB) of the PS2 picture, the build resamples that to 512² instead (§10.6).
  - **Bases:** the PS2 meshes, 3 G1Ms each, S01's light block.
  - **HIMP:** built from the same heights.
  - **Base g1t:** a copy of stock S00's.
- **Shift:** every height (ground, walls, bases, HIMP) is lowered by floor(min ground) - 2, so the HIMP fits the signed byte. Ground y then runs from about 2 up to 116. The markers take their height from the HIMP, so they stay consistent with the shifted ground.

### 10.4 Results (`briefing.py validate`: all pass)

| PC map (PS2 k) | b | shift | ground y | HIMP w×h, max | bases | wall faces |
|---|---|---|---|---|---|---|
| 24 (23) | -1.07 | 33 | 2.4-116.1 | 81×65, 116 | 9 | 412 |
| 25 (24) | -1.17 | 46 | 2.0-101.9 | 65×65, 98 | 12 | 312 |
| 26 (25) | -0.77 | 66 | 2.9-103.6 | 81×65, 103 | 9 | 244 |
| 27 (26) | -0.96 | 29 | 2.7-89.7 | 65×81, 90 | 9 | 28 |
| 28 (27) | -0.62 | 27 | 2.4-73.9 | 81×81, 73 | 13 | 0 |

The validation checks:

- |HIMP - mesh| ≤ 0.5;
- r(HIMP, SDF) = 0.9999;
- the G1M and KLDM round trips;
- the texture sizes;
- base slab height minus ground of about -5 to +3, as on stock.

Two bases are outliers, both faithful to the PS2 data: S27 base 1 floats about 28-30 units above the ground, and S28 base 3 sits 5-9 units above it.

`install_new_maps.py` lists the five files as optional entries. The DLL registers them from `mods\ps2\stage\briefing\` and logs `ps2maps: map N briefing set: own|donor's`.

### 10.5 Open points

- Untested in game.
- The texture is a 256² source upscaled to 512², so it is softer than stock (1024²).
- The wall UVs and colours are guesses.
- The camera and marker framing are assumed to use only the HIMP and the mesh, so the shift is assumed safe.
- The HDD cache, if enabled, keys files by id, so it would cache the host entries under Hu Lao Gate's id (map_extension.md §5 item 2).

### 10.6 Striped / black pause map on 24-28: a malformed upscale input (2026-12-20) [high]

User test (2026-12-20): on maps 24-28 the pause map "has lines, black colouring on some areas"; the stock maps look right.

**Cause.** The installed `S24-S28-BriefingGround.g1t` (2026-12-20 00:23) came from Real-ESRGAN upscales of the five pictures that `briefing.py export-ground` wrote, and those pictures were malformed:
- `export_ground` passed RGB 3-tuples to `g1t_write.write_png`, which always writes colour type 6 (RGBA). Each `brief/in/gKK.png` therefore held 256 × (1 + 3·256) = 196,864 bytes of RGB rows under an RGBA header (RGBA needs 262,400).
- Checked: the filter bytes are all 0, and the data read with a stride of 3 equals the PS2 picture exactly on all five maps.
- Read as RGBA, every row is a skewed mix of pixels, and the data runs out after 192 of the 256 rows. Real-ESRGAN upscaled that: horizontal stripes over the top three quarters and black below.
- The 4× box reduction of each `up/gKK.png` scores 11.0-15.2 dB against the PS2 picture. For comparison:
  - real Real-ESRGAN x4 outputs of other PS2 art (`ps2art/in` → `up`: btl25-29, c20_v0, c22_v1) score 32.7-39.2 dB;
  - a Lanczos x4 scores about 39 dB;
  - the same Lanczos x4 shifted by 2 source pixels scores about 21 dB.
- A software render of the installed ground mesh with the installed texture shows the user's picture: stripes, and the bottom quarter of the map black.

The mesh itself is fine:
- The main UVs stay in 0..1.
- The skirt and walls repeat their small textures (u up to 14 and 45).
- The `.bin` and HeightMap files rebuild byte-identical to the installed ones.
- Renders with the Lanczos texture are clean on all five maps, and so are the five decoded textures.
- The dark areas left are in the PS2 art itself: rivers and lakes, and S25's dark rock. S28's straight green/brown edge at the lower left is in the PS2 picture too.
- The texture headers match stock (`10 08 dims 00 00 10 21 00`: 1 mip, DXT5, flag 1). Ours are 512² with alpha 150; stock is 1024² with alpha about 126-201.

**Fix (`briefing.py`, `g1t_write.py`).**
- `export_ground [DIR]` writes RGBA and checks each file by reading it back.
- `g1t_write.write_png` now refuses anything that is not w·h RGBA tuples.
- `main_texture` takes `up/gKK.png` only if its 4× box reduction is at least `UP_MIN_PSNR` = 24 dB from the PS2 picture. Otherwise it logs `REJECTED ...` and uses the Lanczos x4 of the PS2 picture. The current `up/` set is rejected on all five maps.
- `build` and `validate` take `--out DIR` (writes `DIR/ps2_KK/`), and `build` takes `--art DIR` (reads `DIR/up/`).

**Built** into `extracted/port/stage_maps/briefing_fix/ps2_KK/` with the Lanczos texture, and `validate` passes on all five maps. Only the five `BriefingGround.g1t` differ from the installed files. Corrected upscale inputs are in `extracted/upscale/ps2art/brief/in_fixed/`.

**Open.**
- A Real-ESRGAN set needs a new GPU run on `in_fixed/` (or on `in/` after a fresh `export-ground`). Then run `build --art` on a folder whose `up/` holds the results, and check the logged dB.
- The PS2 art is coloured, while the stock briefing grounds are near-grey. This is a style difference, not a defect.
- `TEX_SIZE` is still 512, so a 1024² upscale is halved. A 1024² texture, as on stock, would keep the upscale's detail.
- `build_all` keeps existing gpu-class files and checks them by presence and size only, and the striped files have the right size (297,036 bytes). So the five installed `.g1t` must be replaced by hand from `briefing_fix/`.
- The canonical `ps2_KK/` copies keep the striped `.g1t` until a plain `briefing.py build` runs.
- distribution.md and installer_pipeline.md call the installed briefing grounds "the Real-ESRGAN variants". A texture pack built from the current install would ship the stripes.

## 11. Water, and the Tong Gate barriers (2026-12-14)

`tools/stage/stage_water.py` reads and writes the PC water files and builds Tong Gate's water from the PS2 sheet 180. `stage_layout.py` calls it for maps 23-27, so a layout rebuild keeps the water.

### 11.1 Commands

- `stage_water.py check`: rebuilds all 17 stock `Opl2w` files and all 1,478 stock water G1Ms byte-exact, and checks the invariants below. Result: 0 failures.
- `stage_water.py build [K ...]`: writes `S##-ModelR.bin`, plus `S##-Opl2w.bin` when the map has a PS2 water sheet, into `ps2_KK/`.
- `stage_water.py validate`: checks the built files against the stock invariants, the PS2 sheet, the terrain and the cells.
- `stage_layout.py gates`: checks the gate-group rule (§11.5) on the shared maps and lists what it picks on maps 23-27.

### 11.2 Stock format

`S##-Opl2w.bin` (all 17 parse to the exact file size):

| Offset | Content |
|---|---|
| 0x00 | u32 `off2` = 0x20 + 80·n, then 12 zero bytes |
| 0x10 | u32 n, then 12 zero bytes |
| 0x20 | n entries of 80 bytes (layout below) |
| `off2` | u32 n2 (1-7), 12 zero bytes, then n2 flow records |

Each entry is `{f32 pos[4], 16 zero bytes, f32 bbmin[4], f32 bbmax[4], u32 id, 0xFFFFFFFF, 0, 0}`:
- pos is (x, 0, z, 1). On every stock entry x and z are multiples of 4,000, but only the positions are on that grid: the meshes are not cut to it (S05's entry reaches local z −514, and the largest bbox is 18,473 × 12,123).
- The 16 zero bytes are the rotation.
- The bbox is local and equals the G1M's GM1G bbox.
- `id` is the `ModelR` index. Ids run 0..n-1 in order, and n equals the `ModelR` count.

A flow record is `{u32 index, u32 m, u32 size = 96m − 16, f32 speed (sometimes 0)}`, followed by:
- 3m points xyz1: per cross-section, the centre, the right and the left point.
- 3m − 2 planes {n, d}: section 0, then per segment its left edge and its right edge (normals inward), then the next section (normal = flow direction).

The flow block is stored at `[0x75C44C]+4` (0x48B096) and never read. The other references (0x48F570/5CA/5D3, 0x490B13, 0x490E3A/52, 0x492B2F) only allocate or clear it.

`S##-ModelR.bin` is KLDM `IR`, one G1M per entry. All stock water G1Ms have the same structure:
- one joint, one material: tex 0 type 128 and tex 1 type 129, tile 4 × 4. It is the same on all 17 maps although their `Model.g1t` banks differ, so it does not index the stage bank; most likely `StreamWater.g1t` (archive 0x12E, loaded by `FUN_0049ff50`). [med]
- shader params `wtRfIdx` (1.33, the refractive index, on every stock G1M), `wtDep`, `wtRfCol`, `swSpd`.
- vertex stride 60: position, normal (0, 1, 0), colour (alpha 0 fades a shore edge), uv0 = uv1, and semantic 6 = flow direction xyz1.
- one 16-bit strip, one submesh (flags 63), and one mesh group `SWATER` (alpha).

Winding is mixed: 13,246 triangles face up and 566 face down, so the surface is drawn unculled.

### 11.3 Engine path

- **The water flag.** It is set per map (0x74EB44, read at 0x49029A, stored at stage+0x27FC0) and is 1 on exactly the 17 maps that ship `Opl2w`.
  - `FUN_0048b040` loads `Opl2w` (archive 0x1E0 + map) only when the flag is set. A missing file fails the stage load (0x48B073).
  - `FUN_00494070` creates one 0x188-byte water object per entry: pos/rot go to +0xF0, the bbox to +0x40, the world bbox to +0x60/+0x70. It binds `ModelR[id]` and inserts the object into the draw grid.
- **The water height.** `FUN_00485210` returns it only where BurnedCell bit 3 is set. The value is object 0's world bbox max y (+0x74), except on maps 6, 8, 11 and 16, where a grid search is used.
  - The new maps keep bit 3 at 0, so the water is visual only.
  - S05 is the stock precedent: flag 1, 2 entries and no bit-3 cell, with its object-0 height (4,950) above 85% of its terrain vertices.
- **Other sites the flag gates** (about 40 in all):
  - the cell queries at 0x484A38-0x4899B8;
  - a reflection pass, which runs only when the graphics setting byte 0x74CC0F ≥ 3 (0x492AA1 → `FUN_00497d00`, 0x4976CD);
  - the water objects' own life cycle: the ModelR table release at 0x4907C9 (stage+0x164D4, count +0x21C0), update at 0x490FB0 (`FUN_00494260`), draw at 0x4910D0 (`FUN_00496950`), reflection at 0x491264 (`FUN_00497680`), and the `Opl2w` load at 0x492B3F (`FUN_0048b040`). None of them loads another file or reads a per-map table;
  - a pool of rideable dynamic water objects at `[0x75C4B4]` (0xBC-byte slots, +0xB4 → an object with the same layout). Its capacity is counted from the mission's 0x280-byte unit records (0x4C11C3 loop, stored at 0x4C1378). It is filled by a unit update (0x4FE1F2 → `FUN_004d0bd0`), so it holds entries only where such units exist. Setting the flag adds no entries: it only allows stock behaviour.
- **The host slot.** `Opl2w` is the only family whose host entry (0x1E0 + 22 = 0x1F6) is empty in `LINKDATA_UK.IDX` (12-byte rows `{size, …}`, all zero on maps 0, 1, 15, 18, 19 and 22). Every other family is served through a host slot that holds a stock file. Whether `Resolve`'s repoint (size, offset, zsize 0, chunk 0, `loaded_size` kept) reads correctly through an entry that started empty is not proven statically, so the first in-game check is that Tong Gate still loads. Removing `S26-Opl2w.bin` alone turns the flag back to 0. [med]
- **The DLL** (`ps2maps.cpp`, `RegisterFiles`) sets `g_water[map] = 1` exactly when the map's files are registered and `mods\ps2\stage\obj\S##-Opl2w.bin` exists. In compiled code this is at 0x10017378: `g_water[n + 24] = registered && g_file[n][F_OPL2W] >= 0`.
  - When the files are not registered, the battle falls back to the donor's files with the flag at 0, as before.

### 11.4 Tong Gate's water

The PS2 sheet 180 is group 979, kind 34, texture 123, with no collision:
- 102 triangles on a 1,500-unit grid, flat at PC y = 8,500;
- it spans x 0-15,000 and z 6,500-20,000: the north-west lake behind the flood gate;
- area 114,750,000 units².

The build:
- The sheet is clipped to 4,000-unit tiles (Sutherland-Hodgman, fan triangulation). This is a conservative choice (small meshes, culled per tile), not a stock requirement. It gives 11 tiles, 194 vertices and 200 triangles, oriented up.
- Each tile is a copy of the template S04 `ModelR` #47, Guan Du's dammed pond at y 5,765 (`wtDep` 140, `swSpd` −2). Lighting, material, shader params and mesh group are kept byte-exact; only the vertex buffer, the strip, the submesh counts and the bbox are replaced.
- Vertex values: uv = (x, zmax − z) / 2,700 (the template's texel density, 2,613-2,750 units per uv), colour 255, tangent (0, 0, −1, 1) as in the template.
- One flow record over the sheet: m = 2, sections at x 0 and x 15,000, speed 0.

The output is `S26-ModelR.bin` (23,072 B) and `S26-Opl2w.bin` (1,104 B). The other four new maps keep the 16-byte empty R and have no `Opl2w`: no PS2 group of kind 34 exists on them.

`validate` results, all passing:
- 11 entries = 11 G1Ms, and the stock invariants hold.
- The template sections are unchanged.
- The tile area equals the sheet area.
- Water y is 8,500.
- 1,836 cells lie under the sheet; 1,118 of them have terrain below the water (median depth 501).
- The 72 NoEnter-free wet cells are all the bridge (model 109 at (14,500, 8,750, 15,500)) and all carry BurnedCell 0x02.
- BurnedCell bit 3 is 0 everywhere.

### 11.5 The "buggy barriers"

- **Most likely: props that did not block, already fixed.** [high on timing, med on cause]
  - The last game log is from 00:01:45 and the BurnedCell gates were installed at 00:24:24, so the user's run had no object collision at all (§9.6). Every barricade, wall and bridge was a ghost; that also explains the fall through the bridge.
  - Nothing found statically points to a second cause:
    - **NoEnter.** 3% of S26's blocked-next-to-free edge cells have no mesh, relief or water to explain them (stock 0-3%; S24 7%, S25 6%, S27 11%, S28 7%). These are slivers of 1-8 cells at hill edges.
    - **Collision with no visible mesh.** Coll walls 50-250 above the ground with no H mesh within one cell cover 8 cells on S26 (S24 2, S25 71, S27 105, S28 95; mostly the ambiguous donor S10 #38 on S28). One invisible raised floor cell. Group 173 (C-only floor at 8,200) and the primitive boxes add none.
- **A real data error, fixed.** Three stage gates had group −1:
  - He Bei (S25): PS2 group 122.
  - Tong Gate (S26): PS2 groups 209 and 210, model 30 at (18,000 / 25,000, 8,100, 40,500), ry 180.
  - Cause: their ACT points 3201 / 3301 sit on the gate model (local (1,500, 419)), not at the placement, so the 2-unit match missed them.
  - On every stock gate, the gate placement carries (32 + i)·100 + 1. The object loader splits that into gate index and part at 0x493BC3.
  - `stage_layout.gate_group` now matches a kind-6 group to the gate point (base ≥ 32, part 1) inside its PC bbox. Result: 14 of 14 on the shared maps, including S16's third gate, which the PC moved 500 units.
  - Rebuilt `S25-Opl2.bin` changes only place 124 (group −1 → 3201, bytes 0x30B0-0x30B3). `S26-Opl2.bin` changes only places 203 and 204 (−1 → 3201 and 3301, bytes 0x3BC0-0x3BC3 and 0x3BF0-0x3BF3). BurnedCell recomputes identically on all five maps.
  - Those byte offsets are stale since §12: the model table grew by 8 × 48 = 0x180 bytes, so every placement moved.
  - What a gate object with no group does in game was not traced. The likely result is a gate that never opens. [med]

### 11.6 Open points

- The water look is the template's. The PS2 sheet's own texture 123 and colours are not used.
- The flow record is synthetic, but it is never read.
- The water is out of reach (NoEnter blocks it), so no unit wades or swims. If the user wants wading, set bit 3 on the free shore cells; S05 shows that the visual-only setup is valid.
- The 71xx kind-6 groups of the shared maps (S02, S03, S04, S08, S16, S19) stay −1. Superseded by §14: gate bodies with no ACT point now get 71xx (one on S26).
- The engine consumers of the gate group (obj+0xE4 / +0xE8) are not traced.

## 12. Origin template models: siege weapons and catapult shots (2026-12-14)

**Symptom.** On He Bei (map 25, scenario 53) the guard C-EFFECTID (ps2content.cpp, 0x4BB6FC) logged "effect id" 0x13 and 0x12 (caller 0x4FB2D8), 0xD (0x4D489E) and 0xC (0x4D39AE). Before the guard, the game crashed there.

**Root cause [high]: these are not effect ids, and the map data is missing.**
- `[0x75C444]` is the `COpl` object (RTTI `.?AVCOpl@@`, vtable 0x71E4A8, created at 0x48F470). Its loader `FUN_0048af80` sets +0x28 = sec4 count and +0x20 = the sec4 records (0x3C0 = 960 bytes each, 0x48AFD0-0x48AFDC). It also sets +0x2C = 250 and +0x30 = the sec5 type table.
- So the "table" at +0x20 is **`Opl2` sec4**, and "entry +0x10" is the **sec4 part type**. `FUN_004bb680(type, owner, pos)` takes one of 16 slots at `[0x75C474]`, stores the index of the first part of that type, and calls `FUN_004bbb80`.
- `FUN_004bbb80` indexes the part array with that index unchecked. A miss leaves 0x7FFFFFFF, so the entry pointer becomes 0 and the read of `[0+0x10]` crashes.
- **Every stock map (0-22) places one collision-only model per type 12-19 at (0, 0, 0)**, with ry 0 and group −1. They are the PC form of the PS2 kind-0x80000000 templates (§6.1).
  - Each is one model with one part, no H/M/L, and a C/Coll entry. The sec4 record (apart from its indices), the model bbox and the Coll entry are byte-identical on all 23 maps.
  - Type 2 (one model with an H mesh, 16 placements at the origin) is also on every stock map.
- `stage_layout.py` skipped the templates on the old assumption that they were sec5 slots, so maps 24-28 had none of types 2 or 12-19.
- `[0x75C4C4]` gates every caller. It is not an element or weather flag: it is the stage sub-object stage+0x28254, set at battle start (0x498076) and cleared at teardown (0x49860E, which loops over stage+0x28254…). It was non-zero on He Bei, since the guard logged the calls behind it.

| Type | Caller (vtable slot 51 or hit code) | Model bbox (x × y × z) | Coll | Spawn sound / effect (`FUN_004bbb80`) | Slot radius +0x4C |
|---|---|---|---|---|---|
| 12 (0xC) | `CActCatapult` 0x4D3990 | 532 × 614 × 1134 | placeholder | SE 0x10D, effect 30 | 600 |
| 13 (0xD) | `CActBatteringRam` 0x4D4880 | 362 × 286 × 761 | placeholder | SE 0x10D, effect 30 | 400 |
| 14 (0xE) | `CActSpreadBow` 0x4D4F80 | 790 × 370 × 388 | placeholder | SE 0x10D, effect 30 | 400 |
| 15 (0xF) | `CActBallista` 0x4D4110 | 312 × 240 × 479 | placeholder | SE 0x10D, effect 30 | 200 |
| 16 (0x10) | `CActTigerTank` 0x4D4E60 | 336 × 454 × 459 | placeholder | SE 0x10D, effect 30 | 300 |
| 17 (0x11) | bullet 247 (0x4FB298) | 257 box | 24-vertex box | SE 0x110, effect 33 | 100 |
| 18 (0x12) | bullets 2, 246 | 160 box | 24-vertex box | SE 0x110, effect 33 | 100 |
| 19 (0x13) | bullets 1, 245 | 72 box | 24-vertex box | none | 100 |

- **Placeholder Coll:** the C entry of types 12-16 is the stock 4-vertex quad at y = −2000, shared by all five types. The collision is a dummy, and the type carries the identity and the model bbox.
- **Sound and effect** come from the byte tables at 0x4BBD48, 0x4BBD64 and 0x4BBD7C. The type-table row overrides (row +0x34, +0x40, +0x58) are 0 for 12-19.
- **The slot.** The update at 0x4BB8A0 tests the slot's sphere (position, radius +0x4C) against the camera frustum planes at `[0x75C468]+0x2824C`. The slot is therefore a positional emitter for the siege weapon or the shot while it is on screen. [med]
- `FUN_004bb7f0` is a sibling of `FUN_004bb680`. It registers by an explicit part index with explicit radii, so it does no type lookup.
- The names of SE 0x10D/0x110 and of effects 30/33 are not decoded.
- **Bullets.** BulletData rows 1/2 (flags 0x42/0x62, size 50) and 245/246/247 (flags 0x24, sizes 50/100/150) are the shots. Which officer or siege unit fires them was not traced; on He Bei, rows 1/245 and 2/246 fired.
- **Stock maps never lack these types,** so the skip was never the intended behaviour.

**Fix (data, no DLL change).**
- `stage_layout.py` now copies the primary donor's origin template models (`TEMPLATE_TYPES` = 12-19, `template_models()`) into every new layout. They go in before the converted props, so the donor parts stay ahead of the `ps2` ones.
- A new self-check asserts that every model's sec3 parts land on sec4 records of the donor's type, LOD pattern and body.
- **Type 2 is left out:** no `FUN_004bb680` caller asks for it, and adding it would change ModelH, Model.g1t and the BurnedCell at the origin. It is an open gap (below).
- Results, maps 24-28: +8 models, +8 parts and +8 placements each, and +6 ModelC/Coll entries (types 12-16 share one). sec5, the header, ModelH/M/L/R, Model.g1t and BurnedCell are unchanged, and every old placement is unchanged apart from model renumbering.
- **Validation.** Types 12-19 now hash identical to all 23 stock maps (model bbox, sec4 body, placement, Coll, ModelC). `--identity` on S01 and S07 is still byte-exact against stock.

| File | Bytes | md5 |
|---|---|---|
| `ps2_23/S24-Opl2.bin` | 264,420 | 0e03ae57504faf78d095771cd4fd96c3 |
| `ps2_23/S24-ModelC.bin` | 246,708 | eeb58af62ba0201cbfba2a82d54a6775 |
| `ps2_23/S24-Coll.bin` | 130,992 | efa6c6763ecbbc3e19a37ca5acb5c3e5 |
| `ps2_24/S25-Opl2.bin` | 321,556 | 05b12cf6926c6901e793bfd3c17f8812 |
| `ps2_24/S25-ModelC.bin` | 327,456 | c0c068d44c95ad1cce68781ab0969699 |
| `ps2_24/S25-Coll.bin` | 178,080 | d5db3ce5614c64ca7121d8aae68572ac |
| `ps2_25/S26-Opl2.bin` | 295,864 | 0d32abda0409b5038e0ab7731672a078 |
| `ps2_25/S26-ModelC.bin` | 290,892 | 67eaa2199348d56567013e62961b0b89 |
| `ps2_25/S26-Coll.bin` | 156,672 | 2af87e2f551f1137d32c69beb25fe427 |
| `ps2_26/S27-Opl2.bin` | 242,868 | e569d31dcc17ba6118bf532ae4f50a19 |
| `ps2_26/S27-ModelC.bin` | 177,288 | ee808942592e7f7e84610bc62b63edfd |
| `ps2_26/S27-Coll.bin` | 86,992 | cbf4eebeaf1252122d016618cd0113f0 |
| `ps2_27/S28-Opl2.bin` | 268,904 | a9eb448db6c4ff0df2afb39dac932fcd |
| `ps2_27/S28-ModelC.bin` | 170,780 | 0639ef551b886539912e45f276cf436a |
| `ps2_27/S28-Coll.bin` | 82,096 | 6044bc32a2d89d026a7924d29f70a5c7 |

- C-EFFECTID stays as a safety net. With the templates installed it should no longer log on maps 24-28.

### 12.1 Open points

- Type 2: what its 16 origin placements (H mesh 166 × 96 × 600, Coll reaching 1,300 below) serve. No lookup by type 2 was found.
- S10's extra origin model (type 245) is map-specific and not copied.

## 13. Shallow water, ground painting and the minimap from PS2 data (2026-12-14)

User report (2026-12-14): the maps are not drawn properly, neither the in-game minimap nor the map itself, at least on Tong Gate. On the PS2, half of Tong Gate is shallow water that you can walk and ride through. Everything in this section was found and built statically; none of it has been run in game.

What differed from the PS2:
- **Water.** The PS2 marks shallow water as a ground material in STEP (§13.2). The 2026-12-13 cells remapped those codes to dry ones, so the new maps had no BurnedCell bit 3, no carved river bed and no water mesh. Only Tong Gate's lake sheet was converted, and NoEnter keeps players out of it (§11.4).
- **Ground.** The blend maps and the low bake were the donor's (§8.5), so roads, fields and river beds followed the donor's geography, not the PS2 one.
- **Minimap.** The RGB came from 976+k, which is a baked grey render of the ground, not the minimap art. The art is entry 1445. The bytes were also written R, G, B, but the PC reads B, G, R (§9.2 was wrong; §13.4).

This supersedes three earlier statements:
- §11.4: "BurnedCell bit 3 is 0 everywhere", and "the other four new maps keep the 16-byte empty R".
- §8.5: the ground textures "must be copies of the donor's".
- §9.3, row 22: the minimap source.

### 13.1 Commands

| Tool | Command | What it does |
|---|---|---|
| `tools/stage/stage_wet.py` (new) | `validate` | Checks the water rules on the 14 stock maps with PS2 wet cells |
| | `report [K ...]` | Prints the water bodies of the new maps |
| `tools/stage/ground_paint.py` (new) | `validate [DN ...]` | Hold-out test of the painting predictor on the donors |
| | `preview K` | Writes PNGs to `extracted/port/stage/sdf/paint/`: the PS2 briefing ground, the old donor crop, the new painting, the low bake |
| `tools/stage/sdf_compile.py` | `new` | Now also carves the river beds and writes the painted `stageNN.g1t` / `stageNNlow.g1t` next to each SDF |
| `tools/stage/stage_water.py` | `build` / `validate` | Now also builds the shallow-water tiles; `validate` checks every bit-3 height lookup |
| `tools/stage/stage_cells.py` | `build` | BurnedCell now has bit 3 (it reads the Opl2w in `ps2_KK/`) |
| `tools/stage/minimap.py` | `build` / `validate` | Art from entry 1445, colour fit, B, G, R byte order |

Run order (added to §9.1's): `stage_layout.py`, `sdf_compile.py new`, `stage_water.py build`, `stage_cells.py build`, `stage_logic.py build` (or copy `stageNN.sdf` / `.g1t` / `low.g1t` from `extracted/port/stage/sdf/`), `minimap.py build`, `stage_logic.py files`. `stage_water.py` must run before `stage_cells.py`: the bit-3 rule reads the built Opl2w.

### 13.2 Shallow water

**PS2 encoding.** [high]
- A wet PS2 cell is a STEP 1144+k code whose low nibble is 0xB: 0xBB, and the rarer 0x7B and 0x8B. Nothing else marks it: the part-0 flags, rgba and c2 bytes do not.
- Water is otherwise only a ground texture. Only Tong Gate has a water mesh (sheet 180, §11.4).
- PS2 river beds are flat terraces.
- Wet PS2 cells per map: k23 1,552, k24 0, k25 3,027, k26 1,579, k27 409.
- Tong Gate's step2 (1174) has 4,256: that is the flooded state (§13.6).
- Stock maps 2, 3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 16, 17 and 20 also have wet cells.

**Stock PC recipe** (maps 4, 6, 8, 9, 10, 11, 14, 17, 20; `stage_wet.py validate`). [high]
- **BurnedCell bit 3** is set on the wet cells. On the stock maps those cells are mostly NoEnter-free: shallow water you walk through.
- **Carve.** The terrain inside a wet area is carved below the PS2 bed. At interior wet vertices the median is −251 to −272 on maps 4, 6, 8, 10, 11, 14 and 20. The rim cells are not carved.
- **Water bodies.** One flat Opl2w / ModelR water body per terrace, at the PS2 bed + 30 (maps 4, 8, 11, 14, 20) or + 50 (maps 6, 10, 17).
- Exceptions:
  - Maps 3 and 16: no carve, water at + 300.
  - Maps 2 and 12: the flood variants.
  - Map 13: carve −200, water at + 100.
- How well the rules below reproduce bit 3 across the stock maps, pooled:

  | Dilation | Precision | Recall |
  |---|---|---|
  | 0 | 0.920 | 0.698 |
  | 1 (used) | 0.833 | 0.788 |
  | 2 | 0.727 | 0.824 |

- Stock water objects minus the predicted surface: 0 on maps 4, 8, 11, 14 and 20; +20 on maps 6, 10 and 17.

**The rule for the new maps** (`stage_wet.py`):
- **Core cells.** A wet PS2 cell is core if its bed (the minimum of its 4 corners) lies within 60 of a terrace level of its connected wet area. A level is a 10-unit height bin with at least 8 cells.
  - Cells under the PS2 sheet take the sheet's height instead and are not carved. Tong Gate's lake is already 500 deep on the PS2.
  - Bodies smaller than 8 PS2 cells are dropped.
- **Bit 3.** The core cells, dilated by 1 PC cell. A cell is then left dry if the engine's height lookup would return another height there than its body's surface, because a neighbouring body's tile, or the sheet's, reaches over it. This drops 64 cells on Tong Gate (14,144 → 14,080) and 3 on Ru Xu Kou.
- **Carve.** PC vertices whose 4 cells are all core cells of one non-sheet body are lowered by 260.
- **Water mesh** (`stage_water.bed_tiles`). The water covers each body's core cells, grown up to 3 rings into cells whose lowest carved corner is below the surface.
  - Each mesh is cut per 4,000-unit tile per body: per-cell quads at the edges, merged runs inside.
  - Edge vertices where the terrain stands above the surface get alpha 0, which fades the shore.
  - The template is the same as §11.4 (S04 #47); uv = world / 2,700.
  - The entries are sorted so that entry 0 is the body with the most walkable cells (the engine's fallback, below).
  - The Tong Gate sheet tiles follow the bed tiles. A synthetic flow record is written when no sheet exists; it is never read.

**Bodies built** (`stage_wet.py report`):

| Map | Level → surface | PC cells | NoEnter-free |
|---|---|---|---|
| k23 Jiang Dong (S24) | 3,650 → 3,680 (3 bodies, the west shore) | 3,220 | 0 |
| | 4,850 → 4,880 (central stream) | 2,052 | 1,999 |
| k24 He Bei (S25) | none: no wet cells | 0 | 0 |
| k25 Tong Gate (S26) | 8,000 → 8,030 (the river through the centre, around the islands) | 7,584 (+36) | 7,419 |
| | 7,050 → 7,080 (4 bodies, the lower river) | 3,620 | 0 |
| | sheet 8,500 (the lake, §11.4) | 628 | 0 |
| k26 Ru Xu Kou (S27) | 3,300 → 3,330 (3 bodies) | 3,592 | 2,581 |
| | 3,750 → 3,780 | 972 | 962 |
| k27 Jie Ting (S28) | 3,100 / 4,000 / 4,750 / 5,500 (+30 each; stepped stream) | 500 / 404 / 340 / 160 | 482 / 387 / 316 / 154 |

**Engine path** (objdump). [high] on the code; [med] on the in-game effect
- **FUN_00485210** returns the water height for a point.
  1. It requires the water flag at stage+0x27FC0 (the 0x74EB44 row; the DLL sets it when the map ships an Opl2w).
  2. It requires BurnedCell bit 3 at the point (FUN_00482d40, ecx = 3).
  3. It then reads the map id at 0x48523C (`8B 80 AC 06 00 00`). For maps 6, 8, 11 and 16 (the compares at 0x485242-0x485254) it calls FUN_00488b50, which searches the water grid at stage+0x282a4.
     - The grid has 4 levels of cells: 2,500, 5,000, 10,000 and more.
     - It tests each object's world bbox: x at +0x60 / +0x70, z at +0x68 / +0x78.
     - It returns the highest top (+0x74) of the boxes over the point, or al = 0 if none.
  4. Every other map takes object 0's top, `[[0x75c468]+0x164ec]+0x74`. That allows only one water level per map.
- **The second copy** of the same test is at 0x59AADF in FUN_0059a6c0, the stage water sound: `A1 C4 56 77 00`, the map id at 0x775018+0x6ac. Its grid search is at 0x59AB05. It is behind the same two guards: the water flag (0x59A9F7) and bit 3 (FUN_00482d40 at 0x59AA80). So He Bei, with no Opl2w and no bit 3, never reaches either site.
- **Grid insertion.** FUN_00494070 inserts every Opl2w object into that grid (FUN_004887a0 at 0x49415A), with no map test.
- eax is overwritten on both paths after the compares at both sites.
- **DLL** (`src/game/ps2maps.cpp`): `S_WATERGRID` sets eax = 6 for a new map. The new maps have several levels, so they must take the grid path.
  - Site `X-WATERH`: 0x48523C, 6 bytes `8B 80 AC 06 00 00`, kPost.
  - Site `X-WATERSND`: 0x59AADF, 5 bytes `A1 C4 56 77 00`, kPost.
  - No other module patches these ranges.
- Not traced: what the callers of FUN_00485210 do with the height (wading, splash, horse speed). The stock maps show the setup: walkable bit-3 cells with water 30 above a bed carved 260 down.

**Validation** (`stage_water.py validate`: 0 failures).
- Bit-3 lookups (cells whose lookup returns their own body's surface):

  | Map | Own surface | No water object |
  |---|---|---|
  | k23 | 5,990 | 542 |
  | k25 | 13,839 (+8 ambiguous, own surface highest) | 233 |
  | k26 | 5,334 | 535 |
  | k27 | 1,837 | 91 |

  A cell with no object returns al = 0, which reads as dry.
- The sheet checks of §11.4 still hold: 11 tiles, area equal, 1,118 deep cells, and the 72 free cells are the bridge with 0x02.
- `sdf.py check`: ok on all five.
- `sdf_compile.py holes new`: unchanged from §8.6. S24 still has its one 5-cell walkable pit; no new pits.
- `stage_cells.py validate new`: unchanged.

### 13.3 Ground painting

**Model** (`ground_paint.py`). [med]
- The donor is one of the shared maps, so it has both of the following:
  - per PC cell PS2 features: the STEP code, the PS2 blocked flag (the walk code), a relief bin (PS2 relief < 150 / < 600 / more) and the briefing ground colour (948+k part 0, a colour top-down render in the same uv as PC);
  - its own PC blend maps.
- A bucket regressor learns the 16 blend channels per feature bucket on the donor. Its fallbacks are colour bins 512 → 64 → none, then the code alone, then the global mean.
- It then predicts the channels for the new map from the new map's own PS2 features, followed by one 3 × 3 smoothing pass.
- The donor's 12 DXT5 layers, SDFX, SDFB and SDFM stay byte-identical (checked on all five), so only these change:
  - the 4 DXT3 blend maps (1,024², 9 mips, 2 texels per cell);
  - the SDFC layer bits: weight ≥ 24 in the 4 × 4 footprint, the stock rule;
  - SDFT: the donor's layer order;
  - `stageNNlow.g1t`: c₀ + Σ w_L c_L, fitted on the donor's own low bake, DXT5 2,048², 10 mips, alpha = the donor's mean.

**Hold-out** (train on the west half of the donor, test on the east):

| Donor map | Mean abs channel error: model / code only / global | Dominant layer agreement: model / global |
|---|---|---|
| 4 | 37.3 / 49.7 / 56.5 | 0.478 / 0.19-0.32 |
| 1 | 34.3 / 46.0 / 52.8 | 0.509 / 0.19-0.32 |
| 9 | 35.2 / 42.6 / 52.1 | 0.393 / 0.19-0.32 |
| 10 | 30.9 / 40.7 / 48.4 | 0.495 / 0.19-0.32 |
| 11 | 36.7 / 41.4 / 49.2 | 0.329 / 0.19-0.32 |

Low-bake fit error: 11.8 on map 4 (a constant gives 14.0) and 22.5 on map 1 (33.1).

**Check.** Tong Gate's preview follows the PS2 briefing ground: the river channel and islands, the western fort and the eastern hills sit where the PS2 shows them, and the donor's Guan Du layout is gone. The SDFs also record the new layer lists (4-12 layers per patch).

### 13.4 Minimap

**PS2 source** (entry 1445). [high]
- `MMAP`: 28 TIM2 pictures, 256², 8-bit palette. Picture k is PS2 map k.
- Scale: 1 px per PS2 cell.
- Registration: PC cell (x, z) = picture (x / 2, z / 2 + 256 − H / 2), where H is the PC cell rows. Not flipped.
- Alpha: 0 or 255.
- Agreement of that alpha with the stock PC alpha on maps 0-17: 0.950-0.988.
- (976+k, which §9 used, is a grey ground render.)

**PC byte order.** [high]
- The `mmNN.lzp` pixels are stored **B, G, R, A**: the stock R byte matches the PS2 art's blue, correlation 0.83-0.93.
- §9.2's "R, G, B, A" is wrong. The stock rebuild was byte-exact either way, because it copies bytes.

**Colours.** [med]
- The PC art is a darker, about 0.75× affine version of the PS2 palette.
- A 3 × 4 least-squares fit over maps 0-17 has rms 17.5 / 17.8 / 17.5 (220,747 samples).
- Leave-one-out colour error is 4.9-17.0, against 19.3-34.3 when the bytes are taken as R, G, B.

**Build.**
- The picture is EPX-doubled to the cell grid and colour-fitted; alpha comes from the picture.
- Alpha agreement with NoEnter-free on the new maps: S24 0.866, S25 0.922, S26 0.868, S27 0.923, S28 0.940.
- `minimap.py validate`: the 23 stock files still rebuild byte-exact.

### 13.5 Files built (`extracted/port/stage_maps/ps2_KK/`)

**Install as sets:**
- **Ground (per map, together):** `stageNN.sdf` + `stageNN.g1t` + `stageNNlow.g1t`. The SDF's SDFC/SDFT index the painted blend maps.
- **Water (per map, together, with the DLL):** `S##-ModelR.bin` + `S##-Opl2w.bin` + `S##-BurnedCell.bin`. Bit 3 is only right against this Opl2w.
  - BurnedCell also depends on Opl2 + Coll (bits 1 and 2). S25's and S26's files also changed in bits 1-2 after §14's 03:23 layout rebuild (6 cells on S26; S25 was not diffed).
  - He Bei (S25) has no Opl2w; its ModelR stays the 16-byte empty pack.
- **Minimap:** `mmNN.lzp`.

| File | Bytes | md5 |
|---|---|---|
| `ps2_23/stage24.sdf` | 3,432,634 | 85492b89cb0bcd84e9b6618a9f6fc86f |
| `ps2_23/stage24.g1t` | 11,884,060 | cabb627b9a25275017e561dd36a15246 |
| `ps2_23/stage24low.g1t` | 5,592,444 | 8eb0b15206a7c03f1f972e170276db5d |
| `ps2_23/S24-ModelR.bin` | 163,320 | dca8f7075a8d2e1223c03a32a46e9257 |
| `ps2_23/S24-Opl2w.bin` | 4,224 | ad0ff1b88cc9f772f89d0db2b284df10 |
| `ps2_23/S24-BurnedCell.bin` | 81,920 | 95a03ed59a3681c12468ec7e096869bf |
| `ps2_23/mm24.lzp` | 26,140 | 2783f1c8fb8408e6f994edf0dd41dd25 |
| `ps2_24/stage25.sdf` | 2,747,866 | 309f73187799b543013729e47ff8b516 |
| `ps2_24/stage25.g1t` | 11,884,060 | 64b320fa42eca8eff688276743b2cb60 |
| `ps2_24/stage25low.g1t` | 5,592,444 | 38f7ecb9fbf1b2005beb5952e1437037 |
| `ps2_24/S25-BurnedCell.bin` | 65,536 | ddf5109a36a447db798be01de4bbcc17 |
| `ps2_24/mm25.lzp` | 20,079 | 23248e9a1fb795a3f20fd00879ca0cf0 |
| `ps2_25/stage26.sdf` | 3,434,190 | 19619089c47543801ad2cb10cb36394c |
| `ps2_25/stage26.g1t` | 11,884,060 | b5b51cf27df944d325666da8500e8744 |
| `ps2_25/stage26low.g1t` | 5,592,444 | 8aee44aabf2735ed9297a8465abb2a63 |
| `ps2_25/S26-ModelR.bin` | 413,864 | 69e858bbe46d596289e81fd085e1ea6a |
| `ps2_25/S26-Opl2w.bin` | 10,464 | 3209a9f2a2442dffd9da09eee630798a |
| `ps2_25/S26-BurnedCell.bin` | 81,920 | 61c2fc00b90df0efc5c5654c4a4b2cf8 |
| `ps2_25/mm26.lzp` | 25,489 | 7c4015eaf760174b11bdda15d2d67695 |
| `ps2_26/stage27.sdf` | 3,429,766 | 2fd67e886e045efb84bb7366f5d93058 |
| `ps2_26/stage27.g1t` | 11,884,060 | 9814c7248869ca868ef48c569a46a266 |
| `ps2_26/stage27low.g1t` | 5,592,444 | c4baa29de642b7eb138971347c9846a3 |
| `ps2_26/S27-ModelR.bin` | 160,168 | cb582111e4b1de3a5753ee156b73293c |
| `ps2_26/S27-Opl2w.bin` | 4,384 | 47417b63e857a2ec7b1815d69deb1f85 |
| `ps2_26/S27-BurnedCell.bin` | 81,920 | f21d48cbd605e85f0d5246a5214546e3 |
| `ps2_26/mm27.lzp` | 26,548 | e7d499e950fa2582e62dabb0cd2491f2 |
| `ps2_27/stage28.sdf` | 4,291,866 | 49bd4b89866322df068104972c6b1a6b |
| `ps2_27/stage28.g1t` | 11,884,060 | 9ce6f4fde7468ab1b3ba811c870f8abe |
| `ps2_27/stage28low.g1t` | 5,592,444 | e28ba2e7986e9f8841354c5360f0bc24 |
| `ps2_27/S28-ModelR.bin` | 77,752 | 8af0c1da78f6a3c99db119e7be653922 |
| `ps2_27/S28-Opl2w.bin` | 2,624 | 063ba6928313386178c4fdcef38c149d |
| `ps2_27/S28-BurnedCell.bin` | 102,400 | ece5eec1470e645402eee459b2aaa293 |
| `ps2_27/mm28.lzp` | 33,460 | 447d82269c261b98f5908dc692b0c22a |

### 13.6 Open points

- **Props standing in carved water.** 39 placements stand on the PS2 bed inside carved water (S24 22, S26 11, S27 2, S28 4; for example Tong Gate's row at x 16,000, y 8,000). They now stand 260 above the carved floor, with their base 30 under the surface. Lowering them by the carve, or not carving under them, is not done.
- **Tong Gate's flood state.** step2 (1174) marks 4,256 wet cells against 3,027 in STEP. The flood gate event (§14) would need a raised water level on the extra cells; not built.
- **SoukaArea** stays all 1. On the stock maps, SoukaArea 0 lies inside the walkable wet cells at full depth (301 / 501); its role is unknown.
- **Unverified in game:** the wading effect, the water sound site, the shore fade. The painting is visually checked on Tong Gate only.
- **The water look** is the S04 template's (§11.6).
- **Blend-map alpha.** Its meaning is unknown, and it is predicted like the colour channels.
- **Layers per patch.** The paint gives 9.8-10.8 layers per patch on average (the old build and the stock donors: 6.7-7.6), 43-65 patches with 11 or more, and about 4.0 layer passes per patch (stock 2.9-3.6; the cap is 4). This is within the loader rule k ≤ n, and stock maps 5 and 17 reach 12. It costs more draws, and the averaged prediction mixes more layers than stock. A higher WMIN would cut both; not tried.
- **The water flag on S24, S27 and S28.** These maps now ship an Opl2w, so the DLL sets the stage water flag there too. §14.5's boat call (FUN_004d0bd0) also requires that flag, so boats become possible on those maps; the boat pool is copied to all five.
- **Props at x 16,000 on Tong Gate.** The row at z 14,250-17,750 is models 57 (S06 #62) and 103 (S08 #100): not gates and not boats.

## 14. Gates, gimmicks and boats: camp doors, stage gates and the Act table (2026-12-14)

User report: gates are not functional on the ported maps. Most camp gates are already open and cannot be rammed (seen on He Bei), and Tong Gate's floodgate event never fires. Everything in this section was found statically; none of it has been run in game.

### 14.1 The PC gate pipeline

- **Placement group → object.** The object loader (0x493BC3) splits the Opl2 placement group into obj+0xE4 = group / 100 (base) and obj+0xE8 = group % 100 (part). Group −1 gives −1 / −1. Each sec4 part of a placed model becomes one object, and obj+0x150 is its sec4 type.
- **Role.** sec5 row +0x34 of a part's type is the role. The 250-row role column is identical on all 23 stock maps:
  - type 94 → role 1;
  - type 92 → role 25 (a gate body);
  - type 125 → role 19;
  - types 41 / 42 → roles 22 / 23;
  - type 156 → role 20.
- **Camp manager** (`[0x75C49C]`, filed by `FUN_004c1fd0`): only objects with base < 20, in 0x48-byte per-base records.
  - Role 1 or 25 → door slot [part].
  - Role 19 → the base main object.
  - Roles 22 and 23 → the corner list at +0x18.
  - Anything else → the list at +0x44 (`FUN_004c1f60`).
  - The door accessors `FUN_004268a0` to `FUN_00426c10` read the slot object's HP (+0x164 +0xC / +0x10) and state (+0x158 / +0x15C). With no slot object they return fixed defaults, so a camp with no registered door object has no door to close, damage or break.
- **Stage gates** (`[0x75C4B8]`, `FUN_004d1230`): groups 32xx to 34xx = scenario gates 0-2. See §11.5. Scenario sec 2 dwords 22-24 hold the owners and sec 4 the names. Condition 180 tests the state and action 420 opens the gate. Scenario gates need no Act records: S01 has two gates and the empty Act form.
- **Gimmicks** (`[0x75C4A0]`, `FUN_004c34a0`): groups 64xx to 77xx. In the Act file `{id, kind, a, b}`, kind = gimmick base + 0 (0x40 = 64xx … 0x4D = 77xx). 0x43 is the flood.
  - Action 380 / gimmick record byte 0 performs an Act through `FUN_004cf3c0`. Condition 270 tests it through `FUN_004cf560`.
  - In `FUN_004cf560`, an id that is not in the file is **false**. A kind outside the switch is **true**: the empty form's four kind-0xFF records 0-3 always test as done.
  - Kind 0x47 (71xx) registers only role-20 parts. Its state per part is 0 → 2 (b 0), 2 → 0 (b 1), 0 → 1 (b 2) and 2 → 3 (b 3).
  - Kind 0x4D (77xx): perform (a, b) arms every 77xx part `a` in state 0 → 1 with tag `b`. The done test for `b` is that every part tagged `b` is in state 2, and with no 77xx objects at all it is true.

### 14.2 Root causes

1. **Camp doors, main objects and corner towers had group −1 on all five new maps.** [high on data, med-high on the in-game symptom]
   - One PS2 kind-6 camp gate group (14 members) becomes several PC models: the door (roles 1 / 2), the corner tower (role 22) and walls.
   - The stock PC gives each model its own slot group. On S02 g273, for example: door 2, corner 7, walls 10.
   - The PS2 ACT door point sits in the gate opening, at model-local (2,500, −55). The corner point sits on the tower, at (200, −200). Neither is at the placement origin, so the 2-unit match (§6.3) missed them.
   - `plan()` also gave one group to every model of a PS2 group.
   - Result: no door slot was registered, which matches "already open, cannot be rammed".
2. **Stage gates.** These are fixed in §11.5 (He Bei 3201; Tong Gate 3201 / 3301), but that fix is not installed yet.
3. **Tong Gate floodgate: no Act table.** [high]
   - Scenario 54 drives the gimmick records 0-13 (action 570; record k performs Act k). ev49 waits on condition `[270, 0, 5, 1]`, which is Act 5 done.
   - `S26-Act.bin` is the empty form, so Act 5 does not exist and the test is false forever.
   - `install_new_maps.py` also leaves the gimmick records out by default, and the DLL then logs "gimmick records none".
   - The PS2 Act logic was not found as data. No PC-format Act table exists in any of the 1,463 PS2 files or the ELF, under any field permutation or width, so it is likely per-map code. **Corrected in §21.1:** it is data in another format, part 11 of stage file 1032 + k.

### 14.3 Fix: per-model slot groups (`stage_layout.py`)

- `model_group()` gives each donor model with a slot role (`ROLE_SLOT`) the ACT point of its class inside the model's own rotated bbox, nearest the centre:
  - door: parts 1-4;
  - main: part 5;
  - corner: parts 6-9.
  - Bases are 0-19 only.
  - Gate bodies already on a stage gate (32xx+) keep it.
  - Otherwise the group-level match applies.
- `gimmick_gates()` gives a gate body still at −1 the group 7100, 7101, …. Every stock gate body has a group, and the 14 with no ACT point are 71xx.
- `python -I tools/stage/stage_layout.py camps` checks every stock placement that has a slot role:

  | Slot | Right | Stock −1 | Wrong | None |
  |---|---|---|---|---|
  | door | 281 | 4 | 0 | 5 |
  | main | 157 | 0 | 0 | 0 |
  | corner | 623 | 11 | 3 | 0 |

  - The 5 "none" are zero-bbox models (S09) and one S03 gate body with no ACT point near it.
  - The 15 "stock −1" are almost all S21, which has camp models but no camp groups.
- On the new maps, every ACT door point is claimed exactly once, with no double claims:

  | Map | ACT door points |
  |---|---|
  | S24 | 15 |
  | S25 | 13 |
  | S26 | 13 |
  | S27 | 14 |
  | S28 | 18 |

  - S24 also gets its three gate-body camp doors 501 / 502 / 503.
  - S26's gate body at (36,500, 50,000), ry 90, has no ACT point and gets 7100.
- **Hold-out (`plan(k, True)` + `verify`, 23 maps).** Structure groups right went from 2,731 to 3,300 of 4,340. False structure groups went from 1,362 to 1,368 (+3 on S21, +3 on S13). `stage_layout.py gates` is still 14 / 14.
- **Rebuilt maps 24-28.** Only Opl2 placement group fields changed: 41 / 45 / 37 / 35 / 58 placements, all −1 → set. ModelH/M/L/C, Coll, g1t, R and Opl2w are byte-identical. No cell or logic builder reads the group field, so BurnedCell and the rest stay valid.

  The group-only Opl2 of this step was superseded the same day by the boat rebuild (§14.5), which carries the same groups; the final md5s are listed there.

### 14.4 Open points

- **Tong Gate floodgate (not fixed).**
  - The object is not identified. The 7100 gate body at (36,500, 50,000) is far from the lake (§11.4) and probably not it.
  - The gimmick record "cell edits" are not cells. `FUN_005410d0` passes each `{a, b, c, d}` to `FUN_005299f0`, which edits the area graph at battle+0x356D8 (0x44C-byte area nodes with up to 8 `{neighbour, cost, cost}` links at +0x10). Records 8 / 9 close (0 / 0) or open (2 / 2) the links 0x39-0x50, 0x3B-0x50, 0x3B-0x56 and 0x54-0x16. Afterwards `FUN_00461800` rebuilds routes. Record 9 is the `[570, 9]` of the fleet event (ev34): the arriving fleet opens AI routes. It does not mark the floodgate.
  - The pairs in scenario 54 look like on/off Act pairs: ev0 performs 0, 2, 4, … 12; ev41 performs 3 ("destroy the floodgate"); ev49 waits on 5.
  - A working floodgate needs three things:
    - an authored Act table, likely 0x4D on 77xx floodgate parts, which needs a breakable 77xx object;
    - a flood (0x43, enabled only for maps 2 and 12 in `FUN_004c2e40`, so a DLL case for map 26);
    - installing the gimmick records.
  - Do **not** ship a placeholder Act 5: a 0x4D done test with no 77xx objects, or a kind-0xFF record, is true at battle start and would flood immediately.
- Whether 71xx on a role-25 gate body changes behaviour in game (no role 20, so the 0x47 slot is not registered).
- Camp wall models (part 10, list +0x44) still get only the 2-unit match. The rule found 4,730 of 6,488 stock x10 placements; it was not extended.

### 14.5 Tong Gate's boats (user: "the boats that arrive... I can't walk on them")

- **Engine.** `CStageBoatManager` (`[0x75C4B4]`, created at 0x490060) owns a pool of 0xBC-byte boat records.
  - `FUN_004c1150` sets the pool size +8 to the **number of sec4 type-2 objects** (0x4C1378).
  - `FUN_004c0b50` hands each type-2 object to the pool through `FUN_004d0da0`, hides it (obj+0x160 = 3) and saves its pose.
  - A unit that needs a boat calls `FUN_004d0bd0` (from `FUN_004fe0e0`). The call requires the stage water flag stage+0x27FC0, set from the 0x74EB44 row (ps2maps.cpp turns it on for Tong Gate because it ships `Opl2w`). It takes a free record, places the boat object under the unit and shows it (obj+0x160 = 0). With no free record, the unit's state +0x158 becomes 6 (no boat).
  - `FUN_004d0d10` returns the boat to the pool.
- **Root cause [high].** Every stock map carries the boat model: type 2, one H mesh plus a C floor, bbox 166 × 131 × 657, 16 placements at the origin with group −1. The sec4 body, Coll and ModelC entries are identical on all 23 maps. §12 left type 2 out, so maps 24-28 had a boat pool of 0.
  - The units of Tong Gate's fleet (ev34 deploys units 10 and 24-29) get no boat object, so there is no moving floor to stand on.
  - What the game draws for them instead was not traced.
- **Fix.** `TEMPLATE_TYPES` is now `(2,) + 12..19`, so the primary donor's boat model and its 16 origin placements are copied like the other templates.
  - Maps 24-28 gain +1 model, +1 part, +16 placements and +1 H, C and Coll entry each; `Model.g1t` gains +10,928 B, except S27, whose textures were already present.
  - Every earlier placement is unchanged (position, rotation and group as a multiset). The boat's Coll and ModelC entries hash identical to stock.
  - **BurnedCell is kept as it is.** The stock origin cells are 0 on all 23 maps, even though the boat's Coll lies there. The current `stage_cells.burned_cells` would set 0x06 on the six corner cells (0-1, 0-2), which is harmless but differs from stock. A later `stage_cells.py build` should skip type 2 to match stock.
- **Second likely part [med]:** NoEnter on the water.
  - On stock water maps, the water cells carry BurnedCell bit 3, and most are NoEnter 0. For example, S02 has 5,038 bit-3 cells, of which 4,298 are NoEnter 0; S07 has 34,358, of which 32,313 are.
  - Tong Gate's water is NoEnter 1 with bit 3 off (§11.6), so a player standing on a boat over it is still on a blocked cell.
  - This is the shallow-water / wet-cell work (stage_wet, bit 3) being done separately. The boats need both.
- **Built set (2026-12-14), `extracted/port/stage_maps/ps2_KK/`.** Groups (§14.3) plus boats. BurnedCell is unchanged.

| Map | Opl2 | ModelH | ModelC | Coll | Model.g1t |
|---|---|---|---|---|---|
| S24 | 7c74e3d81eafd17268499d6d6ae886ac | c1eac1a08a15d3c8aca3e71aa41b4d6b | 1111bdfc1964a5ea0257c7d993472424 | 3d9a36f51c7d95ea8c3b03df69abd7c1 | 4577e0963be62986e31d518cc7068f6b |
| S25 | a2c692c024c225b4b8da7ad14c0b47f5 | 89f214149ff4fc4e985225cf93647f31 | a6a30509412f6438ae9aabb5cebcaa45 | 22070eb24debf1ef7b61906460e45d84 | deafb9de812fc924be31f7fb4bb99051 |
| S26 | 6df4b1b39534845aac9c0e75147dc660 | e794b1e4eafd135f074b474860e14906 | 6db38688efaf740288456be7c26fdc1e | d7280aa1fa9169727b19e8dea556a7fa | e13ada46c0db00c8f3ec65121e86adcb |
| S27 | f23d87ed79b41d1df7e4b6645996b3c8 | a2d2fb17138d4a8678a255ba0d05c298 | 3391c897ca5b3f7f7794d44d0f2b82f0 | f701564b6e75a6bee375c2e3edd8b01e | 5da1cbe20d57fa5b49769217566f67cc |
| S28 | dfbef73c824017bb376421bd05684f97 | 5cf80744594cb2a979e7611c5f243a43 | 9cbe0a980c6c151c8946f418760e3ae5 | 6facafe66ac85f5d01e54ba0bd5bf701 | 51f2dfba8e7d00638d39e26964fc986d |

- ModelM and ModelL change in content but not in size: their G1M order follows the renumbered models.
- ModelR and Opl2w are unchanged.

## 15. Breakable gates on the new maps (2026-12-18)

User report: on maps 24-28 only, the camp gates and stage gates start closed but cannot be broken. They show no health bar, so some battles cannot be finished. Stock PC maps are fine. On the PS2 these gates, and Tong Gate's floodgate, have health and break.

### 15.1 Root cause: BurnedCell bit 4 (0x10) is 0 on every new map [high]

- Every weapon hit goes through `FUN_00485170`. Melee: `FUN_0051d2e0` (0x51dd6b, 0x51df56) → `FUN_00485170` → `FUN_0049dae0` (0x51e1d8). Arrows and shots: `FUN_004fbbc0` → `FUN_00485170` → `FUN_0049d730`.
- `FUN_00485170` first calls `FUN_00482e10(DAT_0075c440 = BurnedCell, segment, 4)` at 0x485192. That tests bit 4 (mask 0x10) on the cells at both ends of the hit segment. If the bit is clear (`je 0x4851e1`), it skips the object-hash loop (`FUN_00487540` + `FUN_004b2a70`, 0x4851a3-0x4851df). It goes straight to the gimmick-manager test `FUN_004ca6c0(DAT_0075c4a0)`, which has no gate.
- `FUN_004b2a70` is the only path to an ordinary breakable object. It needs sec5 type row +0x14 ≠ 0 (in the hash), row +0x2C ≠ 0 (destructible) and obj+0x158 < 2. Camp doors (type 94, +0x2C = 3) and gate bodies (type 92 or 93, +0x2C = 3) are such objects.
- The new BurnedCells have no bit-4 cell. Bit histograms of the built S24-S28 files show only bits 1, 2 and 3 (`stage_cells.py`: "Bits 4, 6 and 7 stay 0"). So no weapon ever queries a door. The doors still get their HP (next point), but nothing can damage them.
- **The camp-door health bar does not need a hit**, so bit 4 alone may not explain the missing bar [med]. `FUN_00539100` → `FUN_00529dc0` shows the bar for door s of camp k (record = state+0x65508 + 0x2A4·k, door entry = camp+0x30·s) when all of these hold:
  - the camp is owned (camp+0x1F4 < 2) and the byte at camp+0x21C is set;
  - the door state at camp+0x24 is 1. `FUN_00425cd0` sets it to 2 when it gives the door its 300 HP. `FUN_00528140` then sets it to 1 when units are counted (`FUN_0042de00`) in the door's outside area, and calls `FUN_0049ee30`. That function closes the door and makes it hittable (obj+0x158 = 0, obj+0x160 = 0, record+4 = 3). An open door (state 2) is not the target of a hit test either;
  - the outside-area byte at camp+0x28 equals the player's area (`FUN_00434f10` → `FUN_0042d080`). That byte is the area id at 200 units in front of the door, (x, z) + 200·(sin θ, cos θ), where θ is the door object's yaw;
  - the player is inside the rectangle at camp+0x10..+0x1C. `FUN_0042e280` builds it from the door's position and θ: ±500 across and 0-300 in front of the door.
  - The bar values come from `FUN_004268a0` (HP, record+0xC) and `FUN_00426a30` (max HP, record+0x10), the same record that `FUN_004c22d0` fills.
- The new doors follow the stock orientation pattern: part x01 at ry 180°, part x02 at 0° (S04: 301/302, 501/502, 601/602; S25: 201/202 … 501/502). The area files are verbatim PS2 copies in the stock format. So there is no evidence that the outside-area or rectangle test fails on the new maps. It is not proven either: the in-memory area grid (6-byte cells, 96 per row, at state+0xEA24·6) could not be matched to area section 2 (46,080 bytes, apparently 5-byte cells), so the area test was not reproduced statically.
- **In-game check after the fix:** if a door takes damage and breaks but shows no bar, the remaining fault is the area/rectangle test above, not HP.
- **Ruled out:** door HP setup. `FUN_00528140` (called at 0x409d36) runs `FUN_00425cd0` for each owned camp (camp+0x1F4 < 2, owner from scenario sec 2 through `FUN_004293B0`). That calls `FUN_004c22d0(slot, max 300.0 [0x71fed8], …, owner)` for each of the camp's ≤ 4 door slots (camp-manager base = camp index, Opl2 group = base·100 + part). On S25 the doors are in groups 201/202 … 601/602 and 901/1001/1101, and scenario 53 owns those camps. On S26 they are in groups 101-602, 701 and 801. The group ↔ camp ↔ owner chain is consistent, so the doors do get 300 HP. (Three S25 model-29 door placements, 145-147, have group −1. They are decoration and never get HP.)
- **The stock rule for bit 4**, checked on all 23 stock maps: bit 4 = the cells under the Coll triangles of every placed part whose sec5 type row +0x2C ≠ 0, dilated by 1 cell. This is the same sampling and rotation as bits 1 and 2 (`object_footprint`).
  - Dilation 1: recall 1.000 on every map (no stock bit-4 cell is missed), pooled precision 0.540.
  - Dilation 0: precision 0.992, recall 0.592.
  - S18 and S22 have no destructible parts and 0 bit-4 cells, which matches.
  - Stock bit 4 is therefore exactly the "breakable things are here" mask. Dilation 1 is the safe choice: a spare cell costs one hash probe, and a missing one makes an unbreakable gate.
- Rule cells on the new maps (dilation 0 / 1): S24 209 / 799, S25 385 / 1,341, S26 300 / 1,076, S27 200 / 782, S28 306 / 1,130.
- **Every door and gate part on the new maps is covered.** Every destructible part with Coll has a bit-4 cell within one cell of its origin: S24 52, S25 80, S26 61, S27 51 and S28 74 parts. The destructible parts with no Coll (S25 16, S26 12) are all role-0 types 30-32, 201, 202, 229 and 230 in groups 32xx/33xx. Stock S01, S04 and S16 have the same no-Coll parts. No door (role 1), gate body (role 25) or role-2 part lacks Coll.

### 15.2 Fix (`stage_cells.burned_cells`)

- Add `BURN_BREAK = 0x10`. In `object_footprint`, also collect the cells of the parts whose type row has +0x2C ≠ 0. Do not filter those by the +0x10/+0x14 walk test, because the validation above did not. Then OR in `BURN_BREAK` with the same `dilate` as bits 1 and 2.
- Rebuild `S24`-`S28-BurnedCell.bin` (`stage_cells.py build 23 … 27`) and install them (`install_new_maps.py --install` copies `stage/cell/S%02d-BurnedCell.bin`).
- No other file changes. The Opl2 groups, area sec 3 and scenario owners are already right.
- **The patch was checked on a scratch copy; `tools/stage/stage_cells.py` itself was not edited.** On all 23 stock maps, `burned_cells` with the patch gives byte-identical bits other than 4. Bit 4 has R 1.000 on every map that has any (pooled P 0.540), and S18 and S22 have 0 cells, as in stock.
- Optional: extend `validate burned` to report bit 4 (expect R 1.000 on all 23 maps).

### 15.3 Tong Gate's floodgate [high for the identification, med for the rest]

- **PS2:** map 25 (Tong Gate), group 202, kind 114, members 56/57/58. Kind 114 occurs on no other of the 28 PS2 maps. PC position (14,500, 8,750, 15,500), ry 1.57, bbox (−2,620, −800, −930)-(2,620, 1,300, 1,020). A companion object at the same spot is group 942, kind 109 (also unique), members 168/169.
- **PC today:** converted by `ps2_props` into S26 model 118, placement 1000, group −1. Its part types 47/66/66 were voted from flags and none is destructible. Only the first part has Coll (C 162). The companion is model 121, placement 1003, types 117/117, C 164/165, group −1.
- So the floodgate is plain scenery on PC: no destructible type, no group, no gimmick. Bit 4 alone does not make it breakable.
- **Scenario 54.** Event 41 (conditions incl. [20,0,0,3,3] and [80,0,2,0]) performs [570,3], string 12 "Hurry, destroy the floodgate!". Events 48/49 wait on [270,0,5,1] (Act 5 done) together with [0,0,41,1] (event 41 fired). Event 0 performs gimmick records 0, 2, 4 … 12. PS2 Tong Gate has no 64xx-77xx ACT points (its bases are 0-8, 32 and 33). The floodgate's PS2 link to Act 5 therefore lives in the scenario, not in the map's ACT data.
- **Superseded by §17** (built): the four parts are all required, the HP part is hit through BurnedCell bit 4, and the bar row is §17.6's, not the placeholder below.
- **What PC needs for a breakable floodgate with a health bar:**
  1. **A breakable gimmick object.** The best fit is a 64xx "Drawbridge" gimmick (kind 0x40). `FUN_004c34a0` registers a role-6 part (type 95, row +0x2C = 4) as the HP object at slot +0x10. Types 96/97/98 (row +0x58 = 0x14/0x12/0x13) are optional visual parts at +0x14/+0x18/+0x1C: +0x14 is shown before arming, +0x18 once armed and +0x1C once broken. The placement group is 6400 (base 64, part 0). The gimmick hit test `FUN_004ca6c0` has no BurnedCell gate.
     - State machine `FUN_004c3fb0`: 0 = unhittable (obj+0x158 = 3); 1 = armed, → 2 on the first damage; 2 = tilts with the HP fraction, → 3 when HP < 1 (hide +0x18, show +0x1C); 3 → 4 when obj+0x15C = 0.
     - Act performs: b0 `FUN_004c41c0` arms it (0 → 1); b1 `FUN_004c4200` forces the collapse.
     - Done test `FUN_004ca830`: b0 = state 1 or 2; b1 = state 0 or 4 (broken).
     - Stock template: S03 placements 1197/1198 (groups 6400/6401, model 86), S08 847 (6400, model 95) and S10 1582/1583 (6400/6401, model 92). Each is one 4-part model: type 95 (+0x2C = 4, role 6, with Coll), type 96 (+0x58 = 20, no Coll), type 97 (+0x58 = 18, with Coll) and type 98 (+0x58 = 19, with Coll). A floodgate built this way should copy that 4-part layout rather than register a lone type-95 part.
     - Alternative: give model 118 a destructible type (e.g. 92) and an owner group. It then becomes a plain hash object that needs bit 4, but no Act can see it break.
  2. **An Act table** (the flood owner's file): for example Act 3 = {3, 0x40, 0, 0} (arm when event 41 fires) and Act 5 = {5, 0x40, 0, 1} (done = broken). Done = "state 0 or 4" is also true before arming, but events 48/49 also require event 41, so this is safe.
  3. **A health bar.** The gimmick bar comes from `FUN_00539220` → `FUN_0054b9e0`. It reads a per-map table at 0x720050: stride 0x1C, 2 entries × 7 shorts {kind (0x4E = none), index, x0, z0, x1, z1 (÷100), act id (−1 = always)}. The table holds only 23 rows (map 0 {64, 0, 310, 420, 340, 440, 0} "Drawbridge"; map 3 {64, 1, …}; map 10 two 64xx rows; map 16 {76, 0, 420, 360, 450, 410, 5}). Maps 24-28 read past its end.
     - The names come from 0x750888 (2 pointers per map), guarded by `cmp eax, 0x17` at 0x54bb6d.
     - **DLL patch design** (not applied):
       - Copy the table into a 29-row buffer. Fill rows 23-28 with {0x4E, …} (none), except row 26 = {0x40, 0, 140, 150, 150, 160, 3} (a rectangle around (14,500, 15,500); size to taste) and an empty second entry.
       - Repoint `5392cc: 8d 34 b5 52 00 72 00  lea esi, [4*esi + 0x720052]` to buffer+2.
       - Copy the name table into a 29 × 2 pointer buffer with "Floodgate" at [26·2] and repoint `54bb88: 8b 04 8d 88 08 75 00` to it. Change the immediate at 0x54bb6f (`cmp eax, 0x17`) to 0x1D.
- **Uncertain:** how the 64xx manager count (mgr+4) is set, so whether one role-6 part alone registers. The tilt animation is a drawbridge's, not a floodgate's. 0x5392cc is the only reference into 0x720050-0x7202D3, and 0x54bb88 the only one into 0x750888-0x75093F. The next data (0x7202D4, 0x750940) starts right after 23 rows. `FUN_00539220` has no map-id guard of its own, so on maps 24-28 today it reads the floats at 0x7202D4+ as table rows.

## 16. Tong Gate water depth and the flood (2026-12-18)

User report: Tong Gate's river is deep from the start, and the player swims ("I swim (deep)"). On the PS2 it is shallow (you walk and ride through it) until the floodgate breaks, and only then deep enough to swim. The flood never fires. Static work only; nothing was run in game.

### 16.1 Cause: the §13 carve is the PC's swimming recipe [high]

- **Swim threshold.** The double 150.0 at 0x724BC0 is the swim threshold.
  - At 0x4E3CCC, the character floats (swims) when `water − 150 > ground` (char +0x1DC water level, +0x1D0 ground y). At 0x4E0B68 it sets `+0x184 = water − 150`.
  - `FUN_00501870` clamps `ground = max(ground, water − 150)`.
  - The constant is also read at 514CD5, 514D34, 514DED, 515966, 518153, 5183F6, 5019BF, 4FEB37, 4D4D96, 47DB4D and 57C789.
  - The 50.0 at 0x724BA8 (`FUN_005785d0`) is only the footstep material: material 0xB above 50 deep, material 4 (splash) above 0.
- **Stock depths** (water − lowest cell corner, NoEnter-free bit-3 cells): median 300-311 on maps 2, 4, 6, 8, 11, 12 and 14, and 501 on map 7. Only the uncarved rim cells, about 30 deep, wade.
  - The carve of §13 (bed −260, surface +30, so 290 deep) reproduces exactly that, so every PC river swims.
  - The PS2 STEP marks no deep water. On all 28 maps every wet cell is 0xBB, 0x7B or 0x8B, whether the PC carved it or not. The PS2 water is therefore the bed + 30 everywhere.
- **Built Tong Gate before the fix:** the river bed was carved to 7,740 under an 8,030 surface (290 deep), so the player swam.

### 16.2 Fix (built)

- **`stage_wet.NEW_CARVE`** is per new map, and all five are 0.0, so the bed is not carved. `carve(B, ys, k)` uses it for a new map, and `carve(B, ys)` keeps `CARVE` = 260 for `validate`. `sdf_compile.cmd_ps2` and `stage_water.bed_tiles` pass k. Set a map to 260.0 to get the PC's swimmable rivers back.
- **Depth from the built files** (`stageNN.sdf` heights, `Opl2w` box tops, BurnedCell bit 3, NoEnter-free cells):

| Map | Water | Walkable wet cells | Depth p10/50/90 | > 150 (swims) |
|---|---|---|---|---|
| S24 | 4,880 | 2,252 | −246/29/29 | 0 |
| S26 | 7,080 / 8,030 | 512 / 8,273 | 29/29/29 / 6/31/31 | 0 / 0 |
| S26 | 8,500 (the PS2 lake sheet, never carved) | 22 | 127/501/501 | 18 |
| S27 | 3,330 / 3,780 | 2,813 / 1,171 | 30 / 30 (median) | 0 |
| S28 | 3,130 / 4,030 / 4,780 / 5,530 | 601 / 419 / 327 / 167 | 29-31 (median) | 0 |

- **No new swim cells; a few more cells break the surface.** About 3-4 % more bit-3 cells have a corner at or above the 30-deep surface than in the carved build (S26 body 4: 2,212 against 1,896; its p10 depth goes from 30 to −12). This is cosmetic, since the banks show through the shallow water.
- **Pits.** k25 body 5 (9 PS2 cells) keeps 6 PC cells deeper than 150, a small pit.
- **Unchanged:** the g1t ground textures (md5 identical), He Bei's SDF (no water) and the S24/S27/S28 water meshes.

### 16.3 The stock flood (maps 2 and 12) [high]

- **Gimmick manager `[0x75C4A0]`:** +0x70 u8 enabled; +0x74 state (0 dry, 1 rising, 2 flooded, 3 draining); +0x78 f32 rise.
- **Init `FUN_004c2e40(mgr, map)`.** It is called at 0x492C28, after the cell loader `FUN_004825e0` at 0x492B5F.
  - Map 2 at 0x4C3129: rise `[0x74E0B0]` = 400. Map 12 at 0x4C31F2: rise `[0x70F028]` = 500.
  - Both set +0x70 = 1. All paths meet at 0x4C32DA.
- **Act kind 0x43.** A record is `{id, kind, b2, b3}`; the dispatchers read b3 as the argument, and b2 is unused for 0x43.
  - Perform (`FUN_004cf3c0` → 0x4CB600; needs +0x70): b3 = 0 changes state 0 → 1 (flood), and b3 = 1 changes 2 → 3 (drain).
  - Test (`FUN_004cf560`): b3 = 0 is true when flooded (state 2), and b3 = 1 is true when dry (state 0).
  - S02-Act is `00 43 00 01 | 01 43 00 00 | …`, and the S02 gimmick record 0 has byte 0 = 1, so performing record 0 floods. Stock scenarios 11 (ev51) and 12 (ev50) perform record 0; their maps were not checked.
- **Apply `FUN_004c99e0(&mgr+0x70)`** runs every frame while +0x70 is set.
  - State 1: every water object (`stage+0x164EC`, count `[[0x75C448]+0xC]`, stride 0x188) gets pos.y += rise. The rise is loaded at 0x4C9B47, then `FUN_0048ec80` builds the matrix and `FUN_0049d150` refreshes the world bbox at +0x60..+0x7C.
  - The grid search `FUN_00488b50` reads +0x74 live, so the risen tops are seen without re-bucketing (XZ does not change).
  - Stage objects whose group base is 0x43 (67xx) are shown or hidden by sec5 row +0x3C. Then the state becomes 2.
  - State 3 subtracts the rise (loaded at 0x4C9A2E) and sets the state to 0.
  - **The rise is the same for every water object.**
- **Cells.** While +0x70 is set and +0x74 == 2, the cell readers switch from BurnedCell to BurnedCell_2 (struct +0x14, `FUN_00482d40`), and the SlopeCell readers to SlopeCell_2 (+0x0C) and step2 (+0x1C). The readers are at 482B99, 482DD0, 482F14, 4830B4, 48317B, 483259, 4832EB, 59A133 and 59A5E8.
  - `FUN_004825e0` loads them only for map 2 (0x4826AB: ids 0x2DD / 0x2F6 / 0x30F) and map 12 (0x482701: 0x2DE / 0x2F7 / 0x310).
  - The free `FUN_00482750`, called from 0x490AE5, null-checks each pointer and has no map test.
  - Enabling +0x70 without the three files loaded crashes in state 2.
- **Stock data.**
  - BurnedCell_2 is BurnedCell plus bit 3 on the newly wet cells (S02 +13,213, S12 +19,734; no other bit changes).
  - SlopeCell_2 clears the dry river beds to 0: on S02, 1,182 of the 1,671 non-zero dry-bit-3 cells; on S12, 2,419 of 2,808. The newly wet cells keep their values.
  - The step2 codes become 0x44 / 0x99.
  - The newly wet cells are a median 111 deep after the rise: they wade.
- **PS2 step2 is the flood footprint, not a height flood.** Flood-filling the PS2 beds below surface + R gives P 0.29 against the PS2 step2-only cells at the PC's own R = 400 on map 2, and 0.11 at 500 on map 12. The footprint is therefore the marked cells (BurnedCell_2 bit 3), and R only sets how deep the water is.

### 16.4 Tong Gate's flood: data (built)

*Superseded by §16.8 (carved channel, dry 7,780, flooded 8,100, rise 320, fill mesh); the numbers below are the first build's.*

- **PS2:** STEP 1169 is dry and step2 1174 is flooded: +1,229 wet PS2 cells, none lost.
  - The step2-only cells next to the 8,000 terrace (bodies 4/5): 710. Their beds are almost all above its dry surface; only 8 cells are lower.
  - Next to the 7,050 terrace (bodies 0-3): 519, all on the bed itself. These bodies are NoEnter-blocked (unreachable).
  - Next to the lake sheet: 7.
- **`stage_wet.FLOOD = {25: {entry 1174, rise 250, levels (8000,)}}`.** Only the 8,000 river rises.
  - R = 250 gives the channel 280 (it swims, like a stock dry river's 290) and the newly wet banks a median 109 (they wade; stock 111). Swept: R 150 → bank median 9, R 200 → 59, R 300 → 159, R 400 → 259.
- **Meshes.** `stage_water.bed_tiles` extends the meshes of the flooding bodies over their step2-only cells (`stage_wet.flood_extra`: a breadth-first walk through step2-only cells): +2,521 PC cells.
  - They sit at the dry surface, so they are under the ground when dry except 19 cells (shallow ground at 8,000-8,030 that shows a little water when dry).
  - The XZ boxes grow and the tops do not, so the dry bit-3 lookups stay "right" (13,870 right, 9 ambiguous, 140 without an entry).
- **Cell files.**
  - `S26_2-BurnedCell.bin`: BurnedCell with bit 3 = the dry core plus the extra cells, dilated 1 and checked against the flooded tops. That is +2,227 cells and −3, with no other bit changes.
  - `S26_2-SlopeCell.bin`: SlopeCell with the dry beds of bodies 4/5 cleared to 0, as stock does: 631 cells (1→0 535, 2-5→0 96). Stock clears NoEnter-blocked bed cells too: of the dry-bit-3 cells cleared, NoEnter is 1 on 517 of 1,182 (S02) and 1,253 of 2,419 (S12). Here SlopeCell = NoEnter, so all 631 are NoEnter-blocked when dry.
  - `S26-step2.bin`: from 1174, as before (77→00 1,920, 11→00 292, 88→81 8).
- **`S26-FloodRise.bin`:** one f32 per Opl2w entry, 130 entries (65 × 250.0, the 8,030 tiles; 65 × 0.0: the 7,080 tiles and the 11 lake tiles). The DLL reads it.
- **Flooded depth from the built files:** water 8,280 over 10,001 walkable wet cells, p10/50/90 102/281/281, swims on 8,460 (0.85). The 7,080 and 8,500 water does not change.

| File (`extracted/port/stage_maps/`) | Bytes | md5 |
|---|---|---|
| `ps2_23/stage24.sdf` | 3,432,634 | 046f2d23b7ad86a4e7263cd864d0ea59 |
| `ps2_25/stage26.sdf` | 3,434,190 | 926aad16df5f7647aa18ee3715e061b2 |
| `ps2_26/stage27.sdf` | 3,429,766 | 29cfc79d52b04b295eaa57b7d9ea3e9a |
| `ps2_27/stage28.sdf` | 4,291,866 | d6f7cae2b67dffa1377a9c2417cfee35 |
| `ps2_25/S26-Opl2w.bin` | 10,624 | 67d3ebcf752c6797a871e19d1a7dadc7 |
| `ps2_25/S26-ModelR.bin` | 411,176 | 92a478c650357ef4640a6147116adc64 |
| `ps2_25/S26-FloodRise.bin` | 520 | fbf72543ffe3964d97c3d8242fa2415c |
| `ps2_25/S26_2-BurnedCell.bin` | 81,920 | 2f978898e1cf2cf8f33a4340b6501e5f |
| `ps2_25/S26_2-SlopeCell.bin` | 81,924 | 03b8f966edfd1c554ae8ab77ba389ddd |
| `ps2_25/S26-step2.bin` | 81,936 | f0a967d084601110f019d3466364f6e8 (unchanged) |
| `ps2_23..27/S24..S28-BurnedCell.bin` | | 2187c13d…, b06c2540…, 179feaae…, 09431cfd…, c6251bb7… |

- **BurnedCell** also carries the gate agent's bit 4 (§15.2, merged into `stage_cells.py`). Widened counts: S24 799, S25 1,341, S26 1,076, S27 782, S28 1,130.
- **Inputs.** BurnedCell (both states) derives from the current `S##-Opl2.bin` / `S##-Coll.bin` (S26: 6df4b1b3… / d7280aa1…). Rebuild `stage_cells.py build` after any layout change.
- **Checks passed:** `stage_water.py validate` (0 failures), `stage_cells.py validate new`, `stage_wet.py validate` (stock, unchanged rules), `sdf.py check` on stage24-28 (ok), and `sdf_compile.py holes new` (no walkable holes).

### 16.5 Tong Gate's flood: logic

- **Scenario 54.**
  - ev0 performs gimmick records 0, 2, 4 … 12 (action 570; the S26 record k has byte 0 = k, so it performs Act k).
  - ev41 ("Hurry, destroy the floodgate!") performs record 3.
  - **ev49** (`[0,0,41,1]` ev41 fired, `[0,0,47,0]`, `[270,0,5,1]` Act 5 true, `[110,1,36,…]`) performs records **1**, 7, 8, 11 and 13.
  - ev48 has the same Act 5 test but does not require ev41.
- **Act table design** (`S26-Act.bin`, 20 bytes; written by `stage_logic.py`, so it is not built here).
  - The loader `FUN_004cf310` sets count = file size / 4, and the lookup takes the first record whose byte 0 matches, so ids need not be contiguous and no filler rows are needed.
  - Acts 0 and 1 follow S02's pair:

```
00 43 00 01   Act 0: drain. ev0 performs it at the start: state 0, so a no-op.
01 43 00 00   Act 1: flood. ev49 performs it once ev41 has fired and the floodgate is down.
03 40 00 00   Act 3: arm the floodgate (gate agent, §15.3). ev41 performs it: a no-op once armed.
04 40 00 00   Act 4: arm the floodgate. ev0 performs it at the start, so Act 5 is false from then on.
05 40 00 01   Act 5: floodgate broken. 0x40 b1 is "state 0 or 4".
```

- **Why Act 4 arms the gate.** Kind 0x40 b1 is also true in state 0, before arming. **ev48** tests Act 5 without requiring ev41, so with arming only at ev41 (Act 3) it could fire at the start whenever its condition 110 holds.
  - Arming at ev0 makes the gate hittable from the start, before ev41. The health bar of §15.3 then shows from the start too, because it tests Act 3 = 0x40 b0, "state 1 or 2".
  - ~~Residual risk~~: resolved in §17.4. ev0 (prio 7000) is performed before ev48 is first evaluated, so no scenario guard is needed.
  - Nothing tests Act 0 or Act 1.
- **Without the DLL patch** (+0x70 = 0), performing Act 1 returns 0 and does nothing.
- **Trigger chain.** Everything below is needed for the flood to happen in game:
  - gimmick records installed (`install_new_maps.py --install --gimmicks=26`; without them action 570 does nothing). This also makes records 6-9 live (checked in §17.5);
  - this `S26-Act.bin`;
  - the gate agent's breakable 64xx floodgate;
  - the four flood files;
  - X-FLOODCELL, X-FLOODINIT and X-FLOODRISE/DRAIN.

### 16.6 DLL design (applied in `ps2maps.cpp`, commit after f2e90ca; built, not tested in game)

*§16.8: the per-object rise is now 320 (FloodRise); the 250.0f below is not read by the caves on map 26.*

As applied, three things differ from the design below:
- **Map 12's entries.** The flooded cell files are served through map 12's three fixed entries (0x2DE / 0x2F7 / 0x310, `kFlood`, `FloodCellResolve`), not through new kFam families.
- **Map gate in the caves.** Both caves also check `[edx+24h]` == 0x1A (edx = mgr+0x70 is the argument pushed at 0x4C3E71, so +0x24 is mgr+0x94 = map). A stock flood on map 2 or 12 always keeps its own rise.
- **Water count.** X-FLOODINIT also arms when the water count is still 0 at init. An index ≥ the FloodRise count rises 0.
  - The log line `map 26 flood armed/OFF (cells …, N water objects, M rise entries)` shows the counts. N should be 130.
  - Opl2w is loaded (0x492B4D) before the cells (0x492B5F), so N is expected to be known.

Checked on the objdump:
- `[0x75C440]` is the cell struct: esi at 0x492B56, and the readers at 0x41AF89.
- No code compares the manager's map field with 2 or 12.

1. **New families** (`ps2maps.cpp` kFam), served on host index 1 (entry base+1, map 12's slot) instead of kHost 22:
   - F_BURNED2: base 0x2DD, `stage\cell\S%02d_2-BurnedCell.bin`
   - F_SLOPE2: base 0x2F6, `stage\cell\S%02d_2-SlopeCell.bin`
   - F_STEP2: base 0x30F, `stage\cell\S%02d-step2.bin`

   On map 26 entries 0x2DE / 0x2F7 / 0x310 point to the S26 files. On every other map, map 12 included, they are restored. The DLL also reads `stage\obj\S26-FloodRise.bin` itself (like `gimmickpac-NN.bin`) into `g_rise[]`. `install_new_maps.py` now lists the four files (optional).
2. **X-FLOODCELL** at 0x482701 replaces the 5 bytes `83 FF 0C 75 41` (cmp edi,0Ch; jne 482747) with `E9 rel32`:

```
cave:  pushfd ; pushad
       push edi ; call FloodCellResolve ; add esp,4   ; C++: map 26 -> repoint the 3 entries, al = 1 if all
       mov  [g_flood_cell], al                        ;      registered; any other map -> restore, al = 0
       popad ; popfd
       cmp  edi, 0Ch
       je   go12
       cmp  edi, 1Ah
       jne  skip
       cmp  byte [g_flood_cell], 0
       je   skip
go12:  jmp  0x482706        ; map 12's three loads (push 2DE/2F7/310 -> esi+14/+0C/+1C; failure -> 4826FE)
skip:  jmp  0x482747
```

   Map 2 never reaches 0x482701, because its own branch ends at 0x4826FC.
3. **X-FLOODINIT:** kPost at 0x4C32DC, 6 bytes `89 AB 94 00 00 00` (`mov [ebx+94h], ebp`, position-independent), new Special S_FLOOD with src EBP = map and dst EBX = mgr.
   - Condition: map == 26, and `cs = [0x75C440]` has `[cs+0Ch]`, `[cs+14h]` and `[cs+1Ch]` all non-null, and `g_rise` holds exactly `[[0x75C448]+0Ch]` entries.
   - Then it sets `byte [ebx+70h] = 1`, `dword [ebx+78h] = 250.0f` and `g_rise` = the table.
   - On every other map, or when the condition fails, it sets `g_rise = 0` and leaves the manager alone.
   - The cell loader runs first (0x492B5F before 0x492C28), so the pointers are already known.
4. **X-FLOODRISE / X-FLOODDRAIN:** hand-written caves, **not** the C++ HookEntry stub.
   - xmm0 is live across both sites: it is loaded at 0x4C9B3E / 0x4C9A25 and stored at 0x4C9B58 / 0x4C9A3F. The stub saves only the general registers and flags.
   - Sites: 0x4C9B47 (`F3 0F 10 5A 08`, movss xmm3,[edx+8]; rise) and 0x4C9A2E (`F3 0F 10 62 08`, movss xmm4,[edx+8]; drain), each replaced with `E9 rel32`.
   - ecx is free inside both loops: it is reloaded after them, and the calls clobber it anyway.
   - No flags are consumed before the loop's own `sub ebx,1`.

```
rise:   mov   ecx, [g_rise]           ; float[N] for this map, or 0
        test  ecx, ecx
        jz    .stock
        mov   ecx, [0x75C448]
        mov   ecx, [ecx+0Ch]          ; N water objects
        sub   ecx, ebx                ; this object's index (ebx counts down from N)
        shl   ecx, 2
        add   ecx, [g_rise]
        movss xmm3, [ecx]
        jmp   0x4C9B4C
.stock: movss xmm3, [edx+8]
        jmp   0x4C9B4C
drain:  the same with xmm4, returning to 0x4C9A33
```

   - mgr+0x78 is left at 250.
   - Rise and drain read the same table, so the drain restores every object exactly.
   - Without these caves, the lake and the 7,080 river would also rise 250, and the lake's mesh edges would float.

### 16.7 Open

- **[med] PS2 swim rule.** The PS2's own wade/swim rule was not traced. The fix assumes the PS2 water is bed + 30, which fits the user's report.
- **[med] The 7,080 terrace flood is not modelled.** It has 519 step2-only cells on its own bed level, and a mesh over them would show when dry. It is NoEnter-blocked, so it is cosmetic. The lake does not rise either; the PS2 grows it by 7 cells.
- **[low] Reflection plane.** `stage+0x27FC8/CC` (`FUN_00494070`) is set once at load from an Opl2w entry and is not updated by the stock flood either.
- **[low] AI after the flood.** The area-graph code at 0x48C233/0x48C245 compares a saved gimmick state (+0xF50; the code at 0x4CC5EF copies +0x74 there) and tests Acts (0x48C4AF…0x48C8B3). Pathing after the flood may therefore depend on `area26` / `alg26` data (logic owner).
- ~~Manager reset~~: the manager is constructed per battle (0x49010F `FUN_004cf240` → `[0x75C4A0]`), and the constructor clears +0x70..+0x7B (0x4CF2D5 / 0x4CF2DA).
- **Layout reruns.** `stage_layout.py` writes the water through `stage_water.files`, so its S26 Opl2w/ModelR now carry the flood extension. After any layout rerun, run `stage_water.py build 25` (for `S26-FloodRise.bin`), then `stage_cells.py build`. Since §16.8 also `stage_wet.py props 25` (must report 0); after a change to the `stage_wet` carve constants, first `sdf_compile.py ps2 25` and `stage_logic.py build 25` (copies the SDF into `ps2_25/`).
- **Briefing.** `briefing.py` reads the compiled SDF. Its `validate 23 25 26 27` still passes against the new SDFs (r(HIMP, SDF) 0.9999), so the briefing sets were not rebuilt.
- **[low] FloodRise index base.** The pos.y offset +0xF4 and the object index = N − ebx come from the loop's code (esi = obj+0x100, ebx counts down from N). If the FloodRise count does not match, X-FLOODINIT must leave +0x70 at 0.

### 16.8 Redesign: a carved channel that the flood fills to the brim (2026-12-18, built)

User report (in game, after the floodgate broke): "the water is too high, higher than the actual terrain, and it shows". §16.4's flood raised the 8,030 river by 250 to 8,280 over a mesh that covered the core, 3 rings and the PS2 step2-only cells. The valley is flat: 402 of the 473 cells bordering that mesh lie 200-250 below 8,280, so the sheet's edges floated. A height fill from the river at level L spills over the whole valley above about 8,114, so no flood deep enough to swim fits the uncarved terrain. The user chose "low river, fills to the brim". Static work only; nothing was run in game.

**Design** (`stage_wet.NEW_CARVE[25] = 250`, `CARVE_RAMP[25] = 2`, `FLOOD[25] = {flooded 8,100, keep …}`):
- **Carve.** Only the flooding bodies (4 and 5, level 8,000) are carved by D = 250, the PC's own recipe (§13.2: 251-272). Rim vertices stay uncarved as in `carve()`. The ramp (new, `CARVE_RAMP`) carves the first interior vertex ring by 125 and the rest by 250: the stock one-cell drop gives 45-71° banks (median 49°), the ramp a median 31°. Bodies 0-3 (7,050), the lake sheet and maps 23/24/26/27 are not carved.
- **Keep rectangles** (`FLOOD[25]['keep']`, no carve inside): the floodgate (model 118: its flat unarmed gates at 7,920-7,980 and the armed gates' foot at 7,950 need the 7,999 ground) with the model 57/103 row at x 16,000 (Coll walls standing on the bed), and the H footprints of 11 props resting on the bed that the carve would leave hovering: model 81 (S03 #112, no Coll) at (33500, 39000), (36000, 42000), (17500, 19000), (18500, 10500), (22500, 11500), (44500, 43000); model 96 (S06 #162) at (45837, 42305), (41500, 43750), (44750, 42750); model 97 (S12 #245) at (45067, 42828), (57524, 37724). The (44500-47000, 41750-43750) rectangle also leaves body 5, the 9-cell pool at the falls, uncarved; its dry water is then under the ground. **`stage_wet.py props 25`** recomputes the hover test from the built layout (lowest H vertex per cell within 50 of the old ground and more than 50 above the carved one). It reports 0; without the rectangles it lists those 17 placements (the floodgate included).
- **Dry water:** carved bed + 30 = **7,780** for bodies 4 and 5 (`bodies()` puts the carve into `surface`). It is still wading water.
- **Flooded level L = 8,100, rise = L − 7,780 = 320** (`flood_rises` per entry; the 7,080 and 8,500 entries rise 0).
  - The fill (`_flood_fill`): from the core, 4-connected, through cells with a corner below L and none below level − `LEVEL_TOL` (7,940; this stops it at the cliffs down to the 7,050 terrace), skipping other bodies' meshes and the sheet. Every vertex on the edge of core + fill is then at or above L, except at those stops.
  - Sweep (cells beyond the core / largest ring): 8,050 +801/10, 8,080 +1,218/9, 8,100 +1,500/10, 8,110 +1,654/10, 8,120 +11,244/244 (spills). The spill is at 8,113.5, a plain at 8,114. 8,110 leaves 4 units against the SDF height step (hscale 4.16), so 8,100 was taken.
- **Meshes** (`water_cells`): a flooding body does not grow `COVER` rings; its mesh is core + fill (9,120 cells), placed at 7,780. The fill cells are under the ground when dry (0 have a corner below 7,780). Edge vertices fade (alpha 0) where the terrain is below the flooded level (`bed_tiles`, `y + rise`); every dry edge vertex is under the ground, so no dry edge shows. Trade-off: the dry shoreline is where the 7,780 plane cuts the trench bank inside the mesh, so it is a hard waterline with no fade (alpha can only fade mesh edges). Tiles: still 65 at the river level, so Opl2w and FloodRise keep **N = 130** (65 × 320.0, 65 × 0.0).
- **Cells.** `bit3_labels_flood` = every body's core plus `flood_cells`, dilated 1 and checked against the flooded tops. The dry bit 3 rule is unchanged. step2 = PS2 1174 plus the fill cells set to the remapped wet code 0x00 (stock S02/S12 write 0x44; it is only a footstep material). The SlopeCell_2 rule is unchanged (the dry beds of bodies 4/5 cleared).

**Checks on the built files** (scratch `flood/check.py`, `slope.py`; ModelR vertices + FloodRise against the built `stage26.sdf`):

| | Dry | Flooded |
|---|---|---|
| River water | 7,780 | 8,100 |
| Channel, NoEnter-free bit-3 cells (7,419): depth p10/50/90 | −169/30/30, 0 swim (2,662 dry: rims, ramps, keep) | 151/350/350, swims on 6,688 |
| Banks (fill), walkable bit-3 cells | — (747, all under the ground) | 1,250: −25/19/74, 0 swim (wades) |
| Mesh edge vertices (989) above the terrain | 0 | 92: 73 faded (alpha 0), 19 opaque at 1.1 units (8,100 over terrain quantized to 8,098.9) |
| Cells showing water | 6,077, all in the carved core | — |

- The 73 faded floats are the lips the fill cannot pass: the docks-basin edge (z ≈ 43,000, x 42-55 k) and the east falls (x ≈ 58 k, z ≈ 37 k), both dropping to the 7,050 terrace, and x = 15,000 under the lake sheet at the dam. They float p50 101, max 155. A flat sheet cannot meet a waterfall; fading is all the mesh can do.
- **Bit-4 and other bits:** `(old ^ new) & ~8 == 0` in both BurnedCells (bit 4: 1,280 cells, unchanged). Dry BurnedCell bit 3: +73 / −38, all body-0 cells (NoEnter-blocked 7,050 terrace). The bbox-overlap rule shifts as the river tiles' boxes change. BurnedCell_2 bit 3: 16,243 → 15,459 (+818 / −1,602; the old footprint was the larger step2 + 3-ring mesh).
- **Unchanged:** the 54 tiles at 7,080 and the 11 lake tiles (position, bbox and G1M bytes), the flow records, the g1t pair, SlopeCell / SlopeCell_2 / NoEnter, Opl2 / Coll / Model packs, and every `ps2_23`, `ps2_24`, `ps2_26`, `ps2_27` file (md5 over `extracted/port/stage_maps`). SDF heights change only on the 6,766 carved vertices.
- **Banks and exits:**
  - The 2,648 ramp cells: median 31°, p90 43°. 276 are newly ≥ 38° (259 NoEnter-free), where the ramp adds to a PS2 slope. Those need T-SLIDE (§18.4) to be climbed under the PC slide rule.
  - All 6,084 NoEnter-free fully carved cells reach land through NoEnter-free cells. SlopeCell = NoEnter there (71 bank cells are PS2-blocked), so the channel is no trap.
- **Props:** the ships, decks and piers stand over the 7,050 basin (no carved vertex under them). The 17 placements over the bare carve are handled by the keep rectangles above. Scenario unit positions and `area26` / `alg26` are 2D: area is a verbatim PS2 copy and equals the PC file on 20/23 stock maps, whose rivers the PC carved 260. So neither depends on terrain height.
- **Validates passed:** `stage_water.py validate` (0 failures), `stage_cells.py validate new` and `validate decks`, `stage_wet.py validate` (output identical to the HEAD version), `stage_wet.py props 25` (0), `sdf.py check` (stage24-28 ok), `sdf_compile.py holes new` (S26: 1 pit > 300, 0 on walkable cells, 0 walkable hole cells), `ps2_props.py validate 25` (9,399 checks, 0 failed), `stage_gimmick.py validate 25` (12/12), `stage_decks.py validate 25`, `briefing.py validate 23 25 26 27` (S26 r(HIMP, SDF) 0.9999 → 0.9995), `stage_layout.py gates` (14 right) and `camps`, `stage_logic.py validate`.
- **Rebuild order used:** `sdf_compile.py ps2 25`, `stage_layout.py 25` (reproduces everything but the water byte for byte), `stage_water.py build 25`, `stage_cells.py build`, `stage_logic.py build 25`, `stage_logic.py files 25`.

| File (`extracted/port/stage_maps/ps2_25/`) | Bytes | md5 |
|---|---|---|
| `stage26.sdf` (= `extracted/port/stage/sdf/stage26.sdf`) | 3,434,190 | 09b1037c48341a9699562bfa2229131d |
| `S26-Opl2w.bin` | 10,624 | ed71c719241bf3316a77212f934c19c2 |
| `S26-ModelR.bin` | 424,976 | f23cf07da0def1e9eb2258554a27f196 |
| `S26-FloodRise.bin` | 520 | f1afb4d1286bce851f58d66b82389261 |
| `S26-BurnedCell.bin` | 81,920 | 21eb5f1397181e83caf7c74861e00ce7 |
| `S26_2-BurnedCell.bin` | 81,920 | 0e1d7482b3c793c901d55f496b96ea62 |
| `S26-step2.bin` | 81,936 | 592e87453d88624a6bd3b2326f613e9b |
| `files.tsv` | 4,456 | 99855a6a9f7a6345d7465f28f4153998 |

- **DLL:** X-FLOODINIT still writes mgr+0x78 = 250.0f (`kFloodRise`). On map 26 the two caves (X-FLOODRISE / X-FLOODDRAIN) take the per-object table instead and do not read it; other readers of mgr+0x78 were not checked. Setting it to 320.0f is the consistent choice. N stays 130 (`kRiseMax` 1,024).
- **Open:**
  - [med] The look of a 250-deep dry trench with 30 of water, and the faded edges at the falls, are untested in game.
  - [low] If the layout moves a prop onto the bed, `stage_wet.py props 25` flags it; add a keep rectangle and recompile the SDF.
  - [med] **The ramp narrows the dry water.** Visibly wet dry cells: 7,113 in one piece with `CARVE_RAMP[25] = 1` (the stock one-cell bank), 6,070 with 2 (one river of 6,058 plus three cut-off 2 × 2 dips at (23750, 15750), (23250, 20750), (39250, 30250)). 1,043 cells lose their water, 1,001 of them within 2 cells of the core edge. Flooded swim cells: 7,089 with 1, 6,688 with 2. Set `CARVE_RAMP[25] = 1` and rebuild to get the stock banks (45-71°; they then rely on T-SLIDE).
  - [low] **Keep rectangles show as pedestals.** Inside them the bed stays at the PS2 8,000: 250-high squares in the trench under the props listed above, and a dry bed from the dam (x 15,000) to x 16,500 (z 12,500-18,750), 100 deep when flooded. The alternative is lowering the no-Coll props (models 81, 96, 97) by the carve in `stage_layout`; not done, because their PS2 placement would change.
  - [low] **Not rebuilt:** the briefing set (`validate` passes) and `extracted/port/stage/sdf/manifest.tsv` (written only by `sdf_compile.py new`; it still shows `water_carved` 0 for S26).
  - [low] **The walk-out check** holds by construction, since NoEnter did not change. Climbing the 276 banks that are now ≥ 38° needs T-SLIDE in the installed DLL.

## 17. Tong Gate floodgate gimmick (2026-12-18)

User report: on Tong Gate the floodgate "simply cannot be broken nor does it show a health bar compared to ps2 version". This section builds the map data that §15.3 planned: a 64xx drawbridge gimmick and the Act table. The DLL half (health-bar row, §16.6 flood caves) is the main session's. Static work only; nothing was run in game.

### 17.1 Engine findings [high unless marked]

- **Manager count (mgr+4).** `FUN_004c1150` counts the role-6 parts (sec5 row +0x34 == 6) of every placed object, in any group. `FUN_004c2e40` allocates mgr+8 as mgr+4 records of 0x2C bytes.
- **Registration.** `FUN_004c34a0` takes group base 0x40, part (group % 100) < 4:
  - role 6 → record +0x10 (the HP object);
  - row +0x58 == 20 (type 96) → +0x14; 18 (type 97) → +0x18; 19 (type 98) → +0x1C.
- **All four slots are required.** `FUN_004c3c80` runs `FUN_004c3fb0` over all mgr+4 records with no null checks, and the arm `FUN_004c41c0` writes through +0x14 and +0x18. So a map must have exactly as many role-6 parts as 64xx instances, and each instance must have all four parts. A lone type-95 part (the §15.3 alternative) would crash.
- **State machine `FUN_004c3fb0`** (corrects §15.3 in detail):
  - 0: unarmed; HP obj+0x158 = 3 (unhittable).
  - Arm `FUN_004c41c0`: only from record +0x20 == 0 (so a second arm is a no-op). Calls `FUN_0049ee30` role 6 (HP: +0x100 rot = (π/2, …), +0x158 = 0, +0x160 = 0, +0x15C = 2), sets +0x18 → +0x160 = 2 (collide only) and +0x14 → +0x160 = 3 (hidden). State 1.
  - 1 → 2 on the first damage. 2: rot.x eases toward π/2 − (1 − hp/max)·π/6 (leans up to 30° back as it is damaged).
  - HP < 1 → 3: rot (π/2, 0), pos (0, 0, 0, 1) (the HP part moves to the map origin), +0x18 hidden, +0x1C = 2.
  - 3 → 4 when obj+0x15C == 0: +0x1C hidden, +0x14 = 1 (drawn only), HP +0x158 = 3.
  - Force collapse `FUN_004c4200` (Act b1 perform): from state 1/2 with HP ≥ 1, same as the HP < 1 step.
- **Transform.** `FUN_0049f1d0`: world = M(+0x100 rot, +0xF0 pos) × M(+0x120 original rot, +0x110 original pos); `FUN_0048ec80` builds Rx (y' = y·cos − z·sin, z' = y·sin + z·cos) then Ry. The armed rotation is applied in the part's own space, about its local origin (the part's sec3 local position).
- **Object +0x160:** 0 = drawn + collides, 1 = drawn only, 2 = collides only, 3 = neither (collision tests 0x4b1161 / 0x4b2b76 accept 0 or 2). The loader (0x493DCE) starts it at 3 unless type row +0x3C ∈ {0, 2}: types 95 (0) and 96 (2) start shown, 97/98 (1) start hidden.
- **Hit path (corrects §15.3).** `FUN_004ca6c0` does not handle 64xx. The HP part is hit as an ordinary hashed destructible: `FUN_00485170` → BurnedCell bit-4 gate → `FUN_004b2a70` (row +0x14 ≠ 0, +0x2C ≠ 0, obj+0x158 < 2). Stock drawbridge cells carry bit 4 (S00/S03/S08/S10 values d6/de/56/5e). So the gate needs §15.2's bit 4 under its armed pose.
- **Stock part pattern** (S03 model 86): 95 = plank (H + L + C, local (0, 0, 1000), hinge at the local origin, plank flat along −z); 96 = chains (H, no C); 97, 98 = upright Coll boxes, no mesh.

### 17.2 Design (`tools/stage/stage_gimmick.py`, hooked into `stage_layout.py`)

- **Keeps the PS2 visual.** PS2 group 202 (kind 114, members 56/57/58) and its companion group 942 (kind 109, members 168/169) were S26 models 118 and 121. Both are replaced by one model 118, placement group **6400**, parts:
  - type 47: frame (member 56), static, as before;
  - type 95 (HP): the merged mesh of the gates and the central leaves (57, 58, 168, 169), pre-rotated so that Rx(π/2) about the pivot stands it up again; its Coll is three pre-rotated boxes over the gate openings; local position = the pivot (0, −800, 590);
  - type 96: the same mesh, no Coll, same pivot. A required slot (+0x14); flat, it stays under the ground, so it is not visible;
  - types 97 and 98: upright box Coll only (the closed gate's wall while armed / the rubble wall during state 3).
  - The drawbridge mesh of S03 model 86 was not used: it would not look like a floodgate, and the PS2 gate meshes fit the frame exactly.
- **Poses.** Unarmed, the HP and 96 meshes lie flat under the ground (mesh y ≈ 7,920-7,980, ground 7,999; the flat HP Coll spans 7,890-8,010), so they are not visible. Armed, the gates stand upright in the frame. Damaged, they lean up to 30° toward world −x (west, the player's side). Broken, the HP part moves to the map origin and 96 (drawn only) stays under the ground, so the gates disappear and the openings are clear.
- **Boxes** (model space, upright): (−2,120, −800, 530)-(−980, 1,068, 650), (−620, −800, 530)-(620, 200, 650), (980, −800, 530)-(2,120, 1,068, 650). With ry 1.571 at (14,500, 8,750, 15,500) the gate plane is world x ≈ 15,030-15,150.
- **BurnedCell.** `stage_cells` sets bit 4 from the flat Coll, dilated one cell. A sample of 7,938 points over the boxes at rx 90°, 75° and 60° all fall on bit-4 (and bit-2) cells. Diff to before: 204 cells gain bit 4, 48 gain bits 1 and 2 (cx 51-61, cz 52-71), the same in `S26_2-BurnedCell.bin`.
- **Supporting edits.** `ps2_props.PropStage` writes a part's `local` position into its sec3 record; `ps2_props validate` allows a translation on gimmick rows; `stage_layout` uses a prop's own `group` when set and `h_bbox_model` for the model-table bbox.

### 17.3 Act table (`S26-Act.bin`, 20 bytes, `stage_logic.ACT_TABLES[25]`)

As designed in §16.5:

```
00 43 00 01   Act 0: drain (ev0; no-op)
01 43 00 00   Act 1: flood (ev49)
03 40 00 00   Act 3: arm (ev41; no-op once armed). Health-bar act: test b0 = state 1 or 2
04 40 00 00   Act 4: arm (ev0)
05 40 00 01   Act 5: broken (ev48/ev49 test b1 = state 0 or 4)
```

Act 4 arms (stands up) the gate at ev0, but since §17.9 the DLL keeps it unbreakable until ev41: Act 4 is "closed", Act 3 "breakable". Ids 2 (ev0, ev47) and 3 (ev41) are the DLL's lock / unlock signals; the table is unchanged.

### 17.4 ev0 before ev48 [high]: no scenario guard needed

- `FUN_00541d60` inserts events sorted by descending priority (stable); `FUN_00541ec0` walks the list in that order, and `FUN_005462e0` / `FUN_005416b0` perform a fired event's actions completely before the walk goes on (priority ≥ 6000 runs at once, ungated).
- ev0 (prio 7000, `[40, 0]`) therefore arms the gate (record 4 → Act 4) before ev48 (prio 4000) first tests Act 5.
- Stock precedent: scenario 00 uses the same pattern with no guard. ev17 (prio 7000, `[40, 0]`) performs `[570, 0]` (arm the drawbridge) and ev30 (prio 4000) tests `[270, 0, 1, 1]` (broken).
- **Setup-time deferral.** If ev0 fires while flags bit 16 is set (battle setup), record 4 is only queued (§17.5) and the gate is still in state 0 when ev48 is tested. Stock ev30's condition A is `[270, 0, 1, 1]` alone, with no other condition, so stock map 0 has exactly the same exposure and does not fire ev30 at the start. S26 ev48 also needs ev59/ev47 not fired and its `[110, …]` condition.
- This settles §16.5's residual risk [high by the stock precedent; not traced through the setup walk itself].

### 17.5 Gimmick records

- Action 570 (`FUN_00541230`) reads record base + 0x2B·(40·map + rec). Without `common\gimmickpac-26.bin` the DLL fills the records with 0xFF, so nothing is performed. **`install_new_maps.py --gimmicks=26`** (new per-map filter; bare `--gimmicks` still means all maps) installs only Tong Gate's.
- During battle setup (flags bit 16 at `[0x767070]`) a record is only queued (+0x9A88) and drained at load (`FUN_00541300`, 0x409d69), as for stock.
- S26 records: k = 0-5 and 10-13 perform Act k only (ids 2 and 10-13 are not in the file: no-op); 6/7 clear/set bit 0 of battle+0x6be38 (read only by per-map AI code at 0x48C282-0x48C75F, 0x56186a); 8/9 close (0/0) and reopen (2/2) the area26 links 0x39-0x50, 0x3B-0x50, 0x3B-0x56 (and 0x54-0x16, 0/0 in both). All four links exist in `area26` section 1, and `FUN_005299f0` only rewrites existing links. So records 6-9 are safe [med: their AI effect is untested].
- The other maps' records (24: 4, 27: 14, 28: 10) stay uninstalled: their Act files are empty. (Since then map 27 has §21's table and map 28 §25's.)

### 17.6 Health bar (DLL, main session)

- Table 0x720050 row 26: `{0x40, 0, 130, 125, 155, 185, 3}` and second entry `{0x4E, 0, 0, 0, 0, 0, −1}`; name table 0x750888 entry [26·2] = "Floodgate", [26·2+1] unused; `cmp eax, 0x17` at 0x54bb6d → 0x1D (§15.3).
- The rectangle (x 13,000-15,500, z 12,500-18,500) covers the free west approach (cx 57-59) and the gate plane; stock rectangles sit on the approach side. It replaces §15.3's placeholder {140, 150, 150, 160}. Act 3 = armed and standing, so the bar disappears once the gate is broken.
- §17.9: Act 3's test is true from ev0 (the gate is armed then), so the row's kind is 0x4E (none) while the DLL lock holds and 0x40 from ev41. `FUN_00539220` reads the row every frame from the DLL buffer.

### 17.7 Files and checks

- Rebuilt: `stage_layout.py 25`, `stage_water.py build 25`, `stage_cells.py build 23 24 25 26 27`, `stage_logic.py` (Act), `stage_logic.py files 25`. Only `ps2_25` changed; `ps2_23`, `ps2_24`, `ps2_26`, `ps2_27` (PC maps 24, 25, 27, 28) and `gimmickpac.bin` are byte-identical to before (rechecked after all runs).
- md5: S26-Act fa30c66818351995647fea9db47f31b1, S26-Opl2 227b9cd95dcd985edb23e599dee67d35, S26-ModelH ceff8d2dae88f838b3d01db5f4f4625b, S26-ModelL f6cb5e3cd42c7ee35508c3bc0213c2f6, S26-ModelC a3a99216a34f0eb945f36ad32f9f8d37, S26-Coll 9ebb8bd4f2e1f995489a94fc0dd2cf4e, S26-BurnedCell 7617ba42960ed599c190627c6d92003e, S26_2-BurnedCell 5a7e02c39ca173b2e8fb5ff94b01ec78. ModelM/R, g1t, Opl2w, FloodRise, SlopeCell, step, step2 unchanged.
- Validates pass: `stage_gimmick.py validate 25` (12 checks), `ps2_props.py validate 25` (9,399 checks, 0 failed), `stage_cells.py validate new`, `stage_water.py validate` (0 failures), `stage_logic.py validate`, `stage_layout.py gates` (14 right, 0 wrong) and `camps`.

### 17.8 Open

- **[med] Visuals untested.** The lean (up to 30°) may clip into the frame; the flat unarmed meshes may poke a few units through the ground.
- **[med] State 3 → 4** waits for obj+0x15C == 0, assumed to be set by the hit/destroy code as for the stock drawbridge.
- **[low] Hash after rotation.** The HP part is hashed at its unarmed pose; the stock drawbridge works the same way, and bit 4 covers both poses here.
- ~~[low] No PC disarm~~: §17.9. ev47's record 2 locks the gate again (states 1 and 2; a gate already falling is left alone).
- ~~[low] Early break~~: §17.9. User, in game 2026-12-20: "I was able to break it early and so the event never triggered later in the battle". The gate is now unbreakable until ev41.

### 17.9 Floodgate lock until ev41 (2026-12-20; DLL, built, not tested in game)

User report: the floodgate could be attacked and broken early in the battle, and then the flood never came. On the PS2 it only becomes a breakable target after "Hurry, destroy the floodgate!" (ev41).

**Stock mechanisms [high on the code].**
- Of the kinds read (0x40, 0x41, 0x42, 0x47, 0x48, 0x4D), the only "unhittable until an Act" gimmick is the 0x40 drawbridge's **state 0**. `FUN_004c3fb0` state 0 writes HP obj+0x158 = 3 every frame, and the weapon hit test `FUN_004b2a70` needs +0x158 < 2. The arm (`FUN_004c41c0` → `FUN_0049ee30`) sets +0x158 = 0 and moves to state 1. State 1 does not touch +0x158; it goes to 2 once HP ≠ max.
- State 0 is tied to the unarmed pose. On S26 that pose lies flat under the ground, and part 97's wall is hidden (§17.2), so an unarmed floodgate would be invisible and walk-through. `FUN_004ca830` b1 ("broken" = state 0 or 4) is also true then, so ev48 could fire at the start. That is why §16.5 arms at ev0. Data alone cannot give "standing and closed but unhittable":
  - a gimmick record performs one Act (`FUN_00541230`: byte 0 → `FUN_004cf3c0`, byte 1/2 a bit of battle+0x6be38, then area links), and ev41 performs only record 3;
  - part 96 (+0x14), the only part shown before the arm and hidden by it, is shown again in state 4 (`FUN_004c3fb0`);
  - the other kinds do not gate damage. 0x42 (66xx, `FUN_004cb200` / update in `FUN_004c3c80`) is breakable from registration and can be force-broken (b0) or restored (b1, `FUN_0049f120`). 0x47 (71xx, role 20, `FUN_004cb290`) opens and closes doors (`FUN_0049ee30` / `FUN_0049efe0` / `FUN_0049e390`). 0x41 (65xx) is an emitter / effect switch (`FUN_004ca1c0`). 0x48 (72xx, `FUN_004cb390` / test `FUN_004cb3f0`) shows (b0: +0x160 = 0) or hides (b1: 3) an object. 0x4D (77xx, `FUN_004cb670`, update in `FUN_004c3c80`) is a one-shot visibility switch: perform (a, b) gives each part `a` in state 0 the tag `b`, then +0x160 = 0 if type row +0x60 == b + 1, else 3. Kinds < 0x14 are map 4 / 7 / 13 code (`FUN_004cb560`).
- Stock Act tables using 0x40: S00 (drawbridges 0-1, plus 0x41/0x42/0x49), S03 (instance 1), S10 (0-1). §17.4: stock scenario 00 arms its drawbridge at battle start too. Whether any stock scenario arms a 0x40 mid-battle was not checked.

**PS2 arming [high on the scenario; the PS2 code was not traced].** Scenario 54 performs gimmick record 2 at ev0 and ev47, and record 3 at ev41 (`[570, 3]`, then the floodgate ping and string 12). Records 2 and 3 of `gimmickpac-26.bin` are `02 ff ff …` / `03 ff ff …` (Act 2 / 3, no bit edit); the installed file and `S26-Act.bin` match the built ones (md5 c722b62e…, fa30c668…). With records performing Act k, these are the PS2's disarm (2) / arm (3) pair. Nothing in the scenario tests Act 2, 3 or 4; ev48/ev49 test Act 5 and the bar tests Act 3. §14.2 said the PS2 Act logic is not data; it is (§21.1, part 11). Tong Gate's PS2 table (`stage_setpieces.py ps2act 25`), not followed up: Acts 0 / 1 run fn 5 / 4 on group 942 (kind 0x6d, the floodgate's central leaves) plus hide / show of a kind-0x22 group at the origin; Acts 2-7 are global ops (precondition bytes 0x18, 0x17, 0x1a, 0x19, 0x10, 0x0f: switch 0x184e50, not read); Acts 8-11 show / hide the kind-0x1b / 0x21 boat groups near (45-68k, 45-52k); Acts 12 / 13 kinds 0x64 / 0x1d.

**DLL (`ps2maps.cpp`).**
- **X-FGACT**, `FUN_004cf3c0` entry 0x4CF3C0, 7 bytes `53 56 8B F1 8B 4E 04` (kPost; eax = Act id). On map 26, id 2 locks and id 3 unlocks. Act 2 is not in `S26-Act.bin`; the lookup would return at 0x4CF3E8, but the entry sees the id first. Callers: 0x5412B6 (records), 0x5413B6 (the setup-queue drain `FUN_00541350`), 0x540951 (action 380), and 0x52CCF5 / 0x52CD21 / 0x52CE75. The last three perform Acts 2 / 1 directly, but only on battle 0x31 (`FUN_0052cc90`, called at 0x42A902) or under flag bit 14 (`FUN_0052ce60`, from 0x4EB8FA); Tong Gate is battle 27 [med on bit 14].
- **X-FGHOLD**, `FUN_004c3fb0` entry 0x4C3FB0, 8 bytes `8B 41 20 BA 03 00 00 00` (kPost; ecx = record, the only caller 0x4C3CD6). On map 26, in states 1 and 2: locked and HP +0x158 == 0 → 3; unlocked and == 3 → 0. A dying / broken HP part (1 / 2, `FUN_0049de80`) is left alone.
- **X-FLOODINIT** now also resets the lock each battle (`FloodgateInit`: locked, on only for map 26).
- **Bar.** `g_garea[26]` kind = 0x4E while locked, 0x40 while breakable.
- No branch lands inside either replaced range (objdump). Every other map runs unchanged; the hooks return at once when the battle is not map 26.

**Result.**
- ev0: the gate stands closed, collides (+0x160 is untouched), and shows no bar. Weapons pass through its HP part. Act 5 stays false.
- ev41: breakable, the bar shows, and breaking it gives Act 5 → ev49 → the flood as before.
- ev47: locked again.

**Files.** Only `dinput8.dll` changed. `S26-Act.bin`, `gimmickpac-26.bin`, the Opl2 / Model / Coll / cell files and the flood files stay as built in §17.7 / §16.8.

**Open.**
- [med] Untested in game.
- [low] Weapons now pass through the closed gate (no hit spark). The PS2 behaviour there is unknown.
- [low] Allied AI may still walk up to the gate before ev41 and swing at it uselessly.

## 18. Horses stuck at river banks (2026-12-18)

User report, from playing Jiang Dong (S24): the river now wades (§16), but where the horse should climb out of the water onto land it gets stuck. The user has to dismount and time a jump to reach the ground. All work here is static: the PC exe, the PS2 ELF (`extracted/ps2_disc/SLUS_217.74`, VA = file offset + 0xFF800) and the built and stock cell files. Nothing was run in the game.

This section corrects two earlier statements:
- §1, `slop` row: the format is 3 bits per cell, not 4, and the grid maps cleanly onto SlopeCell (§18.2).
- §9.2 / §9.4: the "PC steep cells" in stock SlopeCell are the PS2 `slop` cells.

### 18.1 Engine: the slide test is the only terrain limit on climbing [high for terrain; med overall, §18.5]

> Corrected in §22.9 (F1): a SlopeCell code also blocks movement in 2D, like NoEnter, for actions whose row lacks 0x4000 / 0x8000.

**No step-height test.** The move path checks NoEnter (`FUN_004ad220`), object walls (`FUN_004d8dc0` → `FUN_004d8c10` / `FUN_004d8c90`) and object ceilings (`FUN_004d8d00`, BurnedCell bit 6). It never tests the terrain height. Terrain stops a unit only by making it slide.

**Ground query `FUN_004d91a0`** writes these fields on the unit:
- +0x1D0: ground height.
- +0x1C0: the face normal of the triangle under the point. `FUN_004add30` uses the cell's own `SDFC` diagonal.
- +0x1E8: the slide flag.
  - On terrain it is `FUN_00482b00`, the SlopeCell walk code at the point, 0 or 1. Its only caller is 0x4D92BC.
  - On an object it is the type-row byte at +0x30. The value 2 means "never slide".

`FUN_004dcb50` then derives +0x1D4 (the slope heading) and +0x1D8 (the slope angle in radians) from that normal.

**The PC slide predicate** is the same for humans and horses:

```
flag == 1  ||  (flag != 2  &&  water(+0x1DC) <= ground(+0x1D0)  &&  angle(+0x1D8) >= 0.6632251 rad (38.0 deg))
```

+0x1DC holds the water height only where BurnedCell bit 3 is set and the water is above the ground (`FUN_004e11c0`); elsewhere it is 0. A point under water therefore never slides.

**Where the 38° term is tested.** All five sites read `[0x724bb0]`:

| Address | Function | Role | Class |
|---|---|---|---|
| 0x4E5255 | `FUN_004e5220` | IsSliding helper | — |
| 0x51789D | `FUN_00517860` | slide start | human |
| 0x517CC5 | `FUN_00517c70` | slide continue | human |
| 0x51B215 | `FUN_0051b1d0` | slide start | horse |
| 0x51B545 | `FUN_0051b4f0` | slide continue | horse |

The class assignment comes from RTTI: vtable slots 10 and 11 of `CUpdateHumanActionNormal` (0x71FD34; MoveArms and FireArms share these slots) and of `CUpdateHorseActionNormal` (0x71FD94). A sixth read, at 0x5150F3, is the steep-slope run handling, not a slide. The PS2 has that one too.

**Horse vs person.**
- The threshold is the same for both.
- The human's slide start skips once while +0x260 > 0; the writers of +0x260 were not traced. It also has a stagger branch, taken when +0x104 < 1.
- The horse has neither. It turns along the bank (heading = slope direction ± 90°, actions 0x90/0x91), or takes action 0x18 at ≥ 80°.
- The human can jump over the steep band. [med]

**Why the horse gets stuck** (mechanism [high]; that this is what the user hit on S24 [med], see §18.3: S24 today is no worse than the PS2 rule or the stock maps in the metric). It wades without sliding, because it is under water. It then reaches the part of the bank above the water line, which is ≥ 38°, slides back along it into the water, and the cycle repeats.

### 18.2 PS2: slides come only from the `slop` grid [high]

**The PS2 slide tests use the flag alone.**
- The human slide is at 0xE1350 and the horse slide at 0xDD0F0 (actions 0x90/0x91/0x18). Both test only `flag == 1` (`lbu 0x4e8; xori 1`).
- The 38° immediate (`lui 0x3f29 / ori 0xc91f`) occurs once in the ELF, at 0xE529C. That is the counterpart of the PC's 0x5150F3.
- **The PC added the angle term at the five sites of §18.1.**

**Where the PS2 flag comes from.** The PS2 ground query is at 0x19CA00.
- On an object hit: flag = 1 if obj+0x88 & 0x1000, else 2.
- On terrain: flag = `0x34eb20(cell struct at gp−0x7438, pos)`.
- `0x34ee70` loads that struct:
  - +0 = entry 1116+k (`slop`)
  - +4 = 1144+k (STEP)
  - +8 = the step2 entry, maps 2 / 12 / 25 only (1172 / 1173 / 1174)

**`slop` format.**
- Header: `slop`, u32 1, u32 w, u32 h.
- Body: w/2 bytes per row, 2 cells per byte. code = (byte >> 3·(col & 1)) & 7. Bits 6-7 are 0 on all 28 maps.
- The codes are the walk codes 0-5 on 500-unit cells, tested like `FUN_00482b00`.
- Rows flip, and each cell expands 2×, as for the walk codes (§9.2).
- `stage_cells.ps2_slop(k)` decodes it to the PC grid.

**Stock PC SlopeCell = NoEnter ∪ PS2 `slop`** (`stage_cells.py validate slop`).

On NoEnter-free cells, pooled over the shared maps:

| Measure | Value |
|---|---|
| P(stock SC ≠ 0 \| slop ≠ 0) | 0.916 |
| P(slop ≠ 0 \| stock SC ≠ 0) | 0.834 |
| Same code where both are set | 0.932 |

- The flood maps 2 and 12 and the remade maps 7 and 21 score lower.
- Over all cells, binary agreement with stock SlopeCell is 0.953 for NoEnter alone and 0.976 for NoEnter ∪ `slop`. That beats the §9.4 relief rule (0.973).
- The new maps ship SlopeCell = NoEnter, so they lack the PS2 slide cells.

**How much of the steep ground `slop` flags.** Share of the free cells at ≥ 38° that `slop` flags:

| Maps | Share |
|---|---|
| Stock river maps 4, 6, 8, 11, 14, 20 | 77-93% |
| S24 | 87% |
| S27 | 51% |

### 18.3 Data: the banks

**Stock heights are the PS2 heights.** [high] On the free dry vertices of maps 4, 6, 8, 11, 14 and 20:
- stock = 1.000 × PS2 − 16 to + 1;
- the median difference is −1 to −3.

The PC did not regrade the river crossings. Stock banks are as steep as the PS2 ones, and the same slides happen on stock maps: under the stock rule, only 9-39% of the stock shoreline is exitable (S04 39%, S06 11%, S08 9%, S11 29%, S14 30%, S20 9%).

**The new banks** are steps in the PS2 terrain:
- The bed is flat at 4,850 on S24, and the banks rise at 45-56° for 2-6 PC cells.
- On S24, row 153 rises 4,850 → 6,218 in 6 cells.
- Ring 1 around the wading water: angle median 41° on S24 and 44° on S27; 9° on S26 and 21° on S28.

**The exit metric.** [med]
- Shoreline: the free cells next to fully submerged, walkable water.
- Exitable: a shoreline cell from which a path through non-sliding free cells reaches land at least 6 cells from the water.

Results, as the share of the shoreline that is exitable (scratch scripts `bank2.py` and `slop6.py`):

| Map | Now: SC = NoEnter, + 38° | SC = NoEnter ∪ slop, + 38° (data only) | SC = NoEnter ∪ slop, no 38° (the PS2 rule) | SC = NoEnter, no 38° |
|---|---|---|---|---|
| S24 Jiang Dong | 33.6% | 27.6% | 32.6% | 90.6% |
| S26 Tong Gate | 77.6% | 74.5% | 76.5% | 81.6% |
| S27 Ru Xu Kou | 35.2% | 35.2% | 89.3% | 92.9% |
| S28 Jie Ting | 56.3% | 56.3% | 61.6% | 61.6% |

**Reading the table.**
- **S24.** The PS2 rule and the PC rule give about the same exits: 22 shoreline cells exit only under the PS2 rule, and 26 only under the PC rule. The banks where the horse sticks also slide on the PS2, where `slop` flags 87% of them.
  - The low ledges (bank top less than 300 above the water within 2 cells) slide under neither rule.
  - The banks that stop the horse are tall ones: in 2 cells they rise more than 700 above the water.
- **S27.** The 38° term removes most of the PS2 exits.
- **Rocks in the stream.** On S24, 28 river props (sec3 70-72, 40-210 high) sit in the stream. A horse cannot cross them; a person can jump onto them. [med]

**Props are faithful to the PS2; on S24 they close about a fifth of the exits the slide rule leaves (146 → 115).** [med]
- The PS2 groups behind them all collide (`pairing.PS2Map(23)`, member Coll offsets valid, not `NO_COLL`), with the same heights: group 1065 (sec3 70, donor S09#171) tris 10, −20 to 164; 1075 (sec3 71, S20#125) −20 to 65; 1086 (sec3 72, S06#107) −100 to 211. Group 449 (sec3 30, S02#42) has 2,000-tall primitive boxes.
- Type rows: sec3 70/71 → type 150 (+0x10/+0x14 = 2/2, +0x30 = 2, never slide: a horse can stand on them); sec3 72 → type 152 (+0x30 = 0, so the 38° rule applies on its faces).
- Exit metric with the undilated footprints of colliding props blocked where they stand > 60 above ground or water (scratch `props2.py`):

| Map | PC rule | + prop footprints | No slide | + prop footprints |
|---|---|---|---|---|
| S24 | 33.6% | 26.4% | 90.6% | 74.5% |
| S28 | 56.3% | 48.3% | 61.6% | 54.6% |
| stock S04 | 39.1% | 39.1% | 90.4% | 84.4% |
| stock S11 | 28.5% | 28.2% | 80.4% | 29.4% |
| stock S20 | 9.0% | 8.4% | 99.8% | 28.2% |

- S26 drops 77.6% → 41.5%, but the metric counts its quays and piers (sec3 93/115/116/120 at y 8,200) as walls although units walk on them, so that figure is not meaningful.
- The S24 exits the props close are near the sec3 70 rock cluster at x 23,150-23,650, z 37,430-38,600; sec3 30 at (22000, 5000, 39000); sec3 108 at (23000, 3155, 38000); sec3 2 at (20000, 5000, 37000); and sec3 70 at (49750, 4850, 46500). These are the places to check in game.
- Controls without props: 17 S24 shoreline cells are low (bank top < 300 above the water within 2 cells), exitable under the PC rule, and more than 3 cells from any colliding prop (scratch `ledge_pick.py`), e.g. (25625, 4891, 38125), (27625, 4891, 37875), (29875, 4891, 34125), (34625, 4891, 29875), (45125, 4898, 37875). If the horse also sticks there, the cause is not the slide rule or the props. The next static step is then the per-unit virtuals at vtable +0xE0 / +0x108 (§18.5).
- On stock maps, the props stand where the slide rule already blocks (the PC column barely moves). On S24 and S28 they block exits that the slide rule leaves open. No prop-data change is proposed: the collision matches the PS2.

### 18.4 Fix

**No cell-data fix.** Not built.
- `FUN_00482b00` returns only 0 or 1, and the flag value 2 comes only from objects. SlopeCell can add slides but cannot remove the 38° term.
- **Unbuilt data candidate: never-slide ramp props.** An object hit with type-row +0x30 = 2 never slides (§18.1), and S24 already has such a row (type 150). So a collide-only, invisible ramp prop laid over a ford bank, under 38° or with +0x30 = 2, could let the horse out without a DLL change. It would go through `stage_layout`. Unknowns:
  - whether `FUN_004d91a0` prefers the object over the terrain when both are under the point (it takes the object hit when one is found, but the selection between object and terrain heights was not read);
  - the +0x3C start state (0 or 2 = collides, §14);
  - it needs its own Coll mesh, a type row in the hash (+0x10/+0x14 ≠ 0) and BurnedCell bits 1/2 over it.
  Not clear and low-risk without an in-game check, so it is not built.
- Regrading the banks under 38° means reshaping whole hillsides:
  - S24's bank needs at least 8 cells for its 1,368 rise.
  - On S27, 1,393 cells in the 6 rings around the water slide under the PC rule but not under the PS2 rule (median 53°).
  - Props sit on those banks.

**DLL (proposed; `src/` is outside this pass).** On maps 24-28, drop the 38° term at the five sites of §18.1 and keep 0x5150F3.
- The simplest form: each site is `0f 2f 05 b0 4b 72 00` (`comiss xmm0, [0x724bb0]`). Point its 4-byte operand, at 0x4E5258 / 0x5178A0 / 0x517CC8 / 0x51B218 / 0x51B548, at a DLL float.
- Set that float to 0.6632251 on stock maps, and to a value no slope reaches (e.g. 4.0) on maps 24-28.
- Re-read the bytes before patching.

**Then pick the SlopeCell to pair with it:**
- **(a) The PS2 rule (fidelity; the choice for S27/S28).** Set `stage_cells.SLOPECELL_SLOP = True` and rebuild: `stage_water.py build 25`, then `stage_cells.py build` (the §16 order). SlopeCell becomes NoEnter ∪ `slop`, so slides happen exactly where the PS2 had them: S27 89%, S28 62%, S26 77%. S24 stays at 33% (26% with props), because the PS2 slides those banks too: **(a) does not address the S24 report.**
- **(b) No terrain slides (the option that moves S24).** Keep SlopeCell = NoEnter. S24 rises to 91% (74.5% counting prop footprints) and S27 to 93%. It is looser than both the PS2 and the stock maps.

**Do not ship (a)'s SlopeCell without the DLL change.** With the 38° term still active, it only adds slide cells (S24 33.6% → 27.6%).

**Built now:** no game file. `tools/stage/stage_cells.py` gains:
- `ps2_slop(k)`;
- `SLOPECELL_SLOP` (default False here; True since §22, with a shore band; at the time the build output was unchanged, rechecked: each built `S##-SlopeCell.bin` equals NoEnter);
- `validate slop`.

The opt-in SlopeCells were written to the scratchpad only, not to `extracted/port/`:

| File | md5 |
|---|---|
| S24-SlopeCell | 6b59ac4da0583eff2f9e7fe6606b918d |
| S25-SlopeCell | f6a33c05a689258c64578e5520a8e3d4 |
| S26-SlopeCell | 04fcf0c200d79d1f52baa1055cdfbec6 |
| S26_2-SlopeCell | 86d031b6b81983cf6428ab824d654e6a |
| S27-SlopeCell | 6987046508d325f6694bc7177e935f61 |
| S28-SlopeCell | 739588b002a6394978869eb655da93bd |

`install_new_maps.py --install` installs `S##-SlopeCell.bin`, which is required, and `S26_2-SlopeCell.bin`, which is optional.

### 18.5 Open

- [med] The exit metric works per cell; the engine tests the slope per point. The horse's body radius and its turn-along-the-bank response are not modelled.
- [med] The "PS2 also slides on S24's banks" reading assumes the PS2 horse reaches `0xdd0f0` with the terrain flag from `slop`, as the code shows. It is not checked against the PS2 in play.
- [low] The writers of +0x260 (the human's one-shot skip) were not traced.
- [med] Unread code:
  - The horse's slide-continue `FUN_0051b4f0` was not decompiled. Its 38° read was checked only by bytes, at 0x51B545.
  - PS2 angle readers 0xA0F4C and 0xB5D9C, and flag reader 0xA96A0, were not disassembled. "PS2 slides come only from `slop`" holds for the two slide functions read.
  - The per-unit virtuals at vtable +0xE0 and +0x108, passed into the object-wall tests, were not read. A horse-specific radius or step there would change the object-wall picture, but not the terrain one.
- [med] Low ledges. Ledges rising less than 300 slide under neither rule in the metric, yet the user reports the horse sticking on them. Either a prop stands there (see the list in §18.3), or there is a limit not found statically, such as the horse's body radius against the bank triangles. `FUN_00501870` (water ground = water − 150, no ground-follow when it is more than 100 off) belongs to the list at manager+0xF7F78, walked by `FUN_00505840` with next pointer +0x6C. That is not the unit list, so it is not taken as the horse path.

## 19. Minimap base glyphs for maps 24-28 (2026-12-18)

User report (Tong Gate): capturing a base does not show on the minimap. The new maps had map-only minimap rows (`n_base = 0`), so no base glyph was drawn and no owner colour was shown. Built statically; not run in game.

### 19.1 How the stock minimap draws a base [high]

- **Row** 0x753B70 (relocated to `g_minimap`): `{n_gimmick, n_base, map rect, first gimmick rect, first base rect, f32 W, H}`.
- **Sprite build** `FUN_00561470` (called at 0x561251, right after the F-MM file load in `FUN_00561170`). For each glyph k:
  - It reads rect `first_base + k` in 0x713910: `{u16 texture index (always 0), u16 sub (1-based, unused by the draw), x, y, w, h, tex w, tex h}`. The UVs are x/tw .. (x+w)/tw.
  - It stores the sprite quad from `pos` to `pos + (w, h)` (0x5617C2-0x56180B), so **the position is the glyph's top-left**, in map texels. The map sprite itself is drawn at `pos[map rect]` = (0, 0).
- **Positions** 0x7655E8 are filled by the static initializer `0x6D9870` as `0.004 × constant` (scale f32 [0x753B40] = 0.004 = 4 / 1000). An offline emulation of that initializer (all 272 entries) gives **pos = 4 × (min x, min z) of the camp's area cells**. **Rect w, h = 4 × the camp's area-cell bounding box.** This holds for every stock glyph on maps 0-17 and 20; the one exception is map 2 camp 9, drawn 8 texels wider.
- **Glyph k is camp k** (area sec 3 order). `n_base` = the number of sec 3 camps (area id ≠ 128), type-4 gate camps included (the thin 12 × 4 / 4 × 12 glyphs).
- **Art.** Solid white (255, 255, 255, 255) silhouettes, 4 texels per area cell. They are packed edge to edge in the atlas area beside the map. The shape is the camp box with one-cell gate nubs. The rule below matches 98.2% of the stock glyph cells; the misses are a few hand-drawn L-shaped main camps (maps 3, 10, 14).
- **Colour** (per frame):
  - `FUN_00561860` sets slot k (+0x570 + 4k) = force record `[battle + owner × 0xDC + 0x10]`, where owner = camp k's `[battle + 0x656F4 + k × 0x2A4]` (camp +0x1EC). The slot is 0 while camp +0x1F4 ≥ 2.
  - `FUN_00561BC0` then writes colour table 0x753B5C[slot] into sprite k's colour dword (sprite +0x18): `40F46830`, `404E30F4`, `403AE6E9`, `E028B078`, `0`.
  - `FUN_00561C00` draws the `n_gimmick` sprites (+0x58) and the `n_base` sprites (+0x15C).
  - So the white glyph is tinted by the owner's colour. That it is a vertex-colour multiply, with the top byte as alpha, is inferred [med]; the draw path `FUN_00553FB0` was not read.
- **Capacity:** 5 gimmick sprites (+0x60..+0x160) and **20 base sprites** (+0x160..+0x570, stride 0x34), then the 20 colour slots. Map 8 uses all 20; the new maps need 9-13.
- **Readers of the two tables:** only `FUN_00561470` (rect + pos) and `FUN_005618D0` (Chi Bi's moving ships, rect + pos). The rect table is file data (.rdata); the position table is .bss. No data-section pointer references either table.

### 19.2 Design (option b, relocation) — `ps2maps.cpp`

| Part | What |
|---|---|
| T-MMRECT | 0x713910 → `g_mm_rect[272 + 5 × 20]`. Operands: 0x56148B and 0x561A36 (0x713910), 0x561A30 (0x713914), 0x56153E and 0x5616D5 (0x713916). Rows 0-271 are copied from the exe in `BuildTables` |
| T-MMPOS | 0x7655E8 → `g_mm_pos[272 + 5 × 20][2]`. Operands: 0x5614A9, 0x5614C3, 0x561532, 0x5616BC, 0x561905, 0x56195A, 0x56198D (0x7655E8); 0x5614B7, 0x5614E1, 0x561961, 0x561994 (0x7655EC) |
| Stock positions | The DLL (dinput8, loaded by import) installs before the exe's static initializers run, so the copy happens in `MinimapLoad`, inside the F-MM site, on every minimap load. The sprites are built right after it (0x561251). `FUN_00561170`'s other path (arg byte 0) rebuilds without loading and keeps the last load's tables |
| New glyphs | Map 24 + n's glyphs are entries 272 + 20n onwards (rect + pos from `kMmGlyphs`, `#include "game/ps2maps_glyphs.inc"`). The row is `{0, N, map rect, 272 + 20n, 272 + 20n, W, H}` |
| Donor fallback | `MinimapLoad` sets the row's `n_base` to N only when `Resolve` served the map's own `mmNN.lzp` (out == kHost), else 0. A donor's atlas has other art at those rects |
| Check | `tools/re/verify_ps2maps.py` now also scans both tables (the initializer's stores are excluded). It reports 36 sites, 35 disps, 0 mismatches and 0 unlisted refs |

Option (a), overwriting stock entries per battle and restoring them, was rejected. It rewrites the exe's tables, needs restore state, and the index ranges after the reused map rects are too short: map 25 needs 12 entries after rect 261, map 27 needs 9 after 270 (the table ends at 271), and map 28 needs 13 after 15.

### 19.3 Data — `minimap.py`

- `stamp_glyphs(k)`, run by `build` and by `minimap.py glyphs`:
  - Reads only the built `mmNN.lzp` and `areaNN.bin`, not the cell files.
  - Clears the texels outside the map's W × H, then draws one glyph per area sec 3 camp.
  - Glyph shape (`glyph_shape`): the bounding box of the camp's area-grid cells (sec 2 byte 1 = the camp's area id). Edge lines holding ≤ 1/3 camp cells are peeled off as gate nubs.
  - Packing: shelf-packed with a 4-texel gap into the free strip, right of the map (mm24/26/28 from x 320, mm25 from x 256) or below it (mm27 from y 320).
- `write_glyph_inc` writes `src/game/ps2maps_glyphs.inc` (`{PC map, atlas x, y, w, h, pos x, pos y}`, in decimal). The DLL compiles it in, so a rebuilt atlas needs a DLL rebuild.
- `minimap.py glyphs check` builds an offline composite of what the engine draws (`ps2_KK/mmNN-bases.png`). It checks that each rect lies off the map area and is opaque, that each position lies inside W × H, that every camp cell is covered, and that the count matches the camps. Result: 0 problems.

| Map | Camps / glyphs | Sizes |
|---|---|---|
| 24 | 9 | eight 20 × 20, one 32 × 44 |
| 25 | 12 | 24 × 32, seven 20 × 20, 32 × 32, three gate bars (12 × 4, 4 × 12, 12 × 4) |
| 26 Tong Gate | 9 | two 32 × 32 (main camps 0 and 6), five 20 × 20, two gate bars (bases 7 and 8) |
| 27 | 9 | two 32 × 32, seven 20 × 20 |
| 28 | 13 | three 32 × 32, ten 20 × 20 |

- The base squares drawn in the PS2 map art line up with the glyphs on the composites. Exception: map 25's main camp 0 (area cells x 9-14) sits about 4-8 texels left of the walled square in the art. The glyph follows the area cells, which is what capture uses, as on stock.
- Not done: gimmick glyphs (`n_gimmick` stays 0). The Tong Gate ships would need a new gimmick record and a scenario change (`tong_gate.md` §5).

## 20. Distant ground, PS2 rail runs and bridges on maps 24-28 (2026-12-20)

User reports: (1) the PS2-only maps show much worse detail and more pop-in at distance than the stock PC maps, even at draw distance Ultra; (2) on Tong Gate, rails on the mountain paths "veer off" or float; (3) on Ru Xu Kou the bridges "are not bridges, I can go through them". Static work only.

### 20.1 Far ground = the low bake only [high]

- `FUN_004aea90` fills Landscape shader slot 8 = `g_vLowTexBlendDistance` (descriptor 0x715988 → name 0x71EA68; table 0x7159B0 = {0xA entries, base 0x715908}) with {−1/1250, (R − 1)·250, 0, 0}. R = Landscape+0x20 = 30 cells (`c7 46 20 1e 00 00 00` at 0x48FB34; split screen ends at 1,050, float 0x724AF8).
- So the layer passes fade into `stageNNlow.g1t` between ~6,000 and 7,250 units from the camera, and past that the ground is the low bake alone, on every map. The draw-distance settings do not move this ring.
- Low g1t chain: loaded at 0x4A0031 → [0x75C470]+0xC → scene+0x28260 (0x497E14) → Landscape+0x90 (0x49812D / 0x4AEA40) → bound at 0x4AEFBB. Patch LOD (0x4AC0D0-0x4AC613): the 5 × 5 patches round the camera get the layer passes (0x4A31D0), the rest level 0.
- Stock low bakes are textured: neighbour |Δ| 7.2 (map 4), 10.6 (1), 9.8 (9); alpha 0-79 and tracks luminance (r 0.98 / 0.99 / 0.91 / 0.90 on maps 4 / 1 / 10 / 11; not on 9). The 2026-12-14 bakes (`bake_low`, §13.3) were one flat colour per cell: |Δ| 0.12-0.41, constant alpha, on all five maps. That is the "degraded LOD": everything past ~7k is a colour wash, and the 6-7.25k ring where real texture appears reads as pop-in.
- Fix, `ground_paint.bake_low_detail` (`python ground_paint.py low [K ...]`; `paint()` now uses it too): per low texel, the blend-weighted sum of the donor's layer textures (decoded level 0, tiled every `LOW_PERIOD` = 4,000 units, box-filtered to the texel footprint), then per-channel gain/offset moment-matched to the donor's own stock low bake (64 crops of 32²), alpha = a linear fit on luminance (constant when r < 0.5). The stock grain is not phase-coherent with any layer tiling (high-pass r ≤ 0.04 for periods 250-8,000), so only its statistics are matched; 4,000 looked closest on donor 4 (1,000 gives a fine regular grain).
- Fit on the donors (stock |Δ| / rebuilt |Δ|, block error rebuilt / constant): 4: 7.2 / 11.1, 8.4 / 10.3; 1: 9.5 / 14.9, 18.7 / 29.3; 9: 9.6 / 13.0, 11.4 / 13.5; 10: 11.6 / 14.3, 14.7 / 26.0; 11: 16.5 / 17.9, 12.3 / 20.6.
- New files (`extracted/port/stage/sdf/` and `stage_maps/ps2_KK/`), |Δ| now 8.2 / 9.0 / 8.5 / 9.0 / 10.5 and alpha structured on 25-28 (map 24's donor 9 has no alpha trend: constant 19). md5: stage24low da4917b3…, stage25low 8761c174…, stage26low 3ecf41df…, stage27low d8ad8b36…, stage28low b2574e28…. `stageNN.sdf` / `stageNN.g1t` are unchanged (md5-checked). The §13.5 rows for the low files are superseded.
- Other causes, measured but not changed: the new maps have 1,001-1,485 placements against 1,982-3,760 on stock (the PC-only scenery, mostly class 0-2 and tree-path parts, has no PS2 group to pair with); no `stageNNfar` terrain (g_far = 0 for 24-28, the donors except 9 have one). Class / LOD shares, per-map exe tables (EB74 / EB8C / EBA8 / 715660) and donor prop data are the same as stock.

### 20.2 Rails: one PC piece per PS2 run [high]

- The PC remade the PS2 fence and rail runs (1,000 or 2,000 long, and 1,000 × 1,000 corners) as pieces about 490-500 long placed in chains. On stock He Fei (S10) a PS2 1,000 rail = the PC piece at the pivot + a second piece at local (0, +500); a corner = model 35 at the pivot + model 35 / 39 / 41 at local (−500, +500); y differences −5..+34. Local → world: world = pivot + (lx·c + lz·s, 0, −lx·s + lz·c), c = cos ry, s = sin ry.
- The pairing sends one PS2 group to one PC model, so each run got only its first piece: a gap after every piece, which on curving mountain paths reads as segments pointing off the path. Tong Gate example: PS2 group 104 (bbox z 12..990, 9 instances) → S10#38 (z 7..493); group 105 (z 12..1,990) → S10#38 (4×); corner 106 (x −996..−1, z 3..994) → S10#35 (x −496..−1, z 3..494); 107 → S08#35; 121 → S10#40. Placement y = PS2 y and the terrain comes from the PS2 heights; the PS2 instance matrices have no tilt (all 1,427 Tong Gate and 2,002 Hu Lao instances) and the matrix yaw equals ry, so height and rotation are not the cause.
- Fix, `stage_layout.rail_chain`: for a single-member scenery group (no structure group), n = round(PS2 length / PC length) (2-8), stepped from the bounds the two boxes share to the far PS2 bounds; flat PS2 strips (height < 40) paired with a rail are left alone (shape mismatch: the Tong Gate fort plateau strips paired with S05#58, S03#53, S02#74, S03#75). Check on stock maps, predicted extra pieces that land within 30 units of a real PC placement: S10 224 hit / 76 miss, S08 78 / 54, S13 18 / 7, S17 135 / 91.
- The chain extras do not count toward the primary donor (otherwise Tong Gate's primary flips S05 → S08 and every G1M / texture index shifts). With that, rebuilding maps 23-27 changes only `S##-Opl2.bin` + `manifest.tsv`: Coll, ModelC/H/L/M/R, Model.g1t, Opl2w, converted.tsv and missing.tsv are byte-identical; Opl2 differs only by the added placements (none lost, model table counts only). Added: 159 / 47 / 32 / 208 / 188 placements on maps 24-28.
- Height (superseded by §24: the pieces now follow the PS2 run's own top line): the chain pieces took the pivot y plus the terrain rise from the pivot to the piece (bilinear on the map's SDF, `stage_layout.ground_sampler`); a rise steeper than 0.4 per unit of distance kept the pivot y. On stock (S10 / S17 / S08) the real second pieces sit at median |y − pivot y| 33-70 but within 15-18 of pivot y + terrain rise; the steep cap hit 2 of 494 stock pieces. No taller kit variant is picked for sloped runs (the PC sometimes uses one), and a piece on a slope stays level.
- `stage_cells.py build` then sets BurnedCell bits 1/2 for the new pieces (329 / 62 / 100 + `S26_2` / 362 / 485 cells, only set, never cleared; XZ only, so the y step does not change them); every other cell file is unchanged; `validate new` passes. md5 (with the y step and the §20.3 type fix): S24-Opl2 5ea79c42…, S25 e9098c48…, S26 3f76cc0d…, S27 526bf9db…, S28 1b823aa7…; BurnedCell S24 6953b796…, S25 ad0b4bd6…, S26 2329a429…, S26_2 21000e26…, S27 2f781588…, S28 0e4bf44f….

### 20.3 Ru Xu Kou bridges: converted decks typed as slide floors [med-high: inferred, not seen in game]

- The bridges are the orange strokes of the PS2 map art (`mm27.png`): S17#32 (a rope bridge, paired "confident") at (35,500 / 38,500, 5,760, 42,500) and (44,500, 5,660, 46,500), and the converted PS2 groups 4-7 / 0-3 / 120-123 (new models 97 / 98 / 100) at (15,000, 4,000, 37,500), (23,500, 4,000, 43,000), (29,500, 4,000, 43,000). 97 / 98 / 100 are bridges over a sunken road: terrain 5,700 at both ends, 4,001 in the cut, deck at local y 1,700 = world 5,700.
- S17#32 on S27: sec3 part transforms, sec4 records and Coll entries are byte-identical to stock S17#32; deck flush with the terrain at both ends (terrain − pivot y = +1 at local z ±1,500..2,000, ravine −1,450..−1,500 under the middle); cells under the deck NoEnter 0, SlopeCell 0, BurnedCell 0x06. No fault found there.
- 97 / 98 / 100: collision present (deck ny = +1 triangles, side and tunnel walls), BurnedCell 0x06 under every floor triangle, NoEnter 0 / SlopeCell 0; ModelC / COLK bounds equal; collision and mesh line up (side views). The installed `DW6 PC\mods\ps2` S27 files were the build's (md5-checked), so not a stale install.
- Cause: every collision part of 97 / 98 / 100 got type 37 (`ps2_props.pick_type`, global vote 0.72). Type flags (sec5 row, exe-checked): +0x14 ≠ 0 is the character collision (floor `FUN_004b1070` at 0x4b11ab, wall push `FUN_004b17c0` at 0x4b1bd8); +0x10 ≠ 0 the camera and segment casts (`FUN_004b24b0` only from `FUN_0041af70` ← `FUN_00414c70`, `FUN_00485de0` only from 0x41xxxx camera code, `FUN_00486070` from the camera and `FUN_004d9030`); **+0x30 is the floor's slide flag**: `FUN_004d91a0` (the object-floor query; 13 callers in 0x4e-0x53) takes the highest object floor from `FUN_004b1070` and returns `row + 0x30` as its flag, and for the terrain it returns `FUN_00482b00(...) != 0`, the SlopeCell walk/slide code. Type 37 = +0x10 0, +0x14 2, +0x30 1: the stock type of invisible collision-only walls (30 sec4 parts on the 23 stock maps, all C-only). Which `FUN_004d91a0` caller consumes the flag for characters was not traced (0x4fbbc0 is not character movement; 0x4e11c0 passes +0x3b / +0x1e8), so the effect is inferred from the data: on stock maps 7 / 8 / 10 / 13 / 17, floor triangles (ny ≥ 0.85) of the +0x30 = 1 types 43 / 38 / 104 / 37 lie > 300 above the terrain on 220 parts and none of them meets the terrain within 60 (roofs, wall tops), while the +0x30 = 0 types have 260+ such elevated floors that do meet it (decks and ramps: 204 125, 47 73, 67 29, 159 17, 57 8, …; S17#32's deck type is 47). +0x30 = 2 (types 212, 191) does occur on reachable decks, so the field reads as a code like the SlopeCell one, 1 = slide. Hence the decks of 97 / 98 / 100 most likely cannot be stood on and the player ends up on the road 1,700 below ("goes through").
- Fix, `ps2_props.NOSLIDE_C_ONLY`: a C-only converted part that is voted type 37 gets 115 instead (`type_how` `…>noslide`). 115 = 37 with +0x0c and +0x30 at 0, a stock C-only type (54 parts). It applies to C-only parts only: H + C parts keep the stock vote (type 103, +0x30 1, 259 stock parts). The converted H + C parts with 103 were checked: S25#139 and S28#102 / 103 have no floor above the terrain (wrong for S28#102: its straw-strip part is a 0-100 mound, §26.2); S28#113 / 115 (4 placements) are ramps from 4,700 up to a 6,200-6,280 top that stand on NoEnter 1 cells for most of their length, so they are not reachable either way. Rebuilding maps 23-27 changes only S27-Opl2 (sec4 records 126-128, 130-132, 135-137: type 37 → 115, nothing else) and S27 `converted.tsv`; `stage_cells.py build 26` leaves every cell file byte-identical; `validate new` passes.
- §9.2 stands: `FUN_00482d40` / `FUN_00482b00` index the cell with `FMUL 0.004; FISTP` under a control word OR 0xC00, which is truncation (= floor for x ≥ 0), not the ROUND Ghidra prints.
- Not proven in game. If the rope bridges S17#32 also fail, the cause there is something else: their data equal stock.

## 21. Ru Xu Kou's ships and rockslide: the PS2 Act table, and 72xx show / hide on PC (2026-12-20)

Task: Ru Xu Kou (PC map 27, scenario PC 57, Ling Tong) has none of its set pieces. The boats that take Gan Ning to the surprise attack and the rockslide are missing: `S27-Act.bin` is the empty form, so gimmick records 0-13 perform nothing. Static work only; nothing was run in game.

### 21.1 The PS2 Act table is data: stage file part 11 [high, read in the ELF]

This corrects §14.2 (3) and §17, which said the PS2 Act logic is not data and is likely per-map code. The search there looked for the PC record format; the PS2 format is different.

- **Loading.** The ELF stage loader 0x159800 dispatches the 13 parts of stage file 1032 + k through the jump table at 0x38e610. Index 11 → 0x1872d0 stores the part at [gp−0x7688], and 0x187010 relocates it.
- **Layout** (offsets in bytes from a1 unless noted):
  - word 0 = a1 / 4 (6 on every map, so a1 = 0x18);
  - at a1: u32 n (the Act count), then n × {u32 off, u32 cnt}: the Act's entry list;
  - an entry is 8 bytes {u32 object list (0 = none), u32 record};
  - an object list is a run of part-7 **group-header byte offsets**, ended by 0x80000000 or 0xFFFFFFFF;
  - a record is `{u8 group kind, u8 precondition, u16 n, n × {u16 fn, u16 a, u16 b}}`.
- **Perform** (`[570, r]` → PS2 action 570 at 0x2c1030; `[380, act]` → 0x2db5b0 → 0x184d30(act, bit, 0, arg)). For each object of each entry:
  - 0x185940 checks the precondition: table 0x373570 holds {mask, want} pairs, tested against obj+0x28;
  - 0x185500 then calls fn through the 32-entry handler table at 0x3734f0.
  - Handlers read: 0 show, 1 hide; 0x1a rock emitter start (0x18bdb0), 0x1b stop (0x18bd10); 0x18 / 0x19 and 0x1e / 0x1f the two moving-ship pairs (sail / reset).
  - An entry with no objects goes to the global switch 0x184e50 instead (precondition byte 0x0F-0x21).
- **Test** (condition 270): 0x2db590 → 0x1856a0.
- **Crosswalk to PC kinds** [med-high], from maps that have both:
  - PS2 map 14 Acts 0/1 hide / show kind-0x10 objects, and stock `S14-Act.bin` has `00480001 01480000`, the PC 0x48 72xx show / hide. So PS2 fn 0 / 1 = PC kind 0x48.
  - Map 0: PS2 kind 7 ↔ PC 0x40, 0x68 ↔ 0x41, 0x67 ↔ 0x42, 0x0e ↔ 0x49.
- **Tool.** `python -I stage_setpieces.py ps2act [K ...]` decodes and prints any map's table.

### 21.2 Ru Xu Kou's table (PS2 map 26) [high]

| Act | Objects (PS2 group, kind, PC position) | fn | Meaning |
|---|---|---|---|
| 0 / 1 | 1349, 0x8000000C rock emitter, (16,470, 5,585, 35,490) | 0x1b / 0x1a | stop / start rockslide site A |
| 2 / 3 | 1348, same kind, (26,475, 5,416, 39,497) | 0x1b / 0x1a | site B |
| 4 / 5 | 1347, same kind, (37,017, 5,248, 37,509) | 0x1b / 0x1a | site C |
| 6 / 7 | 1353, 0x8000000B moving docks ship, (52,500, 3,400, 67,500) | 0x19 / 0x18 (b 120) | reset / sail away |
| 8 / 9 | 1351, 0x1F static docks ship, same spot | 0 / 1 | show / hide |
| 10 / 11 | 1354, 0x8000001A moving landing ship, (48,100, 3,400, 12,500) | 0x1f / 0x1e (b 120) | reset / sail in |
| 12 / 13 | 1352, 0x20 static landing ship, (39,500, 3,400, 12,500) | 0 / 1 | show / hide |

Gimmick record k of `gimmickpac-27.bin` performs Act k. Scenario PC 57 uses them as follows:

- ev0: records 6, 10, 13;
- ev29 "set sail": 7, 9;
- ev31 "abandon": 6, 8;
- ev33 (timer 1 ≥ 0:45): 11;
- ev34 "surprise attack": 12;
- ev37 "rockslide": 1, 3, 5;
- ev40 (timer 2 ≥ 1:00, "the rockslide has been stopped"): 0, 2, 4.

**What the PS2 does:**

- **Rock emitter** (0x18bdb0, callback 0x18c110) [med-high on the motion, unknown on damage]:
  - It spawns an active boulder (model 119, about 280 units across) at the emitter: the first 850 units up, later ones 150 up.
  - The boulder gets velocity R(ry)·(0, 0, −7.5 + 5·rand) per frame, dust effect 0xf7 and looped sound 13. All three emitters have ry 0, so the push is PS2 −z = PC +z (south; the docks at z 67,500 are "south-east").
  - Each frame (0x18c270) the position moves by the horizontal velocity and y follows the ground. The velocity then gains 0.7 × a vector read from the ground query (sp+0xc0 / +0xc8; R5900 `ADDA.S` / `MADD.S` at 0x18c528-0x18c540) and is capped at 20 units per frame (0x18c554-0x18c584). That reads as a downhill pull along the ground normal's horizontal part [med-high: the vector's source call was not traced]. So a boulder rolls downhill after the push, and steepest descent is the right model for where boulders end up.
  - When a boulder stops, the next one follows 90 frames later, so the stream runs until fn 0x1b.
  - Whether a boulder hurts units was not settled: 0x18ae60, 0x18b820 and 0x173f00 were not read through.
  - On the PC terrain (built SDF):
    - Site A (emitter 189 above the ground) drops south-west (−x, +z) into the sunken road under converted bridge 97 at (15,000, 4,000, 37,500) (§20.3). The PS2 push points the same way.
    - Sites B and C drop north (−z) towards the Wei side. The push sends them south first: C uphill, B over a 40-unit rise with the sunken road 2,000 beyond it.
    - B is the uncertain one. A boulder faster than about 7 units per frame could clear the rise and fall into the road instead.
  - The ev37 pings `[290, 16, 34]`, `[290, 26, 37]`, `[290, 37, 38]` are 1,000-unit cells 0.5-2.5 km from the emitters on differing sides, so they mark the sites, not where the rocks land.
- **Ship arrival** (0x18e660): the moving copy starts 8,600 units out and slides in on a 0x158 = 344-frame timer (obj+0xc2; about 5.7 s). On PS2, Act 11 is therefore done about 45 s + 5.7 s after "set sail".
- The two `battle+0x6be38` bit writes of records 6, 9, 10 and 12 are read only on maps 0, 2, 3, 10, 12, 13 and 14 (0x48C282-0x48C75F; 0x56186a only snapshots them), so they do nothing on map 27.
- Map 27 (Jie Ting) has the same rock ops on 9 emitters (Acts 2-7, three per Act). Its Acts 8 / 9 swap two sets of 9 kind-0x19 objects. Both are built in §25. Tong Gate's table is summarised in §17 (PS2 arming).

### 21.3 PC: the stock 72xx show / hide gimmick (kind 0x48) [high on the code, untested in game]

- **Perform** (`FUN_004cf3c0`, jump table 0x4cf520, index 8 → 0x4cf4b0 → `FUN_004cb390`, b2 = instance, b3 = op):
  - b3 0 shows, only from state 0 (+0x160 = 0, drawn and collides; state → 1);
  - b3 1 hides, only from state 1 (+0x160 = 3; state → 0).
  - Neither the instance nor the op is bounds-checked.
- **Registration** (`FUN_004c34a0`): a placement with group 72xx goes into list[group % 100] at mgr+0x44, {object, state}, with no bounds check. If one instance has several objects, the last one wins. mgr+0x40 is the number of 72xx objects (`FUN_004c1150`, 0x4c1309 / 0x4c13cc).
- **Initial visibility** comes from the loader (0x493DCE): a type row +0x3C that is not 0 or 2 starts the object hidden. The state still starts at 0, so hiding an object that starts shown needs a show first.
- **Types.**
  - 190 (the converted ship model, S06 #114): +0x3C 0, so it starts drawn.
  - 206: +0x3C 1, so it starts hidden. 206 is stock S14 g7200, model 183, Han Zhong's rockslide pile. Stock scenarios 35 / 36 show it after event movie 188 with `[570, 0]`: stock gimmick sub-file 14 record 0 has byte 0 = 1, so Act 1 = `01480000`, b3 0 = show. That confirms the polarity used here. On stock, record k need not perform Act k.
  - Type rows are identical on every map (S14 vs S27: 250 / 250).
- There is no PC counterpart to the moving ships or the rolling boulders. That would be new DLL code (an object that moves along a path, or a projectile emitter).

### 21.4 What was built (`tools/stage/stage_setpieces.py`, hooked into `stage_layout.build` and `stage_logic.ACT_TABLES[26]`)

| Group | What | Source | Type | Collision |
|---|---|---|---|---|
| 7200 | docks ship | PS2 1351's existing placement (S06 #114 → model 78) | 190, drawn at load | yes (its own) |
| 7201 | landing ship | PS2 1352's existing placement, same model | 190 | yes |
| 7202 / 7203 / 7204 | boulders below rock sites A / B / C (PS2 1349 / 1348 / 1347) | PS2 boulder model 119, converted (`convert_map(extra=…)`), 10 copies merged into one H = L mesh | 206, hidden at load | none |

- **Boulder layout.** The copies are spread down the steepest-descent path from each emitter over the built SDF (`stage_layout.ground_sampler`, 100-unit steps, 2.6 km at most). They sit at 0-2,500 units along the path with ±110-320 units of side offset, scale 1.0-1.9, varied yaw and tilt, and 25 % of their height sunk into the ground. Paths:
  - A runs south-west (−x, +z) into the sunken road at (15,450, 37,040), ground 5,396 → 4,046;
  - B runs north (−z) to (26,640, 36,920), ground 5,417 → 4,825;
  - C runs north (−z) to (36,950, 34,910), ground 5,247 → 4,524.
- **Act table** (`S27-Act.bin`, 12 records `{id, 0x48, instance, op}`):
  - 0 / 2 / 4 hide 7202 / 7203 / 7204; 1 / 3 / 5 show them.
  - 6 shows 7200 and 8 shows it again; 9 hides it.
  - 10 shows 7201, 12 shows it again, 13 hides it.
  - Order matters at the start: ev0 runs records 6, 10, 13 in ascending order (`FUN_00541300` drains a 64-bit mask from the low bit), so each ship is primed to state 1 and the landing ship is then hidden.
  - **Acts 7 and 11 are left out.** A missing Act performs nothing and tests false, so `ps2_to_pc.fix_act_waits` still turns ev34's `[270, 0, 11, 1]` into `[0, 0, 33, 1]`. Do not add Act 11, and never as kind 0xFF: an unknown kind tests true, and ev34 would fire at the start.
- **Checks.**
  - `stage_setpieces.py validate 26 --dir …` (19 checks) passes: one placement and one part per instance 7200-7204, no other 64xx-77xx groups, types / rows / collision as in the table above, each placement on its PS2 group, and the Act records as designed.
  - `ps2_props validate 26` on the folder passes (13,496 checks). The H-inside-PS2-bbox check now skips `type_how` `setpiece` rows.
  - Against the previous build (byte-identical rebuild first):
    - `Coll`, `ModelC`, `ModelM`, `ModelR`, `Opl2w` and `missing.tsv` are unchanged;
    - `Opl2` keeps every model / sec3 / sec4 / sec5 record and adds 3 models, 3 sec3 and 3 sec4 records;
    - placements: the two ships' group changes −1 → 7200 / 7201, and the 3 rock placements are added;
    - `ModelH` / `ModelL` gain 3 G1Ms and `Model.g1t` gains 1 texture, all appended.
  - BurnedCell recomputed from the new folder is identical (md5 2f781588…): the boulders have no Coll.
  - `ps2_to_pc.py 56 --maps <folder>` gives the same `ps2_56_as_pc57.bin`: sha256 `e9ab8056…`, with ev34 still `[0, 0, 33, 1]`. PC 57 has no other condition 270. (Since the 620 → 30 fix, `scenario_port.md` §9.7.5, the file is md5 `13a38f33…`; ev34 is unchanged.)
- **Files** (`extracted/port/stage_maps/ps2_26/rxk_set_pieces/`; `ps2_26/` itself is not overwritten):

| File | md5 | Install as (`DW6 PC\mods\ps2\`) |
|---|---|---|
| S27-Opl2.bin | ab42994f1039383c16e61a016adfc6b6 | stage\obj\S27-Opl2.bin |
| S27-ModelH.bin | 77d8c5e22b1413bec16ad63aadc434a1 | stage\obj\S27-ModelH.bin |
| S27-ModelL.bin | 9fb2274747ca6f1ad6730652a428407f | stage\obj\S27-ModelL.bin |
| S27-Model.g1t | 80d86c9d990b979054ea371e06b37be4 | stage\obj\S27-Model.g1t |
| S27-Act.bin | dd24d14db105391dafad13aef4b8b48e | stage\action\S27-Act.bin |
| ps2_26\gimmickpac-27.bin (unchanged) | 4c06a425dafb22de765995de882ce12e | common\gimmickpac-27.bin (`install_new_maps.py --gimmicks=27`) |

  The other files in the folder equal the installed ones (ModelC 3391c897…, ModelM 810443…, ModelR cb582111…, Coll f701564b…, Opl2w 47417b63…). Without `gimmickpac-27.bin`, the DLL fills the records with 0xFF and none of this runs.

### 21.5 In game (expected, not tested)

- **Start.** The docks ship stands at the south-east docks as now. The landing ship at (39,500, 12,500) is hidden by ev0's records; before this change it stood there from the start.
- **"Gan Ning has set sail"** (ev29): the docks ship disappears at once (pop-out, no sailing).
- **45 s later, "surprise attack"** (ev34): the landing ship appears at the north landing (pop-in, no arrival). On PS2 it would arrive about 5.7 s later, after its slide-in.
- **"Abandoned their plan"** (ev31): the docks ship is shown again (a no-op if it never left).
- **Rockslide** (ev37): about 10 boulders appear on each of the three slopes (pop-in). They do not roll, make no sound or dust, have no collision and do no damage.
- **"The rockslide has been stopped"** (ev40, 60 s later): the boulders vanish.

### 21.6 Risks

- **Untested in game.** The 72xx path is stock (S14), but here it is fed by converted objects on a new map.
- **No motion.** The ships pop in and out, the boulders are static, and the PS2 rolling, damage and sound are not reproduced. Doing that needs DLL work (a path mover, or an emitter on a PC projectile).
- **Collision.**
  - The docks ship loses its collision once hidden (+0x160 = 3). The player escorts Gan Ning to that spot, so someone may be standing on it at ev29.
    - The deck is at y 3,550-4,680 (model bbox). The river floor under it is 3,300, and the footprint cells are NoEnter 1 (224 of 240), so a unit on the deck drops onto the river floor in no-enter cells.
    - The engine's handling of a unit inside NoEnter cells was not checked: it may push the unit out, or the unit may stick.
    - On PS2 the static ship is hidden at the same moment (Act 9), and a separate moving copy sails away.
  - The landing ship has no collision until ev34. Before this change it was solid from the start.
  - The boulders have no collision at all, so units walk through them.
- **72xx rules.** Adding any other 72xx placement to S27, or a second part on any of the five models, breaks the instance ↔ object mapping. `validate` checks for both.
- **Install the files together.**
  - The new `S27-Act.bin` with an old `S27-Opl2.bin` (no 72xx placements) runs 0x48 at ev0 against an empty 72xx list. Nothing bounds-checks the instance, so expect a crash or memory corruption. The four object files, the Act file and `gimmickpac-27.bin` must go in together, and come out together.
  - Without `gimmickpac-27.bin` (records 0xFF), no Act runs. ev0's hide never happens, so the landing ship is visible from the start; the docks ship never leaves; and the boulders never appear, because type 206 is hidden at load.
- **Promotion.** The files are in `rxk_set_pieces/`, not `ps2_26/`, and `install_new_maps.py` reads `ps2_26/`. There are two routes:
  - promote: back up `ps2_26/S27-{Opl2,ModelH,ModelL,Model.g1t,Act}` and copy the folder's files over them, then `install_new_maps.py --install --gimmicks=26,27`;
  - or copy the six files by hand to the paths in §21.4.
  - Once this branch is merged, `stage_logic.py build` (default 23-27) writes the new `S27-Act.bin` into `ps2_26/`. That file needs the matching `S27-Opl2.bin`, so run `stage_layout.py 26` together with it.

### 21.7 "I can't recall seeing the ships or boulders" (user test 2026-12-20): static trace and the Act log

The test is assumed to have run on the §21 set (`dw6overhaul.log.1`, 22:39-22:46, PC 57); the old log cannot confirm it, because with no 72xx placements the list pointer is null and `FUN_004cb390` returns quietly. `72xx[i/5]` lines in the next log settle it. Every record fired on time: 6 / 10 / 13 at 0:00, 7 / 9 at 3:00, 11 at 3:47, 12 at 3:48, 1 / 3 / 5 at 5:09, and 0 / 2 / 4 at 6:23. The 22:38:53 battle in the same log (`570 0`, `570 5`) was another battle, quit at once, and `log.2`'s 22:20 run is Tong Gate.

**Static trace: no fault found [med-high on each step; the whole is untested].**

1. **Record → Act** [high].
   - `[570, k]` → `FUN_00541230` (X-GIM1): byte 0 of the record → `FUN_004cf3c0`.
   - During battle setup the record is queued as bit k of +0x9A88 instead, and `FUN_00541300` (X-GIM2) drains it at load, lowest bit first.
   - This is the path Tong Gate's records take (Act 4 arms the floodgate at ev0; records 2 / 3 are the lock signals of §17.9), and the user has confirmed both work. So records do reach the Act table on the new maps.
2. **Act lookup** [high].
   - `FUN_004cf3c0` searches byte 0 of the {id, kind, b2, b3} records at [act+4], count [act+8] = file size / 4 (Z-ACT).
   - A kind ≥ 0x14 goes through the jump table at 0x4CF520, indexed by kind − 0x40. Index 8 is 0x4CF4B0, which calls `FUN_004cb390` with ecx = [0x75C4A0], eax = b2 (instance) and esi = b3 (op).
   - The installed `S27-Act.bin` (dd24d14d) decodes as §21.4 designed it.
3. **Registration** [high].
   - The loader makes one object per placement part: count = Σ part counts (`FUN_00493610`), array at stage +0x164E8, stride 0x280.
   - The loop that ends at 0x4C0CA2 calls `FUN_004c34a0(mgr, obj)` for every object.
   - The 0x48 branch (0x4C385C) is reached only after these screens: type not in 3-11, row +0x34 ≠ 6, row +0x58 not in {8, 0x0A-0x0F, 0x12-0x24, 0x29, 0x2A}. Types 190 and 206 pass all of them (rows: 190 = `0:4 10:2 14:2 1c:1 20:1 5c:1`, 206 = `0:4 10:2 14:2 24:3 3c:1 5c:1`).
   - +0xE4 / +0xE8 are the placement group / 100 and % 100 (0x493BC3).
   - `FUN_004c1150` counts the +0xE4 == 0x48 objects into mgr+0x40 (0x4C1309), and `FUN_004c2e40` allocates mgr+0x44 as 8 × count zeroed bytes (0x4C3041).
4. **Drawing** [high]. The quadtree walks test +0x160 < 2 on every part, every frame (0x489DD0, 0x48A050, 0x48A260). An object hidden at load (+0x160 = 3, loader 0x493DCE) is therefore drawn as soon as a show writes 0; no list built at load leaves it out. The collision tests (0x484270, 0x4857xx, 0x4B1161, …) accept 0 or 2.
5. **Part loader** (0x493750-0x493AB2) [high]:
   - A part needs only one of H / M / L / C. Without C, +0x14C = 0 and the object bbox is taken from the H model.
   - The one difference from stock S14 7200: every stock part of a +0x3C = 1 type has a C, and the rocks have none. In full, the 960-byte sec4 records of S14 part 240 and S27 part 138 differ only in the H / L / C indices. Nothing found makes the missing C matter for drawing.
   - Pack sizes are within stock: S27 has 409 H, 79 L and 199 textures, against the stock maxima of 616 H and 250 L (S16) and 1,508 textures (S05).
6. **Data** [high]. The installed boulder G1Ms have 660 vertices, 1 material and texture 198 of 199, with bboxes equal to the model table. The ships use model 78 (7,339 vertices). Placements, types and Act records are as in §21.4.

**What the test cannot separate.** The ship and boulder set pieces are all silent pop-ins, so "not seen" fits a runtime fault as well as not being there to see it:
- The docks ship is drawn from load until 3:00, whether or not any Act runs. It can only be missing for a data or drawing reason.
- The landing ship pops in at 3:48 at the far north landing.
- The boulders pop in at 5:09 at three spots and are gone 74 s later.

**DLL diagnostic** (`ps2maps.cpp` `ActDiag`, on the existing X-FGACT site; no new code site):
- It runs on maps 24-28 only. `dinput8.dll` built from this commit alone is a2e21fef…; merge it with the other branches before installing. `ActDiagInit` at X-FLOODINIT resets it each battle, and it is capped at 160 lines per battle.
- Each Act logs `ps2maps: map 27 Act k: …` with its record (kind, b2, b3) or "not in S27-Act - nothing performed" (Acts 7 and 11), plus player 1's x / z.
- For kind 0x48, the Act line also gives `FUN_004cb390`'s outcome from the list entry: `toggles`, `no-op (state)` or `instance >= count`. It then logs the whole 72xx list from before the Act runs, so each dump also shows what the previous Act did.
- Per entry: `72xx[i/n] obj … state s +160 v (drawn / not drawn) type t group 72/i at (x, y, z) player d, H/M/L/C …`.
  - d is player 1's horizontal distance to the object's origin.
  - H / M / L / C are the loaded model entries +0x140-0x14C; 0 means not bound (0x4937C8-0x49399D).
- Player position: `FUN_004e7700`'s path (actor +0x14, gate +0x2F8 == 0). **Unverified in game.** Sanity check: the first lines should sit at scenario 57's start position, with x / z inside the map (0-64,000 / 0-80,000). If they do not, ignore d.
- Reading the next log:
  - **5 entries, states and +160 flip as designed, d large** → the user was not near. Data and engine are fine.
  - **Flips as designed, d small, still not seen** → a drawing problem. Check that H / L are non-zero, then look at the LOD / band (`FUN_004948F0`) and the meshes.
  - **Count ≠ 5, list null, or "no object"** → registration.
  - **No Act lines on map 27** → the record path.
  - **+160 back at 3 between dumps with no hide** → something else writes +0x160.

**Where to look** (installed set, §22.6; −z is north on the minimap):

| What | When (PC 57) | World x / z (y) |
|---|---|---|
| docks ship | from the start until "Gan Ning has set sail" (ev29, about 3:00 in the test) | 51,218-53,759 / 65,200-69,800 (ry 180°), the south-east docks |
| landing ship | from "surprise attack" (ev34, ev29 + 45 s; 3:48 in the test) to the end | 37,200-41,800 / 11,241-13,782 (ry −90°), the north landing |
| boulders A | "rockslide" (ev37, 5:09 in the test) until "the rockslide has been stopped" (ev40, 60 s of timer 2; 6:23) | 16,149-16,982 / 34,721-35,802 (y 5,340-5,900), around the emitter at the south-east rim of deck 97 (§22.5) |
| boulders B | same | 26,004-27,181 / 36,780-39,718, a 2.9 km strip running north from (26,475, 39,497) |
| boulders C | same | 36,424-37,455 / 34,775-37,730, running north from (37,017, 37,509) |

ev37 pings the three sites on the minimap (`[290, 16, 34]`, `[290, 26, 37]`, `[290, 37, 38]`: 1,000-unit cells).

No data or code was changed for the set pieces, and nothing was rebuilt. Site A's cluster (§22.7) is unchanged. In the §22 build its boulders sit within about 800 × 1,100 of the emitter, at y 5,340-5,900, against a deck at 5,700, so some poke through the deck edge. That is cosmetic. To spread them down the slope again, `stage_setpieces.descent` would have to ignore the walkway-raised heights (§22.4).

## 22. Ru Xu Kou walkways, and slides on maps 24-28 (2026-12-20)

User test of the §20/§21 build on Ru Xu Kou (PC map 27): (1) characters slip under a bridge through gaps the deck does not cover and cannot get out; (2) the path under the bridges is buggy and cannot be ridden through; (3) a vertical mountain can be ridden up. Built, not installed, not tested in game. Outputs are in `extracted/port/stage_maps/collision_fix/` (§22.6). The S27 files are superseded by round 2 (§22.8); the other maps' SlopeCells stand.

### 22.1 Engine rules used (exe, read from the disassembly)

- **Ground query `FUN_004d91a0`** returns max(terrain, object floor). The slide flag comes from the SlopeCell code (`FUN_00482b00`) when the terrain wins, and from the type row's +0x30 when an object floor wins.
- **Object floor `FUN_004b1070` → `FUN_004b8420`.** A floor at height h is taken only if `h − 90 < unit y`: a unit more than 90 below a floor does not see it. For tri-mesh types (row +0x14 == 2) `FUN_004b8560` casts a vertical ray and returns the first front-facing triangle in strip order. It is one-sided by strip winding and needs a stored |n.y| > 0.
- **Wall push `FUN_004b17c0` → `FUN_004b9ee0` → `FUN_004b5e60`.** Only triangles with stored |n.y| < 0.0628 are walls. The test is 3D (the box includes y) and one-sided: a wall blocks only from the front of its stored plane. A face with n.y ≥ 0.0628 is a floor and never a wall, whatever its angle.
- **Stock check of the two points above.** On S08/S10/S17 the strip winding of flat triangles is up for 6,200-6,900 and down for 370-555, and the stored plane normals agree with the winding (all but 3-6). Stock maps have hundreds of wall triangles 150-1,000 above free ground over open passages (camp gate models 201/202, clearance about 705): a wall above the head does not block.
- **T-SLIDE** (`src/game/ps2maps.cpp`, §18.4): on maps 24-28 the 38° slide angle is 4.0 rad, so nothing slides by angle. The installed `S##-SlopeCell.bin` equalled NoEnter. The two together mean nothing slid anywhere on the terrain of the five maps, nor on any object face whose type has +0x30 = 0.

### 22.2 The three walkways

Models 97, 98 and 100 are decks at y 5,700 over a sunken road at 4,000, each with a tunnel: ceiling triangles (n.y −1) at 4,657 / 4,600 / 4,831, tunnel walls that face into the tunnel, and embankment faces with n.y 0.3-0.67 (48-73°).

- **Under 97 the PS2 has no ground.** Its vertices are sentinels (y = 0) and `sdf_compile.fill_sentinels` fills them harmonically. The fill gave a tunnel floor of 3,996-4,832 under a 4,657 ceiling (1,641 of 5,627 samples at 50-unit spacing had less than 450 clearance, some above the ceiling), and ditches 400-650 deep beside and under the deck.
- **Under 98 and 100** the road is genuine and flat at 4,000. No data fault was found there.

### 22.3 Causes

| # | Report | Cause | Confidence |
|---|---|---|---|
| 2 | cannot ride the path under the bridges | under 97, the filled terrain rises into the tunnel ceiling; the ground query takes max(terrain, floor), so the unit is lifted or blocked | high for 97; nothing found for 98/100 |
| 1 | slip under the bridge and stay stuck | the fill's ditches at the deck rims are more than 90 below the deck, so a unit that steps into one loses the deck floor and walks under it; the deck's side walls are one-sided and face outward, so they hold the unit in | medium-high |
| 3 | ride up a vertical mountain | (a) T-SLIDE with SlopeCell = NoEnter: no slide anywhere on maps 24-28; (b) the walkways' wall and embankment members were typed 115 by §20.3, so their 64-82° faces were plain floors | high |

### 22.4 Fixes

- **`ps2_props.py`: slide type by the PS2 member flag.** PS2 member flag 0x1000 is the slide flag (the PS2 ground query slides on it and on nothing else). On the shared maps, C-only parts with the flag carry +0x30 = 1 in 78 of 82 cases; without it, +0x30 = 0 in 26 of 26. The §20.3 rule (type 37 → 115 for every C-only tri-mesh part) now applies only to members without the flag. Deck members (flags 0x8084000) get 115; wall and embankment members (0x85000) keep 37. On S27 this changes six sec4 entries (127, 128, 131, 132, 136, 137) back to 37 and nothing else.
- **`sdf_compile.py`: walkway pass (`deck_terrain`, `DECK_FILL = (26,)`).** After the sentinel fill, for vertices the fill touched near a converted C-only tri-mesh model:
  - tunnel vertices (within 250 of a ceiling that has a floor above it) take the height of the nearest genuine tunnel vertex;
  - vertices under a floor (n.y ≥ 0.3) that are not tunnel, with all 8 neighbours under a floor or with no wall or steep face dropping 300 within 200, are raised to floor − 20 (never lowered);
  - the remaining filled vertices within 750 are relaxed (Laplace) between the two.
  - The pass is opt-in per map. A dry run on S24 and S26 raised 432 and 1,012 genuine vertices under ship decks and quays, which is wrong there; S25 and S28 have no such triangles.
- **`stage_cells.py`: `SLOPECELL_SLOP = True`, `SLOP_SHORE = 3`.** SlopeCell is NoEnter ∪ PS2 `slop` (the stock rule, §18.2), except within 3 cells of water (BurnedCell bit 3), where the cells stay free so the §18 bank exits keep working. `S26_2-SlopeCell` uses the dry and flooded water together. `build` takes `--out`, `--obj` and `--sdf`.
- A rule that added every free cell of 55° or more was tried and dropped: it cut the He Bei stairs off (942 cells), and with object-floor cells skipped it added 0-6 cells per map.
- `ground_paint.bake_low_detail` raised TypeError on `stats.update` (the `sdf_compile.py ps2 K` build with paint did not finish); fixed.
- No DLL change. T-SLIDE stays: slides now come from the cells and the type rows, as on the PS2.

### 22.5 Numbers

- **Layout with the flag rule on the old SDF:** every file md5-equal to the installed set (§21) except `S27-Opl2`, which differs in the six type words only.
- **Heightfield pass:** 241 deck triangles, 268 vertices raised (82 genuine), 180 tunnel vertices, 389 relaxed; largest raise 1,681, largest drop 1,120. 819 of 82,497 heights change, all within 750 of the three models' boxes. `check` ok, cover full, pits 0, walk pits 0, hscale and the SDFC cells unchanged. `stage27.g1t` is unchanged.
- **Tunnel under 97,** old → new: floor 3,996-4,832 → 4,001 on all 5,627 samples; clearance under 450 on 1,641 → 0. The 239 tunnel cells have SlopeCell 0, NoEnter 0, ground 4,000 ± 6.
- **Rim edges where a unit can step under a floor:** 497 → 46. The rest are at wall corners and at slope feet over walls (for example the south edge of 100, x 28,000-28,350).
- **Terrain above the top collision floor:** 163 → 289 samples, at most 596. These are embankment corners that the raised fill buries; most were buried before.
- **Final layout on the new SDF** differs from the above in `S27-ModelH`, `S27-ModelL`, `S27-Opl2` and `converted.tsv`:
  - rock site A's boulder model 101 (§21): the descent path used to run into the old ditch (end ground 4,046); the ditch is gone, so the path stays by the emitter (ground 5,519 → 5,477) and the 10 boulders sit within about 830 × 1,080 at the deck's south-east rim. Sites B and C are unchanged;
  - six rail-chain placements move by −38 to +20 in y.
  - `stage_setpieces.py validate 26` passes (19 checks); `ps2_props` validate: 13,496 checks, 0 failed.
- **Cells.** Only `S##-SlopeCell.bin` changes (and the unloaded `stageNN-Slope.celbin`); BurnedCell, NoEnter, SoukaArea and step are md5-equal.

| Map | slop cells added | dropped near water | bank exits: installed / plain slop / built |
|---|---|---|---|
| S24 | 1,811 | 1,009 | 94.0 / 53.4 / 94.0 % |
| S25 | 1,397 | 0 | no shoreline |
| S26 | 328 | 144 | 92.8 / 90.6 / 92.8 % |
| S27 | 2,855 | 135 | 65.2 / 62.6 / 65.2 % |
| S28 | 3,526 | 0 | 95.3 / 95.3 / 95.3 % |

- **Connectivity over non-slide free cells:** every base point is in the main region on all five maps (107, 147, 128, 118, 174). S27 has two small free islands enclosed by slop: 52 cells near (48798, 50682) and 36 near (46847, 39763).
- Stock maps flag 90-98 % of free cells of 38° or more. S27's slop flags about 50 %; the unflagged ones lie under object floors.
- **Steep terrain left walkable by the walkways.** Free, non-slide cells within 750 of the walkway triangles where the terrain is the top surface, at ≥ 45° / 55° / 65°: installed 286 / 91 / 2; built 37 / 13 / 3. The PS2 has no ground there, so `slop` cannot flag them. Most are road-edge cells at the foot of an embankment (half road, half slope); the steepest are (19375, 40125) 72°, (18625, 41375) 71° and (21625, 43625) 74°. They were not flagged: a slide cell there would narrow the sunken road.
- **Near-flat faces on the six slide parts.** Three triangles with n.y > 0.8 are the top floor where they lie: two on part 128 (model 97, 33-36°, from the deck edge x 19,000 down to 5,572 at z 39,000-40,400) and one flat sliver on part 136 (model 100, y 5,700, about 20 wide, x 27,812-28,000, z 43,382-44,500). The rest of the six parts is 37° or steeper. The PS2 slides on all of them.
- **Start positions.** The sec 1 records of scenarios 51 / 53 / 54 / 57 / 59 on maps 24 / 25 / 26 / 27 / 28: none in NoEnter, none in a slide cell, none on an island.
- **Shore band input.** The BurnedCell, SlopeCell, step and NoEnter files in `ps2_23`-`ps2_27` are md5-equal to the installed ones, so the band is derived from the water the game has.

### 22.6 Files

Sources are under `extracted/port/stage_maps/collision_fix/`; targets under `DW6 PC\mods\ps2\stage\`.

| Source | Target | md5 |
|---|---|---|
| `ps2_26/stage27.sdf` | `ground\stage27.sdf` | 4731c5717901901c11e28a4402789ede |
| `ps2_26/S27-Opl2.bin` | `obj\S27-Opl2.bin` | 64788f4837748a8e5ff445718e30ad13 |
| `ps2_26/S27-ModelH.bin` | `obj\S27-ModelH.bin` | 00c494b4674bbc22081af84ad4a91102 |
| `ps2_26/S27-ModelL.bin` | `obj\S27-ModelL.bin` | 00b6a1986ea7a0f803e63eee22fa6773 |
| `ps2_26/S27-SlopeCell.bin` | `cell\S27-SlopeCell.bin` | 41ee0d0c5738c2e939fc2c396ee81816 |
| `ps2_23/S24-SlopeCell.bin` | `cell\S24-SlopeCell.bin` | ac4363e4bfd6b0730cf98281f763447d |
| `ps2_24/S25-SlopeCell.bin` | `cell\S25-SlopeCell.bin` | f6a33c05a689258c64578e5520a8e3d4 |
| `ps2_25/S26-SlopeCell.bin` | `cell\S26-SlopeCell.bin` | 66e7404f3edbfc354f7108d3eb9bee5a |
| `ps2_25/S26_2-SlopeCell.bin` | `cell\S26_2-SlopeCell.bin` | 0cf9aed416d412f939a265e5e5503075 |
| `ps2_27/S28-SlopeCell.bin` | `cell\S28-SlopeCell.bin` | 739588b002a6394978869eb655da93bd |

- The S27 files are one set with the installed `S27-Model.g1t` (80d86c9d), `S27-Act.bin` (dd24d14d) and `gimmickpac-27.bin` (4c06a425), which do not change. The new `S27-Opl2` is built from the §21 inputs and keeps the set pieces.
- `ps2_26/` also holds the unchanged files of the build (Coll, ModelC/M/R, Opl2w, BurnedCell, step, the celbins), for comparison.
- Installed before this change: `stage27.sdf` 29cfc79d, `S27-Opl2` ab42994f, `S27-ModelH` 77d8c5e2, `S27-ModelL` 9fb22747, `S27-SlopeCell` e2e5c906, `S24` b0f0f061, `S25` a08bb342, `S26` 5490ab9e, `S26_2` 956ee782, `S28` fcd17682.
- **Install groups.** (A) the five S27 files, one set with the three unchanged §21 files. (B) the SlopeCells of S24, S25, S26 (+ `S26_2`) and S28: independent of A and of each other, each reverted by restoring that map's file.
- **How the files were built.** Through two scratch wrappers, not the plain commands: the SDF with the low-detail bake skipped (it does not read heights; `stage27.g1t` came out equal to the installed one), and the layout with its ground sampler pointed at the new SDF.
- **To rebuild with the committed tools** (from `tools/stage`; steps 1 and 2 write in place, so back up `extracted/port/stage/sdf/stage27.*` and `stage_maps/ps2_26/` first):
  1. `python sdf_compile.py ps2 26` → `extracted/port/stage/sdf/stage27.sdf`. The walkway pass reads `stage_maps/ps2_26/` (`S27-Opl2`, `S27-Coll`, `converted.tsv`). The folder as it stands gives the same 241 triangles as the final layout, so no layout pre-build is needed. This run includes the low-detail bake, whose fix was syntax-checked but not run.
  2. `python stage_layout.py 26 --out DIR` reads that SDF (`ground_sampler`). The set pieces of §21 are in the default build: the same command on the old SDF gave the installed files except the six type words.
  3. `python stage_cells.py build 26 --obj DIR --sdf …\stage27.sdf --out DIR`; for the other maps `python stage_cells.py build 23 24 25 27 --out DIR2`.

### 22.7 Not done, and risks

- **Not tested in game.** Everything above is from the data and the disassembly.
- **Site A boulders** (§21) now sit in a cluster at the south-east rim of deck 97 instead of running down the slope. This is a visible change to a set piece the user has seen working.
- **Tunnels 98 and 100:** no fault found in the data. If they still fail after 97 is fixed, the cause is not the terrain or the cells; note which tunnel and what happens (blocked at the mouth, lifted to the deck, pushed sideways).
- **37 steep terrain cells by the walkways stay walkable** (§22.5), 13 of them at 55° or more.
- **The two 33-36° faces and the flat sliver typed 37** (§22.5): a unit that steps on them slides, as on the PS2. If a deck edge now throws units off, it is one of these; the fix is to type that part 115 again.
- **46 rim edges remain** where a unit can still step under a floor, at wall corners.
- **Slides are now PS2-faithful on all five maps.** Slopes that were walkable since T-SLIDE slide again where the PS2 slid. The route checks pass on the cell grid, but a path that players used across a slop cell is closed. The two S27 islands are unreachable on foot.
- **The embankment faces of the walkways slide** (type 37). A unit that lands on one slides to its foot; whether that foot is always free ground was checked only by the rim metric.
- **Briefing files** (`S27-HeightMap`, BriefingGround) derive from the SDF and were not rebuilt; the change is 819 vertices.
- **The walkway pass is tuned on three models.** Other maps need a look before a map is added to `DECK_FILL`.

### 22.8 Round 2: level ground at the walkways (2026-12-21)

> Rolled back after the user test; see §22.9. The slide cells this round added under the decks block units on the decks (F1), and its wall test (`sim2.py`) is not the engine's (F4).

User test of the §22 build: Ru Xu Kou "works pretty well, but the areas under the bridges and cliffs are still a bit difficult to navigate / not flat". Cliff slides and the set pieces work. Built, not installed, not tested in game. Outputs are in `extracted/port/stage_maps/collision_fix2/ps2_26/`.

**Measured on the installed set** (scratch `sim2.py`: a flood from the road at 50-unit samples over max(terrain, object floor within 90), stopped by NoEnter, one-sided walls, slide cells and slide-typed faces; it walks only steps of 27° or less and records what bounds the region):

- **The three tunnels are level.** 4,001 from wall to wall; SlopeCell, NoEnter and step code 0 on all 239 tunnel cells; no wall or support inside the road volume. The tunnel walls stand at the edge of the level ground (98: z 42,560 and 43,416 on ground level from 42,500 to 43,500).
- **The ground outside the model was not.** §22.4's last step relaxed every filled vertex within 750 between the road (4,000) and the deck-flush vertices (5,680), so the fill tilted up to the walls:
  - 97 north-east mouth (x 18,250-20,250, z 40,000-42,250): humps of 4,140-4,360 on the road, 4,410 at the wall foot, a 50-100 sill across the road at z 41,750-42,250;
  - between 98 and 100, south side (x 25,250-26,250, z 41,500-42,250): up to 4,410; the same at 100's south-west and both north corners;
  - north-west of 98 (x 20,000-21,500, z 43,500-44,000): a 50° shoulder that starts at the road edge, in cells the PS2 does not flag.
- Edges of the walkable region that are a rise of 27-45° / over 45° onto fill-derived ground (no wall, no slide): 97 249 / 60, 98 37 / 67, 100 49 / 21.
- **Stock reference (S08, ramparts over a road at x 16,750-18,250, z 56,000-57,000, clearance 1,620):** ground level at 3,260-3,300 up to the wall foot (the vertex at the wall is 0-260 high in places), 4,980 one vertex further in, no SlopeCell or NoEnter code on the step cells. The collision walls alone keep units off the step.
- **The PS2 says where the level ground ends.** `slop` flags the cells around the models' embankments and wing walls although the PS2 has no ground there (for example the triangle x 25,000-26,000, z 41,500-42,500 follows 98's south-east wing wall). Unflagged cells are meant to be walked.
- **PS2 object heights check the fill.** Ten PS2 groups stand on fill-derived ground that this round changes (rails, the rockslide emitter, props; not on a deck). |ground − object y|, median: installed 166, round 2 60. Within 60: 2 → 6 of 10.

**Fixes**

- **`sdf_compile.deck_terrain`, `DECK_APRON = 3000`.** After the §22.4 steps, for the fill that touches a walkway (8-connected filled vertices within 3,000):
  - **apron** (not under the model, a slide-free cell at the vertex): harmonic between the genuine ground and the tunnel floor. The vertices under the model and the slope vertices are left out of the stencil. This gives level road up to the walls and level plateau above a slide band. Where the result is within 300 of a deck-flush neighbour (plateau beside a deck), that neighbour joins the boundary, so the ground meets the deck rim;
  - **skirt** (under the model, not solid, not tunnel: a wall or steep face stands in front): the height of the nearest vertex outside, capped 20 under the face. The step to the deck-flush fill moves one cell inside the wall;
  - **slope** (not under the model, all four cells slide cells): relaxed last against all neighbours: one slope across the slide band.
  - Counts: apron 577, slope 105, skirt 28, joined 56.
- **`stage_cells.deck_slide_cells`.** On `DECK_FILL` maps, free cells within 3 cells of the model with a filled vertex or a vertex under the model, whose steeper triangle is 45° or more, become slide cells. Cells with no filled vertex also need a relief of 250. The shore band stays out. 179 cells (97: 122, 98: 31, 100: 26), all with a face of the model over the cell centre. A unit on the deck is not affected: the object floor wins the ground query and its flag comes from the type row (§22.1). They stop a unit that gets under a face from climbing the step inside the model.
  - The same pass clears a PS2 slide cell that has a filled vertex and less than 45 of relief: 4 half cells at wing walls (19500, 39750), (25500, 41750), (25250, 42000), (25500, 44000) that the apron made level. A slide flag on level ground has no way down. The other fill-derived slide cells near the walkways slope 12° or more.
- **`stage_layout.surface_sampler`** (removed in §24, where the chain follows the PS2 run's line). The rail chain (§20.2) stepped its pieces by the terrain rise, and under a deck the terrain is fill. It now uses max(terrain, walkway floor). Deck rails sit −16 to +24 from the deck (installed −37 to +26).
- No change to the collision, the models' types, BurnedCell, NoEnter or step.

**Result** (same measure)

| | installed (§22) | round 2 |
|---|---|---|
| Rise 27-45° / over 45° onto fill-derived ground, 97 | 249 / 60 | 156 / 20 |
| same, 98 | 37 / 67 | 0 / 0 |
| same, 100 | 49 / 21 | 7 / 0 |
| Fill-derived, free, non-slide cells of 45° or more within 3 cells of a walkway, terrain on top | 30 | 0 outside the shore band (4 in it) |
| Terrain above the top collision floor (50-unit samples) | 289, max 596 | 94, max 323 |
| Tunnel: floor, clearance under 450 | 4,001, 0 | 4,001, 0 |
| Rim edges where a unit can step under a floor | 46 | 63 |

- 97's remaining 20 are all on the banks of the east road (x 20,000-21,000, z 36,000-38,500: shore band, 2,000 from the walkway). The 156 are mostly the deck rim against the plateau (rises of 25-50).
- The 17 new rim edges are at wall corners where the ground in front is now at road level instead of raised (97 north-east ramp end, 98 north-east and south-east corners). The ground behind them leads to slide cells or back out through the back of a one-sided wall.
- `stage27.sdf`: 586 of 82,497 heights differ from the installed file (x 10,750-31,750, z 31,250-47,500; largest raise 605, largest drop 1,152; 133 of them 1,500-3,000 from a walkway box, on the plateau above the slide bands). `hscale`, SDFC, layers and colours are equal; `stage27.g1t` is equal.
- Connectivity: all 118 base points in the main region; the same two islands as §22.5. `stage_setpieces.py validate 26` passes (19 checks); `ps2_props` validate 13,496 checks, 0 failed.
- **Site A boulders.** The slope they ran down in the 12-20 build was the old fill ramp into the tunnel under deck 97 (path end (15453, 37043), ground 4,046, under the deck). That ramp no longer exists, so the old path was not forced. On the new ground the default descent runs 2,600 south-east down the plateau, (16470, 35490) 5,584 → (17635, 33183) 5,201, with 10 boulders. Sites B and C are unchanged.
- Seven rail-chain pieces off the decks move by −190 to +242 in y. Two pieces and their two pivots near (19000, 44000) now sit about 135 into the ground: the PS2 pivots are at 5,505-5,509 and the apron there is 5,644 (the installed fill was 5,039, so the pivots floated 470).

**Files** (source under `extracted/port/stage_maps/collision_fix2/ps2_26/`, target under `DW6 PC\mods\ps2\stage\`)

| Source | Target | md5 | Replaces (§22.6) |
|---|---|---|---|
| `stage27.sdf` | `ground\stage27.sdf` | 89ee1684d3346222c7aca149b553020a | 4731c571 |
| `S27-Opl2.bin` | `obj\S27-Opl2.bin` | 920409f991475a2e6522048a4de170e7 | 64788f48 |
| `S27-ModelH.bin` | `obj\S27-ModelH.bin` | 1d02c91bfa642ae5be8d102681cdbc57 | 00c494b4 |
| `S27-ModelL.bin` | `obj\S27-ModelL.bin` | 45255eaf86a870ac524be78fe9f51a74 | 00b6a198 |
| `S27-SlopeCell.bin` | `cell\S27-SlopeCell.bin` | 011618dc06ca9fda6bed39a7a8af87cc | 41ee0d0c |

- One set. Every other file of the folder is md5-equal to `collision_fix/ps2_26/` (Coll f701564b, Model.g1t 80d86c9d, ModelC 3391c897, ModelM 81044325, ModelR cb582111, Opl2w 47417b63, BurnedCell 2f781588, step de350cae, NoEnter e2e5c906).
- `S27-Opl2` differs from 64788f48 in 15 placement heights (rails) and the bounds of model 101 (site A). An Opl2 post-process (item drops) must be re-applied on 920409f9.
- Built with the §22.6 scratch wrappers (low-detail bake skipped, layout sampler on the new SDF, walkway triangles read from `collision_fix/ps2_26/`: the same 241 as the default folder). The §22.6 commands rebuild it with the committed tools.

**Not done, and risks**

- **Not tested in game.**
- **The level plateau above the slide bands is a visible change** away from the road: north-west of 98 (x 18,250-21,500, z 43,250-45,250) the installed fill was one 44° ramp from 5,650 to 3,960; it is now level at 5,640 down to the PS2 slide band and one slope across the band. The same south of the 98-100 gap (x 24,250-28,500, z 40,250-41,750).
- **Genuine PS2 shoulders stay.** Cliff feet the PS2 does not flag (62 edges over 45° around 97, such as the east road's west bank at x 20,000-20,250) can be walked up one cell before the slide cells start, as on the PS2.
- **Wall-foot cells.** Where a wall cuts a cell with one deck-flush corner (97 north-east mouth, cell (18250, 41250)), the ground rises in the last 60 before the wall. The cell is now a slide cell.
- **Two triangles of 98's part 131 are neither wall nor floor for the engine** (n.y −0.10; north-east wing, (25168-25572, 43416-44500)). The PS2 slide cells in front of them are kept and the ground there still slopes. They were open in §22 as well (22 of its 46 rim edges).
- **Stock model 24** (type 152, tri-mesh collision, about 300 wide) stands on the road at 97's north-east mouth, (19500, 4000, 41500), from the PS2 placement. If units catch there, it is the prop, not the ground.
- **Briefing files** were not rebuilt (as §22.7).

### 22.9 Round 3: the engine's movement rules, and a movement diagnostic (2026-12-21)

User test of round 2 (§22.8): worse. "The bridge has like an invisible barrier I can't cross unless I jump with my horse over it. The area under the bridges is still difficult to walk on and requires me to jump with my horse or manoeuvre to the side." Round 2 was rolled back; round 1 (§22.6) is installed. This round reads the engine instead of building a third set blind. Result: the deck barrier is explained and removed from the tools; the under-bridge difficulty is only partly explained, so the DLL now logs what stops the player on map 27. Nothing here was tested in game.

**Engine rules** (exe addresses; "F" numbers are used below)

- **F1. A SlopeCell code is a 2D movement blocker, not only a slide flag.** The cell test of the move path, `FUN_004ad220`, calls `FUN_00482820` / `FUN_00482880`. They test the NoEnter code (cell struct `[0x75C440]` +0) and, when their third argument is 1, the SlopeCell code as well (`FUN_004832e0`, struct +8 / +0xC), with the same full / half-cell edge tests (`FUN_00483320`, `FUN_004837c0`). `FUN_004d8c90` passes 1 when the unit's action row (unit +0x15C → +0x14, 0x40-byte rows, index = word at unit +0x58) has neither 0x4000 nor 0x8000 (`0x4d8cb6: test dword [row], 0xC000`). The test has no height: it applies to a unit on an object floor above the cell too. The action rows were not read (the table is loaded data), so which actions carry 0x4000 / 0x8000 is not known statically; "jumping the horse gets across" fits a jump action carrying one. The diagnostic prints the row and the argument, which settles it.
  - This overturns §18.1 ("terrain stops a unit only by making it slide") and §22.8's tool comment ("a unit on the deck is not affected"). It also explains §18 better than the slide did: a slide cell at a bank is a wall for a walking horse.
- **F2. Stock data agrees.** On stock maps 1-22, among steep (relief over 195), NoEnter-free cells: under a walkable tri-mesh floor more than 300 above the cell centre, 39 of 11,613 carry a SlopeCell code (0.3%); in the open, 53,338 of 57,166 (93%). By floor cover (12 maps, 5 x 5 samples per cell): fully covered 0.0% (515 cells with the floor 60-300 up, 11,576 over 300); 51-99% covered 61%; 21-50% 73%; 1-20% 99.7%; none 96.0%. So stock never codes a cell wholly under a walkable floor and does code the edge cells. This fits F1 but does not prove it alone (a compiler that slopes the top surface gives the same picture); F1 rests on the code.
- **F3. Move resolve.** `FUN_004e0e80` (fastcall, ecx = unit) runs per frame per unit; it skips units with flag bit 28 (unit +0xE8) or an action row with byte +4 bit 0. `FUN_004d8dc0(unit, prev, cur, out, normal, &code)` runs, in order: object walls (`FUN_004d8c10` → `FUN_00484ef0` → `FUN_004b17c0`, only in cells with BurnedCell bit 2), the cell test (`FUN_004d8c90` → `FUN_004ad220`), ceilings (`FUN_004d8d00`, BurnedCell bit 6 → `FUN_004b12c0`; bit 6 is set nowhere on maps 24-28). On a hit the position is moved by (resolved − wanted).
- **F4. Object walls** (`FUN_004b5e60`). Only triangles with stored |n.y| < 0.0628. One-sided: the start must be in front of the stored plane. Each triangle acts as a **vertical rectangle**: the XZ segment between two of its vertices, over y from (triangle min y − 90) to (triangle max y − 10), tested against the unit's foot height. A wall whose top is less than 10 above the feet, or whose bottom is more than 90 above them, does not block. Type row +0x38 filters by unit class. §22.8's `sim2.py` tested the triangles at foot + 30 / 90 / 150, which is not this rule.
- **F5. Ground query** `FUN_004d91a0`. Object floors only in cells with BurnedCell bit 1. `FUN_004b1070` takes the highest floor over the cell's objects; `FUN_004b8420` accepts a floor only if (floor − 90) is below the unit's y; a tri-mesh (`FUN_004b8560`) returns the first up-facing triangle in strip order under a ray from the mesh top. Terrain wins only if strictly higher than the object floor. The slide flag is then the SlopeCell code (`FUN_00482b00`) on terrain, or type row +0x30 on an object floor. There is no step-height or climb test anywhere: ground steps of any height are followed.
- **F6. STEP codes** are footstep material only.

**Round 2's barrier.** Round 2's `deck_slide_cells` added 183 SlopeCell cells (x 11,500-30,750, z 34,000-44,000) on the steep fill under the decks: two diagonal lines along 97 and rows under 98 and 100. By F1 those are walls for anyone crossing on the deck. Round 1 has 87 slide-coded cells that touch a walkable floor, but only 2 are fully covered ((21750, 42000) and (21750, 42250), outside 98's west rail); the rest are edge strips, as on stock.

**Not explained.** With F1-F5 modelled exactly (scratch `eng.py`), the tunnels and their mouths are free of NoEnter, slide cells and wall rectangles in round 1 and in round 2, bar four near-level blocked cells at 98's west mouth in round 2 ((20500, 42000), (20750-21250, 42250)). No object floor beats the terrain in a tunnel. Candidates left: the stock model-24 props on the road at (19500, 41500) and (26500, 43500) (type 152, about 116 x 135, 150 high), round 1's fill humps (4,100-4,600 at the mouths and in the square at x 25,500-26,700, z 41,500-42,450) and the ramp strip up to 100 in front of 97's south-east wall, or something the horse does that this read missed. The cliffs were not looked at beyond F1 / F5: no cliff change is proposed.

**Tools** (`tools/stage/stage_cells.py`)

- `DECK_SLIDE_ADD = False`: `deck_slide_cells` no longer adds cells (its clearing of level PS2 slide cells stays).
- `FLOOR_COVER` / `floor_cover_clear()`: after the SlopeCell recipe, a NoEnter-free slide cell whose 5 x 5 samples all lie under a walkable floor triangle (type row +0x14 == 2, +0x30 != 1, n.y ≥ 0.8, 60 or more above the terrain) is cleared (F2). On round 1's files it clears the 2 cells above; on round 2's, 110; on maps 24, 25, 26 and 28, none.
- `sdf_compile.py` still builds round 2's level apron. It was not changed here: a rebuild gives round-2 ground with these cell rules, and the two rail runs near (19000, 44000) stay buried (§24).

**Files** (`extracted/port/stage_maps/`, neither installed)

| folder | what | md5s |
|---|---|---|
| `collision_fix3/ps2_26/` | round 1, with the installed item-patched Opl2, and SlopeCell with the 2 covered cells cleared. All else is round 1's. Changes nothing on the user's path; it exists so that the files match the tools. `stage_cells.py build 26 --obj` / `--sdf` on this folder reproduces its cell files. | Opl2 `c897dc7c`, SlopeCell = Slope.celbin `1a35dcfc`, sdf `4731c571`, ModelH `00c494b4`, ModelL `00b6a198` |
| `collision_fix3_candidate_r2ground/ps2_26/` | **candidate, do not install before the log.** Round 2's ground and objects (level road under the decks, item patch applied), round 1's SlopeCell with those 2 cells and 8 near-level cells (under 20°) cleared. No deck barrier by F1. Its rails predate `rail_rise` and the two runs near (19000, 44000) are buried. | Opl2 `2db30403`, SlopeCell = Slope.celbin `e1508a43`, sdf `89ee1684`, ModelH `1d02c91b`, ModelL `45255eaf` |

`stage_items.py check 26` and `stage_setpieces.py validate 26 --dir` pass on both.

**The diagnostic** (`src/game/ps2maps.cpp`, "Movement diagnostic", `InstallMoveDiag`; map 27 only)

Hooks `FUN_004e0e80` (move resolve), `FUN_004ad220` (cell test) and `FUN_004b17c0` (object walls), and calls `FUN_004b1070` itself for the floor above or below. It watches player 1, or the horse carrying them. At most 200 lines per battle, one per event per cell per 10 seconds:

```
ps2maps: map 27 move P|M <event> at (x, y, z) cell (cx, cz): wanted (x, z), from (x, z), N frames; ground G = object floor|terrain (was G0), slide flag F, ground kind KK; NoEnter abc/def/ghi SlopeCell abc/def/ghi (z+1 row first) Burned XX; action A row XXXXXXXX, slide cells block|do not block this action
ps2maps: map 27 move   floor object: type T (row +0x14 k, +0x30 s) at h
ps2maps: map 27 move   overhead: object floor type T (...) at h, d above the unit
ps2maps: map 27 move   wall object: type T (row +0x14, +0x30, +0x38), box x.. y.. z..
```

P = the player's unit, M = the mount. Events: `BLOCKED by an object wall`, `BLOCKED by a cell edge`, `PUSHED (no wall or cell answer)` (each after 6 frames of being pushed back in one cell), `SLIDE flag set`, `STEP in the ground` (over 60 in a frame), `UNDER an object floor` / `OUT from under the object floor` (a floor over 200 above the unit). The 3 x 3 code strings are the cells round the unit, z + 1 row first (south on the minimap), x − 1 first within a row. Hooked prologues are checked against the exe before installing; on a mismatch it logs `move diagnostic: exe mismatch, not installed`.

How to read it: `BLOCKED by a cell edge` with a SlopeCell digit and `slide cells block this action` confirms F1 in game. `BLOCKED by an object wall` names the prop or wall by type and box. `PUSHED` with neither means a rule this read missed. `STEP` lines give the humps.

**Test** (round 1 data as installed, with the new DLL; about five minutes, Free Mode, mounted unless said). On the minimap −z is up (north) and +x is right. The order does not matter: every line carries its position. Ride straight to the bridges, since slide and step lines on the way count against the 200.

1. The two wide bridges over the sunken road (98 the western one, 100 the eastern): ride the road under the western bridge, through the square between them, and under the eastern one, down the middle (z ≈ 43,000, x 20,500 → 32,000). Where the horse sticks, push against it for a second before going round.
2. The long diagonal bridge west of them (97, running up-left on the minimap): ride the tunnel under it from the end nearest the wide bridges ((19000, 41000)) to the far end ((12000, 35500)); once down the middle, then back along each wall. (Compass words elsewhere in §22.9 were not checked against the minimap; go by the coordinates.)
3. Ride over each of the three bridges on top, across the road below: 98 near x 23,500 and 100 near x 29,500 (z 41,500 ↔ 44,500), 97 near (15000, 37500).
4. One rope bridge further east ((38500, 42500) or (35500, 42500)), along its edge rather than its middle.
5. Ride into the rock on the road at the diagonal tunnel's near mouth ((19500, 41500)) and the rock in the square ((26500, 43500)).
6. Repeat step 1 on foot.

Send back every log line that starts `ps2maps: map 27 move` (and say so if `move log: 200 lines` appears), and say roughly where it felt worst.

**Risks**

- The diagnostic was built (no warnings) but not run. It is passive (it calls the originals unchanged) and guarded by SEH; the one active call is `FUN_004b1070` every 8 frames for the watched unit.
- If the mount is neither the unit with the player's parent link nor within 30 units of the player, the M lines are missing and only P lines appear.
- F1's action flags are unread; if walk and ride rows turn out to carry 0x4000 / 0x8000 the log will say `do not block this action` and F1 does not explain the barrier.

## 23. Pots, the crate and base items on maps 24-28 (2026-12-21)

User test, 2026-12-21: on every PS2 map, broken pots and crates give nothing, and captured bases give nothing. On the PS2, and on stock PC maps, pots and bases give health items and the one crate per map gives a saddle.

### 23.1 What a broken object drops

- The break handlers `FUN_0049D730` and its twin `FUN_0049DAE0` read the object's sec4 type (object +0x150) and that type's sec5 row +0x34, called "role" here.
- Roles 0xB-0xF break the object. Only roles 0xD, 0xE and 0xF spawn an item:

  | Role | Item |
  |---|---|
  | 13 | 0xD (the crate's item) |
  | 14 | 2 |
  | 15 | 5 |

- The item is spawned through `FUN_004FFA40(id, pos, f, f)`:
  - a stdcall with 4 arguments and `ret 0x10`;
  - it holds at most 100 items and returns NULL when full;
  - the position is first adjusted by `FUN_004EBA70` or `FUN_004EBC40`.
- Pickup is `FUN_004EB630`:

  | Item | Effect |
  |---|---|
  | 0 | +50 HP |
  | 1 | +100 HP |
  | 2 | +200 HP |
  | 3 | +400 HP (`0x74E0B0` = 400.0; corrected in §23.6) |
  | 4 | musou +1000 (full) |
  | 5 | full restore: health +1000, musou +1000 and the third gauge +1000 |
  | 0xC / 0xD | increment per-player profile counters (+0xC8 capped at 7, +0xCC capped at 4) |

  0xD is the saddle; the evidence is that stock crates give one.
- The sec5 type table (250 rows of 100 B) is the same on all maps. The item types come in pairs:

  | Type | Role | Drop | Used on |
  |---|---|---|---|
  | 46 | 13 | the crate item | story maps |
  | 140 | 14 | pot, item 2 | story maps |
  | 139 | 15 | pot, item 5 | story maps |
  | 45 | 11 | no item | Challenge HAVOC (S21) |
  | 138 | 12 | no item | Challenge HAVOC (S21) |

  Within each family the rows differ only in +0x34. The sec4 parts differ only in their H/L/C model indices and the type.
- **Stock rule**, from `stage_items.py stock`: PS2 part-7 group kinds 19, 20 and 21 (decimal) are the crate, the pot and the better pot. On maps 0-22, every one of the 201 PC placements on such a group has type 46, 140 or 139 respectively, with no exceptions. S21's 45 / 138 placements sit on PS2 groups of kind 2 / 3, so this rule does not touch them.

### 23.2 Cause (high confidence)

- On all five new maps, the converted pot and crate parts carry S21's no-item types, 138 and 45.
- The layout's vote (§7.3) picked S21's about 190 placements of each over the story maps' 1-11.
- Every one of these placements lies on a PS2 kind-19 group (the crate) or a kind-20 group (a pot). The new maps have no kind 21.

| Map | Crate | Pots | Sec4 parts (crate / pot) |
|---|---|---|---|
| S24 | 1 | 5 | 141 / 142 |
| S25 | 1 | 11 | 197 / 198 |
| S26 | 1 | 6 | 180 / 181 |
| S27 | 1 | 6 | 107 / 108 |
| S28 | 1 | 5 | 126 / 127 |

### 23.3 Fix: `tools/stage/stage_items.py`

- The tool sets each item part's sec4 type from the PS2 kind under its placements: 19 → 46, 20 → 140, 21 → 139. It changes the type dword at part +16 and nothing else.
- It refuses to write when:
  - a placement of an item part has no PS2 kind-19-21 group within 5 units;
  - the family does not match;
  - one part's placements want different types (that would need a part split);
  - the PS2 kind counts and the placement counts differ;
  - the file does not round-trip;
  - any byte outside the type dwords changed.
- It is idempotent: a second run gives no changes. It can be re-applied to any rebuilt Opl2.
- Usage: `python stage_items.py build` patches the installed files into `extracted/port/stage_maps/items_fix/ps2_KK/`.
- No other file changes. BurnedCell bit 4 keys on row +0x2C, and the floor hash on +0x10 / +0x14. Both are equal within each family, so `stage_cells` needs no rebuild.
- **Validation on the installed sets** with the patched Opl2 swapped in:
  - `ps2_props validate` (out_dir redirected): 0 failed checks on all five maps.
  - `stage_setpieces validate 26`: PASS (19 checks).
- **Re-apply after a layout rebuild** (`stage_layout.py`). The vote will pick 138 / 45 again, so run `python stage_items.py patch K NEW.bin OUT.bin`, or `check K FILE` to see whether a file needs it. Until the vote is taught the rule, this is a post-step.

### 23.4 Bases (cause not proven; leading hypothesis: the type-39 platform)

- **Base records:** state `[0x75C430]` + 0x65508 + camp * 0x2A4.
- **Item check, each camp tick** (`FUN_00526F20`, from the per-camp task `FUN_00528640`):
  - Conditions:
    - the type at +0xC4 is not 1 or 4;
    - the countdown at +0x1E4 is 0;
    - the owner at +0x1EC equals the player's force (`[0x75C434]+0x94`);
    - `0x71FED0[type]` is below 0x14. The table for types 0-7 is 2, 0x14, 1, 3, 0x14, 3, 2, 0.
  - When all hold, the tick calls `FUN_004EB3D0` with item `0x71FED0[type]` at the position in +0x1D4. The item's lifetime is +0x1E8 * 60, and the countdown is reset to +0x1E8.
  - The per-camp task is registered by `FUN_004293B0` only for a camp whose initial owner is not 3.
- **Capture** (`FUN_005277D0(camp, counts)`, cdecl) sets the owner and the durability (`0x74F380[type]`). It spawns nothing itself, so the item follows within a camp tick.
- **What is the same on our maps as on stock:**
  - camp types are normal (S24: 2,2,1,2,2,5,2,1,2);
  - scenario 51-63 owners are 0 / 1, never 3;
  - each base's main object is type 125 with group x05, +0xD0 = (0, 180, 0), placed at ground − 100.
- **The one difference found:** our maps also place a type-39 camp platform (bbox ±758, half-diagonal about 1072) with group x05. On stock, type-39 is always group −1.
  - In the camp manager `[0x75C49C]` it goes to the +0x44 list (role 0, §14.1), not to the main slot.
- **Where a base item lands** (`FUN_004EBC40`, used when `[0x75C4C8]` is 0 or `FUN_004EBA70` fails):
  - `FUN_004D22D0` walks the 0x1B4-byte records of `[0x75C4C4]` (a different manager; its filer was not traced). Per record it checks, in order:
    1. the list at +0x8C / +0x90;
    2. the list at +0x10C / +0x110;
    3. the list at +0x10 / +0x14;
    4. the object at +4.
    It returns the first live object (+0x160 < 2) whose xz bbox (+0xB0..+0xC8) contains the point.
  - The item then moves out to that bbox's half-diagonal from its centre. The point is the bbox centre plus (0, 180, 0), so the xz offset is 0, and it moves in a fixed default direction (`0x73BBC8`). Its height comes from `FUN_004D91A0`.
  - Stock: the main object (type 125, ±250) gives about 354 units, inside the camp.
  - Ours: if the type-39 platform is in one of the lists ahead of +4, the item lands about 1072 units out, past the ±758 platform. That is plausibly outside the camp wall, where a player standing in the base would not see it.
  - **Hypothesis, not proven:** whether the platform is filed in `[0x75C4C4]` was not traced.
  - **How the log confirms it:** compare the capture line's `item pos` with the next spawn line `via 0x526Fxx`. A distance of about 354 is stock-like; about 1072 is the platform.
  - **If it is the platform:** the data fix, stock parity, is group −1 on the type-39 placements, as a second post-step in `stage_items.py`. Before that, check why the layout gave them x05; nothing in these docs says why.
- On maps 24-28 only, the DLL now logs:
  - every item spawn, as `ps2maps: map M item ID at (x, y, z) ... from RET [via RET2] -> ITEM`;
  - every camp owner change, as `ps2maps: map M camp C captured: type, base item, owner a -> b, player force, countdown, interval, item pos - verdict`.
  - `FUN_005277D0(camp, counts)` (cdecl) is called only from the per-camp task `FUN_00528640`, every camp tick, and mostly returns early. So the hook compares owner +0x1EC before and after the call, and logs only a change.
- **Reading the log:**

  | Return address | Source |
  |---|---|
  | `0x49Dxxx` | a pot or crate (`FUN_0049D730` / `FUN_0049DAE0`) |
  | `0x4EB43C` via `0x526Fxx` | a base |
  | `0x431xxx` | an officer's drop |
  | `0x52Cxxx` | `FUN_0052C590` (not traced) |

  Up to 120 spawn lines and 60 camp lines per battle, counted separately.

### 23.5 Risks

- Not tested in game.
- A pot or crate whose broken position is off the ground spawns its item at the ground height from `FUN_004D91A0` after `FUN_004EBC40`. Some of our pots sit 130-160 units below the SDF, on slopes or floors. If an item is not visible, the log gives its position.
- The diagnostic hooks `FUN_004FFA40` and `FUN_005277D0` on every map. They call the original first and log only on maps 24-28.

### 23.6 Per-spot items: the PS2 has none; pots and bases already match it (2026-12-21)

User report after the §23.3 fix: bases give health; pots "are supposed to be different for each map and each spot" (50, 100, 200, 400, full restore), and bases too, without full restores. Checked against the PS2 program (`SLUS_217.74`, VAs below) and the PS2 data. Static only.

**Result: no file changes.** The PS2 and the PC run the same item logic, the installed data already carries the PS2 values, and the PS2 has no per-placement item anywhere. On these five maps every PS2 pot gives +200 and the crate a saddle; the bases give +100 / +200 / +400 by camp type, and +50 while contested.

**Item ids are the same on both versions** [high]. PS2 pickup `0x1AF2C0(…, unit, item)`, jump table of 20 cases at `0x3ACBE0`; PC `FUN_004EB630`, table `0x4EB960`:

| Item | PS2 | PC |
|---|---|---|
| 0 | +50 HP (`lui 0x4248`) | 50.0 (`0x7158C0`) |
| 1 | +100 | 100.0 (`0x7152D8`) |
| 2 | +200 | 200.0 (`0x715338`) |
| 3 | +400 (`lui 0x43C8`) | 400.0 (`0x74E0B0`) |
| 4 | musou +1000 | 1000.0 (`0x715888`) |
| 5 | HP +1000, musou +1000, third gauge +1000 | the same three calls |

Both multiply a health item by 1.25 when the unit has skill 10 (PS2 vtable +0xB4, `lui 0x3FA0`; PC +0xAC, `0x7248F0` = 1.25). §23.1 called item 3 "full health"; that was wrong and is corrected there.

**Pots and crates** [high].
- PS2 break handler `0x18A610(group, …, a2)`, called once, from `0x18A8B8`, with a2 = 0, for group kinds 2, 3, 0x13, 0x14 and 0x15. It reads the kind at group header +0x24 (the part-7 file field, top bit masked) and, when header +0x28 is not 0, calls the item spawn `0x1ABD00(item, group + 0x90, 6000)` with a constant:

  | Kind | Item |
  |---|---|
  | 0x13 (19) | 0xD, the saddle |
  | 0x14 (20) | 2, +200 HP |
  | 0x15 (21) | 5, full restore |

  This is the PC handler `FUN_0049D730` line for line (roles 13 / 14 / 15, §23.1). Neither reads anything else of the object, the placement or the scenario.
- `0x1ABD00` has 11 callers and is the only way to `0x1AFC70`, which creates the item object. The others are the camp tick (`0x2AD314`), officer drops by unit item type (`0x2D2E7C`, `0x2D3644`), item 6 (`0x28044C`), item 0x13 (`0x29F9F4`, `0x29FB54`, `0x29FCA8`, `0x29FE50`). `0x1AFC70` only swaps the model for items 0x12 / 0x13. The one other creator, `0x1AF0F0`, runs only when a state flag (0x40000) is set and spawns one stored {position, item} slot (manager +0x818 / +0x830). That slot is initialised to item 0x14, none (`0x1B74C4`, stored at `0x1B7594` / `0x1B7778`); what fills it later was not traced (inferred: a resumed battle). It is a single slot, not a per-pot table.
- The part-7 records hold no item field: across the 244 kind-19-21 groups of all 28 maps (one instance each), every header and instance byte outside the bboxes, the rotation and position, the running index (header +0x28, +0x2C) and the model / collision references is identical; the flags word differs only between crate and pot.
- So a PS2 pot varies only by its kind. On the 23 shared maps the PS2 has 136 kind-20 pots (+200) and 52 kind-21 pots (full restore), and the PC types 140 / 139 match all of them (§23.1). **Maps 24-28 have no kind 21:**

  | Map | Crate (saddle) | Pots (+200 each), PC x, z |
  |---|---|---|
  | S24 (Qu E Castle map) | (48289, 49736) | (51377, 37376), (29786, 40153), (49275, 30300), (24279, 18766), (54798, 9260) |
  | S25 (Ye Castle map) | (13793, 9260) | (9726, 51262), (51337, 54756), (52791, 12780), (15761, 36775), (35300, 35188), (34900, 23100), (38876, 12257), (54117, 12345), (52758, 53081), (9904, 51649), (11252, 22131) |
  | S26 Tong Gate | (42756, 35157) | (70763, 42679), (34297, 51735), (12267, 24770), (40270, 15742), (68687, 19782), (57483, 20521) |
  | S27 Ru Xu Kou | (11243, 36276) | (40225, 14764), (41238, 67250), (49283, 50774), (13264, 55240), (26714, 44244), (40779, 40741) |
  | S28 Jie Ting | (13661, 23795) | (14834, 35685), (15322, 47718), (56240, 62247), (58750, 39241), (55758, 12263) |

- `stage_items.py check` on the installed Opl2s (S24 e259705b, S25 2867b520, S26 3e5888b2, S27 c897dc7c, S28 a87143b3) and on the set-piece S28 (a05426c7): all "already fixed", 1 crate of type 46 and every pot of type 140.
- Not traced: what could clear group +0x28 at run time (in the files it is never 0), and the PC has no such gate. It can only decide whether a pot drops, not what.

**Bases** [high].
- PS2 camp tick `0x2AD1F0` is `FUN_00526F20` (§23.4): owner (+0x224) = the player's force, countdown 0, item = byte table `0x3AF240[type at +0x104]`, skipped when ≥ 0x14. The table is byte-identical to PC `0x71FED0`: 2, 0x14, 1, 3, 0x14, 3, 2, 0.
- Both versions then replace the item by 0 (+50) when any other force has units counted in the camp (PS2 `0x2AD2A8`, PC `0x526F99`). §23.4 did not list this.
- The type is area sec 3 byte 0 (PS2 loader `0x28E200`: 20 records of 3 bytes into camp +0x104 / +0x108 / +0x10C, called from `0x2AF8B8`; PC `FUN_00425C40`), and `area24-28.bin` installed are byte-identical to PS2 entries 60-64. So every base already gives the PS2 item:

  | Type | Item |
  |---|---|
  | 0, 6 | +200 |
  | 2 | +100 |
  | 3, 5 | +400 |
  | 7 | +50 |
  | 1, 4 (watchposts, gates) | none |

  | Map | +400 | +200 | +100 | None |
  |---|---|---|---|---|
  | S24 | 5 Qu E Castle | | 0 North Post, 1 Northeast Post, 3 Central Post, 4 West Post, 6 Qu E Castle Post, 8 South Post | 2, 7 (watchposts) |
  | S25 | 8 Cao Cao's Main Camp | 0 Ye Castle | 2 East Post, 3 Ye Castle Post, 4 Central Post, 5 West Post, 6 South Post | 1, 7 (watchposts), 9-11 (gates) |
  | S26 | 0 Cao Cao's Main Camp | 6 Alliance Main Camp | 1 North River Post, 3 Tong Gate North Post, 4 East River Post, 5 Tong Gate East Post | 2 (watchpost), 7, 8 (gates) |
  | S27 | 0 Wei Main Camp, 8 Wu Main Camp | | 1-7 (all posts) | |
  | S28 | 0 Wei Main Camp, 3 Jie Ting Central Camp, 11 Shu Main Camp | | 1, 2, 4-10 (all posts) | 12 Jie Ting Watchpost |

- **Log, 2026-12-21 03:00 (Tong Gate; the log's "map 26" is S26):** camp 6's point (20000, 8280, 51000) gave item 2 twice, 62 s apart; camps 5 and 3 gave item 1 on capture. All three agree with the table. The interval +0x1E8 was 60. The log has no `0x49Dxxx` line yet, so a pot break has not been seen in the log.

**What this leaves of the report.** Bases giving 50 / 100 / 200 / 400 and never a full restore: confirmed, and in place. Pots giving 50, 100 or 400: not in the PS2 program on any map. Pots giving a full restore: kind 21, on the 23 shared maps only. If a PS2 pot on one of these five maps is known to give something other than +200, the map and the spot would be the counter-example to chase; nothing in the disc data or the ELF points to one.

## 24. Rail runs follow the PS2 line (2026-12-21)

User report after §20.2: "a few Tong Gate rail pieces are still slightly off". Static work only; built, not installed, not tested in game. Outputs in `extracted/port/stage_maps/rails_fix/ps2_KK/` for S24, S25, S26 and S28.

S27 (Ru Xu Kou) is measured but has no output. After the user's test, its installed set is being rolled back from round 2 (§22.8) to round 1 + items (`stage27.sdf` 4731c571, `S27-Opl2` c897dc7c), and its walkway collision is being redone separately. The S27 rows below were measured on the round-2 set; the round-1 numbers are in §24.5. A later S27 build with this `stage_layout.py` gets the rail fix by itself, because the chain y no longer reads the SDF.

### 24.1 Measure: `tools/stage/rail_check.py`

- `python rail_check.py K [--opl F] [--manifest F] [--sdf F] [--list N]` reads the installed Opl2 and SDF by default and writes nothing.
- **Kit pieces and PS2 runs.** The kit pieces are the PC models that `rail_chain` chains on the map (S10#35-41, S08#35, S17#36-38 / #46, S11#33). Every placement of one is a piece. Every single-member PS2 group placed with one is a PS2 run.
- **Top lines.** Each mesh is reduced to the highest vertex per 50 units along the piece (straight, or the 45° diagonal "corner"). Bins that hold only post feet are dropped.
- **Per piece:**

  | Check | Flagged when |
  |---|---|
  | `off`: horizontal distance to the PS2 top line | > 60 |
  | `dy`: vertical difference to the PS2 top line | > 40 |
  | `float`: base line above the surface at the ends, beyond what the PS2 run floats there | > 40 |
  | `bury`: base line below the surface at the ends, beyond what the PS2 run is buried there | > 60 |
  | `bury_abs`: base line below the surface, whatever the PS2 does | > 60 |
  | `air`: base line above the surface at any top-line point, whatever the PS2 does (§24.8) | > 120 |

  The base line is the top minus 54. The surface is the SDF, raised to the walkway floors on S27.
- **Per map:** joints (two piece ends within 60) with a top step over 30 or over 60; the same for the PS2 runs' own run-to-run joints, which is what the PS2 itself shows; and PS2 top-line points with no PC piece within 60 (gaps).
- **XZ is clean everywhere.** No gaps, `off` ≤ 11, yaw equal to the PS2 on all five maps. The fault was y only.

### 24.2 Cause [high]

- The PS2 kit has sloped pieces. Top rise over a 1,000 run: 0 (models 104 / 14 / 79 …), 100 (121), 209 (107); the 1,383 diagonals rise 8, 83 or 211.
- The PC kit is the same in halves: S10#38 / #40 / S08#35 rise 0 / 50 / 100 per 490, and the diagonals S10#35 / #39 / #41 rise 1 / 51 / 101.
- So the second piece of a sloped run must sit one piece-rise higher. That is the PS2 run's own line, which matches the PS2 ground, because the map is built from the PS2 heights.
- §20.2 instead stepped piece i by the SDF rise between the pivot and the piece, capped at 0.4 per unit, and §22.8 raised that to the walkway floors. That is wrong wherever a run does not hug the ground at the piece's pivot:
  - a diagonal's second piece sits 707 away, over the downhill side of a bend;
  - a run along a fort wall or over a dip stays level on the PS2 while the ground falls away.
- Tong Gate examples: placements 529 and 527 (second pieces of the flat diagonals at (18000, 8822, 10000) and (20000, 8829, 10000)) were 280-290 below their run. The ground drops 250-280 under the 1st piece. 543 (the second piece of a 101-rise diagonal at (59000, 9296, 16000)) was 272 low.

### 24.3 Fix: `stage_layout.rail_rise`

- Chained piece i of n now sits at pivot y + R · i / n.
  - R is the PS2 run's top rise from the anchor end to the far end, along the chain: the highest vertex within 60 of each end (`RAIL_END`).
  - The vertices come from the PS2 part-3 model of the group's member (`ps2_model_verts`, PC axes).
- No ground sampling and no steep cap. `surface_sampler` is removed: nothing else used it. `ground_sampler` stays for `stage_setpieces`.
- XZ, yaw and the piece count are unchanged. No placement is added or removed.
- **Stock check.** The chain extras that `plan(k, holdout)` predicts on shared maps were compared with the real PC pieces within 30 at the same yaw:

  | Map | Hits | Median \|y error\| old / new | p90 old / new |
  |---|---|---|---|
  | S10 | 282 | 19.5 / 16.9 | 49 / 46 |
  | S08 | 140 | 28.0 / 23.0 | 64 / 51 |
  | S17 | 237 | 29.7 / 19.2 | 80 / 56 |
  | S13 | 63 | 28.0 / 29.8 | 71 / 76 |
  | S11 | 164 | 31.2 / 19.8 | 65 / 56 |

  The PC re-laid the runs on its own ground, so neither rule is exact there. The piece-rise rule is as good or better on four of the five maps.
- **Stock rebuilds.** `--identity` plans have no chain extras and are unchanged. `--holdout` / `--insample` outputs of maps 0-22 differ in the chain extras' y only. Checked on the S10 holdout, old against new tool: every other file is byte-equal, and the Opl2 differs in the y of 370 placements only. They are not shipped.

### 24.4 Result

Installed set → `rails_fix`. Counts are flagged pieces; joints are steps over 30 / over 60.

| Map | Pieces | dy | float | bury | bury_abs | Joints installed | Joints rails_fix | PS2 run-to-run joints |
|---|---|---|---|---|---|---|---|---|
| S24 Jiang Dong | 289 | 61 → 11 | 22 → 5 | 13 → 0 | 13 → 0 | 99 / 56 | 32 / 3 | 23 / 3 of 72 |
| S25 He Bei | 95 | 50 → 45 | 29 → 32 | 2 → 0 | 3 → 1 | 49 / 18 | 38 / 5 | 9 / 2 of 29 |
| S26 Tong Gate | 62 | 10 → 1 | 0 → 0 | 5 → 0 | 5 → 0 | 17 / 12 | 1 / 0 | 2 / 0 of 18 |
| S27 Ru Xu Kou (round 2, not shipped) | 386 | 111 → 27 | 17 → 0 | 24 → 0 | 28 → 6 | 157 / 82 | 49 / 10 | 39 / 5 of 104 |
| S28 Jie Ting | 332 | 121 → 20 | 39 → 15 | 20 → 0 | 23 → 2 | 193 / 83 | 44 / 3 | 19 / 2 of 105 |

- **Placements whose y changes** (each map's `rails_changed.tsv` lists placement, model, donor, x, z, ry, old and new y):

  | Map | Changed | \|Δ\| > 40 | Δ range |
  |---|---|---|---|
  | S24 | 118 | 48 | −245 .. +313 |
  | S25 | 47 | 8 | −39 .. +241 |
  | S26 | 22 | 7 | −38 .. +282 |
  | S27 (round 2, not shipped) | 182 | 67 | −85 .. +296 |
  | S28 | 183 | 70 | −277 .. +254 |

- **What is left on Tong Gate.** One piece (596, S10#39 on PS2 model 122) is 41 under the PS2 line at one point, and one run-to-run joint is 41 (519 / 543). The PS2 line of 122 is not straight (71, 76, 133, 133, 127, 154), so this is the kit's shape.

### 24.5 What the fix does not clear

- **Kit shape** (also on pivot pieces, which sit at the PS2 pivot):
  - S10#39 on the PS2 83-rise diagonals reads −41: S24 4, S26 1, S27 27, S28 4.
  - S17#38 on the 181-rise diagonals reads −50: S24 2, S25 10.
- **Slope variant mismatch** (the pairing vote). Flat PS2 runs (51 / 100 / 76, rise −12) got S17#37, which rises 47 per piece. Flat diagonals (53 / 102 / 78) got S17#36 (rise 46).
  - The runs read +48 and their inner joint steps ~53.
  - Flagged: S24 5, S25 35, S28 16. That is most of He Bei's remaining `dy` and `float`.
  - The flat variants exist in the same kit: S11#33 = S17#35 for straight, S11#31 for diagonal, with the same geometry and texture (S11 tex 29 is byte-equal to S17 tex 32). The vote saw them but splits by kit signature. For the flat diagonal key, S11#31 has 10 of 46 votes against S17#36's 17. For the flat straight key, the flat pieces S17#35 / S11#33 / S17#42 have 21 of 86 against S17#37's 14.
  - **Not done.** S11#31 is in none of the three maps, so the swap adds a model. On S28 it also leaves S17#37 unused. Either way ModelH / L / C, Coll, Model.g1t and the Opl2 sec3 / sec4 indices change. Do it after the Jie Ting set-piece build is merged.
- **Runs under the ground where the PS2 run is too.** Leave these as they are.
  - S27 run at (25500, 5316, 40000): 124-184 under; the raw PS2 ground gives 123-185.
  - S28 runs at (22000, 4208, 35000) and (40000, 5060, 67000): one end 381 / 191 under, equal to the raw PS2.
- **Runs over PS2 sentinel ground**, where the SDF is the compiler's fill:
  - S25 (36000, 6500, 36500): −261 .. +297 across the run;
  - S27 (41000, 4755, 41000): −44 .. +157;
  - the S27 pair at (19000, 44000) named in §22.8 (PS2 groups 191 / 192, two diagonal runs rising 83 each way from a common low pivot at 5,505 / 5,509). They are buried 5-107 and −80 .. +94 under the round-2 apron (level 5,620-5,650). Round 1 had 5,039-5,363 there, so on the rolled-back set these runs float over the fill instead.
  - Nothing else stands there on the PS2: no collision triangle and no other group. A rigid lift cannot fit a V-shaped pair of sloped runs onto level ground: lifting the pivots to the ground leaves the far ends 80-150 in the air.
  - The fix belongs in the ground: `sdf_compile.deck_terrain`'s apron should stay under the kit rails' base line on sentinel ground. That is a ground rebuild and is not done here.
- The other long fence and wall families (S17#97, S09#97, S10#107, S05#112, S07#143, S13#75 / S08#115, S11#3 / #8) are not checked by the joint and line measure. They are one PC piece per PS2 group, matched within 25 in length, placed at the PS2 pivot with the PS2 y and yaw, and this change does not touch them.

### 24.6 Files

Source under `extracted/port/stage_maps/rails_fix/`, target under `DW6 PC\mods\ps2\stage\`. Each file carries the §23 item types (`stage_items check`: already fixed).

| Source | Target | md5 | Replaces |
|---|---|---|---|
| `ps2_23/S24-Opl2.bin` | `obj\S24-Opl2.bin` | e259705b85b174e20e6da14d2d9d3419 | 1d6736f6 |
| `ps2_24/S25-Opl2.bin` | `obj\S25-Opl2.bin` | 2867b5206b889154f6401350aecb3056 | 1231c5cb |
| `ps2_25/S26-Opl2.bin` | `obj\S26-Opl2.bin` | 3e5888b2e047b0a8d258370232690d44 | 515afc1c |
| `ps2_27/S28-Opl2.bin` | `obj\S28-Opl2.bin` | a87143b3a184e955fac34ea9e0f762f3 | 9ba496b6 |

- **Only rail y changes.** Every byte that differs from the installed file is a placement y float of a kit-model placement (byte diff per map). Model table, other placements, sec3, sec4 (item types included) and sec5 are equal.
- **Baseline.** The unmodified tool reproduced every installed file before the change: Opl2 after `stage_items patch`; ModelH / M / L / C / R, Coll, Opl2w, Model.g1t, manifest and converted byte-equal.
  - S27 (checked, not shipped) needs the §22.6 / §22.8 inputs: the ground sampler on `collision_fix2/ps2_26/stage27.sdf` (the default `extracted/port/stage/sdf/stage27.sdf` is still the pre-§22 file, 29cfc79d) and the walkway triangles from `collision_fix/ps2_26`.
  - With the change, every non-Opl2 output is byte-equal to the installed set.
- **Cells.** `stage_cells.py build K --obj (the new set) --sdf (installed)` gives every installed cell file byte-equal (BurnedCell, SlopeCell, step, NoEnter, SoukaArea), on all five maps.
- **Validation.**
  - `ps2_props validate` (out_dir redirected to the new sets): 7,729 / 7,380 / 9,399 / 13,496 / 10,325 checks, 0 failed.
  - `stage_setpieces validate 26`: PASS (19 checks).
- **Install groups.** One file per map, independent of the others; reverting a map means restoring its old Opl2. No other file changes.
- **S28 and the Jie Ting set pieces.** Only the 183 placements in `ps2_27/rails_changed.tsv` change, each in y alone: S10#38 81, S10#35 39, S08#35 26, S10#41 14, S11#33 6, S17#36 6, S17#37 5, S10#39 4, S10#40 2.
  - A set-piece S28 built with this `stage_layout.py` gets them by itself.
  - Otherwise, set y = `y_new` on the placements that match donor, x, z and ry. 72 of the 183 keys also match another placement (pieces stacked at the same spot), but every placement sharing a key gets the same new y, so the match is safe.
- **To rebuild.** From `tools/stage`: `python stage_layout.py K --out DIR`, then `python stage_items.py patch K DIR/S##-Opl2.bin OUT`.
  - The chain y no longer reads the SDF.
  - S27's rockslide site A still does (`ground_sampler`), so S27 needs the §22.6 wrapper or a rebuilt `extracted/port/stage/sdf/stage27.sdf`.

### 24.7 Not done, and risks

- Not tested in game.
- On sloped runs the second piece moves by up to ±300. Where a player used to see a piece sunk into a slope or hanging in the air, it now continues the first piece. A piece that was hidden in the ground can now show: the PS2 run's own line is the reference, and where the PS2 run went through the ground, the piece does too (§24.5).
- Two §24.5 items are still open: the slope variant mismatch on S24 / S25 / S28, and the ground under the S27 (19000, 44000) pair.
- **S27 on the round-1 + items set** (`S27-Opl2` c897dc7c, `stage27.sdf` 4731c571, the set being reinstalled): 386 kit pieces; flagged `dy` 112, `float` 18, `bury` 23, `bury_abs` 25. Joints over 30 / over 60: 159 / 82. The worst pieces are the same chain extras as on round 2 (317, 424, 442, 301, 426, 339, at −289 to −334). Round 2 gave the same picture, where the rule cut `dy` to 27 and the joints to 49 / 10, so a rebuild of the redone S27 with this tool should give the same gain.

### 24.8 Tong Gate: rails floating at the floodgate are a ground fault (2026-12-21)

User, after installing `S26-Opl2` 3e5888b2: the rails "look pretty good" on Tong Gate, but "the only rails that were off the ground were right next to the floodgate, like two rails". Static work only; built, not installed, not tested in game.

**Which rails.** The floodgate is at (14,500, 15,500). The nearest kit pieces (2,935 away) are 525 (16,500, 12,500) and 531 (16,500, 18,500), the river-bank diagonals at its two ends. They are the ends of two bank runs: 524 / 525 and 528 / 529 south of the river, and 530-533 north of it. Every sample of 530 and 533 is 300-342 in the air. The others bridge a dip of 300-436.

**Cause [high]: PS2 sentinel vertices under the runs, filled by the harmonic fill (§8.6).**
- The runs follow the top edge of the river bank (8,750) around the corners where the river widens. On the PS2 grid the bank corner vertices are y = 0 sentinels: (16,500, 12,500), (17,500, 10,500), (16,500, 18,500), (17,000, 19,000), (17,500, 19,500).
- `fill_sentinels` puts them at 8,380-8,520, between the bank top and the 8,000 bed. So the ground under the middle of each piece drops 300-430 below the run.
- The PS2 run stands where the PC piece stands (`off` ≤ 6, y equal), so `rail_check`'s `float` (which subtracts what the PS2 run floats over the same SDF) read 0. The new `air` measure below sees it.
- Not the cause: `rail_rise` (the y equal the PS2 line), the floodgate (its frame ends at x 15,520), the §16.8 carve (no vertex there is carved) and a missing prop (no other placement has a vertex under those pieces).
- The same fault is under the runs at (20,000-20,500, 10,000-10,500), (26,500, 11,500) and the east fort (58,000-63,000, 14,000-18,000).

**Stock evidence.** On maps 10, 11 and 17 the PC ground at the 118 PS2 sentinels within 130 of the PC's own kit pieces:

| Rule | median \|PC − rule\| | mean | p90 |
|---|---|---|---|
| harmonic fill (ours) | 190 | 206 | 357 |
| highest genuine 8-neighbour | 66 | 102 | 160 |
| min(highest genuine 8-neighbour, base line − 20) | 13 | 21 | 43 |

Stock kit pieces over sentinels have `air` median 78-104 and p90 115-146.

**Fix (`sdf_compile`, `RAIL_PIN = (25,)`, Tong Gate only):**
- `rail_pins`: a sentinel within 130 of a PS2 kit-run top line (`rail_check.ps2_runs`) gets min(highest genuine 8-neighbour, base line − 20). It is held fixed through the fill and `_breach`; the rest of the component relaxes against it. 14 vertices are pinned; 11 others move with the relax.
- `rail_lift`: the 2× bilinear upsample still averages a pinned corner with the bank foot. So each PC vertex within 130 of the run whose stencil holds a pin is raised (never lowered) to the same rule: 22 vertices.
- `rail_diagonals`: where a run crosses cells corner to corner, the cell takes the diagonal along the run: 36 cells, all walk code 0 / 1. The engine's mesh and ground follow each cell's diagonal (`FUN_004add30`). On the default split, the four +x +z diagonal runs dip 150-240 at every cell centre.
- `rail_check`: the sampler now uses each cell's triangle pair, not bilinear. A new flag `air` (> 120) is the base line above the surface at any top-line point, whatever the PS2 does.

**Result** (`rail_check 25`, installed Opl2 3e5888b2):

| Ground | air > 120 | Worst air | dy | bury / bury_abs | Joints > 30 / > 60 |
|---|---|---|---|---|---|
| installed `stage26.sdf` 09b1037c | 21 | 429 (524), 428 (525) | 1 (596) | 0 / 0 | 1 / 0 |
| `rails_fix2` | 1 (545, 138: a 101-rise diagonal on a slope, no sentinel, as the PS2) | 138 | 1 (596) | 0 / 0 | 1 / 0 |

Per piece (air before → after): floodgate banks 524 429 → 61, 525 428 → 68, 528 346 → 71, 529 342 → 75, 530 322 → 67, 531 304 → 47, 532 321 → 85, 533 342 → 90; (20,000, 10,000) 526 / 527 379 / 352 → 82 / 85; (26,500, 11,500) 595 / 596 236 / 224 → 65 / 53; east fort 520-523, 542, 543, 548, 549 180-315 → 28-94. No piece end is more than 25 under the ground (`bury_abs`).

**No placement moves.** `S26-Opl2` stays 3e5888b2; only the ground changes.

**What changes in `stage26.sdf`** (`rails_fix2/ps2_25/sdf_changed.tsv`):
- SDFV heights at 175 PC vertices, −79 .. +412. All are within two PC vertices of a pin:
  - floodgate banks (16,250-18,250, 10,250-12,750 and 17,750-19,750): 69;
  - (20,250-20,750, 10,250-11,250): 15;
  - (26,250-26,750, 11,250-11,750): 9;
  - east fort (58,250-63,250, 14,250-18,250): 82.
- 36 SDFC diagonals and 370 normals change.
- The SDFI strips grow, because the runs of equal diagonal split (3,434,190 → 3,437,038 bytes).
- Layers, SDFL, SDFB, SDFM and rgba are equal. `sdf.check`: ok, full cover.

**Checks.**
- **Baseline.** The HEAD tool reproduces the installed `stage26.sdf` (09b1037c), `stage26.g1t` and `stage26low.g1t`. With the change, He Bei's `stage25.sdf` is byte-equal to the installed file (309f7318); other maps never enter the new code.
- **Dependent files rebuilt and compared with the installed set** (scratch wrapper, out dirs redirected):
  - Equal: water (`Opl2w`, `ModelR`, `FloodRise`), cells (`BurnedCell`, `_2-BurnedCell`, `SlopeCell`, `_2-SlopeCell`, `step`, `step2`, `NoEnter`, `SoukaArea`) and the ground g1t pair. The minimap reads no heights.
  - Different: `BriefingGround.bin` and `HeightMap.bin` (42 HIMP bytes ±1, through the global height-offset fit). The installed briefing set validates against the new SDF (r(HIMP, SDF) 0.9999), so it is not rebuilt.
  - Tong Gate has no set pieces, so the Opl2 does not read the SDF.
- **Validates.**
  - `ps2_props validate 25` (out_dir: the installed obj set): 9,399 checks, 0 failed.
  - Props over the changed ground (installed Opl2 + ModelH, H vertices against the old and the new ground): no cell newly hovers. Newly under the ground:
    - the kit pieces' post feet (17-48 of 190 vertices each);
    - S03#112 (model 81, no Coll, on the bed at the bank foot, (17,500, 8,030, 19,000)): 51 → 78 of 96 vertices, deepest 103 → 222. It sinks further into the raised bank corner;
    - the S01#185 tower at the east fort (61,000, 9,109, 17,000): its foot goes 156 → 202 deep;
    - S06#105 at (16,500, 19,000) and S15#146 at (16,500, 12,000): deepest 51 → 55 and 47 → 48.
    `stage_wet props 25` (0) cannot see this change: it tests only cells over carved vertices.
  - Hole scan: 1 pit, 0 on walkable cells, as before. The largest SDFI list per level is unchanged (level 0 / 1 strip 2,454).
- **Slopes.** 60 changed cells are newly 38° or more (the bank corners, 38-53°), 31 of them NoEnter-free with SlopeCell 0. They do not slide: T-SLIDE sets the angle term to 4.0 rad on maps 24-28 (§22), and the engine has no step test (§18.1). No changed vertex in a river core cell rises above the dry water (7,780). 8 flood-fill cells now have a corner above the flooded level 8,100; the water files are unchanged, so the bank shows through the flood there.

**Files.** Source `extracted/port/stage_maps/rails_fix2/ps2_25/stage26.sdf` → `DW6 PC\mods\ps2\stage\ground\stage26.sdf`, md5 d12b8e7b35e0f11ded2d40efb7792973, replaces 09b1037c. One file, independent of everything else; restoring 09b1037c reverts it.
- `extracted/port/stage/sdf/stage26.sdf` and `stage_maps/ps2_25/stage26.sdf` are still 09b1037c. `stage_cells`, `briefing` and `stage_logic files 25` read or copy them by default, so copy the new file there before any default rebuild, or that rebuild reverts the fix. `sdf_compile.py ps2 25` writes the new file there itself.

**Open.**
- Not tested in game. Look at the two bank corners beside the floodgate and the east fort rails.
- The other new maps have the same fault: sentinels under kit runs S24 55, S25 23, S27 77, S28 69. `rail_check` `air` > 120 (installed sets): S24 88, S25 31, S27 73, S28 113, not all of them over sentinels. Add the map to `RAIL_PIN` and rebuild that map's SDF; S27 also has the `DECK_FILL` pass. S28: done in §26.1 (`RAIL_PIN = (25, 27)`, with `RAIL_PIN_CHAIN` and `RAIL_CROSS`), built, not installed.

## 25. Jie Ting's rockslides and cavalry blockade; Jiang Dong and He Bei (2026-12-21)

Task: build the PS2 set pieces of Jie Ting (PS2 map 27 → PC map 28, `S28-*`) the way §21 built Ru Xu Kou's. Also check whether Jiang Dong (PS2 23 → S24) and He Bei (PS2 24 → S25) have any. Static work only; nothing was run in game. Built, not installed.

### 25.1 The PS2 data [high]

`stage_setpieces.py ps2act 27` (part 11, §21.1):

| Act | PS2 entries | Meaning |
|---|---|---|
| 0 / 1 | no objects, precondition 0x12 / 0x11 (global switch 0x184e50, not read) | the summit fire: 0 = put out, 1 = start |
| 2 / 3 | groups 1397, 1400, 1401 (kind 0x8000000C, boulder template model 129), fn 0x1b / 0x1a | stop / start rockslide site 1, around (64.5-66.6k, 32.9-34.5k) |
| 4 / 5 | groups 1395, 1396, 1402, same | site 2, around (63.5-63.8k, 39.6-41.5k) |
| 6 / 7 | groups 1394, 1398, 1399, same | site 3, around (62.8k, 44.6-46.5k) |
| 8 | fn 0 show set A (groups 1318-1326, kind 0x19, members 125 / 126 / 127); fn 1 hide set B (groups 1461-1469, kind 0x19, member 138) | the open line |
| 9 | fn 1 hide A; fn 0 show B | the cavalry blockade |

- **Sets A and B** are two versions of the same nine 2,000-unit tiles (ry −90°), at (38-46k, 32-40k). Each tile carries a fence along its diagonal, so the nine tiles form two parallel lines about 12 km long, running north-west to south-east.
  - A: member 125 is a fence at most 109 units high, 126 is a short strip, 127 is ground decals (no collision).
  - B: member 138 is a fence up to 295 units high on the same line, with collision.
- **The scenarios.** Gimmick record k of `gimmickpac-28.bin` performs Act k, with no battle-bit edits. Neither scenario has a condition 270 (Act done).

  | Scenario | Story | Events |
  |---|---|---|
  | PS2 57 → PC 58 | Zhang He (Wei side) | ev0: 8. ev23 (fire, `[340, 0, 1, 20]`, `[330, 0, 2]`): 1. ev25 "The fire on the summit has been extinguished!": 0. ev39 "Sima Yi has triggered a rockslide!": 3, 5, 7. The rockslide is never stopped. |
  | PS2 58 → PC 59 | Ma Chao (Shu side) | ev0: 0, 2, 4, 6, 8. ev18 "Now! Set fire to the mountain!": 1. ev20 "The fire on the summit has been extinguished!": 0. ev25 "The Wei Forces have set up a cavalry blockade!": 9. ev36 "The Wei Forces have triggered a rockslide!": 3, 5, 7. ev37 "The rockslide has been stopped!": 2, 4, 6. |

- **Before this change.** `S28-Act.bin` was the empty form, and `gimmickpac-28.bin` was not installed. Both sets were placed as ordinary solid props (models 102 and 103) for the whole battle, one on top of the other. So the tall blockade stood from the start in both stories. The emitters are template groups, which `plan()` skips, so no boulders were placed.

### 25.2 Why kind 0x48 alone cannot do it, and the stock 77xx switch [high on the code, untested in game]

- **One record per Act.** `FUN_004cf3c0` performs the first record whose byte 0 is the Act id, and nothing more (0x4CF3D7-0x4CF3EE). A 0x48 record toggles one 72xx instance, and an instance is one object: the last part registered wins (§21.3). So:
  - Acts 3 / 5 / 7 (three emitters each) need one mesh per Act;
  - Acts 8 / 9 (show one set and hide another, over 9 placements with 3 parts, and 9 with 1) cannot be 0x48.
- **Kind 0x4D (77xx), the stock variant switch.**
  - Count: `FUN_004c1150` counts every object with group / 100 == 0x4D into mgr+0x88, with no other test.
  - Allocation: `FUN_004c2e40` allocates mgr+0x90 as 12 × count bytes.
  - Registration: `FUN_004c34a0` appends {object, state 0, tag} at mgr+0x8C, but only after its screens. The screens are the same as for 0x48: type not 3-11, row +0x34 ≠ 6, and row +0x58 not in {8, 0x0A-0x0F, 0x12-0x24, 0x29, 0x2A}.
  - Perform: `FUN_004cb670(mgr, b2, b3)` gives every entry whose object +0xE8 (group % 100) == b2 and whose state is 0 the state 1 and the tag b3. It reads each entry's object with no null check, so **every 77xx part must pass the screens**, or the entry stays null and the perform crashes.
  - Update: the tail of `FUN_004c3c80`, every frame, unconditional. Each state-1 entry gets +0x160 = 0 (drawn and collides) if its type row +0x60 == tag + 1, else 3 (hidden, no collision), and then state 2. So it is **one-shot**.
  - Instances hold any number of objects.
- **Stock use.** Maps S02, S03, S05, S09, S10, S11, S12, S14 and S15 put groups 7700 / 7701 on models whose parts come in type families: 213-217, 218-222 and 223-227.
  - Within a family the rows differ only in +0x60 (1-4) and +0x3C: 0 for +0x60 = 1 (drawn at load), 1 for the others (hidden at load).
  - Their Act records are one 0x4D (instance, tag) per instance, for example S02 `024d0001 034d0002`.
- **Other kinds ruled out** (read in the exe):
  - 0x45 (`FUN_004cb100`) ignores b2. It drives one state machine at mgr+0x10 (Chi Bi).
  - 0x46 (`FUN_004cabe0`) is Chi Bi's fleet.
  - 0x44 (`FUN_004cb4d0`; per-instance state at mgr+0x64) is used on S05, S07 and S13 by 68xx groups of ordinary objects: walls, ships, scenery. PS2 maps 5, 7 and 13 have global Acts 0 / 1 with the same preconditions 0x12 / 0x11 as Jie Ting's, where PC has `00440001 01440000`. So 0x44 is very likely the fire gimmick, a lead for Jie Ting's summit fire (§25.5).

### 25.3 What was built (`tools/stage/stage_setpieces.py` `SETPIECES[27]`, `stage_logic.ACT_TABLES[27]`)

| Group | What | Type | Load state | Collision |
|---|---|---|---|---|
| 7200 | boulders of site 1 (emitters 1400 / 1397 / 1401), one mesh, placed on 1400 (ry 0) | 206 | hidden | none |
| 7201 | site 2 (1402 / 1395 / 1396), placed on 1402 (ry 0) | 206 | hidden | none |
| 7202 | site 3 (1394 / 1398 / 1399), placed on 1394 (ry 0) | 206 | hidden | none |
| 7700 | set A, the 9 placements of model 102 (3 parts each, types 103 / 103 / 66 as before) | unchanged (+0x60 0) | drawn | as before |
| 7700 | set B, the 9 placements of model 103 (1 part) | 103 → **218** (stock 77xx variant 2: +0x3C 1, +0x60 2) | hidden | its own Coll |

- **Act table** (`S28-Act.bin`, 28 bytes):

  ```
  02 48 00 01   Act 2: hide 7200      03 48 00 00   Act 3: show 7200
  04 48 01 01   Act 4: hide 7201      05 48 01 00   Act 5: show 7201
  06 48 02 01   Act 6: hide 7202      07 48 02 00   Act 7: show 7202
  09 4d 00 01   Act 9: 77xx instance 0, tag 1: A hidden (+0x60 0 != 2), B shown (+0x60 2)
  ```

- **Left out of the Act table.**
  - Act 8: the load state is already A shown and B hidden, and a 0x4D perform at ev0 would spend the one-shot.
  - Acts 0 / 1: the global fire. Never add them as kind 0xFF, which tests true.
  - A missing Act performs nothing. No condition 270 tests any of these Acts.
- **Both stories, step by step** (show only from state 0, hide only from state 1):
  - PC 58: ev0's Act 8 performs nothing. ev39 shows 7200-7202, and they stay.
  - PC 59: ev0's Acts 2 / 4 / 6 are hides from state 0, so they do nothing. ev25 performs the switch. ev36 shows the boulders and ev37 hides them. A second ev36 / ev37 pair would toggle them again.
- **Boulder layout.** Ten copies of PS2 model 129 per emitter follow `BOULDERS` / `descent()` (§21.4), merged into one mesh per Act: 22 / 19 / 27 boulders.
  - New for map 27 (`'push'`): the path first follows the PS2 push R(ry)·(0, 0, −v), PC (sin ry, cos ry). It does so for up to 800 units, until the ground is 150 below the emitter, and never onto ground 30 above it. Then it follows the steepest descent.
  - Without the push, emitter 1401 zig-zagged 2,600 units along a flat lip at ground 5,051. With it, its boulders run south down a 850-unit slope.
  - Ru Xu Kou has no `'push'`, so its output is unchanged.
  - The sign of the push for the two ry ±90° emitters (1395, 1396) is [med]. 1395's push runs uphill at once, so it falls back to the descent.
- **Files** (`extracted/port/stage_maps/setpieces_28/`; `ps2_27/` is not overwritten):

  | File | New md5 | Install as (`DW6 PC\mods\ps2\`) | Replaces (installed md5) |
  |---|---|---|---|
  | S28-Opl2.bin | a05426c74253b01d023e420abd31c51f | stage\obj\S28-Opl2.bin | a87143b3… (§24's `rails_fix\ps2_27\S28-Opl2.bin`; before that 9ba496b66257fb5e38aadac451120ec9) |
  | S28-ModelH.bin | 891a67f728043529649fb25a637783ad | stage\obj\S28-ModelH.bin | 5cf80744594cb2a979e7611c5f243a43 |
  | S28-ModelL.bin | 75df3cab9088c7acc749aefcbff7cae4 | stage\obj\S28-ModelL.bin | 670b69a594d26d8dcd545c59fd09538f |
  | S28-Model.g1t | cc701dc85bc525e217b58c18438a6b7d | stage\obj\S28-Model.g1t | 51f2dfba8e7d00638d39e26964fc986d |
  | S28-Act.bin | cb3a0e401aa4ce47e8758744a4d4eeb1 | stage\action\S28-Act.bin | 08ad2a5b55cf9d7c997c2d8d86e5c8b9 (empty form) |
  | gimmickpac-28.bin (= `ps2_27/`'s) | 5e8ad0368e716a5e89d9ea5a7d4751aa | common\gimmickpac-28.bin | none (not installed) |

  Built on §24's rail fix: the same code without `SETPIECES[27]` gives bb68db7b…, and with the item patch a87143b3…, the Opl2 §24 queues for install. This Opl2 therefore supersedes §24's for map 28; install it instead, and do not copy `rails_fix\ps2_27\S28-Opl2.bin` over it afterwards (the set pieces would silently vanish: no 72xx / 77xx groups, see the promotion note). Copy the files by hand: `install_new_maps.py` reads only the five `ps2_NN` folders (and with `--gimmicks=28` takes `ps2_27\gimmickpac-28.bin`, the same file). The folder's Coll, ModelC, ModelM, ModelR and Opl2w are the installed files (6facafe6…, 9cbe0a98…, d4e01c87…, 8af0c1da…, 063ba692…). The Opl2 carries §23's item fix: `stage_items.py patch 27` changed parts 126 / 127 (45 → 46, 138 → 140), and `check 27` says "already fixed". No DLL change is needed.
- **Checks.**
  - `stage_setpieces.py validate 27 --dir setpieces_28` passes 23 checks:
    - one single-part placement per 72xx instance, contiguous from 0;
    - every 77xx part passes `FUN_004c34a0`'s screens, so there is no null entry;
    - A is drawn at load with +0x60 ≠ 2;
    - B is type 218 with C, hidden at load, +0x60 2;
    - 36 77xx objects, one placement on each PS2 kind-0x19 group of its set;
    - one 0x4D Act only, with no Act 0, 1 or 8;
    - the records exactly as designed.
  - `ps2_props validate 27` on the folder (out_dir redirected): 19,215 checks, 0 failed.
  - Against a87143b3 (§24's Opl2) and the installed packs:
    - the Opl2 keeps every model, sec3 and sec4 record, except sec4 part 143 (B: type 103 → 218);
    - it adds 3 models, 3 sec3 / sec4 records and 3 placements (the rocks);
    - 18 placements change group −1 → 7700;
    - ModelH / ModelL gain 3 G1Ms (379 → 382, 96 → 99) and Model.g1t 1 texture (263 → 264), all appended; the old entries are byte-identical.
  - sec4 body of B against stock type 218. The stock 218 parts (one body, 9 parts) differ from B's body only in the attach points (§6.1: n at +24, xyz at +512, codes at +896): 2 points, codes 2 / 3. Every stock part of the 213-222 families has points; the 223-227 family has none (but its rows differ from 218 in +0x0C, +0x18, +0x30 and +0x5C, so it is not a closer match for B). B keeps its converted body (no points), like every other converted part. If the codes are effect emitters (fire or smoke on the burnt camp variants), B simply has none.
  - `stage_cells.build(27)` from the new folder gives byte-identical cell files, BurnedCell 0e4bf44f… included. B's walk flags (+0x10 / +0x14 = 2 / 2) are non-zero like 103's, and +0x2C is 0 in both.
  - Ru Xu Kou: `stage_layout.py 26` before and after the change gives byte-identical files (all 12), and the `stage_logic.py` diff touches only `ACT_TABLES[27]` and a note, so `S27-Act.bin` is unchanged. `validate 26 --dir` on that fresh build passes (20 checks). On the default `ps2_26/` folder it fails with master's code as well: that folder predates §21.
  - `ps2_to_pc.py 57` / `58 --maps setpieces_28` give the installed `58sn_e.bin` / `59sn_e.bin` (ae3c81cc…, a08e8cc3…; 59 is md5 `5be70d5b…` since the 620 → 30 fix, `scenario_port.md` §9.7.5).
- **Promotion.** As in §21.6. Once this branch is merged, `stage_logic.py build` writes the new `S28-Act.bin` into `ps2_27/`, and it needs the matching Opl2 (`stage_layout.py 27`, then `stage_items.py patch 27`). Copy the five object / Act files and `gimmickpac-28.bin` together.
  - If the Act file and gimmickpac go in without the new Opl2, nothing crashes: `FUN_004cb390` returns when no 72xx list exists, and the 0x4D loop has no entries. Nothing changes from today either.
  - If the Opl2 goes in without them, the rocks and the blockade never show. The low fence (A) stays.

### 25.4 In game (expected, not tested)

- **Both stories, from the start.** Only the low fence line (A) stands across the valley at (38-48k, 30-42k). Before this change the tall blockade stood on top of it.
- **Zhang He (PC 58, his Jie Ting chapter).**
  - "Sima Yi has triggered a rockslide!" (ev39): boulders appear on three slopes east of the valley. They pop in, do not roll, have no collision and do no damage, and stay until the end.
  - The summit fire: the set piece itself does nothing (Acts 0 / 1 are not built). ev23 also performs scenario actions `[340, 0, 1, 20]` and `[330, 0, 2]`. These are ordinary PC actions that stock events use next to gimmick records (stock scenarios 03, 08, 11, 12, 15-17, 29, 31 and 33-35); their meaning was not traced, and they run whether or not the Act exists.
- **Ma Chao (PC 59).**
  - "The Wei Forces have set up a cavalry blockade!" (ev25): the low fence disappears and the tall solid blockade appears on the same line. It blocks horses and units like a wall.
  - "rockslide" (ev36) / "stopped" (ev37): the boulders appear, then vanish.
- **Where to look** (−z is north on the minimap):

  | What | World x / z (y) |
  |---|---|
  | site 1 boulders (7200) | 64,143-66,970 / 32,686-34,990 (4,120-5,346) |
  | site 2 boulders (7201) | 62,277-64,274 / 39,147-42,022 (4,047-5,436) |
  | site 3 boulders (7202) | 61,349-63,352 / 44,395-47,835 (3,240-5,468) |
  | fence lines A / B (7700) | tile origins (38,000, 32,000) … (46,000, 40,000) on two diagonals, each tile 2,000 to the south-east of its origin |

- **The Act log** (`ps2maps: map 28 Act k`) shows each perform. Acts 0, 1 and 8 log "not in S28-Act - nothing performed". The 0x4D Act logs its record but not its result, because the switch takes effect in the next frame's update.

### 25.5 Risks and open points

- **Untested in game.** 77xx is a stock path on nine maps, but nothing has used it on the new maps.
- **Type 218 against 103 for B** [med]:
  - +0x30 = 0 against 1: §20.3's floor slide flag, so the top of the fence is not a slide floor;
  - +0x10 = 2 against 1: the camera casts;
  - +0x18 = 1 and +0x24 = 3: unknown. Every stock 77xx part has these values.
- **A's hide has no stock precedent.** No stock 77xx part has +0x60 = 0; stock switches hide variant 1 (+0x60 1). By the code (+0x60 ≠ tag + 1 → 3), A is hidden as well. If it is not, B stands over A, which is how both looked before this change.
- **0x4D crosswalk** [med]. PS2 maps 2, 3, 5, 9, 10, 11 and 12 have Acts that show kind-0x1D groups at the ids where stock PC has its 0x4D records. That matches PS2 group swaps to the PC variant switch, which is the mapping used here for Jie Ting's kind-0x19 sets.
- **One-shot.** If a future scenario edit performed Act 9 twice, or any other 0x4D, nothing more would happen.
- **No motion or damage**, as in §21.6. The PS2 boulders roll, raise dust, play sound 13 and possibly hurt units.
- **The summit fire (Acts 0 / 1) is not built.** The PS2 runs it through the global switch 0x184e50, which was not read. On PC the likely counterpart is kind 0x44 on a 68xx group of objects (§25.2). Building it means tracing `FUN_004cb4d0`, the 68xx update in `FUN_004c3c80`, and which summit objects burn. The PS2 58 ev18 pings cells (11-19, 60-68), so the summit is around (11-19k, 60-68k). (The rockslide's ping cell (59, 33) is about 5 km west of the site-1 boulders, so the boulders are not where the minimap ping points.)

### 25.6 Jiang Dong and He Bei

- **He Bei (PS2 24 → S25): no set pieces.** Its part-11 table has 0 Acts, and every record of `gimmickpac-25.bin` is 0xFF.
- **Jiang Dong (PS2 23 → S24): four boats, not built.**
  - The data:
    - Acts 0 / 1 hide / show groups 1115 + 1118, and Acts 2 / 3 hide / show 1116 + 1117 (kind 0x1b; 8 members each, a 4,000 × 8,000 ship).
    - Scenario PS2 50 (PC 51) runs records 0 and 2 at ev0 and ev2, record 3 at ev24 ("Zhou Yu's Forces have arrived!") and record 1 at ev48.
    - The records' bytes 1 / 2 are battle-bit edits, which are inert on this map (§21.2).
    - On PC all four boats stand from the start: `plan()` pairs them with S07 model 140, Chi Bi's ship.
  - Why it is not cheap:
    - The ship has 9 parts: deck type 159, cabin 158, railings 160 and part 240. That rules out 72xx, which needs one part per instance.
    - 77xx would fit the logic: two instances hidden at load, each shown once. But the parts would need hidden-at-load variant types, and the deck / railing types carry the deck rules: `stage_cells.DECK_TYPE` 159 and the §14.5 boarding walls. None of the 213-227 families is a deck.
    - The stock route for ships is 0x44 / 0x46. 0x44 looks like the fire (above), and 0x46 is Chi Bi's fleet.
    - Left as an open item.

### 25.7 "The rockslide never happened" on the Wei side (2026-12-21) [high on the data and the engine match; logs consistent; nothing run]

User: four wins of Jie Ting as Wei (PC 58), and "Sima Yi has triggered a rockslide!" never fired. On the Shu side (PC 59) it works.

**Verdict: PS2 design, not a port fault. Nothing changed, nothing to install.**

- **ev39 is byte-identical** in PS2 57 and the installed `58sn_e.bin` (ae3c81cc…, = `extracted/port/scenario/ps2_57_as_pc58.bin`). The converter changed only 700 / 710 / 660 twins in other events; ev39 has no PS2-only opcode and depends on no event flag, timer or Act.
- **Its condition** is `AND[C80(2, 0), OR over slots 15, 28, 29, 30 of AND[C80(s, 0), C110(s, 14, 8, 15, 11, 0)]]`:
  - Sima Yi (slot 2) on the field;
  - and Zhao Yun (15), Liu Feng (28), Jiang Wan (29) or Chen Dao (30) on the field inside the C110 rectangle.
- **C110 `[110, neg, slot, x1, z1, x2, z2, out]`** is the same on both machines. PC handler 0x53C560 (slot 36 loops the players) and per-officer test 0x53C4D0; PS2 case at 0x2C6704 → 0x2C84B0, per-officer test 0x2C8590.
  - PC cell = (trunc(x) / 4000, trunc(z) / 4000), via `FUN_00536760` (× 0x10624DD3 >> 40, no clamp).
  - PS2 cell, via 0x2A7890 → 0x34C180: cx = x / 4000 (the same constant), cz = (100 · T[map] − z) / 4000, clamped to 23. T is the u32 table at ELF 0x377C90, indexed by the map id that 0x29E9D0 / 0x29E660 return; Jie Ting (map 27) has T = 800, so 80,000 − z.
  - So the PS2 counts the cell rows from the other edge of its own world frame. This is the same row flip as the PS2 grids (§9.2), and it brings the PS2 world z back to the scenario frame. Proof that the frames agree: on the shared scenarios 0-44 the C110 / C150 / C360 rectangles are identical, PS2 against PC, apart from per-scenario edits (3, 15, 16, 17, 29, 33). The sec 1 positions agree as well (checked on 0, 8 and 15; 0 renumbers slots, §1 of `scenario_port.md`, but the positions are the same). So C110 values mean the same place on both machines. On map 28, ev39's own pings (z 33,000-44,000) fall on the ported boulder sites (§25.1), which confirms that the PC frame of the ported map is the scenario frame.
  - The test is inclusive, x1 ≤ cx ≤ x2 and z1 ≤ cz ≤ z2. `out = 1` inverts it.
  - Both read the officer's flag word (PC +0x2A0+0x5C, PS2 +0x2FC). Bit 0x10 means false outright (its meaning was not read; the test is the same on both); bit 0x02 (killed, §9.7.1 of `scenario_port.md`) counts as outside.
  - So the zone is **x 56,000-63,999, z 32,000-47,999**: the pass between the Shu main camp (south) and Sima Yi (63,500, 15,500), just west of the boulder sites (§25.4).
- **The four officers are Liu Bei's main force.**
  - All four are hidden at load (sec 1 dword 6 = 1). They are deployed only by ev33 ("The Shu Forces' main unit has arrived!", `[200, 13/15/28/29/30]`), together with Liu Bei (slot 13), at (55,500-67,500, 65,500-69,500).
  - ev33 fires at battle time 13:00, or 30 s after Ma Su (slot 14) is defeated: ev28 starts timer 2.
  - ev34 then orders Jiang Wan and Chen Dao to (62,000, 39,000), inside the zone, and Zhao Yun to (45,000, 48,000), outside it. Liu Feng gets only the general order. [inferred: `[220, s, 9, 2, 0, 36, 0, 0, 1, X, Z, 0]` is read as a move to (X, Z) in 1000-unit cells; the 220 handler was not read. ev26's orders to the summit units, (33, 40), (26, 39), (34, 56) and (24, 21), fit the same reading.]
  - Reaching the zone is a march of at least 17 km north.
- **The win is defeating Liu Bei.** ev41 is `C80(13, 2)` → `[160, 0]`. Liu Bei only exists from ev33. So a player who rushes him right after he arrives ends the battle before any of the four reaches the pass.
- **The logs are consistent with that** (`dw6overhaul.log`, `.log.1`; both runs are PC 58, from the Act 8-only start). No positions are logged and the march speed is not known, so they do not prove it:

  | Run | ev33 deploy | Liu Bei down | Gap | `570 3/5/7` |
  |---|---|---|---|---|
  | 04:56 | 5:34 | ≈ 6:42 | ≈ 68 s | none |
  | 05:59 | 5:16 | ≈ 5:44 | ≈ 28 s; drops from kills at (61-64k, 68-69k) while the force spawned, so the player was already at the Shu camp | none |

- **Control.** The Shu-side ev36 (PS2 58) is the same pattern: C350 / C360, converted to C80 / C110, on slots 4 / 5 deployed by ev33 at the same southern camp, with a larger zone (cells 13-16 × 9-11). The user reports it fires. No PC 59 run is left in the four rotated logs, so this control rests on the user's report. Ru Xu Kou's ev37 (C80 + C110 on slots 13 / 17 / 20, or a C150 branch) fired in `.log.1` at 4:59 (`570 1`, `570 3`); which branch held is not logged.

**To see it (Wei side, PC 58).**
- Defeat Ma Su on the summit, or wait for 13:00.
- After "The Shu Forces' main unit has arrived!" / "The Shu Forces are advancing!", **do not go south to Liu Bei**. Keep Sima Yi alive and stay north of the pass, or anywhere away from the march, and let Jiang Wan or Chen Dao walk north to about (62,000, 39,000).
- When one of them enters the zone, ev39 fires: the rockslide message, minimap pings at (59, 33), (63, 38) and (61, 44) (1000-unit cells), `ps2: event action … 570 3` / `570 5` / `570 7` and `ps2maps: map 28 Act 3 / 5 / 7` in the log, and the boulders of §25.4. Zhang He's reply follows (ev40).

**Untested.** Whether the ported map's AI routes take Jiang Wan and Chen Dao to (62,000, 39,000) was not run on the Wei side. The Shu side's officers do reach the same pass from the same camp. The march speed, and so the wait, is not known statically.

## 26. Jie Ting: rails at the Shu main camp, and the "sand patches" (2026-12-21)

User report, Jie Ting as Wei (Zhang He, PC scenario 58), with §25's set installed: (1) "the rails are way off in the Shu main camp"; (2) "these sand patches that I can't ride over with the horse, and they barely protrude off the ground". Static work only; built, not installed, not tested in game. Output: `extracted/port/stage_maps/jieting_fix/ps2_27/`.

**Where.** The Shu main camp in scenario 58 is camp 11: area cells x 8,000-16,000, z 64,000-72,000, the summit plateau at y 6,750 (sec 2 owners of `58sn_e.bin`: camps 2, 5, 7-12 start Shu's; camps 0, 3 and 11 are the type-3 main camps, 11 the Shu one; the log's `camp 11 captured` item is at (12,000, 6,930, 68,000)). Every placement inside the camp walls stands at its PS2 y on level ground (the walls, gates and towers sit 0-1 above it; only the S11#8 corner post at (8,000, 64,000) is 297 in a rise). The rails that are off are the kit runs along the plateau rim just outside the walls, and the climb to it from the south, x 14,000-24,000, z 56,000-72,000.

### 26.1 Rails: the ground under them [high]

`rail_check 27` (installed set): 332 kit pieces, `air` > 120 on 113. On the summit the rim diagonals stood 226-361 in the air (1043-1050 at (16,000-20,500, 60,000-64,500), 1101 / 1102 at (20,500-21,000, 67,000-67,500), 1039-1042 at (21,500-23,000, 70,000-71,500), 1167 / 1168 / 1127 at (15,000-16,000, 56,000-57,000)). XZ, yaw and the y of every piece equal the PS2 run (§24); no structure stands under them on the PS2 or on PC. Two ground faults, the same family as §24.8:

- **Sentinels under the run** (69 vertices on S28, §24.8's count). Fixed as on Tong Gate: `RAIL_PIN = (25, 27)`.
- **A run sentinel with no genuine neighbour.** (15,500, 56,500) is the middle vertex of the 1167 / 1168 run inside a 3 × 3 block of sentinels, so the pin rule (highest genuine 8-neighbour) had nothing to read and the fill left it 185 under the run. New `RAIL_PIN_CHAIN = (27,)`: such a vertex takes the rule from its pinned neighbours, repeated until nothing changes. On S28 it adds 1 pin (69 → 70). It would add none on Tong Gate, 4 on Ru Xu Kou; it is enabled on 27 only.
- **Cells a run crosses corner to corner over genuine ground.** Where a run follows a cliff edge diagonally (the summit rim), the 2x bilinear upsample puts the PC vertex at each PS2 cell centre at the mean of all four corners, half-way down the edge: 1039-1042 and 1163 / 1164 have no sentinel within 130 and still stood 150-250 up. Stock evidence (scratch `stockdiag.py`, maps 10, 11, 17): at the 226 PS2 cells the PC's own kit diagonals cross corner to corner with |along-run mean − 4-corner mean| ≥ 30, the stock PC vertex at the cell centre is the mean of the two corners on the run to a median 22 (mean 25), against 78 (88) for the 4-corner mean; it is closer to the along-run mean in 200 of 226. All 452 PC cells the runs cross there take the diagonal along the run.
  - New `sdf_compile.RAIL_CROSS = (27,)`: `rail_cross(k)` finds the PS2 cells whose centre is within 40 of a PS2 kit run's top line, with the two corners on one diagonal within 60 of a run and the other two more than 200 from any run (S28: 125 cells; it would find 84 on Jiang Dong, 33 on He Bei, 24 on Tong Gate, 120 on Ru Xu Kou). `rail_cross_lift` sets the centre vertex to the along-run mean of the filled heights (before `rail_lift`, which only raises): 124 raised, 1 lowered. `rail_diagonals` gives the two PC cells on the run the diagonal along it where the PS2 walk code is 0 / 1.

**Result** (`rail_check 27`, same Opl2 placements):

| Ground | air > 120 | dy | float | bury / bury_abs | Joints > 30 / > 60 |
|---|---|---|---|---|---|
| installed `stage28.sdf` d6f7cae2 | 113 | 20 | 15 | 0 / 2 | 44 / 3 |
| pins only (`RAIL_PIN` 27) | 19 | 20 | 15 | 0 / 2 | 44 / 3 |
| `jieting_fix` (pins, chain, cross) | 2 | 20 | 15 | 0 / 2 | 44 / 3 |

- Summit pieces, air before → after: 1045 361 → 27, 1048 353 → 28, 1050 350 → 28, 1049 346 → 25, 1047 329 → 25, 1046 308 → 26, 1043 238 → 23, 1044 226 → 26, 1101 237 → 30, 1102 245 → 92, 1116 242 → 34, 1042 246 → 78, 1168 356 → 29, 1167 311 → 39, 1127 281 → 44. Elsewhere: east bank 1021 / 1022 458 / 462 → 52 / 43; north S17#36 runs (36,500-49,500, 12,000-15,500) 227-349 → 49-85; (27,500-29,500, 40,500-42,500) 244-373 → 43-79.
- Left: 1165 / 1166 (S10#41, 101-rise diagonals at (22,000-22,500, 61,000-61,500)), 154 / 144 at one end. The pin there is capped by its genuine neighbours (5,050-5,074) under a run that climbs to 5,290, which is the stock rule. 934 and 936 stay `bury_abs` 375 / 190, as the raw PS2 (§24.5). No other piece end is more than 28 under the ground. `dy`, `float` and the joints are placement properties and do not change (§24.5's slope-variant mismatch).
- Behaviour change: the corner pieces now stand on the ground, so their walls are at foot height like the straight pieces beside them (`lowwalls` scratch: S10#35 pieces with foot-height walls 2 → 77). Before, units could pass under the floating corners.

**What changes in `stage28.sdf`** (`jieting_fix/ps2_27/sdf_changed.tsv`): heights at 1,434 PC vertices, −82 .. +421 (27 lowered), all round the pins and the cross cells; 120 SDFC diagonals; normals. The SDFI strips grow (4,291,866 → 4,301,106 bytes). Layers, rgba, `stage28.g1t` / `stage28low.g1t` are equal. `sdf.check` ok, full cover; hole scan 1 pit, 0 on walkable cells, as before. 2,086 cells have a changed corner: none carries the water bit; 149 are newly 38° or more (bank and rim corners), all NoEnter-free with no slide, as on Tong Gate (T-SLIDE, §24.8).

### 26.2 The "sand patches": set A of the cavalry blockade [high on the data, inferred for the in-game look]

- **What they are.** Set A (§25, model 102, nine 2,000-unit tiles along two diagonals, tile origins (38,000, 32,000) … (46,000, 40,000), ground 3,351) is drawn for the whole Wei battle. Its members:
  - 125, part 140: a line of low bundles (PS2 texture 108 → 249, grey planks bound with rope), 21-108 above the valley floor, median 62. Collision (PS2 part 5, converted as is): a box along the tile with vertical sides to 92.
  - 126, part 141: a straw strip (texture 109 → 250, an alpha fringe), up to 124. Collision: a 0-100 mound, all up-facing.
  - 127, part 142: ground decals, no collision.
- **Why a horse stops** (§22.9). Part 140's 8 side triangles are object walls (|n.y| < 0.0628): rectangles from 90 below to 82 above the ground, so a unit on the ground meets them. Part 141 is type 103, whose row +0x30 is 1: its floor returns the slide flag (§20.3). §20.3 had S28#102 as "no floor above the terrain"; part 141 is one (to 100).
- **Not the cause.** Under the tiles NoEnter is 0 and SlopeCell is 0. Across S28 there are only 32 NoEnter-free slide cells with relief under 10° (11 clusters of 1-6 cells), none on the valley floor (scratch `slopescan.py`). The stock-donor low props with foot-height walls (S15#146 × 6, S15#155 × 5, S21#81 × 5, S19#9, S17#103) are stock-identical props: rocks, a low wall, crates.
- **Fix** (`stage_setpieces.SETPIECES[27]['swap_shown_nocoll'] = (125, 126)`, applied in `apply_swap`). The two A members lose their collision (sec4 C = none; type, H and L unchanged). The 77xx switch does not read C: A is still drawn at load and hidden by Act 9. B (the 295-high blockade, type 218, with C) is unchanged and still blocks once the Shu story raises it. The model table bbox keeps the old collision extent (it still covers the meshes). A part with no C keeps a walk type (103: +0x10 1, +0x14 2) on stock too: 373 stock H-only parts have +0x10 or +0x14 ≠ 0 (type 232 × 92, 80 × 55, 151 × 39, …), and the rock meshes of §21 / §25 (type 206, +0x10 2, +0x14 2, no C) work in game; the hash insert needs a C (`stage_cells.object_footprint`).
- **Other maps.** Set A is Jie Ting's alone. Converted props with foot-height walls elsewhere: He Bei S25#139 (PS2 103, a 75 × 483 strip 126-138 high at (38,000, 6,519, 34,950), type 103) and S25#140 / S27#99 (PS2 143 / 61, an 85 × 79 object 98 high, type 152, at (48,050, 12,050) / (20,000, 15,000)). They are small and as tall as stock obstacles: not changed. Stock-donor low walls on S24-S27 (S20#26, S09#171, S13#164, S21#81, S15#146, S15#155, S19#9, S01#160 and others) are stock-identical: not changed.

### 26.3 Build and checks

- **Baseline.** HEAD tools reproduce the installed S28 set: `sdf_compile ps2 27` (OUT_DIR redirected) gives `stage28.sdf` d6f7cae2, `stage28.g1t` 9ce6f4fd, `stage28low.g1t` b2574e28; `stage_layout 27` on that SDF gives every installed object file (Opl2 a05426c7 after `stage_items patch`); `stage_cells build 27` on them gives every installed cell file (BurnedCell 0e4bf44f, SlopeCell 739588b0, step b510871e, NoEnter fcd17682, SoukaArea 0abf32d8).
- **Order.** `sdf_compile ps2 27` → `stage_layout 27` with `ground_sampler` on the new SDF (scratch wrapper) → `stage_items patch 27` → `stage_cells build 27 --obj … --sdf …`.
- **What the new SDF changes downstream.** The rockslide boulders follow the ground (`descent`): 7200 / 7201 move by at most 7 / 5, 7202 by up to 53 and gains a boulder (27 → 28). That changes ModelH / ModelL blobs 379-381 and model rows 117-119 only. No cell file changes from the SDF alone.
- **What the collision drop changes.** Opl2 sec4 parts 140 / 141 (C → none) and the C index of the later converted parts (143, 145, 146, 149, 151, 153-155); ModelC and Coll lose two entries; BurnedCell loses bits 1 / 2 on 95 cells under set A (6 → 0; the rest stay set for B). Nothing else.
- **Validates.** `stage_items check 27`: already fixed. `stage_setpieces validate 27 --dir jieting_fix/ps2_27`: PASS (23 checks; set A parts `(103, 2, 0, no C)` × 18 and `(66, 0, 0, no C)` × 9). `ps2_props validate 27` (out_dir redirected): 19,303 checks, 0 failed. The installed briefing set validates against the new SDF (r(HIMP, SDF) 0.9998; it was 0.9999), so it is not rebuilt. `sdf_compile ps2 25` with the new tools gives Tong Gate's installed `stage26.sdf` d12b8e7b byte-equal (RAIL_CROSS / RAIL_PIN_CHAIN are 27 only).
- **Props over the changed ground** (H vertices, old against new): newly deeper are S17#172 at (25,113, 36,398) (deepest −9 → −164; PS2 bbox 950 × 524 × 520, its visible top 55-76 above the ground before), S01#189 at (63,312, 48,607) (−184 → −334; bbox 1,850 × 1,255 × 1,310, 77 placements on the map; worth a look), S03#169 at (20,029, 62,402) (−42 → −116), S10#112 at (23,291, 60,081) (−79 → −179), S01#187 at (36,000, 15,000) (−23 → −49); the S08#193 pair at (18,600-19,200, 61,000-61,400) hovered 287-295 and now 55-104.

**Files** (source `extracted/port/stage_maps/jieting_fix/ps2_27/`, target under `DW6 PC\mods\ps2\stage\`):

| File | Target | New md5 | Replaces (installed) |
|---|---|---|---|
| `stage28.sdf` | `ground\stage28.sdf` | 9c218fce949641febbe34ef687fb8be8 | d6f7cae2b67dffa1377a9c2417cfee35 |
| `S28-Opl2.bin` | `obj\S28-Opl2.bin` | 30d7dfba45e41f42db8e8e492a41d0f7 | a05426c74253b01d023e420abd31c51f |
| `S28-ModelH.bin` | `obj\S28-ModelH.bin` | a365ec9e48e2d59e5ad6ac4abad31f6a | 891a67f728043529649fb25a637783ad |
| `S28-ModelL.bin` | `obj\S28-ModelL.bin` | 4ae6d4adf2b55f810076718af56782f1 | 75df3cab9088c7acc749aefcbff7cae4 |
| `S28-ModelC.bin` | `obj\S28-ModelC.bin` | af63fbffabac67dbe777b8b391ce5b9b | 9cbe0a980c6c151c8946f418760e3ae5 |
| `S28-Coll.bin` | `obj\S28-Coll.bin` | 1bae24440c9718618a70e32dac6fd6dc | 6facafe66ac85f5d01e54ba0bd5bf701 |
| `S28-BurnedCell.bin` | `cell\S28-BurnedCell.bin` | ab48b4ef9dd53683675e764d202fe359 | 0e4bf44f8140486560d5bcccbad81c48 |

- One install group: the seven files go together (Opl2, ModelC, Coll and BurnedCell index each other; ModelH / L hold the boulders the SDF moved). Unchanged and kept: Model.g1t cc701dc8, ModelM d4e01c87, ModelR 8af0c1da, Opl2w 063ba692, SlopeCell 739588b0, step, NoEnter, SoukaArea, `stage28.g1t` / `stage28low.g1t`, `S28-Act.bin` cb3a0e40, `gimmickpac-28.bin` 5e8ad036, the briefing set. The folder also holds those unchanged files, `manifest.tsv`, `converted.tsv` and `sdf_changed.tsv`.
- To revert, restore the seven installed files.
- This set supersedes `setpieces_28/` for map 28: do not copy that folder's Opl2, ModelH / L / C or Coll over it afterwards (the collision drop and the new ground's boulders would be lost, and the C indices would no longer match).
- **Build copies that a default rebuild reads** (not updated here): `extracted/port/stage/sdf/stage28.sdf` (still d6f7cae2; read by `stage_layout.ground_sampler`, `stage_cells`, `briefing`), and `extracted/port/stage_maps/ps2_27/` (still the pre-§24 set: Opl2 1b823aa7, ModelH 5cf80744, SlopeCell fcd17682, `stage28.sdf` d6f7cae2, empty `S28-Act.bin`). Copy the new `stage28.sdf` to the first, and the folder's files to the second, before any default rebuild or `install_new_maps.py`. `sdf_compile.py ps2 27` now writes the new SDF itself.

**In game (expected, not tested).**
- Summit: the rim fences round the Shu main camp stand on the ground: (16,000-16,500, 60,000-60,500), (18,000-19,500, 61,000-62,500), (20,000-20,500, 64,000-64,500), (20,500-21,000, 67,000-67,500), (21,500-23,000, 70,000-71,500), and on the climb from the south at (15,000-16,000, 56,000-57,000). The ground under them rises at the corners (rim corners up to 74° over one cell).
- Set A line, (38,000-48,000, 30,000-42,000): ride straight across the bundles and the straw strips. Expect the horse to pass through them (they have no collision now), not over them.
- Shu story (PC 59): after "The Wei Forces have set up a cavalry blockade!" the tall line B still blocks.

**Open.** 1165 / 1166 (one end 144-154 up). `RAIL_CROSS` / the chain are not applied on S24-S27; S24 / S25 / S27 still have the §24.8 sentinels (55 / 23 / 77) and their cross cells (84 / 33 / 120); Tong Gate has 24 cross cells, not rebuilt with the rule (its rails were reported good). S24 / S25 / S27: done in §27.

## 27. Rails on Jiang Dong, He Bei and Ru Xu Kou (2026-12-21)

The ground rules that fixed Tong Gate (§24.8) and Jie Ting (§26.1), applied to S24 (PS2 k = 23), S25 (k = 24) and S27 (k = 26). Static work only; built, not installed, not tested in game. Output: `extracted/port/stage_maps/rails_fix3/ps2_NN/`. Tools: `sdf_compile.py` commits ada52cb and 57c2462.

### 27.1 Rules

- **Baseline.** With each map's rails off, the edited `sdf_compile` reproduces the installed files byte for byte: S24 046f2d23, S25 309f7318, S27 4731c571 (`DECK_APRON = 0`, see below), with the g1t pairs. Tong Gate `stage26.sdf` d12b8e7b and Jie Ting `stage28.sdf` 9c218fce still rebuild byte-equal after both commits.
- **Settings.** `RAIL_PIN = (23, 24, 25, 26, 27)`, `RAIL_PIN_CHAIN = (26, 27)`, `RAIL_CROSS = (23, 24, 26, 27)`. Tong Gate (25) keeps pins only, as installed. The chain is on Ru Xu Kou and Jie Ting only: on Jiang Dong it changes nothing (table).
- **Variants** (`rail_check` `air` > 120, installed Opl2, float heights):

| Map | none | pins | pins + fill cap | + chain | pins + chain + cross | as built |
|---|---|---|---|---|---|---|
| S24 | 88 | 19 | 19 | 19 | 2 | 2 |
| S25 | 32 | 7 (1 worse) | 7 | — | 3 (1 worse, max 380) | 3 (max 271) |
| S27 | 74 | 32 (10 worse, max 862) | 31 (1 worse) | 28 | 19 (10 worse) | 18 (1 worse: 257, 3 → 16) |

- **Four new rules.** The plain rules made some pieces worse, and each of these rules fixes one case:
  - `RAIL_PIN_FILL = (24, 26)`: the pin cap becomes max(highest genuine neighbour, the unpinned fill).
    - The problem: at a cliff top the highest genuine neighbour is the cliff foot, so the pin pulled the ground down. On S27, 303 went 505 → 862 and 300 went 406 → 861.
    - Heights changed by the cap: S24 0, S25 50, S27 540.
    - Tong Gate and Jie Ting also have pins below the fill. They are left out of the rule to stay byte-equal.
  - `RAIL_DECK_PAD = 1000` (DECK_FILL maps only, so S27): run points within 1,000 of a walkway triangle (`deck_tris`, 241) are dropped. 3,732 of 4,340 points are left.
  - `RAIL_DECK_KEEP = 500`: after `deck_terrain`, any PC vertex within 500 of a walkway triangle gets back its height from a rail-free build (`rail_deck_kept` 21). `rail_diagonals` leaves those cells alone too.
    - The problem these two fix: the pins under the deck rails put the terrain at 5,700 under deck floors at 5,699. The terrain wins over a floor only when it is strictly higher (§22.9 F2), so it would have taken over. They also raised humps at the tunnel mouths.
    - The distance test treats a zero-area (vertical) triangle by its edges only.
    - A keep distance of 1,100 or 1,250 loses piece 343 (−9 → 321 / 435).
  - `RAIL_PIN_OPEN = (23, 24, 26)`: a sentinel under a placed non-kit floor is not pinned when the pin would come within `RAIL_PIN_SINK` (20) of that floor (`_rail_floors`, `_floor_under`). It shuts:
    - S24 (28,000, 43,500): ramp S08#77 / S20#46, floor 6,600;
    - S27 (30,000, 12,000): stair S11#8, floor 4,792, pin 4,944. Before the rule, the terrain came 98 through the stair at (29,969, 12,031).
    - S25: nothing.
    - A first version shut every sentinel under any floor. It undid fixes beside the low stone walls S20#23-30 (S24 1 → 11, S25 3 → 4, S27 18 → 25).
- **`DECK_APRON = 0`.** The installed S27 ground is round 1 (§22.8). Round 2 (3,000) was rolled back. The default is now 0, so `sdf_compile ps2 26` gives round 1 plus the rails. The round-2 candidate (`collision_fix3_candidate_r2ground`) now needs `DECK_APRON = 3000` set by hand.

### 27.2 Results

`rail_check` (S24 / S25 with the installed Opl2; S27 with the new Opl2, see 27.4):

| Map | Ground | air > 120 | dy | float | bury / bury_abs | Joints > 30 / > 60 |
|---|---|---|---|---|---|---|
| S24 | installed 046f2d23 | 88 | 11 | 5 | 0 / 0 | 32 / 3 |
| S24 | new d8e250e3 | 2 | 11 | 5 | 0 / 0 | 32 / 3 |
| S25 | installed 309f7318 | 31 | 45 | 32 | 0 / 1 | 38 / 5 |
| S25 | new 0d75f939 | 3 | 45 | 32 | 0 / 0 | 38 / 5 |
| S27 | installed 4731c571 + installed Opl2 | 73 | 112 | 18 | 23 / 25 | 159 / 82 |
| S27 | new 30b2d1a6 + installed Opl2 | 18 | 112 | 17 | 26 / 27 | 159 / 82 |
| S27 | new 30b2d1a6 + new Opl2 | 18 | 27 | 0 | 0 / 2 | 49 / 10 |

Build stats:

| Map | Pins (above / below fill) | Run points | `rail_lift` | `rail_diag` | Cross (up / down) | Other |
|---|---|---|---|---|---|---|
| S24 | 54 (53 / 1) | 3,226 | 37 | 80 | 84 / 0 | — |
| S25 | 23 (20 / 2) | 1,086 | 14 | 17 | 33 / 0 | — |
| S27 | 63 (55 / 1) | 3,732 | 32 | 116 | 108 / 0 | `rail_deck_kept` 21 |

`sdf.check` ok on all three. Hole scan: S24 2 pits, 1 on a walkable cell (as before); S25 and S27 0.

- **S24, worst before → after:**

| Piece(s) | Type | At (x, z) | Air before → after |
|---|---|---|---|
| 853 / 854 | S10#41 | (46,500-47,000, 51,500-52,000) | 563 / 548 → 45 / 83 |
| 847 / 848 / 798 / 797 | S10#41, S10#39 | (30,500-32,000, 36,000-37,500) | 461 / 439 / 433 / 372 → 45 / 59 / 68 / 85 |
| 728 / 727 | S10#35 | (48,500-49,000, 52,500-53,000) | 459 / 453 → 86 / 81 |
| 569 / 700 / 699 | S10#38, S10#35 | (18,000-19,000, 35,500-37,000) | 417 / 414 / 412 → 96 / 89 / 85 |
| 794 / 840 | — | (61,500-62,500, 26,500-27,500) | 378 / 338 → 87 / 49 |
| 714-716 / 745 / 746 | — | (43,500-46,500, 32,000-43,500) | 330-344 → 50-79 |

  - Left: 580 S10#38 at (28,000, 6,680, 42,997) at 382. That is the ramp pin `RAIL_PIN_OPEN` shuts: the ramp floor is above the sentinel.
  - Left: 332 S17#36 at (35,501, 19,497) at 148.
  - No piece is worse.
- **S25, worst before → after:**

| Piece(s) | Type | At (x, z) | Air before → after |
|---|---|---|---|
| 370 / 371 / 358 / 359 | S17#36 | (22,500-24,500, 36,500-38,500) | 481 / 401 / 420 / 417 → 95 / 48 / 49 / 71 |
| 368 / 369 | S17#36 | (37,500-38,000, 30,500-31,000) | 463 / 412 → 84 / 110 |
| 350 / 351 / 360 / 361 | S17#36 | (26,500-30,000, 35,000-39,500) | 307-388 → 36-69 |
| 366 / 357 / 329 | S17#36, S17#37 | (36,000-37,500, 36,000-37,500) | 364 / 313 / 310 → 47 / 69 / 68 |
| 463 | S17#38 | (32,501, 41,497) | 345 → −16 |

  - Run 356's bury_abs (302) is fixed by a −375 lowering at (35,250-37,750, 36,250-37,750).
  - Left: 462 S17#38 at (33,000, 41,000) at 271; 465 at (33,501, 40,497) at 265; 342 at (19,000, 38,000) at 126.
  - No piece is worse.
- **S27, worst before → after:**

| Piece(s) | At (x, z) | Air before → after |
|---|---|---|
| 340 / 342 / 341 / 343 | (19,000, 44,000) | 491 / 465 / 460 / 453 → 1 / 0 / 15 / −9 |
| 324 / 447 | (47,000, 48,000) | 347 / 322 → 1 / 31 |
| 460 / 459 | — | 396 / 369 → 29 / 55 |
| 302 | — | 408 → 46 |
| 419 | — | 425 → 109 |
| 441 | — | 345 → 38 |
| many others | — | 250-340 → about 0-60 |

  - Left:
    - 453 / 454 / 420 at (30,500-31,500, 12,500-13,500), at 614 / 639 / 533: the stair site, where the pins are shut or capped by the fill;
    - the plateau rails beside bridges 98 / 100, which the deck pad excludes: 346-349 at (25,500-27,500, 45,000-45,500), about 490; 455-458 at (25,500-27,500, 40,500-41,000), 485-524;
    - 338 at (11,000, 38,000), 288;
    - the cliff tops 300 / 301 / 303 at (16,000-17,500, 57,000-58,500), 390 / 521 / 520;
    - 297 / 421 at (33,000-33,500, 16,000-16,500), 158 / 158.
  - Worse with the new Opl2: the rail_rise second pieces now stand on the PS2 line over fill that is still unfixed. 297 30 → 158, 301 271 → 521, 303 505 → 520, 339 (11,500, 37,500) 22 → 270 (it was buried 223; 297 at (33,500, 16,500) and 339 are the two that newly pass 120), 347 445 → 487, 349 454 → 495, 420 446 → 533, 454 557 → 639, 456 394 → 500, 458 418 → 524. With the installed Opl2 only 257 is worse (3 → 16).

### 27.3 What changes in the SDFs, and downstream

Old against new (scratch `checks.py`; each folder's `sdf_changed.tsv` and `props_changed.tsv`):

| | S24 | S25 | S27 |
|---|---|---|---|
| Heights changed (range) | 969 (−18 .. +528) | 389 (−375 .. +444) | 1,612 (−181 .. +491) |
| Clusters | 35 | 17 | 44 |
| SDFC diagonals changed | 80 | 17 | 116 |
| Cells newly ≥ 38° (NoEnter-free with SlopeCell 0) | 240 (42) | 50 (10) | 202 (19) |
| Cells newly ≥ 55° (free) | 6 (0) | 7 (0) | 8 (1) |
| Terrain newly above an object floor | 0 (3 samples now within 20 under one) | 0 | 0 (2 within 20) |
| Props newly hovering | 0 | 0 | 0 |

- **Slopes.** T-SLIDE is off on maps 24-28 (§24.8), so the steeper cells do not make anyone slide.
- **Props newly deeper:**
  - S24: pl 217 S05#255, a building at (19,000, 5,000, 36,000), deepest −32 → 91 (the ground was raised to the plateau at 5,000); pl 204 S13#160 at (27,645, 19,740), 192 → 245.
  - S25: pl 423 S14#181 at (27,134, 35,519), 176 → 261.
  - S27 (8 props):
    - the S20#26 low wall at (20,500, 5,612, 45,000) used to hover 114 and now sinks 108;
    - S07#96 at (41,000, 17,000), 131;
    - S03#169, 239;
    - also S17#172 × 2, S20#30, S11#112 and S14#124.
- **Ru Xu Kou walkways and road:**
  - Nothing within 500 of a walkway triangle changes.
  - Changed vertices nearer than that: 5 within 500-750, 12 within 1,000, 34 within 1,500. They all lie on bridge 98's north-west bank at its west mouth, x 18,250-21,000, z 43,250-45,750.
  - The road at the 98 west mouth (z 42,500-43,500, about 3,950-4,050) is unchanged, except two bank-foot corners: (19,750, 43,250) +35 and (19,750, 43,500) +70. The z 43,750 row rises +20 .. +81, to 4,238-4,305.
  - Free cells there that are more than 1° steeper: (19,875, 43,125) 23 → 29°, (20,375, 43,625) 49 → 55°, (20,625, 43,625) 50 → 53°, (20,875, 43,625) 53 → 55°, (20,625, 43,875) 49 → 52°. They are 692-1,150 from a walkway.
- **Cells.** `stage_cells build` on the new SDFs:
  - S24 and S25: all six cell files equal the installed ones.
  - S27: BurnedCell, step, NoEnter and SoukaArea are equal. SlopeCell gives 1a35dcfc, the same as HEAD gives on the installed inputs. It differs from the installed 41ee0d0c only in the 2 cells `FLOOR_COVER` clears, which has nothing to do with the rails.
  - No cell file ships.
- **Objects.**
  - S24 / S25: `stage_layout` plus `stage_items patch` gives every installed object file byte for byte, on the installed SDF and on the new one. That includes the Opl2: S24 e259705b, S25 2867b520. So both already carry §24's rail_rise, and S25's `dy` 45 / `float` 32 are placement properties (§24.5).
  - S27: `stage_layout 26` on the new SDF plus `stage_items patch` gives the folder byte for byte. Set pieces and boulders are unchanged.
  - `stage_setpieces validate 26 --dir rails_fix3/ps2_26` PASS (20 checks); `stage_items check 26` already fixed; `ps2_props validate 26` 13,496 checks, 0 failed.
- **Briefing.** The installed sets validate against the new SDFs. r(HIMP, SDF): S24 0.9999 → 0.9999, S25 0.9999 → 0.9999, S27 0.9992 → 0.9991. Not rebuilt.

### 27.4 The S27 Opl2: rail_rise was never installed there

`stage_layout 26` on the installed SDF, with the item patch, gives every installed object file byte for byte (Coll f701564b, Model.g1t 80d86c9d, ModelC 3391c897, ModelH 00c494b4, ModelL 00b6a198, ModelM 81044325, ModelR cb582111, Opl2w 47417b63), except the Opl2. That comes out a5132cf6 against the installed c897dc7c.

- What differs: only the y of 180 kit placements. They are S10#38 × 51, S10#40 × 38, S08#35 × 31, S10#39 × 27, S10#41 × 21 and S10#35 × 12; dy runs −122 .. +296 and is over 40 on 68 of them. That is 486 bytes; every section is otherwise equal.
- What it means: the installed S27 lacks §24's rail_rise. The same file results on the new and the installed ground. The list is in `ps2_26/rails_changed.tsv`.
- Effect: dy 112 → 27, float 18 → 0, bury 23 → 0, joints > 30 / > 60 159 / 82 → 49 / 10. Ten second pieces are lifted over fill that is still unfixed (27.2).

### 27.5 Files

Source `extracted/port/stage_maps/rails_fix3/`, target under `DW6 PC\mods\ps2\stage\`:

| Group | Source | Target | New md5 | Replaces (installed) |
|---|---|---|---|---|
| A (S24) | `ps2_23/stage24.sdf` | `ground\stage24.sdf` | d8e250e374a188eda876c019b4c35c54 | 046f2d23b7ad86a4e7263cd864d0ea59 |
| B (S25) | `ps2_24/stage25.sdf` | `ground\stage25.sdf` | 0d75f939ff74a6972dd21dd0af779d72 | 309f73187799b543013729e47ff8b516 |
| C (S27 ground) | `ps2_26/stage27.sdf` | `ground\stage27.sdf` | 30b2d1a685fff9ab2174dda16b44e7c2 | 4731c5717901901c11e28a4402789ede |
| D (S27 rail_rise) | `ps2_26/S27-Opl2.bin` | `obj\S27-Opl2.bin` | a5132cf69932a91d7f2472e3eaddf785 | c897dc7c24a1d0d5848358247ad45739 |

- **Groups.** Each group is one file and independent of the others. C and D do not depend on each other: the objects are identical on both grounds, and the cells do not change. To revert a group, restore the file it replaced.
- **Leave the rest.** The g1t pairs, and every other S27 object file in `ps2_26/`, equal the installed ones. Do not copy them.
- **Not install files.** `manifest.tsv`, `converted.tsv`, `missing.tsv`, `rails_changed.tsv`, `sdf_changed.tsv` and `props_changed.tsv`.
- **Build copies that a default rebuild reads** (not updated here):

| Copy | Current md5 | Notes |
|---|---|---|
| `extracted/port/stage/sdf/stage24.sdf` | 046f2d23 | |
| `extracted/port/stage/sdf/stage25.sdf` | 309f7318 | |
| `extracted/port/stage/sdf/stage27.sdf` | 29cfc79d | pre-§22, not even the installed ground |
| `extracted/port/stage_maps/ps2_23/stage24.sdf` | 046f2d23 | |
| `extracted/port/stage_maps/ps2_24/stage25.sdf` | 309f7318 | |
| `extracted/port/stage_maps/ps2_26/` | `stage27.sdf` 29cfc79d, Opl2 526bf9db | the old object set |

  - `stage_layout.ground_sampler`, `stage_cells` and `briefing` read these copies.
  - Copy the new SDFs over them, and the `rails_fix3/ps2_26` object files into `stage_maps/ps2_26/`, before any default rebuild or `install_new_maps.py`.
  - `sdf_compile.py ps2 K` writes the new SDF itself.
  - The S27 rail rules read the same 241 walkway triangles, run points and pins from either folder, so the SDF does not depend on whether the copies are updated.

### 27.6 In game (expected, not tested)

- **Jiang Dong:**
  - the fences at (46,500-49,000, 51,500-53,000), (30,500-32,000, 36,000-37,500), (18,000-19,000, 35,500-37,000) and (61,500-62,500, 26,500-27,500) stand on the ground;
  - near the ramp at (28,000, 43,000), 580 still floats about 380;
  - check the building S05#255 at (19,000, 36,000): its base is now 91 into the plateau.
- **He Bei:**
  - the S17#36 fences at (22,500-24,500, 36,500-38,500), (37,500-38,000, 30,500-31,000) and (26,500-30,000, 35,000-39,500) stand on the ground;
  - 462 / 465 at (33,000-33,500, 40,500-41,000) still float about 270.
- **Ru Xu Kou:**
  - the fence quad at (19,000, 44,000) by bridge 98's west mouth, and (47,000, 48,000), stand on the ground;
  - with D, the chained runs follow the PS2 line;
  - ride the 98 west-mouth road and the bank above it, x 18,250-21,000, z 43,250-45,750: the bank is up to 81 higher, the road is unchanged;
  - walk every bridge and deck (unchanged within 500);
  - still floating: the plateau rails beside bridges 98 / 100 at (25,500-27,500, 40,500-45,500), and the stair site at (30,500-31,500, 12,500-13,500).

### 27.7 Risks and open points

- **Ru Xu Kou is the sensitive one.**
  - The walkways themselves are kept exactly.
  - The 98 north-west bank changes from 500 to 1,500 from a walkway, with five cells 3-6° steeper. No cell slides.
  - The low wall S20#26 at (20,500, 45,000) used to hover and now sinks 108.
  - **The grounded fences as blockers.** Pieces that went from more than 150 up to grounded within 3,000 of a walkway (scratch `blk.py`):
    - the quad 340-343 at (18,500-19,500, 43,500-44,500), 1,122-1,995 from a walkway;
    - 92 at (21,003, 45,000), 705 away;
    - 450 at (22,500, 38,500), 2,691 away.

    | Piece(s) | Where it stands | Cell under it | Why it was fixed |
    |---|---|---|---|
    | 340-343 | the plateau rim at y 5,505-5,550, along the rim; the road below is 4,100-4,300, more than 1,000 down | NoEnter 0 and SlopeCell 3, as before; all 8 neighbours NoEnter 0 | the ground |
    | 92 | the rim | NoEnter 0, SlopeCell 0 | D (rail_rise lowers the piece; the ground there is unchanged, 5,624) |
    | 450 | — | NoEnter 0, SlopeCell 0 | D (ground unchanged) |

    - None of them lies across the road or a deck approach.
    - Under 340-343, the SlopeCell code already stops a walking unit (§22.9 F1). The fence walls add a block only for actions that skip that test, such as jumps.
    - Before, the walls' bottoms were more than 90 above the feet, so units passed under them (F4). This matches the PS2 placement, and it is the same behaviour change as Jie Ting's §26.1.
  - **C with D, or C alone.** C + D is recommended. With the installed Opl2 on the new ground (C alone):

    | | air > 120 | dy | float | bury / bury_abs | Joints > 30 / > 60 |
    |---|---|---|---|---|---|
    | installed | 73 | 112 | 18 | 23 / 25 | 159 / 82 |
    | C alone | 18 | 112 | 17 | 26 / 27 | 159 / 82 |
    | C + D | 18 | 27 | 0 | 0 / 2 | 49 / 10 |

    - C alone buries slightly more than installed.
    - D's cost: ten second pieces stand higher in the air, and two of them, 297 and 339, newly pass 120 (27.2).
- **Not settled:**
  - the S27 plateau rails by the bridges, which the pad excludes on purpose;
  - the S27 cliff tops 300 / 301 / 303;
  - the S27 stair site;
  - S24 580, the ramp fence;
  - He Bei 462 / 465;
  - §24.5's slope-variant mismatch (dy and float on S25 are placement properties).
- **SlopeCell.** The S27 SlopeCell from HEAD (`FLOOR_COVER`, 2 cells) is not shipped. It is a separate change.

## 28. Where the player may walk: troop entrances, the ramp of Ye Castle, Tong Gate's ships (2026-12-26)

Play test: on all five maps the player could walk into the places where troops arrive and flee; on Tong Gate the way to the ships was blocked from Cao Cao's side (`tong_gate.md` §4 "Deck pass" 6); on He Bei the horse got stuck at Yuan Shao's camp and a jump freed it. Static work; built, not tested in game.

### 28.1 How the stock maps close the troop entrances [high]

- **Entrance areas.** Section 4 of `areaNN.bin` lists the areas where troops arrive and flee. The ones on the rim have ids below the lowest camp area (1..n), one area link each, and a mouth on a line such as x or z = 12,000. The strips inside the camps are in the same list; those are closed by the building models themselves.
- **The wall.** On the stock PC maps an invisible wall stands in each mouth: S01 model 205 = S07 168 = S26 100. One part, no mesh, one Coll quad 1,000 wide from y −100 to 2,000, sec4 type 240. Wide mouths have several side by side.
- **Why it stops only the player.** Row +0x38 of type 240 is 1. The wall loop in `FUN_004b17c0` compares it with the class of the walker (vtable +0x108): 1 = a player on foot or a player's horse. Soldiers, officers and horses without a player pass. The quad works from its front (+z) only, so a player who is inside can leave.
- **NoEnter and SlopeCell are 0 in the mouths**, and must be: `FUN_00482820` / `FUN_00482880` do not ask who walks, so blocked cells would stop the troops too.
- **Proof 1, `stage_walls.py stock`:** a wall of this model stands on every rim mouth of 0-4 and 6-17, except S16 area 8 (node type 12), which another player-only wall closes. The rule-of-thumb exceptions it prints for S05 and S20 are areas inside the field, without links.
- **Proof 2, flood fill** (50-unit grid; NoEnter and SlopeCell with half cells, Coll walls with their facing, height range, +0x38 and the BurnedCell bit, floors, radius 50 on foot and 120 on a horse, from all start points of the map's scenarios), maps 0-4 and 6-17, 86 rim areas:

  | Walker | Rim areas reached |
  |---|---|
  | Soldier | 86 of 86 |
  | Player on foot / on a horse | 0 / 0 |
  | Player on foot / on a horse, player-only walls taken out | 86 / 86 |

- **The PS2** has no group at these places on any map. Its kind-33 groups (the same quad) are nine internal walls on maps 7, 12 and 13 and four on map 25. So the layouts built from the PS2 groups never had the walls. How the PS2 keeps the player out was not found. The stock PC maps 12 and 13 dropped their seven kind-33 walls, map 7 kept one of two.

### 28.2 Fix: `tools/stage/stage_walls.py`

`fix K` runs in `maps.layout` after `stage_items.py`. It appends one model (the stock wall, copied from S07 168) to Opl2, Coll and ModelC and places it at every mouth. `stage_cells.py build` then sets BurnedCell bit 2 there. The positions are in `MOUTHS`; `validate` compares them with the area file and NoEnter.

| Map | Mouths | Walls | BurnedCell |
|---|---|---|---|
| S24 Jiang Dong | 4 | 6 | unchanged |
| S25 He Bei | 5 | 5 | unchanged |
| S26 Tong Gate | 4 | 5 | changed (both states) |
| S27 Ru Xu Kou | 3 | 4 + 1 (28.4) | changed |
| S28 Jie Ting | 11 (10 areas) | 21 | changed |

- **Funnels.** Five mouths (S24 areas 2 and 4, S28 areas 3, 8 and 9) have beveled rim cells beside the area that are free on the line too. There the walls are 2,000 wide (`FUNNELS`); with 1,000 to 1,500 the fill still got into the three of S28.
- **Before / after**, same fill: player on foot and on a horse 26 of 26 areas before, 0 after. Soldiers 26 of 26 before and after, and no walkable point lost. For the player only the strip in front of each wall is lost (one radius).
- **Every start point to every camp**, one start at a time, for soldiers, foot and horse, on all five maps: nothing missed after the fix (Jie Ting: except from the hidden slot 16 of PC 58, whose own place (50500, 67500) is blocked ground in the PS2 data). No player starts inside an entrance area, and no event condition of the six scenarios asks for a place there.
- **Both grounds.** At every corner of a walkable cell (30,335 to 51,621 points a map) the Empires / Orochi 3 grounds and the PS2 grounds with the finer hills have the same height (largest difference 0.00); only ground outside the walkable cells differs. One set of files fits all.
- **Finer hills.** `hills.py` keeps the ground under placed objects, so the new walls count. Of the PS2 grounds only `stage27.sdf` and `stage28.sdf` come out different (3 and 25 points beside the walls); 24, 25 and 26 stay byte-equal. NoEnter and SlopeCell do not change on any map.

### 28.3 He Bei: a horse could not ride up to the inner fort [high for the data and the rule]

- **Place.** The inner fort of Ye Castle, x 18,000-23,000, z 10,000-15,000, where the elite forces appear (ev29, units 19 and 20). Its ways in are the south ramp at (20500, 15000) and the bridge from the main camp at (15000-18000, 12500).
- **Cause.** The rampart base (model 97 = S12 203) is a floor at y 8,550 with side walls that end at 8,550. A wall holds a walker while his feet are more than 10 below its top. It holds a horse 120 before the wall and a man 50 before it.
  - Ramp (slope 1:2): the feet of a horse are at about 8,507 when it touches, 33 too low. It stops at z about 15,140, at every speed tried. A jump lifts it over the edge. On foot the feet are at 8,542: a man gets over if he slides up to the wall.
  - Bridge: the deck is at 8,541.5 at that distance. A slow horse passes, a fast one (40 per step or more) stops 1 below the limit.
- **Compared with the PS2:** the same collision triangles (groups 857 and 893). The area links 54-78-81 are open both ways, so the ramp is meant to be ridden.
- **Effect in the fill** (horse): Yuan Shao's start reached 2.8 % of the map before, 100 % after.
- **Fix:** `LIPS` in `stage_walls.py`: the side walls of that model end 110 lower (local y 890). Beside the rampart they are still about 890 high. The other placements of the model are not walkable from the side.

### 28.4 Other pockets for a horse

- **Scan.** Every wall on a walkable place whose top is less than 60 above the walker, at least 300 wide, with ground of the same height behind it: can the walker get behind it within 2,000 units? Stock maps have seven such edges on 0-22, all one-way ledges. The new maps had two, both on He Bei: the ramp above, and the ledge at (37150, 13500).
- **The ledge stays.** The area links there (20-21-22-24) are open downhill only, so the PS2 means it as a one-way drop from the castle side to the north-east field.
- **Places without a way out** (reached, but no way back without a jump): one, on Ru Xu Kou: the corner x 44,050-44,450, z 66,750-67,350 behind a pile of 184 (model 45 = S04 176) whose back is a wall. It leads nowhere. Fix: one more player-only wall on the edge of the pile (`POCKETS`). None are left on the five maps, on foot or on a horse.
- **Jiang Dong** has two more player-only walls, 2,000 wide, at (23000, 38000) and (50000, 53000). They are PS2 groups (converted model 108) and stay.

### 28.5 Built and checked

- **Baseline first:** the layouts, `stage_items.py` and the cells built without the change gave the installed files byte for byte on all five maps.
- **Changed files:** Opl2, Coll and ModelC of S24-S28; BurnedCell of S26 (and S26_2), S27, S28; the PS2 variants of stage27.sdf and stage28.sdf.
- **Validates passed:** `stage_walls` 23-27, `stage_cells` new / stock / burned / slop / decks, `stage_decks` 25, `stage_gimmick` 25, `ps2_props` 23-27 (0 failed), `stage_layout` gates (14 right) and camps, `stage_items check` 23-27, `stage_water`, `stage_wet`, `stage_logic`, `stage_setpieces` 26 and 27.
- [open] Not seen in the game. To check: run and ride into an entrance (red walls: z = 12,000 at x 38,500 on He Bei, for example); ride north up the ramp of the inner fort, from (20500, 17000) over its top end at (20500, 15000), and fast over the bridge; walk from Cao Cao's camp on Tong Gate to the plank at (68500, 45000); see that reinforcements still arrive and beaten officers still leave.

## Open items

- PS2 parts 1 and 6. ~~The per-batch texture id → bank index~~: resolved. The texture is the chunk header word (§7.2). The per-batch word 1-17 is not a texture, and its meaning is still unknown. ~~The extra positions~~ are unit normals.
- ~~`SDFT`, `SDFC`, `SDFB` field semantics~~ and ~~the engine's per-patch index limits~~: decoded (§8.2, §8.3). Still open: the `SDFM` constants, the far-file `SDFB` size, which level is drawn near (inferred), and the frame cost of an undecimated level 0. Ground re-painting for the new maps (new blend maps instead of the donor's) is not started (§8.5).
- ~~`COLK` entry layout~~: decoded (§7.3). It holds no cross-file references. ~~`Opl2w` (water), which Tong Gate's water sheet 180 needs (§7.6)~~: done (§11).
- The sec4 `type` semantics (the 250 × 100 sec5 table). The converter votes the type (§7.3). Types 12-19 are decoded (§12); type 2 is not.
- Kit rails over PS2 sentinel ground: fixed on Tong Gate (`sdf_compile.RAIL_PIN`, §24.8) and Jie Ting (`RAIL_CROSS`, §26.1). S24 / S25 / S27 are built in §27 (air > 120: 88 → 2, 31 → 3, 73 → 18), not installed. S27's installed Opl2 also lacks §24's rail_rise (§27.4). Still open:
  - S27: the plateau rails beside bridges 98 / 100 (excluded by `RAIL_DECK_PAD`), the cliff tops 300 / 301 / 303, and the stair site at (30,500-31,500, 12,500-13,500);
  - S24: the ramp fence 580 (its pin is shut by `RAIL_PIN_OPEN`);
  - S25: 462 / 465;
  - the slope-variant mismatch (§24.5).
- `Opl2` structure group ids: half come from ACT/POIN; the source of the rest is unknown (§6.3).
- The `Opl2` header word at +8 (not a section offset; copied from the donor).
- Tong Gate `step2` (1174): the PC has `step2` handling only for maps 2 and 12, hard-coded in `FUN_004825e0`. `S26-step2.bin` is built anyway (§9.3).
- **Cells and logic (§9):**
  - BurnedCell bits 4, 5, 6 and 7: what each gates (bits 1 and 2 are the object floor and wall gates, now derived from `Coll`).
  - SoukaArea: what the zero cells mean. They correlate with the water maps (3, 6, 7, 21); the new maps ship all 1.
  - STEP code meanings. The (layer mask → code) table (0.81) could re-derive step once the ground is re-painted.
  - ~~SDF diagonals~~: done; `sdf_compile.py` sets 0x2000 from the PS2 walk codes 2/3 (§8).
  - ~~The slope refinement of SlopeCell needs PC-quality heights~~: the stock "steep cells" are the PS2 `slop` grid (§18.2; NoEnter ∪ slop scores 0.976). The new maps keep SlopeCell = NoEnter until the DLL drops the PC 38° slide term on maps 24-28 (§18.4). Superseded by §22: SlopeCell = NoEnter ∪ `slop` outside a 3-cell shore band, built but not installed.
  - The PS2 vertex alpha bit 7: set on most cells; meaning unknown.
  - The Act table, and how gimmickpac records reference it. Map 26 (Tong Gate) has its Act table (§17), map 27 (Ru Xu Kou) its ships and rockslide (§21). Map 28 (Jie Ting) has its rockslides and cavalry blockade (§25; built, not installed). The live records of map 24 (Jiang Dong: four boats, §25.6) still reference the empty Act form, so they are not installed. Jie Ting's summit fire (PS2 global Acts 0 / 1; PC lead: kind 0x44 on 68xx groups, §25.5) is not built.
  - Minimap: ~~the base glyphs~~ built (§19); gimmick glyphs (ships, siege objects) are still not drawn on the new maps.
  - stages.md says `FUN_004674d0` loads `stageNN-Slope.celbin`. It does not (§9.2): no code computes archive id 0x298 + map.

## Finer hills (2026-12-26, `tools/stage/hills.py`)

Report by the author: hills, mountains and buildings of the added maps look like their lowest quality from a short distance on.

- **Not the reason:** building textures (sizes, mips), H / M / L models and the draw distance are like stock (Ultra holds H to 30,000); near ground and far picture differ in brightness and contrast no more than on stock maps 1, 4, 9, 10, 11; both mesh levels are the full grid.
- **The reason:** the shape. Second difference of the heights along x on slopes, median / mean: stock 1, 4, 9, 10, 11 = 81-119 / 140-325, ours 2-4 / 43-73. `ps2_heightfield` puts every point between two PS2 points on the straight line, so the hills keep the PS2's 500-unit mesh.
- **What KOEI did on the 23 regular maps** (measured on 1, 4, 9, 11 outside the walkable ground): even points = the PS2's heights; edge points = middle + 0.176 x curvature along + 0.031 x across + a bump of 59 (standard deviation, two-sided exponential, neighbours independent, r < 0.1); centre points = mean of the corners + 1.884 x (mean of the edge points - mean of the corners) + 43.
- **`roughen`** does the same on maps 24-28, only where the point lies more than one cell from walkable ground (NoEnter other than 1) and from the box of every placed object, growing over two cells, and less on flat ground. Bumps come from the place (hash), so builds repeat. 20,000-26,000 points a map move, half of them by less than 42, at most 204. `stage_logic.py` calls it when it writes the final `stageNN.sdf`; `extracted/port/stage/sdf` keeps the plain one, and the layout and cell tools read that.
- **`take`** (`tools/ps3/stage_ground.py`, maps 24-27) uses the hills of Empires instead: height offset -3 / -4,001 / -4,000 / -2 (median near the field), growing over seven cells, not around Empires' holes. The two agree near the field (median 3-56 units within three cells) and part in the mountains (up to 6,500).
- Result, same measure: 24 51 / 86, 25 55 / 105, 26 46 / 97, 27 40 / 95, 28 42 / 82 (first build, before the kept border went from two cells to one).
- Unchanged: walkable heights (25 and 27 are rounded anew by up to 1.9 units, their scale grew with the peaks), diagonals, triangle lists, cells, objects.
- [open] Seen only as shaded relief, not in the game.

## Horizon (2026-12-26, `tools/stage/horizon.py`)

The far terrain (`stageNNfar.sdf` 128 x 128 cells of 2,000 units, `stageNNfar.g1t`) of the regular maps, now for three added ones.

- **Sources:** Tong Gate (26) = map 11's heights, Ru Xu Kou (27) = map 5's (the Empires files 1508 + k are byte-equal to Empires' own for those maps). Without Empires both files come from the player's PC game (`stage_logic.py`); with it (`stage_ground.py`) the textures are Empires', and He Bei (25) gets its own terrain. Jiang Dong (24) has only a filler (`SDFC0040`), Jie Ting (28) nothing.
- **Height:** He Bei and Tong Gate lie 4,000 higher here than in Empires, so their far terrain is raised by 4,000 (new scale, still 12 bits).
- **Strips:** Empires' lists use restart marks. `stitched` turns them into the PC's form: last point, first point, first point again when the length is odd. On maps 1, 4, 5, 8, 11 all 24 lists come out byte-equal to the PC's.
- **DLL (`ps2maps.cpp`):** F-FARSDF 0x49891C, F-FARG1T 0x4987D4, Z-FARG1T 0x4987AA; `g_far` is set when both files are there. The far terrain is centred on the map by the game (0x498740), and ignores the ground detail radius.
- Far minus near height along the map's edge, 10 / 50 / 90 %: 25 -7,255 / -3,240 / -1,080, 26 -8,488 / -6,496 / -3,051, 27 -9,010 / -7,317 / -4,936; stock 11 -7,799 / -5,643 / -2,789, stock 5 -5,817 / -809 / -198.
- [open] Not seen in the game.
