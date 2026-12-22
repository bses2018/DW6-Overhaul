# Unlock progression: PS2 rules and the port

Static analysis, 2026-12-20. Sources: PS2 `SLUS_217.74` (objdump of the ELF; vaddr = file offset + 0xFF800 in the data segment), `OVL_00.BIN` / `OVL_01.BIN` (byte searches), PC `DW6_WIN.exe` (objdump), the user's `save.dat` / `save_ps2.dat` (read only), and `DW6 PC\dw6overhaul.log`. Nothing was run in game for this note.

## 1. PS2 rules

The PS2 unlock code is the PC code with the Musou row count raised from 17 to 23. Apart from that there is one data change: the six new characters are starters, so their unlock conditions are blanked. **[high]**

| Step | PS2 (ELF vaddr) | PC equivalent | Same? |
|---|---|---|---|
| New save | 0x291210: copies the 15 × i32 list 0x377BE0 (PC chars 0, 1, 2, 22, 20 / 5, 6, 7, 27, 23 / 10, 11, 12, 30, 40). For each one it unlocks the character (setter 0x294FE0), its row (0x2B5FF0 char→row, setter 0x293500) and the row's chapter-1 scenario (0x2B5D60(row, 0), setter 0x295760) | FUN_0060e5d0, 9 ids at 0x60E617 | + the six |
| Unlock conditions (prep) | 0x2B8400 | FUN_0042c540 | yes, see below |
| Commit after a battle | 0x2B7DC0 and following | FUN_0042cb60 | yes |
| Cleared rows per kingdom | 0x291010: rows 0-22 (`sltiu 0x17`), kingdom of 0x2B5F90(row) (row→char) | FUN_0060e8b0: rows 0-16 | D-KCOUNT adds rows 18-23 |
| Any row cleared | 0x290FB0: rows 0-22 | FUN_0060e8f0 | D-ANYCLR |
| Every kingdom has a clear | 0x290F00 (k 0-3 through 0x291010) | FUN_0060e910 (through 0x60e8b0, so through D-KCOUNT) | yes |
| "Row already cleared" | 0x2B84A8: row = 0x2B5FF0(char) | 0x42C5A5 | C-LASTCH |

**Callers.** The setters for scenario available (0x295760), row unlocked (0x293500) and character unlocked (0x294FE0) have no `jal` callers in `OVL_00` or `OVL_01`. In the ELF they are called only from the new-save routine (0x2913A4, 0x291344, 0x291304) and the commit (0x2B7E3C, 0x2B8064; 0x2B7DF8; 0x2B7E18, 0x2B7E74). Row cleared (0x2934E0) is set only at 0x2B8084. No other path unlocks anything (indirect calls not excluded) **[high]**.

**Rules, in game terms:**

1. **New save.** 15 characters, each with their Musou Mode and its first stage in Free Mode. The PS2 additions are Zhang He, Cao Pi, Ling Tong, Taishi Ci, Ma Chao and Yue Ying. So the first chapters are 52 (Zhang He, Guan Du) and 54 (Ma Chao, Tong Gate) among the new scenarios, plus stock scenarios 3, 16, 0 and 14.
2. **Musou chapter cleared** (chapters 1-5). The next chapter's scenario becomes available in Free Mode. This applies to every row, the six new ones included.
3. **Musou chapter 6 cleared.** The row counts as cleared. Then the stock row-unlock bits are evaluated, unchanged from the PC. For a Wei clear: row 3 Zhang Liao on any Wei clear, row 4 Cao Cao once two Wei rows were already cleared. Wu (rows 8, 9) and Shu (rows 13, 14) work the same way. Row 15 Diao Chan needs a clear in each of the other two kingdoms. Row 16 Lu Bu needs rows 4, 9, 14 and 15 cleared. The evaluation (FUN_0042c540 / 0x2B8400) runs before the commit: it skips a row whose cleared byte is already set (0x42C5B0), so the clear in progress is not counted. Each unlocked row also unlocks its character and its chapter-1 scenario. Clears of the new rows count toward the kingdom totals (0x291010 loops over 23 rows): Cao Pi and Zhang He count for Wei, Ling Tong and Taishi Ci for Wu, Ma Chao and Yue Ying for Shu.
4. **Characters without a Musou Mode.** These are chars 17-40, from the u8 pair table at ELF 0x3AEA70 (file 0x2AF270; read at 0x2954E0, used at 0x2B8A6C). One character per battle: the first one whose scenario is the battle just played and whose condition flag is met. This applies in any mode. The table equals PC 0x70EC68 for every character except 20, 22, 23, 27, 30 and 40. Those six are 0x3F ("none") on the PS2 and real conditions on the PC: 20 → (36, 1), 22 → (24, 0), 23 → (6, 1), 27 → (38, 0), 30 → (35, 1), 40 → (43, 0). The none sentinel is 0x3F on the PS2 and 0x32 on the PC.
5. **Free Mode clears unlock no scenario.** The commit marks the played scenario cleared (0x2B7E80 → 0x28F770) and nothing else. Only the rules above make a scenario available.
6. **Stock rows 0-16** have the same chapters on both versions (PS2 0x2AFD10 = PC 0x716BC8, all 17 rows). No stock row goes through a new scenario. A save with all stock content cleared therefore implies nothing about the PS2 content beyond the new-save state (rule 1).

## 2. What the port does

| Rule | Where | State |
|---|---|---|
| 1, characters | `roster.cpp` (`[Content] ps2_roster=1`, default, and only with `ps2_content=3` since 2026-12-21): new-save post-hook, and every load into the live save | matches |
| 1, rows + first chapters | `ps2content.cpp` `ApplyRosterToSide` / `ApplyRosterToSave`: new save, or the first load without a valid `save_ps2.dat` (`roster_applied`) | matches |
| 2 | vanilla commit through the relocated Musou table (site 0x42CDF7) for stock next scenarios; K-CLEAR `ClearPost` for next scenarios 51-63 (side save) | matches |
| 3 | K-CLEAR (side `rows[r].cleared`), D-KCOUNT, D-ANYCLR, C-LASTCH | matches |
| 4 | vanilla. With the PS2 content the six are already unlocked, so their PC conditions never fire. Without it (`ps2_content` below 3) they unlock through their PC conditions, as in the stock game | matches |
| 5 | `ClearPost` used to set `available` on every scenario 51-63 that was cleared. **Changed 2026-12-20:** only in Musou Mode (flow +0x694 == 2), where the chapter is reachable anyway | matches now |
| Free Mode list | `FreeListPost`: a scenario 51-63 is listed when it is playable (files installed, map enabled) and its side `available` byte is set | matches |
| Test switch | `[Debug] freemode_all_ps2=1` lists every playable scenario 51-63 whether it is available or not. It changes only the list | debug only |

**Persistence.** Rows 18-23 and scenarios 51-63 live in `save_ps2.dat`, next to `save.dat` (engine_extension.md §1.6). That file is written after every successful save.dat write and is CRC-checked on load. Stock records stay in `save.dat`.

**Why the Musou-only gate.** With `freemode_all_ps2=1`, clearing a listed but locked scenario in Free Mode used to make it available for good. After the switch was turned off it stayed unlocked, which the PS2 never does. Flags already set are kept: nothing is reset.

**No in-game "unlock all" option.** The PS2 has none. The ini switch is enough for testing. Since this change it no longer leaves permanent unlocks behind, so it is safe to turn on and off.

**"Ma Chao unlocked in memory only"** (TODO, 2026-12-12) was the external `unlock_watch.py` poke from before `roster.cpp`. Now `roster.cpp` writes the six character flags into the save object, and the game stores them in `save.dat` at its next save.

**Without the PS2 content** (decided 2026-12-21; `roster.cpp`, commit "Roster: the PS2 starting roster only with the PS2 content"). `InstallPs2Roster` sets `g_roster` only when `ps2_roster != 0` and `ps2_content >= 3`, so a player without the PS2 disc keeps the PC unlock conditions of the six. `Unlock` only sets flags (0 to 1) and nothing clears them, so a save that has unlocked a character keeps it whether the PS2 content is installed, removed or never installed. `ApplyRosterToSide` / `ApplyRosterToSave` are inert then: `InstallPs2Content` returns at once for `ps2_content=0` (and before `g_active = true` for 1 and 2), and `OnNewSave` / `OnSaveLoaded` in ps2content.cpp return while `g_active` is false. The manager writes no `ps2_roster` key.

**`ps2_roster=0`** with the PS2 content (documented, not changed). `roster.cpp` then leaves the six characters to their PC unlock conditions (rule 4, PC values). `ApplyRosterToSide` still unlocks rows 18-23 and their first chapters, so their Musou Modes are open from the start. This mixed state is neither PC nor PS2. `ps2_roster=1` is the default and the PS2 behaviour. To make the six *earned*, as on the PC, three changes are needed (not built):

- `ps2_roster=0`;
- `ApplyRosterToSide` honours it;
- the new row's first chapter becomes available when the character unlocks through its PC condition (`RowUnlocked` already follows the character flag).

## 3. The user's save (2026-12-20, read only)

`save.dat`: all 41 characters, all 17 stock rows cleared, all 45 stock scenarios available and cleared. `save_ps2.dat` (valid, `roster_applied` 1):

- rows 18-23 unlocked;
- rows 18 Cao Pi, 21 Taishi Ci and 22 Ma Chao cleared; 19 Zhang He, 20 Ling Tong and 23 Yue Ying not cleared;
- scenarios 51-56 and 59-63 available and cleared;
- 57 and 58 not available.

Every available flag is explained by rules 1 and 2: 52 and 54 are first chapters, and the others are chapters of the three cleared rows. So nothing was earned only through the switch.

With `freemode_all_ps2=0`, Free Mode lists every PS2 scenario except **57 Ru Xu Kou** and **58 Jie Ting**:

- 57 becomes available when Ling Tong's chapter 3 (scenario 23) is cleared in Musou Mode;
- 58 becomes available when Zhang He's chapter 4 (scenario 35) is cleared.

Keep the switch on while those two stages are being tested.

**"100%" and the PS2 content.** By rule 6, stock completion implies only the new-save state of the PS2 content, which `roster_applied` already gave this save. The PS2 progress kept is what was earned by playing it. No migration is needed.

## 4. Free Mode capacity (TODO item 8)

This is solved: Free Mode is no longer limited to 19 battles. C-FL*/R-FL* point the Free Mode list's 14 readers at DLL arrays of 32 columns, and `FreeListPost` rebuilds the list in the PS2 order (commit 3bb1620; battle_ids.md §10). The runtime log confirms it on the 100% save: `ps2: Free Mode list holds 32 battles (C-FL/R-FL)`, then `ps2: Free Mode lists 24 battles (vanilla 19)`, which is 19 stock + 5 new. The old cap note in the author's test notes and the design wording in battle_ids.md / engine_extension.md are updated.

## 5. Test (fresh save)

**Before you start, back up both files as a pair:** `save.dat` and `save_ps2.dat` from `Documents\KOEI\Dynasty Warriors 6\Savedata\`. Restoring only `save.dat` afterwards would pair the 100% save with the fresh test's side file, and the PS2 progress would be lost. Restore both files together.

1. Set `[Debug] freemode_all_ps2=0`, then move both files out of `Savedata\`.
2. Start a new game and save. `save_ps2.dat` appears next to `save.dat`. (The log line `roster: new save: unlocked 6 PS2 character(s)` is no proof: the game also builds a default save object at every boot.)
3. **Musou select.** Wei shows Xiahou Dun, Dian Wei, Sima Yi, Cao Pi and Zhang He. Wu shows Zhou Yu, Lu Xun, Sun Shangxiang, Ling Tong and Taishi Ci. Shu shows Zhao Yun, Guan Yu, Zhang Fei, Ma Chao and Yue Ying. No Other column.
4. **Free Mode.** Of the new scenarios, only 52 Guan Du (under battle 5) and 54 Tong Gate are listed. The stock first chapters include 0, 3, 14 and 16.
5. **Musou chapter clear.** Play Ma Chao chapter 1 (54) and save. Free Mode now also lists 55. Restart the game: 55 is still listed.
6. **Free Mode clear.** Turn `freemode_all_ps2=1` on, clear a locked scenario in Free Mode (e.g. 53 He Bei), and save. Turn the switch off and restart: 53 is not listed.
7. **Row clear.** Clearing all six of Cao Pi's chapters unlocks Zhang Liao (row 3, any Wei clear; this goes through C-LASTCH and the kingdom of the new character). Cao Cao (row 4) unlocks on the third Wei row cleared, with Cao Pi counting as one of the first two (D-KCOUNT).
8. Put both original files back.

## 6. Risks

- **The Musou-only gate.** A scenario 51-63 cleared in Free Mode that was never made available would not be listed. Only the debug switch can produce that case. A Musou chapter always sets the flag, so a Musou path cannot get stuck.
- **Indirect calls.** The PS2 setter callers come from direct `jal` scans. An unlock through `jalr` or a cheat code path would be missed. No such path is expected.
- **Condition flags.** Rule 4 conditions (`[0x75C430]+0x6BE18 + 4·idx == 1`) were not decoded: they are the same on both versions, so the port does not need them.
