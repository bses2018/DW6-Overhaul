"""What the chain, its endless part (rank 4) and the triangle attacks of a motion file are worth, and how well they join.

  python -I tools/moveset/renbu_audit.py <extracted/pc> stock [numbers, e.g. 16 10 11]        officers of the game
  python -I tools/moveset/renbu_audit.py <extracted/pc> file <moves.bin> <body.g1m> <weapon.bin or -> [bullets.bin or -]
  python -I tools/moveset/renbu_audit.py <extracted/pc> set <set, e.g. sunce_tonfa> <moves.bin> [<mods folder, for the guests>]

`short` behind the arguments: one line for each file.  `horse` instead: what the attacks on horseback reach on the ground.  For
`set`: exit code 1 if a join of the endless part is open, its power or crowd is outside the rule (POWER, CROWD), two triangle
attacks end alike or an attack on horseback passes over the soldiers on the ground (check()).  `stock ... horse` and `file ...
horse` end with 1 for the last of these too.

On horseback the weapon hits as FUN_0051ff50 calculates it: the diagonal of its box, from one frame to the next, against an upright
cylinder for each enemy (HEIGHT, WIDTH).  The saddle carries the rider SADDLE units above what his clip says.

Damage of a blow in the game = power x attack^2 / defence^2 (FUN_004daa80), and at rank 2, 3, 4 also x 1.20, 1.25, 1.30
(FUN_004db1e0) for everybody.  So the numbers here are power, without that factor.  Counted for ONE enemy who stands where every
blow reaches him:
- a hit window of the weapon: once (FUN_0051ff50 clears the list of those already hit when the window closes);
- both channels in the same frames with bit 28 of the attack flags: once together (FUN_0051c4e0);
- a channel whose weapon the officer does not hold: nothing;
- a wave: once for each bullet, and as often as +0x35 repeats it.  Its power is that of the attack record if bit 26 is set, else
  that of the row (FUN_004fb460); one that follows another knows no record and always has that of its row.  It
  (+0x4E, flag 16) comes at the end of the life of the one before or, with flag 20, only
  if it ends before (FUN_004fb0e0): one that goes through everybody does not, so nothing is counted then.  A burst at the end
  of a flight is counted for the crowd alone, if it is too far away for the enemy whom the flight has hit.
Crowd = the same x enemies in the area of the blow, with one enemy on every 100 x 100 units, and at most as many as the bullet may
hit.  The area is calculated here from the poses, the box and the row, seen from above; it is no output of the game.
Not in it: +50 units of reach for each rank with a Standard weapon in squares (FUN_004e42d0), enemies that are pushed away or lie
on the ground.  Frames: from cut to cut, 60 a second.  Weapons with joints (Dian Wei, Sima Yi, Zhuge Liang, Diao Chan, Zhen
Ji) have other hit volumes: for them the area is wrong, the power is right.
"""
import importlib
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('newchars', 'wo3u', 'anim')]
import dw6tables  # noqa: E402
import g1a  # noqa: E402
import shared_moves  # noqa: E402
from orochi_chain import Rig, add, dot, frames, qrot  # noqa: E402

FIRST, NONE, LOOP, BACK, OUT, INTO = 0x140, 0x1FF, 0x14C, 0x14D, 0x152, 0x151
BODY = (1, 2, 5, 6, 11, 12, 15, 16, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40)
BONES = {**dict.fromkeys((0, 2, 4, 6), 42), **dict.fromkeys((1, 3, 5, 7), 41), 8: 40, 9: 39, 10: 32, 11: 31, 12: 16, 13: 15,
         14: 12, 15: 11, 16: 19, 17: 21, 18: 1, 19: 16, 20: 20, 21: 22, 22: 16, 23: 6, 24: 8, 25: 5, 26: 8, 27: 1}
FOOT = 40.0                     # half the length of the box of a hand or a foot, about (0x74D360)
ENEMY, CELL = 25.0, 25          # radius of an enemy; the grid of the area
ROOM = 10000.0                  # units^2 for each enemy of the crowd
OPEN = 12.0                     # a join of more degrees (mean of all joints) is seen as a jump
ALIKE = 14.0                    # two last blows whose poses differ by less (mean, over the blow) look the same
POWER, CROWD = 67, (705, 1770)   # a second in the endless part: at least; between (docs/re/moveset_sets.md; Orochi is the upper end)
FILES = {39: 47}                # Xiao Qiao's own file is a stub; she fights with the fans of file 47
SETS_BRANCH = range(0x140, 0x145)
# On horseback: squares, triangle, squares and triangle of the Musou
MOUNTED = (0x181, 0x182, 0x183, 0x184, 0x198, 0x199, 0x19A)
SADDLE, HEIGHT, WIDTH, LONGER = 206.0, 160.0, 50.0, 100.0      # LONGER: reach with bit 27 of the attack flags (FUN_004e42d0)
HORSE = ((-75, 75), (-150, 175))                                # nobody stands in the horse
# Least area of the best blow of an attack.  Officers of the game: squares 4.2 to 13.9, triangle 2.5 to 17.7.  A staff held in
# its middle (Da Qiao) reaches 3.4 with every square
LOW_SQUARE, LOW_TRIANGLE = 3.3, 2.4
OVER = (128, 129)               # shots that fly level, over everybody from the height of a saddle
JOINTED = 60.0                  # a shorter box is only the handle of a weapon with joints, which hits in another way
HORSE_KNOWN = {'menghuo_gauntlets': 'gauntlets, not worked on'}


def bits(v, n):
    return v >> n & 1


class Waves:
    """BulletData, and in front of it the officer's own rows"""

    def __init__(self, table, own=b''):
        self.rows = [table[i:i + 96] for i in range(0, len(table), 96)]
        self.own = {}
        for i in range(struct.unpack_from('<H', own, 6)[0] if own else 0):
            at = 8 + i * 0x68
            self.own[own[at]] = own[at + 8:at + 0x68], struct.unpack_from('<H', own, at + 2)[0], struct.unpack_from('<H', own, at + 4)[0]

    def get(self, n):
        """-> row, start radius, effect"""
        if n in self.own:
            row, start, effect = self.own[n]
            return row, start, effect or 0x7C + row[0x51]
        row = self.rows[n]
        return row, 0, 0x7C + row[0x51]


class File:
    def __init__(self, data, body, boxes, waves):
        """boxes: {41: box or None, 42: ...}, the weapons on the two bones"""
        secs = dw6tables.sections(data)
        self.act, self.att, self.rig, self.boxes, self.waves = bytes(secs[0]), bytes(secs[1]), Rig(body), boxes, waves
        self.bank, self.parsed = [bytes(x) for x in dw6tables.sections(secs[2])], {}
        self.done = {}

    def rec(self, s):
        return self.att[(s - FIRST) * 64:(s - FIRST) * 64 + 64]

    def flags(self, s):
        return struct.unpack_from('<I', self.rec(s))[0]

    def parent(self, s):
        return struct.unpack_from('<H', self.rec(s), 8)[0]

    def follows(self, s):
        return struct.unpack_from('<H', self.act, s * 64 + 12)[0]

    def clip(self, s):
        c, = struct.unpack_from('<I', self.act, s * 64 + 8)
        if c not in self.parsed:
            self.parsed[c] = g1a.parse(self.bank[c]) if c < 512 and self.bank[c] else None
        return self.parsed[c]

    def length(self, s):
        c = self.clip(s)
        return frames(c) if c else 0

    def pose(self, s, f):
        return self.rig.sample(self.clip(s), min(f, self.length(s)))

    def cut(self, s, on=False):
        """on: the frame at which the next part of a triangle attack takes over"""
        v = self.rec(s)[10 if on else 11]
        return min(v, self.length(s)) if v != 0xFF else self.length(s)

    def child(self, s, rank, strong=None):
        """FUN_00512e40; strong: only a triangle attack (test_orochi.cpp)"""
        for k in range(FIRST, NONE):
            f = self.flags(k)
            if self.parent(k) == s and f >> rank & 1 and (not strong or f & 0x40):
                return k
        return None

    # ---- one attack

    def hits(self, s):
        """-> [(frame, power, area, reach in front, enemies at most, row or None, does it reach the one enemy too)]"""
        if s not in self.done:
            self.done[s] = list(self._hits(s))
        return self.done[s]

    def _hits(self, s):
        r, f = self.rec(s), self.flags(s)
        windows = []
        for c, row_at in ((0, 0x28), (1, 0x2B)):
            kind, a, b, power = r[12 + 14 * c], r[13 + 14 * c], r[14 + 14 * c], r[15 + 14 * c]
            if kind == 0xFF:
                continue
            a, b = 0 if a == 0xFF else a, min(self.length(s), 10000 if b == 0xFF else b)
            if r[row_at] != 0xFF:
                if bits(f, 23):
                    every = r[0x35]
                    for t in range(a, b + 1, every) if every > 1 else (a,):
                        yield from self.wave(s, t, kind, r[row_at], power if bits(f, 26) else None, r[row_at + 2],
                                             r[row_at + 1])
                continue
            bone = BONES.get(kind, 1)
            if kind < 8 and not self.boxes.get(bone):
                continue
            windows.append((a, b, power, self.swept(s, a, b, kind)))
        if len(windows) == 2 and bits(f, 28) and windows[0][0] <= windows[1][1] and windows[1][0] <= windows[0][1]:
            (a, b, p, cells), (a2, b2, p2, more) = windows
            windows = [(min(a, a2), max(b, b2), max(p, p2), cells | more)]
        for a, b, power, cells in windows:
            yield a, power, len(cells) * CELL * CELL, reach(cells), 0, None, True

    def swept(self, s, a, b, kind):
        """cells of the ground in which an enemy is touched, seen from where the officer is in the first frame of the window"""
        cells, bone, last, origin = set(), BONES.get(kind, 1), None, None
        for f in range(a, b + 1):
            w = self.rig.world(self.pose(s, f))
            turned, at = w[bone]
            origin = origin or w[1][1]
            if kind < 8:
                x, y, z, sx, sy, sz = self.boxes[bone]
                sx *= 0.5 if kind in (2, 3) else 1
                ends = [add(at, qrot(turned, p)) for p in ((x, y, z), (x + sx, y + sy, z + sz))]
            else:
                ends = [at, add(at, qrot(turned, (0, 0, FOOT)))]
            ends = [(p[0] - origin[0], p[2] - origin[2]) for p in ends]
            for t in ((0.25, 0.5, 0.75, 1.0) if last else (1.0,)):
                p, q = (tuple(u + (v - u) * t for u, v in zip(m, n)) for m, n in zip(last or ends, ends))
                n = max(1, round(math.dist(p, q) / CELL))
                for i in range(n + 1):
                    disc(cells, p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n, ENEMY)
            last = ends
        return cells

    # ---- on horseback

    def ridden(self, s):
        """the blows of an attack on horseback -> [(what, lowest point above the ground, {cells touched}, or None: not measured)]"""
        r, f, out = self.rec(s), self.flags(s), []
        for c, row_at in ((0, 0x28), (1, 0x2B)):
            kind, a, b = r[12 + 14 * c:15 + 14 * c]
            a, b, bone = 0 if a == 0xFF else a, min(self.length(s), b), BONES.get(kind, 1)
            if kind == 0xFF:
                continue
            if r[row_at] != 0xFF:
                if bits(f, 23):
                    out.append(('wave %d' % r[row_at], 0.0, set() if r[row_at] in OVER else None))
                continue
            box = self.boxes.get(bone) if kind < 8 else (0.0, 0.0, 0.0, 50.0, 0.0, 0.0)
            if not box or kind < 8 and box[3] < JOINTED or kind in (4, 5, 6, 7):
                out.append(('jointed', 0.0, None))
                continue
            x, y, z, sx, sy, sz = box
            sx = sx * (0.5 if kind in (2, 3) else 1) + (LONGER if kind < 8 and bits(f, 27) else 0)
            cells, last, low = set(), None, math.inf
            for t in range(a, b + 1):
                turned, at = self.rig.world(self.pose(s, t))[bone]
                ends = [add(at, qrot(turned, p)) for p in ((x, y, z), (x + sx, y + sy, z + sz))]
                for part in ((0.25, 0.5, 0.75, 1.0) if last else (1.0,)):
                    p, q = (tuple(u + (v - u) * part for u, v in zip(m, n)) for m, n in zip(last or ends, ends))
                    n = max(1, round(math.dist(p, q) / 20))
                    for i in range(n + 1):
                        px, py, pz = (u + (v - u) * i / n for u, v in zip(p, q))
                        low = min(low, py + SADDLE)
                        if py + SADDLE <= HEIGHT:
                            disc(cells, px, pz, WIDTH)
                last = ends
            (x0, x1), (z0, z1) = HORSE
            out.append(('left hand' if bone == 42 else 'right hand' if bone == 41 else 'body', low,
                        {(i, k) for i, k in cells if not (x0 < i * CELL < x1 and z0 < k * CELL < z1)}))
        return out

    def wave(self, s, t, kind, number, power, side, up=0, at=None):
        """side, up: signed degrees of the attack record; at: where the bullet before ended"""
        row, start, effect = self.waves.get(number)
        flags, = struct.unpack_from('<I', row, 0x40)
        wide, = struct.unpack_from('<H', row, 0x44)
        life, speed = row[0x0E], 0 if bits(flags, 8) else row[0x49]
        turned, where = self.rig.world(self.pose(s, t))[BONES.get(kind, 1)]
        centre = self.rig.world(self.pose(s, t))[1][1]
        x, y, z = at or (where[0] - centre[0], where[1], where[2] - centre[2])
        side, up = (math.radians(v - 256 if v > 127 else v) for v in (side, up))
        vx, vy, vz = math.sin(side) * math.cos(up), math.sin(up), math.cos(side) * math.cos(up)
        if speed and bits(flags, 2):                    # it falls, 1 a frame more in every frame, 0.5 with flag 15; on the ground it ends
            if bits(flags, 10):
                vx, vy, vz = qrot(turned, (1, 0, 0))
            pull, down = 0.5 if bits(flags, 15) else 1.0, -speed * vy
            life = max(1, min(life, round((math.sqrt(down * down + 2 * pull * max(y, 0)) - down) / pull)))
        elif speed:
            vx, vz = math.sin(side), math.cos(side)
        x1, z1 = x + vx * speed * life, z + vz * speed * life
        if not bits(flags, 4):
            cells = set()
            for age in range(1, life + 1):
                size = start + age * wide if bits(flags, 3) else wide
                if age in (1, life) or age % 3 == 0 and (speed or bits(flags, 3)):
                    disc(cells, x + vx * speed * age, z + vz * speed * age, size + ENEMY)
            yield (t, row[0x0F] if power is None else power, len(cells) * CELL * CELL, reach(cells),
                   row[0x53] if bits(flags, 5) else 1, (number, effect), True)
        through = bits(flags, 5) and not row[0x53]
        if bits(flags, 16) and row[0x4E] != number and not (bits(flags, 20) and through):
            # FUN_004fb0e0 makes it without the attack record (0 for +0x80), so its power is that of its row
            for more in self.wave(s, t, kind, row[0x4E], None, 0, 0, (x1, 0.0, z1)):
                yield (t + min(life, 60), *more[1:6], more[6] and (not through or speed * life < more[3]))

    # ---- rows of attacks

    def chain(self, rank):
        """the squares up to the link or to the endless part -> [slots], the link"""
        s, out = FIRST, []
        while s is not None and s != LOOP and s not in out:
            if not self.rec(s)[0] & 0x10 and s != INTO:
                return out, s
            out.append(s)
            s = self.child(s, rank)
        return out, None

    def endless(self):
        """the slots that go round, with the frames of each -> [], if there is no such part"""
        if not self.clip(LOOP) or not self.clip(BACK):
            return []
        out, s = [], LOOP
        while s is not None and s not in out:
            out.append(s)
            s = {LOOP: BACK, BACK: LOOP}.get(s) if self.flags(s) & 0x20 else self.child(s, 3)
        return out

    def triangle(self, s, rank):
        """a triangle attack from its slot on, with every follow-up that the rank allows -> [(slot, frames)]"""
        out = []
        while s is not None and s not in [x for x, _ in out]:
            n = self.follows(s)
            if n and FIRST <= n < NONE:
                out.append((s, self.length(s)))
                s = n
                continue
            on = self.child(s, rank) if self.rec(s)[1] & 1 else None
            out.append((s, self.cut(s, on is not None)))
            s = on
        return out

    def branches(self):
        """{C2...: slot} after the first five squares at the highest rank"""
        return {'C%d' % (i + 2): k for i, s in enumerate(SETS_BRANCH) for k in [self.child(s, 3, True)] if k}

    def worth(self, parts):
        """[(slot, frames)] -> power, frames, crowd, hits, waves, furthest reach"""
        all_ = [h for s, _ in parts for h in self.hits(s)]
        crowd = sum(p * min(area / ROOM, most or 1e9) for _, p, area, _, most, _, _ in all_)
        return Worth(sum(h[1] for h in all_ if h[6]), sum(n for _, n in parts), crowd, len(all_), [h[5] for h in all_ if h[5]],
                     max((h[3] for h in all_), default=0))

    def between(self, a, fa, b, fb, seen=True):
        """mean and largest turn of a joint between two poses.  seen: in the world, as in renbu_chain.py, so that a body which
        faces another way counts with every joint; else each joint against the one above it"""
        if not self.clip(a) or not self.clip(b):
            return None
        p, q = self.pose(a, fa), self.pose(b, fb)
        joints = [j for j in BODY if j in p and j in q]
        if seen:
            p, q = self.rig.world(p), self.rig.world(q)
        turns = [2 * math.degrees(math.acos(min(1, abs(dot(p[j][0], q[j][0]))))) for j in joints]
        return sum(turns) / len(turns), max(turns)

    def joins(self):
        """of the endless part: [(from, to, mean, largest)]"""
        ring, out = self.endless(), []
        if ring:
            pairs = [(self.chain(3)[0][-1], ring[0]), *zip(ring, ring[1:]), (ring[-1], ring[0])]
            if self.flags(ring[-1]) & 0x20 and self.flags(ring[0]) & 0x20:
                pairs.append((ring[-1], OUT))
            for a, b in pairs:
                turn = self.between(a, self.cut(a), b, 0)
                if turn:
                    out.append((a, b, *turn))
        return out

    def last_blow(self, slot, rank=3):
        """-> (slot, frame) of the last hit of a triangle attack"""
        for s, _ in reversed(self.triangle(slot, rank)):
            if self.hits(s):
                return s, max(h[0] for h in self.hits(s) if h[0] <= self.length(s))       # not what bursts later
        return None

    def alike(self):
        """triangle attacks that end alike -> [(name, name, why)]"""
        ends, out = {n: self.last_blow(s) for n, s in self.branches().items()}, []
        names = [n for n in ends if ends[n]]
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                (s, f), (t, g) = ends[a], ends[b]
                rows = [{h[5] for h in self.hits(x) if h[5]} for x in (s, t)]
                near = sum(self.between(s, max(f + d, 0), t, max(g + d, 0), False)[0] for d in (-8, -4, 0, 4)) / 4
                why = (['%.0f degrees apart' % near] if near < ALIKE else []) + (
                    ['wave ' + ', '.join('%d' % r[0] for r in sorted(rows[0] & rows[1]))] if rows[0] & rows[1] else [])
                throws = [self.rec(x)[0x10:0x1A] for x in (s, t)]
                if not rows[0] and not rows[1] and throws[0] == throws[1]:
                    why.append('no wave, and the other falls the same way')
                if why:
                    out.append((a, b, ' and '.join(why)))
        return out


class Worth:
    def __init__(self, power, time, crowd, hits, waves, far):
        self.power, self.time, self.hits, self.waves, self.far = power, time, hits, waves, far
        self.rate = power * 60 / time if time else 0.0
        self.crowd = crowd * 60 / time if time else 0.0


def disc(cells, x, z, r):
    for i in range(math.floor((x - r) / CELL), math.ceil((x + r) / CELL) + 1):
        for k in range(math.floor((z - r) / CELL), math.ceil((z + r) / CELL) + 1):
            if (i * CELL - x) ** 2 + (k * CELL - z) ** 2 <= r * r:
                cells.add((i, k))


def reach(cells):
    return max((k * CELL for _, k in cells), default=0) - ENEMY


def summary(m):
    """{name: Worth}: r2, r3, r4 = the squares of a rank with the link back; ring; cycle = squares, three rounds, link;
    s1-s4 = the strong chain of a rank; C2-C6"""
    out = {}
    for rank in range(4):
        slots, link = m.chain(rank)
        first = m.rec(FIRST)[10] if m.rec(FIRST)[10] != 0xFF else 0
        parts = [(s, m.cut(s) - (first if s == FIRST else 0)) for s in slots]
        ring = [(s, m.cut(s)) for s in m.endless()]
        if rank == 3 and ring:
            out['ring'], out['cycle'] = m.worth(ring), m.worth(parts + ring * 3 + [(OUT, m.length(OUT))])
        out['r%d' % (rank + 1)] = m.worth(parts + ([(link, m.length(link))] if link else []))
        if m.clip(0x154):
            out['s%d' % (rank + 1)] = m.worth(m.triangle(0x154, rank))
    out.update({n: m.worth(m.triangle(s, 3)) for n, s in m.branches().items()})
    return out


def show(m, name):
    w = summary(m)
    print(name)
    for k, v in w.items():
        print('  %-5s power %4d in %3d frames = %4.0f a second, crowd %5.0f, %2d hits, reach %4.0f%s' % (
            k, v.power, v.time, v.rate, v.crowd, v.hits, v.far, ', waves ' + ' '.join('%d/%d' % x for x in v.waves) if v.waves else ''))
    for s in m.endless():
        print('  %X, %d frames: %s' % (s, m.cut(s), '; '.join('at %d power %d, %.1f enemies, reach %.0f%s' % (
            t, p, min(area / ROOM, most or 1e9), far, ', wave %d' % row[0] if row else '') for t, p, area, far, most, row, _ in m.hits(s))))
    print('  joins of the endless part: ' + (', '.join('%X to %X %.0f (%.0f)' % x for x in m.joins()) or 'none'))
    for a, b, why in m.alike():
        print('  %s and %s end alike: %s' % (a, b, why))
    return w


def horse_line(m, name):
    print(name)
    for s in MOUNTED:
        if m.clip(s):
            print('  %X, %d frames, next at %d: %s' % (s, m.length(s), m.cut(s), '; '.join(
                what + (' passes over' if cells is not None and not cells else ', not measured' if cells is None else
                        ', lowest %.0f, area %.1f, %d to the left, %d to the right' % (
                            low, len(cells) * CELL * CELL / ROOM, max(max(i for i, _ in cells), 0) * CELL, max(-min(i for i, _ in cells), 0) * CELL))
                for what, low, cells in m.ridden(s))))


def horse(m, name=''):
    """-> faults: attacks on horseback that hit nobody on the ground, or less than those of the game"""
    out = []
    for s in MOUNTED if name not in HORSE_KNOWN else ():
        blows = m.ridden(s) if m.clip(s) else []
        if not blows or any(cells is None for _, _, cells in blows):     # rings on the ground, shots, chains
            continue
        best, least = max(len(cells) for _, _, cells in blows) * CELL * CELL / ROOM, LOW_TRIANGLE if s in (0x184, 0x19A) else LOW_SQUARE
        if best < least:
            out.append('%X on horseback: %s' % (s, 'passes over everybody, %.0f above the ground' % min(low for _, low, _ in blows) if not best
                                                else 'area %.1f on the ground, at least %.1f wanted' % (best, least)))
    return out


def line(m, name):
    w = summary(m)
    cell = lambda k, field='rate': '%.0f' % getattr(w[k], field) if k in w else '-'  # noqa: E731
    ring = m.endless()
    blows = '+'.join(str(len(m.hits(s))) for s in ring)
    rows = ' '.join(str(h[5][0]) for s in ring for h in m.hits(s) if h[5]) or '-'
    turn = {(a, b): t for a, b, t, _ in m.joins()}
    print('| ' + ' | '.join([
        name, ' / '.join(cell('r%d' % r) for r in (2, 3, 4)), blows, rows, '%d' % w['ring'].time if ring else '-', cell('ring'), cell('ring', 'crowd'),
        cell('ring', 'far'), '%.0f' % turn[ring[-1], ring[0]] if ring else '-', ' / '.join(cell('s%d' % r) for r in (1, 2, 3, 4)),
        ' / '.join(cell('C%d' % n) for n in range(2, 7)) if m.branches() else '-', '; '.join('%s = %s' % x[:2] for x in m.alike()) or '-']) + ' |')
    return w


HEAD = ('| Officer | Squares, rank 2 / 3 / 4 | Blows in the endless part | Its waves | Frames | Power a second | Crowd | Reach | Join back | '
        'Triangle alone, rank 1-4 | C2-C6 | End alike |')


def read(*path):
    with open(os.path.join(*path), 'rb') as f:
        return f.read()


def officer(pc, number):
    unit = os.path.join(pc, 'action', 'unit')
    motion = os.path.join(unit, 'motion')
    file = FILES.get(number, number)
    name = next(n for n in sorted(os.listdir(motion)) if n[:2] == '%02d' % file and n[2:3].isalpha() and n.endswith('.bin'))[:-4]
    body = next(n for n in sorted(os.listdir(os.path.join(unit, 'model'))) if n[1:4] == '%02d_' % number and n[0] in 'NP' and n.endswith('.g1m'))
    row, boxes = read(pc, 'action/weapon/model/WeaponData.bin')[number * 48:number * 48 + 2], read(pc, 'action/weapon/model/WeaponModelData.bin')
    held = {bone: struct.unpack_from('<6f', boxes, m * 32) if m != 0xFF else None for bone, m in zip((42, 41), row)}
    return File(shared_moves.whole(motion, read(motion, name + '.bin'), file), read(unit, 'model', body), held,
                Waves(read(motion, 'BulletData.bin'))), name


def weapons(blob):
    """weapon.bin -> {bone: box}"""
    flags, = struct.unpack_from('<I', blob, 8)
    box = struct.unpack_from('<6f', blob, 16)
    return {41: box, 42: box if flags & 1 else None}


def of_table(pc, who, data, mods=None):
    """a set, from its table under tools/newchars and its motion file"""
    unit, own = os.path.join(pc, 'action', 'unit'), b''
    body = read(mods, 'guests', who.HOST_FOLDER, 'body.g1m') if hasattr(who, 'HOST_FOLDER') else read(unit, 'model', who.HOST_BODY)
    if who.BULLETS:
        import bullets
        own = bullets.bullets(who.BULLETS, None, pc)
    left = who.BOX if who.WEAPON_FLAGS & (1 | 8 | 16) else None
    right = getattr(who, 'SECOND_BOX', None) if who.WEAPON_FLAGS & 16 else None if who.WEAPON_FLAGS & 8 else who.BOX
    return File(data, body, {41: right, 42: left}, Waves(read(unit, 'motion', 'BulletData.bin'), own))


def check(m, name=''):
    """-> faults of a set: joins of the endless part, triangle attacks with the same end, attacks on horseback"""
    out = ['%X to %X: %.0f degrees, the endless part jumps' % x[:3] for x in m.joins() if x[2] > OPEN]
    ring = m.worth([(s, m.cut(s)) for s in m.endless()])
    if not ring.time:
        out.append('no endless part')
    else:
        if round(ring.rate) < POWER:
            out.append('endless part: power %.0f a second, at least %d wanted' % (ring.rate, POWER))
        if not CROWD[0] <= round(ring.crowd) <= CROWD[1]:
            out.append('endless part: crowd %.0f, wanted %d to %d' % (ring.crowd, *CROWD))
    return out + ['%s and %s end alike: %s' % x for x in m.alike()] + horse(m, name)


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    how = a[-1] if a[-1:] in (['short'], ['horse']) else ''
    a = a[:-1] if how else a
    say, bad = {'short': line, 'horse': horse_line}.get(how, show), []
    if len(a) >= 2 and a[1] == 'stock':
        for n in map(int, a[2:] or range(41)):
            m, name = officer(a[0], n)
            say(m, name)
            bad += ['%s, %s' % (name, x) for x in horse(m)] if how == 'horse' else []
    elif len(a) in (5, 6) and a[1] == 'file':
        own = read(a[5]) if len(a) == 6 and a[5] != '-' else b''
        held = weapons(read(a[4])) if a[4] != '-' else {41: (-40.0, 0, 0, 270.0, 0, 0), 42: None}
        m = File(read(a[2]), read(a[3]), held, Waves(read(a[0], 'action/unit/motion/BulletData.bin'), own))
        say(m, a[2])
        bad = horse(m) if how == 'horse' else []
    elif len(a) in (4, 5) and a[1] == 'set':
        m = of_table(a[0], importlib.import_module(a[2]), read(a[3]), *a[4:])
        say(m, a[2])
        bad = check(m, a[2])
        if how == 'horse' and a[2] in HORSE_KNOWN:
            print('  not checked: ' + HORSE_KNOWN[a[2]])
    else:
        print(__doc__)
        return 2
    for x in bad:
        print('  FAULT ' + x)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
