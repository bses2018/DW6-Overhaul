# Musou Mode select screen: 7 stories per kingdom

Status: design A is implemented (`src/game/ps2content.cpp`: `SelBuildPost`,
`SelStep`, `SelTick`, `Thunk_Sel*`; logic in `src/game/sel_wheel.h`). It is
built, and the logic passes the host random walk (`tests/sel_wheel_test.cpp`).
It is **not yet run in game**: see §7, which needs `ps2_content=3` and,
until the scenarios exist, `ps2_select_all=1`. Every VA and original byte
below was read from `DW6 PC/DW6_WIN.exe` (objdump of the whole `.text` plus
`tools/re/pe_read.py`).

Re-checked while implementing:

- The three call sites and the four disp32 operands match.
- FUN_005a3e80 computes EAX = (2·row+2)·16 at 0x5A3EC0/0x5A3EE5, and prim 3
  reuses the pointer from 0x5A401C.
- A whole-image scan for dwords in [0x712000, 0x7122A0) finds exactly the four
  relocated operands, plus 0x5A2F9E and 0x5A3B9A.

Related: `engine_extension.md` §1.11 (phase 1 select design), §2 (patch table),
`src/game/ps2content.cpp` (`SelBuildPost`, `kSites`, `kDeferredSites`).

## 0. Summary

- **The "column" is a ring.** The code draws a horizontal ellipse, not a
  vertical column: x radius 288, y radius 64, centred on (640, 360).
  Each kingdom's stories sit on it and rotate. All n entries of the selected kingdom are drawn at once,
  spaced 2π/n apart. Up/down rotate the ring over 14 frames. It is not a list
  and has no window edge.
- **Five is a hard limit in three places:**
  - the in-object row array `+0x54[4][5]`;
  - the stack records of the ring layout (5 × 12 bytes exactly fill the frame
    of FUN_005a40c0);
  - the five widget slots at `+0x74B4` (5 × 0xD0, followed directly by
    another prim and the ring state).
- **Recommendation: design A, reformulated as a "5 visible of m" ring.**
  - The ring keeps 5 physical positions. The DLL holds each kingdom's full list
    (m ≤ 7). On every step it rewrites the one physical slot that is passing
    the back of the ring.
  - It needs two call-site redirects and one per-frame post-call. All vanilla
    readers keep seeing valid row ids, and no draw code changes.
- **A required fix, whichever design is used, and also for phase 1 as it is
  today.** The ring's story art uses two per-row tables that are not
  relocated. Each row has a 1024² and a 512² texture, drawn as a square of up
  to 1024 px. The tables are:
  - sprite descriptors at 0x712008/0x712018, indexed `2*row+1` and `2*row+2`;
  - an anchor float at 0x712258, indexed by row.

  For rows 17-23 both tables read garbage. The pack has about 37 textures, and
  rows 20-23 yield these texture indices into it:
  - row 20: 1280;
  - row 21: 680 and 200;
  - row 22: 316 and 200;
  - row 23: 192 and 192.
  FUN_00566a20 loads them with no bounds check (`mov edx,[esi+edx*4]` at
  0x566A33), so a garbage texture pointer ends up in a prim, which is a likely
  crash. Rows 18-19 get texture 0 with UVs divided by 0, and the anchor values
  4000.0 and 1000.0 push the art off-screen. §1.11's statement that "row ids
  18-23 then flow through the vanilla readers" is therefore wrong for the
  ring. See R-WHEEL_ART and R-WHEEL_W in §3.

## 1. The screen

- **Class:** vtable 0x7221A0 (Ghidra calls it `CCamSelRoutine`). Methods:

  | Slot | Function | Role |
  |---|---|---|
  | 0 | 0x5A2AB0 | dtor |
  | 1 | 0x5A2E60 | init |
  | 2 | 0x5A3070 | term |
  | 3 | 0x5A30E0 | done? |
  | 4 | 0x5A3100 | update |
  | 5 | 0x5A3280 | draw |
  | 6 | 0x40D330 | |

  The next class's RTTI begins at slot 7.
- **Allocation:** 0x406C26-0x406C70, `mov esi,0x8AC0`, pool alloc, then
  `call 0x5A2910` (ctor). The object size is 0x8AC0.
- **Scope of fields:** every access to the ring fields (`+0x74AC..+0x7938`) is
  inside the class (0x5A2900-0x5A4CE0). A whole-exe scan found no outside
  user.

### 1.1 Fields

| Offset | Meaning | Set by |
|---|---|---|
| +0x0C | -> {last row, last tab} (in/out) | owner |
| +0x10 | texture pack, `FUN_00572d30(0x1D)`: BIN entry 0x1D, read synchronously at init | init 0x5A2E60 |
| +0x14 | BIN entry 0x1E buffer | init |
| +0x24 | phase: 0 intro, 1 ring input, 2 tab panel, 3 leaving, 4 done | update |
| +0x2C | column count | build |
| +0x30[4] | entries per column (n) | build |
| +0x40 / +0xA4[] | tab count and tab list | build |
| +0x44[4] | kingdom per column | build |
| +0x54[4][5] | row id per column and slot (0x11 = empty) | build |
| +0xB8 | selected column | build, left/right |
| +0xBC[4] | selected slot per column | build, up/down |
| +0xCC | selected tab | build, tab panel |
| +0x74AC | row in front (drives info panel, art 0x7135C8, cleared mark) | 0x5A3680, each idle frame |
| +0x74B0 | info panel state (0xB = hidden when row is empty) | 0x5A3692 |
| +0x74B4 | 5 ring widgets × 0xD0 (each = 4 CPrimSprt × 0x34) | ctor 0x5A2A40 |
| +0x78C4 | overlay quad prim (pack texture 0x24), 0x60 bytes, up to +0x7924 | ctor; FUN_005a40c0 |
| +0x7924 | ring state: 0 column intro, 2 idle, 10 rotating, 0xB off | see below |
| +0x7928 | animation frame counter (0..14) | FUN_005a3e10 |
| +0x792C | column shown on the ring | FUN_005a3d70, 0x5A35DC |
| +0x7930 | slot in front (lags +0xBC until a rotation ends) | FUN_005a3d70, 0x5A3E5B |
| +0x7934 | target slot of the running rotation | FUN_005a3da0 |
| +0x7938 | rotation direction: 1 = to slot+1, 0 = to slot-1 | FUN_005a3da0 |

### 1.2 Input (FUN_005a3630, phase 1)

- **Gate.** Input runs only when `+0x7DBC == 2` and `+0x7924 == 2` (ring
  idle), checked at 0x5A364B and 0x5A3657. Steps therefore cannot overlap: a
  new step is accepted only after the previous 14-frame rotation has finished.
- **Every idle frame.** `row = rows[col][sel[col]]` (0x5A3663, C-SELREAD1),
  then `+0x74AC = row` and `+0x74B0 = row >= 0x11 ? 0xB : 2`.
- **Pad bits.** Pressed bits are at 0x75BEF8; repeat/held bits are at
  0x75BEE8. 0x800/0x1000 are up/down, 0x2000/0x4000 left/right
  (`music_menu.md`, section 3.1).
  - `0x75BEF8 & 8` confirms: it opens the tab panel (phase 2).
  - `& 4` cancels.
  - `0x75BEE8 & 0x800` / `& 0x1000`: column -1 / +1 mod column count. Then
    FUN_005a3d70(col, sel[col]) sets `+0x792C`, `+0x7930` and state 0, which
    replays the 14-frame intro fade for the new column.
  - `& 0x2000` (prev) and `& 0x4000` (next) need `n > 1`. They set
    `sel[col] = (sel ± 1) mod n`, then `call 0x5A3DA0` with **ECX = this,
    EDI = new slot**. The call sites are 0x5A38BA (prev) and 0x5A3925 (next).
- **FUN_005a3da0** (ECX = this, EDI = new slot, plain ret; clobbers EAX and
  EDX).
  - `+0x7934 = EDI`.
  - Direction: `+0x7938 = ((+0x7930 + 1) % n == EDI)`. When that is false it
    checks `-1` and sets 0.
  - Then `+0x7928 = 0` and `+0x7924 = 10`.
- **FUN_005a3e10** (EAX = this).
  - It is called once per frame from update at 0x5A31E2, with EAX = ESI =
    this.
  - States 0 and 10 add 1 to `+0x7928`.
  - When the counter reaches 14, state 0 becomes 2. State 10 also does
    `+0x7930 = +0x7934` first.
  - It then calls FUN_005a40c0(this).

### 1.3 Ring layout (FUN_005a40c0, runs in update, not in draw)

- **Frame.** `push ebp; mov ebp,esp; and esp,-8; sub esp,0x6C; push ebx/esi/edi`.
- **Inputs.** `n = +0x30[+0x792C]` and `s = +0x7930`.
- **Rotation offset.**
  - State 10: `o = (2π/n)·frame/14`. When `+0x7938 = 1` it becomes `2π − o`.
  - State 0: `o = 0`. The intro fade `F = sin(frame/14·π/2)`; otherwise
    `F = 1`.
- **Records** (12 bytes each at `[esp+0x3C]`): for `i = 0..n-1`, `{i, θ, cos θ}`
  with `θ = ((n − s + i) mod n)·2π/n + o`, wrapped into (−π, π]. The 5 records
  end at `esp+0x78` = 0x6C locals + 0xC pushes, which is exactly the top of the
  frame. A 6th record would overwrite the alignment pad, saved EBP and the
  return address.
- **Sort.** The records are sorted ascending by cos θ (far to near). The
  bubble sort is generic in n.
- **Widgets** (loop 0x5A4434-0x5A4633, bound `cmp eax,5` at 0x5A4628). Widget
  k is `+0x74B4 + k·0xD0`; EBX = `+0x74EC` is its prim 1 flag byte. It takes
  the k-th sorted record. When `k ≥ n`, all four prims get the hide bit
  (`or byte [..],0x80`).
- **Placement.** For a drawn record, with `f = (π − |θ|)/π` (1 = front, 0 = back):
  - `x = 640 + 288·sin θ` and `y = 360 + 64·cos θ − 32·sin θ`
    (0x410A50 = sin in xmm1->xmm0; 0x410BF0 = cos as x87).
  - Size: `1024·A·F`, with A = 0.4 + 0.25f (f ≤ 0.8), else 0.6 + 2(f − 0.8).
  - Alpha: `255·B·F`, with B = 0.4 + 0.2f/0.7 (f ≤ 0.7), else
    0.6 + 0.4(f − 0.7)/0.3.
  - Crossfade between the two texture layers: C = 0 (f ≤ 0.8), else
    (f − 0.8)/0.2.

  So the front entry is large at the bottom centre, ±72° sit left and right,
  and ±144° sit small (about 45% scale and alpha) at the top. **Nothing is
  ever invisible.** The back entries are drawn first, behind the others.
- **Row read.** 0x5A45D0-0x5A45DD (C-SELREAD3) reads `ECX = rows[col][rec.i]`.
  Then `call 0x5A3E80` with ECX = row, ESI = widget, EDI = this.
- **FUN_005a3e80** sets the 4 prims of the widget every frame:
  - anchor `x0 = x − W[row]·size`, with `W = float[17]` at 0x712258
    (read at 0x5A3E83);
  - prims 0 and 2 get sprite `D[2·row+2]`, and prims 1 and 3 (additive) get
    `D[2·row+1]`. `D` is the 16-byte descriptor table at 0x712018, read
    through `lea eax,[eax+0x712018]` at 0x5A3EF9 and 0x5A3FAC, and through
    `lea eax,[eax+0x712008]` at 0x5A401C.
  - Descriptor format: u16 pack texture index, u16, u16 u, v, w, h,
    texture w, texture h. Row r uses pack textures 2r+2 (1024²) and 2r+3
    (512²).
- **No per-row or per-slot caching.** Every widget field (texture pointer, UV,
  quad, alpha, hide bit) is rewritten each frame from the current row ids.
  Widgets are assigned by depth order, not by ring slot. The texture pack is
  loaded whole at init (BIN 0x1D). **Changing a row id in `+0x54` takes effect
  on the next frame, and nothing needs refreshing.**
- **Overlay.** After the loop, the overlay quad at +0x78C4 is filled. It does
  not depend on the row.

### 1.4 Draw and submission

- **Submission.** FUN_005a4990 (ECX = this; skipped when state is 0xB)
  submits one range, `[+0x74B4, +0x7924)`, to the 2D list (`DAT_0075c52c`,
  `{begin,end}` pairs).
- **Rendering.** FUN_00553f10 walks the prims by calling `vtable[1]`, which
  returns the next prim. That range covers the 20 widget prims plus the
  overlay.
- **Info panel.** FUN_005a49f0 / FUN_005a4c80 are driven only by `+0x74AC`.
  The cleared mark is at 0x5A4B68 (C-SELCLEARED) and the art (0x7135C8) at
  0x5A4B14 (R-STSEL_ART).

### 1.5 Every reader and writer of the row array `+0x54`

Whole-exe scan for `*4+0x54]` and for `[reg+0x54..0xA3]` in the class.
The other `*4+0x54]` hits are in other classes (0x52D856, 0x5D46B1, 0x5D46BD,
0x5D6769, 0x5D678F, 0x5D7447-0x5D7514) or are ESP-relative (0x5EE639-0x5EE92A,
0x67BC7C).

| VA | Bytes | Access | Notes |
|---|---|---|---|
| 0x5A333F | `8D 46 54` | write | build: fill each column with 0x11 (5 stores at 0x5A334A-0x5A3355) |
| 0x5A33C1 | `89 7C 96 54` | write | build: `rows[c][count[c]++] = r` |
| 0x5A33DB | `8D 6E 54` | read | build: find row 10 -> +0xB8, +0xBC (compare `83 3A 0A` at 0x5A33F0) |
| 0x5A3424 | `8D 5E 54` | read | build: find last row `*[+0xC]` -> +0xB8, +0xBC |
| 0x5A3674 | `8B 4C 8D 54` | read | C-SELREAD1: `rows[col][sel]` -> +0x74AC (idle frames) |
| 0x5A39C3 | `8B 44 8D 54` | read | C-SELREAD2: confirm -> `*[+0xC] = row` |
| 0x5A45DD | `8B 4C 97 54` | read | C-SELREAD3: ring layout, record index |

Per-slot state readers and writers:

From a grep of `+0xb8]` and `+0xbc]` over 0x5A2900-0x5A4CE0, plus the two
`[ecx+0x8C]` / `[edx+0x78]` aliases.

`+0xBC[col]` writers:

| VA | Bytes | Instruction | Role |
|---|---|---|---|
| 0x5A3361 | `89 6A 78` | `mov [edx+0x78],ebp` | build: zero (EDX = +0x44 + 4c) |
| 0x5A3407 | `89 81 8C 00 00 00` | `mov [ecx+0x8c],eax` | build: row 10 slot (ECX = +0x30 + 4c) |
| 0x5A3456 | `89 81 8C 00 00 00` | `mov [ecx+0x8c],eax` | build: last-pick slot |
| 0x5A38A4 | `89 94 8D BC 00 00 00` | `mov [ebp+ecx*4+0xbc],edx` | prev |
| 0x5A390F | `89 94 8D BC 00 00 00` | `mov [ebp+ecx*4+0xbc],edx` | next |

`+0xBC[col]` readers:

| VA | Bytes | Role |
|---|---|---|
| 0x5A35CC | `8B 8C 87 BC 00 00 00` | intro: -> +0x7930 |
| 0x5A366C | `03 8C 85 BC 00 00 00` | C-SELREAD1 |
| 0x5A37D6 | `8B 84 8D BC 00 00 00` | column -1: arg to FUN_005a3d70 |
| 0x5A383E | `8B 94 8D BC 00 00 00` | column +1: arg to FUN_005a3d70 |
| 0x5A3893 / 0x5A38B1 | `8B 84 8D BC 00 00 00` / `8B BC 8D BC 00 00 00` | prev |
| 0x5A38FD / 0x5A391C | `8B 84 8D BC 00 00 00` / `8B BC 95 BC 00 00 00` | next |
| 0x5A39BC | `03 8C 85 BC 00 00 00` | C-SELREAD2 |

`+0xB8`:

- writers: 0x5A3334 (`89 AE B8 00 00 00`, build zero), 0x5A3401 and 0x5A3450
  (`89 BE B8 00 00 00`, build), 0x5A37C5 and 0x5A382D
  (`89 95 B8 00 00 00`, column -1/+1);
- readers: 0x5A359E, 0x5A35C6, 0x5A3663, 0x5A37AE, 0x5A37D0, 0x5A3816,
  0x5A3838, 0x5A3889, 0x5A38AB, 0x5A38F7, 0x5A3916 and 0x5A39AA.

`+0x7930`:

- written at 0x5A35E6 (intro, from +0xBC), 0x5A3D7C (FUN_005a3d70, from its
  stack argument) and 0x5A3E5B (end of rotation);
- read at 0x5A3DA7 and 0x5A41D0.
- Widgets: ctor 0x5A2A51 (5 × 0xD0), dtor 0x5A2DD7, layout 0x5A442A and
  FUN_005a3e80, submission 0x5A4990.

## 2. The two designs

### 2.1 Design A: a "5 visible of m" ring (recommended)

- **Layout stays vanilla.** Keep `n = +0x30[col] = 5` for a kingdom with
  m = 6 or 7 stories. The ring keeps 5 physical slots, and `+0xBC` cycles
  0-4.
- **DLL state.** Per column: `list[7]`, `m`, the logical index `p` of the
  front story, and the physical front slot `s` it expects.
- **Invariant (idle):** `rows[col][(s+d) mod 5] = list[(p+d) mod m]` for
  d = −2..2. This shows the front story, its two neighbours on each side, and
  hides `m − 5` stories.
- **On next:** `s' = s+1` and `p' = p+1`. Slots s'-2..s'+1 already hold the
  correct stories (see the invariant). Only slot `(s'+2) mod 5`, which held
  `list[p−2]`, must become `list[(p'+2) mod m]`. On prev it is the mirror
  case: slot `(s'−2) mod 5` gets `list[(p'−2) mod m]`.
- **Where the slot is.** Hand-stepping the formula in §1.3 for next: that slot
  has record index `s+3`, so `θ = 216° → −144°`, and the offset is `2π − o`, so
  `θ = −144° − 72°·t`. At frame 7 (t = 0.5) it is exactly at 180°: the top
  centre, smallest (scale 0.4, alpha 0.4), drawn first. The two front entries
  at ±36° (scale 0.6, about 614 px wide, x = 640 ± 169) overlap it. Prev is
  the mirror image: `+144° + 72°·t`.
- **When to write it.** Writing it at frame 7 instead of at the key press
  hides the swap as well as this ring allows. Nothing in the ring is ever
  fully transparent, so whether the swap is noticeable has to be judged in
  game (§7).
- **Wrap-around is free.** The ring is circular, and `p` wraps mod m, so going
  past the last story leads back to the first, as in vanilla.
- **Why it works.** Every vanilla reader keeps seeing valid ids:
  - C-SELREAD1 and C-SELREAD2 read `rows[col][sel]`, and sel is never the slot
    being rewritten;
  - C-SELREAD3 reads every slot each frame, so the new id simply appears;
  - FUN_005a3da0's direction test uses n = 5.

  C-SELREAD1/2/3 are not needed.

### 2.2 Design B: a real 7-slot ring (not recommended)

It works in principle, and the n-generic code (input modulo, FUN_005a3da0,
angle and sort) already handles n = 7. It needs the following changes. Bytes
were checked for the first few:

| # | Site | Original | Change |
|---|---|---|---|
| 1 | 0x5A40C6 | `83 EC 6C 53 56` | cave: `sub esp,0x84` (needs imm32; `83 EC` imm8 max 0x7C = 6 records) ; push ebx ; push esi ; jmp 0x5A40CB |
| 2 | 0x5A4628 | `83 F8 05` | `83 F8 07` |
| 3 | 0x5A442A | `8D 9E EC 74 00 00` | `mov ebx, g_slots+0x38` (`BB imm32 90`) |
| 4 | DLL | — | 7 × 0xD0 widget block; construct 28 CPrimSprt (per element: `ecx=elem; call 0x5A2D50`) and destroy (`call 0x5A2D70`) with the screen; hook term/dtor |
| 5 | 0x5A4990 | `83 B9 24 79 00 00 0B 74 48 A1` | replace FUN_005a4990: submit `[g_slots, g_slots+7*0xD0)` then `[this+0x78C4, this+0x7924)` |
| 6 | 0x5A3663 / 0x5A39B9 / 0x5A45D0 | C-SELREAD1/2/3 (§2 of engine_extension) | read the DLL `[4][7]` |
| 7 | build | — | post-hook writes the DLL `[4][7]` and counts up to 7 |
| 8 | art | — | R-WHEEL_ART / R-WHEEL_W (§3), required in both designs |

Reasons to prefer A:

- B has 7+ sites, including one cave in a 2 KB SSE function's prologue, and it
  puts engine prim objects in DLL memory (with their own lifetime and
  draw-list range).
- The vanilla widgets would stay in the object unused.
- B fails hard (stack smash, dangling prims) if any piece is wrong.

What B gives, and A does not, is all 7 portraits on screen at 51.4° spacing.
That is a busier ring; whether the PS2 shows it that way was not checked.

## 3. Recommended patch list (design A)

All sites are on the game thread (update), and the registers listed are live
at the site. Kinds follow `ps2content.cpp`: `kCall` = E8 rel32 redirect, and
RELOC = disp32 -> DLL table with the same offset.

| Id | VA | Original bytes | Kind | New behaviour | Live registers |
|---|---|---|---|---|---|
| K-SELPREV | 0x5A38BA | `E8 E1 04 00 00` (call 0x5A3DA0) | kCall | thunk: `pushad; push 0 (dir prev); push edi; push ecx; call SelStep; add esp,12; popad; jmp 0x5A3DA0` | ECX = EBP = this, EDI = new slot (already stored in +0xBC[col]), +0x7930 = old slot; callee clobbers EAX/EDX only |
| K-SELNEXT | 0x5A3925 | `E8 76 04 00 00` (call 0x5A3DA0) | kCall | same with `push 1` | ECX = EBP = this, EDI = new slot, EDX = col |
| K-SELTICK | 0x5A31E2 | `E8 29 0C 00 00` (call 0x5A3E10) | kCall | thunk: `call 0x5A3E10; pushad; push esi; call SelTick; add esp,4; popad; ret` | EAX = ESI = this; caller uses ESI afterwards (0x5A31E7) |
| D-SELBUILD | 0x5A3320 | `83 EC 0C 53 55 57` | detour (exists) | new `SelBuildPost`, see §4 | ESI = this, plain ret |
| R-WHEEL_W | disp32 @0x5A3E88 | `58 22 71 00` (in `F3 0F 10 14 8D 58 22 71 00`) | RELOC base 0x712258 -> `g_wheel_w[24]` | per-row anchor; rows 17-23 = donor | ECX = row |
| R-WHEEL_ART | disp32 @0x5A3EFB | `18 20 71 00` (in `8D 80 18 20 71 00`) | RELOC base 0x712008 -> `g_wheel_art` (+0x10) | sprite `D[2r+2]` | EAX = (2r+2)·16 |
| R-WHEEL_ART | disp32 @0x5A3FAE | `18 20 71 00` (in `8D 80 18 20 71 00`) | same | sprite `D[2r+2]` | |
| R-WHEEL_ART | disp32 @0x5A401E | `08 20 71 00` (in `8D 80 08 20 71 00`) | same (+0x00) | sprite `D[2r+1]` | |

- **Kept:** B-SLOTEMPTY (0x5A367D) and C-SELCLEARED.
- **Not used:** C-SELREAD1/2/3 stay deferred.
- **Not relocated, on purpose:** `push 0x712018` at 0x5A2F9D (title entry 0)
  and `mov eax,0x712008` at 0x5A3B99 (background entry −1). Both read vanilla
  entries.

Checked against the code:

- The RELOC applier (`ps2content.cpp`, `base + (expect - old_base)`) handles
  the mixed 0x712008/0x712018 displacements under the one base, 0x712008.
- FUN_005a3e10 ends in a plain `ret` (0x5A3E3F, 0x5A3E71), and FUN_005a3da0
  ends in a plain `ret` (0x5A3DE2), so both call-site thunks are
  stack-neutral.

**Tables.**

- `g_wheel_art`: 0x320 bytes. Bytes 0x000-0x24F are a copy of
  0x712008..0x712257 (entry −1, entries 0-35). Each entry `k` (relative to
  0x712018) lives at `g_wheel_art + 0x10 + 16k`. For r = 17..23 and donor
  `d = kArtDonor[r−17]` ({0,4,3,8,9,10,13}): `D[2r+1] = D[2d+1]` and
  `D[2r+2] = D[2d+2]`.
- `g_wheel_w[24]`: vanilla `W[0..16]`, and `W[r] = W[d]` for r ≥ 17.
- **Real art (built, not yet run in game).**
  - `tools/ui/stsel_art.py` builds `mods/ui/stsel_e.lzp`: the stock 37 textures, byte-identical, plus 12 more.
  - Row r uses texture 37+2(r−18), a 1024² DXT1 render on black, and texture 38+2(r−18), a 512² DXT5 silhouette.
  - The art comes from PS2 entry 1439, whose pictures 3+k are the renders of PS2 row k. It is placed at ×1.11 in 512 space, y −35.5, fitted on the 17 shared rows.
  - `ps2content.cpp` (`StselPackHasNewArt`) points rows 18-23 at the new textures, anchor 0.5, only when the installed file's LZP2 size field is exactly 19,530,540.
  - Load cost: the pack grows from 14.8 to 19.5 MB of temporary buffer while the select screen loads (`FUN_00572d30`).
- **Info-panel title ("Legend of <name>", R-STSEL_ART 0x7135C8; built, not yet run in game).**
  - Descriptor (FUN_00566a20): u16 texture index into the global UI pack `[[0x75C588]]` = `ui/station_e.lzp`, u16 unused, u, v, w, h, texture w, texture h. Stock rows 0-16 are 320x120 cells of texture 35 (1024x2048 DXT5, full). All three readers (0x5A1255, 0x5A4B13, 0x5AD5DE) use that pack.
  - The PS2 has no such banners for its new officers (entry 1438 = stage names, 1442 = Free Mode names), so `tools/ui/station_banners.py` makes them: the "Legend of" header from a stock banner of the same kingdom, the name rendered with Segoe Print through GDI and styled from the stock names (rim, per-pixel interior colour, glow).
  - Output `mods/ui/station_e.lzp`: stock 39 textures byte-identical + texture 39 (1024x256 DXT5, row r at ((r-18)%3*320, (r-18)/3*120)). `StationPackHasBanners` points rows 18-23 at it when the LZP2 size field is exactly 20,210,636 (banners + battle list).
  - The loose file replaces the global UI pack on every screen (stock textures unchanged), whether or not PS2 content is on.
- **Battle-name list (0x7135B8; built, not yet run in game).** The stage title on the story-select and loading screens is `FUN_00566ba0(desc 0x7135B8, 1 column, 0x13 rows, battle id)`: texture 35, x 0-384, y 968-1880, 19 rows of 48 px. Callers 0x571908/0x57190C, 0x571994/0x571998, 0x5A20D7/0x5A20DF (`push 0x13` / `mov ecx,0x7135B8`). The new battles are ids 25-29 (past the list: they would sample below the texture). The same pack adds texture 40 (512x2048 DXT5, 30 rows: stock 0-18, blank 19-24, 25-29 = Battle of Jiang Dong, Struggle at He Bei, Battle of Tong Gate, Battle of Ru Xu Kou, Battle of Jie Ting from the PS2 encyclopedia 1450), and with it installed the DLL writes B-BLROWS1-3 (`push 30`) and B-BLDESC1-3 (`mov ecx,g_battle_list`). Pack G1T size 20,210,636.

The art relocation is needed now, even for phase 1 without the ring change.

## 4. DLL side, per event

State: `struct Wheel { int m, list[7], p, s; } g_wheel[4]`, a `void* g_sel`
owner, and `struct { bool on; int col, slot, row; } g_pend`.

- **Screen build (D-SELBUILD post, replaces the Other fallback).**
  1. For each unlocked, playable row 18-23, find or create the column of its
     kingdom.
  2. Build `list` = the vanilla column rows in order (`rows[c][0..n−1]`),
     followed by the new rows in id order. m ≤ 7 is guaranteed: 5 vanilla plus
     2 new rows. Other is untouched.
  3. If m ≤ 5: write `list` into `rows[c][0..m−1]`, set `counts[c] = m`, and
     stop (no windowing).
  4. Else set `counts[c] = 5`. `s = +0xBC[c]` (as vanilla left it). Set
     `p` = the list index of the last pick if it is in this column, also
     setting `+0xB8 = c`. Otherwise `p` = the list index of `rows[c][s]`.
  5. Fill all 5 slots by the invariant.
  6. Clear `g_pend` and set `g_sel = self`.
  7. Then the tab 3 logic as today.
- **Step (SelStep(this, newSlot, dir)).**
  1. If `this != g_sel`, or the column (`+0xB8`) has m ≤ 5, return.
  2. If `g_pend.on`, commit it first.
  3. Resync check: expected `newSlot == (s ± 1) mod 5`. If not, rebuild the
     window around `rows[col][newSlot]`, write all 5 slots, and return.
  4. Set `s = newSlot` and `p = (p ± 1) mod m`.
  5. Set `g_pend = {col, (s ± 2) mod 5, list[(p ± 2) mod m]}`. For the
     "swap at press" variant, write it now instead.
- **Tick (SelTick(this), after FUN_005a3e10).** If `g_pend.on` and
  (`+0x7924 != 10` or `+0x7928 >= 6`): write `rows[col][slot] = row` and
  clear `g_pend`. The frame-7 layout then shows the new story at 180°.
- **Column switch (left/right):** nothing, because `+0x54` and `+0xBC` persist
  per column.
- **Confirm:** nothing, because vanilla copies the real row id from
  `rows[col][sel]` into `*[+0xC]`.
- **Cancel and leave:** nothing. The state is rebuilt at the next build.

## 5. How it looks

- **The ring looks like vanilla:** 5 story portraits on a horizontal ellipse,
  the selected one large at the bottom centre (a square up to 1024 px),
  neighbours left and right, two small translucent ones at the top back.
- **Each up/down step rotates the ring by one, as in vanilla.** In a 7-story
  kingdom, the portrait crossing the top back changes into the next story
  while it is the smallest and most covered.
- **Wrapping and order.** After 7 steps the ring is back where it started.
  The order is the vanilla 5, then the new ones, then it wraps.
- **How players know there are more stories.** There is no extra indicator:
  every step brings a different story in at the back, and the 5 visible
  entries are always distinct row ids. At any moment `m − 5` stories (2 when m = 7) are off
  the ring.
- **Optional:** a "k/m" counter would need a new draw call and is not
  proposed.
- **Real art is a prerequisite for a usable result.** The placeholder donors
  (`kArtDonor`: 18->4, 19->3, 20->8, 21->9, 22->10, 23->13) appear to be
  stories of the same kingdom, so with placeholders a ring would show the same
  art twice. Ship real art for rows 18-23: a new BIN 0x1D pack plus
  descriptors (§3).

## 6. Risks

- **Visible swap at the back** (medium). The back portraits are drawn at about
  40-45% alpha and scale, never 0. The frame-7 timing hides the swap behind the
  two front portraits. Check it in game, and compare with the swap at the key
  press.
- **Width anchor jump** (low). `W[row]` differs per row (0.383-0.598), so the
  swapped portrait can shift horizontally by a few pixels at the back.
- **Selection desync** (low). Only FUN_005a3630 changes `+0xBC` after the
  build. The resync check in SelStep covers anything missed.
- **Art** (high if omitted). Without R-WHEEL_ART and R-WHEEL_W, new rows read
  out-of-range descriptors, and rows 20-23 load bad texture pointers. Treat
  this as a crash risk; phase 1 is affected too.
- **Pad bit names** (low). 0x2000 and 0x4000 are "slot −1 / +1" by code;
  they are left and right (`music_menu.md`, section 3.1).
- **Other `*4+0x54` hits** (low). They were classified as other classes or
  ESP-relative by address range, not traced individually. No access to this
  object's ring fields exists outside the class.

## 7. In-game test plan

Setup: `ps2_content=3` and `ps2_select_all=1` (the debug setting puts every
new row on the ring even though most of its scenarios are missing). Back out
of the screen; **never confirm a new row** in this test.

1. **New save** (PS2 roster applied):
   - open Musou Mode;
   - Wei, Wu and Shu each show a 5-entry ring;
   - the new stories show placeholder (donor) art, with nothing off-screen,
     garbled or crashing.
Identify stories by row id, not by art: with placeholder art, donors repeat.
Use a `LOG` of row ids in `SelStep`/`SelTick`, plus the info-panel name.

2. **Next ×7 in Wei.** Each of the 7 row ids comes to the front exactly once,
   and the ring returns to the start. The info panel (name, art, cleared mark)
   matches the front row every time.
3. **Prev ×7, and alternating prev/next**, including holding the button
   (repeat). No row id repeats among the 5 visible, and no empty slot (0x11)
   appears.
4. **Frame-step a rotation** (60 FPS capture), and watch the top-back
   portrait change identity. With real art this is meaningful; with
   placeholders, use two donors that look clearly different. Repeat with the "swap at press" build and pick the less
   visible one.
5. **Column persistence.** Switch to Wu and back; Wei keeps its rotation.
   Switch during the intro fade.
6. **Confirm Cao Pi (row 18)** and Zhang He (19). The run starts on the right
   row (C-ROW2CHAR). Back out and re-enter: the last pick is in front and the
   ring is centred on it. Repeat with a vanilla row as the last pick.
7. **A kingdom with m = 6** (one new row locked): a 6-cycle. **m ≤ 5:**
   identical to vanilla. The **Other** column still holds 2 stories.
8. **Tab panel and other tabs** after confirm, and Free Mode, are unaffected.
