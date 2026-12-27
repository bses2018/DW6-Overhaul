# Engine fixes in the DW6 Overhaul: a reference for other Koei games

This document lists every change the overhaul makes to how Dynasty Warriors 6 PC's engine runs: bug fixes, performance fixes, limits raised, and rendering and input changes. Content ports (PS2 characters, maps, scenarios, voices) are covered in their own documents and appear here only where they needed an engine change.

It is written for anyone porting these fixes to another Omega Force PC game (Dynasty Warriors 4 Hyper, 5, 7, 8, the Empires and Samurai Warriors ports of the same era). For each fix it gives:
- **Problem**: what the player sees;
- **Cause**: what the DW6 code does;
- **Fix**: what the overhaul changes;
- **Finding it elsewhere**: what to search for in another exe;
- **Status**: how well it is tested.

**None of this has been checked against any other game.** DW6 PC's engine uses the `ksg2::` and `KsgDX9Device` class names (RTTI in the exe). A game whose RTTI shows the same names is a good candidate. A different engine (DW8's is newer) may still have the same *kind* of defect, so the search recipes are written to find the pattern, not the bytes.

## Conventions

- Addresses are virtual addresses in the US PC `DW6_WIN.exe` (x86, Direct3D 9, image base 0x400000; file offset = VA − 0x400000). `FUN_xxxxxxxx` is Ghidra's name for the function at that address.
- Status words:
  - **Confirmed**: tested in game with a visible or logged result.
  - **Likely**: tested, and the measured result points the right way, but the test had noise.
  - **Untested**: built and installed, but not judged in game yet.
- The source file named for each fix holds the full comment with every byte it checks. The deeper write-ups are in `docs/re/`.
- Several engine bug fixes were found by **SM5MOD** (github.com/wxhwz/sm5mod, MIT, by wxhwz), a mod for the same exe. Each was re-checked on our exe before adoption; see `docs/re/sm5mod_review.md`. The aspect-ratio work is a port of **DW6_ARFix** by TLin-Y (MIT). Both licences are in `THIRD_PARTY_NOTICES.md`.

## How the overhaul patches the game

These habits carry over to any port, and they kept every fix below safe to ship.

- **Loader:** the DLL is built as `dinput8.dll`, which the game loads from its own folder. It forwards every DirectInput call to the system DLL (`src/input/dinput_proxy.cpp`). No exe file is changed except the optional Large Address Aware bit.
- **Build check first:** `game::IsSupportedBuild()` identifies the exe. On any other build only the generic D3D9 and input features run; no fixed-address patch is applied.
- **Byte check at every site:** before writing, each patch compares the original bytes (`hooks::Matches`). On a mismatch that one fix is skipped and the log says so (`engine fixes: ...; NOT applied (bytes differ): ...`). The game never runs with a half-applied patch.
- **Smallest change that works:** prefer changing an immediate or a branch target. When code is needed, use a `call` into a naked stub that keeps every register except the ones the original instruction wrote. Replace a whole function only when it is self-contained.
- **Settings are live where possible:** a hook reads the setting on each call, so the in-game menu can switch it without a restart.
- **SEH around new code that reads game memory:** a fault turns the feature off and is logged instead of crashing the game (frame interpolation, the arena reader).
- **Log when a guard fires:** every bug guard logs its first 16 hits, then each power of two, with the caller's return address. This shows whether the bug really happens in play.

---

## 1. Timing and frame rate

### 1.1 Fixed 60 Hz loop: high refresh rate in battle

- **Problem:** the game is locked to 60 fps.
- **Cause:**
  - The limiter `FUN_00612290(doLimit)` busy-waits on QueryPerformanceCounter until 1/60 s has passed. The target is the double at 0x724C78, `0x3F91111120000000` (the float 1/60 widened).
  - The simulation is tick-based throughout: integer frame counters and `+= 1/60` constants, with no delta time.
  - `FUN_0040b9b0` is a fixed-step accumulator. When the game falls behind it runs up to 5 ticks per frame (the FRAME SKIP option).
  - Every loop iteration runs at least one tick, so a higher frame rate would run the game faster.
- **Fix** (`src/game/framerate.cpp`, `src/game/frame_interp.cpp`):
  - In live battle only, the limiter call at the main-loop site runs with `doLimit = 0`, and the overhaul's own Present limiter paces frames at the display rate.
  - An own QPC accumulator decides, at the pad poll, whether a 60 Hz tick is due. Only then do the poll and the update run. Otherwise only render and Present run.
  - The tick accumulator 0x75504C is set to the number of ticks owed, so below 60 fps the stock catch-up still holds game speed.
  - Interpolation: after each tick, the camera, the model node matrices and skin palettes, and the crowd palettes are snapshotted. Before each render the blend of the last two ticks is written into game memory, the stock render runs, and the tick values are put back. The simulation never sees a blended value.
  - Menus, loading and movies keep the stock loop.
- **Finding it elsewhere:**
  - Search for QueryPerformanceCounter callers that compare against a 1/60 constant. Search .rdata for the doubles `0x3F91111120000000` and `0x3F91111111111111`, and the float `0x3C888889`.
  - The main loop calls update, the limiter, Present, then render.
  - If the game has a FRAME SKIP option, its accumulator is the place to inject owed ticks.
- **Status:** Confirmed (game speed, Musou attacks and cutscenes correct at high refresh rates). Details: `docs/re/framerate.md` §1-2, 5, 7, 10-11.

### 1.2 Main thread pinned to CPU 0

- **Problem:** random 10-90 ms hitches when another program or a driver is busy on the first core.
- **Cause:** the limiter calls `SetThreadAffinityMask(GetCurrentThread(), 1)` every frame (0x61229B: `push 1; call [GetCurrentThread]; push eax; call [SetThreadAffinityMask]`). It was a 2008 workaround for QPC drift between cores, which modern CPUs do not have.
- **Fix:** the exe's SetThreadAffinityMask import is hooked. With `[Display] unpin_main_thread=1` (on by default, live) the call is skipped for the main thread. The log counts how often the thread was on CPU 0 (`src/game/framerate.cpp`). SM5MOD does the same by NOPing the call.
- **Finding it elsewhere:** SetThreadAffinityMask in the import table, called from the frame limiter (the function that also calls QueryPerformanceCounter).
- **Status:** Likely. Battle A/B on 2026-12-23, with another program loading the GPU:
  - share of time on CPU 0: 100% → 8%;
  - p99 frame time: 13.5-18.8 → 10.7-14.6 ms;
  - worst frame per 10 s: 16-95 → 11-17 ms.

### 1.3 Windows 11 timer throttling

- **Problem:** timing gets coarse when the window is covered or minimised.
- **Cause:** Windows 11 ignores a process's 1 ms timer request while its window is not visible.
- **Fix:** the process opts out with `SetProcessInformation(ProcessPowerThrottling, PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION)` (`src/game/loading.cpp`).
- **Finding it elsewhere:** applies to any game that relies on `timeBeginPeriod(1)` and `Sleep(1)`.
- **Status:** built with fast loading; no separate test.

### 1.4 Precise frame limiter

- **Problem:** with V-Sync off the stock limiter is the only pacing.
- **Fix:** an optional Present-side limiter. It sleeps on a high-resolution waitable timer (`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`) until about 1 ms before the deadline, then spins. It does not carry debt over after a long frame such as a loading screen (`src/gfx/d3d9_hooks.cpp`, `fps_limit`).
- **Note:** a cap below 60 slows the whole game, because the simulation runs one tick per frame (§1.1).
- **Status:** Confirmed at 60.

---

## 2. Loading and memory

### 2.1 Archive reader sleeps after every megabyte

- **Problem:** stages and menus load slowly although the disk is idle.
- **Cause:** the archive loader `FUN_00402270` reads an uncompressed entry in 1 MB chunks and calls Sleep after every chunk, the last one included. All three cases go through the one `call [Sleep]` at 0x402503:

  | Address | Call | When |
  |---|---|---|
  | 0x4024F0 | `Sleep(1)` | if [0x75C5B8] != 0 |
  | 0x4024FD | `Sleep(50)` | if byte [0x75C40C] == 0; that byte is 1 only during battle setup `FUN_00406700` |
  | 0x402501 | `Sleep(0)` | otherwise |

  So most loads outside battle setup sleep **50 ms per MB**. Every loose-file override is uncompressed, so it always takes this path.
- **Fix:** the exe's Sleep import is hooked. A call returning to 0x402509 becomes `Sleep(0)`: the loader still yields, without the pause (`[Loading] fast_loading`, on by default, live; `src/game/loading.cpp`). The idea comes from SM5MOD. Their "8.6× faster" figure has no measurement behind it, but this fix had a clear effect here.
- **Finding it elsewhere:** in the archive read loop (ReadFile or a chunk read with a 0x100000 size), look for `push 0x32` / `push 1` / `push 0` feeding Sleep. The game's own threading flags decide which one runs. Compressed entries may go through a different path.
- **Status:** Confirmed (loads near-instant).

### 2.2 Loose-file overrides without patching the loader

- **Problem:** modding needs files replaced inside `LINKDATA_UK.BIN` without rebuilding a multi-gigabyte archive.
- **Cause:** every archive read ends in kernel32 ReadFile on a BIN handle:
  - `FUN_00401290` reads at the file pointer, with no OVERLAPPED. A short read makes it retry forever.
  - `FUN_00621170` reads with an OVERLAPPED offset.
- **Fix** (`src/game/loose_files.cpp`):
  1. When the BIN is first opened, the entry table built from the IDX (archive+0x240) is rewritten for overridden entries: new size, compressed size 0 (read raw), and an offset either in place or past the end of the BIN.
  2. ReadFile on a BIN handle serves those byte ranges from the loose file.
  3. GetFileSize and GetFileSizeEx report the virtual end, so the size clamp in `FUN_00401140` never trims a read.
  4. Paths come from the exe's own name table (0x750C20), so "extract, edit, drop into `mods\`" is the whole workflow.
  5. Files past the BIN end go into a 32-bit offset window. When that runs out, the file is logged ("no address space left") and skipped instead of wrapping (the address-space guard, untested).
- **Finding it elsewhere:** hook CreateFile, ReadFile, SetFilePointer and GetFileSize for the archive handle and log offsets and sizes during a load. The entry table is the array those offsets come from. This needs no loader RE beyond finding that table.
- **Status:** Confirmed (all PS2 content is served this way).

### 2.3 Large Address Aware

- **Problem:** out-of-memory crashes once hi-res textures or extra maps are loaded.
- **Cause:** the exe lacks the LAA flag, so it gets 2 GB of address space.
- **Fix:** the installer sets bit 0x20 in the COFF characteristics. It keeps the original as `DW6_WIN.exe.pre-laa.bak`; the two files differ in that single byte (`tools/manager/mgr_inputs.py`).
- **Finding it elsewhere:** any 32-bit game. First check that the game does not keep pointers in signed integers. DW6 runs fine with it.
- **Status:** Confirmed.

### 2.4 Battle pool 11.96 → 24 MB

- **Problem:** possible pool-exhaustion crashes in effect-heavy fights (SM5MOD's report; not seen here).
- **Cause:** battle setup `FUN_00582B70` carves the battle pool from the game arena:
  - 0xBF6870 bytes: a 0x20 header plus 0xBF6850 for the free-list heap at ctx+0x976C (`FUN_0067E650`);
  - the size appears in exactly two immediates: 0x582B7B `mov esi,0xBF6870` and 0x582BC4 `push 0xBF6850`.
- **Fix:** 0x01800020 and 0x01800000 (`src/game/engine_fixes.cpp`). The stock "is there room" check at 0x582B80 reads the same register, so a full arena still fails softly.
- **Check before adopting:** the arena is singleton 0x774FB8 (pointer at 0x75C3F0), with free bytes at +0x10. A log line showed about 130 MB free in battle, so the extra 12 MB fits. Read the free bytes in your game before raising a pool.
- **Finding it elsewhere:** the battle-setup function that calls the arena allocator with a large constant (several MB) and then initialises a heap object with that constant minus a small header.
- **Status:** Untested (installed 2026-12-23).

### 2.5 Palette arena for drawn parts and trees

- **Problem:** crash at 0x667967 on Xia Pi when the draw distance is high.
- **Cause:** each drawn part and tree record takes `bones × 0x30` bytes from a 64 KB arena per viewport bank.
  - `FUN_00491FC0` allocates the arenas: `push 0x10000` at 0x492A4F / 0x492A7F, with the cap `and eax,0x10000` at 0x492A60 / 0x492A90.
  - When the arena is full, `FUN_0048F5E0` leaves the record's matrix pointer (+0x28) null, and `FUN_00667820` writes through it.
- **Fix** (`src/game/draw_distance.cpp`):
  - High and Ultra draw distance double both arenas, which costs 128 KB of the 1 MB stage heap.
  - The failure path (0x48F60D) hands out a scratch buffer instead of null. A few parts may then draw with stale matrices for one frame instead of crashing.
- **Finding it elsewhere:** whenever you raise a draw distance or LOD distance, look for fixed per-frame arenas and counts on the draw path. More visible objects is exactly what overflows them. The pattern is an allocator whose failure leaves a null pointer that is used later.
- **Status:** Untested as a separate fix (Ultra has not crashed since).

---

## 3. Engine bugs (bad data and out-of-range reads)

All of these are in `src/game/engine_fixes.cpp` unless noted. They are always on. Each one only changes what the game does on bad data, so the normal path is unchanged.

### 3.1 Area seg4: 20 of 24 bytes copied

- **Cause:** `FUN_00429CF0` copies 20 of the area file's 24 seg4 bytes into the 24-entry array at StageCtx+0x654D8. Every reader bounds-checks `< 24`, so entries 20-23 keep stale memory.
- **Fix:** `cmp eax,0x14` → `0x18` at 0x429DDD.
- **Status:** Confirmed (Jie Ting, which uses 22 areas, needed it).
- **Finding it elsewhere:** a copy loop whose bound is smaller than the array its readers check.

### 3.2 Shadow pass aborted by one empty caster

- **Problem:** whole groups of stage objects sometimes cast no shadow for a frame.
- **Cause:** in the stage shadow-caster pass `FUN_00495B60`, a caster with neither renderable (+0x144 and +0x140 both 0) returns from the whole pass (0x495D65). The rest of the list casts no shadow, and the list is not closed (0x48D630 is skipped).
- **Fix:** that branch now goes to "next caster" (0x495D1F), where a null caster pointer already goes.
- **Status:** Confirmed (Jie Ting shadows).
- **Finding it elsewhere:** in shadow or draw list loops, check every early `return` for one that should be a `continue`.

### 3.3 Two-entry per-viewport array indexed by map id

- **Cause:** `FUN_00490280` does `mov byte [esi+edi+0x28018],1` with the map id as the index, into a two-entry per-viewport array. Maps 12-16 mark a cache slot in use with no object (it is never freed again, 0x4955F1), and maps 17-21 hit its "touched" bytes. Stock writes out of bounds on 21 of its 23 maps.
- **Fix:** only map ids 0-1 write.
- **Status:** Installed. No visible change is expected: it stops a stray write.

### 3.4 Camps with out-of-range type or area row

- **Cause:** `FUN_004293B0` (camp owners) initialises a camp whose type is ≥ 7 (the table at 0x74F380 has 7 entries) or whose area row is ≥ 128, and then reads out of range.
- **Fix:** such a camp is treated as undefined (owner 3), as stock already does for −1. Logged when it fires.
- **Status:** Installed. No hits in the logs read so far.

### 3.5 Empty base spawn row reads `list[-1]`

- **Cause:** in `FUN_00522D20` (a base spawning one unit), `n = [ebp+0xF0]` is the cell count of the spawn row, and the code reads `list[n-1]` unconditionally. The `n-1 < n` test at 0x522DFA always passes, so the "use 0" branch is dead. A row with no cells reads `list[-1]`: a garbage cell index, or a fault.
- **Fix:** `n <= 0` leaves through the function's own epilogue (0x52304D) and nothing spawns. Logged.
- **Note:** SM5MOD also skips n == 1. That row is valid (`list[0]`) and stays stock here.
- **Status:** Installed, no crash. No hits in the logs read so far.

### 3.6 World-to-grid conversion of off-map positions

- **Problem:** a unit knocked past the map edge, or a NaN position from a physics blow-up, can crash the game.
- **Cause:** six converters (1000-, 250- and 4000-unit cells) truncate a negative, NaN or too-large coordinate into a cell index in the millions.
- **Fix:** coordinates are clamped to 0..95999 (the map is 96×96 cells of 1000). In-range results are identical: stock truncates too (x87 round-toward-zero plus `fistp`), and the fix uses `cvttss2si` with the same multiply and shift. Logged.
- **Status:** Installed. No hits in the logs read so far.
- **Finding it elsewhere:** float-to-cell functions that start with `fnstcw` / `fldcw` (setting truncation), `fistp`, then a magic-number multiply and shift.

### 3.7 Per-map tables with no bound (the 23-map assumption)

- **Cause:** several tables are indexed by map id with no bound, sized for exactly the stock maps. For example, `FUN_0058FC90` reads a 23-entry stack table of weather flags by map id (at 0x58FE3A). A map ≥ 23 reads stack garbage (random rain or fog).
- **Fix:** the map extension (`src/game/ps2maps.cpp`, site X-FLAGS4, and the rest of its site table) gives each new map its own values. The method:
  - find every map-indexed read, as listed in `docs/re/map_extension.md` §2: archive id arithmetic, exe tables, stack tables, bounded switches;
  - relocate or extend each table;
  - give the new ids values from a donor map where the PS2 data has none.
- **Finding it elsewhere:** look for any `cmp reg, <stock map count>` and any `[table + map*N]` read with no compare in front of it.

### 3.8 More than 10 named officers in a battle

- **Problem:** crash (at 0x42AB39) when a battle has 11 or more named officers.
- **Cause:** `FUN_00428A90` stores `{type, rand%3}` (a weapon or costume variant) for each named character into a 10-pair array at state+0x71DEC, with no bound. Pair 11 overwrites the unit-list header at state+0x71E3C.
- **Fix:** a cave at 0x428AA6 keeps the first 10. Officers 11+ get variant 0, which every reader already treats as the default (`src/game/ps2content.cpp`, C-NAMEDCAP).
- **How it was found:** hardware write breakpoints on the list header (see §7.3).
- **Status:** Confirmed (PS2 Guan Du with Lu Bu).
- **Note:** SM5MOD widens the array to 42 slots instead. That would give every officer a variant, but it also replaces our cave.

### 3.9 Raised id limits for added content

- **Problem:** adding rows, scenarios, battles or maps beyond the stock counts.
- **Fix:** the overhaul's "one id rule":
  - each id kind has a sentinel that stock uses as "none" (Musou row 0x11, scenario 0x32, battle 0x18, map 0x17);
  - new ids go above the sentinel, so existing saves keep their meaning;
  - bounded loops are raised, and tables are relocated to larger copies;
  - progress for the new ids is kept in a side file `save_ps2.dat`, so `save.dat` stays readable by an unmodified game.
- **More:** `docs/re/engine_extension.md` §1 (design) and §2 (the 87-site patch list).
- **Finding it elsewhere:** the same approach should work for any game whose limits are compile-time counts. The hard part is the inventory of every reader.

### 3.10 A sound that does not load crashes the battle

`FUN_00598910` (called by the battle's loading, `FUN_00409C20`, in the background) loads the general sounds (bank 12), one voice bank per voice group of the battle's units (`FUN_00598A70`), and the stage's sounds (`FUN_0059A010`, `[battle sound]+0x98`). Every step runs only after a good one, and nobody reads the result. The first frame of the battle then reads the stage sounds: null read at `0x59A61D`. Seen on 2026-12-13 (new maps) and 2026-12-25 (Orochi, first battle after his new voice was installed).

- **The cause of the second crash is not proven.** Offline, the game's own code loads every battle with every added officer and the installed files (`tests/battle_sound_test.cpp`, 315 battles in a row). So it needs something that happens only in the running game.
- **Suspect 1: the loader is told to stop.** One loader serves battles and spoken lines. `FUN_0059F160` stops a line that is still being loaded and calls `FUN_00402AB0` without asking whose work the loader does. After that every read fails.
- **Suspect 2: the sound memory.** The pool has 48.5 MB. The banks of the added officers go to port 5, which is never emptied: up to 41 MB with four of them, music and streams not counted.

**Fix** (`src/game/battle_sound.cpp`): every step runs. A bank that fails is logged with the reason (readable or not, loader told to stop, largest free block, loaded banks), tried again at once, and once more at the start of the battle (`0x40A65D`). Stage sounds that fail become the empty two-set form. A spoken line no longer stops the loading of a battle, and the log names whoever else does (`0x402AB0`). The added officers' banks are closed at the end of a battle (`0x40A18A`).

---

### 3.11 A log line stops the game while the drive does not answer

- **Seen:** 2026-12-25 06:30:27, a battle stood still for 11.3 s. The frame's own times: `log 11269.05 ms (4)`, 1.4 ms of it on the CPU. Two lines waited 7.4 and 3.8 s; another thread waited 3.8 s for the same lock.
- **Cause:** `LOG()` wrote and flushed the file on the thread that called it, mostly the drawing thread. Why the drive did not answer is **not known**. Test jobs were reading and writing on the same drive (an NVMe SSD), and Windows had logged two resets of it in the two days before, but none at that moment. No debug viewer was open afterwards, so the debug output call is an unlikely cause.
- **Fix** (`src/core/log.cpp`): a line only goes into a queue, and a thread of its own writes the file. The crash logger writes the waiting lines itself (`Flush`, at most 2 s), and so does the end of the process (`Finish`). At most 4 MB wait. A write of 100 ms or more is named: "log: the drive took N ms". The debug output is only used with a debugger.
- **Limits:** the game's own reads from that drive still wait when it does not answer.
- **Test:** `tests/log_test.cpp`: a pipe nobody reads stands for the drive. 8,000 lines from four threads, slowest call 0.2 ms, every line there and in order afterwards; a crash and an end of the process lose no line.

### 3.12 A battle's scene memory is too small for full movesets

- **Seen:** 2026-12-26, Wu Zhang as Lu Bu with eight added movesets on: crash while loading, null read at `0x509BCD`.
- **Cause:** a battle's 3D scene (bodies, motion sets, objects) lives in one block of 95 MB, cut from the game's main memory (`0x409988`: `mov eax,0x5F00000`). A battle loads the motion sets of all its units, up to 30 (`FUN_004F0210`). The game's officers have 0 to 4 MB each because most share the common clips; an added moveset is complete and has 8 to 11 MB. That battle needs 47 MB with the game's sets and 74 MB with the eight. The block was full in the 21st of 27 sets (Guan Ping's, read from the crash dump). The clip reader `FUN_00664AA0` then returns null, and `FUN_00509B60` uses it unasked. The main memory had 118 MB free at that moment.
- **Fix** (`src/game/battle_memory.cpp`): the block grows by up to 64 MB, by what the main memory can spare (40 MB stay for what a battle takes afterwards), never below the stock size. A clip that still finds no memory is left out and logged. The game then handles it like a clip the set does not have (`FUN_0050A960`: the common clip of that action, else the first one of the set). The log names the size, what the motion sets took and what is left.
- **Test:** `tests/battle_memory_test.cpp` with the list of `tools/motion_memory.py --list`: the game's own memory and clip code. In the stock block the crash's battle runs full in the same set; in the larger one 64 battles with every moveset on and the two largest added officers as players lose nothing and keep at least 37 MB.
- **For new movesets:** run `tools/motion_memory.py` again; the table shows the most crowded battles (70.7 MB with all sixteen sets, plus 20 MB for two players; it was 75 with eleven of them before the motion files became half as large, docs/formats/g1a.md 5). With `--that-day` the test's replay of the crash gets the files of that day (`A:/dw6_work/crash/that_day`). The 13 sets of soldiers in it are taken from that one battle. Rule: what a battle needs beyond the game's own sets, players included, must stay below the 64 MB that were added; the tool says so (46.9 MB with all sixteen).
- **Not yet seen in the game.** The lines "battle memory:" in the log give the real numbers.

## 4. Rendering performance

### 4.1 Dynamic buffers locked with flags 0

- **Problem:** about 2.5-3 ms per frame lost waiting on the GPU, even at low load.
- **Cause:** three of the game's lock sites lock a `D3DUSAGE_DYNAMIC` vertex or index buffer with flags 0, so the driver waits until the GPU is done with the whole buffer:
  - `KsgDX9Device::LockBatchBuffers` (`FUN_00623910`) appends to the free tail of the batch VB (1024 × 28 bytes, call at 0x62396A) and IB (1536 × 2 bytes, call at 0x6239D0). The wrap path already uses DISCARD and resets the counts.
  - The effect VB ring (`FUN_0062EFB0`, call at 0x62F34F) refills a slot from vertex 0 on each lock.
- **Fix** (`src/gfx/d3d9_hooks.cpp`):
  - The buffer Lock implementations are detoured, and each call site is known by its return address.
  - Tail appends get NOOVERWRITE: the tail has not been drawn since the last DISCARD.
  - Ring refills get DISCARD.
  - Only flags 0 on a DYNAMIC buffer (checked with GetDesc) are changed.
  - An append below the previous one (meaning the tail had been drawn) keeps flags 0 and is counted in the log.
  - `[Display] fast_buffer_locks`, on by default, live.
- **Finding it elsewhere:** hook `IDirect3DVertexBuffer9::Lock` and `IDirect3DIndexBuffer9::Lock`, log the return address, flags and buffer usage per call, and look for DYNAMIC buffers locked thousands of times with flags 0. The batching device class is likely shared across Koei's D3D9 games of that era.
- **Status:** Confirmed. Battle A/B:
  - lock wait: 2.5-2.9 → 0.03-0.04 ms per frame;
  - busy time p50: 6.6-7.5 → 2.9-4.6 ms;
  - about 60k locks changed per 10 s, no artefacts.

### 4.2 Post AA ran on off-screen composites

- **Problem:** hitches in some battles with AA on.
- **Cause:** some battles also run the final composite shader into a quarter-size target (for example 962×542 at 4K), often every few frames. Filtering those resized the frame copy and both SMAA targets on every switch (three 4K render targets released and recreated), and left the real frame without AA.
- **Fix:** only a composite into a target the size of the back buffer counts as the frame (`src/gfx/post_aa.cpp`).
- **Lesson for a port:** when hooking "the final pass", check the render target size, not only the shader.
- **Status:** Confirmed (frame-time log).

### 4.3 Texture loads off the render thread

- **Problem:** several milliseconds of hitch per replacement texture read in battle.
- **Fix:** replacement textures are read by a background thread, as soon as the game's fill is hashed. In battle, a bind whose file is not read yet shows the stock texture for those frames instead of reading on the render thread (`src/gfx/texture_replace.cpp`).
- **Status:** Built and in use on the author's machine; no separate measurement recorded.

### 4.4 HDR add-on copies unfinished frames

- **Problem:** at 116-120 fps with HDR the camera judders as if at 60 fps, while every CPU-side number says 116 even frames.
- **Cause:** the RenoDX add-on hands each D3D9 frame to its D3D11 swap chain (StretchRect into a shared texture, a flush, then a D3D11 copy) with no GPU synchronisation. When the D3D11 copy runs before the D3D9 frame is finished, the previous image is shown again, and the next one is skipped. The game's own buffer waits (§4.1) used to hold the CPU back enough to hide this: removing them made it happen on most frames (650-1,040 of 1,160 per 10 s).
- **Fix:** `[Display] hdr_sync_handoff=1` (the default): at the add-on's D3D11 present event, an EVENT query issued after the StretchRect is polled until the GPU has finished, with a timeout that switches the wait off if the GPU never answers (`src/gfx/d3d9_hooks.cpp`).
- **Finding it elsewhere:** any D3D9 game run through a D3D9-to-D3D11 proxy (RenoDX, some upscalers). Log an EVENT query's state at the proxy's copy; count the frames not finished.
- **Status:** Confirmed: 0 unfinished frames, the wait costs p50 0.5-0.8 / p99 1.5-2 ms, and the judder is gone.

### 4.5 Double present with the HDR add-on

- **Cause:** with the RenoDX add-on, a frame is presented twice on the same window: the add-on's D3D11 swap chain (shown), then the game's own D3D9 present, whose image is never shown.
- **Fix:** `[Display] hdr_single_present=1` (the default; ini only) skips the second present when the D3D11 swap chain has presented since the last call (`src/gfx/d3d9_hooks.cpp`).
- **Status:** On by default; no separate A/B recorded.

---

## 5. Rendering quality

### 5.1 GPU auto-detect only knows 2008 cards

- **Problem:** on a modern GPU the first run picks MEDIUM, and the DEFAULT button's "HIGH" turns textures, shadows and shaders down.
- **Cause:** `FUN_0060D000` matches the adapter name against a 2008 list. It returns 0 for a known high-end card (GeForce 7800-9900), 1 for mid-range and 2 for anything unknown. Class 2 gets MEDIUM, and its "HIGH" preset tables are the low ones (`FUN_005C5570`).
- **Fix** (`src/game/quality.cpp`):
  - class 2 becomes class 0;
  - the first Graphics page's DEFAULT sets resolution index 0 (Native) instead of 2 (`mov ecx,2` at 0x5C537D / 0x5C546E);
  - texture filter defaults to HIGH (`push 2` at 0x5C554B);
  - existing saves are not touched.
- **Finding it elsewhere:** search the strings for "GeForce", "Radeon" or a card name. The function that compares against them returns a quality class.
- **Status:** Confirmed.

### 5.2 Resolution list

- **Cause:** the game has 11 hard-coded 2008 modes in fixed slots (cfg +0x241 u8[11], +0x24C u32[11], +0x278 u32[11]; the getters bound the index with `cmp 0xa`).
- **Fix:** a curated modern list in the same 11 slots. Slot 0 is the exact desktop size. Modes above the monitor's are allowed and downsampled, which is free supersampling (`src/game/resolution.cpp`).
- **Also:** the process declares itself per-monitor DPI aware before the game creates its window, so on a 150% desktop "Native" is really native (`src/core/dllmain.cpp`). Any old game needs this.
- **Status:** Confirmed.

### 5.3 Any aspect ratio, FOV and HUD fit

- **Cause:** the game builds its 2D canvas from a "view height" that is always the 16:9 height. Taller screens get letterboxed, and wider modes are never offered.
- **Fix** (`src/game/aspect.cpp`, a port of DW6_ARFix):
  - the view height reports the full back-buffer height;
  - the projection gets the real aspect, with Hor+ on wide screens and a taller vertical FOV on screens narrower than 16:9;
  - HUD sprites, quads, lines and clip rects are scaled about the centre to keep a 16:9 frame;
  - the world HUD markers get the inverse fit, so they still sit over their units;
  - movies keep 16:9.
- **More:** `docs/re/aspect_ratio.md`.
- **Status:** Confirmed (ultrawide).

### 5.4 Window and present parameters

- **Fix** (`src/gfx/d3d9_hooks.cpp`):
  - The game's Direct3DCreate9 import is patched, so whatever d3d9.dll is loaded (the system one, or ReShade) sits below the overhaul and sees the adjusted parameters.
  - A borderless window is centred on the monitor at the back buffer's shape.
  - V-Sync is a setting.
  - Anisotropic filtering is forced at 16x in the sampler states.
- **Finding:** MSAA cannot reach the scene. The game asks for `MultiSampleType 0`, and with lighting on it draws the 3D scene into non-multisampled texture targets, so back-buffer MSAA would only cover the HUD (`docs/re/antialiasing.md` §1). Hence the post AA in §5.8.
- **Status:** Confirmed (borderless, AF).

### 5.5 Shadow map size

- **Cause:** the battle shadow map is a fixed 1024×1024 target covering the whole visible battlefield. There are four size immediates in `FUN_0040EE60`:
  - 0x40F008 / 0x40F00D `push 0x400` for the colour target (`FUN_006257C0`);
  - 0x40F039 `push 0x400` and 0x40F03E `mov edx,0x400` for the depth target (`FUN_00624E10`).
- **Fix:** 1024 × `shadow_scale` (2048 to 8192; `src/game/quality.cpp`).
- **Finding it elsewhere:** a pair of `push 0x400` (or 0x200) just before a render-target create and a depth-stencil create in the shadow setup.
- **Status:** Untested as a separate check (shipped at 4096).

### 5.6 Shimmering shadow edges (LiSPSM)

- **Cause:** the shadow mapper `ksg2::CLSPShadowMapper` (vtable 0x6E7608) is a light-space perspective shadow map. Every frame it re-fits a warped light frustum to the camera with no rounding, so the texel grid swims whenever the camera moves.
- **Fix** (`src/game/shadow_stable.cpp`, `shadow_stable`, off by default):
  - the LiSPSM gate threshold (+0x4C0, stock 0.99) is set to 0, so the game's own uniform path is used (axes fixed in the world);
  - the final light matrix's x/y extent is quantised, and its centre is snapped to whole texels;
  - depth is left as the game fitted it.
- **More:** `docs/re/antialiasing.md` §4.
- **Finding it elsewhere:** the RTTI name `CLSPShadowMapper`.
- **Status:** Untested.

### 5.7 Draw distance, LOD and crowd pop-in

- **Cause:** the pop-in comes from short exe constants, not from map data (`docs/re/draw_distance.md` §0). Some constants are shared by dozens of readers: 0x7248F8 has 93 and 0x715AF4 has 92. Changing the .rdata value would change unrelated code, so each patched instruction's disp32 is pointed at a value owned by the DLL instead.
- **Fix** (`src/game/draw_distance.cpp`):

  | What | Where | Change |
  |---|---|---|
  | Stage props | written once per stage load by `FUN_00490280`; the call at 0x4905E6 goes through a thunk | distances rewritten (High / Ultra) |
  | "More than 20 visible" shortcut | `FUN_00508710`, 0x508776 | `jbe` → `jmp`; this shortcut sent every 2-LOD soldier to its low model |
  | Crowd LOD penalties | `FUN_00508710` | 0 |
  | Character LOD distances | `FUN_00508630` | 1,000 / 2,000 → 2,000 / 4,000 or 4,000 / 8,000 |
  | Character culling | 0x4E9C41 (units), 0x4D6D57 (squads) | 10,000 → 15,000 / 20,000 |
  | Fog end distances | table 0x7174BC | `fog_scale` |
  | Squad spawn radius | 0x52FD6D | thunk in place; the raise is off, because the 150-soldier pool (fixed) was full |
  | Soldier pool policy | spawn manager | squad leaders get a reserve of free ids, evictions take the farthest non-leader of a category over its quota |

- **Status:** partly confirmed: Ultra and the fog scale look better. The crowd pool limits pop-in, and the 150 soldiers cannot be raised.

### 5.8 Post-process anti-aliasing

- **Fix** (`src/gfx/post_aa.cpp`):
  - The game ends its 3D frame with one of four final composite pixel shaders, recognised at CreatePixelShader by the CRC32 of their bytecode (the hash RenoDX uses).
  - Right after that draw, the frame is copied and filtered with FXAA or SMAA 1x, before the HUD is drawn, so text stays sharp.
- **Finding it elsewhere:** dump the pixel shaders and find the one that writes the back buffer before the 2D pass.
- **Status:** FXAA Confirmed, SMAA Untested.

### 5.9 Bloom overdrive and HDR

- **Finding:**
  - The PC renderer is 8-bit LDR, with a bloom and star chain (`ksg2::CDX9PostEffectBloomStar`).
  - The four "HDRLighting" tonemap shaders in the exe are dead code: no code or data reaches them.
  - The live end of the frame is the composite in §5.8.
  - When an HDR add-on upgrades the targets to floating point, the bright pass sees values above 1.0 and the bloom is 2-5× too strong.
- **Fix:**
  - The bright-pass shader (CRC 0x8E2D6485) is replaced with one that clamps its input as the 8-bit target did. This applies with HDR on or off.
  - Bloom strength and threshold are settings.
  - With HDR on, only the scene's own overrange is carried above white (`src/hdr/`, `docs/re/lighting.md` §9).
- **Status:** HDR Confirmed; the bloom tuning is open.

### 5.10 Movie upscaling

- **Cause:** the movie player draws each decoded frame as one sprite quad, stretched bilinearly (`FUN_006230E0` → the quad routine at 0x6231C1, the only movie draw).
- **Fix:** that call is redirected to an FSR 1 pass (EASU upscale, then RCAS sharpen), with a fallback to the stock draw on any failure (`src/gfx/movie_filter.cpp`). Movie files can also be replaced: the call at 0x62329B opens `mods\movie\<name>.mp4` in our own player, or else `mods\movie\<name>.wmv` in the game's (`src/game/movies.cpp`, `docs/re/movies.md` §6).
- **Status:** Untested (the Tong Gate flood movie plays through the override path).

---

## 6. Input

- **Controllers:** the `dinput8.dll` proxy wraps `IDirectInput8A`, so the game sees SDL3 virtual pads instead of raw DirectInput devices. Any modern pad then works, with an Xbox-style layout (`src/input/`).
- **Console button layout:** PC ships KOEI's Japanese layout: A is Musou and B is Jump, and menus confirm with whatever is bound to Musou.
  - The pad poll `FUN_00616A50` turns bound actions into menu bits (Jump → bit 2, Musou → bit 3).
  - The overhaul swaps A and B at the pad, and swaps the two menu bits back, so A is Jump in battle and still confirms in menus. Bindings and the save are untouched (`src/game/controls.cpp`).
- **Right stick:** the poll writes a second stick per player (0x75BF08 / 0x75BF10) that the Xbox 360 profile leaves unbound. The pad's right stick is written there, so the pause map rotates and zooms with it.
- **ReShade menu on non-Xbox pads:** ReShade navigates with XInput slot 0 only. The overhaul detours `XInputGetState` in `xinput9_1_0.dll` to show the SDL pad as an Xbox pad. A real XInput pad always wins (`src/input/xinput_bridge.cpp`).
- **Status:** Confirmed.

---

## 7. Diagnostics worth porting first

These made most of the fixes above possible. Port them before any fix.

### 7.1 Fault logger

A first-chance exception handler writes the faulting address, the registers and the likely return addresses on the stack to the log. It never handles the exception (`EXCEPTION_CONTINUE_SEARCH`), so the game's own SEH is unchanged (`src/core/crash.cpp`). Every crash report then names its own cause.

### 7.2 Frame-time log

The log gets one block every 10 s (`src/core/pacing.cpp`, `[Debug] frame_stats`):
- frame time percentiles per screen (battle, pause, preparation);
- render-thread time inside the hooked calls (buffer locks by caller, texture creation, shader creation);
- GPU timestamps;
- the worst frame.

The list can be extended with `pacing::AddExtraReport`, for example the game arena's free bytes (§2.4) or the main thread's core (§1.2). Every performance fix here was measured with it, as an on/off A/B in the same battle.

### 7.3 Hardware write breakpoints

To find who corrupts a value, set DR0-DR3 on every thread of the process (`SetThreadContext`) when the owning object is created. Then log the writer's address from a vectored exception handler (`src/game/unitlist_watch.cpp`, `[Debug] watch_unit_list`). This named the overflow in §3.8 in one run.

---

## 8. Considered and not adopted

| Change (source) | Why not |
|---|---|
| Water reflection colour and clip-plane fix (SM5MOD) | No visible problem on our build (He Fei moat checked, 2026-12-23). The Tong Gate flood's reflection plane may need its own fix later. |
| 35-map weather table (SM5MOD) | Already covered by the map extension (§3.7). Their values for maps 23+ are wrong for our maps. |
| 42-slot officer variant table (SM5MOD) | Our cap (§3.8) removes the crash. Theirs would replace that cave, and it uses `id <= 41` where stock uses `<= 40`. |
| Lockless D3D9 draw calls (SM5MOD) | Writes d3d9.dll internals; too fragile. |
| SSE2 matrix and shadow kernels (SM5MOD) | Small gain, and they patch the functions frame interpolation hooks. |
| D3DX constant-table fast path, filter-mode memo (SM5MOD) | Possible later; small gain. |
| Guard captain tower spawn (SM5MOD) | Possible later. |
| V-Sync byte patch (SM5MOD) | The overhaul owns presentation (§5.4). |
| Mix balance and SFX changes (SM5MOD audio) | The BGM slider covers the mix. Their voice routing reads the BIN directly, which bypasses loose files and would break the PS2 and Japanese voices (`docs/re/sm5mod_audio.md`). |
| Raising the 150-soldier pool | The pool is fixed inside the battle state. The spawn policy (§5.7) works within it. |

---

## 9. Porting checklist for another game

1. **Loader and safety net first:**
   - a `dinput8.dll` (or `d3d9.dll` / `xinput1_3.dll`) proxy;
   - a build check and per-site byte checks;
   - the fault logger (§7.1);
   - the frame-time log (§7.2).
2. **Cheap fixes, by import and constant search** (they need no deep RE):
   - SetThreadAffinityMask from the limiter (§1.2);
   - Sleep in the archive read loop (§2.1);
   - the Large Address Aware bit (§2.3);
   - DPI awareness (§5.2);
   - the GPU name list (§5.1);
   - the dynamic buffer lock flags (§4.1), logged by return address first.
3. **Then:**
   - the resolution table and aspect ratio;
   - the shadow map size;
   - draw distance constants, with the shared-constant rule (§5.7) and a check of the per-frame arenas they feed (§2.5).
4. **Last**, the fixed-step loop and interpolation (§1.1). It is the most valuable change and by far the biggest. Do it only with the frame-time log in place.
5. **Per-map and per-id tables (§3.7, §3.9)** matter only if you add content.

For each step, make one change per test and do an on/off A/B in the same scene. Keep each guard's log line, so you can tell whether the bug happens in your game at all.
