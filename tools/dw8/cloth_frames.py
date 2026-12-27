"""Poses for tests/cloth_run_test.cpp, which runs the game's own cloth and string code; class Points reads what comes out.

  python -I tools/dw8/cloth_frames.py frames <body .g1m> <motion .bin> <frames file> <part>[,<part> ...]
      <part> = rest or an action number in hex, then :seconds and :speed forwards if wanted (cm/s): 0:2,7:3:500,140
"""
import array
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('anim', 'moveset', 'weapon')]
import g1a  # noqa: E402
import g1m_skel  # noqa: E402
import renbu_chain  # noqa: E402
from hair_rest import add, unit4  # noqa: E402

RATE, BLEND = 60, 8


def local(skeleton, clip, seconds):
    """[(turn, place)] of every joint in its parent."""
    sample, out = g1a.sample(clip, seconds) if clip else {}, []
    for b in skeleton.bones:
        t = sample.get(b.id) if b.id < 128 else None
        out.append((unit4(t.rot if t and t.rot else b.rot), tuple(t.pos if t and t.pos else b.pos)))
    return out


def mix(a, b, t):
    out = []
    for (q, p), (r, s) in zip(a, b):
        sign = 1 if sum(x * y for x, y in zip(q, r)) > 0 else -1
        out.append((unit4([x + t * (sign * y - x) for x, y in zip(q, r)]), tuple(x + t * (y - x) for x, y in zip(p, s))))
    return out


def matrices(skeleton, joints, forwards):
    world, out = [], array.array('f')
    for b, (q, p) in zip(skeleton.bones, joints):
        if b.parent >= 0:
            pr, pp = world[b.parent]
            q, p = unit4(g1m_skel.qmul(pr, q)), add(pp, g1m_skel.qrot(pr, p))
        else:
            p = add(p, (0, 0, forwards))
        world.append((q, p))
        for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            out.extend(g1m_skel.qrot(q, axis) + (0.0,))
        out.extend(p + (1.0,))
    return out


def frames(body, motion, target, parts):
    with open(body, 'rb') as f:
        skeleton = g1m_skel.parse(f.read())[0]
    moves, out, last, forwards, count = renbu_chain.Set(motion), array.array('f'), None, 0.0, 0
    for part in parts:
        name, seconds, speed = (part.split(':') + ['', ''])[:3]
        clip = None if name == 'rest' else moves.clip[moves.anim(int(name, 16))]
        total = clip.fduration if clip else 1.0
        n = max(2, round((float(seconds) if seconds else total) * RATE))
        print('%s: frames %d to %d (clip of %.2f s)' % (part, count, count + n - 1, total))
        for k in range(n):
            now = local(skeleton, clip, k / RATE % total)
            if last and k < BLEND:
                now = mix(last, now, (k + 1) / (BLEND + 1))
            forwards += float(speed or 0) / RATE
            out.extend(matrices(skeleton, now, forwards))
        last, count = now, count + n
    with open(target, 'wb') as f:
        f.write(struct.pack('<2I', count, len(skeleton.bones)))
        out.tofile(f)


class Points:
    """What the test wrote: matrix(frame, joint) and point(frame, number)."""

    def __init__(self, path):
        with open(path, 'rb') as f:
            self.frames, self.joints, self.points = struct.unpack('<3I', f.read(12))
            self.data = array.array('f')
            self.data.frombytes(f.read())
        self.size = 16 * self.joints + 3 * self.points
        assert len(self.data) == self.frames * self.size

    def matrix(self, frame, joint):
        o = frame * self.size + 16 * joint
        return self.data[o:o + 16]

    def place(self, frame, joint):
        return tuple(self.matrix(frame, joint)[12:15])

    def point(self, frame, number):
        o = frame * self.size + 16 * self.joints + 3 * number
        return tuple(self.data[o:o + 3])


def main(a):
    if len(a) == 5 and a[0] == 'frames':
        frames(a[1], a[2], a[3], a[4].split(','))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
