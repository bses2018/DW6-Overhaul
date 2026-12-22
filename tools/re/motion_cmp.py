"""Rank which motion file each clone's section 0/1 tables match best.
usage: python -I motion_cmp.py <motion dir> <ext .bin|.bin2>"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def sections(data):
    n = struct.unpack_from('<I', data, 0)[0]
    sizes = struct.unpack_from('<%dI' % n, data, 4)
    off = ((n + 4) & ~3) * 4
    out = []
    for s in sizes:
        out.append(data[off:off + s]); off += s
    return out


d, ext = sys.argv[1], sys.argv[2]
fs = sorted(f for f in os.listdir(d) if f[:2].isdigit() and f.endswith(ext))
S = {f: sections(open(os.path.join(d, f), 'rb').read()) for f in fs}
for f in fs:
    r = []
    for g in fs:
        if g == f: continue
        a, b = S[f][0] + S[f][1], S[g][0] + S[g][1]
        r.append((sum(x == y for x, y in zip(a, b)) / len(a), g))
    r.sort(reverse=True)
    print('%-24s' % f, '  '.join('%s %.4f' % (g, s) for s, g in r[:3]))
