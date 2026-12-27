"""Read-only look at Dynasty Warriors: Strikeforce (PS3, Europe): officer bodies, textures, joint map.

  python -I tools/ps3/strikeforce.py list  <iso>     body and texture entries per officer, triangles, texture sizes
  python -I tools/ps3/strikeforce.py check <iso>     does every body convert, with the 67 shared joints and readable textures?

Used by docs/re/import_multiraid2.md.  It writes nothing.  Never commit what it reads: it is game data.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empires  # noqa: E402
import g1m_ps3  # noqa: E402

# Body = 1258 + 10 * k, evolved body = 1263 + 10 * k, each followed by its 4 colour textures.
OFFICERS = ('Xiahou Dun', 'Dian Wei', 'Sima Yi', 'Zhang Liao', 'Cao Cao', 'Xu Zhu', 'Xiahou Yuan', 'Xu Huang', 'Zhang He',
            'Cao Ren', 'Cao Pi', 'Zhen Ji', 'Zhou Yu', 'Lu Xun', 'Sun Shang Xiang', 'Gan Ning', 'Sun Jian', 'Taishi Ci',
            'Lu Meng', 'Huang Gai', 'Zhou Tai', 'Ling Tong', 'Sun Ce', 'Sun Quan', 'Xiao Qiao', 'Zhao Yun', 'Guan Yu',
            'Zhang Fei', 'Zhuge Liang', 'Liu Bei', 'Ma Chao', 'Huang Zhong', 'Wei Yan', 'Guan Ping', 'Pang Tong',
            'Yue Ying', 'Diao Chan', 'Lu Bu', 'Dong Zhuo', 'Yuan Shao', 'Zhang Jiao', 'Meng Huo')
# Strikeforce joint -> DW6 PC joint.  All rest poses agree exactly.  65/66 = shoulder armour (rotation only).
JOINTS = dict(zip(range(67), (
    0, 1, 2, 5, 6, 11, 12, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40,
    *range(43, 55), *range(55, 73), 41, 42, 9, 10, 29, 30, 35, 36, 13, 14, 37, 38, 95, 96)))
# For skin weights the stock bodies use the second joint of a coincident pair.
WEIGHTS = {**JOINTS, 3: 7, 4: 8, 17: 27, 18: 28, 19: 33, 20: 34}


def textures(blob):
    """G1TG0060, big-endian.  (width, height, format, pixel data).  Unlike Empires, a texture header can carry
    extra bytes after its first 8 (their size is the first word)."""
    if blob[:8] != b'G1TG0060':
        raise ValueError('not a G1TG0060')
    table, count = struct.unpack_from('>2I', blob, 12)
    starts = [table + o for o in struct.unpack_from('>%dI' % count, blob, table)]
    out = []
    for p in starts:
        fmt = {6: 'DXT1', 8: 'DXT5'}.get(blob[p + 1], 'type %#x' % blob[p + 1])
        w, h = 1 << (blob[p + 2] >> 4), 1 << (blob[p + 2] & 15)
        extra = struct.unpack_from('>I', blob, p + 8)[0] if blob[p + 7] else 0
        size = w * h // (2 if fmt == 'DXT1' else 1)
        out.append((w, h, fmt, blob[p + 8 + extra:p + 8 + extra + size]))
    return out


def joints_and_triangles(pc):
    """Body joint count (first skeleton's index table) and triangles of the first mesh group of a converted model."""
    sm = pc.find(b'SM1G')
    index_len = struct.unpack_from('<I4x2H', pc, sm + 12)
    gm, sub = pc.find(b'GM1G'), {}
    p = gm + 48
    for _ in range(struct.unpack_from('<I', pc, gm + 44)[0]):
        kind, size, count = struct.unpack_from('<3I', pc, p)
        sub[kind & 0xFFFF] = (p + 12, count)
        p += size
    p, count = sub[7]
    strips = []
    for _ in range(count):
        n, bits = struct.unpack_from('<2I', pc, p)
        if bits != 16:
            raise ValueError('index size %d' % bits)
        strips.append(struct.unpack_from('<%dH' % n, pc, p + 8))
        p += 8 + (n * 2 + 3) // 4 * 4
    p, count = sub[8]
    tris = 0
    for i in range(count):
        s = struct.unpack_from('<14I', pc, p + 56 * i)
        t = strips[s[7]][s[12]:s[12] + s[13]]
        tris += sum(a != b and b != c and a != c for a, b, c in zip(t, t[1:], t[2:]))
    return index_len[1], tris


def main(argv):
    if len(argv) != 2 or argv[0] not in ('list', 'check'):
        print(__doc__)
        return 2
    archive, bad = empires.Archive(argv[1]), 0
    for k, name in enumerate(OFFICERS):
        for shift, what in ((0, 'normal'), (5, 'evolved')):
            i = 1258 + 10 * k + shift
            try:
                n, tris = joints_and_triangles(g1m_ps3.convert_g1m(archive.load(i)))
                sizes = [t[:3] for t in textures(archive.load(i + 1))]
            except (ValueError, KeyError, struct.error) as e:
                print('%-16s %-8s %d FAILED: %s' % (name, what, i, e))
                bad += 1
                continue
            bad += n < len(JOINTS)
            if argv[0] == 'list':
                print('%-16s %-8s body %d textures %d-%d  joints %d  triangles %d  %s' % (
                    name, what, i, i + 1, i + 4, n, tris, ' + '.join('%dx%d %s' % s for s in sizes)))
    print('%d bodies, %d bad' % (2 * len(OFFICERS), bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
