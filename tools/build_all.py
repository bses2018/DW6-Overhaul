"""Rebuild the overhaul's mods\\ folder from the player's own game files: one command over the converters.

    python -I tools/build_all.py --pc "<PC game folder>" --ps2-iso "<PS2 ISO or a folder with its root files>"
           [--x360-iso <ISO or folder>] [--jp-voices <Japanese PC game folder>] [--jp-ps2 <Japanese PS2 disc>]
           [--empires-iso <PS3 disc> --mod-base <folder> --mod-textures <folder>]
           [--ffmpeg <ffmpeg.exe>] --out "<game>\\mods"
           [--work <folder>] [--components maps,scenario,...] [--steps id,...] [--force id,...]
           [--plan] [--verify] [--allow-gpu] [--pack-art]

--plan       print the step list (order, status, inputs, commands, installed outputs); runs nothing.
--verify     check --out against tools/manifest.tsv (per file class, see below); runs nothing.
(neither)    run the steps, then verify. Up to DW6_STEP_JOBS steps (default 3) run side by side, each once the
             steps it depends on are settled (run(): deps, plus the scheduling-only AFTER table for steps that
             share files without a dependency); DW6_STEP_JOBS=1 runs them one at a time in declaration order.
             Each step's output is printed as one block when it ends. Resumable: a step whose installed outputs
             already match the manifest is skipped, and so is an intermediate step whose stamp
             (WORK/.build_all/<id>.ok) is present, unless a step it depends on ran in this session or it is
             named in --force.
--pack-art   the texture pack installed after this build supplies the ui.art files: ui.art is not built.

The converters are not rewritten here. Each runs as a subprocess with the environment
    DW6_ROOT = WORK   (the tools read WORK/extracted/... and write WORK/extracted/port/...)
    DW6_GAME = --pc   (stock files read from the game folder: DW6_WIN.exe, bgm/BGMLink.g1l)
    DW6_MODS = --out  (the mods tree being built; a few tools read earlier outputs from it)
    DW6_GLYPH_INC = WORK/src/game/ps2maps_glyphs.inc (compared with the checkout's copy, which the DLL is built with)
Scripts under tools/stage and tools/scenario run from their own folder without -I (they import their
siblings); all others run with -I (so PYTHONHASHSEED=0, set for all, reaches only the former). All run with
-B -X utf8. After a step, its outputs are copied from WORK into --out.

--extracted DIR reuses an existing extracted tree (DIR/pc, ps2, ps2_disc, jp_pc, ps2_jp) through directory
junctions instead of the extraction steps: for development and the reproducibility checks. The junction
targets are only read. Never delete a WORK folder with a recursive tool that follows junctions; remove the
junctions (rmdir) first.

File classes (tools/manifest.tsv, written by tools/build_manifest.py):
    hash        pure-Python output, must be byte-identical (sha256)
    hash-fonts  GDI text rendered with installed fonts: sha256, after a font pre-check
    encoder     ffmpeg output (voice tail, BGM 40-42, PS2 movies): size reported, bytes depend on the ffmpeg build.
                The manifest was made with an msys2 ffmpeg 9.0.2; the release bundles another build (bin\\ffmpeg.exe).
                Compared on one clip of each kind: the Vorbis voices and music have the same sizes (only the Ogg
                stream serial numbers differ; the decoded audio is identical), a PS2 movie differs by ~0.01%.
                A size difference is a note; an empty file, or a movie of another size that ffmpeg cannot decode
                (the first 2 s of every stream), is a failure.
    gpu         Real-ESRGAN output or built from it (textures, hi-res UI art, briefing ground, movie 254):
                presence and size reported; not reproducible bit for bit across GPUs/drivers
    copy        straight copy from a disc (360 movies): size must match

The components mod_* (the added officers and the effects of tools/manager/mgr_mods.py) are not part of a
normal build and have no rows in the manifest: their outputs depend on what else is installed. They read the
tables and menu sheets they change from --mod-base, a folder laid out like mods\\ with the files as they are without the
mod, and hi-res textures from --mod-textures. --out must be a folder of its own, not the game's mods folder.
The components look_* (outfits from other games) have no rows either: their files follow the converters.

A converter that runs long can print lines "@@ <done>/<all> <what>": they are passed on as "[part] <step> <done>/<all>
<what>" while it runs. Its lines "NOTE: ..." (what the player does not get, and why) are printed when the step ends.
Standard library only.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

GAMES = ('dw8', 'wo3u', 'woz', 'wo2', 'strikeforce')     # options of their own name; only outfits and added officers read them
TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TOOLS)
MANIFEST = os.path.join(TOOLS, 'manifest.tsv')

# ----------------------------------------------------------------------------------------------- data tables
NEW_K = (23, 24, 25, 26, 27)             # PS2 map k -> PC map k + 1
OBJ_K = (23, 24, 26)                     # their objects-only layouts feed the terrain (sdf_compile.OBJ_MAPS)
MOVESET = [(20, 'Choukou', 'zhanghe'), (22, 'Souhi', 'caopi'), (23, 'Taishiji', 'taishici'),
           (27, 'Ryoutou', 'lingtong'), (30, 'Bachou', 'machao'), (40, 'Getsuei', 'yueying')]
# weapon models: (file, converter, PS2 model entry, PS2 texture entry)
WEAPONS = [('W093_Bachou0', 'g1m_write', 755, 869), ('W069_Souhi0', 'g1m_write', 741, 855),
           ('W072_Taishiji0', 'g1m_write', 744, 858), ('W063_Choukou0', 'g1m_skinned', 737, 851),
           ('W084_Ryoutou0', 'g1m_skinned', 750, 864), ('W123_Getsuei0', 'g1m_skinned', 767, 881)]
# PS2 scenario id -> PC slot, for the seven battles on stock maps (ps2_to_pc.SEVEN). Installed as
# mods\ps2\scenario\{PS2 id + 1}sn_e.bin (src/game/ps2content.cpp kNewScn); the slot only picks a check.
SEVEN = {51: 8, 54: 18, 55: 19, 59: 12, 60: 38, 61: 43, 62: 3}
NEW_SCN = (50, 52, 53, 56, 57, 58)       # scenarios on the new maps: ps2_NN_as_pc{NN+1}
# 32-byte sound-stage file for map 22's slot, hand-written on 2026-12-18 (ps2_maps.md §9, sndstg); no tool made it
SNDSTG22 = bytes.fromhex('01000000' '0c000000' '14000000' '02000000' '14000000' '00000000' '14000000' '00000000')
FONTS = ['Courgette', 'Ink Free', 'Palatino Linotype', 'Varela Round', 'Segoe Print', 'Verdana']
# shipped in tools/fonts (SIL Open Font License 1.1, licence files beside them) and loaded per process by
# tools/ui/gdi_text.py, so they need not be installed; the other four come with Windows 10/11
FONT_DIR = os.path.join(TOOLS, 'fonts')
SHIPPED_FONTS = {'Courgette': 'Courgette-Regular.ttf', 'Varela Round': 'VarelaRound-Regular.ttf'}
TEX_CATS = ['officer', 'weapon', 'ui_portrait', 'ui_banner', 'ui_menu', 'ui_font', 'ui_minimap', 'stage_obj',
            'stage_ground', 'generic', 'crowd', 'mount_siege', 'stage_env', 'briefing', 'item', 'effect']
# installed files known to be stale: the manifest takes the expected bytes from the build output instead.
# The ten briefing Ground / HeightMap files are made from the SDF heights (briefing.py build); the installed ones
# predate the 2026-12-21 SDFs (ps2_maps.md 27.3: they validate against them, so they were not rebuilt), and the
# cold build of that day, on SDFs byte-identical to the installed ones, gives other bytes (installer_pipeline.md 4.1)
STALE = {'ps2/stage/briefing/S%02d-%s.bin' % (k + 1, f): 'extracted/port/stage_maps/ps2_%02d/S%02d-%s.bin' % (k, k + 1, f)
         for k in NEW_K for f in ('BriefingGround', 'HeightMap')}
IGNORE = ['textures/*.bak', 'textures/*.pre-*']
# files of a normal build that the guest characters (mod_*) replace with their own version: see build_manifest.py
MOD_SHARED = ('action/unit/motion/BulletData.bin', 'action/weapon/model/WeaponModelData.bin', 'effect/efffix.bin',
              'ui/name_e.lzp', 'ui/station_e.lzp')
# path class rules (first match wins; default 'hash')
CLASS_RULES = [
    ('movie/movie254.wmv', 'gpu'),
    ('movie/movie19[3-9].wmv', 'encoder'), ('movie/movie2[0-5][0-9].wmv', 'encoder'),
    ('movie/*.wmv', 'copy'),
    ('textures/*', 'gpu'), ('renbu_aura/*', 'hash'),
    ('sound/voice/voice.bin', 'encoder'), ('sound/voice_jp/voice.bin', 'encoder'),
    ('sound/voice/voiceidx.bin', 'encoder'), ('sound/voice_jp/voiceidx.bin', 'encoder'),
    ('sound/se_jp/*', 'encoder'), ('sound/se/*', 'encoder'),
    ('bgm/*.g1l', 'encoder'),
    ('ps2/ui/battle/btl*_e.lzp', 'gpu'), ('ui/camp_e.lzp', 'gpu'), ('ui/chara/*', 'gpu'),
    ('ui/narration/chara*.lzp', 'gpu'), ('ui/stsel_e.lzp', 'gpu'), ('ps2/stage/briefing/*-BriefingGround.g1t', 'gpu'),
    ('ui/battle/btl*_e.lzp', 'hash-fonts'), ('ui/station_e.lzp', 'hash-fonts'), ('ui/snsel_e.lzp', 'hash-fonts'), ('ui/narration/narration_e.lzp', 'hash-fonts'),
    ('ui/name_e.lzp', 'hash-fonts'),
]


# outfits from other games: look -> the games it can come from, the first one given is taken; their numbers 3-8 in this
# order (tools/outfits/make_looks.py)
LOOKS = {'dw3': ('wo3u', 'dw8'), 'dw4': ('wo3u', 'dw8'), 'dw5': ('wo3u', 'dw8'), 'dw7': ('wo3u', 'dw8'), 'dw8': ('dw8',),
         'evolved': ('wo3u', 'strikeforce')}
# the large picture of Diao Chan's evolved outfit (tools/outfits/diaochan_evolved.py): the name is made from her texture
DIAO_CHAN = 'textures/c6a960b3_dxt5_512x1024.dds'

SIDE_BANNERS = (2, 5, 6, 9, 10, 16, 18)     # stock battles with a PS2 scenario (SIDES in tools/ui/battle_banners.py)


def file_class(rel):
    for pat, c in CLASS_RULES:
        if fnmatch.fnmatch(rel, pat):
            return c
    return 'hash'


class Step:
    """One pipeline step.
    cmds:    list of commands; a command is (script under tools/, [args]) or ('@func', name) for a built-in.
             Args may use {work} {pc} {ps2} {x360} {jp} {jp_ps2} {empires} {dw8} {wo3u} {woz} {wo2} {strikeforce}
             {mod_base} {mod_textures} {ffmpeg} {out} {py}. A tuple of args is left out when an input it names is not given.
    needs:   user inputs/tools the step requires (pc, ps2, x360, jp, jp_ps2, empires, dw8, wo3u, woz, wo2, strikeforce,
             mod_base, ffmpeg, bash, gpu, fonts). 'wo3u|dw8': one of the two is enough.
    deps:    step ids that must run first.
    install: [(source under WORK, destination under --out)]; a source ending in '/' copies the whole tree.
    same:    [(file under WORK, file under --out)] that must be byte-identical for the step to count as up to date
             (two steps that install the same files: the --out copy may be the other one's).
    status:  verified (re-run here, byte-identical), wired (argv read from the code, not re-run),
             manual (no script does it yet: printed, not run), gpu (runs only with --allow-gpu).
    """

    def __init__(self, sid, comp, cmds, needs=(), deps=(), install=(), status='wired', outs=(), note='', same=()):
        self.id, self.comp, self.cmds, self.needs, self.deps = sid, comp, cmds, tuple(needs), tuple(deps)
        self.install, self.status, self.outs, self.note = list(install), status, list(outs), note
        self.same = list(same)


def P(*a):
    return '/'.join(('extracted', 'port') + a)


def steps():
    S = []
    add = S.append
    # --- base extraction ------------------------------------------------------------------------------------
    add(Step('base.pc', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc'])],
             needs=['pc'], outs=['extracted/pc/scenario'], note='1.8 GB; LZP2 entries decompressed; names from DW6_WIN.exe'))
    add(Step('base.pc_list', 'base', [('linkdata/linkdata.py', ['list', '--pc', '{pc}', '--csv', '{work}/extracted/lists/pc.csv'])],
             needs=['pc'], outs=['extracted/lists/pc.csv'], status='verified',
             note='re-run: identical to the existing extracted/lists/pc.csv'))
    add(Step('base.ps2', 'base', [('linkdata/linkdata.py', ['extract', '--ps2', '{ps2}', '-o', '{work}/extracted/ps2'])],
             needs=['ps2'], outs=['extracted/ps2/0004.bin'], status='verified',
             note='1,463 entries; entries 0, 4, 115, 1032, 1459 re-extracted byte-identical'))
    add(Step('base.ps2_disc', 'base', [('ps2/disc_extract.py', ['{ps2}', '{work}/extracted/ps2_disc'])],
             needs=['ps2'], outs=['extracted/ps2_disc/SLUS_217.74'], status='verified',
             note='root files (ELF, LINKVOI/BGM/SE, LINKMOV0/1.IDX); the small ones re-extracted byte-identical'))
    add(Step('base.pc_voice', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                               '--ids', '3,1571'])],
             needs=['pc'], outs=['extracted/pc/sound/voice/voice.bin'],
             note='only the stock voice index and bank (entries 3 and 1571), for the Japanese bank without a PS2 disc; '
             'the same bytes base.pc writes'))
    add(Step('base.jp', 'base', [('@func', 'copy_jp')], needs=['jp'], outs=['extracted/jp_pc/voice/voice_jp.bin'],
             status='wired', note='--jp-voices is the installed Japanese PC game folder (LINKDATA entries 3 + 1570 are '
             'taken out by audio/jp_extract.py) or a folder with voice_jp.bin + voiceidx_jp.bin. Not run on a real '
             'Japanese install here (the one source was an installer stream, docs/re/voices.md)'))
    add(Step('base.ps2_jp', 'base', [('audio/jp_extract.py', ['ps2extract', '{jp_ps2}', '{work}/extracted/ps2_jp'])],
             needs=['jp_ps2'], outs=['extracted/ps2_jp/LINKVOI.BIN'],
             note='--jp-ps2 is the Japanese PS2 disc (Shin Sangoku Musou 5 Special, either disc image, or a folder with '
             'LINKVOI.IDX/.BIN): only its voice archive is copied, for the Japanese PS2-only lines'))
    # the sound-effect banks, for the Japanese battle shouts (se_jp). A Japanese source without one is not an error:
    # jp_extract says so and writes nothing, and the shouts stay English
    add(Step('base.pc_se', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                            '--ids', '1,2'])],
             needs=['pc'], outs=['extracted/pc/sound/se/se.bin'],
             note='only the stock sound-effect index and bank (entries 1 and 2); the same bytes base.pc writes'))
    add(Step('base.jp_se', 'base', [('audio/jp_extract.py', ['seextract', '{jp}', '{work}/extracted/jp_pc/se'])],
             needs=['jp'], outs=['extracted/jp_pc/se/se_jp.bin'],
             note='the sound-effect bank of the Japanese PC release, found in LINKDATA by its content (or ready-made '
             'se_jp.bin + seidx_jp.bin). Checked on the real Japanese LINKDATA'))
    add(Step('base.ps2_jp_se', 'base', [('audio/jp_extract.py', ['ps2seextract', '{jp_ps2}', '{work}/extracted/ps2_jp'])],
             needs=['jp_ps2'], outs=['extracted/ps2_jp/LINKSE.BIN'],
             note='LINKSE.IDX/.BIN of the Japanese PS2 disc (16 MB; on both discs, the same file)'))
    add(Step('base.pc_mods', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                              '--ids', '1,2,4-160,1191-1307,1539-1570'])],
             needs=['pc'], outs=['extracted/pc/action/unit/motion/BulletData.bin', 'extracted/pc/action/unit/motion/PtnMotion09.bin'],
             note='310 MB: the stock files the character mods read, with all motion files (the officers without a full set of their '
             'own take the rest from PtnMotion00-09); the same bytes base.pc writes'))
    add(Step('base.pc_bodies', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                                '--ids', '934-974'])],
             needs=['pc'], outs=['extracted/pc/action/unit/model/N40_Getsuei.g1m'],
             note='the bodies of the 41 officers, for outfits and characters of other games; the same bytes base.pc writes'))
    add(Step('base.pc_diaochan', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                                  '--ids', '1036'])],
             needs=['pc'], outs=['extracted/pc/action/unit/model/P15_Chousen_A.g1t'],
             note='the texture Diao Chan\'s evolved outfit is painted on; the same bytes base.pc writes'))
    add(Step('base.pc_weapons', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                                 '--ids', '1308-1523'])],
             needs=['pc'], outs=['extracted/pc/action/weapon/model/W030_Chouun0.g1m', 'extracted/pc/action/weapon/model/W182_Shibai2.g1t'],
             note='the weapon models of the game, for the looks of the mythic weapons; the same bytes base.pc writes'))
    add(Step('base.pc_horse', 'base', [('linkdata/linkdata.py', ['extract', '--pc', '{pc}', '-o', '{work}/extracted/pc',
                                                               '--ids', '998'])],
             needs=['pc'], outs=['extracted/pc/action/unit/model/H64_Horse5.g1m'],
             note='the Red Hare King, for the Demonic Red Hare and Matsukaze; the same bytes base.pc writes'))
    add(Step('base.ps2_jieting', 'base', [('linkdata/linkdata.py', ['extract', '--ps2', '{ps2}', '-o', '{work}/extracted/ps2',
                                                                    '--ids', '975'])],
             needs=['ps2'], outs=['extracted/ps2/0975.bin'],
             note='the map picture of Jie Ting, for the colours of its ground from Orochi 3; the same bytes base.ps2 writes'))
    # --- PS2 maps 24-28 (ps2_maps.md §16.8 order; the docs' older §9.1/§13.1 order put layout first) ----------
    base = ['base.pc', 'base.ps2']
    # the terrain reads the objects-only layout of OBJ_K (sdf_compile.objects_dir: the floors its rail pins stay
    # under, Ru Xu Kou's walkways); the full layout (maps.layout) reads the terrain, so it cannot come first
    add(Step('maps.sdf', 'maps', [('stage/stage_layout.py', [str(k) for k in OBJ_K] + ['--objects']),
                                  ('stage/sdf_compile.py', ['new'])], deps=base,
             outs=[P('stage', 'sdf', 'stage%02d.sdf' % (k + 1)) for k in NEW_K] +
             [P('stage_maps', 'objects', 'ps2_%02d' % k, 'S%02d-Opl2.bin' % (k + 1)) for k in OBJ_K],
             note='about 10-12 min CPU, one process per map (DW6_JOBS caps them; default CPU threads - 1); heights '
             'reproduce exactly without --smooth (checked in memory). First the objects-only layouts of maps %s '
             '(stage_layout --objects, ~40 s each), side by side. Cold build of 2026-12-21: the five SDFs byte-identical '
             'to the installed ones' % ', '.join(map(str, OBJ_K))))
    add(Step('maps.layout', 'maps', [('stage/stage_layout.py', [str(k) for k in NEW_K])] +
             [(t, ['fix', str(k)]) for t in ('stage/stage_items.py', 'stage/stage_walls.py') for k in NEW_K], deps=['maps.sdf'],
             outs=[P('stage_maps', 'ps2_%02d' % k, 'S%02d-Opl2.bin' % (k + 1)) for k in NEW_K],
             status='verified', note='verified from the installed SDFs with the warm stage_maps/cache (44 files byte-identical); '
             'reads stage/sdf (the set-piece boulders) and the PS2 heights (water). stage_items fix: the pot / crate sec4 '
             'types (ps2_maps.md 23), which were patched into the installed Opl2s and missing from a cold build until '
             '2026-12-21. stage_walls fix: the player-only walls at the troop entrances and He Bei\'s ramp (ps2_maps.md 28)'))
    add(Step('maps.water', 'maps', [('stage/stage_water.py', ['build', '25'])], deps=['maps.layout'],
             outs=[P('stage_maps', 'ps2_25', 'S26-FloodRise.bin')], status='verified', note='verified after maps.layout'))
    add(Step('maps.cells', 'maps', [('stage/stage_cells.py', ['build'])], deps=['maps.water'],
             outs=[P('stage_maps', 'ps2_%02d' % k, 'S%02d-step.bin' % (k + 1)) for k in NEW_K], status='verified',
             note='verified from the installed upstream files: the 28 installed cell files byte-identical'))
    add(Step('maps.logic', 'maps', [('stage/stage_logic.py', ['build'])], deps=['maps.cells'],
             outs=[P('stage_maps', 'ps2_%02d' % k, 'area%02d.bin' % (k + 1)) for k in NEW_K], status='verified',
             note='verified from the installed upstream files (area, alg, Act, WinCamera, gimmickpac; the ground files are copies)'))
    add(Step('maps.minimap', 'maps', [('stage/minimap.py', ['build']), ('@func', 'check_glyph_inc')], deps=['maps.logic'],
             outs=[P('stage_maps', 'ps2_%02d' % k, 'mm%02d.lzp' % (k + 1)) for k in NEW_K],
             status='verified', note='verified from the installed upstream files; also writes the glyph table the DLL is '
             'compiled with, which must equal src/game/ps2maps_glyphs.inc (it does)'))
    add(Step('maps.brief_art', 'maps', [('stage/briefing.py', ['export-ground']), ('@func', 'brief_gpu')],
             deps=base, needs=['gpu'], status='gpu',
             outs=['extracted/upscale/ps2art/brief/up/g%02d.png' % k for k in NEW_K],
             note='Real-ESRGAN x4 of brief/in/gKK.png -> brief/up/gKK.png, five pictures of 256 x 256. Without them, or when '
             'they fail the PSNR check, briefing.py falls back to Lanczos (BriefingGround.g1t differs: class gpu)'))
    add(Step('maps.briefing', 'maps', [('stage/briefing.py', ['build'])], deps=['maps.sdf'],
             outs=[P('stage_maps', 'ps2_%02d' % k, 'S%02d-HeightMap.bin' % (k + 1)) for k in NEW_K], status='verified',
             note='verified from the installed SDFs: the 20 Base/Ground .bin and HeightMap files (S26 = the ps2_25 build, the '
             'installed S26 pair is stale); BriefingGround.g1t needs maps.brief_art for the installed bytes'))
    add(Step('maps.sndstg', 'maps', [('@func', 'write_sndstg22')], install=[], status='verified',
             outs=['extracted/port/sndstg/sndstg22.bin'],
             note='GAP closed here: the 32-byte file was hand-written; byte-identical to the installed one'))
    # --- scenarios and common tables -------------------------------------------------------------------------
    add(Step('scn.new_maps', 'scenario', [('scenario/ps2_to_pc.py', ['--new-maps'])], deps=['maps.logic', 'base.ps2_disc'],
             outs=[P('scenario', 'ps2_%02d_as_pc%02d.bin' % (n, n + 1)) for n in NEW_SCN], status='verified',
             note='verified after maps.logic from the installed upstream files; needs stage_maps/ps2_KK/S##-Act.bin from maps.logic, or fix_act_waits silently writes old bytes'))
    add(Step('scn.seven', 'scenario', [('scenario/ps2_to_pc.py', ['--all-seven'])], deps=base + ['base.ps2_disc'],
             outs=[P('scenario', 'ps2_%02d_as_pc%02d.bin' % (n, s)) for n, s in SEVEN.items()], status='verified',
             note='GAP closed here: these were hand-copied to mods\\ps2\\scenario\\{n+1}sn_e.bin'))
    add(Step('scn.merge03', 'scenario', [('scenario/merge_char_events.py', ['merge', '3'])], deps=base + ['base.ps2_disc'],
             outs=[P('scenario', 'merge_03.bin')], status='verified'))
    add(Step('scn.unittype', 'scenario', [('scenario/ps2_units.py', ['looks'])], deps=base + ['base.ps2_disc'],
             outs=[P('officers_fix', 'unittype.bin')], status='verified',
             note='"looks" (names + Han Sui\'s generals\' PS2 looks, officer_names.md 9; installed 2026-12-21, md5 '
             'd1df8786), not "names" (until 2026-12-21) or "build"'))
    # --- text and UI -------------------------------------------------------------------------------------------
    add(Step('text.story', 'text', [('text/build_story_text.py', [])], deps=base + ['base.ps2_disc'],
             outs=[P('text_mods', 'mods', 'ui', n) for n in ('stsel_e.mes', 'snsel_e.mes', 'narration_e.mes', 'loading_e.mes')],
             status='verified'))
    add(Step('ui.viewdata', 'ui', [('ui/battle_banners.py', ['view'])], deps=['maps.sdf'], outs=[P('common', 'viewdata.bin')],
             status='verified', note='verified from the installed SDFs'))
    add(Step('ui.names', 'ui', [('ui/battle_banners.py', ['names'])], deps=base, needs=['fonts'],
             outs=[P('ui', 'snsel_e.lzp'), P('ui', 'narration', 'narration_e.lzp')], status='verified',
             note='prefers an installed snsel/narration pack in --out (DW6_MODS) as its base'))
    add(Step('ui.sides', 'ui', [('ui/battle_banners.py', ['sides'])], deps=base, needs=['fonts'],
             outs=[P('ui', 'battle_sides', 'btl%02d_e.lzp' % n) for n in SIDE_BANNERS],
             note='the winner shown after the PS2 scenarios on stock battles (battle_ids.md 12)'))
    add(Step('ui.station', 'ui', [('ui/station_banners.py', [])], deps=base, needs=['fonts'],
             outs=[P('ui', 'mods', 'ui', 'station_e.lzp')], status='verified'))
    add(Step('ui.officer', 'ui', [('ui/officer_names.py', ['build'])], deps=base, needs=['fonts'],
             outs=[P('ui', 'name_e.lzp')], status='verified',
             note='also writes textures/9871ba54 (2x) when the upscaled 07895702 is in --out\\textures: rerun after textures'))
    # CPU variants of the PS2 art (the installed set is the hi-res variant built from Real-ESRGAN art: see ui.art_hires)
    ui_cpu = [('ui/weapon_cards.py', []), ('ui/weapon_cards.py', ['--narration']), ('ui/stsel_art.py', []),
              ('ui/battle_banners.py', ['build'])]
    add(Step('ui.art', 'ui', ui_cpu, deps=base,
             outs=[P('ui', 'mods', 'ui', 'camp_e.lzp'), P('ui', 'mods', 'ui', 'stsel_e.lzp')] +
             [P('ui', 'battle', 'btl%02d_e.lzp' % n) for n in range(25, 30)],
             note='CPU (bicubic/Lanczos) art: NOT what is installed today (class gpu). AUTHOR DECISION: ship these, '
             'or take the hi-res art from the texture pack / a local GPU run (ui.art_hires)'))
    U = '{work}/extracted/upscale/ps2art'
    add(Step('ui.art_hires', 'ui_hires',
             [('upscale/upscale.py', ['gpu-script']), ('upscale/upscale.py', ['ps2art', 'export']),
              ('@func', 'run_gpu:ps2art'), ('upscale/upscale.py', ['ps2art', 'build']),
              ('ui/stsel_art.py', ['--src', U + '/src/stsel', '--out', U + '/out/ui']),
              ('ui/weapon_cards.py', ['--src', U + '/src/cards', '--out', U + '/out/ui']),
              ('ui/weapon_cards.py', ['--narration', '--src', U + '/src/narration', '--out', U + '/out/ui']),
              ('ui/battle_banners.py', ['build', '--src', U + '/src/battle', '--out', U + '/out/port'])],
             deps=base, needs=['gpu', 'fonts'], status='gpu',
             outs=['extracted/upscale/ps2art/out/ui/mods/ui/stsel_e.lzp'],
             note='argv of the four tools/ui builds reconstructed from the output layout (the 12-13 run was driven by a '
             'wrapper not in the repo)'))
    # --- movesets and weapons ----------------------------------------------------------------------------------
    W = lambda *a: '{work}/' + P(*a)   # noqa: E731
    add(Step('moveset.tables', 'moveset', [('weapon/port_weapon_tables.py', [])], deps=base,
             outs=[P('weapon', 'WeaponData.bin'), P('weapon', 'bullet_remap.csv')]))
    add(Step('moveset.bones', 'moveset', [('anim/bonemap_build.py', ['motion', 'caocao'])] +
             [('anim/bonemap_build.py', ['rest', c]) for _, _, c in MOVESET] + [('anim/bonemap_extra.py', ['fit'])],
             deps=base, outs=['extracted/anim/map/%s_rest.json' % c for _, _, c in MOVESET] + ['extracted/anim/map/helpers.json']))
    add(Step('moveset.anim', 'moveset', [('anim/ps2_to_g1a.py', ['port', c, W('motion', '%02d%s_sec2' % (n, nm))])
                                         for n, nm, c in MOVESET], deps=['moveset.bones'],
             outs=[P('motion', '%02d%s_sec2' % (n, nm)) for n, nm, _ in MOVESET]))
    add(Step('moveset.containers', 'moveset', [('moveset/ps2_tables_to_pc.py', ['port', '--standin-weapons'])] +
             [('moveset/build_container.py', ['build', W('moveset', '%02d_sec01_standin.bin' % n), W('motion', '%02d%s' % (n, nm)),
                                              W('build', '%02d%s.bin' % (n, nm))]) for n, nm, _ in MOVESET],
             deps=['moveset.tables', 'moveset.anim'], outs=[P('build', '%02d%s.bin' % (n, nm)) for n, nm, _ in MOVESET],
             note='build_container argv reconstructed (an in-memory build matched all six extracted/port/build files); the bank '
             'argument is the prefix motion/NNName (build_container finds NNName_sec2; the cold build of 2026-12-21 passed the '
             '_sec2 folder itself and failed)'))
    wcmds = []
    for f, conv, m, t in WEAPONS:
        wcmds.append(('weapon/%s.py' % conv, ['ps2', str(m), W('weapon', 'g1m', f + '.g1m')]))
        wcmds.append(('weapon/g1t_write.py', ['ps2:%d' % t, W('weapon', 'g1m', f + '.g1t'), '--png', W('weapon', 'g1m', f + '_tex.png')]))
    wcmds += [('weapon/g1m_skinned.py', ['banks', str(n), W('weapon', 'banks', '%02d%s' % (n, nm))])
              for n, nm, _ in MOVESET if n in (20, 27, 40)]
    add(Step('moveset.weapons', 'moveset', wcmds, deps=base, outs=[P('weapon', 'g1m', f + '.g1m') for f, _, _, _ in WEAPONS]))
    add(Step('moveset.weapon_kits', 'moveset', [('weapon/build_kits.py', [])],
             deps=['moveset.weapons', 'moveset.containers'], outs=[P('weapon_kits', 'YueYing', 'mods')]))
    add(Step('moveset.camera', 'moveset', [('moveset/victory_camera.py', ['build'])], deps=base,
             outs=[P('camera', 'wlview.bin')], status='verified',
             note='re-run: byte-identical to the installed camera/wlview.bin'))
    add(Step('moveset', 'moveset', [('moveset/build_kits.py', []), ('moveset/preflight.py', ['kits'])],
             deps=['moveset.weapon_kits', 'moveset.camera', 'base.pc_list'], outs=[P('kits', 'ALL', 'mods', 'camera', 'wlview.bin')],
             note='preflight "all" needs extracted/port/build/10Chouun_rosetta.bin, which has no recipe, so only "kits" runs'))
    # --- audio --------------------------------------------------------------------------------------------------
    add(Step('voice', 'voice', [('audio/voice_port.py', ['build', '--ffmpeg', '{ffmpeg}'])], deps=base + ['base.ps2_disc'],
             needs=['ffmpeg'], outs=[P('audio', 'mods', 'sound', 'voice', 'voice.bin')],
             note='clips 0-4015 are byte copies but for the 74 lines recorded again for the PS2; those and the PS2 tail '
             'are a bitexact Vorbis encode (same ffmpeg build -> same bytes)'))
    add(Step('voice.again', 'voice', [('audio/voice_port.py', ['text']),
                                      ('audio/se_port.py', ['english', '--pc-se', '{work}/extracted/pc/sound/se', '--us', '{work}/extracted/ps2_disc',
                                                            '--ffmpeg', '{ffmpeg}', '--out', '{work}/' + P('audio')])],
             deps=base + ['base.ps2_disc'], needs=['ffmpeg'],
             outs=[P('audio', 'mods', 'common', 'message_e.bin'), P('audio', 'mods', 'sound', 'se', 'se.bin')],
             note='what belongs to the lines recorded again (Ma Chao, Taishi Ci, Yue Ying): their words, and 16 English shouts'))
    jp_idx = 'mods/sound/voice_jp/voiceidx.bin'
    add(Step('voice_jp', 'voice_jp', [('audio/voice_port.py', ['jpbank'])], deps=['voice', 'base.jp'], needs=['jp'],
             outs=[P('audio', 'mods', 'sound', 'voice_jp', 'voice.bin')],
             same=[(P('audio') + '/' + jp_idx, jp_idx[5:])],
             note='on the built English bank: JP ids 0-4015 + the English PS2 lines (the US PS2 disc has no Japanese '
             'track; voice_jp.ps2jp takes them from the Japanese PS2 disc)'))
    add(Step('voice_jp.ps2jp', 'voice_jp_ps2', [('audio/voice_port.py', ['jpbank', '--jp-ps2', '{work}/extracted/ps2_jp',
                                                                        '--ffmpeg', '{ffmpeg}', '--out', '{work}/' + P('audio_jpps2')])],
             deps=['voice', 'base.jp', 'base.ps2_jp'], needs=['jp', 'jp_ps2', 'ffmpeg'],
             outs=[P('audio_jpps2', 'mods', 'sound', 'voice_jp', 'voice.bin')],
             same=[(P('audio_jpps2') + '/' + jp_idx, jp_idx[5:])],
             note='voice_jp with the PS2-only lines in Japanese, converted from the Japanese PS2 disc (English per clip '
             'where one is unusable); the same ids and count'))
    add(Step('voice_jp.pc', 'voice_jp_pc', [('audio/voice_port.py', ['jpbank', '--pc-only', '--out', '{work}/' + P('audio_pc')])],
             deps=['base.pc_voice', 'base.jp'], needs=['jp'], outs=[P('audio_pc', 'mods', 'sound', 'voice_jp', 'voice.bin')],
             same=[(P('audio_pc') + '/' + jp_idx, jp_idx[5:])],
             note='without a PS2 disc: on the stock English bank, JP ids 0-4015 only (no ffmpeg, no PS2 data)'))
    # Without the Japanese PC release: every Japanese clip from the Japanese PS2 disc (voices.md, "Japanese voices
    # from the PS2 disc alone"). With both, the PC release's clips win (voice_jp / voice_jp.ps2jp / voice_jp.pc).
    jp_ps2_only = ['jpbank', '--jp-ps2-only', '--jp-ps2', '{work}/extracted/ps2_jp', '--ffmpeg', '{ffmpeg}']
    add(Step('voice_jp.ps2only', 'voice_jp_ps2only', [('audio/voice_port.py', jp_ps2_only + ['--out', '{work}/' + P('audio_jpps2only')])],
             deps=['voice', 'base.ps2_jp'], needs=['jp_ps2', 'ffmpeg'],
             outs=[P('audio_jpps2only', 'mods', 'sound', 'voice_jp', 'voice.bin')],
             same=[(P('audio_jpps2only') + '/' + jp_idx, jp_idx[5:])],
             note='no Japanese PC release: on the built English bank, ids 0-4015 and the PS2-only lines all converted '
             'from the Japanese PS2 disc (22 kHz source; English for 8 ids that are another take, and per clip where '
             'one is unusable); the ids and count of voice_jp'))
    add(Step('voice_jp.ps2only_pc', 'voice_jp_ps2only_pc',
             [('audio/voice_port.py', jp_ps2_only + ['--pc-only', '--out', '{work}/' + P('audio_jpps2only_pc')])],
             deps=['base.pc_voice', 'base.ps2_jp'], needs=['pc', 'jp_ps2', 'ffmpeg'],
             outs=[P('audio_jpps2only_pc', 'mods', 'sound', 'voice_jp', 'voice.bin')],
             same=[(P('audio_jpps2only_pc') + '/' + jp_idx, jp_idx[5:])],
             note='no Japanese PC release and no PS2 voices: on the stock English bank, ids 0-4015 converted from the '
             'Japanese PS2 disc (the ids and count of voice_jp.pc; no US PS2 disc needed)'))
    # Japanese battle shouts and grunts (voices.md, "Battle shouts and grunts"): the stock sound-effect bank with the
    # voice clips replaced; the same for every voice_jp variant, only the sources differ
    for sid, comp, srcs, needs, deps, note in (
            ('se_jp', 'se_jp', ['jp_pc', 'jp_ps2'], ['jp', 'jp_ps2'], ['base.jp_se', 'base.ps2_jp_se'],
             'both Japanese sources: per clip the PC release, then the PS2 disc (with ffmpeg), then English'),
            ('se_jp.pc', 'se_jp_pc', ['jp_pc'], ['jp'], ['base.jp_se'],
             'the Japanese PC release alone: its clips as they are (no ffmpeg)'),
            ('se_jp.ps2', 'se_jp_ps2', ['jp_ps2'], ['jp_ps2', 'ffmpeg'], ['base.ps2_jp_se'],
             'the Japanese PS2 disc alone: 680 of the 755 clips of the officers and soldiers (18 / 11 kHz source, '
             'soxr to 48 kHz), the rest English')):
        root = P('audio_' + comp)
        args = ['build', '--pc-se', '{work}/extracted/pc/sound/se', '--out', '{work}/' + root]
        args += ['--jp-pc', '{work}/extracted/jp_pc/se'] if 'jp_pc' in srcs else []
        args += ['--jp-ps2', '{work}/extracted/ps2_jp', '--ffmpeg', '{ffmpeg}'] if 'jp_ps2' in srcs else []
        add(Step(sid, comp, [('audio/se_port.py', args)], deps=['base.pc_se'] + deps, needs=['pc'] + needs,
                 install=[(root + '/mods/sound/se_jp/' + n + '?', 'sound/se_jp/' + n) for n in ('seidx.bin', 'se.bin')],
                 same=[(root + '/mods/sound/se_jp/se.bin', 'sound/se_jp/se.bin')],
                 outs=[root + '/mods/sound/se_jp/se.bin'], note=note))
    add(Step('bgm', 'bgm', [('bgm/ps2bgm.py', ['wav', '40', '41', '42']), ('bgm/g1l.py', ['build', '--ffmpeg', '{ffmpeg}'])],
             deps=['base.ps2_disc'], needs=['pc', 'ffmpeg'], outs=[P('bgm', 'BGMLink.g1l')],
             note='reads the stock bgm/BGMLink.g1l from the game folder'))
    add(Step('bgm.orochi3', 'bgm_orochi3', [('bgm/wo3u_bgm.py', ['build', '{wo3u}', '--ffmpeg', '{ffmpeg}', '--out', '{work}/' + P('bgm', 'orochi3.g1l')])],
             needs=['pc', 'wo3u', 'ffmpeg'], outs=[P('bgm', 'orochi3.g1l')], install=[(P('bgm', 'orochi3.g1l'), 'bgm/orochi3.g1l')],
             note='music of Warriors Orochi 3 Ultimate for the music menu; reads the stock bgm/BGMLink.g1l to leave out what both games have'))
    # --- movies ---------------------------------------------------------------------------------------------------
    add(Step('movies.x360', 'movies_x360', [('x360/extract_movies.py', ['{x360}', '{pc}', '--out', '{out}/movie'])],
             needs=['x360', 'pc'], note='movies 000-191, straight copy (writes --out\\movie directly)'))
    MM = '{work}/extracted/port/movie_mods'
    add(Step('movies.ps2', 'movies_ps2',
             [('ps2/movies.py', ['list', '{ps2}', '{work}/extracted/ps2_disc'], '{work}/extracted/lists/ps2_movies.txt'),
              ('ps2/movies.py', ['extract', '{ps2}', '{work}/extracted/ps2_disc', '{work}/extracted/ps2_movies', '93-115,216-255']),
              ('ps2/movie_ids.py', ['maps', '{work}/extracted/ps2_disc/SLUS_217.74', MM]),
              ('ps2/convert_movies.py', ['{ffmpeg}', '{work}/extracted/ps2_movies', MM + '/mods/movie', MM + '/tmp',
                                         MM + '/convert_map.txt', MM + '/convert_map_battle.txt'])],
             deps=['base.ps2_disc'], needs=['ps2', 'ffmpeg'], outs=['extracted/port/movie_mods/mods/movie/movie193.wmv'],
             note='63 movies (193-252 for the Musou rows, 253-255 for Tong Gate), idle priority, resumable; reads the dual-layer '
             'ISO, or LINKMOV0/1.BIN of a disc folder. The maps come from the ELF (identical to the hand-made ones); convert_movies.py is the '
             'Python port of convert_movies.sh (same ffmpeg arguments; one movie compared byte-identical). '
             '254 here is the 720p Lanczos encode; the installed one is a Real-ESRGAN upscale (upscale_movie.sh, '
             'GPU, not scripted): an existing gpu-class 254 in --out is kept'))
    # --- textures ---------------------------------------------------------------------------------------------------
    tex = [('upscale/upscale.py', ['inventory']), ('upscale/upscale.py', ['verify']), ('upscale/upscale.py', ['effects']),
           ('upscale/upscale.py', ['gpu-script'])]
    for c in TEX_CATS:
        tex += [('upscale/upscale.py', ['export', '--cat', c]), ('@func', 'run_gpu:' + c),
                ('upscale/upscale.py', ['import', '--cat', c])]
    tex += [('upscale/upscale.py', ['aura']), ('upscale/upscale.py', ['check'])]
    add(Step('textures', 'textures', tex, deps=['maps.layout', 'maps.minimap', 'maps.brief_art', 'maps.briefing', 'ui.names', 'ui.station', 'ui.art', 'moveset'], needs=['gpu'], status='gpu',
             install=[('extracted/upscale/out/textures/', 'textures/'), ('extracted/upscale/out/renbu_aura/', 'renbu_aura/')],
             note='inventory reads the installed port banks from --out, so maps/ui/moveset must be installed first; '
             'or take textures\\ from the download pack. Then rerun ui.officer for textures/9871ba54'))
    # --- guest characters (manager/mgr_mods.py): each step writes a mods tree of its own -------------------------------
    pc, emp = '{work}/extracted/pc', '{empires}'
    six = P('guests', 'six_effects', 'mods')
    add(Step('six.effects', 'mod_effects', [('ps3/effects_ps3.py', [emp, pc, '{mod_base}', '{work}/' + six])],
             needs=['pc', 'empires', 'mod_base'], deps=['base.pc_mods'], install=[(six + '/', '')],
             note='bullet table and effect bank'))
    for sid, script, args, need in (
            ('kit', 'ps3/menghuo_kit.py', [emp, pc, '{mod_base}'], ['empires']),
            ('art', 'ps3/menghuo_art.py', ['--textures', '{mod_textures}', emp, pc, '{mod_base}'], ['empires']),
            ('names', 'ui/officer_names.py', ['guest', '{mod_base}/ui/name_e.lzp', '{mod_textures}'], []),
            ('skills', 'ps3/menghuo_skills.py', [pc], []),
            ('voice', 'ps3/menghuo_voice.py', [emp, pc, '{ffmpeg}'], ['empires', 'ffmpeg'])):
        o = P('guests', 'menghuo', sid)
        gold = [('ui/mythic_cards.py', ['--textures', '{mod_textures}', '--only', '41', '--wall', '{work}/extracted/mythic_wall.json', pc, '{work}/' + o, '{work}/' + o])] if sid == 'art' else []
        add(Step('menghuo.' + sid, 'mod_menghuo', [(script, args + ['{work}/' + o])] + gold, needs=['pc', 'mod_base'] + need,
                 deps=['base.pc_mods'], install=[(o + '/', '')]))
    o = P('guests', 'menghuo', 'looks')
    add(Step('menghuo.looks', 'mod_menghuo',
             [('outfits/make_looks.py', ['guest', 'menghuo', '{work}/' + P('guests', 'menghuo', 'kit') + '/guests/menghuo/body.g1m',
                                         '{work}/' + o, ('--wo3u', '{wo3u}')])],
             needs=['pc', 'mod_base', 'empires'], deps=['menghuo.kit'], install=[(o + '/', '')],
             note='his outfits from Warriors Orochi 3 Ultimate; without that game this step writes nothing'))
    # The added officers and the moveset sets of tools/newchars/officers.json: officer.py knows what each part does without a game
    games = [('--dw8', '{dw8}'), ('--wo3u', '{wo3u}'), ('--woz', '{woz}'), ('--wo2', '{wo2}')]
    table = added_officers()
    for row in table['officers'] + table['sets']:
        key = row['id']
        for part in ['set'] if 'set' in row else ['kit', 'art', 'voice'] + (['effects'] if row.get('effects') else []):
            o = P('guests', key, part)
            add(Step('%s.%s' % (key, part), 'mod_' + key,
                     [('newchars/officer.py', [key, part, pc, '{mod_base}', '{mod_textures}', '{work}/' + o,
                                               '--kit', '{work}/' + P('guests', key, 'kit')] + games +
                       ([('--ffmpeg', '{ffmpeg}')] if part == 'voice' else []))],
                     needs=['pc', 'mod_base'] + row['needs'] + (['ffmpeg'] if part == 'voice' else []),
                     deps=['base.pc_mods', 'base.pc_bodies'] + {'art': [key + '.kit'], 'voice': ['base.pc_voice']}.get(part, []), install=[(o + '/', '')]))
    demonic = P('guests', 'demonic_horse')
    add(Step('horses.demonic', 'mod_demonic', [('wo3u/demonic_horse.py', ['make', '{wo3u}', pc, '{work}/' + demonic])],
             needs=['pc', 'wo3u'], deps=['base.pc_horse'], install=[(demonic + '/', '')],
             note='the models of the Demonic Red Hare and Matsukaze: horses/demonic, horses/matsukaze. horses.cards draws their cards from them'))
    # The ground of the PS2 maps on the terrain of the PS2 content (mod-base), so whatever stands on it stays in place
    ground = 'ps2/stage/ground'
    fine = P('guests', 'ground_empires')
    add(Step('ground.empires', 'mod_ground_empires', [('ps3/stage_ground.py', ['build', emp, '{mod_base}/' + ground, '{work}/' + fine + '/' + ground])],
             needs=['empires', 'mod_base'], install=[(fine + '/', '')],
             note='ground of maps 24-27 from Dynasty Warriors 6: Empires (docs/re/sm5mod_ps3maps.md 10)'))
    fine = P('guests', 'ground_jieting')
    add(Step('ground.jieting', 'mod_ground_jieting', [('wo3u/stage_ground.py', ['build', '{wo3u}', '28', '{mod_base}/' + ground + '/stage28.sdf', 'ps2:27',
                                                                              '{work}/' + fine + '/' + ground])],
             needs=['wo3u', 'ps2', 'mod_base'], deps=['base.ps2_jieting'], install=[(fine + '/', '')],
             note='ground of map 28 from Warriors Orochi 3 Ultimate, colours after the PS2 map picture (docs/re/sm5mod_ps3maps.md 11)'))
    looks = P('guests', 'mythic_looks')
    add(Step('mythic.looks', 'mod_mythic', [('weapon/mythic_looks.py', [pc, '{mod_base}', '{work}/' + looks])],
             needs=['pc', 'mod_base'], deps=['base.pc_mods', 'base.pc_weapons'], install=[(looks + '/', '')],
             note='models and textures of the mythic weapons of the 41 officers: mythic/<officer>/weapon_d'))
    cards = P('guests', 'horse_cards')
    add(Step('horses.cards', 'mod_horses', [('ui/horse_cards.py', ['--textures', '{mod_textures}', pc, '{mod_base}', '{work}/' + cards]),
                                            ('ui/mythic_cards.py', ['--textures', '{mod_textures}', '--bank', '{work}/' + cards + '/ui/station_e.lzp', '--wall', '{work}/extracted/mythic_wall.json',
                                                                    pc, '{mod_base}', '{work}/' + cards])],
             needs=['pc', 'mod_base'], deps=['base.pc_mods'], install=[(cards + '/', '')],
             note='golden, red and violet walls behind the king horses, the marker "Mythic" and golden walls behind the weapons of the 41 officers: '
             'textures 45 to 48 of ui/station_e.lzp; those of added officers and sets are drawn with them'))
    # --- outfits from other games: mods/outfits/<officer>/<3-8> (docs/re/import_dw8_outfits.md, import_multiraid2.md) --
    for look, games in LOOKS.items():
        o = P('outfits', look)
        add(Step('look.' + look, 'look_' + look,
                 [('outfits/make_looks.py', [look, '{work}/extracted/pc', '{work}/' + o] + [('--' + g, '{%s}' % g) for g in games])],
                 needs=['pc', '|'.join(games)], deps=['base.pc_bodies'] + (['base.pc_diaochan'] if look == 'evolved' else []),
                 install=[(o + '/', '')]))
    # --- install mapping ------------------------------------------------------------------------------------------
    ins = {s.id: s for s in S}
    fams = new_map_families()
    for k in NEW_K:
        for pat, _req in fams:
            rel = pat % (k + 1)
            dst = 'ps2/' + rel
            st = ('maps.briefing' if '/briefing/' in rel else 'maps.minimap' if 'minimap' in rel else
                  'maps.cells' if '/cell/' in rel else 'maps.water' if 'FloodRise' in rel else
                  'maps.logic' if rel.startswith(('area/', 'algo/', 'stage/action/', 'action/', 'stage/ground/')) else
                  'maps.layout')
            ins[st].install.append((P('stage_maps', 'ps2_%02d' % k, os.path.basename(rel)) + ('' if _req else '?'), dst))
    # per-map gimmick records (the DLL loads mods\ps2\common\gimmickpac-NN.bin): 26 (Tong Gate's low river), 27 and
    # 28 (the set pieces, stage_setpieces.py); 27 and 28 were installed by hand (2026-12-20/21) and were missing here
    # until 2026-12-21. 24 and 25 are not installed (their Act files are empty; install_new_maps.py)
    for k in (25, 26, 27):
        ins['maps.logic'].install.append((P('stage_maps', 'ps2_%02d' % k, 'gimmickpac-%02d.bin' % (k + 1)),
                                          'ps2/common/gimmickpac-%02d.bin' % (k + 1)))
    ins['maps.sndstg'].install.append(('extracted/port/sndstg/sndstg22.bin', 'sound/sndstg/sndstg22.bin'))
    for n in NEW_SCN:
        ins['scn.new_maps'].install.append((P('scenario', 'ps2_%02d_as_pc%02d.bin' % (n, n + 1)), 'ps2/scenario/%02dsn_e.bin' % (n + 1)))
    for n, s in SEVEN.items():
        ins['scn.seven'].install.append((P('scenario', 'ps2_%02d_as_pc%02d.bin' % (n, s)), 'ps2/scenario/%02dsn_e.bin' % (n + 1)))
    ins['scn.merge03'].install.append((P('scenario', 'merge_03.bin'), 'scenario/03sn_e.bin'))
    ins['scn.unittype'].install.append((P('officers_fix', 'unittype.bin'), 'common/unittype.bin'))
    for n in ('stsel_e.mes', 'snsel_e.mes', 'narration_e.mes', 'loading_e.mes'):
        ins['text.story'].install.append((P('text_mods', 'mods', 'ui', n), 'ui/' + n))
    ins['ui.viewdata'].install.append((P('common', 'viewdata.bin'), 'common/viewdata.bin'))
    ins['ui.names'].install += [(P('ui', 'snsel_e.lzp'), 'ui/snsel_e.lzp'),
                                (P('ui', 'narration', 'narration_e.lzp'), 'ui/narration/narration_e.lzp')]
    ins['ui.sides'].install += [(P('ui', 'battle_sides', 'btl%02d_e.lzp' % n), 'ui/battle/btl%02d_e.lzp' % n) for n in SIDE_BANNERS]
    ins['ui.station'].install.append((P('ui', 'mods', 'ui', 'station_e.lzp'), 'ui/station_e.lzp'))
    ins['ui.officer'].install += [(P('ui', 'name_e.lzp'), 'ui/name_e.lzp'),
                                  (P('textures', '9871ba54_dxt5_1024x512.dds') + '?', 'textures/9871ba54_dxt5_1024x512.dds')]
    for base_dir, st in (('extracted/port', 'ui.art'), ('extracted/upscale/ps2art/out', 'ui.art_hires')):
        ui_dir = base_dir + '/ui/mods/ui'
        ins[st].install += [(ui_dir + '/camp_e.lzp', 'ui/camp_e.lzp'), (ui_dir + '/stsel_e.lzp', 'ui/stsel_e.lzp')]
        ins[st].install += [(ui_dir + '/chara/chara%02d.lzp' % n, 'ui/chara/chara%02d.lzp' % n) for n, _, _ in MOVESET]
        ins[st].install += [(ui_dir + '/narration/chara%02d.lzp' % n, 'ui/narration/chara%02d.lzp' % n) for n, _, _ in MOVESET]
        btl = (base_dir + '/ui/battle') if st == 'ui.art' else (base_dir + '/port/ui/battle')
        ins[st].install += [(btl + '/btl%02d_e.lzp' % n, 'ps2/ui/battle/btl%02d_e.lzp' % n) for n in range(25, 30)]
    kit = P('kits', 'ALL', 'mods') + '/'
    ins['moveset'].install += [(kit + 'action/', 'action/'), (kit + 'camera/wlview.bin', 'camera/wlview.bin'),
                               (kit + 'effect/efffix.bin', 'effect/efffix.bin')]
    ins['voice'].install += [(P('audio', 'mods', 'sound', 'voice') + '/', 'sound/voice/')]
    ins['voice.again'].install += [(P('audio', 'mods', 'common', 'message_e.bin'), 'common/message_e.bin')] + \
                                  [(P('audio', 'mods', 'sound', 'se', n), 'sound/se/' + n) for n in ('seidx.bin', 'se.bin')]
    ins['voice_jp'].install += [(P('audio', 'mods', 'sound', 'voice_jp') + '/', 'sound/voice_jp/')]
    ins['voice_jp.pc'].install += [(P('audio_pc', 'mods', 'sound', 'voice_jp') + '/', 'sound/voice_jp/')]
    ins['voice_jp.ps2jp'].install += [(P('audio_jpps2', 'mods', 'sound', 'voice_jp') + '/', 'sound/voice_jp/')]
    ins['voice_jp.ps2only'].install += [(P('audio_jpps2only', 'mods', 'sound', 'voice_jp') + '/', 'sound/voice_jp/')]
    ins['voice_jp.ps2only_pc'].install += [(P('audio_jpps2only_pc', 'mods', 'sound', 'voice_jp') + '/', 'sound/voice_jp/')]
    ins['bgm'].install.append((P('bgm', 'BGMLink.g1l'), 'bgm/BGMLink.g1l'))
    ins['movies.ps2'].install.append((P('movie_mods', 'mods', 'movie') + '/', 'movie/'))
    return S


def added_officers():
    with open(os.path.join(TOOLS, 'newchars', 'officers.json'), encoding='utf-8') as f:
        return json.load(f)


def new_map_families():
    """install_new_maps.FAMILIES (the DLL's kFam naming), imported so the two never drift."""
    sys.path.insert(0, os.path.join(TOOLS, 'stage'))
    try:
        import install_new_maps
        return install_new_maps.FAMILIES
    finally:
        sys.path.pop(0)


def installed_by():
    """{mods path or tree prefix: step id} from the install tables (tree prefixes end in '/')."""
    m = {}
    for s in steps():
        for _src, dst in s.install:
            m.setdefault(dst, s.id)
    return m


def step_of(rel, table=None):
    table = table or installed_by()
    if rel.startswith('movie/movie') and rel[11:14].isdigit():
        return 'movies.x360' if int(rel[11:14]) < 192 else 'movies.ps2'
    if rel.startswith('outfits/') and rel.split('/')[2] in '345678':
        return 'look.' + list(LOOKS)[int(rel.split('/')[2]) - 3]
    if rel == DIAO_CHAN:
        return 'look.evolved'
    if rel in table:
        return table[rel]
    best = max((d for d in table if d.endswith('/') and rel.startswith(d)), key=len, default=None)
    return table[best] if best else '?'


# ----------------------------------------------------------------------------------------------- helpers
def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def read_manifest(path=MANIFEST):
    rows = {}
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding='utf-8'):
        if line.startswith('#') or not line.strip():
            continue
        rel, size, digest, cls, step = line.rstrip('\n').split('\t')[:5]
        rows[rel] = {'size': int(size), 'sha256': digest, 'class': cls, 'step': step}
    return rows


def installed_fonts():
    try:
        import winreg
    except ImportError:
        return set()
    names = set()
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            k = winreg.OpenKey(hive, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')
        except OSError:
            continue
        i = 0
        while True:
            try:
                names.add(winreg.EnumValue(k, i)[0].lower())
            except OSError:
                break
            i += 1
    return names


def missing_fonts():
    have = {n.replace(' ', '') for n in installed_fonts()}     # value names vary: "VarelaRound-Regular (TrueType)"
    return [f for f in FONTS if not any(n.startswith(f.lower().replace(' ', '')) for n in have)
            and not (f in SHIPPED_FONTS and os.path.isfile(os.path.join(FONT_DIR, SHIPPED_FONTS[f])))]


INSTALL_DIR = 'dw6overhaul_install'      # the manager's folder in the game (mgr_install.STATE_DIR): record, work, staging


def find_ffmpeg(arg):
    """--ffmpeg, else the release's bin\\ffmpeg.exe (bundled), else, in a checkout, PATH, external\\ffmpeg\\bin, msys64."""
    for c in (arg, os.path.join(REPO, 'bin', 'ffmpeg.exe'), shutil.which('ffmpeg'),
              os.path.join(REPO, 'external', 'ffmpeg', 'bin', 'ffmpeg.exe'),
              'C:/msys64/clang64/bin/ffmpeg.exe', 'C:/msys64/mingw64/bin/ffmpeg.exe'):
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def find_bash():
    for c in ('C:/Program Files/Git/bin/bash.exe', 'C:/msys64/usr/bin/bash.exe'):
        if os.path.isfile(c):
            return c
    return None


def junction(target, link):
    """Directory junction link -> target (no admin rights needed)."""
    if os.path.exists(link):
        return
    os.makedirs(os.path.dirname(link), exist_ok=True)
    import _winapi
    _winapi.CreateJunction(os.path.abspath(target), os.path.abspath(link))


# ----------------------------------------------------------------------------------------------- runner
class Ctx:
    def __init__(self, a):
        self.a = a
        self.work = os.path.abspath(a.work) if a.work else '<--work>'     # --plan / --verify without --pc
        self.out = os.path.abspath(a.out) if a.out else None
        self.pc = os.path.abspath(a.pc) if a.pc else None
        self.ps2 = os.path.abspath(a.ps2_iso) if a.ps2_iso else None
        self.x360 = os.path.abspath(a.x360_iso) if a.x360_iso else None
        self.jp = os.path.abspath(a.jp_voices) if a.jp_voices else None
        self.jp_ps2 = os.path.abspath(a.jp_ps2) if a.jp_ps2 else None
        self.empires = os.path.abspath(a.empires_iso) if a.empires_iso else None
        for g in GAMES:
            setattr(self, g, os.path.abspath(getattr(a, g)) if getattr(a, g) else None)
        self.mod_base = os.path.abspath(a.mod_base) if a.mod_base else None
        self.mod_textures = os.path.abspath(a.mod_textures) if a.mod_textures else None
        self.ffmpeg = find_ffmpeg(a.ffmpeg)
        self.ran = set()
        self.log = None

    def fmt(self, s):
        return s.format(work=self.work, pc=self.pc or '<--pc>', ps2=self.ps2 or '<--ps2-iso>', x360=self.x360 or '<--x360-iso>',
                        jp=self.jp or '<--jp-voices>', jp_ps2=self.jp_ps2 or '<--jp-ps2>',
                        **{g: getattr(self, g) or '<--%s>' % g for g in GAMES},
                        empires=self.empires or '<--empires-iso>', mod_base=self.mod_base or '<--mod-base>',
                        mod_textures=self.mod_textures or '<--mod-textures>', ffmpeg=self.ffmpeg or '<ffmpeg>', out=self.out or '<--out>',
                        py=sys.executable)

    def env(self, jobs=None):
        e = dict(os.environ)
        if jobs:
            e['DW6_JOBS'] = str(jobs)
        e.update({'DW6_ROOT': self.work, 'DW6_GLYPH_INC': os.path.join(self.work, 'src', 'game', 'ps2maps_glyphs.inc'),
                  'PYTHONHASHSEED': '0', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'})
        if self.pc:
            e['DW6_GAME'] = self.pc
        if self.out:
            e['DW6_MODS'] = self.out
        return e

    def argv(self, cmd):
        script, args = cmd[0], cmd[1]
        path = os.path.join(TOOLS, *script.split('/'))
        own = script.split('/')[0] in ('stage', 'scenario')
        flat = []
        for x in args:
            if isinstance(x, str):
                flat.append(x)
            elif all(getattr(self, name, None) for y in x for name in re.findall(r'{(\w+)}', y)):
                flat += x
        argv = [sys.executable, '-B', '-X', 'utf8'] + ([] if own else ['-I']) + [path] + [self.fmt(x) for x in flat]
        return argv, (os.path.dirname(path) if own else self.work)

    def have(self, need):
        if '|' in need:
            return any(self.have(n) for n in need.split('|'))
        return {**{g: bool(getattr(self, g)) for g in GAMES}, 'pc': bool(self.pc), 'ps2': bool(self.ps2), 'x360': bool(self.x360), 'jp': bool(self.jp),
                'jp_ps2': bool(self.jp_ps2), 'empires': bool(self.empires), 'mod_base': bool(self.mod_base),
                'ffmpeg': bool(self.ffmpeg), 'bash': bool(find_bash()), 'gpu': self.a.allow_gpu,
                'fonts': not missing_fonts()}[need]


def describe(ctx, s):
    lines = []
    for c in s.cmds:
        if c[0] == '@func':
            lines.append('    [built-in] ' + c[1])
            continue
        argv, cwd = ctx.argv(c)
        q = ' '.join('"%s"' % x if ' ' in x else x for x in argv[1:])
        lines.append('    (cwd %s) python %s%s' % (os.path.relpath(cwd, REPO) if cwd.startswith(REPO) else cwd, q,
                                                   (' > ' + ctx.fmt(c[2])) if len(c) > 2 else ''))
    return lines


def plan(ctx, sel):
    man = read_manifest()
    print('build_all plan: work=%s out=%s ffmpeg=%s fonts missing=%s' % (ctx.work, ctx.out, ctx.ffmpeg, missing_fonts() or 'none'))
    print('manifest: %s (%d files)\n' % (MANIFEST if man else 'MISSING', len(man)))
    for s in sel:
        print('[%s] %-20s %-8s needs=%s deps=%s' % (s.status, s.id, s.comp, ','.join(s.needs) or '-', ','.join(s.deps) or '-'))
        for line in describe(ctx, s):
            print(line)
        if s.install:
            dst = [d for _, d in s.install]
            print('    installs %d: %s%s' % (len(dst), ', '.join(dst[:4]), ' ...' if len(dst) > 4 else ''))
        if s.note:
            print('    note: ' + s.note)
    return 0


def select(sel_comps, only):
    S = steps()
    if only:
        want = set(only)
        bad = want - {s.id for s in S}
        if bad:
            raise SystemExit('unknown step(s): %s' % ', '.join(sorted(bad)))
        return [s for s in S if s.id in want]
    comps = set(sel_comps)
    by = {s.id: s for s in S}
    need = {s.id for s in S if s.comp in comps}
    stack = list(need)
    while stack:   # dependency closure
        for d in by[stack.pop()].deps:
            if d in by and d not in need:
                need.add(d)
                stack.append(d)
    return [s for s in S if s.id in need and not (s.id == 'ui.art' and 'ui.art_hires' in need)]


def install_files(ctx, s):
    """Copy step outputs from WORK into --out. Returns [(dst rel, src abs)]."""
    done = []
    for src, dst in s.install:
        optional = src.endswith('?')
        src = src.rstrip('?')
        sp = os.path.join(ctx.work, *src.split('/'))
        if src.endswith('/'):
            if not os.path.isdir(sp):
                raise RuntimeError('%s: output folder missing: %s' % (s.id, sp))
            for dp, _dn, fn in os.walk(sp):
                for f in fn:
                    p = os.path.join(dp, f)
                    done.append((dst + os.path.relpath(p, sp).replace('\\', '/'), p))
        elif os.path.exists(sp):
            done.append((dst, sp))
        elif not optional:
            raise RuntimeError('%s: output missing: %s' % (s.id, sp))
    kept = 0
    for dst, sp in done:
        dp = os.path.join(ctx.out, *dst.split('/'))
        # never replace an existing gpu-class file (e.g. the hi-res UI banks of an earlier GPU run or the texture
        # pack) with this run's output unless the step is forced: a CPU rebuild would silently downgrade it
        if file_class(dst) == 'gpu' and os.path.exists(dp) and s.id not in ctx.a.force:
            kept += 1
            continue
        os.makedirs(os.path.dirname(dp), exist_ok=True)
        shutil.copyfile(sp, dp)
    if kept:
        print('       kept %d existing gpu-class files (use --force %s to replace them)' % (kept, s.id))
    return done


def up_to_date(ctx, s, man):
    """True when the step need not run: installed outputs match the manifest, or the stamp is there."""
    if ctx.a.force and s.id in ctx.a.force:
        return False
    if any(d in ctx.ran for d in (*s.deps, *BETTER.get(s.id, ()))):
        return False
    for src, dst in s.same:
        a = os.path.join(ctx.work, *src.split('/'))
        b = os.path.join(ctx.out, *dst.split('/')) if ctx.out else None
        if not (b and os.path.isfile(a) and os.path.isfile(b) and os.path.getsize(a) == os.path.getsize(b)
                and sha256(a) == sha256(b)):
            return False
    stamp = os.path.join(ctx.work, '.build_all', s.id + '.ok')
    if s.install and ctx.out:
        rows = [(r, m) for r, m in man.items() if m['step'] == s.id]
        if rows:
            loose = False
            for r, m in rows:
                p = os.path.join(ctx.out, *r.split('/'))
                if not os.path.exists(p):
                    return False
                if m['class'] in ('hash', 'hash-fonts'):
                    if os.path.getsize(p) != m['size'] or sha256(p) != m['sha256']:
                        return False
                else:
                    loose = True     # encoder/gpu bytes need not match: presence plus this machine's stamp
            return not loose or os.path.exists(stamp)
    return os.path.exists(stamp) and all(os.path.exists(os.path.join(ctx.work, *o.split('/'))) for o in s.outs)


def brief_gpu(ctx):
    """The grounds of the pause maps through Real-ESRGAN. When that fails they are only enlarged: no reason to stop a build of hours."""
    art = os.path.join(ctx.work, 'extracted', 'upscale', 'ps2art', 'brief')
    up, names = os.path.join(art, 'up'), ['g%02d.png' % k for k in NEW_K]
    exe = os.environ.get('DW6_ESRGAN') or os.path.join(REPO, 'external', 'realesrgan', 'realesrgan-ncnn-vulkan.exe')
    shutil.rmtree(up, ignore_errors=True)
    os.makedirs(up)
    try:
        r = subprocess.run([exe, '-i', os.path.join(art, 'in'), '-o', up, '-n', 'realesrgan-x4plus', '-s', '4', '-f', 'png'],
                           capture_output=True, text=True, errors='replace')
        lost = [n for n in names if not os.path.isfile(os.path.join(up, n))]
        why = 'it ended with %d' % r.returncode if r.returncode else 'it lost the graphics card' if 'failed' in r.stderr else \
            'no %s' % lost[0] if lost else ''
    except OSError as ex:
        why = str(ex)
    if why:
        shutil.rmtree(up, ignore_errors=True)       # a lost device leaves black pictures
        print('NOTE: Real-ESRGAN did not make the grounds of the pause maps (%s): they are enlarged without it' % why)


def builtin(ctx, name):
    if name == 'write_sndstg22':
        p = os.path.join(ctx.work, 'extracted', 'port', 'sndstg', 'sndstg22.bin')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(SNDSTG22)
    elif name == 'copy_jp':
        sys.path.insert(0, os.path.join(TOOLS, 'audio'))
        try:
            import jp_extract
        finally:
            sys.path.remove(os.path.join(TOOLS, 'audio'))
        try:
            r = jp_extract.extract(ctx.jp, os.path.join(ctx.work, 'extracted', 'jp_pc', 'voice'))
        except ValueError as ex:
            raise RuntimeError(str(ex))
        print('       %s%s' % (r['message'], ''.join('; ' + w for w in r['warnings'])))
    elif name == 'check_glyph_inc':
        a = os.path.join(ctx.work, 'src', 'game', 'ps2maps_glyphs.inc')
        b = os.path.join(REPO, 'src', 'game', 'ps2maps_glyphs.inc')
        if open(a, 'rb').read() != open(b, 'rb').read():
            raise RuntimeError('minimap glyph table differs from the one the DLL is built with (%s)' % b)
    elif name.startswith('run_gpu:'):
        cat = name.split(':', 1)[1]
        ps1 = os.path.join(ctx.work, 'extracted', 'upscale', 'run_gpu.ps1')
        r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps1, '-Only', cat], cwd=ctx.work)
        if r.returncode:
            raise RuntimeError('run_gpu.ps1 -Only %s failed (%d)' % (cat, r.returncode))
    elif name == 'brief_gpu':
        brief_gpu(ctx)
    elif name.startswith('manual_'):
        raise RuntimeError('manual step: see the note in --plan')
    else:
        raise RuntimeError('unknown built-in ' + name)


STEP_JOBS = 3            # steps run side by side (DW6_STEP_JOBS); 1 runs them one at a time in declaration order
# Scheduling-only order: step -> steps it waits for (in any outcome) although they are not its deps, because the
# file-access trace of a cold run (2026-12-22, installer_pipeline.md 1) found the two touching the same files.
# Not deps: these pull nothing into the selection, block nothing and force no rerun. GPU steps (not traced) wait
# for every step declared before them.
BETTER = {'maps.briefing': ('maps.brief_art',)}     # it takes the output of these steps when they ran, and does without them
AFTER = {
    'base.pc_voice': ('base.pc',),      # both write extracted/pc/sound/voice/voice.bin + voiceidx.bin (same bytes)
    'base.pc_se': ('base.pc', 'base.pc_voice'),     # the same for sound/se/; one writer in extracted/pc at a time
    'base.pc_mods': ('base.pc', 'base.pc_voice', 'base.pc_se'),
    'base.pc_bodies': ('base.pc', 'base.pc_voice', 'base.pc_se', 'base.pc_mods'),
    'base.pc_horse': ('base.pc', 'base.pc_voice', 'base.pc_se', 'base.pc_mods', 'base.pc_bodies'),
    'base.ps2_jieting': ('base.ps2',),
    'base.pc_diaochan': ('base.pc', 'base.pc_voice', 'base.pc_se', 'base.pc_mods', 'base.pc_bodies', 'base.pc_horse'),
    'base.jp_se': ('base.jp',), 'base.ps2_jp_se': ('base.ps2_jp',),     # and in jp_pc, ps2_jp
    'se_jp.pc': ('se_jp',), 'se_jp.ps2': ('se_jp', 'se_jp.pc'),       # all install sound/se_jp/
    'voice_jp.pc': ('voice_jp',),       # both install sound/voice_jp/ (the manager selects one; the CLI can take both)
    'voice_jp.ps2jp': ('voice_jp', 'voice_jp.pc'),     # the third variant of sound/voice_jp/
    'voice_jp.ps2only': ('voice_jp', 'voice_jp.pc', 'voice_jp.ps2jp'),                         # the fourth
    'voice_jp.ps2only_pc': ('voice_jp', 'voice_jp.pc', 'voice_jp.ps2jp', 'voice_jp.ps2only'),  # the fifth
    # ps2_units looks probes stage_maps/ps2_25/S26-Act.bin and gimmickpac-26.bin (maps.logic) and reads them
    # when they exist, so its unittype.bin could differ if it ran first
    'scn.unittype': ('maps.logic',),
}

# rough seconds of the long steps (cold run on an 8-core CPU, 2026-12): with more than one job, the ready step
# with the longest estimated chain still ahead of it starts first, so the terrain chain is never queued behind
# steps that have slack. Other steps count 1 s.
EST = {'base.pc': 18, 'maps.sdf': 780, 'maps.layout': 65, 'maps.cells': 22, 'maps.minimap': 10, 'maps.briefing': 30, 'ui.names': 65,
       'ui.station': 38, 'ui.sides': 21, 'ui.art': 287, 'moveset.bones': 126, 'moveset.anim': 37, 'moveset.weapons': 11,
       'voice': 45, 'voice.again': 5, 'voice_jp.ps2jp': 40,
       'voice_jp.ps2only': 300, 'voice_jp.ps2only_pc': 280, 'bgm': 21, 'bgm.orochi3': 150,
       'se_jp': 10, 'se_jp.pc': 5, 'se_jp.ps2': 15,
       'movies.x360': 30, 'movies.ps2': 180, 'menghuo.kit': 5, 'menghuo.art': 160, 'horses.cards': 200, 'horses.demonic': 3, 'ground.empires': 15, 'ground.jieting': 150,
       **{'look.' + x: 100 for x in LOOKS}}
EST_PART = {'kit': 75, 'art': 140, 'voice': 14, 'effects': 2, 'set': 97}      # of an added officer or a moveset set


def estimate(sid):
    """rough seconds of a step"""
    return EST.get(sid) or EST_PART.get(sid.partition('.')[2], 1)

# steps with their own worker pools (they read DW6_JOBS: sdf_compile / stage_layout, bonemap, convert_movies). When
# several can run side by side, each gets an equal share of DW6_JOBS (default: CPUs - 1), so the pools add up to
# about the machine instead of a multiple of it. Their bytes do not depend on the worker count.
POOLED = ('maps.sdf', 'maps.layout', 'moveset.bones', 'movies.ps2', 'menghuo.art') + tuple('look.' + x for x in LOOKS)


def step_jobs():
    try:
        n = int(os.environ.get('DW6_STEP_JOBS') or STEP_JOBS)
    except ValueError:
        n = STEP_JOBS
    return max(1, n)


class StepOutput:
    """sys.stdout while run() works: what a step's worker thread prints (built-ins, install_files) goes to that
    step's buffer and is printed as one block when the step ends; the scheduler's lines go straight through."""

    def __init__(self, real):
        self.real, self.tl, self.lock = real, threading.local(), threading.Lock()

    def write(self, s):
        buf = getattr(self.tl, 'buf', None)
        if buf is not None:
            buf.append(s)
            return len(s)
        with self.lock:
            return self.real.write(s)

    def flush(self):
        if getattr(self.tl, 'buf', None) is None:
            self.real.flush()

    def block(self, text):
        with self.lock:
            self.real.write(text)
            self.real.flush()

    def __getattr__(self, k):
        return getattr(self.real, k)


def run_step(ctx, s, pool_jobs=None):
    """Run one step's commands and install its outputs, in a worker thread. The converters' output goes to the
    step's own log (WORK/.build_all/logs/<id>.log; run() appends it to build.log when the step ends).
    Returns (ok, message, printed text)."""
    buf = []
    if isinstance(sys.stdout, StepOutput):
        sys.stdout.tl.buf = buf
    t0 = time.time()
    logp = os.path.join(ctx.work, '.build_all', 'logs', s.id + '.log')
    try:
        open(logp, 'w').close()
        with open(logp, 'a', encoding='utf-8') as log:
            for out in s.outs:      # a cold work folder: the folders a step writes into may not exist yet
                os.makedirs(os.path.dirname(os.path.join(ctx.work, *out.split('/'))), exist_ok=True)
            for c in s.cmds:
                if c[0] == '@func':
                    builtin(ctx, c[1])
                    continue
                argv, cwd = ctx.argv(c)
                log.write('\n$ (cwd %s) %s\n' % (cwd, ' '.join(argv)))
                log.flush()
                if len(c) > 2:
                    os.makedirs(os.path.dirname(ctx.fmt(c[2])), exist_ok=True)
                so = open(ctx.fmt(c[2]), 'w', encoding='utf-8') if len(c) > 2 else log
                r = subprocess.run(argv, cwd=cwd, env=ctx.env(pool_jobs), stdout=so, stderr=log)
                if so is not log:
                    so.close()
                if r.returncode:
                    raise RuntimeError('exit %d: %s' % (r.returncode, ' '.join(a for a in argv[1:] if not a.startswith('-'))))
        with open(logp, encoding='utf-8', errors='replace') as log:
            for line in log:
                if line.startswith('NOTE: '):
                    print('       ' + line.rstrip())
        n = len(install_files(ctx, s)) if (s.install and ctx.out) else 0
        open(os.path.join(ctx.work, '.build_all', s.id + '.ok'), 'w').write(time.ctime() + '\n')
        return True, 'done in %.0f s, %d files installed' % (time.time() - t0, n), ''.join(buf)
    except (RuntimeError, OSError) as ex:
        return False, 'FAILED: %s (log: %s)' % (ex, os.path.join(ctx.work, '.build_all', 'build.log')), ''.join(buf)
    except Exception as ex:     # a fault in a built-in: the step fails, the other steps go on
        return False, 'FAILED: %s: %s' % (type(ex).__name__, ex), ''.join(buf)
    finally:
        if isinstance(sys.stdout, StepOutput):
            sys.stdout.tl.buf = None


def progress_of(ctx, s, seen):
    """The last "@@ ..." line of a running step's log, when it is a new one. seen: {step id: (bytes read, last line)}"""
    at, last = seen.get(s.id, (0, ''))
    try:
        with open(os.path.join(ctx.work, '.build_all', 'logs', s.id + '.log'), 'rb') as f:
            f.seek(at)
            new = f.read()
    except OSError:
        return ''
    new = new[:new.rfind(b'\n') + 1]
    lines = [x[3:].strip() for x in new.decode('utf-8', 'replace').splitlines() if x.startswith('@@ ')]
    seen[s.id] = at + len(new), lines[-1] if lines else last
    return lines[-1] if lines and lines[-1] != last else ''


def run(ctx, sel):
    """Run the selected steps: up to step_jobs() at once, each as soon as the steps it depends on (and its AFTER
    steps, and the base extraction) are settled; the ready step with the longest estimated chain ahead (EST) first,
    or with one job the earliest declared, which is the old serial order. Prints "[run]  <id>" when a step starts and, when it ends, one
    block: "[done] <id>  done in N s, M files installed" or "[fail] <id>  FAILED: ...", then what it printed.
    In between, "[part] <id>  n/m what" for the steps that say how far they are.
    Steps with nothing to do print one line as before ([ok] / [skip] / [todo]). Returns the failed step ids."""
    man = read_manifest()
    os.makedirs(os.path.join(ctx.work, '.build_all', 'logs'), exist_ok=True)
    if ctx.a.extracted:
        for d in ('pc', 'ps2', 'ps2_disc', 'jp_pc', 'ps2_jp'):
            src = os.path.join(ctx.a.extracted, d)
            if os.path.isdir(src):
                junction(src, os.path.join(ctx.work, 'extracted', d))
    ctx.log = open(os.path.join(ctx.work, '.build_all', 'build.log'), 'a', encoding='utf-8')
    failed = []
    blocked = set()     # steps not run (missing input, manual, GPU not allowed): what depends on them is skipped
    settled = set()     # every step that has reached its outcome (ran, failed, skipped, up to date)
    order = {s.id: i for i, s in enumerate(sel)}

    base = [x.id for x in sel if x.comp == 'base']

    def waits(s):
        w = [d for d in (*s.deps, *AFTER.get(s.id, ()), *BETTER.get(s.id, ())) if d in order]
        if s.status == 'gpu' and ctx.a.allow_gpu:
            w += [x.id for x in sel[:order[s.id]]]
        if s.comp != 'base':
            w += base       # the extraction steps (~20 s, disk-heavy) first, alone: everything reads them
        return w

    tail = {}               # estimated seconds from a step's start to the end of the longest chain after it
    for x in reversed(sel):
        tail[x.id] = estimate(x.id) + max([tail[y.id] for y in sel if x.id in y.deps and y.id in tail] or [0])

    def classify(s):
        """None when the step must run; else the line to print (the step is settled)."""
        if ctx.a.extracted and s.id in ('base.pc', 'base.pc_voice', 'base.ps2', 'base.ps2_disc', 'base.jp', 'base.ps2_jp',
                                        'base.pc_se', 'base.pc_mods', 'base.pc_bodies', 'base.pc_horse', 'base.pc_diaochan', 'base.ps2_jieting',
                                        'base.jp_se', 'base.ps2_jp_se'):
            return '[skip] %-20s provided by --extracted' % s.id
        if s.id == 'ui.art' and ctx.a.pack_art:
            return '[skip] %-20s the texture pack installed with this build supplies these files (--pack-art)' % s.id
        if s.status == 'manual' or (s.status == 'gpu' and not ctx.a.allow_gpu):
            blocked.add(s.id)
            return '[todo] %-20s %s step, not run (see --plan)' % (s.id, s.status)
        lack = [n for n in s.needs if not ctx.have(n)]
        if lack:
            blocked.add(s.id)
            return '[skip] %-20s missing: %s' % (s.id, ', '.join(lack))
        if any(d in blocked for d in s.deps):
            blocked.add(s.id)
            return '[skip] %-20s needs %s, which did not run' % (s.id, ', '.join(d for d in s.deps if d in blocked))
        if any(d in failed for d in s.deps):
            failed.append(s.id)
            return '[skip] %-20s a dependency failed' % s.id
        if up_to_date(ctx, s, man):
            return '[ok]   %-20s up to date' % s.id
        return None

    jobs = step_jobs()
    pooled = min(jobs, sum(1 for x in sel if x.id in POOLED))
    try:
        total = int(os.environ.get('DW6_JOBS') or 0)
    except ValueError:
        total = 0
    total = total if total > 0 else max(1, (os.cpu_count() or 2) - 1)
    share = max(1, total // pooled) if pooled > 1 else None
    real = sys.stdout
    sys.stdout = StepOutput(real)
    pending, to_run, running, seen = list(sel), set(), {}, {}
    try:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            while pending or running:
                moved = True
                while moved:        # one pass in declaration order, again while a pass settles or starts a step
                    moved = False
                    queue = list(pending) if jobs == 1 else sorted(pending, key=lambda x: (-tail[x.id], order[x.id]))
                    for s in queue:
                        if s.id not in to_run:
                            if not all(d in settled for d in waits(s)):
                                continue
                            line = classify(s)
                            if line is not None:
                                print(line, flush=True)
                                pending.remove(s)
                                settled.add(s.id)
                                moved = True
                                continue
                            to_run.add(s.id)
                        if len(running) < jobs:
                            pending.remove(s)
                            print('[run]  %-20s' % s.id, flush=True)
                            running[pool.submit(run_step, ctx, s, share if s.id in POOLED else None)] = s
                            moved = True
                if not running:
                    if pending:     # cannot happen (waits only name selected steps), but never spin
                        raise RuntimeError('build_all: steps left that can never start: %s' % ', '.join(x.id for x in pending))
                    break
                done = ()
                while not done:
                    done, _ = wait(list(running), timeout=1, return_when=FIRST_COMPLETED)
                    for s in running.values():
                        line = progress_of(ctx, s, seen)
                        if line:
                            print('[part] %-20s %s' % (s.id, line), flush=True)
                for f in sorted(done, key=lambda f: order[running[f].id]):
                    s = running.pop(f)
                    ok, msg, text = f.result()
                    if ok:
                        ctx.ran.add(s.id)
                    else:
                        failed.append(s.id)
                    sys.stdout.block('%s %-20s %s\n%s' % ('[done]' if ok else '[fail]', s.id, msg, text))
                    logp = os.path.join(ctx.work, '.build_all', 'logs', s.id + '.log')
                    ctx.log.write('\n## %s: %s\n' % (s.id, msg))
                    if os.path.exists(logp):
                        with open(logp, encoding='utf-8', errors='replace') as lf:
                            ctx.log.write(lf.read())
                    ctx.log.flush()
                    settled.add(s.id)
    finally:
        sys.stdout = real
    failed.sort(key=order.get)
    return failed


def decodes(ffmpeg, path, seconds=2):
    """True when ffmpeg decodes the first seconds of every stream of a file without an error."""
    r = subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-i', path, '-map', '0', '-t', str(seconds), '-f', 'null', '-'],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace')
    return r.returncode == 0 and not r.stderr.strip()


def verify(ctx, sel, man=None, quiet=False):
    """Check --out against the manifest rows of the selected steps. Returns the number of hard failures."""
    man = read_manifest() if man is None else man
    ids = {s.id for s in sel}
    if 'ui.art_hires' in ids:
        ids.add('ui.art')        # the manifest files the same paths under ui.art (the hi-res build replaces it)
    elif getattr(ctx.a, 'pack_art', False):
        ids.discard('ui.art')    # not built: the texture pack supplies those files (--pack-art)
    rows = sorted((r, m) for r, m in man.items() if m['step'] in ids)
    counts, bad = {}, 0
    for r, m in rows:
        p = os.path.join(ctx.out, *r.split('/'))
        cls = m['class']
        if not os.path.exists(p):
            res = 'MISSING'
        elif cls in ('hash', 'hash-fonts'):
            res = 'ok' if os.path.getsize(p) == m['size'] and sha256(p) == m['sha256'] else 'MISMATCH'
        elif cls == 'copy':
            res = 'ok' if os.path.getsize(p) == m['size'] else 'MISMATCH'
        elif cls == 'encoder' and os.path.getsize(p) == 0:
            res = 'MISMATCH'
        elif cls == 'encoder' and os.path.getsize(p) != m['size'] and r.endswith('.wmv') and ctx.ffmpeg \
                and not decodes(ctx.ffmpeg, p):
            res = 'MISMATCH'    # another ffmpeg build gives other sizes; a movie that does not decode is a failure
        else:   # encoder / gpu: not bit-reproducible; report the size difference only
            res = 'ok' if os.path.getsize(p) == m['size'] else 'differs'
        counts[(cls, res)] = counts.get((cls, res), 0) + 1
        hard = res in ('MISSING', 'MISMATCH') and not (res == 'MISSING' and cls == 'gpu')
        bad += hard
        if res != 'ok' and not quiet:
            print('  %-8s %-10s %-14s %s' % (res, cls, m['step'], r))
    print('verify: %d files over %d steps: %s' % (len(rows), len(ids),
          ', '.join('%s %s %d' % (c, r, n) for (c, r), n in sorted(counts.items())) or 'nothing to check'))
    if counts.get(('encoder', 'differs')):
        print('  note: %d ffmpeg-encoded file(s) differ in size from the tested build: expected with another ffmpeg '
              'build (the manifest was made with msys2 ffmpeg 9.0.2); not a failure' % counts[('encoder', 'differs')])
    if any(m['class'] == 'hash-fonts' for _, m in rows) and missing_fonts():
        print('  note: fonts missing, hash-fonts files will differ: %s' % ', '.join(missing_fonts()))
    return bad


COMPONENTS = ['base', 'maps', 'scenario', 'text', 'ui', 'ui_hires', 'moveset', 'voice', 'voice_jp', 'voice_jp_pc', 'voice_jp_ps2',
              'voice_jp_ps2only', 'voice_jp_ps2only_pc', 'se_jp', 'se_jp_pc', 'se_jp_ps2', 'bgm', 'bgm_orochi3',
              'movies_x360', 'movies_ps2', 'textures', 'mod_effects', 'mod_menghuo', 'mod_orochi',
              'mod_demonic', 'mod_mythic', 'mod_horses', 'mod_ground_empires', 'mod_ground_jieting'] + ['mod_' + x['id'] for rows in ('officers', 'sets') for x in added_officers()[rows]] + \
             ['look_' + x for x in LOOKS]
DEFAULT_COMPONENTS = ['maps', 'scenario', 'text', 'ui', 'moveset', 'voice', 'bgm']


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pc', help='PC game folder (DW6_WIN.exe, LINKDATA_UK.*)')
    ap.add_argument('--ps2-iso', help='PS2 ISO (SLUS-21774), or a folder with its root files incl. LINKDATA.IDX/.BIN '
                    '(the PS2 movie step needs the dual-layer ISO, or LINKMOV0/1.BIN + .IDX in the folder)')
    ap.add_argument('--x360-iso', help='Xbox 360 ISO, or the extracted disc folder (default.xex, movie\\) '
                    '(optional: 720p movies 000-191)')
    ap.add_argument('--jp-voices', '--jp-pc', dest='jp_voices',
                    help='the Japanese PC game folder (LINKDATA.IDX/.BIN), or a folder with voice_jp.bin + '
                    'voiceidx_jp.bin, and se_jp.bin + seidx_jp.bin for the battle shouts (optional: Japanese voices)')
    ap.add_argument('--jp-ps2', help='the Japanese PS2 disc, Shin Sangoku Musou 5 Special: either disc image, or a folder '
                    'with its LINKVOI.IDX/.BIN and LINKSE.IDX/.BIN (optional: with --jp-voices and --ps2-iso, the PS2-only lines of the '
                    'Japanese voices in Japanese; without --jp-voices, the whole Japanese bank from this disc)')
    ap.add_argument('--empires-iso', help='the PS3 disc of Dynasty Warriors 6: Empires (BLES-00540), decrypted image or a '
                    'folder with its LINKDATA.IDX/.BIN (only for the components mod_*)')
    for g, text in zip(GAMES, ('the folder of Dynasty Warriors 8: Xtreme Legends (Steam)', 'the folder of Warriors Orochi 3 '
                               'Ultimate (Steam)', 'the folder of Musou Orochi Z (PC)', 'the Xbox 360 disc of Warriors Orochi 2',
                               'the PS3 disc of Dynasty Warriors: Strikeforce')):
        ap.add_argument('--' + g, help=text + ' (only for look_* and mod_*)')
    ap.add_argument('--mod-base', help='mod_*: the tables and menu sheets the mod changes, as they are without it '
                    '(laid out like mods\\)')
    ap.add_argument('--mod-textures', help='mod_*: the folder with the installed hi-res textures')
    ap.add_argument('--ffmpeg', help='ffmpeg.exe (else the release\'s bin\\ffmpeg.exe, PATH, external/ffmpeg, msys64)')
    ap.add_argument('--out', help='the mods folder to build, e.g. "<game>\\mods"')
    ap.add_argument('--work', help='work folder (default: <--pc>\\%s\\work, as the manager uses)' % INSTALL_DIR)
    ap.add_argument('--extracted', help='reuse an existing extracted/ tree (pc, ps2, ps2_disc, jp_pc, ps2_jp) via junctions')
    ap.add_argument('--components', help='comma list of %s (default: %s; jp/x360/textures added when given). '
                    'voice_jp builds the Japanese bank on the PS2 English bank (with the PS2 lines in English), '
                    'voice_jp_ps2 the same with the PS2 lines in Japanese (--jp-ps2), voice_jp_pc on the stock one (no PS2 '
                    'disc); voice_jp_ps2only / voice_jp_ps2only_pc are voice_jp / voice_jp_pc with every Japanese clip '
                    'from the Japanese PS2 disc (--jp-ps2, no --jp-voices). se_jp / se_jp_pc / se_jp_ps2 are the Japanese '
                    'battle shouts from both Japanese sources / the PC release / the PS2 disc' % (','.join(COMPONENTS), ','.join(DEFAULT_COMPONENTS)))
    ap.add_argument('--steps', help='run only these step ids (no dependency closure; for development)')
    ap.add_argument('--force', help='comma list of step ids to rerun even when up to date')
    ap.add_argument('--allow-gpu', action='store_true', help='run the Real-ESRGAN steps (textures, hi-res UI art)')
    ap.add_argument('--pack-art', action='store_true',
                    help='the texture pack installed after this build supplies every ui.art file (the hi-res PS2 art): '
                    'ui.art is not built (the manager passes it after checking the pack)')
    ap.add_argument('--plan', action='store_true')
    ap.add_argument('--verify', action='store_true')
    a = ap.parse_args(argv)
    a.force = set(a.force.split(',')) if a.force else set()
    if not a.work and a.pc:
        a.work = os.path.join(a.pc, INSTALL_DIR, 'work')
    comps = a.components.split(',') if a.components else list(DEFAULT_COMPONENTS) + \
        ([(('voice_jp_ps2' if a.jp_ps2 else 'voice_jp') if a.ps2_iso else 'voice_jp_pc')] if a.jp_voices else
         [('voice_jp_ps2only' if a.ps2_iso else 'voice_jp_ps2only_pc')] if a.jp_ps2 else []) + \
        ([('se_jp' if a.jp_ps2 else 'se_jp_pc') if a.jp_voices else 'se_jp_ps2'] if a.jp_voices or a.jp_ps2 else []) + \
        (['movies_x360'] if a.x360_iso else []) + (['ui_hires', 'textures'] if a.allow_gpu else [])
    bad = set(comps) - set(COMPONENTS)
    if bad:
        raise SystemExit('unknown component(s): %s' % ', '.join(sorted(bad)))
    sel = select(comps, a.steps.split(',') if a.steps else None)
    ctx = Ctx(a)
    if a.plan:
        return plan(ctx, sel)
    if not a.out:
        raise SystemExit('--out is required')
    if os.path.abspath(a.out).lower().startswith(os.path.abspath(REPO).lower() + os.sep + 'extracted'):
        raise SystemExit('refusing to write into the checkout\'s extracted/')
    if a.verify:
        return 1 if verify(ctx, sel) else 0
    if not a.pc:
        raise SystemExit('--pc is required')
    failed = run(ctx, sel)
    nbad = verify(ctx, sel)
    if failed:
        print('failed steps: %s' % ', '.join(failed))
    return 1 if failed or nbad else 0


if __name__ == '__main__':
    sys.exit(main())
