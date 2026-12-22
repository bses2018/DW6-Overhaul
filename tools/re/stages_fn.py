"""Find the enclosing decomp function for line numbers, or print a function by address.
usage: python -I stages_fn.py lines N [N...]   |   python -I stages_fn.py func ADDR [maxlines]"""
import sys, re, bisect
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
P = _ROOT + r"/extracted/re/DW6_WIN.exe.decomp.c"
hdr = re.compile(r"^// ==== FUNCTION ([0-9a-fA-Fx]+) (\S+) size=(\d+)")
starts, names = [], []
lines = open(P, encoding="utf-8", errors="replace").read().split("\n")
for i, l in enumerate(lines, 1):
    m = hdr.match(l)
    if m:
        starts.append(i); names.append((m.group(1), m.group(2), m.group(3)))
if sys.argv[1] == "lines":
    for n in map(int, sys.argv[2:]):
        k = bisect.bisect_right(starts, n) - 1
        print(n, names[k], "start", starts[k])
else:
    a = sys.argv[2].lower().replace("0x", "").lstrip("0")
    mx = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    for k, (addr, nm, sz) in enumerate(names):
        if addr.lower().replace("0x", "").lstrip("0") == a or nm.lower().endswith(a):
            s = starts[k]; e = starts[k + 1] if k + 1 < len(starts) else len(lines)
            print("\n".join(lines[s - 1:min(e, s - 1 + mx)])); break
