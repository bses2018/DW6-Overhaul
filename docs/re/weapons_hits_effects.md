# Weapons, hit volumes and effects for the six new PS2 movesets

This covers what a playable port of Ma Chao, and then of the other five new PS2 movesets, needs beyond animations (sec2) and action/attack tables (sec0/sec1). Those two are handled elsewhere. The topics here are hit volumes, weapon models, effects and weapon-object animation.

The work is static analysis of `extracted/re/DW6_WIN.exe.decomp.c`, the PC exe (read only, through `tools/re/pe_read.py`), `extracted/pc/` and the PS2 entries. Nothing was tested in game. Confidence is marked **[high]**, **[med]** or **[low]**.

## Tools (`tools/weapon/`, standard library only, run with `python -I`)

| Script | What it does |
|---|---|
| `port_weapon_tables.py [--chars 30,...] [--fx-sub N]` | Writes patched copies of `WeaponData.bin`, `WeaponModelData.bin` and `BulletData.bin`, plus `bullet_remap.csv`, to `extracted/port/weapon/`. The changes are listed in section 6. |
| `g1m_dump.py <file.g1m> [-v]` | Dumps the chunks, the skeleton and the GM1G sections of a PC G1M (version 0400). |
| `ps2_wmodel.py <entry> [--obj out.obj [--tex t.png]]` | Reads a PS2 `PS2 ` weapon model: the skeleton plus the VIF mesh (rigid and skinned layouts). Exports OBJ. |
| `silhouette.py <outdir> <W.g1m \| ps2:entry> ...` | Renders flat silhouettes (blade plane and edge view) of PC or PS2 weapons to PNG, for comparing shapes. |
| `g1m_skinned.py`, `build_kits.py` | Skinned weapons (Zhang He, Ling Tong, Yue Ying): G1M, weapon-object G1A banks, checks, and the loose-file kits in `extracted/port/weapon_kits/`. See `docs/formats/g1m_skinned_weapon.md`. |

Generated reference files in `extracted/port/weapon/`:
- `ps2_obj/*.obj`: the 18 new PS2 weapon models, with `.mtl`.
- `ps2_tex/*.png`: their TIM2 textures.
- The ported tables listed above.

## Summary

| Question | Answer | Conf |
|---|---|---|
| Where does the hit volume come from? | **`WeaponModelData.bin`**, one 32-byte box per **weapon model id**. The sec1 attack record picks which hand's box is used, through a "hit type" byte. Bodies use fixed boxes compiled into the exe. Flexible weapons of hard-coded families use bone chains. Projectiles use `BulletData.bin`. WeaponData bytes 2/3 are **not** involved. | high |
| PS2 data for it | PS2 entry 15 (WeaponModelData) **has new boxes for all 18 new model ids** (63–65, 69–74, 84–86, 93–95, 123–125). The rows map 1:1 to the PC rows, which use the same layout and indexing. PS2 entry 14 gives the matching WeaponData rows. | high |
| Weapon models | The PS2 model is simple float VIF data, so export is easy (done: `ps2_wmodel.py`). A PC G1M 0400 writer is about 4–6 working days for all 18 models; the rigid ones (Cao Pi, Taishi Ci, Ma Chao) come first and take about 2 days. **The PC has only one archive slot per clone character**, so the three PS2 variants can share one mesh only. | high (format), med (estimate) |
| Stand-ins | Ma Chao W057, Cao Pi keeps W069, Taishi Ci W138, Zhang He W024, Ling Tong W141, Yue Ying W159. Copy the stand-in into the character's own W### slot and keep the PS2 boxes (section 4). | med |
| Effects | The new sets reference **PS2-only effects**: bullet effects 294/298/299/300/301 and per-officer packs 302–307. **No PC equivalent exists** (the PC table has 291 effects; PS2 ids ≥ 294 are beyond it). **16 bullet rows** (Yue Ying's bolts, Zhang He's, Taishi Ci's, Ma Chao's) also have to be added to PC `BulletData`. Weapon trails need no asset: they are generated from the same WeaponModelData box. | high (ids), med (meaning) |
| Weapon-object animation | Zhang He (sec3 + sec4, 2 animated bones each hand), Ling Tong (sec3, 3) and Yue Ying (sec3, 4) need a **skinned weapon G1M with a matching skeleton**, plus single-group G1A banks. The PC plays sec3/sec4 generically for any family, so no exe change is needed. PS2 provides both the skeletons (3/4/5 bones) and the animations (`0x51` blobs). | high (mechanism), med (bone mapping) |

## 1. Hit volumes

### 1.1 The hit test in the exe [high]

The chain is:

```
FUN_0051c4e0 (per target)          // also FUN_0051d2e0
  rec = sec1[(actor+0x58) - 0x140]  // current attack record
  for channel c in 0,1:
    if hit window c is open (hitobj+0x14+c) and rec[c==0 ? 0x28 : 0x2B] == 0xFF:   // 0xFF = not a bullet
      FUN_00520370(rec, actor)      // build the volume
      FUN_004e42d0(...)             // reach extension
      sweep the box between the cached previous-frame matrix and the current bone matrix
      FUN_004d8130(...)             // intersection test against the target
```

**`FUN_00520370`** builds the volume:
- `type = rec[0x0C + c*0x0E]`. The attack record has two 14-byte hit channels, at +0x0C and +0x1A.
- `bone = DAT_0074d324[type*2]`, `node = DAT_0074d325[type*2]`.
- `type <= 7`, a weapon hit:
  - The weapon object is `actor+0x264[bone == 42]`. Bone 41 selects weapon object 0 (WeaponData byte 1, the main weapon); bone 42 selects object 1 (byte 0).
  - **The box is `WeaponModelData + weaponobj.model_id * 0x20`** (`FUN_004f9570` is the same accessor). The fallback is `DAT_0074d63c = (-1,-1,-1, 11,2,2)`.
  - Types 2/3 halve the box length (`*0.5` at `+0x54`).
  - Types 0/1 and 6/7 go through `FUN_00520120`, the flexible-weapon families below.
- `type >= 8`, a body hit: a fixed box `DAT_0074d360 + (type-8)*0x20` on a body bone (40/39 hands, 32/31 feet, 16/15, 12/11, 1, …).

**Box layout.** The record is `f32 x0, y0, z0, sx, sy, sz, 0, 0`: an origin plus an extent, in the frame of the attach bone (body G1M bone 42 or 41). X runs along the blade from the grip. The same frame is used by the weapon mesh: PC `W093` has mesh bbox x −45.8…229.4 and box −44 + 274.

**Reach extension (`FUN_004e42d0`).** The length becomes `(sx + extra) * scale`, with `scale = 1.0` and `extra` the sum of:
- +100 if attack flag bit 27 is set;
- +100 if the linked unit at `actor+0x26C` has byte `+10 == 0x40`. This is a linked actor (set mutually with `+0x2F8` by `FUN_004ff8b0`, probably the mount), **not** a weapon object, so it has nothing to do with weapon model id 64 [med];
- +50 × Renbu rank (`actor+0x11D`, 0-3), for Standard weapons (row % 3 == 0), if the flags of the attack record have bit 4 (square) or bit 13 (Musou) and none of the bits in `0x5E00`. `0x2010` and `0x5E00` are masks of these flags (`FUN_004751b0`), **not skills**: every officer with a Standard weapon gets up to +150 in squares and Musou. The same length stretches the trail and the light of the Musou (`new_characters.md` 10).

For weapon hit types, families 2, 15 and 38 return before any of this; their chains are extended in `FUN_004e4110` instead. Families 1, 5 and 16 have their own hit geometry in `FUN_0051c4e0`/`FUN_0051d2e0` (`docs/re/movesets.md`). None of the six is affected.

**Hit-type table** (`DAT_0074d324`; PS2 ELF file offset 0x2746E0 has the same table with PS2 bones 25/24):

| Type | 0,2,4,6 | 1,3,5,7 | 8/9 | 10/11 | 12/13 | 14/15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23–27 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bone | 42 (weapon obj 1) | 41 (weapon obj 0) | 40/39 | 32/31 | 16/15 | 12/11 | 19 | 21 | 1 | 16 | 20 | 22 | 16 | 6, 8, 5, 8, 1 |

**Flexible weapons (`FUN_00520120`, `FUN_00520370`).** These families get bone-chain volumes in the weapon G1M's own skeleton (`hitobj+0x9C = weaponobj+0x34`). The families are keyed by `WeaponData row / 3`:

| Family | Character | Chain |
|---|---|---|
| 1 | Dian Wei | segments 3, 5 … 19 |
| 2 | Sima Yi | joints 4, 20–24 |
| 13 | Zhuge Liang | joints 2–12 |
| 15 | Diao Chan | joints 0, 2–10 |
| 38 | Zhen Ji | joints 0, 2–10 |
| 39 | Xiao Qiao | joint 2 |

**None of 20, 22, 23, 27, 30 or 40 is in the list.** On PC all six new weapons are therefore hit-tested as a rigid box on the hand bone, even Ling Tong's three-section staff [high]. **The PS2 is different for Ling Tong:** its ELF has a family-27 chain (weapon joints 1, 2, 3, one box per section) that the PC lacks. See section 9.2. The DLL adds it back with `[Content] ps2_content=3` and the PS2 `W084` installed (section 9.6, `src/game/ps2hits.cpp`). For the other five, the PS2 also uses the rigid box.

**Projectiles.** When `rec[0x28]` or `rec[0x2B]` is not 0xFF, it is a **bullet id**: a row of `BulletData.bin`, 256 × 0x60. The bullet carries its own shape and speed (+0x40 flags, +0x44/+0x46 u16 size and range). Its effect is at **+0x51: effect id = 0x7C + byte**, spawned only if the byte is below 0xA7 (`FUN_004fc1b0` → `FUN_0057fc30`), with scale `+0x52 * 0.1`.

**WeaponData bytes 2/3 are not part of hit geometry.**
- Byte 2 is a grip class: 01 = one sword, 03 = two weapons, 04 = polearm.
- Byte 3 is a per-variant value. PS2 changes it in all 174 rows (46→40, 32→38), so it is a global balance value and not per weapon.
- No consumer of either byte was found [med].

### 1.2 PS2 vs PC data [high]

- **sec1 hit bytes are compatible.** Across characters 0–16, PC `.bin` and PS2 set B sec1 agree in 3,252 of 3,264 records at +0x0C. The PS2 sets use only hit types that the PC sets use too (0–18, 27).
- **WeaponModelData** (PC 6,176 B = 193 × 32, indexed by model id; PS2 entry 15 has the same size). The only rows that differ are the new weapons, plus row 81 (Zhou Tai, a small z change):

| Model | Character | PC box (x0 y0 z0 / sx sy sz) | PS2 box |
|---|---|---|---|
| 63/64/65 | Zhang He | −40 −2 −9 / 266 4 18 (spear); 64/65 placeholder | −15 −20 0 / 92 40 15; −10 −20 −7 / 92 40 27; −10 −12 −10 / 90 24 24 |
| 69/70/71 | Cao Pi | −16 −2 −4 / 133 4 8 | −36 −5 −5 / 216 10 10; −22 −5 −8 / 203 10 16; −22 −5 −5 / 203 10 10 |
| 72/73/74 | Taishi Ci | −36 −2 −26 / 266 4 52 | −20 −12 −12 / 140 24 24; −40 −16 −16 / 159 32 32; −32 −10 −10 / 151 20 20 |
| 84/85/86 | Ling Tong | −37 −2 −11 / 277 4 39 | −44 −3 −3 / 88 6 6; −43 −6 −6 / 86 12 12; −43 −5 −5 / 86 10 10 |
| 93/94/95 | **Ma Chao** | −44 −3 −5 / 274 6 10 (spear) | **−40 −5 −20 / 239 10 40**; −39 −6 −20 / 238 12 40; −42 −6 −15 / 241 12 30 |
| 123/124/125 | Yue Ying | all 0 (no box: ranged) | −6 2 −3 / 57 2 6; 2 2 −4 / 49 2 8; −3 2 −3 / 54 2 6 |

PC rows 64/65, 70/71 and so on hold the placeholder `−10 0 0 / 210 0 0`. They are unused on PC, because PC clones point all three variants at one id.

- **WeaponData** (PS2 entry 14):

| Character | Rows | PC | PS2 |
|---|---|---|---|
| Zhang He | 60–62 | `ff 3f 04` | `3f 3f 03` / `40 40 03` / `41 41 03`: dual claws |
| Cao Pi | 66–68 | `ff 45 01` | `ff 45/46/47 01` |
| Taishi Ci | 69–71 | `ff 48 04` | `48 48 03` …: dual rods |
| Ling Tong | 81–83 | `ff 54 04` | `ff 54/55/56 04` |
| Ma Chao | 90–92 | `ff 5d 04` | `ff 5d/5e/5f 01`: one-hand sword class |
| Yue Ying | 120–122 | `7b a2 03` (bow + W162 arrow) | `ff 7b/7c/7d 01`: no arrow object |

**What Ma Chao needs:**
- Rows 90–92 → `ff 5d 01 3c`, `ff 5e 01 46`, `ff 5f 01 32` (PC byte 3 kept).
- WeaponModelData rows 93–95 from PS2.

`port_weapon_tables.py` does both. Model ids 93/94/95 all load the same `W093_Bachou0.g1m/.g1t` (section 2.3), but each keeps its own box.

## 2. Weapon models

### 2.1 PS2 `PS2 ` weapon model [high]

Read by `tools/weapon/ps2_wmodel.py`. It parses all 18 new models with zero leftover batches, and every batch's GIF NLOOP equals its vertex count.

```
+0x00 "PS2 ", u32 0x10, u32 mesh_off, u32 0
+0x10 skeleton (same as the officer models, tools/anim/ps2_skel.py): u16 n, u16 n, s32 parent[n],
      s32 extra[n], n x {f32 euler xyz, f32 scale xyz, f32 pos xyz}      (n = 0 for rigid weapons)
mesh_off: u32 ngroups, 0, 0, 0
  group: u32 1, u32 qwc, u32 qwc+1, 0;  then qwc quadwords of VIF code
    batch = VIF UNPACK V4-32 (0x6C, num = 4 + 3*nv) + MSCAL
      qw0-2  GIFtag A+D: CLAMP_1 = 5, TEX2_1 (CLUT load)
      qw3    GIFtag NLOOP = nv | EOP, PRIM 0x7C (tri strip, Gouraud, textured, fog, alpha) or 0x7B (tri list); REGS ST, RGBAQ, XYZF2
      rigid   (MSCAL 0x0A): nv x ST (f32 s, t, i32 -4, 0), then nv x {N (nx, ny, nz, u32 0x8000 = ADC/no kick), P (x, y, z, 1.0)}
      skinned (MSCAL 0x02): per vertex ST (s, t, u32 ADC flag, u32 k) + k x {N (nx, ny, nz, u32 bone*4), P (x, y, z, f32 weight)}, k <= 2
```

- Rigid positions are in model space, in the same units as PC weapons and in the PS2 frame (PC = (x, −y, −z), `g1m_weapon.md` §2). PS2 692 (Cao Cao) and PC `W012_Sousou0` have identical bounding boxes (−16.1…113.1, ±4.1, ±16.4).
- **Skinned positions are not model space.** Each influence stores `w·p` and `w·n` in its bone's rest frame. The bbox column of the table below now gives the bind pose of the three skinned models. The first-influence values it gave before were wrong. The bind poses (`g1m_skinned_weapon.md` §1) are:
  - Zhang He: −41.5…76.9;
  - Ling Tong: −137.7…137.4, an extended staff, not folded;
  - Yue Ying: x −24…51, z ±38, the crossbow along +x.
- The PC meshes are re-modelled: W012 shares 149 of 247 PS2 vertex positions, and **no UVs** match.
- Group 0 is strips and group 1 is lists. Some models have a third small strip group.
- Textures: entries 851–883 are TIM2 8-bit with a 256-colour CSM1 CLUT, 128×64 (Ma Chao, Cao Pi, Yue Ying) or 128×32. `tools/ps2/tim2png.py` converts them; texture = model entry + 114.

| Character | Entries | Bones | Batches | Verts | Mesh bbox (x / y / z) |
|---|---|---|---|---|---|
| Zhang He | 737–739 | 3 (skinned) | 32 | 562 | bind pose −41.5…76.9 / ±17.6 / −13.5…5.8: hand claws (idle pose: x −31…87) |
| Cao Pi | 741–743 | 0 | 29 | 540 | −31.7…179.9: long sword with cross guard |
| Taishi Ci | 744–746 | 0 | 38 | 467 | −38…118.6, ±10: segmented rod |
| Ling Tong | 750–752 | 4 (skinned) | 36 | 602 | bind pose −137.7…137.4, ±3.4: three 88-unit sections at −95/0/+95, extended (idle pose: folded, x −83…22) |
| Ma Chao | 755–757 | 0 | 29 | 618 | **−39.7…198.8, ±5.9, ±36.3: broad great sword** |
| Yue Ying | 767–769 | 5 (skinned) | 36 | 600 | bind pose x −24…51, z ±38: crossbow along +x, bow arms along ±z |

### 2.2 PC weapon G1M (`_M1G` 0023; GM1G 0400 "DX9") [high]

Decoded by `tools/weapon/g1m_dump.py`.
- **Required chunks:** `FM1G` 0200 (140 B), `SM1G` 1300, `MM1G` 0200, `GM1G` 0400.
- **Optional:** `LLOC` 2100 + `ONUN` 3200, cloth/tassel physics, in 31 of the 105 models.

| Chunk / section | Content |
|---|---|
| FM1G | 32 × u32 summary counts: joints, matrices, vbufs, layouts, palettes, ibufs, submeshes, … Copy it from a template with the same structure and patch the counts. |
| SM1G | Skeleton, as in `docs/formats/g1a.md`. Rigid weapons have 1 joint (root at the grip). |
| MM1G | u32 n, n × 4×4 inverse-bind matrices, one per palette joint (n = 1 for rigid). |
| GM1G header | `"DX9\0"`, u32 0, f32 bbox min/max[3], u32 nsec |
| **0x10001** | per-submesh lighting block: `u32 0x100, f32 diffuse/ambient ×7, u32 0x111, f32 spec[3], f32 power (20/40/100), f32[3], u16 0xFFFF` |
| **0x10002** materials | `{u32 0, u32 ntex, u32 1, u32 0} + ntex × {u16 g1t_index, layer, type (1 = diffuse), sub 4, tile 4, 4}`. All weapons use 1 material with g1t texture 0. |
| 0x10003 | shader params: count = 1, empty |
| **0x10004** vertex buffers | `{u32 0, u32 stride, u32 count, data}` |
| **0x10005** layouts | `u32 nref, ref[], u32 nattr, {u16 buf, u16 off, u16 type, u8 semantic, u8 layer}`. See the formats below. |
| 0x10006 joint palettes | `u32 k, {u32 slot, u32 ?, u32 joint}[k]` |
| **0x10007** index buffers | `u32 count, u32 16, u16[]` (triangle **strips** with degenerate joins) |
| **0x10008** submeshes | 14 × u32: `flags (0x35/0x37/0x3D/0x3F), vbuf, palette, idx, skinned?, sparam, mat, ibuf, 1, prim 4 = strip, vstart, vcount, istart, icount` |
| 0x10009 mesh groups | two named groups, `"STD"` and `"SHADOW"`, each listing the submesh ids |

The section ids are one higher than in the later G1M versions documented elsewhere (Project G1M / fmt_g1m).

**Vertex formats in use (all weapons):**

| Use | Stride | Layout |
|---|---|---|
| rigid | 36 B | `f32x3 POSITION, f32x3 NORMAL, u8x4n COLOR, f32x2 TEXCOORD` |
| rigid-skinned | 40 B | adds `u8x4 BLENDINDICES` (palette slot) after the position |
| two-bone skinned | 44 B | adds `f32x1 BLENDWEIGHT` before the indices |

These match the PS2 vertex data one to one (position, normal, ST, and up to 2 bone/weight pairs). No tangents are needed. The shader is chosen by the engine, not named in the file.

**PC textures.** One `GT1G0500` per weapon, one 256×256 DXT5 texture with mips (87,420 B; generic weapons 256×128). The game's G1T reader also accepts format 0x01 (RGBA8), which the UI files use, so a converter can skip writing a DXT encoder [med: weapons with RGBA8 are untested].

### 2.3 Archive slots: one model per clone character [high]

- **Model id → archive** (`FUN_004ef2c0` → `FUN_004ef760`): ids below 0x36 map directly (`0x51C + id`). Otherwise the archive id is `(id − 0x36) / 3 + 0x552` (and textures `(id − 0x36)/3 + 0x5BB`, `FUN_004ef7d0`).
- So ids 93, 94 and 95 all load **`W093_Bachou0.g1m/.g1t`** (archive 1375/1480). The same holds for 63–65 → W063, 69–71 → W069, 72–74 → W072, 84–86 → W084 and 123–125 → W123.
- The PC archive has no entries W064, W094 and so on.
- **The three PS2 variants can only show as one mesh** unless `FUN_004ef760` is patched and new archive entries are added. Their WeaponModelData boxes still differ per id.
- These six model slots are used only by their own family, so replacing the files affects only that character.

### 2.4 Converter plan and estimate [med]

1. **Reader:** done (`ps2_wmodel.py`). Strips with the ADC flag become strips with degenerate joins; lists become strips of separate triangles (prim 4). Whether the PC renders prim 3 lists is unknown.
2. **G1M writer (rigid):**
   - Write FM1G/SM1G (1 joint)/MM1G (identity) and GM1G with one 36-B buffer, one strip index buffer, 1–3 submeshes (flags 0x3F), the `STD`/`SHADOW` groups, and a 0x10001 block copied from `W093`.
   - Validate by re-parsing with `g1m_dump.py` and checking it against a stock file field by field.
   - About 1.5 days for Ma Chao, Cao Pi and Taishi Ci (9 models; only 3 ship, see 2.3).
3. **G1T writer:** TIM2 → RGBA, upscale ×2 → G1T 0500 with format 0x01 (or a small DXT5 encoder), with mips. About 0.5 day.
4. **Skinned weapons:** SM1G from the PS2 skeleton (Euler → quaternion, as in `ps2_skel.py`), MM1G inverse binds, palettes, and the 44-B layout. About 1.5 days for Zhang He, Ling Tong and Yue Ying.
5. **Weapon-object G1A** (section 5): about 1 day, reusing the body-animation writer (`tools/anim/g1a.py`) with one group.

**Total about 4–6 working days**, plus in-game checks, which have to be done by the user. Ma Chao alone (rigid model plus texture) is about 2 days.

## 3. Effects

### 3.1 Effect ids [high for the arithmetic, med for coverage]

- **PC table.** `effect/effg1e.bin` holds 291 `G1FX` ("XF1G6100") records (`effg1eidx.bin`: u32 count, u32 0, {off, size}[291]). `DAT_0075c594+0xE24` holds 0x123 = 291 slots.
- **PS2 pool.** The pool at entry 1175 holds 314 `KSEF0137` records, with the same header layout as G1FX (size, count 1, 0x14, matrix…).
- **Subsets.** The LINK subsets are:
  - **1177–1217 = one per officer k** (0–40);
  - 1218–1258 = a second copy per officer (near identical);
  - 1259–1282 = 24 other units;
  - **1283–1345 = one per scenario** (63; 100–125 ids each).
- **The PS2 effect id is the pool index.** PS2 BulletData effect byte = PC + 3 in **146 of 153** bullet rows that are otherwise identical (the other 7 are −4 merges).
- **Loading.** 294, 298 and 299 are in all 63 scenario sets. **300 and 301 are in only 6 scenario sets and in neither Taishi Ci's (1200) nor Ma Chao's (1207) officer set.** Bullets 75–77 (effects 300/301) are therefore probably invisible in most PS2 stages too, or they belong to a conditional PS2 feature. These bullets are also **not specific to the new six**: PS2 adds 75/76 to officers 6, 8, 12, 16, 18, 24, 25 and 33 as well, mostly in slot 0x167. Treat 300/301 as low priority [low].
- **PS2 ids ≥ 294 have no PC counterpart** (PC max 290 + 3 = 293). They are 20 records, 294–313.

### 3.2 What the six reference that the PC lacks

| Kind | PS2 id | Used by |
|---|---|---|
| Bullet effect | **294** | Yue Ying's bolts: bullet rows 12, 42, 48, 49, 58, 70, 90, 134, 216. Among all 41 PS2 officers only set 40 references these rows. |
| Bullet effect | **298** | Ma Chao bullet 82 (only set 30) |
| Bullet effect | **299** | Zhang He bullets 179/180 (only set 20) |
| Bullet effect | **300, 301** | bullets 75–77: Taishi Ci, Ma Chao and 8 older officers (see 3.1) |
| Per-officer pack | **302–305** | Yue Ying (officer set 1217). Also used by some other bullets (rows 139, 168, 170, 225, 228), so they are not exclusive. |
| Per-officer pack | **306** | Ma Chao (1207) only |
| Per-officer pack | **307** | Zhang He (1197) only |
| Per-officer pack | 308, 309 | Ma Chao, Taishi Ci, Yue Ying, and also officers 6, 8, 12, 16, 18, 24, 25, 33 |

Their per-officer sets reference these effects:

| Officer set | Ids |
|---|---|
| Ma Chao (1207) | 230, 245, 253, 258, 260, 306, 308, 309 |
| Zhang He (1197) | 199, 233, 234, 291, 307 |
| Ling Tong (1204) | 203, 204, 222, 230, 233, 291 |
| Cao Pi (1199) | 222, 225, 233, 245, 261 |
| Taishi Ci (1200) | 203, 204, 232, 308, 309 |
| Yue Ying (1217) | 197, 201, 204, 219, 225, 302–305, 309 |

Ids ≤ 293 map to PC id − 3, except where PS2 merged ids.

**What triggers the per-officer packs was not traced [low].**
- sec0 cues (`FUN_00574be0`) turned out to be **sound** ids (`DAT_00712440[id]` → SE), with 0x23/0x24 as terrain footsteps.
- sec1 +0x2F events (`FUN_005762a0`) are voice and shout chances.

**Trails.** Weapon swing trails (`Effect::CLocusEffectManager`, `FUN_0058b340` → `FUN_0058b520`) are built from **the same WeaponModelData box** (x0 and sx), with special-case builders for families 1, 2, 13, 15/38 and 16. Ling Tong's and the others' trails therefore need **no new asset**, only the PS2 box rows. Ling Tong gets a straight trail along his one-section box [med].

**Content mapping KSEF → G1FX was not achieved.** Size and structure alignment is noisy: the PC records are larger and re-authored. Porting the 20 new effects means writing a KSEF → G1FX converter (a separate project), or substituting existing PC effects.

### 3.3 Bullets the new sets need (`BulletData`) [high]

These rows come from the bullet ids in the six PS2 sec1 tables (sets B and A), compared with PC:

| Character | New bullet rows | Rows identical to PC (use as is) |
|---|---|---|
| Zhang He | 179, 180, 181 | 35, 47, 188, 201 |
| Taishi Ci | 75, 76, 77 | 35, 51, 71, 72, 74 |
| Ma Chao | 75, 76, 82 | 35, 83, 129, 142, 145, 148 |
| Ling Tong | 63 (only +0x46 differs: 50 → 90) | 35, 71, 78, 145, 201 |
| Yue Ying | 12, 42, 48, 49, 58, 70, 90, 134, 216: bolts, type 0x00/0x02/0x20/0x22, 30×30, effect 294 | 35, 43, 71, 117, 118, 160 |
| Cao Pi | none | all |

- All new rows except 49 and 63 are **unreferenced on PC**, so they keep their ids.
- 49 and 63 are moved to free PC rows (7 and 8 by default). The other agents' sec1 port must then remap them (`bullet_remap.csv`).
- **The collisions are real.** PS2 row 49 differs from PC row 49 in 25 bytes (shape, size 30/30 against 12/170, flags, effect): a different bullet. PS2 row 63 differs only in +0x46 (50 → 90) and the effect byte.
- Effect bytes ≥ 0xAA become 0xFF (no effect, but the bullet still flies and hits) unless `--fx-sub` is given. **Yue Ying's bolts would be invisible on PC** until effect 294 is ported or substituted. On both platforms Sun Shang Xiang's arrows (rows 13–31) have effect 0xFF and the +0x40 flag 0x80/0xA0, and they are drawn as an arrow model. Yue Ying's bolts have flag 0x00/0x02/0x20/0x22 and are drawn only by effect 294. The cheapest substitute is to OR 0x80 into +0x40 so that the arrow model draws, which is untested, or to use `--fx-sub` with a PC projectile effect.
- **Risk:** a row unreferenced by any motion `sec1` could still be referenced elsewhere (siege, gimmick or exe constants). Only two dynamic `FUN_004fb400` call sites were found [med].

## 4. Stand-in PC models (until the converter exists)

**How to apply.** Keep the PS2 WeaponData and WeaponModelData rows (`port_weapon_tables.py`), so reach is correct. Then **copy the stand-in's `.g1m` and `.g1t` over the character's own slot** as loose files:
- `mods\action\weapon\model\W093_Bachou0.g1m` and `.g1t` for Ma Chao;
- W063, W069, W072, W084 and W123 for the others.

Only that family uses those slots. The choices below come from silhouettes (`silhouette.py`) compared with the PS2 meshes:

| Character | Stand-in | Why |
|---|---|---|
| **Ma Chao** | **W057_Kakouen0** (Xiahou Yuan) | Broad, heavy single-edged blade (box −21…135, 55 wide). The closest to the PS2 great sword (−40…199, 72 wide). Alternatives: W096_Kouchuu0, W090_Sonken20. |
| Cao Pi | keep **W069_Souhi0** | Already a one-hand sword (133 long against PS2's 210); also W012_Sousou0 or W126_GeneralSword0. |
| Taishi Ci | **W138_GeneralHeavy0** in both hands | Straight rod with a heavy end, about 200 long (PS2 rods about 157). W078_Kougai0 is also a fit. |
| Zhang He | **W024_Kannei0** in both hands | Short curved blade, about 115 long (PS2 claws 90). |
| Ling Tong | **W141_GeneralStaff0** or W114_Choukaku0 | A rigid staff of about 220 stands in for the extended three-section staff. Keep the PS2 box rows or W084's long box; see the caution below. |
| Yue Ying | **W159_SoldierBowgun0** | Crossbow with the same +z forward axis as the PS2 weapon; 5 joints. |

**Pointer-only alternative.** Set WeaponData byte 1 (and byte 0 for the dual characters) to the stand-in's model id, for example Ma Chao rows 90–92 = `ff 39 01 xx` for W057. This needs no file copy, but reach then uses the stand-in's box, and all three variants share it.

**Cautions:**
- While a stand-in is in place, the ported sec3/sec4 weapon animations (section 5) will not match its skeleton. G1A bone ids at or above the stand-in's index count are ignored, so leave sec0 +0x14/+0x18 at 0x1FF until the converted model exists.
- Ling Tong's PS2 box (±44) only covers the held section. With a rigid long stand-in, use W084's old box or the stand-in's own box (pointer-only) if extended swings miss.

## 5. Weapon-object animation (sec3/sec4)

### 5.1 How the PC plays it [high]

`FUN_004e2330(slot)`:
- **Weapon object 0** (actor+0x264, WeaponData byte 1) plays the sec0 `+0x14` slot from **bank A (sec3)**.
- **Object 1** (actor+0x268, byte 0) plays `+0x18` from **bank B (sec4)**.

This is generic for every family. Families 2, 15 and 38 only override the slot in one state. PC Yue Ying's bow is object 1 (`7b a2`), so her current banks are in sec4. On PS2 the weapon is object 0 (`ff 7b`), and her PS2 banks are in **sec3**. This is consistent.

Hit and trail chains on the weapon's own bones exist only for the families in 1.1; for the six, the bones animate visually only.

### 5.2 What the PS2 provides and the PC needs

| Character | PS2 banks (set B / set A, 6-section 270+k and 312+k) | Animation tracks | Weapon skeleton (PS2) | PC needs |
|---|---|---|---|---|
| Zhang He | sec3 **and** sec4, 154 / 142 slots each | 12 = anim bones 0–1 × 6 channels | 3 bones: root, 1 at −37.8, 2 at −10.2 (claw blades) | W063 skinned G1M, 3 joints; both hands use the same model; G1A banks in sec3 and sec4 |
| Ling Tong | sec3, 143 / 131 slots | 18 = bones 0–2 | 4 bones: root, sections at −95 / 0 / +95 | W084 skinned G1M, 4 joints; sec3 bank |
| Yue Ying | sec3, 29 / 24 slots | 24 = bones 0–3 | 5 bones: root, 1 rotated −90° y, 2/3 at ±1.7 (arms), 4 at z −42 | W123 skinned G1M, 5 joints; sec3 bank; remove her PC sec4 bow bank |
| Cao Pi, Taishi Ci, Ma Chao | none | – | rigid | nothing |

**Bone mapping: now confirmed [high]; built.**
- Yue Ying's constant channels equal the rest values of model bones 1–4 exactly under k + 1.
- The converted G1Ms and banks reproduce the PS2 skinning to within 0.24 units on every slot (`g1m_skinned_weapon.md` §3–4).
- The original reasoning follows. In every case the animation bone count is the model bone count minus one. That suggests **anim bone k → model bone k + 1**: the root is not animated, and the ELF has a "bone + 1" evaluator mode (`docs/formats/ps2_anim.md`, open question). If the converted G1M keeps the PS2 bone order with the root as joint 0, the G1A bone ids are k + 1.

**Format.**
- The PS2 blobs are `0x51` tracks (Euler + translation), decoded by `tools/anim/ps2_anim.py`.
- The PC banks are G1A with **one group** (`docs/formats/g1a.md`: weapon-object animations have group count 1).
- Translation tracks are present, because the claw, section and arm bones slide.

## 6. Checklist for a playable Ma Chao (beyond sec0/sec1/sec2)

1. `WeaponData.bin` rows 90–92 and `WeaponModelData.bin` rows 93–95, from `extracted/port/weapon/` (for Ma Chao alone run `port_weapon_tables.py --chars 30 --out <other dir>`, because without `--out` it overwrites the all-six outputs).
2. `BulletData.bin` rows 75, 76 and 82 (new; effect → 0xFF). Rows 35, 83, 129, 142, 145 and 148 are already on PC.
3. Model: the stand-in `W057_Kakouen0.g1m/.g1t` copied to `W093_Bachou0.*`, later the converted PS2 755.
4. Effects: PS2 306/308/309 (per-officer) and 298/300/301 (bullets) are missing. Without them Ma Chao's special and Musou visuals are reduced or absent, but the hits still work.
5. No weapon-object animation and no exe change are needed. The family-30 hard-coding is nil (`docs/re/movesets.md`).

For **Yue Ying** also see `docs/re/movesets.md` on the set-40 checks at 0x51F9F4 and 0x51E2AC. Both were read:
- `FUN_0051f9e0` sets the number and spread of shots (3–6 directions) for normals 0x140–0x14D and slots 0x160/0x162/0x185–0x190.
- `FUN_0051e240` adds a second shot for variant 2 at combo level 3.

Neither reads the weapon objects (`actor+0x264/0x268`), so removing her object 1 (`7b a2` → `ff 7b`) does not crash there. Other readers of `+0x268` were not audited [med]. Her PS2 normals fire bullets, so **keeping** both checks (multi-shot) is probably right. Whether the PS2 ELF has the same spread code was not checked.

**Loose-file path.** `mods\action\weapon\model\` mirrors `extracted/pc/action/weapon/model/`, which holds `W093_Bachou0.*` and `W057_Kakouen0.*`. Loose `.g1m`/`.g1t` replacement relies on `loose_files.cpp` (`docs/re/movesets.md`), which so far is documented only for `.bin` files.

## 7. Where trails, element glows and hit sparks attach, and the weapon stats

### 7.1 Effects attach to the weapon object's root frame plus the WeaponModelData box, not to mesh data [high]

**Swing trail and its glow layers: `FUN_0058b520`** (the default branch of `FUN_0058b340`, used by all six families).
- The attach frame is `*(weaponobj + 0x34) + 0x30`: the model instance frame. It coincides with joint 0 because the root is identity in every stock weapon and in the converted ones, so it is the hand frame. That this is the instance frame is an inference from the offset [med].
- Positions are `(x, 0, 0)` along that frame's X, computed from the box `x0`/`sx` (`WeaponModelData[*(weaponobj + 10)]`, fallback `DAT_0074d63c`) and the reach extension `FUN_004e42d0`. Hit types 2/3 use half length; family 5 is special-cased.
- `FUN_0058cce0` picks the glow variant that `FUN_0058cd70` spawns on the same frame:
  - 3 when attack flag bit 13 is set;
  - 2 when `FUN_00475270()` holds;
  - otherwise 1 at combo level 3 (`actor+0x11D`), else 0.
- A second layer is keyed by `vtable+200` (< 3 → effect 4/5/6).
- These are the colour/element glows seen on charged and Musou swings. They read no G1M joint, bone name, mesh or material.

**Hit sparks and bullet origins: `FUN_0051fc20`** (called from `FUN_0051e240`, the bullet spawner).
- For weapon hit types it takes the box centre `(x0 + sx·k, y0 + sy/2, z0 + sz/2)` in the hand bone (41/42) frame. k is 0.5 for types 0/1 and 0.25 (`DAT_00724d90`) for 2/3.
- It uses the weapon G1M's own joints (`weaponobj + 0x34`) only for families 1, 2, 13, 15 and 38 (`FUN_0051fdd0`). None of the six is one of them.
- Yue Ying's bolts therefore leave from her box (x −6…51), which is the converted crossbow's bolt line (tip at x 51.3).

**What the converted models must carry: nothing beyond what they have.**
- Joint 0 is the grip at identity.
- The PS2 box rows are ported (§1.2).
- The trail and glow follow that frame, not the animated sections. On Ling Tong they run along his box (x −44…44 in the hand frame), whatever the sections do [med]. Whether the PS2 trail does the same was not checked.
- `weapon_ui.md` §4.2 already established that DW6 has no per-weapon elements: fire, ice and lightning are properties of attacks and skills. Their bullet and effect ids come with the moveset port; the PS2-only ids 294–309 are §3.

### 7.2 Weapon stats per row [high]

`WeaponData.bin` rows are 16 bytes.
- **Bytes 4–15 are zero in every row on both platforms.** Over all 174 rows the only differences are in bytes 0–3: 9 / 13 / 15 / 108 rows.
- Bytes 0–2 are the model ids and grip class, ported by `port_weapon_tables.py`.
- Byte 3 is 60/70/50 on PC and 60/64/56 on PS2 for every officer. It is a global value with no consumer found (`weapon_ui.md` §3).
- Attack power comes from the exe table at 0x716f78, which is identical on both platforms.
- **So there are no per-weapon stats to port** beyond the rows already written.

## Open questions

- Consumers of WeaponData bytes 2 and 3.
- What triggers the per-officer effect packs (302–307) on PS2, and an equivalent PC path.
- KSEF → G1FX record mapping and format conversion.
- ~~Whether the PS2 ELF special-cases families 20, 27 or 40 in its hit code.~~ Answered in section 9.2: only 27 is special-cased. The trail code was not checked.
- Whether the PC renders G1M prim 3 (lists) and G1T format 0x01 for weapons.

## 8. The missing PS2 effects (294, 298–307): how the PC loads effects, and PC substitutes

Added 2026-12-13 for the install kits (`tools/moveset/build_kits.py`, `extracted/port/kits/`). This is static work only; none of it has been seen in game. Scratch analysis was done with throw-away scripts. The facts below can be re-derived from `ps2fmt.load(1175/1176/1350/919)` and `extracted/pc/effect/`.

**Verdict.**
- The PS2 records cannot be converted with the tools we have.
- Even after conversion, the PC could only show them by reusing PC effect slots that are never loaded today (8.5, route 2), or after a DLL patch (route 3).
- The kits therefore **map** each missing bullet effect to a loaded PC effect, as listed in 8.4.

### 8.1 How the PC loads and spawns effects [high]

**Files.** Each file is a loose-file override target:

| Archive id | File | Content |
|---|---|---|
| 26 / 27 | `effect/effg1eidx.bin` / `effg1e.bin` | 291 `G1FX` ("XF1G6100") records. The index is `u32 count, u32 0, {u32 off, u32 size}[count]`. |
| 24 / 25 | `effect/efffixidx.bin` / `efffix.bin` | Index: 3 sections. `efffix.bin` holds them: 0x000 (64 pairs, unknown), **0x200 = 291 × `{u32 instance_count, u32 class}`**, and 0xB20 (23 RGBA colours). |
| 22 / 23 | `effect/effg1tidx.bin` / `effg1t.bin` | The effect texture bank. |

**Loading** (`FUN_005832b0`, `FUN_00583620`):
- `FUN_005832b0` loads `efffix` and sets the effect manager's `+0xE20/+0xE24/+0xE28` to its three sections.
- `FUN_00583620` loads `effg1e`. It **requires the index count to be exactly 0x123**.
- For every id < 0x123 whose `instance_count` is non-zero, it parses the record and creates `instance_count` `Effect::CNormalEffectObject`s. The pointer array goes at manager `+0x500 + id*4`.
- **Effects with count 0 are never loaded.** That is 57 ids, among them 1–13, 141–152, 201, 230–233 and 270–275.
- Everything else is loaded once for every battle. The PS2's per-officer and per-scenario subsets have no PC counterpart.

**Spawning.**
- Every spawner bounds-checks `id < 0x123` and `instance < count`: `FUN_00573bf0`, `FUN_0057fc30`, `FUN_00580040`, and about 30 sites that read `+0xE24`.
- The count is therefore the maximum number of simultaneous copies of that effect. An instance that cannot be allocated is silently not drawn.

**Bullet effects** (`FUN_004fc1b0`):
- The effect id is `0x7C + BulletData[+0x51]`, spawned only when the byte is below 0xA7, with scale `+0x52 × 0.1`.
- Bullet flag bit 18 (`+0x40 & 0x40000`) selects `FUN_0057fc30`, an effect attached to the bullet (bolts, orbs).
- Without bit 18, it uses `FUN_00580040`, a one-shot at the bullet's position (waves).
- **A bullet can therefore only show PC effects 124–290**, and only if that effect's count is non-zero.

**Ids beyond 290 need a DLL change** [high]:
- the `== 0x123` index check in `FUN_00583620`;
- every `< 0x123` bound;
- the fixed `0x123 × 4` pointer array at manager `+0x500`, which `FUN_00583620` clears with `memset(…, 0x48C)`;
- the 0xA7 bullet limit.

The manager object would have to be enlarged or the array moved. This is a large patch and is only **proposed** here (8.5).

### 8.2 What the PS2 effects are [high for the data, med for the reading]

**Pools.**
- The PS2 effect "id" is the index into the KSEF pool, entry 1175.
- **81 of its 314 records are one identical 1,980-byte placeholder.**
- Entry 1176 is a second pool that holds real versions of most of those ids, and of others.
- The LINK subsets copy their records from one pool or the other:
  - the per-officer sets 1177–1217 take pool 1175 (A);
  - the second officer copies 1218–1258, and many scenario records (in the three sets sampled), take pool 1176 (B).
- So "the" record for an id is whichever copy is not the placeholder.

**`efffix` on PS2** (entry 1350) has the same layout with 314 entries. Its counts are all 1, because the PS2 loads per subset. Its class word puts 289–300 in class 9 (projectile-like) and 306 in class 5.

**KSEF vs G1FX.**
- They share the container: magic, size, emitter count, emitter offsets, and the first 0xB0 bytes are laid out identically.
- **The PC re-authored every effect.** PC records are 1.5–3× larger.
- An ordered float-sequence match between PS2 id i and PC id i−3 averages 0.13, the same as random pairs (0.15). This holds even for the 67 (PS2 id, PC id) pairs proven by otherwise identical bullet rows.
- So no content match across platforms is possible, and a converter would have to understand both formats. **The id correspondence is proven only by usage:**
  - 67 bullet anchors give PS2 id = PC id + 3 for PS2 157–292;
  - two are −4 merges (PS2 202 and 237).
- Within the PS2 pool, though, records can be compared directly, and that is what the mapping below uses.

| PS2 id | Record | Who uses it on PS2 | Nearest PS2 record with a PC counterpart |
|---|---|---|---|
| 294 | 5,788 B (A; B 4,588 B), class 9 | Yue Ying's bolts. Bullet rows 12, 42, 48, 49 (PC 54), 58, 70, 90, 134 and 216: 30×30, bit 18 (attached), scale 0.2. | **PS2 290** (ratio 0.87): the same record plus two extra blocks, with sizes 150/300 against 120/200. PS2 289/290 are the gimmick projectiles of bullet rows 248–252 (exe-spawned ids 0xF8–0xFC), so it is a bolt or arrow effect. |
| 295–297 | 295/296 placeholders; 297 = 3,836 B | Bolt-shaped rows 114–121 and 202–204: elemental bolt variants that no PS2 motion set references | 297 ≈ PS2 225 (0.98) |
| 298 | 3,836 B | Ma Chao, bullet 82 | **PS2 225** (pool B, 0.98) = PC 222 (bullet rows 199–201) |
| 299 | 7,320 B (A) | Zhang He, bullets 179/180: 260×350 and 320×450 one-shot areas | **Direct:** PS2 179/180 are byte-identical to PC bullets 76/77 except the effect byte. PS2 moved those area bullets from 76/77 to 179/180, reused 75–77 for the thin waves, and gave them the new effect. PC 76/77 use **PC effect 210**. Content siblings: PS2 204 (0.83) = PC 201 (count 0, never loaded), and PS2 189 (0.80) = PC 186. |
| 300 | 9,592 B (A) / 6,216 B (B; the copy the scenario sets load) | Bullet 75 (thin wave, 14×180); Taishi Ci, Ma Chao and officers 6/8/12/16/18/24/25/33 | **Direct:** where PC kept these officers' attacks, PC uses bullet 49/209 (the PS2→PC 0x4B → 0x31/0xD1 rule, moveset_tables.md §2). PC 209 differs from PS2 75 only in +0x0E/+0x31/+0x44/+0x46/+0x51/+0x52, and both 49 and 209 use **PC effect 190**. |
| 301 | 7,976 / 6,344 B | Bullets 76/77 (Taishi Ci, Ma Chao and others) | **Direct:** PS2 76 = PC bullet 50 except +0x0E/+0x44/+0x46/+0x47/+0x51, and PC 50 uses **PC effect 191** |
| 302–305 | 2,012 B each, **identical except one RGBA word at +0x60C**: 75 80 59 80 / 80 40 20 80 / 34 5A 80 80 / 80 80 40 80 (green, orange, blue, yellow) | Yue Ying's officer set (1217); also bullets 139 (302), 168/170/171/228 (303), 225 (305), 229 (304) | A four-colour (element?) glow. **PS2 bullets 170/171 equal PC 170/171 except the effect (PS2 303 vs PC 253) and the scale**, so PC 253 is the PC effect for the same bullet. Likewise PS2 225 vs PC 225 (PC 254). |
| 306 | 5,080 B, class 5 | Ma Chao's officer set only | No close record: best are 173 and 129 at 0.54. Class 5 is shared only with PS2 143, 145 and 279. |
| 307 | 15,432 B | Zhang He's officer set only | PS2 214/215/220/234 at 0.94; PS2 214 = PC 211 (sword-wave bullets 78/79) |
| 308 / 309 (not missing, but new in the sets) | | Ma Chao, Taishi Ci, Yue Ying and others | 308 ≈ PS2 203 (0.99) = PC 200; 309 ≈ PS2 204 (0.99) = PC 201, which has count 0 |

**What triggers the per-officer packs (302–307) is still unknown** [med for these negative results]:
- **No motion-table field.** For every byte and u16 offset of sec0 and sec1, and every constant from −400 to +400, the values used by officer k were compared against officer k's pack. The best fit was 44 % of values landing in the pack, none of them officer-specific.
- **Not bullets.** The packs are mostly not the officer's bullet effects.
- **Not sec0 cues.** Cue 0xF5 is Zhang He-only and 0xF6 Yue Ying-only, matching 307 and 302–305, but Ma Chao has no unique cue and still has 306. On PC those cues are sound ids and ids > 0xF4 are ignored.
- **Conclusion.** The most likely trigger is PS2 ELF code keyed by character or attack. Nothing in the PC data can wire 302–307 to an attack today, so they are documented but not substituted.
- **ELF leads (2026-12-13, a scan for `li reg, 294..309` in `SLUS_217.74`; not followed further)** [low]:
  - `0x1D1BA4`: `a1 = 302, a2 = 1`, then a virtual call `[[a0+720]+184]` with a float. It runs only when `jal 0x1CDA30(…, 0x20000)` returns non-zero (a state-flag test). This is the most plausible spawn of 302; 303-305 may be 302 + an element index, since they appear as immediates only in the switch below.
  - `0x1E198C`-`0x1E19B0`: 306, 305, 304 and 303 are cases of a large `switch (s3)` over effect ids (per-effect update behaviour, not a trigger).
  - `0x1A21C8`/`0x1A21F4` and `0x1C53F8`/`0x1C5424`: 307 and 304 go to `FUN_1A2790` together with 24, 31 and 0, so here they are probably another kind of id (motion or sound), not effects.
  - Disassembler used: a minimal MIPS decoder (file offset = VA − 0x100000 + 0x800). Porting the trigger still needs route 8.5.1 (the effects themselves), so this stops here.

### 8.3 Choosing a substitute

The rules, in order:
1. **The same bullet.** If PC kept the same attack or bullet under another row or effect, use its effect.
2. **The nearest PS2 sibling.** Otherwise use the nearest PS2 record (same KSEF format) that has a proven PC id, mapped through the bullet anchors.
3. **The PC limits.** The PC id must be 124–290 and have a non-zero `efffix` count.

### 8.4 Mapping used by the kits (BulletData +0x51) [confidence per row]

| PS2 effect | PC effect (byte) | Rows | Conf | Note |
|---|---|---|---|---|
| 294 | **224** (0x64), scale 1.0 | 12, 42, 48, 54, 58, 70, 90, 134, 216 | med | Since 1.1.0: effect and scale of the stock bow and crossbow bullets (rows 8 and 10, bit 18 set like the bolts): sprites of 50-200 units, count 20. Empires' own bolt effect (274) has sprites of 150-280 units in the file and the row's size 0.2, count 20. Measured offline (2026-12-26, `tools/moveset/effect_size.py`): 224 = 50x50 and 20x200 units, 287 = 2,200x2,200 to 2,400x2,400 with two of 600 in front. Published since 1.1.0; not seen in game yet. **Until 1.0.2 it was 287** (rule 2 via PS2 290), whose PC version has sprites of 2,200-2,400 units: a player saw 'massive purple shockwaves'. The kit still ships `mods/effect/efffix.bin` with 287's count at 8 (unused): the Mods tab builds on that file. |
| 298 | **222** (0x62) | 82 | med | Rule 2: PS2 225 at 0.98. PC 222 is the common wave of bullets 199–201. |
| 299 | **210** (0x56) | 179, 180 | med | Rule 1: identical rows PC 76/77. The content match (rule 2) would give 186. |
| 300 | **190** (0x42) | 75 | high | Rule 1 |
| 301 | **191** (0x43) | 76, 77 | high | Rule 1 |
| 302–307 | none | – | – | No data path (8.2). For documentation only: 302–305 → 253 (rule 1 via bullets 170/171; the colour is lost), 307 → 211, 306 none. |

**Spawn path.** 222 (and 287, no longer used) appear on PC only with bullets without flag bit 18 (one-shot), while row 82 has bit 18 (attached). Stock uses one effect on both paths (203 and 204 on rows 66–69 without the bit, and on 175–177 and 205 with it), so the path does not restrict the choice. It is still an in-game check.

`build_kits.py --no-fx` writes the rows with 0xFF instead (no effect, as `port_weapon_tables.py` does) and leaves out the efffix override. `preflight.py kits` checks that every new bullet's effect byte is below 0xA7 and that its count is non-zero.

### 8.5 Routes to the real PS2 effects (not done)

1. **A KSEF → G1FX converter.** The formats share their framing, but the emitter blocks and the texture binding (PS2 TIM2 pack 1352 against PC `effg1t`) are not decoded. This is a separate project of several weeks, and the PC records being 2–3× larger suggests features KSEF lacks.
2. **Data-only placement (no DLL).** Put a converted record into a PC id in 124–290 that is never loaded (count 0: 141–144, 146, 148, 150–152, 162, 164, 174, 176, 179, 201, 230–233, 267, 270–275 and 280), through loose `effg1e.bin` and `effg1eidx.bin`, and give it a count in loose `efffix.bin`. Before using a slot, check that no PC bullet, gimmick or hard-coded site references it: a reference that is silent today would start drawing.
3. **DLL extension (proposal, `src/` not touched).** Raise the effect count past 0x123:
   - patch the `== 0x123` check in `FUN_00583620`;
   - patch the ~30 `< 0x123` bounds;
   - move the `+0x500` pointer array and the `+0xE24` count table to a larger allocation;
   - accept an `effg1eidx` and `efffix` with more entries;
   - for bullets, also lift the `< 0xA7` byte limit in `FUN_004fc1b0`. The byte is a u8, so the new ids would need a side table keyed by bullet row.

   Only worth it once route 1 exists.

## 9. Hit audit of the flexible-weapon ports: why Zhang He's hits feel unreliable (2026-12-13)

This was prompted by the first in-game report: "Zhang He's hit box seems off, but his weapon is there; hits sometimes land and sometimes not". The work is static: the PC decompilation, the PS2 ELF (a small MIPS decoder written for this, file offset = VA − 0x100000 + 0x800), and the installed files, which are byte-identical to `extracted/port/kits/ALL`. Scratch scripts were used and are not kept in `tools/`.

**Summary.**
- **Zhang He's hit data and hit mechanism are the PS2's, unchanged.** There is no converter bug. His reach equals stock Gan Ning's. The only geometric mismatch, which the PS2 has too, is that the box stops 10 units short of the claw tips (9.3).
- **Ling Tong is the real gap.** The PS2 hit-tests his three staff sections as a chain of three boxes; the PC exe has no such case, so it tests one rigid box on the hand. That fixes his stock-exe reach at a median of 113–115, against 173 (normal swings) and 294 (extended swings) on PS2 (9.4). The DLL patch in 9.6 (`src/game/ps2hits.cpp`, built, not yet run in game) gives him the PS2 chain.
- Ma Chao (control) and Yue Ying match the PS2.

### 9.1 How the PC decides a weapon hit [high unless marked]

Per attacker and target, `FUN_0051c4e0` (and `FUN_0051d2e0`) runs the steps below.

**1. Hit window.** `FUN_0051bfa0` checks channel c (0 or 1) of sec1 record `(slot − 0x140)`:
- the window is open when `rec[0x0D + 14c] ≤ frame ≤ rec[0x0E + 14c]`, with frame = actor `+0x48` (60 fps animation frames);
- a start of 0xFF means 0 and an end of 0xFF means 10000;
- a window that opens and closes inside one tick (`+0x50` = frames per tick) still counts;
- `rec[0x0C + 14c] == 0xFF` means the channel is unused.

**2. Not a bullet.** `rec[0x28]` / `rec[0x2B]` must be 0xFF.

**3. Not yet hit.** The target's bit must be clear in the channel's hit mask, which has 6 dwords per channel. `FUN_0051ff50` clears a channel's mask whenever its window is closed. So **each channel hits a target at most once per window**, and there is no hit-interval or multi-hit field. A multi-hit attack is two channels, or several records.

**4. Volume** (`FUN_00520370`, hit type t = `rec[0x0C + 14c]`, table `DAT_0074d324`):
- For t ≤ 7, the weapon object is `actor+0x264[bone == 42]`. **If that object does not exist, the channel can never hit** (the function returns 0).
- The box is `WeaponModelData[object+0x0A]`.
- Types 2/3 halve sx.
- Types 0/1 and 6/7 go through the family switch `FUN_00520120`.

**5. Shape: a swept segment, not a box.**
- `FUN_0051c4e0` transforms only two points, the corners `(x0, y0, z0)` and `(x0 + sx′, y0 + sy, z0 + sz)` (sx′ includes the reach term of `FUN_004e42d0`).
- It transforms them by the bone's previous-frame and current matrices.
- `FUN_004d8130` → `FUN_004d7820` / `FUN_004d7c70` then test the swept quad of that diagonal against the target's cylinder (position, height, radius, optional ellipse).
- So sy and sz only tilt the segment. The fat PS2 rows (Zhang He sy 40) make a diagonal across the claw fan, not a thicker volume [med for the reading of `FUN_004d7820`/`7c70`, which were not opened].

**6. Matrices.**
- **Current:** the body model's joint for G1A id 41/42, through the model's index map. An id at or past the map count gives index −1, which is garbage memory, not the origin. Every port model has 41/42.
- **Previous** (instance `+0xC0 + node·0x40`): written each frame by `FUN_00502110` (from `FUN_0051ff90`).
  - For **body** instances it caches ids 0x2A, 0x29, 0x28, 0x27, 0x20, 0x1F, 0x10, 0xF, 0xC, 0xB, 0x13, 0x15, 1, 0x10, 0x14, 0x16 and 0x10, which are the nodes of the hit-type table.
  - For **weapon** instances (`+0x56C == 3`) it caches only the chain families' joints, keyed by **weapon model id**:
    - 3–5: joints 3, 5 … 19;
    - 6–8 and 0xB4–0xB6: joints 4, 20–24;
    - 0x27–0x29: joints 2–12;
    - 0x30–0x32 and 0x75–0x77: joints 0, 2–10;
    - 0x78–0x7A: joint 2.

**7. Veto.** `FUN_005204f0` skips targets above a height for attacks with sec1 `+0x00` bit 22 **and** sec0 `+0x07` bit 0. No port record sets both (checked 20, 27, 30, 40).

**8. Then the reaction.** `FUN_0051d130` → `FUN_0050b630` (guard, power, reaction from the record).

**Where the weapon is drawn.** It is drawn at the same joints: `FUN_00507990` attaches weapon-object effects to 0x1F + 10 + object = 41/42. In the 20+ stock rows that are asymmetric in y or z, the stock boxes fit the PC meshes in that frame (the sign of the z centre agrees) [med: the draw attach itself was not traced].

**Hit type → bone on both platforms** (PS2 table at VA 0x373EE0, file 0x2746E0, read through the retarget map PS2 → PC):
- Types 0/1 (PS2 25/24 → PC 42/41) and 10–18 agree.
- Types 8/9 (PS2 16/17, upper arms; PC 39/40, hands) and 19–24/26 do not, but both platforms use the same body boxes (PS2 0x373F20 = PC `DAT_0074d360` for types 8–24).
- Among the ports only Cao Pi uses one of these (type 9, once).

### 9.2 The PS2 ELF runs the same code, plus one family [high]

| PS2 VA | PC equivalent | Note |
|---|---|---|
| 0x1E7C00 | `FUN_00520370` | Hit-object fields are PC + 0xC; the weapon row is actor `+1258` (PC `+0x1EA`). |
| 0x1E7E70 | `FUN_00520120` | Family switch for the chains. |
| 0x1EA158 / 0x1EB110 | `FUN_0051c4e0` / `FUN_0051d2e0` | The hit loop, with the same family 1/16/5 cases (0x1EA4E0), **plus a family-27 case in the reach term** (0x1EA668 / 0x1EB628) that the PC lacks (9.6). |
| 0x19F7D0 | `FUN_004e42d0` | Reach: families 2/15/38 return early; +100 for flag bit 27; +100 for the linked unit with byte 0x40; +50 × rank for Standard weapons in squares and Musou. |
| 0x1E85B0 | `FUN_0051fdd0` | Spark origin. Its only "27" is hit type 27, not the family. |

The chain families (`*count`, joints, shape) are the same on both platforms (1, 2, 13, 15/38, 39), except as follows:
- 15/38 has count 8 on PS2 (joints 2–10) but 9 on PC (0, 2–10);
- **family 27 (Ling Tong) exists only on PS2** (0x1E80E8–0x1E8114, delay slots included): count 3, joints 1, 2 and 3, shape 1 for all three, node 0, return 1. Shape 1 is the WeaponModelData box placed in each joint's frame.
- In addition, **0x1E7D70–0x1E7DC4 sends types 2/3 of family 27 to the same chain at full length**, where every other family halves sx.
- In both hit loops (0x1EA668, 0x1EB628), after the family 16 and 5 cases, **family 27 has its own reach-term case**: type 1 grows backwards and every other type forwards. The PC lost this case too (details in 9.6).
- A scan of all 37 loads of the weapon row (`lbu ,1258(`) for a compare with 27 finds two more family-27 sites, both outside the hit test: 0x275C48 (a per-family builder table, family 27 → 0x275400; probably the weapon trail, PC `FUN_0058b340`) and 0x1A2468 (`actor+992 & 0x20`: families 20 and 27 pick value 256, 2 picks 24, 15/38/40 pick 0, then a call per weapon object) [low for both readings]. 0x1E866C compares the hit type, not the family.

**Families 20, 22, 23, 30 and 40 have no case on either platform.** For Zhang He the claw bones therefore never take part in hits, on PS2 either.

### 9.3 Zhang He (20): a faithful port [high]

**Tables.**
- Every sec1 record equals PS2 set B except voice-event bytes (+0x30 at 0x194/0x198/0x199) and +0x02 at 0x1A4/0x1A5. None of those records has a hit channel.
- The sec0 flags of all attack slots equal PS2.
- Every attack's clip length equals the PS2 nframes, so the windows are neither shifted nor shortened. The 60 fps frame rule is `anim_retarget.md` §2.
- All windows lie inside their clips.

**Channels.** There are 106:
- type 1 × 47 (bone 41, object 0);
- type 0 × 37 (bone 42, object 1);
- body types 13–18 × 22 (bones 15/12/11/19/21/1, which are the same body parts on PS2);
- bullets 0xB3–0xB5, 0xC9, 0x23 and 0x2F on the bullet channels.

**Objects.** The installed WeaponData rows 60–62 are `3f 3f 03`, `40 40 03` and `41 41 03`, so both objects exist. With the stock row `ff 3f 04`, all 37 type-0 channels would be silent misses, but that is not what is installed.

**Bones.** N20 has 144 index entries. Ids 41/42 are joints 41/42, children of the hands 39/40 at +10.2. The ported clips drive them from PS2 24/25 (`zhanghe_rest.json`, zero rest mismatch).

**Box.** Rows 63/64/65 are the PS2 values, `−15 −20 0 / 92 40 15` etc. They are in the PC mesh frame and need no y/z flip: box z 0…15 against W063 z −5.8…13.5. A flip would give −15…0, which fits worse.

**World-space reach.** This is FK of the installed sec2 on N20, with the segment's far end taken through joint 41/42 over every frame of every weapon window, measured horizontally from the pelvis (joint 1):

| Character (box) | Channels | Reach min / median / p90 / max |
|---|---|---|
| **Zhang He** (63) | 84 | **129 / 158 / 168 / 183** |
| Gan Ning, stock (24: −9…105) | 61 | 93 / 157 / 173 / 182 |
| Liu Bei, stock (45/42) | 113 | 155 / 190 / 219 / 227 |
| Zhang Liao, stock (9) | 89 | 174 / 231 / 248 / 280 |
| Ma Chao, port (93) | 58 | 189 / 254 / 268 / 281 |

Zhang He is a short-weapon character, in the same class as Gan Ning, and the segment points along the claws. Over each window the claw tip (hand-frame x 87) reaches about 8 further than the box end (median 166 against 158).

**What is left, and holds on PS2 as well:**
1. **The box ends at x 77, but the converted claws reach x 87 in every hit window.** This was posed from the sec3/sec4 banks, and the blade bone never slides past rest in an attack. A target touched only by the last 10 units of the claws is not hit.
2. **The reach is short by design.** It is about two thirds of Ma Chao's, and much shorter than the spear that stock PC Zhang He swings (box to x 226). Players used to the PC spear will feel this.
3. **Missing feedback.** The 64 claw cues 0xF5 are dropped (moveset_tables.md §5), and the per-officer effect 307 is missing (section 8). The swing trail and hit sparks still come from the box (section 7). So hits that land look weaker than on PS2.

**Opt-in A/B (a deviation from the PS2 data):** `extracted/port/weapon/alt_zhanghe_claw_tip/WeaponModelData.bin`, md5 `0c22248a9c9c9dcd4174b2726e1c61f5`.
- It is the kit's merged file with rows 63/64/65 sx changed 92/92/90 → 102/97/97, so that the box ends at the claw tip, x 87. That is 3 bytes: f32 at 0x7EC, 0x80C and 0x82C.
- It replaces `mods\action\weapon\model\WeaponModelData.bin` only, and the other five characters' rows are unchanged.
- Regenerate it from a rebuilt kit by setting `sx = 87 − x0` for those three rows.

### 9.4 Ling Tong (27): the PC tests one hand box where the PS2 tests three section boxes [high for the code, med for the in-game effect]

**Channels.**
- type 1 × 65;
- type 3 × 33 (the extended sweeps);
- types 5/7 × 3;
- body types × 10.

His tables, objects (`ff 54`) and bones check out the same way as Zhang He's (9.3).

**What each platform tests.**
- **PC:** the rigid box `−44 −3 −3 / 88 6 6` on bone 41: x −44…44 for type 1, and **−44…0 for type 3** (halved).
- **PS2:** the same box once on each of weapon joints 1, 2 and 3, i.e. the three sections, which are 88 long and centred on their joints (W084 joints at x −95, 0 and +95 at rest, animated by sec3). Type 3 is not halved.

World reach from FK of body and weapon (installed sec2/sec3, N27, W084):

| | Channels | PC reach (median, range) | PS2 chain reach (median, range) | PS2 − PC (median, range) |
|---|---|---|---|---|
| types 0/1 | 65 | 115 (92–158) | 173 (114–229) | +63 (13–106) |
| types 2/3 | 33 | 113 (61–135) | **294** (144–351) | **+181** (36–227) |

On the stock exe every flail swing hits only around his hand. It is not a data or conversion error: data alone cannot change which families get a chain. The DLL patch in 9.6 fixes it.

### 9.5 Yue Ying (40), Ma Chao (30), Cao Pi and Taishi Ci

**Ma Chao (control).**
- Types 1/5/7 and body 16.
- Rigid on both platforms: the type-7 path of `FUN_00520120(1)` has only family 1.
- Reach median 254. This agrees with the report that his hits work.

**Yue Ying.**
- Types 1 × 33 and 5 × 19, plus body types and bullets. Box 123, rigid on both platforms.
- All her tables equal PS2.
- 0x1A2 channel 1 (window 139–143) never opens, because its clip has 110 frames. This is identical on PS2: PS2 data, not a port error.
- 0x157/0x158 and 0x17E have windows that end at or after the clip end, which is harmless.

**Cao Pi** uses only odd weapon types (object 0 exists).

**Taishi Ci** uses type 0 × 39 and type 6 × 4, so he needs object 1: rows 69–71 are `48 48 03`, which is correct.

### 9.6 DLL patch: Ling Tong's PS2 chain (`src/game/ps2hits.cpp`; built, not run in game)

**Gate.** `InstallPs2Hits([Content] ps2_content)` runs from `DllMain` after `InstallPs2Content`:
- 0: nothing. 1 or 2: the five sites are verified and nothing is written.
- 3: patched, but only when the loose `mods\action\weapon\model\W084_Ryoutou0.g1m` maps G1A ids 1, 2 and 3 to joints in every SM1G chunk. The converted PS2 staff has 4 joints, identity map, palette [1, 2, 3] (`docs/formats/g1m_skinned_weapon.md` §1/§4; `g1m_skel.py` on the installed file, md5 `224f307d…` = the kit's). The stock PC `W084` has 1 joint: ids 1–3 would resolve to joint index −1 (garbage matrices), so stock Ling Tong is left alone.
- Without the gate nothing is written, so stock characters are bit-identical. With it, only WeaponData rows 81–83 (family 27) and model ids 0x54–0x56 take new paths. Only rows 81–83 use those ids (stock `ff 54 04` ×3, kit `ff 54/55/56 04`), and 0x54–0x56 all load `W084` (2.3).

**Sites** (bytes read from `DW6_WIN.exe`; no branch lands inside a site; each cave replays the bytes it replaces on the stock paths):

| Id | VA | Original | What the cave does |
|---|---|---|---|
| C-HITFAM27 | 0x5202D5 | `83 FE 27 89 17` (`cmp esi,0x27; mov [edi],edx`) | `FUN_00520120`, param 0, after families 2/13/15/38/1. Family 27, if the loaded weapon model has ≥ 4 index entries: count 3, joints `+0x68/6C/70` = 1, 2, 3, shape `+0x18/1C/20` = 1, node `+0x94` = 0, return 1 (PS2 0x1E80E8). Otherwise `mov; cmp esi,0x27` and back to the `jne` at 0x5202DA. |
| C-HITHALF | 0x520458 | `F3 0F 10 41 54` (`movss xmm0,[ecx+0x54]`) | `FUN_00520370`, types 2/3 only. Rows 81–83 call `FUN_00520120(0)` as types 0/1 do (0x52048B). On success they take the stock tail 0x520497 (`+0x9C` = weapon instance, return 1): a full-length chain, as PS2 0x1E7D70. Other rows, or a 0 return, replay the `movss` (halving). |
| C-HITCACHE | 0x5026A9 | `3C 78 72 19 3C 7A 77 15` | `FUN_00502110` weapon branch, last model-id range. 0x78–0x7A go on to 0x5026B1 as before; 0x54–0x56 (model with ≥ 4 index entries) copy `FUN_00501020(1/2/3)` (ECX = instance + 0x34) to `+0xC0/+0x100/+0x140`. These are slots node + i, which the hit loops read at 0x51C676 / 0x51D42B (`lea esi,[ecx+esi+3]`, ×0x40). |
| C-HITEXT1 | 0x51C925 | `8B 83 98 00 00 00` (`mov eax,[ebx+0x98]`) | `FUN_0051c4e0` reach term, after the family 1/16/5 cases. Rows 81–83 (actor `[ebp+0xC]`) with the chain active (count `+0x44` = 3): type 1 → the stock backward path 0x51C959, other types → the forward path 0x51C935 (PS2 0x1EA668). Otherwise the stock types-2/3 test. |
| C-HITEXT2 | 0x51D6B8 | `8B 9B 98 00 00 00` (`mov ebx,[ebx+0x98]`) | The same in `FUN_0051d2e0` (backward 0x51D6D3, forward 0x51D6C8; PS2 0x1EB628). EAX is preserved. |

**Why the last two.** The reach term of `FUN_004e42d0` makes `sx' = (sx + extra) · scale` (extra = +100 for flag bit 27, +100 mounted, +50 × rank for Standard weapons in squares and Musou). The PS2 and PC loops then place it:
- forward (`x0` kept, the far end moves);
- or backward (`x0' = x0 − (sx' − sx)`, the far end fixed).

| Platform | Backward | Forward |
|---|---|---|
| PC (both loops) | types 2/3 | all other types |
| PS2, family 27 | type 1 | all other types (2/3 included) |

PS2 0x1EA684: `adda.s`/`msub.s` give x0 + sx − scale·(sx + extra), which is the PC backward formula. When extra is 0 (scale 1) both directions give the same box. So without C-HITEXT1/2 Ling Tong's extended hits would differ from the PS2 only while a reach bonus is active.

**Mirrors the stock chain families.** The family switch, the `+0x9C` instance pointer, the per-slot previous-frame cache keyed by model id and the hit loops' `count`/shape/joint walk are all stock code. The patch only adds a family-27 row to each table, with the PS2's values. Shape 1 takes the same box path as shape 0 (only shapes 2/3 branch, at 0x51C6EE). All three joints use the same box: the weapon variant's `WeaponModelData` row (0x54/0x55/0x56: `−44 −3 −3 / 88 6 6` etc., 1.2). That is an 88-unit section centred on each joint (W084 joints at x −95, 0, +95 at rest).

**Not ported** [low; visual only]:
- the PS2 family-27 trail builder (0x275C48 → 0x275400): the PC trail keeps using the rigid box on the hand;
- the 0x1A2468 joint pick (9.2).

The spark origin needs nothing: 0x1E866C compares the hit type.

**Risks.**
- All static; never run.
- The cache cave runs for every weapon instance with model id 0x54–0x56 every frame (three 64-byte copies).
- If a different loose `W084` with ≥ 4 joints is installed, the sections are whatever its joints 1–3 are.
- If the PS2 `W084` is paired with a stock `WeaponModelData.bin` (kit installed partly), each section gets the stock 277-long box.
- A runtime guard backs up the file check. C-HITFAM27 and C-HITCACHE read the loaded model's index-map count (the hit loop's own read, 0x51C6AC) and need ≥ 4, so a loose `W084` that failed to load (for example `mods: no address space left`) falls back to the stock rigid box. In that fallback C-HITHALF halves as stock, and C-HITEXT1/2 see count 1 and stay stock.
- Types 2/3 on a chain never occur on the stock PC. The code after a hit was read for consumers of the hit object: `FUN_0051d130` reads none of its fields, and `FUN_0051fc20` (sparks/trail) rebuilds `+0x44/+0x68/+0x9C` itself through `FUN_0051fdd0`. No type-2/3 assumption about `+0x9C` was found [med].
- The caves rely on register roles read from the objdump: ESI = actor in `FUN_00520370`, `[ebp+0xC]` = actor in both hit loops, EBX = cache base, EBP = instance in `FUN_00502110`.

### 9.7 What to check in game

- **Zhang He:**
  - Hits should land whenever the claws are clearly inside the target. Grazes with the claw tips miss, as described above.
  - Left-hand swings (type 0: N2, N3 opener and others) should hit as reliably as right-hand ones. If left-hand swings never hit, weapon object 1 is missing: check that WeaponData rows 60–62 are installed.
  - Then try the opt-in claw-tip table and compare.
- **Ling Tong** (`ps2_content=3`, Ling Tong kit installed). The log must say `ps2hits: Ling Tong (family 27) hit-tests the three staff sections, as on the PS2`. If it says `no PS2 W084_Ryoutou0.g1m with joints 1-3`, the kit is missing.
  - The extended flail swings (hit type 3) should now hit enemies at the far end of the flying sections: about 290 units from his body at the median, against about 110 before.
    - In the installed `27Ryoutou.bin` sec1, type 3 is used by 33 channels: slots 0x141, 0x148–0x14A, 0x15B–0x15E, 0x166, 0x17B–0x17D, 0x17F, 0x180, 0x184, 0x186, 0x18D–0x18F, 0x19A, 0x1A6–0x1A8, 0x1C8–0x1CB and 0x1D0.
    - The easiest to reach is **the second press of the normal attack** (0x141; the normal string is 0x140 → 0x14A, movesets.md). The string's last hits (0x148–0x14A) are type 3 as well.
  - Normal swings (type 1: 65 channels, e.g. the first normal attack 0x140) should reach about 170 instead of about 115. Enemies touched only by the outer sections must now be hit.
  - Sparks and the swing trail still come from the hand box. Neither the PC spark origin nor its trail has a family-27 case, and the PS2 trail builder was not ported. So the trail does not follow the outer sections even when they hit.
  - Optional A/B: a `dinput8.dll` built before `ps2hits.cpp` existed. With it, the same swings hit only next to his hand. Lowering `ps2_content` also turns the patch off, but it changes the other PS2 content too.
  - Things to watch:
    - a crash or freeze on his first swing (cave register use);
    - hits landing far from any visible section (wrong joints or cache slots);
    - hits that never land on one section;
    - any change for other characters, e.g. Zhuge Liang and Diao Chan's chains, or stock Ling Tong with the kit removed. There should be none.
- **Yue Ying and Ma Chao:** no change expected.
