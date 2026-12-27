"""Square strings and charge attacks of Warriors Orochi characters, with the measured joins.

  python -I tools/woz/strings.py <x_act.pac> [...]     (files written by: woz.py get)

Per square hit: clip, length, hit window, cut frame, join to the next hit, forward motion up to the cut.
Join = mean joint angle between the pose at the cut and the first pose of the next clip, over the body
joints of the table in docs/re/import_orochi.md 7.2 (no fingers, no weapon).  "Loops" are the cheapest ways
back from a hit to the same or an earlier one: what the endless rank of DW6 needs.
Charge attacks are the triangle children of each square hit.  Used by docs/re/import_multiraid2.md.
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import woz  # noqa: E402  (puts tools/anim on the path)
import g1a  # noqa: E402

BODY = (1, 3, 5, 7, 8, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 30, 31, 33, 35, 43, 45)
FPS = woz.FPS


class Set:
    def __init__(self, data):
        self.actions, self.attacks, self.clips = woz.act(data)
        self.parsed = {}

    def clip(self, act):
        c = struct.unpack_from('<H', self.actions[act], 2)[0]
        return c if c in self.clips else None

    def anim(self, act):
        c = self.clip(act)
        if c not in self.parsed:
            self.parsed[c] = g1a.parse(self.clips[c])
        return self.parsed[c]

    def length(self, act):
        return round(self.anim(act).fduration * FPS)

    def rec(self, act):
        r = self.attacks[act - 150]
        btn, parent = struct.unpack_from('<2H', r, 0x2C)
        cut, = struct.unpack_from('<H', r, 0x26)
        bullet, = struct.unpack_from('<H', r, 0x18)
        return btn, parent, r[5], r[6], (None if cut in (0, 255) else cut), bullet

    def children(self, act, btn):
        return [a for a in range(150, 320) if self.clip(a) is not None
                and self.rec(a)[:2] == (btn, act)]

    def pose(self, act, frame):
        g = self.anim(act)
        return g1a.sample(g, min(frame / FPS, g.fduration))

    def join(self, a, frame, b):
        p, q, v = self.pose(a, frame), self.pose(b, 0), []
        for j in BODY:
            if j in p and j in q and p[j].rot and q[j].rot:
                dot = abs(sum(x * y for x, y in zip(p[j].rot, q[j].rot)))
                v.append(math.degrees(2 * math.acos(min(1.0, dot))))
        return sum(v) / len(v)

    def forward(self, act, frame):
        z = [(self.pose(act, t)[1].pos or (0, 0, 0))[2] for t in (0, frame)]
        return z[1] - z[0]

    def after(self, act):
        """Follow the 'next action' of a hit that has no cut and no square child (Wukong, Sanzang)."""
        n, = struct.unpack_from('<H', self.actions[act], 4)
        return n if 150 <= n < 320 and self.clip(n) is not None else None

    def string(self):
        """The longest chain of square hits from action 150, and the closing hits left out of it."""
        best = []

        def walk(path):
            nonlocal best
            kids = [k for k in self.children(path[-1], 1) if k not in path]
            n = self.after(path[-1])
            if not kids and n and n not in path and self.rec(n)[0] in (0, 1) and self.rec(n)[1] in (0, path[-1]):
                kids = [n]
            if len(path) > len(best):
                best = list(path)
            for k in kids:
                walk(path + [k])
        walk([150])
        return best


def report(path):
    s = Set(open(path, 'rb').read())
    chain = s.string()
    print('== %s: %d parts in the longest square string' % (os.path.basename(path), len(chain)))
    cuts = []
    for i, a in enumerate(chain):
        _, _, h0, h1, cut, bullet = s.rec(a)
        end = cut if cut else s.length(a)
        cuts.append(end)
        nxt = '%3.0f' % s.join(a, end, chain[i + 1]) if i + 1 < len(chain) else '  -'
        print('  %2d act %d clip %3d len %3d hit %s cut %s join %s fwd %4.0f%s' % (
            i + 1, a, s.clip(a), s.length(a), '  -  ' if h0 == 255 else '%2d-%2d' % (h0, h1),
            cut or '-', nxt, s.forward(a, end), '' if bullet == 0xFFFF else ' bullet %X' % bullet))
    loops, seen = [], set()
    for j in range(1, len(chain)):
        for i in range(max(0, j - 3), j):
            key = s.clip(chain[i]), s.clip(chain[j])
            if key not in seen and s.rec(chain[j])[4]:
                seen.add(key)
                loops.append((s.join(chain[j], cuts[j], chain[i]), 'N%d-N%d' % (i + 1, j + 1),
                              sum(cuts[i:j + 1])))
    print('  loops: ' + ', '.join('%s %.0f deg %d frames' % (n, d, f) for d, n, f in sorted(loops)[:4]))
    print('  back to N1 from the end of the last hit: %.0f deg' % s.join(chain[-1], s.length(chain[-1]), chain[0]))
    first = s.children(0, 2)[:1]
    for i, a in enumerate([None] + chain[:-1]):
        for c in (first if a is None else s.children(a, 2)):
            seq, n = [c], s.after(c)
            while n and n not in seq and len(seq) < 8:
                if s.clip(n) != s.clip(seq[-1]):
                    seq.append(n)
                n = s.after(n) if s.after(n) != n else None
            more = s.children(c, 2)
            print('  C%d (after %s): %s%s%s' % (
                i + 1, 'N%d' % i if i else 'idle',
                ' > '.join('%d(%d)' % (s.clip(x), s.length(x)) for x in seq),
                ' + triangle' if more else '',
                '' if a is None else ', join %.0f' % s.join(a, cuts[i - 1], c)))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for p in sys.argv[1:]:
        report(p)
