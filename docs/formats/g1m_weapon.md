# PC weapon G1M/G1T writer and the PS2 → PC rigid weapon converter

This covers converting the PS2-only weapon models of the new movesets into PC weapon files. The rigid weapons are done: Ma Chao's great sword, Cao Pi's longsword and Taishi Ci's twin rods. It also plans the skinned ones (Zhang He, Ling Tong and Yue Ying).

All of it is static work, and nothing was tested in game. Background is in `docs/re/weapons_hits_effects.md` (sections 2 and 5). Confidence is marked **[high]**, **[med]** or **[low]**.

## Tools (`tools/weapon/`, standard library only, run with `python -I`)

| Command | What it does |
|---|---|
| `g1m_write.py roundtrip [--rebuild] [files]` | Parses every stock G1M (or the files given), writes it back and compares. `--rebuild` also extracts the mesh inputs of every simple rigid file and rebuilds it through `build_rigid()`. |
| `g1m_write.py ps2 <entry> <out.g1m> [--alpha-split auto\|off] [--tex <entry>]` | Converts a rigid PS2 weapon model to a PC G1M. The texture entry defaults to the model entry + 114. |
| `g1m_write.py silhouettes <dir> <x.g1m\|x.obj> ...` | Renders top (X–Z) and side (X–Y) silhouettes, with the grip line at X = 0. |
| `g1t_write.py <ps2:entry\|in.png> <out.g1t> [--size WxH\|--scale N\|--native] [--filter lanczos3\|bicubic] [--format dxt5\|rgba8] [--spec-alpha A] [--png preview.png]` | Writes a weapon G1T. The default is the stock layout: 256×256 DXT5 with 7 mips. It also prints the PSNR of the file decoded again by `tools/g1t/g1t_dump.py`. |

To rebuild the three shipped weapons (outputs go to `extracted/port/weapon/g1m/`):

```
python -I tools/weapon/g1m_write.py ps2 755 extracted/port/weapon/g1m/W093_Bachou0.g1m
python -I tools/weapon/g1m_write.py ps2 741 extracted/port/weapon/g1m/W069_Souhi0.g1m
python -I tools/weapon/g1m_write.py ps2 744 extracted/port/weapon/g1m/W072_Taishiji0.g1m
python -I tools/weapon/g1t_write.py ps2:869 extracted/port/weapon/g1m/W093_Bachou0.g1t --png extracted/port/weapon/g1m/W093_Bachou0_tex.png
python -I tools/weapon/g1t_write.py ps2:855 extracted/port/weapon/g1m/W069_Souhi0.g1t --png extracted/port/weapon/g1m/W069_Souhi0_tex.png
python -I tools/weapon/g1t_write.py ps2:858 extracted/port/weapon/g1m/W072_Taishiji0.g1t --png extracted/port/weapon/g1m/W072_Taishiji0_tex.png
```

**Installing (by the user).** Copy each `.g1m` and `.g1t` pair to `DW6 PC\mods\action\weapon\model\`. The slot names were checked in `extracted/lists/pc.csv`:

| Character | Files | Archive ids |
|---|---|---|
| Ma Chao | W093_Bachou0 | 1375 / 1480 |
| Cao Pi | W069_Souhi0 | 1367 / 1472 |
| Taishi Ci | W072_Taishiji0 | 1368 / 1473 |

Loose `.g1m`/`.g1t` loading is still unconfirmed (`weapons_hits_effects.md` §6).

## 1. G1M container (PC, `_M1G` "2300") [high]

`g1m_write.parse()` decodes every chunk and section into plain Python structures. `write()` serialises them again.

**File header:** `"_M1G" "2300"`, u32 file size, u32 0x18 (first chunk), u32 0, u32 chunk count. Each chunk is `{char magic[4], char version[4], u32 size (header included), body}`. The magic is stored reversed (`GM1G` = G1MG).

| Chunk | Layout |
|---|---|
| FM1G 0200 | 32 × u32 counts. All of them can be derived (below). |
| SM1G 1300 | Header: `u32 joint_off, u32 1, u16 joints, u16 index_count, u16 layers, u16 0, u16 index[]`, then a gap to `joint_off`. The gap is 2 zero bytes for one joint; multi-layer files put data there, which is kept raw. Then joints of 0x30 bytes each: `f32 scale[3], s32 parent, f32 quat[4] (x y z w), f32 pos[3], f32 1.0`. |
| MM1G 0200 | u32 n, then n × f32[16]: **inverse bind matrices, indexed by word 0 of the palette entries** (a global index shared across palettes), not by joint. Example W093: palette entries (0→j1, 1→j2, 2→j3, 3→j5, 4→j4), joints at x = 0, 0, 45, 135, 90, MM1G translations 0, 0, −45, −135, −90. W003 reuses MM1G 2 in both of its palettes. For a rigid weapon it is one identity matrix. |
| GM1G 0400 | `"DX9\0"`, u32 0, f32 bbox min[3], f32 bbox max[3], u32 n_sections, then sections `{u32 type, u32 size, u32 count, …}` |
| LLOC 2100, ONUN 3200 | Cloth/physics. Kept as raw bytes and not needed for converted weapons. |

### GM1G sections

These corrections and additions to `weapons_hits_effects.md` §2.2 were verified on all 105 stock files:

| Id | Content |
|---|---|
| 0x10001 lighting | `u32 n, u32 0x100` (once, **not** per block), then n blocks of 64 bytes: `f32 a[7], u32 flags (0x111; 0x133 in 7 blocks), f32 spec[3], f32 power, f32 b[3], u16 0xFFFF, u16 0`. Common values: `a`, `spec` = 1.0, power 100 / 40 / 20. Submesh word 3 selects the block. In all 47 simple rigid files and 38 others it equals the submesh index (one block per submesh); 20 skinned or cloth files share blocks (W053: 0, 2, 2, 1, 1, 1). |
| 0x10002 materials | `{u32 0, u32 ntex, u32 1, u32 0}` + ntex × `u16 {g1t index, layer, type 1, 4, 4, 4}`. All 105 files have 1 material and texture 0. |
| 0x10003 | count 1, one u32 0 (identical in all files) |
| 0x10004 vertex buffers | `{u32 0, u32 stride, u32 count, data}` |
| 0x10005 layouts | `u32 nref, ref[], u32 nattr, {u16 buf, u16 off, u16 type, u8 semantic, u8 layer}` |
| 0x10006 palettes | `u32 k, {u32 mm1g_index, u32 0, u32 joint}[k]`. Vertex BLENDINDICES bytes are **3 × the entry's position in the palette** (0, 3, 6, …: the constant-register offset of a 4×3 matrix). W003's second palette has 16 entries and indices 0…45. |
| 0x10007 index buffers | `u32 count, u32 16, u16[count]`, padded to 4. The indices are global to the vertex buffer (a submesh with `vstart` 45 uses indices 45…). |
| 0x10008 submeshes | 14 × u32: `flags, vbuf, palette, light (0x10001 block), skin (0 = 36/40 B, 1 = 44 B, 2 = 48 B), 0, material, ibuf, 1, prim 4 (strip), vstart, vcount, istart, icount` |
| 0x10009 mesh groups | `u32 2` (LODs `STD` and `SHADOW`). Each LOD is `u32 0, u32 lod, u32 0, u32 n_opaque, u32 n_alpha`, then entries `{char name[16], u32 type, s32 ext (−1, or a cloth id), u32 k, u32 submesh[k]}`. **The first `n_opaque` entries hold exactly the submeshes without flag bit 0x08, and the rest hold those with it** (all 105 files). |

**Submesh flags:**
- Bit 0x08 marks the alpha/translucent pass: 0x3F rigid, 0x3D skinned.
- Bit 0x02 is set exactly for 36-B buffers without BLENDINDICES: 0x37/0x3F in 108 submeshes. It is clear in every buffer with indices: 40 B (one index, word 4 = 0), 44 B (word 4 = 1), 48 B (word 4 = 2) and the 108-B cloth buffers. Those are flags 0x35/0x3D.

**Stock rigid layout** (the one `build_rigid()` writes):
- One joint at the origin. The quaternion is stored as `(0, −0.0, 0, 1)`.
- 36-B vertices: `f32x3 POSITION, f32x3 NORMAL, u8x4n COLOR (always FFFFFFFF), f32x2 TEXCOORD`.
- One vertex buffer, layout, palette `[(0,0,0)]`, index buffer and mesh-group entry per "buffer".
- One or more submeshes per buffer, each with its own lighting block.
- Opaque buffers come first.
- The bbox is the exact f32 min/max of all positions.
- Strips: cross(B−A, C−A) · normal > 0 for the effective (parity-corrected) triangles (2,048 of 2,049 in W012, W126, W138, W084 and W001). That is the PC front-face convention. Every edge shared by two triangles is traversed in opposite directions (W012, W126, W138: 0 exceptions).

**FM1G** (`fm1g_counts()`). It matches the stock values exactly in all 71 files without LLOC. Files with cloth differ in words 0, 3 and 21–31.

| Word | Meaning |
|---|---|
| 0 | 1 |
| 1 | joints |
| 2 | 1 |
| 3 | distinct palette joints |
| 4 | lighting blocks |
| 5 | materials |
| 6 | 0x10003 count |
| 7–9 | 0 |
| 10 | vbufs |
| 11 | layouts |
| 12 | layout refs |
| 13 | palettes |
| 14 | palette entries |
| 15 | ibufs |
| 16, 17 | submeshes |
| 18 | LODs |
| 19 | LOD entries |
| 20 | LOD submesh refs |
| 21–30 | 0 |
| 31 | joints |

### Round-trip proof

`python -I tools/weapon/g1m_write.py roundtrip --rebuild` gives:

```
parse->write byte-exact: 105 / 105
rebuild via build_rigid byte-exact: 47 / 47 simple rigid files
FM1G derived == stock (files without LLOC): all
```

- **Level A.** Every stock G1M is reserialised byte-exact. That includes skinned W093 (6 joints, 44 B) and cloth W057 (LLOC, 108-B buffer). Their LLOC/ONUN chunks and multi-layer SM1G gaps are carried as raw bytes.
- **Level B.** For all 47 files with one joint, no cloth and 36-B buffers (W012, W084, W001, W114, W126, W138, …), only the mesh inputs are extracted: vertices, strips, alpha flag, submesh ranges and lighting blocks. `build_rigid()` then has to regenerate everything else byte-exact: FM1G, SM1G, MM1G, bbox, layouts, palettes, submesh words and mesh groups. The converter calls the same function.
- The only parameters copied rather than derived are the lighting blocks and the joint position/MM1G. W036 has 1.2e-15 float noise in its joint position.

## 2. PS2 → PC transform [high]

**PC = PS2 with y and z negated:** `(x, y, z) → (x, −y, −z)`. Normals transform the same way. This is a 180° rotation about X, so winding relative to the normals is preserved. Scale is 1. The grip (joint 0) is at the origin on both platforms, and the blade runs along +X. It is the same global change G as in the animation port (`docs/formats/anim_retarget.md`).

**Evidence.**
- Each PC weapon was paired with its PS2 model. The PS2 entry is `680 + id` for model ids 0–54; after that there is one entry per PC slot, and three each for the six new characters.
- For each pair, the exact shared vertex positions (rounded to 0.01) were counted under identity, (x,−y,−z), (x,−y,z) and (x,y,−z).
  - In **all 83 pairs** that share any positions, (x,−y,−z) gives the most matches or ties for most (67 strictly).
  - In 32 pairs identity matches **0** positions while the flip matches 20–206. Examples: W027 73, W036 102, W099 206, W135 120, W171 69, W159 76.
  - The ballista arrow's PS2 z range −329…−6 becomes PC 0…329.
- `weapons_hits_effects.md` §2.1 says PS2 positions are "in the same frame" as PC. That is wrong. It came from W012 / PS2 692, which is symmetric in y and z.
- The silhouette control pair shows the mirror directly: `ps2:707` against `W027_Sonken10`, rendered with the unmodified `silhouette.py`. The curved blade bends to −z on PS2 and to +z on PC.

**PS2 winding.**
- Taken with strip parity, the PS2 triangles agree with their vertex normals in **100 %** of triangles: all lists, and all 797 strip triangles of 755/741/744/692/694 once the strip parity is counted from each ADC restart (the first two ADC vertices of a sub-strip).
- The converter orients every triangle by its vertex normals, which on these models is identical to the authored winding (it is also robust to parity mistakes).
- Independent check, not based on the normals: in all three outputs every edge shared by two triangles (351 / 353 / 383) runs in opposite directions, with 0 exceptions, as in stock W012/W126/W138.
- The PS2 meshes are authored like the PC ones, with explicit duplicated faces where a sheet must be two-sided. PS2 692 and PC W012 both have 4 such pairs. No faces are added.

**Hit boxes need no flip.**
- `WeaponModelData` rows that are asymmetric in y/z are **identical on PS2 and PC** in all 45 shared cases. The 46th asymmetric row, 84, is Ling Tong's new box.
- They sit on the PC mesh's side. For example, row 27 has z 0…14, which matches PC W027 (z −7.6…14.6), not PS2 (−14.6…7.6). Row 171 (the shield) behaves the same way.
- So the box data is already in the PC frame, and the PS2 rows for the new ids can be copied raw, as `port_weapon_tables.py` does. Zhang He's box (z 0…15) fits his PS2 claw mesh once it is flipped (z −5.8…13.5).

**UVs.**
- PS2 `s, t` are used as is, with no v flip.
- PS2 t = 0 is the first TIM2 row, D3D v = 0 is the first row, and G1T rows are stored top first.
- A textured render of the converted Ma Chao sword shows the engraving and the grip correctly; the v-flipped render is scrambled.
- The 128×32 textures are addressed over their full height (t spans 0.03…0.96).
- Texture sizes: `weapons_hits_effects.md` §2.1 lists Cao Pi as 128×64, but entry 855 is 128×32. Ma Chao (869) and Yue Ying (881) are 128×64.

## 3. Mesh conversion (`convert_ps2`) [high]

1. `ps2_wmodel.parse()` reads the VIF batches. Strips skip vertices with the ADC flag set, and lists take each run of 3 vertices. The OBJ is not used, because it rounds the values and flips v.
2. Positions and normals go through (x,−y,−z). Vertices with identical (pos, nrm, uv) are welded. The vertex colour is FFFFFFFF, as in every stock file.
3. Each triangle is oriented by its vertex normals. Zero-area triangles are dropped; there were none in the three models.
4. **Opaque/alpha split.** A triangle goes into a second buffer with flag 0x3F if any texel inside its UV footprint has a PS2 alpha below 0x80. Ma Chao's texture is fully opaque, so he has one 0x37 submesh, like W012. Cao Pi and Taishi Ci have alpha tassels, which become a small 0x3F submesh, like W001 and W114. `--alpha-split off` puts everything in one 0x37 submesh.
5. A greedy strip builder uses edge adjacency and parity, and joins strips with repeated indices (`..., last, last, t0, [t0,] t0, t1, t2`), as the stock strips do.
   - It averages 1.9–2.8 indices per triangle; stock is 2.2–2.6.
   - A check that decodes the written file confirms that the set of triangles is identical to the PS2 triangle set.

## 4. G1T (`g1t_write.py`)

**Header [high].**
- `"GT1G0500", u32 size, u32 0x20, u32 1, u32 0, u32 0, u32 flags = 1`, then the offset table `u32 4`.
- The texture header is `u8 mips<<4, u8 format (8 = DXT5), u8 log2h<<4 | log2w, u8 0, 00 10 21 00`.
- That last word is not the `0x00011000` given in `g1t_dump.py`'s docstring, which came from the UI files.
- Stock weapons are 256×256 DXT5 with 7 levels down to 4×4 (87,420 B), or 256×128 with 6 levels.
- The written files are **87,420 bytes, and their first 0x2C bytes are identical to `W093_Bachou0.g1t`**.

**Texture alpha [high for the mechanism, med for the constants].** The weapon pixel shader is ActionRSTD (`extracted/shaders/0x9FB4F212.ps_2_0.asm`, matched by bytecode inside `action/shader/ActionRSTD.g1s`). It reads `tex.a` twice:
- `oC0.a = vertex.a * sat(tex.a * vSAMap.y + vSAMap.z)` gives the opacity.
- `sat(tex.a * vSAMap.w + vSAMap.x)` scales the specular term.

Stock data fits a split at 128:
- Texels under 0x37 submeshes lie at about 112–224, with a median of about 144.
- Only 0x3F/0x3D submeshes reach 0–128 (tassels).

So the PC keeps the PS2 convention that **0x80 means opaque**:
- PS2 alpha below 0x80 is written unscaled.
- Opaque texels get `--spec-alpha`. The default is 144, the stock median, which gives a mild highlight like the stock weapons; 128 means no specular, as on the PS2.
- `tim2png.py` doubles alpha for display. The writer reads the raw value instead.
- The vSAMap constants themselves are set by the engine and were not traced.

**Resampling.**
- Separable Lanczos-3 is the default; `--filter bicubic` selects Catmull-Rom.
- It works on premultiplied colour (opacity = a/128), so transparent texels do not bleed dark fringes.
- Edges are clamped, as by the PS2's CLAMP_1 = 5, and results are clamped to 0–255.
- The default target is the stock 256×256. That is a non-uniform 2×4 upscale for 128×64 and 2×8 for 128×32; the UVs are normalised, so this is harmless.
- `--scale 4` gives a uniform 512×256 / 512×128, and `--native` keeps 128×64 or 128×32 (5 / 4 mips).
- Mips use a premultiplied 2×2 box filter down to a smallest side of 4.

**DXT5 encoder.**
- Colour: principal-axis endpoints, two least-squares refinements, 4-colour mode with c0 > c1.
- Alpha: 8-level min/max.
- Decoded again with `g1t_dump.decode`, the RGB PSNR is 38.6 / 39.8 / 39.2 dB and the alpha PSNR is ∞ / 57.6 / 54.6 dB.
- `--format rgba8` (format 0x01) exists, but its channel order is unverified for weapons, so DXT5 is the default.
- Options exercised (to scratch):
  - `--native`: 128×32, 4 mips, 5,484 B;
  - `--scale 4 --filter bicubic`: 512×256, 7 mips;
  - PNG input: the `_tex.png` preview gives a byte-identical G1T;
  - `--size 256x128`: 43,724 B, with a header identical to stock `W126_GeneralSword0.g1t`;
  - `--format rgba8`.

## 5. Results [high for file structure, med until seen in game]

| Output (`extracted/port/weapon/g1m/`) | PS2 source | Verts PS2 → welded | Triangles | Submeshes | Bytes | bbox |
|---|---|---|---|---|---|---|
| W093_Bachou0.g1m / .g1t | 755 / 869 (128×64, opaque) | 618 → 349 | 258 | 0x37 349 v / 728 idx | 14,840 | −39.7…198.8, ±5.9, ±36.3 |
| W069_Souhi0.g1m / .g1t | 741 / 855 (128×32, alpha) | 540 → 269 (274 after the split) | 252 | 0x37 261 v / 612 idx; 0x3F 13 v / 19 idx (9 tri) | 12,212 | −31.7…179.9, −11.0…5.5, ±17.1 |
| W072_Taishiji0.g1m / .g1t | 744 / 858 (128×32, alpha) | 467 → 305 (310 after the split) | 289 | 0x37 301 v / 525 idx; 0x3F 9 v / 18 idx (7 tri) | 13,332 | −38.0…118.6, ±10.3, −12.1…10.3 |

PC files for comparison: the current stock file in each slot, and the stand-ins chosen in `weapons_hits_effects.md` §4.

| File | Role | Verts | Triangles | Joints | Notes |
|---|---|---|---|---|---|
| W093_Bachou0 | Ma Chao's stock slot (spear) | 737 | 504 | 6 | 44-B skinned |
| W057_Kakouen0 | Ma Chao stand-in | 630 | 500 | 3 | cloth |
| W069_Souhi0 | Cao Pi's stock slot and stand-in | 651 | 500 | 7 | cloth |
| W072_Taishiji0 | Taishi Ci's stock slot | 549 | 498 | 3 | cloth |
| W138_GeneralHeavy0 | Taishi Ci stand-in | 368 | 292 | 1 | rigid |

The PS2 models have about half the triangles of a stock PC weapon. That is the PS2 budget, and no smoothing or subdivision is applied.

**Checks on the written files.**
- They reparse and rewrite byte-exact.
- `g1m_dump.py` reads them.
- All triangles are front-facing, and the edge-direction check above passes.
- `silhouette.py` renders them.

**Silhouettes** (top X–Z above side X–Y, grip line at X = 0) are in `extracted/port/weapon/g1m/silhouettes/`:
- `g1m_W093_Bachou0.png` and `ps2obj_755_MaChao_W093.png`
- `g1m_W069_Souhi0.png` and `ps2obj_741_CaoPi_W069.png`
- `g1m_W072_Taishiji0.png` and `ps2obj_744_TaishiCi_W072.png`

What they show:
- The grip is at X = 0 and the blade runs along +X in every case.
- Ma Chao's sword is symmetric, so the two images look the same.
- The PS2 OBJ (raw PS2 frame) is mirrored against the G1M exactly where the model is asymmetric, as expected (compare the control pair `ps2:707` and `W027`):
  - Cao Pi's pommel tassel in the side view (y; PS2 y −5.5…11.0);
  - Taishi Ci's pommel tassel in the top view (z; PS2 z −10.3…12.1).
- Texture previews: `*_tex.png`.

**Notes for the port.**
- The converted W093/W069/W072 have **one joint**. Stock W069/W072 have tassel cloth (LLOC) and W093 has 6 joints. The PS2 weapons are rigid, so any sec3 weapon-object animation slot that a ported moveset still references must be 0x1FF, as in `weapons_hits_effects.md` §4.
- One mesh per clone slot: the converted variant 0 serves all three PS2 variants (§2.3 of that doc).

## 6. Flexible weapons: done (see `g1m_skinned_weapon.md`)

The plan that stood here was carried out in `tools/weapon/g1m_skinned.py`. Outputs:
- W063_Choukou0, W084_Ryoutou0 and W123_Getsuei0 (`.g1m` + `.g1t`) in `extracted/port/weapon/g1m/`;
- the sec3/sec4 G1A banks in `extracted/port/weapon/banks/`;
- the loose-file kits in `extracted/port/weapon_kits/`.

Corrections to the plan:
- **PS2 skinned positions are not model space.** Each influence stores the weight-multiplied position and normal in its bone's rest frame. The bind pose is `world(bone) · (P / w)`, and both influences agree exactly.
- So Ling Tong's bind pose is the **extended** staff (−138…137), not folded.
- **The second weight is 1 − w0**, as read from the ActionRSTD skinned vertex shader.
- **Animation bone k → joint k + 1** is confirmed. Joint 0 is written at identity, as in the stock banks.
- Validation:
  - `build_skinned()` rebuilds all 15 one-layer 44-B stock files byte-exact;
  - an end-to-end PS2-vs-PC skinning comparison over every animation slot is within 0.24 units.

## Open questions

- In-game confirmation: loose G1M/G1T loading, the alpha pass (flag 0x3F) for the tassels, and the brightness of the specular at `--spec-alpha 144`.
- The values of `vSAMap` (set by the engine; not traced). They decide the exact opacity/specular split.
- The meaning of FM1G words 21–30 and word 0 in cloth files. Not needed for converted weapons.
