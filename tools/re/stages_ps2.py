"""Dump the PS2 (SLUS_217.74) stage/scenario/Musou tables that mirror the PC ones.  python -I stages_ps2.py
File offsets were located by searching for the PC table byte patterns (scenario->battle '00 01 01 02 02 02 03 04',
Xiahou Dun Musou row '01 03 08 0d 16 2b')."""
import struct, re
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ELF = _ROOT + r"/extracted/ps2_disc/SLUS_217.74"
d = open(ELF, "rb").read()
# ELF32 program headers -> vaddr mapping
phoff = struct.unpack_from("<I", d, 0x1c)[0]; phnum = struct.unpack_from("<H", d, 0x2c)[0]
segs = [struct.unpack_from("<8I", d, phoff + 32 * i) for i in range(phnum)]
def va(off):
    for t, o, v, pa, fs, ms, fl, al in segs:
        if t == 1 and o <= off < o + fs: return v + off - o
def off(vaddr):
    for t, o, v, pa, fs, ms, fl, al in segs:
        if t == 1 and v <= vaddr < v + fs: return o + vaddr - v
NSC = 63
SC_BATTLE, SC_MAP, SC_FORCE, SC_STARS, MUSOU, EV_PRE = 0x2afa90, 0x2afad0, 0x2afb10, 0x2afbd0, 0x2afd10, 0x2afda0
def cstr(o): return d[o:d.index(b"\0", o)].decode("latin1")
# battle names: find the pointer table that points at "The Yellow Turban Rebellion"
yt = d.index(b"The Yellow Turban Rebellion\0"); ytva = va(yt)
ptab = [m.start() for m in re.finditer(re.escape(struct.pack("<I", ytva)), d)]
names = []
if ptab:
    p = ptab[0]
    for i in range(29):
        v = struct.unpack_from("<I", d, p + 4 * i)[0]; o = off(v)
        names.append(cstr(o) if o else "?")
fn = re.compile(rb"([A-Z][A-Za-z ']+ Forces|Yellow Turbans)\0")
if __name__ == "__main__":
    print("ELF battle-name table at file 0x%x (vaddr 0x%x)" % (ptab[0], va(ptab[0])) if ptab else "no name table")
    sb, sm = d[SC_BATTLE:SC_BATTLE + NSC], d[SC_MAP:SC_MAP + NSC]
    print("sc | battle | map | forces | stars")
    for s in range(NSC):
        f = d[SC_FORCE + 3 * s:SC_FORCE + 3 * s + 3]
        print("%2d | %2d %-28s | %2d | %s | %d" % (s, sb[s], names[sb[s]] if sb[s] < len(names) else "?", sm[s], f.hex(" "), d[SC_STARS + s]))
    print("\nmaps:", max(sm) + 1, " battles:", max(sb) + 1)
    for c in range(23):
        row = d[MUSOU + 6 * c:MUSOU + 6 * c + 6]
        print("musou %2d:" % c, " | ".join("%2d %s m%02d" % (s, names[sb[s]], sm[s]) for s in row), " pre-ev", list(d[EV_PRE + 6 * c:EV_PRE + 6 * c + 6]))
