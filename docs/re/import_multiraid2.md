# Strikeforce evolution outfits, and new characters from Multi Raid 2 and Warriors Orochi

Study of 2026-12-24. The moves, bodies and weapons of Jiang Wei and Da Qiao are built since: `new_characters.md`. Sections 7, 11 and 12 were corrected on 2026-12-25 with what was found there. Nothing of the new characters has run in the game.

**Since 2026-12-26 the evolved outfits come from Warriors Orochi 3 Ultimate** (`import_wo3u_outfits.md`), which has all of them in twice the detail. The Strikeforce disc, sections 2 and 3 here, is the second source for players without that game.

Marks: **[high]** = read in the files, or measured. **[med]** = inferred from several facts. **[low]** = a guess.

Words: **SF1** = Dynasty Warriors: Strikeforce, PS3 Europe. **MR2** = Shin Sangoku Musou Multi Raid 2, PSP Japan ("Strikeforce 2"). **WOZ** = Musou Orochi Z (PC). **WO2** = Warriors Orochi 2 (Xbox 360, USA). **WO3U** = Warriors Orochi 3 Ultimate Definitive Edition (Steam). **Evolved body** = the Fury form of Strikeforce. **String** = the chain of square attacks. **C1-C6** = the triangle attack after 0-5 square hits. **Set** = one container with all moves of a weapon type or character. **Loop** = a group of square hits that can be repeated, which the DW6 endless rank needs. **Join** = the mean joint angle between one hit at its cut frame and the first pose of the next. Small is good.

Dropped by the author: Xiang Yu, King Mu, Beauty Yu, Xi Wangmu / Huang Quan, Shi Huangdi.

## 1. Result

- **Evolution outfits: yes, for all 41 DW6 officers and Meng Huo, from SF1 alone.** Each has one evolved body and four colours. [high]
- **The bodies fit almost for free.** The SF1 skeleton is the DW6 skeleton with other joint numbers. All 67 shared joints have the same rest pose. The normal SF1 bodies are the DW6 PC bodies with fewer vertices. [high]
- **The converter is moderate:** renumber the joints (mesh, swinging parts, collision shapes), read a slightly different texture header, correct one mesh group field. Bodies with extra joints for hair and ornaments need more. Xiahou Dun avoids nearly all of this. [high for the list, med for the size]
- **SF1 has no new ground moves for DW6.** 29 of its 32 player sets are the ground attacks of DW6 officers. New are the jump attacks of all sets and three whole sets. [high]
- **MR2 has the same sets again**, plus 13 new ones and 4 for the bosses. Eight of these are taken from Warriors Orochi characters, in a shorter form. [high]
- **We can do without the MR2 disc.** For every wanted character except Cai Wenji, Warriors Orochi has a longer moveset: 8-9 hits or more and triangle attacks after the square hits, against 6 hits (one set: 9) and none in MR2. For Jiang Wei and Da Qiao these are different motions, not a longer copy. [high]
- **The one exception is Cai Wenji** with her erhu, which only MR2 has. WO3U has her with a harp, complete and proven (section 7). [high]
- **No tree was found in MR2, but it is not proven that there is none** (section 6).
- **First goal:** Xiahou Dun's evolved body as an extra outfit (section 4).

## 2. SF1 bodies

Archive read with `tools/ps3/empires.py`, unchanged, 6,744 entries. The program file is encrypted and was left alone.

`python -I tools/ps3/strikeforce.py list <iso>` prints every body with its textures, joints, triangles and sizes. It converts all 84 without an error.

**Numbers:** officer k (0-41): normal body `1258 + 10k`, its textures `+1` to `+4`. Evolved body `1263 + 10k`, its textures `+1` to `+4`.

### 2.1 Officer table

"Extra" = accessory joints beyond the 67 shared ones. "256" = the body also uses the second, 256x512 texture. All main textures are 512x1024 DXT5, as in DW6. Identity comes from the skeleton size and from a drawn picture of every body. [high]

| Officer | k | Evolved body | Triangles | Extra | 256 | To watch |
|---|---|---|---|---|---|---|
| Xiahou Dun | 0 | 1263 | 5,987 | 0 | – | **simplest, first test** |
| Dian Wei | 1 | 1273 | 4,617 | 4 | – | |
| Sima Yi | 2 | 1283 | 5,286 | 0 | yes | much cloth |
| Zhang Liao | 3 | 1293 | 5,898 | 5 | yes | floating halo |
| Cao Cao | 4 | 1303 | 5,114 | 0 | yes | |
| Xu Zhu | 5 | 1313 | 5,798 | 3 | yes | |
| Xiahou Yuan | 6 | 1323 | 5,254 | 0 | – | |
| Xu Huang | 7 | 1333 | 5,750 | 4 | – | |
| Zhang He (PS2 officer) | 8 | 1343 | 5,473 | 1 | yes | |
| Cao Ren | 9 | 1353 | 5,210 | 7 | – | wing blades |
| Cao Pi (PS2 officer) | 10 | 1363 | 5,471 | 4 | yes | |
| Zhen Ji | 11 | 1373 | 5,918 | 3 | – | |
| Zhou Yu | 12 | 1383 | 5,726 | 0 | yes | |
| Lu Xun | 13 | 1393 | 5,406 | 0 | – | |
| Sun Shang Xiang | 14 | 1403 | 5,865 | 0 | – | |
| Gan Ning | 15 | 1413 | 5,771 | 5 | – | |
| Sun Jian | 16 | 1423 | 5,940 | 0 | yes | |
| Taishi Ci (PS2 officer) | 17 | 1433 | 5,898 | 3 | – | |
| Lu Meng | 18 | 1443 | 5,914 | 0 | – | floating ring |
| Huang Gai | 19 | 1453 | 5,724 | 0 | – | joints up to 1.9 units off DW6 |
| Zhou Tai | 20 | 1463 | 6,000 | 4 | yes | |
| Ling Tong (PS2 officer) | 21 | 1473 | 5,885 | 9 | – | 0.4 units off. His *normal* body (1468) has another rest pose: do not use it |
| Sun Ce | 22 | 1483 | 5,847 | 5 | yes | |
| Sun Quan | 23 | 1493 | 5,762 | 0 | yes | |
| Xiao Qiao | 24 | 1503 | 5,920 | 0 | yes | wings |
| Zhao Yun | 25 | 1513 | 6,231 | 0 | yes | |
| Guan Yu | 26 | 1523 | 5,933 | 0 | – | |
| Zhang Fei | 27 | 1533 | 5,927 | 0 | – | |
| Zhuge Liang | 28 | 1543 | 5,620 | 17 | – | most extra joints |
| Liu Bei | 29 | 1553 | 5,534 | 0 | yes | |
| Ma Chao (PS2 officer) | 30 | 1563 | 5,885 | 0 | yes | |
| Huang Zhong | 31 | 1573 | 6,043 | 0 | yes | |
| Wei Yan | 32 | 1583 | 5,920 | 10 | – | |
| Guan Ping | 33 | 1593 | 5,834 | 0 | – | |
| Pang Tong | 34 | 1603 | 5,207 | 0 | yes | wings |
| Yue Ying (PS2 officer) | 35 | 1613 | 5,914 | 0 | – | |
| Diao Chan | 36 | 1623 | 5,560 | 0 | – | translucent body; 0.2 units off |
| Lu Bu | 37 | 1633 | 5,946 | 12 | yes | 0.8 units, 2° off |
| Dong Zhuo | 38 | 1643 | 4,737 | 15 | – | |
| Yuan Shao | 39 | 1653 | 5,402 | 0 | yes | rays |
| Zhang Jiao | 40 | 1663 | 5,748 | 0 | yes | |
| Meng Huo (our officer 41) | 41 | 1673 | 6,140 | 6 | – | not compared: no stock PC body. Compare with his Empires body first |

The table includes the six PS2 officers. 24 of the 42 have no extra joints at all.

Stock Lu Bu has 7,868 triangles, so an evolved body looks slightly coarser up close. Entry 1678 is an extra noble on Cao Cao's skeleton (not identified). Generals follow from 1679.

### 2.2 Skeleton [high]

SF1 joint → DW6 PC joint. The deviation is 0.0 units and 0° for 41 officers, apart from the cases named above.

`0-2 same, 3/4→5/6, 5/6→11/12, 7/8→15/16, 9/10→17/18, 11→19, 12→20, 13→21, 14→22, 15/16→23/24, 17/18→25/26, 19/20→31/32, 21/22→39/40, 23-34→43-54, 35-52→55-72, 53/54→41/42 (weapon), 55/56→9/10, 57/58→29/30, 59/60→35/36, 61/62→13/14, 63/64→37/38, 65/66→95/96`

- **For skin weights** use 3/4→7/8, 17/18→27/28, 19/20→33/34. DW6 has two joints at each of these places and its skin hangs on the second one.
- 65/66 (shoulder armour) sit 9-11 units from the DW6 joints 95/96, with the same rotation. SF1's positions must be kept for them.
- SF1 lacks the face joints (73-88). A DW6 clip simply does not move these.
- 88-99 % of the vertices of the normal SF1 bodies lie exactly on vertices of the DW6 PC body.
- Test: stock DW6 clips on the normal SF1 bodies through this map. The skin differs from the stock body by 0.0 units (median). Evolved bodies of Xiahou Dun, Zhang Liao, Lu Bu, Zhao Yun and Taishi Ci were drawn in an idle and an attack pose and look right.

### 2.3 What `tools/ps3/g1m_ps3.py` does with them

| Part | State |
|---|---|
| Body (`G1M_0034`) | all 85 convert unchanged. Palettes ≤ 32, joints ≤ 84, vertex sizes all known from stock bodies. [high] |
| Joint numbers | **not changed by the tool.** Palettes and skeleton keep the SF1 numbers, so the body cannot be used yet. [high] |
| Textures (`G1TG0060`) | **the tool stops** with "Unsupported G1T ext_flag=0x1". Each texture header has 12 extra bytes. `strikeforce.py` reads them. The pixels are plain DXT5. [high] |
| Mesh group type (0x10009) | stock PC files store 1 (cloth) and 2. The tool writes 0x10000 and 0x20000, because the source holds two 16-bit values. PS3 Empires files have the same source layout. SF1 also calls the cloth group `STD-C`, where stock and Empires say `CSTD`. Effect in the game unknown. **Correct it before the first test.** [high for the values, med that it matters] |
| Detail levels | SF1 bodies have one. All 41 stock bodies have two. The engine has a "highest level" byte that is 0 for single models (`draw_distance.md`), so one should work. [med] |
| Cloth (`ONUN` type 1) | converted. A cloth is pinned to joints through a palette of the mesh, so step 2 of section 3 covers it: stock Xiahou Dun uses the joints 2, 3, 4, 7, 8, the SF1 body the matching 2, 3, 4. The first word is 2 in both and is probably a joint too. His normal SF1 cloth is the stock one with fewer pins. Not seen in motion. [high for the palette, med for the first word] |
| Swinging parts (`ONUN` type 2) | the first word is a joint in SF1 numbers: 14 (head) for Zhen Ji and Lu Bu. It must become 22. [med] |
| Collision shapes (`LLOC`) | also hold joint numbers. The cloth refers to these shapes. The exact fields were not worked out. [med] |

### 2.4 Wings, halos, auras and weapons

- Wings, halos, rings, horns, flames and ice spikes are **mesh** in the body. They come along with no extra work. [high]
- Glowing particles are not in the body. Where they exist in SF1, they are effects or a shader (2.5).
- Diao Chan's evolved body is translucent. Check its draw order in the game.
- **No separate evolved weapon was found.** The MR2 names have an evolved "Z" variant for bodies, but none for weapons. The SF1 weapon entries have no names and were not sorted. [med]

### 2.5 How SF1 draws the glow of the fury state

Read from the disc files only. The program (EBOOT) is encrypted and stays closed, so no file proves which effect or shader the fury state uses.

- **Edge glow by a shader** [high that it exists, likely that this is the fury glow]. Entries 5241-5260 are the shader library (`KSHL0114`). Two pairs draw a body with a rim term: `STD-Ri` / `STD-CRi` (cloth), and `MRRIM` / `MRRIM-C`. All have the skin matrices, the eye position `vEye` and one colour `cRim`, and give the rim colour from the vertex to the pixel program. No model on the disc asks for them: all 827 entries with models name only `STD`, `STD-C`, `SHADOW` and the stage shaders. So the program puts them on a body when it wants the glow. The evolved bodies have no second, larger mesh.
- **Effects.** Entry 5054 = 201 common effects. Entries 5055-5097 = one burst per officer in his own colour (Zhao Yun: blue, with a dragon picture), not a loop; probably the moment of the change [guess]. Entry 5055 + the number in the table of 2.1 is the officer's [high: the colours fit]; `evolved_glow.md` §3 has colours made from them. Entry 5235 = 71 textures. The converter for DW6 effects also reads these (version 0018), and they run in the PC game's own effect code offline.
- **No looping flames on the body were proven.** Effects 90, 132 (flame curtains) and 111 (a ring of flames) loop and look right, but 90 and 132 are flat and lie on their side, as the projectile fronts 240-251 of DW6 do, and 88-157 come in pairs of a white and a red version. They are probably attacks [likely].
- **For DW6:** `evolved_aura` 2 draws a cloud and a bright edge around the player's body with our own shader (`evolved_glow.md`).

## 3. The converter

Recommended way: **keep the skeleton of the officer's own stock PC body and replace only the mesh.** Clips, weapon grip and hit points then stay stock.

1. Convert the body with `g1m_ps3.py`.
2. Renumber the palette joints with the weight map (section 2.2), and the joints of swinging parts and collision shapes.
3. Extra joints (67 and up): first version = bind each to its nearest shared parent, so the part is stiff. Second version = add them as an accessory layer, as stock bodies do, with their cloth or swing data.
4. Shoulder joints 65/66: move the skin by the difference in rest position, or add them as extra joints.
5. Fix the mesh group type. Copy the single detail level twice only if one is refused.
6. Write the texture pair in the stock layout.

It must run on the player's own SF1 disc. We ship no converted file.

### 3.1 Built: `tools/strikeforce/sf_outfit.py` (2026-12-24)

`python -I tools/strikeforce/sf_outfit.py make <iso> <body entry> <DW6 body .g1m> <out folder> [--colour 1-4] [--hair head|neck|chest]`, then `check`.

- It writes with the writer of `tools/dw8/dw8_outfit.py` (stock skeleton, two detail levels plus shadow groups) and adds the second texture page, the shading values and the vertex colours of the source.
- **40 of the 41 officers with a stock slot convert** (colour 1). All pass the checks, the rules of `src/game/outfit_files.cpp` and the game's own loader run offline. Zhao Yun's was handed over for a test in the game; nothing of this has been confirmed there yet.
- **Zhang He (1343) does not yet:** his stock skeleton has 127 base joints instead of 128. For his DW8 look `whole` in `tools/dw8/dw8_outfit.py` puts the missing joint 81 in, and that body passes all checks (import_dw8_outfits.md, 18.8). `sf_outfit.py` does not call it yet.
- **Loose parts are stiff here;** 3.3 has the version that moves. Cloth and swinging parts (hair, plumes, tails, bells) keep their rest shape on the joint they hang from. Joints 67 and up go to their nearest shared parent: head, hip, thigh or belly. The vertices of a swinging part are in the space of the joint in the second word of its palette. Its record names the joint it hangs from, which differs for Gan Ning's five bells and Dong Zhuo's third part.
- **Hair:** the head turns far against the chest in the stance. Hair stays with the head, or goes over to the neck or the chest below it. The neck is used for Cao Ren, Gan Ning, Lu Meng, Wei Yan and Diao Chan, the chest for Cao Pi, Ling Tong and Sun Ce (`HAIR`; `--hair` overrides it). It was chosen from the points inside the body and the change of the distance to it, in the officer's own stance, run and three attacks. The others stay with the head: no clear winner, or worse pictures (the chest breaks Lu Bu's plumes, the neck pulls Guan Yu's beard aside). Still visible: Zhuge Liang's chin beard sinks in about half way, Ling Tong's hair about a fifth.
- **Shoulder plates** (65/66, used by Xu Huang, Cao Ren, Taishi Ci, Ma Chao and Yuan Shao) go to 95/96, which stock Taishi Ci and Yuan Shao use for theirs. They keep their Strikeforce place.
- Lowest points, standing and running, in the officer's own moves, against the stock body without its cloth: within 5 units, except Wei Yan (22 lower, standing), Xiahou Dun (10), Lu Bu (9), Ma Chao and Zhang Jiao (8) and Dong Zhuo (12, in the run). In kneeling poses long stiff skirts and capes go deep through the ground, up to 138 units for Pang Tong and 122 for Lu Bu and Zhang Jiao.

**Moving parts to restore later** (number of cloths / swinging parts; no entry = nothing moves in Strikeforce either):

| Only cloth | Cloth and swinging parts | Only swinging parts |
|---|---|---|
| Xiahou Dun 1, Sima Yi 5, Cao Cao 1, Xiahou Yuan 1, Zhou Yu 2, Lu Xun 2, Sun Shang Xiang 1, Sun Jian 2, Lu Meng 2, Huang Gai 1, Guan Yu 2, Liu Bei 1, Ma Chao 1, Huang Zhong 1, Guan Ping 2, Pang Tong 2, Yue Ying 1, Diao Chan 1, Yuan Shao 1, Zhang Jiao 3 | Zhang Liao 1/1, Xu Zhu 1/1, Xu Huang 1/1, Zhang He 2/1, Cao Pi 3/1, Gan Ning 2/5, Zhou Tai 1/1, Ling Tong 1/3, Sun Ce 1/1, Zhuge Liang 3/4 | Dian Wei 1, Cao Ren 1, Zhen Ji 1, Taishi Ci 1, Wei Yan 2, Lu Bu 2, Dong Zhuo 3 |

Nothing moves on Zhao Yun, Sun Quan, Xiao Qiao and Zhang Fei.

### 3.2 Evolved faces and colours

| What | SF1 entries | Size |
|---|---|---|
| Dialogue faces | 22: 88 pictures, the first 42 in the officer order of 2.1 | 256x128, used about 120x68 |
| **Evolved faces** | 47 (48 and 49 hold the same): textures 14-55, same order | 256x256 with a soft round edge |
| Normal bust | 4600 + k | 512x512 |
| Normal and evolved full figure | 4727 + k and 4769 + k | 1024x1024 |

- **No evolved face is in the dialogue bank.** The evolved faces share a bank with "Victory", "Defeat", "Spoils", "Results" and lightning pictures. [high] Where the game shows them is decided by the encrypted program and is not known.
- DW6's dialogue faces are cells of 256x128 in `station_e.lzp` 30, one per officer, the same drawings at twice the size. `FUN_00570e40` draws them. Four cells are left (60-63, 61 is Meng Huo's), so 42 evolved faces need a sheet of their own.
- **Colours:** the normal SF1 textures 1 and 2 are DW6's outfits 1 and 2, for all 17 officers compared. [high] The evolved textures have the same numbering, and their hues follow it more often than chance: 81 of 168 match the same number best, 42 would be chance. So outfit 1 gives evolved colour 1, outfit 2 gives evolved colour 2. [med: the choice itself is in the program]

### 3.3 Capes, robes and hair that move: `tools/strikeforce/sf_moving.py` (2026-12-25)

`python -I tools/strikeforce/sf_moving.py make <iso> <body entry> <DW6 body .g1m> <out folder> [--colour 1-4] [--settings source|stock|usual]`, then `check`. Built first for three officers, `extracted/tests/outfits_sf_moving/<04|13|14>/8`, then for all 37 with moving parts, `extracted/tests/outfits_sf_moving_all/<officer>/8`. The table of all officers is in import_dw8_outfits.md, 18.9.

- **The records are DW6's own.** In the converted bodies `ONUN` and `LLOC` have the layout of import_dw8_outfits.md, 18.2. [high] Points, links, settings (gravity, drag, stiffness) and collision shapes stay as Strikeforce has them, except Liu Bei's settings, see below. Joints get their DW6 numbers and places. All shape groups of the three have id 1, so they count all the time.
- **Reused:** `moving.py` (nets, strings, checks) and the writer of `dw8_outfit.py`. The stiff draws, pages, lights and vertex colours come from `sf_outfit.py`. The output is the same with its new version (40cce22).
- **At most 40 points per cloth.** The capes of Cao Cao and Liu Bei have 7 x 8 = 56 and become 6 x 6 = 36 through the same surface. In the rest pose, on a cape about 166 units long, Cao Cao's moves by 0.14 units (median), at most 0.8. Liu Bei's by 0.14 to 0.20, one tip at the lower end by 5.9. Zhuge Liang's nets have 20, 20 and 40 points and stay as they are.
- **Faces are those of the source.** Strikeforce draws a front and a back, a little apart along the normal. The game shows officers' cloth from one side only (`FUN_00504A40`), and two layers that face the same way at the same depth flicker.

| Officer | Moves | Same place, same facing: stiff before 40cce22 / moving / stock | Longest stretch: stance, run, attacks, fall and jump | The stock body's capes and robes | Memory for cloth and hair, KB; stock |
|---|---|---|---|---|---|
| Cao Cao (1303) | cape | 108 of 312 / 0 / 0 | 1.00, 1.02, 1.21, 1.71 | 1.00, 1.01, 1.48, 1.52 | 69.9; 73.1 |
| Liu Bei (1553) | cape | 56 of 212 / 0 / 0 | 1.00, 1.00, 1.30, 1.32 | 1.14, 1.80, 2.37, 1.98 | 71.6; 77.1 |
| Zhuge Liang (1543) | both sleeves, back hair, two side locks, two small strings on the head | 336 of 1,028 / 0 / 0 | 1.20, 1.26, 1.99, 2.32 (cloths) | 1.23, 1.12, 1.66, 1.98 | 82.5; 80.0 |

Run with the game's own cloth code (import_dw8_outfits.md, 18.5) in the officer's own moves: 1,078, 969 and 1,168 frames at 60 pictures a second and half as many at 30, no invalid number. They pass `check`, the file check with the rule for fixed vertices (77614db) and the game's loader. [high]

- The largest single values are short: Zhuge Liang's two small strings reach 2.4 and 2.7 in five frames, and at 30 pictures a second one reaches 6.3 for three frames while falling. Stock strings of the same officer reach 2.3.
- **Liu Bei has the settings of his own stock cape** (`--settings stock`, his entry in `SETTINGS`). Strikeforce's are soft (stiffness 1, stock 15 and 10): the cape was stretched over 1.5 times in 130 of 969 frames, reached 1.99, and crumpled at the chest in attacks. With the stock settings no frame is over 1.5 (his stock cape: 5 frames), and the cape stays at his back more often. For the other two the stock settings change little: Cao Cao 1 frame over 1.5 either way; Zhuge Liang's sleeves 32 and 50 frames instead of 52 and 79 of 1,168, with the same highest value. Cao Cao keeps Strikeforce's; Zhuge Liang has new ones since the comparison below.
- At 30 pictures a second Cao Cao's cape reaches 2.19 in one frame, 1.76 with the stock settings. The others stay near their values at 60.
- **Holes:** where only the inside of a cloth face is seen and nothing lies within 2 units behind it. In 32 pictures each: Cao Cao and Zhuge Liang 0 %, Liu Bei 1 pixel, stock Zhuge Liang 0.03 %.
- **The stiff sleeves come off the arm.** The author saw it on Zhuge Liang's right side. Strikeforce pins the first row of a sleeve to the upper arm, elbow and forearm with weights; `sf_outfit.py` hangs the whole sleeve on one joint. So the seam stands off the arm: in his stance 14.9 units on the right and 7.0 on the left, in attacks up to 32. No joint is wrong and left and right are not mixed up. The same happens to Pang Tong (middle 43.5, highest 51), Cao Pi (39.6, 47), Zhang Jiao (30.1, 36), Zhou Yu's cape (22.0, 51), Sima Yi (8.2, 18) and, at capes and hip cloths, to nine others (middle 3 to 11: Huang Zhong, Xu Zhu, Zhou Tai, Sun Ce, Lu Xun, Huang Gai, Xiahou Yuan, Zhang He, Cao Cao). Yuan Shao does not have it. In the moving bodies the seam has the weights of the source and the gap is 0.00 in every frame. [high] The one exception, 3.7 units at Cao Cao's cape, is points that hang freely and only touch the body at rest.
- **Three kinds of settings compared for every cloth** (frames stretched over 1.5 times; links between two fixed points left out): Strikeforce's, those of the officer's stock cloth on the same joint, and those of `moving.CLOTHS`, with which the author liked the DW8 looks. For sleeves, capes and hair the last are best nearly everywhere: Zhuge Liang's sleeves 52 and 79 frames, stock 32 and 50, usual 3 and 2; Zhang Jiao's 108 and 118, 60 and 109, 0 and 2; Guan Yu's hair 209, 163, 11. For cloth at the hip Strikeforce's stay. `SETTINGS` has the exceptions.
- **Yuan Shao's cape** is given one group of 61 shapes, down to the fingers. In DW6's stance it threw the cape over his chest, with all three settings, also when only the shapes of the trunk were left. With the six shapes of his stock cape it hangs behind him and no frame is over 1.5 (`STOCK_SHAPES`).
- **Seen in the game by the author:** the moving capes of Cao Cao and Liu Bei both work well, no fault seen. **Not verified:** the other 35 were not seen in the game with moving cloth. Riding and cutscenes were not run. That the settings mean the same in both games is concluded from the same layout; Liu Bei shows that they do not always suit DW6's moves. [med]

**Seams of all 41 evolved looks.** Places where a cloth or string is fixed to the body in the source, and how far the two sides part in stance, run, attacks, fall and jump (every second frame): highest, and in brackets the middle of the highest per frame, in units. An officer is about 180 units tall. "Layers" = share of the pixels where two layers that face the same way lie at one depth. [high for the numbers]

| Officer | Hangs loose in the stiff file | Largest gap, stiff | Moving | Layers at one depth, % | Verdict |
|---|---|---|---|---|---|
| 00 Xiahou Dun | nothing | 0.0 (0.0) | 0.0 | 0.11 | good |
| 01 Dian Wei | nothing | 0.0 (0.0) | 0.0 | 0.06 | good |
| 02 Sima Yi | both sleeves | 18.1 (8.3) | 0.0 | 0.04 | good |
| 03 Zhang Liao | hip cloth | 2.0 (1.4) | 0.0 | 0.08 | good |
| 04 Cao Cao | cape | 9.8 (3.0) | 3.7 | 0.02 | good |
| 05 Zhou Yu | cape | 52.8 (21.9) | 0.0 | 0.03 | good |
| 06 Lu Xun | hip cloth | 19.8 (6.7) | 0.0 | 0.05 | good |
| 07 Sun Shang Xiang | cloth at the back | 1.1 (0.8) | 0.0 | 0.12 | good |
| 08 Gan Ning | ends of the bell cords | 10.5 (1.5) | 0.2 | 0.06 | good |
| 09 Sun Jian | cape | 7.8 (2.1) | 0.0 | 0.09 | good |
| 10 Zhao Yun | no loose parts | – | – | 0.06 | stays stiff |
| 11 Guan Yu | nothing | 0.0 (0.0) | 0.0 | 0.03 | good |
| 12 Zhang Fei | no loose parts | – | – | 0.09 | stays stiff |
| 13 Zhuge Liang | both sleeves | 33.1 (15.8) | 0.0 | 0.08 | good |
| 14 Liu Bei | cape | 1.4 (0.6) | 0.0 | 0.07 | good |
| 15 Diao Chan | nothing | 0.0 (0.0) | 0.0 | 0.13 | good |
| 16 Lu Bu | nothing | 0.0 (0.0) | 0.0 | 0.04 | good |
| 17 Xu Zhu | cloth at the left shoulder | 19.5 (9.8) | 0.0 | 0.05 | good |
| 18 Xiahou Yuan | back hair | 6.9 (4.5) | 0.0 | 0.11 | good |
| 19 Xu Huang | nothing | 0.0 (0.0) | 0.0 | 0.04 | good |
| 20 Zhang He | both wings | 7.6 (3.6) | 0.0 | 0.01 | good |
| 21 Cao Ren | nothing | 0.0 (0.0) | 0.0 | 0.18 | good |
| 22 Cao Pi | both sleeves, back hair | 47.1 (39.8) | 0.0 | 0.12 | good |
| 23 Taishi Ci | nothing | 0.0 (0.0) | 0.0 | 0.08 | good |
| 24 Lu Meng | hair | 0.4 (0.2) | 0.0 | 0.02 | good |
| 25 Huang Gai | hip cloth | 14.8 (5.4) | 0.0 | 0.11 | good |
| 26 Zhou Tai | hip cloth | 17.9 (8.3) | 0.0 | 0.02 | good |
| 27 Ling Tong | strings on the head | 0.3 (0.1) | 0.0 | 0.01 | good |
| 28 Sun Ce | cape | 14.2 (6.9) | 0.2 | 0.04 | good |
| 29 Sun Quan | no loose parts | – | – | 0.08 | stays stiff |
| 30 Ma Chao | hip cloth | 0.9 (0.4) | 0.0 | 0.02 | good |
| 31 Huang Zhong | back hair | 18.7 (11.1) | 0.0 | 0.12 | good |
| 32 Wei Yan | strings on the head | 2.3 (0.8) | 0.0 | 0.08 | good |
| 33 Guan Ping | nothing | 0.0 (0.0) | 0.0 | 0.06 | good |
| 34 Pang Tong | both sleeves | 51.1 (43.4) | 0.0 | 0.10 | good |
| 35 Dong Zhuo | nothing | 0.0 (0.0) | 0.0 | 0.04 | good |
| 36 Yuan Shao | nothing | 0.0 (0.0) | 0.0 | 0.05 | good |
| 37 Zhang Jiao | both sleeves | 35.9 (30.2) | 0.0 | 0.01 | good |
| 38 Zhen Ji | nothing | 0.0 (0.0) | 0.0 | 0.17 | good |
| 39 Xiao Qiao | no loose parts | – | – | 0.02 | stays stiff |
| 40 Yue Ying | nothing | 0.0 (0.0) | 0.0 | 0.05 | good |

- **Cao Cao's 3.7** is the source's own: at one place of his cape's edge two of the four vertices hang wholly from the chest, the other two and the body half from the shoulder.
- **Gan Ning's bell cords:** the bells swing from the chest, but the ends of the cords follow the hip (80 %) and the chest (20 %). The first version put them wholly on the chest: 10.5 units off, as in the stiff file. Now a string vertex keeps every body joint it names, as in stock Sima Yi, Ling Tong, Yue Ying and the horses. Also changed by this: evolved Dong Zhuo (10 % at one ornament) and the moving DW8 looks of Xu Zhu and Lu Meng.
- **Body against body:** vertices of one place with different weights part too, in the stiff and the moving file alike, up to 70 units (Pang Tong, between the left and right knee), 29 (Ma Chao, between the thighs), 28 (Xiahou Dun, shoulder plate over the shoulder). They have these different weights in the source, and stock bodies do the same: 68 for Pang Tong and 25 for Ma Chao at the same spots, 72 for Sun Ce, 95 for Sun Jian. Pictures of the 16 highest (4.8 and more), each at its worst moment, show no tear. The four without loose parts are at most 5.1.
- **Zhang He:** two points of his hair had 5 % of the root joint, which no stock body uses, and were pulled 9.5 units away in moves that travel. `rootless` in `sf_moving.py` leaves the root out.

## 4. First goal: one evolved body as an extra outfit

**Xiahou Dun, body 1263, texture 1264.** No extra joints, exact skeleton, one texture, no swinging parts. His cloth is pinned through the palettes.

It fits the folder of `more_outfits.md` 7: `mods/outfits/<officer>/evolution/body.g1m + costume.g1t`.

Next: Zhao Yun (1513) and Taishi Ci (1433, one of the six PS2 officers, 3 extra joints). Then Lu Bu (1633, 12 extra joints), as the hard case.

## 5. Moves in SF1 and MR2

### 5.1 How they were compared [high]

For every clip, the turn of 15 body joints between four moments was measured and compared with all 4,578 clips of the DW6 PS2 officer sets, and with WOZ and WO3U. A copy differs by less than 1°, a different move by 6-20°.

### 5.2 SF1

Entries 3565-3596 = 32 player sets, one per weapon type. 3597-3610 = generals.

- **29 sets are DW6 officers:** string of 6 = the first six hits of the DW6 chain, and the strong attacks are DW6 clips as well. Examples: 3565 Sun Quan, 3566 Cao Cao, 3570 Ma Chao, 3576 Zhao Yun, 3579 Guan Yu, 3581 Lu Bu, 3583 Xiahou Dun.
- **New in all 32:** a jump string of 6 hits (one or two clips in turn) and three jump triangle attacks.
- **New as a whole:** 3589 (heavy and slow, 54-107 frames per hit), 3590 and 3594. Which weapon each belongs to was not established.
- **No triangle attack after a square hit.** So nothing here is a better moveset for Da Qiao, Jiang Wei or the others.

### 5.3 MR2

Containers 9183-9250 and 9317-9322. Entries 9251-9316 repeat the first group.

| Sets | What |
|---|---|
| 33 | the SF1 sets again (3589 twice), each hit about 5 frames shorter |
| 9195 / 9196 / 9219 | **Fu Xi / Nuwa / Sun Wukong**: 12-17 clips are WOZ clips. Hits 6 |
| 9240 | **Sanzang**: 16 clips are those of WO3U. Hits 6 |
| 9319 (9320) / 9321 / 9322 | **Orochi (Orochi X) / Kiyomori / Da Ji**: 18-22 clips are WOZ clips. Hits 6, hardly any triangle attack on the ground |
| 9193, 9194, 9202, 9234, 9237, 9243, 9246, 9249, 9250 | **new motions.** Da Qiao, Jiang Wei, Cai Wenji and the dropped characters must be among them. Hits 6; 9202 has 9 |

Which of the nine belongs to whom is **not proven**. 9249 and 9250 come again in the boss block as 9317 and 9318, so they are probably Shi Huangdi [low]. That leaves seven sets for Da Qiao, Jiang Wei, Cai Wenji and the four dropped players. 9202 is probably the double-edged spear, a candidate for Jiang Wei [low]. 9234, 9237, 9243 and 9246 stand next to Sanzang's set, so Cai Wenji and Da Qiao are likely there [low].

**Can MR2 clips be moved to DW6?** Yes. They have the format of the DW6 PS2 clips, which `tools/anim/ps2_to_g1a.py` already converts. MR2 → PS2 joint: `1→0, 2→1, 3→3, 4→2, 5→5, 6→4, 7→7, 8→6, 9→10, 10→11, 11→12, 12→13, 13→15, 14→14, 15→17, 16→16, 17→19, 18→18, 19→23, 20→22, 21/22→24/25`. With this map the shared clips agree to 0°. Left and right are swapped against the DW6 order. The feet (7/8) and the weapon joints (21/22) were set by name and not tested. [high for the rest]

## 6. The tree

**Not established. No sign of a tree per character was found.** [low that there is none]

- All 18,313 archive entries were searched for the usual words (skill, learn, level, strengthen, experience) in four codings. The only readable text is that of missions and lessons. The words for skill and learning do not occur. The menu text must be somewhere else, probably in the encrypted program file, which was left alone. [high for the search, med for the place]
- The lessons explain one common system: an awakening gauge. A quarter of it can be spent on an action, all of it starts the awakening, which lasts until the officer falls. [high]
- Entry 47 is a table of officer relations (53 rows). No table was recognised as a tree. A tree without text could have been missed. [med]
- The Japanese Wikipedia article names no tree and no growth per character.
- For the *first* Strikeforce, tip pages describe **Chi skills**: bought in the village, put into four slots (arms and legs). Orbs do the same for weapons. Neither belongs to one character. [med]

**Recommendation:** do not wait for it. New characters get a DW6 tree copied from the nearest officer, as planned for Tadakatsu and Orochi.

## 7. The wanted characters

### 7.1 Where the moves are

WO3U: moves = entry 6792 + n, second part 7115 + n, weapons 10151 + 4n, all in archive 000. The numbers n were found by comparing clips and cut frames with the named WOZ files.

| Character | WO3U n | String WO3U / WOZ | Triangle attacks | MR2 set | Best moves |
|---|---|---|---|---|---|
| Da Ji | 110 [high] | 9 / 9 | C1-C6 | 9322, 6 hits | WO3U |
| Kiyomori | 116 [high] | 8 / 8 | C1-C4 + follow-ups | 9321, 6 hits | WO3U |
| Sun Wukong | 112 [high] | 14 / 14 (three are 4-6 frames long) | C1-C4 and two late ones | 9219, 6 hits | WO3U |
| Fu Xi | 113 [high] | 9 / 9 | C1-C6 | 9195, 6 hits | WO3U |
| Nuwa | 114 [high] | 9 / 9 | C1-C6 | 9196, 6 hits | WO3U |
| Sanzang | 121 [high] | 9 / 9 (other clips, same timing) | C1-C6 | 9240, 6 hits | WO3U |
| Orochi / Orochi X | 109 / 118 [high] | 9 / 9 | C1-C4 | 9319 / 9320, 6 hits | WO3U (`import_orochi.md`) |
| Jiang Wei | **44** [high] | newer style, 6 hits / **9** | C1-C6 | open | **WOZ or WO2** |
| Da Qiao | **43** [high] | newer style, 6 hits (one large fan) / **9** (two fans) | C1-C6 | open | **WOZ or WO2** |
| Cai Wenji | **42** [high] | 6 / not in the game | after hits 1-5 | open | WO3U harp, or MR2 erhu |

42, 43 and 44 are proven by pictures: each body posed in its own moves with its own weapon. For 0-41 the number is that of DW6 and DW8.

All Dynasty Warriors officers of WO3U (n = 0-64) have newer sets with mostly 6 hits. None contains the old WOZ moves of Jiang Wei or Da Qiao. The WO2 disc has the same moves as WOZ for all of these (166-170 of 170 attack records equal).

### 7.2 Fit to the DW6 chain

Rules as in `import_orochi.md` 2-5: the chain grows with the rank, then loops.

**The repeat is built in.** In the 9-hit strings, hits 7 and 8 are hits 2 and 3 again, or 4 and 5 again. So the last hit before the repeat joins the first repeated hit exactly, and that group is the loop. [high for the joins, med that a loop of five fits the engine: stock loops have two hits, `import_orochi.md` 5 plans three]

| Character | Joins in the string | Loop | Join of the loop | Loop frames | Projectile rows, WOZ, at most |
|---|---|---|---|---|---|
| Jiang Wei (WOZ) | 5-13° (one joint up to 71°) | N4-N6 | 13° | 80 | 9 (his ground attacks: 2) |
| Da Qiao (WOZ) | 2-16° | N4-N6 | 3° | 66 | 10 (her ground attacks: 3) |
| Kiyomori | 1-6° | N5 repeated | 4.6° | 31 per hit | 20 |
| Da Ji | 0.1-0.3° | N2-N6 | 0.2° | 145 | 11 |
| Fu Xi | 0.2-2.6° | N2-N6 | 1.1° | 133 | 8 |
| Nuwa | 0.2° | N2-N6 | 0.2° | 90 | 9 |
| Sanzang | 2-4° | N2-N6 | 3.6° | 148 | 10 |
| Sun Wukong | 0-6° | N2-N10 | 5° | 140 | 18 |

The first two lines were measured again when the moves were built, at the real cut frames; the converter closes these joins to 0.6° at most. The other lines are from the first study.

The last column counts different projectile numbers in the attack records of WOZ. Some are shared effects, so the real need is lower. DW6 PC has only 3 free rows (229, 231, 234), so **projectiles are the limit for every one of them**, not the clips. For Jiang Wei and Da Qiao the exact list is in `new_characters.md` 6: four rows for their ground attacks.

### 7.3 Bodies, voice, text

| Source | Bodies | Voice and text |
|---|---|---|
| **DW8** | **best for Jiang Wei, Da Qiao and Cai Wenji**: 10,000-12,300 triangles, 1024x1024, four to seven looks each | voices found, language not known; English text |
| WO3U | best for the mystics: 13,300-16,400 triangles, 512x1024. Entries below | Japanese voices, English text |
| WOZ | 3,900-4,400 triangles. Jiang Wei 201, Da Qiao 245, Da Ji 293, Wukong 301, Fu Xi 305, Nuwa 309, Kiyomori 317, Sanzang 513 | Japanese |
| WO2 USA disc | same class as WOZ | English voices [med]; the codec (XMA) has no decoder in our tools. No Sanzang |
| MR2 | about 650 triangles: not usable | Japanese |

WO3U, all in archive 000 [high]:

| Character | n | Bodies | Triangles | First texture |
|---|---|---|---|---|
| Cai Wenji | 42 | 7922 | 11,563 | 8370 |
| Da Qiao | 43 | 7923-7925 | 9,877; 10,313; 9,771 | 8372 |
| Jiang Wei | 44 | 7926-7928 | 9,532; 9,142; 8,443 | 8376 |
| Da Ji | 110 | 8044-8046 | 16,410 | 8598 |
| Sun Wukong | 112 | 8050-8052 | 13,290 | 8606 |
| Fu Xi | 113 | 8053-8055 | 14,213 | 8610 |
| Nuwa | 114 | 8056-8058 | 15,087 | 8614 |
| Kiyomori | 116 | 8062-8064 | 15,313 | 8622 |
| Orochi X | 118 | 8068-8069 | 14,661 | 8630 |
| Sanzang | 121 | 8071-8072 | 13,417 | 8636 |

DW8: Cai Wenji base:838-840, Da Qiao base:841-843 and packs 941-944, Jiang Wei base:844-847 and packs 957-960. Pictures side by side: `extracted/tests/newchars/part1/`.

Weapon types: Jiang Wei and Da Qiao fight on foot with their own long or paired weapons; Sun Wukong staff, Sanzang sleeves, Fu Xi great sword, Nuwa rapier, Cai Wenji erhu (MR2) or harp (WO3U). Taken from model names and web pages. [med]

### 7.4 Order

1. **Jiang Wei** and 2. **Da Qiao**: files built, `new_characters.md`.
3. **Fu Xi**: everything from WO3U, fewest projectiles, a sword user.

Then Nuwa, Cai Wenji, Sanzang and Sun Wukong. Da Ji, Kiyomori and Orochi X suit bosses and come later.

## 8. Cost of many officers

`import_orochi.md` 8 lists the engine limits. Seen for ten officers instead of two:

| Solved once | Grows with each officer |
|---|---|
| guest table instead of single constants; officer count | body, weapon and texture conversion (tool time, little work once it runs) |
| private archive ids for models, motion sets and voices | chain design and tuning of hits, about 60 attack records |
| second projectile table per motion set | projectiles and effects, by hand |
| voice bank per officer | names, texts, about 48 voice lines |
| select screen with a second page or a longer list; second portrait texture | portrait, name plate, map face |
| `save_guests.dat` has 8 records (41-48): 7 left | an 8th new officer needs a longer file |

| Tier | Officers | Needs |
|---|---|---|
| A | Tadakatsu, Orochi | the existing plan |
| B | up to 7 new in total | all of the left column except a longer save file |
| C | more than 7 | longer save file, and new unit rows for enemies |

## 9. Plan

Sizes as in `more_outfits.md`: S, M, L.

| Stage | Content | Size | Test for the author |
|---|---|---|---|
| 1 | `more_outfits.md` stages 1a-3 (own body from a folder) | as there | as there |
| 2 | Converter for SF1: joints in palettes and collision shapes, texture, mesh group type. **Xiahou Dun evolved** | M | One battle: look at shoulders, hands, sword grip and cloth. Ride a horse. Walk away until he is small |
| 3 | The 23 other evolved bodies without extra joints | S | Cycle through them in the viewer, then one battle with Zhao Yun |
| 4 | Extra joints as stiff parts, then moving with their swing data. The other 18 | M-L | Lu Bu and Zhang Liao: hair, plume and halo while running and jumping |
| 5 | Optional: the four colours as separate choices; an aura | S-M | Choose a colour, start a battle |
| 6 | After Orochi: Jiang Wei and Da Qiao. Files built (`new_characters.md`), slot rows and pictures open | S-M each | Full chain at each rank, triangle after each hit, one battle |
| 7 | Fu Xi, then Nuwa and the others of `new_characters.md` 1 | M-L each | Same |

This replaces stage 6 of `more_outfits.md` ("converter for the first other game", size L) with a smaller M.

## 10. Risks

| Risk | Answer |
|---|---|
| Cloth: field order wrong, or the cloth is fixed to joints that were renumbered | Fix the type field. Renumber the joints in the cloth and collision data as well. Test one body first |
| Shoulder armour floats or sinks | Keep the SF1 rest position of 65/66 |
| One detail level is refused | Write the level twice |
| Translucent parts vanish or show in front (Diao Chan) | Keep her out of the first release |
| Projectiles for new characters | Second table, planned for Orochi. Do not start before it works |
| A loop of five hits needs more than data | Use the shorter N3-N5 or N4-N6 of each set and close the join in the converter |
| Players without the SF1 disc | Evolution outfits stay optional. The mod works without them |

## 11. Not established

- Nothing ran in the game. All of it comes from files, code and own drawings.
- Whether the PC engine reads the mesh group type as 16 or 32 bits, and whether it takes one detail level for an officer.
- Which fields of the collision shapes hold joint numbers.
- Evolved weapons in SF1; which effect or shader its fury state uses (2.5: the program is closed).
- Which weapon the SF1 sets 3589, 3590 and 3594 belong to, and which of the nine new MR2 sets are Da Qiao, Jiang Wei and Cai Wenji.
- Language and words of the DW8 voice clips, and the format of the WOZ voices.
- Whether MR2 has a skill tree per character (section 6).

## 12. Questions for the author

1. Evolution outfits: one per officer in the main colour, or all four colours?
2. Should the evolved form be a look only, or later also something that switches on during Musou?
3. Jiang Wei and Da Qiao: built with the old Orochi moves (9 hits). They need Musou Orochi Z, which is no longer sold as far as we know. Is that all right, or should the 6-hit moves of Orochi 3 be a second way for players without it?
4. Da Qiao: two fans (Xiao Qiao's from Orochi 3), or something else? Her own weapon there is one large fan, which does not fit the old moves.
5. Cai Wenji: harp from Orochi 3, or erhu from Strikeforce 2? Only the erhu needs that disc.

## 13. Sources

Files: the author's own discs and installs named at the top. Tools: `tools/ps3/strikeforce.py`, `tools/ps3/empires.py`, `tools/ps3/g1m_ps3.py`, `tools/woz/strings.py`, `tools/wo3u/wo3u.py`.

SF1 move container (big-endian): five sections. 0 = clips (`G1A_0042`, read by `moveset_ps3.convert_g1a`); 3 = 256-byte map and 48-byte actions, clip number at +0x0A; 4 = 96-byte map for actions 0xA0-0xFF and 80-byte attacks. MR2 is the same in little-endian with a map from 0x90, 32-byte actions and 64-byte attacks. Attack record: +0x00 flags with the rank bits of DW6, then button and parent action.

Web:
- https://en.wikipedia.org/wiki/Dynasty_Warriors:_Strikeforce
- https://ja.wikipedia.org/wiki/真・三國無双_MULTI_RAID_2
- https://en.wikipedia.org/wiki/Warriors_Orochi_2 and https://en.wikipedia.org/wiki/Warriors_Orochi_3
- https://www.4gamer.net/games/101/G010145/20100125023/ (Cai Wenji's erhu)
- https://www.cheatcc.com/articles/dynasty-warriors-strikeforce-cheats-codes-cheat-codes-walkthrough-guide-faq-unlockables-for-psp-psp/ and https://www.mobygames.com/game/40625 (Chi, orbs; read as search summaries)
