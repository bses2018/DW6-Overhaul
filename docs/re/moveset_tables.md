# Moveset tables: PS2 → PC conversion of sec0 (actions) and sec1 (attacks)

This is static analysis only; nothing here has been run in game. It covers the action table (sec0, 512 × 0x40) and the attack table (sec1, 192 × 0x40) of the motion containers. The animation banks (sec2–4) are converted by a separate tool. Background is in [movesets.md](movesets.md) and in sections 4 and 5 of [ps2_anim.md](../formats/ps2_anim.md). Confidence is marked **[high]**, **[med]** or **[low]**.

| Tool (standard library; run with `python -I`) | What it does |
|---|---|
| [tools/moveset/dw6tables.py](../../tools/moveset/dw6tables.py) | Shared readers: container split, PS2 set A/B merge, banks, cue packing. |
| [tools/moveset/ps2_tables_to_pc.py](../../tools/moveset/ps2_tables_to_pc.py) | The converter. `validate [k…]` runs leave-one-out against the real PC tables; `--weight-oracle`, `--ps2-banks` and `--verbose` are options. `port` writes the six new sets plus a report. `convert k out.bin` converts one set. |
| [tools/moveset/build_container.py](../../tools/moveset/build_container.py) | Assembler and disassembler for a PC `NNName.bin`. `roundtrip` proves it on every shipped file. |

Outputs are in `extracted/port/moveset/`:
- `NN_sec01.bin`: sec0 (0x8000) followed by sec1 (0x3000), for NN = 20, 22, 23, 27, 30 and 40.
- `NN_sec01_standin.bin`: the same with the weapon-animation references turned off (`--standin-weapons`).
- `port_report.txt`: every guess and every unmapped item, per character.

## 1. Sources and how they combine [high]

- **Set B (222+k) is the base, and set A (157+k) fills the records that B clears.** This is the merge rule from ps2_anim.md §5.
- **Entries 270–311 and 312–353 hold animation blobs only.** All 84 were checked one by one: each is a 6-section file whose sections are all `0x51` blobs or empty, so they have no sec0/sec1 records. The ranges are confirmed: 269 is set B of set 47, and 354 is PtnData.
- **PC records for slots 60–63 (0x3C–0x3F)** come from PC templates or, for Yue Ying and Ling Tong, from the PS2 records, which exist with animation 0x1FF; see the rules in §3.
- **sec1 is taken from set B, with per-byte exceptions taken from A.** Where A and B differ, a training vote decides per (slot, byte). It picks A for +0x02 bit 0x08 of slots 0x1A4/0x1A5: PC agrees with A in 30 of 31 cases. For the ports the same vote also took Ma Chao's 0x1A8 +0x0F from A (0x32 → 0x46). `port_report.txt` lists every byte taken from A.

**More validation data.** PS2 also carries tables for the 18 PC clone characters that are not targets (17, 18, 19, 21, 24–26, 28, 29, 31–38) and for set 47. Their PC files are conversions of those tables: 38–57 sec0 differences each, the same level as characters 0–16. They therefore serve as a second validation set.

The PC tables of the six targets are **not** conversions of their PS2 tables, because PC replaced those movesets with clones. Sets 41–46 were re-authored on PC (about 125 differences each) and 39 is a stub. None of these is used for training.

## 2. Field meanings, and which fields differ between PS2 and PC

The census covers the merged PS2 tables against PC for characters 0–16: 8,704 sec0 records and 3,264 sec1 records. "Differs" counts the records in which the field differs.

### sec0 action record (0x40)

| Off | Field | PS2≠PC | Meaning and evidence | Conf |
|---|---|---|---|---|
| +0x00/+0x04 | state flags | only in restored records | Kept from PS2. Restored records take them from templates (§3). | high |
| +0x08 | animation slot | 6 | Real per-record changes (k=7 0x3C–0x3F: PS2 has no animation, PC 60–63). | high |
| +0x0C | next action | 3 | Real PS2 changes. | high |
| +0x14 / +0x18 | weapon-object animation slot, bank sec3 / sec4 | 266 / 1 | `FUN_004e2330` passes it to weapon object 0 or 1 (vtable+0x98). **Rule:** on PC every reference names a slot that exists in the file's bank, otherwise it is 0x1FF. Zhao Yun: PC dropped bank-A slot 0, so 263 records become 0x1FF. Flexible families 2/15/38 use 0 instead of 0x1FF in cleared records, and family 2 uses 0x18 in restored ones; this matches the `param_1 = 0x18` special case in `FUN_004e2330`. | high |
| +0x1C/+0x1D and +0x1E/+0x1F | when the weapon of a hand is seen: from-frame, to-frame, for the first and for the other hand's object | restored only | `FUN_004e3d80`: FF FF = all the time. Bits 14 and 15 of +0x04 turn the two spans round. The archers hide the arrow with it; a set with another weapon needs FF there and the bits clear (`SPEC.shown`). | high (code), not seen in the game |
| +0x20/+0x21/+0x22 | weapon attach switch: mode, from-frame, to-frame | restored only | `FUN_00507990`: mode 1 or 2 selects attach bone 0x1F or 0x20 between the two frames. Characters 0, 11 and 12 set mode 1 (other hand) in about 45 records. | high |
| +0x24…+0x33 | 4 × (u16 cue id, u16 frame) | 406 + 24 | `FUN_0050fdf0` fires every live cue (id and frame ≠ 0xFF) whose frame falls inside the current tick, through `FUN_00574be0(id)`. **The order of the four does not matter.** Ids > 0xF4 are ignored. Ids 0x23/0x24 go to `FUN_00574eb0`: variant (id−0x23)&1, footstep-like, with rumble. **Ids 0x37/0x3F go to `FUN_00575470(0/1)`, the rate-limited voice "shout", variant 0 or 1.** Every other id goes to the generic `FUN_00599850` (sound/effect). | high (dispatch), med (labels) |
| +0x3C | owning set id (run time) | – | Written by `FUN_0050a960`. | high |

**How cue ids differ between PS2 and PC.** Each rule was tested position by position, aligned by frame.

| PS2 | PC | Notes |
|---|---|---|
| 0x23 | 0x23 (287), 0x37 (294), 0x3F (177) | PS2 has no shout cue. A shout becomes 0x23, often paired with 0x24 at f+3. It is **lossy**: slot statistics recover most of it, the rest is guessed. |
| 0x24 at f+3 after a 0x23 | dropped (139) | The other half of the PS2 shout pair. |
| 0x0A | 0x0A / 0x0B / 0x0C, one value per character | The **weight class**: 0x0B for heavy weapons (halberd and club families, Xiahou Dun, Guan Yu, Zhang Fei…), 0x0C for light ones (fan, staff, Diao Chan, SSX, Zhou Yu, Sima Yi, Zhuge Liang), 0x0A for the rest. Slots 0x7C, 0x7D, 0x179–0x17C and 0x1A1. **Not derivable from the PS2 data:** no PS2 byte separates the classes. WeaponData byte 2 does not match it either. |
| none | 0xEE@1 + 0xE8@47 (0x40/0x41), 0xE9@1 (0x42) | Added on PC for every character, so the converter inserts them by slot majority. The 0xE8 frame varies per character: 47, 48, 50, 51 or 38. |
| none | 0x4F (armour? at footstep+4: Zhang Liao, Sun Quan, Zhao Yun, Lu Bu, Taishi Ci model), 0x50 (Gan Ning's bells), 0xF0 (Dian Wei normals), 0xF1, 0xD3… | Added on PC **for one character** only. Not recoverable by leave-one-out. |
| 0xC3 (0x196), 0x26, 0x33 | dropped on PC | |
| 0xE5, 0xF5, 0xF6 | do not exist on PC | Used only by the six targets (§5). |

### sec1 attack record (0x40, slot 0x140+i)

| Off | Field | PS2≠PC | Meaning and evidence | Conf |
|---|---|---|---|---|
| +0x00 | combo-level gate bits | 2 | `FUN_00512e40` (movesets.md). | high |
| +0x01–+0x03 | flags | 4 / 31 / 4 | +0x02 bit 0x08 at 0x1A4/0x1A5 is cleared in PS2 set B only; set A keeps PC's value. | high |
| +0x08 | parent slot | 0 | Combo graph: identical on both. | high |
| +0x0C / +0x1A | hit type of channel 0 / 1 (which hand's WeaponModelData box) | 12 | Per [weapons_hits_effects.md](weapons_hits_effects.md). **Kept as data, not remapped.** The few differences (05→07, 10→12) are real PS2 changes. | high |
| +0x0D–+0x27 | hit window, power, reaction… | about 1–10 each | Attack parameters. Every difference is per record and shows no pattern: PS2 balance or behaviour changes. | med |
| +0x28 / +0x2B | **bullet id** of channel 0 / 1 (BulletData row, 0xFF = none) | 17 | Per weapons_hits_effects.md. For characters 0–16, PC renumbered PS2 rows 75/76: 0x4B → 0x31 or 0xD1, and 0x4C → 0x32 or 0x31. That rule is learned for validation only. **The six ports use `extracted/port/weapon/bullet_remap.csv` instead**: 49→54, 63→57 (7 and 8 before the port_preflight.md fix), everything else unchanged, because the PS2 rows themselves are ported. | high |
| +0x2F / +0x30 | timed **attack-voice event**: type, frame | 72 | `FUN_0050fdf0` → `FUN_005762a0`: type < 0x13. Types 0 and 1 are RNG gates (40 % and 20 %) that play voice line 0/1 through `FUN_00599b40`. **PS2 removed 63 of them (frame = 0xFF)**, at 0x198/0x199 for everyone and at 0x187, 0x194 and others. | high |

## 3. Conversion rules (`convert()`)

**sec0, per slot:**

1. **Merge.** Take the B record if it is defined, otherwise the A record.
2. **PS2-cleared records.** If at least half of the training characters have a PC record where PS2 cleared it, restore it. This covers 0x1D–0x24, 0x32, 0x34–0x37, 0x3C–0x3F, 0x54–0x59, 0x12E and 0x133.
   - *Validation:* each field is a vote among the 3 training characters whose PS2 tables agree best with this character's in that column. This is how the +0x20 hand switch is recovered for 0, 11 and 12.
   - *Ports:* the record comes from the character's own PC clone file, which is the PC's record for that model.
3. **PS2-defined records with animation 0x1FF.** If most training characters point PC at a slot there, restore the animation slot.
4. **Cues.**
   1. **Exact match.** If training holds an identical pair (slot, PS2 cue block), use the PC cue block, unless the block contains another character's trait cue (0x4F, 0x50, 0xEE, 0xE8, 0xE9, 0xF0) that is not a slot majority.
   2. **Otherwise, per token**, using the most specific key with at least 2 examples: (slot, id, ordinal, id list) → (slot, id, ordinal) → (slot, id, paired) → global.
   3. **Weight class.** 0x0A takes the character's weight class.
   4. **Insertions.** Add the PC-only cues that most characters have in this slot.
   5. **Unknown ids.** Drop ids > 0xF4 (the PC ignores them). Keep and report ids that are unknown but ≤ 0xF4: in leave-one-out, ids unique to one character survive on PC unchanged.
   6. **Order.** PS2 order is kept, with no sorting. Tested: keeping order leaves 3 order-only differences, sorting leaves 30.
5. **Weapon-object references (+0x14/+0x18).** Apply the bank rule from §2. The bank is the output bank: the PS2 A∪B sec3/sec4 slots plus the 6-section weapon blobs for 60–63. With `--standin-weapons`, every reference is 0x1FF.
6. **Ports only: shared non-attack slots.** In slots below 0x140, where the record matches the clone file outside the cue block, the clone's cues are adopted. Model trait cues that follow a footstep are carried over. This added Taishi Ci's 0x4F at 0x05/0x06.

**sec1, per slot:**
1. Take the B record.
2. Take A's byte wherever training says the PC uses A's value.
3. Apply the bullet-id rule above.
4. If the event type is < 0x13 and the frame is 0xFF, and most training characters have the event restored on PC in this slot, restore it. Use set A's frame if A kept it. Otherwise use (earliest PS2 cue frame in the slot's sec0 record) + the median per-slot offset (about −2).

## 4. Validation (leave-one-out) [high for the method and counts]

**Method.**
- For each held-out character k, the model is trained only on the other characters' (PS2, PC) pairs.
- It excludes k's **whole clone family**: {7, 40}, {15, 38}, and the PtnData families such as {17, 25, 32, 35}. The reason is that PC 38 is a copy of 15 and PC 40 a copy of 7, so keeping them would copy the answer. Dong Zhuo (35) is in no PtnData family, but his PC tables are near-copies of 17/25/32, so he is grouped with them.
- The weapon banks are given as the PC file's bank contents. That models the animation port's output; it is not table data.
- `raw` = merged PS2 vs PC with no conversion. `out` = converter output vs PC, counted as records with any byte difference. `sem` = the same, but ignoring the order of the cues. `oracle-W` = sec0 `out` when the weight class is supplied, as it is for the ports (§5).

| k | sec0 raw | sec0 out | sem | oracle-W | sec1 raw | sec1 out |
|---|---|---|---|---|---|---|
| 0 | 50 | 25 | 23 | 18 | 7 | 8 |
| 1 | 74 | 37 | 37 | 32 | 6 | 4 |
| 2 | 275 | 25 | 25 | 18 | 7 | 8 |
| 3 | 41 | 8 | 8 | 8 | 8 | 5 |
| 4 | 36 | 10 | 10 | 10 | 9 | 6 |
| 5 | 53 | 21 | 21 | 16 | 11 | 9 |
| 6 | 54 | 13 | 13 | 13 | 7 | 6 |
| 7 | 59 | 38 | 38 | 31 | 14 | 10 |
| 8 | 76 | 44 | 44 | 44 | 8 | 4 |
| 9 | 52 | 21 | 21 | 21 | 6 | 1 |
| 10 | 290 | 18 | 17 | 18 | 11 | 8 |
| 11 | 42 | 17 | 17 | 10 | 6 | 2 |
| 12 | 47 | 16 | 16 | 9 | 7 | 3 |
| 13 | 43 | 14 | 14 | 9 | 9 | 6 |
| 14 | 39 | 2 | 2 | 2 | 5 | 1 |
| 15 | 275 | 11 | 11 | 4 | 9 | 8 |
| 16 | 50 | 15 | 15 | 14 | 9 | 5 |
| **0–16** | **1,556** | **335** | **332** | **277** | **139** | **94** |
| clones + 47 (18 sets) | 1,069 | 233 | 233 | 149 | 165 | 105 |

The headline figure is the true leave-one-out result: **335 sec0 and 94 sec1 records for 0–16**. 277 is the figure when the weight class is supplied, as it is for the ports.

Per clone, sec0 out / oracle-W is: 17: 15/8, 18: 7/7, 19: 11/4, 21: 11/4, 24: 11/4, 25: 17/10, 26: 7/7, 28: 11/11, 29: 17/17, 31: 8/8, 32: 15/8, 33: 11/4, 34: 13/6, 35: 15/8, 36: 17/17, 37: 13/6, 38: 11/4, 47: 23/16. The sec0 out total is 335 of 8,704 records (3.8 %). With `--ps2-banks`, Zhao Yun rises to 265 because PC dropped his weapon-bank slot 0, which is the bank question and not the tables.

**Every residual, by family** (`validate` prints these sums; records, characters 0–16 / clones). The split is **approximate**: each record's class is assigned by keyword. A record with several cue differences counts as V; for example, Gan Ning's 0x37 + 0x50. k=7's +0x08 change at 0x3C–0x3F counts as T. `validate --verbose` lists every record.

| Family | 0–16 | clones | Explanation |
|---|---|---|---|
| **W** weight-class cue | 65 | 84 | A per-character PC choice that PS2 does not hold: PS2 writes 0x0A for everyone. 7 records per wrong character. Solved for the ports by reading the clone file. |
| **V** 0x23 → 0x37/0x3F | 86 | 93 | PS2 merged two shout variants and the plain 0x23 into one id. Slot statistics settle the shared slots (0x19, 0x1A, 0x164, 0x168), but in a character's own attacks the variant is the PC sound designer's choice. **Lossy and unrecoverable.** It is not a PS2 design change. |
| **P** PC-only cue missing | 101 | 18 | Cues PC added for **one** character: Gan Ning 0x50 (bells, 28+), Dian Wei 0xF0 (17), 0x4F footstep+4 (k=3, 9, 10, 16), 0xF1 (k=6, 9), 0xD3/0xD2 (0x194). PC additions with no PS2 source. |
| **D** PS2 cue PC removed | 10 | 1 | For example 0x47 at 0x1B/0x1C (k=13), 0x11 at 0x1C4 (k=0), 0xF1 at 0x1D1/0x1D2 (k=10). Per-character PC edits. |
| **F** cue frame differs | 24 | 26 | Per-character timing of a PC-added or restored cue (0xE8@47 vs 50/51/38; 0x57/0x58 in restored 0x1F/0x24/0x56; 0x37@0/2 vs PS2 @1 at 0x19/0x1A). |
| **T** restored record field | 38 | 3 | Restored records whose per-character value no other character shares: SSX flags (+0x04 bit 22 at 0x34–0x37, 0x12E/0x133, 0x54–0x59; only her clone, 40, has them), Sima Yi's +0x02/+0x1C/+0x1E, and the +0x20 hand switch at 0x3D–0x3F, which varies even among 0/11/12. |
| **R** record presence | 4 | 1 | Zhou Yu 0x1CA/0x1CB exist only on PS2. Diao Chan 0x5A and Sima Yi 0x1A5 exist only on PC. |
| **X** weapon slot | 3 | 7 | Sima Yi 0x6F: PS2 +0x14 = 0x6E, PC 0x6F. 0x5A (R above). Plus clone records whose PC bank slot comes from PtnMotion. |
| **O** order only | 3 | 0 | No effect in game (`FUN_0050fdf0` scans all four). |
| **I** other cue id | 1 | 0 | Sun Quan 0x19A: PS2 0xEC, PC 0xF1 (lossy, like V). |
| sec1 **E1** restored voice event, frame guessed | 31 | 47 | The PC frame is per character. For 0–16 the guess is off by ±1 in 18 cases, by ±2–5 in 10, and by 8, 9 or 21 in the other 3. |
| sec1 **E2** event restored but PC has none, or not restored | 8 | 5 | Slot-majority false positives, mostly 0x194. |
| sec1 **E3** event frame or type changed on PS2 | 13 | 23 | Real PS2 changes, for example 0x19A (frame 0x41 vs PC 0x3D). |
| sec1 **A** attack parameters | 42 | 30 | **Real PS2 balance or behaviour changes:** Zhang Liao 0x17A, Zhou Yu 0x15E/0x161/0x17F/0x1CA/0x1CB, Sun Shang Xiang 0x160/0x17F/0x1A6–0x1A8, the +0x0C hit-type tweaks, and the lossy part of the bullet renumbering (0x4B → 0x31 or 0xD1). |

**Verdict.**
- **No unexplained class remains.** Every residual record belongs to one of the families above.
- **sec0.** Converting PS2 data cannot recover four kinds of record: W, V, P and the per-character timing in F. These are PC-side information that PS2 does not hold (sound and effect decisions). They are not PS2 design changes. The fields that drive gameplay (flags, animation, next action, weapon references, the combo graph) reproduce PC except for the R/X/T items listed.
- **sec1.** Only real PS2 edits remain, together with the frames of the voice events.

## 5. The six new sets

`python -I tools/moveset/ps2_tables_to_pc.py port` uses the full training pool. Per character, `port_report.txt` lists every 0x23 choice (slot, frame, evidence key), every restored voice event (slot, type, frame), the restored records, the bullet ids and the weapon references.

**Paths that leave-one-out did not validate.** These run only in port mode:
- restoring records from the clone file;
- carrying trait cues over;
- the CSV bullet remap;
- the clone weight class.

The 60–63 animation-slot restore (Yue Ying, Ling Tong) rests on the SSX pattern alone and never fired in leave-one-out. For the targets, no record was cleared by the "PC clears it" rule.

**Which file to use now:** `NN_sec01_standin.bin`, until converted weapon models exist. `NN_sec01.bin` keeps live weapon-animation references. `port --standin-weapons` writes the stand-in variant as `NN_sec01.bin` itself.

**What the ports take from the character's own PC clone file:**
- the weight-class cue: Zhang He, Cao Pi, Taishi Ci and Ma Chao 0x0A, Ling Tong 0x0B, Yue Ying 0x0C;
- every restored generic record;
- the model trait cues: Taishi Ci's 0x4F armour at 0x05/0x06.

The weight class follows the PC clone's **weapon** family. If a ported weapon is lighter or heavier, override it with `convert --weight=0b`. Ling Tong (PS2 nunchaku/sectional staff) is the doubtful one.

**Unmappable items:**

| Character | Item |
|---|---|
| Zhang He | **Cue 0xF5 × 64** in claw attacks, probably the claw trail. Id > 0xF4: PC ignores it, so it is dropped. Its effect is lost until a PC effect replaces it. |
| Yue Ying | **Cue 0xF6 × 39**, dropped for the same reason. **Cue 0xE5 × 4** (0x1A7/0x1A8): ≤ 0xF4 but used by no PC table, so it was kept, but its meaning on PC is unknown. Set it to 0xFF if it plays a wrong effect. |
| all six | The PS2-only effects behind the bullets (294, 298–307) are covered in weapons_hits_effects.md. The sec1 bullet ids are only remapped. |
| all six | **Animation slots 50, 52–55, 85, 87, 88 (and 89)** are named by the restored records 0x32, 0x34–0x37, 0x55, 0x57–0x59, but no PS2 source exists for them. If the PtnData row's groups 4–11 are set to 0xFF, they fall back to idle (entry 0). |
| all six | **Restored voice events** are 3–4 per character, at 0x187/0x194/0x198/0x199, with frames guessed (typically ±1–2). |

**Weapon-class references:**
- **Zhang He** names 169 sec3 and 169 sec4 slots (claws).
- **Ling Tong** names 156 sec3 slots.
- **Yue Ying** names 29 sec3 slots.
- Cao Pi, Taishi Ci and Ma Chao name none.
- None of the three weapon families (20, 27, 40) is a flexible family (2/15/38), so no family-specific weapon-object code applies. `FUN_004e2330` plays the +0x14/+0x18 slot for any family that has weapon objects.
- **Until converted weapon models exist, use `NN_sec01_standin.bin`.** It has every +0x14/+0x18 at 0x1FF, as `--standin-weapons` produces. It differs only in those fields: 240, 251 and 239 records for 20, 27 and 40, and none for 22, 23 and 30.

**Bullets** follow `bullet_remap.csv` from weapons_hits_effects.md:
- The only remaps are **Yue Ying 0x15B +0x28: 49 → 54** and **Ling Tong 0x17E +0x28: 63 → 57**. These were 7 and 8 until port_preflight.md showed that the exe hard-codes both rows.
- Every other bullet id is kept, and its row must be present in the ported BulletData. Each kept id was checked against weapons_hits_effects.md §3.3: it is either identical on PC or a new row that keeps its id. For Cao Pi every id is identical. The kept ids are listed per character in the report.
- sec1 +0x0C/+0x1A (hit type / hand box) are passed through unchanged.

**Yue Ying (set 40):**
- **Hard-coded hit parameters.** `FUN_0051f9e0` (`cmp al,0x28` at VA 0x51F9F4) overrides the hit parameters of slots 0x140–0x14D, 0x160, 0x162 and 0x185–0x190 for sets 7 and 40. Her PS2 set defines 24 of those slots.
- **Weapon bonus.** `FUN_0051e240` (VA 0x51E2AC) gives family 40 variant 2 the set-7 weapon bonus.
- **Both checks are kept**, as weapons_hits_effects.md decided, because her PS2 normals fire bullets.
- **Weapon animations.** Her PS2 weapon animations go in **sec3** and the PC sec4 bow bank is **dropped**, so every +0x18 in her output is 0x1FF.
- **Slots 0x3C–0x3F.** Her PS2 records are defined with animation 0x1FF; they were restored to 60–63, as on PC for SSX.

## 6. Container assembler [high]

`build_container.py build <sec01.bin> <bank dir> <out.bin>` reads either `<bank dir>/sec2|sec3|sec4/slotNNN.g1a` or the animation port's layout `<prefix>_sec2|_sec3|_sec4/`, for example `extracted/port/motion/30Bachou`.
- A missing or empty file means no animation in that slot.
- A missing bank directory gives an empty bank. It is an error if no bank directory is found at all.
- A `.g1a` with any other name is an error. Other files, such as `index.json`, are ignored.
- The tool prints the slot count of each bank. It warns when a sec0 +0x14/+0x18 names an empty slot.
- Tested with the animation agent's `30Bachou_sec2`: 150 slots, 5,786,992 bytes.

It writes:

```
u32 5; u32 size[5]; zero pad to 0x20
sec0 0x8000 | sec1 0x3000 | bank sec2 | bank sec3 | bank sec4
bank = u32 512; u32 size[512]; zero pad to 0x810; the G1As back to back
```

This is the layout `FUN_0050af60` reads; the header is ((n+4)&~3)*4.

- **Every shipped file matches this layout exactly:** no gaps, zero padding only, and every G1A a multiple of 16 bytes. The assembler zero-pads a G1A that is not a multiple of 16 and warns.
- **Proof:** `build_container.py roundtrip` splits and rebuilds every `NN*.bin` and `NN*.bin2` in `extracted/pc/action/unit/motion`. **105 of 105 files are byte-identical.**
- A port with empty banks (`30_sec01.bin` plus an empty directory) gives a 51,280-byte file, the clone size.

## 6a. Install kits [high for the files, med until seen in game]

`python -I tools/moveset/build_kits.py [--no-fx]` assembles the loose-file kits from the built containers, the merged weapon tables and the weapon models:
- `extracted/port/kits/<Name>/mods/...` for each of ZhangHe, CaoPi, TaishiCi, LingTong, MaChao and YueYing;
- `extracted/port/kits/ALL/mods/...`, all six together, plus `manifest.csv` and `MANIFEST.txt`.

**What each kit holds:**
- the container;
- the **same merged six-character** `BulletData.bin`, `WeaponData.bin` and `WeaponModelData.bin`. These are whole-file overrides, so per-character copies would overwrite each other;
- the character's weapon slot `.g1m`/`.g1t`:
  - converted PS2 models for Cao Pi (W069), Taishi Ci (W072) and Ma Chao (W093);
  - stock stand-ins copied into the slot for the flexible weapons: Zhang He W024 → W063, Ling Tong W141 → W084, Yue Ying W159 → W123.

**Bullet effects.** The kits map the PS2-only bullet effects to PC effects (weapons_hits_effects.md §8): 294 → 287, 298 → 222, 299 → 210, 300 → 190 and 301 → 191. Yue Ying's kit also overrides `effect/efffix.bin`, raising effect 287's instance count from 2 to 8.

**Not in any kit:**
- `PtnData.bin` and the `.bin2` files stay stock;
- the stand-ins for the converted models are in `ALL/alt/`.

**Checks.** `python -I tools/moveset/preflight.py kits` checks the trees (port_preflight.md, Check 6).

## 7. Open questions

- What the 0x0A/0x0B/0x0C sound is (weapon swing whoosh?), and which class suits the new weapons.
- What PC effects 0xE5 and 0xF5/0xF6 should become.
- How 60–63 are triggered (the records chain 0x3C→0x3D and 0x3E→0x3F and carry no cues).
- None of this has been tested in game.
