# G1A animations (version 0024) and the G1M skeleton (SM1G 0013) in DW6 PC

These formats were decoded by static analysis of the PC data under `extracted/pc/` and the exe (`extracted/re/DW6_WIN.exe.decomp.c`). The game was never run. Function names are Ghidra's `FUN_<va>`. Confidence is marked **[proven]**, **[high]**, **[med]** or **[low]**:

- **[proven]**: the exe code was read, and/or the property holds on every file checked.
- **[high]**: a strong inference that the data supports without exception.

Tools (standard library only; run with `python -I`):

| Tool | Purpose |
|---|---|
| `tools/anim/g1a.py` | `parse()`, `write()`, `sample()`, `sample_frames()`, `to_json()`, `from_samples()`. CLI: `roundtrip`, `info`, `dump`, `check`. |
| `tools/anim/g1m_skel.py` | SM1G parser, world-space rest pose, JSON dump, and `cmp` of two skeletons. |
| `extracted/anim/pc/` | Intermediate JSON. Cao Cao (`04Sousou.bin`) sec2 slots 0, 1, 2 and 5; the `P04_Sousou` and `N30_Bachou` skeletons. |

## Results at a glance

- **Round-trip [proven]:** `write(parse(x)) == x` byte for byte for all **339** G1As in `04Sousou.bin` and `10Chouun.bin`. It also holds for all **6,503** G1A blobs in every PC motion file, `PtnMotion*` included.
  - `write()` recomputes every offset, size, padding byte and the `+0x08`/`+0x14` fields from the semantic content alone. Floats are kept as raw bits, which preserves -0.0 and denormals.
  - So the stock files use exactly the canonical layout below, with no sharing or reordering beyond the group-1 track sharing described later.
- **Spline semantics [proven]:**
  - The exe code was read (`FUN_00669b40`, `FUN_00669a90`).
  - On the 164,411 segments of the two files, the curve is continuous across knots (max jump 0.0088).
  - Quaternion norms at the knots are within 0.009 of 1, and the engine renormalises.
  - Every curve's last key time equals the duration exactly.
- **No quantisation in 0024 [proven]:** keys are raw f32 cubic coefficients plus f32 times. There are no quantised quaternions and no packed key types; those belong to later G1A versions.
- **Skeleton [proven]:** G1A bone id → `SM1G.index[id]` → joint. Both models use an identity table.
  - Cao Cao has 134 joints (128 base + 2 extra layers of 3).
  - Ma Chao has 128 joints.

## 1. G1A file layout

Everything is little-endian. Offsets are in bytes from the start of the G1A unless noted.

### Header (0x20 bytes) [proven]

| Off | Type | Value in DW6 | Meaning |
|---|---|---|---|
| 0x00 | char[4] | `_A1G` | Magic. The loader `FUN_00664aa0` compares the u32 with 0x4731415F. |
| 0x04 | char[4] | `2400` | Version. The loader compares the u32 with 0x30303432. |
| 0x08 | u32 | size/16 | File size in 16-byte units. The loader reads `size*16 - 0x30` more bytes after the first 0x30. |
| 0x0C | u8 | 0 | Unknown; always 0. |
| 0x0D | u8 | **0x21** | Flags, from `FUN_00668120`:<br>• **0x20**: rotations are quaternions (selects the quaternion-only matrix path).<br>• **0x10**: scale is used.<br>• 0x01: unknown.<br>All 6,503 files have 0x21. **Copy 0x21.** |
| 0x0E | u8 | 2 (body) / 1 | **Group count.** Body animations have 2; weapon-object and similar animations have 1. |
| 0x0F | u8 | 0 | Unknown; 0. |
| 0x10 | f32 | seconds | **Duration.** The loader rejects `duration - DAT_00724B60 < 0`; that double is about 1.19e-5. The samplers clamp t to [0, duration]. |
| 0x14 | u32 | /16 | Start of the key-data area, in 16-byte units from the file start. Written but not needed by the sampler. |
| 0x18 | u32 ×2 | 0 | Run-time scratch: the loader stores a self pointer at +0x18. |
| 0x20 | u32[ngroups] | | **Group offset table.** Group g starts at `(u32[0x20+4g] + 2) * 16` (`FUN_00667c20`). The table is padded with zeros to 16 bytes, so groups start at 0x30 when there are 4 or fewer. |

**There is no frame-rate field.** Times are in **seconds** (f32).

- All 4,830,880 key times in the 5,684 PC body animations sit on the **1/60 s grid**: the worst deviation is 2.7e-5 frame.
- 2.3 M of them fall on odd frames, so the animations were authored at 60 fps, not 30.
- The game runs a fixed 60 Hz tick; see `docs/re/framerate.md`.

### Group (bone list) [proven]

```
u16 count
u16 max_bone_id                 // = max(bone ids in this group); 0 if empty
{ u32 bone_id; u32 track_off } [count]     // track_off: 16-byte units, relative to the group start
pad to 16
```

- **The engine samples by group index.** The index comes from the ksg2 motion command list (ops 0x0F/0x10/0x11 → `FUN_00667ef0`/`FUN_00667d50`/`FUN_00667c20`; also `FUN_00668120`).
- For each entry it does: `if (bone_id < skel.index_count && (j = skel.index[bone_id]) >= 0)`, then evaluates the track into joint j's local pose.
- **Group 0** lists every animated bone, in ascending id order.
- **Group 1** (body animations only) is a fixed subset, and **its entries point at the same track descriptors as group 0** [proven on all 5,684 two-group files].
  - The usual set is the 20 bones 1, 2, 5, 6, 11, 12, 19–26, 31, 32 and 39–42. That is root/hips, pelvis, thighs, shins, spine, chest, neck, head, clavicles, upper arms, forearms and hands: the core body without fingers, feet, face or accessories.
  - Across all files there are 7 distinct group-1 sets; the 20-bone set covers 5,541 files.
  - Who requests group 1 was **not traced**. A LOD or reduced-body evaluation is the likely use [low].

### Track descriptor [proven]

```
u32 type
{ u32 key_count; u32 key_off } [ncurves(type)]   // key_off: 16-byte units, relative to the descriptor start
pad to 16
```

Track types come from the `switch` in `FUN_00666270`. The curve order is the order of the curves in the record:

| type | curves | contents | rotation |
|---|---|---|---|
| 0 | 0 | no animation: the rest pose is used | – |
| 1 | 3 | rot (euler xyz) | euler; the caller builds the matrix with `FUN_0048ec80`/`FUN_0048b0e0` |
| **2** | 4 | rot quat x, y, z, w | quaternion, **normalised** (`FUN_0048e910`) |
| 3 | 6 | rot euler xyz, pos xyz | euler |
| **4** | 7 | rot quat xyzw, pos xyz | quaternion, normalised |
| 5 | 9 | scale xyz, rot euler xyz, pos xyz | euler |
| 6 | 10 | scale xyz, rot quat xyzw, pos xyz | quaternion, normalised |
| 0x65/0x66 | 8/9 | non-skeletal channels (`FUN_006666e0`; probably camera or light) | – |

- **DW6 only ever uses types 2 and 4:** 421,857 type-2 tracks and 52,273 type-4 tracks across all PC motions.
- In Cao Cao's 163 sec2 animations, only **bones 1, 41, 42, 93 and 94** carry position (type 4). Every other bone is rotation-only and keeps the model's rest translation.

### Curve (one scalar channel) [proven]

```
{ f32 a, b, c, d } [key_count]        // one cubic per segment
f32 end_time[key_count]               // seconds, ascending; the last one = duration
pad to 16
```

To evaluate at time t (`FUN_00669b40` + `FUN_00669a90`):

1. Find `k` = the first index with `end_time[k] > t`. This is a binary search that advances while `time <= t`.
   - It was confirmed in the disassembly at 0x669A90: `fld [p]; fcomp st(1); fnstsw; test ah,0x41; jp`, which increments p when `*p <= t`.
2. Compute `t0 = (k == 0) ? 0 : end_time[k-1]`.
3. Compute `u = (t - t0) / (end_time[k] - t0)`, so u is in [0, 1).
4. The value is `((a*u + b)*u + c)*u + d`.

Note that **u is normalised per segment**, d is the value at the segment start, and `a+b+c+d` is the value at the segment end. A constant channel is a single key `(0, 0, 0, value)` with time = duration.

**Endpoint quirk [proven from code; effect in game unknown]:**

- Stock files put the last end time exactly at the duration, and the callers clamp t to at most the duration.
- At exactly `t == duration`, the search therefore runs one past the curve: it reads the time block as "key[n]".
- The game presumably never samples exactly there; for example, it switches action first.
- `g1a.sample()` instead returns the end of the last segment (`a+b+c+d`). The inclusive last JSON frame is therefore the analytic end value, not the engine's out-of-range read.
- Converters should still put the last time at the duration, as the stock files do.

### Canonical file order [proven by round-trip]

1. The header.
2. The group-offset table (padded to 16).
3. The groups, in order.
4. The track descriptors, in group-0 entry order. Group 1 adds no descriptors of its own.
5. The key-data area (`+0x14` points here).
6. Each track's curves, in descriptor order. All blocks are 16-aligned.

`+0x08` = total size / 16.

### Pose semantics [proven]

- **Rotations and positions are absolute local values, not deltas from the rest pose.**
  - `FUN_00666270` writes the sampled quaternion and position straight into the joint's local (scale, rot, pos) slot. It takes the rest values (`skeleton bones + j*0x30`) only for channels the type lacks.
  - In the data, positions: Cao Cao's idle hips (bone 1) have pos.y ≈ 106.45, against a rest of 110.53.
  - In the data, rotations at slot 0, frame 0, against the rest pose:

    | Bone | Animated | Rest |
    |---|---|---|
    | 2 | (0.296, -0.287, -0.640, 0.648) | (0.5, -0.5, -0.5, 0.5) |
    | 19 | (0.621, 0.651, 0.299, 0.317) | (0.5, 0.5, 0.5, 0.5) |
    | 23 | (-0.521, 0.490, 0.483, 0.504) | (-0.542, 0.455, 0.455, 0.542) |

    These are rest-like bases and not near identity, as deltas would be.
- **Bones not listed [med]:**
  - Op 9 of the motion program (`FUN_00667190`) builds the local matrix of every base joint from a 0x30-per-joint (scale, rot, pos) array; called with a skeleton entry, that array is the SM1G rest data.
  - The G1A samplers (`FUN_00668120` etc.) then overwrite only the joints they list.
  - So unlisted joints show the rest pose, assuming op 9 runs before sampling each frame. The program order was not traced.
- **SM1G `+0x10` bit 0** (value 1 in both models) selects the scale-aware matrix builder (`FUN_004ecb00`) in `FUN_00667190` and `FUN_00668120`. Without it, the quaternion + translation builder `FUN_004dc810` is used.
- **Matrix convention:**
  - `FUN_004dc810` builds a D3D row-vector matrix from (x, y, z, w) + pos, i.e. `local = R(q)·T`, `world = local · parent`.
  - That equals the usual column form `world = parent ∘ local`, with `q` applied as `q v q⁻¹`. `g1m_skel.world()` uses it and gives a sensible rest pose: feet at y≈2, head ≈ 156–166, arms ±80 along x.
  - The world is Y-up, in centimetre-like units.
- **Quaternions:** the stored components need not be unit length; the engine normalises after evaluating. `g1a.sample()` returns normalised quaternions.

## 2. Sampler and intermediate JSON

`g1a.sample(g, t, group=0)` returns `{bone_id: Pose(rot=(x,y,z,w) | None, euler, pos | None, scale | None)}`. It reproduces the engine's clamp, key search and cubic.

The JSON produced by `python -I tools/anim/g1a.py dump <motion.bin> <sec> <slot> <out.json> [fps]`:

```json
{"fps": 60, "frames": N, "duration": D,
 "frame_times": "i/fps for i in 0..frames-1 (last = duration)",
 "rotation_space": "absolute local (replaces rest rotation; not relative to rest)",
 "quat_order": "xyzw", "groups": [[...], [...]],
 "tracks": [{"bone": id, "type": 2|4, "rot": [[x,y,z,w] per frame], "pos": [[x,y,z] per frame] | null}]}
```

- **Frame convention (inclusive endpoint):** `frames = round(duration*60) + 1`, with t = i/60. Slot 0 (1.3333 s) gives 81 frames; slot 1 (0.15 s) gives 10.
- `pos: null` means the engine uses the rest position from the skeleton.
- Bones that do not appear in `tracks` stay at their rest pose.

Files:

- `extracted/anim/pc/04Sousou_sec2_slot{0,1,2,5}.json`: 83 tracks each, from group 0.
- `extracted/anim/pc/P04_Sousou_skel.json`, `N30_Bachou_skel.json`, in the format `{"bones":[{"id","parent","name":null,"rest_rot":[x,y,z,w],"rest_pos":[x,y,z],"rest_scale"}], "g1a_id_to_joint": [...], "base_joints", "layer_last"}`. They come from the first SM1G chunk.
- G1M has **no bone names** (no string table was found), so `name` is null.

## 3. G1M skeleton (`SM1G`, version `1300`)

**G1M container [proven]:**

- Header: `"_M1G" "2300"`, u32 file size, u32 first-chunk offset (0x18), u32 0, u32 chunk count.
- Each chunk is `char[4] magic, char[4] version, u32 size` (the size includes this header).
- The loader is `FUN_00665f00`. It checks for magic 0x47314D5F and version 0x30303332, then dispatches on the chunk magic; the skeleton chunk goes to `FUN_00663fd0`.

`P04_Sousou.g1m` holds the chunks FM1G, SM1G, SM1G, MM1G, GM1G, LLOC and ONUN.

- **There are two SM1G chunks.** They are identical apart from float noise: at most 7.5e-8 for P04 and 9.6e-14 for N30.
- The loader keeps an array of skeletons; the sampler picks one by an index in the model object.
- The dumps use the first chunk.

SM1G body, offsets from the chunk start [high; the field roles are confirmed by `FUN_00663fd0` and `FUN_00667c20`]:

| Off | Type | P04 | N30 | Meaning |
|---|---|---|---|---|
| 0x0C | u32 | 0x130 | 0x120 | offset of the bone array |
| 0x10 | u32 | 1 | 1 | flags; bit 0 = use scale in the local matrices (`FUN_00667190`, `FUN_00668120`) |
| 0x14 | u16 | 134 | 128 | joint count (size of the pose array: `memcpy(jc*0x30)` in `FUN_00687160`) |
| 0x16 | u16 | 134 | 128 | joint-index count. **A G1A bone id must be < this.** |
| 0x18 | u16 | 3 | 1 | layer count L |
| 0x1A | u16 | 0 | 0 | run time: base joints = `jc - Σ_{i≥1}(1 + layer_last[i])` = 128 for both |
| 0x1C | u16[index_count] | identity | identity | **G1A bone id → joint index** (0xFFFF = none) |
| … | u16[L] | 127, 2, 2 | 127 | layer_last (last index per layer) |
| bone_off | 0x30 × jc | | | `f32 scale[3]; i32 parent (-1 = root); f32 rot[4] (x,y,z,w); f32 pos[3]; f32 1.0` |

Parents always precede their children. **The G1A bone id is the joint number in both models**, because the index tables are identity.

In Cao Cao's skeleton:

- Joints 128–133 are the two extra 3-joint layers, children of the head (22). They are probably physics or accessory chains driven by the ONUN chunk [low].
- No G1A in `04Sousou` addresses an id above 127.

## 4. Ma Chao (`N30_Bachou`) vs Cao Cao (`P04_Sousou`) [proven for the numbers]

- **Bone count:** N30 has 128 joints; P04 has 128 + 6 layer joints. The index count is 128 against 134, so every id that Cao Cao's animations use (≤ 127) is valid on N30.
- **Order and topology:** joints 0–88, 93, 94 and 97–127 have the **same parents and the same rest rotations** (within float noise). Only the proportions differ: Ma Chao is about 6 % larger, with hips 117.6 against 110.5 and thigh 47.2 against 44.4.
- **Ids 89–92 (and probably 95/96) are per-model accessory slots, not the same bones:**
  - N30's 89/90 (parents 23/24, rot (0.703, 0.074, 0.049, 0.705)) are P04's **91/92**, scaled by 1.064.
  - P04's 89/90 (parents 23/24) and N30's 91/92 (parents 25/26) have no counterpart in the other model.
  - Ids 95/96 have the same parents and rotations in both models, but their positions differ by 6.4 units, so they are probably also model-specific.
- **Animation coverage:** Cao Cao's own sec2 animations **never animate 89–92 or 95–96**, nor 0, 73–75, 77–82, 84–88, 97–102, 109–126 or any id ≥ 128.
  - Across all 5,684 PC body animations, however, 89–92 and 95/96 *are* animated (479–2,239 files each). The only ids below 128 that are never animated anywhere are 125 and 126.
  - Animations authored for one model's accessory slots therefore drive different bones on another model.
  - **Converter rule:** emit 89–92 and 95/96 only when the source and target models agree on them; otherwise leave them out so that they stay at the rest pose.

**Verdict: one moveset can drive the other model.**

- The core bone order and hierarchy are identical.
- Cao Cao's animations are rotation-only, apart from bones 1, 41, 42, 93 and 94, so Ma Chao keeps his own bone lengths.
- Cao Cao's animations do not touch the mismatched accessory ids.
- The game already shares animations across models: PtnMotion variants are used by many officer models.

Caveats [med]:

- The hips translation (bone 1) is absolute. Cao Cao's ≈106 hip height on Ma Chao's longer legs pushes the feet roughly 6–7 units into the ground in crouched poses. The animation may need scaling by 117.6/110.5 if it shows.
- The bone 41/42 positions (hand tip / weapon attach) are also Cao Cao's.

## 5. Writing a G1A from dense per-frame samples (converter recipe)

`g1a.from_samples(duration, fps, tracks, groups, flags=0x21, tol_rot=0, tol_pos=0)` implements this; `write()` serialises the result.

1. **Header:**
   - magic `_A1G`, version `2400`, `+0x0C = 0`, `+0x0D = 0x21`;
   - `+0x0E` = number of groups;
   - `+0x10` = duration in seconds (f32, > 0);
   - `+0x08` and `+0x14` are computed by `write()`.
   - No fps field: a converter expresses its frame rate only through key times (seconds).
2. **Groups:**
   - group 0 = all animated bones in ascending id order;
   - **for body animations, also emit group 1** with the stock 20-bone set (1, 2, 5, 6, 11, 12, 19–26, 31, 32, 39–42), pointing at the same tracks. Every stock body animation has it, and the code that picks group 1 was not traced, so omitting it is a risk.
   - Ids must be < the target model's index count (128 for N30).
   - Bones left out most likely show their rest pose [med; see section 1, "Bones not listed"].
   - Respect the accessory-slot rule in section 4.
   - `from_samples` sorts tracks by id and raises if a group lists a bone without a track. `g1a.STOCK_GROUP1` holds the 20-bone set.
3. **Tracks:**
   - type **2** (quaternion) for rotation-only bones;
   - type **4** (quaternion + position) where the source animates translation, at least the root/hips (bone 1);
   - quaternions in (x, y, z, w), absolute local, made hemisphere-continuous between frames. They need not be unit length, because the engine normalises.
4. **Keys: `from_samples` writes cubic segments when a tolerance is given** (since 2026-12-26), each as long as the tolerance allows, exact at its ends. The simplest encoding is piecewise linear, one segment per frame interval (used without a tolerance):
   - `a = b = 0`, `c = v[i+1] - v[i]`, `d = v[i]`, end time = `(i+1)/fps`, with the last time = duration exactly;
   - a constant channel = one key `(0, 0, 0, v)` at t = duration.
   - Cubic (Hermite/Catmull-Rom) coefficients use the same layout if smoother in-between frames are wanted. The game ticks at 60 Hz, so linear at 60 fps is enough.
5. **Size:**
   - Dense linear keys make large files: slot 0 is 17.6 KB stock against 317 KB dense.
   - With greedy knot removal (`tol_rot=1e-4`, `tol_pos=1e-2`) it is 48 KB, with at most 0.02° of rotation error at the frames.
   - Straight lines with `tol_rot=0.003`, `tol_pos=0.15` need about 7 keys a curve, the game's own files have 2.5. With cubic segments and the same tolerance the sixteen moveset sets became about half as large (7.7-17.2 MB before, 4.1-9.0 MB after). At the frames the deviation is the tolerance. Half way between two frames a cubic may leave the straight line only as much as the curve bends the same way on both sides: without that rule a joint that jumps from one frame to the next swung out before and after it (63 degrees, 96 units in Ling Tong's nunchaku), and the game does ask for times between the frames. With it, old against new at 240 samples a second in all sixteen sets: 4 to 8 degrees at the worst moment, up to 12 units; more only for a weapon in flight, whose path is rounder between the frames (133 units for Xiahou Yuan's rod, which flies 2,000 units a frame).
   - Keep motion banks small: the whole `.bin` is loaded per battle.
6. **Proof:**
   - Resampling Cao Cao's slots 0, 1, 2 and 5 at 60 fps and rebuilding gives **0.0000° and 0.0000 units of error at the frame times** for the dense rebuild. With the tolerances above it is ≤ 0.022° and ≤ 0.01 units. The rebuilt files parse in strict (canonical) mode.
   - Between frames the error is up to 5° on fast swings, because the source cubics are curved and the rebuild is linear.

## 6. Open points

- Who selects group 1, and when [not traced; the command-list producer for ops 0x0F–0x11 in `FUN_00687160`].
- The meaning of G1A flag bit 0x01.
- Whether the game ever samples exactly at `t == duration` (see the endpoint quirk in section 1).
- The order of the motion-program ops (rest init before sampling).
- Which of the two SM1G copies the model object uses (they are numerically identical, so it does not matter).
