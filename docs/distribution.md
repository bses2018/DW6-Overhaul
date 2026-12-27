# Sharing the overhaul: installer and mod manager (design 2026-12-20, manager built 2026-12-21)

Goal (user): others can install the overhaul by supplying their own game files, including a PS2 ISO for the PS2 content. They can optionally get the high-resolution textures. In the author's words, it should work like a mod manager: each player installs the parts they want; a downloaded texture pack is pointed at and installed for them; the PS2 content stays locked unless they provide a PS2 disc.

The manager is `tools/manager/` (installer_pipeline.md §8). The components, their inputs and what each switches on are in installer_pipeline.md §8.2; every feature per component is in [features.md](features.md).

## 1. What can be shipped and what must be rebuilt on the user's machine

| Part | Size today | Origin | Ship? |
|---|---|---|---|
| `dinput8.dll`, `renodx-dynastywarriors6.addon32` | ~3 MB | our code | yes |
| `tools/` (Python, stdlib only) + `docs/` | small | our code | yes |
| `mods\ps2`, `mods\action`, `mods\ui`, `mods\common`, `mods\camera`, `mods\scenario`, `mods\renbu_aura`, `mods\effect` | ~330 MB | converted from the PC install + PS2 ISO | **no**: rebuild locally |
| `mods\sound` (voice banks), `mods\bgm` (PS2 tracks) | ~610 MB | PC + PS2 (+ JP PC or JP PS2 for Japanese) | **no**: rebuild locally |
| `mods\movie` | 7.9 GB | Xbox 360 FMVs + converted PS2 FMVs | **no**: rebuild locally (360 ISO optional) |
| `mods\textures` | 9.3 GB | Real-ESRGAN x2/x4 of the PC textures | optional download pack (§4, §6.1); the files made from PS2 data are in it, locked (§6.8) |

Everything in `mods\` is derived from KOEI's data. The safe line is the usual one for game mods: ship only our code and tools, and let the installer extract and convert from files the user owns. Hashes of the expected outputs (built here) can ship. They let the installer verify each rebuilt file without carrying the data.

## 2. User inputs and checks

- **Required:**
  - The PC game folder (`DW6_WIN.exe`; the English PC release, identified by the exe alone). The manager checks the PE timestamp the DLL keys on (`0x48B40000`) and the exe's hash with the Large Address Aware bit masked, so an already patched exe passes. The DLL patches fixed addresses, so only the known exe works. Large Address Aware is set by the manager (component `laa`), with a backup.
- **Optional (each unlocks components):**
  - The PS2 disc, North American release SLUS-21774, as an ISO or a folder of the disc's files: the PS2 content, voices, music and movies (a folder needs `LINKMOV0.BIN` and `LINKMOV1.BIN` for the movies). The manager reads `SYSTEM.CNF` for the serial and checks the ELF's sha256; other regions are refused with their serial and region (installer_pipeline.md §8.1 says why and what another region would need). A single-layer rip works for everything but the movies.
  - The Xbox 360 disc, as an ISO or the extracted disc folder (`default.xex`, `movie\`), for the 1280x720 FMVs (`tools/x360/extract_movies.py`). Without it, the PC movies stay stock and only the PS2 movies are converted. The movie sizes are compared with the tested disc.
  - The Japanese PC release (the installed game folder), or the Japanese PS2 disc (Shin Sangoku Musou 5 Special) alone, for the Japanese voices. The manager takes the voice bank and the sound bank with the battle shouts out of the player's own copy (`tools/audio/jp_extract.py`); the Japanese voices are never redistributed. No North American PS2 disc is needed (§6.7).
  - A texture pack (download), or the GPU tools for a local run.
  - ReShade with add-on support, for HDR. Not bundled: the player installs it from reshade.me (the HDR add-on does nothing without it).

## 3. The pipeline must become one command

Today the `mods\` content comes from about 25 scripts, run by hand in a documented order (ps2_maps.md §9, texture_upscale.md, voices.md, the movies doc, etc.). The installer needs one entry point, e.g. `tools/build_all.py --pc <dir> --ps2-iso <iso> [--x360-iso <iso>] [--jp-voices <dir>] --out <game>\mods`. It should:
1. Extract with `tools/linkdata` (PC and PS2 LINKDATA), `tools/ps2/disc_extract.py` (PS2 root files) and `movies.py`.
2. Run every converter in dependency order: maps (stage_layout, sdf_compile, stage_cells, stage_logic, minimap, briefing, install_new_maps), scenarios, movesets, UI, text, voices, BGM, movies.
3. Check every output against the shipped hash list and report any mismatch.
4. Be resumable: skip outputs whose hash already matches.

Dependencies:
- An embeddable Python (stdlib only, so no pip). Pin one version: the animation and terrain fits use float maths.
- ffmpeg, for voices, BGM and movies. Pin one build: the Vorbis and WMV encodes are only byte-stable on the same build. Done: the release bundles a pinned static LGPL build as `bin\ffmpeg.exe` (installer_pipeline.md §8.6), so the player never provides it; the manifest's `encoder` sizes are checked as notes.
- realesrgan-ncnn-vulkan (MIT), only for local upscaling: downloaded by the launcher from the release page of its makers, pinned and checked (`mgr_hd.py`), never part of our zip. The texture tool (`dw6tex.cpp`) is built into the launcher since 2.0, so there is no small exe of ours for it any more.
- The fonts the UI text is drawn with (Courgette, Varela Round, Ink Free, Segoe Print, Verdana, Palatino Linotype). Courgette and Varela Round ship in `tools/fonts` (§6.9); the other four come with Windows.

**Status (2026-12-20, phase 1):** details in [installer_pipeline.md](installer_pipeline.md).
- **Done:**
  - `tools/build_all.py` runs the converters in dependency order through environment overrides (`DW6_ROOT` work folder, `DW6_GAME`, `DW6_MODS`), without rewriting them. It has `--plan`, `--verify`, resume by hash or stamp, `--steps` and `--force`.
  - `tools/build_manifest.py` writes `tools/manifest.tsv` (4,092 files: path, size, sha256, class, step). Every installed file is attributed to a step.
  - Files are checked by class: `hash`, `hash-fonts`, `encoder`, `gpu`, `copy`. Textures and movies are stat'ed only; GPU and encoder output is checked by size, not bytes.
  - The new `tools/ps2/disc_extract.py` replaces the unscripted `extracted/ps2_disc` copy.
- **Re-run byte-identical:** 160 installed files were compared.
  - From the extracted data alone: text, the seven-battle scenarios, merge 03, unittype, sndstg, the victory camera, and the font-rendered UI banks.
  - From the installed terrain files (the SDF step not re-run): the map layout, water, cells, logic, minimap and briefing, the new-map scenarios, and viewdata.
- **Not re-run:** the terrain compiler (`sdf_compile new`), the moveset chain apart from the camera, a cold cache, and every ffmpeg or GPU step.
- **Gaps** (installer_pipeline.md §5):
  - the Japanese voice extraction (one-off script, not in the repo);
  - the PS2 movie conversion (bash, a hand-written map for 253-255, a one-off GPU upscale of 254);
  - the briefing ground upscale (no script);
  - the installed PS2-art UI banks are the Real-ESRGAN variants; the briefing grounds are Lanczos x4 since 2026-12-20 (the first ESRGAN set was upscaled from malformed PNGs, ps2_maps.md §10.6; redo from `brief/in_fixed/`). **Author decision:** a GPU-less local build makes CPU variants, so either ship those or take the hi-res files from the texture pack;
  - two installed S26 briefing files are stale (the `extracted/port` copies are right).
- **Phase 2 (2026-12-21):**
  - Done: the manager with a command-line mode (installer_pipeline.md §8); the Python movie converter and the convert maps from the ELF; the Japanese voice extraction from the player's own folder.
  - Open: an end-to-end PS2 run on this machine, a cold-cache run, a clean-machine test, the briefing and movie GPU steps. The release zip (embeddable Python) is built by `tools/release/make_release.py` (installer_pipeline.md §8.6); an install from it is not tested yet.

## 4. High-resolution textures

Two options:
- **(a) Generate locally.** The installer runs `tools/upscale/upscale.py` with Real-ESRGAN on the user's GPU. That is 3,620 textures, a few hours on a modern GPU. The legal footing is clean.
- **(b) Download a prebuilt pack** (9.3 GB; could be split by category: characters, stages, UI, effects). It is convenient, but it redistributes derived art. Many texture-pack mods do this, but it is the author's risk to take. Hosting: GitHub release assets cap at 2 GB per file, so it needs splitting, or another host.

Offer (a) by default, and (b) only if the author decides to host one.

## 5. Installer / manager (built: `launcher/` and `tools/manager/`)

- **Form (since December 2026):** the launcher (`launcher/`, C++, docs/launcher.md) is the window. It runs `tools/manager/dw6manager.py` (Python, standard library only), which also works alone with `check`, `plan`, `install`, `mods`, `uninstall`, `status`. The earlier tkinter window is gone. It:
  1. asks for the inputs (§2) and checks them; each shows OK or why not;
  2. shows the components with a description each. Those whose inputs are missing are greyed out with the reason (the PS2 ones until a valid PS2 disc is given). Ticking one ticks what it requires: core, HDR add-on, Large Address Aware, PS2 content, PS2 voices, PS2 music, Japanese voices, 360 movies, PS2 movies, textures from a pack, textures made locally;
  3. runs `build_all` into a staging folder (`<game>\dw6overhaul_install\staging\mods`, work in `...\work`) with progress and the log, then copies the result, the DLL and the add-on into the game, backing up every file it replaces and recording everything in `<game>\dw6overhaul_install\install.json`;
  4. **updates** by running the same install again (build_all skips up-to-date steps; unchanged files are not copied again) and **uninstalls** everything or single components (files removed, originals restored, ini keys restored, LAA flag cleared if it set it; saves kept).
- **In-game settings** stay in the existing overlay and add-on tab. The manager writes only the ini keys a data component needs to be read (`ps2_content=3`, `ps2_maps=2`, `texture_replace=1`) and restores them on uninstall.
- **Texture pack:** the format (one or more `.zip`/`.7z`/folder parts, each with `dw6pack.json` and `mods/...`) and the PS2 tag are in installer_pipeline.md §8.3; `tools/manager/make_pack.py` writes it from an installed `mods\`.
- **Distribution:** a release zip with the manager, `bin\` (the DLL, the add-on, ffmpeg), the launcher with its source, an embeddable Python, the tools and the hash list: `tools/release/make_release.py` builds and self-tests it (installer_pipeline.md §8.6). `dw6tex.exe` is no download any more (since 1.1.0, see Antivirus below); only a developer builds it. Checking for updates against the GitHub releases API is not built.
- **Antivirus:** (`dw6tex.exe` was taken off the 1.1.0 release: 11 of 70 engines, a false positive.) VirusTotal on the 1.0.0 zip: 1 of 66 engines on the zip (Trojan.Win32.Save.a), from the files inside it: `dw6tex.exe` 3 of 69, the add-on 1 of 70, `dinput8.dll` 0 of 69, ffmpeg 0 of 67. Nexus Mods quarantined the 1.0.0 file over the VirusTotal result (its notice gives no reason; it links the report). For 1.0.1, `dw6tex.exe` left the zip, and `make_release` stamps a version resource (`tools/release/versioninfo.py`) into the DLL and the add-on (the launcher too since it exists): unlabelled, unsigned binaries are what machine-learning engines score highest. Converting the DLL to an .asi for a third-party ASI loader would not help: the DLL was the clean file. Still open: false-positive reports to the engines that flag a new zip, a manual review on Nexus, code signing.

## 6. Decisions (author, 2026-12-20)

1. **Textures:** both. Local generation is the default; a prebuilt pack is also offered as a download (split into parts under 2 GB, by category).
2. **Manager:** Python on the embeddable Python. Its tkinter window was replaced by the launcher (author, 2026-12-25), the only GPL part: a program of its own that ships with its source.
3. **360 ISO:** optional. With it the player gets the 720p PC movies; without it the PC movies stay stock and only the PS2 movies are converted.
4. **Hosting (2026-12-21):** a public GitHub repository with Releases (the manager zip, the DLL, the add-on) and a Nexus Mods page that links to it and hosts the texture pack in parts under 2 GB.
   - **Licence:** MIT for the overhaul's own code, tools and docs (`LICENSE`), like RenoDX and DW6_ARFix. Third-party parts keep theirs (THIRD_PARTY_NOTICES.md).
   - **History:** the public repository starts from a fresh single commit of the release tree; the full development history stays in the private repository.
   - **Private files:** `docs/TODO.md` (the author's test log), `docs/release_notes_draft.md` and `docs/release_checklist.md` are left out of the public repository and the release zip (`make_release.py` `PRIVATE`); they stay in the private repository only (author, 2026-12-22).
   - **Credit:** "DW6 Overhaul" only, no personal name (as the commits).
5. **Upscaled PS2 art** (`btl25-29_e.lzp`, `camp_e`, `chara*`, `narration/chara*`, `stsel_e.lzp`, the five `*-BriefingGround.g1t`, `textures/9871ba54`): part of the hi-res texture option, so they come from the local GPU run (`build_all --allow-gpu`) or the texture pack. Without that option the installer keeps the plain CPU builds.
6. **Manager form (2026-12-21):** a mod manager. Each component can be installed on its own (with what it requires). A downloaded texture pack is pointed at and installed. The PS2 content stays locked without a PS2 disc.
7. **Japanese voices:** not redistributed. The player supplies their own Japanese PC release, or the option stays off. **No PS2 disc needed (2026-12-21):** without the PS2 disc the Japanese bank is built on the stock English bank and holds the 4,016 PC lines (`voice_port.py jpbank --pc-only`, build_all component `voice_jp_pc`). With the PS2 voices it is built on the ported English bank, so the PS2-only lines are added in English (the North American PS2 disc has no Japanese track), or in Japanese when the player also gives their Japanese PS2 disc (Shin Sangoku Musou 5 Special; build_all `voice_jp_ps2`, voices.md "Japanese PS2 voices"; not redistributed either). The manager keeps the two in step: installing the PS2 voices rebuilds an installed Japanese bank with their lines (voices.md, "Without a PS2 disc"). **The Japanese PS2 disc alone (2026-12-23):** without the PC release every Japanese clip is converted from the Japanese PS2 disc (build_all `voice_jp_ps2only` with the PS2 voices, `voice_jp_ps2only_pc` without; voices.md "Japanese voices from the PS2 disc alone"). With both, the PC release's clips are kept for the original game's lines (they are clearer: the PS2 voices are 22 kHz).
8. **The PS2 lock and the pack (2026-12-21):** the pack files made from PS2 data (155 textures, the 24 hi-res PS2 art files, movie 254) stay **in** the public pack, tagged `"ps2": true`. The manager installs them only when the player gives a valid PS2 disc and has (or installs) the PS2 content; otherwise they are skipped and the log says how many. The lock is a manager rule: the files are inside the download (installer_pipeline.md §8.3).
9. **Fonts (2026-12-21):** Courgette and Varela Round (SIL Open Font License 1.1) ship with the manager in `tools/fonts`: the files of the google/fonts repository (`ofl/courgette`, `ofl/varelaround`), byte for byte and under their own names, with their licence files (`OFL-Courgette.txt`, `OFL-VarelaRound.txt`; THIRD_PARTY_NOTICES.md has the commits and hashes). `tools/ui/gdi_text.py` loads them for its own process (`AddFontResourceExW`, `FR_PRIVATE`), so nothing is installed into Windows and the three PS2 UI steps never skip for them. A shipped face that GDI does not select is an error; a missing Windows font is a warning (GDI substitutes it, as before).
10. **The roster without the PS2 content (2026-12-21):** the six PS2 characters keep their PC unlock conditions when the PS2 content is not installed (`roster.cpp` applies the PS2 starting roster only with `ps2_content=3`); they stay locked until earned, as in the stock game. Unlock flags only ever go from 0 to 1, so a character a save has already unlocked is never locked again, with or without the PS2 content. The manager does not write `ps2_roster`.
