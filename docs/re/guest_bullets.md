# Own bullet rows for the added officers

`src/game/guest_bullets.cpp`, test `tests/guest_bullets_test.cpp`, tool `tools/moveset/guest_bullets.py`. Built and tested offline with the game's own code; not yet seen in the game.

An attack names a row of `BulletData.bin` with one byte, and only rows 229, 231 and 234 of the 256 are free. With `mods\guests\<name>\bullets.bin` an added officer gets rows of his own:

- His attacks go on naming a number from 0 to 254. If the number is in his file, his row is used, else the game's row.
- Up to 64 rows per officer, 16 officers. The numbers count for him alone, so the same number may be in every file, and his file does not depend on who else is installed.
- A moveset set (moveset_sets.md) may bring the same file for its officer, a stock officer too: Da Qiao's staff, Huang Zhong's bow. It counts while the set is on.
- Everybody else (soldiers, siege weapons, traps, horses, officers without such a file) keeps the game's rows.
- Without an active officer who has such a file, not one byte of the game is changed.

## The file

Little endian. The size must fit exactly.

| Offset | Size | |
|---|---|---|
| 0 | 4 | `DWBT` |
| 4 | 2 | version, 1 |
| 6 | 2 | number of rows, 1-64 |
| 8 | 0x68 each | the rows, numbers ascending |

| In a row | Size | |
|---|---|---|
| +0 | 1 | number that the attack names, 0-254 |
| +1 | 1 | 0 |
| +2 | 2 | **start radius** of a growing circle, 0-2000. Needs flag 3 |
| +4 | 2 | **effect number**, 0x7C-0x122 (124-290), or one of the 17 low free slots, see below; 0 = what the row says at +0x51 |
| +6 | 2 | 0 |
| +8 | 0x60 | a row as in `BulletData.bin` |

`row()` in the tool makes a row from a stock one, `pack()` makes the file. Growing circle: flag 3 (value 8), growth per frame at +0x44. Radius in frame n of its life = start + n x growth, so the first hit test already has one step of growth.

**Low effect slots.** The byte +0x51 reaches only the effects 124-290, and of those just 141 and 275 are still free. The exe itself cannot have more than 291 slots: the pointers to the copies are a fixed array in the effect manager (+0x500). But 17 slots below 124 are free: their count in the stock `efffix.bin` is 0 (so the game would show nothing), their record is the empty one of 7,980 bytes, and no function that starts effects names them. The file gives such a number in +4. The DLL stores the byte 0xA7 + place in `kLowEffects`, and a hook at 0x4FC1C9 (`FUN_004fc1b0`, the only code that reads +0x51) makes the number of it. Without the hook such a row shows no effect. The order of the list is part of the files only through this byte, which the DLL makes itself: a kit holds the real number. Still, only add at the end.

How the search was done (2026-12-25): every function that reads the table of counts (manager +0xE24), every one that calls one of the 16 functions that start an effect, and all constants in them. 99, 102, 105, 107, 112 and 113 do not occur at all. The other eleven occur, but never as an effect:

| Number | Where it occurs | What it is there |
|---|---|---|
| 23, 31, 40 | 0x5751AB, 0x5752BB, 0x57570F, 0x5757FF, 0x577690, 0x577790, 0x578D02, 0x57D16B, 0x57D40D, 0x57DA80 | joints of the body: they go to FUN_00413cb0, or stand in lists of pairs (left and right) |
| 23, 29 | 0x578E65, 0x576476, 0x57669E, 0x57C112 | sounds (FUN_00599850), or the argument of a virtual function |
| 23, 27, 29, 31, 34, 40, 51 | 0x576282, 0x5764F2, 0x5749F1, 0x5748C5-0x5748ED, 0x44A1B2, 0x44A665 | the kind of a task that follows an officer (0-0x37, a table of functions) |
| 23, 31, 40, 51, 52, 101, 106, 122 | 0x514BB0, 0x442020, 0x4FB157, 0x5F6EE0, 0x4F6E9D, 0x50F730, 0x512362, 0x516E39 | states of AI and stage objects, a bullet row (51), rumble of the pad, memory sizes |

No table of 32-bit numbers in the constant data of the exe near the effect code (0x71F000-0x730000) holds one of the 17.

**Plan for the officers of Warriors Orochi** (2026-12-25). A slot is only taken for a new picture. Domes, rings and bursts are shared: Orochi's 144, 151 and 230, and Orochi X's 105 and 112.

| Officer | Slots |
|---|---|
| Sun Wukong (48) | 113, 23, 27, 29 |
| Da Ji (46) | 31, 34, 40 (built) |
| Kiyomori (47) | 51, 52, 101 (built) |
| Tadakatsu (49) | 106, 122 (built) |
| Keiji (50) | 141, 275, and 122 of Tadakatsu (built) |
| Reserve | none |

**What is refused.** The file may come from another person, so a row is only taken if the game can handle it: life 1-254; radius, height and start at most 2000; scale at least 1; flags 0-21 only; effect below 0xA7 or 0xFF; no model (+0x50 = 0xFF: the models of the game's arrows and stones are not known to be there in every battle) or 0xFE, what he holds; no rows that follow each other without end; and at every other place only a value that a stock row or, in the first 0x40 bytes, a stock attack record has there (`guest_bullets.inc`, made by the tool).

**Damaged or missing.** A damaged file locks the officer, like his other files. A missing one locks him only if his row in `slot42_guests.h` has `kMovesOwnBullets`. That flag belongs into the same change as moves that name own rows. Orochi has it.

## How it works [high]

The own rows go behind the game's in one longer table; everything that takes a row by its number then finds them.

| Place | What |
|---|---|
| 0x4EF73F, in FUN_004ef6d0 | the read of the table for a battle. Now into a block of the game's heap that has room for the own rows; the game frees it like its own |
| 0x51E395 and 0x51F688 | the only two places that make a bullet from the byte of an attack record. The byte becomes the number of the own row |
| 0x4FB15E, in FUN_004fb0e0 | the row that follows when a bullet ends (+0x4E, flag 16). For an own row it is looked up like the byte of an attack |
| 0x50C2B8, in FUN_0050c090 | `jge` to `je`: took every number from 256 on for a weapon blow. Now only 256 itself |
| 0x4FB4C4, in FUN_004fb460 | adds the start radius. By itself: if these 10 bytes are different, only this is left out (logged) and the circles begin with 0 |
| 0x4FB0D1, in FUN_004fae90 | the call that makes a bullet: see "A picture that goes on". By itself, too: without it each picture is a new one (logged) |

- **Whose attack:** by the motion data that he uses at that moment (FUN_004e1d40, motion bank at res+0x28), not by actor+0x0C. In a clash and with the PS2 officers the two can differ.
- **Numbers:** the first own row is 257 or, with a longer loose file, the first one behind it. 256 is the game's mark for "weapon blow" and "none". The size is taken from the entry as it is loaded, so the installed `BulletData.bin` or a longer one is no problem; one with fewer than 256 rows is filled with empty rows.
- **Width:** the number travels in 16 or 32 bits everywhere (bullet +0x74, hit +0x50, arguments of the damage code), never in 8. The special cases of the game (0-3, 9, 13, 14, 34, 95, 206, 240-253) compare the whole number, so none applies to an own row.
- **Memory:** only what the active officers need: 25,088 bytes for the table with 4 own rows, 117,248 with 16 officers of 64 rows; stock is 24,576. If the heap has no room, the game's table is loaded as always and the officer uses the game's rows in that battle (logged): his attacks then make bullets that do not belong to them. How much is free in the largest battle was not measured; about 18 rows are 2 KB.
- **Registers:** the hooks at 0x51E395, 0x51F688, 0x4FB15E and 0x4FB4C4 keep the general registers. The C++ behind them is built without SSE (`src/CMakeLists.txt`) and has no floats; the listing of the release code shows XMM registers in the assembler of 0x4FB4C4 only.

### Who reads the radius [high]

Asked before the start radius was built. A bullet has no radius of its own: FUN_004fb460 calculates it from the row and the age (bullet +0x6C) in every frame and gives it to the overlap test. Search over the whole code for 16-bit reads at +0x44:

| Place | |
|---|---|
| 0x4FB497 | FUN_004fb460, the hit test: the only one that applies growth |
| 0x4EA48F | culling of a bullet's model; only rows with a model, also an own one that looks like the weapon |
| 0x57FECF | size of an extra effect; only rows with model 0xAE or 0xBA |
| 0x5801E4 | dust of the rolling stones; only rows 245-247 |
| 0x424E6A, 0x42D808 | other structures |

The other three bullet places use the bare value of the row today as well, and own rows never get there. The age is read only by the movement, the end of the bullet, the hit test and the dust. The test of walls uses the position alone.

At 0x4FB4C4 nothing is alive but XMM3 and [esp+0x1C], which both get the radius; the general registers are kept and the next instruction that needs flags sets them. Only rows with flag 3 come there; the game's own ones do not get anything added.

**The drawn effect does not grow with the circle.** Its size is fixed per row (+0x52).

### A picture that goes on

An own row with **flags 4 and 18 and speed 0** is only a picture: flag 4 = it hits nobody (as stock rows 64 and 65), flag 18 = its effect ends with the bullet. A row that flies is not one: each attack sends its own. (Until 2026-12-25 the speed was not looked at. A second held triangle of Jiang Wei or Da Qiao within two seconds then pulled the first orb back to the officer, and it flew on in its old direction.) If the same officer makes such a bullet and one of the same row is still there, no new one is made: the old one gets the age 0 and the place of the new one (the height only for a row without flag 0) and lives on. So an attack that repeats can keep one long effect alive without a visible restart. The life of the row must be a little longer than the time between two of them. Orochi's Musou circle: life 46, one every 40 frames; in the test ten in a row give one bullet, which ends 47 frames after the last. Stock rows are not touched.

### A picture under a runner

Only attacks have a record that can name a bullet. If a guest has a row with the **number 254**, the DLL makes that bullet for him while he runs: Sun Wukong's cloud.

- Hook: the two calls of `FUN_0051ff50` in `FUN_0051c060` (0x51C17B and 0x51C222), one of which runs once for each officer and frame. By itself: with other bytes only this is left out (logged).
- When: actions 1-6 (run), 0x15D, 0x15E, 0x160 and 0x161 (dash), and only while the lower ankle is 28 to 76 above his place on the ground. A foot on the ground has it at 12, so he gets no cloud when he stands or walks.
- Where: between the ankles (joints 15 and 16), at their height. The row must not have flag 0, or the picture lies on the ground.
- It is a "picture that goes on": one bullet as long as he runs. For a row without flag 0 a renewal also moves the height. It stays behind for the life of the row when he leaps off.
- Number 254 needs no attack that names it. Another officer whose row 254 is an ordinary wave would get it under his feet: do not use the number for anything else.

### A bullet that looks like his weapon

An own row with **0xFE at +0x50** flies as the thing that the officer holds in his right hand: Dong Zhuo's bombs. That model is loaded, because he holds it. The row in the table has 0xFF until somebody throws; then `Translate` writes the number in at each throw.

| Place | What was read [high] |
|---|---|
| actor +0x264 | the object of the right hand (+0x268: left), made by FUN_004fde20: +0x0A = number of the model, +4 = the model, 0 when it was not found. A mythic look or a moveset weapon is in there with the number that it really has |
| FUN_004ea100 | in every frame: a bullet whose row has another byte than 0xFF and that is in the picture (radius of the row at +0x44) gets a drawn object, once. It keeps the model that the row named at that moment |
| FUN_005071c0 | makes that object: looks the number up in the bank of the weapons in hand (resources +0x54 and +0x68). Not found = no model, and FUN_00505990 leaves out an object without one |
| the same, 0x57FE90 | treat 0xA2, 0xAE, 0xB1, 0xBA and 0xBD in ways of their own (arrow, stones). Never written in: the bullet is then not seen. Nor numbers from 0xC0 on, which stand for several models |

- Always written, also with 0xFF for an empty hand, so that no old number stays.
- Two officers with the same set and different weapons who throw in the same frame: both bombs may look like one of them. Not more than a look.
- No other function reads +0x50 of a row (searched in the whole code).

### Who is hit by what bursts [high]

Asked before the bombs were built: does an explosion hurt the one who threw? No. The spawners give a bullet its owner (+0x78) and a mask of the enemy sides (+0x76, FUN_004e38f0). FUN_004fb0e0 gives both on to the row that follows. FUN_004fb460 leaves out the owner and everybody whose side is not in the mask. The test `hand` runs this with the game's own code, for both sides: owner and ally in the middle of the explosion get nothing, the enemies beside them do, and the same explosion from the other side does hit him.

A bullet with flag 16 and without flag 20 leaves the next row behind when it hits somebody it cannot go through, when it hits a wall or the ground (FUN_004fbbc0, only read: the test has no map) and when its life ends.

## Where a wave starts and where it goes

Three things to set for each own row and attack. `tests/bullet_effects_test.cpp` shows the result for four directions of the officer: start, angles, way, and height of the effect.

- **Direction, also for a bullet that lies still:** flag 9 = where the officer looks, 10 or 11 = x or z axis of the bone. With none of them the game takes the line from his feet to the starting point, so an effect with flag 18 stands upright. `guest_bullets.pack()` refuses that. Details: [orochi_effects.md](orochi_effects.md), section 8.
- **Start:** the hit type of the attack record. In Warriors Orochi Z it is the joint mask at +0x12 of the attack record: bits 0 to 3 are right weapon, left weapon, right hand, left hand (DW6 types 1, 0, 9, 8), bit 10 is the hips (18).
- **Height:** flag 0 puts the bullet exactly on the ground; WOZ puts it 20 units above. Without flag 0 it has the height of the joint in that frame.

## What happens to a bullet when ...

- **its officer dies or leaves:** it ends with the next step [med for the moment itself, high for the step]. Two players: nothing is kept per player.
- **he changes horses:** nothing. An attack on horseback uses the horse's rows (8 and 10), as for everybody.
- **the battle is saved in between:** bullets are not in the save.

## Orochi's circles and the start radius

Circles that begin at 60 or 150 in the source, with growth from 0 alone (same end) and as they are now:

| Move | Source | From 0 | With start radius |
|---|---|---|---|
| C1a | 60 to 510 in 15 frames | 34, 68, 102 ... 510 | 90, 120, 150 ... 510 |
| C4c | 60 to 630 in 19 frames | 33, 66, 99 ... 627 | 90, 120, 150 ... 630 |
| Musou circle 0x1183 | 100 to 520 in 14 frames | 37, 74, 111 ... 520 | 130, 160, 190 ... 520 |

All nine rows for him (`import_orochi.md`, 6.5) were packed, passed the check and flew with these radii. His C1c, six shots as a fan, was not tried: repeat (+0x35) gives six shots, but +0x29/+0x2A turn all of them alike. `import_orochi.md` has the likely way with the game's own means: flag 10, so that each shot flies along the axis of the swinging hand.

## Test

The game's own code from the exe: archive reader, heap, both spawners, tick, movement, hit test, following row. With the stock table, the installed one, one with 299 rows and the entry in LINKDATA.

- Stock rows 0-254 with both spawners, both channels, on foot and on a horse: the whole bullet list, radii and hits are the same byte for byte with and without the patches. Every row also over its whole life (the longest is 10,000 frames), among enemies and with nobody in reach.
- The same byte from a stock officer and from the guest; own row, then own row, then stock row; both channels at once; motion data of the partner in a clash; same number with two guests; 16 guests; owner gone.
- Hits carry the wide number, and the three places that take it from a hit were run with every number.
- Damaged files (over 1,700), no room in the heap, reader fails, a write that fails half-way, another exe.
- Both also with the compiler options of the DLL.
- `other`: the ten bytes of the start radius are different.
- `run`: the 17 low slots by the game's code at 0x4FC1C9, each byte of the row; the picture under a runner with both hooked places, all 512 actions, feet at any height, 100 frames in a row; an officer of the game is the same byte for byte.
- `hand`: every number for the model in both spawners, a look that was not found, an empty hand, an officer of the game; who is hit by an explosion.
- `attack_bullets_test.cpp`: the same bullets and hits with and without flag 18; pictures that go on, also with two officers and with full lists.

Replaced in the test, so only read: effects, walls (there is no map; also what needs 0x75C4C4, the loaded battle, such as the switch by row number at 0x4FB298) and what a hit does to the one who is hit.
