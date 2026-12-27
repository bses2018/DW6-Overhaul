# The launcher

`launcher/` (C++, Dear ImGui, GPL-2.0-or-later) is the window. `tools/manager/` (Python, MIT) does the work. They only
talk over the command line. The rules for content are in `docs/content_contract.md`.

## Who writes what

| File | Written by |
|---|---|
| `dw6overhaul.ini` in the game folder | the launcher (single keys, everything else stays as it is), and the game while it runs. The launcher refuses while `DW6_WIN.exe` runs |
| `manager-settings.json` next to the launcher | the launcher: game folders, ticks, its own options. |
| `launcher.log` next to it | the launcher |
| `mods\`, `dw6overhaul_install\` | the manager only |
| `Documents\KOEI\Dynasty Warriors 6\Savedata backups\` | the launcher |
| `save.dat`, `save_guests.dat`, `save_guests2.dat` | the game, and the launcher's save editor (below) |

## What is where

| Only in the launcher | Only in the game's menu |
|---|---|
| Officers, outfits and how they unlock, movesets, PS2 content | Display, graphics, HDR |
| Challenges and music menu on or off | Gameplay and auras |
| Saves and the save editor | Controls |
| Resetting all settings, when the game does not start | The list of challenges and what is won |

The voice language is in both: here beside the Japanese voices, in the game with a button that restarts it. Six pages: Play, Your games,
Content, Saves (backups, save editor), Help (problems, log, uninstall); Install opens from them.

## Data

- `tools/manager/catalogue.json`: games, tabs and one entry per thing that can be installed. A new officer, outfit or
  moveset is one more entry; no code changes. An entry counts as installed when all its `files` are there. `how`:
  `component` (mgr_components.py) or `mod` (mgr_mods.py) with the id in `part`; `none` is shown as "not ready yet". `needs`
  are games it cannot be made without, `extras` games that make it better, `needs_entries` other entries (ticked with it),
  `wanted` entries ticked at the first start (**Recommended**). `minutes` and `mb` are rough and only for the sum on the page
  Install. A game with `best` stands under "Optional: adds the most", the others below; `required` is the PC game.
- **The first start** has three steps. Step 1 lets the player go on only with a PC game that can be used, and says in plain words
  why not. Step 2 begins with a quick choice (Everything, Recommended, Nothing) and leaves out switches of what is not installed
  yet. Step 3 has the sum and the button on top. Entries without a converter (`none`) are not shown.
- **On and Off** of an installed officer (`switch`) is only their key in `dw6overhaul.ini`, as in an install by hand; the files
  stay. **Remove** (Help > Uninstall) takes the files out and puts the menu sheets together without them.
- Installed movesets are read from `mods\movesets\<officer>\<set>\set.ini`; the choice goes to `[Movesets]`.
- `launcher/data/settings.json`: every setting of the in-game menu with its default, for Help > "Reset all settings". It is made from the menu: `python launcher/make_settings.py`, `--check` in a release.

## The command line of the manager

`python -I -B -X utf8 tools/manager/dw6manager.py <command> --json --settings FILE`, one JSON object per line with the field
`event` (all fields: `mgr_json.py`, `mgr_jobs.py`):

| Command | Lines |
|---|---|
| `games [--near DIR] [--quick]` | `game`: where it is, whether it can be used and why not |
| `status` | `record`: is there an install of ours; `part`: each installed part, whole or not, old or not |
| `check` | `component`: can it be installed, else why not; `room`: free space |
| `install --parts a,b` | those parts, on top of what is there |
| `install --update` | what this version makes differently |
| `remove --parts a,b`, `remove --all` | also what needs those parts |
| `adopt --look`, `adopt` | takes over an overhaul that was put in by hand; `--look` only says what it found (`found`) |
| `hd --groups a,b`, `hd --bench` | HD textures made on this PC (`mgr_hd.py`, below); `--bench` answers with one `bench` line: seconds on the card and on the processor for twelve test textures |
| `putback`, `putback --drop` | that install again exactly as it was; `--drop` deletes its copies instead |

A job says `progress` (`done` 0 to 1, `text`, `left` in seconds), `note` (for the player), `wait` (what the player has to do first,
e.g. close the game), `left_out` (`id`, `why`), `log`, `error` and at last `end` (`ok`, `cancelled`).

- With `--control`, a line `cancel` on standard input stops it, and so does the end of the input: closing the launcher never
  leaves a job behind. All converters end with the manager (a Windows job object).
- One job at a time per game folder (a lock file in the temp folder).
- The game's files change only at the end, when everything is ready. A job that was cut off is repaired by the next one.
- One part that fails is left out and named; the others are installed.

## An overhaul put in by hand

`status` says `foreign` when the overhaul is in the game folder without a record of ours. Every release since 1.0.0 writes that record, so
this is the author's own folder or files that somebody copied. The launcher has no page for it any more (2026-12-27); on Uninstall it only says
why it cannot take the overhaul out. The command `adopt` (`tools/manager/mgr_adopt.py`) is still there: `--look` shows what it finds.

- **What it recognises:** files by their place and, where there is a tested version, by size and checksum: the manifest for the PS2
  content, voices, music and movies; officers by their folders and `[Content]`; outfits by number; textures by name. What it does
  not know stays where it is for good, also in a full uninstall, and is named in the log.
- **Larger pictures no list has** (`larger_pictures`): a picture file is named by the checksum of the picture it stands for. One that
  stands for a picture of an officer, outfit or moveset that is there goes with it. The shared menu pictures get a new checksum with every added
  officer, so files of earlier states stay behind and nothing reads them; they are told from a player's own by what they still have in
  common with the present ones (half of the 16-byte blocks at the same place, or more). They count as the officers' and go when those
  are made again. On the author's PC (2026-12-26) that and the places in `ELSEWHERE` leave 4 of 60 files unknown: a backup copy
  (`aliases.txt.pre-effects.bak`), and three old sheets with large portraits (`373452c0`, `74c160d1`, `9bd2f48a`), whose portraits
  were all drawn anew since, so nothing shows that they are ours. They do no harm and can be deleted by hand.
- **Copies:** of every file it takes over, in `dw6overhaul_install\taken_over\`, with `list.json`. Textures and movies are links to the
  same file (no room of their own; the installer never writes into a file, it replaces it). Everything else is a real copy, also
  `DW6_WIN.exe`, `dw6overhaul.ini` and ReShade's settings. A program that changes a linked file in place changes the copy too.
- **The game does not change.** Only the record is written. Saves are not read, copied or written.
- **The original exe** is only trusted when it is the known game apart from the memory flag. Else a full uninstall says that it cannot
  give it back. The other files of the overhaul have no original: the stock game has no `mods` folder.
- **Officers.** How the shared menu pictures and tables were without the officers is not known. The first job that has to do with
  officers makes those five files again from the PS2 disc (about 4 minutes) and then every added officer that was there. Without
  the disc, or a game an officer comes from, it says what is missing and changes nothing. On and off stay as they were.
- **Hi-res pictures** that are in the game already stay, a build without the graphics card never replaces them.
- **Way back:** Help > Uninstall > "Your install from before": put it back as it was, or delete the copies.

## The command line of the launcher

```
DW6Launcher.exe --play [--dry-run]          start the game without the window; the dry run only writes the log
DW6Launcher.exe --screenshot <folder> [--size 1920x1080] [--scale 1.25] [--first-start] [--only-pc]
DW6Launcher.exe --window-test               the real window, never shown
--bin-dir <folder>                          dinput8.dll and the add-on from there (a checkout)
```

Any other word, `--help` too, ends it with code 2; only a start without a test option opens the window.

Tests give `--game --data --saves --backups --root`, so nothing of the player's is touched; with `--game` no other game folder is
used, also when that one is no good. `--only-pc` is a player without any other game. `--do "a;b;c"` goes to pages
(`content/officers`, `saves/edit`, `saves/ps2`, `help/log`, `help/uninstall`), clicks (`click:on.orochi=Off`), takes pictures (`shot:name`) and waits for a job
(`wait`, or `wait:20` seconds). It only writes when the first four
folders are all given, and never starts the game or opens a dialog. With them, `--game-closed` acts as if the game did not run.

## The game's start

Working directory = the game folder, priority class Normal in every case (a program started from a low-priority one would
inherit that).

## Rules for the saves and for files with one row per officer

1. The save set is `save.dat`, `save_ps2.dat`, `save_guests.dat`, `save_guests2.dat` (officers from number 50 on, Tadakatsu first; may not
   exist yet) and `save_outfits.dat`. They are always backed up together, those that exist. Install, update and uninstall
   never write, reset or overwrite any of them (`SAVES` in `mgr_install.py`). Only "Restore" on the Saves page
   does, after a question and after a backup of the present state, the save editor and "From the PS2" (next sections).
2. `skill_tree.bin` needs one row per officer (50 with all added ones). A shorter file locks the later officers: a step
   must never replace a longer one with a shorter one (`compose_tree` in `mgr_sheets.py`; installer_pipeline.md 9). Only a full
   uninstall takes it out.

## The save editor

Saves > Save editor (`src/save_page.inc`, a part of `pages.cpp`) only shows and collects: a list with one line per weapon, what the chosen one can do, and Change, Remove and Add. A weapon is changed as a copy that only counts after "Done". Reading, the rules and writing are in
`src/save_edit.cpp`, which draws nothing and has one way into the files: `Save()`. The format is in [formats/save.md](formats/save.md).

**What it changes**

- **Level** of each of the 41 officers and the ten added ones, 1 to 50. Experience (the least the level needs), title and skills
  follow. Skills: always level minus one, as in the game. New ones are learned in the order in which the game's own cursor offers them; on
  the way down the officer keeps those that still hang together from the start of the tree. Life, attack and the rest are not stored: the game works them out.
- **Ordinary weapons:** kind, attack, element, attributes, which one is carried; add and remove. Only what the unmodded game can drop:
  0 to 36 on top of the kind's attack, at most five attributes, Mystic Seal only with an element.
- Names come from the player's own files: the exe, the PS2 weapons, the chosen movesets, the added officers.

**What it never changes**

- Mythic weapons stay byte for byte, also under "all officers"; so do weapons it does not know. Horses and everything outside the officers' records are never written.
- Weapons beyond the limits, made with another editor: they stay, or can be removed. "Change" shows them cut down to the limits (`MakeOrdinary`) and says so; "Cancel" leaves them as they were.
- Officers who are not installed, switched off, still locked, without a saved record, or in an interrupted battle are grey, with the reason.

**How `Save()` writes**

1. The game must not run. The files are read again; if they are not what the page shows, nothing happens. A damaged file or an unknown version: nothing happens.
2. The new set is built in memory: records, then the checksum of `save.dat` in both files of added officers (only where it was right before), then their own.
3. `Forbidden()` compares the old and the new set byte by byte and does not care who asked: only officer records may differ, only by values the editor may give,
   and every mythic weapon must still be there. So the page, or a change to it, cannot get around it.
4. Backup of all five files ("before changing officers"). Changes in a row share the backup from before the first one; as soon as the game or anything else has written, there is a new one.
   They are never deleted by themselves, and take no place of the automatic ones.
5. New files next to the old ones (`.new`), written through and read back; the game is asked for once more; then they take their places. If one cannot, the ones before it are put back.

**Tests:** `tests/save_edit_test.cpp` and `tests/save_edit_dll_test.cpp`. **A new added officer** needs one line in `src/save_names.h`, `kOfficers` in `save_edit.h`, and the
list of the kingdoms in `save_page.inc`; the test compares the names with `src/game/`.

## From the PS2

Saves > From the PS2 (`src/ps2_page.inc`) brings the progress of Dynasty Warriors 6 (USA) or Shin Sangoku Musou 5 Special (Japan) over. `ps2_card.cpp` finds the
saves in the chosen file: a memory card image with or without ECC is read through its file system, in anything else that is not compressed (.psu, .psv, .sps, the bare file) the
save is searched for. `.max` and `.cbs` are compressed; the page says what to do with them. The file is only opened for reading.

`save_edit::PlanPs2()` works out the new set and what it brings, which the page shows before anything is written. `BringPs2()` does it again on the files as they are
then, asks `ForbiddenPs2()`, and writes the way the save editor does, with a backup "before the PS2 save". The layout, the rules and what does not come over are in
[formats/save.md](formats/save.md) 4. Test: `tests/ps2_save_test.cpp`; pictures with `--do "saves/ps2;click:ps2.choose;shot:x"` and `--pick <file>`, which answers the dialog.

## The page HD pack

Two ways to the same textures: made here, or the download. Each file is named by the checksum of the texture it stands for, so both fit
together: what is there is never made again, and a pack leaves alone what was made here.

- **What runs:** `mgr_hd.py` starts `tools/upscale/hd_pack.py` below `dw6overhaul_install\work_hd`. It unpacks the archive of the PC game
  (1.8 GB, 15 seconds), lists every texture of the game and of `mods\`, and sends those without a file in `mods\textures` through
  Real-ESRGAN, 16 megapixels at a time. No PS2 disc and no other game is needed.
- **Stopped or cut off:** what is finished goes into the game, the next run makes the rest. After a power cut the next run puts in what it finds.
- **Failed pictures:** each one is compared with its original; a slice with bad ones is made once more in small tiles, then they stay as they are.
- **Record:** component `textures_gpu`. When an officer is gone, the next run also takes out the textures that were made for them. In an install by
  hand the files go in without a record.
- **Real-ESRGAN** is downloaded on the first use into `bin\realesrgan` of the overhaul, from the release page of its makers, checked by SHA-256.
  From then on the pictures of newly added officers are sharpened at the end of every install, too.
- **Texture tool:** `"DW6 Overhaul.exe" --texture-tool ...` is `tools/upscale/dw6tex.cpp`, built in. It opens no window and touches no settings.
- **Time:** `hd` in the catalogue holds the seconds each group took on one PC, and the seconds of the test textures there. "Measure my card" runs
  the same test here; the page shows the product. Without a measurement it shows no time.
