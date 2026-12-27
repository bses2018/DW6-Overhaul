# Orochi's own effects

The pictures of Orochi's shock waves, balls and bolts. Before this work his bullets used DW6 effects in white, blue and pink. Now there are two sets for the same ten effect slots:

- **real**: the effects that his attacks name in Musou Orochi Z (the PC game "WOZ"), converted.
- **demonic**: parts of DW6 alone, in black, crimson and dark violet. It needs no other game.

Tool: `tools/woz/orochi_effects.py`. It writes only the five files `effect/efffix.bin`, `effg1eidx.bin`, `effg1e.bin`, `effg1tidx.bin`, `effg1t.bin`. The moves and the bullet rows belong to `tools/wo3u/orochi_bullets.py` (import_orochi.md).

**State:** the first version was played on 2026-12-25. The circles stood upright like a disc, and the effects were too low. Section 8 has the cause and the repair. The repaired version was tested outside the game only; it was not seen in the game yet.

## 1. Order and use

```
python -I tools/woz/orochi_effects.py real    <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
python -I tools/woz/orochi_effects.py demonic -                       <installed mods> <extracted/pc> <out folder>
python -I tools/woz/orochi_effects.py chosen  <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
python -I tools/woz/orochi_effects.py check   <mods> <extracted/pc>
```

**Run it last**, after the PS2 kits, `effects_ps3.py` and `menghuo_kit.py`. Those layers write whole files, so a later run of one of them removes this one. `check` then says so; run the tool again. It can run on its own result, also with the other set. It stops if a slot is in use by something else.

The effects and the bullet rows need each other: rows without the effects show nothing, effects without the rows are never called.

## 2. The slots

| Row | Move | Slot | Byte +0x51 | Effect of WOZ | Copies |
|---|---|---|---|---|---|
| 20 | C1a, triangle in the air | 144 | 20 | 301 | 3 |
| 21 | C1b | 146 | 22 | 218 | 2 |
| 22 | C1c, six shots | 148 | 24 | 247 | 8 |
| 23 | C2a | 150 | 26 | 192 | 2 |
| 24 | C3a | 151 | 27 | 213 | 2 |
| 25 | C3b, N2 | 152 | 28 | 299 | 4 |
| 26 | C4c | 162 | 38 | 193 | 2 |
| 27 | N9 | 164 | 40 | 300 | 2 |
| 29 | triangle in a run, last blow of the Musou | 230 | 106 | 297 | 2 |
| 30 | circle of the Musou | 231 | 107 | 301, size 0.9 | 4 |

The class word in `efffix.bin` is 0 for all ten.

**Rules for the bullet rows**

- **Flag bit 18 must be set.** 0x4FC1B0 then attaches the effect to the bullet (`FUN_0057FC30`, list of 100), and the end of the bullet stops it (`FUN_0057FD60`, `FUN_006303F0`). These effects run until they are stopped. Without the bit they never end.
- **Flag bit 9 must be set** in the rows that lie still (20, 23, 25, 26, 29, 30). Without it the effect stands upright: section 8. `guest_bullets.pack()` refuses such a row.
- **Scale +0x52 must be 10 (1.0).** The byte does nothing for the real set, and changes only some layers of the demonic set. Measured with scale 1.0 and 0.5 through 0x58D790, which the attached path calls too: DW6 writes the scale into the emitter; a sprite follows it only if its size curve reads that value. The curves of these WOZ effects do not. For another size, change `size` in the table `REAL`: it is written into the sprites.
- **Bit 0 (start on the ground):** rows 1169, 117E, 1167, 1184 and 1183 have it in WOZ too. 1182 (C4c) does not: there the ring starts at the hips. In DW6 a ring must start on the ground to hit, so its effect is lifted by 196 instead. That is the height of his hips in frame 30 of C4c, when the ring starts: he is in a leap. (The first version had 139, about their height at rest.)
- **Lift of 20:** WOZ puts a bullet of the ground 20 units above it (the constant at 0x6CE418), DW6 exactly on it. So the effects 144, 150, 152, 230 and 231 are lifted by 20, in both sets.

### Orochi X

`orochi_effects.py orochix` writes five more, from the effects that his attacks name in WOZ. His other bullets show Orochi's 144, 151 and 230. The two runs do not touch each other's slots and can come in any order; `check` names both.

| Slot | Effect of WOZ | Move | What it looks like | Copies |
|---|---|---|---|---|
| 99 | 414 | held triangle | red ray along the ground, about 400 units, cracks | 3 |
| 102 | 415 | Musou | black shell round a red dome; radius about 255 in the source, here 1.6 times that, because it hits to 450 | 3 |
| 105 | 421 | N2, triangle | small dark dome with a red core, seen from its frame 8 to 34; 1.7 times the source, because it hits to 180 | 8 |
| 107 | 423 | N3, triangle; end of the Musou | pillar of dark blood, lit and cracked circle of 450, lightning | 3 |
| 112 | 160 | N2, the square | burst with smoke | 2 |

- The slots lie below 124, so a bullet row cannot name them; the head of his `bullets.bin` does (guest_bullets.md, "Low effect slots"). They have the count 0 in the stock file and an empty record.
- **Colour:** the source is orange and pink in places. The light layers keep 0.2 of their green and blue; the dark (subtracting) layers take 0.75 of the red, so they leave black with a little red.
- Nine new textures, 524,000 bytes. Forms and times are those of WOZ: both ran in their own game's effect code with the same number of particles and the same last frame.
- **Without Musou Orochi Z:** `orochix-demonic` fills the same five slots from parts of DW6, in crimson and black: a ground wave for the ray (235), domes (239, seven times its size for the Musou), a dark burst (192), ring and lightning (286, 181). Tested in the same way, 0 faults in four directions.
- Three of his bullets show effects of Orochi (144, 151, 230). If the files do not have those, each run writes Orochi's set too, so he also works alone.
- The pillar starts once per attack: its three later pictures renew the first one (guest_bullets.md, "A picture that goes on").

### Sun Wukong

`orochi_effects.py wukong` writes four, `wukong-dw6` the same four from parts of DW6 alone. His ball shows Orochi's 164; if the files do not have it, the run writes Orochi's set too.

| Slot | Effect of WOZ | Where | From DW6 alone |
|---|---|---|---|
| 113 | 430, 46 lower | the cloud under his feet, without an end | effect 154 twice, with a soft round texture (63) |
| 23 | 426 | it bursts when he lands | effect 192, white |
| 27 | 145 | C5, a ring of light | effect 206, light blue |
| 29 | 418 | end of the Musou, pillars of light | effects 206 and 181, jade green |

### Da Ji

`orochi_effects.py daji` writes three, `daji-dw6` the same three from parts of DW6 alone. None of her bullets shows an effect of another officer.

| Slot | Effect of WOZ | Where | From DW6 alone |
|---|---|---|---|
| 31 | 144, 20 higher | C1, a pillar of blue light round her | effects 206 and 181, blue and violet |
| 34 | 212, size 2.2 | C6 and the four shots from the air, a ball of fire | effect 254, red |
| 40 | 117, 20 higher, size 0.55 | a shot bursts; triangle in the air; end of the Musou | effects 192 and 181, red |

Without a change of colour the fire was orange and the embers were salmon pink. As for Orochi X, the light layers keep only a part of their green and blue: 0.5 and 0.2.

15 stock effects have a curve of the kind 16, which the strict check refused; it takes the highest kind as a parameter now (`last_op`).

### Kiyomori

`orochi_effects.py kiyomori` writes three, `kiyomori-dw6` the same three from parts of DW6 alone. The circle of his Musou shows Orochi's 231; if the files do not have it, the run writes Orochi's set too.

| Slot | Effect of WOZ | Where | From DW6 alone |
|---|---|---|---|
| 51 | 216, size 2.6 | C1, C6 and the held triangle, a dark violet soul with black smoke | effect 253, violet |
| 52 | 299, size 1.5 | the ground breaks, with a black crown | effects 286 and 192, violet, red and black |
| 101 | 306, size 1.3 | end of the Musou, signs of a prayer and a pillar | effects 206 and 181, violet and red |

The rows of WOZ itself name only a small orange spark (75) and a white burst (180) for him, and the rows of WO3U name effects that cannot be read. So these three are chosen by their look, not by a table. The light layers of 299 and 306 are violet (`NIGHT`): red and orange in the source.

### Tadakatsu

`orochi_effects.py tadakatsu` writes two, `tadakatsu-dw6` the same two from parts of DW6 alone.

| Slot | Effect of WOZ | Where | From DW6 alone |
|---|---|---|---|
| 106 | 180, size 1.7 | the spear hits the ground: a golden blast with stones and a cracked ring | effect 192, gold and white, size 2.1 |
| 122 | 149, size 1.7 | the air that a swing or the charge pushes away, grey | effect 192, gold and white, size 1.4 |

He is a man, so nothing demonic. Of the four rows that WOZ names for him, three have no picture, and one has a small spark (75). So these two are chosen by their look. The light layers of 180 are violet in the source; here they have the colour `BRASS`.

### Keiji

`orochi_effects.py keiji` writes two and uses slot 122 of Tadakatsu too; `keiji-dw6` the same from parts of DW6 alone.

| Slot | Effect of WOZ | Where | From DW6 alone |
|---|---|---|---|
| 141 | 150, size 1.7 | the pike or his foot hits the ground: a wall of dust with a ring | effect 192, gold and white, size 2.1 |
| 275 | 118, size 1.5 | the end of the Musou, a golden burst | effects 286 and 192 |
| 122 | 149, shared | the air that a whirl pushes away | as with Tadakatsu |

A man too, so nothing demonic. The effects are chosen by their look. Slots 141 and 275 were the last free ones: a further officer has to share.

## 3. How the source names them [read from the code and the files]

`OROCHI_Z.exe` is not protected; it was only read and run in parts, never changed.

1. An attack of Orochi names a row of `Bullet.bt2` (source numbers 1167-1184, 1364).
2. Row +0x54 is the number of the picture. The maker is 0x42B290, which goes to 0x484F10.
3. Table 0x6FEE40 turns the picture into an effect; table 0x6FF980 holds flags. Bit 31 (0x489551, 0x48981B) tilts the effect with the ground in every frame.

| Row | 1167 | 1168 | 1169 | 116A | 116B | 117E | 117F | 1182 | 1183 | 1184 |
|---|---|---|---|---|---|---|---|---|---|---|
| Effect | 299 | 300 | 301 | 218 | 247 | 192 | 213 | 193 | 301 | 297 |

**Warriors Orochi 3 Ultimate** has the same rows with its own effects (row +0x74): 1167 and 117E 798, 1168 818, 1169 799, 116A 800, 116B and 1183 802, 117F 767, 1182 827, 1184 783, 1364 803. The files are archive 002, entries from about 11280 to 11891, magic `XF1G5200`. Their inner layout is another one, and the table from number to file was not found; the code section of that exe is encrypted and was not opened. So nothing is taken from this game.

## 4. The formats

| | WOZ | DW6 |
|---|---|---|
| Effects | `LINKDATA1` entry 2852: count 654, offsets, records | `effg1e.bin` with index, 291 records |
| Record | `XF1G7100`, size, 1, number of parts, offsets from +20 | `XF1G6100`, size, number of parts, offsets from +16 |
| Textures | entry 2851, `GT1G0500`, 106 pictures, DXT5 | `effg1t.bin`, `GT1G0500`, 122 pictures and one of the Empires layer |
| Picture bytes 4-7 | `11 11 01 00` | `11 11 21 00` |

The inner layout is the same. The converter writes the other header, clears element flag 0x40 where 0x100 is not set (as SM5MOD does for this engine version), and gives new texture numbers. 647 of the 654 records convert; 489, 490, 491, 496, 523, 524 and 525 are empty.

Offsets that the tool uses, in a record of DW6:

| Place | Content |
|---|---|
| part: header 0x54, +0x50 | number of children; each child has its own header of 0x54, then the definition |
| definition +0x08, +0x0C, +0x10 | number of emitters A, of emitters B, of sprites |
| definition +0x18, +0x1C, +0x20 | relative offsets of the three lists |
| emitter A +0x70 | relative offset of its place; the matrix is 0x10 behind it |
| sprite +0x04 | type; 3 is a nested definition at +0x130 |
| sprite +0x14 | relative offset of the material: +0x18 blend (1 adds, 3 subtracts), +0x1C texture, +0x20 colour ARGB, +0x24 and +0x28 size |

The matrix of a part or child is overwritten at run time, so a lift must go into the emitters.

**Proof:** the ten records ran in the effect code of WOZ (constructor 0x6386F0, loader 0x6388B0, update 0x6387B0, stop 0x638B80), and their converted form in the effect code of DW6 (0x62FA10, 0x6300F0, 0x630020, 0x6303F0). With the same random numbers, all ten have the same highest number of particles and the same last frame, and the drawn pictures look the same.

## 5. The slots are free

- Their count in the stock `efffix.bin` is 0, and no layer uses them (PS2 kits, Empires effects, Meng Huo).
- **Stock code:** all calls that make an effect, and all constants in 0x573000-0x59A000, were searched. 176 (0x57993D), 179 (0x57A0CA) and 280 (0x591F79) have count 0 as well, but stock code names them. **Do not use these three.** The other hits are no effects. For 230 and 231 (0xE6, 0xE7): 0x57A1F9, 0x57AD89 and 0x57B0A7 give the number to the sound function 0x599850; 0x4EEC4A, 0x4EF022 and 0x4F0786 replace character code 0xC2 in text code; 0x54045F and 0x59B4C1 are no calls of an effect. For 162 and 164: the function 0x5789A0 returns them, and 0x5756E9 and 0x5757D9 give them to the sound function too.
- **Shared bullets:** no row of the 16 `BulletData.bin` files at hand names one (stock, installed, every kit). The tool tests this on each run.
- **Our DLL:** no source file names one of the ten or tests the size or the content of the effect files. The Evolved lightning uses 171 (0xAB).
- **Own bullets of added officers** (their kits on disk, 2026-12-25; the row byte and the extra effect number were read): Da Qiao uses 203, 204, 253, 254; Jiang Wei 193, 221, 242, 249, 254; Orochi's stock pictures were 216, 222, 223, 250, 254.
- Still free after this: 141 and 275. Below 124 there are 17 more; who gets which: guest_bullets.md, "Plan for the officers of Warriors Orochi".

In the finished files only these ten records and counts differ from the installed ones. The first 123 textures and the second texture bank are unchanged.

## 6. Memory and particles

| | Real | Demonic | Limit |
|---|---|---|---|
| Effects / objects in the files | 256 / 1,079 | 256 / 1,079 | - |
| Effect pool, all effects of the installed mods with this set | 10,186,864 bytes | 10,613,104 bytes | 24 MB with our DLL, 12.5 MB stock |
| of that, these ten | 381,728 | 807,968 | |
| New textures | 20 (numbers 123-142), 1,352,000 bytes | none | no limit found; the table is sized from the file |
| Particles of one Musou circle | 21 | 106 | 4,096 sprites in a frame |
| All 31 copies at their highest moment together | 553 | 1,693 | 4,096 |

- The game takes the memory of an effect when it loads the files, not when it shows it. So the pool cannot run out in a battle because of these effects.
- During the Musou at most three circles are seen at one time (a new one every 40 frames, each gone after 97): about 63 particles, 318 in the demonic set. If the draw list is full, the game drops the farthest sprites (0x62EAC0).
- All 256 effects of the installed mods, with either set, load, run and stop in the game's own code (0 failures). The files have one set of effects for the PC and the PS2 content.
- The pool was calculated from the allocations of the loader, not measured in the game.

## 7. What is a choice, and what is open

- **Musou circle:** effect 301 is his ground circle of C1a. Row 1183, the hits of the Musou, names it in WOZ too (its attacks 212 and 213). In WOZ it starts at the scythe and at the right hand, in DW6 at the hips.
- **N9:** WOZ starts two balls, one at each weapon joint (joint mask 3), 80 units in front of the hips. DW6 has one, from the hips. The moves decide that (`orochi_bullets.py`).
- **C1c:** the bolts fly 40 units a frame, as in WO3U; WOZ has 20.
- **Scythe trail:** his bullets name none in WOZ (+0x2E is 0). The trail in DW6 is drawn by the game's own weapon code (import_orochi.md, "Trail and reach").
- **Glow on the hand, landing dust:** nothing in his rows names one. Not searched further in the motion data of WOZ, so they are open.
- **Slopes:** WOZ tilts the effects with the ground. In DW6 `FUN_0058deb0` tilts an effect to the ground when it starts, if bit 2 of its second word in `efffix.bin` is set. An attached effect gets the angles of its bullet in every frame after that, so its tilt is lost [read]. All flat circles of his are attached, so they stay level, like the attached rings of the stock game (for example 210 and 215, which have that bit). Free stock rings with the bit (for example 221) do tilt. On a steep slope a part of a circle can be hidden.
- **Demonic circle of the Musou:** it ends with its bullet, so it pulses every 40 frames. The real one fades over the next one.

**The author's choice (2026-12-25): `chosen`**, the real set with the ball of C3a (slot 151) from the demonic set. Only that record differs in content; the textures of the blue ball are left out, so later texture numbers move.

## 8. How an effect lies [read in both games, and reproduced]

**What DW6 does.** Each frame, 0x5843B0 calls `FUN_0057fb70` for every attached effect. It turns the effect by the angles of its bullet (+0x10 pitch, +0x14 yaw, +0x88 roll) and puts it at the place of the bullet. So the z axis of the effect is the direction of the bullet, and its y axis points up only if the pitch is 0.

The angles come from the direction that the spawner `FUN_0051e240` gives, also for a bullet that lies still (flag 8 only makes the speed 0):

| Flag of the row | Direction |
|---|---|
| 9 | where the officer looks |
| 10, 11 | the x axis, the z axis of the bone |
| none | from the place of the officer (his feet) to the starting point |

**The fault.** The rings and areas had none of the three flags. From his feet to his hips is straight up: pitch -90 degrees, so the flat circle stood upright, and half of it was in the ground. From a hand it leaned by about 70 degrees. The first offline pictures did not show it, because that test gave the effect no angles.

**Stock:** the attached rows on the ground have flag 9, with few exceptions (105, 106 and 178). No stock row has flags 8 and 9 together. In the spawner `FUN_0051e240` flag 9 is read in one place (0x51E5A7), and only for the direction, so the two do not disturb each other.

**What WOZ does.** Its spawner (0x40C890) takes the direction of a joint for the flag bits 21, 23 and 24, and else where the officer looks. So the converted effects are right as they are when DW6 gives them pitch 0. Its row bit 0 puts the bullet 20 units above the ground.

**The repair:** flag 9 in the rows 20, 23, 25, 26, 28, 29 and 30, and the lifts of section 2. Hits, reach and number of hits stay the same: the output of `tests/attack_bullets_test.cpp` is the same, line by line.

**The proof** is `tests/bullet_effects_test.cpp`. It plays his attacks with his joints, the real rows and the real effects through the game's own code: spawner, movement, start of the effect, matrix in each frame, particles, end. With the first version 124 effects fail; with the new one none, for the directions 0, 90, 180 and 270 degrees. The original ran in WOZ's own effect code, at the place and in the direction that WOZ gives it. Heights are above the ground, at the level of his feet; "lean" is the angle between a flat part and the ground.

| Effect | Move | WOZ: lean, height, mean | First version | Now | Reaches in front, WOZ / now |
|---|---|---|---|---|---|
| 144 | C1a, air | 0-90, 21 to 241, 49 | -471 to 496, -3 | 0-90, 21 to 273, 48 | 499 / 496 |
| 146 | C1b, flies | sprites 27 to 168, 102 | right | 27 to 190, 101 | 1248 / 1232 |
| 148 | C1c, flies | 0-90, 171 to 285, 194 | right | 0-90, 168 to 294, 196 | 995 / 989 |
| 150 | C2a | 0-90, 40 to 273, 119 | 45-90, -94 to 94, 0 | 0-90, 40 to 273, 119 | 94 / 94 |
| 151 | C3a, flies | sprites 102 to 146, 120 | right | 120, 120 (demonic ball) | 1200 / 1180 |
| 152 | C3b, N2 | 0-90, 30 to 42, 34 | 48-72, -45 to 52, 5 | 0-90, 30 to 42, 34 | 111 / 110 |
| 162 | C4c | 60, 196 to 198, 197 | 52, -69 to 68, 0 | 60, 196 to 198, 197 | 90 / 80 |
| 164 | N9, flies | 20-90, 7 to 226, 112 | right | 20-90, 4 to 215, 106 | 1976 / 1869 |
| 230 | run, last blow | 69, 264 to 270, 268 | 45, -75 to -50, -59 | 69, 246 to 270, 261 | 170 / 520, see below |
| 231 | Musou | 0-90, 21 to 281, 48 | -471 to 496, 0 | 0-90, 21 to 289, 47 | 485 / 496 |

The parts of an effect spread by random numbers, so the outer values differ a little. The lean of 60 and 69 degrees is in the originals: these are blades, not circles.

**The 520 of effect 230** is one sprite of about twelve. In its first frame the game puts it halfway between the middle of the map and the officer, and it stays there for 30 frames. With the officer in the middle of the map all particles are where the original has them (same random numbers). The stock effect 268 does the same in this test, with more sprites, so it is a property of the game's particle code, not of the converter. Eight runs with other random numbers give 144 to 235 for the mean height of the sprites (original 230 in one run).

- **Demonic set:** the same rows and the same lifts. Its circles lie flat too.
- **Musou:** the picture that is renewed keeps the angles of the first one. They are level, and the circle looks the same from all sides.
- **Up-and-down angle:** flag 9 adds the officer's angle at +0x238 to the pitch. The writers found (0x519426, 0x5196D6) belong to one state of the officer, most likely the aim with the bow. If an attack breaks off that state, the angle may still be there for a moment. All stock rows with flag 9 have the same property. [read, not tested]
