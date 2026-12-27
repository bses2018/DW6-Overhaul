# DW6 PC: anti-aliasing, supersampling and shadow shimmer

Target: `DW6_WIN.exe` (x86, D3D9, image base 0x400000). Sources: the Ghidra decomp (`extracted/re/DW6_WIN.exe.decomp.c`), the objdump of .text, raw reads of the exe, the shader disassemblies in `extracted/shaders/`, `external/renodx` (read only) and the runtime log `DW6 PC/dw6overhaul.log` from the user's last session.
All of this is static work. Nothing here has been run in game yet.
Labels: **[proven]** = quoted code, bytes or log lines show it. **[inferred]** = a reasoned reading not checked at runtime. **[open]** = unresolved.

---

## TL;DR

- **New: real MSAA of the battle view**, `scene_msaa` = 0 (default), 2, 4 or 8, live (§7). Tested outside the game on synthetic passes; not yet in the game.
- **The old key `msaa=4` has never done anything.** It stays inert and is not reused: every existing ini contains `msaa=4`, so giving it a meaning would switch MSAA on for everyone.
  - The game asks for `MultiSampleType 0` on every CreateDevice and Reset. Its ANTI-ALIASING option is greyed out on GeForce and in window mode, and `d3d9_hooks.cpp` only overrides a non-zero request. **[proven]** from the log: `game requested 3840x2160 ... msaa=0` and `present ... msaa=0`.
  - With LIGHTING on (the path this user runs), the 3D scene is drawn into non-multisampled **texture** render targets (§1). Back-buffer MSAA there would cover only the composite quad and the HUD.
  - What the game's own AA-on path renders is **[open]**: an older overlay note said enabling it "switches off the game's HDR bloom pipeline", which would mean drawing the scene straight into the multisampled back buffer (§1.1).
- **`render_scale` has no reader.** It exists only in `config.cpp` and `dw6ov_api.h`.
  - The supersampling that works today is picking a resolution above the monitor in Options > Display, for example 5120x2880 on a 4K screen (§2).
- **New: SMAA 1x**, as `post_aa = 2` (0 off, 1 FXAA, 2 SMAA; default stays 1).
  - It uses the reference SMAA (MIT) with the ULTRA preset, in the same slot as FXAA: after the final composite, before the HUD.
  - It runs on the HDR add-on's FP16 target.
  - If its setup fails, it falls back to FXAA.
- **The shadow shimmer is the shadow projection, not aliasing.** No MSAA, SMAA or FXAA can fix it.
  - DW6 uses `ksg2::CLSPShadowMapper`, a LiSPSM: a perspective-warped shadow map that is re-fitted to the camera every frame. It turns with camera yaw, warps with pitch and is never snapped (§4).
  - **New: `shadow_stable` (default 0).** It switches the mapper to the game's own uniform path. It then quantises the light-space extent and snaps the centre to whole shadow-map texels. It applies live.
- The PCF tap offsets are **not** stale at 8192. They are computed from the real texture size (§4.2).

---

## 1. Why back-buffer MSAA cannot reach the scene

| Evidence | Detail |
|---|---|
| Scene targets **[proven]** | `FUN_004232A0` creates 5 targets with `FUN_006257C0(w, viewH, 1, 1, 0)`. That reaches `IDirect3DDevice9::CreateTexture` (vtable +0x5C) with usage 1 = RENDERTARGET. The log shows `rt: texture 3840x2160 fmt=21 usage=0x1 from 6298F4 42332B`. D3D9 textures cannot be multisampled. |
| Scene depth **[inferred]** | The scene depth is created in the same function through the engine's surface callback (`engine+0x410`). Its descriptor is `{dev, w, h, 5 (D24S8), 0}`. The last field is the multisample type, matching the Reset path that refills `+0x10/+0x14/+0x18/+0x1C`. The log shows `rt: depthstencil 3840x2160 fmt=75 usage(ms)=0`. |
| Back buffer | It receives only the composite quad (`FUN_00680290`) and the HUD. The game requests no auto depth (`depth=0/0` in the log). |
| Game AA option | Greyed out by KOEI on GeForce and in window mode (overlay note, add-on tooltip). The log confirms the request is 0. |

### 1.1 The game's own AA-on path **[open]**

- `pp->MultiSampleType` comes from a table: the engine's device setup (around decomp line 362720) stores `DAT_0070E2D8[desc field]` into the present parameters. The option that feeds that field was not traced.
- The previous overlay note said turning the game's AA on switches off the bloom pipeline. If so, the AA-on frame likely draws the scene directly into the multisampled back buffer. That would give real geometry MSAA, but with no bloom or post effects and no HDR composite. That would also break FXAA/SMAA, which are keyed to the composite shaders.
- Unverified. The option is greyed out on GeForce and in window mode in any case.
- Next step: find which option feeds that table index, then read its readers. Options +0xD8 is a candidate (it sits right after windowed +0xD4 and is tested in the frame function at decomp ~10632).

### 1.2 Target substitution

Textures cannot be multisampled, but the game's target can be replaced on the device by a multisampled surface while the scene is drawn, and resolved into the texture afterwards. This is what `scene_msaa` does (§7).

## 2. Supersampling

- **Today:** Options > Display offers modes above the monitor (`resolution.cpp`), up to 5120x2880. 7680x4320 is excluded on purpose: the 32-bit address space at 8K is a risk, and this user also runs an 8192² shadow map and texture replacement.
  - **Without the add-on:** the D3D9 windowed `Present` stretches the larger back buffer to the window.
  - **With the add-on:** RenoDX's device proxy creates its D3D11 flip swap chain at the host back-buffer size (`external/renodx/src/utils/device_proxy.hpp`: `sc_desc.Width = host_resource_desc.texture.width`). DWM then scales it to the window **[inferred]**.
  - Either way the downsample is bilinear-class **[inferred]** and not under our control.
  - The HUD is rendered at the high resolution and scaled with the rest. That is fine.
  - **Cost:** 5120x2880 is 1.78x the pixels of 4K. Expect roughly 30% → 55% GPU on the user's card **[inferred]**.
- **`render_scale`:** no code reads it.
  - A real implementation that scales only the scene (HUD native, our own filter) needs:
    - the five scene targets and their depth enlarged at creation;
    - `SetViewport` and `SetScissorRect` scaled while they are bound;
    - a good downsample substituted for the composite's scene texture.
  - That is the same redirect-and-resolve machinery as §1, so it carries the same untestable risk. Not built.
  - Scaling the three `Res*` getters instead gives exactly what picking a bigger mode already gives.

## 3. SMAA 1x (`post_aa = 2`)

**Files:**
- `src/gfx/post_aa.cpp`
- `src/gfx/shaders/smaa_passes.hlsl`
- `src/gfx/shaders/smaa/` (the reference `SMAA.hlsl`, `AreaTex.h` 160x560 R8G8 = 179,200 bytes, `SearchTex.h` 64x16 R8 = 1,024 bytes, `LICENSE.txt`; byte counts checked against the size macros)

**Pipeline:**
1. Hook point and frame copy are unchanged from FXAA: the first draw with one of the four composite shaders (0xE24E04AC, 0x54C57EB4, 0xF3A84187, 0x4C56B154), then `StretchRect` of the frame into `g_copy`.
2. **Edges.** Luma edge detection into an A8R8G8B8 target, cleared to 0 every frame because the shader discards.
   - It is `SMAALumaEdgeDetectionPS` with one change. On a floating-point target, luma above 0.8 gets a C1-continuous knee towards 1.0. The add-on's values are gamma-encoded SDR with overrange above 1.0, so this keeps the 0.05 threshold meaning the same as in SDR.
3. **Blend weights** into a second A8R8G8B8 target, cleared every frame. Samplers: edges linear, AreaTex linear (A8L8, read `.ra` per `SMAA_HLSL_3`), SearchTex point (L8, `.r`).
4. **Neighbourhood blending** from `g_copy` and the weights back into the frame.

**Details:**
- **Shaders:** ps_3_0/vs_3_0, compiled by fxc in CMake into `smaa_{Edge,Blend,Neighbor}_{ps,vs}.h`. The blend PS uses about 440 of 512 slots.
- **State:** a D3DSBT_ALL state block restores everything except the render target and depth. Those are saved by hand, and depth is NULL during the passes. Viewports are reset after each `SetRenderTarget`.
- **Samplers** are set through `gfx::SetSamplerStateDirect`, below the forced-anisotropy hook, so filtering is exact bilinear or point. FXAA now uses this too. Before, the hook silently turned its LINEAR into 16x anisotropic, which is likely harmless with `tex2Dlod` but was not intended.
- **Lookup textures** live in D3DPOOL_DEFAULT, filled from a SYSTEMMEM copy with `UpdateTexture`, so this works on D3D9Ex as well. If the device refuses A8L8 or L8, they fall back to A8R8G8B8 with the same channel selects. They are released on Reset with the other targets.
- **HDR add-on:** the two SMAA targets are screen-shaped 8-bit render targets, so RenoDX upgrades them to FP16, as it does `g_copy`. This is harmless. Nothing branches on their format.
- **Cost [inferred]:** about 0.5-1 ms at 4K on a current GPU. Memory is 2 x 66 MB (FP16 under the add-on; 2 x 33 MB otherwise), plus the existing 66 MB frame copy.
- **What it fixes:** geometry and high-contrast edges, with less texture blur than FXAA. It is spatial only, so it does nothing for temporal shimmer: shadows, sub-pixel foliage, specular crawl.

## 4. Shadow shimmer

### 4.1 The mapper **[proven]** unless marked

- **Setup:** `FUN_0040EE60` creates the map: a square A8R8G8B8 colour target (depth encoded in RGB) plus D24S8. The overhaul raises the size with `shadow_scale` (quality.cpp). This user runs 8192.
- **Class:** `ksg2::CLSPShadowMapper`, vtable 0x6E7608 = {0x66DAD0, 0x6724E0, 0x672D20, **[3] 0x66E260**, **[4] 0x66E870**, 0x66E7B0, [6] 0x672E30 caster pass, 0x673030, [8] 0x674410 receiver bind}. The ctor is `FUN_0066D9B0` (`66D9CE mov [esi], 0x6E7608`).
- **Per frame** (`FUN_00491070`):
  1. `FUN_0040F4D0` builds a shadow camera from the game camera (near 100, far 7500), sets the light (type 1 = directional), adds one focus box (eye..target ± 5000), then calls vtable[3].
  2. `FUN_0040F7C0` culls stage casters against the focus body, adds a ±1000 box around the player and boxes 3000-6000 ahead, then calls vtable[4].
- **LiSPSM gate:** vtable[3] stores cosγ = dot(viewDir, lightDir) at +0x4BC. LiSPSM runs while `|cosγ| < [+0x4C0]`. The ctor sets 0.99 (`66DA8A fld [0x6E7600]`, the only reader of 0x6E7600). The gates are at 0x66E4EA (vtable[3]), 0x66E889 (vtable[4]) and 0x66E7BF (vtable[5]).
- **LiSPSM path:**
  - The light view (`FUN_0066DCC0`) has axes −L and normalize(viewDir − cosγ·L), with origin at the eye, so the basis **turns with camera yaw**.
  - n_opt is recomputed every frame (`FUN_0066D2F0`).
  - The fit (`FUN_0066D6A0`) writes the AABB midpoint and half-size into the final matrix at **this+0x18**. Nothing is rounded.
- **Uniform path:** vtable[4] → `jmp 0x6743B0` → (type 1) `FUN_00673530`.
  - Its basis comes from the light direction and world up, so it is fixed in the world.
  - It is still re-fitted to the focus box every frame: the centre and extent are continuous and unsnapped.
  - Vanilla uses it only when looking almost straight along the light.
- **Matrix layout:** row vectors, `clip_j = Σ p_i·m[4i+j] + m[12+j]` (`FUN_0066CC70` ortho, `FUN_0048EAC0`). The caster pass (`FUN_00672E30` → `FUN_006727E0(this+0x18)`) and the receiver bind (`FUN_00674410`) both read this+0x18 after vtable[4].

### 4.2 Sampling **[proven]**

- **Receivers.** All share one PCF and take the shadow coordinate in `t1`:

  | PS | Shader | scSM | sdplane | Sampler |
  |---|---|---|---|---|
  | 0xE6B834AB | StageObj | c2 | c3 | s1 |
  | 0x9FB4F212 | ActionRSTD / RCSTD | c2 | c0 | s1 |
  | 0xD796AC6C | StageObjB* | c1 | c2 | s1 |
  | 0xC363FD27 | LandscapeBlendShadow | c27 | c2 | s0 |
  | 0xD672DDB7 | Water_2_0 | c0 | c1 | s0 |
  | 0x53A40F31 | Water_3_0 | c8 | c9 | s0 |

- **PCF:** 2x2 bilinear-weighted. Depth is decoded with `dp3 rgb, (0.99609375, 0.00389099121, 1.52587891e-5)` and compared with `saturate(z/w)`.
- **The taps are not stale.** `scSM` = {1/w, 1/h, w, h} is computed in `FUN_00674410` from the bound texture's real size (`67444A movzx ecx, word [eax+0x20]`). `scSM2` is {−1.5/w, −1.5/h, 2/w, 2/h}.
- **Filtering:** the map is sampled POINT / CLAMP with no mips (`FUN_00672D20`, tables 0x70E2E4/0x70E384). The overhaul's anisotropy override only touches LINEAR or ANISOTROPIC min filters, so it never reaches the map. That is correct: linear filtering would corrupt the RGB-encoded depth.
- **Bias:** constant, about 0.0005 of the fitted z range (`sbias` set at 0x40EED3/0x40EEE5).

### 4.3 Causes

1. **Primary [inferred]:** the LiSPSM basis, warp and fit change continuously with the camera, so the texel grid swims across the ground. More resolution makes the texels smaller but cannot stop the swimming.
2. **Secondary [inferred]:** at 8192, with LiSPSM's dense near region, the map can be denser than the 4K screen. Each pixel then point-samples a finer signal with no mips, and the 1-texel kernel sparkles.
3. **Ruled out:** stale PCF offsets.

### 4.4 Fix: `shadow_stable` (`src/game/shadow_stable.cpp`)

- **Hooks:** vtable slots 3 and 4 are replaced (slot addresses 0x6E7614 / 0x6E7618).
  - Install checks: both slots still hold 0x66E260/0x66E870, the ctor bytes at 0x66DA8A are `D9 05 00 76 6E 00 D9 96 C0 04 00 00`, and 0x6E7600 = 0.99f.
  - The methods are thiscall with no stack arguments and do not read EDX. The wrappers are `__fastcall(self)`.
- **Before vtable[3] and vtable[4]:** `+0x4C0` = 0 when the setting is on, or 0.99 (stock) when it is off. All three gates then take the uniform path, and toggling is live.
- **After vtable[4]**, if the matrix is orthographic (m3, m7, m11 ≈ 0 and m15 ≈ 1) and the map size is sane (the u16 at `[this+0x100]+0x20`, 256..16384), for x and y:
  1. Decompose: `h_j = 1/|a_j|`, `u_j = a_j·h_j`, centre `c_j = −m[12+j]·h_j` (world units along a world-fixed axis).
  2. Quantise the half extent: `H_j = 2^(ceil(4·log2(1.02·h_j))/4)`. It grows at once when the fit exceeds it and shrinks only when the fit falls below 0.6·H, so the extent changes rarely.
  3. Snap the centre: `c'_j = round(c_j / texel)·texel` with `texel = 2H_j/size`.
  4. Rewrite the column: `m[j], m[4+j], m[8+j] = u_j/H_j` and `m[12+j] = −c'_j/H_j`.
  - The z column (depth range and bias) and the w column are the game's own.
  - Coverage is always at least the game's fit, so the casters it culled in still fit.
- **Log:**
  - `shadow_stable: mapper ... active, light type 1` on the first frame (proves the hooks fire);
  - the first fit (`first fit ... half extents ...`);
  - the first 32 extent changes;
  - a one-time line if it skips (non-orthographic matrix or unreadable map size).
- **The setting is latched** in vtable[3], so vtable[4] of the same frame always takes the same path.
- **Calling convention [proven]:** vtable[3] ends in a plain `ret` (0x66E79C) or a tail `jmp 0x674360`; vtable[4] in `jmp 0x6743B0`. Neither reads EDX. The only ctor call is 0x4105FE in `FUN_00410580`, called from `FUN_0040EE60`.
- **Expected look [inferred]:** shadow edges stay still while the camera pans, rotates or follows the player. The texels are world-anchored and move only in whole-texel steps.
  - Near shadows lose LiSPSM's extra density. At 8192 with a fit of roughly ±6000 that is about 1.5 world units per texel: use 4096 or 8192.
  - The extent changes when the focus box grows past a step, a one-frame re-quantisation that should be rare.
- **Cost:** a few dozen float operations per frame. GPU cost is unchanged.

### 4.5 Next if needed (not built)

- **Wider PCF against the distance sparkle** (cause 2): replacement receiver PSs by bytecode CRC, as `src/hdr` does, keeping every register in the table above.
  - Use a 4x4-texel kernel with bilinear edge weights, about 17 tex and 80 ALU. That needs ps_2_b, which pairs legally with the game's vs_2_0. Water_3_0 stays ps_3_0.
  - Alternatively, lower `shadow_scale` to 4096 once `shadow_stable` is on, so the map is less dense than the screen.
- **[open]:**
  - the runtime size of the focus AABB (read the log line);
  - whether the sdplane fade (`FUN_00675F60`, gated by flag 0x400) is refreshed every frame;
  - the water VS shadow constants.

## 5. What to look at in game

1. **Anti-aliasing = SMAA** (overlay > Graphics, or the add-on's Graphics section).
   - Compare edges on buildings, gates and spears against FXAA, and texture sharpness on the ground. The HUD must stay crisp.
   - With HDR on, check that bright sky edges are smoothed and that there is no colour shift.
   - The log should show `post_aa: SMAA 1x on 3840x2160, frame format 113`. `SMAA setup failed, using FXAA` means it fell back.
2. **Stable shadows = On.** Stand still, then rotate and pan the camera over shadowed ground (castle walls, trees, crowds).
   - The edges should stop crawling.
   - Check that distant shadows still appear and that nothing is clipped at the edge of the view.
   - Read the `shadow_stable:` log lines for the extent.
   - A/B at shadow resolution 4096 vs 8192.
3. Supersampling A/B: Options > Display 5120x2880 vs Native, with SMAA on.

## 6. Risks

- **SMAA:** untested. The likeliest failure modes:
  - it has no visible effect: the edges are not found, so check the log for the fallback line;
  - a dark or garbage frame: a state-restore problem, the state block or depth;
  - the A8L8 or L8 lookup textures are refused through ReShade: the A8R8G8B8 fallback covers this.
- **shadow_stable:** untested.
  - The uniform path is the game's own but was rarely exercised in vanilla.
  - If the matrix is not orthographic, the stabiliser skips itself and only the uniform switch applies.
  - Split screen, where it may run per viewport, shares one hysteresis state.
  - Turning the setting off restores stock exactly.
- **`msaa` and `render_scale`:** unchanged (inert). For `scene_msaa` see §7.6.

---

## 7. Scene MSAA (`scene_msaa`)

Files: `src/gfx/scene_msaa.cpp` (game side), `src/gfx/scene_msaa_core.h` (device side, no game code), `src/gfx/shaders/scene_msaa.hlsl`, `tests/scene_msaa_test.cpp`.

### 7.1 The frame, and which part is multisampled

`FUN_0040bc20` renders the battle; both lighting settings take this path. Per view (one, or two in split screen) **[proven, static]**:

| Step | Function | Target / depth | With `scene_msaa` |
|---|---|---|---|
| Bind and clear (0xFF323232, z 1, stencil 0) | `FUN_00625390` | texture [3] ([3], [4] in split screen) + scene D24S8 | stock |
| Post effects prepare; may bind their own source texture with the same depth and clear it the same way | `FUN_0058ec90`, `FUN_0058efb0` | [1] or [3] + scene depth | stock |
| **The whole 3D scene** | `FUN_0040b410(view)`, `__stdcall`, two callers (0x40bcfc, 0x40bfb7) | as above | **multisampled, then resolved** |
| Bloom, depth of field, composite, and `post_aa` right after the composite | `FUN_0058f230` | [3] and small targets | stock, on the resolved image |
| **Icons over units' heads** | `FUN_0054c760(EAX = view)` | [3] + **scene depth** | **multisampled again, then resolved** |
| Quad of [3] to the back buffer, then the interface | | back buffer | stock |

- The icons are why one resolve is not enough. `FUN_00554190` switches the depth test on for them, and `FUN_0055a3a0` gives them the unit's projected z/w (`local_1b4 = local_158 / fVar21`), so a wall hides them. During the scene pass the game's own depth surface holds nothing but its clear, and Direct3D 9 cannot resolve depth. So the finished frame is drawn back into the multisampled target (one quad, unclamped), the icons are drawn against the multisampled depth, and it is resolved a second time. The frame outside the icons is bit-identical after that (tested). Without icons on screen the pass is skipped.
- Menus, movies, shadow maps, character selection and the camp never call these two functions. Scenes drawn there straight to the back buffer get no MSAA.
- The engine applies a changed target only at the next draw (`FUN_006251b0`, dirty flag +0x91 of the device object `DAT_0075c650`) and batches 2D primitives (+0xC0, `FUN_00627ce0`). Both are flushed before a pass starts and before it ends.

### 7.2 The substitution

- **Why at the device and not in the engine's target creation:** the targets are textures, which cannot be multisampled, and the post effects sample them. Replacing them at the device for the length of one call leaves the engine's own records and every consumer alone.
- `SetRenderTarget` and `SetDepthStencilSurface` are hooked. While a pass runs, the scene target S is answered with a multisampled surface, and the scene depth D with a multisampled D24S8. Any other target gets exactly the depth surface the game asked for. The depth surface is always unbound before the sample count of the target changes (the rule comes from SM5MOD).
- **Where to resolve to:** not S, but the surface `GetRenderTarget` returned before the swap. The HDR add-on redirects screen-shaped targets to FP16 copies when they are bound; a copy between surfaces that were not textures is not redirected, so a resolve into S would leave the copy empty (a grey frame). The multisampled surface takes its format from that surface: FP16 with the add-on, A8R8G8B8 without.
- `StretchRect` from S during a pass resolves first. A write into S, or a second render target, ends the pass: what is drawn so far is kept, the rest of that frame goes to the game's own target, and MSAA is off for the session. `SetTexture` of S during a pass resolves first; no such reader is known (the only code that names [3] is `FUN_0040bc20`).
- Level: the highest of 8, 4, 2 up to the setting that `CheckDeviceMultiSampleType` allows for the colour **and** the depth format. If creating the surfaces fails, the next lower level is tried.
- **Off** means nothing is hooked: the hooks go in at the first Present with the setting on. After switching it off again in the same session they stay but only pass calls on, and the surfaces are released.
- The setting is live in both directions.

### 7.3 What it does not smooth

- **Alpha-tested foliage, hair and cloth fringes.** MSAA works on triangle outlines; an alpha-tested edge lies inside a triangle. Alpha to coverage (the NVIDIA `ATOC` and AMD `A2M1` FOURCC switches in Direct3D 9) would cover it, but SM5MOD found that this engine has alpha blending on during all of its alpha-tested hair and foliage draws, which silently disables `ATOC`. It would take a tracker that turns blending off per draw and turns it back on for real transparency. **Not built**; SMAA after the resolve covers part of it. **[SM5MOD's finding, not re-checked on our exe]**
- Shimmer inside textures (that is anisotropic filtering) and the shadow edges (§4).
- **Very bright edges in HDR.** Averaging the samples of an FP16 target happens before tone mapping: an edge between a 3.0 highlight and a dark wall stays above 1.0 for most coverage values and looks jagged where the composite clips it. Lit surfaces reach about 1.3 to 1.6 (lighting.md §2), so this mostly concerns effects and sky. A tone-weighted resolve needs the individual samples, which a Direct3D 9 shader cannot read. SMAA runs after the composite on the final values and catches what is left, so keep `post_aa = 2` with it.

### 7.4 Known difference: passes that borrow the scene depth

`FUN_0057ea40` (a heat-haze or splash type of effect, drawn by the objects whose vtables hold 0x57E2C0, 0x57F290 and 0x57F600) draws during the scene into texture [0] with the scene's depth bound. With MSAA that depth surface is only cleared, so the effect is not hidden by what stands in front of it. It lands in [0], which other effects sample, not in the picture directly. The log counts these passes (`other targets with the scene's depth`). If something shows through walls, that is the first suspect; the fix would be to give [0] a multisampled twin as well.

### 7.5 Cost

Measured with `scene_msaa_test bench` on an RTX 4090 at 3840x2160 while another program also used the GPU, best of three runs. Video memory from DXGI, one process per row, minus the row without MSAA. "Per layer" is one full-screen layer of simple geometry; the battle draws several.

| Format | Level | Video memory | 32-bit address space | Per layer | Resolve | Icon pass incl. its resolve |
|---|---|---|---|---|---|---|
| A8R8G8B8 (no add-on) | off | 0 | 0 | 0.03 ms | | |
| | 2x | 128 MB | 0 | 0.07 ms | 0.03 ms | 0.05 ms |
| | 4x | 255 MB | 0 | see note | 0.06 ms | 0.2 ms |
| | 8x | 510 MB | 0 | 0.33 ms | 0.10 ms | 0.3 ms |
| FP16 (HDR add-on) | off | 0 | 0 | 0.05 ms | | |
| | 2x | 192 MB | 0 | 0.11 ms | 0.10 ms | 0.2 ms |
| | 4x | 383 MB | 0 | 0.24 ms | 0.14 ms | 0.4 ms |
| | 8x | 765 MB | 0 | 0.51 ms | 0.30 ms | 0.5 ms |

- Note: the A8R8G8B8 4x runs with one process per row were disturbed by the other program; 0.17 to 0.32 ms in the runs with all levels in one process.
- The surfaces are never locked, so the driver maps nothing into the game's address space: free address space did not change at any level. `GetAvailableTextureMem` is no use here, it counts such a surface as if it had one sample.
- In the game the log gives the real numbers: `GPU scene .. ms + resolve .. ms`.

### 7.6 Log and failure behaviour

The lines, with N or .. for the numbers:

```
scene_msaa: 4x on 3840x2160, target format 113, depth format 75, about 379 MB of video memory; free address space .. MB
scene_msaa: 4x on 3840x2160 (format 113), N frames: N scene + N icon passes, N resolves per frame, GPU scene .. ms + resolve .. ms
scene_msaa:   scene read while drawing 0, passes left alone 0, other targets with the scene's depth N, scene with another depth 0
scene_msaa: off for this session: <reason>
```

- The second line comes every ten seconds in a battle; the third only when one of its counts is not zero. "Scene with another depth" above zero means part of the scene was drawn without a depth test: report it.
- Before first use a new pair of surfaces is checked while the frame is still empty: is the multisampled target really bound, and does the resolve work? If not, the frame is drawn the stock way and MSAA stays off for the session; switching the setting to Off and on again retries. The menu shows the reason.
- A target that is not the size of the screen, or not a texture, is left alone, and after 120 of those in a row MSAA switches itself off.

### 7.7 Tested outside the game, and what only the game can show

`scene_msaa_test` (456 checks on the author's card) runs the same core on synthetic frames, 8-bit and FP16 at 2x, 4x and 8x: edge pixels take mixed values (none without MSAA; 1843, 2626 and 3109 at 1280x720), depth survives an off-screen pass in the middle, icons behind the scene stay hidden, values of 4.0 pass unclamped, the target can be redirected the way the add-on does it, both binding orders, partial copies, Reset with a change of size, and each failure path ends in the stock frame.

Only the game can show: that every pass inside `FUN_0040b410` is one of the kinds above, the behaviour together with the real ReShade add-on, and the true GPU cost.

### 7.8 Fixed: life bars that vanished (stale composite shaders)

Symptom: names and life bars over units' heads gone for a whole battle, or only while one attack was drawn (Zhang He's swings), with `scene_msaa` on. The log said `pass left alone: the overhead icons use another depth surface`.

- **Cause:** `post_aa.cpp` knows the game's four composite shaders by address. The game creates them anew for each battle and frees them afterwards, and Direct3D gives the freed addresses to other shaders. From the second battle of a session on, some scene or effect shader could therefore pass for the composite. **[proven: address reuse and the whole chain reproduced by `post_aa_test`; which shader of the game it was is not known]**
- **Chain:** the SMAA pass then ran after that shader's first draw, in the middle of the multisampled scene. It noted the bound target and depth surface (the multisampled pair) and put them back through the hooks, so the MSAA core took them for the game's own. The core did not give the scene's depth surface back, the engine still believed it was bound (`FUN_006251b0` only sets what differs from its own record), and the icon pass was left alone. The icons then went to a normal target with a multisampled depth surface: draws with a depth test are lost, draws without one (the composite, the interface) are not, so only names and bars were missing. The real composite got no post-AA in such a frame.
- **Evidence from logs:** no first battle of a session ever lost an icon pass. Later ones did with six different officers, in one battle for some frames, in others for all of them.
- **Also fixed:** only the first 16 shaders were noted, so from the fifth battle of a session on the composite could go without post-AA.
- **Fix:** an address is forgotten when another shader is created there (log: `post_aa: shader .. has the address of an earlier battle's composite shader`); the latest 16 count; `post_aa` never runs during an MSAA pass; and the core takes its own multisampled pair, bound again by anyone during a pass, as the game's S and D. Each of the last two alone keeps the bars.
- **Test:** `tests/post_aa_test.cpp` (45 checks; 7 fail with the code before the fix).

Temporal anti-aliasing (DLAA, FSR, TAA) was studied separately and not built: dlaa.md.
