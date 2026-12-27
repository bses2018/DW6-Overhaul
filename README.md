# Dynasty Warriors 6 Overhaul

A mod for the PC version of Dynasty Warriors 6 (`DW6_WIN.exe`, 2008). It brings the game up to date: modern and ultrawide resolutions, controller support with the right button icons, anti-aliasing, better shadows, draw distance and HDR. It also ports the PS2 version's extra content into the PC game: the six PS2 characters with their movesets and Musou modes, the five PS2 maps and the PS2 battles. That content is converted on your machine from your own PS2 disc.

Nothing from KOEI's games is included. The overhaul ships its own code and converters; every game file it adds is built from the discs and game you own.

## What you get

| Area | What the overhaul does |
|---|---|
| Resolution | The game's own **Options > Graphics** list holds Native (any shape), 1280x800 (Steam Deck), 1080p, 1920x1200, 2560x1080, 1440p, 3440x1440, 3840x1080, 4K, 5120x1440 and 5K. Resolutions above your monitor's are downsampled (supersampling). |
| Wide screens | Ultrawide (21:9), super-ultrawide (32:9), 16:10 and Steam Deck show more of the battlefield instead of black bars. The HUD, menus and movies stay in a centred 16:9 frame (or stretch). **Field of view** setting. |
| Image quality | FXAA or SMAA on the 3D scene (the HUD stays sharp), optional MSAA of the battle view, 16x anisotropic filtering, shadow resolution up to 8192 and stable shadows, longer draw distance and character detail, fog distance, FSR 1 upscaling of the movies. Modern GPUs get the real HIGH graphics preset. |
| Frame rate | Battles at your display's refresh rate (120, 144, 240 Hz and up) at normal game speed: the game still updates 60 times a second, and the camera, officers, horses and soldiers are blended between updates. Menus and movies stay at 60. |
| HDR | RenoDX-based HDR with peak brightness, paper white and highlight settings (needs ReShade, see below). |
| Controllers | Xbox 360/One/Series, DualShock 4, DualSense, Switch Pro and most others through SDL3: up to 4 pads, hot-plug, rumble, no rebinding. Console button layout by default. Menu prompts show PlayStation, Xbox, Switch or keyboard icons to match the device you used last. |
| Loading and stability | **Fast loading** (on by default): the game's archive reader no longer pauses after every 1 MB it reads, so stages and menus load in a fraction of the time. Engine fixes: stages with more than 20 areas are read in full, a shadow caster without a model no longer stops the shadows of the rest of the stage, and out-of-range camp and map coordinates are guarded instead of read past the tables. |
| Gameplay options | Renbu overhaul (Renbu stays at your unlocked maximum, toggle), Musou-full glow on or off, the enraged aura during Tome attacks, and more. |
| PS2 content | Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao and Yue Ying with their PS2 movesets and weapons, available from the start as on the PS2 (without the PS2 content they are unlocked the PC way, as in the stock game). Their six Musou modes with story text, art, banners and movies. The five PS2 maps (Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting). The seven PS2 battles on existing maps. The PS2 dialogue at the shared stages. The 24-battle Free Mode. The PS2 voices and battle music. |
| Added officers (optional) | Each with a place of their own in the character select screen, made from the game they come from: **Meng Huo** (Dynasty Warriors 6: Empires), **Jiang Wei** and **Da Qiao** (Dynasty Warriors 8, Musou Orochi Z, Warriors Orochi 3 Ultimate Definitive Edition) and **Orochi**, **Orochi X**, **Da Ji**, **Kiyomori Taira**, **Sun Wukong**, **Tadakatsu Honda** and **Keiji Maeda** (Warriors Orochi 3 Ultimate Definitive Edition). |
| Movesets (optional) | Another weapon with its own moves, looks and four weapons for an officer, chosen in the launcher, all from Dynasty Warriors 8: Lu Bu's halberd, Guan Ping's great sword, Wei Yan's double voulge, Xiahou Dun's podao, Dian Wei's axe, Lu Xun's twin swords, Sun Ce's tonfas, Huang Zhong's bow, Xiahou Yuan's bow and rod, Dong Zhuo's bombs, Sun Shang Xiang's wheels, Taishi Ci's twin rods, Ling Tong's nunchaku, Zhen Ji's flute, Zhou Tai's curved sword, Da Qiao's staff and, still experimental, Meng Huo's gauntlets. |
| Music menu | A list of battle themes on the loading screen. Each battle starts with its own music unless you pick another; the special themes still cut in. With Warriors Orochi 3 Ultimate Definitive Edition its tracks are in the list too. |
| Save editor | In the launcher: the level and the ordinary weapons of every officer, within what the game itself gives. Mythic weapons and king horses still have to be won. Your saves are backed up first. |
| Your PS2 progress | In the launcher: choose your PS2 memory card, and your officers, weapons, horses, stories and records come over. |
| Outfits (optional) | Up to six more outfits for the 41 officers: the looks of Dynasty Warriors 3, 4, 5, 7 and 8, and the evolved forms of Strikeforce. |
| Small extras | The real attack effects of the PS2 characters (from Dynasty Warriors 6: Empires), golden pictures for the True king horses and the mythic weapons, a finer ground for the five PS2 maps (four from Empires, Jie Ting from Warriors Orochi 3 Ultimate Definitive Edition), and the own bodies of the Demonic Red Hare and Matsukaze (from Warriors Orochi 3 Ultimate Definitive Edition). |
| Movies | The Xbox 360 versions of the cutscenes (1280x720, higher bitrate, 5.1 sound) from your 360 disc. |
| Textures | Optional AI-upscaled textures for stages, officers, weapons, UI and effects (from a download or made on your GPU). |
| Japanese voices | Dialogue, battle shouts and grunts. Optional, from your own copy of the Japanese PC release or of the Japanese PS2 disc (either one is enough). No North American PS2 disc needed. |

The settings are in the overhaul's own in-game menu: **click both sticks (L3+R3)** or press **F10**. **LB/RB** switch pages, **left/right** changes a setting, **X / Square** puts it back to its default, **B** or **Start** closes. Every setting is explained. With ReShade installed, the same settings are also on the DW6 Overhaul tab of ReShade's menu (**Home**). Settings are saved in `dw6overhaul.ini` in the game folder. What is installed (added officers, extra outfits) is switched in the launcher, not in this menu: [docs/overhaul_menu.md](docs/overhaul_menu.md) lists those keys.

The full feature list, with what each feature needs and how far it has been tested, is in [docs/features.md](docs/features.md). Every change to how the engine runs (bug fixes, performance, limits), with addresses and how to find the same code in other Koei games, is in [docs/engine_fixes.md](docs/engine_fixes.md).

## What do I need?

**Only this:** a PC with Windows 10 or 11, and **Dynasty Warriors 6 for PC, the English release**. With that alone you get every resolution, high frame rates, HDR, better controls and anti-aliasing, the fixes and the in-game menu.

**Everything else is optional.** Some extras are made on your own PC from other games you own; no files of those games are in the download. No other game? Leave them out and press Next.

| If you own ... | ... you also get |
|---|---|
| **Dynasty Warriors 6, PlayStation 2** (North American disc) | Six officers with their own movesets and stories, five maps, seven battles, voices, music, movies |
| **Warriors Orochi 3 Ultimate Definitive Edition**, Steam | Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu, Keiji; outfits of Dynasty Warriors 3, 4, 5 and 7; evolved outfits; 129 music tracks |
| **Dynasty Warriors 8: Xtreme Legends Complete Edition**, Steam | Other weapons and movesets for 17 officers; outfits of Dynasty Warriors 8. With Warriors Orochi 3 Ultimate Definitive Edition: Da Qiao |
| Nothing more, just the page **HD pack** of the launcher: made by your graphics card, or as a free download | Sharper stages, officers, weapons and menus |
| Dynasty Warriors 6, Xbox 360 | The movies in HD |
| Dynasty Warriors 6: Empires, PlayStation 3 (European disc) | Meng Huo (needs the PlayStation 2 disc too), true attack effects of the PS2 officers |
| Shin Sangoku Musou 5, Japanese PC or PlayStation 2 release | Japanese voices |
| Musou Orochi Z, Japanese PC release | With both Steam games: Jiang Wei. Da Qiao's fans, attack effects for the officers from Warriors Orochi |
| Warriors Orochi 2, Xbox 360 (North American disc) | English voices of the officers from Warriors Orochi |

Discs have to be disc images (`.iso`) or folders with their files; PlayStation 3 discs have to be decrypted. HDR also needs [ReShade](https://reshade.me) (free) and an HDR display. Free space: 1 GB for the overhaul with the PS2 content, up to 20 GB with all movies and textures, and 20 GB more while it installs.

## Install in four steps

1. **Unzip** the download anywhere and start **`DW6 Overhaul.exe`**.
2. **Your games:** it finds your games by itself. If the PC game has a green tick, press **Next**.
3. **What you want:** leave it on **Recommended**, or choose **Everything**. Press **Next**.
4. Press **Install**, wait until it is finished, then press **Play**.

In the game, click both sticks (L3+R3) or press F10 for the overhaul's menu. To take it out again: **Help > Uninstall** in the same window. Your saves stay.

## Requirements in detail

- **Windows 10 or 11.**
- **Dynasty Warriors 6 for PC, the English PC release** (`DW6_WIN.exe` with the data files `LINKDATA_UK.IDX/.BIN`). The overhaul patches one exact build of `DW6_WIN.exe`. The launcher checks the exe (its build stamp and checksum) and tells you if yours is different.
- **Optional, each unlocks more:**
  - **PS2 disc, North American release (SLUS-21774)**, as an .iso or as a folder with the disc's files. Needed for all PS2 content. Other regions (PAL, Japanese) are not supported: the converters read fixed places in the US disc's program file. Make a full dual-layer dump; without the second layer, everything but the PS2 movies still works. A folder works for everything when it holds both movie files, `LINKMOV0.BIN` and `LINKMOV1.BIN` (the second is on the disc's second layer).
  - **Xbox 360 disc**, as an .iso or as the extracted disc folder (`default.xex` and `movie\`), for the HD movies.
  - **The Japanese PC release** (Shin Sangoku Musou 5, installed), for the Japanese voices. It works without the PS2 disc; with the PS2 voices, the PS2-only lines are added in English unless you also give the Japanese PS2 disc (the North American PS2 disc has no Japanese track).
  - **The Japanese PS2 disc** (Shin Sangoku Musou 5 Special, either of its two discs, as an .iso or a folder with its files), for the Japanese voices. On its own it is enough: every Japanese line, the original game's and the PS2-only ones, is converted from it. Its voices are 22 kHz, so the PC release sounds clearer: with both, the PC release is used for the original game's lines and the PS2 disc only for the PS2-only lines. The battle shouts come from the same sources; this disc has 680 of the 755, so a few sounds of the generic officers and soldiers stay English. Only its voice and sound files are read; the North American disc is still needed for the PS2 content.
  - **The Dynasty Warriors 6: Empires disc for the PS3, European release (BLES-00540)**, as a decrypted .iso or a folder with the disc's files, for Meng Huo, the true attack effects of the PS2 characters and the finer ground of four PS2 maps.
  - **Dynasty Warriors 8: Xtreme Legends Complete Edition** (Steam), for its own outfits, Jiang Wei, Da Qiao and the movesets of 17 officers. Without Warriors Orochi 3 Ultimate Definitive Edition it also gives the outfits of Dynasty Warriors 7, and those of 3, 4 and 5 from the costume packs (DLC) you own.
  - **Warriors Orochi 3 Ultimate Definitive Edition** (Steam), for the outfits of Dynasty Warriors 3, 4, 5 and 7, the evolved outfits, Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu, Keiji, Jiang Wei, Da Qiao, the Demonic Red Hare, Matsukaze, 129 tracks for the music menu and the finer ground of Jie Ting.
  - **Musou Orochi Z** (Japanese PC release), for Jiang Wei; it also gives Da Qiao her fans, and Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu and Keiji attack effects from that game (without it they have similar ones of Dynasty Warriors 6) and a few more Japanese lines.
  - **Warriors Orochi 2** (Xbox 360, North American disc), for the English voices of Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu and Keiji.
  - **Dynasty Warriors: Strikeforce** (PS3, decrypted .iso or folder), for the evolved outfits if you do not have Warriors Orochi 3 Ultimate Definitive Edition.
  - **ReShade with full add-on support**, for HDR ([reshade.me](https://reshade.me); not included).
  - **HD textures:** a graphics card with Vulkan to make them yourself (the launcher measures how long yours takes), or the texture pack download.
- **Disk space:** about 1 GB in the game folder for the PS2 content, plus about 5 GB for the 360 movies, 3 GB for the PS2 movies and 9 GB for the textures. While it installs, it also needs about 20 GB of temporary space in `dw6overhaul_install\` inside the game folder, where it converts and assembles the files before copying them into the game. It deletes that space when the install is done. A texture pack is installed straight from the download, without a second copy.

## The install in detail

1. Unzip `DW6-Overhaul-<version>.zip` (from the GitHub Releases page) anywhere, for example next to the game, and start **`DW6 Overhaul.exe`**. The zip brings everything it needs, so there is nothing else to install.
2. **Your games.** The launcher looks for your games by itself (Steam, installed programs, next to the game). Choose the ones it did not find; only the PC game is needed. Each says straight away whether it can be used, and why not.
3. **What you want.** Everything, Recommended or Nothing with one click, or tick single parts. Everything has a one-line description, and what is missing for it is said there. Ticking something also ticks what it needs.
4. **Install.** Everything is converted first, in a temporary folder inside `dw6overhaul_install\` in the game folder; the game itself does not change meanwhile. Then the result is copied into the game. Every file it replaces is backed up first, and everything is recorded in `dw6overhaul_install\install.json`. **Stop** works at any time, and the next try goes on from there. Do not start the game until it is finished.
5. Press **Play**. A banner at the start confirms the overhaul is active.

A full install with every PS2 part and the texture pack took about 9 minutes on an 8-core desktop; each added officer takes about 5 minutes more. Expect longer on slower PCs.

**Deleting the other games afterwards** is fine. Everything that is installed lies in the folder of Dynasty Warriors 6, and playing, switching parts on and off and uninstalling need nothing else. A game is needed again only to install something more from it, to install a part again that you took out under Uninstall, or when a new version of the overhaul has a better version of a part made from it; until then the part stays as it is.

**Later**, the same window is the launcher:

- **Play** starts the game. Before that it copies your save files if they have changed (the newest 20 automatic copies are kept; you can switch this off).
- **Content** installs more, and switches installed officers and outfits on and off. That is only a switch; nothing is converted again.
- **Saves** backs up all save files together, puts a backup back, has the save editor, and brings your progress over from the PS2. **Help** has a button that resets all settings if the game does not start any more, the log, and **Uninstall**.
- **Uninstall** takes out single parts or everything, and puts the original files and settings back. Your saves stay.
- After you unzip a newer version of the overhaul, **Play** offers **Update now**: only what is new is made again.

**Fonts.** The PS2 menu text is drawn with six fonts. Courgette and Varela Round (SIL Open Font License) come with the overhaul in `tools\fonts` and are used from there, so you need not install them. Ink Free, Palatino Linotype, Segoe Print and Verdana come with Windows 10 and 11.

**Saves and the six PS2 characters.** With the PS2 content, new and existing saves get the six PS2 characters at the start, as on the PS2. Without it they are unlocked the PC way, as in the stock game. A character that a save has already unlocked is never locked again, whatever you install or remove.

**Coming from the PS2?** Saves > From the PS2 takes a memory card of PCSX2 (`.ps2`) or a single save (`.psu`, `.psv`) of the American *Dynasty Warriors 6* or the Japanese *Shin Sangoku Musou 5 Special*. The European game is not supported yet. It shows what comes over before anything is written, only ever adds to what you have, and copies your saves first. For the stories of the six PS2 characters, install the PS2 stories first, start the game once and save. A story you are in the middle of, a battle saved half-way and the ranking stay behind.

**The save files belong together:** `save.dat`, `save_ps2.dat` (the PS2 roster), `save_guests.dat` and `save_guests2.dat` (the added officers) and `save_outfits.dat` (the chosen outfits), in `Documents\KOEI\Dynasty Warriors 6\Savedata`. Installing and uninstalling never touch them. If you copy them by hand, copy all that are there.

### The command line

`dw6manager.cmd` in the unzipped folder does the same without a window (in a checkout: `python tools\manager\dw6manager.py`):

```
dw6manager check     --game "C:\Games\DW6" --ps2-iso "D:\DW6 PS2.iso"
dw6manager install   --game "C:\Games\DW6" --ps2-iso "D:\DW6 PS2.iso" --x360-iso "D:\DW6 360.iso"
dw6manager mods      --game "C:\Games\DW6" --empires-iso "D:\DW6 Empires.iso" --mods six_effects,menghuo --mod-options menghuo_unlock_in_battle
dw6manager uninstall --game "C:\Games\DW6" [--components movies_x360] [--keep-work]
```

`check` lists the components and what each still needs; `plan` shows the conversion steps without running them. `dw6manager --help` lists every option.

### Components

| Component | What it adds | Needs |
|---|---|---|
| DW6 Overhaul (required) | The overhaul itself: every feature in the in-game menu. | The PC game |
| HDR add-on | HDR output. | ReShade with add-on support, Windows HDR on |
| Large Address Aware patch | Lets the game use 4 GB of memory (one flag in the exe, the original is kept as `DW6_WIN.exe.pre-laa.bak`). | Needed by the PS2 maps and hi-res textures |
| PS2 content | Characters, movesets, Musou modes, maps, battles, Free Mode. One block: the parts depend on each other. The six PS2 characters are unlocked from the start only with this component. | PS2 disc |
| PS2 voices | The 924 PS2 voice clips, and the lines of Ma Chao, Taishi Ci and Yue Ying that were recorded again for the PS2. | PS2 disc |
| PS2 battle music | The PS2 themes of Tong Gate, Ru Xu Kou and Jie Ting. | PS2 disc |
| Warriors Orochi 3 music | 129 more tracks for the music menu on the loading screen, where you choose the music of a battle (Tab, or Y / Triangle). Without them the menu has the music of Dynasty Warriors 6. | Warriors Orochi 3 Ultimate Definitive Edition |
| Japanese voices | Japanese battle dialogue, shouts and grunts; switch it in the overhaul menu, Gameplay > Voice language, or in the launcher. With the PS2 voices, the PS2-only lines are added too: in Japanese with the Japanese PS2 disc, else in English. Installing the PS2 voices later rebuilds the Japanese bank with them. | Japanese PC release or Japanese PS2 disc (the PC release sounds clearer; with both, each is used where it is best) |
| HD movies (Xbox 360) | The 192 cutscenes at 720p with 5.1 sound. | Xbox 360 disc |
| PS2 movies | The 60 Musou-mode movies of the six PS2 characters and the Tong Gate movies. | PS2 disc (a full dual-layer .iso, or a folder with `LINKMOV0.BIN` and `LINKMOV1.BIN`) |
| Hi-res textures (pack) | AI-upscaled textures from the download. The pack also holds the files made from PS2 data (PS2 textures, the hi-res PS2 art, one PS2 movie). Those are locked: they install only with a valid PS2 disc and the PS2 content. | The texture pack |
| Outfits (six parts) | One more outfit per officer from Dynasty Warriors 3 (35 officers), 4, 5, 7 and 8, and the evolved forms of Strikeforce. | Warriors Orochi 3 Ultimate Definitive Edition for all but 8, Dynasty Warriors 8 for 8. Without the first: Dynasty Warriors 8, for 3, 4 and 5 with their costume packs, and the Strikeforce disc (without Diao Chan) |
| Meng Huo | The king of the Nanman with his own model, two outfits (seven with Warriors Orochi 3 Ultimate Definitive Edition), moveset, skill tree, pictures and English voice. He can be unlocked in battle. | The PS2 content, Dynasty Warriors 6: Empires |
| Jiang Wei | His looks and voice from Dynasty Warriors 8, moves from Musou Orochi Z, tridents and pictures from Warriors Orochi 3 Ultimate Definitive Edition. | Those three games |
| Da Qiao | Her looks and voice from Dynasty Warriors 8, pictures from Warriors Orochi 3 Ultimate Definitive Edition. She fights with her fans, or without Musou Orochi Z with the staff of Dynasty Warriors 8. | Both games |
| Orochi | Body, scythes, moves and Japanese voice from Warriors Orochi 3 Ultimate Definitive Edition. Warriors Orochi 2 adds his English voice, Musou Orochi Z his attack effects. | Warriors Orochi 3 Ultimate Definitive Edition |
| Orochi X | Orochi in his strongest form, with his own triangle attacks and Musou. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Da Ji | The fox spirit with orbs that float around her, and four outfits. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Kiyomori Taira | The fallen lord with a string of giant beads, and four outfits. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Sun Wukong | The monkey king with a staff that grows, a cloud that he rides and four outfits. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Tadakatsu Honda | The strongest warrior of the Tokugawa with his great spear, and four outfits. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Keiji Maeda | The wild man of the Sengoku era with a forked pike as tall as a horse. Better with the same two games. | Warriors Orochi 3 Ultimate Definitive Edition |
| Lu Bu: halberd | One halberd instead of the two blades, with the moves and four weapons of Dynasty Warriors 8. Installing it changes nothing yet: choose it on the page Content > Movesets. | Dynasty Warriors 8 |
| Da Qiao: staff | The staff instead of her fans, chosen in the same way. | Da Qiao, Dynasty Warriors 8 |
| Empires effects | The real attack effects of the PS2 characters where the PC game has a stand-in. | The PS2 content, Dynasty Warriors 6: Empires |
| Finer ground of Jiang Dong, He Bei, Tong Gate and Ru Xu Kou | The ground these maps have in Empires: finer paths, fields and river banks. Without it the ground is painted after the PS2 disc. | The PS2 content, Dynasty Warriors 6: Empires |
| Finer ground of Jie Ting | The same for Jie Ting, in the colours of Dynasty Warriors 6. | The PS2 content with its disc, Warriors Orochi 3 Ultimate Definitive Edition |
| Demonic Red Hare and Matsukaze | Their own bodies: a burning mane and tail, and the black horse with the silver mane. | Warriors Orochi 3 Ultimate Definitive Edition |
| King horses and mythic weapons: pictures | The True king horses and the mythic weapons get a golden background on their card, and mythic weapons a golden marker. | The PC game |
| HD textures (made on this PC) | The page **HD pack** of the launcher: your graphics card makes the same textures from your own game, and those of the added officers, outfits and maps, which no download has. It only makes what is missing and can be stopped at any time. | A graphics card with Vulkan. Real-ESRGAN is downloaded from its makers (45 MB) |

### HDR setup

1. Install [ReShade](https://reshade.me) **with full add-on support**: point it at `DW6_WIN.exe`, choose **Direct3D 9** (it installs as `d3d9.dll`), and skip the effect packages (the launcher has a button that opens the download page). The game also runs without ReShade, in SDR. Install ReShade before the overhaul, or remove and install the HDR part again afterwards: the HDR add-on component then also sets ReShade's menu to follow the controller and skips ReShade's first-run tutorial banner.
2. Turn on **Use HDR** in the Windows display settings.
3. In the overhaul menu (**L3+R3** or **F10**), switch **HDR** on, set **Peak brightness** to your display's peak (for example from the Windows HDR Calibration app) and **Paper white** to taste (203 nits is the reference).

With HDR off, or Windows HDR off, the game runs its stock shaders. While the add-on is installed the game runs borderless, which looks and performs the same as fullscreen.

**Frame counters (RTSS, Afterburner):** with the add-on, the game draws through ReShade's Direct3D 9 device and the add-on shows the picture through Direct3D 11. The overhaul skips the second, unseen present, so counters and frame limits see one present per frame. If an overlay shows about twice your refresh rate, check that `dw6overhaul.ini` has `hdr_single_present=1` under `[Display]` (the default).

## Known behaviour

- **PS2 stages keep the PS2 timers for some events.** Several PS2 scenarios bring in reinforcements or the next phase only when a timer runs out, if the faster trigger (an officer meeting, a base, a defeat) can no longer happen. For example, in the Battle of He Bei, if both of Yuan Shao's sons are defeated before "Yuan Xi sighted", Yuan Xi arrives when a 5:00 timer runs out. The PS2 version waits the same way, and the overhaul keeps it.
- **Some PS2 events need the enemy to get somewhere first.** At Jie Ting on the Wei side, Sima Yi's rockslide only falls once Shu's main force (Jiang Wan, Chen Dao and others, arriving from the south at 13:00 or after Ma Su falls) marches into the pass by the boulder slopes. Defeat Liu Bei before they get there and the battle ends without it, as on the PS2.
- **The frame rate.** DW6 runs its simulation at 60 updates a second. High frame rates come from Display > Battle frame rate (on by default, "Match the display"), which keeps the game speed; leave the separate frame rate limit at Unlimited, because a limit below 60 slows the whole game down. Switching high frame rate on needs a game restart.

## Antivirus and VirusTotal

One engine on VirusTotal flagged the 1.0.0 release zip, and Nexus Mods quarantined it for that. It is a false positive. Inside the zip, the overhaul's `dinput8.dll` was clean (0 of 69 engines); the hits were on `bin\dw6tex.exe` (3 of 69), a small console tool used only by the "make the hi-res textures on this PC" option, and on the HDR add-on (1 of 70). Since 1.0.1 `dw6tex.exe` is not in the zip, since 1.1.0 it is no download at all (the launcher does its work now), and every binary of ours carries a version resource (product name, description and version, under Properties > Details).

What the overhaul does is what game mods have to do, and what heuristic scanners also look for in malware:

- **It replaces a Windows DLL:** the game loads it by name instead of the system's DirectInput DLL.
- **It patches the game in memory:** it hooks functions of `DW6_WIN.exe` (MinHook, Detours) and writes patches into the game's code.
- **It reads controller and keyboard input.**

Also, the installer sets one flag in `DW6_WIN.exe` (Large Address Aware), and the files are new and unsigned, so scanners have no history for them.

Everything in `bin\` is built from the source in this repository; `bin\ffmpeg.exe` and `python\` are unmodified official builds, listed with their checksums in `SHA256SUMS.txt`. If your antivirus quarantines `dinput8.dll`, restore it and add the game folder as an exception, or build the DLL yourself (see Building below).

## Install by hand (only the DLL)

`powershell -ExecutionPolicy Bypass -File tools\install.ps1 [-GameDir <path>] [-Uninstall]` copies `dinput8.dll` and the HDR add-on from a build into the game folder, and turns on controller navigation in ReShade's menu. It installs no PS2 content. Delete `dinput8.dll` to return to the stock game.

When reporting a problem, send `dw6overhaul.log` (and `ReShade.log` for HDR problems) from the game folder.

## Modding: loose files

Files in `<game>\mods\` replace the matching files inside `LINKDATA_UK.BIN`; nothing is repacked.

1. Extract the archive under its real paths: `python tools\linkdata\linkdata.py extract --pc "<game>" -o extracted\pc`.
2. Copy a file you want to change to the same relative path under `<game>\mods\` and edit the copy.
3. Start the game. `dw6overhaul.log` lists every override it applied, and every file it ignored.

Loose files are plain, uncompressed data, which is what the extractor writes. A file may be larger than the original; the total growth across all files is limited to about 400 MB.

Movies are the exception to the archive layout: `mods\movie\movieNNN.mp4` or `movieNNN.wmv` replaces `movie\movieNNN.wmv`. If both are there, the MP4 is played.

- **MP4:** H.264 video with AAC sound, 16:9, up to 4K, not HDR. HEVC works too if Windows has Microsoft's HEVC extension. If an MP4 cannot be played, the game shows the WMV instead and `dw6overhaul.log` says why. 4K needs the Large Address Aware option.
- **WMV:** played by the game's own player.

## Using other mods

- **Loose-file mods** (textures, models, text, sounds) go in `<game>\mods\` as above and work next to the overhaul. The log lists every file used.
- **The installer keeps track of its own files.** If an install would overwrite a file already in `mods\` (another mod's, for example), that file is backed up first and put back on uninstall.
- **The same file in two mods:** only one copy can be used. Mods that change the files the PS2 content depends on (the character table `common\unittype.bin`, the scenario files, or the motion files of the six PS2 characters) can break the PS2 content. Install them after the overhaul and test, or leave them out.
- **Mods that bring their own `dinput8.dll`** (some widescreen fixes and plugin loaders) cannot run together with the overhaul, which is a `dinput8.dll` itself. The installer backs up the other one and restores it on uninstall. Ultrawide, field of view and frame rate are already built in.
- **Mods that patch `LINKDATA_UK.BIN` directly** keep working for every file the overhaul does not replace.
- **ReShade presets** work as usual.

## Building

Needs Visual Studio 2022 (C++ workload, x86 toolset), CMake 3.23 or newer, and git.

```powershell
# Overhaul DLL -> build\x86\src\Release\dinput8.dll
cmake --preset x86-release
cmake --build build/x86 --config Release --target dw6overhaul --parallel

# HDR add-on -> build\dist\renodx-dynastywarriors6.addon32
powershell -ExecutionPolicy Bypass -File tools\build_hdr_addon.ps1

# Texture tool for tools\upscale on its own (the launcher has it built in) -> build\x86\Release\dw6tex.exe
cmake --build build/x86 --config Release --target dw6tex

# Launcher (a 64-bit program of its own) -> build\launcher\Release\DW6Launcher.exe
cmake -S launcher -B build/launcher -A x64
cmake --build build/launcher --config Release

# Release zip -> <out>\DW6-Overhaul-<version>.zip (commit first; it packages HEAD)
python -I tools\release\make_release.py --out <out>
```

The first run of `build_hdr_addon.ps1` fetches RenoDX's submodules and installs Slang and DXC into `external\renodx\bin` with RenoDX's own setup script. The converters under `tools\` are Python 3 with the standard library only. The content pipeline is described in [docs/installer_pipeline.md](docs/installer_pipeline.md).

## Repository layout

| Path | Contents |
|---|---|
| `src/core` | DLL entry, settings (`dw6overhaul.ini`), the public C API (`include/dw6ov_api.h`), hooks, log |
| `src/game` | Patches to `DW6_WIN.exe`: resolution, aspect ratio, PS2 content, maps, movies, voices |
| `src/video` | The MP4 movie player (Media Foundation) |
| `src/gfx` | D3D9 hooks (presentation, AF, AA, shadows, limiter, texture replacement) and the in-game menu |
| `src/input` | DirectInput proxy, SDL3 gamepads and the virtual Xbox 360 pad |
| `src/hdr` | RenoDX add-on: replacement shaders and the swap-chain encode |
| `launcher` | The launcher, `DW6 Overhaul.exe` ([docs/launcher.md](docs/launcher.md)); GPL-2.0-or-later, unlike the rest |
| `tools/manager` | What installs and removes (components, added officers, texture packs), and the catalogue the launcher shows |
| `tools/build_all.py` | The content pipeline in one command, with `tools/manifest.tsv` as the expected output |
| `tools/linkdata`, `tools/ps2`, `tools/x360` | Archive and disc readers, PS2 movie conversion, 360 movie copy |
| `tools/stage`, `tools/scenario`, `tools/moveset`, `tools/anim`, `tools/weapon`, `tools/ui`, `tools/text`, `tools/audio`, `tools/bgm` | The PS2 content converters |
| `tools/ps3`, `tools/dw8`, `tools/wo3u`, `tools/woz`, `tools/strikeforce`, `tools/newchars`, `tools/outfits` | Added officers and outfits from other games |
| `tools/upscale` | The texture-upscale pipeline |
| `docs` | Features, the pipeline, file formats and reverse-engineering notes |

## Roadmap

1. **Keyboard and mouse:** mouse-look and sensible default binds.
2. **Better anti-aliasing:** TAA / DLAA.
3. More costumes, horses and characters.

## Credits

- **DW6_ARFix** (MIT), by TLin-Y: the aspect-ratio and field-of-view approach. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the licence.
- **SM5MOD** (MIT), by wxhwz: the engine fixes and the loader pause behind fast loading. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the licence.
- **Courgette** (Sorkin Type Co) and **Varela Round** (The Varela Round Project Authors), SIL Open Font License 1.1: shipped in `tools/fonts` with their licences.
- **RenoDX** (the HDR add-on framework), **ReShade** (not included; loads the add-on), **SDL3** (controllers), **Dear ImGui** (the in-game menu), **MinHook** (function hooks), **SMAA** (anti-aliasing shaders), **AMD FidelityFX FSR 1** (movie upscaling), **Real-ESRGAN** (texture upscaling) and **FFmpeg** (audio and movie conversion; the release zip bundles an LGPL build as `bin\ffmpeg.exe`): each is used under its own licence. The notices for everything the DLL, the add-on, the launcher and the converters include are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Dynasty Warriors 6 is © KOEI TECMO. This project is not affiliated with or endorsed by KOEI TECMO.

## Licence

The overhaul's own code, tools and documentation are under the MIT licence ([LICENSE](LICENSE)). The launcher (the folder `launcher/`, `DW6 Overhaul.exe`) is a program of its own under the GNU General Public License, version 2 or later ([launcher/LICENSE](launcher/LICENSE)): it is adapted from the author's Dynasty Warriors 8 launcher, which is modelled on the launcher of [OCTR-NitroFueled-PC](https://github.com/Ryu7w7/OCTR-NitroFueled-PC) by Ryu7w7. The release zip holds its source. Third-party components keep their own licences ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). No game data is included.
