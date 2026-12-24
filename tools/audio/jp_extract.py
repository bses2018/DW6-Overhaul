"""Take the Japanese voice bank out of the player's own Japanese PC release (Shin Sangoku Musou 5, 2008).

    python -I tools/audio/jp_extract.py check   <folder>
    python -I tools/audio/jp_extract.py extract <folder> <out dir>      writes voice_jp.bin + voiceidx_jp.bin
    python -I tools/audio/jp_extract.py ps2check   <disc>
    python -I tools/audio/jp_extract.py ps2extract <disc> <out dir>  writes LINKVOI.IDX + LINKVOI.BIN (+ SYSTEM.CNF)
    python -I tools/audio/jp_extract.py seextract    <folder> <out dir>  writes se_jp.bin + seidx_jp.bin
    python -I tools/audio/jp_extract.py ps2seextract <disc> <out dir>    writes LINKSE.IDX + LINKSE.BIN

<folder> is either
  - the installed Japanese PC game folder (LINKDATA.IDX + LINKDATA.BIN; any LINKDATA*.IDX name is accepted), or
  - a folder that already holds voice_jp.bin + voiceidx_jp.bin (from an earlier extraction).

The Japanese LINKDATA has 1,571 entries (the English PC one 1,572; docs/re/voices.md "Japanese PC voices"):
entry 3 is the voice index (32,144 bytes, the same layout as the English PC index) and entry 1570 the bank
(210,385,680 bytes on the release this was checked with; 4,016 KOVS/Ogg Vorbis clips). The checks are: the entry
count, the index size and the bank's KOVS magic. A bank of another size is reported but accepted (another
pressing may differ). Nothing is redistributed: the files come from the player's own copy.

<disc> (ps2check / ps2extract) is the Japanese PS2 release, Shin Sangoku Musou 5 Special (SLPM-55082/55083, two
DVDs): either disc image (.iso), or a folder holding its root files LINKVOI.IDX + LINKVOI.BIN. Both discs carry
the same LINKVOI voice archive (byte-identical; the discs differ only in their movies). Its 4,601 entries are the
US disc's (SLUS-21774) entries in Japanese, id for id, so voice_port.py jpbank --jp-ps2 takes the Japanese audio of
the PS2-only lines from it (docs/re/voices.md, "Japanese PS2 voices"), and with --jp-ps2-only every Japanese clip,
the PC lines included ("Japanese voices from the PS2 disc alone"). The checks are SYSTEM.CNF's BOOT2 program
(SLPM_550.82), the LNKV magic, the entry count and the sample rate; an index with another hash is reported but
accepted (jpbank then checks the layout against the Japanese PC bank, or with --jp-ps2-only the English bank).

seextract / ps2seextract take the sound-effect bank, which holds the battle shouts and grunts, for se_port.py
(docs/re/voices.md, "Battle shouts and grunts"). In the Japanese LINKDATA the two entries are found by their content
(an index of 134 rows, a bank with _HBW/_DBW at those rows), not by number: they are entries 1 and 2 in both the
English and the Japanese release (checked 2026-12-23). <folder> may also hold ready-made se_jp.bin + seidx_jp.bin. On
the disc they are LINKSE.IDX/.BIN (either disc). When a source has no usable sound bank, both print why, write nothing
and exit 0: the shouts then stay English and the dialogue is not affected.
Standard library only.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'linkdata'))
import linkdata  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import movies  # noqa: E402  (ISO 9660 root reader)

JP_COUNT = 1571
IDX_ENTRY, IDX_SIZE = 3, 32144
BANK_ENTRY, BANK_SIZE = 1570, 210385680
FILES = ('voice_jp.bin', 'voiceidx_jp.bin')

# The Japanese PS2 release, Shin Sangoku Musou 5 Special (checked: both discs, 2026-12-23)
PS2_ELF = 'SLPM_550.82'                      # SYSTEM.CNF BOOT2 of both discs
PS2_DISC_TAG = {'SLP55082.BIN': 'disc 1', 'SLP55083.BIN': 'disc 2'}
PS2_IDX_SHA256 = 'f0301cd92b7335b1aef03fdded6f602f4fca62ce6c0760d9d1ef9ba25107f263'
US_IDX_SHA256 = '1490e6c3fff98bd594a4208032991a920380dad281e16d6f85b1e7eeb84bf2a1'   # SLUS-21774 (English)
PS2_IDX_SIZE, PS2_BIN_SIZE, PS2_COUNT, PS2_RATE = 73632, 369033216, 4601, 22050
PS2_FILES = ('LINKVOI.IDX', 'LINKVOI.BIN')

# Sound-effect banks (battle shouts and grunts)
SE_ROWS = 134                                # 67 pairs of _HBW header + _DBW data
SE_FILES = ('seidx_jp.bin', 'se_jp.bin')
PS2_SE_FILES = ('LINKSE.IDX', 'LINKSE.BIN')
PS2_SE_COUNT = 314                           # 157 pairs of IECS header + PS-ADPCM body
PS2_SE_IDX_SHA256 = '0ba75170e6d4235049d51efdae3fbd12607508be4a5e1afd43a04e79a1867c27'
US_SE_IDX_SHA256 = 'a5a609666fad7a4c5ee630c35d8e59982b600bac193ed96c6c4fb3bd4cf56892'      # SLUS-21774 (English)


def _linkdata_idx(folder):
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    for n in sorted(names):
        u = n.upper()
        if u.startswith('LINKDATA') and u.endswith('.IDX'):
            for ext in ('.BIN', '.bin', '.Bin'):
                if os.path.isfile(os.path.join(folder, n[:-4] + ext)):
                    return os.path.join(folder, n), os.path.join(folder, n[:-4] + ext)
    return None


def _open(idx, binp):
    return linkdata.HDArchive(open(idx, 'rb').read(), linkdata.Slice(binp, 0, os.path.getsize(binp)), '<')


def identify(folder):
    """{'ok': bool, 'kind': 'files'|'linkdata'|None, 'message': str, 'warnings': [...]}"""
    r = {'ok': False, 'kind': None, 'message': '', 'warnings': []}
    if not folder or not os.path.isdir(folder):
        r['message'] = 'not a folder'
        return r
    if all(os.path.isfile(os.path.join(folder, f)) for f in FILES):
        r['kind'] = 'files'
        bank = os.path.join(folder, 'voice_jp.bin')
        idx = os.path.join(folder, 'voiceidx_jp.bin')
        with open(bank, 'rb') as f:
            magic = f.read(4)
        if magic != b'KOVS':
            r['message'] = 'voice_jp.bin does not start with KOVS'
            return r
        if os.path.getsize(idx) != IDX_SIZE:
            r['message'] = 'voiceidx_jp.bin is %d bytes, expected %d' % (os.path.getsize(idx), IDX_SIZE)
            return r
        if os.path.getsize(bank) != BANK_SIZE:
            r['warnings'].append('voice_jp.bin is %d bytes (checked release: %d)' % (os.path.getsize(bank), BANK_SIZE))
        r['ok'], r['message'] = True, 'ready-made voice_jp.bin + voiceidx_jp.bin'
        return r
    pair = _linkdata_idx(folder)
    if not pair:
        r['message'] = 'neither LINKDATA.IDX/.BIN nor voice_jp.bin + voiceidx_jp.bin found'
        return r
    r['kind'] = 'linkdata'
    try:
        arc = _open(*pair)
    except (OSError, ValueError, struct.error) as ex:
        r['message'] = 'LINKDATA not readable: %s' % ex
        return r
    n = len(arc.entries)
    if n != JP_COUNT:
        r['message'] = ('LINKDATA has %d entries, the Japanese release has %d%s' %
                        (n, JP_COUNT, ' (this looks like the English PC release)' if n == 1572 else ''))
        return r
    ie, be = arc.entries[IDX_ENTRY], arc.entries[BANK_ENTRY]
    if ie.size != IDX_SIZE:
        r['message'] = 'entry %d is %d bytes, expected the %d-byte voice index' % (IDX_ENTRY, ie.size, IDX_SIZE)
        return r
    head = arc.bin.read_at(be.offset, 4) if not be.zsize else arc.read(be)[:4]   # stored: read 4 bytes only
    if head != b'KOVS':
        r['message'] = 'entry %d is not a KOVS voice bank' % BANK_ENTRY
        return r
    if be.size != BANK_SIZE:
        r['warnings'].append('voice bank is %d bytes (checked release: %d)' % (be.size, BANK_SIZE))
    r['ok'], r['message'] = True, 'Japanese PC LINKDATA (%d entries): voice index entry %d, bank entry %d' % (
        n, IDX_ENTRY, BANK_ENTRY)
    return r


def extract(folder, out):
    """Write voice_jp.bin + voiceidx_jp.bin into out. Raises ValueError when the folder is not usable."""
    r = identify(folder)
    if not r['ok']:
        raise ValueError('%s: %s' % (folder, r['message']))
    os.makedirs(out, exist_ok=True)
    if r['kind'] == 'files':
        import shutil
        for n in FILES:
            src, dst = os.path.join(folder, n), os.path.join(out, n)
            if os.path.abspath(src) != os.path.abspath(dst):
                shutil.copyfile(src, dst)
        return r
    arc = _open(*_linkdata_idx(folder))
    for entry, name in ((IDX_ENTRY, 'voiceidx_jp.bin'), (BANK_ENTRY, 'voice_jp.bin')):
        data = arc.read(arc.entries[entry])
        p = os.path.join(out, name)
        with open(p + '.part', 'wb') as f:
            f.write(data)
        os.replace(p + '.part', p)
    return r


# ---------------------------------------------------------------------------------------------- Japanese PS2
def _ps2_files(path):
    """('iso'|'folder', {NAME: read(limit=None) -> bytes}, {NAME: size}) of the disc's root files."""
    if os.path.isdir(path):
        names = {n.upper(): os.path.join(path, n) for n in os.listdir(path)}

        def opener(p):
            return lambda limit=None: open(p, 'rb').read(limit if limit is not None else -1)
        return 'folder', {k: opener(v) for k, v in names.items()}, {k: os.path.getsize(v) for k, v in names.items()}
    with open(path, 'rb') as f:
        root = {k.upper(): v for k, v in movies.iso_files(f, 0).items()}

    def opener(sec, size):
        def read(limit=None):
            with open(path, 'rb') as g:
                g.seek(sec * movies.SECTOR)
                return g.read(size if limit is None else min(size, limit))
        return read
    return 'iso', {k: opener(*v) for k, v in root.items()}, {k: v[1] for k, v in root.items()}


def identify_ps2(path):
    """{'ok', 'kind': 'iso'|'folder'|None, 'disc', 'message', 'warnings'} for the Japanese PS2 disc."""
    r = {'ok': False, 'kind': None, 'disc': None, 'message': '', 'warnings': []}
    if not path or not os.path.exists(path):
        r['message'] = 'choose a disc image (.iso) of Shin Sangoku Musou 5 Special, or a folder with its LINKVOI files'
        return r
    try:
        kind, files, sizes = _ps2_files(path)
    except (OSError, ValueError, struct.error) as ex:
        r['message'] = 'not readable as an ISO 9660 disc image or a folder: %s' % ex
        return r
    r['kind'] = kind
    if 'SYSTEM.CNF' in files:
        cnf = files['SYSTEM.CNF'](4096).decode('latin1')
        boot = [ln.partition('=')[2].strip() for ln in cnf.splitlines() if ln.partition('=')[0].strip().upper() == 'BOOT2']
        elf = boot[0].replace('\\', '/').split('/')[-1].split(':')[-1].split(';')[0].upper() if boot else ''
        if elf != PS2_ELF:
            r['message'] = ('SYSTEM.CNF boots %s, not %s: not Shin Sangoku Musou 5 Special%s'
                            % (elf or 'nothing', PS2_ELF, ' (this is the US disc: give it as the PS2 disc)'
                               if elf == 'SLUS_217.74' else ''))
            return r
    elif kind == 'iso':
        r['message'] = 'no SYSTEM.CNF in the disc root: not a PS2 game disc'
        return r
    r['disc'] = next((v for k, v in PS2_DISC_TAG.items() if k in files), None)
    missing = [n for n in PS2_FILES if n not in files]
    if missing:
        r['message'] = '%s missing%s' % (', '.join(missing), ' from the folder' if kind == 'folder' else '')
        return r
    idx = files['LINKVOI.IDX']()
    if idx[:4] != b'LNKV' or len(idx) < 16:
        r['message'] = 'LINKVOI.IDX is not an LNKV voice index'
        return r
    n = struct.unpack_from('<I', idx, 4)[0]
    if n != PS2_COUNT or len(idx) < 16 + 16 * n:
        r['message'] = 'LINKVOI.IDX has %d entries, the PS2 voice archive has %d' % (n, PS2_COUNT)
        return r
    ents = [struct.unpack_from('<IIII', idx, 16 + 16 * i) for i in range(n)]
    if any(e[3] != PS2_RATE for e in ents):
        r['message'] = 'LINKVOI.IDX: not every entry is %d Hz' % PS2_RATE
        return r
    need = max(e[0] * movies.SECTOR + e[2] for e in ents)
    if sizes['LINKVOI.BIN'] < need:
        r['message'] = 'LINKVOI.BIN is %d bytes, its index needs %d: an incomplete copy' % (sizes['LINKVOI.BIN'], need)
        return r
    digest = hashlib.sha256(idx).hexdigest()
    if digest == US_IDX_SHA256:
        r['message'] = 'this LINKVOI is the US disc\'s (English): give it as the PS2 disc'
        return r
    if digest != PS2_IDX_SHA256:
        r['warnings'].append('LINKVOI.IDX differs from the checked discs (another pressing?); voice_port.py checks '
                             'the layout when the bank is built')
    if sizes['LINKVOI.BIN'] != PS2_BIN_SIZE:
        r['warnings'].append('LINKVOI.BIN is %d bytes (checked discs: %d)' % (sizes['LINKVOI.BIN'], PS2_BIN_SIZE))
    r['ok'] = True
    r['message'] = 'Shin Sangoku Musou 5 Special%s (%s): LINKVOI voice archive, %d clips' % (
        ' ' + r['disc'] if r['disc'] else '', 'disc image' if kind == 'iso' else 'folder', n)
    return r


def extract_ps2(path, out):
    """Copy LINKVOI.IDX + LINKVOI.BIN (and SYSTEM.CNF when there is one) into out. A file already there with the
    same size is kept. Raises ValueError when the disc is not usable."""
    r = identify_ps2(path)
    if not r['ok']:
        raise ValueError('%s: %s' % (path, r['message']))
    kind, files, sizes = _ps2_files(path)
    if kind == 'iso':
        with open(path, 'rb') as f:
            where = {k.upper(): v for k, v in movies.iso_files(f, 0).items()}
    os.makedirs(out, exist_ok=True)
    for n in PS2_FILES + (('SYSTEM.CNF',) if 'SYSTEM.CNF' in files else ()):
        dst = os.path.join(out, n)
        src = os.path.join(path, next(x for x in os.listdir(path) if x.upper() == n)) if kind == 'folder' else None
        if src and os.path.abspath(src).lower() == os.path.abspath(dst).lower():
            continue
        if os.path.isfile(dst) and os.path.getsize(dst) == sizes[n] and (n != 'LINKVOI.IDX' or open(dst, 'rb').read() == files[n]()):
            continue
        with open(dst + '.part', 'wb') as o:
            if src:
                with open(src, 'rb') as i:
                    for chunk in iter(lambda: i.read(1 << 22), b''):
                        o.write(chunk)
            else:
                sec, left = where[n]
                with open(path, 'rb') as i:
                    i.seek(sec * movies.SECTOR)
                    while left:
                        chunk = i.read(min(left, 1 << 22))
                        if not chunk:
                            raise ValueError('%s: the disc image ends inside %s' % (path, n))
                        o.write(chunk)
                        left -= len(chunk)
        os.replace(dst + '.part', dst)
    return r


# ------------------------------------------------------------------------------- sound-effect banks (the shouts)
def se_rows(idx):
    """[(offset, size)] of a seidx.bin, or None when the bytes are not one."""
    if len(idx) < 8 + 8 * SE_ROWS or struct.unpack_from('<II', idx, 0) != (SE_ROWS, 0):
        return None
    rows = [struct.unpack_from('<II', idx, 8 + 8 * i) for i in range(SE_ROWS)]
    end = 0
    for off, size in rows:
        if off < end or not size:
            return None
        end = off + size
    return rows


def _find_se(arc):
    """(index entry, bank entry) of the sound-effect bank in a LINKDATA archive, by content; None when absent."""
    for ie in arc.entries:
        if not 8 + 8 * SE_ROWS <= ie.size <= 8 + 8 * SE_ROWS + 64:
            continue
        rows = se_rows(arc.read(ie))
        if not rows:
            continue
        need = rows[-1][0] + rows[-1][1]
        for be in arc.entries:
            if not need <= be.size < need + 0x800:
                continue
            if be.zsize:
                data = arc.read(be)

                def at(off, data=data):
                    return data[off:off + 4]
            else:
                def at(off, be=be):
                    return arc.bin.read_at(be.offset + off, 4)
            if all(at(off) == (b'_DBW' if i % 2 else b'_HBW') for i, (off, _) in enumerate(rows)):
                return ie, be
    return None


def _write(path, data):
    with open(path + '.part', 'wb') as f:
        f.write(data)
    os.replace(path + '.part', path)


def extract_se(folder, out):
    """Write seidx_jp.bin + se_jp.bin into out from the Japanese PC release. Returns (ok, message)."""
    ready = [os.path.join(folder, n) for n in SE_FILES]
    if all(os.path.isfile(p) for p in ready):
        idx, data = (open(p, 'rb').read() for p in ready)
        rows = se_rows(idx)
        if not rows or rows[-1][0] + rows[-1][1] > len(data):
            return False, 'seidx_jp.bin + se_jp.bin are not a sound-effect bank'
        what = 'ready-made se_jp.bin + seidx_jp.bin'
    else:
        pair = _linkdata_idx(folder)
        if not pair:
            return False, 'no LINKDATA.IDX/.BIN and no se_jp.bin + seidx_jp.bin in the folder'
        try:
            arc = _open(*pair)
            if len(arc.entries) != JP_COUNT:
                return False, 'LINKDATA has %d entries, the Japanese release has %d' % (len(arc.entries), JP_COUNT)
            hit = _find_se(arc)
            if not hit:
                return False, 'no sound-effect bank (%d _HBW/_DBW rows) found in LINKDATA' % SE_ROWS
            idx, data = arc.read(hit[0]), arc.read(hit[1])
        except (OSError, ValueError, struct.error) as ex:
            return False, 'LINKDATA not readable: %s' % ex
        what = 'Japanese PC LINKDATA: sound index entry %d, bank entry %d' % (hit[0].index, hit[1].index)
    os.makedirs(out, exist_ok=True)
    for n, d in zip(SE_FILES, (idx, data)):
        p = os.path.join(out, n)
        if os.path.abspath(p) != os.path.abspath(os.path.join(folder, n)):
            _write(p, d)
    return True, '%s (%d bytes)' % (what, len(data))


def check_se_ps2(idx, bin_size):
    """(ok, message, warnings) for a LINKSE.IDX."""
    if idx[:4] != b'SM4L' or len(idx) < 16:
        return False, 'LINKSE.IDX is not an SM4L index', []
    n = struct.unpack_from('<I', idx, 4)[0]
    if n != PS2_SE_COUNT or len(idx) < 16 + 16 * n:
        return False, 'LINKSE.IDX has %d entries, the PS2 sound archive has %d' % (n, PS2_SE_COUNT), []
    digest = hashlib.sha256(idx).hexdigest()
    if digest == US_SE_IDX_SHA256:
        return False, "this LINKSE is the US disc's (English)", []
    ents = [struct.unpack_from('<IIII', idx, 16 + 16 * i) for i in range(n)]
    if bin_size < max(e[0] * movies.SECTOR + e[2] for e in ents):
        return False, 'LINKSE.BIN is %d bytes, too short for its index: an incomplete copy' % bin_size, []
    return True, 'LINKSE sound archive, %d entries' % n, \
        [] if digest == PS2_SE_IDX_SHA256 else ['LINKSE.IDX differs from the checked discs (another pressing?)']


def extract_se_ps2(path, out):
    """Copy LINKSE.IDX + LINKSE.BIN from the Japanese PS2 disc (image or folder). Returns (ok, message)."""
    try:
        _, files, sizes = _ps2_files(path)
    except (OSError, ValueError, struct.error) as ex:
        return False, 'not readable as an ISO 9660 disc image or a folder: %s' % ex
    missing = [n for n in PS2_SE_FILES if n not in files]
    if missing:
        return False, '%s missing' % ', '.join(missing)
    idx = files['LINKSE.IDX']()
    ok, msg, warnings = check_se_ps2(idx, sizes['LINKSE.BIN'])
    if not ok:
        return False, msg
    data = files['LINKSE.BIN']()
    if len(data) != sizes['LINKSE.BIN']:
        return False, 'the disc image ends inside LINKSE.BIN'
    os.makedirs(out, exist_ok=True)
    for n, d in zip(PS2_SE_FILES, (idx, data)):
        p = os.path.join(out, n)
        if not (os.path.isfile(p) and os.path.getsize(p) == len(d) and open(p, 'rb').read() == d):
            _write(p, d)
    return True, msg + ''.join('; warning: ' + w for w in warnings)


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) >= 3 and argv[0] in ('seextract', 'ps2seextract'):
        names = SE_FILES if argv[0] == 'seextract' else PS2_SE_FILES
        ok, msg = (extract_se if argv[0] == 'seextract' else extract_se_ps2)(argv[1], argv[2])
        if not ok:      # an earlier source's copy must not be used for this one
            for n in names:
                p = os.path.join(argv[2], n)
                if os.path.isfile(p) and os.path.abspath(argv[1]).lower() != os.path.abspath(argv[2]).lower():
                    os.remove(p)
        print(('ok: ' if ok else 'no sound bank (the shouts stay English): ') + msg)
        return 0
    if len(argv) < 2 or argv[0] not in ('check', 'extract', 'ps2check', 'ps2extract') or \
            (argv[0] in ('extract', 'ps2extract') and len(argv) < 3):
        print(__doc__)
        return 2
    if argv[0] in ('check', 'ps2check'):
        r = (identify if argv[0] == 'check' else identify_ps2)(argv[1])
    else:
        try:
            r = (extract if argv[0] == 'extract' else extract_ps2)(argv[1], argv[2])
        except ValueError as ex:
            print('FAILED: %s' % ex)
            return 1
    print(('ok: ' if r['ok'] else 'NOT USABLE: ') + r['message'])
    for w in r['warnings']:
        print('  warning: ' + w)
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
