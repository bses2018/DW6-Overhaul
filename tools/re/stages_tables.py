"""Dump DW6 PC stage/scenario/Musou tables from DW6_WIN.exe (static).  python -I stages_tables.py"""
import struct, sys, os
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stages_pe import PE
ROOT = _ROOT + r"/extracted/pc/"
p = PE()
NSC = 50
def tbl(va, n): return list(p.read(va, n))
def mes(path):
    d = open(ROOT + path, "rb").read(); n = struct.unpack_from("<I", d, 0)[0]
    return [d[o:d.index(b"\0", o)].decode("latin1") for o in struct.unpack_from("<%dI" % n, d, 4)]
battle_name = [p.cstr(p.u32(0x74fa70 + 4 * i)) for i in range(24)]
force_name = [p.cstr(p.u32(0x74f9f0 + 4 * i)) for i in range(17)]
sc_battle = tbl(0x716a60, NSC)
sc_map = tbl(0x716a94, NSC)
sc_force = [tbl(0x716ac8 + 3 * i, 3) for i in range(NSC)]
sc_b60 = tbl(0x716b60, NSC)
sc_b94 = tbl(0x716b94, NSC)
mus = [tbl(0x716bc8 + 6 * c, 6) for c in range(17)]
ev1 = [tbl(0x716c30 + 6 * c, 6) for c in range(17)]
ev2 = [tbl(0x716c98 + 6 * c, 6) for c in range(17)]
ev3 = [tbl(0x716d00 + 6 * c, 6) for c in range(17)]
endt = tbl(0x716d68, 17)
load = mes("ui/loading_e.mes")
chars = [s.split("\n")[0] for s in load[50:91]]
snsel = mes("ui/snsel_e.mes")
def fn(i): return force_name[i] if i < len(force_name) else "-"
if __name__ == "__main__":
    print("sc | battle | map | forces (player/enemy/3rd) | b60 | b94 | sn bytes")
    for s in range(NSC):
        sz = os.path.getsize(ROOT + "scenario/%02dsn_e.bin" % s)
        print("%2d | %2d %-28s | %2d | %-55s | %d | %d | %d" % (s, sc_battle[s], battle_name[sc_battle[s]], sc_map[s],
              " / ".join(fn(f) for f in sc_force[s]), sc_b60[s], sc_b94[s], sz))
    print("\nmap -> battles")
    for m in range(23):
        print(m, sorted({battle_name[sc_battle[s]] for s in range(NSC) if sc_map[s] == m}))
    print("\nMusou Mode (char: chapter scenarios) [pre/mid/post event ids]")
    for c in range(17):
        print("%-16s" % chars[c], " | ".join("%2d %-26s m%02d" % (s, battle_name[sc_battle[s]], sc_map[s]) for s in mus[c]))
        print(" " * 16, ev1[c], ev2[c], ev3[c], "end", endt[c])
