# PS2 movies (LINKMOV0 / LINKMOV1)

The PS2 disc is a dual-layer DVD9 (7,679,967,232 bytes).
- Layer 0's ISO9660 volume covers 1,975,056 sectors and lists `LINKMOV0.BIN` (116 movies, 3.06 GB).
- Layer 1 has its own volume descriptor at absolute sector 1,975,056, so its LBA 0 is absolute sector 1,975,040. It holds `LINKMOV1.BIN` (141 movies, 3.58 GB) at layer LBA 268.
- A normal ISO listing of layer 0 does not show `LINKMOV1.BIN`.
- Both `.IDX` files are `SM4L` indexes; see `linkdata.md`.

Tool: [tools/ps2/movies.py](../../tools/ps2/movies.py) (`list`, `extract`). The listing with durations is `extracted/lists/ps2_movies.txt`.

## Format

Each entry is an MPEG-2 program stream (PS2 PSS):
- video: MPEG-2, 640×336, 29.97 fps, 2.2-4.5 Mbit/s;
- audio: Sony ADPCM in private stream 1.

## Numbering

There are 257 archive entries. The ELF loads both indexes at boot (0x145270): `LINKMOV0` into a table at 0x4CF0E0 (archive type 6) and `LINKMOV1` into 0x4CF480 (type 7). The generic archive readers 0x146600/0x146800 index those tables by a handle: 0x146B10 decodes the type from the high bits (0x02000000 = type 6 = LINKMOV0, 0x01000000 = type 7 = LINKMOV1), and the low bits are the entry.

**Archive index** *n* (the numbering of `movies.py`, `extracted/lists/ps2_movies.txt` and `extracted/ps2_movies/movieNNN.pss`) means `LINKMOV0[n]` for *n* < 116, otherwise `LINKMOV1[n - 116]`. **It is not the movie id.**

### Logical id -> archive entry (solved)

The game (Musou tables, gallery, PC files) uses **logical** movie ids. Logical ids 0-191 are the PC movie ids. The PS2 movie player turns a logical id into a handle at 0x17D16C (type, inline compares) and 0x17E810 (entry):

| Logical id | Archive entry | Archive index |
|---|---|---|
| 0-2 | `LINKMOV0[id]` | 0-2 |
| 3-102 | `LINKMOV1[id - 3]` | 116-215 |
| 103-192 | `LINKMOV0[id - 100]` | 3-92 |
| 193-232 | `LINKMOV1[id - 93]` | 216-255 |
| 233-255 | `LINKMOV0[id - 140]` | 93-115 |

This adds up to the archive sizes (LINKMOV0: 3 + 90 + 23 = 116, LINKMOV1: 100 + 40 = 140 reachable). Id 256 falls through 0x17E810 to `LINKMOV1[0]`, so `LINKMOV1[140]` (archive 256) is never played. Its duration (47.15 s) equals archive 93's, so it is probably a spare copy.

[tools/ps2/movie_ids.py](../../tools/ps2/movie_ids.py) implements the mapping and checks it statically:

- **PC ids 0-191.** The PC Musou movie tables (pre 0x716C30, mid 0x716C98, post 0x716D00, end 0x716D68) are byte-identical to PS2 rows 0-16, so logical ids are PC ids.
- **Content match.** [movie_match.py](../../tools/ps2/movie_match.py) (three 24x12 grayscale frames plus duration, `extracted/lists/movie_match.json`) agrees on 173 of its 175 pairs. The other two (PC 180/191 vs archive 80/91) are a swap at equal score 23.8. The 17 PC movies the matcher left unpaired map exactly onto the 17 scattered "PS2-only" entries it reported (2, 6, 11, 25, 44, 70, 74, 81, 84, 89, 132, 136, 148, 159, 172, 208, 212), so those were mismatches, not new movies.
- **Durations.** 190 of 192 PC movies are within 0.5 s of their mapped PS2 entry. PC 52 vs archive 165 is 0.87 s off. PC 189 (40.84 s) vs archive 89 (31.73 s) is the same scene, checked frame by frame, with 9 s cut on PS2.
- **Pictures.** Contact sheets match the Musou tables: archive 216 = logical 193 shows Zhang He (row 19 ch1 pre), archive 93 = logical 233 shows Ma Chao with Cao Cao (row 22 ch1 pre), and archive 103 = logical 243 shows Yue Ying with Zhuge Liang (row 23 ch1 pre).

### Which movies are new

The 65 archive entries no PC id reaches are archive 92-115 and 216-256, which are logical 192-255 plus archive 256.

- **Musou rows 18-23** use the 60 logical ids **193-252**: 40 in LINKMOV1 (archive 216-255) and 20 in LINKMOV0 (archive 93-112).
- **Not used by the Musou tables:**
  - logical 192 (archive 92, 144.8 s, a Warriors Orochi 2 trailer);
  - logical 253-255 (archive 113-115; 253 is a Lu Bu scene);
  - archive 256 (unreachable).

The earlier set "archive 192-256" was wrong. Archive 192-215 are PC movies 79-102, and archive 93-112 were missing from it. `extracted/port/movie/movieNNN.wmv` is named by **archive index**, so do not install it as is. The frames once sampled there ("193 shows Yue Ying", ...) were archive indexes too.

### Musou movie tables

The PS2 tables are at ELF file offsets 0x2AFDA0 (pre, u8[24][6]), 0x2AFE30 (mid, u16[24][6], 0x100 = none), 0x2AFF50 (post, u16[24][6], 0x100 = none) and 0x2B0070 (end, u8[24]). Rows 17-22 hold logical ids. `kNewMovPre/Mid/Post/End` in `src/game/ps2content.cpp` (PC rows 18-23) are **identical** to them, and `MovieOrNone(id)` opens `mods\movie\movie<id>.wmv`. **No table correction is needed.** Only the files must be named by logical id.

| PC id | PS2 entry | PC row (char) | slot |
|---|---|---|---|
| 193-202 | LINKMOV1[100-109] | 19 Zhang He | 193 ch1 pre, 194 ch1 post, 195 ch2 pre, 196 ch3 pre, 197 ch3 mid, 198 ch4 pre, 199 ch5 pre, 200 ch5 mid, 201 ch6 pre, 202 end |
| 203-212 | LINKMOV1[110-119] | 18 Cao Pi | 203 ch1 pre, 204 ch1 post, 205 ch2 pre, 206 ch3 pre, 207 ch3 post, 208 ch4 pre, 209 ch4 mid, 210 ch5 pre, 211 ch6 pre, 212 end |
| 213-222 | LINKMOV1[120-129] | 21 Taishi Ci | 213 ch1 pre, 214 ch2 pre, 215 ch2 post, 216 ch3 pre, 217 ch4 pre, 218 ch4 mid, 219 ch5 pre, 220 ch5 post, 221 ch6 pre, 222 end |
| 223-232 | LINKMOV1[130-139] | 20 Ling Tong | 223 ch1 pre, 224 ch2 pre, 225 ch3 pre, 226 ch4 pre, 227 ch4 mid, 228 ch5 pre, 229 ch5 post, 230 ch6 pre, 231 ch6 mid, 232 end |
| 233-242 | LINKMOV0[93-102] | 22 Ma Chao | 233 ch1 pre, 234 ch1 post, 235 ch2 pre, 236 ch2 mid, 237 ch3 pre, 238 ch4 pre, 239 ch5 pre, 240 ch6 pre, 241 ch6 mid, 242 end |
| 243-252 | LINKMOV0[103-112] | 23 Yue Ying | 243 ch1 pre, 244 ch1 post, 245 ch2 pre, 246 ch2 mid, 247 ch3 pre, 248 ch4 pre, 249 ch5 pre, 250 ch5 post, 251 ch6 pre, 252 end |

pre = before the chapter (C-MOVPRE), mid = after stage select (C-MOVMID), post = after the battle (C-MOVPOST), end = ending (C-MOVEND).

## Conversion

[tools/ps2/pss_audio.py](../../tools/ps2/pss_audio.py) decodes the audio:
- private stream 1, substream `FF xx 00 00`;
- `SShd` (codec 0x10 = PS-ADPCM, 48 kHz, 2 channels, interleave 0x20) followed by `SSbd`;
- output: WAV.

ffmpeg's demuxer does not expose this stream.

[tools/ps2/convert_movies.sh](../../tools/ps2/convert_movies.sh) muxes that WAV with the MPEG-2 video and names the output by **PC id**, from a map file of `<archive> <pc id>` lines (`convert_map.txt`, written by `movie_ids.py`):
- video: lanczos 640×336 → 1280×672, letterboxed to 1280×720, WMV2 at 12 Mbit/s (`--mp4`: H.264 CRF 14 with AAC 256k, for our own player, re/movies.md §6);
- audio: WMA2 at 192 kbit/s;
- runs one file at a time, at low priority, with `-threads 2`; existing outputs are skipped.

The 360 movies in `mods\movie` are 1280×720 WMV3/VC-1 with 5.1 WMA Pro. ffmpeg has no encoder for either, so WMV2/WMA2 in ASF at the same 1280×720 is the closest match. `movies.cpp` plays through DirectShow's WM ASF Reader, and Windows' WMV DMO decodes WMV2 (WMV8). In-game playback has not been tested.

Steps (static, no game launch):

```
python -I tools/ps2/movie_ids.py . extracted/port/movie_mods C:/msys64/clang64/bin/ffprobe.exe
python -I tools/ps2/movies.py extract "Dynasty Warriors 6 PS2.iso" extracted/ps2_disc extracted/ps2_movies 93-112,216-255
bash tools/ps2/convert_movies.sh C:/msys64/clang64/bin/ffmpeg.exe extracted/ps2_movies \
     extracted/port/movie_mods/mods/movie <tmp dir> extracted/port/movie_mods/convert_map.txt
```

Output: `extracted/port/movie_mods/mods/movie/movie193.wmv` - `movie252.wmv` (60 files) plus `extracted/port/movie_mods/manifest.json` / `manifest.csv`, which list PC id → PS2 archive/entry → row/char/chapter/slot, including the unused new ids. Copy `mods\movie\*.wmv` into the game's `mods\movie\`.

The first build reused 40 older encodes. Logical 193-232 came from `extracted/port/movie/movie216-255.wmv`, made with the same settings and checked with ffprobe for duration, WMV2/WMA2 and 1280×720. Only logical 233-252 were encoded fresh.
