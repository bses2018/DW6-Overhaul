# Instant victory in the converted Guan Du scenario (PS2 51 → PC)

Static analysis only (DW6_WIN.exe via Ghidra/capstone, SLUS_217.74 via `mips.py`). Nothing was run.
File under test: `extracted/port/scenario/ps2_51_as_pc08.bin`. Its victory event is E39 `OR[C290(1,2), C120(9,0)]` → A160(0).

## TL;DR

- **Root cause (high confidence):** sec 10 sub-block 0 dword 0, the "victory type", is **6** in PS2 51.
  - The PS2 commander setup (ELF `0x282810`) treats 6 like 0: force 1's commander is victory entry 0, slot 15, Cao Cao.
  - The PC twin `FUN_00433270` only knows 0 and 5. For any other value it writes **0x50 (80)** as the commander of forces 1 and 2.
  - C290(1,2) then reads the flags of "unit 80". That index is past the 80-entry unit array: it reads 2 bytes inside squad record 0 (state+0x507C). That garbage evaluates as "commander defeated", so E39 fires at frame 0.
- **C120(9,0) is not the cause (high confidence).** Camp 9 (Guan Du Castle) starts owned by force 1 (Cao Cao), and it cannot be captured at frame 0.
  - The `scenario_port.md` §8 statement "base 9 starts owned by force 0" is wrong.
- **Fix:** in the converter, rewrite sec 10 sub0[0] from 6 to 0. Add a guard for the other PS2-only victory type (7, in scenario 52). Details in §5.

## 1. How each camp's initial owner is decided (Q1)

| Step | Evidence | Confidence |
|---|---|---|
| The scenario loader `FUN_00429d10` passes sec 0, sec 1 and sec 2 to `FUN_00430680(state+0x33BC8, sec2)`. It copies sec 0 (0x6C B) to +0x33BC8, sec 1 (36 × 0x84; `FUN_0042F9F0`) to +0x33C34, and **sec 2 (25 dwords) to +0x34EC4** (`+0x12FC`). | asm 0x429DE2–0x429DFC; decomp of 0x430680 | High |
| **`FUN_004293B0` (called from `FUN_0042A230` at 0x42A32C) sets camp k's owner (+0x1EC) to `*(state+0x34ECC+4k)`, that is sec 2 dword (2+k)**, for k = 0..19. −1 becomes 3 (none); other values are clamped to 0..2. For owner ≠ 3 it also sets durability +0x1F0 = `DAT_0074F380[type]` and registers the per-camp task `FUN_00528640`. | decomp 0x4293B0 | High |
| The area file supplies each camp's geometry. Area sec 3 (20 × 3 bytes) is read by `FUN_00425C40` into camp +0xC4 (type), +0xC8 (area id, the camp's region) and +0xCC (gate slot, 24 = none). Area sec 4 is 20 bytes copied to state+0x654D8 (stride 2) by `FUN_00429D10`; `FUN_004292A0`/`FUN_004292E0` link gate slots to camps. Scenario sec 3 holds the camp names (`FUN_00425C80`, camp +0xD8). | asm 0x429D94–0x429DE0 | High (field roles medium) |
| `FUN_005277D0` (capture) is called only by the per-frame camp task `FUN_00528640`. Its arguments are: camp index, and int[3] "forces present", built by `FUN_00527EE0`, which walks each force's units in the camp area through `FUN_00527D40`. It returns early unless `FUN_00528520(camp)` = 0, meaning durability (+0x1F0 plus defender adjustments) has dropped to ≤ 0. An enemy of the current owner (force+0xC hostility mask) must also be present. | decomp 0x528640, 0x5277D0, 0x527EE0, 0x528520 | High |
| Sec 1 dword 11 is **not** a camp. It is the facing: ×45 → degrees (`FUN_0042F9F0`), stored as the unit's angle in `FUN_00524250`. | asm 0x42FAE8 | High |

`DAT_0074F380` holds the durability per camp type: [100, 15, 60, 120, 30, 200, 100]. Type 6 (castle) = 100, type 3 (main camp) = 120.

## 2. Applied to the files (Q2)

| | Converted (PS2 51) | PC 08 |
|---|---|---|
| sec 0 force order | 0 = Yuan Shao (12), 1 = Cao Cao (5) | 0 = Cao Cao, 1 = Yuan Shao |
| sec 2 dwords 2..12 = owners of camps 0..10 | 0,0,1,1,1,1,1,1,1,1,1 | 1,1,0,0,0,0,0,0,0,0,0 |
| Camps 11..19 | −1 (none) | −1 (none) |

Area 04 sec 3 per camp (type, area, gate): camp 0 Wu Chao (3,7,6), camp 1 (3,8,7), …, **camp 9 = (6,16,12), the only type-6 (castle) camp**. Sec 3 name 9 = "Guan Du Castle", and PS2 51's sec 10 victory entry 1 is (2, 9), a camp target 9.

**Camp 9 starts owned by force 1 (Cao Cao) at durability 100**, and every Yuan unit starts at y ≤ 345 (sec 1). So C120(9,0) is false at frame 0. (High confidence for the initial value; high that it cannot flip in the first frames, since a capture needs durability ≤ 0.)

PC 08 sanity check: Cao (force 0) owns camps 2–10 and Yuan (force 1) owns camps 0–1. That fits its events: C120(3,1), C120(5,1) and C120(8,1) are "Yuan took it", and C120(8,0) is "Cao holds/retook it".

## 3. Force commander and C290 (Q3)

**How the commander (force +0x10) is set (high confidence):**
1. `FUN_00430310` (via `FUN_00430750`, ESI = state+0x33BC8) fills `cmdr[3]` at state+0x34F28 with 0x50. It then gives each force the **first sec 1 record ≥ 2 that it owns** (records 0/1 are the player slots).
   - Converted file: force 0 → record 2 (Yuan Shao); force 1 → record 15 (unit 4, Cao Cao).
2. `FUN_0042FDD0` handles player placement.
3. **`FUN_00433270`** (EDI = state+0x6BA78, the sec 10 block parsed by `FUN_00432780`; sub0[0] → +0x90, sub0[2] → +0x12C, victory entry k slot → +4+0x18k, defeat entry 0 slot → +0xA0):

   ```
   if vt == 0:      cmdr[owner(e0.slot)] = e0.slot
   elif vt == 5:    cmdr[owner(e0)] = e0; cmdr[owner(e1)] = e1
   else:            cmdr[1] = 0x50; cmdr[2] = 0x50          // asm 0x4332EA
   switch dt: 1,3 → cmdr[0] = defeat e0 slot; 0,4 → keep; default → cmdr[0] = 0x50
   ```

4. `FUN_00429AF0` copies `cmdr[f]` to force +0x10.

**Converted file: vt = 6, dt = 0, so cmdr = [2, 0x50, 0x50]** (PC 08: vt 0 → [2, 12, …]).

**C290 (`FUN_0053C930`)** reads `flags = *(u16*)(state+0x2A0+cmdr*0xF8+0x5C)`:

| arg | true when |
|---|---|
| 0 | `(flags & 7) == 0`: on the field |
| 1 | bit 0 |
| 2 | bit 4, or bit 1 |
| 3 | bit 4, or bit 2 |

There is no bounds check.

**Unit flag bits (high, except where noted):**

| Bit | Mask | Meaning | Evidence |
|---|---|---|---|
| 0 | 0x1 | Not yet deployed / hidden | Sec 1 dword 6 ≠ 0; `FUN_00524250` @0x5244C4 |
| 1 | 0x2 | Killed (set together with 0x8) | `FUN_00525BF0` |
| 2 | 0x4 | All of the officer's squads are gone (routed) | `FUN_00536670` (medium) |
| 3 | 0x8 | Processed / defeated | Also set on a camp's units when the camp is captured |
| 4 | 0x10 | Routed and re-entered | Only writer is 0x525F38 in `FUN_00525D00`, the respawn that `FUN_00530CF0` runs for routed units (bit 2) whose sec 1 dword 7 (unit +0x60) == 1 |

So bit 1 or bit 4 means "the commander has been beaten once". With cmdr = 15 (Cao Cao: hidden at start, dword 7 = 1), C290(1,2) would stay false until he is beaten.

**Unit 0x50 is out of range (high):**
- `FUN_00429EB0` resets only units 0..79.
- state+0x2A0 + 80·0xF8 = **state+0x5020**, which is the base of the squad array (stride 0x268; `FUN_0042E610`, `FUN_0042A230`). C290(1,·) therefore reads squad 0's bytes +0x5C/+0x5D.
- Those bytes lie in squad 0's inline node pool (buffer at +0x51, 12-byte nodes {value, prev, next}; `FUN_0049C380`/`FUN_0049C400`; node 0 is handed out first).
- The low byte (bits 1 and 4) is therefore the **top byte of node 0's `next` pointer**, an address inside the state block. It is 0 if squad 0 has no members.
- The exact value depends on the heap address. It cannot be fixed statically (medium confidence on the exact byte). The instant win implies bit 1 or 4 is set in the user's run.

**Census (high):**
- PC: across all 50 PC scenarios, C290(1,·) appears only where vt ∈ {0, 5}, the cases where force 1 gets a real commander. Scenarios with vt 1–4 use only C290(0,·).
- PS2: vt 6 occurs only in PS2 51 (which uses C290(1,2)), and vt 7 only in PS2 52.

## 4. Why the PS2 does not win instantly (Q4)

PS2 `0x282810` is the twin of `FUN_00433270`. It uses the setter `0x2A8F60` → `+0x1360` (= state+0x32CC0+0x1360), and `0x2AA980` = clamped owner from sec 1 dword 1:

```
vt 0: e0            vt 5: e0, e1          vt 7: e0, e1, e2, e3 (+4, +28, +52, +76)
vt 6: e0            (0x2828D4 / 0x282980) else: forces 1, 2 = 80 (loop at 0x2829B8)
dt (+300): 3, 1 → force 0 = defeat e0; 4, 0 → keep; else → force 0 = 80   (same as PC)
```

On PS2, then, vt 6 gives force 1 commander = slot 15 (Cao Cao), and C290(1,2) means "Cao Cao defeated". **The difference is code (PS2 added victory types 6 and 7), not a scenario-id table.** Nothing in the camp-owner or commander path reads 0x716A60, 0x716A94 or 0x716B94; 0x716B94 is read in `FUN_0042A230` only for the unit 0x34 → 0x35 swap. That is why hosting as id 52 or in slot 8 makes no difference. (High.)

The PS2 C290 handler (`0x2C7E50`, via the getter `0x29DDC0` = force +0x1C) uses the same bit tests (0x10, then 7, 1, 2…). PS2 unit stride is 0xFC.

## 5. Recommended fix (Q5)

1. **Converter (recommended; high confidence it removes the frame-0 win):** for PS2 51, set sec 10 sub0[0] to **0** (from 6).
   - PC `FUN_00433270` then sets cmdr[owner(15)] = cmdr[1] = 15, exactly as the PS2 does for vt 6.
   - E39 stays as it is, so "seize Guan Du Castle" (C120(9,0)) still wins.
   - `FUN_00431B00` (objective markers) will mark slot 15 with flags 0x40/0x400, the vt-0 path.
   - Whether the PS2 marker code also marks camp 9 for vt 6 was not traced: at worst a missing map marker.
2. **Converter guard:** refuse or remap victory types outside 0..5.
   - **PS2 52 has vt 7** with four victory entries: slots 14, 15, 16 and 17, all owned by force 1. On PS2 the last write wins, so cmdr[1] = 17.
   - On PC, vt 7 → cmdr[1] = 0x50 (garbage). 52 only uses C290(0,2), so it would not instant-win, but the force-1 commander would be garbage for anything else that reads it.
   - Remap 7 → 0 with the entry that ends up as the PS2 commander, or → 5 with two entries.
   - Defeat type 5 (PS2 50, 58) falls into the same default branch on both platforms (force 0 = 80). Those scenarios use no C290(0,·), so no change is needed.
3. **Alternative:** a DLL hook adding a vt 6/7 branch to `FUN_00433270` (0x433270; the EDI-based calling convention). It works, but it is more invasive than the one-dword data change.

**Runtime confirmation (optional):** `scratchpad/bases.py` should print force 1 `cmdr unit 80` on the current file and `15` after the fix, and camp 9 `owner 1` both times.

## 6. Correction to `scenario_port.md` §8

"Base 9 starts owned by force 0" is wrong: camp owners come from sec 2 dwords 2..21, not sec 1, and camp 9 = sec2[11] = 1. The instant win comes from C290(1,2) reading the out-of-range commander 0x50, caused by victory type 6.
