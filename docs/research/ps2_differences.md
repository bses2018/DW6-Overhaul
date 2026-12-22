# PS2 (Shin Sangoku Musou 5 Special) vs PC content

Research notes, 2026-12-11. "Confirmed" means read on the cited page. "Snippet" means only seen in a search-result excerpt, because the Koei Wiki, GameFAQs and MobyGames refused automated fetches. Check those against the extracted game data.

## Which release has the content

- The PS2 version is the Japanese *Shin Sangoku Musou 5 Special* (PS2, 2008-10-02), localised as DW6 PS2 (SLUS-21774). The PSP *Special* (2009-10-22) is built on it.
- The Japanese Windows release of *Shin Sangoku Musou 5* came out on 2008-07-11, before Special. It is the PS3/360 base game. No source mentions a PC or 360 Special. (Inference from the dates: ja.wikipedia lists Special for PS2 and PSP only.)
- *Empires* (PS3/360 2009) is a different game and does not have Special's movesets.
- **So the PS2 disc in this repo is the only source of the content. There is no PC release to get.**

## Six characters with their own weapon, moveset and Musou Mode (confirmed)

Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying ([ja.wikipedia](https://ja.wikipedia.org/wiki/真・三國無双5), [en.wikipedia](https://en.wikipedia.org/wiki/Dynasty_Warriors_6)). Special has 23 Musou Modes against the base game's 17 ([Game Watch](https://game.watch.impress.co.jp/docs/news/297011.html)). Zhang He and Taishi Ci return to their DW5 weapons. Sun Ce and Sun Shangxiang become effectively unique because their clones are gone.

| Character | PC (clone group) | PS2 weapon (snippet) |
|---|---|---|
| Ma Chao | spear (Sun Ce / Zhang He / Taishi Ci) | great sword |
| Zhang He | spear | twin claws |
| Taishi Ci | spear | twin rods |
| Cao Pi | noble sword (Yuan Shao / Sun Quan) | longsword |
| Ling Tong | polearm (group unclear) | three-section staff |
| Yue Ying | bow (Sun Shangxiang) | bladed crossbow (uncertain) |

## Musou Mode stage lists (snippet, Koei Wiki)

| Character | Stages |
|---|---|
| Ma Chao | Tong Gate, Cheng Du, Jing Province, Mt. Ding Jun, Yi Ling, Jie Ting |
| Yue Ying | Chang Ban, Chi Bi, Jing Province, Mt. Ding Jun, Han Zhong, Wu Zhang Plains |
| Zhang He | Guan Du, Chi Bi, Mt. Ding Jun, Han Zhong, Jie Ting, Wu Zhang Plains |
| Taishi Ci | Yellow Turbans, Jiang Dong, Xia Pi, Xu Chang, He Fei, Fan Castle |
| Ling Tong | Chi Bi, Jing Province, He Fei, Ru Xu Kou, Fan Castle, Yi Ling |
| Cao Pi | not reliably found (He Bei, Xia Pi, Fan Castle and Wu Zhang Plains suggested) |

Confirm these from the PS2 data tables, not the wiki.

## Five added stages (confirmed, ja.wikipedia)

Battle of Jiang Dong (江東の戦い), Struggle at He Bei (河北掃討戦), Battle of Tong Gate (潼関の戦い), Battle of Ru Xu Kou (濡須口の戦い), Battle of Jie Ting (街亭の戦い). No stages were removed.

## Other differences

- Removed on PS2: swimming. Sources disagree on dueling, faction-specific soldier outfits and siege mechanics.
- Lower-detail graphics and heavy slowdown on PS2.
- No new characters on PS2. Meng Huo arrives only on PSP.

## What this means for the port

The PS2 assets are a different, lower-poly asset set on the PS2 build of the engine. The port needs:

1. PS2 archive formats decoded (motion, model, stage, script tables).
2. The six movesets: PS2 motion data retargeted onto the PC character skeletons, PS2 weapon models rebuilt or upscaled to PC quality, and the PS2 moveset logic (attack tables, hitboxes, effects) mapped onto PC's.
3. The five stages: PS2 stage geometry and event scripts, either converted or rebuilt from a PC stage that shares the area (e.g. Tong Gate and Jie Ting terrain).
4. Musou Mode entries, cutscene text and narration for the six new stories.

## Starting roster (confirmed from the PS2 ELF)

A new PS2 save unlocks 15 characters, 5 per kingdom. The new-save routine at ELF 0x291210 copies a 15 × i32 list from 0x377BE0 (file offset 0x2783E0) and, for each id, unlocks the character, its Musou row (char→row function 0x2B5FF0, see docs/re/stages.md) and its chapter-1 scenario.

| Kingdom | PS2 starting characters (PC ids) |
|---|---|
| Wei | Xiahou Dun 0, Dian Wei 1, Sima Yi 2, **Cao Pi 22**, **Zhang He 20** |
| Wu | Zhou Yu 5, Lu Xun 6, Sun Shangxiang 7, **Ling Tong 27**, **Taishi Ci 23** |
| Shu | Zhao Yun 10, Guan Yu 11, Zhang Fei 12, **Ma Chao 30**, **Yue Ying 40** |

PC `FUN_0060e5d0` unlocks only the nine unbolded ids (0, 1, 2, 5, 6, 7, 10, 11, 12). So the six new Musou characters are all available from the start on PS2. The port must unlock them for new saves and for existing PC saves.
