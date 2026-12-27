# Music menu: the player chooses the music of a battle

The setting is `[Content] music_menu` (0 off, 1 on; default 1; on at the next start, off live). The code is `src/game/music_menu.cpp`, the test `tests/music_menu_test.cpp`.

**State:** the list has run in the game. The rule for the themes that cut in (section 2.1), the corrected directions (section 3.1), the look of the stock menus (section 4.1) and the tracks of Warriors Orochi 3 (section 7) are tested offline only.

Confidence in this file: **[code]** read in the game's code. **[test]** the game's own code did this in the offline test. **[guess]** inferred, not proven.

## 1. What the player sees

On the loading screen before a battle there is one line under the loading bar: the picture of the button, then `Music: The stage's own music`.

| Button | Closed | List open |
|---|---|---|
| Tab, north button (Y, Triangle) | opens the list | closes it, nothing changes |
| Up, down | - | one entry; from the last to the first and back |
| Left, right | - | eight entries |
| L1, R1 | - | the first entry of the game before or after; without the tracks of Warriors Orochi 3 the same as left and right |
| Confirm | begins the battle once it is loaded (stock) | takes the entry and closes the list |
| Cancel | - | closes it, nothing changes |

The entries:

1. The stage's own music. This is the default and changes nothing.
2. Random: another battle theme each time the battle is loaded.
3. The 22 battle themes (tracks 0-21).
4. The three PS2 themes (tracks 40-42), only while the pack `mods\bgm\BGMLink.g1l` is in use.
5. The tracks of Warriors Orochi 3 in the order of the alphabet, only while `mods\bgm\orochi3.g1l` is there (section 7), with a random entry of their own.

With 5 the list has two headings, "Dynasty Warriors 6" and "Warriors Orochi 3". They cannot be marked. The number at the top right then counts in the part of one game and has its name in front. Without 5 there is no heading and no name, and the entry is just "Random".

Left out are 22-39: victory, defeats, and the music of menus, scenes and results. The author played with them in the list on 2026-12-26: they fit no battle.

The list looks like the stock preparation menu (section 4.1). The tag "In Use" marks what the battle has now, small arrows tell that there is more above or below, and the number of the entry is at the right end of the heading. While the list is open the page of the loading screen (the text about the battle or an officer) is hidden and its picture is dimmed; the loading bar and the prompts stay as they are. The page is back as soon as the list closes. When an entry has been marked for 0.4 seconds and the battle is loaded, its track plays as a preview. Random has no preview.

The list shows every track, also those the player has not yet opened in the gallery. A choice or a preview does not open a track there.

A choice is for one battle. Every time a battle is loaded, also the same one again, it begins with the stage's own music (author, 2026-12-26; until then the choice was kept in `dw6overhaul_music.ini`, which nothing reads any more). No file is written and the saves are not touched.

## 2. How battle music works

The music manager is `[0x75C5A4]`. **[code]**

| Offset | Meaning |
|---|---|
| +4 | driver; its +0xC is the stream |
| +8 | the open `BGMLink.g1l` |
| +0xC | track that plays, -1 none |
| +0x24 | track asked for, -1 none; +0x28 volume, +0x34 flags (bit 0 loop, bit 3 start at the position +0x38) |
| +0x40 | track to go back to after a scene; +0x50 its position |
| +0x54 | last track started; used to restart a battle theme that stopped by itself |

- `FUN_0059b8e0` runs once a frame. If a track is asked for and the stream is silent, it calls `FUN_0059b5d0` at **0x59B9A9**. This is the only call to that function in the exe. The number is used there only to find the stream in the file. **[code]**
- `FUN_0059bc50` stops the music (fade time in eax) and drops every request. **[code]**
- `FUN_00621990` tells whether the stream plays (bit 0). **[code]**
- Tracks 0-39 are stock. 40-42 exist only with the pack of 43 streams; without it `ps2content.cpp` uses tracks 2, 6 and 14 instead.
- Every stream has a loop start in its header. For 34, 35, 37, 38 and 39 it is 0, so they should begin again from the start. The game itself asks for 34 in a loop. **[guess]** that all five do so without a gap; if one ends, the manager starts it again.
- The gallery: 0x7228DC (40 bytes) goes from the row to the track, 0x74FAD0 (40 pointers) from the **track** to its name (`FUN_005c9698`: name = names[tracks[row]]). Until 2026-12-26 our list took names[row], which gave 14 tracks a wrong name (the author heard it). The gallery of the game itself is right. The list reads both at run time. The gallery has no names for 40-42, so those are ours.

Who asks for music around a battle: **[code]**

| When | Where | Exchanged for the choice? |
|---|---|---|
| Start of the battle | Event 0 of the script, action 70 (`FUN_0053dc80`), puts the track aside at `[0x75C430]+0x6BE2C`. `FUN_00433390` asks for it when the loading screen has ended | yes |
| Change in the battle (commander, winning, losing) | action 70, `FUN_0053dc80`: stops the music, asks for the new track | yes: the chosen track just goes on, unless the new theme cuts in (2.1) |
| Lu Bu, Rival, Influence in the battle | the same | no, they cut in (section 2.1) |
| Return from a scene | `FUN_0059bd70` keeps track and position, `FUN_0059be60` asks for them again | yes, at the same position |
| Restart after an unexpected stop | `FUN_0059b8e0` | yes |
| Victory, defeat, commander slain | `FUN_0040ada0`, tracks 22-24 | no |
| Preparation, information screen, results | tracks 29, 25, 31 | no |
| Music of a scene | sub-state 4 of the battle | no |
| Gallery, menus | another scene of the program | no |

### 2.1 Which themes cut in

The rule: a theme that belongs to **somebody who shows up or to a place** cuts in: **11 Lu Bu, 19 Rival, 20 Influence, 21 Commander**. A theme that says **how the battle goes** is replaced by the chosen track: 0-10, 40-42 and 12-18.

- The special theme plays until the battle asks for an ordinary theme. Then the chosen track starts again.
- If the script never goes back, the special theme stays to the end, as in the stock game.
- The track a battle starts with is always the stage's own music and is replaced. Battle 5 starts with Lu Bu's theme, battle 48 with Commander.
- If the chosen track is the special theme itself, it just plays on when he comes and when he goes.
- An interim save made while a special theme plays goes on with that theme. This is decided when the first stream starts. The save holds only the number, so battle 5 with track 11 and battle 48 with track 21 are treated as their own music.
- A track that the script asks for right before a scene can start only inside the scene, because the old one fades for 0.2 seconds. The rule holds there too.
- With "The stage's own music" nothing of this applies.

The exe itself asks for none of the tracks 0-21 on its own. It asks for them only through action 70 and when it repeats one (start, scene, restart). **[code]** What action 70 asks for in the 63 battles, read from the scripts (PC 0-49, PS2 content 51-63) **[code]**; the reasons in brackets are read from the conditions **[guess]**:

| Track | Battle starts with it | Asked for on the way |
|---|---|---|
| 11 Lu Bu | 5 | 1 (back to 1 when he is beaten or leaves), 3, 4, 63 (no way back) |
| 19 Rival | - | 6, 51 (another army comes, no way back), 40 (back to 16 when the officer is beaten) |
| 20 Influence | - | 41 (one area; back to 9 on leaving it) |
| 21 Commander | 48 | 2, 29, 31, 55, 60 (last part of the battle, no way back: it plays from there to victory or defeat, and the chosen track does not come again) |
| 14 Skirmish | 6, 7, 20, 26, 27, 45 | 9, 32, 53, 56, 61 |
| 15 Winning | 32, 63 | 7, 8, 21, 26, 27 |
| 16 Dominant | 18, 25, 39, 40, 53 | 28, 40 (the way back) |
| 17 Losing | 29, 30, 46, 56 | 11, 12 (back to 3), 26, 27 |
| 18 Narrow Escape | 38, 49, 51, 55 | 19, 30, 37 (back to 8), 39 |
| 12 March | 3, 4, 19, 28 | - |
| 13 Assault | 21, 31, 47, 61 | - |
| 0-10 stage themes, 40-42 | all other battles | only as the way back: 1, 11, 12, 37, 41 |

## 3. How the loading screen works

The object is `[0x75C5B4]`. +0 scenario, +0x14 demo, +0x15 loaded, +0x16 ended by a button, +0x18 state (0 fade in, 1 running, 2 fade out, 3 done). **[code]**

- Loading runs on another thread. The main loop `FUN_0040ce50` goes on drawing, reading the pads and running the music manager. **[code]**
- `FUN_005aac60` is the update, called at 0x40C2B5. In state 1 it calls `FUN_005ab280`.
- `FUN_005ab280` waits until everything is loaded, shows "Begin Battle" and **waits for the confirm button of player 1**. So the screen stays as long as the player likes. Nothing has to be held up for the menu. **[code]**
- In the demo the screen ends by itself.
- Each round of the main loop reads the pads once (`FUN_00616a50`) and then runs the update once, so one press counts once. **[code]**
- The text page changes every 900 frames, on the main thread and also during loading (`FUN_005ab6c0`, `FUN_005ab390`). So the game itself lays out text there while it loads, and our list does nothing new. **[code]**
- `FUN_005aad20` draws: the sprites of the screen, the prompt bar, the call of the 2D queue at 0x5AAD3B, then the fade.
- The button pictures come from `ui/station_e` (`[[0x75C588]]`), the pack of the whole program. **[guess]** that it is always there at this moment.

### 3.1 The words of buttons

`FUN_00616a50` makes them: 0x75BEF8 newly pressed, 0x75BF00 the same with repeat. Bit n is entry n of the game's table of menu keys (`FUN_00611860`), or what a switch makes of the button settings of the pad. **[code] [test]**

| Bit | Keyboard | Pad |
|---|---|---|
| 0x800 / 0x1000 | up / down | up / down |
| 0x2000 / 0x4000 | left / right | left / right |
| 0x20 / 0x10 | Delete / PgDn | L1 / R1 |
| 0x80 / 0x40 | Home / End | L2 / R2 |
| 8 / 4 / 2 | Enter / Esc / Tab | confirm / cancel / north |

That 0x20/0x10/0x80/0x40 are the shoulder buttons was measured earlier (`ui.md`); the test only shows that two actions of the button settings set 0x20 and 0x10. The rest is read in the code. The d-pad and the left stick give the same bits (`virtual_pad.cpp`).

A direction appears in 0x75BF00 when it is pressed, and while it is held again after about 0.27 seconds, then every 0.07 seconds. So one press is one step.

The first version had the two pairs the wrong way round, so up and down jumped a page. The test did not notice because it used the same constants. It now gives the game keys and pad directions and lets `FUN_00616a50` make the words.

## 4. What we change

Nothing is written when the setting is off or when one of the checked places has other bytes. The log says which one.

| Place | What we do |
|---|---|
| 0x40C2B5, call of the update | Before it: read the buttons, move in the list, preview. While the list is open the stock code sees no buttons, so confirm cannot begin the battle; loading and the loading bar go on. At the end of the screen the choice becomes fixed for the battle |
| 0x5AAD3B, call of the 2D queue | Before it: our sprites are put into the queue, behind the page and in front of the prompts |
| 0x59B9A9, start of a stream | A battle theme that is asked for in the battle is exchanged for the chosen track, unless it has cut in |
| 0x53DC80, action 70 | Notes whether the theme cuts in. If what is to be heard plays already, only the new number is noted. Otherwise it would stop and begin again at each change |

**The game never learns of the choice.** The manager keeps the number of the stage's own track. The interim save stores that number (`FUN_00432350`, byte of +0xC), and scenes, restarts and the gallery use it.

The preview waits until loading has ended. Reading music while the game loads could make loading slower.

The letters, the pictures of the buttons, the prompts ("Select, Enter, Back") and the sounds are the game's own.

### 4.1 The look

The open list is built like the preparation menu. Its heading (`FUN_0054ff10`, `FUN_00550530`, `FUN_00550630`) and its rows (`FUN_00551f80`, `FUN_00552510`, `FUN_00552610`) were run offline, and their sprites were read out. **[test]** The list draws the same pieces itself, because the stock widget holds nine rows, takes its labels as pictures, and would cover the loading bar.

| Piece | Texture of `ui/station_e` | Same as the stock menu? |
|---|---|---|
| Bow, swirl, brush stroke, line of the heading | 28 | yes, same place and size |
| Curve of light, round light at the marked row | 28 | yes; the light follows the curve |
| Bands of the rows, glow of the marked row | 28, 10 | same pieces; 40 pixels high instead of 52, and wider |
| Tag "In Use", arrows, loading bar, prompts | 28, 26, 26, 11 | yes |
| Names | the game's text font, slanted | the stock labels are pictures of whole words, a little bolder |
| Title "Battle Music" | 28 | put together from letters of the stock titles. No title in this texture has an M: it is the N of "Weapon" and the right leg of an A |

Nothing is loaded, and no memory is taken from the game's arena or its sound pool. The DLL holds about 150 KB for the sprites.

**Depth.** Bits 20-23 of a sprite's flags are the depth test, not a sampler: table 0x71504C gives 7, 1, 2, 3, ..., then `FUN_0040e7a0` sets D3DRS_ZFUNC. 3 is "less or equal", 1 "less", 0 "always". Every sprite also writes its depth (the last float). **[code]** The letters of the page are at depth 0, so rows at 0.1 would be hidden by them. The art of the battle is therefore drawn once more over the page, a copy of the screen's own two sprites (+0x20, +0x54), and a dark veil over it, both with "always". The veil sets the depth of the whole picture to 0.9999. The page's own sprites are not touched. The loading bar follows it in the queue, then the masks (they hide the rows left of the bow; two are the stock list's, a strip at the left edge is ours), our pieces, and the prompts.

## 5. Modes

| Case | What happens |
|---|---|
| Musou Mode, Free Mode | As above, before every battle |
| Challenge Mode | The game goes straight to the loading screen; the list is there too. "Try again" starts without a loading screen and keeps the choice |
| Two players | Only player 1 uses the list, as only player 1 can begin the battle (stock) |
| Restart of a battle with a loading screen | The stage's own music again, until another one is chosen |
| Battle from an interim save | It goes through the loading screen, so the same. The save holds the stage's own track |
| Demo | No line, no list, stock music |

## 6. Warriors Orochi 3

A store page for its music packs (MobyGames, seen only as a search result) says: choose a stage that has been cleared, then "Select Music" on the loading screen. So the place is the same. There the stage must be cleared first; ours has no such condition. How its list looks and whether it plays previews was not checked.

## 7. The tracks of Warriors Orochi 3

They come from the player's own copy (Steam) and are converted on the player's computer: `tools/bgm/wo3u_bgm.py`, component `wo3u_music` of the installer. Nothing of that game is in the release, and no title is in the repository.

### 7.1 The source

`bgm\BGMLink.g1l`, 1.17 GB, the same container as in Dynasty Warriors 6 (stages.md), 226 streams. **[test]** All of this was read from the file.

- 174 streams are KOVS: Ogg Vorbis, six channels, 48 kHz, 576 kbit/s. The other 52 are one empty KTSS sound each.
- The loop start is in the KOVS header, in samples, and the loop goes to the end, as in Dynasty Warriors 6.
- Front left and right carry the music. The rear pair is quiet room sound (24 to 31 dB below in most tracks), centre and bass are silent or nearly so. The converter adds 0.5 of the rear pair and 0.707 of the centre to the front.
- The titles are in the game's text: LINKFILE_ENG, entry 33, section 5, row 8829 + number of the stream. Empty rows are the empty streams. 20 tracks sold as downloads (143-162) have no English title; the Japanese text calls them "DLC 064" to "DLC 083", and so do we.
- The game's own codes for the long vowels of Japanese names (0xD4, 0xD6, 0xDB, 0xDC) become plain letters.

### 7.2 What goes in

129 of the 174 tracks. Left out:

- 20 tracks under 60 seconds: jingles, results, small menus, and one of the downloads (144).
- 17 calm pieces and pieces of menus that fit no battle, chosen by the author by ear (`NOT_FOR_BATTLES`).
- Eight that Dynasty Warriors 6 has itself, found by the same loop start and length: 52, 54, 72, 85, 89, 102, 112 and 119 are its tracks 3, 8, 12, 1, 0, 30, 9 and 2.

Three are in the file but not always in the list: 55, 56 and 97 are the same recordings as the PS2 themes of Tong Gate, Jie Ting and Ru Xu Kou (curves of loudness compared, 0.996 to 0.999). With the PS2 music the DLL leaves them out; without it the player has these songs from here.

The order in the file does not matter, the DLL sorts by title. The random entry only takes the first and the last kind (a bit in the file): not streams 0-15, not tracks without a loop, not tracks quieter than -12.95 LUFS in the source.

### 7.3 Volume

Measured with ffmpeg's `ebur128`. The 22 battle themes of Dynasty Warriors 6 are at -12.1 to -14.8 LUFS, middle -13.6. Those of Warriors Orochi 3 are at -6.5 to -18.3, middle -9.4, so they would sound 4 dB louder. Each louder track is turned down to -13.6. Quieter ones stay as they are; the calm tracks of Dynasty Warriors 6 (-14 to -19) are not raised by the game either. The gain leaves no peak above -0.3 dBFS (0.2 dB more after the encoding), and nothing is compressed. After the conversion: the 135 tracks for the random entry are at -14.6 to -13.6, middle -13.7; the 11 calm ones at -13.6 to -18.3; the highest peak is -0.1 dBFS.

### 7.4 The file

`mods\bgm\orochi3.g1l`, 321 MB for the author's copy (Vorbis quality 5, the 160 kbit/s of the game's own tracks). A g1l with one more block in the header:

| Offset | Content |
|---|---|
| 0x00 | `_L1G0000`, u32 file size, u32 header size, u32 0, u32 count |
| 0x18 | u32 offset for each stream |
| then | `WO3U`, u32 1 |
| then | for each stream 64 bytes: u16 number in Warriors Orochi 3, u16 1 = for the random entry, title (60 bytes, ends with 0) |
| then | the streams (KOVS), one behind the other |

The conversion took 280 seconds with one track at a time and 166 with two, as the installer does it, both at low priority. Two runs gave the same file, byte for byte. The ffmpeg of the release was tried too: 185 seconds, same number of tracks, whole; its bytes differ. An interrupted run goes on where it stopped.

The converter writes to `orochi3.g1l.part` and gives the file its name last. The DLL reads it at the start: size, header, titles, and for each stream its mark and its length up to the next one. If one of them is wrong, the file counts as not there, with one line in the log. A change inside the sound data is not noticed.

ffmpeg must decode and encode in two steps. In one step it counts up to 320 samples too many at the end of some tracks, and the loop goes to the last sample. The converter compares the number of samples and stops if it differs.

### 7.5 In the game

The game reads a music file through a `ksg2::CSoundStreamset` (vtable 0x6F4EEC): count of users at +4, header at +0xC, open file at +0x10. The start of a stream (`FUN_0059b5d0`) takes that object in eax and the number of the stream on the stack. **[code]** So a second file needs no change in the game's own one:

- The DLL makes a second object with the game's own functions, `FUN_00686970` (constructor) and `FUN_00620f90` (open), when the first of these tracks is played. The object (0x38 bytes) and the header are memory of the DLL. **Nothing is taken from the arena or the 48.5 MB sound pool.** The game reads both files through the same stream buffer.
- Our hook at 0x59B9A9 puts in the object and the number of the stream together. For every other track it leaves eax alone.
- The count of users starts at 1 and never falls to 0, so the game never closes the file.
- The preview asks the manager for track 0, because it refuses numbers above 39 or 42, and the hook puts in the marked one. That does not open track 0 in the gallery.

In the code and the log these tracks are 1000 + their number in Warriors Orochi 3.

## 8. Tests

`tests/music_menu_test.cpp` maps the exe and runs the game's own loading screen, text layout, prompt bar, music manager, action 70 and the return from a scene. Stand-ins: audio driver, disk, sounds, Direct3D. It checks:

- Setting off, or other bytes: not one byte changes.
- Nothing chosen: same tracks, same stops as the stock code.
- The list with and without the pack; every page fits between the heading and the loading bar.
- The order of drawing: page, art again, veil, loading bar, masks, rows, prompts.
- Opening while the game loads, loading that ends under the open list, no preview before that.
- Confirm in the list does not begin the battle; the next one does.
- The chosen track in the battle, the stage's number in the manager, changes, victory, silence, scene, restart, gallery.
- The memory for each battle, random, a missing pack, nonsense in the file, the demo, switching off.
- The buttons, from keys and pad directions through the game's own code: one press, held, repeated, pages.
- The themes that cut in and give way, one after another, after silence, with victory, with Lu Bu's theme as the choice, in battles 5 and 48, and from an interim save.
- The registers that the game's callers keep.
- Warriors Orochi 3: without the file the list is the same as before, entry by entry, and nothing is logged. 16 kinds of damage (half a file, one byte short, header alone, single bytes) count as not there. With it: headings, every step, page and jump from every entry, preview, battle, themes that cut in, a stop, a scene, random. The game's own code opens the file. Then the file taken away and damaged: the stage's own music, every other choice kept, and the lost ones back with the file.

Only the game can show:

- The look. The pictures from the test come from a small renderer of our own, not from Direct3D. Also whether the closed line can be read on every loading picture.
- Lu Bu's theme cutting in and giving way in a real battle, best in battle 1. Commander in battle 2.
- The directions with a real pad.
- The hook of 0x53DC80 in the game: the DLL uses MinHook there, the test a stand-in of its own.
- That the rows end at the bow and that nothing of the page shines through.
- That Alt+Tab during loading does not open the list.
- The tracks without a loop start in a long battle.
- The sound of the preview and the change from preview to battle.
- Loading times with the list open.
- Challenge Mode, two players and an interim save in practice.
- That the game finds `.\mods\bgm\orochi3.g1l` from its own folder, and that its audio driver goes from one music file to the other and back when a theme cuts in. The stock game never does that.
- That a track of Warriors Orochi 3 sounds right, loops without a gap and is as loud as the game's own. The audio driver is a stand-in in the test. The streams are made like the PS2 themes.
