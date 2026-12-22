"""Inspect DW6 PC action/unit/motion/*.bin / *.bin2 containers.

Container: u32 count; u32 size[count]; padded to 0x20; then the sections
back to back (each size already a multiple of 0x10).

usage: python -I motion_bin.py <motion dir> [compare]
"""
import os, struct, sys


def sections(data):
    n = struct.unpack_from('<I', data, 0)[0]
    sizes = struct.unpack_from('<%dI' % n, data, 4)
    off = ((n + 4) & ~3) * 4  # header words = (n+4)&~3, as the loader computes
    out = []
    for s in sizes:
        out.append(data[off:off + s])
        off += s
    return out, off


def main():
    d = sys.argv[1]
    files = sorted(f for f in os.listdir(d) if f[:2].isdigit())
    secs = {}
    for f in files:
        data = open(os.path.join(d, f), 'rb').read()
        try:
            s, end = sections(data)
        except struct.error:
            continue
        secs[f] = s
        print('%-28s %9d n=%d sizes=%s end=%s' % (
            f, len(data), len(s), [hex(len(x)) for x in s],
            'ok' if end == len(data) else hex(end)))
    if len(sys.argv) > 2:
        uniq = [f for f in files if f.endswith('.bin') and (int(f[:2]) <= 16 or f[:2] in ('41', '42', '43', '44', '47'))]
        for f in files:
            if not f.endswith('.bin') or f not in secs:
                continue
            best = []
            for u in uniq:
                if u == f or u not in secs:
                    continue
                for i in (0, 1):
                    a, b = secs[f][i], secs[u][i]
                    if len(a) == len(b):
                        same = sum(1 for x, y in zip(a, b) if x == y) / len(a)
                        best.append((same, i, u))
            for i in (0, 1):
                c = sorted([x for x in best if x[1] == i], reverse=True)[:3]
                print(f, 'sec%d' % i, ' '.join('%s=%.3f' % (u, s) for s, _, u in c))


main()
