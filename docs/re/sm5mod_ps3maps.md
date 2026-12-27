# SM5MOD: the PS3 Empires maps, the Special content and Meng Huo — what it is and whether we can use it

Method: a static read of the clone `ext_sm5mod/repo` (HEAD ca62915, v0.2.2). Nothing was built or run. One read-only `gh api` call listed the GitHub release assets. Paths are relative to the clone unless they name one of our files. All their addresses below come from the **EN** profile (`src/addr/profiles/profile_en.c`). The VAs in their `.c` comments are TW (`SM5_WIN.exe`) addresses and are not used here. "Ours" means this repository.

## 1. What they add

**Maps: ids 23-34, 12 maps, giving 35 in all.**

| Their id | Map | Built from |
|---|---|---|
| 23 | Jiangdong | PS3 Empires S23, patched back to the Special layout with PS2 data |
| 24 | Hebei | PS3 Empires S24, plus siege assets transplanted from PC S01 |
| 25 | Tongguan | PS3 Empires S25, heavily patched with PS2 data |
| 26 | Ruxukou | PS3 Empires S26 |
| 27 | Jieting | PS2 Special data, PC stock textures from S11/S15, and PS3 WinCamera27 |
| 28-34 | 7 maps found only in Empires ("Emp28".."Emp34"; 32 = "NanMan", with its own sky group 10) | PS3 Empires |

Sources for the table:
- `common_constants.py:110` `ALL_PORTED_MAP_IDS = (23..34)`.
- `build_common_maps.py:5-8, 3638`: "PS3 Empires for m != 27; PS2 Special + PC HD library for S27".
- `content_map.c:222-224` and `stage_profile.c:51-71` give the names.
- `s27_jieting.py:452-1624` lists the PC and PS3 inputs for S27.

**Maps 28-34 have no DW6-style scenario.** Empires-mode battle data was not examined. Two facts show this:
- The scenario→map table for scenarios 50..62 holds only 23, 4, 24, 25, 8, 9, 26, 27, 27, 5, 15, 17, 2 (`content_scenario.c:177-186`).
- Stage names 29+ are empty (`content_scenario.c:2205-2207`).

The only way into them is the debug option `[Content] ForceMap=0..34`. It forces a map under an unrelated scenario and moves spawns that land on unwalkable cells (`content_map.c:69-71, 903-1017`). Note that `content_map.h:4-5` ("24..28 PS2 Special + 29..34 reserved") is a stale comment that the code contradicts.

**Platforms.** "PS3 Empires" here is the **Traditional-Chinese PS3 *Shin Sangoku Musou 5 Empires*** (`DEFAULT_PS3_TW_DIR`, 5073 LINKDATA entries; `common_constants.py:25, 75`). The EU *DW6 Empires* disc (5521 entries) is read **only** by the EN text, voice and UI builders. PS2 Special (CHT and EN) and PSP Special (CHT) are also inputs.

**Scenarios.** 13 PS2 Special scenarios, numbered 50-62 as on PS2 (`content_scenario.c:147-200`):
- Battle groups 24-28 are the new maps. Btl slots 29-35 are "reused-map Special overlays".
- Victory type 7 (Hebei) is handled at `content_scenario.c:1667-1702`.
- Gimmicks are emulated in C for S23, S25, S26 and S27 (`content_scenario.c:264-1660`).
- It also adds 20 factions, 18 event opcodes, a 23-slot Musou Mode and 43 BGM tracks.

**Characters.**
- **6 SP movesets** (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yueying). The movesets and tier-0 weapons come from PS3 Empires (#4507.., `common_constants.py:158-167`). The tier-1/2 weapons come from `_ref/SM5_Special_PC_v*/special_mod/linkdata` (`common_constants.py:49-62`), which is **another PC mod's files, not a disc**.
- **Meng Huo** as character id 41 (§5).

## 2. Where the data comes from

1. **No KOEI data in the repository.** `assets/` holds only two screenshots (`screenshot_*.jpg`). `.gitignore` excludes `packs/`, `packs_*`, `movies_*`, `overrides*` and `work/`.
2. **The GitHub release is the core only.** v0.2.2 has one asset, `SM5MOD-v0.2.2-core.zip` (4.68 MB), plus a `.sha256` (checked with `gh api`). `tools/package_release.py:118-160` packs only the DLLs, the EXE, the configs and the READMEs. The release notes say "contains no original game assets".
3. **The content is converted KOEI data in optional packs.**
   - `packs/` (neutral): `maps_hd.portpak` (364 entries), `movesets_hd.portpak` (59), `menghuo_hd.portpak` (14), `audio_sfx.portpak` (10), and `BGMLink_ext.g1l` (43 tracks).
   - `packs_en/`: `musou_en`, `movie_en`, `menghuo_en`, `scenarios_en` and `ui_en` `.portpak` (109 entries in all), plus `voice_ext.bin` (638 clips).
   - `.portpak` layout: a 32-byte header {`magic[8]`, version, flags, count, index offset, u64 total}, then 32-byte entries {virtual id, flags, uncomp, comp, u64 offset, CRC32, reserved}, with optional LZ4 raw blocks (`vfs_portpak.c:41-60`).
   - `movies_en/`: 63 `.mp4`.
   - Counts are from `build_all.py:5-16, 108-160`. The file sizes are not in the repo.
   - The README says to "extract any optional asset packs into `_sm5mod\`", so prebuilt packs are evidently handed out somewhere. **Where, and in what form, is [unverified]**: nothing is on the GitHub release.
4. **The pipeline is the author's offline build, not a converter for players.**
   - `tools/port_assets/build_all.py` reads hard-coded `F:\Games\...` folders (`common_constants.py:21-41`): TW PC, EN PC, PS2 CHT and EN, PS3 CHT and EU `PS3_GAME\USRDIR` (an already-decrypted folder dump), and PSP CHT.
   - It also needs files that are not on any disc:
     - the author's earlier `_hdmod` HD UI pak and `texconv.exe`;
     - a conda environment with an AI upscaling model (`4x_IllustrationJaNai`);
     - ffmpeg;
     - the third-party `_ref/SM5_Special_PC_*` linkdata.
   - The layer-1 map, moveset and Meng Huo builders read the **TW PC** `LINKDATA_T`, using TW entry ids (`build_common_maps.py:3622-3623`).

**Verdict for us.** Their code converts from discs, so the *method* fits our rule of converting only the player's own copy. The *pipeline as written* does not: it is wired to CHT discs, TW PC ids, AI upscaling and a third-party mod. Nothing in it handles PS3 disc decryption.

## 3. How the engine accepts maps 23-34

**File side: a shadow archive plus virtual ids.**
- At index load they copy the LINKDATA archive object into a 4096-slot VirtualAlloc copy. They then swap the game's archive pointer to that copy (`vfs_portpak.c:717-765`, `vfs_portpak.h:16`).
- Every map family gets a virtual-id base: area 2200, alg 2320, mm 2360, ModelH..R 2400-2560, … WinCamera 3440 (`common_constants.py:104-149`, `content_map.c:85-115`). The file id is `VID_base + map`.
- At each id site, a naked stub does `cmp reg,23; jb stock; add reg,VID_BASE` (`content_map.c:483-575`). For stock maps it adds `g_map_link_id_delta`, which is +1 on EN.
- The folded size reads `[eax+ecx*4+disp]` get the same treatment (`DEF_ARCH_SIZE_REMAP`, ibid.).
- **No host-slot repoint.** Compare our §3.1 design in `map_extension.md`.

**The id rule is opposite to ours.**
- They move the "no map" sentinel: the immediate at **0x4041A8** goes from 0x17 to 35 (`content_ui_save.c:1909-1922`, `profile_en.c:1248`).
- They also move the scenario sentinel from 50 to 100 (0x404172, 0x5AA657).
- So **their map N is our N+1** for the Special maps, their scenario 50-62 is our 51-63, and their battle group 24-28 is our 25-29.
- Their id 28 (Emp1) collides with our Jie Ting.

**Tables and sites (EN).**
- The family id sites are `profile_en.c:1080-1089`.
- The tables move to 35 rows, with rows 23-34 lifted from PS3 eboot and RAM addresses (`content_map.c:128-262`, install code at `:1084-1631`).

**Conflicts with `ps2maps.cpp`.** "Same" means the same instruction. Their profile lists instruction starts and we list operand VAs, so 0x490298 and our 0x49029A are the same site.

| Their patch (EN) | Ours | Relation |
|---|---|---|
| 24 of the 34 `va_mh_inline` sites plus the minimap id `va_mh14_mmid` 0x5611EC: 0x429D78, 0x45EF50/0x45F520, 0x48261D..0x482693, 0x48AF5E, 0x48B062, 0x492D54, 0x492F06..0x493347, 0x49FF76/FFFD, 0x4A0031, 0x497EC3/EF, 0x4CF351/3A0, 0x4EE274 | our 25 (F-*, Z-SDF, Z-ACT, F-MM; `map_extension.md` §2.1) | **Identical sites.** Different semantics: virtual id vs host slot 22 |
| the other 10 `va_mh_inline` sites: far 0x4987AA/0x4987D4/0x49891C; briefing gate 0x48B8B3 plus the 5 briefing ids 0x48B8C0/0x48B8D2/0x48CE58/0x48CE70/0x48D325; sndstg id 0x59A022 | left stock (far flag 0; briefing goes through X-BRIEF; sndstg through X-SNDSTG) | They patch; we don't |
| M-T2 flag tables, 7 sites 0x490298..0x498CF0 | kWater/kFar/kEB74/kEB8C/kEBA8 | **Identical**; both relocate |
| shadow alpha 0x4F4296; `va_mh14_relocs`, 16 sites incl. layout 0x5611CA, rects 0x561489.. and positions 0x5614A6.. | k715660, kMinimap, T-MMRECT, T-MMPOS (we also move rect site 0x561A30, which they don't) | Same table set, nearly the same sites; both relocate |
| scenario→map table 0x716A94 (`dat_scen_map_50`, `profile_en.c:1273`) and battle group 0x716A60 | ps2content `SCN_MAP` | Both relocate |
| gate positions 0x429089/9D/AB | kGateSites 0x42908E.. | **Identical** |
| briefing size 0x5F3720/0x5F372D | kBrSizeSites 0x5F3723/30 | **Identical** |
| gimmickpac: 0x541180 load replaced, inline calls at 0x541244 and 0x54139C | X-GIM1 0x54123E (11 B), X-GIM2 0x541399 (8 B) | **Byte overlap** |
| briefing gate 0x48B8B3 (9 B), 0x48CE51, ship hook 0x48BE0E | X-BRIEF 0x48B8AD (6 B, ends at 0x48B8B3) | Adjacent; conflicting logic |
| sndstg gate 0x59A01B (`cmp 16h`→`22h`) + 0x59A022 | X-SNDSTG 0x59A015 (ends at 0x59A01B) | Adjacent; we clamp, they load real files |
| water 0x485242 (`cmp eax,6`, WPRF profile) | X-WATERH 0x48523C (ends at 0x485242) | Adjacent, same function |
| env function 0x49BFC0 entry replaced with a jmp | K-ENV call at 0x49C0AD into 0x49BFC0 | Ours would call their stub; both supply rows ≥ 23. Their sky rows 23-27 = 8, 7, 3, 5, 0 equal our K-ENV values (`content_map.c:168-173`): a cross-check |
| sun angles 0x54A1A2/0x54A326 (`fld [esp+ebx*8+0x9C/0xA0]`) | X-PAIR 0x54A13C (donor ebx) | Same stack table, different instruction |
| weather flags: whole FUN_0058FC90 replaced (`fix_engine.c`) | X-FLAGS4 0x58FE3A | Ours becomes dead code (see `sm5mod_review.md` row 2) |
| stage byte 0x4902BB | X-STAGEBYTE | Identical 8 bytes |
| "no map" sentinel 0x4041A8 | the id rule `map_extension.md` §1 relies on | **Semantic clash** |
| also patched by them: 0x5983DD (FUN_00598300 bound), 0x591930 (footstep/splash), 0x420874/0x420B00 (viewdata), gate HUD rects 0x716118 (sites 0x434507..3A), 0x541180 | we patch 0x420874 (B-VIEWBOUND, `ps2battles.cpp:189`); 0x716118 not at all; 0x5983DD and 0x591930 left bounded (`map_extension.md` §2.4) | Their Special rows there: weather slot 1 for Tongguan only; footsteps 14/16/14/16/16 for 23-27 (`content_map.c:178-200`) |

**Two findings for our own map 24-28 work:**
- **X-PAIR is the sun table [inferred: matched by the operand pattern `[esp+ebx*8+0x9C/0xA0]` in the same function; not decompiled].** The float pair is the CSun azimuth/elevation offset in degrees (`content_map.c:229-240`). Stock rows are mostly 0 (for example map 3 = 0/6.5 and map 5 = 0/8.2). Empires rows 23-34 are all 0. So our "[low]" X-PAIR (donor's sun offset) can become "0, 0".
- **Gate HUD rects may be broken on our maps [inferred, not checked in game].** `uint16[23][3][4]` at EN **0x716118** is read by map at 0x434507/0x43451A/0x43452A/0x43453A. We do not relocate it, so maps ≥ 23 read past it.
  - SM5MOD's note on TW: "map 25 Tongguan reads OOB … real Tongguan West/East gates … with no HUD name or friendly HP ring" (`content_map.c:266-270`).
  - Their rows: Hebei g0 = (120, 190, 280, 280); Tongguan g0/g1 = (80, 350, 200, 410) / (200, 350, 320, 410); others (0, 0, 10, 10) (`:1159-1175`). Units are 1/100 of world units. Their rows [24] and [25] are our [25] He Bei and [26] Tong Gate.
  - A grep of our `src` and `docs/re` for `7161[01]..`, `4345[0-3]..`, "gate HUD", "gate name" and "HP ring" finds nothing. So it is a possible gap in our He Bei and Tong Gate [inferred; check in game].
- **Their gate positions confirm ours, offset by 4000 in Y.** Theirs: Hebei (19500, 3550, 19919); Tongguan (16500, 4100, 40081) and (23500, 4100, 40081). Ours: (19500, 7550, 19919), (16500, 8100, 40081), (23500, 8100, 40081). X/Z match ours exactly. Y is 4000 lower because the PS3 HD ground of S24/S25 sits 4000 below the PS2-derived ground (`build_common_maps.py:367-376`).

## 4. Data formats and their conversion

PS3 Empires uses the **same KOEI engine formats as PC DW6**, big-endian. They are not PS2 formats, and the textures are not Sony GTF. The PS3 side is therefore mostly byte-swapping plus vertex re-layout, not a geometry rebuild like our PS2 path. Their self-test claims that converted PS3 S00 is byte-identical to PC S00 for area, alg, gnd/far g1t, briefing g1t, HIMP, the cells, Act and sndstg (`build_common_maps.py:3425-3460`) [their claim; not run].

| Data | PS3 → PC conversion | Where |
|---|---|---|
| LINKDATA.IDX/BIN | BE 12-byte records {uncomp, comp, block-table offset}, 0x800 alignment, multi-chunk LZP2 | `common_readers.py:1013-1067` |
| G1T textures | `G1TG` 0050/0060, platform 1 → `GT1G` 0500, platform 0. Header table bswapped; per-texture header bytes nibble-swapped; **DXT1/3/5 payload copied as is**. Minimap ARGB8 bswapped to BGRA8 | `:1175-1218` |
| Models | `MDLK0600` → `KLDM0060`. G1M: `G1MS 0031` → `SM1G 1300`. `G1MG 0043 "PS3"` → PC: vertex buffers re-laid with a dtype map (0x0A/0x0B grow 4→8 and 8→12/16 bytes, presumably half → float [inferred; the copy loop was not read]) | `:2702-3060` |
| Ground SDF | `_FDS0500` → `SDF_0050`. Chunks bswapped; RSX strip-restart index 0xFFFFFFFF turned into DX9 degenerate-triangle stitching | `build_common_maps.py:135-260` |
| Collision | `COLK0000`: bswap32, index slice bswap16 | `common_readers.py:2675-2700` |
| Opl2 objects | bswap32, then each stage row's +0x14..+0x20 restored as 6×u16 | `:2656-2673` |
| Small files | area/alg: header bswap, payload raw. Cells: u16 header. Act raw. Opl2w, sndstg, WinCamera: bswap32 | `build_common_maps.py:107-130, 263-285, 3349-3385` |
| Global tables | gimmickpac: PC 0-22 + PS2 23-27 + PS3 28-34. Empires replaced 23-27 with S00 dummies (`:290-326`). stg_env gets PS3 group 10 (`:328-338`). briefing_light gets PS3 rows 18-34 (`:340-346`). viewdata gets PS2 rows with (X, −Y−off, mapZ−Z) (`:348-417`) | |
| Motions | G1A and the 5-block moveset are converted | `common_readers.py:1484-1752` |

**Most of the work is undoing Empires.** Empires changed the Special maps. It:
- added bases, with their Opl2 rows, alg obstacle bits and minimap squares;
- stacked six base-facility models on each base;
- stripped the siege weapons;
- made the briefing dioramas monochrome;
- baked ship pedestals into Tongguan.

SM5MOD reverts all of this with PS2 data and PC stock assets:
- `patch_s23_jiangdong_special` (`:1226`) and `patch_s25_tongguan_special` (`:1470`);
- `strip_empires_base_facilities` (`:2602`);
- `transplant_siege_assets` (`:1755`);
- `transplant_supply_props` and `transplant_base_towers` (`:2271, 2772`);
- `restore_briefing_diorama_color` (`:1060`);
- `reorder_brief_base_to_area` (`:3227`).

That is the bulk of the 3,700-line builder.

## 5. Meng Huo

- **Sources (EN build).**
  - Body `N41_Moukaku.g1m` (PS3 TW #1734) and costumes #2987/#2988.
  - Moveset `65Moukaku.bin` (#4528, 33 attack remaps).
  - Three stone-pillar weapons (#4813-15/#4981-83) and the coconut projectile (#4849/#5017).
  - All of these come from **PS3 Empires** (`common_constants.py:263-275`, `build_common_menghuo.py:1-30`).
  - EN battle text, dictionary, SE bank 88 and ATRAC3+ voices come from the **PS3 EU** disc (#12, #36, #673-675, #5519). Dictionary pins come from PS2 EN #1450 (`build_menghuo_en.py:1-50, 197-206`).
  - The TW build takes dialogue voices from PSP Special (`common_constants.py:348-357`). The 49-node skill tree is "PSP official".
  - The UI art is AI-upscaled.
- **Slots.**
  - Character and unittype row **41**. Stock Yi Ji moves from row 41 to 331 (name id 331).
  - Model id 73, motion id 65, weapon group 48 (weapons 144-146, models 147-149, coconut model 190).
  - 33 bullets relocated into a 299-row BulletData (266-298), 19 dead `effg1e` slots, SE bank 67 (voice group 54), voices 4601-4653.
  - Sources: `common_constants.py:232-357`, `content_menghuo.c:1-35`.
- **Runtime.** `content_menghuo.c` is 129 KB. It expands the unittype, skill, name, weapon-name, faction-group, character-height and motion-base tables, and adds model, texture and motion routing to virtual ids 2110-2125. It also changes the save sidecar, the HUD icon UV routing and the SE bank.
- **Clash risk with us.** We use unittypes 326-330 for Han Sui's generals (`ps2content.cpp:1615-1690`). Their row 331 for Yi Ji sits next to ours; whether 331 is free in our layout is [unverified]. Their 299-row BulletData and `effg1e` slot reuse would need checking against our PS2 moveset ports.

## 6. Recommendation: "maps from your own DW6 Empires PS3 disc"

**Not now.** Split it into three products:

**A. HD versions of our 24-27 (Jiang Dong, He Bei, Tong Gate, Ru Xu Kou) from Empires S23-S26.** This has the most value: real PC-format geometry and textures in place of our PS2 rebuilds.
- **What it takes:**
  1. A port of their format converters (about 1.5k lines; mostly mechanical, MIT, with attribution).
  2. The "de-Empires" surgery above, driven by the player's PS2 disc, which we already read. Our gameplay files (area, alg, scenarios) come from PS2 and would stay; the PS3 Opl2, cells and minimaps need the cleanup.
  3. A +4000 Y shift for He Bei and Tong Gate on our PS2-derived positions (gates, viewdata, any Y we hard-code).
  4. **More than new file contents.** Their rows give far = 1 for S24-S26 and water (Opl2w) = 1 for S23, S25 and S26 (`content_map.c:131-145`; their ids). Ours are 0 for all of 24-28, with the far sites unpatched and no Opl2w built. So either we patch the 3 far sites, set those flag rows and serve Opl2w and far files, or we drop those PS3 assets. The host-slot id logic itself can stay.
- **Effort:** large (weeks). Their de-Empires code is hand-tuned per map (row counts asserted, rectangles hard-coded).
- **Unknowns:**
  1. **Western disc ids [unverified].** EU has 5521 entries against TW's 5073, and every family id in `build_common_maps.py:3349-3385` is a TW constant. No TW→EU or →US mapping exists in their code. It would have to be found by scanning headers (area = 50,176 B, `MDLK`, `_FDS`, `G1TG` …). The US disc was not looked at.
  2. **Decryption [unverified].** Players must supply a decrypted `PS3_GAME\USRDIR` (a CFW PS3 or a compatible BD drive plus IRD key). That is a high bar and outside anything we can automate.
  3. **The self-test is a claim.** The PS3→PC S00 byte-exact check is theirs, untested on a western disc.

**B. The 7 Empires-only maps (would be our 29-35).**
- **What it takes:**
  - Authoring every scenario ourselves: bases, officers, events, victory. They have no DW6-style scenario in SM5MOD and are reachable only through ForceMap. Whether Empires-mode battle data could seed scenarios was not examined.
  - Tables to 36 rows (sky group 11, stg_env group 10, weather, footstep, sun, briefing sizes, minimap, gates).
  - The far-ground sites we leave unpatched.
- **Effort:** very large. **Value:** low. **Not recommended.**

**C. Meng Huo.**
- **What it takes:**
  - The PS3 Empires disc for model, moveset and weapons. The EU or US PS3 disc, or PS2 or PSP, for text and voice.
  - A new unittype/model/motion/bullet/effect slot plan that coexists with our PS2 character ports.
- **Effort:** very large (their C runtime is ~130 KB plus ~165 KB of builders).
- **Unknowns:** the same disc unknowns as A, plus our free slots.

**No shortcuts.** Do not adopt their content modules, and do not run SM5MOD's content next to ours:
- their 0x4041A8 sentinel moves our "no map" rule;
- 25 file-id sites are identical to ours, as are about 30 table-relocation operands;
- X-GIM1/2 overlap at the byte level;
- the shadow archive replaces the archive pointer that our loose-file and host-slot code edits [inferred].

Both mods are also `dinput8.dll` proxies.

**Cheap wins, independent of A/B/C:**
- relocate the gate HUD rect table at 0x716118 (4 sites) for our He Bei and Tong Gate;
- set X-PAIR to the sun angle (0, 0) for new maps;
- use their stock-row facts (sky group, weather, footstep tables) as cross-checks.

## 7. Checked on our own European disc (BLES-00540, 2026-12-25)

The disc is readable with `tools/ps3/empires.py`, so the "decryption" unknown does not apply to the author's copy. It holds 35 maps. **Reconsider section 6: product A is worth it, ground first.**

| Entry (map k = 0-34, k as on the PS2) | What |
|---|---|
| 1333 + k | object textures (`S##-Model.g1t`) |
| 1368 + k | `LDM` packs, purpose not read |
| 1438 + k | collision |
| 1158 + 35 f + k, f = 0-4 | model packs, probably H, M, L, C, R by their sizes |
| 1473-1542 | terrain, `_FDS` (56 + 12), order not worked out |
| 1543 + k | ground layers and blend maps (`stageNN.g1t`) |
| 1578 + k | ground image 2048 x 2048 (`stageNNlow.g1t`) |
| 1827 + k | STEP |

- **Which maps:** STEP compared cell by cell with ours: 23 Jiang Dong 0.75, 25 Tong Gate 0.69, 26 Ru Xu Kou 0.44, 24 He Bei 0.35; each is the best of all maps of its size, but the lead of 24 is small. **27 is not Jie Ting** (another size, 97 textures): that map stays with the PS2 disc.
- **Object textures: no gain in size.** 283, 286, 278 and 182 textures, 65,536 pixels in the middle; ours have 268-326 of the same size, because most props are the PC's own. Only the 62 groups found on the PS2 alone would get better.
- **Ground: a large gain.** Ours is painted from PS2 data and the layers of a donor map (ps2_maps.md 13). The original has paths, moss, fields, snow and rock painted by hand. Rivers, islands and roads lie at the same places in both images, so the layers and blend maps may fit our terrain as they are [to be tested; the terrain names its layers].
- **Music:** `BGM/BGMLINK.G1L` (big-endian, 153 streams, ATRAC3+, 6 channels, 48 kHz). Tracks 40, 41 and 42 are the three PS2-only battle themes, compared by loudness curve: 0.86, 0.90 and 0.95, the next best 0.35-0.60. Tracks 0-39 are the PC's (14 checked by the same test; 33 is silent in the test and says nothing).
- Order proposed: music, ground textures, terrain with far ground and water, the PS2-only props. Every map keeps the PS2 version as the second source.

## 8. Warriors Orochi 3 Ultimate has DW6 maps too, with Jie Ting (2026-12-26)

Archive 002, 48 stages, stage i = the i-th entry of each family. The open ground of our maps (`stageNN-NoEnter.celbin`) was laid over the ground colours of its map pictures (12985 + i), each cut to its own edges, 64 x 64 points, correlation:

| Our file number | Stage i | Match | Next best |
|---|---|---|---|
| 24 Jiang Dong | 41 | 0.50 | 0.29 |
| 25 He Bei | 43 | 0.53 | 0.25 |
| 26 Tong Gate | 7 | 0.47 | 0.21 |
| 27 Ru Xu Kou | none | 0.30 | 0.29 |
| **28 Jie Ting** | **16** | **0.54** | 0.23 |

Stock maps with a clear match: 1 = 21, 5 = 5, 6 = 6, 8 = 9, 11 = 12, 14 = 10, 15 = 17, 17 = 19.

- **Families:** 12263 + i ground layers in pairs of colour and normal map (Jie Ting: grass and rock 2048 x 2048, gravel, moss and earth 1024 x 1024; ours 512); 12714 + i textures of the props, 14-57 MB; 12337 + i terrain with its blend maps (section 11); 12115 + i object layout `BO2O` (= Opl2 big-endian name); 12562 + i collision `COLK`; 11892 + i `GTSO`; 12411 + i placement and picture of the grass; 12485 + i model packs [by size]; 12985 + i map picture. 13483 + i are paintings for the menus, not grounds.
- **Use:** Jie Ting's layers can replace the borrowed ones at once under our own blend maps. Its real blend is read since section 11. The other three maps are the second source for a player without the Empires disc.
- **Videos on the Empires disc:** 1280 x 720, 59.94 frames, H.264 at 8-11 Mbit/s or MPEG-2 at about 17. PARAM.SFO allows 720p at most, no 1080p. The Xbox 360 movies have about 2.4 Mbit/s.

Order of sources: Jiang Dong, He Bei, Tong Gate: Empires, WO3U, PS2. Ru Xu Kou: Empires, PS2. Jie Ting: WO3U, PS2. Scenarios, bases and events always come from the PS2 disc.

## 9. Every DW6 map against both games (2026-12-26)

Replaces the shorter list of stock maps in section 8.

**Empires, maps 0-22: no gain.** Same cells (NoEnter 98-100 % equal), object and ground textures of the same size, ground layers mostly byte-identical, the 2048 x 2048 ground image 84-95 % byte-equal (packed again). On 6, 7, 14, 15, 16, 20 and 21 it lacks most object textures. Only 23-26 (Jiang Dong, He Bei, Tong Gate, Ru Xu Kou) are worth taking.

**WO3U, all 66 stages with a map picture:** 14 matches, all with the same proportions, not mirrored, confirmed by eye. Method: our walkable cells over the ground of the picture, 64 x 64 points, small changes of size and place. Stage names: archive ENG entry 33, in order of i.

| DW6 map | WO3U stage | Match (next other stage) | Its ground |
|---|---|---|---|
| 1 Hu Lao Gate | 21 Hulao Gate | 0.72 (0.22) | snow, as in DW6 |
| 5 Xu Chang | 5 Xuchang | 0.40 (0.25) | **lava layer** |
| 6 Chang Ban | 6 Changban | 0.57 (0.27) | autumn, as in DW6 |
| 8 Cheng Du | 9 Chengdu | 0.51 (0.22) | close, greyer |
| 9 Jing Province | 2 Nanjun (72 is a variant) | 0.64 (0.37) | **lava layer** |
| 10 He Fei | 11 Hefei | 0.40 (0.35) by eye | **lava layer** |
| 11 Mt. Ding Jun | 12 Mt. Dingjun | 0.53 (0.25) | **lava layer** |
| 14 Han Zhong | 10 Yangping Gate | 0.61 (0.28) | green; DW6: dark mud |
| 15 Shi Ting | 17 Mt. Xingshi | 0.47 (0.26) | grey; DW6: warm yellow |
| 17 Wu Zhang Plains | 19 Taoshui | 0.45 (0.25) | bright green; DW6: dark autumn |
| 24 Jiang Dong | 41 Jiangdong | 0.51 (0.28) | **lava layer** |
| 25 He Bei | 43 Liaodong | 0.53 (0.28) | **lava layer** |
| 26 Tong Gate | 7 Tong Gate | 0.62 (0.23) | paler, less wild than Empires |
| 28 Jie Ting | 16 Jieting | 0.54 (0.27) | close |

24-28 are our file numbers. No match: 0 Yellow Turban, 2 Xia Pi, 3 Yuan Shu, 4 Guan Du, 7 Chi Bi, 12 Fan Castle, 13 Yi Ling, 16 He Fei Castle, the five challenge maps, 27 Ru Xu Kou. Stage 55 is an open field and matches everything a little: ignore it.

- **Sharpness:** WO3U's layers are 1024 or 2048 (Xu Chang partly 512) with normal maps, DW6's 512, two of them 1024. But DW6 has 12 layers per map and WO3U 4-7, so DW6 has more kinds of ground. The normal maps have no use in DW6 so far.
- WO3U has more cliffs and larger bases inside the same outline. How much of a map its lava covers was not measured; the author's rule: a map with lava is left out.

## 10. The Empires ground on our terrain (2026-12-26, `tools/ps3/stage_ground.py`; installed and approved by the author)

`python -I tools/ps3/stage_ground.py build <disc> <folder with our stageNN.sdf> <out>` writes `stageNN.sdf`, `stageNN.g1t` and `stageNNlow.g1t` for 24-27. The PS2 build is only read and stays the version for players without the disc.

- **Terrain on the disc:** 1473 + k near, 1508 + k far. Same chunks as the PC's `SDF_`, big-endian; in `SDFV` the height is a u16 followed by 0 and the colour is four plain bytes, in `SDFX` the flags are plain bytes. The triangle lists use the restart index and are not needed.
- **Test on the 23 regular maps** (`test`): layer lists, tiling, material values and headers equal the PC's files; the colour blocks of the distant ground agree in 98.8-100 %. The rest is KOEI's own second compression. So **Empires did not change DW6's ground colours**, and its four special maps carry DW6's own grading. No colour correction is applied to them.
- **Same map:** equal grid sizes; heights against ours, correlation 0.990 / 0.902 / 0.973 / 0.992 (24-27), middle difference 19 / 6 / 25 / 33 units, He Bei and Tong Gate 4,000 lower. Differences above 500 units lie in the mountains outside the playing field and under Tong Gate's four ships (Empires' pedestals).
- **Taken from Empires:** layers, blend maps, `SDFX`, `SDFB`, `SDFM`, `SDFT`, layer bits of `SDFC`, `SDFV` colours, texture width in `SDFL`, distant ground. They belong together: Tong Gate's donor had `SDFM` 1.8 with dark vertex colours, Empires has 1.0 with bright ones.
- **Ours stay:** heights, normals, triangles, diagonals and solid cells; so collision, bases, gates, gimmicks and bridges do not change. Empires' hole cells (0 / 192 / 1,592 / 72) are solid in ours and had layers already.
- **Every camp, gate, floodgate and ship of ours lies on its painted place** in all four maps (drawn over the ground, checked by eye).
- **Mean colour, PS2 / Empires / our painting:** 24: 70 72 62 / 72 73 55 / 69 66 45. 25: 84 83 81 / 119 121 121 / 114 117 118. 26: 73 73 64 / 86 84 65 / 83 82 70. 27: 97 88 74 / 105 93 69 / 104 97 64. Ru Xu Kou becomes autumn brown as on the PS2; ours was too green.
- Open: brightness against the props under the PC's light (`SDFM` with the light preset), only the game shows it.

## 11. How DW6 mixes its ground, and Jie Ting from Orochi 3 (2026-12-26, `tools/wo3u/stage_ground.py`; installed and approved by the author)

**DW6's own rule** (checked on stock files):

- `stageNN.g1t` = n layers (DXT5) + ceil(n / 3) blend maps (DXT3), two texels a cell. Mixing is a sum: in each map red, green, blue = shares of its three layers within the map (together 255), alpha = share of the map. All alphas of a texel add up to 1. Result = sum(alpha x mix) x vertex colour x first value of `SDFM`.
- The number in `SDFX` is the cells per repeat of the layer.
- `stageNNlow.g1t` is the same mix without the vertex colours (stock maps: 1.03 times as bright), its alpha the mix of the layer alphas.
- Where the alpha of a map is 0 its colours run on for a few texels. Black there gives dark lines between maps.
- Table of a `GT1G0500` file: offset 0x1C + 4n, entries relative to the table.
- **Our PS2 painting (`tools/stage/ground_paint.py`) broke the first rule until 2026-12-26:** its colours were not normalised, so the near ground was 1.2-2 times too dark against the distant one (24: 1.5, 25: 1.4, 26: 1.2, 27: 2.0, 28: 1.6). Fixed; it stays the way for players without the other games (section 12).

**Orochi 3's terrain:** archive 002, 12337 + i, a pack of 7 parts. Part 0 is `KFTK0620`:

| Where | What |
|---|---|
| 0x24 | number of layers |
| 0xB0, 32 bytes each | colour texture, normal texture, kind (u16), 2 bytes, 1 / scale u and v (f32; negative v = cliff, projected from the side) |
| from 0x170, 24 bytes each | draw record: way, shader, 2 bytes with the blend map second, number of layers, layer a, layer b, 0xFF, then first vertex, vertices, start, faces (u32) |
| `GT1G0600` | blend maps, DXT1 1024 x 1024, same grid as DW6 (125 units a texel), one map for every set of three layers that meet |

Shaders 0x21 / 0x23: two layers, way 1 = red + green, 2 = green + blue, 3 = blue + red. 0x10 / 0x12: one layer, way 0 / 1 / 2 = red / green / blue. Each texel belongs to one layer only, there are no soft transitions in the maps. Parts 1 and 3 = baked light 2048 x 2048, 2 = cube maps, 4-6 = shaders. Colour textures: 12263 + i.

**Block encoder (fixed 2026-12-26, `ground_paint._colour_block`):** it took the lowest and highest value of every channel as end colours. In a blend map one channel falls where another rises, so the mix was off by 13 % on average, seen as squares of 500 units. Now 2 %. The PS2 painting of maps 24-28 was made again with the new one (section 12).

**What the tool does:** adds the layers up, rounds the borders (5 texels), writes them by DW6's rule. Heights, triangles, solid cells and so all bases and gates stay ours. **Colours:** DW6's, never Orochi 3's. For Jie Ting they come from the PS2 map picture through the change KOEI made on 17 maps that exist on both (27,200 points): brightness = 0.37 x + 56; tone (colour / brightness - 1) red 0.57 x + 0.04, green 0.84 x, blue 0.55 x - 0.13, that is paler and warmer. The layers get the brightness and half of the tone, the vertex colours the rest over about 2,000 units. Stray tones inside a layer are halved.

**Regular maps keep DW6's own ground.** Tried with Chang Ban in the same way: 12 layers in DW6 against 5 in Orochi 3; the golden grass and the red leaves are lost. Hu Lao Gate was not built: one colour channel there serves two layers depending on the place, and nothing speaks for a better result.

## 12. In the launcher, and what else of Empires is worth taking (2026-12-26)

**Two entries** (`tools/manager/mgr_mods.py`, installer_pipeline.md 9): `ground_empires` (24-27) and `ground_jieting` (28, needs the PS2 disc too, for archive entry 975, the map picture the colours come from). Both are built on the terrain of the PS2 content and fall back to its painting.

**Checked with `dw6manager.py mods` in a test copy of the game** (stock exe, the new PS2 painting under it, all games given as the discs and folders they are): the 15 files are byte for byte those installed by hand on the author's PC, though these were built on the older PS2 painting. So nothing of the painting below shows through. Switching both off brings the 15 files of the PS2 painting back, switching on again needs no disc. Times: Empires about 20 seconds, Jie Ting about 2.5 minutes. An install through the launcher's window, and taking over an install by hand that has these grounds, were not run (`mgr_adopt.py` tells them by the size of one file).

`tools/wo3u/stage_ground.py` refuses a base that is not the PS2 painting (12 layers): it multiplies the vertex colours, so a second pass would tint the ground twice.

**The PS2 painting was made again for all five maps** with the fixed blend maps; heights, normals, solid cells, diagonals, triangle lists and vertex colours are equal to the older build, only the layers of the cells differ (71-97 % of the cells). `tools/manifest.tsv` has the new checksums. `sdf_compile.py` took 220-410 seconds a map on a busy PC.

**What to take next** (read from the disc, nothing built; k = our file number - 1):

| Part | On the disc | Gain | Verdict |
|---|---|---|---|
| Mountains on the horizon (`stageNNfar.sdf` + `far.g1t`) | 1508 + k, 1613 + k | Our five maps have none; 14 stock maps do. **Tong Gate's is byte for byte the one of map 11, Ru Xu Kou's the one of map 5** (both compared on the disc), so for these two the PC's own `stage11far.sdf` / `stage05far.sdf` should do, without the Empires disc; their `far.g1t` differ from every stock one and come with the disc. He Bei has its own terrain. Jiang Dong has only the filler that 11 maps share, so nothing. | **Done 2026-12-26** (ps2_maps.md "Horizon"). Before: the far table is ours already (`g_far` in `ps2maps.cpp`, 0 for new maps); open are the three file-id sites of section 3 and, for He Bei, the triangle lists (restart index, section 10) |
| Props found only on the PS2 | 1158 + k (H), 1193 + k (M), 1228 + k (L), 1263 + k (C), textures 1333 + k | 62 groups, converted from PS2 meshes now; Tong Gate's gate and walls are the ones a player sees most | Second, one model at a time in place of ours, with our placement and collision |
| Water | meshes 1298 + k, places 1403 + k (`Opl2w`: 50 / 1 / 57 / 53 entries) | One level a map: Jiang Dong 4,880-4,890, Tong Gate 8,030 in our heights, Ru Xu Kou 3,780. Ours has the terraces of the PS2: 4,880 + 3,680; 7,780 + 7,080 + 8,500; 3,330 + 3,780 | **No.** The levels do not fit our river beds and the wading cells; Tong Gate's would put 9,640 open cells under water |
| Plants | no family of their own found; trees are props in the model packs | not measured | with the props |
| Object textures, bases, gates, collision, cells | | none (section 7), or changed for Empires | ours stay |
