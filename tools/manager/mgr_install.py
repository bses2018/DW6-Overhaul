"""Install / uninstall for the DW6 Overhaul manager (the command line and the launcher's jobs both use this).

Install:
  1. build:  tools/build_all.py runs in a subprocess with the build_all components of the chosen manager
             components, --out = the STAGING mods folder, --work = the WORK folder. The game folder is not touched
             while the converters run. A failed build stops here (nothing copied) unless partial=True.
             When the texture pack is installed in the same run and holds every file of build_all's ui.art (the
             hi-res PS2 art; checked against the pack's own checksums first), build_all gets --pack-art and does
             not build the CPU variants the pack replaces anyway. Those pack files are marked as standing for the
             PS2 content: uninstalling only the pack leaves them in place, handed to the PS2 content.
  2. copy:   into the game folder, in this order: the binaries (dinput8.dll, the HDR add-on), the staged files
             of the chosen components, then the texture pack (so a pack's hi-res files win). Before a file that
             the manager has not installed itself is replaced, the original is moved to
             <game>\\dw6overhaul_install\\backup\\. A CPU-built 'gpu'-class file (build_all.CLASS_RULES) never replaces an
             existing file unless that file came from an earlier build of this manager or the GPU component is
             chosen: it would downgrade hi-res art from a pack or a GPU run.
  3. patch:  the Large Address Aware flag of DW6_WIN.exe (backup DW6_WIN.exe.pre-laa.bak) and the
             dw6overhaul.ini keys of the chosen components (their earlier values are recorded).
  4. mods:   the added officers and the other mods (mgr_mods.py) change files the components install. They are taken off
             before step 2 and put back on after step 3, on whatever the components are now.
  A component that is installed already is not made again when another one is installed, unless it was asked for by name or
  a new version of the overhaul makes other files for it (Component.rev). One that cannot be built is left out with
  everything that needs it; the others are installed.
  Everything is recorded in <game>\\dw6overhaul_install\\install.json (saved as it goes). Re-installing keeps the
  first backup of each file, so the originals are never overwritten by the overhaul's own files.
Uninstall (all, or some components): removes the files the manager added, moves the backups back, restores
the ini keys and clears the LAA flag it set. Saves (all five of save*.dat, SAVES below) and the game's own files are never
touched otherwise. A full uninstall also deletes the work and staging folders (keep_work=True keeps them): the
default ones under <game>\\dw6overhaul_install\\, and ones chosen elsewhere only when the manager created them.

The work folder (<game>\\dw6overhaul_install\\work, 10+ GB with the PS2 parts) and the staging folder
(<game>\\dw6overhaul_install\\staging\\mods) sit in the game folder next to the record, outside mods\\ (the DLL scans
only <game>\\mods, src/game/loose_files.cpp). Standard library only.
"""
import fnmatch
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
for _p in (HERE, TOOLS):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import build_all as B            # noqa: E402
import mgr_adopt                 # noqa: E402
import mgr_components as C       # noqa: E402
import mgr_inputs as I           # noqa: E402
import mgr_mods                  # noqa: E402
import mgr_pack as P             # noqa: E402

STATE_DIR = 'dw6overhaul_install'
HD_DIR = 'work_hd'          # of mgr_hd.py
STATE = 'install.json'
LAA_BAK = 'DW6_WIN.exe.pre-laa.bak'
BINARIES = {    # game-folder file -> (component, candidate sources relative to the release / checkout)
    'dinput8.dll': ('core', ['bin/dinput8.dll', 'build/x86/src/Release/dinput8.dll']),
    'renodx-dynastywarriors6.addon32': ('hdr', ['bin/renodx-dynastywarriors6.addon32',
                                                'build/dist/renodx-dynastywarriors6.addon32']),
}
# The save set belongs together; save_guests2.dat (officers from number 50 on, Tadakatsu first) may not exist yet
SAVES = ('save.dat', 'save_ps2.dat', 'save_guests.dat', 'save_guests2.dat', 'save_outfits.dat')
NEVER_TOUCH = {*SAVES, 'dw6_win.exe', 'linkdata_uk.idx', 'linkdata_uk.bin'}
# The launcher's settings: next to it (the release folder), not in the user profile
SETTINGS = os.path.join(REPO, 'manager-settings.json')


OTHER_GAMES = 'dw8', 'wo3u', 'woz', 'wo2', 'strikeforce'     # only for outfits and added officers; checked by mgr_games.py
WORK_DIR = 'work'                   # <game>\dw6overhaul_install\work: the converters' work folder
STAGING_DIR = 'staging'             # <game>\dw6overhaul_install\staging\mods: the built mods folder
OWNED_MARK = '.dw6overhaul-folder'  # put in a work / staging folder of the player's choosing that the manager created,
#                                     so that a full uninstall may delete it (never a folder that existed before)


def pack_art_files():
    """The mods-relative files build_all's ui.art installs (camp, stsel, chara, narration chara, btl25-29): what the
    texture pack's ps2art group must hold for --pack-art."""
    return [dst for s in B.steps() if s.id == 'ui.art' for _src, dst in s.install]


def default_paths(game):
    """(work, staging) for a game folder: both under <game>\\dw6overhaul_install\\, next to the uninstall record and
    outside mods\\ (the DLL scans only <game>\\mods, src/game/loose_files.cpp). None, None without a game folder."""
    if not game:
        return None, None
    root = os.path.join(os.path.abspath(game), STATE_DIR)
    return os.path.join(root, WORK_DIR), os.path.join(root, STAGING_DIR, 'mods')


class Options:
    """Everything an install needs; the CLI and the GUI fill it in. work / staging default to the game folder's
    dw6overhaul_install\\ (default_paths)."""

    def __init__(self, game=None, ps2=None, x360=None, jp=None, pack=None, ffmpeg=None, work=None, staging=None,
                 bin_dir=None, components=None, partial=False, force_replace=False, skip_build=False, keep_work=False,
                 jp_ps2=None, empires=None, mods=None, mod_options=None, again=False, **games):
        self.game, self.ps2, self.x360, self.jp, self.pack, self.ffmpeg = game, ps2, x360, jp, pack, ffmpeg
        self.jp_ps2 = jp_ps2        # the Japanese PS2 disc: the Japanese voices without jp, else their PS2-only lines
        self.empires = empires      # the PS3 disc of Dynasty Warriors 6: Empires, for the mods
        self.mods = mods            # ids of mgr_mods to have on after this run; None = leave them as they are
        self.mod_options = mod_options or {}        # {key in [Content]: bool} to change
        self.again = again          # make everything that is chosen again, also what is installed
        for name in OTHER_GAMES:
            setattr(self, name, games.pop(name, None))
        if games:
            raise TypeError('unknown options: %s' % ', '.join(games))
        dw, ds = default_paths(game)
        self.work = work or dw
        self.staging = staging or ds
        self.keep_work = keep_work
        self.bin_dir = bin_dir
        self.components = components
        self.partial, self.force_replace, self.skip_build = partial, force_replace, skip_build


def find_binary(name, bin_dir=None):
    """The built file: bin_dir/<name>, else <release>/bin/<name>, else the build tree of a checkout."""
    if bin_dir and os.path.isfile(os.path.join(bin_dir, name)):
        return os.path.join(bin_dir, name)
    for c in BINARIES[name][1]:
        p = os.path.join(REPO, *c.split('/'))
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------------------------------------- inputs -> have
class Inputs:
    """The checked inputs and what they make possible."""

    def __init__(self, o):
        self.pc = I.check_pc(o.game)
        self.ps2 = I.check_ps2(o.ps2) if o.ps2 else None
        self.x360 = I.check_x360(o.x360) if o.x360 else None
        self.jp = I.check_jp(o.jp) if o.jp else None
        self.jp_ps2 = I.check_jp_ps2(o.jp_ps2) if getattr(o, 'jp_ps2', None) else None
        self.empires = I.check_empires(o.empires) if getattr(o, 'empires', None) else None
        self.ffmpeg = I.check_ffmpeg(o.ffmpeg)
        self.gpu = I.check_gpu()
        self.fonts = I.check_fonts()
        self.pack, self.pack_parts, self.pack_error = None, [], None
        if o.pack:
            try:
                self.pack_parts = P.open_pack(o.pack)
                self.pack = P.summary(self.pack_parts)
            except P.PackError as ex:
                self.pack_error = str(ex)
        self.bin = find_binary('dinput8.dll', o.bin_dir)
        self.addon = find_binary('renodx-dynastywarriors6.addon32', o.bin_dir)
        import mgr_games
        self.checks = {'pc': self.pc, 'ps2': self.ps2, 'x360': self.x360, 'jp': self.jp, 'jp_ps2': self.jp_ps2,
                       'empires': self.empires, 'ffmpeg': self.ffmpeg}         # None: not given
        self.checks.update({g: mgr_games.check(g, getattr(o, g)) if getattr(o, g, None) else None for g in OTHER_GAMES})

    def sources(self):
        """{game or ffmpeg: path} of what can be used, as the converters take it"""
        return {k: c.info.get('source') or c.path or c.title for k, c in self.checks.items() if c and c.ok}

    def have(self):
        return {**self.have_games(), **self.have_looks()}

    def have_looks(self):
        """The outfits that can come from more than one game (build_all.LOOKS)"""
        def ok(game):
            return bool(self.checks[game] and self.checks[game].ok)
        wo3u = self.checks['wo3u'].info.get('looks', ()) if ok('wo3u') else ()
        packs = [p.lower() for p in self.checks['dw8'].info.get('packs', ())] if ok('dw8') else ()
        return {**{x + '_any': x in wo3u or x in packs for x in ('dw3', 'dw4', 'dw5')}, 'dw7_any': 'dw7' in wo3u or ok('dw8'),
                'evolved_any': 'evolved' in wo3u or ok('strikeforce')}

    def have_games(self):
        ps2 = bool(self.ps2 and self.ps2.ok)
        return {'pc': self.pc.ok, 'ps2': ps2, 'ps2mov': ps2 and bool(self.ps2.info.get('movies_ok')),
                'x360': bool(self.x360 and self.x360.ok), 'jp': bool(self.jp and self.jp.ok),
                'jp_ps2': bool(self.jp_ps2 and self.jp_ps2.ok),
                # voice_jp: the Japanese PC release, or the Japanese PS2 disc alone (its clips are converted: ffmpeg)
                'jp_any': bool(self.jp and self.jp.ok) or bool(self.jp_ps2 and self.jp_ps2.ok and self.ffmpeg.ok),
                'ffmpeg': self.ffmpeg.ok, 'gpu': False, 'pack': bool(self.pack), 'bin': bool(self.bin),
                'addon': bool(self.addon), 'wo3u_bgm': bool(self.checks['wo3u'] and self.checks['wo3u'].ok and self.checks['wo3u'].info.get('music')),
                **{g: bool(self.checks[g] and self.checks[g].ok) for g in OTHER_GAMES}}

    def lines(self):
        out = []
        for c in (self.pc, self.ps2, self.x360, self.jp, self.jp_ps2, self.empires, *(self.checks[g] for g in OTHER_GAMES),
                  self.ffmpeg, self.gpu if self.gpu.info.get('dw6tex') else None, self.fonts):     # the GPU run: for developers
            if c is not None:
                out += c.lines()
        if self.pack:
            out.append('Texture pack: OK   %(title)s %(version)s: %(parts)d part(s), %(files)d files, '
                       '%(ps2_files)d made from PS2 data, %(bytes)d bytes' % self.pack)
        elif self.pack_error:
            out.append('Texture pack: NO   ' + self.pack_error)
        out.append('Overhaul DLL: %s' % (self.bin or 'NOT FOUND (bin\\dinput8.dll or build\\x86\\src\\Release)'))
        out.append('HDR add-on: %s' % (self.addon or 'NOT FOUND (bin\\ or build\\dist)'))
        if self.pc.ok:
            out.append('ReShade: %s' % ('OK   d3d9.dll in the game folder' if self.pc.info.get('reshade_present') else
                                        'NO   not in the game folder: the HDR add-on needs ReShade with full add-on '
                                        'support (Direct3D 9), from %s. The game runs without it, in SDR.'
                                        % I.RESHADE_URL))
        return out


# ---------------------------------------------------------------------------------------------- state file
class State:
    def __init__(self, game):
        self.game = game
        self.dir = os.path.join(game, STATE_DIR)
        self.path = os.path.join(self.dir, STATE)
        self.journal = os.path.join(self.dir, 'install.journal')
        self.d = {'format': 1, 'tool': 'tools/manager', 'components': {}, 'files': {}, 'ini': {}, 'laa': None}
        if os.path.exists(self.path):
            with open(self.path, encoding='utf-8') as f:
                self.d.update(json.load(f))
        if os.path.exists(self.journal):       # entries recorded after the last save (the run stopped early)
            with open(self.journal, encoding='utf-8') as f:
                for line in f:
                    try:
                        j = json.loads(line)
                    except ValueError:
                        continue                 # a line cut off by the crash
                    if 'mod_rel' in j:           # a file of the Mods tab (mgr_mods.py); ent None: taken back
                        files = self.d.setdefault('mod_files', {})
                        if j['ent'] is None:
                            files.pop(j['mod_rel'], None)
                        else:
                            files[j['mod_rel']] = j['ent']
                        continue
                    self.d['files'][j['rel']] = j['ent']
        self._dirty = 0

    def note(self, rel, ent):
        """Append one entry to the journal at once (cheap): used whenever a file was moved to a backup or layer."""
        self._append({'rel': rel, 'ent': ent})

    def note_mod(self, rel, ent):
        self._append({'mod_rel': rel, 'ent': ent})

    def _append(self, line):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.journal, 'a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(line, sort_keys=True) + '\n')
            f.flush()
            os.fsync(f.fileno())

    def save(self, force=True):
        self._dirty += 1
        if not force and self._dirty < 200:
            return
        os.makedirs(self.dir, exist_ok=True)
        self.d['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
        tmp = self.path + '.part'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(self.d, f, indent=1, sort_keys=True)
        os.replace(tmp, self.path)
        if os.path.exists(self.journal):
            os.remove(self.journal)
        self._dirty = 0

    def backup_path(self, rel):
        return os.path.join(self.dir, 'backup', *rel.split('/'))


# ---------------------------------------------------------------------------------------------- ini
def ini_record_key(name, sec, key):
    return '%s/%s' % (sec, key) if name == C.INI else '%s|%s/%s' % (name, sec, key)


def split_record_key(k):
    name, _, rest = k.rpartition('|')
    sec, key = rest.split('/', 1)
    return name or C.INI, sec, key


def ini_get(path, section, key):
    if not os.path.exists(path):
        return None
    sec = None
    for line in open(path, encoding='utf-8', errors='replace'):
        s = line.strip()
        if s.startswith('[') and s.endswith(']'):
            sec = s[1:-1]
        elif sec == section and '=' in s and s.split('=', 1)[0].strip() == key:
            return s.split('=', 1)[1].strip()
    return None


def ini_set(path, section, key, value):
    """Set (value None: remove) one key, keeping every other line and the file's line ending."""
    text = open(path, encoding='utf-8', errors='replace', newline='').read() if os.path.exists(path) else ''
    nl = '\r\n' if '\r\n' in text else '\n'
    kv = '%s=%s' % (key, value)
    out, sec, found = [], None, False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('[') and s.endswith(']'):
            if sec == section and not found and value is not None:
                out.append(kv)          # the section ends here without the key: add it at its end
                found = True
            sec = s[1:-1]
            out.append(line)
        elif sec == section and '=' in s and s.split('=', 1)[0].strip() == key:
            if value is not None and not found:
                out.append(kv)
            found = True
        else:
            out.append(line)
    if not found and value is not None:
        out += ([] if sec == section else ['[%s]' % section]) + [kv]
    if value is None:       # a section left with no keys (one the manager added) goes too
        keep, i = [], 0
        while i < len(out):
            s = out[i].strip()
            if s == '[%s]' % section:
                j = i + 1
                while j < len(out) and not out[j].strip():
                    j += 1
                if j == len(out) or out[j].strip().startswith('['):
                    i = j
                    continue
            keep.append(out[i])
            i += 1
        out = keep
        if not ''.join(out).strip():
            if os.path.exists(path):
                os.remove(path)         # nothing but what the installer had put there
            return
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(nl.join(out) + nl)


# ---------------------------------------------------------------------------------------------- LAA flag
def set_laa(exe, on):
    h = I.pe_header(exe)
    if not h:
        raise RuntimeError('%s is not a PE file' % exe)
    pe, _ts, chars = h
    new = (chars | I.IMAGE_FILE_LARGE_ADDRESS_AWARE) if on else (chars & ~I.IMAGE_FILE_LARGE_ADDRESS_AWARE)
    if new != chars:
        with open(exe, 'r+b') as f:
            f.seek(pe + 22)
            f.write(new.to_bytes(2, 'little'))
    return new != chars


# ---------------------------------------------------------------------------------------------- work folders
def is_under(path, parent):
    p, q = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(parent))
    return p.startswith(q.rstrip(os.sep) + os.sep)


def is_link(path):
    """A symbolic link, a directory junction or any other reparse point (build_all --extracted makes junctions in
    a work folder): never entered, only removed as a link."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    import stat
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)   # REPARSE_POINT


def _entries(path):
    """[(path, is a real folder)] of a folder, links and junctions counted as files."""
    with os.scandir(path) as it:
        return [(e.path, e.is_dir(follow_symlinks=False) and not is_link(e.path)) for e in it]


def folder_size(path):
    """(bytes, files) under path, not following links or junctions."""
    total = n = 0
    stack = [path] if os.path.isdir(path) and not is_link(path) else []
    while stack:
        for q, is_dir in _entries(stack.pop()):
            if is_dir:
                stack.append(q)
            else:
                try:
                    total += os.lstat(q).st_size
                    n += 1
                except OSError:
                    pass
    return total, n


def remove_tree(path):
    """Delete a folder. A link or junction inside is removed as a link: its target is never entered. Read-only
    files are made writable first."""
    import stat
    if not os.path.isdir(path) or is_link(path):
        return
    for q, is_dir in _entries(path):
        if is_dir:
            remove_tree(q)
        elif os.path.isdir(q):          # a junction or a link to a folder: remove the link only
            os.rmdir(q)
        else:
            try:
                os.remove(q)
            except PermissionError:
                os.chmod(q, stat.S_IWRITE)
                os.remove(q)
    os.rmdir(path)


def background_flags():
    """For converters: no window, and below normal priority, or lower when this program itself runs lower."""
    if os.name != 'nt':
        return 0
    import ctypes
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetPriorityClass.argtypes = [ctypes.c_void_p]
    idle = kernel.GetPriorityClass(-1) == subprocess.IDLE_PRIORITY_CLASS
    return subprocess.CREATE_NO_WINDOW | (0 if idle else subprocess.BELOW_NORMAL_PRIORITY_CLASS)


def gb(n):
    return '%.1f GB' % (n / 1e9) if n >= 1e8 else '%.0f MB' % (n / 1e6)


# ---------------------------------------------------------------------------------------------- the manager
class Cancelled(Exception):
    pass


class Manager:
    def __init__(self, opts, log=print):
        self.o = opts
        self.log = log
        self.proc = None
        self.cancelled = False
        self.tell = lambda event, **values: None    # for mgr_jobs.py: 'plan' (components, mods), 'less' (phase), 'stage' (phase, title),
        #                                 'progress' (phase, done, total), 'note' (text), 'wait' (text), 'left_out' (id, why)
        self.build_these = []       # the mods that will have to be converted, for the plan
        self.renew = None           # the mods of an install made by hand that this run makes anew (mgr_adopt.py)
        self.short = False          # and of the PS2 content only the files they share

    def progress(self, phase, done, total):
        if done == total or done % 25 == 0:
            self.tell('progress', phase=phase, done=done, total=total)

    def before_writing(self):
        """Waits until the game is closed: Windows does not let anyone change the files of a running program."""
        exe, told = os.path.join(self.o.game, 'DW6_WIN.exe'), False
        while not self.cancelled:
            try:
                with open(exe, 'r+b'):
                    return
            except PermissionError:
                if not told:
                    self.log('the game is running, or its folder cannot be written to: waiting until it is closed')
                    self.tell('wait', text='Close the game: its files are about to be changed.')
                told = True
                time.sleep(1)

    # -- selection ------------------------------------------------------------------------------------------
    def inputs(self):
        return Inputs(self.o)

    def selection(self, inp=None):
        inp = inp or self.inputs()
        have = inp.have()
        ids = list(self.o.components if self.o.components is not None else C.defaults(have))
        asked = set(ids) if self.o.components is not None else set()
        # The Japanese bank holds the PS2-only lines only when it is built on the PS2 English bank. With
        # Voices = Japanese, a bank without them leaves those lines silent (the voice id bound follows the
        # Japanese bank, voice_bank.cpp), so the two are kept in step with what is already installed.
        inst = self.installed()
        self.jp_notes = []
        # what is there and stays as it is: installed by this version (or without its game now), and not asked for
        kept = set() if self.o.again else {c for c in inst if c in C.BY_ID and c not in asked and C.BY_ID[c].build and (
            inst[c] >= C.BY_ID[c].rev or C.missing_needs(C.BY_ID[c], have))}
        if 'ps2_voices' in ids and 'voice_jp' in inst and 'voice_jp' not in ids:
            if have.get('jp_any'):
                ids.append('voice_jp')
                self.jp_notes.append('the installed Japanese voices are rebuilt with the PS2 lines')
            else:
                self.jp_notes.append('the installed Japanese voices do not get the PS2 lines without the Japanese '
                                     'PC release or the Japanese PS2 disc: with Voices = Japanese those lines stay '
                                     'silent until Japanese voices are installed again')
        if {'ps2_voices', 'voice_jp'} & set(ids):       # the one bank is made on top of the other
            kept -= {'ps2_voices', 'voice_jp'}
        self.kept = kept
        sel, bad = C.resolve(ids, have, kept)
        if 'voice_jp' in ids and 'ps2_voices' in inst and 'ps2_voices' not in ids:
            sel2, bad2 = C.resolve(ids + ['ps2_voices'], have, kept)
            if any(c in bad2 and c not in bad for c in sel2):
                bad['voice_jp'] = ('the PS2 voices are installed, so the Japanese bank is rebuilt with their lines: '
                                   'give the PS2 disc and ffmpeg too')
            else:
                sel, bad = sel2, bad2
                self.jp_notes.append('the PS2 voices are installed: the Japanese bank is built with their lines')
        self.have = have
        if 'voice_jp' in sel and 'voice_jp' not in bad:
            if not have.get('jp'):
                self.jp_notes.append('the Japanese voices are all converted from the Japanese PS2 disc (no Japanese PC '
                                     'release given): the original game\'s lines%s. The PC release sounds clearer (the '
                                     'PS2 voices are 22 kHz): give it too, if you have it, for the original game\'s '
                                     'lines' % (' and the PS2-only lines' if C.jp_on_ps2(sel) else ''))
            elif C.jp_on_ps2(sel) and have.get('jp_ps2'):
                self.jp_notes.append('the PS2-only lines of the Japanese voices are taken from the Japanese PS2 disc, '
                                     'the original game\'s lines from the Japanese PC release')
            elif C.jp_on_ps2(sel):
                self.jp_notes.append('the PS2-only lines of the Japanese voices are in English (give the Japanese PS2 '
                                     'disc, Shin Sangoku Musou 5 Special, for them in Japanese)')
            elif have.get('jp_ps2'):
                self.jp_notes.append('the Japanese PS2 disc is used only for battle shouts the Japanese PC release '
                                     'does not have: the lines come from the PC release, and without the PS2 voices the '
                                     'Japanese bank has no PS2 lines')
            if not have.get('jp'):
                self.jp_notes.append('the battle shouts and grunts come from the Japanese PS2 disc: 680 of 755; some '
                                     'sounds of the generic officers and soldiers are not on it and stay English')
        return sel, bad, inp

    def jp_ps2_have(self):
        """{'jp': bool, 'jp_ps2': bool} for C.build_components: from the last selection(), else the inputs are
        checked now."""
        have = getattr(self, 'have', None)
        if have is None:
            have = {'jp': bool(self.o.jp) and I.check_jp(self.o.jp).ok,
                    'jp_ps2': bool(self.o.jp_ps2) and I.check_jp_ps2(self.o.jp_ps2).ok}
        return {'jp': bool(have.get('jp')), 'jp_ps2': bool(have.get('jp_ps2'))}

    def installed(self):
        """{component: rev} recorded in the game folder's install.json (empty when there is none)."""
        g = self.o.game
        if not g or not os.path.isfile(os.path.join(g, STATE_DIR, STATE)):
            return {}
        try:
            return {k: v.get('rev', 0) for k, v in State(g).d['components'].items()}
        except (OSError, ValueError):
            return {}

    def build_command(self):
        py = sys.executable
        if os.path.basename(py).lower() == 'pythonw.exe' and os.path.isfile(os.path.join(os.path.dirname(py), 'python.exe')):
            py = os.path.join(os.path.dirname(py), 'python.exe')      # the build needs stdout
        return [py, '-u', '-I', '-X', 'utf8', os.path.join(TOOLS, 'build_all.py')]

    def with_own(self):
        """An install made by hand that was taken over: the first job that has to do with officers makes all of them anew, and the
        files of the PS2 content they are drawn into (mgr_adopt.py)."""
        st = State(self.o.game)
        own, comps, mods = st.d.get('own'), self.o.components, self.o.mods
        if not own or self.renew is not None or not (mods or comps is None or 'ps2_content' in comps):
            return
        self.renew = own['mods']
        self.o.mods = [x.id for x in mgr_mods.MODS if x.id in {*(mods or ()), *self.renew}]
        if comps is not None:
            self.o.components = [*comps, *({'ps2_content'} - set(comps))]
        new = st.d['components'].get('ps2_content', {}).get('rev') == C.BY_ID['ps2_content'].rev
        self.short = not self.o.again and (new or comps is not None and 'ps2_content' not in comps)

    def steps_of(self, sel):
        """The build steps for the components `sel`."""
        if not self.short or 'ps2_content' not in sel:
            comps = C.build_components(sel, self.jp_ps2_have())
            return [s.id for s in B.select(comps, None)] if comps else []
        by, table = {s.id: s for s in B.steps()}, B.installed_by()
        rest = C.build_components([c for c in sel if c != 'ps2_content'], self.jp_ps2_have())
        want, todo = {s.id for s in B.select(rest, None)} if rest else set(), [B.step_of(rel, table) for rel in B.MOD_SHARED]
        while todo:
            step = todo.pop()
            if step in by and step not in want:
                want.add(step)
                todo += by[step].deps
        return [s for s in by if s in want]

    def build_argv(self, sel, plan=False):
        comps = C.build_components(sel, self.jp_ps2_have())
        if not comps:
            return None
        o = self.o
        argv = self.build_command() + ['--pc', o.game, '--out', o.staging, '--work', o.work, '--components', ','.join(comps)]
        jp_pc = {'voice_jp', 'voice_jp_pc', 'voice_jp_ps2', 'se_jp', 'se_jp_pc'} & set(comps)
        jp_ps2 = {'voice_jp_ps2', 'voice_jp_ps2only', 'voice_jp_ps2only_pc', 'se_jp', 'se_jp_ps2'} & set(comps)
        for flag, v in (('--ps2-iso', o.ps2), ('--x360-iso', o.x360), ('--jp-voices', o.jp if jp_pc else None),
                        ('--ffmpeg', o.ffmpeg), ('--jp-ps2', o.jp_ps2 if jp_ps2 else None),
                        ('--wo3u', o.wo3u), ('--dw8', o.dw8), ('--strikeforce', getattr(self, 'src', {}).get('strikeforce') or o.strikeforce)):
            if v:
                argv += [flag, v]
        if getattr(self, 'use_pack_art', False) and not plan:
            argv.append('--pack-art')
        if self.short and 'ps2_content' in sel:
            argv += ['--steps', ','.join(self.steps_of(sel))]
        if plan:
            argv.append('--plan')
        return argv

    def pack_art(self, sel, inp):
        """True when build_all may skip ui.art (--pack-art): the texture pack is installed after this build with
        the PS2 files allowed (as _copy decides), and it holds every file ui.art installs, each one matching the
        pack's size and sha256 (read now, so a damaged download builds the CPU art instead). Only .zip and folder
        parts are read this way; a .7z part would have to be unpacked first, so with one the CPU art is built."""
        if 'textures_pack' not in sel or 'ps2_content' not in sel or not inp.pack_parts:
            return False
        if not inp.have().get('ps2'):
            return False
        want = set(pack_art_files())
        where = {}
        for part in inp.pack_parts:           # a later part's copy of a file wins in _copy: the same here
            for f in part.files:
                rel = P.safe_rel(f['path'])
                if rel in want:
                    where[rel] = (part, f)
        if set(where) != want:
            return False
        for rel, (part, f) in sorted(where.items()):
            if part.kind not in ('zip', 'dir'):
                return False
            try:
                h, n = hashlib.sha256(), 0
                with part.open(rel) as src:
                    for b in iter(lambda: src.read(1 << 20), b''):
                        h.update(b)
                        n += len(b)
            except (P.PackError, OSError, zipfile.BadZipFile):
                return False
            if n != f['size'] or h.hexdigest() != f['sha256']:
                return False
        return True

    def art_there(self, sel):
        """True when _put would keep the hi-res art of an install that was taken over: every file is there as tested."""
        if 'ps2_content' not in sel or self.o.force_replace:
            return False
        files, tested = State(self.o.game).d['files'], B.read_manifest()
        for rel in pack_art_files():
            path = os.path.join(self.o.game, 'mods', *rel.split('/'))
            if files.get('mods/' + rel, {}).get('source') != 'adopted' or not os.path.isfile(path) or \
                    I.sha256_file(path) != tested.get(rel, {}).get('sha256'):
                return False
        return True

    def build_env(self):
        e = dict(os.environ)
        tex, esr = I.gpu_tools()
        if tex:
            e['DW6TEX'] = tex
        if esr:
            e['DW6_ESRGAN'] = esr
        return e

    def step_count(self, sel):
        comps = C.build_components(sel, self.jp_ps2_have())
        return len(B.select(comps, None)) if comps else 0

    def mod_step_count(self, ids):
        return len(B.select([mgr_mods.BY_ID[i].build for i in ids], None)) if ids else 0

    # -- build ----------------------------------------------------------------------------------------------
    def make_folder(self, path):
        """Create a work / staging folder. One the manager creates outside dw6overhaul_install\\ gets OWNED_MARK, so a
        full uninstall may delete it; a folder that already existed is never marked."""
        if os.path.isdir(path):
            return
        os.makedirs(path)
        if not self.o.game or not is_under(path, os.path.join(self.o.game, STATE_DIR)):
            open(os.path.join(path, OWNED_MARK), 'w').close()

    def run_build(self, sel, plan=False, on_line=None):
        """Run build_all. Returns (exit code, [failed step ids]). build_all also exits 1 when its verify pass
        finds missing or different files without any failed step (a skipped step, another font version);
        only failed steps stop an install. A plan creates no folder."""
        argv = self.build_argv(sel, plan=plan)
        self.failed_steps = []
        if not argv:
            return 0
        if not self.o.work or not self.o.staging:
            self.log('no work / staging folder: choose the game folder first')
            return 2
        if not plan:
            self.make_folder(self.o.work)
            self.make_folder(self.o.staging)
        return self.run_command(argv, on_line)

    def run_command(self, argv, on_line=None):
        self.failed_steps = []
        if self.cancelled:
            return 3
        self.log('$ ' + ' '.join('"%s"' % a if ' ' in a else a for a in argv[1:]))
        self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     env=self.build_env(), cwd=REPO, encoding='utf-8', errors='replace',
                                     creationflags=background_flags())
        if self.cancelled:              # between the check above and here
            self.cancel()
        for line in self.proc.stdout:
            line = line.rstrip('\n')
            if line.startswith('failed steps: '):
                self.failed_steps = [x.strip() for x in line[len('failed steps: '):].split(',') if x.strip()]
            self.log(line)
            if on_line:
                on_line(line)
        rc = self.proc.wait()
        self.proc = None
        return rc

    def cancel(self):
        """Stop the build and every converter / ffmpeg it started (the whole process tree)."""
        self.cancelled = True
        p = self.proc
        if p and p.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            else:
                p.terminate()

    # -- copy -----------------------------------------------------------------------------------------------
    def staged_files(self, sel):
        """[(rel under mods, abs source, component)] in STAGING for the chosen components."""
        out = []
        if not os.path.isdir(self.o.staging):
            return out
        table = B.installed_by()
        comp_of_step = {s.id: s.comp for s in B.steps()}
        for dp, dn, fn in os.walk(self.o.staging):
            dn.sort()
            for f in sorted(fn):
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, self.o.staging).replace('\\', '/')
                if f.endswith('.part') or f == OWNED_MARK or any(fnmatch.fnmatch(rel, g) for g in B.IGNORE):
                    continue
                step = B.step_of(rel, table)
                comp = C.BUILD_TO_COMPONENT.get(comp_of_step.get(step))
                if comp in sel:
                    out.append((rel, p, comp))
        return out

    def _put(self, st, rel_game, write, comp, source, size, ident, gpu_rule=False):
        """Install one file at <game>/rel_game. write(tmp_path) produces it. Returns 'new'|'replaced'|'same'|'kept'."""
        game = self.o.game
        if rel_game.lower() in NEVER_TOUCH:
            raise RuntimeError('refusing to write %s' % rel_game)
        dst = os.path.join(game, *rel_game.split('/'))
        if os.path.isdir(dst):
            raise RuntimeError('%s is a folder in the game, where the overhaul puts a file' % rel_game)
        ent = st.d['files'].get(rel_game)
        if ent and ent.get('ident') == ident and os.path.exists(dst) and os.path.getsize(dst) == size:
            return 'same'
        if gpu_rule and os.path.exists(dst) and not self.o.force_replace:
            if not ent or ent.get('source') != 'build':
                return 'kept'
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + '.dw6part'
        write(tmp)
        moved = False
        if ent is not None and ent.get('component') != comp and 'under' not in ent and os.path.exists(dst):
            # another component's file (e.g. a CPU build under a pack's hi-res file): keep it one layer down,
            # so uninstalling only the upper component brings it back
            lay = os.path.join(st.dir, 'layers', *rel_game.split('/'))
            os.makedirs(os.path.dirname(lay), exist_ok=True)
            if os.path.exists(lay):
                os.remove(lay)
            shutil.move(dst, lay)
            moved = True
            ent['under'] = {k: ent.get(k) for k in ('component', 'source', 'size', 'ident')}
            ent['under']['file'] = os.path.relpath(lay, st.dir).replace('\\', '/')
        if ent is None:
            backup = None
            if os.path.exists(dst):
                backup = st.backup_path(rel_game)
                os.makedirs(os.path.dirname(backup), exist_ok=True)
                if os.path.exists(backup):
                    os.remove(backup)
                shutil.move(dst, backup)
                moved = True
                backup = os.path.relpath(backup, st.dir).replace('\\', '/')
            ent = {'backup': backup}
            res = 'replaced' if backup else 'new'
        else:
            res = 'replaced'
        ent.update(component=comp, source=source, size=size, ident=ident)
        st.d['files'][rel_game] = ent
        # a backup or a layer just moved a file out of the game: record it before anything else happens, so a
        # crash cannot lose the original or make the next install back up the overhaul's own file instead
        if moved:
            st.note(rel_game, ent)
        os.replace(tmp, dst)
        st.save(force=False)
        return res

    def copy_into_game(self, sel, inp):
        st = State(self.o.game)
        counts = {}
        # remembered, so that a full uninstall can delete them (work_folders)
        st.d.setdefault('folders', {}).update({k: os.path.abspath(v) for k, v in (('work', self.o.work),
                                                                                  ('staging', self.o.staging)) if v})
        try:
            self._copy(st, sel, inp, counts)
        finally:
            st.save()           # also when a copy fails (disk full, a locked file): the record must survive
        return st, counts

    def _copy(self, st, sel, inp, counts):

        def tally(r):
            counts[r] = counts.get(r, 0) + 1
        # 1. binaries
        for name, (comp, _c) in BINARIES.items():
            if comp not in sel:
                continue
            src = find_binary(name, self.o.bin_dir)
            if not src:
                self.log('  %s: not found in the release, skipped' % name)
                continue
            s = os.stat(src)
            tally(self._put(st, name, lambda t, src=src: shutil.copyfile(src, t), comp, 'bin', s.st_size,
                            '%d:%d' % (s.st_size, s.st_mtime_ns)))
        # 2. staged build output
        staged = self.staged_files(sel)
        self.log('copying %d built files into the game folder' % len(staged))
        for i, (rel, src, comp) in enumerate(staged):
            if self.cancelled:
                raise Cancelled()
            s = os.stat(src)
            r = self._put(st, 'mods/' + rel, lambda t, src=src: shutil.copyfile(src, t), comp, 'build', s.st_size,
                          '%d:%d' % (s.st_size, s.st_mtime_ns), gpu_rule=B.file_class(rel) == 'gpu')
            tally(r)
            if r == 'kept':
                self.log('  kept the existing hi-res %s (a CPU build would replace it)' % rel)
            if i % 500 == 499:
                self.log('  %d / %d' % (i + 1, len(staged)))
            self.progress('copy', i + 1, len(staged))
        # 3. texture pack
        if 'textures_pack' in sel and inp.pack_parts:
            allow_ps2 = 'ps2_content' in st.d['components'] or ('ps2_content' in sel and inp.have()['ps2'])
            art = set(pack_art_files())
            for part in inp.pack_parts:
                part.prepare(self.o.work, self.log)
                n_skip = 0
                self.log('installing %s: %d files' % (part.label, len(part.files)))
                for k, f in enumerate(part.files):
                    if self.cancelled:
                        raise Cancelled()
                    self.progress('pack', k + 1, len(part.files))
                    if f.get('ps2') and not allow_ps2:
                        n_skip += 1
                        continue
                    rel = P.safe_rel(f['path'])
                    ent = st.d['files'].get('mods/' + rel)
                    if ent and ent['component'] == 'textures_gpu' and os.path.exists(os.path.join(self.o.game, 'mods', *rel.split('/'))):
                        tally('kept')           # made on this PC from the same picture (mgr_hd.py)
                        continue
                    if ent and ent['component'] == 'textures_pack' and rel.endswith('.dds') and ent.get('size', 0) > f['size'] and \
                            os.path.exists(os.path.join(self.o.game, 'mods', *rel.split('/'))):
                        tally('kept')           # an add-on to the pack brought it larger: whichever of the two goes in first
                        continue

                    def write(t, part=part, f=f, rel=rel):
                        with part.open(rel) as src:
                            P.copy_checked(src, t, f['size'], f['sha256'])
                    try:
                        tally(self._put(st, 'mods/' + rel, write, 'textures_pack', 'pack:' + str(part.manifest.get('pack')),
                                        f['size'], 'sha256:' + f['sha256']))
                    except P.PackError as ex:
                        tally('damaged')
                        self.log('  %s: %s' % (rel, ex))
                        continue
                    ent = st.d['files'].get('mods/' + rel)
                    if (getattr(self, 'use_pack_art', False) and rel in art and ent and ent['component'] == 'textures_pack'
                            and 'under' not in ent):
                        ent['stands_for'] = 'ps2_content'     # no CPU build under it (--pack-art): see uninstall
                part.cleanup()
                if n_skip:
                    self.log('  %d files made from PS2 data skipped (they need a valid PS2 disc and the PS2 content)' % n_skip)

    # -- patches --------------------------------------------------------------------------------------------
    def patch(self, st, sel):
        game = self.o.game
        exe = os.path.join(game, 'DW6_WIN.exe')
        if 'laa' in sel and st.d.get('laa') is None:
            h = I.pe_header(exe)
            if h and h[2] & I.IMAGE_FILE_LARGE_ADDRESS_AWARE:
                st.d['laa'] = {'set_by_manager': False}
                self.log('Large Address Aware: already set (left as it is on uninstall)')
            else:
                bak = os.path.join(game, LAA_BAK)
                made = False
                if not os.path.exists(bak):
                    shutil.copyfile(exe, bak)
                    made = True
                set_laa(exe, True)
                st.d['laa'] = {'set_by_manager': True, 'backup_made': made}
                self.log('Large Address Aware: set (backup %s)' % LAA_BAK)
        for cid in sel:
            for name, sec, key, val in C.ini_entries(cid):
                ini = os.path.join(game, name)
                if name != C.INI and not os.path.exists(ini) and not (
                        name == 'ReShade.ini' and os.path.isfile(os.path.join(game, 'd3d9.dll'))):
                    continue                    # another program's file: changed when present; ReShade.ini is also
                    #                             written when ReShade is installed but has not run yet (it reads it)
                k = ini_record_key(name, sec, key)
                if k not in st.d['ini']:
                    st.d['ini'][k] = {'before': ini_get(ini, sec, key), 'component': cid}
                if ini_get(ini, sec, key) != val:
                    ini_set(ini, sec, key, val)
                    self.log('%s: [%s] %s=%s' % (name, sec, key, val))
        now = time.strftime('%Y-%m-%d %H:%M:%S')
        for cid in sel:
            old = st.d['components'].get(cid, {}) if self.short and cid == 'ps2_content' else {}        # most of it stays as it was
            st.d['components'][cid] = {'installed': now, 'rev': old.get('rev', C.BY_ID[cid].rev)}
        st.save()

    # -- install --------------------------------------------------------------------------------------------
    def left_out(self, failed):
        """{component: why} for the failed build steps: theirs, and what needs them."""
        comp = {s.id: C.BUILD_TO_COMPONENT.get(s.comp) for s in B.steps()}
        out = {comp[f]: 'it could not be made (step %s)' % f for f in reversed(failed) if comp.get(f)}
        for cid in list(out):
            for d in C.dependents(cid):
                out.setdefault(d, 'it needs "%s", which could not be made' % C.BY_ID[cid].title)
        return out

    def install(self, on_line=None):
        """The chosen components, then the mods. Exit codes: 0 done, 1 not everything (self.no: {id: why}), 2 nothing to begin
        with, 3 cancelled."""
        self.no = {}
        self.with_own()
        sel, bad, inp = self.selection()
        self.src = inp.sources()
        for line in inp.lines():
            self.log(line)
        if not inp.pc.ok:
            self.log('stopped: the PC game folder is not usable')
            self.no['core'] = inp.pc.title
            return 2
        there = mgr_mods.Mods(self).on()        # those that are on already are put back as they are, whatever is missing now
        why = self.mods_blocked([i for i in self.o.mods or [] if i not in there], inp, [*sel, *(self.o.mods or [])])
        if bad or why:          # before the long build, not after it
            self.no = {**bad, **why}
            for cid, text in self.no.items():
                self.log('cannot install %s: %s' % ((C.BY_ID.get(cid) or mgr_mods.BY_ID[cid]).title, text))
                self.tell('left_out', id=cid, why=text)
            self.log('stopped: nothing was changed. Leave those out or provide what they need')
            return 2
        work = [c for c in sel if c not in self.kept]
        if self.o.components == [] and 'core' in self.installed():
            work = []               # only mods
        if 'ps2_content' in work and 'textures_pack' in self.installed() and 'textures_pack' not in work and inp.pack:
            work.append('textures_pack')        # its textures of the PS2 content were left out until now
        self.log('components: %s' % (', '.join(work) or 'none'))
        self.tell('plan', components=work, mods=self.build_these, steps=self.steps_of(work),
                  larger=os.path.isdir(os.path.join(State(self.o.game).dir, 'taken_over')))
        if self.o.work and len(os.path.abspath(self.o.work)) > 150:
            self.log('WARNING: the work folder path is %d characters long; the converters add up to about 100 more, '
                     'close to the Windows limit of 260. Choose a shorter work folder if a step fails to write a file.'
                     % len(os.path.abspath(self.o.work)))
        for n in getattr(self, 'jp_notes', []) if 'voice_jp' in work else ():
            self.log('note: ' + n)
        rc = self.install_components(work, inp, on_line) if work else None
        if rc in (2, 3) or rc == 1 and (not self.no or self.renew is not None and State(self.o.game).d.get('own')):
            for cid, text in self.no.items():
                self.tell('left_out', id=cid, why=text)
            return rc
        mods = mgr_mods.Mods(self)
        had = mods.on() if rc is None else self.had
        want = had if self.o.mods is None else self.o.mods
        if want or had:
            got = mods.resume(want, inp.checks, self.src, on_line, self.o.mod_options)
            self.no.update(mods.failed)
            if got == 3 and rc is not None:     # the clean files are in the game: put back what was on, from the kept builds
                self.cancelled = False
                mgr_mods.Mods(self).resume(had, inp.checks, {}, None)
                self.cancelled = True
            rc = got or rc
        for cid, text in self.no.items():
            self.tell('left_out', id=cid, why=text)
        return self.sharpen(rc or 0)

    def install_components(self, sel, inp, on_line=None):
        """Build and copy `sel`. The mods are off afterwards; self.had has those that were on."""
        self.had = []
        if inp.fonts.info.get('missing') and 'ps2_content' in sel:
            self.log('WARNING: fonts missing (%s): the Free Mode names, station banners and officer names of the '
                     'PS2 content will not be built. Install the fonts and run the install again.'
                     % ', '.join(inp.fonts.info['missing']))
            self.tell('note', text='Windows fonts are missing (%s): some names and banners of the PS2 content stay as they are.'
                      % ', '.join(inp.fonts.info['missing']))
        self.use_pack_art = self.pack_art(sel, inp)
        if self.use_pack_art:
            self.log('the texture pack holds all %d hi-res PS2 art files (checked): their CPU versions are not built'
                     % len(pack_art_files()))
        elif self.art_there(sel):
            self.use_pack_art = True
            self.log('the %d hi-res PS2 art files are in the game already: their CPU versions are not built' % len(pack_art_files()))
        self.tell('stage', phase='build', title='Converting')
        rc = 0 if self.o.skip_build else self.run_build(sel, on_line=on_line)
        if self.cancelled:
            self.log('cancelled during the build; the game folder was not changed')
            return 3
        failed = getattr(self, 'failed_steps', [])
        if failed and not self.o.partial:
            self.log('build steps failed (%s). The log is %s'
                     % (', '.join(failed), os.path.join(self.o.work, '.build_all', 'build.log')))
            self.no = {c: w for c, w in self.left_out(failed).items() if c in sel}
            sel = [c for c in sel if c not in self.no]
            if not [c for c in sel if C.BY_ID[c].build or c not in self.installed()]:
                self.log('no component was changed')
                self.had = mgr_mods.Mods(self).on()
                return 1
            for cid, text in self.no.items():
                self.log('left out: %s: %s' % (C.BY_ID[cid].title, text))
        elif rc and not failed:
            self.log('note: the verify pass listed files that are missing or differ from the tested build (see '
                     'above); what was built is installed')
        self.before_writing()
        if self.cancelled:
            self.log('cancelled; the game folder was not changed')
            return 3
        try:
            self.had = self.suspend_mods()
        except OSError as ex:
            self.log('the mods could not be taken off first (%s). Close the game and install again' % ex)
            return 1
        self.tell('stage', phase='copy', title='Copying into the game')
        try:
            st, counts = self.copy_into_game(sel, inp)
            self.patch(st, sel)
            if self.renew is not None and 'ps2_content' in sel:
                self.renew_own(st)
        except Cancelled:
            self.log('cancelled while copying: what is there is recorded, and the next install goes on from here')
            st, counts = State(self.o.game), {}
        except (OSError, RuntimeError, P.PackError) as ex:
            self.log('copying into the game stopped: %s: %s' % (type(ex).__name__, ex))
            self.log('what was copied so far is recorded; fix the cause and install again, or uninstall')
            self.tell('note', text='Copying into the game stopped: %s' % ex)
            if self.had:
                self.log('the mods (%s) are off until then' % ', '.join(mgr_mods.BY_ID[i].title for i in self.had))
            return 1
        if self.cancelled:
            if self.had:
                self.cancelled = False
                mgr_mods.Mods(self).resume(self.had, inp.checks, {}, None)
                self.cancelled = True
            return 3
        self.log('installed: %s' % ', '.join('%s %d' % kv for kv in sorted(counts.items())) if counts else 'installed')
        self.log('uninstall record: %s' % st.path)
        rc = 1 if counts.get('damaged') or self.no else 0
        if counts.get('damaged'):
            self.no['textures_pack'] = '%d files of the pack are damaged: download it again' % counts['damaged']
        if 'hdr' in sel and not I.reshade_present(self.o.game):
            self.log('note: the HDR add-on is installed, ReShade is not: get ReShade with full add-on support from '
                     '%s (choose DW6_WIN.exe and Direct3D 9), then install again so its menu follows the '
                     'controller. Until then the game runs in SDR.' % I.RESHADE_URL)
            self.tell('note', text='HDR needs ReShade "with full add-on support", a free download from reshade.me (choose DW6_WIN.exe and Direct3D 9).')
        if rc == 0 and not self.o.keep_work:
            self.cleanup_after_install(st)
        elif rc:
            self.log('the work files are kept, so installing again resumes where it stopped')
        return rc

    def renew_own(self, st):
        """The shared files are clean now: the officers of the earlier install go, and stay on the wish list until this run or the
        next one has made them again. Copies of their files are in taken_over."""
        for rel in B.MOD_SHARED:
            ent = st.d['files'].get('mods/' + rel)
            if not ent or ent.get('source') == 'adopted':
                raise RuntimeError('mods/%s was not made again' % rel)
        for rel, ent in list(st.d['files'].items()):
            if not ent['component'].startswith(mgr_adopt.OWN):
                continue
            dst = os.path.join(self.o.game, *rel.split('/'))
            if rel == 'mods/' + mgr_mods.S.TREE:            # this one only ever gets longer
                st.d.setdefault('mod_files', {})[mgr_mods.S.TREE] = {'base': False, 'mod': mgr_mods.SHARED, 'size': ent['size'],
                                                                     'sha256': I.sha256_file(dst)}
            elif os.path.exists(dst):
                os.remove(dst)
                mgr_mods.Mods.drop_empty(os.path.dirname(dst), self.o.game)
            del st.d['files'][rel]
        st.d['mods_busy'] = self.renew
        st.d.pop('own')
        st.save()

    # -- mods (the Mods tab) --------------------------------------------------------------------------------
    def mods_blocked(self, ids, inp, coming=()):
        """{mod id: reason} for the mods in `ids` that cannot be installed; coming: components installed first."""
        if not ids:
            return {}
        mods = mgr_mods.Mods(self)
        out = {i: mods.why_not(mgr_mods.BY_ID[i], inp.checks, coming) for i in ids}
        return {i: why for i, why in out.items() if why}

    def suspend_mods(self):
        """The clean files back in the game folder; returns the ids that were on."""
        return mgr_mods.Mods(self).suspend() if os.path.isdir(os.path.join(self.o.game, STATE_DIR)) else []

    def apply_mods(self, on_line=None):
        """The Mods tab alone: have exactly o.mods on, with o.mod_options. The components are not touched."""
        inp = Inputs(self.o)
        for line in ([] if inp.pc.ok else inp.pc.lines()) + (inp.empires.lines() if inp.empires else []):
            self.log(line)
        if not inp.pc.ok:
            self.log('stopped: the PC game folder is not usable')
            return 2
        mods = mgr_mods.Mods(self)
        ids = mods.on() if self.o.mods is None else self.o.mods
        why = self.mods_blocked(ids, inp, ids)
        if why:
            for mid, text in why.items():
                self.log('cannot install %s: %s' % (mgr_mods.BY_ID[mid].title, text))
            self.log('stopped: nothing was changed')
            return 2
        return self.sharpen(mods.apply(ids, self.o.mod_options, inp.sources(), on_line))

    def sharpen(self, code):
        """After the mods went in: their pictures through Real-ESRGAN, for a player who has the two programs. Whatever comes of it, the
        install stands, with the pictures as the converters draw them. Returns the exit code of the install."""
        mods = mgr_mods.Mods(self)
        if not self.cancelled and mods.on() and mods.st.d.get('mods_busy') is None and I.check_gpu().ok:
            try:
                mods.sharpen()
            except (OSError, RuntimeError, ValueError, KeyError, struct.error) as ex:
                self.log('the pictures of the added officers stay as they are: %s: %s' % (type(ex).__name__, ex))
        return code

    def cleanup_after_install(self, st):
        """After a successful install the work and staging folders are temporary: keep the build log next to the
        uninstall record (last_build.log), then delete the folders (only the manager's own, see work_folders)."""
        log = os.path.join(self.o.work, '.build_all', 'build.log') if self.o.work else None
        if log and os.path.isfile(log):
            try:
                shutil.copyfile(log, os.path.join(os.path.dirname(st.path), 'last_build.log'))
            except OSError as ex:
                self.log('build log not kept (%s)' % ex)
        self.log('cleaning up the temporary build files')
        self.remove_work_folders(st)

    # -- uninstall ------------------------------------------------------------------------------------------
    def work_folders(self, st=None):
        """[(label, folder, bytes)] of the existing work / staging folders a full uninstall deletes: the default ones
        (<game>\\dw6overhaul_install\\work and \\staging), and others (recorded at install, or in the options) only when
        they hold OWNED_MARK, i.e. the manager created them. Never the game folder, mods\\ or a folder above them."""
        game = self.o.game
        if not game or not os.path.isdir(game):
            return []
        g = os.path.abspath(game)
        sdir = os.path.join(g, STATE_DIR)
        dw, ds = default_paths(game)
        st = st or (State(game) if os.path.isfile(os.path.join(sdir, STATE)) else None)
        rec = (st.d.get('folders') if st else None) or {}
        cands = [('work', dw), ('staging', ds), ('work', os.path.join(sdir, HD_DIR))] + [(k, v) for k in ('work', 'staging')
                                                  for v in (rec.get(k), getattr(self.o, k)) if v]
        targets = []
        for label, p in cands:
            p = os.path.abspath(p)
            if is_under(p, sdir):
                top = os.path.relpath(p, sdir).split(os.sep)[0]
                if top not in (WORK_DIR, STAGING_DIR, HD_DIR):
                    continue
                p = os.path.join(sdir, top)
            elif not os.path.isfile(os.path.join(p, OWNED_MARK)):
                continue
            mods = os.path.join(g, 'mods')
            if (not os.path.isdir(p) or is_link(p) or os.path.normcase(p) == os.path.normcase(g) or is_under(g, p)
                    or os.path.normcase(p) == os.path.normcase(mods) or is_under(p, mods)
                    or os.path.isfile(os.path.join(p, 'DW6_WIN.exe'))):
                continue
            if any(os.path.normcase(p) == os.path.normcase(t) or is_under(p, t) for _l, t in targets):
                continue
            targets = [(l2, t) for l2, t in targets if not is_under(t, p)] + [(label, p)]
        return [(label, p, folder_size(p)[0]) for label, p in targets]

    def remove_work_folders(self, st=None):
        sdir = os.path.join(os.path.abspath(self.o.game), STATE_DIR) if self.o.game else None
        rec = ((st.d.get('folders') if st else None) or {})
        for k in ('work', 'staging'):     # chosen by hand and not made by the manager: say why it stays
            for v in {os.path.abspath(x) for x in (rec.get(k), getattr(self.o, k)) if x}:
                if os.path.isdir(v) and not (sdir and is_under(v, sdir)) and not os.path.isfile(os.path.join(v, OWNED_MARK)):
                    self.log('%s folder kept: %s (chosen by hand and not created by the manager; delete it yourself '
                             'if you no longer need it)' % (k, v))
        for label, p, size in self.work_folders(st):
            try:
                remove_tree(p)
                self.log('%s folder deleted: %s (%s)' % (label, p, gb(size)))
            except OSError as ex:
                self.log('%s folder NOT deleted (%s): %s' % (label, ex, p))

    def uninstall(self, components=None, mods=()):
        """components: None is everything. mods: these go too, with the files kept of them; so do all that need the PS2 content
        when that goes."""
        self.before_writing()
        if self.cancelled:
            return 3
        self.tell('stage', phase='remove', title='Removing')
        st = State(self.o.game)
        if not os.path.exists(st.path):
            self.log('nothing recorded: %s does not exist' % st.path)
            if components is None and not self.o.keep_work:
                self.remove_work_folders()
                if os.path.isdir(st.dir) and not os.listdir(st.dir):
                    os.rmdir(st.dir)
            return 0
        allc = set(st.d['components']) | {e['component'] for e in st.d['files'].values()}
        target = set(components) if components else allc
        for cid in list(target):          # removing a component removes what requires it
            target |= set(C.dependents(cid)) & allc
        if 'core' in target:
            target = allc
        if 'ps2_content' in target and State(self.o.game).d.get('own'):     # officers put in by hand go with it: they cannot be told apart
            target |= {c for c in allc if c.startswith(mgr_adopt.OWN)}
        game = self.o.game
        had = self.suspend_mods()           # the clean files first: the components own those
        with_ps2 = mgr_mods.Mods(self).leave_with_ps2(had) if 'ps2_content' in target else ()
        gone = [i for i in had if i in mods or i in with_ps2]
        gone += [i for i in mgr_mods.dependents(gone) if i in had]
        left = [i for i in had if i not in gone]
        st = State(game)
        if 'ps2_content' in target and st.d.pop('own', None):
            target |= {v['component'] for v in st.d['ini'].values() if v['component'].startswith('mod:')}
        removed = restored = handed = 0
        dirs, count = set(), len(st.d['files'])
        for i, (rel, ent) in enumerate(sorted(st.d['files'].items())):
            self.progress('remove', i + 1, count)
            dst = os.path.join(game, *rel.split('/'))
            under = ent.get('under')
            keep_for = ent.get('stands_for')
            if keep_for and keep_for in target:
                del ent['stands_for']
            elif (keep_for and ent['component'] in target and not under and keep_for in st.d['components']
                    and os.path.exists(dst)):
                # a pack file installed instead of a CPU build (--pack-art): the PS2 content stays and needs it
                ent['component'] = keep_for
                del ent['stands_for']
                handed += 1
                continue
            if ent['component'] not in target:
                if under and under['component'] in target:      # the lower layer goes, the upper file stays
                    lay = os.path.join(st.dir, *under['file'].split('/'))
                    if os.path.exists(lay):
                        os.remove(lay)
                    del ent['under']
                continue
            if under and under['component'] not in target:      # bring the lower layer back
                lay = os.path.join(st.dir, *under['file'].split('/'))
                if os.path.exists(lay):
                    if os.path.exists(dst):
                        os.remove(dst)
                    shutil.move(lay, dst)
                    removed += 1
                    ent.update({k: under[k] for k in ('component', 'source', 'size', 'ident')})
                    del ent['under']
                    continue
            if under:
                lay = os.path.join(st.dir, *under['file'].split('/'))
                if os.path.exists(lay):
                    os.remove(lay)
            if os.path.exists(dst):
                os.remove(dst)
                removed += 1
            if ent.get('backup'):
                b = os.path.join(st.dir, *ent['backup'].split('/'))
                if os.path.exists(b):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.move(b, dst)
                    restored += 1
            dirs.add(os.path.dirname(dst))
            del st.d['files'][rel]
            st.save(force=False)
        for k, v in list(st.d['ini'].items()):
            if v['component'] in target:
                name, sec, key = split_record_key(k)
                heir = next((c for c in st.d['components'] if c not in target and c in C.BY_ID
                             and (name, sec, key) in [e[:3] for e in C.ini_entries(c)]), None) or \
                    next(('mod:' + m.id for m in mgr_mods.MODS if m.id in left and (name, sec) == (C.INI, mgr_mods.CONTENT)
                          and key in m.turns_on), None)
                if heir:                    # another component needs it (the outfits share one key)
                    v['component'] = heir
                    continue
                ini = os.path.join(game, name)
                if os.path.exists(ini):
                    ini_set(ini, sec, key, v['before'])
                    self.log('%s: [%s] %s restored to %s' % (name, sec, key, v['before'] if v['before'] is not None else '(default)'))
                del st.d['ini'][k]
        if 'laa' in target and st.d.get('laa'):
            if st.d['laa'].get('set_by_manager'):
                exe = os.path.join(game, 'DW6_WIN.exe')
                set_laa(exe, False)
                bak = os.path.join(game, LAA_BAK)
                if st.d['laa'].get('backup_made') and os.path.exists(bak) and I.sha256_file(bak) == I.sha256_file(exe):
                    os.remove(bak)
                self.log('Large Address Aware: cleared')
            st.d['laa'] = None
        for cid in target:
            st.d['components'].pop(cid, None)
        # remove folders emptied by the uninstall (never the game folder itself)
        for d in sorted(dirs, key=len, reverse=True):
            while os.path.abspath(d).lower().startswith(os.path.abspath(game).lower() + os.sep) and os.path.isdir(d) \
                    and not os.listdir(d):
                os.rmdir(d)
                d = os.path.dirname(d)
        whole = not st.d['files'] and not st.d['components']
        st.save()
        if whole:
            mgr_mods.Mods(self).forget()
            st = State(game)
            if self.o.keep_work:
                for label, p, size in self.work_folders(st):
                    self.log('%s folder kept (%s): %s' % (label, gb(size), p))
            else:
                self.remove_work_folders(st)
            os.remove(st.path)
            for p in (st.journal, os.path.join(st.dir, 'last_build.log')):      # the log of the last build is of no use any more
                if os.path.exists(p):
                    os.remove(p)
            for sub in ('backup', 'layers'):
                for dp, dn, fn in os.walk(os.path.join(st.dir, sub), topdown=False):
                    if not fn and not os.listdir(dp):
                        os.rmdir(dp)
            if os.path.isdir(st.dir) and not os.listdir(st.dir):
                os.rmdir(st.dir)
        self.log('uninstalled %s: %d files removed, %d originals restored' % (
            ', '.join(sorted(target) + [i for i in had if whole or i in gone]), removed, restored))
        if handed:
            self.log('kept %d hi-res PS2 art files of the texture pack: the PS2 content uses them (no other copy was '
                     'built); they go when the PS2 content is uninstalled' % handed)
        if had and not whole:
            m = mgr_mods.Mods(self)
            rc = m.resume([i for i in had if i not in gone])
            m.drop(gone)
            return rc
        return 0

    def remove_mods(self, ids):
        """Only mods: out of the game, with the files kept of them. The rest is put together again without them."""
        if State(self.o.game).d.get('own'):
            text = ('The officers of this install were put in by hand and share files. Press "Update now" on the page Play '
                    'first: then the launcher knows each of them.')
            self.log('stopped: ' + text)
            self.tell('note', text=text)
            return 2
        self.before_writing()
        if self.cancelled:
            return 3
        self.tell('stage', phase='remove', title='Removing')
        m = mgr_mods.Mods(self)
        ids = [*ids, *mgr_mods.dependents(ids)]
        rc = m.apply([i for i in m.on() if i not in ids], chosen=False)
        if not rc:
            m.drop(ids)
        return rc

    def status(self):
        st = State(self.o.game)
        if not os.path.exists(st.path):
            return ['nothing installed by the manager in %s' % self.o.game] + [
                '  %s folder: %s (%s)' % (label, p, gb(size)) for label, p, size in self.work_folders()]
        by = {}
        for rel, e in st.d['files'].items():
            n, s, b = by.get(e['component'], (0, 0, 0))
            by[e['component']] = (n + 1, s + e.get('size', 0), b + (1 if e.get('backup') else 0))
        out = ['installed by the manager (record %s, %s):' % (st.path, st.d.get('updated', '?'))]
        for cid in [c.id for c in C.COMPONENTS]:
            if cid in st.d['components'] or cid in by:
                n, s, b = by.get(cid, (0, 0, 0))
                out.append('  %-14s %5d files %9.1f MB, %d originals backed up  (%s)' % (
                    cid, n, s / 2 ** 20, b, st.d['components'].get(cid, {}).get('installed', '?')))
        out += mgr_mods.Mods(self).lines()
        if st.d.get('own'):
            out.append('  put in by hand, not yet made anew: %s' % ', '.join(st.d['own']['mods']))
        for k, v in st.d['ini'].items():
            out.append('  ini %s (before: %s)' % (k, v['before']))
        if st.d.get('laa'):
            out.append('  Large Address Aware: %s' % ('set by the manager' if st.d['laa'].get('set_by_manager') else 'was already set'))
        for label, p, size in self.work_folders(st):
            out.append('  %s folder: %s (%s; deleted by a full uninstall unless kept)' % (label, p, gb(size)))
        return out
