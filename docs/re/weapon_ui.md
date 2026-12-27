# Weapons in the menus: art, names, stats and effects for the six new movesets

The ported Ma Chao fights with his PS2 great sword, but the Personal > Weapon screen still showed the PC spear. This page lists every per-weapon thing the PC game shows or uses, where the PS2 equivalent is, and what was converted. It covers Zhang He (20), Cao Pi (22), Taishi Ci (23), Ling Tong (27), Ma Chao (30) and Yue Ying (40).

The work is static: the Ghidra output `extracted/re/DW6_WIN.exe.decomp.c`, the exe (read-only, through `tools/re/pe_read.py`), `extracted/pc/`, the PS2 entries and `SLUS_217.74`. Nothing was tested in game. Confidence is marked **[high]**, **[med]** or **[low]**.

## Summary

| Item | PC source | PS2 source | Status |
|---|---|---|---|
| Weapon card art (3 per officer) | **Two copies.** `ui/chara/charaCC.lzp` texture 0, and `ui/camp_e.lzp` texture 3+CC | Entry **24**: 123 TIM2 of 128x88, index 3·CC+v | **Converted** (2x upscale): `extracted/port/ui/mods/ui/chara/charaCC.lzp` and `mods/ui/camp_e.lzp` |
| Musou narration art (shows the weapon) | `ui/narration/charaCC.lzp` (512x512) | Entry **1437**: 41 TIM2 of 256x256, index CC | **Converted** (2x upscale): `mods/ui/narration/charaCC.lzp` |
| Weapon names | Exe strings through the pointer table at VA **0x750558** (row = 3·CC+v) | ELF pointer table at file 0x27a220 | **Patch table ready** (`weapon_names.csv`). The DLL has to apply it at runtime. |
| Weapon descriptions | none exist; the card shows name, power and effects | none | nothing to do |
| Attack power | Exe byte table at **0x716f78** (60/64/56 by variant, the same for every officer) | Identical table in the ELF (file 0x2b02a0) | nothing to port |
| WeaponData rows | `action/weapon/model/WeaponData.bin` | Entry 14 | done earlier (`port_weapon_tables.py`). Byte 3 is unused, see 3. |
| Weapon "effects" (Air Wave … Flash) | Ability bits in each saved weapon (+0xC) | same | nothing per weapon id; works with any model |
| Element (fire/ice/lightning) visuals | per attack and per skill, not per weapon | same | carried by the moveset port; PS2-only effect ids are still missing (weapons_hits_effects.md §3) |
| Portrait in `charaCC` (720x720) | Ma Chao's spear shaft shows behind his shoulder | PS2 busts (1442) are framed tighter and show no weapon | **needs work** (manual retouch), low priority |
| Character-select busts (`charasel_e` 2–8), PS2 busts (entries 21, 1442) | checked: no weapon visible for the six | — | nothing to do |
| Musou stage-select renders (`stsel_e`, 17 officers) | the six are not in it | PS2 1439 (23 renders, includes the six with PS2 weapons) | belongs to the Musou-mode port |
| 3D model per variant | One archive slot per clone officer, so model ids 93/94/95 all load W093 | three different meshes (755/756/757) | **mismatch.** The menus now show three weapons and names, but battle shows one mesh: the converted variant 0 (PS2 755, 741, 744 → "Ruination", "Heaven's Blade", "Wolf Slayer"). See weapons_hits_effects.md §2.3. |

## 1. Weapon card art

### 1.1 How the exe picks a card [high]

Every weapon card is drawn by **`FUN_00570580`**: the card, the power number, the name and up to five effect labels. Its first data argument is a weapon record from the save, 16 bytes:

| Offset | Field |
|---|---|
| +0 | row (WeaponData row = 3·char + variant; 0xAE = none) |
| +4 | power bonus |
| +8 | unknown (copied to the battle actor by `FUN_004feee0`) |
| +0xC | effect bits |

The equipped slot is `officer + 0xA0`. The records start at `officer + 8 + slot·0x10`, and the officer stride is 0xA8.

The card sprite is a 16-byte record `{u16 texture index, u16 sprite id, u16 x, y, w, h, u16 atlas w, h}`. UVs are computed by `FUN_0055b4f0` as `x / atlas_w` and so on, from the **record's** atlas size, not from the size of the loaded texture.

There are four call sites. All are found by scanning for `E8` calls to 0x570580.

| Call | Caller | Sprite | Bank |
|---|---|---|---|
| 0x570d85 | `FUN_00570d50` (from `FUN_005696c0`) | `0x713850 + (row % 3)·0x10` | `ui/chara/charaCC.lzp` (station Personal > Weapon list) |
| 0x5eefb1 | `FUN_005eedf0` | `0x713850 + (row % 3)·0x10` | `ui/chara/charaCC.lzp` |
| 0x5e77ad | `FUN_005e7620` (from `FUN_005e22e0`) | `0x70f178 + row·0x10` | `ui/camp_e.lzp` |
| 0x56989b | `FUN_005696c0`, the same function as the `FUN_00570d50` call; the mode at `this+0x852c` picks the path (< 2 → `FUN_00570d50`) | `[this + 0x8534 + (row % 3)·4]`, a per-screen triplet. Its setter was not found statically; no code holds imm32 0x713860/0x713870, and only 0x570d72, 0x5eefa0 (0x713850) and 0x5e778d (0x70f178) reference the tables. | unknown [med] |

The exe holds exactly **126** sprite records of size 256x168: 3 in 1024x1024 atlases (the chara bank) and 123 in 256x512 atlases (camp_e). No other 256x168 card sprite exists [high]. A different-sized card drawn through the 0x56989b path is not ruled out [med].

**Chara bank** (`ui/chara/charaCC.lzp`, archive 114+CC, loaded by `FUN_00571da0` through `FUN_00572d30(0x72 + id)`). Sprite table at 0x713840, tex = texture index:

| Record | tex, id | Rect | Content |
|---|---|---|---|
| 0x713840 | 0, 0 | 0,0 720x720 | portrait; also on the loading screen (0x5AB493) and after a battle (0x60A9A5), for both players |
| 0x713850 | 0, 1 | **720,336** 256x168 | card, variant 0 (green) |
| 0x713860 | 0, 2 | **720,0** | card, variant 1 (gold) |
| 0x713870 | 0, 3 | **720,168** | card, variant 2 (blue) |
| 0x713880 | 0, 4 | 0,720 392x112 | name plate |
| 0x713890 | 1, 5 | 0,0 200x208 of the 256x256 RGBA8 | diamond icon |

The atlas therefore shows gold, blue, green from top to bottom, but **variant v = row % 3 maps to green, gold, blue**.

**Camp bank** (`ui/camp_e.lzp`, archive 40). Texture 3+CC is 256x512 DXT5 with three cells at y = 0, 168, 336 for v = 0, 1, 2 (green, gold, blue). Records 0x70f178 + row·0x10 run from tex 3 (sprite 7) to tex 0x2B.

### 1.2 The PS2 art [high]

PS2 entry **24** (raw, 1,763,328 bytes) is 123 back-to-back TIM2 pictures of 128x88, 8-bit with CLUT. Picture 3·CC+v is officer CC, variant v, in the same green, gold, blue order.

The mapping was checked against Zhao Yun (10), whose weapons the PC did not change. PS2 24[30..32] downscaled from the PC cells gives a mean absolute error of 6–7/255 on the diagonal and 26–31 off it, at offset (0,0).

The PC art is the same painting at 2x:
- The PC opaque card is 248x158 at (722,1).
- The PS2 card is 124x78 (plus a half-covered edge row) at (1,1).
- The PC adds a slightly longer drop shadow.

So **PS2 rows 0–83 at 2x fill the PC cell 256x168 exactly.**

The PS2 cards for the six show the PS2 weapons: Zhang He's claws, Cao Pi's straight sword, Taishi Ci's twin rods, Ling Tong's three-section staff, Ma Chao's great sword and Yue Ying's arm crossbow. The PC cards show the clone weapons (spear, PC sword, trident, halberd, spear, bow).

**Resolution.** The PS2 source is 128x88 against a 256x168 PC cell, so the converted cards are 2x Lanczos upscales and are visibly softer than the PC originals. The clean native sources are kept for a later upscale pass (see 1.5).

### 1.3 How the exe loads `ui/*.lzp` (why the files stay LZP2) [high]

`FUN_00572d30(archive id)`:
1. `FUN_00402270(id)` returns the raw entry bytes. These archive entries are stored with zsize 0; the LZP2 wrapper is in the file itself.
2. It reads the size at **+8**.
3. It allocates that size and calls `FUN_00520e80(dst, src)`, which decodes **one block starting at +0x10, without checking the `LZP2` magic**. Hand-disassembled from 0x572d72–0x572da7.
4. `FUN_00572c50` then parses the G1T.

A plain G1T loose file would be decoded as a control stream (its +8 is the G1T file size), so **an uncompressed G1T is not accepted**. Every stock UI bank checked is a single block: chara20/30 and camp_e (11 MB decompressed in one block).

The tool re-wraps each bank with `tools/linkdata/lzp2.py compress(data, block_size=len(data))`: one block, literals + fills + matches. The output is about the stock size, for example chara30 at 356,352 against 353,440 bytes stock. Each file is round-tripped through the decoder.

### 1.4 What was built (`tools/ui/weapon_cards.py`)

```
python -I tools/ui/weapon_cards.py               # cards: 6 chara banks + camp_e
python -I tools/ui/weapon_cards.py --narration   # Musou narration art (section 1.6)
python -I tools/ui/weapon_cards.py --check       # re-verify the written banks
```

- Decompresses the stock bank and **re-encodes only the DXT5 blocks under each 256x168 cell**. All cells are 4-pixel aligned: x 720 or 0, y 0, 168 or 336. The encoder is `_alpha_block` / `_color_block` from `tools/weapon/g1t_write.py`.
- Every other byte stays identical to stock. The tool verifies this: 0 bytes differ outside the cells in all seven banks.
- `tools/weapon/g1t_write.build_g1t` is **not** used. It writes a one-texture weapon bank. Its texture header ends `00 10 21 00` (the weapon form), against `00 10 01 00` in the UI banks, and it has no multi-texture table.

Outputs in `extracted/port/ui/`:

| Path | What |
|---|---|
| `mods/ui/chara/charaCC.lzp` (CC = 20, 22, 23, 27, 30, 40) | copy to `<game>\mods\ui\chara\` |
| `mods/ui/camp_e.lzp` | all six in one file; copy to `<game>\mods\ui\` |
| `ps2_cards/cCC_vV_128x88.png` | clean PS2 source, alpha 0–255 (PS2 0x80 = 255) |
| `ps2_cards/cCC_vV_256x168.png` | the 2x cell that was encoded |
| `preview_cards.png` | columns: chara stock, chara ported, camp_e stock, camp_e ported |

`--src DIR` takes replacement 256x168 PNGs named `cCC_vV_256x168.png`, so an external upscaler's result can be dropped in without touching the code.

### 1.5 Higher resolution later [med]

The sprite records carry their own atlas size (1024x1024 and 256x512), and `FUN_0055b4f0` divides by those numbers. A bank whose texture is 2x larger with the content scaled 2x should therefore map the same UVs. The loader already handles 2048x1024 and 1024x2048 (`charasel_e`, `option_e`). 4096 is untested.

For 4K UI, the card cell would become 512x336 inside a 2048x2048 chara texture. The whole atlas has to be scaled, because portrait and name plate share it. This needs one in-game test with one bank first (`docs/re/ui.md`).

### 1.6 Musou narration art (`ui/narration/charaCC.lzp`) [high mapping, med usage]

- **The file.** One 512x512 DXT5 full-body render, loaded by `FUN_005ae740` as archive 0x31+CC for the narration scene table at 0x711809 (5 bytes per scene, up to 4 characters).
- **Where it shows.** The six appear in other officers' Musou narration scenes. The PC renders show the clone weapons (Ma Chao's spear, Yue Ying's bow).
- **PS2 source.** Entry **1437** holds 41 TIM2 of 256x256 in officer order: the same art at half size (Zhao Yun fit: mean error 6.1 at offset 0, scale 2). For the six it shows the PS2 weapons.
- **Built.** `mods/ui/narration/charaCC.lzp`, a full-texture 2x upscale. Sources are in `ps2_narration/`.
- **Resolution.** Stock narration art is native 512x512. The six are now 256 sources upscaled 2x, so they will look softer next to the other officers until the upscale pass.
- **Related, not built.** PS2 1439 holds 23 Musou-mode action renders of 512x512, including the six new Musou characters. The PC counterpart is the 17 pairs in `ui/stsel_e.lzp`. This belongs to the Musou-mode port (stage select), not to the weapons.

## 2. Weapon names [high]

The names are **exe strings**, drawn with the font. No texture or `.mes` file holds them; `name_e.lzp` is person and unit names only. The `.data` pointer table at **VA 0x750558** is `char *name[123]`, indexed by WeaponData row.

There are five readers:
- 0x5692a3 `FUN_00569100`
- 0x56ee2e `FUN_0056ec90`
- 0x570742 `FUN_00570580` (the card)
- 0x5e9472 `FUN_005e9320`
- 0x5f429b `FUN_005f4160`

The PS2 ELF has the same table at file 0x27a220 (VA 0x379a20). Diffing all 123 rows, **exactly the 18 rows of the six differ**:

| Officer | Row | PC | PS2 |
|---|---|---|---|
| Zhang He | 60/61/62 | Splendor / Mystery / Ostentation | **Phoenix Talons / Dragon's Claws / White Tiger** |
| Cao Pi | 66/67/68 | Havoc / Mayhem / Chaos | **Heaven's Blade / Kingdom's Pride / Leader of Men** |
| Taishi Ci | 69/70/71 | Rage / Savage / Tsunami Trident | **Wolf Slayer / Tiger Slayer / Apollyon** |
| Ling Tong | 81/82/83 | Flying / Rising / Lofting Nimbus | **Cyclone / Typhoon / Hurricane** |
| Ma Chao | 90/91/92 | Ironhorse / Dragonrun / Warsteed Glaive | **Ruination / Storm Breaker / Mountain Mover** |
| Yue Ying | 120/121/122 | Emerald Dew / Veil / Mist | **Jade Crescent / Sapphire Crescent / Opal Crescent** |

**Change to make (needs work, in the DLL).** At startup, write 18 pointers to static strings at `0x750558 + 4·row`. The table is in writable `.data`, so no `VirtualProtect` is needed. `extracted/port/ui/weapon_names.csv` (from `tools/ui/weapon_names.py`) lists slot VA, old string VA, old and new name.

Notes on the new strings:
- Only characters the PC already uses: letters, space and the apostrophe, as in "Dragon's Might".
- The longest new name, "Sapphire Crescent", is shorter than the PC's "Battle Master Blade".
- An in-place exe string edit would not fit ("Splendor" has 8+1 bytes).
- Existing saves need nothing: they store the row, so names and cards change everywhere at once.

## 3. Weapon stats [high]

- **Attack power** shown on the card and used in battle = `table[row] + record.bonus`, capped at 100. The table is a byte array at **0x716f78**: 60/64/56 for variants 0/1/2 for all 123 officer rows, then 0 for rows 159–170 and 60/64/56 at 171–173.
  - Readers: `FUN_00570580` (card), `FUN_00431360` (scales damage by power/100) and `FUN_0052d390` (attack formula; Ghidra shows the table as a string literal `"<@8<@8…"`).
  - The PS2 ELF has the **identical** table at file 0x2b02a0, so there is nothing to port.
- **WeaponData byte 3** is 60/70/50 on PC and 60/64/56 on PS2 for every row. The PS2 values are the exe table's. On PC the byte is a stale copy that nothing reads:
  - The three readers of `WeaponData + row·0x10` (`FUN_004eeab0`, `FUN_004eed40`, the loop at 0x4f0570) read only bytes 0 and 1, the model ids.
  - `port_weapon_tables.py` keeps the PC value. This is correct, and it closes the "byte 3" question of weapons_hits_effects.md [med: no reader found by pattern search].
- **WeaponData bytes 0–2** (model ids, grip class) for the six are already ported (`extracted/port/weapon/WeaponData.bin`; weapons_hits_effects.md §1.2).
- **Not checked:** whether the weapon-drop roll (power bonus range, which effect bits a weapon can roll) depends on row or character. If it does, PC and PS2 would need comparing there too. Low priority: both games share the power table.

## 4. Weapon effects, elements and the replaced models

### 4.1 Weapon "effects" are save data, not per weapon id [high for the menu, med for battle]

The card's effect list is the 10 bits of record +0xC. Bit k is drawn as label cell `0x47 + k` of a 4x23 grid:
- `FUN_0056daf0` → `FUN_00566ba0`
- sprite 0x713048: `station_e` texture 26, rect 0,0 512x736, cell 128x32; 0x5C = none

The ten bits are, in order: **Air Wave, Mystic Seal, True Musou, Leech, Concentration, Balance, Berserk, Renbu Spirit, Arrow Sight, Flash**. They belong to each weapon the player picks up, not to the weapon id or the model. No asset is needed.

**Battle side (traced 2026-12-24).** `FUN_0060df20` builds the unit's 80-bit ability list (battle record +0x7C): learned skills, the equipped weapon's ten bits as ids 0x39-0x42, the horse's eleven bits as ids 0x43-0x4D. Combat code asks for an id through vtable +0xAC. Section 4.1b has what each one does.

### 4.1b What the ten attributes and the attack number do [read from the code, not measured in game]

**Base damage** (0x4DAB61-0x4DAB9F): `attack^2 * move power / defence^2`. Attack = officer's attack stat * weapon attack / 100 (`FUN_00431360`), so weapon attack counts squared: 120 against 100 is x1.44. The multipliers below stack by multiplication (`FUN_004db1e0`).

**Weapon attack** = byte table 0x716F78 (60 / 64 / 56 for the three weapons; WeaponData byte 3 with 60/70/50 is a stale copy nothing reads) + the record's bonus, cut to 100 in `FUN_00570580` (card) and `FUN_00431360`. `FUN_0052d390` is the AI path: base table plus difficulty, no bonus and no cut at 100. `FUN_00431360` also cuts the product at 1000. A 120 weapon therefore needs both cuts raised; with only the first raised, an officer with 1000 attack gains nothing.

| Id | Attribute | Effect |
|---|---|---|
| 0x39 | Air Wave | Sends a wave (bullet type 0x51) during attack actions, once per action. Its power was not read. |
| 0x3A | Mystic Seal | Raises elements: a frozen target takes x1.4 instead of x1.2; damage over time from the other two elements x1.5. |
| 0x3B | True Musou | Musou is always the true one; normally only with life below 101. |
| 0x3C | Leech | Hits of 50 damage or more on officers (unit byte +0xA below 0x2F) heal 25% of the damage, at most 5 per hit. |
| 0x3D | Concentration | Musou damage x1.5, gauge spent x2 (`FUN_004e19f0`). |
| 0x3E | Balance | +6 on the starting value of a weapon deadlock (40-45, -8 to +4 by difficulty). |
| 0x3F | Berserk | Damage dealt x1.5, damage taken x1.5. |
| 0x40 | Renbu Spirit | The chain counter holds 10 s instead of 5 s; the gauge starts to drain after 20 s: 40 s with it (60 units = 1 s). |
| 0x41 | Arrow Sight | Deflects arrows while attacking. |
| 0x42 | Flash | 10% chance per hit, 20% when the target's life is below 101, that the damage equals the target's maximum life. On officers it is a bonus instead, see below (0x4DB0D0 leaves out unit bytes up to 0x2E and 0x43-0x47). |

On officers (unit byte up to 0x2E) a second roll in `FUN_004db150`, same chances, adds 0.2 x the target's maximum life to the hit (called from `FUN_004db6f0`, after all the multipliers).

**Officer stats** (`FUN_0060de10`): base + 12 per level after the first (+588 at level 50) + skill tree nodes, each cut at 1000. With the whole tree at level 50, only Lu Bu has 1000 in all four. Attack for the others runs from 921 to 999, so raising all to 1000 is worth up to about 18% damage.

### 4.2 Fire, ice and lightning [med]

CORRECTED (mythic_weapons.md 1.1): a weapon record does have an element, at +8 (fire, ice, lightning; the card draws its icon). The older notes below only show that no attribute NAME is elemental:
- The exe's elemental strings are skill descriptions ("Nullifies fire elemental attacks", Volley fire/ice/lightning arrows, "Increases the damage of the special attack, Fire").
- No elemental name appears among the weapon effects.

Elemental hits are properties of **attacks** (moveset sec1 records and their bullet and effect ids) and of skills. For the six they arrive with the moveset port. Their visuals depend on the PS2-only effect ids 294–309 that are not on PC yet (weapons_hits_effects.md §3).

### 4.3 Nothing in the effect or visual code depends on the weapon model's joints for the six [high]

| Mechanism | What it keys on | Joint dependent? |
|---|---|---|
| Hit volume and swing trail | `WeaponModelData[model id]` box in the hand-bone frame (`FUN_00520370`, `FUN_0058b340`) | No. Ported PS2 boxes, done. |
| Flexible-weapon hit chains | WeaponData row / 3 in {1, 2, 13, 15, 38, 39} | Not the six |
| Weapon chain physics object (`weapon+0x94`, run by `FUN_004e14d0` → `FUN_004f0c00` / `FUN_004f3000`, the latter reading up to 11 weapon joints) | Created by `FUN_004f95a0` **only for model ids 3–5, 0x30–0x32 and 0x75–0x77** | Not the six (ids 63–65, 69–74, 84–86, 93–95, 123–125) |
| Tint, colour and state propagation to the weapon objects (`FUN_004e1700` … `FUN_004e1800`, vtable +0x54/+0x88/+0x8C) | Whole object; material constants | No |
| Weapon-object animation (sec3/sec4 G1A) | Weapon skeleton bone ids | **Yes.** Already documented (weapons_hits_effects.md §5): only Zhang He, Ling Tong and Yue Ying have such banks. |

47 of the 105 stock weapon G1Ms are 1-joint rigid models, so 1-joint weapons are the normal case. A 1-joint great sword in W093 is fine where the stock 6-joint spear was: Ma Chao's model ids are not in the physics list, and his PS2 moveset has no weapon animation banks.

**What must be true:**
1. WeaponModelData rows 93–95 (and the others) hold the PS2 boxes. Done.
2. The model's root joint is the grip, with +X along the blade, in the same frame as the box.
3. No sec0 +0x14/+0x18 weapon-animation slot points at bones the model lacks. Already handled by the moveset port for the rigid three.

**In-game checks:**
1. Swing a normal string: the trail should run from the grip to the tip of the great sword, with no gap and no overshoot.
2. Hit enemies at the edge of the blade: they should register.
3. Use Musou with True Musou on a weapon that has it: the glow and trail should look like stock weapons.
4. Equip each of the three variants: same mesh, different boxes, per §2.3 of the weapons doc.

## 5. Per-character change list

All paths are under `extracted/port/ui/` unless stated; "mods" means copy to `<game>\mods\…`.

| Officer | File | Change | Status |
|---|---|---|---|
| all six | `mods/ui/camp_e.lzp` | 18 card cells (texture 3+CC) ← PS2 24 | **converted** (2x) |
| Zhang He 20 | `mods/ui/chara/chara20.lzp` | 3 cards: spear → claws | **converted** |
|  | `mods/ui/narration/chara20.lzp` | render with claws | **converted** |
|  | exe names rows 60–62 | Phoenix Talons / Dragon's Claws / White Tiger | **needs work** (DLL patch; table ready) |
| Cao Pi 22 | `mods/ui/chara/chara22.lzp` | 3 cards: PC sword → PS2 swords | **converted** |
|  | `mods/ui/narration/chara22.lzp` | render | **converted** |
|  | names rows 66–68 | Heaven's Blade / Kingdom's Pride / Leader of Men | needs work (DLL) |
| Taishi Ci 23 | `mods/ui/chara/chara23.lzp` | trident → twin rods | **converted** |
|  | `mods/ui/narration/chara23.lzp` | render | **converted** |
|  | names rows 69–71 | Wolf Slayer / Tiger Slayer / Apollyon | needs work (DLL) |
| Ling Tong 27 | `mods/ui/chara/chara27.lzp` | halberd → three-section staff | **converted** |
|  | `mods/ui/narration/chara27.lzp` | render | **converted** |
|  | names rows 81–83 | Cyclone / Typhoon / Hurricane | needs work (DLL) |
| Ma Chao 30 | `mods/ui/chara/chara30.lzp` | spear → great swords | **converted** |
|  | `mods/ui/narration/chara30.lzp` | render with great sword | **converted** |
|  | names rows 90–92 | Ruination / Storm Breaker / Mountain Mover | needs work (DLL) |
|  | `ui/chara/chara30` portrait | spear shaft behind the shoulder | needs work (manual paint-out; no PS2 equivalent) |
| Yue Ying 40 | `mods/ui/chara/chara40.lzp` | bow → arm crossbow | **converted** |
|  | `mods/ui/narration/chara40.lzp` | render | **converted** |
|  | names rows 120–122 | Jade / Sapphire / Opal Crescent | needs work (DLL) |
| all six | stats (power table, WeaponData byte 3) | none | done (no change needed) |
| all six | weapon effects (+0xC bits) | none | done for the menu; battle side unverified (4.1) |
| all six | battle mesh for variants 1 and 2 | menus show three weapons, battle shows variant 0 | needs work: an exe patch of `FUN_004ef760` plus new archive entries (weapons_hits_effects.md §2.3) |

**Install order.** The loose banks are independent of the weapon tables and the models; they can go in now.

**In-game test:**
1. Personal > Weapon for each of the six: three cards with the PS2 weapons, in the right variant order (green = variant 0 = the first weapon).
2. The camp/result weapon screen (camp_e): same.
3. The Ma Chao card renders, which confirms that the single-block LZP2 rewrap loads.
4. A Musou narration scene that features one of the six, for example Zhao Yun's story with Ma Chao.
5. Every other screen that lists weapons (acquired-weapon and result screens, weapon compare), to cover the unresolved `+0x8534` path.
6. After the DLL name patch: the names on the card and in the weapon list.

## Open questions

- The setter of the per-screen card triplet at `this+0x8534` (`FUN_005696c0`, mode `+0x852c` ≥ 2). If it points at a different-sized card in another bank, that bank still shows the PC weapon. Test every weapon screen.
- Which save-record field (+8 or +0xC) drives the weapon effects in battle.
- The screen names of the camp_e path (`FUN_005e22e0`) and the `FUN_005e9320` / `FUN_005f4160` name readers. These are probably the result screen and the weapon-acquired screen.
- Whether weapon drops (bonus range, effect bits) depend on the row.
- 4096-pixel G1T textures, for the 4K pass.
