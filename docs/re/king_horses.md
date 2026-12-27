# True king horses and the challenge system: study and plan

Goal: one new top horse for each famous owner (True Red Hare for Lu Bu, True Hex Mark for Liu Bei, True Shadow Runner for Cao Cao, and so on). It uses the existing model. Its speed is about 600, where the stock maximum is 500. It has level 5, the king title and abilities at once, and a gold card. The player gets it at the end of a hard personal stage. Each win gives another random combination.

Decisions of the author (2026-12-24): all True horses have Speed 600; Wind Spirit adds 10 % for the True Red Hare; Liu Bei at Cheng Du; Cao Cao at Guan Du; Zhang Liao at He Fei; no horse at Chang Ban; one more horse, plain white, for Sun Quan, Cao Pi and Zhao Yun. The K.O. number is 700, and 1,000 only for big battles such as Hu Lao Gate; new condition: two named officers beaten within a time (`mythic_weapons.md` 14 and 15).

**This is a static study.** It uses the Ghidra decompile, the assembly of `DW6_WIN.exe` and the scenario files. Nothing was run in the game. The only mod code is the speed test (section 9, "Test build"). Confidence is **[high]** (read in the assembly or checked over all the data), **[med]** (read in the decompile, or a search that can miss something) or **[low]** (a guess from context). "Proposal" marks a design choice.

## 1. Short answers

| Question | Answer |
|---|---|
| Can a horse have speed 600? | Yes. The game cuts the player's horse to 500 at battle start, in one place. After that, the actor accepts up to 1000. |
| Is 600 safe in motion? | Probably. 600 gives 30 units per tick, and 33 for the True Red Hare (36 with a skill). The stock game reaches 31 (Red Hare King plus the skill). Camera and animation at this speed must be tested. |
| Is 600 special for the Red Hare? | Yes, with Wind Spirit on top. The stock Red Hare King always runs as if it had 560. The True Red Hare runs as if it had 660 (600 + 10 %). |
| Who rides which horse in stock? | The data names it for each officer (7.1). Hex Mark is the Grey King: Liu Bei and Pang Tong ride it. |
| A plain white horse? | It exists already: the grown Grey. Sun Quan, Cao Pi and Zhao Yun ride it in stock. No recolour is necessary. |
| Do the stars of a stage matter on Chaos? | Yes. From 2 to 6 stars an enemy officer hits about 80 % harder and needs about 39 % more damage (7.5). |
| Can the bar stay inside its frame? | Yes. "500 = full" stays for all horses. The True horse gets a full gold bar with a brighter part inside. |
| More than 8 horses? | Not in the game's own list. A second stable of 8 in a file of the mod is possible; plan and risk in section 15. |
| Gold card? | Yes, drawn from code with parts of the card that horses do not use. No new art. |
| Storage? | In the stock record, as a legal king horse with a marker in unused bits. Without the mod it is a normal king with speed 500. |
| Challenge check? | One hook at the end of a won battle has all the data. The stock results screen can show and store the reward. |

## 2. The horse record

### 2.1 Layout [high]

The save has 8 records of 0x3C bytes at save + 0x2A08 (save base: `FUN_0060e550`). All fields are 32-bit. The names in the table are the labels on the card (`ui` archive station_e, texture 28).

| Offset | Field |
|---|---|
| +0x00 | Breed: 0 Dapple, 1 Ebon, 2 Auburn, 3 Grey, 4 Shadow Runner, 5 Red Hare. 6 or more = empty slot |
| +0x04, +0x08 | Second and first word of the name, 0-31 (tables 0x750168 and 0x7500E8). The pair is unique among owned horses and drops |
| +0x0C | Growth kind 0-3. It is also the column for the base stats. 3 is the best |
| +0x10 | Growth bits: 1 Speed, 2 Jump, 4 Destruction, 8 Attack |
| +0x14 | Title 0-0x23 (table 0x7501E8, "Trained Horse" to "Red Hare King") |
| +0x18 | Experience, maximum 5000 |
| +0x1C | Model: 0x3C young, 0x3D grown, 0x3E Shadow Runner King, 0x3F Grey King, 0x40 Red Hare King |
| +0x20 | Element of the charge: 0 fire, 1 ice, 2 thunder, 3 none |
| +0x24 | Ability bits 0-10. Bits 11-31 are always 0 |
| +0x28 | **Speed** |
| +0x2C | Slow-gait speed, about 160. It never grows and is not on the card |
| +0x30 | **Attack** (damage of the charge) |
| +0x34 | **Jump** |
| +0x38 | **Destruction**. In battle it is the horse's staying power: a soldier costs 1 point, an officer 10, and at 0 the rider falls (0x4DA0E0) |

Level = the first step with experience <= 999, 1999, 2999, 4999, 5000 (table 0x70E9B0).

Abilities (bit: label, effect):

| Bit | Label | Effect |
|---|---|---|
| 0 | Arrow Dance | Repels arrows while it runs |
| 1 | Find Saddle | One horse after each victory |
| 2 | Find Weapon | One weapon after each victory |
| 3 | Musou Spirit | Fills the Musou gauge |
| 4 | Renbu Gait | The Renbu gauge does not fall |
| 5 | Winged Hoof | Shock wave after a high jump (Dapple) |
| 6 | Jagged Hoof | More damage while it runs (Ebon) |
| 7 | Steel Hoof | Charges into crowds (Auburn) |
| 8 | Water Spirit | Swims against any current (Grey) |
| 9 | Stone Spirit | Withstands heavy damage (Shadow Runner) |
| 10 | Wind Spirit | Runs as fast as Red Hare |

Bits 8, 9 and 10 seem to be text only [med: no reader found]. The effect comes from the model: 0x3F in `FUN_004f80e0`, 0x3E in `FUN_0050d530`, 0x40 in `FUN_004f7f10`. Thus, random combinations must use bits 0-7 plus the bit of the breed.

### 2.2 How a horse is made [high]

1. **Number of drops** (`FUN_0042c270`): saddles collected by all players (player + 0xCC), +1 for each player with Find Saddle, maximum 4.
2. **One drop** (`FUN_0042bed0`): a free name pair, then the breed (28, 28, 28, 8, 5, 3 %; table 0x71E344), the growth bits (at least 2 on Master, 3 on Chaos) and the growth kind.
3. **Base stats** (`FUN_0060f260`): a table value for breed and kind, -5 to +4, cut at 500. Speed starts at 300-340 (Red Hare 340-380; table 0x70E908).
4. **Experience** (`FUN_0042c310`): maximum 2000 for each battle.
5. **Level-up** (`FUN_0060f3d0`): adds a random part to each stat (tables 0x7229C0, 0x7229D4) and cuts each at 500. The part is larger when the growth bit is set. Then `FUN_0060ec20` sets the title, the element and the abilities.

A horse with experience 5000 is not changed again. A finished True horse is therefore safe from the level-up code.

### 2.3 What makes a king [high]

`FUN_0060ec20` tests this at level 5: Speed >= 485, Attack >= 490, Destruction >= 485 and Jump >= 490. One stat must also be exactly 500: Jump for Dapple, Attack for Ebon, Destruction for Auburn, Speed for Red Hare. Grey and Shadow Runner have no such stat.

The phrases on the card tell the growth: the eyes the number of growth bits, the physique the growth kind (table 0x750278, kind x 4 + bits - 1). "His eyes consider the world and he has a heavenly physique" is kind 3 with all four bits, the only growth that reaches these numbers with some reliability; every True horse has it.

A king gets the king title (0xF, 0x13, 0x17, 0x1B, 0x1F or 0x23), one missing ability from bits 0-4, and the bit of its breed (5 + breed). Only Shadow Runner, Grey and Red Hare change to a king model. The card shows at most four abilities.

### 2.4 Eight horses owned [high]

The results screen has a horse step (`FUN_0060b400`). It shows the card of each new horse. If there is a free slot, the horse goes there (`FUN_0060ae00`). If all 8 slots are full, the player selects a horse to replace, or refuses the new one (`FUN_0060af20`). The step has an undo. `FUN_0042cb60` (one caller, 0x609E9A) then writes the list to the save.

### 2.5 The type table, and a correction to TODO.md [high]

The battle uses table 0x774EF0: 13 rows of 14 bytes (+0 model, +1 colour, +2 level, +3 element, +4 Speed, +6 slow gait, +8 Attack, +0xA Jump, +0xC Destruction).

- Rows 0-10 are the horses of the NPC officers. The code at 0x4235D0-0x4238EA fills them.
- Row 11 is the horse of player 1 and row 12 of player 2. **`FUN_00430ae0`** fills them at battle start.

**Correction:** the cuts at 0x42386B-0x4238C5 in TODO.md change only the NPC rows. They have no effect on the player's horse. `docs/TODO.md` was not changed by this study.

All cuts to 500 for the player's horse: 0x60F260 (drop), 0x60F3D0 (level-up), 0x430AE0 (battle start). Only the last one matters for this feature.

## 3. Speed in battle

### 3.1 The path [high]

1. `FUN_00430ae0` copies Speed to the row. The cut is at 0x430B87-0x430B95.
2. The horse actor (class CActHorse, vtable 0x71F7FC) reads the row at 0x4FF540-0x4FF8A0. +0x138 = Speed x 0.05, limited to 50. This is the same as a stat of 1000, so 600 passes.
3. The run speed comes from `FUN_004f7f10` (vtable + 0x58):
   - Model 0x40 (Red Hare King): **always 28.0** (constant 0x72500C). The stat is not used.
   - All others: +0x138.
   - +3 if the rider has skill 0x10. x 0.8 if rider + 0xF4 is above 0.
4. The dash uses run speed x 1.6667 (vtable + 0x64).
5. The move code uses the result at 0x4E08C0-0x4E0928, in units per tick at 60 ticks per second. `FUN_004e3b10` adds a factor for slopes.

### 3.2 The numbers

| Horse | Run | Dash | With skill 0x10: run / dash |
|---|---|---|---|
| Speed 500 | 25 | 41.7 | 28 / 46.7 |
| Stock Red Hare King (any stat) | 28 | 46.7 | 31 / 51.7 |
| **Speed 600** | **30** | **50.0** | **33 / 55.0** |
| **True Red Hare: 600 + 10 %** | **33** | **55.0** | **36 / 60.0** |

600 is 20 % faster than the other kings. The top value at 600 (55) is 6 % above the top value of the stock game (51.7). For the True Red Hare the top value (60) is 16 % above it, so this horse is the hardest test for camera and collision.

**Wind Spirit.** The author is right that this ability is a hidden speed bonus. In stock it is not a percentage: the king model has a fixed speed of 28, which is 12 % more than a horse with 500. For the True Red Hare it becomes stat speed x 1.10. The hook in `FUN_004f7f10`:

```
if model == 0x40:
    if (+0x138) > 26.0:  speed = (+0x138) * 1.10     // only a marked horse can be above 25
    else:                speed = 28.0                // stock Red Hare King and NPC horses
else:                    speed = (+0x138)            // stock code
```

All unmarked horses are cut to 500 before this point, so their +0x138 is at most 25. Thus the hook needs no look at the save. The stock code after it stays: +3 for the skill, then x 0.8 when it applies. The dash (x 1.6667) uses the result. The card shows 600; the 10 % is the text of the ability.

### 3.3 Side effects: not established

- **Animation.** Only the move code and a jump start (0x4DFD1C) were found as readers of the run speed. The animation rate then does not follow the speed, and the feet slide a little more [med].
- **Camera.** It was not studied for this speed.
- **Collision.** No separate speed limit was found [med].

Stage 1 of the plan tests these three points.

## 4. The horse card and the meter

### 4.1 How the card is drawn [high]

- One function, **`FUN_0056f140`**, draws every horse card (callers 0x568CAE, 0x5E8B8D, 0x5EF2B5, 0x604514). The rows in the horse list (`FUN_005e9320`) show only name and level.
- Bar length = value / 500.0. The constant is the double at 0x724818. **There is no limit**, so a value of 600 draws a bar outside the frame. This is the fault that the old save editor showed.
- About 90 other places read the same constant. **Do not change it.**
- `FUN_0056dcf0` makes one bar from three quads: frame, dark back, coloured part (110 pixels x ratio). The Speed bar is at card + 0x15D8.
- A quad is 0x34 bytes: +4 flags (bit 7 = hidden), +8 texture, +0x1C colour, +0x20 to +0x2C rectangle.

### 4.2 The meter [high for the places, proposal for the look]

The game loads Speed once for the number and for the bar: `mov edi,[ecx+0x28]` at **0x56F8ED**. ECX is the horse record at this point. EDI goes to the number text (0x56F8F0) and to the bar ratio (0x56FA37).

1. **At 0x56F8ED:** normal horse: EDI = the smaller of the stat and 500. True horse: EDI = 600. The number shows 600; the text has space for three digits.
2. **At 0x56FA87** (the call that draws the Speed bar): if the horse is a True horse, call `FUN_0056dcf0` with ratio 1.0. Then change the three quads:
   - Quad 2 (the back, now fully covered) becomes the full gold bar.
   - Quad 3 becomes a bright part from the left, inside the frame. Its length is (Speed - 500) / 100 of the bar width.

Thus 500 is a full blue bar for each existing horse, as now. A True horse has a gold bar, which is full, with a second layer on it. The other three stats stay at 500 or less and need no hook. As an extra, the same limit can go on the other three bars, so that edited saves also stay in the frame.

A pulsing colour needs a call for each frame. It is not established that the game calls the card function for each frame. Start with a constant colour.

### 4.3 The background [high for the places, proposal for the look]

The stock game has no selection of card backgrounds. `FUN_0056ce00` draws the same nine-part frame (station_e textures 28 and 7) for each horse. A colour on these quads cannot make the dark picture brighter, because it multiplies.

The same function has a **second set of nine quads at card + 0x1D4** (a "selected" glow). Horse cards always hide it. For a True horse, show it with gold colours, or use the quads as gold strips and a soft gold layer. This needs no art, so there is nothing from KOEI to ship. The draw mode of a quad without a texture is not proven [med].

The game uses the card memory again for the next horse. **Hide the gold quads again for each normal horse.**

### 4.4 The title [high]

The title text is read in one place, 0x56F6C7-0x56F6D6 (EDX = record). The text field has space for 0x20 characters. A hook here returns "True Red Hare" and so on.

## 5. Storage

### 5.1 Recommendation: the stock record with a marker

Write a record in which each field is in the range of the stock game: breed, king title, model of the king (white horse: 7.3), experience 5000, Speed **500**, other stats 490-500, and at most four abilities. The stat that the breed needs for a king (2.3) is exactly 500. The stock game does not test a finished king again. Only the mix of abilities can be one that the stock game does not make (7.7). Put a marker in the unused bits of +0x24:

| Bits | Content |
|---|---|
| 0-10 | Stock ability bits |
| 11-15 | 0 |
| 16-23 | Number of the True horse, 1-7 (table in 7.4) |
| 24-31 | Fixed value, for example 0x5A. Bit 31 stays 0, so that a signed test cannot see a negative number |

The mod sees the marker and uses 600 in battle and on the card. The value 600 itself is never in the save.

### 5.2 Why the marker is safe for the stock code

| Reader of +0x24 | Limit |
|---|---|
| `FUN_0056f140` (card, test at 0x570251) | loop ends at 0xB (0x5702C7) |
| `FUN_005721e0` (ability texts, test at 0x5721FB) | loop ends at 0xB (0x572210) |
| `FUN_0060df20` (battle abilities, test at 0x60E07D) | loop ends at 0xB (0x60E0E5) |
| `FUN_0060eb30` (level-up, 0x60EB61-0x60EBBA) | tests single bits 0-4 |
| `FUN_0060ec20` (level-up) | only `or` with one bit |

No reader goes past bit 10 [high for these five]. The search can miss a reader that uses a different address form [med]. Therefore the test without the mod is part of stage 1, not of the end. The game copies records as 15 whole words, so the marker stays through the results screen, a replacement and a save.

### 5.3 What happens

| Case | Result |
|---|---|
| Mod removed | A normal king horse with Speed 500. The marker stays in the save. If the mod comes back, the horse is a True horse again. |
| Save restored from a backup | Horse and marker are both in the save file, so they always agree. |
| Two players | Both use the same 8 horses. Each selects one (flow + 0x6A4 and + 0x6A8; 8 = none). Rows 11 and 12 are separate, so each player can ride a True horse. |
| Interim save | The row is not kept. `FUN_0040a570` makes it again from the save (0x40A589), before it tests for a resumed battle. Speed 600 should therefore return after a resume [high from code, not tested]. |

### 5.4 Not recommended: an own file

A separate file, as for the added officers, can get out of step with the save. It also has to follow each replacement and undo of a horse. The present hooks for side files exist only with the PS2 content active. An own file has no advantage here.

## 6. The challenge system (shared by horses and weapons)

### 6.1 What the game knows at the end of a stage [high]

| Fact | Where |
|---|---|
| Mode | flow + 0x694: 2 Musou, 3 Free, 4 Challenge (flow object 0x775018, `FUN_00404110`) |
| Officers of players 1 and 2 | flow + 0x69C and + 0x6A0 (0x29 = none; the added officer slot changes this limit) |
| Scenario | flow + 0x6B0. **The scenario number includes the side** |
| Difficulty | battle state + 0x18: 0-2, **3 Master, 4 Chaos** (battle state: `FUN_00528700`) |
| Elapsed time | battle state + 0x20, 60 ticks per second. The stock limit is 90 minutes (+ 0x24) |
| Result | battle state + 0x28: 5 running, 2 win, 3 loss |
| K.O. count | *(0x75C434) + player x 0xF8 + 0xB0. Number of players: + 0x1F0 |
| Three targets | *(0x75C430) + 0x6BE18, three words: 0 open, 1 met, 2 failed |

Checks over all 45 stock scenarios: the event that sets the result uses only 2 and 3, and each scenario can set all three targets. Many targets already have time limits of 5 to 30 minutes.

### 6.2 The hook point [high]

At the end of a battle, `FUN_0040cac0` calls the results code at **0x40CB74**: `E8 A7 FF 01 00` (`call FUN_0042cb20`, EAX = results = flow + 0x1D4). The code goes there **only after a win, and not in Challenge Mode**. Musou Mode and Free Mode use the same path. The mod has no hook there now.

`FUN_0042cb20` clears the results, fills the K.O.s and targets, makes the weapon and horse drops, and calculates experience and unlocks. Our hook calls the stock function first and then examines the results:

| Results field | Content |
|---|---|
| + player x 0x34 + 0x00 | K.O. count |
| + player x 0x34 + 0x0C | Targets met, as bits. **7 = all three** |
| + player x 0x34 + 0x1C | Elapsed ticks |
| + 0x68 + player x 0x70 | Weapon drops: 7 records of 0x10 (row, bonus, 3, effect bits). Row 0xAE = none |
| + 0x148 | Horse drops: 4 records of 0x3C. Breed 6 = none |

### 6.3 How a reward gets to the player [high]

**Put the reward in the drop list of the game.** The stock results screen then shows its card, lets the player keep or replace, has the undo, and saves it.

- **Condition for the horse step:** `FUN_0060aaa0` counts records from flow + 0x31C (= results + 0x148) until the first breed above 5. Nothing else is tested: no saddle count. A reward with zero saddles therefore shows.
- **Position:** the list must have no gap. Put the reward in position 0 and move the others down. If the list has 4 horses, the last one is lost.
- **Name:** the pair must be unique. `FUN_0042bed0` makes the pair and tests it against the 8 owned horses and the 4 drops, but it is one large function that also fills the rest. Copy the test in our code (32 x 32 pairs, 12 records).

The condition for the weapon step was not studied here. The weapon study (`mythic_weapons.md`) must confirm it.

### 6.4 Interface [proposal]

This is not yet compared with the design in `mythic_weapons.md`.

```cpp
struct StageResult {
  int scenario, mode, difficulty, players;
  int officer[2], kos[2];   // -1 = no player
  uint32_t targets;         // 7 = all met
  uint32_t ticks;           // 60 per second
};

struct Challenge {
  const char* id;           // "horse.red_hare"
  const char* title;        // for the menu page
  int officer;
  int scenarios[4];         // any of these; -1 = unused
  int min_difficulty;       // 3 Master, 4 Chaos
  int min_kos;              // 700; 1000 for big battles
  uint32_t max_ticks;       // 0 = no limit
  struct { int slot; uint32_t ticks; bool from_arrival; } officers[2];  // slot in the scenario, -1 = unused
  bool (*give)(uint8_t* results, int player, const StageResult&);
};

void RegisterChallenge(const Challenge&);
bool AddHorse(uint8_t* results, const HorseRecord&);
bool AddWeapon(uint8_t* results, int player, const WeaponRecord&);
```

All three targets are always necessary (value 7). Stages 51 and 59 also have three: `mythic_weapons.md` 6.5 is wrong here. 51: hold four bases; defeat two officers in 10 minutes; keep 30 % life. 59: defeat three officers; take 7 bases in 10 minutes; no unit withdraws. In both files the events set targets 0, 1 and 2. The hook makes one `StageResult`, tests each challenge and calls `give`. For these, no state of our own is necessary during the battle. The officer condition needs a read about once a second, to write down the time of each defeat (`mythic_weapons.md` 15.1).

### 6.5 What the player sees [proposal]

- **Before:** a page "Challenges" in the overlay menu: reward, officer, stage, conditions. The page shows only stages that this install has.
- **At battle start** (optional): `overlay::Toast` with the conditions, if officer, stage and difficulty agree.
- **After a win:** a toast with the result ("True Red Hare won", or "Missed: 912 of 1,000 K.O.s"), and then the stock results screen with the gold card.

### 6.6 Special cases

| Case | Behaviour |
|---|---|
| Interim save | K.O.s, targets, time and difficulty are all in the interim save. K.O.s: saved by `FUN_00430c40` as 16 bits, restored by `FUN_00430d90`. Targets: 0x528BE3 gives base + 0x6BA78 to `FUN_00432350`, which copies + 0x3A0 (= 0x6BE18); `FUN_004324b0` restores them (called at 0x42A531). A resumed stage can therefore count [high from code, not tested]. |
| Two players | The proposal: one player must be the owner and that player needs the K.O.s and the named officers. The horse goes to the shared list. |
| Loss, or battle left | The hook is not reached. No reward. |
| Musou Mode | Same path. It works if the officer plays this stage in the story. How Musou Mode sets flow + 0x6B4 was not examined; use battle state + 0x18. |
| Challenge Mode | Not reached. |

**Enough enemies?** `mythic_weapons.md` 14 has an estimate for each stage. Of the horse stages, only 2 is known to give 1,000. 8, 23 and 60 have many enemies, but this is an estimate. 27 has given 700; 18, 36 and 57 should give it. **22 and 35 are doubtful for 700.** The number must be a field for each challenge.

## 7. The True horses

### 7.1 Which officer rides which horse in stock [high]

`common/unittype.bin` has one record of 0x48 bytes for each character. The field at +0x40 is the row of the type table (2.5). `FUN_004fe0e0` reads it at 0x4FE40D and creates the horse of the officer from this row. This is the data of the game, not an opinion:

| Row | Model, colour | Horse | Playable officers |
|---|---|---|---|
| 10 | 0x40 | Red Hare King | Lu Bu, Guan Yu |
| 9 | 0x3F | Grey King | **Liu Bei, Pang Tong** |
| 8 | 0x3E | Shadow Runner King | Cao Cao |
| 7 | 0x3D, 3 | **grown Grey (white)** | **Sun Quan, Cao Pi, Zhao Yun**, Sun Shang Xiang, Sun Jian, Sun Ce, Diao Chan, Xu Huang, Ma Chao, Yuan Shao, Zhen Ji |
| 6 | 0x3D, 2 | grown Auburn | **Zhang Liao**, Zhou Yu, Lu Xun, Gan Ning, Xu Zhu, Cao Ren, Guan Ping, Xiao Qiao, Yue Ying |
| 5 | 0x3D, 1 | grown Ebon | **Zhang Fei**, Xiahou Dun, Dian Wei, Sima Yi, Zhuge Liang, Xiahou Yuan, Zhang He, Taishi Ci, Lu Meng, Huang Gai, Zhou Tai, Huang Zhong, Wei Yan, Dong Zhuo, Zhang Jiao |
| 4 | 0x3D, 0 | grown Dapple | **Ling Tong** |
| 0-3 | 0x3C | young horses | Soldiers only (row 2). No officer |

The field has no Meng Huo in stock. Minor officers use rows 4, 5, 6 and 7.

**"Hex Mark" is the Grey King.** Proven: only Liu Bei and Pang Tong have this model. Inferred, but strongly: the link to the name, because these two are the riders of Hex Mark in the story. The exe does not have the name.

### 7.2 Where Ebon, Dapple and Auburn come from

The first version of this document proposed Zhang Fei, Zhao Yun and Zhang Liao **as guesses**. There was no source in the game for them. The table above is the evidence that was missing:

- **Ebon, Dapple and Auburn are coat colours**, not horses from history: black, brown and red-brown. "King" is only the highest title of each breed. The stock game connects no person to these titles.
- **Ebon:** Zhang Fei rides this breed in the data, so the guess holds. It is not special: 14 other officers ride it too.
- **Auburn:** Zhang Liao rides it in the data. The guess holds, with the same limit.
- **Dapple:** Zhao Yun was wrong. **Ling Tong is the only playable officer on a Dapple.** This is the best fit of the three.

### 7.3 The white horse

**It exists.** Model 0x3D with colour 3 is a white horse with the standard red and gold saddle of all grown horses. It has no mask, no green harness and no cloth of the Grey King. The texture is `H61_Horse2_D.g1t` in the player's own files, and the card picture is cell 9 of texture 32. Colours of models 0x3C and 0x3D: 0 Dapple, 1 Ebon, 2 Auburn, 3 Grey, 4 Shadow Runner, 5 Red Hare (textures A to F). Models 0x3E, 0x3F and 0x40 have one look each.

A still plainer one exists too: model 0x3C with colour 3, with a leather saddle and a red cloth (cell 3). Recommendation: 0x3D, because Sun Quan, Cao Pi and Zhao Yun ride exactly this horse in stock.

| Point | Proposal |
|---|---|
| Record | Breed 3, **model 0x3D**, title 0x1B, experience 5000, Speed 500, other stats 490-500, marker number 7 |
| Picture, colour in battle | Come from breed and model by themselves (`FUN_0060f1c0`). No new art |
| Without the mod | A white horse with the title "Grey King". The stock game does not make this pair (its Grey King has model 0x3F), but it does not test it. Include it in the removal test |
| Name | **True Jade Lion**, True White Dragon, or simply True White King. The first two are from memory of popular stories [low]; a web search did not confirm a link to these three officers |
| Own ability | **Arrow Dance** (repels arrows while it runs), always present, plus three by chance. It is a real effect. Do not give it Water Spirit: that effect is tied to model 0x3F, so it would be only text |
| Owners | One challenge for each of the three. All give the same horse, with the same marker, and another random combination |

### 7.4 Horses, owners and stages

Stars are as the game shows them (table 0x716B60 + 1). All owners are on the player's side in the scenario files.

| No. | True horse | Breed, model | Owner | Stage | Stars | Reason |
|---|---|---|---|---|---|---|
| 1 | Red Hare | 5, 0x40 | Lu Bu | 2 Hu Lao Gate, Lu Bu | 6 | Decided |
| 2 | Hex Mark | 3, 0x3F | Liu Bei | 18 Cheng Du, Liu Bei | 3 | Decided. Pang Tong falls there |
| 3 | Shadow Runner | 4, 0x3E | Cao Cao | 8 Guan Du, Cao Cao | 2 | Decided. See 7.5 |
| 4 | Ebon | 1, 0x3D | Zhang Fei | 36 Han Zhong, Shu | 6 | Zhang Fei beat Zhang He in this campaign, and Zhang He is an enemy in the file |
| 5 | Dapple | 0, 0x3D | Ling Tong | 57 Ru Xu Kou, Wu (PS2) / 23 He Fei, Wu | 4 / 3 | Covered the retreat of Sun Quan at He Fei |
| 6 | Auburn | 2, 0x3D | Zhang Liao | 22 He Fei, Wei | 4 | Approved |
| 7 | White | 3, 0x3D | Zhao Yun | 27 Mt. Ding Jun, Shu | 4 | The campaign with the rescue of Huang Zhong at the Han River |
| 7 | White | | Sun Quan | 23 He Fei, Wu | 3 | The jump on horseback over the broken bridge at Xiaoyao Ford: a known story of Sun Quan and a horse (https://en.wikipedia.org/wiki/Battle_of_Xiaoyao_Ford) |
| 7 | White | | Cao Pi | 60 Xu Chang, Cao Pi (PS2) / 35 Han Zhong, Wei | 6 / 4 | As for the weapon |

The historical reasons for Zhang Fei and Zhao Yun are general knowledge, not checked against a source. Chang Ban (13, 14) is not used. Where two stages are given, either one counts; the second is for players without the PS2 disc.

Option: Guan Yu can be a second owner of the True Red Hare (31 Fan Castle, Shu, 5 stars). The data gives Guan Yu the same horse as Lu Bu.

### 7.5 What the stars of a stage change

The value is 0-5 (shown as 1-6 stars). Free Mode takes it from table 0x716B60. Musou Mode uses the chapter number instead (`FUN_00528770`). Battle state + 0x1C keeps it. Seven places read it through this path:

| Place | Effect | Confidence |
|---|---|---|
| `FUN_0052d390` | **Life, attack and defence of all units that are not players** | high |
| `FUN_0042bb50` | Weapon drops: bonus, element, number of attributes | high |
| `FUN_0042b7b0` | Score: x 1.0 to x 1.5 | high |
| `FUN_005293d0` | Chance of a different soldier type: + 3 % for each step (Chaos: + 20 %) | med |
| `FUN_00428b10` | One more squad with permission for special actions: chance 20 % for each step | low |
| `FUN_004daa80` | Damage of one kind of object | med |
| `FUN_004ed9e0` | A counter in a clash of two officers | low |

- **Morale:** none of these places changes it.
- **Enemy level:** there is no level like the player's. `FUN_0052d390` writes one more value (+0x24): 0, 100, 400, 600 or 800 from the unit, + 50 for each star step, and -100, 0, 100, 200, 200 for the five difficulties, limited to 0-1,000. Players get 0. Its use was not found [low]; it can be a rank for the behaviour of the enemy.
- **Horse drops:** they do not read the stars.

**On Master and Chaos the stats are** (s = 0-5; L = level of the player's officer counted from 0, so level 50 is 49; the game uses at least 19, and the higher level of two players):

- life = base x (1 + 12 L / 300) + 24 s
- defence = base x (1 + 12 L / 300) + 24 s
- attack = (base x (1 + 12 L / 300) + 48 s) x (weapon + 2 s + 20) / 100

All are cut at 1,000. So on these two difficulties **the enemy grows with the player's level**. On Easy to Hard the level has no effect, and the stars multiply: at 6 stars life x 3, attack x 2.4, defence x 1.6.

Officers who are enraged by the scenario (actor + 0xFC = 1-3) are different: `FUN_004e1b50` and `FUN_004e1c30` take their attack and defence from the players' stats, times 1.05-2.0 and 1.8-4.0 (tables 0x74D878, 0x74D8E0). The stars have no effect on these two values then.

Master and Chaos have the same stats here. Chaos also has x 3 on damage taken by the player and x 0.4 on damage dealt (`FUN_004db1e0`).

Example: Chaos, player at level 50, a typical officer (base 270, weapon 60). Damage goes with attack² / defence².

| Stars shown | Attack | Defence | Life | Damage to the player | Damage that the player needs |
|---|---|---|---|---|---|
| 2 (Guan Du) | 695 | 823 | 823 | 1.00 | 1.00 |
| 3 (Cheng Du) | 752 | 847 | 847 | 1.17 | 1.09 |
| 4 (He Fei, Wei) | 811 | 871 | 871 | 1.36 | 1.19 |
| 6 (Han Zhong, Shu) | 935 | 919 | 919 | 1.81 | 1.39 |
| *6 on Hard, for comparison* | *726* | *518* | *891* | - | - |

Yuan Shao at Guan Du has 675 / 811 / 805. Lu Bu as an enemy on a 6-star stage has 1,000 / 1,000 / 1,000.

**Answer for Guan Du:** the author's feeling is correct, the stars still matter on Chaos. But 2 stars on Chaos is not easy: the attack is about that of 6 stars on Hard, the defence is 1.6 times as high, and the Chaos factors come on top. Weapon drops are also weaker there (bonus 14-20, against 22-36 at 6 stars).

**Proposal:** keep Guan Du. If it is too easy in the test, the mod can set battle state + 0x1C to 5 for this challenge only (right officer, stage, and Master or Chaos), directly after `FUN_00528770`. Then Guan Du has the enemies of a 6-star stage, and nothing changes for other play. The weapon drops of that battle get better too. Decide this after the test.

### 7.6 One stage table for horses and weapons

This table replaces the different proposals in `mythic_weapons.md` 6.2 and 6.3. Officers without a horse keep the stage of that document; they are listed only if the two studies differed.

| Officer | Horse | Horse stage | Weapon stage | Same stage? |
|---|---|---|---|---|
| Lu Bu | Red Hare | 2 | 2 | **yes** |
| Liu Bei | Hex Mark | 18 | **18** (was 36) | **yes**, if the author agrees |
| Cao Cao | Shadow Runner | 8 | 8 | **yes** |
| Zhang Liao | Auburn | 22 | 22 | **yes** |
| Ling Tong | Dapple | 57 / 23 | 57 / 23 | **yes** |
| Cao Pi | White | 60 / 35 | 60 / 35 | **yes** |
| Zhang Fei | Ebon | 36 | **36** (was 14) | **yes**, if the author agrees |
| Zhao Yun | White | 27 | **27** (was 14) | **yes**, if the author agrees. 14 has few enemies |
| Sun Quan | White | 23 | 16 | no (23 is possible for both) |
| Ma Chao | - | - | 54 / **27** | 36 is wrong: Ma Chao is not in that file. In 27 and 34 Ma Chao is on the player's side |
| Taishi Ci | - | - | 51 / **23** | 6 is wrong: Taishi Ci is an enemy there. No stock file has this officer on the player's side; 23 has no double |
| Zhang He | - | - | 58 / 26 | - |
| Yue Ying | - | - | 56 / 44 | - |

On a "yes" stage one Chaos win can meet both conditions. The hook can give both, because horses and weapons have separate lists in the results. Whether it should is the open question of the plan.

Pang Tong also has the weapon stage 18. This is no conflict: the officer decides which reward comes.

### 7.7 The random combination [proposal]

- Abilities: the bit of the breed (White: bit 0), plus three different bits from 0-7. This gives 56 combinations for Red Hare, Hex Mark and Shadow Runner, and 35 for the others. **The stock game never gives a horse bit 5, 6 or 7 of another breed.** The battle code reads the bits without a test of the breed, so they should work, but this must be tested. The safe choice is bits 0-4 only: 10 combinations (White: 4).
- Element: fire, ice or thunder by chance.
- Speed: 500 in the record. The stat that the breed needs: 500. The others: 490-500 by chance.
- Name: a free pair by chance.
- Chance: do not use the random number of the game (0x75AB80). `FUN_0042cb20` sets it from flow + 0x6B8, so a resumed stage could give the same horse each time [med]. Use a number from the clock.

## 8. Hooks

| Address | Stock bytes | Purpose | Stage |
|---|---|---|---|
| 0x430B87 | `8B 47 28 3D F4 01 00 00 72 05 B8 F4 01 00 00` | Speed for the player's row. EDI = record, EDX = row; result in AX. Keep EDX and EDI | 1 |
| 0x4F7F14 | `80 7E 0A 40 75 0A F3 0F 10 05 0C 50 72 00` | Model 0x40: +0x138 x 1.10 if +0x138 is above 26, else 28.0 (3.2). NPC horses do not change | 1 |
| 0x56F8ED | `8B 79 28 57 8D 54 24 68` | Speed for number and bar. ECX = record | 2 |
| 0x56FA87 | `E8 64 E2 FF FF` | The Speed bar | 2 |
| 0x56F6C7 | `8B 42 14 83 F8 24 7C 07` | Title. EDX = record | 2 |
| `FUN_0056f140` | (after the call, at its four callers) | Show or hide the gold quads | 3 |
| 0x40CB74 | `E8 A7 FF 01 00` | Challenge check. EAX = results | 4 |

A search of `src/` found no present hook at these places. Two changes of the mod are near: the hook at 0x609E9A (K-CLEAR), which runs later and writes the save, and the operand at 0x42CB96 in `FUN_0042cb60`, which slot42 patches.

The place at 0x56F8ED needs care. The 8 bytes contain a `push edi` and an `lea` that is relative to ESP. Use a jump to our code, not a call, and do these instructions again there with the same stack depth.

## 9. Plan

Each stage is one thing that the author can test in the game.

| Stage | Content | Size | Test |
|---|---|---|---|
| **1** | Debug switch that puts the marker on one owned Red Hare King. If the save has none, it writes a complete record in a free slot. Speed in battle only, 600 + 10 % for this horse (the first two hooks). No reward and no new card yet | small | Ride it next to a stock king: speed, feet, camera, walls, water, jump. Then save, **remove the mod**, open the card, ride the horse, save, put the mod back |
| **2** | Meter, number 600 and title | small | Look at a True horse and a stock 500 horse in turn. The stock bar must not change |
| **3** | Gold card | medium | Gold on True horses only, on all four screens with cards |
| **4** | Challenge hook with log and toast, no reward | small | Win and lose a stage; play one with an interim save; compare the K.O.s, targets and time with the results screen |
| **5** | The Red Hare as a real reward, with a random combination | medium | Win stage 2 as Lu Bu, with a free slot and with 8 horses. Win again: another combination |
| **6** | All seven horses, stages with and without PS2 content, the "Challenges" page | medium | One win for each horse, and one for each owner of the white horse. The author sets the K.O. numbers. Check if Guan Du needs more stars |
| **7** | Two players and Musou Mode | small | Two players with one True horse each |

Do stage 1 on a test save. First make a backup of all three files together: `save.dat`, `save_ps2.dat` and `save_guests.dat`. The marker goes into the save here for the first time.

The weapon rewards can start after stage 4.

### Built: stages 1, 2, 3 and 4, and the reward itself (2026-12-25)

Code: `src/game/king_horses.cpp` (record, speed, card), `src/game/challenges.cpp` (end of a won battle). Offline test: `tests/king_horses_test.cpp`. **Not run in the game yet.** Differences from the plan above:

- **Nine horses.** The seven True horses and, by wish of the author, the **Demonic Red Hare** (number 8): speed 600, attack 650, destruction 650, jump 600 (since 2026-12-25; 490-500 before), a red wall behind him. He has the model with the burning mane and tail from Warriors Orochi 3 (section 13); without it he looks like the Red Hare King. Number 9 is **Matsukaze** (section 14): 600 in all four, a violet wall, his own model.
- **Battle:** `FUN_00430ae0` is wrapped as a whole (one caller, 0x431514; a resume passes it too). After it, the row of a marked horse gets the real numbers. The battle cuts the attack once more at 0x4FF7EF; that limit is 650 now, and no other horse can reach it, because all rows are cut at 500 before. Destruction has no second cut (650 x 0.05 = 32).
- **Stats (author, 2026-12-26; replaces every other number in this document):** won on Master 550 in all four stats with silver bars, won on Chaos 600 with gold bars. The Demonic Red Hare is always that of Chaos, with attack and destruction 650. Wind Spirit gives both Red Hares 10 % speed on top (605, 660). Matsukaze follows the same two steps without Wind Spirit. Bit 22 of the abilities, beside the number, marks the horse of Chaos; a horse without it, also one from before, is that of Master. Who has the one of Master can win that of Chaos as well; both stay in the stable. A stock Red Hare King runs as 560, so a bit faster than another horse with 550.
- **Card:** `FUN_0056f140` is wrapped as a whole, so the hooks at 0x56F6C7, 0x56F8ED and 0x56FA87 are not needed. The function gets a copy of the record with the real numbers. Afterwards the coloured part of all four bars is cut at the bar's width, also for edited saves. A value above 500 has a full gold bar. The frame and the paper stay as in the stock game (an all-gold card was tried and turned down).
- **Picture:** the wall behind the horse is part of the stock pictures. `tools/ui/horse_cards.py` makes a sheet with a golden (red, violet) wall from the player's own copy and puts it behind all others of station_e, as texture 45. The card's picture quad (+0xC80) points to it. Without the sheet the card shows the stock picture.
- **Name:** "True Red Hare King", with the title "Red Hare King". The name is a pair of numbers for two lists of 32 words, and all five readers (0x568400, 0x56EA70, 0x56F140, 0x5E9320, 0x5F0310) print nothing for 32 and above. They now use a longer first list with the words of these horses. The game shrinks a long name to 204 units. Without the mod the name in the save reads only "King". The Demonic Red Hare has no second word: each reader gives both words to `sprintf` ("%s %s", 0x1F bytes behind its comparison), and that call goes to our own function, which leaves King away for him (`Kind::king`). His record still has King in it, as before, so a horse that is already in a save has the new name too. Tested with the five readers themselves.
- **Six abilities:** the horse's own and five of bits 0-7. The card has four places; the other two use the empty last letters of the title text, which the game writes again for each card. They stand in two columns below "Skills". The help window has five rows (stock horses used four), so it explains the first five.
- **Speed getter:** as in 3.2. Only model 0x40 with an own speed above 26 changes. Matsukaze has the same model number but no wind bonus: he runs exactly 600 (30 units per tick, dash 50), not 660.
- **Marker:** it counts only if breed and model fit its number.
- **Reward:** `AddHorse` puts the record in front of the drop list. `[Tests] test_true_horse` = 1-9 gives that horse after the next won battle, not while the player owns one with this number. This is the only part that gets into the save, through the game's own results screen.
- **Log:** each won battle writes one line: scenario, mode, difficulty, officer, K.O.s, targets, time. It is the input for the challenges.

The challenges are not built: the author has not decided their conditions.

Speeds in the offline test of the first test build (its hook was the same getter; "on" = a True horse):

| Run / dash, units per tick | Off | On |
|---|---|---|
| Ordinary horse, speed 300 | 15 / 25 | 30 / 50 |
| King horse, speed 500 | 25 / 41.7 | 30 / 50 |
| Red Hare King | 28 / 46.7 | 33 / 55 |
| Red Hare King, rider with the horse skill | 31 / 51.7 | 36 / 60 |

Other code and the speed (read in the assembly, not measured):

- Only the move update `FUN_004dfc20` (run, dash, jump start) uses the getter. There is no upper limit between the getter and the new position; only the slope function (vtable + 0x104) changes the value.
- The camera does not call the getter. How it follows a horse at this speed is **not established**.
- The rate of the animation does not come from the speed. The feet can slide more.
- The wall test `FUN_004e0e80` checks the line from the old position to the new one, so a longer step does not jump over a wall.
- The test that knocks soldiers over (`FUN_004da0e0`) uses only the current position. A longer step can miss a soldier more frequently.
- The blend for high refresh rates treats a step of 200 units as a jump. 60 is safe.

## 10. Risks

1. **An unknown reader of +0x24** in the stock game. This is the largest risk, because the marker goes into the saves of players and is difficult to change later. Stage 1 tests it before anything is released.
2. **700 K.O.s** can be impossible on 22 and 35. The figures are estimates; only play can show it. A named officer can also be beaten by an ally first.
3. **Camera and animation** at 600, and more so at 660 for the True Red Hare (3.3).
4. **Card memory used again:** gold on a normal horse if the hook does not hide it.
5. **The draw mode** of a gold quad without a texture (4.3). If it fails, use a light part of the stock texture.

## 11. Not established

- The effects marked low or med in 7.5, and the use of the value at +0x24.
- Camera, animation and collision above the stock speed.
- Whether abilities 8-10 have an effect on a different breed.
- Whether the game calls the card function for each frame.
- The condition for the weapon step on the results screen.
- Whether 22 and 35 give 700 K.O.s, and how often allies beat the named officers.

## 12. Questions for the author

1. **Name of the white horse:** decided on 2026-12-26: True Frost King.
2. **Ling Tong for the Dapple:** correct, or no owner for this horse? Ling Tong is the only playable officer who rides one in stock.
3. **Liu Bei's weapon** also at Cheng Du (18), so that horse and weapon have one stage? The weapon study had Han Zhong (36).
4. **Two players.** Must the owner get the K.O.s, or do both players count together?

A time limit is not recommended: the targets of many stages already have one. Master and Chaos can give the same horse.

## Appendix: numbers and addresses

Read in the assembly or the data tables, unless marked.

### A.1 Base stats (before -5 to +4), growth kind 0 to 3

| Stat | Table | Usual | Exception |
|---|---|---|---|
| Speed | 0x70E908 (16-bit) | 300, 320, 340, 340 | Red Hare 340, 360, 380, 380 |
| Slow gait | 0x70E938 (8-bit) | 160 | none |
| Attack | 0x70E950 (8-bit) | 160, 180, 200, 200 | Ebon 200, 220, 240, 240 |
| Jump | 0x70E968 (16-bit) | 250, 280, 310, 310 | Dapple 310, 330, 360, 360 |
| Destruction | 0x70E998 (8-bit) | 100, 120, 140, 140 | Auburn 140, 160, 180, 180 |

### A.2 Drops, experience and level-up

| Item | Value |
|---|---|
| Number of growth bits, weights | 1 to 4 bits: 48, 32, 16, 4 % (0x71E34C). +1 by chance. Minimum 2 on Master, 3 on Chaos; maximum 4 |
| Chance of growth kind 3 | level x level / 15625 x 100 %, + 5 % for each player with the skill flag. If not, kind 0-2 by chance [med] |
| Experience for a battle | the smaller of 1000 and 20 x (player + 0xB4), + 200 to 1000 from the score (steps above 3000, 5000, 7000, 9000). Maximum 2000 |
| Growth for each level | Speed 40, Jump 50, Destruction 95, Attack 80, x a factor. Factor 0.4-1.0 with the growth bit, 0.1-0.7 without (tables 0x7229C0, 0x7229D4) [med] |
| Level 3 | Element fire 40, ice 30, thunder 20, none 10 %. Ability bit 0, 1, 2 with 30 % each, none 10 % |
| Level 4 | Element, if there is none. Ability bit 3 or 4 with 45 % each, none 10 % |
| Level 5 | The king test (2.3). If it fails: title 0xC + 4 x breed + element |
| Chance that a charge uses the element | 20, 40, 60 % at level 3, 4, 5 (`FUN_004f8aa0`) |

### A.3 The horse actor (CActHorse, vtable 0x71F7FC)

| Offset | Content |
|---|---|
| +0x0A | Model |
| +0x138 | Speed x 0.05, 0-50. Getter: vtable + 0x58, `FUN_004f7f10` |
| +0x13C | Slow gait x 0.05. Getter: vtable + 0x5C |
| +0x140 | Jump x 0.036, 0-50. Getter: vtable + 0x60 (21 with ability id 0x48) |
| +0x2F8 | Rider |
| +0x300, +0x302 | Destruction x 0.05, maximum and present |
| +0x304 | Attack, limited to 500 |
| +0x306, +0x307 | Level, and row of the type table |

The dash getter is vtable + 0x64 (`FUN_004e1d00`). Action flags: 0x400 slow, 0x800 run, 0x1000 dash. The ability ids in battle are 0x43 + bit.

### A.4 Flow and battle state

| Place | Content |
|---|---|
| flow + 0x1C4, + 0x1C8, + 0x1CC | Musou Mode: story row, difficulty, chapter |
| flow + 0x40C + player x 0x13C | Horse after experience, 5 records (one for each level) |
| battle state + 0x00 | Flags: 1 two players, 0x1000 Musou, 0x2000 Free, 0x4000 Challenge, 0x40000 resumed |
| battle state + 0x10, + 0x14, + 0x1C, + 0x2C | Map, scenario, stars or chapter, interim saves left |

Event actions: 170 sets the result (`FUN_0053ddb0`), 190 a target met (`FUN_0053de00`), 530 a target failed (0x540A33).

`FUN_0042cb20` calls, in this sequence: 0x42C8E0 (clear), 0x42B760 (K.O. totals), 0x42B7B0 (results), 0x42BDD0 (weapon drops), 0x42C270 (horse drops), 0x42C310 (horse experience), 0x42C540 (unlocks).

Interim save: `FUN_0060e2b0` and `FUN_00528a90` write the block at save + 0x2CC0. `FUN_00528770` with 1 restores the battle state. `FUN_0042a230` restores the rest.

### A.5 The card

| Place | Content |
|---|---|
| 0x56FA87, 0x56FC94, 0x56FEA1, 0x5700AE | Bars for Speed, Jump, Destruction, Attack |
| 0x753F88, 0x753F8C, 0x753F90 | Bar colours: frame, back, and the list for the coloured part (horses use number 4) |
| 0x713578 | Horse pictures: station_e texture 32, 5 x 3 cells. 0-5 young, 6-11 grown, 12-14 the kings with models 0x3E, 0x3F, 0x40 |
| 0x5703F5, 0x57242C | Description, ability texts |

## 13. The Demonic Red Hare's own model (2026-12-25)

**Source:** Warriors Orochi 3 Ultimate, LINKFILE_000 entry **8115** (model) and **8706** (textures: pages 0 and 2 colour, 1 and 3 normal maps). The other horses there: 8112 and 8114 (common, textures 8699-8705), 8116 with 8707 (black with a white mane, the size of Red Hare), 8117 with 8708 (elephant).

**Both games use the same horse skeleton.** Joints 0-39 have the same numbers and rest places as in DW6's `H64_Horse5`, and the reins have the same points (their numbers differ). So no move has to change. `tools/wo3u/demonic_horse.py`:

- keeps skeleton, reins and collision shapes of the player's own `H64_Horse5`. Its five tassels have no counterpart; their strings stay, each with one empty triangle;
- uses the first of the two stock skeletons for both detail levels. The second has other rest places for the reins, and our two levels are one mesh;
- fixes the end of the tail, a cloth of 12 triangles in the source, to the last tail joint;
- lights the fire (mane, tail, hooves) at 1.6, with the material values that the stock ballista uses at 2.0;
- 5,084 triangles; the stock Red Hare King has about 2,700.

**In the game** (`extra_outfits.cpp`, `king_horses.h`): he keeps model number 0x40, because the speed and the size of the horse hang on it. His row of the type table gets colour 0x44. The game takes the colour along up to the unit (+0x0D), but leaves it out of the texture number of this model (`FUN_004EF840`). The body lookup of a new draw object, which the extra outfits already use, gives a unit with model 0x40 and colour 0x44 the files of `mods\horses\demonic`. They are loaded behind the players' bodies when a player rides him. Every other Red Hare King stays as he is. With `extra_outfits=0`, or without the files, he looks like the Red Hare King; the log says so in the second case.

**Card:** `tools/ui/horse_cards.py` draws him from this model (`horse_portrait.py`) in front of the red wall. Run it after `demonic_horse.py`.

**Tested outside the game:** `extra_outfits_test` (the game's own loader and lookup: he alone gets the new look, for one and two players, on foot, with damaged and missing files; all five stock horses pass the file check) and `king_horses_test`. **Not run in the game:** the fire's brightness, the reins, and the rider's seat on the taller saddle.

## 14. Matsukaze, number 9 (2026-12-25)

**Is it him? Yes [high].** Source: Warriors Orochi 3 Ultimate, LINKFILE_000 entry **8116** (model) and **8707** (textures).

- The English item texts of that game know only four mounts, each with a saddle that starts the battle on it: Matsukaze, Red Hare, a bear and an elephant.
- On the horse skeleton only two entries have a large model of their own: 8115, the burning Red Hare, and 8116. The other horses (8112-8114) are smaller and share their textures; 8117 is the elephant.
- 8116 is black with a silver mane and tail and wears Japanese gear: a red harness with golden bells, a tiger skin on the saddle, a violet cloth and a straw rope with paper streamers.

Not proven: the table that joins the name and the entry is in the program's code, which is encrypted. It was not touched.

**Values:** speed, attack, jump and destruction 600. Name "Matsukaze", title "Pine Wind King" (the meaning of his name; our choice). His own ability is Steel Hoof, not Wind Spirit, because Wind Spirit adds 10 % to the speed. The other five are chosen by chance, as for all these horses, but never Wind Spirit.

**Model:** the same tool as in section 13 (`tools/wo3u/demonic_horse.py make [demonic|matsukaze]`; without a name it makes both). Same skeleton, joints 0-39 in the same places. 6,673 triangles (Demonic Red Hare 5,084). In the source the reins, tassels, rope and streamers are cloth or strings. Here the reins use the stock game's strings; the tassels, the rope and the streamers are stiff and go with the head or the chest.

**In the game:** model number 0x40 like the Demonic Red Hare, with colour 0x45. His files are in `mods\horses\matsukaze`. Each look is loaded only when a player rides that horse. Without the files he looks like the Red Hare King; without the mod he is a normal Red Hare King with the name "King".

**Card:** a violet wall. Violet is in his saddle cloth and in the sheen of his coat, the silver mane stands out against it, and it is far from gold, red and the stock teal. Cell 9 of texture 45; all other cells and textures stay the same, byte for byte.

**Tested outside the game:** record, names in all five readers, card, speed on foot and with the horse skill, the other eight horses and the stock horses unchanged (`king_horses_test`); loading of both looks, alone and with two players, with missing and damaged files (`extra_outfits_test`). The files of the Demonic Red Hare come out the same as before, byte for byte.

**Not run in the game:** the stiff rope and tassels in a gallop, the brightness of the dark coat, the reins, the rider's seat on the saddle.

## 15. More than eight horses: study and plan (2026-12-25, not built)

**Answer.** A longer list inside the game: no. It is large and risky. A second stable of eight next to the first one, in a file of its own: yes, that is possible, but it changes how the game saves and adds a button to two stock screens. It is not built, because the parts that can lose horses can only be proven in the running game. The plan is below.

### 15.1 Why the list cannot simply grow [high]

The list is 8 records of 0x3C bytes at save + 0x2A08, and a text lies directly behind it (save + 0x2BE8). Read in the decompiled code:

| Where | Functions | What they do with the list |
|---|---|---|
| New save, load | 0x60E330, 0x60E470, 0x60E5D0, 0x60E890 | make, empty and find the 8 records |
| Stable in the camp | 0x5E8DC0, 0x5E9040, 0x5E9320, 0x5EA3B0 | cursor 0-7, card, names |
| Officer panel | 0x5EDF20 | the chosen horse |
| Choice before the battle | 0x5EF0E0, 0x5F0310, 0x5F0690, 0x5F0710, 0x5F07B0, 0x5F08B0 | rows, cursor 0-7, 8 = no horse, both players |
| Battle start | 0x430AE0, 0x60DF20 | stats and abilities of the chosen horse |
| After the battle | 0x42BED0, 0x42C310 | names that are still free, experience for the chosen number |
| Results screen | 0x609700, 0x60AE00, 0x60AF20, 0x60B400, 0x42CB60 | copies all 8 into its own object, puts new ones in, writes all 8 back |
| Also read it | 0x5F9A80, 0x5FB610, 0x604610 | not studied further |

- All that were studied stop at 7, and 8 means "no horse". The chosen numbers stand in the flow (+0x6A4, +0x6A8) and, for Musou Mode, at +0x1D0.
- The results screen has other data directly behind its copy (+0x168 to +0x348).
- An interim save keeps the chosen numbers too [med; the place, about save + 0x3364, is not checked]. A list that changes between save and resume would give the player another horse.
- A longer record area would change `save.dat`, and the stock game could not read it any more.

About 25 places would have to change together. One that is forgotten writes over other data of the save.

### 15.2 The safe way: a second stable, eight and eight

The game keeps its list of 8 and never learns of more. The mod keeps 8 further records in memory. A button on the horse screens exchanges the two sides.

**Rules that keep the horses safe**

1. Every horse has a home: stable 1 or 2, and a place 0-7. A place shows one of its two horses. Horses only change sides within their place, so none can be doubled or lost by an exchange.
2. `save.dat` always gets stable 1. The save hook (`LiveToSave`) works on the game's copy just before it is written, and puts the first eight back into it. Without the mod the player has exactly the first eight.
3. Stable 2 goes to `save_horses.dat`, next to `save_guests.dat` and in the same way: tied to `save.dat` by a check sum, written to a temporary file and then renamed. It is written only when there is a second stable.
4. File missing, damaged or of another `save.dat`: the first eight stay as they are and stable 2 is empty. A file that does not fit is kept under another name, never written over.
5. No exchange for a place that a player has chosen, while the results screen is open, or while an interim save exists.

**What the player sees:** left or right on the horse list turns the page, with "Stable 1 / Stable 2" above it. A new horse goes to a free place of either stable. The question "which one do you replace?" comes only when all 16 places are full, and then for the shown eight.

### 15.3 Work and risk

| Step | Work | Risk |
|---|---|---|
| 1. Records, exchange, file; offline test with the real save code, 10,000 random orders of win, exchange, save, load, damage | medium | low, all of it can be tested offline |
| 2. Save hook puts stable 1 back into the copy | small | **high**: a fault writes a wrong list into `save.dat` |
| 3. Page button and label on two screens | medium | medium: the button bits for left and right are not checked, and the screens may use them already |
| 4. New horses into a free place of the hidden side | small | medium: before the results screen makes its copy |
| 5. `OwnsTrueHorse` and the test for free names look at both stables | small | low |
| 6. Two players, Musou Mode, interim save, resume | small | medium: only the game can show it |

- **Needs the PS2 content.** The save hooks exist only with it. For other players they would have to be installed on their own, or the option stays off.
- A `save.dat` restored from a backup needs its `save_horses.dat` too, so the backup becomes five files.
- It must be tried in the game with a copy of the save: first steps 1 and 2 with a log only, then the button.

**Default:** off until the author has tested it, then on.

### 15.4 Until then

Nine special horses do not fit into eight places. With a full stable the results screen asks which horse to replace, and a refused horse can be won again. The new horse stands in front of the others, so the player sees it first.
