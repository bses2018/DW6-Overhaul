# Story-end recap screen: crash on rows 18-22 (2026-12-18)

User report: after Cao Pi's story (row 18) the ending movie 212 played. The story-end recap screen then
opened, loaded `ui/stend_e.lzp`, and the game crashed about 5 s later:

```
crash: C0000005 at 0062603F (read 000E000A)  esi=000E0002
stack: 005666DE, 00567691, 00553F50, 005A085C, 0040D561
```

The analysis is static only (DW6_WIN.exe, Ghidra and `text.asm`).

**Result.** The recap draws one line per chapter. Each line has a battle thumbnail, taken from a table of
16-byte sprite descriptors at **0x712300**. The table has **19 entries, one per battle id 0-18**, and is indexed by
**battle id**, not by row. Battles 25-29 read past its end. The u16 "texture index" read there is 54-101, but
the stend pack has 3 textures, so the texture pointer comes from heap memory past the pack's 3-entry texture
list. The fault is the draw of that pointer. [proven, except the heap value itself]

Two premises of the bug report did not hold:
- The table is per battle, not per row or per character.
- File 0xA7 of the name table at 0x750A38 is reached as **BIN entry 0x2D** (`0x750C20` + 4·0x2D). It is
  loaded by `FUN_00572d30(0x2D)` at 0x5A0281. The `mov ecx,0xa7` hits at 0x41605B, 0x416CA7, 0x4219F0,
  0x422629 and 0x57AA0A are unrelated: they are sound and effect ids, not file ids.

## 1. The screen

| Item | Value |
|---|---|
| Flow | Musou flow switch 0x40441D (table 0x404860). Step 0xB (0x40474B): when chapter `flow+0x1CC` = 6, the ending movie (0x716D68 / ps2content's movie caves). Step 0xC (0x404795): `FUN_00571da0` (banner), then **screen 8** (`FUN_00407890`, eax = 8). Step 0xD (0x4047C9): screen 0x12 = staff roll. [proven] |
| Factory | 0x406B7A `jmp [4*eax+0x407200]`. Case 8 = 0x406E10: alloc 0x5D40 bytes, ctor `FUN_0059f5d0`. [proven] |
| Class | vtable **0x722180**: 0 dtor 0x59F810 (body 0x5A0180), 1 init **0x5A0270**, 2 term 0x5A0550, 3 done 0x5A05A0, 4 update 0x5A05D0, 5 draw **0x5A0820**, 6 0x40D330. [proven] |
| Pack | init 0x5A0281 `push 0x2D; call 0x572D30` -> `this+0x3888`. G1T with **3 textures**: 0 = 2048×1024 DXT1, 1 = 1024×1024 RGBA8, 2 = 1024×512 DXT1 (header count 3, checked on `extracted/pc/ui/stend_e.lzp`). [proven] |
| Story state | init 0x5A02CB `FUN_00404110`: `this+0x3908` = flow+0x1C4 (**row**), `this+0x390C` = flow+0x1C8 (difficulty). Chapter records: 6 × 16 bytes copied from flow+0x150+0x14 into `this+0x3894`. [proven] |
| Draw | 0x5A0820 calls 0x5A0B10, 0x5A0D00, 0x5A1910 and 0x5A1E00, which build sprites. It then calls 0x550630 and 0x559DE0, and `FUN_00553f10` walks `[0x75C52C]` (return 0x5A085C is in the crash stack). The chapter loop at 0x5A1B97-0x5A1BEB calls **`FUN_005a1ee0`** once per visible line, with chapter `(scroll + i) mod 6`. [proven] |

## 2. Every table read in the class (0x59F810-0x5A2900)

The sweep grepped the whole class for every indexed absolute operand (`[reg + 0x6…/0x7…]`, `[k*reg + …]`), with no
mnemonic filter, and for every absolute descriptor load (`mov ecx,0x7…` / `add eax,0x7…`).

| Site | Table | Index | Status |
|---|---|---|---|
| 0x5A1255 `05 C8 35 71 00` | 0x7135C8 "Legend of" title, 16 B/row | row `+0x3908` | relocated by ps2content (R-STSEL_ART, `g_stsel_art[24]`) [proven] |
| 0x5A209B `0F B6 84 4A C8 6B 71 00` | 0x716BC8 musou scenario | row·6 + chapter | relocated (MUSOU_SCN) [proven] |
| 0x5A20A3 `0F B6 80 60 6A 71 00` | 0x716A60 scenario -> battle | scenario | relocated (SCN_BATTLE) [proven] |
| 0x5A20DF `B9 B8 35 71 00` + `push 0x13` 0x5A20D7 | 0x7135B8 battle-name list, 19 rows | battle | UV only. `FUN_0055b4f0` is pure arithmetic (cell = idx mod cols, idx / cols), so battles 25-29 sample below the list and no table is read. Fixed by B-BLROWS3/B-BLDESC3 when the extended station pack is installed. [proven] |
| **0x5A27A5 / 0x5A27AC** | **0x712300 battle thumbnail, 16 B × 19** | **battle** | **out of range for 25-29: the crash** (§3) [proven] |
| 0x5A2021 `B9 F8 33 71 00` | 0x7133F8 chapter label (1 col × 6) | chapter | in range [proven] |
| 0x5A12DD `B9 88 2E 71 00` | 0x712E88 difficulty (1 × 5) | difficulty, skipped when 5 | in range [proven] |
| 0x5A1843 `B9 E0 22 71 00` | 0x7122E0 rank grid (1 × 16, tex 1) | `FUN_005a0870(difficulty, totals)` | not per row [proven] |
| 0x5A0616 `68 C0 22 71 00` | 0x7122C0 title strip | none | constant [proven] |
| 0x5A0502 `38 99 DC 28 72 00` | 0x7228DC id list, scanned for 0x24 | constant | sets save bit (+0xB4) for id 0x24, not per row [proven] |

No other row/character use: `+0x3908` is read only at 0x5A1226 and 0x5A2092. No `+0x69C` / `+0x1C4` read is outside init. [proven]

## 3. The crash path [proven]

`FUN_005a1ee0(this, line, chapter, record, x, y)` (stdcall, 6 args):

1. 0x5A2092-0x5A20A3: `battle = g_scn_battle[g_musou_scn[row*6 + chapter]]`.
2. 0x5A20E4 `89 44 24 24` stores the battle id into a local while three pushes are pending (frame slot +0x18).
   0x5A2169 `8B 4C 24 20` reloads that slot into **ECX** while two pushes are pending, just before
   `call 0x5A2640` (0x5A2177). EAX = line + 0x4E4. Ghidra's pseudocode drops this ECX argument.
3. `FUN_005a2640` (ret 0xC) does not touch ECX before:

```
5A2799  8B 92 88 38 00 00     mov edx,[edx+0x3888]          ; stend pack
5A279F  8B 52 10              mov edx,[edx+0x10]            ; texture pointer list (3 entries)
5A27A2  C1 E1 04              shl ecx,4                     ; battle * 16
5A27A5  0F B7 B1 00 23 71 00  movzx esi,word [ecx+0x712300] ; desc.tex
5A27AC  8D 89 00 23 71 00     lea ecx,[ecx+0x712300]        ; desc (u,v,w,h,tw,th read below)
5A27B2  8B 14 B2              mov edx,[edx+4*esi]           ; texlist[desc.tex]
5A27B5  89 50 70              mov [eax+0x70],edx            ; sprite 2 (+0x68) +8 = texture
```

4. Sprite +8 is the texture field that `FUN_00566630` passes to `FUN_00625fe0`. The fault at 0x62603F
   (`[esi+8]`, esi = 0x000E0002) is the draw of that pointer.

Table 0x712300: entries 0-18 are `{2, 5+b, u, v, 192, 112, 1024, 512}`, i.e. texture 2 (the 1024×512 DXT1 of the
log, `fd0b8400`), a 5×4 grid of 192×112 cells. Cells 0-18 are used. Cell 19 (768,336) is not referenced; whether it is blank was not checked (the texture was not decoded) [inferred]. Past entry 18 lie
other data (0x712430 floats, then a u16 list at 0x712440). The first word of each out-of-range entry is the
texture index it yields:

| Battle | Entry VA | desc.tex |
|---|---|---|
| 25 | 0x712490 | 54 |
| 26 | 0x7124A0 | 58 |
| 27 | 0x7124B0 | 62 |
| 28 | 0x7124C0 | 66 |
| 29 | 0x7124D0 | 101 |

All five are past the 3-entry list. The pointer read is therefore heap data, and its value (0x000E0002 here) is
not predictable. [proven for the index; the heap value is inferred]

The fault came 4.6 s after the screen loaded, not on the first frame. This is probably the intro animation, or
the chapter line entering the visible window, because lines are built only when shown (state `+0x5D04`, test at
0x5A1BF0). The gating was not traced. [inferred]

## 4. Affected rows [proven, script over `kNewMusouScn` / `kNewScn` and 0x716A60]

| Row | Story | Battles by chapter | Out of range (chapter: battle) |
|---|---|---|---|
| 18 | Cao Pi | 2, 26, 13, 16, 18, 6 | 1: 26 |
| 19 | Zhang He | 5, 8, 12, 15, 29, 18 | 4: 29 |
| 20 | Ling Tong | 8, 10, 11, 28, 13, 14 | 3: 28 |
| 21 | Taishi Ci | 0, 25, 2, 6, 11, 13 | 1: 25 |
| 22 | Ma Chao | 27, 9, 10, 12, 14, 29 | 0: 27, 5: 29 |
| 23 | Yue Ying | 7, 8, 10, 12, 15, 18 | none |

All six lines are shown and scroll, so every row with a new battle crashes at the recap. Stock rows use battles
0-18 only (challenge battles 19-23 are scenarios 45-49, not in any story row).

## 5. Proposed fix: R-STENDTHUMB (relocate and extend, in ps2battles.cpp)

The table is battle-keyed, so it belongs with R-PREVIEW / R-NARRPOS in `src/game/ps2battles.cpp`, which already
sizes battle tables to `kBattleSlots` = 30 and has `kDonor`. Rows 18-22 are only playable with the new maps, so
the ps2_maps gate that wires ps2battles covers every case that can reach the screen.

- Table: `constexpr uintptr_t kTabStendThumb = 0x00712300;` (16-byte descriptors [19], stend_e.lzp texture 2).
- Owner: `uint16_t g_stend_thumb[kBattleSlots][8];`
- Build (in `BuildTables`):
  - entries 0-18: copy from 0x712300 (19 × 16 bytes);
  - entries 19-24: copy entry 0. They are never reached from a story row; 0x18 is the "none" pad;
  - entries 25-29: copy entry `kDonor[b-25]` = {3, 5, 1, 11, 18}, the Wu, Guan Du, Hu Lao, He Fei and Wu Zhang
    thumbnails, the same donors as the Free Mode preview and the narration positions.
- Sites (`Disp {va, expect}`). A whole-file dword scan of [0x7122C0, 0x7124C0) finds only these two in the table's
  range:
  - `{0x5A27A8, 0x712300}` in `0F B7 B1 00 23 71 00` (movzx esi,word [ecx+disp32]) at 0x5A27A5;
  - `{0x5A27AE, 0x712300}` in `8D 89 00 23 71 00` (lea ecx,[ecx+disp32]) at 0x5A27AC.
- `RELOC("R-STENDTHUMB", kTabStendThumb, g_stend_thumb, kStendThumbSites)` in ps2battles' `kRelocs`.
- Do not move 0x7122C0 (0x5A0617, title strip), 0x7122E0 (0x5A1844, rank grid) or the 0x712440 list
  (0x599871, 0x59E330, 0x59E389, 0x59E42D). They are separate data.

An index clamp (`cmp ecx,18; jbe; xor ecx,ecx` in a cave at 0x5A27A2) would also stop the crash, but it shows
battle 0's picture and does not match how the other battle tables are handled. The relocation is two disp32 writes
and needs no cave.

**Real art (optional, later).** The PS2 ELF and OVL_00/OVL_01 hold no copy of this table: scans for 192×112,
96×56 and 384×224 cell runs as u16, i16, u32 and f32, at strides 8-64, found nothing. Five new thumbnails do not fit
the stock 5×4 grid, which has at most one unused cell. They need an appended texture 3 in an extended `mods/ui/stend_e.lzp`,
built the same way as `station_banners.py` / the snsel previews, with descriptors `{3, 3, u, v, 192, 112, tw, th}`
for 25-29. The DLL would recognise the pack by its LZP2 size, as it does for the station and snsel packs.

## 6. Neighbouring screens

| Screen | Per-row / per-battle data | Status |
|---|---|---|
| Ending movie (flow step 0xB) | `0x716D68[row]` | ps2content movie caves (`g_mov_end`) [proven] |
| Flow step 0xC banner | `FUN_00571da0`, battle-keyed | ps2battles C-BTLBOUND1/2, K-BTLFILE [proven] |
| Staff roll, screen 0x12 (ctor `FUN_005bc3d0`, vtable 0x7223A8, pack BIN 0x2C = `ui/staff_eUK.lzp`) | One table, 0x711458 (16 B × 10), read in a fixed loop of 10 (0x5BC840-0x5BC866). The indexed-operand sweep of 0x5BC3D0-0x5BD000 finds no other table, and no row or battle read. | safe [proven for that range; its callees 0x5BCCB0-0x5BE830 were not swept] |
| Gallery ending / post movies | `0x716D68`, `0x716D00` | MOV_END_GAL / MOV_POST_GAL relocated, new rows = none (they do not show in the gallery; no crash) [proven] |
| Story select title | 0x7135C8 | R-STSEL_ART, also used by this screen at 0x5A1255 [proven] |

Not checked: the save prompt and the title return after the staff roll, and the encyclopedia's character
entries.
