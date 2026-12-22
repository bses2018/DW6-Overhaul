"""Scenario file (scenario/NNsn_e.bin) section table dump.  python -I stages_scn.py [sc]"""
import struct, sys
import os
_ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ROOT = _ROOT + r"/extracted/pc/scenario/"
def sections(sc):
    d = open(ROOT + "%02dsn_e.bin" % sc, "rb").read()
    n = struct.unpack_from("<I", d, 0)[0]
    return d, [struct.unpack_from("<II", d, 4 + 8 * i) for i in range(n)]
if __name__ == "__main__":
    if len(sys.argv) > 1:
        d, s = sections(int(sys.argv[1]))
        for i, (o, z) in enumerate(s): print(i, hex(o), z)
    else:
        for sc in range(50):
            d, s = sections(sc)
            print("%02d n=%d " % (sc, len(s)) + " ".join("%6d" % z for o, z in s))
