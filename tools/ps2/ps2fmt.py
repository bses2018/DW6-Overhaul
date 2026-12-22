"""Shared readers for the PS2 (SLUS-21774) LINKDATA entries.

See docs/formats/ps2_census.md for the formats. Standard library only.

    load(id)          -> bytes of entry `id`, LZP2 entries decompressed
    magic(data)       -> printable 4-char tag, or 'n<u32>' for numeric heads
    parse_link(data)  -> [(offset, size)] for a 'LINK' sub-container, else None
    parse_tbl(data)   -> [(offset, size)] for a headerless 'count, {off,size}[count]' pack
    parse_ofs(data)   -> [(offset, size)] for an offset-list pack padded with its own length
    parse_strtab(data)-> [str] for a 'count, off[count]' table of NUL-terminated strings
    children(data)    -> (kind, [(offset, size)]) trying the containers above in order
"""
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PS2_DIR = os.path.join(ROOT, 'extracted', 'ps2')
COUNT = 1463

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'linkdata'))
import lzp2  # noqa: E402


def entry_path(i):
    for ext in ('.bin', '.lzp2'):
        p = os.path.join(PS2_DIR, '%04d%s' % (i, ext))
        if os.path.exists(p):
            return p
    raise FileNotFoundError(i)


def lzp2_unpack(raw):
    """PS2 LZP2: the index has no decompressed size, so walk blocks until the magic stops."""
    out = bytearray()
    pos = 0
    while pos + 16 <= len(raw) and raw[pos:pos + 4] == lzp2.MAGIC:
        bsize, bzsize = struct.unpack_from('<II', raw, pos + 8)
        before = len(out)
        lzp2.decode_block(raw, pos + 16, pos + 16 + bzsize, out)
        if len(out) - before != bsize:
            raise ValueError('LZP2 block at %#x: got %#x, expected %#x' % (pos, len(out) - before, bsize))
        pos = (pos + 16 + bzsize + 0x7FF) & ~0x7FF
    return bytes(out)




def load(i, raw=False):
    p = entry_path(i)
    d = open(p, 'rb').read()
    if not raw and d[:4] == lzp2.MAGIC:
        d = lzp2_unpack(d)
    return d


def is_lzp2(i):
    return entry_path(i).endswith('.lzp2')


def magic(d):
    if len(d) < 4:
        return 'short'
    m = d[:4]
    if all(32 <= c < 127 for c in m):
        return m.decode('ascii')
    return 'n%d' % struct.unpack('<I', m)[0]


def u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def parse_link(d):
    """'LINK', u32 count, u32 unit(=0x10), u32 0, {u32 offset/unit, u32 size}[count]."""
    if d[:4] != b'LINK' or len(d) < 16:
        return None
    n, unit = u32(d, 4), u32(d, 8)
    if unit == 0 or 16 + 8 * n > len(d):
        return None
    out = []
    for k in range(n):
        o, s = struct.unpack_from('<II', d, 16 + 8 * k)
        o *= unit
        if o + s > len(d):
            return None
        out.append((o, s))
    return out


def parse_tbl(d):
    """u32 count, {u32 offset, u32 size}[count]; offsets ascending, first = 4 + 8*count."""
    if len(d) < 12:
        return None
    n = u32(d, 0)
    if n == 0 or n > 4096 or 4 + 8 * n > len(d):
        return None
    out = []
    prev_end = 4 + 8 * n
    for k in range(n):
        o, s = struct.unpack_from('<II', d, 4 + 8 * k)
        if s == 0 and o == 0:
            out.append((0, 0))
            continue
        if o < prev_end or o + s > len(d) or o - prev_end > 0x800:
            return None
        out.append((o, s))
        prev_end = o + s
    if len(d) - prev_end > 0x800 or not any(s for _, s in out):
        return None
    return out


def parse_ofs(d):
    """u32 offsets[n] where offsets[0] = header size; header padded with the byte 4*n.

    Sizes are implied by the next offset (the last one runs to the end of the entry).
    """
    if len(d) < 8:
        return None
    first = u32(d, 0)
    if first < 8 or first % 4 or first > 0x1000 or first >= len(d):
        return None
    offs = []
    k = 0
    while 4 * k < first:
        o = u32(d, 4 * k)
        if offs and (o < offs[-1] or o > len(d)):
            break
        offs.append(o)
        k += 1
    n = len(offs)
    pad = d[4 * n:first]
    if 4 * n < first and (not pad or any(c != (4 * n) & 0xFF for c in pad)):
        return None
    if n < 2 and 4 * n != first:
        return None
    return [(o, (offs[j + 1] if j + 1 < n else len(d)) - o) for j, o in enumerate(offs)]


def parse_strtab(d):
    """u32 count, u32 offset[count] -> NUL-terminated strings (Latin-1 / Shift-JIS)."""
    if len(d) < 8:
        return None
    n = u32(d, 0)
    if n == 0 or n > 5000 or 4 + 4 * n > len(d):
        return None
    offs = struct.unpack_from('<%dI' % n, d, 4)
    if offs[0] != 4 + 4 * n:
        return None
    out = []
    for k, o in enumerate(offs):
        if o > len(d) or (k and o < offs[k - 1]):
            return None
        e = d.find(b'\0', o)
        if e < 0:
            return None
        out.append(d[o:e])
    return out


def children(d):
    for kind, fn in (('LINK', parse_link), ('TBL', parse_tbl), ('OFS', parse_ofs)):
        r = fn(d)
        if r:
            return kind, r
    return None, None
