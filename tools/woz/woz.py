"""Read-only reader for Warriors Orochi Z (PC, 2009): archive entries and move tables.

  python -I tools/woz/woz.py list <game folder> [text]       entries of LINKDATA1 with their file names
  python -I tools/woz/woz.py get <game folder> <index> <out>  write one entry, decompressed
  python -I tools/woz/woz.py moves <x_act.pac>                attack table of one character

LINKDATA1.IDX has the DW6 PC layout (12-byte records: size, packed size, chunk table; offsets are running
totals padded to 0x800).  The names come from a pointer table in OROCHI_Z.exe.  See docs/re/import_orochi.md.
Never commit what this tool writes: it is game data.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'linkdata'), os.path.join(HERE, '..', 'anim')]
import g1a  # noqa: E402
import lzp2  # noqa: E402

NAME_TABLE, NAME_COUNT = 0x7A4E00, 5660
FPS = 60    # unit of every frame number in the tables


def entries(folder, n=1):
    """[(offset, size, packed size)]; the totals must add up to the size of the BIN."""
    idx = open(os.path.join(folder, 'LINKDATA%d.IDX' % n), 'rb').read()
    total = os.path.getsize(os.path.join(folder, 'LINKDATA%d.BIN' % n))
    out, off = [], 0
    while off < total:
        size, packed, _ = struct.unpack_from('<3I', idx, 12 * len(out))
        out.append((off, size, packed))
        off += ((packed or size) + 0x7FF) & ~0x7FF
    if off != total:
        raise ValueError('index does not add up: %X, BIN %X' % (off, total))
    return out


def read_entry(folder, index, n=1):
    off, size, packed = entries(folder, n)[index]
    with open(os.path.join(folder, 'LINKDATA%d.BIN' % n), 'rb') as f:
        f.seek(off)
        raw = f.read(packed or size)
    return lzp2.decompress(raw, size) if packed else raw


def names(folder):
    d = open(os.path.join(folder, 'OROCHI_Z.exe'), 'rb').read()
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    count, opt = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
    base = struct.unpack_from('<I', d, pe + 24 + 28)[0]
    secs = [struct.unpack_from('<4I', d, pe + 24 + opt + 40 * i + 8) for i in range(count)]

    def at(va):
        for vsize, v, rsize, raw in secs:
            if v <= va - base < v + min(vsize, rsize):
                return raw + va - base - v
        return None
    out, table = [], at(NAME_TABLE)
    for i in range(NAME_COUNT):
        o = at(struct.unpack_from('<I', d, table + 4 * i)[0])
        out.append(d[o:d.index(b'\0', o)].decode('cp932', 'replace') if o else '')
    return out


def act(data):
    """(320 action records of 36 B, 170 attack records of 56 B for actions 150-319, {slot: G1A bytes})."""
    off = struct.unpack_from('<4I', data, 4)
    tab = data[off[3]:]
    _, _, na, nt = struct.unpack_from('<4I', tab)
    actions = [tab[16 + 36 * i:52 + 36 * i] for i in range(na)]
    first = 16 + 36 * na
    attacks = [tab[first + 56 * i:first + 56 * i + 56] for i in range(nt)]
    n, = struct.unpack_from('<I', data, off[0])
    o = list(struct.unpack_from('<%dI' % n, data, off[0] + 4)) + [off[1] - off[0]]
    clips = {i: data[off[0] + o[i]:off[0] + o[i + 1]] for i in range(n) if o[i + 1] > o[i]}
    return actions, attacks, clips


def moves(path):
    actions, attacks, clips = act(open(path, 'rb').read())
    print('act  clip  len next parent btn  hit window  cut  type power bullet  forward')
    for i, r in enumerate(attacks):
        a = actions[150 + i]
        clip, nxt = struct.unpack_from('<2H', a, 2)
        btn, parent = struct.unpack_from('<2H', r, 0x2C)
        if clip not in clips:
            continue
        g = g1a.parse(clips[clip])
        z = [(g1a.sample(g, t)[1].pos or (0, 0, 0))[2] for t in (0, g.fduration)]
        cut, = struct.unpack_from('<H', r, 0x26)
        bullet, = struct.unpack_from('<H', r, 0x18)
        print('%3d  %4d  %3d  %3d   %3d  %04X  %3d-%-3d   %3s   %02X   %3d   %s  %5.0f' % (
            150 + i, clip, round(g.fduration * FPS), nxt, parent, btn, r[5], r[6],
            cut if cut != 255 else '-', r[4], r[7], '%4X' % bullet if bullet != 0xFFFF else '   -', z[1] - z[0]))


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) >= 3 and argv[1] == 'list':
        n = names(argv[2])
        for i, (off, size, packed) in enumerate(entries(argv[2])):
            if len(argv) < 4 or argv[3].lower() in n[i].lower():
                print('%5d %10d  %s' % (i, size, n[i]))
    elif len(argv) == 5 and argv[1] == 'get':
        with open(argv[4], 'wb') as f:
            f.write(read_entry(argv[2], int(argv[3])))
    elif len(argv) == 3 and argv[1] == 'moves':
        moves(argv[2])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
