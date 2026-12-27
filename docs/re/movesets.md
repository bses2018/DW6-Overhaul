# Movesets: how DW6 PC binds a character to a moveset

This was found by static analysis of `DW6_WIN.exe` (the Ghidra decompilation at `extracted/re/DW6_WIN.exe.decomp.c`) and of the extracted data under `extracted/pc/`. Nothing here has been tested in game yet. Function names are Ghidra's `FUN_<va>` names. Confidence is marked **[high]**, **[med]** or **[low]**.

Helper scripts are in `tools/re/` (all standard library; run with `python -I`):

| Script | What it does |
|---|---|
| `motion_bin.py <motion dir> [compare]` | Lists the section sizes of every motion `.bin`/`.bin2`. With `compare`, it ranks the sec0/sec1 similarity of each file against the parent sets. |
| `motion_cmp.py <motion dir> .bin` | Finds the best-matching set for each clone's action and attack tables. |
| `ptndata.py PtnData.bin` | Decodes the shared-animation ("pattern") table. |
| `unittype.py unittype.bin [a b]` | Dumps the unit-type (character) table. |
| `g1a_bones.py <motion.bin> [model.g1m ...]` | Compares the maximum G1A bone id with each model's joint-index count. |
| `pe_read.py <exe> <va> <len> [x\|b\|h\|i\|s]` | Reads bytes at a VA and prints the file offset. |
| `decomp_stats.py <decomp.c> [lo hi needle]` | Ranks functions by `case` count, filtered by a substring. |

## Verdict

**Movesets are data-driven.** A clone can get a moveset of its own without changing the exe, with a few exceptions. The exceptions are hard-coded special cases tied to particular motion-set ids or weapon families, and none of them touches Zhang He, Cao Pi, Taishi Ci, Ling Tong or Ma Chao. Yue Ying (40) is affected: see the hard-coded list below.

- **[high] Generic state machine.** The player and officer state machine is ordinary C++, keyed on a fixed slot layout that every moveset shares. The large switches in `FUN_00516200` and `FUN_0051aac0` switch on the current action slot, not on the character.
- **[high] Per-moveset data.** Everything that differs between movesets is data inside that moveset's motion file:
  - which animation plays in each slot;
  - state flags;
  - the follow-up action when an animation ends;
  - timed sound and effect cues;
  - the attack records;
  - **the combo graph**: each attack names its parent attack and the combo levels at which it is allowed, and `FUN_00512e40` searches for it.
- **[high] How a clone gets its moveset.** It is neither a weapon-type enum nor a pointer to another character's file:
  1. Each character id 0–40 has its own motion file holding its own action and attack tables. For a clone this is the 51,280-byte file.
  2. A **per-motion-set row in `PtnData.bin`** says which shared animation variant (in `PtnMotion0N.bin`) to use for slots that the character's own file leaves empty.
- **[high] The spear clones.** Ma Chao, Zhang He, Taishi Ci and Sun Ce use PtnMotion variant index 5. That variant is labelled with set id 28 (Sun Ce). Its attack animations have the same durations as `43General_Spear.bin` in 21 of 21 slots and match `10Chouun.bin` in 0. Their group-11 variant is label 43 (General_Spear). They are the **generic-officer spear moveset**, not Zhao Yun's.

## 1. The character table: `common/unittype.bin`

| | |
|---|---|
| File | `common/unittype.bin`, archive id 9. 33,624 B = **467 records × 0x48** (18 × s32). |
| Loader | `FUN_00423f10` copies the records field by field into **VA 0x76AC28**. Some fields get a default when the file value is -1. |
| Accessor | `FUN_00423e90` returns `&0x76AC28[ESI * 0x48]`. It is built with `_eh_vector_constructor_iterator_(..., 0x48, 0x1d3, ...)`. |
| Record index | The unit-type id. 0–40 are the playable characters, 41–331 the generic officers (`0x29 + 0x123`), and the rest soldiers, horses, animals and siege units. |

Record layout (offsets within one record; the file and memory layouts are the same):

| Off | Field | Default if -1 | Meaning | Evidence | Conf |
|---|---|---|---|---|---|
| +0x00 | f0 | – | unit id; the same as the index for the named characters | dump | high |
| +0x04 | f1 | – | unknown, 0–3 | – | – |
| +0x08 | f2 | 0x36 | unknown. It equals the model id for officers; soldiers have 47–50. | loader | low |
| +0x0C | f3 | – | **model id**. Archive id = `0x3A6 + id` (`action/unit/model/P##/N##/G##...g1m`) | `FUN_004eed40`, `FUN_004fd8b0`, `FUN_004ef0b0` | high |
| +0x10 | f4 | – | **motion set id**. Archive ids: `.bin` = `0x4A7 + id`, `.bin2` = `0x4E8 + id` | `FUN_0042aca0` (battle preload list), `FUN_004fd8b0` → `FUN_004fdc20` (actor+0x15C), `FUN_004eed40` (.bin2) | high |
| +0x14 | f5 | 0x3A | **weapon family**. `WeaponData.bin` row = `f5*3 + variant` | `FUN_0042ae50` (`uVar4 + f5*3`, `< 0xae`) | high |
| +0x18–+0x30 | f6–f12 | – | stats. Officers have 240–300 / 100–160 / 70–100. | dump | med |
| +0x34 | f13 | – | unknown (compared with 0x11/0x12 near line 207024) | – | low |
| +0x38 | f14 | – | unknown (`FUN_00477dd0` checks `== 0x1b` with slot 0x1A3) | – | low |
| +0x3C | f15 | 0x0D | unknown | loader | – |
| +0x40 | f16 | 0x0D | horse type. `< 0xD` indexes a 13 × 0xE table at 0x774EF0 (`FUN_00423550`); `FUN_004eeab0` uses it to preload a horse | `FUN_004eeab0` | med |
| +0x44 | f17 | 3 | unknown | loader | – |

- **Voice:** no voice field was found in this table. Voice binding was not traced (**unknown**).
- **Textures:** chosen by `FUN_004ef840`, as `0x3EE + index`, with two textures per model (`_A`/`_B`).

Playable records 0–40 all have `f2 = f3 = f4 = f5 = id`. The one exception is **39 Xiao Qiao: f4 = 47** (`47General_Fan`). So the motion set does not have to equal the character id: one moveset can be shared through the data.

### Other per-character state

- **Player slot:** `DAT_0075c434 + i*0xF8`. The slot count is at `+0x1F0`. `+0x8C` = character (unit) id; `+0x88` → save record.
- **Save record:** `FUN_0060e550() + 0xB58 + char*0xA8`, with **41** records. `+0xA0` = equipped weapon index 0–7; `+0x08 + k*0x10` = weapon k's **WeaponData row**. The player's weapon model therefore comes from the save, not from unittype f5 (`FUN_004eeab0`, `FUN_004fdcb0`).
- **Actor:**

  | Offset | Holds |
  |---|---|
  | `+0x0C` (byte) | motion set id |
  | `+0x15C` | → CUnitMotionData |
  | `+0x58` (s16) | current action slot |
  | `+0x44` | current G1A |
  | `+0x1E9`/`+0x1EA` | weapon rows |
  | `+0x264[2]` | weapon objects |

### Weapons: `action/weapon/model/WeaponData.bin`

- 2,784 B = **174 rows × 16 B** (archive id `0x603`, loaded to resource manager `+0x98` by `FUN_004ef5d0`). `WeaponModelData.bin` (0x604, resource manager `+0x9C`, 6,176 B) was not opened; it may hold weapon collision or attachment data.
- Row = `family*3 + variant`. Family equals the character id for 0–40. Ryuubi has two hands, so the model ids are not `3*id`.
- Row layout:

  | Byte | Meaning |
  |---|---|
  | [0] | model id for weapon object 1 (0xFF = none) |
  | [1] | model id for weapon object 0, the main weapon (`FUN_004fde20` reads `row + (i == 0)`). Single-weapon rows are `FF xx` |
  | [2] | class (1/3/4/5); consumer not found |
  | [3] | 0x3C/0x46/0x32 per variant; consumer not found |

- Model id → archive id: `0x51C + id` for ids below 0x36, otherwise `FUN_004ef760`. Textures are `0x585 + id` (`FUN_004ef2c0`/`FUN_004ef360`, applied by `FUN_004fde20`). **[high]** for bytes 0/1.

### Resource-manager archive ids (all in `FUN_004ef0b0` … `FUN_004ef6d0`)

| Data | Archive id |
|---|---|
| model g1m | `0x3A6 + model` |
| model g1t | `0x3EE + tex` |
| motion `.bin` | `0x4A7 + set` |
| `.bin2` | `0x4E8 + set`, except set 47 → `0x50F` |
| `PtnData` | `0x511` |
| `PtnMotion` | `0x512 + n` |
| weapon g1m | `0x51C + w` |
| weapon g1t | `0x585 + w` |
| WeaponData | `0x603` |
| WeaponModelData | `0x604` |
| BulletData | `0x61D` |

## 2. How a clone gets its moveset

How a motion set is loaded and linked:

1. **Preload.** `FUN_004f0210` → `FUN_0042aca0` collects f4 of every unit in the battle (filtered `< 0x41`, at most 0x1E sets), then calls `FUN_004ef1c0(set)` for each, plus set 0x38 (Horse). `FUN_004eeab0` also loads `.bin` by the **player-slot character id** (`+0x8C`).
2. **Parse.** The CUnitMotionData create function is **`FUN_0050af60`** (manager `CResourceMgr<CUnitMotionData>` at resource manager `+0x28`, with 0x22 = 34 entries of 0x24 B). It:
   - copies sec0 (0x8000) to `+0x14` and sec1 (0x3000) to `+0x18`;
   - registers every non-empty sec2 G1A in the per-slot animation bank;
   - builds two more banks from sec3 and sec4 (`+0x1C`, `+0x20`).
   - **Player-only slots:** for sets `<= 0x28` that are not a current player's character id (the player ids sit at manager `+0x1D`/`+0x1E`, written by `FUN_004f02b0` from player slot `+0x8C`), animation slots **0x0E–0x11 and 0x3C–0x3F are skipped**.
3. **Link.** `FUN_0050a960` walks all 512 sec0 entries and turns `+0x08` (animation slot) into a G1A pointer:
   1. It tries the set's own bank first.
   2. If the slot is empty, it tries **`FUN_0050a700` = the PtnMotion fallback** for this set id.
   3. If that also fails, it uses entry 0's animation (idle).

   It also writes the set id into entry `+0x3C`, and resolves `+0x14`/`+0x18` against the sec3/sec4 banks.
4. **Bind.** `FUN_004fdc20` sets actor `+0x0C` = set id and actor `+0x15C` = the CUnitMotionData for **unittype f4**.

### `PtnData.bin` (archive id 0x511, parsed by `FUN_00509c30`; lookups in `FUN_00509ff0`, `FUN_0050a160`, `FUN_0050a1e0`, `FUN_0050a230`, `FUN_0050a0d0`)

The file is a 5-section container.

| Section | Content |
|---|---|
| s0 | `u8 groups=12, slots_per_group=56, variants=9, sets=0x41` |
| s1 | per group: the list of animation slots it covers (u16, 0x1FF = end) |
| s2 | per group: the variant labels (u8 set ids) |
| s3 | **65 rows × 16 B**, one row per motion set: the variant index chosen for each group (0xFF = none) |
| s4 | which PtnMotion file holds which groups |

Decoded with `tools/re/ptndata.py`:

| Group | Slots | Variant labels (= set ids) | File |
|---|---|---|---|
| 0–3 | 29–36, 42–46/91–95, 256–319, 116–117 | 7 / 8 / 12 (female, male, large body) | PtnMotion00/01 |
| 4 | 0–28, 47, 50–53 | 7, 15, 17, 18, 24, 28, 41, 46 | PtnMotion02 |
| 5 | 54–98 (subset) | same | PtnMotion03 |
| 6 | 99–166 (subset) | same | PtnMotion04 |
| 7 | 320–341 (normal/charge attacks) | same | PtnMotion05 |
| 8 | 343–381 (subset) | same | PtnMotion06 |
| 9 | 382–485 (subset) | same | PtnMotion07 |
| 10 | 60–63 | 15, 17, 18, 22, 24, 28 | PtnMotion08 |
| 11 | 126–128 | 7, 15, 41–46 | PtnMotion08 |

- **Variant labels are motion-set ids.** Variant 6 (label 41) is byte-identical to `41General_Sword.bin`'s own animations.
- **Variant 5 (label 28).** Durations match `43General_Spear` in 21 of 21 attack slots; the bytes differ (re-encoded).
- **Variants 3 (label 18) and 4 (label 24)** match `42General_Katana` and `44General_Halberd` by duration in the same way.

Rows for the targets (groups 0–11):

| Set | Character | Row | Family |
|---|---|---|---|
| 20 | Choukou | `1 1 1 1 5 5 5 5 5 5 5 4` | spear (label 28) |
| 23 | Taishiji | `2 2 2 2 5 5 5 5 5 5 5 4` | spear (label 28); body variant 2 (label 12, large) |
| 30 | Bachou | `1 1 1 1 5 5 5 5 5 5 5 4` | spear (label 28) |
| 22 | Souhi | `1 1 1 1 6 6 6 6 6 6 3 2` | General_Sword (41) |
| 27 | Ryoutou | `1 1 1 1 4 4 4 4 4 4 4 5` | halberd (label 24) |
| 40 | Getsuei | `0 0 0 0 0 0 0 0 0 0 - 0` | Sun Shang Xiang's set (7) |

- The unique sets 0–16 have `-` for groups 4–11, except 7 and 15, whose own animations live in PtnMotion.
- The other clone families:

  | Family (label) | Members |
  |---|---|
  | 17 heavy club | Kyocho, Kougai, Gien |
  | 18 katana | Kakouen, Shuutai, Kouchuu |
  | 24 halberd | Jokou, Soujin, Ryomou, Ryoutou, Kanpei |
  | 41 sword | Souhi, Sonken2, Enshou |
  | 46 staff | Houtou, Choukaku |
  | 15 Chousen | Shinki |
  | 7 Sonshoukou | Getsuei |

## 3. Motion file format (`action/unit/motion/*.bin`, `.bin2`, `PtnMotion*.bin`)

**Container [high]:**

```
u32 count
u32 size[count]
pad the header to ((count + 4) & ~3) * 4 bytes   // the loader computes exactly this
sections back to back
```

Every motion `.bin`/`.bin2` has 5 sections:

| # | Size | Content |
|---|---|---|
| sec0 | 0x8000 | **action table**: 512 × 0x40, one per action slot |
| sec1 | 0x3000 | **attack table**: 192 × 0x40, for slots 0x140–0x1FF (`(slot-0x140)*0x40`) |
| sec2 | ≥ 0x810 | **animation bank**: a nested container with count 0x200. Entry *i* = the G1A for slot *i* (`_A1G` / `0042`); size 0 = none |
| sec3 | ≥ 0x810 | weapon-object animation bank A (512 slots), for flexible weapons. Sun Shang Xiang and Yue Ying use sec4; Diao Chan and Zhen Ji use sec3; Dian Wei uses sec4; Sima Yi uses both |
| sec4 | ≥ 0x810 | weapon-object animation bank B |

**sec0 action entry (0x40) [med].** Readers: `FUN_004e1d80` (SetAction; slot in EAX, stored at actor `+0x58`), `FUN_0050fdf0`, `FUN_004e2330`, `FUN_00510730` and others.

| Off | Type | Meaning |
|---|---|---|
| +0x00 | u32 | state flags (bits 0, 18, 21 and 22 are tested by the state code) |
| +0x04 | u32 | more flags (bits 4, 18, 19 and 23) |
| +0x08 | u32 | animation slot (0x1FF = none). Replaced at run time by the G1A pointer; the duration is read at `+0xC → +0x10` |
| +0x0C | u16 | next action slot when the animation ends (0 = idle; 0x44 is special-cased) |
| +0x0E | u16 | probably blend frames |
| +0x14 / +0x18 | u32 | weapon-object A/B animation slot (0x1FF = none), passed to the weapon objects by `FUN_004e2330` |
| +0x24 | 4 × (u16 id, u16 frame) | timed cues: when the animation time passes `frame`, `FUN_00574be0(id)` runs (sound or effect). 0xFF = unused |
| +0x3C | u32 | run time only: the owning set id, written by `FUN_0050a960` |

**sec1 attack entry (0x40) [med]**, for slot `0x140 + i`:

| Off | Type | Meaning |
|---|---|---|
| +0x00 | u32 | flags. `FUN_00512e40` tests it against `1 << CL`. All three callers (0x510C9C, 0x511240, 0x511334) set CL from actor `+0x11D`, or 3 in one state. So the low bits are a **combo-level gate**: N1 = 0x1F, N5 = 0x1E, N8 = 0x1C, finishers 0x11–0x17. This is probably DW6's Renbu level. Charge entries carry 0x40 plus one level bit. Bits 4, 5, 6, 0xD and 0x1B are also tested in the action code |
| +0x03 | u8 | flag (bit 0) |
| +0x08 | u16 | **parent slot**: this attack follows that action (0x1FF = a root attack started directly from input) |
| +0x0B | u8 | used together with the next-attack search (`FUN_00510b50`) |
| +0x2F / +0x30 | u8 | timed event: type < 0x13, frame. Fired by `FUN_0050fdf0` → `FUN_005762a0` |

The rest of the bytes are unlabelled attack parameters.

Example from `04Sousou.bin` (Cao Cao):

- The normal chain is 0x140 → 0x141 → … → 0x14A, each entry naming the previous one as parent.
- 0x14E, 0x14F and 0x150 have parents 0x143, 0x146 and 0x14A: CORRECTED: these are not charge branches. They are the links of Renbu rank 1, 2 and 3 back to 0x140 (import_orochi.md section 2). Triangle after any square hit goes to 0x153.
- 0x154–0x15B form a separate tree.

**Hit volumes were not located.** No reader that turns sec1 bytes into collision shapes was identified. Leads: the weapon-family dispatcher `FUN_0058b340`, its default path `FUN_0058b520` (which builds geometry from floats), and `WeaponModelData.bin`.

**`.bin2` [high]:**

- It has the same 5 sections. sec0 and sec1 are identical defaults in every file, and the animation bank holds **only slot 0 (idle)**.
- It is loaded by `FUN_004eed40` (model + `.bin2` + weapon) through `FUN_004ffcd0`/`FUN_005003e0`, which `FUN_005a84e0` triggers from the **character-select routine** (`CCharaSelRoutine`). It is the 3D preview on the select screen.
- The camp and the select screen's model view both play it. For the six PS2 characters the overhaul's `.bin2` carries the battle file's idle (sec2 slot 0) with the stock tables, so the preview stands in the PS2 stance that goes with the PS2 weapon (`tools/moveset/build_kits.py`, `bin2_with_idle`). Until 2026-12-22 it kept the stock idle: Ling Tong held a halberd stance with the nunchaku floating beside him.
- The `.bin2` id is f4. The id table has no entry for sets 41–46; set 47 is remapped to archive 1295, which is named `47General_Fan.bin2` and also sits at slot 39.

**51,280-byte clone `.bin` [high]:**

- 51,280 = 0x20 header + 0x8000 + 0x3000 + 3 × 0x810, i.e. empty animation banks. It holds only the clone's **own action and attack tables**.
- These tables are close to its family's tables but not identical. For example, Bachou vs Taishiji: 10 sec0 entries and 43 sec1 entries differ. The differences are in musou/special slots 345–347, 422–424 and 452, and in attack parameters.
- **Merge:** none at file level. The animation slots are filled per slot at link time from PtnMotion, using the clone's PtnData row (`FUN_0050a960` → `FUN_0050a700`).
- `45General_Heavy` and `46General_Staff` are also 51,280 B: their animations exist only as PtnMotion variants 17/46.

**`PtnMotion0N.bin` [high]:**

- A container with one section per (group, variant).
- Each section is a bank with one G1A per slot in that group's slot list, as counted: 34 / 33 / 45 / 22 / 26 / 56 slots for PtnMotion02–07.
- They are loaded on demand, one file cached at a time (`FUN_0050a5a0`, archive id `0x512 + file`).
- `PtnMotion09` (16 B) is empty.

**`BulletData.bin` (0x61D, 24,576 B = 256 × 0x60) [med]:** loaded to resource manager `+0xA0` (`FUN_004ef6d0`). Each record is a block shaped like a sec1 attack record (0x40) plus 0x20 extra bytes, so it probably holds projectile attack parameters.

## 4. Where the attack logic lives

**Generic C++ over a fixed slot layout, driven by per-moveset data [high].**

- **Classes:** `CActHuman`, `CUpdateHumanActionNormal`, `CUpdateActionAttack` and `CUpdateFireArmsActionNormal`. RTTI has **no per-weapon or per-character classes**.
- **Input to attack:** `FUN_005108f0`, `FUN_00511b40` and `FUN_00511ba0` test button bits (`FUN_00413c40(0x2000/0x1000/0x800/0x200000)`). They start fixed slots: 0x140 = first normal, 0x15D, 0x160, 0x181, 0x194, 0x19A …
- **Combo continuation:** `FUN_00512e40(slot)` scans sec1, starting at 0x140, for the entry whose `+0x08` parent equals the current slot and whose `+0x00` has bit `1 << level` set. The level comes from actor `+0x11D` (probably Renbu). The button (normal vs charge) is chosen by which input path calls it. **Combo length per level and the charge branches are data** [high for the parent link, med for what the level means].
- **Per-slot behaviour:** `FUN_00516200` is a 72-case switch on actor `+0x58` (movement, guard, jump and similar). Its cases are slot numbers that every moveset shares.
- **Class split by motion-set id:** `FUN_00510730` sends sets 0x30–0x35 and 0x3B (soldiers, horseman) to a different routine. Sets 0x34–0x37 (bow, crossbow, flag, engineer) are checked in `FUN_004e3d80` and `FUN_0051c240`.

**Hard-coded per-character exceptions.** These are every `actor+0x0C == const` test found, and every constant compared with `weapon_row/3` in the 15 functions that compute it (the whole function bodies were scanned). The motion-set search was a regex over the decompilation, so a test written another way could be missed [med].

| Key | Values | Sites | What it does |
|---|---|---|---|
| motion set (actor+0xC) | **7, 40** | `FUN_0051f9e0` (VA 0x51F9E3 `cmp al,7`; **0x51F9F4 `cmp al,0x28`**), slots 0x140–0x14D | special handling of normal attacks (Sun Shang Xiang / Yue Ying ranged normals) |
| motion set | 5 | `FUN_00413fc0`, slots 0x165–0x167 | Zhou Yu special |
| weapon family (row/3) | 7, **40** (with variant 2) | `FUN_0051e240` (VA 0x51E2A7 / **0x51E2AC**) | weapon-variant bonus |
| weapon family | 1, 2, 13, 15, 16, 38, 39 | `FUN_0051fdd0`, `FUN_00520120` (adds 39), `FUN_0058b340` (switch: 1, 2, 13, 15, 38, 16; default `FUN_0058b520`) | weapon-type specific attack/collision setup (Dian Wei, Sima Yi, Zhuge Liang, Diao Chan, Lu Bu, Zhen Ji, Xiao Qiao) |
| weapon family | 2, 15, 38 | `FUN_004e2330`, `FUN_004e4110`, `FUN_004e42d0`, `FUN_00506a40` | flexible-weapon object animation |
| weapon family | 1, 5, 16 | `FUN_0051c4e0`, `FUN_0051d2e0`; 1 also in `FUN_00506a40` | special hit geometry |
| weapon family | 5, 39 | `FUN_0058b520` | Zhou Yu, Xiao Qiao |
| weapon family | 2 | `FUN_00507990` | Sima Yi |
| weapon family | 0x36 | `FUN_004e9c10`, `FUN_00507e50` | non-officer |
| weapon variant (row%3) | 0, 1 | `FUN_004e42d0`, `FUN_004e1d80` | generic, not per-character |

- **Targets with no hard-coding:** none of the keys above is 20, 22, 23, 27 or 30. The full family set is {1, 2, 5, 7, 13, 15, 16, 38, 39, 40, 0x36}.
- **Yue Ying (40) is hard-coded twice:** at 0x51F9F4 and 0x51E2AC. A non-ranged moveset for her probably needs both immediate bytes changed to a value the compare can never match, such as `0xFF`. This is untested.

  | Instruction | VA | File offset of the immediate | Change |
  |---|---|---|---|
  | `3C 28` (`cmp al,0x28`) | 0x51F9F4 | 0x11F9F5 | `28` → `FF` |
  | `83 F8 28` (`cmp eax,0x28`) | 0x51E2AC | 0x11E2AE | `28` → `FF` |

**How to add a new moveset (for example, a PS2 port onto clone slot N):**

1. Put the G1A animations into `NN<name>.bin` sec2. The weapon-object banks go in sec3 or sec4 if needed. The file then looks like a unique set.
2. Write sec0 (animation slot, next action, flags, sound/effect cues) and sec1 (attack records, parent slot, level gate), using the unique sets as templates.
3. In `PtnData.bin`, set row N for groups 4–11 to `0xFF`, so empty slots do not pull clone-family animations. Keep groups 0–3 for shared locomotion if wanted.
4. Optionally change the `WeaponData.bin` rows `N*3..N*3+2` and the `W###` models.

No exe change is needed, except for set 40's hard-coded checks. **The hard part is the conversion itself** (the PS2 animation format, retargeting, and authoring sec0/sec1); the engine already supports it. The G1A bone ids must fit the target model: `04Sousou` uses bone ids up to 127, and N30 has 128 joint-index entries.

## 5. Cheapest proof experiment: Ma Chao (30) with Cao Cao's moveset (04)

### Recommended: data only, through loose overrides

The character id and set id stay at 30, so the player-only animation slots still load. The files go into `DW6 PC\mods\<archive path>`.

1. `mods\action\unit\motion\30Bachou.bin` = **a byte copy of `extracted/pc/action/unit/motion/04Sousou.bin`** (3,985,104 B).
   - `loose_files.cpp` handles the larger size: it rewrites the entry to the loose size, with zsize 0, appended after the BIN.
   - The animations should fit the model [med]: `04Sousou` has max bone id 127 and `N30_Bachou.g1m` has 128 joint-index entries (`g1a_bones.py`; the G1A field at +0x32 is inferred). The game already ships the same pairing: `41General_Sword` (max 127) on `N22_Souhi` (128), and Ma Chao's own PtnMotion variant 5 (max 127) on N30.
2. `mods\action\unit\motion\PtnData.bin` = a copy of `PtnData.bin` with **file offset 0x810–0x81B** (row 30) changed:
   - from `01 01 01 01 05 05 05 05 05 05 05 04`
   - to `01 01 01 01 FF FF FF FF FF FF FF FF`, which is row 4 at offset 0x670.

   Without this step, slots that Cao Cao lacks would take spear animations instead of idle.
3. Optional:
   - Show Cao Cao's preview on the select screen: `mods\action\unit\motion\30Bachou.bin2` = a copy of `04Sousou.bin2`.
   - Change the weapon to Cao Cao's sword: `mods\action\weapon\model\WeaponData.bin` with rows 90–92 (offsets **0x5A0, 0x5B0, 0x5C0**) changed:

     | | Offset 0x5A0 | Offset 0x5B0 | Offset 0x5C0 |
     |---|---|---|---|
     | Original | `FF 5D 04 3C` | `FF 5D 04 46` | `FF 5D 04 32` |
     | New (rows 12–14) | `FF 0C 01 3C` | `FF 0D 01 46` | `FF 0E 01 32` |

     This also changes byte [2] (class), whose consumer is unknown. Without it, Ma Chao swings his spear (W093) through sword animations. That is cosmetic, but the hit reach may look off.
4. **Keep:** the model (N30, unittype f3), the unittype record and the save data.

**Effect:** every Ma Chao, player or NPC, uses Cao Cao's action and attack tables, combo graph and animations.

**Risk:** the battle heap now holds one more 4 MB motion set, the same as one more unique officer in the battle.

### Alternative: one dword in `unittype.bin`

`mods\common\unittype.bin`, **file offset 0x880** (record 30 = 0x870, +0x10 = f4): `1E 00 00 00` → `04 00 00 00`.

- **Caveat:** set 4 is not the player's character id (30), so `FUN_0050af60` skips Cao Cao's animation slots 0x0E–0x11 and 0x3C–0x3F (player-only animations; 0x3C–0x3F are the victory and defeat poses, section 7). They fall back to idle, unless Cao Cao is also a player.
- It also switches the select-screen `.bin2` to 04.

No exe patch is needed for either option. The table that matters is in data: the exe has no hard-coded character-to-moveset table.

## 6. How many slots, and what is fixed in code

| Count | Value | Where |
|---|---|---|
| Playable characters | **41** (0x29) | ~280 `< 0x29` / `0x28 <` tests, e.g. `FUN_004eed40`, `FUN_005a84e0` (`if (0x28 < id) id = 0`), `FUN_0042ae50`, `FUN_004fd8b0`, `FUN_004757d0`. Save: 41 × 0xA8 records at +0xB58 (`FUN_0060e5d0` loops 0x29). UI: `ui/chara/chara00–40`. Model manager capacity 0x29 (`FUN_004ee840`). Officer range test `id < 0x29 \|\| id-0x29 < 0x123`. |
| Motion sets | **65** (0x41) | `FUN_00509c30` row loop `local_8 = 0x41`; `FUN_0042aca0` `< 0x41`; archive ids `0x4A7 + set` (65 consecutive), `.bin2` `0x4E8 + set` with the hard-coded 47 → 0x50F. |
| Motion sets loaded per battle | 0x1E list / 0x22 manager | `FUN_0042aca0`, `FUN_0050ab00` |
| Unit types | **467** (0x1D3) | `FUN_00423e90` |
| Weapon rows | **174** (0xAE) | `FUN_004fde20`, `FUN_0042ae50` |
| Weapon model ids | 0xC3; ids below 0x36 map directly | `FUN_004ef2c0`, `FUN_004ee840` |
| Action / attack slots | 512 / 192 | fixed by the format and `FUN_0050a960` (`< 0x8000`) |

**Adding a 42nd playable character** would need exe patches in many places and a new save layout. **Giving the existing slots 20, 22, 23, 27, 30 and 40 their own movesets needs none**, apart from Yue Ying's set-40 checks.

## 7. Victory and defeat cameras (`camera/wlview.bin`)

Static analysis, 2026-12-14. Nothing here has been run in game. Tool: `tools/moveset/victory_camera.py` (`build`, `check`).

**Symptom (user, in game).** On the stage-clear screen the six ported characters (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying) do their victory pose, but the camera does not follow it. Stock characters are framed correctly.

### 7.1 How the stage-clear scene is built [high]

1. **Result type.** Each scenario ends its victory event with `A160(0)`. A follow-up event (`C0(victory event fired)` and `C330`) runs `A170(2)`; the defeat event runs `A170(3)`. A170 is the action handler `0x53DDB0`, which keeps the minimum of the old and new values in the battle descriptor `FUN_00528700()+0x28` (default 5). All 46 PC scenarios with a victory event use exactly this pair (`tools/scenario/scnfmt.py`).
2. **Pose.** `FUN_004e8c70` runs for each player, and is called from 0x40AF4B and 0x40B073. It plays action slot **0x3C** for type 2 and **0x3E** for type 3 (the other branches depend on `[0x75C4C8]` and descriptor bit 14). Sec0 chains 0x3C → 0x3D (loop) and 0x3E → 0x3F (loop). The player is then moved to the nearest of the map's 8 `action/location/WinCameraNN.bin` points (`FUN_004ee2f0`). So WinCamera is only a **position per map**; it is not the camera.
3. **Camera.** `FUN_00422f20` sets the per-player view slot (`[0x75C424]+0x2E0+0x38*i`) mode from the same type: 2 → **mode 0**, 3 → **mode 1**. Types 0 and 1 (two-player results) give one player mode 2, `FUN_004212e0`, which chases bone 1 and uses no data.
   - Modes 0 and 1 play a **camera G1A**: `FUN_00420d60` samples it with `FUN_006666e0` (track type 0x66, 9 curves: eye xyz, target xyz, roll, fov, a constant 1.0). The result goes through the player's stored position and rotation.
   - The G1A comes from `FUN_00420bd0` → **`FUN_00422cf0`**. It returns entry `2*cam + mode` of `camera/wlview.bin`: archive 0x15, loaded once at start-up by `FUN_004026a0(0x15)` into `[[0x75C424]+0x2D0]`. The file is a container: u32 count, then {offset, size} pairs.
   - `cam` comes from a **48-dword table that `FUN_00422cf0` builds on the stack** (VA 0x422D48–0x422EC4), indexed by the player actor's motion set (actor `+0x0C`). Out-of-range sets and values above 0x1B give camera 0.

Stock table (motion set → camera):

| Sets | Camera |
|---|---|
| 0–16 | 0–16 (own) |
| 33, 34, 35, 37, 38, 40, 47 | 17, 18, 19, 20, 15, 21, 27 |
| 22, 29, 36, 41 | 22 (sword clones) |
| 18, 26, 31, 42 | 23 (katana) |
| **20, 23**, 28, **30**, 43 | 24 (spear) |
| 19, 21, 24, **27**, 44 | 25 (halberd) |
| 17, 25, 32, 45 | 26 (heavy) |
| 39, 46 | -1 → 0 |

### 7.2 Root cause [high]

**The ported sets still point at their clone family's camera, but they now play the PS2 victory pose.** That camera was authored for a different pose.

- **The PS2 has one camera per character.** LINKDATA 1353 + 41·mode + char holds 82 records, the camera tracks in the PS2 animation format (tag 0x51, bone 0, channels 9–16).
- For every stock character, the PS2 camera is the PC camera under one fixed map: PC curves 0–5 = (−ch9, −ch10, +ch11, −ch12, −ch13, +ch14), curve 6 = ch16 (roll), curve 7 = ch15 (fov).
  - **36 of the 56 stock entries agree within 1.1 units / 0.03 rad at every frame.** The other 20 were re-authored on PC (`victory_camera.py check`).
  - The clone families share byte-identical PS2 cameras, as on PC.
- The six PS2 movesets (and Sun Ce, 28) have cameras of their own on the PS2. Their lengths match the converted poses (frames, slot 0x3C / 0x3E against mode 0 / 1):

  | Set | Port pose | PS2 camera | Stock camera used on PC |
  |---|---|---|---|
  | 20 Zhang He | 279 / 399 | 270 / 400 | 24: 330 / 600 |
  | 22 Cao Pi | 269 / 478 | 270 / 717 | 22: 251 / 480 |
  | 23 Taishi Ci | 299 / 334 | 330 / 700 | 24: 330 / 600 |
  | 27 Ling Tong | 434 / 510 | 435 / 511 | 25: 300 / 600 |
  | 30 Ma Chao | 299 / 399 | 310 / 700 | 24: 330 / 600 |
  | 40 Yue Ying | 299 / 309 | 300 / 783 | 21: 300 / 783 (re-authored on PC for the stock pose, 389 frames) |

- **The poses travel; the stock cameras do not.**
  - Zhang He's PS2 victory pose carries the hips from z = 0 to z ≈ 476 over 270 frames. The PS2 camera's target follows: z 20 → 470. The spear camera's target stays at z ≈ 64–77, so he walks out of the shot.
  - Ma Chao: hips to z ≈ 286, PS2 target 272, spear camera 77.
  - Ling Tong: hips to z ≈ 160, PS2 target z ≈ 174; the halberd camera aims at x ≈ −120, z ≈ 175 for the first 180 frames.
- **Tracking check** (`victory_camera.py`-style sampling: horizontal distance between the pose's bone 1 (hips) and the camera target, every 10 frames, in units; stock controls use their own camera):

  | Set, stage clear (0x3C, mode 0) | PS2 camera mean / max | Stock clone camera mean / max |
  |---|---|---|
  | 20 Zhang He | 19 / 35 | 201 / 404 |
  | 22 Cao Pi | 33 / 50 | 79 / 147 |
  | 23 Taishi Ci | 37 / 61 | 61 / 133 |
  | 27 Ling Tong | 39 / 90 | 138 / 213 |
  | 30 Ma Chao | 25 / 43 | 100 / 304 |
  | 40 Yue Ying | 27 / 45 | 77 / 133 |
  | stock 04 / 08 / 10, own camera | 21 / 30, 15 / 36, 39 / 92 | – |

  The defeat poses (0x3E) hardly move (except Zhang He's, hips z ≈ 261). Both cameras keep them in the 13–46 mean range there, except the stock spear camera on Zhang He (161 / 233).
- The motion data is not at fault. Every port has its own sec2 G1A in 0x3C–0x3F, with the stock sec0 chain (0x3C → 0x3D → 0x3D, blend 0). Sets 20–40 are the player's character ids, so the player-only skip in `FUN_0050af60` does not apply.

### 7.3 Fix

**Data.** `victory_camera.py build` writes `extracted/port/camera/wlview.bin` (99,796 B, md5 `783818ea9463fa2864af1e36441149cb`).
- Entries 0–55 are the stock bytes.
- Entries 56–67 are cameras **28–33**, the PS2 cameras of sets 20, 22, 23, 27, 30 and 40 (modes 0 and 1). They are converted segment for segment, not resampled:
  - the PS2 cubic (end, a, b, c, d) becomes the G1A key (a, b, c, d) at time end/60;
  - the duration is nframes/60;
  - the header is `+0x0C` = 1, flags 0x01, one group [(0, 0)];
  - each blob passes the strict `g1a.parse`.
- `build_kits.py` ships it as `mods/camera/wlview.bin`, the same bytes in every kit, and asserts it is current. `preflight.py kits`: OK.

**Code.** `ps2content.cpp` adds the cave **C-WINCAM** at 0x422EC7. It replaces 13 bytes, `7D 09 8B 44 84 0C 83 F8 1B 76 02 33 C0`, returns to 0x422ED4, and is active at `[Content] ps2_content = 3`, or without the PS2 content as soon as there is an added officer (new_characters.md 19).
- It redoes `cmp eax,0x30` and reads the stock entry.
- For sets 20/22/23/27/30/40 (`g_wincam_set`), it uses cameras 28–33, but only when the loaded wlview.bin has both entries. A stock wlview.bin therefore keeps the stock mapping and never reads past the table.
- It logs once per set: `ps2: victory camera for motion set N = wlview camera M (C-WINCAM)`.
- No outside branch enters 0x422EC8–0x422ED3. ECX, EDX and ESI are reloaded after 0x422ED4.

**Not covered.**
- Mode 2 (two-player results) follows bone 1 and needs no data.
- Sun Ce (28) has his own PS2 camera too, but his moveset is not ported.
- Without the DLL, or with `ps2_content` < 3, the ports keep the clone cameras.

## Open questions

- The meaning of unittype f1, f2 and f13–f17, and how voices are bound.
- Who reads WeaponData bytes 2 and 3.
- Where hitboxes come from.
- The full bit meanings of sec0 and sec1.
- What the player-only slots 0x0E–0x11 are. (0x3C–0x3F are the victory and defeat poses: section 7.)
- Whether `39Shoukyou.bin` (loaded by character id, with animations in slots 68 and 85 only) is used by the actor at all; the actor binds f4 = 47.
