# Story text for the PS2 Musou rows and scenarios

Status 2026-12-12, static work only; nothing was run in the game. "Confirmed" means read in the `DW6_WIN.exe` disassembly (VAs below) or checked byte for byte. Related documents:

- `docs/formats/mes.md`: the file format;
- `docs/re/engine_extension.md`: the id rule and the DLL;
- `docs/re/scenario_port.md`: the scenario files. Its section 5.5 is resolved here.

**Ids.** PC ids throughout:

- Musou rows 18-23 are PS2 rows 17-22: Cao Pi, Zhang He, Ling Tong, Taishi Ci, Ma Chao, Yue Ying. PC row 17 is an empty pad.
- Scenarios 51-63 are PS2 50-62.

## 1. Result

| What | State |
|---|---|
| `.mes` format (all story text, narration included) | Decoded. Reader/writer `tools/text/mes.py`; 7/7 files rebuild byte-identical |
| Index for each text kind | Located in code (section 2). The `engine_extension.md` 1.9 claims are confirmed |
| Built files | `extracted/port/text_mods/mods/ui/{stsel_e,snsel_e,narration_e,loading_e}.mes` via `tools/text/build_story_text.py` |
| Stock text | Every stock string is at its stock index, byte for byte (asserted by the builder) |
| DLL needs | C-LOADTXT and C-NARRVOICE (section 3), both in `ps2content.cpp` |
| Objectives / briefing | In the scenario files (sec 10/6/8), not in `.mes`. They travel with the converted scenario file |
| Character bios | Already present on PC for all six characters. No new text needed |
| Encyclopedia (`dictionary_e.bin`) | PS2 adds 5 officers and 5 battles. Not built (open, section 5) |

## 2. Where each text kind is indexed (confirmed in code unless marked)

All four files use the loader and parser described in `mes.md` section 3. **No exe count or bound was found for any of them.** An index at or past the file's own count shows an empty string, so the larger files are safe whether or not `ps2content` is installed and wired. For `loading_e.mes`, a scan of every direct register load of `0x75C588` finds only the two fetches at `0x5AB450`/`0x5AB581`. Callees that receive the descriptor pointer (for example `FUN_00571090`) were not read, and no reader of entry 91 ("From OFFICERS") was located. Appending after 91 is therefore believed safe, but it is not proven: see the in-game check in section 6.

### 2.1 Musou story select: `ui/stsel_e.mes` (id 30), index = PC row

- **Fetch.** `0x5A4C3E mov eax,[esi+0x74AC]` / `cmp eax,[esi+0x1C]`.
- **Where the row comes from.** `+0x74AC` is written at `0x5A3680` from the select carousel (`[ebp+ecx*4+0x54]`). For rows 18-23 this value comes through the DLL's select-screen layout (C-SELREAD1 at `0x5A3663` is deferred to phase 2). C-SELCLEARED handles the `< 0x11` row bound next to the fetch (`0x5A4B68`).
- **New layout (24 entries).**
  - 0-16: PC;
  - 17: empty;
  - 18-23: PS2 1459 entries 17-22.

### 2.2 Musou narration: `ui/narration_e.mes` (id 48), index = row·12 + chapter·2 + page

- **Flow.** Step `0x4044FA` computes `g = [flow+0x1C4]·6 + [flow+0x1CC]` (row, chapter) and opens screen 5 (narration).
- **Screen setup.** The screen's setup `0x5AE360` stores `g` at +0x68 and `2g` at +0x70. It reads the chapter's scenario from `0x716BC8[g]` and the battle from `0x716A60`; the DLL relocates both.
- **Pages.** It shows two pages. Fetch `0x5AE82A`: `idx = [edi+0x70] + page`.
- **Scene table.** The portrait/scene table `0x711808` is indexed by the same `idx` (5 bytes per page; R-NARR_PORTRAIT).
- **New layout (288 entries).**
  - 0-203: PC;
  - 204-215: empty (row 17);
  - 216-287: PS2 1461 entries 204-275.

This is **not** a whole-file copy of PS2 1461, because the PC rows sit one higher than the PS2 rows.

### 2.3 Free Mode scenario blurb (the stage objective line): `ui/snsel_e.mes` (id 32), index = PC scenario id

- **Fetch.** `0x5BB941 mov eax,[ebx+0xB084]`.
- **Where the id comes from.** `+0xB084` is written at `0x5BA163` from the battle list (`[edi+ecx*4+0xC8]`). The same value indexes the scenario→battle table at `0x5BB635` and the forces table at `0x5BB6DE`, so it is a scenario id, not a list position. D-FREELIST puts 51-63 into that list.
- **New layout (64 entries).**
  - 0-44: PC;
  - 45-50: empty;
  - 51-63: PS2 1460 entries 50-62.

### 2.4 Loading screen: `ui/loading_e.mes` (id 6): scenario text and character bios

`FUN_005ab190` fills the page record from the flow:

- `[0]` = scenario `flow+0x6B0`;
- `[1]`, `[2]` = characters `flow+0x69C`, `flow+0x6A0`;
- the page count = `(flow+0x6A0 < 0x29) + 2`.

`FUN_005ab390` shows the pages in turn, one every 900 frames:

- **Page 0, the scenario text.** `0x5AB44E mov eax,[edi]`. Stock entries 0-44 are the story scenarios and 45-49 the challenge rules. **The PS2 has no loading text** (`scenario_port.md` section 4).
- **Pages 1-2, the bios.** `0x5AB57A mov eax,[edi+ebx*4+4]` / `0x5AB57E add eax,0x32`, so the index is `50 + character`. The six characters already have PC bios: 70 Zhang He, 72 Cao Pi, 73 Taishi Ci, 77 Ling Tong, 80 Ma Chao, 90 Yue Ying. This relies on the DLL writing the row's *character* (not the row) to `flow+0x69C` (`engine_extension.md` "Row → character indirection").
- Entry 91 is "From OFFICERS".
- **The added officers (41 and up)** would get entries 91 and up: the texts of battles 51-63 below. Seen in play on 2026-12-26 (Orochi with a piece of Taishi Ci's story). `src/game/officer_texts.cpp` gives them descriptions of our own at `0x5AB57E`; `tests/officer_texts_test.cpp`. Warriors Orochi 3 has no such texts: its English archive (36,200 entries) holds narration, dialogue and stage goals only (the texts of 100 characters and more that name one of the ten were searched). The game's own encyclopedia names Meng Huo and Jiang Wei only in its battles. The texts name no weapon that depends on the chosen moveset.
- **New layout (105 entries).**
  - 0-91: PC;
  - 92-104: PC scenarios 51-63. The DLL cave C-LOADTXT (`0x5AB44E`, in `ps2content.cpp`) maps scenario s in 51-63 to 92 + s − 51. The cave matches this file.

**Text for 92-104 is NOT original PS2 text.** By default each entry is page 2 of the PS2 narration for the first Musou chapter that plays that scenario. That page is the one that sets up the battle. The sources are listed in `extracted/port/text_mods/src/loading_new_sources.txt`; for example, PC 52 Guan Du is PS2 narration 217 (Zhang He, chapter 1).

- **Length.** These pages are 198-314 characters, against a stock maximum of 326 and a buffer of 600.
- **Why page 2 only.** Joining both pages would reach 613 characters.
- **Replacing the text.** To use written text, edit `src/loading_new.txt` (headers 0-63, bodies at 51-63) and rebuild with `--loading-src`. This path was tested: feeding the generated file back gives byte-identical output.
- **Caveat: the derived pages name a Musou protagonist.** Stock loading text is character-neutral, but these pages are not. In Free Mode a new scenario's loading page names one officer (for example "Zhang He" on Guan Du) whoever is played. In Musou the page can belong to another row: Yue Ying's chapter 3 (PC 56) shows the **Ma Chao** page. The alternatives are the snsel blurb (short, neutral) or authored text. This choice is left to the project.

### 2.5 Stage objectives, briefing, in-battle messages: inside the scenario file (from `scenario_port.md` / `scenario_victory.md`, not re-read in code here)

These are per scenario, with no global index:

- sec 10: victory and defeat conditions, the objective text;
- sec 6: system messages;
- sec 8: dialogue;
- sec 3: base names.

They load with the scenario (`scenario/NNsn_e.bin`, or the DLL's virtual file for 51-63). `tools/scenario/ps2_to_pc.py` carries them over. **Seven** scenarios are converted and extracted (`extracted/port/text/scenario_ps2_*.txt`): PC 52, 55, 56, 60, 61, 62 and 63. The other six (PC 51, 53, 54, 57, 58, 59) are on the new PS2 maps (phase 2). Their text comes with their scenario files when those maps are ported.

Other things are not `.mes`:

- the battle name (exe table `0x74FA70`, `engine_extension.md` phase 2);
- the force label;
- the select/briefing art.

### 2.6 Narration voice (confirmed)

- **The voice id.** The narration fetch also plays a voice: `0x5AE859 lea ebx,[esi+0xEE4]`, so the id is 3812 + narration index. Stock rows use ids 3812-4015, the last 204 entries of `voiceidx.bin`.
- **New pages.** For rows 18-23 the id would be 4028-4099. `FUN_0059f370` (`0x59F385 cmp eax,0xFAF / ja`) rejects ids above 4015, so **today the new pages are silent and nothing breaks**.
- **The risk.** `docs/re/voices.md` proposes raising that bound to 0x134C and appending PS2 dialogue clips from id 4016. After that, the new narration pages would play **unrelated dialogue clips**. Hence C-NARRVOICE.
- **The PS2 narration voice ids: found** (`voices.md` §7). The PS2 rule is `LNKV id = 4325 + PS2 narration index`.
  - The base comes from a data table at OVL_00 `0x76BF9C`, which is why no immediate was ever found.
  - The 72 new pages are LNKV 4529–4600. They are already in the built bank as PC 4869–4940, so **PC voice = index + 4653 for PC indexes 216–287**.
  - C-NARRVOICE still gives them 0xFB0. The change is spelled out in `voices.md` §7.3 and is not applied yet.

## 3. DLL change (applied: `Cave_NarrVoice` in `src/game/ps2content.cpp`)

**C-NARRVOICE**, a cave in the same style as C-LOADTXT:

| VA | Original bytes | Length | Patch |
|---|---|---|---|
| `0x5AE859` | `8D 9E E4 0E 00 00` (`lea ebx,[esi+0xEE4]`) | 6 | `jmp cave` + `nop`; back to `0x5AE85F` |

```
; in: ESI = narration index (row*12 + chapter*2 + page). Out: EBX = voice id. ESI is reloaded at 0x5AE85F.
cave:  cmp  esi, 204              ; vanilla rows 0-16
       jb   van
       mov  ebx, 0xFB0            ; engine "no voice" (FUN_00528960 default); rejected by the stock bound,
                                  ; and the silent clip 4016 that voice_port.py reserves after the bound patch
       jmp  back                  ; (next: indexes >= 216 -> lea ebx,[esi+0x122D], the PS2 narration
van:   lea  ebx, [esi+0xEE4]      ;  clips at PC 4869-4940; no table needed, voices.md section 7.3)
back:  jmp  0x5AE85F
```

Checks done:

- No branch targets `0x5AE85A`-`0x5AE85E`; the only jump into the area, `0x5AE849 je 0x5AE859`, lands on the patched instruction itself.
- EBX is used only as the voice argument (`0x5AE875 push ebx` → `FUN_0059f370`).
- The flags at the exit are dead (the next instruction is a `mov`, then `call 0x59F340`).

Risk: low.

No other text change needs code. C-LOADTXT is already written; with the four files installed it needs no change.

## 4. Built files and how to rebuild

```
python -I tools/text/mes.py test                 # round trip of the 4 PC + 3 PS2 files
python -I tools/text/build_story_text.py         # -> extracted/port/text_mods/
```

| Output | Entries | Bytes | Notes |
|---|---|---|---|
| `mods/ui/stsel_e.mes` | 24 | 4,065 | longest new 218 (cap 0x100) |
| `mods/ui/snsel_e.mes` | 64 | 4,988 | longest new 118 (cap 0x80; stock max 94) |
| `mods/ui/narration_e.mes` | 288 | 75,973 | longest new 347 (cap 0x200) |
| `mods/ui/loading_e.mes` | 105 | 32,306 | 92-104 derived (section 2.4) |
| `src/*.txt` | — | — | the same files in `mes.py` text form; `mes.py pack` rebuilds them byte-identical |

**Install.** Copy `extracted/port/text_mods/mods/` over the game's `mods\` folder. Each file replaces its LINKDATA entry through `loose_files.cpp`. With `ps2content` not installed or not wired (`loose_files` alone), or before the new rows and scenarios are reachable, the game reads only the stock indexes and shows vanilla text.

## 5. Encyclopedia `ui/dictionary_e.bin` (id 38): open, not built

**Layout.** `u32 offset[6]` (the first is 0x18), then six sections:

| Section | Content | PC entries | PS2 (1450) entries |
|---|---|---|---|
| `DICH` | history | 145 | 145 |
| `DICC` | officers | 325 | **330** |
| `DICB` | battles | 19 | **24** |
| `DICW` | weapons | 55 | 55 |
| `DICT` | terms | 155 | 155 |
| sec 5 | 8,068 B, no magic | — | 7,152 B, different byte order in its header |

- **Section header.** Each `DICx` section starts with `{magic, count, size, 0}`. It is followed by `count` records of 20 bytes (`DICH` 16, `DICT` 12), which hold string offsets and a length.
- **Unlock conditions (inferred from the data).** These are u16 pairs such as `(1, officer)`, `(2, n)` and `(3, n)`. Their values appear to be dictionary ids.
- **The PS2 additions.**
  - Officers: Cheng Yi, Cheng Yin, Hou Xuan, Liang Xing and Yang Qiu. These are Han Sui's officers from Ma Chao's Tong Gate story.
  - Battles: Jiang Dong, Struggle at He Bei, Tong Gate, Ru Xu Kou and Jie Ting, the five new-map battles.
  - They appear to be inserted in alphabetical order (inferred from their positions: officers 30, 31, 94, 130, 264; battles 5, 7, 11, 15, 21). Every later id and every cross-reference shifts (for example 0x121 → 0x126).
- **No new entry for the six playable characters.** They already have PC entries.
- **Why not built.** The exe loads the file at `0x5D7080` (`FUN_005d7230`…`FUN_005d7610` follow). The unlock bookkeeping, and any save bitmap sized for 325/19 entries, were not traced. Shipping the PS2 file, or a merged one, could misread save unlock state. It belongs with the phase 2 maps.

## 6. Needs an in-game check

1. **Vanilla text unchanged.** Install the four files with `loose_files` active but `ps2content` not wired. Rows 0-16, scenarios 0-44, the bios and the challenge texts must all read as stock.
2. **Free Mode blurb fit.** The new blurbs reach 118 characters, against a stock maximum of 94 and a buffer of 0x80. Check the box wraps and does not clip (scenarios 52-63).
3. **Yue Ying (row 23, phase 1).**
   - The select blurb is entry 23.
   - The narration is entries 276-287. Check each page's text against `extracted/port/text/musou_narration_new.txt`, rows 22 → 23.
   - With C-NARRVOICE the narration is silent; without it, it is silent until the voice bound is raised.
4. **Loading page for 52-63 through C-LOADTXT.**
   - Page 0 shows entry 92 + s − 51.
   - Pages 1-2 show the bio of the row's character, not character 0. This checks the flow+0x69C indirection.
5. **Entry 91 ("From OFFICERS")**, wherever it appears, still shows correctly with the 105-entry file.
6. **The narration portraits for new rows** come from the PS2 table (R-NARR_PORTRAIT; `OVL_00.BIN` 0x349EC, after the 17 vanilla rows at 0x345F0, which equal the PC table byte for byte). Expect the PS2 line-up per page, including officers the PC narration never shows (18, 31, 32); all 41 `ui/narration/charaNN.lzp` exist.

## 7. Confidence

- **High:**
  - the format and round trip;
  - the stsel, snsel and narration indexes and the loading page 0 and bio indexes (read in code);
  - no exe count limits;
  - the narration voice formula and bound.
- **Medium:**
  - glyph caps as "fits" (the buffer size is known, but the box layout was not measured);
  - the PS2 text fitting the PC boxes, since the PS2 drew the same strings with the same engine.
- **Low / authored:** loading pages 92-104 are stand-in text, not PS2 originals, and they name a protagonist (section 2.4).
- **Inferred:** the dictionary layout details in section 5.
