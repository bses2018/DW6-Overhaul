# The save files

Status 2026-12-27. What the save editor of the launcher (`launcher/src/save_edit.cpp`, [launcher.md](../launcher.md)) knows about
them. All numbers are little endian. How sure each one is:

- **code**: read in the game's code or tables (`DW6_WIN.exe`; the address is given), or in our own source;
- **data**: the same in all 34 save sets that were looked at (31 of them have files of added officers);
- **open**: not known. The editor never writes such a field.

The five files belong together. They are in `Documents\KOEI\Dynasty Warriors 6\Savedata`:

| File | Bytes | Tied to `save.dat` | Written by the editor |
|---|---|---|---|
| `save.dat` | 212,248 (0x33D18) | - | yes |
| `save_guests.dat` | 1,424 | yes | yes |
| `save_guests2.dat` | 1,424 | yes | yes |
| `save_ps2.dat` | 1,400 | no | only when a PS2 save is brought over (4) |
| `save_outfits.dat` | 84 | no | never |

## 1. save.dat

The game reads the whole file into a buffer (0x77EAA8, `FUN_00610830`) and copies it to the live save (0x7B2A88). **It has no
checksum, and no test of its content was found** [code]. The checksum that matters is the one the added officers keep of it (2).

| Offset | Size | What it is | Sure |
|---|---|---|---|
| +0x108 | 20 x 0x84 | Story slots: date, six chapters, row, difficulty, chapter, number of the horse (+0x80). No officer record in them | code; single fields partly open |
| +0xB58 | 41 x 0xA8 | **Officer records** (1.1), officers 0-40 | code |
| +0x2640 | 45 x 0x14 | Battles: best score, most K.O.s, best time in frames (324,000 = none yet), cleared, three marks, available (4) | code (`FUN_0060e5d0`) |
| +0x29C4 | 17 x 4 | Story rows: unlocked, cleared | code |
| +0x2A08 | 8 x 0x3C | Horses ([king_horses.md](../re/king_horses.md) 2.1) | code |
| +0x2BE8 | | Name of the player | data |
| +0x2BF6 | 50 x 4 | Ranking: points (16 bits), officer, one byte | code |
| +0x2CC0 | | The interrupted battle. Its first 2 x 0xA8 bytes are **copies of the records of both players**, their officers at +0x335C and +0x3360 (41 = nobody) | code |
| +0x334C | 4 | Officer who was unlocked last | code |
| +0x33D08 | 4 | 1: there is an interrupted battle | code |
| +0x33D10 | 4 | Story slot used last, 0x14 = none | code |
| +0x33D14 | 4 | 0x07090400 | data |
| everything else | | | open |

When an interrupted battle is resumed, the copies at +0x2CC0 come back over the officers' records. So the editor locks these
officers until the battle is over.

The challenges of the overhaul have no mark of their own in any file: one counts as won when its mythic weapon or its king horse is
there (`challenges.cpp`). Neither can be made with the editor.

### 1.1 The officer record

| Offset | What it is | Sure |
|---|---|---|
| +0x00 | 49 bits, one for each node of the skill tree | code (`FUN_005b7d60`) |
| +0x08 | Eight weapons of 16 bytes (1.2) | code |
| +0x88 | Number of the officer | code, data |
| +0x8C | Outfit 0 or 1. The overhaul tests at each start whether the level allows it | code |
| +0x90 | Title | code |
| +0x94 | **Level, counted from 0**; 49 is level 50 | code (`FUN_0060e100`) |
| +0x98 | Experience, at most 99,999 | code |
| +0x9C | All K.O.s so far. `slot42.cpp` calls it `kRecPoints`; it is not a number of skill points | code, data |
| +0xA0 | Which of the eight weapons is carried | code |
| +0xA4 | One byte: unlocked. The next three are open | code |

**Level and experience.** Table at 0x70EB6C, 49 steps: 1,000 to 16,000 by 1,000, then to 48,000 by 2,000, then to 96,000 by 3,000,
and 99,999. An officer has level L (from 1) from the step before L on. The game only ever raises a level, when the
experience reaches the next step.

**Title.** When the level rises, `FUN_0060dad0` takes one by chance from those of the new level. How many each level has is in the byte
table at 0x70EC30 (1, 1, 1, 1, 4, 4, 2, ...). Level 50 has title 153, for Zhang Jiao 154. All 135 different records that were
looked at fit.

**Skills.** The results screen gives one choice for each new level, and lets the player go only when all are used up
(`FUN_0060c5a0`). So **the number of skills is always the level minus one** [data: all records], and an officer with more skills than that could never
leave that screen later. A skill can be taken when it has no neighbour in the tree or a neighbour that is learned; the
cursor starts on the first free one from the left. The tree is `ui/skill_tree.bin` (entry 18 of the archive): for each officer 49 nodes of 8 bytes, with up to three neighbours
(0xFF: none) in bytes 0-2, column and row in bytes 6 and 7.

**Life, attack and the rest** are not in the save. The game works them out from the officer, the level and the skills (`FUN_0060de10`).

### 1.2 A weapon

| Offset | What it is |
|---|---|
| +0 | Row of the weapon table: 3 x group + 0 Standard, 1 Strength, 2 Skill. The group of the game's officers is their number, of the added ones 48 (Meng Huo) and 59 to 67. **0xAE: no weapon**, with 0, 3, 0 behind it |
| +4 | What comes on top of the attack of the row: 60 Standard, 64 Strength, 56 Skill (table 0x716F78). The game shows and uses at most 100 |
| +8 | Element: 0 fire, 1 ice, 2 lightning, 3 none |
| +12 | Bits 0-9: Air Wave, Mystic Seal, True Musou, Leech, Concentration, Balance, Berserk, Renbu Spirit, Arrow Sight, Flash. Bits 16-31 are 0x5A4D in a mythic weapon ([mythic_weapons.md](../re/mythic_weapons.md)) |

The list ends at the first free place, so there is never a gap. An exchanged moveset does not change the row; it only gives the same three rows
other names and models.

**What the unmodded game can make.** Read from its drop code, `FUN_0042bb50`, and the tables at 0x71E248-0x71E343; the weapons of
the added officers in the saves, none of which came from an editor, all fit.

| | Range | Why |
|---|---|---|
| Kind | all three | 40, 30 and 30 % |
| On top of the attack | **0 to 36** | 0-10 to 4-24 by the stars of the stage, + 0, 0, 4, 8, 12 by the difficulty. So the attack is 60-96, 64-100 or 56-92 |
| Element | any or none | |
| Number of attributes | **0 to 5** | 0-3 by the stars, + 1 on Master or Chaos, + 2 by a rare chance, then cut to 5 |
| Which attributes | all ten | each has a weight above 0; **Mystic Seal only with an element** |

36 and five attributes can come together: six stars, Chaos and the rare chance. The start weapon has 0, no element and no attributes.
The save editor allows 100 for every kind (40, 36 and 44 on top), because the game counts that much (author, 2026-12-26).
The hint of an old community editor, "damage higher than 100 has no effect", is about the cut above, not about what the game gives.

## 2. save_guests.dat and save_guests2.dat

Written by the overhaul (`src/game/slot42.cpp`): the records of officers 41-48 and 49-56 [code].

| Offset | What it is |
|---|---|
| 0 | `DW6GUEST`, then version 1 and the size 1,424 as 32-bit numbers |
| 16 | **CRC32 of the whole `save.dat` this file was written with** |
| 20 | 53 bytes: which added officer is behind a "nobody" of `save.dat` (unlocked last, players 1 and 2 of the interrupted battle, 50 lines of the ranking) |
| 73 | 1: there is an interrupted battle although `save.dat` says no. Two free bytes |
| 0x4C | Eight officer records as in 1.1 |
| 1,420 | CRC32 of everything before it |

- A wrong size, name, version or own CRC32: the overhaul ignores the file and the officers start anew.
- **A CRC32 of another `save.dat`:** the records count, but the 53 notes are dropped without a word to the player. So
  whoever changes `save.dat` has to put the new CRC32 into both files, but only if the old one was right: otherwise old notes would become valid for a save they do not belong to.
- An officer nobody has played since the file was made can have the weapon row 144 + 3 x (number - 41), which no one can carry. The overhaul replaces it
  only while the rest of the record is untouched. Whoever changes such a record has to put the first weapon in.

## 3. save_ps2.dat and save_outfits.dat

`DW6PS2SV` (`ps2content.cpp`): story rows and scenarios of the PS2 officers. No levels and no weapons: those are in `save.dat`
like everybody's. `DW6OUTFT` (`extra_outfits.cpp`): the chosen outfits, one byte for each
officer; the last of the 64 is no officer's (more_outfits.md 16.6). Both have version 1, their size and a CRC32 of their
own at the end, and know nothing of `save.dat`.

## 4. The save of the PS2 game

Little endian too. The American game writes `BASLUS-21774` with 168,928 bytes (0x293E0), the Japanese one `BISLPM-55082` with 168,776
(0x29348). The last four bytes are a version, 0x08081500 in both, and everything in this table is at the same place in both [code of both
games; the American one also data, from a card with one battle played on it]. There is no checksum. The European game has not been looked at.

| Part | PS2 | PC |
|---|---|---|
| Officer records | +0x1320, 41 x 0xB0. The first 0xA8 bytes are the record of the PC (1.1), the last 8 nothing | `save.dat` +0xB58, 41 x 0xA8 |
| Battles | +0x2F50, 63 x 0x1C: score, K.O.s, time, cleared (32 bits), three marks (one byte), available at +0x14 (32 bits) | +0x2640, 45 x 0x14: the first three the same, then one byte each at +0xC, +0xD, +0x10 |
| Story rows | +0x3634, 23 x 12: unlocked, cleared (32 bits each), one open | +0x29C4, 17 x 4: one byte each |
| Horses | +0x3748, 8 x 0x3C | +0x2A08, the same |

**The numbers.** Officers, weapon rows, abilities, horses, battles 0-44 and rows 0-16 are the same in both games. Battles 50-62 of the PS2 are
51-63 here and rows 17-22 are 18-23: the battles and stories of the six PS2 officers, in `save_ps2.dat` (rows from +20, 4 bytes each; battles
from +116, 0x14 bytes each). Battles 45-49 are the challenge mode and stay out. The steps of the levels, the titles of each level and the
neighbours in the skill tree are the same, so a record of the PS2 is right here as it is. What a skill gives differs for some officers; that is no part of a save.

**How it is brought over** (`launcher/src/save_ps2.inc`; how the file is found in a memory card: `ps2_card.cpp`):

- Officers: the record with more experience gives level, title and skills. The weapons of both are kept while there is room for eight, the best of the PS2 first.
- Horses: into free places; one with the same breed and name takes the higher experience.
- Battles and stories: cleared, available and the marks of either; the best score, K.O.s and time of both.
- `ForbiddenPs2()` then compares old and new, whoever asked: nothing may be lost, nothing that the game cannot have may come in. The marks
  of mythic weapons and king horses do not pass.
- Not brought: a story in progress, an interrupted battle, ranking, settings.
- Twice the same save changes nothing the second time.

## 5. Tests

- `tests/save_edit_test.cpp` (64-bit): the editor on copies of real save sets. How it is built and called is at its top.
- `tests/save_edit_dll_test.cpp` (32-bit): the DLL's own loading code and the game's own level code on the sets that the first test, or the next one, leaves behind.
- `tests/ps2_save_test.cpp` (64-bit): PS2 saves on top of real save sets, damaged memory cards, saves with impossible values. The well-played
  PS2 saves in it are made from PC saves, because the only real card at hand has one battle on it.
