"""Print the Renbu graph of a DW6 PC motion container, per rank, and check that its cuts join.

  python -I tools/moveset/renbu_chain.py <NNName.bin> [<body.g1m>]

With a body model it also measures, for every link, the mean angle between the joints at the cut frame and at
the first frame of the next clip.  Attacks in a chain are cut hard, so stock files stay near 1-2 degrees; a new
moveset must do the same (docs/re/import_orochi.md section 3).
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anim'))
import g1a  # noqa: E402
import g1m_skel  # noqa: E402

FIRST, COUNT, NONE = 0x140, 192, 0x1FF


def qmul(a, b):
    x, y, z, w = a
    X, Y, Z, W = b
    return (w * X + x * W + y * Z - z * Y, w * Y - x * Z + y * W + z * X,
            w * Z + x * Y - y * X + z * W, w * W - x * X - y * Y - z * Z)


class Set:
    def __init__(self, path, body=None):
        d = open(path, 'rb').read()
        sec = g1a.container(d)
        self.act = d[sec[0][0]:sec[0][0] + sec[0][1]]
        self.att = d[sec[1][0]:sec[1][0] + sec[1][1]]
        self.clip = {s: g1a.parse(b) for k, s, b in g1a.motion_g1as(d) if k == 2}
        self.sk = g1m_skel.parse(open(body, 'rb').read())[0] if body else None

    def rec(self, s):
        return self.att[(s - FIRST) * 64:(s - FIRST) * 64 + 64]

    def anim(self, s):
        return struct.unpack_from('<I', self.act, s * 64 + 8)[0]

    def child(self, slot, rank):
        """FUN_00512e40: the LOWEST slot whose parent is `slot` and whose gate holds the rank (0-3)."""
        for s in range(FIRST, 0x1FF):
            flags, parent = struct.unpack_from('<I4xH', self.rec(s))
            if parent == slot and flags >> rank & 1:
                return s
        return None

    def length(self, s):
        c = self.clip.get(self.anim(s))
        return c.fduration * 60 if c else 0

    def cut(self, s, strong):
        v = self.rec(s)[10 if strong else 11]
        return v if v != 0xFF else self.length(s)

    def world(self, s, frame):
        c = self.clip[self.anim(s)]
        p = g1a.sample(c, frame / 60)
        joint = {b: i for i, b in enumerate(self.sk.index) if b >= 0}
        out = {}
        for b in self.sk.bones:
            t = p.get(joint.get(b.id, -1))
            r = t.rot if t and t.rot else b.rot
            out[b.id] = r if b.parent < 0 else qmul(out[b.parent], r)
        return {b: out[b] for b, j in joint.items() if j in p and j < 57}

    def join(self, a, b, strong):
        if not self.sk or self.anim(a) not in self.clip or self.anim(b) not in self.clip:
            return ''
        A, B = self.world(a, self.cut(a, strong)), self.world(b, 0)
        d = [math.degrees(2 * math.acos(min(1, abs(sum(x * y for x, y in zip(A[k], B[k])))))) for k in A if k in B]
        return ' %.0f°' % (sum(d) / len(d))


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) not in (2, 3):
        print(__doc__)
        return 1
    m = Set(*argv[1:])
    for strong, start in ((False, 0x140), (True, 0x154)):
        print('strong' if strong else 'normal')
        for rank in range(4):
            s, text, frames, hits = start, '%X' % start, 0, 0
            for _ in range(24):
                r = m.rec(s)
                hits += r[12] != 0xFF or r[0x1A] != 0xFF
                n = m.child(s, rank)
                frames += m.cut(s, strong and n is not None)
                if n is None:
                    break
                text += ' -%d%s-> %X' % (m.cut(s, strong), m.join(s, n, strong), n)
                s = n
            nxt = struct.unpack_from('<H', m.act, s * 64 + 12)[0]
            if m.rec(s)[0] & 0x20:
                nxt = 0x14D if s == 0x14C else 0x14C if rank == 3 else 0x152
            print('  rank %d: %2d hits %3d frames  %s => %X' % (rank + 1, hits, frames, text, nxt))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
