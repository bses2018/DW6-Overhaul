# Character-specific scenario content (PS2 → PC merge)

Static analysis only, 2026-12-12; updated 2026-12-13 with the hand merge of 16, 19, 23, 27, 29, 33, 36 and 44 (§3.4) and the officer-KO stand-in for PS2 630/340 (§4.1). All 16 rows now build with 0 MANUAL items. Nothing was run in the game. "Confirmed" means read in the PC decomp, in PS2 MIPS, or checked over all 50 PC and 63 PS2 scenario files. PC addresses are `DW6_WIN.exe` VAs; PS2 addresses are `SLUS_217.74` VAs (file offset = VA − 0x100000 + 0x800). Event format and opcode sizes: `docs/re/scenario_port.md` §1.4.

## 1. How an event tests the player character (task 1)

### 1.1 Condition 50 = "player is character N" (confirmed)

| | PC | PS2 |
|---|---|---|
| Dispatcher case | `FUN_0053ce60` case 0x32 → `FUN_0053bb20`, record size 4 dwords | `0x2C6610` compare chain, case 50 at `0x2C6948` → helper `0x2C9690`, `s2 += 16` |
| Player-1 character | `[DAT_0075c434] + 0x8C` | `[gp−30164] + 140` |
| Player-2 character | `[DAT_0075c434] + 0x184` (= +0x8C + 0xF8, the next player record) | `+388` |

Record: `[50, negate, character_id, who]`.
- `character_id` is the **character id 0-40** (Ma Chao = 30), not a `unittype` id and not a scenario slot. So it needs **no remap** PS2 → PC (character ids < 41 are identical; see `scenario_port.md` §1.1).
- `who`: 0 = player 1 is N, 1 = player 2 is N (result 3 = true / 0 = false). `who` ≥ 2 returns a **per-player mask**: bit 0 if player 1 is N, bit 1 if player 2 is N.
- The field is written by `FUN_00429c40(p1, p2)` (`+0x8C = p1` if `< 0x2A`, `+0x184 = p2`). Its callers pass the game state's `+0x69C`/`+0x6A0` (player 1/2 character; `stages.md` §1). So the test is on the **character actually played, in every mode**. It does not look at the Musou row or the mode: a Cao Pi line in scenario 3 also fires when Cao Pi is picked for scenario 3 in Free Mode.
- The PS2 helper `0x2C9690` is the same code: `lw a3,-30164(gp)`, compare `a1+8` with `+140`, then `+388`, `slti a2,2`, the same `sllv` mask path.

### 1.2 The event's two branches (confirmed; not in the earlier docs)

`FUN_005413f0` evaluates one event:
1. condA (header +8) is the **trigger**. If its result is 0, nothing happens this frame.
2. condB (header +0xC) is the **branch selector**. With `r = condA & condB`: if `r ≠ 0`, run actA (header +0x10/+0x14) for the players in `r`; else run **actB** (+0x18/+0x1C) for the players in condA's result.
3. `FUN_00541630` picks the player index (lowest set bit of the mask; that is the 0/1 many actions take as their first argument) and sets the event's **done bit** in `[DAT_0075c4f0]+0x1984` (bit = event header dword 0). Condition 0 `[0, neg, event, value]` (`FUN_0053b940`) tests that bit.

An empty AND (`[99998, 0, 0, 0]`) is true. So a PC event with an empty condB always runs actA, and the PS2 can add a character-specific **else branch** to it by setting condB = `[50, 1, 22, 0]` ("player 1 is *not* Cao Pi") and filling actB. Scenario 3 uses exactly this (§3).

The typical start-of-battle pair `A = AND([40,0], [50,0,X,2])`, `B = AND([50,0,X,0])` means "if either player is X: actA with player index 0 if player 1 is X, else actB with player index 1".

### 1.3 PC already branches on the player (confirmation)

- **Yi Ling, scenario 33 (Wu side; Zhou Yu ch6, Lu Xun ch4).** Events 9-17 (prio 7000, `[40,0]` = battle start) require `[50,0,5,0]` (player 1 is Zhou Yu) and run action 280 `[280, slot, unit]`, which swaps the officer in a scenario slot. For example event 10 does `[280,2,28]`, putting unit 28 (Sun Ce) in slot 2. Event 30 (`[50,0,5,0]` and `[50,0,28,1]`) is Sun Ce's line "Zhou Yu, Quan, everyone. Let's go!…". Event 29 (`[50,1,5,0]`, not Zhou Yu) is the normal opening line (voice 03506). This is the "Sun Ce is alive for Zhou Yu" variant. It is **inside the shared scenario**: 33 is also Lu Xun's chapter 4. Scenario 34 is the Shu side, a different file.
- **Hu Lao, scenario 1.** Event 1 `A = [50,1,5,0]` (not Zhou Yu) → `[470,3,0]`.
- **Gating by condition 50 is everywhere.** All 50 PC and 63 PS2 files use it (tally: `[50,0,X,2]`/`[50,0,X,0]` pairs in nearly every file).

Mechanism 1 (a separate scenario per story, for example 33 vs 34) and mechanism 2 (condition 50 inside one file) coexist. Most stories differ only by mechanism 2.

### 1.4 Other player-sensitive tests (checked)

| Condition | Handler | Meaning | Use |
|---|---|---|---|
| 190 `[190, neg, killer, victim]` | `FUN_0053bbe0` | the officer in slot `victim` was defeated by slot `killer`; `killer` = 36 means "by a human player" (player record +0x98) | PC 1, 6, 8, 23, 28, 37, 40; for example PC 8 `[190,0,6,15]` = Guan Yu defeated Yan Liang, PC 23 event 41 (victim slot 12 = Zhang Liao). PS2 also adds it to 15, 27, 35, 36, 54, 61. Both arguments are slots, so the merge remaps both. Not a character test. |
| 60 `[60, neg, k]` | `FUN_0053bb70` | a bit test over the player records (`+0`/`+4` 64-bit mask, stride 0xF8) | end-of-battle checks; not character-specific |
| 0 `[0, neg, event, v]` | `FUN_0053b940` | event `event` has (v = 1) / has not (v = 0) run (done bit) | event-id reference (see §1.5) |

No condition reads the Musou row or the mode (40 is constant true, 330 sets a flag byte at +7000 and is true).

### 1.5 Event ids, queues and limits (confirmed)

- **Two kinds of event-id reference.** Condition 0 tests the done bit. **Action 150 `[150, event]`** re-arms an event: `FUN_0053dd70` pushes the id into a 32-entry ring at `[DAT_0075c4f0]+0x1A24`, and `FUN_005419e0` pops it, clears its done bit and queues the event again. Action 150 is missing from `scenario_port.md` §1.3. It does not matter there, because whole files are converted with their ids unchanged. It does matter for any merge that moves ids. Across the 45 aligned pairs, 150 arg 1 tracks the event-index shift 78 times; no other argument does so beyond chance.
- **Event id = table index** in all 113 files (header dword 0 = position). The suspend-save restore `FUN_00541c30` (called from `FUN_00546910`) and `FUN_005419e0` index the offset table by id, so keep this invariant.
- **Three queues, 128 events each.** `FUN_00546990` (called from the scenario loader at 0x429E26) relocates each event and queues it by priority:
  - prio ≥ 7000 (0x1B58) → the queue at +0x1088;
  - 6000-6999 (0x1770) → +0x850;
  - < 6000 → +0x18.

  Each queue is initialised with `mov eax,0x80` (at 0x5466E5, 0x546702 and 0x54671C), then a call to `FUN_0049c380`, which stores 128 as the capacity (queue +0x810). `FUN_00541d60` compares the count (+0x814) with it and **silently drops** the event when the queue is full. PC 13 has exactly 128 events in the 6000 band, which is the cap. The merge tool checks the cap per band.
- **256-event hard cap.** The done-bit set is `+0x1984` = `+0xC4` of the timer/event object at `+0x18C0`. It is 8 dwords (cleared in `FUN_005417c0`), followed by the ring storage at `+0xE4`. So event ids must be < 256. The largest shipped file is PC 13 with 191 events; PS2 13 has 193.
- **Same-priority order.** `FUN_00541d60` inserts after all events of equal or higher priority, so within a band the order is the file order. Events appended at the end are evaluated after all PC events of the same priority.

## 2. The PS2 character content, per scenario (task 2)

### 2.1 Method

`tools/scenario/merge_char_events.py` (§3.2) aligns each PS2 shared scenario to the PC one and classifies every difference:
- **Conversion first.** PS2 events are converted to PC ids and opcodes (the `ps2_to_pc.py` policy).
- **Slot map.** The PS2 renumbered sec 1 slots in several files (0: PS2 3/4/5 = PC 5/6/7; 10: PS2 16-26 = PC 15-25, because the PS2 inserted a hidden Xu Zhu at 15; 16 and 29: many). So each PS2 slot is matched to a PC slot, in this order:
  1. same index, same lead officer and owner;
  2. same index, same position (dwords 9/10) and owner: a re-cast role;
  3. any free PC slot with the same position and owner;
  4. any free PC slot with the same lead officer and owner.

  A **hidden** PS2 slot with no match becomes a new slot in an empty PC record. Anything else is unmatched, and gated content that uses it becomes MANUAL. All slot arguments of the PS2 events are rewritten through the map before alignment.

  **Fix (2026-12-13).** Rules 1 and 4 used to pass the PC lead officer (sec 1 dword 12) through the PS2→PC unit map too, so a PC lead whose id has a different meaning on PS2 never matched. The PC side is now compared raw. The eight clean outputs (0, 3, 10, 14, 15, 26, 34, 35) were byte-identical before and after the fix. Slots fixed by a per-scenario override (§3.4) are assigned before the rules.

  **Which arguments are slots (`SLOT_ARGS`).** Read in code: actions 430 (`FUN_0053e1c0`), 440 (`FUN_0053e250`), 450 (inline in the action switch) and 490 (`FUN_0053ec90`) index the per-slot table at `+0x33C34`, stride 0x84, by argument 1; action 480 and condition 190 index the 0xF8-stride officer table. The rest is inferred from argument ranges. **Validated on data:** over the aligned pairs of all 16 files, for every (opcode, position) the raw PS2 value was compared with the PC value. In 135 cases, positions in `SLOT_ARGS` differ raw and agree after the map (220/1 ×47, 30/1, 440/1, 280/1, C80/2, 560/1, 430/1, 490/1, …). The only positions outside `SLOT_ARGS` that the map would "fix" were 430/1 and 490/1 (since added; 13 hits, no counter-cases) and 430/4 (2 hits against 23 counter-cases; it is the facing angle in code). Action 220 positions 2, 3, 7, 9 and 10 have 3-52 counter-cases each and no hits, so they are not slots. Only one mapped value broke a raw-equal pair, in the re-authored 29 (220/1, PS2 slot 7 → PC 4). Before this check, 0's merged event 82 had `[450,6,0]` unmapped (PC slot 6 is Dian Wei); it now reads `[450,3,0]`.
  **sec 1 records hold no slot references:** the relocated pairs of 0 and 10 differ only in the unit dwords (12-18), never by the slot shift.
- **Alignment.** `difflib` on normalised events: strings as text, event refs as wildcards, units remapped. Inside replaced blocks, pairs are made by order-preserving similarity ≥ 0.6.
- **Pair check.** A pair is "doubtful" if the event refs of the PS2 side, mapped through the alignment, are not refs of the PC side. Pairs forced by an override (§3.4) are exempt.
- **Unpairing (2026-12-13).** A pair is split again, and the PS2 event becomes a candidate new event, when the PS2 trigger is false for every other character but the PC trigger is not. The exception is a pure restriction, where the PS2 trigger equals the PC trigger once the gate is evaluated for the character. Example: in 16, PS2 28/29/32/56 are Ling Tong/Yue Ying-only events that `difflib` had paired with ungated PC events 33/35/59/93.

Full per-scenario output: `extracted/port/text/char_variants_report.txt`, regenerated 2026-12-13 with `survey 0 3 10 14 15 16 19 23 26 27 29 33 34 35 36 44 --verbose`. It lists every applied event, child, branch, string and slot, every decided item with its reason, and every ignored ungated difference.

**Only the 16 Musou scenarios carry character content.** Over scenarios 0-44, the PS2 adds content gated on the six ids only in 0, 3, 10, 14, 15, 16, 19, 23, 26, 27, 29, 33, 34, 35, 36 and 44. That is exactly the set of shared scenarios in the PS2 Musou rows 17-22 (ELF 0x2AFD10; `stages.md` §5). No other scenario has an unmatched or modified gated event. The PC already gates on these ids in places (they are Free Mode characters on PC; for example PC 15 has the `[50,0,20,2]` start pair for Zhang He), and those PC gates align 1:1 with the PS2's.

### 2.2 Table

Column notes:
- **new**: PS2 events taken whole, appended after the PC events.
- **patched**: PC events that get a gate child, an else-branch or a new-slot action.
- **slots**: sec 1 records copied, as PC record ← PS2 record. Each is empty on PC and hidden on PS2 (dword 6 = 1, off the field until a gated event spawns it). Relocated PS2 slots (§2.1) are not copied; their arguments are remapped.
- **strings**: sec 6 / sec 8 entries appended. All the appended dialogue lines lose their PS2 voice id (§4.3).
- **MANUAL**: gated PS2 content the tool does not apply and no override decides (needs a hand port). 0 in every row since 2026-12-13.
- **decided**: items that would be MANUAL but are settled by the override table, with the reason printed in the report (§3.4).
- **ungated**: PS2-only events without a character gate, left out.
- **slot warn**: slots used by merged content that hold a different officer on PC and PS2 (same role and position, re-cast).
- **fidelity**: merged events that, played as the gated character, do not behave like their PS2 event in the character-specific part (§3.3).

The merge of every row builds with 0 errors. Figures as of 2026-12-13 (`extracted/port/scenario/merge_NN.bin`). The PS2 event counts of 29 and 34 include the 17 helper events of the officer-KO ladder (§4.1: 16 steps and a latch), which are also counted as new. "matched" includes the pairs forced by an override.

| Scn | Musou user (PS2) | events PC / PS2 | matched | new | patched | slots | strings msg / dlg | MANUAL | decided | ungated | doubtful pairs | bands ≥7000 / 6000s / <6000 | slot warn | fidelity |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | Taishi Ci | 82 / 89 | 82 | 7 | 0 | 3 ← 6 | +0 / +4 | 0 | 0 | 0 | 0 | 20 / 20 / 49 | 0 | 0 |
| **3** | **Cao Pi** | 55 / 61 | 55 | 4 | 9 | 30 ← 30 | +3 / +10 | 0 | 0 | 2 | 0 | 9 / 19 / 31 | 5 | 0 |
| 10 | Taishi Ci | 71 / 79 | 71 | 6 | 4 | 26 ← 15 | +1 / +6 | 0 | 0 | 2 | 0 | 14 / 35 / 28 | 0 | 0 |
| 14 | Yue Ying | 190 / 190 | 179 | 4 | 0 | – | +0 / +6 | 0 | 0 | 7 | 6 | 8 / 124 / 62 (194 events) | 0 | 0 |
| 15 | Zhang He | 142 / 120 | 112 | 3 | 1 | – | +1 / +6 | 0 | 0 | 5 | 2 | 15 / 86 / 44 | 0 | 0 |
| 16 | Ling Tong, Yue Ying | 172 / 134 | 67 (incl. 1 forced) | 8 | 6 (3 by hand) | – | +1 / +8 | 0 | 7 | 56 | 5 | 36 / 82 / 62 | 2 | 0 |
| 19 | Ling Tong | 58 / 65 | 58 | 5 | 2 | – | +0 / +7 | 0 | 0 | 2 | 0 | 17 / 15 / 31 | 0 | 0 |
| 23 | Taishi Ci, Ling Tong | 72 / 78 | 72 | 6 | 2 | 28 ← 28 | +1 / +5 | 0 | 1 | 0 | 0 | 11 / 34 / 33 | 0 | 0 |
| 26 | Zhang He | 59 / 66 | 59 | 5 | 1 | – | +1 / +5 | 0 | 0 | 2 | 0 | 10 / 35 / 19 | 0 | 0 |
| 27 | Ma Chao, Yue Ying | 73 / 91 | 73 | 14 | 3 | 30, 31 | +2 / +10 | 0 | 2 | 4 | 0 | 10 / 49 / 28 | 2 | 0 |
| 29 | Cao Pi, Taishi Ci, Ling Tong | 114 / 103 + 17 | 38 (incl. 4 forced) | 41 (24 + 17 helpers) | 10 (1 by hand) | – | +2 / +20 | 0 | 15 | 35 | 0 | 18 / 66 / 71 | 2 | 0 |
| 33 | Ling Tong | 103 / 113 | 103 | 6 | 3 | – | +1 / +7 | 0 | 0 | 4 | 0 | 24 / 37 / 48 | 1 | 0 |
| 34 | Ma Chao | 102 / 113 + 17 | 102 | 23 (6 + 17 helpers) | 0 | – | +4 / +8 | 0 | 0 | 5 | 0 | 13 / 52 / 60 | 1 | 0 |
| 35 | Zhang He | 47 / 53 | 47 | 4 | 0 | – | +2 / +5 | 0 | 0 | 2 | 0 | 6 / 16 / 29 | 0 | 0 |
| 36 | Yue Ying | 50 / 61 | 49 | 7 | 3 | – | +3 / +8 | 0 | 0 | 5 | 0 | 8 / 11 / 38 | 1 | 0 |
| 44 | Yue Ying | 99 / 109 | 96 | 7 | 2 | – | +1 / +9 | 0 | 1 | 6 | 0 | 16 / 57 / 33 | 0 | 0 |

The fidelity check now reports 0 differences in every row. The edits the PS2 made for everyone and that the merge keeps as PC are listed per character in the `merge` output ("PS2-wide edits kept as PC"): 16 (PC 87, 117), 23 (PC 53, Taishi Ci), 27 (PC 22, Yue Ying) and 29 (PC 70, 84, 88, 93, 94, 95, 97).

The PS2 Musou rows also use 50-62. Those are separate files: seven are converted by `ps2_to_pc.py`, and six need new maps.

### 2.3 Three groups

This section describes the state before the 2026-12-13 hand merge. §3.4 gives the resolution of every item named here.

1. **Clean (automatic merge is complete):** 0, 3, 10, 26, 34, 35, and 15 except for its two doubtful pairs. Here the PS2 is the PC script plus character edits (in 0 and 10, also renumbered slots; §2.1). Caveat for 34: Ma Chao's officer-KO chain uses PS2-only ops (§4.1, now a stand-in).
2. **Mostly clean, a few manual items:** 14 (6 doubtful pairs, 194 events), 19, 23, 27, 33, 36 and 44. Typical MANUAL cases:
   - a gate inside an OR, so the trigger changes for everyone (19 event 32);
   - PS2 dialogue inserted into an ungated branch (23 event 58: `[30,6,0]`, `[10,6,12]`);
   - start-of-battle setup changed for all (33 event 7: `[450,33,1]`, `[470,…,1]`; 44 events 4 and 7);
   - condition groups whose shape differs (27 events 17/18/25).
3. **Re-authored on PS2: hand port, or take the PS2 file:** 16 and 29.
   - **16 (Chi Bi, allied side).** Only 70 of 134 PS2 events align. The PS2 rewrote the altar/prayer sequence: its events 41, 54 and 60-64 have no PC twin, and the Yue Ying content is woven into that sequence (event 48 has `AND([50,0,40,0], OR(…))` as one alternative of a shared trigger).
   - **29 (Fan Castle).** Only 38 events align, and 23 PS2 slots have no PC counterpart.
   - **Different lineages, not PS2 cuts.** The PC versions of 15-17 carry many more gimmick and re-arm actions (16: +25 action 570, +25 action 150, +66 action 300; 15: +23 action 570, +36 action 150). So the PC Chi Bi/Fan scripts were extended separately (inferred: probably the 360 lineage).
   - **What the tool merged here.** For 16 it merges only the 3 self-contained Yue Ying/Ling Tong events and 1 patch. For 29 it merges 14 events and 4 patches. It reports the rest (17 and 40 MANUAL items).

### 2.4 Scenario 3 (Cao Pi, Xia Pi), complete list

All gates are `[50, *, 22, *]`. Event numbers are PS2 → merged PC.

| PS2 | Merged | Kind | Content |
|---|---|---|---|
| 22 | 22 | else-branch | condB `[50,1,22,0]`; actB: player line "We shall put an end to Lu Bu here at Xia Pi. All units, start your advance!" (PS2 voice 03681) |
| 23 | **55** | new | A: battle start and P1 is Cao Pi. B `[50,1,0,1]` (P2 is not Xiahou Dun): "Those of you at the main camp, remain vigilant." (03682) and message "Take care that Xiahou Dun is not routed!". Else (P2 = Xiahou Dun): message "…Xiahou En…". |
| 30 | 29 | else-branch | gate opened: "So the gate has opened… All units, enter the castle…" (03683) and the same 9 unit orders |
| 31 | 30 | else-branch | Yuan Shu arrives: "Yuan Shu… You are a fool to have joined Lu Bu…" (03684) |
| 33 | **56** | new | Cao Pi only, after PC event 31: spawn slot 30 (`[200,30]`, hidden squad led by unit 300 Lu Qian), message "More of Cao Cao's soldiers have come out of hiding!", Yuan Shu: "What?! How did they know I would be here?!" (03685), order slot 30 to attack |
| 10 | 10 | new-slot action | `[440,30,1]` (per-slot value 0-8, `FUN_0053e250`) for the hidden slot 30 |
| 39 | 37 | else-branch | Lu Bu leaves his base: "Hmph… He has left his camp unguarded…" (03686), "Assault the enemy main camp…" (03687) |
| 40 | 38 | condA child | `AND([50,1,22,0])`: the PC "camp taken" event is skipped for Cao Pi… |
| 41 | **57** | new | …and replaced by "The enemy's main camp has fallen…" (03688) and "Everyone, focus on Lu Bu…" (03689) |
| 42 | 39 | condB child | `AND([0,0,57,0])`: Lu Bu's "You think that is going to stop me?!" also waits for Cao Pi's event 57 |
| 43 | 40 | condA child | Lu Bu's "Diao Chan!" rage event is skipped for Cao Pi |
| 45 | 42 | condA child | "Lu Bu has been defeated! Victory is ours!" (Xiahou Dun) is skipped for Cao Pi… |
| 46 | **58** | new | …and replaced by "Lu Bu… in the end, all your bluster was nothing more than the empty yapping of a foolish dog." (03690) |

Strings appended: sec 6 [14]-[16], sec 8 [17]-[26]. sec 1 record 30 is copied from PS2 (owner 0; unit 300 Lu Qian ×9 plus two squads of unit 358 ×9; dword 6 = 1, hidden).

Left out (ungated PS2 edits):
- PC event 0 keeps `[570,1]` (PS2 removed it);
- PC event 32 keeps `[30,23,0]`;
- PS2 59/60 are the PS2-wide "challenge officer" pair: Zhang Liao (slot 15) says "I'm hoping for a challenge!" (voice 04102), with item `[480,15,16]`, `[600,15,9]` and `[590,3,1]`. Nearly every PS2 scenario appends such a pair (for example PS2 1 events 161/162 for Lu Bu, voice 04126). It is a PS2 feature for all characters, not character content.
- PS2 roster edits in sec 1 and sec 2.

**Slot identity.** Merged orders address slots 9, 11, 12, 25 and 27, which hold different officers on PC and PS2:

| Slot | PC | PS2 |
|---|---|---|
| 9 | Yu Jin | Jiang Gan |
| 11 | Yue Jin | Dong Chao |
| 12 | Cao Hong | Cao Chun |
| 25 | Lei Bo | Yuan Yin |
| 27 | Yue Jiu | Han Yin |

No merged line names these officers, so only "who receives the order" changes. Sec 2 dwords 0-1 (the named units) are PC Xun You / Cao Xiu vs PS2 Xiahou En / Xue Ti, so the "Xiahou En" message of event 55 (2-player only, with P2 = Xiahou Dun) may name an officer the PC file does not field. Edit its text if that matters.

### 2.5 Are other characters and Free Mode affected?

- **The new characters, in any mode.** Condition 50 reads the played character, not the mode (§1.1). The merged content therefore fires for Cao Pi in Free Mode too, exactly as on PS2. It does not depend on a PS2 Musou row existing on PC.
- **Everyone else.** The merged file is behaviour-identical to the PC file for every other character. The tool proves this statically (§3.3, the reduction check). The only additions they meet are inert: hidden slots that nothing spawns, `[440,30,1]` on such a slot, and appended strings.
- **What the PS2 changed for everyone** (left out by design, listed as "ignored" in the report):
  - the challenge-officer pairs;
  - sec 1/sec 2 roster swaps to generic lieutenants;
  - balance numbers;
  - in 16 and 29, the rewritten shared scripts.

## 3. Merge design (task 3)

### 3.1 Decision: PC file as the base, append and patch; never swap the PS2 file in

The data supports the "PC + character content" approach for 14 of the 16 scenarios. In those 14 (all but 16 and 29), at least 94 % of the PC events align (100 % in nine of them), and the PS2 mostly adds. A wholesale swap would lose PC-only content: PC 15/16/17 gimmick scripts, PC events missing from PS2 (2: 41, 10: 34, 36: 26, 44: 69-71), and PC balance.

The PS2 adds character content in three forms. The merge reproduces each one:

1. **New gated events** are appended after the PC events, so PC ids stay stable. Their condition-0 refs and action-150 refs are remapped through the alignment (PS2 id → PC id, or → the new id). A new event is taken only if:
   - its trigger condA reduces to false for every other character, and
   - every event it refers to is matched or taken (fixed point).
2. **Patches to matched PC events:**
   - **Gate children**, added at their PS2 position in a top-level AND of condA or condB. Accepted only if the child reduces to true for the others, for example `AND([50,1,22,0])`, or "new event not done" (`[0,0,new,0]`).
   - **An else-branch.** When PC condB and actB are empty and the PS2 condB is gated:
     - if the PS2 condB is true for the others and the PS2 actA equals the PC actA, take condB and actB;
     - if it is false for the others and the PS2 actB equals the PC actA (the swapped form, for example PS2 15 event 66), take condB, set actA = the PS2 actA, actB = the PC actA.
   - **Actions inserted by the PS2 whose actor (argument 1) is a new slot.**
3. **Data the content needs:**
   - **sec 1 records.** Only a PS2 slot that the slot map (§2.1) marks as new is copied: hidden on PS2 (dword 6 = 1) and with no PC counterpart. It goes into an empty PC record (the same index if that is free), with the unit remap, and every slot argument that names it is rewritten. The tool checks that no PC event uses the record. Visible PS2 records are never copied, because a visible record with no counterpart would put an extra officer on the field for everyone. Dword 6 = 1 means "off the field until revealed": 230 of 236 PC records with dword 6 = 1 are spawned by `[200,slot]`, and every spawned one has it. The others are addressed by 210 or 450 instead (PC 7 slots 4-6). The copied records of 0 (PC 3 ← PS2 6, Sun Ce) and 27 (30, 31) are of that kind: their gated events use `[450,slot,0]` and `[440,slot,1]`, not 200. One PC record (46 slot 35) is hidden and addressed by no action at all, which is the precedent for a copied record staying inert for other characters.
   - **Strings**, matched to the PC table by text, else appended. sec 7/9 bits are set for the appended referenced entries.

Anything else is listed as MANUAL (gated) or ignored (ungated) and left as on PC.

**Why append, not insert at the PS2 position.** Insertion would reproduce the PS2 same-priority order, but it renumbers every PC ref. Appending keeps PC ids (and suspend saves of other characters) valid, and keeps the PC-equivalence proof simple.

The only cost: appended events run after the same-priority PC events instead of between them. For Cao Pi's event 55 this means "Those of you at the main camp…" is evaluated after all other start-of-battle 2000-priority events rather than right after event 22. It fires in the same frame, so at most the order of two queued lines changes (inferred; test).

### 3.2 Tool: `tools/scenario/merge_char_events.py`

```
python -I tools/scenario/merge_char_events.py survey [N ...] [--verbose]
python -I tools/scenario/merge_char_events.py merge N [--out FILE] [--voice port|verified|keep|strip] [--chars 22,...] [--verbose]
```

It reuses `scnfmt` (format), `ps2map` (ids, twins) and `ps2_to_pc` (conversion, voice policy; the default is now `port`, as in `ps2_to_pc.py`). It refuses to write if any check fails.

**Outputs (2026-12-13), all 16 rows:** `extracted/port/scenario/merge_00.bin`, `_03`, `_10`, `_14`, `_15`, `_16`, `_19`, `_23`, `_26`, `_27`, `_29`, `_33`, `_34`, `_35`, `_36`, `_44`. 00, 03, 10, 14, 15 and 35 are byte-identical to the 2026-12-12 build. 26 and 34 changed by design: 26 gains the chained PS2 39 (§3.4), and 34 gains the KO ladder (§4.1).

**Scenario 3 in detail** (`merge_03.bin`, 24,276 bytes). Compared with PC 3:
- 59 events (55 + 4);
- sec 6: 17 entries (+3); sec 8: 27 entries (+10);
- sec 1 record 30 copied (PS2 record 30; no slot in 3 was renumbered);
- secs 0, 2, 3, 4 and 10 byte-identical to PC.

`check_port.py`: OK.

### 3.3 Self-checks (all pass for every row of §2.2)

- **Format.** Parses with the PC opcode tables only, and rebuilds sec 5 and the container byte-exact. The fixed section sizes are 108/4608/100/16/16.
- **Ids and limits.**
  - Event id = index.
  - Every condition-0 and action-150 ref < n.
  - Per-band counts ≤ 128.
  - A warning above 191 events (14: 194; the hard limit is 256).
- **Strings and masks.**
  - Every message/dialogue ref is in range with its mask bit set; no mask bit beyond the count; ≤ 128 entries.
  - Appended messages keep the 2-digit type prefix.
  - Length ≤ 198 (`FUN_00573030` strncpy).
- **Unchanged parts.** secs 0/2/3/4/10, the PC strings, and every sec 1 record except the copied ones are byte-identical to PC.
- **Slot arguments.** Validated against the aligned pairs (§2.1).
- **PC equivalence (the main proof).** Evaluate every condition-50 leaf on the six ids as "not that character" and every ref to an appended event as "never ran". Then:
  - each appended event's condA reduces to false;
  - each merged PC event has the same effective behaviour as the PC event: trigger, chosen branch and action list, ignoring actions whose actor is a copied hidden slot.
- **No unmatched slot.** Merged content may not use a PS2 slot without a PC counterpart.
- **Fidelity, per gated character (a warning, not an error).** With that character's gate true for player 1 (and condition 40 true, §1.4), each new or patched event must select the same branch and action list as its PS2 event. Since 2026-12-13 only the **character-specific delta** counts. That delta is the PS2 event's behaviour for the character compared with its behaviour for the others, computed for condB forced true and forced false: the never-firing flags, whether the trigger changes, and the dropped and added action multisets. A difference is reported only if the merged event loses part of that delta. Edits the PS2 made for everyone cancel out, so they are listed as "PS2-wide edits kept as PC", not as differences. Scenario 3 as Cao Pi: 13 events, 0 differences. All 16 rows: 0 differences. Hand-patched PC events that have no PS2 twin (16 PC 76/99/118, 29 PC 91) are not compared; their PS2 sources are given in §3.4. Fidelity is checked for player 1 only.

### 3.4 Hand merge of 16, 19, 23, 27, 29, 33, 36 and 44 (2026-12-13)

Every MANUAL item was settled by a general rule of the tool or by the per-scenario `OVERRIDES` table in `merge_char_events.py`. No binary was edited by hand. The PC-equivalence proof (§3.3) still covers every hand-patched event.

**New general rules**
- **Take the PS2 condition whole** when it reduces, for the other characters, to the PC condition. This covers gates inside an OR and changed group shapes, for example 19 PC 30/31, 27 PC 15/16, 33 PC 88 and 36 PC 13/21/37.
- **Take the PS2 event whole** when the PC event is itself character-only (its condA is false for every other character) and the PS2 condA is too, with all refs resolved. Examples: 33 PC 7 (Ling Tong's start setup) and 44 PC 4 (Yue Ying's). These PC events were already gated on the PC, because the six are Free Mode characters there.
- **Chained events.** An unmatched PS2 event without a gate is taken when its condA is false for the others once refs to taken events count as "never ran". Such an event only follows character content. Examples: 23 PS2 39, 26 PS2 39, 33 PS2 87, 36 PS2 41/42 (so 43 can be taken too), and 44 PS2 67/77/79/93.
- **Else-branch.** The else-branch rule now checks only the refs of condB and the actions, and accepts a condB that refers to new events. When the PS2 changed the others' branch as well, actB is the PC actA plus the character delta (dropped and added actions), not the PS2 actB. Examples: 29 PC 84/88/93/94/95.
- **Unpairing** of character-only PS2 events (§2.1).
- **Group merge.** When the PC children are not a subsequence of the PS2 ones, the PC children are kept and the neutral gate children are appended (this was MANUAL before).
- **Deferred MANUAL.** An item is MANUAL only if, played as a new character, the merged event loses part of the PS2 delta (§3.3). Otherwise it is "kept as PC" (a PS2-wide edit) and is not counted.

**Override keys** (`OVERRIDES[n]`): `slots` (PS2 slot → PC slot), `pairs` (forced PS2↔PC pairs), `unpair`, `anchors` (PS2 id → PC id for refs only; the PC event is not patched), `decide` (event → reason; the reason is printed in the report), `patch` (PC event → hand-patch function: `hand_child`, `hand_or`, `hand_else`), and `drop_unmapped` (strip actions on slots without a PC counterpart). Only 16 and 29 need entries. Fidelity through an anchor is weaker than through an aligned pair: the anchored PC event is assumed to play the same role, which is not proved.

**Per scenario**

| Scn | Before | Resolution |
|---|---|---|
| 16 | 17 MANUAL | Slot override 25 → 22. PS2 28/29/32/56 unpaired → new 172/173/174/177; also new 175 (PS2 33), 176 (44), 178 (68) and 179 (121). Anchors PS2 54 → PC 98, 64 → 122. Forced pair PS2 69 ↔ PC 117: else-branch, so Zhuge Liang stays for Yue Ying. Hand patches: PC 118 + `[50,1,40,0]` (PS2 69); PC 99 + `[50,1,40,0]` (no "Anyone who is free, go to the altar" for Yue Ying, PS2 55); PC 76 trigger OR + "Yue Ying reaches the altar" (PS2 48 springs the ambush). Decided "keep PC": PS2 71, the Huang Gai stop/go loop, which the PC runs as PC 124/125; for Ling Tong, PS2 68 (new 178) orders Huang Gai. |
| 19 | 2 | PC 30/31 condA = PS2 (Ling Tong's gate inside an OR). |
| 23 | 7 | PC 46 condA = PS2; PC 53: condB = Ling Tong gate, actA = PS2, actB = PC actA. PS2 39 chained; slot 28 (Zhuge Jin) copied hidden. Decided: the PS2 changed PC 53's other branch for everyone; that is kept as PC (Taishi Ci sees the PC branch). |
| 27 | 4 | PC 15/16 condA = PS2; PC 22 + `[50,1,30,0]` (skipped for Ma Chao). Decided: the PS2 replaced PC 22's Liu Bei lines with `[50,0]` for everyone; kept as PC (Yue Ying hears the PC lines). |
| 29 | 40 | Slot overrides 4 → 7, 12 → 12, 27 → 26. Anchors PS2 32 → PC 78, 61 → PC 89. Forced pairs 67 ↔ 97, 60 ↔ 88, 81 ↔ 95, 70 ↔ 93. Unpair PS2 14. Hand patch PC 91: condB `[50,1,27,0]`, and actB = PC actA without Lu Meng's spawn and arrival line, because for Ling Tong Lu Meng is on the field from the start (PS2 11 `[450,7,0]`; PS2 62/66). 24 PS2 events new (8-11 start setups; 99-102 Taishi Ci duels; 78/79 Ling Tong KO pair, §4.1), plus 17 ladder helpers. Decided "keep PC": PS2 14/15 (Gan Ning's PS2 route for Ling Tong; PC 15/21/28 order Gan Ning), PS2 21 (PS2-only "Allied Forces are on the move", Ling Tong only loses a camera cut), PS2 64 (2-player spawn; PC 90/92 do it). `drop_unmapped` on PS2 81: its orders to PS2 slots 25/26, which have no PC counterpart, are dropped. |
| 33 | 6 | PC 7 = PS2 7 whole (Ling Tong start: `[450,33,1]`, `[470,…,1]`). PC 82 else-branch; PC 88 condA = PS2. New 103-108 (PS2 28, 44, 45, 46, 87 chained, 94). |
| 36 | 2 | PC 13/21 condA = PS2; PC 37 condB = PS2 plus child `[0,0,56,0]`. PS2 41/42 chained, so 43 is taken. |
| 44 | 2 | PC 4 = PS2 4 whole. PC 86 + `[0,0,105,0]`. PS2 67/77/79/93 chained. Decided: PC 7 `[280,5,207]` vs PS2 `[280,5,295]` is a PS2-wide unit swap; kept as PC. |

**Slot 33 in scenario 33 (Ling Tong).** PC 7 (taken from PS2 7) hides slot 33 with `[450,33,1]` for Ling Tong, and the new event 104 (PS2 44) brings it back as an ambush: `[210,33,49,18]`, `[30,33,1]`, "More Shu Forces have come out of hiding!". Event 105 (PS2 45) then follows the fight with slot 33. On the PS2 the slot holds Jian Yong; on the PC it holds Sha Moke. The PC uses slot 33 only for an order in PC 42. So for Ling Tong, Sha Moke plays the role of Jian Yong's ambush squad. No merged line names the officer. This is consistent, but it needs an in-game check. If 104's trigger never comes true, Sha Moke stays off the field for Ling Tong, which is also what happens to Jian Yong on the PS2.

**What `[450, slot, 1/0]` does.** It is read only from data: `1` keeps a slot off the field and `0` puts it back. In 29, Taishi Ci's start hides 34/35/27, which later warp in with 210. The action itself is inline in the action switch (§2.1) and was not decoded beyond "per-slot field".

## 4. Blockers and risks

### 4.1 PS2-only opcodes inside character content: the officer-KO ladder (implemented in the merge tool)

**Where they occur.**
- **34 (Ma Chao).** PS2 event 34 (on a timer) runs `[630,1,0]`. Events 35/36/37 test `[340,0,0,1,N,3]` for N = 1, 2, 3, and 38 waits for 37.
- **29 (Ling Tong).** PS2 78 runs `[630,0,0]` (with the Gan Ning/Ling Tong "move out" line). PS2 79 tests `[340,0,0,0,1,3]` ("You two will serve as the foundation of Wu's future…").
- These two are the only scenarios of the 16 whose character content contains PS2-only ops. Other merged content uses only PC opcodes; the PS2 twins (640-730, C350-C380) do not occur in it.

**Semantics (read in code).**
- **PS2 action 630** `[630, var, who]` (handler `0x2C31B4`): `var := player[who] + 172`, stored through `0x2BBE00(gp[−30096] + 6336, …)`. `who` = 2 stores the sum of +172 and +420, the same field of both player records.
- **PS2 condition 340** `[340, neg, who, var, N, mode]` (helper `0x2C7A00`) compares `stat(who) − var[var]` with N, using `0x2CDB50`: mode 0 `<`, 1 `<=`, 2 `==`, 3 `>=`, 4 `>`.
- **PC condition 310** `[310, neg, N, mode]` (`FUN_0053BD10`): it sums player record +0xAC (= 172) over the players in the battle (count at `[0x75C434]+0x1F0`, stride 0xF8) and compares the sum with the constant N. The jump table at 0x53BDB4 gives the same five modes.
- **+0xAC is the number of officers the player has defeated.** The only real increment in the PC exe is at 0x53B5CA, in the officer-defeated-by-player handler (around 0x53B4F0). That handler also sets the player's 64-bit defeated-officer mask, which condition 60 tests. So 630/340 measure "officers defeated since the 630 event", and 310 reads the same counter as an absolute value.
- The PC has no op that copies the counter into a variable. Conditions 40 (constant true, 0x53BAF0 `movl $3,(eax)`), 310 and 0 (done bit) are enough to rebuild it.

**Stand-in (`_ko_ladder` / `_expand_340` in `merge_char_events.py`).** For each 630 variable that a 340 reads, the tool appends `KO_STEPS` = 16 helper events H_0…H_15 and one latch event L. All of them have no actions, have the 630 event's priority, and are appended in that order:
- L condA = `AND([0,0,j630,1])`: "the 630 event has run".
- H_k condA = `AND([0,0,j630,1], [310,0,k,2], [0,0,L,0])`: "the 630 event has run, the count is exactly k, and the latch has not run".
- An event with no actions still sets its done bit when it fires (371 condition-0 refs in shipped PC files point at action-less events). Within one priority the evaluation order is the file order (§1.5), so the H_k are evaluated before L in every pass. In the first pass that sees the 630 event done, exactly one H_k matches the current count, and L fires after it and blocks the rest. So "H_k done" records the baseline k. This does not depend on whether a done bit becomes visible in the same pass or the next one.
- Each 340 leaf with `who` 0 or 2 becomes `OR(neg)_k AND([0,0,H_k,1], [310,0,k+N,mode])`, split into two nested ORs of `LADDER_FAN` = 8. `count − k <op> N` is the same as `count <op> k + N` for all five modes, so the rewrite is exact.
- **Shape check.** The widest group in the 50 shipped PC files has 15 children, the largest condition has 37 leaves, and the deepest nesting is 7. The merged 29 and 34 stay within that: at most 8 children, 37 leaves and depth 4. A first version with a 17-child AND (the "no other H has run" form) was replaced for this reason.
- No event in the merged 29 or 34 re-arms the 630 event (no action 150 targets it), so one baseline is enough.
- **What depends on it.** 34: PS2 35/36/37 (merged 104-106) are allied lines plus morale effects (actions 310 and 90, a 230 order), and PS2 38 (107, waiting for 106) is Liu Bei's rally line and a morale gain. 29: PS2 79 (131) is a pair of lines. No victory condition, gate or spawn depends on them.

**Limits.**
- Exact in a 1-player battle while the count at the 630 event is below 16. If the player has already defeated 16 or more officers by then, no H fires and the 340 events stay off. That is fail-safe: only lines and morale effects are missed (see above).
- `who` 0 (player 1 only) in a 2-player battle is approximate, because 310 sums both players, so player 2's defeats count too. `who` 2 is exact. Player 2 alone (`who` 1) has no stand-in, and the leaf is left as converted (false). It does not occur in the 16 scenarios.
- Cost: 17 events per variable, and 16 condition-310 leaves per 340 leaf (29: 155 events; 34: 125 events, 60 in the < 6000 band).
- For other characters, the helpers never fire, because the 630 event is character-only. The PC-equivalence proof covers them.

**`ps2_to_pc.py` is unchanged (decision: documented, not implemented there).** The stand-in is not provably equivalent in general: it has the 16-step cap, the 2-player approximation for `who` 0, and it relies on two engine behaviours that are read from data, not code (action-less events set their done bit; same-priority file order within a pass). So the converter still drops 630 and forces 340 false. The ladder is used only in the merges, where the 340 events carry lines and morale effects alone. Best candidate for the whole-file port of **PS2 54** (`[630,1,2]`, `[340,0,2,1,1,2]`: `who` 2, mode ==): the same ladder, which is exact there within those limits (`who` 2 sums both players, like 310). Risk: if the 630 baseline is 16 or more, the 340 event never fires; check first what PS2 54's 340 event gates.

### 4.2 Alignment-dependent scenarios
- **14** has 6 doubtful pairs, **15** has 2, **16** has 5 and **29** has 0 (after the overrides). The tool does not patch a doubtful pair that is gated, but new events in these files still map their refs through the alignment. Review each new event's refs in the report before testing these.
- **16 and 29** are merged through the override table (§3.4). Their alignment covers only part of the file: 16 has 67 pairs out of 134 PS2 events (1 of them forced) and 2 anchors; 29 has 38 pairs out of 103 (4 of them forced) and 2 anchors. Refs through an anchor are assumed, not proved. These two are the least certain rows.
- **29 PS2 81 / PC 95.** PS2 81 orders PS2 slots 25 and 26, which have no PC counterpart. Those orders are dropped. Also, the PS2 order `[220,26,1,14,…]` (PC slot 26) exists for everyone on the PS2 but not in PC 95, so for Taishi Ci, PC slot 26 (Chen Zhen) gets no explicit order there. The order is part of the PS2-wide edit and was kept as PC.

### 4.3 Voice
- **Policy (updated).** None of the appended dialogue lines has a PC voice line with the same id and text. The default is now `port` (set by the main session in `ps2_to_pc.py`). It maps PS2 ids 3677-4600 to id + 340 (clips in the ported bank, `tools/audio/voice_port.py`) and tags untagged lines `@04016` (silent). So the merge output no longer warns about lost voice ids. The paragraphs below describe the `verified`/`keep` policies.
- **Tags stripped (`verified`).** Under `verified`, the tag is stripped from these lines (101 lines across the 16 scenarios at the 2026-12-12 count, 10 in scenario 3).
- **Top test risk, carried over from `scenario_port.md` §1.3.** A referenced line with no voice tag never occurs on PC. Its playback behaviour is unknown: silence, the wrong clip, or a stall.
- **The PC clips with the PS2 ids are not the PS2 lines (checked statically).** `voiceidx.bin` is a u32 count (4,016) followed by `{offset, size}` pairs (words 2+2i and 3+2i); each clip is KOVS, and the KOVS header size + 0x20 equals the size field. Clip size against text length:
  - the 667 PC lines whose id and text are known: r = 0.82;
  - the 339 PS2-only ids that fall in 3677-4015: r = 0.03 (lags −1 to +1: 0.02-0.05; shuffled control: −0.08).

  So those PC clips hold other audio, and `--voice keep` would play the wrong line. Do not use it. Correct audio needs the PS2 clips themselves, converted to KOVS and added to the bank (not studied here).

### 4.4 Other limits and assumptions
- **Slot identity.** Renumbered slots are handled by the slot map (§2.1). What is left are re-cast roles: the same slot and position with a different officer. This is harmless for orders. Check any merged line that names a slot's officer. Current warnings:

  | Scn | Slot | PC | PS2 |
  |---|---|---|---|
  | 3 | 9, 11, 12, 25, 27 | §2.4 | §2.4 |
  | 16 | 10 | Ding Feng | Pan Zhang |
  | 16 | 22 | Zhu Ling | Cao Zhang |
  | 27 | 18 | Xiahou Shang | Dai Ling |
  | 27 | 19 | Yue Jin | Liu Ye |
  | 29 | 12 | Pan Zhang | Ding Feng |
  | 29 | 26 | Chen Zhen | Wu Lan |
  | 33 | 33 | Sha Moke | Jian Yong (§3.4: Ling Tong's ambush squad) |
  | 34 | 10 | Li Yan | Lei Tong |
  | 36 | 27 | Zhu Ling | Dian Man |
- **Slot map heuristics.** The matching rules are inferred, not read in code, and the result depends on their order. Position is tried before lead officer because the PS2 re-casts roles in place (3: five slots), and matching by officer first gave 0 moves that contradict its event pairs (PS2 18 → PC 20, 20 → 19, which turned matching orders into differences), and gave 11 other files moves that position-first does not make (not checked one by one). With position first, only 0, 10, 16 and 29 have moves; 0 and 10 map exactly as the event pairs show (§2.1), and the clean files leave no unmatched slot that merged content uses. In 16 and 29 many slots stay unmatched; content that uses them is MANUAL, never guessed.
- **2-player semantics.** The PS2 gates mostly test player 1 (`who` = 0). With Cao Pi as player 2, most Cao Pi lines do not fire. That is the PS2 behaviour, and it is kept. The fidelity check covers player 1 only, and the KO ladder is approximate in 2-player (§4.1).
- **Inferred, not read in code:**
  - the slot-argument table used to find slot refs and remap them (`SLOT_ARGS`, from argument ranges; 220 has two slot arguments, 1 and 5; 190 has two, killer and victim);
  - the meaning of sec 1 dword 6 (from the spawn correlation).
- **Mid-battle suspend saves** of the patched scenario, made with the old file, are not compatible. Ids are unchanged, but new events exist. This is negligible.

## 5. In-game test plan (for the user; not run)

Setup: copy `extracted/port/scenario/merge_03.bin` to `DW6 PC\mods\scenario\03sn_e.bin`. This is the same loose-file route as the `ps2_59_as_pc10` test in `scenario_port.md` §3. Keep a backup of the save. Prerequisites: scenario 3 (Xia Pi) must be selectable in Free Mode on the save (it is Xiahou Dun's and Zhang Fei's chapter 2), and Cao Pi (character 22) must be playable in Free Mode. If either is missing, the test waits for the roster work.

1. **Control: Xiahou Dun in Free Mode, Xia Pi (Cao Cao's Forces scenario).** Expect the PC battle unchanged: the same voiced opening line "It doesn't matter how strong it is…", the Yuan Shu arrival, Lu Bu's rage, and "Lu Bu has been defeated! Victory is ours!". Also check the roster (no Lu Qian squad, no extra officer on the map) and the victory/defeat conditions shown at the start.
2. **Test: Cao Pi (character 22) in Free Mode, same scenario.** Expect:
   - at the start, "We shall put an end to Lu Bu…" from the player instead of Xiahou Dun's line, then "Those of you at the main camp, remain vigilant." and the message "Take care that Xiahou Dun is not routed!";
   - when the gate opens, "So the gate has opened…";
   - at Yuan Shu's arrival, Cao Pi's "…You are a fool to have joined Lu Bu…";
   - once Yuan Shu is in place (PC event 31 done, plus one of the slot 25/27/28/29 conditions), the message "More of Cao Cao's soldiers have come out of hiding!", Yuan Shu's "How did they know…", and a new squad (Lu Qian) attacking Yuan Shu;
   - after Lu Bu leaves his base: "Hmph… He has left his camp unguarded…", then "The enemy's main camp has fallen…" and "Everyone, focus on Lu Bu…" instead of the generic lines;
   - no "Diao Chan!" rage line;
   - at victory, "Lu Bu… in the end, all your bluster…".
3. **What to watch.** Do the unvoiced lines advance, or does the game stall? Do two lines overlap at the start? Does the Lu Qian squad appear only for Cao Pi (check again with Xiahou Dun)?
4. **Then** 0, 10, 26 and 35 (clean). Do not test `--voice keep` (§4.3).
5. **Hand-merged rows (§3.4).** For each one, run a control with another character first. Expect the PC battle unchanged.
   - **34 Ma Chao / 29 Ling Tong (KO ladder, §4.1).** After the 630 event's line, defeat 1, 2 and 3 officers. Expect PS2 35/36/37 (34) or PS2 79 (29) to fire at exactly those counts. Repeat once after defeating some officers before the 630 event fires, to check that the baseline is relative.
   - **33 Ling Tong.** Is Sha Moke absent at the start? Does he appear with "More Shu Forces have come out of hiding!" (event 104)? Does event 105 follow?
   - **16 Yue Ying.** Does Zhuge Liang stay (PC 117 else-branch, 118 gate)? Is "Anyone who is free, go to the altar" absent? Does reaching the altar spring the ambush (PC 76)? **16 Ling Tong:** Huang Gai's orders (new 178).
   - **29 Ling Tong.** Is Lu Meng with the player from the start and not spawned again (PC 91)? **29 Taishi Ci:** the duels (new 134-137), and the Chen Zhen/Wu Lan slot (26).
   - **19, 23, 27, 36, 44.** The character's start lines and the patched triggers listed in §3.4. **27 Yue Ying:** she hears the PC Liu Bei lines of PC 22, Ma Chao does not.
6. **Size risks.** 14 has 194 events, 16 has 180 and 29 has 155. 194 is above any shipped file (191), so watch for missing late events in 14. Some string sections are larger than in any shipped PC file: sec 6 in 16 has 3,541 bytes (PC max 3,476); sec 8 in 14/16/29/33/44 has 2,733/3,145/3,195/2,944/2,907 bytes (PC max 2,688). The counts stay ≤ 128 and `check_port.py` passes. No fixed-size buffer for these sections is known, but none was looked for either. Watch for garbled or missing text late in those files.

## 6. Confidence

| Claim | Confidence |
|---|---|
| Condition 50 = player 1/2 (or mask) is character N; character ids need no remap; mode-independent | **High** (PC decomp `FUN_0053bb20`, `FUN_00429c40`; PS2 MIPS `0x2C9690`; data in 113 files) |
| condA = trigger, condB = branch selector, actB = else | **High** (`FUN_005413f0`, `FUN_00541630`) |
| PC uses the same mechanism (33 Zhou Yu / Sun Ce) | **High** (data) |
| Action 150 = re-arm event (event-id argument) | **High** (`FUN_0053dd70`, `FUN_005419e0`; 78 aligned shifts) |
| 128 events per priority band; 256 ids max | **High** (immediates at 0x5466E5/0x546702/0x54671C, `FUN_0049c380`, `FUN_00541d60`; PC 13 = 128) / **medium** for 256 (bitset layout) |
| Condition 190 = victim slot defeated by killer slot (36 = a player) | **High** (`FUN_0053bbe0`; PC 8 and 23 data) |
| Character content exists only in the 16 Musou scenarios; per-scenario counts | **High** for presence; **medium** for exact counts in 14/15/16/29 (alignment) |
| Merged files behave exactly like the PC files for other characters | **High** for event behaviour (static reduction proof; only hidden, unmatched PS2 slots are copied); a copied hidden record that no event reaches is **assumed** inert (PC 46 slot 35 precedent) |
| PS2→PC slot map and slot arguments | **High** for 0, 3 and 10 (map agrees with the event pairs; 430/440/450/490/480 read in code; 135 confirming cases, no counter-case outside 29); **medium** elsewhere (heuristic, order-dependent; unmatched slots become MANUAL) |
| Copied hidden records in 0 and 27 appear for the gated character | **Medium** (revealed by 450/440, as PC 7 slots 4-6; the meaning of 450 is not read beyond "per-slot field") |
| `merge_03.bin` plays Cao Pi's PS2 Xia Pi content correctly | **Medium-low** (untested: voice, line order, the hidden-slot flag reading) |
| PC voice clips 3677-4015 are **not** the PS2 lines, so `--voice keep` is wrong | **Medium-high** (size/length r = 0.03 vs 0.82 for known lines; not listened to) |
| PS2 630/340 = officer-KO count since a baseline; PC 310 compares the same +0xAC counter (sum over players) | **High** (PS2 0x2C31B4, 0x2C7A00, 0x2CDB50; PC `FUN_0053BD10`, jump table 0x53BDB4, sole increment 0x53B5CA) |
| KO ladder reproduces 340 exactly (1 player, baseline < 16) | **Medium-high** (exact rewrite under those limits; relies on action-less events setting their done bit (371 shipped refs) and on same-priority file order; condition shapes within shipped maxima; untested) |
| 19, 23, 26, 27, 33, 36, 44 merges match PS2 for the character | **Medium-high** (fully aligned; 0 fidelity differences; rule-based) |
| 16 and 29 merges match PS2 for the character | **Medium** (partial alignment, forced pairs and anchors chosen by reading the scripts; decided items drop small PS2-only extras) |
| Other characters see the unchanged PC battle in all 16 merges | **High** (the static proof covers the hand patches and the ladder helpers) |

## 7. Open items

- The engine reaction to a referenced dialogue line without a voice tag (shared with `scenario_port.md`).
- Audio for the new lines: the PS2 clips would have to be converted to KOVS and added to `voice.bin`/`voiceidx.bin` (the PC clips with those ids hold other audio).
- ~~Ma Chao 34 and Ling Tong 29: the PC replacement for 630/C340.~~ Done with the KO ladder (§4.1). Still open: 2-player exactness for `who` 0; porting the ladder to `ps2_to_pc.py` for PS2 54.
- ~~The hand ports of 16 and 29, and the MANUAL items in 19, 23, 27, 33, 36 and 44.~~ Done (§3.4). They need in-game checks (§5 step 5).
- The decided "keep PC" items (§3.4) drop small PS2-only extras for the character: the 29 Gan Ning route and the camera cut for Ling Tong, the 16 Huang Gai stop/go loop, and the 29 PS2 81 orders to unmapped slots. Revisit them if the in-game test shows a gap.
- The slot-identity warnings (§4.4), above all 33 slot 33 (Sha Moke as Ling Tong's ambush).
- The meaning of action 450 (only inferred from data: 1 = hide, 0 = show).
- The meaning of sec 2 dwords 0-1 (the "Xiahou En" message in 3 event 55).
