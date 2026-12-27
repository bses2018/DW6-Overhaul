# Content contract: officers, movesets, weapons, launcher

Agreed 2026-12-25 so that work on these parts fits together. Change it only here, and tell the others.

## 1. Added officers of this version

The numbers are stored in saves: **they never change**. Settings exist already (`[Content]`, `dw6ov_api.h`).

| Officer (internal) | Shown as slot | Key, folder, setting | Name | List row | Weapon group | Weapon models | Portrait (texture, id, x, y) | Name picture |
|---|---|---|---|---|---|---|---|---|
| 41-44 | 42-45 | menghuo, orochi, jiangwei, daqiao | in the DLL | | 48, 59-61 | | 8 and 9 | 41, 332-334 |
| 45 | 46 | orochix | Orochi X | Other | 62 | 97, 98, 100 | 9, 47, 0, 512 | 335 |
| 46 | 47 | daji | Da Ji | Other | 63 | 101, 103, 104 | 9, 48, 680, 512 | 336 |
| 47 | 48 | kiyomori | Kiyomori | Other | 64 | 106, 107, 109 | 9, 49, 1360, 512 | 337 |
| 48 | 49 | wukong | Sun Wukong | Other | 65 | 110, 112, 113 | 10, 50, 0, 0 | 338 |
| 49 | 50 | tadakatsu | Tadakatsu | Other | 66 | 115, 116, 127 | 10, 51, 680, 0 | 339 |
| 50 | 51 | keiji | Keiji | Other | 67 | 128, 130, 131 | 10, 52, 1360, 0 | 340 |

- Rows of `kGuestTable` stand in this order. A row may be in the table before its files exist: without files the officer stays locked. Voice group, voice numbers, model, motion set and textures follow from the row.
- Officers 49 and 50 are in `save_guests2.dat`. Every backup of saves has to hold that file too.
- `charasel_e.lzp` needs a new texture 10 from officer 48 on. `tools/upscale/select_portraits.py` (4x portraits) has to know it: table `DRAWN`.
- Weapon models 123, 124 and 125 are the three weapons of Yue Ying (PS2 content). 121 is the mythic fan of Xiao Qiao; 120 and 122 get the same treatment in the exe and stay free.
- Never use weapon models 117, 118 and 119 for a rigid weapon: `FUN_004f95a0` hangs a physics chain on them (also on 3-5 and 48-50).
- Bodies and moves: Warriors Orochi 3 Ultimate. Voices: Musou Orochi Z (Japanese) and the player's Xbox 360 Warriors Orochi 2 disc (English), `docs/re/guest_voices.md`. No evolved outfit for these six.
- Later, not dropped: Fu Xi, Nuwa, Sanzang, Cai Wenji.

## 2. Moveset sets

A **set** is another way to fight for one officer: moves and all his weapons together. It changes no save.

- Folder: `mods\movesets\<officer key>\<set key>\`. Officer keys of the stock officers: the English name in lower case without spaces (`lubu`, `xiahoudun`, `sunshangxiang`; one table in the DLL). Added officers: their key above.
- `sounds.bin`, optional: sounds of its attacks for cues 0x102 to 0x104 (`docs/re/moveset_sets.md` section 22). One set at a time. `sounds=1` in `set.ini` says that the set wants one: without the file the log says so, and the set works without these sounds.
- `set.ini`, UTF-8: `[Set]` with `name` (shown to the player), `game` (`dw8`, `dw7`, `wo3u`, ...), `about` (one sentence), `version=1`.
- Files: `moves.bin`, `bullets.bin`, `preview.bin2`, `weapon.g1m/.g1t`, `weapon_b`, `weapon_c`, `weapon_d` (Standard, Strength, Skill, **mythic**), `weapon.bin` (names, grip, box: `slot42_weapons.h`), `cards.lzp` (his menu pack with the cards of the set), `card_d.dds` (card of the mythic weapon), `textures\` (replacement textures, only while the set is on). A file that is missing is the officer's own; `moves.bin` and `preview.bin2`, and `weapon.g1m` and `weapon.bin`, only together.
- Choice: `[Movesets]` in `dw6overhaul.ini`, `<officer key>=<set key>`. No line, empty or `stock`: his own moves. Read at the start of the game. The launcher writes it. An unknown or damaged set is named in the log, and the officer keeps his own moves.
- Two players, AI officers and the gallery see the same set.

## 3. Weapons

- The save says **which** weapon an officer has: family, rank (Standard, Strength, Skill), values, and a mark for the mythic one. The active set says how it **looks**, what it is called and how it is held. So a change of the set changes the picture of every weapon he owns, the mythic one too, and nothing in the save.
- One lookup for everybody: officer, active set, rank 0-3 -> model, texture, card, name. Rank 3 is the mythic weapon. A set without `weapon_d` shows its Standard model for rank 3. A mythic model has no number of its own: it gets one while it is shown. A set may hold another piece in each hand (`weapon.bin` flags 8 and 16, `docs/re/moveset_sets.md` section 15). In the DLL: `LookUpWeapon`, `AddWeaponModels`, `SetMythicWeapon` (`movesets.h`, `weapon_models.h`; how: `docs/re/moveset_sets.md`). Numbers for models are given out there, so the reserved ones are only for officers of section 1.
- The mythic weapon and the True horses: `docs/re/mythic_weapons.md`, `docs/re/king_horses.md`.
- Moves from other games must carry the officer about as far as DW6's own (forward units per frame in the square chain; about 4). Measure first, lengthen the steps where needed, without sliding feet.

## 4. Launcher

- It sets content: which games were found, which officers, outfits, movesets and unlocks are installed and on. The in-game menu keeps the permanent settings.
- It writes `dw6overhaul.ini` in place, key by key, and leaves everything else in the file alone.
- What can be installed is grouped **by game**, and each entry says what it needs and what is missing.

## 5. Where work files go

Temporary files, build folders and test output: `A:\dw6_work\<name>\`. Only finished results go to `extracted/tests/<name>/` on B:. Drive B: stops for seconds under heavy load. Idle priority, two processes at most.
