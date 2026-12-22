"""List decompiled functions by number of switch cases, optionally filtered
by VA range / substring. usage: python -I decomp_stats.py <decomp.c> [lo hi] [needle]"""
import re, sys
path = sys.argv[1]
lo = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0
hi = int(sys.argv[3], 16) if len(sys.argv) > 3 else 1 << 32
needle = sys.argv[4] if len(sys.argv) > 4 else None
hdr = re.compile(r'^// ==== FUNCTION ([0-9a-f]+) (\S+) size=(\d+)')
cur = None; out = []
for ln, line in enumerate(open(path, encoding='latin1')):
    m = hdr.match(line)
    if m:
        if cur: out.append(cur)
        cur = [int(m.group(1), 16), m.group(2), int(m.group(3)), 0, 0, ln + 1]
        continue
    if cur:
        if line.lstrip().startswith('case '): cur[3] += 1
        if needle and needle in line: cur[4] += 1
if cur: out.append(cur)
sel = [f for f in out if lo <= f[0] < hi and (not needle or f[4])]
sel.sort(key=lambda f: -f[3])
for f in sel[:40]:
    print('%08x %-14s size=%6d cases=%4d needle=%3d line=%d' % tuple(f))
