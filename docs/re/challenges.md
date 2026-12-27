# Challenges: personal stages for the mythic weapons and the True king horses

An officer who wins the right battle under the right conditions gets the mythic weapon or a True king horse. The setting is `[Content] challenges` (0 off, 1 on; default 0, live).

**The weapon lines and the line for Matsukaze were approved by the author on 2026-12-26** (state `approved`). Of the other horse lines the author has decided who gets which horse in stages 2, 8, 18 and 22; their numbers and the rest are proposals. No line has been played.

**The rule for every weapon (author):** Master or harder, 700 K.O.s, and the named officers defeated by the player's own last hit. No time limit, no targets, no life. Exceptions: Lu Bu 1,200, Orochi X and Tadakatsu 1,000, Cao Pi 500 in stage 35. **The difficulty decides how strong the weapon is:** Master attack 120 with seven attributes, Chaos attack 150 with eight. Same weapon, name and look; the attributes are by chance. The horses follow the same rule: 550 in every stat on Master, 600 on Chaos.

## 1. The table

To change a rule: edit the line, run `python -I tools/challenge_table.py` (with `--data <main checkout>` in a worktree), build the DLL. The tool looks every name up in the game's scenario files and stops with the line number if something does not fit. `--officers 27` lists who fights in stage 27.

| Column | Meaning |
|---|---|
| Reward | `weapon`, or `horse: ` and Red Hare, Hex Mark, Shadow Runner, Ebon, Dapple, Auburn, Frost, Demonic Red Hare, Matsukaze |
| Stage | Scenario number, the side is part of it, and the name that the menu shows. 51-63 are the PS2 stages |
| Difficulty | This one or a harder one |
| K.O.s | By the player with this officer. `-`: any |
| Minutes | The battle must be won in this time. `-`: any |
| Targets | `all`: all three targets of the stage. `-`: not asked |
| Life % | Life must never fall below this. `-`: any |
| Defeat yourself | Up to six officers, by the player's own last hit. `in 10`: within 10 minutes from the start of the battle. `again`: only the defeat after the script has brought the officer back counts (section 2.1) |
| State, Why | For the reader, not read by the tool |

Two lines with the same officer and reward are two ways to the same thing: a PS2 stage and one for players without the PS2 stages.

| Officer | Reward | Stage | Difficulty | K.O.s | Minutes | Targets | Life % | Defeat yourself | State | Why |
|---|---|---|---|---|---|---|---|---|---|---|
| Lu Bu | horse: Red Hare | 2 Hu Lao Gate, Lu Bu | Master | 700 | 25 | all | 30 | - | proposal | Decided by the author: owner and stage |
| Liu Bei | horse: Hex Mark | 18 Cheng Du, Liu Bei | Master | 500 | 25 | all | 30 | - | proposal | Decided by the author: owner and stage |
| Cao Cao | horse: Shadow Runner | 8 Guan Du, Cao Cao | Master | 500 | 25 | all | 30 | - | proposal | Decided by the author: owner and stage |
| Zhang Liao | horse: Auburn | 22 He Fei, Wei | Master | 500 | 20 | all | 30 | - | proposal | Decided by the author: owner and stage. The stage has its own target of 20 minutes |
| Zhang Fei | horse: Ebon | 36 Han Zhong, Shu | Master | 500 | 25 | all | 30 | - | proposal | Rides this breed in the game's data |
| Ling Tong | horse: Dapple | 57 Ru Xu Kou, Wu | Master | 500 | 25 | all | 30 | - | proposal | The only officer on this breed in the game's data |
| Ling Tong | horse: Dapple | 23 He Fei, Wu | Master | 500 | 25 | all | 30 | - | proposal | For players without the PS2 stages |
| Zhao Yun | horse: Frost | 27 Mt. Ding Jun, Shu | Master | 500 | 25 | all | 30 | - | proposal | Three owners, one horse |
| Sun Quan | horse: Frost | 23 He Fei, Wu | Master | 500 | 25 | all | 30 | - | proposal | Jumped the broken bridge at He Fei on horseback |
| Cao Pi | horse: Frost | 60 Xu Chang, Cao Pi | Master | 500 | 25 | all | 30 | - | proposal | |
| Cao Pi | horse: Frost | 35 Han Zhong, Wei | Master | 500 | 25 | all | 30 | - | proposal | For players without the PS2 stages |
| Keiji | horse: Matsukaze | 4 Xia Pi, Sun Jian | Master | 500 | 25 | all | 30 | Lu Bu | approved | The author's choice: owner, stage and opponent |
| Xiahou Dun | weapon | 3 Xia Pi, Cao Cao | Master | 700 | - | - | - | Gao Shun, Cao Xing | approved | Cao Xing shot the eye |
| Dian Wei | weapon | 38 Shi Ting, Wei | Master | 700 | - | - | - | Gan Ning, Ling Tong | approved | The author's choice. Both arrive after 3 to 4 minutes, while Sun Quan stands |
| Sima Yi | weapon | 43 Wu Zhang Plains, Wei | Master | 700 | - | - | - | Zhuge Liang | approved | The long stand against Zhuge Liang |
| Zhang Liao | weapon | 22 He Fei, Wei | Master | 700 | - | - | - | Chen Wu, Ling Tong | approved | Chen Wu fell there, Ling Tong covered the retreat. Best result so far 696 K.O.s |
| Cao Cao | weapon | 8 Guan Du, Cao Cao | Master | 700 | - | - | - | Chunyu Qiong, Han Meng | approved | The supplies at Wu Chao |
| Zhou Yu | weapon | 16 Chi Bi, Allied | Master | 700 | - | - | - | Cao Cao | approved | The victory of Chi Bi |
| Lu Xun | weapon | 33 Yi Ling, Wu | Master | 700 | - | - | - | Liu Bei | approved | Burned the camps of Liu Bei |
| Sun Shang Xiang | weapon | 42 He Fei Castle, Wu | Master | 700 | - | - | - | Zhang Liao | approved |  |
| Gan Ning | weapon | 57 Ru Xu Kou, Wu | Master | 700 | - | - | - | Cao Cao | approved | The night raid on Cao Cao's camp |
| Gan Ning | weapon | 23 He Fei, Wu | Master | 700 | - | - | - | Zhang Liao | approved | For players without the PS2 stages |
| Sun Jian | weapon | 1 Hu Lao Gate, Allied | Master | 700 | - | - | - | Xu Rong, Li Jue | approved | Xu Rong had beaten Sun Jian; Li Jue brought the offer Sun Jian refused |
| Zhao Yun | weapon | 27 Mt. Ding Jun, Shu | Master | 700 | - | - | - | Zhang He, Xu Huang | approved | Broke through both to save Huang Zhong at the Han River |
| Guan Yu | weapon | 31 Fan Castle, Shu | Master | 700 | - | - | - | Cao Ren | approved | Flooded the castle Cao Ren held |
| Zhang Fei | weapon | 36 Han Zhong, Shu | Master | 700 | - | - | - | Cao Hong, Zhang He | approved | Opponents in this campaign. Zhang He arrives by place |
| Zhuge Liang | weapon | 44 Wu Zhang Plains, Shu | Master | 700 | - | - | - | Sima Yi | approved | The last campaign |
| Liu Bei | weapon | 18 Cheng Du, Liu Bei | Master | 700 | - | - | - | Zhang Ren, Ma Chao | approved | Zhang Ren stopped Liu Bei at Luo. Ma Chao arrives after 11 minutes at the latest: do not win before |
| Diao Chan | weapon | 5 Xia Pi, Lu Bu | Master | 700 | - | - | - | Guan Yu, Zhang Fei | approved | Stands by Lu Bu |
| Lu Bu | weapon | 2 Hu Lao Gate, Lu Bu | Master | 1,200 | - | - | - | Cao Cao, Liu Bei again, Sun Quan again, Dong Zhuo again, Yuan Shao again, Zhang Jiao again | approved | The hardest one, by the author's wish: all of them at once, enraged. Section 2.1 |
| Xu Zhu | weapon | 26 Mt. Ding Jun, Wei | Master | 700 | - | - | - | Ma Chao | approved | The duel with Ma Chao |
| Xiahou Yuan | weapon | 26 Mt. Ding Jun, Wei | Master | 700 | - | - | - | Huang Zhong | approved | Changes what happened there |
| Xu Huang | weapon | 29 Fan Castle, Wei | Master | 700 | - | - | - | Guan Yu | approved | Broke the siege of Guan Yu |
| Zhang He | weapon | 58 Jie Ting, Wei | Master | 700 | - | - | - | Ma Su | approved | Beat Ma Su there |
| Zhang He | weapon | 26 Mt. Ding Jun, Wei | Master | 700 | - | - | - | Ma Chao | approved | For players without the PS2 stages |
| Cao Ren | weapon | 29 Fan Castle, Wei | Master | 700 | - | - | - | Guan Yu | approved | Held the castle |
| Cao Pi | weapon | 60 Xu Chang, Cao Pi | Master | 700 | - | - | - | Sima Yi | approved | Leads both armies |
| Cao Pi | weapon | 35 Han Zhong, Wei | Master | 500 | - | - | - | Liu Bei | approved | For players without the PS2 stages. 500 because of the few enemies |
| Taishi Ci | weapon | 51 Jiang Dong | Master | 700 | - | - | - | Sun Ce | approved | The duel |
| Taishi Ci | weapon | 23 He Fei, Wu | Master | 700 | - | - | - | Zhang Liao | approved | For players without the PS2 stages |
| Lu Meng | weapon | 19 Jing Province, Wu | Master | 700 | - | - | - | Guan Yu, Guan Ping | approved | Took the province from Guan Yu |
| Huang Gai | weapon | 24 He Fei, Sun Jian | Master | 700 | - | - | - | Zhang Liao | approved |  |
| Zhou Tai | weapon | 23 He Fei, Wu | Master | 700 | - | - | - | Xu Huang | approved | The nearest stage to the rescue of Sun Quan |
| Ling Tong | weapon | 57 Ru Xu Kou, Wu | Master | 700 | - | - | - | Zhang Liao | approved | Covered the retreat from Zhang Liao. Cao Cao's defeat ends the battle: Zhang Liao first |
| Ling Tong | weapon | 23 He Fei, Wu | Master | 700 | - | - | - | Zhang Liao | approved | For players without the PS2 stages |
| Sun Ce | weapon | 6 Conquest of Wu | Master | 700 | - | - | - | Taishi Ci, Yan Baihu | approved | The own conquest |
| Sun Quan | weapon | 23 He Fei, Wu | Master | 700 | - | - | - | Zhang Liao | approved | The enemy of He Fei |
| Ma Chao | weapon | 54 Tong Gate, Allied | Master | 700 | - | - | - | Xu Zhu, Cao Hong | approved | The duel with Xu Zhu |
| Ma Chao | weapon | 27 Mt. Ding Jun, Shu | Master | 700 | - | - | - | Xu Zhu | approved | For players without the PS2 stages |
| Huang Zhong | weapon | 27 Mt. Ding Jun, Shu | Master | 700 | - | - | - | Xiahou Yuan, Han Hao | approved | Killed Xiahou Yuan |
| Wei Yan | weapon | 44 Wu Zhang Plains, Shu | Master | 700 | - | - | - | Guo Huai | approved | The last campaign before Wei Yan's death |
| Guan Ping | weapon | 31 Fan Castle, Shu | Master | 700 | - | - | - | Xu Huang | approved | Fought Xu Huang there |
| Pang Tong | weapon | 18 Cheng Du, Liu Bei | Master | 700 | - | - | - | Zhang Ren | approved | Died at Luo Castle, which Zhang Ren held |
| Dong Zhuo | weapon | 0 Yellow Turbans | Master | 700 | - | - | - | Zhang Jiao, Zhang Liang | approved | Fought the Yellow Turbans too. The only early stage without a second Dong Zhuo |
| Yuan Shao | weapon | 52 Guan Du, Yuan Shao | Master | 700 | - | - | - | Cao Cao | approved | Own side at Guan Du |
| Yuan Shao | weapon | 1 Hu Lao Gate, Allied | Master | 700 | - | - | - | Dong Zhuo | approved | For players without the PS2 stages. Led the alliance |
| Zhang Jiao | weapon | 5 Xia Pi, Lu Bu | Master | 700 | - | - | - | Liu Bei, Guan Yu, Zhang Fei | approved | The three brothers put the Yellow Turbans down. No stage has Zhang Jiao on the player's side |
| Zhen Ji | weapon | 52 Guan Du, Yuan Shao | Master | 700 | - | - | - | Cao Pi | approved |  |
| Zhen Ji | weapon | 41 He Fei Castle, Wei | Master | 700 | - | - | - | Sun Shang Xiang | approved | For players without the PS2 stages |
| Xiao Qiao | weapon | 4 Xia Pi, Sun Jian | Master | 700 | - | - | - | Diao Chan | approved |  |
| Yue Ying | weapon | 56 Jing Province, Shu | Master | 700 | - | - | - | Lu Meng | approved |  |
| Yue Ying | weapon | 44 Wu Zhang Plains, Shu | Master | 700 | - | - | - | Sima Yi | approved | For players without the PS2 stages |
| Orochi | weapon | 9 Guan Du, Lu Bu | Master | 700 | - | - | - | Cao Cao, Yuan Shao | approved | Two enemy armies that also fight each other |
| Jiang Wei | weapon | 44 Wu Zhang Plains, Shu | Master | 700 | - | - | - | Deng Ai, Zhong Hui | approved | Sima Shi and Sima Zhao have no place of their own in this stage |
| Da Qiao | weapon | 6 Conquest of Wu | Master | 700 | - | - | - | Liu Xun | approved | Arrives with Yuan Shu, after about 7 minutes |
| Orochi X | weapon | 17 Chi Bi, Lu Bu | Master | 1,000 | - | - | - | Cao Cao, Sun Quan | approved | Two enemy armies that also fight each other |
| Da Ji | weapon | 21 Jing Province, Lu Bu | Master | 700 | - | - | - | Zhuge Liang, Liu Bei | approved |  |
| Kiyomori | weapon | 15 Chi Bi, Wei | Master | 700 | - | - | - | Zhou Yu, Huang Gai | approved | Huang Gai comes only with the fire attack: section 2.2 |
| Sun Wukong | weapon | 34 Yi Ling, Shu | Master | 700 | - | - | - | Lu Xun | approved |  |
| Tadakatsu | weapon | 28 Mt. Ding Jun, Lu Bu | Master | 1,000 | - | - | - | - | approved | No opponent |
| Keiji | weapon | 4 Xia Pi, Sun Jian | Master | 700 | - | - | - | Lu Bu | approved |  |
| Meng Huo | weapon | 43 Wu Zhang Plains, Wei | Master | 700 | - | - | - | Zhuge Liang | approved |  |

The idea behind it: the **horse** is won by speed (a time limit, few losses), the **weapon** by a feat (many K.O.s, a personal enemy, no time limit). How many K.O.s a stage can give: `mythic_weapons.md` 14.2. Doubtful there: 22 He Fei, Wei (Zhang Liao; best result so far 696). The reasons are from history or the novel, from general knowledge.

## 2. How it works

`src/game/challenges.cpp`. The table becomes `src/game/challenge_table.inc`.

| Condition | Where it is read | How sure |
|---|---|---|
| Stage, mode, officers, difficulty, K.O.s, targets, time | `king_horses.md` 6.1, 6.2 | high; the log line `battle won:` shows them |
| Officer defeated by the player | Bit *place* of the 64-bit mask at player + 0. Condition 60 of the event scripts reads the same bit | high from code |
| When | The mod looks once a frame and writes down the battle time of a new bit | - |
| Life | Condition 90 (`FUN_0053bed0`): player + 0x98 = own place; first squad of that officer; squad + 0x38, 0-1000. Stock targets like "keep 30 % life" use it with 36 = the players (30 % in stages 30, 32, 51; 70 % in 15) | high from code |

- **Reward:** through `AddHorse` and `AddWeapon` into the drop list of the battle. The results screen shows it, asks for a place when all are taken, and the game saves it.
- **Never twice:** whoever has the horse, or a mythic weapon at least as strong as this difficulty gives, in the save or already in this battle's list, gets no second one. With the weapon of Master the one of Chaos can still be won: it is added, the other one stays. With the one of Chaos there is nothing more to win. The attack tells them apart, so the older weapons of the test setting (attack 150, seven attributes) count as the one of Chaos. The save itself is the only record: a player who gives the weapon away can win it again with other attributes.
- **An officer without a mythic weapon** (the files of an added officer are missing): the rule is left out, with a line in the log.
- **Lost battle, battle left, Challenge Mode:** the code is not reached (`king_horses.md` 6.2).
- **Two players:** each player is judged alone, with the own K.O.s, life and defeated officers. Stage, difficulty, targets and time are the same for both. A horse goes to the common stable, a weapon to its officer.
- **Interim save:** K.O.s, targets, time and defeated officers are in it. The time of a defeat and the lowest life are not: officers already defeated count as defeated at the moment of the resume (too late, never too early), and life counts from the resume.
- **An ally was faster:** the challenge is lost for now, and the player is told at once. If the script brings the officer back, it is open again, with a message, and the player's hit counts then.

### 2.1 Officers who come back [high from code; the offline test runs these functions]

| Way | What happens to the unit | Does the player's hit count? |
|---|---|---|
| By the script: actions 200 and 210, `FUN_00526260` -> `FUN_00524250` -> `FUN_00424c90` | Made new: all flags at +0x5C are 0, killer (+0xC8) 0x50, then flag 0x2000. Same officer | Yes. The bit of the mask is set (0x53B5BE needs flag 0x10 clear), whoever was first |
| By chance: `FUN_00530cf0` -> `FUN_00525d00`, only units with 1 in dword 7 of their record and a living sub-officer | Flag 0x10, and **another leader** | No. It is somebody else, and the game does not set the bit |

Of all officers in the table, only the five in stage 2 come back by the script.

**Lu Bu's line.** Places: 7 Cao Cao, 8 Liu Bei, 9 Sun Quan, 10 Dong Zhuo, 11 Yuan Shao, 12 Zhang Jiao.

1. When two of the five leaders have fallen, Cao Cao comes about a minute later (events 44, 45).
2. All five have fallen: all five come back (event 52). The player or Lu Bu enters the area beside Cao Cao's camp before that: only those who have fallen by then come back (event 54). Each has an event of the return: 56, 58, 60, 62, 64.
3. Event 23 ends the first phase. Whoever still stands then stays on the field but has **no second defeat**. The same if Cao Cao falls before the return.
4. All six become enraged (events 66-74). The battle is won when no enemy is left (event 76).

So the way to win it: let all five fall once, by anybody, keep away from Cao Cao's camp, then defeat all six by the own hand. The mod says this at the start. The strict reading of "the second time" is built: a leader who was never beaten before does not count.

How it is read: the event has run (bit n at `[0x75C4F0]` + 0x1984), the officer has been seen on the field since, is defeated now, and +0xC8 is the player's own place (player + 0x98). For the player that place is exact: the player's unit has no sub-officers in any scenario. The interim save keeps all four. Lost: an ally makes the second defeat, or five seconds after event 23 a leader is not back.

These leaders cannot be lost in another way: no action 250 (change of side), and the withdrawal (410) comes only after the defeat.

### 2.2 The named officers in the scripts

Checked for every line: the officer is an enemy exactly once, does not change sides, and does not leave the field before a defeat. What can still go wrong:

| Line | Risk |
|---|---|
| All lines | An ally can be faster |
| 38 Dian Wei | Gan Ning comes at 3:00, Ling Tong at 4:00 or earlier, both only while Sun Quan stands. Sun Quan's defeat wins the battle: last |
| 57 Gan Ning, Ling Tong | Cao Cao and Zhang Liao come at 15:00 or by other events. Cao Cao's defeat wins the battle, so for Ling Tong Zhang Liao must fall first. **Gan Ning:** event 29 ("set sail", when three fortresses are taken and Gan Ning stands at the empty docks) withdraws Gan Ning's own unit; for a player this is probably the defeat [med]. Keep away from the docks |
| 23, 24 Zhang Liao | Comes when a place is reached. In 23 do not take bases 0 and 5 before |
| 6 Da Qiao | Liu Xun comes with Yuan Shu, one minute after 6:30 or after enough defeats. The battle is won when nobody of both enemy armies is on the field: leave somebody of the first army until then |
| 15 Kiyomori | Huang Gai comes only with the fire attack (events 88, 89). If Pang Tong falls before going over to the other side (event 68), Huang Gai never comes. Sun Quan's defeat wins the battle, Cao Cao's withdrawal loses it |
| 9 Orochi, 17 Orochi X | Two enemy armies fight each other, so one can defeat the other's leader |
| 35, 36, 54 | A trap of the script (action 350) kills whoever stands in an area, without a killer. Named officers in it are lost: 35 Cao Pi, 36 and 54 Zhang Fei and Ma Chao |
| 18, 36, 51, 52, 54 | Late: Ma Chao and Zhang Ren; Zhang He; Sun Ce; Cao Cao (52 is also won with base 9); Cao Hong. Do not win before |
| 44 Jiang Wei | Deng Ai (24) and Zhong Hui (23) are there from the start. **Sima Shi and Sima Zhao are there too, but only as sub-officers in Sima Yi's unit**, without a place of their own, so they cannot be named |

## 3. What the player sees

The message in the corner that the mod has already (`overlay::Toast`), and lines `challenges:` in `dw6overhaul.log`:

- Start of the battle, if officer, stage and difficulty fit and the reward is not owned: its name, how strong it is, and the conditions. On Master also that Chaos gives the stronger one; to somebody who has the weapon of Master already, only that.
- At once, when it can no longer be won, with the reason, and when it can be won again.
- Any time, in the overhaul menu (F10): the page Challenges with every battle, its conditions and what is won already (`docs/overhaul_menu.md`). To read only.
- After the win: won, or the first condition that was missed. On a lower difficulty only in the log.

**The game's own messages: found, not built.** "Target met" is `FUN_0053de00`: it fills a message object (colour and kind in front, text at + 0x14 by `FUN_005732f0`, object in ESI) and gives it to the battle display `[0x75C590]` with `FUN_00569cd0`. These functions take their arguments in registers and need the display object, and no part of the mod calls them yet. That needs a test in the game.

## 4. Tests

`tests/king_horses_test.cpp` runs the results code of the game's exe with rules of its own: each condition met and missed by one, both players, owned already, a full drop list, the time of a defeat, a resumed battle, the lowest life, and the messages; every line of the table; both ways to come back; Lu Bu's line in eleven variants, alone and with the whole table; both strengths of the weapon. Defeats go through the game's `FUN_00525bf0`, returns by the script through `FUN_00424c90`. `tests/mythic_weapons_test.cpp` gives every officer, the added ones too, real mythic weapons through a rule. Nothing has been seen in the game.

## 5. Open

- All numbers in play. The best first test is Zhao Yun in 27 (all officers are there from the start).
- Can the named officers be reached in time, and how often do allies defeat them first?
- "Within 3 minutes of the arrival" (`mythic_weapons.md` 15.3) is not possible yet; the time always counts from the start of the battle.
- The Master reward (all stats 1,000) is not part of this.
