# Outfits from Warriors Orochi 3 Ultimate: the evolved looks, and DW3, DW4, DW5 and DW7

2026-12-26. Source: Warriors Orochi 3 Ultimate Definitive Edition (PC, Steam 1879330), called WO3U here. Tools: `tools/wo3u/wo3u_outfit.py` (converter), `tools/wo3u/wo3u.py looks <folder>` (which costumes a copy has), `tools/outfits/make_looks.py` (all officers). Nothing of this has run in the game yet; everything was checked offline.

Marks: **[high]** = read in the files or measured over all of them. **[med]** = inferred, or seen only in an offline picture. **[low]** = a guess.

**Result:** the evolved outfits need no Strikeforce disc any more, and the DW3, DW4, DW5 and DW7 looks need neither Dynasty Warriors 8 nor its paid costume packs. Only the DW8 look (outfit 7) is not in WO3U.

## 1. Where the costumes are [high]

`n` = character: 0-40 are DW6's officers with their own numbers, 41 Meng Huo, **42 Cai Wenji, 43 Da Qiao, 44 Jiang Wei**. DW6's DLL calls Jiang Wei 43 and Da Qiao 44 (content_contract.md): the other way round.

| Look | Archive | Body | Texture |
|---|---|---|---|
| DW4 | 003 | 22060 + 15 n | body + 2175 |
| DW3 | 003 | 22061 + 15 n | body + 2175 |
| Strikeforce, evolved | 003 | 22065 + 15 n | body + 2175 |
| two fun costumes (not used) | 003 | 22055 + 15 n, 22056 + 15 n; none for n = 0 | body + 2175 |
| DW7 | 000 | 7796 + 3 n | 8202 + 4 n (+ 1: second colour) |
| DW6 | 000 | 7797 + 3 n | 8204 + 4 n |
| DW5 | 000 | 7798 + 3 n | 8205 + 4 n |

- **After Cai Wenji the numbers of archive 000 are 2 lower**, because she has one body (7922) and two pages: Da Qiao 7923-7925 with pages 8372-8375, Jiang Wei 7926-7928 with 8376-8379.
- **Xiahou Dun has a second DW7 body: 7795, with the eyepatch.** 7796 is the same without it. We take 7795. This is why there are two pages more: 8200 and 8201, copies of 8202 and 8203. His other looks follow the rule and have an eyepatch or a bandage.
- **No DW3 look:** 21, 22, 26, 27, 33, 40 (they were not in that game) and Cai Wenji. She has no DW4, DW5 and DW6 look either. Everybody else has all of them, also Meng Huo, Da Qiao and Jiang Wei.
- Archive 003 is the block of the costume add-ons. `wo3u.looks()` looks at every entry before anything is made: the body must be a model, the texture entry must have 1,747,708 bytes. What is missing is said by officer.
- Every costume has one colour page and one relief page, both 1024x1024 with one level. The relief page is not used: DW6's officers have no such shader.

**How the numbers 42-44 were proven:** the rest pose of 22710 is equal to that of 7923-7925 and that of 22725 to 7926-7928 (difference 0.00), and by eye against the DW7 looks: 42 has the lotus, the crescent and the necklace of Cai Wenji.

## 2. The converter

The mesh, the nets, the strings and the collision shapes move from WO3U's rest pose to DW6's and get DW6's joint numbers (`Source`). From there on the writer of `dw8_outfit.py` and the cloth code of `moving.py` do what they do for DW8. Skeleton, rest pose, hands and moves stay those of the DW6 body.

| Decision | Reason |
|---|---|
| Skin joints: 61-64 to 24/23, 59/60 to 14/13, 65-68 to 38-35, 7 to 16, 3 to 8, 17 to 28 | read off the evolved bodies of Strikeforce, whose joints are DW6's [high] |
| Shoulder plates (79, 80) to 96/95 when the officer's stock body uses them, else to 30/29; Xiahou Dun's to the collar 24/23 | no move of WO3U turns 79/80. On the collar bone Ma Chao's plates stayed up when the arm went down [high] |
| Vertices with other weights at one place move alike (`together`) | with a way of their own the seams of Cao Cao, Zhou Yu and Lu Xun opened by 0.7 |
| Nets at the hip and the chest whose normals point inwards are mirrored | DW6's shader takes the normal from the direction of rows and columns: such a cape was dark from behind (Gan Ning, Ma Chao, Dong Zhuo, Yuan Shao, Zhang Jiao) |
| Ring skirts (Xiao Qiao, Da Qiao) are cut open with one more column | DW6 follows a row until there is no next point: a ring never ends |
| At most 140 net points in a body, shared so that no net loses much more than the others | a budget of our own; the present Sima Yi has 136 |
| Strings and nets without gravity keep the settings of the source, the others get `moving.CLOTHS` and `FIRM` | as for DW8 |
| Dong Zhuo is 1.25 times as large, his hip and legs higher | he is a small man in WO3U. Measured against his body from Strikeforce |
| Evolved: metal is lightened by a factor per officer (`METAL`) | mean colour of the same places on both games' pages; the last three have no page to compare with and get 1.25. The other looks: `metal_for`, as for DW8 |

**A fault found on the way, in `moving.py`:** a vertex exactly on a row or column of a net that got fewer points had its slope applied to point 0, because the point number was only written where the weight is not 0. Its normal was wrong there: dark spots, first seen on Zhuge Liang. Fixed for DW8's looks as well. Zhuge Liang's DW5 look made again: only point numbers and slots that were 0 differ, in 3 of its buffers; Lu Xun's DW4 look is the same byte for byte. Installed files keep the fault until they are made again.

## 3. The evolved outfits

All officers but Diao Chan, plus Meng Huo, Da Qiao and Jiang Wei: 43 bodies. **Diao Chan** (15) has a bare body in that form. It is not converted; `tools/outfits/diaochan_evolved.py` makes a covered outfit of our own (section 3.1).

| | From WO3U | From Strikeforce |
|---|---|---|
| Body file, mean of 40 | 663 KB (481-838) | 311 KB |
| Texture file | 1398 KB, 1024x1024 | 786 KB: 512x1024, for half of them a second page of 256x512 |
| Together | 2.0 MB | 1.1 MB |
| Triangles of the near level, mean of 40 | 13,000 | 5,700 |

The DW8 looks have the same page and 0.4-0.7 MB of body, so this is nothing new for the game. Only one or two players wear one.

**What differs from the Strikeforce version** (offline pictures, both side by side, all 40) [med]:

- Heads are a little smaller: WO3U's proportions, the same as in the DW8 looks.
- Guan Yu's skirt is dark red instead of orange and his skin redder: WO3U's own page.
- Zhang Fei's scale plate at the hip hangs on the thigh and shows its dark inside in a deep step.
- Zhuge Liang's robe has a slit at the back and his hair another cut.
- Capes open by 1.2 to 3.2 units at the root in the widest swings of Zhou Yu, Lu Xun, Sun Jian, Cao Pi and Sun Ce. All others stay below 0.6. (Between a net and the body; two nets that touch only by chance are left out, such as the front and the back of Zhen Ji's hem.)

**Meng Huo's forearms.** The author saw that he holds his pillar too low in this outfit. Hand joints and pillar are where they are on his own body: the pillar goes through the wrist (joint 41 is 7 units from it) and is 25 thick to each side, so a bare fist disappears in it. The evolved outfit has jaws of bone over the hands, made for gauntlets, that end 51 units beyond the wrist, 25 above the pillar. `JAWS` in `wo3u_outfit.py` keeps 65 % of the length of what hangs on the forearm from 60 % of its bone on. The jaws now close over the upper edge of the pillar. Only his body changes; Dong Zhuo's, Ma Chao's and Dian Wei's were built again and are the same byte for byte. [looked at in pictures, not in the game]

### 3.1 Diao Chan's gown

`tools/outfits/diaochan_gown.py`, in place of the repainted DW6 costume, which stays as the fallback (`--repaint`, or when the gown cannot be made).

- **All her costumes in WO3U share one head:** eyes, teeth and lashes are the same vertices with the same places on the page, the face for over 90 %. The skeleton and its rest pose are the same too. So parts of several costumes fit together without any fitting. [high]
- **From the evolved form (22290):** the hair, which is two draws (the net on joint 14 and the hair on the head), and the texels of face and hair. A draw with a skin shader is never taken, and nothing that hangs on anything but the head. The form has no other separate ornaments: its two strings are part of the chest.
- **From the DW4 look:** gown, leggings, shoes, sash, ribbon, flower, head and hands. **From the DW5 look:** shawl, sleeves, and the long front cloth, 3.5 units closer to the legs, which closes the slit of the gown.
- `covered()` stops the outfit if there is skin below the shoulders (y < 125, hands aside), if cloth is not solid, or if the costumes are not the expected ones.
- **Page 1024x2048:** above the DW4 page, below the DW5 page, each at its full size, so one DXT5 page of 2.8 MB. The loader takes the size from the header, and the game has interface pages of this size and format; an officer with one has not run in the game yet. [med]
- The cloth is coloured by its place on the body and not by its place on the page, so the flames go on over seams and halves that are mirrored on the page. Skin gets the colour that its brightness has on the face of the evolved form.
- **Checked offline:** 12,321 triangles, 5 nets with 136 points, 2 strings; seams 0.00 at rest and in motion; loaded by the game's own loader (`body_file_test`, `extra_outfits_test`: the same single known failure as with the installed pair); 40 transformations with 784 steps of cloth (`transform_test`). Without the simulation of cloth, in ten poses: hair hidden in the cloth is at most 0.2 % of it from behind and 2.9 % from the side in stance, run and attack, up to 10 % in two Musou poses. Of the upper legs the solid leggings show through the slit in a stride: up to 19 % from the side in a run, 0.1 % at rest; skin nowhere.

## 4. DW3, DW4, DW5 and DW7

All 158 looks that WO3U has for the 41 officers were made (35 + 41 + 41 + 41) and set beside the installed ones from DW8, plus 8 of Da Qiao and Jiang Wei. Installed files were not touched.

| | From WO3U | From DW8 |
|---|---|---|
| Triangles of the near level, mean | 11,098 | 11,157 |
| Body file, mean | 535 KB (370-775) | 543 KB |
| Texture file | 1398 KB | 1398 KB |
| Nets / strings in all 166 | 445 / 354 | 540 / 230 |
| Widest seam between body and net at rest | 0.10 | |

They are the same costumes [high]. WO3U has turned many narrow nets (tassels, ribbons, Gan Ning's feathers) into strings, which the game turns as a whole instead of bending as a sheet.

- More than 5 % other triangles in 8 of them. Cao Pi's DW3 look has 19 % more: his coat tail and the belt ends are as long as they should be, DW8's are cut short. Xu Zhu DW3 (-14 %), Huang Zhong DW5 (-13 %), Sima Yi DW7 (-10 %) and the others look the same.
- Size of the stiff parts: within 3 units but for 13 looks. The four largest of those (Gan Ning, Lu Bu and Huang Zhong DW3, Guan Yu DW4) were looked at: the part that is missing or new there is one that swings in one game and is stiff in the other.
- Rendered beside the installed ones: 24 looks, front, back and one attack, among them all with more than 5 % other triangles. No hole and no wrong page in the rest pose.
- All 158 heads were set beside the installed ones. The same person, hair and headgear everywhere; this is how Xiahou Dun's missing eyepatch was found (section 1). Skin is a little paler on some pages of WO3U, most on Lu Meng and Xiao Qiao.
- **More of the skirt swings** in WO3U in Zhou Yu's, Zhuge Liang's and Zhang Jiao's DW3 look, Zhang Fei's DW4 and Dong Zhuo's DW7 look. Zhou Yu's whole outer robe is two nets, while the blue one under it hangs on the legs. In a picture without the simulation the blue one comes through in a wide step. In the game the shapes on the legs, which both nets know, should push the robe out [med]. His nets had 99 and 90 points and have at most 40 each now, so this is the look to check first.
- Da Qiao is 2 units shorter than from DW8.

**Special cases:**

| Look | What | Now |
|---|---|---|
| Lu Meng DW7 | a patch of the mesh has no texture coordinates | left out; DW8's version does not have it |
| Lu Xun DW7 | a net that lost points left the belt by 2.9 units | the body vertex goes to the net (`meet`): 0.06. A seam that is still open by more than 0.35 stops the look |
| Lu Meng DW4 | 17 strings, 16 of them tassels; the loader takes 15 | the two last tassels stay stiff, as in the version from DW8 |
| Xu Zhu DW5 | nothing moves, the file has no list of nets | taken as empty |
| Gan Ning DW6 (not used, he has his own) | solid is alpha 64 on this page alone, so he was see-through | alpha is doubled (`full`). On the other pages it is 128, or a little more |

**Height of the head:** the same numbers as for DW8 (`HEAD_UP`, import_dw8_outfits.md 18.11), for the evolved looks too. Xiao Qiao's evolved face is another one than in her other looks and has its own number (`OWN_HEAD_UP`). The evolved faces are within 0.7 units of the stock ones but for Xu Chu (+1.0) and Yue Ying (+1.8), which look right; Dong Zhuo's evolved face is too different to measure.

## 5. Checks and what is open

- `writer.check` runs on every body: joints, strings, palettes, page, matrices against the stock body.
- `tests/body_file_test.cpp` (the game's own loader): all 158 looks, the evolved outfits and those of the three added officers load.
- `tests/extra_outfits_test.cpp`: every evolved pair is checked and loaded. The test as a whole ends with FAILED on real files, on the count of slots in use at its end. It does the same with the Strikeforce outfits that are installed now, and passes without real files: an old fault of the test's expectation, not of the outfits.
- The other games still work as the second source: Zhao Yun's DW5 look from DW8 and his evolved outfit from the Strikeforce disc are the same as the installed ones byte for byte.
- **Not checked:** how cloth and strings swing. That needs the game. Look first at Zhou Yu's DW3 look and at the capes named in section 3.
