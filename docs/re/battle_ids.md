# Battle ids: PC battles 25-29 (PS2 battles 24-28)

Status: **static inventory done; fixes in `src/game/ps2battles.cpp`, wired from dllmain (`[Content] ps2_maps`), first run in game 2026-12-13/14 (banners load; the Free Mode preview was blank, fixed by C-PREVIEW/R-PREVIEW, not yet re-run). Data for the five battles built by `tools/ui/battle_banners.py` (§9).**

Related documents:
- `stages.md` §1: the three ids (scenario, battle, map) and the scenario tables.
- `engine_extension.md`: ps2content (R-SCN_BATTLE, B-BANNERLOOP, B-BLROWS/B-BLDESC, D-FREELIST).
- `map_extension.md`: the same work for map ids 24-28. Its §1 note on battle banners is corrected in §8 here.
- `story_select.md` (battle-name list in the station pack).

Confidence tags: **[high]** means read from the code or data and cross-checked. **[med]** means read, but part of the meaning is inferred. **[low]** means a guess or a choice without evidence.

Scratch scripts used for this document (Python standard library, `python -I`) were kept in the development scratch folder (`battle\`). They are not part of the repo.

## 1. Id rule and where the id comes from

PC battle `0x18` is the "no battle" value: FUN_00571da0 stores it as the banner cache's "nothing loaded" value, the Musou-finished path uses it, and the relocated scenario table pads with it [high]. Under the rule shared with ps2content.cpp, PS2 battle k ≥ 24 becomes PC k + 1. PC 19-23 are the five Challenge battles, so the new battles are 25-29 [high]:

| PC | PS2 | Name (PS2 ELF title table, file 0x2795F0) | Map (PC) | Scenarios (PC) |
|---|---|---|---|---|
| 25 | 24 | Battle of Jiang Dong | 24 | 51 |
| 26 | 25 | Struggle at He Bei | 25 | 53 |
| 27 | 26 | Battle of Tong Gate | 26 | 54 |
| 28 | 27 | Battle of Ru Xu Kou | 27 | 57 |
| 29 | 28 | Battle of Jie Ting | 28 | 58, 59 |

**Source of every battle id: 0x716A60.** A whole-`.text` operand scan for [0x716A5C, 0x716A94) finds 19 operands in 8 functions, and a scan of every section finds no data pointer to the table [high]. All 19 are the `kScnBattleSites` list of ps2content (R-SCN_BATTLE), so every battle id the game computes comes from `g_scn_battle` once ps2content is active. The value is never stored in the flow object or in the battle parameter block 0x767070. It lives only in these places:

| Reader (operand VA) | Function | Where the id goes |
|---|---|---|
| 0x420870 | FUN_00420850 | local: battle-start overview camera (§2 row 1) |
| 0x571DEA, 0x571DF5…0x571E90 (12) | FUN_00571da0 | EBP: banner load; also the ordinal loop |
| 0x5A20A6 | FUN_005a1ee0 | story-end recap chapter line (screen 8): the battle-name list 0x7135B8 and, through ECX into FUN_005a2640, the battle thumbnail table 0x712300 (19 entries; out of range for 25-29, crash; story_end.md) |
| 0x5AD545 | FUN_005ad1a0 | local `[esp+0x50]` → FUN_005718f0 (battle-name list) |
| 0x5AE398 | FUN_005ae360 | narration object `+0x6C` |
| 0x5B9AE5 | FUN_005b9a70 | Free list `+0x7C[19]` |
| 0x5BB63E | FUN_005bb600 | EAX → FUN_005ba390 (Free name sprite) |
| 0x5C27B0 | FUN_005c2750 | object `+0x13F8` → FUN_00571980 (battle-name list) |

Runtime holders of a battle id, found by following those values [high]:
- **Banner object** `[0x75C588]` (the global UI pack holder): `+0x4` btl pack, `+0x8`/`+0xC` chara packs of players 1/2, `+0x10` cached battle id (0x18 = none), `+0x14` scenario ordinal mod 4, `+0x18`/`+0x1C` cached characters.
- **Free Mode list** (FUN_005b9a70's object, reached as `[x+0x1CEC]`): `+0x28` count, `+0x2C[19]` scenario counts, `+0x7C[19]` battle ids, `+0xC8[19][4]` scenario ids, `+0x20C` current battle index, `+0x210` current scenario, `+0x78`/`+0x1F8[5]`/`+0x214` the difficulty list (not battle data; §10.2). Preview cross-fade: `+0x3EC8` previous battle, `+0x3ECC` current battle.
- **Narration object** (FUN_005ae360): `+0x6C`.
- **FUN_005c2750's object**: `+0x13F8`.

## 2. Inventory of battle-indexed code

"Today" means with ps2content active (scenarios 51, 53, 54, 57-59 yield battles 25-29) and without ps2battles.

| # | Site (VA, bytes) | What it indexes | Bound | Today for 25-29 | Covered by | Conf. |
|---|---|---|---|---|---|---|
| 1 | 0x420874 `83 F8 12` / 0x420877 `76 0C` (FUN_00420850) | `common/viewdata.bin` (archive 0x14, loaded at 0x406700 into `[0x75C424]+0x2CC`): 19 records × 0x9C, three camera segments each. Battle-start overview fly-over (CGameOverViewControl). | ≤ 0x12 | Returns 1 at once: no fly-over, the battle starts normally (same as Challenge battles). | — | [high] |
| 2a | 0x571F24 `83 FD 18 7D 44` (FUN_00571da0) | Banner release when the battle changes | < 0x18 | Skips the release: keeps whatever is in `+0x4`. | — | [high] |
| 2b | 0x571FC4 `83 FD 18 7D 1B`, 0x571FCE `8D 55 5A` `lea edx,[ebp+0x5A]`, 0x571FD2 `E8 59 0D 00 00` call FUN_00572d30 | Archive entry `0x5A + battle` = `ui/battle/btlNN_e.lzp` (90-113, 24 files) | < 0x18 | **Not loaded.** Every flow releases the banners after a battle (0x4047F7, 0x404BBD, 0x404F37, 0x4074B9: `+0x4` = 0, `+0x10` = 0x18), so `+0x4` is NULL when a battle 25-29 starts. Its users (row 2c) do not test for NULL. If the bound were simply raised, 0x5A+25..29 = 115-119 would load `ui/chara/chara01-05.lzp` as a banner. | — | [high] |
| 2c | Users of `[0x75C588]+4`: 0x5AB5E1/0x5AB645 (FUN_005ab5c0, desc 0x7137E0: texture 0, 1280×720, the loading-screen art), 0x60A76D/0x60A7DE (FUN_0060a760, same desc), 0x5558EA (FUN_005555b0, desc `0x713800 + 16·ordinal`: texture 2, force-name cell), 0x5FC566/0x5FC618 (FUN_005fc530, raw `[pack+0x10]`, Challenge code) | Banner textures | — | **Crash**: FUN_00566a20 reads `[pack+0x10]` with pack = NULL (access violation at 0x10) when the loading screen draws. The six title-strip users (desc 0x7137F0 via FUN_005503c0: 0x5B085C, 0x5F907A, 0x5FA0B8, 0x5FAEF8, 0x604FEB, 0x60A1B4) test for NULL and draw nothing. | — | [high] for the NULL read; [med] that FUN_005ab5c0 is the first one reached |
| 3 | 0x571908/0x57190C, 0x571994/0x571998, 0x5A20D7/0x5A20DF: `push 0x13` / `mov ecx,0x7135B8` | Battle-name sprite list in `ui/station_e.lzp` texture 35 (19 rows × 48 px) | none | UV row 25-29 lies past the list. | **ps2content B-BLROWS1-3 / B-BLDESC1-3**, only when the extended station pack is installed (30-row texture 40) | [high] |
| 4 | 0x5BC035 `83 F8 18`, 0x5BC047 `8B 04 85 70 FA 74 00` (FUN_005bc010) | `char*[24]` battle names 0x74FA70 (Free Mode list text) | < 0x18 | Empty string (0x71E1FB). The battle column has no name. | — | [high] |
| 5 | 0x5BAD57 `83 F8 13 0F 8D AA 04 00 00`, 0x5BAD69 `05 D8 15 71 00` (FUN_005baa20) | Free Mode preview image: 16-byte descriptors 0x7115D8 + 16·b (texture b+1 of `ui/snsel_e.lzp`, 1024×416 in 1024×512 DXT1; 19 of them) | < 0x13 | Skipped: no preview image (seen in game 2026-12-14: the Free Mode picture is blank for 25-29). The cross-fade slot's "none" value is 0x18 (0x5B9C49, 0x5BA9F8). 0x5BAD6A is the only reference to [0x7115D8, 0x711708) in the image. | **ps2battles C-PREVIEW / R-PREVIEW** (§4.1) | [high] |
| 6 | 0x5BA3A0 `50 6A 13 6A 01`, 0x5BA3A5 `B9 08 17 71 00` (FUN_005ba390; called from 0x5BB395 and 0x5BB6AD) | Free Mode battle-name sprite list: desc 0x711708 = `ui/snsel_e.lzp` texture 20 (rgba8 512×1024), 392×760, 19 rows × 40 px | none | Row 25 = v 1000-1040: past the list. Texture rows 760-1023 are empty (alpha 0, measured), so it draws blank or a sliver, depending on the sampler's address mode. | — | [high] (sampling result [med]) |
| 7 | 0x5AEF67 `F3 0F 10 0C C5 F0 44 75 00`, 0x5AEF83 `8D 04 C5 F0 44 75 00` (FUN_005aed80) | Narration map position f32[19][2] at 0x7544F0 (×`[esi+0xA9C]` scale) | none | Out-of-bounds read of unrelated constants: battle 25 reads (3.4e38, 1e-5), 26 reads (6.28, 2^-23), and so on. The Musou narration map is placed at a nonsense point. New rows 18-23 reach it (for example Cao Pi chapter 2 = scenario 53 = battle 26). | — | [high] read; [med] visible effect |
| 8 | 0x5AFB7D `8B 47 6C`, 0x5AFB95 `6A 13`, 0x5AFB9D `B9 A8 17 71 00` (FUN_005af7f0) | Narration battle-name sprite list: desc 0x7117A8 = `ui/narration/narration_e.lzp` texture 2 (rgba8 1024×1024), 240×760, 19 rows × 40 px | none | Same as row 6: past the list; rows 760-1023 are empty. | — | [high] |
| 9 | FUN_005b9a70 arrays `+0x2C/+0x7C/+0xC8` (19 battles × 4 scenarios) | Free Mode battle columns | 19 columns | Was: FreeListPost (D-FREELIST) inserted battle 25-29 only while fewer than 19 columns existed, so a progressed save never showed scenarios 51, 53, 54, 57-59. The PS2 sizes the same arrays for 24 (§10.1). | **Fixed:** §10, 32-column DLL arrays | [high] |
| 10 | 0x5558EA `0x713800 + 16·[obj+0x14]` | Force-name cell (scenario ordinal) in btl texture 2 | ordinal mod 4 | Correct once the banner loads: ordinal 0 for 51/53/54/57/58, 1 for 59. | ps2content B-BANNERLOOP (loop over 0-0x42) | [high] |

Totals: **19** reader operands (all relocated by ps2content). **10** consumer sites or families: 1 archive family, 6 exe tables or sprite lists, 1 loaded file, 1 list structure, 1 ordinal cell. **1** of them crashes today (2b/2c). **6** produce wrong or missing output (1, 4, 5, 6, 7, 8) plus the Free Mode cap (9). **2** are covered (3 only with the station pack, 10).

No other battle-indexed table was found. Every value that the 19 readers produce was followed to its users (the table above). None reaches a sound function. Per-battle BGM is not battle-indexed: the scenario's event script picks it with action 70 (`stages.md` "Battle music") [high]. Scenario-indexed data (loading text `loading_e.mes`, C-LOADTXT) and map-indexed data (briefing, `map_extension.md`) are out of scope.

## 3. What ps2content already covers

- R-SCN_BATTLE: all 19 operands of 0x716A60 → `g_scn_battle[80]` (51-63 new, pads 0x18) [high].
- B-BANNERLOOP (0x571EA2 `cmp edx,0x33` → 0x42): the ordinal loop scans the new scenarios [high].
- B-BLROWS1-3 / B-BLDESC1-3: the station-pack battle-name list, **only** when `mods\ui\station_e.lzp` is the extended pack [high].
- D-FREELIST: new battles get a Free Mode column while there is room (row 9) [high].

Nothing else in ps2content touches a battle-indexed site. The sites that were flagged as unchecked (0x571F24, 0x571FC4, FUN_005bc010) are rows 2a, 2b and 4.

## 4. Fixes

### 4.1 Drafted in `src/game/ps2battles.cpp` (sites verified byte by byte against the exe)

`void InstallPs2Battles(uint32_t stage)`: 0 off, 1 verify only, 2 patch. It registers virtual files, so it must be called from DllMain before the BIN is first opened. It is independent of ps2maps and only useful with ps2content active. The offline check (scratch) confirmed all 7 site byte strings and all 3 disp32 operands in `DW6 PC\DW6_WIN.exe`. The only branches into the patched ranges land on their first byte (0x571EC6→0x571F24, 0x571FA8→0x571FC4, 0x5AFB75→0x5AFB7D), and no cave exit is followed by a flag consumer [high].

| Name | VA | Orig | Kind | Change | Conf. |
|---|---|---|---|---|---|
| C-BTLBOUND1 | 0x571F24 | `83 FD 18 7D 44` | cave | pass 0-23 and 25-29 to 0x571F29 (release on change); 0x18 and ≥ 30 go to 0x571F6D as before | [high] |
| C-BTLBOUND2 | 0x571FC4 | `83 FD 18 7D 1B` | cave | the same, to 0x571FC9 (load) / 0x571FE4 | [high] |
| K-BTLFILE | 0x571FD2 | `E8 59 0D 00 00` | call redirect | entry 0x73-0x77 (battle 25-29): if `mods\ps2\ui\battle\btlNN_e.lzp` is registered, point surrogate entry 0x71 (= 0x5A+23, btl23) at it for the duration of the call and load 0x71; otherwise load the donor battle's banner (`kDonor`: 25→3, 26→5, 27→1, 28→11, 29→18). The same technique as K-SCNFILE. | [high] mechanics; donors [low] |
| B-FREENAME | 0x5BC035 | `83 F8 18` | byte | `cmp eax,0x1E` | [high] |
| R-FREENAME | 0x5BC04A | disp 0x74FA70 | reloc | `g_names[30]`: 0-23 copied, 24 = "" (0x71E1FB, the vanilla default), 25-29 = PS2 names | [high] |
| R-NARRPOS | 0x5AEF6C, 0x5AEF86 | disp 0x7544F0 | reloc | `g_narr_pos[30][2]`: 0-18 copied, 19-24 = row 0 (never read), 25-29 = donor positions | [high] mechanics; values [low] |
| C-NARRLIST | 0x5AFB7D | `8B 47 6C F3 0F 10 44 24 10` | cave | battle 25-29 → sprite row 19-23 (rows that are empty in the stock texture) | [high] |
| C-FREELIST | 0x5BA3A0 | `50 6A 13 6A 01` | cave | the same remap for the Free Mode name sprite | [high] |
| B-VIEWBOUND | 0x420874 | `83 F8 12` | byte | `cmp eax,0x1D`, written **only** when `mods\common\viewdata.bin` has 30 records (size 4692, header `1, 0xC, 0x1248`) | [high] mechanics; data [med] |
| C-PREVIEW | 0x5BAD57 | `83 F8 13 0F 8D AA 04 00 00` | cave | draw 0-18 and 25-29, skip the rest (0x18 = empty cross-fade slot) to 0x5BB20A. Loop head 0x5BAD50 is the only branch target nearby; mov/mov/shl after the exit set their own flags | [high] |
| R-PREVIEW | 0x5BAD6A | disp 0x7115D8 | reloc | `g_preview[30]` (16-byte sprite descriptors): 0-18 copied, 19-24 = entry 0 (never drawn), 25-29 = `{24+n, 24+n, 0, 0, 1024, 416, 1024, 512}` when `mods\ui\snsel_e.lzp` has LZP2 size field 9,863,660 (the extended pack, §9.5), else the donor's entry | [high] mechanics; not run in game |

The banner fix removes the crash even with no data installed (donor banner). With the remap caves and stock textures, the two sprite lists draw an empty row for 25-29.

### 4.2 Not drafted (design)

- ~~Free Mode preview image (row 5)~~: implemented as C-PREVIEW / R-PREVIEW (§4.1) with the data of §9.5.
- **Free Mode beyond 19 battle columns (row 9)**: designed in §10. The vanilla builder stays and fills the in-object arrays as staging. FreeListPost copies them into DLL arrays sized 32 and inserts the new battles there. 14 indexed readers outside the builder are redirected (8 caves, 5 runtime operand rewrites, B-FREENONE). The earlier figure of "18 indexed accesses" counted the builder, which needs no patch.

## 5. Data a new battle needs

| Data | Format (stock) | PS2 source | Status |
|---|---|---|---|
| `mods\ps2\ui\battle\btl25_e.lzp` … `btl29_e.lzp` | LZP2-wrapped G1T v0500 (archive entries 90-113 are stored with zsize 0; the game unpacks the LZP2 itself), 3 textures: **0** DXT1 2048×1024, the loading-screen art at 0,0 1280×720 with the battle name lettered bottom right (desc 0x7137E0); **1** DXT5 1024×64, the battle title strip 680×64 (desc 0x7137F0); **2** DXT5 512×512, four force-name cells of 392×112 at y = 0, 112, 224, 336 (desc 0x713800 + 16k). Cell k is the player force of the k-th scenario of the battle in scenario-id order; unused cells repeat cell 0 (btl00: four "Han Forces"; btl01: "Allied Forces", "Lu Bu's Forces", pad, pad) [high]. | Texture 0: **PS2 entry 22** (`extracted/ps2/0022.bin`) is 29 TIM2 images of 512×384 8bpp, one per 0x30800 bytes, image k = PS2 battle k, with the battle name lettered in (image 24 reads "Battle of Jiang Dong") [high]. It is 4:3, so it needs a crop or pillarbox to 16:9 and an upscale ×2.5. Textures 1 and 2: no PS2 equivalent identified [low]. Generate them with the GDI text path of `tools/ui/station_banners.py`. Cell text: 25 "Liu Yong's Forces" (PS2 force 0x13, ELF 0x2B19D0; the PC force table has no such entry), 26 "Cao Cao's Forces", 27 "Allied Forces", 28 "Wu Forces", 29 "Wei Forces" (scn 58) and "Shu Forces" (scn 59). | **built** (§9.1); the donor banner is used when the files are missing |
| `mods\common\viewdata.bin` (30 records) | `{u32 1, u32 0xC, u32 n·0x9C}` + n records of 3 × {u32 duration, i32 pos A xyz, pos B xyz, target A xyz, target B xyz} (13 dwords) | **PS2 entry 34** (`extracted/ps2/0034.bin`): the same layout with **24** records. Records 0-18 are the PC battles; records 19-23 are the new battles PS2 24-28 in order [med: inferred from the count and order; the PS2 code that maps battle → record was not read]. Transform per xyz triple: x unchanged, y → −y, z → H·250 − z, with H = the PC map's grid height in cells. This was checked on whole records 6, 7, 10, 15 and on the first segments of 0, 1, 3. The other PC records were retuned, so they differ [high]. H for PC maps 24-28 = 256, 256, 256, 320, 320. | **built** (§9.2): records 0-18 = PC stock, 19-24 = zero, 25-29 = PS2 19-23 transformed. Mapping now [med-high] |
| Name rows 19-23 of `ui/snsel_e.lzp` texture 20 (cells 392×40 at y = 760 + 40k) and of `ui/narration/narration_e.lzp` texture 2 (cells 240×40 at y = 760 + 40k) | rgba8; same texture size, so a loose replacement of the stock pack | PS2 entry 1438 holds the narration place names (24 sprites of 128×24; 19-23 = Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting) in the PS2 colours; used as a reference only. The rows were generated (§9.3) | **built** (§9.3) |
| Narration map positions 25-29 | f32 x, y in the narration map's pixel space (battle 0 = 1440, 310) | **not found** in `SLUS_217.74`, `OVL_00.BIN` or `OVL_01.BIN`: an affine scan in f32, i32, i16 and u16 with strides 2-8 found no copy of the 19 PC points [med] | donor positions in ps2battles (Wu, Guan Du, Hu Lao, He Fei, Wu Zhang) [low] |
| Free Mode preview 25-29 | DXT1 1024×512 textures (1024×416 used) | The PS2 has no Free Mode landscape set: the only full-screen picture sets are entry 22 (loading art) and 21/1437 (portraits); entry 1445 is 28 top-down 256² stage maps. The stock PC previews are different scenes from the loading art. Built from a 512×208 window of entry 22 above the lettering [med: a layout choice] | **built** (§9.5) |

## 6. Changes needed outside this file (not made)

- **dllmain**: call `InstallPs2Battles(stage)` with the other PS2 installers, before the BIN is first opened. Its order relative to InstallPs2Maps and InstallPs2Content does not matter (no shared state; it only needs ps2content active at run time to see ids ≥ 25). It needs a config key such as `[Content] ps2_battles`.
- **ps2content.cpp**: FreeListPost already logs when `nb >= 19` drops a new battle; lifting the cap is §10. Optionally gate scenarios 51/53/54/57-59 on ps2battles being active: without it they crash at the loading screen (row 2c).
- **ps2maps.cpp**: nothing.

## 7. In-game test plan (for the user)

1. With `ps2_maps = 1` (ps2battles follows that key): the log shows "all 8 code sites and 4 operands match".
2. With 2 and no banner files: start scenario 54 (Tong Gate, battle 27) in Free Mode. Expect the Hu Lao Gate loading art (donor), no crash, and the log line "no banner for battle 27". The Free Mode column reads "Battle of Tong Gate" if it fits (fewer than 19 columns).
3. With the banner files: the PS2 art appears on the loading screen, and the intro force label reads from cell 0.
4. Musou: Cao Pi chapter 2 (scenario 53, battle 26). Check the narration screen map position (donor Guan Du) and the battle-name row (blank until the textures have rows 19-23).
5. Afterwards play a vanilla battle 23 (Challenge GAUNTLET). It must show its own banner, which checks that the surrogate entry is restored.

## 8. Contradictions with other documents

- `map_extension.md` §1 says "`0x5A + battle` aliases into chara01 when the banner pack is missing". That is not what happens today. The `cmp ebp,0x18` bounds at 0x571F24/0x571FC4 skip the load, the slot stays NULL, and the loading screen dereferences it. The chara01 alias would happen only if the bounds were raised without redirecting the id.
- `stages.md` §1 lists 0x74FA70 with users "—". Its one user is 0x5BC04A (FUN_005bc010).
- `engine_extension.md` §1.5 lists `0x420874 cmp eax,0x12` as "not patched". For new battles this means no overview camera (row 1), which is harmless.

## 9. Built data (`tools/ui/battle_banners.py`)

`python -I tools/ui/battle_banners.py build | view | names | all | validate [--full]` (Python standard library and Windows GDI through `tools/ui/gdi_text.py`; about 2.5 min for `all`, 1 min for `validate`). It writes under `extracted/port/` only. Nothing was installed and nothing was run in game.

| Output (`extracted/port/…`) | Install as (`<game>\…`) | Read by |
|---|---|---|
| `ui/battle/btl25_e.lzp` … `btl29_e.lzp` | `mods\ps2\ui\battle\btlNN_e.lzp` | K-BTLFILE (`RegisterFiles`) |
| `common/viewdata.bin` (4692 bytes) | `mods\common\viewdata.bin` | B-VIEWBOUND (`ExtendedViewData`) |
| `ui/snsel_e.lzp` | `mods\ui\snsel_e.lzp` | loose replacement; C-FREELIST rows 19-23 |
| `ui/narration/narration_e.lzp` | `mods\ui\narration\narration_e.lzp` | loose replacement; C-NARRLIST rows 19-23 |
| `ui/battle/preview/*.png` | — | every built texture, decoded from the written DXT data, plus `titles_vs_stock.png`, `forces_vs_stock.png`, `names_*_rows0-23.png` |
| `ui/battle/src/ps2_art_KK_512x384.png` (KK = 24-28) | — | the PS2 art before upscaling, kept for a later AI upscale pass (`--src`) |

No installed copy of `snsel_e.lzp` or `narration_e.lzp` exists under `DW6 PC\mods\ui\` (only `chara*.lzp` in `narration\`), so both packs start from stock. The tool prefers an installed copy if one appears later.

### 9.1 Banners

- **Container** [high]. The stock banners are one LZP2 block with no 0x800 pad after the payload, around a G1T with header `(size 1376332, table 0x28, 3, 0, 0)`, flags 1, and texture records `10 fmt dims 00 00 10 01 00`. The writer is `stsel_art.tex_record` + `stsel_art.append_textures` on an empty bank. It rebuilds the decompressed G1T of **all 24 stock banners byte-exact**, record headers included, and writes the stock framing. The LZP2 stream itself is not byte-identical: `lzp2.compress` is a greedy encoder, Koei's is different. Ours is about 2 % larger (btl00 512,089 against 502,160 bytes; btl23 468,987 against 457,648) and decodes back to the same G1T. The DXT blocks of generated textures are new encodes.
- **Layout of the stock art** [high]: texture 0 holds the 1280×720 art at (0, 0), and every block outside it is 8 zero bytes. In textures 1 and 2 the blocks outside 680×64 and outside 392×448 are 16 zero bytes. Inside, transparent texels carry the halo colour (strip `de fb / de db`, cells `ef 5d / e7 5c`) and not black. The generated textures follow this.
- **PS2 art ↔ battle** [high]: each PS2 entry-22 picture (64×48 grid, high-passed luma) was correlated with each stock texture-0 art, searching the horizontal offset. **All 24 stock banners match the PS2 picture with the same id**, at r 0.873-0.978, and the best wrong picture scores at most 0.187. PS2 pictures 24-28 match no stock banner (max r 0.162). Their lettering reads Battle of Jiang Dong, Struggle at He Bei, Battle of Tong Gate, Battle of Ru Xu Kou and Battle of Jie Ting, in that order.
- **Correction to §5: the stock art is not a crop.** It is the PS2 picture scaled ×1.875 (720/384, full height), with the PC adding scene on both sides. The PS2 picture's left edge sits at x = 160 in 18 of the 24 banners (btl00-16, btl20). The others were found on a 16-px search grid: btl17 ≈ 216, btl18 ≈ 29, btl19 ≈ 214, btl21 0 and btl22/23 ≈ 240. The lettering was redone for the PC. The PS2 has no side content, so the new art is the 16:9 window of PS2 rows 88-376 (all 512 columns), upscaled ×2.5 with the CPU Catmull-Rom filter of `g1t_write.resample`. Row 88 keeps the PS2 lettering at about the stock height (PC y ≈ 575-640) and drops 88 rows of sky/top and 8 at the bottom. `--crop-y N` moves the window. `--src DIR` takes `DIR/btlNN_art.png`: a 1280×720 picture is used as is, any other size is treated as the 4:3 frame with the same window. [med: a layout choice]
- **Title strip** (texture 1) [med, generated]: the PS2 has none. The text is GDI **Courgette** in capitals, about the closest installed face to the stock swash capitals; no installed font matches, and no stock title contains a K. Courgette's capital I reads as a J, so every I is drawn from Palatino Linotype Bold Italic at the same cap height (`subst`). Size and width come from a fit: the face renders "BATTLE OF HU LAO GATE" so that its text-body band and ink width equal stock btl01's. The style is measured from nine stock strips: ink colour per row (brown-black (48, 41, 33) at the top to navy (47, 49, 82) at the bottom), and halo alpha by distance to the ink (0.86, 0.80, 0.70, 0.46, 0.28, 0.15, 0.06, 0.02) in colour 222.
- **Force cells** (texture 2) [high for the names, med for the generated cell]: the force names are read from the PS2 ELF. The pointer table at file 0x2795A0 has 49 entries: 0-19 force names (19 = "Liu Yong's Forces"), 20-48 battle titles. Index 20 is used as "none" in the scenario force bytes at 0x2AFB10. The player forces, in scenario order, are: battle 25 Liu Yong's (PS2 scn 50), 26 Cao Cao's (52), 27 Allied (53), 28 Wu (56), 29 Wei (57) and Shu (58). Unused cells repeat cell 0, as in stock. Cells whose text exists in stock are **copied block for block**: Cao Cao's = btl02 cell 0, Allied = btl01 cell 0, Wu = btl14 cell 0, and Wei/Shu = btl18 cells 0/1. The stock labels come from 0x716A60/0x716AC8/0x74F9F0. Only "Liu Yong's Forces" is generated. It uses GDI **Ink Free** bold, 0.1 shear and a 2 px dilation, fitted on stock "Liu Bei's Forces" (btl04 cell 0) and stretched to the same ink width. The interior grunge is sampled per texel from 24 stock cells, and the halo is measured. PS2 entry 1442 has character names in the same brush face as the stock cells, lowercase g included. A later pass could build "Yong" from those glyphs instead of Ink Free.

### 9.2 `common/viewdata.bin`

- Stock has 19 records (2976 bytes). The header's second dword is the offset of record 0: FUN_00420850 reads `[[0x75C424]+0x2CC] + [that+4]` [high].
- **Zero records are safe** [high]. FUN_00420850 sums the three durations against the frame counter (`uVar1 < uVar7`). With every duration 0 it leaves the loop after three segments and returns 1, the same result as the stock bound check, so battles 19-24 keep starting without a fly-over.
- **PS2 record 19+n is PC battle 25+n** [med-high, was med]. Each converted camera path was scored on the port terrain (`extracted/port/stage/sdf/stage24-28.sdf`, heights × hscale), by eye height over the ground and |target − ground|.
  - Inside the map bounds: 1.00 for every pairing, so the bounds alone do not order the records. They do rule out the Challenge reading: on arena maps 18-22 the share inside is 0.20, 0.33, 1.0, 1.0 and 0.50.
  - Diagonal (record → map): r19 → 24 eye 181, |t−g| 236; r20 → 25 eye 2211, |t−g| 2101; r21 → 26 eye 2985, |t−g| 2800; r22 → 27 eye 814, |t−g| 855; r23 → 28 eye 2049, |t−g| 2032. Minimum eye height over the ground is 41-399; it is never under the ground.
  - Every off-diagonal pairing either goes under the ground or fits worse. Among all 23 PC maps the true map ranks 1, 1, 1, 1 and 2.
  - Control: PS2 records 0-18 converted the same way rank their true PC map first for 15 of 19.
  - Indexing: PS2 entry 1438 (narration place names) also has 24 entries, 0-18 the PC battles and 19-23 the new places, the same 19 + 5 layout as entry 34.
  - Records 20, 21 and 23 sit higher (eye about 2000-3000) than the stock PC records (182-1592). The port terrain needs no height offset: `ps2_maps.md` §2 says the new SDFs use the flipped PS2 heights from 0 to their maximum, with no rebasing. Tong Gate (map 26) is the highest of the five (17,034). The same happens for PS2 records 3 and 18 on their true maps (about 2100-2350), whose PC versions were retuned lower. The new values are PS2-tuned and were not retuned.
- File: 4692 bytes, header `1, 0xC, 0x1248`. Records 0-18 are byte-identical to stock, 19-24 are zero, and 25-29 are PS2 19-23 with H = 256, 256, 256, 320, 320.

### 9.3 Name rows

- `ui/snsel_e.lzp` texture 20 (RGBA8 512×1024, Free Mode list): rows 19-23 carry the full titles. `ui/narration/narration_e.lzp` texture 2 (RGBA8 1024×1024): rows 19-23 carry the place names, centred (Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting, the same names as PS2 entry 1438). Rows 19-23 were empty in stock (alpha 0).
- Both use GDI **Varela Round** with a 0.9 px dilation, fitted on stock row 1 ("Battle of Hu Lao Gate" / "Hu Lao Gate"). The ink colour per row and the halo are measured from rows 0-18: snsel has a dark ink with a pale halo (217, 230, 207); narration has a light-blue gradient ink with a black outline. The narration drop shadow is only approximated by the outline profile [med].
- Validation (textures 0-23; the previews of §9.5 are appended after them and checked separately): the decompressed G1T has the same size as stock. The bytes that differ (266,773 in snsel, 55,724 in narration) all lie inside rows 760-959 and x < 392 or x < 240 of the target texture. Every other byte of both packs is identical to stock.

### 9.4 Open issues

- **Sepia**: the PS2 loading art is sepia-toned and the stock PC art is in colour. The new banners stay sepia; nothing can recover the colour.
- The 16:9 window drops 25 % of the PS2 picture's height, mostly sky and the tops of buildings (for example the castle wall in Jiang Dong). An outpainted or AI-upscaled 1280×720 replacement can go in through `--src`.
- The fonts are substitutes (Courgette, Ink Free, Varela Round), because the stock faces are not installed. The titles and the one generated cell are the most visible differences.
- No engine change is needed for this data. Still open from §4.2/§6: the narration map positions (donors) and the Free Mode 19-column cap (design: §10). (InstallPs2Battles is now called from dllmain with `[Content] ps2_maps`.)

### 9.5 Free Mode previews (`battle_banners.py previews`, also run by `names` and `all`)

- Output: `extracted/port/ui/snsel_e.lzp` = the names pack of §9.3 (textures 0-23 byte-identical) + textures 24-28, DXT1 1024×512 with the picture in the top 1024×416 and zero blocks below, record header `10 06 9A 00 00 10 01 00` and flag 1 like stock textures 1-19. G1T 9,863,660 bytes (the LZP2 size field that ps2battles checks). Install as `mods\ui\snsel_e.lzp` (it replaces the names-only copy).
- Source: PS2 entry 22 picture 24+n, rows y..y+208 (`PREVIEW_CROP`: 30, 70, 70, 40, 40; the lettering starts at about row 315), bicubic ×2. Sepia like the banners. `--src DIR/btlNN_preview.png` overrides it. Previews: `extracted/port/ui/battle/preview/snsel24-28_preview_1024x416.png`.
- Not run in game: the larger pack (8.55 → 9.86 MB decompressed) is the same kind of growth as the extended stsel/station packs, but the UI pool limit was not measured.

## 10. Free Mode beyond 19 battles (design)

Status: **implemented** (commit 3bb1620, 32 columns, PS2 order). In game, the 100% save logs `Free Mode lists 24 battles (vanilla 19)` (docs/re/unlocks.md §4). The text below is the design as written. It replaces the §4.2 bullet. All PC bytes below were read from `DW6 PC\DW6_WIN.exe`; the scratch scripts are in `…\scratchpad\freemode\` (`verify_sites.py`, `ovl.py`).

### 10.1 How the PS2 does it

The PS2 Free Mode code is **not in the ELF**. It is in the overlay `OVL_00.BIN` (header magic `MWo3`, image loaded at 0x738000, file offset = VA − 0x738000) [high].
- **Where it is.** The screen factory in the ELF is at 0x2BF250, with its jump table at 0x3B8070. Case 4 allocates 0x3BEE0 bytes and calls the constructor 0x74B830. The overlay's Init (0x74B5E0) calls the builder 0x74AA70 from 0x74B608.
- **Same design as the PC, bigger arrays.** The builder is FUN_005b9a70 with the array size raised from 19 to **24**, which is exactly the number of non-Challenge battles (stock 0-18 + PS2 24-28) [high]:

| PS2 offset | PC offset | Field |
|---|---|---|
| +0x4138 | +0x28 | column count |
| +0x413C [24] | +0x2C [19] | scenarios per column |
| +0x419C | +0x78 | difficulty-list count |
| +0x41A0 [24] | +0x7C [19] | battle id per column |
| +0x4200 [24][4] | +0xC8 [19][4] | scenario ids |
| +0x4380 [5] | +0x1F8 [5] | difficulty list |
| +0x4394 / +0x4398 / +0x439C | +0x20C / +0x210 / +0x214 | current column / scenario / difficulty |
| +0x4120 | +0xC | pointer to the last selection |

- **Builder details.**
  - **Init loop** (0x74AAB0-0x74AAD4) runs `slti v0,a3,24` (0x74AABC). It pads scenarios with 63 (0x74AAA8, the PS2 scenario count) and battles with 29 (0x74AAAC, the PS2 battle count).
  - **Scenario loop** (0x74AAF0-0x74ABB4) does not run 0..N. It walks a static **order table** of 58 u32 at 0x76C180 (`slti v0,s2,58` at 0x74ABAC). For each entry it checks the save record (ELF 0x291150 / 0x295770) and takes the battle from the ELF getter 0x2B5E40, which is the only reader of the scenario→battle table 0x3AF290.
  - **Resulting order.** The new scenarios sit where they fall in time, so the 24 columns come out in historical order. In PC ids: 0, 1, 2, 3, 4, **25**, 5, **26**, 6, 7, 8, **27**, 9, 10, 11, **28**, 12, 13, 14, 15, 16, **29**, 17, 18.
- **No windowing trick.** The battle list is the same scrolling list widget as on the PC.
  - The widget is at this+0x1D0B0. It is initialised at 0x74B2C8-0x74B2E0 with the count and **9 visible rows** (`a3 = 9` at 0x74B2D8).
  - The frame callback 0x7477F0 sizes the backdrop to min(nb, 9) (`slti at,v0,10` at 0x747814).
  - The row callback 0x7476C0 reads `[owner + 4·item + 0x41A0]` (0x747720), with owner = `[widget+0x5B50]`, and gets the name from the ELF title getter 0x2B7210 (accepts b < 29).
- **Hide-panel index.** The PS2 has the same "hide the info panel" idiom as the PC with index 29 (`slti at,v1,30` at 0x74A5EC, value 0x1D at 0x74A5FC). That is the analogue of B-FREENONE below.
- **Per-battle limit.** Both versions allow 4 scenarios per battle.

**Answer.** The PS2 holds 24 battle columns, all of them in arrays sized for 24, and lists them in a 9-row scrolling list. Nothing is windowed or paged beyond the list widget's own scrolling. The PC needs the same thing: bigger arrays. Its list already scrolls (10 rows, §10.3).

### 10.2 PC object, fields and why it cannot grow in place

- **One live instance** [high for one slot per manager; med-high for one manager].
  - The Free Mode screen is created in one place: FUN_00406b30, the scene factory (case at 0x406CCE). It allocates 0x1A3B0 bytes from the scene arena (FUN_00402ef0) and calls the constructor FUN_005b8ad0 (only call: 0x406D18). The derived vtable is 0x722348.
  - The factory first destroys the current scene in its single slot `[mgr+0x30]` (0x406B57-0x406B66: vtable[0](1), then store 0). It stores the new scene in the same slot (0x4071DB).
  - The manager is the lazily created singleton `[0x75C408]` returned by FUN_00407820 (the caller at 0x4048EE passes it; 19 call sites of FUN_00406b30 in all, not all read) [med-high].
  - So at most one Free Mode object exists, and the builder FUN_005b9a70 runs once per instance (only caller: 0x5B9647, in Init FUN_005b95f0).
  - A DLL copy of the arrays does not need to be keyed. FreeListPost records the owner pointer for logging only.
- **Layout** (this = the screen object):

| Offset | Field |
|---|---|
| +0x0C | pointer to the last selection {scenario, difficulty} |
| +0x28 | column count nb |
| +0x2C [19] | scenarios per column, ending at +0x77 |
| +0x78 | difficulty-list count |
| +0x7C [19] | battle id per column, ending at +0xC7 |
| +0xC8 [19][4] | scenario ids, ending at +0x1F7 |
| +0x1F8 [5] | **difficulty list**, ending at +0x20B. The values are 0, 1, 2, then 3 if any row record is set (0x5B9B75 loop) and 4 if all four kingdom tests pass (0x5B9BA8 loop, FUN_00423490). |
| +0x20C | current column |
| +0x210 | current scenario in the column |
| +0x214 | difficulty index, initialised to 1 at 0x5B9BF3 |

- **The "tab fields" are the difficulty list** [high for the offsets, med for the name]. They are read by Init (0x5B9712 count, 0x5B9715 `lea` → FUN_00554900, the widget at +0x19AFC) and by FUN_005ba1b0 (0x5BA23E, 0x5BA322, 0x5BA331). They do not depend on the battle columns, so FreeListPost never has to recompute them. This resolves the TODO in `FreeListPost` and the kSemOpen note on D-FREELIST.
- **Why the arrays cannot grow in place.** They are packed:
  - counts[19] is directly followed by the difficulty count at +0x78;
  - battles[19] is scn[0][0];
  - scn[19] is the difficulty list at +0x1F8.
- **Why the builder needs no patch.** Its scenario loop covers 0..0x2C (0x5B9B2F) and its init loop runs 19 times (0x5B9A8D `lea ebp,[ebx+0x13]`), so vanilla never exceeds 19 columns. The in-object arrays stay as the vanilla builder's staging area.

### 10.3 The list scrolls (PC)

- **The battle list is a scrolling list** [high].
  - It is the generic list widget at +0xB08C, initialised by FUN_0055dfc0 (0x5B9CB5) with count = `[this+0x28]` (0x5B9C89) and visible = 10 (0x5B9CAC `lea edi,[edx+0xa]`).
  - FUN_0055dfc0 stores the count at +0x1CB0 and the visible count min(count, 10) at +0x1CB4.
  - FUN_0055e050 keeps the selection inside the window `[+0x1CC8, +0x1CC8 + visible)` by moving the top.
  - The row loop at 0x55E9EE-0x55EDE5 draws slots 0..visible−1 for items top+slot < count. It calls vtable[+0x10](arg, slot, item, …) at 0x55EDD2. In FUN_005bc010, `[ebp+0xC]` is the slot (`imul 0x820` → row buffer) and `[ebp+0x10]` is the item index into +0x7C.
  - A scroll bar is drawn when count > visible (0x55E333).
- **No 19 in the list path.** The widget has no 19 constant, and the up/down wrap in FUN_005b9d00 uses `[this+0x28]` (0x5B9E78, 0x5B9ED1).
- **Already exercised in vanilla.** A 100 % vanilla save has 19 columns > 10 visible, so the scrolling path already runs. 24-32 columns need no UI change.
- **Scenario list.** It is the second list widget at +0x12A3C, with 4 visible rows (0x5B9D8B), so 4 scenarios per battle stays the limit (also the info panel: `[4] × 0xA2C` at +0x4264).

### 10.4 Complete inventory of accesses to the Free Mode object

**The 14 reads to redirect.** These are the indexed reads of `+0x2C[]`, `+0x7C[]` and `+0xC8[]` outside the builder. Each is a `mov`/`cvtsi2ss` with a scale-4 index. They are the only indexed uses of those displacements in 0x5B8800-0x5BC600, outside the builder [high].

| # | VA | Bytes | Instruction | Field | Function (this reg) |
|---|---|---|---|---|---|
| 1 | 0x5B9C3D | `8B 44 83 7C` | mov eax,[ebx+4·eax+0x7c] | battles[cur] → +0x3ECC (preview) | FUN_005b9c10 state 0 (EBX) |
| 2 | 0x5B9DA2 | `8B 4C 8B 2C` | mov ecx,[ebx+4·ecx+0x2c] | counts[cur] → scenario list count | FUN_005b9d00 state 1 (EBX) |
| 3 | 0x5B9EC4 | `8B 54 93 7C` | mov edx,[ebx+4·edx+0x7c] | battles[cur] after up → FUN_005ba980 | FUN_005b9d00 (EBX) |
| 4 | 0x5B9F2A | `8B 54 8B 7C` | mov edx,[ebx+4·ecx+0x7c] | battles[cur] after down | FUN_005b9d00 (EBX) |
| 5 | 0x5BA0BB | `8B 74 97 2C` | mov esi,[edi+4·edx+0x2c] | counts[cur] (wrap up) | FUN_005b9f60 state 2 (EDI) |
| 6 | 0x5BA0D1 | `8B 4C 87 2C` | mov ecx,[edi+4·eax+0x2c] | counts[cur] (wrap down) | FUN_005b9f60 (EDI) |
| 7 | 0x5BA159 | `8B B4 8F C8 00 00 00` | mov esi,[edi+4·ecx+0xc8] | scn[cur][curS] → C-FREESEL | FUN_005b9f60 (EDI) |
| 8 | 0x5BA229 | `8B 94 87 C8 00 00 00` | mov edx,[edi+4·eax+0xc8] | scn[cur][curS] → `[last]` | FUN_005ba1b0 state 3 (EDI) |
| 9 | 0x5BB305 | `8B 4C 83 2C` | mov ecx,[ebx+4·eax+0x2c] | counts[panel] | FUN_005bb2d0 info panel (EBX) |
| 10 | 0x5BB309 | `8B 44 83 7C` | mov eax,[ebx+4·eax+0x7c] | battles[panel] → FUN_005ba390 | FUN_005bb2d0 (EBX) |
| 11 | 0x5BB40D | `8B 8C 93 C8 00 00 00` | mov ecx,[ebx+4·edx+0xc8] | scn[panel][k] | FUN_005bb2d0 (EBX) |
| 12 | 0x5BC031 | `8B 44 B8 7C` | mov eax,[eax+4·edi+0x7c] | battles[item] → name text | FUN_005bc010, battle-list row callback (EAX = `[widget+0x1CEC]`) |
| 13 | 0x5BC1D0 | `F3 0F 2A 44 90 2C` | cvtsi2ss xmm0,[eax+4·edx+0x2c] | counts[cur] → frame height | FUN_005bc180, scenario-list frame callback (EAX = owner) |
| 14 | 0x5BC25C | `8B 84 88 C8 00 00 00` | mov eax,[eax+4·ecx+0xc8] | scn[cur][item] → force text | FUN_005bc220, scenario-list row callback (EAX = owner) |

**Builder accesses (FUN_005b9a70, ESI = this), not patched** (they write the staging copy):
- **Count and pointers:** 0x5B9A81 +0x28 = 0; 0x5B9A84 `lea edi,+0x7C`; 0x5B9A87 `lea ecx,+0xC8`.
- **Init loop 0x5B9A90-0x5B9AB2:** `[ecx..+0xC]` = 0x32, `[edi−0x50]` (+0x2C) = 0, `[edi]` = 0x18.
- **Current column and scenario:** 0x5B9AB4 +0x20C = 0; 0x5B9ABA +0x210 = 0.
- **Column search and insert:** 0x5B9ADF +0x28; 0x5B9AEF `lea edx,+0x7C` with the search at 0x5B9AF2; 0x5B9B04 +0x7C[ecx] w; 0x5B9B08 +0x28++; 0x5B9B0C +0x2C[ecx]; 0x5B9B13 +0xC8[eax] w; 0x5B9B1A +0x2C[ecx]++; 0x5B9B26 +0x20C w.
- **Difficulty list 0x5B9B38-0x5B9BED:** +0x78 and +0x1F8[].
- **Difficulty index:** 0x5B9BF3 +0x214 = 1.

**Scalar accesses that stay in the object** (no patch, listed for completeness):

| Function (this) | +0x28 | +0x20C | +0x210 |
|---|---|---|---|
| FUN_005b9c10 (EBX) | 0x5B9C89 | 0x5B9C37, 0x5B9CBA | — |
| FUN_005b9d00 (EBX) | 0x5B9E78, 0x5B9ED1 | 0x5B9D9C, 0x5B9E6E, 0x5B9E7E, 0x5B9EB3, 0x5B9EBE, 0x5B9ED4, 0x5B9EE8, 0x5B9F19, 0x5B9F24, 0x5B9F35 | 0x5B9D75, 0x5B9DCD |
| FUN_005b9f60 (EDI) | 0x5BA129 | 0x5BA0B5, 0x5BA0CB, 0x5BA14A | 0x5BA0AB, 0x5BA0D5, 0x5BA0E9, 0x5BA119, 0x5BA150 |
| FUN_005ba1b0 (EDI) | — | 0x5BA21A | 0x5BA220 |
| FUN_005bb2a0 (EAX, ECX = index) | 0x5BB2A0 | — | — |
| FUN_005bbf60, battle-list frame callback (EAX = owner) | 0x5BBF82 (min(nb, 10)) | — | — |
| FUN_005bc180 (EAX) | — | 0x5BC1A8 | — |
| FUN_005bc220 (EAX) | — | 0x5BC24A | — |

**Bytes of every builder, difficulty and scalar access** (from the disassembly, "this" register as in the tables above):

```
0x5B9A81 89 5E 28  mov [esi + 0x28], ebx
0x5B9A84 8D 7E 7C  lea edi, [esi + 0x7c]
0x5B9A87 8D 8E C8 00 00 00  lea ecx, [esi + 0xc8]
0x5B9A95 89 11  mov [ecx], edx
0x5B9A97 89 51 04  mov [ecx + 0x4], edx
0x5B9A9A 89 51 08  mov [ecx + 0x8], edx
0x5B9A9D 89 51 0C  mov [ecx + 0xc], edx
0x5B9AA0 89 5F B0  mov [edi - 0x50], ebx
0x5B9AA3 C7 07 18 00 00 00  mov [edi], 0x18
0x5B9AB4 89 9E 0C 02 00 00  mov [esi + 0x20c], ebx
0x5B9ABA 89 9E 10 02 00 00  mov [esi + 0x210], ebx
0x5B9ADF 8B 46 28  mov eax, [esi + 0x28]
0x5B9AEF 8D 56 7C  lea edx, [esi + 0x7c]
0x5B9AF2 39 2A  cmp [edx], ebp
0x5B9B04 89 6C 8E 7C  mov [esi + 4*ecx + 0x7c], ebp
0x5B9B08 83 46 28 01  add [esi + 0x28], 0x1
0x5B9B0C 8B 54 8E 2C  mov edx, [esi + 4*ecx + 0x2c]
0x5B9B13 89 BC 86 C8 00 00 00  mov [esi + 4*eax + 0xc8], edi
0x5B9B1A 83 44 8E 2C 01  add [esi + 4*ecx + 0x2c], 0x1
0x5B9B26 89 8E 0C 02 00 00  mov [esi + 0x20c], ecx
0x5B9B38 89 5E 78  mov [esi + 0x78], ebx
0x5B9B3B 89 9E F8 01 00 00  mov [esi + 0x1f8], ebx
0x5B9B46 01 56 78  add [esi + 0x78], edx
0x5B9B49 8B 4E 78  mov ecx, [esi + 0x78]
0x5B9B4C 89 94 8E F8 01 00 00  mov [esi + 4*ecx + 0x1f8], edx
0x5B9B53 01 56 78  add [esi + 0x78], edx
0x5B9B56 8B 4E 78  mov ecx, [esi + 0x78]
0x5B9B59 C7 84 8E F8 01 00 00 02 00 00 00  mov [esi + 4*ecx + 0x1f8], 0x2
0x5B9B64 01 56 78  add [esi + 0x78], edx
0x5B9B89 8B 46 78  mov eax, [esi + 0x78]
0x5B9B8C C7 84 86 F8 01 00 00 03 00 00 00  mov [esi + 4*eax + 0x1f8], 0x3
0x5B9B97 01 56 78  add [esi + 0x78], edx
0x5B9BDF 8B 46 78  mov eax, [esi + 0x78]
0x5B9BE2 C7 84 86 F8 01 00 00 04 00 00 00  mov [esi + 4*eax + 0x1f8], 0x4
0x5B9BED 83 46 78 01  add [esi + 0x78], 0x1
0x5B9BF3 C7 86 14 02 00 00 01 00 00  00 mov [esi + 0x214], 0x1
0x5B9712 8B 53 78  mov edx, [ebx + 0x78]
0x5B9715 8D 8B F8 01 00 00  lea ecx, [ebx + 0x1f8]
0x5B9C37 8B 83 0C 02 00 00  mov eax, [ebx + 0x20c]
0x5B9C89 8B 4B 28  mov ecx, [ebx + 0x28]
0x5B9CBA 8B B3 0C 02 00 00  mov esi, [ebx + 0x20c]
0x5B9D75 89 B3 10 02 00 00  mov [ebx + 0x210], esi
0x5B9D9C 8B 8B 0C 02 00 00  mov ecx, [ebx + 0x20c]
0x5B9DCD 8B B3 10 02 00 00  mov esi, [ebx + 0x210]
0x5B9E6E 8B B3 0C 02 00 00  mov esi, [ebx + 0x20c]
0x5B9E78 8B 73 28  mov esi, [ebx + 0x28]
0x5B9E7E 39 B3 0C 02 00 00  cmp [ebx + 0x20c], esi
0x5B9EB3 89 B3 0C 02 00 00  mov [ebx + 0x20c], esi
0x5B9EBE 8B 93 0C 02 00 00  mov edx, [ebx + 0x20c]
0x5B9ED1 8B 43 28  mov eax, [ebx + 0x28]
0x5B9ED4 8B B3 0C 02 00 00  mov esi, [ebx + 0x20c]
0x5B9EE8 39 B3 0C 02 00 00  cmp [ebx + 0x20c], esi
0x5B9F19 89 B3 0C 02 00 00  mov [ebx + 0x20c], esi
0x5B9F24 8B 8B 0C 02 00 00  mov ecx, [ebx + 0x20c]
0x5B9F35 8B 8B 0C 02 00 00  mov ecx, [ebx + 0x20c]
0x5BA0AB 8B B7 10 02 00 00  mov esi, [edi + 0x210]
0x5BA0B5 8B 97 0C 02 00 00  mov edx, [edi + 0x20c]
0x5BA0CB 8B 87 0C 02 00 00  mov eax, [edi + 0x20c]
0x5BA0D5 8B B7 10 02 00 00  mov esi, [edi + 0x210]
0x5BA0E9 39 B7 10 02 00 00  cmp [edi + 0x210], esi
0x5BA119 89 B7 10 02 00 00  mov [edi + 0x210], esi
0x5BA129 39 47 28  cmp [edi + 0x28], eax
0x5BA14A 8B 97 0C 02 00 00  mov edx, [edi + 0x20c]
0x5BA150 8B 87 10 02 00 00  mov eax, [edi + 0x210]
0x5BA21A 8B 8F 0C 02 00 00  mov ecx, [edi + 0x20c]
0x5BA220 8B 97 10 02 00 00  mov edx, [edi + 0x210]
0x5BA238 8B 87 14 02 00 00  mov eax, [edi + 0x214]
0x5BA23E 8B 94 87 F8 01 00 00  mov edx, [edi + 4*eax + 0x1f8]
0x5BA316 8B B7 14 02 00 00  mov esi, [edi + 0x214]
0x5BA322 8B 77 78  mov esi, [edi + 0x78]
0x5BA331 8B 4F 78  mov ecx, [edi + 0x78]
0x5BA334 8B B7 14 02 00 00  mov esi, [edi + 0x214]
0x5BA34A 39 B7 14 02 00 00  cmp [edi + 0x214], esi
0x5BA371 89 B7 14 02 00 00  mov [edi + 0x214], esi
0x5BB2A0 3B 48 28  cmp ecx, [eax + 0x28]
0x5BB2FF 8B 83 18 6B 00 00  mov eax, [ebx + 0x6b18]
0x5BB404 8B 8B 18 6B 00 00  mov ecx, [ebx + 0x6b18]
0x5BBF82 8B 40 28  mov eax, [eax + 0x28]
0x5BC1A8 8B 90 0C 02 00 00  mov edx, [eax + 0x20c]
0x5BC24A 8B 88 0C 02 00 00  mov ecx, [eax + 0x20c]
```

**Functions with no access.** Every other member function receiving the object touches none of these fields:
- FUN_005b9810, 005b9880, 005b98a0, 005b99c0;
- FUN_005ba390, 005ba410, 005ba5c0, 005ba770, 005ba920, 005ba980, 005ba9b0, 005baa20;
- FUN_005bb240, 005bb590, 005bb600, 005bb9a0, 005bbeb0, 005bc120, 005bc370.

Their `+0x28…+0x214` hits are other structs. Examples: 0x5BA3F5/0x5BA3F8 (ESI = sprite in FUN_005ba390), 0x5BA56F… (ECX = vertex array), 0x5BA748 (ESI = record array), 0x5BA7DE, 0x5BAF73… (EAX = sprite), 0x5BB4A3… and 0x5BB77D… (ESI = text object `[0x75C53C]`).

**How the owner is reached** [high]:
- Back pointers: `[this+0xCD78]` = `[+0xB08C+0x1CEC]` (set at 0x5B96A0) and `[this+0x14728]` = `[+0x12A3C+0x1CEC]` (0x5B96F0).
- The two widget vtables are 0x722368 {5b8970, 4d53b0 (ret), 4e43e0 (ret 4), **5bbf60**, **5bc010**, 5f4390 (draw list push, no owner), 5bc120} and 0x722388 {5b8ab0, 4d53b0, 4e43e0, **5bc180**, **5bc220**, 5f4390, 5bc370}.
- The other `[x+0x1CEC]` loads in the image belong to other widget classes and use offsets that are not Free Mode fields:
  - 0x568440 `+0xAF94`, 0x5686A2 `+0xB1C4`, 0x56912F `+0x8484`, 0x569323 `+0x8528`;
  - 0x5EB640/0x5EB74A `+0x94`, 0x5EB913 `+0x254`, 0x5F0527 `+0x8`;
  - 0x5F4197 `+0x50`, in FUN_005f4160, whose vtable is 0x722768 and not one of the two above.

**Other bounds tied to the column count:**
- **0x5BA124 `B8 18 00 00 00` / 0x5BA129 `39 47 28` / `jle`.** This is FUN_005bb2a0(this, 0x18) inlined: "hide the info panel".
  - The info panel index `+0x6B18` = 0x18 is an index, and the panel is shown when 0x18 < nb.
  - It is correct while nb ≤ 24. With 25 or more columns, scenario select would show the panel for column 24.
  - Fix: B-FREENONE.
- **0x5BB2B6 `… 18 00 00 00`.** The same value on the hidden path (`+0x6B14` = 0xB). It is never read there, so it is harmless.
- **"None" battle ids.** 0x5B9C49 and 0x5BA9F8 (+0x3EC8 = 0x18) are battle ids for the preview cross-fade, not indices. C-PREVIEW already handles them.
- **Other 0x13 / 0x18 bounds.** 0x5BC035 (names) is covered by ps2battles B-FREENAME. 0x5BAD57 (preview) is covered by C-PREVIEW. 0x5BA3A1 (name sprite) is covered by C-FREELIST. 0x5BA691 `add edi,0x13` is a sprite cell index in FUN_005ba5c0 (the record panel), unrelated.
- **Nothing else.** There is no other `0x13`, `0x12` or `0x18` in 0x5B95F0-0x5BC3D0, and no page or window state.

### 10.5 Patch design

DLL storage, sized for 32 (24 are needed):

```cpp
constexpr int kFreeCap = 32;            // battle columns; also the B-FREENONE immediate
int g_fl_counts[kFreeCap];              // = this+0x2C
int g_fl_battles[kFreeCap];             // = this+0x7C
int g_fl_scns[kFreeCap * 4];            // = this+0xC8, same [col][4] stride
const void* g_fl_owner;                 // last object built (logging only; one instance, §10.2)
```

`+0x28`, `+0x20C`, `+0x210`, `+0x78`, `+0x1F8`, `+0x214` stay in the object. All sites below were checked against the exe (`verify_sites.py`):
- each range starts and ends on an instruction boundary;
- no direct branch lands inside a range;
- every replaced instruction is a `mov`, `push` or `cvtsi2ss` (no flags written), and the caves write only those registers;
- none overlaps an existing site. The nearest neighbours are adjacent: R-FL7 ends at C-FREESEL 0x5BA160, R-FL12 ends at B-FREENAME 0x5BC035, R-FL11 ends before the R-SCN_FORCES operand 0x5BB41C, and R-FL14 ends before 0x5BC267.

| Name | VA | Len | Orig | Kind | Becomes |
|---|---|---|---|---|---|
| C-FL1 | 0x5B9C3D | 10 | `\x8B\x44\x83\x7C\x89\x83\xCC\x3E\x00\x00` | cave | `mov eax,[g_fl_battles+eax*4]` · `mov [ebx+0x3ECC],eax` · back 0x5B9C47 |
| C-FL2 | 0x5B9DA2 | 5 | `\x8B\x4C\x8B\x2C\x56` | cave | `mov ecx,[g_fl_counts+ecx*4]` · `push esi` · back 0x5B9DA7 |
| C-FL3 | 0x5B9EC4 | 6 | `\x8B\x54\x93\x7C\xEB\x64` | cave | `mov edx,[g_fl_battles+edx*4]` · back 0x5B9F2E (the original `jmp short`) |
| C-FL4 | 0x5B9F24 | 10 | `\x8B\x8B\x0C\x02\x00\x00\x8B\x54\x8B\x7C` | cave | `mov ecx,[ebx+0x20C]` · `mov edx,[g_fl_battles+ecx*4]` · back 0x5B9F2E (0x5B9F2E is a branch target, so the range starts one instruction earlier) |
| C-FL5 | 0x5BA0B5 | 10 | `\x8B\x97\x0C\x02\x00\x00\x8B\x74\x97\x2C` | cave | `mov edx,[edi+0x20C]` · `mov esi,[g_fl_counts+edx*4]` · back 0x5BA0BF (a branch target, hence the earlier start) |
| C-FL6 | 0x5BA0D1 | 10 | `\x8B\x4C\x87\x2C\x8B\xB7\x10\x02\x00\x00` | cave | `mov ecx,[g_fl_counts+eax*4]` · `mov esi,[edi+0x210]` · back 0x5BA0DB |
| R-FL7 | 0x5BA159 | 7 | `\x8B\xB4\x8F\xC8\x00\x00\x00` | byte (runtime) | `8B 34 8D <&g_fl_scns>` = mov esi,[ecx*4+g_fl_scns] |
| R-FL8 | 0x5BA229 | 7 | `\x8B\x94\x87\xC8\x00\x00\x00` | byte (runtime) | `8B 14 85 <&g_fl_scns>` = mov edx,[eax*4+g_fl_scns] |
| B-FREENONE | 0x5BA124 | 5 | `\xB8\x18\x00\x00\x00` | byte | `B8 20 00 00 00` (mov eax,kFreeCap): the panel stays hidden for every nb ≤ 32 |
| C-FL9 | 0x5BB305 | 8 | `\x8B\x4C\x83\x2C\x8B\x44\x83\x7C` | cave | `mov ecx,[g_fl_counts+eax*4]` · `mov eax,[g_fl_battles+eax*4]` · back 0x5BB30D |
| R-FL11 | 0x5BB40D | 7 | `\x8B\x8C\x93\xC8\x00\x00\x00` | byte (runtime) | `8B 0C 95 <&g_fl_scns>` = mov ecx,[edx*4+g_fl_scns] |
| R-FL12 | 0x5BC028 | 13 | `\x8B\x82\xEC\x1C\x00\x00\x8B\x7D\x10\x8B\x44\xB8\x7C` | byte (runtime) | `8B 7D 10 8B 04 BD <&g_fl_battles> 90 90 90` = mov edi,[ebp+0x10]; mov eax,[edi*4+g_fl_battles]. The owner load is dropped: EAX ends with the battle id as before (the owner it held fed only this load), and EDX is unchanged. |
| C-FL13 | 0x5BC1D0 | 6 | `\xF3\x0F\x2A\x44\x90\x2C` | cave | `cvtsi2ss xmm0,[g_fl_counts+edx*4]` · back 0x5BC1D6 |
| R-FL14 | 0x5BC25C | 7 | `\x8B\x84\x88\xC8\x00\x00\x00` | byte (runtime) | `8B 04 8D <&g_fl_scns>` = mov eax,[ecx*4+g_fl_scns] |

That is 14 sites: 8 caves, 5 runtime byte rewrites (ModRM mod 10 → 00, SIB base → 101, disp32 = DLL address; the existing `Disp` helper does not fit, so they need a `WriteBytes` with bytes built at install) and 1 byte patch. The five rewrite encodings were checked with objdump. Install them in ps2content stage 2 next to D-FREELIST, all or none.

Caves in the file's style (back addresses as `g_back_*` like the others):

```cpp
// C-FL1 0x5B9C3D: EAX = column, EBX = this. Back 0x5B9C47.
__declspec(naked) void Cave_Fl1() { __asm {
    mov eax, dword ptr [g_fl_battles + eax*4]
    mov dword ptr [ebx + 0x3ECC], eax
    jmp dword ptr [g_back_fl1] } }
// C-FL2 0x5B9DA2: ECX = column. Back 0x5B9DA7.
__declspec(naked) void Cave_Fl2() { __asm {
    mov ecx, dword ptr [g_fl_counts + ecx*4]
    push esi
    jmp dword ptr [g_back_fl2] } }
// C-FL3 0x5B9EC4: EDX = column. Back 0x5B9F2E.
__declspec(naked) void Cave_Fl3() { __asm {
    mov edx, dword ptr [g_fl_battles + edx*4]
    jmp dword ptr [g_back_fl34] } }
// C-FL4 0x5B9F24: EBX = this. Back 0x5B9F2E.
__declspec(naked) void Cave_Fl4() { __asm {
    mov ecx, dword ptr [ebx + 0x20C]
    mov edx, dword ptr [g_fl_battles + ecx*4]
    jmp dword ptr [g_back_fl34] } }
// C-FL5 0x5BA0B5: EDI = this. Back 0x5BA0BF.
__declspec(naked) void Cave_Fl5() { __asm {
    mov edx, dword ptr [edi + 0x20C]
    mov esi, dword ptr [g_fl_counts + edx*4]
    jmp dword ptr [g_back_fl5] } }
// C-FL6 0x5BA0D1: EAX = column, EDI = this. Back 0x5BA0DB.
__declspec(naked) void Cave_Fl6() { __asm {
    mov ecx, dword ptr [g_fl_counts + eax*4]
    mov esi, dword ptr [edi + 0x210]
    jmp dword ptr [g_back_fl6] } }
// C-FL9 0x5BB305: EAX = panel column. Back 0x5BB30D.
__declspec(naked) void Cave_Fl9() { __asm {
    mov ecx, dword ptr [g_fl_counts + eax*4]
    mov eax, dword ptr [g_fl_battles + eax*4]
    jmp dword ptr [g_back_fl9] } }
// C-FL13 0x5BC1D0: EDX = column. Back 0x5BC1D6.
__declspec(naked) void Cave_Fl13() { __asm {
    cvtsi2ss xmm0, dword ptr [g_fl_counts + edx*4]
    jmp dword ptr [g_back_fl13] } }
```

### 10.6 FreeListPost changes

D-FREELIST stays a post-hook on the vanilla builder. Hook_FreeList must call FreeListPost **unconditionally** once the FL sites are written. Today FreeListPost returns at once when `!g_active`.

1. **Always copy.** Record `g_fl_owner = self`. Fill every row j < kFreeCap with 0 / 0x18 / 0x32 (the vanilla pads). Copy rows j < nb (nb ≤ 19) from `self+0x2C`, `+0x7C`, `+0xC8`. Only then `if (!g_active) return;`.
2. **Insert into the DLL arrays.** The existing loop does this, with `nb >= kFreeCap` as the full test (today it is 19, with its log line). Never write the in-object arrays again: once nb > 19 they would overrun the difficulty count and list.
3. **Remove EvictStockBattle.** It is no longer needed: 19 stock + 5 new = 24 ≤ 32. `[Debug] freemode_all_ps2` then only widens the scenario filter.
4. **Set the current position.** Set +0x20C/+0x210 when the inserted scenario is `**(self+0xC)` (as today). The difficulty fields need nothing; drop the TODO.
5. **Optional: PS2 order** [a choice, not required]. Rebuild the columns by walking the PS2 order table instead of inserting by battle id.
   - Collect the stock scenarios the vanilla builder listed, add the new ones that pass the existing filter, then append column by column in the order of `kFreeOrder`.
   - `kFreeOrder` (PC ids, PS2 0x76C180 with 50-62 → 51-63): `0,1,2,3,4,63,5,6,7,51,8,52,9,53,60,10,11,12,13,14,15,16,17,54,18,55,19,20,56,21,22,23,24,25,57,26,27,28,29,30,31,32,33,34,35,36,37,38,61,39,40,58,59,41,42,43,62,44`.
   - Scenarios missing from the table (none expected) go last.
   - Because the stock columns move, set +0x20C after the rebuild to the column holding `**(self+0xC)`, stock or new (0 if none). The vanilla value would otherwise point at the wrong column.
   - Without this option, battles 25-29 come after 18, in id order.

### 10.7 Risks

- **A missed reader would see stale or shifted data.** The in-object arrays keep the vanilla build, so a missed reader would see the wrong battle (or garbage for column ≥ 19).
  - The inventory is closed by construction: every function of the object's vtable 0x722348 and both widget vtables was read; the generic list code (FUN_0055dfc0/e050/e0c0/e1c0/e6f0) only calls vtable slots; no other code holds the object.
  - Residual risk [low]: a computed jump into these functions. Only one jump table is in range, at 0x5B98AC (states 0-4, into FUN_005b98a0).
- **Singleton.** It is proven for the scene factory (§10.2). If a later patch ever creates a second Free Mode object, the R-sites must become caves that compare the owner with `g_fl_owner`.
- **B-FREENONE.** It is only needed when nb > 24. With 24 columns exactly the stock value already hides the panel. Keep it, because kFreeCap is 32.
- **Scroll.** 24 columns at 10 visible is the vanilla scroll path; it is not new behaviour [high]. The scroll bar's thumb size follows the count.
- **Name, sprite and preview for 25-29** come from ps2battles (B-FREENAME/R-FREENAME, C-FREELIST, C-PREVIEW/R-PREVIEW). Without ps2battles the columns show blank names and no preview, the same as today.
- **Not run in game.** None of this was run. The difficulty-list meaning of +0x1F8 is [med]: values and flow are read, the in-game labels were not checked.

## 11. Free Mode side label of PC 61 and 62 ("Cao Pi's Forces")

Battle 16 (Shi Ting) lists stock 38 and PS2 61 both as "Wei Forces Scenario". Battle 18 (Wu Zhang Plains) has the same problem with stock 43 and PS2 62. On the PS2 both new scenarios are "Cao Pi's Forces": the PS2 menu force bytes (ELF file 0x2AFB10) for PS2 60/61 (PC 61/62) are `[17, 3, 20]` and `[17, 4, 20]`, and name 17 of the pointer table at file 0x2795A0 is "Cao Pi's Forces" (string at file 0x2B19A0) [high]. Their scenario files carry force-name id 2 (Wei) in sec 0, on the PS2 too (`scenario_port.md` §1.2). The PS2 menu format string was not found in the ELF, the overlays or `extracted/ps2/`, so how the PS2 draws the line was not traced [low]. The only other PS2 copy of the string is a battle message in entry 0123 ("Cao Pi's Forces have arrived!").

**Mechanism: text, keyed on the force byte** [high]. Each of the three Free Mode drawers runs `sprintf(buf, "%s Scenario" (0x71E1FC), name)`, where `name = f < 0x11 ? names_0x74F9F0[f] : "" (0x71E1FB)` and `f = forces_0x716AC8[scn*3+0]`:

| Drawer | Force read (`g_scn_forces`) | Bound | Name read |
|---|---|---|---|
| FUN_005bb2d0 (the column's scenario list) | 0x5BB418 | 0x5BB420 `83 F8 11`, `jl` 0x5BB445 | 0x5BB44E `8B 04 85 F0 F9 74 00` |
| FUN_005bb600 (detail panel title) | 0x5BB6E4 (+0x5BB6EF/F7: enemy, third) | 0x5BB6EC `83 F9 11`, `jge` 0x5BB710 | 0x5BB712 `8B 04 8D F0 F9 74 00` |
| FUN_005bc220 (list item) | 0x5BC263 | 0x5BC26B `83 F8 11`, `jl` 0x5BC26E | 0x5BC277 `8B 04 85 F0 F9 74 00` |

FUN_005bb600 also passes all three bytes to FUN_00423df0 (call 0x5BB811), which writes `"%s  vs  %s"` (0x71E208) and, if the third is < 0x11, `" vs "` plus the third name. It has its own bounds at 0x423DF0 `83 F8 11` and 0x423E0B `83 FA 11`, and name reads at 0x423E04 `8B 0C 85 F0 F9 74 00`, 0x423E15 `8B 04 95 F0 F9 74 00` and 0x423E51 (third). 0x423E2C `83 FE 11` gates the third. Its other caller, 0x5EDAFE (in battle), passes battle-state force ids.

So the label keys on the force-name id, and two Wei scenarios necessarily share it. There is no per-scenario string or sprite, and no "Cao Pi's Forces" string in the PC exe or the `.mes` files [high].

**`g_scn_forces` is menu-only** [high]. A scan of every section of the exe for dwords in [0x716AC4, 0x716B60) finds only the five operands above (`kScnForcesSites`), and the DLL reads `kNewScn[].force` only to fill `g_scn_forces`. Gameplay forces (colours, AI, allegiance) and the in-battle names come from the scenario file. The other readers of 0x74F9F0 are 0x53E94F, 0x5EB67B, 0x5ECF57 and 0x5EDAFE→FUN_00423df0. All of them read the battle state `[0x75C430]` (+0x14, from the sec 0 header); they feed screens built from battle state (preparation, pause or in-battle; not identified one by one). 0x57328D (FUN_00573220, a typed name getter called from 0x42F0D2 and 0x53FA63) was not traced and stays stock. So a new value in `g_scn_forces[61]` cannot reach gameplay. Those screens still say "Wei Forces" for 61/62, as on the PS2.

**Other places.**
- The loading screen (FUN_005ab5c0, row 2c) draws only banner texture 0, the art, and no force name.
- The battle banner `btlNN_e.lzp` texture 2 cell (desc 0x713800 + 16·k, drawn by FUN_005555b0 modes 0/1/4) is a separate path. `k` = (number of scenarios < s with the same battle) mod 4, from the FUN_00571da0 loop over `g_scn_battle` 0-64 (B-BANNERLOOP) [high].
- 61 is ordinal 3 of battle 16 (after 38, 39, 40). 62 is ordinal 2 of battle 18 (after 43, 44). Both cells are stock pads that repeat cell 0 ("Wei Forces") [high, block compare]. The screen that shows the cell was not identified; FUN_00555500 is an in-battle event state machine [med].
- The same pad problem shows a wrong name for the other new scenarios on stock battles:
  - 52: btl05 cell 2 shows "Cao Cao's", should be "Yuan Shao's".
  - 55: btl09 cell 1 shows "Liu Bei's", should be "Liu Zhang's".
  - 56: btl10 cell 3 shows "Wu", should be "Shu".
  - 60: btl06 cell 3 shows "Sun Ce's", should be "Wei".
  - 63: btl02 cell 3 shows "Cao Cao's", should be "Sun Ce's".
  - Stock cells exist for Shu (btl18 cell 1), Wei (btl16 cell 0) and Sun Ce's (btl06 cell 0). The other two would be generated. Built 2026-12-23, see section 12.

### 11.1 Proposed fix (not applied)

**DLL: new name ids through a relocated name table.** It needs no caves, only disp32 and imm8 rewrites in the existing RELOC/kByte framework. Bytes were checked against the exe.

- `const char* g_force_name[0x15]`:
  - 0-16 = the stock pointers copied from 0x74F9F0.
  - **0x11 = 0x71E1FB ("")**, so "none" prints exactly as before.
  - 0x12 = "Cao Pi's Forces", 0x13 = "Yuan Tan's Forces", 0x14 = "Liu Yong's Forces" (PS2 names 17-19).
- RELOC "FORCE_NAMES", base 0x74F9F0 → `g_force_name`, operands 0x5BB451, 0x5BB715, 0x5BC27A, 0x423E07 and 0x423E18 (all `F0 F9 74 00`). 0x423E54 is only reached for ids < 0x11, so it may stay.
- B-FORCEBOUND, imm8 `11` → `15` at 0x5BB422, 0x5BB6EE, 0x5BC26D, 0x423DF2 and 0x423E0D. **Leave 0x423E2E (the third-force gate) at 0x11.** Raising it would append `" vs "` + "" to every two-force matchup.
- FUN_00423df0 is shared with the battle-state caller 0x5EDAFE. That caller is safe whatever its ids are: ids ≤ 0x11 print exactly as in stock (entries 0-16 are the stock pointers, 0x11 is ""), and ids ≥ 0x15 still print "". Only 0x12-0x14 change, and the load clamp (`stages.md`, not re-checked) keeps the battle state below 0x11.
- **All or nothing.** Raised bounds without the reloc would make id 0x12 read `[0x74FA38]`, past the 17-entry table, and pass that dword to `sprintf %s`. So write 0x12 into `g_scn_forces` at runtime, and only after both FORCE_NAMES and B-FORCEBOUND are verified and applied; otherwise keep 2. The reverse failure (reloc without bounds) only prints a blank name.
- The new names (15-17 characters) are shorter than the longest stock name, "Dong Zhuo's Forces" (18), so the `sprintf` stack buffers are not at risk.
- `kNewScn`: 61 `{16, 15, {0x12, 3, kForceNone}, …}` and 62 `{18, 17, {0x12, 4, kForceNone}, …}`. Optionally 51 → 0x14 (Liu Yong's). 53's third force (Yuan Tan's) keeps 12. Giving it 0x13 would also need `jge` → `je` at 0x423E2F (`7D` → `74`) and the 0x423E54 operand relocated (optional).
- No overlap with R-FL11 (ends 0x5BB414), R-FL14 (ends 0x5BC263) or the SCN_FORCES operands (0x5BB41C-1F, 0x5BB6E8-EB, 0x5BC267-6A).
- Result: "Cao Pi's Forces Scenario" in the list and panel title, and "Cao Pi's Forces  vs  Wu Forces" as the matchup.

**Data (companion; it does not change the menu).** `extracted/port/ui/battle/caopi/` (built by the scratch script `caopi_build.py`, using `battle_banners.force_cell`):
- `btl16_e.lzp` (cell 3) and `btl18_e.lzp` (cell 2) hold a generated "Cao Pi's Forces" cell (Ink Free, styled like btl25's "Liu Yong's Forces").
- The decompressed G1T differs from stock only inside that cell's 28×98 DXT5 blocks (asserted). Textures 0-1 and the other cells are stock bytes.
- Install as the loose files `mods\ui\battle\btl16_e.lzp` and `btl18_e.lzp` (LINKDATA names `ui/battle/btl16_e.lzp` and `btl18_e.lzp`; loose_files sets zsize 0, as the stock entries are).
- Sizes and md5: btl16 512,855 bytes, `ef0529b0b4c5e0cd057c9db6c3d40c39`; btl18 486,459 bytes, `b89bb364d26405bbe1de5c36027138ed`.
- Previews: `btlNN_2_forces_over_grey.png`.

## 12. The winner's name after a PS2 scenario on a stock battle [cells proven, not run in game]

**Symptom (author):** winning Xu Chang with Cao Pi's forces showed "Sun Ce's Forces". The screen draws the force cell of the battle banner (section 11, `k` = the scenario's place among those of its battle), and stock fills unused cells with the first name. All seven PS2 scenarios on stock battles landed on such a cell; the six on the new maps have sheets of their own (section 9).

| PC scenario | Battle | Cell | Showed | Now |
|---|---|---|---|---|
| 52 | 5 Guan Du | 2 | Cao Cao's | Yuan Shao's (generated) |
| 55 | 9 Cheng Du | 1 | Liu Bei's | Liu Zhang's (generated) |
| 56 | 10 Jing Province | 3 | Wu | Shu (stock art) |
| 60 | 6 Xu Chang | 3 | Sun Ce's | Cao Pi's (generated) |
| 61 | 16 Shi Ting | 3 | Wei | Cao Pi's (generated) |
| 62 | 18 Wu Zhang Plains | 2 | Wei | Cao Pi's (generated) |
| 63 | 2 Xia Pi | 3 | Cao Cao's | Sun Ce's (stock art) |

`python -I tools/ui/battle_banners.py sides` writes `ui/battle_sides/btlNN_e.lzp`, installed as `mods/ui/battle/btlNN_e.lzp` (step `ui.sides`). It refuses a cell that is not a repeat of the first one, and changes nothing outside the cell. The names are the ones Free Mode shows. The stock scenarios of these battles use other cells, so they are unaffected.
