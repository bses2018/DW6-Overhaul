# Stages, scenarios and Musou Mode (PC `DW6_WIN.exe`)

Static analysis only, 2026-12-12. Addresses are VAs in `DW6_WIN.exe` (image base 0x400000; file offset = VA − 0x400000 for `.rdata`/`.text`). "Confirmed" means read in the decompiler output or the raw bytes. "Inferred" means deduced from names, sizes or usage.

Helpers (standard library only, run with `python -I`):

| Script | What it does |
|---|---|
| `tools/re/stages_tables.py` | Decodes every PC table below and prints the scenario, map and Musou tables with names |
| `tools/re/stages_ps2.py` | Prints the same tables from the PS2 ELF `SLUS_217.74` (63 scenarios, 28 maps, 23 Musou rows) |
| `tools/re/stages_scn.py` | Prints the section table of `scenario/NNsn_e.bin` |
| `tools/re/stages_pe.py` | Hex-dumps the exe at a VA and maps VA to file offset |
| `tools/re/stages_imm.py` | Finds code that uses an immediate value, or (`range lo hi`) every code reference into a data range |
| `tools/re/stages_fn.py` | Prints a decompiled function, or names the function that contains a decomp line |

## 1. Three ids: scenario, battle, map

The engine has no single "stage table" record. A battle is a **scenario id** (0-49). Byte tables in `.rdata` turn it into a **battle id** (name and banner) and a **map id** (terrain and every per-map file).

| Id | Range | "None" value | Meaning |
|---|---|---|---|
| scenario | 0-49 (Free Mode uses 0-44) | 0x32 | One playable battle from one side. Loads `scenario/NNsn_e.bin` (archive 0xC9+n). |
| battle | 0-23 | 0x18 | Historical battle: name string and `ui/battle/btlNN_e.lzp` banner (0x5A+n) |
| map | 0-22 | 0x17 | Terrain and the whole per-map file family |
| Musou row | 0-16 | 0x11 | One Musou Mode story. **The row number is also the player's character id** (see §4). |
| character | 0-40 | 0x29 | Character id (Ma Chao = 30) |

Runtime state lives in the global at 0x775018 (returned by `FUN_00404110`):

| Offset | Field |
|---|---|
| +0x1C4 | Musou row |
| +0x1C8 | Musou difficulty |
| +0x1CC | Musou chapter (0-5; 6 = finished) |
| +0x694 | Mode: 2 = Musou (confirmed); 3 = Free and 4 = Challenge (inferred from the flag names in `FUN_00528770`) |
| +0x69C / +0x6A0 | Player 1 / player 2 character |
| +0x6AC | **Map id** |
| +0x6B0 | **Scenario id** |
| +0x6B4 | Difficulty |

`FUN_00528770` copies map and scenario into the battle parameter block at 0x767070 (+0x10 map, +0x14 scenario; mode flags 0x1000 Musou, 0x2000 Free, 0x4000 Challenge). The loaders read them from there.

### Scenario tables (confirmed; one byte per scenario unless noted, 50 entries)

| VA | Content | Users |
|---|---|---|
| 0x716A60 | scenario → battle id | `FUN_00571da0` (banner), `FUN_005b9a70` (Free list), `FUN_00420850`, `FUN_005a1ee0`, `FUN_005ad1a0`, `FUN_005ae360`, `FUN_005bb600`, `FUN_005c2750` |
| 0x716A94 | **scenario → map id** | `FUN_00404270`/`FUN_00404380` (Musou), `FUN_004048a0` (Free), `FUN_00404c90`, `FUN_00407380` (demo battle) |
| 0x716AC8 | 3 bytes per scenario: player, enemy and third force (index into the force-name table 0x74F9F0, 17 names; 0x11 = none). Free Mode shows "%s Scenario" from it. | `FUN_005bb2d0`, `FUN_005bb600`, `FUN_005bc220` |
| 0x716B60 | difficulty stars 0-5 (drawn in Free Mode; copied to battle params in Free Mode) | `FUN_005ba410`, `FUN_00528770` |
| 0x716B94 | roster-variant flag: when set, `FUN_0042a230` rewrites officer records of type 0x34 to 0x35 before the battle. It is set for most post-Chi Bi scenarios, so it is probably an "era" switch (inferred). | `FUN_0042a230` |
| 0x74FA70 | `char*[24]` battle names, used directly as text in the Free Mode battle list (`FUN_005bc010`, bound `< 0x18`) | — |
| 0x717364 | 4-byte records {scenario, character ×3} for a random quick or demo battle (`FUN_00403930`, `FUN_00407380`; purpose inferred) | — |

### Per-map tables in the exe (23 entries each)

| VA / location | Content |
|---|---|
| 0x753B70 | 0x1C bytes per map: 5 u32 (minimap/icon indices, partly unknown) and float width and height in cells (256/320/384; equals the `S##-step.bin` grid). Used by `FUN_00561170` (minimap). |
| 0x74EB5C | u8 "has far terrain": load `stageNNfar.sdf/.g1t` (`FUN_00492ba0`, `FUN_00491480`, `FUN_00498ce0`) |
| 0x715660 | float per map (0.6 for every map; `FUN_004f4170`) |
| Inline stack tables | `FUN_0058fc90` (4 flags per map, **no bound check**), `FUN_00591900` (per-map SE substitution), `FUN_00598300` (index 0-8 per map). New maps need code patches here, not just data. |

## 2. Per-map file families and their loaders

Every per-map file is `base + map`, with the base hard-coded as an immediate (`lea reg,[map+base]`). Confirmed by the immediate scan (`stages_imm.py`) and the decompiler.

| Base (id) | Path pattern | Count | Loader |
|---|---|---|---|
| 0x09B (155) | `ui/minimap/mmNN.lzp` | 23 | `FUN_00561170` |
| 0x0B2 (178) | `area/areaNN.bin` | 23 | `FUN_00429d10` (with the scenario) |
| 0x0C9 (201) | `scenario/NNsn_e.bin` | 50 (scenario-indexed) | `FUN_00429d10` |
| 0x0FC (252) | `algo/algNN.bin` | 23 | `FUN_0042efb0` and others (inferred) |
| 0x13F/0x156/0x16D/0x184/0x19B | `stage/obj/S##-ModelH/M/L/C/R.bin` | 23 each | `FUN_00492ec0` |
| 0x1B2 (434) | `stage/obj/S##-Model.g1t` | 23 | `FUN_0049ff50` |
| 0x1C9 / 0x1E0 / 0x1F7 | `S##-Opl2.bin` / `S##-Opl2w.bin` / `S##-Coll.bin` | 23 each | `FUN_0048aef0` / `FUN_0048b040` / `FUN_00492d10` |
| 0x20E / 0x225 | `stage/ground/stageNN.sdf` / `stageNNfar.sdf` | 23 each | `FUN_00497db0` / `FUN_00498740` |
| 0x23C / 0x253 / 0x26A | `stageNN.g1t` / `stageNNlow.g1t` / `stageNNfar.g1t` | 23 each | `FUN_0049ff50` / `FUN_0049ff50` / `FUN_00498740` |
| 0x281/0x298/0x2AF | `stage/cell/stageNN-NoEnter/Slope/SoukaArea.celbin` | 23 each | `FUN_004825e0` (Slope: `FUN_004674d0`) |
| 0x2C6/0x2DF/0x2F8 | `S##-BurnedCell.bin` / `S##-SlopeCell.bin` / `S##-step.bin` (STEP) | 23 each | `FUN_004825e0` |
| 0x2DD/0x2F6/0x30F (and +1) | `S02_2-*`, `S12_2-*`, `S02-step2`, `S12-step2` | 2 | `FUN_004825e0`, hard-coded for map 2 (Xia Pi) and map 12 (Fan Castle): the flooded state |
| 0x314/0x326/0x338/0x34A/0x35C | `stage/briefing/S##-BriefingBase.bin/-BriefingGround.bin/.g1t/-HeightMap.bin` | **18** | `FUN_0048ce50`, `FUN_0048b890`, `FUN_0048d2e0`; `map < 0x12` checks were seen in the first two |
| 0x36E (878) | `stage/action/S##-Act.bin` | 23 | `FUN_004cf310` |
| 0x385 (901) | `sound/sndstg/sndstgNN.bin` | 23 | `FUN_0059a010` (checks `map < 0x17`) |
| 0x605 (1541) | `action/location/WinCamera##.bin` | 23 | `FUN_004ee220` |
| 0x05A (90) | `ui/battle/btlNN_e.lzp` | **24, battle-indexed** | `FUN_00571da0` → `FUN_00572d30` |
| 0x072 (114) | `ui/chara/charaNN.lzp` | 41, character-indexed | `FUN_00571da0` |

**STEP:** PC `stage/cell/S##-step.bin` (and `step2`) starts with `PETS`, then u16 width, u16 height, 8 zero bytes, then width×height bytes. The PS2 equivalent starts with `STEP`: the same fourcc written in the other byte order. It has the same layout at **half** the resolution on each axis (PC 256×256 ↔ PS2 128×128 for every map 0-22). No other PC file family is STEP.

**Archive ids alias.** `base + 23` is the next family's entry 0 (for example 0x314+18 = 806 = `S00-BriefingGround.bin`). The index is fixed at 1,572 entries (`FUN_00401c80`). Loose files in `mods\` can only replace existing entries, so **a new map id has no archive slots**.

## 3. The 23-versus-18 question

Map → battles, from 0x716A60 and 0x716A94 (confirmed):

| Map | Battle(s) | Scenarios |
|---|---|---|
| 0 | Yellow Turban Rebellion | 0 |
| 1 | Hu Lao Gate | 1, 2 |
| 2 | Xia Pi (flood variant S02_2) | 3, 4, 5 |
| 3 | **Conquest of Wu + Campaign against Yuan Shu** (shared map) | 6, 7 |
| 4 | Guan Du | 8, 9 |
| 5 | Invasion of Xu Chang | 10, 11, 12 |
| 6 | Chang Ban | 13, 14 |
| 7 | Chi Bi | 15, 16, 17 |
| 8 | Pacification of Cheng Du | 18 |
| 9 | Jing Province | 19, 20, 21 |
| 10 | He Fei | 22-25 |
| 11 | Mt. Ding Jun | 26, 27, 28 |
| 12 | Fan Castle (flood variant S12_2) | 29-32 |
| 13 | Yi Ling | 33, 34 |
| 14 | Han Zhong | 35, 36, 37 |
| 15 | Shi Ting | 38, 39, 40 |
| 16 | He Fei Castle | 41, 42 |
| 17 | Wu Zhang Plains | 43, 44 |
| 18 | Challenge: RAMPAGE | 45 |
| 19 | Challenge: SUDDEN DEATH | 46 |
| 20 | Challenge: SPEED RUN | 47 |
| 21 | Challenge: HAVOC | 48 |
| 22 | Challenge: GAUNTLET | 49 |

- **Answer (confirmed):** the five extra action/camera/sndstg/minimap slots, maps 18-22, are the five Challenge Mode arenas. They are used, not leftovers. They have no briefing because the briefing code is limited to `map < 18`. Their files are small (minimap 0.6-20 KB; `stage18/19/22` are 128×128). `loading_e.mes` entries 45-49 describe the five challenges. That makes 19 story battles on 18 maps (map 3 is shared), plus 5 challenges: 24 battles and 24 `btl` banners.
- No PC act file lacks a menu entry. No test stages were found.
- **New PS2 stages do not reuse PC maps (confirmed from PS2 tables; terrain identity suggestive).** The PS2 ELF has the same tables (see `stages_ps2.py`) with 63 scenarios and **28 maps**. The five new battles get new map ids: Jiang Dong 23, He Bei 24, Tong Gate 25, Ru Xu Kou 26, Jie Ting 27. PS2 has 28 entries each of area, alg, ACT, POIN and slop files, and 31 STEP files (28 maps + 3 variants: S02, S12 and a new Tong Gate `step2`). The new STEP grids match no existing map: the best byte similarity to another map is 0.32-0.58 (Tong Gate scores 0.58 against map 21), against 0.86-0.95 for real variants. The scores only suggest; they do not prove the geometry is different. PC grid sizes would be 23: 320×256, 24: 256×256, 25: 320×256, 26: 256×320, 27: 320×320.
- Seven of the 13 new PS2 scenarios **do** reuse existing maps: 51 Guan Du (m4), 54 Cheng Du (m8), 55 Jing (m9), 59 Xu Chang (m5), 60 Shi Ting (m15), 61 Wu Zhang (m17) and 62 Xia Pi (m2). These need only scenario files and table entries, not terrain.

## 4. Battle definition

### `stage/action/S##-Act.bin`: the stage gimmick action table (confirmed)

This file is **not** the PS2 `ACT ` file. It holds 4-byte records `{u8 action_id, u8 kind, u8 target?, u8 arg}` (byte 2 is 0xFF or a small index; its meaning is inferred); the count is file size >> 2 (`FUN_004cf310`). `FUN_004cf3c0(action_id)` finds the record and dispatches on `kind`:

- `< 0x14`: generic object action (`FUN_004cb560`).
- `0x40-0x4D`: gimmick handlers (`FUN_004ca7f0`, `FUN_004cb430`, …). For example, 0x45 switches a multi-state object between states 0, 2, 3 and 5. Which gimmick each kind is (gate, bridge, flood) is not yet mapped.

Callers: `FUN_0052cc90`, `FUN_0052ce60`, `FUN_00540000` (a large dispatcher, probably the event-action interpreter), `FUN_00541230`; loaded by `FUN_00492ae0`. S00 has 14 records and S13 (Yi Ling) has 50. It ties a map's interactive objects to scenario events, and a new map needs one.

### `scenario/NNsn_e.bin`: the battle (confirmed container, partly decoded fields)

```
u32 count = 11
struct { u32 offset, size; } sec[11]     // sections aligned to 4 bytes
```

| Sec | Size | Content |
|---|---|---|
| 0 | 108 | Force header: 3 × 9 dwords (force-name id, flags, …, 300, 400). Read by `FUN_00429af0`; first dword clamped to < 0x11. |
| 1 | 4608 = 36 × 128 | Base (camp) table, `FUN_00429930` (36 bases + 24 more slots): owner, type, world x and y, then (officer id, count) pairs; officer ids clamped to < 0x1D2 |
| 2 | 100 | Battle parameters (25 dwords) |
| 3 | var | Base names, NUL-separated ("West Fort", …) |
| 4 | 3-72 | Per-map gimmick bytes (its length matches the map: 37 Hu Lao, 53 Xia Pi, 44 Fan, 72 He Fei Castle) |
| 5 | var (largest) | **Event script:** u32 n, u32 offset[n], then records of conditions and actions (unit ids, Act action ids, message ids). 82 events in scenario 0. |
| 6 | var | System messages (`\x1bC4` colour codes) |
| 7 | 16 | Bitmask |
| 8 | var | Officer dialogue (`…@03019` = voice id) |
| 9 | 16 | Bitmask |
| 10 | ~1.5 KB | Victory and defeat objectives text |

- **Officers** are ids into `common/unittype.bin` (467 × 72-byte records; `FUN_0042a230` iterates 0x1D3).
- **Music (confirmed):** the scenario picks its own BGM in its sec 5 event script, with action 70 `{70, track id}`. There is no BGM table in the exe. See "Battle music" below.
- **Map link:** the file holds no map id. Only the exe table 0x716A94 ties a scenario to a map. Base coordinates are map-space, so moving a scenario to another map breaks it.

**PS2 compatibility (confirmed with caveats):** the PS2 has 63 files (`extracted/ps2/0065-0127.bin`) with the same 11-section container. Sections 0, 3, 4, 7 and 10 are often byte-identical to PC, and the base coordinates match. Two differences:

- PS2 officer ids ≥ 41 are shifted by +2. The PS2 roster has 469 records with two inserted at 41-42 (PS2 84 = PC 82; PS2 467 = PC 465).
- Sec 5 has more events, and sec 8 contains different text.

Events have the same record sizes, so a converter needs at least an officer-id remap. This is low confidence until it is tested.

### Battle music (confirmed, 2026-12-13)

**Mechanism.** No exe table picks the battle BGM by map, battle, scenario or Musou row. The scenario's event script does it with action 70 `{u32 70, u32 track id}`.

- **The action.** `FUN_00540000` case 0x46 (0x540196) calls `FUN_0053dc80` with EAX = the action record. The handler reads `[rec+4]` and has two branches:
  - When bit 16 of the `FUN_00528700` flags is set, it parks the id in `[0x75C430]+0x6BE2C` (0x53DC97).
  - Otherwise it writes the id to the request field `+0x24` of the BGM manager `[0x75C5A4]` (CBGMManager, 0x53DCCE). It then calls `FUN_0060d760`, which unlocks the gallery entry if the id is in the u8 list at 0x7228DC.
- **Where it fires.** Every PC scenario has it in event 0, whose condition is op 40 (battle start). Mid-battle changes (Skirmish 14, Winning 15, Dominant 16, Losing 17, Narrow Escape 18, Rival 19, Commander 21, …) are further action-70 records under ordinary conditions.
- **Other `+0x24` writers** use fixed ids, such as 0x17 Defeat, 0x1A, 0x1E and 0x22. The interim-save resume `FUN_00433390` replays `[obj+0x3B4]` with `cmp ebx,0x28; jge skip`. That value is the byte the snapshot `FUN_00432470` took from the manager's current id `+0xC`.
- **Playback.** `FUN_0059b8e0` (called from 0x40CDC2 and 0x40D3DD) takes `+0x24`. It drops the request with `cmp esi,0x27; ja` (0x59B8F2), then plays stream `id` of `bgm\BGMLink.g1l` through `FUN_0059b5d0`. The g1l header holds 0x28 = 40 streams (gallery order: name pointers at 0x74FAD0, ids at 0x7228DC).
- **Track ids.** 0-10 are the 11 stage themes (Yellow Turban, Hu Lao, Guan Du, Xu Chang, Chang Ban, Chi Bi, He Fei, Fan, Han Zhong, He Fei Castle, Wu Zhang). 11-21 are Lu Bu, March, Assault, Skirmish, Winning, Dominant, Losing, Narrow Escape, Rival, Influence and Commander. 22-24 are Victory and Defeat, and 25-39 are the menu tracks.

**PS2.** The PS2 has 43 tracks. Its id list at ELF 0x3AE6D6 matches the PC's for 0-39 and then has 40, 41, 42. Its gallery names at 0x378E70 add **40 Battle of Tong Gate, 41 Battle of Ru Xu Kou and 42 Battle of Jie Ting**. Jiang Dong and He Bei have no theme of their own. Action 70 in the 13 new scenarios (the files in `mods\ps2\scenario`):

| PC scenario (PS2) | Map | Battle start | Mid-battle | Plays on PC? |
|---|---|---|---|---|
| 51 (50) Jiang Dong | 24 | 18 Narrow Escape | 19 | yes |
| 53 (52) He Bei | 25 | 16 Dominant | 14, 14 | yes |
| 54 (53) Tong Gate | 26 | **40** | none | **no** |
| 57 (56) Ru Xu Kou | 27 | **41** | none | **no** |
| 58 (57), 59 (58) Jie Ting | 28 | **42** | none | **no** |
| 52, 55, 56, 60-63 | vanilla maps | 2, 18, 17, 3, 13, 10, 15 | valid ids | yes |

**Root cause of "no music on the new maps".** Ids 40-42 have no stream on PC, and 0x59B8F2 drops them, so nothing ever plays: the battle-start request is the only action 70 in those four files. `tools/scenario/ps2_to_pc.py` passes action 70 through unchanged. The reported session (log, Musou row 22 chapter 0 = scenario 54) is a 40 case. Scenarios 51 and 53 request valid ids and should play. That is static analysis only; they were not tested.

**Fix (ps2content K-EVENTBGM, 0x540196 `E8 E5 DA FF FF`).** The call to `FUN_0053dc80` goes through `Thunk_EventBgm`. It rewrites a PS2-only id in the record before both handler branches read it, so the current id, the snapshot byte and resume all hold a PC id. Until the PS2 streams are ported, each track uses the opening track of its terrain donor map (`ps2maps.cpp` kNew):

| PS2 track | Scenarios | Donor map | PC track |
|---|---|---|---|
| 40 Tong Gate | 54 | 4 Guan Du (scenarios 8, 9 open with 2) | **2 Battle of Guan Du** |
| 41 Ru Xu Kou | 57 | 10 He Fei (scenarios 22-24 open with 6) | **6 Battle of He Fei** |
| 42 Jie Ting | 58, 59 | 11 Mt. Ding Jun (scenarios 26, 27 open with 14; 28 with 12) | **14 Skirmish** (judgment call: Ding Jun has no stage theme) |

The twin call at 0x5401A9 (EAX = 0) is not hooked. Vanilla never requests an id above 39, so the remap is inert for stock scenarios.

**A real port of the three PS2 tracks** is worked out below: the audio is built, and the exe side is designed but not installed.

#### Porting the PS2 tracks (static, 2026-12-18)

Status: the 43-stream `BGMLink.g1l` is built and verified offline. The exe patches below are implemented in `src/game/ps2content.cpp` (B-BGM*, C-BGMRESTART, gated on `BgmPackOk`). Both are installed in `DW6 PC` (2026-12-18; `mods\bgm\BGMLink.g1l`, backup `_backup_pre_bgm`). Not yet tested in game.

- **Tools:** `tools/bgm/ps2bgm.py` (`list`, `wav`, `compare`) and `tools/bgm/g1l.py` (`info`, `build`, `verify`).
- **Output:** `extracted/port/bgm/BGMLink.g1l` (43 streams, 104,904,048 bytes), `extracted/port/bgm/wav/bgm40-42.wav` (PCM with a `smpl` loop) and `extracted/port/bgm/kovs/bgm40-42.kovs`.
- **Encoder:** ffmpeg with libvorbis at `C:\msys64\clang64\bin\ffmpeg.exe` (the one `voices.md` uses).

**PC container `bgm\BGMLink.g1l` (confirmed from the file and the code)**

| Offset | Value (stock file) | Meaning |
|---|---|---|
| 0x00 | `_L1G0000` | magic; FUN_00686400 checks both dwords (0x686428, 0x686432) |
| 0x08 | 95,300,973 | file size. In memory the exe overwrites it with 0xB8 (0x59B7EF), and FUN_00686400 uses it as the header length |
| 0x0C | 0xB8 | header size = 0x18 + 4·count. Not read by the exe |
| 0x10 | 0 | |
| 0x14 | 0x28 (40) | stream count. No reader was found |
| 0x18 | `u32 offset[count]` | absolute offset of each stream. The streams are packed back to back, with no padding, starting at the header size |

Each stream is **KOVS**: `"KOVS"`, `u32 ogg size`, `u32 loop start` (in samples; 0 = none), `u32 0`, 16 zero bytes, then Ogg Vorbis whose first 0x100 bytes are XORed with their index (as in the voice bank). All 40 PC streams are Vorbis at 48,000 Hz, stereo, nominal 160 kbit/s, vendor `Xiph.Org libVorbis I 20050304`, no comments. For example, stream 0 is at 0xB8: ogg size 2,577,193, loop 816,182, 6,000,182 samples (125.0 s). Streams 23, 33-35 and 37-39 have loop start 0; the other 33 have a loop start. A loop start of 0 means "loop from the start" when the request asks for a loop, because looping is a request flag (below). That reading is inferred; these tracks are jingles and menu themes.

**Engine side (confirmed in code)**

- **Init.** `FUN_0059b700` runs once from 0x59DB4C. It does five things:
  - opens `.\bgm\BGMLink.g1l` (string 0x7220CC, pushed at 0x59B79D and 0x59B813);
  - allocates 0xB8 bytes (`push 0xb8` at 0x59B7C6);
  - freads 0xB8 bytes from offset 0 (0x59B7D8);
  - sets the in-memory +8 to 0xB8 (0x59B7EF);
  - passes the buffer to `FUN_00686570` → `FUN_00686400`. That copies +8 bytes of header into a `ksg2::CSoundStreamset` (vtable 0x6F4EEC, header pointer at +0xC) and opens the file again for streaming. The streamset is the manager's +8.

  So **0xB8 is hard-coded three times**, and the count field is never consulted.
- **Play.** `FUN_0059b5d0(id)` reads `offset = header[0x18 + 4·id]` and calls `FUN_00621700`. There is no per-stream size; the KOVS header supplies it.
- **Loop (in the stream, not the exe).** `FUN_00621ba0` (KslVorbisStrLoader open) checks `KOVS` and starts the Ogg at +0x20. It stores KOVS+8 at obj+0x31C (loop start) and `ov_pcm_total` at +0x318. The loop length is `total − loop start` (`FUN_00621b00`). **A loop always runs from KOVS+8 to the last sample.** There is no loop-end field and no per-track loop table in the exe. Looping is turned on by request flag `+0x34 bit 0`, which `FUN_0053dc80` sets on every event request whatever the id.
- **Volume.** There is no per-track table. The volume is a request field (`+0x28 = 0x3F1020C5` ≈ 0.563) written by each caller.

**PS2 `LINKBGM.IDX` / `LINKBGM.BIN` (confirmed)**

- **IDX.** `"SM4L"`, `u32 count` (43), `u32 total sectors` (143,300), `u32 0`, then `{u32 sector, u32 sectors, u32 bytes, u32 0}[43]`. **Entry k = track k.**
- **Track.** At `sector × 0x800` sits a 0x800-byte header: `u32 data offset` (0x800), `u32 rate` (48000), `u32 channels` (2), `u32 interleave` (0x10), `u32 end frame`, `u32 loop frame` (1 for the seven tracks the PC stores with loop start 0). The rest is zero.
- **Data.** PS-ADPCM, stereo, interleaved every 16 bytes: one frame for L, then one for R. No frame carries a loop or end flag, so the loop exists only in the header. Frame 0 of each channel is all zero, and the data runs past the end frame (padding).
- **PCM convention** (`ps2bgm.py`). Samples = frames 1 to end−1 of each channel, so a track has `(end − 1)·28` samples. Loop start = `(loop − 1)·28`.

**Evidence for the mapping and the convention.**
- For all 33 looped tracks among 0-39, the PS2 loop length `(end − loop)·28` equals the PC `total − KOVS loop` to within 13 samples. Examples: track 0, 5,184,004 against 5,184,000; track 7, 8,064,000 against 8,064,000.
- `ps2bgm.py compare` decodes both sides. For tracks 23 and 33 (unlooped) it finds:
  - lag **0**;
  - sample correlation 0.988 (L) and 0.984-0.988 (R), against 0.65-0.73 with L/R swapped;
  - a length difference of 2-14 samples;
  - an RMS ratio PC/PS2 of 0.98.
- On looped track 22 the PC stream starts 10 samples later, and its loop start and end are about 300 samples earlier than the PS2 ones. The PC loop points are trimmed versions of the PS2 ones; the loop length is kept.

**The three tracks (decoded from the PS2, built into streams 40-42)**

| Id | Name (ELF 0x378E70) | IDX sector | End / loop frame | Samples (48 kHz) | Length | KOVS loop start | Loop length |
|---|---|---|---|---|---|---|---|
| 40 | Battle of Tong Gate | 130000 | 311493 / 81093 | 8,721,776 | 181.70 s | 2,270,576 (47.30 s) | 6,451,200 (134.40 s) |
| 41 | Battle of Ru Xu Kou | 134869 | 256949 / 71806 | 7,194,544 | 149.89 s | 2,010,540 (41.89 s) | 5,184,004 (108.00 s) |
| 42 | Battle of Jie Ting | 138885 | 282447 / 34750 | 7,908,488 | 164.76 s | 972,972 (20.27 s) | 6,935,516 (144.49 s) |

- **Encoding.** ffmpeg libvorbis `-q:a 5`: nominal 160 kbit/s, actual 147-160 kbit/s, 48 kHz stereo, with no resampling or filter.
- **Exact sample counts.** The last Ogg granule equals the PCM length exactly, so the engine's loop length (`total − KOVS+8`) is the PS2 loop length exactly.
- **Decode check.** Decoding back with ffmpeg gives the same sample count. The lag-0 correlation is ≥ 0.98 in three 2-second windows per channel, and the RMS ratio is 0.976-0.985 (the PC streams sit at 0.98 of the PS2 level).
- **Loop seams.** Levels and seams are in the same range as the PS2 versions of tracks 2, 6 and 14.
- **Vendor string.** The new streams say `ffmpeg` instead of libVorbis 20050304. The Ogg page layout also differs from the stock streams (ffmpeg muxer). They are standard Vorbis I streams, the same as the ported voice clips: high confidence that they decode, untested in game.

**Building and verifying the file**

1. `python -I tools/bgm/ps2bgm.py wav 40 41 42` (about 12 s).
2. `python -I tools/bgm/g1l.py build --ffmpeg C:/msys64/clang64/bin/ffmpeg.exe`.
3. `python -I tools/bgm/g1l.py verify --ffmpeg C:/msys64/clang64/bin/ffmpeg.exe` checks the following:
   - count 43, header 0xC4, size field = file size, streams packed;
   - each KOVS blob 0-39 has the same SHA-256 as in `DW6 PC\bgm\BGMLink.g1l`, at the PC offset + 0xC;
   - the whole stream area 0-39 equals the PC bytes 0xB8..end;
   - streams 40-42 have the WAV's sample count and loop, and decode correctly.

**Exe patch list (implemented in `ps2content.cpp`, 2026-12-18)**

Every patch is gated on one check at install: `mods\bgm\BGMLink.g1l` exists, starts with `_L1G0000`, has header size 0xC4 and count 43, and every offset in it points at `KOVS`. If the check fails, nothing below is written and K-EVENTBGM keeps its stand-in remap. The patches go in at DLL attach (`dllmain.cpp` Startup), which is before `FUN_0059b700` runs.

| Name | VA | Original | New | Why |
|---|---|---|---|---|
| B-BGMHDR1 | 0x59B7C6 | `68 B8 00 00 00` | `68 C4 00 00 00` | allocate the 43-entry header |
| B-BGMHDR2 | 0x59B7D8 | `68 B8 00 00 00` | `68 C4 00 00 00` | fread 0xC4 bytes |
| B-BGMHDR3 | 0x59B7EF | `C7 47 08 B8 00 00 00` | `C7 47 08 C4 00 00 00` | in-memory length that `FUN_00686400` copies. Without this, the offsets of streams 40-42 are never copied and ids 40-42 read past the 0xB8-byte streamset header |
| B-BGMPATH1 | 0x59B79D | `68 CC 20 72 00` | `68` + imm32 → DLL string `.\mods\bgm\BGMLink.g1l` | the fread open. The vanilla string slot (0x7220CC, 18 bytes + 2 NUL) cannot hold the longer path |
| B-BGMPATH2 | 0x59B813 | `68 CC 20 72 00` | `68` + same imm32 | the streaming open (`FUN_00686570`). Both opens must name the same file |
| B-BGMMAX | 0x59B8F2 | `83 FE 27` | `83 FE 2A` | `FUN_0059b8e0` request bound (`ja`, unsigned) |
| B-BGMRESUME | 0x59BE68 | `83 F8 28` | `83 F8 2B` | `FUN_0059be60` replays the id saved in manager +0x40 by `FUN_0059bd70` (resume after an interruption). The "none" value there is −1, caught by the `jl` at 0x59BE66 |
| B-BGMPARK | 0x43339C | `83 FB 28` | `83 FB 2B` | `FUN_00433390` (called from 0x40A68D and 0x42A936) replays the parked or resumed id at battle-object +0x3B4 (= `[0x75C430]+0x6BA78+0x3B4` = `+0x6BE2C`, the field `FUN_0053dc80` parks into at 0x53DC97) |
| B-BGMNONE1 | 0x4322B4 (imm32 of `C7 86 B4 03 00 00 28 00 00 00` at 0x4322AE) | `28 00 00 00` | `FF 00 00 00` | **required with B-BGMPARK.** 0x28 is the "nothing parked" sentinel of +0x3B4 (initialised here). With the bound raised to 0x2B, an untouched field would start track 40 at every battle start |
| B-BGMNONE2 | 0x433414 (imm32 of `C7 85 B4 03 00 00 28 00 00 00` at 0x43340E) | `28 00 00 00` | `FF 00 00 00` | the same sentinel, written after each replay |
| K-EVENTBGM | 0x540196 | (existing hook) | unchanged hook; `EventBgm` returns without remapping when the port is active | ids 40-42 must reach the manager unchanged |

Why 0xFF is safe as the new sentinel:
- The interim-save snapshot (`FUN_00432350`) stores the byte of the manager's current id at record+0x14 (0x4324A5), or 0xFF when nothing plays (0x43249D).
- The restore (0x4325D8, `movzx`) copies that byte into +0x3B4.
- So 0xFF is already the snapshot's own "none", and a saved byte of 0x28-0x2A now correctly means tracks 40-42.
- Old interim saves never hold 0x28, because the current id is never 0x28 on a stock game.
- The +0x6BA78 object is the right one. Its constructor (0x431A22) and both battle setups (0x429F1D/0x429F23 and 0x42A15C/0x42A162, `lea esi,[x+0x6BA78]`) call the init `FUN_00432290` with ESI = that object.
- Its only `+0x3B4` accesses are 0x4322AE, 0x4325DC, 0x433396 and 0x43340E, plus 0x53DC97 through `+0x6BE2C`. None tests for equality with 0x28.
- Every other `+0x3B4` access in `.text` belongs to a different structure. These are float fields (0x422BDE, 0x564BC8, 0x5ABE53, 0x5CBF82, 0x5F7B60, 0x608A1E/26, 0x62C7E9-0x62D0C3, 0x66E71A on the stack) and records with a float at +0x3B8 or +0x3BC (0x4CC903, 0x4CD415, 0x4CDF1A, 0x4CEB48, 0x552DD1, 0x5B7661). Medium-high confidence.

**Auto-restart after an "unexpected STOP" (implemented as C-BGMRESTART).** `FUN_0059b8e0` restarts a stream that stopped by itself, but only for ids 0-0x15 (0x59BABE `85 C0 7C 55 83 F8 15 7F 50`: `test eax,eax; jl 0x59BB17; cmp eax,0x15; jg 0x59BB17`). Ids 40-42 fall to the "give up" branch: `+0x54 = −1`, and the music stays off. This is the same as for ids 22-39. It only matters if streaming fails, since a looped stream does not stop by itself. A cave that keeps every register (flags only) would fix it:

```
0x59BABE: E9 <rel32 cave> 90 90 90 90
cave:     cmp eax,0x15 ; jbe 0x59BAC7     ; 0..0x15 (unsigned also rejects < 0)
          cmp eax,0x28 ; jb  0x59BB17
          cmp eax,0x2A ; jbe 0x59BAC7     ; 40..42
          jmp 0x59BB17
```

**Readers checked that need no patch**

- **Gallery unlock** (`FUN_0060d760`, called from `FUN_0053dc80`, `FUN_00433390`, `FUN_0059bbc0`, …). It scans the 40-byte id list 0x7228DC and returns when the id is absent, so ids 40-42 unlock nothing and harm nothing. The other scans of 0x7228DC are the same kind of value scan, each bounded by `cmp ecx,0x28` (0x42CED7, 0x5A0502, 0x5BC9D8, 0x609C00). The gallery screen (0x5C9698 and 0x5D1D92 read list entries; 0x5D258C and 0x5D25E3 read names at 0x74FAD0 and 0x74FB70; count 0x28 at 0x5D1D84 and 0x5D2595) only ever sees list entries, which are 0-39.
- **Why the gallery is not extended.**
  - Both tables are followed by other data: 0x722904 just after the id list, before the movie list at 0x722908, and the 8-byte table 0x74FB70 just after the name table.
  - The unlock bits are save+0xB4 + bit, 40 bits = 5 bytes. Bits 40-42 would land in save+0xB9, which is another bitfield (written at 0x42CECC and read at 0x60D7C4).
  - Extending it would mean relocating three tables and a save bitfield. **Recommendation: no gallery patch.** The three tracks play in battle but are not listed in the BGM gallery.
- **Stream count / header size fields (+0x14, +0x0C).** Not read: `FUN_00686400` takes the length from +8, which the exe forces. The `ksg2::CSoundStreamset` methods (0x686930, 0x686940) do not touch them. Write correct values anyway (43, 0xC4, real file size).
- **Id-indexed tables.** None. A scan of the 108 instructions that reference `[0x75C5A4]` (±40 instructions) found no table indexed by the BGM id; the hits are unrelated (0x717028, 0x717100, 0x75BEF8, 0x711428).
- **Load-time wait `FUN_0059bee0`** (called from the LINKDATA reader `FUN_00401290` at 0x4012C6). It polls the stream status before a blocking read, up to 400 × 20 ms. The threshold depends on the current id: 0x1D uses 0.95/0.40, 0x20 uses 0.65, 0-0x15 use 0.45/0.40, and every other id uses 0.55. Ids 40-42 get the 0.55 class, like ids 22-39. The meaning of the polled value (buffer fill?) is inferred. It is harmless either way, so no patch.
- **Id getter `FUN_0059c050`** (current id, or −1). Its only caller, 0x5E4E8B, compares the id with 0x20. Unaffected.
- **Other `+0x24` writers** use fixed ids (0x17, 0x1A, 0x1E, 0x22, 0x24). They are unaffected.
- **The snapshot byte** (record+0x14) is a u8, so 40-42 fit.

**Install (main session).** Copy `extracted/port/bgm/BGMLink.g1l` to `<game>\mods\bgm\BGMLink.g1l` and leave `<game>\bgm\BGMLink.g1l` stock. Then add the patches above to `ps2content.cpp` (or a new `bgm.cpp`), gated as described.

**Open points (unverified):**
- **Path string lifetime.** The B-BGMPATH string must be static storage in the DLL, because the stream object may keep the pointer.
- **Path redirect.** Pushing a DLL-owned relative path is assumed to work for both opens: `FUN_0067ce70`, and the KslStrFile open in `FUN_00686400` via `[esi+0x10]` vtable +4. The vanilla path is relative too, but this was not traced into the file layer.
- **In game.** Not tested: playback of 40-42, the loop seam, the interim-save resume and the gallery leaving ids 40-42 alone.
- **PC loop points.** On the PC, looped tracks do not use the PS2 loop points exactly. Their loop starts are 30-4,800 samples earlier than `(loop − 1)·28`, with the same loop length. On track 22 this is a 10-sample stream lag plus a loop region moved about 300 samples earlier. The reason is unknown, probably KOEI's conversion. The ports use the PS2 points unchanged (frame 1 on, loop at `(loop − 1)·28`), which is what the PS2 plays.

## 5. Musou Mode

### Table layout (confirmed)

| VA | Layout | Meaning |
|---|---|---|
| 0x716BC8 | `u8 [17][6]` | Musou row → scenario per chapter. The map comes from 0x716A94. |
| 0x716C30 | `u8 [17][6]` | Movie before each chapter (always set; inferred to be a movie id, see below) |
| 0x716C98 | `u8 [17][6]` | Second movie slot, played after the stage-select step (0xC1 = none). Its position in the flow is from `FUN_004043e0`; the label "mid" is a guess. |
| 0x716D00 | `u8 [17][6]` | Movie after the battle (0xC1 = none) |
| 0x716D68 | `u8 [17]` | Ending movie |

Event ids are inferred to be `movie\movieNNN.wmv` numbers. The format string `%s\movie\movie%03d.wmv` is at file offset 0x324520. There are 192 files, 000-191. `FUN_0042cb60` matches these ids against the gallery list `DAT_00722908` (170 entries) to set "viewed" bits. The sentinel is the **byte 0xC1 (193)**. The PS2 numbers the new stories' movies 193-251 and widens two of the tables to u16 with 0x100 = none, so the PC byte tables cannot hold them.

### PC Musou stories (scenario/map), from `stages_tables.py`

| Row/char | Ch1 | Ch2 | Ch3 | Ch4 | Ch5 | Ch6 |
|---|---|---|---|---|---|---|
| 0 Xiahou Dun | 1 Hu Lao | 3 Xia Pi | 8 Guan Du | 13 Chang Ban | 22 He Fei | 43 Wu Zhang |
| 1 Dian Wei | 0 Yellow T. | 8 Guan Du | 13 Chang Ban | 15 Chi Bi | 29 Fan | 41 He Fei C. |
| 2 Sima Yi | 15 Chi Bi | 26 Ding Jun | 29 Fan | 35 Han Zhong | 43 Wu Zhang | 12 Xu Chang |
| 3 Zhang Liao | 8 | 13 | 15 | 22 | 38 Shi Ting | 41 |
| 4 Cao Cao | 1 | 8 | 15 | 26 | 38 | 43 |
| 5 Zhou Yu | 1 | 6 Conq. Wu | 10 Xu Chang | 16 Chi Bi | 19 Jing | 33 Yi Ling |
| 6 Lu Xun | 10 | 19 | 29 | 33 | 39 | 42 |
| 7 Sun Shang Xiang | 6 | 10 | 16 | 18 Cheng Du | 34 | 42 |
| 8 Gan Ning | 16 | 19 | 23 | 29 | 39 | 42 |
| 9 Sun Jian | 0 | 1 | 4 | 20 | 30 | 24 |
| 10 Zhao Yun | 1 | 14 | 18 | 27 | 34 | 36 |
| 11 Guan Yu | 0 | 1 | 8 | 16 | 31 | 44 |
| 12 Zhang Fei | 0 | 3 | 7 Yuan Shu | 14 | 34 | 36 |
| 13 Zhuge Liang | 14 | 16 | 18 | 27 | 36 | 44 |
| 14 Liu Bei | 0 | 7 | 14 | 18 | 34 | 44 |
| 15 Diao Chan | 5 | 25 | 21 | 37 | 32 | 11 |
| 16 Lu Bu | 5 | 9 | 40 | 17 | 28 | 2 |

### PS2 rows 17-22 (from the PS2 ELF; this replaces the wiki snippet in `ps2_differences.md`)

Rows are assigned by matching the stage list and the movie-id blocks (193 Zhang He, 203 Cao Pi, 213 Taishi Ci, 223 Ling Tong, 233 Ma Chao, 243 Yue Ying). Row 17 is Cao Pi: scenarios 60 and 61 use PS2 force 0x11, "Cao Pi's Forces". PS2 adds forces 0x11 Cao Pi, 0x12 Yuan Tan and 0x13 Liu Yong; 0x14 = none. The PS2 character→row map is code, not a table: ELF `0x2B5FF0` returns 17 for 22 (Cao Pi), 18 for 20 (Zhang He), 19 for 27 (Ling Tong), 20 for 23 (Taishi Ci), 21 for 30 (Ma Chao), 22 for 40 (Yue Ying), and the id itself otherwise. `0x2B5D60(row, chapter)` reads the PS2 Musou table, `lbu [0x3AF510 + row*6 + chapter]`. This is the indirection the PC port needs (confirmed by disassembly, 2026-12-12).

| PS2 row | Character | Scenarios (map) |
|---|---|---|
| 17 | Cao Pi | 3 Xia Pi, **52 He Bei (m24)**, 29 Fan, 60 Shi Ting*, 61 Wu Zhang*, 59 Xu Chang* |
| 18 | Zhang He | 51 Guan Du*, 15 Chi Bi, 26 Ding Jun, 35 Han Zhong, **57 Jie Ting (m27)**, 61 Wu Zhang* |
| 19 | Ling Tong | 16 Chi Bi, 19 Jing, 23 He Fei, **56 Ru Xu Kou (m26)**, 29 Fan, 33 Yi Ling |
| 20 | Taishi Ci | 0 Yellow T., **50 Jiang Dong (m23)**, 62 Xia Pi*, 10 Xu Chang, 23 He Fei, 29 Fan |
| 21 | Ma Chao | **53 Tong Gate (m25)**, 54 Cheng Du*, 55 Jing*, 27 Ding Jun, 34 Yi Ling, **58 Jie Ting (m27)** |
| 22 | Yue Ying | 14 Chang Ban, 16 Chi Bi, 55 Jing*, 27 Ding Jun, 36 Han Zhong, 44 Wu Zhang |

\* = a new PS2 scenario on an existing map. Bold = a new map.

### What limits Musou Mode to 17 characters (all confirmed)

1. **The row is the character.** `FUN_00404310` sets `row = chosen % 0x11`. `FUN_00404270` writes the row into +0x69C, the player character. The select screen (`FUN_005a3320`) treats the row as a character id: kingdom from `FUN_00423490(row)` and the 0x716A2C grid. A Musou Mode for Ma Chao (30) needs a row→character indirection at those sites, not only longer tables.
2. **Hard bound 0x11:** `FUN_00404310`, `FUN_004043e0` (`!= 0x11`), `FUN_005a3320` (`< 0x11`, and at most **5 stories per kingdom**, 4 kingdoms × 5 slots. Wei, Wu and Shu are all full at 5/5, and each gains two PS2 stories, so this array must widen to 7), `FUN_0042cb60` (`< 0x66` = 17×6), `FUN_005b9a70`, `FUN_0060e5d0`.
3. **Save layout** (`FUN_0060e330`, save object from `FUN_0060e550`):

   | Offset | Content |
   |---|---|
   | +0xB58 | 41 × 0xA8 character records (+0xBFC + id×0xA8 = unlocked) |
   | +0x2640 | 45 × 0x14 scenario records (+0x10 available in Free Mode, +0xC cleared, KO/time bests) |
   | +0x29C4 | 17 × 4 Musou records (byte 0 unlocked, byte 1 cleared) |
   | +0x2A08 | 8 × 0x3C records |

   These arrays are packed back to back: the scenario array ends exactly where the Musou array starts. **None of them can grow in place.** New scenarios or rows need a side save (for example, written by the mod DLL) or a moved save block.
4. **Unlocks:** a new save (`FUN_0060e5d0`) unlocks rows 0,1,2,5,6,7,10,11,12, their characters, and their chapter-1 scenarios in Free Mode. Finishing chapter 6 sets Musou byte 1 (`FUN_0042cb60`). Finishing other chapters unlocks the next scenario in Free Mode. These sites use **one index for both** the Musou record (+0x29C4) and the character record (+0xBFC), so they also need the row→character indirection.
5. **Text and art:** `ui/stsel_e.mes` has exactly 17 descriptions in row order, and `ui/stsel_e.lzp` holds the matching art. Narration (`ui/narration_e.mes`, `ui/narration/charaNN.lzp`) was not decoded.

### Message files (format: u32 count, u32 offset[count], NUL-terminated strings)

| File | Count | Content |
|---|---|---|
| `ui/stsel_e.mes` | 17 | Musou story-select character blurbs, row order |
| `ui/snsel_e.mes` | 45 | Free Mode scenario blurbs, scenarios 0-44 |
| `ui/loading_e.mes` | 92 | 0-44 scenario loading text, 45-49 challenge rules, 50-90 bios of characters 0-40, 91 "From OFFICERS" |
| exe 0x74FA70 / 0x74F9F0 | 24 / 17 | Battle names and force names (English strings in `.rdata`) |

The code that indexes these files was not located. Adding scenarios at index 50 or above inside `loading_e.mes` would shift the character bios, so append, or remap the index base once it is found.

## 6. Free Mode

`FUN_005b9a70` builds the list. It loops over scenarios 0-0x2C (45). For each one whose save record is marked available (+0x10), it groups the scenario under its battle id (0x716A60). The battle list holds at most **0x13 (19) battles with 4 scenarios each** (fixed arrays at +0x7C and +0xC8). Names come from 0x74FA70 (`FUN_005bc010`, bound 0x18), scenario labels from forces ("%s Scenario"), and stars from 0x716B60.

Selecting a scenario (`FUN_004048a0`) sets +0x6B0 and sets +0x6AC from 0x716A94.

**Can a stage be appended?** Not with data alone:
- Scenario 45 and up are Challenge scenarios, and the save array has 45 entries.
- The battle arrays are 19 × 4.
- Battle id 24 is the "none" value.
- Maps ≥ 23 hit the `< 0x17` checks and the aliased archive ids.

Practical routes:
- **(a) Repurpose slots.** Replace scenarios, for example a second scenario on the same map, or reuse Challenge maps 18-22, which have exactly five complete file families. Challenge maps need briefing patches (`< 0x12`) and lose Challenge Mode.
- **(b) Extend.** Relocate the 50/23/24/17-entry tables, raise the bounds above, add DLL-side virtual archive entries plus a remap hook on `FUN_00402270`/`FUN_004026a0` ("current map ≥ 23 and id == base + map → virtual entry"), add a side save, and patch the inline per-map tables.

## 7. Proof experiments (both untested)

1. **Loose file only (no exe change).** Copy `extracted/pc/scenario/16sn_e.bin` (Chi Bi, Allied side) to `DW6 PC\mods\scenario\15sn_e.bin` (Chi Bi, Cao Cao's side). The pair matches on map 7, on the roster flag 0x716B94 (0) and on the sec-4 length (3). Scenario 15 is available in Free Mode on a new save, and it is chapter 1 of Sima Yi's Musou Mode. Expect Allied bases, events and objectives under the Cao Cao scenario's menu entry. This shows a battle definition can be swapped through `mods\`. Avoid 02→01: the scenarios differ in 0x716B94, which `FUN_0042a230` reads by scenario id. Never swap across maps: base coordinates are map-space. Next step: a converted PS2 scenario on an existing map (for example PS2 59 → PC slot 10, both map 5), after the officer-id remap.
2. **One-byte table patch.** At VA 0x716BC8 (file offset 0x316BC8), change Xiahou Dun's chapter-1 scenario from `01` to `2B`. Musou Mode chapter 1 should then load Wu Zhang Plains (scenario 43, map 17 through 0x716A94). The pre-battle movie stays 3 because 0x716C30 is unchanged. This shows that Musou chapters, and the maps they load, are driven only by the table.
3. **Musou Mode for a clone (design; needs a code cave).** At 0x4042A7, `89 BE 9C 06 00 00` (`mov [esi+0x69C], edi`, row → character) is the only write of the row into the player character on the Musou path. Other writes are Free Mode `FUN_004048a0`, `FUN_00404c90` and demo `FUN_00407380`, from the `stages_imm.py 0x69c` scan. Replace it with a 5-byte `jmp` to a cave doing `movzx eax, byte [edi+row2char]; mov [esi+0x69C], eax; jmp 0x4042AD`. With `row2char[16] = 30`, Lu Bu's story plays as Ma Chao. The select screen, `stsel` art and save rows still say Lu Bu. Loose files cannot do this.

## 8. Open items

- Meaning of the five u32 values in 0x753B70.
- `FUN_0058fc90`, `FUN_00598300` per-map values.
- Field-level layout of scenario sections 1, 2 and 5.
- `common/unittype.bin` fields.
- PS2 `ACT `/`POIN`/`slop` versus PC `Opl2`/`celbin`.
