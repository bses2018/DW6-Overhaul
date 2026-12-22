# Porting the PS2-only scenarios to PC

Static analysis only, 2026-12-12. Nothing was run in the game. "Confirmed" means the claim was read in code (the PC decomp, or the PS2 MIPS code disassembled with a throwaway decoder) or checked against all 50 shared files. "Inferred" means it is deduced from data patterns.

PC addresses are `DW6_WIN.exe` VAs. PS2 addresses are `SLUS_217.74` VAs (file offset = VA − 0x100000 + 0x800), unless marked "file".

## Tools and outputs

| Path | What it is |
|---|---|
| `tools/scenario/scnfmt.py` | Scenario reader and writer: the container, a full event-script parser with PC and PS2 opcode size tables, and string tables. It rebuilds all 50 PC and all 63 PS2 files byte-exact. |
| `tools/scenario/ps2map.py` | PS2→PC id mapping: units, forces, opcode twins, the drop list, and the exe/ELF tables. `python -I ps2map.py` writes `extracted/port/ps2_pc_unit_map.csv` (469 rows). |
| `tools/scenario/ps2_to_pc.py` | The converter. `python -I ps2_to_pc.py 59 --slot 10`, or `--all-seven`. Options: `--voice verified\|keep\|strip` and `--strict`. |
| `tools/scenario/check_port.py` | Checks that converted files have the PC structure. |
| `tools/scenario/extract_text.py` | Extracts the PS2-only text to `extracted/port/text/*.txt`. |
| `extracted/port/scenario/ps2_59_as_pc10.bin` | **In-game test file:** PS2 Xu Chang (Sima Yi's rebellion) for PC slot 10 |
| `extracted/port/scenario/ps2_{51_as_pc08,54_as_pc18,55_as_pc19,59_as_pc12,60_as_pc38,61_as_pc43,62_as_pc03}.bin` | All seven, each on a slot with the same map **and** the same roster flag |

## 1. Id remap (task 1)

### 1.1 Units and officers: the "+2" claim is confirmed, with a precise boundary

**Verdict (high confidence):**
- PC unit k with k ≤ 40 is PS2 unit k.
- PC unit k with k ≥ 41 is PS2 unit k + 2.
- In the other direction, PS2 0-40 map unchanged and PS2 ≥ 43 maps to PS2 − 2.
- **PS2 41 and 42 have no PC equivalent.** They are two inserted placeholder records with name id 0 and generic stats.

Evidence:
- **`unittype` records** (PC `common/unittype.bin`, 467 × 72; PS2 entry 4, 469 × 72). With the shift, 439 of 467 records are byte-identical. The other 28 differ in one field (24 Lu Meng, 25 Huang Gai, 40 Yue Ying: dword 1), or are model and stat edits (PC 315 Han Sui, PC 323 Yang Bo, soldier types 353-445).
- **Dword 0 of a `unittype` record is a name id, not the record index.** It indexes the officer name table: PC `char*[0x18A]` at 0x74F3C8, bounded in `FUN_00573220` (`< 0x18A`); PS2 at ELF file 0x278F70. Both tables are identical for 0-325. With the shift, every PS2 record carries the same name id as its PC record.
- **Scenario base tables.** Across the 50 shared files there are 2,684 unit pairs with exactly +2 and 398 that are equal (id < 41). There are only 44 cases of "equal at ≥ 41", all of them generic "Lieutenant" ids (347, 349) re-used with a different meaning. The remaining differences are PS2 roster edits: the PS2 often replaces named sub-officers with generic "Lieutenant" types 345-351. The named-officer set of each scenario is mostly common after the shift.
- **Event arguments.** Across 70,127 aligned argument slots in matched events, 99 % are equal. The **only systematic delta is +2**, and it occurs exactly in the unit slots listed below. Condition 160 args 3-4 and action 320 vary by scattered amounts (positions and tuning).

**PS2-only named officers (unmappable).** PS2 units 328-332 are real officers: names 326-330 are Hou Xuan, Cheng Yi, Cheng Yin, Yang Qiu and Liang Xing, Han Sui's generals for Tong Gate. Their PC slots 326-330 are placeholder records: name id 0, which displays as "Xiahou Dun", and generic stats. The PC name table has empty strings at 326-330. The converter warns if a scenario uses them. None of the seven does. **Fix (2026-12-18):** copying the PS2 records over the placeholders (`ps2_units.py`, name id 326-330) made the officers spawn invisible but killable, cause not found (the preload `FUN_0042AA90` keys models on unittype +0xC = 0x2A, unchanged). Now the placeholders stay, and `ps2_to_pc.py` sets sec 1 dword 0 (the name override read by the spawn `FUN_00524250`, stored at slot +0x2E4; 111 stock records use it) to 326-330. The DLL fills the empty name-table strings 326-330. **Looks (2026-12-21):** `ps2_to_pc.py` also sets sec 1 dword 4, the officer's colour 0-5 (texture `_A`..`_F`; dwords 2 and 3 are the force name and the soldier set), from `ps2map.PS2_ONLY_LOOK`, and `ps2_units.py looks` gives two of them their PS2 model; see `officer_names.md` §9.

**Correction to `stages.md`.** Sec 1 records 0 and 1 hold units 465/466 in every PC file (player 1 and player 2 placeholders). The "officer ids clamped to < 0x1D2" note is therefore not an exclusive bound on file values. The real range is < 467.

**Where unit ids occur in a scenario file (confirmed):**

| Location | Fields |
|---|---|
| sec 1 (36 × 32 dwords) | (unit, count) pairs in dwords 12, 14, … 30 |
| sec 2 (25 dwords) | dwords 0 and 1 (named units; PS2 changes them often) |
| sec 5 action 280 (`0x118`, `FUN_0053e190`) | arg 2 (written into the slot record) |
| sec 5 action 460 / 470 / 590 (`FUN_0053e0a0` / `0053e0f0` / `0053e140`) | arg 1: a bit index into three 336-bit officer bitsets at state +0x6BE40 / +0x6BE6A / +0x6BE94. 470's arguments are all below 41 in the data, so it was classified by its handler. |
| sec 0, 3, 4, 7, 9, 10; all conditions | none. Sec 0 and sec 10 are identical on PS2 and PC wherever the scenario is unchanged. |

Most events address officers by **scenario slot** (the sec 1 record index), not by unit id. That is why so few event slots need remapping.

### 1.2 Forces

The PC force-name table at 0x74F9F0 has 17 entries; 0x11 = none. Its xrefs are `FUN_00423df0`, `FUN_0053e8a0`, `FUN_00573220`, `FUN_005bb2d0`, `FUN_005bb600`, `FUN_005bc220`, `FUN_005eb4a0` and `FUN_005eca30`. The PS2 adds three forces and uses 0x14 as none:

| PS2 id | PS2 name | PC | Converter |
|---|---|---|---|
| 0x11 | Cao Pi's Forces | **none** | Wei Forces (2) |
| 0x12 | Yuan Tan's Forces | **none** | Yuan Shao's Forces (12) |
| 0x13 | Liu Yong's Forces | **none** | Han Forces (0) |

In the seven files, sec 0 never uses ≥ 0x11: scenarios 60 and 61 carry 2 = Wei in the file. Cao Pi's Forces appears only in the ELF menu table (PS2 file 0x2AFB10), so on PC it is a menu-label problem only (task 5).

### 1.3 Messages, dialogue, events, gimmicks, items, BGM and voice

| Kind | Where | Remap? |
|---|---|---|
| System message | action 0 arg 1 → index into sec 6 | None. The index is local; sec 6 is copied in order. |
| Dialogue | action 10 arg 2, action 20 arg 5 → index into sec 8 | None. Copied in order, and checked against the count. |
| Event id | event header dword 0; condition 0 arg 2 (event state) | None (local). |
| Gimmick | action 570 arg 1 (`FUN_00541230`: a 43-byte record table, Act action and flag); action 380 arg 1 (`S##-Act.bin` action id via `FUN_004cf3c0`) | None. These are map-bound. In the seven files every value is one the PC already uses on that map. |
| Message type | sec 6 strings start with 2 digits (`FUN_00573030`: colour and type) | None |
| Items | Action 480 arg 2 writes unit +0x360, the officer's drop/item type. PC `FUN_004288c0` assigns 0xC/0xD/**0x14**/0xC to random officers, so the PS2 value 20 used in all seven files is a valid PC type. Action 600 arg 2 goes to the `FUN_004eb630` switch (cases 0-5), so the PS2 values 0 and 5 are valid. No other slot holds item ids, and none shows a systematic PS2/PC difference. | Not needed (medium-high confidence) |
| BGM | Event action 70 arg 1 = track id (`FUN_0053dc80`); event 0 sets the battle-start track (`stages.md` "Battle music"). PS2 ids 40-42 (Tong Gate, Ru Xu Kou, Jie Ting themes) have no PC stream: PC 54, 57, 58, 59 | Converter passes them through; ps2content K-EVENTBGM remaps 40/41/42 -> 2/6/14 at run time |
| **Voice** | Sec 8 lines end `@NNNNN`; `FUN_00573030` reads it with `atol`. The PC `sound/voice/voiceidx.bin` has **4016** entries; PC scenarios use 667 ids, all ≤ 3676. PS2 ids reach 4177. Of the PS2 lines, 827 match PC id and text, 2 differ in text only, and **593 have no PC line**. | **Unmappable audio.** Default policy `verified`: keep a tag only if the PC uses that id for the same text, and strip the rest. Untagged lines exist on PC (45-49 contain 34), but all of them are unreferenced template lines. **Sec 7/9 bit = "referenced", not "voiced":** across all 50 PC files the sec 9 bit is set exactly for the sec 8 lines that actions 10/20 reference, whatever the tag (no exception). Sec 7 vs action 0 matches with 5 exceptions in 46-49. So the converter keeps the PS2 bits. `--voice strip` strips every tag. |

Per converted file, voice tags kept/stripped: 51 2/38, 54 1/35, 55 0/30, 59 0/26, 60 10/6, 61 24/14, 62 6/12.

### 1.4 The event script, and the PS2-only opcodes

**Format (confirmed).** Relocation is in `FUN_00546990`, queueing in `FUN_00541d60`, conditions in `FUN_0053ce60` and actions in `FUN_00540000`.

```
sec 5:  u32 n, u32 off[n]                    (offsets from sec 5 start)
event:  u32 id, u32 priority (e.g. 7000), u32 condA, u32 condB, u32 nActA, u32 actA, u32 nActB, u32 actB
cond:   u32 op, u32 negate, args             99998 = AND, 99999 = OR: [op, neg, nKids, nDwords, kids…]
                                             empty AND = true (FUN_0053b8a0 starts at 3)
action: u32 op, args                         sizes: scnfmt.ACT_SIZE / COND_SIZE (from the two switch functions)
```

**PS2-only opcodes.** The PS2 action dispatcher (ELF 0x2C1490, compare chain at 0x2C14B8) and condition dispatcher (0x2C6610) have cases the PC switch lacks. On PC an unknown op would desync the interpreter, so none may survive conversion. The sizes were inferred from the data (unique solution) and confirmed by the `s0 += N` in each MIPS case.

Most of these ops are a PC op preceded by the same **player-redirect prologue**: if `unit[slot]+766 & 8`, then `slot := (slot == player->+152) ? 0 : 1`. So the order targets the human player's unit when the scripted officer is being played. Example: 660's handler `0x2C4000` is 220's `0x2C55A0` plus 22 instructions. 350's inner check is byte-for-byte 80's helper `0x2C90F0`.

| PS2 op | Size | PC twin | Evidence | Converter |
|---|---|---|---|---|
| A 640 | 2 | 200 | same body after the prologue | rewrite |
| A 650 | 4 | 210 | same warp code | rewrite |
| A 660 | 12 | 220 (unit order) | handler 0.80 similar; extra = prologue | rewrite |
| A 670 | 4 | 230 | 0.80 | rewrite |
| A 680 | 5 | 300 | 0.74 | rewrite |
| A 690 | 4 | 260 | identical after the prologue (side by side) | rewrite |
| A 700 | 3 | 440 | same callees (0x2AE120, 0x2A8F90, 0x2AA5D0) | rewrite |
| A 710 | 3 | 560 | same callees (… 0x2AA590) | rewrite |
| A 730 | 2 | 410 | same callees (0x2A1B80, 0x2A40C0) | rewrite |
| C 350 | 4 | 80 (unit state) | identical helper | rewrite |
| C 360 | 8 | 110 | identical helper | rewrite |
| C 370 | 7 | 130 | 0.94 | rewrite |
| C 380 | 5 | 300 | 0.93 | rewrite |
| A 620 | 3 | 30 (minimap ping) | handler 0x2C42B0 = the prologue, then action 30's body (PS2 case 0x2C19EC) instruction for instruction (§9.7) | rewrite (was **drop** before 2026-12-21) |
| A 630 | 3 | — | like 120 (set variable) but stores a player stat (player+172, both players if arg 2 = 2) | **drop** |
| A 720 | 3 | — | sets or clears unit flag 0x4000 | **drop** |
| A 740 | 2 | — | sets unit flag 0x100 and plays a sound | **drop** |
| C 340 | 6 | — | compares a player stat − var[a3] with (a4, a5); pairs with 630 | **forced false** (`[99998, 1, 0, 0]`) |

`--strict` refuses instead of dropping. Uses in the seven files:
- 51: 710, 660 ×6, 620.
- 54: 700, 660 ×10, 740, 620, 630 ×2, C350 ×3, C370 ×2, C340 (event 36 is a flavour line: "Defeating a single officer does nothing…").
- 55: 740, 720 ×3.
- 59: 700 ×2, 640 ×2, 620 ×2, 660 ×2.
- 60, 61, 62: none.

**What is lost (inferred):** the player redirect. When the player picks the very officer a scripted order targets, the PC applies the order to that officer's AI slot.

## 2. PS2 15 vs PC 15 (Chi Bi), section by section (task 2)

| Sec | PS2 15 vs PC 15 | All 50 shared scenarios |
|---|---|---|
| 0 force header (108) | identical | identical in all 50 → no ids to remap |
| 1 units (4608) | Coordinates and types equal. Every unit id ≥ 41 is +2. 11 records name different officers (PS2 content edits). Record 19 drops one squad. | Same pattern. Fields 9/10 (x, y) differ in 144 records, which are re-positioned units. |
| 2 params (100) | dwords 0/1 155/262 → 157/264 (+2); the rest identical | Dwords 0 and 1 always differ (+2 or a different officer); dwords 2-24 identical in all 50 |
| 3 base names | identical | identical except 26-28 (one name) and challenge 47 |
| 4 gimmick bytes | identical | identical; the length depends on the map |
| 5 events | **PS2 is smaller:** 120 events / 29,628 bytes vs PC 142 / 34,604. Event ids are positional (0..n−1), so the two sets are renumbered and cannot be matched by id; which events differ was not characterised. | Same record format. Event counts and sizes differ in both directions: 14 (190 vs 190, fewer bytes), 16 (134 vs 172), 17 (79 vs 98) and 29 (103 vs 114) are smaller on the PS2. PS2-only ops appear in 17, 29 and 34. The 170/190/530 end-of-script boilerplate is in both versions. |
| 6 messages | 31 → 32 (one appended: "Zhang He has thwarted…") | appended only, never reordered |
| 7 mask | 31 → 32 bits, plus a stray bit 63 | one bit per sec 6 entry on PC. PS2 15/48/52/56 and 10/11 have stray bits beyond the count, which the converter clears. |
| 8 dialogue | 19 → 29 (10 appended, voice 03769-04147). Two lines lose a trailing space before `@`. | appended; PC lines keep their PC voice ids |
| 9 mask | 19 → 29 bits | as sec 7. On PC a bit is set exactly for entries that events reference |
| 10 objectives (nested `u32 7, {off,size}[7]`) | identical | identical in 0-44 except text and balance edits ("300" → "150"), "Belt"/"Wind Trap" in 41, and two counters in 16/29 (13 and 14 differ too). **No id shift.** Challenges 45-49 differ in layout: PS2 1,076 bytes vs PC 1,412. |

**Systematic differences:** unit ids (+2), appended messages and dialogue for the new Musou characters, PS2-only opcodes, and voice ids above 3676. **Balance and content changes:** sec 1 officer choice and positions, sec 2 named units, objective numbers, and a few event arguments (condition 160, action 320).

## 3. Converter (task 3)

`ps2_to_pc.py` does the following, in order:
1. **Map check.** The PS2 map (ELF file 0x2AFAD0) must equal the PC slot's map (0x716A94), otherwise it refuses.
2. **Forces and roster flag.** It reports the forces and the roster flag of both sides.
3. **Sec 0.** It remaps force ids ≥ 0x11.
4. **Sec 1 and 2.** It remaps unit ids. PS2 41/42 refuse.
5. **Sec 6 and 8.** It edits the strings in place (voice policy) and checks the 2-digit prefix and the 199-byte `strncpy` limit.
6. **Sec 7 and 9.** It clears mask bits beyond the string counts and keeps the rest (bit = entry referenced by an event).
7. **Sec 5.** It parses with the PS2 tables, rewrites twins, drops and forces as above, remaps unit arguments, and bounds-checks message and dialogue indexes.
8. **Sec 4.** It checks the length against the PC scenarios on that map.
9. **Output.** It joins the sections, then validates: the output must parse with the **PC tables only** and rebuild byte-exact, and the fixed section sizes are 108/4608/100/16/16.

**Regression check.** Converting shared PS2 scenarios 5, 7, 24, 28 and 40 reproduces the PC sec 5 byte-exact where the PS2 made no event changes (5, 24). The remaining differences are the PS2 content edits above. Those two files hold no unit arguments, so the remap was checked separately. Across 0-44, unit arguments of actions 280/460/470/590 in common events: 184 of 227 equal after the remap, and 72 of 102 with PS2 id ≥ 43. All 43 mismatches name a different officer on each side (by each version's own name table; for example Mi Zhu vs Liu Feng in 16, or the 19 cast swap), so they are content edits, not remap errors.

**`check_port.py` result:** all 8 outputs are OK. They have 11 sections, 4-byte alignment, the PC fixed sizes, and PC-only opcodes. Variable sections fall within the PC ranges (sec 5 11.8-13.2 KB, PC 4.6-42 KB; sec 8 1.4-3.2 KB, PC 0.2-2.7 KB). The sec 8 of 51 (3,194 bytes, 40 lines) and of 54 and 61 is larger than any PC file's, but within the 128-bit mask.

**In-game test (for the user; not run).** Copy `extracted/port/scenario/ps2_59_as_pc10.bin` to `DW6 PC\mods\scenario\10sn_e.bin`.
- Scenario 10 is Lu Xun's Musou chapter 1, so it is available in Free Mode on a new save.
- Expect Wei vs Sima Yi at Xu Chang with PS2 English text, and silent new dialogue.
- The Free Mode label stays "Sun Ce's Forces Scenario", from exe 0x716AC8 slot 10.
- Slot 10 has roster flag 0 and PS2 59 has 1, so soldiers use the early-era models (cosmetic).
- `ps2_59_as_pc12.bin` is the same battle (the file is slot-independent) and matches roster flag 1. Slot 12 is not unlocked on a new save.

**Risks (low-medium confidence that it plays cleanly):**
- The player redirect is lost.
- Three action types are dropped (620 was a fourth until §9.7 found it is action 30), with their effects unknown: 55's 720 ×3 toggle a unit flag, likely hiding or showing an officer.
- **Top test risk: referenced dialogue with no voice tag.** The PC never ships this. All 26 sec 8 lines of the 59 test file are like this. The default voice id of an untagged line was not traced. If it is not "none", expect a wrong voice or a stall waiting for audio. Fallback: `--voice keep` keeps ids < 4016, which plays the wrong PC clip but is a known-good shape.
- Sec 7 and 9 semantics are inferred.
- Values the PC data never uses, all within the range seen: sec 1 record 27 dword 5 = 2 (PC uses −1/0/1/3/4), and record 15 dword 23 = 3 (PC 0-13).
- In 54, event 10 runs 620 and 630 ×2 (args 1, 2), and event 36's C340 (args 2, 1, 1, 2) is forced false, which only hides a flavour line. Conditions 310/320 in 54 (events 48 and 51) may read variables, but their semantics were not resolved, so a dependency on 630 is not excluded.

## 4. Musou, story-select and Free Mode text (task 4)

Output in `extracted/port/text/` (UTF-8; ESC colour codes written as `<C#>`/`<R>`):

| File | Source | Content |
|---|---|---|
| `musou_stsel_new.txt` | PS2 1459, rows 17-22 | 6 story-select blurbs. **1459 is the PC `ui/stsel_e.mes` plus 6, not "bios":** 0-16 are byte-identical to it. |
| `freemode_snsel_new.txt` | PS2 1460, 50-62 | 13 Free Mode blurbs. **1460 is the PC `ui/snsel_e.mes` (0-44, byte-identical) plus 5 empty entries plus 13**, not the loading text. |
| `musou_narration_new.txt` | PS2 1461, 204-275 | 72 narration pages, labelled with row, character, chapter and scenario. 0-203 are byte-identical to PC `narration_e.mes`. |
| `scenario_ps2_NN.txt` (×7) | PS2 scenario files | All battle text: base names, messages, dialogue with voice ids, objectives and briefing |

**PC formats needed to add them:**
- **`ui/stsel_e.mes`, `ui/snsel_e.mes`, `ui/narration_e.mes` and `ui/loading_e.mes`** all use the `.mes` format: `u32 n, u32 offset[n]` (from the file start), NUL-terminated Latin-1. It is the same as the PS2 STR entries, and `ps2fmt.parse_strtab` and `scnfmt.build_strtab` read and write it. Because 1459, 1460 and 1461 are strict supersets in the same format, each can **replace the PC file whole**, provided the exe has no count check. No check is known; the indexing code was not found (open).
- **Narration index (inferred from the text):** `row × 12 + chapter × 2 + page`, with two pages before each of the 6 chapters. New rows 17-22 sit at 204-275 only if the engine's row is the PS2 row number.
- **`ui/narration/charaNN.lzp`** is LZP2-wrapped G1T (`GT1G0500`) holding one 512×512 texture (format 8). It is **character-indexed (00-40)**. All 41 exist with distinct art, including 20, 22, 23, 27, 30 and 40, so the six need **no new art**, only a row→character lookup. `narration_e.lzp` holds 4 shared textures.
- **`ui/loading_e.mes`** (92 entries) has 0-44 scenario loading text, 45-49 challenge rules, 50-90 character bios, and 91 "From OFFICERS". **The PS2 has no loading text at all** (searched all entries and the ELF), so new scenarios need authored text, or a re-use of the snsel blurb. Indexes 50+ collide with the bios, so append, and remap the scenario→index base in code.
- `ui/stsel_e.lzp` (story-select art, 17 in row order) needs 6 more images. The PS2 TIM2 art would need converting.

## 5. Engine extension list for playable new entries (task 5)

The goal is the seven as **their own** scenario ids, not replacing slots. This is input for a mod-DLL design.

**Id choice.** `stages.md` lists 0x32 (50) as the scenario "none" value, but no compare against 0x32 on the scenario field was re-verified here. If it holds, ids 50-56 are not free: use ≥ 0x33, or move the sentinel. Free Mode bounds 0..0x2C. The sites comparing against 0x32 or `> 0x2C` were **not enumerated**; do that before choosing. Save records are indexed by scenario id (45 × 0x14 at +0x2640), so a new id maps to a side-save record (§5.2), not to slot id − 45.

### 5.1 Scenario-indexed tables (u8 × 50, packed back to back: relocate, then patch every xref)

| Table | VA | Code xrefs (`stages_imm.py range`) | New values for PS2 51/54/55/59/60/61/62 |
|---|---|---|---|
| battle | 0x716A60 | 0x420870 (`FUN_00420850`); `FUN_00571da0` 0x571DEA-0x571E90 (12 refs incl. +1..+4 aliases); 0x5A20A6; 0x5AD545; 0x5AE398; 0x5B9AE5; 0x5BB63E; 0x5C27B0 | 5, 9, 10, 6, 16, 18, 2 |
| map | 0x716A94 | 0x4042FA, 0x4043CF, 0x40494C, 0x404D38, 0x4073D3 | 4, 8, 9, 5, 15, 17, 2 |
| forces ×3 | 0x716AC8 | 0x5BB41C, 0x5BB6E8/6F3/6FB, 0x5BC267 | PS2 [12,5,–], [14,9,–], [4,3,–], [2,16,1], **[0x11→?,3,–]**, **[0x11→?,4,–]**, [7,11,–] (– = 0x11 on PC) |
| stars | 0x716B60 | 0x528850, 0x5BA41C | 0, 1, 2, 5, 3, 5, 2 |
| roster flag | 0x716B94 | 0x42A250 (`FUN_0042a230`) | 0, 1, 1, 1, 1, 1, 0 (PS2 u32[63] at ELF file 0x2AFC10; 0-49 identical to PC) |

**Archive ids.** Scenario files are archive 0xC9 + scenario (`FUN_00429d10` → `FUN_00520e20`), so 0xC9 + 50 = 0xFB is already another file. New ids need the DLL virtual-entry hook on `FUN_00402270`/`FUN_004026a0` (`stages.md` §6b). The map-indexed files (area, algo, stage) need nothing, because the maps exist.

**Force names.** 60 and 61 need "Cao Pi's Forces". That means a 0x74F9F0 table with more than 17 entries and a new "none" sentinel (0x11 is hard-coded in the 0x716AC8 data), or accepting the label "Wei Forces". The latter duplicates the PC 38/43 labels.

### 5.2 Save data (`FUN_0060e330`; save object from `FUN_0060e550`)

| Array | Offset | Xrefs | Needed |
|---|---|---|---|
| Scenario records 45 × 0x14 (+0x10 available, +0xC cleared, bests) | +0x2640 (field +0x10 used as +0x2650) | +0x2640: 0x42CCAB, 0x4F5CC5, 0x5BA611, 0x5BB9EC, 0x60E3AE, 0x60E4E8. +0x2650: 0x403850, 0x42CC6B, 0x42CE08, 0x5B9AD9, 0x60E698/6DB/720 | +7 (or +13) records. **Packed against the Musou array**, so it cannot grow in place: use a side save. |
| Musou records 17 × 4 | +0x29C4 | 0x42CC3E, 0x5A337F, 0x60E3CD, 0x60E4CE, 0x60E679/6BC/6FF | +6 rows |
| Character records 41 × 0xA8 | +0xB58 (+0xBFC unlocked) | — | none (the six characters exist) |

### 5.3 Free Mode (`FUN_005b9a70`)

- **Scenario loop bound.** The loop runs over `0..0x2C` with the availability check at 0x5B9AD9. Extend the loop, or iterate an added id list, for the new scenarios.
- **Battle arrays.** The arrays at +0x7C and +0xC8 (19 battles × 4) **fit unchanged**. With the seven added, every battle holds at most 4 scenarios (Xia Pi, Xu Chang, Jing and Shi Ting reach exactly 4), and the battle count stays 19.
- **Labels, stars and blurb.**
  - The "%s Scenario" label comes from forces, via `FUN_005bb2d0`/`FUN_005bb600`/`FUN_005bc220`.
  - The stars come from 0x716B60, via `FUN_005ba410`.
  - The blurb comes from `snsel_e.mes` by scenario index; PS2 1460 already has 50-62.
- **Unlocks.** Decide how the new scenarios become available: the +0x10 flag in the side save, set by a clear hook in `FUN_0042cb60`.

### 5.4 Musou rows (only if the six PS2 stories are wanted)

- **Tables.** Each table needs 23 rows; they are packed, so relocate them:
  - 0x716BC8 `u8[17][6]` scenarios: xrefs 0x4042F3, 0x4043C8, 0x42CC5A, 0x42CDF7 (+1), 0x5A209F, 0x5AD53E, 0x5AE391, 0x60E684/6C7/70A.
  - 0x716C30 / 0x716C98 / 0x716D00 / 0x716D68 movies: 0x40454B, 0x40464D, 0x4046CD/0x42CE28, 0x40475D/0x42CE86.
  - **Movies.** PS2 movies 193-251 are not on PC (192 files); use 0xC1 = none or re-use.
- **Row → character indirection.** This is mandatory: on PC the row *is* the character. The sites are 0x4042A7 (`FUN_00404270`, `mov [esi+0x69C],edi`; see `stages.md` §7.3), `FUN_005a3320` (select screen, kingdom from `FUN_00423490(row)`), and the unlock sites in `FUN_0042cb60`/`FUN_0060e5d0`, which use one index for Musou records and character records.
  - PS2 rows 17-22 = characters 22, 20, 27, 23, 30, 40.
- **Bounds.** Raise 0x11 → 0x17 in `FUN_00404310` (`% 0x11`), `FUN_004043e0` (`!= 0x11`), `FUN_005a3320` (`< 0x11`; **5 stories per kingdom → 7**), `FUN_0042cb60` (`< 0x66` → 0x8A), `FUN_005b9a70` and `FUN_0060e5d0`.
- **Text and art.**
  - `stsel_e.mes`: replace with PS2 1459.
  - `narration_e.mes`: replace with PS2 1461. The narration index code is not located, so the `row*12` base must be verified.
  - `stsel_e.lzp`: needs 6 new images.
  - Narration portraits: already present.
- **Dependency.** Only **Yue Ying's** PS2 story (14, 16, **55**, 27, 36, 44) is playable with existing maps plus these seven. The other five each need at least one new-map scenario: Cao Pi 52, Zhang He 57, Ling Tong 56, Taishi Ci 50, Ma Chao 53/58.

### 5.5 Text indexes still to locate (open)

The code that indexes `loading_e.mes` (scenario n vs. bios at 50+), `snsel_e.mes` and `narration_e.mes` was not found. Each needs a bound or base check before appending.

## 6. Confidence summary

| Claim | Confidence |
|---|---|
| Unit remap PS2 ≥ 43 → −2, PS2 41/42 and 328-332 unmappable | **High** (record and name-table identity, 2,684 aligned pairs, the only systematic event delta) |
| Unit-id slots: sec 1 pairs, sec 2 dwords 0-1, actions 280/460/470/590 | High (470: medium, from its handler only) |
| Event format and PC opcode sizes | **High** (decomp; all 113 files round-trip) |
| PS2-only opcode sizes | **High** (data + MIPS) |
| PS2-only twins | High for 640/660/690/350/360 (code identical after the prologue); medium for 650/670/680/700/710/730/370/380 (callee or similarity match) |
| Converted files parse as PC files | **High** |
| Converted files play correctly | **Low-medium** (untested; lost redirect, dropped ops, voice) |
| 1459/1460/1461 = stsel/snsel/narration supersets | **High** (byte-identical prefixes) |
| Narration index layout | Medium (from text) |
| Extension list addresses | High for the xrefs (immediate scan); the list of required changes is complete only for the tables and bounds already known in `stages.md` |

## 7. Open items

- The exact semantics of PS2 ops 620, 720 and 740, and of the sec 7 and sec 9 masks.
- The default voice id of an untagged dialogue line, and the sec 7/9 consumer (the "referenced" reading is from data only).
- Narration: the `row × 12 + chapter × 2 + page` layout (two pages before each chapter) does not match the census, which suggests a pre/post page pair. Verify in the indexing code.
- The sites using 0x32 as "no scenario" and the `> 0x2C` bounds.
- The text-index code for loading, snsel and narration.

## 8. First in-game test of a converted scenario (2026-12-12): PS2 51 as PC id 52

The file `ps2_51_as_pc08.bin` (Guan Du, Yuan Shao's side) loaded through the virtual entry and reached battle. It then failed in three ways. Item 1 has a converter fix (not yet run in game); 2 and 3 are open.

**1. Instant victory (confirmed by the clear record: time 0'00"00, 0 KOs).** The victory event is E39 `OR[C290(1,2), C120(9,0)]` → A160(0); PC 08's victory is `C290(1,2)` alone.
- C120 (`FUN_0053cc00`) is "base `a` owner == `f`": base records at state+0x65508, stride 0x2A4, owner at +0x1EC (written on capture by `FUN_005277d0`). The PS2 handler (ELF 0x2C7C00: state+0x6463C, stride 0x2E0) is the same test, so the opcode is not mistranslated.
- ~~In the file, base 9 starts owned by force 0~~: wrong. Camp owners come from sec 2 dwords 2..21, and camp 9 (Guan Du Castle) starts owned by force 1, so C120(9,0) is false at frame 0.
- C290 (`FUN_0053c930`) reads force `f`'s commander unit (force record stride 0xDC at state+0xC, +0x10 = unit; unit flags word at state+0x2A0+u*0xF8+0x5C). With arg 2 it is true if flag bit 1 or bit 4 is set.
- **Cause (static, high confidence; `scenario_victory.md`):**
  - Sec 10 sub-block 0 dword 0, the victory type, is 6 in PS2 51.
  - PC `FUN_00433270` sets commanders only for types 0 and 5. For any other type it sets forces 1 and 2 to unit 0x50, which is out of range: unit 80 lies over squad record 0 at state+0x5020. C290(1,2) then reads leftover bytes.
  - The PS2 handles type 6 like 0 (commander = victory entry 0 = Cao Cao).
- **Fix:** `ps2_to_pc.py` rewrites type 6 to 0 and refuses type 7 (PS2 52, no mapping yet).
  - That fix alone changes one byte (0x5978) of the tested file.
  - The installed `mods/ps2/scenario/52sn_e.bin` (sha256 `d7a07e88…`) also has the `--voice port` tags (item 3).
  - In game, `bases.py` should show force 1's commander as unit 15.

**2. Crash at 0x42AB39 when the battle starts loading (reproduced twice on a fresh boot).**
- The user picked the character by hand (Zhang He in the first run, Cao Pi in the crash run); character select works and Free Mode allows any character. The crash is in the load preload `FUN_005ab190` → `FUN_0042aa90`, which walks the unit list at state+0x71E3C before a valid battle state exists.
- The first test only reached battle because an earlier battle in the same process had left a valid state.
- Bisected: vanilla Guan Du with Cao Pi on a fresh boot loads, so the converted file is the cause, not the character or the interim save.
- **Static leads:**
  - The list header's pointer and cap are written only by the constructor (0x427952) and the reset (0x429FBB, inline storage, cap 0x1D3). Adds check count against cap (0x42B2C9, 0x427C9F). The pair array just below it (+0x71DEC, 10 × 8) is accessed only with bounds of 10.
  - Parse-time actions 520 (camp owner) and 530 (flag index at +0x6BE18) index state without checks. The file uses 530 only with 0 and 1, within PC's range, so neither is the cause.
  - The leading candidate is now the same garbage commander (unit 0x50) as item 1. Code that touches it reads or writes over squad record 0, and its contents depend on memory. That would explain why the first run instead got the instant win.
  - **Retest with the type fix and the crash logger** (`crash.cpp`) before tracing further.

**3. Wrong voices.** 38 of the 40 dialogue lines carry PS2-only voice ids (≥ 3769) and were stripped (`--voice verified`). Untagged lines all play one fallback clip ("Another victim has fallen to my blade"). **Fixed, not yet run in game (`voices.md`):**
- Actions 10/20 default the voice id to 0.
- The PS2 clips are now ported into a loose bank (`mods/sound/voice/`, 4941 clips), and `voice_bank.cpp` lifts the exe's bound.
- The converter's `--voice port` maps the 36 PS2-only tags to ids 4017+.

**Save safety:** the clear went to `save_ps2.dat` and PC record 0 stayed intact, as designed. The game still autosaved the bogus result, so tests must quit before the results screen.

## 9. Main force never arrives: Ru Xu Kou (PC 57) and He Bei (PC 53) (2026-12-20)

User, in game: on Ru Xu Kou "it takes forever for the main force to show up. It's been almost 20 minutes and still nothing", and He Bei "exhibited the same behavior". Static work only. Ru Xu Kou has a cause, found and fixed in the converter. He Bei has no static cause; logging was added (§9.4).

Scenarios on the two maps: map 27 holds only PC 57 (PS2 56: Free Mode, and Ling Tong's PC row 20 chapter 4). Map 25 holds only PC 53 (PS2 52: Free Mode, and Cao Pi's PC row 18 chapter 2). The installed `mods\ps2\scenario\NNsn_e.bin` files were byte-identical to `extracted/port/scenario/` before the fix.

### 9.1 Engine facts used [high, read in the exe]

- **Condition 10, timer** (`FUN_0053b990`): `[10, neg, timer, min, sec, cmp]`.
  - It reads the u32 timer `[[0x75C4F0] + 0x18C0 + 4·timer]` in 60 Hz ticks, divides it by 60 and compares it with `min·60 + sec`.
  - The cmp values, from the jump table 0x53BA10: 0 `<`, 1 `≤`, 2 `==`, 3 `≥`, 4 `>`.
  - There are 16 timers. `FUN_005417c0` zeroes the timers and their 16 run flags (+0x40) and sets only flag 0, so **timer 0 is the battle clock**. The tick (0x541AC0) adds each run flag to its timer, 16 timers, and is skipped while flags bit 2 is set. Action 90 sets the run flag at `+0x1900 + 4·t` (0x5401D6), action 100 clears it (0x540205) and action 110 zeroes the timer (0x540235). Timers 1-15 therefore stay at 0 until `[90, t]` starts them.
  - Neither file needs a timer conversion: the PS2 and PC files hold the same values, and no scenario (PS2 or PC) starts timer 0.
- **Condition 270, Act** (`FUN_0053cc90` → `FUN_004cf560`): `[270, neg, act, want]` is true when the Act's done state equals `want != 0`. **An Act id that is not in `S##-Act.bin` is "not done" for ever**, so `want = 1` is false for ever (§14 of `ps2_maps.md`).

### 9.2 Ru Xu Kou (PS2 56 → PC 57): the stuck event [high]

Decoded chain (PC file; the PS2 file is the same except for twins and the dropped 620):

| Event | Condition A | What it does |
|---|---|---|
| ev24 | front-line bases taken | "Next, send out the boats!", msg 2 "Lead Gan Ning towards the southeastern docks" |
| ev27 / ev28 | Gan Ning (slot 4) reaches the docks; enemies there | msgs 4 and 6 |
| **ev29** | ev27, docks clear (`!C150`) | `[570, 7]`, `[570, 9]`, **`[410, 4]` (Gan Ning withdrawn)**, msg 7 "Gan Ning has set sail", **`[90, 1]` starts timer 1** |
| ev33 | timer 1 ≥ 0:45 | `[570, 11]`: gimmick record 11 performs **Act 11** (the moving landing ship sails in; PS2 Act data, `ps2_maps.md` §21) |
| **ev34** | **`[270, 0, 11, 1]`: Act 11 done** | `[570, 12]`, `[210, 4, 26, 10]` (warp Gan Ning behind the Wei lines; that 210 brings back a slot removed by 410 is not verified), msg 10 "surprise attack" |
| ev35 → ev37 → ev40 | ev34, then Wei forced south; rockslide (records 1/3/5, then 0/2/4), timer 2 | |
| ev41 | timer 0 ≥ 7:30, no rockslide | dialogue 18 "**The main body of the Wei army is approaching!**" |
| **ev42** | `OR[AND[OR[!ev29, ev34], OR[timer 2 ≥ 2:20, timer 0 ≥ 15:00, C170(1, 0, 2, 1)]], timer 0 ≥ 50:00]` | `[200, 11]`, `[200, 12]`, msg 16 "**Cao Cao's Forces have arrived!**", orders for everyone |
| ev31 | ev42 before ev34 (or Gan Ning down before he sails) | "The Wu Forces have abandoned their plan", `[200, 4]` |

- **Cause.** `S27-Act.bin` is the empty form (Acts 0-3, kind 0xFF), and `gimmickpac-27.bin` record 11 is `0b ff ff …` (perform Act 11 only; the record table is not installed anyway). So `[270, 0, 11, 1]` is false for ever, ev34 never fires and Gan Ning stays withdrawn.
- **Effect.** Once ev29 has fired, ev42's first branch needs ev34, so Cao Cao's main force waits for the **50:00** fallback. If the boats never sail, the main force comes at 15:00. The log shows about 16 minutes of unpaused wall time (00:57:05 to the pause at 01:13:15), so at 60 fps the 15:00 branch would already have fired: most likely the boats had sailed [med; a lower frame rate would stretch the clock]. (The log's battle has no action dump yet: the ring is dumped only at the end of the battle.)
- **No other C270 in the 13 files is broken.** Tong Gate's two tests of Act 5 exist in `S26-Act.bin`. Every other file has no condition 270. The other `[570, k]` actions on maps 24, 27 and 28 perform nothing (rockslide and boat visuals, AI bits), but nothing waits for them.

### 9.3 Fix (`ps2_to_pc.py fix_act_waits`)

- For each file the converter reads the target map's Act table (built `extracted/port/stage_maps/ps2_KK/S##-Act.bin` for the new maps, stock `extracted/pc/stage/action/` otherwise) and the gimmick records (`gimmickpac-NN.bin`, byte 0 = Act).
- A `[270, 0, act, 1]` on a missing Act becomes **`[0, 0, E, 1]`** ("event E has fired"), the same 4 dwords, where E is the single event that performs the Act (`[380, act]`, or `[570, r]` with record r → act).
- A negated test, `want` 0, or zero or several starting events refuses the file. A missing Act table gives a warning.
- PC 57 ev34 becomes `[0, 0, 33, 1]`: the surprise attack comes when ev33 fires, 45 s after "set sail". There is no PS2 boat trip on PC (Gan Ning is withdrawn for those 45 s). Timer 1 cannot run before ev29 starts it (§9.1), so ev33 cannot fire early.
- Rebuilt all 13. Twelve are byte-identical to the installed files. `ps2_56_as_pc57.bin` changes 3 bytes (file 0x33C4-0x33CC: op 270 → 0, id 11 → 33). sha256 is `e9ab805632d0cbc942ccd395ee67046fe9312567e36e8eb37af987c938c687bc` (was `10e13a7e…`). `check_port.py` reports OK.
- **Install:** `extracted/port/scenario/ps2_56_as_pc57.bin` → `DW6 PC\mods\ps2\scenario\57sn_e.bin`.
- **Expected in game** (battle clock = timer 0):
  1. "Gan Ning has set sail".
  2. 45 s later, "Gan Ning has launched a surprise attack"; Gan Ning is warped behind the Wei lines (whether he reappears is not verified, see above).
  3. "Wei forced south" (ev35, on `C170(1, 0, 3, 3)`).
  4. The rockslide (ev37).
  5. "Cao Cao's Forces have arrived!" at 2:20 after the rockslide, or at 15:00 on the clock, whichever comes first (or on `C170(1, 0, 2, 1)`).
  6. If the boats never sail, Cao Cao comes at 15:00.
- **Expected live log (§9.4):** `410 4` and `90 1`, then 45 s later `570 11`, followed by `570 12`, `210 4` and `0 10`. Later come `200 11`, `200 12` and `0 16`.

### 9.4 He Bei (PS2 52 → PC 53): no static cause [med]

- **Decoded chain.**
  - ev21: clock ≥ 5:00 or stage gate 0 state 1 → "Yuan Tan and Yuan Shang are approaching", timer 3.
  - ev23: timer 3 ≥ 1:00 (or force 0 in rect (2, 2)-(6, 4)) → `[200, 15/17/23-28]`, msg 2 "have arrived", timer 4.
  - ev27: timer 4 ≥ 1:00 or clock ≥ 5:00 → "Yuan Xi sighted", timer 5.
  - ev37: timer 5 ≥ 5:00 (no succession battle) or timer 6 ≥ 3:00 (after ev34) → `[200, 16/18]` "Yuan Xi has arrived".
  - ev39 → full-scale assault.
  - So the sons arrive at about **6:00** and Yuan Xi at about **10:00**, all on timer fallbacks.
- **Ruled out.**
  - The conversion changes only twins and two dropped `[620, 4/5, 0]`.
  - No condition 270 or 570.
  - Timers are generic (§9.1).
  - The deployed slots' sec 1 records (dword 6 = 1, deploy later; positions in range) look like Tong Gate's fleet, which did spawn in game (`[200, …]` at its ev34).
  - The evaluation side of the event walk (`FUN_00541ec0` / `FUN_005413f0`) has no stall path. The action queue (`FUN_00541630`, `FUN_005462e0`) was **not** read. The battle-end dumps show that the queued actions of a fired event run one after another, with gaps of about 2.5 s after a message and 7.6 s after a dialogue line. A line that never finishes would therefore hold back every later action and every event below priority 6000. That would hit He Bei ev21/23/37 and Ru Xu Kou ev34/42 alike, so a shared cause is not excluded [open].
- **Logging (DLL, built).** `NoteAction` (K-ACTIONLOG) now logs live `ps2: event action at M:SS  op arg` for ops 0 (message), 10 / 20 (dialogue, with the sec 8 line), 90 (timer start), 200 (deploy), 210 (warp), 410 (withdraw) and 570 (gimmick record), with the battle clock. In He Bei, expect:
  - `90 3` near 5:00;
  - `200 15`, `200 17` and `0 2` near 6:00;
  - `90 5` at 5:00;
  - `200 16` near 10:00.

  The last line logged names the stalled link. If the log goes quiet right after a `10` / `20` line, the action queue is held by that line. The trace runs in every battle, stock ones included. Check the in-game clock as well: with frame skip off, a slow frame rate stretches every timer (60 Hz ticks, `framerate.md`).

**Risk.** Ru Xu Kou's surprise attack comes 45 s after the sail order. On the PS2, Act 11 is done about 5.7 s later than that (§9.5). There is still no moving boat on PC: §9.5 shows and hides the static ships instead.

### 9.5 Ru Xu Kou set pieces: ships and rockslide (2026-12-20) [high on data, untested in game]

Full detail is in `ps2_maps.md` §21. What it means for the scenario:

- **The PS2 Act table is data** (stage part 11), so the boats' trip time is known:
  - ev33 performs Act 11 at timer 1 = 0:45;
  - the moving landing ship then slides in over 344 frames (about 5.7 s);
  - only then is Act 11 done and ev34 fires.
  - On PC, ev34 fires at ev33, about 6 s early. That is acceptable, and `fix_act_waits` still produces sha256 `e9ab8056…`.
- **New `S27-Act.bin`** (stock kind 0x48, 72xx show / hide) on five new placement groups:
  - 7200 docks ship, 7201 landing ship (the existing static ship placements);
  - 7202-7204 a field of about 10 boulders below each PS2 rock emitter.
- **Act usage by event:**
  - ev0 (records 6, 10, 13): primes both ships, then hides the landing ship;
  - ev29 "set sail" (record 9): hides the docks ship (record 7 stays a no-op);
  - ev31 "abandon" (6, 8): shows it again;
  - ev33 (11): stays a no-op;
  - ev34 (12): shows the landing ship;
  - ev37 (1, 3, 5): shows the boulders;
  - ev40 (0, 2, 4): hides them.
- **Acts 7 and 11 are deliberately absent**, so ev34 keeps `[0, 0, 33, 1]`.
- **Install:** all of the folder's changed files together (`ps2_maps.md` §21.6: the new Act file with an old Opl2 indexes an empty 72xx list), plus `common\gimmickpac-27.bin` (`install_new_maps.py --gimmicks=27`). Without that file the records are 0xFF, nothing runs, and the landing ship stands there from the start, as before.
- **The 5 sec 1 records past the east edge are bases, not boats or units.** Records 26, 28, 29, 31 and 32 have owner −1 and no officers, at x = 80,500 / 66,500 / 64,500 / 64,500 / 78,500. No event refers to slots 26-35: the `26, 10` of `[210, 4, 26, 10]` is a cell pair (26,000, 10,000), not a slot. They have nothing to do with the set pieces.
- **Expected live log** (§9.4): `570 9` at "set sail", `570 11` 45 s later, then `570 12` together with the landing ship appearing; `570 1 / 3 / 5` with the boulders appearing, and `570 0 / 2 / 4` 60 s later.

### 9.6 He Bei: Yuan Xi takes 5 minutes (2026-12-21) [high on data, med on the engine walk]

User, in game: "the Yuan Xi appearance takes a bit too long ... I end up waiting 4-5 mins". **This is the PS2 design, not a conversion fault.** The default build is unchanged. An opt-in deviation exists (below).

**Live log** (`dw6overhaul.log`, 00:32:10-00:42:18, player Cao Pi; the only He Bei run in the four logs, so n = 1). Battle clock (timer 0), which ran within 3 % of wall time:

| Clock | Log | Event |
|---|---|---|
| 1:48 | `90 3` | ev21 "Yuan Tan and Yuan Shang are approaching" |
| 2:48 | `200 15`, `200 17`, … `0 2` | ev23: the sons arrive (timer 3 ≥ 1:00); timer 4 starts (2:53) |
| 3:44, 3:50 | `10 17 line 27`, `10 2 line 28` | ev59: the player (or slot 2, Cao Pi) is within 1,000 of Yuan Shang |
| 3:56 | `10 17 line 34` | ev62: Yuan Shang defeated by the player |
| 4:24, 4:29 | `20 47 line 8`, `90 5` | ev27 "Yuan Xi sighted"; timer 5 starts |
| 5:08 | `10 14 line 24` | ev31: the player is near Yuan Shao |
| **9:29** | `200 16`, `200 18`, `0 5` | **ev37 "Yuan Xi has arrived"**: timer 5 + exactly 5:00 |
| 9:50 | battle end `[160, 0]` | ev63: Yuan Xi defeated (Shao, Tan and Shang were already down) |

Yuan Tan's lines (ev57 on meeting the player, ev60 on defeat by the player) never fired, so allied officers killed him.
Yuan Shao was down by 9:29 too: the battle-end ring shows ev39 running its B list (`30 15/16/17 0`, `0 6`), which it takes when its condition B `[80, 0, 14, 0]` (Shao alive) is false. ev33's line 10 never played, so Tan fell before Shao. The undeployed Yuan Xi therefore did not read as state 2, or ev63 would have ended the battle before 9:29.

**PS2 vs PC.**
- The event script is identical except for the twins and the two dropped `[620, 4/5, 0]`. In ev37 the only change is `[350, 0, 3, 2]` → `[80, 0, 3, 2]`.
- The timers match:
  - The PS2 condition 10 (`0x2C9830`) reads the timer through `0x2BBE40`, which divides by 60 (`multu 0x88888889`, `srl 5`).
  - The tick (`0x2BBB60`) adds the run flag, and action 90 sets that flag to 1 (`0x2C2008`), as on PC.
  - So 5:00 is the same tick count. A PS2 logic rate below 60 Hz would only make the PS2 wait longer.

**ev37 without the succession battle** (ev34 not fired) fires on any of:
- Xu Huang (slot 3) defeated;
- timer 5 ≥ 5:00;
- the player within 1,000 units of a living Yuan Tan (15) or Yuan Shang (17). C100 compares `int(distance) / 100` with arg 4 (`0x53C0F8`), so 10 means 1,000 units.

Victory (ev63) needs Shao, Tan, Xi and Shang all defeated. A player who beats both sons before Yuan Xi shows up, without getting close to a living son while events are being evaluated, has nothing left but the 5:00 timer. That is what happened in the run.

**Why the meeting with Yuan Shang did not count** [med, PC exe]:
- `FUN_00541d60` keeps the events in descending priority, and `FUN_00541ec0` resumes the walk after the last event that fired.
- `FUN_00546ab0` / `FUN_005416b0` stop both the walk and the action runner for events below 6000 while the dialogue gates are up.
- ev59 (4000) held the walk through its two lines, 3:44-3:56. ev62 (3000) came next. ev37 (2000) was evaluated only after Yuan Shang was dead.
- The same gating explains most of ev27 landing at 4:24 instead of 3:53 (timer 4 = 1:00). About 20 s of that delay is unexplained.
- The PS2 walker was not read. The script is the same, so the PS2 is expected to behave alike.

**Opt-in deviation `ps2_to_pc.py 52 --hebei-early-yuan-xi --out FILE`** (`hebei_early_yuan_xi`; not PS2 behaviour):
- ev34 needs both sons alive, so once one is down the succession battle can no longer happen, and the 5:00 window has no purpose. ev37's succession branch already fires on `[80, 0, 15, 2]` / `[80, 0, 17, 2]`.
- The change appends one kid to the no-succession OR (`OR[[80,0,3,2], [10,0,5,5,0,3], AND[15 near], AND[17 near]]`):

  ```
  AND[[0, 0, 23, 1], [0, 0, 27, 1], OR[[80, 0, 15, 2], [80, 0, 17, 2]]]
  = 99998 0 3 20  0 0 23 1  0 0 27 1  99999 0 2 8  80 0 15 2  80 0 17 2
  ```

  - ev27 fired: "arrived" cannot come before "sighted".
  - ev23 fired: the sons are deployed (C80 state 2 on a unit not yet deployed was not checked).
- Only sec 5 changes (+96 bytes, 74 events). `check_port.py` reports OK. Condition depth goes from 4 to 5; stock PC files go up to 7.
- The converter refuses if ev37 is not this event. The default build stays md5 `dbff64b0c18a5d3a8a1a81dddca8aea0` (superseded by the 620 fix: `84901ad4…`, §9.7).
- **Built:** `extracted/port/scenario/hebei_fix/ps2_52_as_pc53_early_yuan_xi.bin`, 29,360 bytes, md5 `23a4853f05ba0dc8e984df40541542ef`.
- **Install:** copy it to `DW6 PC\mods\ps2\scenario\53sn_e.bin`.
- **Expected:**
  - If a son is already down when "Yuan Xi sighted" plays, "Yuan Xi has arrived" follows once the sighting lines finish, then "full-scale assault" and "The attempt to trigger a battle for succession has failed!" (ev39 / ev41).
  - With both sons alive, nothing changes. Defeating Yuan Shao still starts the succession battle, and Yuan Xi comes 3:00 later (timer 6).
  - Live log: `200 16`, `200 18`, `0 5` within seconds of `90 5`.
- **Lost:**
  - Yuan Shao's dying line (ev33, "The future of our name rests with you, my sons") needs Yuan Xi not yet arrived. It now plays only if Shao falls before a son.
  - ev39's all-out attack orders and ev40's scripted gate opening come up to 5:00 earlier as well.
  - The 5:00 of fighting Shao's elite forces and officers alone.

### 9.7 Ru Xu Kou: missed events, a second arrival dialogue, no closing line (2026-12-21) [high on data and code; nothing run]

User, in game: "the dialogue and events in Ru Xu Kou are a bit spotty.. some don't trigger all the time.. sometimes there's different dialogue altogether when Cao Cao's main force arrives.. there's also no closing dialogue by our commander".

**Verdict.**
- All three come from the PS2 script, not from the conversion.
- PS2 56 and the installed `57sn_e.bin` are the same script apart from the twins, the voice ids, the 620s and ev34's `fix_act_waits` wait (§9.3) (`diff` of the two decodes).
- Every condition that the log run needed reads the same on both machines (below).
- The audit found one conversion bug, in all PS2-only files: action 620 was dropped, but it is action 30. It does not cause any of the three complaints. Fixed below.

**Evidence.**
- `dw6overhaul.log` session 03:37-03:44 is one full Ru Xu Kou battle, victory at 6:39.
- p1 is character 16 (Lu Bu), Free Mode; p2 is 41 (none).
- The three earlier Ru Xu Kou runs (`.log.1` 03:09, `.log.2` 02:36, `.log.3` 00:22) are also Lu Bu.
- Slots: 2 Sun Quan (force 0 commander), 3 Lu Meng, 4 Gan Ning, 5 Ling Tong; 11 Cao Cao, 12 Zhang Liao (hidden until ev42), 13/17/20 the Wei officers that walk into the rockslide.

#### 9.7.1 Engine facts read for this

- **Condition 170, `[170, neg, force, state, n, cmp]`** (`FUN_0053ca20`; callback at 0x53C9C0 over the force's officer list, `FUN_0042dda0`). It counts the force's officers whose unit flags (+0x5C) match `state`, then compares the count with `n` (cmp as condition 10).
  - State 0 is `flags & 7 == 0`: on the field (deployed, not killed, not routed). States 1/2/3 test bits 0/1/2.
  - The PS2 `0x2C7CF0` (callback `0x2C7D90`, compare `0x2CDB50`) has the same states and compare modes. So `C170(1, 0, 2, 1)` means "Wei has 2 or fewer officers on the field" on both machines.
- **Condition 80 state 0** (`FUN_0053bdd0`) is also `flags & 7 == 0`. Bit 3, which action 410 sets, is ignored. Action 210 (`FUN_0053e2e0` → `FUN_005264e0`) clears bit 0. So Gan Ning should count as on the field again after ev34's warp [med: `FUN_00523ee0` was not read to the end].
- **Action 30, `[30, slot, flag]`** (`FUN_0053d8a0`):
  - Slot 36 means the player.
  - It skips a killed unit unless `flag` ≠ 0.
  - It then calls `FUN_00561cf0(x, z)`, which pushes `(0xFF, x, z)` into an 8-entry ring in the minimap module (0x561xxx, `map_extension.md`), and `FUN_0042f450` (state+0x6BEC0).
  - So it flashes the officer on the minimap [med-high on the visible effect].
  - It does not hold the action queue: the battle-end ring shows `30 12 0` and `0 18` on the same tick.
  - The PS2 uses it before nearly every line and message (2,598 uses).

#### 9.7.2 The log run on the script

| Clock | Log | Event | Why it fired (PS2 = PC) |
|---|---|---|---|
| 0:00 | `570 6/10/13` | ev0 | battle start |
| 0:00 | `10 3 line 1` | ev11 | Lu Meng on the field |
| 0:32, 0:36 | `10 3 line 4`, `0 0` | ev19 | front fortress taken |
| 0:59, 1:03 | `10 15 line 33`, `0 1` | ev20 | Wei byroad attack |
| 1:25 | `10 14 line 30` | ev64 | the player within 2,000 of slot 14 |
| 2:38, 2:42 | `10 3 line 5`, `0 2` | ev24 | front line secure; actA, because the player is not Gan Ning |
| 3:42 | `0 4` | ev27 | Gan Ning at the docks |
| 3:44-3:51 | `10 4 line 8`, `570 7/9`, `410 4`, `0 7`, `90 1` | ev29 | docks clear (so ev28 never ran) |
| 4:36 | `570 11` | ev33 | timer 1 = 0:45 |
| 4:36-4:41 | `570 12`, `210 4`, `10 4 line 11`, `0 10` | ev34 | ev33 fired (§9.3) |
| 4:43-4:49 | `20 47 line 12`, `0 12`, `90 3` | ev35 | ev34 fired, Wei has ≥ 3 officers on the field |
| **5:41** | `200 11`, `200 12`, `0 16` | **ev42** | no `90 2` (no rockslide) and clock < 15:00, so the only true leaf is **`C170(1, 0, 2, 1)`: Wei down to ≤ 2 officers on the field** |
| 5:43, 5:49 | `10 12 line 32`, `0 18` | **ev44 actB** | condB `C0(39, 1)` (rockslide hit) false |
| 6:39 | battle end `[160, 0]` | ev50 | Cao Cao (slot 11) defeated |

**Not fired, and why (all PS2 design):**

| Events | Reason |
|---|---|
| ev10, 12, 30, 36, 48, **51** | `C50(27, 0)`: the player is Ling Tong. This is Ling Tong's story stage. |
| ev28 | Enemies at the docks when Gan Ning arrived. There were none. |
| ev31, ev32 | Plan abandoned (Gan Ning down before sailing, or ev42 before ev34); front fortresses lost. |
| **ev37 (rockslide), 38, 39, 40, 43** | ev37 needs `C170(1, 0, 3, 3)`, Wei ≥ 3 officers on the field, while officer 13, 17 or 20 (or, after timer 3 ≥ 0:25, any Wei unit) stands in cells (2,8)-(10,9). The Wei officers were killed faster than they marched south. Once Wei is at ≤ 2, ev37 is blocked and ev42 fires instead. |
| ev41 | Clock ≥ 7:30 with no rockslide and no arrival. The battle ended at 6:39. |
| ev45-47, 49, 65 | Zhang Liao reaching the Wu lines or being defeated; the player running from slot 14. |

**All four logged Ru Xu Kou runs (all Lu Bu, Free Mode) took the early-arrival branch, `C170(1, 0, 2, 1)`:**

| Run | Surprise attack (ev34) | Wei forced south (ev35) | Rockslide (ev37) | Arrival (ev42) | After the arrival |
|---|---|---|---|---|---|
| `.log.3` 00:22 | 5:29 | 5:47 (after the arrival) | — | 5:36 | ev44 actB line 32 |
| `.log.2` 02:36 | 3:58 | 4:05 | 4:47 (`570 1/3/5`, `90 2`, line 16); stopped 6:08 (ev40, Sun Quan line 17) | 6:13 (timer 2 only 1:24) | **ev44 actA lines 20, 21** |
| `.log.1` 03:09 | 3:36 | 4:51 (after the arrival) | — | 4:40 | ev44 actB line 32 |
| `.log` 03:37 | 4:36 | 4:43 | — | 5:41 | ev44 actB line 32 |

- ev35 can come after the arrival: Cao Cao and Zhang Liao bring Wei back to ≥ 3 officers on the field.
- ev43 (Cao Cao, line 19) needs Wei ≥ 3 on the field too, and it did not fire in `.log.2`.

The fire-or-not of the transient tests (rectangles, distances) also depends on the dialogue gate (§9.6): events below priority 6000 are not evaluated while a line plays. The PS2 walker was not compared [open]; the script is the same.

#### 9.7.3 "Different dialogue when Cao Cao's main force arrives" [PS2 design, high]

One event, ev42, deploys Cao Cao and Zhang Liao: msg 16 "Cao Cao's Forces have arrived!". What follows depends on whether the rockslide hit (ev39):

| Rockslide hit (ev39 fired) | No rockslide (the log run) |
|---|---|
| ev43: Cao Cao, line 19, "What a mess you all have gotten into… regroup…" (also needs Wei ≥ 3 on the field), then msg 17 | — |
| ev44 actA: Cao Cao, line 20, "The best way to counter a surprise attack…", then Zhang Liao, line 21, "Yes, my lord!…" | ev44 actB: Zhang Liao, line 32, "Charge! The enemy shall crumble before our might!" (stock voice 00099) |
| msg 18 "Zhang Liao is advancing toward the Wu main camp!" | msg 18 |

- Both columns were seen in the logs: actA in `.log.2` (6:15-6:30), actB in the other three runs (§9.7.2).
- ev41, "My lord! The main body of the Wei army is approaching!" (line 18, at 7:30 with no rockslide yet), is a third variant before the arrival.
- **When the arrival comes also varies:** 2:20 after the rockslide (timer 2), Wei down to ≤ 2 officers on the field, 15:00 on the clock, or the 50:00 fallback.
- These are the same `[ev, cond]` records in PS2 56.

#### 9.7.4 "No closing dialogue by our commander" [PS2 design, high]

- **Stock PC.** Every battle scenario 0-44 has a closing event `AND[C0(victory event, 1), C330, …]` → `[10, slot, line]`.
  - Only PC 33 gates its lines on the character.
  - Even there, ev88 (`!C50(5, 0)`) covers every player who is not Zhou Yu.
- **PS2 56.** The only closing event is **ev51**: `AND[C0(50, 1), C50(27, 0), C330, C80(4, 0)]`, Ling Tong's "We managed to pull through somehow… I guess that knucklehead has his uses after all." It plays only if **the player is Ling Tong and Gan Ning is on the field**. Sun Quan has no closing line in the PS2 data.
- **The mechanism works on converted files.** The logs show closing lines after `battle end [160,0]`:
  - He Bei: `.log.3` 00:42:23-42, ev61/55, then ev64 line 29 "He Bei is ours…";
  - Tong Gate: `.log.1` 03:07:51-03:08:04, ev73 lines 32/29, ev74 line 30;
  - Jie Ting (Wei): `.log.2` 02:53:51, ev42 line 22.

All 13 converted files carry every closing event of their PS2 file, with the same conditions and lines (`closing.py` census, installed vs PS2):

| PC (PS2) | Battle | Closing event(s) | Who hears one |
|---|---|---|---|
| 51 (50) | Jiang Dong | ev77 Sun Ce; ev78 Taishi Ci player only | everyone |
| 52 (51) | Guan Du (Yuan) | ev40 Cao Cao (branch: Cao Cao beaten / castle taken); ev41 Yuan Shao | everyone |
| 53 (52) | He Bei | ev64 Cao Pi (slot 2 on the field) | everyone |
| 54 (53) | Tong Gate | ev73 slot 7 if defeated; ev74 slot 2 on the field | everyone |
| 55 (54) | Cheng Du | ev45 slot 3; ev42 slot 18 for Ma Chao | everyone |
| **56 (55)** | Jing | ev41 Ma Chao player; ev42 Yue Ying player | **Ma Chao and Yue Ying only** |
| **57 (56)** | Ru Xu Kou | ev51 Ling Tong player, Gan Ning on the field | **Ling Tong only** |
| 58 (57) | Jie Ting (Wei) | ev42 slot 3, if ev22 fired | everyone (if ev22) |
| **59 (58)** | Jie Ting (Shu) | ev41 slot 2, `!C50(30, 0)` | **everyone but Ma Chao** |
| 60-63 (59-62) | Xu Chang, Shi Ting, Wu Zhang, Xia Pi | ev36 / ev40 / ev44 / ev40, slot 2 on the field | everyone |

No closing line was dropped by the conversion. 56, 57 and 59 are silent for some characters by PS2 authoring.

#### 9.7.5 Fix: action 620 is action 30 (`ps2map.ACT_TWIN[620] = 30`)

- **The handler.** The PS2 620 handler `0x2C42B0` is the player-redirect prologue (`unit+766 & 8`, then the slot becomes the player's index), followed by the body of the PS2 action-30 case `0x2C19EC`, instruction for instruction:
  - slot 36 means the player, through the same static guard at `gp−0x757C`;
  - the killed-unit test on `arg 2`;
  - the same table at `0x377C90` and the same calls `0x29E9D0`, `0x29E660` and `0x33A510`.
- **The size is 3 dwords on both.** The data agree: PS2 51 ev15 pings `[620, 33, 0]` followed by `[30, 4/5/6/9/10/11, 0]` before "Yuan Shao's Forces are advancing!".
- **The old "unique handler, drop" reading (§1.4) is wrong.** It removed every minimap flash that the PS2 gives an officer the player may be playing: Gan Ning ×15 in Ru Xu Kou, and Jie Ting's four Shu generals ×12.
- **What is still lost:** the redirect, as for every twin.
- **Uses:** only the new PS2 files 51, 52, 53, 54, 56, 58 and 59 use 620. PS2 0-49 have none, so `merge_char_events.py` output is unchanged (03 rebuilt byte-identical to the installed `mods\scenario\03sn_e.bin`).

**Rebuild of all 13** (`ps2_to_pc.py`, default options, as `build_all.py` runs it). The six files without 620 are byte-identical to the installed ones: 51 `7347442d`, 56 `7240cc8e`, 58 `ae3c81cc`, 61 `f1aca06f`, 62 `506ab8c8`, 63 `b947ace1`. This includes the reproduced `PS2_ONLY_LOOK` (54) and `fix_act_waits` (57) changes, which are kept.

The seven changed files differ in sec 5 only. Each gains `[30, slot, flag]` exactly where the PS2 has `[620, slot, flag]`, and every other condition and action is unchanged (script-checked). `check_port.py` reports OK for all seven.

Output is in `extracted/port/scenario/events_fix/`. `tools/manifest.tsv` is updated.

| File | 620s | New md5 | Replaces installed md5 | Size |
|---|---|---|---|---|
| 52sn_e.bin (PS2 51 Guan Du) | 1 | `b88e0011670b2d0900f04e91b6de1c47` | `847a4467a662adbf07f51dc6a0ce4bd3` | 24,660 (+12) |
| 53sn_e.bin (PS2 52 He Bei) | 2 | `84901ad4160b0fd8b413c1177b4ec5e7` | `dbff64b0c18a5d3a8a1a81dddca8aea0` | 29,288 (+24) |
| 54sn_e.bin (PS2 53 Tong Gate) | 7 | `a2d048d2d4eef11393745a65962b656e` | `82486f0e0380af5bf97fc4f4c3a74383` | 32,944 (+84) |
| 55sn_e.bin (PS2 54 Cheng Du) | 1 | `325d4710b7c192a5cc4b95e2ed669c6f` | `a4c86ea254168fac5c7eaca6661d46bd` | 25,000 (+12) |
| 57sn_e.bin (PS2 56 Ru Xu Kou) | 15 | `13a38f3337d21c0d62b2d36b9d067e0e` | `be422125605d3991189ed42cc567b6cd` | 26,752 (+180) |
| 59sn_e.bin (PS2 58 Jie Ting Shu) | 12 | `5be70d5b6773e7ff444f4e12618419bd` | `a08e8cc3528ab8986e8e947554d7445f` | 26,448 (+144) |
| 60sn_e.bin (PS2 59 Xu Chang) | 2 | `e6d40f56f6f2b7bb98d07c5aaf70a156` | `55f8130abb795da885306989cf1d931a` | 22,516 (+24) |
| 53sn_e_early_yuan_xi.bin (opt-in §9.6) | 2 | `a007c653ae4340967e5936a1c8127d2d` | (not installed; was `23a4853f…`) | 29,384 |

**Install:** copy the seven `NNsn_e.bin` to `DW6 PC\mods\ps2\scenario\`.

**Expected in game:** the PS2's minimap flash on the officer for these messages and lines. Nothing else changes: no timing (action 30 does not wait), no conditions.
- Ru Xu Kou, Gan Ning: "Lead Gan Ning towards the docks", "Gan Ning has arrived at the docks", "The boats can't be launched…", "Prepare to launch", "set sail", "abandoned", "surprise attack" and his line in ev34.
- Jie Ting (Shu): officers 2-5 at ev23 / ev33 (msgs 7 and 15).
- Tong Gate: slot 2 at ev33, 56, 60 and 66.
- He Bei: slots 4 and 5 at ev41.
- Guan Du: slot 33 at ev15.
- Cheng Du: slot 3 at ev10.
- Xu Chang: slots 3 and 4 at ev31.

**Correction to §1.4 (720 / 740).**
- 720 `[720, slot, a]`: `a = 0` sets unit flag 0x4000 (`0x2992B0`, OR at +0x5C) and `a ≠ 0` clears it (`0x299290`). It also calls `0x28C020` / `0x28C040` with 0x10 on each squad the officer leads; by analogy that sets / clears a squad flag 0x10 [inferred, not read].
- 740 sets unit flag 0x100. Its case body has no sound call.
- No PC action writes these flags. Both stay dropped (PS2 55 only).

**Tests for the user.**
1. Ru Xu Kou as **Ling Tong** (Free Mode or his story). Expect:
   - his opening line (ev10);
   - the Gan Ning banter (ev12, when near Gan Ning);
   - "Whatever! Just hurry up already!" after the sail order (ev30);
   - "It's about time, Gan Ning…" after the surprise attack (ev36);
   - his duel line with Zhang Liao (ev48);
   - the closing line "We managed to pull through somehow…" if Gan Ning is alive at the victory.
   - If the closing line is missing with Gan Ning alive, Gan Ning did not count as back on the field after ev34 (§9.7.1 [med]).
2. To see the rockslide and Cao Cao's "What a mess…" / "The best way to counter a surprise attack…" exchange, keep at least three Wei officers alive until they march south after "forced south" (ev35). A fast run that kills them first gets the "Charge!" variant and an early arrival. That is the PS2 design.

### 9.8 Ru Xu Kou: is Ling Tong on the field when you play someone else? (2026-12-21) [high on data and code; nothing run]

User, in game: "Ru Xu Kou, if I'm not Ling Tong, then Ling Tong doesn't spawn in the stage and have dialogue? That's not how the Cao Pi versions of stages run."

**Verdict.**
- **He is on the field** for every character, on the PS2 and on the PC. He is **silent** unless you play him. That is the PS2 authoring of PS2 56. It is not a conversion bug.
- Slot 5 is an ordinary visible allied record (owner 0, dword 6 = 0), byte-identical in PS2 56 and the installed `57sn_e.bin` (dwords 0-11). No event hides, swaps or deploys it.
- The engine's only "story character" rule is the same on both machines. It acts only when the player's own character is listed in an allied slot (below). Lu Bu is not in the roster, so it does nothing.
- All six of slot 5's lines are gated on `C50(27, 0)` in condA, "player 1 is Ling Tong": ev10, 12, 30, 36, 48 and 51. So are his only minimap pings (`[30, 5, 0]`). Nothing else marks him for the player.
- **No change to the converter.** `C50` and every sec 1 flag are passed through unchanged in all 13 files (script check, PS2 vs installed): equal `C50` leaves, and sec 1 dwords 0-11 equal except the intended name and colour overrides in 54 (§1.1). Nothing was regenerated and `slot_fix/` was not created.

#### 9.8.1 How the engine handles the story character's own slot [high]

**PC.** `FUN_00430750` (sec 1 setup, called from the loader at 0x42A2FD) calls `FUN_0042fdd0` on the normal path.
- **The search.** For each human player (count at `[0x75C434]+0x1F0`), it calls `FUN_0042fd10(state, character [+0x8C], &slot, &index)`. That function scans the 36 sec 1 records (state+0x6C, stride 0x84):
  - only owner 0 (dword 1);
  - up to 10 (unit, job) pairs from dword 12;
  - for a unit equal to the player's character.
- **Not found.** It returns slot 0x50, and the caller skips to the next player (`cmp edi,0x50; jae 0x4302C1`). Nothing is changed.
- **Found as a slot's lead.** The two records trade places:
  - The player's record (unit 465) is saved (0x42FEEC). The found slot's record is copied over it (0x43000C). That record's lead becomes a stand-in, with the stand-in's name in dword 0.
  - The saved player record is then copied into the found slot, with a new position (0x430249-0x430268).
  - `FUN_00428e00` later finds unit 465 there and sets officer flag `+0x2FE |= 8` ("played by a human") and player `+0x98` = that slot. So **the player becomes slot 5**, and lines aimed at slot 5 are spoken by the player's officer. That is why `[10, 5, line]` works for a Ling Tong player.
  - **Open: where the orders go.** After the swap the stand-in holds the player's old slot 0/1. The PS2 6x0 prologue rewrites a human-held slot to 0/1 (§1.4), so on the PS2 the order for "Ling Tong" may go to the stand-in, not to the human. The PC has no prologue, so there the order goes to slot 5, which is then the human's own officer (what the PC handlers do with a human-held slot was not read). §1.4's "targets the human player's unit" needs review. This affects only a Ling Tong or Gan Ning player.
- **Found as a squad member.** `FUN_0042fca0` refills that pair.
- **The stand-in.** It is sec 2 dword 0 (player 1) or dword 1 (player 2), read at state+0x12FC, just after sec 1. It is used if it is a unit 0-40 or 41-331; otherwise, and for a third player, it is unit 345 (Lieutenant). Ru Xu Kou: Zhu Zhi (PC 138) and Han Dang (90). PS2 56 has the same ids before the +2 shift: 140 and 92.

**PS2 twin.** `0x2A9400` is `FUN_0042fdd0`:
- the player count at `[gp−0x75D4]+0x1F0`, and the character at `+0x8C`;
- the finder `0x2AA130`: same 36 × 0x84 scan, same 10-pair inner loop and clamp (0x1D4). The owner is passed in `a2` (0 from the caller) instead of hard-coded;
- the same not-found exit (`sltiu at,a0,0x50` → `0x2AA0D0`);
- the same stand-in rule: 0x15B (PS2 347 = PC 345) or the table at `+0x12FC`, with the bounds shifted by 2;
- the same record copies.

The PS2 also stores the found slot per player at `[gp−0x75A4]+0x73A08`, presumably what the 6x0 redirect prologue reads (§1.4) [inferred]. The function before it, `0x2A9260`, is the twin of the random-officer filler `FUN_004303b0` (unit 0x14D = PS2 333 = PC 331).

**Other rules checked, none applies to slot 5.**
- `FUN_00429930`, the start-of-battle spawn loop (`FUN_00524250` per slot), skips only a slot whose lead is `[0x75C434]+0x19C` when `+0x1F0 == 1`. That field is player 2's +0xA4, the 0x1D2 (466) written at 0x429CD3, so the loop drops the player-2 slot in a one-player game. It is not a character test.
- `FUN_005241e0` (the spawn's arg 5 = 3) only counts the slot's squads by job.
- The officer bitsets of actions 460/470/590 take a unit id, not a slot.
  - PS2 56 sets only unit 21 (Cao Ren, ev64/65), never 27.
  - Across PS2 50-62 none of them names a story character's own unit (`bits.py` census).
  - The readers of the 460/470 sets (+0x6BE40 / +0x6BE6A) were not decoded; the column "on the field" below relies on that census.
- **PS2 spawn loop** `0x2AFD20` is `FUN_00429930`, check for check:
  - per slot, an invalid-record test (`0x2AAA10`), then the lead unit (`0x2AA760`/`0x2AA450`);
  - the skip `+0x1F0 == 1 && lead == +0x19C` (P2 placeholder; `0x298F80` marks it);
  - otherwise the spawn `0x2A38A0` with the same constants as the PC call (1, 3, 0x80);
  - 36 slots (`sltiu v0,s1,0x24`).
- PS2 56 also orders slot 5 at battle start with no character test: ev5 `[710, 5, 3]`, ev8 `[660, 5, …]`, and again in ev40 and ev42.

**Runtime evidence.**
- The DLL logs no per-slot spawn line, so the logs can neither show nor rule out Ling Tong on the field.
- They do confirm the gate: the 04:45 run in `dw6overhaul.log` (p1 = 27) fired `10 5 line 0`, `line 3`, `line 10` and `line 13`, and after the victory `line 29` at 7:56. No other run in the four files has a slot-5 line (`grep '10 5 line'`). The three remaining Lu Bu runs are `.log.1` 03:37, `.log.2` 03:09 and `.log.3` 02:36; the files have rotated since §9.7, which cites them under other names.
- That run also passes §9.7.5 test 1 except ev48 (the Zhang Liao duel line, which needs slot 5 within range of slot 12).
- `line 29` is ev51's closing line, which needs `C80(4, 0)`. So Gan Ning did count as on the field after ev34's warp, which settles the [med] in §9.7.1.

**User check.** In Free Mode as anyone but Ling Tong, Ling Tong should be on the field from the start:
- at (25,500, 61,500), 6,000 units from the player's start (25,500, 67,500);
- moving under the opening order of ev8 (empty condition, so it runs at the start);
- listed among the allied officers.

If he is really missing, that is a new engine question. The scenario data cannot explain it.

#### 9.8.2 Why Cao Pi's stages feel different [PS2 design, high]

Events with a line (action 10/20) spoken by a playable character's own slot, in the PS2 files (PC = PS2 + 1). The script is branch-aware:
- **everyone**: the line has no test on that character.
- **story player only**: the line needs the player to be that character, either in condA or as the selected branch.
- **others only**: the line needs the player not to be that character.

| PC (PS2) | Battle | Character, slot | On the field for others | Everyone | Story player only | Others only |
|---|---|---|---|---|---|---|
| 51 (50) | Jiang Dong | Taishi Ci, 3 | yes (hidden; ev1 `[450, 3, 0]` reveals him when no player is Taishi Ci) | 4 | 2 | 0 |
| 52 (51) | Guan Du | Zhang He, 33 | yes | 1 | 6 | 1 |
| 53 (52) | He Bei | **Cao Pi, 2** | yes | **13** | 1 | 0 |
| 54 (53) | Tong Gate | Ma Chao, 2 | yes | 11 | 2 | 2 (ev33, ev56 have a line both ways) |
| 56 (55) | Jing | Yue Ying, 4 / Ma Chao, 5 | **no**: hidden and never deployed (no 200/210/450/640/650 on slots 4/5) | 0 / 0 | 3 / 3 | 0 / 0 |
| **57 (56)** | **Ru Xu Kou** | **Ling Tong, 5** | **yes** | **0** | **6** | **0** |
| 58 (57) | Jie Ting (Wei) | Zhang He, 3 | yes | 4 | 0 | 0 |
| 59 (58) | Jie Ting (Shu) | Ma Chao, 6 | yes | 0 | 7 | 0 |
| 60-62 (59-61) | Xu Chang, Shi Ting, Wu Zhang | **Cao Pi, 2** | yes | **9 / 2 / 4** | 0 / 1 / 1 | 1 / 0 / 0 |
| 62 (61) | Wu Zhang | Zhang He, 5 | yes | 0 | 2 | 0 |
| 63 (62) | Xia Pi | Taishi Ci, 6 | yes | 0 | 1 | 0 |

- In his stages Cao Pi is slot 2, his force's commander, and the story runs through him. His lines play for everyone, and his closing lines test "slot 2 on the field" (`C80(2, 0)`, §9.7.4).
- Ling Tong at Ru Xu Kou is a sub-officer: Sun Quan (slot 2) commands and Lu Meng (slot 3) carries the plan. All his lines are his story's private lines.
- Ma Chao at Jie Ting (Shu) is authored the same way.
- Jing goes further: its two story slots exist only to receive the player.
- **Stock PC, for comparison** (50 files; the 531 come from a first pass that was not branch-aware, which makes no difference for lines with no test at all): 531 events with a line by a playable character's own slot are "everyone" and 18 are "story player only".
  - No stock officer has more than two story-player-only lines. Examples: PC 33 slot 6 and PC 19 slot 4 (Gan Ning) have two; PC 39 slots 4 and 6 have one each.
  - PC 42 pairs each such line with an "others only" variant.
  - So the user's expectation matches the PC's style, not PS2 56's.

#### 9.8.3 Condition 50 is "player is X", not "X on the field" [high]

- `C50 [50, neg, char, who]` reads the played character: PC `FUN_0053bb20`, `[0x75C434]+0x8C` / `+0x184`; PS2 helper `0x2C9690`, `[gp−30164]+140` / `+388`, the same code (`scenario_char_variants.md` §1.1).
- "On the field" is `C80 [80, neg, slot, 0]` (`flags & 7 == 0`, §9.7.1). Both PS2 forms appear side by side in PS2 56, so the PS2 authors chose the player test. For example ev51 is `AND[C0(50, 1), C50(27, 0), C330, C80(4, 0)]`: Ling Tong played, Gan Ning on the field.
- The converter copies C50 and C80 unchanged, and PC and PS2 read them the same way. The mapping is right.

#### 9.8.4 If Ling Tong should speak for everyone (option, not built)

- **Ru Xu Kou (PC 57).** In ev10, 12, 30, 36, 48 and 51, replace the leaf `[50, 0, 27, 0]` with `[80, 0, 5, 0]` ("slot 5 on the field"). That is the Cao Pi pattern.
  - When the player is Ling Tong, slot 5 is the player (§9.8.1), so the test stays true for him, and nothing changes for a Ling Tong player.
  - For everyone else he then gets the opening line, the Gan Ning banter, "Whatever! Just hurry up already!", "It's about time, Gan Ning…", the Zhang Liao duel line, the closing line, and his minimap pings.
  - The texts read correctly from an allied officer.
  - Review by hand:
    - ev12 also requires "no player is Gan Ning" (`[50, 1, 8, 2]`) and Gan Ning within range of slot 5 (`C100(5, 4, 10, 1)`). Keep those.
    - ev48 is the slot 5 to Zhang Liao (slot 12) distance; keep it.
    - Sun Quan gets no closing line either way.
  - It would be a post-pass in `ps2_to_pc.py` behind a flag, like `--early-yuan-xi` (§9.6), writing a separate file. The installed default stays PS2-faithful.
- **Jie Ting (Shu) (PC 59), Ma Chao slot 6.** The same idea, but it needs more reading. ev29 and ev44 pick their branch on Ma Chao in condB. ev35 and ev39 also test the distance from slot 6 to slots 2 and 14.
- **Jing (PC 56).** Slots 4 and 5 would first have to be deployed for other players, as Jiang Dong's ev1 does for Taishi Ci: `[450, slot, 0]` at battle start under `[50, 1, 40, 2]` / `[50, 1, 30, 2]`. Only then could their lines be opened up. This changes the battle, so it is a design decision.
