# DW6 PC: lighting, post-processing, "blown out" colours and softness

Target: `DW6_WIN.exe` (x86, D3D9, image base 0x400000, file offset = VA - 0x400000 for .text/.rdata).
Sources: Ghidra decomp (`extracted/re/DW6_WIN.exe.decomp.c`, which recovers RTTI class names), the LLVM objdump of .text, raw reads of the exe, the shader disassemblies in `extracted/shaders/` (`index.csv` gives each blob's exe offset), `extracted/pc/stage/env/stg_env.bin`, and the overhaul's own `src/hdr` and `src/gfx`.
Everything here is static. Nothing was run.
Labels: **[proven]** means quoted code, bytes or data show it directly. **[inferred]** means a reasoned reading that has not been checked at runtime. **[open]** means not resolved.
Scratch scripts (development scratch folder `light\`, not in the repo: `env.py`, `rtti.py`, `ptrscan.py`, `optscan.py`, `encl.py`, `rd.py`).

---

## TL;DR

- **The PC game is an 8-bit LDR renderer with a bloom and star post chain (`ksg2::CDX9PostEffectBloomStar`).** It has no exposure, adaptation or tonemap stage. The scene targets are A8R8G8B8 and every bloom target is A8B8G8R8. **[proven]**
- **The four "HDRLighting" tonemap shaders that `src/hdr` replaces (0xE87C1C3B, 0x4377DC48, 0x36A4B183, 0x36D1BBC4) are dead code.** So is the adaptation shader 0x195AE9AF. No code immediate and no data pointer reaches their blobs (exe 0x6E8C58-0x6ED010). The live end of the frame is one of the four composite shaders. **[proven]** that there are no static references.
- **Bloom is switched on by Options > Graphics LIGHTING (options +0x100 = 0), not by SHADERS (+0x104).** The same flag creates the DOF, feedback blur, motion blur, monotone and sepia effects. On first run, KOEI's GPU check gave a modern card LIGHTING OFF. The overhaul's first-run patch now turns it ON, so the user is probably seeing KOEI's bloom for the first time. **[proven]** for the gating; **[inferred]** for the user's history.
- **The bloom is strong and has a very low threshold.** It is a bright pass `rgb * max(|rgb|/sqrt3 - T, 0) * S` with S = 2.0-2.5 and T = 0.10-0.35, followed by a 1/8-resolution Gaussian, added at 0.25-0.60. On most maps T = 0.15, so almost every pixel feeds a blurred copy of the scene that is added back. That is a haze, and it reads as both "washed out" and "soft". The values come per map from `stg_env.bin` (0xE0-0xF1 of each 256-byte preset). **[proven]**
- **Vanilla relied on 8-bit clamping, and our HDR add-on removes it, with the HDR toggle ON or OFF.** `addon.cpp` upgrades every render target whose aspect ratio is within 0.01 of the backbuffer to FP16. It does this at device creation, whatever `hdr_enabled` says. At 3840x2160 that covers the scene targets and the 1/4- and 1/8-size bloom targets (962x542, 960x540, 482x272). The bright pass therefore outputs 2.1 for white instead of 1.0, and 5 or more for over-lit pixels. Only the shader replacements are gated on the toggle. With HDR OFF the stock composite still clips at 1.0, but the bloom added before that clip is 2-5x hotter than vanilla in bright areas. **[proven]** in code; the size of the visible effect needs an in-game A/B test.
- **With HDR ON, the replaced composites stop clipping.** The swap-chain shader then decodes those gamma-space overrange values with `pow(x, 2.2)`: 1.5 becomes 2.4x paper white, 2.0 becomes 4.6x and 3.0 becomes 11x. It rolls off only between paper white and peak. Sunlit ground (lit up to about 1.3-1.6x albedo at most, see §2.2) plus the unclamped bloom therefore lands at 400-1000 nits over large areas. That is the HDR "blown out". **[proven]** math; **[inferred]** on-screen levels.
- **Softness:** the scene stays at full resolution and the composite samples it texel-exactly (half-pixel offset applied, §5.2). Nothing downsamples the whole image. The causes are the low-threshold bloom haze (above), the default-on FXAA, and 256-px textures magnified at 4K (TODO §3). A depth-of-field pass is driven by the **gameplay camera** (`FUN_0041aec0`). It is off at rest and fades in to strength 3.0 or 7.0 in two camera states; identifying those states needs a test. **[proven]** mechanism; **[open]** which states.
- **Top fixes** (§7): (1) clamp the bright pass input and output to [0,1] in an always-on replacement of 0x8E2D6485, which restores vanilla bloom with the add-on whether HDR is on or off. (2) A bloom strength / threshold setting through a hook on the bloom entry `FUN_00680D30` (prologue `83 EC 14 53 55 56 57 8B F9`, `ret 4`) or its single direct call site 0x58F2A2. (3) Real highlight handling in the HDR composite and swap chain, instead of `pow(overrange, 2.2)`.
- **Status:** fixes 1-3 are implemented in the add-on and in `dinput8.dll`'s settings (§9). Fix 2 uses a shader constant instead of the 0x680D30 hook. Nothing has been tested in game yet; the A/B plan is in §9.5.

---

## 1. The battle frame pipeline

### 1.1 Passes in order

| # | Pass | Where | Target | Notes |
|---|---|---|---|---|
| 1 | Shadow map | `FUN_0040ee60` (quality.cpp) | 1024² A8R8G8B8 (raised by `shadow_scale`) + D24S8 | Square, so the HDR add-on never upgrades it |
| 2 | Scene: sky, terrain, stage objects, characters, effects | many | `DAT_0075C42C[0..4]`: 5 full-size A8R8G8B8 targets (`FUN_004232A0`, format index 1), depth +0x18 (format 5 = D24S8) | Size = `FUN_0060D830` width x `FUN_0060D8A0` (16:9 view height); halved in split screen. Created only if `CheckDeviceFormat(X8R8G8B8, RENDERTARGET, A8R8G8B8)` passes. **[proven]** |
| 3 | Per-vertex lighting + Hoffman-Preetham scattering fog | vertex shaders (`StageObj` 0xD95C1E9F, `ActionRCSTD`, `Landscape`, ...) | — | §2 |
| 4 | Event post effects (one at a time): DOF (slot 1), feedback blur (2), motion/zoom blur (3), monotone (4), sepia (5) | `FUN_0058F230` switch, priority `FUN_0058EC00` | full or 1/4 size | §5.3 |
| 5 | Bloom/star (slot 0): downscale 4x4 → bright pass → downscale → 5x5 Gauss ×2 → (star) → composite | `FUN_00680D30` (`CDX9PostEffectBloomStar`) | 1/4 and 1/8 size A8B8G8R8 | §3 |
| 6 | Final composite → backbuffer | `FUN_00680290` | backbuffer | one of 0x4C56B154 / 0x54C57EB4 / 0xF3A84187 / 0xE24E04AC |
| 7 | (overhaul) FXAA | `src/gfx/post_aa.cpp`, keyed on the composite hashes | backbuffer | then HUD |

The manager for steps 4-5 is the global `DAT_0075C59C` (`Effect::CCustomPostEffectManager`, constructed in `FUN_00405850`, effects created in `FUN_0058E780`, run in `FUN_0058F230` per player). **[proven]**

### 1.2 Lighting model **[proven]** (from the shader bytecode)

Stage object VS 0xD95C1E9F (constants: `litDir[2]` c15, `litCol[2]` c17, `ambLit` c19, `cDiff` c21, `cAmb` c22, `cSpec` c23, `fog` c24, `Scat[4]` c0-c3):

- Per vertex: `diffuse = sat(N·-L0)*litCol0 + sat(N·-L1)*litCol1`, then `ambient = ambLit * cAmb * vcolor`. Optional Blinn-Phong spec (`lit`, `bSpec`) for both lights.
- Fog is the Hoffman-Preetham daylight-scattering model. Extinction is `oT6 = min(exp2(-(fog.x*d + fog.y) * Scat[2] * log2e), 1)`. In-scatter is `oT7 = (1+cos²θ)*Scat[0] + Scat[1]*pow(Scat[0].w*cosθ + Scat[1].w, -1.5) + Scat[3]`.
- PS (StageObj 0xE6B834AB, ActionRSTD 0x9FB4F212): `col = (ambient + diffuse*shadow) * tex + spec*shadow*mask`, then `out = lerp(inscatter, col, extinction)`. 4-tap PCF shadow. **There is no saturate.** In vanilla the A8R8G8B8 target clamps each channel at 1.0.

### 1.3 Which Options rows switch what **[proven]** (`optscan.py`: every `[eax+off]` read right after `call FUN_0060E550`)

Options object 0x7B2A88, row offsets as in `src/game/quality.cpp`; 0 = highest choice.

| Row | Offset | Readers | Effect |
|---|---|---|---|
| LIGHTING | +0x100 | 0x407B1D, 0x49BE05, 0x57B633, 0x58255A, 0x58E405-0x58EA46 (8 sites), UI 0x5C5xxx/0x5C66xx | `FUN_00407B10`: if ON, `IDirect3D9::CheckDeviceFormat(0, HAL, X8R8G8B8, RENDERTARGET, SURFACE, A16B16G16R16F)`; if that fails it forces +0x100 = 1 (a capability gate only; the game never renders FP16). `FUN_0058E780` creates BloomStar, DOF, 2x FeedBackBlur, MotionBlur, Monotone and Sepia only when ON. `FUN_0049BE00` uploads the per-map bloom values only when ON. `FUN_0057B5A0` arms the Musou star flash only when ON. |
| SHADERS | +0x104 | `FUN_00491FC0` (0x49207D, 0x4921F3: picks shader file ids 0x12 / 0x11; 0x492AB8), 0x4B0932 (== 2, LOW), and together with GRAPHIC DETAIL +0xF4 in action code (0x4DE58F, 0x4E1637, 0x4F9A38, 0x501EA9, 0x50EBE9) | Shader variants and per-unit extras. **Not** bloom. TODO §4 should say "once LIGHTING is on". |
| FOG DISTANCE | +0xF0 | many, incl. 0x58E419 | Also sets the DOF far distance: 150000 / 50000 / 10000 for 0 / 1 / 2 (`FUN_0058E350`, constants 0x726570, 0x724C68, 0x715AF4) |

HIGH vs MEDIUM: the preset tables in `FUN_005C5570` were not decoded **[open]**. Per TODO §3, for an unrecognised GPU KOEI's "HIGH" had lighting off. Until the first-run patch, this user's game therefore had no bloom, DOF or post effects at all. With LIGHTING OFF the composite shaders never run, and FXAA (keyed to them) would not run either **[inferred]**.

---

## 2. Where the light and bloom values come from

### 2.1 `stage/env/stg_env.bin` (2,564 B = u32 count 10 + 10 x 256 B) **[proven]** load path

`FUN_0049B480` reads archive entry 0x113: a u32 count (< 11), then count x 0x100 into `DAT_0074E140`. `FUN_0049C070` copies preset `FUN_0049BFC0(map)` to env+0x14 and to the live record at env+0x134. The blend record base is env+0x124, so **record offset = file offset + 0x10**. `FUN_0049B600` lerps two records (weather or time changes). The ints at 0xF4 and 0xF8 switch at weight 0.5. `FUN_0049C2A0` applies the record: `esi = ebx = env+0x124` at the `call 0x49BE00` (0x49C36C). **[proven]**

| File off | Size | Copied to | Meaning | Conf. |
|---|---|---|---|---|
| 0x00 | vec4 | light block `DAT_0075C404 + idx*0x40 + 0x30` | scattering / fog parameter (1.2 / 0.7 / 4.0 / 7.0 grey, w 0.2-0.9) | low (role) |
| 0x10 | vec4 | same block +0x20 | sky / haze colour rgb + w 4.5-12 | low |
| 0x20 | f32 | same block +0x1C | scattering scalar (0.16-1.5) | low |
| 0x30 | rgb | `DAT_0075C404 + 0x80` (set 0) | ambient colour, set 0 | med |
| 0x40 | rgb | `DAT_0075C404 + 0x80 + 0x2D8` (set 1) | ambient colour, set 1 | med |
| 0x50, 0x60 | vec3 | `+0x90 + i*0x20` (set 0), normalised by `FUN_0049BCD0` | light 0 (key) and light 1 (fill) direction | high |
| 0x70, 0x80 | vec3 | same, set 1 | set 1 directions (light 1 = (0,-1,0)) | high |
| 0x90, 0xA0 | rgba | `+0xA0 + i*0x20` (set 0) | key colour (≈1.1, 1.06, 0.88) and fill colour (≈0.25, 0.33, 0.5) | high |
| 0xB0, 0xC0 | rgba | same, set 1 | set 1 key; set 1 fill = 0 | high |
| 0xD0 | vec4 | `[DAT_0075C468+0x28254] + 0xC8` | small rgb (0.02, 0.047, 0.1) + w (Rayleigh-like ratio; possibly water/sky) | low |
| **0xE0** | f32 | manager +0x1C → `g_fBrightScale` (c16) | **bright-pass scale S** | high |
| **0xE4** | f32 | manager +0x20 → `g_fBrightThreshold` (c17) | **bright-pass threshold T** | high |
| **0xE8** | f32 | manager +0x24 → `g_fBloomScale` | **bloom add weight B** | high |
| **0xEC** | f32 | manager +0x28 → `g_fStarScale` | star add weight | high |
| **0xF0 / 0xF1** | u8 | manager +0x30 / +0x31 | bloom on / star on | high |
| 0xF4 | i32 | record +0x104 | unknown int (0-3) | — |
| 0xF8 | i32 | record +0x108 (+0x114/0x118 for the blend) | CloudBackdrop index (= preset no.) | med |
| 0xFC | i32 | record +0x10C | unknown int | — |

Which set (0 or 1) lights the stage and which lights the characters is **[open]**. `DAT_0075C404` holds two 0x2D8-byte light environments.

### 2.2 Per-map values (map → preset from `FUN_0049BFC0`)

| Preset | Maps | Key light rgb | Fill rgb | Ambient set 0 | S | T | B | Star (on?) |
|---|---|---|---|---|---|---|---|---|
| 0 | 0, 15, 18 | 1.10 1.06 0.88 | 0.25 0.33 0.50 | 0.25 0.33 0.50 | 2.5 | 0.15 | 0.30 | 1.0 (off) |
| 1 | 3, 5, 19 | 1.05 1.02 0.89 | 0.22 0.28 0.40 | 0.25 0.35 0.50 | 2.0 | 0.15 | 0.30 | 1.0 (off) |
| 2 | 1 | 0.50 0.49 0.40 | 0.26 0.31 0.40 | 0.46 0.56 0.70 | 2.0 | 0.10 | 0.38 | 0 (off) |
| 3 | 9, 12 | 0.50 0.49 0.43 | 0.21 0.23 0.25 | 0.36 0.38 0.40 | 2.0 | 0.15 | 0.40 | 1.0 (off) |
| 4 | 2, 8, 16, 20, 22 | 0.70 0.69 0.46 | 0.23 0.23 0.25 | 0.36 0.38 0.40 | 2.0 | 0.15 | 0.35 | 1.0 (off) |
| 5 | 4, 7, 17, 21 | 0.80 0.74 0.48 | 0.20 0.33 0.40 | 0.16 0.21 0.40 | 2.5 | 0.35 | 0.60 | 0.15 (**on**) |
| 6 | 6 | 1.20 0.95 0.58 | 0.40 0.29 0.24 | 0.40 0.26 0.20 | 2.5 | 0.25 | 0.35 | 1.0 (off) |
| 7 | 11, 13 | 1.20 1.00 0.60 | 0.25 0.30 0.40 | 0.24 0.29 0.40 | 2.5 | 0.15 | 0.25 | 1.0 (off) |
| 8 | 10 | 1.20 0.93 0.54 | 0.25 0.35 0.40 | 0.30 0.39 0.40 | 2.5 | 0.15 | 0.25 | 1.0 (off) |
| 9 | 14 | 1.20 0.72 0.24 | 0.28 0.28 0.40 | 0.30 0.30 0.50 | 2.5 | 0.15 | 0.25 | 1.0 (off) |

Consequences:

- A surface facing the key light gets `key + fill·(N·L1) + ambient·cAmb`, **at most ≈1.3-1.6x its texture colour** on presets 0, 1, 6-9. This is an upper bound: the vertex colour multiplies both the diffuse and the ambient terms, so baked-dark vertices land lower. Which file fields are the key and fill colours is **[inferred, medium]** (the upload path was not traced to the shader constant). Any albedo above roughly 0.65 clips per channel in vanilla. Warm key light (blue 0.24-0.88) makes it clip yellow-white first. This high-key look is KOEI's intent, not our bug.
- Map 9 and 12 (preset 3) and map 1 (preset 2) have a dim key light, but large scattering values at 0x00 (4.0, 7.0). Their haze comes from the in-scatter term, not from direct light **[inferred]**.

### 2.3 Manager defaults and overrides **[proven]**

`FUN_00405850` (manager constructor): +0x1C = 1.0, +0x20 = 0.5, +0x24 = 0.5, +0x28 = 1.0, **+0x2C `g_fSceneScale` = 1.0** (never written by the env), +0x30 = +0x31 = 1. `FUN_0049BE00` (0x49BE1F-0x49BE5E) then overwrites +0x1C-0x31 from the record when LIGHTING is on.

Musou flash: `FUN_0057B5A0` sets manager +0x54 = 0. `FUN_0058F3F0` (called every frame from `FUN_0058F230`) then runs a 30-frame ramp of +0x28 (star scale): up to 0.4 over 10 frames, hold 10, down 10. It sets +0x31 = 1 (star on) on each of those frames. The ramp never writes its last value back to 0, so after a Musou the star stays on at ≈0.08 until the next env apply **[inferred]**.

---

## 3. The bloom/star chain in detail **[proven]**

Object: `ksg2::CDX9PostEffectBloomStar` (vtable 0x6E8C44), created by `FUN_00680E10` from `FUN_0067E780(dev, alloc, w, h, 0)` at 0x58E817. The 5th argument (pushed `0` at 0x58E80C) is the "FP16 source" flag. With it 0, `FUN_0067FE70` takes every buffer from format request 9.

Format requests go through `FUN_00681430`, which uses table 0x70E2F0 (0: A8B8G8R8, 1: A8R8G8B8, 2: R32F, 3: A16B16G16R16F, 4: A32B32G32R32F, 5: D24S8, ...). Requests 9-13 have no entry and fall back to 0-4, so 9 → A8B8G8R8 and 0xC → A16B16G16R16F. **The PC build never requests 0xC for bloom.**

| Member | Size (w,h = scene rounded down to a multiple of 8) | 3840x2160 | Format |
|---|---|---|---|
| +0x5C | source = scene target `DAT_0075C42C[1]` (`FUN_00680110`) | 3840x2160 | A8R8G8B8 |
| +0x60 | w/4 x h/4 (downscaled scene) | 960x540 | A8B8G8R8 |
| +0x64, +0x68 | w/4+2 x h/4+2 (bright pass, star source) | 962x542 | A8B8G8R8 |
| +0x6C | w/4 x h/4 (star result) | 960x540 | A8B8G8R8 |
| +0x70, +0x74 | w/8+2 x h/8+2 (bloom ping-pong) | 482x272 | A8B8G8R8 |
| +0x78 | w/8 x h/8 (bloom result, sampled as s2) | 480x270 | A8B8G8R8 |

Render, `FUN_00680D30(this, float* p)`, where `p` = manager+0x1C (call site 0x58F29E `lea eax,[esi+0x1C]; push eax; call 0x67E840` (the call is at 0x58F2A2; the thunk does `mov ecx,[ecx+0xC]; jmp 0x680D30`; `FUN_00680D30` ends `ret 4` at 0x680E09, and its return value is kept in `bl`)):

1. `FUN_006801C0`: downscale 4x4 scene → +0x60.
2. `FUN_00680470(dev, p[0], p[1])`: bright pass 0x8E2D6485 (exe 0x6F08A0, file 0x2F08A0, 428 B) +0x60 → +0x64. The disassembly fixes the order: `fld [esp+0x58]` (p[0]) → handle +0x14 = `g_fBrightScale` (name ptr 0x73BF48 → 0x6F4C24); `fld [esp+0x5C]` (p[1]) → handle +0x18 = `g_fBrightThreshold`. The shader is `out = rgb * max(length(rgb)*0.57735 - c17, 0) * c16`, with no saturate.
3. `FUN_00680630` and `FUN_00680760`: downscales to the 1/8 targets.
4. If `p+0x14` (bloom on): `FUN_00680900`, a 5x5 Gauss there and back → +0x78.
5. If `p+0x15` (star on): `FUN_00680C60`, `CStar` → +0x6C.
6. `FUN_00680290`: picks the composite object (+0x4C on/on, +0x50 bloom only, +0x54 star only, +0x58 off/off), binds scene s0, star s1, bloom s2, and sets `g_fStarScale = p[3]`, `g_fBloomScale = p[2]`, `g_fSceneScale = p[4]` (vtable +0x44 = `ID3DXConstantTable::SetFloat`). Then it draws the quad.

Composite shaders (all `ps_2_0`, constants c16-c18):

- 0x4C56B154 (bloom + star, exe 0x6F0EE8): `min(scene*sceneScale + bloomScale*bloom + starScale*star, 1)`
- 0x54C57EB4 (bloom only, 0x6F10E8): the same without star. **This is the one that runs on 19 of the 23 maps.**
- 0xF3A84187 (star only, 0x6F1280), 0xE24E04AC (neither, 0x6F1418).

Worked numbers (preset 0, S 2.5, T 0.15, B 0.3; values per channel, grey input):

| Scene value | Vanilla bright pass (8-bit) | With the add-on (FP16, no clamp) |
|---|---|---|
| 0.5 | 0.44 | 0.44 |
| 0.8 | 1.0 (clamped from 1.3) | 1.30 |
| 1.0 | 1.0 (clamped from 2.1) | 2.13 |
| 1.5 (over-lit, only possible in FP16) | n/a (the scene was clamped to 1.0) | 5.06 |

The bloom adds B x (blurred bright pass) on top of the scene. In vanilla, a bright area gains at most +0.3 before the final clip. With the add-on it gains +0.64 to +1.5.

---

## 4. Why it looks blown out

| # | Cause | Intended or ours | Applies to | Conf. |
|---|---|---|---|---|
| A | KOEI's look: key + fill + ambient up to ≈1.3-1.6x albedo, clipped per channel, plus bloom with T = 0.15 and B = 0.25-0.6 over a 1/8-res blur. Bright areas clip to white, and everything gets a glow veil. | Intended (2008 console look) | Vanilla, add-on HDR off and on | high |
| B | LIGHTING was OFF on this PC until the overhaul's first-run patch, so the bloom is new to the user | Our settings (a correct fix, but a visible change) | Everything since the patch | med |
| C | The RenoDX FP16 upgrade covers the scene **and** the bloom targets, and it is unconditional (`addon.cpp` `DllMain` → `swapchain_v2.hpp` `OnInitDevice` → `SetUpgradeInfos`). Our add-on does not set `use_resource_view_hot_swap`, so `resource_upgrade.hpp` (~line 1398) sets `clone_enabled = true` permanently at resource creation: the FP16 clones are used whether the HDR toggle is on or off. The aspect test (`resource.hpp`: `abs(w/h - bb_w/bb_h) <= 0.01`) passes for 962x542 (diff 0.003), 960x540 (0) and 482x272 (0.006). The bright pass loses its implicit [0,1] clamp on input and output, so bloom is 2-5x hotter in bright areas. | **Ours** | Add-on loaded, HDR **off and on** | high (code); A/B for size |
| D | With HDR ON, the replaced composites drop `min(…,1)`. The swap chain applies `pow(x, 2.2)` to overrange gamma-space values and only then rolls off between paper white and peak (`rolloff_start = min(1, 0.5*peak/paper)` = 1.0 at 1000/203). Over-lit ground and the unclamped bloom end up at 2.5-10x paper white, then compressed to 400-1000 nits over large areas. | **Ours** (addon design) | HDR on | high (math) |
| E | The four replaced tonemap shaders are never used, so the comment in `dw6_tonemap.hlsli` ("DW6's HDRLighting-style tonemap passes") does not describe the live path. It does no harm. | Ours (dead code) | — | high |
| F | No sRGB double conversion by the game: there is no `push 0xC2` (`D3DRS_SRGBWRITEENABLE`), and `FUN_00625FE0` never sets `D3DSAMP_SRGBTEXTURE` (11). The HDR-off proxy decodes with sRGB and the HDR path with 2.2, so the two modes differ slightly in the shadows. | Minor | add-on | med |

Not ruled in: an over-bright exe constant. Light colours are all data (`stg_env.bin`) and the scene scale is 1.0.

---

## 5. Softness (scope addition)

### 5.1 Is there a blur on the whole scene?

| Candidate | Finding | Conf. |
|---|---|---|
| Bloom haze | Yes, in effect. With T = 0.15 every pixel brighter than ≈0.15 adds B x its 1/8-res Gaussian. Mid-grey 0.5 gets +0.13 of blur (≈20% of its value), bright areas get +0.3, and more with the add-on (§3). This lowers local contrast and reads as soft and hazy. | high |
| Depth of field | `ksg2::CDX9PostEffectDOF` (slot 1; shaders 0x05C092BE, 0xA9615160, 0x862E692F, 0x685CD0ED, 0x0327D93D with `g_fCutoff`). It is driven by the **gameplay camera**, see §5.3. Off at rest. | high (mechanism) |
| Motion/zoom blur, feedback blur, monotone, sepia | Event-only: Musou and special moves (`FUN_0058E540` called from 0x574849, 0x57BBFD, 0x57C2C7, 0x57C368 with 45-135 frame windows), mutually exclusive (`FUN_0058EC00` priorities). | med |
| Whole-scene downsample | **None.** The scene targets are full size (§1.1), and the composite reads the scene 1:1. | high |
| D3D9 half-texel blur | Not present. The post VS (0xF90E7147) adds `g_vecPosOffset` = `-0.5/rtW`, `-0.5/rtH` (`FUN_006818F0`, constant 0x7249E8 = -0.5) before mapping to NDC, which is the correct D3D9 pixel-centre fix. | high |
| FXAA (ours) | Default ON (`post_aa=1`). FXAA softens texture detail. | high |
| Texture magnification | 256-512 px stage textures stretched at 4K (TODO §3). | high |

### 5.2 Post-process target sizes

Every post target scales with the scene. None is a fixed size like 1024x512.

- Scene targets: 100% (view width x 16:9 view height).
- Bloom: 1/4 and 1/8 (+2 px borders), see §3.
- DOF: format request 9 in `FUN_00681D70`; the sizes were not decoded **[open]**, probably 1/4.
- Shadow map: fixed 1024² (raised by `shadow_scale`).

So at 4K the bloom blur keeps the same screen-space radius as at 720p. Nothing is resampled at 4K except the bloom and DOF layers, which are low-pass by design.

### 5.3 The camera-driven DOF **[proven]** mechanism

- `FUN_00413D60` (camera init) sets the camera's post controller type to 1 = DOF: `0x413E97 C7 80 CC 00 00 00 01 00 00 00` (`mov [eax+0xCC], 1`). The other init at 0x413D21 uses type 6, which `FUN_0058E350` ignores (`type < 6` required).
- The camera update (`FUN_00414xxx` switch, line ~15240 in the decomp) calls `FUN_0041AEC0` every frame (single player only: `FUN_00528700` bit 0 clear). It picks a target strength: 0 by default, **3.0** (`DAT_00755410`, .data) when camera +0x28 == 1 and the timer +0x38 > 479 frames (8 s), and **7.0** (`DAT_00724920`) when camera +0x2C == 2. It fades over 60 frames (+0xE0 = 0x3C).
- `FUN_0058E350` writes DOF near = 64.0 (0x6F502C) and far = 150000 / 50000 / 10000 by FOG DISTANCE into manager +0x34/+0x38, and the strength into +0x3C. It then calls `FUN_0058EBA0(type 1, enable = strength > 0.0)` (0x58E48B-0x58E4B9). The enable only happens with LIGHTING on.
- So at rest there is no DOF. In the two camera states, which still need identifying (probably an idle or auto camera, and a special camera mode), the background is blurred **[open]**.

### 5.4 Texture sampling

`FUN_00625FE0` (texture bind) sets the sampler state from each texture context. ADDRESSU/V/W come from +0x8/+0x9 nibbles via table 0x70E45C. MAG/MIN/MIP filter come from +0xA/+0xB via 0x70E2E4 / 0x70E384. MAXMIPLEVEL comes from +0xD (state 9), MAXANISOTROPY from +0xC via 0x70E278 (1, 2, 4, 6, 8, 10), and **MIPMAPLODBIAS from the float at +0x10** (state 8, 0x626219-0x62622E). The writers of +0x10 and +0xD (the defaults, and whether TEXTURE QUALITY +0xF8 changes them) were not traced **[open]**. Our `Hook_SetSamplerState` (`src/gfx/d3d9_hooks.cpp`) turns every LINEAR/ANISOTROPIC min filter into anisotropic 16x. On full-screen 1:1 quads that is equivalent to linear, so it adds no blur. At 4K most stage textures are magnified, so LOD bias would barely matter.

---

## 6. Constants and addresses

| Item | Address | Value / bytes |
|---|---|---|
| Options singleton, LIGHTING / SHADERS | 0x7B2A88 +0x100 / +0x104 | 0 = on/high |
| FP16 capability gate | `FUN_00407B10` 0x407B1D | `CheckDeviceFormat(..., 0x71)`; failure forces LIGHTING off |
| Post-effect manager | `DAT_0075C59C` | +0x1C S, +0x20 T, +0x24 B, +0x28 star, +0x2C scene, +0x30/+0x31 flags, +0x34/+0x38/+0x3C DOF near/far/strength, +0x54 Musou flash frame, +0x58 + (player*6+slot)*0xC enable bytes |
| Env → manager copy | 0x49BE1F-0x49BE5E | `fld [esi+0xF0] ... movss [eax+0x28],xmm2; mov [eax+0x30],cl; mov [eax+0x31],dl` |
| Bloom render entry | 0x67E840 (thunk) → 0x680D30 | `8B 49 0C E9 E8 24 00 00` / `83 EC 14 53 55 56 57 8B F9` |
| Bloom call site | 0x58F29E (call at 0x58F2A2, rel32 at 0x58F2A3) | `8D 46 1C 50 E8 99 F5 0E 00`; the only direct call of 0x67E840 in .text |
| Bright pass shader | exe 0x6F08A0 (file 0x2F08A0), 428 B, CRC32 0x8E2D6485 | c16 scale, c17 threshold |
| Composite shaders | 0x6F0EE8, 0x6F10E8, 0x6F1280, 0x6F1418 | §3 |
| Dead HDRLighting blobs | 0x6E8C58-0x6ED010 (0x505D202C ... 0x2E02ABDC, incl. 0xE87C1C3B, 0x4377DC48, 0x36A4B183, 0x36D1BBC4, 0x195AE9AF, 0x4F8EB24B) | no xrefs (`ptrscan.py`, objdump immediates) |
| Env presets in memory | `DAT_0074E140` (10 x 0x100) | loaded by `FUN_0049B480` |
| Map → preset | `FUN_0049BFC0` | §2.2 |
| Camera DOF type | 0x413E97 | `C7 80 CC 00 00 00 01 00 00 00` |
| Camera DOF strengths | `DAT_00755410` (.data) = 3.0, `DAT_00724920` = 7.0 | read at `FUN_0041AEC0` |
| Post VS half-pixel | `FUN_006818F0`, 0x7249E8 = -0.5 (double) | correct |
| Format table | 0x70E2F0 | 32, 21, 114, 113, 116, 75, DXT1/3/5, ... |

---

## 7. Fix options

### 7.1 Lighting / "blown out" (ranked by value / risk)

| Rank | Fix | How | Value | Risk | A/B |
|---|---|---|---|---|---|
| 1 | **Restore the vanilla bloom clamp with the add-on loaded** | Ship an always-on replacement for bright pass **0x8E2D6485**: `c = saturate(tex2D(s0,uv).rgb); out = saturate(c * max(length(c)*0.57735 - c17, 0) * c16)`, with alpha as the original. It must **not** use the `hdr_enabled` `on_replace` gate (add its own `on_replace` returning true). Alternative: register the FP16 upgrade by exact backbuffer size instead of aspect (drop `.aspect_ratio = BACK_BUFFER`). That keeps all 1/4 and 1/8 targets 8-bit, but on non-16:9 displays the scene target height is the 16:9 view height and would no longer match. The shader route is the safer one. | high: fixes HDR OFF, and most of HDR ON | low | yes, 3-way: no add-on / add-on HDR off / HDR on, same spot on a preset-0 map (e.g. map 0) |
| 2 | **Bloom strength and threshold setting** (e.g. Off / Soft / Vanilla, or two sliders) | Hook the prologue of **0x680D30** (`83 EC 14 53 55 56 57 8B F9`, 9 bytes, whole instructions; thiscall with `ecx` = the BloomStar object, one stack arg `float* p`, `ret 4` at 0x680E09), or retarget the rel32 of the call at **0x58F2A2** (its only direct caller, through the thunk). Do **not** detour the thunk 0x67E840: a 5-byte jmp there splits its `jmp rel32`. Copy `p[0..4]` plus the two flag bytes, apply `T' = max(T, user_T)` and `B' = B*user_scale`, star likewise, clear the flags for Off, and call the original with the copy. This is per frame, so Musou flashes and weather blends keep working. Data-only alternative: a loose `stage/env/stg_env.bin` with file offsets `4 + p*256 + 0xE0..0xF1` edited (static, per map). | high: haze and blow-out, and also sharpness | low | yes |
| 3 | **HDR highlight handling** | In the replaced composites (0x54C57EB4 and the other three), build `sdr = min(scene*s + B*bloom, 1)` as vanilla. Let only the scene's own overrange extend: `hdr = sdr + k*max(scene*s - 1, 0)`, with `k` a "highlight strength" passed in a free constant register. The DLL can `SetPixelShaderConstantF(c20, ...)` when `post_aa.cpp` sees a composite bound, because ps_2_0 cannot read RenoDX's c50+. In the swap chain, compress in linear light from paper white with a proper curve rather than decoding gamma-space overrange with 2.2 (or cap the overrange before decoding). | high for HDR users | medium (tuning) | yes, several maps (presets 0, 4, 5) |
| 4 | Light-scale clamp (optional, changes KOEI's look) | Scale the key/fill colours (file 0x90-0xC0) and/or ambient (0x30/0x40) by 0.85-0.9 in `DAT_0074E140` after `FUN_0049B480` returns, or via the loose `stg_env.bin` | medium | low | yes |
| 5 | Clean-up | Remove the four dead tonemap replacements from `src/hdr` (or keep them, they never run) and fix the `dw6_tonemap.hlsli` comment. Change TODO §4 "SHADERS" to "LIGHTING". | none visual | none | no |

### 7.2 Sharpness (ranked)

| Rank | Fix | How | Value | Risk | A/B |
|---|---|---|---|---|---|
| 1 | Bloom haze | §7.1 #1 (clamp) plus #2 with a higher threshold (T 0.15 → 0.5-0.7 keeps glow on highlights only) or a lower B | high | low | yes |
| 2 | FXAA off, or a sharper AA | The setting already exists (Anti-aliasing: Off). Test Off vs FXAA at 4K. SMAA is TODO §3. | medium | none | yes |
| 3 | Camera DOF | First find when it triggers (in game: stand still 8+ s, and try camera modes). To disable it: patch **0x413E9D** byte `01` → `06` (controller type 6 is ignored, as at 0x413D21). Do not zero `DAT_00755410`: `FUN_0049BEE0` also reads it. | medium (if it triggers in play) | low | yes |
| 4 | Texture detail | Upscaled stage banks through `mods\` (TODO §3) | high | effort | — |
| 5 | LOD bias | Possible but low value at 4K (§5.4). Force `D3DSAMP_MIPMAPLODBIAS` in `Hook_SetSamplerState` only for distant terrain if needed. | low | low | yes |

Post buffers need no scaling fix: they already scale with resolution (§5.2).

---

## 8. Open items

- Which light set (0 or 1) feeds stage objects and which feeds characters; the exact roles of file 0x00-0x2F and 0xD0 (scattering, sky or water). Trace the `Scat`/`ambLit` upload. The semantic table is at 0x6E7D80 (name, type, offset records, e.g. `ambLit` 0x6E7E18, `litCol` 0x6E7E68).
- Quality preset tables in `FUN_005C5570` (MEDIUM vs HIGH per row).
- DOF target sizes (`FUN_00681D70`) and the camera states behind +0x28 == 1 and +0x2C == 2. +0x28 is the mode passed in `eax` to `FUN_00414C70` from `FUN_00413FC0` (0x4142AD `mov eax,[esp+0x30]`, call at 0x4142B9); the source of that stack slot was not resolved.
- Dead-shader proof covered the 11 blob starts; a scan of every dword in 0x6E8C58-0x6ED0D0 for references was not done.
- Default writers of the texture-context LOD bias (+0x10) and max mip (+0xD).
- How the scene reaches the backbuffer with LIGHTING OFF (no composite).

---

## 9. Implemented: bloom clamp, bloom settings, HDR highlights

Built 2026-12-13, not yet tested in game. Files: `src/hdr/0x8E2D6485.ps_2_0.hlsl` (new), the four composites `0x4C56B154` / `0x54C57EB4` / `0xF3A84187` / `0xE24E04AC`, `src/hdr/addon.cpp`, `src/hdr/shared.h`, `src/hdr/swap_chain_proxy_pixel_shader.ps_5_x.hlsl`, `include/dw6ov_api.h`, `src/core/config.cpp`, `src/gfx/overlay.cpp` (the DLL's own fallback menu has the same three sliders).

### 9.1 Fix 1: bright pass clamp (HDR on and off)

- The original shader is the 428-byte blob at exe file offset 0x2F08A0 (VA 0x6F08A0). It is the same as `extracted/shaders/0x8E2D6485.ps_2_0.cso` (made by `tools/shaders/dump_shaders.py`). Its CRC32 is 0x8E2D6485, computed over the whole token stream from the version token to the END token `FFFF0000`, CTAB included. That is what RenoDX hashes (`utils/hash.hpp`, polynomial 0xEDB88320, the same as zlib). Only one code reference reaches the blob (0x683566). The look-alike bright pass 0xB73A49B3 (0x6F16A8, c0/c1) has none and was left alone.
- The replacement is rebuilt from the disassembly like the other `src/hdr` shaders: `c = saturate(sample)`, then `rgb = saturate(c.rgb * max(length(c.rgb)*0.57735 - (T + offset), 0) * S) * strength`, with alpha = `saturate(sample.a)` passed through as in the original (`mov oC0, r0`). fxc output: 14 slots, c16/c17 as in the original.
- `addon.cpp` gives this hash its own `on_replace`, which always returns true, so it applies whether or not the HDR toggle (or Windows HDR) is on. Every other replacement keeps the `hdr_enabled` gate.
- What is still not vanilla:
  - The 4x4 downscale before the bright pass still averages the unclamped FP16 scene. The clamp therefore happens after averaging, where vanilla clamped before. Around small over-lit spots (a 1.5 pixel next to 0.5 ones) the bright-pass input is a little higher than in vanilla.
  - 8-bit quantisation is not emulated.
  - Alpha-blended effects drawn over over-lit scene pixels blend against the unclamped value.

  All three are small next to the 2-5x this fixes.

### 9.2 Fix 2: bloom strength and threshold

| ini (`dw6overhaul.ini`) | Menu (L3+R3 / F10; also ReShade's Home page), section | Default | Range | Meaning |
|---|---|---|---|---|
| `[Quality] bloom_strength` | Image Quality: "Bloom strength" (`ov_bloom_strength`) | 1.0 | 0-2 | Multiplies the clamped bright-pass output. The blur and the composite are linear, so this equals scaling the bloom weight B. 0 = no bloom. |
| `[Quality] bloom_threshold` | Image Quality: "Bloom threshold" (`ov_bloom_threshold`) | 0.0 | 0-0.8 | Added to the per-map T (0.10-0.35, §2.2). +0.3 to +0.5 limits the glow to highlights. |
| `[HDR] hdr_highlight_strength` | HDR: "Highlights" (`ov_hdr_highlight_strength`) | 1.0 | 0-3 | Fix 3, §9.3 |

- Old ini files keep working. `config::Load` uses the default for a missing key and writes it back. The fields are appended to `DW6OV_Settings`, and the add-on checks `struct_size` before reading them. With an older `dinput8.dll`, or none, the add-on uses its own slider values, stored by RenoDX in ReShade.ini.
- Mechanism: the add-on's bright-pass `on_replace` (called at draw time, right before the replacement is bound) calls `push_constants(pixel, layout 0, param 5, 31*4, 4, …)`. ReShade's D3D9 backend turns that into `SetPixelShaderConstantF(31, …)`. No game pixel shader reads c31: I checked all 129 dumped pixel shaders in `extracted/shaders` (exe, stage, action, effect, UI): c30 and c31 are unused. The value is encoded so that zeros (never pushed) mean vanilla: x = strength - 1, y = threshold offset. Values are refreshed every frame in `OnPresent`.
- Side effects:
  - The bright pass also feeds the star (`+0x68`), so strength scales the star layers too, including the Musou star flash (preset 5 maps also have the star always on).
  - The per-map and weather-blended S, T and B still come from the game unchanged. The setting is relative to them.
- The 0x680D30 hook in §7.1 is no longer needed for this. It remains the way to change B without touching the star, if that is ever wanted.

### 9.3 Fix 3: HDR highlights (HDR on only)

- Composites (still gated on HDR): `color = min(scene*s + B*bloom [+ k*star], 1)` on all four channels, exactly as vanilla; then `color.rgb += max(scene.rgb*s - 1, 0)`. Bloom and star never push a pixel past SDR white. Only the scene's own overrange is carried above 1.0. The scene-only composite 0xE24E04AC reduces to `scene*s` (rgb), which is what it already was.
- Swap chain: `linear = pow(saturate(c), 2.2) + hdr_highlight_strength * max(c - 1, 0)`, then the existing luminance roll-off from paper white to peak. The overrange is added in linear light (1.0 = paper white) instead of being decoded with 2.2.
  - Strength 0 is exactly the SDR clip.
  - At the default 1.0, a scene value of 1.5 lands at 1.5x paper white, where `pow` gave 2.4x. A value of 2.0 lands at 2.0x instead of 4.6x.
  - The curve has a knee at white: the slope drops from 2.2 to the strength, which is a mild compression.
- `ShaderInjectData` gained `hdr_highlight_strength` and 3 padding floats (8 floats). Only the D3D11 proxy reads it.
- The default 1.0 is my pick, not tuned. Tune it with §9.5 step 4.

### 9.4 Builds

- `cmake --build build/x86 --config Release --target dw6overhaul` built `build/x86/src/Release/dinput8.dll` with no warnings (also with the concurrent `texture_replace` fields, which are appended after these).
- `tools/build_hdr_addon.ps1` was an incremental re-glob of the existing build32.vs plus the one target. It built `external/renodx/build32.vs/Release/renodx-dynastywarriors6.addon32` and copied it to `build/dist/`. The C++ warnings are the same RenoDX/MSVC-header ones as before. fxc X3078 comes from RenoDX's `shaders/tonemap/aces.hlsl` (pulled in by `shared.h`) when the proxy shader is recompiled; it is not from our code.
- The generated `embed/shaders.h` contains `CustomShaderEntry(0x8E2D6485)`.

### 9.5 A/B test plan

For every capture, use the same save, the same map and spot, the camera still, and before any Musou. Set Options > Graphics LIGHTING to ON and take a screenshot.

- Maps: one preset 0 map (map 0, 15 or 18: S 2.5, T 0.15, B 0.30), one preset 4 map (2, 8, 16, 20 or 22: dim key, B 0.35) and one preset 5 map (4, 7, 17 or 21: star on, B 0.60). §2.2 has the map-to-preset table.

1. **Reference: no add-on.** Disable ReShade/RenoDX, for example by moving `renodx-dynastywarriors6.addon32` out of the game folder. This is vanilla 8-bit bloom.
2. **Add-on, HDR off** (overlay HDR toggle off), bloom 1.00 / +0.00. It should match step 1: the same glow width and strength on sunlit ground, sky and white armour.
   - The old add-on (before this fix) showed visibly stronger glow and haze here. If you still have it, compare once.
   - If the glow is gone entirely, the c31 push is not reaching the shader. Check that "Bloom strength" 0 vs 2 changes anything.
3. **Add-on, HDR on, Highlights 0.** Up to paper white this should look like step 2, at paper-white brightness. Bright areas clip like SDR.
4. **HDR on, Highlights 0.5 / 1.0 / 2.0.** Only areas that clipped in step 3 (sunlit ground, white cloth) should get brighter. Glow halos should not. Pick the value that looks like "bright sun" without large areas going glaring. Report the value so the default can be set.
5. **Bloom sweep** (HDR off, then once with HDR on):
   - Strength 0 / 0.5 / 1.0 / 1.5 at threshold +0.
   - Threshold +0.2 / +0.4 / +0.6 at strength 1.0.

   Expected: strength 0 removes all glow and the star. Threshold +0.4 removes the general haze but keeps glow on the sky and highlights, and the image should look sharper (§5.1).
6. **Musou** on a preset 5 map: the star flash still appears at strength 1, and scales with strength.
7. Also check: no change in menus or movies, and that FXAA on/off is unaffected.
