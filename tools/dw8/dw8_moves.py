"""Read-only reader for the moves of Dynasty Warriors 8 Xtreme Legends (Steam): clips and tables of a weapon.

  python -I tools/dw8/dw8_moves.py check <game folder>            the two parts of every weapon: clips, and are they whole?
  python -I tools/dw8/dw8_moves.py list <game folder> <weapon>    actions: number for all weapons, clip, length, way
                                                                  forward and up; weapon = 0-76, or 77-153 for the second
                                                                  part (Musou) of weapon - 77

A clip is a G2A: joints with cubic pieces for turn, place and size.  Format and proof: docs/re/new_characters.md 10.
Never commit what this tool writes: it is game data.
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dw8  # noqa: E402

FIRST, WEAPONS, SECOND = 7828, 77, 7935         # archive entries: weapon n, and its second part
NAMES = 6400                                    # text line of weapon 0
EVENTS, ACTIONS, ATTACKS, SHOWN, LINKS, CLIPS = 0, 1, 2, 4, 6, 7   # parts of an entry: lists for each action (attacks, sounds,
                                                # what is seen of the weapon, transitions); rows of 32, 160, 32 and 12 bytes; the clips
DRAWN = 0x1700                                  # word 1 of a row of SHOWN: the sword and the empty scabbard instead of one model
FPS = 60.0
TURN, PLACE, SIZE = 0, 1, 2


def parts(game, entry):
    d = game.entry(entry)
    if struct.unpack_from('<2I', d) != (14, 116):
        raise ValueError('entry %d is not a set of moves' % entry)
    return [d[o:o + s] for o, s in (struct.unpack_from('<2I', d, 4 + 8 * k) for k in range(14))]


def clips(bank):
    n, = struct.unpack_from('<I', bank)
    table = (struct.unpack_from('<2I', bank, 4 + 8 * k) for k in range(n))
    return {k: bank[o:o + s] for k, (o, s) in enumerate(table) if s}


def drawn(sections):
    """A sword with a scabbard: {clip: [(first, last frame in which it is out)]}.  Rows of SHOWN: first frame, what, last frame"""
    d, out = sections[EVENTS], {}
    n, = struct.unpack_from('<H', d, 4)
    sizes, at = struct.unpack_from('<%dH' % n, d, 0x20), 0x20 + 2 * n + 15 & ~15
    for i, size in enumerate(sizes):
        v, k, lists = struct.unpack_from('<%dH' % (size // 2), d, at), 0, []
        for _ in range(4):
            lists.append(v[k + 1:k + 1 + v[k]])
            k += 1 + v[k]
        rows = [struct.unpack_from('<4h', sections[SHOWN], 32 * r) for r in lists[2]]
        found = [(a, b) for a, what, b, _ in rows if what == DRAWN]
        if found:
            out.setdefault(struct.unpack_from('<i', sections[LINKS], 12 * i)[0], found)
        at += size
    return out


def vector(v):
    """three signed numbers of 20 bits, x in the highest ones, and a power of two in the top four bits"""
    scale = 2.0 ** ((v >> 60) - 15)
    return tuple(((v >> s & 0xFFFFF) ^ 0x80000) * scale - 0x80000 * scale for s in (40, 20, 0))


class Clip:
    """length: last frame; tracks: {(joint, TURN or PLACE or SIZE): (key frames, rows of four vectors, constant first)}"""

    def __init__(self, d):
        if d[:4] != b'_A2G' or struct.unpack_from('<f', d, 12)[0] != FPS:
            raise ValueError('not a G2A of 60 frames a second')
        size, _, packed, times, rows = struct.unpack_from('<5I', d, 8)
        joints, self.length = packed >> 20, packed & 0x3FFF
        base = 0x1C + 4 * joints
        data = base + times
        if size != len(d) or data + 32 * rows != size:
            raise ValueError('sizes do not add up')
        self.tracks = {}
        for i in range(joints):
            head, = struct.unpack_from('<I', d, 0x1C + 4 * i)
            at = base + 4 * (head >> 16)
            for _ in range(head & 15):
                kind, count, first = struct.unpack_from('<2HI', d, at)
                keys = struct.unpack_from('<%dH' % count, d, at + 8)
                at += 8 + (2 * count + 3 & ~3)
                self.tracks[head >> 4 & 0xFFF, kind] = keys, [
                    [vector(v) for v in struct.unpack_from('<4Q', d, data + 32 * (first + k))] for k in range(count)]

    def value(self, joint, kind, frame):
        """None when the clip does not move it; a turn is axis times angle"""
        track = self.tracks.get((joint, kind))
        if not track:
            return None
        keys, rows = track
        k = max((k for k, t in enumerate(keys) if t <= frame), default=0)
        end = keys[k + 1] if k + 1 < len(keys) else self.length
        u = min(max((frame - keys[k]) / (end - keys[k]), 0), 1) if end > keys[k] else 0
        a, b, c, d = rows[k]
        return tuple(((w * u + z) * u + y) * u + x for x, y, z, w in zip(a, b, c, d))

    def gaps(self):
        """largest jumps where one piece ends and the next begins: (turn, place)"""
        out = [0.0, 0.0, 0.0]
        for (_, kind), (_, rows) in self.tracks.items():
            for a, b in zip(rows, rows[1:]):
                end = [sum(v[i] for v in a) for i in range(3)]
                out[kind] = max(out[kind], math.dist(end, b[0]))
        return out[TURN], out[PLACE]


def quaternion(v):
    angle = math.sqrt(sum(x * x for x in v))
    s = math.sin(angle / 2) / angle if angle > 1e-9 else 0.5
    return v[0] * s, v[1] * s, v[2] * s, math.cos(angle / 2)


def entry(weapon):
    return FIRST + weapon if weapon < WEAPONS else SECOND + weapon - WEAPONS


def actions(p):
    """[(number, clip)]: the number means the same move for every weapon"""
    return [(struct.unpack_from('<H', p[ACTIONS], 32 * i + 12)[0], struct.unpack_from('<i', p[LINKS], 12 * i)[0])
            for i in range(len(p[ACTIONS]) // 32)]


def names(game):
    return dw8.lines(dw8.parts(dw8.parts(game.entry(1))[0])[5])[NAMES:NAMES + WEAPONS]


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) == 2 and a[0] == 'check':
        game, bad = dw8.Game(a[1]), 0
        for n, name in enumerate(names(game)):
            row = []
            for w in (n, n + WEAPONS):
                found = {k: Clip(c) for k, c in clips(parts(game, entry(w))[CLIPS]).items()}
                turn, place = (max(g[i] for g in (c.gaps() for c in found.values())) for i in (0, 1))
                bad += turn > 0.1 or place > 0.5
                row.append('%3d clips, jumps %.4f rad, %.3f units' % (len(found), turn, place))
            print('%2d %-22s %s | %s' % (n, name, *row))
        return 1 if bad else 0
    if len(a) == 3 and a[0] == 'list':
        p = parts(dw8.Game(a[1]), entry(int(a[2])))
        found = {k: Clip(c) for k, c in clips(p[CLIPS]).items()}
        for i, (number, k) in enumerate(actions(p)):
            c = found.get(k)
            if not c:
                print('%3d number %4d no clip' % (i, number))
                continue
            start, end = (c.value(1, PLACE, f) or (0, 0, 0) for f in (0, c.length))
            print('%3d number %4d clip %3d %4d frames, forward %5.0f, up %4.0f' % (
                i, number, k, c.length, end[2] - start[2], end[1] - start[1]))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
