# DW6 PC: frame rate, timing and high-fps feasibility

Target: `DW6_WIN.exe` (x86, D3D9, image base 0x400000, file offset = VA - 0x400000).
Sources: Ghidra decomp (`extracted/re/DW6_WIN.exe.decomp.c`), plus capstone disassembly and raw byte reads of the exe.
Labels: **[proven]** means quoted code or bytes show it directly. **[inferred]** means a reasoned reading that has not been checked at runtime. **[unverified]** means an external claim or an open question.

---

## TL;DR

- The game has a hard-coded 60 Hz software frame limiter, `FUN_00612290`. It busy-sleeps on QueryPerformanceCounter until 1/60 s has passed since the last frame. The target is a literal `double` at 0x724C78. **[proven]**
- The game also has a fixed-timestep accumulator with catch-up, `FUN_0040b9b0`. It measures elapsed time in units of 60 Hz ticks. When the game falls behind, it runs up to 5 simulation ticks per rendered frame and renders only the last one. This is the native **FRAME SKIP** option (options +0xD8). **[proven]** that options +0xD8 gates it; **[inferred]** that this field is the menu item.
- A loop iteration always runs at least one simulation tick. There is no "render without update" path. **[proven]**
- Simulation code is tick-based throughout: integer frame counters, `seconds * 60` conversions, and `+= 1/60` constants. No global time-scale or delta-time variable feeds the simulation. **[proven]** for the quoted instances; **[inferred]** for the codebase as a whole.
- Update and render are separate vtable calls (`+0x10` update, `+0x14` render) in the main loop. Render-only frames are therefore structurally possible.
- Hitches and "117 fps" with HDR (section 8): RTSS limits both presents of an HDR frame, so the game runs at 58.4 fps (2.6 % slow; no catch-up, per the logs); post_aa thrashed 4K targets on off-screen composites (fixed); texture replacement read DDS files on the render thread (moved to a background reader). `[Debug] frame_stats` logs frame-time percentiles every 10 s.
- Second pass (section 9): under the RTSS cap the game has 8.56 ms per frame instead of 16.67 before its image is late, and averages 6.6-7.9 ms busy. With the cap removed for the game (measured 12-21 03:37) the loop runs at 16.68 / 16.92 / 17.10 ms p50 / p95 / p99, yet the user finds it worse: the HDR add-on presents every frame twice on the same window (D3D11 flip, then the D3D9 copy present), and whether G-Sync survives that is unverified. `[Display] hdr_single_present` skips the second present (needs the add-on rebuilt, untested). The menu's Display page shows a notice while RTSS holds the game under 60. The frame-time log names update / render / present, file, D3D, sleep and CPU time for every hitch. `[Display] unpin_main_thread` lifts the game's processor-0 pin (off by default, untested).
- High refresh (section 11): `[Display] high_refresh` runs live battle at the display's rate with the simulation at 60 ticks/s and blended frames; "match the display" by default (stays 60 on a 60 Hz screen), confirmed in game 2026-12-21 (Jie Ting smooth at 116, timer, Musou, cutscenes). It replaces `frame_decouple` / `frame_interp`.
- Recommended route: (a), a fixed 60 Hz simulation plus extra render-only frames with interpolation, implemented as a hook DLL. Start with camera interpolation and the experiment in section 5. Use (c), external frame generation, as the immediate zero-code fallback. Route (b), driving a global time step, is **not available**, because no such variable exists.

---

## 1. Frame pacing, the 60 fps assumption, and frame skip

### 1.1 The limiter and timer, `FUN_00612290(char doLimit)` **[proven]**

It is called from the main loop with `ESI = 0x755028`, a timer struct. Disassembly at the call site:

```
0x40cec9 push 1
0x40cecb mov esi, 0x755028
0x40ced0 mov byte ptr [0x75c40d], 0
0x40ced7 call 0x612290
```

Timer struct at 0x755028 (float indices as the decomp uses them):

| addr | field | evidence |
|---|---|---|
| 0x755028 [0] | smoothed scaled dt: `[0] = ([8] + [0]) * 0.5` | `*unaff_ESI = (float)(((double)unaff_ESI[8] + (double)*unaff_ESI) * DAT_007247c0);` (0x7247C0 = 0.5) |
| 0x75502C [1] | ticks per second, **60.0** | set at init in `FUN_004078e0`: `_DAT_0075502c = DAT_00750a90;` (0x750A90 = 60.0f) |
| 0x755030 [2..3] | last QPC sample | `*(ulonglong *)(unaff_ESI + 2) = uVar10;` |
| 0x755038 [4..5] | QPC at end of last limiter wait | `*(ulonglong *)(unaff_ESI + 4) = uVar10;` |
| 0x755040 [6] | real dt in seconds | `unaff_ESI[6] = fVar1;` |
| 0x755044 [7] | accumulated real seconds | `unaff_ESI[7] = unaff_ESI[7] + unaff_ESI[6];` |
| 0x755048 [8] | dt in ticks (`dt * 60`) | `unaff_ESI[8] = fVar1 * unaff_ESI[1];` |
| 0x75504C [9] | **tick accumulator** | `unaff_ESI[9] = unaff_ESI[9] + unaff_ESI[8];` |
| 0x755050 (byte) | "reset everything" flag | `if (*(char *)(unaff_ESI + 10) != '\0') { ... = 0.0; }` |
| 0x755054 | ticks to run this frame (1.0 normally, N during catch-up) | see 1.2 |
| 0x755058 (byte) | "in catch-up batch" | see 1.2 |
| 0x755059 (byte) | "last tick of catch-up batch" | see 1.2 |

Limiter logic, from the disassembly at 0x612410-0x612479:

```
fld  dword [esp+8]          ; elapsed since [4..5], seconds
fadd qword [0x724df8]       ; + 1e-5
fld  qword [0x724c78]       ; 1/60 (double 0x3F91111120000000 = 0.0166666675)
fcompi                      ; if 1/60 <= elapsed+1e-5 -> no wait
...
fsubr qword [0x724c78]      ; (1/60 - elapsed)
fmulp                       ; * QPC frequency
call 0x6ae266               ; _ftol -> ticks to wait
```

Decomp:

```c
if ((float)_DAT_00724c78 <= elapsed + (float)_DAT_00724df8) {
    cVar5 = FUN_00402be0();
    Sleep((uint)(cVar5 != '\0'));          // late: Sleep(0/1), keep accumulator
}
else {
    ... do { Sleep(local_38); uVar10 = FUN_0067d220(); } while (uVar10 < uVar2);   // wait to 1/60
    *unaff_ESI = 0.0; unaff_ESI[6] = 0.0; unaff_ESI[7] = 0.0; unaff_ESI[8] = 0.0; unaff_ESI[9] = 0.0;
}
```

Key consequences:
- When the game is fast enough to wait, the tick accumulator 0x75504C is **zeroed every frame**. The next update therefore runs exactly one tick. **[proven]**
- The limiter pins the main thread to core 0 every call: `SetThreadAffinityMask(GetCurrentThread(), 1)`. **[proven]**
- `FUN_0067d220` is the clock. It uses QPC, or `_clock()` as a fallback: `if (*(char *)(DAT_00759ecc + 10) != '\0') { QueryPerformanceCounter(&local_8); ...} cVar1 = _clock();`. The frequency is at `DAT_00759ecc + 0x10`.
- `FUN_00612290(0)` (no wait) is also called from `FUN_0040b9b0` (re-sync) and from the app init `FUN_004078e0` (which also sets 0x75502C = 60). `FUN_0040d330`, a secondary loop, calls `FUN_00612290(!bVar4)`. **[proven]**

Shared constants. Do **not** patch these bytes in .rdata/.data.
- 0x724C78 (double 1/60) is referenced from 6 functions, for example `FUN_00420d60` (`*(float *)(param_1 + 8) += _DAT_00724c78`). Patching it would change those too. Patch the two operand sites in `FUN_00612290` (0x61241E, 0x612473), or better, hook the whole function.
- 0x750A90 (60.0f) is read by 13 functions. The runtime copy at 0x75502C is only read by the timer, so it is the safe place to change "ticks per second".

### 1.2 Fixed-timestep accumulator and catch-up, `FUN_0040b9b0` **[proven]**

Call chain: `FUN_0040cd60` (app vtable +0x10, state 0 = battle) -> `FUN_0040bbe0` -> `FUN_0040b9b0`.

```c
fVar2 = DAT_0075504c;                                   // accumulated ticks
DAT_00755059 = 0;
iVar4 = FUN_0060e550();                                 // options
if ((*(int *)(iVar4 + 0xd8) != 0) || (fVar2 <= _DAT_00724808)) {   // 0x724808 = 1.00001f
    *DAT_0075c594 = *DAT_0075c594 | 2;
    DAT_00755054 = DAT_00715a3c;                        // 1.0
    DAT_00755058 = 0; DAT_00755059 = 0;
    FUN_0040b520(param_1);                              // ONE sim tick
    _DAT_00755044 = 0;
    if (_DAT_00724808 < DAT_0075504c) DAT_0075504c = DAT_0075504c - 1.0;
}
else {
    iVar4 = (int)fVar2;                                 // N ticks owed
    _DAT_00750b94 = 1.0;  DAT_00755054 = fVar2;  DAT_00755058 = 1;
    if (5 < iVar4) {                                    // too far behind: resync
        DAT_00755050 = 1; FUN_00612290(0); ... DAT_0075504c = 0.0; ...
        DAT_00755054 = DAT_00755410;                    // 3.0
        iVar4 = 3;
    }
    *DAT_0075c594 = *DAT_0075c594 & 0xfffffffd;         // clear bit 1 (render-prep off?)
    for (i = 0; i < iVar4 - 1; i++) {                   // N-1 hidden ticks
        FUN_0040b520(param_1);
        FUN_00616a50();                                 // re-poll input between ticks
        DAT_0075504c -= 1.0 (if > 1.00001);
        ...break on exit/state change...
    }
    *DAT_0075c594 = *DAT_0075c594 | 2;
    DAT_00755059 = 1;                                   // last tick of batch
    FUN_0040b520(param_1);                              // final (visible) tick
    ...
}
```

- `FUN_0040b520` is **one battle simulation tick** (section 2).
- The minimum is one tick per call. Both branches call `FUN_0040b520` at least once. **[proven]**
- `_DAT_00750b94` is write-only. A capstone scan of all .text finds only `0x40ba08 movss [0x750b94], xmm0`. It is not a speed scalar. **[proven]**
- Main loop reset: `if ((*(int *)(opt + 0xd8) != 0) || (*FUN_00528700() & 0x3e0) != 0) { _DAT_00755044 = 0; DAT_0075504c = 0; ... DAT_00755054 = 1.0; }`. The accumulator is discarded every iteration when +0xD8 is nonzero or certain game-state flags (0x3E0) are set. **[proven]**

Consumers of the batch flags or count **[proven]**:
- `FUN_0040b260` (tick tail) calls `FUN_0058f140(n)` once per rendered frame only. n = `(int)DAT_00755054` on the last tick of a batch, or 1 when not batching; it is skipped on hidden ticks (disassembly 0x40b27a-0x40b2a0). `FUN_0058f140` decrements integer timers by n: `iVar2 = *(int *)(pcVar1 + 3) - unaff_ESI;`.
- `FUN_00490f80`: `if (DAT_00755059 != '\0') { FUN_00495630(unaff_ESI); _memset(unaff_ESI + 0x280b4, 0, 0x50); }`.
- `FUN_00414c70` (gameplay camera dispatcher): `if ((DAT_00755058 == '\0') || (DAT_00755059 != '\0')) { FUN_0041aec0(); }`.
- `FUN_00592e90`: `local_24 = (float)((double)DAT_00755054 / DAT_007248a8);` (0x7248A8 = 60.0). This is one of the few places that turns the tick count into seconds.

### 1.3 The FRAME SKIP option (options singleton 0x7B2A88 + 0xD8)

- Readers: only the two sites above (`0x40b9d4 cmp [eax+0xd8],0` in FUN_0040b9b0 and `0x40cee1` in FUN_0040ce50). Found with a capstone scan for `[reg+0xd8]` within 8 instructions after `call 0x60e550`. **[proven]**
- Writers and UI: an options menu object at `FUN_005c3680` (init), `FUN_005c38b0` (input/update) and `FUN_005c3cd0` (reset to defaults) **[proven]**:
  - init: `mov eax,[eax+0xd8]` -> `mov [esi+0x18],eax` (menu item 3; items 1 and 2 are options +0xA4 and +0xA0)
  - update: `0x5c3b84 mov [eax+0xd8], esi`
  - defaults: `0x5c3d2a mov [eax+0xd8], esi` with esi = 0, so the **default is 0**
- Semantics **[proven]**: 0 enables catch-up (frame skip: up to 5 sim ticks per render, then resync). Nonzero means always one tick per rendered frame, the accumulator is cleared every frame, and the game slows down under load instead of skipping frames.
- That this menu row is the "FRAME SKIP" label from the `ui/option_e` atlas, and which value the menu shows as ON, are **[inferred]** (the coordinator's lead plus the row position next to the +0xA0/+0xA4 items). Not checked in game.
- For high fps: this path is the inverse of what is needed. It can run *more* ticks than renders but never *fewer*. The machinery around it is still a useful template: hidden ticks via `*DAT_0075c594 & ~2`, and the per-render work gated on 0x755059.

### 1.4 Vsync / present interval

- No `Sleep`, QPC or timeGetTime pacing exists outside the limiter in the main loop. `timeGetTime` users (0x6A3xxx-0x6A5xxx) and `GetTickCount` users (0x59B8E0, 0x61A6D0...) appear to be middleware (audio/movie/pad) **[inferred]**.
- The D3D `PresentationInterval` set in `FUN_00624000` was **not determined**. After the limiter is patched, Present could still block at the display refresh if the game requests `D3DPRESENT_INTERVAL_ONE`. Check this at runtime, for example with a D3D9 proxy that logs `D3DPRESENT_PARAMETERS`.

---

## 2. One loop iteration, in order

App object vtable at **0x7175A4** (from .rdata bytes) **[proven]**:

| slot | addr | role |
|---|---|---|
| +0x0C | `FUN_005aa9b0` | exit/stop check (`return *(int*)(this+4) != 4`) |
| +0x10 | `FUN_0040cd60` | **update**, dispatched on state `this+0x10` |
| +0x14 | `FUN_0040cdf0` | **render**, dispatched on state `this+0x10` |
| +0x18 | `FUN_0040ce50` | run (main loop) |

`FUN_0040ce50` loop body, as decompiled **[proven]**:

```c
do {
  (**(code **)(*param_1 + 0x10))();          // 1. UPDATE  -> FUN_0040cd60
  DAT_0075c40d = '\0';
  FUN_00612290(1);                           // 2. timer + 60 Hz LIMITER
  if (opt->0xd8 != 0 || flags & 0x3e0) { reset accumulators }
  FUN_00686550(DAT_0075a070);                // 3. PRESENT (FUN_00626d10 -> IDirect3DDevice9::Present, vtbl+0x44)
  ... screenshot path (DAT_0075c40d) ...
  FUN_00407820(); FUN_00407bf0();            // 4. Win32 message pump
  ... DAT_0075c610 = pad enable ...
  FUN_00616a50();                            // 5. INPUT poll (pads/keyboard -> DAT_0075bee8..)
  if (exit) break;
  cVar4 = (**(code **)(*param_1 + 0xc))();   // exit check
  FUN_0040ac00();                            // compute requested state from flags
  (**(code **)(*param_1 + 0x14))();          // 6. RENDER -> FUN_0040cdf0 (BeginScene..EndScene)
  FUN_0040aca0();                            // state transition
} while (...);
```

So the real order is **update -> limiter -> Present(previous iteration's render) -> pump -> input -> render**. Present of frame k happens after update k+1 and the limiter wait, so GPU work overlaps the next update.

### 2.1 Update, state 0 (battle) **[proven]**

`FUN_0040cd60` case 0 -> `FUN_0040bbe0`:

```c
FUN_0040b9b0(in_EAX);                  // accumulator: 1..N x FUN_0040b520 (sim ticks)
for player 0 (and 1 if split-screen): FUN_0040b390();   // per-player view prep
FUN_0054c5a0();                        // HUD/UI update (radar, gauges, messages)
```

Then, for all states: `FUN_0059d760(); FUN_0059b8e0(); FUN_0059ec50(DAT_0075c5b0);` (unidentified; FUN_0059b8e0 uses GetTickCount).

`FUN_0040b520`, one sim tick, calls in order: `FUN_0040b1f0` (misc and `FUN_004e8fc0`), `FUN_004e95f0` (per-unit camera distance + `FUN_00412350` camera matrices), `FUN_004e9720`, `FUN_00505740`, `FUN_004d9b20`, `FUN_004eafb0` (unit list update), `FUN_00505840`, `FUN_005058d0`, `FUN_0045fcd0`, `FUN_00521400`, `FUN_00531a40`, `FUN_00422c80(DAT_0075c424)` (camera director), `FUN_00491020` (shadow/view volumes from camera eye/target), `FUN_004e90c0`, `FUN_004e9120`, `FUN_0049c190`, `FUN_00490f80` (scene tick: frame counter `+0x2801c += 1`, fixed dt 1/60 to `FUN_005479e0`), `FUN_0042a8e0` or `FUN_00546a20`, `FUN_005989f0`, `FUN_0040b260` (tick tail; effects; `FUN_00584010`, `FUN_0058ac30`, `FUN_00581790`), `FUN_0054c360`. Individual subsystem roles (AI, physics, animation) are **[inferred]** from position only and have not been named.

### 2.2 Render, state 0 (battle): `FUN_0040bc20` **[proven]**

```c
cVar6 = FUN_00626bf0(0,0x3f800000);          // BeginScene + clear
  per viewport (1, or 2 when split-screen): cam = DAT_0075c414 + 0x38 + i*0x280
    FUN_00412510(); FUN_0040b310();          // viewport, sky/env
    FUN_00625390(...rt...);                  // set render target
    FUN_0058ec90(i); FUN_0058efb0(1.0,i);
    FUN_0040b410(i);                         // world: terrain/units/objects
    FUN_0058f230(cam);                       // effects for this camera
    FUN_0054c760();                          // HUD draw (per player)
  FUN_00629660(); ...post/blit (FUN_00627980, FUN_00625fe0, FUN_006273d0)...
  FUN_004091b0(); FUN_0054c7e0();            // full-screen UI, pushes to a queue at +0x2010 (max 0x3FF)
  FUN_00403c60();
  optional screenshot capture
FUN_00626c90();                              // EndScene
```

Present is **not** inside render. It runs on the next loop iteration via `FUN_00686550`.

### 2.3 Can render run N times per update?

- Structurally yes. Update and render are separate vtable slots, and render takes no time input. **[proven]**
- Whether it is idempotent is **[unverified]**. Concerns found:
  - `FUN_0040b390` -> `FUN_00491070` -> `FUN_00494310` allocates from per-player ring buffers (`*(iVar9+0x210c) += 3` cursor bumps). This is per-frame command/list building done in the update stage, and it is reset somewhere in the tick (likely `FUN_00490f80`/`FUN_00495630` on the last tick). If only render is repeated, these lists are simply re-consumed. If prep is repeated without a tick, they may grow.
  - `FUN_004983b0` (also in `FUN_0040b390`) compares a time value to a stored one and gates on a threshold (`_DAT_00725a78 < fVar4`). It may be wall-clock based.
  - `FUN_0054c7e0` (render) appends to a 0x3FF-entry queue each call. Its flush (`FUN_00553f10`) is in the same function, so repeating it is probably safe **[inferred]**.
- The cleanest split for a mod is therefore: update (`vtable+0x10`, including `FUN_0040b390`/`FUN_0054c5a0`) at 60 Hz, render (`vtable+0x14`) + Present every display frame.

---

## 3. How per-frame quantities advance

No global delta time or time scale feeds the simulation. Quantities advance by fixed per-tick steps **[proven for each quoted site]**:

- Scripted cameras: `FUN_00420d60`: `*(float *)(param_1 + 8) = (float)((double)*(float *)(param_1 + 8) + _DAT_00724c78);` (time += 1/60 each tick).
- Camera shake / spring: `FUN_00412a60`: `*(float *)(ESI+0x18) += *(float *)(ESI+8);` and the same for y/z (pos += vel, no dt).
- Option and default timers stored in ticks: `FUN_0060ccb0`: `*(short *)(param_1 + 0x50) = *(short *)(param_1 + 0x50) * 0x3c;` (x10 fields, seconds -> 60 Hz ticks).
- Scene frame counter: `FUN_00490f80`: `*(int *)(ESI + 0x2801c) += 1;`. Fixed dt: `*(ESI+0x27fd8) = DAT_00724878; FUN_005479e0(DAT_00724878);` (0x724878 = 1/60f). The "dt" parameter of `FUN_005479e0` and `FUN_00494260` (reads +0x27FD8) is always this constant.
- 0x724878 (1/60f) is used by `FUN_00490f80`, `FUN_004c0cd0`, `FUN_004c94f0`, `FUN_005026f0`, `FUN_00583e10`. 0x7248A8 (60.0 double) is used by 57 functions. 0x750A90 (60.0f) is used by 13.
- Integer countdowns: `FUN_0058f140`: `timer -= n` (n = ticks this frame).
- Slow-motion features exist in content (string "Reduces the speed of nearby enemies while using your special attack."). No global speed scalar was found; these are presumably per-unit speed factors **[inferred]**.

Conclusion: the simulation is a classic fixed-60 Hz-tick design. Making it variable-dt (route b) would mean touching hundreds of functions and assets authored in frames. **Not practical.**

---

## 4. Camera

KSG2 `CCamera` objects, one per player: **`DAT_0075c414 + 0x38 + p*0x280`** (p = 0/1 for split-screen). Layout **[proven]** from the setters and matrix builder:

| offset (from camera) | field | evidence |
|---|---|---|
| +0x04 | eye (vec4) | `FUN_00662b90`: `*(param_1+4..0x10) = *param_2...; *(param_1+0x154)=1` |
| +0x14 | target / look-at (vec4) | `FUN_00662bc0` |
| +0x24 | up | `FUN_00663030`: `FUN_00662c30(+0x34, +4, +0x14, +0x24)` (LookAt) |
| +0x34 | view (LookAt) | same |
| +0x74 | view with roll (`+0x144` roll) | `FUN_00663030` |
| +0xB4 | projection (fov +0x13C/+0x140, near/far +0x134/+0x138) | `FUN_00663090` |
| +0xF4 | view*proj | `FUN_00663240`: `FUN_00411040(+0xf4, +0xb4, +0x74)` |
| +0x154 / +0x155 | view / proj dirty flags | `FUN_00663240` |
| +0x158, +0x198.., +0x1D8 | derived matrices (frustum/billboard?) | `FUN_00412350` |
| +0x250..+0x25C | viewport x,y,w,h (floats) | `FUN_0040bc20` reads `iVar10 + 600/0x25c/0x250/0x254 + DAT_0075c414` |

Where it is written (all inside the sim tick, so 60 Hz) **[proven]** call chain, **[inferred]** roles:
- Director: `FUN_0040b520` -> `FUN_00422c80(DAT_0075c424)` -> per-slot mode 0/1 `FUN_00420d60` (scripted spline cameras, `WinCameraNN.bin`) or mode 2 `FUN_004212e0`.
- Gameplay follow camera: `FUN_004edfd0` (virtual, no direct caller) -> `FUN_00413fc0` -> `FUN_00414c70` (switch on mode `param_1[0xb]`: `FUN_004150e0`, `FUN_00415430`, `FUN_00417060`, `FUN_00417ad0`, `FUN_00415780`, `FUN_00415fa0`, `FUN_00418ec0`, `FUN_00414fe0`...) -> `FUN_004193c0` (computes eye/target, calls `FUN_00412a60` shake and `FUN_00663240`).
- Matrix finalisation: `FUN_004e95f0` -> `FUN_00412350` (per tick; `in_EAX` = camera; recomputes fov/aspect, `FUN_00663240(1,1)`, derived matrices).

**Interpolation hook (proposal):** after each sim tick, snapshot eye (+4), target (+0x14), up (+0x24), and fov (+0x13C) for each camera. Before each render, write lerp(prev, cur, alpha), call `FUN_00412350` (EAX = camera) to rebuild the matrices, run render, then restore the tick values. Must handle camera cuts: detect large jumps and skip interpolation.

**Update (section 7.2):** do not call `FUN_00412350` for the rebuild. It starts with the shake integration `FUN_00412a60` and would advance state. Use `FUN_00663240(cam,1,1)` + `FUN_004115b0` + `FUN_00411040`, and restore the whole 0x280 record after render.

---

## 5. Routes to 120/144/240 fps

### (a) Fixed 60 Hz sim + render-only frames + interpolation (recommended long-term)

Implementation as a hook DLL (d3d9 proxy / ASI):
1. Replace `FUN_00612290`: keep the timer struct updates, set the wait target to the display rate (or none), and **do not zero** 0x75504C after waiting.
2. Wrap app vtable slot +0x10 (`0x7175B4` -> `FUN_0040cd60`). If accumulator < 1, skip the update call entirely; else call the original, which runs floor(acc) ticks via the existing `FUN_0040b9b0` catch-up. Compute alpha = frac(acc) for interpolation. Alternatively, rewrite `FUN_0040b9b0` to allow 0 ticks.
3. Keep slot +0x14 (render) and the Present each iteration.
4. Interpolate the camera (section 4), then the **object transforms**.

Risk: **camera-only interpolation is not enough**. The camera follows the player character. A 240 Hz camera with 60 Hz characters makes the followed character (and every unit) visibly judder against the background. Unit/skeleton world matrices or bone palettes have **not been located yet** (next RE target: whatever `FUN_0040b410` -> `FUN_004910f0` / `FUN_00491480` / `FUN_005060d0` consume per unit). DW6 draws hundreds of units, so per-unit prev/cur matrix storage is needed. Other issues: particles/effects (`FUN_0058f230`) and UI animate per tick; split-screen doubles everything; render-side state mutation (2.3) is unverified.

Effort: camera + loop: ~1-2 weeks; units/bones interpolation: several more weeks of RE + testing. Risk: medium-high.

**First experiment (cheap, about a day):** run at 120 Hz with the limiter replaced. Call the update only on every second loop iteration (or when the accumulator is at least 1), with no interpolation. If the game runs at correct speed, renders duplicated frames without corruption, HUD glitches or crashes, then update/render separation is confirmed and interpolation work can start. Also check whether Present blocks at refresh (1.4).

### 5.1 Result of the first experiment (Dec 2026) **[proven]**

Implemented in `src/game/framerate.cpp`, behind `frame_decouple=1` under `[Display]` in dw6overhaul.ini (off by default, ini only). It also needs `fps_limit` set to something other than 60. Three call-site hooks, each filtered by return address:

- Limiter `FUN_00612290` at 0x40CEDC: forced to `doLimit = 0`. The overhaul's own limiter in the Present hook paces frames.
- Pad poll `FUN_00616a50` at 0x40D1BD: runs only on frames that will tick. Our own QPC accumulator decides that, at 60 ticks/s, capped at 4 ticks of catch-up.
- Update (app vtable +0x10) at 0x40CEC9: skipped on render-only frames. On tick frames it zeroes 0x75504C and calls the original, so the game runs exactly one tick.

Measured at 3840x2160 with `fps_limit=120` on a 119 Hz display:

| setup | sim ticks / 5 s | rendered frames / 5 s | avg frame | of which d3d9 Present |
|---|---|---|---|---|
| RenoDX HDR addon removed | 300 (60.0 Hz) | 582 (~116 fps) | 8.56 ms | ~5 ms |
| RenoDX HDR addon active | 292 | 292 (~58 fps) | 17.11 ms | ~12 ms |

- **Without the HDR addon:** game speed is correct and render runs at about 2x. In a battle we saw no corruption, crash or HUD breakage; the render path tolerates running twice per tick. One screenshot showed overlapping "ATTACK"/"Sec." text, probably the normal attack-up message (unverified). Frames are **duplicated**, not interpolated, so motion still looks like 60 fps. This only proves that update and render separate cleanly. It is not a high-frame-rate feature yet.
- **With the HDR addon:** the cap comes from **RTSS, not the proxy**. The test machine runs RivaTuner Statistics Server with a global limit of `Limit=11688` / 100 = 116.88 fps, i.e. 8.556 ms per present. Without the addon the loop measured 8.56 ms, which is that limit. With the RenoDX device proxy, each game frame makes two presents (the D3D11 flip swap chain inside the d3d9 Present, then the host d3d9 one). RTSS throttles both, so 2 x 8.556 = 17.11 ms, exactly the value measured in both stock and decoupled mode. The same effect holds **stock 60 fps play at 58.4 fps** with HDR on. The fix is user-side: an RTSS profile for `DW6_WIN.exe` with the limit off (README). The proxy itself presents with `Present(0, ALLOW_TEARING)` and the game asks for IMMEDIATE (`interval=0x80000000`). Untested: the frame rate with RTSS disabled for the game.
- **Catch-up below the target (fixed after the first run):** the first version always ran exactly one tick per tick frame, so below 60 fps the game slowed down (292 ticks in 5 s at 58 fps). The update hook now writes the owed tick count (1-4, float) to 0x75504C, and `FUN_0040b9b0` runs its usual batch. Measured in battle at `fps_limit=40`: 300 ticks / 200 frames per 5 s, nothing broken. The game clock confirms the speed: over the same 30 s of play, the pause screen's TIME LEFT fell 29.87 s at 40 fps decoupled and 29.20 s stock (the difference is pause/resume latency). FRAME SKIP (+0xD8) read 0 in this save. This relies on FRAME SKIP catch-up being allowed (+0xD8 = 0). Otherwise the game runs one tick per call, as stock does.
- A timing line `d3d9: avg frame X ms, of which Present Y ms` is logged every 300 frames while `frame_decouple` is on.

What remains for a real high-frame-rate mode:
1. Interpolation: camera (section 4), plus unit/bone transforms, which are still unmapped. Estimate: several weeks of RE and testing. Camera-only interpolation would make characters judder against the background.
2. Retest HDR pacing with RTSS disabled for the game (above).
3. The other loops that call the limiter (section 6) are untouched because the hooks match only the main-loop return addresses. Menus and loading screens keep the stock 60 fps pacing.

Until then, route (c), external frame generation, is the practical way to get more than 60 fps of motion.

### (b) Drive a global time step

Not available. There is no simulation-wide dt or time scale. 0x75502C (60.0) only converts real time into accumulator ticks. Setting it lower makes catch-up run fewer ticks, but it cannot make ticks smaller. 0x750B94 is dead. Every subsystem steps a fixed 1/60 per tick (section 3). Effort: prohibitive. Risk: very high.

### (c) External frame generation (fallback, available today)

Keep the game at its native 60 and generate intermediate frames outside: Lossless Scaling LSFG (windowed capture, works with any API), or driver frame generation (AMD AFMF / NVIDIA Smooth Motion). The driver options typically need DX11/12/Vulkan, so DX9 may need DXVK. **[unverified]**: compatibility with D3D9, with DXVK, and with the planned RenoDX HDR pipeline (DXVK changes the API that RenoDX hooks) all need testing. Effort: hours. Risk: low technically. Cost: added latency, UI/HUD and crowd artifacts, and it does not raise the simulation rate. The game's own limiter should stay at 60 for this route. Enabling the in-game FRAME SKIP catch-up (+0xD8 = 0, the default) keeps game speed correct when it drops below 60.

### Summary

| route | feasibility | effort | risk |
|---|---|---|---|
| (a) 60 Hz sim + interpolated render frames | feasible; loop split proven, transform interpolation unmapped | weeks | medium-high |
| (b) global time step | not feasible; no such variable | prohibitive | very high |
| (c) external frame generation | works now (tool compatibility unverified) | hours | low |

---

## 6. Open items

- `PresentationInterval` / refresh rate in `FUN_00624000` (Reset/CreateDevice params).
- Unit/bone transform storage and the per-unit render submission path (`FUN_0040b410` callees).
- Idempotence of `FUN_0040b390` (`FUN_00494310` ring buffers) and `FUN_004983b0` (time gate).
- Roles of `FUN_0059d760`, `FUN_0059b8e0`, `FUN_0059ec50` at the end of the update dispatcher.
- Other loops that call the limiter or Present themselves: `FUN_0040d330` (calls `FUN_00612290(!bVar4)` + `FUN_00686550`), `FUN_005b24c0`, `FUN_005b2630`, `FUN_005be930`, `FUN_005c7070`, `FUN_005e4a30`, `FUN_0060f730`, `FUN_0060fa00` (loading/movie/menu screens, likely). A replaced limiter must behave sanely in these too.
- Confirm in game which FRAME SKIP value maps to options +0xD8 = 0.

---

## 7. Frame interpolation: how a battle frame is built and where to blend (Dec 2026, static)

Goal: turn the duplicated frames of `frame_decouple` (5.1) into interpolated ones. For each rendered frame, draw the state blended between the last two 60 Hz ticks. Everything here is static RE (decomp, objdump, byte reads). Nothing was run. Prototype: `docs/re/framerate_interp_proto.cpp` (not wired, not built).

### 7.1 Summary

- The engine never calls `SetVertexShaderConstantF` or `SetTransform` for 3D objects itself. A vtable scan for device slot +0x178 finds no call. All shader constants go through `ID3DXConstantTable` (imported `D3DXGetShaderConstantTable` only) from a dirty-parameter commit. **[proven]**
- The renderer reads **live game memory** each time it draws: the camera record, the model node matrices, and the skin palettes. The tick writes all of them, the render only reads them, and nothing is cached on the GPU side between frames. Interpolating at the source is therefore enough: write blended values into those buffers before the render call and restore the tick values after it. **[proven]** for camera, officers and objects; for crowd soldiers see 7.4.
- Recommended strategy: **source-level interpolation around app render (vtable +0x14)**, with snapshots taken after each update that ran at least one tick. Constant-upload-level interpolation is ranked last (7.7).
- **Effects do not follow the live camera.** The tick bakes each effect display list together with its own copy of the tick camera, and the render draws with that copy (7.5). They need one extra write per render: the blended camera into the current display-list slot. World-anchored HUD markers are projected in the update stage and lag by up to one tick.
- Hardware instancing exists (`SetStreamSourceFreq`, 7.6). Its instance data looks static (loaded from the model file), so it is probably harmless.
- Provenance: 7.2 and the draw path in 7.3 were traced by me. The pose/job system in 7.3, and most of 7.5 and 7.6, come from two delegated static traces. I re-read the parts marked "re-read"; the rest is reported as delegated.

### 7.2 Camera

The `ksg2::CCamera` records are at `*(0x75C414) + 0x38 + p*0x280` (section 4). Section 4 lists the layout; these fields were confirmed again **[proven]**:

| off | field | evidence |
|---|---|---|
| +0x04 / +0x14 / +0x24 | eye / target / up | `FUN_00663030`: `FUN_00662c30(+0x34, +4, +0x14, +0x24)` (LookAt) |
| +0x144 | roll | `FUN_00663030`: `FUN_004a01f0(+0x74, +0x34, -roll)` when roll != 0, else +0x74 = +0x34 |
| +0x134 / +0x138 / +0x13C / +0x140 | near / far / fov / aspect | `FUN_00663090`: `FUN_00662e40(+0xb4, +0x13c, +0x140, +0x134, +0x138, ...)` |
| +0x158 | inverse of view (+0x74) | `FUN_00412350`: `call 0x4115b0` with `(esi+0x158, esi+0x74)`; `FUN_004115b0` is a 4x4 inverse |
| +0x198 / +0x1D8 | texture bias / bias * viewproj | `FUN_00412350`: `FUN_00411040(+0x1d8, +0x198, +0xf4)` |
| +0x270 + +0x274 | fov components | `FUN_00412350`: `+0x13c = (+0x274 + +0x270) * k` |

- The per-tick finaliser is `FUN_00412350` (EAX = camera). Called from `FUN_004e95f0` (tick) and `FUN_004fe970`. It is **not** safe to call for an interpolated rebuild: its first call is `FUN_00412a60`, the shake spring (`pos += vel`, section 3), which would advance state. **[proven]**
- Safe rebuild, for ECX = camera:
  1. `FUN_00663240(cam, 1, 1)`: thiscall with 2 stack args, `ret 8`. Entry bytes `56 8B F1 32 C0 38 86 54 01 00 00`. It rebuilds view (+0x34/+0x74), proj (+0xB4) and viewproj (+0xF4).
  2. `FUN_004115b0(cam+0x158, cam+0x74)`: cdecl inverse.
  3. `FUN_00411040(cam+0x1D8, cam+0x198, cam+0xF4)`: cdecl multiply.
  **[proven]** from the `FUN_00412350` disassembly at 0x412406-0x41243x.
- Render reads the camera at render time. `FUN_00664ba0` (scene begin, called in every world pass: `FUN_004910f0`, `FUN_00491480`, `FUN_00491940`) copies 0x54 dwords from camera+4 into the scene context +0x258 (`for (iVar2 = 0x54; ...) *puVar3 = *param_2`). `FUN_0058f230(cam)` (effects) and `FUN_004051c0` (light pick, reads camera+0x14) take the camera directly. So modifying the camera record before `FUN_0040bc20` propagates to every pass. **[proven]**
- Culling lists, the LOD choice and shadow volumes (`FUN_00491020`) are computed in the tick and update from the tick camera. With an interpolated camera, objects can pop at the frustum edge one tick late, and shadow cascades lag by up to one tick. **[inferred]**, judged minor.

### 7.3 Officers, horses, weapons, scene objects (`ksg2::CModelObject`)

Provenance:
- The draw path and the constant commit were traced by me.
- The pose/job system comes from a delegated static trace. I re-read `FUN_00505740` (arena flip and list walks), `FUN_00501080`, `FUN_00501450` and `FUN_00501b20` (allocators), `FUN_00667820` (palette), and `FUN_006870e0`, `FUN_00505950` and `FUN_004e9120` (join).
- The opcode handler roles, `FUN_00505840`, `FUN_00501870`, ponytail and cloth were not re-read. Their labels are the delegate's.

**Draw path (render).**
- `FUN_0040b410` -> scene coordinators. The `CSceneCoordinatorTemplate<S_SG_PRIMSET<CModelObject,...>>` vtable is at 0x71E620, with slot +4 = `FUN_00499810`. It reaches `FUN_0048e190` (primset loop over 8-byte (object, prim) pairs), which calls `FUN_00509710` (per-object state) and `FUN_0048e540`.
- `FUN_0048e540` dispatches to rigid `FUN_006654d0` -> `FUN_00665180`, or to skinned `FUN_00665650` -> `FUN_006652e0`. **[proven]**
- Those two either:
  - upload a palette already built in the tick: `FUN_00664fc0(count, ptr)` -> `FUN_0066f700(0, ptr, count*0x30)`; or
  - build the palette **at draw time from the live 4x4 node matrices**: `FUN_004a0690` begin, then per bone `FUN_004a06d0(i, node*0x40 + base)`, which transposes into a 4x3 staging buffer at shader+0x44+0x40+i*0x30, optionally after `FUN_00411040(tmp, node, offset)`.
  **[proven]** Which path a given mesh takes is **[runtime check]**. The prototype blends both buffers, so it does not depend on the answer.
- The constants then go out in the commit: `FUN_0066c5e0` / `FUN_00549890` -> `FUN_00678690` (dirty param blocks at state manager +0x20..+0x30, +0x38..+0x40) -> `FUN_006704b0` / `FUN_006711b0` -> `FUN_00670170` (VS) / `FUN_00670310` (PS). Type 7 is a matrix: VS single `FUN_004f3f70`, VS array `FUN_0066f1f0` = `ID3DXConstantTable::SetMatrixArray` (+0x58) on `*(ctx+0x134)+0xC`. The PS equivalents are `FUN_0066f400` / `FUN_0066f430`. The param slot holds a **pointer** to the source data (`param_2[0xc]`). **[proven]**

**Where node matrices are written (tick).** **[delegated]**, with the re-read parts listed above.
- Pose evaluation is a deferred command list. Records are 0x20 bytes, from `FUN_005010e0`. Worker threads run them: the interpreter `FUN_00687160` (worker `FUN_006875d0`) handles these opcodes:
  - 0x12: bind pose, `FUN_00666d70`
  - 0x11: motion sample, `FUN_00667c20`
  - 9: local TRS -> matrix, `FUN_00667190`
  - 5: hierarchy, `FUN_006693c0` -> `FUN_006674b0`, with parent attach in `FUN_00669100`
  - 8: palette, `FUN_00667820`
  - 10/11: physics jobs, `FUN_00686f70`
  - 1/2/3 are probably motion blend **[inferred]**.
- Recording and joining both happen **inside the sim tick `FUN_0040b520`**:
  1. `FUN_00505740` flips the arena and records phase A.
  2. `FUN_004eafb0` runs game logic while A runs.
  3. `FUN_00505840`: `FUN_00501870` writes the instance world matrix inst+0x80 on the main thread, then op 5/8 are recorded, then a flip joins A and starts B.
  4. `FUN_005058d0` records phase C.
  5. `FUN_004e90c0` -> `FUN_00505950` joins B and starts C.
  6. `FUN_004e9120` joins C.
  The flip, `FUN_006870e0` (re-read), runs `while (*(bank+0x18) != 0) Sleep(0);`, then `while (*(ch+0x14) != 0) Sleep(0);`, then swaps banks and `SetEvent`s the other bank if it is non-empty. **When `FUN_0040b520` returns, every node and palette write is finished.** That nothing is recorded after `FUN_004e9120` is **[inferred]** (only those five functions call `FUN_005010e0`).
- **Buffers are not stable across ticks.** `FUN_00505740`: `uVar3 = *(scene+0x18); *(scene+0x18) = uVar3 ^ 1; *(scene + uVar3*0xC + 4) = 0;` ping-pongs a linear arena. `FUN_00501080` allocates nodes (`count*0x40`) followed by the palette (`palCount*0x30`) and stores them in CMO+0x10 / CMO+0x28. Key snapshots by CMO address and re-read the pointers each tick. The previous tick's buffer survives until the tick after, but the prototype copies anyway.
- Ponytail (`FUN_006549a0`) writes node matrices, so node interpolation covers it. Cloth (`FUN_0065bac0` -> `FUN_0065b660`) writes double-buffered **vertices** (+0x170/+0x174, swapped in `FUN_00654820`), so cloth is not covered and draws at tick rate. **[inferred]**

**Enumeration** (prototype `EnumerateModels`). **[proven]** from `FUN_00505740` and the allocators.

| item | location |
|---|---|
| scene | `*((*(0x75C4BC) ? *(0x75C4BC) : *(0x75C4D0)) + 0xC)` |
| characters | list head scene+0xF7F78, next +0x6C, CMO at inst+0x30 (nodes inst+0x40, palette inst+0x58, model index from (char) inst+0x568) |
| rigid objects | head scene+0xF94B0, next +0x74, CMO at +0x80 (nodes +0x90, palette +0xA8) |
| CMO+0x04 | model index |
| CMO+0x0C | `CModelData` |
| entry | `(*(CModelData+0x30)+0xC)[idx]` |
| node count | `*(short*)(*entry + 4)` |
| palette count | `entry[4]`; skinned when 2..255 (`FUN_00501450`: `... + 0x10) - 2U < 0xfe`) |

The world matrix at index -1 (`FUN_00501020` returns `nodes - 0x40` for an out-of-range index) is not a reserved slot in the arena. It is the previous allocation, so it must not be touched. **[inferred]** (the arena allocators reserve no slot before the nodes).

### 7.4 Crowd soldiers (the hundreds of generic units)

These do not go through the tick's command lists.
- Their pose and palette are built on the main thread in the **update stage after the ticks**, once per viewport: `FUN_0040bbe0` -> `FUN_0040b390` -> `FUN_00491070` -> `FUN_00494310` / `FUN_00495b60` -> `FUN_00495d80`.
- Each soldier gets a CMO-like record in a per-viewport ring: `param_1 + 0x164f0 + (bank*0x200 + n)*0x44`. The palette comes from a per-update arena (`FUN_0048f5e0` sets record+0x28). Then:
  - `FUN_00667240(3, soldier)` evaluates the pose on the main thread;
  - `FUN_00667820()` builds the palette;
  - `FUN_004996c0` submits the record.
  **[proven]**
- Registers at the three call sites in `FUN_00495d80` (0x49605E, 0x4961A8, 0x4962B1): `push ebp; push 3; mov ecx,esi; call 0x667240; mov ecx,esi; call 0x667820`. So **EBP = soldier struct, ESI = ECX = record, EDI = viewport** (`[ebp+edi*4+0x174]` just after). Bytes at 0x49605C: `8B CE E8 BD 17 1D 00`. **[proven]**
- Because this runs once per update and render only reads the record and palette, the palette stays valid across render-only frames. Interpolate by keying on (soldier, viewport), as the prototype's `Hook_PaletteBuild` does with a return-address filter on `FUN_00667820`. Entry bytes `81 EC B0 00 00 00` (sub esp,0xB0), 6 bytes, no relative operand.
- Call chain re-read: `FUN_0040b390` -> `FUN_00491070` -> `FUN_00494310`, which calls `FUN_00495d80` at 0x49481A. **[proven]**
- The other crowd-manager `FUN_00667820` sites have a **different layout**: 0x49577A (`FUN_004956b0`), 0x495CE3 (`FUN_00495b60`), 0x496668 (`FUN_00496330`), 0x49687F and 0x496B29 (`FUN_00496950`).
  - Each runs `call 0x48f5e0; mov ecx,esi; call 0x667820` with **no** `FUN_00667240` pose call, and EBP = manager base (`lea ecx,[ebp+...+0x274f0]`), not a soldier. **[proven]**
  - So these records reuse poses built elsewhere (impostor or LOD variants?). They need a different key, for example the record's source node pointer. **[open]**
  - The worker sites 0x686C43 and 0x687378 are the tick job paths from 7.3.
- LOD and impostor changes are decided per update (`FUN_00499330` / `FUN_00499380`). A soldier that switches path has no previous palette and pops at tick rate. That is acceptable.

### 7.5 Effects, particles, UI

From a delegated static trace, except where marked "re-read".

**Main effect system: the tick builds it and bakes the camera in.**
- `FUN_0040b260` (tick tail, re-read) calls `FUN_00583d50` (manager update, frame counter `[0x38b]++`), then `FUN_00584010(DAT_0075c594, vp)` once per viewport.
- `FUN_00584010` (re-read) passes `cam+4` to `FUN_0062e890` / `FUN_0062e690`, and in the second case `SetEvent`s two worker objects.
- Display-list Begin, `FUN_0062efb0` (`ksg2::CDX9EffectDisplayList`, ring of slots at `dl + 0x2c + idx*0x270`, idx at dl+0x28, ring size at +0x24):
  - copies the tick camera (cam+4, 0x150 bytes) to **slot+0xE0**, and `DAT_0075c404 + vp*0x40` to slot+0x230;
  - writes the inverse view into slot+0x60;
  - locks the VB and writes every vertex on the CPU (`FUN_0062ec50` -> `FUN_00636e50`, jump table 0x6E6280).
- Billboards are baked in world space from the tick camera's right/up rows (`FUN_00636f50`: `pos ± w*row(+0x40) ± h*row(+0x50)`).

**Render draws with the baked camera, not the live one.**
- Chain: `FUN_0040b410` -> `FUN_00584200` -> `FUN_005842e0` -> `FUN_0062e6d0` -> `FUN_0062ecf0` -> `FUN_00630b70`.
- This hands slot+0xE0 and slot+0x230 to the shader Begin `FUN_0062dd10`, which builds view and near/far from that copy (camera pointer at shader+0x944).
- So **effects would swim against an interpolated scene.** Fix: before each render, write the blended cam+4 block (0x150 bytes) into the slot being drawn at +0xE0, and restore it afterwards.
  - Which slot that is (idx before or after Begin's advance) is a **[runtime check]**.
  - The display list for a viewport is `*(DAT_0075c594 + (vp*5+4)*4)` (`param_1[param_2*5+4]` in `FUN_00584010`); **[inferred]** that it is the same object.
  - Billboard orientation stays one tick stale, which is minor.
- Drawing twice per tick is safe: `FUN_0062ecf0` unlocks only when `slot[1] != 0`, and `FUN_00630a80` only reads. **[delegated]**

**Other effects.** **[delegated]** unless noted.
- Custom particles and Musou link beams (`Effect::CCustomParticleDisplayList`, `CGekiMusouLinkEffect`): the VB is filled in the tick by `FUN_00581790` -> `FUN_00580be0`, using tick eye `DAT_0075c414+0x3c+i*0x280`, and drawn in render by `FUN_005806d0`. These are world-space vertices, so they re-project with the camera. The geometry stays at 60 Hz.
- `FUN_0058ac30`: VB filled in the tick (`FUN_00589210`), draw only in render (`FUN_0058ac90` -> `FUN_00588790`). Class unknown.
- Weather (`Effect::CWeatherDisplayList`, 0x592300) is built **in render** with the **live** camera (`FUN_00598400` -> `FUN_005924c0` -> `FUN_005930c0`). It follows interpolation automatically. Its particles advance in the tick. **[inferred]**
- Not checked: the Accessory classes (`CSpriteAccessory`, `CBillboardAccessory` at 0x6756C0, `CShaderAccessory` at 0x67AE40), i.e. whether they read the live camera. **[open]**
- **Effect worker join [open]:** `FUN_00584010` signals two workers in the tick. If they are joined only at render and read the camera record, `ApplyBlend` would race with them on the first render after a tick. Find their join (candidates: `FUN_0058f3f0` at the start of `FUN_0058f230`, `FUN_0062e690`) before wiring.

**HUD and UI.** **[delegated]**
- Render only enqueues prebuilt sprite arrays (`FUN_0054c760` / `FUN_0054c7e0` -> queue `DAT_0075c52c+0x2010`, flushed and reset by `FUN_00553f10`). Repeating it is safe; 5.1 confirms this in game.
- The `FUN_00627ce0` batch holds screen-space XYZRHW quads (stride 0x1C, appended by `FUN_00627500`), filled during render.
- World-anchored markers are projected in the **update stage**: `FUN_0040b390` -> `FUN_0054c540` -> `FUN_00563720` (uses cam+0x1D8) / `FUN_00562060`. They lag an interpolated camera by up to one tick.
  - Option: re-run `FUN_0054c540(vp)` per render with the blended camera. That it has no side effects is **[runtime check]**.
- `FUN_004983b0` (open item in 2.3) is **not** a time gate. It compares camera yaw (atan2 of target - eye) against the stored +0x2b574, with threshold 0.2608 rad at 0x725A78, and passes a refresh flag. **[delegated]**

### 7.6 Hardware instancing and other non-CMO geometry

- Instancing lives inside the normal model draw, not in a separate system. The per-submesh draw `FUN_00663dc0` (called at the end of `FUN_006654d0` / `FUN_00665650`) chooses `FUN_006268d0` when `*(*(this+4)+0x1c) != 0`, with instance count `*(short*)(*(this+8)+0x14)`.
- `FUN_006268d0` -> `FUN_006269c0` sets `SetStreamSourceFreq(stream, 0x40000000|n)` (`D3DSTREAMSOURCE_INDEXEDDATA`) for geometry streams and `0x80000001` (`INSTANCEDATA`) for instance streams.
- `FUN_00663d40` binds the instance streams from `*(*(this+4)+0x1c)`: buffer `+0xC + (i + byte[+0x46]*4)*4`, offset `*(ushort*)(prim+0x16) * stride`. **[proven]** for the calls. The descriptor also has a 4-way set selector (byte +0x46).
- A delegated search found no code store to +0x44 / +0x46 in the engine range. The descriptor is therefore probably loaded from the model file, with static instance VBs. **[inferred]**
- The path is reached from the generic mesh draw and from the map-object renderer `FUN_00509900` (`CActList<CModelObj,50>`).
- What is drawn this way is **[open]**. Log `SetStreamSourceFreq` in battle.
- Per-instance transforms in a vertex buffer cannot be reached by blending CMO arrays. If the data is static, instanced props do not move and only need the camera, so this is harmless. **[inferred]**
- Terrain, sky and water use their own shaders (`Terrain::CLandscapeShader`, `CSkyPlaneShader`, `CStreamWaterShader`) and are static apart from the camera. The water shader (`FUN_0067a7f0`, `sin(t*freq)` from params[0x10a]/[0x10b]) and the cloud shader (`FUN_0048f090`) accumulate nothing in render. **[delegated]** Who advances their time inputs is **[open]**; probably the scene tick `FUN_00490f80` -> `FUN_005479e0(1/60)`. Since nothing advances in render, scroll cannot speed up at high fps. Scroll would step at 60 Hz, which is acceptable.

### 7.7 Strategy choice

| option | covers | risk | verdict |
|---|---|---|---|
| **A. Source-level: blend camera record + CMO node/palette arrays + crowd palettes in place around app render, restore after** | camera, all officers/horses/weapons/objects, crowd soldiers (main path), ponytails, weather; effects need the extra slot+0xE0 camera write (7.5) | needs the enumeration in 7.3 / 7.4 to be complete; a missed producer just stays at 60 Hz (no corruption) | **recommended** |
| B. Constant-upload level (`FUN_00670170` type 7, keyed by the `param[0xc]` source pointer) | anything that uploads matrices | source pointers are per-tick arena addresses (7.3) or the shared staging buffer (shader+0x44), so they are not stable keys; it would need draw-identity matching | fallback only |
| C. Device level (`SetVertexShaderConstantF` in d3d9.dll, keyed by draw call order) | everything with constants | draw order changes with culling, LOD and spawns; constants mix view and world; instanced and CPU-built geometry are invisible | rejected |

Why A is minimal and robust:
- The render path never writes the matrices it reads (7.3, 7.4). The blend is a pure "write before, restore after", and the restore makes the next tick byte-identical to the stock game.
- Every write is guarded. A buffer is only overwritten when its memory still equals the captured tick values (`memcmp`). Anything changed after capture is left alone.
- Failure is graceful. An object we do not know about simply renders at tick rate, as it does today with `frame_decouple`.

### 7.8 Implementation plan (hook sites)

All bytes are read from the exe (`rd.py b`). **[proven]** for bytes and register context unless marked.

| # | site | bytes | context | action |
|---|---|---|---|---|
| 1 | app update `FUN_0040cd60` (already detoured in framerate.cpp) | `8B C1 8B 48 10 83 F9 05 77` | thiscall ECX = app; main-loop call `40CEC7 call edx`, ret to 0x40CEC9 | change the tail-jump into a call: after the original returns, `OnUpdateDone()` captures camera(s) + models, but only if ticks ran |
| 2 | pad poll `DecideTick` (framerate.cpp) | — | — | also export `g_ticks_this_update` (owed, 0 on render-only frames) and `g_alpha` = `g_acc` as it stands **on entry, before the new elapsed time is added**, clamped to [0,1] (7.9) |
| 3 | app render `FUN_0040cdf0` | `55 8B EC 83 E4 F8 8B 41 10 83 F8 05` | thiscall ECX = app, no args, `ret`; main-loop call `40D1EC call eax` (`8B 13 8B F0 8B 42 14 8B CB FF D0`), ret 0x40D1EE; battle when `[ecx+0x10] == 0` (jump table 0x40CE34 -> `FUN_0040bc20`) | filter on the return address 0x40D1EE and state 0; `ApplyBlend()`, call the original, `RestoreTickState()` |
| 4 | palette build `FUN_00667820` | `81 EC B0 00 00 00` | fastcall ECX = CMO; the crowd sites return to 0x496063 / 0x4961AD / 0x4962B6 with EBP = soldier, EDI = viewport | after the original returns, `OnCrowdPalette(ebp, ecx, edi)` |
| 5 | camera rebuild (called, not hooked) | `FUN_00663240` `56 8B F1 32 C0 ...` (thiscall, ret 8); `FUN_004115b0` `81 EC B0 00 00 00` (cdecl out,in: plain `ret` at 0x411E4A, caller cleans 0x14 bytes together with the `FUN_00411040` args at 0x4124FB); `FUN_00411040` (cdecl out,a,b) | — | see 7.2 |
| 6 | effect display-list camera (data write, no hook) | — | slot+0xE0, 0x150 bytes (7.5) | inside ApplyBlend/Restore: write the blended cam+4 block into the slot being drawn **[runtime: which slot]** |

Data per tick:
- 2 x 0x280 bytes of camera.
- Per CMO: nodes x 64 B, plus the palette x 48 B when skinned.
- Per crowd soldier and viewport: palette x 48 B.

Estimate: a few hundred KB per tick, copied once per tick. The blend is the expensive part: one decomposition plus slerp per matrix per render frame. If needed, gate it by distance or skip far crowd LODs.

Blend formula, per affine matrix (row-major D3D, rows 0-2 = basis, row 3 = translation):
- Translation: `T = lerp(Ta, Tb, t)`.
- Scale: per-axis `s_i = lerp(|row_i a|, |row_i b|, t)`.
- Rotation: `R = slerp(q(Ra / sa), q(Rb / sb), t)`, shortest arc, with an nlerp fallback when `dot > 0.9995`.
- Rebuild: `row_i = R_i * s_i`.
- Degenerate or mirrored bases (scale ~0, det <= 0) take `b`.
- 4x3 palette entries are transposed columns. Convert them to 4x4, blend, and convert back.
- Blending skin matrices (`node * invBind`) instead of nodes moves pivots along a chord rather than an arc. Over one 16.7 ms tick the difference is negligible. **[inferred]**

Guards:
- **Camera cut**: if eye or target jumps more than a threshold between ticks, skip camera blending for that tick. Scripted cameras (`FUN_00420d60`) cut. A cleaner signal would be the director's mode switch in `FUN_00422c80`. **[runtime: threshold]**
- **Teleport/respawn**: if a root translation jumps more than a threshold, do not blend that model.
- **New or despawned objects**: there is no previous snapshot, so the object draws at its current pose.
- **Catch-up batches** (more than 1 tick per update): drop `prev` and draw the current pose.
- **Non-battle states** (menus, loading, movies, event scenes outside app state 0): no blending. The other loops in section 6 are untouched anyway.
- **Pause**: when the game is paused, ticks keep running with frozen state, so prev == cur and the blend is a no-op. **[inferred]**

### 7.9 Alpha and latency

The loop order is update -> limiter -> Present -> poll (`DecideTick`) -> render. A tick decided at the poll runs at the **next** iteration's update, after this iteration's render.

Let `a` be the accumulator on entry to `DecideTick` (before it adds the new elapsed `e`), and `r = a + e`. In every case the newest **executed** tick has nominal time `poll - r`.
- If `r < 1`, the last crossing was decided at an earlier poll.
- If `r >= 1`, the crossing just decided has not run yet, and the one before it is at `poll - r`.

Displaying time `poll - d` between `prev` and `cur` needs `alpha = 1 - d + r`. With `d = 1 + e`, this gives **`alpha = a`**, always in [0,1). The rendered state is then the previous poll time minus one tick: uniform steps of one frame, latency one tick plus one frame.

Worked example at a steady 120 fps (e = 0.5):
- `alpha = a` gives 0.6, 0.1, 0.6, 0.1 against the correct pairs, so each displayed step is 0.5 tick.
- The first rule I wrote (`alpha = 1` when a tick is decided, else the remainder) gives steps alternating 0.6 / 0.4. It is wrong and has been removed from the prototype.

With catch-up batches (owed > 1), clamp alpha to 1 and drop `prev` (7.8).

### 7.9a Implementation status (2026-12-13)

Wired as `src/game/frame_interp.cpp` (not run yet). `[Display] frame_interp` (ini only, needs `frame_decouple=1`): 0 off (no hooks; the update hook keeps its tail jump), 1 capture + log only (snapshots, a dry-run blend for cost, no writes), 2 camera, 3 + model objects, 4 + crowd palettes. Changes from the prototype: the render hook saves all registers around its C calls; the palette-builder filter compares `[esp]` directly so pass-through callers (worker threads) see no register change; list walks stop after 4096 entries; crowd captures off the main thread are counted and skipped; every capture/blend/restore pass runs under SEH and a fault disables the feature for the session. Every 5 s the log prints `interp L<n>: ...` with ticks, batches, renders, models/nodes/palettes/crowd per tick, camera cuts, arrays changed between capture and render, teleports and the capture/blend cost. The effect camera copy (7.5) is not handled.

### 7.10 Open items needing a runtime check

1. Whether skinned officers draw through the precomputed palette (`FUN_00664fc0`, CMO+0x28) or rebuild it from the nodes. The prototype blends both, so this only affects cost.
2. Completeness of the two scene lists: are there CMOs elsewhere? Candidates are event-scene actors and the instanced/other paths in 7.6.
3. The other `FUN_00667820` crowd call sites (0x49577A, 0x495CE3, 0x496668, 0x49687F, 0x496B29) and their register layout.
4. Which motion and cloth paths exist. Cloth writes vertices (7.3) and stays at 60 Hz.
5. Camera-cut and teleport thresholds; the musou/zoom camera FOV blend.
6. CPU cost of blending at 240 fps with a full crowd. Measure it, and consider distance LOD for the blend.
7. That `nodes - 0x40` is never real data (the prototype does not touch it).
8. HDR addon and RTSS pacing, as in 5.1.
9. Effects: which display-list slot is drawn (idx before or after the advance in `FUN_0062efb0`), and whether overwriting its +0xE0 camera stops effects from swimming (7.5). Also where the effect workers signalled in `FUN_00584010` are joined: if at render, they race with `ApplyBlend`.
10. World-anchored HUD: whether `FUN_0054c540` can be re-run per render without side effects.
11. Whether instancing is used at all in battle (log `SetStreamSourceFreq`).
12. The prototype has never been compiled.

---

## 8. Frame pacing and hitches (2026-12-20)

User report: hitching in battle "despite Afterburner showing 117 fps" (G-Sync, 120 Hz), not remembered from before, and frame drops on the preparation screen. Static review of the DLL, the logs of 2026-12-20 (`dw6overhaul.log`, `.log.2`) and the RTSS profiles on the test machine. No game run.

### 8.1 Why Afterburner shows 117 fps: two presents per frame, RTSS throttles both **[proven]**

- `frame_decouple=0`, so the game's own limiter `FUN_00612290` paces the main loop at 60 Hz and every loop runs at least one tick (1.1, 1.2).
- RTSS has a global limit `Limit=11688`, `LimitDenominator=100` (116.88 fps) in `Profiles\Global`, and there is no `DW6_WIN.exe.cfg` profile. Read 2026-12-20.
- With the HDR add-on, each game frame is two presents (5.1). RTSS limits each one, so a frame takes 2 x 8.556 = 17.11 ms. The game runs at **58.44 fps**, and Afterburner counts 116.88 presents/s ("117 fps").
- 58.44 fps is under the 60 Hz tick rate. The game does **not** catch up: in all four logs of 2026-12-20, the game clock (`ps2: event action at M:SS`) against wall time never exceeds 0.979-0.988 over spans of 130-300 s. The upper bound allows for the 1 s resolution, and pauses only lower the ratio. 58.44/60 = 0.974, and 5.1 measured 0.973 on TIME LEFT. So the main loop discards the accumulator (options +0xD8 FRAME SKIP nonzero, or battle flags & 0x3E0; 1.2) and runs one tick per frame: the game runs **2.6 % slow**, evenly. Earlier drafts expected a 2-tick catch-up frame every ~0.6 s; the logs rule that out. The battle line of the frame-time log now prints `frames without catch-up (FRAME SKIP n)` to show which condition holds.
- So RTSS explains "117 fps" and the slow-down, but not by itself a hitch. **[unverified]**: if G-Sync does not engage for the borderless D3D11 flip swap chain, 58.44 fps on a fixed 120 Hz scan-out holds every ~19th frame for 3 refreshes instead of 2, a judder about every 0.32 s. The frame-time log cannot see that; test step 2 of 8.6 (RTSS limit off, an even 60 = 2 refreshes per frame) tells.
- Fix (user side, README "Frame rate with HDR and RivaTuner"): an RTSS profile for `DW6_WIN.exe` with Framerate limit 0. The game then runs at its own 60 and Afterburner shows about 120.
- The DLL now checks at the first Present (`core/pacing.cpp` `CheckRtss`). If `RTSSHooks.dll` is loaded, it reads the Global and `<exe>.cfg` profiles (read-only) and logs the effective limit. If the limit divided by the presents per frame is below 60.5, it also logs a `pacing: WARNING` line. RTSS can inject after the first Present, so the check is repeated at each 10 s report until the module is found.

### 8.2 The frame-time diagnostic: `[Debug] frame_stats` (ini only, default 1)

Implemented in `src/core/pacing.cpp`. The values:
- 0: off.
- 1: one block every 10 s.
- 2: also one `pacing: hitch` line per frame longer than 2.5x the previous window's median for that screen, at most 20 per window.

**Frames.** A frame is the interval between two calls of the d3d9 Present hook. This counts game frames: the HDR add-on's inner D3D11 present is not counted. Each frame is tagged with the screen it ended on:
- `battle`: battle scene sub-state 0.
- `prep`: sub-state 1-2 with camp menu mode 0. Mode 0 = preparation is **[inferred]** from pause_map.md, so the raw sub-state and mode are logged too.
- `pause`: mode 1-2.
- `battle menu` / `battle (other screen)`: any other sub-state.
- `outside the battle scene`: title, menus, movies, loading in other scenes.

**Timed scopes** (`pacing::Scope`, QPC). Each cost goes to the current frame on the render thread, or to "other threads" totals elsewhere:

| cost | where |
|---|---|
| `Present` | the real `IDirect3DDevice9::Present` call (driver, HDR add-on, RTSS sleeps) |
| `game limiter` | `FUN_00612290` at the main-loop call site 0x40CED7 (its wait) |
| `tex read` / `tex upload` | texture replacement: DDS read and checks / staging copy and `UpdateTexture` |
| `post_aa alloc` | post-AA render-target creation |
| `log` | `LOG()` (synchronous `fputs` + `fflush`) |
| `loose read` | a LINKDATA override served by the `ReadFile` hook (open, read, close of the loose file) |

A `LOG()` inside another scope (a texture read that logs an error, for example) is counted in both.

**Sim ticks per loop.** Read at the main-loop limiter call, right after the update: 0x755058 = 1 marks a catch-up batch and 0x755054 holds its tick count; otherwise one tick. This is only meaningful in battle, and not counted with `frame_decouple` on. The limiter hook (framerate.cpp) now wraps the main-loop call, since the limiter is `ret 4`, to time it. Other callers only increment a counter. With `frame_stats=0` the hook is the old filter.

**The block** (one line each in the log, wrapped here):
```
pacing: 10.0 s: 584 presents (58.4/s), 584 main-loop iterations, 0 limiter calls from other loops
pacing:   battle: 584 frames, ms p50 17.11 p95 17.30 p99 17.60 max 23.10, 0 over 2x median; sim ticks 584 in 584 loops,
          0 catch-up loops (most ticks in one: 1), 584 frames without catch-up (FRAME SKIP 1); per frame Present
          12.10 ms, game limiter 0.01 ms
pacing:   worst frame 23.10 ms (battle, 4.2 s before this line, 1 loops, 1 ticks): Present 12.0, game limiter 0.00,
          log 0.05 (1); rest 11.05 (game work and unhooked calls)
pacing:   totals: render thread [log 0.40 (9)], other threads [tex read 12.30 (4), loose read 3.10 (22)]
```
These are illustrative numbers for the RTSS case of 8.1, where Present carries most of the frame and the limiter never waits.

**How to read it:**
- **Presents per second.** About 58.4 means the RTSS cap of 8.1 (with `frames without catch-up` equal to the frame count: the game runs slow). About 60 with `game limiter` around 10+ ms means the game's own limiter paces and the cap is gone.
- **The worst frame.** Its biggest named cost is the cause. A large `rest` means game work or something not instrumented.

### 8.3 post_aa: composites into off-screen targets thrashed three 4K targets **[proven, fixed]**

- **What the logs show.** `dw6overhaul.log` (2026-12-20 22:31-23:03) has 159 `post_aa: frame copy` reallocations: 80 at 3840x2160, 42 at 482x272 and 37 at 962x542. Two battles flip between sizes every few frames, sometimes every frame (22:54:00.853 / .869 / .887 / .905, 17 ms apart). `.log.2` has the same with 960x540 (97x) and even 8192x8192 (110x, the shadow map, an older build).
- **Why.** `AfterDraw` filtered the first draw of any composite shader, whatever the render target. The game sometimes runs a composite into a quarter-size target: 482x272 created from 0x67F9DA, 962x542 from 0x67FF4C, both A8R8G8B8 and reported as FP16 at draw time (the HDR add-on upgrades them). Their purpose is not identified. The `rt: ... fmt=113 ... from 626BC0` lines at the same milliseconds are post_aa's own frame copy, created inside the game's draw at 0x626BC0. Each size change released and recreated the frame copy and both SMAA targets: three render targets of 4K size, FP16 for the copy. That costs one hitch per switch.
- **Second effect.** The one pass per frame was spent on the small target, so on those frames the real frame got no AA. AA flickered.
- **Since when.** SMAA (two of the three targets) landed 2026-12-20 00:08 (661e08a). That fits "don't remember it". FXAA (since 12-11) already thrashed the copy.
- **Fix** (`post_aa.cpp` `IsFrameTarget`). Only a target between 3/4 and 1x of the back buffer in both dimensions is filtered. The back buffer size is cached and dropped at Reset. Other targets are skipped without spending the frame's pass. Each skipped size is logged once: `post_aa: composite into a 482x272 target (back buffer 3840x2160) is an off-screen pass - not filtered`. Resource creation is timed as `post_aa alloc`.
- **A/B:** the add-on menu's Anti-aliasing setting (live).

### 8.4 Texture replacement read DDS files on the render thread **[proven mechanism, fixed]**

- **Before.** A hit became Pending, and its replacement was built at the first `SetTexture` with no budget: `ReadAll` of the DDS (p50 1.4 MB, p90 5.6 MB, p99 22 MB, max 89 MB), parse, zero check, staging copy, `UpdateTexture`. The Present drain did the same, checking its 4 ms budget only after each whole file.
- **Where it hurt.** The log shows the bulk on the preparation screen: 157 pending at 22:50:27, with loaded rising 1767 → 2040 and live memory 449 → 1110 MB by 22:50:57, while the prep map was up (22:50:25-37). Mid-battle loads are rare. No `hashed` line changed between 22:50:57 and 23:03:27, the whole Ru Xu Kou battle.
- **Now.** A background reader thread (below-normal priority) reads and checks the file. The read is requested as soon as the fill is hashed (`UnlockRect`), so it is usually done by the first bind. Read-ahead is capped at 96 MB, since the process is 32-bit. The render thread only uploads.
- **Inside the battle scene** (preparation, battle, pause), a bind whose file is not read yet shows the stock texture for those frames. The Present drain uploads delivered files first, within the 4 ms budget, and asks again for entries that went back to Pending after a Reset.
- **Outside the battle scene** (title, menus), a bind still reads in place as before: a hitch there is invisible, and pop-in is not.
- **Unwanted reads.** Files no entry waits for any more are skipped by the reader, and dropped from the read-ahead once a second.
- **New stats** in the 30 s `texreplace:` line: files read in the background / in place, binds shown stock while reading, MB read ahead.
- **A/B:** `[Quality] texture_replace=0` (ini; restart).

### 8.5 Checked, not changed (measure first)

| item | finding | verdict |
|---|---|---|
| `LOG()` | synchronous `fputs` + `fflush` per line under a mutex, plus `OutputDebugStringA`. About 3300 lines in 32 min; the only bursts were the post_aa pairs (8.3). | timed as `log`; make it a queue + writer thread only if the log shows ms |
| loose-file reads | the `ReadFile` hook opens, reads and closes the loose file on every override read. The Japanese voice bank (new 12-20) is an override, so every voice clip does this. | timed as `loose read` (render vs other threads); a cached handle is a small fix if it shows |
| prompts `OnPresent` | 247 `GetAsyncKeyState` calls per frame (keyboard detection) | constant cost, not a hitch |
| prompts `OnSetTexture` | `GetPrivateData` on every bind | constant cost |
| debug_capture | two `GetFileAttributesW` every 15 frames | negligible |
| `[Debug] watch_unit_list=1` (user ini) | debug registers set on ~100 threads at each battle-state creation, disarmed within ~170 ms | load-time only; set it to 0 when done |
| game limiter | `Sleep(1)`-based wait to 1/60 s, `SetThreadAffinityMask(1)` every frame (1.1) | stock behaviour; the `game limiter` time and p95/p99 show its jitter. A precise QPC wait is the candidate fix |
| overlay | (superseded by 9.3: the own menu draws with the add-on loaded, and built a state block every frame until 12-21) | fixed in 9.3 |

Open hypotheses for the measurement to settle:
1. In battle the hitch was mainly the post_aa thrash (8.3, now fixed), seen in two battles of the 22:31 session. Beyond that, the RTSS cap (8.1) is a candidate only through scan-out judder if VRR does not engage.
2. Prep-screen drops are the texture reads of 8.4 plus the same cap. The `prep` line's worst frame and the `tex read` totals tell.
3. Game-limiter jitter (`Sleep(1)`) shows as p99 above about 18 ms with a small `rest`.

### 8.6 Test plan

1. Install the build, play one battle (with prep screen) as before, without changing RTSS, and send `dw6overhaul.log`.
   - **Look for:**
     - `pacing: RTSS hooked ... frame limit 116.88 fps from the Global profile; 2 present(s)` and the WARNING line.
     - About 58.4 presents/s in battle, with `catch-up loops` near 0 and `frames without catch-up` near all of them (8.1). That line also gives the FRAME SKIP value.
     - `post_aa: composite into a ... target ... not filtered` and no repeated `post_aa: frame copy` lines.
     - `texreplace: background reader started` and its counts.
2. Same, with an RTSS profile for `DW6_WIN.exe` and Framerate limit 0. Expect about 60 presents/s, no catch-up loops, and Afterburner about 120.
   - If hitching that remains after step 1 goes away here, the RTSS cap (scan-out judder, 8.1) was it.
   - If `game limiter` jitter remains (p99 well above 16.7), the limiter wait is next.
3. If anything still hitches: set `[Debug] frame_stats=2` and note the time of a hitch. The `pacing: hitch` lines name the cost.
4. A/B toggles:
   - Anti-aliasing in the add-on menu (live).
   - `texture_replace=0` (restart).

---

## 9. Frame pacing, second pass: RTSS budget, attribution of the "rest" spikes (2026-12-21)

User report: pacing "mostly good but distracting", and the PS2 maps (PC maps 24-28) seem to hitch more than the PC maps. Static work plus the user's logs of 2026-12-21: seven battles under the RTSS global limit of 116.88 (sessions 00:19, 02:33, 02:59), and one battle after the user gave `DW6_WIN.exe` its own RTSS profile with limit 0 (session 03:37). All 4K with the HDR add-on. No game run by me. Nothing of RTSS is read for writing or changed.

**Result in two lines:** with the cap gone, the game loop on the same PS2 map went from p95 18.5 / p99 20 ms with a 28-35 ms frame in every third window to p95 16.9 / p99 17.1 ms with five frames over 20 ms (none over 26) in seven minutes (9.1). **But the user reports that it "feels even worse", with RTSS still showing 120 fps**: the loop is now even, so what is left is between Present and the display (9.7).

### 9.1 The RTSS two-present effect, in numbers

- RTSS interval: 1000 / 116.88 = **8.556 ms** between any two presents it sees. An HDR frame is two presents back to back (the add-on's D3D11 flip, the visible one, then the host d3d9 one; 5.1), so a frame is 17.112 ms: 58.44 fps, the game 2.6 % slow (8.1). **[proven]** by 584-585 presents per 10.0 s in every battle window.
- **The budget is halved.** RTSS holds the second present for 8.556 ms after the first, and the game only gets the loop back after it. For the next visible present to be on time, pump + render + update + our Present-hook work must fit in the *other* 8.556 ms. Under the game's own limiter the same work has 16.67 ms. **[inferred]** from the present order (5.1) and that RTSS waits before the call.
- **Measured headroom.** Busy time = frame - Present - game limiter, averaged per battle:

  | session (build) | RTSS | map | windows | fps | Present avg | limiter avg | busy avg | p50 / p95 / p99 frame | windows with a frame > 25 ms (> 40 ms) |
  |---|---|---|---|---|---|---|---|---|---|
  | 00:19 (12-20 23:57) | cap | 27 | 41 | 58.3 | 9.42 | 0.23 | 7.49 | 16.99 / 18.58 / 19.81 | 4 (0) |
  | 00:19 | cap | 25 | 64 | 58.3 | 10.33 | 0.19 | 6.62 | 17.02 / 18.12 / 18.95 | 2 (0) |
  | 02:33 (12-21 01:43) | cap | 27 | 47 | 58.4 | 8.63 | 0.60 | 7.89 | 16.88 / 18.64 / 20.27 | 14 (1) |
  | 02:33 | cap | 28 | 45 | 58.2 | 9.19 | 0.54 | 7.47 | 16.90 / 18.52 / 19.97 | 11 (2) |
  | 02:59 (01:43) | cap | 26 | 51 | 58.4 | 9.63 | 0.51 | 7.00 | 16.92 / 18.48 / 20.13 | 16 (2) |
  | 02:59 | cap | 27 | 37 | 58.5 | 9.00 | 0.58 | 7.52 | 16.88 / 18.49 / 19.80 | 12 (1) |
  | 02:59 | cap | 16 (PC) | 12 | 57.7 | 9.46 | 0.25 | 7.60 | 16.99 / 18.14 / 19.15 | 5 (2) |
  | **03:37 (12-21 03:00)** | **limit 0** | 27 | 43 | **59.9** | **0.67** | **8.4** | 7.6 | **16.68 / 16.92 / 17.10** | **2 (1)**: the 70 ms frame of the battle's first second and one of 25.8 ms |

  Under the cap the average busy time is 6.6-7.9 ms against the 8.556 ms budget: about **1 ms of headroom on average**. With a p50-to-p95 spread of 1.5 ms, a sizeable share of frames is over the budget; the new log counts them (9.2).
- **Measured with the cap removed (session 03:37, same map 27, same officer).** The busy time is unchanged (7.56 ms), but it now sits inside a 16.67 ms frame: the game limiter waits 8.46 ms per frame, Present returns in 0.67 ms, and the frame time is 16.68 ms at p50, 16.92 at p95, 17.10 at p99. Worst frame per 10 s window, over the 42 mid-battle windows: under 18 ms in 30, 18-20 ms in 7, and 20.8, 21.7, 23.5, 24.5 and 25.8 ms in the other five. The 28-35 ms frames of the capped sessions (one window in three) are gone. The user's impression of this state is nevertheless "even worse": see 9.7.
- **Why the cap also produced the 28-35 ms frames is not established.** Their time was in `rest`, not in Present. With the cap the main thread sleeps about 9 ms of every frame inside RTSS instead of polling in the game limiter; a thread that sleeps, pinned to processor 0 (9.4), is one that can be made to wait when it wakes. **[unverified]**
- **What the display gets.** A frame busy for b > 8.556 ms flips b - 8.556 ms late. RTSS keeps a fixed schedule: the frame count per window stays exactly 58.44/s, the average Present time is 17.11 ms minus the busy time in every capped row above, and the worst mid-battle frames show Present at 2.5-7.9 ms (less than one RTSS interval, so the second present was not spaced from a late first one). So the next frame is back on the grid: the intervals come in long/short pairs (17.11 + d, 17.11 - d; for d = 1.4 ms that is 18.5 / 15.7 ms). **[inferred]**; it also explains the logged p50 of 16.9 ms under a mean of 17.11. G-Sync shows each flip when it comes, so the pairs are visible as uneven motion, on top of the 2.6 % slow-down. With the game's own limiter the flips follow the limiter's 16.67 ms and the same frames have 9 ms to spare.
- **The logged frame time is not the flip time.** `pacing:` frames run from Present-hook entry to entry. Under the cap that mostly measures how the busy time changes from frame to frame; the flip happens inside `Present`, after RTSS's wait. The new `Present returned every ...` percentiles (9.2) are the closest the core DLL gets to the flip cadence.
- **PC against PS2 maps: no difference shows in these logs.** Seven of the eight battles are PS2 maps. The one PC battle (map 16, 2 minutes, capped) is no better: busy 7.60 ms, 5 of 12 windows with a frame over 25 ms. The prop counts do not favour the PC map either (9.3). The test in 9.8 gives the clean comparison.
- **The same map got worse between two builds [unverified].** Map 27, same officer: 4 of 41 windows with a frame over 25 ms on the 23:57 build, 14 of 47 and 12 of 37 on the 01:43 build; limiter time 0.23 -> 0.6 ms (more catch-up after long frames). The settings logged at start are identical. Between the builds: the overhaul menu rework and the item / camp diagnostic. Different scenarios were played, so this is a lead, not a finding. The `overhaul hook` cost (9.2) settles it.

**Can the overhaul avoid the double count without touching RTSS? Not from the Present hook it had; yes by not making the second present at all (9.7, `hdr_single_present`, untested).**
- Both presents happen below our Present hook: ours calls ReShade's wrapper, the add-on presents its D3D11 swap chain in ReShade's present event, then the real d3d9 `Present` runs. RTSS hooks both real calls. Our hook can only skip both or neither.
- The game limiter cannot pace around it: two presents per frame at 60 fps are 120 presents/s, over the 116.88 limit whatever their spacing. Any spacing that satisfies RTSS is 17.11 ms per frame.
- Calling around RTSS's hooks, or editing its profile through its own API, would be changing RTSS behind the user's back. Not done.
- Until 9.7 is proven, the fix stays user-side, and the overhaul says so where it is seen:
  - **Display page of the overhaul menu:** a notice while RTSS holds the game under 60 ("RivaTuner is holding the game at 58.4 fps", with the fix: in RivaTuner add `DW6_WIN.exe` and set its Framerate limit to 0).
  - **A toast once per session**, about 12 s after start, pointing at that page.
  - Both use `pacing::RtssHoldsGameBelow60`. The RTSS check now runs whatever `frame_stats` says. It reads the two profile files and writes nothing. The profile is read once per session, so after the fix the notice is gone from the next start. Until the fix, the toast comes back once at every start.
  - On the test machine the profile now exists (`frame limit 0.00 fps from the game's own profile` in the 03:37 log), so neither shows there. Untested in game.

### 9.2 What the frame-time log now measures

`[Debug] frame_stats` as before (0 off, 1 block every 10 s, 2 + a line per hitch). The hitch threshold for level 2 is now the screen's median + 2.5 ms (was 2.5x the median), so in battle every frame over about 19.2 ms gets a line; at most 20 lines per window.

**New timed calls** (render thread: per frame; other threads: window totals):

| cost | where | hook |
|---|---|---|
| `overhaul hook` | our own work in the Present hook before the real Present: post_aa, texture upload drain, prompts, menu | scope in `Hook_Present` |
| `file read` | the game's `ReadFile` not served by a loose file (LINKDATA, saves). Only with loose files installed: without any, `loose_files.cpp` leaves kernel32 alone | `loose_files.cpp` IAT hook |
| `file open/seek` | the game's `CreateFileA` and `SetFilePointer` | same; `SetFilePointer` is a new IAT hook, timed only |
| `tex hash` | texture replacement: the CRC of a texture the game just filled, on the filling thread | `texture_replace.cpp` `Hash` |
| `d3d create` | `CreateTexture`, `CreateVertexBuffer`, `CreateIndexBuffer`, `CreateVertexShader`, `CreatePixelShader` | the slots debug_capture / post_aa already own, plus three new vtable detours |
| `d3d lock` | `IDirect3DVertexBuffer9::Lock` and `IndexBuffer9::Lock` (a lock of a buffer the GPU still uses stalls) | every distinct `Lock` implementation seen at a buffer creation is detoured (up to 6) and logged once: `d3d9: vertex buffer Lock implementation 0 at ... timed as d3d lock` |
| `sleep` | the game's `Sleep` on the main thread outside the limiter: the three pose-job joins per tick poll with `Sleep(0)` (7.3) | exe IAT |
| `wait` | the game's `WaitForSingleObject` on the main thread | exe IAT |
| `fps_limit wait` | the overhaul's own limit, when set | scope in `Hook_Present` |

- **Times are now exclusive.** A scope inside another (a `LOG()` inside a texture read, a `Sleep` inside the limiter) is taken out of the outer one, so the costs of a frame never sum to more than the frame and `rest` cannot go negative. `Sleep` and waits are only timed outside every other scope.
- **`d3d create` and `d3d lock` are the game's calls only.** The detours also see the overhaul's and the add-on's own calls (post_aa targets, replacement textures, the menu's buffers, anything inside Present). Those run inside another timed call and stay in that cost (`pacing::GameScope`).
- **All hooks are timing only.** With `frame_stats=0` the kernel32 `Sleep` / `WaitForSingleObject` / `SetFilePointer` hooks and the buffer hooks are not installed.
- **Not timed: the heap.** `HeapAlloc` runs thousands of times a frame; two QPC reads per call would cost more than they explain. A frame that is all `rest` with full `on CPU` time is game code computing (or allocating).

**Main-loop phases.** From marks at hooks that already existed (no new game-code detour): Present-hook entry, after Present, the pad poll (`DecideTick`), the update hook, the limiter.

| phase | from -> to | holds |
|---|---|---|
| `present` | Present-hook entry -> after Present and fps_limit | overhaul hook + Present |
| `pump` | -> pad poll | Win32 message pump |
| `render` | -> update entry | pad poll, state checks, **render** (`vtable+0x14`), state transition |
| `update` | -> limiter entry | **update** (`vtable+0x10`): the sim ticks, view prep, HUD update |
| `limiter` | -> next Present-hook entry | the game limiter |

A frame of another loop (loading, movies, menus outside the battle scene) has no phases.

**Per frame also:**
- **CPU time per phase**: `QueryThreadCycleTime` of the main thread at every phase mark, converted with the TSC rate measured since start. `update 17.00 (5.1)` is an update that took 17 ms of which the thread ran 5.1: it was blocked or not scheduled for 12 ms (see 9.4). `update 17.00 (16.8)` was computing. Waits that spin (the game limiter's `Sleep(0)` polling) count as CPU; RTSS's wait inside Present may or may not.
- `draws` and `triangles`: draw calls and primitives (post_aa's three Draw hooks: `DrawPrimitive`, `DrawIndexedPrimitive`, `DrawPrimitiveUP`). `DrawIndexedPrimitiveUP` is not counted, and an instanced draw counts once.

**The block now:**
```
pacing:   battle: 585 frames, ms p50 16.91 p95 18.34 p99 19.68 max 31.20, ...; per frame Present 9.63 ms, game limiter 0.41 ms
pacing:   battle work: busy ms p50 7.10 p95 8.90 p99 10.40 max 22.10 (frame minus Present and limiter waits), 61 of 585
          frames over the 8.56 ms budget; update p50 3.10 p99 5.20 max 17.00; render p50 3.80 p99 5.00 max 6.10;
          Present returned every p50 17.11 p99 18.60 max 30.90 ms
pacing:   battle load: main thread on CPU 9.10 ms per frame (update 3.00, render 3.90, present 0.60, limiter 1.50);
          draw calls 2100 per frame (most 2600), 1.85 M triangles per frame; per frame overhaul hook 0.20 ms, d3d lock
          0.30 ms, sleep 0.60 ms
pacing:   worst frame 31.20 ms (battle, 2.2 s before this line, 1 loops, 1 ticks): phases, ms (of which on CPU):
          present 9.90 (0.6), pump 0.10 (0.1), render 4.20 (4.1), update 17.00 (5.1), limiter 0.00 (0.0); 2150 draws,
          1.90 M triangles; timed: Present 9.47, game limiter 0.01, overhaul hook 0.30, sleep 12.40 (310); rest 9.02
          (game code, not timed)
```
(illustrative numbers; the shape under the cap). Once per session, at the first window with main-loop frames: `pacing: game limiter waits with Sleep(0) polling (...); main thread affinity mask 0x1 of 0xffff, priority 0`.

**How to read a hitch:**
- The **budget** is 8.56 ms while the RTSS cap counts two presents, else 16.67 ms. `N of M frames over the budget` is the number of frames whose image was late for that reason alone. This is the PC-against-PS2 number.
- The **phase** says where the time went: `update` (simulation, spawns, loads started by game logic), `render` (draw submission, locks, texture work), `present` (driver, add-on, RTSS).
- The **timed** list names the call if it was one of ours or an OS / D3D call: `file read` or `wait` = a synchronous load; `d3d create` / `tex hash` / `tex upload` = model or texture creation at a spawn; `d3d lock` = a buffer stall; `sleep` = the main thread waiting for the pose workers.
- **A phase with far less CPU time than wall time** and nothing timed in it: the thread lost the processor (9.4).
- A large `Present` alone (the 471 ms frame at 03:00:39, Present 460 ms) is below the core DLL: driver, add-on or RTSS. Not attributable from here; `ReShade.log` and an RTSS-off run are the next steps if it repeats.

### 9.3 Per-frame costs of the overhaul itself (static)

| item | finding | verdict |
|---|---|---|
| overhaul menu `OnPresent` | Created, captured and applied a full `D3DSBT_ALL` state block, set the render target and opened a scene **every frame**, with the menu closed and no toast (since the own-menu build of 12-20) | **fixed**: the frame's draw data is built first, and with nothing to draw the hook returns before the state block |
| `LOG()` | `fputs` + `fflush` per line under a mutex. Logs of 12-21: 6-17 lines per 10 s window on the render thread, 0.3-1.0 ms per window in total (about 0.05 ms a line); never in a worst frame's breakdown above 0.5 ms | left synchronous: the per-line flush is what keeps a crash log; it is timed (`log`) |
| maps 24-28 camp hook (`FUN_005277D0`, every camp tick) | two guarded reads of the camp owner around the original; logs only on an owner change, 60 lines per battle at most | negligible |
| maps 24-28 item hook (`FUN_004FFA40`, per item spawn) | one `LOG` per spawn, 120 lines per battle at most | negligible; not in any worst frame |
| maps 24-28 Act log, event action log | per event, capped (160 lines) | negligible |
| draw distance spawn watch (`Thunk_CharCull` -> `NoteUnit`) | runs for every unit in the list every frame on all maps: saves 8 XMM registers, `GetTickCount`, a 16-probe hash lookup. A few hundred units x roughly 50 ns | about 0.02-0.05 ms a frame; left (it feeds the `draw distance:` lines); remove with those diagnostics |
| prompts `OnPresent` | up to 247 `GetAsyncKeyState` per frame | now inside `overhaul hook`; change only if that shows |
| Ultra props (`draw_distance` 3: all quadtree cells, cull at 90,000) | every prop of the stage is submitted every frame; the cost follows the stage's object count | see the table below; the `draws` / `triangles` numbers compare the maps exactly (9.8) |

Prop load per map, from the `draw distance: peaks` lines of the same logs (peak visible prop slots per 10 s window, of 1216; median of the windows / highest):

| map | windows | slots | opaque | shadow casters | trees |
|---|---|---|---|---|---|
| 16 (PC) | 13 | 415 / 1080 | 358 / 960 | 34 / 159 | 44 / 108 |
| 26 Tong Gate | 53 | 250 / 428 | 229 / 427 | 0 / 0 | 30 / 151 |
| 27 Ru Xu Kou | 111 (3 battles) | 379-388 / 862 | 305-358 / 806 | 71-75 / 115 | 21-43 / 108 |
| 28 Jie Ting | 47 | 347 / 472 | 294 / 392 | 72 / 128 | 37 / 249 |

The PS2 maps submit no more props than the one PC map on record, and Tong Gate clearly fewer. Nothing here says the PS2 maps are heavier to draw.

### 9.4 The game limiter's wait and the processor-0 pin

- **The wait [proven].** `FUN_00612290` computes the target once and loops `Sleep(n); now = clock()` until it is reached. n is 0 unless `[[0x75C3E8]+0x18]` is nonzero; then n = 1 when the processor count `[0x74CC88]` is under 2, else the remaining time in whole seconds (0 in practice). So on a multi-core PC the limiter polls with `Sleep(0)`: precise to well under a millisecond, at the price of a busy main thread. It needs no replacement. The next wait starts from the time this one ended, so the rate is 60.0 minus the overshoot. The late branch (elapsed >= 1/60 s, always the case under the RTSS cap) calls `Sleep(FUN_00402be0() != 0)`, i.e. `Sleep(1)` when that same flag is set. The session's first battle window logs which mode is live.
- **The pin [proven].** Every limiter call runs `SetThreadAffinityMask(GetCurrentThread(), 1)` (0x61229B-0x6122A4; the exe's only caller of that import). The main thread can only ever run on processor 0.
- **Why it can hitch [inferred].** Processor 0 also takes most interrupt work and whatever other programs Windows puts there. The main thread gives the processor up constantly: `Sleep(0)` in the three worker joins of every tick (7.3), in the limiter, and every wait inside Present. If another thread of equal priority takes processor 0 at that moment, the main thread cannot move to an idle core. It waits for that thread's time slice, 10-16 ms. The logged hitches are of that size: frames of 28-35 ms are a 17 ms frame plus 11-18 ms, almost all in `rest`. Real work (a spawn, a load) gives the same picture, which is why the log now has CPU time per phase (9.2): a lost time slice shows as a long phase with little CPU time.
- **`[Display] unpin_main_thread`** (ini only, default 0). 1 makes that one `SetThreadAffinityMask(current thread, 1)` call do nothing (exe IAT hook; it returns the process mask as "previous mask", which the game ignores), so Windows places the main thread. The pin dates from 2008 dual-cores with unsynchronised timers; the game's clock is `QueryPerformanceCounter`, which is consistent across cores on any current Windows. Untested, hence off by default; 9.8 has the A/B. Logged at start: `framerate: unpin_main_thread=N`.

### 9.5 Spike sources: what the logs show, what is still open

- **Under the cap** (seven battles): worst frame per 10 s window typically 20-22 ms; a 28-35 ms frame in about one window in three; 44-108 ms a few times per battle; 254 and 327 ms once each, in the first 35 s of the PC map 16 battle (the 327 ms one at an `event action` line). In all of them Present and the limiter are normal and the time is in `rest`. One 471 ms frame was all Present (9.2).
- **With the cap off** (map 27, 42 mid-battle windows): five frames over 20 ms, the longest 25.8 ms. Two shapes:
  - **`rest` 17-24 ms, limiter 0** (25.83: Present 2.02, limiter 0.01, rest 23.80; also 23.5, 21.7, 19.3, 18.0): the update or render ran long. Cause not identified; the new log names phase, CPU time and call.
  - **The limiter overshot** (19.73: limiter 11.69 with rest 7.51, so about 3 ms past its target; 20.84: limiter 11.15, rest 9.17; 18.17: limiter 10.68, rest 6.70): the `Sleep(0)` poll gave processor 0 away and got it back late (9.4). `limiter_spin` and `unpin_main_thread` are for this.
- Lines logged within 0.6 s of the capped worst frames: leader / squad spawns (`draw distance: leader spawns`), item spawns, `event action`, camp captures. Many have nothing nearby. The 14 `general bind` lines of the Tong Gate battle all report model, texture and motion set as already loaded, and only the first is within 0.6 s of a worst frame. So these logs show no model load at an officer's arrival.
- Nothing was preloaded or patched in the game on a guess. Candidates for the long `rest` frames, each with its signature in the new log:
  1. a lost time slice on processor 0 (9.4): a phase with little CPU time, nothing timed;
  2. synchronous loading in the update: `file read` / `wait` / `d3d create` / `tex hash` in an `update`-heavy frame;
  3. spawn bursts (unit creation, the ring spawner at Ultra): `update`-heavy, full CPU time, nothing timed;
  4. a buffer stall: `d3d lock` in a `render`-heavy frame.
- If 2 shows at spawns, the fix is a preload at battle load; if 1, `unpin_main_thread`; if 3, the spawner's per-frame burst needs a cap (draw_distance.md s2.6-2.7).

### 9.6 `[Display] limiter_spin` (ini only, default 0)

- 1 turns the main-loop limiter's `Sleep(0)` polls into a `pause` instruction (exe IAT hook on `Sleep`, only between the limiter's entry and exit on the main thread). The limiter then never offers its processor to another thread, so it ends on its target. CPU use is the same as stock: the `Sleep(0)` poll already keeps the thread busy.
- Evidence it is needed: the three overshoots of 1.5-4 ms in 9.5, in seven minutes. Untested in game. While the thread is still pinned, the other thread is only postponed to the end of the time slice, so try `unpin_main_thread` first and this on top.
- Logged at start: `framerate: limiter_spin=N`.

### 9.7 After the game loop: what the display gets with the HDR add-on, and one present per frame

The user's report on the 03:37 session: RTSS limit 0, the loop at an even 16.68 ms, and it "feels even worse somehow, yet the fps still reports 120". So the unevenness is not in the game loop any more.

**What happens per game frame [proven from the RenoDX source `utils/device_proxy.hpp` and ReShade's `d3d9_impl_command_queue.cpp`; not observed at runtime]:**
1. ReShade's D3D9 `Present` wrapper raises the present event. The device proxy copies the frame to a shared texture, flushes the D3D9 queue (ReShade: an event query with `D3DGETDATA_FLUSH`), draws it with the D3D11 device and calls `proxy_swap_chain->Present(0, DXGI_PRESENT_ALLOW_TEARING)`.
   - That swap chain is `DXGI_SWAP_EFFECT_FLIP_DISCARD`, 2 buffers, created with `CreateSwapChainForHwnd` **on the game's own window** (`swapchain->get_hwnd()` of the D3D9 swap chain; the override variable is never set).
   - Sync interval 0 with the tearing flag: the flip is not tied to the refresh.
2. ReShade then calls the real `IDirect3DDevice9::Present`: windowed, copy model (`swap=1`), `D3DPRESENT_INTERVAL_IMMEDIATE`, **on the same window**, about 0.6 ms later (Present takes 0.67 ms in all).
   - Its image is never meant to be seen. It is the second present RTSS counts ("120 fps").

**What that does on screen is not known from here [unverified].**
- If G-Sync is driving the D3D11 flips, one flip every 16.68 ms is as smooth as this game can be. The user's impression says it is not.
- A window that has a flip-model swap chain is not supposed to be presented to with the copy model as well (Microsoft's flip-model guidance). The copy present still goes to the window's redirection surface every frame. That may make the compositor keep composing the window, which takes the swap chain out of independent flip; borderless G-Sync needs independent flip.
- Without G-Sync, tearing flips at 60.00 fps on a 120 Hz scan-out are worse than at 58.44: the tear line stands almost still on screen instead of rolling through, and if the compositor is in the path, frames near the refresh boundary alternate between one and three refreshes for seconds at a time. That fits "worse than before, at a perfect 60".
- Fastest check, no build needed: the NVIDIA Control Panel's G-SYNC indicator (Display menu), or the monitor's own refresh-rate readout, in battle. About 60 Hz on the readout means G-Sync is working; a steady 120 means it is not.

**`[Display] hdr_single_present` (ini only, default 1 since 1.0): one present per frame.**
- Default history: 0 while untested; 1 from 1.0, after the author's 120 Hz HDR play (Jie Ting, Tong Gate, Ru Xu Kou) ran with it on and nothing went black. The fresh-install test without it showed about 220 fps in the overlay for a game capped at 116: the overlay counted both presents of each frame.
- The add-on reports every ReShade present event to the core through a new export, `DW6OV_OnAddonPresent(api, native_device)`: api 9 for the game's D3D9 swap chain (with the real device under ReShade's wrapper), api 11 for the D3D11 swap chain.
- With the setting on, the core detours the **real** device's `Present` (below ReShade; our usual hook is above it). When the D3D11 swap chain has presented since the last call, it returns without presenting: `D3D_OK`, or `D3DERR_DEVICELOST` when `TestCooperativeLevel` says so. The D3D9 queue was already flushed by the proxy before the D3D11 present; the hook flushes once more (event query) for whatever ReShade queued after it.
- When the D3D11 swap chain did not present (start-up, proxy being rebuilt, HDR add-on off), the D3D9 present runs as before. Log: `d3d9: single present: the host D3D9 Present is skipped ...`, and `... D3D9 presents again` if it stops.
- Effects: the window gets only flip-model presents; RTSS sees one present per frame (60 on its counter, and a global limit of 117 no longer halves the game). The RTSS notice and the budget in the log follow (`gfx::PresentsPerFrame`). Nothing of RTSS is touched: the call it would have counted is simply not made.
- **Needs the add-on rebuilt** (`src/hdr/addon.cpp` and `include/dw6ov_api.h` changed). With an older add-on the core never gets the events and nothing changes. Both sides have since run in the game (see the default history above).
- Risks: a D3D9 device that never presents is unusual but supported (it is how D3D9 surfaces are shared with other APIs). The driver gets no frame boundary from it, so watch the process memory over a long run (32-bit). The V-Sync setting does nothing in this mode (it only ever applied to the skipped present). If the picture freezes or goes black, set it back to 0.
- RTSS may keep showing 120 if its hook on the D3D9 Present sits above ours; the log line is the proof that the present is skipped.

**Latency, for the record.** The loop presents the image rendered before the last update and the limiter's wait, so it is about 12 ms old at the flip (update 3-4 ms + wait 8.5 ms). Waiting after Present instead would cut that, but the flip would then follow the frame's work time instead of the limiter's clock: less even. Left as it is.

### 9.8 Test plan

The new timers and settings have not run in the game. If anything misbehaves, `[Debug] frame_stats=0` removes every new timing hook, and the three `[Display]` keys below default to 0.

1. **No new build needed: is G-Sync active?** Turn on the G-SYNC indicator (NVIDIA Control Panel > Display) or open the monitor's refresh-rate readout, start a battle with HDR as now. Note what it shows.
2. **No new build needed: HDR add-on off, one run.** Rename `renodx-dynastywarriors6.addon32` to `.off`, set Window mode to Exclusive fullscreen in the overhaul menu, restart, play two minutes. This is the plain D3D9 path with one present: a known-good reference (it changes HDR to SDR and borderless to exclusive at once, so it does not isolate the cause; step 3 does). Rename the file back afterwards.
3. **New build (core and add-on):** in `dw6overhaul.ini` set `[Debug] frame_stats=2` and `[Display] hdr_single_present=1`. Play Hu Lao Gate (PC map) and Tong Gate (PS2 map), 3 minutes each, same officer.
   - RTSS should now show 60. Is it smoother? What does the G-Sync indicator show now?
   - If the screen is black or frozen: `hdr_single_present=0`.
4. **Then** `[Display] unpin_main_thread=1`, Tong Gate again; and after that `[Display] limiter_spin=1` on top of it. Compare the number of `pacing: hitch` lines per minute (frames over about 19 ms) and whether they still show a phase with much less CPU time than wall time, or a limiter wait past its target.
   - Unpin first: it removes the cause (another thread holding processor 0). Spinning while still pinned only postpones that thread to the end of the time slice.
5. Send `dw6overhaul.log` of each run (it rotates: `.1` is the previous run) with the answers to 1-3.
   - Report what the G-Sync indicator or the monitor readout shows as it is, in each step; two presents half a millisecond apart may read as 120 with G-Sync working.
   - **In the log, per map:** the `battle work:` line (busy p50 / p95 / p99, frames over budget, update and render percentiles, `Present returned every`), the `battle load:` line (CPU ms, draw calls, triangles, overhaul hook), the `pacing: hitch` lines.
   - **At the start:** `d3d9: hdr_single_present=1`, `d3d9: single present: ...`, `d3d9: ... buffer Lock implementation N ...`, `framerate: limiter_spin=N`, `framerate: unpin_main_thread=N`, and at the first battle `pacing: game limiter waits with ...`.

## 10. Jie Ting "jerky at a reported 60": the GPU and display side (2026-12-21)

User report on the 04:29-05:04 session (single present on, RTSS limit 0, G-Sync 120 Hz, HDR add-on): Tong Gate, Hu Lao Gate and Ru Xu Kou feel fine, Jie Ting (PC map 28) is "jerky ... even though fps reported 60 it was still really bad in comparison to other maps". Static work on that log and on the RenoDX / ReShade sources. No game run by me. Everything new here is **untested in the game**.

**Result in three lines:**
- The game loop on Jie Ting is as even as on the other three maps (10.1). The cause is not in anything the frame-time log measured.
- The HDR add-on hands each frame from the D3D9 device to its D3D11 device **without waiting for the GPU** (10.2). A frame whose D3D9 work is not finished when the D3D11 copy runs is shown as the previous frame again: a repeated image at a perfect 60 flips per second, invisible to every CPU-side number. Whether that happens, and more on Jie Ting, is not known: the new log lines count the precondition (10.3), and `[Display] hdr_sync_handoff=1` removes it (10.4).
- If the GPU and display lines come back the same on both maps, the camera line (10.3) says whether the picture itself moves unevenly on this map (terrain, camera collision).

### 10.1 The CPU side is the same on all four maps **[proven from the log]**

Medians over the 10 s battle windows of the session (600 frames each), `frame_stats=2`:

| map | windows | frame p50 / p99 ms | busy p50 / p99 ms | update p50 | render p50 (on CPU) | d3d lock per frame | draws | M triangles | Present | `Present returned every` p99 | battle hitch lines |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 26 Tong Gate | 33 | 16.68 / 16.99 | 6.55 / 8.54 | 1.21 | 4.95 (1.50) | 3.77 | 892 | 0.41 | 0.43 | 17.11 | 4 |
| 1 Hu Lao Gate (PC) | 50 | 16.68 / 17.02 | 7.04 / 9.45 | 1.71 | 4.94 (1.90) | 3.56 | 1196 | 0.60 | 0.43 | 17.16 | 11 |
| 27 Ru Xu Kou | 49 | 16.68 / 17.04 | 7.73 / 9.82 | 1.72 | 5.67 (2.08) | 4.20 | 1346 | 0.81 | 0.43 | 17.16 | 4 |
| **28 Jie Ting** | 42 | 16.68 / 17.04 | 7.31 / 9.38 | 1.65 | 5.33 (1.94) | 3.81 | 1179 | 0.72 | 0.43 | 17.16 | 7 |

- Jie Ting is in the middle of every column. 0 catch-up loops on all four. Its seven hitch lines in seven minutes: two long frames at 05:00:01-03 (245 ms, all `sleep`, no main-loop iteration; 311 ms, 306 ms of it in the message pump with 59 `d3d create`; what ran there is **[unverified]**, most likely an event scene), one 19.4 ms frame after them, one at 04:58, and three in the last 30 s.
- **Draw load:** fewer draw calls and triangles than Ru Xu Kou. The set-piece meshes added on 12-21 (boulders) do not show as extra geometry.
- **`d3d lock`: 3.6-4.2 ms per frame on every map**, about 70 locks of 50 microseconds, wall time and not CPU time (render p50 5 ms with 2 ms on CPU). These are the game's buffer locks waiting on the driver. They are the same on Jie Ting, so the GPU was not further behind *during the render phase* there. That says nothing about the end of the frame (10.2). The locks themselves are a possible later saving (3-4 ms of the 7 ms busy time), not a Jie Ting matter.
- Frames with `render 16 ms (2 ms on CPU)` and little lock time occur on all four maps (1-6 windows each): not followed up here.

### 10.2 The D3D9 -> D3D11 handoff is not synchronised **[proven from source; effect on screen unverified]**

Per game frame, inside `IDirect3DDevice9::Present` (ReShade's wrapper raises the present event; `external/renodx/src/utils/device_proxy.hpp`, `OnPresent`):
1. D3D9 device: `StretchRect` of the frame (the back buffer's clone) into a texture shared with the D3D11 device, then `flush_immediate_command_list()`. In ReShade's D3D9 backend that is an event query with one `GetData(D3DGETDATA_FLUSH)`: the commands are **submitted, not waited for**.
   - The wait exists (`queue->wait_idle()`), behind `device_proxy_wait_idle_source`, which is `false`. The source comments say it: "Should DXGIKeyedMutex acquire", "for the DX9 fallback we rely on a CPU-side handoff".
2. `proxy_swap_chain->Present(0, ALLOW_TEARING)`. ReShade raises the present event of the D3D11 swap chain first: `OnPresentForProxyDevice` copies the shared texture to a D3D11 texture (`copy_resource`), flushes, draws it to the back buffer. Then the flip.

- The two devices are two GPU contexts. The order of their work on the GPU is not the order of the calls: Windows schedules contexts independently (with hardware-accelerated GPU scheduling, the GPU does). **[inferred]** from how WDDM schedules; not measured here.
- What is still queued on the D3D9 side at step 1: everything the runtime had batched and not yet submitted (the tail of the scene: the full-screen passes come last: the game's final composite, post_aa's SMAA passes at 3840x2160 right after it, the HUD), the overhaul's work in the Present hook (texture uploads, the menu), ReShade's, and the `StretchRect`.
- If the D3D11 copy executes before the D3D9 `StretchRect`: the shared texture still holds the **previous** frame, complete. The flip shows frame N-1 a second time; frame N is never shown or shows one flip late. At 60 flips per second that is a 33 ms step followed by nothing or by a jump: "jerky at 60".
- Why it would depend on the map: the more D3D9 work is pending at the handoff, the more chances the scheduler has to run the short D3D11 buffer first. Pending work is GPU cost per frame, not draw calls: fill, overdraw, large targets. The CPU numbers of 10.1 cannot see it.
- Why it may never happen: if the scheduler runs the two contexts in submission order, the copy always comes after. Then this section is a correctness note and the cause is elsewhere (10.5).
- **Handler order [proven from source]:** ReShade calls an event's handlers in registration order (`addon_manager.cpp`: `addon_event_list` is a vector, `push_back`; `addon_manager.hpp`: index loop). `addon.cpp` registers its present handler in `DLL_PROCESS_ATTACH` before it calls `renodx::mods::swapchain::Use`; that calls `utils::device_proxy::Use` (`swapchain_v2.hpp`), whose `shared.RegisterEvent<present>` registers with ReShade synchronously (`cross_addon.hpp`, `SyncReshadeEvents` -> `reshade::register_event`). It holds while this is the only RenoDX add-on in the process (a second one could own the shared proxy handler and have registered earlier). So for both events the add-on's handler, and through it the core's `DW6OV_OnAddonPresent`, runs **before** the proxy's work: at code 11 the D3D9 frame has been submitted and the D3D11 copy has not been recorded yet. That is the place for a wait.

### 10.3 New log lines (`[Debug] frame_stats` >= 1)

All D3D9 queries are created on the game's device, issued once per frame and read without a flush. Released at `Reset`, recreated at the next Present. One line at creation:
`d3d9: gpu timing: EVENT queries ok; TIMESTAMP queries ok (CreateQuery 00000000, frequency query 00000000, N ticks/s); read back 4 frames later`.
If the driver has no timestamp queries, the `gpu:` line says so and the handoff line still works.

Per 10 s window, after the `worst frame` line:

```
pacing:   gpu: frame end reached every p50 16.68 p95 16.90 p99 17.60 max 21.30 ms (GPU clock, 600 frames); that is
          p50 0.42 p95 1.10 p99 2.60 max 6.10 ms after the CPU issued it (over the session's fastest frame; this
          window's fastest 0.05); overhaul hook on the GPU p50 0.20 p99 0.40 max 1.90 ms; 0 frames not read back
pacing:   gpu handoff: the D3D9 frame was not finished at the D3D11 copy in 212 of 600 frames, and still not after
          Present returned in 3 of 600; no wait (hdr_sync_handoff=0)
pacing:   display (DXGI statistics, HDR swap chain): 600 reads, 0 failed; presents counted +600, refreshes +600
          (60.0/s by SyncQPCTime); refreshes per counted present: 0 x0, 1 x600, 2 x0, 3+ x0; reads with no new
          present 0, with several 0; refresh time of a new present moved by p50 16.67 p95 16.80 p99 17.20 max
          19.00 ms (599 samples)
pacing:   battle motion (camera 0, map units per tick): moving in 540 of 600 one-tick frames; eye step p50 9.80 p99
          14.20, its change from the step before p50 0.30 p95 1.10 p99 2.40 max 9.00 (vertical p50 0.05 p95 0.40
          p99 1.20 max 4.00); target step ..., change ... (vertical ...); 0 stalled ticks, 1 cuts
```
(illustrative numbers.)

| line | measured | how | reading |
|---|---|---|---|
| `gpu: frame end reached every` | when the GPU reached the end of each D3D9 frame, as intervals | `D3DQUERYTYPE_TIMESTAMP` issued just before `Present`; GPU clock | the GPU-side cadence. Even CPU cadence (10.1) with a p99 / max well over 17 ms here = frames finish late on the GPU |
| `... after the CPU issued it` | GPU timestamp minus the QPC time of the `Issue`, minus the smallest such difference of the session | the two clocks have an unknown offset; the session's fastest frame is taken as zero | how far the GPU is behind at the end of a frame. `this window's fastest` well above 0 = behind in every frame of the window (or the clocks drift: then it also grows in menus) |
| `overhaul hook on the GPU` | GPU clock time from Present-hook entry to just before `Present` | second timestamp query | texture uploads, prompts, the menu (post_aa runs earlier, after the game's composite). With an idle GPU it reads the CPU time between the two marks (0.2 ms); much more = the GPU was still on the scene when the hook's marks were issued, or the hook's own draws are heavy |
| `gpu handoff: not finished at the D3D11 copy` | an `EVENT` query issued just before `Present`, polled at the add-on's D3D11 present event | `GetData` without flush, about 0.1 ms after the proxy's flush | the precondition of 10.2. A count near the frame count means the D3D11 copy always races the D3D9 frame; the poll comes so soon after the flush that a high count alone is normal |
| `... still not after Present returned` | the same query, polled when `Present` is back (0.4 ms later; the D3D11 flip has been issued) | | **the sharp number**: the flip was issued while the D3D9 frame was unfinished. Compare the maps |
| `waited p50 ...` | with `hdr_sync_handoff` >= 1: the wait itself | QPC | the absolute time the GPU still needed. Also the per-frame cost `gpu sync wait` |
| `display` | `IDXGISwapChain::GetFrameStatistics` of the add-on's swap chain, read at each D3D11 present event | needs the rebuilt add-on (it sends the swap chain with code 1011); one `d3d9: display statistics: ... -> hr` line at the first read | `refreshes/s`: about 60 = the display follows the game (G-Sync active); about 120 = fixed refresh, G-Sync is not driving this window. `refreshes per counted present`: all 1 (or all 2 at a fixed 120 Hz) is even; a mix of 1 and 3, or `0` entries, is uneven display. Statistics of tearing flips may be unreliable: read Jie Ting against the other map, not as absolutes |
| `battle motion` | camera 0's eye and look-at target (`[0x75C414] + 0x38`, +4 / +0x14; section 4), once per one-tick battle frame | step = distance moved in the tick; change = length of (this step - last step); vertical = the y part | the picture's own smoothness, whatever the display does. A map where the change is large against the step at p95 / p99 (or the vertical change: terrain steps, camera collision) moves unevenly at any frame rate. `stalled ticks`: the camera stood still for one tick between two moving ones. Steps over 300 units count as cuts |

Not built: GPU time per pass (shadow / scene / post). It needs marks inside the game's render function; worth doing only if the whole-frame numbers differ between the maps.

### 10.4 `[Display] hdr_sync_handoff` (ini only, default 1 since 2026-12-23)

Result 2026-12-23 (4K HDR, cap 116, G-Sync): with fast buffer uploads on, the CPU no longer waits for the GPU inside buffer locks, so the D3D9 frame was still unfinished after Present returned in 650-1,040 of ~1,160 frames per 10 s (0-8 with fast_buffer_locks=0). The author saw "60 fps camera judder at 120". With `hdr_sync_handoff=1`: 0 unfinished frames in every window, a wait of p50 0.54-0.83 / p99 1.5-2.0 ms per frame, and "looks good". Now the default. Without the HDR add-on the wait never runs (it hangs on the add-on's D3D11 present event).

- **1:** at the add-on's D3D11 present event (code 11 of `DW6OV_OnAddonPresent`, which the installed add-on already sends) the core issues an event query on the D3D9 device and polls it with `D3DGETDATA_FLUSH` until the GPU has finished everything up to it, the proxy's `StretchRect` included. Only then does the proxy's handler copy the shared texture. The frame shown is then always the frame just rendered. No add-on rebuild is needed for this part.
  - It is ReShade's own `wait_idle()` in the place RenoDX left it switched off, with a `pause` spin instead of `Sleep(0)` (the main thread is pinned to processor 0, 9.4) and a 100 ms bound. 30 timeouts in a row switch it off for the session (logged).
  - Cost: the wait is inside `Present`, after the limiter. The flip moves later by the GPU's remaining time, frame by frame. It is timed (`gpu sync wait`, and `waited p50 ...` in the handoff line) and taken out of `busy`. If it is long and uneven (p99 several ms over p50), the flips are uneven by that much: try 2.
- **2:** as 1, and the D3D9 queue is flushed (one event query, no wait) when the update ends, before the limiter's wait of about 8.6 ms. The GPU then works on the scene during that wait instead of after it; at the handoff only the Present-hook work and the `StretchRect` are left. Needs `frame_stats` >= 1: the call comes from the frame-time log's phase mark (`pacing::Mark(kPhLimiter)`).
- Logged at the first Present: `d3d9: hdr_sync_handoff=N (...)`.
- Without the HDR add-on the setting does nothing (no code 11).

### 10.5 The hypotheses

| | hypothesis | status |
|---|---|---|
| a | the GPU frame is late on Jie Ting and the non-blocking present shows it unevenly | open; **sharpened to 10.2** (a late D3D9 frame is not shown late, it is replaced by the previous one). `gpu:` and `gpu handoff:` lines decide |
| b | something on Jie Ting is expensive on the GPU | not in geometry (10.1). Fill cost is invisible to the counters; the `after the CPU issued it` percentiles and the `waited` times compare the maps. Per-pass marks only if those differ |
| c | the sim or animation is uneven | camera only: the `battle motion` line. Unit LOD / crowd switching is not counted (needs game-code hooks; next step if the camera line is clean and the display lines are too) |
| d | pace the D3D11 present to the refresh | **not built.** The proxy's `Present(0, ALLOW_TEARING)` is in the vendored RenoDX source; changing it means hooking the DXGI `Present` from the core. With G-Sync active and 60 fps inside the range, interval 0 with tearing and interval 1 show a frame at the same moment. It is the fix only if the `display` line reads about 120 refreshes/s (G-Sync not driving the window): then decide with that evidence |
| e | the picture itself steps on this map (terrain height under the player, camera collision; the user also found sand patches that stop the horse) | the `battle motion` line, vertical columns |

### 10.6 Test plan

Needs the new core DLL; the `display` line also needs the rebuilt add-on (`src/hdr/addon.cpp`, `include/dw6ov_api.h` changed). `[Debug] frame_stats=2` and `hdr_single_present=1` stay as they are.

1. **Run A, `hdr_sync_handoff=0` (or absent):** Jie Ting 3 minutes, then one other PS2 map (Ru Xu Kou) 3 minutes. Same officer, on horseback, riding most of the time. On each map also stand still for 10 s and turn the camera with the stick.
   - One question: on Jie Ting, is it jerky **while standing and only turning the camera**, or only **while travelling**?
2. **Run B, `[Display] hdr_sync_handoff=1`:** the same two maps, 3 minutes each. Is Jie Ting smoother? Is the other map unchanged?
3. Only if B is better but not as smooth as the other maps: **`hdr_sync_handoff=2`**, Jie Ting again.
4. Send `dw6overhaul.log` of each run (`.1` is the previous run). Lines that matter, per map: `gpu:`, `gpu handoff:`, `display`, `battle motion`; at the start `d3d9: gpu timing: ...`, `d3d9: hdr_sync_handoff=N`, `d3d9: display statistics: ...`.
   - If the picture freezes or the frame rate collapses with 1 or 2: set it back to 0 (the log then has `gpu sync wait` in the hitch lines and the timeout count).

Reading the log:
- The `gpu`, `gpu handoff` and `display` lines are per 10 s window, not per screen. Compare only windows whose `battle:` line has about 600 frames.
- The `after the CPU issued it` percentiles rest on the session's fastest frame, which is only right if the GPU clock and QPC do not drift apart. The drift-proof number is the percentile minus `this window's fastest`.

Reading the outcome:
- **B fixes it:** 10.2 was the cause. Make 1 (or 2) the default while the add-on is installed.
- **B changes nothing, `still not after Present returned` is near 0 on both maps, `display` is even on both:** the frames reach the screen evenly; the `battle motion` line and the standing / travelling answer decide between terrain or camera stepping (e) and unit animation (c).
- **`display` shows about 120 refreshes/s:** G-Sync is not active for this window on any map; that is hypothesis d and affects every map, so it would not explain Jie Ting alone but is worth fixing.

---

## 11. High refresh rate: `[Display] high_refresh` (2026-12-21)

One setting for 120 / 144 / 240 fps battles at normal game speed. It replaces the two experiments `frame_decouple` (5.1) and `frame_interp` (7.9a); those ini keys now do nothing. Everything here is static work plus a clean build. **Nothing has run in the game.** Off by default.

**How it works, in short.** In live battle the update (`vtable+0x10`) runs only when a 60 Hz tick is due; the rest of the main loop (Present, pump, render) runs at the display's rate. Before each battle render the camera, model node matrices, skin palettes and crowd palettes are written as a blend of the last two ticks, and put back after the render (section 7). The picture is one tick behind the simulation, so input delay grows by about one tick (16.7 ms).

### 11.1 Audit: what runs more often, and what it does

The split makes these run once per rendered frame instead of once per tick: the limiter / timer call (without its wait), Present, the message pump, `FUN_0040ac00`, the battle render `FUN_0040bc20`, `FUN_0040aca0`. Audited statically (delegated trace over the direct-call closure of `FUN_0040bc20`, 354 functions, plus 38 RTTI-resolved virtual targets; the named functions were read line by line).

| item | finding | handling |
|---|---|---|
| timer struct 0x755028-0x75505C | No reader of 0x755028 / 40 / 44 / 48 outside `FUN_00612290` in .text; 0x75504C is read only by `FUN_0040b9b0`; the derived 0x755054 / 58 / 59 are read only on the update side. **[proven]** (asm grep, 132 references mapped) | The update hook writes the owed tick count to 0x75504C before every update, so the accumulator the wait-less limiter keeps adding to never reaches a tick. It is zeroed whenever the mode switches. |
| `FUN_0058f3f0` (first call of the effect draw `FUN_0058f230`) | A 30-call screen-effect ramp: `[[0x75C59C]+0x54]` counts render calls 0..29 (up, hold, down), started from the update by `FUN_0057b5a0`. At 2x render it would last 0.25 s instead of 0.5 s. **[proven]** | The counter's value before and after the first render that follows an update is kept; a render with no update in between starts from the same value and is set to the same end value, so the ramp keeps its 30 ticks whatever the render rate (`ScreenRamp`; log: `screen-ramp rewinds`). |
| `FUN_0067f2d0` (`CPostEffectFeedBackBlur`) | Feedback blur ping-pong: one feedback step per render. While that blur is on (its timers are update-side), the trail fades about twice as fast in time at 120 fps. **[proven]** mechanism, **[inferred]** look | **Not handled.** Known difference; test list item 8. |
| `FUN_0040ac00` | Latches the previous game-flag word every loop; its only readers found are the HUD hide bits. A HUD hide / show can switch one rendered frame early. **[inferred]** | None needed. |
| HUD (`FUN_0054c760`, `FUN_0054c7e0`, `FUN_00403c60`) | Append to the sprite queue and flush it in the same call; fade counters are ticked from the sim tick. **[proven]** | Draws twice from the same data: HUD animation stays at 60. |
| weather `FUN_00598400`, LUT `FUN_00682be0`, batch cursors, render-target stack | Written and reset within the same render. **[proven]** | None. |
| `FUN_0058efb0(1.0, i)` | The 1.0 is the depth-clear value, not a time step. **[proven]** | None. |
| sound: `FUN_0059d760` (voice fades, cooldown bytes per call), `FUN_0059b8e0` (BGM), `FUN_0059ec50` (streams) | Frame-counted; they sit at the end of the update dispatcher. **[proven]** lines | They run with the update, 60 times a second, as stock. |
| pad poll `FUN_00616a50` | Latches the previous state on each call. | Runs only on loops that carry a tick (5.1), so no press edge is lost. Input is sampled 60 times a second. |
| menus, preparation, pause, loading, movies | The split used to apply to every app state the main loop runs. | **Fixed:** it is active only with app state 0 **and** battle-scene sub-state 0 (`InLiveBattle`), decided at each pad poll; the update hook also checks `[app+0x10]` itself, because `FUN_0040aca0` can switch the state after the poll. Everything else runs the stock loop with the stock limiter. |
| overhaul menu pause (`menu_pause`) | The update is skipped while alpha kept cycling: the picture would have flipped between two ticks. | **Fixed:** alpha is held at 1 (newest state) while paused; timing restarts on resume. |
| overhaul overlay, post_aa, movie filter, texture drain | Run per Present with their own clocks. | None. |

Not covered by the audit: virtual draw targets not resolved by name (the 14 indirect calls in `FUN_0048e190`, the Accessory classes), and the screenshot path.

### 11.2 Interpolation: what is blended, and the guards

| what | how | status |
|---|---|---|
| camera (eye, target, up, fov, roll; matrices rebuilt, 7.2) | lerp, level 2+ | as 7.9a |
| officers, horses, weapons, rigid objects (node matrices and skin palettes, 7.3) | translation / scale lerp, rotation nlerp (slerp above 36 degrees per tick), level 3+ | arrays that did not move between the two ticks are skipped (`still` in the log) |
| crowd soldiers (palettes of the three `FUN_00495d80` sites, 7.4) | same, level 4 | now with a teleport guard on the first palette entry |
| effect display list camera | new, `hfr_effect_camera` | see below |
| world-anchored HUD markers | new, `hfr_hud_markers` | see below |
| screen-effect ramp | 10.1 | |

**Effect display list (corrects 7.5).** Delegated asm trace, the lines below re-read by me at 0x62ECF4-0x62ED5F and 0x630B70:
- The slot ring is a pointer: `slot = [dl+0x2C] + [dl+0x28]*0x270`, ring size `[dl+0x24]` = 2. `dl = [[0x75C594] + 0x10 + vp*0x14]` (ten lists exist, 2 x 5 layers; only layer 0 is ever begun or drawn).
- Begin (`FUN_0062efb0`, tick) advances the index and then fills that slot; the draw (`FUN_0062ecf0`, render) uses the same index. So the slot to draw is the one at `[dl+0x28]`. **[proven]**
- The vertex fill runs on a **worker thread after the tick returns** and reads the slot's camera copy (slot+0xE0, viewproj at slot+0x1D0). Slot state `[slot+0xC]`: 1 building, 2 built, 3 drawing, 0 idle. The draw spins on state 1 before it calls `FUN_00630b70(slot, ...)`. **[proven]**
- So the blended camera block (cam+4, 0x150 bytes, after the matrix rebuild) is prepared before the render and written into slot+0xE0 by a detour on `FUN_00630b70` entry (the fill is over by then), only if the slot is the expected one and its copy is byte for byte the captured tick camera. It is restored after the render. Log: `effect camera writes N (slot not holding the tick camera M)`. If M is not 0 the copy differs from the camera as captured after the update, and effects stay on the tick camera for those frames.
- Billboards were oriented with the tick camera when the vertices were built. They stay that way (a fraction of a degree).
- Not determined: where the custom particle draws (`FUN_005806d0`, `FUN_0058ac90`) take their view-projection from. If it is the scene context (set from the live, blended camera by `FUN_00664ba0`) they follow; test list item 6 tells.

**HUD markers.** `FUN_0054c540` (EAX = viewport; `FUN_00563720`, `FUN_00562060`, `FUN_0055a3a0`) projects them through cam+0x1D8 / cam+0xF4 in the update stage. Its persistent writes are its own outputs (sprite records, counters zeroed on entry and recounted); timers and ages are only read. **[proven]** for the code read by the delegate, **[inferred]** for four unread math leaves. It is called again with the blended camera before each blended render. Markers still use the unit's newest position while the unit is drawn blended: a marker on a fast unit leads it by up to one tick of that unit's own motion.

**Cuts and teleports.** Decided once per tick at capture:
- camera cut: eye or target step over 300 units, or over 40 units and 8x the previous tick's step, or the view direction turning more than 20 degrees. A cut tick is drawn unblended.
- model teleport: root step over 200 units (models: node 0; crowd: palette entry 0).
- The world scale behind 300 / 200 is an estimate (characters about 170 units). The log prints the largest steps that *were* blended (`largest blended step`, `largest blended model step`) so one run shows the margin.
- new or respawned objects, catch-up batches, and the first tick after the mode starts have no previous snapshot and draw the newest state.

**Still at 60 Hz:** effects and particles (geometry built per tick), cloth (vertices), HUD animation, water / cloud scroll, shadow cascade placement (tick camera), culling and LOD (objects can appear at the screen edge one tick late).

### 11.3 The setting

`[Display] high_refresh` (appended to `DW6OV_Settings`; Display > "High frame rate in battle" in the overhaul menu, mirrored in the add-on):

| value | meaning |
|---|---|
| 0 | stock 60 fps (default) |
| 1 | match the display: refresh rate - 3 fps with V-Sync off (inside the G-Sync / FreeSync range), the refresh rate itself with V-Sync on. Never uncapped: with the HDR add-on the V-Sync setting paces nothing (9.7). Needs a display above 70 Hz (primary display's current mode), else it stays stock and logs why. |
| 61..1000 | that frame rate (menu: 90, 120, 144, 165, 240) |

- **Leaving the mode** (pause, battle end): the first stock limiter call finds its last-wait time stale, skips its wait once and stores the current time (`*(ulonglong *)(unaff_ESI + 4) = uVar10;` on both branches of `FUN_00612290`), so the 60 fps pacing resumes from the next loop. **[proven]**
- **Switching on needs a restart**: the render, palette and effect-draw detours are installed only when the setting is on at game start. The rate, and switching off, apply at once. The menu says which state it is in.
- While it runs, `fps_limit` is ignored (the cap comes from this setting); the stock limiter's wait is off and the overhaul's Present limiter paces.
- A fault in any blend pass (SEH) logs `interp: exception ...` and turns the whole mode off for the session: the game is back on its stock loop.
- Ini-only switches for isolating a problem (read at start):
  - `hfr_interp` (default 4): 0 duplicated frames, 1 capture and log only, 2 camera, 3 + models, 4 + crowd.
  - `hfr_effect_camera` (default 1), `hfr_hud_markers` (default 1).
- RivaTuner must not limit `DW6_WIN.exe` below the target (9.1). Without `hdr_single_present` it sees two presents per frame.

**Frame budget.** A tick frame does update + render + blend; the stock busy time is 6.6-7.9 ms per frame (9.1) and a 120 fps frame is 8.33 ms. Frames that carry a tick will sit at or over the budget on this machine, render-only frames well under. Alpha is taken from the clock, so motion stays right, but presents can alternate long / short. The log counts it (below). If it shows: a lower rate (90), `draw_distance` / `crowd_detail` one step down, or `unpin_main_thread`.

### 11.4 Log lines

```
framerate: high_refresh=1 ([Display]; ...)
interp: hfr_interp=4 (camera + models + crowd), hfr_effect_camera=1, hfr_hud_markers=1 ([Display])
framerate: high refresh on (live battle): simulation 60 ticks/s, rendering capped at 117 fps (setting 1, display 120 Hz, V-Sync 0)
pacing: high refresh: 10.0 s in live battle: 600 sim ticks executed (60.0/s) in 600 updates (0 catch-up batches, 600
        ticks owed), 1170 frames rendered (117.0/s), cap 117 fps; 3 frames longer than 1.5x the target, longest 14.20 ms
interp L4: 600 ticks (0 batches), 1170 renders; per tick ... ; camera blends ... (cut ticks N, largest blended step X),
        arrays ... (still ..., changed since capture ...), teleports ...; effect camera writes ... (slot not holding the
        tick camera M), HUD marker passes ..., screen-ramp rewinds ...; capture 0.2 ms/tick, blend 0.9 ms/render
```
(illustrative numbers.) `sim ticks executed` is measured after each update from the game's own batch flags (0x755058 / 0x755054), not from what was owed: 60.0/s there with twice the frames is the proof of the mode. `ticks owed` above `executed` means the game dropped ticks instead of catching up (FRAME SKIP nonzero, 1.2): it ran slow by that share. The 10 s `pacing:` block's battle line now also gets the real tick count per loop (0 on a render-only loop); its 16.67 ms "budget" is the stock one and does not apply to this mode.

### 11.5 In-game test list

Set Display > High frame rate in battle to "Match the display" (or `high_refresh=1`), restart, keep `[Debug] frame_stats=1`. Play Hu Lao Gate for five minutes, then one PS2 map.

1. **Game speed.** Start a stopwatch as the battle timer passes a full minute; after 3:00 on the stopwatch the timer must have moved 3:00 (within a second). Also: RTSS / Afterburner shows about 117, not 60.
2. **Camera.** Rotate the camera slowly and fast with the right stick while standing, then while running. Smooth at the display's rate, no double images, no vibration of the background.
3. **Your officer.** Run, jump, attack strings, a charge attack: limbs and weapon move smoothly; no limb stretching or popping at the start / end of an attack.
4. **Horse.** Mount, gallop, turn sharply, dismount. Horse and rider stay locked together.
5. **Soldiers and officers.** Crowds marching and fighting; enemies knocked away; an officer arriving (spawn) must not streak across the screen for a frame.
6. **Effects.** Weapon trails, hit sparks, dust, fire, the Musou aura while you pan the camera: they should stay attached to the world. If they shake against the scene while the camera turns, note which effect.
7. **HUD.** Enemy life bars and name tags over heads while you pan: steady on their owners? Minimap, life / Musou gauge, K.O. counter and message window behave as at 60.
8. **Musou.** Full Musou attack and a Musou finisher: the screen flash and the blur last as long as at 60 (compare with the setting off if unsure); the camera cut into and out of the Musou must be clean (no one-frame swoosh).
9. **Cutscenes in battle.** An officer's entrance / the gate opening / the victory pose: each camera cut is instant, no frame of camera flying between shots.
10. **Menus.** Open the pause menu (it runs at 60, and the picture must not flicker when it opens or closes), the overhaul menu (L3+R3) with and without "Pause the battle" on, the preparation screen before a battle, a movie.
11. **Pacing.** Does it feel even? Then send `dw6overhaul.log`: the `pacing: high refresh:` and `interp L4:` lines answer the rest.

If something is wrong, the quickest split is `hfr_interp=2` (camera only), then 3, then 4; and `hfr_effect_camera=0` / `hfr_hud_markers=0`.

**The one test that settles most open items of 7.10** is `hfr_interp=1`: nothing is written to game memory (frames are duplicates), and the `interp L1:` line gives the model / node / crowd counts, the largest per-tick steps, the cut count and the blend cost.

### 11.6 Rollback

- In the menu: High frame rate in battle = 60 fps (as shipped). Applies at once; nothing else changes.
- Or `[Display] high_refresh=0` in `dw6overhaul.ini`. With 0 at game start no blend hook is installed at all: the main loop is exactly the previous build's.

### 11.7 Open

- Everything in 11.5: no part of this mode has run.
- Feedback blur duration (10.1).
- View-projection source of the custom particle draws (10.2).
- Per-render cost of the blend with a full crowd; whether tick frames fit 8.33 ms (10.3).
- The other crowd palette sites (7.4) still draw at 60: impostor / far LOD soldiers may judder.
- "Match the display" reads the primary display.
- A hand-set `high_refresh` of 61-89 runs at that rate, but the menu list shows it as "60 fps".

## 12. A freeze of six seconds (2026-12-26) [seen once, cause outside the game]

Ru Xu Kou, HDR on, high refresh: at 04:35:57 two calls of `Present` in a row took 3,000.3 and 3,001.1 ms, about a third of it on the processor, a third call 241 ms; then everything ran as before. The two frames before them already waited 4 and 8 ms in `Present`.

- **Not the game's side:** update and render took their usual 2 and 3 ms, the GPU reached the end of the D3D9 frame as usual, no hand-off timed out.
- **Not the display:** it went on at 119 refreshes a second.
- **Not our code or RenoDX:** neither has a limit of 3 s on that path. Windows logged nothing.
- So Windows (DXGI, the compositor) or the driver held the picture back until a limit ran out, twice. The lines of the aura that follow each time are a result of the gap, not its cause.
- `pacing.cpp` now writes a line for every `Present` of a second or more, at every `frame_stats` level above 0, with the window that has the focus.
