"""Dynasty Warriors 6: Empires (PS3, BLES-00540) archive reader.

Reads LINKDATA from a decrypted disc image or from a folder that holds LINKDATA.IDX/.BIN.
Standard library only; the disc is opened read-only.

  python -I tools/ps3/empires.py <iso|folder> list [first last]
  python -I tools/ps3/empires.py <iso|folder> extract <id> <out>
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'linkdata'))
import lzp2  # noqa: E402

SECTOR = 0x800
# Archive ids of the European disc (docs/re/character_import.md 2).
BODY = 2141       # + character id 0-41
MOVESET = 4935    # + motion set id
MENG_HUO = {'body': 2182, 'costume_a': 3435, 'costume_b': 3436, 'moveset': 4976,
            'weapons': (5261, 5262, 5263), 'weapon_textures': (5429, 5430, 5431),
            'coconut': 5297, 'coconut_texture': 5465}


def _iso_files(f):
    """{upper-case path: [(byte offset, size), ...]}; large files have several extents."""
    f.seek(16 * SECTOR)
    d = f.read(SECTOR)
    if d[1:6] != b'CD001':
        raise ValueError('not an ISO 9660 image')
    out = {}

    def walk(lba, size, path):
        f.seek(lba * SECTOR)
        b = f.read(size)
        o = 0
        while o < size:
            n = b[o]
            if n == 0:
                o = (o // SECTOR + 1) * SECTOR
                continue
            e = b[o:o + n]
            o += n
            lb, sz = struct.unpack_from('<I', e, 2)[0], struct.unpack_from('<I', e, 10)[0]
            name = e[33:33 + e[32]]
            if name in (b'\0', b'\1'):
                continue
            p = path + name.decode('latin1').split(';')[0].upper()
            if e[25] & 2:
                walk(lb, sz, p + '/')
            else:
                out.setdefault(p, []).append((lb * SECTOR, sz))

    walk(struct.unpack_from('<I', d, 158)[0], struct.unpack_from('<I', d, 166)[0], '')
    return out


class Archive:
    def __init__(self, src):
        if os.path.isdir(src):
            idx = open(os.path.join(src, 'LINKDATA.IDX'), 'rb').read()
            path = os.path.join(src, 'LINKDATA.BIN')
            self.f = open(path, 'rb')
            self.extents = [(0, os.path.getsize(path))]
        else:
            self.f = open(src, 'rb')
            files = _iso_files(self.f)
            base = 'PS3_GAME/USRDIR/LINKDATA.'
            if base + 'IDX' not in files:
                raise ValueError('no PS3_GAME/USRDIR/LINKDATA.IDX on this disc')
            (o, n), = files[base + 'IDX']
            self.f.seek(o)
            idx = self.f.read(n)
            self.extents = files[base + 'BIN']
        total = sum(n for _, n in self.extents)
        off = 0
        self.entries = []
        while off < total:
            if (len(self.entries) + 1) * 12 > len(idx):
                raise ValueError('LINKDATA.IDX does not match LINKDATA.BIN (encrypted disc?)')
            size, zsize, chunk = struct.unpack_from('>III', idx, len(self.entries) * 12)
            self.entries.append((off, size, zsize, chunk))
            off += ((zsize or size) + SECTOR - 1) & -SECTOR
        if off != total:
            raise ValueError('LINKDATA.IDX does not match LINKDATA.BIN (encrypted disc?)')

    def _read(self, off, n):
        out = bytearray()
        for start, size in self.extents:
            if off < size and n > 0:
                k = min(n, size - off)
                self.f.seek(start + off)
                out += self.f.read(k)
                n -= k
                off = 0
            else:
                off -= size if n > 0 else 0
        return bytes(out)

    def load(self, i):
        off, size, zsize, _ = self.entries[i]
        raw = self._read(off, zsize or size)
        return lzp2.decompress(raw, size) if zsize else raw


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) < 2:
        return print(__doc__)
    a = Archive(argv[0])
    if argv[1] == 'list':
        lo, hi = (int(argv[2]), int(argv[3])) if len(argv) > 3 else (0, len(a.entries) - 1)
        for i in range(lo, hi + 1):
            _, size, zsize, _ = a.entries[i]
            print(f'{i:5} {size:10} {zsize:10} {a.load(i)[:8] if size else b""!r}')
    elif argv[1] == 'extract':
        open(argv[3], 'wb').write(a.load(int(argv[2])))
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
