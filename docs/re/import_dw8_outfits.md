# Outfits from Dynasty Warriors 8: one source for the DW3, DW4, DW5, DW7 and DW8 looks

Study (2026-12-24), sections 1-15. Section 16 is the first converted outfit, seen in the game by the author: it works on the select screen and in a battle, and looks good. Section 17: five looks for Zhao Yun, and the DW8 look for all 41 officers, both checked offline only.

**Correction:** earlier versions had the names "DW7 look" and "DW8 look" swapped for every officer. The first base-game entry of an officer is the **DW8** look, the last two are the **DW7** look and its recolour (section 2.2).
Source: Dynasty Warriors 8: Xtreme Legends Complete Edition for PC (Steam 278080), called DW8 here.

Marks: **[high]** = read in the files or measured over all of them. **[med]** = inferred from several facts, or seen only in an offline picture. **[low]** = a guess.

Words: **body** = model file of one costume. **Look** = the design of a game, for example the DW5 look. **Own joint** = a joint that only one costume has (hair, feather, tassel). **Base game** = DW8 without any costume pack.

## 1. Result

- **Yes, DW8 can be the one source for all five looks.** The DW7 and DW8 looks are in the base game and need no pack. DW3, DW4 and DW5 are one Steam pack each. [high]
- **All 41 officers of DW6 and Meng Huo are covered.** Only the DW3 pack has gaps: Cao Ren, Cao Pi, Zhou Tai, Ling Tong, Guan Ping and Yueying have no DW3 look. 204 bodies in all. [high]
- **The DW6 pack adds no new look, but a finer body.** It shows the officers' own DW6 outfit 1. It can replace the stock body for outfit 1 **and** 2, see section 15. [high for the look, med for the replacement]
- **The bodies fit.** Same T-pose, same units, nearly the same joints. Twelve officers posed offline with DW6 animations look right, Dong Zhuo included. [med: a picture, not the game]
- **Recommended way:** keep the DW6 officer's own skeleton and move the DW8 mesh onto its joints (section 3.3). The hands then meet the weapon exactly as they do now.
- **Cost:** about twice the triangles of a stock body at the near level, and one 1024x1024 texture. Only one or two players wear one. No cut is planned. [med]
- **What is lost:** the normal map and the metal reflection. In the first stage loose cloth, hair and feathers are also stiff, but in the right place.
- **Biggest risk:** making cloth, hair and feathers move. The records of both games have nearly the same layout, but a converted one has never run in DW6 (section 3.5).
- **First test:** Zhao Yun in his DW8 look (`base:738`). It needs no pack, has no own joints and no strings, only two cloth pieces.

## 2. Which file is which costume

### 2.1 Costume packs [high]

Item number = **250 + 16 x officer + slot**. Slot 3 = DW3, 4 = DW4, 5 = DW5, 6 = DW6. The file is `D<item>E.bin` in the folder `RES`. It holds the model and its texture. The J and T copies are the same.

**DW8's officer numbers 0-40 are DW6's own numbers.** The proof is the game's name table (archive entry 1, English lines 200 + n) and pictures of every costume. Meng Huo is 41.

| Steam pack | Look | Costumes | Of DW6's 41 | Missing |
|---|---|---|---|---|
| 316442 | DW3 | 39 | **35** | Cao Ren 21, Cao Pi 22, Zhou Tai 26, Ling Tong 27, Guan Ping 33, Yueying 40 |
| 316443 | DW4 | 46 | **41** | none |
| 316444 | DW5 | 46 | **41** | none |
| 316445 | DW6 | 46 | **41** | none. The look of stock outfit 1 on a finer body: not for an extra outfit, but see section 15 |

- Meng Huo is in all four packs. The other costumes are for Daqiao, Jiang Wei, Xingcai and Zhurong, who are not in DW6.
- Of the six PS2 characters, Zhang He, Taishi Ci and Ma Chao have all looks. Cao Pi, Ling Tong and Yueying lack DW3.
- Cao Pi, Ling Tong and Guan Ping have a DW4 costume although they were not playable in DW4. Where those designs come from is not established.
- Each item has two more files: 4,368 bytes with the mark `BGIR` (purpose not known) and an empty one. The converter does not need them.

### 2.2 Base game: DW8 and DW7 looks

They are in the `LINKDATA` archives. Each officer has a run of entries, in officer order:

- **first entry = DW8 look**
- **last two entries = DW7 look 1 and 2**, the same model twice with two textures, so the second is a recolour

| Officer | Entries | Officer | Entries | Officer | Entries |
|---|---|---|---|---|---|
| 0 Xiahou Dun | 703-708 | 14 Liu Bei | 751-753 | 28 Sun Ce | 795-797 |
| 1 Dian Wei | 709-711 | 15 Diaochan | 754-756 | 29 Sun Quan | 798-800 |
| 2 Sima Yi | 712-714 | 16 Lu Bu | 757-759 | 30 Ma Chao | 801-803 |
| 3 Zhang Liao | 715-718 | 17 Xu Zhu | 760-762 | 31 Huang Zhong | 804-806 |
| 4 Cao Cao | 719-721 | 18 Xiahou Yuan | 763-765 | 32 Wei Yan | 807-809 |
| 5 Zhou Yu | 722-724 | 19 Xu Huang | 766-768 | 33 Guan Ping | 810-812 |
| 6 Lu Xun | 725-727 | 20 Zhang He | 769-772 | 34 Pang Tong | 813-815 |
| 7 Sun Shangxiang | 728-731 | 21 Cao Ren | 773-775 | 35 Dong Zhuo | 816-818 |
| 8 Gan Ning | 732-734 | 22 Cao Pi | 776-778 | 36 Yuan Shao | 819-821 |
| 9 Sun Jian | 735-737 | 23 Taishi Ci | 779-782 | 37 Zhang Jiao | 822-824 |
| 10 Zhao Yun | 738-740 | 24 Lu Meng | 783-785 | 38 Zhenji | 825-828 |
| 11 Guan Yu | 741-744 | 25 Huang Gai | 786-788 | 39 Xiaoqiao | 829-831 |
| 12 Zhang Fei | 745-747 | 26 Zhou Tai | 789-791 | 40 Yueying | 832-834 |
| 13 Zhuge Liang | 748-750 | 27 Ling Tong | 792-794 | 41 Meng Huo | 835-837 |

- The ranges, and that the last two models are byte-identical in all 42 cases: [high].
- **Which look belongs to which game: [high].** The author identified `base:738` in the game as Zhao Yun's DW8 outfit. In the author's own work on DW8, the outfit order "DW8, DW7 1 and 2, DW6, DW5, DW4, DW3" was confirmed on DW8's select screen. The designs agree for the officers looked at for this: Zhao Yun (DW7: ponytail, light scarf), Xiahou Dun (DW7: long loose hair), Sun Shangxiang (DW7: one long sleeve, shorts), Zhang He (DW7: bare chest), Zhenji and Lu Bu. No table in the game that says so was found.
- **Officers new in DW8** (among entries 919-946) have one design in two colours, some of them twice, with and without a hood or helmet. That is the DW8 look and its recolour, **not** the "last pair" of the older officers. An earlier version of this page took it for that, which caused the swap. [med: which entry is which officer was only judged by the pictures]
- **Runs of four** (3 Zhang Liao, 7 Sun Shangxiang, 11 Guan Yu, 20 Zhang He, 23 Taishi Ci, 38 Zhenji) are DW8, DW8 recolour, DW7, DW7 recolour. The two DW8 entries have the same triangle count and design. For Zhang He the model is the same file; for the other five it is another file with small differences: the same size with up to 2,113 other bytes, or a size that differs by up to 548 bytes. **The importer takes the first entry;** the second can be offered as a recolour. [high]
- **Xiahou Dun has six:** 703 DW8 with the eyepatch, 704 DW8 without; 705/706 DW7 and its recolour with the eyepatch, 707/708 the same without. Take 703 and 705. [high]
- `dw8.py list` prints these names.

### 2.3 Other costumes

DW8 has more packs. **They are sold separately and are not owned here, so they are not in the plan.** Which officers they cover was not listed.

| Steam pack | Content | Costumes |
|---|---|---|
| 316440 | "DW Costume" | 10 |
| 316441 | Mandarin gown, Tecmo Koei | 10 |
| 316860 | DW7 fantasy | 19 |
| 316861, 316862 | DW7 original 1 and 2 | 65 + 65 |
| 316863 | Original Costume | 77 |

The game also ships a second folder with the data of every pack, bought or not. **The converter must not read it.** That would get around the purchase. A pack counts as owned when Steam has put its list file into `RES`; `tools/dw8/dw8.py` works like that. [high that the folder has the data; nothing in it was converted or drawn]

## 3. Mesh and skeleton

### 3.1 Rest pose and size [high]

- Same T-pose, same units, same up axis. The limbs differ by 5 degrees at most, the foot by 12-13 because its toe joint sits elsewhere.
- One officer has the same skeleton size in every look.
- Lengths differ by a few units (a body is about 170 high). Zhao Yun: hip 117 in DW8 and 118 in DW6, head 168/166, shoulder width 39/38.

| Officer | Largest differences, DW8 / DW6 |
|---|---|
| **Dong Zhuo** | hip 117/99, spine 25/36, upper arm 30/39, forearm 30/36, shoulder width 49/64: in DW8 he has longer legs, shorter arms and narrower shoulders |
| Lu Bu | shoulder width 54/43 |
| Sun Jian | shoulder width 38/44 |
| Xiahou Yuan | upper arm 26/31, hip 117/113 |
| Pang Tong, Cao Ren, Xu Zhu | hip 4-6 higher in DW8 |

### 3.2 Joint map DW6 <- DW8 [high for the main joints, med for the helpers]

| Part | DW6 <- DW8 |
|---|---|
| Hip, spine | 1<-1, 2<-2, 19<-9, 20<-10 |
| Neck, head | 21<-11, 22<-12 |
| Legs | 5<-4, 6<-3, 11<-6, 12<-5, 15<-8, 16<-7, 17<-26, 18<-25 |
| Arms | 23<-14, 24<-13, 25<-16, 26<-15, 31<-18, 32<-17, 39<-20, 40<-19 |
| Weapon grips | 41<-24, 42<-23 |
| Fingers | thumb 43-45 <- 54, 56, 58 and 46-48 <- 53, 55, 57; the other four, 49-72, in `tools/dw8/dw8_body.py` |

DW8 joints without a twin:

| DW8 | What | Goes to |
|---|---|---|
| 59-80 | face, 22 joints | head 22. DW6 never moves its own face joints |
| 27, 28 | palms | hands 40, 39 |
| 81, 82, 96-101 | chest, collar | chest 20 |
| 84-93 | twist helpers at shoulder, elbow, knee, hip | as used in the pictures: 84/89 -> helpers 28/27, 85/90 -> helpers 34/33, 86/91 -> forearm 32/31, 87/92 -> shin 12/11, 88/93 -> thigh 6/5 |
| 94, 95 | shoulder plates | **DW6's own shoulder plates 92, 91, but only where they hang from the arm; otherwise the arm helpers 28, 27** (sections 16.2 and 18.11) |
| 102-109 | skirt plates | hip 2 |
| 110 and up | own joints | stage 1: merged into the nearest parent with a twin, so stiff. Later see 3.5 |

- All five fingers and the hands map one to one, so the grip poses of DW6 work.
- The face stays still. Stock DW6 faces do too, so nothing is lost. Head, hair and face are part of the body file.
- Weight share: body 66-76 %, fingers 11-13 %, face 9-11 %, twist helpers 3-7 %, skirt plates below 1 % on average (at most 6 %), own joints 1-2 % (at most 13 %).
- 9 of the 255 bodies without the DW6 pack have more than 128 joints (up to 135). In stage 1 this does not matter, because the DW6 skeleton stays and own joints are merged.

### 3.3 Two ways to bind

**A. DW6 joints at DW8 places.** The body keeps its own proportions. The clips then put hands and feet elsewhere. Measured over idle, run and four attacks with the clips' stock hip height:

| Officer | Second hand off its place on the weapon, mean / worst | Ankles, up or down |
|---|---|---|
| Most (31 of 41) | 1.5-3.9 / 2.5-6.1 | -6 to +7 |
| Zhang Fei, Sun Jian, Xiahou Yuan, the five women | 3.0-7.8 / 5.1-10.1 | -3 to +6 |
| Lu Bu | 9.2 / 11.7 | +3 to +7 |
| Dong Zhuo | 16.8 / 24.7 | -14 to -17, so into the ground |

**B. DW6 skeleton unchanged, mesh moved onto it (recommended).** Each vertex moves by the difference between the two joint places, mixed by its weights. Then hands, grips, helpers, clips and hit points are exactly the stock ones. The largest move of a main joint is 5-11 units, for Dong Zhuo 22. In the offline pictures of Zhao Yun, Lu Bu, Xiahou Yuan and Dong Zhuo no tear or bend is visible. [med]

Details for B (the differences that are not taken over as they are: section 18.11):

- DW8's ankle joint sits about 4 units higher in most bodies. Move the foot sideways only, not down, or the sole goes into the ground. [high for the 4 units, med for the remedy]
- The skeleton chunk can be the officer's stock one, without its own accessory layers. Clips name some accessory joints by officer; a missing joint is skipped ([more_outfits.md](more_outfits.md) 4.2).

Clones without clips of their own were measured with the generic spear set (the women with the fan set), so their numbers are an estimate.

### 3.4 Where it will look wrong [med, from the pictures]

- **Skirt plates** hang on the hip. In wide steps and kicks the thighs come through. A mix of hip and thigh weights is better than hip alone; the first test shows how much is needed.
- **Shoulder plates** turned with the upper arm in the study pictures and cut into the neck. Bound to 91 and 92 they turn about half as far (section 16.2).
- **Capes, sashes and long robes** are stiff in stage 1. In the pictures they sit in the right place and look acceptable in small moves. In wide steps Zhang Jiao's robe and Dong Zhuo's cape stand off the body, and Lu Bu's long feathers are rigid rods.
- **On a horse** was not judged. The rider clips play, but no horse was drawn.

### 3.5 Cloth and strings

| DW8 part | How many | DW6 |
|---|---|---|
| Cloth in `VNUN` 0100 | 297 of 312 bodies | no reader for the name, but **the record layout is that of `ONUN` kind 1** |
| Cloth in `ONUN` 4200 kind 1 | 8 bodies | `ONUN` 3200 kind 1, header 0x54 instead of 0x64 |
| Strings: hair locks, feathers, tassels, `ONUN` 4200 kind 2 | 172 bodies | `ONUN` 3200 kind 2, header 0x40 instead of 0x50 |

**Cloth record [high: it closes to the byte in every body].** u32 parent joint, points, pinned points and three more numbers; settings up to 0x64; then all points x 16 bytes (four floats for the place), all links x 24 bytes (four neighbour numbers, two distances), pinned points x 0x30, then lists of 4-byte values. `VNUN` has one list, `ONUN` of both games has three. The points are in the space of the parent joint.

**Where a cloth vertex is [high: all 312 bodies place without an error; the 204 needed ones and more were looked at and come out whole].** It is a 4 x 4 net of points:

- Field (0,0) has the four weights along a row. Field (1,0) has the four weights of the rows. (2,0), (4,0), (11,0) and (5,5) name the points of row 1-4.
- (7,0) and (10,1) are the slopes for the normal. Both are 0 for a fixed vertex. A fixed vertex has its place in (0,0) directly, also in the space of the parent joint.
- Mesh groups with cloth number 10000 + n use record n of `VNUN`. Smaller numbers use `ONUN`, counted separately for cloth and strings.
- **String parts** are ordinary skinned parts. Each point of a string is an own joint of the skeleton (110 and up). Their vertices are in the space of the joint named by the **second word of the part's palette entries** (`Body.space`), which is not always the parent joint of the string record: it differs in 111 of 495 string parts, and in all of them but one tie the palette's joint puts the vertices nearer to their own joints. For cloth the two agree in all 1,190. [high]

So both can be put in place and tied to the parent joint. **Stage 1 does that.** Nothing has to be left out, and no part is loose.

**Making them move** needs, in this order [med, not tried]:

1. Cloth: write each record as `ONUN` 3200 kind 1. Points and links can stay. The settings (stiffness, damping, wind) are ordered differently, so take them from a similar stock DW6 cloth. `ONUN` needs two lists that `VNUN` does not have; they follow from the links (section 18.2).
2. The cloth vertex: drop the tangent, add the colour. The other fields are the same.
3. Strings: shorten the header, and add the string's joints to the stock skeleton, one accessory layer per string. The limit of 128 base joints does not count them (section 18.3).

### 3.6 One converter for DW8 and Warriors Orochi 3?

**Yes: one converter with a joint table per game.** [med] Container, compression, mesh sections, shaders and the DX9 layout are the same family; `tools/dw8` already uses the unpacker of `tools/wo3u`. The joint numbers differ (the head is 12 in DW8 and 14 in WO3U).

Compared with [import_orochi.md](import_orochi.md): the re-posing step is not needed, way B replaces the new skeleton, and moves, weapons and voices play no part.

**The skin weights fit without loss.** DW8 has 4 weights per vertex. Stock DW6 bodies use three layouts: 48 bytes (3 weights), **52 bytes (4 weights)** and 56 bytes (one more stored weight). The converter should write the 52-byte one. [high] Only 6-30 % of the vertices use more than two weights.

Other steps: drop the tangent, add a white vertex colour, rewrite three short headers. Strips and draw records stay.

## 4. Textures and materials

DW8 has four textures per costume, always of the same size [high]:

| Texture | Use in DW6 |
|---|---|
| Colour, 1024x1024 DXT5 | **Yes.** All parts use this one page |
| Normal map, 1024x1024 DXT1 | No place in the DW6 body shader. Lost |
| Face map, 512x256 DXT1 | Lost |
| Reflection and eyes, 512x512 DXT1 | Lost. The eyes need a check: their material names this texture beside the colour page |

- **Alpha looks compatible.** DW6 reads alpha as cut-out below 128 and as gloss above. DW8's page has about 128 on cloth, more on metal and 0 in hair gaps. [med: the shader constants were not traced]
- 1024x1024 DXT5 with mips is 1.4 MB, against 0.7-0.9 MB in stock. The texture pack already replaces officer textures with larger ones, so the size itself is no problem. A larger page inside the file was not tested in this path.
- Not carried over: the reflecting metal shader and the face shader. Metal will look flatter than in DW8. The gloss in alpha remains.

**Do "higher quality" material maps help?** A console version of these costumes can have trained maps for metal, occlusion and cleaned normals. They are made for another shader, and the geometry is the same as on PC. For DW6:

- **Baked occlusion: no.** The PC colour page already has painted shadows. More would darken them twice.
- **Metal and cleaned normals: no place** in the DW6 shader.
- **The plain PC colour page is enough.** Players would also need trained models to make those maps, which does not fit a converter on their PC.
- Possible later: paint a little normal-map light into the colour page. Decide after the first test.

## 5. Cost in the game

| | DW8 body | DW6 stock body |
|---|---|---|
| Triangles, near level | 8,053-15,736 (median by look 10,000-12,600) | 3,994-5,713 (median 4,967) |
| Triangles, far level | none | 1,888-3,281 (median 2,467) |
| Draws | 10-29, about 15 | 8-26 |
| Joints per draw | 32 at most | 32 at most |
| Vertices | 6,000-13,000 | |
| Model file | 0.5-1.0 MB | 0.3-0.6 MB |
| Shadow | a second group with the same parts | one group per level |

- DW6 needs both levels and a shadow group for each. The converter can use the same mesh in all of them.
- That is about 6,000 triangles more per player and pass. A battle draws far more in soldiers, so **no cut is planned.** [med] If the first test shows a cost, only the far level needs a simpler mesh.
- NPC officers keep stock outfits, so there are never more than two of these bodies in a battle.

## 6. Weapons

- **No quiver, and nothing on the back or in the hands.** All 204 bodies were viewed complete, from behind and at an angle. [med: small pictures]
- **A few carry a thin sword or scabbard at the belt:** Gan Ning DW3, Sun Quan DW3 and DW5, Dong Zhuo DW5, Xiahou Dun DW8, Zhang He DW8. This list comes from the small pictures and needs a closer look. It is part of the costume and does not touch the grips. If it looks wrong beside the DW6 weapon, the converter can leave that part out.
- DW8 keeps weapons in files of their own. The converter takes only the body.
- With way B the grips 41 and 42 and the hands are the stock ones, so each DW6 weapon is held as now. Wide cuffs may touch a shaft. [med]

## 7. What the player needs

| Has | Gets, per officer |
|---|---|
| DW8 on Steam, no pack | DW7 and DW8 looks for all 41 and Meng Huo |
| + pack 316442 | DW3 for 35 officers and Meng Huo |
| + pack 316443 | DW4 for all |
| + pack 316444 | DW5 for all |
| + pack 316445 | no new look; a finer body for stock outfits 1 and 2 (section 15) |

**The importer must check:**

1. `LINKDATA.IDX` and the archives are there, and the name table (entry 1) has the known officer names. This also finds a changed game version, which would move the entry numbers.
2. For each pack: its list file is in `RES`, and all of its files exist. `dw8.py check` does both.
3. For each body: joint ids, joints per draw at most 32, texture size and format.

It converts on the player's own PC and writes to the outfit folders of [more_outfits.md](more_outfits.md) section 7. **Nothing from KOEI is shipped.** A missing pack is not an error: the officer simply has fewer outfits. All 204 bodies need about 0.5 GB (estimate); converting only the owned and wanted looks is better. [med]

Whether every regional or older version has the same entry numbers is not established. Only the Steam version was read.

## 8. Proposed order

| Place | Level | Outfit | Source |
|---|---|---|---|
| 1 | 1 | stock 1 | DW6 |
| 2 | 5 | stock 2 | DW6 |
| 3 | 10 | DW3 look | pack 316442 |
| 4 | 15 | DW4 look | pack 316443 |
| 5 | 20 | DW5 look | pack 316444 |
| 6 | 30 | DW7 look | DW8 base game, first of the last two entries |
| 7 | 40 | DW8 look | DW8 base game, first entry |
| 8 | 50 | evolution form | Strikeforce, another study |

- This fills the 8 places exactly: 35 officers have all five DW8-sourced looks, 6 have four.
- **A gap closes up.** If a look is missing, the next one takes its place and its level, so no level step is empty.
- The recolour of the DW7 look can fill a free place at the end. It costs only a texture. Six officers have one of the DW8 look as well.
- A newer-first order is only a change of the sort number in the folder.

## 9. First test

**Zhao Yun, DW8 look, `base:738`, in one battle.** Done, see section 16.

- He is the test officer of [more_outfits.md](more_outfits.md) already, and his size is the closest match (hip 117/118, shoulder width 39/38).
- 110 joints, none of its own, no strings, 11,973 triangles. Two cloth pieces (675 of the triangles): the long hair at the back of the head and the sash at the belt.
- It comes from the base game, so anyone can repeat it.
- No base-game body is free of cloth, strings and own joints altogether. Only 13 bodies have no cloth at all.

**Offline pictures made:** a contact sheet of all 204 bodies, complete with cloth and strings, and twelve officers posed with DW6 clips (idle, run, attacks) through the joint map of 3.2. Shoulders, elbows, hands, knees and faces look right. Ten of them were drawn complete and with way B. The pictures show game art and are not in the repository. No weapon and no horse is in them.

## 10. Stages

S = a few small steps, M = several connected parts, L = a project of its own. The engine side (own body per outfit) is stages 1a-3 of [more_outfits.md](more_outfits.md) and comes first.

| Stage | Content | Size | Test for the author |
|---|---|---|---|
| 1 | Converter for one body: way B, joint map, 52-byte vertices, colour texture, both levels and shadows. Cloth and strings stiff, in place (3.5) | M-L | One battle as Zhao Yun in the DW8 look: does it load at this size; shoulders, hands on the spear, knees, skirt, horse, musou, victory pose |
| 2 | All bodies of the base game, with an automatic check and a contact sheet | M | Look through the officers in the select screen; play Dong Zhuo, Diaochan and Zhuge Liang |
| 3 | DW3, DW4 and DW5 packs | S | Three officers, three looks each |
| 4 | Importer in the launcher: find the game and packs, choose looks, clear messages | M | Import once with all packs, once with one pack hidden |
| 5 | Moving cloth | M-L | Zhao Yun's sash and hair, then Dong Zhuo's cape |
| 6 | Moving strings, with accessory layers | M | Lu Bu in the DW5 look: the feathers swing and stay on the head |

Stages 1-3 already give all looks. Stages 5 and 6 improve them and can come later without a new import design.

## 11. Risks

| Risk | Answer |
|---|---|
| Stiff capes, robes and long feathers look bad in motion | Stage 1 shows one body before the rest is built. Hip and thigh weights for long skirts; stages 5 and 6 |
| Converted cloth or strings crash or fly off | They are separate stages; a body without them stays complete |
| Larger files than stock: models up to 1.0 MB, texture 1.4 MB | Stage 1 tests it. Meng Huo's 0.68 MB model is the largest known to work |
| Skirt plates cut into the legs | Mix hip and thigh weights in the converter; one rule for all, then exceptions by officer |
| The DW6 shader reads alpha differently | One look at metal and hair in stage 1; a table in the converter can change the alpha |
| A game update moves the archive entries | The importer checks the name table and refuses with a clear message |
| 204 bodies hide single errors | Automatic checks and a contact sheet per officer |

## 12. Not established

- Only the first outfit (section 16) was run in the game.
- That a cloth or string record converted from DW8 runs in DW6 (the fields are read: section 18).
- How DW8 moves its helper joints 84-109.
- That DW6 loads a 1.0 MB model and a 1024x1024 page inside the file.
- How cloth and skirts look on a horse.
- The eye material without its second texture.
- DW6's shader constants for alpha.
- The real cost in frames of two such bodies.
- A table in DW8 that names the DW7 and DW8 looks.
- What the small differences between the two DW8 models of a run of four mean.

## 13. Tools

Standard library only. They never write to the game folders:

- `tools/dw8/dw8.py`: `check`, `list`, and `get` for one costume.
- `tools/dw8/dw8_body.py`: `stats` for all bodies, `fit` for the comparison in 3.1. It also holds the joint map.
- `tools/dw8/dw8_outfit.py`: `make` converts a costume into `body.g1m` and `texture.g1t`, `all` every look for every officer (section 18.11), `check` tests the two files (section 16).
- `tools/dw8/hair_rest.py`: the shape for stiff hair, used by `make --hair` (section 18.1).
- `tests/body_file_test.cpp`: loads body files with the game's own loader.

## 14. Questions for the author

1. **Order:** old to new as in section 8 (evolution form last, at level 50), or the newest looks first?
2. **Free places:** should the recolour of the DW7 look fill them, or stay out?
3. **Stiff cloth:** is it acceptable for a first release if capes, robes and Lu Bu's feathers do not swing yet?

## 15. The DW6 pack as a finer body for the stock outfits

The question: can the bodies of pack 316445 replace the stock ones, with the colours of outfit 2 kept? Nothing here ran in the game. All pictures are offline.

### 15.1 Result

- **Yes, and once a body is mapped, outfit 2 is free.** Both games use the same drawings. DW8 only moved, turned and scaled the pieces on its page. So the texture coordinates of the DW8 body can be moved back onto the **stock pages**. Then outfit 1, outfit 2 and the upscaled texture pack all work unchanged. [high for the same drawings, med for the whole]
- **Take the mesh from DW8 and leave its colour page.** Its metal is much darker, because DW8 adds the shine in its own shader. The upscaled pack is also sharper.
- **Keep three things from the stock body:** cloth and strings, which then still swing; the far level; and at first the head.
- **The cost is the piece map for each officer.** The automatic map gets most of the body right, but none of the five officers tried is free of errors yet.
- **Smallest test:** one loose file, `P10_Chouun.g1m`. No engine code and no new texture.

### 15.2 Is it finer?

| Over all 41 [high] | Lowest | Median | Highest |
|---|---|---|---|
| Triangles, DW8 body against the stock near level | 1.56x | 1.96x | 2.59x |
| Texels per length on the body, DW8 page against stock | 1.11x | 1.25x | 1.51x |

- The page has 1,048,576 texels, against 524,288 in stock (19 officers) or 655,360 (22). All are DXT5. Part of the gain goes into halves that stock mirrors, such as the face. So the surface is only about a quarter sharper.
- The design is the same. The rounder parts are shoulders, hands, plates and hair.
- **The head is new.** Face and hair were remodelled for DW8. Lu Bu has no red eye paint there.

"Sharper" is the second line of the table above, per officer. "Same drawing" is explained in 15.4.

| Officer | Triangles, stock / DW8 | Sharper | Same drawing | Officer | Triangles, stock / DW8 | Sharper | Same drawing |
|---|---|---|---|---|---|---|---|
| Xiahou Dun | 4787 / 9134 | 1.39 | 92 | Cao Ren | 4275 / 9058 | 1.43 | 95 |
| Dian Wei | 4202 / 8989 | 1.28 | 84 | Cao Pi | 4882 / 8891 | 1.12 | 75 |
| Sima Yi | 3994 / 8771 | 1.15 | 88 | Taishi Ci | 4727 / 8882 | 1.24 | 85 |
| Zhang Liao | 4432 / 11487 | 1.29 | 93 | Lu Meng | 5181 / 8060 | 1.30 | 84 |
| Cao Cao | 4600 / 10069 | 1.26 | 53 | Huang Gai | 4738 / 8379 | 1.35 | 94 |
| Zhou Yu | 5397 / 9017 | 1.29 | 83 | Zhou Tai | 4623 / 9121 | 1.25 | 80 |
| Lu Xun | 4718 / 8073 | 1.43 | 85 | Ling Tong | 4866 / 11116 | 1.26 | 92 |
| Sun Shangxiang | 4967 / 11705 | 1.50 | 84 | Sun Ce | 5162 / 9641 | 1.21 | 94 |
| Gan Ning | 5611 / 13347 | 1.20 | 91 | Sun Quan | 5292 / 10068 | 1.13 | 94 |
| Sun Jian | 5186 / 11985 | 1.19 | 82 | Ma Chao | 5020 / 8523 | 1.21 | 76 |
| Zhao Yun | 5332 / 10169 | 1.20 | 87 | Huang Zhong | 5713 / 11539 | 1.27 | 87 |
| Guan Yu | 5160 / 9802 | 1.21 | 78 | Wei Yan | 5140 / 8485 | 1.21 | 89 |
| Zhang Fei | 4910 / 11957 | 1.22 | 58 | Guan Ping | 5180 / 8983 | 1.22 | 83 |
| Zhuge Liang | 4785 / 8473 | 1.33 | 69 | Pang Tong | 4777 / 9518 | 1.28 | 89 |
| Liu Bei | 4444 / 8523 | 1.13 | 64 | Dong Zhuo | 5427 / 10660 | 1.51 | 77 |
| Diaochan | 5452 / 11247 | 1.30 | 76 | Yuan Shao | 5068 / 7951 | 1.17 | 86 |
| Lu Bu | 5202 / 10883 | 1.23 | 87 | Zhang Jiao | 5061 / 9831 | 1.13 | 86 |
| Xu Zhu | 4756 / 9717 | 1.14 | 95 | Zhenji | 4924 / 12384 | 1.31 | 92 |
| Xiahou Yuan | 5090 / 10546 | 1.35 | 89 | Xiaoqiao | 4994 / 10331 | 1.24 | 88 |
| Xu Huang | 4812 / 10111 | 1.34 | 69 | Yueying | 4806 / 9269 | 1.32 | 83 |
| Zhang He | 5268 / 9648 | 1.11 | 81 |  | | |  |

### 15.3 Do the texture layouts match?

**Not as a whole, but piece by piece.** [high for the five officers checked: Zhao Yun, Lu Bu, Cao Cao, Diaochan, Zhang He]

- Each piece of the stock page is found again in the DW8 page, moved, scaled by 1.0 to 1.6, and sometimes turned by 90 degrees or mirrored. After fitting, large pieces agree with 0.9 to 1.0 (1.0 = the same picture).
- DW8 draws the whole face; stock draws half of it and mirrors it.
- The stock page itself therefore does not fit the DW8 coordinates. A map is needed.

**The map.** Both bodies stand in the same pose on the same skeleton. So each DW8 vertex has a nearest place on the stock surface, and with it a place on the stock page. From these pairs a straight map (scale, turn, shift) is fitted for each piece and then refined by comparing the pictures. Pieces that are still open are searched by picture alone.

| Officer | Surface where both pictures agree (0.6 or more), without head and cloth |
|---|---|
| Diaochan | 87 % |
| Zhang He | 73 % |
| Cao Cao | 65 % |
| Zhao Yun | 64 % |
| Lu Bu | 56 % |

This is a strict figure: dark and plain areas count as "no" even when the result looks right. It also shows that the map is not finished. In the pictures Zhao Yun, Diaochan and Zhang He are right except for a few pieces (Zhao Yun: the upper chest under the cape, the knees). Lu Bu still has wrong pieces at the front skirt, and Cao Cao at the cape and the hair. The heads fail for all five, because the head is new.

A triangle that crosses a mirror line or a seam of the stock page cannot be right with one map. The mesh must be cut there. This is not done yet.

### 15.4 Outfit 2

**All 41 pairs have the same layout,** because one body file serves both. [high] Mostly outfit 2 is a recolour. Measured on the drawn lines in the changed areas, the share with the same drawing is 53-95 %, median 85 %. The rest is a changed material or its own pattern. Lowest: Cao Cao 53, Zhang Fei 58, Liu Bei 64 (another banner), Zhuge Liang and Xu Huang 69. About 17 officers also change hair colour or make-up, for example Sun Jian, Cao Pi, Wei Yan and Zhang Jiao.

The DW6 pack itself has **no second colour**: one file per officer with one colour page, and the language copies are the same. [high]

| Way | Tried on | Result |
|---|---|---|
| **Stock pages on the DW8 mesh, through the map** | 5 officers | **Best.** Exact colours, patterns and gloss of outfit 2, and nothing to store |
| Paint the stock pages into the DW8 layout with the same map | not tried | Same map and same errors, but two new pages per officer and the texture pack no longer applies |
| One colour table per officer, learned from outfit 1 -> 2 (a table per region was not tried) | Zhao Yun, Lu Bu | **Not good.** The gold armour turns muddy brown. Over all 41, 25-85 % of the change is left over (median 62 %), because one grey becomes gold in one place and stays grey in another |

### 15.5 Cost with many officers

- **Far level: keep the stock far mesh.** It has the same skeleton and the same pages, so it fits as it is. This is a second reason for the stock pages; with the DW8 page the far mesh would need the old page as well.
- **The finer body shows only with GRAPHIC DETAIL on HIGH.** On MEDIUM and LOW the game starts with the far level.
- The game changes to the far level at 1,000 units, or 500-700 in crowds ([draw_distance.md](draw_distance.md)). So only officers close to the camera cost more: about 5,000 triangles each, and as many again for the shadow. Draws stay near stock (median 15 against 14), plus a few for the split between two pages. [med]
- **Memory:** the largest number of different models in one battle is 23. DW8's vertices and indices take 0.38-0.63 MB in the DW6 layout (median 0.45), where the whole stock file has 0.39. An upper limit is 0.45 MB more per officer, so about **10 MB for 23 officers**. The free arena is about 130 MB. With DW8 pages it would be another 0.5-0.7 MB per officer and outfit. [med]
- Computer officers get the finer body too, without extra work, because the body does not depend on the outfit.

### 15.6 What the player would lose

| Point | With the DW8 page | With the stock pages |
|---|---|---|
| Upscaled pack | Drops out: another content hash | **Stays.** All 126 officer textures are in the pack at 4x (2048x4096 and 1024x2048) |
| Sharpness | about 1.25x stock | up to 4x stock |
| Metal | Dark grey: Zhao Yun's silver armour looks like iron [med: the game's shine is not in the picture] | As in stock |
| Cloth, hair strings | Stiff until 3.5 is solved | The stock parts stay and swing, a little coarser than the rest |
| Weapon grip | Stock hands and grip joints (3.3, way B) | the same |

- **Stiff strings would be a clear loss here.** In the offline picture, dark strips lie across the mouth of Lu Bu's DW8 body like a moustache, probably his chin straps at rest. [med] A body with the stock strings and the stock head does not have this.
- Stock cloth and DW8 body are not cut at the same line. Zhao Yun's cape and Zhang He's skirt show a gap or a wrong strip at the seam. Where stock has a skinned part and DW8 has cloth, a hole can appear (Lu Bu's front skirt). These places need the DW8 part, tied to the joints, or the stock part.

**The head.** Two choices, both drawn:

- **Stock head** on the DW8 body: the neck stays closed for Zhao Yun and Zhang He in six poses each (idle, run, attacks). Zhao Yun's collar has a wrong piece. No new texture, and outfit 2 is complete.
- **DW8 head:** a finer face, but a slightly different person. It needs a third page (the top quarter of the DW8 page), and a second colour of it for the officers who change hair.

### 15.7 Recommendation

**Worth one test with Zhao Yun, on the stock pages, with stock cloth and stock head. Decide about all 41 after it,** when the visible gain and the hours per officer are known. The gain is rounder armour, hands and plates near the camera. It is not a new look, so it comes after the extra outfits if time is short. The player needs pack 316445. Without it the stock body stays.

The mesh converter is the same as for the extra outfits (stage 1 in section 10), so each helps the other. Meng Huo (`dlc:912`) was not looked at.

| Step | Content | Size |
|---|---|---|
| A | **Zhao Yun as one loose file** `mods/action/unit/model/P10_Chouun.g1m`: near level from DW8 on the stock pages, stock head, cloth, far level and skeleton | M |
| B | A better automatic map, cuts at stock seams, and a small table for the pieces it gets wrong | M |
| C | All officers, with a contact sheet of both outfits for each. The time per officer is not known yet | L |
| D | Optional: the DW8 heads | M |

**Test A for the author:** one battle with Zhao Yun in outfit 1 and one in outfit 2. Look at the seams of the cape and the neck, the hands on the spear, and the change to the far level when he is an enemy and walks away. It needs none of the hooks for extra outfits, because the archive entry is simply replaced.

If test A shows no visible gain at play distance, stop there.

### 15.8 Not established

- Nothing ran in the game: loading, moving, and the change between levels are open.
- **Writing the file.** Some counts in the file header are only understood for bodies without cloth, and 39 of the 41 have cloth. Step A should therefore keep the stock file and change only the near level's parts without cloth.
- The map was tried on 5 of 41 officers, and none is free of errors yet.
- How large the gain looks at normal camera distance.
- The seams between stock cloth and DW8 body for the other officers.
- Whether the DW8 metal is really too dark in the DW6 shader.
- The frame cost with several of these officers close together.

### 15.9 Questions for the author

1. **Head:** the stock face (exactly the DW6 officer) or the finer DW8 face?
2. **Order:** this before the extra outfits, or after them?

## 16. First converted outfit: Zhao Yun's DW8 look

`tools/dw8/dw8_outfit.py` writes `body.g1m` and `texture.g1t` from the player's own files: DW8's `base:738` and the stock `P10_Chouun.g1m`. The author played it: the model on the select screen and in a battle works and looks good.

    python -I tools/dw8/dw8_outfit.py make <DW8 folder> base:738 <P10_Chouun.g1m> <out folder>
    python -I tools/dw8/dw8_outfit.py check <P10_Chouun.g1m> <out folder>

### 16.1 What is in the files [high]

| | DW8 look | Stock Zhao Yun |
|---|---|---|
| Body file | 612,440 bytes | 477,000 |
| Texture file | 1,398,140 bytes, one page 1024x1024, 9 mips | 873,852, two pages |
| Draws per level | 14, of which 2 see-through (hair) | 15 and 12 |
| Triangles per level | 12,228 | 5,332 and 2,930 |
| Joints per draw | 25 at most | 32 |
| Palette matrices per level | 112 | 101 and 68, the most in stock 153 |

- **Skeleton:** the 128 base joints of the stock file, unchanged. The five joints of his own cloth and hair string (128-132) are left out, because the chunks that use them are.
- **No `ONUN` and no `LLOC`** (cloth, collision). Two playable officers have none either: Xiahou Yuan and Guan Ping.
- **Two levels and two shadow groups.** Both levels draw the same vertices. No stock file shares buffers between levels, but the loader treats them as one plain list (`FUN_00665800`, `FUN_00665a00`, `FUN_006645c0`). [high for the loader, med for the renderer]
- **`FM1G` matters:** the game works out the size of the model's memory block from these counts (`FUN_006699a0`). For the two officers' bodies without cloth the rule is exact, and the 45 with cloth differ only in word 0 and in 21-30, which count cloth (Zhang He also in 31): words 0 and 2 are the number of skeletons, 1 and 31 the joints of both, 3 the matrices; the others as in `g1m_write.fm1g_counts`.
- **See-through parts:** DW8 does not mark them, DW6 must know them. The converter looks at the alpha of the texels each part shows. Here it finds the two hair parts.
- **Cloth faces** are partly one-sided in DW8. The converter adds the missing backs (255 triangles), since stock DW6 cloth has a back for every face. The normals of cloth vertices in the file are relative to the moving net, so the converter works them out from the shape.
- **Feet:** moved sideways only. The soles are within 0.4 of the ground at rest.

### 16.2 Shoulder plates

- Zhao Yun's moves turn and move 91 and 92 in all 432 poses measured. Against the chest they turn 36 and 48 degrees (median), the upper arms 69 and 68. The helpers 27 and 28 follow the upper arm within 3 degrees. [high]
- **Only the right plate of the DW8 look has a joint of its own, DW8's 95.** It becomes DW6's 91. The left one hangs on arm, chest and the twist helpers; nothing in this body uses DW8's 94.
- The inverse rest matrices come from Zhao Yun's own rest pose, so the correction of the Sun Jian test (`FitShoulders`) is not needed and **must not be applied** to this file.
- In the pictures the right plate lies better than with helper 27. It stands a little higher than the stock one while running and in the idle pose. The pictures use the position keys of 91 and 92 too.
- `FitShoulders` leaves this file alone by itself: it looks for 121 matrices, the file has 112.

### 16.3 Brightness

Median light of the page by gloss (alpha), weighted by surface:

| Alpha | DW8 look's page | Default (`--metal 0.5`) | `--metal 0.9` | Stock outfit 1 | Stock outfit 2 |
|---|---|---|---|---|---|
| below 136, cloth | 24 | 24 | 24 | 26 | 23 |
| 136-150 | 43 | 44 | 45 | 50 | 42 |
| 150-170 | 51 | 59 | 64 | 70 | 57 |
| 170-200 | 71 | 93 | 111 | 119 | 99 |
| 200 and more | 89 | 133 | 167 | 167 | 159 |

Cloth is as light as in DW6. Only the metal is darker; DW8 probably makes up for it with its normal map and highlights [low]. Eyes and face are not brightened. The default gives back about half of the difference. The highlight of the game itself is not in these numbers or pictures. **Alpha:** 11-38 % of the solid surface had alpha 120-127 in DW8's page, from the compression. Stock solid parts have 0.3 % at most. The converter lifts those blocks to 128, so that DW6 cannot take them for see-through.

The look stays darker than stock Zhao Yun as a whole: more of it is leather and dark cloth.

### 16.4 Checks

- **The game's own loader accepts the file** (`tests/body_file_test.cpp`, `FUN_00665f00` with buffers in plain memory). So do all 47 stock officer bodies. The tables fit into the block with 19,776 bytes to spare; Guan Ping's stock body has 19,008. [high]
- **Every header field has a value that stock bodies have,** compared with all 47. The structure is that of Xiahou Yuan and Guan Ping. The only new values are the page size and its mip count, and the texture loader takes both from the header (`FUN_00628a10`). [high]
- Copied from stock without knowing the meaning: the light block fields besides highlight colour and power (seven 1.0, flags 0x111, three 0.0, 0xFFFF), its head 0x100, the four words before each material and the 4, 4, 4 after its page, section 0x10003, submesh word 8, and 0x00211000 in the texture header.
- Ranges, weights, joints, normals, box, groups and sizes: `check` raises on any error. Matrices agree with the stock ones to 4e-5.
- **24 clips drawn beside stock Zhao Yun with his spear** (idle, run, attacks, Musou, riding, victory): no tear, no thin sleeve, the same grip. Over 58 clips an edge grows by 15 units at most; the stock body reaches 26. Lowest point against stock: median -0.1, worst 6 lower in one act (0x168, not on the ground).
- `tests/test_body_test.cpp` was not run with these files: it has a stand-in where the game reads a G1M, so it would say nothing about them. That is why the loader has its own test.
- **Not checked offline:** the renderer, the shadow, the hair's blending order, memory in a large battle, and the horse itself (only the rider was drawn).

### 16.5 Known flaws

- The long hair and the sash are stiff. The hair stands off the back when he bends or turns his head. Its weights go over from the head to the chest within 30 units, so it bends a little.
- Making the two pieces move is **not** little work: a new record header with settings from a stock cloth, two lists DW8 does not have, a collision chunk, the 108-byte vertices and other counts in `FM1G` (section 3.5). A mistake there can crash the game, so it should be a step of its own.

## 17. More looks and more officers

State of 2026-12-24. Offline only: `check`, the rules of `src/game/outfit_files.cpp`, the game's own loader (`tests/body_file_test.cpp`) and pictures. None of this ran in the game, except slot 7 of Zhao Yun, which is byte for byte the outfit of section 16.

### 17.1 Five looks for Zhao Yun

| Slot | Look | Source | Body | Triangles per level | Loose parts | `--metal` |
|---|---|---|---|---|---|---|
| 3 | DW3 | `dlc:413` | 543,240 bytes | 11,679 | 1 cloth: hair tail | 0.5 |
| 4 | DW4 | `dlc:414` | 525,672 | 11,613 | 2 cloths: hair, sash | 0.5 |
| 5 | DW5 | `dlc:415` | 547,176 | 11,621 | 3 cloths: hair, hip, thigh | 0.5 |
| 6 | DW7 | `base:739`, second colour `base:740` | 534,108 | 11,662 | 2 cloths: scarf ends, hip; 3 strings: ponytail | 0.2, second colour 0.5 |
| 7 | DW8 | `base:738` | 612,440 | 12,228 | 2 cloths | 0.5 |

    python -I tools/dw8/dw8_outfit.py make <DW8 folder> base:739 <P10_Chouun.g1m> <out folder> --second base:740 --metal 0.2,0.5

- `--second` writes `texture2.g1t` and refuses a costume whose model is not the same file. So it takes every DW7 recolour, but of the six DW8 recolours only Zhang He's; the other five need a comparison of the texture coordinates first.
- **All five pass every check.** 24 clips each beside the stock body with his spear: same grip, no tear. Over 58 clips an edge grows by 10 to 15 units at most; the stock body reaches 26. [high]
- **Metal is a matter of the look.** The DW7 page is already light (median 89-114 on glossy parts, stock 70-167). With 0.5 the breastplate went near white, so slot 6 has 0.2 (95-138). The others gain from 0.5. A rule that picks the value from the page would save 200 decisions. [med, no game picture]

What looks wrong, in pictures:

| Look | Flaw |
|---|---|
| DW3 | The thin hair tail at the nape stands out stiffly to the back and up. From the front it can look like a horn beside the head |
| DW4 | The sash behind the legs is stiff. In a wide stance a narrow slit shows between its upper and lower part. Otherwise the cleanest of the five |
| DW5 | The white cloth at the hip hangs to one side and stays there, also when he stands. The thin hair tail stands off the back |
| DW7 | The long ponytail stands far off the back like a hook; the two scarf ends are stiff. In a wide stance the dark trousers come through the short skirt at the left hip in a few spots |
| DW8 | Section 16.5 |

The stiff parts can reach through the ground in the lowest pose found (act 0x168, hip at 35 instead of about 100): by 40 units (DW3, the hair tail), 30 (DW7), 19 (DW5), 9 (DW4) and 10 (DW8); the stock body by 4.

### 17.2 The DW8 look for all 41 officers

**40 of 41 convert and pass** `check`, the rules of `outfit_files.cpp` and the game's loader. Bodies are 510 to 847 KB, 11,037 to 15,960 triangles per level, at most 30 joints per draw. [high] All were drawn in an idle and an attack pose beside the stock body; hands, feet, faces and skirts are in place. [med]

| Officer | Problem | Reason and proposed fix |
|---|---|---|
| **20 Zhang He** | refused at first ("unexpected skeleton"), **solved in 18.8** | His skeleton has 127 base joints: joint 81, a small face joint below the head, is missing (only the stock meshes of Xu Zhu and Xiahou Yuan use it, no converted one). The table from joint number to place has a hole there and everything behind it is one lower. See below |
| 25 Huang Gai | **corrected:** the left shoulder plate followed the hips | See "Shoulder plates by officer" below |
| 35 Dong Zhuo | small, left as it is: 38 vertices of the boots are up to 2.7 units below the ground at rest | See "Dong Zhuo's boots" below |
| all | stiff cloth and strings; most visible: Lu Bu's two long feathers, the capes of Liu Bei, Cao Cao and Taishi Ci, Huang Gai's braid | Section 3.5 |
| all | `--metal 0.5` was not looked at officer by officer | 17.1 |

**Found and corrected on the way:** strings whose space is not the parent joint of their record were put in a wrong place. Xu Zhu's gourd floated beside his leg, and Lu Meng and Ling Tong had a displaced part. The rule in 3.5 fixes it for all looks.

**Zhang He, the proposal:** give the converted body the missing joint, with the values of another officer's joint 81, and move the numbers behind it up by one. Then the body is like all others: 128 base joints, a table without a hole. Neither the checker nor the converter's joint map needs an exception. A trial made this way passes `check`, the rules of `outfit_files.cpp` and the game's loader, and stands right in the pictures. [high for the checks] The moves name joints by number through that table [`docs/formats/g1a.md`], so his own moves should find the same joints as before. [med: that nothing else in the game, or in the mod's code for outfits, expects his 127 or the same first joints as in his stock body has not been read] The other way, keeping 127, needs a change in `outfit_files.cpp` and a number table in the converter.

**Shoulder plates by officer.** In the skeletons of Xu Zhu, Huang Gai and Wei Yan joint 92 is not a shoulder plate: it hangs on 89, and 89 on the hip. The converter now looks at the officer's own skeleton (`strays`): an arm or shoulder joint that does not hang from the shoulder of its side (23 or 24) is not used, and its part goes to that shoulder. There most officers have their joint 92 anyway. A test with the upper arm (26) instead looked worse: the plate stands on edge when the arm hangs.

- Checked for all 41 officers, both sides: upper arm, forearm, hand and their helpers (25-28, 31-34, 39, 40) and the plates (91, 92). Joint 92 of these three is the only one that strays. Zhang He was checked with the inserted joint 81. All other joints the converter uses hang the same way in every officer. [high]
- Touched looks: Huang Gai DW8, DW3 and DW4; Wei Yan DW7 with its recolour, DW3 and DW4. Xu Zhu has the odd joint, but no look of his uses it. [high]
- The other 39 converted DW8 bodies and Zhao Yun's five come out byte for byte as before. [high]
- The six bodies pass `check`, the rules of `outfit_files.cpp` and the game's loader. In six poses each the plate now stays on the arm. [med: pictures with the generic move set, not in the game] It is stiff on the shoulder, so in some poses it stands close to the chin, or a gap opens below it.

**Dong Zhuo's boots.** His knees stand 5.4 units lower in DW6 than in DW8. A part of the mesh moves by the sum of what its joints move. His DW8 boots hang on the calf by up to 0.5 down to the sole, so those vertices go down 0.5 x 5.4 = 2.7 units, although the foot itself is not lowered. [high] No other officer has a vertex more than 1 unit below the ground from this: the knee moves less, or the soles do not hang on the calf (Xiahou Yuan: 5.3 units lower, no such soles). A clean rule would let the calf's move fade out from the knee to the ankle. It would change nearly every body, also the one the author has played, so it was not done for one officer. Worth doing together with the next change that touches all bodies.

## 18. Hair

The author's result in the game for the looks of DW7, DW3 and DW4: the models are good, the hair is not. DW7's ponytail and DW3's tail stand off; DW4's hair "looks chopped off".

### 18.1 A better stiff shape (`--hair`)

**Why it was wrong.** In the fighting stance the head is turned far against the chest. Hair that keeps DW8's rest shape and goes over from the head to the chest then lies in a wrong place. Measured over 14 frames (stance, run, attacks): "covered" is the share of hair vertices with body, collar or plate outside of them, "gap" the mean distance to the body inside. [high for the offline pose]

| Look | Stance, before: covered, gap | Stance, with `--hair` | Run, before | Run, with `--hair` |
|---|---|---|---|---|
| DW3 (slot 3) | 0 %, 22 | 8 %, 5 | 0 %, 22 | 0-6 %, 4-5 |
| DW4 (slot 4) | **52-56 %**, 3-4 | 20-21 %, 4 | 51-54 %, 3 | 17-20 %, 4 |
| DW5 (slot 5) | 18-19 %, 11 | 19-22 %, 3-4 | 16-20 %, 11 | 19-21 %, 3 |
| DW7 (slot 6), with the locks at the temples | 9-12 %, 14-15 | 13-16 %, 5 | 9-10 %, 14-15 | 12-15 %, 5 |
| DW8 (slot 7) | 46-49 %, 9 | 12-14 %, 5 | 41-56 %, 8-10 | 4-11 %, 5-6 |
| Stock string, stiff, for comparison | 45-55 %, 3-4 | | 50-62 %, 4 | |

So DW4's hair was there, but more than half of it was in the back and under the collar. The head itself counts as body here, so some covered hair at the root is normal. The stock string would be just as deep if the game did not move it.

**What `--hair` does.** It hangs the hair up in ten frames of the officer's own moves: from the root down, tilted outwards until it is clear of the body. Then it takes the one rest shape and the weights on head, neck and chest that come closest to all ten; the stance counts most. Without the option every body comes out byte for byte as before. Checked on Zhao Yun's five looks and three other officers. [high]

**What stays.** The hair is still stiff. In attacks that throw the head back the mean gap is up to 11 units and single points stand off by up to 26. Only Zhao Yun was made with it. The five bodies pass `check`, the rules of `outfit_files.cpp` and the game's loader; they were not seen in the game.

### 18.2 The records of moving cloth and strings

Read in the decompiled exe and compared with all 41 stock officers: 62 cloths and 93 strings, no exception. [high unless marked]

| Address | What |
|---|---|
| `FUN_006649b0`, `FUN_00663630`, `FUN_00663860` | read `ONUN`; cloth (kind 1), strings (kind 2) |
| `FUN_00665c60` | reads `LLOC`: groups {id, number of shapes}, shape 0x60 bytes |
| `FUN_0065a4a0`, `FUN_0065ac10`, `FUN_0065b1d0` | cloth: create, update, put back to rest |
| `FUN_00656810`, `FUN_00657de0`, `FUN_00657850` | string: create, update, put back to rest |
| `FUN_006607f0`, `FUN_006608f0` | follow the two extra lists |

**Cloth record,** 0x54 bytes, then the arrays:

- Words: 0 parent joint, 1 points, 2 pinned points (always the first ones), 3 and 4 length of the two extra lists, 5 collision groups, 8 number of a joint palette of the mesh (section 0x10006), 9 gravity, 12 stiffness against bending across, 13 along, 14 against shearing (springs between the opposite corners of each mesh; not between the fixed row and the next), 15 longest stretch, 16 friction, 17 steps per second (times the u16 at 0x48). With a longest stretch of exactly 1 a stiff net slides off to one side (section 18.11). What the settings from word 9 on do is taken from how the code uses them. [med]
- Points: 16 bytes each, all of them, **then** links of 24 bytes each: neighbours before and after across, before and after along (-1 = none), distance across, distance along.
- Pinned points: 48 bytes with normal, four weights, their number, and four places in palette 8.
- **Extra list 1:** the first point of every chain along the cloth, that is each point without a neighbour before it along. **Extra list 2:** the first point of every chain across, without the pinned row. The game walks each chain and keeps the distances in it. Both lists follow from the links.
- Third list: the numbers of the `LLOC` groups the cloth collides with. At the start only groups with id 1 are active (`FUN_00654440`).

**String record,** 0x40 bytes, then the arrays:

- Words: 0 parent joint, 1 joint at the end or -1, 2 points, 3 collision groups, 4 gravity, 5 air drag, 6 extra weights at the tip, 7 stiffness against twisting, 8 and 9 against bending, 10 longest stretch, 11 friction [med], 12 steps per second (times the byte at 0x34). Names of the settings from word 4 on: [med].
- A point has 32 bytes: joint, three zeros, length, width, thickness, zero. It is a small box, and its joint's x axis points along it. DW8's points have the same fields, and the x axis is right there too.
- DW8's string header has the same order in words 0-12.

**DW8's `VNUN` cloth** has the same points, links and pinned points. Word 3 is the number of collision groups, **word 4 the palette that the pinned points name:** their four bytes are places in it, not joint numbers. [high: read as joint numbers, every net hung on the root of the hips and flew off when the hips turned; as places they hang right] Word 5 is the gravity [med].

**Settings to start with:** Zhao Yun's own hair string has gravity 1, drag 1, twist 3, bending 10 and 10, stretch 1.5, 60 x 2 steps. DW8's ponytail has gravity 2 and 50 for all three. His own cape has gravity 1, stiffness 3, 3, 3, 60 x 3 steps.

### 18.3 What the skeleton needs

Read in the decompiled exe [med]; the counts and orders were compared with all 41 stock bodies [high].

- **128 is a limit for the base joints only.** `FUN_00663fd0` counts them as all joints minus the accessory layers, and only they go into the pose buffer on the stack (`FUN_00687160`, 0x1800 bytes = 128 x 48).
- **One accessory layer per string, in the same order,** its number = points - 1. The string's joints follow each other, each a child of the one before, the first a child of the record's joint. All 93 stock strings do this.
- The moves do not touch these joints. The string takes their rest pose from the skeleton and writes the finished matrices to the joint numbers itself (`FUN_006549a0`). So the mesh palettes may name them.
- Vertices of a string part are in the space of the joint in the second word of the part's palette entries, the same rule as in DW8 (3.5). [med: from the numbers in the files, the places were not measured] Mostly it is the parent joint; six strings of Sima Yi, Zhuge Liang and Ling Tong have another. The mesh group entry of a string has type 2 and the string's number, that of a cloth type 1.
- **Memory:** the game takes the size of its block from `FM1G` and does not compare it with the chunks. With cloth or strings: word 0 = 2 x layers, 1 = 2 x joints, 31 = 2 x length of the joint number table (the same but for Zhang He), 3 = matrices, 21 `LLOC` groups, 22 shapes, 23 strings, 24 their collision groups, 25 their points, 26 cloths, 27 their collision groups, 28 points, 29 pinned points, 30 length of both extra lists. Exact in all 41 bodies.
- One command of the pose code (`FUN_00687160`, number 14) copies **all** joints into that buffer of 128. Stock bodies with strings would overrun it too, so it is probably not used for officers. [low]

### 18.4 What `outfit_files.cpp` must do for moving hair

This list comes from the code that moves the cloth and from the shader that draws it (18.6). [high for the reading, med that nothing is missing]

**Nothing has to be relaxed.** 256 joints, 16 layers, `LLOC` and `ONUN` are accepted, and stock bodies with strings pass. These checks are missing and are needed before such bodies are allowed from outside:

1. `FM1G` equals the numbers above, counted from the chunks. Otherwise the game writes past its block. This is a gap already today.
2. `LLOC` and `ONUN` close to the byte, each kind at most once; every joint in them exists.
3. Cloth: pinned points at most the number of points and at least 1; links -1 or a valid point; **no ring in the links along or across,** or the game never returns; list 1 and 2 hold valid points; collision group numbers below the `LLOC` count; the palette exists and the pinned points stay inside it.
4. Strings: at least one point; collision group numbers below the `LLOC` count (`FUN_00654440` looks them up unchecked, for cloth and strings alike); joints as in 18.3; the entry in the skeleton's number table is not -1, because the game does not look.
5. Mesh groups of type 1 and 2 name a cloth or string that exists.
6. All settings are finite numbers, lengths, steps and step size above 0.
7. **At most 40 points per cloth.** The shader has room for 40, and stock uses up to 40.
8. What a cloth vertex names, in the layout of 18.6: a vertex on the net (its second row of names is not all zero) names only points of its own cloth. Any other vertex has four indices that are 3 x a place inside the draw's palette, and weights that add up to 1 (18.6).
9. The first palette entry of a cloth's draw is the cloth's own parent joint, and the space joint of every entry is that joint too.
10. Sizes of a string's points are above 0. Neighbours in the links name each other. The list of layers in the skeleton agrees with the strings (18.3).

`tools/dw8/moving.py` (`check`) tests all ten on what the converter writes. The number of collision shapes needs no limit of its own: the game sizes its list and its work space from the record. Zhao Yun's DW7 look has up to 38 on one part, stock at most 17. All memory for cloth and strings together stays in the stock range: 67 to 84 KB for the converted bodies, 70 to 85 KB for seven stock officers. [high, counted in the offline run]

### 18.5 Running the game's cloth and string code offline

`tests/cloth_run_test.cpp` maps `DW6_WIN.exe`, loads a body with the game's own loader and lets the game's code move cloth and strings through a list of poses. `tools/dw8/cloth_frames.py` makes the poses from a motion file.

- `0x654A20` creates the container; five arguments: poses, model object, heap, 0, thread flag. Each frame: `0x654820(container, 1)`, `0x653340(object, poses)` for every cloth and string, `0x654C70(container, level, seconds)`. `0x6549A0` writes the strings back into the joint matrices.
- In an object: +0xB4 parent joint, +0xBC collision on, +0xFC number of active shapes, +0x158 the points in the space of the parent joint. When the body jumps, the game puts a part back to its rest shape by itself (byte 0x73B200).
- Shapes: kind 0 is an oval (half axes, then the axes times those), kind 3 a bounded plane that keeps points on the side of its third axis. The list grows when needed (`0x653980`).

**Zhao Yun's stock body** (cape and hair) over 945 frames of stance, run, five attacks, fall, lying and jump: no invalid number, no write outside the blocks, hair at most 1.14 times its length in stance and run and 1.92 while lying, cape at most 1.50, which is its own limit. Without collision the hair hangs 3 degrees from straight down, with it 34. It looks like the game. [high for the offline run]

### 18.6 How the game draws cloth

Read in the game's shader `ActionRCSTD`. [high]

- A vertex on the net has four weights across (0,0), four along (1,0), and 4 x 4 numbers of points in (2,0), (4,0), (11,0) and (5,5). (7,0) and (10,1) are the slopes of both directions. The place is the weighted sum of the 16 points, plus the fourth value of the normal times the direction (slope along) x (slope across): so one net carries a front and a back, or a tube of hair.
- If (4,0) is all zero the vertex is fixed: it follows up to four joints like any skinned vertex. Its place is (0,0) in the space of the cloth's joint, (1,0) has the four weights and (2,0) the four joints as 3 x palette place. **The weights must add up to 1. With zeros the vertex lands at the origin of the map.** In the 41 stock bodies all 2,116 fixed vertices add up to 1, and half of them follow two or three joints.
- DW8's cloth vertices follow the same rule, number for number. The stiff version (3.5) leaves out the thickness along the normal. That makes its hair flat and lets the two layers of a front cloth lie in one another.

### 18.7 Moving hair and cloth (`--moving all`)

`moving.py` turns DW8's strings and nets into DW6's records and builds the skeleton layers, matrices and `FM1G` for them. `--moving` with numbers moves only those parts.

- **Lengths, points, links, pinned joints and collision shapes are DW8's.** Every costume has shapes made for its own hair and cloth; they are moved onto the DW6 joints and added behind the officer's own groups. Only groups with id 1 are taken, the ones that count all the time. **Left out for now:** groups with another id. The game adds and drops those at run time (`0x654520`); Zhao Yun's own cape has one with a plane at the root of the body (id 2) and one with large ovals (id 3). The converted parts do not have them, so in those states, which were not identified, cloth can go where the stock cape would not.
- **Gravity, drag and stiffness are DW6's,** from Zhao Yun's hair and cape, Diaochan's head cloth and Sun Quan's hip cloth. Other values were not tried in the game.
- Nets with more than 40 points get fewer rows and columns through the same surface: DW5's 88 and DW7's 50 become 40.
- Locks in front of the ears collide with the head only. In DW6's stance the chin is at the shoulder, and one lock lay on it.
- Without the option every body comes out byte for byte as before (Zhao Yun's five looks and three other officers).

| Look | Moves | Longest stretch: stance, run, attacks, fall |
|---|---|---|
| DW3 (slot 3) | tail | 1.02, 1.12, 1.11, 1.12 |
| DW4 (slot 4) | hair; back cloth | 1.10, 1.24, 2.25, 1.76 |
| DW5 (slot 5) | tail; hip cloth; cloth at the thigh | 1.07, 1.29, 1.78, 1.98 |
| DW7 (slot 6) | ponytail, two locks; scarf, front cloth | 1.04, 1.32, 1.90, 2.24 |
| DW8 (slot 7) | tail; front cloth | 1.05, 1.36, 1.55, 1.99 |

**Corrected 2026-12-25:** the first version of these six bodies (with Zhang He's) wrote no weights for the 1,920 fixed vertices, so each cloth would have had spikes to the origin of the map. The checks and the loader did not see it, and the picture tool ignored the weights. Now the weights and all their joints come from DW8, `check` tests them, and the pictures follow the shader. The movement of the nets did not change.

**Also corrected:** the first version added a back to nearly every face. DW8 has its own back, a little apart from the front, so the added one lay at the place of another face with the same facing, which flickers: 48, 64 and 146 faces in the DW5, DW7 and Zhang He bodies. Now the faces are DW8's: 0, and 2 of 514 for Zhang He, as in DW8 itself. DW8's faces leave small openings from some sides: 6 % of the visible tail in the DW3 look (one or two pixels in a small picture), 2.2 % of the cloths in DW5, 1.7 % for Zhang He, below 1 % in the others. The stiff version had this fault too; repaired, see 18.9.

**Corrected again, later on 2026-12-25:** in these files the cloth stood off the body where the two meet, by up to 3 units for Zhao Yun. Repaired, see 18.10.

The game's own hair and cape reach 1.92 and 1.50 on the same frames. All five bodies pass `check`, the rules of `outfit_files.cpp` as they are now, the game's loader, and 945 frames at 60 and 472 at 30 pictures a second. Files: `extracted/tests/outfits_hair/moving/10/<slot>/`.

**Seen in the game by the author (2026-12-25), on the select screen and in battle:** the DW7 look "looked great", the DW4 look is "not perfect but acceptable", Zhang He's DW8 look "worked great". **Not verified:** riding and cutscenes. In fast attacks a cloth can still pass through a leg or an arm.

### 18.8 Zhang He

`whole` in `dw8_outfit.py` gives his skeleton the missing joint 81 (17.2) as a copy of its neighbour. All his other joints keep number, parent and rest pose. Over 192 clips (the shared spear moves, a set of `PtnMotion03` and his own file) every joint stands where it does with the stock skeleton, to the last digit, and no clip names joint 81. [high] His DW8 look passes the same checks: stiff in `extracted/tests/outfits_all/20/7`, moving in `extracted/tests/outfits_hair/moving/20/7`. The author played the moving one: "worked great".

### 18.9 All officers: stiff cloth repaired, moving cloth for every look (2026-12-25)

**Stiff cloth no longer flickers.** `cloth_places` now places a cloth like the game's shader, with the distance along the normal, and a face gets a back only where the net has no other layer behind it (`lone_sides`, `backs`; the rule of more_outfits.md, section 18). One thing is different from Strikeforce: DW8 can draw the front and the back of one net as two draws (Xu Huang, net 10000), so the search goes over all draws of a net.

Share of the visible body with two layers less than 0.02 units apart, all 41 officers, `extracted/tests/outfits_all_fix/<officer>/7`:

| | Before | Now |
|---|---|---|
| Xu Huang | 22.07 % | 0.055 % |
| Xiao Qiao | 16.6 % | 0.069 % |
| Sima Yi | 14.3 % | 0.049 % |
| Cao Pi | 13.5 % | 0.081 % |
| Lu Xun | 9.1 % | 0.122 % |
| Officers above stock's highest value, 0.18 % | | 3: Cao Cao 0.51, Zhang Liao 0.23, Zhen Ji 0.21 |

Cao Cao's rest is DW8's own: 146 triangles stand twice in one rigid draw, with the same places, normals, UVs and weights, so both give the same pixel and cannot flicker. [high] In Zhang Liao's look, too, most of it is faces that DW8 has twice at one place with the same UVs, some of them turned round. Openings are at most 1.05 % (Zhang Fei). Textures are the same bytes as in `outfits_all`.

**Xiahou Yuan (18) and Guan Ping (33) can have moving cloth.** Their stock bodies have no chunk `LLOC`. They get one with the version and header words of the other 39 (`2100`, kind 1, version 2). The game reaches shapes only through the group numbers of a cloth or string (`FUN_00654440`, `FUN_00654520`), and creates the cloth from the body's own records (`FUN_00654A20`). [high for the reading; not seen in the game]

**Cloth in the older chunk.** Six of 240 looks have nets as kind 1 in `ONUN`, with DW6's two extra lists before the collision groups: DW8 Huang Gai (base:786), DW7 Gan Ning (base:733) and Lu Bu (base:758), dlc:269, dlc:607, dlc:688. `moving.read` takes them now; the first three were built, pass the file check and ran with the game's cloth code. A string joint can have a size of 0 there, which becomes 0.05. The mesh groups count them from 0 like strings; the shader tells them apart.

**A fault found by the file check.** Making a net smaller (more than 40 points) could leave a vertex that lies exactly on a row of the net with four zeros as its second row of points. The game takes that as the sign of a fixed vertex. 12 of the 41 bodies had 2 to 26 such vertices; `outfit_files.cpp` refused them all, `moving.check` did not see them. Repaired, and `check` tests it. No body made before had one, and the five looks of Zhao Yun and Zhang He's come out byte for byte as before.

**Which settings?** Counted: frames in which a net is stretched over 1.5 times, without the links between two fixed points. Those follow the pose of the arm or leg and can be twice as long in the stance; the rest of the net stays at 1.0 to 1.1. The settings of `moving.CLOTHS` hold for the DW8 looks. Those of the officer's own stock cloth are better for two, Lu Xun (200 to 13 frames) and Huang Zhong (24 to 1 and 24 to 8): `STOCK_SETTINGS`. They are worse for Zhang He (35 to 118), Diao Chan, Sun Jian and Zhou Tai. The choice is now made for each net and stands in `SETTINGS` (18.10).

**Corrected later on 2026-12-25:** the DW8 files of this section have open seams, up to 8.6 units at rest; the evolved ones do not. The new DW8 files are in `outfits_all_looks` (18.10).

**All looks.** Points of each net; bold = more than 40, gets fewer rows and columns. "Stretched": frames over 1.5 of the worst net, in stance, run, five attacks, jump, fall and charge at 60 pictures a second; officers without a full motion file of their own ran with that of the sword general. "Sleeve gap": how far a seam of the *stiff* evolved body stands off the body, middle over all frames, in units (import_multiraid2.md, 3.3); it is 0 in the moving one.

| Officer | DW8: nets | DW8: strings | Stretched | Evolved: nets | Evolved: strings | Settings | Stretched | Stiff: gap |
|---|---|---|---|---|---|---|---|---|
| 0 Xiahou Dun | 21 **56** **56** **49** 16 16 | – | 105 of 1189 | 35 | – | usual | 30 of 1189 | 0.0 |
| 1 Dian Wei | 15 **88** | – | 65 of 1166 | – | 4 | – | – | – |
| 2 Sima Yi | **45** 35 **45** 20 20 20 20 10 10 | – | 22 of 955 | **49** 16 16 32 **42** | – | usual usual usual usual usual | 0 of 955 | 8.2 |
| 3 Zhang Liao | 21 25 12 | – | 1 of 1068 | 30 | 5 | source | 26 of 1068 | 1.4 |
| 4 Cao Cao | **90** 30 | – | 92 of 1078 | **56** | – | source | 1 of 1078 | 3.0 |
| 5 Zhou Yu | **96** **42** **70** 28 | – | 34 of 993 | **42** 20 | – | usual usual | 0 of 993 | 22.0 |
| 6 Lu Xun | **80** | – | 13 of 1032 | **48** 15 | – | stock source | 37 of 1032 | 6.7 |
| 7 Sun Shang Xiang | 8 8 **52** 12 | – | 13 of 986 | 27 | – | usual | 2 of 986 | 0.8 |
| 8 Gan Ning | **54** **42** | – | 97 of 972 | 12 20 | 1 1 1 1 1 | source usual | 1 of 972 | 0.2 |
| 9 Sun Jian | **84** 20 | – | 8 of 1053 | 15 30 | – | usual usual | 84 of 1053 | 2.1 |
| 10 Zhao Yun | 18 21 | – | 39 of 945 | – | – | – | – | – |
| 11 Guan Yu | 40 **56** 28 12 12 35 | – | 33 of 1131 | 30 15 | – | usual usual | 11 of 1131 | 0.0 |
| 12 Zhang Fei | 9 20 | – | 0 of 1058 | – | – | – | – | – |
| 13 Zhuge Liang | 10 10 24 35 20 20 32 28 32 | – | 121 of 1168 | 20 20 40 | 5 5 3 4 | usual usual usual | 3 of 1168 | 14.5 |
| 14 Liu Bei | **77** 21 12 12 12 12 | – | 114 of 969 | **56** | – | stock | 0 of 969 | 0.5 |
| 15 Diao Chan | 36 18 10 32 **90** **88** 6 6 | 2 2 | 81 of 986 | 35 | – | usual | 6 of 986 | 0.0 |
| 16 Lu Bu | **49** **49** 26 26 25 30 16 | – | 215 of 1010 | – | 6 6 | – | – | – |
| 17 Xu Zhu | – | 6 6 2 | – | **42** | 3 | usual | 0 of 986 | 9.8 |
| 18 Xiahou Yuan | 10 **50** | – | 0 of 986 | 16 | – | usual | 0 of 986 | 4.5 |
| 19 Xu Huang | **49** **56** 14 14 | – | 33 of 986 | **42** | 4 | source | 1 of 986 | 0.0 |
| 20 Zhang He | 40 24 8 | 1 1 | 35 of 986 | 24 24 | 1 | usual usual | 0 of 986 | 3.5 |
| 21 Cao Ren | – | 6 | – | – | 7 | – | – | – |
| 22 Cao Pi | **45** **45** 9 | – | 30 of 986 | 12 12 **45** | 4 | usual usual usual | 2 of 986 | 39.6 |
| 23 Taishi Ci | 15 | – | 0 of 986 | – | 3 | – | – | – |
| 24 Lu Meng | 35 35 | 3 6 | 38 of 986 | 20 36 | – | source usual | 146 of 986 | 0.0 |
| 25 Huang Gai | 20 18 20 20 | 6 | 18 of 986 | 9 | – | source | 84 of 986 | 5.4 |
| 26 Zhou Tai | **77** 27 **48** | – | 3 of 986 | **60** | 4 | usual | 307 of 986 | 8.1 |
| 27 Ling Tong | **44** 16 | 3 | 1 of 986 | 30 | 3 3 3 | stock | 0 of 986 | 0.0 |
| 28 Sun Ce | 15 21 | – | 22 of 986 | 36 | 5 | usual | 1 of 986 | 6.8 |
| 29 Sun Quan | 20 16 16 **63** 9 9 10 | – | 8 of 986 | – | – | – | – | – |
| 30 Ma Chao | **80** 21 36 8 8 | – | 38 of 986 | 30 | – | source | 2 of 986 | 0.4 |
| 31 Huang Zhong | 35 **80** **56** **42** | – | 94 of 986 | 30 | – | usual | 0 of 986 | 11.1 |
| 32 Wei Yan | **44** 6 | – | 90 of 986 | – | 6 4 | – | – | – |
| 33 Guan Ping | 20 **50** **55** | – | 81 of 986 | 15 15 | – | source source | 84 of 986 | 0.0 |
| 34 Pang Tong | **56** 35 20 20 | 9 4 5 | 26 of 986 | 16 16 | – | usual usual | 0 of 986 | 43.5 |
| 35 Dong Zhuo | 16 **72** | – | 2 of 1168 | – | 7 7 1 | – | – | – |
| 36 Yuan Shao | **45** 20 25 8 8 | – | 55 of 986 | **42** | – | usual | 0 of 986 | 0.0 |
| 37 Zhang Jiao | 36 12 12 25 25 8 8 | – | 5 of 986 | 35 35 40 | – | usual usual usual | 3 of 986 | 30.1 |
| 38 Zhen Ji | 30 **50** 25 | – | 46 of 986 | – | 3 | – | – | – |
| 39 Xiao Qiao | 16 **72** 9 9 15 12 | – | 55 of 986 | – | – | – | – | – |
| 40 Yue Ying | 15 14 **63** 10 24 10 10 | 3 3 | 22 of 986 | 35 | – | usual | 5 of 986 | 0.0 |

- Files: `extracted/tests/outfits_dw8_moving/<officer>/7` (41) and `extracted/tests/outfits_sf_moving_all/<officer>/8` (37). The evolved Zhao Yun, Zhang Fei, Sun Quan and Xiao Qiao have no moving parts; their files from `outfits_sf_fix` stay as they are.
- All 78 pass `check`, the file check (77614db), the game's loader, `extra_outfits_test` with Meng Huo off and on, and the game's cloth code at 60 and 30 pictures a second without an invalid number. [high]
- **Memory for cloth and strings:** stock 65 to 83 KB, evolved up to 84, DW8 up to 94 (Sima Yi 94, Zhuge Liang 93, Diao Chan 92, Lu Bu 88). Bodies in memory: stock up to 564 KB, DW8 up to 878 (Diao Chan). Whether a battle with several of these has a limit was not established.
- **To watch in the game:** Zhou Yu's cloth at the thigh (28 points; over 2 in 26 frames of fast attacks, highest 5.6), Lu Bu's front panel (215 frames over 1.5, 11 over 2), and the evolved Zhou Tai's hip cloth (307 frames, highest 2.0). For comparison, the stock bodies have up to 109 such frames.
- **Strings** are not in the "Stretched" column. Frames over 1.5: Xu Zhu's two on the head 108 and 138 of 986 (highest 4.8), Yue Ying's earrings 126 and 112 (highest 7.8, links of only 0.4 and 0.6 units; stock Yue Ying 128, highest 5.0), Ling Tong's at the hip 110, Pang Tong's on the hat 72 (highest 3.1).
- **Evolved Dong Zhuo's chains** at the hat have a first link of 19 instead of 11 units all the time: the shape around the head pushes them out. Without the shapes they hang inside the back, so they stay. Wei Yan's hair does the same a little (1.3 times).
- **Other looks:** 146 of the 240 looks in the game and its packs have a net with more than 40 points. Only Zhao Yun's five were built moving.
- **Time:** 3 to 6 seconds for a body, 8 to 16 with the run at 60 and 30 pictures. All 78 took 7 minutes with two processes.
- `tools/wo3u/orochi_body.py` still uses the old `cloth_normals` and `both_sides`: 0.35 % of Orochi's visible body has two layers at one depth, in two see-through parts. That is twice stock's highest value and far below what these looks had. Not changed.

### 18.10 The four older looks for everybody, and closed seams (2026-12-25)

Outfit numbers 3 (DW3), 4 (DW4), 5 (DW5), 6 (DW7) and 7 (DW8) for all 41 officers, `extracted/tests/outfits_all_looks/<officer>/<3-7>`: 199 looks, all from the base game and the three costume packs, nothing from Empires. **Not in the DW3 pack:** Cao Ren, Cao Pi, Zhou Tai, Ling Tong, Guan Ping, Yue Ying.

One command for all: `make ... --moving all --points 118 --metal auto`.

**Closed seams.** DW8's arms, neck and waist have other lengths than DW6's. The body moves onto DW6's skeleton vertex by vertex with its weights (`shifts`), but a moving cloth used to move with its one joint. So the seam was open at rest, typically 1 to 3 units: 31 of the 41 DW8 looks and 36 of the DW7 looks had more than 0.3 (Zhang Jiao DW8 8.6, Guan Yu 6.4, Xiahou Yuan 6.2, Zhang Liao 6.0). Now each fixed vertex moves with its own weights and each column of a net with its fixed point (`moving.Cloth`, `shift`), a string's fixed end in the same way. A net with fewer columns also mixes the weights of its fixed points; the evolved looks keep the nearest one's, so their files stay byte for byte as delivered. [high]

- **The old measure hid the fault.** It looked for points that touch in OUR rest pose, which leaves out just the open seams. `cloth_seams.py` looks for points that are welded in DW8's own rest pose (closer than 0.05) and measures them in ours. `make` refuses a look with more than 0.3; the old code fails that check for Pang Tong DW3, Zhang Jiao DW8 and Guan Yu DW8.
- **7,434 pairs in the 199 looks.** With the same weights on both sides the widest is 0.05, at rest and in the stance, the run and three attacks.
- **Open by DW8's own weights at rest,** by name in `KNOWN`: Huang Gai DW7 3.0 (root of the braid), Zhang Jiao DW3 and DW4 1.4 (hair at the neck), Sima Yi DW8 0.9 and DW7 0.7, Gan Ning DW5 0.6.
- **Above 2 units in motion, also DW8's own weights** (highest, middle over all frames): DW7 Zhang Liao 22.0, 5.0; Pang Tong 15.5, 2.5; Sun Quan 11.7, 2.0; Huang Gai 7.0, 3.8; Sima Yi 4.8, 2.2. DW3 Xiahou Yuan 13.2, 1.6 (one frame of a spin that turns the waist by 152 degrees); Zhang Jiao 12.4, 5.4; Lu Bu 2.8, 0.9. DW4 Zhang Jiao 13.4, 9.3; Huang Gai 2.6, 1.6; Lu Meng 2.1, 1.1. DW5 Gan Ning 2.7, 1.0. DW8 Lu Meng 14.1, 2.7; Yuan Shao 4.0, 0.9; Sima Yi 3.0, 1.1. Mostly one or two points of a plume, lock or braid that lie against the body; no slit in the pictures of the eight that were looked at closely.
- The evolved looks have no such fault: Strikeforce's skeleton stands like DW6's (62 seams, all closed).

**Points.** `--points 118` thins large nets until all together have about 118, the most a stock body has; a large net keeps at least 20. Rest shape of Diao Chan's DW7 look against the full nets: middle 0.2 units, 95 % under 1.6, highest 2.9.

**Settings.** A letter for each net in `SETTINGS`: usual, firm (`moving.FIRM`: more stiffness against bending and across) or those of the stock cloth on that joint. Chosen by a run of each: frames stretched over 1.5 and 2 times, folding in length and width, points inside the collision shapes. Another letter than usual only where its score is better by 0.15 or more: 106 of the 199 looks. [med: small changes of the net turned the choice round for a few looks, so the difference is often small.] Zhao Yun's DW7 look keeps the usual ones, with which the author played it.

**Zhao Yun's DW4 hair** was weaker than his DW7 ponytail for two reasons: it is a broad sheet that lies on the shoulders with only 4 collision shapes (the ponytail hangs free and has 25), and the usual settings of a head cloth, from Diao Chan's headscarf, have no stiffness against bending, so the sheet folded into a strand. Firm: in fast attacks it no longer collapses (length from root to tip, 5th percentile: 12.3 instead of 8.2 units); in the stance and the run both look nearly alike. The source has no more shapes to give, so it still goes into the shoulder plate.

**Metal.** `--metal auto` takes the largest value up to 0.5 with which at most 2.5 % of the surface gets near white. It gives the values set by eye for Zhao Yun's five looks. [med for the others]

**Smaller things.** No weights on the root joints 0 and 1 (one point of Gan Ning's DW7 neck). At most 15 moving strings: each is a layer of the skeleton and the loader takes 16 with the body's own; Lu Meng's DW4 look has 16 tassels, one stays fixed. Some DW8 bodies draw the same triangles twice at the same place with the same weights (Cao Pi DW5 4.7 % of the visible body, Taishi Ci DW7 2.3 %, Sun Jian DW5 1.3 %, Taishi Ci DW4 1.0 %, Zhou Tai DW4 0.6 %, Dong Zhuo DW5 0.6 %): equal depth, so no flicker. [med: not seen in the game]

| | Looks | Triangles near: average, highest | Cloths | Cloth points | Strings | MB |
|---|---|---|---|---|---|---|
| Stock | 41 | 4,950, 5,713 | 1.5, 4 | 30, 118 | 2.3, 8 | |
| 3 DW3 | 35 | 12,804, 15,595 | 3.4, 8 | 83, 140 | 0.9, 6 | 71 |
| 4 DW4 | 41 | 10,270, 14,774 | 3.3, 6 | 78, 117 | 1.6, 15 | 79 |
| 5 DW5 | 41 | 10,215, 13,477 | 3.4, 6 | 77, 118 | 1.0, 5 | 79 |
| 6 DW7 | 41 | 11,853, 15,003 | 3.1, 11 | 72, 142 | 1.8, 7 | 81 |
| 7 DW8 | 41 | 12,019, 14,829 | 3.8, 9 | 82, 160 | 0.4, 3 | 83 |

The cloth code of the game, run offline, takes 0.42 to 0.58 ms a frame for stock bodies and 0.40 to 0.94 for these, the test program's own share included. [med: DW8 looks before the point budget]

Cloths, their points, strings; longest stretch of a net over all frames (the worst single link):

| Officer | DW3 | DW4 | DW5 | DW7 | DW8 |
|---|---|---|---|---|---|
| 0 Xiahou Dun | 4, 115, 0; 2.0 | 3, 102, 0; 2.0 | 3, 75, 0; 1.7 | 3, 100, 0; 2.1 | 6, 113, 0; 2.0 |
| 1 Dian Wei | 2, 35, 0; 2.0 | 2, 36, 0; 2.0 | 1, 18, 0; 2.0 | 1, 15, 0; 1.4 | 2, 55, 0; 3.1 |
| 2 Sima Yi | 4, 87, 2; 1.9 | 5, 104, 1; 2.0 | 5, 114, 3; 2.7 | 6, 110, 3; 1.6 | 9, 160, 0; 2.0 |
| 3 Zhang Liao | 4, 104, 0; 3.3 | 3, 70, 0; 2.0 | 3, 72, 0; 2.0 | 2, 65, 1; 4.0 | 3, 58, 0; 1.4 |
| 4 Cao Cao | 2, 54, 0; 2.7 | 3, 76, 0; 2.3 | 3, 69, 2; 2.0 | 2, 75, 0; 3.7 | 2, 66, 0; 2.4 |
| 5 Zhou Yu | 3, 115, 0; 2.9 | 3, 106, 0; 2.2 | 3, 107, 2; 2.6 | 3, 96, 1; 2.6 | 4, 118, 0; 5.2 |
| 6 Lu Xun | 6, 90, 2; 2.0 | 5, 116, 2; 2.4 | 5, 84, 2; 1.9 | 1, 36, 2; 1.6 | 1, 40, 0; 2.0 |
| 7 Sun Shang Xiang | 2, 64, 2; 2.2 | 1, 16, 2; 1.5 | 2, 24, 2; 1.9 | 1, 36, 3; 2.4 | 4, 68, 0; 2.0 |
| 8 Gan Ning | 2, 32, 0; 1.1 | 4, 84, 1; 2.2 | 2, 70, 3; 2.0 | 1, 15, 7; 1.5 | 2, 76, 0; 2.5 |
| 9 Sun Jian | 3, 95, 0; 2.0 | 3, 81, 0; 2.0 | 2, 76, 2; 2.2 | 2, 65, 0; 1.8 | 2, 60, 0; 1.9 |
| 10 Zhao Yun | 1, 18, 0; 1.2 | 2, 60, 0; 2.0 | 3, 89, 0; 2.6 | 2, 60, 3; 1.9 | 2, 39, 0; 2.5 |
| 11 Guan Yu | 7, 126, 0; 2.0 | 6, 115, 0; 2.5 | 6, 108, 0; 3.1 | 5, 115, 0; 2.5 | 6, 105, 0; 1.9 |
| 12 Zhang Fei | 3, 81, 0; 2.0 | 3, 101, 0; 2.2 | 3, 76, 0; 2.0 | 5, 82, 0; 2.0 | 2, 29, 0; 1.4 |
| 13 Zhuge Liang | 2, 40, 2; 1.2 | 4, 100, 4; 3.1 | 6, 107, 0; 1.7 | 7, 120, 3; 2.0 | 9, 154, 0; 2.0 |
| 14 Liu Bei | 2, 76, 0; 2.1 | 5, 97, 2; 2.9 | 3, 86, 0; 2.7 | 1, 40, 3; 1.7 | 6, 109, 0; 2.1 |
| 15 Diao Chan | 6, 116, 0; 2.0 | 5, 113, 6; 2.0 | 3, 111, 5; 2.5 | 8, 140, 5; 1.9 | 8, 116, 2; 1.9 |
| 16 Lu Bu | 5, 107, 1; 2.6 | 3, 74, 2; 2.0 | 3, 57, 4; 1.4 | 4, 114, 2; 2.5 | 7, 136, 0; 2.5 |
| 17 Xu Zhu | 2, 29, 2; 2.0 | 1, 20, 3; 2.0 | 1, 15, 0; 1.5 | 3, 90, 1; 3.0 | 0, 0, 3; – |
| 18 Xiahou Yuan | 2, 56, 0; 1.7 | 2, 60, 0; 1.7 | 3, 85, 0; 3.7 | 2, 64, 0; 1.5 | 2, 50, 0; 1.4 |
| 19 Xu Huang | 3, 112, 0; 3.7 | 2, 75, 2; 1.9 | 3, 106, 0; 2.6 | 4, 112, 0; 2.0 | 4, 100, 0; 1.9 |
| 20 Zhang He | 2, 70, 3; 2.6 | 2, 36, 1; 1.7 | 2, 80, 1; 1.9 | 0, 0, 3; – | 3, 72, 2; 2.0 |
| 21 Cao Ren | no costume | 1, 16, 0; 2.0 | 1, 15, 1; 1.7 | 2, 27, 0; 1.7 | 0, 0, 1; – |
| 22 Cao Pi | no costume | 2, 73, 1; 2.2 | 3, 77, 0; 2.0 | 3, 98, 1; 1.8 | 3, 89, 0; 1.9 |
| 23 Taishi Ci | 2, 39, 0; 1.8 | 4, 81, 1; 1.9 | 3, 48, 0; 1.9 | 2, 48, 1; 1.7 | 1, 15, 0; 1.2 |
| 24 Lu Meng | 3, 95, 0; 2.0 | 2, 55, 15; 2.2 | 6, 108, 1; 2.6 | 3, 107, 1; 1.8 | 2, 70, 2; 2.0 |
| 25 Huang Gai | 6, 118, 0; 1.8 | 6, 110, 1; 1.6 | 2, 50, 1; 1.8 | 2, 40, 1; 1.9 | 4, 78, 1; 1.9 |
| 26 Zhou Tai | no costume | 1, 40, 0; 1.5 | 4, 92, 0; 2.0 | 0, 0, 1; – | 3, 107, 0; 1.8 |
| 27 Ling Tong | no costume | 3, 107, 0; 2.0 | 4, 90, 1; 2.0 | 0, 0, 5; – | 2, 56, 1; 1.5 |
| 28 Sun Ce | 3, 80, 0; 1.9 | 5, 92, 1; 1.9 | 3, 85, 2; 2.5 | 11, 142, 1; 2.0 | 2, 36, 0; 1.9 |
| 29 Sun Quan | 2, 80, 2; 3.0 | 4, 117, 0; 2.0 | 6, 117, 0; 1.9 | 3, 72, 1; 1.7 | 7, 115, 0; 1.9 |
| 30 Ma Chao | 1, 36, 0; 1.9 | 3, 75, 0; 2.0 | 6, 104, 1; 2.0 | 2, 57, 1; 1.8 | 5, 113, 0; 2.0 |
| 31 Huang Zhong | 4, 80, 1; 2.3 | 5, 106, 0; 3.1 | 5, 112, 0; 2.3 | 3, 87, 1; 2.6 | 4, 106, 0; 2.2 |
| 32 Wei Yan | 5, 112, 0; 1.9 | 3, 96, 7; 2.0 | 1, 16, 1; 1.2 | 3, 71, 0; 1.6 | 2, 46, 0; 2.2 |
| 33 Guan Ping | no costume | 2, 41, 0; 1.8 | 3, 45, 0; 1.5 | 2, 76, 2; 2.1 | 3, 100, 0; 2.0 |
| 34 Pang Tong | 8, 140, 0; 2.5 | 4, 107, 6; 2.5 | 5, 76, 0; 1.7 | 3, 72, 5; 2.3 | 4, 111, 3; 2.1 |
| 35 Dong Zhuo | 2, 76, 6; 2.0 | 5, 49, 0; 2.0 | 3, 51, 0; 1.5 | 1, 36, 2; 2.0 | 2, 52, 0; 1.2 |
| 36 Yuan Shao | 3, 108, 1; 2.8 | 6, 114, 1; 1.7 | 1, 36, 1; 1.5 | 9, 141, 2; 1.9 | 5, 101, 0; 2.5 |
| 37 Zhang Jiao | 6, 118, 3; 1.9 | 3, 90, 0; 2.0 | 6, 114, 2; 1.9 | 6, 112, 4; 2.2 | 7, 118, 0; 1.5 |
| 38 Zhen Ji | 2, 73, 1; 2.2 | 3, 62, 3; 1.6 | 3, 68, 3; 1.5 | 1, 36, 2; 1.8 | 3, 95, 0; 3.0 |
| 39 Xiao Qiao | 5, 114, 2; 1.5 | 5, 74, 3; 1.5 | 4, 90, 0; 2.0 | 4, 76, 1; 1.6 | 6, 101, 0; 3.3 |
| 40 Yue Ying | no costume | 2, 56, 2; 2.0 | 6, 118, 2; 2.0 | 3, 96, 6; 2.3 | 7, 118, 2; 2.0 |

**A second row close to the fixed one** (`Cloth.crowded`). Huang Zhong's DW4 look, front cloth on the left thigh: the fixed points hang on hip and thigh, DW6's wide stance pulls them twice as far apart as in the rest pose, and the second row, one unit below, went 10 units to the side all the time (stretched 14.8 times, the knee came through). Other settings, and leaving out its collision shapes one by one or all, changed nothing. With 3 x 5 instead of 4 x 6 points it hangs properly; over 1.5 times in 1 frame of 986. No other net of the 199 looks is built like this.

**Known weak spots.** Wide sleeves (Zhuge Liang, Guan Yu and Pang Tong DW4 or DW8, Xiao Qiao DW3) lie inside the arm's shapes for 15 to 42 % of their points.

**Not verified:** none of the new files ran in the game. All pass `check`, the file check, `extra_outfits_test` without added officers, with Meng Huo and with all four, and the game's cloth code at 60 and 30 pictures a second.

### 18.11 Clothes that fit, hair that stays on the head, one command for all (2026-12-25)

The author saw the 199 looks in the menus: Cao Cao and Cao Pi "struggle to fit in their outfits", Xiahou Dun's long hair is wrong. Seen offline in the pose of the selection screen (`<officer>*.bin2`, 8 seconds with the game's cloth code) next to DW8's own body in the same pose. Three causes, all in the converter, and not only for these three officers. [high: measured; the result not yet seen in the game]

**1. Joints that stand elsewhere in the body (`shifts`).** Way B moves the mesh by the difference of the joint places. That is right where a limb is longer, wrong where the two games put a joint at another spot of the same body:

| Joint | DW8 | DW6 | What it did |
|---|---|---|---|
| Collar bones | 5 units from the middle | in the middle | everything on them went 5 units inwards and 2 up: collars, yokes and shoulders too narrow |
| Chest, neck | 3 and 1 units behind the axis | on the axis | chest pushed forward |
| Head | nose tip 0.5 to 1.8 above the joint | 3.0 to 4.4 | head 2.6 units too low, chin in the collar |

Now collar bones go half as far sideways as the upper arm and as high as it, chest, neck and head stay on the axis, and the head goes up by 1.6 % of the joint's height (`IN_SKULL`).

**Since 2026-12-26 each officer has his own number for the head (`HEAD_UP`).** The author still found the DW3 and DW4 clothes of Cao Cao and Cao Pi too big. The fix above had not been in the installed files, and one rule for all was not enough either: the head stood up to about 5 units too low, so the collar covered the chin and the clothes looked large. The size of the heads is right within 2 to 4 %. Now the whole face of the look is laid on the face of the officer's stock body and the height is taken from that. Over outfits 3 to 7 the faces are within 0.3 units for nearly all; Guan Ping and Xu Chu +0.8, Dong Zhuo +1.6 and Yue Ying -1.0 were looked at and left. [high: measured; not yet seen in the game] Meng Huo, Jiang Wei and Da Qiao (built by their kits) and Diao Chan's gown still have the old height.

**2. Shoulder plates like wings (`plates`).** DW6's joints 91 and 92 have moves only for officers with plates of their own; in the stock bodies only Sun Jian, Zhao Yun, Liu Bei, Lu Bu, Xiahou Yuan and Xiao Qiao use them. Where the joint hangs from the collar bone it turns 3 to 20 degrees while the arm goes down by 40 to 95, so DW8's plates stayed in the T-pose. Koei's DW6 bodies for DW8 pair 94 and 95 with 91 and 92 (Sun Jian, Xiahou Yuan) or with the arm helpers 27 and 28 (Cao Ren, Gan Ning). So: hanging from the arm -> 91, 92 as before; from the collar bone -> 27, 28. This changes 46 looks: Xiahou Dun DW7; Sima Yi DW4; Zhang Liao all; Cao Cao DW3 to DW7; Guan Yu DW3, DW7, DW8; Diao Chan DW8; Xu Huang DW7, DW8; Zhang He DW3, DW7; Cao Ren DW5 to DW8; Cao Pi DW7; Lu Meng DW4 to DW8; Huang Gai DW3, DW4, DW8; Zhou Tai DW8; Ling Tong DW4; Sun Ce DW3, DW7; Wei Yan DW3 to DW7; Dong Zhuo DW4, DW7, DW8; Yuan Shao DW3, DW4, DW5, DW8; Yue Ying DW4. With raised arms the plates do not go into the head (looked at: Cao Cao, Cao Pi, Yue Ying, Xiahou Dun).

**3. Hair that slides off to one side (`SLACK`).** Diao Chan's headscarf has 1.0 as longest stretch, and our 143 head nets took it over. With stiff settings the limit works against the net's own shape: from the second row on the whole net moves sideways, 6 to 12 units for Xiahou Dun, even in the rest pose without any shape to collide with. That was the straight ledge and the black hollow behind the ear. From 1.05 on there is no slide, and the hair is not longer (1.01 of the rest length). Now at least 1.1. Diao Chan's DW3 braid also changed from usual to firm: it lay on a shoulder shape and stood off in an arc. Xiahou Dun's long hair in DW3 and DW4 has settings of its own (`HEAVY`, letter `h`): twice the gravity, stiffness 5/5/5. Firm hair followed the turned head and stood off at an angle in the menu; now it falls over the shoulder. In run and attacks it gets a little narrower than before (width 0.66 to 0.69 of the rest width in the worst twentieth of the frames, before 0.84). The slide figures below were measured before this last change of two nets.

| Measure over the 199 looks | Before | After |
|---|---|---|
| Upper body: share of the surface squeezed below 0.85 or stretched above 1.2 of DW8's rest pose, median | 15.7 % | 0.5 % |
| The same: Cao Cao, Cao Pi, Xiahou Dun | 14 to 22 % | below 1 % |
| Head nets: sideways slide in the rest pose, median | 1.3 | 0.4 |
| Head nets that slide more than 2 units (rest are locks that stand off at rest and fall) | 64 of 145 | 41 |
| Head nets in the menu pose: height from root to tip, share of the length | 0.81 | 0.82 |
| All 677 nets in stance, run and attacks: score of 18.10 (less is better) | 0.430 | 0.434 (no real change; head nets alone 0.504 -> 0.482) |

- **What stays above 10 % is Dong Zhuo** (35 to 54 %): DW6 gives him a longer belly and shoulders 8 units wider on each side. A real difference in build; it looks right, only the collar of his DW4 look is tall.
- **DW8's own weights:** Xiahou Dun's DW5 hair hangs 60 % on the chest. DW6's menu pose turns the head far, and a corner shows at the back of the head; DW8's own mesh has the same corner in that pose.
- **Pages (`texture.g1t`) are the same as before,** byte for byte; only `body.g1m` differs.
- **Jiang Wei and Da Qiao** are built with the same functions (`tools/newchars/kit.py`); their kits get the fix with the next build. Offline Da Qiao's neck comes out of the collar and both have wider shoulders.
- The evolved Strikeforce looks use neither of the three; six were built again and are byte for byte the same.

**One command for all looks:**

    python -I tools/dw8/dw8_outfit.py all <DW8 game folder> <folder with DW6 bodies> <out folder> [--looks 3,4] [--officers 0,4] [--jobs N]

It finds the looks itself: from the packs the player has (officer without a pack look = left out) and from the base game. It writes `<officer>/<outfit number>/`, prints `n/of all ...` for each finished look, and a look that fails does not stop the others (exit code 1). It runs below normal priority and reads the archive index once per process. The same bytes as `make` (28 files compared). Files appear under their name only when complete.

**Time.** 85 % went into packing the pages again after brightening. `g1t_write._color_block` is written out by hand now, with the same bytes. One look takes 4.2 s instead of 8.9 on the author's PC; all 199 with 6 processes 3 min 41 s, before about 8 minutes.
