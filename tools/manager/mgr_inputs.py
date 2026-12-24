"""Checks of the player's inputs for the DW6 Overhaul manager: PC game folder, PS2 disc, Xbox 360 disc,
Japanese PC release, Japanese PS2 disc, Empires PS3 disc, ffmpeg, GPU tools and fonts. The PS2 and Xbox 360 discs may be disc images or extracted
folders of the disc's files. Each check returns a Check (ok, title, details, warnings, info).

Only reads: nothing here writes to the inputs. Standard library only.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
for _d in ('', 'ps2', 'x360', 'audio', 'linkdata', 'ps3'):
    _p = os.path.join(TOOLS, _d) if _d else TOOLS
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ---------------------------------------------------------------------------------------------- known inputs
# PC: the English PC release (DW6_WIN.exe with the LINKDATA_UK.IDX/.BIN data files). It is identified by the exe
# alone: the DLL keys on the PE timestamp (src/game/game.h kPeTimestamp), the manager also checks the hash.
PE_TIMESTAMP = 0x48B40000
# sha256 of the stock DW6_WIN.exe with the Large Address Aware bit (0x20 in the COFF characteristics) cleared;
# the LAA-patched exe differs from the stock one in that single byte only.
PC_EXE_SHA256 = '21192a84bd52895f7841a133c1fd153503f157d2d1b8068eca589f5a48991e63'
PC_EXE_SIZE = 3555328
PC_LINKDATA = {'LINKDATA_UK.IDX': 23940, 'LINKDATA_UK.BIN': 1720356864}
IMAGE_FILE_LARGE_ADDRESS_AWARE = 0x0020

# PS2: the North American disc. The converters read fixed offsets in this ELF and numbered LINKDATA entries
# (docs/features.md, "Why only the US PS2 release is known to work").
PS2_KNOWN = {
    'SLUS-21774': {'elf': 'SLUS_217.74',
                   'elf_sha256': '0bc305a7163a179cd35ca8150a0e3a7e3201abeb3e1f40ea1c6142d589e0f4e5',
                   'linkdata_entries': 1463, 'region': 'North America (NTSC-U)'},
}
# Serial prefix -> region (general PS2 numbering). Only SLUS-21774 is supported.
PS2_PREFIX = {'SLUS': 'North America (NTSC-U)', 'SCUS': 'North America (NTSC-U)',
              'SLES': 'Europe (PAL)', 'SCES': 'Europe (PAL)', 'SCED': 'Europe (PAL)',
              'SLPM': 'Japan (NTSC-J)', 'SLPS': 'Japan (NTSC-J)', 'SCPS': 'Japan (NTSC-J)',
              'SLKA': 'Korea (NTSC-K)', 'SCKA': 'Korea (NTSC-K)', 'SLAJ': 'Asia (NTSC-J)', 'SCAJ': 'Asia (NTSC-J)'}
PS2_OTHER_REGION = ('Only the North American disc (SLUS-21774) is supported. The converters read the PS2 program '
                    'file (SLUS_217.74) at fixed offsets (Musou tables, names, stage titles, animation code) and '
                    'take numbered LINKDATA entries; another region has a different program file, other offsets '
                    'and possibly other entry numbers and text. No other region has been tried.')

X360_MOVIES = 192

# PS3: Dynasty Warriors 6: Empires. The converters take numbered LINKDATA entries of the European disc.
EMPIRES_ID = 'BLES00540'
EMPIRES_IDX_SHA256 = 'a1bfd0077a3fba12a19683de707a345095a229113782c43ab1c37cc2eacca88f'     # its LINKDATA.IDX
EMPIRES_BODY = 2182                     # Meng Huo's body: a look into LINKDATA.BIN
PS3_PREFIX = {'BLES': 'Europe', 'BCES': 'Europe', 'BLUS': 'North America', 'BCUS': 'North America', 'BLJM': 'Japan',
              'BLJS': 'Japan', 'BCJS': 'Japan', 'BLAS': 'Asia', 'BCAS': 'Asia', 'BLKS': 'Korea', 'BCKS': 'Korea',
              'NPEB': 'Europe, download version', 'NPUB': 'North America, download version',
              'NPJB': 'Japan, download version'}


class Check:
    def __init__(self, what, path):
        self.what, self.path = what, path
        self.ok = False
        self.title = ''
        self.details = []
        self.warnings = []
        self.info = {}

    def fail(self, title, *details):
        self.ok, self.title = False, title
        self.details += list(details)
        return self

    def good(self, title, *details):
        self.ok, self.title = True, title
        self.details += list(details)
        return self

    def lines(self):
        out = ['%s: %s %s' % (self.what, 'OK  ' if self.ok else 'NO  ', self.title)]
        out += ['    ' + d for d in self.details]
        out += ['    warning: ' + w for w in self.warnings]
        return out

    def __repr__(self):
        return '\n'.join(self.lines())


def sha256_file(p, mask=None):
    """sha256 of a file; mask = {offset: and-mask} applied to single bytes (the LAA bit)."""
    h = hashlib.sha256()
    pos = 0
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            if mask:
                hit = [(o - pos, m) for o, m in mask.items() if pos <= o < pos + len(b)]
                if hit:
                    b = bytearray(b)
                    for o, m in hit:
                        b[o] &= m
                    b = bytes(b)
            h.update(b)
            pos += len(b)
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------- PC game
def pe_header(exe):
    """(pe offset, timestamp, characteristics) of a PE file, or None."""
    with open(exe, 'rb') as f:
        d = f.read(4096)
    if d[:2] != b'MZ' or len(d) < 0x40:
        return None
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    if pe + 24 > len(d) or d[pe:pe + 4] != b'PE\0\0':
        return None
    return pe, struct.unpack_from('<I', d, pe + 8)[0], struct.unpack_from('<H', d, pe + 22)[0]


def check_pc(folder):
    c = Check('PC game', folder)
    if not folder or not os.path.isdir(folder):
        return c.fail('choose the folder that holds DW6_WIN.exe')
    exe = os.path.join(folder, 'DW6_WIN.exe')
    if not os.path.isfile(exe):
        return c.fail('DW6_WIN.exe not found in this folder')
    h = pe_header(exe)
    if not h:
        return c.fail('DW6_WIN.exe is not a Windows program file')
    pe, ts, chars = h
    c.info.update(exe=exe, pe_offset=pe, laa=bool(chars & IMAGE_FILE_LARGE_ADDRESS_AWARE), timestamp=ts)
    digest = sha256_file(exe, {pe + 22: 0xFF & ~IMAGE_FILE_LARGE_ADDRESS_AWARE})
    c.info['exe_sha256_masked'] = digest
    if ts != PE_TIMESTAMP:
        # size and hash in the message itself: a screenshot of it is then enough to identify the build
        return c.fail('unknown DW6_WIN.exe build (PE timestamp 0x%08X, expected 0x%08X; %d bytes, SHA-256 %s)'
                      % (ts, PE_TIMESTAMP, os.path.getsize(exe), digest),
                      'The overhaul patches fixed addresses of one DW6_WIN.exe build (PE timestamp 0x%08X). '
                      'Another build only gets the generic Direct3D 9 / DirectInput features, and the content '
                      'converters cannot read it. Please report this line, and where your copy of the game came '
                      'from, on the mod page.' % PE_TIMESTAMP)
    if digest != PC_EXE_SHA256:
        c.warnings.append('DW6_WIN.exe has the right build stamp but other bytes than the tested exe '
                          '(sha256 with the LAA bit cleared %s...): patched by another tool?' % digest[:16])
    for n, size in PC_LINKDATA.items():
        p = os.path.join(folder, n)
        if not os.path.isfile(p):
            return c.fail('%s not found' % n, 'The English PC release keeps its data in LINKDATA_UK.IDX/.BIN.')
        if os.path.getsize(p) != size:
            c.warnings.append('%s is %d bytes, the tested release has %d' % (n, os.path.getsize(p), size))
    c.info['dinput8_present'] = os.path.isfile(os.path.join(folder, 'dinput8.dll'))
    c.info['reshade_present'] = reshade_present(folder)
    c.info['mods_present'] = os.path.isdir(os.path.join(folder, 'mods'))
    c.info['exe_match'] = digest == PC_EXE_SHA256
    return c.good('DW6_WIN.exe: %s (PE timestamp 0x%08X%s)%s' % (
                      'the tested build' if c.info['exe_match'] else 'the tested build stamp', ts,
                      ', sha256 %s... matches' % digest[:12] if c.info['exe_match'] else ', other bytes: see the note',
                      ', Large Address Aware already set' if c.info['laa'] else ''),
                  *(['dinput8.dll is already present (it is backed up before the overhaul one replaces it)']
                    if c.info['dinput8_present'] else []))


# ---------------------------------------------------------------------------------------------- PS2 disc
def _iso_root(path):
    """{NAME: (absolute sector, size)} over both layers, plus whether layer 1 was found."""
    import movies
    with open(path, 'rb') as f:
        out = movies.iso_files(f, 0)
        dual = True
        try:
            l1 = movies.iso_files(f, movies.L1_BASE)
        except (ValueError, struct.error):
            l1, dual = {}, False
        for k, v in l1.items():
            out.setdefault(k, v)
    return {k.upper(): v for k, v in out.items()}, dual


def _read_iso_file(path, sec_size, limit=None):
    sec, size = sec_size
    with open(path, 'rb') as f:
        f.seek(sec * 2048)
        return f.read(size if limit is None else min(size, limit))


def parse_system_cnf(text):
    """(serial 'SLUS-21774', elf name 'SLUS_217.74', vmode) from SYSTEM.CNF, or Nones."""
    boot, vmode = None, None
    for line in text.splitlines():
        k, _, v = line.partition('=')
        k, v = k.strip().upper(), v.strip()
        if k == 'BOOT2':
            boot = v
        elif k == 'VMODE':
            vmode = v
    if not boot:
        return None, None, vmode
    elf = boot.replace('\\', '/').split('/')[-1].split(':')[-1].split(';')[0].upper()
    serial = None
    if len(elf) == 11 and elf[4] == '_' and elf[8] == '.':
        serial = '%s-%s%s' % (elf[:4], elf[5:8], elf[9:11])
    return serial, elf, vmode


def check_ps2(path):
    c = Check('PS2 disc', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the PS2 disc image (.iso) or the folder with the disc\'s files')
    try:
        if os.path.isdir(path):
            c.info['kind'] = 'folder'
            names = {n.upper(): n for n in os.listdir(path)}
            if 'SYSTEM.CNF' not in names:
                return c.fail('no SYSTEM.CNF in this folder (not the root of a PS2 disc)')
            cnf = open(os.path.join(path, names['SYSTEM.CNF']), 'rb').read().decode('latin1')

            def elf_bytes(n):
                return open(os.path.join(path, names[n]), 'rb').read() if n in names else None
            have_linkdata = 'LINKDATA.IDX' in names and 'LINKDATA.BIN' in names
            import disc_extract     # the root files build_all's base.ps2_disc copies from a folder
            folder_missing = [n for n in disc_extract.DEFAULT if n not in disc_extract.MOVIES_ONLY and n not in names]
            dual = None
        else:
            c.info['kind'] = 'iso'
            with open(path, 'rb') as f:
                f.seek(16 * 2048)
                pvd = f.read(2048)
            if pvd[1:6] != b'CD001':
                return c.fail('not an ISO 9660 disc image (no volume descriptor at sector 16)',
                              'Use a plain .iso dump of the DVD (BIN/CUE, CSO, CHD and other compressed images '
                              'are not read).')
            c.info['volume_id'] = pvd[40:72].decode('latin1').strip()
            root, dual = _iso_root(path)
            if 'SYSTEM.CNF' not in root:
                return c.fail('no SYSTEM.CNF in the disc root: not a PS2 game disc')
            cnf = _read_iso_file(path, root['SYSTEM.CNF'], 4096).decode('latin1')

            def elf_bytes(n):
                return _read_iso_file(path, root[n]) if n in root else None
            have_linkdata = 'LINKDATA.IDX' in root and 'LINKDATA.BIN' in root
    except OSError as ex:
        return c.fail('cannot read: %s' % ex)
    serial, elf, vmode = parse_system_cnf(cnf)
    c.info.update(serial=serial, elf=elf, vmode=vmode, dual_layer=dual)
    region = PS2_PREFIX.get((serial or '')[:4], 'unknown region')
    if not serial:
        return c.fail('SYSTEM.CNF names no PS2 program file (BOOT2): not a PS2 game disc')
    known = PS2_KNOWN.get(serial)
    if not known:
        return c.fail('%s, %s%s: not supported' % (serial, region, ', %s' % vmode if vmode else ''),
                      PS2_OTHER_REGION)
    data = elf_bytes(known['elf'])
    if data is None:
        return c.fail('%s: the program file %s is missing' % (serial, known['elf']))
    digest = hashlib.sha256(data).hexdigest()
    c.info['elf_sha256'] = digest
    if digest != known['elf_sha256']:
        return c.fail('%s, but its program file differs from the tested disc (sha256 %s...)' % (serial, digest[:16]),
                      'The converters read fixed offsets in this file; another revision of the disc would need '
                      'them checked first.')
    if not have_linkdata:
        return c.fail('%s: LINKDATA.IDX/.BIN missing from the disc root' % serial)
    if c.info['kind'] == 'folder' and folder_missing:
        return c.fail('%s: the folder lacks %s' % (serial, ', '.join(folder_missing)),
                      'Copy every file of the disc\'s root into the folder (the voices, music and sound effects are '
                      'read from them), or use the disc image.')
    if c.info['kind'] == 'iso':
        c.info['movies_ok'] = bool(dual)
        if not dual:
            c.warnings.append('no second layer found: the PS2 movies (LINKMOV1 is on layer 1) cannot be converted; '
                              'the rest works. Use a full dual-layer dump.')
    else:
        import movies
        ok, why = movies.folder_status(path)
        c.info['movies_ok'] = ok
        if not ok:
            if why != movies.MISSING_L1:
                why += ' (the PS2 movies need LINKMOV0.BIN/.IDX and LINKMOV1.BIN/.IDX, or the full dual-layer ISO)'
            c.warnings.append(why + '. The PS2 content, voices and music work from this folder.')
    return c.good('%s, %s, %s: the tested disc%s' % (serial, region, vmode or '?',
                                                    ' (extracted folder)' if c.info['kind'] == 'folder' else ''))


# ---------------------------------------------------------------------------------------------- Xbox 360 disc
def manifest_copy_sizes():
    """{movieNNN.wmv: size} for the 360 movies, from tools/manifest.tsv (class copy)."""
    out = {}
    p = os.path.join(TOOLS, 'manifest.tsv')
    if os.path.exists(p):
        for line in open(p, encoding='utf-8'):
            if line.startswith('#'):
                continue
            parts = line.rstrip('\n').split('\t')
            if len(parts) >= 4 and parts[3] == 'copy' and parts[0].startswith('movie/'):
                out[parts[0][6:].lower()] = int(parts[1])
    return out


def check_x360(path):
    c = Check('Xbox 360 disc', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the Xbox 360 disc image (.iso) or the folder with the disc\'s files')
    import extract_movies as xm
    if os.path.isdir(path):
        c.info['kind'] = 'folder'
        try:
            names = {n.lower() for n in os.listdir(path)}
            if 'default.xex' not in names:
                return c.fail('no default.xex in this folder (not the root of an Xbox 360 disc)')
            files = xm.folder_movies(path)
        except OSError as ex:
            return c.fail('cannot read: %s' % ex)
        movies = {n.lower(): v[1] for n, v in files.items()}
    else:
        c.info['kind'] = 'iso'
        try:
            with open(path, 'rb') as f:
                try:
                    base = xm.find_partition(f)
                except SystemExit:
                    return c.fail('not an Xbox 360 game image (no XDVDFS volume)')
                files = xm.list_files(f, base)
        except OSError as ex:
            return c.fail('cannot read: %s' % ex)
        movies = {k.rsplit('/', 1)[1].lower(): v[1] for k, v in files.items()
                  if k.lower().startswith('/movie/') and k.lower().endswith('.wmv')}
    if not movies:
        return c.fail('no movie folder: not the Dynasty Warriors 6 disc')
    expect = manifest_copy_sizes()
    same = sum(1 for n, s in movies.items() if expect.get(n) == s)
    c.info.update(movies=len(movies), size_match=same, bytes=sum(movies.values()))
    names_ok = all(('movie%03d.wmv' % i) in movies for i in range(X360_MOVIES))
    if not names_ok:
        return c.fail('%d movies, but not movie000-191: not the Dynasty Warriors 6 disc' % len(movies))
    if expect and same != len(expect):
        c.warnings.append('%d of %d movie sizes match the tested disc (another region or revision?); they are '
                          'still copied, and the size check in the verify pass will list the others'
                          % (same, len(expect)))
    return c.good('%d movies, %.1f GB%s%s' % (len(movies), c.info['bytes'] / 1e9,
                                               ', all sizes match the tested disc' if expect and same == len(expect) else '',
                                               ' (extracted folder)' if c.info['kind'] == 'folder' else ''))


# ---------------------------------------------------------------------------------------------- Japanese PC
def check_jp(folder):
    c = Check('Japanese PC release', folder)
    import jp_extract
    r = jp_extract.identify(folder)
    c.warnings += r['warnings']
    c.info['kind'] = r['kind']
    return c.good(r['message']) if r['ok'] else c.fail(r['message'] or 'not usable')


# ---------------------------------------------------------------------------------------------- Japanese PS2
def check_jp_ps2(path):
    """The Japanese PS2 release, Shin Sangoku Musou 5 Special (either of its two discs, or a folder with its
    LINKVOI.IDX/.BIN): only its voice archive is read, for the Japanese voices (all of them without the Japanese
    PC release, else the PS2-only lines), and its sound archive LINKSE.IDX/.BIN for the battle shouts (a folder
    without it is accepted: the shouts then stay English). It is a separate input from the PS2 disc, which must stay the North
    American one (check_ps2)."""
    c = Check('Japanese PS2 disc', path)
    import jp_extract
    r = jp_extract.identify_ps2(path)
    c.warnings += r['warnings']
    c.info.update(kind=r['kind'], disc=r['disc'])
    return c.good(r['message']) if r['ok'] else c.fail(r['message'] or 'not usable')


# ---------------------------------------------------------------------------------------------- Empires (PS3)
def sfo_values(d):
    """{key: text} of a PS3 PARAM.SFO."""
    if d[:4] != b'\0PSF':
        return {}
    keys, data, n = struct.unpack_from('<3I', d, 8)
    out = {}
    for i in range(n):
        k, fmt, size, _max, at = struct.unpack_from('<HHIII', d, 20 + 16 * i)
        if fmt == 0x0204:
            name = d[keys + k:d.index(b'\0', keys + k)].decode('latin1')
            out[name] = d[data + at:data + at + size].rstrip(b'\0').decode('utf-8', 'replace')
    return out


def check_empires(path):
    """The PS3 disc of Dynasty Warriors 6: Empires, as a decrypted image, a folder of the disc's files, or a folder
    with its LINKDATA.IDX/.BIN. Only the European disc has been tried. info['source'] is what the converters get."""
    c = Check('Empires PS3 disc', path)
    if not path or not os.path.exists(path):
        return c.fail('choose the PS3 disc image (.iso) or the folder with the disc\'s files')
    import empires
    only = ('Only the European disc (BLES-00540) of Dynasty Warriors 6: Empires is supported: the converters take '
            'numbered entries of its data file, and no other version has been tried.')
    try:
        if os.path.isdir(path):
            usr = os.path.join(path, 'PS3_GAME', 'USRDIR')
            source = usr if os.path.isdir(usr) else path
            sfo = os.path.join(path, 'PS3_GAME', 'PARAM.SFO')
            info = sfo_values(open(sfo, 'rb').read()) if os.path.isfile(sfo) else {}
            idx = os.path.join(source, 'LINKDATA.IDX')
            if not os.path.isfile(idx) or not os.path.isfile(os.path.join(source, 'LINKDATA.BIN')):
                return c.fail('not supported: no PS3_GAME\\USRDIR\\LINKDATA.IDX and .BIN in this folder', only)
            idx = open(idx, 'rb').read()
        else:
            source = path
            with open(path, 'rb') as f:
                files = empires._iso_files(f)

                def part(name):
                    out = b''
                    for at, size in files.get(name, ()):
                        f.seek(at)
                        out += f.read(size)
                    return out
                info, idx = sfo_values(part('PS3_GAME/PARAM.SFO')), part('PS3_GAME/USRDIR/LINKDATA.IDX')
                if not any(n.startswith('PS3_GAME/') for n in files):
                    return c.fail('not a PS3 game disc: not supported', only)
        serial = info.get('TITLE_ID', '')
        c.info.update(source=source, serial=serial)
        if serial and serial != EMPIRES_ID:
            return c.fail('%s, %s-%s, %s: not supported' % (info.get('TITLE', 'another game').strip(), serial[:4], serial[4:],
                                                          PS3_PREFIX.get(serial[:4], 'unknown region')), only)
        if hashlib.sha256(idx).hexdigest() != EMPIRES_IDX_SHA256:
            return c.fail('the data file list differs from the tested disc: not supported', 'The image may still be '
                          'encrypted (it has to be a decrypted one) or damaged.' if serial else only)
        if empires.Archive(source).load(EMPIRES_BODY)[:4] not in (b'G1M_', b'_M1G'):
            return c.fail('the data file cannot be read: not supported', 'The image is still encrypted (it has to be a '
                          'decrypted one) or damaged.')
    except (OSError, ValueError, struct.error, IndexError, RecursionError) as ex:
        return c.fail('not a readable PS3 disc: not supported (%s)' % ex, only)
    return c.good('BLES-00540, Europe: the tested disc%s' % (' (folder)' if os.path.isdir(path) else ''))


# ---------------------------------------------------------------------------------------------- tools
def find_ffmpeg(arg=None):
    import build_all
    return build_all.find_ffmpeg(arg)


def check_ffmpeg(arg=None):
    """The release bundles bin\\ffmpeg.exe, so the player is never asked for it; --ffmpeg overrides it."""
    c = Check('ffmpeg', arg)
    p = find_ffmpeg(arg)
    if not p:
        return c.fail('not found: bin\\ffmpeg.exe is part of the release (needed for the PS2 voices, music and '
                      'movies); in a checkout give --ffmpeg or put it on PATH')
    c.info['path'] = p
    return c.good(p)


def gpu_tools(release_dir=REPO):
    """(dw6tex.exe, realesrgan-ncnn-vulkan.exe) or Nones: what tools/upscale needs for a local GPU run."""
    tex = os.environ.get('DW6TEX') or next((p for p in (os.path.join(release_dir, 'bin', 'dw6tex.exe'),
                                                        os.path.join(release_dir, 'build', 'x86', 'Release', 'dw6tex.exe'))
                                            if os.path.isfile(p)), None)
    esr = os.environ.get('DW6_ESRGAN') or next((p for p in (os.path.join(release_dir, 'external', 'realesrgan',
                                                                         'realesrgan-ncnn-vulkan.exe'),)
                                                if os.path.isfile(p)), None)
    return tex if tex and os.path.isfile(tex) else None, esr if esr and os.path.isfile(esr) else None


def check_gpu():
    c = Check('GPU upscaler', None)
    tex, esr = gpu_tools()
    c.info.update(dw6tex=tex, esrgan=esr)
    if not tex:
        return c.fail('dw6tex.exe not found: download it from %s (a separate file, not in the zip) and put it in '
                      '%s, or build it in a checkout (`cmake --build build/x86 --config '
                      'Release --target dw6tex`), or set DW6TEX' % ('https://github.com/bses2018/DW6-Overhaul/releases', os.path.join(REPO, 'bin')))
    if not esr:
        return c.fail('realesrgan-ncnn-vulkan.exe not found: unpack realesrgan-ncnn-vulkan (with its models folder) '
                      'into %s, or set DW6_ESRGAN; see docs/re/texture_upscale.md'
                      % os.path.join(REPO, 'external', 'realesrgan'))
    return c.good('dw6tex.exe + Real-ESRGAN found (the run takes hours on a modern GPU)')


RESHADE_URL = 'https://reshade.me/#download'


def reshade_present(folder):
    """ReShade for Direct3D 9 sits in the game folder as d3d9.dll (its add-on and regular builds cannot be told
    apart by the file: both have the add-on code, the regular one loads fewer add-ons)."""
    return bool(folder) and os.path.isfile(os.path.join(folder, 'd3d9.dll'))


def check_fonts():
    import build_all
    c = Check('Fonts', None)
    miss = build_all.missing_fonts()
    c.info['missing'] = miss
    if miss:
        return c.fail('missing: %s' % ', '.join(miss),
                      'The PS2 UI banks (Free Mode names, station banners, officer names) are drawn with these '
                      'fonts; without them those three steps are skipped. Courgette and Varela Round come with '
                      'the manager (tools\\fonts); Ink Free, Palatino Linotype, Segoe Print and Verdana come with '
                      'Windows 10/11. Install the missing ones and run the install again.')
    return c.good('all %d UI fonts available (Courgette and Varela Round from tools\\fonts when not installed)'
                  % len(build_all.FONTS))
