# SM5MOD engine fixes and performance items: what DW6 Overhaul should adopt

Scope: read-only review of SM5MOD (`ext_sm5mod/repo`, MIT) `src/fixes/fix_engine.c`, `src/fixes/perf_engine.c`, `src/fixes/frame_loop.c` and `src/vfs/vfs_fastload.c`, against our English `DW6_WIN.exe` (TimeDateStamp 0x48B40000).

How the bytes were checked:
- Every "expected bytes" check was read from `DW6 Test\DW6_WIN.exe.pre-laa.bak`. VAs were mapped to file offsets through the section headers (.text VA 0x401000 = raw 0x1000, so file offset = VA − 0x400000 in .text). (A scratch script, not kept.)
- Disassembly: objdump over the same file.
- All SM5MOD addresses come from `src/addr/profiles/profile_en.c:395-459` (`.fixes`) and `:183-203` (`.vfs`).

**Headline: all 50 EN byte checks for these four files (signatures plus call and jcc targets) match our stock exe byte for byte.** That includes call-target and jcc-target checks. The profile is a correct description of our exe.

Paths: "their" files are paths in a clone of github.com/wxhwz/sm5mod; "our" files are paths in this repository.

---

## 1. `fix_engine.c`: engine defect fixes

| # | Fix (their name) | Player-visible effect | EN addresses (profile_en.c) | Their bytes vs our exe | We already have it? | Conflict risk with our patches | Effort | Recommendation |
|---|---|---|---|---|---|---|---|---|
| 1 | **Stage init OOB write** (`FixStageInitOob`, fix_engine.c:904-909, stub :479-487) | Mostly invisible. Battle setup writes a stray `1` into a stage-struct field for every map ≥ 2; the result is unclear. Details below. | 0x4902BB (8 B, inline call) | MATCH `C6 84 3E 18 80 02 00 01` | Partly: our X-STAGEBYTE (ps2maps.cpp:975) patches **the same 8 bytes** but clamps new maps to 22, i.e. it reproduces the stock stray write | **HIGH, same bytes.** Our ps2maps Install refuses to patch anything if one site differs, so a second patch would switch off all PS2 maps | Tiny (change the S_CLAMP semantics of X-STAGEBYTE) | **Adopt, merged into X-STAGEBYTE**: skip the write when map ≥ 2. Also correct the [med] note in map_extension.md:146 |
| 2 | **35-map weather table** (`FixWeatherTable`, :911-917, table :19-27, C :261-280) | Stock reads a 23-entry stack table by map id with no bound. A map ≥ 23 reads stack garbage, which gives random rain/fog flags. | 0x58FC90 (whole-function replace, prologue `83 EC 60 A1 ????`) | MATCH | **Yes.** Our X-FLAGS4 (ps2maps.cpp:976-978, cave at 0x58FE3A) gives new maps flags 0 | **HIGH.** Their entry `jmp` makes our X-FLAGS4 cave at 0x58FE3A dead code. Their rows 23-34 are *their* map numbering (PS3 Empires data, :17-18; they use id 23, which for us is the live "no map" 0x17). For our PC 24-28 their table gives 0x02, 0x01, 0x00, 0x00, 0x04. Our PS2 source table (ELF 0x276210) gives 0,0,0,0 for PS2 23-27 (map_extension.md:141), so theirs would give our PS2 maps the wrong weather | — | **Skip.** We already cover the bug. Their rows 0-22 match stock (I decoded the 10 non-zero stores at 0x58FCEF-0x58FDC0 against their table, allowing for the `push ebx`) |
| 3 | **SSE2 clamped grid maths** (`FixGridClamp`, :919-934, stubs :561-773) | A unit or object at a negative or NaN position (knocked off the map edge, physics blow-up) turns into a cell index in the millions; then an out-of-bounds read, i.e. a crash or a garbage collision/area lookup. The fix clamps x,z to 0..95999 | 0x43ABB0, 0x46A490, 0x42EDF0, 0x43AC20, 0x531980, 0x536760 (5-byte entry jmp each) | MATCH (all 6) | No. ps2_maps.md:3344 notes "no clamp" on 0x536760 but nothing patches it | Low. We hook none of the 6. Semantics are the same for in-range positions: stock already truncates (x87 RC=11 + `fistp`, checked at 0x43ABB5-0x43ABD0), and the `mul 0x10624DD3 / shr` is the same | Low (6 small asm stubs, copy as-is) | **Adopt.** A cheap crash guard, most useful on our PS2 maps, whose collision was rebuilt by us |
| 4a | **Undefined base slots** (`FixBaseGuards`, :937-943, stub :500-521) | A camp whose type ≥ 7 or area row ≥ 128 is initialised anyway, and out-of-range reads follow (crash or wrong camp). The stub makes such a camp "undefined" (−1 → owner 3) | 0x4293E5 (5 B) in FUN_004293B0 (the camp-owner init, scenario_victory.md:21); EN `base_init_ebp_off`=0x134 | MATCH `8B 01 83 F8 FF` | No | Low (we do not patch FUN_004293B0). Relevant to our PS2 scenarios 51-63, which feed camp owners from ported data | Low | **Adopt.** A guard that only acts on invalid data |
| 4b | **Empty-base spawn row** (:944-948, stub :489-498) | A base whose spawn row has ≤ 1 cell clones a dummy row, which puts units at a bogus position | 0x522DF1 (6 B), epilogue 0x52304D | MATCH `8B 85 F0 00 00 00` | No | Low | Low | **Adopt later** (same batch as 4a). Effect unverified for our maps |
| 4c | **Area seg4 20 → 24** (:949-953) | Stock copies only 20 of the area file's 24 seg4 bytes into StageCtx+0x654D8. Details below | 0x429DDD (`cmp eax,0x14` → `0x18`) | MATCH `83 F8 14 72 F0` | No | Low. Our F-AREA (0x429D78) is in the same function but does not overlap | 1 byte | **Adopt first.** It fixes our PS2 map 28 (Jie Ting); details below |
| 5 | **42-slot musou-officer variant table** (`FixMusouVariants`, :956-976, C :194-259) | With > 10 named officers in a battle, stock writes pair 11 over the unit-list header and crashes (we hit this on PS2 Guan Du, scenario 52). Theirs keeps a random weapon/costume variant for *every* officer | 0x428A90 (replace), 0x42A980 (replace), 0x42AF13 (30 B inline), 0x42A9B0, LCG 0x75AB80; EN offset 0x71DEC | MATCH (all 3, incl. the 30-byte BuildCharList27 sig with 0x71DEC) | **Yes:** C-NAMEDCAP (ps2content.cpp:785, cave at 0x428AA6). It keeps the first 10; officers 11+ get variant 0 | **HIGH.** Their entry `jmp` at 0x428A90 makes our C-NAMEDCAP cave dead code. They also use `id <= 41` (:221, :248), while stock uses `cmp eax,0x28; ja` (ids 0-40; 0x428AC4 and 0x42A980). So id 41 gets a random variant and an extra LCG draw, probably for their Meng Huo | Medium | **Adopt later, if wanted.** Our cap already removes the crash. The only gain is variants for officers 11+. If ported, replace C-NAMEDCAP and restore the 0x28 bound |
| 6 | **Water reflection fix** (`FixWaterRefl`, :978-997, C :130-192) | (a) Reflections have a flat dark clear colour (`push 0xFF602020` at 0x49776B / 0x497CE3) where no sky is drawn; replaced with the fog or sky-scatter colour. (b) Clip plane deferred until the land draw. (c) Reflection plane clamped to eye.y − 30 when the camera dips below the water. Only with graphics setting ≥ 3 (ps2_maps.md:1107) | 0x49777F→0x6252F0, 0x497CEF→0x405600, 0x4977AB (9 B), 0x497A8E (8 B NOP of `push ebx; mov edx,ebp; call 0x48EE50`), 0x497C04→0x4985D0; shader mgr 0x759DF4 | MATCH (all 5, targets verified) | No | Low on bytes. Part of it depends on their **content_map.c:1636** `content_map_sample_water_profile`, a water-height sampler from their map pack; without it (c) uses the stock scene+0x27FC8 | Medium (5 stubs; clear-colour maths reads shader-manager offsets +0x8C/+0x9C/+0x20C0 we have not verified) | **Adopt later.** Visible polish. The sampler idea would also fix our Tong Gate flood, whose reflection plane stays at the dry level (ps2_maps.md:1839). Check the colour byte order first: they pack R in the low byte, so the engine colour is ABGR, not D3DCOLOR ARGB [unverified] |
| 7 | **BattleHeap 11.96 → 24 MB** (`BattleHeap24MB`, :999-1011) | Fewer effect-pool OOM crashes in effect-heavy fights (their claim) | 0x582B7B `mov esi,0xBF6870` (alloc size), 0x582BC4 `push 0xBF6850` (pool init) | MATCH | No | Low on bytes. **Unclear on memory**, details below | Tiny (2 × 4-byte immediates) | **Adopt later, after a runtime read.** Log the arena's free bytes (`[[0x403120 result]]+0x10`) at 0x582B80 on our biggest battle. Adopt only if ≥ 12 MB is spare |
| 8 | **SlotB skip null** (`FixSlotBSkipNull`, :1039-1076) | In the stage shadow-caster pass FUN_00495B60: a caster with neither renderable (+0x144 / +0x140 both 0) **aborts the whole pass** for that viewport. The rest of the list casts no shadow that frame and the list is not closed (0x495D65 skips 0x495D3C-0x495D49). Seen as prop shadows flickering or vanishing | 0x495C6E `jz` (6 B), retargeted from 0x495D65 to 0x495D1F | MATCH (`0F 84`, target 0x495D65 verified). 0x495D1F is the same "next caster" target that stock already uses for a null caster pointer at 0x495C18 | No. draw_distance.md:437 describes "missing or flickering prop shadows" from the 128-caster cap; this is a second cause | Low. We raise the caster cap through the 0x4905E6 thunk, not these bytes. More casters at High/Ultra make a null-renderable caster more likely to cut the pass | Tiny (6-byte rel32 patch) | **Adopt first** |
| 9 | **Guard Captain tower spawn** (`FixGuardTowerSpawn`, :1013-1031, C :282-473, flag20 stub :862-875) | Gate/base guard captains sometimes spawn on top of watchtowers and stay up there. Theirs rejects cells whose collision height is > ground + 500 and blocks the "elevated" flag for kind 5 | 0x528FA0 (9-byte sig, whole replace), 0x457B8C (7 B detour, EN off 0xFC), skip 0x457C08; uses 0x463730, 0x4636B0, 0x75C430/440/468, LCG 0x75AB80 | MATCH. Hard-coded struct offsets in C (0x356D8, row 0x44C, 0x57CDC) also match EN (0x528FA3, 0x528FB7, 0x528FDA) | No | Low on bytes. Changes how many LCG draws a spawn uses, so the RNG sequence after a spawn differs from stock (also in replays/saves? none known) | Medium-high (180-line C reimplementation of FUN_00528FA0 plus two usercall shims with XMM saves) | **Adopt later.** A real annoyance fix, but a large reimplementation; port after the small ones |

### Details behind rows 1, 4c and 7

**Row 1: the +0x28018 byte is per viewport, not per map.**
- Every other access indexes it by viewport (0/1):
  - 0x496969 `mov [edi+ebp+0x28018],1` and 0x496B77 `...,0`, next to `[ebp+edi*4+0x28010]`;
  - 0x4976BF `cmp [edi+esi+0x28018],0` at the top of the reflection pass, edi = viewport;
  - 0x491EDA, in the per-viewport reset loop.
- Only 0x4902BB indexes it by map id (`esi = [gamedata+0x6AC]`, 0x490287).
- So the stock game already writes out of bounds for maps 2-22, into +0x2801A..+0x2802E. Their guard (`cmp esi,2; jae skip`) is the correct reading.
- Our X-STAGEBYTE comment "byte stage+0x28018+map" (ps2maps.cpp:972-974, map_extension.md:146) should be revised.
- Player effect of the stray byte: unknown. +0x2801C is zeroed by the next instruction; +0x28020..+0x2802E are unidentified.

**Row 4c: stock truncates seg4 to 20 entries, and our Jie Ting has 22.**
- The destination is a 24-entry array:
  - built by the vector ctor `push 0x18; push 2` at 0x4278A7 and 0x427A87;
  - it ends exactly where the next array (+0x65508) starts;
  - every reader bounds-checks the index `< 0x18` (0x426806, 0x4292BB, 0x439466, the loop at 0x4297E0).
- The element ctor 0x4D53B0 is an empty `ret`, so entries 20-23 keep whatever the stage memory held.
- Our area files (`DW6 Test\mods\ps2\area\area24-28.bin`, header {count 5, (offset, size)×5}) all have seg4 at 0xC3E8 with **size 0x18 = 24 bytes**.
- `area28.bin` (Jie Ting) uses 22 entries (`… 5e 5f 60 61 80 80`), so stock drops entries 20-21 (area nodes 0x60, 0x61). The other four use ≤ 12 entries.
- The array maps an index (unit/base +0xCC) to an area node (×0x44C, 0x4297CE).
- Player effect on Jie Ting: something that refers to slot 20 or 21 gets a wrong area node. What exactly is [unverified].

**Row 7: where the 24 MB comes from.**
- The pool is carved from the game's arena (singleton 0x774FB8 via FUN_00403120; FUN_00402EF0; free bytes at +0x10).
- 0x582B80 `cmp [eax+0x10],esi; jae` fails the allocation softly when the arena is short. FUN_00582B70 then returns 0, and what its caller 0x406877 does next is [unverified].
- SM5MOD does not enlarge that arena anywhere (grepped `arena`, `0x3080000`, `774FB8`).
- A 0x3080000 (48.5 MB) size is set up at 0x406389, but I did not tie it to this arena [inferred only].
- Our PS2 maps and draw-distance changes may already use more of the arena than stock. So whether 12 MB more fits is **unclear** and needs a runtime read.

---

## 2. `perf_engine.c`: CPU / D3D9 performance

| Item | Player-visible effect | EN addresses | Bytes vs our exe | We have it? | Conflict risk | Effort | Benefit estimate | Recommendation |
|---|---|---|---|---|---|---|---|---|
| **Affinity unlock** (perf_engine.c:1167-1182, default **on**) | Fewer 10-16 ms hitches from the main thread being pinned to CPU 0 | 0x61229B, 15 B: `push 1; call [GetCurrentThread]; push eax; call [SetThreadAffinityMask]` → `EB 0D` + 13 NOP. Their comment says 0x61397B, which is the TW address | MATCH `6A 01` (full 15 B: `6A 01 FF 15 8C 30 6E 00 50 FF 15 88 30 6E 00`) | **Yes:** `[Display] unpin_main_thread` (framerate.cpp:378-410, IAT hook, default 0; framerate.md:834-836) | Same call, different mechanism. Don't do both; our IAT hook is enough | None | framerate.md §9.5: "limiter overshot" frames of ~3 ms and 28-35 ms frames | **Skip the port; keep ours.** Data point: SM5MOD ships this **on by default**, which supports flipping our default after the §9.8 A/B |
| **Dynamic VB/IB lock flags** (:149-228, :1184-1199) | Smoother frames, more headroom at 120/144 Hz | FUN_00623910 (KsgDX9Device::LockBatchBuffers, 6-B entry jmp; 2 callers) + 0x62F347 (effect-VB Lock, 10 B) | MATCH (both) | No. We only *measure* it (d3d9_hooks.cpp:575-600, `d3d lock`) | Low; we hook no bytes there. Note that the effect-VB stub uses `D3DLOCK_DISCARD`, which is only valid on a `D3DUSAGE_DYNAMIC` buffer. Our d3d9 log's "first seen with usage" line can confirm that | Low (one C function + a 10-byte stub). Stock is confirmed: append locks use flags 0 (`push ebx`, ebx=0 at 0x623941/0x623972), wrap locks use DISCARD (0x623999) | **Largest measurable item.** framerate.md:925 measured `d3d lock` at **3.6-4.2 ms per frame on every map** (~70 locks × 50 µs, wall time). That is an *upper bound* on the gain; how much of it is these two sites (vs other buffers) is unknown until we log the lock callers | **Adopt first** (behind an ini switch, off → on after a log A/B) |
| **VSync override** (:1201-1210, default off) | Forces the present interval | 0x406079 `8B 55 68` | MATCH | Our d3d9 / HDR path controls presentation | — | — | — | **Skip** (not asked; we own presentation) |
| **Lockless D3D9 DrawByMode** (:234-414) | Saves the D3D9 runtime's critical section per call in battle | Uses frame_loop draw/present/submode hooks, `[0x75C650]+0xF8` raw device, AsyncIO 0x75C3E8 | n/a (runtime probe of d3d9.dll code, slots 44/69/43/47/82) | No | **High fragility.** It writes d3d9.dll internals (`m_bMultithreaded` at +0x1C). Under our HDR add-on/wrapper the device may not be d3d9.dll's CBaseDevice; whether the probe matches is **unclear statically** (it fails safe). It only matters if the game creates the device with `D3DCREATE_MULTITHREADED` [not checked] | Medium; also needs their frame_loop | Small: an uncontended EnterCriticalSection/Leave is ~20-40 ns × a few thousand calls ≈ 0.1-0.3 ms/frame [estimate] | **Skip** |
| **SSE2 maths** (:420-810, :1212-1234) | Small CPU saving on matrix maths and shadow fitting | 0x411040 Mat4Mul (10 B), 0x48E9F0 Transpose (7 B), 0x66DAE0 Shadow AppendCaster (6 B), 0x66CEA0 ProjectBounds (8 B) | MATCH (all 4) | No | **Medium.** (1) 0x411040: our frame_interp.cpp:796/819 signature-checks those exact 10 bytes and would switch interpolation **off** if patched first. aspect.cpp:115/467 also checks `CallsTo(0x4124F6, 0x411040)`. (2) AppendCaster/ProjectBounds are inside CLSPShadowMapper, the object our shadow_stable.cpp re-fits (+0x18 light matrix). A 270-line reimplementation (AppendCaster) is a correctness risk for shadows. Float results can differ in the last bits (different summation order) | Mat4: trivial. Shadow kernels: medium-high to verify | Small. Battle render is 1.5-2.1 ms on CPU in total (framerate.md:916-922), so this can be a fraction of a ms at best [estimate] | **Skip for now.** If ever: Mat4Mul only, with frame_interp's check updated |
| **D3DX constant-table fast path** (:816-995, :1236-1264) | Cheaper shader-constant uploads | 0x66F0D0/160/1F0 (VS float/vector/matrix arrays), 0x66F2E0/370/430 (PS) | MATCH (all 6) | No. framerate.md:400 documents this path (0x66F1F0 = SetMatrixArray) | Low on bytes. Semantics depend on caching handle→register; matrix-columns transpose handled. Must clear the cache on device reset / shader recreate (they clear on video rebuild and submode change). Our HDR shader replacement keeps the game's constant tables, so it should be unaffected [inferred] | Medium | Unknown. Bounded by render CPU time (~2 ms) | **Adopt later**, after profiling how many calls per frame go through these six |
| **"B72" hoist/memo of ApplyFilterMode** (:1009-1138) | Cheaper per-object texture-filter flag updates | FUN_00408BA0 (6-B detour), 10 callers (0x49812E, 0x49C52F, 0x4AEA25, …) | MATCH `55 8B EC 83 E4 F8` | No. Our anisotropy works at sampler level (d3d9_hooks.cpp:260-268), independent of these bits | Low | Low for "hoist only" (mode 2); medium for the per-Present memo | Real but unquantified. Stock re-copies 0x4C dwords (304 B, `rep movs` at 0x408BDE) **and** calls FUN_0060E550 **per list element**. They call it a "54% render-thread hotspot" (:93), measured on their build, not ours | **Adopt later: hoist only (mode 2)**, a pure win with identical output; leave the memo |

---

## 3. The "~8.6× faster loading" claim

**Where it lives.** The code is `src/vfs/vfs_fastload.c`. It is labelled "~8.6x FastLoad" in `src/main.c:130` and `config/lang/*.ini:1464`. The repo contains **no benchmark, log or measurement behind 8.6×**. The only quantified statement is the F4 comment, "eliminates ~190x 16.7ms stalls" (vfs_fastload.c:10), i.e. about 3.2 s saved in some load.

It has four parts. All their addresses match our exe.

| Part | What it does | EN sites | Depends on their VFS? | Portable to us? |
|---|---|---|---|---|
| **F1** timer (:117-153) | `timeBeginPeriod(1)` + Win11 `SetProcessInformation(ProcessPowerThrottling, IGNORE_TIMER_RESOLUTION)` | — | No | **Mostly have it:** our gamepad thread calls `timeBeginPeriod(1)` (src/input/gamepad.cpp:181) while it runs. Missing: the Win11 opt-out, which keeps 1 ms while the window is occluded/minimised. Trivial to add |
| **F2** direct IO + inline LZP2 (:197-451) | Replaces the stock LINKDATA read with its own `FILE_FLAG_OVERLAPPED` handle and positional ReadFile of the whole entry. LZP2 blocks are decoded inline with memcpy/memset instead of the stock byte loop (FUN_00520FA0). Bypassed when the indexed cache is on | Detour on LoadEntry 0x402270 (their `vfs_dispatch.c`, Stage 2), entry table at archive+0x240 (stride 20), LZP2 table at archive+0x240+N·20 | **Yes on their dispatch** (vfs_dispatch.c:56-100, a detour of 0x402270), **not on .portpak/.sm5pak**. Stage 1 is .portpak, Stage 2 is FastLoad | **Only with rework.** Our loose_files.cpp serves overrides by IAT-hooking the exe's CreateFileA/ReadFile/GetFileSizeEx (loose_files.cpp:299, :348-354) and rewriting the entry table: offsets in place or past the BIN end, zsize 0. A direct read from the DLL's own handle bypasses those hooks: in-place overrides would silently read **stock bytes**, past-end virtual files would fail. A port must read through our override layer. ps2battles/ps2content also lock around 0x402270 calls (ps2battles.cpp:224, ps2content.cpp:944) |
| **F3** loader sleeps → 0 (:519-540) | 3 × `push imm8` → `push 0` | 0x4024F0 `6A 01`, 0x4024FD `6A 32`, 0x4010A3 `6A 01` | No | **Yes, trivially.** Details below |
| **F4** AsyncIO pump (:467-486, :542-551) | In the limiter's wait loop, when the AsyncIO worker is waiting for a main-thread handshake (`[obj+0x1E]`, obj = [0x75C3E8]), call the handshake FUN_00402970 at once instead of sleeping. Each D3D-side step of a background load then costs a poll instead of a frame | 0x6125A7 `FF 15 14 30 6E 00` (call [Sleep]) → direct call | No | **Yes, but in our existing `Hook_Sleep`** (framerate.cpp:359, IAT Sleep hook, already gated on `g_in_main_limiter`). Their call-site patch at 0x6125A7 would bypass our IAT hook there, which breaks `limiter_spin` and the pacing timing |

**F3 detail.** Stock LoadEntry reads in 1 MB chunks (0x4024B0-0x40250E). After **every** 1 MB it calls:
- `Sleep(1)` if `[0x75C5B8] != 0`;
- otherwise `Sleep(50)` if `byte [0x75C40C] == 0`;
- otherwise `Sleep(0)`.

`0x75C40C` is 1 only inside FUN_00406700..0x406896, the battle setup that also runs the BattleHeap init at 0x406877. `0x75C5B8` is written at 0x40ACB6 (SetSubMode), 0x5AABB3 and 0x5AAC74, among others.

So any multi-MB load outside battle setup, with that flag clear, sleeps **50 ms per MB**. Which loads hit which branch is [unverified]: it needs a log line. If some of them run synchronously on the main thread during battle, it would also explain some of the "synchronous loading" hitch class in framerate.md §9.5.

**Verdict.** The large, cheap, VFS-independent wins are **F3** (a 6-byte patch), **F4** (folded into our Sleep hook) and the Win11 part of **F1**. **F2** is where a raw-throughput gain would come from, but it collides with our loose-file system and needs a careful port. I would not expect 8.6× from F3 + F4 alone. Measure with a load-time log line, before and after.

---

## 4. `frame_loop.c`: summary and overlap

What it is:
- A hook bus for the main loop (frame_loop.c:249-296). It patches four sites and runs registered callbacks before/after draw, Present and SetSubMode.
- It also lets their fps module (`src/fps/fps_pacer.c:901`) take over the tick.
- It is infrastructure, not a fix: in fix/perf terms its only user is the lockless-D3D9 and D3DX-cache bookkeeping in perf_engine.c:1266-1273.

| Hook | EN site | Bytes vs ours |
|---|---|---|
| tick: `mov eax,[esi]; mov edx,[eax+0x10]; mov ecx,esi; call edx` → jmp | 0x40CEC0 (9 B) | MATCH |
| draw: `mov eax,[edx+0x14]; mov ecx,ebx; call eax` → jmp | 0x40D1E7 (7 B) | MATCH |
| present: `call 0x686550` retargeted | 0x40CF30 | MATCH |
| submode: `call 0x40ACA0` retargeted | 0x40D1F0 | MATCH |

**Overlap with our high-refresh work: yes, and it conflicts if ported as-is.**
- Our framerate.cpp detours FUN_0040CD60 (update), FUN_00612290 (limiter) and FUN_00616A50 (pad poll) at their entries.
- Our frame_interp.cpp then:
  - signature-checks `FF D0` at 0x40D1EC (frame_interp.cpp:821);
  - filters the render hook on return address **0x40D1EE** (frame_interp.cpp:708-716).
- Their draw patch overwrites 0x40D1E7-0x40D1ED, and their dispatcher calls vtable+0x14 from C. Our signature check would fail and turn interpolation off, or the return-address filter would never match.
- Their tick stub likewise changes the update's return address (0x40CEC9), which framerate.cpp's comments rely on.
- **Recommendation: skip frame_loop.** If we adopt anything that needs "before/after draw / after present / after submode" callbacks, hang them off our existing Hook_AppRender, our Present hook and a SetSubMode hook. Their present/submode sites are fine to reuse as *addresses*.

---

## 5. Ranked shortlist: what to adopt first

**Adopted (2026-12-22, `src/game/engine_fixes.cpp`, in-game test pending):** area seg4 20 -> 24, SlotB skip-null, the stage-byte guard (merged into X-STAGEBYTE; engine_fixes.cpp when ps2maps is off), the camp guard (4a) and the six grid clamps. All stock area files were checked: seg4 is 24 bytes (entries 20-23 = 0x80) and ends the file. The camp-type table at 0x74F380 has 7 entries (then a pointer), so "type >= 7" is out of range. The grid and camp guards log when they fire. Not adopted yet: the empty-base spawn row (4b).

1. **Area seg4 20 → 24** (0x429DDD, 1 byte). Fixes a real data loss on **our** Jie Ting (map 28: seg4 entries 20-21 dropped). The 24-entry destination and every reader's `< 0x18` bound are proven.
2. **SlotB skip-null** (0x495C6E, 6 bytes). Stops one bad caster from wiping the rest of the stage shadows that frame. It is more likely with our raised caster caps.
3. **Dynamic VB/IB lock flags** (FUN_00623910 + 0x62F347). Targets the 3.6-4.2 ms/frame `d3d lock` wait we measured ourselves (framerate.md:925). Ship it behind an ini switch: confirm the effect VB is DYNAMIC and log the lock callers first.
4. **Loader sleeps → 0 (F3)** + **AsyncIO pump in our Hook_Sleep (F4)** + the **Win11 timer opt-out (F1)**. Cheap, independent of their VFS, and possibly the bulk of their "faster loading". Add a load-time log line to measure.
5. **Stage-byte guard merged into our X-STAGEBYTE** (0x4902BB). Same bytes as ours: change the S_CLAMP action to "skip if map ≥ 2", and fix the docs.
6. **Grid clamps** (6 converters) and **base guards** (0x4293E5, 0x522DF1). Small crash guards for bad positions and bad camp data, relevant to the ported PS2 scenarios.
7. Later, after a measurement or a closer read:
   - B72 hoist-only;
   - water reflection fix (plus a Tong Gate flood-level sampler of our own);
   - BattleHeap 24 MB (needs an arena free-bytes read);
   - Guard Captain spawn;
   - D3DX fast path;
   - variants for officers 11+.
8. **Skip:**
   - their weather table (we have the fix; their rows 23+ are wrong for our maps);
   - affinity patch (we have `unpin_main_thread`; consider flipping its default);
   - lockless D3D9;
   - SSE2 shadow kernels;
   - VSync override;
   - frame_loop.

## 6. Surprises

- **All 50 EN byte checks match** our stock exe, so their EN profile is usable as a cross-check for our own RE.
- **The stock stage byte at +0x28018 is a two-viewport array, not per-map**, so our X-STAGEBYTE note is wrong. Stock itself writes out of bounds on 21 of 23 maps.
- **Stock LoadEntry can sleep 50 ms per MB read**, and no SM5MOD file gives a number behind "8.6×".
- Three of their fixes would silently disable our own work if dropped in as-is:
  - the weather replace kills X-FLAGS4;
  - the variant replace kills C-NAMEDCAP;
  - the Mat4/frame_loop patches trip frame_interp's signature checks and return-address filter.
- Their FastLoad F2 would make our loose-file overrides read stock bytes without any error.
