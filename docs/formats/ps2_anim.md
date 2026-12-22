# PS2 animation, skeleton and motion-set layout (SLUS-21774)

This covers the PS2 skeletal animation format (the blobs in sec2/3/4 of the motion containers and in the 6-section files), the skeleton block of the `PS2 ` model, how the motion entries are split between set A, set B and the 6-section files, and how PS2 sec0/sec1 differ from PC. Static analysis only: the data, plus a hand disassembly of the ELF (`extracted/ps2_disc/SLUS_217.74`) and of its VU0 microcode.

Confidence is marked **[high]**, **[med]** or **[low]**.

**Tools.** Both are standard library only; run them with `python -I`.

| Tool | What it does |
|---|---|
| [tools/anim/ps2_anim.py](../../tools/anim/ps2_anim.py) | Decoder and sampler. `info <entry> [slot]`, `scan [first last]`, `dump <entry> <slot> <model> <out.json>`, `check <entry> <slot> <model> [frame]` (forward kinematics). |
| [tools/anim/ps2_skel.py](../../tools/anim/ps2_skel.py) | Skeleton reader, Euler→quaternion conversion and forward kinematics. `ps2_skel.py <model entry> [--json out]`. |

**Output** in [extracted/anim/ps2/](../../extracted/anim/ps2/):
- `skel_0401_caocao.json` and `skel_0427_machao.json`.
- `anim_0226_slot000/001/002/005.json`, for Cao Cao set B.

Set A (161) is byte-identical to set B for slots 0, 1, 2 and 5. All 115 slots that both sets fill are identical.

## 1. Animation blob ("0x51" format) [high]

`ps2_anim.py scan` decodes **all 15,039 animation blobs** in entries 157–353 with no leftover bytes. Every multi-key track ends exactly at `nframes`.

```
u32 tag       0x51, constant in every blob (also the 12-track weapon blobs and the 8-track records at 1353+).
              It is not a bone count. The evaluator is handed blob+4 and never reads it.
u32 ntracks   0x8D = 141 for every officer body animation (12 for weapon objects)
u32 nframes   frame count. The time domain is [0, nframes].
track[ntracks], packed with no alignment; the blob is zero-padded to 16 bytes:
    u32 desc
        bits  0-7   bone index (model bone index, see §3)
        bits  8-12  channel: 0,1,2 = rotation x,y,z (radians); 3,4,5 = translation x,y,z
        bits 13-15  floats per key ("type"):
                      0 = no data, channel value = 0.0  (not the rest value)
                      1 = constant, 1 float
                      5 = cubic segment: f32 end, a, b, c, d
        bits 16-17  0
        bits 18-31  key count (1 for types 0 and 1)
    f32 data[type * count]
```

**Evaluation.** This is the per-bone evaluator at 0x153750 in the ELF. It is reached from 0x15118c via 0x1535d0. The same inner loop is copied at 0x152ec0, 0x153050 and 0x1531d0. A second path (0x1535f0 → 0x1538f0, 0x154430, 0x154330), probably for blending, was not read.

- t is clamped to ≥ 0.
- Segment search: walk the keys while `key.end <= t`. `start` is the previous key's end, or 0 for the first key.
- `u = (t - start) / (end - start)`, and the value is `((a·u + b)·u + c)·u + d`.

The code is literally:

```
mul.s u2; mul.s u3; mula.s u2*b; madda.s u3*a; madd.s u*c; add.s d
```

- Segments are fitted independently. Adjacent segments agree only to about 0.01 rad (median 0.012), so this is a lossy fit, not a C¹ spline.
- There is no upper clamp: at `t = nframes` the search runs past the last key. **Sample frames 0 … nframes−1.**

**Frame rate [high].** `nframes = PC G1A duration × 60 + 1` for every slot compared. For Cao Cao:

| Slot | PS2 nframes | PC duration |
|---|---|---|
| 0 | 81 | 1.333 s |
| 1 | 10 | 0.15 s |
| 2 | 18 | 0.283 s |
| 5 | 43 | 0.70 s |
| 14–17 | 41 | 0.667 s |
| 60 | 561 | 9.333 s |
| 61 | 81 | — |
| 62 | 681 | — |
| 63 | 81 | — |

The JSON uses fps = 60 and frames = nframes, sampled at t = 0 … nframes−1.

**What the officer body animations contain [high].**
- Bones 0–19 and 22–45 carry three rotation channels.
- Bones 0, 24 and 25 also carry translation, so there are 44 bones and 141 tracks.
- Bones 20 and 21, and the model-only bones 46 and 47, never have tracks.
- The evaluator writes channel 0–2 to bone+0/4/8 and channel 3–5 to bone+16/20/24, and ignores channel ≥ 6. **There is no scale animation.**

**Untracked bones keep their rest pose.**
- At load, the skeleton loader (0x1606f0) copies the rest Euler and position to bone+0/+16, and also to bone+64/+80.
- 0x153430 copies +64/+80 back before evaluation, which is a reset to rest.
- A tracked channel of type 0 is 0.0, not rest. In the data this occurs only on bone 0's rotation, whose rest value is 0 anyway.

**Evaluator options (not used for officers).** 0x153750 takes two flags from a per-model mode at `*(*(unit+124)+100)`:
- "bone index + 1" when the mode is 0, 2 or 3;
- "translation × 100" when the mode is 0.

The officer data fits neither: anim bone k matches model bone k (bone 1's rest is (π/2, 0, π/2) and the animation's bone-1 channel 2 is ≈ 1.556), and the root height is about −106 against a rest of −110.5. These flags are probably for horses or other model classes. [med]

## 2. Rotation representation [high]

**Absolute local Euler angles in radians.** The local matrix is

```
local = T(pos) · Rz(rz) · Ry(ry) · Rx(rx)        (column vectors: X is applied first)
world = parent_world · local
```

**Evidence: the VU0 microcode.** The skeleton loader builds the rest matrix with `VCALLMS 10`.
- VU0 address 10 jumps to the routine at VU0 address 364. The microcode comes from the MPG blocks at ELF file offsets 0x27de34 (addresses 0–255) and 0x27e63c (addresses 256–427).
- That routine stores the translation, calls the Euler subroutine at 313, and loads the translation into vf19 (= m[3]).
- The subroutine calls sin/cos once per angle and builds three column sets: Rz (vf13–15), Ry (vf9–11) and Rx (vf5–7). Each is the standard right-handed form, for example Rz columns (c,s,0), (−s,c,0), (0,0,1).
- It multiplies them as `(Rz·Ry)·Rx` into vf16–vf19, which are stored as bone+0x60…+0x9F.
- 0x152030 then computes world = `sceVu0MulMatrix(parent_world, local)` (0x113798).

The libvu0 `sceVu0RotMatrix` at 0x113d28 (Rx·Ry·Rz) is **not** the one used for bones.

**Sanity checks** (with `ps2_skel.world_positions`):
- The rest pose is an exact T-pose. Hands are at x = ±69, y = −148; feet are at y ≈ −7; mirror error is under 0.001.
- Z-first orders put the legs horizontal.
- Animated slot 0 has its feet at y ≈ −2 and the head above the hips.

**Axes and units.**
- −Y is up: the root rest is y = −110.5 and the head is at y ≈ −156.
- −Z is forward: the toes are at z ≈ −10, and the slot-1 root moves from z = −1 to −35.
- X is lateral.
- Units look like centimetres: the head joint is at about 1.56 m for Cao Cao.
- Inside each bone, local +X points along the bone, and bone lengths are stored in pos.x.

**Quaternion conversion** (`ps2_skel.euler_to_quat`): `q = qz(rz) ⊗ qy(ry) ⊗ qx(rx)` (Hamilton product, x,y,z,w). Checked against the matrix form to 1e-15.
- `rest_rot` is normalised to w ≥ 0.
- Animation frames keep the sign continuous with the previous frame. Bones that rest at rx ≈ ±π have w ≈ 0, so sign flips would otherwise appear.

**How firm the order is.** Data tests (rest T-pose, mirror symmetry, ground contact) rule out Z-first orders, but they cannot separate Rz·Ry·Rx from Ry·Rz·Rx. The choice between those two rests on the VU0 microcode reading alone. The PC comparison should arbitrate.

**JSON semantics.**
- `rot` is the **absolute local** rotation of the bone, the same space as `rest_rot`. It is not relative to rest.
- `pos` is the absolute local translation. `null` means use `rest_pos`.
- Bones without tracks are emitted with `"src":"rest"` and their rest rotation.

**Root motion [high].** It is carried by bone 0, channels 3–5, as an absolute position in model space:
- x/z is the horizontal travel;
- y is the pelvis height.

Bone 0's rotation is always type 0, i.e. identity. The game reads it separately:
- 0x152ec0 reads one channel of a given bone;
- 0x153050 reads bone 0, channels 3–5;
- 0x1531d0 reads bone 0, all channels, through a jump table.

These are presumably used for actor displacement.

**Weapon-object animations.** These are in sec3/sec4 of the motion containers and in sections 2–5 of the 6-section files. They have 12 tracks: bones 0–1 × 6 channels, i.e. 2 weapon bones with translation. Example: Zhang He 290 sec2–5, 280/101 frames, matching body sections 0–1.

**Entries 1353–1434** are also `0x51` blobs, with 8 tracks. Their purpose is unknown; possibly camera or prop animations. [low]

## 3. Skeleton (`PS2 ` model) [high for the layout, med for the model ids]

The layout below is confirmed by the loader at 0x1606f0, which reads `u32 n|n<<16`, the parents, and 9 floats per bone. It skips the scale floats.

```
+0x00 "PS2 "   +0x04 u32 0x10   +0x08 u32 offset after the skeleton (0x860 for 48 bones)   +0x0C 0
+0x10 u16 n, u16 n
+0x14 s32 parent[n]        (-1 = root; parents always precede children)
      s32 unknown[n]       (all -1 in Cao Cao and Ma Chao)
      n × {f32 rot x,y,z (rad, same Euler convention); f32 scale x,y,z (all 1.0); f32 pos x,y,z}
```

There are **no bone names** in the file, so `name` is null.

**Bone counts.**

| Model | Entry | Bones |
|---|---|---|
| Cao Cao | 401 | **48** |
| Ma Chao | 427 | **47** |
| Officers 397–437 overall | | 46–51 |

Bones 0–45 are a shared body rig with identical topology. The extra bones (46+) are per-character attachments. For Cao Cao:
- bone 46 is parented to bone 10, at pos (−91, 28);
- bone 47 is parented to bone 1, at pos (72.6, −16).

Ma Chao has only one extra bone, 46, parented to bone 1.

The shared rig, with names inferred from rest positions and topology (left/right are ordered as stored: the even bone is at x < 0):

| Bone | Parent | Guess | Bone | Parent | Guess |
|---|---|---|---|---|---|
| 0 | – | root (pos = height, root motion) | 22/23 | 18/19 | hand |
| 1 | 0 | hips | 24/25 | 22/23 | weapon attach (animated translation) |
| 2/3 | 1 | thigh | 26/27 → 28/29 | 22/23 | thumb 1→2 |
| 4/5 | 2/3 | shin (44.4) | 30/31 → 32/33 | 22/23 | finger A 1→2 |
| 6/7 | 4/5 | foot (44.4) | 34/35 → 36/37 | 22/23 | finger B 1→2 |
| 8/9 | 6/7 | toe | 38/39 → 40/41 | 22/23 | finger C 1→2 |
| 10 | 0 | spine | 42/43 → 44/45 | 22/23 | finger D 1→2 |
| 11 | 10 | chest (14.2) | 20/21 | 18/19 | zero-length forearm helper, never animated |
| 12 | 11 | neck (23.6) | | | |
| 13 | 12 | head | | | |
| 14/15 | 11 | clavicle | | | |
| 16/17 | 14/15 | upper arm | | | |
| 18/19 | 16/17 | forearm (26.45) | | | |

**Model id = 397 + k: high for k = 0–16, medium for clones.**

The test is forward kinematics of set-B slot 0, frame 0 on model 397+k against 397+k±1:
- For 15 of k = 0–16, model 397+k puts the lowest toe at y = −1.4 … −2.6, the same as Cao Cao.
- The neighbouring models miss by 1.5–25.
- Diao Chan (k = 15) gives −4.5.
- The six new characters give Cao Pi −2.0, Taishi Ci −1.7, Ling Tong −1.4, Ma Chao −1.5, Zhang He −6.5 and Yue Ying −5.6.

Relative heights (root rest y) agree:
- tallest: Lu Bu 413 (−134.4) and Guan Yu 408 (−134.1);
- shortest: Pang Tong 431 (−96.3), Dong Zhuo 432 (−98.9) and Xiao Qiao 436 (−100.8);
- the female officers (404, 412, 435, 437) are 104–108.

Clones share animation data across models of different heights, so the test is weaker for them.

## 4. Set A vs set B, and where the player-only animations are [high]

**ELF loader** (0x358ec0 and its copy at 0x35a784):

```
if (set_id equals one of the two current-player character bytes at mgr+65/+66):   // 0x358e88 loop
    if (*s2 != 0 && set_id < 48)  entry = 222 + set_id   // set B, cache key set_id+65
    else                          entry = 157 + set_id   // set A
```

The word at `*s2` was not traced (it is probably a "player model loaded" flag). The path for non-player units is outside the block that was read; it presumably loads 157 + set_id. [med-high]

So:
- **set B is the moveset of a character a human is playing.**
- **set A is the NPC/AI copy.**

This is the PS2 version of PC's "skip slots 0x0E–0x11 and 0x3C–0x3F unless the set is a player's".

The generals (41–46) are byte-identical in A and B. Set 47, `General_Fan` (= Xiao Qiao), differs.

**Filled sec2 slots.** The pattern is the same for all 41 officers. The 115-odd slots in both sets are byte-identical.

| | Slots |
|---|---|
| Only in A (NPC) | 7–10, 18–21, 59, 90, 419 |
| Only in B (player) | **14–17** (player-only), 70, 106/107/110/111/114/115, extra normal and charge attacks in 326–338, Musou 345/347, 367/372, and for some characters 448–463 |
| Diao Chan / Zhen Ji, Sima Yi | B also adds 64–83 |

**The 6-section files are the other player-only slots, 0x3C–0x3F.**

| PC slots | Entry for set k | Rule in the ELF | Notes |
|---|---|---|---|
| **60/61** | **270 + k** | 0x359b70: k < 42, else 311 | sec0 = slot 60, sec1 = slot 61. sec2/3 and sec4/5 are the matching weapon-object A/B animations for flexible weapons. |
| **62/63** | **312 + k** | 0x359ab0: k < 42, else 353 | Same layout |

Frame counts match PC for every shared k. For example, k = 4 gives 561/81 and 681/81, and k = 33 gives 371/91 and 500/81.

**Census correction:** the ranges are 270–311 and 312–353, 42 entries each. Entries 311 and 353 serve set 41+ (`General_Fan`).

Slots 60–63 are long sequences (5–11 s), probably victory or Musou-finish sequences. On PS2 their sec0 records are cleared in both A and B, so they are driven outside the action table.

**PC slots with no PS2 source:** 50, 52–55, 85, 87 and 88. They are not in A, B, 270–353 or 355, and their sec0 records are cleared on PS2.

**PS2 pattern data (354 and 355).**
- 354 is `PtnData` with the PC layout: 12 groups × 56 slots, 9 variants, 65 sets.
- Only groups 1–3 are populated:
  - group 1: slots 42–46 and 91–95;
  - group 2: slots 256–319;
  - group 3: slots 116 and 117.
- Each of these groups has a single variant, labelled 10. Every set except 35 and 39 uses it.
- 355 holds those shared animations as three `0x51` banks of 10, 55 and 2.
- Groups 4–11, the clone-family weapon groups on PC, are empty.

So on PS2 **every officer, including the clones, carries its own weapon moveset** in A/B. Only hit reactions and other common slots are shared. The six new characters can keep PC's groups 0–3 rows for those slots.

**Files needed for each new character** (k = PC slot):

| Character | k | Set B (player) | Set A (NPC-only slots) | 60/61 | 62/63 | .bin2 | Model |
|---|---|---|---|---|---|---|---|
| Zhang He | 20 | 242 (sec3/4 claw banks 0x115c0/0x10cf0) | 177 | 290 (+ weapon anims) | 332 (+ weapon) | 376 | 417 |
| Cao Pi | 22 | 244 | 179 | 292 | 334 | 378 | 419 |
| Taishi Ci | 23 | 245 | 180 | 293 | 335 | 379 | 420 |
| Ling Tong | 27 | 249 (sec3 0x2fce0) | 184 | 297 (+ weapon) | 339 (+ weapon) | 383 | 424 |
| Ma Chao | 30 | 252 | 187 | 300 | 342 | 386 | 427 |
| Yue Ying | 40 | 262 (sec3 0x24d0) | 197 | 310 (+ weapon) | 352 | 396 | 437 |

A PC file has to hold everything in one bank: B ∪ A-only slots in sec2/3/4, plus slots 60–63 from the 6-section files.

## 5. PS2 sec0/sec1 vs PC, shared characters 0–16 [high for the counts, med for the interpretation]

Reproduce the tables with `python -I tools/anim/ps2_tables.py`. Records are 0x40 bytes.

**A and B sec0 conflict where both define a record.**
- 233 records differ, mostly at +0x08 (animation slot) and +0x14/+0x18 (weapon-object slots).
- B points at B-only animations; A points at A-only ones.

**Merge rule:** use B, fall back to A where B is cleared.

**Merged A+B sec0 vs PC** (17 × 512 = 8,704 records):

| Class | Records | Meaning |
|---|---|---|
| identical | 7,148 (82%) | |
| both cleared, sentinel bytes differ | ~453 | e.g. +0x1C/+0x1E `0x00FF` (PC) vs `0xFFFF` (PS2); harmless |
| cleared on PS2, defined on PC | 423 | slots 0x1D–0x24, 0x32, 0x34–0x37, 0x3C–0x3F (60–63, handled outside sec0 on PS2), 0x54–0x5A, 0x12E, 0x133, 0x1A5 |
| PS2-only | 2 | Zhou Yu 458/459 |
| both defined, differ | 678 | see below |

**The 678 "differ" records:**

| Fields | Records | What |
|---|---|---|
| +0x24…+0x33 only (timed cue id/frame pairs) | 406 | **systematic id remap**, see below |
| +0x14 only | 240 | Zhao Yun (10): weapon-object A slot `0x1FF` (PC) vs `0` (PS2). On PS2 the record points at a real weapon animation: B sec3 has slots 0, 341 and 343. |
| cues + +0x14 | 24 | both of the above |
| +0x08 / +0x0C / +0x18 | 8 | a handful of slot or next-action changes |

**The cue table is a remap that cannot be inverted.** The map below compares the cue ids position by position, PS2 → PC, with counts. PS2 also inserts cues (0x24 after 0x23), which shifts later positions. The frame halves were not compared. The counts are therefore approximate; the direction of the finding is not.

| PS2 id | PC id(s) |
|---|---|
| 0x23 | 0x37 (136), 0x3F (98) |
| 0x0A | 0x0B (35), 0x0C (34) |
| 0x24 | none on PC (73 records where PC has 0xFF) |
| 0xC3 | none on PC (17) |
| 0xFF (removed) | 0x50 (47), 0x4F (40), 0xEE (34), 0xE8 (34), 0xF1 (19), 0xE9, 0xF0 |

This is the effect/sound cue space: PS2 has fewer effects (`KSEF`), so several PC ids collapse into one PS2 id, and some PC-only effects are dropped. These are not balance changes.

**sec1 B vs PC** (3,264 records): 139 differ.

| Change | Records | What |
|---|---|---|
| Only byte +0x30 | 63 | The timed-event type becomes 0xFF (event removed). Slots 0x198/0x199 for all 17 characters, plus 0x187, 0x194, 0x19A and others. |
| Only byte +0x02 | 28 | A flag byte, `0x08` → `0x00`; 0x1A4/0x1A5 for 16 characters |
| Real attack-parameter changes | 48 | +0x0C…+0x2E: Zhang Liao 0x17A; Zhou Yu 0x15E/0x161/0x17F/0x1CA/0x1CB; Sun Shang Xiang 0x160/0x17F/0x194/0x1A6–0x1A8; and single bytes elsewhere. These may be tuning or behaviour changes. |

**Verdict for Ma Chao: not a drop-in [med-high].** PS2 Ma Chao's sec0/sec1 can be used as the base, but they need four kinds of change:

1. Merge A into B.
2. Remap the cue ids at +0x24…+0x33 to PC ids. Where the map is ambiguous (0x23 → 0x37 or 0x3F, 0x0A → 0x0B or 0x0C), take the id from the PC record with the same slot in a PC moveset that shares the cue. Otherwise use 0xFF.
3. Restore the sec1 +0x30 events and the +0x02 flag from a PC template, e.g. 0x198/0x199, which is the same for all PC officers.
4. Re-enable the sec0 records for slots 60–63 (and 0x1D–0x24 and others if their animations are supplied). Use a PC record as the template.

Everything else (flags, next-action, blend, combo parents, level gates) is byte-identical to PC for the shared characters. This suggests that the PS2-exclusive tables are in PC format and differ only in these systematic ways.

## 6. Notes for the PC comparison

- The PS2 rig has 46 body bones. PC `04Sousou` uses bone ids up to 127, so expect a many-to-one mapping.
- The PS2 bone order is parent-first and stable across officers. Match by topology and by rest world position (`ps2_skel.py <model>` prints them), not by index.
- To compare poses across rigs, compare world-space joint positions or world rotations relative to rest. The two rigs' local bone axes almost certainly differ: on PS2, local +X runs along the bone.

## 7. Open questions

- The meaning of the 8-track `0x51` records at 1353–1434.
- What the NPC-only slots 7–10 and 18–21 are (1.0 s each on PC), and 59, 90 and 419.
- Which models set the "bone + 1" and "translation × 100" evaluator modes.
- How the ELF triggers slots 60–63 (the callers of 0x359ab0 and 0x359b70) was not traced.
