# Movies: playback path, live FSR 1 upscaling and MP4 movies

Static RE of DW6_WIN.exe (PC, PE timestamp 0x48B40000), 2026-12-19. Nothing here was checked in game yet. Tags: [proven] read from the disassembly; [inferred] the likely reading, not traced to the end.

## 1. Opening a movie

- `FUN_006231d0(id)` formats `%s\movie\movie%03d.wmv` and calls `FUN_00622a30(player, path, float)` at 0x0062329B (`movies.cpp` redirects this call to `mods\movie`). The player object is 0x60 bytes, built by `FUN_00622850`. Its slot is the pointer at `DAT_0075c63c`, so `*[0x75c63c]` is the player, or null when no movie is open. [proven]
- After opening, `FUN_006231d0` sets player +0x20/+0x24 to (0, 0), +0x28 to `FUN_0060d830()` (screen width) and +0x2c to `FUN_0060d8a0()` (16:9 view height). This is the destination rectangle, so the movie is stretched to the width × 16:9 area. [proven]
- `FUN_00622a30` builds this DirectShow graph: [proven]

| Step | Object | GUID / string |
|---|---|---|
| CoCreateInstance | CLSID_FilterGraph, IID_IGraphBuilder | e436ebb3-..., 56a868a9-... (0x6e4d5c, 0x7246c0) |
| new 0x1a0 bytes, `FUN_00622350` | the game's renderer filter, CLSID 71771540-2017-11cf-ae26-0020afd79767 (0x7246b0) | AddFilter `L"VideoTextureRen..."` (0x7244d4) |
| CoCreateInstance | WM ASF Reader 187463a0-5bb7-11d3-acbe-0080c75e246e (0x6e4d6c), IID_IBaseFilter | AddFilter `L"SOURCE"` (0x724500) |
| QI | IFileSourceFilter (56a868a6) | `Load(path)` |
| | FindPin `L"Output"` (0x724510), `IGraphBuilder::Render(pin)` | |
| QI | IMediaControl (56a868b1) → player +0x8, IMediaSeeking (36b73880) → +0xc, IMediaEvent (56a868b6) → +0x10, IBasicAudio (56a868b3) (volume, [inferred]) | |

- Then it stores player +0x28/+0x2c = video size (default 1280×720) and +0x30 = aspect. `FUN_006231d0` overwrites +0x28/+0x2c afterwards (see above). [proven]

The renderer is the DirectX SDK "Texture3D9" sample's CTextureRenderer (a CBaseVideoRenderer), and the CLSID is the sample's. Vtable 0x724554. Its fields: [proven]

| Offset | Meaning |
|---|---|
| +0x160 | engine texture object; its +0x8 is the `IDirect3DTexture9*`, +0x20/+0x22 (u16) its width/height |
| +0x164 / +0x168 | video width / \|height\| |
| +0x16c | source pitch, `(w*3 + 3) & ~3` |
| +0x170 | lock object; its +0x8 is a CRITICAL_SECTION |

- **CheckMediaType** at 0x622500 accepts MEDIATYPE_Video / MEDIASUBTYPE_RGB24 / FORMAT_VideoInfo (0x6e4d9c, 0x6e4d1c, 0x6e4d3c). [proven]
- **SetMediaType** at 0x622570 reads the VIDEOINFOHEADER and creates the texture with `FUN_006256f0(w, h, 1, 1, 0)` on the sprite system. The size is rounded up to powers of two only if the device caps have D3DPTEXTURECAPS_POW2. [proven]
- **DoRenderSample** at 0x6226a0 runs on the DirectShow streaming thread, inside the critical section. It locks the texture (`FUN_00629c50`) and converts RGB24 to 32-bit with alpha 0xFF, row by row. The DIB is bottom-up, so the texture holds the frame upside down. The draw flips it back with its uv. [proven]

## 2. Drawing a frame

`FUN_00623320(slot)` is called once per frame by the movie loops (0x40c9aa, 0x5aaac1 and 0x5b2826; the last is `FUN_005b2820`, the movie screen [inferred]). [proven] In order, it:
1. calls `FUN_00622e20` (event poll and state);
2. checks state 2 (playing);
3. calls `FUN_00627980` on the sprite batcher `DAT_0075c650` (begin);
4. enters the renderer's critical section;
5. calls `FUN_00622eb0` (media time);
6. sets the batcher's blend mode +0x19c to 3, flushing first if it changes;
7. calls `FUN_006230e0` (EAX = player, EDX = y; stack x, w, h; ret 0xc);
8. calls `FUN_00627b50` (end, which flushes);
9. leaves the critical section.

`FUN_006230e0` computes `u = video_w / tex_w` and `v = video_h / tex_h`. [proven] Then:
- `FUN_00625fe0(stage 0, texobj + 8)`: the batcher's cached SetTexture. It flushes the batch when the texture or sampler state changes.
- At **0x006231C1**: `call FUN_00626ff0`, thiscall on the batcher, ret 0x10, arguments:
  - `int rect[4] = {x, y, x + w - 1, y + h - 1}`;
  - `float uv[4] = {0, v, u, 0}` (left, top, right, bottom; flipped vertically);
  - `D3DCOLOR 0xFFFFFFFF`;
  - `float z = 0`.

This is the movie's only draw. [proven]

`FUN_00626ff0` subtracts 0.5 from every rect edge and passes the quad to `FUN_00627500`. That appends 4 vertices (x, y, z, 1, colour, u, v; stride 0x1c) and 6 indices to the locked dynamic buffers at batcher +0xc0/+0xc4. [proven] Consequences:
- There is no +1 on the right/bottom edge. The stock quad covers w-1 × h-1 pixels with the whole frame and leaves the last column and row uncovered. [proven]
- `FUN_00627b50` (end) flushes only when +0xc0 is non-null (0x627b64), so a frame with no batched quad is fine. `FUN_00627ce0` (flush) unlocks the buffers, calls `FUN_00623770`, and draws with `DrawIndexedPrimitive` (vtable +0x148). [proven]
- `FUN_00623770` sets the vertex declaration. With screen descriptor (batcher +0x8) +0x24/+0x28 both zero, it uses the pre-transformed declaration (+0x1c), and the quad is in render-target pixels. Otherwise it uses +0x20 with a world matrix `2/w, -2/h, -1, +1` (w, h = descriptor +0x2c/+0x30), which places the coordinates relative to the viewport. [proven]
- `FUN_00626ea0` sets the blend mode through texture-stage states (jump table 0x626fd0). Mode 3 (0x626f50) is COLOROP and ALPHAOP = MODULATE on stage 0, so with the white vertex colour the output is the texel itself; mode 2 is MODULATE2X. The pixel shader is NULL (`SetPixelShader(0)` for every mode except 5). [proven]

The movie is therefore a **fixed-function, bilinear stretch**, and no pixel shader identifies the draw. That rules out post_aa's CRC32 method. [proven]

## 3. FSR 1 hook (src/gfx/movie_filter.cpp)

The E8 call at 0x006231C1 is redirected to `Hook_Quad`, a `__fastcall` with the same stack contract as the thiscall. With `movie_filter = 1` and a white quad, it does this:
1. **Frame.** Read the frame through `*[0x75c63c]` → +0x18 → +0x160 → +0x8. Take the video area from `|uv| × texture size`, so power-of-two textures work.
2. **Quad edges.** The pixels are those of the stock quad plus the uncovered last column and row. They are transformed like `FUN_00623770` when the descriptor's origin is non-zero, then clipped to the current viewport.
3. **Fallback.** Use the stock quad when the result is no larger than the video, because FSR 1 only upscales.
4. **Flush.** Flush the pending batch (`FUN_00627ce0` when +0xc0 is non-null), so draw order is the stock one.
5. **Capture.** Capture a D3DSBT_ALL state block. Our own vs_3_0 and ps_3_0 are used, so nothing fixed-function is mixed with SM3.
6. **EASU pass.** Draw from the movie texture (point fetches, clamped to the video area) into an offscreen render-target texture the size of the quad, in the render target's format. The depth-stencil is NULL for this pass.
7. **RCAS pass.** Draw from that texture into the game's render target and viewport, with lobe × `movie_sharpness`, denoise on. With sharpness 0, EASU writes straight to the render target.
8. **Restore.** Restore RT0 and the depth-stencil, `Apply` the state block, and re-set the game's pixel shader through the vtable so post_aa's tracking stays right. Skip the original quad.

- **Shaders.** `src/gfx/shaders/movie_fsr.hlsl` holds the FP32 FSR 1 algorithms from `ffx_fsr1.h` (MIT, header kept), compiled by fxc at build time. PSEasu takes about 399 ps_3_0 slots (24 texture, 375 arithmetic); PSRcas about 91.
- **HDR.** The texels are 8-bit and gamma-encoded, with 1.0 = SDR white. That is the space FSR 1 expects and the space the HDR proxy decodes. Both passes saturate, so on the add-on's FP16 target the movie gets the stock values and SDR brightness.
- **Failures.** Any failure returns to the stock quad. A shader setup failure disables the filter until restart. The offscreen target and state block are released in `OnBeforeReset`.
- **Settings** (live): `movie_filter` (0 bilinear, 1 FSR 1, default 1) and `movie_sharpness` (0-1, default 0.25), in `[Quality]`. They appear in the in-game overlay (Image Quality) and in the add-on page.

## 4. Verification

- **Startup.** The log has `movie_filter: movie quad hooked (filter 1)`.
- **Each movie.** For a story intro, or movie254 at Tong Gate's floodgate, the log has one line like `movie_filter: FSR 1 1280x720 (texture 1280x720 fmt 22, renderer says 1280x720) -> 3840x2160 at 0,0; viewport 0,0 3840x2160; RT ... ; pre-transformed quad; sharpness 0.25`. It repeats when the size or path changes.
  - If it says `transformed quad`, or the viewport is not at the quad's position, check that the picture sits where it did with Bilinear. Test at a 16:9 resolution first: `pre-transformed quad` is the expected path there.
  - A `movie_filter: stock quad (...)` line names why FSR was skipped. It is logged once per reason.
- **Compare.** Switch Movie upscaling between Bilinear and FSR 1 while the movie plays (it is live). Lines and text edges should be crisper with FSR 1, with no shift or flip of the picture. Raise the sharpness to see the effect clearly.

## 5. Notes

- The converted PS2 movies (`docs/formats/ps2_movies.md`) are already lanczos-upscaled offline from 640×336 to 1280×672 in a 1280×720 frame. FSR 1 then upscales those 720p files, which gains little.
  - Encoding the PS2 movies at their native 640×336 (letterboxed to 640×360) would make files about 4× smaller and encodes much faster. FSR 1 would do the whole upscale live from the real source pixels.
  - The PC and 360 movies stay 1280×720.
- Anime4K or another learned/CNN upscaler could be added later as `movie_filter = 2` at the same hook. The hook gives the shader the frame, its uv mapping and the destination.

## 6. MP4 movies (src/video, 2026-12-23)

`mods\movie\movieNNN.mp4` replaces `movie\movieNNN.wmv` and is played by our own Media Foundation player. If both an .mp4 and a .wmv are there, the .mp4 wins. **Not run in the game yet**: the results below come from `tests/movie_player_test.cpp`, which drives the same code with the game's calls.

### 6.1 How it hooks in

There is no new patch site. The call at 0x0062329B (byte-checked, §1) goes to `Hook_OpenMovie` (movies.cpp). For an .mp4 that opens, it fills the player object as `FUN_00622a30` would and returns S_OK, so the stock routine does not run. The caller keeps its state in ebx, esi and edi only, so a plain `__stdcall` function fits. [proven]

The game touches the player only in these places, and one COM-shaped object of ours (`movie_shell.cpp`) serves all of them. [proven, from every reader of `DAT_0075c63c`]

| Player | Used by | Calls |
|---|---|---|
| +0x04 graph | `FUN_00622f60`, `FUN_0060f730` | QueryInterface(IBasicAudio) → put_Volume (+0x1c), in 1/100 dB |
| +0x08 IMediaControl | `FUN_005b24c0`, `FUN_0060f730`; `FUN_0060faf0` (skip, after the fade), `FUN_00622900` | Run (+0x1c); Stop (+0x24) |
| +0x0c IMediaSeeking | `FUN_00622eb0` | GetCurrentPosition (+0x30), 100 ns units (0x7247b8 = 1e7); times the subtitles in `FUN_0060f5c0` with player +0x1c (59.94) |
| +0x10 IMediaEvent | `FUN_00622e20`, every frame | GetEvent (+0x20, timeout 0): EC_COMPLETE (1) ends the movie; FreeEventParams (+0x30) |
| +0x14 | `FUN_00622900` | Release only |
| +0x18 renderer | `FUN_006230e0`, `FUN_00623320` | fields +0x160 (texture object), +0x164/+0x168 (size), +0x170 (lock; null means no lock) |

- The texture object is a stand-in for `ksg2::CDX9Texture`, with the bytes its constructor `FUN_00629b90` sets (0x11 at +0x10 and +0x12). The bilinear path therefore filters as it does for a WMV.
- `Hook_Quad` (§3) calls `PrepareQuad` first. That uploads the due frame and converts it into the movie texture. Then the 16:9 fit, FSR 1 or the stock quad run as for a WMV.
- A device Reset: `movie_filter::OnBeforeReset` releases the movie's textures. The next event poll creates them again. d3d9_hooks.cpp is unchanged.
- The movie volume is what the game sends. That is always 0 dB: the 0xf and 0x10 levels both map to 0 in `FUN_00622f60`.
- `MovieOrNone` in ps2content.cpp accepts an .mp4 for the ids 193-255 too.

### 6.2 The player (movie_player.cpp)

- **Decode thread:** `IMFSourceReader`, H.264 / HEVC (or whatever Windows has a decoder for) to NV12, HEVC Main 10 to P010. It holds 1 s of sound and 4 frames (3 above 1080p). It drops frames that are over, so it follows the clock when nothing draws.
- **Audio thread:** shared-mode WASAPI on the default device in the default session, so the volume mixer shows it as the game. Windows converts rate and channels. If the device goes away, it opens the new default one, else the movie goes on silently.
- **Clock:** the audio device's position (`IAudioClock`), smoothed over the performance counter. Without sound, the performance counter alone.
- **Colour:** BT.601 / 709 / 2020 and limited / full range from the file's tags. Untagged files are BT.709 above 576 lines, else BT.601. PQ and HLG (HDR) files are refused.
- **Edit lists** (`mp4_edits.h`): Media Foundation ignores them. Without them the picture is 33-67 ms late (B-frames) and the sound 21 ms late (AAC delay), so we read them from the file. A file cut without re-encoding (`-c copy`) starts at the cut too, but opens slower: the pictures before it must be decoded (1.2 s for 54 pictures in 4K).
- **Aspect:** as with a WMV, the frame fills the 16:9 area. Letterbox other shapes in the file.
- **Media Foundation is loaded at run time.** On Windows N without the Media Feature Pack the WMV plays.
- **Failure before the start** (missing codec, bad file, no address space, no textures): the open waits for the first decoded frame, so the WMV plays instead and the log says why. **Failure in the middle** (a damaged file): the movie ends there, as if skipped. Going back to the WMV half-way is not attempted.

### 6.3 Why Media Foundation, and which decoder

- **FFmpeg (as SM5MOD does)** would play HEVC everywhere. It would also mean another unsigned DLL of several MB in a release that already gets antivirus false positives, plus LGPL duties. Media Foundation needs no file: H.264 and AAC are in every Windows 10/11, and HEVC comes with Microsoft's extension.
- **Address space is the limit, not speed.** 32-bit test process, Ryzen 7 7800X3D, RTX 4090, real movie content at 30 fps:

| Decoder | 4K H.264 | 4K HEVC | 1080p H.264 | Main cost |
|---|---|---|---|---|
| software | 120 fps, +870 MB | 120 fps, +690 MB | 440 fps, +310 MB | H.264 keeps frames per processor (4 processors: +420 MB, 60 fps at 4K) |
| hardware (D3D11, copied back) | 133 fps, +340 MB | 121 fps, +250 MB | 200 fps, +160 MB | plus about 200 MB for the first D3D11 device in the process (10 MB when the HDR add-on has one) |
| software, `MF_LOW_LATENCY` | 35 fps, +245 MB | 70 fps, +530 MB | 117 fps, +142 MB | one thread |

- **Choice:** in that order, the first one that leaves 400 MB free (`DecoderMegabytes`). Low latency only up to 1080p60. When none fits, the WMV plays. Software comes first because a second D3D11 device passes through ReShade and the HDR add-on.
- **4K budget:** about 1,000 MB (our frames and the upload textures included; a 40 s movie peaked at 1,017) plus the 400 MB reserve for software H.264, about 590 (390 with the HDR add-on) plus 400 for hardware. This needs the Large Address Aware exe.
- **Our own part at 4K:** three frames (37 MB; 75 MB in 10-bit), and about 0.4 ms per new frame on the game's thread to upload them. The conversion runs on the GPU.

### 6.4 Tested outside the game

`cmake --build build/x86 --config Release --target movie_player_test`; its header lists the options. ffmpeg-made clips:

- **Colour:** SMPTE bars tagged BT.601 and BT.709 come out within 1/255 of ffmpeg's own conversion. The same picture as H.264 and HEVC, 8 and 10 bit, limited and full range, tagged and untagged: no colour bias (average error below 0.6/255 per channel against the source). The bottom rows of 1080p files (1088 coded lines) are right.
- **Sync:** white flashes and tones at the same times in the file are at most 7 ms apart on the player's clock.
- **Timing:** the whole 40 s movie254 at 4K: 1,208 of 1,208 frames shown, no sound gap, clock within 14 ms of real time. 300 of 300 frames at 720p60. With the PC's processor and GPU both near 100 % from other work, frames were dropped but the clock stayed within 20 ms of real time.
- **States:** skip at once and later, 2 s without drawing, a device Reset in the middle, 12 opens in a row (address space flat), little address space (each decoder choice and the refusal), garbage, truncated and HDR files, spaces and `#%é` in the path.

### 6.5 Verification in the game

- **Startup:** `movie: mods\movie overrides enabled (.mp4, .wmv)`.
- **Each MP4:** `movie: playing ...mp4: H264 3840x2160 29.970 fps 8-bit, BT.709 limited range, software decoding, sound 2 ch 48000 Hz, 40.31 s`, and at the end `movie: ... closed at 40.3 of 40.3 s: 1208 frames shown, 0 dropped, 0 sound gaps`.
- **A refused MP4:** `movie: cannot play ... (reason), using the WMV`.
- **To check by eye and ear:** the picture is upright and fills the 16:9 area; FSR 1 and Bilinear both work live; the subtitles are in time; skipping, Alt+Tab, a resolution change; the picture with the HDR add-on on.

### 6.6 Making MP4 files

- `tools/ps2/convert_movies.py --mp4` and `tools/ps2/upscale_movie.sh` with an .mp4 output name (`HEIGHT=1440` or `2160` for more than 1080 lines). Both need an ffmpeg with libx264; the release bundles an LGPL build without it.
- Any other file: H.264 High 4:2:0 8-bit (or HEVC Main / Main 10), AAC, up to 4096x2304, 16:9 with black bars in the picture where needed, SDR. For example `ffmpeg -i in -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -c:a aac -b:a 256k -movflags +faststart movieNNN.mp4`.
- The Xbox 360 movies are original 720p WMV files. Do not re-encode them.
