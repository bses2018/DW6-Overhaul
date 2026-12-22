# LINKDATA archives

All three versions pack almost all game data into a `LINKDATA` archive: an index file (`.IDX`) and one large data file (`.BIN`). The archive itself stores no names, only index numbers. On PC, `DW6_WIN.exe` has a table of 1,572 path strings at VA `0x750C20` (`char*[1572]`) indexed the same way, so the tool extracts PC files under their real paths. The tool for reading them is [tools/linkdata/linkdata.py](../../tools/linkdata/linkdata.py).

| Version | Index | Data | Entries | Byte order |
|---|---|---|---|---|
| PC (UK, Aug 2008) | `LINKDATA_UK.IDX` (23,940 B) | `LINKDATA_UK.BIN` (1.72 GB) | 1,572 | little-endian |
| Xbox 360 (NTSC) | `LINKDATA.IDX` (29,888 B) | `LINKDATA.BIN` (1.89 GB) | 1,977 | big-endian |
| PS2 (SLUS-21774) | `LINKDATA.IDX` (23,424 B) | `LINKDATA.BIN` (328 MB) | 1,463 | little-endian |

## PC and Xbox 360 index

The index is a list of 12-byte records. Each record holds three 32-bit fields:

```
u32 size    // decompressed size in bytes
u32 zsize   // compressed size in bytes; 0 means the file is stored uncompressed
u32 flags   // byte offset into the chunk-size table that follows the records (see below)
```

The index stores no offsets. A file's offset is the running total of all earlier files' stored sizes, each rounded up to the next multiple of 2 KB (`0x800`). The stored size is `zsize` if it is non-zero, otherwise `size`. On PC, the end of the last record is `0x668A9000`, which is exactly the BIN's size.

After the records comes the chunk-size table: 5,076 bytes on PC and 6,164 bytes on 360. For a compressed entry, `flags` is the byte offset in this table where that entry's per-chunk compressed sizes begin. The loader uses it to queue chunk decompression jobs. The extractor doesn't need it, because every LZP2 block also records its own sizes.

**Where the evidence comes from:** `DW6_WIN.exe` function `FUN_00401c80`. It reads `./LINKDATA_UK.IDX` and copies 0x189 × 4 = 1,572 records into a table at `this+0x240`, with a stride of 0x14 bytes per record (size, offset, zsize, flags). It then copies the trailing table into a separate buffer at `this+0x7d10`.

## PS2 index

```
char magic[4] = "SM4L"
u32  count            // 1463
u32  total_sectors    // equals BIN size / 0x800
u32  0
struct { u32 sector_offset, sector_count, size, flags; } entries[count];
```

The PS2 entries are laid out back to back with no gaps between them.

The PS2 index has no compressed-size field, so `linkdata.py extract --ps2` writes the 22 LZP2 entries as stored (`NNNN.lzp2`, still compressed). `tools/ps2/ps2fmt.py` (`load(id)`) decompresses them on read.

## LZP2 compression

LZP2 is used for 501 PC entries, 701 Xbox 360 entries and 22 PS2 entries. A compressed entry is a sequence of blocks, each starting on a 2 KB (`0x800`) boundary relative to the entry's start:

```
char magic[4] = "LZP2"
u32  0x3F8147AE    // reads as the float 1.01f; probably a version number
u32  size          // decompressed size of this block, at most 0x80000
u32  zsize         // compressed payload size
u8   payload[zsize]
```

The block headers are little-endian on all three platforms, including the Xbox 360. Blocks repeat until the entry's decompressed size is reached.

The payload is a byte-oriented LZ stream. Each control byte `c` selects one operation:

| `c` | Operation |
|---|---|
| `0x00` | End of stream |
| `0x01`-`0x3F` | Copy the next `c` bytes as literals |
| `0x40`-`0x7F` | Fill: read byte `n`, read byte `v`, and write `v` repeated `((c & 0x3F) << 8 \| n) + 4` times |
| `0x80`-`0xFF` | Match: read byte `n`, then copy `((c >> 3) & 0xF) + 3` bytes from `((c & 7) << 8 \| n) + 1` bytes back. The copy may overlap its own output. |

Match lengths therefore run from 3 to 18 and distances from 1 to 2,048.

**Where the evidence comes from:** `DW6_WIN.exe` function `FUN_00520e80`. It is reached from the loader `FUN_00402270` through `FUN_00401840` and a worker job at `0x4016d0`.

`tools/linkdata/lzp2.py` implements both directions. Its compressor is greedy within the same 2 KB window and round-trips exactly, which is what modding needs to write files back.

## File types (by first 4 bytes)

- **PC:** G1T textures (`GT1G`), G1M models (`_M1G`), `KLDM`, `LHSK`, `PETS` (STEP), `HIMP`, unnamed tables.
- **PS2:** `TIM2` and `tm3 ` textures, `PS2 ` models, `LINK` sub-containers, `ACT `, `POIN`, `slop`, `STEP`, plus 22 LZP2 entries.
- **Shared formats:** STEP (stage data) and LZP2 appear in both lineages. The texture and model formats are entirely different. The PS2 version is built on the older PS2-era engine.
