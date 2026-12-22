"""Minimal PE reader for DW6_WIN.exe: read bytes at a VA.  python -I stages_pe.py VA LEN [width]"""
import struct, sys
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
EXE = os.path.join(os.environ.get('DW6_GAME') or os.path.join(_ROOT, 'DW6 PC'), 'DW6_WIN.exe')
class PE:
    def __init__(s, path=EXE):
        s.d = open(path, "rb").read()
        pe = struct.unpack_from("<I", s.d, 0x3c)[0]
        nsec = struct.unpack_from("<H", s.d, pe + 6)[0]
        opt = struct.unpack_from("<H", s.d, pe + 20)[0]
        s.base = struct.unpack_from("<I", s.d, pe + 24 + 28)[0]
        s.secs = []
        o = pe + 24 + opt
        for i in range(nsec):
            name = s.d[o:o+8].rstrip(b"\0").decode()
            vsz, va, rsz, raw = struct.unpack_from("<IIII", s.d, o + 8)
            s.secs.append((name, s.base + va, vsz, raw, rsz)); o += 40
    def off(s, va):
        for n, v, vs, raw, rs in s.secs:
            if v <= va < v + max(vs, rs):
                return raw + va - v if va - v < rs else None
        return None
    def read(s, va, n):
        o = s.off(va)
        return None if o is None else s.d[o:o+n]
    def u32(s, va): return struct.unpack("<I", s.read(va, 4))[0]
    def cstr(s, va):
        o = s.off(va); e = s.d.index(b"\0", o); return s.d[o:e].decode("latin1")
if __name__ == "__main__":
    p = PE(); va = int(sys.argv[1], 16); n = int(sys.argv[2], 0); w = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    b = p.read(va, n)
    for i in range(0, n, w):
        print("%08x: %s" % (va + i, " ".join("%02x" % x for x in b[i:i+w])))
