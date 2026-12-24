# Map extension: PC maps 24-28 (PS2 maps 23-27)

Status: **wired, off by default, static only.** DllMain calls `InstallPs2Maps([Content] ps2_maps)` before `InstallPs2Content()` (0 off, 1 verify sites, 2 on), and the ps2content diff of §1 is applied. The data is installed with `tools/stage/install_new_maps.py`; the six scenarios on new maps come from `tools/scenario/ps2_to_pc.py --new-maps` (victory type 7 in PS2 52 is mapped to 0 with entry 3 as entry 0). Nothing has been run in game.

Related documents:
- `ps2_maps.md`: the data side (files, transforms, the files under `extracted/port/stage_maps/ps2_KK/`).
- `engine_extension.md`: phase 1 (scenarios, rows) and the id rules.
- `stages.md`: the per-map archive families.

Confidence tags: **[high]** means read from the code or data and cross-checked. **[med]** means read, but part of the meaning is inferred. **[low]** means a guess or a choice without evidence.

## 1. Ids and the scenario side

**Id rule.** PC map `0x17` is the live "no map" value [high]. FUN_00404180 stores it at 0x4041A8 (`mov [esi+0x6AC],0x17`). Under the rule shared with ps2content.cpp, PS2 map k ≥ 23 therefore becomes PC map k + 1, and PC 23 is never a battle map:

| PC | PS2 k | Battlefield | Data folder | Donor (where there is no PS2 value) |
|---|---|---|---|---|
| 24 | 23 | Jiang Dong | ps2_23 | 9 (Jing) |
| 25 | 24 | He Bei | ps2_24 | 1 (Hu Lao) |
| 26 | 25 | Tong Gate | ps2_25 | 4 (Guan Du) |
| 27 | 26 | Ru Xu Kou | ps2_26 | 10 (He Fei) |
| 28 | 27 | Jie Ting | ps2_27 | 11 (Ding Jun) |

The donors are the terrain donors of `ps2_maps.md` §8.5, and the data agent used the same ones (for example, `stage26.g1t` is a copy of `stage04.g1t`).

**ps2content `kNewScn` check: confirmed.** The new-map scenarios are 51→24, 53→25, 54→26, 57→27, 58→28 and 59→28, with battles 25-29. This matches the rule above, and the battlefield names match the table.

**The one change ps2content needs (NOT applied; the main session decides).** Phase 1 hides every scenario on map ≥ 24 in two places:
- `ScenarioPlayable` returns `n.map < kFirstNewMap && ...`.
- `RegisterScenarioFiles` skips `map >= kFirstNewMap`.

Minimal diff, with `Ps2MapPlayable` declared in game.h:
```
-  return n.map < kFirstNewMap && g_scn_file[s] >= 0;  // phase 2 lifts the map test
+  return (n.map < kFirstNewMap || Ps2MapPlayable(n.map)) && g_scn_file[s] >= 0;
-    if (kNewScn[s - kFirstNewScenario].map >= kFirstNewMap) continue;  // phase 2
+    // (line removed: the files of new-map scenarios register too; ScenarioPlayable gates them)
```

Call order in DllMain: `InstallPs2Maps(stage)` must run **before** `InstallPs2Content()`, because ScenarioPlayable reads its result. Both must run before the BIN is first opened, which is true of everything in DllMain today.

Battle ids 25-29 are handled by `src/game/ps2battles.cpp` (docs/re/battle_ids.md), installed with the same `ps2_maps` value. Without it the banner bounds at 0x571F24/0x571FC4 skip the load, the banner slot stays NULL and the loading screen crashes; with it a missing `mods\ps2\ui\battle\btlNN_e.lzp` falls back to a donor battle's banner.

## 2. Inventory of map-indexed code

Map sources: flow `0x775018+0x6AC` (FUN_00404110) and battle params `FUN_00528700()+0x10` (block 0x767070, copied by FUN_00528770). The search combined these methods:
- immediate scans for every family base (stages_imm.py);
- xrefs of both map sources;
- disp32 scans of the tables;
- the decompile.

Readers that keep the map in a register across a long function were followed by hand. Coverage of FUN_00528700 readers is therefore **[med]**: a reader that receives the map through a parameter chain may have been missed.

**Counts:**
- 35 archive-id computations in 27 families. 25 are patched; 10 are left alone with a stated reason.
- 12 per-map exe tables. 9 tables (13 operands) are relocated. 3 were left alone: the gimmick names (bounded), and the minimap rect and position tables (new maps reuse stock rects; see §2.2). The two minimap tables were moved on 2026-12-18 for the base glyphs (ps2_maps.md §19).
- 4 unbounded stack, file or struct tables. All 4 are patched.
- 7 bounded functions or switches. 1 is patched.
- 0 map-keyed save fields found.

The verification script also confirmed that no other `.text` operand, and no aligned `.rdata`/`.data` pointer, points into a relocated table (§6).

PS2 offsets in this document (for example "ELF 0x28F4F0") are **file offsets** in `extracted/ps2_disc/SLUS_217.74`, not VAs.

### 2.1 Archive-id computations (entry = base + map)

"Now" is what an unpatched exe does for map ≥ 23. base + 24..28 is another family's file, for example:
- alg 0xFC + 24 = 0x114 = `sun.g1t`;
- sndstg 0x385 + 24 = 0x39D = an action shader;
- WinCamera 0x605 + 24 = 0x61D = item/effect files.

| Site | Bytes | Family (base) | Registers | Patch |
|---|---|---|---|---|
| 0x5611EC | `05 9B 00 00 00` | mm 0x9B | eax = map | F-MM |
| 0x429D78 | `81 C1 B2 00 00 00` | area 0xB2 | ecx = map arg | F-AREA |
| 0x45EF50, 0x45F520 | `05 FC 00 00 00` | alg 0xFC | eax = flow map | F-ALG1/2 |
| 0x492F06 / 0x493032 / 0x493156 / 0x49324B / 0x493347 | `81 C6 imm32` | ModelH 0x13F / M 0x156 / L 0x16D / C 0x184 / R 0x19B | esi = map; then `call 0x402700` (size, ESI = id), then 0x4026A0 | F-MODELH..R |
| 0x49FF76 | `8D 8F B2 01 00 00` | Model.g1t 0x1B2 | lea ecx,[edi+], edi = map | F-MODELG1T |
| 0x49FFFD | `8D 8F 3C 02 00 00` | stageNN.g1t 0x23C | same | F-GROUND |
| 0x4A0031 | `8D 8F 53 02 00 00` | stageNNlow.g1t 0x253 | same | F-LOW |
| 0x48AF5E | `05 C9 01 00 00` | Opl2 0x1C9 | eax | F-OPL2 |
| 0x48B062 | `05 E0 01 00 00` | Opl2w 0x1E0 | eax; reached only when water ≠ 0 | F-OPL2W |
| 0x492D54 | `05 F7 01 00 00` | Coll 0x1F7 | eax | F-COLL |
| 0x497EEF | `81 C6 0E 02 00 00` | sdf 0x20E | esi | F-SDF |
| 0x497EC3 | `8B BC 88 58 2B 00 00` | sdf size, folded: `[eax+ecx*4+0x2B58]`, ecx = map·5 | | Z-SDF |
| 0x48261D | `8D 87 81 02 00 00` | NoEnter 0x281 → [0x75C440]+0 | edi = map (FUN_004825e0) | F-NOENTER |
| 0x482637 | `8D 8F AF 02 00 00` | SoukaArea 0x2AF → +4 | | F-SOUKA |
| 0x482657 | `8D 97 C6 02 00 00` | BurnedCell 0x2C6 → +0x10 | | F-BURNED |
| 0x482677 | `8D 87 DF 02 00 00` | SlopeCell 0x2DF → +8 | | F-SLOPECELL |
| 0x482693 | `8D 8F F8 02 00 00` | step 0x2F8 → +0x18 | | F-STEP |
| 0x4CF351 | `8D 86 6E 03 00 00` | Act 0x36E | esi = map | F-ACT |
| 0x4CF3A0 | `8B 94 88 D8 46 00 00` | Act size, folded (`>>2` = record count) | ecx = map·5 | Z-ACT |
| 0x4EE274 | `05 05 06 00 00` | WinCamera 0x605 | eax | F-WINCAM |
| 0x49891C | `81 C6 25 02 00 00` | far sdf 0x225 | far flag = 0 for new maps, never reached | none |
| 0x4987D4 + 0x4987AA | `81 C1 6A 02 00 00`, `8B B4 88 88 32 00 00` | far g1t 0x26A (+ folded size) | same | none |
| 0x59A01B / 0x59A022 | `83 F8 16 77 61` / `8D B0 85 03 00 00` | sndstg 0x385 | bound: map > 22 skips the load, leaving [obj+0x98] null; the per-frame update reads it at 0x59A61D (crashed in game, 2026-12-13) | X-SNDSTG: clamp to map 22, which ships the same 24-byte empty file |
| 0x4826AB.. | `83 FF 02 75 51` (cmp edi,2; jne), `68 DD 02 00 00` / `68 F6 02 00 00` / `68 0F 03 00 00` at 0x4826B6/D0/EA; map 12 likewise | _2 cell variants and step2, maps 2 and 12 only | | none (`S26-step2.bin` is never loaded) |
| 0x48B8C0, 0x48B8D2, 0x48CE58, 0x48CE70, 0x48D325 | `8D 8E 4A 03 00 00`, `8D 8E 38 03 00 00`, `8D 8E 26 03 00 00`, `8D 8E 14 03 00 00`, `05 5C 03 00 00` | briefing BrGround/BrBase/HeightMap | gates 0x48B8B3 `83 FE 11`, 0x48CE51 `83 FE 11 77 39` | X-BRIEF 0x48B8AD (`S_BRIEF`): a new map with its five `mods\ps2\stage\briefing\S##-*` files is served through entries base + 1 (Hu Lao Gate) and esi = 1; otherwise esi = donor (its full stock set). See ps2_maps.md §10 [med] |
| (ps2content) | | scenario 0xC9 + s | K-SCNFILE | ps2content |
| none | | stageNN-Slope.celbin 0x298 | **no code computes it** | none |

### 2.2 Per-map exe tables

| Table | Operands (VA: value) | Meaning | Rows 24-28 | Now (map ≥ 23) |
|---|---|---|---|---|
| 0x74EB44 u8 | 0x49029A | water → stage+0x27FC0, gates the Opl2w load | 0 | reads the far table (map 25 → 1: loads Opl2w at the alias) |
| 0x74EB5C u8 | 0x491822, 0x492CA7, 0x498CF2 | far ground | 0 | reads 0x74EB74 (25, 26, 28 → 1: loads far files at aliases) |
| 0x74EB74 u8 | 0x4902E3 | → stage+0x2B56C | donor's | |
| 0x74EB8C u8 | 0x490316 | → stage+0x2B56D/E | donor's | |
| 0x74EBA8 u32 | 0x49035F | picks one of the floats 0x715AD4 / 0x715A3C / 0x715AD8 | donor's [low] | |
| 0x715660 f32 | 0x4F4299 | all 0.6 (FUN_004f4170) | donor's (0.6) | |
| 0x753B70 row 0x1C | 0x5611CD | minimap {n gimmick glyphs, n base glyphs, map rect, first gimmick rect, first base rect, f32 W, H} | (0, 0, R, R+1, R+1, W, H) with a stock rect R (below) | garbage |
| 0x713910 rect 16 B, 272 entries | 0x56148B, 0x561A36 (+0), 0x561A30 (+4), 0x56153E, 0x5616D5 (+6) | minimap rects {0, sub, x, y, w, h, tw, th} | **moved 2026-12-18** (T-MMRECT, 272 + 100 entries): map rects still reuse stock ones; base glyphs appended past 271 (ps2_maps.md §19) | |
| 0x7655E8 f32 x, y per rect (.bss) | 0x5614A6/B4/BE/DC (index = row's map rect `c`), 0x56152F, 0x5616B9, 0x561902, 0x561957/5E, 0x56198A/91 (glyph loops) | screen position of each rect; filled entry by entry by a static initializer (0x6D9A23 writes 0x7655E8/EC, then 0x765620..) | **moved 2026-12-18** (T-MMPOS): the stock 272 are copied from the exe at every minimap load (after the static initializer), the new glyph positions follow (ps2_maps.md §19) | |
| 0x715DD8 f32[3][3] | 0x42908E (+0), 0x4290A1 (+4), 0x4290AF (+8) | gate positions (FUN_00429050) | PS2 ELF 0x2AF2D0 with y negated: 25 = {(19500, 7550, 19919)}, 26 = {(16500, 8100, 40081), (23500, 8100, 40081)}, others 0 [high] | garbage |
| 0x720050 2 × 14 B | 0x5392CF (=0x720052) | gimmick areas {s16 kind (78 = none), a, x0, z0, x1, z1, cond} (FUN_00539220, no bound) | 2 × none (copy of map 1) [med] | garbage |
| 0x750888 char*[2] | 0x54BB8B | gimmick names; bound 0x54BB6D `83 F8 17` + jl → 0x71E1FB default | not moved: default string | default string |

**Minimap rects.** The map rect index `c` indexes both 0x713910 and 0x7655E8. The second table is runtime-initialised `.bss` with one hard-coded store per entry, so it cannot be extended, and **new rects 272-276 (the `minimap.py` contract) would not work**. Each new map instead uses a stock rect of the same size and texture [high for the indexing, med for the position meaning]:
- 24 and 26: rect 135 (320×256 in 512×256);
- 25: rect 261 (256×256 in 512×256, map 20's);
- 27: rect 270 (256×320 in 256×512);
- 28: rect 15 (320×320 in 512×512).

**Data side: `mm25.lzp` must be a 512×256 texture** with the map at texel (0, 0), like stock maps 0, 2, 15 and 20. The current file is 256×256, so map 25's minimap would sample a wrong region until it is rebuilt. The other four textures already match.

Values per map (W×H cells / TW×TH texture of the current files), taken from the NoEnter headers and the mmNN.png sizes:
- 24: 320×256 / 512×256
- 25: 256×256 / 256×256
- 26: 320×256 / 512×256
- 27: 256×320 / 256×512
- 28: 320×320 / 512×512

These match `tools/stage/minimap.py`'s contract.

For 0x74EB74 / 0x74EB8C / 0x74EBA8 / 0x715660 / water / far there is no PS2 counterpart. The PS2 "water" candidate found during the search diverges from the PC table from index 15 on, so it is not a match.

### 2.3 Tables with no bound: stack, struct, loaded file

| Site | Bytes | What | Patch |
|---|---|---|---|
| 0x58FE3A | `8B 80 AC 06 00 00` | FUN_0058fc90: 4 flags per map in a stack array `[esp+map*4+4..7]` | X-FLAGS4: map → 0 (map 0 flags are all 0; PS2 table ELF 0x276210 gives 0,0,0,0 for k 23-27) [high] |
| 0x54A13C | `8B 58 10 0F 5A C8` | FUN_00549ef0: float pair per map `[esp+ebx*8+0x9C/0xA0]` | X-PAIR: ebx → donor [low; meaning of the pair not traced] |
| 0x54123E | `8D 04 80 8D 34 C3 6B F6 2B 03 F7` | gimmickpac reader 1 (FUN_00541230): record (k + map·40)·0x2B in the loaded object | X-GIM1: DLL buffer |
| 0x541399 | `8D 34 D0 6B F6 2B 03 F7` | reader 2 (FUN_00541350), edx = map·5 | X-GIM2: DLL buffer |
| 0x4902BB | `C6 84 3E 18 80 02 00 01` | `byte [stage+0x28018+map] = 1`, but +0x28018 is a two-entry per-viewport array: stock maps 2-22 already write past it (12-16 into viewport 0's 5-slot cache at +0x28024, 17-21 into its "touched" bytes at +0x28029); 24-28 would reach the dword array at +0x28030 | X-STAGEBYTE: write only for maps 0-1 (since 1.0.2; was index 22). engine_fixes.cpp applies the same rule when ps2maps is off |

**gimmickpac.** This answers the data agent's question.
- **Loading.** Archive entry **0x11** (`common/gimmickpac.bin`) is loaded by FUN_00541180 through FUN_00520e20 (`push 0x11`). The loader copies exactly 0x17 sub-files (`lea ebx,[edi+0x17]` at 0x5411D0) of 0x6B8 bytes to object+0. The object continues with bitmasks at +0x9A88 / +0x9A8C.
- **Indexing.** Both readers index by the **battle map id** `FUN_00528700()+0x10`, as record `(k + map·40)·43`. Reader 1 (FUN_00541230) uses it directly. Reader 2 (FUN_00541300) stores it in a stack local at 0x541340 and reloads it at 0x54137A.

So a 29-record pack cannot work: records 23+ are never copied, and map 24+ reads past the object. This contradicts "Append 5 sub-files" in `ps2_maps.md`. The DLL instead reads `mods\ps2\common\gimmickpac-NN.bin` (1,720 B, one sub-file) into a buffer. If the file is missing, it uses all 0xFF, which means "no gimmick". **Do not install the 29-record `gimmickpac.bin` as `mods\common\gimmickpac.bin`**; it is not needed.

**Act ↔ gimmick link.** This answers the data agent's item 4 [high for the code, med for the meaning].
- Reader 2 takes byte 0 of the gimmick record. If it is not 0xFF, it calls FUN_004cf3c0 with ecx = [0x75C4AC], the Act object, and eax = that byte.
- FUN_004cf3c0 linearly searches the Act records (ptr at +4, count at +8, 4-byte records {id, action, a, b}) for that id. When found, it runs action `< 0x14` through FUN_004cb560, or `0x40..0x4D` through a second path.

With the 16-byte empty Act (count 0), the search finds nothing and returns 0. **The live gimmick records of maps 24, 26 and 27 then trigger nothing, and nothing crashes.** To make Tong Gate's gates work, `S26-Act.bin` needs records whose id equals the gimmick records' byte 0.

### 2.4 Bounded functions and switches

| Function | Bound | Map ≥ 23 now | Patch |
|---|---|---|---|
| FUN_0049bfc0 env set (switch) | 0x49BFC0 `83 F8 16 77 3D` | returns 0 | K-ENV: the call at 0x49C0AD goes to EnvThunk, which returns the PS2 values 8, 7, 3, 5, 0 (ELF u32 table 0x28F4F0, k 23-27). The PS2 rows 0-22 equal the PC switch results (jump table 0x49C008) on 23 of 23 maps, and all 5 values are results the PC switch can return [high] |
| FUN_00591900 (stage SE) | 0x591930 `83 F8 16 0F 87 51 01 00 00` | skipped | none. PS2: SE 14 ×5 (ELF 0x276410), flags 0,0,0,0,1 (0x276480); optional later |
| FUN_00598300 | 0x5983DD `83 F8 16` (`pop esi`, then ja) | skipped | none |
| FUN_00585060 / FUN_00585100 | 0x585073 `83 F8 17` … 0x585089 `73 6B`; 0x585116 `83 F8 17` … 0x585132 `73 50` | default colour | none |
| sndstg (0x59A01B), gimmick names (0x54BB6D) | see above | skipped / default | none |
| briefing (0x11 gates 0x48B8B3, 0x48CE51) | see above | own set via host map 1, or donor | X-BRIEF |
| map-specific compares: FUN_00485210 {6, 8, 11, 16}, 0x52B035 (12), FUN_004825e0 (2, 12), several `cmp 0x7/0xC/0x13/0x14/0x16` | | not taken | none: the true map is kept in every register, so these stay "not that map" |

**BurnedCell** (data agent item 5): bit 3 marks water cells, and FUN_00485210 returns the water height for them. The all-zero `S##-BurnedCell.bin` and water = 0 agree. The walk-code readers FUN_004828e0 and FUN_00482b00 read the cell tables that FUN_004825e0 loaded (through [0x75C440]). They do not index by map, so they need no patch.

**Cell loader** (data agent item 1): FUN_004825e0 fills [0x75C440] as +0 NoEnter, +4 SoukaArea, +8 SlopeCell, +0x10 BurnedCell, +0x18 step. These are sites F-NOENTER … F-STEP. The `_2` and step2 variants are loaded only for maps 2 and 12, so `S26-step2.bin` is never read.

### 2.5 Save and UI

- No save field keyed by map was found [med]. The scenario → map link is the exe table 0x716A94, which ps2content relocates (`SCN_MAP`).
- Free mode and the story select reach a map only through a scenario.
- The encyclopedia and gallery were **not** traced for map ids [low]. They show characters and movies, and no map-id read from them turned up in the xrefs of the two map sources.

## 3. Design

### 3.1 Files: host-slot repoint

Every family keeps one **host entry**, base + 22 (`kHost`). 22 is chosen because FUN_004825e0 loads extra files for maps 2 and 12. Each id computation in §2.1 jumps to a generated stub, which calls `SiteHook(site, &pushad_frame)`:
- **Map 24-28 with every required file registered:** point `entry[base+22]` at the virtual file ({size, virtual offset, zsize 0, chunk 0}, with `loaded_size` left as it was, which is the form loose_files and ps2content's K-SCNFILE use) and return 22.
- **Map 0-22:** if this family's host entry is repointed, restore the saved original, then return the map.
- **Map 23 and out-of-range values:** unchanged (vanilla behaviour).
- **New map with files missing:** return the donor map. This is reachable only in a narrow case: every required file was **registered** (so `Ps2MapPlayable` is true and the scenario is offered), but loose_files dropped one at the first BIN open for lack of virtual address space. The battle then mixes the donor's files with the new map's table rows. A map with a file missing at startup is simply not offered. The fallback is logged once per map.

Why this design:
1. **Size reads happen outside the read call.** FUN_00402700 reads the size before the read, FUN_004a0070 reads it after, and two reads are folded (`[eax+ecx*4+disp]`, ecx = map·5; these are patched as Z-SDF and Z-ACT). A per-call swap would serve the wrong size.
2. **The entries stay valid for the whole battle**, for FUN_0049ff50's release and reload.
3. **No id-level remap in FUN_00402270**, because base + 24..28 are real files of other families.

The true map stays in every register, because the `lea` sites write only the destination and the `add` sites only their own register. That keeps every `cmp map, N` (§2.4) and every relocated table reading the true row.

**Stub shapes:**
- `kSet`: the original instruction is dropped and the hook computes the result.
- `kTemp`: the source register is replaced for the replayed instruction, then restored.
- `kPost`: the instruction is replayed first, then the register is edited.

Every stub does `pushfd; pushad`. HookEntry also saves xmm0-7, because the stubs sit inside SSE code. The C code inside a cave is integer-only and compiled with `/arch:IA32`, so x87 state is untouched.

### 3.2 Naming table (the contract with the data side)

Virtual files are read from `<game>\mods\ps2\` + the archive path, with NN = PC map 24-28. ScanMods skips `mods\ps2\`, so these files never replace a stock entry.

| Kind | Archive id | Archive path | Virtual path | Data agent file | Required |
|---|---|---|---|---|---|
| minimap | 0x9B+m | ui/minimap/mmNN.lzp | `mods\ps2\ui\minimap\mmNN.lzp` | mmNN.lzp | yes |
| area | 0xB2+m | area/areaNN.bin | `mods\ps2\area\areaNN.bin` | areaNN.bin | yes |
| alg | 0xFC+m | algo/algNN.bin | `mods\ps2\algo\algNN.bin` | algNN.bin | yes |
| objects H/M/L/C/R | 0x13F/0x156/0x16D/0x184/0x19B+m | stage/obj/SNN-ModelX.bin | `mods\ps2\stage\obj\SNN-ModelX.bin` | yes | yes |
| object textures | 0x1B2+m | stage/obj/SNN-Model.g1t | `mods\ps2\stage\obj\SNN-Model.g1t` | yes | yes |
| Opl2 | 0x1C9+m | stage/obj/SNN-Opl2.bin | `mods\ps2\stage\obj\SNN-Opl2.bin` | yes | yes |
| Opl2w | 0x1E0+m | stage/obj/SNN-Opl2w.bin | `mods\ps2\stage\obj\SNN-Opl2w.bin` | not built | no (water = 0) |
| Coll | 0x1F7+m | stage/obj/SNN-Coll.bin | `mods\ps2\stage\obj\SNN-Coll.bin` | yes | yes |
| ground sdf | 0x20E+m | stage/ground/stageNN.sdf | `mods\ps2\stage\ground\stageNN.sdf` | yes | yes |
| ground g1t | 0x23C+m | stage/ground/stageNN.g1t | `mods\ps2\stage\ground\stageNN.g1t` | yes | yes |
| ground low | 0x253+m | stage/ground/stageNNlow.g1t | `mods\ps2\stage\ground\stageNNlow.g1t` | yes | yes |
| NoEnter | 0x281+m | stage/cell/stageNN-NoEnter.celbin | `mods\ps2\stage\cell\stageNN-NoEnter.celbin` | yes | yes |
| SoukaArea | 0x2AF+m | stage/cell/stageNN-SoukaArea.celbin | `mods\ps2\stage\cell\stageNN-SoukaArea.celbin` | yes | yes |
| BurnedCell | 0x2C6+m | stage/cell/SNN-BurnedCell.bin | `mods\ps2\stage\cell\SNN-BurnedCell.bin` | yes | yes |
| SlopeCell | 0x2DF+m | stage/cell/SNN-SlopeCell.bin | `mods\ps2\stage\cell\SNN-SlopeCell.bin` | yes | yes |
| step | 0x2F8+m | stage/cell/SNN-step.bin | `mods\ps2\stage\cell\SNN-step.bin` | yes | yes |
| Act | 0x36E+m | stage/action/SNN-Act.bin | `mods\ps2\stage\action\SNN-Act.bin` | yes (empty form) | yes |
| WinCamera | 0x605+m | action/location/WinCameraNN.bin | `mods\ps2\action\location\WinCameraNN.bin` | yes | yes |
| gimmick records | (0x11, sub-file m) | common/gimmickpac.bin | `mods\ps2\common\gimmickpac-NN.bin` (1,720 B, read by the DLL) | yes | no (0xFF) |
| sndstg | 0x385+m | not loaded (bound) | none | built, unused | none |
| Slope.celbin, step2, far | | never loaded for 24-28 | none | built, unused | none |

Installing the data: copy `extracted/port/stage_maps/ps2_KK/<file>` to `DW6 PC\mods\ps2\<archive path dir>\<file>`. This is the user's step; nothing here writes under `DW6 PC\`.

**Virtual space.** loose_files serves virtual files between the BIN end (0x668A9000, 1,720,356,864 bytes) and 0x7FFFF800. That leaves about 427 MB for **all** appended overrides together. The last `DW6 PC/dw6overhaul.log` shows a single appended override (5.8 MB); in-place overrides use no space.
- One new map is about 50 MB (S26: 24.8 MB Model.g1t, 11.9 MB ground g1t, 5.6 MB low, 6.4 MB ModelH, …), so the five maps take about 264 MB (measured on the ps2_23..27 folders).
- Other appended loose mods (`DW6 PC\mods` is 8 GB) compete for the same space. An override that does not fit is logged ("no address space left") and dropped.
- A dropped required file makes the map "incomplete", and the battle falls back to the donor.

### 3.3 Table values for 24-28

These are set in `BuildTables()`. Rows 0-22 are copied from the exe at install, and row 23 copies row 0.
- water = 0, far = 0;
- EB74 / EB8C / EBA8 / 715660 = the donor's;
- minimap row (0, 0, R, R+1, R+1, W, H) with the stock rect R of §2.2;
- gate rows from PS2;
- gimmick areas none;
- env = PS2;
- flags 4 = map 0's (all 0);
- stack float pair = donor's;
- gimmick records from file.

## 4. Site table (as in `ps2maps.cpp`)

31 code sites and 13 operands. Every byte string was read from DW6_WIN.exe.

| Name | VA | Len | Mode | Notes |
|---|---|---|---|---|
| F-MM .. F-WINCAM (23) | §2.1 | 5-6 | kSet | dst = base + Resolve(src) |
| Z-SDF, Z-ACT | 0x497EC3, 0x4CF3A0 | 7 | kTemp ecx | ecx = Resolve(ecx/5)·5 for the replayed load |
| X-STAGEBYTE | 0x4902BB | 8 | kTemp esi | new map → 22 [med] |
| X-FLAGS4 | 0x58FE3A | 6 | kPost eax | new map → 0 |
| X-PAIR | 0x54A13C | 6 | kPost ebx | new map → donor [low] |
| X-GIM1 | 0x54123E | 11 | kSet | esi = record; eax = map·5 |
| X-GIM2 | 0x541399 | 8 | kSet | esi = record |
| K-ENV | 0x49C0AD | 5 | call rel32 | → EnvThunk (vanilla FUN_0049bfc0 for others) |

Operands: T-WATER 1, T-FAR 3, T-EB74 1, T-EB8C 1, T-EBA8 1, T-715660 1, T-MINIMAP 1, T-GATE 3, T-GAREA 1.

**Stages** (`InstallPs2Maps(stage)`):
- 0: off.
- 1: verify every site and operand, then log and patch nothing.
- 2: registers the virtual files, builds the tables, generates the stubs, relocates and patches.

A single mismatch disables everything. `Ps2MapPlayable(map)` is true only at stage 2, with every required file of that map registered.

## 5. Risks and open points

1. **Untested in game.** The whole host-slot idea rests on the static reading that every read of a per-map entry goes through one of the patched sites [med]. An unpatched read would serve map 22's file.
2. The **HDD cache path** (flag 0x767590, "%04d" files keyed by id) would cache base + 22 under one name. The flag was never seen set [med].
3. **Briefing:** the gates (`cmp esi,0x11`) are passed by serving the new set through map 1's entries (X-BRIEF, ps2_maps.md §10). Without the five files a new map shows its donor's briefing terrain. Untested in game [med].
4. **Gimmicks do nothing** until the Act files carry matching records (§2.3). The gimmick-area table rows are "none": PS2 PC-26 has kind 71, which no PC map uses [med].
5. X-PAIR and the EB74 / EB8C / EBA8 rows are donor guesses [low]. X-STAGEBYTE writes map 22's byte [med].
6. **Minimap** has no base or gimmick glyphs (counts 0), like maps 18, 19, 21 and 22 [med]. Map 25 needs a 512×256 `mm25.lzp` (§2.2).
7. **Virtual space** (§3.2).
8. Battle ids 25-29 and banners: a ps2content dependency (§1).
9. **Threading:** Resolve holds an SRW lock. Two threads loading the same family for different maps at the same moment would race on the host entry. That case was not seen [low].

### 5.1 Virtual address space (2026-12-13)

Virtual files sit past the BIN end, below `kVirtualLimit` (loose_files.cpp; 0x7FFFF800 at the time, see the update below), after every loose override that does not fit its slot. Measured on the current `DW6 PC\mods`: the BIN is 1,640.7 MB, 20 appended overrides take 232.6 MB (the ported voice bank alone is 214.2 MB), so **174.6 MB** is left. The five maps need 252.1 MB as first built; `stageNN.g1t` and `stageNNlow.g1t` are byte copies of the donor's files, so `ps2maps.cpp` resolves those two families to the donor's own entries (`kFam.donor`), which brings the need to **168.7 MB**, a margin of about 6 MB. Any further appended override (an upscaled texture pack, a larger voice bank) eats that margin.

What happens when space runs out: the file is not placed (`mods: no address space left for virtual …` in the log); `Ps2MapPlayable` then returns false once the BIN is open (it checks placement, not just registration), so the map's scenarios are not offered, and `Resolve` logs `not placed (address space)` if a battle reaches it anyway. See the update below.

**Update (2026-12-24): the limit is now 0xFFFFF800 (4 GB less one block).** The 2 GB stop was only our own caution. The game passes SetFilePointer a pointer to a high dword of 0 (0x6106E0), which makes the low dword unsigned; the size check in FUN_00401140 compares unsigned 64-bit values, and only 0x402326 reads the entry offsets. The BIN is opened by one path (0x402181 -> FUN_00610600) and 0x6106E0 is the only seek on it; the other two SetFilePointer calls (0x6AF353, 0x6BC065) belong to the C runtime. The last block is left out because a seek result of 0xFFFFFFFF counts as an error (0x610706) and a file size of exactly 4 GB would read as 0 (0x6106C9). `tests/loose_files_test.cpp` runs the game's own reader over files above, across and right up to those positions. `[Debug] append_start_mb=2048` puts every appended file above 2 GB for a check in the game; `voice.bin` grows in place at the end of the BIN and stays below 2 GB either way. About 2 GB are free with the current mods, so the sizes in this section no longer decide what fits.

## 6. Verification done (static)

- `python -I tools/re/verify_ps2maps.py text.asm` parses `kSites` and every `Disp` from `ps2maps.cpp` itself and checks:
  - the bytes against `DW6 PC/DW6_WIN.exe`;
  - that each patched range starts and ends on an instruction boundary;
  - that no branch or call targets the inside of a patched range;
  - that no flag consumer follows a kSet site;
  - every operand value;
  - a whole-`.text` scan for other operands into the 9 relocated tables;
  - an aligned-dword scan of `.rdata`/`.data` for pointers into them.
- Result: **31 sites, 13 operands, 0 mismatches, 0 unlisted references.**
- False positives that were checked:
  - 0x45307B: bytes inside `mov [edi+0x44],0x71`. It is listed in the script.
  - 65 UTF-16 strings in `.rdata`: "r" followed by a letter reads as 0x0072xxxx. The script skips them.
- Build: `cmake --build build/x86 --config Release`, clean, with no warnings.

## 7. In-game test plan (for the user)

Before you start:
- Back up `dw6overhaul.ini` and `save_ps2.dat`.
- The save is not written by this patch, but a crash during a battle can still interrupt a save write.

1. **Wired** (done): `[Content] ps2_maps` in `dw6overhaul.ini`; `ps2_content=3` is also needed for the scenarios.
2. **Stage 1.** Start the game to the title screen. The log must show `ps2maps: all 31 code sites and 13 operands match` and `stage 1 (verify only)`.
3. **Install the data**: `python -I tools/stage/install_new_maps.py --install` (all five maps and scenarios 51, 53, 54, 57, 58, 59; `--remove` deletes exactly those files).
4. **Stage 2.** Look for these log lines:
   - `ps2maps: map 26 (...): complete, 0 required file(s) missing`;
   - one `mods: virtual ...` line per file;
   - `ps2maps: 31 sites and 13 operands patched`.
5. **First battle: scenario 54** (Tong Gate, map 26) in Free mode. Alternatively, scenario 51 (map 24). Watch for:
   - terrain shape and texture;
   - objects in place and collision with walls and gates;
   - units not walking through blocked cells (NoEnter);
   - the minimap image and the player marker on it;
   - the camera on victory (WinCamera);
   - no crash on loading or quitting;
   - after the battle, a **vanilla** battle on map 22 (Wu Zhang Plains). This checks that the host entries are restored. Wrong terrain there means a restore was missed.
6. **Missing-file check:** start once with `mods\ps2\stage\ground\stage26.sdf` removed. The log should say "INCOMPLETE", and scenario 54 should no longer be offered. Put the file back afterwards.
7. **Back out:** set the stage to 0, or remove `mods\ps2\` (new maps then report incomplete and are not offered). Stage 0 patches nothing.

## 8. Contradictions with other documents

- **`ps2_maps.md` table §5 ("Gimmicks: Append 5 sub-files") and §9 (the 29-record pack).** The loader copies exactly 23 sub-files and reads per map past them, so appending cannot work. The fix is per-map records read by the DLL (§2.3) [high].
- **Gate positions 0x715DD8 and the world transform.** PC = PS2 (ELF 0x2AF2D0) with only y negated. x and z are equal on all 6 maps that have gates, with no `z_pc = rows·500 − z` flip. For this table the rule from the 23 shared rows applies, not the world transform of `ps2_maps.md` §3 [high, 6/6].
- **`stages.md`: `FUN_004674d0` loads `-Slope.celbin` (0x298).** It does not: 0x4675C7 `lea esi,[edi+0x298]` is a struct offset, and no code computes 0x298 + map [high]. `ps2_maps.md` §9.2 already says so.
- **`tools/stage/minimap.py` and `ps2_maps.md` §9 (rect R appended past entry 271).** That cannot work: the same index reads the runtime-initialised position table 0x7655E8 (§2.2). New maps reuse stock rects instead. As a result, `mm25.lzp` must be 512×256 (stock form), not 256×256 [high].
- **Minimap rects for map 25.** No stock rect is 256×256 in a 256×256 texture; every stock 256² map uses a 512×256 texture.
