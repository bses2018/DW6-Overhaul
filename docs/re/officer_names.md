# Officer names in battle: `ui/name_e.lzp`, the overhead name, the target gauge

Static analysis only (2026-12-18). The game was not run. Confidence is marked **[high]**, **[med]** or **[low]**.

The problem: Han Sui's five generals at Tong Gate (PC unittype 326-330, PS2-only officers Hou Xuan, Cheng Yi, Cheng Yin, Yang Qiu, Liang Xing) show "Xiahou Dun". The PC records 326-330 are placeholders whose name id (unittype dword 0) is 0.

## 1. Summary

- **Battle names are images.** In battle, officer names are drawn as pre-rendered images from `ui/name_e.lzp` (archive entry 8). The cell is picked from a *name id* by a fixed grid formula. No per-name table or bound is involved, apart from the layout switch at id 0x14C. **[high]**
- **Two battle HUD elements draw a name image:**
  - The **overhead name above units** (`FUN_00562060` → `FUN_00563320`). This is the "name + health bar" the user sees above nearby officers, allies included, from the start of the battle.
  - The **target gauge** (`FUN_00556e90` fills it, `FUN_005574c0` draws it).
  - Both take the name id from **unittype dword 0**, through `FUN_00423e90` with **ESI = unittype id** (the character record +0x1C). The officer slot is not used, so the placeholders' name id 0 draws the "Xiahou Dun" cell. **[high]**
- **The sec 1 override does not name the unit.** `ps2_to_pc.py` writes the sec 1 name override, which goes to slot +0x2E4. That field is the **squad label**: the small first line of the target gauge, and the squad name in messages. Its default is the leader's unittype name id, and stock scenarios use it for labels such as "Roving attack", "Defense", "Base", "Horse Gate" and "Refugee" (§4). The overhead name never reads it. In the stock pack, cells 326-330 are **blank**, so the label line now draws nothing. **[high]**
- **The K-HUDNAME patch hooks the wrong code.** It patches 0x432065 (`FUN_00431FC0`), which runs only on loading and briefing screens. Neither image path goes through it.
- **Spare room is enough.** Cells 326-330 already exist in texture 4 and are empty. Painting five names there is enough: no remap, no appended texture, no bound change. **[high]**
- **One catch: texture 4 is upscaled.** All six `name_e` textures have installed upscaled replacements in `DW6 PC\mods\textures`, keyed by the CRC of the stock texture. Editing texture 4 changes its CRC, so a matching 2048x1024 DDS must be written as well (§6). **[high]**

## 2. Loading `name_e.lzp`

`FUN_00558390` loads both font-like UI banks into the object at `[0x75C53C]`:

| Address | Bytes | Meaning |
|---|---|---|
| 0x55839B | `6A 07` / `E8 8E A9 01 00` | `FUN_00572d30(7)` = `ui/ascii.lzp`, stored to `[obj+0]`, texture 0 → `[obj+8]` |
| 0x5583B6 | `6A 08` | push 8 |
| 0x5583BB | `E8 70 A9 01 00` | `FUN_00572d30(8)` = `ui/name_e.lzp`, stored to `[obj+4]` |
| 0x5583CE-0x55841F | | name textures 0-5 (`[[obj+4]+0x10][k]`) copied to `[obj+0xC+4k]`, k = 0..5 |

The file-name table `char*[]` at 0x750C20 has entry 8 = 0x70E100 `"ui/name_e.lzp"`. `FUN_00572d30` → `FUN_00402270`, so a loose `mods\ui\name_e.lzp` replaces it, like the other `ui/*.lzp` overrides. **[high]**

## 3. Layout and cell formula

`name_e.lzp`: one LZP2 stream (609,056 B), which decompresses to a G1T "GT1G0500" of 3,145,852 B.
- Table at 0x34, count 6, platform 0, flags all 1.
- **6 textures, each DXT5 1024x512 with 1 mip.** Header `10 08 9A 00 00 10 01 00`.
- Texture k's header is at G1T offset `0x4C + k*0x80008`, and its pixels start 8 bytes later. So texture 4's pixels are at **0x200074**.

**Cell formula.** `FUN_005581a0` (EAX = name id, ECX = sprite record, arg1 = `[0x75C53C]`):

```
if (id < 0x14C) {             // 332: officer names, 5 columns x 16 rows of 200x32, 80 per texture
    tex = (id / 80) % 6;  row = (id % 80) / 5;  col = (id % 80) % 5;
    u0 = col * 0.1953125 (200/1024), du = 0.1953125;  v0 = row / 16, dv = 1/16
} else {                      // unit-type names, texture 5: 4 columns x 16 rows of 256x32
    tex = 5;  k = id - 0x14C;  col = k & 3;  row = k >> 2;  du = 0.25
}
texture = [arg1 + 0xC + tex*4]
```

There is no rect table in the exe. A scan of the image sections for an encoding of 0/200/400/600/800 found none. **[high]**

**Pixel check of cells** (alpha > 16 counted, decoded with `tools/g1t/g1t_dump.py`):

| id | texture | cell (x, y) | ink pixels |
|---|---|---|---|
| 0 Xiahou Dun | 0 | (0, 0) | 1365 |
| 325 Ma Richan | 4 | (0, 32) | 1404 |
| **326** | 4 | (200, 32) | **0** |
| **327** | 4 | (400, 32) | **0** |
| **328** | 4 | (600, 32) | **0** |
| **329** | 4 | (800, 32) | **0** |
| **330** | 4 | (0, 64) | **0** |
| 331 | 4 | (200, 64) | 0 |
| 332 Peasant Chieftain | 5 | (0, 0) | 2249 |

So 326-330 have no images, and they are the cells the formula already reaches. **Room:** officer ids reach only cells 0-331. Texture 4 holds ids 320-331; 326-331 are blank and the rest of the page is unreachable. Texture 5 holds unit-type names 332+ (see `name_e_05`). Every cell origin is a multiple of 4 (x = 200·col, y = 32·row), so painting re-encodes only the 50x8 DXT5 blocks of each cell. In texture 4, block (bx, by) is at G1T offset `0x200074 + (by*256 + bx)*16`. **[high]**

The names are white glyphs on transparent alpha (DXT5), in a rounded sans face, left-aligned in a 200x32 cell (see the texture 4 row "Zhuo Ying ... Ma Richan").

## 4. Who draws a name image (callers of `FUN_005581a0`)

| Caller | What it is | Name id source |
|---|---|---|
| `FUN_00563320` (from `FUN_00562060` 0x562531) | **Overhead name** above units (the "name + health bar") | unittype dword 0 of the unit |
| `FUN_005574c0` (calls 0x5575B1, 0x55766F, 0x5576E1) | **Target gauge**: two lines | line 1 (y = 75, ×0.75) = obj+0x240 = slot+0x2E4 (squad label); line 2 (y = 107, ×0.875) = obj+0x23C = unittype dword 0 |
| `FUN_005c28a0` 0x5C2D7E | menu screen, ids < 0x29 (playable characters) | not battle |

**Completeness.** Two checks back up the claim that these are the only name-image draws. **[high]**
- `FUN_005581a0` has exactly three callers, from Ghidra plus a `call 0x5581a0` grep of the whole `.text`: 0x5575B1/0x55766F/0x5576E1, 0x5633EA and 0x5C2D7E.
- No other code indexes the name textures at `[0x75C53C]+0xC+4k`. A scan for `[reg + 4*reg + 0xC]` within 250 instructions after any `[0x75C53C]` load hits only 0x558279, inside `FUN_005581a0`.

Other candidates were checked and ruled out:
- The other `/80` (`0xCCCCCCCD`, `shr 6`) at 0x5A658C is a timer modulo.
- The `[0x75C53C]` users at 0x56DECE, 0x56EA8D, 0x56EC9E, 0x56F164 and 0x5705AE draw station sprites (table 0x713208) and font text. They do not draw name cells.

### 4.1 Overhead name: `FUN_00562060`

Loop over the active unit list (`[[0x75C4BC]+0xC]+0xF7F80` → `+0x68` chain). For each unit actor (actor+0x70 = character, char+0x38 = character index):

```
56218b: 8B B4 10 1C 22 03 00   mov esi, [eax+edx+0x3221C]   ; character record +0x1C = unittype id
562192: 8B AC 10 10 22 03 00   mov ebp, [eax+edx+0x32210]   ; character +0x10 = force/slot
562199: 8D 84 10 00 22 03 00   lea eax, [eax+edx+0x32200]
5621a0: E8 EB 1C EC FF         call FUN_00423e90            ; ESI = unittype id -> EAX = &unittype[esi] (0x76AC28 + id*0x48)
5621a5: 8B 18                  mov ebx, [eax]               ; ebx = name id (unittype dword 0)
5621b4: 81 FB 52 01 00 00      cmp ebx, 0x152               ; only ids <= 338 get a name
...
562529: 53                     push ebx                     ; -> FUN_00563320(name id, force colour, alpha)
```

The character records are 0x2C bytes at `[0x75C430] + 0x32200 + idx*0x2C`. +0x1C is the unittype id and +0x10 is the force/slot. (The K-HUDNAME thunk reads `char+0x30`, which belongs to a different structure, in `FUN_00431FC0`.)
- **When the name shows:** for named units (id ≤ 0x152) while the actor value at +0x548/+0x54C is ≤ 180, fading out from 150. That value is probably distance or a visibility timer **[low]**. With the `+0x7A4C` flag set the name is always shown.
- **The bar:** the flag also adds `FUN_00563120`, the health bar. It is filled from character +0x100/+0x104 (health/max ×0.2) and coloured by force from table 0x753F68; it draws no name. **[high]**
- **EAX after the read:** dead after 0x5621A5. The next write is `setbe al`, then `call 0x413CB0`. **[high]**

`FUN_00423e90` ignores EAX. Its input is ESI (`lea eax,[esi+8*esi]; lea eax,[8*eax+0x76AC28]`). ESI is preserved.

### 4.2 Target gauge: `FUN_00556e90`

Two gauge objects exist, at `[0x75C534]` and `[0x75C538]` (players 1 and 2). The target officer is the player's `+0xA8` (< 0x96):

```
556f1a: 8B 76 1C               mov esi, [esi+0x1C]          ; target character +0x1C = unittype id
556f1f: E8 6C CF EC FF         call FUN_00423e90
556f24: 8B 50 0C               mov edx, [eax+0xC]           ; unittype model id
556f27: 89 97 38 02 00 00      mov [edi+0x238], edx
556f2d: E8 5E CF EC FF         call FUN_00423e90
556f32: 8B 00                  mov eax, [eax]               ; name id
556f34: 89 87 3C 02 00 00      mov [edi+0x23C], eax         ; line 2 (the unit's name)
...
556f68: 8B 4D 44               mov ecx, [ebp+0x44]          ; ebp = slot+0x2A0 -> slot+0x2E4
556f6b: 89 8F 40 02 00 00      mov [edi+0x240], ecx         ; line 1 (squad label)
```

After 0x556F34, EAX is overwritten at 0x556F56 before any other use. `FUN_005573a0` (init) sets both ids to 0x18A. **[high]**

### 4.3 slot+0x2E4 is the squad label, not the unit name

`FUN_00524250` (spawn, slot = `[0x75C430] + 0x2A0 + slot*0xF8`) does `local = sec1 dword 0`:
- −1 becomes 0x18A, which then becomes the name id of the leader's unittype.
- Any other value is clamped to ≤ 0x189.
- The result is stored at slot+0x44 = **+0x2E4**.

The 21 distinct stock overrides are all role labels, for example:
- scenario 13 record 27: 382 "Refugee" on a Peasant Chieftain;
- scenarios 45-47: 381 "Roving attack";
- scenario 47: 378 "Base" and 380 "Defense";
- scenario 49: 383 "Horse Gate".

Readers: the target gauge (line 1), message builders (0x542779, 0x54344E, 0x545114, 0x545B65, 0x545ECF), 0x526202, and the copy at 0x4D64DF. None of them is the overhead name. With the current port the label reads 326-330: a blank cell in the gauge now, and the right name once the cells are painted. **[high]**

### 4.4 Text (string-table) name readers, for completeness

Unittype dword 0 is read in 63 places, all after `call 0x423E90` with ESI = unittype id.
- **Most only test `<= 0x14B`** ("named officer"), which is true for both 0 and 326.
- **Text paths** that index the string table `char*[0x18A]` at 0x74F3C8: 0x5EB3EF, 0x5EC8DA and 0x602458 (menus and results), and `FUN_00573220` case 0.
- **Message builders** at 0x542FE1, 0x543045, 0x54340D, 0x5436ED, 0x54448B, 0x5459E7, 0x545AAA (the defeat and arrival messages).
- **Other UI** at 0x600206, 0x6015D9, 0x6036B9.

With the placeholders' name id 0, these say "Xiahou Dun" too. A hook at the two image sites (§5) fixes only the two images.

## 5. PS2 name pack

There is no PS2 counterpart to `name_e`. Checked:
- **TIM2 packs:** every TIM2 pack in entries 16-32 and 1435-1458, and the offset-table packs 0019 (60 pictures of 64x64), 0023 (15 of 104x88) and 0025 (60 of 128x64). No pack has 331 or more cells of name size.
- **The most name-like packs, viewed:**
  - Entry 30 (LZP2; 66 pictures of 200x56 and 5 of 200x80) holds menu art: the playable characters' names, mode names (RAMPAGE, SUDDEN DEATH, ...) and force names ("Han Forces" ... "Liu Yong's Forces"). There are no generals.
  - Entry 1448 (231 pictures of 88x64) holds portraits.
  - 0026 and 1458 hold 29 battle title strips of 296x32; 0028 and 1438 hold 24 title strips of 192x24 and 128x24.
- **Font data:** entry 1450 is a `DICH/DICC/...` glyph dictionary, and the ELF has the full name string table (file 0x278F70).

So the PS2 most likely draws names as text with its font, and there are no PS2 images to copy. The five names have to be painted. **[med]**: absence was checked by picture size and count, not by viewing every picture.

## 6. Invisible officers when unittype dword 0 = 326-330

*(2026-12-21: §9 follows this up. The PS2 field values are all legal, the models are in the battle's preload, and the cause is still not found; §9 has the appearance fields, the looks now built and the log that settles it.)*

Result: **no name-id-indexed data that could hide a model was found.** Details:

- **The earlier test changed more than the name id.** `ps2_units.py` copied the whole PS2 records. Compared with the PC placeholder `(0, 1, 42, 42, 42, 42, 260, 235, 210, 140, 110, 95, 70, 1, 11, 4, 6, -1)`:
  - PS2 328 (PC 326, Hou Xuan) is `(326, 1, 43,43,43,43, 265,225,210,140,130,110,75, 1, 9, 2, 6, -1)`;
  - PS2 330 (PC 328, Cheng Yin) has model 44 and other stats;
  - PS2 331 (PC 329, Yang Qiu) has model 43;
  - only PS2 329 (PC 327, Cheng Yi) and PS2 332 (PC 330, Liang Xing) differ from the placeholder in dword 0 alone.
  So `scenario_port.md`'s "+0xC = 0x2A unchanged" holds for only two of the five. **[high]**
- **Name-id readers:** none of the 63 readers is in the model, actor or render code (0x4E0000-0x51FFFF). The ones in 0x52xxxx-0x53xxxx compare with 0x14B (the same result for 0 and 326) or feed messages. **[high]** for the readers right after the call. Values stored and read later were traced only for slot+0x2E4 (§4.3) and `FUN_0042fdd0` (player substitution: scenario record dword 0 = name id). **[med]**
- **Preload:** `FUN_0042aa90` → `FUN_00427e00` / `FUN_00427bb0` / `FUN_00427d20` key the preload on (unittype id or model +0xC, force byte). The `FUN_0042df20` callbacks were read in the disassembly:
  - 0x427CD0 takes the unittype id at +0x30 (< 0x1D3), skips the unit if the slot's +0x5E bit 3 is set, and passes the slot's +0x50/+0x54;
  - 0x427DE0 tests +0x2C == 0xE.

  No name ids are used anywhere in the preload. **[high]**
- **Tables sized to the name count:** no `common/*.bin` has a record count of 326, 332 or 394. No exe bound 0x146 or 0x145 sits in battle code: the 0x145 compares are the encyclopedia menu 0x5D3E-0x5D8F, and 0x512AEA / 0x4F6E3E are unrelated arithmetic. **[med]**

**Experiment to settle it:** install a `unittype.bin` that keeps the PC placeholder records and changes **only dword 0** of 326-330 to 326-330.
- If the five officers render, the earlier invisibility came from the other PS2 fields (models 43/44, dwords 14-16).
- If they stay invisible, the name id matters, through a path this pass did not find. It would then help to know whether Cheng Yi and Liang Xing (whose records differ only in dword 0) were invisible too.
- Either way, painting cells 326-330 is needed.

## 7. Minimal fix

### 7.1 Paint the five cells (needed for every route)

A tool like `tools/ui/officer_names.py build`:
1. Read `extracted/pc/ui/name_e.lzp` and unwrap the LZP2 with `g1t_dump.unwrap`.
2. Draw "Hou Xuan", "Cheng Yi", "Cheng Yin", "Yang Qiu" and "Liang Xing" with GDI, as in `battle_banners.py`. Use white ink and alpha coverage, left-aligned at x + 3 and baseline-matched to the stock row. Fit the font size so that a stock name ("Ma Richan", cell 325) rendered the same way matches the stock ink box.
3. DXT5-encode only the 50x8 blocks of each cell (`weapon_cards.dxt5_blocks` or `battle_banners.dxt5_region`) and write them at G1T offset `0x200074 + (by*256 + bx)*16`:

   | id | name | block x | block y |
   |---|---|---|---|
   | 326 | Hou Xuan | 50-99 | 8-15 |
   | 327 | Cheng Yi | 100-149 | 8-15 |
   | 328 | Cheng Yin | 150-199 | 8-15 |
   | 329 | Yang Qiu | 200-249 | 8-15 |
   | 330 | Liang Xing | 0-49 | 16-23 |

4. Recompress as **one LZP2 block**, like the stock file (decompressed size 0x30007C in a single block): `lzp2.compress(g1t, block_size=len(g1t))`, the same call as `battle_banners.pack` and `stsel_art`. Write `extracted/port/ui/name_e.lzp` and install it as `DW6 PC\mods\ui\name_e.lzp`.
5. **Texture replacement:** the installed `mods\textures\07895702_dxt5_1024x512.dds` (2048x1024 DXT5, 1 mip) is the upscale of stock texture 4. Copy it, paint the five names at 2x (cells at x = 400·col, y = 64·row, 400x64; DXT5 blocks of the 2x image), and save it as `<crc32 of the new texture 4 level 0>_dxt5_1024x512.dds`. The key format is `%08x_dxt5_1024x512`, with the CRC32 taken over the 524,288 level-0 bytes. Without this step, texture 4 alone falls back to native 1024x512 when `texture_replace=1`, and the other five pages stay upscaled. The texture has one mip, so the mip-skip `aliases.txt` entries do not apply. None of the six keys is in `aliases.txt` now.

### 7.2 Route A: DLL hook at the two image sites (keeps the placeholder records)

Both sites call `FUN_00423e90` with ESI = unittype id, then read `[eax]` as the name id, and EAX is dead after that read. Redirect both calls to one thunk that returns a pointer to a substitute dword:

```
; patch the rel32 of: 0x5621A0 E8 EB 1C EC FF (overhead name) and 0x556F2D E8 5E CF EC FF (target gauge, line 2)
Thunk_NameIdPtr:
    mov  eax, 0x423E90
    call eax                       ; EAX = &unittype[esi] (ESI preserved)
    cmp  esi, 326
    jb   done
    cmp  esi, 330
    ja   done
    lea  eax, [kSelfName + esi*4 - 326*4]   ; static const uint32_t kSelfName[5] = {326,327,328,329,330}
done:
    ret
```

- Flags are not live after either site: 0x5621B4 recomputes them, and 0x556F32-0x556F56 has no flag users.
- Do not patch 0x556F1F, which reads model +0xC from the same record.
- Unittype ids 326-330 are used only by the PS2-port scenarios. No stock scenario (00-49) references them in sec 1 unit pairs or sec 2 dwords 0-1; event arguments were not scanned. The hook needs no battle gate.
- The target gauge's line 1 already gets 326-330 from the sec 1 override, so keep `ps2_to_pc.py` as it is.
- K-HUDNAME (0x432065) can stay; it is harmless. It does not drive either image.

Residual: the text readers in §4.4 still say "Xiahou Dun" (messages, results). If that matters, hook the message-builder reads in the same way, or use route B.

### 7.3 Route B: name id in the unittype record (fixes images and text at once)

Ship a `mods\common\unittype.bin` with **only dword 0** of records 326-330 set to 326-330. Keep every other PC placeholder field: model 42, stats and dwords 14-16. Every reader then sees the right id: both images, all messages, results and the string table (the DLL already fills strings 326-330). No code hook is needed.

The open risk is the invisibility in §6. Run the experiment there first. If the officers render, route B is the complete fix. Then reset the sec 1 override to −1, or keep it: it then equals the default label anyway.

## 8. Addresses

| Item | Address |
|---|---|
| name/font bank object | `[0x75C53C]`, name textures at +0xC..+0x20 |
| loader | `FUN_00558390` (0x5583BB `FUN_00572d30(8)`) |
| name sprite (cell formula) | `FUN_005581a0` |
| overhead names | `FUN_00562060`, `FUN_00563320`; name id read at 0x5621A0/0x5621A5 |
| target gauge fill / draw | `FUN_00556e90` (0x556F2D/0x556F32/0x556F34), `FUN_005574c0` |
| gauge objects | `[0x75C534]`, `[0x75C538]` (+0x238 model id, +0x23C name id, +0x240 squad label) |
| unittype accessor | `FUN_00423e90`: ESI = id, returns `0x76AC28 + id*0x48` |
| character records | `[0x75C430] + 0x32200 + i*0x2C` (+0x10 slot, +0x1C unittype id) |
| officer slot | `[0x75C430] + 0x2A0 + s*0xF8` (+0x2E4 squad label) |
| officer name strings | `char*[0x18A]` at 0x74F3C8 |

## Implemented (2026-12-18)

- **Images:** `tools/ui/officer_names.py build` paints Hou Xuan, Cheng Yi, Cheng Yin, Yang Qiu and Liang Xing into texture 4, cells 326-330.
  - The stock names are plain white, alpha up to ~220, with no halo or outline.
  - The font is Varela Round, fitted so that "Ma Richan" matches its stock ink box: size 29, x scale 1.07.
  - Installed as `mods\ui\name_e.lzp`.
  - Texture 4's CRC changes from 07895702 to 9871ba54, so the 2x upscale is repainted at 400x64 cells and installed as `mods\textures\9871ba54_dxt5_1024x512.dds`.
- **DLL:** ps2content K-HUDID1 (0x5621A0) and K-HUDID2 (0x556F2D) are Route A. For unittype ids 326-330 they return a stand-in record whose dword 0 is the id itself.
  - The sec 1 name override stays: it is the gauge's top line.
  - Text messages and result screens still read dword 0 and say "Xiahou Dun". Route B would fix those too, but it needs the officer-visibility test first.

## 9. Looks: model, colour, and the 2026-12-18 invisibility (2026-12-21)

Static analysis only. The problem: with the placeholder records all five generals are the same man (model 42 in the force's colour).

### 9.1 What decides a generic officer's look

- **Model = unittype +0xC.** The officer models are `action/unit/model/G41_Monarch`, `G42_General1`, `G43_General2`, `G44_General3`, `G45_Strategist1` and `G46_Strategist2` (`.g1m`, archive id 0x3A6 + model). 311 PC unittype records use models 41-46; all six exist on PC, with their motion sets (+0x10) and weapon families (+0x14). **[high]**
- **Colour = the officer slot's +0x50, values 0-5.** Each officer model has six textures `_A` .. `_F`: blue, red, green, yellow, purple, black (viewed). `FUN_004ef840` (ECX = model, EDX = colour) returns the texture id `byte[0x74D710 + model] + colour` for models 41-46; the archive id is 0x3EE + that. **[high]**
  - Soldier models 47 and 51 only have `_A`, `_D`, `_E`, `_F` (colour 0, or id − 2 + colour), so colours 1 and 2 need soldier sets 1 and 2 as well.
- **The slot's colour comes from the scenario.** The spawn `FUN_00524250` (EDI = sec 1 record) reads three more overrides next to the name (§4.3) **[high]**:

  | sec 1 dword | −1 means | Stored at | Meaning |
  |---|---|---|---|
  | 2 | the force's (sec 0 dword 7) | slot +0x58 | force name |
  | 3 | the force's (sec 0 dword 5) | slot +0x54 | soldier set 0-3 |
  | 4 | the force's (sec 0 dword 6) | slot +0x50 | **colour 0-5** |

  In the 50 stock scenarios 157 officer slots carry a colour that differs from their force's. The (colour, soldier set) pairs in use include (3, 0) 93 times, (4, 0) 101 times and (5, 0) 124 times.
- **Tong Gate (scenario 54).** Sec 0: the Allied Forces are colour 3 (yellow) and Cao Cao's are colour 0 (blue), both soldier set 0. Every sec 1 record had dword 4 = −1.
- **Sec 1 pairs are (unit, job).** Dwords 12, 14, ... are unit ids, and the dword after each is the squad's job: `tmparmy.bin` has the same pairs, and `FUN_00427bb0` takes it as the index into `job.bin` (29 records, followers at record +0x10C in memory). No job lists a unit with an officer model.

### 9.2 The preload, and why it does not explain the invisibility

- **The list.** `FUN_00427e00` fills the list at state +0x71E3C (467 entries) with `unit id | colour << 16`. For each of the three forces it adds:
  - every squad of every slot (`FUN_0042df20` list 1 → callback 0x427CD0 → `FUN_00427bb0`): the squad's own unit with the **slot's** colour (+0x50), then its job's followers. Only the player's slot is skipped (+0x5E bit 3, set by `FUN_00428e00`);
  - 18 (unit, job) entries from the table at 0x7670A0 (filled at run time, not read here) and the `tmparmy.bin` records 0, 1, 5, 9-15, in the force's colour. Record 14 is unit 347, which has model 44.
- **The loads.** `FUN_004f02f0` → `FUN_0042aa90` turns the list into unique (model, colour) pairs (at most 84) and calls `FUN_004ef0b0(manager, model, colour)` for each. That loads the model once and the one texture of that colour. The manager holds 41 models (+0x04 / +0x0C) and 108 textures (+0x18 / +0x20); `FUN_004f0a50` drops an entry without a word when the table is full. `FUN_0042aca0` (motion sets, at most 30) and `FUN_0042ae50` (weapon rows, at most 27) read the same list.
- **The bind.** `FUN_004fd8b0` (character index) → `FUN_004fdbb0` (EDI = actor, ECX = model, EDX = colour) stores the manager's model resource at actor +0x04, **or 0 when it is not loaded**, and the texture id at +0x0B. `FUN_004fdc20` does the same for the motion data at +0x15C. The colour is slot +0x50, except for unittype +0x34 = 9, 10 or 11 (soldier kinds). An actor without a model or texture would be an invisible but killable unit.
- **Scenario 54 is nowhere near a limit**: 15 models and 19 (model, colour) pairs from the sec 1 units, at most 21 models in a stock scenario.
- **Every pair the PS2 records need is already there.** Model 44 in yellow comes from unit 273 in Han Sui's own slot (and from `tmparmy` record 14); models 42, 43 and 44 in blue come from Cao Cao's officers. Only model 43 in yellow (Hou Xuan) has no other source among the sec 1 units, and his own slot registers it like any other.
- **Every PS2 field is legal.** Apart from the name id, the three changed PS2 records are stock records: PS2 328 and 331 (Hou Xuan, Yang Qiu) equal PC 45 and 28 others; PS2 330 (Cheng Yin) equals PC 56 and 15 others. Cheng Yi and Liang Xing equal the placeholder. Twins of Cheng Yin's record play in the same battle (unit 273 in Han Sui's slot, units 57, 95, 171, 173 and 175 for Cao Cao); unit 169 there differs from Hou Xuan's and Yang Qiu's only in dword 1.
- **No table runs parallel to unittype.** No `common/*.bin` has 467 records, and no array in the exe's data sections maps units 41-325 to a value per model.

So the preload, the limits and the field values are ruled out, and the cause of the 2026-12-18 result is **not found**. **[high]** for the facts above.

What is left:
- A path keyed on the unit id or the name id 326-330 that only matters with another model. None was found.
- Something else in that session. The names-only file (installed 2026-12-20) has the same records 327 and 330 as the failed file, and the 2026-12-21 test list reports the generals with their own names and no word of invisibility. If that holds, the name id is cleared and only the three records with models 43/44 were ever in doubt. The logs kept in `DW6 PC` do not contain a Tong Gate load, so this is not confirmed. **[med]**

### 9.3 Built: five looks

| Unit | Officer | Side at the start | Model | Colour | How |
|---|---|---|---|---|---|
| 326 | Hou Xuan | ally (slot 32) | G42 General1 | purple (4) | sec 1 dword 4 |
| 327 | Cheng Yi | ally (slot 33) | G42 General1 | black (5) | sec 1 dword 4 |
| 328 | Cheng Yin | ally (slot 31) | **G44 General3** | yellow (force) | unittype record = PS2 = stock twin 56 |
| 329 | Yang Qiu | Cao Cao (slot 34, ambush at ev59) | **G43 General2** | blue (force) | unittype record = PS2 = stock twin 45 |
| 330 | Liang Xing | Cao Cao (slot 35, ambush at ev59) | G42 General1 | yellow (3), like Han Sui | sec 1 dword 4 |

On the PS2 they are General2, General1, General3, General2, General1, all in their force's colour.

- **Colours** (`ps2map.PS2_ONLY_LOOK`, written by `ps2_to_pc.py`): three dwords of `54sn_e.bin` change, at file offsets 0x10D8, 0x1158 and 0x1258. The model stays 42, so the only new thing is the texture, and the preload and the bind read the same slot +0x50. Their squads' soldiers take the colour too, as in the stock slots.
- **Models** (`ps2_units.py looks`): the names-only file plus the PS2 records of Cheng Yin and Yang Qiu. The tool refuses a record unless it equals a stock officer record apart from the name id, and unless another unit of the battle already brings its model in its colour (unit 273 for Cheng Yin; units 44, 70, 135 and 169 for Yang Qiu). So their model, texture, motion set and weapon are loaded whatever their own slots do. Hou Xuan keeps model 42, because nothing else brings model 43 in yellow.
- **This is still two of the three records that were in the failed file.** The checks above cover every load path found, but the old failure is unexplained, so Cheng Yin is the one to look at first: he stands with the Allied generals at the start.
- **Log** (`ps2content.cpp` K-GENBIND, 0x4FDB35, the last call of `FUN_004fd8b0`; log only): for units 326-330 one line per bind, at most 4 per officer:

  `ps2: general bind: unit 328 (Cheng Yin) model 44 (loaded), colour D = texture 103 (loaded), motion set 44 (loaded); manager holds N models, M textures`

  - A `MISSING` names the resource that failed, which is the cause.
  - All `loaded` on an officer who is still invisible moves the cause past the bind, into drawing.
- **Fallback.** If an officer with a new model is invisible, put the names-only `unittype.bin` back (md5 7fb19e05). The colours stay: purple, black and yellow allies; blue and yellow on Cao Cao's side.
- **If both are visible,** Hou Xuan can take the PS2 record too (`PS2_ONLY_LOOK[328] = (True, None)`, and relax the other-unit rule in `ps2_units.py`), which gives the PS2 looks exactly.
