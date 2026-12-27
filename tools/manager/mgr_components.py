"""The installable components of DW6 Overhaul, as the manager offers them (docs/features.md).

Each component says what it needs from the player (inputs), which other components it requires, which
build_all components build it, and which dw6overhaul.ini keys it switches on. Runtime features (resolution,
controllers, anti-aliasing, gameplay options ...) live in dinput8.dll and are switched in the in-game menu, so
they are all part of "core"; only data packs are separate components.

Needs (inputs):
    pc      the PC game folder (always required)
    ps2     a supported PS2 disc (SLUS-21774), image or extracted folder
    ps2mov  the same with both movie files: a dual-layer ISO, or a folder with LINKMOV0/1.BIN + .IDX
    x360    the Xbox 360 disc, image or folder      jp      the Japanese PC release (or its two voice files)
    jp_ps2  the Japanese PS2 disc (Shin Sangoku Musou 5 Special), image or folder: optional, voice_jp only
    jp_any  jp, or jp_ps2 with ffmpeg (the Japanese voices from the Japanese PS2 disc alone): voice_jp
    ffmpeg  ffmpeg.exe (bin\\ffmpeg.exe in the release: never asked of the player)
    gpu     never there: such a component is not made by "install" but by the command "hd"
    pack    a texture pack archive or folder        bin     the built dinput8.dll in the release
    addon   the built HDR add-on in the release
    dw8, strikeforce, wo3u, woz, wo2    the player's other Koei games (mgr_games.py); the last two only for mgr_mods.py
    wo3u_bgm                            Warriors Orochi 3 Ultimate Definitive Edition with the music file wo3u_bgm.py knows
    dw3_any, dw4_any, dw5_any           Warriors Orochi 3 Ultimate Definitive Edition, or Dynasty Warriors 8 with the costume pack of that game
    dw7_any, evolved_any                Warriors Orochi 3 Ultimate Definitive Edition, or Dynasty Warriors 8; the same or the Strikeforce disc
Standard library only.
"""


class Component:
    def __init__(self, cid, title, desc, needs=(), requires=(), build=(), ini=(), default=True, required=False,
                 excludes=(), size='', time='', status='', default_if=None, rev=1):
        self.id, self.title, self.desc = cid, title, desc
        self.needs, self.requires, self.build = tuple(needs), tuple(requires), tuple(build)
        self.ini = list(ini)            # [(section, key, value)] in dw6overhaul.ini, or (file, section, key, value);
        #                                 written on install, restored on uninstall
        self.default, self.required, self.excludes = default, required, tuple(excludes)
        self.size, self.time, self.status = size, time, status
        self.default_if = default_if    # an optional input: giving it ticks the component
        self.rev = rev                  # one more whenever a new version of the overhaul builds other files for it: an
        #                                 update then makes it again. Files of an older record (no rev) count as 0


COMPONENTS = [
    Component('core', 'DW6 Overhaul (required)',
              'The overhaul itself (dinput8.dll): modern and ultrawide resolutions up to 5K, field of view, '
              'borderless window, high frame rate in battle (the refresh rate of your display, at normal game speed), controller support for Xbox, PlayStation and Switch pads '
              'with matching button icons, console button layout, anti-aliasing, 16x anisotropic filtering, '
              'shadow and draw-distance upgrades, fog distance, the Renbu overhaul and the other gameplay options, and '
              'the loader that reads everything under mods\\. All of it is switched in the in-game menu '
              '(L3+R3 or F10). The game\'s own dinput8.dll, if any, is backed up.',
              needs=['pc', 'bin'], required=True, size='3 MB'),
    Component('hdr', 'HDR (RenoDX add-on + ReShade)',
              'HDR output with peak brightness and paper white settings in the overhaul menu. The manager '
              'installs the add-on; ReShade itself is a free download from https://reshade.me. '
              'Pick "ReShade with full add-on support", run its setup, choose DW6_WIN.exe and Direct3D 9 '
              '(no effect packages are needed). Install ReShade before pressing Install here, so its menu is also '
              'set to follow the controller and its first-run banner is skipped. Needs Windows HDR switched on. '
              'Without ReShade the game runs normally, in SDR.',
              needs=['pc', 'addon'], requires=['core'], size='1 MB',
              ini=[(f, 'INPUT', 'GamepadNavigation', '1') for f in ('ReShade.ini', 'ReShade2.ini')] +
                  # skip ReShade's first-run tutorial: its banner stays on screen until its menu is opened once
                  [(f, 'OVERLAY', 'TutorialProgress', '4') for f in ('ReShade.ini', 'ReShade2.ini')]),
    Component('laa', 'Large Address Aware patch',
              'Lets DW6_WIN.exe use 4 GB of memory instead of 2 GB (sets one flag in the exe; the original is '
              'kept as DW6_WIN.exe.pre-laa.bak). Needed by the PS2 maps and the hi-res textures, which do not '
              'fit in 2 GB.',
              needs=['pc'], requires=['core'], size='-'),
    Component('ps2_content', 'PS2 content: characters, Musou modes and maps',
              'The PS2 "Special" content, converted from your PS2 disc: the six PS2 characters (Zhang He, '
              'Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying) with their movesets and weapons, available from '
              'the start as on the PS2; their six Musou modes with story text, art and banners; the five PS2 '
              'maps (Jiang Dong, He Bei, Tong Gate, Ru Xu Kou, Jie Ting) with their scenarios; the seven PS2 '
              'battles on existing maps; the PS2 dialogue at 16 shared stages; and the 24-battle Free Mode. One '
              'block: the moveset tables and map files depend on each other. Switches on ps2_content=3 and '
              'ps2_maps=2 in dw6overhaul.ini. PS2 stages keep the PS2 timers for some events (see "Known '
              'behaviour" in the README).',
              needs=['pc', 'ps2'], requires=['core', 'laa'], build=['maps', 'scenario', 'text', 'ui', 'moveset'],
              ini=[('Content', 'ps2_content', '3'), ('Content', 'ps2_maps', '2')], size='330 MB',
              time='about 20-30 min CPU (the terrain compiler is 10-12 min)'),
    Component('ps2_voices', 'PS2 voices',
              'The 924 PS2 voice clips the new characters, Musou modes and maps use, added to the voice bank. '
              'Without them the new scenes are silent. Also the lines and shouts of Ma Chao, Taishi Ci and Yue Ying that '
              'were recorded again for the PS2, with their words: Ma Chao no longer speaks of a spear he does not carry.',
              needs=['pc', 'ps2', 'ffmpeg'], requires=['ps2_content'], build=['voice'], size='440 MB'),
    Component('ps2_music', 'PS2 battle music',
              'The PS2 themes of Tong Gate, Ru Xu Kou and Jie Ting (added to the music bank). Without them those '
              'maps play stand-in PC tracks.',
              needs=['pc', 'ps2', 'ffmpeg'], requires=['ps2_content'], build=['bgm'], size='170 MB'),
    Component('wo3u_music', 'Warriors Orochi 3 music',
              '129 more tracks for the music menu on the loading screen, from your own copy of Warriors Orochi 3 '
              'Ultimate (Steam), at the volume of the game\'s own battle music. They stand under a heading of their own, with '
              'their titles and a random entry. Without them the menu has the music of Dynasty Warriors 6. A battle plays '
              'one of them only when you choose it.',
              needs=['pc', 'wo3u_bgm', 'ffmpeg'], requires=['core'], build=['bgm_orochi3'], default=False, default_if='wo3u_bgm',
              size='320 MB', time='about 5 minutes'),
    Component('voice_jp', 'Japanese voices',
              'Battle dialogue, battle shouts and grunts in Japanese, from your own copy of the Japanese PC release '
              '(Shin Sangoku Musou '
              '5, its installed game folder) or of the Japanese PS2 disc (Shin Sangoku Musou 5 Special, either of '
              'its two discs). Not included in the download. The Japanese PS2 disc alone is enough: every line, the '
              'original game\'s and the PS2-only ones, is then converted from it. The PC release sounds clearer '
              '(the PS2 voices are 22 kHz), so with both, its clips are used for the original game and the PS2 '
              'disc only for the PS2-only lines (the new characters, Musou modes and battles). With the PC release '
              'alone those lines are in English, since the North American PS2 disc has no Japanese track. Works '
              'without the PS2 voices: then the Japanese bank holds the original game\'s lines. Installing the PS2 '
              'voices later rebuilds this bank with them. The shouts and grunts of the officers and soldiers come from '
              'the same copies: the PC release first, else the PS2 disc, which has 680 of the 755 (all of the 41 '
              'playable officers; a few sounds of the generic officers and soldiers stay English). Switch it all '
              'in the overhaul menu: Gameplay > Voices (applies '
              'at game start).',
              needs=['pc', 'jp_any'], requires=['core'], build=['voice_jp_pc'], default=False, default_if='jp_any',
              size='240-310 MB'),
    Component('movies_x360', 'HD movies from the Xbox 360 disc',
              'The 192 cutscenes in the Xbox 360 versions: 1280x720 at 60 frames a second, 5.1 sound, in place of '
              'the PC ones. Needs your Xbox 360 disc (the image, or a folder of its files).',
              needs=['pc', 'x360'], requires=['core'], build=['movies_x360'], size='4.8 GB', time='a few minutes'),
    Component('movies_ps2', 'PS2 movies',
              'The 60 story movies of the six PS2 Musou modes and the three Tong Gate movies (including the '
              'flood), converted from the PS2 disc to 720p. Without them those scenes are skipped.',
              needs=['pc', 'ps2mov', 'ffmpeg'], requires=['ps2_content'], build=['movies_ps2'], size='3 GB',
              time='about 10-30 min CPU'),
    Component('textures_pack', 'Hi-res textures (download pack)',
              'AI-upscaled textures for stages, officers, weapons, UI and effects (Real-ESRGAN), from the '
              'texture pack you downloaded. Point the manager at the pack (one archive, a folder of part '
              'archives, or an unpacked folder). Textures and art made from the PS2 disc are installed only '
              'with a valid PS2 disc and the PS2 content.',
              needs=['pc', 'pack'], requires=['core', 'laa'], ini=[('Quality', 'texture_replace', '1')],
              default=False, default_if='pack', size='up to 9.3 GB'),
    Component('textures_gpu', 'Hi-res textures (make them on this PC)',
              'Makes the hi-res textures on your own graphics card with Real-ESRGAN, from your own game and from what is '
              'installed: every texture that has none yet, also those of a texture pack that is older than an officer or a '
              'map. Made by a command of its own, "hd" (mgr_hd.py).',
              needs=['pc', 'gpu'], requires=['core', 'laa'], ini=[('Quality', 'texture_replace', '1')], default=False,
              size='up to 10 GB'),
]
_LOOKS = (
    ('look_dw3', 'Dynasty Warriors 3 outfits', 'The looks of Dynasty Warriors 3.', 'dw3_any', 35, 1),
    ('look_dw4', 'Dynasty Warriors 4 outfits', 'The looks of Dynasty Warriors 4.', 'dw4_any', 41, 1),
    ('look_dw5', 'Dynasty Warriors 5 outfits', 'The looks of Dynasty Warriors 5.', 'dw5_any', 41, 1),
    ('look_dw7', 'Dynasty Warriors 7 outfits', 'The looks of Dynasty Warriors 7.', 'dw7_any', 41, 1),
    ('look_dw8', 'Dynasty Warriors 8 outfits', 'The looks of Dynasty Warriors 8.', 'dw8', 41, 1),
    ('look_evolved', 'Evolved outfits', 'The transformed officers of Dynasty Warriors: Strikeforce, with an aura in battle.',
     'evolved_any', 41, 2),
)
COMPONENTS += [Component(cid, title, desc + ' One more outfit for %d of the 41 officers, on the outfit button of the character '
                         'select screen.' % count, needs=['pc', need], requires=['core'], build=[cid],
                         ini=[('Content', 'extra_outfits', '1')], default=False, size='about 130 MB', time='a few minutes', rev=rev)
               for cid, title, desc, need, count, rev in _LOOKS]
BY_ID = {c.id: c for c in COMPONENTS}
INI = 'dw6overhaul.ini'


def ini_entries(cid):
    """[(file, section, key, value)] of a component. Files other than dw6overhaul.ini are only changed when
    they exist (ReShade.ini: controller navigation in ReShade's menu, as tools/install.ps1 does)."""
    return [e if len(e) == 4 else (INI,) + tuple(e) for e in BY_ID[cid].ini]

NEED_TEXT = {'pc': 'the PC game folder', 'ps2': 'a supported PS2 disc',
             'ps2mov': 'the PS2 movie files: a full dual-layer ISO, or a folder with LINKMOV0/1.BIN and .IDX',
             'x360': 'the Xbox 360 disc (image or folder)', 'jp': 'the Japanese PC release',
             'jp_ps2': 'the Japanese PS2 disc (Shin Sangoku Musou 5 Special)',
             'jp_any': 'the Japanese PC release or the Japanese PS2 disc (Shin Sangoku Musou 5 Special; with '
                       'bin\\ffmpeg.exe)',
             'ffmpeg': 'bin\\ffmpeg.exe (part of the release download: unzip the release again)',
             'empires': 'your Dynasty Warriors 6: Empires disc for the PS3',
             'gpu': 'the command "hd", which makes them', 'pack': 'a texture pack', 'bin': 'dinput8.dll of the overhaul (part of the download: unzip it again)',
             'addon': 'the HDR add-on (part of the download: unzip it again)', 'dw8': 'Dynasty Warriors 8: Xtreme Legends Complete Edition (PC)',
             'wo3u': 'Warriors Orochi 3 Ultimate Definitive Edition (PC)', 'wo3u_bgm': 'Warriors Orochi 3 Ultimate Definitive Edition (PC) with its music file', 'woz': 'Musou Orochi Z (PC)', 'wo2': 'Warriors Orochi 2 (Xbox 360)',
             'strikeforce': 'Dynasty Warriors: Strikeforce (PS3)',
             **{'dw%d_any' % n: 'Warriors Orochi 3 Ultimate Definitive Edition (PC), or Dynasty Warriors 8 (PC) with its Dynasty Warriors %d '
                'costume pack' % n for n in (3, 4, 5)},
             'dw7_any': 'Warriors Orochi 3 Ultimate Definitive Edition or Dynasty Warriors 8: Xtreme Legends Complete Edition (PC)',
             'evolved_any': 'Warriors Orochi 3 Ultimate Definitive Edition (PC) or Dynasty Warriors: Strikeforce (PS3)'}


def missing_needs(comp, have):
    """[need] the player has not provided; have = {need: bool}."""
    return [n for n in comp.needs if not have.get(n)]


def closure(ids):
    """ids plus everything they require, in COMPONENTS order."""
    want = set(ids) | {c.id for c in COMPONENTS if c.required}
    stack = list(want)
    while stack:
        for r in BY_ID[stack.pop()].requires:
            if r not in want:
                want.add(r)
                stack.append(r)
    return [c.id for c in COMPONENTS if c.id in want]


def dependents(cid):
    """Components that require cid, directly or not."""
    out, stack = set(), [cid]
    while stack:
        x = stack.pop()
        for c in COMPONENTS:
            if x in c.requires and c.id not in out:
                out.add(c.id)
                stack.append(c.id)
    return [c.id for c in COMPONENTS if c.id in out]


def resolve(ids, have, settled=()):
    """(selected ids after closure, {id: reason} for the ones that cannot be installed). settled: installed already and not
    made again, so they need nothing."""
    sel = closure(ids)
    bad = {}
    for cid in sel:
        c = BY_ID[cid]
        miss = [] if cid in settled else missing_needs(c, have)
        if miss:
            bad[cid] = 'needs ' + ', '.join(NEED_TEXT.get(n, n) for n in miss)
        for x in c.excludes:
            if x in sel:
                bad[cid] = 'cannot be combined with %s' % BY_ID[x].title
    for cid in list(sel):     # a component whose requirement cannot be installed cannot be installed either
        for r in BY_ID[cid].requires:
            if r in bad and cid not in bad:
                bad[cid] = 'requires %s (%s)' % (BY_ID[r].title, bad[r])
    return sel, bad


def jp_on_ps2(ids):
    """True when the Japanese bank is built on the PS2 English bank (with the PS2-only lines): the PS2 voices are
    part of the same install. Manager.selection adds them when they are already installed."""
    return 'voice_jp' in ids and 'ps2_voices' in ids


def build_components(ids, have=None):
    """build_all --components for the selected manager components. voice_jp is build_all's voice_jp (on the
    built PS2 English bank) with the PS2 voices, else voice_jp_pc (on the stock bank, no PS2 disc needed). With
    the PS2 voices and a usable Japanese PS2 disc (have['jp_ps2']) it is voice_jp_ps2: the same bank with the
    PS2-only lines in Japanese. Without the PS2 voices the Japanese PS2 disc is not used for them (no PS2 lines).
    Without the Japanese PC release (have['jp'] false; a have without 'jp' counts as having it) and with the
    Japanese PS2 disc, every Japanese clip comes from the disc: voice_jp_ps2only with the PS2 voices, else
    voice_jp_ps2only_pc.
    voice_jp also builds the Japanese battle shouts, with or without the PS2 voices: se_jp with both sources,
    se_jp_pc / se_jp_ps2 with one."""
    h = have or {}
    out = []
    for cid in ids:
        for b in BY_ID[cid].build:
            if b == 'voice_jp_pc' and not h.get('jp', True) and h.get('jp_ps2'):
                b = 'voice_jp_ps2only' if jp_on_ps2(ids) else 'voice_jp_ps2only_pc'
            elif b == 'voice_jp_pc' and jp_on_ps2(ids):
                b = 'voice_jp_ps2' if h.get('jp_ps2') else 'voice_jp'
            if b not in out:
                out.append(b)
        if cid == 'voice_jp':
            out.append('se_jp_ps2' if not h.get('jp', True) and h.get('jp_ps2') else
                       'se_jp' if h.get('jp_ps2') else 'se_jp_pc')
    return out


def defaults(have):
    """The components ticked when the manager opens: the defaults whose needs are met."""
    ids = [c.id for c in COMPONENTS if (c.default or (c.default_if and have.get(c.default_if)))
           and not missing_needs(c, have)]
    sel, bad = resolve(ids, have)
    return [c for c in sel if c not in bad]


# build_all component -> manager component (files are attributed to manager components through this)
BUILD_TO_COMPONENT = {}
for _c in COMPONENTS:
    for _b in _c.build:
        BUILD_TO_COMPONENT.setdefault(_b, _c.id)
BUILD_TO_COMPONENT.update(ui_hires='textures_gpu', textures='textures_gpu')
BUILD_TO_COMPONENT['voice_jp'] = 'voice_jp'
BUILD_TO_COMPONENT['voice_jp_ps2'] = 'voice_jp'
BUILD_TO_COMPONENT['voice_jp_ps2only'] = 'voice_jp'
BUILD_TO_COMPONENT['voice_jp_ps2only_pc'] = 'voice_jp'
for _b in ('se_jp', 'se_jp_pc', 'se_jp_ps2'):
    BUILD_TO_COMPONENT[_b] = 'voice_jp'
BUILD_TO_COMPONENT['base'] = 'ps2_content'
