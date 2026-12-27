# More than two outfits per officer: what DW6 allows, and a plan

Study and builds (2026-12-24). **Section 16 is the present state:** real outfit slots 3-9 for all officers. It replaces the two test builds of sections 14 and 15, which were both played and looked right, in the model view and in battle; they are kept as a record. Section 16 itself has not run in the game yet.

Marks: **[high]** = read in the assembly, or measured over all files. **[med]** = read in the decompile, inferred from several facts, or a search that can miss something. **[low]** = a guess.

Words: **outfit 0 and 1** = the two stock outfits as the code counts them. **Extra outfit** = 2, 3, ... in the code, so the third, fourth, ... for the player. **Record** = the 0xA8-byte officer record in the save. **Body** = the model file (`.g1m`). **Bank** = the list of loaded models or textures.

## 1. Result

- **It can be done, and each extra outfit can have its own model.** Every field that carries the outfit number is a byte or a 32-bit value, not a flag. [high]
- **Stock outfits never change the model.** All 41 officers have one body and two textures of the same layout. An outfit with its own body is new to the engine, but only two places look an officer's body up. [high]
- **Recommended limit: 8 per officer (2 stock + 6 extra);** nine were built in the end (section 16). This is a choice for comfort, because one button cycles through them. Ids and memory do not set it, because only outfits in use are loaded (section 3.4).
- **Recommended design:** the record keeps 0 or 1 at all times. The extra choice lives in a table of ours and in its own file next to the save. The stock game can then never read a number it does not know.
- **Smallest first test:** one battle with Zhao Yun in another officer's stock body and texture, forced by a config value. It needs no new file, no select screen change and no save change, and it already tests the own-model path.
- **Biggest risk:** bodies from other games. The engine work is moderate. A foreign skeleton must be bound to the DW6 joints, and that is separate work for each source game.

## 2. Where the outfit number lives

### 2.1 Fields

| Place | Field | Size | Mark |
|---|---|---|---|
| Officer record (save `+0xB58 + 0xA8 * officer`) | `+0x8C`, so `+0xBE4` for officer 0 | u32 | high |
| Flow object 0x775018 (`FUN_00404110`) | copies of the two players' records at `+0` and `+0xA8`; outfit at `+0x8C` and `+0x134` | u32 | high |
| Interim save block | save `+0x2D4C` and `+0x2DF4` (the flow object is stored at `+0x2CC0`) | u32 | high |
| Player struct in battle (0x75C434, stride 0xF8) | `+0x88` = pointer to that record | pointer | high |
| Unit | `+0x0D` outfit, `+0x0A` model, `+0x0B` texture number, `+0x04` body | bytes, pointer | high |
| Preview object | `+0x1C4` officer, `+0x1C8` outfit | u32 | high |
| Select screen | `+0x8C38` officer, `+0x8C40` outfit | u32 | high |
| Officer viewer screen | `+0x13020` officer, `+0x1302C` outfit | u32 | high |

The unit byte is the narrowest, so 256 values fit.

With Meng Huo on, the officer records live in the mod's own table and the kRecord patches of slot42 redirect the operands. All new code must ask for the live table and not use the save address.

### 2.2 Limits and toggles

The number of outfits is always `(record +0x94 >= 0x18) + 1`. That is the "level 25" rule. The toggle is `(n + 1) % count`, and the result is stored only if it is below 2.

| Function | Screen | Guard "below 2" |
|---|---|---|
| `FUN_005a8490`, test "more than one" `FUN_005a8460` | officer select (grid 0x5A7E3D, model view 0x5A82B0) | 0x5A84C8 `83 fa 02` |
| `FUN_005e27c0` at 0x5E2BC3 | officer viewer with a turning model, in scene 0xF | 0x5E2C11 `83 fe 02` |
| `FUN_005fa8d0`, test `FUN_005fa8a0`, called from the page `FUN_005fadb0` of the camp menu `FUN_005f9150` | battle preparation. Works on the flow copy, not on the save | 0x5FA8FD `83 fa 02` |

- The addresses and guards are [high]. The screen names are [med]; nobody checked them in the running game.
- The officer select screen has one chain of callers inside scene 3 (`FUN_005a68e0`). Musou, Free, Challenge and two-player mode would therefore share it. [med]
- The level rule is written out at 17 places: 5A7A34, 5A7A6E, 5A7BB7, 5A8219, 5A8474, 5A84A7, 5A8EAA, 5E24C2, 5E2BC3, 5E2E76, 5E31D6, 5E4326, 5EE27B, 5FA8AE, 5FA8E9, 5FB3AA, 60626A. Some only choose the help line with or without the outfit prompt. [high that these exist, med that the list is complete]
- `FUN_0060dc30` builds a new player record and copies the outfit only if it is below 2 (0x60DD09 `83 f9 02`), otherwise 0. `FUN_00404200` copies the whole record without a test. [high]

### 2.3 After the select screen

| Step | What happens | Mark |
|---|---|---|
| Battle start | `FUN_004eeab0` loads each player's body and texture with the record's outfit | high |
| Stage load | `FUN_004f02f0` loads outfit 0 for each officer in the stage. For an officer that a player uses it loads 1 and 0 | high |
| Unit creation | `FUN_004fd8b0`: a player's unit takes the player's outfit. An NPC with the same officer gets **1 if the player wears 0, otherwise 0** | high |
| Battle end | `FUN_0042cb60` copies the whole player record back into the save record, with no test | high |
| Interim save | `FUN_0060e2b0` copies the **whole flow object** (0x6C0 bytes) to save `+0x2CC0`, so both players' outfits are in the save a second time, at `+0x2D4C` and `+0x2DF4`. The resume (0x404C43-0x404C5C) copies it back and does not read the officer record again | high |
| Demo battle | `FUN_00407380` copies the officer records like a normal start | high |
| Event scenes in battle, victory pose, results | No code of their own found. `FUN_004ef0b0` has 11 callers and `FUN_004ef840` has 5, and none belongs to them, so they use the loaded unit | med |
| Pre-rendered movies | Always the stock look | med |

**The enemy copy needs no change.** If the player wears an extra outfit, the copy wears a stock one, and the stage load already brings that one in. In the design below the record always says 0 or 1, so this rule keeps working as it is.

## 3. From officer and outfit to model and texture

### 3.1 Stock [high]

- Body: archive entry `0x3A6 + model`. The outfit plays no part.
- Texture number: byte table 0x74D710 `[model] + outfit` (`FUN_004ef840`), which is `2 * model + outfit` for officers. Archive entry: `0x3EE + texture number`.
- **The outfit is not masked.** Outfit 2 of officer 10 would show the first texture of officer 11.
- For Meng Huo, `Hook_MAPTEX` applies `& 1` and returns 200 or 201.
- `FUN_004ef0b0(bank, model, outfit)` loads both. It first looks for the model number in the bank (0x4EF0C2-0x4EF0ED) and only then reads the file (0x4EF0F3). The texture follows in `FUN_004ef140` (0x4EF187).

### 3.2 The two lookups

Only two places fetch an officer's body from the bank: `FUN_004fdbb0`, which fills the unit, and the call at 0x507754 inside `FUN_005076a0`. [high]

The unit can therefore **keep the officer's own model number** in `+0x0A`. Everything that asks "is this an officer", the heights, the motion set and the weapon stay correct. Only the two lookups must return the other body when `+0x0D` is 2 or more.

### 3.3 Hooks needed

| # | Place | Change |
|---|---|---|
| a | entry of `FUN_004ef0b0` (`53 8b 5c 24 08 83 7b 08`) | outfit 2 or more: use a private body key, a private texture number and our own file read |
| b | `FUN_004ef840` | outfit 2 or more: return the private texture number |
| c | `FUN_004fdbb0` (`a1 bc c4 75 00`) | take the body with the private key |
| d | call at 0x507754 (`e8 67 3c 00 00`) | the same. For a body with one detail level also correct `+0x56F` after 0x5077C6 has written it (section 4.2) |
| e | the players' outfit reads in `FUN_004eeab0` (0x4EEAF7) and `FUN_004fd8b0` (0x4FD9A8) | a player's unit gets the extra number from our table |
| f | texture flag loop `FUN_004ef8b0` | give our textures the same flag change that textures 0-0xA1 get (texture `+8`: `and 0xFF11`, `or 0x11`) |
| g | preview (section 6) | load the chosen extra outfit and reload when the body changes |
| h | the three toggles and the outfit reads at 0x5A84FE and 0x5E2865 | longer cycle |

**Hook (a) must sit at the entry, not at 0x4EF0F3.** The "already loaded" test comes earlier. If the enemy copy has brought in the stock body first, a later hook would never run.

**Overlap with slot42.** 0x4EF840, 0x4EF0F3, 0x4EF187, 0x4EF915, 0x4FD985 and 0x4EEAE9 are already hooked for Meng Huo. 0x5A84A7, 0x5A84AF, 0x5A84FE, 0x5A8EAA, 0x5A8EB2, 0x5E2865, 0x5E2BC3, 0x5E2BCB and 0x60DD02 are redirected record operands. Extend those hooks, or patch a neighbouring instruction such as the "below 2" guards. A new hook must accept the bytes with and without slot42, and the feature must also work with Meng Huo off.

### 3.4 Keys

- **Body key:** 32 bits, compared as a whole. A private range is free. [high]
- **Texture number:** a byte in the unit (`+0x0B`) and in the draw object (`+0x567`). Stock uses 0-184. That includes the 19 textures 0xA2-0xB8 that always stay loaded (list 0x74D6FC). Meng Huo uses 200 and 201. **Free: 185-199 and 202-254, which is 68 numbers.** [high]
- 68 numbers are too few for every officer times every outfit. They must be **given to loaded outfits**, not to folders. Four slots are enough: player 1, player 2, and two for the preview. Then the number of folders has no limit from this side.
- The draw order uses `72 - model` for bodies (draw object `+0x560`, 9 bits). An extra body can keep the officer's value or get its own. [high that it only sorts in the code read; med that nothing groups by it]

### 3.5 Reading the files

An archive entry is not needed. The loader hook can take memory from the game's arena (`FUN_00403120`, `FUN_00402f50`, alignment 0x10), read the file directly, and put it into the bank with `FUN_004f0a50(key, pointer, size)`. `FUN_004f0b10` later turns it into a resource and frees the buffer, as for stock files. The stock reader is also synchronous on the same loader thread. [high for the stock steps, med for doing it ourselves]

The banks are emptied at battle end and at a preview change, and the private keys go with them. [high]

## 4. What an extra body must fulfil

### 4.1 Measured over the 41 stock officer bodies [high]

| | Range |
|---|---|
| File size | 297,420 to 562,692 bytes, mean 390,310 (Meng Huo's 679,344 works in the game) |
| Base joints | 128 in all 41 |
| Joints with accessory layers | 128 to 143 |
| Accessory layers | 1 to 9 |
| Joints per draw palette | 32 at most |
| Texture | 512x1024 DXT5 (19 officers), or that plus 256x512 DXT5 (22 officers); 699,084 or 873,852 bytes |
| Cloth data | in 39 of 41 (not Xiahou Yuan, Guan Ping) |

**An extra body should stay inside these ranges.**

### 4.2 Details

- **Skeleton.** Animations name joints by id, through the body's own table, with a range check. A missing joint is skipped. A joint the animation does not name keeps its rest pose. [high] Ids 0-88 must have the DW6 parents and rest rotations, or the officer's moves will twist the body. 89-92, 95 and 96 differ per model in stock. [high measured]
- **Base joints: 128 at most.** The pose buffer in `FUN_00687160` is 0x1800 bytes on the stack, which is 128 joints of 0x30. Stock keeps all joints above that in accessory layers. [high for the size; med that layers are why stock bodies with up to 143 joints are safe] One operation there (0x0E) copies by the total joint count. Whether it ever runs on such a body is not established.
- **Detail levels.** The highest level that may be drawn is draw object `+0x56F`. For an officer it is always 1, because it comes from the **model number** and not from the file (0x50777E-0x50778E). `FUN_00501b20` then reads the level list of the file without a range check. A body with one level, as all Strikeforce bodies, would be read past the end beyond 1,000 units or with more than 20 characters on screen. So set `+0x56F`, `+0x568` and `+0x56A` to 0 for such a body, or write its level twice into the file. [high]
- **Cloth.** Data from another game needs a converter. Without it the parts stay stiff but the body works. [med]
- **Face.** No separate face files were found. The face is part of the body. [med]
- **Weapon.** It hangs on joints 41 and 42 ([import_orochi.md](import_orochi.md)). Weapon, moves and voice stay the officer's.
- **Proof that a foreign body can run on an officer's motion set:** Meng Huo's body on Xu Zhu's set ([character_import.md](character_import.md)).

### 4.3 Memory and many officers

- The model bank has 41 slots (0x4EE86D) and the texture bank 108. A full bank drops an entry **without a message**. [high]
- Over 63 scenario files, stock and ported, the most different models in one battle is 23. Players and horses come on top, and two extra bodies still fit. [high for the count, med for the sum]
- At most two extra outfits are loaded in a battle, one per player. That is about 1.1 MB each at stock size, against roughly 130 MB of free arena in battle ([engine_fixes.md](../engine_fixes.md)). [med]
- NPC officers stay on stock outfits in this plan. Giving them extra ones would multiply bodies per battle and is not needed for the goal.
- Node matrices come from a per-frame arena. If it is full, a model is not drawn (`FUN_00501080`). Its size is not established.

Texture size: start with the stock layout. Larger textures were not checked for this path.

## 5. Save safety

**What would go wrong with a 2 in the record.** Only one of the two ways into the flow object tests the number (`FUN_0060dc30`, falls back to 0). `FUN_00404200` copies it as it is. The stock select screen (0x5A84FE) and viewer (0x5E2865) do not test it either. The stock game would show another officer's texture on the body. `FUN_0042cb60` would carry it back into the save after each battle. [high]

**Design:**

1. The record's `+0x8C` holds 0 or 1 only, in the save, in the flow copy, in the interim block and in the battle record. It is the last stock choice.
2. A table of ours holds the extra choice per officer. From the flow object on, a second small table holds it per **player**, so two players cannot disturb each other. It is filled where the flow record is filled (`FUN_0060dc30`, `FUN_00404200`), changed by the battle preparation toggle, and goes back to the officer table where `FUN_0042cb60` copies the record back.
3. The officer table, and two entries for the players of a suspended battle, are written to `save_outfits.dat` beside the save, with a checksum, like `save_guests.dat`. The file stores the **folder name**, not a number, so adding or removing a folder does not shift anyone's choice.
4. A missing folder, a bad file or the option switched off all give the stock choice from step 1.

| Case | Result |
|---|---|
| Stock game without the mod | shows outfit 1 or 2, the last stock choice |
| Save copied without our file | the same |
| Interim save, then resume | stock restores the outfit worn when the battle was suspended, even if the officer's choice changed later. Our two player entries do the same for extra outfits. If they are missing or do not fit the officer numbers at `+0x335C` and `+0x3360`, the stock outfit shows |
| Interim save resumed without the mod | the stock outfit from the interim block |
| Two players, different officers | one entry each |
| Two players, same officer | not established whether the game allows it. The table per player covers it |

slot42 already has the load and store hooks for `save_guests.dat`, but they run only with the added officers on. The outfit file must not depend on that.

## 6. Select screen

**Preview.** `FUN_004eed40` always loads outfit 0 and 1. `FUN_00500a50` compares the outfit each frame and swaps **only the texture**. [high]

- Extra outfit with the stock body: load its texture as well, and the stock swap works.
- Extra outfit with its own body: start the preview reload (`FUN_005003e0`), as for a change of officer. The select screen reloads only when `+0x8C38` differs, so the toggle must force it. The reload sets the preview's outfit back to 0 (0x500440) and its loader knows only outfits 0 and 1 (0x4EEE35), so the hook must load the wanted outfit and set it again afterwards. Expect a short wait and a restart of the idle pose. The time was not measured.

The character grid shows no 3D model. It appears in the model view (Shift / Square).

**Button.** The same button can cycle through all of them. The order is outfit 1, outfit 2 if unlocked, then the extra ones.

**What shows the choice** (built as step 2, see 16.4). `FUN_0056d7a0` draws up to two portrait diamonds marked "1" and "2", from `station_e[26]`, with the current one bright. Four callers: 5A8ED1, 5E4345, 5EE2BC, 6062AB. It has room for two pictures only (loop below 2, 0x34 bytes each). Its formula puts a third picture at y = 1008, partly outside the 1024 sheet. [high for two pictures, med for the third position]

- **Step 1:** draw the **outfit's name** with our own overlay near the diamonds, for example "3/4 Strikeforce evolution". For an extra outfit both diamonds are dimmed.
- **Step 2, wanted by the author:** a row of up to 8 diamonds on every screen that shows them: officer select, battle preparation and the summary after a battle. All four callers use the one function `FUN_0056d7a0(sheet, count, selected)`, and it draws from the right edge to the left (start x = anchor - count x size). So one replacement serves every screen: our own row at the same anchor, with smaller diamonds from 3 outfits on, so that 8 keep about the width that the screen allows. The free width per screen must be measured. The author says that the summary after a battle shows the diamonds too; the likely caller is `FUN_00605f20` [med].
- A name says more than a number, because players choose their own folders.

The officer's face picture and the portrait stay the stock ones.

**Change during a battle.** The third toggle belongs to the camp menu, which is part of the battle scene. If it can be used after the units exist, stock survives because both textures are loaded, but an extra body would not be. Rule: the two lookups follow the unit's own outfit byte, which is fixed when the unit is created. A choice made there counts from the next battle start (`FUN_004eeab0`), or the toggle offers only outfits that are loaded.

**Unlock (decided by the author, 2026-12-24; the steps for nine outfits are in 16.5).** One menu option for all outfits, outfit 2 included: **level steps** (outfits 1-8 at level 1, 5, 10, 15, 20, 30, 40, 50), **all open from the start**, or the stock rule (outfit 2 at level 25; then the extra ones too). The count becomes one function of level and option, called from the 17 places that write out the stock rule (section 1). Extra outfits are a look only: weapon, moves and voice stay the officer's.

## 7. How players add outfits

The first plan. What was built is simpler: 16.1.

```
mods/outfits/<officer>/<name>/
    body.g1m       optional; without it the officer's own body is used
    costume.g1t    the texture
    outfit.ini     optional: shown name, sort number, author
```

- `<officer>` is the stock file name part or a plain English name. The mod ships the list.
- Folders are read once at start and sorted by the sort number, then by name.
- Each file is checked before use: magic and sizes, base joints at most 128, joint ids, palettes at most 32, texture format and size. A bad folder is skipped and named in the log and in the menu.
- **In-game menu:** feature on/off, unlock rule, and a list per officer with the names found and any error.
- **Limit: 6 extra per officer.** Reasons: one button that only goes forward, and a reload for each step with an own body. Ids and memory would allow more, so the number can be raised later without a new design.
- We ship no game files. Outfits made from other games must come from a converter that the player runs on their own copy.

## 8. First tests

1. **Another officer's stock body on Zhao Yun, in a battle only.** Model 10 with body entry `0x3A6 + 9` and texture entry `0x3EE + 18` (Sun Jian), under private keys, forced by a config value. No files, no select screen, no save. It tests the keys, both lookups and the enemy copy.
2. **The same as a third outfit** on the select screen. It tests the toggle and the preview reload.
3. **A recoloured texture from a folder,** on the stock body. It tests our own file read.
4. **An own model from a folder:** Meng Huo's converted body, which is known to work in the game.
5. Only then a body from another game.

## 9. Stages

Stages 1a to 5 are built, without texture-only outfits and without names (section 16). Stage 6 is [import_dw8_outfits.md](import_dw8_outfits.md).

Sizes: S = a few small hooks, M = several connected hooks or a new part, L = a project of its own.

| Stage | Content | Size | Test for the author |
|---|---|---|---|
| 1a | Hooks a-f; stock body forced for one officer by a config value | S-M | One battle as Zhao Yun: Sun Jian's body appears; moves, horse, musou and victory pose are normal. One battle with a second Zhao Yun as an enemy: the enemy wears a stock outfit |
| 1b | **Built without the toggle, see section 15:** the setting chooses the body, the outfit button keeps its two stock steps. The plan was: toggle and preview (g, h) for that officer | M | Zhao Yun, model view: press the outfit button until Sun Jian's body appears, then go on to outfit 1 again. Press fast. Then one battle |
| 2 | Folder scan and own file read, texture only | S-M | Put the recoloured folder in, see it in the preview and in a battle |
| 3 | Own body file, checks, clear errors | S-M | Meng Huo's body as an outfit in one battle; then a damaged file: the game starts and the menu names it |
| 4 | All officers, name label, menu, unlock option | M | Cycle on three officers in select, viewer and battle preparation |
| 5 | `save_outfits.dat`, interim save, two players | M | Choose, quit, start: the choice is still there. Start once without the mod: outfit 1 or 2 shows. Resume an interim save. One two-player battle |
| 6 | Converter for the first other game (Strikeforce: skeleton fits, import_multiraid2.md) | M | One evolution body in one battle: look at shoulders, hands, skirt and weapon grip |

Before stage 5 the choice is lost at exit. That is intended, and it keeps the save untouched during the first tests.

## 10. Risks

| Risk | Answer |
|---|---|
| Foreign skeleton: twisted joints, stiff cloth, too many joints | Converter with checks. Start with the game whose skeleton is nearest to DW6 |
| Preview reload on another thread: crash or wrong model on fast presses | Accept the next press only when the preview is ready. Stage 1b (section 15) has no reload on a press; test it with the toggle. Built since: the game's own abort and restart are used, see 16.3 |
| A 2 reaches the save | The record never holds it. In a debug build, check at each store |
| Clash with the slot42 hooks | Extend those hooks. Test with Meng Huo on and off |
| Meng Huo himself: `& 1` in his texture hook | Handle extra outfits before that hook |
| A full bank drops a model silently | Log it. The two bank sizes are plain constants |

## 11. Not established

- Nothing was run. All of this comes from the files and the code.
- The size of the per-frame node arena, and whether operation 0x0E runs on bodies with more than 128 joints in total.
- Whether two players can choose the same officer.
- Which screens the four diamond displays belong to in the running game, above all `FUN_00605f20` in scene 0xB.
- The gallery: no outfit code was identified as belonging to it.
- ~~Whether the outfit toggle of the camp menu can be used after the battle has started.~~ It cannot (16.2).
- How long a preview reload takes.
- Whether any drawing code groups objects by model number.
- Whether the Strikeforce bodies fit the DW6 skeleton. That is the subject of the other study.

## 12. Questions for the author

All answered: a menu option decides (16.5), numbered diamonds (16.4), a look only.

1. Extra outfits: open from the start, or at level 25 like outfit 2?
2. Is the outfit's name on the select screen enough, or do you want numbered diamonds like the stock ones?
3. Is an extra outfit a look only? Weapon, moves, voice and portrait would stay the officer's.

## 13. Transformation in battle (added 2026-12-24)

**Built on 2026-12-26, off by default, not yet seen in the game: section 13.12.** Sections 13.1 to 13.11 are the study before it; where they differ, 13.12 is right.

The wish: the officer changes to the evolved body for a time and then back. An option in our in-game menu, offered only when the Strikeforce outfits are there.

### 13.1 Result

- **Yes, and by replacing the model, not by posing two.** The game has a function for it: `FUN_00501760` drops the model, texture and cloth of a living draw object and attaches new ones. The code calls it for a living **weapon** whose model number changed (0x507C6F), and for bodies when a unit appears. It has its own branch for officer bodies. [high] Whether the weapon case ever happens in a normal battle is not established, and no call for an officer who is already on screen was found.
- **Trigger: the Tome.** It has a clean on/off state with a known length. A Musou has not.
- **Size: M** in all, for the evolved body on top of stages 1a and 3. The change itself is small and can be tested alone (T2). Loading, the horse and the frame interpolation make the rest.
- **Biggest unknown:** how the change looks. Nothing here has run.

### 13.2 Who holds the model

| Part | Where it gets the model | After a change | Mark |
|---|---|---|---|
| Draw object (unit `+0x34`) | `+0x3C` model, `+0x4C` texture, both counted references | new | high |
| Pose | joint memory `+0x40` is taken anew each tick by `FUN_00501b20`, by the size of the current model | fits | high |
| Animation | unit `+0x44`, `+0x48` and `+0x15C`, not in the draw object | goes on at the same frame | high |
| Cloth | `+0x64`, made from the model | released and made new by the same function; it starts at rest and settles | high / med for the look |
| Weapon | its own draw object. It hangs on the **address** of the body's draw object and a joint id (41, 42, 31, 32), set each tick (`FUN_00507990`) | stays | high |
| Aura and other bound effects | the draw object's address `+0x30` and a joint id, looked up in the current model each time (`FUN_00578340`) | stay, if the body has that joint | high for this helper, med for all effects |
| Shadow | drawn from the same draw object | follows | med |
| Unit `+0x04` | pointer to the stock body | nobody found who reads it in battle. Leave it, and `+0x0A`, `+0x0B`, `+0x0D` too | med |
| Horse | `FUN_00501760` binds the new cloth to the horse's draw object (0x5017DA-0x5017F3). The attach step of mounting (`FUN_00503c50`, in `FUN_00507cb0`, only while `+0x44` is 0) is not repeated | **only partly redone** | high for the code, med for the effect |
| Our frame interpolation (`frame_interp.cpp`) | compares only the number of matrices, not the model | may blend the skin palettes of two bodies for one tick. Must be told to start anew | high |

### 13.3 The safe point

In a tick, 0x40B685 `FUN_004e9720` prepares the visible units, and 0x40B68E `FUN_00505740` then starts the pose work. The code for the weapon change is in the first of the two. [high]

So: wrap the call at 0x50699B (`FUN_005078c0` returns the unit's draw object). For a player's unit, compare `+0x3C` with the wanted body. If they differ:

1. call `FUN_00501760` (ESI = draw object, ECX = model, stack = texture);
2. set the detail level bytes (section 4.2);
3. give `+0x560` its own value and call `FUN_005085a0`, as the weapon change does;
4. tell our frame interpolation to forget this object.

The wanted body is **worked out anew each tick from the game state** and never stored. If the game rebuilds the draw object with the stock body, the next tick puts it right. Enemy copies are not touched.

**The other way, two bodies at once,** needs a second draw object with a second pose and cloth each tick, and weapons, effects and horse must still be moved from one to the other. Larger and less safe.

### 13.4 Loading

- Load the evolved body and texture at the battle start with hook (a), under a private body key and a private texture number. `FUN_004eeab0` does this for each player. No file is read when the trigger fires.
- Cost: about 1.1 to 1.5 MB per player at stock size.
- Worst case, two players who both wear an extra outfit and both transform: 4 private textures, and 4 extra bodies in the 41 model slots. The measured maximum of 23 leaves room. [med]
- Two players with the same officer share the loaded files. Each has their own state.
- If the evolved body is already the chosen outfit, or did not load, nothing happens.

### 13.5 The Tome state

`FUN_004f6cc0` sets actor `+0xE0` and `+0xE4`. **`+0xE4` counts down. `+0xE0` keeps the start value and becomes 0 at the end** (0x50F1BA-0x50F1FF). So "`+0xE0` is above 0" is the switch. [high]

The values are [high]. The seconds assume 60 units per second [med].

| `+0x150` | Attack | Units | Seconds | with skill 0x31 / 0x32 |
|---|---|---|---|---|
| 0 | True Speed | 600 | 10 | 20 / 30 |
| 1 | Swift Attack | 900 | 15 | 30 / 45 |
| 2 | Volley | 600 | 10 | 20 / 30 |
| 3 | Fire | 300 | 5 | 10 / 15 |
| 4 | Rockfall | 300 | 5 | 10 / 15 |

5 seconds is short. A minimum of our own, for example 15 seconds, can keep the look longer. It is only a look, so it does not change the attack.

### 13.6 Going back

| Case | Rule |
|---|---|
| End of the timer | `+0xE0` is 0 (and our minimum has passed): back at the next tick |
| On a horse | First version: do not change in either direction while unit `+0x26C` is set. The body stays as it is until the officer dismounts. Later: set draw object `+0x44` to 0 after the change, so that the game binds the cloth to the horse again [med] |
| Death | The game cuts the draw object loose with the body it has (`FUN_00506a40`) and lets it fade. Do nothing |
| Victory pose, event scene in battle | Same unit as far as was found [med]. Go back when the battle result is set, so that the officer's chosen outfit is seen |
| Level-up | No tie to the model found [med] |
| Interim save | The Tome timers are saved and restored (`FUN_004f5da0`, `FUN_004f5840`). After the resume the body follows by itself. Our own minimum is not saved |
| Battle end | The draw objects and the bank are emptied as always |

### 13.7 Hiding the change

- **Tome start:** the game shows effect 288 (0x120) at the officer, a sound (0x1D) and a voice line, all in the same tick as the timer. No camera cut was found there. One call in it was not read (13.11), so a short freeze or a shake is possible. Our aura starts then too. Whether effect 288 covers the body was not seen. [high for the calls]
- **End:** there is no stock effect. We can place effect 288 again, the way `FUN_00576420` does.
- The pose does not jump, because the animation goes on. What can show is the changed outline and the cloth as it settles.

### 13.8 Tome or Musou

| | Tome | Musou |
|---|---|---|
| State | one timer | no timer found. Motions 0x1A4 (start), 0x185-0x191, on a horse 0x1A5, 0x198 and 0x199 |
| Length | 5 to 45 s | as long as gauge and button last, ends at any moment |
| How often | limited by Tomes | often: a new cloth each time |
| Horse | wait until dismounting | mounted Musou needs the horse binding at once |
| Cover | effect, sound, aura | start pose 0x1A4 with its own effect |

**Tome first.** Musou can follow as a second choice: change at 0x1A4, and go back some seconds after the last Musou motion.

**Correction:** actor `+0xD8` is not a Musou timer, as `renbu_musou.md` says. It is an item's effect: case 8 of `FUN_004eb630` fills the Renbu gauge and sets `+0xD8` and `+0xDC` to a base of 1,800 frames. It must not be used as the Musou trigger. [high]

**Level 50:** record `+0x94` is at least 0x31, read through player struct `+0x88`. One comparison. [high for the field; the stock rule for level 25 uses 0x18]

### 13.9 The cheap version

Same body, other texture: the call pair the preview uses (`FUN_00666950`, `FUN_00408ba0`) plus the aura. Outfits 1 and 2 are both loaded in every battle, so changing between them needs **no file, no loading, no new cloth, and it works on a horse**. Size S.

It does not show wings, horns or armour, and the evolved textures do not fit the stock body. It is a good fallback and a first step, not the wish itself.

### 13.10 Stages

| Stage | Content | Size | Test for the author |
|---|---|---|---|
| T1 | **First test, needs nothing else:** the officer changes between outfit 1 and 2 while a Tome runs | S | Zhao Yun, one Tome on foot, one on a horse. Does the change come with the flash, and does it change back? |
| T2 | **The risky part:** body change to the stock body of another officer of the same battle. It is already loaded (`FUN_0050b3c0`, `FUN_004ffc90`), so this needs no stage before it | S | The same on foot: cloth, spear, aura, shadow. Then mount during the Tome |
| T3 | Evolved body from the folder (needs stages 1a and 3), checks, menu option, level 50, minimum time, effect at the end | S-M | Xiahou Dun: change, die, win, two players |
| T4 | Musou as a second trigger, change on a horse | M | Ten Musou attacks in a row, on foot and mounted |

### 13.11 Not established

- The look: effect 288, the cloth after a change, and whether the change costs a visible hitch.
- What the virtual call at 0x4F6E90-0x4F6EA3 does at the Tome start (vtable `+0xA8`, arguments 0x3C, 0x28, 0xC8).
- Whether every bound effect reads the joints fresh. Only the common helper was read.
- Whether a Tome can start on a horse. No test for it was found in `FUN_004f6cc0`.
- Whether the game's own cut scenes in battle hide or rebuild the draw object.
- Whether skins or crowd drawing group bodies by the sort number.

### 13.12 As built (2026-12-26)

**For the player.** `[Content] transform`: 0 never (default), 1 during a Musou attack, 2 also while a Tome runs. `[Content] transform_level`: the level the officer needs, 0 (default) none. An officer in outfit 1 or 2 takes on his evolved look (outfit 8) and goes back 45 ticks (0.75 s) after the attack. It needs `extra_outfits` and the files of outfit 8. Switching it on counts from the next start of the game (the hook is not placed otherwise), 1 to 2 and off at once, the level from the next battle. Only the ini has it: no line in the F10 menu or the launcher until it has been seen in the game. Whether outfit 8 is unlocked is not asked.

**Loading.** `LoadTransformation`, called where the players' own outfits are loaded with the battle: body and texture of outfit 8 go into the banks beside the stock pair, under the usual keys (section 16). At least 16 MB must be free. The log gives the counts of the banks and the free memory. A pair is 0.9 to 1.2 MB on disc. A full bank, missing files or a refused file: a line in the log and no change of look in that battle.

**The place.** The call of `FUN_005078C0` at 0x50699B in `FUN_00506990`. It runs once per tick for each drawn unit, inside `FUN_004E9720` (0x40B685): after the pose and cloth jobs of the tick before were joined in `FUN_004E9120`, before `FUN_00505740` starts new ones, and before the lists for drawing are made. The game puts new bodies on units at this same place. Only the two players' units and their mirages are looked at.

**The exchange.** `FUN_00501760` (ESI draw object, ECX body, pushed texture), then `FUN_00654A20` for new cloth and strings, then the wind as `FUN_005076A0` sets it (`FUN_00654870` with scene + 0xFA8AC). Old cloth goes back before the new is made. The new cloth is bound in the rest pose of the skeleton (0x667B80), not in the pose of the moment. The sort number +0x560 stays, so weapon, moves and hit boxes are untouched; tassels of the weapon bind to the new body by themselves each tick (`FUN_006537A0`).

**When not.** Word 0 of the battle state at `[0x75C4DC]`, mask 0x00600E0E: bits 1, 2, 9, 10, 11 ways out of the battle, bit 3 stage won or lost, 21 and 22 opening scenes. With one of these set he goes back at once. Bit 3 is set before the result pose starts, in the same tick, so he goes back before the victory scene. Bit 20 is the freeze at the start of a Musou and must not count. A dead officer stays as he is. On a horse (unit +0x26C) nothing changes either way.

**What follows by itself.** The aura of outfit 8 and the mirages ask `WornNow`, so both change with him. The smooth motion above 60 Hz (`frame_interp.cpp`) does not blend between two different bodies.

**Tests, without the game running.** `tests/transform_test.cpp` runs the game's own code on real bodies: 41 officers, 1640 changes one after the other, 10110 steps of cloth, no memory or reference lost, no use after free, cloth finite. It also covers the triggers, scenes, horse, death, both players and switching off. `tests/extra_outfits_test.cpp` covers the loading, `tests/evolved_aura_test.cpp` the aura.

**Open.**

- The look: whether the change needs effect 288 (13.7), how the cloth settles, a hitch, the shadow.
- Scenes with a camera in the middle of a battle: no flag was found. A Musou ends there, so he is back after 45 ticks; with a Tome running he can still be changed in it.
- On a horse. Next step: after the exchange set +0x44 of the draw object to 0, so that `FUN_00507CB0`, which follows in `FUN_00506990`, binds the cloth to the horse again. It also calls `FUN_004F8B10`, whose side effects were not read.
- Memory for the cloth: `FUN_00654A20` does not check whether it got its block. The same holds for every officer the game puts on the field.

### 13.13 Called up with the Musou button (setting 3, 2026-12-26)

As in Strikeforce: with a full gauge the first press of the Musou button turns him, the second one is the attack, and he turns back when the attack is over. The first press costs nothing, and without a second one he stays as he is. [built, tested offline; not yet seen in the game]

**The button.** For a player, on foot and on a horse, it goes through one call of `FUN_005124E0`, at 0x5120B8. `MusouCheck` takes its place and asks `OnMusouButton` first. It keeps the press for itself only when the look is loaded, he is on foot and wears outfit 1 or 2; in every other case the attack starts as always. The double Musou of two players (`[esp+0x20]`) goes straight through. A press during the change does nothing.

**The move is action 0x125 with clip 0x125. Both numbers are taken: moveset builders must leave them free.** They are free in all of about 90 motion sets (stock, guests, movesets) and in none of the ranges the game treats in a special way. Below 0x140, so no attack record is read. The action record is a copy of the stance's (0), next action 0, flags 0x00100000: a hit does nothing to him meanwhile (`FUN_0051D130`).

**The clip is our own work and needs no other game** (`tools/anim/transform_poses.py` -> `src/game/transform_poses.inc` -> `src/game/transform_clip.cpp`): from the stance he crouches and gathers (frames 0-32), flings the arms open (39), holds, and is back in the stance at frame 90 (1.5 s). The body changes at frame 37, with the game's own burst (effect 0x1A, `FUN_0057ABD0`, with its sound). It is made from the officer's own stance when his motion set is linked: the stance file is copied, curves are added for hips, legs, spine, arms, neck and head, and those joints point to them. One table fits all, because the rest rotations of the officers are the same and thigh and shin are equally long, so the feet can stay planted.

- **When:** after `FUN_0050A960` has linked the set (call at 0x50B22A), because many officers' stance is in the shared files of PtnMotion. The clip pool of a set has 512 places, the largest set uses 254. The game's clip maker copies the data, and the clip goes with the bank.
- **No clip** (a stance file that is damaged or of another kind): he changes at once, without the move.
- **Checked:** `tests/transform_called_test.cpp`, the game's own code with 75 motion sets. The clip maker over 89 stances: the six it refuses are a horse and siege engines. Ankles leave their place by at most 3.2 units, start and end are 0.1 degrees from the stance.
- **Strikeforce's own:** clips 53 and 54 of its sets (51 frames; tuck, then arms spread) are probably its transformation [med]; ours follows that idea. Nothing of it is used.
- **DW6 has no such move.** 0x1A4, with which computer officers begin the Musou on the ground, has no clip of its own; they stand in their stance.
- `FUN_00579030`, the glow of a charge (type 3), closes at once for players, so it could not be used.
- **Only the game can show:** how the move looks at speed, the burst, and whether the first press feels right.

## 14. Test build: stage 1a (added 2026-12-24)

Played once: no fault seen in the body, shoulders or moves. 118 MB were free in battle, and the banks stood at 30 of 41 and 52 of 108. The keys and the select screen below are as they were in that build; section 15 has the present ones.

Removed since; section 16 has its successor. It was `src/game/test_body.cpp`, switch `[Tests] test_zhao_yun_body`, off by default. A player's Zhao Yun wears Sun Jian's stock body and texture in battle. The select screen, the model view and the battle preparation still show Zhao Yun, because they use another manager and another unit slot. They need stage 1b.

Three calls are redirected. That is less than hooks a-f, because the extra body is a second entry in the banks and Zhao Yun's own stays loaded.

| Address | Stock call | What ours does |
|---|---|---|
| 0x40A5AD | `FUN_004EEAB0(banks, players)`, the last bodies of a battle load | Runs the stock function. With the switch on and officer 10 as a player, it then loads entry 0x3AF (body) and 0x400 + outfit (texture) under the keys 0x44570000 and 0x44570100 + outfit. The game's own functions read, store and convert them |
| 0x507754 | `FUN_0050B3C0`, body of a new draw object | Player slot, model 10, both entries there: the private body. Else the stock lookup |
| 0x507772 | `FUN_004FFC90`, its texture | The same question, so body and texture never mix |

**Save safety.** The private keys exist in two places only: the constants of that file and the two bank arrays on the game's heap. `FUN_004EEA10` empties the arrays at battle end. Record, player structure, flow object and unit keep officer 10 and outfit 0 or 1. The offline test compares the flow object, the whole save in memory, the records, the player structures and all units before and after each load and each lookup: no byte differs.

**Shoulder plates.** Zhao Yun's moves carry joints 91 and 92 relative to his own rest pose. His right plate lies a quarter turn from Sun Jian's there, so Sun Jian's right plate would stand on edge: a median of 97 degrees from its rest over 60 of his clips. The loader therefore changes four matrices in its own copy of the body (`MM1G` 43, 65, 103, 110). After that the median is 43 degrees, near the left plate's 37. **An own body for an officer needs the same care: a joint that the officer's moves carry must have the officer's rest pose.** [high for the numbers, not seen in the game]

**Cloth.** Waist cloth and cape are made from the body file (`FUN_00501760`), so they follow the body. Their parents and collision shapes are on joints 2, 5, 6, 19, 20 and 97, which both skeletons have. Zhao Yun's moves use no joint above 114, and the body has 128. [med: the record fields were read only in part]

**Offline test:** `tests/test_body_test.cpp` (now `tests/extra_outfits_test.cpp`), with Meng Huo's real hooks in place or not. It covers the switch off and on, both outfits, the computer's Zhao Yun and Sun Jian in the same battle, two players, a file that cannot be read, a full bank, another build of the exe, and ten battles in a row.

**Checked against the rest of the code.** A player's unit takes its outfit from the same record as our load (0x4FD98E-0x4FD9AE). No other part of the mod changes these places. The texture replacement keeps its state per Direct3D texture, so two copies of Sun Jian's texture do not disturb each other. The third lookup by model number, 0x507044, is for the items that `FUN_004FFA40` puts down. [high; the last one med]

**Not established:** everything that must be seen. The unit's own body pointer (`+0x04`) still names Zhao Yun's body; no reader was found in battle [med]. If the whole figure is distorted, look there first. Also the free memory of a very large battle, and whether the renderer groups objects by the sort key at draw object `+0x560`, which an enemy Zhao Yun shares with the player's.

## 15. Test build: stage 1b (added 2026-12-24)

Played: "works, he looks good", in the model view and in battle. The setting and `test_body.cpp` are gone; 15.1 and 15.2 still hold for section 16 except for the keys.

The select screen shows the extra body too, and a body can come from files. `[Tests] test_zhao_yun_body` has three values: 0 off, 1 Sun Jian's body, 2 the files `mods\outfits\10\6\body.g1m` and `texture.g1t`. Still only for a player's Zhao Yun. Code: `src/game/test_body.cpp` and `src/game/outfit_files.cpp`.

### 15.1 The preview

**The preview uses the same body and texture files as the battle.** `preview.bin2` of Meng Huo holds only moves. An extra outfit needs no file of its own for the select screen. [high]

Both screens (0x5A8515 and 0x5E283B) start `FUN_005003E0`. That runs 0x4FFCD0 on a loader thread, which loads the body, both textures and the moves of one officer into the preview's own banks (`FUN_004EED40`). When the player moves on, the game sets an abort flag, waits until the thread has ended, empties the banks (`FUN_00500990`) and starts again. So a load never runs beside a release. Our load sits inside the same thread function and obeys the same flag. [high]

| Address | Stock call | What ours does |
|---|---|---|
| 0x40A5AD | `FUN_004EEAB0`, last bodies of a battle load | As in section 14, with either look |
| 0x4FFCE0 | `FUN_004EED40`, the preview's load | Runs the stock function, then loads the extra body and the textures of both outfits |
| 0x507754 | `FUN_0050B3C0`, body of a new draw object | The private body for the unit of a player, or for the preview's own unit (`units + 0x1410`) |
| 0x507772 | `FUN_004FFC90`, its texture | The same question |
| 0x500A9D | `FUN_004FFC90` in `FUN_00500A50`, the outfit button | The same question. This button changes the texture alone, so the preview shows the extra body only when the textures of both outfits are there |

Keys: `0x44570000 + look * 16 + part`, with part 0 = body and 1 + outfit = texture. The files have one texture for both outfits, so the outfit button changes nothing with value 2.

The buffers of the files are freed right after the bank has made its resources. That is safe: the two handlers (0x500AE0, 0x50EAB0) free a stock file themselves before they return (0x500B62-0x500B71, 0x50EB65-0x50EB74), so a resource never keeps a pointer into its file. [high]

Files are read and checked on the loader thread. The main thread waits only while Direct3D makes the resources, as with a stock body.

### 15.2 Own files

They are read by path at each load, not through the archive: free archive entries are scarce, they must be named before the archive opens, and this way a file can be changed without a restart. `loose_files.cpp` skips `mods\outfits`.

The game does not check a body, and a bad number in it is a crash or a write past a buffer. So `CheckOutfit` refuses a file unless:

- **`body.g1m`** is `_M1G2300` with the known chunks and exact sizes;
- the skeleton has 128 base joints as Zhao Yun's, no holes in the joint table, and each parent before its children;
- the mesh is for PC, has the 9 sections in order, 16-bit indices in range, and palettes of at most 32 entries;
- there are exactly four level lists with the stock heads (0,0,0), (1,0,1), (0,1,0), (1,1,1);
- every material asks for a picture that the texture file has: with one picture, only number 0;
- **`texture.g1t`** is `GT1G0500` with 1 to 8 pictures, DXT1 or DXT5, and sizes that fit to the byte;
- each file is at most 16 MB.

The chunks for moving cloth and strings (`LLOC`, `ONUN`) and the counts in `FM1G` are checked too since 2026-12-25 (section 17). Of the 41 stock officers 40 pass. Zhang He's stock skeleton has 127 base joints and is refused (16.7). A converted body for him with joint 81 put in passes (import_dw8_outfits.md, 18.8).

**The first real pair passes** (Zhao Yun's DW8 look, `extracted/tests/outfits/10/6`, state of 2026-12-24): read and checked in 0.7 ms from the file cache. Its 128 joints are the first 128 of Zhao Yun's stock body, bit for bit. Vertex layout, material and mesh part types are ones that stock officers use. It has no cloth chunks and one skeleton layer, exactly like the stock bodies of Xiahou Yuan (N18) and Guan Ping (N33). [high]

A missing or refused file means the stock look and one log line with the reason. In the preview the line comes once, not at each visit.

### 15.3 A general fit for other skeletons (proposal, not built)

`FitShoulders` has four matrices with fixed numbers for Sun Jian. The same can be done for any body at load: for each joint that the officer's moves carry, `MM1G' = inv(rest of the officer) * rest of the body * MM1G`, with both rest poses worked out from the two skeletons. A body made on the officer's own rest pose does not need it.

### 15.4 Test and open points

`tests/test_body_test.cpp` ran the game's own preview load, outfit button, release and lookups with stand-ins for Direct3D, the file reader and the thread hand-over. It covers all three values, both outfits, 120 changes of officer in haste, the load broken off at each stock read and while each of our own entries is made, missing, cut, swapped and mismatched files, files the game refuses, the switch changed between load and draw, two players, computer officers, a full bank, another build of the exe, Meng Huo on and off, and 3,000 damaged bodies. The game's memory for save, records, player structures, flow object and units is the same before and after each load.

**Not established:** everything that must be seen: the picture in the preview, the time of a real load, the hand-over between the two real threads, and what Direct3D says to an own file. The test runs on one thread.

## 16. Outfit slots 3-9 (added 2026-12-24)

`src/game/extra_outfits.cpp`, `outfit_diamonds.cpp`, `outfit_files.cpp`. Two settings in `[Content]`:

| Setting | Values | Default |
|---|---|---|
| `extra_outfits` | 0 = exactly stock, 1 = on. At 0 not one byte of the game is changed. On: at the next start. Off: at once, from the next load of an officer | 0 |
| `outfit_unlock` | 0 = level steps, 1 = all from the start, 2 = original (level 25). Live | 1 in this test build |

### 16.1 For the player

- Files: `mods\outfits\<officer, 2 digits>\<slot 3-9>\body.g1m` and `texture.g1t`. Both are needed; other files in the folder are ignored. All 41 stock officers. The folders are read at start.
- The outfit button goes through 1, 2 and every slot that exists and is open. A missing number is skipped by the button and by the diamonds, so gaps are fine. The numbers: 1-2 stock, 3 DW3, 4 DW4, 5 DW5, 6 DW7, 7 DW8, 8 Strikeforce evolved, 9 Dynasty Warriors: Origins.
- The look changes, nothing else. Computer officers always wear stock outfits.
- Added officers (42 and up) have further outfits in `mods\guests\<name>\outfits\<look>\`, with the names in new_characters.md 5. Meng Huo keeps his two. `outfit_unlock` holds for all of them.

### 16.2 Places

29 places, each compared with the stock bytes first; if one differs, nothing is installed and one line is logged.

| Place | What ours does |
|---|---|
| 14 level tests `cmp [record+0x94], 0x18` (list in `kLevelTests`) | The carry now says "fewer than two outfits". All registers are kept |
| 0x5A84C8 select, 0x5FA8FD preparation, 0x5E2BE4 viewer: the store behind the button | The next outfit. The record gets 0 or 1; an extra choice goes to our table and leaves the record alone |
| 0x5A84F8, select: "is this officer's model shown?" | Also compares the outfit, so that a change starts the load |
| 0x5A8515, 0x5E283B, the call of `FUN_005003E0` | Notes which slot the new preview shows |
| 0x5A8ED1, 0x5E4345, 0x5EE2BC, 0x6062AB, the call of `FUN_0056D7A0` | The row of diamonds |
| 0x40A5AD, 0x4FFCE0, 0x507754, 0x507772, 0x500A9D | Load and lookup as in 15.1, for any officer and slot. The two at 0x5077xx also serve the player's mirages (section 19) |

The other three of the 17 tests (0x5A84A7, 0x5E2BC3, 0x5FA8E9) stay as they are: their result is replaced a few instructions later.

**The preparation screen counts.** The last bodies are loaded when it closes (0x40ACBC calls `FUN_0040A570`), so a choice made there is worn in that battle. The button works only in the menu's preparation mode, not in the camp during a battle. [high]

Bank keys: `0x44570000 + officer * 0x100 + slot * 0x10 + part` (0 body, 1 texture).

### 16.3 Preview

Between outfit 1 and 2 the game changes the texture as before. Any step to, from or between extra outfits uses the game's own path for a change of officer: `FUN_005003E0` sets the abort flag if a load runs, the thread ends, the banks are emptied and the load starts again. So pressing fast never leaves two loads side by side. The preview holds one extra outfit at a time, 2 of 41 bodies and 3 of 108 textures. In a battle each player adds one body and one texture; the author's log showed 33 of 41 and 81 of 108 with one extra. A full bank gives the stock look and a log line.

### 16.4 Diamonds

Up to two outfits: the stock drawing. As soon as an extra one is open, our row takes its place, with the slot numbers. Three or four are 32 units wide in a line (stock: 48). Five to eight are 30 wide in a zigzag, nine are 27 wide: both eight and nine take 135 units, nine are 41 high.

Room on the four screens, in units of the 1280 wide picture, from the numbers in the code:

| Screen | Right edge, top | What stands to the left |
|---|---|---|
| Officer select | 1184, panel + 8 | the name picture from 832; the longest name ends at about 1047, so 137 are free. Nine begin at 1049 [high] |
| Viewer | 1184, 254 | the same name picture from 832 (0x5E4243), so the same 137 [high] |
| Preparation | 1184, 230 | the level, which ends at 1016 (0x5EE236): 168 are free [high] |
| Summary | 1068, 308 | nothing in the officer's card, which begins at y 340 with the name at 356 (`FUN_00605F20`). The other three panels of that screen (0x6053A0, 0x605850, 0x605C30) lie at the same place, so they should not be shown at the same time [med] |

The screens keep two sprites for the diamonds and draw them in the middle of their panel. The first one gets a `Draw` of ours in its table of functions, which draws the whole row with the game's sprite code; the second is hidden. So nothing had to be added to the game's lists. The picture is painted with GDI+ when the first row is needed and turned into a texture by the game's own loader (`FUN_006259A0`, managed memory, so it survives a device reset). If that fails, the stock diamonds stay.

### 16.5 Unlock

**By slot number:** outfits 1-9 at level 1, 5, 10, 15, 20, 25, 30, 40, 50. The other way, the n-th outfit there is, would close an outfit again when a folder with a lower number is added. Option 2 opens all at level 25. A choice above the officer's level is kept and worn once the level is reached; until then the officer wears the stock outfit.

### 16.6 Save

- **`save.dat` never learns of an extra outfit.** The record, its copy in the flow object and the interim save hold 0 or 1. Button, load and drawing change no other byte of them (the test compares all of it before and after).
- **One value is new to the save, though legal:** with option 0 or 1 a record can hold outfit 2 below level 25, which the stock game would not have written itself. Without the mod it is accepted, and the button then goes back to outfit 1.
- **`save_outfits.dat`** lies next to the save: 84 bytes, one choice per officer, with a checksum. Written only when an extra choice changes, through a temporary file. Damaged or missing: stock outfits. A file from the version with eight outfits is valid as it is; that version ignores a 9. It belongs into a backup together with the other save files.
- **Added officers** use the bytes behind the 41 stock ones; the file always had 64 of them, and size and version stay the same. A choice of an officer who is off is kept. A DLL without this change (also the one of 2026-12-25 01:41) reads the first 41 and writes 0 for the others when it saves a choice: the added officers then wear a stock outfit again, and nothing else is lost.
- **Jiang Wei and Da Qiao, whose outfits 1 and 6 changed places on 2026-12-26** (`TurnChoices`): who had chosen outfit 6, the DW7 look, wears outfit 1 now, so the look stays. Who had chosen nothing gets the new default. Which of its two colours is shown is the record's own 0 or 1, as for everybody; it was 0 in all saves looked at, because these two had one colour before. Byte 63 of the choices, which is no officer's, has a bit for each of the two (0 Jiang Wei, 1 Da Qiao) once the choices are those of the new order; it is set only when the officer's new files are there (no folder `dw7`), and written with the next choice.
- The choice belongs to the officer, not to the save slot, the player or the interim save. An interim save resumed later therefore shows the officer's present choice. Two players with the same officer would share it.
- Files gone: the last stock outfit is worn and the choice is kept. Files back: worn again.

### 16.7 Zhang He

His skeleton lacks joint 81, and all joints behind it sit one lower. The converter's proposal is a body with that joint put in, so 128 base joints. **It is safe as far as the code can be read:**

- **Joints are named by id everywhere.** All places found that go from a joint number to a joint (about 40) use the table in the body that is loaded now, among them `FUN_00501020` (hits; fixed ids 0-0x2A only), `FUN_00578340` (effects), and the samplers of the moves, 0x667A47-0x66939A. An id without a joint is skipped. [high]
- **His moves:** his 152 own clips and the 155 of the stock sword set name ids 1-127, of those above 72: 76, 83, 89, 90, 93-98, 114, 118, 122, 127 and a few more. None names 81, and each finds the same joint in the new body. [high]
- **Weapons** hang on the address of the body's draw object and ids 31, 32, 41, 42 (`FUN_00507990`), below the gap. [high]
- **Pose memory** is taken by the size of the present body (`FUN_00501B20`), and the buffer in `FUN_00687160` holds 128 base joints. He is the only one with 127, so the game's general code already works with 128. [high]
- **No fixed place behind joint 80** was found in the code for units, effects and moves. [med: a search for offsets, not a proof]
- **Our code** never compares a body with the officer's own. `CheckOutfit` accepts 128 base joints for every officer. His stock body, with 127, stays refused.

What the body must keep: the rest poses and parents of **his** skeleton for ids 89-96, which differ from other officers and are driven by his moves.

### 16.8 Test and open points

`tests/extra_outfits_test.cpp` runs the game's own code for all 29 places, with Meng Huo's real hooks in place or not:

- every level test, button and diamond for levels 1-50, both outfits and three officers: with option 2 and no files, and with the feature switched off while running, the results equal those of the untouched game bit by bit;
- each byte of every place changed once: nothing is installed;
- cycling on all three screens with 2, 3, 5, 7, 8 and 9 outfits, with and without gaps: look, diamonds, record, file, and no other byte of save, flow object or units;
- all three unlock rules at levels 1-50;
- the choice file: every byte damaged once, too short, too long, not writable, files away and back, and a file of the version with eight outfits;
- interim resume, battles with one and two players, computer officers with the same names, full banks, refused, damaged and vanished files, 20 battles in a row;
- 800 changes in haste, with two more presses at any point of a running load;
- the diamonds' texture made on a real Direct3D 9 device and read back;
- one panel that shows officers with and without extra outfits in turn;
- all real pairs so far: the five looks for Zhao Yun and one DW8 look for each of 40 officers pass the file check and load.

The author's first test found a fault that this test had missed: the summary showed two diamonds. At 0x606246 the game writes a coordinate over the local that holds the officer, before the level test at 0x60626A, and the test had filled that local itself. **Lesson:** start a piece of game code where the value is made, not where it is used. The diamond code of all four screens now also runs from there, with only the drawing functions left out: 0x5A8E47, 0x5E4176, 0x5EDF3F, 0x605F2B. The other three screens rest on no such local (checked in the code [high]):

| Screen | Where the hook gets officer and record | Written over in between |
|---|---|---|
| Select, 0x5A8EAA | EAX and ECX, set at 0x5A8E8C-0x5A8EA4 directly before | no local is used |
| Viewer, 0x5E4326 | ESI = [esp+0xC], written at 0x5E4207 with the record; the officer follows from the address | no |
| Preparation, 0x5EE27B | ESI = [esp+0x28], written at 0x5EDF79 with the player's place in the flow object | no |

With Meng Huo switched on, the first two take the record from his table through code of `slot42`; there the test still starts at the level test.

Of fifteen faults put into the code on purpose, one at a time, the test notices fourteen, three of them only since it was extended. The fifteenth, not clearing what a player wore in the last battle, changes nothing: the banks are emptied between battles, so the lookup finds no such body.

**Not established:** everything that must be seen: the row's place and size on the four screens, above all the summary after a battle (`rows.txt` and `diamonds.bgra` in the test's work folder give the rows as drawn, for a picture); the wait at each step in the model view; the hand-over between the two real threads (the test runs on one). Whether the game lets two players take the same officer.

## 17. The file check for moving cloth and strings (added 2026-12-25)

`CheckOutfit` now also covers what [import_dw8_outfits.md](import_dw8_outfits.md) 18.4 asks for. Each rule was read in the game's code first; the numbers were compared with all 71 stock files that have the officers' form and with 97 converted bodies.

**Result:** the list there is right in every point. Reading the code gave some more rules (marked **new**). 40 stock bodies pass, Zhang He's stock body is refused as before, and all converted bodies pass unchanged.

### 17.1 `FM1G`: the game's memory block

`FUN_006699a0` works out the size of one block from these 32 numbers; then every chunk is copied into it without a check, from the front and from the back. The factor of each number in that formula is the size of the thing in the block. So the meaning of all 32 is known, and the check wants all of them exact [high]:

| Words | Count of |
|---|---|
| 0, 1, 2, 31 | skeleton layers, joints, skeletons, joint number table; each summed over both skeletons |
| 3, 4 | joint matrices, light lists |
| 5, 6, 7, 8 + 9 | materials (room for 8 pictures each), shader setting lists, settings, bytes of their names and values |
| 10, 11, 12 | vertex lists, layouts, vertex lists named by layouts |
| 13, 14, 15 | palettes, their entries, index lists |
| 16, 17 | mesh parts, draws in them |
| 18, 19, 20 | detail levels, their entries, mesh part numbers in those |
| 21, 22 | collision groups, shapes |
| 23, 24, 25 | strings, their collision groups, their points |
| 26, 27, 28, 29, 30 | cloths, their collision groups, points, fixed points, both chain lists |

With exact numbers at least 912 bytes stay free in every file looked at.

### 17.2 Rules and why

| Rule | Reason in the code |
|---|---|
| `FM1G` first, exactly two skeletons before the mesh, one of each other chunk | 0x663370 reads it first; the detail levels take the skeleton's address at once (`FUN_006645c0`) |
| **new:** at most 8 pictures per material, no extra shader settings, one draw per part, own lights, 0-3 for the weights | 0x664220 has room for 8; stock never uses the others, and the check would read such a part differently from the game |
| `LLOC` and `ONUN` close to the byte, each kind once | `FUN_00665c60`, `FUN_006649b0` |
| Shapes: type 0, 1 or 3, a joint that exists, sizes and axes not zero | other types are ignored; `FUN_006650a0` divides by the axes' length |
| **new:** a cloth has at most **40 points**, a cloth part at most **8 joints** in its palette | the shaders: `vCtrl[40]` and `mL2W[24]` rows in `ActionRCSTD*.g1s` and `ActionCSHADOW*.g1s` |
| Fixed points: 1 to all; weights 1-4; their places inside palette 8, whose joints exist as numbers | `FUN_00659cf0` |
| Links -1 or a valid point, no ring along or across | `FUN_00660720`, `FUN_006607f0`, `FUN_006608f0`, `FUN_00658c30` follow them until -1 |
| **new:** no free point with both neighbours at or before the first free point | `FUN_00658640` does not count that spring, `FUN_0065a4a0` makes it all the same: 16 bytes past its list |
| Lengths above 0, and the points of a link in different places | `FUN_006609f0` and `FUN_0065a2c0` divide by the distance of the places |
| Chain lists hold valid points and are not longer than the cloth | `FUN_006607f0` |
| Collision group numbers below the `LLOC` count | `FUN_00654440`, `FUN_00652ff0` |
| Strings: at least one point, each with length, width and thickness; joints and layers as in 18.3 there | `FUN_0065ff70`; a layer without a string is refused too, since nothing would pose its joints |
| Steps per second times their factor 1-1000; step size above 0 | the game divides by the first; after a reset it runs `for (t = 0; t < time; t += step)` (0x65B1D0, 0x657850), which never ends with a step of 0 |
| All settings are finite numbers | |
| Mesh entries: type 0-2; type 1 and 2 name a cloth or string that exists; shader `CSTD`/`SDCTH` for type 1, `STD`/`SHADOW` for the others | `FUN_00665650` takes the cloth by number; `FUN_006645c0` gives up on a shader it does not know |
| A cloth part has the 108-byte vertices of stock. A vertex with a byte set at 72-75 lies on the net and names 16 points of the cloth | the shaders tell the two kinds apart by these four bytes (`dp4 v5, v5`), not by the slopes; all 27,012 stock cloth vertices fit |
| **Any other cloth vertex is fixed to the body:** four joints, each 3 x a place in the part's palette; four weights, finite, not negative, 1 together, also when only the part's own number of them counts; fourth value of the place 1 | `ActionRCSTD` always uses all four and does not work out the last one; the shadow's shader uses as many as the part says. With weights of 0 the point lands at the map's origin. All 2,251 fixed stock vertices fit (sum off by less than 0.0000001) |
| Ordinary vertices (`STD`, `SHADOW`): the joints that count are 3 x a place in the palette; the weights before the last are finite, not negative and not above 1 together | these shaders work the last weight out as 1 minus the others, so the sum cannot be wrong; a joint outside the palette reads other numbers. All 246,314 stock vertices fit |

The mesh part's second word is the number of a **layout**, which then names the vertex list. The old check took it for the vertex list itself. In all files so far both are the same.

### 17.3 For whoever writes such a body

- The palettes used for drawing name joints by their **place** in the skeleton. Cloth, strings and shapes, and the cloth's palette 8, name them by **number**, through the table. This only differs for Zhang He. In a body of 128 base joints his numbers and places are the same, so the places above 80 in his palettes go up by one.
- A cloth with more than 40 points must be thinned out or split.

### 17.4 Test

`tests/extra_outfits_test.cpp`:

- 279 damaged copies of Liu Bei's stock body (3 cloths, 2 strings), at least one for each rule old and new, are refused with the right reason, among them each of the 32 numbers of `FM1G`;
- an argument `-<folder>` names real bodies whose fixed cloth vertices lack their weights: the first six moving bodies of the DW8 converter are all refused for that reason;
- Zhang He's stock body with joint 81 put in, both skeletons, palettes and counts adjusted, is accepted;
- 6,000 random changes to a body with cloth and one without, placed so that reading past the end of the file stops the test;
- all real pairs so far load: 45 as before, 40 evolved Strikeforce looks, Orochi's body, ten more looks of Zhao Yun and others without moving parts, and five looks for Zhao Yun with moving cloth and strings that the DW8 converter made in the meantime (state of 2026-12-25, not yet the final ones). They showed one rule that was too strict: the kind of a list in `ONUN` counts only in its lower half (0x664A1B).

Every refusal of the body check was then taken out, one at a time (96 places, before the rules for weights were added). The test notices all but two, and those two change nothing: "bad cloth" and "bad string" for a record that is cut off, where the end of its list is found wrong right after.

**Not established:** no body from outside with cloth or strings has been loaded in the game. The check says that the game can read and move it without leaving its memory or hanging, not that it looks right. The memory each cloth needs while it runs was read, not measured. [med]

## 18. Flicker on the capes and robes of the evolved looks (2026-12-25)

Seen by the author on Zhuge Liang, Cao Cao and Liu Bei, mostly on the select screen.

**Cause [high in the code and the files, not yet seen fixed in the game]:** Strikeforce's cloths have several layers on one net (outer side, lining, trimmings). The fourth value of a vertex's normal keeps them apart: place = net + value x (slope along x slope across), in `ActionRCSTD`. `sf_outfit.py` left that out. So two layers with the *same* facing lay at one depth, and tiny rounding differences decided for each pixel and frame which one won.

### 18.1 What the game does with back faces

| Pass | Faces not drawn | Where |
|---|---|---|
| Opaque parts (0x35) | back faces | 0x503090, 0x503300 set mode 2 |
| See-through parts (0x3D) of officers | **back faces too** | 0x503300 would switch to "draw both", but not if the byte +0x259 of the list is set; `FUN_00504a40` sets it for the officers' list (0xF8431) |
| See-through parts while a unit fades, and of units of type 3 | none | lists 0xF8690 and 0xF8B48 |
| Shadow map | front faces | `FUN_00506650` sets mode 3 |

- Two flags of a draw request can also turn this off (`FUN_00509710`). For units they are never set: the word is 0 or 1 (`FUN_00502bc0`). Nothing in the file, neither the first word of a mesh part nor the shader's name, changes it.
- Battle and menus set up their lists with the same function.
- So a face and its reversed twin at one place do **not** fight in the main picture. Stock bodies are full of such pairs, and they need them: that is how DW6 shows both sides of a cloth.

### 18.2 Measured

24 views of the rest pose, culled as above. Share of the visible body where the front layer and another, different layer with the same facing are less than 0.02 units apart:

| | Highest | Middle | Bodies above 0.2 % |
|---|---|---|---|
| 40 stock bodies | 0.18 % | 0.04 % | 0 |
| Evolved looks before | 8.7 % | 0.15 % | 16 |
| Evolved looks now | 0.18 % | 0.06 % | 0 |

Cao Cao 8.5 → 0.02 %, Zhuge Liang 4.2 → 0.08 %, Liu Bei 4.8 → 0.08 %. Highest before: Pang Tong 8.7, Cao Cao 8.5, Cao Pi 6.3, Yue Ying 5.7, Diao Chan 5.5 %.

Counting triangles that share three corners does not show the fault: Cao Cao's 312 cape faces are all proper pairs that way, and it was his cape that fought with itself.

### 18.3 The other suspects

- **Near and far model:** the same mesh in these files, so a switch changes nothing.
- **Order of see-through parts:** they write depth and leave out back faces like the others; Cao Cao's cape is not even see-through.
- **Shadow map:** the menus call no shadow pass (`FUN_005008e0`). In battle a twin without a distance lies in the map at the depth of its front. Stock has as much of that (46-69 % of the visible body in five stock bodies, 8-82 % in the 40 evolved ones), so it is no reason of its own. Not looked at in a battle. [med]
- **Our `msaa` and `draw_distance`:** a picture drawn offline from the files with a 24-bit depth buffer shows the noise without either; the select screen gets no MSAA anyway.

### 18.4 The fix in `tools/strikeforce/sf_outfit.py`

- `cloth_place` works out place and normal as the shader does. The distances are the ones Strikeforce's artists gave: up to 10.9 units for Cao Cao, 15.4 for Zhuge Liang, 12.1 for Liu Bei. Stock DW6 cloth has the same size (stock Cao Cao 10.1, highest 27.9). So sleeves and capes get their real fullness; nothing is pushed apart by hand and the fixed edges stay where they were.
- `lone_sides` adds a back only to faces that have no layer facing the other way behind them. The old way looked for twins with the same three corners and gave linings a needless back on top of the outer layer.
- No new openings in the 15 looks that had the fault: the share of the picture that shows the inside of a face stays at 0.00-0.10 % (0.60 % for Cao Cao, before and after; stock up to 0.20 %).
- It does not stand in the way of moving cloth, which uses the same value of the normal.

**The stiff cloth of `tools/dw8/dw8_outfit.py` has the same fault**, in `cloth_places`. Highest for the DW8 looks: Xu Huang 22 %, Xiao Qiao 17 %, Sima Yi and Cao Pi 14 %, Lu Xun 9 %. Its owner knows.

## 19. The mirages of Phantom ("true speed") (2026-12-25)

Seen by the author: with true speed active, the copies trailing behind an officer with Phantom wore his original outfit.

**Cause [high, reproduced with the game's code]:** a mirage is a unit of its own, not a second drawing of the officer. When the game makes its draw object, it asks for body and texture with the mirage's unit. Our lookup only knew the two player units, so it left the answer to the stock lookup, which gives the officer's stock body and the texture of the last stock choice.

### 19.1 How the game does it

| Step | Code | What |
|---|---|---|
| Start | `FUN_004F7040`, `FUN_004F7160` call `FUN_004D6BE0(owner, images, time)` | Skill 0x1C gives 4 images, 0x1B gives 2. One of five trails |
| Each tick | `FUN_004D6B90` -> `FUN_004D6830` -> `FUN_004D5DE0` | Copies the officer's unit (pose, model, texture, flags at `+0xE8`), his weapons and his horse into pools of their own. Type `+0x158` = 0x10. A trail holds images x 12 copies, then the oldest is used again |
| Drawing | `FUN_004D6C90` -> `FUN_004D69B0` -> `FUN_00506990` | Only the copies that are 12, 24, 36 and 48 ticks old. `FUN_004D6630` hands the draw object to the next copy, so each image has **one** draw object for its whole life |
| End | `FUN_004D6A10`: time over, officer dead or removed, battle over | |

The pools hang on the unit manager (`[0x75C4BC] + 0x34`): 100 units of 0x2D8 bytes at 0, 200 weapons at 0x11C60, 100 horses at 0x19C80, five trails of 0x3D8 bytes at 0x2D1E0 (copies at `+0xC8`, 0x10 each; `+0x3C8` in use, `+0x3C9` images, `+0x3D4` the officer's unit). `FUN_004D6FE0(pools, unit)` tells whose mirage a unit is; the game uses it when a mirage is hit.

These are the records that [draw_distance.md](draw_distance.md) and `draw_distance.cpp` call "soldier squads". They hold mirages only: `FUN_004D6BE0` is the one function that fills them, and only the two skill functions above call it. So the distance patched at 0x4D6D57 is the one up to which mirages are drawn.

### 19.2 The fix

`Private()` asks `FUN_004D6FE0` first and then applies its old rule to the **owner**: one of the two player units, with that player's outfit. So

- both players' mirages wear what each of them wears, also with the same officer in different outfits;
- mirages of computer officers, also of the same name, stay stock, as do outfits 1 and 2;
- added officers keep their own body: it follows from the model number, which the mirage copies;
- nothing more is loaded: a mirage uses the body and texture already in the banks.

No new place is patched. The start and the offsets of `FUN_004D6FE0` are among the bytes compared before the installation.

### 19.3 Other copies

Every draw object of a character comes from `FUN_005078C0`, called only by `FUN_00506990`, which has four callers: the players (0x4E9B7B), all other units (0x4EA039), the preview (0x50086E) and the mirages (0x4D69EB). Type 0x10 is written at one place, 0x4D5E1C. The other makers of units (`FUN_004FD8B0`, `FUN_004FE510`, `FUN_004FF530`) start from the unit table or make crews and horses; none of them copies a unit. Shadows are drawn from the same draw object. So there is no further kind of copy. [high for the call lists, med that no scene puts the player's officer on the field a second time through the unit table]

- **The auras of the evolved outfit** (`evolved_aura.cpp`) are not affected. `PlayerOutfit` still accepts only the player's own unit, so a mirage gets neither the lightning nor the energy flames. [high, tested] Mirages are not in the game's unit list either, so they probably have no effects at all. [med]
- **Cloth and cost** [read, not measured]: at most 4 more bodies per officer, each with its own cloth, through the same path as stock bodies with cloth, which have always done this. The largest numbers per body, matrices / cloths / cloth points: the 41 stock officers 23,024 bytes / 4 / 118; the extra bodies installed on 2026-12-25 21,904 / 3 / 89, so inside the stock range. The DW8 bodies with moving cloth that are still to come reach 25,152 / 9 / 215, about twice the cloth of the largest stock body; look at the frame time with Phantom when they are tried.
- **Two detail levels** are required by the file check, so section 4.2 holds for mirages too.

### 19.4 Test and open points

`tests/extra_outfits_test.cpp` lets the game's code start, move, draw and end the trails for 60 to 120 ticks, with stand-ins only for the drawing itself. Before the fix every mirage of an extra outfit asked for the stock pair; the rest already held. Covered: all seven slots with 2 and 4 images, long enough for copies to be used again; outfits 1 and 2; two players and two computer officers of the same names at once; the same officer twice, one of them below the level; Meng Huo; a unit without a trail and a trail that has ended; one draw object per image; no aura.

**Only the game can show:** the see-through look of an extra body, its cloth in motion, the frame time, and Phantom on a horse.
