"""The Mods tab: guest characters on top of an installed overhaul (docs/installer_pipeline.md section 9).

A mod changes files everybody uses (the bullet table, the effect bank, menu sheets), so it is never copied over
them for good. The files as they are without any mod are kept in <game>\\dw6overhaul_install\\mods_base\\, each mod's
built files in ...\\mods_built\\<id>\\, and what lies in the game's mods folder is always put together from the two:

    for every file: the version of the last mod in MODS order that is on, else the clean one

Each mod is built (tools/build_all.py, components mod_*) on the clean files plus the mods before it, and once more for
every other choice of those (build.json: 'variants', by the tables they were made from). The built files are kept when
a mod is switched off, so ticking and unticking what was installed once never needs the disc again.

install.json: 'mods' {id: when}, 'mod_files' {file under mods: {base, mod, size, sha256}} (base: the kept clean copy,
or None when there was no such file), 'mods_busy' [ids] while files are being changed. Every change of a file is
written to the journal first, so an install that was cut off can always be taken back.
Standard library only.
"""
import hashlib
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_inputs as I  # noqa: E402

BASE_DIR, BUILT_DIR, WORK_DIR = 'mods_base', 'mods_built', 'work_mods'      # under <game>\dw6overhaul_install
_ACTION = 'action/unit/motion/BulletData.bin', 'action/weapon/model/WeaponData.bin', 'action/weapon/model/WeaponModelData.bin'
_EFFECTS = 'effect/effg1e.bin', 'effect/effg1eidx.bin', 'effect/effg1t.bin', 'effect/effg1tidx.bin'


class Mod:
    def __init__(self, mid, title, desc, build, mark, reads, reads_if=(), sheets=(), table_steps=(), needs=('empires',),
                 switch=None, options=(), time=''):
        self.id, self.title, self.desc, self.time = mid, title, desc, time
        self.build = build              # build_all component
        self.mark = mark                # a file only this mod installs
        self.reads = tuple(reads)       # tables under mods\ it changes or reads; the PS2 content installs these
        self.reads_if = tuple(reads_if)     # the same, used when they are there
        self.sheets = tuple(sheets)     # menu sheets it draws into; no mod before it may change these
        self.table_steps = tuple(table_steps)       # the only build steps that read the tables
        self.needs = tuple(needs)
        self.switch = switch            # its [Content] key in dw6overhaul.ini
        self.options = tuple(options)   # [(key in [Content], title, description)], all off by default


# In layer order: a later mod is built on the files of the ones before it.
MODS = [
    Mod('six_effects', 'Empires effects',
        'For the six PS2 characters (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying): their attack effects '
        'from Dynasty Warriors 6: Empires. The PC game does not have some of them, so the PS2 content uses the closest '
        'ones it has. This changes Yue Ying\'s bolts, Zhang He\'s whirlwind and the waves of Ma Chao and Taishi Ci; '
        'nothing changes for Cao Pi and Ling Tong. Independent of Meng Huo.',
        'mod_effects', 'effect/effg1t.bin', (_ACTION[0], 'effect/efffix.bin'), _EFFECTS, time='under a minute'),
    Mod('menghuo', 'Meng Huo',
        'The Nanman king from Dynasty Warriors 6: Empires as a playable officer, with his own body, two outfits, '
        'stone pillar, moveset, skill tree, pictures and English voice. His progress is kept in save_guests.dat, '
        'next to your save, also while he is switched off.',
        'mod_menghuo', 'guests/menghuo/body.g1m', _ACTION + ('effect/efffix.bin',),
        _EFFECTS, ('ui/station_e.lzp', 'ui/charasel_e.lzp', 'ui/name_e.lzp'), ('menghuo.kit',), ('empires', 'ffmpeg'),
        switch='menghuo', time='a few minutes', options=[
            ('menghuo_level50', 'Start at level 50',
             'He is level 50 with all 49 skills, which also opens his second outfit. What he has earned himself is '
             'kept: untick this and it is back.'),
            ('menghuo_unlock_in_battle', 'Unlock him in battle',
             'He is earned in Musou mode, in the Battle of Han Zhong on the Shu side, with the target "Take West Fort '
             'and Northeast Fort in 15 min." Without this he can be chosen right away. Once you have him he stays.')]),
]
BY_ID = {m.id: m for m in MODS}
OPTIONS = {key: m for m in MODS for key, _t, _d in m.options}
CONTENT = 'Content'


def sha_of(path):
    return I.sha256_file(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def converter_digest():
    """Changes when a new version of the overhaul brings other converters."""
    h = hashlib.sha256()
    for d in ('ps3', 'ui', 'g1t', 'linkdata', 'audio', 'anim'):
        folder = os.path.join(I.TOOLS, d)
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            if f.endswith(('.py', '.txt')):
                h.update(('%s/%s\n' % (d, f)).encode())
                with open(os.path.join(folder, f), 'rb') as src:
                    h.update(src.read())
    return h.hexdigest()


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

    def variant(self, mod, layer):
        """The kept build that fits on `layer`, or None."""
        v = self.variants(mod.id).get(self.tables(mod.reads + mod.reads_if, layer))
        return v if v and v['sheets'] == self.tables(mod.sheets, {}) and self.intact(mod.id, v) else None

    def with_mod(self, layer, mid, v):
        return {**layer, **{rel: self.built(mid, 'files', sha) for rel, (_size, sha) in v['files'].items()}}

    def layers_below(self, mod):
        """Every choice of the built mods before `mod`: what it can be put on without a disc."""
        out = [{}]
        for m in MODS[:MODS.index(mod)]:
            out += [self.with_mod(x, m.id, v) for x, v in [(x, self.variant(m, x)) for x in out] if v]
        return out

    def looks(self):
        """What only its look depends on: the installed hi-res textures (his menu pictures are drawn into them)
        and the converters."""
        out, folder = [], os.path.join(self.game, 'mods', 'textures')
        if os.path.isdir(folder):
            with os.scandir(folder) as it:
                for e in it:
                    ent = self.st.d['mod_files'].get('textures/' + e.name)
                    if ent is None:
                        out.append((e.name, e.stat().st_size))
                    elif ent['base']:
                        out.append((e.name, os.path.getsize(self.clean('textures/' + e.name))))
        return digest([sorted(out), converter_digest()])

    def intact(self, mid, v):
        return all(os.path.isfile(p) and os.path.getsize(p) == size and sha_of(p) == sha for p, size, sha in
                   ((self.built(mid, 'files', sha), size, sha) for size, sha in v['files'].values()))

    def foreign(self, mod):
        """His files are there, but not from this installer."""
        return mod.id not in self.on() and self.clean(mod.mark) is not None

    def no_overhaul(self):
        """Why the game folder has no overhaul the mods can go on, or None."""
        try:
            with open(os.path.join(self.game, 'dinput8.dll'), 'rb') as f:
                dll = f.read()
        except OSError:
            dll = b''
        if b'menghuo_level50' in dll:
            return None
        return ('the overhaul is not installed in this game folder yet: install it first, with the PS2 content' if b'ps2_content' not in dll else
                'the overhaul in the game folder is an older version: install this one first')

    def why_not(self, mod, disc=None, ffmpeg=None, coming=()):
        """What keeps the mod from being installed now, in plain words, or None. coming: the components installed
        in the same run. disc / ffmpeg: their checks (None = not given)."""
        if self.foreign(mod):
            return ('its files are already in this game folder, but this installer did not put them there. It cannot '
                    'remove or renew them, so it leaves them alone')
        if 'core' not in coming and self.no_overhaul():
            return self.no_overhaul()
        if 'ps2_content' not in coming:
            if any(self.clean(rel) is None for rel in mod.reads) or self.M.ini_get(self.ini, CONTENT, 'ps2_content') != '3':
                return 'needs the PS2 content: install "PS2 content" first'
        if ('ps2_content' in coming and self.variants(mod.id)) or any(self.variant(mod, x) for x in self.layers_below(mod)):
            return None                         # built before: no disc needed
        if 'empires' in mod.needs:
            if disc is None:
                return 'needs your Dynasty Warriors 6: Empires disc for the PS3 (BLES-00540)'
            if not disc.ok:
                return 'the PS3 disc cannot be used: ' + disc.title
        if 'ffmpeg' in mod.needs and ffmpeg is not None and not ffmpeg.ok:
            return 'needs ffmpeg: ' + ffmpeg.title
        return None

    # -- build ----------------------------------------------------------------------------------------------
    def prepare(self, ids, disc, on_line=None):
        """Have every mod's files ready in mods_built. The game's mods folder is not touched. Returns
        {file: (mod id, built file, size, sha256)}, or None when something is missing or failed."""
        layer, out, looks = {}, {}, self.looks() if ids else None
        disc = disc.info['source'] if disc and disc.ok else None
        self.M.remove_tree(os.path.join(self.st.dir, WORK_DIR))     # steps of a run that was cut off had other files
        for mod in [m for m in MODS if m.id in ids]:
            v = self.variant(mod, layer)
            if v and v['looks'] != looks and not disc:
                self.log('%s: the hi-res textures or the converters changed since it was built. Its earlier files are '
                         'used; to renew them, give the PS3 disc and apply again' % mod.title)
            elif not v or v['looks'] != looks:
                if not disc:
                    self.log('%s: the files it builds on are not the same as last time, so it has to be converted '
                             'again. That needs the PS3 disc' % mod.title)
                    return None
                v = self.run_build(mod, layer, looks, disc, on_line)
                if not v:
                    return None
            if disc:            # and for the other choices of the mods before it: they can be unticked later
                for other in self.layers_below(mod):
                    w = self.variant(mod, other)
                    if (not w or w['looks'] != looks) and not self.run_build(mod, other, looks, disc, on_line):
                        return None
            layer = self.with_mod(layer, mod.id, v)
            for rel, (size, sha) in v['files'].items():
                out[rel] = (mod.id, layer[rel], size, sha)
            self.prune(mod)
        if disc:                # a mod that is off, but was built: its tables for the choices that are new now
            for mod in [m for m in MODS if m.id not in ids and self.variants(m.id)]:
                for other in self.layers_below(mod):
                    if not self.variant(mod, other) and self.same_but_tables(mod, looks) and \
                            not self.run_build(mod, other, looks, disc, on_line):
                        return None
        return out

    def same_but_tables(self, mod, looks):
        """A kept build that differs from a new one only in what the table steps make, or None."""
        sheets = self.tables(mod.sheets, {})
        return next((v for v in self.variants(mod.id).values() if mod.table_steps and v['sheets'] == sheets and
                     v['looks'] == looks and self.intact(mod.id, v)), None)

    def run_build(self, mod, layer, looks, disc, on_line=None):
        """Build `mod` on `layer` and keep the result. Returns the variant, or None."""
        work, here = os.path.join(self.st.dir, WORK_DIR), self.tables(mod.reads + mod.reads_if, layer)
        base, out = os.path.join(work, 'base_' + mod.id), os.path.join(work, 'out_' + mod.id)
        for d in (base, out):
            self.M.remove_tree(d)
            os.makedirs(d)
        for rel in mod.reads + mod.reads_if + mod.sheets:
            src = layer.get(rel) or self.clean(rel)
            if src:
                dst = os.path.join(base, *rel.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
        sheets, kept, same = self.tables(mod.sheets, {}), self.variants(mod.id), self.same_but_tables(mod, looks)
        self.log('converting %s (%s)' % (mod.title, 'only its tables' if same else mod.time))
        argv = self.mgr.build_command() + [
            '--pc', self.game, '--work', work, '--out', out, '--components', mod.build, '--empires-iso', disc,
            '--mod-base', base, '--mod-textures', os.path.join(self.game, 'mods', 'textures')]
        if same:
            argv += ['--steps', ','.join(('base.pc_mods',) + mod.table_steps), '--force', ','.join(mod.table_steps)]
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
        if rc or skipped or not os.path.isfile(os.path.join(out, *mod.mark.split('/'))):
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
        kept[here] = {'files': files, 'sheets': sheets, 'looks': looks, 'built': time.strftime('%Y-%m-%d %H:%M:%S')}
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
        now = {self.tables(mod.reads + mod.reads_if, x) for x in self.layers_below(mod)}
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
        if self.st.d.get('mods_busy') is not None and self.st.d['mod_files']:
            self.log('the last install of the mods was cut off: putting the clean files back first')
            for rel in sorted(self.st.d['mod_files']):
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
        for rel in sorted(set(self.st.d['mod_files']) - set(files)):
            self.take_back(rel)
        n = 0
        for i, rel in enumerate(sorted(files)):
            n += self.put(rel, *files[rel])
            self.mgr.progress('mods', i + 1, len(files))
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
            if not mod.switch or (mod.id in ids) != on:
                continue
            if on or (self.M.ini_get(self.ini, CONTENT, mod.switch) == '1' and not self.foreign(mod)):
                self.set_key(mod, mod.switch, on)

    # -- the jobs -------------------------------------------------------------------------------------------
    def apply(self, ids, options=None, disc=None, on_line=None, chosen=True):
        """Install exactly the mods `ids`, on top of what is installed. options: {key: bool} to change. The player's
        files are only touched when everything is ready. chosen False: a mod that was on already keeps its switch,
        which the player may have turned off in the game's menu. Returns an exit code."""
        ids, was = [m.id for m in MODS if m.id in ids], self.on()
        if not ids and not was and not self.st.d['mod_files']:
            self.log('no mods are on')
            return 0
        try:
            files = self.prepare(ids, disc, on_line)
        except (OSError, RuntimeError) as ex:
            self.log('converting stopped: %s: %s' % (type(ex).__name__, ex))
            files = None
        try:
            if self.mgr.cancelled:
                self.log('cancelled; the mods in the game folder were not changed')
                return 3
            if files is None:
                self.log('the mods in the game folder were not changed')
                return 1
            self.switch(ids, False)
            self.compose(ids, files)
            for key, value in (options or {}).items():
                if OPTIONS[key].id in ids:
                    self.set_key(OPTIONS[key], key, value)
            self.switch(ids if chosen else [i for i in ids if i not in was], True)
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
        return 0

    def give_up(self):
        """A file could not be written (a full disk, the game still running): back to the clean files."""
        try:
            self.switch([], False)
            for rel in sorted(self.st.d['mod_files']):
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
        if ids or self.st.d['mod_files']:
            self.begin(ids)
            for rel in sorted(self.st.d['mod_files']):
                self.take_back(rel)
            self.st.save()
        return ids

    def resume(self, ids, disc=None, on_line=None, options=None):
        """Put `ids` back after suspend(). A mod that no longer fits is switched off."""
        rc, keep = 0, []
        for mod in [m for m in MODS if m.id in ids]:
            why = self.why_not(mod, disc)
            if why:
                self.log('%s is switched off: %s' % (mod.title, why))
                rc = 1
            else:
                keep.append(mod.id)
        got = self.apply(keep, options, disc, on_line, chosen=False)
        if got and self.st.d.get('mods_busy') is not None:      # could not be built: leave the clean files
            self.switch([], False)
            self.end([])
        return got or rc

    def forget(self):
        """A full uninstall: the clean files are back already; drop the built files and the records."""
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
