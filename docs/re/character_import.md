# Importing characters from other games: sources, formats and a framework

Status (2026-12-23): step 1 built (section 6), waiting for the first in-game run. The rest is study: read-only scans of the author's own discs and installs.
Confidence: [proven] = read from the files; [inferred]; [open].

## 1. Sources at hand

| Source | Format | Distance from DW6 PC |
|---|---|---|
| DW6 Empires, PS3, BLES-00540 (EU), ISO **already decrypted** except the EBOOT | big-endian DW6 files, one version newer | Very small, see 2 |
| Shin Sangoku Musou 5 Special, PSP (Japan) | SM4L archives as on PS2, but the models are Sony `OMG.` files (298), not the PS2 `PS2 ` format | Large for models; useful for tables, text and Japanese voices |
| Warriors Orochi 3 Ultimate, PC | `_M1G7300` models (456 seen, 343 above 300 KB), `GT1G0600` textures, LINKIDX/LINKFILE with zlib chunks | Models and textures: same family, later version. Animations and moves not located [open] |
| Warriors Orochi 4, PC | Models are inside packs (none at the top level) | Not studied |
| Musou Orochi Z, PC | LZP2, older engine; only 19 `GT1G`, no G1M found at the top level (LZP2 contents not opened) | Not studied |

No Samurai Warriors game was found on the B: drive (top-level folders and the Steam library). The Orochi games hold the Samurai Warriors cast.

## 2. Empires PS3 [proven unless marked]

- Archive: 5,521 entries x 12 bytes (u32 BE size, zsize, chunk-table offset), offsets are running totals padded to 0x800, LZP2 as on PC. LINKDATA.BIN is stored as four ISO extents.
- **EU id = SM5MOD's Traditional-Chinese id + 448** for every Meng Huo file tried. So one EU disc holds his model, moves, weapons, and (per SM5MOD) the English text and voices.
- Bodies: 2141 + character id (0-41). Movesets: 4935 + set id. **Meng Huo:** body 2182 (679,680 B), costumes 3435/3436, moveset 4976 (155 body + 8 weapon animations), pillars 5261-5263, textures from 5429, coconut 5297/5465.
- Body G1M: same section list as PC. Skeleton and material sections have the same sizes (Ma Chao: SM1G 6432, MM1G 7440 on both); the mesh section is `0043` against `0040` on PC and differs by about 1 %, cloth `0024`, collision `0012`.
- Moveset container: identical layout (header 0x20, 0x8000 actions, 0x3000 attacks, animation banks). Animations are G1A `0042` against `0040`. After byte swapping about 75 % of the action words and 62 % of the attack words equal PC for Zhao Yun, Cao Cao and Dian Wei. **The rest differ** (ids, cues, attack fields; cause not studied), so this needs a rule-based converter like the PS2 one, not a byte swap.
- **The six PS2 characters have full movesets here too** (154-164 body animations each: ids 4955, 4957, 4958, 4962, 4965, 4975), made for the PC-size skeleton. They could replace our PS2-retargeted animations without retargeting [inferred: fingers and cloth joints would be native].

## 3. The engine limit

The playable-character count 41 (0x29) is tested in about 280 places, and the save holds 41 x 0xA8 records (movesets.md 6). A true 42nd character is possible (SM5MOD does it for one) but costs new code for the save, select screen, HUD, names, sounds and skill tree. Motion sets (65), weapon rows (174) and weapon models (0xC3) are bounded as well.

## 4. Proposed framework: guests on existing slots

A **guest** borrows a playable slot instead of adding one. The player picks a host character and a guest for it; the guest has the host's save record, level and skill tree.

- **Guest pack** (one folder per guest, built from the player's own copy, never shipped): manifest (name, host, source), body model + textures, moveset container, weapon model/textures, portrait and name art, optional voices and effects.
- **Runtime:** only the *player's* actor gets the guest's model, motion set, weapon and name. The host as an AI officer stays himself. Needs relocated motion-set and weapon tables, loose files under new ids, and per-actor routing. [open: the per-actor hook points; whether the 41-model manager takes extra ids]
- **Converters**, one per source format, all writing the same pack: Empires PS3 -> pack first; WO3U models later.
- A real extra slot can be added later for guests that deserve one; the packs stay the same.

Moves are the hard part for other games. DW6 needs its own fixed action slots, Renbu links, attack records and hit boxes (movesets.md). A model from Orochi can keep the host's DW6 moveset if its skin is re-bound to the DW6 skeleton (WO3U bodies have 114-128 joints, Ma Chao 128; the joint maps were not compared). Its own moves would have to be retargeted and rebuilt by hand per character.

## 5. Order of work

1. Meng Huo's body and textures on a host slot, stock moves (proves the PS3 model converter).
2. Meng Huo's moveset and pillars (proves the PS3 moveset converter).
3. The same converters on the six: Empires animations in place of the PS2 ones, as an A/B test.
4. Guest selection in the menu, then packs and the manager.
5. One Orochi model with a DW6 moveset.

The author's order: Meng Huo, then the six movesets if they help, then Tadakatsu Honda and Orochi / Orochi X (both with Lu Bu's skill tree). They want characters beyond the 41 slots, so the host slot of section 4 is the test method; whether the release uses hosts or real new slots is decided after Meng Huo works.

## 6. Step 1: Meng Huo's body on the PC [confirmed in game 2026-12-23]

- `tools/ps3/empires.py` reads the archive from the decrypted ISO; `tools/ps3/g1m_ps3.py` converts bodies and textures (functions from SM5MOD, MIT).
- **Check against the PC game's own 41 bodies** (`check`): skeleton copy 1 equal to about 2e-6 (a few models have one scale-like value 1.0 off at joint 4), materials identical, ONUN identical in 8. The mesh buffers are ordered differently, but for Ma Chao, Xu Zhu and Dian Wei every vertex position and every triangle is shared (5,614 / 5,534 / 5,618).
- **Fix over SM5MOD:** in the second skeleton copy PS3 gives the roots of the accessory layers parent -1; PC attaches them as in copy 1. `attach_layers` copies those joints; the joints then agree with PC within 3 units, except Zhang He, whose PS3 body has 144 joints in copy 1 and 143 in copy 2 (left as is, not needed).
- **Meng Huo:** 106 joints, 3,048 points, 5,441 triangles, 29 submeshes, 24 palettes, one texture 512x1024 DXT5, 679,344 bytes (largest PC body 562,692). All G1A ids 0-72 exist with the same parents as on every PC body checked. An offline textured render looks right.
- **Test install:** the three files as `mods/action/unit/model/N17_Kyocho.g1m`, `N17_Kyocho_A.g1t`, `N17_Kyocho_B.g1t`. Everyone who uses Xu Zhu's model becomes Meng Huo, with Xu Zhu's name, moves, weapon and voice. Undo: delete the three files.

## 7. Would Empires movesets fix Zhang He's hits? No [proven]

- All of his records that already have a hit channel have the same hit types and windows in Empires as in our port. Empires only adds channels to 15 records that have none: 0x168/0x169 (type 0, open for the whole clip) and 13 in 0x1B1-0x1BF (body type 18).
- His claw box is the same (-15 -20 0 / 92 40 15, Empires table id 5478); Empires uses that one box for all three claws.
- So the levers are the +10 claw-tip box and the missing claw effects (weapons_hits_effects.md 9.3). The gain from Empires movesets would be animation quality (fingers, cloth), not hits.

## 8. Step 2: his moveset and stone pillar on Xu Zhu's slot [confirmed in game 2026-12-23]

`python -I tools/ps3/menghuo_kit.py <iso> extracted/pc extracted/port/kits/ALL/mods <out>` writes seven files: `17Kyocho.bin`/`.bin2`, `W054_Kyocho0.g1m`/`.g1t`, and the three merged tables (BulletData, WeaponData, WeaponModelData) with his rows added to those of the six ports.

**Converter check** (`moveset_ps3.py <iso> check <pc motion folder>`; functions from SM5MOD, MIT). On the sets both games own, about 462 of 512 action records and 175 of 192 attack records come out identical, and the rest are the same slots on every set. So the leftover is Empires' own design, not a conversion error. All 4,838 animations parse and write back identically.

**Those leftover slots:**
- `0x1B1-0x1BF` are officer tactics that only Empires has; every PC set leaves their attack records blank. They get the PC records. This also drops his effect-only bullets (255, 258, 260-263, 265-269, 297).
- The other generic slots (`0x0B-0x0D`, `0x49-0x4B`, `0x60-0x66`, `0x81-0x86`, `0x1E0-0x1EA` and so on): his Empires record equals the one of some shared set, so he gets that set's PC record (36 records).
- `0x173`, `0x174`, `0x17A`, `0x19F`: PC sets have a clip of their own there and Empires reuses another. He only has the reused one, so his animation id stays.

**What the PC cannot do yet, and what the kit does instead:**

| In Empires | On the PC | In the kit |
|---|---|---|
| Action byte `+0x11` = 4 or 5 swaps the pillar for the mushroom or the palm tree (17 actions left) | `0x4E40DE` knows 1, 2 and 3; anything else but 0xFF selects weapon row 174, which does not exist | 0xFF: the pillar stays |
| 8 weapon animations (joints up to 15) | they move the palm tree (24 joints) and mushroom (9); the pillar has 1 joint | left out |
| Coconut model 204 | not in the list of always loaded projectile models (162, 165, 168, 174, 177, 183, 186, 189, 193, 194) | rock 174 |
| Own effects (PS3 233-235, 276, 277, 292, 293) | need records in `effg1e.bin` | none; the hits stay. 197/198 are PC 192/193, and 75/77 use the effects of the ports' rows |

**Bullets.** He needs 21 rows of his own. They go to rows that no motion file (`.bin`, `.bin2`, `PtnData`), no chain byte and no exe constant uses, all in 0x30-0xEF: 84, 115, 116, 119-121, 131, 135, 140, 149, 156, 168, 173, 174, 178, 198-200, 204, 208, 228. Three such rows are left (229, 231, 234), so the next character with bullets needs rows past 255. That takes DLL code: the attack record's bullet id is one byte, but the spawner passes an int.

**Weapon.** Box row 54 becomes Empires row 126 (-80 -30 -30 / 345 60 60); grip byte 1 as in Empires (rows 51-53).

**Skeleton.** His animations use ids up to 83. His body maps 0-88, and stock PC sets go up to 127. His tracks are stored in another order than on the PC; the kit rewrites them in the PC layout and checks that keys and times are unchanged.

**More checks before the install:**
- Weapon meshes: 13 weapons compared, every vertex position shared with the PC file. PC files sometimes list the same material twice where Empires lists it once; 31 stock weapons and two of our ports have the pillar's exact layout.
- Animations: over six sets, 441 clips convert to byte-identical PC clips, all with the structure of his 155. Of the other 506, 399 have another length, so they are different clips.
- Values outside the range the PC uses: sound cue ids 247-256 (the PC ignores ids above 244; added in stage D, hit sounds); attack `+0x2E` = 3 (every reader tests for < 3); bullet flag bit 22 and `+0x4B` on the coconut rows (no reader found).
- Weapon grip byte 1 read from Empires' WeaponData (id 5477, rows 123-125, which also list the palm tree and mushroom beside the pillar).
- Not taken over: SM5MOD adds flag `0x2000` to 13 of his bullets so that they break objects.
- Who changes: only unit type 17 (Xu Zhu) uses set 17.

## 9. Step 3: his effects [confirmed in game 2026-12-23]

Data only. Empires entries 692 (`efffix`), 693 (`effg1eidx`, 331 effects), 694 (`effg1e`), 690 (effect textures, 125). `tools/ps3/g1fx_ps3.py` converts a record (functions from SM5MOD, MIT) and `menghuo_kit.py` puts nine of them in PC effects whose count is 0 and that no bullet row uses:

| Empires | PC | His bullets | Count, flags |
|---|---|---|---|
| 199, 200 | 273, 274 | 75, 77 (stand-ins 190/191 before) | 5, 0 |
| 233, 234, 235 | 174, 201, 232 | 270, 271, 272 | 2/4/2, 12/8/12 |
| 276, 277 | 233, 267 | 273 + 282, 274 | 6, 20; 8 |
| 292, 293 | 142, 143 | 275 + 281, 276 | 4, 2; 8 |

197 and 198 stay PC 192 and 193 (the same records with a few numbers retuned).

**Checks**
- All 331 records convert. 57 are byte-identical to a PC record; 84 more have the same size and differ in under 10 % of their words, nearly all retuned numbers.
- **Converter limit:** 15 records (143, 145, 146, 148, 150, 152-154, 156, 157, 242-244, 328, 330) use element operation 16, which the converter leaves in the wrong byte order; the validator rejects them. 285 also has one wrong word. None is his.
- His nine use only element types, flags and operations that PC records use.
- **Textures:** 121 of 122 are the same picture under the same number (only 101 is unclear). They are compressed again, so not byte-identical. All 25 that his effects use match (alpha correlation 1.00).
- The bank rebuilds byte for byte from stock before his records go in; afterwards only the nine records differ.
- **Memory:** 234 effects / 980 objects become 243 / 1,030, in the effect pool that the DLL raises from 12 to 24 MB. Not measured on the stock pool.

## 10. The six PS2 characters' real effects from Empires [files proven, not run in game]

`tools/ps3/effects_ps3.py` is a layer on top of the PS2 kits, which need no Empires disc and keep the stand-ins of weapons_hits_effects.md 8.4. It changes the effect (+0x51) in 15 bullet rows, puts the size (+0x52) of the bolts back to the PS2's 0.2, and adds five effects to unused slots:

| Bullet rows | Who | Was (PC stand-in) | Now: Empires effect in PC slot | Count, flags |
|---|---|---|---|---|
| 12, 42, 48, 54, 58, 70, 90, 134, 216 | Yue Ying's bolts | 224 at scale 1.0 (287 up to 1.0.2) | 274 in 271 | 20, 0 |
| 75 | Taishi Ci, Ma Chao: thin wave | 190 | 199 in 273 | 5, 0 |
| 76, 77 | Taishi Ci, Ma Chao (76), Taishi Ci (77) | 191 | 200 in 274 | 5, 0 |
| 82 | Ma Chao: shockwave | 222 | 289 in 272 | 2, 4 |
| 179, 180 | Zhang He: whirlwind | 210 | 232 in 270 | 2, 0 |

- **Proof of the pairs:** Empires' own row with the same number uses that effect, for every row but 54 (PS2 row 49, moved; same PS2 effect 294 as the other bolts). Rows 42, 82, 179 and 180 are byte-identical to ours apart from it. Row 181 (PC 223) and 57 (PC 192) were right already.
- Rows 75-77 have other sizes and damage in Empires (retuned). Ours keep the PS2 values.
- **Texture 122:** the whirlwind uses an Empires texture the PC bank (0-121) does not have and that repeats none of the others. The tool appends it to `effg1t.bin` / `effg1tidx.bin`. The loader (`FUN_005833e0`, `FUN_00625e40`) sizes its table from the file's count; SM5MOD extends the same bank to 125. The hi-res pack matches single textures, not the bank.
- Effect 287 goes back to its stock count of 2 (the kits raise it to 8, for the stand-in of 1.0.2).
- The PS2-only colour variants of Yue Ying's bolts (fire, ice, lightning) are not wired: nothing in the motion data selects them.
- **Order:** PS2 kits, then this layer, then `menghuo_kit.py` with both folders as its base. All three together: 246 effects, 1,048 objects (stock 234 / 974).
- **After all of them:** Orochi's effects in ten more slots (orochi_effects.md). Slots 176, 179 and 280 look free, but stock code names them.

## 11. Meng Huo's own 42nd slot

Xu Zhu's slot is stock again. The approach and most addresses are SM5MOD's (MIT, THIRD_PARTY_NOTICES.md): `content_menghuo.c`, `content_moveset.c`, `content_ui_save.c`, `profile_en.c`, `profile_en_menghuo.h`. All 270 of their table sites match our exe (`tools/ps3/slot42_sites.py`); their single hooks were compared by address only.

Done in two stages, one user test each.

### Stage A: 42 officers, slot 41 locked [offline test passes; load and save confirmed in game]

`src/game/slot42.cpp`, `[Content] menghuo=1` (default 0; an ini without that key takes it from the older `[Debug] officer_slot42`). It follows the save hooks of `ps2content.cpp`, which are there with `ps2_content=3`, and since 2026-12-26 on their own with `ps2_content=0` (new_characters.md 19). Nothing should change for the player.

- **"None" is 42 instead of 41** at 153 sites (`slot42_sites.inc`, written by `tools/ps3/make_slot42_inc.py`): SM5MOD's 33 + 115 and five of ours, 0x40420A, 0x404221 (FUN_00404200), 0x42CB96 (result commit), 0x4234A3 and 0x5E3820 (kingdom table readers). SM5MOD replaces those functions with C code; changing their operands is enough.
- **Kingdom table** 0x716A2C (4 x 13 officers, rows end with "none"): its ten 41s become 42. Slot 41 is not listed yet.
- **What stays at 41:** every other instruction using 41 was read (99 after removing the known sites). None of them writes "none" or tests for exactly 41 as an officer. The narration portrait table 0x71180A and its readers 0x5AE7A4 / 0x5B0292 keep 41 together with our copy in ps2content.cpp.
- **Officer records:** 41 x 0xA8 at save+0xB58, the next field follows directly. The 42 instructions that reach the live records use an outside table with 49 records. No code uses an absolute address in that range, and the whole save is copied only at the five store and two load sites we already hook.
- **save.dat stays stock.** The staging buffer always holds stock values: 41 records, 41 for "none". The places with an officer number are +0x334C (newly unlocked), +0x335C / +0x3360 (players of the interim save) and the 50 ranking lines at +0x2BF6. The live copies are 41 -> 42 after a load and back before each store.
- **save_guests.dat** (next to save.dat, atomic, CRC): records 41-48, and which stored 41 was really an added officer. Those notes count only if save.dat is the one written with it (its CRC is stored too); the records always do.
- **Test:** `tests/slot42_test.cpp` maps the real exe in a 32-bit process, installs the slot and runs the game's own save constructor, record getter, player loader, kingdom lookup and result commit. A real save loaded and stored again without playing gives the same bytes.

### Stage B: his content [confirmed in game: selectable, plays well]

`src/game/slot42_content.cpp`, installed by `InstallSlot42`. If his files are missing or a byte differs, nothing is patched, slot 41 stays locked and unlisted, and saved numbers of his read as "none".

- **Ids:** character 41, model 73, motion set 65, textures 200/201, weapon rows 144-146, weapon group 48, weapon model 147.
- **Files:** `tools/ps3/menghuo_kit.py` writes body, two costumes, moves and preview to `mods/guests/menghuo`. They are virtual files behind five of the seven `dummy.dat` entries (0x3D8, 0x46A-0x46D); an unreadable one falls back to Xu Zhu's. The loader rejects ids from 0x624 up, so later guests need a general solution. 0x4D7/0x4D8 look unused but are a second copy of a soldier's moves.
- **Pillar:** weapon model 147 (`W147_SoldierRapier0`) is an ordinary loose file. No unit type carries it, and rows 144-146 already have his grip class and attack values, so only his box in WeaponModelData row 147 is new.
- **Sites** (`slot42_content.inc`, written by `tools/ps3/make_slot42_content_inc.py`): 28 inline hooks, 4 function detours, 25 byte edits, 17 table references. The six longer tables are copies of the stock ones, made after `InstallPs2WeaponNames` has written to it.
- **Unit type 41 is Yi Ji** in stock: section 1 of scenarios 05, 13, 19, 20, 21, 29, 30, 31, 33 and 43, section 2 of 14, and section 1 of our 58 and 62; never in event actions. He moves to row 331 (otherwise used only by a random pick in Challenge mode) when unittype.bin and each scenario file are read.
- **ps2content.cpp:** NamedCap counts him, the victory camera of motion set 65 is his own (Empires entry 688: 34 cameras x 2, big-endian G1A, number 33; `menghuo_kit.py` appends it to `camera/wlview.bin` as number 34, `g_wincam_own`). With a file that does not have it he gets Xu Zhu's, which misses him by 143 units on average when he wins and 279 when he loses; his own by 25 and 72.
- **Name pictures:** `tools/ui/officer_names.py guest` paints cell 41 and copies Yi Ji's to 331, in `ui/name_e.lzp` and both 2x textures.
- **Test:** `tests/slot42_content_test.inc` runs every hook next to the instructions it replaced over all register values, and the game's own copy loops, texture lookup and skill row getter.

Placeholders: Xu Zhu's voice group (until stage D) and riding/swimming row; all three weapons were "Stone Pillar" (since 2026-12-25: Earth Shaker, Storm Shaker, Bane Shaker for Standard, Strength, Skill, the names of the PSP Special as the Koei wiki gives them, https://koei.fandom.com/wiki/Meng_Huo/Weapons).

Not confirmed in game yet: a battle to its result screen, save and restart with him, two players, the interim save, Yi Ji in a stage.

### Stage C: his pictures and skill tree [confirmed in game]

`tools/ps3/menghuo_art.py` draws them from the player's Empires disc. Every shared sheet had a free cell, so nobody else's picture changes:

| Sheet | Cell | Used by |
|---|---|---|
| `station_e.lzp` 29, diamond icons 8x8 | 61 | `FUN_00570d90` |
| `station_e.lzp` 30, dialogue faces 4x16 | 61 (Empires' own cell) | `FUN_00570e40` |
| `station_e.lzp` 33, select strips, 4 per row | 42 (41 is the highlight ring) | 0x55D8E8 |
| `station_e.lzp` 35, name plates 4x11 | 41 | `FUN_00570ee0`, no change needed |
| `charasel_e.lzp` 8, large portraits | third place of the bottom row | `kPortrait[41]`, `kPortraitX[41]` |
| `guests/menghuo/chara41.lzp`, his menu pack | archive entry 0x46E | the two callers of `FUN_00572d30` |

- The icon and face functions get officer numbers from most callers and **model** numbers from two each (0x557527 and 0x5EC125; 0x56ADF6 and 0x56B067). Model 41 is somebody else, so the hooks look at the return address.
- Without `chara41.lzp` he keeps Xu Zhu's pictures.
- The 2x versions of the changed sheets are written again under their new CRC.
- **Skill tree.** Two files: `common/skill.bin` (skill number per node, read through `FUN_00423c10`) and `ui/skill_tree.bin` (49 nodes x 8 bytes: neighbours and place). In stage B only the first had a stand-in: the tree screen read past the end of the 41-row file for him. The PSP Special (LINKDATA01 entries 3 and 24) has both with 42 rows; its first 41 trees are byte-identical to ours, its skill numbers differ for 11 officers. His row is written down in `tools/ps3/menghuo_skill_tree.txt` (skill, place and neighbours of 49 nodes; every skill exists on the PC) and `menghuo_skills.py` builds both files from it, so **no PSP disc is needed**: apart from his unit numbers in `slot42_content.cpp`, nothing else comes from that game. The slot stays locked unless `ui/skill_tree.bin` has 42 rows.
- **Second outfit:** the rule is the same for every officer, record level (+0x94, counted from 0) at least 0x18 (0x5A8474), so it opens at level 25. A new Meng Huo starts at level 1.
- **Space past the archive:** about 4 MB were left below the old 2 GB limit after this stage. The limit is now 4 GB (map_extension.md 5.1); his voice (stage D) is a file of its own. A stock index cannot point at a separate file: FUN_00402270 turns a read offset at or past the entry's size into 0 (0x4022F5) and cuts the length to what is left.

### Stage D: his voice [confirmed in game 2026-12-24]

The voice group (unit type field 2) picks a unit's sound bank (se.bin pair 13 + group), its victory and defeat voices and its spoken lines. SM5MOD adds a 55th group with new sound numbers. That is not needed: groups 51-53 (pairs 64-66) exist but the game skips them when it loads banks (0x59CB6B, 0x598AFD), and only three unused unit types (332-334) name 52 or 53. **Group 53 becomes his**, with its own sound numbers 1323-1341; 51 has his hit sounds (below), and 52 is Orochi's (section 13). Row 332 moves to group 52, with Orochi's voice all three move to 51.

`tools/ps3/menghuo_voice.py` builds one file from the player's Empires disc, `guests/menghuo/voice.bin` (3.2 MB): 15 battle shouts, 51 spoken lines with their English text, the victory and defeat voices. It becomes archive entry 0x46F, the last free dummy, so `voice.bin`, `se.bin` and `message_e.bin` are not touched and he works with the English and the Japanese voices. He always speaks English.

- **Disc, English:** sound bank 47 + officer (entries 673/674, WBH/WBD, PS-ADPCM), line n of officer o = voice o * 48 + n (675/5519) with its text in block 3 of entry 12, victory and defeat = 3193 + 2 * officer. Proven on stock officers: their shouts and screen voices match the PC's (likeness 0.98 and more). Only Yue Ying's screen voices differ from the PC's.
- **Lines:** Empires has 48 per officer for its own occasions, this game 30 + 14 + 7 (message_e.bin blocks 3, 4, 5). Which goes where is SM5MOD's choice.
- **Voice numbers 8000-8052** are his clips. The numbers between the voice file's last and 8000 stay silent, as before.
- **Sites** (`slot42_voice.inc`, 16 hooks, 4 byte edits, 3 bounds): bank load (`FUN_0059c7b0`) reads his two blocks from 0x46F; 0x598B02 lets battles load group 53; sounds of groups 41-53 get random pitch and groups 47-53 a pause between shouts, which are for soldiers, so both end at 52 now; one shout at a time as for officers (0x59CE0B); shout columns 15/16 and the result screens (0x40AE8C, 0x40AFAD) use 8051/8052; the three line getters (0x53FD03, 0x5734A0, 0x57368D) return his text.
- **Without the file, or if a site differs:** Xu Zhu's voice, as in stage B.
- **Test:** `tests/slot42_voice_test.inc` runs the game's own functions over every group, sound number, voice number 0-8899 and unit type, before and after the install: about 119,000 cases, the same for everyone else (also with the stock voice count, `/DFAKE_VOICES=4016`). The 15 shouts read back from `voice.bin` are the converted samples.

**His hit sounds [offline test passes; not yet confirmed in game].** Ten sounds of his moves were silent, because the PC does not have them.

- **How a move names its sounds:** four pairs of cue and frame per action record (+0x24). The cue goes through a table of 245 sound numbers (0x712440); five places drop anything above 0xF4.
- **Which sound a cue is:** the hits are bank 3, places 0-80, and the last six cues, 0xEF-0xF4, are its last six places in order. The Empires bank 3 (entries 673/674) starts with the same sounds: all 77 match the PC's in curve (0.96 and more) and volume. After them it has exactly 12 more, 81-92, and the Empires sets use exactly 12 more cues, 0xF5-0x100. 0xF5 is only in Zhang He's set and 0xF6 only in Yue Ying's (SM5MOD has the same two); 0xF7-0x100 only in his. The table itself is in the encrypted program, so for his ten the order is inferred.
- **Cue 0xFF is a real sound on the disc** (six times, "no cue" is 0x1FF there) but means "no cue" on the PC. The converter turns it into 0x101.
- **On the PC:** the sounds are places 21-30 of his bank in `voice.bin` (+0.5 MB, 22,050 Hz and volumes as on the disc), played as sounds 1287-1296 of group 51. No unit has that group and the game never loads its bank, so one hook (0x59CBCE) sends it to his bank. Groups above 46 get the random pitch, limit and pause that ordinary hits have. The distance is the default 200, as in Empires (entry 672).
- **Sites** (`slot42_voice.inc`): that hook, the five limits, four table addresses. The table is copied into the DLL. No other of the game's 106 motion sets, nor the mod's, has a cue above 0xF4. An older `voice.bin` keeps working, without these sounds.
- **Test:** every cue 0-0x17F through the five functions and every sound number through the bank lookup, 116,381 cases in all, the same for everyone else.

### Stage E: settings and installer [offline test passes; not yet tried in game]

He is an entry of the installer's Mods tab, and "Empires effects" (section 10) is another (installer_pipeline.md 9). Three settings, in the menu and the add-on too, all read when the game starts:

- **`menghuo`.** Off with his files still installed: Yi Ji's name number goes to 331, because cell 41 of the name sheet reads "Meng Huo".
- **`menghuo_level50`, `guests_level50`.** Removed on 2026-12-26: they raised the live record to level 50 and kept the earned one in the file. The save editor of the launcher does it for good.
- **`menghuo_unlock_in_battle`.** The PSP Special's rule: scenario 36, target 0 (Han Zhong, Shu side, "Take West Fort and Northeast Fort in 15 min."). His pair goes behind the table at 0x70EC68, at 0x70ECBA (zero padding), and the loop in `FUN_0042c540` runs to 41 (0x42C848 `cmp eax,28h`, byte 0x42C84A to 29h). He starts locked only without any progress: the unlocked flag, a level, experience or an unreadable `save_guests.dat` all count as having him, and the flag in the file never goes back to 0.
- **Test:** `tests/slot42_options_test.inc`, every combination of the options, with today's file layout.

Open:

- Zhang He's claws (0xF5, 64 uses) and Yue Ying's bolts (0xF6, 39 uses) could get their Empires sounds the same way. Their moves here come from the PS2, which does not name these cues.
- Gallery, dictionary and camp submenu have not been checked for officer 41.
- An interim save made before this build may hold unit 41 as Yi Ji.
- The Challenge mode eye strip (0x5FCBC0) and random pool do not know him.
- The voice test gallery does not list his voices (0x5E6B1F).

## 12. Officer slots from a table: Orochi, Jiang Wei, Da Qiao [offline tests pass; of Orochi the author has played a battle]

Each added officer is now one row of `kGuestTable` (`src/game/slot42_guests.h`). Orochi is row 1: `[Content] orochi`, default 0. His files come from the player's own Warriors Orochi 3 Ultimate (import_orochi.md) and are in `mods/guests/orochi`. Jiang Wei (row 2, officer 43, `jiangwei`, Shu) and Da Qiao (row 3, officer 44, `daqiao`, Wu) came next, both default 0; what they need is in new_characters.md 5. A further officer needs a setting, a row, his files and pictures, and no new code in `slot42*`, up to 52 officers in the lists.

| | Meng Huo | Orochi | row g |
|---|---|---|---|
| Officer (permanent: `save_guests.dat` stores it) | 41 | 42 | 41 + g |
| Model, motion set | 73, 65 | 74, 66 | 73 + g, 65 + g |
| Textures | 200, 201 | 202, 203 | 200 + 2g, 201 + 2g |
| Weapon group and rows | 48, rows 144-146 | 59, rows 177-179 | in the row |
| Weapon models | 147 | 160, 161, 163 | in the row |
| Voice group, voice numbers | 53, 8000-8052 | 52, 8053-8105 | 53 + g from g = 2 on, 8000 + 53g |
| Stand-in (riding, and what is missing) | Xu Zhu | Lu Bu | in the row |

### "Nobody" and missing files

- **"Nobody" is one more than the last wanted officer:** 42 with Meng Huo alone, 43 with Orochi, at the same 153 sites.
- With `orochi=0` the changed bytes of the exe are the ones of the version before, apart from five hooks for the interim save. With both settings off, only the six bytes for Yi Ji's name change, as before.
- **A missing or damaged file** drops Orochi before the counting, so the exe then has the same bytes as with `orochi=0`. The log names the file. The check covers type and size, not each value inside. `weapon_b`, `weapon_c` and `chara42.lzp` can be missing: `weapon` and Lu Bu's pictures take their place.
- `moves.bin` is replaceable. The check adds up the part sizes in the file itself; no size and no clip offset is in the code.
- He is open from the start. The unlock option is for Meng Huo only.

### Save files

- **`save.dat` stays stock.** `save_guests.dat` keeps its 1424 bytes and version 1. It always had records for officers 41-48.
- **An untouched record gets the first weapon.** Older versions wrote the empty slot 42 with weapon row 147. The rule compares bytes 0x00-0xA3 of the record with what the empty slot was written with: all equal means never played, and only the weapon at +8 becomes 177. The "unlocked" flag at +0xA4 does not count. A battle changes at least the experience (+0x98) or the last weapon (+8), the skill screen +0.
- **Interim save.** With officer 42 or later as a player, `save.dat` says "no interim save" and a former padding byte of `save_guests.dat` (offset 73) says that there is one. The stock game cannot resume it. If that officer is switched off, it is not offered but kept, until a new interim save takes its place.
- **Unit types in the interim save** are written with their stock numbers and translated back on load. So a changed content setting does not mix up two officers, and Yi Ji's 331 from an older version stays 331.
- **A second file.** Officers 49-56 would go to `save_guests2.dat`, tied to `save.dat` by its own CRC. The code is tested with 16 made-up officers and with Tadakatsu (49), the first one who uses it (`new_characters.md` 15), and with Keiji Maeda (50), the second. It never ran in the game.

**What an older version does** (tested with a build of d81504b on copies of a real save, new -> old -> new): it reads the file, keeps Orochi's record byte for byte and keeps him locked. It clears the notes about stored numbers, so the newly unlocked officer, Orochi's lines in the ranking and the interim save with him are lost; the interim save is not offered. `save.dat` and Meng Huo's record do not change. **One trap:** the older version wants `ui/skill_tree.bin` with exactly 42 rows. With Orochi's 43-row file installed, it keeps Meng Huo locked, with his record safe, until the older file is back.

### The game's own unit types 42 and up

`unittype.bin` has minor officers at 42 and up, and many battles use them. There are no empty rows for them.

- **A borrowed row for one battle:** the lowest row of 57-325 whose number the scenario file does not hold. The row (kingdom, voice group, model, motion set, weapon, values) and the name are copied from the original's. All mentions in the file change, also those in event actions. The next battle load gives the row back.
- **The name picture** is the original's cell, through the hook at 0x5581AB. For example, 42 -> 83 in scenario 32 and 42 -> 68 in scenario 43, both with cell 42. **The dialogue** takes the face from the model in the row, the name from its first field and the line from its voice group (0x53FCBF, 0x53FE15, 0x53FF22, 0x53D6F0), and all three are copied. Action 20 brings its own face and name numbers; in the 63 files its name number is never 41-56, so nothing there needs a change. Both are read from the code and the files, not seen on the screen.
- **Yi Ji stays at 331.** With Orochi alone and without Meng Huo's name sheet his cell is 41.
- **Test:** 63 scenario files, before and after, entry by entry. With 16 officers 100 rows are borrowed, at most 7 in one battle; in scenario 32 also 43 -> 84.

### Weapon rows and archive entries

- **Rows 174-179:** 174 means "no weapon". 175 and 176 are in the same group, have no data, and nothing names or gives them. 177-179 are his. The table ends at row 173 in the file, so it is copied to 255 rows when the game loads it (0x4EF66F).
- **Bounds:** 15 tests "below 174" are now "not 174". The group limits at 0x42AF07 and 0x52D3EE went from 0x3A to 0x7F. No table has the group as index except two: the model table, which is ours, and the 38-entry trail table, which has a bound and gives groups past its end one trail, right for his weapon. The reach compares only with group 16.
- **Bytes:** every reader of a weapon row takes it without a sign, so rows up to 254 work.
- **Drops** come from the group of the player's own unit row, so stock officers cannot reach 174-179. Groups 52 and 55-57 look free, but the game writes them during a battle.
- **Archive entries.** The last free dummies are used up, and the loader refuses ids from 0x624 up. Its test is signed, so his entries have negative numbers that lead to a private table, at any load address (tested below and above 2 GB).

### His moves

The three triangle changes of the Lu Bu test (import_orochi.md) are now flags in the row, so they work for his own set 66. The test switch on Lu Bu works as before. Jump, dash, horse and clash moves and the voice are still Lu Bu's.

### Voices of several officers

`src/game/slot42_voice.cpp`. Meng Huo's voice (stage D) is now the first of up to 16. The hooks read tables by voice group. [offline test passes; not yet confirmed in game]

- **The flag `kMovesOwnVoice`** in the row gives an officer a group of his own and `guests/<name>/voice.bin`, in the format of stage D. **With the flag and without the file he is silent, not locked.** Without the flag he speaks with his stand-in's voice; so do Jiang Wei and Da Qiao now.
- **Silent** means: a battle stops loading sound banks at the first one that fails, so the hook at 0x59C9C0 says "loaded" for his bank. His lines end in `@99999`, a voice that nobody has. A line without a number would play voice 0.
- **One archive entry for all files.** 0x46F spans them, from the first to the last; each clip has its offset within it.
- **Limits.** Groups 52 and 53 are below the limits of the sound code. 54 stays unused, because its first sound would have the number that means "none" (0x53E). From the third added officer on the groups begin at 55. Only then 36 limits for groups, banks and sound numbers go up (`VOICE_GROUPS`, `VOICE_BANKS`, `VOICE_SOUNDS` in `slot42_voice.inc`); each is checked first.
- **With Meng Huo alone** the code writes the same values at the same places as before. The test of stage D passed without a change (116,381 cases); the exe was not compared byte by byte.
- **The raised limits are not used by any officer of today.** They are proven only offline, with made-up officers. The first real one needs a test in the game.
- **Test:** the test of stage D runs with Meng Huo alone, with Orochi alone, with both, with a missing and a cut file, with all four officers of today, and with four owners of 16 officers: about 119,000 cases each. Everyone else is the same as before.
- **A further voice from Warriors Orochi 3 Ultimate** is a row in `tools/wo3u/guest_voice.py` and the flag.

### How many officers fit

| What | Limit for all added officers |
|---|---|
| Arrays of the DLL, two save files | 16 |
| **Officer lists**, "Officer lists" below | **11**, and 16 officers in a kingdom. The 12th is active, but not in the lists, and the log says so |
| Weapon rows 177-254 | 26 with own rows |
| Weapon models below 0xB4 that no weapon row names | 85, three per officer; whether other code uses some was not checked. 160 and 161 have the archive entry of the crossbow (159), 163 the arrow's (162), and no file of their own |
| Models below 96 (sort keys begin there) | 23 |
| Borrowed unit rows | 16 tested |
| Archive entries, skill tree rows | no limit met |
| Pictures: own sheets from officer 43 on | 44 cells each (icon, face, strip, plate); 6 large portraits in texture 9 of `charasel_e.lzp` |

**Rims of the strips (2026-12-26).** The half faces (texture 33 cells 42 and 43, texture 43) had a broken rim: dark or missing at the top and in the corners. `strip()` in `tools/ps3/menghuo_art.py` took a pixel from the stock strips only where the 41 pictures are nearly the same, but the light rim is mixed with the face under it (at 2x a tenth on the outer pixel, up to half on the inner one), so most of it counted as face. Now `strip_frame()` separates both: the share of the face is the spread of the 41 pictures at the pixel against the spread a little further in, the rim is what remains of their mean. Of 1,255 rim pixels, 317 to 588 were outside the range of the stock strips by more than 12 of 255, now 4 to 56. Offline only, not yet seen in the game.

**Pictures.** The stock sheets of `station_e.lzp` have few free cells (61 and 62 are taken). From officer 43 on the pictures are in textures 41 (icon), 42 (face), 43 (strip) and 44 (name plate) at the end of the bank, one cell per officer. The draw calls can change sheets: icons, faces and plates take the texture number from a small template (0x713548, 0x713558, 0x7135A8) that goes to `FUN_00566BA0`, and the strip reads its texture at 0x55D8F8 and, for the chosen face, at 0x55DA97. The large portraits are in texture 9 of `charasel_e.lzp`, behind the stock ones. If a bank lacks these textures, the stand-in's picture is shown. `tools/newchars/art.py` draws them.

### Officer lists

`src/game/slot42_lists.h`. The stock game has 4 rows of 13 cells in four places:

| Place | Used by |
|---|---|
| Kingdom table 0x716A2C, 52 bytes | `FUN_00423490` (officer to kingdom), the gallery |
| Officer select, cells at screen + 0x58 | Free Mode, Challenge, two players |
| Officer viewer of the gallery, cells at screen + 0x1B54 + 0x8E8 | gallery |
| Strip of faces, cells at + 0x7C0, 13 sprites at + 0x4A4 | the two screens above |

Musou mode has its own list of stock officers and is not changed.

- **As long as no kingdom has more than 13 officers**, only free cells of the table change, as for Meng Huo.
- **With a longer row** (Da Qiao is the 14th of Wu) the 52 cells of each screen stay where they are, but the rows are stored without gaps. A row starts where the ones before it end. The 18 places that calculated row x 13 ask `RowStart`, and four functions of ours fill the rows. A kingdom can have 16 officers, all four together 52.
- **Drawing.** A row of up to 13 is drawn by the game. A longer one is drawn by `DrawFaces`, which does the same with another distance: 13 faces are 44 units apart, 14 are 40.6, 15 are 37.7, 16 are 35.2. A face is about 39 wide, so 14 have a small gap and 16 overlap by 4. The row begins and ends where the row of 13 does. The sprites 14-16 are in the DLL and go into the game's draw list as one more pair.
- **Gallery.** "Next officer" on the pages went through a flat list of 41 with the page masks behind it. From the third added officer on both are ours. Added officers have the viewer, menu, weapons and skills, not the story and the voices.
- **Too many:** a 17th officer in a kingdom, or the 53rd in all, stays out of the lists. He is active, his record is kept, `FUN_00423490` says "no kingdom", and the log says "no place left in the officer lists".

**Test** (`tests/slot42_lists_test.inc`, part of `slot42_test`): the game's own code for opening, buttons, strip and gallery runs on made-up screens. Every kingdom and every place with left, right, kingdom change, choose, outfit and information; each officer as the first of two players; rows of 1 to 16 officers through locks; the drawing of rows of 14, 15 and 16 against the game's own drawing of 13 of the same faces, frame by frame (opening, moving, kingdom change, closing). With 16 made-up officers also a 17th in a row and the 53rd.

### 56 officers: a way [not built]

The author's full list is 53: Wei 13 (Cai Wenji), Wu 14, Shu 12, Other 14. No row is longer than 16, so rows and drawing are done. Only the 52 cells are short, in three places (officer select, viewer, strip).

1. **Cells in the DLL.** Three arrays of 4 x 16 numbers. Every reader takes the value of `RowStart`, multiplies it by 4 and adds it to an address inside the screen. So `RowStart` can return `(address of our cells - address of the screen's cells) / 4 + start of the row`; the sum is right modulo 2^32, also above 2 GB. Both addresses are multiples of 4. This needs one constant per kind of screen and no new hook for the readers.
2. **Writers.** `SelectRows` and `GalleryRows` are ours and write to the array. In the strip the store at 0x55C805 already goes through the row start (`Hook_STRIPFILL`).
3. **`MakeLists`**: the limit 52 becomes 64.
4. **Everything else for officers 53-56** (guests 12-15): `kMaxGuests` is 16, so 57 officers fit. Officers 49 and up go to `save_guests2.dat`; that code is tested, but never ran in the game. Seven or more own portraits need a second texture in `charasel_e.lzp`; the row of `kGuestTable` names the texture already.

| Risk | Why | How to check |
|---|---|---|
| low-medium | An index that leaves the screen object: a reader that is not on the list of 18 would read a wrong cell. All known ones are found by the multiplication by 13 | fill the screen's own 52 cells with a number that does not exist; the list test must never see it |
| low | Two strips at the same time would share the array. Officer select and gallery are not open together, but this was only read in the code | the array can be tied to the strip's address |
| low | Something that saves or copies the screen object together with its cells | not searched for: look for it first |

If a kingdom ever needs more than 16: 17 faces would be 33 units apart and overlap by 6. `kLongRow` and the number of extra sprites are the only two values. More than about 18 needs a second page.

### Tests

- `tests/slot42_test.cpp` with `slot42_guests_test.inc`: Meng Huo off and on x Orochi off and on, missing and damaged files, all battles, interim saves, copies of real save files. It also runs above 2 GB (`/BASE:0x90000000`) and with 16 officers (`/DDW6OV_TEST_GUESTS`).
- `test_orochi_test.cpp` and `test_orochi_weapon_test.cpp`: set 66 plays like Lu Bu's set with the same file.
- `extra_outfits_test.cpp`: without added officers, with Meng Huo, with all four.
- With both new settings off, the changed exe is the same as without this code: compared byte by byte for 13 mixes of settings, below and above 2 GB.

### Open

- **Everything in the game itself:** select screen, a battle to its result, save and restart, the interim save, two players, pictures, scenarios 32 and 43.
- The battle log in an interim save (64 lines) and its raw event block keep the numbers of the moment. After a changed setting a line can name another officer.
- An older version that resumes a new interim save without added players shows Yi Ji as Meng Huo.
- With both settings off, a hidden interim save is lost as soon as the game saves.
- Gallery and Challenge mode are tested offline only. Dictionary and camp submenu were not checked.
