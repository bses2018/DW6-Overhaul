# Voices for the added officers, English and Japanese

Shouts and spoken lines for the officers added to Dynasty Warriors 6 (DW6), made from the player's own games by `tools/newchars/guest_voices.py`. **Nothing here was listened to and nothing was run in the game.** "High" = checked on the files, "med" = follows from tables, "low" = a guess.

WO2 = Warriors Orochi 2 (Xbox 360, USA disc), WO3U = Warriors Orochi 3 Ultimate (Steam), WOZ = Warriors Orochi Z (PC, Japanese), DW8 = Dynasty Warriors 8 Xtreme Legends (Steam).

## 1. Who gets what

| Character | English | Japanese | Spoken lines of 51 | State |
|---|---|---|---|---|
| Orochi, Orochi X | WO2 | WO3U, gaps WOZ | 35, Japanese 39 | kit |
| Jiang Wei, Da Qiao | DW8 | DW8 with its Japanese voice pack (Steam 316869) | 35 | kit |
| Cai Wenji | DW8 | the same pack | 35 | sounds only |
| Da Ji | WO2 | WO3U, gaps WOZ | 41, Japanese 48 | kit |
| Sun Wukong | WO2 | WO3U, gaps WOZ | 38, Japanese 44 | kit |
| Fu Xi | WO2 | WOZ | 24 | sounds only |
| Nuwa | WO2 | WOZ | 20 | sounds only |
| Kiyomori | WO2 | WO3U, gaps WOZ | 40, Japanese 45 | kit |
| Tadakatsu | WO2 | WO3U | 33, Japanese 39 | kit |
| Keiji | WO2 | WO3U, gaps WOZ | 35, Japanese 41 | kit |
| Sanzang | none | WOZ | 15 | sounds only |

- Each also gets 15 shouts and the two result screens. "Sounds only" = the character has no row in `slot42_guests.h` yet; the tables are ready, the stand-in (`stand_in`) is provisional.
- The 10 lines that Da Ji does not speak show the text of Zhen Ji (38), whose tone fits. Her host for moves and skills is Xiao Qiao.
- The 11 lines that Kiyomori does not speak show the text of Dong Zhuo (35), also a tyrant. His host is Dian Wei.
- The 18 lines that Tadakatsu does not speak show the text of Zhao Yun (10), a general who speaks to his men with respect. His host Lu Bu has only scorn for them.
- The 16 lines that Keiji does not speak show the text of Zhang Fei (12), who loves a brawl as much. His host is Lu Bu.
- The gaps were gone through a second time on 2026-12-25, with the lines of the scenarios: the numbers above are what fits by its meaning **in both languages**. The scenario lines of the two discs share their numbers, but some say something else in Japanese (Orochi S(39,1), S(77,19)): compare before a line is taken. Few lines of these games are about a base, which is why those occasions are the gaps.
- **A voice is never a condition for a character.** English missing: Japanese. Both missing: silent, with the stand-in's text. The tool ends with one line per language: what it wrote, or what is missing.
- Orochi X speaks with Orochi's voice in WO2 and WOZ. He has a row and files of his own (`orochix`) with the same lines there. Warriors Orochi 3 Ultimate (WO3U) has a Japanese voice of his own: section 8.
- Sanzang is not on the WO2 disc. The English mod of WOZ has only 3 of the general lines for this character.
- **The first Warriors Orochi disc is not needed.** Only scenarios 100-159 are missing on WO2, and no chosen line is from there.
- Jiang Wei (26) and Da Qiao (37) also have a full set of general lines on the WO2 disc and in WOZ, which is needed for their moves. That would be a way to Japanese voices without the DW8 pack. Not built.

## 2. The converter

```
python -I tools/newchars/guest_voices.py <name> <extracted/pc> <ffmpeg.exe> <out mods folder>
    [--orochi2 <disc image or folder>] [--wo3u <folder>] [--woz <folder>] [--dw8 <folder>]
    [--language english|japanese|both] [--unsubtitled voice|silent] [--wavs <folder>]
```

- Out: `guests/<name>/voice.bin` (English), `voice_jp.bin` (Japanese), both in the format of `tools/ps3/menghuo_voice.py`: 53 KOVS clips (51 lines, victory, defeat), the texts, a bank of 15 shouts. Voice ids 8000 + 53 x row.
- **Only the officer's own words are used**, with the English text of that line as the subtitle. An occasion without a fitting line keeps the stand-in's text, silent, as before.
- Lines that name someone or mean something else are left out: a line said to an officer who is not there would be wrong in DW6.
- The table holds numbers of lines, never their words.
- `--wavs` writes the same sounds as WAV, named by occasion, with `lines.txt`.

**Open, for the author: subtitles of WOZ lines without the WO2 disc** (since section 8 only the few gaps, and players without WO3U). WOZ has only Japanese text. `voice` (default) shows the stand-in's text of the same occasion with the Japanese voice, so the words do not match exactly. `silent` leaves those lines out, which for Orochi leaves the shouts and the two result screens. This always applies to Sanzang. No translation is written into the repo.

## 3. In the game

`src/game/slot42_voice.cpp` follows DW6's own voice language (`voice_language`, F10 menu and ReShade tab, applied at game start): 1 takes `voice_jp.bin` first, else `voice.bin`. If that one is missing, the other is used, and the log says so. No new option. An officer who otherwise borrows a voice group (Jiang Wei, Da Qiao) gets a group of their own as soon as one of the two files is there.

## 4. Shouts

| DW6 | WO2 / WOZ | DW8 |
|---|---|---|
| attack, attack2, strong, strongest | 0, 1, 2, 3 | 0, 1, 2, 3 |
| hurt light, medium, heavy | 7, 8, 9 | 4, 5, 6 |
| death | 10 | 7 |
| musou, true musou, true musou blow | 4, 5, 6 | 8, 10, 13 |
| special attack | 11 | 11 |
| called 1, called 2 | 12, 13 | 17, 14 |
| clash won or throw | 14 | 15 |

- **DW8 [med]:** its gallery names the 18 places: Weak, Medium, Strong 1, Strong 2, Light, Medium and Heavy Damage, K.O., Musou 1, Aerial Musou, Musou 2, EX, Rage, True Rage, Storm Rush, Switch Counter, Somersault, Action. The median lengths of 0-7 (.26 .34 .53 .58 .31 .43 .55 .97 s) are close to those of DW6. Which of 8-17 suits DW6's musou, call and clash places is a choice by name [low]. A place an officer lacks is taken from `DW8_SPARE`: for Jiang Wei "called 1" is place 18, which the gallery does not name.
- **WO2 / WOZ [low, by length only]:** no table names the places. Medians over 96 officers rise over 0-5 (.22 .28 .44 .60 .76 .95 s), start again at 7-9 (.20 .35 .50), and 10 is .98; 69 of 96 officers have 7 < 8 < 9 < 10 (chance would give 4). **11-16 cannot be told apart by length**: their order is open until someone listens. The action records hold no shout index.

## 5. Warriors Orochi: formats

General lines: 71 per officer, line n means the same for every officer. Officer numbers are the same in both games (Keiji 49, Tadakatsu 65, Orochi 77, Da Ji 78, Wukong 80, Fu Xi 81, Nuwa 82, Kiyomori 84, Sanzang 94 in WOZ only).

**WO2 disc** (`tools/x360/orochi2.py`; reads the disc's file system, `default.xex` is not opened) [high]
- `LINKDATA_ANS.IDX`: 10,504 voices, rows of 20 bytes. **Voice = tag + 1643.**
- `LINKDATA_ENS.IDX/.LNK`: 277 texts, English. 17 = general lines, 105 officers x 71. 103-170 = scenarios 0-67.
- `LINK_SEBANK`: 217 banks of XMA1 shouts, bank = officer + 8.

**WOZ** (`tools/woz/woz_voices.py`) [high]. Archive numbers go on over the three archives.
- Entry 4058 = index of `Voice.bin`: big-endian, u32 22665, u32 0, {u32 offset, u32 size}. Clips are KOVS.
- Entry 4084 = general lines: at 0x428, 107 x {u32 offset, u32 size}; each u32 71, 71 offsets, Shift-JIS texts `<2 digits><text>@<tag>`.
- Entries 4251 + S = scenarios: u32 4, then the offsets of units, events, messages, dialogue. Dialogue = u32 count, offsets, texts with tags. Event action 38 = {u16 38, officer, line} names the speaker.
- **Voice = tag + 12407**, scenarios 100-159 tag + 3143.
- Entries 4056 / 4057 = shouts, bank = officer + 9, IMA ADPCM, 48 kHz.

**One line number for both games [high]:** in scenarios 0-67 the WO2 lines keep their number in WOZ, which adds lines at the end from 40 on. (The tags differ from 40 on.) 4,281 shared lines were compared: 3,881 have the same speaker, the rest are generic officers numbered 16 higher; length of the English text against length of the Japanese clip gives a correlation of 0.82. The chosen lines were also compared by meaning.

## 6. Dynasty Warriors 8: formats

`tools/newchars/dw8_voices.py`. Officers: 42 Cai Wenji, 43 Da Qiao, 44 Jiang Wei.

- **Text:** archive entry 3, three packed parts per language, the first = English. Table `XL` of 13,310 rows {i32 voice or -1, u32 offset of the text}.
- **Voice:** counts through 21 streams, entries 15666-15686, 23,122 voices. The Japanese pack has the same 21 as `RES/D23150E.bin` to `D23170E.bin`, with the same numbers.
- **Blocks, per officer o:** battle 0 + 16 o, friend 1360 + 24 o, duel 3400 + 28 o, base 5780 + 34 o. The occasions follow the order of the names in the gallery (entry 1, table 4). The first ones of friend, duel and base are said to anyone, the rest to named officers and not used.
- **Proof [high]:** all lines used here are in the first four streams (voices 672-3877). Correlation over all lines of each stream:

  | Stream | Lines | English text / English clip | English clip / Japanese clip | Best of the numbers 1 or 2 beside it |
  |---|---|---|---|---|
  | 0 | 1,314 | 0.83 | 0.56 | 0.13 / 0.10 |
  | 1 | 966 | 0.85 | 0.60 | 0.07 / 0.07 |
  | 2 | 458 | 0.83 | 0.51 | 0.21 / 0.17 |
  | 3 | 2,068 | 0.90 | 0.66 | 0.38 / 0.38 |

  The Japanese numbers also hold in each sixth of each stream, so they do not drift. Both languages have the same number of clips in every stream. The other 17 streams are not used and not checked for Japanese.
- **Shouts:** English entry 15187 + o, Japanese `D23179E.bin` + o, 82 banks each, `KWB2`, MS ADPCM.

## 7. Checks

- `tests/guest_voices_test.py <ffmpeg.exe>`: made-up files only, every fallback, the tables (no line twice, none that is never spoken). All passed.
- `tests/slot42_test.cpp`: voice passes for both languages, each file missing, neither there; the normal build and the one with 16 officers. All passed.
- `tests/menu_test.cpp` with the changed description, together with the add-on's page: passed. The whole DLL and the add-on were not built.
- Real files: the three kits and all sounds of section 1; Orochi with only WOZ, only WO2, no game at all; Da Qiao without the Japanese voice pack. Longest clip 80,357 bytes (limit 323,460), longest line 116 bytes (limit 199).
- **Not proven:** the sound itself, the meaning of the Warriors Orochi shouts, everything in the running game.

## 8. Warriors Orochi 3 Ultimate: spoken lines

**The first choice for the Japanese voices of Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu and Keiji.** Musou Orochi Z (WOZ) is not needed for them any more. Reader and table: `tools/wo3u/spoken_lines.py` (`list`, `check`). `guest_voices.py --wo3u <folder>` uses it, and the installer gives that option by itself.

- **Order, per occasion:** WO3U, then WOZ, then the text of the stand-in without a voice. WO3U missing or of another version: WOZ alone, as before, and the tool says so. English voices are as before.
- **Subtitle:** the English text of the same row in the player's own game. So the WO2 disc is not needed for it (only for the lines that WOZ fills in).
- **Shouts** are also from WO3U, with the places that `tools/wo3u/guest_voice.py` chose for Orochi. For the others those places are the same by number, not checked by ear [low].
- **Loudness:** one gain for all lines of a game. It brings their mean to the stock lines, as before; WO3U and WOZ each have their own.

Real spoken lines of 51:

| Officer | Number in WO3U | Before (WOZ) | WO3U alone | WO3U, gaps from WOZ |
|---|---|---|---|---|
| Orochi | 109 | 35 | 35 | 39 |
| Orochi X | 118 | 35 (Orochi's voice) | 35 (his own) | 39 |
| Da Ji | 110 | 41 | 44 | 48 |
| Kiyomori | 116 | 40 | 43 | 45 |
| Sun Wukong | 112 | 38 | 42 | 44 |
| Tadakatsu | 81 | 33 | 39 | 39 |
| Keiji | 66 | 35 | 38 | 41 |

### Formats

- **Text [high]:** archive ENG and JPN, entry 34, table `XL`: u16 rows at 8 (33,994), u16 width 8 at 10, u32 start of the rows at 12. Row = {u16 **speaker**, u16 mood 0-5, u32 offset of the text from the first row}. ENG is UTF-8, JPN is cp932. `1B C n`, `1B A n` and `1B R` are colours around names.
- **The speaker is in the row [high]:** so the lines of the scenarios (rows 8,840 and up) can be sorted by character, 100-430 each. Most occasions about bases, traps and orders come from there.
- **Voice [high]:** archive 003, entries 14718-14750, not packed: KOVS clips one after the other, each starts at a multiple of 512. There is no index: the heads have to be walked through once (33,995 clips, the last one empty). **Row n = clip n.** Proof: length of the Japanese text against size of the clip is 0.94-0.98 over the general lines of each of the seven, 0.52-0.84 for the numbers beside it; every row without text has a clip of 4,085 bytes, no spoken one is below 12,900. In 15 samples of 300 rows from the scenarios: 0.64-0.95.
- **General lines:** row = 65 x character + k, characters 0-135. k means the same for everyone:

| k | Said when | DW6 occasion |
|---|---|---|
| 0 / 1 | an officer is defeated / 1,000 K.O.s | 0 / 6 |
| 2, 3-6 | praise for 1,000 K.O.s to anyone / to four named officers | 30 |
| 7 | near defeat | 5 |
| 8 | fighting oneself | only where the words fit |
| 9, 10 | praise | 37, 35 |
| 11, 12 | thanks for the help | 31, 38 |
| 13, 14 | duel: start, giving way | 44, 7 or 49 |
| 15-22 | praise and thanks to four named officers | not used |
| 23, 24 / 25, 26 / 27, 28 | the same again to a good friend: praise / thanks / duel start and end | 42, 41 / 38, 36 / 11 or 45, 49 or 50 |
| 29-36 | to four named officers again | not used (34 of Tadakatsu names nobody) |
| 37-50 | short forms of 9-22 | fillers |
| 51-64 | empty for almost everyone | |

- **CORRECTION [high]: 65 is Yukimura Sanada, not Tadakatsu. Tadakatsu is 81.** The Japanese lines say the name (row 65 x 81 + 41); the English ones do not. It is also his number in the order of moves and weapons (import_orochi.md). **Look at the Japanese text before a line is chosen:** the English one also leaves out names (Da Ji's 28707 is said to the vixen, Keiji's 12064 to his uncle).
- Others: 42 Cai Wenji, 43 Da Qiao, 44 Jiang Wei, 113 Fu Xi, 114 Nuwa, all by the names or titles they use. They have the same general lines, which would be a way to Japanese voices without the DW8 voice pack. Not built.

### Checks (2026-12-26)

- The seven files were made from the real games and decoded again: 35-41 real lines before, 39-48 now, the lines at -15.6 to -15.7 dB on average (stock middle -15.6), the shouts at -14.3 dB (stock middle -14.3), every clip and text within the limits. Longest line 13.9 s (Orochi X). Largest bank of shouts 1.87 MB (Kiyomori; Meng Huo's is 2.15).
- Orochi's new file ran through the game's own sound and dialogue code (`slot42_test`, `v3/3`, `v3/3j`, `v3/3k`, `v2/2`): 118,976 cases, 0 wrong.
- `officer.py orochi voice` with WO3U alone, as the installer starts it: 35 lines, no English voice, and it says so.
- `spoken_lines.py check <folder>`: every line of the table belongs to its speaker and has a voice. `tests/guest_voices_test.py`, `tests/installer_test.py`: passed.
- A line has to last a second (Sun Wukong's 18073 was too short).

### Not proven

Nobody has listened to a line, and nothing ran in the game. The choice of the scenario lines is by meaning, in both languages, and loosest at 13, 15, 22 and 45 for Orochi, Orochi X and Tadakatsu, who give few orders.
