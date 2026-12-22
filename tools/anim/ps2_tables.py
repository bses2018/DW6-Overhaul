"""Compare PS2 motion sec0/sec1 (set B, merged with set A) against PC, characters 0-16.

See docs/formats/ps2_anim.md section 5. Standard library only; run with `python -I`.

usage: python -I ps2_tables.py [last_k=16]
"""
import os
import struct
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, HERE)
import ps2fmt  # noqa: E402
from ps2_anim import sections  # noqa: E402

PC_DIR = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'motion')


def pc_file(k):
    name = [f for f in sorted(os.listdir(PC_DIR)) if f.startswith('%02d' % k) and f.endswith('.bin')][0]
    return open(os.path.join(PC_DIR, name), 'rb').read()


def empty(r):
    return not any(r[0:8]) and struct.unpack_from('<I', r, 8)[0] == 0x1FF


def main():
    last = int(sys.argv[1]) if len(sys.argv) > 1 else 16
    cls, grp, remap, ab = Counter(), Counter(), defaultdict(Counter), Counter()
    cleared = Counter()
    s1 = Counter()
    s1other = []
    for k in range(last + 1):
        A, B, P = sections(ps2fmt.load(157 + k)), sections(ps2fmt.load(222 + k)), sections(pc_file(k))
        for r in range(512):
            a, b, c = (x[0][r * 64:r * 64 + 64] for x in (A, B, P))
            if not empty(a) and not empty(b) and a != b:
                ab['A/B conflict'] += 1
            m = b if not empty(b) else a
            if m == c:
                cls['identical'] += 1
            elif empty(m) and empty(c):
                cls['both cleared, sentinel bytes differ'] += 1
            elif empty(m):
                cls['cleared on PS2, defined on PC'] += 1
                cleared[r] += 1
            elif empty(c):
                cls['PS2-only'] += 1
            else:
                cls['both defined, differ'] += 1
                g = []
                if m[0x24:0x34] != c[0x24:0x34]:
                    g.append('cues+24..33')
                    for i in range(4):
                        ia = struct.unpack_from('<H', m, 0x24 + 4 * i)[0]
                        ib = struct.unpack_from('<H', c, 0x24 + 4 * i)[0]
                        if ia != ib:
                            remap[ia][ib] += 1
                if m[0x14:0x18] != c[0x14:0x18]:
                    g.append('+14')
                other = sorted(set(o // 2 * 2 for o in range(64) if m[o] != c[o] and not (0x24 <= o < 0x34 or 0x14 <= o < 0x18)))
                if other:
                    g.append('other ' + ','.join('+%02x' % o for o in other))
                grp[tuple(g)] += 1
        for r in range(192):
            a, c = B[1][r * 64:r * 64 + 64], P[1][r * 64:r * 64 + 64]
            if a == c:
                continue
            offs = tuple(o for o in range(64) if a[o] != c[o])
            if offs == (0x30,):
                s1['only +0x30 (event removed on PS2)'] += 1
            elif offs == (0x02,):
                s1['only +0x02 (flag byte)'] += 1
            else:
                s1['other'] += 1
                s1other.append((k, hex(0x140 + r), ','.join('%02x' % o for o in offs[:10])))
    print('sec0 merged(B, else A) vs PC:', dict(cls))
    print('sec0 A/B conflicts:', dict(ab))
    print('sec0 differing field groups:', dict(grp))
    print('sec0 slots cleared on PS2 only:', ' '.join('%#x' % r for r in sorted(cleared)))
    print('cue id map PS2 -> PC:')
    for ia, c in sorted(remap.items(), key=lambda x: -sum(x[1].values()))[:16]:
        print('  %#04x -> %s' % (ia, ', '.join('%#04x x%d' % kv for kv in c.most_common(5))))
    print('sec1 set B vs PC:', dict(s1))
    for x in s1other:
        print('  ', x)


if __name__ == '__main__':
    main()
