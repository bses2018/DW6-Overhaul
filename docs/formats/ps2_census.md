# PS2 LINKDATA census (SLUS-21774)

This is a map of all 1,463 entries in the PS2 `LINKDATA.BIN`: what each one is, how its index order lines up with the PC archive, and which entries hold the Special-only content (six movesets and five stages). The work is static analysis only.

- **Census CSV:** [extracted/lists/ps2_census.csv](../../extracted/lists/ps2_census.csv), one row per entry. Columns: stored and decompressed size, magic, container type, sub-file count and magics, category, label, PC equivalent, note.
- **Tools** in [tools/ps2/](../../tools/ps2/) (standard library only; run with `python -I`):
  - `census.py` regenerates the CSV. The range map in it is the machine-readable form of this document.
  - `ps2fmt.py` is the shared reader: entry loading, LZP2, and the LINK, TBL, OFS and string-table parsers.
  - `link_unpack.py` unpacks `LINK` sub-containers. With `--any` it also unpacks TBL, OFS and SEC packs.
  - `tim2png.py` converts TIM2 to PNG (4/8-bit with CSM1 CLUT, and 16/24/32-bit).

## Corrections to earlier assumptions

- **The `.lzp2` files in `extracted/ps2/` are still compressed.** For example, `0000.lzp2` is 63,744 bytes stored and 130,560 bytes once decompressed. The PS2 index has no decompressed-size field, so `ps2fmt.lzp2_unpack` walks the blocks until the `LZP2` magic stops. All 22 entries decompress cleanly. The CSV gives both sizes.
- **Many PS2 data formats are the PC formats.** The PS2 is not entirely a separate lineage:
  - These entries are byte-identical to their PC counterparts: `area/area00-22` (most of them), `algo/algdata.bin`, `algo/alg22.bin`, `common/aform.bin` and `ui/skill_tree.bin`.
  - The motion containers (`.bin`, `.bin2`), `WeaponData.bin`, `message_e.bin`, the scenario files, `WinCamera##.bin`, `PtnData.bin` and `BulletData.bin` share their headers and layouts with PC.
  - Only the render assets use different formats: `PS2 ` models, `tm3 `/`TIM2` textures, and stage geometry.

## Container formats found

| Name | Layout | Where |
|---|---|---|
| `LINK` | `"LINK"`, u32 count, u32 unit (0x10), u32 0, then `{u32 offset/unit, u32 size}[count]`. Sub-files are 16-byte aligned. | 1175-1345 |
| TBL | u32 count, then `{u32 offset, u32 size}[count]`. Headerless; same as PC scenario/area/algo files. | scenarios, area, algo, 5/7/10/11/35/36, 1346-1348 |
| OFS | u32 offsets; the first offset is the header size. The header is padded with the byte value `4*n`. | 948-975, 1032-1059, 1435… |
| SEC | u32 n (5 or 6), u32 section sizes; data starts at 0x20. Identical to PC `action/unit/motion/*.bin`/`.bin2`. | 157-269, 270-353, 356-396 |
| STR | u32 count, u32 offset[count], NUL-terminated strings. | 1459-1462 |

**KSEF and LINK.** Entry 1175 is a `LINK` holding a pool of 314 `KSEF` records, each tagged `"KSEF0137"`. Entry 1176 is a second pool of 314 in which 106 records are identical to 1175.

Each `LINK` in 1177-1345 is a subset of the pool. Its sub-file 0 is `u16 n, u16 pool_id[n]`, and sub-file k+1 is byte-identical to pool entry `pool_id[k]`. This holds for all records in 1177 and 1178. In 1330 only 66 of 117 match pool 1175; the rest probably come from 1176.

The 314-record pool is about the size of PC `effg1e` (291 effects). KSEF is probably the PS2 effect format, but this is unconfirmed.

## Archive map

PS2 order follows PC name order section by section:
- Common tables come first (PC 9-17).
- Then area, scenario and algo, in PC order (PC 178 → 201 → 251).
- Then unit motion, models and weapons.
- Then the per-stage blocks, with UI and text last.

Per-stage blocks have 28 entries where PC has 23, and per-character blocks have 41 entries, as on PC.

| Ids | Count | Category | Content | PC equivalent / evidence |
|---|---|---|---|---|
| 0-3 | 4 | ui | Boot/UI TIM2 (0-1 LZP2) | |
| 4-15 | 12 | table | unittype, skill, aform (identical), job, tmparmy, basespace, message_e (10), gimmickpac (11, 28 sub-files), ?, ?, WeaponData (14), WeaponModelData (15) | `common/*`, `action/weapon/model/*.bin`; headers match |
| 16-32 | 17 | ui | UI TIM2 and TIM2 packs (19, 23, 25); 30 and 32 are LZP2 | |
| 33 | 1 | ui | skill tree | `ui/skill_tree.bin`, identical |
| 34-36 | 3 | table | unknown TBL packs | |
| 37-64 | 28 | stage | area data, stage k = id-37 | `area/area00-22.bin` (19 of 23 identical) |
| 65-127 | 63 | text | Scenario k = id-65: battle script, base names, dialogue (English) | `scenario/00-49sn_e.bin`; same 11-part TBL |
| 128 | 1 | stage | AI data | `algo/algdata.bin`, identical |
| 129-156 | 28 | stage | AI data, stage k = id-129 | `algo/alg00-22.bin`; 151 = alg22, identical |
| 157-221 | 65 | motion | Motion set A, unit k = id-157 (0-40 officers, 41-47 generals, 48-64 soldiers/animals/siege) | `action/unit/motion/NNName.bin`. Soldier slots 48/49 are duplicated as on PC. |
| 222-269 | 48 | motion | Motion set B: 41 officers + 7 generals | Generals byte-identical to set A. Slot groups 8-11 and 15-18 of the motion size table are swapped compared with set A. |
| 270-310 | 41 | motion | Per-officer 6-section data (unknown format) | Clone groups are byte-identical |
| 311-353 | 43 | motion | More 6-section data, order unverified | |
| 354 | 1 | motion | Pattern data | `PtnData.bin` (same header) |
| 355 | 1 | motion | Pattern motions? | unconfirmed |
| 356-396 | 41 | motion | Officer `.bin2`, k = id-356 | `NNName.bin2`; PC slot 39 is `47General_Fan.bin2` |
| 397-437 | 41 | model | Officer `PS2 ` models (46-51 bones), k = id-397 | P00-N40 g1m (order assumed) |
| 438-443 | 6 | model | Generals (34-37 bones) | G41-G46 |
| 444-456 | 13 | model | Soldiers and captains | S47-S59 (mapping unverified) |
| 457-467 | 11 | model | Horses, animals, siege | unverified |
| 468-631 | 164 | texture | `tm3 ` officer textures, 4 per officer: 256x384 and 256x192 for each of two costumes | `*_A/_B.g1t` |
| 632-679 | 48 | texture | `tm3 ` generic unit textures | |
| 680-793 | 114 | weapon | `PS2 ` weapon models (see weapon table) | W000-W189 |
| 794-883 | 90 | weapon | Weapon TIM2, 1:1 with 680-769 | W*.g1t |
| 884-888 | 5 | weapon | Shared prop textures (wood, stone, …) | |
| 889-916 | 28 | stage | Win camera, stage k = id-889 | `action/location/WinCamera00-22.bin` (96 bytes; same first words) |
| 917-919 | 3 | misc | Item models (18 `PS2 `), item textures, BulletData | `action/item/item.bin`, `.bin2`, `BulletData.bin` |
| 920-947 | 28 | stage | Per-stage `{offset, 0x80000004}` record table | unknown |
| 948-975 | 28 | stage | Per-stage OFS pack: one 256px TIM2 + 9 data parts | maybe briefing/height map |
| 976-1003 | 28 | stage | Minimap TIM2 256x256 | `ui/minimap/mm00-22` |
| 1004-1031 | 28 | stage | Stage texture bank (~100-140 TIM2) | |
| 1032-1059 | 28 | stage | Stage geometry (OFS, 13 parts, ends with `SSD__000`) | `stage/ground` + `stage/obj` |
| 1060-1087 | 28 | stage | `ACT `: `BASE` (bases) + `SIEG` | |
| 1088-1115 | 28 | stage | `POIN`: ARCH/ENGI/CORP/LADD points | |
| 1116-1143 | 28 | stage | `slop` | |
| 1144-1174 | 31 | stage | `STEP`: 1144-1171 = stages 0-27; 1172 = S02-step2; 1173 = S12-step2; 1174 = stage 25 step2 | `stage/cell/S##-step*.bin`; every PS2 grid is exactly half the PC grid |
| 1175-1345 | 171 | effect | `LINK` of `KSEF` (pool + subsets; see above) | probably effects |
| 1346-1352 | 7 | effect | CLT2 palettes, TIM2 pack, efffix (1350), … | `effect/efffix.bin` header |
| 1353-1434 | 82 | unknown | Records with header `0x51` | |
| 1435-1458 | 24 | ui | UI screens (mostly LZP2), `MMAP` (1445), `DICH/DICC/DICB/DICW/DICT` dictionary (1450) | `ui/*.lzp` |
| 1459-1462 | 4 | text | Bios (23), objectives (63), Musou narration (276 = 23 x 12), Japanese help (Shift-JIS) | |

## Stage index k

**k = 0-22 is PC S00-S22 and k = 23-27 are the five new stages.**

- **STEP sizes.** PS2 STEP 1144+k has exactly half the PC grid for every k ≤ 22. For example, PC S04 is 0x140x0x180 and PS2 is 0xA0x0xC0.
- **Identical files.** `area`, `algo` and `WinCamera` match PC at the same k.
- **Base counts.** For k = 0-17, the `BASE` count in ACT 1060+k equals the number of base names in the scenarios of that battle, in ELF title order:

  > YT 12, Hu Lao 12, Xia Pi 10, Wu/Yuan Shu 9, Guan Du 11, Xu Chang 14, Chang Ban 9, Chi Bi 10, Cheng Du 20, Jing 11, He Fei 12, Ding Jun 12, Fan 8, Yi Ling 12, Han Zhong 9, Shi Ting 12, He Fei Castle 15, Wu Zhang 19

  All 18 match.
- **Challenge stages.** k = 18-22 hold the challenge maps. k = 18, 19 and 22 have empty ACT/POIN, k = 21 reuses the Chi Bi minimap, and scenario 47 has 8 bases, matching ACT k = 20.

**ELF scenario → stage table (direct confirmation).** `SLUS_217.74` file offset 0x2afad0 (VA 0x3af2d0) holds a u8[63] array mapping scenario to stage k:

```
0,1,1,2,2,2,3,3,4,4,5,5,5,6,6,7,7,7,8,9,9,9,10,10,10,10,11,11,11,12,12,12,12,13,13,14,14,14,15,15,15,16,16,17,17,
18,19,20,21,22,  23,4,24,25,8,9,26,27,27,5,15,17,2
```

Scenarios 45-49 map to challenge stages 18-22. The new scenarios 50/52/53/56/57/58 map to stages 23/24/25/26/27/27, which is exactly what the base-name matching below gives.

## The five new stages

The ELF title table (pointer table at file 0x2795f0) ends with `… GAUNTLET, Battle of Jiang Dong, Struggle at He Bei, Battle of Tong Gate, Battle of Ru Xu Kou, Battle of Jie Ting`.

| k | Stage | Base names (scenario) | ACT BASE count | Evidence |
|---|---|---|---|---|
| 23 | Jiang Dong | 9 (sc. 50: Qu E Castle, …) | 9 | BASE type column `2,2,0,2,2,3,2,0,2`. The odd types sit at slots 2 and 7 (Central and Southwest *Watchpost*) and slot 5 (*Qu E Castle*), exactly where the names put them. |
| 24 | He Bei | 12 (sc. 52: Ye Castle, …) | 12 | Only new stage with 12 bases |
| 25 | Tong Gate | 9 (sc. 53: … North River Gate, East River Gate) | 9 | Types `0,2,0,2,2,2,3,1,1`: the gate pair is at 7-8. Its minimap is a river map, and it is the only new stage with a STEP variant (1174). That variant may be the mid-battle walls the objective hints at ("use the rain"), but this is a guess. |
| 26 | Ru Xu Kou | 9 (sc. 56: Wei Main Camp … Wu Main Camp) | 9 | Types `0,2,2,2,2,2,2,2,0`: identical records at 0 and 8, which are the two main camps |
| 27 | Jie Ting | 13 (sc. 57/58) | 13 | Only new stage with 13 bases |

**Entries per new stage.** For a new stage k, the entry ids are:
- area 37+k
- algo 129+k
- WinCamera 889+k
- record table 920+k
- OFS pack 948+k
- minimap 976+k
- textures 1004+k
- geometry 1032+k
- ACT 1060+k
- POIN 1088+k
- slop 1116+k
- STEP 1144+k
- gimmickpac (entry 11) sub-file k

Concretely:

| Stage | area | algo | cam | 920 | 948 | mm | tex | geom | ACT | POIN | slop | STEP |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Jiang Dong | 60 | 152 | 912 | 943 | 971 | 999 | 1027 | 1055 | 1083 | 1111 | 1139 | 1167 |
| He Bei | 61 | 153 | 913 | 944 | 972 | 1000 | 1028 | 1056 | 1084 | 1112 | 1140 | 1168 |
| Tong Gate | 62 | 154 | 914 | 945 | 973 | 1001 | 1029 | 1057 | 1085 | 1113 | 1141 | 1169 (+1174) |
| Ru Xu Kou | 63 | 155 | 915 | 946 | 974 | 1002 | 1030 | 1058 | 1086 | 1114 | 1142 | 1170 |
| Jie Ting | 64 | 156 | 916 | 947 | 975 | 1003 | 1031 | 1059 | 1087 | 1115 | 1143 | 1171 |

## Scenarios and text

**Scenario k is entry 65+k.**
- 0-44 are the base battles.
- 45-49 are the challenge modes.
- **50-62 (entries 115-127) are new.** Their objectives are in entry 1460, indexes 50-62. Slots 45-49 in 1460 are empty.

| Scenario | Entry | Stage (from base names) | Objective (1460) |
|---|---|---|---|
| 50 | 115 | **Jiang Dong** (k23) | "Keep Jiang Dong from falling into Sun Ce's hands" |
| 51 | 116 | Guan Du | "Crush Cao Cao with your massive army" |
| 52 | 117 | **He Bei** (k24) | "Yuan Shao is pinned down within Ye Castle" |
| 53 | 118 | **Tong Gate** (k25) | "Cao Cao must be stopped at Tong Gate…" |
| 54 | 119 | Cheng Du | rescue Liu Zhang |
| 55 | 120 | Jing Province | |
| 56 | 121 | **Ru Xu Kou** (k26) | "The Wei forces approach Ru Xu Kou…" |
| 57, 58 | 122, 123 | **Jie Ting** (k27) | "Shu … stationed on high ground. Use fire…" |
| 59 | 124 | Xu Chang (Sima Yi's rebellion) | |
| 60 | 125 | Shi Ting | |
| 61 | 126 | Wu Zhang Plains | |
| 62 | 127 | Xia Pi | |

**Where the text is.** All English text is in the archive except the menu strings in the ELF:
- **Per-battle text** (base names, in-battle dialogue, objectives) lives inside each scenario file: TBL sub-file 3 holds the base names, and sub-files 6 and 8 hold the message tables.
- **Bios:** entry 1459.
- **Musou narration:** entry 1461. It holds 12 strings per character, a pre- and post-battle text for each of 6 stages.

**PS2 Musou order.** Entries 1459 and 1461 use PS2 Musou order, which is not PC id order: 0-16 base, then 17 Cao Pi, 18 Zhang He, 19 Ling Tong, 20 Taishi Ci, 21 Ma Chao, 22 Yue Ying. Their narration is at 1461 indexes 204-275.

The stage lists read from the narration are:

| Character | Stages |
|---|---|
| Cao Pi | Xia Pi, He Bei, Fan Castle, Shi Ting, Wu Zhang, Xu Chang (Sima Yi revolt) |
| Zhang He | Guan Du, Chi Bi, Ding Jun, Han Zhong, Jie Ting, Wu Zhang |
| Ling Tong | Chi Bi, Jing, He Fei, Ru Xu Kou, Fan, Yi Ling |
| Taishi Ci | Yellow Turbans, Jiang Dong, Xia Pi, Xu Chang, He Fei, … |
| Ma Chao | Tong Gate, Cheng Du, Jing, Ding Jun/Han Zhong, Yi Ling, Jie Ting |
| Yue Ying | Chang Ban, Chi Bi, Jing, Ding Jun, Han Zhong, Wu Zhang |

These are read from the narration, not from a data table.

**The ELF** (`SLUS_217.74`) holds menu and table strings only. These are:
- character names at file 0x2b0528, pointer table at 0x278f70, in PC order;
- stage titles at 0x2b19f0;
- BGM titles.

The overlays hold no game text.

## The six new movesets

PS2 per-character slot k uses PC order: 20 Choukou (Zhang He), 22 Souhi (Cao Pi), 23 Taishiji (Taishi Ci), 27 Ryoutou (Ling Tong), 30 Bachou (Ma Chao), 40 Getsuei (Yue Ying).

### Count arithmetic (`.bin2`, moveset logic)

**PC: 25 distinct `.bin2` files** among officer slots 0-40 (17 base + 8 shared). The shared groups are:
- Sonshoukou = Getsuei
- Chousen = Shinki
- Kyocho = Kougai = Gien
- Kakouen = Shuutai = Kouchuu
- Jokou = Soujin = Ryomou = **Ryoutou** = Kanpei
- **Choukou = Taishiji** = Sonsaku = **Bachou**
- **Souhi** = Sonken2 = Enshou
- Houtou = Choukaku

**PS2 (356-396): 31 distinct.** The groups are the same, minus exactly the six: Choukou, Taishiji, Bachou, Souhi, Ryoutou and Getsuei each have their own file. 31 − 25 = 6.

Motion set A (157-197) gives 32 distinct section-size signatures, with the same five clone groups.

The new weapon types show in the motion containers' extra sections:

| Character | Extra motion sections |
|---|---|
| Choukou (twin claws) | 0xfdb0 + 0xf5b0 |
| Ryoutou (three-section staff) | 0x275b0 |
| Getsuei | 0x1fc0 |

Sun Ce (28) also becomes unique because his spear group dissolves.

### WeaponData (entry 14) confirms it at table level

Entry 14 is the same 174-record x 16-byte table as PC `WeaponData.bin`. Apart from a stat byte that differs throughout, the records for slots 20/22/23/27/30/40 are the only ones that change, plus Sun Ce's grip type (04→01).

| Character | PC weapon | PS2 weapon |
|---|---|---|
| Zhang He | W063, spear grip | W063-W065, dual (`3f3f03`): claws |
| Cao Pi | W069 ×3 | W069-W071 |
| Taishi Ci | W072, spear | W072-W074, dual: twin rods |
| Ling Tong | W084 ×3 | W084-W086 |
| Ma Chao | W093, spear | W093-W095, grip 01 |
| Yue Ying | W123 + W162 arrow (bow) | W123-W125, single-hand |

### Entry ids

| Character | Motion A | Motion B | .bin2 | 6-sec | Model | Weapon models | Weapon tex | tm3 |
|---|---|---|---|---|---|---|---|---|
| Zhang He (20) | 177 | 242 | 376 | 290 | 417 | 737-739 | 851-853 | 548-551 |
| Cao Pi (22) | 179 | 244 | 378 | 292 | 419 | 741-743 | 855-857 | 556-559 |
| Taishi Ci (23) | 180 | 245 | 379 | 293 | 420 | 744-746 | 858-860 | 560-563 |
| Ling Tong (27) | 184 | 249 | 383 | 297 | 424 | 750-752 | 864-866 | 576-579 |
| Ma Chao (30) | 187 | 252 | 386 | 300 | 427 | 755-757 | 869-871 | 588-591 |
| Yue Ying (40) | 197 | 262 | 396 | 310 | 437 | 767-769 | 881-883 | 628-631 |

### How the weapon block was mapped

Block 680-793 holds 114 models:
- 680-733: 54 models for the 17 base officers, three each, with Liu Bei getting both left and right hands.
- 734-769: 36 models, which is 18 clones × 1 plus the 6 new movesets × 3.
- 770-793: 24 generic models, W126-W189.

54 + 36 + 24 = 114.

Bone counts confirm the triples:

| Entries | Bones | Weapon |
|---|---|---|
| 737-739 | 3 | Zhang He's claws |
| 750-752 | 4 | Ling Tong's jointed three-section staff |
| 767-769 | 5 | Yue Ying's weapon (same as Sun Shangxiang's bow) |
| 753 | 6 | Sun Ce's spear (= Zhao Yun's) |
| 765 | 11 | Zhen Ji (= Diao Chan's) |
| 788-790 | 25 | Sima Yi's props (= his claw at 686-688) |

Weapon texture sizes agree: Ma Chao's 869-871 are 128x64, the large-weapon size.

## Confidence

| Claim | Confidence | Basis |
|---|---|---|
| Stage ids k = 23-27 and the per-stage entries | **High** | ELF scenario→stage table at 0x2afad0; STEP, area, algo and camera parity with PC; the BASE count sequence; the BASE type pattern against base names for the three 9-base stages |
| New scenarios 115/117/118/121/122-123 | **High** | Base names and objective text |
| Motion, `.bin2` and 6-section entries for the six | **High** | Slot order matches PC; clone-group arithmetic gives 25 → 31 |
| Weapon models and textures | **High** | WeaponData ids, triple bone signatures, count arithmetic |
| Officer models 397-437 and tm3 468-631 | **Medium** | Order and count only |
| Soldier, horse and siege model order | **Low** | |

## Open questions

- **Motion set A vs set B** (157-221 vs 222-269). They hold the same officers, generals are identical, and four slot groups are swapped. Candidates: player vs AI, on foot vs mounted, or 1P vs 2P. Needs a loader trace in the ELF.
- **The 6-section block 270-353 and the records at 1353-1434.** Format and purpose unknown. The `0x51` header appears in both.
- **KSEF semantics,** and what the 153 small and 16 large subsets are keyed by (per unit? per stage?).
- **Per-stage tables 920-947 and 948-975, and model block 457-467:** exact roles.
- **`tm3 ` texture swizzle and the `PS2 ` model format:** still to be decoded. Neither is needed for identification.

## Web search (about 15 minutes; links only, nothing downloaded or run)

No public documentation was found for the PS2 `SM4L` LINKDATA index, the `PS2 ` model, `tm3 `, `KSEF` or `ACT ` formats. Leads:

- **Spriters Resource sound page.** A user extracted Warriors Orochi PS2 LINKDATA audio and loaded it in PSound. The forum thread it links to is dead. https://sounds.spriters-resource.com/playstation_2/warriorsorochi12
- **Joschuka `fmt_g1m` Noesis plugin** (PC/modern g1m/g1t, not PS2). https://www.zenhax.com/viewtopic.php@t=13078.html
- **ResHax PS2 model RE threads** (general PS2 VIF mesh technique, not Koei). https://reshax.com/topic/1131-ps2-gundam-g-saviour-model-file-help
- **TIM2 references.** https://wiki.vg-resource.com/TM2 and the `tim2dump` tool, https://gh.r-mj.com/polymood/tim2dump
- **Koei Tecmo `fdata` extractor** (modern games, different format). https://github.com/DeathChaos25/fdata_dump
- **Koei Wiki weapon movesets page** (background on the Special weapon changes). https://koei.fandom.com/wiki/Weapon_Movesets_(Dynasty_Warriors)
