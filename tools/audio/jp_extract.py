"""Take the Japanese voice bank out of the player's own Japanese PC release (Shin Sangoku Musou 5, 2008).

    python -I tools/audio/jp_extract.py check   <folder>
    python -I tools/audio/jp_extract.py extract <folder> <out dir>      writes voice_jp.bin + voiceidx_jp.bin

<folder> is either
  - the installed Japanese PC game folder (LINKDATA.IDX + LINKDATA.BIN; any LINKDATA*.IDX name is accepted), or
  - a folder that already holds voice_jp.bin + voiceidx_jp.bin (from an earlier extraction).

The Japanese LINKDATA has 1,571 entries (the English PC one 1,572; docs/re/voices.md "Japanese PC voices"):
entry 3 is the voice index (32,144 bytes, the same layout as the English PC index) and entry 1570 the bank
(210,385,680 bytes on the release this was checked with; 4,016 KOVS/Ogg Vorbis clips). The checks are: the entry
count, the index size and the bank's KOVS magic. A bank of another size is reported but accepted (another
pressing may differ). Nothing is redistributed: the files come from the player's own copy.
Standard library only.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'linkdata'))
import linkdata  # noqa: E402

JP_COUNT = 1571
IDX_ENTRY, IDX_SIZE = 3, 32144
BANK_ENTRY, BANK_SIZE = 1570, 210385680
FILES = ('voice_jp.bin', 'voiceidx_jp.bin')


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


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) < 2 or argv[0] not in ('check', 'extract') or (argv[0] == 'extract' and len(argv) < 3):
        print(__doc__)
        return 2
    if argv[0] == 'check':
        r = identify(argv[1])
    else:
        try:
            r = extract(argv[1], argv[2])
        except ValueError as ex:
            print('FAILED: %s' % ex)
            return 1
    print(('ok: ' if r['ok'] else 'NOT USABLE: ') + r['message'])
    for w in r['warnings']:
        print('  warning: ' + w)
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
