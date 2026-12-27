# Draw distance, LOD and pop-in (DW6 PC, static RE, 2026-12-18)

Scope: why the battle view looks short-sighted at 4K. Covers characters, stage objects, terrain, the far plane and fog. Everything here is static (the exe, Ghidra through REA, the objdump in the scratchpad). Nothing was run in game. VAs are `DW6_WIN.exe` VAs. "Scene" is the battle scene object `DAT_0075C468` (`edi`/`esi` in most of these functions). It is the same object as the character list owner in `framerate.md` (characters at scene+0xF7F78).

Units: a map is 320 cells × 250 = 80,000 units across, so its diagonal is about 113,000. The camera near plane is 64. "1 unit ≈ 1 cm" fits both, but it is **[inferred]**, so metres below are only a guide.

Confidence tags: **[proven]** = read from code and bytes; **[inferred]** = role deduced from use; **[open]** = not traced.

## 0. Summary

The pop-in comes from short exe constants, not from map data or `stg_env.bin`. Every one of them can be changed from the DLL.

| What pops | Stock distance (single player, HIGH preset) | Where |
|---|---|---|
| Generic soldiers drop to the low model | **at any distance when more than 20 characters are on screen** (soldiers with 2 LODs) | `FUN_00508710` shortcut, 0x50876F-0x50878E |
| Character model LOD 0 → 1 → 2 | 1,000 / 2,000. In crowds, about 700 / 1,100 (>20 visible) or 500 / 700 (>40 visible) | `FUN_00508630`, `FUN_00508710` |
| Characters culled | 10,000 (plus the frustum; flagged not visible under 100) | per unit 0x4E9C41 (`FUN_004E9C10`), per squad 0x4D6D57 (`FUN_004D6C90`) |
| Character dynamic shadows | about 1,380 (830 in crowds), at most 50 casters | `FUN_00507E50` 0x508457, `FUN_00508970` |
| Stage props H → M → L | 4,000 / 8,000 | scene+0x2B508 / +0x2B50C, set in `FUN_00490280` |
| Stage props culled, by class | class 0 (23% of instances): only **2,000-5,000**; **classes 1-2 (65%): 10,000**; classes 3-5: 15,000 / 20,000 / 30,000; everything: 30,000 (the enumeration frustum; the 40,000 hard cull never binds) | scene+0x2B520..+0x2B53C, quadtree far at 0x4905CC |
| Fog | linear range 0 → 45,000, fed into the scattering extinction | table 0x7174B0 / 0x7174BC |
| Far plane | 150,000. Larger than the map: **not a limit** at HIGH | 8 camera sites, table below |

So at HIGH the binding limits are, in order: the soldier low-model shortcut and the 1,000/2,000 character LOD; the 10,000 cull of 65% of stage props; the 4,000/8,000 stage LOD; and the 10,000 character cull. Squads materialise at only 9,500 from the player and are released at 11,000 (§2.6, patched as C8), and at most 150 soldiers exist at once.

**§10 (later):** the mod's High/Ultra settings break three per-frame limits:
- the quadtree raster stores at most 32 cells per edge, so any quadtree far above about 44,000 drops yaw-dependent parts of the view;
- the 640 opaque list fills at Ultra;
- the 128 stage shadow casters fill once `+0x2B510` is doubled.

Trees are a separate path, cut at `+0x2B518` = 6,000.

## 1. The game's options and presets **[proven]**

Options object 0x7B2A88 (`FUN_0060E550`): +0xEC CHARACTERS, +0xF0 FOG DISTANCE, +0xF4 GRAPHIC DETAIL; 0 is the best value in each.

`FUN_005C5570` points 0x75AD18..0x75AD24 at one of four preset tables, chosen by GPU class (`FUN_0060D000`). Each row is 7 ints in this order: characters, fog, detail, texture, shadows, lighting, shaders. `FUN_005C6930` copies a row into the options.

| GPU class (table) | HIGH | MEDIUM | LOW | CUSTOM default |
|---|---|---|---|---|
| 0 (0x74CE10) | 0 0 0 0 0 0 0 | 1 1 1 1 0 0 0 | 2 2 2 1 0 0 0 | 0 0 1 0 0 0 0 |
| 1 (0x74CE80) | 0 0 **1** 0 0 0 0 | 1 1 1 1 0 1 1 | 2 2 2 1 0 1 1 | 0 0 1 0 0 0 0 |
| 2/3 (0x74CEF0, 0x74CF60) | 0 0 1 2 1 1 2 | 1 1 1 2 1 1 2 | 2 2 2 2 1 1 2 | 0 0 1 2 1 1 2 |

`src/game/quality.cpp` already makes an unknown GPU count as class 0 and sets every row to 0 on first run. HIGH is therefore characters 0, fog 0, detail 0. **Everything below is above that ceiling.**

## 2. Characters

### 2.1 Pipeline **[proven]**

1. Code at 0x4E9283, 0x4E9567 and 0x4E96CC writes a distance for every character to `chara+0x27C + vp*4` (vp = viewport 0/1). It is the square root of the squared offset; that the reference point is the camera is **[inferred]** (the player path `FUN_004E9B00` uses `DAT_0075C414 + vp*0x280 + 0x3C`, the camera block that the terrain draw also uses).
2. `FUN_004EA050` walks the unit list (`[edi+8]+4`, null-terminated, up to 704 slots) and the second list at +0xB04 (100 slots, `FUN_004F7A40`). It calls `FUN_004E9C10` for each unit.
3. `FUN_004E9C10` marks a unit not visible when its distance is **< 100 or > 10,000** (0x4E9C25-0x4E9C48: `comisd [0x6F4F88]=100.0`, `comiss xmm0,[0x715AF4]=10000.0`). It then runs a 6-plane frustum test with radius max(r1, 1.1·r2) (600 for one model class). It passes the visible flag to vtable +0x54. It calls `FUN_00506990` if the unit is visible **or closer than 1,000** (0x4EA013, `[0x7248F8]=1000.0`).
   Soldier squads go through a twin: `FUN_004D6C90` (called at 0x4EAB49) walks 0x3D8-byte squad records, applies the same 100 / 10,000 test to the squad (0x4D6D47, **0x4D6D57** `0F 2F 05 F4 5A 71 00`) and a frustum test, then registers the members through `FUN_004D69B0` → `FUN_00506990` (visible = 1). It also registers them when the squad is closer than 1,000 (0x4D6F9E). Both 10,000 sites must be patched together.
4. `FUN_00506990` gets the render instance (`FUN_005078C0` → `FUN_00507640`: a pool of **700** (0x2BC) slots of 0x574 bytes at scene+0x48; when the pool is full the unit is not drawn). It then calls `FUN_00507E50` (LOD, fade, shadow). Counters: +0xF81D1 counts visible units (copied to +0xF81D2 for the next frame by `FUN_004E7C30`), +0xF81D3 counts visible units under 1,500 (copied to +0xF81D4 by 0x4E9782). Type-0 units go into the nearest-N list (`FUN_00503C90`).
5. `FUN_00505990` builds the draw lists. Alpha = min(fade/16, inst+0x554). The fade (+0x540) rises by 4·`DAT_0075C4CC` (frame delta) per update up to 16, so a unit fades in within a few frames.

`chara inst +0x56C` is a type byte. Type 0 is treated as a generic soldier **[inferred]**: only type 0 obeys the CHARACTERS cap and the crowd shortcut. +0x56F = highest LOD index of the model (0 = single model). +0x568 = model LOD used for drawing (`framerate.md`: "model index from inst+0x568"). +0x56A = second LOD (0/1, cap +0x56B), role **[open]**.

### 2.2 Model LOD **[proven]**

`FUN_00508710` (model LOD; `ret 8`, stack: dist, bias; **register args esi = render instance, edi = scene**, so it cannot be detoured as a plain C function):

- bias = 1,000 for state (+0x158) 10-14, 750 for state 8-9, 500 when mounted (+0x26C != 0), else 0.
- **Shortcut 0x50875F-0x50878E:** if visible count (+0xF81D2) > 20 (`83 F8 32` at 0x50875F, `83 F8 14` at 0x50876A) and dist > 0 and type == 0 and +0x56F == 1, return LOD **1**. In any crowd over 20, every 2-LOD soldier uses its low model, even next to the camera.
- Otherwise d' = dist + 500 (count > 40, `[0x724818]`, 0x5087B5) or + 300 (count > 20, `[0x724DD0]`, 0x5087A8). The decompiler shows four compares (100/40, 50/20) on one byte, so the effective thresholds are 40 and 20.
- `FUN_00508630(scene, d' − bias)`: GRAPHIC DETAIL is esi. The far threshold is T = 2,000 (`[0x724A28]` double, 0x5086B0) − 800 (`[0x724AA0]`, count > 40, 0x5086A8) or − 600 (`[0x724820]`, count > 20, 0x50869E). Result: x > T → 2; x > 1,000 (`[0x7248F8]` double, 0x5086D9) → 1 (2 on MEDIUM/LOW); else 0 (1 on MEDIUM, 2 on LOW). In split screen: > 1,200 → 2, > 10 → 1.
- Hysteresis: if the result is coarser than the previous one, it is recomputed at +50 (`[0x724BA8]`).

Effective breakpoints for an unmounted unit at HIGH, LOD 0→1 / 1→2: **1,000 / 2,000** (≤ 20 visible); **700 / 1,100** (21-40); **500 / 700** (> 40). `FUN_00508820` computes +0x56A with the same `FUN_00508630` but without the crowd bias.

### 2.3 CHARACTERS option **[proven]**

`FUN_00503C90` keeps a sorted nearest-N list of type-0 units, with N = 36 on MEDIUM and 24 on LOW (0x503CB1-0x503CC3: `sub 1; neg; sbb; and −0xC; add 0x24`). `FUN_00505990` draws a type-0 unit only if it is in that list. **On HIGH (0) the list is skipped and nothing is capped.** There is nothing to raise here. The only hard cap is the 700-slot render pool, which is structural and not expected to bind.

### 2.4 Character shadows **[inferred, medium]**

In `FUN_00507E50`, key = `FUN_005088C0(dist)` = 127·min(1, 1.25·(1 − 1000/(d+1000))) with d clamped to [0, 4000]. If key < budget, the unit is appended to scene+0xF9E24 (`FUN_00508970`: at most **50**, first come, **not nearest first**). Code at 0x5055B0-0x50565E then sets flag 0x800 on them when stage shadows are on (scene+0x2B56D), and `FUN_00505990` sends flag-0x800 units to the shadow list (`FUN_00502BC0`, scene+0xF9000). Without stage shadows, `FUN_004F4690` is called instead (probably a blob shadow).

- Budget: `83 C0 5C` at 0x508457 = 92 (87 in split screen). It drops by 15 (`83 E8 0F`, 0x50846E) when visible > 50 or near > 20, and by 20 (`83 E8 14`, 0x508473) when visible > 100 or near > 40.
- 92 → d < about 1,380; 77 → 940; 72 → 830.
- A second flag, 0x1000, is set for units under 3,000 (`[0x7152F4]`, 0x507F26) when shadows are on. Its role is **[open]**; it is probably "receives shadow".

### 2.5 Off-screen behaviour **[open]**

Units outside the frustum but within 1,000 still go through `FUN_00506990` (LOD, fade, shadow list), but they are not drawn. The visible flag goes to the unit's vtable +0x54, whose readers were not traced. Whether AI or animation is throttled when the flag is 0 is unknown. Raising the cull only changes this flag for units between 10,000 and the new limit.

### 2.6 Spawn radius **[proven, 2026-12-19; patched as C8]**

**Measured first** (DLL log, Tong Gate, Ultra, character cull 20,000): the active unit list never held a unit beyond about 10,000-12,500. New units appeared 8,000-15,000 from the camera. So squads materialise in a ring around the player, and the cull no longer binds.

**The spawn manager** is `[0x75C4E4]`. It is built by `FUN_0052d120` (constructor; the call at 0x52D167), and `FUN_0052fca0` re-initialises it at each battle (called from `FUN_0042a120` at 0x42A141).

- **Radius R** is the int16 at **mgr+0x54FBC**. Its only writer is 0x52FD6D (`66 89 96 BC 4F 05 00`).
  - It is computed at 0x52FD56-0x52FD66 as `(([FUN_00528700()+0x14] != 0x31) ? 0xD120 : 0) + 20000` in 16 bits.
  - So R = **8,000**, or 20,000 in the 0x31 case. What 0x31 is (a stage or a mode) is **[open]**.
- **Materialise at R + 1,500.**
  - `FUN_00530520` is the per-tick spawner. It is called from `FUN_00530950`, which first runs the release pass.
  - It walks the 300 squads (`[0x75C430]+0x5020`, stride 0x268) round-robin, with the cursor at mgr+0x54FB4/+0x54FB8.
  - It spawns the pending members (want mask +0x10, spawned mask +0x14) of every squad whose distance to the player is ≤ R + 1,500.
  - The distance is taken to the squad position, or to the leader's position `[0x75C438]+0x2D40+squad*0xB0` when the officer flags (+0x2FE & 0xE0) are clear.
  - The 1,500 is the double `[0x7248B8]`, read at 0x53054E. It is shared, so leave it alone.
  - Per call: at most 5 spawn attempts and 50 squad steps.
  - `FUN_005303f0` (0x52C121, 0x5307DD, 0x53991D, 0x5399E5) does the same for one squad immediately, used by events.
- **Release at R + 3,000.**
  - `FUN_0052fbb0` runs on each of the four per-category lists.
  - It recomputes each unit's distance (`FUN_0052dc30`, int16, clamped to 0x7FFF) and sorts the list (`FUN_00530ae0`).
  - It despawns the tail at ≥ R + 3,000: `add dx,0xBB8` at 0x52FC2E, then `FUN_0052f640`, which frees the id back to the pool with `FUN_00427100`.
  - The placement helpers (`FUN_0052e200`, `FUN_0052e400` family: 0x52E214, 0x52E4FE, 0x52E8B0, 0x52EBED, 0x52EEC4, 0x52F20B) refuse positions at ≥ R + 3,000.
- **Hysteresis.** Stock is 9,500 / 11,000, which matches the log once the camera offset is added. Both thresholds are R + constant, so scaling R keeps the 1,500 band.
- **Signed 16-bit limit.** R + 3,000 must stay below 32,767, or the compare goes negative and everything is released.

**The cap is a 150-unit soldier pool.** It is `[0x75C430]+0x34F34`:
- a ring of free ids at +0x258;
- capacity +0x25C = **150** (`FUN_004272a0` sets 0x96);
- free count +0x260 = state+0x35194.

`FUN_004270a0` pops an id (0x96 = none). `FUN_00530180` takes one id per squad member.

When `*FUN_00528700() & 1` is set, 75 ids are held back (0x5301F2 `sub esi,0x4B`) and the quotas are 10/5/40/10. That this bit means split screen is **[inferred]**.

The spawned ids are kept in four distance-sorted lists at mgr+0x54F60 + c×0x10 ({array, capacity 150, count}). The category comes from `FUN_0052d8a0`:
- 0/1 vs 2/3: the squad's force against a mask of the player's force (`[0x75C430] + [player+0x94]·0xDC + 0x18`);
- +1: unit-type byte +10.

Which pair is the enemy is **[inferred]**: probably 2/3, since its quota of 50 is the largest. The quotas (1P) are mgr+0x54FA0..AC = **20 / 15 / 50 / 20**.

When the pool is empty, `FUN_00530180` evicts:
- **Category at or over its quota:** it evicts its own farthest unit, but only if that unit is farther than the new one + 100 (0x5302DF-0x5302F9). Nearest units win.
- **Category under its quota:** `FUN_0052d910` picks the over-quota category whose farthest unit is farthest. That unit is evicted **without a distance check**. An under-represented side can therefore take a slot from a nearer unit, up to its quota.

**Not raisable.** The pool size is baked into inline state arrays:
- the 150 × 0x2C records at state+0x32200;
- the 150 × 0x1C records at +0xE9C6;
- the 0x258-byte ring;
- three 0x1C200 manager blocks.

The officer slots (80 at +0x2A0) are a separate array. Member 0 of a squad goes through `FUN_00530180` like the others (it is skipped only when `FUN_0042ea00()` is true and officer flag bit 13 is set, 0x53019F-0x5301DC). Leaders and guard captains take pool ids too: **[proven, §2.7]**.

**Patch C8** (`draw_distance.cpp`):
- The store at 0x52FD6D becomes a call to `Thunk_SpawnRadius`. The and/add at 0x52FD5E are byte-checked as well.
- On High R = **10,500** (materialise 12,000, release 13,500). On Ultra R = **13,500** (15,000 / 16,500). The agent's first values (13,500 / 18,500, materialising at the character cull) were cut on 2026-12-19 before any test: the 150-soldier pool is fixed and its eviction can take near units. Raise them once the pool log shows headroom.
- The level is keyed on `crowd_detail`, the setting that owns the character cull, not on `draw_distance`. Spawning past a 10,000 cull would only fill the pool with invisible units.
- It applies only if the stock value is 8,000 and the game is single player (mgr+0x54FA0 == 20). The 0x31 case and split screen are left as computed.
- Because the store itself is replaced, the patch does not depend on the order of `FUN_0042a120` and the stage-load hook.

**What to check in the log:**
- `draw distance: squad spawn radius 8000 -> 13500 (materialise at 15000, release at 16500; Ultra)`, at each battle load and once more from the constructor. If a 1P game shows `split screen, kept`, the mgr+0x54FA0 test is wrong and C8 is inert.
- Every 10 s: `draw distance: soldier pool peak N/150 (full in X% of samples), lists now a/b/c/d (quotas 20/15/50/20), spawn radius R`. If the pool is often full, the 150 cap binds, not the radius. Expect this in dense areas on Ultra: the spawn area is 4.4× stock. Same-category spawns are nearest-first. But the under-quota eviction has no distance check, so far squads of the smaller categories can fill their quotas (20/15/20) with slots taken from the farthest units of the dominant category. Those victims may be near the player, so near crowds can thin out. Note also that each failed spawn attempt still counts against the 5-per-call limit. If the log or play shows this, the candidate follow-up is to make the under-quota path distance-checked too: the `je` at 0x5302E4 skips the check when the flag at [esp+0x13] is 0. It has not been tried. More radius will not help, and the pool cannot be raised.
- The existing `units appeared` histogram should move from 8-15k to 15-30k.

**2026-12-20, in game (Ultra, R 13,500):** the pool was full (150/150) in 92-100% of samples on every stage. Category 1 held 0 (quota 15) and category 0 held 65-81 (quota 20). The raise is switched off (`static bool raise = false;` in `SpawnRadius`), so R is stock again. The thunk stays in place and also switches the pool policy of §2.7.

### 2.7 Pool policy, leaders and pop-in **[code proven 2026-12-20; effect in game untested; patched as P1-P3]**

**User report:** officers and guard captains "pop in" right in front of the player, especially after nearby troops are cleared.

**Leaders are pool units [proven].**
- In `FUN_0052f280` (create; args mgr, squad, member, id, &pos, ?; `ret 0x18`), member 0 is the leader:
  - its unit type is squad+0x30;
  - its position becomes the squad position;
  - on the officer's current squad (`FUN_0042ea00`), the officer slot position too.
- The member records (state+0x32200 + id·0x2C) hold +0x14 squad, +0x18 member, +0x1C unit type. `FUN_00427100` resets a freed record to squad 0x12C and member 0x1E.
- Unit types 0x159-0x1D0 are generic captains, remapped by slot+0x54 (0x52F357).
- So a squad is one leader plus its soldiers, and the leader takes one of the 150 ids. The exception is the bit-13 skip in §2.6.
- The players are pool units too. `FUN_005300e0` pops an id per player and appends it to list 0 at key −32,768, as member 0. List 0/1 is therefore the player's side, and 2/3 is the force-mask side, probably the enemy. This last point is **[inferred]**: the player is put in list 0 by hand, and the mask side gets the larger quotas and the priority bias.

**What makes a leader become active.** It is the same ring as its soldiers. No separate radius exists.
- The squad's want mask (+0x10) is set by the scenario or by deploys.
- `FUN_00530520` (every frame from 0x40B220) spawns pending members of a squad when the squad is within R + 1,500.
- It measures to the squad position when officer flags & 0xE0 are set, else to the leader's virtual (AI) position. It tries member 0 first: the member cursor starts at 0.
- For squad types with typeinfo+9 set, a soldier cannot be placed until its leader is spawned (0x52E4B1).
- **Immediate spawns:** `FUN_005303f0` spawns one squad at once, but only inside R + 1,500 as well. Callers:
  - **0x52C121:** a scripted deploy. It wants the leader only (want |= 1, +0x28 = 1) at a given position. Soldiers are added later by the regeneration path.
  - **0x5307DD:** all squads, at battle start.
  - **0x53991D / 0x5399E5:** `FUN_00539860` / `FUN_00539930`, called each frame by the base update at 0x53ADD8 for an owned base (state+0x689D8 + base·0xAA4).
    - They take the base's role units (+0xA30, +0xA34). These are created by `FUN_00524e90` / `FUN_00525010` with flags 0x1820 / 0x1840 (and 0x1880, 0x1810, 0x1900, 0x1A00 elsewhere in 0x5247xx-0x5258xx).
    - Their hidden squads (+0x50 & 5) are revealed with `FUN_00535d60` when a value from the base's stage-object record (`FUN_004d1bb0`, `[0x75C4B8]`) reaches 100.
    - The unit is moved to the base's spawn point, and the squad is spawned immediately.
    - This is the base-captain appearance mechanic **[inferred: the value read was not identified]**.
- **"Pops in after clearing nearby troops" therefore has two candidate causes:**
  - **(a) Pool lock-in, below:** freed ids let a deferred leader in.
  - **(b) Designed:** base captains revealed at the base, next to the player, when the base's counter reaches 100.
  - Only (a) responds to pool or radius changes. The log line below tells them apart.

**Sort key [proven].**
- List entries are {id, key}. The key is distance + `FUN_0052da00`(squad, member):
  - −1,000 if the squad's force is in the player's force mask;
  - −1,500 if officer flag 0x10;
  - for member 0, −1,000 when the leader's unittype record dword 0 ≤ 0x14B (a named officer), else −2,000 when flags & 0xE0 (a base role).
- It is clamped to int16. `FUN_0052dc30` returns −32,768 for flag-8 records (the players).
- The ring test in `FUN_00530520` uses the raw distance. The list order, the eviction compare and the release (key ≥ R + 3,000) use the key.

**Eviction (stock), and why the pool locks in [proven].**
- `FUN_00530180` (mgr, squad, member, category; `ret 0x10`) sets BL = "pool empty" at 0x5301F5 (`test esi,esi / sete bl`, with ESI = free ids, minus 75 in split screen).
- **Empty, own category at or over its quota ([esp+0x13] = 1):** the victim is the own list's tail. It is evicted only if the newcomer's key + 100 ≤ the tail's key (0x5302DF-0x5302F9, the `je` at 0x5302E4 skipping when the flag is 0).
- **Empty, own category under quota:** the victim is the tail of `FUN_0052d910`'s list, the over-quota category with the farthest tail, without a distance check. This is how a category reaches its quota. It is a minimum guarantee, not the cause of the lock-in.
- **Consequence:** a category at its quota can only push out its own units.
  - Far units of another over-quota category keep their ids. That is the 65-81 category-0 units in the log.
  - So enemy squads, their leaders included, appear only once they are nearer than the farthest enemy already in the pool. In a dense fight that is close to the player.
  - Killing nearby troops frees ids, and the round-robin spawner gives them to whichever pending squad within the ring it visits next. That can be one already near.
- **Category 1 at 0 does not mean starvation.** An under-quota category takes a slot without a check, so no category-1 member was pending in range, or its placement failed. What typeinfo+0xA (the +1 category bit) means is **[open]**.
- The release pass (`FUN_0052fbb0`, every frame, before the spawner) re-keys and sorts each list, then releases keys ≥ R + 3,000. It treats leaders like soldiers.

**Patches P1-P3** (`draw_distance.cpp`):
- **Gates.** All three are patched only if their bytes and C8's match. They are switched per battle by the C8 thunk: on only when R is the stock 8,000, the game is single player (mgr+0x54FA0 == 20) and `crowd_detail` ≥ 1 (High, the default, or Ultra). With policy off every thunk replays stock exactly.
- **P3, leader reserve (0x5301F5, call):** soldiers see the pool as empty while ≤ 10 (High) / 16 (Ultra) ids are free. Leaders see it as empty only at 0.
  - So a leader gets a free id when it reaches the ring, instead of waiting until it is nearer than its category's farthest unit.
  - It uses free ids only, with no extra eviction. Soldiers below the reserve take the stock eviction path.
  - Cost: up to 10 / 16 ids stay idle when no leader is pending.
- **P2 + P1, victim pick (0x53023D-0x53026B → call + `jmp 0x53027F`):**
  - The victim is the farthest non-leader entry over every category that may give one up: any category over its quota, plus the newcomer's own category when it is at its quota (the stock at-quota case).
  - Member 0 entries are skipped: leaders and the players.
  - The stock distance check that follows still applies on the at-quota path, and the under-quota path stays unchecked as in stock. No category is pushed below its quota.
  - If every candidate tail is a leader, the stock pick is kept.
  - The thunk returns ESI/EBP/[esp+0x14]/EDI exactly as the stock block. `FUN_00530a70` removes any index (also used at 0x5300D6 with an arbitrary one).
- **Leader log (0x5303BF, `call FUN_0052f280` → thunk → jmp):** for every successful leader spawn after the first 8 s it records:
  - the raw distance (key − `FUN_0052da00`);
  - the caller (return address of `FUN_00530180`: 0x530733 = ring spawner, 0x530505 = `FUN_005303f0`);
  - the officer flags, and whether a reserved id was used.
- **Not chosen:**
  - A leader-only larger radius: the release pass, the placement helpers and the per-squad range test all use R + 3,000 / R + 1,500, so a leader spawned past them is released or refused the next tick.
  - Distance-checking the under-quota path (0x5302E4): it would remove the quota guarantee.
  - Raising R: off until the log shows headroom.

**What to read in the log** (every 10 s):
- `draw distance: soldier pool policy on (leader reserve 16 of 150, …)` at each battle load. `stock` means a gate failed (split screen, `crowd_detail` 0, or a site mismatch, logged at start).
- `soldier pool peak N/150 …, leaders now L, … leader reserve K`, where L counts member-0 entries, the players included.
- `leader spawns T - ring spawner <2k a, 2-4k b, …; immediate (deploy/base/event) …; base roles r, from the reserve v. Soldier spawns s, held back for leaders h. Evictions: leader spared p, other category x, only leaders to take o`.
  - **Expected with P1-P3:** ring leader spawns sit in 8-10k (the ring is 9,500 from the player). Near ring spawns (< 4k) should be rare.
  - Near leaders that remain under "immediate" are deploys or base captains: designed, cause (b).
- Up to 8 lines per window `near leader spawn: squad S unit U flags 0xF at D (key K), ring spawner | immediate (FUN_005303F0), N ids free[, reserved id]` for leaders spawned within 5,000.
  - Flags & 0xE0 ≠ 0 with "immediate" = a base role unit.
  - "ring spawner" with 0 ids free = still pool-bound. Raise the reserve.
- **Risks:**
  - Soldiers get up to K fewer ids near saturation, and leaders are no longer pushed out. Crowds may look thinner in big melees; compare the `lists now` totals.
  - Cross-category eviction moves far allies out for near enemies (and the reverse). Watch for allied squads blinking at about 9-11k.

## 3. Stage objects (Opl2 props)

### 3.1 Distances live in the scene, set once per stage load **[proven]**

`FUN_00490280` (only caller 0x409D0E; register arg edi = scene; map index from `FUN_00404110()+0x6AC`) writes these fields. Single player is the branch at 0x49048B; split screen (`FUN_00528700()` bit 0) is the branch at 0x4903A6.

| Scene field | Role | Single | Split | Constant (shared; ref count) |
|---|---|---|---|---|
| +0x2B508 | LOD H→M distance | 4,000 | 3,000 | 0x713900 (7) / 0x7152F4 (34) |
| +0x2B50C | LOD M→L distance | 8,000 | 6,000 | 0x7152E0 (5) / 0x715AA4 (8) |
| +0x2B510 | stage shadow-caster registration and shadow-receive distance (§10.4; caster cap 128) | 8,000 | 100 | |
| +0x2B514 | base distance of the second list (`FUN_00496950`, cap +0x2B554) | 15,000 | 12,000 | |
| +0x2B518 / +0x2B51C | **tree (skinned-part) draw distance** / 1/that (§10.4; not a shadow radius) | 6,000 | 4,000 | |
| +0x2B520..+0x2B538 | cull bands b = 0..6 | 3,000, 5,000, 10,000, 10,000, 15,000, 20,000, 30,000 | 3,000, 4,000, 5,000, 5,000, 7,500, 10,000, 15,000 | |
| +0x2B53C | hard cull | 40,000 | 40,000 | 0x715B24 (7) |
| +0x2B540 | 1/40,000 | | | |
| +0x2B544 | per-map scale from table 0x74EBA8: 3.732 (value 0) / 2.717 (value 2) / 1.0; it scales the half extents in the frustum test, so it is probably a frustum margin **[inferred]** | | | |
| +0x2B548 / +0x2B54C / +0x2B550 / +0x2B554 / +0x2B558 / +0x2B55C / +0x2B560 / +0x2B564 / +0x2B568 | render buffer sizes, allocated once by `FUN_00491FC0` (called at 0x4905EC): `FUN_0048D4B0` / `FUN_004995C0` with +0x2B548 as the element size and the others as counts (0x492465-0x492558), then n × 0x2C arrays (0x49256F-0x4925F6). Which pass each one sizes is **[open]**. | 0x800 / 0x280 / 0x80 / 0x80 / 0x40 / 0x100 / 0x4C0 / 0x180 / 0x80 | 0x400 / 0x140 / 0x40 / 0x40 / 0x20 / 0x80 / 0x260 / 0xC0 / 0x40 | |

**When the fields must be set [proven]:** they cannot all be written after `FUN_00490280` returns.
- At 0x4905CC-0x4905E6, band 6 (+0x2B538) is pushed as the **far distance** of `FUN_00487A70` (esi = scene+0x282A4, the object quadtree that `FUN_00487BB0` fills). `FUN_00487A70` builds a culling camera with `FUN_00662AC0(0, 0.6109 rad = 35°, near 64, far, aspect 1400/720, 1)` for each viewport. Every frame, `FUN_004880D0` (called from `FUN_00491020`) moves that camera to the real eye and target and walks the quadtree. The result is the per-viewport candidate list at scene+0x2B17C (= quadtree+0x2ED8), which `FUN_004948F0` then tests.
- So in stock **nothing is enumerated beyond about 30,000** (band 6). The 40,000 hard cull never binds, and raising +0x2B538/+0x2B53C afterwards changes nothing past 30,000.
- The buffer sizes are consumed by `FUN_00491FC0` right after that, at 0x4905EC.
- Hook point: the call at **0x4905E6** (`E8 85 74 FF FF` → `FUN_00487A70`). A naked thunk saves the registers, writes the new fields into the scene (edi), overwrites the pushed far value at [esp+4] with the new enumeration distance (max of new band 6 and hard cull), restores the registers, and jumps to `FUN_00487A70`. S1 (LOD distances) is read only at draw time, so it can also be written later.
- The quadtree clamps positions to 0-79,999 (`FUN_00487BB0`), so it is built for 80,000-unit maps.

### 3.2 Visibility: `FUN_004948F0` **[proven]**

Per placed part (instance, 0x280 bytes: +0x140/+0x144/+0x148/+0x14C = H/M/L/C model, +0x25C + vp*4 = distance):

- dist > +0x2B53C (40,000): culled. (In stock this never happens, because the quadtree stops at band 6, §3.1.)
- For b = 6..0: if dist > band[b] (+ 10,000/20,000 in two event modes) and **class < b**: culled, fading out over 20 frames (+0x174 = 0x14). "Class" is word 0 of the global 250 × 100-byte type table (Opl2 sec5; `FUN_0049D700` with esi = 0). A class-c prop is therefore drawn up to band[c+1].
- **Class 0 near cut:** after the band loop, `dist < 2,000 && class == 0` takes the same 20-frame fade-out (0x494B4D-0x494B62 class test, 0x494B7D `F2 0F 10 1D 28 4A 72 00` = 2,000.0 double at 0x724A28 (39 refs), `comisd` at 0x494B8E). **Class 0 is drawn only between 2,000 and 5,000.** On S01/S07/S12, class 0 is about 14 unique parts of 39 triangles, about 720 units in size, with no M or L model, but 500-1,700 instances per map. These look like far tree or foliage cards that real models replace up close **[inferred]**; check in game.
- Then frustum planes with the part's half extents.

Class census over all 23 PC maps (`pc_stage.py` data, placements × parts; scratch `dd_inst.py`):

| Class | Instances | Share | Drawn to |
|---|---|---|---|
| 0 | 16,099 | 23% | 2,000-5,000 |
| 1 | 3,633 | 5% | 10,000 |
| 2 | 41,282 | 60% | 10,000 |
| 3 | 2,394 | 3% | 15,000 |
| 4 | 4,396 | 6% | 20,000 |
| 5 | 153 | 0.2% | 30,000 |
| 6-7 | 870 | 1% | 30,000 (quadtree; 40,000 hard cull) |

Instances per map: 109 (S18, S22) to 4,507 (S17); most maps have 2,700-4,400.

### 3.3 LOD select: `FUN_00495230` → `DAT_0075C454` **[proven]**

Called at 0x4946E3 with (dist, extra). The draw at 0x49471E-0x494773 reads the global; `FUN_004956B0` picks +0x140/+0x144/+0x148 for 0/1/2 (0x49572D-0x495747). For type (+0x168) 0 the distance used is dist − size/2 (+0x20C), unless cl is set:

- > +0x2B50C (8,000): L.
- > +0x2B508 (4,000): M (L on GRAPHIC DETAIL LOW).
- Nearer: H (M on MEDIUM and LOW).
- Types 1/2 ignore GRAPHIC DETAIL. Type 3 has special rules (sec5 word 13 == 6).
- A LOD change sets +0x17C = 1 (0x4947C4, 50/60 frames), but `FUN_004956B0` never ramps from it: ordinary props swap LOD hard (§10.4).

No LOD distances are in Opl2 sec4 or sec5 (checked: sec4 holds no per-part distances; sec5 is small integers).

### 3.4 Draw-slot cap **[proven]**

The frame's draw list is scene+0x21C4 with 0x44-byte slots, at most **0x4C0 = 1,216** per frame (0x494650 `cmp [edi+0x27FC4],0x4C0`; also in `FUN_00496950`). 0x21C4 + 0x4C0·0x44 = 0x164C4, the ModelH pointer, so the array cannot be enlarged in place. Parts past the cap are silently skipped in candidate-list order, which is the quadtree walk order and probably not sorted by distance **[inferred]**. A 35° frustum to 40,000 covers very roughly 15-25% of the map **[estimate, not counted]**, so drawing everything to 40,000 should stay under 1,216 on most maps, but dense maps (S04, S10, S13, S17: 4,300-4,500 instances) could reach it. **Ultra must be checked against the cap.** The DLL can read the counter at scene+0x27FC4 after the draw and log the peak.

### 3.5 Terrain **[partly open]**

Far terrain: `FUN_00498CE0` draws `stageNNfar` whenever map flag 0x74EB5C is set (14 maps), with no distance gate. In `0x4A0000-0x4AD000` the only float constants ≥ 100 are cell size (250) and patch radius (+300). Near terrain does have a near-only detail path, though: `ps2_maps.md` §8 documents per-cell layer passes for at most 25 patch slots per frame, with the low bake beyond. How those 25 patches are chosen (nearest? a distance?) was not traced **[open]**. Terrain blend detail may therefore pop at the edge of the 25-patch zone. Which SDF level is drawn near is still the inference in `ps2_maps.md` §8.

Two scene objects exist only on FOG DISTANCE HIGH: `FUN_00499040` (+0x28280/+0x28288) and `FUN_004992D0` (+0x28298, called at 0x49177A). Their role is **[open]**; they may be the sky or cloud layer.

## 4. Far plane and fog

These are exe constants chosen by FOG DISTANCE, **not** per-map values from `stg_env.bin`. `lighting.md` §5.3 names 150,000/50,000/10,000 "DOF far"; they are the same table that the camera uses for its far plane.

- **Far plane [proven values, inferred role]:** camera setups 0x405960, 0x40D910, 0x40D968, 0x40DB1A, 0x40DDC6, 0x411FE0, 0x583B59 (and DOF 0x58E419) load 150,000 / 50,000 / 10,000 (`[0x726570]` 10 refs, `[0x724C68]` 11 refs, `[0x715AF4]` 92 refs) for FOG 0/1/2, next to fov 35 (`[0x726630]`), near 64 (`[0x6F502C]`) and the screen size. At HIGH, 150,000 already exceeds the map diagonal. **Leave it alone.**
- **Fog range [proven table, inferred use]:** at 0x405139/0x40514A (`FUN_00405xxx`, battle setup), start = `[0x7174B0 + 4·fog]` = {0, 1,000, 1,000} and end = `[0x7174BC + 4·fog]` = {45,000, 20,000, 10,000}. These go to `FUN_006629F0` (the only caller: fog object +0x14 start, +0x18 end, +0x10 = 4, density 0.8, colours 0x7174CC/0x7174DC). At 0x675DB0-0x675E3D the shader constant is built as k/(end − start) and −start·k/(end − start), with k from 0x73B750 by mode. That matches the `fog.x·d + fog.y` term of the stage VS (`lighting.md` §2). The match is by pattern only: the semantic `fog` (name 0x6E7CFC, record 0x6E7E28) was not followed to this code. **Each table has exactly one reference**, so the table itself can be patched.
- The per-map `stg_env.bin` scattering scalars (`Scat[2]`, file 0x20) still set the density. A longer fog end thins the haze everywhere; the look of the HDR scattering will change.

Note: FOG DISTANCE does not move the stage or character cull distances. The one exception is the second object list (`FUN_00496950`, used only when `FUN_00528700()` bit 21 is set, probably an event mode): it adds 2,500 on LOW and 10,000 otherwise (0x4969E3-0x496A0C). Its 5,000 branch is unreachable because both compares test 2.

## 5. Knobs and how the DLL can set them

Rule: almost every constant above is shared (0x715AF4 has 92 references, 0x7248F8 93), so **never write the `.rdata` value**. Instead, redirect the disp32 of the one instruction to a DLL-owned float/double, after a `hooks::Matches` check (same pattern as `quality.cpp`). The scene fields need one call-site thunk (0x4905E6, below), not a constant redirect.

| # | Knob | Site (bytes) | Stock | Method | Conf. |
|---|---|---|---|---|---|
| C1 | Soldier crowd low-model shortcut | 0x508776 `76 19` (jbe) | on | → `EB 19` (always skip) | high |
| C2 | Crowd LOD penalty, distance side | 0x5087A8 `F2 0F 58 05 D0 4D 72 00` (+300 d), 0x5087B5 `F2 0F 58 05 18 48 72 00` (+500 d) | 300 / 500 | disp32 → DLL double 0.0 | high |
| C3 | Crowd LOD penalty, threshold side | 0x50869E `F3 0F 10 05 20 48 72 00` (600 f), 0x5086A8 `F3 0F 10 05 A0 4A 72 00` (800 f) | 600 / 800 | disp32 → DLL float 0.0 | high |
| C4 | Character LOD 1 distance | 0x5086D9 `66 0F 2F 05 F8 48 72 00` (comisd, double) | 1,000 | disp32 → DLL double | high |
| C5 | Character LOD 2 distance | 0x5086B0 `F2 0F 10 1D 28 4A 72 00` (movsd, double) | 2,000 | disp32 → DLL double | high |
| C6 | Character cull | 0x4E9C41 and 0x4D6D57, both `0F 2F 05 F4 5A 71 00` (comiss, float) | 10,000 | disp32 → DLL float, both sites | high (that it is the cull); spawn radius §2.6 / C8 |
| C7 | Character shadow budget | 0x508457 `83 C0 5C` (imm8 92); penalties 0x50846E `83 E8 0F`, 0x508473 `83 E8 14` | 92 / −15 / −20 | imm8 (max 0x7F = 127 → about 4,000); penalties → 0 | medium (role) |
| C8 | Squad spawn radius R (materialise R + 1,500, release R + 3,000) | mgr `[0x75C4E4]`+0x54FBC (int16), written at 0x52FD6D `66 89 96 BC 4F 05 00` | 8,000 | the store calls a DLL thunk: 10,500 (High) / 13,500 (Ultra), keyed on `crowd_detail`, single player only. **The raise is off** (pool full); the thunk stays and switches P1-P3 | high (§2.6) |
| P1-P3 | Soldier pool policy: leader reserve, cross-category eviction, leaders spared | 0x5301F5 `85 F6 0F 94 C3`; 0x53023D (47 bytes); 0x5303BF `E8 BC EE FF FF` (leader log) | reserve 0, own-category eviction | calls to DLL thunks; reserve 10 (High) / 16 (Ultra); single player, stock R | high (code), effect untested (§2.7) |
| S1 | Stage LOD H→M, M→L | scene+0x2B508, +0x2B50C | 4,000 / 8,000 | write in the 0x4905E6 thunk (read only at draw time, so later also works) | high |
| S2 | Stage cull bands | scene+0x2B520..+0x2B538 (b0 has no reader in the cull loop; b1 is also read at 0x495816 as a shadow distance) | 3k 5k 10k 10k 15k 20k 30k | write in the 0x4905E6 thunk | medium (band to class mapping proven; visual effect untested) |
| S3 | Stage hard cull + quadtree far | scene+0x2B53C (and +0x2B540 = 1/value); [esp+4] at the 0x4905E6 call (stock = band 6) | 40,000 / 30,000 | thunk: fields + far = max(band 6, hard cull) | medium (the 1/x use is inferred) |
| S4 | Second list distance / object shadows | +0x2B514, +0x2B510 | 15k / 8k | same thunk, scaled with S2 | medium |
| F1 | Fog end | `.rdata` 0x7174BC[0..2] (one ref, 0x40514A) | 45k / 20k / 10k | `WriteMemory` at DLL init, before the battle | high (table), medium (effect) |
| F2 | Fog start | 0x7174B0[0..2] (one ref) | 0 / 1k / 1k | same | same |

How to apply the stage fields: replace the call at **0x4905E6** (`E8 85 74 FF FF` → `FUN_00487A70`, inside `FUN_00490280`) with a call to a naked thunk. At that point all distance fields are already written and the quadtree culling camera is not yet built. The thunk does `pushad`, `push edi` (scene), calls `ApplyStageDistances(scene)` (writes S1-S4 and returns the new far value), stores it over the pushed far argument (at [esp+0x24] after `pushad`, i.e. [esp+4] on entry), `popad`, then `jmp FUN_00487A70`. esi (quadtree) must survive, so no C-style detour. Hooking the outer call at 0x409D0E is too late: the quadtree far and the buffer sizes (0x4905EC) are already consumed. Only scale the single-player branch (check `FUN_00528700()` bit 0 clear, or that +0x2B53C == 40,000 and +0x2B508 == 4,000).

## 6. Risks

- **Memory:** none of these knobs allocates; models are already loaded (all of H/M/L are resident). The 32-bit/LAA budget is unaffected.
- **CPU:** draw submission is single-threaded D3D9. Characters in LOD 0 are skinned high-poly models; raising C4/C5 with 150+ soldiers on screen costs CPU skinning or draw calls. This is the main cost. Stage props are static instances, so S1-S3 mostly cost GPU vertices and draw calls.
- **Stage draw-slot cap (1,216):** past it, props vanish in list order (§3.4). Ultra must be validated by logging scene+0x27FC4.
- **Shadow casters:** the list is first come up to 50, not nearest. A larger C7 can push nearby units out of the list, so their shadows vanish. The shadow map may also not cover distant units. Keep C7 moderate.
- **Units beyond the old cull:** C6 only changes the visible flag passed to vtable +0x54; the off-screen behaviour behind it is **[open]**. Raise in steps and watch AI.
- **Fog:** a longer fog end changes the art direction (the haze is the scattering model) and moves bloom and HDR levels on hazy maps (`lighting.md`).
- **Split screen:** leave its branch stock; it has its own constants.
- **LOD cross-fade:** larger S1 moves the 50-60 frame dither cross-fade farther away, where it is less visible. That is good.

## 7. Proposed overhaul settings

`[Quality] draw_distance` (stage props) = Stock / High / Ultra, scaling S1-S4 (single player only):

| Field | Stock | High (×2) | Ultra |
|---|---|---|---|
| H→M / M→L (+0x2B508 / +0x2B50C) | 4,000 / 8,000 | 8,000 / 16,000 | 16,000 / 32,000 |
| Bands b0..b6 (+0x2B520..+0x2B538) | 3k 5k 10k 10k 15k 20k 30k | 6k 10k 20k 20k 30k 40k 60k | 12k 20k 40k 40k 60k 80k 100k |
| Hard cull (+0x2B53C; +0x2B540 = 1/x) | 40,000 | 80,000 | 120,000 |
| Quadtree far ([esp+4] at 0x4905E6) | 30,000 (= band 6) | 80,000 | 120,000 |
| +0x2B514 / +0x2B510 | 15k / 8k | 30k / 16k | 30k / 16k |

`[Quality] crowd_detail` (character LOD) = Stock / High / Ultra:

| Knob | Stock | High | Ultra |
|---|---|---|---|
| C1 shortcut | on | off | off |
| C2/C3 crowd penalties | 300/500, 600/800 | 0 | 0 |
| C4 / C5 LOD distances | 1,000 / 2,000 | 2,000 / 4,000 | 4,000 / 8,000 |

`[Quality] crowd_distance` (character cull, C6) = 10,000 / 15,000 / 20,000. Only useful once §2.6 shows that units exist beyond 10,000.

`[Quality] char_shadow_distance` (C7) = Stock (92) / High (110 → about 2,250, penalties halved) / Ultra (127 → about 4,000, penalties 0).

`[Quality] fog_scale` (F1) = 1.0 / 1.5 / 2.0 × the end distance (45,000 → 67,500 / 90,000), start unchanged.

## 8. First patch set to A/B in game

Make each setting a separate toggle, so each can be judged on its own.

1. **C1 + C2 + C3** (soldier models): `EB` at 0x508776, crowd penalties → 0. Expected: crowds keep the full model near the player. Check the frame time in a large melee.
2. **C4/C5 = 2,000/4,000** on top of 1.
3. **Stage High** (S1-S4 ×2, quadtree far 80,000) through the 0x4905E6 thunk. Expected: props and castles stop popping at the 5,000/10,000 class edges. Log the peak of scene+0x27FC4 against the 1,216 draw-slot cap.
4. **Fog ×1.5**, alone, to see whether the haze is part of the "horrendous" look.
5. Debug log for §2.6 (largest unit distance) before exposing C6.

## 9. Open items

- Spawn radius: settled (§2.6). Still open: what `[FUN_00528700()+0x14] == 0x31` (R = 20,000) is. The 150-unit pool binds at the C8 radius (full 92-100%), so the raise is off.
- Pool policy (§2.7): the leader log must show whether near leader pop-ins come from the ring spawner (pool) or from `FUN_005303f0` (deploys, base captains). Also open: what typeinfo+0xA (the category +1 bit) is, and the value `FUN_004d1bb0` reads for the base-captain reveal (≥ 100).
- Off-screen freeze: the vtable +0x54 visible-flag readers are **untraced**; is AI or animation frozen for units flagged not visible?
- Other 10,000 constants in unit code not examined: 0x4C8DC6, 0x4EAF2D, 0x505269, 0x519BEE; and 9,999 at 0x50F48D (no longer spawn-radius candidates, §2.6).
- Near terrain: how the 25-patch layer zone is selected (`ps2_maps.md` §8) and whether it has its own distance.
- Which render pass each buffer count at +0x2B548..+0x2B568 sizes (matters if Ultra overflows a buffer rather than the 0x4C0 slot cap).
- Proof that the `fog` VS constant comes from 0x675DB0 (trace the semantic record 0x6E7E28).
- Roles of +0x56A, of flag 0x1000, and of the FOG-HIGH-only objects at scene+0x28280/+0x28298.
- Whether `cl` in `FUN_00495230` (skips the size bias) comes from `FUN_004948F0`.

## 10. Per-frame caps, and why High/Ultra looked worse (static, 2026-12-18)

The user reported that on High and Ultra, pop-in and LOD look worse than stock (log: fog ×1.00, so fog is not the cause). This section lists every per-frame cap in the stage-prop path and checks each one against part counts. Scripts are in the session scratchpad (`dd\frustum.py`, `trees.py`, `transient.py`, `margin.py`, `cand.py`, `heap.py`). They are 2D estimates: 25 camera positions × 16 yaws per map, a 35° × 1400/720 frustum, and the band rule from §3.2.

### 10.1 The draw path per viewport **[proven]**

`FUN_00491070` runs `FUN_00494310(scene, vp)` first, then `FUN_00495B60` (stage shadow casters, only when `+0x2B56D` is set and not split screen), then `FUN_00496950` (only when `+0x27FC0` is set). They share one draw-slot counter, `+0x27FC4`.

In `FUN_00494310`, for each candidate (`+0x2B17C` list, while `+0x27FC4 < 0x4C0`): `FUN_004948F0` (cull and shadow-caster registration), then `FUN_00495230` (LOD). Then:
- if the type row's dword 20 (`+0x50`) is set: `FUN_00495D80`, the skinned/tree path;
- otherwise `FUN_004956B0`.
After the loop, `FUN_00496330` draws the 16 positional slots at `[0x75C474]` (siege weapons and shots, `ps2_maps.md`).

The type row is 25 dwords (`FUN_0049D700`: `[table + 4·(type·25 + i)]`). The fields used here:
- dword 0 is the class;
- dword 9 (`+0x24`) is the shadow-caster type (0 or 3);
- dword 20 (`+0x50`) selects the tree path;
- dword 21 (`+0x54`) == 1 sends the part to the fade/alpha list.

Census over the 23 PC maps, counting only parts with a model:
- dword 20 covers **all class-0 parts (14,217) and 9,285 class-2 parts**, so the "class-0 far cards" of §3.2 are tree impostors on the tree path.
- 30,802 parts are shadow casters (type 3).

### 10.2 Buffer counts +0x2B548..+0x2B568 **[proven unless tagged]**

All of these are allocated by `FUN_00491FC0` from the heap at `0x774FE0` (`FUN_00403120()+0x28`). That heap is a **fixed 1 MiB** segregated free-list (`FUN_0067E650(base, 0x100000, …)` at 0x4065A6; alloc `FUN_0067DFC0` returns 0 when it is full). The return values are not checked (0x4927BF…), so running out of heap means a null write on the first frame.

Each list is a 0x25C-byte header. `FUN_0048D4B0(heap, count)` with edi = nodes allocates `count·0x1C + 0x1000 + nodes·8`: 0x400 hash buckets, a node array, and the 0x1C records. `FUN_004995C0` uses the same layout. A separate `count·0x2C + 0x18` bump array holds the entries; `FUN_0048D5A0` and `FUN_00499380` take from it **without a bound check**, so the per-frame counters are the only guard.

Single-player lists (vp stride 0xBCC for the first five, 0x4B8 for the last two):

| Field (single) | List / entry array | Per-frame counter, compare | Full → | Role |
|---|---|---|---|---|
| +0x2B548 = 0x800 | node array of every list (`+0x21C`) | none: `FUN_0048E080` (0x48E0DD) adds submesh counts to `+0x214`, `FUN_0048D630` writes `(+0x214 + +0x218)` 8-byte nodes, unbounded; only the draw clamps (0x48DCF6, 0x48DD36) | heap overwrite into the 0x1C records | sort nodes, one per submesh. Stock ratio is 0x800 / 0x280 = 3.2 nodes per opaque part. Stage G1Ms have 1-3 index buffers (about 1.12 on average, ModelH of S01/S05/S13) **[inferred: the IB count is a proxy for submeshes]**. Scale it with `+0x2B54C` |
| +0x2B54C = 0x280 (640) | scene+0x0 / +0x2108 | `+0x27FDC[vp]`, 0x4959A3 | part **not drawn** (return 0) | **opaque props** |
| +0x2B550 = 0x80 (128) | +0x25C / +0x2114 | `+0x27FE4[vp]`, 0x4958A4, 0x49592A, 0x495A76, 0x4963FC, 0x4967DE | fade-in: stays invisible; fade-out: snaps off and is re-armed for fade-in (0x4958AC) | **fade/alpha list**: parts fading in (30 frames after a band or hard-cull crossing; `+0x1A0`/`+0x17C`, set only at 0x494956, 0x494AFF, 0x494C0B, 0x4958C8, never on a frustum miss), fading out (20 frames), static alpha types (dword 21), and the `[0x75C474]` slots |
| +0x2B554 = 0x80 | +0x4B8 / +0x2120 | `+0x27FEC`, 0x496A77 (`FUN_00496950`) | not drawn | second list, event mode only |
| +0x2B558 = 0x40 | +0x714 / +0x212C | no compare found | — | allocated, filled elsewhere **[open]** |
| +0x2B55C = 0x100 | +0x970 / +0x2138 (shadow pass in `FUN_00495B60`) | `+0x27FF4[vp]` in `FUN_00495AF0`: cap = value in event mode (bit 21), **value >> 1 = 128 otherwise** (0x495B0B) | caster dropped, first come | **stage shadow casters**. The caster array is **inline**: scene+0x27520 + vp·0x400 (256 pointers) and bytes at +0x27D20 + vp·0x100, so the value **must not exceed 0x100** |
| +0x2B560 = 0x4C0 | — | **no reader** (3 writes only) | — | dead; the real cap is the immediates in §10.3 |
| +0x2B564 = 0x180 (384) | +0x1798 / +0x2180 | `+0x28000[vp]`, 0x49622C | not drawn | tree path, settled |
| +0x2B568 = 0x80 (128) | +0x19F4 / +0x218C | `+0x28008[vp]`, 0x495FC8, 0x496122 | not drawn | tree path, fading |

More limits on the same path:
- **Tree ring:** the tree path also needs a record in the ring at scene+0x164F0 + (bank·0x200 + n)·0x44. Its counter is `+0x27FFC < 0x200` (0x495E6A), an inline hard limit. `framerate.md` §7.4 calls these records "crowd soldiers". `FUN_00495D80` is only called from the stage loop (0x49481A) with stage instances, so the records are skinned stage parts (trees) **[inferred]**.
- **Palette arena:** each slot (and each tree-ring record: the three `call 0x48F5E0` sites at 0x49604D, 0x496197, 0x4962A0 pass the same `+0x274F0` arena) also takes nodes·0x30 bytes from a 0x10000 arena per (vp, bank) at `+0x274F0 + 12·(vp + 2·[+0x2B570])` (`FUN_0048F5E0`, allocated at 0x492A4F and 0x492A7F). On overflow it leaves slot+0x28 null, and `FUN_00667820` (0x49577A) then writes through it: a **null write**. Stage G1Ms, trees included, have one matrix (`MM1G` = 1, first bone map = 1 entry, on all ModelH of S01/S06/S13), so the budget is about **1,365 slots + tree records per frame** (1,216 slots alone use 58 KB of the 64 KB) **[inferred]**: the count `FUN_0048F5E0` reads is not mapped to a G1M field.
- **Heap budget:** stock single uses 399,328 B of the 1 MiB heap; stock split screen uses 559,552 B. Split screen is a working configuration on the same heap, so single player has **at least about 160 KB of proven headroom** **[inferred]**. The other users of the heap (0x48CDB5 list about 78 KB; `FUN_00410580`) are the same in both modes.

Raising a count in the 0x4905E6 thunk takes effect: `FUN_00491FC0` (0x4905EC) runs after the thunk, and every compare reads the field live. On the next battle, `FUN_0048D4B0` frees the old block before allocating the new one.

### 10.3 The 0x4C0 slot array **[proven]**

The slots are 0x44 bytes each at scene+0x21C4 (vtable objects: ctor 0x48B840, dtor 0x48B730).

| Kind | Sites |
|---|---|
| Base `lea` of +0x21C4 | 0x4907AD (loop, count `mov edi,0x4C0` at 0x4907B3), 0x491C24 (`eh vector ctor` 0x6AB9AE, `push 0x4C0` at 0x491BD5), 0x495722, 0x495C8D, 0x496639, 0x49684E, 0x496AF7, plus the EH funclet `add eax,0x21C4` at 0x6CAA90 |
| `0x4C0` caps | 0x494650, 0x495D13 (`FUN_00495B60`), 0x4963E5, 0x4967CB, 0x496A60 |
| Counter `+0x27FC4` | reset 0x490FD5, init 0x491D85; index reads 0x495709, 0x495C76, 0x496623, 0x4967C5, 0x496AE1; adds 0x495ADC, 0x495D0C, 0x4966DB, 0x4968E4, 0x496B6A. (0x56A915 `mov [eax+0x21C4],ecx` is in unrelated code, on another object; not checked) |

Relocating the array is possible (7 disp32 sites patched to `buf − scene` at each stage load, 5 caps, the ctor/dtor counts). It is **not needed**, because the 640 opaque cap binds first, and the 64 KB palette arena would also have to grow (immediates 0x492A4F, 0x492A7F and the `and eax,0x10000` caps).

### 10.4 Which caps bind **[inferred, counts]**

Maximum over camera positions. "+m" adds a 1,500-unit frustum margin for the `+0x2B544` half-extent scale (up to 3.73×).

| Map set | Opaque, stock / High / Ultra (cap 640) | +m | Casters in frustum within `+0x2B510`, stock 8k / High 16k (cap 128) | Trees within 6k / 12k / 20k (caps 384, ring 512) |
|---|---|---|---|---|
| Busiest (S05, S12, S16, S02) | 154 / 449 / 1348 (S05) | 199 / 536 / 1526 (S05); S12 180 / 509 / 1335 | 69 / 198 (S09); S02 58 / 194, S05 52 / 152 | 47 / 172 / 330 |
| Tong Gate (PS2 S26) | 102 / 259 / 590 | — | 34 / 85 | 12 / 40 / 106 |

Conclusions:
- **The quadtree raster cuts the enumeration at High and Ultra [proven cap, inferred effect].** `FUN_004880D0` pulls the eye back 2,500 and intersects the culling frustum's side rays with its far plane, which gives a 2D triangle. `FUN_00488F80` (call 0x488711) rasterizes it into 2,500-unit cells: 32×32 bitmasks at quadtree+0x1574 (touched) and +0x176C (inside), per viewport at +vp·0x80. `FUN_004899B0` then enumerates **only marked cells**. `FUN_0048A800` records **at most 32 cells per edge** (`if (0x3E < i) break`, `while (n < 0x3F)`; buffer `local_cc`, 3 × 0x40 bytes), counted in Manhattan steps.
  - A side edge is about 1.17·far long and the far edge 1.23·far. For a diagonal view (√2) both fit only while **far ≤ about 44,000**. Stock (30,000) always fits.
  - At far 60,000 the edges are cut at all but about ±5° around the axes; at 80,000 always. Past about 45-50k, rows lose their extent (the right edge collapses to the left, 0x4892xx), so the far part of the view is not enumerated. **Which part is lost changes with camera yaw**, so props past about 45k blink as the camera turns. This is new pop-in that stock never shows, and it fits "worse on High".
- **The 1,216 slot cap and the 640 opaque cap do not bind at High.** Their worst cases are 536 opaque and about 900 slots.
- **At Ultra the 640 opaque cap binds on the dense PC maps** (937-1,526 with margin). Parts beyond it are dropped in quadtree order, not by distance, so near props blink out.
- **Tong Gate (PS2 S26) binds nothing at High** (opaque 259, casters 85, trees 40, fade-ins at most 32). At Ultra its maximum is 590 (p90 338), and the 2D wedge over-counts when the camera pitches down. On Tong Gate only the quadtree cut explains High/Ultra.
- **Confound:** both logged runs also had crowd_detail High/Ultra (character LOD), so part of "LOD looks bad" may be character-side.
- **Casters:** doubling `+0x2B510` to 16,000 raises in-frustum casters to a maximum of 134-198 on nine PC maps (p90 at most 121), plus off-screen casters through the shadow-volume test at 0x494F82/0x494FF0/0x495004, where the bound is `+0x2B510`, or `+0x2B518` for trees. The cap is 128, first come, so the symptom is **missing or flickering prop shadows**, not pop-in. `+0x2B510` has exactly four readers (0x494C64, 0x494CA7, 0x4957F4, and 0x494C9D picks `+0x2B518` instead); **none sizes the shadow-map projection**, so the shadow resolution is unchanged. 0x4957F4 also switches parts within `+0x2B510` to the shadow-receiving pass (edx 0 vs 2); the shadow map's coverage is **[open]**.
- **Fade list:** non-tree parts entering their band per 1,000 units of forward motion: stock up to 37, High up to 57, Ultra up to 64. Each holds a fade entry for 30 frames, against 128. At High this is near the cap but not over it **[inferred]**. Panning does not re-arm fade-in: it is set only at 0x494956, 0x494AFF, 0x494C0B, 0x4958C8 and the tree path.
- **Trees stay at 6,000:** the mod leaves `+0x2B518` alone (0x495DFF: beyond `+0x2B518` (+20,000 in event modes) a tree fades out over 20 frames and is not drawn; 0x495F38 uses `+0x2B51C` = 1/`+0x2B518` as a 0-1 blend). About 35% of all parts, the trees and their impostor cards, still cut at 6,000, while buildings reach 20,000-60,000 **[inferred effect]**.
- **LOD:** for non-tree props a LOD change is a hard swap. At 0x4947C0 `test cl,cl; jne 0x49480D` sends tree types to `FUN_00495D80`. The 50/60-frame write at 0x4947CC is on the non-tree branch, and `FUN_004956B0` never ramps from it.

### 10.5 Recommended values (single player; written in the 0x4905E6 thunk)

There are two routes for the quadtree:
- **A (no new hook): keep the quadtree far and the hard cull at 44,000 or less.**
- **B: let the quadtree reach further.** Detour the call at 0x48871C (`FUN_004898D0`, right after the raster at 0x488711): set all 32 dwords of quadtree+0x1574+vp·0x80 to 0xFFFFFFFF before the pyramid build. The "inside" mask at +0x176C stays as it is, and `FUN_004948F0` still culls every part by frustum and distance, so a too-wide mask only costs CPU (every part goes through `FUN_004948F0`). **[inferred]**: check in `FUN_00489DB0` that inside = 0 still adds the cell's objects.

| Field | Stock | High | Ultra (needs B) |
|---|---|---|---|
| LOD +0x2B508 / +0x2B50C | 4,000 / 8,000 | 8,000 / 16,000 | 12,000 / 24,000 |
| Bands +0x2B520..+0x2B538 | 3k 5k 10k 10k 15k 20k 30k | 6k 10k 20k 20k 30k 40k **44k** (A) or 60k (B); opaque ≤ 536 | 8k 12k 25k 25k 40k 60k 90k (opaque ≤ 759 with margin) |
| Hard cull +0x2B53C (+0x2B540 = 1/x) and quadtree far | 40,000 / 30,000 | = band 6 | 90,000 / 90,000 |
| +0x2B510 casters / shadow receive | 8,000 | **8,000 (keep)** | **8,000 (keep)** |
| +0x2B514 (event second list) | 15,000 | 15,000 (keep) | 15,000 (keep) |
| +0x2B518 / +0x2B51C trees | 6,000 | 9,000 / 1/9,000 | 12,000 / 1/12,000 (≤ 172 trees, below 384 and 512) |
| +0x2B54C opaque | 0x280 | 0x280 | **0x3C0** (960) |
| +0x2B548 nodes | 0x800 | 0x800 | **0xC00** (keeps the stock 3.2 nodes per part) |
| +0x2B550 fade/alpha | 0x80 | **0x100** | **0x100** |
| +0x2B554..+0x2B568 | — | keep | keep (+0x2B55C must stay ≤ 0x100; +0x2B560 is dead) |

Conditions for the Ultra column:
- **Heap:** the counts above total 493,536 + 9 KB, below the 559,552 B that split screen proves.
- **Slots:** the worst case is 960 + 256 + 128 = 1,344 > 1,216, but the counted worst case is about 760 + 100 + 128, about 990.
- **Palette arena:** slots plus trees must stay below about 1,365 per frame: 990 + 172 is about 1,160. Do not raise trees past 12,000 without also raising the arena immediates (0x492A4F, 0x492A7F and their `and eax,0x10000` caps; split screen 0x49272A, 0x492757).

Validate in game by logging the peaks of `+0x27FC4`, `+0x27FDC`, `+0x27FE4`, `+0x27FF4` and `+0x27FFC` once per second.

### 10.6 Still open

- `FUN_00489DB0` with inside = 0 (does it test per object?) and `FUN_004898D0`/`FUN_00489500` (pyramid levels): needed for route B.
- The shadow-map coverage, for the receive pass beyond 8,000.
- The `+0x2B558` list's filler.
- Whether viewport 1's inline caster space is untouched in single player (only matters if `+0x2B55C` is ever raised).

## 11. Ground detail radius (2026-12-26)

The ground's layer textures are drawn within R cells (250 units) of the camera and fade into the baked picture `stageNNlow.g1t`: stock R = 30, fade from (R - 6) to (R - 1) cells = 6,000 to 7,250 units, on every map (ps2_maps.md 20.1).

- R is written by the constructor `FUN_0048fae0` (0x48FB34 `C7 46 20 1E 00 00 00`) and read at 0x4ABF4A (cell window), 0x4AEB8B (start of the fade, `add eax,-6` at 0x4AEB8E) and 0x4AEBAD (end). [read in the exe, all `+0x20` accesses of both code ranges checked]
- The window is cut out of the 5 x 5 patches of 32 cells round the camera's patch (floor), so R <= 64 always fits. [read]
- Each of the 25 patches has its own index buffers of (33 >> 1)^2 x 0x30 bytes per layer, room for a whole patch; stock already fills whole patches. No buffer grows. [read]
- The far ground (byte +5 = 1) takes neither path. Split screen starts its fade at 1,050 and keeps R = 30.
- `ApplyStageDistances` runs at 0x4905E6, before the constructor (0x497E66) in the same load, and writes the constant on every path: stock and split screen 30 / -6, High 45 / -13 (fade 8,000-11,000), Ultra 62 / -21 (10,250-15,250).
- Cost: the window is rebuilt when the camera enters another cell: 14,400 cell visits stock, 32,400 High, 61,504 Ultra (per 4 layers). Not measured in the game. [open]
