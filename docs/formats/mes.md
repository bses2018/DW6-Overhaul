# `.mes` string tables

Status 2026-12-12, static work only. "Confirmed" means read in `DW6_WIN.exe` code (VAs below) or checked byte for byte on every file named here.

The four PC `ui/*.mes` files hold the story text. The Musou **narration** is one of them (`ui/narration_e.mes`); the narration has **no separate text format**. Its pictures are in `ui/narration/charaNN.lzp` (G1T art) and in the scene table at exe `0x711808` (section 4). The PS2 STR entries 1459-1461 use the same format, and so do the string sections 6 and 8 of the scenario files (`tools/scenario/scnfmt.py`).

Tool: [tools/text/mes.py](../../tools/text/mes.py). It reads and writes the format, and it rebuilds all seven files below byte-identical (`python -I tools/text/mes.py test`).

## 1. Layout (confirmed)

```
u32  count
u32  offset[count]     // byte offset of string i, counted from the start of the file
char strings[]         // NUL-terminated Latin-1, back to back in index order
```

The layout is little-endian, with no magic, padding, alignment or size field. Every stock file is **canonical**:

- `offset[0] = 4 + 4*count`;
- each string starts one byte after the previous NUL;
- no two entries share an offset (an empty string has its own lone `\0`);
- the file ends at the last NUL.

`mes.build()` writes exactly this layout, so packing the parsed strings reproduces the file.

| File | LINKDATA id | Entries | Bytes | Longest | Round trip |
|---|---|---|---|---|---|
| `ui/loading_e.mes` | 6 | 92 | 28,853 | 441 | identical |
| `ui/stsel_e.mes` | 30 (0x1E) | 17 | 2,995 | 210 | identical |
| `ui/snsel_e.mes` | 32 (0x20) | 45 | 3,546 | 94 | identical |
| `ui/narration_e.mes` | 48 (0x30) | 204 | 56,820 | 346 | identical |
| PS2 1459 (stsel + 6) | — | 23 | 4,060 | 218 | identical |
| PS2 1460 (snsel + 5 empty + 13) | — | 63 | 4,983 | 118 | identical |
| PS2 1461 (narration + 72) | — | 276 | 75,913 | 347 | identical |

All four PC entries are stored raw in the archive (`zsize = 0`), so the extracted file is the archive bytes.

## 2. Text content

- **Encoding.** Latin-1. The only control byte in these seven files is LF (0x0A, a line break): 141 of them.
- **Colour codes.** ESC (0x1B) codes appear in other text of the same engine: `ESC 'C' digit` sets a colour and `ESC 'R'` resets it (scenario sec 6/8, `dictionary_e.bin`). They are not in these files.
- **Bios.** A character bio in `loading_e.mes` is `Name\nText`.
- **Loading text.** A scenario loading page is `paragraph\n\nteaser`.

## 3. How the game reads it (confirmed)

Each owner calls the LINKDATA loader `FUN_004026a0(id, 0, 0, 0)`. The loader allocates the entry's own size, so a larger loose file is read whole. It then passes the buffer to the parser at `0x572DE0` (ECX = descriptor, EDX = buffer):

```
desc.base  = buf
desc.count = *(u32*)buf
desc.table = buf + 4
for i < count:  table[i] += buf      // offsets rebased to pointers, in place
```

Every fetch is inline: `i < desc.count ? desc.table[i] : ""`, with the empty string at `0x71E1FB`. **Nothing in the exe hard-codes a count.** Entries can be appended freely, and an index past the end shows an empty string (it does not crash).

| File | Loaded at | Descriptor (base/count/table) | Fetch site | Index | Glyph-buffer count passed to `FUN_00557e20` |
|---|---|---|---|---|---|
| loading_e | `0x5720A0` (`FUN_00572020`) | `[0x75C588]` +0x24/+0x28/+0x2C | `0x5AB44E` page 0; `0x5AB57A` pages 1-2 | page 0: scenario id `[edi]`; pages 1-2: `0x32 + char` (`0x5AB57E add eax,0x32`) | 0x258 (600) |
| stsel_e | `0x5A2E9A` | screen +0x18/+0x1C/+0x20 | `0x5A4C3E` | select screen's row `[esi+0x74AC]` (written at `0x5A3680`) | 0x100 |
| snsel_e | `0x5B9626` | screen +0x18/+0x1C/+0x20 | `0x5BB941` | scenario id `[ebx+0xB084]` (written at `0x5BA163` from the battle list `+0xC8`) | 0x80 |
| narration_e | `0x5AE766` (`FUN_005ae740`) | screen +0x18/+0x1C/+0x20 | `0x5AE82A` | `[edi+0x70] + page` = 2·(row·6 + chapter) + page | 0x200 (`0x5B002B`) |

The narration fetch also derives the voice id from the same index (`0x5AE859 lea ebx,[esi+0xEE4]`); see `docs/re/story_text.md` section 3.

## 4. Narration scene table (exe data, not a file)

`0x711808`, `u8[17*12][5]`, indexed by the narration index. In each record:

- byte 0 is the scene layout;
- bytes 1-4 are up to four characters, with 0x29 = none.

`FUN_005ae740` loads `ui/narration/charaCC.lzp` as archive id 0x31 + CC for every character it lists. The DLL relocates this table to 24 rows (`R-NARR_PORTRAIT`).

## 5. Text form used by the tools

`mes.py dump FILE OUT.txt` and `mes.py pack IN.txt OUT.mes` convert between the binary and an editable UTF-8 form:

```
=== 0
first string
it may span lines
=== 1
...
```

- **Headers.** One `=== <index>` header per entry, numbered from 0 with none missing.
- **Body.** The body runs to the next header, and exactly one trailing LF is dropped.
- **Escapes.**
  - `\e` = ESC
  - `\r` = CR
  - `\\` = a backslash
  - `\xNN` = any other byte below 0x20
- **Round trip.** Text → binary → text is lossless, and it was tested on all seven files.
