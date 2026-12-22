# Pre-flight checks for the converted PS2 movesets

These are static checks of the six converted motion files and the Zhao Yun rosetta file, run before any in-game test. Nothing here was run in game. The engine rules come from `extracted/re/DW6_WIN.exe.decomp.c` (excerpts only). Confidence is marked **[high]**, **[med]** or **[low]**.

**Files checked:**
- `extracted/port/build/{20Choukou,22Souhi,23Taishiji,27Ryoutou,30Bachou,40Getsuei}.bin`;
- `extracted/port/build/10Chouun_rosetta.bin`.

**Tool:** `tools/moveset/preflight.py` (standard library; run with `python -I`).

| Command | Covers |
|---|---|
| `tables` | Containers, link emulation, references, bullets, hit types against weapon objects, timing |
| `g1a` | Every G1A: strict parse, bone ids, duration, NaN/inf, quaternion norms |
| `attach` | Joints 41/42: PS2 source, converted output and stock compared |
| `sweep` | Per-frame step of the hit-carrying attach joint inside every hit window |
| `all` | All four. Takes about 10 s. |
| `kits [root]` | The install kits in `extracted/port/kits/` (see "Check 6"). Not part of `all`. |

Background: [movesets.md](movesets.md), [moveset_tables.md](moveset_tables.md), [weapons_hits_effects.md](weapons_hits_effects.md), [anim_retarget.md](../formats/anim_retarget.md), [g1a.md](../formats/g1a.md).

## Verdict

**No crash path was found in the seven files.** The engine's own null checks, or a configuration stock already ships, cover every risk found.

1. **The rosetta file is safe to test now, on its own.** [high]
   - Its tables are stock Zhao Yun's, and so are its sec3 and sec4.
   - All 174 G1As pass every check.
   - No frame field falls outside its new clip.
   - It needs no other changed file.
2. **The six ports can be tested once the support tables are installed** (see "Install together" below). [high for crash safety, med for behaviour]
3. **Fixed (2026-12-13 check):** the bullet remap no longer uses rows 7 and 8, which the exe hard-codes (next section). `bullet_remap.csv` now moves PS2 49 → **54** and PS2 63 → **57**, and the rebuilt `27Ryoutou.bin` and `40Getsuei.bin` use them.
4. **The install kits pass** `preflight.py kits` (Check 6): `extracted/port/kits/ALL/mods` holds all six containers, one merged copy of the three tables and the weapon models.

### Was a must-fix: bullet remap targets 7 and 8 [high] (fixed)

Status on 2026-12-13: done. `tools/weapon/port_weapon_tables.py` excludes the exe-reserved set and the rows below 0x30. A rerun to scratch reproduces the shipped tables and `bullet_remap.csv` byte for byte (49 → 54, 63 → 57). The record below is kept for the reasoning.

`port_weapon_tables.py` picked rows 7 and 8 because no motion file references them. But the exe spawns both rows by constant id:

| Row | Exe site | What changes once the port row is installed |
|---|---|---|
| **7** | `FUN_004fd640` calls `FUN_004fae90(…, 7, …)` every 10 ticks. It is called from a 10-slot object list at `+0x3E88` (`FUN_004fadf0`). Stock row 7 is an invisible 50×50 bullet with flags 0x800: a periodic area-damage source, probably fire or a hazard [low on what it is]. | That damage area becomes Yue Ying's PS2 bolt (row 49). |
| **8** | `FUN_0051f600` (bow and crossbow units, reached from `FUN_0051c240`) and the spawner `FUN_0051e240` set the bullet id to 8 when actor `+0xE8` bit 19 is set (`uStack_134 = 8` for set 0x34). Stock row 8 is a 20×20 bullet with effect byte 0x64. | Those archers' special arrows become Ling Tong's PS2 row 63. |

Other bullet ids the exe hard-codes:
- 0, 2, 3, 9 and 10 (archer aim and crossbow code);
- 0x12 and 0x14 (the set-7/40 override, below);
- 6, 0x4A, 0x51 and 0xF0;
- 0xF2–0xFD (gimmick spawners `FUN_004e7890`/`FUN_004e7920`/`FUN_004e79c0`).

The call sites with a variable id (for example `local_2c` at decomp line 158758) were not traced.

**Fix (applied):**
1. In `tools/weapon/port_weapon_tables.py`, exclude an exe-reserved set from `free`: `{0, 1, 2, 3, 6, 7, 8, 9, 10, 0x12, 0x14, 0x4A, 0x51} | set(range(0xF0, 0x100))`. Taking the first two remaining free rows is not enough: the next ones, 10 and 11, are the crossbow row and an unexplained row next to the SSX arrows (13–31).
2. Pick two rows explicitly, for example **54 and 57**. They are referenced by no motion `.bin`/`.bin2` sec1, are not on the exe list above, and are not among the PS2 new rows.
3. Regenerate `bullet_remap.csv`.
4. Rerun `ps2_tables_to_pc.py port --standin-weapons`, so that sec1 bytes 0x15B +0x28 (Yue Ying) and 0x17E +0x28 (Ling Tong) change.
5. Rebuild `27Ryoutou.bin` and `40Getsuei.bin`.

The rest of the port BulletData is safe. Its 17 changed rows (12, 42, 48, 54, 57, 58, 70, 75–77, 82, 90, 134, 179–181, 216; before the fix 7 and 8 in place of 54 and 57) are referenced by **no** stock motion file (`.bin` or `.bin2`). None of them is on the exe list.

### Install together (otherwise the ports misbehave, but do not crash) [high]

The six motion files rely on the port tables in `extracted/port/weapon/`:

- **`WeaponData.bin`.** Hit types ≤ 7 pick weapon object `actor+0x264[bone == 42]`. Even types (bone 42) need object 1 (WeaponData byte 0); odd types (bone 41) need object 0 (byte 1).
  - **Zhang He** has 37 channels that need object 1, and **Taishi Ci** 43 (4 of them bullets).
  - The stock rows are `ff 3f` / `ff 48`, with no object 1. With them, those hits never land and those bullets never spawn: `FUN_00520370`, `FUN_0051fc20` and `FUN_0058b340` all return 0 on a null object.
  - The port rows (`3f 3f 03`, `48 48 03`) give both hands a weapon.
  - Cao Pi, Ling Tong, Ma Chao and Yue Ying use object 0 only.
- **`WeaponModelData.bin`.** Stock row 123 (Yue Ying) is an all-zero box, so her melee could never hit. The port row holds the PS2 box.
- **`BulletData.bin`** (after the fix above). Without it, every new id fires whatever unrelated bullet sits in that stock row; rows 12 and 82, for example, are rows no stock motion file uses.
- **Keep the stock `PtnData.bin`.** Every slot the ports lack is filled from it (see check 2). If groups 4–11 were set to 0xFF, the swim slots would drop to idle.

## Check 1. Timing [high]

**Units.** Actor `+0x48` (time) is compared directly with the u8/u16 frame fields:
- `FUN_0050fdf0`: cues and sec1 `+0x30`;
- the hit-window readers (`+0x0D/+0x0E`, `+0x1B/+0x1C`, interval `+0x35`);
- `FUN_00510660` and the chain code: `+0x0B`;
- `+0x0A`.

Of 4,391 stock frame fields, 4,346 fit their clip in 60 Hz frames; only 366 would fit if the unit were seconds. **The fields are 60 Hz frames.** Every reader is a float compare, so an out-of-range value means an event never fires. It never means a crash.

**Fields checked.** Each is checked against the clip that the record's animation actually links to (own bank, PtnMotion or record 0):
- sec0: the 4 cues, and the attach switch `+0x21/+0x22` when `+0x20` is set;
- sec1: `+0x0A`, `+0x0B` (combo-link frame), the start and end of both hit channels, and `+0x30` (voice, when `+0x2F` < 0x13).

**Stock baseline** (04, 10, 07, and the stock clones 20–40 on their PtnMotion clips):

| Field | Stock count past the clip end |
|---|---|
| cue | 29 of 1,865, up to +33 |
| `+0x0B` | 14 of 533, up to +12 |
| voice | 2 of 527 |
| hit windows | 0 of 679 |

**Ports.** Each port has 3 stock-like cue overruns, shared by every file including stock Zhao Yun: records 0x120/0x121, cue 0x59, on the 49-frame PtnMotion clip of slots 288/289. The other overruns:

| File | Record | Field | Value / clip length |
|---|---|---|---|
| Zhang He | 0x167 | `+0x0B` link | 98 / 83 |
| Zhang He | 0x167 | cue 0x3F | 95 / 83 |
| Cao Pi | 0x164 | cue 0x04 | 36 / 11 |
| Ling Tong | 0x15C, 0x1A6, 0x1A7, 0x1A8 | `+0x0B` link | 119 / 69 (slot 348) |
| Ling Tong | 0x166 | hit0 end | 14 / 12 |
| Yue Ying | 0x157, 0x158 | hit1 end | 30 / 29 |
| Yue Ying | 0x17E | hit0 end | 70 / 69 |
| **Yue Ying** | **0x1A2** | **hit1 window** | **139–143 / 109** |

- **Every one of these is in the PS2 data itself.** The PS2 tables, checked against the PS2 clip lengths, give the same values (`ps2_native`). PS2 Cao Cao has the same kind of case: `+0x0B` = 102 on a 101-frame clip.
- So they are faithful to PS2, not conversion errors.
- In practice:
  - Yue Ying's 0x1A2 second hit channel never fires, as on PS2.
  - Ling Tong's 0x15C/0x1A6–0x1A8 cannot chain before the clip ends.
  - An end overrun only keeps the window open until the clip ends.
- **Rosetta:** its clips for slots 12 and 14–17 are one frame shorter than stock (79/39 against 80/40 frames). No stock field reaches those last frames, so the rosetta adds no new overrun.

## Check 2. References [high]

**Container.**
- Every file is a well-formed 5-section container with 512-slot banks.
- Each port's sec0/sec1 is byte-identical to `extracted/port/moveset/NN_sec01_standin.bin`.
- The rosetta's sec0, sec1, sec3 and sec4 are byte-identical to stock `10Chouun.bin`, and its sec2 has the same 174 slots.
- The engine bank holds 0x200 entries (`FUN_0050b280`), so 150–174 G1As fit.

**Link emulation.** This reproduces `FUN_0050a960` → `FUN_0050a700` → `FUN_0050a160`/`FUN_0050a0d0`/`FUN_0050a230`. It was validated on stock: every stock file links with zero idle fallbacks.
- **Record 0** resolves to its own sec2 slot 0 in all seven files. This matters: if nothing resolves, the linker falls back to record 0's own raw `+0x08` (a null pointer), and SetAction dereferences it.
- **Player mode: no record falls back to idle** in any of the seven files. There are no unknown idle references to explain.
- **What the ports take from PtnMotion** (87 records each). Each set's stock PtnData row fills:
  - groups 0–3 (shared reactions and locomotion: slots 29–36, 42–46, 91–95, 116–117 and 256–319) from the body variant (label 8; 12 for Taishi Ci; 7 for Yue Ying). Stock 04 and 10 take the same 78 records this way.
  - the **swim slots 50, 52–55, 85 and 87–89** from the clone family's clip: label 28 spear (Zhang He, Taishi Ci, Ma Chao), 41 sword (Cao Pi), 24 halberd (Ling Tong), 7 Sun Shang Xiang (Yue Ying). Their records' timings come from the PC clone files (moveset_tables.md §3), so they match those clips.
  - No port slot misses its PS2 source: every PS2 slot is in sec2.
- **NPC copies.** For a set that is not the current player's character, the engine skips slots 14–17 and 60–63 (`FUN_0050af60`; the linker goes straight to record 0). So records 0x0E–0x11 and 0x3C–0x3F play idle for NPC Zhang He and the others.
  - Stock unique sets do exactly the same, so this is expected.
  - These are the player-only slots: 0x3C→0x3D and 0x3E→0x3F are two chained long clips (Zhang He 280+101 and 400+101 frames). They are the victory and defeat poses. Their cameras come from `camera/wlview.bin` and need the ps2content cave C-WINCAM (movesets.md section 7).

**Weapon references.**
- Every sec0 `+0x14/+0x18` in the six files is 0x1FF.
- The rosetta keeps stock Zhao Yun's 4 references (0x155–0x158 → his own 2 sec3 slots).

**Next action and parent links.**
- No sec0 `+0x0C` points at an empty record.
- No sec1 `+0x08` parent points at an empty record.

**Bullets.** Every id is a non-empty row of the port `BulletData.bin`:
- **The remaps are applied:** Yue Ying uses 54 and no 49; Ling Tong uses 57 and no 63 (7 and 8 before the fix).
- **The changed rows are exactly the documented PS2 rows:** Zhang He 179–181; Taishi Ci 75–77; Ma Chao 75, 76, 82; Ling Tong 57; Yue Ying 12, 42, 48, 54, 58, 70, 90, 134, 216. Every other id equals the PC row.
- In `extracted/port/weapon/BulletData.bin`, new rows have effect 0xFF, so they fly and hit but are invisible (weapons_hits_effects.md §3.3). The kits map those effects to PC effects (weapons_hits_effects.md §8).

## Check 3. G1A sanity [high]

| File | Model (index / joints) | G1As | Max bone id | Max \|\|q\|−1\| |
|---|---|---|---|---|
| 20 | N20_Choukou (144 / 143) | 152 | 127 | 0.0054 |
| 22 | N22_Souhi (128 / 128) | 150 | 127 | 0.0051 |
| 23 | N23_Taishiji (131 / 131) | 150 | 127 | 0.0053 |
| 27 | N27_Ryoutou (137 / 137) | 160 | 122 | 0.0054 |
| 30 | N30_Bachou (128 / 128) | 150 | 127 | 0.0049 |
| 40 | N40_Getsuei (138 / 138) | 150 | 97 | 0.0054 |
| rosetta | P10_Chouun (133 / 133) | 174 | 114 | 0.0071 (stock 10: 0.0081) |

Every G1A:
- parses strictly (canonical layout);
- has no NaN or inf in any key or time;
- has strictly increasing key times, with every curve's last time bitwise equal to the duration;
- uses bone ids (both groups) that map to a joint in the model's SM1G index table.

**Durations** equal the PS2 frame count, `(nframes − 1)/60`, read from the PS2 blobs and not from `index.json`, for every slot; slot 419 follows its `nframes/60` rule. The rosetta has two exceptions, both harmless:
- its 9 swim slots (50, 52–55, 85, 87–89) are stock G1As with no PS2 source;
- slot 355 is a 1-frame PS2 clip written as 1/60 s.

Quaternion norms were measured on the raw curve values at every 60 Hz frame, before the engine normalises them. They stay within stock's range.

## Check 4. Weapon-attach joints 41/42 [high]

Hit boxes hang on joint 41 (odd hit types, object 0) or 42 (even types, object 1); the box's X axis runs along the blade.

| Slot | Joint | Converted vs PS2 | Stock vs PS2 | Notes |
|---|---|---|---|---|
| Cao Cao 68, 99, 112, 113, 119 | 41 | ≤ 0.6° | exact | |
| Cao Cao 68, 99, 112, 113, 119 | 42 | ≤ 0.6° | up to 173° | |
| Zhao Yun 352 | 41 | ≤ 0.6° | up to 38°, plus 11.5 u of attach position, frames 23–30 | |
| Zhao Yun 404 | 41 | ≤ 0.6° | up to 23°, frames 21–24 | |
| Zhao Yun 404, 462 | 42 | ≤ 0.6° | up to 74° | |

**Cause.** The conversion reproduces the PS2 source. It is the **stock PC** that differs:
- In Cao Cao 112/113/119, PS2 bone 25 (PC 42) is **constant** (one key per channel). Stock PC animates joint 42 there, with snaps of up to 120° per frame.
- In the other slots, both have animated attach curves that part ways near the end of the clip, while the body joints agree.
- So these are PC-side re-authoring of the attach channels, not a mapping or transform error. None of these slots uses the sec0 `+0x20` attach switch.

**Reach.**
- **Cao Cao:** none. Every difference is on joint 42, and Cao Cao has no object 1 (WeaponData `ff 0c`). None of the five slots is an attack.
- **Zhao Yun:**
  - 404 and 462: joint 42 is likewise unused (`ff 1e`), and 462's hit is a body hit (type 18).
  - **352 (0x160):** frames 23–28 of its type-1 window (frames 1–28) aim the spear up to 14° differently from stock, moving the 245-unit tip by up to 52 units.
  - **404 (0x194):** frames 21–22 of window 10–22 aim it up to 9° differently (tip ≤ 37 u).
  - Both are small and last only a few frames.
- **The six ports have no stock reference.** Their 41/42 are PS2-faithful, so reach is PS2's.
- **Sweep check.** The largest per-frame attach step inside any port hit window is 73° (Ling Tong 0x1CF), against 130° in stock Cao Cao. The rosetta matches stock Zhao Yun (66.7° against 66.6°). No port widens the swept volume beyond what stock does. Zhang He's attach joints do not move at all inside his windows; the PS2 claws animate through the weapon object only.

## Check 5. Yue Ying's set-40 code and the flexible-weapon code [high]

**`FUN_0051f9e0` (the `cmp al,0x28` at 0x51F9F4).**
- **Reads:** only actor fields: `+0x0C` set, `+0x58` slot, `+0xD8/+0xE0/+0x150`, `+0x11D` level and `+0x1EA` weapon row.
- **Writes:**
  - the shot count (3–6) and spread angles into its caller's 7-float buffer;
  - for slots 0x140–0x14D at level 3 or in Musou, the bullet id **0x12**; for slots 0x185–0x190, the bullet id **0x14**. Both are Sun Shang Xiang arrow rows, unchanged in the port BulletData, drawn as an arrow model.
- It does not touch the weapon objects, the animation banks or sec3/sec4.
- **Behaviour:** at full combo level, Yue Ying's normals fire SSX arrows in place of her bolts. That is a visible difference, but safe.

**`FUN_0051e240` (the `cmp eax,0x28` at 0x51E2AC)** is the bullet spawner itself (it is also the caller of `FUN_0051f9e0`).
- The set-40 test only sets a factor for variant-2 weapons.
- Weapon hit types reach the weapon object through `FUN_0051fc20`, which returns 0 when `actor+0x264/+0x268` is null.
- The bullet row comes from `FUN_004fb400` (`id*0x60 + table`). Ids are u8 and the table has 256 rows, so the row is always in range.

**Empty banks and 0x1FF.**
- The linker turns a 0x1FF reference, or any reference into an empty bank, into a null pointer (`FUN_0050a960`; the bank object is not even created for a zero-size section).
- `FUN_004e2330` and `FUN_004dcdd0` pass that pointer to the weapon object only when the object exists.
- **Stock does this all the time:** Cao Cao has empty sec3/sec4 and 0x1FF on every record. Null weapon-object animation pointers are therefore normal engine input.
- With the port WeaponData (`ff 7b`), Yue Ying has no object 1. Every `+0x268` reader found checks for null:
  - `FUN_00520370`, `FUN_0051fc20`, `FUN_0058b340`, `FUN_004e2330`, `FUN_004dcdd0` and `FUN_004e14d0`;
  - `FUN_0058c0a0` dereferences it unchecked, but it runs only for family 1 (Dian Wei).
- All her weapon channels are odd types (object 0).

**Zhang He and Ling Tong: the premise does not hold.**
- `FUN_00520120` keys only weapon families 1, 2, 13, 15, 38 and 39.
- Across all 17 functions that compute `weapon_row/3` or `%3`, the only constant 0x1B (27) is a **hit type** (in `FUN_0051fdd0`), not a family. No family 20 or 27 appears anywhere.
- So for families 20 and 27, `FUN_00520120` returns 0, and `FUN_00520370` takes the rigid-box path. The weapon G1M's skeleton (`weaponobj+0x34`) is never read for hits, and a rigid stand-in with one joint is safe.
- Weapon cloth physics (`FUN_004f0c00`) runs only for a weapon whose `+0x94` physics object exists. It works on that model's own skeleton.

## Check 6. Install kits (`preflight.py kits`) [high for the checks, med for behaviour]

**Trees.**
- `tools/moveset/build_kits.py` writes one kit per character, `extracted/port/kits/<Name>/mods/...` (Name = ZhangHe, CaoPi, TaishiCi, LingTong, MaChao, YueYing), and the combined `ALL/mods/...`. Each kit had 6 files (Yue Ying's 7) and ALL 22 at first. Since 2026-12-14 ALL has 26: the .bin2 files of the flexible weapons, efffix.bin, and `camera/wlview.bin` (the victory cameras, movesets.md section 7). wlview.bin is shared by every kit.
- `ALL/manifest.csv` and `ALL/MANIFEST.txt` list every file with its md5, archive id and the stock file it replaces.
- Files outside `mods/` are not installed. `ALL/alt/standin/` holds the stock stand-ins W138 (Taishi Ci) and W057 (Ma Chao, as in the 2026-12-12 run).
- Yue Ying's kit (and ALL) also overrides `effect/efffix.bin`. It is stock except that effect 287 (the bolt substitute) may have 8 instances instead of 2. The check verifies that no other byte changes and that no stock effect is unloaded.

**What the check verifies:**
- Every kit holds its built container byte for byte.
- `BulletData.bin`, `WeaponData.bin` and `WeaponModelData.bin` are **one merged copy, identical in every kit and in ALL**, so kits can be installed together in any order.
- ALL is exactly the union of the kits, and no two kits disagree on a path.
- **WeaponData:** only rows of families 20, 22, 23, 27, 30 and 40 differ from stock. Each holds the PS2 bytes 0–2 with the PC byte 3.
- **WeaponModelData:** only the 18 PS2 model ids differ, and each holds the PS2 box.
- **The tested Ma Chao rows are kept:** WeaponData 90–92 and WeaponModelData 93–95 are unchanged. BulletData 75, 76 and 82 differ only in the effect byte, which is 0xFF in the tested kit and mapped now.
- **BulletData:** only the 17 rows of `bullet_remap.csv` differ.
  - Each equals its PS2 row except the effect byte.
  - None is exe-reserved.
  - Each effect byte is 0xFF, or a PC effect in 124–290 with a non-zero `efffix` instance count.
- **Per character:**
  - every referenced bullet row is non-empty, and exe-reserved rows are untouched;
  - every weapon object that a hit channel needs exists in all three WeaponData variants;
  - each model id has a box of non-zero length;
  - the slot G1M of each model id (archive `0x552 + (id − 0x36)/3`) parses with `tools/weapon/g1m_write.py` and rewrites byte-exact;
  - the G1T is `GT1G0500`.

**Result (2026-12-13): OK, no failures.**

| Character | Weapon slot | Source | Joints | Box x (PS2) | Bullet effects |
|---|---|---|---|---|---|
| Zhang He | W063 (both hands) | stock W024_Kannei0, stand-in | 1 | −15…77 | 179/180 → 210; 181 → 223 |
| Cao Pi | W069 | converted PS2 741 | 1 | −36…180 | all stock |
| Taishi Ci | W072 (both hands) | converted PS2 744 | 1 | −20…120 | 75 → 190; 76/77 → 191 |
| Ling Tong | W084 | stock W141_GeneralStaff0, stand-in | 7 | −44…44 | 57 → 192 (PS2 63 → PC + 3) |
| Ma Chao | W093 | converted PS2 755 | 1 | −40…199 | 75 → 190; 76 → 191; 82 → 222 |
| Yue Ying | W123 | stock W159_SoldierBowgun0, stand-in | 5 | −6…51 | 9 bolt rows → 287 (count 8 via efffix) |

**For the in-game test:**
- the converted G1Ms (Cao Pi, Taishi Ci, Ma Chao);
- the substituted bullet effects, especially Yue Ying's bolts with effect 287, and the efffix override that raises its count;
- Ling Tong's ±44 PS2 box on a ~220-long stand-in staff;
- whether stand-in g1t files of a different size (43,724 B against 87,420 B) load through the loose-file path.

## Residual risks (not settled statically)

- **Heap budget [low–med].**
  - The ports are 5.0–6.0 MB each, where the stock clone files were 51 KB. Stock ships files up to 9.1 MB (Dong Zhuo) and 6.5 MB (Sima Yi), so one port is within bounds.
  - Several ports in one battle were not measured, and where the motion-file buffer itself is allocated was not traced. One path shows the failure mode: when the heap is short, `FUN_0050a8d0` leaves the sec0/sec1 copy buffers null, and the `memcpy` in `FUN_0050af60` would then crash. That path runs at manager set-up, not per file.
  - Test a battle with two or three ported officers at once, for example Wu with Taishi Ci and Ling Tong.
- **Variable-id bullet spawns** in the exe (`FUN_004e7920` with a loop index, and others) and stage or gimmick data could reference rows the ports changed. No motion file does.
- The PS2 per-officer effects (302–307) stay missing. The bullet effects are substituted with PC effects in the kits (weapons_hits_effects.md §8). Hits work either way.

## Reproduce

```
python -I tools/moveset/preflight.py all
python -I tools/moveset/build_kits.py
python -I tools/moveset/preflight.py kits
```
