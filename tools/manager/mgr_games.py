"""The player's games for the launcher: where they are and whether they can be used.

find()   looks for games nobody has pointed at: Steam's libraries, the installed programs of Windows, and the folders
         next to the PC game. It lists folders, it never searches a drive.
check()  one game: the checks of mgr_inputs.py where they exist, and the same kind of look for the games that only the
         newer converters read (Dynasty Warriors 8, Warriors Orochi 3 Ultimate Definitive Edition, Musou Orochi Z, Warriors Orochi 2,
         Strikeforce).
Only reads. Standard library only.
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
for _d in (HERE, os.path.join(TOOLS, 'dw8'), os.path.join(TOOLS, 'wo3u'), os.path.join(TOOLS, 'woz')):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import mgr_inputs as I  # noqa: E402
import mgr_pack as P    # noqa: E402

# Files that together name a game folder. The PC release of Japan has another data file than the English one.
MARKS = {
    'pc': ('DW6_WIN.exe', 'LINKDATA_UK.IDX'),
    'jp': ('DW6_WIN.exe', 'LINKDATA.IDX'),
    'dw8': ('Launch.exe', 'LINKDATA.IDX', 'LINKDATA0.BIN', 'LINKDATA1.BIN'),
    'wo3u': ('WO3U.exe', 'LINKIDX_000.BIN', 'LINKFILE_000.BIN'),
    'woz': ('OROCHI_Z.exe', 'LINKDATA1.IDX', 'LINKDATA1.BIN'),
}
STRIKEFORCE_BODY = 1263         # Xiahou Dun evolved: a look into LINKDATA.BIN


def folder_is(path):
    """The game ids whose files are in this folder."""
    return [g for g, names in MARKS.items() if all(os.path.isfile(os.path.join(path, n)) for n in names)]


# ---- the checks mgr_inputs.py does not have ------------------------------------------------------------------------------
def check_dw8(folder):
    c = I.Check('Dynasty Warriors 8', folder)
    if 'dw8' not in folder_is(folder or ''):
        return c.fail('not the folder of Dynasty Warriors 8: Xtreme Legends Complete Edition (no Launch.exe with LINKDATA.IDX)')
    import dw8
    game = dw8.Game(folder)
    names = game.names()
    if names[0] != 'Xiahou Dun' or names[16] != 'Lu Bu' or names[41] != 'Meng Huo':
        return c.fail('its data file is not laid out as expected: another version of the game?')
    packs = [name for app, name in dw8.PACKS.items() if name != 'DW6' and game.pack(app) is not None]
    c.info['packs'] = packs
    lost = [name for name in dw8.PACKS.values() if name != 'DW6' and name not in packs]
    if lost:
        c.warnings.append('no costume pack of %s in this copy: those outfits cannot be made' % ' and '.join(lost))
    return c.good('ready' + (', with the costume packs of %s' % ', '.join(packs) if packs else ''))


def check_wo3u(folder):
    c = I.Check('Warriors Orochi 3 Ultimate Definitive Edition', folder)
    if 'wo3u' not in folder_is(folder or ''):
        return c.fail('not the folder of Warriors Orochi 3 Ultimate Definitive Edition (no WO3U.exe with LINKIDX_000.BIN)')
    import wo3u
    table = wo3u.index(folder, '000')
    bad = [what for i, (size, what) in sorted(wo3u.KNOWN.items()) if i >= len(table) or table[i][1] != size]
    if bad:
        return c.fail('its data file is not laid out as expected (%s): another version of the game?' % bad[0])
    try:                        # the music: wo3u_bgm.py knows the titles of a file with this number of tracks
        with open(os.path.join(folder, 'bgm', 'BGMLink.g1l'), 'rb') as f:
            head = f.read(0x18)
        c.info['music'] = head[:8] == b'_L1G0000' and struct.unpack_from('<I', head, 0x14)[0] == 226
    except (OSError, struct.error):
        c.info['music'] = False
    if not c.info['music']:
        c.warnings.append('no music file, or another one than expected (bgm\\BGMLink.g1l): its music cannot be used')
    # a costume every officer has is looked at for one of them; the converter does the rest one by one
    c.info['looks'] = [look for look in wo3u.LOOKS if wo3u.looks(folder, look, [0])]
    lost = [look for look in wo3u.LOOKS if look not in c.info['looks']]
    if lost:
        c.warnings.append('no costumes of %s in this copy: those outfits cannot be made from it' % ', '.join(
            {'evolved': 'Strikeforce'}.get(x, x.upper()) for x in lost))
    return c.good('ready')


def check_woz(folder):
    c = I.Check('Musou Orochi Z', folder)
    if 'woz' not in folder_is(folder or ''):
        return c.fail('not the folder of Musou Orochi Z (no OROCHI_Z.exe with LINKDATA1.IDX)')
    import woz
    if not woz.entries(folder):
        return c.fail('its data file cannot be read')
    return c.good('ready')


def check_wo2(path):
    c = I.Check('Warriors Orochi 2', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the disc image (.iso) or the folder with the disc\'s files')
    import orochi2
    try:
        orochi2.Disc(path)
    except ValueError as ex:
        return c.fail(str(ex))
    return c.good('the North American disc')


def check_strikeforce(path):
    c = I.Check('Strikeforce', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the disc image (.iso) or the folder with the disc\'s files')
    import empires
    serial = ps3_serial(path)
    if serial == I.EMPIRES_ID:
        return c.fail('this is Dynasty Warriors 6: Empires, not Strikeforce')
    source = path
    if os.path.isdir(path):
        usr = os.path.join(path, 'PS3_GAME', 'USRDIR')
        source = usr if os.path.isdir(usr) else path
    if empires.Archive(source).load(STRIKEFORCE_BODY)[:4] not in (b'G1M_', b'_M1G'):
        return c.fail('not the European disc of Strikeforce for the PS3, or the image is still encrypted')
    c.info.update(source=source, serial=serial)
    return c.good('the PlayStation 3 disc%s' % (', ' + serial if serial else ''))


def check_pack(path):
    c = I.Check('Texture pack', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the downloaded pack')
    try:
        s = P.summary(P.open_pack(path))
    except P.PackError as ex:
        return c.fail(str(ex))
    return c.good('%s %s: %d part%s, %d files' % (s['title'], s['version'], s['parts'], '' if s['parts'] == 1 else 's', s['files']))


CHECKS = {'pc': I.check_pc, 'ps2': I.check_ps2, 'x360': I.check_x360, 'jp': I.check_jp, 'jp_ps2': I.check_jp_ps2,
          'empires': I.check_empires, 'dw8': check_dw8, 'wo3u': check_wo3u, 'woz': check_woz, 'wo2': check_wo2,
          'strikeforce': check_strikeforce, 'pack': check_pack}


def check(gid, path):
    """A Check for any file or folder the player may point at; what cannot be read is a "no", never an error."""
    try:
        return CHECKS[gid](path)
    except (OSError, ValueError, KeyError, IndexError, struct.error, RecursionError, SystemExit) as ex:
        return I.Check(gid, path).fail('cannot be read as this game (%s)' % (str(ex) or type(ex).__name__))


# ---- finding --------------------------------------------------------------------------------------------------------------
def ps3_serial(path):
    """The serial number of a PS3 disc (image or folder), or ''."""
    import empires
    try:
        if os.path.isdir(path):
            with open(os.path.join(path, 'PS3_GAME', 'PARAM.SFO'), 'rb') as f:
                return I.sfo_values(f.read()).get('TITLE_ID', '')
        with open(path, 'rb') as f:
            at, size = empires._iso_files(f)['PS3_GAME/PARAM.SFO'][0]
            f.seek(at)
            return I.sfo_values(f.read(size)).get('TITLE_ID', '')
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return ''


def disc_is(path):
    """The game id of a disc image, or None. Reads its directory and a few small files."""
    try:
        with open(path, 'rb') as f:
            f.seek(16 * 2048)
            iso = f.read(6)[1:6] == b'CD001'
    except OSError:
        return None
    if iso:
        serial = ps3_serial(path)
        # An Xbox 360 disc has a small ordinary disc in front, with the film that says "wrong player".
        order = (('empires',) if serial == I.EMPIRES_ID else ('strikeforce',)) if serial else ('ps2', 'jp_ps2', 'x360', 'wo2')
    else:
        order = ('x360', 'wo2')
    return next((g for g in order if check(g, path).ok), None)


def steam_folders():
    """The game folders of every Steam library."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            root = winreg.QueryValueEx(k, 'SteamPath')[0]
        with open(os.path.join(root, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f:
            libraries = [m.replace('\\\\', '\\') for m in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    except (ImportError, OSError):
        return []
    return [d for lib in [root] + libraries for d in folders_in(os.path.join(lib, 'steamapps', 'common'))]


def installed_folders():
    """The folders Windows has on record for installed programs."""
    try:
        import winreg
    except ImportError:
        return []
    out, key = [], r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as k:
                    names = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
                    for name in names:
                        try:
                            with winreg.OpenKey(k, name) as one:
                                out.append(str(winreg.QueryValueEx(one, 'InstallLocation')[0]).strip('" '))
                        except OSError:
                            pass
            except OSError:
                pass
    return [p for p in out if p]


def folders_in(path):
    try:
        with os.scandir(path) as it:
            return sorted(e.path for e in it if e.is_dir())
    except OSError:
        return []


def images_in(path):
    try:
        with os.scandir(path) as it:
            return sorted(e.path for e in it if e.name.lower().endswith('.iso') and e.is_file())
    except OSError:
        return []


def find(wanted, near=()):
    """{game id: path} for the wanted ids. near: folders whose own files and folders are looked at."""
    out = {}

    def folder(path):
        for g in folder_is(path):
            if g in wanted:
                out.setdefault(g, os.path.normpath(path))
    near = [p for p in {os.path.normcase(os.path.abspath(p)): os.path.abspath(p) for p in near}.values() if os.path.isdir(p)]
    for path in [p for n in near for p in [n] + folders_in(n)] + steam_folders() + installed_folders():
        folder(path)
    for path in [p for n in near for p in images_in(n)]:
        if any(g in wanted and g not in out for g in ('ps2', 'jp_ps2', 'x360', 'empires', 'strikeforce', 'wo2')):
            g = disc_is(path)
            if g in wanted:
                out.setdefault(g, path)
    return out
