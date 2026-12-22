# Engine extension: PS2 content in DW6_WIN.exe

Status: design plus an unwired code skeleton (`src/game/ps2content.cpp/.h`).
Nothing here has been built or run. All work was static: every VA and every
original byte below was read from `DW6 PC/DW6_WIN.exe` and checked against an
objdump of `.text` (instruction boundaries, disp32 values, call targets).

Goal: the PC exe holds the PS2 version's extra content:

- six Musou Modes (PS2 story rows 17-22);
- 13 scenarios, seven of them on existing maps;
- new movie ids;
- the PS2 starting roster (15 characters).

Related: `docs/re/stages.md` (map/battle files), `docs/re/scenario_port.md`
(converting PS2 scenario files).

## 1. Design

### 1.1 One id rule

A PS2 id at or above a PC sentinel shifts by +1. PC ids below the sentinel are
unchanged, so the existing save.dat stays valid.

| Id kind | PC sentinel | Mapping |
|---|---|---|
| Musou row | 0x11 (17), a live "none" value | PS2 rows 17-22 -> PC rows 18-23. Row 17 is a dummy pad, so row tables have 24 rows. |
| Scenario | 0x32 (50) | 0-49 unchanged; PS2 50-62 -> PC 51-63. |
| Battle | 0x18 (24) | PS2 24-28 -> PC 25-29 (phase 2). |
| Map | 0x17 (23) | PS2 23-27 -> PC 24-28 (phase 2). |
| Force | 0x11 = none (PS2 none = 0x14) | PS2 0x11-0x13 -> PC 0x12-0x14 in phase 2. Phase 1 maps them to Wei (2), Yuan Shao (12) and Han (0). |

Where the 0x11 row sentinel lives (all confirmed in the disassembly):

- `0x60D9F2 c7 40 74 11 00 00 00` in FUN_0060d9f0. The Musou-progress struct at
  flow+0x150 holds the row at +0x74, so this writes flow+0x1C4. The same init
  runs on the save object's +0x108 array (20 x 0x84 records), so the sentinel
  is also stored in save.dat.
- `0x404405 sub eax,0x11`: the resume test in FUN_004043e0.
- `0x5A3345 mov ecx,0x11` (empty slot) and `0x5A367A cmp ecx,0x11` +
  `0x5A367D setge bl` (select screen).
- `0x5AD511 cmp eax,0x11` + `0x5AD518 jge` in FUN_005ad1a0, which reads a
  progress record's +0x74.

Why scenario ids 51-63 are safe against 0x32:

- 0x32 is only ever written:
  - `4041B2`: `mov [esi+0x6B0],0x32` in FUN_00404180, next to map 0x17, mode
    0xC and difficulty 5;
  - `5B9A90`: Free Mode slot init;
  - `5B9F42`: `[ebx+0xB084] = 0x32`.
- No compare against 0x32 involves a scenario. The `cmp ...,0x32` at 42bbf9,
  43dbdf, 4d9b75, 506fdd, 507c48, 508464 and 508694 all test levels or
  percentages.
- Free Mode rejects ids >= 0x2D at 0x5BA160; the C-FREESEL cave replaces that
  test.
- Readers that clamp `s > 0x2C -> 0` (the save record readers) fall back to
  record 0 for new ids. They are either patched (C-FREEREC1/2, K-CLEAR) or
  display-only.

### 1.2 Phasing

- **Phase 1**:
  - the seven existing-map scenarios: PC 52 (Guan Du, map 4), 55 (map 8),
    56 (map 9), 60 (map 5), 61 (map 15), 62 (map 17) and 63 (map 2);
  - Yue Ying's Musou Mode (row 23: scenarios 14, 16, 56, 27, 36, 44). It is
    the only new row that uses no new map.
- **Phase 2** (design only, section 1.13): maps 24-28, battles 25-29, rows
  18-22, a 7-row select carousel, Free Mode beyond 19 battles.

A scenario is *playable* when it is 0-44, or when it is 51-63, on a map < 24,
and its scenario file is present (`ScenarioPlayable`). A new row is shown
only when all six of its scenarios are playable (`RowPlayable`).

### 1.3 Relocated tables

Each table is copied into the DLL, grown, and every disp32 that names it is
rewritten to the copy at the same offset (56 operands, section 2). Vanilla
contents are copied at install time from the running image, so the DLL embeds
only the PS2 additions.

| Table | Vanilla VA | Vanilla shape | New shape | New entries |
|---|---|---|---|---|
| Musou scenarios | 0x716BC8 | u8[17][6] | u8[24][6] | row 17 = 0; rows 18-23 from PS2 0x2AFD10 |
| Post-battle movie (gallery copy) | 0x716D00 | u8[17][6] | u8[24][6] | 0xC1 (none) |
| Ending movie (gallery copy) | 0x716D68 | u8[17] | u8[24] | 0xC1 |
| Force flags (FUN_00432600) | 0x716350 | u8[17][6][3] | u8[24][6][3] | zeros (= PS2, SLUS 0x2AE3A0) |
| Narration portraits | 0x711808 | u8[17*12][5] | u8[24*12][5] | PS2 table (`OVL_00.BIN` 0x345F0, rows 17-22 at 0x349EC); row 17 empty |
| Select art | 0x7135C8 | 16 B per row | 16 B x 24 | placeholder: donor row's sprite |
| Scenario -> battle | 0x716A60 | u8[52] | u8[80] | 0-50 vanilla (50 = vanilla pad 0); 51-63 PS2; 64-79 = 0x18 |
| Scenario -> map | 0x716A94 | u8[52] | u8[80] | 0-50 vanilla; 64-79 = 0x17 |
| Scenario forces | 0x716AC8 | u8[50][3] | u8[80][3] | pads = 0x11 |
| Scenario stars | 0x716B60 | u8[52] | u8[80] | PS2 |
| Scenario roster flag | 0x716B94 | u8[52] | u8[80] | PS2 (u32 on PS2, u8 on PC) |

Scenario tables have 80 entries, not 64. The banner-ordinal loop in
FUN_00571da0 (B-BANNERLOOP) scans ids 0-64 and reads `[s+4]` (up to 68).

The four movie flow tables (pre 0x716C30, mid 0x716C98, post 0x716D00,
end 0x716D68) are not relocated. They become u16 DLL tables read by caves
(section 1.8).

New scenario data (PC ids; PS2 ELF offsets: battle 0x2AFA90, map 0x2AFAD0,
forces 0x2AFB10, stars 0x2AFBD0, roster 0x2AFC10):

| PC (PS2) | battle | map | forces (PC) | stars | roster | phase |
|---|---|---|---|---|---|---|
| 51 (50) | 25 | 24 | 0 7 none | 1 | 0 | 2 |
| 52 (51) | 5 | 4 | 12 5 none | 0 | 0 | 1 |
| 53 (52) | 26 | 25 | 5 12 12 | 1 | 0 | 2 |
| 54 (53) | 27 | 26 | 1 5 none | 0 | 0 | 2 |
| 55 (54) | 9 | 8 | 14 9 none | 1 | 1 | 1 |
| 56 (55) | 10 | 9 | 4 3 none | 2 | 1 | 1 |
| 57 (56) | 28 | 27 | 3 2 none | 3 | 1 | 2 |
| 58 (57) | 29 | 28 | 2 4 none | 4 | 1 | 2 |
| 59 (58) | 29 | 28 | 4 2 none | 5 | 1 | 2 |
| 60 (59) | 6 | 5 | 2 16 1 | 5 | 1 | 1 |
| 61 (60) | 16 | 15 | 2 3 none | 3 | 1 | 1 |
| 62 (61) | 18 | 17 | 2 4 none | 5 | 1 | 1 |
| 63 (62) | 2 | 2 | 7 11 none | 2 | 0 | 1 |

### 1.4 Row -> character indirection

On PC a row id equals the character id (rows 0-16 = chars 0-16). New rows
use `kRowChar`:

| Row | Char |
|---|---|
| 18 | Cao Pi (22) |
| 19 | Zhang He (20) |
| 20 | Ling Tong (27) |
| 21 | Taishi Ci (23) |
| 22 | Ma Chao (30) |
| 23 | Yue Ying (40) |

Name order checked against the exe's reversed name list. Kingdoms come from
FUN_00423490 over the 0x716A2C grid (PS2 grid identical): 20 and 22 are Wei
(0), 23 and 27 Wu (1), 30 and 40 Shu (2).

Every site where row and character meet:

| Site | Vanilla | Change |
|---|---|---|
| 0x4042A7 (Musou start) | `[flow+0x69C] = row` | C-ROW2CHAR: `= row2char[row]` |
| 0x404326 | `row %= 17` | B-MOD17: removed |
| 0x42C5A5 (unlock conditions, by char) | cleared[char < 17 ? char : 0] | C-LASTCH: cleared[char2row(char)]; side save for rows >= 18 |
| 0x5A4B68 (select, cleared mark) | cleared[row < 17 ? row : 0] | C-SELCLEARED |
| 0x60E8B0 (cleared rows per kingdom) | kingdom(row as char) | D-KCOUNT adds side rows by kingdom(row2char) |
| 0x60E8F0 (any row cleared) | rows 0-16 | D-ANYCLR also checks side rows |
| FUN_005a3320 (select build) | rows 0-16 | D-SELBUILD post-hook |
| 0x42CC76 `cmp edx,0x66` (unlock bitmask) | rows 0-16 | not patched: new rows unlock through the roster, not this mask |
| 0x42C7EE char loop from 0x11 | chars | not patched (characters, not rows) |
| 0x5AD59D (story-save slot icon, FUN_005ad1a0) | face cell = slot record row (+0x74) | K-SLOTICON: `Row2Char(row)` before FUN_00570e40 |

Story-save slots: save+0x108 holds 20 records of 0x84 bytes, each a copy of
flow+0x150 (FUN_0060e970 saves, FUN_0060e930 resumes), so record+0x74 is the
row and must stay one. The slot list FUN_005ad1a0 passes that row to
FUN_00570e40 (face grid 0x713558, 4x16 cells, character-indexed): Cao Pi's
row 18 drew Xiahou Yuan (character 18). The slot load FUN_005ac900 treats
row >= 0x11 as empty (0x5AC990/0x5AC9A0), fixed by B-LOADROW.

Checked and clean (character ids, not rows): the other FUN_00570e40 callers
(0x56ADF1, 0x56B062 dialog `+0x28D8`, sentinel 0x48; 0x5EFB6F log entry,
0x48; 0x604D74 `< 0x29`), FUN_00570ee0 callers (0x5A8D94 char select
`+0x8210`; 0x5E3AF7 via FUN_005e3aa0, whose `+0x13020` comes from a
13-wide character grid at `+0x243C` (0x5E226A), none 0x29; 0x5E4291
`+0x1B50`, none 0x29), FUN_00423490 callers 0x5A7934 and 0x5B9BAF (char
loops). The flow row's other readers index row tables that are relocated
(0x5A02D2 -> +0x3908 -> 0x5A1226 select art, 0x5A2092 battle).
Not traced: 0x404424 hands `{row, flow+0x1C8}` to screen request 2
(FUN_00407820/FUN_00407890); the receiver's use of the row is unknown.

### 1.5 Raised bounds

Each has its VA and original bytes in section 2.

- B-BANNERLOOP `0x571EA2 83 FA 33 -> 83 FA 42`.
- B-SLOTEMPTY `0x5A367D setge -> sete`: only 0x11 is empty.
- B-PROGROW `0x5AD518 jge -> je`: progress rows 18-23 are valid.
- B-LOADROW `0x5AC9A0 jge -> je`: a story-save slot on rows 18-23 can be loaded.
- B-MOVGATE `0x5B25E6 cmp eax,0xC1 -> 0x100`.
- Free Mode `cmp esi,0x2D` / `cmp esi,0x2C` and the record clamps: caves C-FREESEL, C-FREEREC1, C-FREEREC2.

Not patched, with reasons:

- `0x420874 cmp eax,0x12` (battle <= 18).
- FUN_005a5110 (switch on s-0x2D; challenge modes only).
- FUN_00555500 (0x2F; challenge).
- The 0x403843 demo picker.
- 0x4F5CC1 and 0x4D4C1D (other objects).
- The difficulty-tab loops at 0x5B9B7E, 0x5B9BC6 and 0x5C6F05 (optional).

No row-related 0x1E bound exists.

### 1.6 Side save `save_ps2.dat`

It lives next to save.dat (Documents\KOEI\Dynasty Warriors 6\Savedata\; the
game builds the folder with SHGetSpecialFolderPathA(CSIDL 5) in FUN_006103b0,
into the buffer at 0x7E67B0). save.dat's layout, size (0x33D18) and checksum
are never changed.

```
"DW6PS2SV" | u32 version=1 | u32 size | u8 roster_applied | pad[3]
SideRow rows[24]   // 4 B, as save+0x29C4: [0] unlocked, [1] cleared
SideScn scn[64]    // 0x14 B, as save+0x2640: +0xC cleared, +0xD rank bits, +0x10 available
u32 crc32          // over everything before it
```

How save.dat moves:

- The live object is at 0x7B2A88 (FUN_0060e550) and the staging buffer at
  0x77EAA8 (FUN_004033a0).
- Disk I/O runs on a worker thread through FUN_00403250:
  - FUN_00610880 writes (via 0x610500: CreateFileA, WriteFile 0x33D18);
  - FUN_00610830 reads.
  - Both return 0 on success.
- The live object changes only through memcpy (0x6AE490, cdecl):
  - staging -> live at 0x5BE8FB and 0x5D0FB8;
  - live -> staging at 0x5A5A69, 0x5ACC06, 0x5D0A0F, 0x5FBCBF and 0x60A445.

The side save follows the same path at the same moments. The DLL keeps two
side states that mirror the two save objects: `g_side` (live) and
`g_staging_side` (staging). Every disk write uses the staging mirror, so a
write can never carry an unset or stale state:

| Moment | Hook | Action |
|---|---|---|
| live -> staging copy | K-STORE1-5 | `g_staging_side = g_side` |
| save.dat written OK | D-SAVEW post | write `g_staging_side` (tmp file + MoveFileEx) |
| save.dat read OK | D-SAVER post | `g_staging_side` = file (CRC, magic, size checked), else reset (roster_applied = 0) |
| staging -> live copy | K-LOAD1/2 | `g_side = g_staging_side`; if `roster_applied == 0`, apply the PS2 roster once |
| new save | D-NEWSAVE post | roster into the object; reset + roster into the mirror of that object (live 0x7B2A88 or staging 0x77EAA8, constructor call at 0x4031E6) |

Only the five memcpy sites move data between the objects (section 1.6 list),
so the mirrors cannot drift unless another copy path exists (open question).

A new row counts as unlocked when `side.rows[r].unlocked` is set or its
character's record is unlocked (save+0xBFC + char*0xA8; confirmed by
FUN_0060e5d0).

If the DLL is removed, save.dat still loads. The only leak is an in-progress
Musou run on a new row or scenario: row ids >= 18 in the +0x108 records' +0x74
and a scenario id >= 51 at +0x3390 (both unconfirmed). An optional,
off-by-default scrub of the staging copy is left as a TODO in `LiveToSave`.

### 1.7 Starting roster

The PC new-save routine FUN_0060e5d0 unlocks chars 0, 1, 2, 5, 6, 7, 10, 11
and 12, their rows, and each row's first scenario (stack list at 0x60E617;
`[+0xBFC + c*0xA8] = 1`, `[+0x29C4 + r*4] = 1`, `[+0x2650 + s*0x14] = 1`).
The PS2 adds six:

- characters 20, 22, 23, 27, 30 and 40 unlocked;
- first-chapter scenarios: 3, 16, 0 and 14 go into the save; 52 and 54 go
  into the side save;
- side rows 18-23 unlocked;
- `roster_applied = 1`.

New saves get this from D-NEWSAVE. Existing saves get it once, at the first
load without a valid side file.

### 1.8 Movies

- **Flow tables.** Four u16 DLL tables (`g_mov_pre/mid/post[24*6]`,
  `g_mov_end[24]`, 0xFFFF = none) are read by caves at the four flow sites
  (C-MOVPRE, C-MOVMID, C-MOVPOST, C-MOVEND). u8 is not enough: the PS2
  pre-movie table uses 0xC1 = 193 as a real id (row 18 chapter 1), but 0xC1
  is the PC "none".
- **New row ids.** From PS2 tables 0x2AFDA0 / 0x2AFE30 / 0x2AFF50 / 0x2B0070:
  - row 18: 203-212;
  - row 19: 193-202;
  - row 20: 223-232;
  - row 21: 213-222;
  - row 22: 233-242;
  - row 23: 243-252.
- **Screen gate.** B-MOVGATE raises the movie-screen gate to 0x100, so ids
  193-255 play and 0xFFFF is skipped.
- **Files.** FUN_006231d0 formats `movie%03d.wmv` with no bound. The
  `movies.cpp` redirect serves `mods\movie\movieNNN.wmv`. At install time any
  new id whose file is missing becomes none.
- **Gallery.** The gallery readers (0x42CE28, 0x42CE86) keep u8 relocated
  copies, with 0xC1 for the new rows.
- **Id -> file mapping (resolved).** The PS2 player maps a movie id to an archive
  entry (0x17D16C / 0x17E810); the PC ids are the same ids, so `kNewMov*` stand as
  they are. Ids 193-252 are converted as `mods\movie\movie193-252.wmv`
  (`tools/ps2/movie_ids.py`, `docs/formats/ps2_movies.md`).

### 1.9 Text (.mes)

Every fetch is inline and bound-checked against the file's own count (+0x28),
falling back to "" at 0x71E1FB. Whole replacement files can therefore go
through the loose-file overrides, with no code change except the loading text:

| File | Index | New layout |
|---|---|---|
| stsel_e.mes | row | 24 entries: PC 0-16, one empty, then PS2 1459 entries 17-22 |
| snsel_e.mes | scenario | 64: PC 0-44, 45-50 empty, then PS2 1460 entries 50-62 |
| narration_e.mes | row*12 + chapter*2 + page | 288: PC 0-203, 12 empty, then PS2 1461 entries 204-275 |
| loading_e.mes | page 0: scenario; bios 50 + char (0x5AB57E `add eax,0x32`) | 13 strings appended after entry 91; C-LOADTXT maps s 51-63 to 92-104 |

### 1.10 Scenario files

- **The one load site.** `0x429D42 add eax,0xC9 / push / call 0x520E20`.
  FUN_00520e20 takes ESI = out pointer and `[esp+4]` = entry, and does
  `ret 4`. FUN_00402270 bounds the entry below 0x624 and reads synchronously.
- **Why new ids can't just extend the range.** 0xC9 + 50 = 0xFB is
  `algo/algdata.bin` and 0xFC is alg00, so new ids collide with real files.
- **Fix (K-SCNFILE).** For s = 51-63, the thunk repoints surrogate entry 250
  (`scenario/49sn_e.bin`) to a virtual byte range, loads it, and restores the
  entry. A mutex covers the swap.
- **File location.** `mods\ps2\scenario\NNsn_e.bin` (see `scenario_port.md`).
- **Needs a new loose_files API** (declared, not implemented):
  - `int RegisterVirtualFile(path)`, called before the first BIN open; it also
    forces loose_files' IAT hooks to install;
  - `bool VirtualFileRange(id, &offset, &size)`.

  loose_files must also skip `mods\ps2\` in ScanMods.

### 1.11 Select screen and Free Mode

**Select screen.** FUN_005a3320 (called once from 0x5A2EBB, ESI = this, plain
ret) builds columns:

| Field | Meaning |
|---|---|
| +0x2C | column count |
| +0x30[4] | rows per column |
| +0x44[4] | kingdom per column |
| +0x54[4][5] | row ids |
| +0x40 / +0xA4[] | tab list: 0, 1, 2, then 3 if any row cleared, then 4 |
| +0xB8 | selected column |
| +0xBC[4] | selection per column |
| +0xC | pointer to the last {row, tab} |

The screen is a rotating ring with five physical slots (widgets at +0x74B4,
5 stack records in the layout function). Vanilla Wei, Wu and Shu already hold
five each; Other holds two (15, 16). Full analysis: `story_select.md`.

The select screen uses design A of `story_select.md`, "5 visible of m". The
[4][5] layout stays:

- **D-SELBUILD** (post-hook) builds each column's full list: the vanilla rows,
  then each unlocked new row of that kingdom, so up to 7. A column with
  m ≤ 5 is written as is. A column with m = 6-7 keeps 5 slots, centred on the
  last pick. It also inserts tab 3 when only a side row is cleared.
- **K-SELPREV / K-SELNEXT** step the window: one slot, the one passing the back
  of the ring, gets the next hidden story.
- **K-SELTICK** writes that slot at frame 6 of the rotation, so it first shows
  at frame 7, at 180°.
- The logic lives in `src/game/sel_wheel.h`, tested on the host by
  `tests/sel_wheel_test.cpp`.

Every vanilla reader of +0x54 sees valid row ids. B-SLOTEMPTY makes only 0x11
count as empty, and C-SELCLEARED serves the cleared mark. The ring art is
indexed by row (R-WHEEL_ART at 0x712008/0x712018, R-WHEEL_W at 0x712258), so
it is relocated with donor art for rows 17-23. Without that, rows ≥ 17 read
past the table, which is a likely crash.

`[Content] ps2_select_all=1` is a debug setting. It shows new rows whose
scenarios are not all installed, so the ring can be tested before the
scenarios exist. Do not start those rows.

C-SELREAD1/2/3 (design B, a real 7-slot ring) stay verified and not applied.

**Free Mode.** FUN_005b9a70 (from 0x5B9647; ESI = this) builds:

- +0x28: battle count;
- +0x7C[19]: battle ids;
- +0x2C[19]: scenario counts;
- +0xC8[19][4]: scenario ids;
- +0x20C / +0x210: current battle / scenario index.

D-FREELIST post-inserts each playable 51-63 whose side record is available,
under its battle. All phase 1 scenarios fit within four per battle:

| Battle | Vanilla scenarios | Count after |
|---|---|---|
| 5 | 8, 9 | 3 |
| 9 | 18 | 2 |
| 10 | 19-21 | 4 |
| 6 | 10-12 | 4 |
| 16 | 38-40 | 4 |
| 18 | 43, 44 | 3 |
| 2 | 3-5 | 4 |

Selecting goes through C-FREESEL (record from the side save). The record
panels go through C-FREEREC1/2.

**Banner ordinal.** The scenario ordinal stays at most 3 (vanilla battles 11
and 13 already reach 3).

### 1.12 Post-battle commit (K-CLEAR)

- **Call.** FUN_0042cb60 has one caller, 0x609E9A: EAX = results, two stack
  args, `ret 8`. It reads the flow object at 0x775018: scenario +0x6B0, row
  +0x1C4, chapter +0x1CC, mode +0x694 (2 = Musou). It clamps `s > 0x2C` to
  record 0 and `row >= 17` to row 0.
- **Pre.** Snapshot save record 0 (+0x2640) and row record 0 (+0x29C4). If
  s >= 51, copy `side.scn[s]` into record 0.
- **Post.**
  - If s >= 51: copy record 0 back to `side.scn[s]` and restore record 0.
  - If Musou and row >= 18:
    - at chapter 5: set `side.rows[row].cleared` and restore row 0's cleared
      byte;
    - otherwise, if the next scenario is >= 51: set its side `available` and
      restore record 0's available byte.

### 1.13 Phase 2: maps 24-28 and battles 25-29 (design only)

- **Map files.** Per-call-site virtual archive redirects for each map file
  family (entry = family base + map; map 23 already aliases the next family),
  using the same surrogate-entry technique as K-SCNFILE.
- **Per-map exe tables.** Relocate 0x753B70, 0x74EB5C and 0x715660, plus the
  inline per-map tables in FUN_0058fc90 (no bound check), FUN_00591900 and
  FUN_00598300.
- **Bounds.** The `< 0x17` check in sndstg (0x59A010) and the `< 0x12`
  briefing checks.
- **Battle names.** Relocate 0x74FA70 to 30 entries (bound 0x18 in
  FUN_005bc010). Raise the banner bounds `cmp ebp,0x18` at 0x571F24 and
  0x571FC4.
- **Free Mode.** It needs a DLL-side list: 19 battles x 4 slots overflows
  (+0x7C[19], +0x2C, +0xC8[19][4] packed against +0x1F8). Done: 32-column
  DLL arrays (battle_ids.md §10).
- **Forces.** Force names 0x74F9F0 (17 entries) need "Cao Pi's Forces" and the
  other PS2 forces 0x12-0x14.
- **Select screen.** The 7-row select carousel (section 1.11).

## 2. Patch list

87 verified sites:

- 52 disp32 relocations (`R-`);
- 35 code sites (`B-` byte edit, `C-` cave, `K-` call redirect, `D-` MinHook
  detour).

Phase 1 applies 84 of them; C-SELREAD1/2/3 are deferred. Original bytes were
read from the exe by `patches.py`, which also asserts each disp value and
call target. For `R-` rows, "New" is the DLL table plus the same offset.

How caves work: the site is overwritten with `jmp thunk` (padded with NOPs),
and the thunk returns with `jmp dword ptr [back]`. Flags the following jcc
depends on are set by the thunk.

| Id | VA | Original bytes (from the exe) | New | Behaviour | Risk |
|---|---|---|---|---|---|
| R-MUSOU_SCN | 0x4042F3 | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x4043C8 | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x42CC5A | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x42CDF7 | `C9 6B 71 00` | new_musou_scn + 1 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x5A209F | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x5AD53E | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x5AE391 | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x60E684 | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x60E6C7 | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MUSOU_SCN | 0x60E70A | `C8 6B 71 00` | new_musou_scn + 0 | disp32 -> DLL table, same offset | Low |
| R-MOV_POST_GAL | 0x42CE28 | `00 6D 71 00` | new_mov_post_gal + 0 | disp32 -> DLL table, same offset | Low |
| R-MOV_END_GAL | 0x42CE86 | `68 6D 71 00` | new_mov_end_gal + 0 | disp32 -> DLL table, same offset | Low |
| R-FORCEFLAG | 0x4326A1 | `50 63 71 00` | new_forceflag + 0 | disp32 -> DLL table, same offset | Low (zeros = PS2) |
| R-FORCEFLAG | 0x4326A8 | `52 63 71 00` | new_forceflag + 2 | disp32 -> DLL table, same offset | Low (zeros = PS2) |
| R-NARR_PORTRAIT | 0x5AE798 | `09 18 71 00` | new_narr_portrait + 1 | disp32 -> DLL table, same offset | Low (PS2 data) |
| R-NARR_PORTRAIT | 0x5B0272 | `09 18 71 00` | new_narr_portrait + 1 | disp32 -> DLL table, same offset | Low (PS2 data) |
| R-NARR_PORTRAIT | 0x5B03EF | `08 18 71 00` | new_narr_portrait + 0 | disp32 -> DLL table, same offset | Low (PS2 data) |
| R-STSEL_ART | 0x5A1256 | `C8 35 71 00` | new_stsel_art + 0 | disp32 -> DLL table, same offset | Med (placeholder art; atlas full) |
| R-STSEL_ART | 0x5A4B14 | `C8 35 71 00` | new_stsel_art + 0 | disp32 -> DLL table, same offset | Med (placeholder art; atlas full) |
| R-STSEL_ART | 0x5AD5DF | `C8 35 71 00` | new_stsel_art + 0 | disp32 -> DLL table, same offset | Med (placeholder art; atlas full) |
| R-WHEEL_ART | 0x5A3EFB | `18 20 71 00` | g_wheel_art + 0x10 | disp32 -> DLL table, same offset (story_select.md §3) | Med (placeholder donor art) |
| R-WHEEL_ART | 0x5A3FAE | `18 20 71 00` | g_wheel_art + 0x10 | disp32 -> DLL table, same offset | Med (placeholder donor art) |
| R-WHEEL_ART | 0x5A401E | `08 20 71 00` | g_wheel_art + 0 | disp32 -> DLL table, same offset | Med (placeholder donor art) |
| R-WHEEL_W | 0x5A3E88 | `58 22 71 00` | g_wheel_w + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_BATTLE | 0x420870 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571DEA | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571DF5 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E06 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E0C | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E23 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E36 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E49 | `62 6A 71 00` | new_scn_battle + 2 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E54 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E63 | `63 6A 71 00` | new_scn_battle + 3 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E72 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E81 | `64 6A 71 00` | new_scn_battle + 4 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x571E90 | `61 6A 71 00` | new_scn_battle + 1 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5A20A6 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5AD545 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5AE398 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5B9AE5 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5BB63E | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_BATTLE | 0x5C27B0 | `60 6A 71 00` | new_scn_battle + 0 | disp32 -> DLL table, same offset | Med: 19 operands incl. base+1..+4 and a `sub` immediate must move together |
| R-SCN_MAP | 0x4042FA | `94 6A 71 00` | new_scn_map + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_MAP | 0x4043CF | `94 6A 71 00` | new_scn_map + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_MAP | 0x40494C | `94 6A 71 00` | new_scn_map + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_MAP | 0x404D38 | `94 6A 71 00` | new_scn_map + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_MAP | 0x4073D3 | `94 6A 71 00` | new_scn_map + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_FORCES | 0x5BB41C | `C8 6A 71 00` | new_scn_forces + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_FORCES | 0x5BB6E8 | `C8 6A 71 00` | new_scn_forces + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_FORCES | 0x5BB6F3 | `C9 6A 71 00` | new_scn_forces + 1 | disp32 -> DLL table, same offset | Low |
| R-SCN_FORCES | 0x5BB6FB | `CA 6A 71 00` | new_scn_forces + 2 | disp32 -> DLL table, same offset | Low |
| R-SCN_FORCES | 0x5BC267 | `C8 6A 71 00` | new_scn_forces + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_STARS | 0x528850 | `60 6B 71 00` | new_scn_stars + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_STARS | 0x5BA41C | `60 6B 71 00` | new_scn_stars + 0 | disp32 -> DLL table, same offset | Low |
| R-SCN_ROSTER | 0x42A250 | `94 6B 71 00` | new_scn_roster + 0 | disp32 -> DLL table, same offset | Low |
| B-MOD17 | 0x404326 | `B8 79 78 78 78 F7 EF C1 FA 03 8B C2 C1 E8 1F 03 C2 8B C8 C1 E1 04 03 C8` | 33 C9 + 22x90 | FUN_00404310: drop `row = chosen % 17` (ecx := 0) | Low |
| B-BANNERLOOP | 0x571EA2 | `83 FA 33` | 83 FA 42 | FUN_00571da0 ordinal loop bound 0x33 -> 0x42 (scans ids 0..64) | Low (reads to s+4 = 69 < 80) |
| B-SLOTEMPTY | 0x5A367D | `0F 9D C3` | 0F 94 C3 | select screen: `setge bl` -> `sete bl` (empty = row==0x11 only) | Low |
| B-PROGROW | 0x5AD518 | `0F 8D 64 03 00 00` | 0F 84 64 03 00 00 | FUN_005ad1a0: `jge` -> `je` (Musou-progress row 18-23 valid) | Med (row 17 dummy now accepted) |
| B-LOADROW | 0x5AC9A0 | `7D 52` | 74 52 | FUN_005ac900 slot load: `cmp [save+0x17C+slot*0x84],0x11` (0x5AC990) `jge` -> `je` (rows 18-23 load; 0x11 stays empty) | Low |
| B-MOVGATE | 0x5B25E6 | `3D C1 00 00 00` | 3D 00 01 00 00 | movie screen gate `cmp eax,0xC1` -> 0x100 | Med: other per-movie-id tables past the gate not traced |
| C-ROW2CHAR | 0x4042A7 | `89 BE 9C 06 00 00` | jmp cave; nop | FUN_00404270 `mov [esi+0x69C],edi` -> char = row2char[row]; back 0x4042AD | Low |
| C-MOVPRE | 0x404547 | `0F B6 84 50 30 6C 71 00 3D C1 00 00 00 7D 27` | jmp cave | pre-chapter movie: u16 table; jge 0x40457D / back 0x404556 | Low |
| C-MOVMID | 0x404649 | `0F B6 84 4A 98 6C 71 00 3D C1 00 00 00 7D 27` | jmp cave | post-select movie: u16; jge 0x40467F / back 0x404658 | Low |
| C-MOVPOST | 0x4046C9 | `0F B6 84 50 00 6D 71 00 3D C1 00 00 00 7D 27` | jmp cave | post-battle movie: u16; jge 0x4046FF / back 0x4046D8 | Low |
| C-MOVEND | 0x40475A | `0F B6 88 68 6D 71 00` | jmp cave; nop2 | ending movie: ecx = u16 end[row]; back 0x404761 | Med: vanilla has no none test here; relies on gate (B-MOVGATE) |
| C-SELREAD1 | 0x5A3663 | `8B 85 B8 00 00 00 8D 0C 80 03 8C 85 BC 00 00 00 53 8B 4C 8D 54` | jmp cave | select: ecx = rows[k*7+sel[k]]; push ebx; back 0x5A3678 (not applied in phase 1) | DEFERRED (phase 2) |
| C-SELREAD2 | 0x5A39B9 | `8D 0C 80 03 8C 85 BC 00 00 00 8B 44 8D 54` | jmp cave | select confirm: eax = rows[k*7+sel[k]]; back 0x5A39C7 (not applied in phase 1) | DEFERRED (phase 2) |
| C-SELREAD3 | 0x5A45D0 | `8D 0C 80 F3 0F 11 0C 24 0F 5A C0 03 D1 8B 4C 97 54` | jmp cave | select draw: ecx = rows[eax*7+edx] (+re-run 3 SSE ops); back 0x5A45E1 (not applied in phase 1) | DEFERRED (phase 2); EDX = carousel slot index |
| C-SELCLEARED | 0x5A4B68 | `83 F9 11 7C 02 33 C9 80 BC 88 C5 29 00 00 00` | jmp cave | select: cleared mark for row at +0x74AC (side save for 18-23); back 0x5A4B77 with ZF | Low: exit EAX/ECX/EDX equal vanilla |
| C-LASTCH | 0x42C5A5 | `83 FD 11 8B D8 8B C5 7C 02 33 C0 80 BC 87 C5 29 00 00 00` | jmp cave | FUN_0042c540: cleared check by char -> row (char2row), side save; ebx=eax kept; back 0x42C5B8 with ZF | Low: exit EAX/EBX equal vanilla |
| C-FREESEL | 0x5BA160 | `83 FE 2D 89 B7 84 B0 00 00 7D 35 E8 E0 43 05 00 3B F3 8B CE 7C 05 83 FE 2C 7E 02 33 C9 8D 14 89 38 9C 90 4C 26 00 00` | jmp cave | Free select: accept 51-63; record +0x0C via RecordFor(); back 0x5BA187 / 0x5BA1A0 | Med: skips the FUN_0060e550 getter call |
| C-FREEREC1 | 0x5BA5D3 | `85 F6 8B CE 7C 05 83 FE 2C 7E 02 33 C9` | jmp cave | Free record panel: R = RecordFor(esi); ecx := 0; eax := R-0x2640 (eax is the save base only for the two uses at 0x5BA606/0x5BA60E); back 0x5BA5E0 | Low |
| C-FREEREC2 | 0x5BB9C8 | `8B 8E 84 B0 00 00 83 F9 2C 76 02 33 C9` | jmp cave | Free record panel 2: R = RecordFor([esi+0xB084]); ecx := 0; eax := R-0x2640 (used once at 0x5BB9E9); back 0x5BB9D5 | Low (EDX dead, checked) |
| C-LOADTXT | 0x5AB44E | `8B 07 3B 41 28` | jmp cave | loading text page 0: idx = s<51 ? s : 92+(s-51); cmp eax,[ecx+0x28]; back 0x5AB453 | Low |
| C-NARRVOICE | 0x5AE859 | `8D 9E E4 0E 00 00` | jmp cave | narration voice: ebx = esi<204 ? esi+0xEE4 : 0xFB0 (silent); back 0x5AE85F (docs/re/story_text.md 3) | Low |
| K-SCNFILE | 0x429D4A | `E8 D1 70 0F 00` | call Thunk_LoadScenario | scenario file load `push 0xC9+s; call FUN_00520e20`: new ids -> virtual entry | High: surrogate entry swap + new loose_files API |
| K-CLEAR | 0x609E9A | `E8 C1 2C E2 FF` | call Thunk_ClearCommit | only call of FUN_0042cb60 (eax + 2 args, ret 8): pre/post side-save fixups | High: record-0 swap logic |
| D-SELBUILD | 0x5A3320 | `83 EC 0C 53 55 57` | MinHook | FUN_005a3320 select-list build (ESI=this, plain ret) -> post-hook: append unlocked, playable rows 18-23 to their kingdom column or Other; keeps [4][5]; restores last pick; adds tab 3 | Med: post-hook; unfound readers of +0x54 |
| D-KCOUNT | 0x60E8B0 | `53 55 8B 6C 24 0C` | MinHook | FUN_0060e8b0 cleared-per-kingdom (eax=save, [esp+4]=k, ret 4) | Low |
| D-ANYCLR | 0x60E8F0 | `33 C0 81 C1 C5 29` | MinHook | FUN_0060e8f0 any-cleared (ecx=save, returns al) | Low |
| D-NEWSAVE | 0x60E5D0 | `83 EC 24 53 55` | MinHook | FUN_0060e5d0 new-save defaults (ESI=save) -> post: PS2 roster | Low |
| D-FREELIST | 0x5B9A70 | `83 EC 08 53 55 57` | MinHook | FUN_005b9a70 Free list build (ESI=this) -> post-hook: copy the vanilla columns into 32-column DLL arrays (C-FL/R-FL), add playable, available 51-63 (<=4 per battle), PS2 order (battle_ids.md §10) | Med: tab fields +0x1F8/+0x78 not recomputed |
| K-LOAD1 | 0x5BE8FB | `E8 90 FB 0E 00` | call Thunk_SaveToLive | memcpy(live<-staging, 0x33D18): after copy: g_side = staging mirror; roster once | Med |
| K-LOAD2 | 0x5D0FB8 | `E8 D3 D4 0D 00` | call Thunk_SaveToLive | memcpy(live<-staging, 0x33D18): after copy: g_side = staging mirror; roster once | Med |
| K-STORE1 | 0x5A5A69 | `E8 22 8A 10 00` | call Thunk_LiveToSave | memcpy(staging<-live, 0x33D18): after copy: staging mirror = g_side | Low |
| K-STORE2 | 0x5ACC06 | `E8 85 18 10 00` | call Thunk_LiveToSave | memcpy(staging<-live, 0x33D18): after copy: staging mirror = g_side | Low |
| K-STORE3 | 0x5D0A0F | `E8 7C DA 0D 00` | call Thunk_LiveToSave | memcpy(staging<-live, 0x33D18): after copy: staging mirror = g_side | Low |
| K-STORE4 | 0x5FBCBF | `E8 CC 27 0B 00` | call Thunk_LiveToSave | memcpy(staging<-live, 0x33D18): after copy: staging mirror = g_side | Low |
| K-STORE5 | 0x60A445 | `E8 46 40 0A 00` | call Thunk_LiveToSave | memcpy(staging<-live, 0x33D18): after copy: staging mirror = g_side | Low |
| K-SELPREV | 0x5A38BA | `E8 E1 04 00 00` | call Thunk_SelPrev | SelStep(this, EDI, 0), then jmp FUN_005a3da0 | Low (in-game check pending) |
| K-SELNEXT | 0x5A3925 | `E8 76 04 00 00` | call Thunk_SelNext | SelStep(this, EDI, 1), then jmp FUN_005a3da0 | Low (in-game check pending) |
| K-SELTICK | 0x5A31E2 | `E8 29 0C 00 00` | call Thunk_SelTick | FUN_005a3e10, then SelTick(ESI): pending slot write at frame >= 6 | Low (in-game check pending) |
| K-SLOTICON | 0x5AD59D | `E8 9E 38 FC FF` | call Thunk_SlotIcon | FUN_005ad1a0 slot icon: EAX = slot record row (0x5AD50E) -> Row2Char, then jmp FUN_00570e40 (ECX widget, EDI pos, ret 8) | Low (rows 0-17 unchanged) |
| K-EVENTBGM | 0x540196 | `E8 E5 DA FF FF` | call Thunk_EventBgm | event action 70 -> FUN_0053dc80 (EAX = record): PS2-only BGM 40/41/42 -> PC 2/6/14 in [rec+4], then jmp 0x53DC80 (stages.md "Battle music") | Low (in-game check pending) |
| D-SAVEW | 0x610880 | `51 56 57 E8 78` | MinHook | FUN_00610880 write save.dat (worker thread) -> also write save_ps2.dat | Med: assumes no stack args; worker thread |
| D-SAVER | 0x610830 | `51 56 57 E8 48` | MinHook | FUN_00610830 read save.dat -> also read save_ps2.dat into the staging mirror | Med: assumes no stack args; worker thread |

### 2.1 Ling Tong's hit chain (`src/game/ps2hits.cpp`, separate from the 87 above)

Ling Tong gets the PS2's three-box hit chain for his sectional staff (weapon family 27, model ids 0x54-0x56). Analysis: `weapons_hits_effects.md` §9.6.

- **Gate.** `InstallPs2Hits(ps2_content)` runs from `DllMain` after `InstallPs2Content`, with its own verify-all-then-write pass. Stage 1-2 only verifies; stage 3 patches.
- **Only with the PS2 staff.** Stage 3 writes nothing unless the loose `mods\action\weapon\model\W084_Ryoutou0.g1m` maps G1A ids 1-3 to joints. The stock `W084` has one joint.
- **Runtime guard.** C-HITFAM27 and C-HITCACHE also check that the loaded model has at least 4 index entries, so a loose file that did not load falls back to the stock box.
- **Status.** Built, not run in game. All five sites are caves.

| Id | VA | Original bytes (from the exe) | New | Behaviour | Risk |
|---|---|---|---|---|---|
| C-HITFAM27 | 0x5202D5 | `83 FE 27 89 17` | jmp cave | FUN_00520120 family switch, param 0: family 27 and loaded weapon model index count >= 4 -> count 3, joints 1/2/3, shape 1, node 0, return 1 (PS2 0x1E80E8); else replay + back 0x5202DA (jne) | Low |
| C-HITHALF | 0x520458 | `F3 0F 10 41 54` | jmp cave | FUN_00520370 types 2/3: rows 81-83 call FUN_00520120(0); nonzero -> stock tail 0x520497 (full length, PS2 0x1E7D70); else / zero -> replay movss + back 0x52045D | Low |
| C-HITCACHE | 0x5026A9 | `3C 78 72 19 3C 7A 77 15` | jmp cave; 3x90 | FUN_00502110 weapon branch: model ids 0x54-0x56 (index count >= 4) cache joints 1/2/3 to +0xC0/+0x100/+0x140 via FUN_00501020; 0x78-0x7A -> 0x5026B1; else 0x5026C6 | Low (runs per frame for that weapon) |
| C-HITEXT1 | 0x51C925 | `8B 83 98 00 00 00` | jmp cave; 90 | FUN_0051c4e0 reach term: rows 81-83 with count +0x44 == 3: type 1 -> backward 0x51C959, other types -> forward 0x51C935 (PS2 0x1EA668); else replay + back 0x51C92B | Low (differs only while a reach bonus is active) |
| C-HITEXT2 | 0x51D6B8 | `8B 9B 98 00 00 00` | jmp cave; 90 | FUN_0051d2e0, the same (backward 0x51D6D3, forward 0x51D6C8, PS2 0x1EB628); else replay + back 0x51D6BE | Low |

No other module patches these ranges (checked against `src/`).

## 3. C++ skeleton (`src/game/ps2content.cpp`)

Unwired, with a TODO at the top; not in CMakeLists.txt or dllmain.cpp.

- **Data.**
  - PS2 tables already in PC ids: `kRowChar`, `kNewMusouScn`,
    `kNewMov*`, `kNewScn`, `kRosterChars`.
  - DLL tables `g_*`, filled by `BuildTables()` from the vanilla image plus
    the PS2 additions.
- **Patch arrays.**
  - `kRelocs`: 11 tables, 52 `Disp{va, expect}`.
  - `kSites`: 45 applied sites; `kDeferredSites`: 3.
  - Each site carries its original bytes and a mark: `kBytesOk` (bytes and
    register use checked) or `kSemOpen` (bytes checked, some meaning inferred;
    the comment says what).
  - kSemOpen sites: B-MOVGATE, C-MOVEND, C-FREESEL, K-SCNFILE, D-SELBUILD,
    D-FREELIST, D-SAVEW, D-SAVER, C-SELREAD3.
  - Caves save general registers only, not xmm0-7. The helpers do no float
    math, but MSVC may emit SSE for struct copies. Check each helper's
    disassembly before wiring, or save xmm0-7 in the thunks.
- **`InstallPs2Content()`.**
  1. Checks every site with `hooks::Matches` and every disp value; on any
     mismatch it patches nothing.
  2. Builds the tables and registers the scenario files.
  3. Installs the seven MinHook detours. Their bodies stay inert until
     `g_active`.
  4. Writes relocations, byte edits, caves and call redirects, then sets
     `g_active`.
- **Thunks.**
  - Naked `__asm`, in the style of `framerate.cpp` (`jmp dword ptr [g_back]`)
    and `movies.cpp` (E8 rel32 rewrite after checking the target).
  - C helpers are cdecl.
  - Volatile registers the game still needs are saved around every C call.
- **Threading.**
  - Side-save state is behind an SRWLOCK (save I/O runs on the game's worker
    thread).
  - The scenario surrogate entry is behind a mutex.

## 4. Test plan (smallest first; never skip a step)

1. **Verification only.** Wire `InstallPs2Content` with an early return after
   step 1. The log must show no "does not match" line. Repeat on a clean exe
   copy.
2. **Relocations only, vanilla-equivalent.**
   - Enable step 4 with BuildTables but no new data (rows 18-23 and 51-63
     left at pads).
   - Play one Musou chapter and one Free Mode battle; check the scenario
     banner, the force names and the narration.
   - Expect nothing to differ from vanilla.
3. **Byte edits and caves, no new content.** Without any `mods\ps2` file,
   ScenarioPlayable is false for 51-63, so the game must look vanilla:
   - the select screen;
   - Musou start, including the pre/mid/post/ending movies of a known row;
   - the loading text;
   - the Free Mode record panels.
4. **Side save.**
   - New game: `save_ps2.dat` appears after the first save. The six new
     characters are unlocked in Free Mode.
   - Reload: the state persists.
   - Delete the side file, then load an old save: the roster is applied once
     (log line), and the next save writes the file.
   - Corrupt one byte of the side file: it is rejected (log) and the save
     still loads.
5. **Free Mode scenario 52 (Guan Du).**
   - Put `52sn_e.bin` in `mods\ps2\scenario\` (needs the loose_files API).
   - Scenario 52 appears under battle 5. It loads, and the loading text
     (entry 92) and the banner are right.
   - Clear it: `side.scn[52]` is cleared, and save record 0 is unchanged
     (diff save.dat before and after).
6. **The other six phase 1 scenarios**, one at a time, the same way.
7. **Yue Ying (row 23).**
   - The row appears in the Other column, with placeholder art.
   - Chapters 1-6 run, with scenario 56 at chapter 3.
   - Chapter clears unlock the next chapter. A full clear sets
     `side.rows[23].cleared` and tab 3, and leaves row 0's cleared byte
     unchanged.
   - Resume works after a restart mid-row.
8. **Movies.** Put `movie243.wmv`-`movie252.wmv` in `mods\movie\` and check
   the pre/mid/post/ending of row 23. Remove one file: that movie is skipped,
   with no crash.
9. **Text.**
   - Replace stsel/snsel/narration/loading `.mes` with the 24/64/288-entry
     builds.
   - Vanilla rows and scenarios still show their own text.
   - Row 23 and 52-63 show the PS2 text.
10. **Without the DLL.** Load the resulting save.dat in an unmodified game,
    with no Musou run in progress on row 23.

## 5. Open questions

- **Missing PS2 tables.** The narration portraits were found in the PS2
  overlay `OVL_00.BIN` (0x345F0; it is not in the ELF) and are now used. The
  select art is generated (story_select.md). The force-flag table (0x716350;
  FUN_00432600 marks the officers of the flagged forces in a bitset when mode
  bit 12 is set) is u32[23][6][3] in `SLUS_217.74` at 0x2AE3A0: rows 0-16
  equal the PC table and rows 17-22 are all zero, so the zeros are the PS2 values.
- **save.dat checksum.** Is there one computed before FUN_00610880? The side
  file does not depend on it, but the optional scrub would.
- **In-progress row and scenario fields.** Which save.dat fields persist them
  (believed: the +0x108 records' +0x74, and +0x3390)? This decides whether a
  save made mid-run on row 23 loads cleanly without the DLL.
- **Select-screen readers.** Other readers of +0x54 may exist beyond the
  three caves found. Under phase 1's [4][5] layout they see valid row ids
  18-23.
- **Free Mode tabs.** The tab fields +0x1F8 / +0x78 are not recomputed by
  D-FREELIST.
- **Save I/O hooks.** D-SAVEW/D-SAVER assume FUN_00610880/00610830 take no
  stack arguments.
- **Movie gate.** B-MOVGATE lets ids 0xC1-0xFF through the movie screen.
  The code after the gate was not traced for tables sized by the PC movie
  count (192) or for `base + id` archive loads.
- **Other character writers.** Four other writes to flow+0x69C exist
  (0x4049EC, 0x404DC8, 0x4073EB, 0x407418). They take a character from a
  caller argument or local, not from a row, so they are left alone. The
  callers were not traced.
- **Other save copy paths.** Only the seven memcpy sites were found. Another
  live <-> staging path would desync the side mirrors.
- **Unlock conditions (resolved 2026-12-20).** D-KCOUNT makes side-row clears
  count toward the kingdom unlock conditions (FUN_0042c540). This matches the
  PS2: its per-kingdom count 0x291010 loops over all 23 rows (unlocks.md §1).
