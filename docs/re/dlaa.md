# DLAA for DW6: a study (nothing built)

Written 2026-12-23. The question: is NVIDIA DLAA worth adding on top of SMAA and the new MSAA (antialiasing.md §7)? Evidence comes from our own code and notes, from a static read of SM5MOD (MIT; it ships a working DLSS/DLAA path for this game: `src/gfx/upscale/`, `host64/`), and from the vendors' published pages (§9). "SM5MOD" below always means their code, read but never run.

## 1. Recommendation

**Not worth it now.** Ship MSAA + SMAA and see how the game looks with them.

- DLAA itself is a small call. Everything around it is not: SM5MOD's DLSS client, velocity pass, helper and Direct3D 9Ex layer are about 7,800 lines, and the helper is the smaller part of that.
- It costs either a full stop of the CPU for the GPU in every frame, or one more frame of delay. The project has just spent much effort removing exactly those two things.
- It would run on RTX cards only, add an unsigned 64-bit exe to a release that already gets false positives, and its licence sits badly with this project's distribution (§6).
- If MSAA + SMAA is not enough, the next step is **plain TAA inside Direct3D 9** (§7), which needs no helper, works on every card, and builds the same inputs DLAA would need. Decide about DLAA after that.

## 2. Why a 64-bit helper

- DW6 is a 32-bit process. NVIDIA's SDK repository holds NGX libraries for `Windows_x86_64`, `Windows_aarch64`, `Windows_arm64ec` and Linux; there is no 32-bit Windows folder. On the author's machine (RTX 4090) every NGX file of the driver is x64 (PE machine 0x8664) and `SysWOW64` holds none.
- NGX also has no Direct3D 9 entry point; SM5MOD's helper uses Direct3D 11.
- So: a second process with its own D3D11 device, on the same adapter, with textures shared between the two.

## 3. Crossing the process boundary

What SM5MOD does:

| Item | How |
|---|---|
| Start | The game's DLL starts `sm5dlss_host64.exe --pid <game>`; the helper exits when the game's process handle signals |
| Control | One 4 KB shared memory page with fixed offsets (`dlss_ipc.h`), one "request" and one "done" event |
| Pictures | The helper creates the shared textures (old-style 32-bit handles) and the game opens them, so the game process never loads d3d11.dll. Two slots each of colour, depth, motion vectors and output |
| Depth | Read from an `INTZ` depth texture and packed into the 24 bits of an A8R8G8B8 target by a pixel shader |
| Matrices | Current and previous view / projection, unjittered; the helper computes the camera motion vectors from depth in double precision |

**Direct3D 9Ex is required.** Plain Direct3D 9 cannot open shared textures. With the HDR add-on the game already runs on 9Ex (texture_upscale.md, `prompt_glyphs.cpp`). Without it, our DLL would have to create the device that way, and 9Ex has no MANAGED pool, which this game uses throughout: SM5MOD's replacement layer for that (`d3d_ex.c`) is 2,003 lines by itself. The practical choice is "DLAA only with the HDR add-on installed".

**Video memory** at 4K with FP16: two slots of colour, output and motion vectors at 66 MB each plus depth at 33 MB, about 460 MB, plus what NGX allocates (not measured). About the same as 4x MSAA. No address space in the game process beyond bookkeeping.

**Synchronisation and delay.** Direct3D 9 has no fence another device can wait on; the only tool is an event query that the CPU polls.

| Way | Effect at 120 fps (8.3 ms per frame) |
|---|---|
| Wait: submit the scene, poll until the GPU is done, wake the helper, wait for it, go on with post effects and HUD | No added delay, but the CPU stands still for the whole scene's GPU time plus DLAA in every frame. CPU and GPU no longer overlap. Our render thread is the busy one in large battles |
| Relay (SM5MOD's default, sync mode 8): the helper works on frame N-1 while the game draws frame N, and the game shows N-1's picture | One extra frame: 8.3 ms at 120 fps, 16.7 ms at 60. The HUD and the world-anchored markers are drawn for frame N over the picture of N-1 unless they are delayed too |

High frame rate in battle already adds about 17 ms of input delay (framerate.md §11), so the relay would bring that to about 25 ms. The hitch and handoff work (framerate.md §8 to §10) showed how sensitive this pipeline is to unsynchronised devices, and this adds a third one next to the add-on's D3D11 device.

## 4. The inputs

DLAA needs, per frame: the scene colour before post effects, depth, a sub-pixel camera offset (jitter), and per-pixel motion since the last **drawn** frame.

### 4.1 Where in the frame

The slot is the one MSAA now uses: around `FUN_0040b410`, before bloom and composite (antialiasing.md §7.1). The hooks, the flush of the engine's queue and the way of finding the add-on's FP16 copy would be reused unchanged. MSAA and DLAA exclude each other: depth must be a readable single-sample texture. The icons over units' heads keep working, since the game's own depth would then hold the scene.

### 4.2 Depth

The PC game has no readable scene depth (its slot for one is empty, antialiasing.md §7.1). The D24S8 surface must be replaced by an `INTZ` texture at creation. SM5MOD does this and reports no trouble. Untested under ReShade's depth-surface proxies.

### 4.3 Jitter

Cheap. The camera record has the projection and view-projection matrices (`frame_interp.cpp`, +0xF4 and the matrices rebuilt around it); offset them before the scene, put them back after. Two traps: every consumer in the frame must see the same camera (the effect list keeps its own copy, framerate.md §11.2), and the shadow lookup must not move with the jitter.

### 4.4 Motion vectors: does our interpolation make them cheap?

**Half.** The camera part yes, the characters no.

- **Camera:** cheap. Depth plus this frame's and the last frame's drawn view-projection gives the motion of everything that stands still. This covers terrain, buildings and sky.
- **Characters, horses, soldiers, weapons:** `frame_interp.cpp` keeps the matrices of the previous and current **tick** and writes a blend before each render. The pose drawn last frame could be kept as well, for some memory copying. But matrices are not a picture: every moving object has to be **drawn a second time** into a velocity target, with last frame's and this frame's palette, using the same meshes, bone indices and alpha tests.
- That second pass is the expensive part, and the interpolation data does not map onto draw calls. SM5MOD takes another route: it records the shader constants of each draw inside the scene, matches them to last frame's by object, and replays the moving ones with its own vertex shaders for skinned, rigid and cloth meshes. That is `velocity_m1.c`, 1,558 lines, up to 4,096 recorded draws. It would work here with high frame rate on or off, and does not need our interpolation at all.
- In the largest crowds that is a second trip through the draw calls of the busiest frames, on the render thread. SM5MOD limits it by distance (beyond it, camera motion only). Not measured on our side.

### 4.5 What stays without correct vectors, and how it looks

| Content | Result |
|---|---|
| Particles, weapon trails, Musou effects, dust, rain (blended, no depth) | Take the vector of what is behind them: soft or smeared, with trails on fast effects. This game puts many of them on screen |
| Foliage moving in the wind | Slight blur; the camera part is right |
| Soldiers beyond the distance limit | Smeared while they walk; small on screen |
| Objects that just appeared, camera cuts | Need a history reset. We already detect cuts and teleports per tick (framerate.md §11.2) |
| Effects and cloth, which still move at 60 Hz under a 120 Hz picture | Every other frame no motion, then a double step. A vector pass must follow what was drawn, not the simulation |

DLAA would be clearly better than MSAA + SMAA on foliage, hair fringes, distant fences and texture shimmer, the things MSAA cannot reach. It would be worse on effects, and softer in fast motion.

## 5. HDR, the add-on, bloom

- Input would be the FP16 copy, before tone mapping, with the HDR flag and automatic exposure (SM5MOD does this). Our scene is gamma-encoded with values up to about 1.6 above white (lighting.md §2), not linear light; what the network makes of that is **open**.
- Bloom and composite then work on a stable image, which also calms bloom flicker. The order is right without changes.
- `post_aa` should be off with DLAA.
- The add-on's handoff to its own D3D11 device at Present is not affected, but the total becomes three devices in two processes on one GPU.

## 6. Licence and distribution

From NVIDIA's RTX SDKs licence (the file in the DLSS repository, read 2026-12-23; this is a reading, not legal advice):

- Distribution inside an application is allowed if the application has "material additional functionality" (2a), under terms "at least as protective" (2c), not as a stand-alone product (4b).
- The SDK may not be used in a way that makes it "subject to an open source software license" (4e). Our MIT code could sit next to it, but the DLL would need its own terms in the release.
- The marks must appear on splash screens, in the about box and in the credits (supplement 7.1b); NVIDIA must be notified before a **commercial** release (supplement 4). The licence is written for applications their maker develops; whether an unofficial mod of another company's game is one is not answered there.

What SM5MOD does instead: it ships no NVIDIA file and none of the SDK. Its helper loads the driver's `_nvngx.dll` through a hand-written header (checked against a disassembly of that DLL, as the header says) and looks for `nvngx_dlss.dll` in the driver folder or in a folder the player fills.

- That avoids redistribution, but relies on undocumented interfaces.
- It is also fragile: **on the author's machine the driver folder has no `nvngx_dlss.dll`** (only `_nvngx.dll`, `nvngx.dll` and the frame generation file). There are copies under `ProgramData\NVIDIA\NGX\models`, put there by NVIDIA's updater for its own override feature. Whether SM5MOD's search works on this machine was not tried. Many players would have to supply the DLL themselves.

**Antivirus.** One engine flagged our 1.0.0 zip and Nexus quarantined it; the hits were on `dw6tex.exe`, a harmless unsigned console tool (README, distribution.md). A new unsigned 64-bit exe that is started without a window by a DLL inside a game, opens the game's process and shares memory with it, looks a good deal more like malware to a heuristic. Expect the same again, or worse. A code-signing certificate would help; the project has none.

## 7. Alternatives without NVIDIA

| | Needs | Runs on | Verdict |
|---|---|---|---|
| **TAA in Direct3D 9** (`ps_3_0`, inside the game's own device) | Jitter, INTZ depth, camera vectors, history clamping; later the velocity pass | Any card, with or without the add-on, no 9Ex, no helper, no added frame, no licence question | **The sensible next step** if one is wanted. Softer than DLAA; ghosting on characters without the velocity pass is limited by clamping the history to the neighbouring colours |
| FSR 2 / 3 native AA | The same inputs plus optional reactive masks | Any recent card | AMD publishes DirectX 12 and Vulkan backends and compute shaders in shader model 6.2. Direct3D 9 has no compute shaders, so it needs a second device and shared textures as in §3 (in the game process it could avoid the helper, but not 9Ex or the synchronisation). FSR 2's cost at 4K is 0.5 to 0.7 ms on an RX 7900 XTX by AMD's figures. MIT licence, no notification |
| FSR 4 | As above | Recent Radeon cards | Too narrow |
| Supersampling (5120x2880 on a 4K screen) | Nothing, works today | Any fast card | On an RTX 4090 this is a real alternative: about 1.8 times the pixels, and it helps foliage and textures too |

## 8. If it is ever built: stages

Each stage is useful by itself, and each has a point to stop. Sizes are lines in SM5MOD's equivalent, as a scale.

| Stage | Content | Size | Stop if |
|---|---|---|---|
| 0 | Play with MSAA 4x + SMAA, and once at 5120x2880 + SMAA | none | it is good enough |
| 1 | INTZ scene depth, jitter, camera vectors, TAA resolve in D3D9 at the MSAA slot | small to medium, a few hundred lines: the hooks exist | INTZ or the jitter disturbs effects or shadows |
| 2 | Velocity pass for characters, horses, crowd, cloth | large, about 1,600 | its CPU cost breaks 120 fps in big battles |
| 3 | 64-bit helper with DLAA, only with the HDR add-on (9Ex) | large: helper about 1,200 + client about 3,000 | the delay or the stall is felt |
| 4 | Licence texts, credits, signing, a component of its own in the manager, off by default | small, but not only ours to decide | the zip gets flagged |

DLAA (stage 3) needs stages 1 and 2 first in any case, so going through TAA loses nothing.

## 9. Sources

- NVIDIA RTX SDKs licence and file list: <https://github.com/NVIDIA/DLSS> (`LICENSE.txt`, `lib/`).
- FSR 2: <https://github.com/GPUOpen-Effects/FidelityFX-FSR2> (README). FSR SDK: <https://gpuopen.com/manuals/fsr_sdk/getting-started/>, FSR 4: <https://gpuopen.com/fidelityfx-superresolution-4/>.
- SM5MOD: <https://github.com/wxhwz/sm5mod> (`src/gfx/upscale/dlss_client.c`, `dlss_ipc.h`, `velocity_m1.c`, `src/gfx/render/depth_intz.c`, `src/d3d/d3d_ex.c`, `host64/dlss_host64.cpp`, `host64/ngx_mini.h`, `THIRD_PARTY_NOTICES.md` §5).
- Not verified: DLAA's GPU time on this hardware, image quality on this game's content, SM5MOD's path in operation.
