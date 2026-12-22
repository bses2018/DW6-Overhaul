"""Find imm32 occurrences of given values in .text and report the containing decomp function.
Also: python -I stages_imm.py range LO HI [LO HI ...]  -> every .text dword operand pointing into [LO,HI).
python -I stages_imm.py 0x314 0x326 ..."""
import sys, os, re, bisect, struct
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stages_pe import PE
p = PE()
name, va, vs, raw, rs = p.secs[0]
text = p.d[raw:raw + rs]
hdr = re.compile(r"^// ==== FUNCTION ([0-9a-fA-F]+) (\S+) size=(\d+)")
fa, fn = [], []
for l in open(_ROOT + r"/extracted/re/DW6_WIN.exe.decomp.c", encoding="utf-8", errors="replace"):
    m = hdr.match(l)
    if m: fa.append(int(m.group(1), 16)); fn.append((m.group(2), int(m.group(3))))
for v in ([] if sys.argv[1:2] == ["range"] else sys.argv[1:]):
    v = int(v, 0); pat = struct.pack("<I", v); hits = []
    for m in re.finditer(re.escape(pat), text):
        a = va + m.start(); k = bisect.bisect_right(fa, a) - 1
        f = fn[k][0] if k >= 0 and a < fa[k] + fn[k][1] else "?"
        hits.append("%x(%s) %s" % (a, f, text[m.start()-3:m.start()].hex()))
    print(hex(v), len(hits)); [print("   ", h) for h in hits[:15]]

def scan_range(lo, hi):
    """All .text dword operands whose value lies in [lo, hi) -> (va, value, function)."""
    out = []
    for i in range(len(text) - 3):
        v = struct.unpack_from("<I", text, i)[0]
        if lo <= v < hi:
            a = va + i; k = bisect.bisect_right(fa, a) - 1
            f = fn[k][0] if k >= 0 and a < fa[k] + fn[k][1] else "?"
            out.append((a, v, f))
    return out
if sys.argv[1:2] == ["range"]:
    for lo, hi in zip(sys.argv[2::2], sys.argv[3::2]):
        for a, v, f in scan_range(int(lo, 0), int(hi, 0)):
            print("%x -> %x  %s" % (a, v, f))
