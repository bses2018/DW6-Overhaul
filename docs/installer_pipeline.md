# The content pipeline and the manager (installer phase 1 2026-12-20, phase 2 2026-12-21)

`tools/build_all.py` rebuilds `mods\` from the player's own files by running the existing converters in dependency order. `tools/build_manifest.py` writes `tools/manifest.tsv`, the expected-output list that `build_all --verify` checks. `tools/manager/` (phase 2, §8) is the mod-manager front end: it checks the player's files, offers the components, runs `build_all` into a staging folder and copies the result into the game with backups and an uninstall record. Design and decisions: [distribution.md](distribution.md). Feature list per component: [features.md](features.md).

```
python -I tools/manager/dw6manager.py                      (the window)
python -I tools/manager/dw6manager.py check|plan|install|uninstall|status --game "<game>" [--ps2-iso ISO] ...
python -I tools/build_all.py --pc "<game>" --ps2-iso "<PS2 ISO>" [--x360-iso <ISO>] [--jp-voices|--jp-pc <dir>] [--ffmpeg <exe>]
       --out "<game>\mods" [--work <dir>] [--components ...] [--steps id,...] [--force id,...] [--allow-gpu] [--plan | --verify]
python -I tools/build_manifest.py --mods "<game>\mods" [--extracted <dir>] [--hash-heavy]
```

## 1. How it runs the tools without rewriting them

Every tool computes `ROOT` (the checkout) from its own path. It reads `ROOT/extracted/...` and writes `ROOT/extracted/port/...`, and a few read `ROOT/DW6 PC/...`. Since this change, three environment variables override those paths. Without them, every tool behaves as before.

| Variable | Replaces | Set by build_all to |
|---|---|---|
| `DW6_ROOT` | the data root (`extracted/` lives under it) | `--work` |
| `DW6_GAME` | `ROOT/DW6 PC` (stock `DW6_WIN.exe`, `bgm/BGMLink.g1l`) | `--pc` |
| `DW6_MODS` | `ROOT/DW6 PC/mods` (read by `battle_banners` pack base, `officer_names`, `upscale` PORT; written by `install_new_maps`) | `--out` |
| `DW6_GLYPH_INC` | `src/game/ps2maps_glyphs.inc` (written by `minimap.py build`) | `WORK/src/game/...`, then compared with the checkout's copy |
| `DW6TEX`, `DW6_ESRGAN` | `build/x86/Release/dw6tex.exe`, `external/realesrgan/...` (now relative to the checkout, not the data root) | left unset |

Code paths (`sys.path` entries for `tools/<x>`) are now taken from `__file__`, not from `ROOT`, so they survive the override.

How the steps are run:
- Scripts in `tools/stage` and `tools/scenario` run from their own folder without `-I`, because they import their siblings. All others run with `-I`. All run with `-B -X utf8`, so a tool's non-ASCII output can't fail on cp1252 in the log. `PYTHONHASHSEED=0` is set, but `-I` ignores `PYTHON*` variables, so only the stage and scenario steps get it. No output was found to depend on set order.
- An existing `gpu`-class file in `--out` is never replaced unless the step is in `--force`. Examples are the hi-res UI banks and textures from a GPU run or the pack. A GPU-less rerun over an existing install would otherwise downgrade them to the CPU variants.
- After a step, its outputs are copied from `WORK/extracted/...` to `--out`. The copy table uses `install_new_maps.FAMILIES`, so the DLL's naming has a single source.
- build_all never calls `install_new_maps.py --install`.
- **Steps run side by side** (2026-12-22): a pool of `DW6_STEP_JOBS` steps, default 3. A step starts when its `deps` are settled (in any outcome), plus the scheduling-only `AFTER` table and the base extraction, which runs first and alone. Among the ready steps, the one with the longest estimated chain ahead (`EST`) goes first. `DW6_STEP_JOBS=1` gives the old serial order exactly. `AFTER` lists hidden file dependencies found by a traced cold run (§4.2): four scenario/text steps read the PS2 ELF from `base.ps2_disc`; `ps2_units looks` probes `maps.logic`'s Tong Gate Act/gimmick files; two pairs write the same files. These pull nothing into the selection, block nothing and force no rerun. GPU steps (not traced) wait for every step declared before them. The steps with their own worker pools (`POOLED`: maps.sdf, maps.layout, moveset.bones, movies.ps2) each get `DW6_JOBS` divided by how many of them can run at once, so the pools add up to about the machine.
- Console: `[run]  <id>` when a step starts. When it ends, one block: `[done] <id>  done in N s, M files installed` or `[fail] <id>  FAILED: ...`, followed by what the step printed. Each step's converter output goes to `WORK/.build_all/logs/<id>.log`, which is appended to `build.log` as one block (`## <id>: ...`) when the step ends. `failed steps:` is in declaration order.

Resumable:
- A step is skipped when all its manifest rows in `--out` match: sha256 for the `hash` classes, presence plus a stamp for `encoder`/`gpu`.
- An intermediate step is skipped when its stamp `WORK/.build_all/<id>.ok` and its outputs exist.
- A step reruns when a dependency ran in the same session, or when it is named in `--force`.

`--extracted DIR` puts directory junctions to an existing `extracted/{pc,ps2,ps2_disc,jp_pc}` into WORK instead of running the extraction steps. It is meant for development and for the checks in §4. Do not delete a WORK folder with junctions in it using a tool that follows them; `rmdir` the junctions first.

## 2. File classes and the manifest

`tools/manifest.tsv` was written from the installed `DW6 PC\mods` on 2026-12-20. It has 4,092 files with path, size, sha256, class and step.
- `textures\` (9.3 GB) and `movie\` (7.9 GB) are only stat'ed: sha256 is `-`. Use `--hash-heavy` to hash them. The build_manifest run took a few seconds.
- Two installed files are known stale: `ps2/stage/briefing/S26-BriefingGround.bin` and `S26-HeightMap.bin` predate the Tong Gate river carve (§16.7-16.8 of ps2_maps.md). They take their expected bytes from the `ps2_25` build output, and `--verify` on today's install reports exactly these two as MISMATCH. Re-install them from `extracted/port/stage_maps/ps2_25`. (Done 2026-12-20.) The five `*-BriefingGround.g1t` were also replaced 2026-12-20 by Lanczos builds (the ESRGAN set was striped, ps2_maps.md §10.6); the manifest rows for them are stale until `build_manifest.py` is re-run.
- The backup `textures/aliases.txt.pre-effects.bak` is ignored.

| Class | Files | Check | Count |
|---|---|---|---|
| `hash` | pure-Python output | sha256 | 182 |
| `hash-fonts` | GDI text: `ui/station_e.lzp`, `ui/snsel_e.lzp`, `ui/narration/narration_e.lzp`, `ui/name_e.lzp` | sha256, after a font pre-check (Courgette, Ink Free, Palatino Linotype, Varela Round, Segoe Print, Verdana). Courgette and Varela Round are shipped in `tools/fonts` and loaded per process by `gdi_text.py`; since 2026-12-21 it raises when GDI selects another face for a shipped font and warns for a missing Windows font. | 4 |
| `encoder` | `sound/voice*/voice*.bin`, `bgm/*.g1l`, PS2 movies 193-253 and 255 | size reported, a difference is not a failure (bitexact flags give the same bytes on the same ffmpeg build only) | 67 |
| `gpu` | `textures/*` (incl. `aliases.txt`), `movie254.wmv`, `ps2/ui/battle/btl25-29_e.lzp`, `ui/camp_e.lzp`, `ui/chara/*`, `ui/narration/chara*`, `ui/stsel_e.lzp`, the five `*-BriefingGround.g1t` | presence and size; not bit-reproducible across GPUs and drivers | 3,647 |
| `copy` | 360 movies 000-191 | size must match | 192 |

## 3. Inventory: every installed file and the step that makes it

Counts are from the manifest. Every file is attributed to a step; `build_manifest.py` exits 1 if one is not.

| Component | Installed files | Step(s) in order | Status |
|---|---|---|---|
| base | (WORK only) `extracted/pc`, `lists/pc.csv`, `ps2`, `ps2_disc`, `jp_pc/voice` | `base.pc` `linkdata extract --pc`; `base.pc_list` `linkdata list --csv`; `base.ps2` `linkdata extract --ps2 ISO`; `base.ps2_disc` **new** `tools/ps2/disc_extract.py ISO DIR`; `base.jp` copy from `--jp-voices` | pc_list, ps2 (5 entries), ps2_disc (7 small files) re-extracted identical |
| maps | `ps2/` 155 files: obj 45, cell 28, ground 15, Act/WinCamera/area/alg 25, gimmickpac-26, minimap 5, briefing 25; `sound/sndstg/sndstg22.bin` | `maps.sdf` `sdf_compile.py new` (~10-12 min) → `maps.layout` `stage_layout.py 23..27`, `stage_items.py fix`, `stage_walls.py fix` → `maps.water` `stage_water.py build 25` → `maps.cells` `stage_cells.py build` → `maps.logic` `stage_logic.py build` → `maps.minimap` `minimap.py build` (+ glyph table check) → `maps.briefing` `briefing.py build` (+ `maps.brief_art`, GPU) → `maps.sndstg` (built-in, writes the 32 bytes) | layout, water, cells, logic, minimap, briefing (.bin/HeightMap/Base), sndstg verified (from the installed SDFs); sdf not re-run |
| scenario | `ps2/scenario/51-63sn_e.bin` 13, `scenario/03sn_e.bin`, `common/unittype.bin` | `scn.new_maps` `ps2_to_pc.py --new-maps` (after maps.logic: it reads `S##-Act.bin`); `scn.seven` `ps2_to_pc.py --all-seven` (installed as `{PS2 id+1}sn_e.bin`); `scn.merge03` `merge_char_events.py merge 3`; `scn.unittype` `ps2_units.py looks` (`names` until 2026-12-21, §4.1) | all verified |
| text | `ui/{stsel,snsel,narration,loading}_e.mes` | `text.story` `build_story_text.py` | verified |
| ui | `common/viewdata.bin`; `ui/snsel_e.lzp`, `ui/narration/narration_e.lzp`; `ui/station_e.lzp`; `ui/name_e.lzp` (+ `textures/9871ba54…dds`); 19 PS2-art banks | `ui.viewdata` `battle_banners.py view` (after maps.sdf); `ui.names` `battle_banners.py names`; `ui.station` `station_banners.py`; `ui.officer` `officer_names.py build` (DDS only after textures); `ui.art` CPU variants: `weapon_cards.py`, `--narration`, `stsel_art.py`, `battle_banners.py build`; `ui.art_hires` (GPU): `upscale.py gpu-script`, `ps2art export`, `run_gpu.ps1 -Only ps2art`, `ps2art build`, then the four tools with `--src ps2art/src/... --out ps2art/out/...` | viewdata, names, station, name_e verified; art: installed set is the hi-res variant |
| moveset | `action/` 24, `camera/wlview.bin`, `effect/efffix.bin` | `moveset.tables` `port_weapon_tables.py` → `moveset.bones` `bonemap_build.py motion caocao`, `rest <6 chars>`, `bonemap_extra.py fit` → `moveset.anim` `ps2_to_g1a.py port <char> port/motion/NNName_sec2` ×6 → `moveset.containers` `ps2_tables_to_pc.py port --standin-weapons`, `build_container.py build` ×6 → `moveset.weapons` `g1m_write`/`g1m_skinned ps2 <id>`, `g1t_write ps2:<id>`, `g1m_skinned banks` → `moveset.weapon_kits` `weapon/build_kits.py` → `moveset.camera` `victory_camera.py build` → `moveset` `moveset/build_kits.py`, `preflight.py kits` | camera verified; the rest not re-run |
| voice / voice_jp / voice_jp_pc / voice_jp_ps2 / voice_jp_ps2only / voice_jp_ps2only_pc | `sound/voice/*`, `sound/voice_jp/*` | `voice_port.py build --ffmpeg F`; `base.jp` (`audio/jp_extract.py`: entries 3 + 1570 of the Japanese LINKDATA, or the two ready-made files) then `voice_port.py jpbank` (on the built English bank). Without a PS2 disc: `base.pc_voice` (LINKDATA_UK entries 3 + 1571 only) and `base.jp`, then `voice_port.py jpbank --pc-only` (on the stock bank, into `extracted/port/audio_pc`; no ffmpeg). With the Japanese PS2 disc (`--jp-ps2`): `base.ps2_jp` (`jp_extract.py ps2extract`, LINKVOI only) then `voice_jp.ps2jp` `voice_port.py jpbank --jp-ps2 … --ffmpeg F` (into `extracted/port/audio_jpps2`; the PS2-only lines in Japanese). With the Japanese PS2 disc and no Japanese PC release: `base.ps2_jp`, then `voice_jp.ps2only` `voice_port.py jpbank --jp-ps2-only --jp-ps2 … --ffmpeg F` (on the built English bank, into `extracted/port/audio_jpps2only`), or without the PS2 voices `voice_jp.ps2only_pc` (the same with `--pc-only`, on the stock bank from `base.pc_voice`, into `extracted/port/audio_jpps2only_pc`; no US disc) | not re-run (ffmpeg); `base.jp` checked on a synthetic Japanese LINKDATA holding the real bank (output identical); `jpbank` re-run on the real data after the `--pc-only` change: byte-identical to the installed bank; `voice_jp_pc` run end to end from the real PC folder (bank = the JP bank, 4,016 ids) |
| se_jp / se_jp_pc / se_jp_ps2 | `sound/se_jp/{seidx,se}.bin` | The Japanese battle shouts (re/voices.md, "Battle shouts and grunts"). `base.pc_se` (LINKDATA_UK entries 1 + 2), `base.jp_se` (`jp_extract.py seextract`: the bank is found in the Japanese LINKDATA by its content) and/or `base.ps2_jp_se` (`jp_extract.py ps2seextract`: LINKSE), then `se_port.py build` with both Japanese sources, the PC release alone (no ffmpeg) or the PS2 disc alone (ffmpeg). A source without a sound bank is not an error: nothing is installed | `se_jp_ps2` run end to end from the real PC folder and the real disc image; the other two with a synthetic Japanese LINKDATA |
| bgm | `bgm/BGMLink.g1l` | `ps2bgm.py wav 40 41 42`; `g1l.py build --ffmpeg F` (reads the stock g1l from `DW6_GAME`) | not re-run (ffmpeg) |
| bgm_orochi3 | `bgm/orochi3.g1l` | `wo3u_bgm.py build <WO3U folder> --ffmpeg F --out FILE` (reads the stock g1l from `DW6_GAME`; not part of a normal build, no row in the manifest) | - |
| movies_x360 | `movie/movie000-191.wmv` | `x360/extract_movies.py ISO GAME --out OUT\movie` (`--out` is new) | not re-run (7 GB copy) |
| movies_ps2 | `movie/movie193-255.wmv` (there is no 192) | `movies.py list` > `lists/ps2_movies.txt`, `movies.py extract … 93-115,216-255`, `movie_ids.py maps` (both convert maps from the ELF), `convert_movies.py` (Python port of `convert_movies.sh`); 254 via `upscale_movie.sh` (GPU, not scripted) | wired (phase 2); maps identical to the hand-made ones; one movie converted both ways byte-identical |
| textures | `textures/` 3,621 + `aliases.txt`, `renbu_aura/` 1 | `upscale.py inventory`, `verify`, `effects`, `gpu-script`; per category `export --cat C`, `run_gpu.ps1 -Only C`, `import --cat C`; `aura`; `check` | GPU (`--allow-gpu`) |

## 4. What was re-run and found byte-identical

Each check ran `build_all --steps …` into a scratch WORK/OUT, with `--extracted` pointing at the main checkout's `extracted/` (read-only), then ran `--verify`. Nothing was written to `DW6 PC\` or to the checkout's `extracted/`.

- **Rebuilt from extracted data only:**
  - `text.story`: 4 `.mes` files.
  - `scn.seven`: 7 scenarios.
  - `scn.merge03`.
  - `scn.unittype`.
  - `maps.sndstg`.
  - `moveset.camera`: `wlview.bin`, compared with the installed copy.
  - `ui.names` (`snsel_e.lzp`, `narration_e.lzp`), `ui.station` and `ui.officer` (`name_e.lzp`): the hash-fonts files, on this machine's fonts.
- **Rebuilt from the installed upstream files:** the installed `ps2/stage/obj/S##-*` files and `ps2/stage/ground/stageNN.*` were copied back into the scratch `stage_maps/ps2_KK` and `stage/sdf`, plus `stage/sdf/manifest.tsv`. On that basis:
  - `maps.layout` + `maps.water`: 44 + 1 files (Opl2, Opl2w, ModelH/M/L/C/R, Model.g1t, Coll, FloodRise). They ran with the main checkout's warm `stage_maps/cache` copied in (12 MB: the pairs, types3 and texture caches).
  - `maps.cells`: 28 cell files.
  - `maps.logic`: 36 files. The 15 ground files are copies of the seeded input, so only area, alg, Act, WinCamera and gimmickpac are a real check.
  - `maps.minimap`: 5 lzp. The glyph table equals `src/game/ps2maps_glyphs.inc`.
  - `scn.new_maps`: 6 scenarios.
  - `ui.viewdata`.
  - `maps.briefing`: 20 Base/Ground `.bin`/HeightMap files. This includes the two S26 files, which match the `ps2_25` copy, not the stale install.
  - The five `BriefingGround.g1t` differ, as expected (class gpu): there were no Real-ESRGAN PNGs in WORK, so the build fell back to Lanczos.
- **Totals:** 160 installed files compared byte-identical (156 hash, 4 hash-fonts), plus `lists/pc.csv`.
  - 15 of them are the ground files `stage_logic` copies from the seeded input, so they are not a real check.
  - Two are the S26 briefing files, which match the `ps2_25` build rather than the stale install.
  - Rebuilt from extracted data alone: 19 files.
  - The 5 BriefingGround textures came out the same size but with different bytes.
- **ui.names:** re-run a second time with its own output as the base pack in `--out`: identical.
- **Resume:** a second run skipped every step as "up to date".
- **Not re-run:**
  - `sdf_compile new` (about 10 minutes of CPU), and the moveset chain apart from the camera.
  - Everything that needs ffmpeg or a GPU.
  - A cold `stage_maps/cache` (the pairs and types3 caches are reused forever, keyed by file name).

  The installed maps set came from several partial runs plus hand copies. No single scripted run has produced it end to end yet.

### 4.1 The first cold build (2026-12-21)

The release zip's manager, run headless on a stock copy of the game with the US PS2 ISO, the 360 ISO and the Japanese voices, into a fresh work folder (no `--extracted`, no caches). Three steps failed at the root; everything else that failed only depended on them. None of the three had shown on the author's machine, because the intermediate files were already there.

- **maps.sdf: a cycle with the layout.** `sdf_compile` keeps rail pins out from under placed object floors (`RAIL_PIN_OPEN`, ps2_maps.md 27) and fits Ru Xu Kou's walkways (`DECK_FILL`). It read both from the full layout, `stage_maps/ps2_KK`. That layout is built from the terrain: `stage_layout` -> `stage_water.files` -> `stage_wet.new_map` -> `ps2_heightfield`, which is the call that needs the floors. Ru Xu Kou's set-piece boulders also read the built SDF.
  - Fix: `stage_layout.py K --objects` writes an objects-only layout to `stage_maps/objects/ps2_KK`. It has no water files, and the boulders sit on a flat stand-in ground (they have no collision). `sdf_compile.objects_dir` reads only this folder, and fails if it is missing. `deck_tris` used to return nothing silently when `converted.tsv` was missing; on a `DECK_FILL` map it now fails. `maps.sdf` runs `--objects` for 23, 24 and 26 (about 40 s each), then `sdf_compile new`.
  - Check: on maps 23, 24 and 26, the floor triangles and walkway triangles from the objects folder equal the ones from the author's `stage_maps/ps2_KK`, list for list. With the item patch (below), the objects-only Opl2s of 23 and 24 equal the installed ones. On 26 they differ only in the boulder models (bounding boxes, merged G1Ms). Cold `maps.sdf` took 720 s. All five SDFs are byte-identical to the installed ones (md5 d8e250e3, 0d75f939, d12b8e7b, 30b2d1a6, 9c218fce).
- **moveset.containers: wrong argument.** build_all passed `motion/NNName_sec2`. `build_container.py` wants the prefix `motion/NNName` and finds `NNName_sec2` itself. The six containers now equal the author's `extracted/port/build/*.bin`.
- **bgm: a false refusal.** `g1l.py build` refused any output under the game folder, and the installer's work folder is inside it (`<game>\dw6overhaul_install\work`). It now refuses only the game's `bgm\` folder, or a path that is in the game folder but outside the work folder (`refused_out`). No other tool that build_all runs has a game-folder guard or writes to a game-folder default.

Found while checking the outputs:
- **maps.layout: the pot and crate types.** These were patched into the installed Opl2s (`stage_items`, ps2_maps.md 23) but never into a build. `stage_items.py fix K` patches `stage_maps/ps2_KK/S##-Opl2.bin` in place (idempotent), and `maps.layout` runs it after `stage_layout`.
- **maps.layout: walls (2026-12-26).** After it, `stage_walls.py fix K` adds the player-only walls at the troop entrances and lowers He Bei's rampart walls in `S##-Opl2 / Coll / ModelC.bin` (idempotent; ps2_maps.md 28). It needs only `base.pc` (the stock S07 files). `maps.cells` must run after it (BurnedCell), and `maps.logic` for the hills.
- **maps.logic: missing gimmick records.** It installed only `gimmickpac-26`. `gimmickpac-27` and `-28` (the set pieces) had been installed by hand. It now installs all three; the build gives the installed bytes.
- **scn.unittype now runs `ps2_units.py looks`** (`officers_fix/unittype.bin`, md5 d1df8786: Han Sui's generals' PS2 looks), which is what is installed since 2026-12-21. Before, it ran `names`. Not confirmed in game yet: the author's test notes keep the rollback (names-only) in case the generals turn invisible. Going back means `names` and `common/unittype.bin` again, plus the manifest row.
- **The manifest was stale.** It was written before the 2026-12-20/21 installs. Regenerated with `build_manifest.py` from the installed mods, with `--extracted` set to the cold work folder. 44 rows changed and 2 are new:
  - the five SDFs, 13 obj files, 2 Act files, 7 cell files, `snsel_e.mes` (the Xu Chang blurb fix), `unittype.bin`, and the five BriefingGround.g1t (gpu, sizes unchanged);
  - the 10 briefing Ground and HeightMap `.bin` files, now in `build_all.STALE`. They come from the SDF heights; the installed ones predate the 2026-12-21 SDFs (ps2_maps.md 27.3: they validate, so they were not rebuilt). The cold build, on the identical SDFs, gives other bytes:
    - The Base files are equal. The HeightMaps differ in 23-54 bytes, except S27 (Ru Xu Kou, the largest §27 change) at 395 of 5,281.
    - `briefing.py validate` passes on both sets. r(HIMP, SDF) is 0.9999 on all five for the build; for the installed set it is 0.9992 on S27 and 0.9998 on S28.
    - These bytes have never been in the game; the next install is their first test.
    - Their manifest rows come from the build output, so they are not an independent check. Regenerating the manifest needs `--extracted` set to a work folder built on these SDFs: the default, the checkout's `extracted/`, still holds the old files and would put the old rows back;
  - new: `gimmickpac-27/28`.

Result: build_all with 0 failed steps. Verify on 472 files: hash ok 182, hash-fonts ok 4, copy ok 192, encoder ok 3 (64 differ: another ffmpeg build), gpu ok 5 (20 differ: CPU builds of the hi-res art).
- `hash MISMATCH 1`: `S27-SlopeCell.bin`. HEAD's `FLOOR_COVER` clears 2 cells (md5 1a35dcfc); the installed copy is 41ee0d0c (ps2_maps.md 27.3: "not shipped, a separate change").
  - Checked: `stage_cells` map 26 with `FLOOR_COVER = False` gives the installed SlopeCell, and its other five files are unchanged. The rule clears nothing on 24, 25, 26 and 28.
  - While the mismatch stands, build_all exits 1, and `maps.cells` and its dependents re-run on every resume. The manager still installs, with a note.
  - Either install HEAD's file and regenerate the row, or switch the rule off.
- `gpu MISSING 1`: `textures/9871ba54`. `officer_names` writes it only when the upscaled `07895702` is in `--out\textures`. The texture pack carries it (`ps2_only/mods/textures/`, the installed bytes).

### 4.2 Install speed-ups (2026-12-22)

Measured on the 7800X3D with `DW6_JOBS=8`, while another agent's cold builds ran on the same machine, so the numbers are rough.
- **movies.ps2:** `convert_movies.py` converts several movies at once (`DW6_MOVIE_JOBS`, default CPUs/4 between 1 and 4, capped by `DW6_JOBS`). Each ffmpeg was already pinned by its arguments (`-threads 2`, `-filter_threads 2`), and the `wmv2` encoder has no threading (`ffmpeg -h encoder=wmv2`: "Threading capabilities: none"), so the bytes depend neither on the job count nor on the core count. One ffmpeg uses about 1.3 cores (7.3 s wall, 9.2 s CPU on a 47 s clip). Converter alone, all 63 movies: 2 jobs 306 s, 4 jobs 172 s, 6 jobs 173 s (the step took 532-550 s serially). The 2-, 4- and 6-job outputs are identical, and 62 of 63 match the cold install's `DW6 Test\mods\movie` byte for byte (bundled ffmpeg n9.1). The odd one is 254, where the install holds the gpu-class Real-ESRGAN file (96,845,823 bytes, as in the manifest).
- **ui.art and the texture pack:** the pack's `ps2art` group is every `gpu`-class file outside `textures\` and `movie\` (make_pack.py). That covers all 19 files ui.art installs (camp, stsel, 6 chara, 6 narration chara, btl25-29), plus the five BriefingGround.g1t from maps.briefing. build_all hears nothing about the pack (`textures_pack` has no build components), so the manager decides (`Manager.pack_art`): the pack is being installed in this run, the PS2 files are allowed (as `_copy` decides), and the pack lists all 19, each matching its size and sha256 when read now (.zip or folder parts; with a .7z part the CPU art is built). It then passes `--pack-art`: ui.art prints `[skip]` and is left out of verify. The pack files get `stands_for: ps2_content`. If only the pack is uninstalled later, they stay, handed to the PS2 content (nothing else is under them); they go with the PS2 content. Without the pack, nothing changes. Saves ui.art's 290-460 s of CPU.
- **Step pool:** traced serial cold run (every converter under an audit hook that logs opens, probes, lists, renames and subprocesses; `DW6_STEP_JOBS=1`): 2,755 s wall, including the tracing and a concurrent build. Parallel cold run, pool 3, before the maps.sdf speed-up: 1,360 s. All 471 installed files and all 2,693 `extracted/port` files are identical to the serial run, except the voice banks (below). Verify gives the same counts on both. After the merge with the maps.sdf / moveset.bones speed-up (05fe182) and with maps.layout as one `stage_layout.py 23 24 25 26 27` call: **663 s** (pool 3, `DW6_JOBS=8`, so each pooled step got 2 workers). After `voice` and `voice_jp` were rebuilt in the serial tree with the fix, the two trees are identical file for file: 471 installed files and 2,693 `extracted/port` files. A resume over the parallel tree reran only `ui.officer` (as before: its optional gpu row), and `--pack-art` skipped ui.art and took its 19 rows out of verify; the installed files were unchanged. The wall time is the maps chain: base.pc 28 s, maps.sdf 559, maps.layout 42, cells 19, minimap 9, the rest a few seconds. Everything else (ui.art 352, movies.ps2 304, moveset.bones 94, ui.names 74, voice 56 ...) ran beside it. With the default `DW6_JOBS` (CPUs - 1) each pooled step gets about five workers.
- **Found on the way: `voice_port build` was not deterministic.** It decodes PS2 clips in 8 threads through one shared file object, and a `seek` + `read` could interleave with another thread's. A clip could then get another clip's bytes: clip 3876 came out 1.957 s in one run and 8.945 s in another. Three builds gave three `voice.bin` sizes. The bank readers now lock around seek + read. Two 8-thread runs and one `--jobs 1` run give the same bytes (sha256 5105f855..., 224,568,176 bytes with the bundled ffmpeg).

## 5. Gaps the installer must still close

1. **Japanese voices (closed in phase 2, untested on a real install):**
   - `tools/audio/jp_extract.py` takes entries 3 (index) and 1570 (bank) out of an installed Japanese PC game folder (`LINKDATA.IDX/.BIN`, 1,571 entries). It checks the entry count, the 32,144-byte index and the KOVS magic; a bank of another size is only reported. `--jp-voices` (alias `--jp-pc`) takes that folder, or a folder with the two ready-made files as before.
   - Checked on a synthetic Japanese LINKDATA built around the real bank: both files came out identical. No real Japanese install was available (the one source was the `SS5FHD.zip` installer stream, decoded by a scratch script that is still not in the repo; the zip was deleted).
   - A player who has only the installer must install it first (it is an Inno Setup installer).
   - Japanese voices are never redistributed: the player supplies their own copy.
2. **PS2 movies (closed in phase 2, apart from 254):**
   - `tools/ps2/convert_movies.py` is the Python port of `convert_movies.sh`: the same ffmpeg arguments, idle priority (what `start /low` gives), resumable. Movie 239 (archive 99, 36 s) converted with both: the outputs were byte-identical (same ffmpeg build), and the same size as the installed file.
   - `movie_ids.py maps <ELF> <dir>` writes `convert_map.txt` (60 movies from the Musou tables) and `convert_map_battle.txt` (253-255, `BATTLE_MOVIES`) from the ELF alone; both equal the hand-made maps byte for byte. build_all runs it.
   - Still open: 254 is a one-off Real-ESRGAN upscale (`upscale_movie.sh`, GPU, bash). A local build gives the 720p Lanczos 254; an existing gpu-class 254 is kept. The GPU movie step is not scripted (and the other 62 AI upscales are not run).
   - Installed 193-232 are older encodes with the same settings; a rebuild gives new encodes (class `encoder`, size check only).
3. **Hi-res PS2 art is what is installed (author decision):**
   - Affects `btl25-29`, `camp_e`, `chara*`, `narration/chara*`, `stsel_e`, the 5 `BriefingGround.g1t`, and the `9871ba54` DDS.
   - A local build without a GPU gives the CPU variants (`ui.art`, Lanczos briefing).
   - Options: ship the CPU variants as the default, take those files from the texture pack, or run `ui.art_hires` / `maps.brief_art` with `--allow-gpu`.
   - The briefing GPU step (`brief/in` → `brief/up`) has no script at all. The docstring's `run_brief_gpu` does not exist.
   - (2026-12-26) The briefing GPU step (`brief/in` → `brief/up`, Real-ESRGAN x4) is scripted: `maps.brief_art` runs with `--allow-gpu`, also as a part of `textures`, before `maps.briefing`. When Real-ESRGAN fails, a note says so and the grounds are enlarged with Lanczos as before. Players without the tools: the texture pack holds the five `*-BriefingGround.g1t`. Tested with a stand-in for Real-ESRGAN only.
4. **Hand-done installs, now done by build_all:**
   - the seven-battle scenarios (`{n+1}sn_e.bin`);
   - `sndstg22.bin` (32 bytes, no tool);
   - `gimmickpac-26` (`--gimmicks=26`).
5. **Textures order loop:**
   - `upscale.py inventory` reads the installed port banks from `DW6_MODS`, so maps, ui and moveset must be installed first.
   - `ps2art` needs a UI rebuild and a re-inventory.
   - `officer_names` needs `textures/07895702…` for its DDS: rerun `ui.officer` after textures.
   - The 12-13 run was driven by a wrapper that is not in the repo.
6. **Reconstructed argv** (matched by output, not by a log): `build_container.py build` ×6 and the four `--src` UI builds. The `build_container` bank argument was wrong (the `_sec2` folder rather than its prefix) until the cold build of 2026-12-21 (§4.1).
7. `preflight.py all` needs `extracted/port/build/10Chouun_rosetta.bin`, which has no recipe. Only `preflight kits` runs.
8. **External tools:**
   - ffmpeg is needed for voices and BGM as well as movies.
   - `dw6tex.exe` needs MSVC to build. It was shipped prebuilt up to 1.0.2; since 1.1.0 it is no download (distribution.md, Antivirus). Since 2.0 the launcher has it built in (`"DW6 Overhaul.exe" --texture-tool ...`).
   - Real-ESRGAN.
   - PowerShell for `run_gpu.ps1`.
   - The fonts above. Courgette and Varela Round are not part of Windows; they ship in `tools/fonts` (SIL OFL 1.1, the licence files beside them) and `gdi_text.py` loads them for its own process, so the three font-drawn UI steps run without installing anything. `build_all.missing_fonts` counts them as present. The other four come with Windows 10/11.
   - bash is no longer needed (the PS2 movie step is Python now); only `upscale_movie.sh` still is.
9. **Steps after a skipped one (fixed in phase 2):** a step whose input is missing (`[skip] missing`), or a manual/GPU step that is not run, now also skips the steps that depend on it (`[skip] needs X, which did not run`). Before, those ran and failed on missing files. The default run is unchanged.

## 6. Hard-coded paths

**Fixed in this change:**
- The absolute `B:/…` paths in `tools/re/stages_*.py` and `verify_ps2maps.py` (`verify_ps2maps` now uses the checkout).
- `ROOT/DW6 PC` in `ps2bgm`/`g1l`, `ps2map`, `weapon_names`, `battle_banners`, `officer_names`, `upscale` (PORT) and `install_new_maps` (GAME and DEST): these now honour the variables in §1.
- `upscale.py` DW6TEX/ESRGAN.
- `minimap.py` GLYPH_INC.
- `x360/extract_movies.py` gained `--out`.
- `linkdata.py --ps2` also accepts a folder holding `LINKDATA.IDX/.BIN`.

**Left as is:**
- `C:/msys64/clang64/bin/ffmpeg.exe` in the docs. The code takes ffmpeg as an argument, and build_all auto-detects it: `--ffmpeg`, then the release's `bin/ffmpeg.exe`, then PATH, `external/ffmpeg/bin`, msys64.
- `run_gpu.ps1` embeds absolute paths, but `upscale.py gpu-script` regenerates it per machine.
- `ps2/movie_ids.py` reads `<root>/DW6 PC/...` from its `root` argument.
- `convert_movies.sh` and `upscale_movie.sh` (bash, `cmd //c start //low`).
- `shaders/dump_shaders.py` already globs the Windows Kits for `fxc`.

## 7. Phase 2

Done (2026-12-21):
- The manager (§8): window and command line, input checks, component model, texture-pack format, install with backup and uninstall record.
- The Python movie converter and the convert maps from the ELF (§5.2).
- The Japanese voice extraction from the player's own Japanese PC folder (§5.1).

Still open:
1. Wire and run the not-yet-re-run steps once end to end into a scratch OUT on this machine:
   - `maps.sdf`, `maps.layout`, `maps.water`, the moveset chain, voice, bgm, the PS2 movies.
   - Then a cold-cache run. This is also the first full run of the manager's PS2 component.
   - (2026-12-21) Done through the release's manager: cold work folder, 0 failed steps after the fixes in §4.1.
2. A clean-machine test: a fresh PC install plus the ISO, no `--extracted`, on another Windows user or a VM. Run `--verify` against `tools/manifest.tsv`.
3. Pin and ship one ffmpeg build, or accept the `encoder` class as size and structure checks. Do the same for an embeddable Python, since float maths in the fits depend on CPython/libm. (Done: both are pinned and bundled, §8.6; `encoder` sizes are notes.)
4. A scripted GPU movie upscale (254 and, if wanted, the other 62).
5. The release layout (§8.6, built 2026-12-21): `bin\` with the DLL and the add-on (no `dw6tex.exe` since 1.0.1), plus the embeddable Python with Tk and the launchers.

## 8. The manager (`tools/manager/`, phase 2)

Python, standard library only. The window is the launcher (`launcher/`, launcher.md), which runs `dw6manager.py` with `--json`; the same commands work by hand.

| File | What it does |
|---|---|
| `dw6manager.py` | Entry point and command line (`check`, `plan`, `install`, `mods`, `uninstall`, `status`) |
| `mgr_inputs.py` | Checks of the player's files (§8.1) |
| `mgr_components.py` | The component table: descriptions, needs, requirements, build_all components, ini keys (§8.2) |
| `mgr_pack.py` | Texture-pack format, reading and checking (§8.3) |
| `mgr_install.py` | Build into staging, copy into the game with backups, the uninstall record, the LAA flag, the ini keys (§8.4) |
| `mgr_games.py` | Checks of the other games: Dynasty Warriors 8, Warriors Orochi 2 and 3, Musou Orochi Z, Strikeforce |
| `mgr_mods.py` | Added officers, their effects, the king horses (§9) |
| `mgr_sheets.py` | Puts the menu sheets and `skill_tree.bin` together from the parts of all officers (§9) |
| `mgr_json.py`, `mgr_jobs.py` | The launcher's side: questions and jobs as JSON lines, progress, cancel (launcher.md) |
| `catalogue.json` | What the launcher offers, with the texts for the player |
| `make_pack.py` | For the author: writes the texture pack from an installed `mods\` |

### 8.1 Input checks

| Input | Accepted when | Notes |
|---|---|---|
| PC game folder | `DW6_WIN.exe` has PE timestamp `0x48B40000`, and `LINKDATA_UK.IDX/.BIN` exist | Identified by the exe alone (no region is claimed; the OK line names the PE timestamp and, when it matches, the hash). The exe's sha256 with the Large Address Aware bit cleared is compared with the tested exe (`21192a84…`); a difference is a warning. The LAA-patched exe differs from the stock one in that one byte only. LINKDATA sizes are a warning. |
| PS2 disc | ISO 9660 image, or a folder of the disc's files (names compared case-insensitively); `SYSTEM.CNF` names `SLUS_217.74` (serial SLUS-21774, NTSC); the ELF's sha256 is `0bc305a7…`; `LINKDATA.IDX/.BIN` in the root | ISO: both layers are read; without layer 1 (a single-layer rip) the PS2 movies are greyed out, the rest works. Folder: the movies are read from its `LINKMOV0.BIN` and `LINKMOV1.BIN` (offset in each = index sector × 2048; `movies.folder_status` checks both .BIN/.IDX pairs and that every entry fits). Without `LINKMOV1.BIN` (on layer 1) the window says so and greys out the PS2 movies; the rest works. One movie from each archive (93, 216) extracted from a folder is byte-identical to the ISO's. |
| Xbox 360 disc | XDVDFS image, or the extracted disc folder (`default.xex` and `movie\`, any case), with `movie000-191.wmv` | Sizes are compared with the `copy` rows of `tools/manifest.tsv` (the tested disc: 192 of 192 match). Other sizes are a warning. `extract_movies.py` copies from the folder the same way. |
| Japanese PC release | `audio/jp_extract.py identify` (§5.1) | Refuses the English PC release's LINKDATA (1,572 entries). |
| ffmpeg, fonts, GPU tools | `build_all.find_ffmpeg` (`--ffmpeg`, then the release's `bin\ffmpeg.exe`, then PATH, `external\ffmpeg\bin`, msys64), `build_all.missing_fonts`, `dw6tex.exe` + `realesrgan-ncnn-vulkan.exe` | ffmpeg is bundled with the release and never shown in the window; `check` still lists it. |

**Which PS2 discs work.** Only the North American disc, SLUS-21774 (the one this project was built from). Anything else is refused with its serial and region:
- The converters read the PS2 program file `SLUS_217.74` at fixed offsets (the Musou tables `0x2AFD10`, the scenario→stage table, names, stage titles, the animation decoder, the movie tables; full list in [features.md](features.md), "Why only the US PS2 release is known to work"), and take numbered LINKDATA entries.
- A PAL or Japanese disc has a different program file name (`disc_extract.py` and `base.ps2_disc` copy `SLUS_217.74` by name), other offsets, possibly other entry numbers, and its own text. A PAL disc needs at least the offsets re-derived (and its LINKDATA layout checked, in case it carries several languages). The Japanese disc (Shin Sangoku Musou 5 Special) would also give Japanese story text, names and stage titles, which the converters copy into the English game's text files.
- No other region has been tried, so the manager does not guess: supporting one means re-deriving every offset and entry number, then adding its ELF hash to `PS2_KNOWN`.

### 8.2 Components

The runtime features (resolution, controllers, AA, gameplay options, ...) are code in `dinput8.dll` and are switched in the in-game menu, so features.md components 1-5 are one "core" entry. Only data packs are separate:

| Id | Needs | Requires | build_all components | ini keys written |
|---|---|---|---|---|
| `core` (required) | PC game, built DLL | | | |
| `hdr` | PC game, built add-on | core | | |
| `laa` | PC game | core | | (sets the LAA flag; backup `DW6_WIN.exe.pre-laa.bak`) |
| `ps2_content` | PS2 disc | core, laa | maps, scenario, text, ui, moveset | `[Content] ps2_content=3`, `ps2_maps=2` |
| `ps2_voices` | PS2 disc, ffmpeg (bundled) | ps2_content | voice | |
| `ps2_music` | PS2 disc, ffmpeg (bundled) | ps2_content | bgm | |
| `wo3u_music` | WO3U with its music file (need `wo3u_bgm`: `bgm\BGMLink.g1l` with 226 tracks), ffmpeg (bundled) | core | bgm_orochi3 | |
| `voice_jp` | JP release or the JP PS2 disc (need `jp_any`: `jp`, or `jp_ps2` with ffmpeg) | core | voice_jp_pc, or voice_jp when `ps2_voices` is ticked or installed (voice_jp_ps2 when the Japanese PS2 disc is also given); without the JP release, voice_jp_ps2only_pc / voice_jp_ps2only. Always also se_jp_pc, se_jp_ps2 or se_jp (the JP release, the JP PS2 disc, or both) | (the player picks Audio > Voices in game) |
| `movies_x360` | 360 disc | core | movies_x360 | |
| `movies_ps2` | PS2 movie files (need `ps2mov`: a dual-layer ISO, or a folder with `LINKMOV0/1.BIN` + `.IDX`), ffmpeg (bundled) | ps2_content | movies_ps2 | |
| `textures_pack` | texture pack | core, laa | | `[Quality] texture_replace=1` |
| `look_dw3`, `look_dw4`, `look_dw5`, `look_dw7` | WO3U, or DW8 with the costume pack of that game (needs `dw3_any` ... `dw7_any`; `look_dw7` takes DW8 without a pack) | core | the same name | `[Content] extra_outfits=1` |
| `look_dw8` | DW8 | core | look_dw8 | the same |
| `look_evolved` | WO3U, or the Strikeforce disc (need `evolved_any`) | core | look_evolved | the same |
| `textures_gpu` | PS2 disc, GPU tools | core, laa, ps2_content | textures, ui_hires (`--allow-gpu`) | `[Quality] texture_replace=1` |

- A component whose needs are not met is greyed out with the reason. Ticking one ticks what it requires; unticking one unticks what requires it. `textures_pack` and `textures_gpu` exclude each other.
- The ticked set when the window opens: every component marked default whose inputs are given, plus `voice_jp` when the Japanese PC release or the Japanese PS2 disc is given and `textures_pack` when a pack is given.
- **Outfits from two games.** `build_all.LOOKS` and `make_looks.SOURCES` name the games of a look in order; the first one that was given and has the officer's costume is taken, officer by officer. When a conversion fails, the next game is tried. A step may need one of several games: `'wo3u|dw8'`. `mgr_games.check_wo3u` looks for the costumes in the copy and warns about those that are missing. Looks that are in the work folder already are kept, whichever game they came from (import_wo3u_outfits.md).
- `ps2_content` is one block: the moveset kit tables, the Ru Xu Kou set and the maps go in or out together (features.md).
- `textures_gpu` needs the PS2 content because build_all's `textures` step inventories the installed PS2 banks and depends on the maps, UI and moveset steps. Without a PS2 disc, the pack is the way to get hi-res textures.
- The PS2 roster (the six PS2 characters from the start) comes with the PS2 content: `roster.cpp` applies it only with `ps2_content=3`. Without the PS2 content the six keep their PC unlock conditions, and a character a save has already unlocked is never locked again (the flags only go 0 to 1). The manager writes no `ps2_roster` key (code default 1).
- **Japanese voices and the PS2 voices.** The Japanese bank holds the PS2-only lines (in English) only when it is built on the ported English bank (build_all `voice_jp`); without the PS2 voices it is built on the stock bank (`voice_jp_pc`, no PS2 disc or ffmpeg). The voice id bound follows the Japanese bank when Japanese is selected (voice_bank.cpp), so a stock-based bank next to the PS2 voices would leave the PS2 lines silent. So `Manager.selection` keeps them in step: ticking `voice_jp` while `ps2_voices` is installed adds `ps2_voices` (and refuses with a reason when the PS2 disc or ffmpeg is missing); ticking `ps2_voices` while `voice_jp` is installed adds `voice_jp` when the Japanese PC release or the Japanese PS2 disc is given, and logs a note otherwise. The build_all steps that install `sound/voice_jp/` (`voice_jp`, `voice_jp.pc`, and `voice_jp.ps2jp` with the Japanese PS2 disc, 2026-12-23) each check that the staged `voiceidx.bin` is their own (`Step.same`), so switching between them always rebuilds the staged copy. The Japanese PS2 disc (Shin Sangoku Musou 5 Special, optional input `jp_ps2`) only changes `voice_jp` with the PS2 voices: `voice_jp_ps2` instead of `voice_jp`, the PS2-only lines in Japanese (re/voices.md, "Japanese PS2 voices"); a selection note says which way they go. **Without the Japanese PC release (2026-12-23)** the Japanese PS2 disc alone satisfies `voice_jp` (need `jp_any`): `C.build_components` picks `voice_jp_ps2only` with the PS2 voices and `voice_jp_ps2only_pc` without, `build_argv` passes `--jp-ps2` (and `--jp-voices` only to the steps that read it), and a note says that every Japanese line comes from the disc and that the PC release sounds clearer. With both inputs nothing changes: the PC release's clips for the original game's lines. The two new steps also check their staged `voiceidx.bin` (`Step.same`) and are ordered after the other three in `AFTER`. **The battle shouts (2026-12-23)** are built with every variant of `voice_jp`. For them the Japanese PS2 disc is used with or without the PS2 voices, so `build_argv` now passes `--jp-ps2` whenever that disc is given; the dialogue steps are chosen as before.

### 8.3 Texture pack format

A pack is one zip by default (decided 2026-12-22: one download on Nexus Mods; `make_pack.py --part-mb N` still splits it for a host with a size cap). A part is a `.zip`, a `.7z` (read with 7-Zip's `7z.exe`, which the manager looks for; the standard library has no 7z) or an unpacked folder. Every part has `dw6pack.json` and `README.txt` at its root, the files that work without the PS2 content under `mods/` exactly where they go in the game, and the PS2-tagged files under `ps2_only/mods/`, so extracting `mods\` by hand into the game folder is safe for a player without the PS2 content:

```
dw6pack.json
mods/textures/<crc>_<fmt>_<w>x<h>.dds, mods/textures/aliases.txt (in every texture part)
mods/renbu_aura/...
ps2_only/mods/ui/..., ps2_only/mods/ps2/ui/battle/..., .../ps2/stage/briefing/*-BriefingGround.g1t   (hi-res PS2 art, "ps2")
ps2_only/mods/textures/<crc>....dds                                                 (PS2-only textures, "ps2")
ps2_only/mods/movie/movie254.wmv                                                    (upscaled movie, "ps2")
```

```json
{"format": 1, "pack": "dw6-overhaul-hires", "title": "DW6 Overhaul hi-res textures", "version": "1",
 "part": "tex-officer", "part_index": 10, "parts": 22,
 "files": [{"path": "textures/0a1b2c3d_dxt5_512x512.dds", "size": 1398256, "sha256": "…", "ps2": false}]}
```

- Paths are relative to `mods\`, use `/`, and must start with `textures/`, `renbu_aura/`, `ui/`, `ps2/ui/`, `ps2/stage/briefing/` or `movie/`; `..`, drives and absolute paths are refused. Every file is checked against its size and sha256 while it is copied; a damaged file is reported and skipped.
- **The PS2 lock:** files tagged `"ps2": true` are installed only when the player has given a valid PS2 disc and has (or installs) the PS2 content. `make_pack.py` tags a texture when the upscale inventory (`extracted/upscale/inventory.csv`) has it only from a `port` bank, or when it is not in the inventory at all (unknown origin), and tags every hi-res PS2 art file and movie 254. The lock is enforced by the manager; the files are still inside the download (see distribution.md §6).
- The player can choose one part, a folder of parts, or an unpacked part. Parts of different packs cannot be mixed.
- `make_pack.py --part-mb 1900 --list` on today's install: 22 parts. The textures are split by category, and one category over 1,900 MB is split again (`stage_ground`, `stage_obj` two parts each, at most 1.9 GB). Separate parts hold the PS2 art (24 files, 14.5 MB), movie 254 (92 MB) and the Renbu aura. 155 textures are PS2-tagged; 36 of them are not in the inventory.

### 8.4 Install, update and uninstall

1. **Build:** `build_all` runs in a subprocess (`python -u -I`, below-normal priority) with the build_all components of the ticked set, `--out` = the staging folder (`<game>\dw6overhaul_install\staging\mods`) and `--work` = `<game>\dw6overhaul_install\work`. Both default to the game folder's `dw6overhaul_install\`, next to the uninstall record and outside `mods\` (the DLL's loose-file scan, `src/game/loose_files.cpp` `ScanMods`, walks only `<game>\mods`); the window does not show them (only the command line's `--work` / `--staging` choose other folders). A plan creates neither. **After a successful install both are deleted** (`cleanup_after_install`; the build log is kept as `dw6overhaul_install\last_build.log`; `--keep-work` keeps them, for development); after a failed or cancelled install they stay, so the next Install resumes. A work path over 150 characters is warned about (the converters add up to ~100: `extracted\port\stage_maps\…` is the longest). Its output is the log in the window; the full log is `WORK\.build_all\build.log`. The progress bar counts build_all's step lines: a step counts when it ends (`[done]` / `[fail]`, or `[ok]` / `[skip]` / `[todo]`), and the text lists the steps running now with their times. If a step fails (build_all's `failed steps:` line), nothing is copied (`--partial` copies anyway). build_all also exits 1 when its verify pass lists missing or different files without a failed step: a step skipped for a missing input (missing fonts skip three UI steps; the manager warns before the build), or bytes that differ from the tested build. The manager then copies what was built and says so. Cancel kills build_all with its whole process tree (`taskkill /T`). `--skip-build` installs what is already staged.
2. **Copy into the game**, in this order: the binaries (from the release's `bin\`, else a checkout's `build\`), the staged files of the ticked components (a file belongs to a component through `build_all.step_of` and the step's build_all component), then the texture pack. So a pack's hi-res file wins.
3. **Backups:** a file the manager did not install itself is moved to `<game>\dw6overhaul_install\backup\` before it is replaced, the first time only, so re-installs never back up the overhaul's own files. When one component's file replaces another component's file (a pack file over a CPU build), the lower file is kept in `dw6overhaul_install\layers\`, and uninstalling only the upper component brings it back.
4. **The gpu rule:** a CPU-built `gpu`-class file (`build_all.CLASS_RULES`) never replaces an existing file, unless that file came from an earlier build by the manager or `textures_gpu` is ticked (`--force-replace` overrides). It would otherwise downgrade hi-res art from a pack or a GPU run. This is build_all's rule for `--out`, applied again to the game folder.
5. **Patches:** the LAA flag (the backup `DW6_WIN.exe.pre-laa.bak` is made if it does not exist; an exe that is already LAA is left alone and recorded so) and the ini keys of §8.2 (their earlier values are recorded). The HDR component also sets `[INPUT] GamepadNavigation=1` in `ReShade.ini` / `ReShade2.ini` when they exist (what `install.ps1` does; its layout reset and 4K font size are not ported).
6. **The record** is `<game>\dw6overhaul_install\install.json`: per file its component, source (`bin`, `build`, `pack:<id>`), size, an identity (size and mtime of the source, or the pack's sha256) and its backup. It is rewritten every 200 files and at the end, also when the copy stops on an error. Every backup or layer move is first appended to `install.journal` (flushed to disk before the new file goes in), and the journal is replayed on load. So a crash mid-way cannot lose an original or make the next install back up the overhaul's own file. An unchanged file is skipped on a re-install ("same"). A folder where a file must go stops the copy with a message.
7. **Uninstall** (everything, or ticked components plus what requires them; removing `core` removes everything): deletes the files, moves the backups back, restores the ini keys (a key that did not exist is removed, and so is a section left empty), clears the LAA flag if the manager set it (and removes the backup it made, after checking it equals the restored exe), and removes the folders it emptied. `save.dat`, `save_ps2.dat`, the exe and LINKDATA are never written as files. A full uninstall then deletes any work and staging folders left from a failed install (`--keep-work` keeps them; the window no longer asks): the defaults under `dw6overhaul_install\`, and folders chosen elsewhere only when the manager created them (it leaves `.dw6overhaul-folder` in a folder it creates outside `dw6overhaul_install\`; a folder that already existed is never deleted). The delete never follows a junction or link (build_all `--extracted` makes junctions); never the game folder, `mods\`, or a folder above them. With nothing recorded (a build that never got installed), "uninstall all" still deletes the default folders. Tested on a scratch game folder: defaults deleted and the folder back to its listing; `--keep-work` kept them; a junction's target, a read-only file and a pre-existing staging folder chosen by hand survived as they should.

### 8.5 What was tested (2026-12-21)

- Input checks on the real discs: the US PS2 ISO (SLUS-21774, dual layer, ELF hash match), the 360 ISO (192/192 sizes match), the PC folder (LAA set, masked hash match); the 360 ISO given as a PS2 disc and the other way round are refused; the English PC folder given as the Japanese release is refused.
- `plan` with every input: the build_all plan for maps, scenario, text, ui, moveset, voice, bgm, voice_jp, movies_x360, movies_ps2 (37 steps). The default `build_all --plan` output is byte-identical to before phase 2.
- A scripted install into a small fake game folder (stock exe, a foreign `dinput8.dll`, an ini, two pre-existing mods files, a staged build, a four-part pack from `make_pack.py`):
  - the PS2 component is refused without the disc;
  - installed with it: DLL backed up, the pre-existing hi-res `camp_e.lzp` kept against the CPU build and then replaced by the pack, ini keys and LAA set;
  - a second install changes nothing; a new build replaces a file and keeps the first backup;
  - uninstalling only the pack brings back the CPU `stsel_e.lzp` from the layer and the original `camp_e.lzp`, and removes the ini key;
  - without the disc, PS2-tagged pack files are skipped; a damaged pack file is reported;
  - `ReShade.ini` gets `GamepadNavigation=1` and loses it again on uninstall;
  - a full uninstall leaves the folder byte-identical to before;
  - a copy that stops half-way (a locked staged file) keeps the backup taken before it on record; the next install completes, and the uninstall restores the folder exactly.
- A build that exits 1 only because its verify pass found files missing (a step skipped for a missing input) is installed, with a note; a failed step still stops the install.
- An end-to-end install of `core` + `movies_x360` from the real 360 ISO into a fake game folder: build_all ran as a subprocess into staging (`verify: copy ok 192`), the manager copied 193 files (4.6 GB) into the game, `status` listed them, and `uninstall` left only the three files the folder started with.
- The window was built and driven without being shown (inputs, greying, tick and untick rules). It has not been used by a person yet.

- (2026-12-21) The Japanese bank without a PS2 disc: build_all `voice_jp_pc` from the real PC folder and the extracted Japanese bank (no `--ps2-iso`); re-run: up to date; a staged PS2-flavour index is replaced. A synthetic test (`jpbank --pc-only` on a 4,016-clip English bank with one corrupt JP clip): count 4,016, the bad id falls back to the English clip, every other id is the JP clip. The manager rules above (`ps2_voices` installed / ticked) are checked in a scripted install.
- (2026-12-21) The three font steps re-run with `tools/fonts` loaded and the face check on: the four hash-fonts files byte-identical (on this machine the two fonts are also installed, so a machine without them is still untested). Private loading itself was shown with an OFL font that is not installed (GDI substitutes Arial before `load_shipped_fonts`, the font after). All six faces, regular/bold/italic, select themselves.
- (2026-12-21) The shipped TTFs are the google/fonts repository files. This machine's installed copies are other builds of the same versions. Rendered with GDI (renamed scratch copies, never shipped), Varela Round gives identical masks for all 216 test strings and sizes, so the hash-fonts files (Varela Round, Segoe Print, Verdana) are unaffected. Courgette differs slightly at small sizes (coverage up to 7/255), but it is only used by `ui.art`'s CPU title strips (`btl25-29_e.lzp`, class gpu, not byte-checked).
- (2026-12-21) `base.pc_list` failed on a fresh work folder (`extracted/lists` did not exist); `linkdata.py` now creates the csv's folder.
- (2026-12-23) Japanese battle shouts: `--plan` compared with the previous build_all for all eight input combinations (US PS2 disc, Japanese PC release, Japanese PS2 disc): only the new steps are added, and only when a Japanese source is given. The three `se_jp` components run end to end in scratch folders; a source without a sound bank installs nothing and exits 0; a second run is up to date. `C.build_components` / `build_argv` / the notes checked with stubs for six input combinations. Not run: a manager install.

Not tested: a full PS2 build through the manager (the long steps of §7.1), the `.7z` path (no 7-Zip here), the GPU component, a real Japanese install, other PS2 regions (none available), the font steps on a machine without Courgette and Varela Round installed.

### 8.6 Release zip (built 2026-12-21: `tools/release/make_release.py`)

`DW6-Overhaul-<version>.zip` holds one folder, `DW6 Overhaul\`, which the player unzips anywhere and runs; no Python or anything else to install:

```
DW6 Overhaul\
  DW6 Overhaul.exe           the launcher (its source is in launcher\)
  dw6manager.cmd             the command line on python\python.exe (no arguments: the help, then pause)
  python\                    CPython 3.12.10 embeddable (amd64), unmodified
  bin\                       dinput8.dll, renodx-dynastywarriors6.addon32, ffmpeg.exe (LGPL build)
  tools\ docs\ launcher\ README.md LICENSE THIRD_PARTY_NOTICES.md src\game\ps2maps_glyphs.inc   (git archive HEAD)
  launcher\imgui\            the files of Dear ImGui that the launcher is built with
  licenses\                  Python-LICENSE.txt, launcher-GPL-2.0.txt, launcher-SOURCE.txt,
                             ffmpeg-LICENSE.txt (LGPL v3), GPL-3.0.txt, ffmpeg-SOURCE.txt
  SHA256SUMS.txt             sha256 of every other file
```

- **Python.** The embeddable package is pinned (`EMBED_URL`, `EMBED_SHA256` `4acbed6d…`, the value in python.org's SBOM and sigstore bundle for that file). It ships as it is.
- **`python312._pth`** keeps `import site` off, so `sys.path` is exactly `python312.zip` and `python\`: `PYTHONHOME`, `PYTHONPATH`, the registry and the player's own site-packages are all ignored. The `._pth` also drops the script's own folder from `sys.path`, as `-I` does; every tool already inserts its own folder (the self-test runs the top level of every script build_all calls to prove it).
- **The launcher** is the only GPL part. It is a separate program, and its complete source is in the zip (`launcher\`, with the files of Dear ImGui in `launcher\imgui\`; `licenses\launcher-SOURCE.txt`): `cmake -S launcher` builds it from there without a download. It reads `launcher\data\settings.json` and `tools\manager\catalogue.json`.
- **`src\game\ps2maps_glyphs.inc`** is the one source file the pipeline reads: build_all's `maps.minimap` compares the glyph table it writes with it.
- **Paths.** The manager already looked in `<release>\bin\` before a checkout's `build\` (`find_binary`, `gpu_tools`), and `REPO` (the folder above `tools\`) is the release folder, so both layouts work unchanged. The launcher's settings are `<release>\manager-settings.json`; the work and staging folders are in the game folder (§8.4); nothing is written to the user profile. **ffmpeg is bundled** as `bin\ffmpeg.exe` (below) and found first (`build_all.find_ffmpeg`); the launcher never asks for it, `--ffmpeg` overrides it for developers, and a checkout falls back to PATH, `external\ffmpeg\bin`, msys64. Not bundled: Real-ESRGAN (`<release>\external\realesrgan\` or `DW6_ESRGAN`), ReShade. A missing `dw6tex.exe` or Real-ESRGAN greys out `textures_gpu` with the path it looked for.
- **ffmpeg** (`bin\ffmpeg.exe`): the static win64 LGPL build `n9.1-55-g7b14643730` from BtbN FFmpeg-Builds (release `autobuild-2026-12-20-12-53`), pinned by `FFMPEG_URL` and `FFMPEG_SHA256` (GitHub's asset digest, checked after the download). `make_release` runs it in the clean environment and refuses it unless it has what the converters call: the encoders libvorbis, wmv2, wmav2, the decoders mpeg2video and vorbis, the filters aresample (with `--enable-libsoxr`), volume, scale and pad, and the ogg/asf muxers. A `--enable-gpl` build is refused unless `--allow-gpl`, `--enable-nonfree` always (not redistributable), and a shared build too (one exe, no DLLs). It ships `licenses\ffmpeg-LICENSE.txt` (LGPL v3, from the zip), `licenses\GPL-3.0.txt` and `licenses\ffmpeg-SOURCE.txt` (which file, its sha256 and URL, the FFmpeg commit, the build scripts, the configuration line, what the overhaul uses it for); `release.json` records its version and hashes. BtbN prunes old autobuilds: keep the zip from `<dir>\_downloads` and pass it with `--ffmpeg <zip>`. `--no-ffmpeg` leaves it out. Compared with the msys2 ffmpeg 9.0.2 the manifest was made with, on one clip each: voice 3700 and BGM 40 have the same sizes (56 bytes differ in the voice clip, the Ogg stream serials; the decoded audio is identical), movie 193 from archive 93 is 27,991,571 against 27,988,369 bytes, with the same streams (ffprobe: wmv2 1280x720 at 30000/1001, wmav2 48 kHz stereo 192k, 46.966 s). So build_all's verify reports an `encoder` size difference as a note; it fails on an empty file, and on a movie of another size that ffmpeg cannot decode (the first 2 s of every stream; a truncated movie whose start decodes still passes as a note).
- **Version:** `tools/manager/version.py` (`VERSION`), the only place it is set: the zip name, the launcher's bottom line, `dw6manager --version` and the first line of `check`.

**Cutting a release:**
1. Build the binaries from the commit you release (README.md, "Building"): `dinput8.dll`, the add-on, the launcher. `make_release` takes them from this checkout's `build\`, else the main worktree's (`--build-dir` to choose), and warns when one is older than the last commit of its sources (15 minutes' slack). It stamps a version resource into each copy (`tools/release/versioninfo.py`, version from `tools/manager/version.py`).
2. Set `VERSION` in `tools/manager/version.py` and commit. `make_release` packages `HEAD` with `git archive`, so nothing untracked or ignored gets in (no `extracted\`, no game data, no logs); it refuses a tree with uncommitted tracked changes unless `--allow-dirty`.
3. `python -I tools/release/make_release.py --out <dir> [--test-game "<game>" --test-ps2 <iso> --test-x360 <iso>]`. It downloads the embeddable package into `<dir>\_downloads` (or takes `--python-embed <zip>`), checks its sha256, assembles `<dir>\DW6 Overhaul\` and fails if any file names this machine's user (the user name, the home folder, the git identity) or, in a text file, the checkout's path. `content_scan.py` then refuses files of a game (by their first bytes), any file that is not text outside `python\`, `bin\` and `tools\fonts`, saves, ini, logs and the private notes, e-mail addresses outside the licence texts, and, when `extracted\pc` is there (or `--game-text`), eight words in a row of the game's English texts. Before anything is built, `check_settings.py` and `launcher\make_settings.py --check` compare features.md and the launcher's settings with the code. The linker's source paths inside `dinput8.dll` (the checkout path, no user name) are listed as notes. It writes `<dir>\DW6-Overhaul-<version>.zip`, `.zip.sha256` and `release.json` (commit, hashes, binaries).
4. The self-test (skip with `--no-test`) unpacks the zip into `<dir>\_test unpacked\` (a path with a space) and runs everything on the packaged `python.exe` with the `PYTHON*` variables removed and `PATH` cut to the Windows folders: the interpreter (`sys.path` must stay inside the package), `dw6manager --version`, no `.dw6-release-staging` in the package (the marker that lets a rebuild delete its old folder sits next to it, in `<dir>\`), `bin\ffmpeg.exe` (runs, has what the converters use, and is the one the manager finds), the top level of every script build_all runs and of every manager module (an `ImportError` fails), every module imported anywhere under `tools\` (found with `ast`; the Ghidra scripts are exempt), `build_all --plan`, and the launcher (every page drawn without a window, with test folders in place of the player's). With `--test-game` it also runs `check` and `plan` against that folder and compares the folder's listing (names, sizes, mtimes) before and after.
5. Upload the zip and its `.sha256` to the GitHub release; the texture pack parts go to Nexus (distribution.md §6.4). Because the zip carries an LGPL ffmpeg, also attach the FFmpeg source of the bundled commit to the same GitHub release (e.g. `git archive` of FFmpeg at `7b14643730`, see `licenses\ffmpeg-SOURCE.txt`), as that file and THIRD_PARTY_NOTICES.md say: BtbN's autobuild pages do not stay up.

**Tested 2026-12-21, with ffmpeg bundled** (commit `f924731`+, package 1,164 files, zip 75.6 MB, of which `bin\ffmpeg.exe` is 57.8 MB compressed, 138 MB unpacked): built from the pinned zip given with `--ffmpeg` (the default download of `FFMPEG_URL` itself was not run; the same file was fetched with curl and matched `FFMPEG_SHA256`); self-test passed, including the bundled ffmpeg checks; `check` and `plan` against a scratch game folder with a PS2 disc folder and a 360 disc folder (and, in a first run, the 360 ISO) found everything and left the folder unchanged; a second build into the same `--out` replaced the old package through the sibling marker, and no `.dw6-release-staging` is in the package or the zip.

**Tested 2026-12-21, before ffmpeg** (version 1.0.0, package 1,159 files, zip 17.7 MB; two builds of the same commit, one from the download, gave the same zip sha256): self-test passed; `check` against the real game folder with the PS2 and 360 ISOs found the DLL and add-on in the package's `bin\` and ticked core, hdr, laa, ps2_content, ps2_voices, ps2_music, movies_x360, movies_ps2; `plan` listed 36 build steps; the game folder was unchanged apart from `dw6overhaul.log`, which the game (running at the time) writes, so the comparison skips that one file. Both `.cmd` launchers were run from the unpacked zip (the window opened with its title; `dw6manager --version` and `status` printed). The packaged `tools\` equals the main checkout's `tools\` file for file (`__pycache__` aside). **Not tested:** an install from the package (into a stock copy of the game), a machine without a full Python (the test only hides it from `PATH`), the window driven by a person.

## 9. Added officers and other mods (`tools/manager/mgr_mods.py`)

On top of an install of the overhaul. Only `six_effects`, `menghuo` and the two grounds need the PS2 content too; the added officers and the moveset sets work without it since 2026-12-26 (new_characters.md 19). Each is made from the player's own games:

| Id | Entry | build_all | Needs | Better with |
|---|---|---|---|---|
| `six_effects` | real effects for the six PS2 characters (character_import.md 10) | `mod_effects` | Empires | |
| `menghuo` | Meng Huo, officer 41 (character_import.md 11) | `mod_menghuo`: kit, art, names, skills, voice, looks | Empires | WO3U: five more outfits |
| `orochi` | Orochi, 42 (import_orochi.md) | `mod_orochi`: kit, art, voice, effects | WO3U | WO2: English voice; Musou Orochi Z: true effects, a few more Japanese lines (the Japanese voice is WO3U's) |
| `jiangwei` | Jiang Wei, 43 | `mod_jiangwei`: kit, art, voice | DW8, WO3U, Musou Orochi Z | |
| `daqiao` | Da Qiao, 44 | `mod_daqiao`: kit, art, voice | DW8, WO3U | Musou Orochi Z: her fans, else the staff |
| `orochix` | Orochi X, 45 (new_characters.md 12) | `mod_orochix`: kit, art, voice, effects | WO3U | as Orochi |
| `daji` | Da Ji, 46 (new_characters.md 13) | `mod_daji`: kit, art, voice, effects | WO3U | as Orochi |
| `kiyomori` | Kiyomori Taira, 47 (new_characters.md 14) | `mod_kiyomori`: kit, art, voice, effects | WO3U | as Orochi |
| `wukong` | Sun Wukong, 48 | `mod_wukong`: kit, art, voice, effects | WO3U | as Orochi |
| `tadakatsu` | Tadakatsu Honda, 49 (new_characters.md 15) | `mod_tadakatsu`: kit, art, voice, effects | WO3U | as Orochi |
| `keiji` | Keiji Maeda, 50 (new_characters.md 16) | `mod_keiji`: kit, art, voice, effects | WO3U | as Orochi |
| `set_lubu_halberd` | moveset set for Lu Bu (moveset_sets.md) | `mod_set_lubu_halberd` | DW8 | |
| `set_weiyan_voulge` | moveset set for Wei Yan (moveset_sets.md, section 8) | `mod_set_weiyan_voulge` | DW8 | |
| `set_dianwei_axe` | moveset set for Dian Wei (moveset_sets.md, section 12) | `mod_set_dianwei_axe` | DW8 | |
| `set_daqiao_staff` | moveset set for Da Qiao; goes with her | `mod_set_daqiao_staff` | DW8, Da Qiao | |
| `set_guanping_greatsword` | moveset set for Guan Ping (moveset_sets.md 7) | `mod_set_guanping_greatsword` | DW8 | |
| `set_xiahoudun_podao` | moveset set for Xiahou Dun (moveset_sets.md, section 13) | `mod_set_xiahoudun_podao` | DW8 | |
| `set_luxun_twinswords` | moveset set for Lu Xun (moveset_sets.md, section 11) | `mod_set_luxun_twinswords` | DW8 | |
| `set_sunce_tonfa` | moveset set for Sun Ce (moveset_sets.md, section 14) | `mod_set_sunce_tonfa` | DW8 | |
| `set_huangzhong_bow` | moveset set for Huang Zhong (moveset_sets.md, section 15) | `mod_set_huangzhong_bow` | DW8 | |
| `set_menghuo_gauntlets` | moveset set for Meng Huo (moveset_sets.md, section 16) | `mod_set_menghuo_gauntlets` | DW8, Meng Huo | |
| `set_dongzhuo_bomb` | moveset set for Dong Zhuo (moveset_sets.md, section 17) | `mod_set_dongzhuo_bomb` | DW8 | |
| `set_xiahouyuan_bowrod` | moveset set for Xiahou Yuan (moveset_sets.md, section 18) | `mod_set_xiahouyuan_bowrod` | DW8 | |
| `set_sunshangxiang_wheels` | moveset set for Sun Shang Xiang (moveset_sets.md, section 19) | `mod_set_sunshangxiang_wheels` | DW8 | |
| `set_taishici_rods` | moveset set for Taishi Ci (moveset_sets.md, section 20) | `mod_set_taishici_rods` | DW8 | |
| `set_lingtong_nunchaku` | moveset set for Ling Tong (moveset_sets.md, section 21) | `mod_set_lingtong_nunchaku` | DW8 | |
| `set_zhenji_flute` | moveset set for Zhen Ji (moveset_sets.md, section 22) | `mod_set_zhenji_flute` | DW8 | |
| `set_zhoutai_curvedsword` | moveset set for Zhou Tai (moveset_sets.md, section 23) | `mod_set_zhoutai_curvedsword` | DW8 | |
| `ground_empires` | ground of Jiang Dong, He Bei, Tong Gate, Ru Xu Kou (sm5mod_ps3maps.md 10, 12) | `mod_ground_empires` | Empires | |
| `ground_jieting` | ground of Jie Ting (sm5mod_ps3maps.md 11, 12) | `mod_ground_jieting` | WO3U, the PS2 disc (map picture) | |
| `demonic_horse` | the bodies of the Demonic Red Hare and Matsukaze (king_horses.md 13, 14) | `mod_demonic` | WO3U | |
| `mythic_looks` | the models of the 41 officers' mythic weapons (mythic_weapons.md 5.7); without the variants from Warriors Orochi 3 | `mod_mythic` | | |
| `horse_cards` | pictures of the king horses and the mythic weapons (king_horses.md, mythic_weapons.md 13) | `mod_horses` | | |

`tools/newchars/officer.py` makes one part of an officer and knows what to do without a game; what the player should know it says in lines `NOTE:`. The painted walls behind the weapons are the same for all officers and are kept in the work folder for the next one (`tools/ui/keep.py`). The moveset sets, the grounds and the last two entries are `optional`: if one fails, that is a warning. A normal install never asks for these games and leaves the installed mods as they are.

```
dw6manager.py mods --game DIR [--empires-iso ISO] [--dw8 DIR ...] --mods six_effects,menghuo [--mod-options menghuo_unlock_in_battle]
dw6manager.py mods --game DIR --mods none          every mod off
```

`--mods` and `--mod-options` give the whole choice: what is not named goes off. `install` takes the same arguments.

**Menu sheets** (`mgr_sheets.py`). `station_e`, `charasel_e` and `name_e.lzp` hold pictures of all added officers. Every officer is drawn into the clean sheets on their own; then the 16-byte blocks that differ from the clean page are put together. The hi-res versions are named by the checksum of the page, so they are made again for the finished page. The king horses are one more texture of `station_e` (45), and the golden pictures of the mythic weapons are three more behind it (46-48). `horse_cards` makes 45 and the pictures of the 41 officers of the game; each added officer and set draws its own one together with its other pictures (`mythic_cards.py --only`), so adding or removing somebody never draws the others again. Without `horse_cards` textures 45-48 are left out. The DLL accepts exactly the sizes in `STATION_SIZES`; the installer checks that and says so when it is another one.

A page that was there in a larger version (the 4x portraits of the author's install, made on a graphics card) stays as large where it is the same; new parts of it are enlarged from 2x (`keep_larger`).

**Sharp pictures of the officers** (`sharpen`): the picture of the loading screen and after a battle, the face beside messages and the large portraits go through Real-ESRGAN at the end of an install once the page HD pack has downloaded it, or by the command `portraits`. Nothing depends on it: without the programs, or when it fails, the install is complete with the softer pictures. texture_upscale.md, last two sections.

**Effects** (`mgr_effects.py`). Orochi, Orochi X, Da Ji, Kiyomori, Sun Wukong, Tadakatsu and Keiji each have their own places in the effect bank. Each is built on the clean bank, then the places and textures are put together, so there is no build for every combination. With Orochi and Orochi X the five files are byte-identical to making one after the other by hand (2026-12-25).

**Moveset sets** lie in `mods\movesets\<officer>\<set>\` and change nothing until the player chooses one on the page Movesets (`[Movesets]`). Removing a set, or the officer it is for, clears the choice.

**Grounds** replace 12 and 3 files of the PS2 content (`Mod.makes`), so they have no file of their own as a mark. They are built on the terrain of the PS2 content (`--mod-base`), and that painting stays as the clean file: it is back when the entry goes off, and it stays when the build fails. In an install by hand they are told by the size of one file (`Mod.size_of`; the launcher reads the same from `check` in the catalogue).

**`ui/skill_tree.bin`** has one row of 392 bytes per officer. It is written with 50 rows or more (one more for each officer from 50 on), never with fewer than the file that is there, and stays when an officer is removed: a shorter file would lock the later officers.

**Layers.** Most change files everybody uses (`effect/*`, BulletData, WeaponModelData, three menu sheets, their 2x textures), so nothing is patched in place. For every file the game's `mods\` holds the version of the last mod that is on (order as in the table), else the clean one:

- `dw6overhaul_install\mods_base\`: the clean files, moved there the first time a mod replaces them.
- `dw6overhaul_install\mods_built\<id>\`: the built files, named by their sha256, and `build.json`. A mod that needs another game is built for every choice of the mods before it (only the steps in `table_steps` run again), so switching needs no disc after the first time. When a converter or something it imports changes, the entry counts as old and an update makes it again.
- `install.json`: `mods`, `mod_files`, and `mods_busy` while files are being changed. Each change goes to the journal first. A run that was cut off is taken back and finished by the next one. When a file cannot be written, the clean files come back and the mods are off.
- **Installing or removing components** puts the clean files back first and the mods on again afterwards. If the PS2 tables changed, the mods must be converted again: with the disc that happens by itself, without it they are switched off and the log says why.
- **Files that were put there by hand** are left alone, and the entry says so.
- The DLL must know the settings (`menghuo_unlock_in_battle` in `dinput8.dll`), else the entry asks for the overhaul first.

**In build_all** the steps run only when asked for (`--components mod_...`), with `--empires-iso`, `--mod-base` (the clean tables and sheets) and `--mod-textures` (the installed hi-res textures). They have no manifest rows. `build_manifest.py` ignores Meng Huo's files when the scanned game has him.

**Another officer or set is data only**, when their converter tables exist:

1. a row in `tools/newchars/officers.json` (`officers` or `sets`; the fields are explained there). It gives the build steps, the component `mod_<id>`, the entry of the manager and the files that make an old build old;
2. an entry in `tools/manager/catalogue.json` with `"how": "mod"`, `"part": "<id>"`, the files that show it is there, and for an officer `switch` (the key in `[Content]`);
3. for a set with a mythic weapon: its place in `SETS` of `tools/ui/mythic_cards.py`, the same as in `src/game/mythic_weapons.cpp`;
4. a line in this table and in `docs/content_contract.md` (officer number and key).

`tests/installer_test.py` names what is missing. The DLL must have a slot for the officer. Meng Huo, the Empires effects and the horses are not in the table: they have steps of their own.

**Tested with the first two entries (2026-12-24), on throwaway game folders, nothing in game:** all twelve changes between the four choices, from either starting order, compared with builds made by the converters alone; "none" gives the PS2-only files byte for byte; both together are byte-identical to the author's working files; wrong, missing and foreign discs; no PS2 content; a stop at each of the 181 file operations of switching off and on, then repaired; a locked file; components and mods together; full uninstall; the window driven by a script. Not tested: a real Empires disc of another region, a full PS2 build with the mods in one go.
