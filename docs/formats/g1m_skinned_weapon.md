# Skinned (flexible) PC weapons: G1M with a skeleton, weapon-object G1A banks, and the PS2 converter

This covers the three PS2 weapons that move: Zhang He's claws, Ling Tong's three-section staff and Yue Ying's crossbow. It describes what the PC expects from a skinned weapon, how the PS2 data maps onto it, and what was built and checked. The rigid G1M layout, the G1T writer and the PS2 → PC frame change G are in `g1m_weapon.md`. Hit boxes, effects and the weapon-object animation mechanism are in `docs/re/weapons_hits_effects.md`.

All of it is static work, and nothing was run in game. Confidence is marked **[high]**, **[med]** or **[low]**.

## Tools (`tools/weapon/`, standard library only, run with `python -I`)

| Command | What it does |
|---|---|
| `g1m_skinned.py stock` | Checks the format assumptions on every stock skinned weapon (MM1G, SM1G gap word, byte-exact rebuild). |
| `g1m_skinned.py ps2 <entry> <out.g1m> [--alpha-split auto\|off] [--tex <entry>]` | Converts a skinned PS2 weapon model to a 44-B skinned G1M. |
| `g1m_skinned.py banks <k> <out_prefix>` | Converts the weapon-object animations of PS2 motion set k to `<out_prefix>_sec3/slotNNN.g1a` and `_sec4/…`, plus `index.json`. |
| `g1m_skinned.py check <entry> <g1m> <k> [--slots N]` | End-to-end check: PS2 VU skinning against PC skinning of the written files, frame by frame. |
| `g1m_skinned.py validate <g1m> …` | Structural checks. They also pass on the stock 44-B files. |
| `g1m_skinned.py posed <g1m> <bank_dir> <out_dir> slot:frame …` | Renders silhouettes of the bind pose and of posed frames. |
| `build_kits.py [--out DIR] [--no-motion]` | Assembles the loose-file kits (see 6). |
| `ps2_wmodel.py <entry>` | Now prints the **bind-pose** bbox. `bind_vertices()` gives the model-space bind pose, and `--obj` exports it. |

To rebuild everything:

```
python -I tools/weapon/g1m_skinned.py ps2 737 extracted/port/weapon/g1m/W063_Choukou0.g1m
python -I tools/weapon/g1m_skinned.py ps2 750 extracted/port/weapon/g1m/W084_Ryoutou0.g1m
python -I tools/weapon/g1m_skinned.py ps2 767 extracted/port/weapon/g1m/W123_Getsuei0.g1m
python -I tools/weapon/g1t_write.py ps2:851 extracted/port/weapon/g1m/W063_Choukou0.g1t --png extracted/port/weapon/g1m/W063_Choukou0_tex.png
python -I tools/weapon/g1t_write.py ps2:864 extracted/port/weapon/g1m/W084_Ryoutou0.g1t --png extracted/port/weapon/g1m/W084_Ryoutou0_tex.png
python -I tools/weapon/g1t_write.py ps2:881 extracted/port/weapon/g1m/W123_Getsuei0.g1t --png extracted/port/weapon/g1m/W123_Getsuei0_tex.png
python -I tools/weapon/g1m_skinned.py banks 20 extracted/port/weapon/banks/20Choukou
python -I tools/weapon/g1m_skinned.py banks 27 extracted/port/weapon/banks/27Ryoutou
python -I tools/weapon/g1m_skinned.py banks 40 extracted/port/weapon/banks/40Getsuei
python -I tools/weapon/build_kits.py
```

All of it takes a few seconds of CPU.

## 1. PS2 skinned weapon vertices [high]

`ps2_wmodel.py` already read the skinned VIF layout. Each vertex is `ST(s, t, flags, k)` followed by k ≤ 2 influences `{N(nx, ny, nz, bone*4), P(x, y, z, w)}`. **The earlier reading of P was wrong.**

- Each influence stores its own position and normal **in that bone's rest frame, pre-multiplied by the weight**. The VU then sums `M_bone · (w·p, w)`.
- Proof: with the rest skeleton (`ps2_skel`, local = T·Rz·Ry·Rx), `world(bone_i) · (P_i / w_i)` gives the **same point for both influences on every 2-influence vertex of all nine models** (max disagreement 3.5e-6). The weighted normals also sum to unit length (error < 1e-3).
- That includes Yue Ying's rotated bones (bone 1 is −90° about y, bones 2 and 3 are ±80°), which also confirms the Rz·Ry·Rx order on weapon data.
- So the old "positions are model space" note and the PS2 bboxes in `weapons_hits_effects.md` §2.1 (taken from the first raw influence) were wrong for the skinned three. These are the corrected bind poses (PS2 frame):

| Model | Bind-pose bbox x / y / z | What it is |
|---|---|---|
| Zhang He 737 | −41.5…76.9 / ±17.6 / −13.5…5.8 | Claw. Bone 1 = the hand guard (x −41…−10), bone 2 = the blades (to x 77). |
| Ling Tong 750 | **−137.7…137.4** / ±3.4 / ±3.4 | **Extended** three-section staff: three 88-unit sections centred at −95, 0 and +95. It is not folded. |
| Yue Ying 767 | −24.1…51.3 / −8.3…4.0 / ±38.2 | Crossbow pointing along **+x** (bolt to x 51), with the bow arms along ±z. |

The bind pose is a modelling pose. The animations move the bones from frame 0 on: translation channels replace the rest offsets, and a type-0 channel is 0.0. At frame 0 of slot 0, from `posed_triangles` (PC frame, hand-bone units):

| Weapon | Pose | x | y | z | PS2 box (x0 + sx / y / z) |
|---|---|---|---|---|---|
| Zhang He | sec3 | −31.3…87.1 | ±17.6 | −18.3…13.5 | −15…77 / −20…20 / 0…15 |
| Zhang He | sec4 | −29.5…87.1 | −17.6…18.2 | −13.5…5.7 | same |
| Ling Tong | sec3 | −82.7…22.3 | −3.3…85.5 | −29.7…14.3 | −44…44 / ±3 / ±3 |
| Yue Ying | sec3 | −41.3…51.3 | −4.0…8.3 | ±9.0 | −6…51 / 2…4 / −3…3 |

Points to note:
- Zhang He's blade bone (rest −10.2) sits at translation 0 in almost every slot, so the idle tip is at about 87, 10 units past the box end at 77.
- Ling Tong's held section (bone 1) idles at x −25, which puts it at about −68…18. The other two sections fold up (y up to 85).
- Yue Ying's bolt tip is at the box end (51).

The box rows are PS2 data and identical on PC (`weapons_hits_effects.md` §1.2), so no adjustment is implied. The table only records what the models look like against them.

## 2. What the PC expects from a skinned weapon [high unless marked]

These checks come from the 55 stock multi-joint weapons, the shaders and the exe.

**Vertex format.** 44 B: `f32x3 POSITION, f32 BLENDWEIGHT, u8x4 BLENDINDICES, f32x3 NORMAL, u8x4n COLOR, f32x2 TEXCOORD`. The layout attributes are exactly those of all 15 stock one-layer 44-B files (W015–17, W093, W117, W156, W159, …).
- Submesh word 4 = 1, flags 0x35 (opaque) or 0x3D (alpha pass).
- Positions and normals are in **model space** (the bind pose).

**Blending.**
- The skinned path of the weapon vertex shader is ActionRSTD `0xC6C39137.vs_2_0.asm`.
- It computes `r1 = BLENDINDICES − (0,3,6,9)` and reads the matrix of influence n at `c(4+3n)[r1.n]`, which is `c4[index_n]`. So an index byte is the constant-register offset, **3 × palette position**.
- With `bSkin = (b0 false, b1 true)` it blends **`M[i0]·w0 + M[i1]·(1 − w0)`**: the second weight is implied. That settles the open question in `g1m_weapon.md` §6.
- `mL2W` holds 32 matrices, so a palette has at most 32 entries.
- Stock single-influence vertices are `(w 1.0, (3s,0,0,0))`; two influences are `(w0, (3s0, 3s1, 0, 0))`.
- Which `bSkin` combination the engine sets for word 4 = 1 was not traced. Every stock 44-B file uses word 4 = 1 with exactly this data [med].

**MM1G** is the inverse **rest** world matrix of the palette joint, stored transposed (row-vector: translation in floats 12–14).
- It matches the plain forward kinematics of SM1G (local = T·R(q), world = parent·local) to 1e-3 in **42 of 55** stock skinned files, including W123 with rotated joints.
- The 13 exceptions were **not investigated** in detail:
  - five have two-layer skeletons (W030, W031, W063, W087, W043);
  - in W117 the MM1G omits the root's 2.15 offset (its G1A sets the root to 0);
  - the others are W006–8, W180–182 and W156 (0.02).
- The converter does not depend on them: it writes MM1G = inverse rest world and checks it end to end (§4).
- Palette word 0 is the MM1G index. One MM1G entry may serve several palettes.

**SM1G.**
- Joints are parent-first, the index table is the identity, and layers = 1.
- The bytes between the index table and the joints are **u16 (joints − 1), zero-padded to 4**. That holds in all 74 one-layer stock files.

**FM1G.** `g1m_write.fm1g_counts()` gives it unchanged.

**Proof that the builder writes the stock format.** `g1m_skinned.py stock` extracts the mesh inputs of all **15 one-layer 44-B stock files** (vertices, strips, palettes, parts, lighting, joints and MM1G). `build_skinned()` then rebuilds them **byte-exact, 15 / 15**. The converter uses the same function.

**Weapon-object animation (G1A).**
- The banks are sec3/sec4 of the motion file (`docs/re/movesets.md`): object 0 plays sec0 `+0x14` from sec3, and object 1 plays `+0x18` from sec4 (`FUN_004e2330`, generic for every family).
- Every stock weapon bank is a **one-group** G1A, flags 0x21, that lists **every joint from 0** in ascending order. Joint 0 is a type-4 track at identity. Examples: 15Chousen and 38Shinki sec3 (11 joints), 40Getsuei and 52/53 sec4 (5), 02Shibai sec3/4 (25).
- G1A bone id → `SM1G.index[id]` → joint. Values are absolute local transforms (`g1a.md`).

**Select screen (`.bin2`).** Stock flexible weapons put weapon slot 0 into the `.bin2` (sec3 4,368 B in 15Chousen/38Shinki), with rec 0 `+0x14 = 0`. The stock 20/27/40 `.bin2` have `+0x14 = 0x1FF` and empty banks.

## 3. The conversion (`convert_ps2`, `convert_weapon_anim`)

**Skeleton.**
- Joint j = PS2 bone j, in the same order and with the same parents.
- local rot = `G·euler_to_quat(rest)·G⁻¹` = (qx, −qy, −qz, qw), local pos = (x, −y, −z), scale 1. All PS2 scales are 1, and the converter checks this.
- The root stays at the grip with identity rotation, like every stock weapon.

**Vertices.**
- Bind pose = `world(bone)·(P/w)`, then G. The normal is the normalised sum of `R_i·N_i`, then G.
- Vertices are welded on (pos, normal, uv, influences). Influences are sorted by weight, so w0 is the larger. Weights sum to 1 (checked).
- Triangles are oriented by the bind normals.
- The opaque/alpha split uses texture alpha < 0x80, and the greedy strips are built exactly as for rigid weapons (`g1m_weapon.md` §3).
- There is one palette per buffer: the joints that buffer uses, in joint order, with BLENDINDICES = 3 × position. There is one MM1G entry per used joint.

**Animation.**
- **PS2 animation bone a drives model bone a + 1.** This is the "bone + 1" evaluator mode (`ps2_anim.md`), and it is now **confirmed [high]** by Yue Ying's constant channels, which equal the rest values of model bones 1–4 exactly under +1:
  - anim 0 ry = −1.5708 = bone 1;
  - anim 1 tx = −1.749 = bone 2;
  - anim 2 tx = +1.749 = bone 3.
  - Under a, the root would be rotated −90° and the arm offsets would land on the wrong bones.
- Ling Tong's anim 0 (section A) idles at (−25, 0, 0) and holds the grip. Sections B and C fold into a triangle; see `extracted/port/weapon/g1m/silhouettes/g1m_W084_Ryoutou0_slot000_f0.png`.
- A channel missing from the blob takes the rest value; a type-0 channel is 0.0; bone 0 is never animated.
- Each frame becomes a quaternion (Rz·Ry·Rx), then G, and is written as type-4 tracks for **every** joint, joint 0 included at identity, as in stock.
- The curves are fitted with `ps2_to_g1a.build_g1a` (tolerances 1e-3 quaternion, 0.05 units). Duration = (nframes − 1)/60, as in the body port.

**Slot selection** is the same as the body port (`bonemap_common.ps2_bank`):
- set A (157 + k) sec3/sec4, then set B (222 + k), with B winning;
- then slots 60–63 from the 6-section files 270/312 + k, where sections 2+j feed sec3 and 4+j feed sec4.

## 4. Results

| Output (`extracted/port/weapon/g1m/`) | PS2 | Joints / palette | Verts PS2 → PC | Triangles | Submeshes | Bytes |
|---|---|---|---|---|---|---|
| W063_Choukou0.g1m / .g1t | 737 / 851 (128×32, opaque) | 3 / [1, 2] | 562 → 331 | 300 | 0x35 331 v / 709 idx | 16,996 |
| W084_Ryoutou0.g1m / .g1t | 750 / 864 (128×32, alpha) | 4 / [1, 2, 3] | 602 → 362 | 300 | 0x35 306 v / 621; 0x3D 56 v / 82 (28 tri) | 18,780 |
| W123_Getsuei0.g1m / .g1t | 767 / 881 (128×64, alpha) | 5 / [1, 2, 3, 4] | 600 → 341 | 296 | 0x35 269 v / 616; 0x3D 72 v / 106 (36 tri, bow string) | 18,004 |

The textures are 256×256 DXT5 with 7 mips (87,420 B). RGB PSNR is 36.7 / 40.0 / 37.4 dB.

| Bank (`extracted/port/weapon/banks/`) | Slots | Bytes | Bones |
|---|---|---|---|
| 20Choukou_sec3 / _sec4 | 169 / 169 | 416,352 / 403,568 | 0, 1, 2 |
| 27Ryoutou_sec3 | 161 | 1,060,656 | 0–3 |
| 40Getsuei_sec3 | 33 | 64,352 | 0–4 |

### Checks

**Structure** (`g1m_skinned.py validate`). All three pass, and so do the stock controls W093, W159 and W015. W156 fails only its authored bind, by 0.02. The checks are:
- reserialisation is byte-exact;
- chunk set as in stock;
- FM1G is derived;
- SM1G index, layer and gap rules hold;
- joints are parent-first and quaternions are unit length;
- every palette entry is valid, each MM1G = inverse rest world of its joint, and the MM1G count equals the joints used;
- the 44-B layout is identical to stock;
- weights are in (0, 1], index bytes are multiples of 3 within the palette, and normals are unit length;
- submesh words are 0x35/0x3D with skin 1, strip;
- **all triangles are front-facing, and 0 of 302 / 276 / 289 shared edges run in the same direction**.

**End-to-end skinning** (`g1m_skinned.py check`):
- For every slot and about 6 frames per slot, it evaluates the **PS2 VU equation** (PS2 animation through the PS2 evaluator rules, then `Σ M_i·(w_i·p_i, w_i)`, then G).
- It compares that with the **PC equation**: the written G1A decoded by `g1a.sample`, then FK over SM1G, then `Σ w·M_joint·MM1G·v` with w1 = 1 − w0, over the written G1M vertices.

| Weapon | Slots × frames | Vertices matched | Max error | Mean error |
|---|---|---|---|---|
| Zhang He (sec3 + sec4) | 338 slots, 2,262 frames | 331 / 331 | 0.24 | 0.007 |
| Ling Tong | 161 slots, 1,092 frames | 362 / 362 | 0.18 | 0.018 |
| Yue Ying | 33 slots, 199 frames | 341 / 341 | 0.11 | 0.001 |

Errors are in model units (about cm) and are the curve-fit tolerance. This proves that the files reproduce the PS2 weapon motion **under the PC skinning model above**. The model itself is supported independently by:
- the shader (the implied second weight and the index encoding);
- the stock MM1G (42 / 55 match) and the 15 / 15 stock rebuild;
- Yue Ying's constant channels (the bone + 1 mapping).

It was never run. The bone mapping and the skinning model appear on both sides of the check, so the check cannot catch an error in them.

**Banks.** All 532 G1As parse strictly and reserialise byte-exact. All are one group, flags 0x21, with ascending bone ids from 0 and type 4.

**Moveset references.** `ps2_tables_to_pc.py convert k` without `--standin-weapons` keeps the PS2 weapon refs:

| Character | Records with refs | Slots referenced | Bank |
|---|---|---|---|
| Zhang He | 240 | 169 | sec3 and sec4 |
| Ling Tong | 251 | 156 | sec3 |
| Yue Ying | 239 | 29 | sec3 |

**Every referenced slot exists in the banks**, and `build_container` reports no empty-slot reference. Those tables differ from the installed-candidate `extracted/port/moveset/NN_sec01.bin` **only** at +0x14/+0x18, and sec1 is identical.

**Silhouettes** are in `extracted/port/weapon/g1m/silhouettes/g1m_W0xx_*_bind.png` and `*_slotNNN_fN.png`.

**Durations.** Checked per sec0 record: the body clip (`+0x08`) against the weapon clip (`+0x14`/`+0x18`), each with its source set.
- **Zhang He** (10 references) and **Ling Tong** (6): the lengths differ, but every mismatched pair comes from the **same** PS2 container and set (for example B242 body 83 = 0.500 s, B242 sec3 83 = 0.667 s). The difference is in the PS2 data, not a set-mixing error in the conversion.
  - Slot 419 differs because the body port adds one frame there.
- **Yue Ying**: every mismatch (140 references, counting the slot-0 defaults) names one of her two **1-frame static weapon poses**, slot 0 or 12. Her PS2 records do this by design: the crossbow holds a pose while the body moves.

The engine clamps time to the duration, so the weapon holds its last pose [med].

## 5. Hit boxes, trails and element effects need nothing from the mesh [high]

The trails, the elemental/Musou glows and the bullet spawn points all use the WeaponModelData box in the weapon object's root frame. See `weapons_hits_effects.md` §7. The converted weapons keep joint 0 = grip, which equals the hand frame. So the PS2 box rows (already ported) line up with these meshes:
- Yue Ying's box is x −6…51, and the bolt tip idles at 51.3.
- Zhang He's idle blade tip (about 87) is past his box end (77), and Ling Tong's folding sections leave the box.
- Both are PS2 data, unchanged (§1 table).
- Exception: with `ps2_content=3` the DLL hit-tests Ling Tong's weapon joints 1, 2 and 3 (the three sections) as the PS2 does, so `W084` must keep them as joints 1–3. The DLL checks this before patching (`weapons_hits_effects.md` §9.6).

## 6. Kits (`extracted/port/weapon_kits/`, `MANIFEST.txt` has md5s)

| Kit | Contents (paths under `<Kit>/`) |
|---|---|
| MaChao, CaoPi, TaishiCi | `mods/action/weapon/model/W093_Bachou0 / W069_Souhi0 / W072_Taishiji0 .g1m + .g1t` (rigid, `g1m_weapon.md`) |
| ZhangHe | `mods/action/weapon/model/W063_Choukou0.g1m/.g1t`, `mods/action/unit/motion/20Choukou.bin` and `.bin2`, `banks/20Choukou_sec3`, `banks/20Choukou_sec4`, `tables/20_sec01_weapon.bin` |
| LingTong | the same for W084_Ryoutou0, 27Ryoutou, sec3 only |
| YueYing | the same for W123_Getsuei0, 40Getsuei, sec3 only. Her PC bow bank (sec4) is dropped, and `+0x18` is 0x1FF everywhere. |
| _tables | `mods/action/weapon/model/WeaponData.bin`, `WeaponModelData.bin` and `mods/action/unit/motion/BulletData.bin`: the **all-six** tables from `extracted/port/weapon/` |

**How the kit files are built.**
- The motion `.bin` combines `tables/NN_sec01_weapon.bin`, the animation port's `extracted/port/motion/NN<Name>_sec2` (as of 12-12) and the weapon banks.
- **If sec0/sec1 or sec2 is re-ported, rebuild it** with `build_kits.py`, or with `tools/moveset/build_container.py build <sec01> <dir>` with the bank directories.
- The `.bin2` is the stock select-screen file plus weapon slot 0, with rec 0 `+0x14` (and `+0x18` for Zhang He) set to 0. Its body idle is still the stock clone idle, which is a separate port item.

**Installing.** Copy `<Kit>/mods/*` into `<game>/mods/`. The six weapon files only affect their own family (`weapons_hits_effects.md` §2.3).
- The `_tables` WeaponData switches **all six** characters to their PS2 weapon objects. Install it only together with the ported movesets, or regenerate it for a subset with `port_weapon_tables.py --chars … --out …`.
- A converted flexible weapon **needs** its weapon-banked motion file. With the stand-in tables (`NN_sec01_standin.bin`, all 0x1FF), the weapon would sit in its bind pose; Ling Tong's would be a straight 276-unit staff.

**Observation on Ma Chao.**
- `DW6 PC/mods/action/weapon/model/W093_Bachou0.g1m` as installed on 12-12 20:58 is 28,652 B, md5 173b2fab…, byte-identical to `extracted/pc/action/weapon/model/W057_Kakouen0.g1m`. Its `.g1t` is identical to W057's too.
- The converted great sword is 14,840 B, md5 9c10c434….
- Whether a converter-written G1M has been seen in game depends on what was tested before that install.

## 7. Open items and in-game checks

1. **Load and draw.** Check that the loose skinned G1M and G1T load, and that the claws, staff and crossbow draw with the PS2 texture. Also check the alpha pass: Ling Tong's tassels and Yue Ying's bow string.
2. **Motion.**
   - Zhang He's claw blades slide and both hands animate (sec3 → object 0, sec4 → object 1).
   - Ling Tong's sections fold at idle and swing out in attacks.
   - Yue Ying's arms flex and the bolt slider moves.
   - A wrong bone mapping would show as limbs swapped or folded at the grip.
3. **Records without a weapon animation: defaulted to slot 0 in the kits.**
   - The moveset port restores 35–36 live records per character from the PC clone (0x1D–0x24, 0x2A–0x2E, 0x32–0x37, 0x54–0x5F, 0x12E, 0x133, …), with `+0x14`/`+0x18` = 0x1FF.
   - Stock Diao Chan and Zhen Ji point exactly these records at **weapon slot 0**, and leave 0x1FF only in 0x7E–0x80.
   - `build_kits.py` (`default_weapon_slot`) does the same in the kit tables: Zhang He 33 + 33 refs, Ling Tong 35, Yue Ying 36.
   - The engine's handling of 0x1FF (weapon object vtable+0x98) was not read [low]. With slot 0, the question no longer matters for these records.
4. **One mesh per clone slot:** variants 1–2 (738/739, 751/752, 768/769) show the variant-0 mesh (`weapons_hits_effects.md` §2.3).
5. **The `.bin2` select-screen body idle** is the PC clone's.
6. **Effects:** the PS2-only effect ids 294–309 are still missing (`weapons_hits_effects.md` §3). That is independent of the models.
