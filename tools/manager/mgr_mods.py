"""The added officers and other mods on top of an installed overhaul (docs/installer_pipeline.md section 9).

A mod changes files everybody uses (the bullet table, the effect bank, menu sheets), so it is never copied over
them for good. The files as they are without any mod are kept in <game>\\dw6overhaul_install\\mods_base\\, each mod's
built files in ...\\mods_built\\<id>\\, and what lies in the game's mods folder is always put together from the two:

    tables and effects: the version of the last mod in MODS order that is on, else the clean one
    menu sheets, their hi-res versions and the skill trees: the parts of every mod that is on, in one file (mgr_sheets.py)
    attack effects of the added officers: the same, on top of the tables (mgr_effects.py)

Each mod is built (tools/build_all.py, components mod_*) on the clean files. One that changes tables other mods change too is built
on those before it, and once more for every other choice of them (build.json: 'variants', by the tables they were made from).
The added officers and the moveset sets are rows of tools/newchars/officers.json. The built files are kept when a mod is switched off, so switching it on again never needs the player's other games.

install.json: 'mods' {id: when}, 'mod_files' {file under mods: {base, mod, size, sha256}} (base: the kept clean copy,
or None when there was no such file), 'mods_busy' [ids] while files are being changed. Every change of a file is
written to the journal first, so an install that was cut off can always be taken back.

ui/skill_tree.bin is the exception: once it is there it stays until everything is uninstalled, and it only ever gets longer.
The officers whose row is missing are locked in the game, also those that another tool put there.
Standard library only.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_effects as E  # noqa: E402
import mgr_inputs as I  # noqa: E402
import mgr_sheets as S  # noqa: E402

BASE_DIR, BUILT_DIR, WORK_DIR = 'mods_base', 'mods_built', 'work_mods'      # under <game>\dw6overhaul_install
_ACTION = 'action/unit/motion/BulletData.bin', 'action/weapon/model/WeaponData.bin', 'action/weapon/model/WeaponModelData.bin'
# a mod "_shared": what mgr_sheets.py puts together
SHARED = '_shared'
_EFFECTS = 'effect/effg1e.bin', 'effect/effg1eidx.bin', 'effect/effg1t.bin', 'effect/effg1tidx.bin'


class Mod:
    def __init__(self, mid, title, desc, build, mark, entry, reads=(), reads_if=(), sheets=(), table_steps=(), needs=(), better=(),
                 switch=None, officer=None, options=(), time='', ps2=True, optional=False, turns_on=(), effects=False, pictures=(),
                 on=None, choice=None, row=None, makes=(), size_of=None):
        self.id, self.title, self.desc, self.time = mid, title, desc, time
        self.build = build              # build_all component
        self.mark = mark                # a file only this mod installs
        self.entry = tuple(entry)       # its converters under tools\\: when one of them or what they import changes, it is built again
        self.reads = tuple(reads)       # tables under mods\\ it changes or reads; the PS2 content installs these
        self.reads_if = tuple(reads_if)     # the same, used when they are there
        self.sheets = tuple(sheets)     # menu sheets it draws into, always the clean ones
        self.table_steps = tuple(table_steps)       # the only build steps that read the tables
        self.needs = tuple(needs)       # games (mgr_games.CHECKS) and ffmpeg it cannot be made without
        self.better = tuple(better)     # games that improve it
        self.ps2 = ps2                  # it is made from files of the PS2 content. The added officers are not: docs/re/new_characters.md, 19
        self.switch = switch            # its [Content] key in dw6overhaul.ini
        self.officer = officer          # number of the officer: the row in ui/skill_tree.bin
        self.options = tuple(options)   # [(key in [Content], title, description)], all off by default
        self.turns_on = tuple(turns_on) # [Content] keys it needs at 1, shared with others: set with the install, not cleared with it
        self.optional = optional        # nothing else depends on it: when it fails, that is a warning
        self.effects = effects          # it brings effects of its own, made in the clean bank
        self.pictures = tuple(pictures)     # menu files of the game whose hi-res version it takes over
        self.on = on                    # the mod it belongs to: without that one it goes too
        self.choice = choice            # a moveset set: (officer, set), what [Movesets] says when the player has chosen it
        self.row = row                  # what the converters read of tools/newchars/officers.json
        self.makes = tuple(makes)       # instead of a mark, when it only replaces files of the PS2 content: all of them
        self.size_of = size_of          # (one of those, its size when this mod made it): tells whose it is in an install by hand


def _read_table():
    with open(os.path.join(I.TOOLS, 'newchars', 'officers.json'), encoding='utf-8') as f:
        return json.load(f)


_TABLE = _read_table()


def _row(x):
    return {k: v for k, v in x.items() if k not in ('title', 'desc', 'turns_on')}


def officer(x):
    """An added officer of officers.json."""
    own = () if x.get('art') else ('newchars/kit.py', 'newchars/art.py')
    return Mod(x['id'], x['title'], x['desc'], 'mod_' + x['id'], 'guests/%s/body.g1m' % x['id'],
               ('newchars/officer.py', 'newchars/guest_voices.py', 'ui/mythic_cards.py') + own + tuple(x['table']) + (('woz/orochi_effects.py',) if x.get('effects') else ()),
               sheets=S.SHEETS, table_steps=(x['id'] + '.effects',) if x.get('effects') else (), needs=(*x['needs'], 'ffmpeg'),
               better=x['better'], switch=x['id'], officer=x['number'], time='about 5 minutes', ps2=False, effects=bool(x.get('effects')),
               turns_on=x.get('turns_on', ()), row=_row(x))


def moveset(x):
    """A moveset set of officers.json. Its folder is all it installs; who fights with it is the player's choice."""
    at = 'movesets/%s/%s/' % (x['officer'], x['set'])
    pack = tuple(x.get('reads', ()))                # what it is made from in the folder of an added officer
    if x.get('on') and not pack:
        pack = ('guests/%s/chara%d.lzp' % (x['on'], next(o['number'] for o in _TABLE['officers'] if o['id'] == x['on'])),)
    return Mod(x['id'], x['title'], x['desc'], 'mod_' + x['id'], at + 'set.ini', ('newchars/officer.py', 'newchars/kit.py', 'newchars/%s.py' % x['module'], 'ui/mythic_cards.py'),
               reads_if=pack, sheets=(S.STATION,), needs=x['needs'], time='a minute or two', ps2=False, optional=True, pictures=x.get('pictures', ()),
               on=x.get('on'), choice=(x['officer'], x['set']), row=_row(x))


def ground(*maps):
    return tuple('ps2/stage/ground/stage%d%s' % (n, end) for n in maps for end in ('.g1t', '.sdf', 'low.g1t'))


def around(*maps):
    """What stands on the ground of these maps and where one can walk: there the hills stay as they are."""
    return tuple(f % n for n in maps for f in ('ps2/stage/cell/stage%d-NoEnter.celbin', 'ps2/stage/obj/S%d-Opl2.bin'))


def horizon(*maps):
    return tuple('ps2/stage/ground/stage%dfar%s' % (n, end) for n in maps for end in ('.g1t', '.sdf'))


def terrain(*maps):
    return tuple(f for f in ground(*maps) if f.endswith('.sdf'))


# In layer order: a later mod is built on the files of the ones before it.
MODS = [
    Mod('six_effects', 'Empires effects',
        'For the six PS2 characters (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying): their attack effects '
        'from Dynasty Warriors 6: Empires. The PC game does not have some of them, so the PS2 content uses the closest '
        'ones it has. This changes Yue Ying\'s bolts, Zhang He\'s whirlwind and the waves of Ma Chao and Taishi Ci; '
        'nothing changes for Cao Pi and Ling Tong. Independent of Meng Huo.',
        'mod_effects', 'effect/effg1t.bin', ('ps3/effects_ps3.py',), (_ACTION[0], 'effect/efffix.bin'), _EFFECTS,
        needs=('empires',), time='under a minute'),
    Mod('menghuo', 'Meng Huo',
        'The Nanman king from Dynasty Warriors 6: Empires as a playable officer, with his own body, two outfits, '
        'stone pillar, moveset, skill tree, pictures and English voice. Warriors Orochi 3 Ultimate Definitive Edition adds five more outfits. His progress is kept in save_guests.dat, '
        'next to your save, also while he is switched off.',
        'mod_menghuo', 'guests/menghuo/body.g1m',
        ('ps3/menghuo_kit.py', 'ps3/menghuo_art.py', 'ps3/menghuo_voice.py', 'ps3/menghuo_skills.py', 'ui/officer_names.py', 'ui/mythic_cards.py',
         'outfits/make_looks.py', 'wo3u/wo3u_outfit.py'),
        _ACTION + ('effect/efffix.bin',), _EFFECTS + ('camera/wlview.bin',), S.SHEETS, ('menghuo.kit',), ('empires', 'ffmpeg'), ('wo3u',),
        switch='menghuo', officer=41, time='a few minutes', turns_on=('extra_outfits',), options=[
            ('menghuo_unlock_in_battle', 'Unlock him in battle',
             'He is earned in Musou mode, in the Battle of Han Zhong on the Shu side, with the target "Take West Fort '
             'and Northeast Fort in 15 min." Without this he can be chosen right away. Once you have him he stays.')]),
    *map(officer, _TABLE['officers']),
    *map(moveset, _TABLE['sets']),
    # The ground of the five PS2 maps. The PS2 content brings a painting made after the PS2 disc; it stays as the clean file.
    Mod('ground_empires', 'Finer ground of Jiang Dong, He Bei, Tong Gate and Ru Xu Kou',
        'These four maps came back in Dynasty Warriors 6: Empires, with a ground drawn for them. With your disc they get it: '
        'finer paths, fields and river banks, sharper mountains around the field and, on three of them, more on the horizon. Bases, gates and '
        'the ground you walk on keep their shape. Without this the ground is painted after the PS2 disc.',
        'mod_ground_empires', '', ('ps3/stage_ground.py',), terrain(24, 25, 26, 27), reads_if=around(24, 25, 26, 27), needs=('empires',), time='under a minute',
        optional=True, makes=ground(24, 25, 26, 27) + horizon(25, 26, 27), size_of=('ps2/stage/ground/stage25.g1t', 8738332)),
    Mod('ground_jieting', 'Finer ground of Jie Ting',
        'Warriors Orochi 3 Ultimate Definitive Edition has the same map. Its sharper ground comes to Jie Ting, in the colours of Dynasty Warriors 6, which '
        'are taken from your PS2 disc. Hills, bases, gates and everything that stands on the ground stay as they are. '
        'Without this the ground is painted after the PS2 disc.',
        'mod_ground_jieting', '', ('wo3u/stage_ground.py', 'stage/briefing.py'), terrain(28), needs=('wo3u', 'ps2'), time='two or three minutes',
        optional=True, makes=ground(28), size_of=('ps2/stage/ground/stage28.g1t', 23767836)),
    Mod('demonic_horse', 'Demonic Red Hare and Matsukaze',
        'Two special horses get their own bodies from Warriors Orochi 3 Ultimate Definitive Edition: the Demonic Red Hare with a burning mane, tail '
        'and hooves, and Matsukaze, black with a silver mane. Without this both look like the Red Hare King.',
        'mod_demonic', 'horses/demonic/body.g1m', ('wo3u/demonic_horse.py',), needs=('wo3u',), time='under a minute', ps2=False,
        optional=True, turns_on=('extra_outfits',)),
    Mod('mythic_looks', 'Mythic weapons: a look of their own',
        'The mythic weapon of each officer looks like the officer\'s best weapon in gold and dark steel, in battle too. '
        'Without this it looks like the Standard weapon.',
        'mod_mythic', 'mythic/zhaoyun/weapon_d.g1m', ('weapon/mythic_looks.py',), time='two or three minutes', ps2=False, optional=True,
        reads_if=('action/weapon/model/WeaponData.bin',
                  *('action/weapon/model/%s.%s' % (n, e) for n in ('W063_Choukou0', 'W069_Souhi0', 'W072_Taishiji0', 'W084_Ryoutou0', 'W093_Bachou0', 'W123_Getsuei0')
                    for e in ('g1m', 'g1t')))),
    # Always the last one: it draws into the sheet of all the others, and the two special horses from their own bodies.
    # It also has the golden pictures of the mythic weapons of the 41 officers; those of the others lie behind them.
    Mod('horse_cards', 'King horses and mythic weapons: pictures',
        'The True king horses and the mythic weapons get a golden background on their card, the Demonic Red Hare a red one and Matsukaze a violet one, and mythic weapons their golden marker. '
        'Without this they keep the usual pictures.',
        'mod_horses', '', ('ui/horse_cards.py', 'ui/mythic_cards.py'),
        reads_if=('horses/demonic/body.g1m', 'horses/demonic/texture.g1t', 'horses/matsukaze/body.g1m', 'horses/matsukaze/texture.g1t',
                  *('ui/chara/chara%d.lzp' % n for n in (20, 22, 23, 27, 30, 40))),
        sheets=(S.STATION,), time='two or three minutes', ps2=False, optional=True),
]
BY_ID = {m.id: m for m in MODS}


def dependents(ids):
    """The mods that go when `ids` go."""
    return [m.id for m in MODS if m.on in ids and m.id not in ids]


OPTIONS = {key: m for m in MODS for key, _t, _d in m.options}
CONTENT, MOVESETS = 'Content', 'Movesets'
PORTRAITS = 'ui/charasel_e.lzp'
NO_PS2_MARK = b'the added officers without the PS2 content'      # a log line of src/game/ps2content.cpp


def sha_of(path):
    return I.sha256_file(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


_IMPORT = re.compile(r'^\s*(?:from\s+(\w+)\s+import|import\s+([\w, ]+?)(?:\s+as\s+\w+)?\s*(?:#.*)?$)', re.M)
_TEXT = re.compile(r"'(\w+\.txt)'")
_digests = {}


def converter_digest(entry):
    """Changes when a new version of the overhaul brings another version of these scripts, of a script under tools\\ they
    import, directly or not, or of a text file they name."""
    if entry in _digests:
        return _digests[entry]
    where = {}
    for d in sorted(os.listdir(I.TOOLS)):
        folder = os.path.join(I.TOOLS, d)
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) and d != 'manager' else ():
            if f.endswith(('.py', '.txt')):
                where.setdefault(f, []).append(os.path.join(folder, f))
    todo, seen = [os.path.join(I.TOOLS, *e.split('/')) for e in entry], {}
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        with open(path, 'rb') as f:
            seen[path] = f.read()
        if path.endswith('.py'):
            text = seen[path].decode('utf-8', 'replace')
            names = [n.strip().split(' as ')[0] + '.py' for a, b in _IMPORT.findall(text) for n in (a or b).split(',')]
            for name in names + _TEXT.findall(text):
                todo += where.get(name, ())
    h = hashlib.sha256()
    for path in sorted(seen):
        h.update(os.path.relpath(path, I.TOOLS).replace('\\', '/').encode() + b'\n' + seen[path])
    _digests[entry] = h.hexdigest()
    return _digests[entry]


class Mods:
    """The mods of one game folder. `mgr` is the mgr_install.Manager: its options, log and subprocess."""

    def __init__(self, mgr):
        import mgr_install
        self.M, self.mgr, self.o, self.log = mgr_install, mgr, mgr.o, mgr.log
        self.game = os.path.abspath(self.o.game)
        self.st = mgr_install.State(self.game)
        self.ini = os.path.join(self.game, mgr_install.C.INI)
        for k, v in (('mods', {}), ('mod_files', {})):
            self.st.d.setdefault(k, v)
        self.failed = {}                # {id: why} of the last prepare()
        self._pages = {}

    # -- where things are -----------------------------------------------------------------------------------
    def disk(self, rel):
        return os.path.join(self.game, 'mods', *rel.split('/'))

    def base(self, rel):
        return os.path.join(self.st.dir, BASE_DIR, *rel.split('/'))

    def built(self, mid, *rel):
        return os.path.join(self.st.dir, BUILT_DIR, mid, *rel)

    def clean(self, rel):
        """The file as it is without any mod, or None."""
        ent = self.st.d['mod_files'].get(rel)
        dst = self.disk(rel)
        if ent is None:
            return dst if os.path.isfile(dst) else None
        if ent['base'] and not os.path.exists(self.base(rel)):      # an interrupted put(): it was not moved yet
            return dst if os.path.isfile(dst) and sha_of(dst) != ent['sha256'] else None
        return self.base(rel) if ent['base'] else None

    def bank(self, rel):
        """A menu sheet without any mod: the clean file, or the one in the archive of the PC game."""
        path, kept = self.clean(rel), self.built(SHARED, 'stock', *rel.split('/'))
        if path or os.path.isfile(kept):
            return path or kept
        import types
        import linkdata
        archive, _ = linkdata.open_archive(types.SimpleNamespace(pc=self.game))
        names = [n.replace('\\', '/').lower().lstrip('./') for n in linkdata.pc_names(self.game, len(archive.entries))]
        blob = archive.read(archive.entries[names.index(rel)])
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        with open(kept + '.part', 'wb') as f:
            f.write(blob)
        os.replace(kept + '.part', kept)
        return kept

    def pages(self, path):
        key = path, os.path.getsize(path), os.stat(path).st_mtime_ns
        if key not in self._pages:
            self._pages[key] = S.pages(S.unpack(path))
        return self._pages[key]

    def removable(self):
        """The files of the mods in the game, without the skill trees, which stay (see above)."""
        return sorted(r for r in self.st.d['mod_files'] if r != S.TREE)

    def on(self):
        """The ids that are on, or were wanted by an install that was cut off."""
        ids = self.st.d.get('mods_busy')
        ids = self.st.d['mods'] if ids is None else ids
        return [m.id for m in MODS if m.id in ids]

    def option(self, key):
        return self.M.ini_get(self.ini, CONTENT, key) == '1'

    # -- can it be installed? -------------------------------------------------------------------------------
    def variants(self, mid):
        """{tables digest: {files {rel: [size, sha256]}, sheets, looks, built}} of the kept builds of a mod."""
        try:
            with open(self.built(mid, 'build.json'), encoding='utf-8') as f:
                return json.load(f)['variants']
        except (OSError, ValueError, KeyError):
            return {}

    def tables(self, files, layer):
        """A digest of `files` as they are without the mod, seen through the mods before it (layer)."""
        out = {}
        for rel in files:
            p = layer.get(rel) or self.clean(rel)
            out[rel] = sha_of(p) if p else None
        return digest(out)

    def place(self, mod, layer):
        """A digest of what the build of `mod` depends on: the tables on `layer`, and the clean effects."""
        tables = self.tables(mod.reads + mod.reads_if, layer)
        return digest([tables, self.tables(E.READS, {})]) if mod.effects else tables

    def variant(self, mod, layer):
        """The kept build that fits on `layer`, or None."""
        v = self.variants(mod.id).get(self.place(mod, layer))
        return v if v and v['sheets'] == self.tables(mod.sheets, {}) and self.intact(mod.id, v) else None

    def with_mod(self, layer, mid, v):
        """`layer` with the files of a mod on it, without the ones that are put together at the end"""
        own = self.sheet_files(BY_ID[mid], v)
        return {**layer, **{rel: self.built(mid, 'files', sha) for rel, (_size, sha) in v['files'].items() if rel not in own}}

    def layers_below(self, mod):
        """Every choice of the built mods before `mod` that change what it reads: what it can be put on without a disc."""
        out, reads = [{}], set(mod.reads + mod.reads_if)
        for m in MODS[:MODS.index(mod)]:
            if not any(reads & (set(v['files']) - self.sheet_files(m, v)) for v in self.variants(m.id).values()):
                continue
            out += [self.with_mod(x, m.id, v) for x, v in [(x, self.variant(m, x)) for x in out] if v]
        return out

    def looks(self, mod):
        """What only its look depends on: the hi-res versions of the sheets it draws into, and the converters."""
        out = []
        for rel in mod.sheets + mod.pictures:
            for page in self.pages(self.bank(rel)):
                big = self.clean(page.file())
                out.append((page.file(), os.path.getsize(big) if big else 0))
        more = ([mod.row] if mod.row else []) + ([self.looks(BY_ID[mod.on])] if mod.on else [])
        return digest([out, converter_digest(mod.entry), *more])

    def intact(self, mid, v):
        return 'files' in v and all(os.path.isfile(p) and os.path.getsize(p) == size and sha_of(p) == sha for p, size, sha in
                   ((self.built(mid, 'files', sha), size, sha) for size, sha in v['files'].values()))

    def foreign(self, mod):
        """His files are there, but not from this installer."""
        own = (self.st.d.get('own') or {}).get('mods', ())
        return bool(mod.mark) and mod.id not in self.on() and mod.id not in own and self.clean(mod.mark) is not None

    def no_overhaul(self):
        """Why the game folder has no overhaul the mods can go on, or None."""
        try:
            with open(os.path.join(self.game, 'dinput8.dll'), 'rb') as f:
                dll = f.read()
        except OSError:
            dll = b''
        if b'menghuo_unlock_in_battle' in dll:
            return None
        return ('the overhaul is not installed in this game folder yet: install it first' if b'ps2_content' not in dll else
                'the overhaul in the game folder is an older version: install this one first')

    def too_old(self):
        """The overhaul in the game folder shows the added officers only with the PS2 content, and that is not there."""
        if self.M.ini_get(self.ini, CONTENT, 'ps2_content') == '3':
            return False
        try:
            with open(os.path.join(self.game, 'dinput8.dll'), 'rb') as f:
                return NO_PS2_MARK not in f.read()
        except OSError:
            return True

    def drawn_without_ps2(self, mod):
        """There is a kept build of an added officer whose pictures are drawn into the menu sheets of the PC game itself."""
        return any(v['sheets'] == digest({rel: None for rel in mod.sheets}) for v in self.variants(mod.id).values())

    def leave_with_ps2(self, ids):
        """Which of `ids` have to go together with the PS2 content: those made from it, and the officers that would have to be converted
        again for the other menu sheets, which an uninstall does not do."""
        return [m.id for m in MODS if m.id in ids and (m.ps2 or m.officer and not self.drawn_without_ps2(m))]

    def why_not(self, mod, checks=None, coming=()):
        """What keeps the mod from being installed now, in plain words, or None. checks: {game or ffmpeg: its Check, or None when it
        was not given}, None: do not ask for them. coming: the components installed in the same run."""
        if self.foreign(mod):
            return ('its files are already in this game folder, but this installer did not put them there. It cannot '
                    'remove or renew them, so it leaves them alone, unless you let it take the whole install over')
        if 'core' not in coming and self.no_overhaul():
            return self.no_overhaul()
        if mod.officer and not mod.ps2 and not {'core', 'ps2_content'} & set(coming) and self.too_old():
            return 'the overhaul in the game folder is an older version: install this one first'
        if mod.on and mod.on not in coming and mod.on not in self.on():
            return 'needs %s: install that officer first' % BY_ID[mod.on].title
        if mod.ps2 and 'ps2_content' not in coming:
            if any(self.clean(rel) is None for rel in mod.reads) or self.M.ini_get(self.ini, CONTENT, 'ps2_content') != '3':
                return 'needs the PS2 content: install "%s" first' % self.M.C.BY_ID['ps2_content'].title
        if any(self.variant(mod, x) for x in self.layers_below(mod)) or 'ps2_content' in coming and self.variants(mod.id):
            return None                         # built before: the other games are not needed
        lack = []
        for need in mod.needs if checks is not None else ():
            c = checks.get(need)
            if c is None:
                lack.append(self.M.C.NEED_TEXT.get(need, need))
            elif not c.ok:
                return '%s cannot be used: %s' % (self.M.C.NEED_TEXT.get(need, need), c.title)
        return 'needs ' + ' and '.join(lack) if lack else None

    # -- build ----------------------------------------------------------------------------------------------
    def sources(self, mod, src):
        """The games of `src` ({game: path}) this mod takes, or None when one it needs is missing."""
        return None if any(not src.get(n) for n in mod.needs) else {n: src[n] for n in mod.needs + mod.better if src.get(n)}

    def fresh(self, mod, v, src):
        """A kept build is as good as a new one: the same looks, and no game that would improve it has come since."""
        return v['looks'] == self.looks(mod) and not {b for b in mod.better if src.get(b)} - set(v.get('used', ()))

    def prepare(self, ids, src, on_line=None):
        """Have every mod's files ready in mods_built. The game's mods folder is not touched. src: {game: path} of the usable
        ones. Returns {file: (mod id, built file, size, sha256)}; self.failed says which of the mods could not be made. None: cancelled."""
        layer, done, self.failed, kept, lack = {}, [], {}, [], []
        self.M.remove_tree(os.path.join(self.st.dir, WORK_DIR))     # steps of a run that was cut off had other files
        for mod in [m for m in MODS if m.id in ids]:
            if mod.on and mod.on not in [m.id for m, _v in done]:
                self.failed[mod.id] = 'needs %s' % BY_ID[mod.on].title
                self.log('%s: %s' % (mod.title, self.failed[mod.id]))
                continue
            v, can = self.variant(mod, layer), self.sources(mod, src)
            gone = [n for n in mod.needs + mod.better if v and n in v.get('used', ()) and not src.get(n)]
            stays = v and (can is None or gone) and v['looks'] != self.looks(mod)       # never a poorer one instead of a good one
            if stays:
                kept.append(mod.title)
                lack += [n for n in gone or mod.needs if not src.get(n) and n not in lack]
                self.mgr.tell('less', phase='mod:' + mod.id)
            elif not v or not self.fresh(mod, v, src):
                if can is None:
                    self.failed[mod.id] = 'it has to be converted, and that needs %s' % ' and '.join(
                        self.M.C.NEED_TEXT.get(n, n) for n in mod.needs if not src.get(n))
                else:
                    new = self.run_build(mod, layer, can, on_line)
                    if self.mgr.cancelled:
                        return None
                    if new:
                        v = new
                    elif v:
                        self.log('%s: its earlier files stay in use' % mod.title)
                    else:
                        self.failed[mod.id] = 'it could not be converted (last_build_mods.log)'
            else:
                self.mgr.tell('less', phase='mod:' + mod.id)
            if mod.id in self.failed:
                self.log('%s: %s' % (mod.title, self.failed[mod.id]))
                continue
            # and for the other choices of the mods before it: they can be unticked later. One that needs no other game can wait
            if can is not None and mod.needs and not mod.on and not stays:
                for other in self.layers_below(mod):
                    w = self.variant(mod, other)
                    if (not w or not self.fresh(mod, w, src)) and not self.run_build(mod, other, can, on_line) and self.mgr.cancelled:
                        return None
            layer = self.with_mod(layer, mod.id, v)
            done.append((mod, v))
            self.prune(mod)
        for mod in [m for m in MODS if m.id not in ids and self.variants(m.id)]:
            can = self.sources(mod, src)    # one that is off, but was built: its tables for the choices that are new now
            for other in self.layers_below(mod) if can is not None and not mod.on else ():
                if not self.variant(mod, other) and self.same_but_tables(mod) and not self.run_build(mod, other, can, on_line) \
                        and self.mgr.cancelled:
                    return None
        if kept and src:
            text = 'Not renewed: %s. The newer version is made with %s, which the launcher does not have now.' % (
                ', '.join(kept), ' and '.join(self.M.C.NEED_TEXT.get(n, n) for n in lack))
            self.log(text)
            self.mgr.tell('note', text=text)
        out = {}
        for mod, v in done:
            own, sharp = self.sheet_files(mod, v), self.sharp(mod.id)
            for rel, (size, sha) in v['files'].items():
                better = sharp.get(rel, {}).get('from') == sha
                if rel not in own and not ((mod.officer or mod.choice) and not better and self.in_pack(rel, size)):
                    out[rel] = (mod.id, *self.picture(mod, v, rel, sharp))
            for rel, s in sharp.items():            # its converter made none, so no other file stands for this one
                if rel not in v['files'] and v['files'].get(s['bank'], (0, 0))[1] == s['of']:
                    out[rel] = (mod.id, self.built(mod.id, 'sharp', s['sha256']), s['size'], s['sha256'])
        out.update(self.shared(done, out))
        return out

    def sheet_files(self, mod, v):
        """The files of a build that go into the shared ones: the sheets, their hi-res versions, the skill trees, own effects."""
        out = {r for r in v['files'] if r == S.TREE or r in mod.sheets or mod.effects and r in E.FILES}
        for rel in mod.sheets:
            if rel in v['files']:
                out |= {p.file() for p in self.pages(self.built(mod.id, 'files', v['files'][rel][1]))} & set(v['files'])
        return out

    def shared(self, done, layered):
        """The menu sheets with the parts of every mod in `done` [(mod, variant)], the effects of the officers on top of
        `layered` (what the tables of the mods came to), and the skill trees: {rel: (SHARED, path, size, sha256)}. Putting a sheet together takes a while, so the last result is kept (mods_built\\_shared\\build.json)."""
        made, kept, record, told = {}, {}, self.built(SHARED, 'build.json'), False
        try:
            with open(record, encoding='utf-8') as f:
                kept = json.load(f)
        except (OSError, ValueError):
            pass
        os.makedirs(self.built(SHARED, 'files'), exist_ok=True)
        for rel in S.SHEETS:
            parts = [(m, v) for m, v in done if rel in v['files'] and rel in m.sheets]
            if not parts:
                continue
            clean, named = self.bank(rel), [(m, v, self.sharp(m.id)) for m, v in parts]
            big = [(p.file(), os.path.getsize(self.clean(p.file())) if self.clean(p.file()) else 0) for p in self.pages(clean)]
            key = digest([sha_of(clean), big, [sorted((r, self.picture(m, v, r, sharp)[2]) for r in self.sheet_files(m, v)) for m, v, sharp in named],
                          converter_digest(('../tools/manager/mgr_sheets.py',))])
            old = kept.get(rel, {})
            if old.get('key') != key or not self.intact(SHARED, old):
                self.log('putting %s together' % os.path.basename(rel))
                if not told:
                    told = True
                    self.mgr.tell('stage', phase='sheets', title='Menu pictures', larger=os.path.isdir(os.path.join(self.st.dir, 'taken_over')))
                old = {'key': key, 'files': self.make_sheet(rel, clean, parts, old if self.intact(SHARED, old) else None),
                       **({'sharp': old['sharp']} if 'sharp' in old else {})}
            made[rel] = old
        parts = [[self.built(m.id, 'files', v['files'][r][1]) for r in E.FILES] for m, v in done if m.effects]
        if parts:
            clean = [self.bank(r) for r in E.FILES]
            base = [layered[r][1] if r in layered else c for r, c in zip(E.FILES, clean)]
            key = digest([[sha_of(p) for p in base + clean], [[os.path.basename(p) for p in x] for x in parts],
                          converter_digest(('../tools/manager/mgr_effects.py',))])
            old = kept.get('effects', {})
            if old.get('key') != key or not self.intact(SHARED, old):
                self.log('putting the effects together')
                files = [[open(p, 'rb').read() for p in x] for x in [base, clean, *parts]]
                old = {'key': key, 'files': self.keep(E.compose(files[0], files[1], files[2:]))}
            made['effects'] = old
        rows = {m.officer: open(self.built(m.id, 'files', v['files'][S.TREE][1]), 'rb').read() for m, v in done if S.TREE in v['files']}
        if rows:
            now = None
            if os.path.isfile(self.disk(S.TREE)):
                with open(self.disk(S.TREE), 'rb') as f:
                    now = f.read()
            made[S.TREE] = {'files': self.keep({S.TREE: S.compose_tree(rows, now)})}
        with open(record + '.part', 'w', encoding='utf-8', newline='\n') as f:
            json.dump(made, f, indent=1, sort_keys=True)
        os.replace(record + '.part', record)
        used = {sha for one in made.values() for _size, sha in one['files'].values()}
        for f in os.listdir(self.built(SHARED, 'files')):
            if f not in used:
                os.remove(self.built(SHARED, 'files', f))
        return {rel: (SHARED, self.built(SHARED, 'files', sha), size, sha)
                for one in made.values() for rel, (size, sha) in one['files'].items()}

    def make_sheet(self, rel, clean, parts, before=None):
        """One menu sheet and its hi-res versions from the parts of the mods: {rel: [size, sha256]}. Where the install that was
        taken over, or the sheet as it was `before`, has a page in a larger version, what stays the same on it stays as large."""
        import battle_banners
        versions = [self.built(m.id, 'files', v['files'][rel][1]) for m, v in parts]
        bank, report = S.compose_bank(clean, versions)
        same = next((p for p in versions if S.unpack(p) == bank), None)     # packing it again would give the same file
        if same:
            with open(same, 'rb') as f:
                blob = f.read()
        else:
            blob = battle_banners.lzp_wrap(bank)
        pictures = [{r: self.picture(m, v, r, sharp)[0] for r in v['files'] if S.DDS_NAME.match(r)}
                    for m, v, sharp in [(m, v, self.sharp(m.id)) for m, v in parts]]
        out = self.keep({rel: blob, **S.compose_textures(report, self.clean, pictures)})
        by_hand = os.path.join(self.st.dir, 'taken_over', 'mods')
        for old in (lambda r: os.path.join(by_hand, *r.split('/')),
                    lambda r: self.built(SHARED, 'files', before['files'][r][1]) if before and r in before['files'] else ''):
            if not os.path.isfile(old(rel)):
                continue
            was = S.pages(S.unpack(old(rel)))
            for new, _mine, _got in report:
                name = new.file()
                if name not in out or new.i >= len(was) or not os.path.isfile(old(was[new.i].file())):
                    continue
                larger = S.keep_larger(new, self.built(SHARED, 'files', out[name][1]), was[new.i], old(was[new.i].file()))
                if larger:
                    out.update(self.keep({name: larger}))
        return out

    def keep(self, files):
        out = {}
        for rel, blob in files.items():
            sha = hashlib.sha256(blob).hexdigest()
            path = self.built(SHARED, 'files', sha)
            with open(path + '.part', 'wb') as f:
                f.write(blob)
            os.replace(path + '.part', path)
            out[rel] = [len(blob), sha]
        return out

    # -- through Real-ESRGAN on the player's own graphics card -----------------------------------------------
    def sharp(self, mid):
        """The pictures of a mod that went through Real-ESRGAN: {file: {bank, of: checksum of that bank, from: checksum of the file of the
        converter, or None, size, sha256}} (mods_built\\<id>\\sharp.json). They stand in for the converter's as long as those are the same."""
        try:
            with open(self.built(mid, 'sharp.json'), encoding='utf-8') as f:
                kept = json.load(f)
        except (OSError, ValueError):
            return {}
        return {rel: s for rel, s in kept.items() if os.path.isfile(self.built(mid, 'sharp', s['sha256'])) and
                os.path.getsize(self.built(mid, 'sharp', s['sha256'])) == s['size']}

    def picture(self, mod, v, rel, sharp):
        """(path, size, sha256) of a file of a build, or of what Real-ESRGAN made of it"""
        size, sha = v['files'][rel]
        s = sharp.get(rel)
        if s and s['from'] == sha:
            return self.built(mod.id, 'sharp', s['sha256']), s['size'], s['sha256']
        return self.built(mod.id, 'files', sha), size, sha

    def in_pack(self, rel, size):
        """A texture pack brought this larger picture. Its name is the checksum of the picture it is for, so it is the same one, and
        never a poorer version than what the converters draw. What went through Real-ESRGAN here goes before it."""
        name = re.search(r'(?:^|/)(textures/[^/]+\.dds)$', rel)
        path = name and self.clean(name.group(1))
        return bool(path) and os.path.getsize(path) >= size

    def pictures_left(self):
        """[(mod, build, {menu file: [(texture, larger file)]})] of the pictures of officers that are drawn from smaller ones, or have no
        larger version at all, and did not go through Real-ESRGAN yet (tools/upscale/officer_pictures.py)."""
        sys.path.append(os.path.join(self.M.TOOLS, 'upscale'))
        try:
            import officer_pictures as P
        finally:
            sys.path.pop()
        out, layer = [], {}
        for mod in [BY_ID[i] for i in self.on()]:
            v = self.variant(mod, layer)
            if not v:
                continue
            layer, sharp, todo = self.with_mod(layer, mod.id, v), self.sharp(mod.id), {}
            for bank in sorted(v['files']) if mod.officer or mod.choice else ():
                if not P.BANK.match(bank):
                    continue
                got = P.wanted(self.built(mod.id, 'files', v['files'][bank][1]), bank,
                               lambda r: self.built(mod.id, 'files', v['files'][r][1]) if r in v['files'] else None)
                for n, rel, *_more in got:
                    sha = v['files'].get(rel, (0, None))[1]
                    s = sharp.get(rel)
                    if not (s and s['from'] == sha and (sha or s['of'] == v['files'][bank][1])):
                        todo.setdefault(bank, []).append((n, rel))
            if todo:
                out.append((mod, v, todo))
        return out

    def sharpen_pictures(self):
        """The officer's picture on the loading screen, after a battle and beside messages: once through Real-ESRGAN each, whatever other
        officers are installed. Returns an exit code."""
        left, made = self.pictures_left(), 0
        if not left:
            return 0
        self.log('%d pictures of officers go through Real-ESRGAN' % sum(len(x) for _m, _v, todo in left for x in todo.values()))
        for at, (mod, v, todo) in enumerate(left):
            self.mgr.tell('stage', phase='pictures', title='Pictures of %s' % mod.title)
            work = os.path.join(self.st.dir, WORK_DIR, 'pictures')
            self.M.remove_tree(work)
            for rel in {*todo, *(r for x in todo.values() for _n, r in x)} & set(v['files']):
                dst = os.path.join(work, 'in', *rel.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(self.built(mod.id, 'files', v['files'][rel][1]), dst)
            rc = self.mgr.run_command([self.mgr.build_command()[0], '-I', '-B', os.path.join(self.M.TOOLS, 'upscale', 'officer_pictures.py'),
                                       os.path.join(work, 'in'), os.path.join(work, 'out'),
                                       *('%s:%d' % (bank, n) for bank, x in todo.items() for n, _rel in x)])
            kept = self.sharp(mod.id)
            for bank, rel in ((bank, rel) for bank, x in todo.items() for _n, rel in x):
                path = os.path.join(work, 'out', *rel.split('/'))
                if not os.path.isfile(path):
                    continue
                sha, size = sha_of(path), os.path.getsize(path)
                os.makedirs(self.built(mod.id, 'sharp'), exist_ok=True)
                os.replace(path, self.built(mod.id, 'sharp', sha))
                kept[rel] = {'bank': bank, 'of': v['files'][bank][1], 'from': v['files'].get(rel, (0, None))[1], 'size': size, 'sha256': sha}
                made += 1
            if kept:
                p = self.built(mod.id, 'sharp.json')
                with open(p + '.part', 'w', encoding='utf-8', newline='\n') as f:
                    json.dump(kept, f, indent=1, sort_keys=True)
                os.replace(p + '.part', p)
                for f in set(os.listdir(self.built(mod.id, 'sharp'))) - {s['sha256'] for s in kept.values()}:
                    os.remove(self.built(mod.id, 'sharp', f))
            self.M.remove_tree(work)
            self.mgr.progress('pictures', at + 1, len(left))
            if self.mgr.cancelled:
                return 3
            if rc:
                self.log('the pictures of %s could not be made. They stay as they are' % mod.title)
                break
        code = self.apply(self.on(), chosen=False) if made else 0
        return code or (1 if rc else 0)

    def portraits_left(self, one):
        """[(texture, place, checksum)] of the large portraits of added officers that did not go through Real-ESRGAN yet. one: the
        record of the sheet they are on; its 'sharp' has the checksums of those that did."""
        def cell(page, n):
            line, x, y = page.w // 4 * 16, n % 3 * 680, n // 3 * 512
            return zlib.crc32(b''.join(page.data[(y // 4 + r) * line + x * 4:][:680 * 4] for r in range(512 // 4)))

        def file(page):
            return self.built(SHARED, 'files', one['files'][page.file()][1])
        clean, by_hand = {p.i: p for p in self.pages(self.bank(PORTRAITS))}, os.path.join(self.st.dir, 'taken_over', 'mods')
        was = os.path.join(by_hand, *PORTRAITS.split('/'))      # an install made by hand may have them already
        good = {p.i: p for p in (self.pages(was) if os.path.isfile(was) else ()) for f in [os.path.join(by_hand, *p.file().split('/'))]
                if os.path.isfile(f) and S.dds_scale(f, p) == 4}
        out = []
        for page in self.pages(self.built(SHARED, 'files', one['files'][PORTRAITS][1])):
            if (page.name, page.w, page.h) != ('dxt5', 2048, 1024) or page.file() not in one['files']:
                continue
            large = S.dds_scale(file(page), page) == 4
            for n in range(6):
                now = cell(page, n)
                if now == (cell(clean[page.i], n) if page.i in clean else zlib.crc32(bytes(680 * 512))):
                    continue                        # nobody, or one of the game's own officers
                if not large or now not in one.get('sharp', ()) and not (page.i in good and cell(good[page.i], n) == now):
                    out.append((page.i, n, now))
        return out

    def sharpen(self):
        """The pictures of the added officers through Real-ESRGAN on the player's own graphics card: those of the loading screen, after a
        battle and beside messages, and the large portraits of the select screen at four times the size. It is the player's choice, who
        brings the two programs. No download can stand in for the portraits: one file holds up to six of them, so its name
        depends on which officers are installed. Returns an exit code."""
        gpu = self.M.I.check_gpu()
        if not gpu.ok:
            self.log('the pictures of the added officers stay as the converters draw them: ' + gpu.title)
            return 2
        if self.st.d.get('mods_busy') is not None or not self.on():
            self.log('no added officer is installed, or the last install was cut off: install them first')
            return 2
        code = self.sharpen_pictures()
        return code if code == 3 else self.sharpen_portraits() or code

    def sharpen_portraits(self):
        record, made = self.built(SHARED, 'build.json'), {}
        try:
            with open(record, encoding='utf-8') as f:
                made = json.load(f)
        except (OSError, ValueError):
            pass
        one, ent = made.get(PORTRAITS), self.st.d['mod_files'].get(PORTRAITS)
        if not one:
            return 0                            # only moveset sets of the game's own officers
        if not ent or one['files'][PORTRAITS][1] != ent['sha256'] or not self.intact(SHARED, one):
            self.log('the sheet with the large portraits is not the one of the last install: install the officers again')
            return 2
        left = self.portraits_left(one)
        if not left:
            self.log('nothing to do: every added officer whose portrait has a hi-res version has it at four times the size')
            return 0
        work, done = os.path.join(self.st.dir, WORK_DIR, 'portraits'), {}
        self.M.remove_tree(work)
        os.makedirs(work)
        try:
            self.log('%d large portraits go through Real-ESRGAN' % len(left))
            rc = self.mgr.run_command([self.mgr.build_command()[0], '-I', '-B', os.path.join(self.M.TOOLS, 'upscale', 'select_portraits.py'),
                                       os.path.join(self.game, 'mods'), work, '--stock', self.bank(PORTRAITS),
                                       '--places', ','.join('%d:%d' % x[:2] for x in left)])
            for page in self.pages(self.built(SHARED, 'files', one['files'][PORTRAITS][1])):
                path = os.path.join(work, *page.file().split('/'))
                if os.path.isfile(path) and S.dds_scale(path, page) == 4:
                    done[page.i] = page.file(), path
            if self.mgr.cancelled:
                return 3
            if rc or not done:
                self.log('the large portraits could not be made. They stay as they are')
                return 1
            self.mgr.before_writing()
            if self.mgr.cancelled:
                return 3
            for rel, path in done.values():
                with open(path, 'rb') as f:
                    one['files'].update(self.keep({rel: f.read()}))
            one['sharp'] = sorted({*one.get('sharp', ()), *(crc for i, _n, crc in left if i in done)})
            with open(record + '.part', 'w', encoding='utf-8', newline='\n') as f:
                json.dump(made, f, indent=1, sort_keys=True)
            os.replace(record + '.part', record)
            for rel, _path in done.values():
                size, sha = one['files'][rel]
                self.put(rel, SHARED, self.built(SHARED, 'files', sha), size, sha)
            self.st.save()
            self.log('done: %d large portraits' % sum(i in done for i, _n, _crc in left))
            return 0
        finally:
            self.M.remove_tree(work)

    def textures_for(self, mod, folder):
        """The folder with the hi-res textures the converters read. They take only pictures of exactly twice the size, so
        when a page of the mod's sheets has a larger one, they get a folder of links with a stand-in for it."""
        game = os.path.join(self.game, 'mods', 'textures')
        odd = {}
        for rel in mod.sheets + mod.pictures:
            for page in self.pages(self.bank(rel)):
                big = self.clean(page.file())
                if big and S.dds_scale(big, page) != 2:
                    odd[os.path.basename(page.file())] = (rel, page, big)
        if not odd:
            return game
        os.makedirs(folder)
        try:
            for name in os.listdir(game):
                if name not in odd:
                    os.link(os.path.join(game, name), os.path.join(folder, name))
        except OSError:                         # not NTFS: they are drawn without hi-res versions and enlarged
            return os.path.join(folder, 'none')
        for name, (rel, page, big) in odd.items():
            if rel != 'ui/charasel_e.lzp' or S.dds_scale(big, page) < 2:
                continue                        # the others lend a frame or letters, which an empty page cannot
            with open(big, 'rb') as f:
                head = bytearray(f.read(128))
            struct.pack_into('<3I', head, 12, 2 * page.h, 2 * page.w, 4 * len(page.data))
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(head + bytes(4 * len(page.data)))
        return folder

    def same_but_tables(self, mod):
        """A kept build that differs from a new one only in what the table steps make, or None."""
        sheets, looks = self.tables(mod.sheets, {}), self.looks(mod)
        return next((v for v in self.variants(mod.id).values() if mod.table_steps and v['sheets'] == sheets and
                     v['looks'] == looks and self.intact(mod.id, v)), None)

    def run_build(self, mod, layer, src, on_line=None):
        """Build `mod` on `layer` and keep the result. Returns the variant, or None."""
        work, here = os.path.join(self.st.dir, WORK_DIR), self.place(mod, layer)
        base, out = os.path.join(work, 'base_' + mod.id), os.path.join(work, 'out_' + mod.id)
        for d in (base, out, os.path.join(work, 'textures')):
            self.M.remove_tree(d)
        for d in (base, out):
            os.makedirs(d)
        takes = [(rel, layer.get(rel) or self.clean(rel)) for rel in mod.reads + mod.reads_if]
        takes += [(rel, self.clean(rel)) for rel in mod.sheets + (E.READS if mod.effects else ())]
        if mod.on:                              # with the hi-res pictures of the officer it is for
            takes += [(rel, path) for rel, path in layer.items() if rel.startswith('textures/') and S.DDS_NAME.match(rel)]
        for rel, path in takes:
            if path:
                dst = os.path.join(base, *rel.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(path, dst)
        same = self.same_but_tables(mod)
        if same and {b for b in mod.better if src.get(b)} - set(same.get('used', ())):
            same = None
        self.log('converting %s (%s)' % (mod.title, 'only its tables' if same else mod.time))
        self.mgr.tell('stage', phase='mod:' + mod.id, title=mod.title, tables=bool(same))
        argv = self.mgr.build_command() + [
            '--pc', self.game, '--work', work, '--out', out, '--components', mod.build,
            '--mod-base', base, '--mod-textures', os.path.join(base, 'textures') if mod.on else self.textures_for(mod, os.path.join(work, 'textures'))]
        for need, path in src.items():
            if need != 'ffmpeg':
                argv += [{'empires': '--empires-iso', 'ps2': '--ps2-iso'}.get(need, '--' + need), path]
        steps = mod.table_steps if same else [s.id for s in self.M.B.select([mod.build], None) if not s.id.startswith('base.')]
        argv += ['--force', ','.join(steps)]    # the same work folder serves every variant
        if same:
            argv += ['--steps', ','.join(('base.pc_mods', 'base.pc_bodies') + mod.table_steps)]
        if self.o.ffmpeg:
            argv += ['--ffmpeg', self.o.ffmpeg]
        skipped = []

        def line_seen(line):
            if line.startswith(('[skip]', '[todo]')):
                skipped.append(line)
            if on_line:
                on_line(line)
        rc = self.mgr.run_command(argv, line_seen)
        if self.mgr.cancelled:
            return None
        # the table steps alone need not make the file that marks a whole build (Orochi's make only effects)
        made = bool(same) and bool(os.listdir(out)) or all(os.path.isfile(os.path.join(out, *f.split('/')))
                                                           for f in mod.makes or (mod.mark or mod.sheets[0],))
        if rc or skipped or not made:
            log, keep = os.path.join(work, '.build_all', 'build.log'), os.path.join(self.st.dir, 'last_build_mods.log')
            if os.path.isfile(log):
                shutil.copyfile(log, keep)
            self.log('%s could not be converted. The log is %s' % (mod.title, keep))
            return None
        files = dict(same['files']) if same else {}
        os.makedirs(self.built(mod.id, 'files'), exist_ok=True)
        for dp, _dn, fn in os.walk(out):
            for f in fn:
                p = os.path.join(dp, f)
                sha = sha_of(p)
                files[os.path.relpath(p, out).replace('\\', '/')] = [os.path.getsize(p), sha]
                os.replace(p, self.built(mod.id, 'files', sha))         # kept under its hash: shared by the variants
        kept = self.variants(mod.id)
        kept[here] = {'files': files, 'sheets': self.tables(mod.sheets, {}), 'looks': self.looks(mod), 'used': sorted(src),
                      'built': time.strftime('%Y-%m-%d %H:%M:%S')}
        self.write_variants(mod.id, kept)
        return kept[here]

    def write_variants(self, mid, kept):
        p = self.built(mid, 'build.json')
        with open(p + '.part', 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'variants': kept}, f, indent=1, sort_keys=True)
        os.replace(p + '.part', p)

    def prune(self, mod):
        """Drop the builds on tables that are no longer there (the PS2 content was renewed) and their files."""
        kept = self.variants(mod.id)
        now = {self.place(mod, x) for x in self.layers_below(mod)}
        kept = {k: v for k, v in kept.items() if k in now}
        self.write_variants(mod.id, kept)
        used = {sha for v in kept.values() for _size, sha in v['files'].values()}
        for f in os.listdir(self.built(mod.id, 'files')):
            if f not in used:
                os.remove(self.built(mod.id, 'files', f))

    # -- the files in the game ------------------------------------------------------------------------------
    def note(self, rel, ent):
        self.st.note_mod(rel, ent)
        if ent is None:
            self.st.d['mod_files'].pop(rel, None)
        else:
            self.st.d['mod_files'][rel] = ent

    def put(self, rel, mid, src, size, sha):
        dst, ent = self.disk(rel), self.st.d['mod_files'].get(rel)
        if ent and ent['sha256'] == sha and os.path.isfile(dst) and sha_of(dst) == sha:
            if ent['mod'] != mid:
                self.note(rel, dict(ent, mod=mid))
            return False
        if os.path.isdir(dst):
            raise RuntimeError('%s is a folder in the game, where the mod puts a file' % dst)
        first = ent is None
        ent = {'base': os.path.exists(dst) if first else ent['base'], 'mod': mid, 'size': size, 'sha256': sha}
        self.note(rel, ent)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst + '.dw6part')
        if first and ent['base']:
            os.makedirs(os.path.dirname(self.base(rel)), exist_ok=True)
            os.replace(dst, self.base(rel))
        os.replace(dst + '.dw6part', dst)
        return True

    def take_back(self, rel):
        """The clean file again. Right after any interruption of put() too."""
        ent, dst = self.st.d['mod_files'][rel], self.disk(rel)
        if os.path.exists(dst + '.dw6part'):
            os.remove(dst + '.dw6part')
        if ent['base']:
            if os.path.exists(self.base(rel)):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(self.base(rel), dst)
            elif os.path.isfile(dst) and sha_of(dst) == ent['sha256']:
                self.log('WARNING: the clean copy of mods/%s is gone (%s): install the PS2 content again to get it '
                         'back' % (rel, self.base(rel)))
        elif os.path.exists(dst):
            os.remove(dst)
        self.note(rel, None)
        self.drop_empty(os.path.dirname(dst), self.game)
        self.drop_empty(os.path.dirname(self.base(rel)), self.st.dir)

    @staticmethod
    def drop_empty(folder, stop):
        """Remove folders left empty, up to `stop`. The mods folder's own subfolders come back when needed."""
        while len(folder) > len(stop) and os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
            folder = os.path.dirname(folder)

    def begin(self, ids):
        """Before the first change: note what is wanted, and undo what an interrupted run left behind."""
        if self.st.d.get('mods_busy') is not None and self.removable():
            self.log('the last install of the mods was cut off: putting the clean files back first')
            for rel in self.removable():
                self.take_back(rel)
        self.st.d['mods_busy'] = list(ids)
        self.st.save()

    def end(self, ids):
        now = time.strftime('%Y-%m-%d %H:%M:%S')
        self.st.d['mods'] = {i: self.st.d['mods'].get(i, now) for i in ids}
        self.st.d.pop('mods_busy', None)
        self.st.save()

    def compose(self, ids, files):
        """Make the mods folder hold exactly the clean files plus `files` (from prepare)."""
        self.begin(ids)
        for rel in sorted(set(self.removable()) - set(files)):
            self.take_back(rel)
        n = 0
        for i, rel in enumerate(sorted(files)):
            n += self.put(rel, *files[rel])
            self.mgr.progress('compose', i + 1, len(files))
        self.end(ids)
        return n

    # -- settings -------------------------------------------------------------------------------------------
    def set_key(self, mod, key, on):
        """One [Content] key. Its earlier value is remembered for a full uninstall."""
        value, rec = '1' if on else '0', self.M.ini_record_key(self.M.C.INI, CONTENT, key)
        before = self.M.ini_get(self.ini, CONTENT, key)
        if rec not in self.st.d['ini']:
            self.st.d['ini'][rec] = {'before': before, 'component': 'mod:' + mod.id}
            self.st.save()
        if before != value:
            self.M.ini_set(self.ini, CONTENT, key, value)
            self.log('%s: [%s] %s=%s' % (self.M.C.INI, CONTENT, key, value))

    def switch(self, ids, on):
        """on: switch `ids` on. Else: switch every other mod off. Off comes before the files go, on after they are
        there, so the game never looks for files that are missing."""
        for mod in MODS:
            if mod.choice and not on and mod.id not in ids and not self.foreign(mod):
                self.drop_choice(mod)
            if not mod.switch or (mod.id in ids) != on:
                continue
            if on or (self.M.ini_get(self.ini, CONTENT, mod.switch) == '1' and not self.foreign(mod)):
                self.set_key(mod, mod.switch, on)

    def drop_choice(self, mod):
        """The officer fights as in the original game again when the player had chosen the set that goes."""
        if self.M.ini_get(self.ini, MOVESETS, mod.choice[0]) == mod.choice[1]:
            self.M.ini_set(self.ini, MOVESETS, mod.choice[0], None)
            self.log('%s: [%s] %s: the original moves again' % (self.M.C.INI, MOVESETS, mod.choice[0]))

    # -- the jobs -------------------------------------------------------------------------------------------
    def apply(self, ids, options=None, src=None, on_line=None, chosen=True):
        """Install exactly the mods `ids`, on top of what is installed. options: {key: bool} to change. The player's
        files are only touched when everything is ready. chosen False: a mod that was on already keeps its switch,
        which the player may have turned off in the game's menu. Returns an exit code; self.failed has the mods left out."""
        ids, was = [m.id for m in MODS if m.id in ids], self.on()
        if not ids and not was and not self.removable():
            return 0
        try:
            files = self.prepare(ids, src or {}, on_line)
        except (OSError, RuntimeError, ValueError, struct.error) as ex:
            self.log('converting stopped: %s: %s' % (type(ex).__name__, ex))
            files = None
        try:
            if (self.mgr.cancelled or files is None) and self.st.d.get('mods_busy') and not self.removable():
                kept = os.path.isdir(os.path.join(self.st.dir, 'taken_over'))
                text = 'The added officers are out of the game until this is finished. Start it again, and it goes on from there%s.' % (
                    ', or put your earlier install back on the page Uninstall' if kept else '')
                self.log(text)
                self.mgr.tell('note', text=text)
            if self.mgr.cancelled:
                self.log('cancelled; the mods in the game folder were not changed')
                return 3
            if files is None:
                self.log('the mods in the game folder were not changed')
                return 1
            ids = [i for i in ids if i not in self.failed]
            self.mgr.before_writing()
            if self.mgr.cancelled:
                return 3
            self.mgr.tell('stage', phase='compose', title='Copying into the game')
            self.switch(ids, False)
            self.compose(ids, files)
            for key, value in (options or {}).items():
                if OPTIONS[key].id in ids:
                    self.set_key(OPTIONS[key], key, value)
            self.switch(ids if chosen else [i for i in ids if i not in was], True)
            for mod in (BY_ID[i] for i in ids if i not in was):
                for key in mod.turns_on:
                    self.set_key(mod, key, True)
                if mod.choice:
                    self.mgr.tell('note', text='%s is installed. Choose it on the page Movesets.' % mod.title)
            self.check_station()
        except (OSError, RuntimeError) as ex:
            self.log('stopped: %s: %s' % (type(ex).__name__, ex))
            self.give_up()
            return 1
        finally:
            if not self.o.keep_work:
                self.M.remove_tree(os.path.join(self.st.dir, WORK_DIR))
        for mod in MODS:
            if mod.id in ids or mod.id in was:
                extra = [t for k, t, _d in mod.options if self.option(k)] if mod.id in ids else []
                self.log('%s: %s%s' % (mod.title, 'on' if mod.id in ids else 'off', ' (%s)' % ', '.join(extra) if extra else ''))
        return 1 if [i for i in self.failed if not BY_ID[i].optional] else 0

    def check_station(self):
        """The game shows the pictures of the PS2 battles only with a ui/station_e.lzp of a size it knows, and says nothing
        about it (src/game/ps2content.cpp)."""
        path = self.disk(S.STATION)
        if self.M.ini_get(self.ini, CONTENT, 'ps2_content') != '3' or not os.path.isfile(path):
            return True
        size = len(S.unpack(path))
        if size in S.STATION_SIZES:
            return True
        self.log('WARNING: ui/station_e.lzp has an unexpected size (%d): the pictures of the PS2 battles do not show' % size)
        self.mgr.tell('note', text='The pictures of the PS2 battles do not show: a menu sheet has an unexpected size.')
        return False

    def give_up(self):
        """A file could not be written (a full disk, the game still running): back to the clean files."""
        try:
            self.switch([], False)
            for rel in self.removable():
                self.take_back(rel)
            self.end([])
            self.log('the mods are switched off and the clean files are back. Close the game, make sure the disk is '
                     'not full, and apply again')
        except OSError as ex:
            self.log('the clean files could not all be put back (%s). Close the game and apply again: that repairs it' % ex)

    def suspend(self):
        """The clean files, for as long as the components are being changed. The wish list stays on record, so a
        run that is cut off here is finished by the next one. Returns it."""
        ids = self.on()
        if ids or self.removable():
            self.begin(ids)
            for rel in self.removable():
                self.take_back(rel)
            self.st.save()
        return ids

    def resume(self, ids, checks=None, src=None, on_line=None, options=None, chosen=False):
        """Put `ids` back after suspend(). A mod that no longer fits is switched off. checks, src: as why_not() and
        prepare() take them."""
        keep, no = [], {}
        for mod in [m for m in MODS if m.id in ids]:
            why = self.why_not(mod, checks or {}, keep)
            if why:
                self.log('%s is switched off: %s' % (mod.title, why))
                no[mod.id] = why
            else:
                keep.append(mod.id)
        got = self.apply(keep, options, src, on_line, chosen=chosen)
        if got and self.st.d.get('mods_busy') is not None:      # could not be built: leave the clean files
            self.switch([], False)
            self.end([])
        self.failed = {**no, **self.failed}
        return got or (1 if [i for i in no if not BY_ID[i].optional] else 0)

    def drop(self, ids):
        """Forget the kept builds of these mods."""
        for i in ids:
            self.M.remove_tree(self.built(i))

    def forget(self):
        """A full uninstall: the clean files are back already; drop the built files and the records."""
        if S.TREE in self.st.d['mod_files']:
            self.take_back(S.TREE)
        for mod in MODS:
            if mod.choice and not os.path.isfile(self.disk(mod.mark)):
                self.drop_choice(mod)
        for d in (BUILT_DIR, WORK_DIR, BASE_DIR):
            self.M.remove_tree(os.path.join(self.st.dir, d))
        log = os.path.join(self.st.dir, 'last_build_mods.log')
        if os.path.isfile(log):
            os.remove(log)
        for k in ('mods', 'mod_files', 'mods_busy'):
            self.st.d.pop(k, None)
        for k, v in list(self.st.d['ini'].items()):
            if v['component'].startswith('mod:'):
                name, sec, key = self.M.split_record_key(k)
                if os.path.exists(self.ini):
                    self.M.ini_set(self.ini, sec, key, v['before'])
                del self.st.d['ini'][k]
        if os.path.exists(self.st.path):
            self.st.save()

    def lines(self):
        """For `status`."""
        out = []
        for mod in MODS:
            if mod.id in self.on():
                files = [e for e in self.st.d['mod_files'].values() if e['mod'] == mod.id]
                opts = [t for k, t, _d in mod.options if self.option(k)]
                out.append('  mod %-12s %5d files %9.1f MB, %d of them in place of a clean one%s' % (
                    mod.id, len(files), sum(e['size'] for e in files) / 2 ** 20, sum(1 for e in files if e['base']),
                    '; ' + ', '.join(opts) if opts else ''))
        if self.st.d.get('mods_busy') is not None:
            out.append('  the last install of the mods was cut off: apply them again')
        return out
