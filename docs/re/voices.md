# Battle dialogue voices: PC bank, PS2 bank, porting the PS2-only clips

This is static analysis only. Nothing was run in game.

- **Tool:** `tools/audio/voice_port.py` (`map`, `audit`, `ps2wav`, `pcclip`, `selftest`, `build`, `narration`, `jpbank`).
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
| below 3677 | the same id (same line; 64 PC clips in this range are other takes, and the PC clip is kept) |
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
- The original 4016 clips are copied byte for byte and keep their offsets (checked).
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
- The loose-file loader grows `voice.bin` (the last entry) in place past the end of the BIN and appends `voiceidx.bin`. The BIN is 1,720,356,864 bytes and the loose loader's 2 GB `kVirtualLimit` is 0x7FFFF800, so the bank takes 55.7 MB of the 427 MB above the BIN.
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
  clips (English; the PS2 disc has no Japanese track). Subtitles stay English. Built: see below.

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
