# Battle dialogue voices: PC bank, PS2 bank, porting the PS2-only clips

This is static analysis only. Nothing was run in game.

- **Tool:** `tools/audio/voice_port.py` (`map`, `audit`, `ps2wav`, `pcclip`, `selftest`, `build`, `narration`, `jpbank`),
  `tools/audio/jp_extract.py` (the Japanese PC and PS2 voice sources).
- **Output:** everything goes under `extracted/port/audio/`.
- **Encoder:** ffmpeg with libvorbis and soxr, at `C:\msys64\clang64\bin\ffmpeg.exe`. Pass it with `--ffmpeg`.

## 1. PC voice storage

| Item | Value |
|---|---|
| Index | `sound/voice/voiceidx.bin`, LINKDATA entry **3** (`DAT_0074d044` = 3). It is loaded whole into memory by `FUN_0059e8e0` → `FUN_00402270(3,0,0,0)`. |
| Bank | `sound/voice/voice.bin`, LINKDATA entry **1571** (`DAT_0074d040` = 1571), 168,847,296 bytes. It is never loaded whole: each clip is read by range. |
| Index format | `u32 count (4016), u32 0`, then `{u32 offset, u32 size}[count]`, zero-padded to 16. |
| Bank layout | Clips sit at 16-aligned offsets with zero gaps, and the file is padded to 16. A rebuild from the parsed entries is byte-identical for both files (`selftest`). |
| Clip format | **KOVS**: `"KOVS"`, `u32 ogg_size`, 0x18 zero bytes (zero in all 4016 clips), then Ogg Vorbis. The first 0x100 bytes of the Ogg data are XORed with their index. The index `size` is `ogg_size + 0x20`. |
| Codec | Ogg **Vorbis**, 48,000 Hz, mono, nominal 70 kbit/s, vendor `Xiph.Org libVorbis I 20050304`, no comments, block sizes 256/2048. Clip 0 runs 2.27 s. The largest clip is 180,399 bytes. |
| Decoder | `KslVorbisStrLoader` (KOVS magic check at `0x621c67`, data at +0x20, size from +4). It uses a statically linked libvorbis/vorbisfile (open at `FUN_00688050`, info at `FUN_0068aca0`). KOVS +8/+0xC are read as loop and channel-mask fields; they are 0 in every PC clip. |
| Read buffer | Two channels × **0x4EF84 (323,460) bytes** each (`FUN_0059e8e0`). A clip must fit in one buffer. |

### Id → clip lookup (high confidence, read in code)

1. `FUN_005997c0` (dialogue play) takes the id in EAX and pushes it. It sets channel 0 (`0x5997cd PUSH EAX`, `0x5997ce XOR EAX,EAX`), then calls `FUN_0059f370`.
2. `FUN_0059f370(id)` checks the bound first: `0x59f385 CMP EAX,0xFAF ; JA reject`. The compare is unsigned, so negative ids are rejected too. A rejected id plays nothing.
3. `FUN_0059f2d0` checks the bound again (`0x59f2d8 CMP ESI,0xFAF ; JA`). It then checks `id < voiceidx.count`, with one bank only, and returns (bank 0, index = id).
4. `FUN_0059f370` reads `offset = idx[2+2·id]` and `size = idx[3+2·id]`, stops whatever is on the channel (`FUN_0059f120`/`FUN_0059efe0`), and reads `size` bytes at `offset` within entry 1571. The read goes through `FUN_004026a0` → `FUN_00402270(entry, buf, off, size)`, or through the streaming thread (`FUN_00402a30` → `FUN_00402790`).

So **voice id = index into voiceidx.bin**, with a **hard bound of 4016 (0xFB0) compiled into the exe**, plus the count in the index. A larger `voiceidx.bin` alone does **not** make ids of 4016 or more playable.

## 2. PS2 voice storage

| Item | Value |
|---|---|
| Files | `LINKVOI.IDX` and `LINKVOI.BIN` in the disc root (extracted to `extracted/ps2_disc/`). They are separate from LINKDATA. |
| Index | `"LNKV"`, `u32 count (4601)`, `u32 total sectors (142005)`, `u32 126` (unknown), then `{u32 sector, u32 sectors, u32 bytes, u32 rate}[4601]`. Every rate is 22050 and no entry is empty. |
| Data | Raw mono **Sony PS-ADPCM** (VAG body without a header): 16-byte frames of 28 samples, a leading zero frame, and an end flag on the last frame. It starts at `sector × 0x800`. |
| Id → clip | **PS2 voice id N = LNKV entry N.** |

Evidence for the mapping (high confidence from data; the PS2 ELF lookup was not traced):
- **Duration.** The PS2 entry duration equals the PC clip duration (within 0.15 s) for 3626 of 4016 ids at lag 0, against about 300 at lag ±1. Below 3677 only 64 ids differ by more than 50 ms (different takes or edits of the same line, e.g. 501, 903, 1200-1229, 2383-2403, 2964-2969). From 3677 on, nearly all of them diverge.
- **Envelope.** PS2 decode against PC decode gives r = 1.00 on 13 shared ids, against r = −0.06 to 0.36 for id+1.
- **Text length.** For the PS2-only lines, PS2 clip duration against text length gives r = 0.93 at lag 0, against 0.49–0.54 at lags ±1 and ±2.

The PS2 audio at a shared id is the same take as the PC clip: the RMS ratio is 0.98 (0.97–0.99), so no gain correction is needed.

## 3. Usage by the PS2 scenarios (`voice_port.py audit`)

- **Totals.** The PS2 scenarios have 1422 tagged dialogue lines using 1187 distinct ids (99–4177). The lines split as follows (counted by `audit`):
  - 827 match a PC line with the same id and text;
  - 2 use a PC id with other text (ids 3182 and 3185);
  - **593 use an id that no PC scenario uses** (520 ids). This is the "593" in `scenario_port.md`.
- **Ids without a same-text PC line: 522** (520 + 3182 and 3185).
  - **35 ids below 3677** (99 … 3185). The PC clip is the same line (duration within 50 ms for all 35; envelope r = 1.00 on 99 and 133). The PS2 uses them in new places or with edited text. **Keep these ids as they are.**
  - **487 ids from 3677 to 4177.** They need porting. PC ids 3677–4015 hold different audio (`scenario_char_variants.md` §4.3), and part of that range is used by code: `FUN_0059e140`/`FUN_0059e1e0` compute `0xE4E + {15,16} + 2·char`, which is 3677–3770.
- **Seconds per character.** The median is 0.0674 s/char on the tail lines against 0.0658 on the shared lines, which confirms the 22.05 kHz mono reading of the tail.
- **Same text, different audio length.** 4 ids below 3677 used by PS2 scenarios (3379, 3390, 3547, 3563) have the PC text but PC and PS2 lengths that differ by 0.06–0.8 s. These are different takes or edits; the PC clip plays and is acceptable.

## 4. Untagged lines: why the fallback clip plays, and how to silence one (high confidence)

1. **Actions 10 and 20.**
   - Action 10 goes to `FUN_0053d640`: arg 1 is the unit (0x24 = player) and arg 2 is the sec 8 index.
   - Action 20 goes to `FUN_0053d7b0`, with the sec 8 index at arg 5 (`EDI+0x14`).
   - Both build a local parse struct `{+0 3, +4 3, +8 5, +0xC 0, +0x10 voice = 0, +0x14 text}` and call `FUN_00573370` → `FUN_00573030(struct, 0)`.
2. **Tag parsing.** `FUN_00573030` runs `strncpy(text, line, 199)` and then scans. At `@` it ends the text and sets `struct+0x10 = atol(rest)`. **With no `@`, the voice stays at its initial value of 0.**
3. **Play call.** `FUN_00546b10(…, voice, text, line)` stores the voice at +0x1C and calls `FUN_005997c0` with `EAX = [ESI+0x1C]` (`0x546bb4`). That reaches `FUN_0059f370(0)`, which plays **clip 0**. Clip 0 is the "Another victim has fallen to my blade" line (2.27 s; the line comes from the user report; no scenario line carries `@00000`).

**Silent tag.** Any id the bound rejects plays nothing. The engine's own "no voice" value is 0xFB0 (= count). `FUN_00528960` (`0x5289a5`, slot at ESI+0x100) and `FUN_00546090` (`0x5461bc`, slot at param_1+0x68E·4) initialise **the idle dialogue slot that `FUN_00546b10` fills**. The layout matches field for field: state +0, timer +4, flag byte +8, three ids at +0x10/+0x14/+0x18 (0x48, 3, 0x18A), **voice +0x1C = 0xFB0**, text +0x20. `FUN_00546b10` overwrites the voice before any play, so this default is never played.
- The tool reserves **PC id 4016 as a 0.1 s silent clip**.
- So **`@04016` is silent both before and after the bound patch.** Before the patch the bound rejects it. After the patch it plays silence and, like any line, stops the voice already on channel 0.
- Use `@04016` for referenced lines that have no PS2 audio. A value above every bound (for example `@99999`) is also silent, but it is rejected before the channel stop, so the previous voice keeps playing. `@04016` is the convention here.

**Caveat (untested).** When the id is rejected, the `FUN_00546bd0` state machine leaves state 2 at once (`FUN_0059f590` reports the channel idle). The dialogue slot is then free for the next line immediately instead of after the clip.
- `FUN_00546b10` ignores a new line while the slot is busy.
- So unvoiced lines can follow each other faster than voiced ones. The text-box display time (`FUN_00569f90`) was not traced.
- With real clips (§5) the timing is the PC's own.

**Truncation hazard.** The `strncpy(…,199)` runs before the `@` scan. If a line plus its tag is longer than 199 bytes, the tag is cut: `@040` becomes `atol("040")` = clip 40. The converter's MES_MAX warning covers this. Treat that warning as an error for tagged lines.

## 5. Porting plan and status

### 5.1 Id rule (fixed; `voice_port.ps2_to_pc_id`)

| PS2 id | PC id |
|---|---|
| below 3677 | the same id (same line; the PC clip is kept, but for the lines recorded again: §5.7) |
| 3677–4600 (all of the LNKV tail) | **PS2 id + 340**, giving 4017–4940 |
| — | 4016 is the reserved silent clip |

Examples: PS2 3681 ("We shall put an end to Lu Bu here at Xia Pi…") → 4021. PS2 4177 → 4517.

### 5.2 Bank: done (`build`)

`python -I tools/audio/voice_port.py build --ffmpeg C:/msys64/clang64/bin/ffmpeg.exe`

Output:
- `extracted/port/audio/mods/sound/voice/voice.bin` (224,568,656 bytes).
- `extracted/port/audio/mods/sound/voice/voiceidx.bin` (count 4941 = 0x134D).
- `extracted/port/audio/voice_map.tsv`, which maps PS2 id → PC id with size and length.

How the bank is built:
- The original 4016 clips are copied byte for byte and keep their offsets (checked), except that 74 ids point at PS2 clips appended at the end (§5.7).
- Id 4016 is the silent clip.
- Then come 924 converted PS2 clips (3677–4600, 7,615 s in total):
  - decoded from PS-ADPCM;
  - upsampled from 22.05 kHz to 48 kHz with soxr;
  - encoded with libvorbis at 70k mono;
  - wrapped as KOVS.
- The largest new clip is 151,307 bytes, which is under the 0x4EF84 buffer. The build takes about 1m40s with 8 jobs.
- The new clips are encoded from 22.05 kHz ADPCM, so they sound slightly duller than the PC lines (the PC masters were cleaner).

Install:
- Copy `mods\sound\voice\*` to `DW6 PC\mods\sound\voice\`.
- The loose-file loader grows `voice.bin` (the last entry) in place past the end of the BIN and appends `voiceidx.bin`. The BIN is 1,720,356,864 bytes and the loose loader's `kVirtualLimit` was 0x7FFFF800 (2 GB; 0xFFFFF800 since 2026-12-24), so the bank takes 55.7 MB of the 427 MB above the BIN.
- **Address space is now tight.** In the 2026-12-18 game log, with this bank, the PS2 stage files and every other loose file placed, the last virtual file ends at 0x7DFCB230: **about 32.2 MiB** is left. (The "about 193 MiB" figure this section used to give is out of date.)
- If that gets tight, add a `--used-only` build: 487 clips, with unused ids pointing at the silent clip. That saves about 40 MB. Such a build must also keep LNKV **4529–4600** (the narration of the new Musou rows, §7). No scenario references them, so a scenario-only "used" set would drop them. `build --last` below 4600 drops them too.

### 5.3 Verification (`selftest`, all passing)

- **Container.** Rebuilding `voiceidx.bin` and `voice.bin` with zero additions gives byte-identical files. KOVS unwrap → wrap is identical for all 4016 clips. All headers follow the rules, and all offsets are 16-aligned.
- **Decoder and mapping.** See §2 (envelope r = 1.00 against ≤ 0.36 for the control).
- **Encoder round trip on PC clip 1.** Decoded, re-encoded, KOVS-wrapped, unwrapped and decoded again:
  - 48 kHz, mono, nominal 70k;
  - sample count identical (99,582 = granule);
  - sample r = 0.984 (SNR 15 dB is normal for a lossy re-encode of lossy data);
  - 20,775 bytes against 21,517 for the original.
- **Built bank, spot checks** on PS2 3677, 3681, 3900, 4177 and 4600: same sample count as the PS2 decode and envelope r = 0.999–1.000 (control 0.04–0.49). The silent clip decodes to zeros.
- **Ogg differences from the PC clips.** The ffmpeg output has vendor `ffmpeg` with 1 comment, bitrate max/min = −1 and larger pages. These are standard Vorbis I streams for the libvorbis decoder in the exe (**high** confidence that they decode; untested in game).
- **Listening files** (not played here):
  - `extracted/port/audio/ps2_voice_03681.wav`: the PS2 decode at 22.05 kHz.
  - `extracted/port/audio/ps2_voice_03681_as_pc_kovs.wav`: the same clip after the full PC pipeline, at 48 kHz.

### 5.4 The DLL bound patch (done: `src/game/voice_bank.cpp`; built, not run in game)

**Implemented in `src/game/voice_bank.cpp`.**

- **Gate.** The patch applies only when `mods\sound\voice\voiceidx.bin` is installed, its count is between 4017 and 0x4000, its second dword is 0, and the file size covers the pairs.
- **Patched operands.** The four required operands get N−1 and N, read from that file. Each is checked for its vanilla value first.
- **Optional sites** were left alone.

The exe rejects ids of 4016 or more. Patch these imm32 operands. Verify the expected original bytes first, as `ps2content.cpp` does. With the built bank, N = **4941 (0x134D)**.

| imm32 at | Instruction (orig bytes) | Function and role | New value |
|---|---|---|---|
| `0x59f386` | `3D AF0F0000` `CMP EAX,0xFAF ; JA` | `FUN_0059f370`: play entry, id bound | N−1 = 0x134C |
| `0x59f2da` | `81 FE AF0F0000` `CMP ESI,0xFAF ; JA` | `FUN_0059f2d0`: id → bank and index | N−1 = 0x134C |
| `0x59f35b` | `81 F9 B00F0000` `CMP ECX,0xFB0 ; JGE` | `FUN_0059f340`: finds a free channel. A slot whose id is ≥ bound counts as free, so **unpatched, a playing new clip can be cut off** | N = 0x134D |
| `0x59eca9` | `81 F9 B00F0000` `CMP ECX,0xFB0 ; JGE` | `FUN_0059ec50`: per-frame update; clears pending-load slots only for in-range ids | N = 0x134D |
| `0x5289a5` | `C7 86 1C010000 B00F0000` (mov [esi+0x11C],0xFB0) | `FUN_00528960`: idle dialogue slot, voice default "none" | optional: never played (overwritten by `FUN_00546b10`); set to N for tidiness |
| `0x5461bc` | `C7 86 541A0000 B00F0000` (mov [esi+0x1A54],0xFB0) | `FUN_00546090`: the same idle-slot default in a second owner | optional, as above |
| `0x59e161`, `0x59e202` | `CMP …,0xFAF` | `FUN_0059e140`/`FUN_0059e1e0`: per-character ids 3677–3770 | **leave** (they only check their own computed id) |
| `0x5e6b20` | `CMP EAX,0xFAF` | `FUN_005e6a10`: id from `FUN_005eb120` (menu or other path) | **leave** |

- The imm32 scan of `.text` for 0xFAF and 0xFB0 finds exactly these 9 sites. No other encoding of these values is used as a voice bound (the 0xFB00 hits are unrelated).
- The id count in `voiceidx.bin` is the second, data-driven check, and the new index already carries 4941.
- If the bound is patched while the stock bank stays in place, ids from 4016 up are still rejected by the count check (stock count 4016). So the patch is harmless without the new bank.

### 5.5 Converter (done: `ps2_to_pc.voice_tag`, the default `--voice port`, also used by `merge_char_events`)

The rule below is implemented, with one addition: a tag whose text matches the PC line with the same id is kept whatever the id, and that check runs first.

- **Stripped ids.** An id above 4600, outside the built bank, becomes `@04016`.
- **Long tagged lines.** A tagged line longer than 198 bytes is an error.
- **PS2 51 (PC 52) result:** 4 tags kept, 36 ported, all inside the 4941-entry bank.

| Line | New tag |
|---|---|
| tag below 3677 | keep (all 35 low PS2-only ids and the 4 differing takes are the same lines or acceptable) |
| tag 3677 or above | `@%05d` % (id + 340) (import `ps2_to_pc_id` from `tools/audio/voice_port.py`) |
| referenced line with no tag | `@04016` |

- Lines with no tag are not expected from the PS2 data, but they can come from hand-made lines.
- Treat the length warning as an error for tagged lines (§4 truncation hazard).
- **Even before the DLL patch,** `port` output is strictly better than the current `verified` output. Ids of 4017 and up and `@04016` are rejected, so those lines are **silent instead of playing clip 0**.

### 5.6 In-game test (for the user; not run)

1. **Without the DLL patch.** Convert with the `port` policy (or hand-edit one stripped line to `@04016`). The line should be silent: no "Another victim has fallen…". Check that the dialogue still advances and that lines do not flash by (§4 caveat).
2. **With the patch and `mods\sound\voice\*` installed.** Run Cao Pi at Xia Pi (`merge_03` rebuilt with `port`). The opening line should play the PS2 voice (PS2 3681 → PC 4021).
   - Regression check: Xiahou Dun's stock lines and an attack shout, which use the unchanged ids 0–4015.
   - Check that no stock line went silent. That would happen if a missed site kept a 0xFB0 sentinel; with silent clip 4016 in place this cannot play wrong audio.

### 5.7 Lines recorded again (2026-12-26; built, not heard in game)

The PS2 release recorded some lines and shouts of three officers again. Two of them changed weapon for it.

**How they were found.** Every PC clip 0-4015 was decoded and compared with its US PS2 clip (`jp_ps2_lnkv`; 20 ms loudness
envelopes, best lag). 3,929 are the same recording (r 0.99 or more). These are not (r 0.76 or less):

| Officer | PC ids | Words |
|---|---|---|
| Ma Chao | 903, 905, 927, 2201, 2215, 2217, 2219, 2873, 2876 | other words; the PC lines that speak of his spear are among them |
| Taishi Ci | 2791 | other words |
| Yue Ying | 1200-1229, 2383-2403, 2964-2970 (all her general lines), 3757, 3758 (victory, defeat), 3379, 3390, 3547, 3563 (scenario lines) | the same words, another recording |

- `common/message_e.bin` holds the words. It differs from the PS2's (`0010.bin`) in the ten lines of the first two rows and in
  nothing else, so `voice_port.py text` takes exactly those and stops at any other difference.
- Left alone, as they belong to nobody of the six: 501, 2558, 2564, 2619, 3811 and the narration pages 3828, 3829, 3852, 3860,
  3866, 3872 (r between -0.38 and 0.97, the same words where a text exists).
- Shouts (`se_port.py prove`): pair 43 slot 8 (Ma Chao, on both discs) and the 15 slots of pair 53 (Yue Ying, American disc).
  `se_port.py english` puts them into `sound/se/`. The bank is 122,240 bytes smaller than the stock one, so the
  loose-file loader serves it in place.
- The lines name no weapon, so they are right with any weapon and need no switch in the DLL.
- **Japanese.** Ma Chao's lines (`JP_PS2_OTHER_TAKE`), 2791 and his shout come from the Japanese PS2 disc when it is there; with
  the Japanese PC release alone the old ones stay. Yue Ying has one Japanese recording in both releases.
- Installer: step `voice.again`, part of the component "PS2 voices".

## 6. Confidence

| Claim | Confidence |
|---|---|
| PC bank format (index layout, KOVS, Vorbis 48 kHz mono 70k), entries 3 and 1571 | **High** (byte-identical rebuild; `DAT_0074d040`/`0074d044`; KOVS loader `0x621c67`) |
| Voice id = voiceidx index; hard bound 4016 at `0x59f385`/`0x59f2d8`, plus the index count | **High** (assembly and decompile) |
| Untagged dialogue → voice 0 → clip 0 (fallback) | **High** (code; matches the user's in-game report) |
| Ids ≥ 4016 or negative play nothing; `@04016` is silent with or without the patch | **High** for "plays nothing" (code); **medium** for the dialogue timing that follows (§4 caveat) |
| PS2 LINKVOI format; PS2 id N = LNKV entry N | **High** (data: durations, envelopes r = 1.00, text-length r = 0.93; PS2 ELF not traced) |
| The 35 low PS2-only ids are the same audio as the PC clips | **High** (duration within 50 ms; envelope r = 1.00 on 99 and 133) |
| PC ids 3677–4015 are different audio and partly code-used | **High** (durations diverge; `FUN_0059e140` formula) |
| Built KOVS clips decode in the game's libvorbis | **High** (standard Vorbis I, round-trip verified with ffmpeg); untested in game |
| The patch table is complete and sufficient (4 required sites, 2 optional defaults, 3 left alone) | **High** for the 4 required sites (complete imm32 scan, roles read in code); **high** that 0x5289a5/0x5461bc are the idle dialogue-slot default (layout matches `FUN_00546b10` field for field) |
| The loose loader serves the relocated 224 MB `voice.bin` range reads | **Medium-high** (reads go through `FUN_00402270`, which `loose_files.cpp` covers; untested for this entry) |
| PS2 Musou narration voice = LNKV 4325 + narration index; the 72 new pages are LNKV 4529–4600 = PC 4869–4940 | **High** (OVL_00 code and base table, §7.2; durations 199/204 at that offset; text-length r = 0.94 at lag 0, ≤ 0.27 at ±1) |

## 7. Musou narration voices of the six PS2 rows (found; static only)

The six PS2-only characters (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying) **have voiced briefing narration on the PS2**. The clips are ordinary LNKV entries at the end of `LINKVOI`, and **they are already in the built bank** (§5.2). Only the DLL mapping is missing.

### 7.1 Location, format and mapping

- **Where.** `LINKVOI.IDX`/`.BIN` entries **4325–4600**, which are the last 276 entries. The format is the one in §2: raw PS-ADPCM, 22,050 Hz, mono.
- **PS2 rule.** `LNKV id = 4325 + PS2 narration index`. The index is `PS2 row·12 + chapter·2 + page`, the same as STR 1461. The PS2 rows are 0–16 for the base cast, then 17 Cao Pi, 18 Zhang He, 19 Ling Tong, 20 Taishi Ci, 21 Ma Chao and 22 Yue Ying (`ps2_census.md`).
  - PS2 pages 0–203 → LNKV 4325–4528. These are the stock pages, and the PC plays its own clips 3812–4015 for them.
  - PS2 pages 204–275 → **LNKV 4529–4600**. These are the 72 new pages.
- **PC ids.** The bank id rule (§5.1, +340) puts LNKV 4529–4600 at **PC voice ids 4869–4940**. On the PC, narration index i (PC rows sit one higher, `story_text.md` 2.2) maps as follows:

| PC narration index | Voice id |
|---|---|
| 0–203 | 3812 + i (stock) |
| 204–215 (empty row 17) | 0xFB0 (none) |
| 216–287 | **i + 4653** (= 4325 + (i − 12) + 340) |

- **Table.** `voice_port.py narration` writes `extracted/port/audio/narration_voice_map.tsv` (page → PS2 page → LNKV → PC id → seconds). It also checks that the built bank holds all 72 clips: the worst duration delta is 0.001 s. The clips run 13–20 s. The largest KOVS is 147,555 bytes, which fits under the 0x4EF84 buffer.

### 7.2 Evidence

**PS2 code** (overlay `OVL_00.BIN`, VA = file offset + 0x738000; read with a small R5900 decoder, not decompiled):

- **Base table.** The base is a `u32` voice-group table at `0x76BF80`: `{0, 1410, 2488, 3013, 3019, 4190, 4284, 4325}`. The last entry is at `0x76BF9C` (file offset `0x33F9C`). The ELF holds a copy at `0x38DBA0`, with 4325 at `0x38DBBC`.
  - Because the base lives in a data table, **no immediate for it exists**. That is why the earlier search for `0xEE4`, and one for 4325/`0x10E5`, found nothing.
- **Narration setup.**
  - `0x7585F8`–`0x7585FC` stores `2g` (`g` = `row·6 + chapter`) at `screen+0x15C0`.
  - `0x7581B8 lui v0,0x77 / lw s0,-0x4064(v0)` loads 4325. Then it takes `s0 + [s1+0x15C0]` and `+1` for the two pages; `slti …,4601` is the bound (the LNKV count). Both go to `jal 0x1494F0(1, id)`.
  - `0x75820C addiu a1,zero,1461` then loads the narration STR.
- **Page show.**
  - `0x75793C`: `s0 = [s1+0x15C0] + [s1+0x15CC]` (page). This is passed to the string fetch `0x2C02E0` on the STR at `+0x1588`.
  - `0x7579A4`–`0x7579C4` then plays `4325 + s0` through `jal 0x1496E0` (again bounded by `< 4601`).
  - The roles of `0x1494F0` (preload/queue) and `0x1496E0` (play) are **inferred** from the call pattern, not traced.

**Data:**

- **Durations.** PS2 durations at `4325 + i` against PC clip `3812 + i` (i = 0–203) agree within 0.15 s for **199/204** pages. The next best offset gives 18/204.
  - The 5 exceptions are pages 16, 17, 48, 50 and 60, which are different takes. Pages 48 and 60 have the same text as page 0, and page 50 the same text as page 2: the PC reuses one take for each, while the PS2 has separate takes.
- **Tail size.** The tail after the stock block holds exactly 72 = 6 × 12 entries (4529–4600), and LINKVOI ends there.
- **Text length.** For the 72 new pages, duration against the text length of STR 1461 entries 204–275 gives **r = 0.938 at lag 0**. The other lags give −0.27 to 0.18.
  - The median is 0.0632 s/char, against 0.0633 on the stock pages (where r = 0.92).
  - Every one of the 276 is 22,050 Hz.

### 7.3 Port plan

1. **Bank.** Nothing to build. The current `build` output (count 4941) already contains PC 4869–4940. `InstallVoiceBank` raises the bound to the loose count, so these ids play once the bank is installed. Without the bank, the stock bound 0xFAF rejects them and the pages stay silent, exactly as today.
2. **DLL (next step, not applied).** Change `Cave_NarrVoice` in `src/game/ps2content.cpp` to the following (EBX is the only output; flags are dead at the exit, `story_text.md` 3):

```
    cmp esi, 17 * 12          ; 0..203: stock
    jb  van
    cmp esi, 18 * 12          ; 204..215: empty row 17
    jb  silent
    lea ebx, [esi + 0x122D]   ; 216..287 -> 4869..4940 (PS2 narration, voice_port.py narration)
    jmp dword ptr [g_back_narrvoice]
  silent:
    mov ebx, 0xFB0
    jmp dword ptr [g_back_narrvoice]
  van:
    lea ebx, [esi + 0xEE4]
    jmp dword ptr [g_back_narrvoice]
```

   - **Bank guard.** An older or smaller loose bank whose count is 4869 or less would make the bound reject these ids, so the pages stay silent; nothing else plays. A bank built with `--last` below 4600 would leave some pages silent.
   - **If dialogue ids ever move.** If a future bank rebuild changes the id rule, regenerate the table and update the constant `0x122D`. The tsv gives `pc_voice_id − pc_narr_idx`.
3. **In-game check (user).** Open Musou → Zhang He (PS2 row 18, PC row 19) → chapter 1. Both briefing pages should be voiced.
   - Page 2 is PC narration 229 (PS2 217, the Guan Du set-up). It should play PC voice 4882 (LNKV 4542, 16.3 s) and match the text.
   - A stock row should keep its PC narration.

## Japanese PC voices (Shin Sangoku Musou 5 PC, JP, 2008-07)

Source: `SS5FHD.zip` (archive.org), an Inno Setup 5 installer (`-1.bin`/`-2.bin` slices, `idska32` headers,
one solid `zlb` LZMA1 chunk; lzma props 0x5D, dict 64 MB). innoextract 1.9 fails on its modified header, so
the stream was decompressed with Python's lzma (FORMAT_RAW) without running the installer
(scratchpad `inno_stream.py`): 2,378,610,675 bytes, ending in a clean LZMA end of stream.

- `LINKDATA.BIN` sits at stream offset 5,253,606 (1,762,680,832 bytes) and `LINKDATA.IDX` follows it at
  1,767,934,438 (same 3 x u32 rows). `tools/linkdata` parses it: **1,571 entries against the English PC's 1,572**
  (one English-PC-only entry near index 7 shifts the rest by one). So it is the base game, **not** the PS2 "Special"
  content (no extra stages or movesets).
- Voices: index = entry 3 (32,144 bytes, the same size as the English PC one), bank = **entry 1570** (210,385,680 bytes,
  English PC 168,847,296). Same format: 4,016 clips, none empty, KOVS + Ogg Vorbis. JP/English-PC clip size ratio: median
  1.26, p10 0.93, p90 1.72, consistent with clip n being the same line in both languages (not yet listened to).
- Extracted to `extracted/jp_pc/voice/voiceidx_jp.bin` and `voice_jp.bin`.
- A Japanese-audio option swaps clips 0-4015 of the ported bank for these and keeps the appended PS2-only
  clips (English: the US PS2 disc has no Japanese track; with the Japanese PS2 disc they are Japanese too, see
  "Japanese PS2 voices" below). Subtitles stay English. Built: see below.

### Japanese voice option (`jpbank` + `[Audio] voice_language`; built, not run in game)

**Bank.** From the tools folder (paths absolute because worktrees have no `extracted/`):

```
cd tools/audio
python voice_port.py jpbank --jp <root>/extracted/jp_pc/voice --en <root>/extracted/port/audio/mods/sound/voice \
    --out <root>/extracted/port/audio --extracted <root>/extracted
```

- Output: `extracted/port/audio/mods/sound/voice_jp/voice.bin` (237,748,672 bytes) and `voiceidx.bin`
  (39,536 bytes, count 4941, the same as the English bank).
- Ids 0-4015: the JP clips byte for byte. `voice_jp.bin` is copied whole, so they keep their JP offsets.
- Ids 4016+: the English bank's clips, appended at 16-aligned offsets.
- A JP clip that is missing, empty, unparsable, not 48 kHz mono, or over the 0x4EF84 read buffer falls back to the
  English clip with the same id. The tool lists such ids; **there are none** (all 4016 JP clips are usable).
- A read-back checks every id against its source bytes.

**`--tail used` (default).** The English tail keeps only the clips something can play:
- the silent clip 4016;
- the 487 PS2-only ids that the PS2 scenarios tag (`scenario_voice_usage`, i.e. `audit`);
- the narration 4869-4940 (ps2content's narration cave; no scenario tags it).

The other 365 tail ids point at the silent clip. Every `@NNNNN` tag of 4016+ in the installed converted scenarios
(`DW6 PC\mods\ps2\`, `mods\scenario\`: 342 distinct ids) is in the kept set.

Why trim:
- With the whole tail (`--tail all`) the bank is 266,107,040 bytes, 41.5 MB more than English. That is about
  7.7 MB more than the 32.2 MiB left (5.2), and `voice.bin` is placed first, so PS2 stage or scenario virtual
  files would be refused ("no address space left").
- Trimmed, it is 13.2 MB larger than English, which leaves about **19.6 MiB**.

**Checks (tool output).**
- **Format.** All 4016 JP and all 4016 EN clips: KOVS with a zero header; Ogg Vorbis 48 kHz mono, nominal 70 kbit/s,
  vendor `Xiph.Org libVorbis I 20050304`. The largest JP clip is 173,119 bytes (id 3813), under the 323,460-byte
  read buffer.
- **Same line per id.** JP/EN log-duration correlation per block, against the same block shifted by one id:

| Ids | Block | r same id | r shifted |
|---|---|---|---|
| 0-3676 | battle lines | 0.72 | 0.32 |
| 3677-3811 | per-officer lines | 0.31 | 0.06 |
| 3812-4015 | Musou narration | 0.46 | 0.06 |

  - A rank correlation over lags of -12 to +12 on 3677-3811 peaks only at lag 0 (0.32; every other lag is 0.12 or less).
  - The narration's low r comes from a small spread: JP sd 0.69 s on a mean of 19.3 s.
  - So the order is consistent everywhere, with no shift. A local reorder inside 3677-4015 is not excluded
    statically.
- **Durations.** The JP/EN ratio is p10 0.95, median 1.31, p90 1.87 (Japanese reads longer). Spot checks: id 0 is
  3.14 s against 2.27 s, 1000 is 3.90 against 3.01, 3812 is 18.03 against 16.44, and 4015 is 19.59 against 19.89.
- **Listening pairs** (not played here): `extracted/port/audio/jp_listen/NNNNN_{jp,en}.ogg` for ids 1, 3700, 3702
  (the two largest duration mismatches in 3677-3811), 3812 and 4882 (an English tail clip in both).

**DLL.**
- **Setting.** `[Audio] voice_language` (0 English, 1 Japanese). It appears in the overlay's Audio tab and the
  add-on's Audio section, and applies at game start.
- **Decision.** `UseJapaneseVoices()` (voice_bank.cpp) decides once. It is true when the setting is 1 and
  `<game>\mods\sound\voice_jp\` holds a valid pair: index count 4016 to 0x4000, second dword 0, every clip inside
  `voice.bin`.
- **Mechanism: entry remapping at startup.**
  - `loose_files.cpp` `ScanMods` always skips `sound/voice_jp/`, so it is never matched as an archive path.
  - When Japanese is on, it also skips the English `sound/voice/` loose pair and adds overrides for the
    `sound/voice/voiceidx.bin` and `sound/voice/voice.bin` entries (3 and 1571) with the JP paths.
  - That works with or without the English loose bank installed.
- **Bound.** `InstallVoiceBank` reads the count from the served index, so the bound follows the bank actually
  served.
- **Fallback.** Without a valid JP bank the English path is unchanged, and the log says why.
- **Log lines.**
  - `voices: voice_language=1 - Japanese bank mods\sound\voice_jp\ (4941 clips)`
  - `mods: sound/voice/voice.bin <- ...voice_jp\voice.bin (Japanese voices)`
  - `voices: bank in use: mods\sound\voice_jp\ (Japanese, loose count 4941)`
  - then the usual `voice id bound 4016 -> 4941`.

### Without a PS2 disc (`jpbank --pc-only`, 2026-12-21)

A player without the PS2 disc still gets Japanese voices for the PC content. The bank is then built on the stock
English bank instead of the ported one:

```
python voice_port.py jpbank --pc-only --jp <root>/extracted/jp_pc/voice --en <root>/extracted/pc/sound/voice \
    --out <out>
```

- `--en` defaults to `extracted/pc/sound/voice` (LINKDATA_UK entries 3 + 1571; build_all `base.pc_voice` extracts
  only those two). It must have exactly 4,016 clips. Nothing reads the PS2 data or needs ffmpeg.
- Output: ids 0-4015 only, the JP clips byte for byte, with the stock English clip for an unusable JP clip (none on
  the checked release). On the real data it equals `voice_jp.bin` / `voiceidx_jp.bin` exactly: 210,385,680 and
  32,144 bytes, count 4016.
- The PS2 path (without `--pc-only`) is unchanged: re-run after the change, both files are byte-identical to the
  installed bank (sha256 `0a5762a0…` / `dec42dff…`).
- **DLL.** A 4016-clip bank passes `ValidBank` (count 4016 to 0x4000). `InstallVoiceBank` reads 4016 from the served
  index and leaves the bound at 4016, so ids 4016+ are rejected by the exe's four compares, as in the stock game.
  Without the PS2 content no scenario tags those ids and the narration cave is not installed (`ps2_content=0`), so
  nothing is lost.
- **With the PS2 voices.** The bound follows the bank that is served, so Japanese voices on a stock-based bank next to
  the PS2 content would make the PS2-only lines silent (not English). The manager therefore builds the Japanese
  bank on the ported bank whenever the PS2 voices are ticked or installed, and rebuilds an installed Japanese bank
  when the PS2 voices are added (installer_pipeline.md §8.2).
- **Address space.** The bank is 41.5 MB larger than the stock one, 14.2 MB less than the ported English bank whose
  placement the 32.2 MiB figure above was measured with, so the PS2 stage files still fit if the PS2 content is
  installed without the PS2 voices.
- Log: `voices: voice_language=1 - Japanese bank mods\sound\voice_jp\ (4016 clips)`, then `no larger loose voice
  bank - exe bound left at 4016`. Not run in game yet.

**Install and check (user).**
- Copy `extracted/port/audio/mods/sound/voice_jp/*` to `DW6 PC\mods\sound\voice_jp\`.
- Set Voices = Japanese and restart the game.
- In the log, look for the lines above, `entry 1571 <- ...voice_jp\voice.bin`, and no "no address space left".
- In game:
  - Any battle: officer lines in Japanese.
  - Musou mode: stock narration in Japanese; PS2-row narration (e.g. Zhang He chapter 1, 7.3) in English.
  - A new PS2 battle: its PS2-only lines in English.

## Japanese PS2 voices (Shin Sangoku Musou 5 Special, 2026-12-23; built, not run in game)

The Japanese PS2 release supplies Japanese audio for the 924 PS2-only clips (PC ids 4017-4940), which the Japanese
option used to keep in English. The US disc has no Japanese track, but the Japanese disc has the same voice archive,
id for id, in Japanese. This section is static analysis plus an offline build. Nothing was listened to or run in game.

### The discs

| | Japanese (two DVDs) | US (SLUS-21774) |
|---|---|---|
| Program (SYSTEM.CNF BOOT2) | `SLPM_550.82` (VER 1.01) on **both** discs; marker files `SLP55082.BIN` (disc 1) / `SLP55083.BIN` (disc 2) | `SLUS_217.74` (VER 1.00) |
| Image | single-layer ISO 9660, 2,281,552 / 2,256,384 sectors | dual layer, 3,749,984 sectors |
| Movies | loose `MVxx_yy/EVnn_kk.PSS` folders, split by story between the discs (disc 1 `MV00_*`, disc 2 `MV01_*`; `MV00`, `MV99`, `MV100` on both) | `LINKMOV0/1.BIN` archives |
| LINKDATA | 1,467 entries (`SM4L`): four extra entries at 65-68, so scenario s is entry **69+s** (US 65+s) and the narration STR is entry **1465** (US 1461) | 1,463 entries |
| LINKVOI | `LNKV`, **4,601 entries**, all 22,050 Hz mono PS-ADPCM, none empty. 180,192 sectors (369,033,216 bytes; header dword 3 = 124). 28,913 s in all | `LNKV`, 4,601 entries, 22,050 Hz. 142,005 sectors (290,826,240 bytes; dword 3 = 126). 22,705 s |

- **Same files on both discs.** These root files are byte-identical on the two discs (sha256): `SLPM_550.82`,
  `SYSTEM.CNF`, `LINKVOI.IDX/.BIN`, `LINKDATA.IDX`, `OVL_00/01.BIN`. So text and voice are not split across the
  discs: either disc gives the whole voice archive. `LINKVOI.IDX` sha256 is `f0301cd9…` (US: `1490e6c3…`).
- **Not the US audio.** No Japanese LNKV entry is byte-equal to any US entry. Only 4 tail entries have the US
  duration within 0.02 s (4011, 4033, 4099 and 4110), and their envelopes differ (r −0.07 to 0.36 against US), so
  that is coincidence. Language is shown by the text-length fit below, not by these screens.
- **Voice-group base table.** The PS2 voice-group base table `{0, 1410, 2488, 3013, 3019, 4190, 4284, 4325}` (§7.2)
  is the same: OVL_00 file offset 0x33900 and ELF 0x2906B0 (US 0x33F80 / 0x28E3A0).
- **Extracted to** `extracted/ps2_jp/`: `LINKVOI.IDX/.BIN`, `SYSTEM.CNF`, `SLPM_550.82`, `OVL_00/01.BIN`,
  `LINKDATA.IDX`, plus LINKDATA entries 60-140 and 1455-1466 under `linkdata/` (for the proof only).

### Mapping: Japanese LNKV n = US LNKV n (high confidence, data)

The Japanese PC clips are the same takes as the Japanese PS2 ones where the two releases share a line. That gives an
exact check in three blocks. A JP PS2 duration within 0.15 s of the JP PC clip counts as a hit; the lag column
compares the JP PS2 clip with the PC clip one id earlier or later.

| Block | Same id | Lag ±1 |
|---|---|---|
| LNKV n = PC n, n < 3677 (battle lines) | **3,664 / 3,677** (log-duration r 0.998) | 248 (r 0.41) |
| LNKV 4190+i = PC 3677+i, i < 135 (per-officer lines) | **134 / 135** | 17 |
| LNKV 4325+i = PC 3812+i, i < 204 (Musou narration, §7) | **204 / 204** | 46 |

- **LNKV 4190-4324 is a new finding.** This block (group 5 of the base table) is the PS2 copy of PC per-officer
  lines 3677-3811 on both discs (US against US PC: 133/135).
- **Takes.** The 13 shared ids that differ by duration (905, 927, 2201, 2215, 2219, 2791, 2873, 2876, 2890, 2892,
  2893, 3223 and 3645) differ from the PC clip. With the Japanese PC release they are below 3677, so the PC clip plays
  and nothing changes. A clip-by-clip check later showed that six of them are the PC recording edited, not other
  takes, and that 903 is another take that the duration test passed ("Japanese voices from the PS2 disc alone").
- **Decoder and gain.** On 14 shared pairs the envelope r is 0.996-0.999 at the same id, against −0.30 to 0.43 for
  id+1. The RMS ratio JP PC / JP PS2 has a median of **0.987**, so the conversion uses gain 1.0 (US: 0.98).
- **Scenario tags.** All 63 Japanese PS2 scenarios (entries 69-131) carry the **identical `@NNNNN` tag sequence** of
  the US ones: 1,187 distinct ids on both, and no id on one disc only.
- **The PS2-only lines themselves (no PC take to compare).**
  - For the 487 tagged tail ids (3677-4177), the Japanese text length (cp932 characters) against the Japanese clip
    duration gives **r = 0.908 at lag 0**, against 0.52-0.57 at lags ±1 and ±2. Against the US clip durations at
    the same ids it gives 0.79.
  - The median is 0.22 s per character. Outliers:
    - fast: 4108, 4109 and 4122, short 8-9 character lines at about 0.10 s/char;
    - slow: 4061 「我……魏……倒ス！」 at 0.50 s/char, a halting line.
  - The outliers are plausible readings but unverified. PC 4401 (= LNKV 4061) and 4448 (= 4108) are in the
    listening pairs.
  - The 72 new narration pages (LNKV 4529-4600): STR 1465 text length against duration gives r = 0.725 at lag 0,
    against −0.18 and −0.13 at ±1.
  - The text at the same tag reads as the same line. For example:
    - 3681 is the Xia Pi / Lu Bu opening;
    - LNKV 4542 is Zhang He's Guan Du narration;
    - LNKV 4600 is Yue Ying at Wu Zhang Plains.
- **Coverage.**
  - All 924 PS2-only ids (LNKV 3677-4600 = PC 4017-4940) have a Japanese clip, and all 924 convert (`--tail all`
    build below).
  - No line exists on one disc and not the other: same count, same tags, no empty entries.
  - Under the default `--tail used`, the bank carries **559 of them in Japanese**: the 487 tagged lines plus the 72
    narration pages. The other 365 ids point at the silent clip, as before.

### Build (`jpbank --jp-ps2`)

```
python -I tools/audio/jp_extract.py ps2extract "<Shin Sangoku Musou 5 Special (DISC 1 or 2).iso>" <root>/extracted/ps2_jp
python -I tools/audio/voice_port.py jpbank --jp-ps2 <root>/extracted/ps2_jp --ffmpeg C:/msys64/clang64/bin/ffmpeg.exe \
    --out <root>/extracted/port/audio_jpps2 [--listen ID ...]
```

(Set `DW6_ROOT=<root>` when running from a worktree: the defaults `--jp`, `--en` and `--extracted` are under it.)

- **`jp_extract.py ps2check|ps2extract`.** The disc is either image, or a folder with `LINKVOI.IDX/.BIN`. The tool
  checks:
  - BOOT2 is `SLPM_550.82`;
  - `LNKV` with 4,601 entries, all at 22,050 Hz, and a BIN that covers its index;
  - it refuses the US archive by its index hash (tested on a folder with the US `LINKVOI` and no SYSTEM.CNF);
  - another index hash is only a warning.

  Only the voice archive (and SYSTEM.CNF) is copied. The Japanese disc is never accepted as the main PS2 disc
  (`mgr_inputs.PS2_KNOWN` is unchanged).
- **`jpbank --jp-ps2 DIR`.**
  1. It first repeats the three-block layout check above against the Japanese PC bank. It stops if a block
     scores below 90%, or below three times the shifted score.
  2. For every kept tail id i ≥ 4017, it converts LNKV i − 340 exactly as `build` does: PS-ADPCM, then soxr to
     48 kHz, then libvorbis 70k mono, then KOVS, at gain 1.0.
  3. A clip stays English when it is empty, fails to encode, fails the clip check (KOVS, 48 kHz mono, at most
     0x4EF84 bytes) or comes out more than 0.05 s off the LNKV length. Those ids are listed. On these discs
     there are none. The fallback was exercised with LNKV 3681 forced empty: 558 of 559 were Japanese, 4021 was
     listed and held the English bank's bytes, and the read-back passed.
  4. Everything else is unchanged: ids 0-4015 are the JP PC clips, 4016 is the silent clip, the kept set
     (`--tail`) and the count are the same, and the read-back compares against the converted bytes.
- **Without `--jp-ps2`.** The output is byte-identical to the existing Japanese bank (re-run on 2026-12-23:
  sha256 `e627897d…` / `e1386559…`, the manifest rows).
- **`--listen ID ...`** writes `jp_listen/NNNNN_jp.ogg` (the built bank's clip) and `NNNNN_en.ogg` (the English
  bank's clip).

**Output** (`extracted/port/audio_jpps2/mods/sound/voice_jp/`, about 35 s with 8 jobs; sha256 `voice.bin`
`b3eea0c4…`, `voiceidx.bin` `3f7f0db0…`, with the msys2 ffmpeg 9.0.2):

| | `--tail used` (default, shipped) | `--tail all` (not kept) |
|---|---|---|
| `voice.bin` | **239,610,160 bytes** | 269,254,368 bytes |
| `voiceidx.bin` | 39,536 bytes, count 4,941 | the same |
| Japanese PS2-only clips | 559 / 559 kept ids | 924 / 924 |
| Largest new clip | 141,922 bytes | the same |

- **Size.** The bank is 1,861,968 bytes larger than the Japanese bank with the English tail (237,748,192) and
  15,041,984 bytes larger than the English bank. Japanese reads longer: the tagged lines average 5.70 s against
  5.09 s in English, and the narration 19.6 s against 16.4 s.
- **Address space.** The headroom left by the trimmed Japanese bank (about 19.6 MiB, "Japanese voice option" above)
  drops by 1.78 MiB to about **17.8 MiB**. This is computed, not measured in a game log. `--tail all` would not
  fit (it is 44.7 MB more than English).
- **Checks on the built bank** (independent script):
  - ids 0-4016 are byte-identical to the current Japanese bank;
  - every Japanese tail clip is within 0.001 s of its LNKV entry;
  - all offsets are 16-aligned and no tail clip is the English one;
  - on 4017, 4021, 4401, 4448, 4517 and 4882, the decoded clip against the JP LNKV decode gives an envelope r of
    0.999-1.000, against −0.08 to 0.47 for LNKV+1.
- **Listening pairs** (not played here): `extracted/port/audio_jpps2/jp_listen/`, with `README.txt` giving the ids,
  the Japanese and English text and the durations:
  - 00001 (a JP PC clip, as a check);
  - 04017, 04021 (Xia Pi), 04401 (the slow line), 04448 (a fast line) and 04517 (scenario lines);
  - 04882 and 04940 (narration).

### DLL: no change (checked in code)

(Without the Japanese PC release, see "Japanese voices from the PS2 disc alone" below; the manager text quoted in
"Pipeline and manager" has been reworded there.)

- The bank keeps the count of 4,941 and the zero second dword, and every clip lies inside `voice.bin`. So
  `ValidBank` / `UseJapaneseVoices` accept it, and `InstallVoiceBank` sets the same bound as for the English-tail
  bank.
- The narration cave already maps PC narration 216-287 to 4869-4940, which are now Japanese.
- The log lines are those of "Japanese voice option" above.

### Pipeline and manager

- **build_all.**
  - `--jp-ps2 <disc>` and step `base.ps2_jp`, which runs `jp_extract.py ps2extract` into `extracted/ps2_jp`.
  - Component `voice_jp_ps2`, step `voice_jp.ps2jp`: `jpbank --jp-ps2 … --ffmpeg … --out extracted/port/audio_jpps2`,
    with deps `voice`, `base.jp` and `base.ps2_jp`, and needs `jp`, `jp_ps2` and `ffmpeg`.
  - The step is the third installer of `sound/voice_jp/`. Like `voice_jp` / `voice_jp.pc`, it has its own output
    folder and a `Step.same` check on the staged `voiceidx.bin`, so switching between the variants rebuilds the
    staged copy. `AFTER` orders it after both.
  - Without `--components`, `--jp-voices` + `--ps2-iso` + `--jp-ps2` picks `voice_jp_ps2` instead of `voice_jp`.
  - `--extracted` also links `ps2_jp`.
  - There are no manifest rows for the new step. `installed_by` still files `sound/voice_jp/` under `voice_jp`
    (used by the manager to attribute staged files). `verify` takes only the rows of the selected steps, so with
    `voice_jp_ps2` the Japanese bank is not checked against the manifest, as with `voice_jp_pc`. `manifest.tsv` is
    unchanged: its `voice_jp` rows still describe the English-tail bank.
- **Manager.**
  - A new optional input, **"Japanese PS2 disc (image or extracted folder)"**: a window field next to the Japanese
    PC release, `--jp-ps2` on the command line. It is checked by `mgr_inputs.check_jp_ps2` (`jp_extract.identify_ps2`).
  - It is used only by `voice_jp`. With `ps2_voices` in the selection and a usable disc, `C.build_components` gives
    `voice_jp_ps2` and `build_argv` passes `--jp-ps2`. Otherwise the behaviour is unchanged: `voice_jp` (English
    PS2 lines) or `voice_jp_pc`.
  - A selection note says which way the PS2-only lines go. `check` prints the notes too.
  - Not recorded: whether an installed Japanese bank had the Japanese PS2 lines. A later install that rebuilds
    `voice_jp` without the disc (e.g. when the PS2 voices are re-ticked) goes back to English PS2 lines, and the
    note says so.
- **Player-facing text** (field help): "Optional, with the Japanese voices and the PS2 voices: your Japanese PS2
  disc (Shin Sangoku Musou 5 Special, either of its two discs), so the PS2-only lines are in Japanese too. Only its
  voice files are read. Keep the North American disc in the PS2 disc field."
- **Checked here.**
  - `build_all --plan` with and without `--jp-ps2`, and without `--ps2-iso`;
  - `dw6manager check` with the real discs;
  - the selection, notes and `build_argv` with a stubbed input set.

  Not run: a manager install, or `build_all` end to end through `voice_jp.ps2jp`. The step's command is the one run
  above, with WORK paths.

### Install and check (user)

- Copy `extracted/port/audio_jpps2/mods/sound/voice_jp/*` to `DW6 PC\mods\sound\voice_jp\`, replacing the
  English-tail Japanese bank. Keep a copy of the old one: sha256 `e627897d…`, also in
  `extracted/port/audio/mods/sound/voice_jp/`. Voices = Japanese.
- **Log.** As before (count 4941), and no "no address space left".
- **In game:**
  - A new PS2 battle, e.g. Cao Pi at Xia Pi: the opening line (PC 4021) should be Japanese.
  - Musou → Zhang He chapter 1: both briefing pages Japanese (PC 4881/4882).
  - A stock battle: unchanged Japanese.
  - Watch for a line that is cut short or plays another line. The ids are proven by data, but no line was heard.

## Japanese voices from the PS2 disc alone (2026-12-23; built, not run in game)

A player with the Japanese PS2 disc (Shin Sangoku Musou 5 Special) and no Japanese PC release now gets Japanese voices
too. The disc's LNKV archive holds the PC lines as well as the PS2-only ones, so the whole bank can be converted from
it. With both releases nothing changes: the PC clips for ids 0-4015 (48 kHz masters, clearer than the PS2's 22 kHz
ADPCM), the disc for the PS2-only lines. Static analysis and an offline build; nothing was listened to or run in game.

### Mapping proof for the PC ids (the JP PC bank as the reference)

The Japanese PC bank was used only as a development reference, to prove the mapping clip by clip. A player's build
never reads it. Method:
- Every JP PC clip was decoded to 22,050 Hz with ffmpeg, and every LNKV entry with `decode_psx`.
- 20 ms RMS envelopes were compared: Pearson r at the best lag within ±0.1 s, against LNKV ±1.
- The mapping is `voice_port.jp_ps2_lnkv`:
  - LNKV n = PC n for n < 3677;
  - LNKV 4190+k = PC 3677+k;
  - LNKV 4325+k = PC 3812+k;
  - PC 4017+ = LNKV id + 340 (previous section).

| Result | PC ids | Evidence |
|---|---|---|
| **Identical take** | 4,000 of 4,016: 3,663 battle lines, 134 per-officer lines, 203 narration pages | envelope r ≥ 0.9915 (median 0.998) at lag 0; margin over LNKV ±1 at least 0.12; duration within 0.003 s |
| **Same recording, edited on the PS2** (Japanese PS2 clip used) | 2791, 2890, 2892, 2893, 3223, 3645, 3731, 3989 | 1 s envelope chunks of the PS2 clip are found in the PC clip at r 0.96-1.00, at one or two constant offsets, or (3989) with a slow drift (below) |
| **Another take** (used with the PS2 content, else the English clip: §5.7) | 903, 905, 927, 2201, 2215, 2219, 2873, 2876 | no chunk matches at a constant offset (scattered r 0.6-0.9) |

The edited recordings:
- **2890, 2892, 2893.** The PC clip has 1.28 s, 2.42 s and 3.08 s more at the start. The PS2 clip is the rest, unchanged.
- **3223.** The PC clip is 10.52 s and the PS2 clip is its last 3.40 s. Only the PS2 clip fits the line: 「我が方から打って出る！　門を開けよ！」,
  17 characters (0.20 s per character, against the median 0.22), English "We shall move to the attack…" (2.70 s).
  The PC clip reads at 0.62 s per character.
- **3645.** The PS2 clip has the first 4 s of the PC recording, then cuts 3.94 s, then has the rest.
- **3731.** The PS2 clip drops the PC clip's last 1.16 s: a short low-level sound, then silence.
- **3989.** Narration page 177 has the text of page 129, and the JP PC clip 3989 is a byte copy of 3941. LNKV 4502
  matches it chunk by chunk (r 0.95-1.00) with an offset drifting from 0 to −0.14 s, as does LNKV 4454 (page 129) against
  4502: the same recording with its pauses re-timed. The whole-clip r of 0.74 comes from that drift.
- **2791.** The first second is the PC recording; the PS2 ending differs (1.99 s against 3.28 s). It is used, but it is
  doubtful: the same slot, edited, and the US disc edits this id too.

On the US disc, the English at 2890, 2892, 2893, 3223, 3645, 3731 and 3989 equals the PC English (r ≥ 0.997). So
for those ids only the Japanese clips differ between the releases.

**The 8 English ids (`voice_port.JP_PS2_OTHER_TAKE`).**
- The US disc re-recorded these ids too: its English clips against the English PC clips give r −0.24 to 0.51, with
  durations 0.81-1.14x. So the slot is the same, deliberately redone for the PS2 release.
- They are Ma Chao's general lines, whose words the PS2 release changed (§5.7). Since 2026-12-26 a bank with the PS2 content
  takes the disc's clips. A bank without it (`--pc-only`) keeps the English clip, which has the words on the screen.
- Durations, JP PS2 / JP PC:
  - 903: 4.95 / 4.88 s;
  - 905: 5.21 / 6.05;
  - 927: 3.29 / 3.53;
  - 2201: 4.48 / 5.63;
  - 2215: 4.28 / 5.21;
  - 2219: 5.35 / 5.51;
  - 2873: 2.97 / 3.29;
  - 2876: 4.37 / 6.33.
- Listening trios are below.

**No match elsewhere.** For the 16 outliers, every LNKV entry within 30% of the duration was searched (envelope, lag
up to ±0.5 s). Only 3989 matched another entry: LNKV 4454 at r 0.998, the page-129 reading, which is the JP PC clip.
For every other outlier the best *other* entry scored at most 0.79. The search compares whole clips, so it would not
find an edited copy at another id; for the 8 English ids there is no whole-clip match elsewhere.

**Gain.** RMS JP PC / JP PS2 over the identical takes, median (p05-p95):
- battle lines 0.985 (0.970-0.995);
- per-officer lines 0.982 (0.968-0.995);
- narration 0.986 (0.984-0.988).

The converted clips are therefore about 0.13 dB louder than the PC ones, and gain 1.0 is kept, as for the PS2-only
lines.

**Sound.** Every Japanese clip of this bank comes from 22.05 kHz PS-ADPCM, so it sounds duller than the PC release's
48 kHz Vorbis. The installer text says so.

### Build (`jpbank --jp-ps2-only`)

```
python -I tools/audio/voice_port.py jpbank --jp-ps2-only --jp-ps2 <root>/extracted/ps2_jp --ffmpeg <ffmpeg> \
    --out <root>/extracted/port/audio_jpps2only                 # (a) with the PS2 voices: on the built English bank
python -I tools/audio/voice_port.py jpbank --jp-ps2-only --pc-only --jp-ps2 <root>/extracted/ps2_jp --ffmpeg <ffmpeg> \
    --out <root>/extracted/port/audio_jpps2only_pc              # (b) without: on the stock bank (extracted/pc/sound/voice)
```

- **`--jp-ps2-only` is an explicit switch.** `--jp` has a default, so a missing `--jp` cannot be detected. With the
  switch, `--jp` is never opened. Both real builds were run with `--jp` pointing at a folder that does not exist.
- **Layout check, without a JP PC bank.**
  - The tool prints whether `LINKVOI.IDX` has the proven sha256, `f0301cd9…` (`JP_PS2_IDX_SHA256`).
  - It then checks, per block, the JP PS2 / English log-duration correlation at the same id against the id shifted by
    one: 0.72 / 0.32, 0.31 / 0.05 and 0.46 / 0.06 on the checked disc.
  - It stops when a block has r < 0.2 or less than twice the shifted r.
  - Another index that passes gets a warning, since the per-id table was proven only on this one.
- **Conversion.** Ids 0-4015 except the 8, and the kept tail ids 4017+ (`--tail used`), are converted as the PS2-only
  lines are (`_jp_ps2_convert`): PS-ADPCM, soxr to 48 kHz, libvorbis 70k mono, KOVS, gain 1.0.
- **English fallback.** A clip that fails a check falls back to English. There are none on this disc.
- **Clip order.** All clips are written in id order at 16-aligned offsets. The read-back compares every id with the
  bytes it should hold.
- **Unchanged modes.** `--jp-ps2` without the switch, `--pc-only` and the default are unchanged. Re-run after the
  change, all three are byte-identical to before: `e627897d…` / `e1386559…` (default), `064cd1bd…` / `babbd2b5…`
  (`--pc-only`) and `b3eea0c4…` / `3f7f0db0…` (`--jp` + `--jp-ps2`).

**Output** (msys2 ffmpeg 9.0.2; another ffmpeg build gives other bytes for the converted clips, as for the PS2-only
lines):

| | (a) `audio_jpps2only` | (b) `audio_jpps2only_pc` |
|---|---|---|
| `voice.bin` | 202,102,592 bytes, sha256 `870783da…` | 172,878,112 bytes, sha256 `478c051c…` |
| `voiceidx.bin` | 39,536 bytes, count **4,941**, sha256 `6cde6fcb…` | 32,144 bytes, count **4,016**, sha256 `ef1709f5…` |
| Japanese | 4,008 PC ids + 559 PS2-only ids | 4,008 PC ids |
| English | 8 PC ids (and the 365 unkept tail ids point at the silent clip, as before) | 8 PC ids |
| Largest clip | 141,922 bytes (id 4928) | 140,738 bytes (id 3836) |
| Against its English base | −22,465,584 bytes (ported bank) | +4,030,816 bytes (stock bank, 168,847,296) |
| Time | a few minutes with 2 jobs | a few minutes with 2 jobs |

- **Size.** Both banks are smaller than their PC-release counterparts: (a) is 37.5 MB under the `--jp --jp-ps2` bank,
  and (b) 37.5 MB under the `--pc-only` bank (210,385,680). The re-encoded 22 kHz material takes fewer bits at the
  same nominal 70k.
- **Address space.** (a) is 21.4 MiB smaller than the ported English bank that the 32.2 MiB headroom (5.2) was
  measured with, so about **53.6 MiB** is left. That is computed, not read from a game log. (b) is 4 MB over the stock
  bank and 51.7 MB under the ported English one, so the PS2 stage files fit as well.
- **DLL** (`voice_bank.cpp`, read; no change).
  - (a): count 4,941 ≤ 0x4000, second dword 0, every clip inside `voice.bin`. So `ValidBank` and `UseJapaneseVoices`
    accept it, and `InstallVoiceBank` raises the bound to 4,941.
  - (b): count 4,016 passes `ValidBank` and the `n < 4016` test. The bound stays at 4,016, as with the `--pc-only`
    bank.
- **Independent checks** (scratch script, against the reference data):
  - `jp_ps2_lnkv` equals the proven mapping for all 4,016 ids.
  - Offsets are 16-aligned and inside `voice.bin`; every clip is at most 0x4EF84 bytes.
  - Every converted clip is within 0.0013 s of its LNKV entry. Against the JP PC clip, exactly 7 ids differ by more
    than 0.05 s: the edited ones except 3989.
  - Decoded envelopes of 55 sampled ids, across all three blocks and both block edges, give r ≥ 0.99 against the JP
    PC clip, except 2791, 2890, 2892, 2893, 3223, 3645 and 3989 (edited; 3731 matches over its length).
  - The 8 English ids hold the English bank's bytes; in (b), the stock bank's bytes, which are the same.
  - (b) ids 0-4015 are byte-identical to (a). (a) ids 4016-4940 are byte-identical to the `--jp --jp-ps2` bank.
- **Listening pairs** (not played here): `extracted/port/audio_jpps2only/jp_listen/`, `NNNNN_jpps2.ogg` against
  `NNNNN_jppc.ogg`, with `README.txt` (texts, durations).
  - Controls: 00001, 03700, 03812.
  - Outliers: 02791, 02893, 03223, 03645, 03731, 03989.
  - All 8 English ids as trios: the unused PS2 take, the JP PC clip and `_en.ogg`, to settle `JP_PS2_OTHER_TAKE` by
    ear.

### Pipeline and manager

- **build_all.** The steps read `extracted/ps2_jp` (`base.ps2_jp`) and never `base.jp`.
  - Component `voice_jp_ps2only`, step `voice_jp.ps2only`: `jpbank --jp-ps2-only --jp-ps2 … --ffmpeg …`, deps `voice`
    and `base.ps2_jp`, needs `jp_ps2` and `ffmpeg` (plus the US disc through `voice`).
  - Component `voice_jp_ps2only_pc`, step `voice_jp.ps2only_pc`: the same with `--pc-only`, deps `base.pc_voice` and
    `base.ps2_jp`, needs `pc`, `jp_ps2` and `ffmpeg`. No US disc.
  - Both install `sound/voice_jp/` with a `Step.same` check, and are ordered after the other three variants (`AFTER`).
  - Without `--components`, `--jp-ps2` without `--jp-voices` picks `voice_jp_ps2only` with `--ps2-iso`, else
    `voice_jp_ps2only_pc`. With `--jp-voices` the choice is as before.
  - `--plan` was run for all six combinations (jp, jp_ps2 or both; with and without `--ps2-iso`). Each selects the
    expected step with the commands above.
- **Manager.**
  - `voice_jp` needs `jp_any`: the Japanese PC release, or the Japanese PS2 disc with ffmpeg (`Inputs.have`). It is
    ticked by default when either is given.
  - `C.build_components` picks `voice_jp_ps2only` (with the PS2 voices) or `voice_jp_ps2only_pc` when `have['jp']` is
    false and `have['jp_ps2']` is true. With the PC release, everything is as before.
  - `build_argv` passes `--jp-ps2` to the three disc steps, and `--jp-voices` only to the three PC-release steps.
  - Re-ticking the PS2 voices next to an installed Japanese bank rebuilds it from whichever Japanese input is given.
  - A selection note says where each part of the bank comes from, and that the PC release sounds clearer.
  - The component description and both GUI field help texts say that the Japanese PS2 disc alone is enough, and that
    the PC release is clearer and preferred for the original game's lines.
  - Checked with stubs: all eight input combinations (selection, build component, flags, notes); the rebuild cases;
    no ffmpeg; and `Inputs.have()` itself.
  - Not run: a manager install, the two new steps through build_all end to end (their command is the one run above,
    with WORK paths), `dw6manager check` on the real discs, and anything in game.

### Install and check (user)

These banks are for players without the Japanese PC release. With both releases, the `--jp --jp-ps2` bank
(`audio_jpps2`, `b3eea0c4…`) stays the right one; trying the PS2-only bank there is an A/B test only.

- **With the PS2 voices.** With the game closed, keep a copy of `DW6 PC\mods\sound\voice_jp\`, then copy
  `extracted/port/audio_jpps2only/mods/sound/voice_jp/*` into it. Voices = Japanese. Restore the copy afterwards.
- **Log.** The same lines as before: count 4941, then `voice id bound 4016 -> 4941`, and no "no address space left".
- **In game:**
  - A stock battle: Japanese, slightly duller than the PC release.
  - A new PS2 battle: Japanese (as with the `--jp --jp-ps2` bank).
  - Listen for the edited lines (`jp_listen/README.txt`) and for a line cut short.
- **Without the PS2 voices.** The (b) bank installs the same way. The log says `(4016 clips)` and `exe bound left at
  4016`.

## Battle shouts and grunts (`sound/se`, 2026-12-23; confirmed in game with the PS2 clips)

The shouts, grunts and soldier voices are not in the voice bank. They are in the sound-effect bank, LINKDATA_UK
entries 1 and 2 (`sound/se/seidx.bin`, `se.bin`). `tools/audio/se_port.py` builds a Japanese copy of it, and the DLL
serves that copy when Gameplay > Voices is Japanese. There is no separate option. Everything below comes from the data,
the exe code and offline tests. The author played a battle with the PS2 bank (`--repeat-cues`): it works.

### Format

- **`seidx.bin`** (1,088 bytes): u32 134, u32 0, then `{offset, size}` for 134 rows: 67 pairs of a `_HBW0000` header row
  and a `_DBW0000` data row. Rows are 16-aligned.
- **`_HBW`:** u32 size at +8, u16 slot count at +0x0E, u32 data bytes at +0x10, then one u32 record offset per slot
  from +0x14. The offsets are relative to +0x0C, and 0 is an empty slot. A record is 0x28 bytes: rate (u16 at +4),
  block align (+8), samples (+0x10), data offset (+0x14), data bytes (+0x18), volume (+0x22). In the 775 voice clips no
  other field depends on the length: they hold one value each, or one per voice group. So only the rate, samples,
  offset and bytes are rewritten.
- **`_DBW`:** the size at +8, then 16-bit mono PCM from +0x0C, each clip at a multiple of 8.

| Pairs | What | Clips |
|---|---|---|
| 0-12 | sound effects, 22,050 Hz; never changed | |
| 13-53 | the 41 officers, in the order of the character ids | 15 each |
| 54-59 | six generic officer voices | 15 each |
| 60-64 | five soldier voices | 10 each (slots 0-7, 17, 18 of 19) |
| 65, 66 | a sixth soldier voice in two versions; on no PS2 disc. The game never loads pairs 64-66; with the added officers their numbers are Meng Huo's (66) and Orochi's (65) (character_import.md, stage D and section 13) | 10 each |

Pairs 13-64 hold 755 clips, all 48,000 Hz.

On the PS2 the bank is `LINKSE.IDX/.BIN` (`SM4L`, 157 pairs of a Sony `IECS` header and PS-ADPCM). A cue finds its
clip through the header's tables (Sset, Smpl, Vagi). The clip order in the body differs between banks and means
nothing.

### Slot mapping (`se_port.py prove`)

| PC pair | PS2 bank | PC slot = PS2 cue | Rate |
|---|---|---|---|
| 13-53 | pair − 5 | slot = cue, 0-14 | 18,000 Hz |
| 54-59 | pair + 36 | 1, 2, 5, 6, 7 = the same cue | 11,025 Hz |
| 60-64 | pair + 36 | 1, 2, 5, 6, 7 = the same cue; 17 = cue 8; 18 = cue 9 | 11,025 Hz |

- **Proof.** The PC's English clips are the American PS2 clips. The 10 ms loudness envelopes correlate above 0.97 for
  660 of the 680 mapped slots, and the raw levels are the same to 0.03 dB. The other 20:
  - Four are 0.93-0.96, and the own slot is still the best match (pair 51 slot 10, pair 57 slot 7, pair 58 slot 6,
    pair 61 slot 18).
  - Pair 43 slot 8 is another take on the American disc.
  - The 15 slots of pair 53 (Yue Ying) are a **different English recording** on the PC, so the envelopes say nothing.
    That pair is matched by position: it is the 41st officer in both games. The Japanese PC bank confirms it (below).
- **Japanese disc = American disc, slot for slot.** Proved by the Japanese PC bank: its clips correlate with the mapped Japanese PS2 clips
  at a median above 0.99, Yue Ying's included, and at 0.86 or more for 679 of the 680. The exception is pair 43 slot 8, another
  take. The earlier evidence, from the two discs alone:
  - All 93 voice banks have the same cue tables on both discs, and the same number of cues.
  - The clip lengths of an officer follow the same pattern over the cues (r 0.85; 0.54 or less when shifted by one).
  - The pitch of the officers' voices agrees bank by bank (r 0.73; about 0 when shifted by one).

### Sources and what stays English

Per clip, in this order:

1. **The Japanese PC release:** the same slot, copied as it is. `jp_extract.py seextract` finds the two entries by
   their content, not by number. Checked on the real files (2026-12-23): entries 1 and 2, `se.bin` 69,138,432 bytes, the
   same 1,083 slots as the English bank, every voice clip 48,000 Hz. **All 755 clips come from it.** It is smaller than
   the stock file, so nothing is resampled.
2. **The Japanese PS2 disc** (`jp_extract.py ps2seextract`; both discs hold the same `LINKSE`).
3. **The English clip.**

From the PS2 disc alone, **680 of the 755 clips are Japanese**: every clip of the 41 officers (615), 30 of the generic
officers and 35 of the soldiers. These 75 stay English because the disc has no clip of their own for them:

- generic officers (pairs 54-59): slots 0, 3, 4 and 8-14 (60 clips);
- soldiers (pairs 60-64): slots 0, 3 and 4 (15 clips).

Pairs 65 and 66 are byte-identical in the English and the Japanese PC release, like the effects (pairs 0-12), so there is
nothing to replace.

The PS2 game itself plays another of the same voice's clips for most of these cues. `se_port.py build --repeat-cues`
does the same and leaves 12 English (slots 13 and 14 of the generic officers), at the price of hearing the same sound
more often. It is off by default.

### Quality and level

- **Officers (18 kHz source): worth using.** The band above 9 kHz is missing, and in the PC's English clips it is only
  −25 to −29 dB of the energy.
- **Generic officers and soldiers (11 kHz source): usable, but audibly duller.** The band above 5.5 kHz is missing
  (−18 to −20 dB in the English clips). Those voices also mix Japanese and English sounds.
- **Level.** The PC plays the American PS2 clips at gain 1.0 and never applied the PS2's per-cue volumes. The Japanese
  recordings are louder, and the Japanese disc turns them down with lower cue volumes. Each clip therefore gets
  Japanese volume / American volume (0 to −3.5 dB), never more than 1. In the banks where the two differ, this brings
  the Japanese average from +2.1 dB to +0.3 dB against the English one. A clip that would pass full scale after
  resampling is turned down to fit.
- Clips are resampled to 48,000 Hz with soxr. Clips from the PC release keep their samples and rate.

### How the game loads it (read in the exe)

- `FUN_0059c110` reads the index whole. `FUN_0059c7b0` reads one pair at a time, by `{offset, size}`, into a temporary
  block of exactly that size. It then copies the pair into the sound device's pool of 0x3080000 bytes (50.9 MB) and
  frees the block. There is no fixed size per pair, only the pool.
- The pool holds the effects, up to 16 officer pairs, and pairs 54-66. With the largest stock pairs that is about
  45.0 MB. `se_port.py` lets the voice part grow by at most 1 MB.
- `loose_files.cpp` can serve `se.bin` in the stock entry's place only when it is **no larger than the stock file**
  (72,286,144 bytes): there are only about 17 MB of virtual offsets left behind the BIN. When a bank is too large,
  `se_port.py` takes the pairs that grew most down to 32,000 Hz, and as a last resort back to English. The bank from
  the PS2 disc is 3.3 MB smaller than stock and needs neither. The one from the Japanese PC release is
  3.1 MB smaller and needs neither. The 32,000 Hz clips have not been tried in the game.
- The sample rate is read per clip, so nothing in the exe is patched.

### DLL

- `UseJapaneseSoundBank` (`voice_bank.cpp`) is true when `voice_language=1` and `mods\sound\se_jp\` holds a valid pair:
  134 rows in order and inside `se.bin`, the right magic and size in every row, and no more than the stock size. A
  missing or mixed pair is refused as a whole. It does not depend on `voice_jp`.
- `loose_files.cpp` then serves the two entries from there, in place, instead of the stock ones or any English loose
  copy.
- **Tested offline** with the DLL's own two source files in a small test program: the real `LINKDATA_UK`, the entry
  names from `DW6_WIN.exe`, and every row read the way the game reads it. All 134 rows come out as built with
  Japanese, and as stock with English. A missing index, a mixed pair, a cut-off file and a too large file all fall
  back to stock.

### Pipeline and manager

- Steps `se_jp` (both sources), `se_jp.pc` and `se_jp.ps2` (one source), after `base.pc_se`, `base.jp_se` and
  `base.ps2_jp_se`. All three install `sound/se_jp/`. Without `--components`, one is added whenever `--jp-voices` or
  `--jp-ps2` is given.
- A Japanese source without a sound bank (for example a folder with only the voice files) is not an error: nothing is
  written, and the shouts stay English.
- In the manager they are part of the "Japanese voices" component, with or without the PS2 voices.
- With `--extracted` the three base steps are skipped: the tree must already hold `pc/sound/se`, and `ps2_jp/LINKSE.*`
  or `jp_pc/se`, else no shouts are built.
- When a source is changed for one without a sound bank, a `sound/se_jp` that an earlier run put into `--out` stays there.
- `se_map.tsv` next to the built `mods` folder lists the source, gain and length of every clip.

### Install and check (user)

- Install the new `dinput8.dll`. With the game closed, copy `extracted/port/audio_se_jp/mods/sound/se_jp/*` to
  `mods\sound\se_jp\` in the game folder. Voices = Japanese.
- **Log:** `voices: voice_language=1 - Japanese battle shouts from mods\sound\se_jp\`, then `entry 1` and `entry 2`
  from `se_jp`, both `in place`.
- **In game:** an officer's normal, charge and Musou attacks and being hit; an enemy officer; soldiers around you; a
  large battle with many officers (memory). Weapon and menu sounds must be unchanged. Then Voices = English and a
  restart: everything English again.
- To undo, delete `mods\sound\se_jp\`.
