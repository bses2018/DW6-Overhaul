# Mythic fourth weapons (study and plan)

Study, 2026-12-24. What was built from it: section 13.

**New decision of the author (2026-12-26): two strengths.** Won on Master: attack 120, seven attributes. Won on Chaos: attack 150, eight attributes. Same weapon, name and look, attributes by chance. The conditions are those of `challenges.md`: 700 K.O.s and named officers, no targets and no time. Where sections 0-12 say 150 and seven, that is the older plan.

**Decisions of the author (2026-12-24):** attack 150; seven attributes; the challenge is all three targets + 700 K.O.s + named officers beaten within a time. 1,000 K.O.s only for big battles such as Hu Lao Gate.
Sources: `DW6_WIN.exe` (decompile, and assembly for every number that matters), the installed scenario files, a copy of a save with everything unlocked, the DW5 PC data, and web pages (section 6.4).

Confidence: **[high]** = read in the assembly, or measured in files. **[med]** = read in the decompile only, or a strong inference. **[low]** = a guess to test.

**Not covered here:** how the game finds out that a challenge is won. That is the shared challenge system (`king_horses.md`). Section 8 lists what this feature needs from it.

## 0. Short answers

| Question | Answer |
|---|---|
| How can a fourth weapon exist? | As a flagged stock record. It keeps a stock row, has bonus 90 (60 + 90 = 150) and a mark in unused bits. No new rows, no new save file. |
| Attack 150 | Three places cut the value: 0x4313A8, 0x4FEF52 and the card at 0x5709C8. The cuts at 1,000 in the first two must also go up. |
| Damage | x2.25 against the best stock weapon (100). |
| AI officers | They never read the save record, so they cannot get it. |
| Card | It has no attack bar, only a number. 150 fits. The marker and labels six and seven need new drawing. |
| Look | Recolour the player's own texture on the player's PC, and swap it when it is bound. Our texture code already works at that point. |
| 42 officers | Recolour: realistic for all. New geometry: only for a few, later. |
| Stats 1,000 | One hook at the end of `FUN_0060de10`. The save does not change. |
| Officers without a good stage | Zhang Jiao, Dong Zhuo, Meng Huo. Weak: Dian Wei, Xu Zhu, Diao Chan, Xiao Qiao, Zhen Ji, Sun Shang Xiang. |
| 700 K.O.s | Enough enemies on almost all planned stages. Doubtful: 22 and 35 (section 14). |
| 1,000 K.O.s | Possible at Hu Lao Gate for Lu Bu (2), not for the Allied side (1). |
| "Defeat A and B yourself in X minutes" | The stock targets use the same condition. The mod can read it without a change of the scenario (section 15). |

## 1. How stock weapons are made

### 1.1 The record [high]

A weapon is 16 bytes. An officer record is 0xA8 bytes; the eight weapons start at +8.

| Offset | Meaning |
|---|---|
| +0 | WeaponData row. `row / 3` = weapon family, `row % 3` = variant. 0xAE = no weapon. |
| +4 | Attack bonus |
| +8 | **Element: 0 fire, 1 ice, 2 lightning, 3 none** |
| +0xC | Attributes, bits 0-9 |

An empty place is {0xAE, 0, 3, 0}.

**Corrections to `weapon_ui.md`:**
- +8 is the element. The card draws a flame, ice or lightning icon from it (`FUN_0056d9d0`, sheet record 0x713018). The roll refuses Mystic Seal when +8 is 3. The battle code copies it to battle record +0x148 (`FUN_004feee0`). So DW6 does have elemental weapons. `weapons_hits_effects.md` 7.1 repeats the old statement.
- There is a second attack cut in the battle code (section 3.1).
- `FUN_0052d390` is the AI path. It has no cut at 100.

### 1.2 Variants [high]

| `row % 3` | Label on the card | Base attack | Stock maximum (base + 36) |
|---|---|---|---|
| 0 | Standard (green) | 60 | 96 |
| 1 | Strength (blue) | 64 | 100 |
| 2 | Skill (beige) | 56 | 92 |

Standard has the highest chance of an element. The three variants use different attribute weights. A difference in moves or speed was not found, but it was not searched for fully [med]. One search of the exe for a help text about the variants found nothing.

### 1.3 The roll: `FUN_0042bb50` [high]

`FUN_0042cb20` runs after a battle. It calls `FUN_0042bdd0`, which decides the number of weapons and calls the roll for each one.

- **Number of weapons** = weapons found in the battle + one for each target reached + one if a player flag is set. Maximum 7.
- **Variant:** 40 / 30 / 30 %.
- **Bonus:** a random value between two table values for the stage's stars (0-10 to 4-24), plus 0 / 0 / 4 / 8 / 12 for Easy / Normal / Hard / Master / Chaos. The code cuts at 50. The tables give 36 at most.
- **Element:** 10-80 % by variant and stars. At least 60 % on Master and 70 % on Chaos. The kinds have weights 40 / 40 / 20.
- **Attributes:** 0-3 by stars, +1 on Master (at least 2), +1 on Chaos (at least 3), and +2 with a chance of 1 in 1,000 (1 in 500 with the luck skill). Maximum 5. Table 0x71E290 gives the weights.

**The checked save does not agree with these limits.** All 41 officers own 8 weapons. Most have bonus 36, four have 39 or 42. Many have 9 or 10 attributes. Each count repeats for every officer. The roll cannot make this, so the save looks edited or generated [med]. The effect for us: on such a save, seven attributes are fewer than the player already has.

### 1.4 Eight weapons owned [high]

- The reward screens are `FUN_0060b470`, `FUN_0060b7a0`, `FUN_0060b8d0` and `FUN_00569bc0`.
- If a place is free, the weapon goes into the first free place.
- If all 8 places are full, the player selects a weapon to replace, or does not keep the new one.
- `FUN_0042cb60` then writes the full officer record to the save.

A mythic weapon that goes through the same screens gets all of this for free. The screen lets the player refuse the mythic by accident; the challenge can be repeated.

## 2. How a fourth weapon can exist

### 2.1 The three ways

| | A. Flag in a stock record | B. New WeaponData rows | C. Own save file |
|---|---|---|---|
| Work | Small. A test in each place that must differ. | Large. About 30 tests of `row >= 0xAE`, and five tables. | Medium, but all menus still need a record to show. |
| Mod removed | A normal weapon. The card shows 100. | The game reads "none". Lists stop there, so **later weapons are hidden**. | The weapon is gone. The equipped index can point to a wrong place. |
| Backup restored | Nothing to do. It is in `save.dat`. | Same as A. | Can disagree with `save.dat`. |
| 1.1.0 saves | No change | No change | A fourth file to back up |

**What breaks with new rows (B) [high]:**
- Tests against 0xAE, for example 0x42AF36, 0x431391, 0x4EEBEA, 0x4EEE95, 0x4F058A, 0x4FDE6D, 0x52D3DA, 0x569147, 0x5709B1, 0x572174, 0x5E7DAB, 0x5E939C, 0x5F41B9, 0x5F447F, 0x60B497, 0x60B7D7, 0x60B907, 0x60DFBB. Several places also write 0xAE as "none".
- The power table 0x716F78 (174 bytes), the name table 0x750558 (123 pointers), the camp card table 0x70F178 (123 rows).
- Every place that uses `row / 3` as the weapon family.

### 2.2 Recommendation: A

A mythic weapon is this record:

| Field | Value |
|---|---|
| Row | `family * 3`: the officer's **Standard** weapon. One rule for all 42. |
| Bonus | 90, so 60 + 90 = 150 |
| Element | Always 0, 1 or 2, at random |
| Attributes | Seven different bits of 0-9, at random. Mystic Seal is allowed because there is always an element. |
| Mark | A fixed pattern in bits 16-31 of +0xC |

- **Test for "mythic":** the pattern is present, the row is a normal officer row, and the bonus is more than 50. This still holds with 90: the roll never makes a bonus over 50, so the bonus alone is a second mark.
- **The unused bits.** The four readers of +0xC that were found (0x42BB50, `FUN_00570580`, `FUN_00572170`, `FUN_0060df20`) test bits 0-9 only. In the save, bits 10-31 are always 0. That no other code reads them is inferred [med]. Fallback: use only the bonus as the mark.
- **Another random set:** the player wins again and gets a new record. There are 120 sets of seven, times three elements.
- **With the mod removed** [med, not run]: the card and the battle use 100. All seven attributes still work in battle, because `FUN_0060df20` loops over ten bits. The card shows five of them. Nothing else in the record is out of range.
- **Restored backup:** the weapon is there if it was there when the backup was made. The "Master done" mark (section 7) is in the challenge file. That file must be in the backup set with `save.dat`, `save_ps2.dat` and `save_guests.dat`.
- **Meng Huo:** the record is in `save_guests.dat` and has the same layout. The same rules apply.

## 3. Attack 150 and attack over 1,000

### 3.1 Places to change [high]

All changes apply only when the player's equipped weapon is mythic.

| # | Place | Stock | Mythic |
|---|---|---|---|
| 1 | `FUN_00431360`, 0x4313A8 / 0x4313AD | base + bonus cut at 100 | cut at 150 |
| 2 | same, 0x4313C6, 0x4313CE, 0x4313EB | officer attack x weapon / 100 cut at 1,000 | cut at 1,500 |
| 3 | `FUN_004feee0`, 0x4FEF3E-0x4FEF62 | second cut at 1,000 (constants 0x7248F8 and 0x715888), then store at battle +0x130 | cut at 1,500 |
| 4 | Card, `FUN_00570580`, 0x5709C8 / 0x5709CD | printed number cut at 100 | cut at 150 |

- Do not change the constants at 0x7248F8 and 0x715888. Other code shares them. Hook the code.
- `FUN_00431360` has one caller, `FUN_004feee0`. That function runs at battle start (0x4FEBA5) and at a level-up (0x538F8B). So the same hooks cover both.
- **If only the first cut goes up, an officer with 1,000 attack gains nothing.** The cut at 1,000 removes the full gain. An officer with 921 attack gets 1,000 instead of 1,381.
- **Attack getter:** `FUN_004e1b50` returns battle +0x130 without a cut for a normal unit. One unit class gets a multiplier and a cut at 1,000. That other readers of +0x130 accept more than 1,000 is inferred [med]. Stage 1 tests it.

### 3.2 Damage [high for the formula]

Damage for each hit = attack² x move power / defence² (0x4DAB61-0x4DAB9F). `FUN_004db6f0` cuts the result to 1-1,000. On Chaos the player deals x0.4 and takes x3. Berserk is x1.5 on damage dealt and on damage taken.

| Mythic 150 against | Same attributes | Mythic with Berserk, stock without | Mythic without Berserk, stock with |
|---|---|---|---|
| Strength 100 | **x2.25** | x3.38 | **x1.50** |
| Standard 96 | x2.44 | x3.66 | x1.63 |
| Skill 92 | x2.66 | x3.99 | x1.77 |

- With 150, a mythic without Berserk is better than every stock weapon with Berserk. (With 120 it was not.)
- **Is the cut at 1,000 for each hit now a real limit?** Almost not. The move power is one byte, so 255 at most. Attack 1,449 (Zhao Yun, level 50) against the typical officer of `king_horses.md` 7.5:

| Enemy | Defence | Damage = power x | Largest hit (power 255) | Cut from power |
|---|---|---|---|---|
| Chaos, 2 stars | 823 | 1.24 | 316 | never |
| Master, 2 stars | 823 | 3.10 | 790 | never (215 with Berserk) |
| Master, 6 stars | 919 | 2.49 | 634 | never (268, so never, with Berserk) |
| Hard, 6 stars | 518 | 7.82 | 1,000 | 128 (85 with Berserk) |

  On Hard and below, and against soldiers, strong moves reach the cut. But life is also cut at 1,000, so such a hit kills anyway. The cut hides no gain that the player can feel.
- With the Master reward (section 7) and 921 stock attack: x2.25 x 1.18 = x2.65.

### 3.3 AI officers [high]

No protection is necessary. AI officers get the weapon family from `unittype`, the variant from the battle's own list and the attack from the power table plus difficulty (`FUN_0052d390`, `FUN_004f02f0`). They never read a weapon record from the save. Players use `FUN_0052d290`.

## 4. The card: `FUN_00570580`

| Part | Stock | Work |
|---|---|---|
| Attack | Printed number, 3 digits (`FUN_0056b5b0`) | Raise the cut (section 3.1, row 4) |
| Bar | **None on the weapon card** [high] | None |
| Labels | Five sprites at panel +0xCE8, 0x34 bytes each, 32 px apart. Loop 0x570B74-0x570BF8, end test at 0x570BE5 | Labels six and seven |
| Marker | `FUN_0056da60`, call at 0x5707A7 | Gold marker |
| Name | Pointer table 0x750558, read at 0x57073F | Own name |
| Card picture | By `row % 3` | Can stay; later a gold frame |

- **Bar rule.** The rule for the horse card (the stock maximum looks full, only the mythic goes past it, the drawing stays in the frame) has nothing to act on here. The bars on the officer page show officer stats, not weapon attack. They stay at 1,000 or less.
- **Seven labels.** The loop cannot run past 5: the next sprite place (+0xDEC) belongs to the "equipped" sprite. Use two sprites of our own, drawn after the stock ones.
  - **Line distance:** the stock block is 5 x 32 = 160 px. Seven lines at 22 px need 154 px and stay in it. The distance is a shared constant (0x724D58), so do not change it: on a mythic card, move the five stock sprites after the loop.
  - A label cell is 128 x 32 px (sheet record 0x713048), so the cells overlap at 22 px. That is fine if the letters are at most about 20 px high [low: measure it first]. If they are not, use two columns (4 + 3), or a smaller scale.
  - **Help list:** `FUN_00572170` also stops at 5. Its list (count at panel +0x86F0, five numbers from +0x86F4) ends at +0x8707. What follows is not known, so do not write seven numbers there. Two ways: a list of our own for the drawing code at 0x572399 and the count tests at 0x57233B and 0x5723C1, or, for the first version, leave the help text of the last two attributes out.
- **Gold marker.** The three stock markers are one 1x3 sheet record (0x713028): 64x32 cells in `station_e` texture 26 at (936, 88). The sheet cannot grow down, because the next picture starts there. Draw a gold cell in free space of the same texture and give it its own sheet record.
  - A brightness test shows an empty area at x 704-880, y 976-1024: space for two 64x32 cells. Look at the alpha before use. If the 2x copy of the sheet is installed, the cell must also go into that copy.
  - The Meng Huo art uses textures 29, 30, 33 and 35, not 26. The king horses can want the same area, so divide it between the two features.
  - Text: "Mythic", in the style of the other three.
- **Name and marker are also in the lists.** Other marker calls: 0x56931A, 0x56F41E, 0x5E94F0, 0x5F42FA. Other name readers: 0x5692A3, 0x56EE2E, 0x5E9472, 0x5F429B. Each place has the record, so each can test the mark.

## 5. The look

### 5.1 How the game loads a weapon [high]

- Models: archive entry 0x51C + model id. Textures: 0x585 + id. Higher ids go through a second table (`FUN_004ef760`, `FUN_004ef7d0`).
- `FUN_004ef2c0` loads a model and first searches a cache **by model id**. So a second model for the same id is not loaded while the first is in the cache.
- The player's weapon comes from the save record (`FUN_004eed40` in menus, `FUN_004eeab0` in battle).
- Each officer weapon model has one 256x256 DXT5 texture. No two officers share a texture (only Liu Bei's left and right sword are the same).
- **Officers 0-16 have three models and textures, one for each variant. Officers 17-40 have only one model and texture for all three variants.** So for them a texture key identifies the officer, not the variant.

### 5.2 Texture swap: the machine exists [high for the code, not run for weapons]

`src/gfx/texture_replace.cpp` finds a texture by its key and swaps it **when the game binds it**. The `renbu_aura` folder already has its own live switch (`GateOn`). A `mythic` folder can work in the same way: its switch is "a player has this officer's mythic weapon equipped".

- The model cache is not a problem, because the game's own texture stays loaded. A change of weapon takes effect at the next frame.
- **Work in the code:** one key can now have only one file. The Hi-res pack also has files for weapon textures, so a key needs two files: mythic first, then Hi-res, then stock.
- **Limit:** the switch is for each texture, not for each object. A normal weapon with the same texture (the Standard one, or all three for officers 17-40) also shows the mythic colours, unless the switch follows the selected weapon. Set the switch from the selected record in menus and from the equipped record in battle.
- AI copies of the same officer (an enemy double) use the same texture and would also show the colours. Rare; accept it.

### 5.3 The recolour, tried on the real files

A test script decoded the 42 officer textures at low resolution and turned blue, green and violet texels red, and red ones blue. Nothing from this is in the repository.

- **Zhao Yun's Standard weapon has a blue ribbon. It becomes red, and the metal and gold stay.** This is the author's DW5 example, with no drawing work.
- The 42 officers fall into three groups by the share of coloured texels in their Standard texture:
  - **Enough colour (about 10 % or more):** Zhao Yun 23, Guan Yu 31, Zhou Yu 71, Xiahou Dun 22, Cao Pi 31, Wei Yan 33, Yue Ying 43, Xiao Qiao 36, Diao Chan 30 and more. A colour change is enough.
  - **In between (6-9 %):** Zhang Liao, Lu Bu, Zhang Fei, Ma Chao, Lu Meng, Huang Gai, Zhuge Liang. Decide by eye.
  - **Almost only metal, wood or gold (0-5 %):** Cao Cao, Lu Xun, Gan Ning, Xu Zhu, Taishi Ci, Huang Zhong, Sun Quan, Zhang He, Guan Ping, Dong Zhuo, Yuan Shao, and Meng Huo's slot. (For Meng Huo the stock texture of model 147 was measured, not the converted stone pillar.) A colour change does nothing here.
- **Second rule for the last group:** tint the grey metal (dark steel, or pale gold), and make the gold parts red or white. A small table for each officer gives the colours.
- **The six PS2 officers:** with the PS2 weapon models installed, the colours above are not the ones on the screen. The tool must then recolour the converted PS2 textures, which are made on the player's PC. They were not checked here.
- The alpha channel is both opacity and the highlight strength (see `tools/weapon/g1t_write.py`). Keep the opacity part. More highlight in the opaque part (128-224) can give a cheap shine [low, test it].

### 5.4 The options compared

| Option | Realistic for 42? | Cost | Notes |
|---|---|---|---|
| **A. Recolour from the player's own files** | Yes | Medium once, then a colour table | No game data ships. The installer makes the files on the player's PC. |
| **B. Glow on the swing** | Yes | Small, if it works | `FUN_0058cce0` selects the glow of a swing (0, 1, 2 or 3). A hook can return a stronger one for the mythic. The code is read [high]; the look is unknown [low]. |
| **C. Changed geometry** (pierced blade, larger guard) | No. About 5 officers | Large for each officer | Our writer makes the same bytes again for 105 stock models, so edits are possible. The patch must hold only our changes. |
| **D. DW5 model from the player's own copy** | No | Large, and the player needs DW5 | See below. |

A pierced edge does not always need geometry: weapon textures have a cut-out mode, but only on submeshes that use it. Where the blade is not one, this needs a model change.

**For options C and D, the loader also needs work.** The seven empty archive entries are all used by Meng Huo. A mythic model needs a redirect of the entry before the load, and the cache must drop the old model. The behaviour of that cache when the player changes weapons was not tested.

### 5.5 How DW5 made its fourth weapons

- The DW5 PC archive has four models for each of 48 officers, at entries 1268-1507: 1268 + 4 x officer + variant. The order of the officers is inferred from shapes and dummy files [med].
- The fourth weapons are **separate models**, not recolours, but they are only a little larger:

| Triangles | 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|
| Zhao Yun | 192 | 192 | 300 | 324 |
| Guan Yu | 237 | not noted | 307 | 337 |
| Lu Bu | not noted | not noted | 330 | 397 |

- Zhao Yun's fourth has a barbed blade and a wide guard and tassel.
- The DW5 weapon **textures were not located**. Without them, option D is not possible.
- Our model reader opens these files. But some officers hold a different weapon type or length in DW6, so grips and hit boxes do not match.

### 5.6 Recommendation

**A for all 42, and try B at the same time.** The cheapest version that still looks special is: new ribbon or metal colours, the glow on swings, the gold marker, and the name. Keep C for a few favourites after that. Drop D.

### 5.7 Built: a look for all 41 officers (2026-12-26)

**Not yet seen in the running game.** Offline test: `tests/mythic_weapons_test.cpp` (`LookTest`, `ManyLooks`).

- **Files, made on the player's PC:** `python -I tools/weapon/mythic_looks.py <extracted/pc> <mods> <out mods>` writes `mods/mythic/<officer key>/weapon_d.g1m` and `.g1t`, and `weapon_d2` where the second hand holds another piece (Liu Bei, Sima Yi). About 13 seconds for each officer with a picture (`--preview`). Without the folder the Standard weapon is shown, as before.
- **The look:** the officer's **Strength** weapon in other metals: steel becomes gold, brass and wood become dark steel, ribbons and lacquer become red. One table, `LOOKS`, holds the exceptions. The weapons of the PS2 are taken from the mods folder where the player has them.
- **Dian Wei, Diao Chan, Zhen Ji:** a chain hangs on the model numbers 3-5, 48-50 and 117-119. The exe asks for them in `FUN_004f95a0` (one call, 0x4FDFA5), at 0x5076FD and at 0x507C35. These three places now get the number that a look stands for (`g_like` in `weapon_models.cpp`), so another number has a chain too. These three weapons need the closest look in the game: the test covers the numbers, not the movement of the chain.
- **Xiao Qiao has the fixed number 121:** 0x5076A0 sets a flag for 120-122. `FUN_00502110` keeps the last places of joint 2 for the same numbers.
- **Sima Yi, Zhuge Liang, Ling Tong's PS2 staff:** `FUN_00502110` finds the joints of their weapons by model number (instance +0x566). It is wrapped now, and sees the number of the Strength weapon for the time of the call. Without that their hits would use the place of an earlier frame that nobody wrote.

**Numbers.** There are more officers than free numbers, so a look has none of its own. It gets one just before the game loads the weapon (`ShowWeaponLook`), from the other end of the list that the sets use. A number that the bank still holds is never given to another look.

**Limits of the bank [high, read in the code]:** `FUN_004ee4b0` makes room for 195 weapon models (bank +0x4C) and 195 textures (+0x60), one for each number. So the bank cannot run full. A battle needs at most four numbers more than now: two players with two pieces each. With all added officers and both sets on, 33 looks fit into one bank at once.

**Reach:** the whole row of WeaponModelData of the Strength weapon is copied to the new number. So the mythic weapon hits exactly as far as that one.

**A mistake found on the way, corrected:** the list of free numbers had 64, 65, 70, 71, 73, 74, 85, 86, 94 and 95. The PS2 weapons of Zhang He, Cao Pi, Taishi Ci, Ling Tong and Ma Chao use them for ranks two and three (rows of the installed WeaponData). With seven or more added models, one of these ranks would have shown another officer's weapon. They are no longer given out.

**The same kind of clash, corrected:** number 125 was Yue Ying's Skill weapon of the PS2 (row 122) and Keiji's first weapon. With both installed, one of them had the wrong model or hit box. Keiji has 128 now, which is no longer given out.

**Weapons of Warriors Orochi 3 instead of the recolour:** its order of characters is that of this game (0 Xiahou Dun ... 40 Yue Ying; seen in the shapes), and the weapons of number n are 10151 + 4n, the fourth one +3. The shape of the first piece was looked at for these:

| Officer | Fourth weapon there | |
|---|---|---|
| Zhao Yun, Guan Yu, Lu Meng, Zhou Tai, Cao Cao | spear, glaive, glaive, long thin sword, broad sword | same kind and grip: `--wo3u <game folder>` takes them, scaled to the length of the Strength weapon, so the hit box stays right |
| Ma Chao | a spear; with the PS2 content his weapon here is a great sword | no |
| Xiahou Dun, Lu Bu, Xiao Qiao, Cao Ren, Zhen Ji, Gan Ning and others | by their measures another kind or another length | recolour |
| Zhou Yu, Sun Jian, Guan Ping, Pang Tong, Yuan Shao, Zhang Jiao, Sun Quan, Zhang Liao, Liu Bei | by their measures near enough | not drawn yet; the next ones for `BETTER` |

Such a weapon is stiff: a ribbon does not move. A weapon with one joint under moves that have clips for more joints is nothing new for the game: Guan Yu's Standard weapon has one joint, his other two have four. Dynasty Warriors 8 was not looked at.

**The card** still shows the golden wall with the Standard weapon. `tools/ui/mythic_cards.py` can draw a model instead (`--weapon`), as it does for the added officers.

**Hi-res pack:** it finds textures by a checksum, so the new ones are not in it. They are 256 x 256, as in the game.

## 6. Stages for the officers

### 6.1 Rules used

- "Side" means: the officer leads a unit on the player's side in the installed scenario file. The check read the first officer of each unit record, so an officer who is only a second or third member was not seen.
- Free Mode allows every officer on every stage. An officer who is not in the file leads the player's own unit (unit 465), and nothing else changes.
- **An officer who is in the file as an enemy stays there.** The game searches only the player's side for a double (`FUN_0042fd10`), so the player meets their own copy [med].
- PC scenario numbers. 51-63 are the PS2 stages.

### 6.2 The table

| Officer | Stage | Side | Reason | Fit |
|---|---|---|---|---|
| Xiahou Dun | 3 Xia Pi | Cao Cao | Lost an eye in the war against Lu Bu | good |
| Dian Wei | 1 Hu Lao Gate | Allied | Died at Wan Castle, which is not in the game. Only 0 and 1 have Dian Wei on the player's side | weak |
| Sima Yi | 43 Wu Zhang Plains | Wei | The long stand against Zhuge Liang | good |
| Zhang Liao | 22 He Fei | Wei | The most famous defence of this officer | good |
| Cao Cao | 8 Guan Du | Cao Cao | The great victory over Yuan Shao | good |
| Zhou Yu | 16 Chi Bi | Allied | Commanded the fire attack | good |
| Lu Xun | 33 Yi Ling | Wu | Burned Liu Bei's camps | good |
| Sun Shang Xiang | 42 He Fei Castle | Wu | No battle in history. On the player's side here | weak |
| Gan Ning | 23 He Fei | Wu | Fought in this campaign | good |
| Sun Jian | 1 Hu Lao Gate | Allied | Became famous in the war against Dong Zhuo. DW5 also uses that war | good |
| Zhao Yun | 27 Mt. Ding Jun (was 14 Chang Ban) | Shu | Saved Huang Zhong at the Han River. Chang Ban has the better story, but few enemies (section 14) | good |
| Guan Yu | 31 Fan Castle | Shu | Flooded the castle. DW5 uses Fan Castle | good |
| Zhang Fei | 36 Han Zhong (was 14 Chang Ban) | Shu | Fought in this campaign. Mt. Ding Jun (27) does not have Zhang Fei in the file | good |
| Zhuge Liang | 44 Wu Zhang Plains | Shu | The last campaign of Zhuge Liang | good |
| Liu Bei | 36 Han Zhong | Shu | Became King of Hanzhong after it. 18 Cheng Du is the other choice | good |
| Diao Chan | 5 Xia Pi | Lu Bu | A fictional person; with Lu Bu here. DW5 uses Xia Pi | weak |
| Lu Bu | 2 Hu Lao Gate | Lu Bu | The Lu Bu legend | good |
| Xu Zhu | 22 He Fei | Wei | The historical stage is Tong Gate, but Xu Zhu is an enemy there (54). On the player's side in 13, 22, 26 and 41 | weak |
| Xiahou Yuan | 26 Mt. Ding Jun | Wei | Died there. The player changes history | good |
| Xu Huang | 29 Fan Castle | Wei | Broke Guan Yu's siege | good |
| Cao Ren | 29 Fan Castle | Wei | Held the castle | good |
| Lu Meng | 19 Jing Province | Wu | Took the province from Guan Yu | good |
| Huang Gai | 16 Chi Bi | Allied | Led the fire ships | good |
| Zhou Tai | 23 He Fei | Wu | The nearest stage to the rescue of Sun Quan | fair |
| Sun Ce | 6 Conquest of Wu | Sun Ce | Sun Ce's own conquest | good |
| Sun Quan | 16 Chi Bi | Allied | Decided to fight Cao Cao. DW5 uses Chi Bi | good |
| Huang Zhong | 27 Mt. Ding Jun | Shu | Killed Xiahou Yuan. DW5 uses it too | good |
| Wei Yan | 44 Wu Zhang Plains | Shu | The last campaign before Wei Yan's death | good |
| Guan Ping | 31 Fan Castle | Shu | Fought there with Guan Yu | good |
| Pang Tong | 18 Cheng Du | Liu Bei | Died in this campaign, at Luo Castle | good |
| Dong Zhuo | none | - | Only an enemy (1, 2, 28) | **none** |
| Yuan Shao | 1 Hu Lao Gate | Allied | Led the alliance. With PS2 content: 52 Guan Du, Yuan Shao's side | good |
| Zhang Jiao | none | - | Only an enemy (0, 2, 28). The Yellow Turban side does not exist in the game | **none** |
| Zhen Ji | 41 He Fei Castle | Wei | No battle in history. DW5 uses He Fei Castle | weak |
| Xiao Qiao | 39 Shi Ting | Wu | No battle in history. On the player's side here and in 4 | weak |
| Meng Huo | none | - | Nan Zhong is not in the game. Suggestion: 36 Han Zhong (Shu), where Meng Huo is unlocked | **none** |

### 6.3 The six PS2 officers

| Officer | PS2 stage | Stock stage | Reason |
|---|---|---|---|
| Zhang He | 58 Jie Ting (Wei) | 26 Mt. Ding Jun (Wei) | Beat Ma Su at Jie Ting. Was at Ding Jun with Xiahou Yuan |
| Cao Pi | 60 Xu Chang (Cao Pi's forces) | 35 Han Zhong (Wei) | The author's example. Cao Pi leads both armies |
| Taishi Ci | 51 Jiang Dong (against Sun Ce) | 23 He Fei (Wu) | The duel with Sun Ce. In the novel, the death wound at He Fei. **No stock stage has Taishi Ci on the player's side:** in 6 and 40 Taishi Ci is an enemy. The file of 23 does not have this officer, so the player's unit is an extra one |
| Ling Tong | 57 Ru Xu Kou (Wu) | 23 He Fei (Wu) | Saved Sun Quan at He Fei. DW5 uses He Fei |
| Ma Chao | 54 Tong Gate (Allied) | 27 Mt. Ding Jun (Shu) | Tong Gate is Ma Chao's battle, and DW5 uses it. In 18 Ma Chao is an enemy |
| Yue Ying | 56 Jing Province (Shu) | 44 Wu Zhang Plains (Shu) | No battle in history. DW5 uses Wu Zhang Plains |

Fit: all good, except Yue Ying (weak on 56) and Taishi Ci's stock stage (fair).

Whether the player needs both stages, or only the stock stage when PS2 content is off, is part of question 2.

### 6.4 DW5 and DW8 as the guide, and names

Main source: the DW5 FAQ text at https://www.cheathappens.com/text/dw5faq.zip.txt. The names come from that text (US version). The answers came from an automatic reading of a long page, so check a name against the page before use.

Other pages, seen only as search results and not read fully [low]:

- Lu Bu in DW5: Chang Shan, on Yuan Shao's side, Hard, 1,000 kills (https://www.supercheats.com/playstation2/dynasty-warriors-5/15017/weapon/). The main source gives the same stage and number. This is very near to the author's rule.
- DW8: the best weapon of each officer needs Hard or above and a condition in one battle (https://www.scribd.com/doc/234441149/Dynasty-Warriors-8-5-Star-Weapon). Examples: Zhou Yu at Nanjun, Xiahou Dun at Fan Castle, Zhen Ji at Xu Chang. DW6 has a Fan Castle and Xu Chang, but in stage 29 Xiahou Dun is not present, and in the Xu Chang files Zhen Ji is only an enemy. So these do not change the table.
- For some officers (Cao Cao, Guan Yu) other results give a different name or stage.

Names are proposed only where DW5 is clear and DW6 does not already use the name:

| Officer | DW5 name | DW5 stage |
|---|---|---|
| Zhao Yun | Fierce Dragon | Cheng Du |
| Guan Yu | Blue Moon Dragon | Fan Castle |
| Xiahou Dun | Kirin Fang | Fan Castle |
| Cao Cao | Wrath of Heaven (sources differ) | Xia Pi |
| Sima Yi | Dark Feather | Chen Cang |
| Zhuge Liang | Peacock Feather | Tian Shui |
| Zhou Yu | Ancients Sword | Wu Territory |
| Lu Xun | Falcon | Bai Di Castle |
| Sun Jian | Savage Tiger | Si Shui Gate |
| Sun Ce | Overlord | The Trials of Sun Ce |
| Sun Quan | Master Wolf | Chi Bi |
| Liu Bei | Gold Moon Dragon | Yi Ling |
| Lu Bu | Sky Scorcher | Chang Shan, 1,000 K.O.s |
| Diao Chan | Diva | Xia Pi |
| Huang Zhong | Oracle Sword | Mt. Ding Jun |
| Ma Chao | Stallion Fury (officer name inferred from the stage) | Tong Gate |
| Ling Tong | Dragon Fury | He Fei |
| Zhen Ji | Dark Moon Flute | He Fei Castle |
| Pang Tong | Tornado Staff | Nan Zhong |
| Yue Ying | Oblivion | Wu Zhang Plains |
| Dong Zhuo | Horror | Liang Province |
| Zhang Jiao | Volcano Staff | Yellow Turban Rebellion |
| Meng Huo | King of Beasts | Nan Zhong |
| Sun Shang Xiang | Sol Chakram (the DW6 weapon is a bow, so not suitable) | Nan Zhong |

- **Already used in DW6:** Zhang Fei "Viper Blade", Cao Pi "Chaos", Taishi Ci "Tiger Slayer" (a PS2 name). They need another name.
- Some names do not fit the DW6 weapon type (for example, "Oracle Sword"). Compare them with the weapon before use.
- All other officers: the source gave no name (three more passes over the text). Simple names in the DW6 style are necessary, or a better DW5 list.

### 6.5 K.O.s and all three targets

The number is now 700, and 1,000 only for big battles. Section 14 has the enemies of each stage. Known risks:

- **14 Chang Ban**: tested by the author on Easy with this weapon and the fast horse: **865 K.O.s after 9 minutes, then no more enemies.** So 1,000 is out, and 700 is tight.
- **22 He Fei (Wei)**: one target is a win in 20 minutes or less, and the win needs all enemies beaten. 700 is doubtful there.
- **Time limits** of 5-15 minutes on other targets do not prevent K.O.s later in the battle.
- **None of your units withdraw** (16, 26, 27, 54, 60) is hard on Chaos and partly luck. Stage 2 (Lu Bu) has it too, with five officers to defeat in 15 minutes.
- Corrected: stages 51 and 59 do have three targets (king_horses.md 6.2). The rule "all three targets" works on every stage.
- Stock scenario 9 has 1,000 K.O.s as a target, so the number is possible on at least one map.

If a stage cannot give the number, use a lower one for that stage. Do not change the scenario.

## 7. The Master reward: all stats 1,000

- **Where [high]:** `FUN_0060de10` builds the officer's seven values from the base, the level and the skill tree. `FUN_00423930` cuts them: values 0-3 (life, Musou, attack, defence) at 1,000, and values 4-6 at 500. The function has one exit, at 0x60DEFB-0x60DF03.
- **How:** one hook at the exit. If the officer (record +0x88) has the reward and the switch is on, write 1,000 to values 0-3. **Leave values 4-6 alone:** their maximum is 500, and more was never tested.
- **What it covers:** battle (0x43136D, 0x52D2B2) and the menus (0x5A8FCE, 0x5E43E4, 0x5EE4A0, 0x606347, 0x60C209). So the officer page shows the same numbers as the battle.
- **Built (2026-12-26), without a way to earn it:** `src/game/full_stats.cpp` wraps `FUN_0060de10` as a whole. The way out named above does not work: the place of the record on the stack holds the skill table by then. `[Tests] test_full_stats=1` gives the stats to every player's officer; off by default. `SetFullStats(officer, true)` is the call for the challenges. Offline test: `StatsTest`, all officers.
- **What the save keeps:** nothing changes in it. Who has earned the reward has to be written down in a file of our own (section 8, point 4). Proposal: one small file for all marks of the challenges, `save_challenges.dat`, that joins the save files that are backed up together.
- **Together with the mythic weapon:** 1,000 x 150 / 100 = 1,500 attack; one hit is still cut at 1,000.
- **How to switch it off:** a menu option "Master reward: full stats", on or off. Nothing in `save.dat` changes. The real stats are back as soon as the option is off or the mod is removed. In a battle, the values are read at the start and at a level-up.
- **In numbers:** officers at level 50 with a full skill tree have 921-999 attack. Only Lu Bu has 1,000 in all four. The largest gain is 1000² / 921² = x1.18 damage, and the same ratio less damage taken when defence changes from 921 to 1,000. For a low-level officer the change is very large: it makes levels unnecessary for that officer.
- The reward is small for a finished officer. Its main value is the step to Chaos.

## 8. What this feature needs from the challenge system

1. At the win, for each player: officer, scenario number, side, difficulty (3 = Master, 4 = Chaos), K.O.s, and the state of all targets that the stage has (two or three).
2. The event must arrive **before the reward list is shown**, after `FUN_0042bdd0` made it.
3. A rule table: officer -> one or two stages, K.O. number, difficulty, two named officers (slots) and a time for each (section 15).
4. A saved mark for each of 42 officers: "Master done", and for the six PS2 officers one mark for each stage and difficulty.
5. A message to the player: which reward, and what is still missing.
6. A way to show the conditions before the battle.

**Delivery of the weapon:** write the record into the player's reward list (result + 0x68 + player x 0x70, seven places of 16 bytes). If the list is full, replace the last one. The stock screens then show it, handle the full bag and save it [med, not run].

## 9. Staged plan

All stages use Zhao Yun alone until stage 6.

| Stage | Work | What the author tests | Size |
|---|---|---|---|
| **1. The number** | An ini key makes the mod treat Zhao Yun's equipped weapon as 150. The four changes of section 3.1. **Nothing is written to the save.** | The card shows 150. Enemies die faster. Another officer still shows 100 or less. A level-up in battle keeps the value | small |
| **2. The weapon** | A debug key gives a real mythic record: seven attributes, mark, name, gold marker, two more labels | The weapon is in the list, survives a restart, and shows all seven labels. Mod off: a normal weapon | medium |
| **3. The look** | Recolour tool, `mythic` texture folder with a live switch. Try the glow hook | Red ribbon in the menu and in battle. A change of weapon changes the look at once | medium |
| **4. Full stats** | The hook of section 7 and its menu option | The officer page shows 1,000. Option off: the old numbers | small |
| **5. The challenge** | Connect to the challenge system on stage 27: Master, then Chaos. K.O.s, targets and the officer condition. Repeat for another set | The full loop on Zhao Yun, first with a low K.O. number for the test | medium |
| **6. Everyone** | Stage table, 42 names, colour table, the six with two stages, Meng Huo | A sample of officers from each group | large |
| **7. Optional** | New geometry for a few favourites | One officer first | large for each officer |

Stages 1-4 do not need the challenge system. Stages 1, 3 and 4 do not depend on each other.

**Back up `save.dat`, `save_ps2.dat` and `save_guests.dat` before stage 2.** It is the first stage that writes to the save.

## 10. Risks

1. **700 K.O.s may not be possible on 22 and 35** (section 14). The marks there are estimates. One Free Mode battle for each stage shows it, without mod code. The second risk is an ally who beats a named officer first (section 15.1).
2. **Attack over 1,000 in battle.** Code that was not found can assume 1,000 or less. Stage 1 shows it.
3. **The recolour is weak on metal weapons.** About a quarter of the officers need the second rule, and each of them needs a look by a person.
4. **Key conflict with the Hi-res pack** (section 5.2). Without the change in the index, the mythic look removes the Hi-res texture, or the other way round. A 256x256 recolour also looks softer than the Hi-res weapons. If the pack is installed, the tool must recolour the Hi-res file.
5. **The player replaces the mythic weapon by accident.** There is no lock in the stock screens. The challenge can be repeated.
6. **The mark in the unused bits** is inferred to be safe. The fallback is the bonus alone.

## 11. Not established

- Whether seven labels are readable in the card's frame.
- What the glow variants 2 and 3 look like.
- Whether the empty area of `station_e` texture 26 is also empty in its alpha channel and unused by all sheet records.
- The model cache when the player changes weapons (only for new geometry).
- Where the DW5 weapon textures are.
- How the checked save got weapons that the roll cannot make.
- Whether the game checks the bonus of a weapon when it loads a save. 90 is outside the range that the roll makes. The restart test in stage 2 shows it.
- A complete list of the DW5 fourth weapons.
- Except for the author's battle at Chang Ban (section 6.5), nothing in this document was tested in the game.

## 12. Questions for the author

1. **Zhao Yun's weapon stage:** 27 Mt. Ding Jun (also the horse stage, more enemies), or Chang Ban with 700 K.O.s, which is tight? (The number of attributes is decided: seven.)
2. **The six PS2 officers:** must the player win both stages on both difficulties (four wins), or Master on one stage and Chaos on the other (two wins)? And if the PS2 content is off, is the stock stage alone enough?
3. **Officers without a good stage** (Zhang Jiao, Dong Zhuo, Meng Huo): a free choice of stage, no mythic weapon for now, or the suggestion for Meng Huo (36 Han Zhong) and 2 Hu Lao Gate for the other two?
5. **Stats of 1,000:** life, Musou, attack and defence only, or also the three values with a limit of 500? Proposal: only the four. And does a win on Chaos give the stats too, if Master was never won? Proposal: yes.
4. **The look:** are new colours, a glow, a gold marker and a name enough for the first version, with new shapes later for a few officers? Which officers first?

## 13. Built (2026-12-25)

`src/game/mythic_weapons.cpp`, offline test `tests/mythic_weapons_test.cpp` (the game's own functions, with the 41 officers alone and with everybody and every set of the game folder). It replaces the test build of 2026-12-24, which gave 150 to Zhao Yun's weapon only. **Not yet seen in the running game.** `[Tests] test_mythic_weapon=1`: the next won battle gives each player's officer his mythic weapon, unless he owns it. It is a real weapon and is saved. The challenges will use the same call (`AddWeapon`).

### 13.1 What it does

The record is that of section 2.2: Standard row, bonus 60 (Master) or 90 (Chaos), element 0-2, seven or eight attributes by chance, and the marker 0x5A4D in bits 16-31. The bonus tells the two apart; `test_mythic_weapon` gives the one of Chaos. Weapons with bonus 90 and seven attributes from before stay valid and count as the one of Chaos. It is mythic when the marker is there and the row is an officer's Standard row. For each weapon the look and the name come from `LookUpWeapon(officer, 3)`, so they follow a moveset set, and the save does not change with it.

| Site | Change |
|---|---|
| 0x4FEBA5 and 0x538F8B, the only two calls of `FUN_004feee0` | They call our function. It runs `FUN_004feee0` as it is, then writes the new attack to the battle actor (+0x130): the attack from `FUN_0060de10` x (60 + bonus) / 100 |
| 0x5709C8, the card's cut at 100 (10 bytes) | A call that gives 60 + bonus for a mythic weapon, equipped or not |
| `FUN_00570580`, the card (detour) | Before: the name table entry is ours for the time of the call. After: golden name and marker, attributes six to eight |
| 0x5692AC, 0x5E948D, 0x5F42A6 and 0x56931A, 0x5E94F0, 0x5F42FA | Name and marker in the three weapon lists |
| `FUN_004eeab0`, `FUN_004eed40` (detours) | Before a battle or a menu loads the weapon of a player's officer, his Standard row in WeaponData names the mythic model; it gets its own model back when somebody else is loaded |

This is simpler than section 3.1: the two cuts at 1,000 stay in the code, and our value replaces their result.

- **Attributes six to eight** use the last three letters of the name. The longest name has less than 25 letters (tested for the 41, the added officers and the sets; the names are the same in every language). The text writer draws all 32 letters again each time, also the empty ones, so a stock weapon on the same card is as before (tested byte for byte). Six and seven stand left of the fourth and fifth, where the picture has its cut corner, number eight left of that in the last line, below the picture. Beside the third it would lie under the edge of the picture (drawn and looked at, 2026-12-26).
- **The help text of the attributes** lists the first five, as in stock (section 3.3).
- **Marker:** "Mythic" on a golden plate, made by `tools/ui/horse_cards.py` in the last place of station_e texture 45. **The DLL and that sheet belong together:** with a sheet of an earlier version the marker is empty. Without a texture 45 the stock "Standard" marker is shown in gold.
- **Picture:** the author wants a golden wall behind the weapon, as the special weapons of DW8 and the fourth weapons of Orochi 2 have (2026-12-25). `tools/ui/mythic_cards.py` makes them: station_e textures 46-49, 512 x 336 each (24, 24, 12 and 12 places; the fourth came with place 60. A fifth needs its size in `ps2content.cpp` and `STATION_SIZES` of `mgr_sheets.py`, or the pictures of the PS2 battles go away without a word). The green wall is the same behind all 41 weapons, so the tool finds it from all of them and paints only it gold. Added officers and sets with a `weapon_d` get a drawing of that model. Places: officer number, sets from 52 (the table is in the tool and in the DLL). Run it after `horse_cards.py`. Without these sheets the card keeps its green picture. `card_d.dds` of the sets is not used.
- **Models:** `weapon_d` of the added officers and of the sets. The 41 officers of the game: section 5.7.
- **Names:** `kNames` in the source for the 41, `slot42_guests.h` and `weapon.bin` for the others. The author likes them (2026-12-25).

### 13.2 Nothing goes to the save

| Number | Stored in | Saved? |
|---|---|---|
| New total (up to 1,500) | Battle actor +0x130 only | **No.** The interim save writes the actors with `FUN_004f5da0`, which does not read +0x130 [high]. The test compares its full output with the switch off and on: identical. A resume runs `FUN_004feee0` again and works the attack out again |
| 150 on the card | A register, then the text of the card | No |
| The seven stats for our sum | Our own stack | No |

- `FUN_0042cb60` copies the officer record to the save after a battle. The test compares the officer record and the battle's player records before and after: no byte changes.
- One other part of the interim save reads +0x130 of an object (0x4CCECB). That object is a stage gimmick (`CStageGimmickManager`), not an actor.

### 13.3 Damage [high, measured with the game's functions]

| Zhao Yun | Weapon | Attack | One hit |
|---|---|---|---|
| Level 50, all skills (also the checked save) | 100 -> 150 | 966 -> 1,449 | **x2.25** |
| Level 50, all skills | 60 -> 150 | 579 -> 1,449 | x6.26 |
| Level 20, no skills | 92 -> 150 | 465 -> 759 | x2.66 |
| Attack 1,000 | 100 -> 150 | 1,000 -> 1,500 | x2.25 |
| Any level, the weapon of Master | 100 -> 120 | 966 -> 1,159 | x1.44 |

The first row is from the test. The others follow from its formula.

- **No overflow.** Attack and damage are floats. `FUN_004db6f0` still cuts one hit at 1,000.
- Two other damage formulas use the attack without the square (`FUN_004dabf0`, `FUN_004dad10`). They gain 50 %. Which attacks use them was not studied.
- **Addition to section 3.2: enraged officers follow the player.** Units with rage level 1-3 (actor +0xFC) take their defence from the strongest player's attack, x1.8 to x4, cut at 1,000 (`FUN_004e1c30`, table 0x74D8E0). With 966 attack they are at 1,000 already, so the x2.25 stays (tested for all five difficulties). Against a weak player their defence rises with the attack, and the gain is smaller.
- Attack also sets the strength of one push (0x50BB12), only for attackers of kind 8 and 9. A human player is not expected there [med].

### 13.4 What the screens show

- **Officer page and pause screen:** the officer's attack stays as in stock (966). This number never includes the weapon. **No game screen shows the total of 1,449.** The log does, once for each battle start.

### 13.5 Not established

- `FUN_0056ee2e`'s reader of the weapon names gets a row only, so it shows the stock name. Which screen it belongs to was not found.
- Without the mod the weapon counts as 100 (section 2.2).

## 14. Enemies for each stage

Static study (2026-12-24), with one battle of the author as the check. It answers: can a stage give 700 or 1,000 K.O.s?

### 14.1 What limits the K.O.s

- **The counter [high].** Each enemy body that the player kills adds 1: soldier, squad leader or officer (`FUN_0053b360` calls `FUN_00430fb0`; player +0xB0, maximum 9,999). Kills by allies add nothing in normal play. One exception exists in the code (0x53B621): in a special player state that was not identified, a kill close to the player counts too.
- **Men at the start [high].** Scenario section 1 has up to 36 units. Each unit has up to 10 (leader, job) pairs, and the job gives the squad size (`common/job.bin`, 1-25 men). Dword 6 = 1 means that the unit arrives later, by an event (action 200 or 210).
- **Refill from bases [high for the code].** `FUN_00522d20`: at most once in 10 seconds, a unit with losses gets one reserve squad from the nearest base of its side. No total limit was found. **It stops when the officer is defeated.** The rest of the officer's men then withdraw and give no K.O.s (`FUN_00523270`).
- **Return of a beaten officer [high for the code].** `FUN_00530cf0` brings back a beaten unit if dword 7 = 1 and another living unit has a named sub-officer. Example: 6 sub-officers and 5 beaten units give about one return in 2 minutes.
- **Garrisons [med].** The men in a base come back until its strength is 0 and the base falls. The K.O.s for one base are thus near its strength (table 0x74F380: 15-200).
- **Difficulty [med].** It does not change the number of men. On Master and Chaos officers live longer, so there is more refill, but each kill takes longer.

**In practice: kill soldiers first and officers last.** This also explains how a stage can run dry although the refill has no limit: on Easy with a strong weapon the officers die early. That this happened at Chang Ban is likely [med]; the log does not record defeats of officers.

### 14.2 The index, and how good it is

Index = enemy men in section 1 (late units included) + strength of all enemy bases at the start. It is a measure to compare stages. It is **not** a forecast: refill, returns and kills by allies are not in it.

| Check | Index | K.O.s | Share |
|---|---|---|---|
| 14 Chang Ban, Easy, the author ran out of enemies | 1,117 | 865 | 0.77 |
| 9, with a stock target of 1,000 | 2,469 | 1,140 (best in the save) | 0.46 |
| 2 Hu Lao Gate (Lu Bu) | 2,390 | 1,667 (best in the save) | 0.70 |
| 1 Hu Lao Gate (Allied) | 1,283 | 909 (best in the save) | 0.71 |
| 0 Yellow Turbans, public PS2 lists, not verified | 1,541 | 1,014; 719 on Chaos | 0.66; 0.47 |

- All 45 best results in the save are below the index of their stage. The highest share is 0.77.
- The two calibration points agree with the index, but the second one is weak: it shows only that 9 has enough.
- Low results in the save prove nothing. They show how the stage was played.
- In 6, 9, 17, 37 and 60 there are two enemy sides, which probably also fight each other [med: read from the side table in section 0]. Their kills are lost to the player.

**Marks.** *1,000 possible*: index 1,900 or more (all seven stages with a stored result above 1,000 have 1,997 or more). *700 safe*: index 1,400 or more (a share of 0.5 is enough), or a stored result of 700 or more. *700 doubtful*: all others.

**How strong the marks are.** Only a stored result (second number) shows that a stage gave the number:
- 1,000 was reached on **2, 9, 17, 24, 28, 40, 41**. All other stages in the first row have it from the index only. "Possible" is not "sure".
- 700 was reached on 1, 3, 14, 15, 27, 34, 37 of the second row. All others there (also 36 for Zhang Fei and 18 for Liu Bei) are safe **by the index only**.
- 25 has only 456 men; most of its index is base strength.

| Mark | Scenario (index, best result in the save) |
|---|---|
| **1,000 possible** | 2 (2390, 1667), 6 (1940, 962), 7 (1967, 709), 8 (2242, 376), 9 (2469, 1140), 11 (1961, 520), 16 (2027, 855), 17 (2876, 1272), 19 (2382, 609), 20 (2706, 649), 21 (2262, 812), 23 (1932, 685), 24 (2520, 1134), 28 (2373, 1134), 31 (2217, 639), 32 (1935, 885), 40 (1997, 1264), 41 (2304, 1095), 42 (2110, 414), 43 (2122, 511), 44 (2335, 639); PS2: 54 (2262), 55 (2324), 56 (1948), 58 (1955), 59 (2268), 60 (2020), 62 (2140) |
| **700 safe** | 0 (1541, 645), 1 (1283, 909), 3 (1428, 705), 4 (1510, 566), 5 (1454, 532), 12 (1748, 628), 14 (1117, 865), 15 (1506, 949), 18 (1803, 656), 25 (1451, 453), 26 (1562, 515), 27 (1725, 730), 29 (1483, 674), 30 (1824, 318), 33 (1462, 458), 34 (1570, 846), 36 (1606, 636), 37 (1758, 853), 38 (1438, 538), 39 (1723, 685); PS2: 51 (1524), 52 (1460), 53 (1632), 57 (1668), 61 (1438), 63 (1519) |
| **700 doubtful** | 10 (1116, 535), 13 (601, 315), 22 (1358, 696), 35 (1120, 577) |

- **Hu Lao Gate:** 1,000 fits Lu Bu's side (2). It does **not** fit the Allied side (1): use 700 there (Sun Jian, Dian Wei, Yuan Shao).
- **14 Chang Ban** is safe only in the sense that 865 was reached once. It has the lowest index of its group, and the battle ends when the refugees arrive.
- **22 He Fei (Wei)** is the weak point of the plan (Zhang Liao, Xu Zhu). The best result is 696. Use 600 there, or test it.
- **35 Han Zhong (Wei)** is Cao Pi's stock stage. Use 500 there; the stage has its own target of 500 in 10 minutes.
- In 18, 623 of the 813 men come by events. In 51 it is 949 of 1,344. Do not win before they arrive.

**If a stage falls short:** lower its number. That is one field for each challenge. The other way is more refill while a challenge runs: remove the 10-second wait at 0x522D59, or call `FUN_00526260`, the game's own "make a beaten unit again" (action 200 uses it). That changes the battle, and events test for beaten officers, so it is not recommended.

## 15. The officer condition: "defeat A and B yourself within X minutes"

### 15.1 The mod can see it [high]

The stock targets already use exactly this condition. Example, target 2 of 36: `clock <= 15:00`, and for each of three officers "beaten" and "beaten by a player".

| Fact | Where |
|---|---|
| Officer beaten | Unit = [0x75C430] + 0x2A0 + slot x 0xF8. Flags at +0x5C: bit 1 (0x2) = beaten, bit 4 (0x10) = returned by chance, under another leader. A return by the script clears all flags (`challenges.md` 2.1). Condition 80, state 2 |
| Beaten by a player | Bit number *slot* in the 64-bit mask at player +0 ([0x75C434] + player x 0xF8). Set at 0x53B5BE only when the player makes the last hit. Condition 60 |
| Slot of the killer | Unit +0xC8, 0x50 = nobody. Condition 190 |
| Clock | Timer 0: [[0x75C4F0] + 0x18C0], 60 per second. Condition 10 |

**Recommended: no hook in the battle.** Read these values about once a second, and write down the clock when a named officer is beaten. No scenario file changes. If an exact event is necessary, `FUN_00525bf0` (0x525BF0, stock bytes `8B 0D 30 C4 75 00`) runs once for each defeat: EAX = slot of the officer, [esp+4] = slot of the killer.

Rules that follow from the code:

- **An officer beaten by an ally is lost for the challenge.** Allies do beat officers (seen in the log of He Bei, `scenario_port.md`). The stock targets fail in the same case. Show a message at once, so that the player can start again.
- **Corrected 2026-12-26:** after a return by the script the mask is set by the player's hit too, also when an ally was first. Only for a second defeat that must be the player's as well, +0xC8 is needed. Details: `challenges.md` 2.1.
- **Withdrawal is not a defeat.** Action 410 sets only bit 3 (0x8). An officer with a 410 event can leave without a fight, so do not name that officer.
- **An officer can change sides.** Action 250 `[250, slot, side]` changes the side of a unit (+0x40). This occurs in 7, 8, 15, 29, 31, 43, 52, 53, 54 and 62. Of the stages below, only 8 has it. All actions of each proposed officer were listed; no other one takes an officer off the field.
- No general retreat of a living officer was found [med].
- **Interim save:** the flags, the mask and the clock are restored [med for the flags]. The time of a defeat is not. After a resume, use the clock at the resume as the time of the officers who are already beaten: it can only be too late, never too early.
- Name officers by slot for each scenario. Slots are fixed in the file.

### 15.2 Who is on the field

"Late" = arrives by an event. T = battle clock. Allies can beat every officer in this table; how often is not known without play.

| Stage | On the field from the start | Late, and when | Can leave (410) | Personal and timed stock targets |
|---|---|---|---|---|
| 1 Hu Lao Gate (Allied) | Dong Zhuo, Diao Chan, Zhang Liao, Li Jue, Guo Si, Xu Rong, Gao Shun | Lu Bu: when the way to Dong Zhuo is open | Lu Bu, only at the end | Two bases in 10; the gates in 15; Lu Bu yourself |
| 2 Hu Lao Gate (Lu Bu) | Liu Bei, Sun Quan, Dong Zhuo, Yuan Shao, Zhang Jiao, Gongsun Zan | Cao Cao: 1 minute after enough of the leaders are beaten. Zhang Lu T 6, Yan Baihu T 11, Liu Yong T 16 or earlier | The five leaders withdraw **after** their defeat and come back with Cao Cao | The five leaders yourself in 15 |
| 8 Guan Du | Yuan Shao, Zhang He, Yan Liang, Wen Chou, Chunyu Qiong, Gao Lan | Gao Gan and Liu Pi T 3; Zhen Ji and Tian Feng by events | **Yan Liang and Wen Chou**, when Guan Yu meets them. **Zhang He and Gao Lan join Cao Cao** when base 0 falls (probably Wu Chao) | Yan Liang or Wen Chou yourself |
| 14 Chang Ban | Zhang He, Cao Hong, Yue Jin, Jia Xu | Zhang Liao T 5; Xiahou Dun, Xiahou En, Cai Mao T 6; Cao Cao, Xu Zhu T 11. The last two groups can be earlier (3:07 and 6:07 in the author's battle) | none | 300 K.O.s |
| 18 Cheng Du | Liu Zhang, Meng Da, Zhang Yi | Zhang Ren and most others by place; Yan Yan T 9; **Ma Chao T 11 or 1 minute after enough officers are beaten** | none | Bases in 10 (two targets) |
| 22 He Fei (Wei) | Sun Quan, Lu Meng, Zhou Tai, Ling Tong, Xu Sheng, Chen Wu | Gan Ning T 12 or 1 minute after enough officers are beaten | none | Sun Quan and Lu Meng yourself in 20 |
| 23 He Fei (Wu) | Cao Ren, Xu Zhu, Xu Huang, Yue Jin | Zhang Liao by place; Xiahou Dun, Li Dian T 11 or 1 minute after an event | none | Xu Zhu and Cao Ren yourself in 10; Zhang Liao yourself within 2 of the arrival |
| 27 Mt. Ding Jun (Shu) | **All:** Cao Cao, Xiahou Yuan, Zhang He, Xu Zhu, Xu Huang and 12 more | none | none | Xiahou Yuan yourself; two bases in 15 |
| 36 Han Zhong (Shu) | Cao Cao, Sima Yi, Cao Pi, Zhen Ji, Cao Hong | Zhang He: when a Shu unit reaches a place, probably near the player's start [med]; Deng Ai and others T 7 | none | Sima Yi, Zhang He and Cao Pi yourself in 15 |

### 15.3 Proposals (to be tuned by play)

**Ideas only.** The author has not decided how the characters unlock their weapons (2026-12-24).

The reasons are from history or the novel, from general knowledge and not checked against a source. The times are guesses: none was played. The officers are not the ones of a stock target, except where noted.

| Officer | Stage | Two officers | Time | Reason | K.O.s |
|---|---|---|---|---|---|
| Zhao Yun | **27** Mt. Ding Jun | Zhang He, Xu Huang | 10 min | Zhao Yun broke through both to save Huang Zhong at the Han River | 700 |
| Zhao Yun, other choice | 14 Chang Ban | Zhang He, Xiahou En | 9 min | Fought Zhang He, and took the sword from Xiahou En | 700, tight |
| Zhang Fei | **36** Han Zhong | Cao Hong, Zhang He (also in a stock target, 15 min) | 12 min | Opponents of Zhang Fei in the Han Zhong campaign | 700 |
| Lu Bu | 2 Hu Lao Gate | Gongsun Zan, Liu Bei (also in a stock target, 15 min) | 5 min | Lu Bu chased Gongsun Zan, and the three brothers stopped it | **1,000** |
| Liu Bei | 18 Cheng Du | Zhang Ren, Ma Chao | 3 min after each arrival | Zhang Ren stopped Liu Bei at Luo; Ma Chao came to Cheng Du | 700 |
| Cao Cao | 8 Guan Du | Chunyu Qiong, Han Meng | 12 min | The guard of the supplies at Wu Chao, and the leader of the supply convoy. **Not Zhang He:** that officer can join Cao Cao | 700 |
| Zhang Liao | 22 He Fei | Chen Wu, Ling Tong | 8 min | Chen Wu fell there; Ling Tong covered the retreat | 600 |
| Sun Jian | 1 Hu Lao Gate | Xu Rong, Li Jue | 8 min | Xu Rong beat Sun Jian earlier; Li Jue brought the offer that Sun Jian refused | 700 |
| Sun Quan | 23 He Fei | Yue Jin; Li Dian | 10 min; 3 min after the arrival | They held He Fei with Zhang Liao | 700 |

- **Risk for Liu Bei:** the player must not win before Ma Chao comes, and Zhang Ren's arrival depends on where the units are. If this is unclear in play, use Meng Da (on the field from the start) in place of Zhang Ren.
- **Risk for Sun Quan:** the same. Li Dian comes at T 11 at the latest, and the win needs only two bases. Do not take the last base before that.
- **Zhao Yun and Zhang Fei:** 27 and 36 are also their horse stages, so one stage can serve both rewards. In 27 all officers are there from the start, which makes it the cleanest test stage.
- **Order of play:** the named officers first, then the K.O.s, then the commander.

### 15.4 Not verified

- Nothing in sections 14 and 15 was run by us in the game. The only battle used is the author's at Chang Ban.
- How often allies beat the named officers.
- Whether each named officer can be reached in time (gates and bases on the way).

**One battle that checks the most:** Zhao Yun on 27, Master. Note who beats Zhang He and Xu Huang and at what time, leave Cao Cao alive, and note the K.O.s when the enemies run out.
