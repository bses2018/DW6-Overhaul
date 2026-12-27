# New characters: Jiang Wei, Da Qiao and the others of Strikeforce 2

State 2026-12-25. Two complete sets of files are built. The author has played both the first version (host's stance, jump, horse and Musou; DW8 look as outfit 1) and the one described here; what came out of the second test is in section 10. Section 11: Da Qiao a second time, with the staff and the moves of DW8. Section 12: Sun Wukong. What was checked, and how, is in section 7.

Marks: **[high]** = read in the files, or measured. **[med]** = inferred from several facts. **[low]** = a guess.

Words: **WOZ** = Musou Orochi Z (PC). **WO3U** = Warriors Orochi 3 Ultimate Definitive Edition (Steam). **DW8** = Dynasty Warriors 8 Xtreme Legends Complete Edition (Steam). **Host** = the DW6 officer who lends the skeleton and all moves that are not replaced. **N1-N9** = square hits. **C1-C6** = the triangle attack after 0-5 square hits. **Cut** = the frame at which the next attack may take over. **Join** = how far the joints turn from one attack to the next at the cut. **Row** = a number in the game's table of waves and projectiles.

## 1. The seven characters

| Character | Body from | Moves from | Weapon from | Voice from | The player must own | Missing | Work left |
|---|---|---|---|---|---|---|---|
| **Jiang Wei** | DW8 (six looks) | WOZ, all moves | WO3U, 4 spears | WO3U shouts; DW8 lines (not listened to) | WOZ, WO3U, DW8 | voice | **files built** |
| **Da Qiao** | DW8 (six looks) | WOZ, all moves | WO3U, the 4 pairs of fans of Xiao Qiao | as above | WOZ, WO3U, DW8 | voice | **files built** |
| **Fu Xi** | WO3U 8053-8055, 14,213 triangles | WO3U, 9 hits, C1-C6, loop N2-N6 | WO3U 10603-10606, great sword | WO3U shouts, Japanese | WO3U | body with his own loose cloth; all of the slot | M-L |
| **Nuwa** | WO3U 8056-8058, 15,087 | WO3U, 9 hits, C1-C6, loop N2-N6 | WO3U 10607-10610, rapier | as Fu Xi | WO3U | as Fu Xi | M-L |
| **Sanzang** | WO3U 8071-8072, 13,417 | WO3U, 9 hits, C1-C6, loop N2-N6 | WO3U 10635-10638, sleeves | as Fu Xi | WO3U | as Fu Xi, and sleeves that bend | L |
| **Sun Wukong** | WO3U 8050-8052, 13,290 | WO3U, 14 hits, C1-C4 and two late ones, loop N2-N10 | WO3U 10599-10602, staff | as Fu Xi | WO3U | as Fu Xi; most waves of all (18) | L |
| **Cai Wenji** | DW8 (12,290; second look 11,740 with recolour) | WO3U, **6 hits**, attacks after hits 1-5 | WO3U 10319-10322, harp | WO3U shouts; DW8 lines | WO3U, DW8 | a loop has to be built; harp notes are waves | L |

The mystics stay complete with WO3U alone. **Order: Jiang Wei, Da Qiao, Fu Xi, Nuwa, Cai Wenji, Sanzang, Sun Wukong.**

**WOZ is the weak point of the first two.** As far as known it is no longer sold. Without it the converter cannot write their moves. The way out is their WO3U set with 6 hits: it converts with the same code (`retarget.Source.wo3u`), its joins are clean (Jiang Wei 0.5-14°, Da Qiao 0.5° at most), but it has no loop, so rank 3 and 4 would need a built one. [high for the data, low for the shop]

Seen on the way, for later: **Da Ji** n 110 (body 8044-8046, 16,410 triangles), **Kiyomori** n 116 (8062-8064, 15,313; his own hit N5 loops), **Orochi X** n 118 (8068-8069, 14,661). All complete in WO3U.

## 2. Command

```
python -I tools/newchars/kit.py make jiangwei <WOZ folder> <WO3U folder> <DW8 folder> <extracted/pc> <out mods folder>
python -I tools/newchars/kit.py moves daqiao <WOZ folder> <extracted/pc> <out file>
python -I tools/newchars/check.py <moves.bin> <stock .bin of the host> <stock body of the host> [-50 250 | pair]
```

Da Qiao with the staff of DW8 (section 11), first only the files in which she differs, then the whole folder:

```
python -I tools/newchars/kit.py fight daqiao_staff <DW8 folder> <extracted/pc> <mods folder with her kit> <out mods folder>
python -I tools/newchars/kit.py make daqiao_staff - - <DW8 folder> <extracted/pc> <out mods folder>
python -I tools/newchars/check.py <moves.bin> <stock .bin of the host> <stock body of the host> -60 60
```

About five minutes per character. Two runs give the same bytes. More commands (`kit.py` without arguments prints them): `outfits` only the looks, `bullets` only the waves, also with the second choice of their pictures, `pictures` (section 8), `hands` for `tests/attack_bullets_test.cpp`. The names are those of `tools/wo3u/orochi_kit.py`, in `guests/<character>/`:

| File | Jiang Wei | Da Qiao |
|---|---|---|
| `body.g1m`, `costume_a.g1t`, `costume_b.g1t` = outfits 1 and 2 | DW7 look in its two colours: WO3U 7926, pages 8376 and 8377 (DW8 base:846, 847) | DW7 look: WO3U 7923, pages 8372 and 8373 (842, 843) |
| `outfits/<look>/body.g1m`, `texture.g1t` = outfits 3-7 | dw3, dw4, dw5, dw6 from WO3U (DW8 packs 957-960), dw8 (base:844) | the same (941-944), dw8 (841) |
| `moves.bin`, `preview.bin2`, `skill.bin` | 8.9 MB; the other two are Zhao Yun's | 7.9 MB; the other two are Xiao Qiao's |
| `bullets.bin` | 10 rows | 12 rows |
| `weapon`, `_b`, `_c`, `_d` (`.g1m`, `.g1t`) | WO3U 10327-10330 | WO3U 10307-10310 |

**Looks.**

- **Outfits 1 and 2 are the DW7 look since 2026-12-26** (the author: they are to wear what they wear in Strikeforce 2, because that is what the transformation belongs to). Compared by eye: the normal costume of both on the disc of Strikeforce 2 (bodies 2306 and 2150, for comparison only) is the DW7 costume, and the evolved outfit repeats its parts (Jiang Wei's green sash and feathers, Da Qiao's golden flower and cap). The DW6 look, which was outfit 1, is outfit 6 now, where the DW7 look was. The transformation starts from outfits 1 and 2 only, so for these two it starts from this look and its second colour and from no other. All pictures of both (select, loading, after a battle, faces) show the DW7 look already. What becomes of an old choice: more_outfits.md 16.6.
- **The DW6 pack of DW8 has one costume and one colour per officer.** The first version had DW8's own look as outfits 1 and 2. For Da Qiao those two were the same file. For Jiang Wei the DW8 look (outfit 1) and the DW7 look (outfit 6) are very alike: same face, same hair, green and white.
- **The labels are right.** DW8's own texts name the entries in this order: regular costume 1, 2, then DW7 costume 1, 2. Jiang Wei 844, 845 regular, 846, 847 DW7; Da Qiao 841 regular, 842, 843 DW7. [med]
- **A pack that the player lacks** is left out and named. The DW7 and the DW8 look are in the game itself, so outfits 1, 2 and 7 are always there.
- **Moving cloth and hair** as in `import_dw8_outfits.md` 18. `cloth_seams.py` runs over every look; the widest seam at rest is 0.4 units (Da Qiao DW5), all others 0.13 or less.
- **The hand on the spear.** WOZ leaves the fingers straight. With one weapon the fingers of a hand that holds the shaft take the closed pose of the host.

| Tool | What |
|---|---|
| `retarget.py` | puts a pose of WOZ or WO3U on the skeleton of a DW6 officer |
| `moveset.py` | builds clips, links and records from the tables of a character |
| `jiangwei.py`, `daqiao.py`, `daqiao_staff.py` | the tables: this is where to tune |
| `cards.py` | weapon cards, drawn from the models |
| `weapon.py`, `kit.py`, `check.py` | weapons, the whole folder, the checks |

## 3. Hosts

| | Jiang Wei | Da Qiao |
|---|---|---|
| Host | **Zhao Yun** (officer 10, set `10Chouun`) | **Xiao Qiao** (officer 39, set `47General_Fan`, body `N39_Shoukyou`) |
| Why | one spear in the right hand; his stance is the nearest of all (28° on average); a full set of his own | a fan in each hand, which is what the moves need; same height; complete set |
| Joints of the new body to those of the host | within 4 units | within 5 units |
| Still the host's | falling and getting up, the roll, climbing, partner clips 7E-80, mounting (led into the own poses) | the same, and the flip after a throw into the air (196, 197): WOZ has none for her |

**Conversion of the moves:** hands at most 5.5 units, feet 4.8 and head 3.6 units off the source; the weapon points exactly as in the source. [high]

## 4. The moves

Both use the same slots.

| Buttons | Slots | Source |
|---|---|---|
| square, rank 1 | 140-143, link 14E | N1-N4 |
| square, rank 2 | + 144, 145, link 14F | N5, N6 |
| square, rank 3 | + 146, 147, 148, link 150 | N4 and N5 again, N9 |
| square, rank 4 | ... 147, 151, then 14C, 14D without end | N6, then N4 + N5 in one clip, N6 |
| triangle after hit 1 | 1DF | C2 |
| after hit 2 | 1E0, then more presses 1E1 (rank 2), 1E2 (rank 3); 1E3 comes by itself | C3, a flurry with its end |
| after hit 3 / 4 / 5 | 1E4 / 1E5 / 1E6 | C4 / C5 / C6 |
| triangle alone | 154, then 155-15B: 2, 3, 4, 5 attacks by rank | Jiang Wei: C6 in two parts, C5, C4, C1. Da Qiao: C2, end of C3, C5, C4, C1 |
| triangle held | 15C, 1A6, 1A7, 1A8 by rank | C1 |

**Everything else** (`fullset.py`; numbers in brackets are clips of WOZ, the same in both characters unless two are given):

| Move | Slots | Source |
|---|---|---|
| Stance, starts, runs, guard, walks | 0-15, 37 | 0-10. Steps are made longer or shorter so that the feet do not slide at the speed of DW6 |
| Jump, fall, landing | 16-1A | 11-15 |
| Square in the air | 162-164 | 145, 146, 147 |
| Triangle in the air | 165-167 | Jiang Wei 162, 168, 169, 170 (three thrusts, each with a wave, then one swing), landing 164. Da Qiao 163 (she throws the fans), falls in 146, lands with 147 |
| Dash attack; run attack | 15D; 15E, 161 | 144; 173 / 140 |
| Clash: held, won, thrown back | 1A0; 1A1, 192 and on; 7C | 38, 39, 40 and hits of the chain |
| Guard counters, grapples | 17A-180, 1C0-1C5 | hits of the chain, on the way of the stock clip |
| Hurt, dizzy, blocked hit | 68-73, 76, 16C-174 | 19-24, 25, 16 |
| Long Musou | 1A4, 185-191 | own stance; 148, 149, then 150 in a ring while the button is held |
| Strike at the end of the Musou | 194, 1C8-1CE / 194, 1CA | goes on in 150, last blow 152 / 152, 153 |
| Horse: stance, squares, triangle, Musou | 44, 181-184, 198-19A | 28, 154-162 |

**How the game plays them.** `tests/move_flow_test.cpp` lets the game's own code choose the action, clip and frame of each tick, and `tools/moveset/check_flow.py` makes the poses. It showed what the numbers of the single clips could not:

- **Squares on a horse** go 181, 182, 183, 182, 183 ... and not in a ring of three. The source has two swings in turn, so 183 is the first swing again. Before, 183 ended with a piece of the second one, and 182 began it anew: a jump of 131° (Jiang Wei) and 142° (Da Qiao) in each round.
- **The Musou** is always 1A4, 185 ..., and at the end, from the cut, 194 and what follows. 194 is not a start of its own. Before, it began in the stance once more: a jump of 161°.
- **A jump attack** lasts about 48 frames from the button to the ground, because the game moves the officer up and then down. 165 plays once. The fall 166 of the host has a blend of 36 or 50 frames, so a clip there is hardly seen: the officer looked frozen. Now 165 has 37 frames, 166 follows without a blend and ends in the normal fall. From a jump the third thrust is the last one that is seen; from a ledge all is.
- **The landing** had a swing that the source does not have. It is the landing of the source now, without a hit.
- **The height of the hips** in the air comes from the source with up to 100 units more or less, because that game moves the officer in the clip. In DW6 the game does it, so the clip keeps the height of the falling pose.

- N7 and N8 of the source are N4 and N5 once more; that is why the chain can repeat without a visible join.
- The hit windows were set on the frames where the weapon passes the front, from the source record and the path of the weapon. Reactions and power come from stock attacks of the host.
- Stock clips that the Musou still needs were moved to 1F5-1FE. Follow-ups of Xiao Qiao that hung on replaced attacks (1C6-1C9) are cleared.
- The spears and fans have no joints. Zhao Yun's bending spear and Xiao Qiao's opening fans lose that motion in the whole set.
- **Da Qiao's fans:** in WO3U she fights with one large fan. Her WOZ moves need two, and WOZ's own are small and coarse (144-268 triangles). So she gets the four pairs of WO3U's Xiao Qiao at 0.8 of their size. A question of taste for the author.

## 5. What the engine needs

All of this is built (2026-12-25) and passes the offline tests. Points 1-4 have run in the game with the first version.

1. **A row per character** in `kGuestTable` (`src/game/slot42_guests.h`). Stand-in 10 or 39. `moves` = `kMovesTriangleBranch | kMovesTriangleDropLast`. Without the first flag triangle after a square hit starts the strong chain; without the second one press too many does. Settings `[Content] jiangwei` and `daqiao`, default 0; `guests_level50` holds for both.
2. **A hit box per character**, `AddedWeapon` in the row:

| | corner x, y, z | size | 32 bytes |
|---|---|---|---|
| Jiang Wei | -50, -17, -18 | 300, 34, 36 | `000048c2000088c1000090c10000964300000842000010420000000000000000` |
| Da Qiao | 0, -4, -55 | 58, 8, 110 | `00000000000080c000005cc200006842000000410000dc420000000000000000` |

3. **A weapon in the left hand for Da Qiao:** `<model> <model> 03 ..`. Jiang Wei: `FF <model> 04 ..`, as Zhao Yun's rows have it.
4. **The fourth weapon** (`weapon_d`) has no rank yet. It is there for the mythic weapons.
5. **Outfits** come from `guests/<name>/outfits/<look>/`: slot 3 = `dw3`, 4 = `dw4`, 5 = `dw5`, 6 = `dw7`, or `dw6` when there is no `dw7` (Jiang Wei and Da Qiao), 7 = `dw8`, 8 = `evolved`; 9 is free. A kit of these two from before 2026-12-26 has a `dw7` and works as before; with the new files the old folder `dw7` has to go. The button, the diamonds, the choice and the mirages work as for a stock officer.
   **One colour:** if `costume_a.g1t` and `costume_b.g1t` are the same file, the outfit button skips outfit 2, and a save that says outfit 2 counts as outfit 1. The log says "has one colour, no second outfit". With `extra_outfits=0` the game's own two buttons are there and show the same look twice.
6. **What names Xiao Qiao's motion set or weapon group** (the pink petals at the end of the Musou, action 0x194, effect 264; the wide trail) also holds for an added officer whose weapon is a pair of fans: Da Qiao with her fans. Da Qiao with the staff and Da Ji have neither.
7. **Waves:** a stock row stands in (section 6). Both rows now have the flag `kMovesOwnBullets`: `moves.bin` names rows of `bullets.bin`, and without that file the officer is locked. **So the DLL and these kits go together:** the DLL locks the first version of the kits, which has no `bullets.bin`.
8. **Officer lists:** Jiang Wei in Shu, Da Qiao as the 14th of Wu (`character_import.md` 12, "Officer lists"). The others of Strikeforce 2 go under Other, Cai Wenji under Wei.

## 6. Their own waves

A hit names a row in byte +0x28 (first hit window) or +0x2B (second). The rows of the source are in `bullets.bin` of the character (`guest_bullets.md`), made by `tools/newchars/bullets.py` from the player's WO3U (`LINKFILE_000` entry 6731, row n - 4000). **Life, size, speed and growth are those of the source, except the speed of the orb. The picture, its sound and the flags are those of a stock row** of the same kind, because the effects of the source cannot be used. The second choice of a picture is there for a change after a play test (`kit.py bullets ... "20 28"`).

| Own number | WOZ row (WO3U) | Hit | Life | Radius | Growth | Speed | Picture of stock row, scale | Second choice |
|---|---|---|---|---|---|---|---|---|
| 20-23 | 13B (10DB) | C1 of both, one per rank of the held attack: a slow orb that touches nobody ... | 119 | 30 | 0 | 5 (source 1) | 99 | 202 |
| 24-27 | 140 (10E0) | ... and bursts when its life ends | short | from 30 | to about 830 | 0 | Jiang Wei 74, Da Qiao 68 | 201, 74 |
| 28 | 10B (10AB) | Jiang Wei C5, at the weapon | 15 | 100 | 0 | 0 | 71 | 186 |
| 28 | 10E (10AE) | Da Qiao C5 | 15 | 100 | 0 | 0 | 66 | 186 |
| 29 | 150 (10F0) | Da Qiao C6 | 8 | 30 | 30 | 0 | 67 | 187 |
| 29 / 30 | 107 (10A7) | last blow of the Musou, both | 59 | 150 | 0 | 20 | 136 / 170 | 204 |
| 30 | 1C2 (1162) | Jiang Wei, each thrust in the air, along the spear | 9 | 120 | 0 | 10 | 140 | 149 |
| 31 | 135 (10D5) | Da Qiao, triangle in the air | 15 | 60 | 0 | 20 | 169 | 137 |

- **C1 leaves an orb.** The source row 10DB names 10E0 as the row that follows it. So C1 is two things: a small orb that floats away for two seconds, and a wide burst. [seen in the game]
- **The orb of the first two kits stayed in the body** (play test 2026-12-25: "the wisps don't go forward, it goes through me"). Two causes, both reproduced with `tests/bullet_effects_test.cpp`:
  - It started at the hips. That was our error: the source starts it at the right hand, which is stretched out at that moment.
  - Its speed is 1 unit a frame. This is what the source has: WOZ (same row) moves such a bullet by direction x time x speed byte (0x42C884, +0x46 of the row, kind 0 in +0x44), and nothing else makes it faster [read]. So the source orb moves only 119 units in its whole life. The author wants it to go forward, so it has 5 now (`ORB_SPEED`), the speed of the only stock wave of this kind (row 99, held triangle of Sima Yi).

| Held triangle, from his place: left, height, front | Start | End, burst |
|---|---|---|
| Jiang Wei before | 0, 117, 0 | 0, 117, 119 |
| Jiang Wei now | 1, 149, 66 | 1, 149, 661 |
| Da Qiao before | 0, 77, 0 | 0, 77, 119 |
| Da Qiao now | -4, 105, 60 | -4, 105, 655 |
| Sima Yi (stock), three orbs | 75 to 170 high, 17 to 85 in front | 188 to 374 in front |

- **The burst goes with the orb.** It reaches 1450 units in front (before 900), 500 at the sides (before 800) and 160 behind (before 700). For more behind the officer, lower `ORB_SPEED`.
- **Balls of the Musou and Da Qiao's triangle in the air** started at the hips as well. They start at the hand now, as in the source: Jiang Wei's Musou at the left hand, 85 high and 31 in front (before 70 and 0); Da Qiao's Musou 98 and 35 (before 78 and 0); her triangle in the air 54 and 62 (before 97 and 0). The source names her weapon there; the hand that holds it is at most 15 units away and needs no hit box.
- **Right as they were:** the thrusts in the air (30 of Jiang Wei, along the spear) and Da Qiao's C5 and C6 (28, 29, on the ground around her, as in the source). Jiang Wei's C5 (28) lies on the ground under the spear, 135 units in front; the source has it around his hips. That is our choice.
- 1A0 (1140) of Jiang Wei and 249, 24A of Da Qiao belong to no attack that we use.
- The waves on the endless pair of rank 4 (Jiang Wei 151 and 14D, row 233) are our addition, in the manner of Zhao Yun.
- All other hits are swings of the weapon and need no row.

## 7. Checked

| Check | Result |
|---|---|
| `tests/move_flow_test.cpp` with `tools/moveset/check_flow.py` (the game's own code plays the moves, with holds and presses of several lengths). Given: the largest turn of a joint from the last frame of one action to the first of the next, Jiang Wei / Da Qiao / stock Zhao Yun | horse chain over 8 swings: 20° / 9° / 22° (before the repair 131° / 142°). Musou: 40° / 15° / 150°. Saddle to horse Musou: 0° / 0° / 176°; its two swings 24° / 22° / 22°. Triangle in the air, from 30, 60 and 170 units and from ledges of 600 and 3000: 27° / 6° / 2° into the fall, 69° / 22° / 119° at the landing |
| `tests/newchars_moves_test.cpp`: the game's own button code with both hooks, frame by frame | squares give 4, 6, 9 hits and the endless pair; every branch, the flurry and the strong chain as in section 4; 720 lines with extra presses each: none starts another combo before the attack is over, square still cancels. 2,170,006 checks |
| `tests/attack_bullets_test.cpp`: every attack through the game's own wave code | Jiang Wei 18 of 18 waves made, Da Qiao 13 of 13. Waves that start at the weapon are counted, but their flight is not tested there |
| `tests/bullet_effects_test.cpp`: start, direction, way and height of each wave and its effect in the game's own code, for 0, 90, 180 and 270 degrees | section 6. The start at a weapon is taken at the joint, not at the middle of the hit box |
| `tools/moveset/check_bullets.py`, also run by the kit, which stops on a fault | 0 faults |
| `check.py` on both files | 0 faults: joins, feet, hit windows; **no clip is the host's by oversight** ("still stock: -"; the ones that stay on purpose are listed with the reason) |
| `tools/dw8/cloth_seams.py` on all 12 looks, with their own moves | at rest 0.4 units at most (Da Qiao's DW5 look, where the net of the front cloth is thinned). In motion 0, but up to 1.5 at one cloth of Da Qiao's DW3 look: DW8 itself gives it other weights than the body beside it |
| `body_file_test`: the game's own loader | all 12 bodies and 8 weapons |
| `extra_outfits_test`, `slot42_test` | all passed, also with an old kit that has the folder `dw6` |
| Pictures of all looks and moves, by eye, frames in the order of the game | good; `extracted/tests/newchars2/pictures/sheets/` |

**Found by the second check and repaired:** Jiang Wei's C5 and the end of C3 could not be cancelled with square. The game takes no button at all when bit 24 of the attack flags is clear, whatever the action record allows. In the stock files every triangle attack with the action values that we use has it (0x0F: 138 of 138, 1: 12 of 12). Eight finishers with action value 7 do not have it, and take no buttons. `moveset.py` sets it now and `check.py` looks for it.

**What can look wrong**

- **Triangle in the first frame of a jump**, while the turn of the jump still runs: the pose jumps by 174° (Jiang Wei) or 106° (Da Qiao); stock Zhao Yun 67°. The game ignores the blend of 165. A little later the join is clean.
- From a high ledge the last pose of the air attack is held until the landing, as with stock officers.
- The spear turns by 180° around itself in single frames, and a leg by 82° in one frame of Jiang Wei's C6. Both are in the source.
- In N3 and N6 he throws the spear from hand to hand. Da Qiao throws her fans in N9 and C3, up to 516 units. Both as in the source.
- The spear passes through the body in 4-5 frames of C1.
- The fans are large next to her body.
- Cloth is stretched in single frames of strong moves. Worst nets, over 26 moves: Jiang Wei's first look, over twice the length in 31 of 1631 frames, 3.1 times at most (last blow of the strong chain); Da Qiao's DW4 sleeves, 17 of 1690 frames, 3.6 times. The DW8 looks of the stock officers do the same (Zhou Yu 26 frames, 5.6 times; `import_dw8_outfits.md`).
- The pictures of the waves. Life and size are the source's, the look is not.
- Jiang Wei's Musou as "a very long spear", and Da Qiao's dance: section 10.
- Computer-controlled officers do not get the attacks after N1-N5: the hook serves human players only. Their strong chain and held attack are the new ones.

## 8. Names, pictures, voices

Character number n in WO3U = officer number in DW8 = officer number in DW6 for 0-41. 42 = Cai Wenji, 43 = Da Qiao, 44 = Jiang Wei. [high: every body posed in its own moves with its own weapon]

| What | WO3U | DW8 (n as above) |
|---|---|---|
| Faces | LINKFILE_000 1086 + 6n (512x512), 2035 + 6n (256x256) | 11391 + n; six dialogue faces 13094 + 6n |
| Full figure, portrait | strips 2984 + n; loading pages in LINKFILE_ENG 207 + 6n | 11481 + n; 11303 + n with lettering |
| Name | text in LINKFILE_ENG | entry 1, line 200 + n; as a picture 13006 + n |
| Voice | shouts 6189 + n, 17-19 per character, can be decoded [med for the number] | entry 15666, 16 clips per officer [med]; language and words not known |

DW6 needs 15 shouts, about 51 lines and 2 for the result screens per officer. The voices of WOZ are Japanese; their format was not read.

**The wall of a weapon card** is DW6's own, as on every stock card: Standard green, Skill blue, Strength red-brown; gold is for mythic weapons only (the author, 2026-12-25). The pictures of WO3U have walls of their own (green, gold, purple, fire), so `tools/wo3u/card_walls.py` cuts the weapon out (wall = the most frequent value of each place over 90 pictures; light = wall x factor) and puts it, with its glow, on the empty wall made from the player's stock cards. Used by `art.py` and `orochi_art.py`; about 100 s for each officer.

**Pictures and names are built:** `kit.py pictures <character> ...` (`tools/newchars/art.py`) draws icon, dialogue face, strip face, name plate, large portrait, three weapon cards, black name and battle name from the player's own files, in both sizes. It works on the installed banks, so the pictures of the other added officers stay. The order does not matter: Jiang Wei, Da Qiao, Orochi in two orders gave the same bytes.

- **Run it again after another tool has written** `station_e`, `charasel_e` or `name_e.lzp` or `skill_tree.bin`. The installer of Meng Huo's mod writes a skill tree file with 42 rows; Jiang Wei needs 44 rows and Da Qiao 45, else the DLL locks them and says so in the log.
- An older DLL wants exactly its own number of rows in `skill_tree.bin` and locks its officers with a longer file. The records stay.
- Voice and skill tree are the host's.
- **All pictures show the DW7 look**: the faces of WO3U are drawn in it. DW8's faces show the DW8 look. That is outfits 1 and 2 since 2026-12-26, so they fit. No game has a picture of the look of the DW6 pack (outfit 6). The weapon cards show the weapons and stay right.

### Weapon names (2026-12-25)

The author's decision: the names of Warriors Orochi 2 / Musou Orochi Z. Each character has four weapons there. The first three are the Standard, Strength and Skill weapon of DW6; **the fourth is the mythic weapon** of that character.

| Character | Standard | Strength | Skill | Mythic | Set |
|---|---|---|---|---|---|
| Orochi, Orochi X | Sickle 黒縄 | Life Drainer 叫喚 | Spirit Reaper 焦熱 | Eternal Agony 無間 | 77, 91 |
| Jiang Wei | Trident 三尖槍 | Great Trident 三尖鋭槍 | Vapor 龍顎閃 | Blink 昂龍顎閃 | 26 |
| Da Qiao | Twin Fans 桜扇 | Violet Fans 紫禁扇 | True Beauty 喬美 | Qiao Beauty 喬美麗 | 37 |
| Da Ji | Marbles of Chaos 堕落 | Globes of Atrophy 享楽 | Spheres of Decay 傾国 | Orbs of Ruin 崩国 | 78 |
| Sun Wukong | Wooden Stick 天凛棒 | Golden Staff 金旋棒 | Nyoi-bo 如意棒 | Jingu Staff 齊天大聖 | 80 |
| Fu Xi | Great Sword 巨剣 | Crusher Sword 砕硬剣 | Holy Avenger 四聖大剣 | Fu Xi's Sword 伏犠の大剣 | 81 |
| Nuwa | Rapier 細剣 | Swift Rapier 尖麗剣 | Celestial Blade 四聖細剣 | Nu Wa's Rapier 女媧の細剣 | 82 |
| Kiyomori | Malevolence 知盛 | Subterfuge 宗盛 | Iniquity 基盛 | Tyranny 重盛 | 84 |
| Tadakatsu | Great Spear 豪槍 | Tiger Slayer 虎斬槍 | War Trident 人間無骨 | Tonbo-giri 闘尖荒覇吐 | 65 |
| Keiji | Double Pike 二又矛 | Snake Tongue 戦神楽 | Ogre Horn 豪気皆朱槍 | Divine Mandible 天之瓊鉾 | 49 |
| Sanzang | Golden Sleeves 水袖 | Azure Destiny 彩塑 | Radiant Sunrise 白寧 | Violet Glory 飛天 | 94 |

- Source: `OROCHI_Z.exe`, a list of name and reading from file offset 3,109,990 on, four per character in the order of the officers (their names from 3,084,988: 26 = Jiang Wei, 37 = Da Qiao). English: the text table of the English mod on this PC, paired by the Japanese name. [high] That sets 77-94 belong to the characters above follows from the names and from the order of the later officers. [med-high]
- The names are short facts, so they stand in our code; nobody needs these games for them.
- Cai Wenji is not in these games: her names have to come from DW8 or Warriors Orochi 3.
- Meng Huo keeps the names of the PSP Special for his three. In Warriors Orochi his are gauntlets (Nanman Gauntlet, Beast Gauntlet, Beast Master, King of Beasts), so none is taken without asking.
- The fourth models: `weapon_d` in the kits of Jiang Wei and Da Qiao; Orochi's is entry 10590 of Warriors Orochi 3 and not in his kit yet. That the entries of that game stand in the order of these four names was not checked. [med]

## 9. Notes for the mystics

- `orochi_body.py` treats the loose cloth as Orochi's tail. The mystics need the way of `tools/dw8/moving.py`.
- `retarget.Source.wo3u` has their joints already; the fingers come from the host. Not tried on them.
- Their moves have the loop inside, five hits long; for rank 4 it goes into the pair 14C, 14D as here.
- Host for Nuwa and Cai Wenji: a woman with a complete set. Not decided.

### Fu Xi: prepared, nothing built (paused 2026-12-25)

**Host: Xiahou Dun** (officer 0, `00Kakouton`, `P00_Kakouton`). [measured]
- His stance is the nearest of all complete sets: 21.6° on average over nine limbs.
- Limb lengths differ by 1.9 units on average, 5.3 at most.
- He has one large sword in the right hand and a complete set of his own. Fu Xi holds his sword with both hands (21 units apart in the stance).

**Files** (WO3U, `LINKFILE_000`): moves 6905 and 7228, bodies 8053-8055, textures from 8610, weapons 10603-10606. Nuwa: 6906 and 7229, 8056-8058, from 8614, 10607-10610 (a rapier).

**Two move files.** The kit reads one source file per character. Fu Xi needs both: `retarget.Source` has to take the clips of the second one under other numbers. The attack records are those of WO3U (96 bytes), not of WOZ.

Below, "c" is a clip, then the hit window in frames, then the cut. [read from the records; which move is seen in which clip was not checked by eye]

| First file 6905 | Clips |
|---|---|
| squares, actions 80-83, 85, 87-8A | c75 14-18/18, c76 23-27/27, c77, c78, c80 26-29/29, c82 20-27/23, then c76, c77, c83 |
| ends of the chain, 84, 86, 8B | c79, c81, c84 |
| dash 94; in the air 9E-A0 | c85 18-34/36; c86-c88 0-17 |
| horse, squares A8, A9, AA | c89 for 14 frames, then c90 6-15/18 and c91 14-24/37 in turn |
| horse, triangle 11C-11E | c89, c108 6-15, c109 40-48 |
| counters AB-AE | c92-c95 |
| C1 E0, E1; C2 EA | c97 35-41/42, c98 19-30; c99 37-47 |
| C3 F4-F8 | c100, c101 7-10 (three times), c102 14-24 |
| C4 FE; C5 108 | c103 40-50 with a wave in 42; c104 42 |
| C6 112-115 | c105 44/49, c106 10/19 (twice), c107 36 with a wave |
| the rest | c0-10 stance and steps, c11-15 jump, c16-17 ledge, c26 on a horse, c47-52 hurt, c53 dizzy, c56 drawn, c58 guard |

| Second file 7228 | Clips |
|---|---|
| special attack 140-145 | c0, c1 0-34, c2, c3, c4 0-20, c5 with a wave in 10 |
| triangle in the air 168-16A | c14 43, c15, c16 with a wave in 1 |
| Musou 172 | c17 (135 frames): hit in 46, wave in 80 |
| Musou in the air 17C-17E | c18, c19, c20 |

**His Musou is one clip of 135 frames, not a loop.** That of DW6 lasts as long as the button is held (`185` ... `191` in a ring, then `194`). Which part can be repeated is open.

**From Jiang Wei and Da Qiao, to do from the start:** the horse chain is 181, then 182 and 183 in turn; the air triangle needs a short blend into 166 and a landing of its own; the last blow of the Musou goes on where the ring is cut; test all of it with `move_flow_test`, not by the joins alone.

## 10. Play test of version 2: the long spear, the strange style, and the moves of Dynasty Warriors 8

Nothing in the kits was changed for this section. Pictures: `extracted/tests/newchars3/pictures/`.

### Jiang Wei's Musou: the long spear is a light of DW6

- **The moves are his real Musou of WOZ** (clips 148, 149, 150 in a ring, 152). No clip has a size track, and the weapon is not scaled. In the finished kit file the spear is within 1° of the source from frame 11 of 185 on; the ten frames before lead out of his stance. [high]
- **Nothing of Zhao Yun is shown.** The Musou records name only the swing sound 1 and our own wave (cue F3 with row 29). Zhao Yun's own cues 7 and 11 and his waves E9 and 91 are gone. The bending of his spear cannot appear on a spear without joints. [high for the records; the exe was not searched for a Musou effect that asks for officer 10]
- **The light on the weapon is DW6's own.** In an attack with flag bit 13 (Musou), `FUN_0058cce0` gives the third kind of glow, effect 0x68. It lies along the weapon while a hit window is open (`FUN_0058adb0`), and it is 0.8 of the **stretched** hit box long. The two offsets of the effect are set at run time and are taken as 0. [med: code only, not looked at in the running game]
- **The stretch:** +50 units per Renbu rank with a Standard weapon (`weapons_hits_effects.md` 2, `FUN_004e42d0`), so +150 at the highest. His light then lies from about 40 to 400 units before the hand. His spear ends at 250. A Strength or Skill weapon does not get this. His rows are 180-182 (`slot42_weapons.h`), so only 180, the Standard one, stretches. [high for the rule]
- **The rank** is the one he has at that moment. Only Swift Attack and the Renbu item force the highest (`FUN_004e1930`; `+0xD8` is the timer of the item, `renbu_musou.md` 1). [med]
- **Three tests in the game that prove or refute this:** the same Musou with his Strength weapon, and at Renbu rank 1 (the light must end before the point of the spear both times); Zhao Yun with a Standard weapon at the highest rank (as long as here).
- **Every officer has it.** Zhao Yun's light reaches 395. It is more striking here for one reason: the light is on in 71 % of the Musou, and nearly always in the ring, against 56 % for Zhao Yun, 64 % for Da Qiao and 51 % for Xiao Qiao. The long window is WOZ's own: frames 0-29 of the 30 of clip 150.
- **The last blow** (own row 29, picture of stock row 136) is a ball that flies off once. It is not the spear.

Reach from the hips in units, median / most:

| Part | WOZ, 1st to 4th weapon | Ours, spear alone | Ours, highest rank |
|---|---|---|---|
| 149, start | 193 / 221 to 260 / 294 | 227 / 258 | 364 / 407 |
| 150, ring | 134 / 205 to 176 / 270 | 156 / 237 | 277 / 369 |
| 152, last blow | 163 / 238 to 225 / 311 | 194 / 275 | 322 / 424 |
| Whole Musou by the hit windows | | 160 / 261 | 281 / 399 |
| Stock Zhao Yun, the same | | 231 / 328 | 377 / 478 |

Blow by blow with the spear alone, and at the highest rank (from the flow of a Musou held for 200 ticks):

| Slot | Jiang Wei | highest rank | Zhao Yun | highest rank |
|---|---|---|---|---|
| 185 | 88-246 | 115-395 | 212-231 | 361-378 |
| 186 | 111-237 | 116-369 | 209-233 | 352-382 |
| 187 | the ring has 186 again | | 200-273 | 338-423 |
| 194 | 145-237 | 252-369 | 191-322 | 335-471 |
| 1C8 | 112-164 | 116-297 | 247-328 | 391-478 |
| 1C9 | 125-237 | 178-369 | 221-266 | 365-413 |
| 1CA | 111-237 | 116-369 | 219-245 | 361-394 |
| 1CB | 112-164 | 117-293 | 162-235 | 304-384 |
| 1CC | 112-234 | 114-365 | 195-244 | 342-390 |
| 1CD | 81-229 | 83-375 | 215-234 | 360-383 |
| 1CE | 160-261, and the ball | 297-399 | his wave only | |

WOZ's spears end at 214, 235, 276 and 288. Ours, from WO3U, all end at 250. **So he reaches less far than Zhao Yun, and no fault was found.** Whether WOZ stretches the reach by itself was not examined.

Ways to change it, if wanted: a hook in `FUN_004e42d0` that leaves out the rank term in the Musou for an added officer (light and reach both get shorter), or shorter hit windows in the ring, so that the light flashes. Clearing bit 13 also changes everything else that asks for a Musou attack; not advised.

### Da Qiao's style, in numbers

| | Da Qiao (WOZ) | Xiao Qiao, stock |
|---|---|---|
| frames until the sixth hit may start | 95 | 124 |
| frames a hit in the endless pair | 22 | 17 |
| which fan hits | both together, in every square | squares 1-6: one fan, or one after the other; both only in 7-9 |
| swing sounds a square | 1 (2 in 14C) | 1 or 2; 3 in the last |
| lean of the body, mean of 140-145 | 4-22° | 11-24° |
| hips in 142, 143, 145 | between 119 and 37: down to the ground and up again | 61-101 |
| the foot on the ground slides, 143 | 5 units a frame, WOZ the same; 144 in WOZ 4 | squares 1-9 0.3-1.8, its endless pair 4 |
| last square | somersault, hips up to 251, the fans fly 516 units away | on the ground, both fans in the hands |
| hit reaction, stop, power | those of Xiao Qiao's own records | |
| fans | 0.8 of WO3U's, reach 124-130; they do not open and close | reach 109-136, open and close |

The sliding was compared toe by toe with the source: the same frames, the same way.

So it is the source: a dancer who turns on one foot with her arms spread, drops to the ground and stands with an empty raised hand while the fans circle in the Musou. No broken clip was found. What we add to the strangeness: fans that do not fold, and one sound for two fans.

### The moves of Dynasty Warriors 8

`tools/dw8/dw8_moves.py` reads them. **LINKDATA 7828 + n** are the moves of weapon n (0-76), **7935 + n** its second part (Musou, special attacks). Weapon n is the own one of officer n for the officers looked at: 43 "Pugil Stick" Da Qiao, 44 "Double-edge Trident" Jiang Wei. Names: text line 6400 + n. [high]

An entry has 14 parts (offset, size). Part 1: actions of 32 bytes, the move number at +12. Part 2: attack records of 160 bytes. Part 6: 12 bytes per action, the first word is the clip. Part 7: the bank. Parts 9 and 10: sounds and effects with their frames [med]. The records of part 2 (hit windows) and the table of its waves are not decoded.

**Clip = G2A** (`_A2G`): +8 size, +12 60.0, +16 last frame (14 bits) and number of joints (from bit 20), +20 bytes of key times, +24 rows. From +28 one word per joint: tracks (bits 0-3), joint (4-15), place in the times (from 16, times 4). A track: u16 kind (0 turn, 1 place, 2 size), u16 keys, u32 first row, then the key frames as u16. A row is four u64, the constant, linear, square and cubic part between two keys. In a u64: x, y, z of 20 bits from bit 40, 20, 0, and a power of two in the top four bits, over 32768. A turn is axis times angle. **Proof:** all 154 entries read whole, pieces meet within 0.06 rad and 0.2 units, and the poses are right by eye. Joints: `BODY` and `FINGERS` of `dw8_body.py`; the weapon is joint 22 (right) or 21 (left), its length along x.

`retarget.convert` takes them as they are: `Game(BODY without 41 and 42, FINGERS, ((8, 26), (7, 25)), (20, 19), (22, 21))`.

**The move number means the same for every weapon.** [high for squares and triangles, which join within 2-6° only in this order; med for the rest]

| Number | Move | Da Qiao, clips | Jiang Wei, clips |
|---|---|---|---|
| 464, 495, 526 | squares 1-3 | 86-88 | 86-88 |
| 557, 558 | square 4, short and long | 89, 90 | 89, 90 |
| 589, 590 | square 5, short and long | 91, 92 | 91, 92 |
| 621 | square 6 | 93 | 93 |
| 652; 683-685 | dash; square in the air | 94; 95-97 | 94; 95-98 |
| 716-718; 1068 | horse: three squares; triangle | 98-100; 121 | 100-102; 112 |
| 888; 918; 948; 978; 1008; 1038 | triangle after 0-5 squares | 102; 103; 104, 105; 106-111; 112, 113; 114-120 | 105; 106, 107; 108; 109; 110; 111 |
| 1235-1237 | triangle in the air | 122-124 | 113-115 |
| second part 1541-1548 | Musou | 0, 1 | 0-7; **2 and 6 are loops** |
| 1574-1576; 1607-1614 | Musou in the air; second Musou | 2-4; 5-12 | 8-10; 11, 12 |
| 1640-1700 | long Musou with a hold | 13-20; **15 is a loop** | 13-18; **14, 16, 17 are loops** |

Squares join best at frame 28, 26, 32, 32, 38 (Da Qiao) and 15, 20, 29, 22, 24 (Jiang Wei), turn 2-3°. Until the sixth hit that is 156 and 110 frames; stock Xiao Qiao 124.

**Is it enough for DW6?**

| Slots | DW8 has |
|---|---|
| rank 1 and 2 (4 and 6 squares), triangle after 1-5 squares, triangle alone, dash, air, stance, runs, guard, jump, horse | all of it |
| long Musou with the button held | yes, better than WOZ: true loops |
| rank 3 (9 squares), rank 4 (endless) | **no.** A second round has to be joined on. In a coarse search the best joins are 47-69° away, some of them before the hit is over; the worst joins of the stock chains are 42-48°. So a short link has to be made |
| Musou on a horse, clash, counters | not found; made from other moves, as now |
| weapons | own models, five each: 7306-7310 staff, 110 long, 7311-7315 trident, 266 long, blades at both ends |
| waves | table not found; the numbers can be set by hand on stock pictures |

**The work is about that of the present kits less the tools, which are there:** hit windows and cuts per clip, the link for ranks 3 and 4, one box for a weapon with two ends, and for Da Qiao one staff in place of two fans. Then DW8 alone would be needed for both.

## 11. Da Qiao with the staff of Dynasty Warriors 8

**Since the moveset sets (`moveset_sets.md`, sections 3 and 5) the staff is a set with longer steps, and the fans are her default again.** Played in its first form: good, but she hardly walked.

Built 2026-12-25, not yet played. Everything comes from DW8 and the player's own DW6. Files: `extracted/tests/daqiao_staff/mods`, pictures of every move in the order of the game: `extracted/tests/daqiao_staff/pictures`. Table: `tools/newchars/daqiao_staff.py`.

### Two sets of files for one officer

The DLL knows her with two fans (`slot42_guests.h`). `guests/<character>/weapon.bin` tells it something else, and without the file nothing changes. No menu option.

| Offset | Content |
|---|---|
| +0 | `DW6W`, u32 version 1 |
| +8 | u32 flags: 1 = the same model in the left hand, 2 = held in the middle, 4 = the wide trail of fans |
| +12 | u32 style, 1-5 (byte 2 of the row in WeaponData; no reader found, so 1) |
| +16 | six floats: hit box, corner and size |
| +40 | four names of 32 bytes: Standard, Strength, Skill, mythic |

A damaged file is named in the log and left out. "Held in the middle" makes three places of the exe treat her weapon group as Lu Bu's (`import_orochi.md`, "Trail and reach"). They are patched only when such a file is there.

The DLL must be built from a source with `LoadWeapon` in `slot42_weapons.h`. An older one ignores the file and shows a staff in each hand.

**To change:** put the files of the staff kit over `guests/daqiao`, and the one new texture into `textures`. **To go back:** the old `bullets.bin`, `moves.bin`, `preview.bin2`, `chara44.lzp` and the eight `weapon*` files, **and delete `weapon.bin`**. The new texture may stay: its name comes from the picture it replaces.

### Host

Xiao Qiao stays. Bodies, outfits and moving cloth are on her skeleton, and voice, stats, faces and partner clips hang on her. No woman of DW6 has a staff. What a staff needs instead comes from the records of the officers with one: swing sound 0 and hit kind 6, against 4 and 0x0C of the fans. In the stock clips that stay (horse: hurt, mounting and so on) the staff lies in the right hand as in the stance.

### From DW8 to DW6

- **Size.** The clips of the first part are made for a body whose hips are at 116.8, those of the second part (Musou) for her own, 99.4. So the place of joint 1 is multiplied by 0.851 in the first part. Without this she floats 17 units; with it the toes land exactly on the ground and slide less. For Jiang Wei it is 114.7. [high, measured]
- **Clips in a row** may start where the last one ended (106-111, 114-120): `goes_on` of `Dw8Source`.
- **Leaps** end in the air in the source, because there the game lets her fall. `Drop` puts a fall onto the landing pose.
- **Her last triangle attack** goes to three times her height. It is lowered to 65 %.
- **Speed 1.2.** The sixth square starts after 156 frames in the source, 130 now, 124 with Xiao Qiao. Stance, runs and falls keep their speed.

### Ranks 3 and 4: the way back into the chain

DW8 ends after N6. Turn of the body and of the staff per frame, and slide of the feet per frame, at the worst place of the link:

| Way | body | staff | feet | frames of the ring | Result |
|---|---|---|---|---|---|
| N4-N6, then N4 again | 20° | 55° | 7.4 | 97 | N6 is a long pose: the ring stops |
| **N3-N5, then N3 again** | 24-29° | 39-42° | 4.9-5.9, **1.0** with two steps of our own | 86, four swings | **chosen** |
| spins of C4 (107-110) | 85° | | | | snaps |
| loop of the Musou (215) | 0° inside, 90° at both ends | | runs 13 a frame | | no |
| straight from N6 into any clip | 64° or more | | | | snaps |
| Stock chains, for comparison | 28-101° | | about 1 | | |

Rank 3: N1-N6, N3, N4, N5 with N6 (293 frames; stock 239, fans 234). Rank 4: N1-N6, N3, N4, N5 and then N3 with N4, N5 without end: 21 frames a swing, stock 17, fans 22.

**Rank 4 since 2026-12-26 [offline tests; not played].** N5 (91) leads in. Then N6 (93), which follows it in the source; the thrust of her Musou (220) with the gust of Xiao Qiao's held triangle (row 66, 200 wide); the whirling leap of her Musou (218, half its way) with the ring of Xiao Qiao's landing (row 124, 336) where she comes down; and N5 again, in turn. 108 frames, four blows, 69 power a second (56 before). 151 and 14D end in the same frame of clip 91, so nothing jumps. The rule and the numbers: `moveset_sets.md`, "The rule for the chain".

**Five ends for five triangle attacks** (before, C3 to C6 had no wave and C3 and C6, C4 and C5 the same fall): C2 no wave; C3 the ring 208 where the staff meets the ground; C4 the gust at the end of the spin; C5 the ring 272; C6 the ring 336 where she lands. Her own row 24, what her slow orb leaves behind, was tried for C4: it reaches 800 units (`attack_bullets_test`), too much for a triangle attack of rank 1. C6 now takes buttons from frame 108 on, not 100, because she lands in frame 104. The moves themselves are the same.

### What DW8 does not have

| Move | Made from |
|---|---|
| Musou on the horse | the horse squares 99 and 100 in turn |
| clash won | N1, N2, N5, then the leap and blow of clip 224 (Musou) |
| clash lost, clash pose | 74; guard 17 |
| counters and throws | N2, N3, C2, C3, end of C5, N6, C4 |
| orb of the held triangle | the clip is hers (C1); she has no such wave, but every officer of DW6 has |

From DW8 itself: stance, runs, guard, jump, falls, squares, all triangle attacks, dash, both attacks in the air, horse squares and triangle, long Musou with its loop (215) and its end (216-220).

### Waves

Part 10 of a moves entry is the table of effects: u32 count, then (offset, size) per action; there a count and records of 40 bytes: turn 4 x h / 10000, place 3 x h, number, scale 3 x h, first and last frame, bone. [med] Her squares and triangles have only dust there. The Musou has two arcs in each round (140 in front of her), a ring at the spin (109) and a thrust at the end (91). So she has own waves in three places only: the held triangle, the triangle alone at rank 4, and the last blow of the Musou. All start at the hand and fly level. Where she lands after the triangle in the air, the ring on the ground of the host stays (stock row 0x7A, radius 150), because the staff alone reaches only 50 there. The game's rows are stock pictures.

### Weapons

| Rank | Model | Name (DW8, text lines 2615-2619) |
|---|---|---|
| Standard | 7306 | Budding Staff |
| Strength | 7307 | Elegant Staff |
| Skill | 7308 | Staff of Hearts |
| mythic | 7310 | Butterfly Staff |

That model n carries name n was checked by the picture: the staff with a heart is "Staff of Hearts". 7309 (line 2618) is not used. `cards.py` draws the three cards from the models; their ground is the median of the stock cards.

**Reach** from the hips, staff alone: squares 93-146, Xiao Qiao 109-136, Zhao Yun 211-273. A Standard weapon gets 50 more per rank in squares and in the Musou, half at each end: at the highest rank 164-218.

**Light and trail.** For a weapon held in the middle, `FUN_0058bb40` makes two lights. Each covers the outer 60 % of its half: 22-56 units from the hand at rank 1, 46-116 at rank 4. The staff ends at 70. So at rank 4 the light stands 46 beyond each end, the same on both sides, and never on one side only. Picture 08. [high for the places, by the code; med for the factor 0.8 in the length; not seen in the game]

### Checked

| Check | Result |
|---|---|
| `newchars_moves_test` | 1,086,935 checks, all passed: 4, 6, 9 squares and the endless ring, every follow-up |
| `move_flow_test`, `check_flow.py` | long Musou: every round, the end of the gauge and the letting go join in the same pose (19° a frame); horse chain 12-30° a step; triangle in the air: landing 29° a frame (it was 86° in one frame) |
| the same with a gauge of 3000 (scratch copy of the test) | the ring of the Musou closes three times (191 to 185), 19° a frame each time |
| `check.py` | 0 faults |
| All records read | every blow is of the right-hand staff, along its whole length, with hit kind 6 and swing sound 0; nothing of the fans is left (kind 0x0C, cue 4, left hand) |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults |
| `slot42_test` in three builds, with both sets of files; `extra_outfits_test` 0, 1, 2 | all passed |
| `body_file_test` | all four staffs load |
| Moves and waves of Jiang Wei and of the fans, written again with the changed tools | the same bytes |

**Can look wrong:** the staff turns up to 60° a frame in the spins, as in the source. In the horse chain and the guard clip some frames at the start stand still. From a high place the last pose of the triangle in the air is held until she lands. The second blow of C3 takes her 241 units back, as in DW8.

## 12. Sun Wukong

Officer 48. Tables: `tools/newchars/wukong.py`. Everything comes from WO3U alone. Two more games are extras: Warriors Orochi 2 (English voice) and WOZ (true effects); the Japanese voice is WO3U's own (guest_voices.md, 8). Built and tested offline with the game's own code; **not yet seen in the game**.

```
python -I tools/newchars/kit.py make wukong - <WO3U> - <extracted/pc> <out>
python -I tools/newchars/kit.py pictures wukong <WO3U> <extracted/pc> <installed mods> <out>
python -I tools/newchars/guest_voices.py wukong <extracted/pc> <ffmpeg.exe> <out> [--orochi2 <disc image>] [--woz <WOZ>]
python -I tools/woz/orochi_effects.py wukong <WOZ> <installed mods> <extracted/pc> <out>      (or: wukong-dw6 - ...)
```

### Host: Zhou Yu (5)

He fights with a staff held in the middle, his limbs have the same length as those of the source (at most 1.3 units of difference), he has a complete set of his own, and no clip of his moves the joints of a weapon. So every clip that stays (hurt, falls, throws of the other officer) is that of a man with a staff.

### Body, weapons

| | Entry | Note |
|---|---|---|
| Outfits 1 and 2 | body 8050, colours 8606 (red), 8607 (grey and black) | two real colours |
| Outfit dw7 / dw8 | 8051 + 8608 / 8052 + 8609 | the other two bodies of WO3U, on the free places |
| Weapons | 10599-10602 | Wooden Stick, Golden Staff, Nyoi-bo, Jingu Staff (mythic). 240 long, held in the middle |
| Moves | 6904, second part 7227 (Musou, dash, air) | |

Hair, coat and tail move. The tail is a string of five joints.

### The staff grows

In the source the staff becomes longer in some clips: up to 300 each way in C4, up to 720 to the front in C6. The staff of WO3U has a joint at each end, and the weapon has clips of its own.

**DW6 can do the same with any weapon that has a skin.** [high, read in the code] The weapon object (vtable 0x71FA44) takes a clip from section 3 of the moves file, number in the action record at +0x14 (`FUN_004e2330` to `FUN_004ed3c0`; 0x1FF = none). In each frame `FUN_00501ba0` sets the rest pose first and plays a clip only if there is one. So the staff is short again in the next action without a clip. `FUN_004ed0d0` starts a clip again at its end; for this reason a weapon clip must be as long as the clip of the body. The weapon models 3-5, 48-50 and 117-119 take another way (physics chain) and cannot do this.

The builder carries the length as one more joint (`GROW`), so that all blends treat it like the body.

**The hit box does not grow.** Its numbers are those of the weapon, and the rank adds to them. C4, C6 and the last square therefore have a wave that nobody sees at the moment of the blow (300 and 420 units). The light on the weapon stays short, too [med, not seen].

### The way in the squares

Measured at the root joint up to each cut, in units a frame:

| | Whole chain | Per hit |
|---|---|---|
| **Sun Wukong** | 5.7 | 4.4-7.9 (80 to 256 units) |
| Zhou Yu | 3.0 | |
| Other officers of DW6 | 2.0-4.8 | Guan Yu is the fastest, up to 186 units |
| Da Qiao with the staff, first version | 1.7 | felt "planted to the ground" |

The way of the source was left as it is, a little above the fastest officer of DW6. A smaller way needs one number (`SPEC`, scale of the way).

### Moves

| DW6 | Source |
|---|---|
| Squares N1-N8 | N1-N6, then N2 and N3 again as in the source |
| N9 | the leap of C4 with the long staff |
| Highest rank | N4, then N5 + N6 + N2 and N3 + N4 in turn |
| C2, C3 (three blows and a wave), C4, C5, C6 | his own |
| Triangle alone, four stages | C2, N5 with triangle, the turn after the dash, C4. Held: C1, the dark ball |
| Run | rides on a cloud. The dash and its landing are his own, too |
| Musou | one clip of 399 frames. Frames 98-174 are a round that ends as it begins: the ring for as long as the gauge lasts, 5.1 units a frame forward. Then the leap and the blow |
| Horse | squares: two spins in turn; triangle: 99-102. An attack of a rider never has a wave of its own |

C5 lifts him to 270 in the source, out of the picture; here 0.6 of it.

**The cloud** is a picture that the DLL makes, because the records of a run cannot name a bullet: [guest_bullets.md](guest_bullets.md), "A picture under a runner". It bursts when he lands from the dash (slot 23).

### Name plate

No stock name has a "k". `art.py` makes it from the "h" of Zhou Yu and two strokes (`STROKES`). The word is narrower than its letters, as the game itself does with "Zhuge Liang".

### Checked

| Check | Result |
|---|---|
| `check.py` | 0 faults. Joins: squares at most 0.5°, triangles 0.6°, ring of the Musou 0.7° |
| `move_flow_test`, `check_flow.py` | all steps at most as large as those of stock Zhou Yu, but the start of an attack in the first frames of a jump (117° in the game's own blend; stock 78°). The horse chain had a jump of 152° from the third swing to the second; repaired (27°) |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults in four directions, with both sets of effects |
| `guest_bullets_test run` | the cloud: right actions, right heights, one bullet while he runs, gone 9 frames after with a life of 9; an officer of the game changes nothing |
| the same with a gauge of 3000 (scratch copy of the test) | the ring of the Musou closes three times (191 to frame 67 of 185), at most 13° a frame |
| `newchars_moves_test` | 1,332,665 checks, all passed: 4, 6, 9 squares and the endless ring, every follow-up, more presses |
| `slot42_test` in four builds with his files | all passed, officer 48 is ready |
| Moves of Jiang Wei, Da Qiao (both sets) and of Lu Bu's halberd, waves of the first two, written again with the changed tools | the same bytes |
| `body_file_test` | the three bodies and the four staffs load |
| `cloth_run_test` | **not run on these bodies.** Hair, coat and tail are only checked by the way they are written, which is that of Orochi X |

**Can look wrong:** the cloud was never seen in the running game. The staff turns up to 172° in one frame of the horse spins, as in the source.

## 13. Da Ji

Officer 46. Tables: `tools/newchars/daji.py`. Everything comes from WO3U alone. Extras: Warriors Orochi 2 (English voice) and WOZ (true effects); the Japanese voice is WO3U's own (guest_voices.md, 8). Built and tested offline with the game's own code; **not yet seen in the game**. Commands: as for Sun Wukong (12), with `daji` and `daji-dw6`.

### Host: Xiao Qiao (39)

She has a weapon for each hand and limbs of the same length as those of the source (at most 2 units of difference). Everything that stays of her (hurt, falls, the clips of the other officer in a throw) is that of a small woman with free hands.

### Body, weapons

| | Entry | Note |
|---|---|---|
| Outfits 1 and 2 | body 8044, colours 8598 (red), 8599 (black and teal) | two real colours |
| Outfit dw7 / dw8 | 8045 + 8600 (white) / 8046 + 8601 (blue) | the other two bodies of WO3U, on the free places |
| Weapons | 10591-10594 | Marbles of Chaos, Globes of Atrophy, Spheres of Decay, Orbs of Ruin (mythic) |
| Moves | 6902, second part 7225 (Musou, dash, air) | |

### The two orbs float

No hand holds them: they go around her, and she steers them with arms and hips. In DW6 a weapon is a joint of the body (41 and 42), so its place can be anywhere. The builder does three things more for such an officer (`FLOATING`):

- **The clips keep the place of the orbs**, not their place in the hand. The fingers come from the open hand.
- **Between two clips an orb goes around the body**, never through it. It keeps its own speed round her and loses it with the weight of the blend; what is then missing to the new place is added on the way (`moveset.around`). The first version took the shorter way for each pair of frames and made several turns at the end.
- **The clips that stay from Xiao Qiao** (hurt, falls, riding) get the orbs beside her, where the stance has them (`fullset.float_by`). There is no source for them.

The orbs hit where they are: box of 40 round the joint. The far circles of N2 and the Musou therefore hit as far out as they look.

### The way in the squares

| | Whole chain | Per hit |
|---|---|---|
| **Da Ji** | 3.9 units a frame | 3.1-4.9; the last square 2.2 |
| Source | up to 12 | |
| Officers of DW6 | 2.0-4.8 | |

The source is far faster, so each clip has its share of the way (`SPEC.way`, 0.35-0.75; the thrust of N3 goes 1.4 times as far as in the source).

**No jumps in the squares.** N3 and N4 of the source are leaps in the split: the lower foot is 66 above the ground even when the hips go up by only a third. So they are not used. N3 is the thrust with both orbs (63, which is no attack in the source), N4 the low turn with which C3 begins. Measured in the built file: in no square is the lower foot more than 5 above the ground (Xiao Qiao's own: up to 53).

**C4 and C5 leave the ground**, as ends of a chain. C4: hips up to 136, lower foot 35, 20 frames. C5 is a handspring: hips up to 138. That is 0.4 and 0.5 of the source (`SPEC.low`).

### Moves

| DW6 | Source |
|---|---|
| Squares N1-N8 | N1, N2, thrust, low turn, N5, N6; then N2 and the thrust again |
| N9 | her own last blow |
| Highest rank | low turn, N5 + N6 and N2 in turn |
| C2, C3 (kicks as often as pressed, then the end), C4, C5, C6 (ball of fire) | her own |
| Triangle alone, four stages | C2, C1 (the pillar), C5, C4. Held: the ball of fire, 2,900 units far |
| Run | square: 75. Triangle: she leaps and throws four balls from the air; each bursts |
| Musou | two halves in turn: a turn on one foot with the orbs far out, then turns with the leg up. A ring for as long as the gauge lasts. Then on her knees, the orbs circle, and everything bursts |
| Horse | squares: two swings in turn; triangle: 99. An attack of a rider never has a wave of its own |

### Checked

| Check | Result |
|---|---|
| `check.py` | 0 faults. Joins at most 0.6° |
| `move_flow_test`, `check_flow.py` | the start of an attack in the first frames of a jump 85° (stock 78°); all other steps at most 29° |
| the same with a gauge of 3000 (scratch copy of the test) | the ring of the Musou closes several times, at most 25° a frame, which is her own turn |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults in four directions, with both sets of effects |
| `newchars_moves_test` | 1,293,631 checks, all passed |
| `guest_bullets_test` (all three ways, and with her own rows) | all passed |
| `slot42_test` in four builds with her files | all passed, officer 46 is ready |
| Moves of Sun Wukong, Jiang Wei, Da Qiao (both sets) and of Lu Bu's halberd, waves of the first three, written again with the changed tools | the same bytes |
| `body_file_test` | the three bodies and the four orbs load |
| `cloth_run_test` | **not run on these bodies.** Hair and cloth are only checked by the way they are written, which is that of Orochi X |

**Can look wrong:** an orb goes up to 230 units in one frame in the fastest turns, as in the source, so its trail can have corners. The pillar is pale blue, as in the source, not dark; it hits only to 100, as in the source. The triangle in the run ends a little behind the place where it began, as in the source. The orbs beside her while she is hurt, falls or rides are our own idea.

## 14. Kiyomori Taira

Officer 47. Tables: `tools/newchars/kiyomori.py`. Everything comes from WO3U alone. Extras: Warriors Orochi 2 (English voice) and WOZ (true effects); the Japanese voice is WO3U's own (guest_voices.md, 8). Built and tested offline with the game's own code; **not yet seen in the game**. Commands: as for Sun Wukong (12), with `kiyomori` and `kiyomori-dw6`.

### Host: Dian Wei (1)

A big man with a heavy step and limbs of nearly the same length. Hurt, falls and the clips of the other officer in a throw are his. What the game does for the motion set or the weapon group of Dian Wei does not apply: Kiyomori has numbers of his own. He stands on high clogs: his toe is 9 above the ground, that of Dian Wei 2. `soles` in the table lifts the clips that stay from the host, so the clogs do not sink in.

### Body, weapons

| | Entry | Note |
|---|---|---|
| Outfits 1 and 2 | body 8062, colours 8622 (gold, white beard), 8623 (dead grey, red) | two real colours |
| Outfit dw7 / dw8 | 8063 + 8624 (red demon) / 8064 + 8625 (dark, tall hat) | the other two bodies of WO3U, on the free places |
| Weapons | 10615-10618 | Malevolence, Subterfuge, Iniquity, Tyranny (mythic) |
| Moves | 6908, second part 7231 (Musou, dash, air) | |

### The beads move by themselves

The weapon is a string of giant beads with 13 joints. The source has clips for the string alone: a long loop, a closed ring, a whip. They run beside the clips of the body.

- **Which clip goes with which attack** is in the table `BEADS`. All others have the first one, the long loop.
- **The models keep the 13 joints** and `moves.bin` has their tracks, in the place where Sun Wukong has those of his staff (12). All four strings have the same skeleton. The first joint is the place in the hand and stays; all twelve others are animated.
- **Between two clips** the joints blend with the same weight as the body.
- **The blow does not follow them.** The box is fixed to the hand: 160 long, 50 high, 100 wide. This is why the wide circles have waves of their own (`SPIN`, `CIRCLE`), which hit up to 250-280 round him. Without them a bead would go through an enemy without a hit.

### The way in the squares

| | Per hit |
|---|---|
| **Kiyomori** | 4.0-5.6 units a frame |
| Officers of DW6 | 2.0-4.8 |

N2, N3 and N6 stand nearly still in the source. `SPEC.stride` gives them the missing way.

### Moves

| DW6 | Source |
|---|---|
| Squares N1-N6 | N1-N5, then the first blow of C2 |
| N7-N9 | N2, N3, then his last blow: the beads come down and the ground breaks |
| Highest rank | N4, N5 with the blow of C2, N2 in turn |
| C2, C4 (ground breaks), C5, C6 (dark soul from the hand) | his own |
| C3 | the string goes round him, then the ground breaks. A second press puts one more blow in between |
| Triangle alone, four stages | C2, the slow soul, C4, the turn of C3. Held: a soul, stronger with each stage; at the top the storm |
| Run | square: 80. Triangle: he runs with the beads round him, then the ground breaks |
| Musou | goes forward with the beads far round him, for as long as the gauge lasts. Then he prays, the beads fly out, and the seal with its signs comes. The stick steers him all the way (bit 4 of byte +4, `MUSOU` in `fullset.py`): the first kit turned only in 1 of 30 frames, because his blows are waves (import_orochi.md 4.4) |
| Horse | squares: two swings in turn; triangle: 114. An attack of a rider never has a wave of its own |

### Checked

| Check | Result |
|---|---|
| `check.py` | five notes, all seen and accepted: a foot 7 deep in the dive (`0x167`), the end of a wind-up (`0x153`), the press of the clash (stock has it too), and the two joins into the third blow of C3 (59° and 19°), which the game blends |
| `move_flow_test`, `check_flow.py` | squares, triangles, Musou, horse: at most 25°. Landing 26-31°. The start of an attack in the first frames of a jump is larger, as with Da Ji |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults in four directions, with both sets of effects |
| `newchars_moves_test` | 1,405,803 checks, all passed |
| `guest_bullets_test` (both ways, and with his own rows) | all passed |
| `slot42_test` in four builds with his files | all passed, officer 47 is ready |
| `mythic_weapons_test` with his files | all passed, his mythic weapon is Tyranny |
| Moves and waves of Sun Wukong and Da Ji, moves of Jiang Wei, Da Qiao (both sets) and of Lu Bu's halberd, waves of Jiang Wei and Da Qiao, written again with the changed tools | the same bytes |
| `body_file_test` | the three bodies and the four strings load |
| `cloth_run_test` | **not run on these bodies.** Hair, beard and cloth are only checked by the way they are written, which is that of Orochi X |

**Can look wrong:** the beads take their pose from the source, not from physics, so they can go through the ground, a wall or a large enemy. While he is hurt, falls or rides, the string stays the long loop. The trail starts at the hand and is straight, the string is not. Without Musou Orochi Z the seal at the end of the Musou is a red beam that is gone after about 25 frames; its blow goes on for 50.

## 15. Tadakatsu Honda

Officer 49, the first one in `save_guests2.dat`. Tables: `tools/newchars/tadakatsu.py`. Everything comes from WO3U alone. Extras: Warriors Orochi 2 (English voice) and WOZ (true effects); the Japanese voice is WO3U's own (guest_voices.md, 8). Built and tested offline with the game's own code; **not yet seen in the game**. Commands: as for Sun Wukong (12), with `tadakatsu` and `tadakatsu-dw6`.

**Why he was parked, and why he works now.** `import_orochi.md` names two hard points: joins of 30-35 degrees between his moves, and too few free bullet rows. The builder closes joins since Jiang Wei (`blend`, `after`), and each added officer has bullet rows of his own (`guest_bullets.md`). Nothing else was in the way: body, moves, spears and voice are all in sources that can be read.

### Host: Lu Bu (16)

A tall man with one long weapon. The limbs differ by at most 3.6 units, by 1.5 on average. The older plan was Zhao Yun: his stance is nearer (21 degrees instead of 36), but his limbs are up to 6.1 units shorter, and the stance is replaced anyway. Lu Bu's own weapon has two halves. `regrip` puts the spear into the right hand in the clips that stay.

### Body, weapons

| | Entry | Note |
|---|---|---|
| Outfits 1 and 2 | body 7992, colours 8496 (dark blue), 8497 (red) | the classic design with antlers and prayer beads |
| Outfit dw7 / dw8 | 7991 + 8494 (silver) / 7990 + 8495 (gold, white antlers) | the other two bodies of WO3U, on the free places |
| Weapons | 10475-10478 | Great Spear, Tiger Slayer, War Trident, Tonbo-giri (mythic, a larger spear) |
| Moves | 6873, second part 7196 (Musou, dash, air) | |

The spear hits from 60 behind the hand to 305 in front of it.

### The way in the squares

| | Per hit |
|---|---|
| **Tadakatsu** | 4.0-7.7 units a frame, 4.6 on average |
| Officers of DW6 | 2.0-4.8 |

### Moves

| DW6 | Source |
|---|---|
| Squares N1-N5 | N1-N5 |
| N6-N9 | N4, N5 again (so does the source), the first sweep of C4, his last blow |
| Highest rank | the two sweeps of C4, N4 and N5 in turn |
| C2 | his own C2 and its two further blows (`0x1DF`, `0x1EB`, `0x1EC`), each by a press of triangle |
| C5 (the air bursts), C6 (a leap, the ground breaks) | his own C5, the second blow of C2 |
| C3 | two sweeps, then a leap. The ground breaks |
| C4 | the whole rush of the source: he drives the spear into the ground, a wide sweep follows by itself (`0x1E2`, `0x1E3`), then each press of triangle gives one more (`0x1E6` to `0x1E8`), the last one the twirl (`0x1E9`), and he strikes the ground by himself (`0x1EA`). About 6 seconds. All of it works at every Renbu rank |
| Triangle alone, four stages | C2, its last two blows, C5, the thrust of C1. Held: the spin over his head, then the ground breaks (last stage) or the thrust of C1 |
| Run | square: his own running blow. Triangle: a charge behind the lowered spear, then a wide sweep |
| Air | square: his own air blow. Triangle: he comes down and plants the spear in the ground |
| Musou | two wide swings that go on into each other, 5 units a frame forward, for as long as the gauge lasts. Then he turns the spear, leaps, and the ground breaks |
| Horse | squares: two swings in turn; triangle: a double swing. An attack of a rider never has a wave of its own |

In `0x185` the ring begins in its second round (frame 77), and `0x186` begins in the pose of that cut. Without both, each round had a step of 34 degrees in the hips.

### Name plate

The names of DW6 have no small `d` and `t`. `STROKES` in `art.py` makes the `d` from an `a` and the `t` from an `i`. A stroke may leave the box of the letter now; letters without such a stroke stay as they were.

### Second save file

`slot42_test` checks it with officer 49: it is made by the first save, read again, and tied to `save.dat` by its checksum. When it is missing (an old backup) or damaged, he starts fresh. When it belongs to another `save.dat`, he keeps his record, but the numbers of selected officers in it are dropped. Officers 41-48 keep everything in each case, and the next save writes a whole file. When he is switched off, his record goes through unchanged. **Never run in the game.**

### Checked

| Check | Result |
|---|---|
| `check.py` | eight notes, all seen and accepted: feet 3 deep when he kneels after the leap (`0x1C0`, `0x1C1`), 1.5 in `0x1A2`, a wind-up, and the joins into the second blows of C3 and C4, which the game blends. With the full C2 and C4: joins of 12-21°, only the end of the twirl (`0x1E9` to `0x1EA`) turns 68°, in the middle of a spin whose own frames turn 62-99° |
| `move_flow_test`, `check_flow.py` | squares, triangles, Musou: at most 25°. Triangle tapped every 4, 8, 12, 20 or 30 ticks: the full C2 and C4 play to their end each time. Landing 29-56°, a new start of an attack on the horse 30-42°. The start of an attack in the first frames of a jump is larger (45-76°), as with Kiyomori |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults in four directions, with both sets of effects |
| `newchars_moves_test` | all passed. The test got a third table: C3 and C4 have a second blow that needs no press (`0x1E0` `0x1E1`, `0x1E2` `0x1E3`), so C4-C6 lie on other slots than with the others |
| `guest_bullets_test` (both ways, and with his own rows) | all passed |
| `slot42_test` in four builds with his files | all passed, officer 49 is ready, `save_guests2.dat` as above |
| `mythic_weapons_test` with his files | all passed, his mythic weapon is Tonbo-giri. The test folder needs his `ui/skill_tree.bin`: without it he stays locked and the test passes without him |
| Moves and waves of Jiang Wei, Da Qiao, Sun Wukong, Da Ji and Kiyomori, moves of the two moveset sets, written again with the changed tools | the same bytes |
| `station_e.lzp`, `charasel_e.lzp`, `name_e.lzp`, `skill_tree.bin` against the files with Kiyomori | only his own cells and his own row are new |
| Effect files against those with Kiyomori, effect by effect | only slots 106 and 122 are new, all textures are kept |
| `body_file_test` | the three bodies and the four spears load |
| `cloth_run_test` | **not run on these bodies**, so how the cloth swings is not known. Checked without it: each body has the cloth and the string of the source (outfits 1 and 2: 18 and 6 points on the hip; dw7 and dw8: 12 and 6), and their seams are closed at rest and in his moves. The rest of the armour is stiff, as in the source |
| `extra_outfits_test` | not run with him (it opens Direct3D) |

`mythic_cards.py` needs `--textures` with **all** installed 2x textures. With the folder of the kit alone it draws the cards of the other officers again from the small pictures.

**Can look wrong:** the antlers and the long spear can go through walls, the ground or large enemies. His feet are 3 units deep for a moment when he kneels after a leap. Without Musou Orochi Z his waves have effects of DW6.

## 16. Keiji Maeda

Officer 50, the second one in `save_guests2.dat`, and the last cell of the strips on `station_e`. Tables: `tools/newchars/keiji.py`. Everything comes from WO3U alone. Extras: Warriors Orochi 2 (English voice) and WOZ (true effects); the Japanese voice is WO3U's own (guest_voices.md, 8). Built and tested offline with the game's own code; **not yet seen in the game**. Commands: as for Sun Wukong (12), with `keiji` and `keiji-dw6`.

**His number is 66.** Portrait 1086 + 6n, page 207 + 6n, cards 3132 + 4n, moves 6792 + n and 7115 + n, weapons 10151 + 4n. A first version took n = 65 and had the moves and the cross spear of Yukimura Sanada: his bodies have numbers of their own, so nothing looked wrong until the portrait was drawn. **Look at the face and the weapon of every new character before the moves are studied.** Second proof for 66: the lengths of his clips are those of his own file in WOZ (entry 1737) plus two frames.

### Host: Lu Bu (16)

A tall man with one long weapon, whose limbs are the nearest ones, and the tree of the strongest fighter. The text of lines without a voice comes from Zhang Fei (12): both like a brawl.

### Body, weapons

| | Entry | Note |
|---|---|---|
| Outfits 1 and 2 | body 7960, colours 8436 (red, fair hair), 8437 (grey and green, dark red hair) | |
| Outfit dw7 / dw8 | body 7959, colours 8434 / 8435 | the design of WO3U with the fur collar, in its two colours. These pages have 1024 x 1024 points |
| Weapons | 10415-10418 | Double Pike, Snake Tongue, Ogre Horn, Divine Mandible (mythic, a larger one) |
| Moves | 6858, second part 7181 (Musou, dash, air) | |

### The way in the squares

| | Per hit |
|---|---|
| **Keiji** | 3.9-7.3 units a frame |
| Officers of DW6 | 2.0-4.8 |

### Moves

Every charge combo is whole, at every Renbu rank: each press of triangle gives the next part, and a press behind the last one starts nothing.

| DW6 | Source |
|---|---|
| Squares N1-N7 | N1-N7 |
| N8, N9 | the last blow of his short chain (a deep sweep); that of his long one: he whirls, leaps and strikes the ground, with a wave |
| Highest rank | a blow out of the crouch, then N5 and N6 in turn, the endless pair of the source, every second time with the deep sweep |
| Triangle alone | C1 in three parts (`0x154` to `0x156`): over his head, round and round, then he throws the pike up and plants it |
| C2 | three parts (`0x1DF` to `0x1E1`): up, a sweep out of the knees, a blow with a wave |
| C3 | three parts (`0x1E2` to `0x1E4`): over the shoulder, he whirls ahead, a leap into the ground |
| C4 | the pike whirls round him, up to four times (`0x1E5` to `0x1E8`). Without a further press the last wide blow follows by itself (`0x1E9`) |
| C5 | one part (`0x1EA`): over his head and into the ground |
| C6 | the source has none. Its second attack behind the third square, then the stamp of the Musou that waits (`0x1EB`, `0x1EC`) |
| Held triangle | the leap of C3 |
| Run | square: his own running blow. Triangle: he whirls the pike overhead, leaps and strikes the ground, with a wave |
| Air | square: his own air blow. Triangle: he comes down and plants the pike in the ground |
| Musou | the two whirls of the source, where he stands, and N5 and N6, where he strides ahead, in turn, for as long as the gauge lasts. The stick turns him all the time. Then he leaps, and the ground breaks |
| Horse | squares: one swing, then his endless pair; triangle: a wide swing. An attack of a rider never has a wave of its own |

- The source keeps him in one place in the Musou, the player moves him there. DW6 only turns him, so the strides are ours: 2 units a frame over a whole round.
- Between C4's round and its end the game plays the clip to its end first. So the clips of the rounds end at their cut (`Clip(..., True)`), or he would go back to the stance in between.
- In a ring of the Musou the game goes `0x185`, `0x187` to `0x18D`, `0x191`, `0x185`. `0x186` is not played.
- On the horse `0x182` and `0x183` go on into each other for as long as he presses. `0x182` also comes behind `0x181`, so `0x181` has to be cut in the pose in which `0x183` is.

### Name plate

No name of DW6 has a small `j`. `STROKES` makes it from the `i` of "Orochi" with a tail.

### Checked

| Check | Result |
|---|---|
| `check.py` | four notes, all seen and accepted: feet 7-8.5 deep when he lands and kneels (`check.py` names the frames), the join into `0x186` (83°, never played), and a wind-up of 69° as with Tadakatsu |
| `move_flow_test`, `check_flow.py` | squares, triangles, Musou: at most 25°, with one of 31° out of the fast fourth-rank blow. Landing and the first frames of a jump 45-89°, a new start on the horse 27-37°, as with the others |
| `attack_bullets_test`, `bullet_effects_test` | 0 faults, with both sets of effects |
| `newchars_moves_test` | all passed. Triangle pressed again and again plays each charge combo to its end at every rank, and nothing behind it |
| `guest_bullets_test` (both ways, and with his own rows) | all passed |
| `slot42_test` in four builds with his files | all passed, officer 50 is ready, `save_guests2.dat` with him alone, with one of the first file, and beside Tadakatsu. **The number of real officers in this test (`kReal`) and its bit masks have to grow with every new officer**, or it passes without ever loading the new one |
| `mythic_weapons_test` with his files | all passed, his mythic weapon is Divine Mandible |
| `guest_voices_test` | all passed |
| Moves and waves of the other officers and of the two moveset sets, written again with the changed tools | the same bytes |
| `station_e.lzp`, `charasel_e.lzp`, `name_e.lzp`, `skill_tree.bin` against the installed files | only his own cells and his own row are new |
| Effect files against the installed ones, effect by effect | only slots 141 and 275 are new, all textures are kept |
| `body_file_test` | the three bodies and the four weapons load |
| `cloth_run_test` | **not run on these bodies**, so how the cloth and the hair swing is not known. Checked without it: each body has the cloths and the strings of the source (outfits 1 and 2: 12, 25 and 20 points, strings of 3, 8 and 8; dw7 and dw8: 21 and 12, a string of 5), and their seams are closed at rest and in his moves |
| `extra_outfits_test` | not run with him (it opens Direct3D) |

**Can look wrong:** the long pike can go through walls, the ground or large enemies. In the whirls of the Musou his feet stand while he turns. His feet are 7 to 8.5 units deep for a moment when he lands. Without Musou Orochi Z his waves have effects of DW6.

## 17. Jiang Wei and Da Qiao from Warriors Orochi 3 Ultimate alone?

Study of 2026-12-26, for dropping Musou Orochi Z (WOZ) as a requirement. Nothing is built. Clips were compared joint by joint over their whole length; the number is the mean difference in degrees. As a control the same comparison finds every clip of Tadakatsu again between WOZ and WO3U, at 2-5° (worst 10°).

**Short answer: yes, both can be made from Warriors Orochi 3 Ultimate alone. But they get other moves than now, not the same ones from another game.** [high for the numbers, med for how good it will feel]

| | Jiang Wei | Da Qiao |
|---|---|---|
| Moves in WO3U | 6836, second part 7159 | 6835, second part 7158 |
| Against his or her moves in WOZ | nearest clip 35-77° away: a different set | a different set |
| Against Dynasty Warriors 8 | squares and triangles 42-60° away. Only the Musou clips are the same (200-207, 0.8-3.1°); clip 125 is near DW8's 219 (11.7°) | only the Musou clips are the same (200-205 = DW8's 205-210, 2-13°) |
| What is there | six squares (080, 081, 082, 083, 085, 087), C1-C6, run, air, horse, Musou, dash | the same kinds: six squares, C1-C6 and the rest |
| Weapon | his trident, already used | **one large fan** (10323), not two small ones |
| Joins between the clips | 0.5-14° | at most 0.5° |

**What would be lost against the present versions:**

- **The nine-hit chain.** WO3U has six squares. The present kits make N7-N9 and the endless pair of the highest Renbu ranks from the WOZ clips. A way back into the chain must be built again, as it was for Da Qiao's staff (section 11).
- **Da Qiao's two fans and her throws.** Her WO3U moves are made for one large fan held in one hand. Xiao Qiao's pairs, which she carries now, do not fit them. She would need weapon 10323 and its three other ranks, one hand box, and no second fan.
- **All numbers made by hand**: hit windows, cuts, waves, joins and steps forward.

**Without any new work** Da Qiao already needs no WOZ: she then has the staff and the moves of Dynasty Warriors 8. Jiang Wei needs WOZ until such a kit is built.

## 18. Getting on a horse, and the victory scene (2026-12-26)

**Sinking through the horse.** All added officers but Meng Huo sank into the horse just before they sat on it (player report). In the stock clips 40 and 41 the hips end about 205 units above the ground; the saddle pose (44) is measured from the saddle, so its hips are at -6 to 5. `lead()` in `fullset.py` and `orochi_moves.py` led the end of the clip into the new saddle pose with the height of the hips, so the rider fell 206 units in the last 16 frames and jumped up when the game tied him to the horse. Now the pose is led as before, but the hips keep the height of the stock clip and only get the difference between the old and the new pose. The same fault was in 32 (the end of a climb, 118 units), 42 (getting off, up to 35, Kiyomori 110) and 168 (roll, 17-22). `check.py` compares the heights now; turns alone had not shown it. [high; offline]

**Victory scene.** Slot 3C, then 3D as a loop. The camera is the host's (`camera/wlview.bin`, movesets.md section 7) and follows the host's way over the ground. The first versions stood at one place and went back to the fighting stance after a short move: Kiyomori left the picture, Jiang Wei was half outside, Keiji and Tadakatsu were 94 units off. Now `Walk(n)` walks in with the officer's own steps, `way=ENDS` puts the end of the scene where the host's ends (`TRACK` for Jiang Wei: Zhao Yun's camera comes very near), and every scene ends in a pose that the source holds: clip 62 of Warriors Orochi 3 (175 frames), clip 38 of Musou Orochi Z (179 frames), the planted weapon (207, 209-210).

| Officer | Scene |
|---|---|
| Keiji | walks in, throws the pike up, stamps it on the ground, roars |
| Tadakatsu | walks in, turns the spear over his head, stands it beside him |
| Kiyomori | walks in, the beads fly around him, he folds his hands |
| Wukong | a flip, the staff, his pose |
| Da Ji | a turn, a kick, a hand at her chin |
| Da Qiao | dances, holds up a fan |
| Jiang Wei | turns the spear, rests it on his shoulder |
| Orochi, Orochi X | as before: walks in and points |

The horizontal distance from the hips to the point the camera looks at is 27 to 40 units on average (stock officers with their own camera: 15 to 39). The defeat scenes (3E, 3F) are the host's and were in the picture before. Not seen in the game yet.

## 19. Without the PlayStation 2 disc (2026-12-26)

The added officers and the moveset sets need no PS2 content: `[Content] ps2_content` may be 0 and nothing of the PS2 disc has to be there. **Offline tests only, not yet played.** Meng Huo and the Empires effects still need it: `menghuo_kit.py` and `effects_ps3.py` start from tables that the PS2 content installs.

| Who | Games, all on Steam unless noted |
|---|---|
| Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu, Keiji | Warriors Orochi 3 Ultimate. Stand-in effects, no spoken lines; voices and true effects need Warriors Orochi 2 and Musou Orochi Z as before |
| Da Qiao | Dynasty Warriors 8 and Warriors Orochi 3 Ultimate. She fights with the staff; the fans need Musou Orochi Z |
| Jiang Wei | the same two **and Musou Orochi Z**, where his moves are from. This has nothing to do with the PS2 disc: a table of moves from Dynasty Warriors 8, as Da Qiao has with `daqiao_staff.py`, would lift it |

### What depended on it

Lines as of 2026-12-26.

| Dependency | Where | Why | Now |
|---|---|---|---|
| The gate | `slot42.cpp:468` before, `InstallSlot42`: `!Ps2ContentActive()`; now `:483` | the hooks below are installed by `ps2content.cpp` | `InstallOfficerSites` (`ps2content.cpp:2457`): already there with the PS2 content, else it puts in only `kOfficerSites` |
| Saves | `ps2content.cpp:707`, `:817`: D-SAVER `0x610830`, D-SAVEW `0x610880`, K-STORE1-5; `:1134`-`:1160` | `save_guests.dat` is read, filled and written together with `save.dat`; both detours did nothing while the PS2 content was off | the same hooks; without the PS2 content only the officers' half runs and no `save_ps2.dat` is written |
| Unit types 41 and up of stock battles | `:701` K-SCNFILE `0x429D4A` calls `Slot42FixScenario` | an added officer has the number of somebody in many battles | the same hook, which passes every file of the archive through |
| Victory camera | `:811` C-WINCAM `0x422EC7` | motion sets from 65 on are outside the game's table and got camera 0 | the same cave: the stand-in's camera. The PS2 cameras 28-33 are only used when `camera/wlview.bin` has them |
| List of named characters | `:810` C-NAMEDCAP `0x428AA6` | 10 places without a bound in the game, and `slot42_content.inc:116` lets higher numbers in | the same cave |
| Checks for null | `:750`, `:772`, `:756`, `:762`: C-PLAYERREC, C-EFFECTID, K-MOTIONBIND, K-SQUADSPAWN | found with PS2 battles; probably not needed on stock maps, but nobody has played the officers without them | the same four |
| The launcher | `catalogue.json` `needs_entries`, `mgr_mods.py` `Mod.ps2` | followed the gate | lifted. An older `dinput8.dll` without the PS2 content is told from a new one by a log line in it (`NO_PS2_MARK`) |

### What did not depend on it

| Piece | Why not |
|---|---|
| Converters (`officer.py`, `kit.py`, `art.py`, `orochi_kit.py`, `orochi_art.py`, `orochi_effects.py`) | they read the stock files of the player's PC game (`base.pc_mods`, `base.pc_bodies`). Menu sheets and effect banks come from the installed mods when there are any, else from the archive |
| `ui/station_e.lzp` | the PS2 content has the textures 39 and 40. Without it `art.py` puts two empty 4x4 ones in their places, so the officers' sheets stay 41-44 |
| `common/unittype.bin` | the rows of the officers are made in memory from the stand-in's, and no stand-in is one of the six PS2 officers |
| `BulletData.bin`, `WeaponData.bin`, `WeaponModelData.bin` | as long as the stock files; own rows are added in memory (`guest_bullets.cpp`, `slot42_weapons.h`) |
| Voices | `slot42_voice.cpp` takes the end of whichever voice bank is loaded; own voices have the numbers from 8000 on |
| `movesets.cpp`, `mythic_weapons.cpp`, `king_horses.cpp`, `evolved_aura.cpp`, `extra_outfits.cpp` | no question about the PS2 content in them |
| Musou rows, scenarios 51-63, movies, music, Free Mode list, `ps2hits.cpp`, `roster.cpp`'s starters | belong to the six PS2 officers and stay as the game has them. `roster.cpp` installs its save hooks always |

With `ps2_content` 1 or 2 (test stages), or 3 on an exe that does not match, the officers stay locked as before: some of the places may be taken then.

### Later changes of the install

Read from the code and tried with made-up records only, not with a real install.

- PS2 content added later: the menu sheets are other files then, so each officer is converted once more. That needs their games again; without them they are switched off, with a message.
- PS2 content removed: an officer stays only if there is a kept build for the sheets of the PC game (`leave_with_ps2`), else they go with it as before.

### Checked

| Check | Result |
|---|---|
| `slot42_test` with `/DDW6OV_TEST_NO_PS2` (the real `ps2content.cpp`, `ps2_content=0`, no PS2 battles) | every part passed in all 73 runs: each choice of officers the other builds have, saves, stock battles, lists, voices, sets. Reading, writing and copying the save goes through the hooked places of the exe. `slot42_no_ps2_test.inc` runs the camera, the named list and the scenario hook in the exe, and sees that places of the PS2 stories keep their bytes and no `save_ps2.dat` appears. The officers' files in it are those of the author's install, which were drawn over the PS2 content's menu sheets |
| `slot42_test` as before, with the PS2 content | every part passed (73 runs) |
| The same with 16 officers (`/DDW6OV_TEST_GUESTS` too) | all 14 runs passed |
| `mythic_weapons_test` | 217,666 checks passed |
| `installer_test` | passed, with `without_ps2`: who can be installed, an older overhaul, who stays when the PS2 content goes |
| Da Ji by the installer (`dw6manager.py mods --mods daji`) into a folder with only the stock game files and `dinput8.dll`, with Warriors Orochi 3 Ultimate alone | installed; `station_e.lzp` has 45 textures (39 and 40 empty), `skill_tree.bin` 50 rows, `[Content] daji=1`. 20 of her 21 files are byte for byte those of the author's install; `chara46.lzp`, her menu pack, differs (343,385 bytes against 342,264; the cause was not looked into). Switching her off and on again with the real `dinput8.dll` in place also works; off leaves only `mods/ui/skill_tree.bin`, which stays by design. The other officers use the same steps and were not run this way |
| **Not run by any test** | the four checks for null, and everything on the screen |
