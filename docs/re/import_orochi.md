# Tadakatsu Honda and Orochi: source and plan

Study (2026-12-24). Sections 1-9 are the plan. The two test builds in section 10 are made and played; each says what is not seen yet. The template is the Meng Huo import ([character_import.md](character_import.md)).

Marks: **[high]** = read from the files or the code, or measured. **[med]** = inferred from several facts. **[low]** = a guess.

Words: **square** = normal attack button, **triangle** = strong attack button. N1, N2 … are the hits of the square string. C1 … C5 are the charge attacks; a letter gives the follow-up (C3a, C3b). All frame numbers are 1/60 s. **WOZ** = Warriors Orochi Z (PC, 2009), **WO3U** = Warriors Orochi 3 Ultimate, **WO4** = Warriors Orochi 4.

## 1. Result

- **Source: WO3U (sold on Steam) for body, texture, weapon and moves.** All three characters were found in it, move containers included (section 6.2). It holds the same moves as WOZ, plus one new charge attack for Tadakatsu. Players need only WO3U. [high]
- **WOZ stays our reference**, not a condition for players: its files have names, and it is the only known place for effects, sounds and voices so far. The bullet table is known in both games (6.5). Sections 3, 4 and 5 were measured on WOZ; 3.4 and 5.6 say what differs in WO3U.
- **The Renbu fit is possible, and mostly with data only.** The Orochi square string already repeats a pair (or a group of three) of hits, and those hits join into a loop. That is what the DW6 endless rank needs. [high for the joins, low for the feel]
- **Recommended design: C (section 5.3).** The square string becomes the Renbu chain. The triangle branches after N1, N2 and N3 stay, with one small hook. The C4 rush becomes the strong chain. C1 becomes the held strong attack.
- **Charge attacks:** in WOZ they leave only from N1, N2 and N3. WO3U adds **C5 for Tadakatsu** (after N4). Orochi and Orochi X have no C5, and nobody has a C6 or an attack after N5. The length is in the follow-ups: C1 has 3 parts, C2 has 3 or 4, C3 has 3, C4 has 3 (Orochi) or up to 9 (Tadakatsu). [high]
- **First test: Tadakatsu's square chain on Zhao Yun's slot, with Zhao Yun's body and spear.** Data files only.
- **Proposal for the author (question 5): test Orochi's chain on Lu Bu's slot before it.** In WO3U his hits join within 0.5°, so the converter has only the links to build. But two of his nine hits (N2, N9) are projectiles and need a stand-in hit, and his loop has three hits, not two.
- **The biggest risk** is not a limit of the engine. It is the look and feel of links that we must build ourselves (section 4.4).

## 2. The DW6 chain rules

Tool: `python -I tools/moveset/renbu_chain.py <set.bin> [<body.g1m>]` prints the graph per rank and measures every join.

### 2.1 How the engine picks the next attack [high, read from the assembly]

| Button | Condition | Next slot | Code |
|---|---|---|---|
| square, not attacking | action flag `0x2000` / `0x1000` / `0x800` with 60 frames of run / none | 0x17D (or 0x17A) / 0x160 / 0x15D / 0x140 | `FUN_005108f0` |
| square, in a chain hit (`+0x00` bit 4) | bit 5 clear | the **lowest** slot whose parent (`+0x08`) is this slot and whose gate has bit `1 << rank` | `FUN_00510b50` → `FUN_00512e40` |
| square, in an endless hit | bit 5 set | in 0x14C: 0x14D. Elsewhere: 0x14C while the rank is 4 and the loop counter is below 3, else 0x152 | `FUN_00510b50` |
| square, in any other attack that can be left | `+0x0B` is not 0xFF | 0x140 again, starting at its frame `+0x0A` | `FUN_00510d10` |
| triangle, not attacking | – | 0x153 (AI officers: 0x1A3, then 0x153) | `FUN_00511010` |
| triangle, in **any** square hit | bit 24 set, `+0x0B` is not 0xFF | **always 0x153** | `FUN_00511010`, 0x511163 |
| 0x153, triangle released | – | 0x154 (tap: the strong chain) | `FUN_005111e0` |
| 0x153, triangle held to the end | gate | child of 0x153: 0x15C, 0x1A6, 0x1A7, 0x1A8 for rank 1-4 (held strong attack) | `FUN_005111e0` |
| triangle, in the strong chain | bits 6 and 8 set, time ≤ `+0x0A` | lowest child with the rank gate | `FUN_005112c0` |

More rules:

- Bits 0-3 of `+0x00` are ranks 1-4. **Bit 4 is not a rank.** It marks a square hit; bit 6 marks a strong hit.
- The rank is actor `+0x11D`. During Swift Attack and during a Musou attack it is 4. AI officers can reach rank 4; a player needs the two skills ([renbu_musou.md](renbu_musou.md)).
- `+0x0B` = the frame at which a square hit is cut. `+0x0A` = the frame at which a strong hit is cut, and for 0x140 its start frame when it follows another attack.
- **The cut in a chain is hard: the code asks for a blend of 0 frames** (0x510C4F ff., second argument of `FUN_004e21a0`). The start of a strong attack and the restart at 0x140 pass −1; whether that means the default blend of the action record (`+0x0E`) was not settled. The stock clips are made for this. In the stock square chains that were measured (Lu Bu, Zhang Fei) the pose at the cut frame and the first pose of the next clip differ by **1-2° on average**. A few strong links are worse (up to 23°).
- The search does not know which button was pressed. It takes the lowest slot.

### 2.2 The chain never ends, at any rank [high]

At ranks 1-3 the last child is a **link**: a clip of 0.2-0.6 s without a hit, whose next action (`sec0 +0x0C`) is 0x140. So N1 starts again by itself. At rank 4 the chain goes on into 0x14C / 0x14D:

```
rank 1   140 141 142 143 ─ link 14E ─► 140 …
rank 2   140 … 146       ─ link 14F ─► 140 …
rank 3   140 … 148/14B   ─ link 150 ─► 140 …
rank 4   140 … 148/14B ─ 151 ─ 14C 14D 14C 14D 14C 14D ─ link 152 ─► 140 …
```

"Infinite" is therefore a loop of two hits, three times, then a link, then the whole chain again. The counter is actor `+0x12C`. It goes up each time 0x14D (or 0x183 on a horse) starts.

| Officer | Hits at rank 1 / 2 / 3 / 4 before the loop | Frames | Forward (units) | Strong chain hits per rank |
|---|---|---|---|---|
| Lu Bu | 4 / 7 / 9 / 10 | 126 / 213 / 288 / 309 | 481 / 798 / 1097 / 1132 | 2 / 3 / 4 / 5 |
| Zhang Fei | 4 / 8 / 12 / 12 | 144 / 259 / 378 / 370 | 385 / 888 / 1360 / 1276 | 2 / 3 / 4 / 5 |
| Zhao Yun | 3 / 6 / 10 / 10 | 101 / 170 / 277 / 265 | 436 / 644 / 828 / 785 | 2 / 3 / 4 / 4 (+ his own extra slots) |
| Guan Yu | 4 / 8 / 10 / 10 | 131 / 270 / 346 / 337 | 664 / 1337 / 1745 / 1737 | 2 / 3 / 4 / 5 |

(Frames include the link or 0x151.) The chain length is free: it is only the parent and gate fields. Power is 25 per hit for most square hits and 50 for strong hits.

The stock links are large moves: they cover 41-131° (mean per joint) in 12-38 frames. This is the yardstick for links that we make.

### 2.3 Slots and their roles

Roles come from the code paths and from Lu Bu's table. [high] for the slots named in 2.1, [med] for the rest.

| Slots | Role | Needed |
|---|---|---|
| 0x140-0x14B | square chain | yes, 3 hits or more |
| 0x14C, 0x14D, 0x151, 0x152 | endless pair, way in, way out | yes (AI officers use rank 4) |
| 0x14E, 0x14F, 0x150 | links of rank 1, 2, 3 back to 0x140 | yes |
| 0x153 | start of every strong attack; tap or hold is decided here | yes |
| 0x154, 0x155-0x15B | strong chain. Pairs share one clip: 155/156, 157/158, 159/15A. The first of a pair is the end of a rank, the second goes on | yes |
| 0x15C, 0x1A6-0x1A8 | held strong attack, rank 1-4 (one clip, more power) | yes |
| 0x15D / 0x15E, 0x15F | attack from a run: square / triangle and its follow-up | yes |
| 0x160 / 0x161 | attack from the fast run (action 6): square / triangle | yes |
| 0x162, 0x163 / 0x165-0x167 | in the air: square / triangle (rise, fall, landing) | yes |
| 0x164 | short end pose | copy |
| 0x168, 0x169 | dodge | copy |
| 0x16C-0x174 | blocked hits | copy |
| 0x179, 0x17A / 0x17B, 0x17C | counter out of a block: square / triangle | copy or fill |
| 0x17D → 0x17E, 0x17F → 0x180 → 0x1C7-0x1C9 | grapple out of the guard, and its success | copy (two actors move together) |
| 0x181-0x183 / 0x184 | on a horse: square loop / triangle | yes |
| 0x185-0x191 (from 0x1A4) | long Musou: the clips of the square chain, one after the other, with a link back | yes, it reuses the chain clips |
| 0x194 → 0x1C1-0x1C6 | short Musou strike | copy at first |
| 0x196, 0x197 | in the air, special | copy |
| 0x198, 0x199, 0x19A (from 0x1A5) | Musou on a horse | yes, reuses the horse clips |
| 0x1A1-0x1A3, 0x1C0 | duel or grapple follow-up, AI strong start | copy |
| 0x1CA-0x1FE | free in Lu Bu's set (Zhao Yun uses up to 0x1DE) | room for custom moves |

A set has about 100 empty attack slots. 0x1FF is never found by the search.

### 2.4 Are custom branches possible? [high]

- **Two square hits from one parent:** no. Only the rank gate can choose.
- **A second strong attack after a chain's strong hit:** yes, with data, by rank.
- **A different triangle attack after each square hit:** **not with data alone.** Every square hit leads to 0x153, and the constant is in the code. A square hit could carry the strong bits 6 and 8 to reach `FUN_005112c0`, but then the search returns its square child (lower slot). Bit 6 is also read by the damage, guard and effect code.
- **With one small hook: yes.** `FUN_00511010` pushes 0x153 twice, at 0x511175 (start frame) and 0x5111A3 (slot). The hook looks for a child of the current slot that has bit 6 and the rank bit, and uses 0x153 if there is none. For such a child the start frame must be 0: in 0x153 `+0x0A` is the start frame, but in a branch attack it is the cut frame. The branch attacks go to high slots (0x1D0 and up). The square search still finds the square child or the link first, because it takes the lowest slot. From the branch on, `FUN_005112c0` runs the follow-ups with data only.
- The hook acts only for sets that have such children. No stock set has a bit-6 child on a bit-4 parent in the player chains; three sets have five of them in 0x187-0x1CA, the Musou part, which `FUN_00511010` must not reach. The hook should also check the motion set number. [high for the count, med for "no side effect"]

## 3. The moves in WOZ

Tool: `python -I tools/woz/woz.py moves <x_act.pac>`. The attack table is described in 6.3.

**Cut** = the frame where the next attack starts. Proof that it is this field (`+0x26`): at that frame Orochi's poses meet the next clip within 1-5°. The field before it (`+0x24`) equals the end of the hit window and gives 60-170°. [high]

**Join** = mean joint angle between the pose at the cut and the first pose of the next move, over 23 body joints. **Forward** = root motion of the whole clip. **Bullet** = a hit made by a projectile or shock wave row.

### 3.1 Tadakatsu (`1769 tadakatsu_act.pac`)

| Move | Clips (length) | Hit window | Cut | Join to next | Forward |
|---|---|---|---|---|---|
| N1 | 129 (47) | 13-17 | 28 | 15° | 111 |
| N2 | 130 (44) | 11-19 | 24 | 14° | 217 |
| N3 | 131 (45) | 10-21 | 24 | 5° (to 133) | 204 |
| N4 | 133 (14, no hit) + 134 (45) | 6-20 in 134 | 19 | 16° (13° at 23) | 110 |
| N5 | 135 (49) | 6-18 | 24 | 8° (7° at 27) | 191 |
| N6, N7 | 134, 135 again | same | same | 16°, 11° | 110, 191 |
| last hit | N4: 132 (74). N6 and N8: 169 (76) | 21-28 | none | ends in the idle pose (1-2°) | 47, 126 |
| C1a-b-c | 145 (106), 146 (75), 147 (81) | 57-62, 26-29, 32-39 | 73, 39, – | 2-6°, 3° | 185, 558, 380 |
| C2a-b-c-d (after N1) | 136 (69), 137 (103), 138 (46), 170 (61) | 24-29, 45-50, 36-41, 5-9 | 38, 54, end | 10° in, 3°, 8°, 32° | 215, 286, 333, 200 |
| C3a-b-c (after N2) | 139 (90), 140 (80), 141 (116) | 24-31, 24-31, bullet 0x17 | 38, 39 | 13° in, 6°, 68° at best | 286, 784, 463 |
| C4 (after N3) | 142 (81, bullet 0xAC/0xAD), 143 (15), then 144 (70) and 171 (65) in turn, 172 (30), 173 (20), 173, 176 (13), 177 (68, bullet 0xB2) | 20-26 (144), 15-22 (171) | 38, end, 36, 32 | 8° in, 4°, 5°, 6°, 4°, then 3-8° | 41, 53, 171, 73, 113, 0 … |
| run attack | 148 (70) | 21-25 | none | – | 688 |
| jump: square / triangle | 149 (24) / 152-154, landing bullet | 13-20 | – | – | 0 |
| horse: square / triangle | 157, 158, 159, 160, then 161 and 174 in turn / 162, 163, 164 + 175 | 11-19 … | 22, 33, 33, … | 7-15° | – |
| Musou | 155, 165, 156; its hits are the clips 129, 130, 169 | – | – | – | – |
| R1 type action | 178, 179, 180 | 12-22 | 28 | – | 55-126 |

The square string has 4, 6 or 8 hits, by weapon level. In the source the pairs N4/N5 and C4b/C4c already repeat.

### 3.2 Orochi (`1717 orochi_act.pac`)

| Move | Clips (length) | Hit window | Cut | Join to next | Forward |
|---|---|---|---|---|---|
| N1 | 129 (50) | 15-19 | 21 | 3° | 202 |
| N2 | 130 (52) | bullet 0x1C7 at 22 | 27 | 3° | 115 |
| N3 | 131 (55) | 19-25 | 27 | 4° | 267 |
| N4 | 132 (51) | 18-24 | 27 | 3° | 218 |
| N5 | 133 (50) | 18-22 | 24 | 2° | 252 |
| N6 | 134 (52) | 19-25 | 27 | 4° (to 132) | 173 |
| N7, N8 | 132, 133 again | same | same | 3°, 4° | 218, 252 |
| N9 (last) | 135 (80) | bullet 0x1C8 at 31 | none | idle pose 5° | 194 |
| C1a-b-c | 136 (100), 137 (65), 138 (84) | 58 + bullets 0x1C9-0x1CB | 67, 34 | 2°, 1° | 93, 127, 16 |
| C2a-b-c (after N1) | 146 (91, bullet 0x1DE), 147 (79), 148 (92) | 38, 32-36, 39-45 | 50, 39 | 4° in, 3°, 3° | 93, 266, 174 |
| C3a-b-c (after N2) | 152 (71, bullet 0x1DF), 153 (61, bullet 0x1C7), 154 (90) | 33, 27, 26-42 | 42, 33 | 2° in, 3°, 8° | 244, 224, 825 |
| C4a-b-c (after N3) | 161 (95), 162 (48), 163 (78, bullet 0x1E2) | 35-41, 16-23, 30 | 44, 26 | 3° in, 4°, 1° | 572, 392, 13 |
| run attack | 139 (63) | 13-20 | none | – | 504 |
| horse | 156 and 157 in turn / 158, 159 | 8-13 | 14, 28 | 12-16° | – |

- **His joins are as clean as those of DW6 itself.**
- **The three clips N4, N5, N6 form a closed loop: 3°, 2°, 4°.**

### 3.3 Orochi X (`1803 orochif_act.pac`)

- His square string uses the same seven clips as Orochi's, byte for byte (129-135). His weapon files `w_shinorochi0-3` are also byte for byte the files of `w_orochi0-3`. [high]
- Only the charge attacks and specials differ: C1 = 136 (bullet), C2 = 146 → 147 → 148 → 153 → 154 (a rising series), C3 = 152 (144 frames, bullet), C4 = 161 (121 frames, bullet). None of them has a triangle follow-up except C2.
- So Orochi X is Orochi's set with other charge attacks. He is cheap after Orochi.

### 3.4 The same moves in WO3U

Tool: `python -I tools/wo3u/wo3u.py moves <game folder> <index>`. WO3U action numbers are in brackets.

| Character | Square string | After N1, N2, N3 | After N4 | Without a square hit |
|---|---|---|---|---|
| Tadakatsu (6873) | N1-N8 (080-089), last hits 084, 088, 08A | C2a-d (0EA-0ED), C3a-c (0F4-0F6), C4 with the full rush (0FE-107, 111) | **C5 (108)** | C1a-c (0E0-0E2), run attack (094) |
| Orochi (6901) | N1-N9 (080-088), last hits 089, 08A | C2a-c (0EA-0EC), C3a-c (0F4-0F6), C4a-c (0FE-100) | nothing | C1a-c (0E0-0E2), run attack |
| Orochi X (6910) | as Orochi | C2 in five parts (0EA-0EE), C3 (0F4), C4 (0FE) | nothing | C1 (0E0), run attack |

- **C5 of Tadakatsu** is new against WOZ: clip 110, 85 frames, one shock wave (bullet) at frame 38, 284 units forward, no follow-up. Join from N4: 10° at the cut, 7° one frame earlier. [high]
- **String length** is that of WOZ. Orochi's cuts are the same. Tadakatsu's clips lost their first frame and one at the end, and his cuts moved by -4 to +2 frames (N1 26, N2-N4 21, N5 22; C1b 35).
- **Orochi's joins are exact in WO3U:** 0.3-0.5° at the cut for the whole square string and for most follow-ups (N2 → C3 2.7°, N3 → C4 1.5°). The converter has nothing to close there.
- **Tadakatsu's joins are rougher in WO3U:**

| Join (14 body joints, both games measured in the same way) | WOZ | WO3U |
|---|---|---|
| N1 → N2, N2 → N3 | 20°, 18° | 35°, 30° |
| N3 → N4, N4 → N5 | 6°, 19° | 9°, 25° |
| N5 → N6 | 10° | 17° (6° with the cut at 24) |
| N1 → C2, N2 → C3, N3 → C4 | 13°, 18°, 9° | 22°, 31°, 13° |

- **Horse:** in the same container (Tadakatsu 0BF-0C7 and 11F-122, Orochi 0BF-0C9 and 11F-121).
- **Second container per character** (7196, 7224, 7233): actions 140-27F. 14A-150 = a special technique with its own button; for Tadakatsu two attacks that alternate (14E and 14F, 47 and 48 frames, cuts 22 and 24). **For Orochi 14A-150 is the Musou that WOZ also has** (see "4. Musou" below), 172-175 a second one, 17C-17E the jump Musou. Jump charge = 168-16A. [high for Orochi's Musou, med for the other names]
- **No twin found in WO3U:** Tadakatsu's jump attacks 152-154, Musou 155, 156, 165 and R1 actions 178-180; Orochi's clips 143-145 and 151. (164-168 are his Musou and have their twins in the second container.) Our chain does not need them. For the jump attacks the WO3U ones replace them (stage 5).
- Some clips of the main container (Tadakatsu 79-82, Orochi 78-81, Orochi X 78-82) have no parent and no WOZ twin. Their use was not established.

## 4. The problems, and how each is solved

### 4.1 Joins

Orochi's square joins are 2-4° (Tadakatsu's 5-16°), because the Orochi engine blends between attacks and DW6 does not. The converter must close each join in the clip itself: over the first 6-8 frames of the next clip it fades the difference out. (A second way: the call that starts an attack, `FUN_004e21a0`, takes a blend length. A hook could pass 4-6 frames for the new sets. This was not tried.) The same source clip then gets one copy per place in the chain. There is room: 512 animation slots per set. [high for the need, med for the method]

### 4.2 Links

We need about 4 links per officer (end of rank 1, 2, 3 and the loop, back to N1). No game has clips for them. A link of 20-28 frames that turns each joint evenly is possible in the converter. The needed distances are small compared with stock:

| Join | Best angle, frame | Stock links |
|---|---|---|
| Tadakatsu: 134 (N4) → N1 | 14° at 45 | 41-131° in 12-38 frames |
| Tadakatsu: 169 (last hit) → N1 | 11° at 67, 44° at 44 | |
| Orochi: N4 → N1, N6 → N1, N9 → N1 | 10° at 49, 11° at 52, 9° at 77 | |

Every WOZ move ends near the idle pose. A link can therefore also use the real end of the move, shortened. That is better than a computed turn.

### 4.3 Retarget

- WOZ clips are G1A version 0042, as in DW6 PC. `tools/anim/g1a.py` reads and writes all 171 clips of the two characters byte for byte. [high]
- The joint numbers differ, so **the clips cannot play directly**. The world rest pose agrees within 3° for every mapped joint except the thumbs (10-11° and 4-5°). The map is in 7.2.
- Test: WOZ Tadakatsu was drawn with his own clips and with Zhang Fei's DW6 clips, and DW6 Lu Bu with Tadakatsu's clips. All poses looked right, with no twisted joints. This was an offline picture, not the game. [high]
- **The weapon is animated apart from the hand** (WOZ joint 37, rotation and position). The shaft slides and changes hands. DW6 does the same with joint 41 (same track type; Lu Bu's and Zhang Fei's clips use it). So 41 takes the motion of 37 with one constant turn of 90°. In that joint's space Tadakatsu's right hand is at 0 and his left at 96 along the shaft, and the blade points the same way (+X) as in the DW6 weapon boxes. [high for the data, med until seen] **Correction for WO3U:** joint 56 of WO3U needs no turn; its world rotation goes to joint 41 unchanged (see "Test build").

### 4.4 Risks for the feel

- **Speed:** WOZ hits follow each other every 19-28 frames (Tadakatsu) and 21-27 frames (Orochi). Stock officers 0-16 need 20-36 for most hits (middle value 26). So the speed fits. The cut frames are data and can still change.
- **Distance:** the forward motion fits. Tadakatsu 456 / 694 / 910 for 4 / 6 / 8 hits, Orochi 695 / 1026 / 1595 for 4 / 6 / 9 hits; stock is 315-664 / 475-1337 / 824-1745. Single moves are too long for a chain (C3b 784, Orochi C3c 825; the longest chain hit of the seven officers measured has 289). They must be shortened or used as finishers.
- **Turning with the stick** (DW6, read 2026-12-25): `FUN_0050ECF0` turns the officer to the stick (+0xA8) only up to the last frame of a hit in the action record (+0x0E and +0x1C), or to the end of the action when byte +4 has the bit 4. A blow that is only a wave has a hit of one frame, so without the bit he cannot be steered after it. Orochi and Orochi X stand still in their Musou and do not have the bit. Turning towards the enemy, and the side of WOZ, were not studied. [open]
- **Reactions:** the WOZ power is 40-90 per hit, stock DW6 is 25-50. Do not copy the numbers. Copy the reaction bytes from the stand-in officer by role (normal, launcher, last hit) and copy only windows and cuts from WOZ.

## 5. Three designs

All tables are for Tadakatsu. "Gate" = ranks that may enter the slot. Joins marked * must be closed or bridged by the converter (above 5°). Frame counts assume a link of 24 frames.

### 5.1 Design A: RAW

| Slots | Gate | Move | Cut |
|---|---|---|---|
| 140, 141, 142 | all | N1*, N2*, N3 | 28, 24, 24 |
| 143 | all | 133 + 134 (N4)* | 37 |
| 14E | 1 | link to N1 | – |
| 144 | 2-4 | N5 | 27 |
| 145 → 14F | 2 | last hit 169*, link | 44 |
| 146, 147 | 3-4 | N6*, N7 | 23, 27 |
| 148 → 150 | 3-4 | last hit 169*, link (rank 3) | 44 |
| 151, 14C, 14D, 152 | 4 | 134*, 135*, 134, link | 23, 27, 23 |
| 154, 156/155, 158/157 | 1-4 | C1a, C1b, C1c | 73, 39, end |
| from 140 / 141 / 142 with the hook | by rank | C2, C3, C4 series | source |

- **After the last hit:** the link starts N1 again, as for stock officers.
- Without the hook, triangle always gives C1. That loses C2, C3 and C4 (15 of 26 attack clips on foot), so A needs the hook to be "raw".
- C1a hits only at frame 57. As the first strong attack it is far too slow (stock: 13-35).
- Chain: 4 / 6 / 8 hits, 137 / 208 / 258 frames, then the endless pair. Rank 3 is one hit shorter than Lu Bu's.
- Work: small-medium. Joins: good. Unused: horse and special clips only, with the hook.

### 5.2 Design B: RENBU BUILD

| Slots | Gate | Move | Cut |
|---|---|---|---|
| 140-143 → 14E | all | N1-N4 as in A, link | 28, 24, 24, 37 |
| 144 | 2-4 | N5 | 22 |
| 145, 146 → 14F | 2-4 | C3a* (30°), C3b (4°), link | 40, 43 |
| 147, 148 → 150 | 3-4 | C4c* (42°), C4b (4°), link | 34, 37 |
| 151, 14C, 14D, 152 | 4 | C4c (5°), C4b (4°), C4c (5°), link | 33, 37, 33 |
| 154, 156, 158, 15A, 15B | by rank | C2a, C2b, C2c*, C2d* (32°), C4d-g* (53°) | 38, 58, 43, 57 |
| 15C, 1A6-1A8 | by rank | C1a → C1b → C1c in one go | – |

- **The chain really grows:** each rank adds stronger moves. 4 / 7 / 9 hits, then an endless loop of the C4 rush (70 frames per pair; stock 40-60).
- Data only. No hook.
- Two joins in the middle of the chain (30° and 42°) have no source clip. They need 8-12 frames each, inside the clip.
- C3b moves about 700 units before its cut. Its root motion must be cut to about 40 %.
- The triangle after a square hit is always the same strong chain, as for stock officers. The Orochi triangle play is gone. The loop repeats a triangle attack on the square button, which may feel wrong for a player of the source game.
- Work: medium.

### 5.3 Design C: RENBU STRING WITH TRIANGLE BRANCHES (recommended)

The square button plays the Orochi string as a true Renbu chain, with its own pair as the loop. Triangle keeps its Orochi meaning after N1-N3. Later in the chain it starts the strong chain, as in DW6.

| Slots | Gate | Move | Cut | Join in |
|---|---|---|---|---|
| 140, 141, 142 | all | N1, N2, N3 | 28, 24, 24 | link, 15°*, 14°* |
| 143 | all | 133 + 134 (N4) | 37 | 5° |
| 14E | 1 | link | 24 | – |
| 144 | 2-4 | N5 | 27 | 13°* |
| 145 → 14F | 2 | last hit 169, link | 44 | 10°* |
| 146, 147 | 3-4 | N6, N7 | 23, 27 | 8°*, 13°* |
| 148 | 3-4 | last hit 169 | 44 | 10°* |
| 149 → 150 | 3 | C3a as the closing sweep, link | 40 | 37°* |
| 151, 14C, 14D, 152 | 4 | N4 (134), N5, N4, link | 23, 27, 23 | 39°*, 13°*, 8°* |
| 153 | all | baked step from idle to 144 | – | – |
| 154, 155/156, 157/158, 159/15A, 15B | by rank | C4b, C4c, C4b, C4c, then C4d-e-f-g by next action | 36, 32, 36, 31 | 4-6° |
| 15C, 1A6-1A8 | by rank | held: C1a → C1b → C1c by next action | 71, 38 | 2° |
| 1D0-1D3, parent 140 | C2a all, C2b 2-4, C2c-d 3-4 | C2 series | 38, 54, end | 10°*, 3°, 8°*, 32°* |
| 1D4-1D6, parent 141 | C3a all, C3b 2-4, C3c 3-4 | C3 series | 38, 39 | 13°*, 6°*, own link |
| 1D7-1DB, parent 142 | C4a all, then one part per rank | C4a, 143 + 144, 171, 144, 171 | 38, 51, 32, 36 | 8°*, 4°, 5°, 4°, 5° |

- Hits: 4 / 6 / 9 / 9 before the loop, 137 / 208 / 298 frames, forward about 460 / 690 / 1150. This is the size of Lu Bu's chain.
- After every branch the square button starts N1 again (stock rule, `FUN_00510d10`), so the attack does not stop: square, square, triangle, triangle, square …
- Damage: 25 per square hit and 50 per strong hit gives the same power per frame as Lu Bu (0.76 against 0.78 at rank 3).
- Crowd control: the box is about 296 units long (Lu Bu 410, Ma Chao 318). The sweeps are 134, 135, 139 and 169. The rush C4 moves through a crowd.
- Unused: 132 (the short last hit) and the R1 actions.
- Work: the chain, the strong chain and the held attack are data only (medium). The branches need the hook of 2.4 (small).

**The same design for Orochi** needs almost no closing of joins:

| Slots | Gate | Move | Cut | Join in |
|---|---|---|---|---|
| 140-143 → 14E | all | N1, N2, N3, N4, link | 21, 27, 27, 27 | link, 3°, 3°, 4° |
| 144, 145 → 14F | 2-4 | N5, N6, link | 24, 27 | 3°, 2° |
| 146, 147 | 3-4 | N7 (132), N8 (133) | 27, 24 | 4°, 3° |
| 148 → 150 | 3 | N9 (135, bullet), link | 60 | 4° |
| 151 | 4 | N6 (134) | 27 | 2° |
| 14C, a free slot, 14D | 4 | 132, 133, 134: a loop of three | 27, 24, 27 | 4°, 3°, 2° |
| 154, 156, 158, 15A, 15B | by rank | C2a, C2b, C2c, C3b* (30°), C3c | 50, 39, 51, 36 | 3°, 3°, 8° |
| 15C, 1A6-1A8 | by rank | held: C1a → C1b → C1c | 67, 34 | 2°, 1° |
| from 140 / 141 / 142 | by rank | C2, C3, C4 series | source | 4°, 2°, 3° |

The loop of three is data only: 0x14C without bit 5 has a child in a free slot, that slot has the child 0x14D, and 0x14D has bit 5 and returns to 0x14C. One difference: `FUN_0050f150` clears the loop counter in every slot without bit 5. So this loop goes on until the player lets go of the button; it never reaches the link 0x152. To keep the stock three rounds, join 132 and 133 into one clip with two hit windows (a record has two). [high from the code, not tried]

### 5.4 Comparison

| | A raw | B build | C (recommended) |
|---|---|---|---|
| Chain hits rank 1 / 2 / 3 | 4 / 6 / 8 | 4 / 7 / 9 | 4 / 6 / 9 |
| Endless loop | N4, N5 (source pair) | C4 rush | N4, N5 (source pair) |
| Triangle after N1, N2, N3 | C2, C3, C4 (hook) | strong chain | C2, C3, C4 (hook) |
| First strong hit | frame 57 | frame 24 | frame 20 |
| Computed joins above 25° in the square chain | 1 | 2 | 2, at the end only |
| Code | one hook | none | one hook, can come later |
| Feels like | Orochi | DW6 | both |

C without the hook is a complete DW6 moveset. So the hook can be a later step, and B stays open as a change of a few records.

### 5.5 What must come from a DW6 officer

Dodge, blocked hits, counters, grapples, hurt and fall actions, climbing, horse mounting, the short Musou strike at first, victory and defeat camera.

- **Tadakatsu: Zhao Yun.** One spear in the right hand (weapon object 0, joint 41), a full set of his own. His idle pose is 33° away. Zhang Liao is nearer (28°) but holds two weapons. Zhang Fei (37°) and Guan Yu hold theirs as weapon object 1. [high for the data, med for the choice]
- **Orochi: Lu Bu.** A long two-handed weapon, idle pose 27° away, the best of all polearm officers, and he gives the skill tree. [high for the data, med for the choice]

### 5.6 What WO3U changes in design C

- **Tadakatsu gets a fourth branch:** slot 1DC, parent 143 (N4), gate 2-4, clip 110. So triangle after each of the first four hits gives its own attack, and the strong chain begins at N5. It needs the same hook and one bullet row (a stock shock wave at first). Work: small.
- **N6 repeats the clip of N4.** The source has no C5 there. We may add the branch to 146 too; that is a choice of design.
- **Tadakatsu's joins 141-145 and the branches** need more closing: up to 35° over 6-8 frames, against 20° with WOZ clips. That is 4-5° per frame; stock links turn 41-131° in 12-38 frames. Keep the N5 cut at 24. [med until seen]
- **Orochi:** in the table of 5.3, all "join in" values of the square string become 0.3-0.5°. Only the links must be built. He keeps the strong chain after N4.
- **Loop, held attack, ranks, damage and reactions:** no change. The recommendation stays C.

## 6. Where the data is

### 6.1 WOZ [high]

Archive: LINKDATA1.IDX/BIN and LINKDATA2. The IDX layout is that of DW6 PC (12-byte records, LZP2, running offsets padded to 0x800). The totals equal both BIN sizes exactly. The exe has a table of 5,660 file names (0x7A4E00) in the order of LINKDATA1. Tool: `tools/woz/woz.py list` and `get`.

| Part | Tadakatsu | Orochi | Orochi X |
|---|---|---|---|
| Body and texture | 441/442, 997/998, 1373/1374, extra texture 1523 | 289/290, 893/894, 1269/1270, extra texture 1504 | 325/326 (929/930 and 1305/1306 repeat it) |
| Triangles, joints | 4,406 / 110; 3,924 / 108; 4,143 / 104 | 4,430 / 104; 4,415 / 112; 4,518 / 104 | 4,290 / 104 |
| Texture | one, 512×1024 DXT5, G1T 0500 | same | same |
| Weapons (4 each) | 2400-2407, 192 triangles | 2504-2511, 196 triangles | 2664-2671 (same bytes as Orochi's) |
| Moves (player, NPC) | 1769, 1770 | 1717, 1718 | 1803, 1804 |

- **Formats:** M1G 4300, GM1G 3400 ("DX9"), SM1G 2300, ONUN 4200 (cloth), G1A 0042. The vertex layouts of body (48 B) and weapon (36 B) are those of DW6. DW6 has GM1G 0400 with one u32 less in two headers. This is the same step that `tools/ps3/g1m_ps3.py` already makes for Empires, but little-endian.
- For comparison, DW6's Lu Bu has 7,848 triangles and 142 joints. The WOZ bodies are simpler than the DW6 bodies.
- **Identity:** file names, plus textured pictures. Tadakatsu: antlers and prayer beads. Orochi: horned headdress and snake shoulder. `L20_orochiF`: white hair, bare chest, black and red armour. That this file is "Orochi X" rests on the look and on the weapon name "shinorochi" (true Orochi). [med-high]
- **Common files:** 78 mdlparam.bin, 79 equip_data.bin, 80 w_model_data.bin (weapon boxes with origin and extent, as in DW6 WeaponModelData), 82 Bullet.bt2, 1620 common_mot.pac, 2851/2852 effect/vs, 4055 sndcmn.bin, 4056/4057 se.bin, 4058 voice.bin, `data/Sound/Voice/Voice.bin`.
- **Not decoded:** effects (2852), sounds, voices, stills. They were only found by name. Bullets: 6.5. The voices of WO3U are read, see "His voice".

### 6.2 WO3U and WO4 [high for moves and bodies, med for textures and weapons]

Game: "WARRIORS OROCHI 3 Ultimate Definitive Edition", Steam 1879330. `LINKIDX_000.BIN`: 32-byte records (offset, size, stored size, packed). `LINKFILE_000.BIN`: zlib chunks, no names. Tool: `tools/wo3u/wo3u.py` (`check`, `get`, `moves`). An installer must run `check` first, because another version of the game may have other numbers.

| Part (index in LINKFILE_000) | Tadakatsu | Orochi | Orochi X |
|---|---|---|---|
| **Moves: main container** | **6873** | **6901** | **6910** |
| Moves: second part (special, Musou) | 7196 | 7224 | 7233 |
| Body, classic look | 7992 | 8042 | 8068 |
| Its colour textures | 8496, 8497 | 8588 (drawn); 8589-8595 and 8597 look like the same layout in other colours | 8630, 8631 |
| Other bodies | 7990, 7991 (textures 8494, 8495 fit 7991) | 8043 (texture 8596) | |
| Weapons (4, model and texture in one entry) | 10475-10478 | 10587-10590 | 10623-10626 |
| Smaller copies of the moves | 7018, 7341, 7499, 7644 | 7046, 7369, 7527, 7672 | 7055, 7378, 7536, 7681 |

**One rule gives most of these numbers.** The characters have one order: Tadakatsu 81, Orochi 109, Orochi X 118. Then moves = 6792 + n, second part = 7115 + n, weapons = 10151 + 4n. For the weapons it was taken from Orochi and Orochi X, and then predicted those of Tadakatsu correctly. It should also find other characters. Bodies and textures have the same order but no fixed step.

**Proof of the move containers** (measured, not counted):

- Test: world rotation of 14 body joints, each against its rest pose, WOZ clip against WO3U clip.
- Search: the first poses of 32 known WOZ moves against every clip of the 146 main containers (6792-6937). The best other container was 12-24° away, or more than 25°.

| | Idle | N1 … last hit, whole clips (9 times each) | Charge attacks, whole clips |
|---|---|---|---|
| 6873 = Tadakatsu | 0.1° | 1.2-2.6° (worst moment 7°) | all 18 clips found, 1.1-3.7°, C1b 6° |
| 6901 = Orochi | 0.7° | 2.1-3.0° (worst 15°, in a swing) | all 12 clips found, 1.0-2.7° |
| 6910 = Orochi X | 0.7° | the same clips | C1, C3, C4, first and last part of C2 1.0-2.2°; its three short middle parts (9-17 frames) 4-5° |

- The other containers in the table hold the same stance within 0.1-0.8°; no container of another character comes nearer than 15°.
- The remaining degrees are a small shift in time (Tadakatsu one frame, Orochi two), not another move.
- **Exe:** no table with the absolute numbers was found in it. The proof does not need one.
- **Bodies, textures:** drawn together, front view: Tadakatsu with antlers and beads, Orochi with horns and snake shoulder, Orochi X with white hair and bare chest. The texture candidates came from the overlap of the UV area with the painted area. For 7990 the texture is open.
- **Weapons:** the first three of Orochi have the boxes of the WOZ weapons within a few units. Tadakatsu's first three are one shape in WO3U (length 336, WOZ 296; the reach in 5.3 is the WOZ value), the fourth is larger (362). They were found by box and rule, not drawn.

**Move container:** u32 6, u32 size[6], data from 0x20. Section 0 = 320 actions of 64 B (+0x08 clip, +0x0C next action). Section 1 = **192 attacks of 96 B** (an earlier note said 288 of 64). Attack i belongs to action 0x80 + i, in a second part to 0x140 + i. Section 3 = clips, G1A 0042.

| Attack record | | | |
|---|---|---|---|
| +0x08 | button: 1 square, 2 triangle, 4 special | +0x14, +0x15 | hit window |
| +0x0A | parent action (0x1FF none) | +0x19 | power |
| +0x0F | cut frame | +0x1A-0x1F | reaction [med] |
| +0x12 | frame of the bullet [high] | +0x30, +0x32 | bullet row of channel 0 / 1, 0x176F = none [high] |
| +0x3B | repeat every n frames inside the hit window [high] | +0x40-0x4F | not read (rank or level gate) |

**Mesh conversion.** M1G 7300, GM1G 4400, DX11.

| | WO3U | DW6 | Work |
|---|---|---|---|
| Vertices | 52, 60, 68 B: position, 3 weights, 4 joints, normal, tangent, UV | 48 B: position, 2 weights, 4 joints, normal, colour, UV | copy the fields; drop the fourth weight (0.5-4 % of the vertices have one, at most 0.25) and the tangents |
| Triangles | lists, 16-bit | strips | the strip builder of `tools/weapon` |
| Size | 12,200-15,100 triangles, about 11,000 vertices | Lu Bu 7,848 | none, but up to twice the load per officer. If too slow: remove triangles [open] |
| Joints | parts with 1-27 joints | WOZ bodies use up to 32 | none |
| Texture | G1T 0600: 512×1024 DXT5 plus a second DXT1 texture | G1T 0500, DXT5 | new header; leave out the second one |
| Cloth | 124-byte vertices, ONUN 6200 (coat, cape: 400-600 points) | other version | stiff at first, or bound to accessory joints |
| Skeleton | other joint numbers | | bind again, the same work as for a WOZ body |

So WO3U costs one step more than WOZ (vertex fields and strips): **small to medium**. In return the bodies have three times the detail. The textures have the same size as in WOZ.

**Does WO3U alone suffice?** Yes for stages 1-7: moves, weapon and its hit box (from the model), body, texture, pictures from the model. The bullet table is found (6.5). The battle shouts are found too ("His voice"). **Not yet found in WO3U:** effects, hit sounds. Until then use stock DW6 effects. In WOZ these files are known by name only, so WOZ is no shortcut for players.

**WO4:** Tadakatsu 2553 (newer Samurai Warriors 4 design), Orochi 2606, Orochi X not found; 19,800-21,100 triangles; animations in `A2G 0500`, a new packed format that our tools cannot read. Not needed.

### 6.3 The WOZ move file [high for the structure]

`x_act.pac`: u32 4, u32 offset[4]. Section 0 = animation bank. Section 3 = tables: header (0, 0, 320, 170), 320 action records of 36 B, then 170 attack records of 56 B for actions 150-319.

| Action record | | Attack record | |
|---|---|---|---|
| +0x00 | action | +0x02 | action |
| +0x02 | clip (0xFFFF none) | +0x04 | hit type |
| +0x04 | next action | +0x05, +0x06 | hit window |
| +0x06 | blend [med] | +0x07 | power |
| +0x0C | cues (id, frame) | +0x08-0x0F | reaction [med] |
| +0x1C, +0x20 | flags | +0x18 | bullet row (frame at +0x16) |
| | | +0x26 | cut frame |
| | | +0x2C, +0x2E | button (1 square, 2 triangle, 4 Musou), parent action |
| | | +0x35 | weapon-level gate [med] |

### 6.4 Multi Raid 2 (PS3): what to compare for Orochi later

The game has Orochi, Orochi X, Da Ji, Kiyomori Taira and Shi Huangdi as non-playable characters (author). Its files cannot be read yet; the sources are compared in `docs/re/import_multiraid2.md`. When readable files exist, check in this order:

1. **Skeleton of Orochi:** joint count, numbers and parents against DW6. If they are the DW6 ones, his body and clips need no new binding and no retarget, as with Meng Huo. This alone would decide for Multi Raid 2.
2. **Move container:** number of sections, G1A version, and the attack table: parent, gate and endless pair of DW6, or another grammar. A non-playable character may have only a few attacks and no square chain.
3. **Clips:** the pose test of 6.2 against 6901 and 6910. Same clips = nothing gained. New clips made for a DW6-type chain = better than our own joins.
4. **Links** (attack end back to N1) and the loop: these exist in no Orochi game, so they are the most useful find.
5. **Weapon, hit boxes, bullets, effects:** versions near DW6 would close the gap that WO3U leaves.
6. Triangles and texture size against 8042 and 8068. Dragon or giant forms are other bodies; do not mix them up.

Da Ji, Kiyomori and other Orochi characters are also in WO3U. The rule in 6.2 can find them there without Multi Raid 2.

### 6.5 Bullet tables: waves and projectiles [high]

| | WOZ | WO3U | DW6 |
|---|---|---|---|
| Place | LINKDATA1 entry 82, `Bullet.bt2` | LINKFILE_000 entries 6729, 6730, 6731 | `BulletData.bin` |
| Rows | 948 x 88 B behind a 16 B header | 2000, 2000 and 1999 x 176 B | 256 x 96 B |
| Life in frames | +0x17 | +0x15 | +0x0E |
| Radius, height | +0x42, +0x45 | +0x68, +0x6A (u16) | +0x44, +0x46 (u16) |
| Shape, speed per frame | -, +0x46 | +0x6C, +0x6D | +0x48, +0x49 |
| Growth of the radius per frame | +0x47 | +0x7B | flag bit 3: radius = age x (+0x44) |
| Flags | - | +0x60 | +0x40 |
| Effect | - | - | +0x51 (id = 0x7C + byte), scale +0x52 x 0.1 |

- Row in WO3U = row in WOZ + 4000. The growth was proven in the WOZ exe (0x42C2E8: radius += growth x time). For WO3U it rests on 88-99 % equal fields in the same rows.
- **DW6 flags** (read in the exe): 0 = snaps to the ground, 3 = growing circle, 5 = goes through targets, 8 = does not move, 9 = goes where the officer looks, 10 / 11 = goes along an axis of the bone, 18 = the effect moves with the bullet.
- **DW6 attack record:** +0x29/+0x2A and +0x2C/+0x2D = turn of the direction for channel 0 / 1, +0x33/+0x34 = tilt, +0x35 = repeat every n frames inside the hit window.

**Orochi's waves in the source**

| Move | WO3U row | What it is |
|---|---|---|
| C1a | 0x1169 | **circle around him**, radius 60 to 510 in 15 frames, height 300 |
| C1b | 0x116A | ball, radius 150, thrown forward from the left hand, about 1180 units |
| C1c | 0x116B | six shots, one every 4 frames from 36 to 56, as a fan over the front half; radius 150, about 240 units |
| C4c | 0x1182 | **circle around him**, radius 60 to 630 in 19 frames, height 400, at frame 30 |
| C2a, C3b, N2 | 0x117E, 0x1167, 0x1167 | area that stands still for 15 frames, radius 230 / 130 / 130 |
| C3a, N9 | 0x117F, 0x1168 | ball forward, radius 50 / 90 |
| N6-N8, the loop | - | no wave. The loop's wave in the test build is Lu Bu's stock one (row 112), which goes forward |

## 7. Body and skeleton

### 7.1 What has no counterpart

- **Skeleton:** WOZ ids 0-98 have the same parents on all five bodies checked. Other ids and other parents than DW6. So a body cannot be dropped in, as Meng Huo's could. It must be bound again to the DW6 joints: new palettes, two DW6 skeleton blocks with WOZ rest positions, new inverse matrices.
- **Antlers, headdress, snake shoulder, prayer beads:** part of the mesh, bound to the head, shoulder and chest. No own joints, so nothing is lost.
- **Tadakatsu's tail** (6 joints behind the hips, 104-109) and Orochi's hair or back joint (99): they need DW6 accessory joints, or they stay stiff.
- **Orochi's cape** (cloth, 124 points, 108-byte vertices, ONUN 4200): needs the cloth converter written for Empires (`convert_nuno_0024`), or a stiff cape at first. Whether it works on this file was not tried. [med]
- **From DW6 to WOZ:** DW6 has finger tips, helper joints (3, 4, 7-10, 13, 14, 27-30, 33-38) and accessory joints that no WOZ clip moves. The helper rules exist ([anim_retarget.md](../formats/anim_retarget.md)).

### 7.2 Joint map, DW6 ← WOZ [high]

`1←1, 2←3, 5←5, 6←7, 11←8, 12←9, 15←11, 16←13, 17←47, 18←49, 19←15, 20←17, 21←19, 22←21, 23←23, 24←25, 25←27, 26←29, 31←30, 32←31, 39←33, 40←35, 41←36 (rest) or 37 (weapon motion), 42←38 or 39, 43←57, 44←58, 46←51, 47←52, 49←60, 50←61, 52←54, 53←55, 55←72, 56←73, 58←63, 59←64, 61←75, 62←76, 64←66, 65←67, 67←78, 68←79, 70←69, 71←70`

WOZ joints come in pairs without length; the second one carries the skin. The size is the same as in DW6 (hips at 133.3 against 134.4). Positions differ by less than 7 units.

### 7.3 Joint map, DW6 ← WO3U [high for the body, med for the fingers]

`1←1, 2←2*, 5←4, 6←3, 11←6, 12←5, 15←8*, 16←7*, 17←10*, 18←9*, 19←11, 20←12, 21←13, 22←14, 23←16, 24←15, 25←18, 26←17, 31←20, 32←19, 39←22, 40←21, 41←58 (rest) or 56 (weapon motion), 42←57 or 55, 43←24, 44←28, 46←23, 47←27, 49←30, 50←32, 52←29, 53←31, 55←36, 56←38, 58←35, 59←37, 61←44, 62←46, 64←43, 65←45, 67←50, 68←52, 70←49, 71←51`

- `*` = turned by a constant 180°. All others keep the turn of the WOZ joint within 3°. So the rest-pose rules of 7.2 stay valid. The bodies 7992 and 8042 have the WOZ rest positions exactly.
- Checked on 12 moments of four attacks: the mapped body joints lie 2-6 units from the WOZ ones.
- Corrected 2026-12-25: index and middle finger were exchanged. The places of the joints in both rest poses show it (index 4 units in front of the palm line in both games, middle finger 1).
- The left-hand fingers were measured. The right hand is mirrored from them, because WO3U closes that hand around the shaft and WOZ does not move it.
- **Weapon:** joint 56 has the motion of WOZ 37 (turn and position, also the slides and hand changes), 55 that of WOZ 39.

## 8. Engine limits for officers 43 and 44

| Item | Now | Left | Way out |
|---|---|---|---|
| Officer count | `kOfficerCount` 42 is also the "none" value at 153 places (`slot42_sites.inc`) | – | raise the constant to 43 / 44 and test all sites again. The site table is generated, so this is a small edit and a big test. [med] |
| Guest data | `slot42_content.cpp` has one officer, model, motion set, texture and stand-in as single constants, and 28 inline hooks | – | a table with one row per guest. Largest code step |
| Save | `save_guests.dat` has records 41-48 | 7 | nothing to change |
| Start weapon | 144 + 3 × (officer − 41) | wrong for 42, 43 | a table |
| Archive entries | 7 dummy entries, all used; the reader rejects ids ≥ 0x624 | 0 | detour `FUN_00402270`, `FUN_00402700` and `FUN_00402100` for private ids. A few other direct readers must be checked. [med] |
| Motion sets | 65, Meng Huo uses number 65 through a hook | stock sets 39, 49, 53, 56 have no user | same hook, more rows |
| Weapon rows | 174, tested as `< 0xAE` | groups 52 (156-158) and 55 (165-167) have no unit | use these two. First check that no code picks them. [med] |
| Weapon models | ids < 0xC3 | 0 clean ones (148 and 149 share a file) | private archive ids through the hook at `FUN_004ef760` |
| Bullet rows | 256, one byte in the record | 3 (229, 231, 234) | Tadakatsu needs about 6: three free rows and stock shock waves. **Orochi needs about 8** for his square and triangle attacks (6.5) and more for his Musou: a second table per motion set in the DLL |
| Effects | 291 slots, texture ids to 125 with SM5MOD's method | few; list in character_import.md 9-10 | reuse stock effects first; then the empty slots |
| Attack slots | 192 per set | about 50 from 0x1CA up | enough |
| Sound groups | group 52 free | 1 | done: Orochi has 52, later officers new groups from 55 on (character_import.md, "Voices of several officers") |
| Voice clips | 8000-8052 used | 53 per officer from 8053 on | enough for 16 officers |
| Unit rows | 467 | none clean: 42 and 43 are used by generic officers | move those two, as Yi Ji was moved to 331. Free target rows must be found. [open] |
| Select screen, name plates | Meng Huo took the first free cells; name plate cells 42 and 43 are free | faces not counted | count the free cells before the stage; else a second texture. [open] |
| Skill tree | rows 0-41 in both files, fixed size 42 | – | copy Lu Bu's row 16 to rows 42 and 43, raise the size |

## 9. Source per part

| Part | Source |
|---|---|
| Body, texture, weapon | WO3U |
| Weapon box | measured from the WO3U weapon; WOZ `w_model_data.bin` as a check |
| Attack and mounted clips, idle, C5 | WO3U, retargeted (7.3) |
| Chain, gates, links | new (section 5) |
| Hit windows, cut frames | WO3U; for Tadakatsu compare with the later cuts of WOZ |
| Power, reaction, flags | the DW6 stand-in, by role |
| Generic actions | Zhao Yun (Tadakatsu), Lu Bu (Orochi) |
| Skill tree | Lu Bu |
| Bullets | stock DW6 rows at first; then own rows with the values of 6.5 |
| Effects | stock DW6 at first; then find them in WO3U |
| Voice | battle shouts from WO3U ("His voice"); spoken lines: the stand-in's text, silent |
| Hit sounds | not found in WO3U yet; WOZ has them by name, format to be read |

## 10. Stages

One test per stage. The host slot is only for tests. All parts come from WO3U; the author's own WOZ copy is only for comparison.

| # | Stage | What the author tests | Size |
|---|---|---|---|
| 0 | **Proposal only, question 5: square chain of Orochi on Lu Bu's slot.** Lu Bu's body, weapon and idle. One file with links and the loop of three (5.3; it has no three-round limit). N2 and N9 get a normal weapon hit in place of the bullet. Only links to build, and Zhao Yun's slot stays free for the weapon test | Do links and ranks feel like Renbu? Is the speed right? | small-medium |
| 1 | **Square chain of Tadakatsu on Zhao Yun's slot.** His body, his spear, his idle. One file, `10Chouun.bin`: slots 140-152 with their clips and links. Everything else stays stock | Do the hits join? Is the speed right? Does the loop feel like Renbu at each rank? | medium |
| 2 | Strong chain and held attack on the same slot | tap and hold | small |
| 3 | The triangle hook and the C2, C3, C4 and C5 branches | square-square-triangle | medium |
| 4 | Body of Tadakatsu on that slot, then his spear and its box | the look, the weapon in both hands, the reach | medium |
| 5 | Run, jump, horse, idle and Musou clips | full moveset | medium |
| 6 | DLL: guest table, private archive entries. Meng Huo must work as before | Meng Huo unchanged | large |
| 7 | Tadakatsu as officer 43: slot, name, pictures, outfits, Lu Bu's skill tree, save | select, play, save, load | large |
| 8 | Effects, hit sounds (his shouts are done) | | medium-large, formats unknown |
| 9 | Orochi: the rest of his moves, then body with cape, then the bullet table, then slot 44 | as 2-7 | medium, medium, medium, medium |
| 10 | Orochi X: outfit or own slot | | small as an outfit with Orochi's moves, medium with his own |

**Stage 0 and 1 share the converter.** Its offline test is the Orochi chain: without any closing, every join except the links must stay below 1°. If not, the joint map or the clock is wrong.

**Stage 1 in detail** (WOZ clip numbers; in WO3U 129 = 67, 130 = 68, 131 = 69, 132 = 71, 133 = 70, 134 = 72, 135 = 73, 169 = 74, 139 = 100). Clips: 129, 130, 131, 133 + 134, 135, 134, 135, 169, 139, the pair 134 / 135 with closed joins, and links 14E, 14F, 150, 152. Take the attack records of Zhao Yun; change only parent, gate, hit window, `+0x0A` and `+0x0B`. Zhao Yun's idle leads into N1 with a jump of 38° (Lu Bu's own idle does this with 25°). Before the test, `renbu_chain.py` must show every join below 3°. Then: first the setting "Renbu: Stock", to see the chain grow from rank to rank; then "Held", to see the loop. The long Musou shows the same clips, because it uses the same animation slots.

**If stage 1 feels too fast:** raise the cut frames by 4-8. If the chain feels too thin, change to design B from 0x144 on. Both are data.

### Test build: Orochi's square string on Lu Bu

`tools/wo3u/orochi_chain.py` reads the player's own WO3U and DW6 files and writes a new `action/unit/motion/16Ryofu.bin`. The switch `[Tests] test_orochi_chain` makes the game read it from `mods\tests\orochi_chain\`. All the data of the square string is in this one entry: no exe change, no code hook. **Played on 2026-12-24: the square string works in the game, and the author likes it.** Which ranks were played is not recorded. The triangle attacks (next part) were played after that.

```
python -I tools/wo3u/orochi_chain.py <WO3U folder> <16Ryofu.bin> <P16_Ryofu.g1m> <out.bin>
```

| Slot | Gate | Move (WO3U clip) | Cut | Hit frames |
|---|---|---|---|---|
| 140, 141, 142, 143 | all | N1 (67), N2 (68), N3 (69), N4 (70) | 21, 27, 27, 27 | 15-19, 10-14*, 19-25, 18-24 |
| 14E | 1 | link | 24 | - |
| 144, 145 | 2-4 | N5 (71), N6 (72) | 24, 27 | 18-22, 19-25 |
| 14F | 2 | link | 28 | - |
| 146, 147 | 3-4 | N7 (70), N8 (71) | 27, 24 | 18-24, 18-22 |
| 148 → 150 | 3 | N9 (73), link | 60, 24 | 31-37* |
| 151 | 4 | N6 | 27 | shock wave at 22 |
| 14C | 4 | N7 + N8 in one clip | 51 | shock waves at 21 and 47 |
| 14D → 152 | 4 | N6, link | 27, 28 | shock wave at 22 |

\* The source attack is a projectile. The hit window is on the sweep (N2) or on the thrust (N9) that you can see.

- **Hits and time:** 4 / 6 / 9 / 10 hits, 126 / 181 / 288 / 282 frames for ranks 1-4, before the loop.
- **Records:** each one is Lu Bu's stock record of the same slot. Only gate, parent, cut, hit window, cue frame and shout frame change. Power, reaction and the rank 4 shock wave (bullet 112) stay stock. 14C has a second shock wave in the second channel.
- **Loop:** 14C and 14D, three rounds, then 152, as in stock. N7 and N8 are one clip, because the loop counter clears in a slot without bit 5.
- **N1 starts at frame 10** after a link (record 140 `+0x0A`, stock 8). Frames 0-9 are the way in from Lu Bu's idle pose.
- **Long Musou:** 185-18D and 191 use the clips of the square chain in stock. Their stock clips move to the free slots 1CA-1D3, so the Musou does not change.
- **Triangle:** no triangle move changes in this file. The file made with the word `triangle` is described below.

**Body.** Body rotations go through the map in 7.3. A two-bone solver puts the feet at the source place, at the DW6 foot height. The weapon keeps the source rotation. The slide of the hands is limited, because Lu Bu holds his weapon near the middle. Helper joints follow linear rules, fitted on Lu Bu's stock chain (7.8° average error for the worst joint). Finger poses are Lu Bu's. Cape and hair joints use the stock clip of the same slot, with its time stretched.

**Offline checks**

| Check | Result |
|---|---|
| Every join, all ranks, links into N1 at frame 10, loop both ways | 1.6° and 1.2 units at most, for all joints. This does not include the ground position, as every clip starts at 0 |
| Clips that must not change | byte-identical; only 140-148 and 14C-152 are new, 1CA-1D3 are copies |
| Container and all 174 clips | strict parse is good; joints and track types as in stock |
| Lowest toe | 1.6 (stock 1.3), so no sinking |
| Hit windows, cues, shouts | inside the cut |
| Hands on the weapon | one hand always holds it, also after the cut (22 units at most, stock 28) |
| Turn of the weapon in a hit window | 71° per frame at most (Lu Bu stock 59°, Cao Cao stock 130°) |
| Users of motion set 16 in `unittype.bin` | only row 16, Lu Bu |
| File size | 5.9 MB (stock 4.6 MB; the largest stock file is 9.1 MB) |

`preflight.py` was not run: its list of input files is fixed (the converted PS2 files). The turn of the weapon was measured with the same rule as its `sweep` check.

**What can look wrong**

- The shaft goes through the body. Counted as "closer than 10 units to the spine" up to the cut: 12 of 28 frames in N4 and N7, 8 of 28 in N6, 5 of 28 in N3, 13 of 61 in N9, 11 of 29 in the links 14F and 152, 2-3 in the others. Stock has 0. The source has the same path of the shaft (within about 5 units), but Lu Bu's weapon is two crossed pieces, so more of it shows. A blade touches the head for 1-2 frames in N3, N9 and 150.
- N9 at frames 31-32: a jump in the hit window. In one frame the upper arm turns 132° and the weapon moves about 75 units. The source does this too.
- Other fast steps, also in the source: the right hand turns 106° in frame 23 of N3 and N6, the left arm 82° in frame 23 of N5 and N8.
- The attacks move Lu Bu forward faster than stock: about 7.1 units per frame in the loop. Lu Bu's stock loop has 3.0; the fastest stock loop (Guan Yu) has 7.4. N3 is the fastest step (266 units in 27 frames).
- N9 has a sweep at frames 8-12 that does not hit.
- N1 from idle hits at frame 15 (stock 8), so the first hit comes later than stock.
- The game moves the cloth. An offline picture cannot show it.

**Not established from the play test:** if rank 4 was reached, and so if both shock waves of 14C came. Stock has two waves at different frames in one record only for Sun Quan (159 and 15A, frames 16 and 44, other bullets). The start of N1 at frame 10: its ground position there is x 17, z 36; stock at frame 8 is x 5, z 37. The clips have about three times as much key data as stock clips.

**Corrected after the first play:** when the player stopped, the two crossed pieces of the weapon drifted up to 69 units apart on the way back to idle (each piece hangs on another hand). `cross_pieces` now keeps them together, 3 units at most. In the first 10 frames of N1 from idle the second piece was turned by up to 42 degrees; now 2. Only joint 42 changes, in the clips 140-148, 14C, 14D and 151, and only behind the cut (140: also frames 0-10). Up to the cut, the rest of the chain is the played one: poses, records, cues. The links 14E, 14F, 150 and 152 were packed again; their poses are equal within 0.02 degrees.

**Computer-controlled Lu Bu:** he reads the same file, so while the switch is on he has the same square chain, for friend and enemy. The record gates treat him as stock does: the steps depend on his rank, and he can reach rank 4. His Musou and triangle moves stay stock. Other officers do not use this file.

### Test build, part 2: Orochi's triangle attacks

Same switch, same place for the file. Add the word `triangle` to the command. The records of the square chain (140-152) are the same with and without the word, and the Musou stays stock. The hook of 2.4 is `src/game/test_orochi.cpp`. **Played on 2026-12-24: the author likes the triangle attacks. Musou and other officers are normal. One fault: the waves went in one direction.** This is corrected below, and the author has seen the corrected waves work in the game.

| Buttons | Rank 1 | Rank 2 | Rank 3 | Rank 4 |
|---|---|---|---|---|
| square, then triangle x3 | C2a | C2a, C2b | C2a, C2b, C2c | as rank 3 |
| square x2, then triangle x3 | C3a | C3a, C3b | C3a, C3b, C3c | as rank 3 |
| square x3, then triangle x3 | C4a | C4a, C4b | C4a, C4b, C4c | as rank 3 |
| square x4 or more, or from idle: triangle (strong chain) | C2a, C2b | C2a, C2b, C2c | C2a, C2b, C2c, C3b | C2a, C2b, C2c, C3b, C3c |
| the same with triangle held | C1a | C1a, C1b | C1a, C1b, C1c | as rank 3 |

After the last attack of a row, square starts N1 again. Triangle does nothing until the attack is over (see "Extra triangle presses"). The held attacks of the strong chain need a new press for each part, as in the source. (Section 5.3 planned them as one automatic series.) After N1-N3 triangle starts the branch at once; holding it makes no difference.

| Move | WO3U clip | Slots | Hit | Follow-up at | Hit of the source |
|---|---|---|---|---|---|
| C2a, C2b, C2c | 92, 93, 94 | 1D4/1D5, 1D6/1D7, 1D8 (parent 140) | 37-41, 32-38, 39-45 | 50, 39 | C2a: projectile |
| C3a, C3b, C3c | 95, 96, 97 | 1D9/1DA, 1DB/1DC, 1DD (parent 141) | 30-36, 23-30, 26-42 | 42, 33 | C3a, C3b: projectile |
| C4a, C4b, C4c | 98, 99, 100 | 1DE/1DF, 1E0/1E1, 1E2 (parent 142) | 35-41, 16-23, wave at 30 | 44, 26 | C4c: growing circle at 30 |
| C1a, C1b, C1c | 89, 90, 91 | 15C and 1A6-1A8, 1E3-1E5, 1E6/1E7 | wave at 36, 27, 36 and 48 | 43, 34 | projectiles |
| strong chain | as above | 154, 155/156, 157/158, 159/15A, 15B | first hit 19-23 | 32, 39, 51, 33 | |

- **Pairs of slots** work as in stock: one is the end of a rank, the other goes on.
- **Waves** are stock BulletData rows that stand still and grow: see "The waves" below.
- **Power and reaction** come from Lu Bu's stock slot of the same role (50; held 50, 55, 60, 65).
- **Shorter starts:** C2a in the strong chain leaves out 18 frames, C1a leaves out 24. Both fade from the end of the stock windup 0x153, which does not change.
- **Replaced clips:** 154, 155, 157, 159, 15B, 15C. In stock only the strong chain (154-15B) and the held attack (15C, 1A6-1A8) name them. The attacks from a run, in the air, on a horse and the Musou have their own clips and stay stock.

**The waves.** The first build used rows 163, 164 and 165. This document called them areas around the officer. That was wrong: they start on the officer and move forward 20 units per frame, and the effect moves with them. So **the hit area and the picture both went one way.**

| Move | Before: row, reach front / side / back | Now: row | Reach in every direction | Height | Grows for | Picture |
|---|---|---|---|---|---|---|
| C1a | 163, 515 / 195 / 175 | 143 | 300 | 200 | 16 frames | effect 218, flat round burst on the ground |
| C1b | 164, 655 / 255 / 235 | 145 | 420 | 240 | 17 frames | effect 219, the same kind, larger |
| C1c, two waves | 165, 715 / 315 / 295 | 201 | 510 | 200 | 16 frames | effect 222, the same kind |
| C4c | 165, 715 / 315 / 295 | 201 | 510 | 200 | 16 frames | effect 222 |

- Reach = the game's own bullet code against dummy enemies in 24 directions, in steps of 5 units: `tests/bullet_area_test.cpp`. It gives the same result with the stock table and with the installed table (the one with the PS2 officers).
- Stock users: row 143 Taishi Ci; row 145 Zhou Yu, Lu Xun, Zhao Yun, Guan Yu; row 201 Sima Yi, Zhou Yu.
- The source has a full circle only for C1a and C4c (6.5). C1b and C1c are rings here because this test was to have circles that grow from C1a to C1c.
- The three pictures come from the effect data: flat discs whose textures are symmetric around the centre, with a low wall of light and smoke. The author said that they work, but nothing about the C4c ring or the hits behind him. Each of the three effects can exist twice at a time. A third ring in the same second takes the picture of the oldest one, which then ends early (`FUN_00584570`).
- The hit area snaps to the ground. For C4c (he is in the air, pelvis about 139 high) it is not known if the picture is on the ground too.
- A stock ring starts at radius 0, the source at 60. C4c is 510 and not 630 wide. An enemy more than 200-240 units above the ground is not hit.
- **Exact source waves** (circle to 630, ball, fan) need own rows. This test build has none; Orochi's own slot has them, see "His own bullet rows".

**Extra triangle presses.** The author played this and reported: one triangle too many after C4 starts another triangle combo. Cause: `FUN_00510df0` looks for a follow-up (`FUN_005112c0`). Without one it calls `FUN_00511010`, which books 0x153, the start of the strong chain, for the cut frame of the attack. Lu Bu's own last attacks have action bit 0 clear, so they take no attack button at all. Orochi's have it set, because square must cancel them. So the fault was in the build at all ranks: after C4a at rank 1, after C4b at rank 2, after C4c at rank 3 and 4, and the same for C1, C2 and C3. Now the only call of `FUN_00511010` (0x510FCF) goes through a check: motion set 16, a human player, a triangle attack (bit 6) and no follow-up. Then the press does nothing and is not remembered.

- The follow-ups C4a, C4b, C4c by another press stay.
- A press that comes too late for the follow-up (C4a after frame 44) is dropped too. Before, it started the strong chain. Orochi 3 also does nothing then.
- The drop lasts to the end of the attack, 9 frames after the frame at which square can cancel it. A later press starts a new combo.
- **Taps that go on after the attack** (2026-12-25, after the author had played Orochi and Jiang Wei: "finish a combo and then it does the triangle combo again"). 9 frames are 0.15 s, so whoever still tapped at the end of the attack started the strong chain after all. Stock officers recover as fast, but there triangle after squares is the strong chain itself. Now, after any triangle attack of an added officer, triangle starts nothing as long as each press comes within 300 ms of the last one, for 1 s after the attack at most. The first press after a pause works at once; so do square, jump and Musou. The strong chain alone no longer repeats by tapping either; its last attack takes no buttons, so its taps are noted by a second hook at the start of `FUN_00510df0`. Stock officers and Meng Huo keep the game's own behaviour. Offline only so far.
- Square, jump, guard, dodge and Musou use other code. A triangle press no longer wipes out a square or a jump that was pressed before it.
- The landing of the jump attack (167) keeps the stock rule: triangle goes on from there.

**The hook.** A jump at 0x51116E in `FUN_00511010`, behind all of its conditions. It acts for motion set 16, a human player (`+0xE8 & 3`) and a square hit that has a strong child for the rank. Else the stock code goes on. It goes in only when the switch is on at the start and the test file exists. At the cut it asks for no blend; for a late button it asks for the blend of the action record (8 frames).

**Computer-controlled Lu Bu:** the hook does not serve him, so triangle in his square chain gives 0x153 as in stock. The strong chain and the held attack are data, so he uses Orochi's versions of those.

**Offline checks**

| Check | Result |
|---|---|
| `renbu_chain.py`, normal and strong chain, before and after the correction | the same: every join 1 degree or less |
| Joins of all 32 changed or new attack slots | 1.7° at most; 1.4° at the start of 154 and 15C. Position 2.2 units at most |
| Unchanged data | records and actions 140-152 as in part 1; every action outside the table plays its stock clip |
| Hit windows, cues | inside the cut |
| Lowest toe | 1.4 (stock 1.3) |
| Hand on the weapon | 19 units at most. C1c: the weapon hangs in the air for about 60 frames, as in the source |
| Turn of the weapon in a hit window | 70° per frame at most |
| The two weapon pieces | 4 units apart at most |
| File size | 7.1 MB (largest stock file 9.1 MB) |
| `tests/test_orochi_test.cpp`: the game's own button code before and after the hook, 64 stock motion files, all attack slots, ranks, buttons, players and computer | only a player's triangle in 140-142 of the new file changes, and in a triangle attack without a follow-up; all else is the same to the byte. 1920 rows of buttons, frame by frame, with 0, 1, 2 and 5 extra presses at six frames, all ranks: no extra press during the attack starts the strong chain, and square still cancels |

**What can look wrong**

- The shaft goes through the body in C4a (18 of 91 frames), C2c (12 of 88), C3c, C2b and C4b (6 or 7 each). Part 3 corrects this.
- C3c flies 830 units and C4a jumps 570 units forward, as in the source. C3c turns the body flat in the air.
- C1a, C1b, C1c and C4c have the ring effect of other officers, not Orochi's own effect. Its colour in the game is not known.
- C2a is slower than Lu Bu's first strong hit: frame 37 after N1, frame 19 in the strong chain (stock 14).

### Test build, part 3: Orochi's weapon on Lu Bu

Same switch. **Played on 2026-12-24: "works quite well".** Lu Bu holds the scythe of WO3U (entry 10587) in his right hand. His body, idle, run, horse, Musou and voice stay his own.

```
python -I tools/wo3u/orochi_weapon.py <WO3U folder> <stock DW6 files> <installed WeaponData.bin> <installed WeaponModelData.bin> <out folder>
```

| File below `mods\tests\orochi_chain\` | Content |
|---|---|
| `action/unit/motion/16Ryofu.bin` | the moves of parts 1 and 2 for one weapon piece |
| `action/weapon/model/W051_Ryofu0`, `W052_Ryofu1`, `W053_Ryofu2`, each `.g1m` and `.g1t` | the scythe three times: all three weapons of Lu Bu look the same |
| `action/weapon/model/WeaponData.bin` | the installed table, byte 0 of rows 48-50 = 0xFF (no second piece) |
| `action/weapon/model/WeaponModelData.bin` | the installed table, hit boxes 51-53 changed |

**All nine files belong together.** Do not install the motion file or the tables alone. When the installed tables change (PS2 officers added or removed), run the command again.

**Moves.** The hands no longer have a limit on the slide along the shaft, and joint 42 goes with joint 41. Timing, hit windows, cues, bullets, actions and the direction of the shaft are the same as in the version before. The hands now stay on the shaft; before, the shaft was pushed through the hands.

**Correction of a fault in parts 1 and 2.** The converter moves the start of a clip onto the end of the clip before it, and this offset must fade over some frames. It faded in the first frame, so the join was right but the body jumped one frame later: 54 to 62 degrees and 28 units in slot 159, 17 to 19 degrees in C3a, up to 25 degrees in one arm in C4a, 50 to 77 degrees at loose shoulder and cape parts in ten clips. The offset now fades over up to 20 frames. The largest step between frames 0 and 1 of all clips is 16 degrees.

**Hits.** An attack record has two hit channels, and each names a weapon piece. Where both pieces swing in the same frames, a flag makes them count as one hit per enemy, so the number of hits stays. The area that the second piece covered is gone. Four channels used the second piece for a time or a wave of their own: 15D (second channel), 19A, 1A2 and 1C0 (first channel). The converter gives them to the first piece. The stock attacks 1C1 and 1C2 hit with the rear half of the first piece (type 3). That is a blade on Lu Bu's weapon and the handle on the scythe, so they now hit with the whole weapon.

Reach of the attacks that keep a stock clip, along the shaft in every frame of the hit window, stock weapon against scythe (units in front of the officer): most of the 23 attacks gain up to 56. Five lose more than 15: 182 (173 to 113), 15D (187 to 116), 1C5 (423 to 348), 1C0 (122 to 66) and 17B (215 to 182). No attack loses its hits.

**Hit box:** x -48 to 207, y -4 to 4, z -15 to 75. Lu Bu's own box is -130 to 150 along the shaft. So he reaches farther in front and less far behind. The blade reaches 149 to the side; the box covers half of it, as stock boxes of one-sided blades do.

**Who reads the second piece?** Every use of the two weapon fields (actor +0x264, +0x268) in the exe was looked at: 29 functions. All test for a missing piece, except `FUN_0058c0a0` (trail of Dian Wei only) and `FUN_004f0c00` / `FUN_004f3000` (flexible weapons, reached only through an existing piece). A missing second piece is safe, as for Zhao Yun and Cao Pi. [high]

**Trail and reach.** Three places in the exe know that weapon group 16 has two ends (found among the 28 functions that read the weapon row of an officer):

| Place | Stock | With the scythe, without a fix |
|---|---|---|
| `FUN_0058b340`, byte table 0x58B4F4 | builder `FUN_0058bb40`: one trail at each end | trails at 130 to 207 and, wrong, at -48 to 28 behind the hand |
| `FUN_0051c4e0` at 0x51C849 (hits on units) | extra reach goes half to each end | half of it is behind the hand |
| `FUN_0051d2e0` at 0x51D605 (hits on objects) | the same | the same |

The trail ran in an offline test; the two reach changes were checked by reading the code and its bytes only. The fix is three bytes, in `src/game/test_orochi.cpp`: the trail becomes the usual one (54 to 207), and extra reach goes to the front. It goes in only when the switch is on, the test `WeaponData.bin` takes the second piece from all three rows, and the stock bytes are as expected. With an older DLL the files work, but the wrong rear trail shows.

**What the weapon does in the clips that stay stock** (152 clips, 1146 poses on Lu Bu's body)

| Clip | Result |
|---|---|
| idle, run, Musou, victory | the right hand holds the shaft at the correct place. The left hand is an empty fist: it held the second piece |
| shaft in the body | 21 poses: clips 2F, 76, 7E-80, 17F, 1C1-1C3, 1D2, 1D3 |
| no hand on the shaft | 25 poses, most in 1C3-1C6 and 183 |
| a part below the ground | 83 poses (not compared with stock) |

**Other places**

- **Weapon choice:** the three weapons of Lu Bu show the same scythe. Power, names, attributes and unlocks stay.
- **Menus:** the weapon pictures are 2D and stay Lu Bu's. A 3D figure with a weapon comes from `FUN_004fdcb0`, which reads the same tables, so it shows the scythe. [med]
- **A computer-controlled Lu Bu is not stock:** the tables, models and motion file are shared, so he has the scythe, the new hit box and Orochi's moves. Only the triangle hook is for players.
- Other officers do not use these rows, models or this motion file. [high]

**Offline checks**

| Check | Result |
|---|---|
| Shaft in trunk, hips, legs or head, all new clips to their end | 2 of 996 poses (141 frame 38, after the cut; 15B frame 50) |
| the same up to the cut, version before | 106 of 453 poses |
| Blade in the body, up to the cut | 7 of 453 poses, all in C1b: it touches one arm or coat part. Trunk and legs: none. Orochi himself: none |
| `renbu_chain.py` | as in the version before, every join 1 degree or less |
| Joins, hit windows, cues, stock clips | as in part 2 |
| Body joints against the version before, without the correction above | 0 degrees; only the left arm and the weapon change |
| Weapon place at the waves of 14C, 14D and 151 | the same |
| Model | 710 triangles, all with the same turn direction as stock; the file reads and writes back to the same bytes |
| Tables | only rows 48-50 and 51-53 differ from the installed ones |
| `tests/test_orochi_weapon_test.cpp`: the game's own trail code, 52 weapon groups, all hit types, with and without the second piece and extra reach | after the fix only Lu Bu's trail changes. Nothing changes with the switch off, without the table, with a two-piece table or with other code bytes. Groups 1, 2, 13, 15 and 38 have trail code of their own; their table entries do not change |
| `tests/test_orochi_test.cpp` with the new motion file | passes as in part 2 |

**What can look wrong**

- The empty left hand in the idle and in the run.
- Brightness: the texture is about half as bright as Lu Bu's (mean 26 against 48). WO3U uses other lights and a normal map.
- Slides of a hand along the shaft: 31 units per frame in C1a, as in the source.
- The coat and the cape are not in the counts.
- The feel of the new reach, and the trail: the author said nothing about them.

### Test build, part 4: Orochi's body

**Not seen in the game yet.** An extra outfit for Lu Bu: `mods\outfits\16\9\body.g1m` and `texture.g1t` (more_outfits.md, section 16).

```
python -I tools/wo3u/orochi_body.py make <WO3U folder> <stock P16_Ryofu.g1m> <out folder>
```

**Why an outfit and not Lu Bu's body in the test folder**

| | Outfit 16\9 | `P16_Ryofu` in the test folder |
|---|---|---|
| Lu Bu of the computer | keeps his own body (scythe and moves are still shared) | becomes Orochi too |
| Check of the files before the game uses them | yes, `outfit_files.cpp` | none |
| Used in the game before | yes, all of Zhao Yun's looks | no |
| Choice | outfit button, can be changed at any time | only with the switch, for everybody |
| Switch | `extra_outfits`, not `test_orochi_chain` | `test_orochi_chain` |

With `test_orochi_chain=0` the outfit stays: Orochi's look with Lu Bu's halberd and moves. Number 9 is planned for the Origins look, and nobody uses it for Lu Bu yet. The number can change later.

**Conversion.** Body 8042: 12 draws, 15,119 triangles, 11,206 vertices, one page of 512x1024. Skeleton, rest pose and hands stay Lu Bu's. The mesh moves by the difference of the two rest poses: 4 units or less at the body joints. Fingers go to Lu Bu's fingers; eyes, brows and mouth are stiff on the head. The normal map is not used. The smaller copies (mips) of the page are made here, because the source has one level only. The brows have holes that the source does not mark; the converter finds them and draws them as a see-through part.

**Loose parts**

| Part | In WO3U | Here |
|---|---|---|
| Tail (cloth of 40 points on the hip, 328 triangles) | at rest it stands 45 degrees behind him, and the cloth code lets it fall | it hangs down behind the legs and is bound to the coat joints 118-120 and 122-124. **Lu Bu's own clips move these joints,** so it follows the legs. Length 60 % (75 % went into the ground in seven of eight attacks), narrower |
| Hair sheet at the neck (20 points, 350 triangles) | cloth on the head | stiff: head above, chest below, 3 units farther back in the low rows |
| Other hair | skinned to head and chest | the same |

Measured in 12 clips (idle, 3 walks and runs, 8 attacks), six or seven poses each. "Inside" = the point is behind the surface of the body in 3 of 4 directions.

| Part | Inside the body | Deepest | Farthest from the body | Remark |
|---|---|---|---|---|
| Tail | 0-2.3 % of its points | 7 units | hangs free behind the knees | lowest point 32 in idle, 30 in the run; below the ground only in N1, by 6 units |
| Hair sheet | 0.6-7 % | 6 units | 8 units | 16 % on average with the change-over of the DW8 bodies |
| Other hair | 8-13 % | 10 units | 10 units | 13 % already in the rest pose of the source: the hair wraps the skull |

**Checks**

| Check | Result |
|---|---|
| Checks of `dw8_outfit.py` | pass |
| `tests/body_file_test.cpp`: the game's own loader | accepts the file; memory block 37,152 bytes (stock Lu Bu 45,696) |
| `tests/extra_outfits_test.cpp` with this file: rules of `outfit_files.cpp`, menu and battle load | pass |
| Shaft in trunk, hips, legs or head, 23 attacks up to the cut | **0 of 453 poses**; the same for the shoulders with the snake heads |
| Blade in body or shoulders, every fourth frame | 0 of 230 poses. Arms below the shoulder, coat tail and horns are not in these counts |
| Lowest point of the feet | -0.3 to -3.9; stock Lu Bu -0.4 to -6.2 in the same clips |
| Skin of the right hand around the shaft | median distance 6.0 to 7.6; stock Lu Bu 5.6 to 7.8 |
| Alpha of the page | same rule as DW6 (128 = solid, more = gloss) |
| Brightness of the drawn parts | 43 to 94 for the large parts; stock Lu Bu 18 to 94 |

**What can look wrong**

- The tail is shorter than in WO3U, and it does not swing by itself. In N1 its tip goes into the ground.
- The backs of the thighs are black. This is so in the source.
- Face and jaw do not move.
- Both detail levels are the full mesh, about twice the triangles of Lu Bu.
- Portrait, name, voice, idle, run, horse and Musou stay Lu Bu's.

### His own slot, officer 42: the files

`python -I tools/wo3u/orochi_kit.py <WO3U folder> <extracted/pc> <mods folder or -> <out mods folder>` writes everything in one run (about 3 minutes with the pictures, 25 seconds with `--no-pictures`). `--voice <ffmpeg.exe>` in front also makes his voice. The code for the slot is not part of this section. Numbers of the slot: officer 42, model 74, motion set 66, textures 202 and 203, weapon group 59 (rows 177-179), weapon model 160. None of the files contains such a number.

| File in `guests/orochi/` | Content |
|---|---|
| `body.g1m` | the body of part 4, unchanged |
| `costume_a.g1t`, `costume_b.g1t` | **WO3U has ten real colours of him:** entries 8588 (blue, used until now), 8589 white and gold, 8590 red, 8591 green, 8592 brown, 8593 purple, 8594 silver, 8595 black, 8597 grey-green without the bright cracks (8596 belongs to his other body, 8043). The second costume is 8589. All fit the same body file |
| `moves.bin` | complete set: the square chain and the triangle attacks of part 3, and the steps of "Every move of slot 42" |
| `preview.bin2` | his own idle for the menus |
| `voice.bin` | his shouts, see "His voice". Without it he is silent |
| `weapon.g1m`, `.g1t` | the black scythe 10587 of part 3 |
| `weapon_b`, `weapon_c` | his second and third scythe, 10588 (brown) and **10589: the one with the red and blue jewels that he holds in all pictures.** Same grip, same box; 0 of 453 poses with the longer shaft of 10589 in the body |
| `skill.bin` | Lu Bu's 49 skill numbers. `ui/skill_tree.bin` gets 43 rows, row 42 = row 16 |
| `chara42.lzp` | menu pack: portrait, three weapon cards, name, icon |

**Orochi X** as a costume is not possible with a texture: his body 8068 has other hair and another chest, and his pages 8630 and 8631 have another layout. He has a slot of his own: "Orochi X on his own slot" below.

**Weapon rows** (the DLL holds them, `WeaponData.bin` and `WeaponModelData.bin` stay as they are):

- WeaponData: `FF mm 03 3C`, `FF mm 03 46`, `FF mm 03 32` (the last byte is the rank number 60, 70, 50 in decimal), the other 12 bytes 0; `mm` = weapon model.
- WeaponModelData: -48, -4, -15 (corner), 255, 8, 90 (size) as floats, then 8 bytes 0.

**Pictures: all from WO3U, nothing drawn by us.** The place was found in this step:

| Entries | What |
|---|---|
| LINKFILE_000 1086 + 6n, 512x512, and 2035 + 6n, 256x256 | six portraits (faces) of character n with a soft edge; Orochi n = 109, so 1740-1745 and 2689-2694; Orochi X n = 118 |
| LINKFILE_ENG (and JPN, CHS, CHT) 207 + 6n, 2048x2048 | six loading pages; Orochi 861-866. 861 has his face at three times the size, but with a background |
| LINKFILE_000 3132 + 4n, 240x155 | pictures of the four weapons; Orochi 3568-3571. Two more weapons: 4232 + n and 4382 + n |

| Sheet | Cell | Source |
|---|---|---|
| `station_e.lzp` 29, icons | 62 | portrait 1740 in the empty frame, toned as the others |
| `station_e.lzp` 30, dialogue faces | 62 | portrait 1740 |
| `station_e.lzp` 33, select strips | 43 | page 861 |
| `station_e.lzp` 35, name plates | 42 | "Orochi" from the letters of "Diao Chan": all six can be made from o, C, h, n and i |
| `charasel_e.lzp` 9 | 0, 0, 680 x 512 | new texture at the end of the file, portrait 1740 |
| `name_e.lzp` 4 | 12 (name number 332) | in the lettering of the other names |
| `chara42.lzp` | | portrait 1740, pictures 3568-3570 in the stock frames, black name |

- The kit starts from the installed sheets, so Meng Huo's cells stay. A cell that is not empty stops it. So does a second run over sheets that already have Orochi: give it the sheets without him.
- The portrait is 296 x 384 pixels. In the menu pack it is drawn at twice its size and is a little soft there.

**Checked offline:** body and all three scythes load in the game's own loader; the body is the same as in part 4; the complete kit with all moves of the next section passes `tests/slot42_test.cpp`; in the five changed sheets no pixel outside the cells differs, at both sizes; every changed sheet has its 2x version under the right name. Not seen in the game yet.

**What still assumes Lu Bu (16)**

| Where | What | On the own slot |
|---|---|---|
| hook at 0x51116E (triangle after N1-N3) | motion set 16 | needs the set 66 |
| 0x58B4F4 + group, 0x51C849, 0x51D605 | weapon group 16: trail of two pieces, reach of two pieces | not needed; the trail value of the new group must be 5, the normal one |
| `moves.bin` | getting up, roll, climb, partner clips, legs on the horse | stays; see the table "Is he ready?" |
| `moves.bin`, shouts (+0x2F, +0x30 of the attack records) | which shout of his voice group; the group comes from the unit row | done, see "His voice" |
| `body.g1m` | Lu Bu's skeleton and joint places | height row of model 74 = the one of model 16 |
| other tables with a row per motion set or officer | victory camera, base model of the set, attack values, horse | copy the row of 16 |

**Bullet rows that the set uses** (byte +0x28 and +0x2B of the attack records): the stock rows 35 (179, 17A), 50 (19A), 94 (180, 1C7, 1C8), 112 (14C twice, 14D, 151, 1C0), and his own rows 20-30, see "His own bullet rows". The first kit used the stock rows 143, 145 and 201 for all his rings.

### Every move of slot 42

`tools/wo3u/orochi_moves.py`, called by the kit. The test build on Lu Bu does not use it and stays the same to the byte.

**1. Stance.** WO3U clips 0-10, measured against the stock clips:

| Slot | Source clip | What was done |
|---|---|---|
| 0 idle, and the menu idle | 0 | as it is, 80 frames |
| 5 run | 5 | 39 frames (source 40), so the feet move at 13.9 units a frame; stock 13.6 |
| 6 fast run | **5, his only run, played faster** | 29 frames: 18.5 units a frame, as stock |
| 7, 8, 9, A walk | legs of 7, 8, 9, 10, arms of the idle | 90 frames, steps shortened to 65-74 %: 1.75-1.98 a frame, stock 1.72-1.97 |
| E, F, 10, 11 guard run | 7-10 | 34 frames, steps 112 %: 7.8-8.2 a frame, stock 7.9 |
| 12-15 guard walk | 7-10 | 90 frames, steps 72 % |
| C guard | 6: left arm before the face, scythe low behind him | 60 frames; B and D (12 frames) are made between idle and guard |
| 1 start, 2-4 turns | 1-4 | the source turns an officer at once and has only the first steps. Turn and way per frame come from the stock clip. All four end in the first frame of the run |

- Footstep and armour sounds moved to the frames at which his feet come down.
- **Joins:** all his attacks now start from and end in his own idle. 48 stock clips that stay (hurt, rise, landing, blocked hits ...) began or ended in Lu Bu's idle or guard. Their last 16 and first 10 frames now lead into Orochi's. Lu Bu holds the blade up and Orochi low behind him, so the scythe turns over in the hand there.
- **Checked:** in the stance the shaft never touches the body and the right hand stays at the same place of the shaft; loops close; the feet stay on the ground. In the way back to idle after N1, N3, N5, N8 and C2b the shaft goes through the body for 1-3 frames. This is seen only if the player stops there.

**2. Dash and air.** His own clips for nearly all of it. "M" = clip of the second move file, 7224.

| Slot | Lu Bu had | Now | Hit |
|---|---|---|---|
| 15D square after a long run | swing and small shock wave | 74, his own dash attack; 90 % of its way: 480 units, stock 475 | 13-20, power 40, cut 54 (at 45 the way back to N1 jumped by 44 degrees) |
| 15E triangle after a long run | leap | M5: leap and blow to the ground, with his small ring (row 143) | ring at 24, follow-up from 34 |
| 15F triangle again | swing | M9 and M7, which belong together in the source: turn with a wide cut, then a second blow | 19-25, 49-53 |
| 160 square in the fast run | swing while running | **put together:** his running legs, and the upper body of his two swings on horseback (86, 87). The source has nothing for it | 8-13, 25-30 |
| 161 triangle in the fast run | as 15E | as 15E | as 15E |
| 16, 17, 18 rise, turn and fall in a jump | | 11, 12, 13. The source has the same three parts with the same frames | |
| 19, 1A landing, hard landing | | 14, 15 | |
| 162, 163, 164 square in the air, fall, landing | | 75, 76, 77; 4 frames more in front, in which he raises the scythe out of the jump | 7-13 |
| 165, 166, 167 triangle in the air, dive, landing | | M18, M19, M20: he turns over and over with the scythe, from any height, and lands with a ring | ring at 1 |
| 153 before the strong chain | Lu Bu's stance | made from his idle and the first pose of C2a | |
| 1A3 pause of a computer officer before it | | his idle | |
| 196 flip after a throw | | **still Lu Bu's**; 197 leads from it into Orochi's fall | |

**3. Clash, counters, throws, hurt, poses.** WO3U has no weapon clash and no throws, but it has clips of his own that fit. "M" = clip of file 7224. Length and the frame of the blow follow the stock clip, because a partner clip runs beside it.

| DW6 slot | Lu Bu's | Now | Notes |
|---|---|---|---|
| 1A0 clash, both push | 179 f | clip 98 frame 15 | a slow push with the whole body, 8 degrees there and back in 45 frames, and the small movements of Lu Bu's hips and trunk. The weapon stands within 15 units of Lu Bu's place, the shaft within 26 degrees of his |
| 1A1 clash, partly won (also action 179) | 39 f | clip 67 (N1) from frame 10 | |
| 192 clash won (action 1A2) | 249 f, blows 28-43 and 110-126 | 67 (N1), 92 (C2a), M23 (scythe raised) | blows 28-36 and 112-120 |
| 1C0 last blow after it | 70 f, blow 14, bullet row 112 | M24, end of his second Musou | same blow and row |
| 7C clash drawn; 76 dizzy | 89; 53 | 56; 53 | same motif in both games |
| 17A square out of the guard | 39 f, push at 3 | 67 from frame 10 | the push (row 35) stays; Lu Bu jumps back 76 units, Orochi goes on |
| 17B triangle out of the guard (17B, 17C) | 79 f, blow 0-38 | 78, his own counter: rising slash | blow 22-38; the blade is in front at 32 |
| 17D tries a throw | 59 f, 12-19 | 74 (dash) | 11-18, in and out of the guard |
| 17E throw, partner 7E | 118 f, 63-71 | 74 held, then 78 | the rising slash throws the partner up at 64 |
| 17F second throw | 84 f, 31-40 | 95 (C3a) | same window |
| 180, 1C7, 1C8, partner 7F held up | 76, 42, 42 | 78 up to frame 42, held | the partner hangs on the raised scythe |
| 1C9 thrown away | 62 f, 0-10 | 92 (C2a) from frame 30 | |
| 16C, 16D, 16F, 172-174 blocked hits | 28 f | 58 | one clip for all six |
| 68-73 hurt, standing | 33 f, 12 directions | 47-52 | the six source clips, by the direction in which the stock clip leans |
| 1B, 1C on the edge of a ledge | 30 f loops | 16, 17 | in 1C the arms of 16: in 17 the shaft goes through his raised leg |
| 34-36 waiting | 39, 90, 29 | M21, M22 | |
| 37 walk in scenes | 75 f | 7 (walk) | |
| 3B stage start | 140 f | 62: he points forward | |
| 3C, 3D victory | 390, 100 | his walk, then 62 | walks as far as Lu Bu (270 units) |
| 3E, 3F defeat | 349, 80 | idle, M3, M4: down on one knee | |

Still Lu Bu's on purpose: the partner clips 7E, 7F, 80 (they belong to the attack of the other officer), falling and getting up, the roll (168, 169), climbing.

Checks: the shaft crosses the body for 1-3 frames in the blend at the start or end of 17A, 17D-180, 1C9, 192, 1C0, 1A1 and 6C, never in a held pose. For the moves with a partner, the smallest distance between the box of the scythe and the trunk of the partner was measured in the blow: 17E 74 (Lu Bu 10), 180 to 1C8 6-82 (18-119), 192 first blow 45 and second 99 (130 and 152), 1C0 97 (118). **Look at in the game:** does the blow of 17E still count? It is the only one that is farther away than Lu Bu's.

**4. Musou.** The first kit had M21-M24: he stood with the left hand raised. **That was the wrong one** (the author: "normally he places his hand on the ground, there is a big circle that inflicts damage"). M21-M24 are WO3U actions 172-175, a second Musou. The right one, read from the action and attack records of both games [high]:

| Step | WO3U action, clip of 7224 | WOZ action, clip of 1717 | What |
|---|---|---|---|
| start | 14A, 14B: 1 (32 f) | 197, 199: 164 | the left hand goes up |
| | 14C: 2 (37 f) | 216: 166 | it stays up |
| down | 14D: 3 (9 f) | 211: 167 | kneels, hand to the ground |
| held | 14E and 14F in turn, each the parent of the other: 4 (65 f), cut 40 | 212, 213: 168, cut 40 | the hand stays down; bullet row 1183 at frame 1 (WOZ 1E3), power 30, effect cue 0x31D |
| end | 150: 5 (77 f) | 198, 200: 165 | rises; row 1184 at frame 30 (WOZ 1E4), power 50 |

So the source has one circle that begins again every 40 frames: row 1183 grows from 100 to 520 in 14 frames, height 400. The moves of WO4 could not be read (container `A2G 0500`, packed).

How DW6 plays it: 1A4 to its end, then 185-18D and 191 in a ring, each to its cut (`FUN_00511fb0`, `FUN_00512550`). When the button is let go or the gauge is empty, it goes from the cut into the short strike 194, 1C1-1C6. This gives the source's order without new code:

| Action | Clip | Bullets | Cut |
|---|---|---|---|
| 1A4 start | 1, then its end slowly there and back, 80 frames as stock | | |
| 185 | 3 and 4: hand goes down | circle at 10 | 49 |
| 186-18D, 191 | 4 | circle at 1 | 40 |
| 194, 1C1, 1C2, 1C3 | 4, over and over | circle at 1, 2, 12, 22: every 40 frames | |
| 1C4, 1C5 | rest of 4, then 5 | 1C5: last blow at 16, power 60 (row 29, radius 80 to 500) | |
| 1C6 | rest of 5, then the idle | | |

- "Circle" is two bullets of the same frame: row 28 hits, row 30 is only the picture (see the bullet rows). In the test, the reach is 520 in all 24 directions.
- **Power:** 30 every 40 frames is 0.75 a frame for one enemy; Lu Bu has 0.93, the first kit had 0.97. Power and interval are the source's. For the last blow the source has 50 in the attack record and 60 in the bullet row 1184; here it is 60. What the source makes of the two numbers is not established.
- The joins of the ring are 1.9 degrees at most.
- The short strike has 274 frames, as stock. Its last circle is 69 frames before the last blow, so the picture ends about 23 frames before that blow.
- **Bit 23 of the first word** (value 0x80 at +2) must be set in a record that makes a bullet; the makers `FUN_0051e240` and `FUN_0051f600` leave at once without it. The Musou slots are weapon blows and do not have it in stock. `records()` sets it for each ring. Two checks look for this fault:
  - `tools/moveset/check_bullets.py <stock folder> <moves.bin>` reads the records. The kit runs it too and stops on a fault. Stock has six such records in four sets (1A2, 168, 151, 159, 15A); a copy of one is not a fault. The other way round, bit 23 without a row, does nothing.
  - `tests/attack_bullets_test.cpp` plays each action through the game's own code and prints the frames. In this file all 65 named bullets come. In the 64 stock files only the same six do not come.
- In M24 (1C0) the left upper arm turns by 171 degrees in one frame. The source does the same (172), so it stays. In 180 a shoulder turns 105-150 degrees in one frame, because the rising slash is played faster there.
- **There is no Musou in the air.** DW6 has no slot for one: the button only starts 194, or 1A4 and then 185. His air clips M25 and M26 and their projectile (row 16A8) stay unused.

**His own bullet rows** ([guest_bullets.md](guest_bullets.md)). `tools/wo3u/orochi_bullets.py` makes `bullets.bin` and writes the numbers into the attack records; the kit calls it last. The row `orochi` in `slot42_guests.h` has `kMovesOwnBullets`, so **a kit without `bullets.bin` locks him: the first kit does not work with this DLL.** Life, size, speed, growth and power are read from the player's WO3U (entry 6731, row n - 4000).

| Number | Move, source row | Action, frame | What | Life |
|---|---|---|---|---|
| 20 | C1a, 1169 | 15C, 1A6-1A8: 36 | ring, 60 to 510, height 300 | 15 |
| 21 | C1b, 116A | 1E3-1E5: 27 | ball from the left hand, radius 150, 20 a frame, 1180 units | 59 |
| 22 | C1c, 116B | 1E6, 1E7: 36, 40, 44, 48, 52, 56 | six shots as a fan from the right hand, radius 150, 40 a frame, 240 units | 6 |
| 23 | C2a, 117E | 154: 20; 1D4, 1D5: 38 | area around him, radius 230, height 400 | 15 |
| 24 | C3a, 117F | 1D9, 1DA: 33 | ball forward, radius 50, 20 a frame, 1180 units | 59 |
| 25 | C3b and N2, 1167 | 159, 15A, 1DB, 1DC: 27 (left hand); 141: 22 (right hand) | area on the ground below the hand, radius 130 | 15 |
| 26 | C4c, 1182 | 1E2: 30 | ring, 60 to 630, height 400 | 19 |
| 27 | N9, 1168 | 148: 36 | ball forward, radius 90, 50 a frame, 2450 units | 49 |
| 28 | Musou circle, 1183 | 185: 10; 186-18D, 191, 194: 1; 1C1: 2; 1C2: 12; 1C3: 22 | ring, 100 to 520, height 400 | 14 |
| 29 | triangle in a run and last blow of the Musou, 1184 | 15E, 161: 24; 1C5: 16 | ring, 80 to 500, height 400 | 14 |
| 30 | picture of the Musou circle; no source row | with each 28 | lies still, hits nobody (flag 4) | 46 |

Number 20 is also the triangle in the air: action 167, frame 1, as in the source (1169).

- **Power and reaction** come from the attack record, as before (bit 26), not from the row: in WO3U they have other numbers. N2, N9, C2a, C3a and C3b were blows of the scythe in the first kit. They now hit only with the bullet, as in the source. They keep power and reaction of the blow; their flags are those that stock bullets have in the same places (0x82, 0x05 in the square chain; 0x92, 0x25, 0x28 in the strong chain).
- **The fan is data only** [high, in the game's own code]. Flag 10 (along the X axis of the bone), hit type 9 (right hand) and +0x35 = 4 with the window 36-56. The source has the same flag, the same hit type and the same repeat. The six shots go 92, 46, 8, -23, -65 and -78 degrees from the front (left is plus); in the source 93, 45, 6, -23, -65, -79. They fly level (7 degrees up at most), 170 units above the ground.

**Direction and reach**, measured with `tests/attack_bullets_test.cpp`: the attack records, the joints of his clips frame by frame, the game's own spawner, movement and hit test, one thin enemy in 24 directions.

| Move | Reach in the game's code | Source |
|---|---|---|
| C1a, C4c, Musou, its last blow, run, air | 510, 630, 520, 500, 500, 510, **the same in all 24 directions** | the same |
| C2a | 230 in all directions | the same |
| N2, C3b | 190 in front, 60-70 behind | the area is at the hand, as in the source |
| C1b, C3a, N9 | 1300, 1200, 2500 straight in front | balls, also forward only in the source |
| C1c | 400-460 in the front half, 90-260 behind | fan over the front half |

Every ring, area and ball touches one enemy once. The fan is different: one enemy in front of him is touched by all six shots at 50-100 units, by 3 at 200, 2 at 300, 1 at 400. Each shot has the power of the record (60, at rank 4 65), as in the source. The first kit had two rings there. The test does not run the damage code, so how much of it counts is open. If C1c is too strong, lower the power of 1E6 and 1E7.

**The pictures, first choice: his own effects** ([orochi_effects.md](orochi_effects.md)). `orochi_kit.py --own-effects`, or `orochi_bullets.py ... real`, writes these numbers. The effect files of that document must be installed with them; the author chose the set `chosen`.

| Number | 20 | 21 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Effect | 144 | 146 | 148 | 150 | 151 | 152 | 162 | 164 | none | 230 | 231 |
| Byte +0x51 | 20 | 22 | 24 | 26 | 27 | 28 | 38 | 40 | 255 | 106 | 107 |

- The rows that lie still (20, 23, 25, 26, 29, 30) also have **flag 9**, so that their effect lies flat: [orochi_effects.md](orochi_effects.md), section 8.
- Scale +0x52 is 10 in all rows, and all rows have **flag 18**: these effects are endless, and with the flag the effect belongs to the bullet and ends with it. Read in the exe [high]: the flag has one reader for bullets (0x4FC1D9), which chooses the attached effect (`FUN_0057fc30`) and not the free one (`FUN_00580040`). Every way in which a bullet ends goes through `FUN_004fb0e0`, and its first call (0x57FD60) stops the effect: time over, a hit, the owner gone, a wall, the edge of the map. The end and the restart of a battle empty both lists. If 100 bullets are in the air, no bullet and no effect is made. The test compares all this with and without the flag: same bullets, same hits.
- **Musou circle:** the picture must not begin again with each hit, because effect 231 grows for about 20 frames. So the second and later bullets of row 30 only renew the first one: see "A picture that goes on" in [guest_bullets.md](guest_bullets.md). With an older DLL the kit works, but the circle begins again every 40 frames.

**The pictures without these files** are stock effects. Chosen from the effect files by colour (tints and textures of the sprites), size (radius and scale of the stock rows that use the effect) and kind; nobody has seen them on him yet. Effect number, and in brackets the scale (10 = natural size):

| Number | First choice | Second choice |
|---|---|---|
| 20, 28, 29 | 222 (10), blue-violet flat ring; the C4c ring of the first kit | 286 (10), strong violet ring of the traps |
| 26 | 222 (12) | 286 (12) |
| 30 | none | none |
| 23 | 223 (9), pink-violet burst on the ground | 216 (11) |
| 25 | 223 (5) | 203 (6), orange-red burst |
| 21, 24, 27 | 254 (30, 10, 18), blue-violet ball of light that flies with the hit | 242 (19), 253 (10), 242 (11): pale yellow, orange |
| 22 | 250 (10), blue-white flat wave | 234 (8), pale orange |

- The colours of the source were not read. Violet and blue are a choice to fit him; the first kit had yellow-orange rings (218, 219).
- `orochi_bullets.py <WO3U> <extracted/pc> <out> "21 24 27"` writes the file with the second choice for these numbers. Only `bullets.bin` changes, so the author can compare quickly.
- The size of a picture is fixed; it does not grow with the ring. A one-shot picture (rings, areas) has two copies.
- Wrong numbers cannot hide: `check_bullets.py` and `attack_bullets_test.cpp` have to give 65 of 65 bullets.

**5. Horse.** Hips and legs stay Lu Bu's, so he sits right in the saddle. The upper body is Orochi's.

| Slot | Source clip | Hit, cut |
|---|---|---|
| 44 mounted idle (also 54, 56) | 26: scythe low at the right side, left hand 5 units from Lu Bu's place on the reins | |
| 181 first square, to the left | 86, with 8 frames before it from the idle | 16-21, cut 32; starts at 8 after another attack |
| 182 second, to the right | 87 | 11-16, cut 26 |
| 183 third, to the left | 86 | 8-13, cut 24 |
| 184 triangle (also 19A, the end of the Musou on horseback) | 103, with 8 frames before it from the idle | 30-36; 19A ring (stock row 50) at 33; both start at 16 after another attack |
| 1A5 start of the Musou on horseback | M1, as on foot (1A4): the left hand goes up and stays there with a slow movement (new slot 1F0, 120 frames as stock) | |
| 198, 199 Musou on horseback | 86 (new slot 1F2, begins with the raised hand) and 87 (slot 182) in turn | 16-21, cut 32, start 8; 11-16, cut 26 |
| 45, 46, 4D-53, 55, 57-59 ride, jump, lean | Lu Bu's, with the right arm and scythe of slot 44 | |

- **The chain is 181, 182, 183, 182, 183 ...** (`FUN_00511ba0`): after the third square comes the second, not the first. The first kit ended 183 with the pose after the right swing, and then 182 began the right swing again: a jump of 179 degrees in every round. The author saw it ("he resets the initial attack animation"). Now 183 is the left swing.
- The source cuts at 14 and 28. Its poses fit at frame 19 of clip 86 and 23 of clip 87 (0.6 degree; at 14 and 28 it is 34 and 42 degrees), so the cuts are at these poses. The part after the hit runs a little slower, so a round takes as long as Lu Bu's.
- **Square held, frame by frame in the game's code.** Largest turn of a body part in the tick of the change, against the largest one in the ticks beside it:

| Change | Orochi | Lu Bu |
|---|---|---|
| 181 to 182 | 6.9 of 13.8 | 8.7 of 16.9 |
| 182 to 183 | 16.0 of 29.2 | 8.7 of 13.2 |
| 183 to 182 | 6.9 of 13.8 | 9.6 of 16.2 |
| the same three, weapon | 1.6, 16.2, 1.6 | 27.9, 21.6, 28.2 |
| 181, 182, 183 to the triangle 184 | 33.7, 25.8, 33.7 | 16.9, 30.1, 18.5 |

  So a change is about half as fast as the swing around it, for Lu Bu 0.5-0.7. The one larger number, 182 to 183, comes from the faster swing of the source. All tapping speeds give the same poses.
- **The triangle after the first or third square** still has the longest way: the scythe is on the other side, about 120 degrees away. The game blends over 8 frames, 34 degrees in the largest step. The source has no other clip for it. After the second square the poses fit.
- 1A5: in 2 of 120 frames the shaft is up to 12 units in the outline of the horse (Lu Bu: 13, in 182).
- The shaft and the blade never touch the horse (model H60, every frame; a rough test with the outline of the horse). The lowest point of the blade is 184 units below the saddle; the ground is about 205 below it.

**6. Check of the flow: no stop, no restart.** Both faults that the author found were invisible in single clips; they came from the way in which the game goes from one to the next.

- `tests/move_flow_test.cpp` runs the game's own code for the choice of the attack, the clock, the blends and the fall, with a player who holds or taps the buttons, on foot and on a horse, from low jumps and high ledges. It writes action and frame of every tick.
- `tools/moveset/check_flow.py` makes the poses of it and prints the turn at each change, and each time in which he stands still. Its form `edges` does this for what follows every action, and for still parts inside every attack clip.

| Found | Why | Now |
|---|---|---|
| Triangle in the air: he stands still in the turn | byte +0x0E of action 166 is the length of the blend into it. Lu Bu has 50, for the one pose that he holds; in a blend the new clip waits, and most falls are shorter | 0. The 13-frame turn repeats without a gap until he lands, from any height; then the strike with a blend of 4 |
| Horse: the right swing begins again | order of the chain, see above | 183 is the left swing |
| Start of the two air attacks: up to 180 degrees from the pose of the jump | the game starts a first attack with blend 0, whatever the record says | both begin in frame 6 of the jump turn (17); the jump itself goes from 16 into 17 without a step |
| 15D back to N1: 44 degrees | cut 45 | cut 54 |
| Links back into N1: a jump back | after a link the game begins N1 at frame 0, not at the start frame of the record; the links ended in frame 10 | the links of his own slot lead to frame 0. The test build on Lu Bu is unchanged |
| 1A0, clash: one still pose | | the slow push |
| Start of the Musou on horseback, 1A5: 111 ticks without movement | it showed the mounted idle, which breathes slowly. Lu Bu stops there too, 17 ticks at most | the raised hand |
| Second square on horseback, then triangle: 7 ticks without movement | a blend waits in the first frame of the new clip, and that frame is the last pose of 182 | 184 and 19A begin 8 frames later in the clip after another attack |

What is left of large changes is not worse than stock Lu Bu: the turns 2, 3, 4 into 5, 197 into the air attacks, 1A1. No scenario has a still part of more than 6 ticks any more; stock Lu Bu has them in 1A5 and in his dive.

**File size.** With all moves the file was 9.8 MB, more than the largest stock set (9.1 MB, Dong Zhuo). The keys of the clips now have a tolerance 1.4 times as large, which gives 8.8 MB. Hands, feet and scythe are then at most 2.2 units from the exact place; the measured foot speeds stay the same to 0.5 a frame. Lu Bu's stock set has 4.6 MB. The heap of a battle with him was not measured.

### His voice

`python -I tools/wo3u/guest_voice.py orochi <WO3U folder> <extracted/pc> <ffmpeg.exe> <out mods folder> [wav folder]` writes `guests/orochi/voice.bin` (1.8 MB, 4 seconds). It has a table with one row per character. The code: character_import.md, "Voices of several officers". Offline tests pass; nothing was heard in the game yet.

**Source [high].** LINKFILE_000 entry 6189 + n has the battle shouts of character n (Orochi n = 109: 6298; Orochi X 6307). MS ADPCM, about 24,000 Hz, Japanese. The first word of the head is `_HBW`, as in DW6, but the records differ; the tool describes them. There are 19 places with one or two takes. Characters 105-131 have nothing at places 10 and 11.

**Places.** 0-9 mean the same in both games: his WO3U attack records name them in byte +0x46 in that way, and the mean lengths of the officers who are in both games agree. The others are a choice by use and length and **need the author's ears**.

| DW6 place | Use | From WO3U | Seconds |
|---|---|---|---|
| 0, 1 | squares; come at random | 0, 1 | 0.60, 0.59 |
| 2, 3 | strong, strongest attack | 2, 3 | 0.71, 1.04 |
| 4, 5, 6 | hurt: light, medium, heavy | 4, 5, 6 | 0.44, 0.57, 0.76 |
| 7 | death | 7 | 1.53 |
| 8, 9 | start of the Musou, of the true Musou | 8, 9 | 1.21, 1.57 |
| 10 | last blow of the true Musou | 12, which he shouts at the last blow there | 2.17 |
| 11 | special attack | 14, the start of his other Musou [med] | 1.55 |
| 12, 13 | called near a base or an ally | 13, 17 [low] | 1.81, 1.43 |
| 14 | clash won, throw | 2, second take [med] | 0.65 |
| victory, defeat | result screens | 15, 16 [low] | 1.18, 1.17 |

**Loudness.** WO3U is about 6 dB louder than DW6 (-8.5 against -14.3 dB, level of the loud parts). One gain for all shouts, -5.7 dB, brings him to the middle of the 41 stock officers, who reach from -18.2 to -11.8. Every place then lies between -15.5 and -12.4 dB. The two result clips are matched to the stock ones (-15.6 dB). 48,000 Hz, as all 615 stock shouts (the tool checks it).

**Spoken lines.** He has none that fit. The 51 lines are Lu Bu's text from the player's own file, with "Orochi" for "Lu Bu" and "the serpent" for "Red Hare". Their clips are silent and 2-7 seconds long, so that the text can be read. This is a choice and easy to undo; the timing was not seen in the game.

**Shout numbers** in his attack records (`shouts` in `orochi_moves.py`; the Lu Bu test build does not have them). Byte +0x2F also picks the grunt of who is hit: 0 light, 1 medium, 2, 3 and 10 heavy.

| Moves | Shout |
|---|---|
| Squares N1-N8 | 0 and 1, as stock: at random |
| N9, triangles that end a chain, and the blow after a won clash | 3 |
| Triangles that go on, and the attack out of the run | 2 |
| Air chain | 2; a second one is set for the second blow (frame 47). An officer says one thing at a time, so the game may drop it |
| Long Musou | short ones while the hand is down; the start is the game's own call of place 8 or 9 |
| Short strike, also the end of the long Musou | 1, 2, 3 on the ground, then 10 with the last blow |

### Is he ready? Every DW6 slot that a player can see

"Own" = his clip for the same purpose. "Substitute" = another clip of his. "Lu Bu" = stock clip; "led" = its start or end goes into Orochi's stance.

| What | Slots | State |
|---|---|---|
| Idle, run, walk, guard, turns | 0-5, 7-15 | own |
| Fast run | 6 | substitute: his run, faster |
| Jump, fall, landing | 16-1A | own |
| Edge of a ledge | 1B, 1C | own (arms of 1B in 1C) |
| Square chain and its links | 140-152 | own; the links are made from his clips |
| Triangle attacks, all ranks | 153-15C, 1A6-1A8, 1D4-1E7 | own, with his own bullet rows |
| Dash: square, triangle, triangle again | 15D, 15E, 15F | own |
| Fast run: square; triangle | 160; 161 | substitute (his horse swings on his running legs); as 15E |
| Air: square, triangle | 162-164, 165-167 | own |
| Long Musou, short strike | 185-191, 194, 1C1-1C6 | own |
| Musou start pose | 1A4 | own: the left hand goes up |
| Clash: hold, partly won, won, drawn | 1A0, 1A1, 1A2 + 1C0, 7C | substitute; drawn: own |
| Clash lost | 80 | Lu Bu (partner clip) |
| Attack out of the guard: square, triangle | 17A, 17B | substitute, own |
| Throw, second throw | 17D, 17E, 17F, 180, 1C7-1C9 | substitute |
| Being thrown | 7E, 7F | Lu Bu (partner clips) |
| Blocked hits | 16C-174 | own, one clip for six |
| Hurt, standing; dizzy | 68-73; 76 | own |
| Getting up | 60-67 | Lu Bu, led |
| Dodge roll; flip after a throw | 168, 169; 196, 197 | Lu Bu, led |
| Climb | 2F, 32, 33 | Lu Bu |
| Waiting, stage start, victory, defeat | 34-37, 3B, 3C-3F | own and substitute (3E, 3F kneeling) |
| Mounted idle | 44 | own, legs Lu Bu's |
| Horse attacks, Musou on horseback | 181-184, 198-19A | own, legs Lu Bu's |
| Ride, jump, lean | 45-46, 4D-59 | Lu Bu with Orochi's arm and scythe |
| Guard on horseback and hits blocked there | 49-4C, 19E, 19F | Lu Bu, 49 and 4B led |
| Mount, dismount, hurt on horseback | 40-43; 47, 48, 5A, 77, 78, 7D | Lu Bu, most of them led |
| Voice | | shouts own; spoken lines only as text |

**Result:** every attack and every stance is his. What stays Lu Bu's is only clips in which the body reacts or climbs, and the four partner clips. From the side of the moves he is ready for his slot. The author has played the first kit of the slot (2026-12-25) and found three faults: Musou, triangle in the air, horse. They are corrected here; the corrected kit has been checked offline only.

**All source clips are Orochi's own.** Their bytes are in no other container of a character in WO3U (6792-6937, 7115-7260). Orochi X shares only the jump charge.

### Orochi X on his own slot, officer 45

Added 2026-12-25. Not seen in the game yet. Tables: `tools/wo3u/orochix.py`; what it does not name is Orochi's. Three commands:

```
python -I tools/wo3u/orochi_kit.py --who orochix <WO3U folder> <extracted/pc> <installed mods> <out mods>        (4 minutes)
python -I tools/woz/orochi_effects.py orochix <Musou Orochi Z folder> <installed mods> <extracted/pc> <out mods>
python -I tools/newchars/guest_voices.py orochix <extracted/pc> <ffmpeg.exe> <out mods> --orochi2 <disc> --woz <folder> --wo3u <folder>
```

**The same as Orochi:** squares N1-N9, stance, run, guard, jump, horse, hurt (87 clips are the same in the entries 6901 and 6910), and the four scythes: 10623-10626 are byte for byte 10587-10590.

**His own:**

| Input | Attack | Source | Bullets |
|---|---|---|---|
| N1, triangle (up to three times) | he cuts upwards and rises, turns twice in the air with the blade round him, and lands | C2, clips 91-95 of 6910 | none, the blade hits |
| N2 | the square itself also makes a burst at the hand, radius 200, as Orochi's | clip of Orochi | row 23 |
| N2, triangle | he drives the scythe into the ground and five dark domes run forwards | C3, clip 96 | row 21 five times, one every 2 frames, 50 units a frame, 34 frames |
| N3, triangle | pillar of blood and a field of cracked ground round him, radius 450 | C4, clip 97 | row 22, four hits, one every 10 frames |
| Held triangle | red ray along the ground, 1,100 units | C1, clip 90 | row 20 |
| Triangle after triangle | rise, turn, second turn, domes, field | C2, C3, C4 | as above |
| N9 | dark ball from the hips | clip of Orochi | row 24 |
| Musou | he drives the scythe upright into the ground and holds it; a dark dome round him, radius 450, a hit every 40 frames, as long as the gauge lasts; at the end one sweep, radius 570, with the pillar | actions 172-174, clips 21-23 of 7233 | rows 27-30 |

- **Height of the rise:** in the source his hips go 225 units above the stance, out of reach of everybody on the ground. Here all three parts have 0.6 of that.
- **C3** stands still for 50 frames in the source while the domes run; here for 8.
- **C4 hits once** in the source, with one area for 89 frames. A bullet of DW6 hits each enemy once, so four short areas do it.
- **Row numbers 20-31**, because records of the stock set that he keeps name the stock rows 35, 49, 50, 71, 94 and 112.
- **Travel in the square chain:** 3.3 to 9.9 units a frame up to each cut, about 6.3 on average (DW6's own: about 4).

**Body** 8068, with pages 8630 (white hair, black armour, blue cracks: costume 1) and 8631 (red hair, pale skin, grey armour with blue cracks: costume 2). Hair (25 points, on the head) and tail (40 points, on the hips) are nets of WO3U and **move with the game's cloth code**: chunk `ONUN 6200` has the layout of DW6 behind a head of 0x74 bytes, so `tools/dw8/moving.py` takes it. Collision shapes are the source's. Checked with `tests/cloth_run_test.cpp` over 616 frames of stance, run and attacks: longest stretch 1.85 (hair) and 2.68 (tail, one moment of an attack; median 1.02), 31 welded pairs of vertices stay together, no invalid number.

**Pictures:** portrait 1794, page 915, weapon pictures 3604-3606; "Orochi" as his plate, "X" from "Xiahou Dun".

**Voice:** in Warriors Orochi 1, 2 and Z he and Orochi are one speaker, so the spoken lines are the same. WO3U has shouts of his own (entry 6307, no take in common with 6298), only Japanese: `voice_jp.bin` uses them with `--wo3u`. The English shouts are Orochi's.

**Checked offline:** `attack_bullets_test`, `bullet_effects_test` (four directions, 0 faults), `move_flow_test` with `check_flow.py` (no join worse than the turn on both sides of it, but for the change from the rise to the turn, 75 degrees in one frame against 53 before and 52 after), `slot42_test` with his real files.

### Study before parts 3 and 4: body and weapon on Lu Bu's slot (both are built now)

**Does the shaft still go through the body?** Counted in 23 attacks (every square hit except the double clip 14C, and all 12 triangle attacks), every second frame up to the cut, 453 poses. The line of the shaft was tested against the skinned mesh of trunk, hips, legs and head (no arms, coat, cape or hair). A pose counts when the line is inside for 10 units or more.

| Body | Weapon | Clips | Poses with the shaft in the body |
|---|---|---|---|
| Lu Bu | his own, two crossed pieces | test build | **106** (first piece 31, second piece 76) |
| Lu Bu | one piece with the length of Orochi's | test build | 1 |
| Orochi, moved onto Lu Bu's skeleton | Orochi's | test build | **0** |
| the same | Orochi's | test build without the limits on the slide of the hands | **0** |
| Orochi | Orochi's | source | 1 (C4c, frame 28, 11 units) |

So the author is right, but **the reason is the weapon, not the body.** Orochi holds a scythe near its end: 50 units behind the hand, 205 in front. Lu Bu holds the middle of 240 units, and a second piece crosses it. The scythe alone on Lu Bu's body already removes the fault. In Lu Bu's stock clips (run, hurt, horse, Musou; 4 poses per clip, 656 poses) Orochi's body with his weapon has 6 such poses, Lu Bu with his own 24. Not counted: arms, coat and the blade.

**What it needs**

| Part | Source | Work | Size |
|---|---|---|---|
| Weapon model | WO3U 10587: model and texture in one entry. 710 triangles, one material, one joint, shaft along +X with the blade in front, as DW6 wants it | triangle lists to strips, drop the tangent, add a colour: `build_rigid` of `tools/weapon/g1m_write.py` writes the rest | small |
| Weapon texture | 256x256 DXT5, the size of stock, G1T 0600 | new header, leave out the normal map | small |
| One piece in place of two | `WeaponData` rows 48-50 are `33 33`, `34 34`, `35 35`: the same model in both hands | byte 0 = 0xFF removes the second piece, as in the rows of Zhao Yun or Cao Pi. Six hit channels and the trail need a change: part 3 | built |
| Hit box | `WeaponModelData` rows 51-53 | box from the model: about -50 to 209 along the shaft, the blade reaches 149 to the side | small |
| Moves | the same clips | converter option: no limit on the slide of the hands, no second piece | small |
| Body | WO3U 8042, 15,119 triangles with coat | the way of `tools/dw8/dw8_outfit.py`: Lu Bu's skeleton stays, the mesh moves onto it. New: joint map of 7.3, vertex fields, lists to strips, the two coat parts (678 triangles) | medium |
| Body texture | WO3U 8588, 512x1024 DXT5, the size of stock | new header, leave out the normal map | small |

- **The skeletons fit.** All main joints stand at the same height within 4 units (hip 116 / 116, knee 65 / 62, head 188 / 190, hands 178 / 180).
- **Coat, cape, hair and snakes** are stiff at first, as in the DW8 outfits. The coat was not in the count above; the shaft can go through it.
- **The files need no change of the DLL** (the trail does, see part 3). The switch takes every file with the path of an archive entry (`ScanMods` in `src/game/loose_files.cpp`) under `mods\tests\orochi_chain\`: motion, body, body texture, weapon model and texture, and the two weapon tables. Loose files are not checked as outfits are, so run the check of the converter on the body first. The outfit folder would also show the body, but it cannot carry the weapon, and body and moves then have two switches.
- **Take care:** `WeaponData` and `WeaponModelData` are whole files. The test copies must be made from the tables that are installed, or the PS2 officers lose their weapons while the test is on.
- **What stays Lu Bu's:** idle, run, horse, Musou, voice, face pictures. In the idle and in the Musou his hands expect two crossed pieces. The left hand can be empty there. [med]
- An enemy or allied Lu Bu has the same body and weapon while the test is on. Three weapon models (51-53) can all be the same scythe at first.

**Order:** (a) weapon, box and moves on Lu Bu's body: built, part 3. (b) The body: built, part 4. (c) Orochi's own idle, run and Musou clips. Then own bullet rows and slot 44.

## 11. Not established

- How Orochi's body looks in the game, and at which height the C4c ring is.
- Homing and turning during attacks, in both games.
- The meaning of each reaction byte, so the exact stagger and launch of the source cannot be copied yet.
- The formats of the WOZ effects, sounds and voices.
- Where WO3U keeps effects and hit sounds, and what bytes +0x40-0x4F of its attack record mean (+0x46 and +0x47 are the shout and its frame).
- (Closed: which spoken line in WO3U is whose, with its English text, is in guest_voices.md, section 8.)
- The frame rate with 15,000-triangle officers, and whether DW6 draws triangle lists (strips are the safe way).
- Whether another version of WO3U has the same entry numbers.
- Whether any code picks weapon groups 52 and 55.

## 12. Questions for the author

1. **Triangle after a square hit:** the Orochi attack that belongs to that hit (design C, recommended), or always the same strong chain, as all DW6 officers have?
2. **Top rank:** loop the source's own pair of square hits (recommended), or loop the C4 rush (design B)?
3. **Orochi X:** an outfit of Orochi, with Orochi's moves, or his own slot with his own charge attacks?
4. **Tadakatsu's look:** the classic design (WO3U 7992, recommended), or the newer Samurai Warriors 4 design of WO4, which costs a new model converter first?
5. **First test:** Orochi's chain on Lu Bu's slot (recommended, nothing to close), or Tadakatsu's on Zhao Yun's as planned before?
