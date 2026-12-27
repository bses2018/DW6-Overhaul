# Tong Gate (PS2 map 25 → PC map 26, battle 27, scenario PC 54) — how the stage plays, and what PC is missing

Static analysis, 2026-12-18. Nothing was run in game. The floodgate and the flood were built by the floodgate work (commit 38d4ff5, `ps2_maps.md` §16-17) and are **built, awaiting an in-game test**; this doc treats them as such and covers everything else.

Sources: `DW6 PC/mods/ps2/scenario/54sn_e.bin` (identical to `extracted/port/scenario/ps2_53_as_pc54.bin`), `extracted/port/stage_maps/ps2_25/` (area26, S26-*, stage26-*), and the PC exe (condition dispatcher `FUN_0053ce60`, action dispatcher `FUN_00540000`). The scratch dumps are not kept in the repo.

User report (2026-12-18), the five points this doc answers:
1. The floodgate can't be broken, so there is no flood and no wipe-out of the troops in the river.
2. Capturing a base doesn't show on the minimap ("our bannermen don't populate the base").
3. The boat arrives about 5 minutes in, and it doesn't show on the minimap.
4. "I still can't walk on the ship, so I can't prevent officers from defecting."
5. Anything else that doesn't happen.

## 1. Scenario conventions used below [high]

- **Event format.** Each event is `{id, prio, condA, condB, actA, actB}`. When condA is true the event fires once; condB picks actA (true) or actB (false).
- **Condition format.** `[op, neg, args…]`. `neg = 1` inverts the result. Arg `36` means "the player(s)".
- **Grids.** Condition rectangles C110 and C150 are in **4000-unit cells**: `FUN_00536760` rounds the position and divides it by 4000. C150 is assumed to use the same grid; its handler was not decompiled. C130 and C300 work on the 1000-unit area grid (96 cells per row). Action 40 pings at 4000-unit cells and action 290 at 1000-unit cells.
- **Units (sec1 slots).** Positions below are world units.

| Slot | Who |
|---|---|
| 2 | Ma Chao, the player's slot (Ma Dai when the player is someone else: ev1), at (21500, 50500) |
| 7 | Cao Cao, the enemy commander, at (69500, 10500) |
| 8 | Xu Zhu |
| 30 | Han Sui, Allied (probably the Allied commander, not verified), at (18500, 50500) |
| 31 / 32 / 33 | Cheng Yin / Hou Xuan / Cheng Yi, Han Sui's generals |
| 10 and 24-29 | Cao Cao's fleet; deployed at ev34 |
| 11, 22, 23 | ambush units; deployed at ev16 |
| 34, 35 | Han Sui's ambush units; deployed at ev59 |

- **Bases** (area26 sec 3, nine camps), with the 1000-unit area cell:

| Base | Name | Area cell |
|---|---|---|
| 0 | Cao Cao's Main Camp | (67, 11) |
| 1 | North River Post | (53, 18) |
| 2 | River Watchpost | (64, 22) |
| 3 | Tong Gate North Post | (16, 28) |
| 4 | East River Post | (57, 28) |
| 5 | Tong Gate East Post | (24, 30) |
| 6 | Alliance Main Camp | (19, 50) |
| 7 | North River Gate | (52, 9) |
| 8 | East River Gate | (70, 21) |

- **Stage gates** 0 and 1 are Tong Gate's west and east gates.
- **Floodgate:** gimmick group 6400 at (14500, 8750, 15500). The scenario pings it with `[290, 14, 15]`.
- **Docks / ship rectangle:** `(11, 11)-(17, 13)` in 4000-unit cells, which is x 44,000-71,999 and z 44,000-55,999. It contains the four docked ships and the fleet's spawn points (§4). The floodgate is far outside it, in 4000-cell (3, 3).

## 2. Timeline (PS2 scenario 53 = PC 54), with PC status

PC status codes:
- **OK**: generic engine code with data present.
- **BUILT**: built, not yet tested in game.
- **PARTIAL**: works only in part.
- **MISSING**: not on PC.
- **BROKEN**: present but does not work.

| Phase | Events | Trigger → what happens | PC status, evidence, and work needed |
|---|---|---|---|
| Start | ev0 | Battle start → BGM 40; gimmick records 0, 2, 4, 6, 8, 10 and 12 (record 4 arms the floodgate, record 6 hides glyph bit 0, record 8 closes the area links); 440 for slots 20/21; 560 table entries for 10, 24 and 25 | **BUILT.** Needs `install_new_maps.py --install --gimmicks=26`. Without `gimmickpac-26.bin` every 570 does nothing (§17.5) |
| Opening | ev1-ev4, ev7, ev8 | Ma Chao / Ma Dai placement; Han Sui bitset; Cao's forward troops advance and feign retreat (dialogue 0-4) | OK (generic) |
| Tong Gate's gates | ev5, ev6, ev9 | Gate units 20/21 defeated with both stage gates intact → msg 0 "successfully defended". A gate broken → msg 1, Allied morale −100. After ev8 or ev59, gates 0/1 open (420) | OK. Stage gates were checked by `stage_layout.py gates` (14 right) |
| Han Sui's generals | ev10-ev15 | After ev8: generals 31-33 advance (msg 4), timer 1 starts; each general's progress adds 1 to var1 | OK |
| Ambush | ev16 | Cao Cao alive and (timer 1 ≥ 3:00, or var1 ≥ 2, or ev59) → ambush units 11/22/23 deploy (msg 5) | OK |
| Fleet sighted | ev17-ev19 | Pings the four docks; Cao's officer: "Enemy ships … approaching from the east" (dialogue 5); **timer 2 starts**; msg 6 "turn the Allied Forces toward Tong Gate" | OK (pings are generic) |
| Turning the generals | ev20-ev29 | No Cao unit within 2,000 of general 31/32/33 (C140 negated; see §3) → AI flag; the general is ordered to the docks (39, 48); msgs 7-9; var0 += 1. If the general falls instead, his escort (22/11/23) is redirected and var0 += 1 too | OK |
| Fleet about to arrive | ev30 | Timer 2 ≥ 1:00 or var0 ≥ 1 → dock pings, msg 10 | OK |
| Han Sui refuses | ev31-ev33 | Dialogue 7-10; Ma Chao or Ma Dai is ordered to the docks; msg 12/13 | OK |
| **Fleet arrives** | **ev34** | The player is **not** on any of the four dock spawn cells (C300 negated: (44, 47), (50, 52), (47, 50), (68, 44)), **and** (timer 2 ≥ 2:00, **or** Ma Chao is in the area of cell (38, 48)). Then: record 9 (reopen the area links); **deploy 10 and 24-29 at the docked ships**; dock pings; msg 14 "fleet has arrived"; 270 AI modes; 26 and 28 ordered to (39, 48); Cao morale +150; msg 15 | Deploying is OK. Timer 2 starts at ev17, so the arrival is about 5 min in, as the user saw. The fleet spawns at the docked ships (one on a deck, one on a plank, five inside the deck outline on unhashed cells; §4). No minimap glyph for the ships (§5) |
| Fleet advances | ev35-ev39 | Fleet officers 27, 29, 24, 25 and 10 are sent to Tong Gate one after another | **PARTIAL [med].** The orders are generic, but the officers start on or around the decks, whose edge ring and cabin are NoEnter on PC (§4). They may stall on board |
| Floodgate shut / armed | ev40, ev43 | Player at the floodgate before ev41 → msg 30 "firmly shut". After ev41 → msg 17 "Destroy the floodgates!" and timer 3 | OK (generic, 1000-unit area test) |
| **Floodgate can be destroyed** | **ev41** | var0 ≥ 3 (all three generals turned), ev34 fired, Ma Chao alive, neither ev47 nor ev59 → record 3 (arm), floodgate ping, dialogue 11/12 ("Wash those boats away before the enemy reaches Tong Gate!"), timer 5 | **BUILT** (64xx gimmick, S26-Act). Since `ps2_maps.md` §17.9 (DLL) the gate stands closed but is unbreakable, with no bar, until ev41 performs record 3 |
| Xu Zhu guards the gate | ev42, ev44 | Xu Zhu is sent to the floodgate (msg 18); generals 9/17/18 reposition | OK |
| Floodgate abandoned | ev45, ev47 | Cao's units reach the Allied camp rectangle (2, 10)-(8, 13) (x 8,000-35,999, z 40,000-55,999) before the flood → dialogue 14, msg 19. ev47 (ev59, ev45 or ev46) → record 2 = disarm | OK since `ps2_maps.md` §17.9: the DLL treats record 2 (ev0, ev47) as the lock, so the gate is unbreakable again after ev47. ev48/ev49 are blocked by `ev47 = 0` anyway |
| Fleet destroyed first | ev46 | All seven fleet officers defeated before the flood | Needs the decks walkable (§4) |
| "Escape by ship!" | ev48 | Floodgate broken (Act 5), no ev47/ev59, and **the player is inside the docks rectangle** → dock pings, msg 20 | BUILT (Act 5) |
| **Flood** | **ev49** | ev41 fired, no ev47, Act 5, and **the player is not inside the docks rectangle**. Then: 60 (254, screen effect); records 1 (flood), 7 (glyph bit 0), 8 (close the links), 11 and 13; **`[350, 0, 1]` washes Cao Cao's force out of flood group 0**; 270 modes; officer levels; Cao morale −200; zone pings; msg 21 "major casualties" | **BUILT** (records, X-FLOOD* caves, Act 1). **The wipe-out itself is stock code with complete data (§3).** Nothing more is needed beyond the floodgate chain |
| Aftermath | ev50-ev56 | Xu Zhu and Ma Chao reposition; Cao Cao: "Well played, Ma Chao" (ev57); items (ev54/55); Allied morale +200; **timer 4 starts** (ev56, after ev49 or ev46) | OK |
| **Han Sui defects** | **ev59** | Han Sui alive and any of: ev58 (after ev45); ev46; timer 4 ≥ 3:00; player within distance 200 of Cao Cao; or (after the flood) Ma Chao leaves the rectangle (2, 10)-(10, 13). Then: generals' AI flags cleared; **`[250, 30, 1]` Han Sui joins Cao**; ambush 34/35 deploy; msg 24; officer bitset; 550 on 30-33 and 7 | OK (250 = `FUN_00524080`, generic). See §6 for why this is effectively scripted |
| Confusion, then the generals defect | ev60-ev62 | ev60: msg 25, Allied morale −500. ev61: Cao Cao (7), Han Sui and one of 31-33 alive → Cao Cao: "Follow Han Sui and join me!" **ev62: `[250, 31/32/33, 1]` — the generals defect** (msg 26) | OK (generic) |
| All-out assault | ev63-ev66 | ev63: every Cao unit attacks the player. ev64: the fleet attacks. ev65: 13/16 move. ev66: msg 28 "Ma Chao's Forces have been isolated" | OK |
| Dialogue | ev67-ev71, ev73, ev74 | Defection and duel lines | OK |
| End | ev72, ev75 | ev72 `[290, 0, 1, 2]`: force 1's (Cao's) commander defeated → victory. ev75: the Allied commander defeated → defeat | OK |
| Bonus objectives | ev76-ev81 | Take bases 3 and 5 within 5 min; no unit withdraws; defeat every enemy | OK (530 / 190, generic) |

**Dropped in the port:** PS2 op 620 `[620, 2, 0]` (6 uses: ev33, ev56, ev60 and ev66). It targets the player slot and has no PC handler (`scenario_port.md`). Its PS2 handler (0x2C42B0) was not analysed. Impact is low (likely a player redirect / camera), confidence low.

## 3. Issue 1 — the flood's "wipe-out" of the river troops [high]

- **Mechanism.** Action 350 `[350, list, force]` is `FUN_0053f180`. It walks the area list `state + 0x6A9C4 + list·0x14`, which is built at load (0x4297ED-0x42990C) from area nodes whose byte +0x440 equals the list number and whose type (+0x3C) is < 6. For the force given:
  - squads (0x268-byte records at +0x5020) standing in a listed area are **moved to the nearest unlisted area** (`FUN_0042D2E0`);
  - mob soldiers (0x2C-byte records at +0x32200) without a live actor are **killed** (`FUN_0053B360`);
  - live actors are warped through vtable +0xB4;
  - players in a listed area are warped out.

  That is the PS2 "the flood wipes out the people charging": the river troops vanish or are pushed out, and Cao's morale drops by 200 (ev49 `[310, 1, −200, 0]`).
- **PC data are complete.** area26 sec 0 (the PS2 file, verbatim) puts **33 areas in flood group 0**: 47, 56-59 and 61-87, which are the river and the docks. Stock maps have similar counts (area02 25, area12 23, area07 13), and stock scenarios 35/36 use `[350, 0, 0/1]`.
- **So nothing new is needed.** ev49 performs the wipe-out as soon as it fires, and that needs only the floodgate chain of `ps2_maps.md` §16.5: records installed, S26-Act, the 64xx gate, the four flood files, and X-FLOODCELL / INIT / RISE / DRAIN.
- **Why the user saw no flood** [high]. Before 38d4ff5 there was no breakable floodgate, so Act 5 was never true and ev49 could never fire.
- **Two play notes for the test.**
  - The flood only comes after **ev41**, which needs var0 ≥ 3 and the fleet arrived (ev34). var0 goes up by 1 for each general who is turned (ev20/23/27) **or defeated** (ev21/25/28). "Turned" is C140 negated, `[140, 1, slot, 1, 20, 1]`. `FUN_0053C2C0` runs only while the general's own force (+0x40) differs from arg 1. It then walks a unit set (`FUN_0042DE00(cb, …, 1)`) and is true if any unit is within distance/100 ≤ 20 (2,000) of the general (`FUN_0053C1C0`). I read it as **no Cao (force 1) unit within 2,000 of the general**, so "Aid the Allied Forces" (msg 6) means clearing the enemies around each general. The iterated set is inferred [med].
  - The flood **waits while a player is inside the docks rectangle** (x 44-72 k, z 44-56 k). The floodgate (14500, 15500) is far outside it, so a solo player who breaks the gate gets ev49 at once. ev48 ("Escape by ship!") only matters when a player is at the docks as the gate falls, e.g. the second player in co-op or the gate broken by allies.

## 4. Issue 4 — walking on the ships [cause found statically: player-only walls and a floor gap, see "Deck pass" below; high/med]

### Facts [high unless marked]

- **The ships are static props.** S26 has four ship groups, from the PS2 kind-27 groups 193-196 and decks 887-890. Each is built from:
  - hull: model 26 (S07 model 119, visual only, no C), at y 8300;
  - deck: model 93 (S07 model 140, paired at vote 0.71, "likely"; types 159/158/160 and 240; floor at y 8200);
  - ~~gangway~~ **player-only wall**: model 100 (S07 model 168, type 240; PS2 kind-33 groups 965-968). See "Deck pass" below;
  - planks: model 115 (PS2-converted, type 47, floor at y 8200).

  The decks are at (45000, 46000), (54000, 46000), (51000, 51000) and (63000, 46000), each spanning about 8250 × 4500. Every piece is **group −1**: visible from the start and never moved.
- **The access path exists in the data.** *(Superseded by "Deck pass" below: it ignores the player-only walls and the floor gap.)*
  - It runs from the west bank (ground 8,198 at x ≤ 42,000), along the **pier** (model 117, PS2-converted, two placements at (44000, 46000) and (44000, 51000), x 41,750-44,250, floor at 8,200), onto the **planks**, and onto the **deck floor** at 8,200.
  - NoEnter is 0 and BurnedCell is 0x06/0x0E along the central rows (z 47,000-47,750 and 52,000-53,000).
  - A flood fill over NoEnter-free cells from the Allied camp reaches 916 of the 1,444 deck-floor cells and 320 of 432 plank cells. (Scratch scripts `tg/deck2.py`, `spawn.py`, `bfs.py`, `path.py`.)
  - Below the pier and ships the ground drops about 1,150 into the docks basin (7,050, the uncovered 7,080 terrace of `ps2_maps.md` §16.7). The decks stand about 1,150 above that floor; Chi Bi's stand about 850 above theirs.
- **The one difference from stock: NoEnter and SlopeCell under the decks.**

| Map | Deck floor cells | PC NoEnter = 1 | PS2 walk code = 1 | PC SlopeCell = 1 |
|---|---|---|---|---|
| **S07 Chi Bi (stock)**, model 140, 7 decks | 361 each | **0** | 122-137 | **0** |
| **S26 Tong Gate**, model 93, 4 decks | 361 each | **130-134** | 130-134 | **130-134** |

  The blocked cells are a **one-cell ring around the deck edge** and the **central cabin block**. The PS2 walk codes mark the same ring on both maps. Stock PC Chi Bi clears it, but `stage_cells.ps2_walk` copies it verbatim.

  The PC movement test reads NoEnter (`FUN_004AD220` → `FUN_00482820`/`880`). So on PC Tong Gate you can't board over the side, and the deck is cut in pieces wherever the ring and cabin lie. You can still get on through the gangway and planks. *(Superseded: the "gangway" is a player-only wall; see "Deck pass".)*
- **Planks and gangways** match the PS2 on both maps (planks 8-12 of 36 cells blocked; gangways 1 of 5). The S07 stock gangways also keep their PS2 codes.
- **Where the fleet spawns** (ev34, sec1 positions):
  - unit 24 is on deck floor;
  - unit 25 is on a plank;
  - units 10, 26, 27, 28 and 29 fall inside the deck's outline but on cells with no hashed deck triangle.

  The stock Chi Bi deck has the same outline with the same gaps, so this is not a port difference. What the engine does there is not traced [low].

  **Corrected (deck pass):** every spawn point has an object floor at 8,200. Units 24, 26 and 28 stand on the model-93 deck frame and 10, 27 and 29 on the model-116 cabin plate. The "gaps" are filled on Chi Bi by raised terrain, not by an object, and on S26 they are only partly filled.
- **Gimmick groups [low].** Stock S07 deck placements carry groups 6800/6801 (kind 0x44), and the PS2 kind-27 group 882 sits exactly on the stock 6801 deck at (44000, 2600, 24000). The PS2 kind 27 and the PC 68xx are therefore probably the same "ship" tag.
  - `FUN_004C34A0` (the registration switch) has no case for 0x44. That proves nothing, because 0x43 (the flood Act kind) and 0x4C are absent too. `FUN_004CF3C0` was not checked.
  - The flags 6800/6801 most likely serve Chi Bi's fire. Whether they matter for walking is unknown.

### Which "ship" does the user mean? [open, ask]

- **(a) The four big docked ships.**
  - From the west bank via the pier and planks they should be walkable now. *(Superseded: they are not, for the player; see "Deck pass" 1.)*
  - From the river or basin side they are not: the deck is about 1,150 above the basin floor, and the NoEnter rim blocks the edge even where the heights meet.
  - If the user tried the gangway, the suspects are, in order:
    1. the rim/cabin NoEnter;
    2. the PS2-converted pier (117) and planks (115), whose type 47 is voted, not proven, and which may not act as a floor in game;
    3. the deck pairing (S07 140 at 0.71).
- **(b) The small rider boats.** These are the type-2 template boats (`ps2_maps.md` §14.5) that units get on water (`FUN_004D0BD0`). Their matrix is written directly and never re-hashed into the collision grid, so nobody can stand on another unit's boat, even on stock maps. That is not a port bug. The fleet's spawn cells are not wet (BurnedCell bit 3 off), so the fleet itself should not get them.

**Test route.** Start on the west bank at about (41000, 47500) and walk east along z ≈ 47,500 onto the pier, plank and deck. Then try stepping across the deck's rim cells. *(Still the right route; "Deck pass" 4 says what each outcome means.)*

### Fix (data; `stage_cells.py`) — do it regardless, it is the stock recipe

- **Rule.** In `stage_cells.build`, for each deck placement (the Chi Bi model-140 family, here model 93), take its hash-inserted floor cells (`object_footprint`) and set **NoEnter = 0 and SlopeCell = 0**.
  - Apply this **after** any SlopeCell recipe (see the §18 work on `SLOPECELL_SLOP`).
  - Leave the plank and gangway cells as they are (stock keeps them).
- **Expected change:** about 4 × 132 cells, on S26 only. *(As built: 4 × 96, the cabin only; see "Deck pass" 3.)*
- **Validate** with `stage_cells.py validate new` and `sdf_compile.py holes new`.
- **Residual effect:** players can walk off the deck edge and drop about 1,150 into the basin. That is the same as on Chi Bi, where it is 850. *(Not built: the edge ring is kept.)*
- **If the gangway test still fails after this,** check the in-game floor hit on the pier and plank (type 47 voted) next.

### Deck pass (2026-12-18): cells built; the real blockers are a player-only wall and a floor gap

Static work only. Scratch scripts are in the session scratchpad `deck/` (`board.py`, `moat.py`, `cover.py`, `k33.py`) and are not kept.

**1. Player-only walls across every boarding route [high for the data and the exe reading; not tested in game].** This is the most likely cause of "I can't walk on the ship" (the test in 4 tells it from 2).
- **The walls.** Model 100 (S07 168, from PS2 kind-33 groups 965-968, flags 0x80100) is a single Coll quad, 1,000 wide and 2,100 tall (local x −500..500, y −100..2,000), with no mesh. It is type 240, and it stands across a plank route at all four of its placements:

  | Placement | Blocks |
  |---|---|
  | (45000, 47500), ry −1.57 | x 45,000, z 47-48 k: the pier → plank join of deck 1 |
  | (47500, 50000), ry 0 | z 50,000, x 47-48 k: plank 115 at (47000, 50000) |
  | (51000, 52500), ry −1.57 | x 51,000, z 52-53 k: the z 52,000 planks onto deck 3 |
  | (68500, 45000), ry 3.14 | z 45,000, x 68-69 k: plank 115 at (68000, 45000) |

- **Why type 240 stops only the player.** Its type row is `+0x0C 1, +0x14 2, +0x38 1, +0x5C 1`.
  - The wall loop in `FUN_004b17c0` (0x4b1b65) compares row +0x38 with the walker's class, stored at +0x138 of the move query (`FUN_004d8dc0` → `FUN_004d8c10` → `FUN_00484ef0` → `FUN_004b5510`, 0x4b5a61). 0 hits everyone; 1 hits class 1 only; 2 hits class 2 only.
  - The class is unit vtable +0x108:
    - `CActHuman` / `CActPlayer` (0x4e5bc0) return 1 when `+0xE8 & 3`, the player bits (`texture_upscale.md`), and 0 otherwise.
    - `CActHorse` (0x4f8200) returns 1 when its rider has those bits, and 2 otherwise.
  - So type 240 is a **player-only** wall, on foot or mounted. NPC officers walk through it. The other type-240 parts behave the same way: the cabin door of model 93 (part 162, 379 tall) and the cabin plate 116 (a floor for `FUN_004b1070`, which tests only +0x14).
- **Flood fill.** 50-unit grid from the Allied camp. A step is allowed when the height changes by at most 100 and the NoEnter walk code allows it. Walls are the non-flat Coll of +0x14 = 2 parts that span y 8,250-8,350, filtered by +0x38.

  | Walker | Piers | Planks | Deck floor (each deck) |
  |---|---|---|---|
  | Player | 5,172 / 5,184 | 2,600 / 5,482 | **0-40** of about 8,100. Model 100 is the only wall hit on the route |
  | NPC on foot | 5,172 | 5,482 / 5,482 | 3,784-3,824 (47 %: the deck frame only, see 2) |
  | Player, model 100 removed | 5,172 | 5,482 | 3,784-3,824 |
  | Player, model 100 removed and the gap of 2 filled | 5,172 | 5,482 | 8,584-8,624 of about 11,300 (76 %; NPC 83 %, which includes the cabin) |

- **When the PS2 opens them [med-high].** The walls sit on the AI area links that gimmick records 8 and 9 switch. Those links are closed at ev0 and at the ev49 flood, and reopened at ev34 when the fleet arrives (§2; `ps2_maps.md` §17.5). Area centres are in 1000-unit cells:

  | Link (area ids) | From → to | Crosses |
  |---|---|---|
  | 0x39-0x50 (57-80) | pier 1 (42, 47) → deck 1 (47, 47) | wall 1 |
  | 0x3B-0x50 (59-80) | planks (47, 52) → deck 1 | wall 2 |
  | 0x3B-0x56 (59-86) | planks (47, 52) → deck 3 (53, 52) | wall 3 |
  | 0x54-0x16 (84-22) | deck 4 (65, 47) → the south-east shore (66, 40) | wall 4 (closed in both records) |

  - **ev34 points at the same spots.** Its negated C300 cells (44, 47), (50, 52), (47, 50) and (68, 44) are exactly the four 1000-unit squares just in front of the walls. Each wall's Coll normal faces that square: −x, +z, −x and −z. So the fleet waits while the player stands in a doorway.
  - **Reading.** On the PS2 the docks open to the player at ev34 and close at the flood. The kind-33 groups (`c` links 890-902) are probably the collision half of those link switches. The PS2 handler was not traced.
  - **The PC never opens them.** `FUN_005299f0` (records 8/9) only rewrites the link bytes of the area-node table (`[0x75C430]` + 0x356D8 + area·0x44C). It does not touch object collision. So the PC walls stay up after ev34, which is when the user tried.
  - **Facing.** If the wall test is one-sided, which was not read (`FUN_004b9ee0` → `FUN_004b6d30` / `FUN_004b67b0`), it blocks a walker on the normal side, the shore side. Boarding from the shore is blocked either way.
- **Fix options.** Option (a) is built; see 5 below.
  - (a) Drop the three switched walls (1-3) and keep wall 4. Boarding is then always open, which is looser than the PS2 (ev34 → ev49 only). Since "Deck pass" 6 wall 4 is dropped as well. The ev34 guard still works, because it is an area test.
  - (b) Make them switchable: an Act-driven show/hide of model 100 performed by records 8/9 (needs a DLL or gimmick kind with Act hide/show; none is decoded for static props).
  - (c) Retype them as class-2 walls (+0x38 = 2: NPC and riderless horses). That reverses who is blocked, so probably not.
  - Each is a `stage_layout` change, followed by the §16.7 rebuild order.

**2. A 500-unit floorless gap inside each deck [high for the data].**
- **The gap.** The PC deck Coll (S07 140, part type 159) is a frame with a hole of local 500..3,500 × −7,500..−1,500. The PS2 deck Coll (group 887 member 155) has a smaller hole, 1,000..3,000 × 2,000..7,000 (PS2 z), and the PS2 plate (group 957, now model 116) fills it exactly.
  - Chi Bi fills the PC's larger hole with **raised terrain** (2,590 under a 2,600 deck).
  - On S26 the terrain under the deck is 7,050. So a 2-cell ring between the frame and the plate has **no floor at 8,200** and is NoEnter 0. A unit stepping into it falls about 1,150.
  - It also cuts the plate, and the officers spawned on it (10, 27, 29), off from the frame.
- **The cells are not the fix**, since it is a missing floor.
  - **Proposed:** widen model 116's converted Coll to local x 500..3,500, z −7,500..−1,500, as a `stage_layout` hook like `stage_gimmick.apply`.
  - Then rerun `stage_layout.py 25`, `stage_water.py build 25`, `stage_cells.py build` and `stage_logic.py files 25`, and the validates of `ps2_maps.md` §17.7. `ps2_props validate 25` will need to allow the widened rectangle.
  - **Built**; see 5 below. It needed no change to `ps2_props validate`, because the plate has no H mesh.

**3. Built: NoEnter / SlopeCell on the decks (`stage_cells.deck_cells`, `DECK_CLEAR = (25,)`).**
- **Rule.** Inside the floor outline of each type-159 deck placement, NoEnter and SlopeCell become 0 on the cells that object floor within ±100 of the deck's y covers **completely** (10 × 10 samples per cell; floor = flat Coll of parts with row +0x14 ≠ 0). It runs after the SlopeCell recipe, so `S26_2-SlopeCell` gets the same cells.
- **Check on stock** (`stage_cells.py validate decks`). On the stock decks' fully floored cells, NoEnter and SlopeCell are 0 on 3,059/3,059 cells (S07), 484/484 (S16) and 885/885 (S21). The PS2 codes would block 172 and 8 of them.
- **Narrower than planned (§4 Fix).** Only fully floored cells are cleared: 1,280 per map, of which 384 changed, 4 × 96, the cabin block. The partly floored edge ring keeps its PS2 code. Past it is the 1,150 drop into the NoEnter-blocked basin, a one-cell pocket, unlike Chi Bi's walkable river. The railings (type 160) have gaps, and the plank joins are NoEnter 0 already.
  - **Effect.** Reachability does not change, because the cabin is walled and the door wall is player-only. NPCs can now enter the cabin, as on Chi Bi.
- **Other maps.**
  - S24 Jiang Dong has the same donor deck (model 78, four placements at y 5,000), but its PS2 codes block all 1,240 deck cells. On the PS2 its decks cannot be boarded, so it is not in `DECK_CLEAR`.
  - S25, S27 and S28 have no type-159 decks. S27 model 75 (S07 143) is a 1,000² dock plank, not a ship.
- **Files.** Only these changed; md5 over `extracted/port/stage_maps` before and after, everything else byte-identical:

  | File | md5 |
  |---|---|
  | `ps2_25/stage26-NoEnter.celbin` | 5490ab9ea08a05e9ea41c63a91f6bb6f |
  | `ps2_25/stage26-Slope.celbin` | 5490ab9ea08a05e9ea41c63a91f6bb6f |
  | `ps2_25/S26-SlopeCell.bin` | 5490ab9ea08a05e9ea41c63a91f6bb6f |
  | `ps2_25/S26_2-SlopeCell.bin` | 956ee782770e426d2e99449169f04ca2 |
  | `ps2_25/files.tsv` | 8afceb9bc6f35efb8e89304703116ee3 |

  Each cell file changes 384 cells (1 → 0), all inside `deck_cells`.
- **Checks passed:** `stage_cells.py validate new` (S26 deck check ok; alg sec1 against NoEnter 0.989 → 0.984, the cabin), `validate decks`, `sdf_compile.py holes new` (0 walkable holes), `stage_water.py validate` (0 failures), `stage_wet.py validate`.
- **Not affected:** minimap. `mm26.lzp`'s alpha is the PS2 art's, not NoEnter.
- **BurnedCell cover** (both states): all 2,472 cells under the floor triangles of models 93, 115, 116 and 117 carry bit 1, and all 1,997 cells under any triangle of models 93, 100 and 116 carry bit 2. 0 are missing.
- **Residual.** `alg26` (the PS2 AI grid) still blocks the 384 cabin cells. That is inert while the cabin is unreachable, but redo it together with the gap fix (2).

**4. In-game test that tells 1 from 2.** Walk the old route at z ≈ 47,500 from (41000, 47500) going east, after the fleet has arrived.
- Stopping dead at about x 45,000, at the pier's east end, means the wall (1).
- Reaching the deck and then dropping beside the cabin, at about x 46,500 or z 46,500-47,000, means the gap (2).
- An NPC officer walking through the same spot confirms that the wall is player-only.


**5. Built (2026-12-18): walls 1-3 removed and the plate widened (`tools/stage/stage_decks.py`, hooked into `stage_layout.build` for k = 25).**
- **Walls.** `drop_walls` drops the placements of PS2 groups 965, 966 and 967, after checking that each is kind 33 and paired with S07 168. Group 968 (wall 4, on the link that both records keep closed) stayed then; it is dropped too since 6.
  - **Deviation from the PS2:** the player can board at any time, not only from ev34 (fleet arrives) to ev49 (flood). The ev34 "player not in the doorway" test still works, because it is an area test.
- **Plate.** `widen_plate` replaces the Coll of the converted plate model 116 (PS2 groups 957-960; checked to be 1000..3000 × −7000..−2000 at y 0 before the change) with the frame hole 500..3500 × −7500..−1500, plus a 20-unit overlap onto the frame so there is no seam. It also updates the model-table bbox.
- **Rebuild:** `stage_layout.py 25`, `stage_water.py build 25`, `stage_cells.py build`, `stage_logic.py files 25`.
  - First, a rerun of the layout with the hooks disabled reproduced all 12 layout outputs byte for byte.
  - The md5 over `extracted/port/stage_maps` changed only on these files. The model ids are unchanged: model 100 keeps one placement.

  | File | md5 |
  |---|---|
  | `ps2_25/S26-Opl2.bin` (1,004 → 1,001 placements) | a39ed7d40ce1d170a5d542753c1cdf63 |
  | `ps2_25/S26-Coll.bin` | b6a6a9786c16da2cb914db9b244c7388 |
  | `ps2_25/S26-ModelC.bin` | 389a75f4df2e4c8e821c86c483eaf5d1 |
  | `ps2_25/manifest.tsv`, `converted.tsv`, `files.tsv` | af3273895190…, 4d83f816abc4…, 780ee50f5a7a… |

- **Unchanged:** both BurnedCells, NoEnter, both SlopeCells, step/step2, Opl2w, ModelR, FloodRise, the g1t files and the SDF. BurnedCell is unchanged because the dilated bits 1 and 2 already covered the gap and the wall cells.
  - Cover check: in both BurnedCells, 2,728 floor cells have bit 1 and 2,245 cells have bit 2. 0 are missing.
- **Validates passed:**
  - `stage_decks.py validate 25`: only wall 4 is left (since 6: none), and 0 of 4 × 28,800 samples over each frame hole lack a floor at deck height.
  - `ps2_props.py validate 25`: 9,399 checks, 0 failed.
  - `stage_gimmick.py validate 25`: 12/12, so the floodgate is unaffected.
  - `stage_layout.py gates` (14 right) and `camps`.
  - `stage_cells.py validate new`: S26 decks ok; 1,792 fully floored cells now, which includes the gap.
  - `validate decks`, `sdf_compile.py holes new`, `stage_water.py validate` (0 failures), `stage_wet.py validate`, `stage_logic.py validate`.
- **Flood fill on the built data.** The deck numbers are per deck, out of about 11,300 points:

  | Walker | Deck floor | Planks |
  |---|---|---|
  | Player | 8,584-8,624 (76 %) | 5,440 / 5,482 |
  | NPC | 9,304-9,344 (83 %) | 5,482 |

  - The remainder is the walled cabin, whose door is a player-only wall (part 162). NPCs can enter it.
  - All seven fleet spawn points (units 10 and 24-29) connect to the Allied camp, for the player and for NPCs.
- **`alg26` is left as the PS2 grid.**
  - Its walk grid (sec 1) is free on all 1,408 deck cells outside the cabin, the old gap included, because the PS2 had floor there. It blocks only the 384 cabin cells.
  - The cabin is a walled dead end, and the PS2 also blocks it.

**6. Wall 4 removed (2026-12-26).** Play test: "not every part of the boats is accessible, especially from Cao Cao's side".
- **Cause.** Wall 4 (PS2 group 968, (68500, 45000)) faces the south-east shore. It stood across the only plank from Cao Cao's side to deck 4. The decks could be reached from the west pier only.
- **What the PS2 did [open].** Records 8 and 9 both close the AI link 84-22, although the area file has it open (2 / 2). Whether the wall itself ever opened was not found in the ELF. For opening: ev34 waits until the player is off the square in front of each of the four walls, (68, 44) included. The stock PC maps 12 and 13 dropped all seven walls of this kind. So this may be freer than the PS2.
- **Fix.** Group 968 joins `DECKS[25]['drop_groups']`. The link for the AI stays as it is.
- **Flood fill** from (66500, 41000), limited to that shore, the plank and deck 4: player on foot 0 points before, 12,034 after; on a horse 0 / 11,121; soldiers 12,682 both times. Nobody ends in the basin.
- **What stays closed, as on Chi Bi:** the cabin (its door is a player-only wall) and the strip outside the railings. The reachable part of a deck has the same shape as on the stock ships of S07. The PS2 blocks the strip too; behind it is the 1,150 drop without a way out.
  - The AI grid (sec 0) blocks 648 of the deck cells, as on the PS2.

## 5. Issues 2 and 3 — bases and ships on the minimap [high for the cause]

### Why nothing shows

- **The new maps have map-only minimap rows.** `ps2maps.cpp` builds `g_minimap[26] = {0, 0, 135, 136, 136, 320, 256}`: **0 gimmick glyphs and 0 base glyphs**. mm26.lzp holds only the map art (`minimap.py`; `map_extension.md` §2.2).
- **So nothing is drawn per base.** No base squares appear in force colour and the owner never changes colour, whoever holds the base.
- **Capture itself is generic code and very likely works [med-high].** `FUN_005277D0(camp, …)` sets the owner (+0x1EC), HP from the table at 0x74F380[type] and +0x1F4 = 1, then calls `FUN_00426C70` and `FUN_00543D10`. It is driven by area26 sec 3 (9 camps, PS2 format verbatim) and sec 4. The base-name banner and bonus ev76/ev78 (take bases 3 and 5) use the same state.
- **"Bannermen don't populate the base"** [low-med]. The garrison spawns from the camp type and area, through the same generic path, so I expect it works and is just invisible on the minimap. It was not traced to the spawn code. **Test:** capture Tong Gate North Post (base 3) and watch whether ally soldiers appear there and whether the camp name banner shows the Allied colour.

### How the stock minimap draws bases

- **Row** 0x753B70 per map: `{n_gimmick, n_base, map rect, first gimmick rect, first base rect, f32 W, H}`.
- **Rects** 0x713910, 16 B each: `{0, sub, x, y, w, h, tex w, tex h}`, entries 0-271. They are atlas cut-outs from the area to the right of the map in mmNN.
  - Example, map 9 (row `0, 11, 135, 136, 136, 320, 256`): rect 135 is the map at (0, 0), 320 × 256. Rects 136-146 are its 11 base glyphs, cut from x 320-511 with **per-base sizes**:

    | Rect | Size |
    |---|---|
    | 136 | 44 × 44 |
    | 137 | 20 × 20 |
    | 138 | 48 × 36 |
    | 139 | 32 × 32 |
    | 140 | 32 × 44 |
    | 141 | 20 × 20 |
    | 142 | 32 × 32 |
    | 143 | 20 × 20 |
    | 144 | 32 × 32 |
    | 145 | 40 × 44 |
    | 146 | 20 × 20 |

    Each glyph is an outline of that base, not a generic icon.
- **Positions.** Table 0x7655E8 (.bss, f32 x, y per rect) is filled entry by entry by the static initializer around 0x6D9870. The position is 4 × the world position / 1000, i.e. texels at 250 units per texel. Whether that is the top-left or the centre was not verified.
- **Glyph k's colour** (0x561860 loop, 0x561BC0) is the force colour of camp k's owner: camp +0x1EC → force record +0x10 → colour table 0x753B5C. It is neutral while camp +0x1F4 ≥ 2.
- **Gimmick glyphs** show according to the bitmask battle +0x6BE38 (copied to +0x56C at 0x561860). S26 record 6 clears bit 0 at ev0 and record 7 sets it at ev49.
- **Map 7 (Chi Bi)** is the only map whose gimmick glyphs move. `FUN_004CB7D0` lerps them between two rects using the kind-0x46 gimmick records (≤ 4, manager +0x18, stride 0x148) and **hard-coded path tables at 0x74DA30 / 0x74DAB0** (plus a kind-0x45 record at +0x10 with a fixed 19,000 distance and target 0x74DB60).

### Built (2026-12-18): base glyphs on maps 24-28

Built as option (b) below, for all five new maps; see `ps2_maps.md` §19. Verified offline (`verify_ps2maps.py` reports 0 mismatches; `minimap.py glyphs check` reports 0 problems). Not yet tested in game.

- Tong Gate's row is now `{0, 9, 135, 312, 312, 320, 256}`.
- Glyphs (top-left in map texels, size):

  | Base | Name | Top-left | Size |
  |---|---|---|---|
  | 0 | Cao Cao's Main Camp | (256, 32) | 32 × 32 |
  | 1 | North River Post | (204, 64) | 20 × 20 |
  | 2 | River Watchpost | (248, 80) | 20 × 20 |
  | 3 | Tong Gate North Post | (56, 104) | 20 × 20 |
  | 4 | East River Post | (220, 104) | 20 × 20 |
  | 5 | Tong Gate East Post | (88, 112) | 20 × 20 |
  | 6 | Alliance Main Camp | (64, 188) | 32 × 32 |
  | 7 | North River Gate | (208, 32) | 4 × 12 bar |
  | 8 | East River Gate | (276, 84) | 12 × 4 bar |

Corrections to the design below:
- Positions are the **top-left**, 4 × the camp's area-cell **bbox minimum**, not the cell centre.
- The stock glyphs are **solid white**, not outlines.
- 0x561A2D/0x561A34 are **rect** table reads, not position reads.
- Option (a) could not serve maps 25, 27 and 28: the index ranges after their reused rects are too short.

### Design: base glyphs for map 26 (DLL plus data)

1. **Atlas (data, `minimap.py`).** mm26.lzp is already 512 × 256 with the map in x 0-319. Draw 9 base glyphs into the free x 320-511 area, as outline or filled shapes sized like stock glyphs:
   - main camps 0 and 6: 44 × 44;
   - posts 1-5: 32 × 32;
   - river gates 7 and 8: 20 × 20.

   Use white or grey pixels with alpha, if the stock glyphs are tinted (check one stock mm file's glyph pixels against the force colour table; I expect white).
2. **Rects and positions (DLL, `ps2maps.cpp`).** Two options:
   - **(a) Runtime overwrite, the smallest change.** Reuse map 9's rects 136-144 (map 26 already shares rect 135) and write the atlas boxes and positions when a battle on map 26 loads.
     - Positions: 0x7655E8[136..144] = 4 × (camp area world x, z) / 1000, using the area cells of §1 (offset by −w/2, −h/2 if the position is the top-left).
     - Atlas boxes: write them into 0x713910[136..144] (the table is in .data, so make it writable or relocate it).
     - Snapshot both stock ranges at DLL init, after the static initializer has run, and restore them when the battle map is not 26.
     - Set the row to `{0, 9, 135, 136, 136, 320, 256}`.
     - Risk: map 9 (stock) must get its own values back. Do the restore in the same battle-load hook, before `FUN_00561470` builds the sprites.
   - **(b) Relocation, clean but bigger.** Copy both tables into DLL buffers of 272 + N entries and repoint every reference:
     - position table: 0x5614A6/B4/BE/DC, 0x56152F, 0x56153C, 0x5616B9, 0x5616D3, 0x561902, 0x561957/5E, 0x56198A/91, 0x561A2D/34;
     - rect table: the 0x713914-0x71391E field reads in the same functions.

     Fill the new positions after the static initializer. This also unlocks dedicated rects for maps 24-28. Use the existing `RELOC` framework, as for T-MINIMAP.
3. **Verify [needed before building].**
   - Whether a position is the glyph's top-left or its centre: compare one stock map's 0x7655E8 entry, read from a static-init store, with that camp's area cell.
   - That the glyph-loop index k maps to camp k (sec 3 order). I assumed this.

### Design: the ships (gimmick glyph), optional

- `n_gimmick = 1` with a static ship-cluster glyph at the docks (one rect, visibility bit 0), shown from ev34 and hidden after the flood. This needs a gimmick record that sets a bit at ev34. PS2 record 9 (performed at ev34) is the area-link reopen, so a new record id (a free k such as 14) would be needed, plus a scenario change to perform it. That is low value.
- Moving ship glyphs like Chi Bi's are hard-wired to map 7's kind-0x46 tables, so they are not worth it.
- The fleet officers already show as unit dots once they are deployed.

**Ship arrival on PS2 vs PC [low-med].** The scenario only deploys units on the docked ships at ev34. Dialogue 5 ("ships … approaching from the east") suggests the PS2 ships may be hidden until then or sail in (PS2 kind-27 groups carry `c` links 414-420 / 838-872, not decoded). On PC the ships are group −1, so they are always there and static. Making them appear at ev34 would need Act-driven visibility (a gimmick kind with Act hide/show). Not designed here; ask the user what PS2 shows.

## 6. "Prevent the officers from defecting" — what the scenario allows [high for the data, med for the reading]

- **ev62** (generals 31-33 join Cao) needs **ev61**, which needs ev59 (Han Sui has defected), Cao Cao (7) alive, Han Sui alive, and at least one of 31-33 alive.
- **ev59** (Han Sui defects) has many triggers:
  - ev58, which follows ev45 "Cao's units reached the Allied camp";
  - ev46, all fleet officers defeated;
  - timer 4 reaching 3:00 (timer 4 starts at ev56, right after the flood or ev46);
  - the player near Cao Cao;
  - after the flood, Ma Chao leaving the Allied camp rectangle (2, 10)-(10, 13), which is x 8,000-43,999, z 40,000-55,999.

  So once the flood (or the fleet's defeat) has happened, Han Sui defects **at the latest 3 minutes later**, whatever the player does. This is the historical betrayal and is scripted.
- **The only ways to keep 31-33 on side:** defeat Cao Cao (victory, ev72) before ev61, or have the generals already defeated. Boarding the ships doesn't stop the defection in the data. Defeating the whole fleet (ev46) actually **triggers** ev59 at once.
- **Why the ship still matters** [med].
  - The fleet spawns at the docked ships (§4). If the player can't board, they can't fight the fleet there, so ev46 is harder to reach and the fleet's advance (ev35-ev39) can't be intercepted at the docks.
  - The flood (ev49) can still wash them away; the docks are in flood group 0.
  - The user may also be remembering "Escape by ship!" (ev48), which is the player at the docks when the gate breaks.
  - Once boarding works (§4, after the user's answer and the test route), all of these become possible again.

## 7. Prioritized fix list

| # | Fix | Owner | Overlap / status |
|---|---|---|---|
| 1 | Install the S26 gimmick records (`install_new_maps.py --install --gimmicks=26`) and test the floodgate → ev41 → ev49 chain in game. Route: clear the enemies around all three generals (or defeat them), wait for the fleet (msg 14), then break the gate. The flood follows at once in solo play | User test (data built) | **Floodgate work, 38d4ff5.** No new work. The wipe-out (§3) comes with it |
| 2 | Ships: **built** (§4 "Deck pass" 3 and 5). The cells are cleared on the fully floored deck cells; the player-only walls 1-3 (model 100) are removed, and since 2026-12-26 wall 4 as well ("Deck pass" 6); the cabin plate (model 116) is widened over the 500-unit gap. Deviation from the PS2: boarding is open from the start, not only from ev34 to ev49 | `stage_cells.py`, `stage_decks.py` (via `stage_layout`) | Needs an in-game test (§4 "Deck pass" 4). Any layout rerun applies it automatically; follow it with the §16.7 order |
| 3 | Base glyphs on the minimap: atlas glyphs in mm26.lzp, row n_base = 9, rect and position entries (§5, option a or b) | DLL (`ps2maps.cpp`) and data (`minimap.py`) | **BUILT 2026-12-18 for maps 24-28** (`ps2_maps.md` §19, option b). Needs the new DLL and the reinstalled `mmNN.lzp` (`install_new_maps.py --install`) |
| 4 | Confirm capture and garrison in game (capture base 3 or 5; also bonus ev76/ev78) | User test | None |
| 5 | Optional: a ships / flood glyph on the minimap (gimmick glyph, bit 0 is already toggled by records 6/7) | DLL and data | Uses the records of the floodgate work |
| 6 | Optional: ships appear at ev34 (PS2 behaviour to confirm first) | Data (Act-driven visibility) | Undecoded PS2 kind-27 `c` links |
| 7 | Low: PS2 op 620 (6 uses), Act 2 (disarm) has no record | Scenario / logic | §17.8 already lists Act 2 |

## 8. Out of scope here

- Horses snagging on water-to-land ledges.
- Draw distance / LOD pop-in and anisotropic filtering.
- Shi Ting highlights.

These come from the same user feedback; they are tracked separately (TODO 2026-12-18).
