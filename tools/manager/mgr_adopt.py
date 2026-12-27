"""Taking over an overhaul that was put into the game folder by hand (docs/launcher.md, "An overhaul put in by hand").

Such a folder has the overhaul's files under mods\\ and its dinput8.dll, but no record of this installer, so nothing could be
renewed or removed. Taking over changes no file of the game: it keeps a copy of everything it recognises and writes the record.

    look()      what is there, which part it belongs to, what the launcher does not know. Reads only
    take()      the copies in <game>\\dw6overhaul_install\\taken_over\\, then the record
    put_back()  the folder as it was before take(): everything out, the copies in their places
    forget()    deletes the copies

What a file is, its place tells: the overhaul's list of files (tools/manifest.tsv), the build steps, the folders of the officers and
outfits. A file nobody knows is left alone, now and at an uninstall. The game itself has no mods folder, so removing means deleting;
of the game's own files only DW6_WIN.exe was changed, by one flag, and its checksum says whether clearing that gives the original.

The added officers of such a folder are drawn into the menus and tables that the PS2 content brings. How those files were without
them, nobody knows any more, so nothing can be added to or taken from them one by one. State 'own' in the record says so. The
first job that has to do with officers makes those files anew from the PS2 disc and then all officers that were there: all of
them or none (mgr_install.py, Manager.renew_own).

Copies: a link to the same file where the disk can do that (NTFS) for textures and movies, else a real copy. This installer
always writes a new file and renames it, so what is linked stays as it was. Standard library only.
"""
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
import mgr_components as C   # noqa: E402
import mgr_effects as E      # noqa: E402
import mgr_inputs as I       # noqa: E402
import mgr_mods              # noqa: E402
import mgr_sheets as S       # noqa: E402

KEPT, LIST = 'taken_over', 'list.json'
OWN, SHARED = 'own:', 'own:shared'                          # component of a file that belongs to added officers and the like
LINKED = 'mods/textures/', 'mods/movie/', 'mods/renbu_aura/'
CHANGED_IN_PLACE = 'DW6_WIN.exe', 'DW6_WIN.exe.pre-laa.bak', C.INI, 'ReShade.ini', 'ReShade2.ini'      # not taken over, but the installer writes them
# files outside their part's folder: Meng Huo's pillar, and the flood of Tong Gate from a hand-made upscale (tools/ps2/upscale_movie.sh)
ELSEWHERE = {'action/weapon/model/W147_SoldierRapier0.g1m': OWN + 'menghuo', 'action/weapon/model/W147_SoldierRapier0.g1t': OWN + 'menghuo',
             'movie/movie254.mp4': 'movies_ps2', 'bgm/orochi3.g1l': 'wo3u_music'}
_CRC = re.compile(r'textures/([0-9a-f]{8})_')


class Found:
    def __init__(self):
        self.files = {}             # {file under the game folder: component or own:<mod>}
        self.size, self.differs = {}, {}        # {component: bytes}, {component: files that are not as this version makes them}
        self.unknown = []           # files under mods\\ that nobody knows
        self.mods = []              # added officers and other mods that are there
        self.mixed = False          # the shared menus and tables hold them
        self.notes = []             # for the player
        self.no = None              # why there is nothing to take over

    def parts(self):
        return [c.id for c in C.COMPONENTS if c.id in set(self.files.values()) or c.id == 'laa' and self.laa] + self.mods


def folder(game):
    return os.path.join(game, 'dw6overhaul_install', KEPT)


def kept(game):
    """What take() has kept in this game folder: the list, or None."""
    try:
        with open(os.path.join(folder(game), LIST), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def by_hand(game):
    """There is an overhaul here without a record of this installer."""
    try:
        with open(os.path.join(game, 'dinput8.dll'), 'rb') as f:
            ours = b'ps2_content' in f.read()
    except OSError:
        return False
    return ours and not os.path.isfile(os.path.join(game, 'dw6overhaul_install', 'install.json'))


def owner(rel, manifest, table, comp_of):
    """The part a file under mods\\ belongs to, by its place, or None."""
    if rel.startswith(('textures/', 'renbu_aura/')):
        return 'textures_pack' if rel in manifest else None
    if rel in manifest:
        return C.BUILD_TO_COMPONENT.get(comp_of.get(manifest[rel]['step']))
    if rel.startswith('horses/'):       # Matsukaze lies beside the Demonic Red Hare
        return OWN + 'demonic_horse'
    for mod in mgr_mods.MODS:
        if mod.mark and '/' in mod.mark and rel.startswith(os.path.dirname(mod.mark) + '/') and not mod.mark.startswith('effect/'):
            return OWN + mod.id
    if rel in table:
        return C.BUILD_TO_COMPONENT.get(comp_of.get(table[rel]))
    if re.match(r'outfits/\d\d/[3-8]/(body\.g1m|texture\.g1t|aura\.txt)$', rel):
        import build_all as B
        return 'look_' + list(B.LOOKS)[int(rel.split('/')[2]) - 3]
    if rel in E.FILES or rel in S.SHEETS or rel == S.TREE:
        return SHARED
    if rel.startswith('tests/orochi_chain/'):               # only the overhaul reads this folder, for a test of its own
        return 'core'
    return ELSEWHERE.get(rel)


def pictures(mods, rels):
    """{checksum of a picture: the first of the files `rels` it is in}: a larger version is named by that checksum"""
    out = {}
    for rel in rels:
        try:
            for p in S.pages(S.unpack(os.path.join(mods, *rel.split('/')))):
                out.setdefault(p.crc, rel)
        except (OSError, ValueError, IndexError, KeyError, struct.error, zlib.error):
            pass
    return out


def alike(a, b):
    """How much of the picture file `a` is in `b` at the same place, 0 to 1. Both are of one kind and size."""
    same = seen = 0
    with open(a, 'rb') as f, open(b, 'rb') as g:
        if f.read(128)[12:20] != g.read(128)[12:20]:
            return 0.0
        for x in iter(lambda: f.read(1 << 16), b''):
            y = g.read(1 << 16)
            for k in range(0, len(x), 16 * 37):
                if any(x[k:k + 16]):
                    seen += 1
                    same += x[k:k + 16] == y[k:k + 16]
    return same / seen if seen else 0.0


def larger_pictures(mods, there, unknown, files):
    """{file in `unknown`: part} for hi-res pictures that no list has: those of the officers and outfits that are there, and those
    of an earlier state of the shared menu pictures. The game asks for a picture by its checksum, so nothing reads the latter
    any more; that they are ours is shown by the pictures they still have in common with the present ones."""
    left = [r for r in unknown if _CRC.match(r)]
    if not left:
        return {}
    menus = pictures(mods, [r for r in there if r in S.SHEETS or re.match(r'guests/\w+/chara\d+\.lzp$', r)])
    out = {r: SHARED for r in left if _CRC.match(r).group(1) in menus}
    left = [r for r in left if r not in out]
    if left:
        own = pictures(mods, [r for r in there if re.match(r'(outfits|guests|movesets|horses)/.*\.(g1t|lzp)$', r)])
        out.update({r: files['mods/' + own[crc]] for r in left for crc in [_CRC.match(r).group(1)] if 'mods/' + own.get(crc, '') in files})
    now = [r for r in there if _CRC.match(r) and _CRC.match(r).group(1) in menus]
    for r in left:
        kind = r.split('_', 1)[1]
        if r not in out and any(n.split('_', 1)[1] == kind and there[n] == there[r] and
                                alike(*(os.path.join(mods, *x.split('/')) for x in (r, n))) >= 0.5 for n in now):
            out[r] = SHARED
    return out


def look(m):
    """What is in the game folder of the manager `m`."""
    import build_all as B
    import mgr_install as M
    game, out = m.o.game, Found()
    out.laa = False
    m.tell('stage', phase='look', title='Looking at what is there')
    pc = I.check_pc(game)
    if not pc.ok:
        out.no = pc.title
        return out
    if not by_hand(game):
        out.no = 'there is no overhaul in this game folder that was put in by hand'
        return out
    out.laa, out.exe_known = pc.info['laa'], pc.info['exe_match']
    manifest, table = B.read_manifest(), {k: v for k, v in B.installed_by().items() if not k.endswith('/')}
    comp_of, mods, there = {s.id: s.comp for s in B.steps()}, os.path.join(game, 'mods'), {}
    for dp, dn, fn in os.walk(mods):
        dn[:] = sorted(d for d in dn if not M.is_link(os.path.join(dp, d)))
        for f in sorted(fn):
            path = os.path.join(dp, f)
            there[os.path.relpath(path, mods).replace('\\', '/')] = os.path.getsize(path)
    for rel in there:
        part = owner(rel, manifest, table, comp_of)
        if part:
            out.files['mods/' + rel] = part
        else:
            out.unknown.append(rel)
    for rel, part in larger_pictures(mods, there, out.unknown, out.files).items():
        out.unknown.remove(rel)
        out.files['mods/' + rel] = part
    for name, comp in (('dinput8.dll', 'core'), ('renodx-dynastywarriors6.addon32', 'hdr')):
        if os.path.isfile(os.path.join(game, name)):
            out.files[name] = comp
    for i, (rel, part) in enumerate(out.files.items()):
        out.size[part] = out.size.get(part, 0) + os.path.getsize(os.path.join(game, *rel.split('/')))
        row = manifest.get(rel[5:])
        if row and (row['class'] == 'hash' and (row['size'] != there[rel[5:]] or
                    I.sha256_file(os.path.join(game, *rel.split('/'))) != row['sha256'])):
            out.differs.setdefault(part, []).append(rel[5:])
        m.progress('look', i + 1, len(out.files))
    officers = [x.id for x in mgr_mods.MODS if x.mark and OWN + x.id in out.files.values()]
    out.mods = [x.id for x in mgr_mods.MODS if x.id in officers or x.id == 'six_effects' and empires_effects(mods)
                or x.id == 'horse_cards' and horse_cards(mods) or x.size_of and there.get(x.size_of[0]) == x.size_of[1]]
    shared = [r for r in out.differs.get('ps2_content', ()) if r in B.MOD_SHARED]
    out.mixed = bool(out.mods or shared)
    if 'ps2_content' in out.differs:
        out.differs['ps2_content'] = [r for r in out.differs['ps2_content'] if r not in B.MOD_SHARED and r not in table_files(out.mods)]
    if out.unknown:
        out.notes.append('%d files in the mods folder are unknown to the launcher. It leaves them alone, also when you take '
                         'everything out later.' % len(out.unknown))
    if out.laa and not out.exe_known:
        out.notes.append('DW6_WIN.exe is not the original one, not even without its memory setting, so the launcher cannot bring the '
                         'original back. It leaves the program as it is.')
    if out.mixed and out.mods:
        out.notes.append('The added officers share menu pictures and tables, and how those were without them is not known. To renew, add or '
                         'remove single officers, the launcher makes these files again. For that it needs your PS2 disc '
                         'and the games the officers come from.')
    return out


def table_files(there):
    """What the mods change besides the files of MOD_SHARED; the ground of a map only when its mod is among those `there`"""
    return {rel for x in mgr_mods.MODS if x.id in there or not x.makes for rel in x.makes or x.reads + x.reads_if + x.sheets}


def empires_effects(mods):
    """The whirlwind of the Empires effects is the first texture behind those of the game."""
    import orochi_effects as oe
    try:
        with open(os.path.join(mods, 'effect', 'effg1tidx.bin'), 'rb') as f, open(os.path.join(mods, 'effect', 'effg1t.bin'), 'rb') as g:
            o0, s0 = struct.unpack_from('<2I', f.read(), 8)
            textures = oe.fx.split_textures(g.read()[o0:o0 + s0])
        return len(textures) > oe.STOCK_TEXTURES and textures[oe.STOCK_TEXTURES] != textures[0]
    except (OSError, struct.error, IndexError):
        return False


def horse_cards(mods):
    try:
        with open(os.path.join(mods, *S.STATION.split('/')), 'rb') as f:
            return struct.unpack_from('<I', f.read(16), 8)[0] in S.STATION_SIZES[2:]
    except (OSError, struct.error):
        return False


# ---------------------------------------------------------------------------------------------- take over
def keep(game, rel):
    """One copy. A file that is there already is one of an earlier try."""
    src, dst = os.path.join(game, *rel.split('/')), os.path.join(folder(game), *rel.split('/'))
    s = os.stat(src)
    if os.path.exists(dst):
        d = os.stat(dst)
        if (d.st_size, d.st_mtime_ns) == (s.st_size, s.st_mtime_ns):
            return
        os.remove(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if rel.startswith(LINKED):
        try:
            os.link(src, dst)
            return
        except OSError:
            pass                                    # this disk has no links
    shutil.copy2(src, dst + '.part')
    os.replace(dst + '.part', dst)


def everything(game, found):
    return [*found.files, *(f for f in CHANGED_IN_PLACE if os.path.isfile(os.path.join(game, f)))]


def room(game, found):
    """Bytes of the real copies"""
    return sum(os.path.getsize(os.path.join(game, *r.split('/'))) for r in everything(game, found) if not r.startswith(LINKED))


def take(m, found=None):
    """-> exit code"""
    found = found or look(m)
    game = m.o.game
    if found.no:
        m.log('stopped: ' + found.no)
        m.tell('note', text=found.no[0].upper() + found.no[1:] + '.')
        return 2
    m.before_writing()
    if m.cancelled:
        return 3
    m.tell('stage', phase='keep', title='Keeping a copy of what is there')
    files, need = everything(game, found), room(game, found)
    if shutil.disk_usage(game).free < need + (1 << 30):
        m.log('stopped: the copies need %.1f GB of free room' % (need / 1e9 + 1))
        m.tell('note', text='The copies need %.1f GB of free room on the disk of the game. Nothing was changed.' % (need / 1e9 + 1))
        return 2
    for i, rel in enumerate(files):
        if m.cancelled:
            m.log('cancelled: nothing was changed. The copies made so far are in %s' % folder(game))
            return 3
        keep(game, rel)
        m.progress('keep', i + 1, len(files))
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    with open(os.path.join(folder(game), LIST + '.part'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'when': now, 'files': files, 'bytes': sum(os.path.getsize(os.path.join(folder(game), *r.split('/'))) for r in files)}, f, indent=1)
    os.replace(os.path.join(folder(game), LIST + '.part'), os.path.join(folder(game), LIST))
    record(m, found, now)
    m.log('taken over: %d files; %s' % (len(found.files), ', '.join(found.parts())))
    for text in found.notes:
        m.log(text)
    for rel in found.unknown[:200]:
        m.log('left alone: mods/' + rel)
    return 0


def record(m, found, now):
    import mgr_install as M
    st, ini = M.State(m.o.game), os.path.join(m.o.game, C.INI)
    for rel, part in found.files.items():
        size = os.path.getsize(os.path.join(m.o.game, *rel.split('/')))
        st.d['files'][rel] = {'backup': None, 'component': part, 'source': 'adopted', 'size': size, 'ident': 'adopted'}
    for c in C.COMPONENTS:
        if c.id in found.files.values() or c.id == 'laa' and found.laa:
            same = not found.differs.get(c.id)
            st.d['components'][c.id] = {'installed': now, 'rev': c.rev if same else 0, 'adopted': True}
            for name, sec, key, _val in C.ini_entries(c.id):
                path = os.path.join(m.o.game, name)
                value = M.ini_get(path, sec, key)
                if value is not None:
                    # a key of the overhaul's own file had no value before it; another program's keeps what it has
                    st.d['ini'][M.ini_record_key(name, sec, key)] = {'before': None if name == C.INI else value, 'component': c.id}
    for i in found.mods:
        mod = mgr_mods.BY_ID[i]
        for key in ([mod.switch] if mod.switch else []) + [k for k, _t, _d in mod.options] + list(mod.turns_on):
            rec = M.ini_record_key(C.INI, mgr_mods.CONTENT, key)
            if M.ini_get(ini, mgr_mods.CONTENT, key) is not None and rec not in st.d['ini']:
                st.d['ini'][rec] = {'before': None, 'component': 'mod:' + i}
    if found.laa:
        st.d['laa'] = {'set_by_manager': found.exe_known, 'backup_made': found.exe_known}
    if found.mixed:
        st.d['own'] = {'mods': found.mods}
    st.d['taken_over'] = now
    st.save()


# ---------------------------------------------------------------------------------------------- and back
def put_back(m):
    """The folder as it was when it was taken over."""
    import mgr_install as M
    game, was = m.o.game, kept(m.o.game)
    if not was:
        m.log('stopped: there are no copies in %s' % folder(game))
        m.tell('note', text='There is no copy of an earlier install in this game folder.')
        return 2
    gone = [r for r in was['files'] if not os.path.isfile(os.path.join(folder(game), *r.split('/')))]
    if gone and not was.get('begun'):
        m.log('stopped: %d of the copies are missing, the first is %s' % (len(gone), gone[0]))
        m.tell('note', text='%d of the copies are missing, so the earlier install cannot be put back. Nothing was changed.' % len(gone))
        return 2
    m.before_writing()
    if m.cancelled:
        return 3
    if os.path.isfile(M.State(game).path):
        code = m.uninstall()
        if code:
            return code
    m.tell('stage', phase='back', title='Putting your files back')
    was['begun'] = True
    with open(os.path.join(folder(game), LIST), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(was, f, indent=1)
    for i, rel in enumerate(was['files']):
        src, dst = os.path.join(folder(game), *rel.split('/')), os.path.join(game, *rel.split('/'))
        if os.path.exists(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(src, dst)
        m.progress('back', i + 1, len(was['files']))
    m.log('put back: %d files, as they were on %s' % (len(was['files']), was['when']))
    return forget(m)


def forget(m):
    """Delete the copies."""
    import mgr_install as M
    M.remove_tree(folder(m.o.game))
    top = os.path.dirname(folder(m.o.game))
    if os.path.isdir(top) and not os.listdir(top):
        os.rmdir(top)
    st = M.State(m.o.game)
    if os.path.isfile(st.path):
        st.d.pop('taken_over', None)
        st.save()
    return 0
