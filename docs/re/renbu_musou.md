# Musou-full glow, Tome special attacks and the Renbu gauge (PC `DW6_WIN.exe`)

Static analysis only (2026-12-20). Code: `src/game/renbu_musou.cpp`. Settings: `[Quality] musou_glow`, `[Quality] tome_aura`, `[Gameplay] renbu_mode`. All three are live.

**In game (user test, 2026-12-20, first build):** the Musou glow off works. The Renbu hold worked on PC maps but not on the PS2 maps (Tong Gate 26, Ru Xu Kou 27: "level 1 at the start", no hold). The Tome aura showed a red body glow, which is not the effect the user meant (the enraged aura of Lu Bu at Hu Lao Gate). Second build: §3 (enraged aura) and §4.4-4.6 (per-frame hold, diagnostics); not yet tested.

Confidence tags: [high] = read from the code; [med] = inferred from the code plus strings; [low] = a guess.

## 1. Player actor fields used here

Player actors live at `([0x75C4BC] or [0x75C4D0]) + 8 -> + 0xE30 + i*0x2F0` (i = 0, 1). The effect code uses the same pointers. Every actor (players and AI officers) has the same layout. A stats block starts at actor+0x100 (`FUN_004f56a0` initialises a copy of it).

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| +0x34 | ptr | model/instance (0 = not spawned); `+0x30` of it is the effect attach target | all effect predicates test it |
| +0xD8 | float | Timer of the Renbu **item** (case 8 of `FUN_004eb630`, base 1,800 frames; > 0 forces Renbu level 3). Corrected 2026-12-24: not a Musou timer | `FUN_004e1930`, `FUN_004e18a0` [med] |
| +0xE0 | float | **Tome special attack timer** (> 0 while active) | set at 0x4F6F3A by `FUN_004f6cc0` [high] |
| +0xE4 | float | special attack duration (copy of the start value) | 0x4F6F32 [high] |
| +0x38 | s16 | character-record index (< 150; record at `[0x75C430]+0x32200+i*0x2C`) | `FUN_004e18a0`, unit loops [high] |
| +0xE8 | u32 | flags; `& 3` = human player 1/2 | effect predicates, decay loop [high] |
| +0xFC | u8 | **rage level** 0..3 (scenario action 270); scales stats (+0x130, +0x134, damage) and picks the enraged aura | §3.1 [high] |
| +0xF0, +0xF4 | float | two more timers; attached-effect slot types 0x29/0x2A (effects 284/285) while > 0 | `0x57BE60`, `0x57BF10` [high]; meaning: probably temporary item buffs [low] |
| +0x10C / +0x110 | float | Musou max / current | `FUN_004feee0`, the full tests below [high] |
| +0x118 | float | **Renbu gauge**, 0..1000 | `FUN_004f5310` and siblings [high] |
| +0x11C | s8 | **unlocked maximum Renbu level** (1..3) | §3.2 [high] |
| +0x11D | s8 | **current Renbu level** 0..3 (= combo level of movesets.md; 3 = "infinite") | [high] |
| +0x11E | u16 | combo hit counter (multiplies gains) | [high] |
| +0x124 | float | combo reset timer | `0x51C0D0` [high] |
| +0x128 | float | Renbu decay delay timer | `FUN_0051bf10` [high] |
| +0x144 / +0x145 | u8 | Tome capacity / Tomes carried | `FUN_004feee0`, `FUN_004f6cc0` [high] |
| +0x14C | ptr | skill bit array; `HasSkill(id)` (vtable +0xAC, `FUN_004e1830`) tests bit id | [high] |
| +0x150 | u32 | Tome special attack type of this officer (fixed per character) | `FUN_004f6cc0` switch [high] |

Skill ids: description string `i` sits at pointer `0x75077C + 4*id` (ids 0..0x42). For example 0x16 "Unlocks Renbu Rank 3", 0x17 "Unlocks the highest Renbu rank", 0x40 "Your chains stay active longer". Ids 0x43..0x4A are horse abilities (pointers `0x7500BC + 4*(id-0x43)`); 0x47 = "Your Renbu Gauge doesn't decrease over time while on a horse" [med].

## 2. Musou-full glow (`musou_glow`)

### 2.1 What draws it [high]

- `FUN_0057da40(manager)` calls `FUN_0057da80(eax = player index, manager)` for each human player, every frame. The manager is the effect manager.
- `FUN_0057da80`:
  - **Full test** at 0x57DE74: `actor+0x110 == actor+0x10C`.
  - **Variant**: `FUN_0057d640()` at 0x57DE1B. Variant 1 depends on a co-op state (`[base+8]+0x1120 +0x3A`, bit 29 of +0xF18 and +0x1208).
  - **Per-player state** at `manager + 0x1CB8 + i*0x40`: `[0]` = variant, `[4..0x3C]` = 15 effect handles.
  - **Full, no effects:** it spawns **effect 0xA0 (160)** on 15 bones: 1, 5, 6, 5, 6, 0xD, 0xE, 0x14, 0x16, 0x19, 0x1A, 0x1F, 0x20, 0x27, 0x28 (`FUN_00584610`, attach `FUN_0058dad0`). Their colour is set by `FUN_0058dd70(effect, edi = float[4])`. The scale is 1.0, or 1.333 (0x756D80) for some character types (`actor+0x0A` jump table).
  - **Full, variant changed:** it stops all 15 and respawns.
  - **Not full:** it stops all 15 and sets the handles to -1.
- **Colours** are built on the stack:
  - variant 0 at `[esp+0x2C]` = (0.196, 0.588, 1.0, a 0.251), **blue**;
  - variant 1 at `[esp+0x3C]` = (1.0, 0.376, 0.0, a 0.376), **orange**.
- **Not part of it:**
  - The "Musou full" sound: `FUN_0057ca90` sets the edge flag `manager+0x1C2C+i` and plays sound 0x3B.
  - The co-op Musou link: `FUN_004ee0xx`, which tests both players' full gauges.
  - Effect 0x9F (159): the type-8 slot update `FUN_00579280` spawns it once, on its last frame, when the gauge is full [low: what opens slot type 8 was not traced; it looks like the Musou-attack slot]. If a glow remains with `musou_glow = 0`, this is the candidate.

### 2.2 Patch

- The 45 bytes at **0x57DE74..0x57DEA0** become:
  - `add eax,0x30; mov [esp+0x28],eax` (the attach target, as stock);
  - `push edx; call FullTest; add esp,4; mov edx,[esp+0x1C]; mov cl,al` (edx = the actor again: the first-spawn path reads `[edx+0xA]` at 0x57DFA1; the actor was stored at `[esp+0x1C]` by 0x57DE6A);
  - `movss xmm1,[0x715A3C]` (xmm1 holds 1.0 in the caller: restored after the C call);
  - a jump to 0x57DEA1 and NOPs.
- Second build: the call is `push dword ptr [esp+0x1BC]; push edx; call PlayerFrame; add esp,8` (39 of the 45 bytes). `[esp+0x1BC]` is `FUN_0057da80`'s stack argument, the effect manager: 0x1A8 locals + 4 saved registers + the return address, read by the game itself at 0x57DE20 with the same esp (no push or pop from 0x57DE20 to 0x57DE74).
- `PlayerFrame(actor, manager)` returns `full && musou_glow`. With `musou_glow = 0` the game's own "not full" path stops the effects within one frame, so the setting is live. Register check: after the patch, 0x57DEA1..0x57E077 reads cl (full), edx (actor) and xmm1 (1.0, at 0x57DFAB) before writing them, and no other xmm register, so the C++ call may clobber xmm0 and xmm2-xmm7. It is also the per-player, per-frame point for the Renbu hold (§4.4), the enraged aura (§3.2) and the diagnostic line (§4.6). It runs for each human player whose model exists (`actor+0x34`, tested at 0x57DE6E), every frame of the effect pass. Players are the actors at `block+0xE30+i*0x2F0` (i < `[[0x75C434]+0x1F0]`), found by address, so `+0xE8` is not needed there.
- Signature: all 45 bytes, `66 81 7F 04 23 01` at 0x57DEA1 and `8B 8C 24 BC 01 00 00` at 0x57DE20. Log line: `musou glow: hooked`.

## 3. Tome enraged aura (`tome_aura`)

What runs a Tome: DW6 PC "Tomes" are the items that fire each officer's **special attack**. The skill strings say so: "Allows you to carry up to 3 Tomes", "Receive one Tome for every 300 K.O.s", "Allows you to begin each stage with one Tome", "Increases the duration of your special attack". `FUN_004f6cc0` is the activation [high]:

- **Gate:** for players it needs `+0x145 > 0` (Tomes carried).
- **Duration:** read from a per-type table and lengthened by skills 0x31 and 0x32.
- **Timer:** it sets `+0xE0 = +0xE4 = duration`.
- **Type:** it switches on `+0x150`:

| `+0x150` | Special attack | Handler / evidence |
|---|---|---|
| 0 | True Speed | `FUN_004f7160`; skills 0x18-0x1C; slot type 0x28 / effect 0x73 while `+0xE0 > 0 && +0x150 == 0` |
| 1 | Swift Attack | `AddRenbu(1000)`; Renbu forced to level 3 while active (`FUN_004e1930`); no decay |
| 2 | Volley | `FUN_004f7360`; skills 0x22-0x28 |
| 3 | Fire | `FUN_004f7540`; skills 0x29-0x2C |
| 4 | Rockfall | `FUN_004f76a0`; skills 0x2D-0x30 |

The first build recoloured the Musou glow (effect 0xA0) red. The user: "a generic red aura that covers the whole character", not the **enraged aura** of Lu Bu at Hu Lao Gate or Xiahou Yuan at Tong Gate / Mt Ding Jun. That build's `Thunk_Variant` (0x57DE1B) is removed.

### 3.1 How an officer is enraged [high]

- **Scenario action 270** `[270, slot, v]` (size 3; dispatcher 0x540771 → `FUN_0053eb10`):
  - clears bits 10-12 of the slot record word `[0x75C430]+0x2A0+slot*0xF8 +0x5C` and sets bit 9+v (v = 1..3);
  - calls `FUN_004781c0(eax = the slot's officer index, v)`, which writes **`actor+0xFC = v`** (`FUN_004daa20` gives the actor). v = 0 clears it.
- **Uses in the PC scenarios:** 85 × v=1, 53 × v=2, 6 × v=3, 10 × v=0 (resets). Messages next to it read "X is enraged!" and also "X is inspired!" (both v=1 and v=2). Examples:
  - Lu Bu at Hu Lao Gate: PC scenario 1 events 141/142, `[270,15,3]` ("Lu Bu has appeared!");
  - Lu Bu's "Diao Chan!" at Xia Pi: scenario 3 event 40, `[270,13,2]`;
  - Wei Yan "is enraged!": scenario 43 event 43, `[270,17,3]`;
  - Mt Ding Jun (scenario 27, PS2 27 the same): `[270,14,2]` and `[270,5,1]`;
  - PS2 Tong Gate (PS2 53 = mod scenario 54) event 34: `[270,10,2]`, `[270,24,1]`, `[270,25,1]`; event 49 resets all three.
  The user's three examples are levels 3, 2 and 2: sec 1 lead units confirm PC 1 slot 15 = unit 16 Lu Bu, PC/PS2 27 slot 14 = unit 18 Xiahou Yuan, PS2 53 slot 10 = unit 18 Xiahou Yuan [high].
- **Gameplay readers of +0xFC** (why the mod never writes it): `FUN_004e1b50` and `0x4E1C30` / `0x4DADA3` return the stats `+0x130` / `+0x134` unchanged at level 0 and scaled by level otherwise (with the battle descriptor's +0x18); 0x50E76A picks a different multiplier for `+0x100` when the level is not 0 (0x50E887, 0x50F831, 0x50F997 are similar tests); 0x4EDA58 changes a value at level 3; 0x478E45, 0x479972 and 0x479EC5 (level 4 → 0) were not classified. Exact meanings [med]; that they are gameplay, not drawing, [high]. Only two readers are visual: `FUN_00576d80` and 0x57493D. The accessor callers (`FUN_004781c0/f0`, `FUN_00478210`: 0x479xxx, 0x52F610, 0x52FB57, 0x53AF9F) and the slot-record bit tests (0x47999A, 0x479A81, 0x479BDE) are outside the effect and draw code, so no part of the look lives outside slots 10-12 [med].

### 3.2 The aura [high for the code, med for the look]

- **Slot type.** `FUN_00576d80(actor)` (stdcall) returns the attached-effect slot type `{-1, 10, 11, 12, 10}[+0xFC]` (values above 4 give -1). 0x57493D in `FUN_005745e0` (the motion-driven spawner, called from 0x4E2155 with the manager `[0x75C594]+0x2F84`) opens that type with `FUN_00574310`.
- **Per type** (init table built at 0x574386, indexed `[esp+4*type+0xC]` at 0x574597; update table at 0x576930):

| +0xFC | Type | Init | Update | Effect |
|---|---|---|---|---|
| 1 (and 4) | 10 | 0x57B520 (no-op) | 0x579710: `FUN_00577fc0`, respawns effect **169** (0xA9) | 169: one sprite, texture 64, red (BGRA `40 40 ff c8`) |
| 2 | 11 | 0x579750: `FUN_00577860(actor, slot, 0xAA)` | 0x579770: `FUN_005778d0` keeps it on bone 1 | 170: texture 1 + texture 64 red (`00 00 ff b4`) |
| 3 | 12 | 0x5797B0: `FUN_00577860(actor, slot, 0xAB)` | 0x5797D0: as type 11 | 171: texture 1 (blend 3) + texture 61 red (`40 40 ff 64`) |

  Each update ends with `FUN_00576d80(actor) == its type`, so the slot closes once the level changes. The helpers need only the actor's model (`+0x34`) and bone 1 (`FUN_00578340`), nothing officer-specific. Colours read from the G1FX sprite headers as BGRA (D3DCOLOR); the stock Renbu aura's `be ff f0` reads as pale cyan the other way, so the byte order is [med].
- **Patch:**
  - the three calls to `FUN_00576d80` (0x579740, 0x579796, 0x5797F6) go to `RageType`. For a human player (`+0xE8 & 3`, or one of the two player actor addresses) with the Tome timer `+0xE0 > 0` and `tome_aura` on, it returns 12 (`tome_aura = 1`) or 11 (`tome_aura = 2`); otherwise the stock result. Same ABI: stdcall, one argument, and the callers read only eax (`cmp eax, type; sete al; ret 4`);
  - `PlayerFrame` calls `FUN_00574310` (edi = type, stdcall(manager, actor), ret 8) every frame while that holds. The opener skips a slot already open for the same type and actor (loop 0x574351..0x574372). `FUN_0057da40` runs before the slot update `FUN_00576920` in the same effect pass (0x5740FC, 0x574102), so the slot is kept from its first frame;
  - when the timer ends, `RageType` gives the stock type again and the game's update closes the slot. A stock rage level on the player (a scenario that enrages slot 0/1) is closed during the Tome and reopens at the next motion change (0x57493D).
- **Visual only:** `+0xFC` is never written, so the attack/defence/damage scaling of §3.1 does not apply. The effect pool counts (`efffix.bin` +0x200): 169 = 20, 170 = 10, 171 = 5 instances, shared with enraged officers.
- **Signatures:** the three call sites, the `FUN_00576d80` and `FUN_00574310` prologues, and the init table entries of types 11 and 12 (`C7 44 24 38 <0x579750>`, `C7 44 24 3C <0x5797B0>`). Log line: `tome aura: hooked`.
- **Settings:** `tome_aura` 0 off, 1 level 3 (Lu Bu at Hu Lao Gate), 2 level 2 (Xiahou Yuan at Tong Gate / Mt Ding Jun). Native overlay and ReShade page: Gameplay, "Tome aura".

### 3.3 The evolved outfit's lightning (`evolved_aura` 1)

`src/game/evolved_aura.cpp`, offline test `tests/evolved_aura_test.cpp`. A player who wears outfit 8 (Strikeforce, evolved; `more_outfits.md` §16) has a coloured aura for the whole battle. The setting is 0 off, 1 lightning (this section, default), 2 energy flames (3.4), 3 both. The author has played with the lightning and likes it.

- **What is used.** Slot type 12 with effect 171, as for rage level 3. `RageType` and `PlayerFrame` ask `EvolvedAuraWanted(actor)` first. It is true if the setting is on, the actor is one of the two player units of the battle, his loaded outfit is 8, he has a model, and his health `+0x104` is 1 or more. `+0xFC` and all other fields of the actor are only read.
- **Each instance has its own colours** [high, run offline]. The instance pointer is `[[0x75C594]+0x500+4*id]+4*index`; the slot keeps `index << 16 | id` at +0xC. The way to the colours:
  - instance+0x14 → object; object+0x88 → list of particle effects; effect+0x70 → a private copy of the definition;
  - definition+0x10 = number of sprites, +0x20 = relative table of sprites; sprite+0x14 = relative offset of the header;
  - header+0x18 = blend, +0x1C = texture, +0x20 = colour (ARGB dword).
  - A spawn (`FUN_0058D790`) sets the RGBA multipliers of the emitters again (emitter+0x24, with the stage's tint), but not these colours. Particle colour = colour × multiplier.
- **Blend modes** [high]: the table at 0x6E62C0 is copied to renderer+0xD0. 0 = alpha, 1 = additive (source alpha), 2 = additive (one), 3 = subtractive (source alpha), 4 = subtractive (one). That the header's number is the index into this table is [likely]. Effect 171 has one subtractive sprite (`80FFD2`, takes away green and blue) and three additive ones (`FF4040`).
- **Recolour.** The init entry of type 12 (0x5743E6) goes to `Init`, the only spawner of effect 171 that was found (`push 0xAB` at 0x577DB6 is a sound number, [likely]). After the game's init:
  - for the evolved player, the additive sprites get the colour of the file. The subtractive sprite gets the complement, so white takes nothing away. `strength` scales the opacity;
  - for all others, an instance that was painted before gets its stock colours back first. `EvolvedAuraFrame` also does this as soon as a painted instance is free.
- **Why this way.** A new effect id needs changed effect files and a larger table. The emitter multipliers are written again at each spawn, and red has too little green and blue to multiply. A different texture would change every user of that texture.
- **Colour file** `mods\outfits\<officer>\8\aura.txt`, at most 1024 bytes of plain text, read each time the aura starts:

  ```
  # comment
  color = 9FD8FF
  strength = 70
  ```

  `color` (RRGGBB, not black) is necessary; `strength` (10-100, percent of the stock opacity) is optional. `flame` is only for the energy flames; `lightning` (RRGGBB) and `lightning_strength` (10-100) are only for the lightning, in place of `color` and `strength` (`evolved_glow.md` §3). An unknown name, a name that is there twice or a bad value refuses the whole file, with a line in the log. White is used then, and also when there is no file.
- **Together with other effects:**

| Case | Result |
|---|---|
| Tome aura (all modes), enraged player | One aura only, the outfit's. With the setting off, theirs comes back |
| Setting changed while a slot of type 12 stays open | `RageType12` closes a slot with the wrong look for one pass, and `PlayerFrame` opens the right one |
| Renbu aura, Musou-full glow | Other slot types and effects; both are drawn as well |
| Death | The aura closes when health is below 1 |
| Two players | Each has his own instance and colour |
| Riding | The aura follows bone 1 of the rider's model, as for an enraged officer on a horse. Not seen in the game |
| Cutscenes | The aura is in the same slot pass as all attached effects. It shows where the event uses the player's own unit and that pass runs. Not seen in the game |
| More than five auras of effect 171 at once | The pool has five. The game then takes instances that are in use, from number 0 on, and the player usually has number 0. His aura then turns red or jumps to an enemy, and it stays so until the setting is switched off and on. The stock scenarios set rage level 3 only six times in all |

- **Menus.** There is no aura on the select screen and in the officer viewer. The effect manager `[0x75C594]` and its pools are made at battle load (`FUN_00406700`) and freed after it (`FUN_004068A0`). The menus would need the effect files in memory, a manager with its pools, a slot pass for the preview's unit, and the update and draw pass of the effects in the menu's scene.
- **Log:** `evolved_aura: lightning ready (evolved_aura=1: ...)`, then `evolved_aura: player 1, officer 10: colour 9FD8FF, strength 70` at each start of the aura.

### 3.4 The evolved outfit's energy flames (`evolved_aura` 2 and 3)

They are drawn by the mod and use no effect of the game: `evolved_glow.md`. An earlier version with effect 249 in slot type 11 is gone, so slot type 11 is only the red aura of rage level 2 again.

## 4. Renbu (`renbu_mode`)

### 4.1 Gauge and level [high]

- **Thresholds** `0x74D6D8` = 100, 400, 950, 1001. The level is the count of thresholds ≤ the gauge (0..3), capped at `+0x11C`.
- **Helpers** (esi = actor+0x118):
  - `FUN_004f5310`: set, with xmm1 = value; clamps to 0..1000 and recomputes the level.
  - `FUN_004f5390`: add.
    - The cap is `thresholds[max] - 1.0`, so the gauge never enters a locked level.
    - Positive gains are multiplied: players (eax = 5) by the combo-hit table (counts at 0x75607C, multipliers 1.0..5.0 at 0x75608C); AI by 2/4/8/16/32 (0x7560AC, index from the officer slot +0x30C).
  - `FUN_004f54b0`: drop one level.
- `FUN_004e18a0(ecx = actor, float)`: AddRenbu. It does nothing while `+0xD8 > 0`, or while `+0xE0 > 0` with `+0x150 == 1`.
- `FUN_004e1930`: returns the effective level, which is 3 while the Renbu item (`+0xD8`) or Swift Attack runs, else `+0x11D`. Not in a normal Musou attack (corrected 2026-12-25, see the row of `+0xD8` in the first table).

### 4.2 Unlocked maximum [high]

`FUN_004feb70` (actor init):
- **Unit id 0x1D1/0x1D2** (players 1 and 2): calls `FUN_004feee0(player, 0, ...)`. With param_2 = 0 that sets:
  - gauge 0 (`FUN_004f5310`);
  - `+0x11C = HasSkill(0x17) ? 3 : HasSkill(0x16) ? 2 : 1`;
  - `+0x11D = 0`.
- **Everyone else** (AI officers): `+0x11C = 3` (0x4FECCA).

"Base characters have 2 levels" = levels 0-1 (ranks 1-2). Rank 3 = level 2, "highest rank" (infinite) = level 3. The max is read from the skill bits at each battle start; it is not a separate save field.

### 4.3 Build-up, decay and losses [high]

| Path | Site | Who | Effect |
|---|---|---|---|
| Time decay | `FUN_0051c060` loop, call at **0x51C159** to `FUN_0051bf10(eax = actor+0x100, byte chains-skill)` | players only (`+0xE8 & 3` at 0x51C09F) | After 1200 (2400 with skill 0x40) dt units: `gauge -= {0.05, 0.15, 0.25, 0.167}[level] * dt`. Skipped with skill 0x47 (horse), during Swift Attack and during a Musou attack. |
| Level drop on hit | **0x50C53C** to `FUN_004f54b0` (esi = actor+0x118) | any actor (hit flag bit 18) | drops one level |
| Gauge loss on hit | **0x50C5AF** to `FUN_004e18a0(-{19, 55, 91, 10}[level])` (0x756844) | any actor (hit flag bit 6) | |
| Gains | `FUN_004e18a0` from 0x4EB706, 0x4EB78C, 0x4F6ED4, 0x4F70EE, 0x50C1A4, 0x50C37A | any actor | all positive (1000, 1.0, `{10, 28, 50, 5}`) |
| Level-change burst | `FUN_0057c920` | players | Watches `+0x11D` and opens slot type 0x23 (up) or 0x24 (down): effects 133/134 and a sound. |

### 4.4 Patch (renbu_mode = 1)

- **Per-frame fill (second build).** `PlayerFrame` (§2.2) raises a player's gauge to `thresholds[max] - 1` (99, 399, 949, or 1000 for level 3) through the game's setter `FUN_004f5310` whenever it is below. It runs every frame for each human player with a model, so the battle starts at the unlocked maximum from the first effect frame. Skipped while `+0xD8 > 0` (Musou attack) and during Swift Attack, where the game forces level 3 itself (`FUN_004e1930`). It only raises: the setter caps the level at `+0x11C`, so a higher gauge (Swift Attack gives 1000) is harmless.
- **0x51C159** goes to `Thunk_Decay`: for players it calls the setter with the same cap in place of decaying. This was the only fill in the first build.
- **0x50C53C** goes to `Thunk_Drop`, and **0x50C5AF** to `Thunk_Loss`. Both return at once for players (`+0xE8 & 3`), so the level never dips and the level-down/up burst does not fire on hits. AI actors go to the stock functions.
- **Thunks:** naked stubs. They read the setting through a pointer (`&config::Get().renbu_mode`, set before the retargets). Each counts its player hits with `inc dword ptr [counter]` after its last flag test. The two hit stubs touch no XMM register (the caller at 0x50C505 keeps xmm6 live). The setter clobbers eax, ecx, edx and xmm0-xmm3; `SetGauge` saves esi.
- **Signatures:** each call site's E8 target, the setter's first 6 bytes and the threshold table. Log line: `renbu hold: hooked`.
- **AI officers:** their decay never runs (player-only loop), and every hook passes them through.
- **Level-up burst at battle start:** the first fill takes the level from 0 to the max, so `FUN_0057c920` plays the level-up burst and sound once at the start of each battle (and after anything that resets the gauge).

### 4.5 Why the first build did not hold on the PS2 maps [low: not settled statically]

The first build filled only inside the time-decay call at 0x51C159. That call is reached only through all of these (`FUN_0051c060`, called every frame from 0x4E9106):

1. the unit is in the active unit list `[[battle+0x10]+0xC]+0xF7F78..+0xF7F80`;
2. `actor+0x38 < 0x96` (0x51C093); the same test skips the rest of the per-unit update;
3. `actor+0xE8 & 3` (0x51C09F);
4. not `HasSkill(0x47)` (0x51C114): a plain bit test of the skill array, no horse test in this caller;
5. not Swift Attack, not a Musou attack.

Gates 1, 2 and the caller's own gate (0x4E90D2: `[0x75C40E]` and battle-descriptor bits 20 and 3) also run the per-unit update, so a failure there would break much more than Renbu. That leaves 3-5, the skill bits and `+0x11C`. Another reading of the report fits too: `+0x11C = 1` (the officer lacks "Unlocks Renbu Rank 3"). The first build then fills to 399, which is level 1, exactly "level 1 at the start". Skills are per officer, so the difference could be the officer, not the map. No map-dependent input to any of these was found.

The per-frame fill (§4.4) does not depend on 1-5 except that it waits out a Musou attack or Swift Attack (it finds players by address), so it holds on any map, provided `+0x11C` is what the skills say. The diagnostic line (§4.6) settles the rest.

### 4.6 Diagnostic line

Written by `PlayerFrame` per human player: once when the player's model appears or after a gap of over 2 s, such as a loading screen (`(spawn)`, read before that frame's fill), and then every 10 s, while `renbu_mode` or `tome_aura` is on:

```
renbu diag (spawn) p1: char 16 map 27 slot 0 max 1 lvl 0 gauge 0.0 flags 00000001 skills 16/17/40/47 0000
  musou 0.0 tome 0.0 type 1 rage 0 | mode 1 aura 0 | fills frame 0 decay 0, skipped drop 0 loss 0, aura opens 0
```

(one line in the log). char = `[0x75C434]+0x8C+i*0xF8`; map = battle map id `[0x75C4DC]+0x10`; slot = `+0x38`; max/lvl/gauge = `+0x11C/+0x11D/+0x118`; flags = `+0xE8`; skills = bits 0x16, 0x17, 0x40, 0x47 of `+0x14C`; musou = `+0xD8`; tome = `+0xE0`; type = `+0x150`; rage = `+0xFC`. The counters are totals since game start (compare successive lines): frame fills, decay-hook fills, skipped hit drops and losses, aura slot opens.

How to read it:

| Seen on a PS2 map | Meaning |
|---|---|
| max 1, lvl 1, gauge 399, skills 16/17 = 00 | the hold works; the officer has not unlocked Rank 3 |
| lvl below max, `fills frame` rising | something drains the gauge every frame; the frame fill restores it (look at what) |
| `decay` stays 0 on a PS2 map but rises on a PC map, skill 47 = 1 | gate 4 (horse-skill bit) |
| flags `& 3` = 0 | the player flag differs: the decay and hit hooks pass the officer through (hits then cost levels for a frame); the frame fill and the aura still work (by address) |
| max differs from the skills (e.g. max 1 with skill 16 = 1) | `+0x11C` set by another path on that map (`FUN_004f5910` restores Musou/Renbu from a saved block at 0x4F5964) |

## 5. How to check in game

1. Log: `renbu hold: hooked`, `tome aura: hooked`, `musou glow: hooked`, then a `renbu diag (spawn)` line per player at each battle start.
2. **Musou glow:**
   - With `musou_glow = 1`, fill the Musou gauge: the blue wisps appear.
   - Switch to Off in the overlay (Gameplay): they vanish within a frame. The "full" chime and the gauge flash stay.
3. **Tome aura:** set Gameplay > "Tome aura" to "Level 3 (Lu Bu, Hu Lao Gate)", then use a Tome (special attack).
   - Expect the enraged aura of an enraged officer around your officer for the duration, with no stat change; log: `tome aura: hooked` and `aura opens` rising in the diag line.
   - When it ends: the aura goes within a frame.
   - Compare "Level 2 (Xiahou Yuan, Tong Gate)" with an enraged officer of that level, and level 3 with Lu Bu at Hu Lao Gate.
4. **Renbu:** set Gameplay > Renbu = Held.
   - With a base officer, a new battle should show Renbu rank 2 from the start, on PC and PS2 maps alike. Wait more than 20 s without attacking: no decay. Take hits: no drop.
   - With "Unlocks Renbu Rank 3": rank 3. With "Unlocks the highest Renbu rank": infinite, with the lightning aura.
   - Switch back to Stock mid-battle: decay resumes after the usual delay.
   - Enemy officers' combos are unchanged.
