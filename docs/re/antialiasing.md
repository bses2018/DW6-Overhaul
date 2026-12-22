# DW6 PC: anti-aliasing, supersampling and shadow shimmer

Target: `DW6_WIN.exe` (x86, D3D9, image base 0x400000). Sources: the Ghidra decomp (`extracted/re/DW6_WIN.exe.decomp.c`), the objdump of .text, raw reads of the exe, the shader disassemblies in `extracted/shaders/`, `external/renodx` (read only) and the runtime log `DW6 PC/dw6overhaul.log` from the user's last session.
All of this is static work. Nothing here has been run in game yet.
Labels: **[proven]** = quoted code, bytes or log lines show it. **[inferred]** = a reasoned reading not checked at runtime. **[open]** = unresolved.

---

## TL;DR

- **`msaa=4` has never done anything.**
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

## 1. Why MSAA cannot reach the scene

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

**Making it work** would mean substituting the targets:
1. Hook `SetRenderTarget` and `SetDepthStencilSurface`.
2. When a scene texture is bound together with the scene depth, bind a multisampled render-target surface and depth of the same size instead.
3. Hide the substitution from `GetRenderTarget` and `GetDepthStencilSurface`.
4. Resolve with `StretchRect` before every consumer: `SetTexture` of that texture, `StretchRect` from or to it, or binding its real surface.
5. When the real surface was written last (a capture path in the frame function copies the back buffer into scene target 0 with `StretchRect`, decomp line ~10012), copy it back with a quad draw before more multisampled rendering.
6. Restore the viewport, which `SetRenderTarget` resets.
7. Under the add-on the targets are FP16, so use FP16 multisampled surfaces, with a `CheckDeviceMultiSampleType` fallback.

The cost is about 130 MB of VRAM per substituted target at 4K 4x RGBA8, and twice that in FP16.

This was **not built**. Every step is a state-tracking change on the game's main render path that cannot be validated without running the game. A wrong resolve point gives black or stale frames, and a sample-count mismatch between target and depth is undefined behaviour in D3D9.

If it is attempted later, start with a logging-only build. It should record per frame which textures are bound with which depth, and every consumer of the scene textures.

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

1. **Anti-aliasing = SMAA** (overlay > Image Quality, or the add-on's Image Quality section).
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
- **MSAA and `render_scale`:** unchanged (inert). Only comments were updated.
