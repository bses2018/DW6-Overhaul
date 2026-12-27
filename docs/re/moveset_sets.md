# Moveset sets: another way to fight for any officer

`docs/content_contract.md` (sections 2 and 3) says what a set is. This page: how the DLL does it, its limits, how a set is made from Dynasty Warriors 8 and which weapons would suit whom.

## 1. In the DLL [tested offline with the game's own code; not played]

`game/movesets.cpp` reads `[Movesets]` once at the start, checks the chosen sets and puts them in place. Without a set it changes no byte (39 ways to have none are in `slot42_test.cpp`, `BadSetsTest`).

| What | Officers 0-40 | Added officers (41 and up) |
|---|---|---|
| `moves.bin`, `preview.bin2`, `cards.lzp` (his whole menu pack) | the archive entries 0x4A7 + motion set, 0x4E8 + motion set, 0x72 + officer lead to the set's files | `slot42_content.cpp` takes the set's file instead of the one in his folder |
| `bullets.bin` | rows for his motion set, `guest_bullets.cpp` | the same |
| Models of ranks 0-2 | free model numbers (`weapon_models.cpp`), written into his three rows when the game has loaded the table | his own numbers, the set's files |
| `weapon_d` (mythic) | a free number | a free number |
| Names | his three places in the table 0x750558 | as before, from the set's `weapon.bin` |
| One end, two ends, fans | `weapon_kinds.cpp`: a table by weapon group for the three places that know Lu Bu's 16 and the one that knows Xiao Qiao's 39 | the same table |
| Triangle after a square hit, no extra triangle | `test_orochi.cpp` asks `MovesetMoves(motion set)` | also his row in `kGuestTable` |

- **By motion set or by officer?** Each of the 41 officers has a motion set and a weapon group of his own (unittype.bin; Xiao Qiao's set is 47), so both are the same. Set 0 (Xiahou Dun) also stands in the rows 335, 343 and 344, but those are empty places: no weapon, the model of Yue Ying, and none of the 50 scenario files of the game names them (sections 1 and 2, unit arguments of section 5) [high].
- **Who borrows from him** (Orochi from Lu Bu) gets what was there before: `EntryWithoutSet`. That can also be a loose file, such as the PS2 moves.
- **Player 1, player 2, AI and gallery** read the same entries and rows. An AI officer has the set's moves; the triangle after a square hit stays for human players, as with the added officers. His triangle starts the strong chain.
- **Textures.** `textures\` in the folder of the set is served before `mods\textures`, only while the set is on, and also with `texture_replace=0`. The 2x menu pack and the cards of the camp menu (`camp_e.lzp`, texture 3 + officer) go there.
- **All or nothing.** A damaged file, a missing `set.ini` or another version: the log names it, and the officer keeps his own moves. `moves.bin` and `preview.bin2` belong together, `weapon.g1m` and `weapon.bin` too.

**Weapons with joints:** for Dian Wei (1), Sima Yi (2), Zhuge Liang (13), Diao Chan (15) and Zhen Ji (38) the game finds a chain, threads or a whip by the number of the group. With a stiff weapon it would read joints that are not there, so ten places ask the DLL now: section 10.

### The lookup

```cpp
WeaponLook look;                      // movesets.h
LookUpWeapon(officer, rank, &look);   // rank 0-3: Standard, Strength, Skill, mythic
```

It gives the row (hands, grip and model of ranks 0-2), for rank 3 the number of the model or -1 (then it looks like Standard), the name, and for rank 3 a card picture. The active set answers first. **For the mythic weapons:** `AddWeaponModels(group, models)` registers models under free numbers, and `SetMythicWeapon(officer, model, name, card)` makes it the answer for rank 3 where no set brings one. Both at the start, after `InstallMovesets`. Free numbers: 54, given out in the order of the calls; no save has them. The numbers 117-119 are never used, the game makes a chain for them (`FUN_004f95a0`).

## 2. Where Dynasty Warriors 8 keeps the way forward [high]

Only in the root track of the clip. Searched for the squares of all 77 weapons: the action records (32 bytes), the attack records (160), the lists of part 0, the transitions (32). None of them has a value that follows the distance.

- **Attack record**, as 16-bit words: 4 bone that hits (22 the right weapon, 21 the left, 1 the body for waves), 5 first frame, 7 how many frames, 9 hit stop.
- **Part 0:** a header of 0x20 bytes (count at +4), the sizes, then for each action a list on a 16-byte boundary: how many attack records, their numbers, then lists of transitions.
- **Transition:** word 8 = the action it leads to, words 14 and 15 = first and last frame for it.

The weapons differ widely: forward units per source frame over squares 1-6 (first 32 frames of each): Pugil Stick 1.64, Crescent Blade 2.81, Halberd 3.07, Dragon Spear 3.31, Double-edge Trident 5.02, Lightning Sword 7.89. So the planted feeling of the staff comes from its own clips.

Another cut of the same thing (root at frame 32 against frame 0) is in the last column of the table in section 6.

## 3. Longer steps [measured offline; the longer steps are not played yet]

Measure: way of the root in N1-N6, each up to its cut, divided by the frames.

| | units a frame |
|---|---|
| Stock Xiao Qiao / Zhao Yun / Lu Bu | 3.98 / 3.77 / 3.36 |
| Da Qiao's staff, first version ("planted") | 1.56 |
| Da Qiao's staff now | **4.00** |
| Lu Bu's halberd | **4.40** |

`stride = 4.0` in the `SPEC` of a table switches it on (`tools/newchars/stride.py`). For each square, and each triangle that neither leaps nor goes back, it adds the missing way:

- The hips get it evenly from the start to the cut (to the last hit for a closing triangle).
- A foot on the ground stays where it is. It takes the way in steps, one foot after the other, in the frames in which it moves most in the source anyway. A pair of steps needs 14 frames and adds at most 72 units.
- The legs are solved again; where one would not reach, the hips sink by up to 14 units.
- Clips that are fast enough already are left alone (N1-N3 of the halberd).

A foot on the ground moves 0.6-1.7 units a frame on average, as in the stock clips (0.3-1.7). The worst single frame of the staff is 11.4 (N6, where the source itself turns on the foot), of the halberd 14.1 (0x147, a turn). Without `stride` nothing changes: Jiang Wei and the fans come out with the same bytes as the installed files.

## The rule for the chain, and what every set is worth [measured offline, 2026-12-26]

The author, after playing Sun Ce, Lu Xun, Guan Ping, Xiahou Dun and Dian Wei: some movesets only repeat the same moves at the highest rank, instead of the waves that Lu Bu and Orochi have there; and triangle after two and after three squares had the same finish.

**The rule for every set, from now on:**

1. **Each triangle after a square (C2 to C6) has an end of its own**: another last blow, and either another wave or another way in which the enemy falls.
2. **The endless part of rank 4 (slots 14C and 14D) is a display:** at least four different strong blows in turn, with waves (rings or flying ones), the later ones wider than the first. Two source blows in each of the two clips keep the way of the game: the pair three times, then the link 152. A third slot between them would switch off that count (it is cleared in every slot without bit 5), so the pair stays a pair.
3. **What it is worth:** power a second at least the middle of the stock officers, **67**; crowd between their middle, **705**, and Lu Bu (1538) or Orochi (1767).
4. **It closes.** From the end of 14D the game goes into frame 0 of 14C with a hard cut, and 14C is entered from the hit before the loop as well. So **that hit (151, or the last square) and 14D must end in the same source clip at the same frame**. The stock officers have 0 to 9 degrees there; more than 12 is a fault.
5. The chain still gets stronger from rank to rank.
6. **On horseback every attack reaches the soldiers on the ground** ("On horseback" below; since 2026-12-26). The moves of Dynasty Warriors 8 are made for a lower saddle, so a swing that is right there can go over everybody here.

**The tool** `tools/moveset/renbu_audit.py` measures all of it (`stock`, `file`, `set`; `short` for one line). `kit.py set` and `kit.py moves` print the line and what is against the rule after every build of a set; `check.py` prints all joins of the endless part and counts an open one as a fault. `renbu_chain.py`, `check.py` before this and `move_flow_test` never looked at 14D to 14C.

### How it is counted

- Damage = power x attack^2 / defence^2 (`FUN_004daa80`). At ranks 2, 3 and 4 also x 1.20, 1.25 and 1.30 for everybody (`FUN_004db1e0`): **left out here**, so the ranks compare the moves alone.
- **Power a second** is for one enemy whom every blow reaches. A hit window counts once. Two channels in the same frames with bit 28 of the attack flags count once together (`FUN_0051c4e0`), without it twice. A wave counts once for each bullet; its power is that of the attack record if bit 26 is set, else that of the row. The row that follows (+0x4E) counts only where the game starts it (`FUN_004fb0e0`).
- `renbu_audit.py ... set` reports a number outside the rule as a fault (exit code 1), since 2026-12-26.
- **Crowd** is the same for a ground full of enemies, one on every 100 x 100 units: power x enemies in the area of the blow, a second. The area comes from the poses, the hit box and the size, speed and life of the row. It is a calculation of this tool, not of the game.
- **Not in it:** pushing away, enemies on the ground, the extra reach of Standard weapons. Frames are from cut to cut.
- "Join back": mean angle between the joints at the cut of 14D and in frame 0 of 14C, seen in the world, as in `renbu_chain.py`.
- "End alike": the last blow has the same row of waves; or neither has a wave and the enemy falls the same way; or the poses are less than 14 degrees apart.

**One thing is not as expected: Lu Bu and Orochi do not do more damage to one enemy.** Theirs (50 and 58) is below the middle of the stock officers. What feels strong is the wave: 140 wide, 750 long, through everybody, so the crowd number is more than twice the middle. That is why the rule has two numbers instead of one range from the middle to Lu Bu.

### Officers of the game

| | Squares, rank 2 / 3 / 4 | Blows in 14C + 14D | Their waves | Frames | **Power a second** | **Crowd** | Reach | **Join back** | Triangle alone, rank 1-4 | C2-C6 | End alike |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Lu Bu, stock** | 51 / 48 / 50 | 1+1 | 112 112 | 60 | 50 | 1538 | 950 | 0 | 63 / 80 / 81 / 74 | - | - |
| Zhao Yun, stock | 64 / 70 / 73 | 1+1 | 233 233 | 40 | 105 | 1267 | 500 | 1 | 82 / 99 / 72 / 79 | - | - |
| Guan Yu, stock | 94 / 88 / 91 | 1+1 | - | 54 | 67 | 1100 | 325 | 1 | 103 / 111 / 120 / 112 | - | - |
| Zhang Fei, stock | 49 / 48 / 50 | 1+1 | - | 56 | 54 | 1174 | 325 | 1 | 70 / 71 / 81 / 82 | - | - |
| Cao Cao, stock | 62 / 60 / 65 | 1+1 | - | 40 | 75 | 518 | 200 | 1 | 75 / 87 / 98 / 90 | - | - |
| Liu Bei, stock | 48 / 49 / 54 | 2+2 | - | 56 | 51 | 312 | 250 | 1 | 59 / 59 / 59 / 59 | - | - |
| Sun Ce, stock | 58 / 55 / 54 | 1+1 | 129 129 | 48 | 62 | 2203 | 1000 | 1 | 67 / 78 / 86 / 87 | - | - |
| Lu Xun, stock | 78 / 76 / 83 | 2+2 | 157 157 | 28 | 171 | 2932 | 775 | 2 | 89 / 107 / 115 / 105 | - | - |
| Guan Ping, stock | 57 / 55 / 56 | 1+1 | - | 64 | 47 | 691 | 300 | 1 | 70 / 74 / 79 / 67 | - | - |
| Wei Yan, stock | 71 / 67 / 68 | 1+1 | - | 54 | 56 | 705 | 250 | 1 | 63 / 66 / 68 / 68 | - | - |
| Xiahou Dun, stock | 44 / 43 / 48 | 1+1 | - | 54 | 56 | 646 | 325 | 1 | 62 / 64 / 70 / 68 | - | - |
| Dian Wei, stock | 69 / 57 / 70 | 1+1 | - | 58 | 72 | 367 | 150 | 1 | 79 / 85 / 61 / 74 | - | - |

Middle of all 41: 48 frames, **67** a second, crowd **705**, reach 300; the middle half has 54 to 78 and 406 to 913. All 41 rows: `renbu_audit.py <extracted/pc> stock short` (25 s).

### Added officers [the installed files]

| | Squares, rank 2 / 3 / 4 | Blows in 14C + 14D | Their waves | Frames | **Power a second** | **Crowd** | Reach | **Join back** | Triangle alone, rank 1-4 | C2-C6 | End alike |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Orochi** | 51 / 48 / 59 | 2+1 | 112 112 112 | 78 | 58 | 1767 | 950 | 1 | 57 / 57 / 67 / 62 | 51 / 56 / 63 / - / - | C2 = C3 |
| Orochi X | 51 / 48 / 59 | 2+1 | 112 112 112 | 78 | 58 | 1767 | 950 | 1 | 141 / 176 / 129 / 110 | 158 / 67 / 54 / - / - | - |
| Jiang Wei | 63 / 64 / 84 | 2+2 | 233 | 80 | 105 | 1442 | 500 | 0 | 82 / 93 / 85 / 81 | 48 / 46 / 43 / 85 / 70 | C2 = C4; C2 = C6; C4 = C6 |
| Da Qiao, fans | 66 / 57 / 73 | 1+1 | - | 66 | 41 | 698 | 300 | 0 | 58 / 50 / 53 / 53 | 51 / 31 / 41 / 32 / 26 | C3 = C4 |
| Da Ji | 44 / 43 / 48 | 2+1 | - | 109 | 36 | 319 | 325 | 77 | 58 / 51 / 47 / 47 | 48 / 36 / 34 / 36 / 35 | C2 = C5; C3 = C4 |
| Kiyomori | 60 / 64 / 65 | 2+1 | - | 102 | 50 | 563 | 275 | 93 | 49 / 49 / 57 / 56 | 42 / 47 / 34 / 73 / 40 | C3 = C4 |
| Sun Wukong | 63 / 57 / 67 | 2+2 | - | 140 | 34 | 258 | 400 | 0 | 57 / 65 / 49 / 54 | 49 / 29 / 38 / 24 / 38 | - |
| Tadakatsu | 59 / 55 / 58 | 2+2 | - | 109 | 55 | 1372 | 425 | 110 | 61 / 63 / 64 / 59 | 66 / 35 / 60 / 44 / 40 | C2 = C5; C3 = C4; C3 = C6; C4 = C6 |
| Keiji | 58 / 65 / 70 | 2+2 | - | 79 | 76 | 1546 | 350 | 94 | 68 / 68 / 68 / 68 | 68 / 74 / 73 / 106 / 51 | C3 = C4; C3 = C5; C4 = C5 |

**Open joins: Da Ji 77, Kiyomori 93, Keiji 94, Tadakatsu 110 degrees.** Not changed here.

### Sets, before the rule [as built at commit 75b8038]

| | Squares, rank 2 / 3 / 4 | Blows in 14C + 14D | Their waves | Frames | **Power a second** | **Crowd** | Reach | **Join back** | Triangle alone, rank 1-4 | C2-C6 | End alike |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Sun Ce, tonfas | 55 / 58 / 62 | 1+1 | - | 47 | 64 | 283 | 150 | 68 | 79 / 95 / 108 / 111 | 48 / 75 / 66 / 76 / 121 | C3 = C4; C5 = C6 |
| Lu Xun, twin swords | 71 / 72 / 77 | 1+1 | - | 53 | 68 | 616 | 250 | 86 | 72 / 76 / 104 / 110 | 57 / 66 / 124 / 82 / 85 | C3 = C4; C5 = C6 |
| Guan Ping, great sword | 58 / 54 / 63 | 1+1 | - | 59 | 51 | 481 | 300 | 9 | 72 / 70 / 68 / 79 | 49 / 52 / 51 / 44 / 75 | C3 = C4; C3 = C5; C4 = C5 |
| Wei Yan, voulge | 50 / 51 / 59 | 1+1 | - | 44 | 68 | 895 | 225 | 17 | 86 / 92 / 88 / 93 | 52 / 62 / 68 / 59 / 71 | - |
| Xiahou Dun, podao | 56 / 55 / 60 | 1+1 | - | 55 | 55 | 402 | 275 | 0 | 96 / 97 / 101 / 104 | 80 / 77 / 87 / 78 / 71 | C2 = C4; C3 = C5; C3 = C6; C5 = C6 |
| Dian Wei, axe | 65 / 67 / 71 | 2+1 | - | 79 | 55 | 521 | 200 | 0 | 62 / 63 / 67 / 88 | 55 / 54 / 58 / 93 / 100 | - |
| Lu Bu, halberd | 54 / 54 / 57 | 2+2 | - | 109 | 37 | 873 | 425 | 0 | 69 / 77 / 80 / 80 | 48 / 56 / 44 / 36 / 62 | C3 = C4; C5 = C6 |
| Da Qiao, staff | 54 / 54 / 62 | 2+2 | - | 86 | 56 | 182 | 175 | 0 | 67 / 72 / 66 / 79 | 55 / 50 / 65 / 52 / 41 | C3 = C4; C3 = C5; C3 = C6; C4 = C5; C4 = C6; C5 = C6 |
| Huang Zhong, bow | 45 / 45 / 48 | 1+1 | 15 | 51 | 59 | 57 | 2100 | 59 | 60 / 66 / 53 / 55 | 43 / 52 / 81 / 9 / 47 | - |
| Meng Huo, gauntlets | 52 / 52 / 54 | 1+1 | - | 54 | 72 | 168 | 225 | 98 | 45 / 50 / 59 / 54 | 31 / 65 / 45 / 83 / 45 | C5 = C6 |

What that says:

- **No set had a wave in the endless part** but the arrow of the bow, and most had only two blows there. That is what the author saw.
- **Sun Ce and Lu Xun:** the jump of 68 and 86 degrees comes in every round. C3 and C4, and C5 and C6, end alike.
- **Guan Ping, Xiahou Dun, Dian Wei, Lu Bu's halberd, Da Qiao's staff:** below 67 a second. The halberd has the lowest number of all (37).
- **Wei Yan:** the join (17) and two short clips.

### Sets, after the rule [offline tests; not played]

| | Squares, rank 2 / 3 / 4 | Blows in 14C + 14D | Their waves | Frames | **Power a second** | **Crowd** | Reach | **Join back** | Triangle alone, rank 1-4 | C2-C6 | End alike |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Sun Ce, tonfas | 55 / 58 / 65 | 2+2 | 129 71 50 | 97 | 72 | 1730 | 900 | 1 | 79 / 95 / 108 / 111 | 48 / 75 / 66 / 76 / 121 | - |
| Lu Xun, twin swords | 71 / 72 / 78 | 2+2 | 157 71 50 | 90 | 72 | 1556 | 675 | 0 | 72 / 76 / 104 / 110 | 57 / 66 / 124 / 82 / 85 | - |
| Guan Ping, great sword | 58 / 54 / 63 | 2+2 | 51 79 | 94 | 70 | 1527 | 475 | 0 | 72 / 70 / 68 / 79 | 49 / 83 / 51 / 68 / 75 | - |
| Wei Yan, double voulge | 50 / 51 / 59 | 2+2 | 71 164 | 98 | 71 | 1740 | 650 | 2 | 86 / 92 / 88 / 93 | 52 / 62 / 68 / 59 / 71 | - |
| Sun Shang Xiang, wheels | 49 / 54 / 56 | 2+2 | 71 50 | 136 | 74 | 1467 | 800 | 0 | 59 / 76 / 80 / 84 | 45 / 65 / 70 / 72 / 52 | - |
| Dong Zhuo, bombs | 62 / 66 / 71 | 2+2 | 203 201 202 208 | 106 | 115 | 1761 | 675 | 0 | 91 / 97 / 168 / 139 | 85 / 58 / 104 / 192 / 47 | - |
| Meng Huo, gauntlets | 52 / 52 / 54 | 2+2 | 49 71 145 | 104 | 72 | 1654 | 425 | 1 | 45 / 50 / 59 / 54 | 31 / 65 / 45 / 83 / 45 | - |
| Taishi Ci, twin rods | 64 / 65 / 73 | 2+2 | 71 50 | 113 | 81 | 1259 | 300 | 0 | 64 / 84 / 101 / 106 | 55 / 80 / 90 / 87 / 80 | - |
| Ling Tong, nunchaku | 63 / 64 / 68 | 2+2 | 71 50 | 150 | 72 | 1174 | 300 | 0 | 59 / 67 / 79 / 82 | 52 / 74 / 65 / 84 / 72 | - |
| Zhen Ji, flute | 74 / 74 / 78 | 2+2 | 71 50 | 183 | 69 | 1086 | 300 | 1 | 61 / 66 / 70 / 76 | 41 / 70 / 50 / 58 / 50 | - |
| Zhou Tai, curved sword | 60 / 55 / 58 | 2+2 | 71 50 | 121 | 71 | 1276 | 300 | 0 | 64 / 89 / 79 / 92 | 61 / 70 / 69 / 82 / 57 | - |
| Huang Zhong, bow | 45 / 45 / 48 | 7+2 | 18 18 18 18 18 18 50 25 | 172 | 73 | 742 | 6050 | 0 | 60 / 66 / 53 / 55 | 43 / 52 / 81 / 9 / 47 | - |
| Xiahou Yuan, bow and rod | 62 / 56 / 59 | 2+2 | 71 25 | 121 | 72 | 1086 | 6075 | 0 | 74 / 89 / 66 / 54 | 51 / 26 / 45 / 27 / 22 | - |
| Da Qiao, staff | 54 / 54 / 62 | 2+2 | 66 124 | 108 | 69 | 1093 | 325 | 0 | 67 / 72 / 66 / 79 | 55 / 79 / 65 / 82 / 44 | - |
| Xiahou Dun, podao | 56 / 55 / 60 | 2+2 | 51 145 | 102 | 71 | 1620 | 425 | 0 | 96 / 97 / 101 / 104 | 80 / 77 / 87 / 78 / 71 | - |
| Dian Wei, axe | 65 / 67 / 71 | 2+2 | 51 79 | 99 | 70 | 1614 | 725 | 0 | 62 / 63 / 67 / 88 | 55 / 54 / 58 / 93 / 100 | - |
| Lu Bu, halberd | 54 / 54 / 57 | 2+2 | 112 51 | 90 | 69 | 1751 | 875 | 0 | 69 / 77 / 80 / 80 | 48 / 56 / 74 / 36 / 62 | - |

For each of them the new motion file was compared with the one before, slot by slot: only 14C, 14D, 151, 152 and the records of the named triangle attacks differ. With Wei Yan every clip is another one, because all of them begin or end in his stance. The buttons (`newchars_moves_test`), `check.py`, `check_bullets.py` and `slot42_test` with these sets have 0 faults, and the pictures were looked at. (`slot42_test` took the seven sets of stock officers together; it does not try the staff, which belongs to an added officer.)
The game's own code makes every wave they name (`attack_bullets_test`), those of the endless part included.
**One limit of `check.py` changed:** step 191 of the long Musou is measured at its cut, like the other steps of that ring, not at the end of its clip, which the game does not reach there. With Wei Yan's own stance the end of the clip gave 179 degrees, though his cut is the same pose as before.
**Action and clip 125 stay free** in every set: the DLL adds the called-up transformation there. On 2026-12-26 they were free in all ten sets and in all added officers; `check.py` counts a set that uses them as a fault.

**What only play can show:** how the waves look beside the moves (they are pictures of stock rows; the rings have two copies each in the game's pool, so two officers with the same ring at the same moment may lose one), and whether the enemies stay near enough for all four blows.

### On horseback: does it reach the ground? [measured offline with the game's rule for a hit; the new ones not played]

The author, after playing Taishi Ci: with square on the horse he swings far too high and never hits anybody. That was so, and he was not the only one.

**How the game decides** (`FUN_0051ff50`, `FUN_004e42d0`): the diagonal of the weapon's box, swept from one frame to the next, against an upright cylinder for each enemy, 160 high and 50 in radius, on the ground. The saddle carries the rider **206** above the height that his clip gives. **Bit 27 of the attack flags** makes the weapon 100 longer for the hit (not for what one sees, and not for weapon groups 2, 15 and 38). Every officer of the game with a short weapon has it in all attacks on the horse; four of the sets had taken the records of a long weapon without it.

**What the officers of the game have**, area of one blow on the ground in units of 100 x 100, without the place of the horse itself: squares 4.2 to 13.9, triangle 2.5 to 17.7; the lowest point of the weapon is 51 below to 133 above the ground; to the side it reaches 200 to 350, for most of them only on the right. Weapons with joints, shots and rings on the ground are not measured.

`python -I tools/moveset/renbu_audit.py <extracted/pc> set <set> <moves.bin> <mods folder> horse` prints every blow; `stock <numbers> horse` the officers of the game (0 to 40: no fault). **`check()` counts an attack whose best blow has less than 3.3 (squares) or 2.4 (triangle) as a fault, so `set` ends with exit code 1, and `kit.py set` prints it after every build.** With the files of the morning of 2026-12-26 it names six sets.

| Set | Squares 181 / 182 / 183 before | now | Triangle 184 before | now | Musou 198 / 199 before | now | What was done |
|---|---|---|---|---|---|---|---|
| **Taishi Ci, rods** | **0 / 0 / 0**, lowest point 198 to 222 | 6.9 right + 5.5 left, each | 3.6 right, 3.2 left | 6.9 + 5.5 | 3.8 / **0** | 6.9 + 5.5 | another clip (section 20), bit 27 |
| **Wei Yan, voulge** | **0.1** / 8.1 / **0** | 9.6 / 8.1 / 8.8 | 6.1, 2.4 | same | **0** then 7.9 | 8.8 then 7.9 | leans 14 degrees to his left in the swing to that side |
| **Zhen Ji, flute** | 6.6 / 5.8 / 6.1 | same | **0, 0**, 215 above the ground | rings of 252 and 304 | 6.6 / 5.8 | same | she plays there; the flute never comes down |
| **Sun Ce, tonfas** | **2.0 / 2.2 / 2.0** | 4.1 / 6.5 / 4.2 | **0.9** right, **1.0** left | 2.9, 3.2 | 2.0 / 2.5 | 4.1 / 6.5 | bit 27 |
| **Da Qiao, staff** | **2.8** / 4.9 / **2.8** | 3.4 / 4.9 / 3.4 | **0.4, 1.1** | 4.9, 4.9 | 3.5, 5.1 | same | bit 27 for the triangle; the swing to the right hits 4 frames longer |
| **Xiahou Dun, podao** | 3.8 / **3.1** / 3.8 | 8.6 / 7.4 / 8.0 | 4.1, 4.7 | 8.9, 9.2 | 3.8, 3.0 | 8.5, 7.4 | bit 27 |
| Ling Tong, nunchaku | 3.6 / 3.3 / 3.5 | 6.6 / 7.2 / 7.0 | 2.6, 5.2 | 5.8, 11.2 | 3.6 / 3.3 | 6.6 / 7.2 | bit 27; in the rule before, but at its lower edge |
| Lu Xun, swords | 8.8 / 7.2 / 8.8 | same | 0 then 7.0 | same | 8.8 / 7.2 | same | nothing: the first blow of the triangle goes over, the second hits |
| Dian Wei, axe | 5.6 / 6.1 / 5.2 | same | 10.0, 8.2 | same | 11.5, 12.2 | same | - |
| Guan Ping, great sword | 6.9 / 7.4 / 9.8 | same | 8.3, 10.1 | same | like the squares | same | - |
| Lu Bu, halberd | 11.5 / 11.2 / 11.5 | same | 11.0, 6.9 | same | 10 | same | - |
| Xiahou Yuan, rod | 10.5 / 6.5 / 10.3 | same | 9.1 and a shot | same | like the squares | same | - |
| Sun Shang Xiang, wheels | 9.1 / 9.5 / 9.1 | same | 24 | same | like the squares | same | - |
| Huang Zhong, bow | shots, 18 down (game: 20) | same | rows 64 and 86, as in the game | same | shots | same | not measured |
| Dong Zhuo, bombs | thrown 10 down | same | two | same | thrown | same | not measured |
| Meng Huo, gauntlets | 3.5 / **2.8** / 3.5 | same | 3.0 | same | 3.5 / **2.8** | same | left alone (`HORSE_KNOWN`): the set is not worked on now |

**Still below the officers of the game, though they hit:** Da Qiao's squares to the right (3.4, least in the game 4.2: she holds the staff in its middle, and leaning made it less) and, by a hair, Sun Ce's first (4.1). The check allows down to 3.3 for that reason. Zhen Ji's rings and all other rings are not measured: they lie on the ground because of flag 0 of their rows, and Xu Zhu and Huang Gai have the same row 71 in their triangle on the horse.

**Of the added officers** (`file ... horse` with the installed files) two are named: Kiyomori's first square (271 above the ground; his beads are not measured well by this tool) and Wukong's triangle (1.9). Not changed.

**A level shot (rows 128 and 129) flies over everybody from the saddle**, so the check counts it as nothing; a ring at the hips (49, 50, 53, 71, 145) lies on the ground and hits.

## 4. Lu Bu: the halberd [passes all offline tests; not played]

```
python -I tools/newchars/kit.py set lubu_halberd <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/lubu_halberd.py`. Result and pictures: `extracted/tests/moveset_lubu`. His body, outfits, voice, stats and skills stay his own.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7119 | Light Halberd (2480) |
| Strength | 7120 | Sturdy Halberd (2481) |
| Skill | 7122 | Royal Halberd (2483) |
| **Mythic** | 7121 | **Sky Piercer** (2482) |

- **Why Sky Piercer:** it is the halberd he has in the novel and in the games. DW6 gives the same name to his Standard weapon; with the set on, only the mythic one has it. Not used: 7123, Soul Crusher.
- **Which model has which name:** the order of the models is taken as the order of the names, as with the staff. [med-high]
- **Models are not at 7091 + 5n for every weapon.** That rule fits the staff (43) only by luck: some weapons have more or fewer models. Look at pictures for each new weapon. The name lines 2400 + 5n are right for all.
- One blade: `weapon.bin` has no "two ends", so trail, light and hits come from the front end only. Box from -80 to 245 along the shaft.

### Moves

| | From DW8 |
|---|---|
| Squares 1-6 | clips 86, 87, 88, 89, 91, 93 |
| 7, 8, 9 (ranks 3, 4) | 115, 116, 105 + 106: swings of his sixth and third triangle attack |
| Rank 4, without end [new 2026-12-26, not played] | 89 leads in; then 115, the low cut of the last blow of his Musou (222) with the flying wave of his stock chain (row 112: 140 wide, 750 far), its leap (223) with ring 216 where he lands, and 89 again, in turn |
| Triangle after 1-5 squares | C2 104; C3 105, 106, 107 (one press each); C4 108; C5 109, 110, 111; C6 114-117 |
| Triangle alone / held | 104, 108, 107, 114 + 115, then 103 / 103 |
| Dash, air, horse, stance, runs, guard | his own clips of the halberd |
| Musou | 209-211, the two swings of 211 in a ring while the button is held; then 222 and the blow into the ground 223 |

- **Length of the chain** as in his own DW6 set: 4, 7, 9 hits, and no end in rank 4.
- **Five ends for five triangle attacks** (2026-12-26): C2 throws up, no wave; C3 throws away, no wave; C4 ring 252, away; C5 ring 304, C6 ring 425, both with the shock. Before, C3 and C4 had no wave and the same fall, C5 and C6 the same ring. C4 has power 0x32 a hit, not 0x3C, because it hits twice now.
- **Speed 1.15**; stance and runs 1.0; the long spin of C5 1.7.
- **Way in the Musou:** the source runs 9 units a frame. Half of it is kept; his own does 4 to 6.
- **Waves:** no bullets of his own, so there is no `bullets.bin`. C5, C6, the held triangle, the dash, the jump triangle and the Musou use the rings on the ground from his stock set.
- **Not in DW8, made from other clips:** Musou on the horse (99, 100), clash (86, 108, 223), counters and throws (86, 88, 104, 110, 111).

### Checks

`check.py`: 0 faults. The game's own button code: 997,088 checks. Bullets, model loader, order of play: 0 faults. `slot42_test` with the real folders of both sets (`DW6_REAL_SETS`): all parts, with and without each set. `loose_files_test`: all modes.

### What can look wrong

- He stands very still in the stance, and so in the first 80 frames of the Musou too: there the game shows the stance of every officer (action 0x1A4 plays clip 0), and his DW8 stance hardly moves.
- N3, N5 and N6 end in low, wide poses. The links that the source does not have turn the body most: 50 to 60 degrees into hits 7 and 9, about 100 into hit 10 and into the endless pair, over 8 to 10 frames.
- In throws the officer in the air follows his stock clip, so the hands may not meet the body exactly.
- Sounds: his swings and hits are those of his DW6 weapon.
- AI officers with his set fight with the chain and the strong chain, not with triangle after square.

### Cards

`cards.lzp` (his menu pack), its 2x version and the camp cards in `textures\`, and `card_d.dds` (512 x 336, DXT5, gold ground) are drawn from the models. **Order in a pack, from the top: Strength, Skill, Standard** (sprites 0x713850: Standard at y 336, Strength at 0, Skill at 168). In the camp picture it is Standard, Strength, Skill. `tools/wo3u/orochi_art.py`, `weapon_cards`, put them in the order Standard, Strength, Skill until 2026-12-25, so the kits of Orochi, Jiang Wei and Da Qiao made before that show the card of another rank in the station; they need their pictures again.

The cards of an added officer in the camp menu are not part of a set: only stock officers have a picture in `camp_e.lzp`. What the camp shows for Da Qiao with the staff was not checked.

## 5. Da Qiao: fans again, staff as a set

```
python -I tools/newchars/kit.py set daqiao_staff <DW8 folder> <extracted/pc> <mods folder with her kit> <out mods folder>
```

Moves as in `new_characters.md` 11, now with `stride`. The endless part and the ends of C3 to C6 are new since 2026-12-26 (there, "Ranks 3 and 4"). Results in `extracted/tests/moveset_daqiao`. To change an installation that has the staff kit in `guests\daqiao`:

1. Copy `fans\guests\daqiao\*` (moves, preview, bullets, eight weapon files, menu pack) over `mods\guests\daqiao`, and `fans\textures\*` into `mods\textures`.
2. **Delete `mods\guests\daqiao\weapon.bin`.** With it, she would hold one fan in the middle.
3. Copy `mods\movesets` into the game's `mods` folder.
4. `dw6overhaul.ini`: `[Movesets]`, `daqiao=staff` for the staff, no line for the fans.

`mods\textures\d818eb1c_dxt5_1024x1024.dds` of the old staff kit is no longer used and can go.

## 6. Which weapon of Dynasty Warriors 8 for whom

Built from this list: Guan Ping, Wei Yan, Xiahou Dun, Dian Wei, Lu Xun, Sun Ce, Huang Zhong, Xiahou Yuan, Sun Shang Xiang, Taishi Ci, Ling Tong, Zhen Ji, Zhou Tai. In DW8 weapon number n is the weapon of the officer with DW6 number n, for 0 to 40. The DW6 column is what the cards of the camp menu show; "before" is the weapon of the older games, from memory [med]. Way: units per source frame, squares 1-6; `stride` lifts what is under 4.

**Effort.** S: one weapon, as with Lu Bu: a table, two or three rounds of looking. M: two weapons or a hand weapon (grip of both hands, hits on both sides). L: thrown, shooting or bending weapons: own bullets or new code. Officers whose weapon has code of its own in the game: the DLL knows them now (section 10).

| Officer (number) | DW6 | DW8 weapon (n) | Way | Effort | Doubts |
|---|---|---|---|---|---|
| **Guan Ping (33)** | halberd | Great Sword | 3.2 | S | **built: section 7** |
| **Xiahou Dun (0)** | spiked club | Podao | 3.0 | S | **built: section 13** |
| **Wei Yan (32)** | broad club | Double Voulge | 4.3 | S | **built: section 8** |
| **Yue Ying (40)** | bow | Dagger-axe | 4.4 | S | she has a PS2 set too; which one is the default |
| **Cao Pi (22)** | sword | Dual Blade | 5.4 | S | blades at both ends: "two ends" is there. PS2 set too |
| **Huang Gai (25)** | club | Arm Blade | 6.7 | M | worn on the arm: grip |
| **Taishi Ci (23)** | trident | Twin Rods | 4.5 | M | **built: section 20**; the rods of the PS2 stay his default |
| **Zhang He (20)** | spear | Claws | 4.3 | M | PS2 set has claws already |
| **Sun Ce (28)** | spear | Tonfa | 2.6 | M | **built: section 14** |
| **Lu Xun (6)** | one thin sword | Swallow Swords | 4.7 | M | **built: section 11** |
| **Cao Ren (21)** | trident | Spiked Shield | 6.9 | M | large piece near the body |
| **Ling Tong (27)** | halberd | Nunchaku (60) | 3.9 | L | **built: section 21**; the staff in three pieces of the PS2 stays his default |
| Sun Shang Xiang (7) | bow | Wheels | 2.5 | M-L | **built: section 19**; many attacks throw them |
| Gan Ning (8) | two broad swords | Flail | 5.0 | L | chain |
| Xiahou Yuan (18) | broad blade | Bow & Rod | 5.8 | L | **built: section 18**; both weapons at the same time |
| Huang Zhong (31) | broad blade | Bow | 0 | L | **built: section 15** |
| Zhou Yu (5) | staff | keeps it; for a sword: Striking Sword (47) | 5.1 | S | before: sword |
| Zhang Liao (3) | two halberds | Twin Axes are much the same; for one pole blade: Pike (24, models 7189-7193) | not measured | S | before: one pole blade |
| Dong Zhuo (35) | club | Bomb | 1.9 | L | bullets, hardly walks |
| Pang Tong (34) | staff | Shadow Fan | 5.5 | L | wind bullets |
| Dian Wei (1) | flail | Axe | 3.6 | S | built: section 12 |
| **Zhen Ji (38)** | whip | Flute | 4.0 | S | **built: section 22** |
| **Zhou Tai (26)** | thin sword | Curved Sword | 4.3 | M | **built: section 23**; a sword that goes in and out of its scabbard; his own sword stays his default |
| Diao Chan (15) | whip | Mace (62), DW8's own is Chain Whip | 5.8 | M | DLL ready (section 10) |
| Sima Yi (2) | claws with threads | War Fan (13) | 1.7 | M | DLL ready (section 10); hardly walks |

Same kind of weapon in both games, so little to gain: Cao Cao, Sun Jian, Zhao Yun, Guan Yu, Zhang Fei, Zhuge Liang, Liu Bei, Xu Zhu, Xu Huang, Lu Meng, Sun Quan, Ma Chao, Yuan Shao, Zhang Jiao, Xiao Qiao.

The five officers whose weapon has joints can change weapons since the places of section 10 ask `weapon_kinds.cpp`. A set for them needs only its files.

## 7. Guan Ping: the great sword [offline tests only; not played]

```
python -I tools/newchars/kit.py set guanping_greatsword <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/guanping_greatsword.py`. His body, outfits, voice, stats and skills stay his own. `33Kanpei.bin` holds only tables, his stock clips lie in the shared motion files: `shared_moves.py` fills them in before the set is made. `check.py` needs that filled file as its stock file too.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7250 | Horse Cleaver (2565) |
| Strength | 7252 | Tiger Splitter (2567) |
| Skill | 7253 | Rune Blade (2568) |
| **Mythic** | 7254 | **Soaring Dragon** (2569) |

Not used: 7251, Stallion Cleaver (2566). The order of the models is taken as the order of the names, as with the others [med-high]: 7254 has a dragon's head at the guard. Mythic place 54 (`kSetPlaces` in `mythic_weapons.cpp`, `SETS` in `mythic_cards.py`).

### Moves

| | From DW8 |
|---|---|
| Squares 1-6 | clips 86, 87, 88, 89, 91, 93 |
| 7, 8, 9 (ranks 3, 4) | 104, 88, 89 + 91: from the end of N6 the second triangle attack fits best, from its end N3 |
| Rank 4, without end [new 2026-12-26, not played] | 89 leads in; then 91 and the whirl of his Musou (206) with his own ring where he lands (216), the run with the blade in front (214) and 89 again with the middle ring (352), in turn |
| Triangle after 1-5 squares | C2 104; C3 105, then 103 at a press; C4 106; C5 107 and 108; C6 109 + 110 with a wave |
| Triangle alone / held | 104, 105, 102, 106, 103 / 101 |
| Dash, dash triangle | 94, 214 |
| Air, horse, stance, runs, guard | his own clips of the great sword |
| Musou | 208 up to the lunge, 209 in a ring while the button is held, then 210 + 211 and the blow into the ground 213 |

- **Five ends for five triangle attacks** (2026-12-26): C2 throws up, no wave; C3 the leap, ring 216; C4 two broad cuts, no wave, the enemy flies away; C5 the last cut sends out the broader flying wave of his father's stock dash (row 133); C6 ring 480. Before, C3, C4 and C5 had no wave and the same fall. The moves themselves are the same.
- **Speed 1.4**; stance and runs 1.0; the long gathering of strength in C6 2.0. Squares 1-6 take 159 frames, 158 in his own chain.
- **Way:** squares 1-6 4.2 units a frame, each between 4.0 and 5.0 (`stride` 4). The leap of C3 went mostly up and got its own way (`go`).
- **Not in DW8, made from other clips:** Musou on the horse, clash (87, 106), counters and throws (86, 87, 91, 93, 103, 104).
- **Victory:** clip 28 puts the sword on his shoulder, 29 holds it there as a loop. So it ends in a held pose.

### What the DW8 files say [checked on weapons 33 and 0]

- **Clips 28, 29, 30 are the victory of every weapon looked at:** weapon to the shoulder, held (loops within 1 degree), back again. 31 raises the weapon. A victory made of 28 and 29 cannot end in the stance.
- **Hit windows** are in the attack record: u16 word 4 the bone (22 weapon in the right hand, 1 body), word 5 the first frame, word 7 the number of frames.
- **Links between moves** are in part 5, rows of 32 bytes: word 8 the next move, words 14 and 15 the first and last frame for it (bits 0x7FFF).

### Checks

`check.py`: 0 faults. The game's own button code (`newchars_moves_test`): 1,142,713 checks; chains of 4, 6 and 9 hits in ranks 1 to 3 and no end in rank 4. `mythic_weapons_test` with a copy of the game's `mods` and this set on: 175,055 and 213,406 checks. `move_flow_test` with `check_flow.py`: nothing over 50 degrees from one tick to the next beside the jumps. **`slot42_test` knows only the sets of Lu Bu and Da Qiao, so it says nothing about this one.**

`officer.py` writes `ui\station_e.lzp` with this set's gold picture alone. It is for the installer, which puts such files together; copied over the file of the game folder it would take away the gold pictures of all others.

### What can look wrong

- Jump to the stroke in the air: 100 degrees in the blend (his stock set has 78, others up to 117). The stroke down from the jump turns 80 degrees in its first tick.
- The links the source does not have (N6 to 7, 7 to 8, 9 to 10) turn the body over 10 to 12 frames.
- `mods\movesets\guanping` needs a DLL that knows place 54 for the mythic weapon. Without it, the other three weapons work.
- Throws and sounds: as with Lu Bu, section 4.

## 8. Wei Yan: the double voulge [offline tests; not played]

```
python -I tools/newchars/kit.py set weiyan_voulge <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/weiyan_voulge.py`. His body, outfits, voice, stats and skills stay his own.

**His stock file has no clips.** 17 officers of the game (Wei Yan 32, Guan Ping 33, Cao Pi 22, Yue Ying 40 and others) have only the tables in their `.bin`; the clips lie in `PtnMotion0N.bin`, chosen by the rows of `PtnData.bin`. `tools/newchars/shared_moves.py` puts them in first. An officer with a full file (Lu Bu, Da Qiao) comes out with the same bytes.

**Weapon.** Group 32 has no code of its own in the exe, so nothing in the DLL had to change.

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7245 | Curved Voulge (2560) |
| Strength | 7246 | Master Voulge (2561) |
| Skill | 7247 | Sky Voulge (2562) |
| **Mythic** | 7249 | **Hellish Voulge** (2564) |

Not used: 7248, Wicked Voulge. `weapon.bin` says "two ends"; the box goes from -122 to 287 along the shaft, 38 to the side of the blades. Mythic place 56 (`kSetPlaces`, `SETS`; the picture was drawn and looks right).

| | From DW8 |
|---|---|
| Squares 1-6 | clips 86, 87, 88, 89, 91, 93 |
| 7, 8, 9 (ranks 3, 4) | 108, 109, 110 + 111: his third triangle attack, whose steps lead into one another |
| Rank 4, without end [new 2026-12-26, not played] | 108 leads in; then 109, a leap (212) with ring 252 where he lands, a lunge (214) that sends out the wave of his stock held attack (row 164: 260 wide, flies 400), and 108 again, in turn. 108 to 109 and 212 to 214 are seams of the source |
| Triangle after 1-5 squares | C2 107; C3 108, 109, 110 + 111 (one press each); C4 112; C5 113; C6 114 + 115 |
| Triangle alone / held | 107, 112, 113, 114, then 106 / 106 |
| Dash, air attacks, horse | his own clips of the voulge |
| Stance, walks, runs, turns, guard, jump, hurt, clash [new 2026-12-26, not played] | **his own stock clips**, see below |
| Musou | 210, 211, 213; 215 round and round while the button is held; then 214 and the last blow 217 |

- **His own stance** (`own_stance` in `fullset.py`, 2026-12-26). In Dynasty Warriors 8 he stands and runs with the pole behind him: clip 0 has the right hand on the shaft and the left one 88 units from it. That is the source, not a fault of the grip, but it looks wrong. His DW6 clips hold the new pole well, because the shaft is the same: both hands 11 and 12 units from its middle line, the pole in front of him. So all clips that are no attack stay as they are in the stock file (49 of them, the same bytes), and every new move begins and ends in them. `preview.bin2` takes the same clip 0, so he stands like this in the camp, too. The hands: in the stance the right one is at -6 and the left one at +67 along the shaft, in the squares the right one at +54 and the left one at -25. So in the first 6 frames of a move the pole turns over once in his right hand (100 to 150 degrees), and in the 24 frames of the way back again.
- **Chain:** 4, 6, 9 hits, no end in rank 4, as with the staff.
- **Speed 1.1.** Way of N1-N6: 762 units in 177 frames, 4.3 a frame. His own moves do 2.3.
- **Musou:** the source runs 15 units a frame; 0.38 of it is kept.
- **Waves:** four rings of the stock table, no bullets of his own, so no `bullets.bin`.
- **Not in DW8, made from other clips:** Musou on the horse, clash, counters, throws.
- **Victory:** he stands for 140 frames as his host does, walks in (`Walk`, `ENDS`: new_characters.md 18), then clip 210: he lifts the weapon over his head with both hands. The pose is held from frame 74 to 90 of the source; 0x3D sways there. His own scene walks late (frames 150 to 310); with the walk at the start he was up to 261 units off its way, now 37 on average.
- **`plain_links`** (`moveset.py`): his stock links 14E-152 begin again with a hit of their own. With the option they become like those of the others.
- **`to_saddle`** (`fullset.py`): the riding clip 0x50 ends in the new saddle pose; the search for "what follows" by nearness does not find it with another weapon.

### Checks

`check.py`: 0 faults. The game's own button code (`newchars_moves_test`): 1,154,472 checks, chains of 4, 6, 9 hits and without end. `check_bullets.py`: 22 rows named, 0 faults. The game's model loader takes all four weapons. Order of play (`check_flow.py`): the largest jump of a joint between two moves is 58 units with his own stance (99 before it, out of the jump), 65-73 with the staff. `slot42_test` with `DW6_REAL_SETS=<out mods folder>` (part `sets`): the DLL takes the folder, alone and beside Lu Bu's; names, models, cards, moves, preview.

### What can look wrong

- **The pole turns over** at the start of each move out of the stance (148 degrees in 6 frames for the first square) and on the way back into it (24 frames), because his DW6 stance and the DW8 squares hold it from opposite ends. The left hand lets go for these frames.
- In 0x155 and C4 (clip 112) the source turns the shaft by half a turn in one frame. The weapon looks the same from both ends, but the trail may show one odd frame.
- Feet slide 1.2 to 4.7 units a frame on average; the worst single frame is 28.9, in N7 (0x146), a turning leap.
- AI officers with his set fight with the chain and the strong chain, not with triangle after square.
- Sounds: his swings and hits are those of his DW6 weapon.

## 9. Yue Ying: what the exe asks for [high for the calls, not tried]

`movesets.md` says that a set without arrows probably needs the bytes at 0x51F9F5 and 0x51E2AE changed. The calls say otherwise: `FUN_0051f9e0` (the compare with 40 at 0x51F9F4) has one caller, 0x51E2EF, inside `FUN_0051e240`; that one (the compare at 0x51E2AC) is the bullet spawner, called only from 0x51C1DA. Both only change the number, spread and kind of bullets. An attack record that names no bullet should not get there, so a Dagger-axe set without bullets should need no change. A **ring** is a bullet too: in her slots 0x140-0x14D, 0x160, 0x162 and 0x185-0x190 it would become several, or an arrow. So her set should have rings only in other slots, or the DLL takes the two compares out while the set is on.

## 10. Officers whose own weapon has joints: the list [verified on the exe's own code; not played]

Dian Wei (group 1) has a chain, Sima Yi (2) threads on claws, Zhuge Liang (13) a fan with parts of its own, Diao Chan (15) and Zhen Ji (38) whips. The exe knows them by the number of their weapon group (WeaponData row / 3; the row is the byte actor + 0x1EA). All 31 loads of that byte were read. These places compare it with one of the five:

| Place | Function | Groups | What it decides |
|---|---|---|---|
| 0x4E2343 | FUN_004e2330 | 2, 15, 38 | which clip the joints of the weapon play |
| 0x4E4133 | FUN_004e4110 | 2, 15, 38 | extra reach by longer joints (piece + 0x98, + 0x9C) |
| 0x4E42EA | FUN_004e42d0 | 2, 15, 38 | then no other extra reach |
| 0x506C3C | FUN_00506a40 | 1, 2, 15, 38 | the clip for the copies of an officer |
| 0x507A31 | FUN_00507990 | 2 | weapons on the bones 31 and 32, not 41 and 42 |
| 0x51C703, 0x51C718 | FUN_0051c4e0 | 1 (0x51C849: 16) | the loop over the units that are hit |
| 0x51D4BB, 0x51D4D0 | FUN_0051d2e0 | 1 (0x51D605: 16) | the same for objects |
| 0x51FDFC | FUN_0051fdd0 | 1, 2, 13, 15, 38 | the joint where the light of a swing is |
| 0x520120 | FUN_00520120 | 1, 2, 13, 15, 38, 39 | the joints that hit |
| 0x58B3DF, 0x58B3F2 | FUN_0058b340 | 1, 2, 13, 15, 16, 38 | the builder of the trail |

**What the DLL does** (`weapon_kinds.cpp`, `HOOK_JOINTS` in `slot42_content.inc`). Where the row is loaded, it is taken from a table: the row itself, or, for one of these groups with another weapon, the row of the same rank in group 0, which has no code of its own. In the two hit loops the compare with 1 asks for the kind. The trail asked already. So a new set for any of the five needs no more work in the exe, only its files.

- With no set for one of them, not one of the nine places is written.
- All or nothing: if a byte at one of the places is not the expected one, a set that brings a weapon for one of the five is refused, and he keeps his own moves and weapon. A set with moves only works as before. A weapon for one of the five without moves is refused too: his own moves turn joints that it does not have.
- **By the motion set, not by the weapon:** actions 0x1C3 of the sets 1 and 12 start effect 0x32 (0x574A56, 0x57C39F). A set for Dian Wei must leave 0x1C3 empty. Set 13 has a camera table of its own (0x417B2B, table 0x750AA4): Zhuge Liang only.
- **Not needed:** places that compare the number of the model (`FUN_004f95a0`, 0x5076FD, 0x507C35, `FUN_00502110`), because a set gets free numbers; `FUN_004e2760` and `FUN_004ed530` compare the body.
- **Sounds are data only.** The cues are in the action record (+0x24 to +0x33); no compare with a group was found. Dian Wei's chain is cue 0xF0.
- Rows built from the group without a compare: 0x4DD33D, 0x4E3DAA, 0x4E40B4-0x4E40FD, 0x4FDA4C, 0x4FDD8A, 0x50FBAA, 0x50FC46, 0x51C1A5 and others. They do not ask for the five.

`tests/weapon_kinds_test.cpp` runs the exe's own code at all these places for 58 groups and 3 ranks, stock and patched, alone and all five together: 225,732 checks.

## 11. Lu Xun: the twin swords [offline tests; not played]

```
python -I tools/newchars/kit.py set luxun_twinswords <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/luxun_twinswords.py`. His body, outfits, voice, stats and skills stay his own. The first set for a stock officer with a weapon in each hand.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7064 | Aerial Blades (2430) |
| Strength | 7065 | Swallow's Edge (2431) |
| Skill | 7066 | Petrel Blades (2432) |
| **Mythic** | 7068 | **Crimson Swallow** (2434) |

Not used: 7067, Swallow's Fury (2433). Mythic place 58. Group 6 has no code of its own in the exe.

- **Which model is which hand [settled with the gauntlets of weapon 41, where thumbs show it].** DW8 has two models for each weapon that comes in a pair: the first five (7059 to 7063) are for the **left** hand, the second five (7064 to 7068) for the **right**.
- A weapon of DW6 has one model. Here it is the right one, in both hands. The left one of DW8 is the same sword turned round its length by 180 degrees, so `TURN_LEFT` turns the left joint in all clips (`weapon_turns` in `kit.py`). Only the S of the guard shows it.
- **One pair is not equal in DW8:** the mythic one is a white sword (right) and a dark one (left). Here both are white.
- Hit box for all four and both hands: -10 to 135 along the blade. `weapon.bin`: flag 1 (one in each hand), style 3, as Liu Bei, Gan Ning and Zhang Liao.

### Moves

DW8 gives him two stances with a square chain each. The chain here goes through the first and then the second.

| | From DW8 |
|---|---|
| Squares 1-6 | clips 87, 89, 91, 93, 97, 101 |
| 7 (rank 2 on), 8 to 12 (rank 3 on) | the other stance: 88, 90, 92, 98, 102, and the leap 115 |
| Rank 4, without end [new 2026-12-26, not played] | 226, a long cut with both swords, leads in; then 205 (two whirls), 206 (a cut down out of a hop) and 226 again, in turn. Waves in this order: his own flying one (157), ring 252, ring 304 |
| Triangle after 1-5 squares | C2 117; C3 119 and the kick 121; C4 123; C5 125; C6 127 |
| Triangle alone / held | 117, 115, 126, 124, 127 / the dash 114 |
| Dash, dash triangle | 103, 126 |
| Air, horse, stance, runs, guard | the clips of weapon 6 |
| Musou | 214 + 215; 215 and 216 in a ring while the button is held; then 216, 221, 223 |

- **Chain:** 4, 7, 12 hits, no end in rank 4: the lengths of his stock chain.
- **Five ends for five triangle attacks** (2026-12-26): C2 throws up, no wave; C3 the kick, ring 180; C4 the cut, his own flying wave (row 157, 120 wide, 600 far); C5 the leap, ring 304; C6 the flying wave of his strongest stock attack (161, 230 wide). Before, C3 and C4 shared a ring, and so did C5 and C6. The moves themselves are the same.
- **Left out: 94,** the fourth square of the second stance. It strikes behind him.
- **C3 and C6** are one combo in the source and go on without another press (`next` in the slot, `open` in the clip).
- **Way: too much of it, for once.** Every square of the source is a dash: 7.6 units a frame, up to 11. His stock chain has 3.35, the farthest of the other sets 4.8. `most = 4.8` in the table (`lengthen` in `stride.py`) shortens a hit to at most so many units a frame, in proportion to the source's own progress, and the feet step instead of sliding. Squares 1-6 now go 777 units in 162 frames: **4.8 a frame.**
- **Speed 1.0.** His stock chain needs 147 frames for squares 1-6. Faster: 119 (1.3), 125 (1.1), 127 (1.2).

### Two hands [new here]

- `Swing(first, last, R)` or `(..., L)` is the hand that strikes. `Both` is one hit with the two together, which reaches each enemy once. It needs both channels of the record, so it can have no wave beside it.
- **The effect follows the hand** through the piece number of the channel (0 left, 1 right); the trail and the sparks are drawn at that piece. No other byte of the record depends on it: in the stock files of Gan Ning, Liu Bei and Zhang Liao the records of left and right hits have the same values everywhere else.
- **Grip.** The stock clips that stay (doors, ladders, falls) hold one sword. `regrip = {..., 'each': True}` puts both swords into them as they lie in the hands in the stance.
- **The check for the hand** takes each hit window and compares the ways of the two tips in it: the named one has to be the faster, and in front of him. That found clip 94, six wrong hands, and a kick (C3) that has no weapon in it at all; the kick now hits with the foot (hit type 13).
- **The check for the reach** plays the square chain in a row, takes each blade in each hit window within 60 units to the side, and asks whether it comes as far as the enemy whom the blow before could just reach. Stock Lu Xun: 21 to spare at the least, 73 on average. The set at first missed him by 64 with the fifth blow: its window ended while the sword was still coming round. Now frames 7 to 18. One is left at -25: the eighth, the whirl, whose sword is 104 to 118 in front of him for three frames, but mostly farther to the side. Mean: 130.

### Checks

- `check.py`: 0 faults. `check_bullets.py`: 21 rows named, 0 faults. The game's model loader takes all four weapons.
- Hands: 46 hits with the right piece, 32 with the left, none doubtful.
- The game's own button code (`newchars_moves_test`): 878,804 checks; chains of 4, 7 and 12 hits and without end; C2 to C6 at every rank.
- `move_flow_test` with `check_flow.py`: more than 45 degrees from one tick to the next only between jump, blow and ground.
- `slot42_test`, all parts, and with `DW6_REAL_SETS`: 16 ways to have a damaged set, and in each the officer keeps his own moves and the image of the exe stays the same byte for byte. New there: the game's own function loads the weapon tables, and every real set has its model in both hands or in the right one, as `weapon.bin` says, with its style and hit box.
- `mythic_weapons_test` with a copy of the game's `mods` and this set on (219,127 checks), and with six sets at once (218,799).
- The moves of the twelve sets and characters built with this library before are byte-identical after the changes to it.
- Pictures of all moves, both grips and the cards were looked at.

### What can look wrong

- The feet slide 1.6 to 4.1 units a frame on average in the squares (source: 1.2 to 3.6; stock officers: 0.8 to 1.9), because the dashes are shorter than in the source.
- Jump to the blow: up to 111 degrees when square comes in the first frame of the jump.
- **Many sets at once:** each set keeps numbers for four weapon models. With five of them on, 16 other weapon looks fit into the bank of the camp at once instead of 32. The game shows two.
- Throws: the other officer plays the clip of the stock throw beside these.
- Needs a DLL that knows place 58 for the gold picture of the mythic weapon in the menus.

## 12. Dian Wei: the axe [offline tests; not played]

```
python -I tools/newchars/kit.py set dianwei_axe <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/dianwei_axe.py`. His body, outfits, voice, stats and skills stay his own. The set needs the DLL of section 10.

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7029 | Iron Axe (2405) |
| Strength | 7031 | Beast Slayer (2407) |
| Skill | 7032 | Royal Axe (2408) |
| **Mythic** | 7033 | **Roaring Axe** (2409), golden card at place 57 |

Not used: 7030, Battle Axe (2406). **The weapon models of DW8 lie in the order of the weapon numbers from 7024 on, five for each, ten for a weapon of two pieces:** Podao (0) 7024-7028, Axe (1) 7029-7033, Great Axe of Xu Huang (19) 7144-7148, Pike (24) 7189-7193 [looked at as pictures]. The axe goes from -24..-37 to 142..147 along the shaft; `BOX` (lowest corner, then size) is the box of the largest one, the Royal Axe: -37 to 147, -8 to 8, -39 to 52.

| | From DW8 |
|---|---|
| Squares 1-6 | clips 86, 87, 88, 89, 91, 93 |
| 7-10 (the source ends at 6) | 87, 107 (half its way), 91, 111 with a ring on the ground |
| Rank 4, without end [new 2026-12-26, not played] | 88 leads in; then 89, a leap with the axe into the ground (219) with ring 216, the axe thrown out and caught again (220 + 222), and 88 with ring 352, in turn. The leap and the throw are out of his Musou |
| Triangle after 1-5 squares | C2 106; C3 107; C4 108 (the axe flies out and back); C5 109, then 110 by itself; C6 111 |
| Triangle alone / held | 106, 108, 107, 109, then 110 / 101 + 102 + 103: the axe flies round him |
| Dash, air, horse, stance, runs, guard | his own clips of the axe |
| Musou | 218, then 219 round and round while the button is held; 220, 222 twice, 223, 224 |
| Victory | he walks in, clip 31 (axe over the head), 28 and 29 (on the shoulder) |

- **Chain:** 4, 8, 10 hits as his own; rank 4 has no end. The five triangle attacks ended in five ways before and are unchanged, as are all squares.
- **A throw of the axe has to be used whole:** clip 222 cut in the middle let the axe jump from 400 units away back into his hand.
- **Speed 1.2**, single clips up to 1.6 (`OWN_SPEED`).
- **Way:** N1-N6 go 772 units in 172 frames, 4.5 a frame; his own go 2.4. Triangle alone: 310, 526, 641, 593, 71 units with `far` (202, 191, 542, 430, 71 without); his own 365, 679, 718, 709, 40. The foot on the ground moves 3.5 to 7.5 units a frame on average, in his own attacks 4.0 to 7.8.
- **`no_joints`** (`moveset.py`): the records of the flail name clips for its chain. With the option no action has one, because the axe has no joints.
- **0x1C3 is empty** (section 10), as are 0x1C2 and 0x1C4 to 0x1C8.
- **`far`** (`moveset.py`, `stride.py`): the way of single attacks in units up to the cut, `{0x155: 520}`; steps may be up to 150 units a pair there (`LONG_STEP`), a lunge instead of a walk. Sets without it keep their bytes (five checked).
- **`on_foot`** (`moveset.py`): attacks that get longer steps although the short hop from the one before looks like a leap (0x155).
- **`unwind`** (`moveset.py`, `blend`): while a weapon spins, its roll is counted on; when the player stops, the blend into the stance turned all those rounds back, up to 178 degrees a frame at the end of the held triangle. With the option it goes the short way. **The great sword, the voulge and the staff have places where the count is also more than half a turn; they are left as they were,** because the author has already played and liked them.
- **Sounds and hits** are those of Xu Huang's axe: cue 1 for 2, hit kinds 4 and 5 for 8 and 9, no chain (0xF0).

### Checks

`check.py`: 0 faults. `newchars_moves_test` (it now knows this chain): 935,834 checks. `check_bullets.py`: 12 rows named, 0 faults. The game's model loader takes all four weapons. `check_flow.py`: the largest turns between two moves are the jump attacks (87 degrees in the landing, which is as fast itself); from a swing to the triangle on the horse it was 180, as with his own flail, now 37. `slot42_test` with `DW6_REAL_SETS`: taken together with the sets of Lu Bu, Guan Ping and Wei Yan. `mythic_weapons_test` with four sets on: 214,653 checks. `installer_test`: passed. Each file of the folder left out or cut short, 22 cases with the card test: no crash; without the pictures of the cards the axe stays, in every other case he has his flail, moves and names back. With the options off, the files of the voulge, the great sword and the staff come out byte for byte as before.

### What can look wrong

- The hand is 8 units from the middle of the shaft all the time, as in the source.
- While the axe flies (N6, C4, the held triangle, the end of the Musou) it leaves the hand by up to 800 units. That is meant.
- Feet slide 1.3 to 2.5 units a frame in the squares, more in the leaps (N8, C3: up to 65 in one frame while he is in the air).
- The first Musou loop, the dash with triangle (695 units, his own 469) and C3 (559) go far.

## 13. Xiahou Dun: the podao [offline tests; not played]

```
python -I tools/newchars/kit.py set xiahoudun_podao <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/xiahoudun_podao.py`. His body, outfits, voice, stats and skills stay his own. `00Kakouton.bin` has all its clips, so nothing comes from the shared motion files.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7024 | Cutlass (2400) |
| Strength | 7026 | Qilin Blade (2402) |
| Skill | 7027 | Blade of Darkness (2403) |
| **Mythic** | 7028 | **Demon Slayer** (2404) |

Not used: 7025, Rebel's Cutlass (2401). A broad curved sword with a handle for two hands. **The first build had the Pike (7189-7193), a long pole: an error of this document, which nobody saw because no picture of the weapon was compared with its name.** Now checked by pictures: 7024 is the sword Xiahou Dun has in Warriors Orochi 3 (LINKFILE_000, 10151); 7026 has an animal cut into the blade, 7027 is black with a red eye. The weapons of the other sets (7250, 7245, 7119, 7306, 7029 and their higher ranks) were drawn too: they are the great sword, the double voulge, the halberd, the staff and the axe.

One hit box for all four, from -22 to 147 along the blade, -20 to 23 across, 14 thick; the models of the four lie between -14..-22 and 145..147, -6..-20 and 14..23. The broad blades of the game are 144 to 160 long (Huang Zhong, Xiahou Yuan, Zhou Tai). `weapon.bin` has style 1 as every sword of the game (byte 2 of the row; no reader found). Group 0 has no code of its own in the exe. Mythic place 55.

### Moves

**His clips lie two numbers higher than those of weapon 33.**

| | From DW8 |
|---|---|
| Squares 1-6 | clips 88, 89, 90, 91, 93, 95 |
| 7, 8 (rank 2 on) | the recovery of 95 and the two round swings of his Musou (217) |
| 9, 10 (rank 3 on) | 90, 111 |
| Rank 4, without end [new 2026-12-26, not played] | 90 with the leap of his Musou (215) and the ring of his stock dash (216) where he lands; the low cut of his Musou (218) and 111 with a ring of 425, in turn |
| Triangle after 1-5 squares | C2 106, 107 at a press, then 210 + 211 (from rank 3); C3 108 + 109, 110, 209 (from rank 3); C4 111; C5 112; C6 113 |
| Triangle alone / held | 88 + 106, 107, 210, 211, 113 / 209 |
| Dash, dash triangle | 96, 103 |
| Air, horse, stance, runs, guard | his own clips of the podao |
| Musou | 212 + 213; 214 in a ring while the button is held; then 215, 218, 219 |

- **Five ends for five triangle attacks** (2026-12-26): C2 ring 252, the enemy flies away; C3 ring 312 of his stock attacks, away; C4 ring 216, away; C5 ring 304 and C6 ring 475, both with the shock. Before, C2 and C4 had the same ring and fall, and so did C3, C5 and C6. Squares, presses and moves are the same.
- **Chain:** 4, 8, 10 hits, no end in rank 4: the lengths of his stock chain.
- **Speed 1.1.** Squares 1-6 take 168 frames; his stock chain needs 236, most officers 115 to 180.
- **Way:** squares 1-6 go 806 units, **4.8 a frame** (`stride` 4). Stock Xiahou Dun: 467 units, 2.0 a frame. 15 other stock officers: 2.3 to 4.6; Guan Yu 800 units. Hits 7 to 9: 5.9, 5.6, 5.3 a frame.
- **Reach:** the furthest point the blade gets to in each swing lies at least 69 units beyond that of the hit before, hits 1 to 10. Cao Cao, Sun Jian and Liu Bei: at least 34, 18 and 52; his own club -66. So the chain follows an enemy that is pushed back.
- **The end of N6.** In DW8 the chain ends there, with his back to the enemy: 147 to 180 degrees to every square. But clip 95 goes on: he turns round by himself (source frames 49 to 65 at this speed) and steps 100 units forward. Hit 7 is that turn, and it leads into the first swing of clip 217, which starts out of a turn as well. So no turn was invented, nothing folds in a blend, and N1 to N6 stay complete and in order. The other way, going on from N5, would have put the last blow of the chain out of its place.
- **The ring of the Musou:** each cut is the same pose (slot 0x185 begins in frame 44 from the second round on). The lead-out to the stance (`LET_GO`) needs 22 frames; a shorter one ended before the cut and the joins were 33 to 49 degrees.
- **Grip:** the right hand closes round the handle below the guard, the left hand holds its lower end or is stretched out, as in the source. In the stock records the club lies in the left hand: `regrip` takes the right one.
- **Swing and hits** are those of the broad blades of Xiahou Yuan, Huang Zhong and Zhou Tai: cue 0xEC for 2 and 8, hit kinds 0 (cut) and 1 (strong) for 8, 9 and 16. The cue is in bank 3 with the other swings, so it needs no sounds of another officer.
- **`unwind`** changes no byte here, so it is off.
- **Not in DW8, made from other clips:** Musou on the horse, clash, counters, throws. The kick C1 (105) is not used.
- **Victory:** in the stance for 50 frames, walks in, the sword on the shoulder (28), held (29).

### Checks

- `check.py`: 0 faults. `check_bullets.py`: 25 rows named, 0 faults. The game's model loader takes all four weapons.
- The game's own button code (`newchars_moves_test`): 1,204,717 checks; chains of 4, 8 and 10 hits and without end.
- `move_flow_test` with `check_flow.py`: squares and triangles at most 35 degrees from one tick to the next; more only around jumps (see below).
- `mythic_weapons_test` with a copy of the game's `mods` and this set on: 286,767 and 346,768 checks.
- `slot42_test` with `DW6_REAL_SETS`: the DLL takes the folder, alone and beside those of Lu Bu and Wei Yan. New there: every real set is first tried switched off, with its folder missing, and with each of seven files missing or cut short (16 ways per set). The officer keeps his own moves, the log says why, and the image of the exe stays the same byte for byte.
- **Pictures of the finished files** beside those of the source: all four models of the set in his hand (stance, N1, N3, N6, victory), the camp picture, the menu pack, `card_d.dds` and the gold picture at place 55. Every card shows the sword of its name. All moves were looked at with the Cutlass or the Demon Slayer.

### What can look wrong

- Jump to the blow coming down, and that blow to the ground: 65 and 76 degrees (his stock set: 70 and 71).
- The source itself turns joints fast: an upper arm by 160 degrees in one frame of clip 109 (C3), 102 in clip 210, 98 in N6. The foot he turns on in N6 slides 17.7 units in one frame; on average feet slide 1 to 2 units.
- Throws: the other officer plays the clip of the stock throw beside these.
- Needs a DLL that knows place 55 for the gold picture of the mythic weapon in the menus; the other three weapons work without.

## 14. Sun Ce: the tonfas [offline tests; not played]

```
python -I tools/newchars/kit.py set sunce_tonfa <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/sunce_tonfa.py`. His body, outfits, voice, stats and skills stay his own. Two hands as in section 11.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7220 | Oak Tonfa (2540) |
| Strength | 7221 | Studded Tonfa (2541) |
| Skill | 7223 | Infernal Tiger (2543) |
| **Mythic** | 7224 | **Conqueror's Roar** (2544) |

Not used: 7222, Goblin Fist (2542). Mythic place 59, the last one on its sheet. DW8 has one model for both hands.

- **The model is turned.** A DW8 tonfa lies along z, its long end at -z. The game draws the trail and the light of a weapon along +x, over the outer 60 %. `MODEL_TURN = -90` in the table turns the model around y, and `weapon_turns` turns the hand joints back in every clip, so it lies in the hand as in DW8.
- Hit box: -31 to 92 along the tonfa, the whole of it, because he also thrusts with the short end. `weapon.bin`: flag 1, style 3.
- **Sound.** The stock clips and records that stay are for a spear: swing cues 1 and 7 become 0 and 6, kinds 2 and 3 become 6 and 7 (wood), and both tonfas lie in the hands as in the stance (`regrip`).

### Moves

| | From DW8 (weapon 28) |
|---|---|
| Squares 1-6 | clips 87, 88, 89, 90, the kick 92, 94 |
| 7, 8 (rank 2 on), 9 to 11 (rank 3 on) | the attack out of the run 102, 103, 104, then 88 and 89 again |
| Rank 4, without end [new 2026-12-26, not played] | the end of the Musou: 220, the lunge, leads in; then 218 (two whirls), 219 (a high kick) and 220 again, in turn. Waves in this order: the one of his stock spear (129), ring 252, ring 304 |
| Triangle after 1-5 squares | C2 106; C3 107; C4 108 + 109; C5 110; C6 111, which ends with a kick |
| Triangle alone / held | 105; 111; 218; 219; 219 + 220 / 205 |
| Dash, dash triangle | 95 (he dives and rolls), the flying kick 221 |
| Air, horse, stance, runs, guard | the clips of weapon 28 |
| Musou | 212 + 213; 213 in a ring while the button is held; then 214, 216, 217, 218, 219, 220 |

- **Chain:** 4, 8, 11 hits, no end in rank 4: the lengths of his stock chain.
- **Five ends for five triangle attacks** (2026-12-26): C2 throws up, no wave; C3 the small wave of his stock spear (128, 100 wide, 600 far); C4 four turns on the knee, ring 180; C5 the leap, ring 304; C6 the kick, ring 475, and the enemy flies away. Before, C3 and C4 had no wave and the same fall, C5 and C6 the same ring. The moves themselves are the same.
- **His own chain begins again with a hit of its own** (actions 1C0 to 1C3), others with the first square. `plain_links` in the table makes the plain link and clears those four.
- **Clip 94 was left out in section 11 because it strikes behind; his 94 is a lunge in front.** The numbers mean different moves for each weapon.
- **Way:** the source goes 2.6 units a frame, less than his stock chain (3.4). `stride = 4`, `most = 4.8`. Squares 1-6 now go 696 units in 155 frames: **4.5 a frame** (stock: 546 in 162).
- **The end of the Musou has one step more** than his own: 194 goes to 1CB (a new slot) and that to 1C4.
- Kicks hit with the foot: type 12 left, 13 right.

### Do the short tonfas reach? [measured with the poses]

The measure of section 11: how far in front of him the hit box comes in the hit window, and what is left to the enemy whom the blow before could just reach.

| | Reach: least, mean | To spare: least, mean |
|---|---|---|
| **The set** | 90, 131 | **57, 111** |
| Stock Sun Ce (spear) | 217, 234 | 12, 104 |
| Stock Gan Ning | | 10, 103 |
| Stock Liu Bei | | 52, 104 |

So an enemy at the edge of one blow is inside the next. The longer steps make up for the shorter weapon. Hit by hit, to spare:

| Hit | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|
| The set | 163 | 98 | 76 | 80 | 214 | 128 | 57 | 94 | 153 | 98 |
| Stock | 92 | 89 | 150 | 66 | 44 | 140 | 12 | 133 | 143 | 172 |

**Not in the numbers: how far a hit pushes the enemy back.** Each hit has the bytes of the stock hit with the same number for what it does to the other, so the push is the same as his own; hits 4, 9 and 11 have clearly less left for it than the spear, though never less than the least of the stock chain. Hits 4 and 11 already step at the limit of 4.8, hit 9 goes 4.0. Look there first if a blow misses in play.

### Checks

- `check.py`: 0 faults. `check_bullets.py`: 16 rows named, 0 faults. The game's model loader takes all four weapons.
- Hands: 33 hits with the right piece, 29 with the left. Four that the measure doubts were looked at: 143 is a thrust with the short end, 167 is the landing, 179 and 17A are records of the game, unchanged.
- `newchars_moves_test`: 914,184 checks; chains of 4, 8 and 11 hits and without end; C2 to C6 at every rank.
- `move_flow_test` with `check_flow.py`: at most 76 degrees from one tick to the next.
- `slot42_test`, all parts, and with `DW6_REAL_SETS`: the 16 damaged sets of section 11, for him too.
- `mythic_weapons_test` with this set alone (219,127 checks) and with all seven sets at once (218,757): 8 other weapon looks still fit into the bank of the camp, the game shows two.
- Pictures of all moves, both grips and the cards were looked at.

### What can look wrong

- The feet slide 1.2 to 4.3 units a frame on average in squares 1-6. The most in the sixth: he draws back 36 units, then lunges.
- After the flying kick he steps back 130 units if no button is pressed; so in the source.
- Up to 76 degrees in one tick at the start of an air attack and at the landing; 57 when triangle comes in the middle of the second blow on the horse.
- Throws: the other officer plays the clip of the stock throw beside these.
- Needs a DLL that knows place 59 for the gold picture of the mythic weapon in the menus.

## 15. Arrows for an officer who has none; Huang Zhong: the bow [offline tests; not played]

`tools/newchars/huangzhong_bow.py`, ini `[Movesets] huangzhong=bow`. Built and tested offline.

### What makes an arrow [high: read in the exe's code, and flown with it]

- **An attack record is enough.** +0x28 and +0x2B name the row of BulletData for hit channels A and B. Bit 23 of the flags must be set, else nothing is made; bit 26 takes power and reaction from the record. +0x29 and +0x2C turn it up, +0x2A and +0x2D to his left (signed degrees; the first version had them the wrong way round, seen in the test). +0x35 = another arrow every so many frames of the window.
- **Where it starts** is the hit type: 5 the piece in the right hand, 4 the left one, 8 and 9 the hands, 16 and 18 around him.
- **The arrow model 0xA2 is loaded for everybody** in battle (list at 0x71F794, every way through FUN_004F02F0). So no set needs a `bullets.bin`; the rows of the game do.
- **How many enemies:** row flag 5 clear = gone at the first; set = byte +0x53 of them, 0 without limit.

| Row | Flies | Enemies | Use |
|---|---|---|---|
| 15 | where he looks, 60 a frame, 2100 units | 1 | squares, as Sun Shang Xiang's |
| 16, 17 | where the arrow points | 1 | |
| 18, 19 | looks / points, 50 a frame, 2000 | 3 | strong shots |
| 31 | points, 40 a frame, with a trail | 3 | only where the pose really aims |
| 21, 23, 27, 25 | bursts into ring 22, 24, 28, 26: radius 150, 105, 105, 350, power 50, 30, 20, 30 | ring | give the record itself power 5 to 10 |
| 64 + 86 | picture of the arrows from above, and the hits: 350 around him, then 250 | all | rain |
| 13, 14 | | | not to be used: the exe compares these numbers |

- The fan of three to six arrows is fixed to motion sets 7 and 40.
- In the game the arrow never leaves the right hand; in Dynasty Warriors 8 the model itself flies off and comes back. `FIXED` in a table keeps it in the hand.
- The hit effect of an arrow is kind 10, its sounds are cue 14 (drawing) and 15 (shot). `Shot(...)` in `moveset.py` writes all this.

### In the DLL

- `weapon.bin` flag 8 (`kWeaponBow`): the model left, arrow 0xA2 right. Flag 16 (`kWeaponPair`): another model right, `weapon2`, `weapon_b2`, `weapon_c2`, `weapon_d2`, with a second box behind the names (192 bytes instead of 168).
- With all eight older sets on, no free model number was left for mythic weapons. Each set now takes numbers for ranks 0 to 2 only; a mythic model gets one while it is shown. [2026-12-26: this ran out with Sun Shang Xiang, Taishi Ci, Dong Zhuo and Ling Tong on as well; see "Numbers of the replaced weapons" below.] All eleven sets for officers of the game (Dong Zhuo's with 3, Xiahou Yuan's pair with 6) need 33 of 36; an added officer (Da Qiao, Meng Huo) has numbers of his own.

**Numbers of the replaced weapons [offline tests; not played].** 43 free numbers can be given out, and thirteen sets of stock officers take 42, so Meng Huo's pair (six) stayed off without a word but in the log. A set that brings all three weapons now frees the numbers of the officer's own ones, because only his three rows name them (`NumbersOf` in `weapon_models.cpp`; checked in both tables, the game's and that of the PS2 weapons). Not used: numbers with joints or a chain (3-8, 39-41, 48-50, 84-86, 117-119), Xiao Qiao's, Yue Ying's and Meng Huo's pillar. Numbers below 54 do not pass `FUN_004ef760`: the game takes entries 0x51C + n and 0x585 + n of the archive at once, so our files are written into those two records. All or nothing: files are registered before a number is given. With every set of 2.0 on (Lu Bu's halberd too, three models for Zhen Ji and six for Zhou Tai) 57 models are in use and 8 numbers are left. `slot42_test` with `DW6_REAL_SETS` asks the game's own `FUN_004ef2c0` for the file behind each number, and checks that no number is in the rows of two groups. **Always give it the staged mods folder**, not the installed one.

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock blade | 91/34 | 66/15 | 121/35 | 44/22 | 19/30 | 117/25 | 100/30 | 104/35 | 146/25 | 50/35 | 104/25 | 154/39 |
| Bow | 53/24 | 53/24 | 53/24 | 229/27 | 53/24 | 76/35 | 213/34 | 70/32 | 328/29 | 53/24 | 92/42 | 140/50 |

| | 154 | 155 | 157 | 159 | 15B | held 15C | dash 15D | 15E |
|---|---|---|---|---|---|---|---|---|
| Stock blade | 186 | 128 | 159 | 109 | 145 | 219 | 322 | 608 |
| Bow | 245 | 131 | 212 | 151 | 110 | 148 | 319 | 594 |

Rank 4 without end: 14C 340/92, 14D 237/80.

Squares 1-6: 3.3 units a frame, stock 2.9, Sun Shang Xiang 0.67. A plain shot takes one step (`SHOT_STEP`, 2.2 a frame); every fourth square is a kick, a leap or a dash that goes far. Triangle alone goes with `far` (section 12).

**A run or leap that goes too far:** `leap = {slot: units up to the cut}` in a table. The source runs 543 units for the kick and 637 for the dash. Taking the same share from every frame made the feet slide 7 units a frame; `stride.shorten` takes the way out of the flight first, where no foot is down, and only the rest from the ground.

Foot that is down, units it slides a frame (mean / most): plain shots 0.9-2.2 / 12 in one frame, kick 143 1.0 / 1.7, leap 146 2.7 / 6.6, dash 148 6.5 / 13.6 (a low dash that skates in the source as well), 14B 4.3, 154 5.4 / 35 (four frames of a quick turn on one foot at the start), 155-15B 0.6-0.8. The standing squares of his stock file have 0.7-2.5, one of them 6.1.

**The leap hits at body height now:** `low` takes 60 % off the height of the leap. The bow passes 107 units ahead at 127-170 height (it was 190), then the left foot kicks 105 ahead at 145-160.

### Power

| | Power | Enemies |
|---|---|---|
| Stock blade, square | 30 | all in reach |
| Sun Shang Xiang, square | 20 | 1 |
| Bow, plain shot 15 | 20 | 1 |
| Bow, strong shot 18 (145, 147) | 20 | 3 |
| Bow, five quick arrows (14A) | 10 each | 1 each |
| Bow, kick and dash | 30 | all in reach |
| C2, C3 | 40, 50 (stock 50) | 3 |
| C4 | 15 each, six arrows | 1 each |
| C5 | 10, then ring 30 | ring of 350 |
| C6 | 30, then 30 | rain, 350 and 250 |
| Without end | dash 35, six arrows 20 each, kick 40 as a ring, arrow 15 + ring 30 | in reach; 3 each; ring of 304; ring of 350 |

**Rank 4 without end (made anew on 2026-12-26).** Until then it was the kick and a plain shot, and from 14D back into 14C the body jumped by 68 degrees a joint on average in every round: 14C comes out of 14B, but it follows 14D as well. `check.py` did not look at that join; now it does. The rule: **14D has to end in the same frame of the same source clip as the attack before 14C.** Both end here in clip 101. One round has four blows: the dash of his Musou (216), six arrows (100), the kick on the run (90), the leap with the arrow that bursts wide (101). Against one enemy in reach of everything: 82 points of power a second, where stock officers have 56 in the middle (three quarters of them 75 or less); chain at rank 2 / 3: 44 / 49. Counted as power of the record times hits, plus the ring of the row; script `A:/dw6_work/bows/py/dps.py`. **Later on 2026-12-26:** the crowd number was only 269 (rule: 705 to 1767), because the arrows hit three enemies at most. The kick of 14D now makes the ring 50 (304 units, power 40) in frame 24, where he lands (looked at in a picture): crowd 742, 73 a second. Not played.

### Checks done

- `check.py`: 2 faults, both in the stock file as well (action 2: 171 degrees there; 190: read at its end instead of its cut). `newchars_moves_test`: 964,214 checks, chains of 4, 8 and 12 hits and without end. `check_bullets.py`: 64 rows named, 0 faults. The check of every clip in `preflight.py`: no fault.
- `move_flow_test` with `check_flow.py`, list of jumps read: the largest left is the jump square in the first frame of the jump (65 degrees, stock sets 70-78). 199 went into 198 with a jump of 118 degrees; its cut is now the pose in which 198 begins.
- `attack_bullets_test` with `-` instead of `bullets.bin`: 64 of 64 arrows are made by the exe's own code.
- `slot42_test` with the real set: taken, bow left, arrow 162 right; 16 damaged variants change nothing. `mythic_weapons_test`, `weapon_kinds_test`, `extra_outfits_test` (0, 1, 2), `transform_test`, `loose_files_test` (normal, set), `installer_test.py`: all passed. The DLL builds without a warning.
- Pictures of the moves, the cards and the gold card were looked at.
- The older sets and added officers come out byte-identical with the changed tools (Dian Wei against a build from master, because master changed his table).

## 16. Meng Huo: the gauntlets [offline tests; not played]

```
python -I tools/newchars/kit.py set menghuo_gauntlets <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/menghuo_gauntlets.py`. Meng Huo is an added officer (41), so his stock moves, body and pictures are read from `guests/menghuo` in the installed mods folder (`HOST_FOLDER`). In `officers.json` such a set names its officer (`on`) and the files it reads there (`reads`).

### Weapons

- DW8 weapon 41: Battle Gloves, Iron Gloves, Badger Gauntlets, Shaman's Gloves (text lines 2605, 2606, 2607, 2609; not used: Royal Gloves). DW8 has a model for each hand: 7291, 7292, 7293, 7295 left, 7296, 7297, 7298, 7300 right. They are a pair as in section 15 (flag 16: `weapon` left, `weapon2` right). The DLL gives out eight more free model numbers for them (178, 179, 184, 185, 187, 188, 190, 191). 177 is no longer given out: it is one of the sixteen models of projectiles that are always loaded (table 0x74D758), and rows 3 and 11 of BulletData.bin use it.
- **Fists.** The gauntlets are hollow and have fingers of their own. Clips 149 (right) and 150 (left) close them; the kit bakes that pose into the model. His own fingers are closed below them, and each gauntlet lies on its hand in every frame (`WORN`). Looked at on the stock and the evolved body, in moves too.
- **Cards**: `CARD_VIEW` in the table turns the drawing and makes it larger, because a gauntlet lies otherwise edge on and is small. The gold picture has place 63.

### Moves

- **Chain** 4, 8 and 12 hits, the lengths of his stock chain. C3, C4 and C6 go on by themselves.
- **Rank 4, without end** [new 2026-12-26, not played]: four different strong blows. 14C is 123 (both fists into the ground) and 142 (a step, then both fists forward, ring 180); 14D is 218 (a leap with a blow, ring 252) and 121 (the turn with the upper cut, ring 425). 14B is clip 121 as well, cut at the same frame, so 14C follows both: 1 degree each. Before, 213 and 214 went to and fro with a jump of 98 degrees in every round. A first draft with a wave for every blow had a crowd number of 2728, so the first blow has none.
- **Five ends:** C6 now has the ring of 425, C5 keeps that of 304. Both had the same one before.
- **Joins** were chosen by measuring the angle between the cut of one source clip and the start of every other: 98 leads into 99 and 129, 120 into 121, 129 into 130.
- **Kept from his stock moves, with gauntlets on:** both throws (17E, 180) and the won clash, because he grips the other officer with bare hands and that officer's clip runs beside them; the poses before the stage and at the victory. `out_of` in the table leads them out of the new blow before.

Way of squares 1 to 6: 823 units in 193 frames, **4.26 a frame** (stock 1046 in 286, 3.66).

| Square | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|
| The set, units a frame | 4.0 | 4.0 | 4.3 | 4.1 | 4.0 | 4.8 | 4.0 | 4.0 | 4.0 |
| Stock | 2.1 | 2.0 | 4.1 | 4.8 | 7.9 | 1.6 | 2.2 | 2.1 | 6.0 |

| Units to the end | 154 | 155 | 157 | 159 | 15B | dash | dash and triangle |
|---|---|---|---|---|---|---|---|
| The set (`far`) | 408 | 299 | 391 | 437 | 350 | 414 | 367 |
| Stock | 349 | 376 | 392 | 574 | -85 | 244 | 494 |

A standing foot slides 1.5 to 1.7 units a frame on average.

### Checks

- **Reach** (measure of section 11): 124 at least, 168 on average; to spare 61 at least, 157 on average.
- `check.py`: 11 lines, all looked at: his own clips that stay on purpose, a foot 2 to 4 units low in the throws, and 190 to 18F, which is as far apart in stock.
- **Buttons** (`newchars_moves_test`, his own row in it): 961,152 checks. `check_bullets.py`: 23 bullets named, none unknown. All eight models load with the game's code. `check_flow.py` ran through.
- **All ten sets on at once** (`mythic_weapons_test`, 353,545 checks; `slot42_test`): the number of free models is enough, and every damaged variant of his set leaves the exe as it was.
- **Found there: both hands of a mythic pair could get one number.** Once every free number has had a look (the player has seen many mythic weapons in the camp), the second hand took away the number of the first, because the game had not loaded it yet. `ShowWeaponLook` is now told which numbers are given in the same call; this also protects the first player's from the second player's.
- **The numbers from 183 to 191 are as good as the others:** in the code that works with weapon models the exe compares with 180 to 182 only (0x502311, Sima Yi) and from 192 on.
- An added officer's own kit with the flags 8 or 16 is refused again: his rows hold one model.
- **The older sets and officers did not change:** 16 motion files are byte for byte those of the tools before.
### What can look wrong

- In the smash (15C, end of the Musou) the fist goes about 20 units into the ground.
- After C2 and C4_END he stays low for a while, as in the source.
- On the evolved body the spikes of the forearm come out behind the gauntlet.
- Rank 4: whether the enemies stay near enough for all four blows; the widest ring has the lowest power (26), because the crowd number would be above Orochi's otherwise; his body goes 16 units back for a moment in 14C, before the step.

## 17. Dong Zhuo: the bombs [offline tests; not played]

```
python -I tools/newchars/kit.py set dongzhuo_bomb <DW8 folder> <extracted/pc> <installed mods folder> <out mods folder>
```

Table: `tools/newchars/dongzhuo_bomb.py`. **It needs the DLL of cbe0233 or newer**: an older one refuses `bullets.bin` because of the model number 0xFE.

### Weapons

- DW8 weapon 35: Clay Bomb, Typhoon Grenade, Heavenly Star, and Demon Bomb as the mythic one (text lines 2575, 2577, 2578, 2579; models 7260, 7262, 7263, 7264). Not used: Shard Bomb. One in each hand (flag 1, style 3). Place **62** for the gold picture.
- In the source a thrown bomb IS the weapon: the piece leaves the hand and comes back. Here the pieces stay in the hands (`FIXED`), and what flies is a bullet that looks like the weapon in his hand.

### How an officer without shots throws

- **Rows of his own** (`bullets.bin`): six kinds of bomb (200 to 204, 209) and five explosions (205 to 208, 210). A bomb falls (flag 2), touches enemies, gates and walls, and names an explosion as its following row (flag 16). The game makes that row on a hit, on the ground and at the end of its life (FUN_004fb0e0) [read; on a hit and at the end of its life also seen with the game's code; the ground is not in the test].
- `bullets.THROWN` starts where he looks, `bullets.FLUNG` along the x axis of the hand: out of a whirl. `moveset.Throw` puts one into an attack, without the sounds of a bow.
- **How it falls** [measured with the game's code, `guest_bullets_test <file>`]: 0.5 units a frame more in every frame. At speed 16: 160 units ahead and 27 down after 10 frames, 320 and 105 after 20.
- **So a throw from over his head must point down.** Level it came down 500 to 580 units away and flew over everybody near him. The angles in the table let the bombs of the squares land 310 to 410 units ahead, 15 to 22 frames later; the bombs start 80 to 130 units ahead of him, and they strike what stands in between.
- **The explosion does not hurt him or his allies**: guest_bullets.md, "Who is hit by what bursts".

### Moves

| | Source clips | What it does |
|---|---|---|
| N1 to N6 | 85 86 87 88 90 92 | a bomb from one hand, then the other; two each in N5 and N6 |
| N7 to N11 | 93 101 102 107+109 88 | throw on the run, fist and bomb into the ground, two at once, both hands over the head, N4 again |
| 151 (rank 4) | 116+117 | a slam as the way into the endless part |
| 14C (rank 4) | 111 112 113, 214 | a whirl with four bombs to all sides, then a throw out of the turn |
| 14D (rank 4) | 210, 116+117 | a leap with the largest bomb, then the slam with the widest ring |
| C2 | 102 | two bombs in one turn |
| C3 | 103 104 106 | three quick ones, then he kicks a large one |
| C4 | 107 108 109 | two from over the head, then a hail of eight small ones on one place |
| C5 | 110 to 114 | a whirl, ten bombs all round |
| C6 | 116 117 | the slam |
| triangle alone | 101, C2, C4, C5, C6; held: the kick of C3 | |
| Musou | 211, 213 again and again, 214 215, 116+117 | he walks on and throws, at the end two large ones and the slam |

- **By the rule for the chain** (above): here four different strong blows, whose explosions reach 132, 208, 300 and 412 units. 151 and 14D end in the same frame of the same clip, so 14C follows both without a jump (1 degree).
- The Musou goes round from frame 16 to frame 16 of clip 213: its end is 33 degrees from its beginning at the hands, so that change lies inside the round.
- `Step(n)` between two parts of a clip (new): the change takes n frames and both feet step. Without it both feet slid up to 31 units a frame between the leap and the slam.
- Chain 4, 8 and 11 hits, as in stock. `plain_links`: his own links begin with a hit of the club (1C3 to 1C5).

### Way forward, units up to the cut / frames

| | N1 | N2 | N3 | N4 | N5 | N6 | N7 to N11 | 151 | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|
| Stock (club) | 40 | 72 | 111 | 60 | 43 | 61 | 117 54 40 99 40 | - | 146/27 | - |
| Bombs | 80 | 66 | 95 | 95 | 105 | 163 | 190 116 136 143 95 | 102/30 | 150/44 | 215/62 |

N1 to N6: 605 units in 186 frames, 3.25 a frame; stock 386 in 168, 2.30. The bombs go farther on purpose: he throws ahead of himself and has to come after them. Triangle alone 24, 24, 85 to 119, 102 and 85. A standing foot slides 0.7 to 1.7 units a frame in the squares, 2.7 in N11 and up to 3.2 on average in the endless part.

### Power

A bomb that strikes somebody has 8 (3 in the hail), its explosion 6, 20, 28 or 32 for all in reach, the slam 38 (16 in the endless part). Stock: 25 to 30 for a square, 40 and 15 for a triangle.

`renbu_audit.py` was changed for this set: **an explosion takes the power of its own row**, not that of the attack record, because `FUN_004fb0e0` makes the following bullet with 0 for the record at +0x80 (`FUN_004fbfd0`, second argument) [read]. Falling bombs end on the ground there, and the join of two ends is looked at in the frame of the throw. All other sets and the stock officers were counted again with it: two numbers are other than in the tables above, both of the triangle alone at rank 4: Da Qiao's staff 81 instead of 79, Zhang Jiao 72 instead of 87.

Its row is in the table "Sets, after the rule". The 115 a second count all four bombs of the whirl on one enemy; with one of them it is about 68. The crowd number was 1799 at first, above Orochi's, so the explosion of the leap went from 30 to 28.

### Checks

- `newchars_moves_test`: every button at all ranks, on foot, on the horse, in the air: 1,208,388 checks, 0 failures.
- `guest_bullets_test`: the bombs fly, fall and burst with the game's own code; `check_bullets.py`: every bullet named by the moves is there; `check.py`: 70 clips stay with the club on purpose (hurt, thrown, dead), and three stances of the host with a lifted foot; `slot42_test` with this set; `mythic_weapons_test`; `weapon_kinds`.
- Pictures of every move, the four weapons and the five cards were looked at.

### What can look wrong

- **How far the bombs fly** against enemies near him and far away, on slopes and at walls.
- **How much the explosions fill the picture**, above all in C5, the endless part and the Musou.
- The endless part counts 115 a second with all four bombs of the whirl on one enemy. That cannot happen: they fly to all sides. With one of them it is about 68.
- He keeps a bomb in his hand while the thrown one flies. In Dynasty Warriors 8 the hand is empty for a moment.

## 18. Xiahou Yuan: the bow and rod [offline tests; not played]

`tools/newchars/xiahouyuan_bowrod.py`, ini `[Movesets] xiahouyuan=bowrod`, gold picture 60. Host file, chain lengths (4, 8, 12, then without end) and stock clips are the same as Huang Zhong's (section 15).

### Two weapons, and one of them is the arrow

- The source holds both all the time: the bow in the left hand, the rod in the right one. No size track hides either of them. `WEAPON_FLAGS = 16`, `SECOND`, `SECOND_BOX`: another model in each hand.
- Four of five pairs: Iron 7129, Spiked 7131, Heavenly 7132, Destruction 7133 (mythic; not used: Steel 7130), each with the rod ten entries further on. 7139-7143 are the rods drawn out (-31 to 168), 7134-7138 the same ones 52 units shorter. The long one is right both for the blows and on the bow.
- **For a strong shot he lays the rod on the bow and shoots it off.** In the source the joint of the rod flies along the line of aim, 150 to 330 units a frame, stays away for 15 to 35 frames and is in the hand again from one frame to the next. That is kept here: the game draws the piece where joint 41 is. `SPEC.thrown`: in the change to the next clip the rod is in the hand at once; else it would fly back through the officer (`moveset.back_in_hand`).
- **Turned shots:** the game applies the height after the turn to the side, so a large turn takes most of the downward angle away: 58 to his left and 41 down fly 65 and 20 (his triangle on horseback).
- The arrow that hits is one of the game's (rows 18, 27, 25 of section 15), from the left hand, in the frame in which the rod leaves, with the same line of aim.
- The cards show the two pieces crosswise (`cards.one` with four files; `mythic_cards.py` finds `weapon_d2` beside `weapon_d`).

### Moves

| Slot | Source clip | What |
|---|---|---|
| 140-145 | 85, 86, 87, 88, 90, 92 | N1-N6 with the rod |
| 146-149 | 208, 209, each in two halves | four whirls of his Musou |
| 14A | 212 | long whirl forward |
| 14B | 107 | turn and shot, bursts (105) |
| 14C | 213 | without end: two whirls, the second with a ring on the ground (row 71, to 252) |
| 14D | 214 + 107 | he breaks through, then the rod is shot off (burst of 350) |
| C2 | 102, 103 | blow up, then a shot after them at 45 degrees |
| C3 | 104 + 105, 106 | a shot, then one that bursts 150 wide, power 50 (row 29) |
| C4 | 107 | turn and shot that goes through three, with a trail of wind (row 31) |
| C5 | 108, 109 | blow to the ground, leap back, shot from the air |
| C6 | 110, 111 | leap back with a shot, then three that burst, one after the other, from the air |
| 154, 155, 157, 159, 15B | 93, 102, 123, 107, 101 | lunge, blow up, two blows, shot, and back with the great shot |
| 15C | 105 + 106 | held: two shots |
| Musou | 212/213, 214, 220 | whirls while the button is held, a last one, the great shot |

Not in the source, so built from other clips: throws (N1, N4, N6; N5, N2, C2), the won clash (216, 217, 216, N6), counters (123).

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock blade | 91/34 | 66/15 | 121/35 | 44/22 | 19/30 | 117/25 | 100/30 | 104/35 | 146/25 | 50/35 | 104/25 | 154/39 | 84/32 | 45/14 |
| Bow and rod | 93/21 | 104/23 | 108/23 | 119/26 | 129/28 | 177/44 | 113/29 | 77/24 | 81/29 | 58/19 | 167/37 | 147/48 | 215/47 | 298/74 |

| | 154 | 155 | 157 | 159 | 15B | held 15C | dash 15D | 15E |
|---|---|---|---|---|---|---|---|---|
| Stock blade | 186 | 128 | 159 | 109 | 145 | 219 | 322 | 608 |
| Bow and rod | 253 | 141 | 275 | 127 | back 206 | 165 | 323 | 582 |

Squares 1-6: 4.4 units a frame (stock 2.9; the older sets 4 to 4.8). The source goes 4.6; `most` cuts single squares there. C2 to C6 go 60 to 140 forward, their leaps 165 to 180 back (`way`: 60 % of the source, 50 % for 15B).

Foot that is down, units it slides a frame (mean): squares 0.7-2.0, the long whirls 14A 4.0, 14C 4.0 (he turns on it), 14D 1.7, triangles 0.8-2.3. Most in one frame: 21, when a whirl puts the foot down.

### Power

Blows as with his blade: squares 30, C2 40, triangles 40 to 50. Shots: 30 to 44 (18, three enemies); those that burst have 10 to 14 themselves, and the ring of the game adds 20 (105 wide) or 30 (350 wide). Squares hit up to 240 units ahead with the point of the rod.

Without end: whirl 40, ring 45, breaking through 45, shot 15 and its ring 30: 87 points a second against one enemy (section 15 says how that is counted), chain at rank 2 / 3: 61 / 60. 14D ends in the frame of clip 107 in which 14B ends; before, the way back into 14C was a jump of 58 degrees.

### Checks done

- `check.py`: 1 fault, in the stock file as well (action 2). `newchars_moves_test`: 830,832 checks; C2, C3, C5 and C6 go on by themselves in 1E4 to 1E7. `check_bullets.py`: 29 rows named, 0 faults; `attack_bullets_test`: 29 of 29 made, start and direction read. The check of every clip in `preflight.py`: no fault, also with the rod thousands of units away.
- `move_flow_test`, list of jumps read: the largest is the jump square in the first frame of the jump (65 degrees, as in the older sets); two are only the rod coming back into the hand.
- `slot42_test` with both new sets on: two different models for each rank (55/59, 56/61, 58/62), 32 damaged variants change nothing. `mythic_weapons_test` with all ten sets on (names, gold pictures, both pieces of the mythic pair) and `installer_test.py`: passed. `slot42_test` once more with all ten sets: all taken, each with its numbers. The DLL builds. With a last change of the tools (`power` as a pair) Huang Zhong's whole set and Da Qiao's staff come out byte-identical.
- Pictures of every attack, the cards and the gold card were looked at.

### Open for both archers

1. Nothing was seen in the game. To look at first: the rod in flight and how it comes back; whether the bow's string and the thin arrow are seen well enough; how strong the rings of 350 are in a crowd; the shots of Huang Zhong at an enemy who stands closer than 50 units.
2. In the source the bow bends and the string is drawn; here both are stiff.
3. The great shot of the source has a picture of its own (a storm around the arrow). Only effects of the game are used.
4. Files of the work: `A:/dw6_work/bows/`: `mv.sh`, `full.sh`, `tests.sh`, `lane2.sh` (all tests one after the other), `cmp.sh` (older sets), `q.sh`, `py/look.py` (pictures), `py/tway.py` (way), `py/slide.py` (feet), `py/fwd.py` (reach).

## 19. Sun Shang Xiang: the wheels [offline tests; not played]

`tools/newchars/sunshangxiang_wheels.py`, ini `[Movesets] sunshangxiang=wheels`, gold picture 64. Her chain lengths (4, 8, 12, then without end) are her own. Off, everything of hers is as before.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7069 | Iron Hoops (2435) |
| Strength | 7071 | Wind & Fire Wheels (2437) |
| Skill | 7072 | Astral Wheels (2438) |
| **Mythic** | 7073 | **Princess Wheels** (2439) |

Not used: 7070, Battle Hoops. One model for both hands. In the source the ring lies along z, so `MODEL_TURN = 90`; the hit box is the ring's diameter from the grip.

**She throws them.** In the source the joints of the weapons fly off and come back, so nothing has to be built: the game draws the wheel where the joint is and sweeps the box from there. A thrown wheel hits where it is seen, once per enemy and window, without a limit of distance. `SPEC.thrown`: a wheel that is still away at a cut is back in the hand at once.

### Things of an archer that had to go

- **Her attack records are those of arrows** (hit effect 10, cues 14 and 15). `RECORDS = '28Sonsaku'` takes the records of Sun Ce for the new attacks: how the enemy falls, pauses, sounds. `FULL.stock_records` names the slots that keep hers (throws, the won clash).
- **Her action records hide the arrow** that is not in her hand: +0x1C to +0x1F and bits 14 and 15 of +0x04 (`FUN_004e3d80`, moveset_tables.md). Without a change a wheel would be gone in many moves. `SPEC.shown` clears it in all actions.
- **The fan [DLL]:** `FUN_0051f9e0` makes three to six bullets out of one in 140-14D, 160, 162 and 185-190 for motion set 7, and `FUN_0051e240` two at rank 4 with the third weapon. Every ring of hers would come six times. While group 7 has a weapon that is not the bow, `weapon_kinds.cpp` puts FF for the 7 at 0x51F9E4 and 0x51E2A9. Bytes are checked first; the 0x28 beside it is left alone. Without that DLL the set works, but the rings in the squares are far too strong.
- **Not known:** whether the computer, playing her, keeps the distance of an archer.

### Moves

| Slot | Source clip | What |
|---|---|---|
| 140-145 | 87, 88, 89, 90, 92, 94 | N1-N6; the sixth throws both |
| 146-148 | 216, 217 in two halves | one wheel out, the other, the first again |
| 149, 14A, 14B | 95, 214, 222 | cut on the run, turns with both, wide low cut |
| 151 | 218 | dash, both thrown: leads into the endless part, and is the end of 14D |
| 14C | 221 | without end: leap, both wheels down in front of her, ring of 252 |
| 14D | 224 + 218 | ring of 304 while the wheels circle her, then the dash of 151 |
| C2 | 104, 105 | cut upwards, then a throw after them; no wave |
| C3 | 106 + 107 | cut, handspring with a kick, both wheels low; no wave, they fly back |
| C4 | 108 | turn, wheel round her, ring of 180 |
| C5 | 109 + 110 | wheel far out, ring of 304 |
| C6 | 111, 223 | both thrown, then a somersault and the widest ring, 475 |
| 154, 155, 157, 159, 15B | 103, 123, 217, 213, 221 | kick, leap, two throws, handsprings back while the wheels fly, leap with ring |
| 15C | 102 | held: ring by rank, 252 / 304 / 304 / 425 |
| Musou | 216, 217 | she runs and throws one after the other while the button is held; then 218, 221, 222 with ring 425 |

Her own kicks 17E, 180 and 1C1 (throws) stay; `check.py` names them as "still the move of the host": wanted. Not in the source, so built: Musou on the horse, clash, throws.

### Way forward, units up to the cut / frames

| 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B | 151 | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 95/20 | 90/23 | 101/26 | 104/26 | 118/28 | 173/45 | 164/39 | 105/22 | 105/22 | 109/23 | 171/43 | 120/30 | 176/41 | 269/57 | 368/79 |

154 80, 155 349, 157 273, 159 in place, 15B 345, 15C 151, dash 289, C2 to C6 173, 303 + 133, 211, 227, 349 + 349. Squares 1-6: 4.1 units a frame. Foot that is down: 0.7 to 3.8 units a frame in the mean; the largest single frame, 31, is in 14D where she gets up into the dash.

### Power

Endless part (counted as in the tables above): 2+2 blows, waves 71 and 50, 136 frames, **74 a second, crowd 1467**, reach 800, join back 0 degrees, no two ends alike. Squares at rank 2 / 3 / 4: 49 / 54 / 56; triangle alone 59 / 76 / 80 / 84; C2 to C6 45 / 65 / 70 / 72 / 52. Her bow: 68 a second, crowd 68.

### Checks done

- `check.py`: her three kicks as named above, and one of them (1C1) puts a foot 0.3 under the ground; nothing else. Joins of the endless part: 0 degrees.
- `newchars_moves_test`: chains 4, 8, 12, then 151 14C; C2, C3 and C6 go on by themselves. The test now begins its extra presses earlier in an attack that is over before frame 30. `check_bullets.py`: 17 rows named, 0 faults.
- `weapon_kinds_test`: `FUN_0051f9e0` run for motion sets 7, 40 and 6 in all the actions and ranks, with the bow and with the wheels, and with damaged bytes. `slot42_test` and `mythic_weapons_test` with this and the other sets on: passed.
- Pictures of every attack, throw, loop and pose, the cards and the gold card were looked at. Nothing was seen in the game.

### What can look wrong

1. A thrown wheel reaches 800 to 900 units and hits everybody on its way: perhaps too strong.
2. She kneels for about 20 frames in 14D while the wheels circle.
3. The rings are those of the game; the source has a storm of petals of its own.

## 20. Taishi Ci: the twin rods [offline tests; not played]

`tools/newchars/taishici_rods.py`, ini `[Movesets] taishici=rods`, gold picture 65. **His rods of DW6 Special (PS2 content) stay the default**, and without that content the trident of the PC game. The author finds those rods good but not much fun, so this set is quick: squares of 21 to 31 frames that lead into one another, and one press for each branch.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7184 | Twin Rods (2515) |
| Strength | 7186 | Tiger & Wolf (2517) |
| Skill | 7187 | Imperial Rods (2518) |
| **Mythic** | 7188 | **Demon Rods** (2519) |

Not used: 7185, Chaos Rods. 7174 to 7183 are the ten models of the weapon before (22, two for each). One model for both hands, along x already, so no `MODEL_TURN`.

### With the DW6 Special content on

He is the first officer with a set who has files of the PS2 as well.

- `moves.bin` and the cards: a set takes the place of a loose file below `mods` too (`loose_files_test`, mode `set`).
- His rows of the weapon models are written over, and so are his weapon names, because the sets come after the PS2 names. [read in the code]
- **Victory camera [DLL]:** the PS2 content gives motion set 23 camera 30, which follows the PS2 pose. With a set he stands where the game's own pose ends, so `ps2content.cpp` (`OwnCameraWithSet`) leaves him the game's own camera. The same holds for the other five PS2 officers. No test program runs this part.

### Moves

His stock file is that of Sun Ce with other powers: same clips, chain (4, 8, 11, then without end) and records.

| Slot | Source clip | What |
|---|---|---|
| 140-145 | 86, 87, 88, 89, 91, 93 | N1-N6; 142, 144, 145 with both rods |
| 146-149 | 211 + 212, 214, each in two halves | his Musou: two thrusts, then the whirl |
| 14A | 220 | lunge with both |
| 151 | 215 | a kick and a turn: leads into the endless part, and is the end of 14D |
| 14C | 216 | without end: a blow out of the turn, then a kick with a ring of 252 |
| 14D | 217 + 215 | leap, both rods down, ring of 304, then the turn of 151 |
| C2 | 103 | both upwards; no wave |
| C3 | 104, 106 + 108, 109 | flurry of three, then a turn that sends a small wave forward (row 128) |
| C4 | 110 | thrust with both, a wave 150 wide and 800 far (row 129) |
| C5 | 111 | two turns, low blow, ring of 304 |
| C6 | 112, 113 + 114 | both upwards, leap after them, rods into the ground, ring of 475 |
| 154, 155, 157, 159, 15B | 102, 129, 214, 220, 219 | lunge, blow down, whirl, low turn with a ring of 180, leap with a ring of 304 |
| 15C | 105 | held: turn, ring by rank |
| Musou | 212 + 214 | the whirl, in the source a loop as well, while the button is held; then 215, 216, 217 with ring 425 |

**On horseback** the squares of the source (99 and 100, the same clip twice) are a slash upwards: here the rod is 198 to 222 above the ground while it hits, and a soldier is 160 high. The trident, whose records the set has, is 110 longer and needs no bit 27. So every square is now the middle of the triangle attack (117, frames 14 to 62): both rods over the head, then down, one on each side of the horse, to 14 and 33 below the ground with bit 27, and up again, where the next one begins. The next blow comes after 25 frames, before it was 27.

215, 216 and 217 lead into one another in the source without a seam, so the endless part has 0 degrees at every join. A blow with both rods takes both hit channels; where a wave comes with it, one rod has the hit. Not in the source, so built: Musou on the horse, throws, the won clash.

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock trident | 71/22 | 78/26 | 90/26 | 109/30 | 95/32 | 105/26 | 80/26 | 86/23 | 79/26 | 155/28 | 136/36 | 58/20 | 62/28 |
| Twin rods | 100/21 | 106/23 | 105/24 | 127/27 | 115/24 | 153/31 | 95/20 | 127/27 | 84/19 | 96/21 | 124/26 | 227/49 | 307/64 |

Squares 1-6: 4.7 units a frame, stock 3.4. 151: 171/38. Dash 495 (stock 489). Foot that is down: 1.0 to 3.6 units a frame in the mean, most in one frame 16, in 141 where he sets the foot down out of the turn.

### Checks done

- `check.py`: 0 faults (`soles`: his boots in the source are higher than those of his body here). `newchars_moves_test`: all passed; C3 and C6 go on by themselves. `check_bullets.py`: 19 rows named, 0 faults; `attack_bullets_test`: 19 of 19 made.
- `slot42_test` and `mythic_weapons_test` with all the sets on, `loose_files_test`, `transform_called_test` with this file and those of sections 18 and 19, `installer_test.py`: passed. The DLL builds.
- Pictures of every attack, throw, loop and pose, the cards and the gold card were looked at. Nothing was seen in the game.

## 21. Ling Tong: the nunchaku [offline tests; not played]

`tools/newchars/lingtong_nunchaku.py`, ini `[Movesets] lingtong=nunchaku`, gold picture 66. **His staff in three pieces (PS2 content) stays the default**, and without that content the halberd of the PC game.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7396 | Wood Nunchaku (2700) |
| Strength | 7398 | Rising Phoenix (2702) |
| Skill | 7399 | Crimson Wave (2703) |
| **Mythic** | 7400 | **Storm Wave** (2704) |

Not used: 7397, Iron Nunchaku.

### A weapon on a chain [high for the source; the game's side is that of Kiyomori's beads]

- **In the source** it is one weapon with joints: 2 the stick in the hand, 3 to 5 the chain, 6 the other stick. It is the only weapon of the source with clips of its own beside those of the body. Which clip of the weapon runs beside which clip of the body: part 4 of the weapon entry, one row of 32 bytes for each, in the order of the actions; word 8 is the clip. In the table: `CHAIN_CLIPS`.
- **Here** the weapon has three joints: the stick that flies is joint 0, the one in the hand 1, the chain 2. So the game's own hit box and the light of a swing are on the stick that flies, and **the DLL needs no change**. The clips of joints 1 and 2 go into the place of the weapon clips, as with Kiyomori's beads (new_characters.md).
- While the moves are made, the weapon is the stick in the hand, and the other one hangs on it by chain and angle, so a change from one move into the next turns the sticks and never makes the chain longer. Only when a clip is written `Host.free_end` turns it round.
- The three rigid parts do not bend; the tassels of ranks 3 and 4 hang still. The game does not blend weapon clips, so the sticks jump into a new move while the body takes 4 to 8 frames.
- **On the cards** the sticks lie open (`weapon.spread`), not folded as in the stance. They leave much of the card free, and there the empty card of the other sets still shows the shadow of everybody's weapon. `cards.bare` fills that band from what is around it. Used for this set only, so that the cards of the others stay as they are.

### Moves

His stock file is that of Guan Ping with other powers: same clips, chain (4, 8, 12, then without end) and records.

| Slot | Source clip | What |
|---|---|---|
| 140-145 | 87, 88, 89, 90, 92, 94 | N1-N6 |
| 146, 147 | 93, 91 | the long ends of N5 and N4: two blows, a leap with a turn |
| 148, 149 | 95 in two halves | his attack out of the run |
| 14A, 14B | 207, 218 | a kick; two blows of his Musou |
| 151 | 219 | a blow and a spin kick: leads into the endless part, and is the end of 14D |
| 14C | 220 + 221 | without end: the sticks whirl around him, then a kick with a ring of 252 |
| 14D | 224 + 219 | high somersault, a blow into the ground with a ring of 304, then the spin kick of 151 |
| C2 | 103, 104 | two blows, then both sticks upwards; no wave |
| C3 | 105 | a blow upwards and a low one that knocks down; no wave |
| C4 | 106, 107 | a kick, then a whirling leap, ring of 180 |
| C5 | 108, 109 | a flying kick, then a wide blow that sends a wave 150 wide and 800 far (row 129) |
| C6 | 110, 111, 112 | a kick, a flurry, a spin kick with a ring of 475 |
| 154, 155, 157, 159, 15B | 101, 114, 208, 107, 222 | two blows, a turn, two kicks, the whirling leap, two flying kicks with a ring of 304 |
| 15C | 115 | held: a turn and a leap, ring by rank |
| Dash, triangle | 223 | a slide, then a high kick with a ring |
| Jump, triangle | 118, 119, 120 | he throws the nunchaku ahead and down, up to 340 in front of him, and catches it again before he lands |
| Musou | 215 | one flying kick after the other on the run, in the source a loop as well, while the button is held; then 218, 219, 220 + 221 with ring 425 |

218 to 221 lead into one another in the source without a seam, so the endless part has 0 degrees at every join. Kicks hit with the foot (hit types 12, 13). C2, C4, C5 and C6 go on by themselves after one press. Not in the source, so built: Musou on the horse, throws, the won clash. Sounds and hits are those of a staff.

New in `moveset.py`: `between` = frames of the changes inside a clip, with a step of each foot (14D: out of the crouch into the turn).

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock halberd | 98/25 | 90/27 | 80/24 | 53/26 | 173/30 | 119/26 | 87/27 | 75/33 | 113/26 | 56/27 | 79/33 | 61/30 | 69/32 | 69/32 |
| Nunchaku | 104/23 | 105/22 | 93/21 | 119/25 | 87/22 | 152/31 | 154/39 | 172/36 | 172/36 | 121/30 | 120/30 | 185/39 | 259/65 | 405/85 |

Squares 1-6: 4.6 units a frame, stock 3.9. 151: 233/49.

**Reach.** The stick that flies ends 85 from the hand. In front of him the blows reach 95 to 210, 164 in the mean (tonfas 131, twin rods 191). To spare for the enemy whom the blow before could just reach: 158 in the mean, and nothing in one place, the second blow, which comes from below.

### Checks done

- `check.py`: one fault, a toe 0.5 lower than allowed while he crouches for a jump (16). `newchars_moves_test`: 903,318 checks. `check_bullets.py`: 17 rows named, 0 faults; `move_flow_test`, `check_flow.py`, `attack_bullets_test`: nothing wrong.
- `slot42_test` and `mythic_weapons_test` with this and the other sets on: passed; so did `loose_files_test`, `transform_called_test` and `installer_test.py`. The DLL builds. The moves of six other sets, built again, have the same bytes as before.
- Pictures of every attack, throw, loop and pose, the cards and the gold card were looked at. Nothing was seen in the game.

### What can look wrong

1. The sticks jump at the beginning of a move (see above).
2. The nunchaku goes into the ground for some frames if he throws it down from a low jump.
3. N6: he turns forward so fast that his foot goes over the ground, 43 units in one frame, as in the source (there it is more).

## 22. Zhen Ji: the flute [offline tests; not played]

`tools/newchars/zhenji_flute.py`, ini `[Movesets] zhenji=flute`, gold picture 67. **Her whip and her moves of DW6 stay the default.** Needs three weapon model numbers.

### Weapons

| Rank | Model | Name (DW8 text line) |
|---|---|---|
| Standard | 7275 | Iron Flute (2590) |
| Strength | 7277 | Spirit Song (2592) |
| Skill | 7278 | Crimson Flute (2593) |
| **Mythic** | 7279 | **Pearl Flute** (2594) |

Not used: 7276, Battle Flute. The flute is 100 long, 80 of it in front of the hand. On the cards it leaves the shadow of other weapons free as the nunchaku does, so the table says `SHORT_WEAPON` and gets the clean ground of section 21.

### The second officer with a weapon group of her own in the exe

Group 38 is one of the five of section 10. As with Dian Wei: `stiff` and `no_joints`, the exe asks `weapon_kinds.cpp`, nothing new in the DLL. Her records call second hits of the whip behind squares 9 to 11 and in the Musou (1CA-1CF), and hits with which the chain begins again (1C0-1C4). All of them are cleared, and the links back to the first square are plain ones.

### Moves

**In the source most of her attacks are music:** the hit lasts about 30 frames, everywhere around her, and there is no blow in the clip. DW6 has no such hit. Here each of them is a ring at her hips (stock rows) or a wave that flies, and beside it a hit of the flute for whoever stands close.

| Slot | Source clip | What |
|---|---|---|
| 140-143 | 87, 88, 89, 90 | N1-N4: two blows, a kick with the left foot, one with the right |
| 144, 145 | 92, 94 | N5, N6: she plays, ring of 180 |
| 146, 147 | 91, 95 | the long end of N4, two flying kicks; the blow of her run, ring of 252 |
| 148 | 216 | a turn and a blow, from the end of her Musou |
| 149, 14A | 219 in two parts | a blow; a kick and a blow |
| 14B | 117 | she bends forward and plays as loud as she can, ring of 304 |
| 151 | 213 | a leap with a spin, ring of 252: leads into the endless part, and is the end of 14D |
| 14C | 214 + 215 | without end: four kicks without a pause, one more, a leap with a last one, ring of 252 where she lands |
| 14D | 119 + 213 | she walks on and plays, ring of 304, then the leap of 151 |
| C2 | 103, 217 | she plays, then the flute leaves her hand and flies around her |
| C3 | 104 | a blow into the ground, ring of 252, then a handstand backwards |
| C4 | 105, 218 | a wave that flies (row 129), then two blows, the second from high above |
| C5 | 106 | she slides forward on her knees and plays, ring of 304 |
| C6 | 107, 108 | she turns and plays, then lifts the flute, ring of 475 |
| 154, 155, 157, 159, 15B | 102, 108, 214 + 215, 119, 107 | she plays; a blow upwards; five kicks; the walk with a wave that flies; the turn with a ring of 425 |
| 15C | 200 | held: she lifts the flute high over her head, ring by rank |
| Horse, triangle | 109 | she plays, rings of 252 and 304; the flute itself stays 215 above the ground |
| Dash, triangle | 106 | the slide on her knees |
| Jump, triangle | 110, 111, 112 | she plays in the air and comes down with a turn and a ring |
| Musou | 211 | she walks on and blows kisses, in the source a loop as well, while the button is held; then 212 + 213, 214, 215 + 216 with ring 425 |

213 to 215 lead into one another in the source without a seam (1 and 8 degrees), 92 into 94 as well (1), and 105 into 218 nearly (15). Not in the source, so built: Musou on the horse, throws, and the won clash, which has four clips for her (192, 1C7-1C9): the kicks of the Musou, each blow in the frames of her stock records.

**Sounds and hits** are those of a staff: cues 5 (her whip) and 1 become 0, kinds 13, 14, 8 and 2 become 6 and 7. The waves have the sound of a wave, and since 2026-12-26 the flute can be heard with them.

### The notes of the flute [made from the real files, loaded and looked up with the game's own code offline; nobody has heard them in the game]

**In the source:** part 9 of a weapon's move entry names the sounds of each action (16 bytes, u16 cue at +6, then the frames). Cues 0 to 110 are the slots of the bank in entry 15176. **Cues 71, 72 and 73 are played by the flute alone** (weapon 38 and its Musou 115): three notes of 1.1 to 1.4 s, nearly pure tones. That is all: one note for each time she plays, and **no longer melody, not even in the Musou**. Her blows and kicks have the swings of everybody, the kisses of the long Musou nothing. Bank 15185, full of single notes, belongs to other weapons.

**`sounds.bin`** beside `moves.bin` (`tools/newchars/move_sounds.py`, made on the player's PC by `kit.py set` out of his Dynasty Warriors 8): "DW6SOUND", version, then one bank of DW6 with the three notes at places 0, 1 and 14, 24 kHz, 174 KB. Loudness: the loudest tenth of a second is 7000 for each; the 77 attack sounds of the game (bank 3) have 5700 in the middle and 9400 near the top, and the game takes 0 to 3 dB off by chance, as from every hit of its kind. The notes begin and end at zero, with a fade of 30 ms.

**When:** `NOTES` in the table, in the frames of the source divided by `OWN_SPEED`. They stand in the action records as cues 0x102, 0x103 and 0x104. A record has four cues; in 14D, 180, 184 and 19A one of two swings makes room, never the sound of a wave.

| Slot | Note at frame | Slot | Note at frame |
|---|---|---|---|
| 144, 145 (N5, N6) | 1st at 17; 2nd at 15 | 15E, 161 (dash, triangle) | 2nd at 15 |
| 148, 14B, 151 | 3rd at 1; 3rd at 1; 2nd at 4 | 165 (jump, triangle) | 3rd at 15 |
| 14D (without end) | 3rd at 6, 2nd at 45 | 180 (throw) | 2nd at 24 and 83 |
| C2, C4, C5 | 2nd at 23, 23, 21 | 184, 19A (horse, triangle) | 2nd at 38 |
| C6 and its end | 2nd at 23, 26 | 194 (end of the Musou) | 2nd at 31 |
| 154, 159, 15B | 1st at 21; 3rd at 9; 2nd at 23 | 1C6 (last part) | 3rd at 74 |

**In the DLL** (`slot42_voice.cpp`, `InstallSetSounds`): the cue table that Meng Huo's hits made longer has three more, sounds 1285, 1286 and 1299 of group 51. He uses places 2 to 11 of that group. Its bank, 64, is never loaded by the game; it now comes from `sounds.bin`, right after the general sounds of a battle (`battle_sound.cpp`), and goes at the end of the battle. It takes one of the six free places for the banks of added officers. **One set at a time** can have sounds; a second one gets a line in the log.

**Without the file** the set is as before: its cues are silent, and as `set.ini` says `sounds=1` the log has one line. An older DLL does not know the cues and ignores them. **When an attack is broken off** the note rings out, 1.4 s at most; it does not repeat, so it cannot hang. On the screens of victory and defeat the game fades its sounds out in half a second (`FUN_0059d350`), but none of the voice groups, so a note rings out there too, as a shout does. What the pause menu does with a sound that is playing was not followed in the code.

**Proven by** `battle_sound_test` with the real files (693 battles with every added officer, 63 without one: the bank is loaded, read errors are tried again, each cue leads to its place in the bank, the memory is as before afterwards) and `slot42_test` (all other cues and sounds as before).

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock whip | 71/24 | 79/24 | 115/28 | 115/28 | 46/28 | 114/24 | 61/24 | 42/24 | 51/24 | 41/19 | 108/24 | 62/26 | 67/24 | 52/24 |
| Flute | 94/22 | 96/22 | 76/22 | 84/24 | 92/27 | 119/34 | 136/31 | 149/34 | 130/48 | 84/24 | 80/36 | 140/40 | 360/96 | 381/87 |

`stride` 3.5, not 4 as in the sets of the men: her own chain has 3.0 units a frame, and at 4 her feet slid in the turns. 148 and 14A turn on the spot and have a way of their own (130 and 80). 151: 196/45.

**Reach.** Blows and kicks reach 44 to 155 in front of her, 101 in the mean (nunchaku 164, tonfas 131). The whip was not measured. The rings make up for it from square 5 on. To spare for the enemy whom the blow before could just reach: at least 13, 131 in the mean.

She wears high heels, so the toe joint is 7.7 high when she stands. Tools that look for a foot on the ground below 6 find none.

### Does she jump from place to place in the Musou? [measured offline, 2026-12-26]

The author: "she teleports a bit on the Musou, but it's cool". Looked for: a way that starts anew, a cut without a transition, a jump inside a clip. **None is there, so nothing was changed.**

- **The way goes on at every change.** 185 to 191 begin at 0 like those of the game. 194 ends 418.5 in front, 1C5 begins at 418.5; 1C5 ends at 565.2, 1C6 begins there. The height of the hips differs by 1 at most. (The stock whip does the same: 638.0 and 638.0.)
- **The poses fit:** 0 to 5 degrees in the joints from 1A4 through 185 to 191, 194, 1C5, 1C6 and back into the stance.
- **What one sees is speed.** From letting go to the end she goes 817 units (stock 723), up to 13 a frame in the leap of 194 (stock 15). And in the kicks (214, 215) a foot goes through 100 to 118 units in one sixtieth of a second, four times. In the file of Dynasty Warriors 8 it is 97 to 114, so the snap is from there; our `OWN_SPEED` of 1.3 and 1.35 for these clips adds the rest. At 1.0 the end of the Musou would take a third longer.

### Checks done

- `check.py`: 0 faults. `newchars_moves_test`: 945,866 checks. `check_bullets.py`: 55 rows named, 0 faults; `move_flow_test`, `check_flow.py`, `attack_bullets_test`: nothing wrong.
- `slot42_test` with this set alone (takes three numbers) and with six others, `mythic_weapons_test` with all fifteen in the ini: passed; there Meng Huo's gauntlets stayed off, because the free model numbers ran out. So did `transform_called_test`, `loose_files_test` in its six modes, `extra_outfits_test`, `transform_test`, `installer_test`.
- Pictures of every attack, throw, loop and pose, the cards and the gold card were looked at. Nothing was seen in the game.

### What can look wrong

1. The first four squares have no wave and a short weapon: against a crowd they may feel weak beside her whip.
2. C2: while the flute flies (54 frames), she has nothing in her hand, and the hit is where the flute is.
3. The walk of 14D and 159 lifts the feet only a little, as in the source: in 14D the lower foot goes 8 to 12 units a frame over the ground while she takes a step.

## 23. Zhou Tai: the curved sword [offline tests; not played]

`tools/newchars/zhoutai_curvedsword.py`, ini `[Movesets] zhoutai=curvedsword`, gold picture 68. **His sword and his moves of DW6 stay the default.** Needs six weapon model numbers, two for each rank, and frees his own three.

### Weapons

DW8 weapon 26 is called "Curved Sword" (text line 6426), its names are lines 2530-2534.

| Rank | Scabbard (left hand) | Sword (right hand) | Name (DW8 text line) |
|---|---|---|---|
| Standard | 7205 | 7210 | Claw Blade (2530) |
| Strength | 7207 | 7212 | Dawn (2532) |
| Skill | 7208 | 7213 | Twilight Blade (2533) |
| **Mythic** | 7209 | 7214 | **Void** (2534) |

Not used: 7206 and 7211, Swift Blade. 7200-7204 are the same swords in their scabbards as one model.

**The hit box is a corner and a size**, not two corners, and the game sweeps its diagonal. So the box of a curved blade is thin and lies along its middle: here from -24 to 168. The boxes of both archers (sections 15 and 18) were written as two corners until 2026-12-26: Xiahou Yuan's rod hit only to 137 of its 168, and both bows only with one half.

### A sword that goes in and out of its scabbard [new here; high for the source]

- The source has three models and shows either the sword in its scabbard or the two others. Which one: part 4 of the weapon's entry, rows of 32 bytes (first frame, what, last frame), named for each action by the third list of part 0. Word 1 = 0x1700 means that the sword is out. `dw8_moves.drawn` reads it.
- DW6 always draws both pieces, so nothing is hidden here: while the source shows the one model, the sword lies inside the scabbard. `SCABBARD` in the table is its place there, 180 degrees around z and 34 along. The empty scabbard is hollow and the sword fits.
- `retarget.SHEATHED` is a number that goes with each pose, 1 = put away. It is blended with the pose, and the sword stays in the hand until 60 % of the change, then goes in quickly; else it would float between the two. `Host.in_scabbard` puts it there last, when the clip is written, so it follows the scabbard whatever the hands do.
- In the stock clips that stay (hurt, thrown, gets up) the sword is put away as in the stance.
- Read back from the built file, 9,538 frames: 6,025 with the sword in the scabbard, within 2.5 units and 2.5 degrees; in the others it is in the hand or on its way for 2 to 7 frames (longer in a few pauses, 15E and 17F). Half way between two frames it is at most 13 units off.

### Moves

| Slot | Source clip | What |
|---|---|---|
| 140-145 | 87, 88, 89, 90, 92, 94 | N1-N6 |
| 146, 147, 148 | 216, 217, 218 | the end of his C3: he draws with two cuts, two more, then puts it away and draws upwards |
| 149, 14A | 91, 93 | the long ends of N4 and N5 |
| 14B | 213 | he breaks through, and puts the sword away |
| 14C | 212 | without end: a cut out of the scabbard, one round him with a ring of 252 |
| 14D | 214 + 213 | a low cut, a dash with a round one, ring of 304; ends in the same frame of 213 as 14B |
| C2 | 105, 106 | up with the scabbard, then a cut that draws, ring of 180 |
| C3 | 107 + 108, 216, 217, 218 | two blows with the scabbard, four cuts, the last upwards, ring of 312 |
| C4 | 109, 219 | dash with a cut, then one from above with a wave that flies (row 129) |
| C5 | 110 | dash with a cut upwards, ring of 304 |
| C6 | 111, 112 + 113 | a long dash, a slow cut, and when the sword goes back in, a ring of 425 |
| 154, 155, 157, 159, 15B | 103, 105, 216, 109, 104 | lunge, scabbard, two cuts, dash; then he puts the sword away and everybody around falls, ring of 304 |
| 15C | 215 | held: one wide cut, ring by rank |
| Dash, square / triangle | 95 / 103 + 98 + 99 | the scabbard / two lunges |
| Jump, square / triangle | 202 + 203 / 116-118 | two cuts out of his Musou in the air / the sword goes into the ground, ring of 252 |
| Musou | 212 | he draws and cuts twice in each round while the button is held; then 213, 214, 215 with a ring of 425 |
| Horse | 101, 102; 114 + 115 | low cuts to the right and to the left; the scabbard, then a cut |

Not in the source, so built from the squares: throws, the won clash and the Musou on the horse, each blow in the frames of his stock records. Clips 207-210 (the second Musou) are not used: he throws the sword away.

### Dashes have a limit for each frame

His dashes go 200 to 500 units in 9 to 13 frames in the source, 25 to 61 a frame. The author has called that jumping from place to place (Meng Huo). **Stock officers have at most 27 (Zhou Tai) to 40 (Lu Bu) on foot.** `SPEC.fastest`, here 24, gives what is more to the frames beside it (`moveset.spread`); `way` makes the longest ones shorter as well.

| Most units in 1 / in 6 frames | Squares | C2-C6 | Triangle alone | Dash | Musou |
|---|---|---|---|---|---|
| Zhou Tai, stock | 18 / 68 | - | 22 / 93 | 27 / 142 | 18 / 68 |
| **Curved sword** | 24 / 130 | 24 / 144 | 24 / 144 | 24 / 135 | 24 / 144 |
| Dian Wei, axe | 37 / 171 | 75 / 341 | 78 / 358 | 71 / 413 | 24 / 106 |
| Sun Ce, tonfas | 37 / 141 | 28 / 146 | 38 / 148 | 48 / 257 | 26 / 143 |
| Dong Zhuo, bombs | 26 / 109 | 9 / 42 | 10 / 42 | 36 / 157 | 7 / 41 |
| Meng Huo, gauntlets | 27 / 140 | 21 / 101 | 17 / 98 | 17 / 76 | 12 / 70 |

So the gauntlets are **below** the sets that the author likes in every group but one: what he saw there is not the way of the hips.

### Way forward, units up to the cut / frames

| | 140 | 141 | 142 | 143 | 144 | 145 | 146 | 147 | 148 | 149 | 14A | 14B | 14C | 14D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Stock sword | 89/34 | 71/15 | 124/35 | 40/22 | 19/30 | 119/25 | 85/30 | 93/35 | 151/25 | 49/35 | 110/25 | 154/39 | 84/32 | 28/14 |
| Curved sword | 108/24 | 139/29 | 151/31 | 150/32 | 171/35 | 182/38 | 147/37 | 72/19 | 159/40 | 149/32 | 182/38 | 216/45 | 220/46 | 300/75 |

A foot on the ground moves 3.5 units a frame on average (stock 2.3; axe 3.7, tonfas 3.8, podao 2.7).

### On horseback

Measured with the hips at 206, lowest point of the blade in the hit window, and the ground in front that it covers at the height of a man:

| | 181 | 182 | 183 | 184 |
|---|---|---|---|---|
| Stock sword: lowest / front | 50 / 100 | 61 / 300 | 52 / 250 | 19 / 225 |
| Curved sword | 44 / 275 | 63 / 275 | 37 / 300 | 47 / 325 (scabbard first: 118 / 150) |

### Checks done

- `check.py`: 2 faults that are not of this set (the turn of slot 2, as with the bow and rod; slot 36, where the foot is as low in the stock clip). `newchars_moves_test`: 906,166 checks. `renbu_audit.py set`: exit 0. `check_bullets.py`: 18 rows named, 0 faults.
- With all seventeen sets on: `slot42_test` (`DW6_REAL_SETS`: all taken, 57 models, 8 numbers left), `mythic_weapons_test` and the memory of a battle (at least 41 MB left). `installer_test`, `release_test`.
- The bow and rod built again with the changed library: the same bytes as before.
- Pictures of every attack, of the weapons in his hands, the cards and the gold card were looked at. Nothing was seen in the game.

### What can look wrong

1. How the sword goes into the scabbard at game speed: 2 to 7 frames, and in the stance the right hand lies about 10 units beside the handle. In many clips that stay (hurt, thrown) it does not hold it at all.
2. The blows with the scabbard have the sound and the hit effect of a blade.
3. The dashes begin a few frames earlier than in the source, while he still stands low: his feet may slide there.
