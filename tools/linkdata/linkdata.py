#!/usr/bin/env python3
"""LINKDATA archive tool for Dynasty Warriors 6 (PC, Xbox 360, PS2).

Formats (reverse engineered, see docs/formats/linkdata.md):

  PC / X360  LINKDATA*.IDX: N records of 3 x u32 (LE on PC, BE on 360)
               [size, zsize, flags]; zsize==0 => stored raw.
             Data offset of record i = sum over j<i of align(zsize or size, 0x800).
             A trailing table of LZP2 chunk sizes follows; flags = byte offset into it.
  PS2        LINKDATA.IDX: "SM4L", u32 count, u32 total_sectors, u32 0, then
             count records of 4 x u32 [sector_offset, sector_count, size, 0].

Sources can be loose files or read straight from the retail disc images:
  --pc   "DW6 PC"                       (folder with LINKDATA_UK.IDX/.BIN)
  --x360 "Dynasty Warriors 6 Xbox 360.iso"
  --ps2  "Dynasty Warriors 6 PS2.iso"

Usage:
  linkdata.py list    <src-option>  [--csv out.csv]
  linkdata.py extract <src-option>  -o OUTDIR [--ids 0-99,120] [--raw]
"""
import argparse
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lzp2  # noqa: E402

SECTOR = 0x800


def align(v, a=SECTOR):
    return (v + a - 1) & ~(a - 1)


# --------------------------------------------------------------------------- disc readers
class Slice:
    """A read-only window onto a region of a larger file."""

    def __init__(self, path, offset, size):
        self.f = open(path, 'rb')
        self.base = offset
        self.size = size

    def read_at(self, off, n):
        self.f.seek(self.base + off)
        return self.f.read(n)


def xdvdfs_find(iso, names):
    """Locate files in the root of an Xbox 360 XGD2 game partition."""
    found = {}
    with open(iso, 'rb') as f:
        for base in (0xFD90000, 0x0, 0x2080000, 0x18300000):
            f.seek(base + 0x10000)
            if f.read(20) != b'MICROSOFT*XBOX*MEDIA':
                continue
            root, size = struct.unpack('<II', f.read(8))
            f.seek(base + root * SECTOR)
            d = f.read(size)
            i = 0
            while i < len(d) - 14:
                l, _r, sec, sz, _attr, nl = struct.unpack_from('<HHIIBB', d, i)
                if l == 0xFFFF:
                    i = (i // SECTOR + 1) * SECTOR
                    continue
                name = d[i + 14:i + 14 + nl].decode('latin1')
                if name.upper() in names:
                    found[name.upper()] = (base + sec * SECTOR, sz)
                i = (i + 14 + nl + 3) & ~3
            break
    return found


def iso9660_find(iso, names):
    """Locate files in the root directory of an ISO9660 image (PS2 DVD)."""
    found = {}
    with open(iso, 'rb') as f:
        f.seek(16 * SECTOR)
        pvd = f.read(SECTOR)
        assert pvd[1:6] == b'CD001', 'not ISO9660'
        rec = pvd[156:156 + 34]
        lba, size = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]
        f.seek(lba * SECTOR)
        d = f.read(size)
        i = 0
        while i < len(d):
            ln = d[i]
            if ln == 0:
                i = (i // SECTOR + 1) * SECTOR
                continue
            elba = struct.unpack_from('<I', d, i + 2)[0]
            esz = struct.unpack_from('<I', d, i + 10)[0]
            nl = d[i + 32]
            name = d[i + 33:i + 33 + nl].decode('latin1').split(';')[0].upper()
            if name in names:
                found[name] = (elba * SECTOR, esz)
            i += ln
    return found


# --------------------------------------------------------------------------- archives
class Entry:
    __slots__ = ('index', 'offset', 'size', 'zsize', 'flags')

    def __init__(self, index, offset, size, zsize, flags):
        self.index, self.offset, self.size, self.zsize, self.flags = index, offset, size, zsize, flags

    @property
    def stored(self):
        return self.zsize or self.size


class HDArchive:
    """PC / Xbox 360 LINKDATA."""

    def __init__(self, idx_bytes, bin_slice, endian):
        self.bin = bin_slice
        self.endian = endian
        self.entries = []
        off, i = 0, 0
        # Walk records until the cumulative offset reaches the BIN size; what
        # follows is the trailing table.
        while off < bin_slice.size and (i + 1) * 12 <= len(idx_bytes):
            size, zsize, flags = struct.unpack_from(endian + '3I', idx_bytes, i * 12)
            self.entries.append(Entry(i, off, size, zsize, flags))
            off += align(zsize or size)
            i += 1
        if off != bin_slice.size:
            raise ValueError(f'index does not cover BIN exactly: {off:#x} vs {bin_slice.size:#x}')
        self.tail = idx_bytes[i * 12:]

    def read(self, e, raw=False):
        data = self.bin.read_at(e.offset, e.stored)
        if e.zsize and not raw:
            data = lzp2.decompress(data, e.size)  # block headers are LE on every platform
        return data


class PS2Archive:
    def __init__(self, idx_bytes, bin_slice):
        self.bin = bin_slice
        self.endian = '<'
        mag, cnt, total, _ = struct.unpack_from('<4sIII', idx_bytes, 0)
        if mag != b'SM4L':
            raise ValueError('bad PS2 index magic')
        if total * SECTOR != bin_slice.size:
            raise ValueError('PS2 index total does not match BIN size')
        self.entries = []
        for i in range(cnt):
            sec, nsec, size, flags = struct.unpack_from('<4I', idx_bytes, 16 + i * 16)
            self.entries.append(Entry(i, sec * SECTOR, size, 0, flags))
        self.tail = b''

    def read(self, e, raw=False):
        return self.bin.read_at(e.offset, e.size)


def open_archive(args):
    if args.pc:
        d = args.pc
        idx = next(p for p in os.listdir(d) if p.upper().startswith('LINKDATA') and p.upper().endswith('.IDX'))
        binp = os.path.join(d, idx[:-4] + '.BIN')
        return HDArchive(open(os.path.join(d, idx), 'rb').read(),
                         Slice(binp, 0, os.path.getsize(binp)), '<'), 'pc'
    if args.x360:
        loc = xdvdfs_find(args.x360, {'LINKDATA.IDX', 'LINKDATA.BIN'})
        io, isz = loc['LINKDATA.IDX']
        bo, bsz = loc['LINKDATA.BIN']
        return HDArchive(Slice(args.x360, io, isz).read_at(0, isz),
                         Slice(args.x360, bo, bsz), '>'), 'x360'
    if args.ps2 and os.path.isdir(args.ps2):     # a folder holding the disc's LINKDATA.IDX/.BIN
        binp = os.path.join(args.ps2, 'LINKDATA.BIN')
        return PS2Archive(open(os.path.join(args.ps2, 'LINKDATA.IDX'), 'rb').read(),
                          Slice(binp, 0, os.path.getsize(binp))), 'ps2'
    if args.ps2:
        loc = iso9660_find(args.ps2, {'LINKDATA.IDX', 'LINKDATA.BIN'})
        io, isz = loc['LINKDATA.IDX']
        bo, bsz = loc['LINKDATA.BIN']
        return PS2Archive(Slice(args.ps2, io, isz).read_at(0, isz),
                          Slice(args.ps2, bo, bsz)), 'ps2'
    raise SystemExit('choose one of --pc / --x360 / --ps2')


# --------------------------------------------------------------------------- type sniffing
MAGICS = {
    b'GT1G': 'g1t', b'G1TG': 'g1t', b'_M1G': 'g1m', b'G1M_': 'g1m', b'LZP2': 'lzp2',
    b'KLDM': 'mdlk', b'LHSK': 'kshl', b'PETS': 'step', b'HIMP': 'pmih',
    b'_A1G': 'g1a', b'G1A_': 'g1a', b'_L1G': 'g1l', b'G1L_': 'g1l',
    b'_E1G': 'g1e', b'_S1G': 'g1s', b'_N1G': 'g1n', b'_H1G': 'g1h',
}


def sniff(head):
    m = head[:4]
    if m in MAGICS:
        return MAGICS[m]
    if len(head) >= 4 and head[:4] == b'RIFF':
        return 'riff'
    return 'bin'


def pc_names(pc_dir, count):
    """File names for PC LINKDATA entries, read from DW6_WIN.exe.

    The exe holds a char*[1572] table at VA 0x750C20 that is indexed exactly
    like LINKDATA_UK.IDX (validated: every extension matches the data type).
    """
    exe = os.path.join(pc_dir, 'DW6_WIN.exe')
    if not os.path.exists(exe):
        return None
    d = open(exe, 'rb').read()
    base, table = 0x400000, 0x750C20
    names = []
    for i in range(count):
        p = struct.unpack_from('<I', d, table - base + i * 4)[0] - base
        if not 0 < p < len(d):
            return None
        names.append(d[p:d.index(b'\0', p)].decode('latin1'))
    return names


def parse_ids(spec, n):
    if not spec:
        return range(n)
    out = []
    for part in spec.split(','):
        if '-' in part:
            a, b = part.split('-')
            out.extend(range(int(a, 0), int(b, 0) + 1))
        else:
            out.append(int(part, 0))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['list', 'extract'])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--pc')
    g.add_argument('--x360')
    g.add_argument('--ps2')
    ap.add_argument('-o', '--out')
    ap.add_argument('--ids')
    ap.add_argument('--csv')
    ap.add_argument('--raw', action='store_true', help='do not decompress LZP2 entries')
    args = ap.parse_args()

    arc, tag = open_archive(args)
    names = pc_names(args.pc, len(arc.entries)) if args.pc else None
    ids = parse_ids(args.ids, len(arc.entries))
    rows = []
    errors = 0
    if args.cmd == 'extract':
        os.makedirs(args.out, exist_ok=True)
    for i in ids:
        e = arc.entries[i]
        kind = ''
        if e.size:
            try:
                data = arc.read(e, raw=args.raw) if args.cmd == 'extract' else None
                head = data[:16] if data is not None else arc.read(e, raw=True)[:16]
                kind = sniff(head)
                if e.zsize and data is None:
                    kind = 'lzp2'
                if data is not None:
                    rel = names[i] if names else f'{i:04d}.{kind}'
                    dst = os.path.join(args.out, *rel.split('/'))
                    os.makedirs(os.path.dirname(dst) or args.out, exist_ok=True)
                    with open(dst, 'wb') as fo:
                        fo.write(data)
            except Exception as ex:  # keep going; report at the end
                errors += 1
                kind = f'ERROR:{ex}'
        rows.append((i, e.offset, e.size, e.zsize, e.flags, kind, names[i] if names else ''))
    if args.cmd == 'list' or args.csv:
        if args.csv and os.path.dirname(args.csv):
            os.makedirs(os.path.dirname(args.csv), exist_ok=True)   # a fresh build_all work folder has no lists/
        w = csv.writer(open(args.csv, 'w', newline='') if args.csv else sys.stdout)
        w.writerow(['id', 'offset', 'size', 'zsize', 'flags', 'type', 'name'])
        w.writerows(rows)
    print(f'{tag}: {len(arc.entries)} entries, tail table {len(arc.tail)} bytes, '
          f'{len(rows)} processed, {errors} errors', file=sys.stderr)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
