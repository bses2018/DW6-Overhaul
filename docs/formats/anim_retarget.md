# PS2 → PC animation retarget (body animations)

This document covers the conversion of PS2 `0x51` body animations (see [ps2_anim.md](ps2_anim.md)) into PC G1A 0024 (see [g1a.md](g1a.md)). The method was checked against ground truth: Cao Cao and Zhao Yun exist in both versions, and their shared slots are the same animations on both.

Everything here comes from static analysis of the extracted data. The game was never run. Confidence is marked **[proven]** (holds on every frame or slot checked), **[high]** or **[med]**.

## Verdict

**The conversion is essentially exact for every PS2 bone.**

- **Rotations:** PC local = PS2 local conjugated by a 180° turn about X. In practice that is `q(x,y,z,w) → (x,−y,−z,w)`, the same for every mapped bone.
- **Positions:** `(x,y,z) → (x,−y,−z)`, scale 1.
- **Error floor:** the residual error is the PS2 lossy cubic fit. Over 152 Cao Cao and 165 Zhao Yun slots, the frame-weighted mean error of the mapped joints is 0.33–0.35°, and the median per-slot maximum is about 4°.
- **What cannot be recovered:** the PC rig drives more joints than PS2 has. These are deformation helpers, the third finger phalanges and per-character accessories.
  - The helpers are predicted well from the mapped joints (1.1–1.5° mean).
  - The fingertips and accessories are only approximate (10–12° and 13–31° mean).
- **Ma Chao:** the PS2 model 427 maps onto `N30_Bachou` with zero rest-pose mismatch. His 150 PS2 slots have been converted.

## Tools

All tools are standard library only; run them with `python -I`.

| Tool | Purpose |
|---|---|
| [tools/anim/bonemap_common.py](../../tools/anim/bonemap_common.py) | Loaders: PS2 skeleton and sampler with a selectable Euler order, PC skeleton, a fast dense G1A sampler (verified against `g1a.sample` to 4e-8). Also quaternion helpers (Markley average, Horn's method, Jacobi eigen) and `ps2_bank(k)` (set B ∪ set-A-only ∪ 6-section slots 60–63). |
| [tools/anim/bonemap_build.py](../../tools/anim/bonemap_build.py) | `motion <char>`: bone map from the shared animations. `rest <char>`: bone map from hierarchy and rest pose only. `orders <char>`: Euler-order test. |
| [tools/anim/bonemap_extra.py](../../tools/anim/bonemap_extra.py) | `survey`: which joints the PC animations drive. `fit`: rules for PC joints with no PS2 source. |
| [tools/anim/ps2_to_g1a.py](../../tools/anim/ps2_to_g1a.py) | The converter. `convert <char> <slot> <out>`, `validate <char>`, `port <char> <outdir>`. It has its own cubic Hermite encoder in place of `g1a.from_samples`, whose linear segments are 3–5× stock size (§4). |

Outputs in [extracted/anim/map/](../../extracted/anim/map/):

| File | Contents |
|---|---|
| `caocao_motion.json`, `zhaoyun_motion.json` | Motion-derived maps with per-bone scores and offsets |
| `*_rest.json` | Rest-only maps, including `machao_rest.json` |
| `caocao_orders.json` | Euler-order test |
| `helpers.json` | Fill rules for the PC joints with no PS2 source |
| `pc_joint_survey.json` | Which joints every PC motion file drives |
| `validate_caocao.json`, `validate_zhaoyun.json` | Per-slot and per-joint errors |
| `validate_*_rest.json` | The same, with accessories at rest |

## 1. Bone map [proven for Cao Cao and Zhao Yun; high for Ma Chao]

### Method (`bonemap_build.py motion`)

1. **Sample.** Every shared slot is sampled at 60 fps on both sides. That is 154 slots for Cao Cao (150 sec2 slots plus 60–63) and 165 for Zhao Yun.
2. **Forward kinematics.** World rotations come from FK. The world angular velocity is `v = log(W(t+1)·W(t)⁻¹)`, which is invariant to any constant per-bone rest/axis offset `W → W·C`.
3. **Pass 1: speed only.** `|v_ps2|` is compared with `|v_pc|`, which is also invariant to the global axis change G. The best pairs give G by Horn's method on the v vectors.
4. **Pass 2: full vectors.** Pass 2 compares `G·v_ps2` with `v_pc`. Slots whose angular-velocity error is more than 4× the median are dropped from the fit; only Cao Cao 378 was dropped.
5. **Final pick.** The best 12 velocity candidates, plus the PC children of the mapped parent, are refitted with the pose model `W_pc = G·W_ps2·C`, where C is a constant Markley average. The smallest pose residual wins.
   - Velocity alone is not enough. PS2 segments jump by about 0.01 rad at knots, so velocities are noisy (relative scores of 0.15–0.4).
   - It also cannot separate a fingertip from the hand that carries it. The pose residual does: 1.4° for the right joint against 8–25° for its neighbours.
   - Ties between a joint and its zero-length twin are broken by hierarchy.
6. **Static and root bones.**
   - Bones that are never animated on PS2 (20/21) are matched by hierarchy and rest pose.
   - PS2 bone 0 (translation only) is matched by its `|p|` trajectory.

### Result

The Cao Cao and Zhao Yun maps were built independently and are **identical**. Every pick is velocity rank 1. All are parent-consistent.

| PS2 | PC | | PS2 | PC | | PS2 | PC |
|---|---|---|---|---|---|---|---|
| 0 root (translation) | 1 | | 12 neck | 21 | | 26/27 thumb 1 | 43/46 |
| 1 hips | 2 | | 13 head | 22 | | 28/29 thumb 2 | 44/47 |
| 2/3 thigh | 5/6 | | 14/15 clavicle | 23/24 | | 34/35 finger B 1 (index) | 49/52 |
| 4/5 shin | 11/12 | | 16/17 upper arm | 25/26 | | 36/37 finger B 2 | 50/53 |
| 6/7 foot | 15/16 | | 18/19 forearm | 31/32 | | 30/31 finger A 1 | 55/58 |
| 8/9 toe | 17/18 | | 20/21 (never animated) | 33/34 (rest match) | | 32/33 finger A 2 | 56/59 |
| 10 spine | 19 | | 22/23 hand | 39/40 | | 38/39 finger C 1/2 | 61/64, 62/65 |
| 11 chest | 20 | | 24/25 weapon attach (+pos) | 41/42 (+pos) | | 42/43, 44/45 finger D 1/2 | 67/70, 68/71 |

PS2 46/47 are Cao Cao's two static attachment points (Ma Chao has only 46). They have no PC counterpart within 50 units and are left unmapped.

Note that PS2 finger "A" is the PC middle finger (55); "B" is the index (49).

**Separation from the runner-up.** The pose residual of the chosen joint is 0.4–2.6° for Cao Cao and 0.5–1.6° for Zhao Yun. Most runners-up are 4–49° worse.
- The close calls are all zero-length twins that hang off the same parent and move with it:
  - 2→5 against 7 (1.9° vs 2.6°);
  - 16→25 against 27 (1.7° vs 3.2°);
  - 18→31 against 33;
  - 13→22 against the static face joint 83 (equal residual).
- The hierarchy rule decides these (the PC parent must be the map of the PS2 parent), and the rest-only map agrees.

### PC joints with no PS2 counterpart, and what stock PC does with them [proven]

The survey covers 5,684 body G1As in 93 files.

- **Every officer body animation drives all of joints 1–72.** The exceptions are soldiers and Dong Zhuo.
  - The unmapped ones among them are:
    - the zero-length deformation helpers 3/4 (hip), 7–10 (thigh), 13/14 (knee), 27–30 (shoulder/upper arm), 33–38 (forearm/elbow; 33/34 = PS2 20/21, never animated on PS2);
    - the third finger phalanges 45, 48, 51, 54, 57, 60, 63, 66, 69, 72.
  - These **are animated** on PC. They deviate from rest by up to 30–80° (helpers) and 40–60° on average (fingertips). They are not at rest.
- **76/83 (face) are always present but constant at rest.**
- **The accessory ids are per character.** They are animated, with non-constant curves in 80–95% of slots:

  | Character | Accessory ids |
  |---|---|
  | Cao Cao | 93/94 (rotation, position at rest), 103–108, 127 |
  | Zhao Yun | 91/92 (with position), 100, 114 |
  | 43General_Spear | 95/96, 100/101, 110, 118/119, 122/123 |
  | **Ma Chao, from `30Bachou.bin2` slot 0 (his PC idle)** | 89, 90, 93, 94, 95, 96, 97, 98, 114, 118, 122, 127 |

- **Never driven:** 0, 73–75, 77–88, joints ≥ 128, and the other accessory ids of each model.

## 2. Transform

### Euler order [proven]

Each order was scored by applying it to every frame of the 154 Cao Cao slots, with each bone's rest-derived offset (`bonemap_build.py orders`). The rest pose is converted with the same order.

| Order | Mean | Median | p99 |
|---|---|---|---|
| **Rz·Ry·Rx** (VU0 reading) | **1.83°** | **0.73°** | 9.8° |
| Ry·Rz·Rx | 49.4° | 35.3° | 172° |
| Rz·Rx·Ry | 90.6° | 96.2° | 178° |
| Rx·Ry·Rz, Ry·Rx·Rz, Rx·Rz·Ry | 107–109° | 110–114° | 179° |

**local = T·Rz·Ry·Rx is confirmed.** The Rz·Ry·Rx mean includes slots 114/115, whose animations differ between the versions (see §5).

### Axes and per-bone offsets [proven]

- **Global axis change.** The fitted G is within 0.09° (Cao Cao) and 0.055° (Zhao Yun) of an exact 180° rotation about X, and is snapped to `G = (1,0,0,0)`.
  - PS2 is −Y up, −Z forward; PC is +Y up, +Z forward. It is a proper rotation, not a mirror, so left and right do not swap: the PS2 even bones and the matching PC joints are both at x < 0.
- **Per-bone offsets.** The per-bone world offset is `C_i = (G·W_ps2_rest)⁻¹·W_pc_rest`, from the two rest poses alone. It equals `(1,0,0,0)` to within 1e-5 for **every** mapped bone.
  - A least-squares fit of C over all animated frames agrees to within 0.3–0.6° (Cao Cao) and 0.03° (Zhao Yun).
  - So with `L_pc = C_parent⁻¹·L_ps2·C_i`, every bone gets the same conjugation: `(x,y,z,w) → (x,−y,−z,w)`.
  - The converter still applies the general formula with the rest-derived offsets, so a rig with different bone frames would also work.

### Translation and root motion [proven]

- **Scale.** The PC rest bone lengths equal the PS2 ones: the scale is 1.00013 for Cao Cao and 1.0 for Zhao Yun and Ma Chao. Translation therefore maps as `(x,y,z) → (x,−y,−z)` with no scale.
- **Root motion.** PS2 bone 0's translation (absolute, model space: x/z travel and y pelvis height) maps to **PC joint 1's position**.
  - PC joint 0 is never animated.
  - PS2 bone 0's rotation is identity, and so is PC joint 1's.
  - The PS2 hip rotation (bone 1) goes to PC joint 2.
- **No time offset.** The root difference is fitting noise, not an offset or a ramp:
  - about 0.1 cm in long slots;
  - 1–5 cm at the first and last frame of short, fast slots, where the PS2 fit is worst.
  - There is no frame lag and no time scaling: slot 60 (561 frames) ends with 0.00 error.
- **Weapon attach.** PS2 24/25 translation (parent frame) maps to PC 41/42 position with the same flip.

### Frame count and duration [high]

- The rule is `PC frames = PS2 nframes`, so the duration is `(nframes − 1)/60` and the PS2 curves are sampled at t = 0 … nframes−1.
- **Exceptions:** Cao Cao 419, and Zhao Yun 12, 14–17, 355 and 419.
  - In these the PS2 clip is one frame short, and the PC clip is sampled through t = nframes, the end of the last PS2 segment. Errors are then normal (0.07–0.27° mean).
  - `validate` handles this automatically.
  - `port` applies it to slot 419 only, because both reference characters have it there. For other Ma Chao slots a one-frame (16 ms) duration difference is possible but cannot be detected.

## 3. Filling the PC joints that have no PS2 source (`helpers.json`)

**Helpers and fingertips (joints 3–72): linear rules learned from stock PC data.**

- The model is `d_u = W·[1, d_k1, d_k2]`, where `d = log(rest⁻¹·L)` is the local rotation vector and k1/k2 are mapped joints on the same limb.
- The model per joint (rest, constant mean, one source, or two sources) was chosen by **cross-character error**: fitted on Cao Cao and tested on Zhao Yun, and the reverse. The final coefficients are fitted on both.
- Predictions are clamped to the deviation range seen in the stock data.
- Overall error: 1.1° (Cao Cao) and 1.5° (Zhao Yun) mean for the 18 helpers; 9.7° and 12.2° for the fingertips.
  - The final coefficients are fitted on both characters, so the per-joint cross-character figures in the table below are the honest expectation for Ma Chao.

| Joint | Rule (sources) | Cross-character mean | Rest-pose mean | p95 (CC / ZY) |
|---|---|---|---|---|
| 13/14 knee | 11 / 12 | **0.10°** | 28° | 0.3–0.4° |
| 7/8 thigh twist | 11+5 / 12+6 | 0.36 / 0.47° | 2.4–2.8° | ≤ 1.5° |
| 33/34 forearm twist | 39 / 40 | 0.32 / 0.17° | 3.2–4.1° | ≤ 1.1° |
| 37/38, 36 elbow | 31+39, 32+40, 40+64 | 0.78–0.80° | 20–30° | 1.4–3.0° |
| 27/28 upper-arm twist | 25+31 / 26+32 | 0.76 / 0.78° | 2.8–2.9° | ≤ 2.4° |
| 35 | 39 | 1.53° | 15.7° | 5° |
| 3/4, 9/10 hip/thigh | 5 / 6 (+11/12) | 1.6–2.8° | 7–13° | 4–10° |
| 29/30 shoulder | 25+31 / 26+46 | 4.5° | 11–12° | 9–14° |
| fingertips 45 … 72 | finger joints (+hand) | **8.5–21°** | 17–58° | 23–51° |

- **The 180° wrap.** The hands (39/40) reach 179° from rest, where the shortest-arc rotation vector flips.
  - In Cao Cao slot 60, nine frames of joint 35 are then off by 160–166°.
  - A branch-continuous variant (`RETARGET_BRANCH=1`) fixes slot 60 but creates the same spike in slot 455 (joint 36, 175°), with an identical overall mean. The default therefore stays shortest-arc.
  - Ma Chao has frames with a rule source beyond 150° in 25 of his 150 slots, mostly 60, 348, 350 and 352, so expect a few helper pops there.
- **Fingertips cannot be recovered.**
  - PC hand poses are per-slot presets in which the tip curl is independent of the middle phalanx: curls of 1.31 → 0.58 rad in one slot and 1.05 → 0.98 rad in another.
  - A nearest-neighbour pose library did no better (7–15° cross-character).
  - The rule still beats rest by 3×.
- **Face 76/83** are emitted as constant rest tracks, as stock does.
- **Accessories** take the target character's own PC idle (`NN<name>.bin2`, sec2 slot 0) as a constant mean pose (`--acc idle-mean`, the default). The alternatives are `rest` and `idle-loop`.
  - Against ground truth, over all slots:

    | | idle-mean | rest |
    |---|---|---|
    | Cao Cao | 13.1° | 12.5° |
    | Zhao Yun | **30.8°** | 40.2° |

  - So idle-mean wins overall.
  - This is the weakest part. Skirt and cape joints swing 70–150° on PC, and nothing on PS2 drives them (PS2 has no such bones; its cloth presumably deforms with the leg and spine bones).

## 4. Converter (`ps2_to_g1a.py`)

```
python -I tools/anim/ps2_to_g1a.py convert  caocao 0 out.g1a
python -I tools/anim/ps2_to_g1a.py validate caocao            # or zhaoyun
python -I tools/anim/ps2_to_g1a.py port     machao extracted/port/motion/30Bachou_sec2
  opts: --tol-rot 3e-3  --tol-pos 0.15  --acc idle-mean|rest|idle-loop  --map <json>  --slots a,b,…
```

The pipeline:

1. **Sample.** Sample the PS2 blob with Rz·Ry·Rx.
2. **Map.** Map the tracked bones: `L_pc = C_parent⁻¹·L_ps2·C_i`, and positions by `C_parent⁻¹`, or G for the root.
3. **Fill.** Fill the unmapped joints (§3).
4. **Encode.** Encode with **piecewise cubic Hermite segments**: knots on frames, central-difference tangents, greedy knot removal, and every frame within tolerance.
   - `g1a.from_samples` writes linear segments, which come out 3–5× stock size, so the converter uses its own Hermite encoder.
5. **Groups.** Group 0 is every emitted joint (1–72, 76, 83 and the accessories, all ids below the model's index count). Group 1 is `g1a.STOCK_GROUP1`.
6. **Types and duration.** Type 4 is used for 1, 41, 42 and accessories with position; every other joint is type 2. The duration is `(n−1)/60`.

**Size and compression error.** The tolerance was chosen against ground truth with a full-Cao-Cao sweep, excluding 114/115:

| tol rot / pos | Size vs stock | Added error at frames | Mapped mean vs stock | p90 slot max |
|---|---|---|---|---|
| 1.5e-3 / 0.08 | 1.57× | ≤ 0.34°, 0.13 u | 0.306° | 12.03° |
| **3e-3 / 0.15 (default)** | **1.33×** (Zhao Yun 1.27×) | ≤ 0.68°, 0.24 u | 0.331° | 12.03° |
| 4e-3 / 0.20 | 1.24× | ≤ 0.91°, 0.32 u | 0.351° | 12.03° |

- The remaining overhead comes from the PS2 data itself: about 0.01 rad jumps at its segment boundaries force knots.
- Stock files are fitted from clean source curves, so they need fewer knots.

All outputs re-parse in strict (canonical) mode.

## 5. Validation against stock PC [proven]

`validate` converts, writes, re-parses, resamples and compares every shared slot. Angles are local-rotation errors per joint and frame. World positions come from PC FK, sampled on about 40 frames per slot.

All numbers below are for the default tolerance, measured on the written bytes.

| | Cao Cao (152 slots; 154 with 114/115) | Zhao Yun (165 slots) |
|---|---|---|
| Mapped joints, frame-weighted mean | **0.33°** (0.60° with 114/115) | **0.35°** |
| Median of per-slot mean / per-slot max | 0.39° / 4.1° | 0.37° / 3.9° |
| p90 / p99 of per-slot max | 12.0° / 85° | 11.3° / 66° |
| Slots with mean > 1° | 5 | 3 |
| Root (joint 1) position error: mean / median slot max / p90 / worst | 0.31 / 0.85 / 1.9 / 6.4 cm (slot 66) | 0.36 / 1.02 / 2.8 / 13.0 cm (468) |
| World position of mapped joints, median slot mean / max | 0.95 / 4.4 cm | 0.98 / 4.9 cm |
| Helper joints 3–38, mean | 1.1° | 1.5° |
| Fingertips, mean (per joint) | 9.7° (5.5–14.5°) | 12.2° (7.6–16.7°) |
| Accessories, mean: idle-mean / rest | 13.1° / 12.5° | 30.8° / 40.2° |

**Per mapped joint** (mean over all slots): 0.05–1.5° for Cao Cao and 0.04–0.8° for Zhao Yun. There is no joint with a systematic error, so there is no map or transform bug.

**Outliers.** Each is explained:

- **Cao Cao 114/115 (set-B-only slots).** The PS2 animation is different content: 34° mean, root off by up to 45 cm, and no equal-length PC slot matches it either. These are PS2-specific animations, not conversion errors. Zhao Yun's 114/115 convert normally.
- **Weapon attach 41/42.** Errors of 50–173° occur in a few slots: Cao Cao 68, 99, 112, 113 and 119; Zhao Yun 404, 462 and 352.
  - These are **sustained** differences, not single-frame spikes. In slot 112, joint 42 is 10–26° off for 23 of 34 frames. In slot 68 the offset grows from 10° to 30° and more over the last 20 frames.
  - The cause is not known. The PS2 and PC weapon-hand attach orientations diverge there, while the body joints in the same slots are normal.
  - Expect the same in a few of Ma Chao's slots, in the weapon orientation only.
- **Short, fast slots 1–5, 96, 336 and 404–406.** These have 1–1.6° mean and a maximum of 10–25° at the first or last frames, where the PS2 fit is loosest.

**Generalisation [proven].**
- The Zhao Yun map was built independently from his own animations, and the map files are identical to Cao Cao's.
- The helper rules were selected on cross-character error.
- The rest-only map (§6) reproduces both motion maps exactly.
- **Falls.** Lowest-toe heights near −100 in slots 47, 69, 72, 119 and 120 (falls and knockdowns) also occur in stock Cao Cao: −81 to −104.

## 6. Ma Chao (PS2 427 → `N30_Bachou`) [high]

**Map.** `bonemap_build.py rest machao` matches by hierarchy and rest pose only, using:
- G from the Cao Cao fit;
- the common offset Rx(180);
- the root rule PS2 0 → PC 1;
- candidates within 3 levels below the mapped parent, scored by world position, rotation and depth;
- a 0.5 tie-break prior for joints used by the reference map. This only separates zero-length twins such as 41 vs 125 and 33 vs 35.

**Results.**
- **The map equals the motion map for bones 0–45.**
- Every PS2 bone lands on its PC joint with **≤ 0.001 units of position and ≤ 0.001° of rotation mismatch**, and the scale is exactly 1.0. N30 is model 427 with the axis flip, proportions included: about 6% larger than Cao Cao on both platforms.
- Bone 46 (a static attachment on the hips) has no counterpart.
- The same rest-only procedure reproduces the motion maps of Cao Cao and Zhao Yun with zero differences.

**FK self-check.**
- The converted G1As on the N30 skeleton reproduce PS2 FK on model 427, flipped, to within 1.4 cm at tolerance 1.5e-3 and **4.0 cm at the default** (worst slot 66; typically under 2 cm) over all 150 slots. The difference is compression only.
- The median lowest-toe height is y = 0.9. The minimum of −114 is in slot 47, a fall; stock Cao Cao shows the same in that slot.

**Port output.** `extracted/port/motion/30Bachou_sec2/slotNNN.g1a`, with an `index.json`:
- **150 slots**: 135 from set B 252, 11 set-A-only slots from 187, and 60–63 from 300.sec0/1 and 342.sec0/1.
- 5.7 MB in total. For comparison, the Cao Cao stock sec2 bank is 3.8 MB for 154 slots.
- 86 tracks each: 1–72, 76/83, and the 12 accessory ids of `30Bachou.bin2`.
- The container has not been built yet.

**Confidence.**
- **High** for the core body (joints 1–72 except fingertips). It is the same conversion that measures 0.3° against ground truth on two characters, on a skeleton that matches exactly.
- **Medium** for the fingertips and accessories, which are approximations by construction.

## 7. Open points

- Ma Chao's accessory joints are those his PC idle animates. Whether his mesh skins other accessory ids was not checked (GM1G skin weights). The constant idle pose leaves cape and skirt joints static.
- For Ma Chao, the one-frame-short PS2 clips cannot be detected (Zhao Yun has 12 and 14–17). Only slot 419 is extended.
- Ma Chao's weapon-object animations (sec3/4, and the weapon sections of 300/342) were not converted.
- Group 1 is the stock 20-bone set. Who selects it is still untraced (see g1a.md).
- Nothing was tested in game.
