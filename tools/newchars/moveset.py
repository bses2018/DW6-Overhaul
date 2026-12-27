"""Writes the motion file of a new character: the stock file of a host officer with the character's own square chain and
triangle attacks from another game.  Library of tools/newchars; a character file (jiangwei.py) holds the table.

Chain rules and slots: docs/re/import_orochi.md, section 2.  Every stock attack that this does not name stays as it is; a
stock clip that somebody else still needs moves to a free slot.
"""
import collections
import math
import struct

import build_container
import dw6tables
import g1a
from orochi_chain import add, dot, fade, frames, lerp, qexp, qinv, qmul, qrot, reach, slerp, smooth, turn, unit
from retarget import GROW, LEFT, LEGS, PIECE_L, PIECE_R, RIGHT, SHEATHED, angle, convert, hold
from stride import LONG_STEP, lengthen, shorten, stays

NONE, ATTACKS = 0x1FF, 0x140
WINDUP = 0x153                                  # stock start of every strong attack
SQUARES = 0x140, 0x14D                          # with 0x151: the square chain
# Hit types: where a wave starts.  The source has a mask of joints at +0x12 of its attack record (bits 0-3: right weapon,
# left weapon, right hand, left hand; bit 10: hips).  Take the same place: a wave that starts at the hips and flies slowly
# goes through the officer.
LEFT_HAND, RIGHT_HAND = 8, 9
HIPS = 18                                       # a wave around the officer
ORB_SPEED = 5                                   # a frame.  The source has 1: 119 units in its whole life.  Stock row 99 has 5

# hits: Swing(first, last) = the weapon; Both(first, last) = the weapons of both hands, one hit for each enemy;
# Wave(frame, row of BulletData, hit type)
# Shot(frame, row, hit type, last, every, turn) = an arrow.  It starts at the joint of that hit type, for ARROW where the piece in
# the right hand is, and has the sound of the bow instead of a swing.  With last and every: another one every so many frames up to
# the last.  turn: degrees to his left, and up.  Rows of the game: docs/re/moveset_sets.md, section 15.  sound: of something else
# than an arrow, and then it has the hit effect of the stock attack too.  Throw(...) = that, out of a hand
Swing = collections.namedtuple('Swing', 'first last piece', defaults=(1,))
Both = collections.namedtuple('Both', 'first last')
Wave = collections.namedtuple('Wave', 'first row type', defaults=(HIPS,))
ARROW, DRAW_CUE, SHOT_CUE, STRUCK = 5, 14, 15, 10       # STRUCK: the kind of hit effect of the arrows of the game
Shot = collections.namedtuple('Shot', 'first row type last every turn sound', defaults=(ARROW, None, 0, (0, 0), None))
WAVES = Wave, Shot


def Throw(first, row, hand=RIGHT_HAND, turn=(0, 0), last=None, every=0):
    return Shot(first, row, hand, last, every, turn, 1)


# clip: parts = [(source clip, first, last frame or None)]; after = clip at whose cut it begins; span = frames of the
# change from the pose before; like = stock clip that moves cape, hair and coat; open = the end leads on, no way to idle
# step = the pose before stands elsewhere: she takes two steps during the change, instead of sliding over the ground
Clip = collections.namedtuple('Clip', 'parts cut hits after span like open step', defaults=(False, False))
# In the parts of a clip or move: falls from the end of the part before onto this frame of a source clip, as a thrown thing.
# For a source that lets the game bring the officer down
Drop = collections.namedtuple('Drop', 'clip frame')
# Between two parts: the change to the next one takes so many frames, and both feet step to their new places
Step = collections.namedtuple('Step', 'span')
THROWN = 60                                     # so far from the hand a weapon has left it
GRAVITY = 0.7                                   # units a frame, every frame: as fast as the source falls at its end
# slot: role = stock slot that gives reaction, power and flags; more = a follow-up may come; next = attack that follows by
# itself; square = the square button may start the chain again; row = another BulletData row for its wave
Slot = collections.namedtuple('Slot', 'clip parent gate role more next square power row', defaults=(False, 0, True, None, None))
# link back to the first hit: length, frame at which the way there begins
Link = collections.namedtuple('Link', 'after gate length begin')


def rec(slot):
    return (slot - ATTACKS) * 64


def shot(r, at, row_at, hit):
    """what an arrow has in the attack record besides frame and row"""
    r[at + 2] = hit.last or hit.first
    left, up = hit.turn
    r[row_at + 1], r[row_at + 2] = up & 0xFF, left & 0xFF
    r[0x35] = hit.every or r[0x35]


def struck(r, hits):
    """an arrow has the hit effect of an arrow, whatever the stock attack has"""
    for k, hit in enumerate(hits):
        if isinstance(hit, Shot) and hit.sound is None:
            r[0x31 + k] = STRUCK


def shot_cues(hit, draw):
    """sounds of an arrow; draw: he takes his time and is heard drawing the bow"""
    out = [(DRAW_CUE, hit.first - 12)] if draw and hit.first > 13 and hit.sound is None else []
    return out + [(SHOT_CUE if hit.sound is None else hit.sound, f + 1) for f in range(hit.first, (hit.last or hit.first) + 1, max(hit.every, 5))]


def shift(series):
    """starts at the ground place 0, 0"""
    x, _, z = series[0][1][1]
    for p in series:
        p[1] = p[1][0], add(p[1][1], (-x, 0, -z))
    return series


def spread(series, most):
    """A dash of the source goes as far in a few frames as nobody goes here: what is more than `most` units in one frame goes to
    the frames beside it.  He comes just as far, and the clip keeps its length"""
    ways = [[b[1][1][k] - a[1][1][k] for k in (0, 2)] for a, b in zip(series, series[1:])]
    if len(ways) * most < sum(math.hypot(*w) for w in ways) * 1.2:
        raise ValueError('too far for %d frames' % len(ways))
    for _ in range(4000):
        over = [(i, math.hypot(*w)) for i, w in enumerate(ways) if math.hypot(*w) > most + 0.1]
        if not over:
            break
        for i, size in over:
            more = [v * (1 - most / size) for v in ways[i]]
            beside = [j for j in (i - 1, i + 1) if 0 <= j < len(ways)]
            for k in (0, 1):
                ways[i][k] -= more[k]
                for j in beside:
                    ways[j][k] += more[k] / len(beside)
    x, _, z = series[0][1][1]
    for p, w in zip(series[1:], ways):
        x, z = x + w[0], z + w[1]
        p[1] = p[1][0], (x, p[1][1][1], z)


def gap(world, hand):
    """distance from the hand to the line of the shaft"""
    turned, at = world[PIECE_R]
    return math.hypot(*qrot(qinv(turned), add(world[hand][1], at, -1))[1:])


def grip(world, hand):
    """the shaft as the hand sees it: rotation, its nearest point, and how far the hand is along it"""
    back = qinv(world[hand][0])
    r, o = qmul(back, world[PIECE_R][0]), qrot(back, add(world[PIECE_R][1], world[hand][1], -1))
    along = qrot(r, (1, 0, 0))
    slide = -dot(o, along)
    return r, add(o, along, slide), slide


def around(host, out, a, b, weights):
    """Two weapons that float: seen from the hips each goes around the body to its new place, never through it.  It keeps its
    speed around the body and loses it with the weight; what is then missing to the new place is added on the way."""
    old, new, worlds = ([host.rig.world(p) for p in s] for s in (a, b, out))
    n = len(out)
    for piece in (PIECE_R, PIECE_L):
        ways = []
        for s in (old, new):
            places = [add(w[piece][1], w[1][1], -1) for w in s]
            turns = [math.atan2(x, z) for x, _, z in places]
            ways.append((turns, [math.hypot(x, z) for x, _, z in places], [y for _, y, _ in places]))
        (at_a, far_a, up_a), (at_b, far_b, up_b) = ways
        at, moved = [at_a[0] if weights[0] < .5 else at_b[0]], [0.0]
        for f in range(1, n):
            w = weights[f]
            step = [math.remainder(s[f] - s[f - 1], 2 * math.pi) for s in (at_a, at_b)]
            at.append(at[-1] + step[0] * (1 - w) + step[1] * w)
            moved.append(moved[-1] + abs(w - weights[f - 1]))
        missing = math.remainder((at_a if weights[-1] < .5 else at_b)[-1] - at[-1], 2 * math.pi)
        for f, p in enumerate(out):
            w = weights[f]
            t = at[f] + (missing * moved[f] / moved[-1] if moved[-1] else 0)
            far, up = far_a[f] + (far_b[f] - far_a[f]) * w, up_a[f] + (up_b[f] - up_a[f]) * w
            put(host, p, worlds[f], piece, slerp(old[f][piece][0], new[f][piece][0], w),
                add(worlds[f][1][1], (far * math.sin(t), up, far * math.cos(t))))


def back_in_hand(out, a, b, weights):
    """A weapon that was shot off as an arrow: it is in the hand at once, instead of flying back during the change"""
    for p, u, v, w in zip(out, a, b, weights):
        for piece in (PIECE_R, PIECE_L):
            if w > 0 and max(math.hypot(*s[piece][1]) for s in (u, v)) > THROWN:
                p[piece] = v[piece]


def put(host, p, world, piece, turned, at):
    """a weapon at a place in the world"""
    q, o = world[host.rig.parent[piece]]
    p[piece] = unit(qmul(qinv(q), turned)), qrot(qinv(q), add(at, o, -1))


def blend(host, a, b, weights):
    """Two equally long lists of poses -> one, from a to b.  The weapon goes with the hand that holds it best in both
    lists.  The shaft turns the short way and rolls around itself: a plain change of the rotation would swing it out of
    the hand where the two lists hold it with another side up."""
    if host.staff:                                              # a stock pose has the staff at rest
        for p in (*a, *b):
            p.setdefault(GROW, ((0, 0, 0, 1), (host.staff, host.staff, 0.0)))
    for j, rest in (host.beads or {}).items():
        for p in (*a, *b):
            p.setdefault(j, rest)
    if host.scabbard:
        for p in (*a, *b):
            p.setdefault(SHEATHED, host.idle[SHEATHED])
    out = fade(a, b, weights)
    if host.floating:
        around(host, out, a, b, weights)
    if host.two:
        if host.thrown:
            back_in_hand(out, a, b, weights)
        return out
    old, new = ([host.rig.world(p) for p in s] for s in (a, b))
    fits = {h: sum(hold(gap(u, h)) * hold(gap(v, h)) for u, v in zip(old, new)) for h in (RIGHT, LEFT)}
    hand, last = max(fits, key=fits.get), None
    for p, u, v, w in zip(out, old, new, weights):
        (r, near, slide), (r2, near2, slide2) = grip(u, hand), grip(v, hand)
        swing = turn(qrot(r, (1, 0, 0)), qrot(r2, (1, 0, 0)))
        rest = qmul(qinv(qmul(swing, r)), r2)
        roll = 2 * math.atan2(rest[0], rest[3])
        while last is not None and abs(roll - last) > math.pi:      # the same way round in every frame
            roll += math.copysign(2 * math.pi, last - roll)
        if last is None or host.unwind and not w:                   # what it has turned before is not wound back
            roll = math.remainder(roll, 2 * math.pi)
        last = roll
        r = qmul(qmul(slerp((0, 0, 0, 1), swing, w), r), (math.sin(roll * w / 2), 0, 0, math.cos(roll * w / 2)))
        o = add(lerp(near, near2, w), qrot(r, (1, 0, 0)), -slide - (slide2 - slide) * w)
        world = host.rig.world(p)
        turned, at = qmul(world[hand][0], r), add(world[hand][1], qrot(world[hand][0], o))
        for piece in (PIECE_R, PIECE_L):
            q, o = world[host.rig.parent[piece]]
            p[piece] = unit(qmul(qinv(q), turned)), qrot(qinv(q), add(at, o, -1))
    return out


def drop(host, before, goal):
    """before: the last two poses in the air; goal: the pose in which the feet are on the ground -> poses from the last one"""
    a, b, down = before[0][1][1], before[1][1][1], goal[1][1][1]
    v = min(b[1] - a[1], 0.0)
    n = max(2, round((v + math.sqrt(v * v + 2 * GRAVITY * max(b[1] - down, 0))) / GRAVITY))
    out = blend(host, [before[1]] * (n + 1), [goal] * (n + 1), [smooth(f / n) for f in range(n + 1)])
    for f, p in enumerate(out):
        t, u = f / n, f - f * f / (2 * n)               # over the ground: slower and slower
        p[1] = p[1][0], (b[0] + (b[0] - a[0]) * u, b[1] * (1 - t * t) + down * t * t + v * f * (1 - t),
                         b[2] + (b[2] - a[2]) * u)
    return out


def lower(series, base, share):
    """a leap less high: the hips above the height `base` rise only so much of the way"""
    for p in series:
        x, y, z = p[1][1]
        p[1] = p[1][0], (x, base + (y - base) * share if y > base else y, z)


def enter(host, series, before, span):
    """the first frames come out of `before` (the poses that the attack before would go on with)"""
    span = min(span, len(series) - 1)
    old = [dict(before[min(i, len(before) - 1)]) for i in range(span + 1)]
    part = blend(host, old, series[:span + 1], [smooth(i / span) for i in range(span + 1)])
    for p, q in zip(part, series):
        p[1] = p[1][0], (q[1][1][0], p[1][1][1], q[1][1][2])          # the ground place is that of the new attack
    series[:span + 1] = part


def steps(host, series, span, high=0.22, most=12):
    """In the first frames both feet go from where they are to where they will be: one step after the other.  high: of the way"""
    rig = host.rig
    worlds = [rig.world(p) for p in series[:span + 1]]
    ways = {leg: math.dist(*((w[leg[2]][1][0], w[leg[2]][1][2]) for w in (worlds[0], worlds[-1]))) for leg in LEGS}
    order = sorted(LEGS, key=lambda leg: worlds[0][leg[2]][1][1], reverse=True)       # the raised foot first
    for (hip, knee, ankle, toe), first in zip(order, (0.0, 0.45)):
        (x0, y0, z0), (x1, y1, z1) = worlds[0][ankle][1], worlds[-1][ankle][1]
        up = min(ways[hip, knee, ankle, toe] * high, most)
        for f in range(1, span):
            t = min(max((f / span - first) / 0.55, 0), 1)
            w, u = worlds[f], smooth(t)
            reach(w, hip, knee, ankle, (x0 + (x1 - x0) * u, max(w[ankle][1][1], y0 + (y1 - y0) * u) + up * math.sin(math.pi * t),
                                        z0 + (z1 - z0) * u))
            for j in (hip, knee, ankle):
                series[f][j] = unit(qmul(qinv(w[rig.parent[j]][0]), w[j][0])), series[f][j][1]
    for p in series[1:span]:
        host.legs(p)


class Builder:
    def __init__(self, host, source, spec, stock, full=None, records=None):
        """full: class FullSet of fullset.py, for everything beside the attacks.  records: stock file of another officer, whose
        records the new attacks take instead of the host's: for an archer who gets a weapon to strike with"""
        self.full = full
        self.host, self.src, self.spec = host, source, spec
        host.thrown = getattr(spec, 'thrown', False)
        secs = dw6tables.sections(stock)
        self.rest = [bytes(x) for x in secs[3:]]
        self.stock_act, self.stock_att = bytes(secs[0]), bytes(secs[1])
        self.act, self.att = bytearray(secs[0]), bytearray(secs[1])
        self.role_act, self.role_att = map(bytes, dw6tables.sections(records)[:2]) if records else (self.stock_act, self.stock_att)
        self.slots = [bytes(x) for x in dw6tables.sections(secs[2])]
        self.made = {}                                                 # clip slot: poses
        self.added = {}                                                # clip slot: units that its steps got longer

    def clip_of(self, action):
        return struct.unpack_from('<I', self.act, action * 64 + 8)[0]

    # ---- poses

    def sequence(self, parts, blend, step=False):
        """source clips one after the other, in host poses; each change takes `blend` frames.  step: every change with a step of each foot, not only those after a Step"""
        out, always, step = [], step, None
        for part in parts:
            if isinstance(part, Step):
                step = part.span
                continue
            if isinstance(part, Drop):
                goal = convert(self.host, self.src, self.src.pose(*part))
                out += drop(self.host, out[-2:], goal)[1:]
                continue
            series = [convert(self.host, self.src, p) for p in self.src.series([part])]
            if out:
                x, _, z = out[-1][1][1]
                enter(self.host, series, [out[-1]], step or blend)
                if step or always:
                    steps(self.host, series, step or blend)
                step = None
                for p in series:
                    p[1] = p[1][0], add(p[1][1], (x, 0, z))
                out.pop()
            out += series
        return out

    def loose(self, series, like, cut):
        """cape, hair and coat: the stock clip of a like attack, stretched so that both cuts agree"""
        clip = self.host.clips[like]
        end, stock_cut = frames(clip), min(self.stock_att[rec(like) + 11] if like >= ATTACKS else 255, frames(clip))
        last = len(series) - 1
        cut = min(cut, last)
        names = [j for j in self.host.joints if j > 72]
        for f, p in enumerate(series):
            t = f * stock_cut / cut if f <= cut else stock_cut + (f - cut) * (end - stock_cut) / max(last - cut, 1)
            s = self.host.rig.sample(clip, t)
            for j in names:
                p[j] = s[j]

    def settle(self, series, start):
        """into the stance at the end, if the player stops"""
        n = len(series) - 1
        ws = [smooth((f - start) / max(n - start, 1)) for f in range(n + 1)]
        out = blend(self.host, series, [self.host.idle] * (n + 1), ws)
        for p, q in zip(out, series):
            p[1] = p[1][0], (q[1][1][0], p[1][1][1], q[1][1][2])
        return out

    def finish(self, slot, series):
        self.host.floor(series)
        self.made[slot] = series
        self.slots[slot] = self.written(series)

    def written(self, series, coarse=1.0):
        """coarse: how much more than usual the keys may leave the exact way"""
        self.host.wear(series)
        if self.host.chained:
            series = [self.host.free_end(p) for p in series]
        if self.host.scabbard:
            series = [self.host.in_scabbard(p) for p in series]
        joints, pattern = self.host.joints, self.host.pattern
        placed = {j for j, t in pattern.groups[0] if pattern.tracks[t].type == 4}
        tracks = [{'bone': j, 'rot': [p[j][0] for p in series], 'pos': [p[j][1] for p in series] if j in placed else None}
                  for j in joints]
        g = g1a.from_samples((len(series) - 1) / 60, 60, tracks, [joints, g1a.STOCK_GROUP1], tol_rot=0.003 * coarse,
                             tol_pos=0.15 * coarse)
        return g1a.write(g)

    def growing(self, series):
        """the same frames for the staff itself: joint 1 is its front end, joint 2 the other.  None: it keeps its length.
        Without a clip the game puts a weapon into its rest pose by itself (docs/re/new_characters.md 12)."""
        if self.host.beads:
            return self.string(series)
        rest = self.host.staff
        sizes = [p[GROW][1] if GROW in p else (rest, rest, 0.0) for p in series]
        if all(abs(v - rest) < 0.5 for s in sizes for v in s[:2]):
            return None
        turns, ends = [(0.0, 0.0, 0.0, 1.0)] * len(series), ([0.0] * len(series), [s[0] for s in sizes], [-s[1] for s in sizes])
        g = g1a.from_samples((len(series) - 1) / 60, 60,
                             [{'bone': j, 'rot': turns, 'pos': [(x, 0.0, 0.0) for x in xs]} for j, xs in enumerate(ends)],
                             tol_rot=0.003, tol_pos=0.2)
        return g1a.write(g)

    def string(self, series):
        """the same frames for a weapon with joints of its own, BEAD + 1 and up; joint 0 is the place in the hand"""
        rest = self.host.beads
        if self.host.chained:
            series, still = [self.host.free_end(p) for p in series], self.host.free_end(self.host.idle)
            rest = {j: still[j] for j in rest}
        if all(math.dist(p.get(j, r)[1], r[1]) < 1.0 and angle(p.get(j, r)[0], r[0]) < 4 for p in series for j, r in rest.items()):
            return None
        still = [((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))] * len(series)
        ways = [still] + [[p.get(j, r) for p in series] for j, r in rest.items()]
        g = g1a.from_samples((len(series) - 1) / 60, 60, [{'bone': j, 'rot': [q for q, _ in w], 'pos': [o for _, o in w]}
                                                          for j, w in enumerate(ways)], tol_rot=0.01, tol_pos=0.5)
        return g1a.write(g)

    def tail(self, slot, cut):
        """what comes behind the cut of a clip that is already made"""
        return self.made[slot][cut:]

    def attack_clip(self, slot, c):
        between = getattr(self.spec, 'between', {}).get(slot)       # frames of the changes inside, where the feet go another way
        series = shift(self.sequence(c.parts, between or self.spec.blend, bool(between)))
        if slot in getattr(self.spec, 'low', ()):
            lower(series, self.host.idle[1][1][1], self.spec.low[slot])
        if slot in getattr(self.spec, 'way', ()):                   # less far over the ground than in the source
            for p in series:
                x, y, z = p[1][1]
                p[1] = p[1][0], (x * self.spec.way[slot], y, z * self.spec.way[slot])
        if slot in getattr(self.spec, 'leap', ()):                  # so many units up to the cut, less in the air
            shorten(self.host, series, c.cut, self.spec.leap[slot])
        if slot in getattr(self.spec, 'go', ()):                    # clips of a run that stay in one place: units a frame
            first, last, speed = self.spec.go[slot]
            for f, p in enumerate(series):
                x, y, z = p[1][1]
                p[1] = p[1][0], (x, y, z + (min(max(f, first), last) - first) * speed)
        if getattr(self.spec, 'fastest', None):
            spread(series, self.spec.fastest)
        if not c.open:                                              # the source goes on at once: time for the way to idle
            series += [dict(series[-1]) for _ in range(c.cut + 28 - len(series))]
        self.loose(series, c.like, c.cut)
        n = len(series) - 1
        if not c.open:
            series = self.settle(series, max(c.cut + 4, n - self.spec.settle))
        if c.after == 'idle':
            enter(self.host, series, [self.host.idle], c.span)
        elif c.after == 'windup':
            enter(self.host, series, [self.windup], c.span)
        else:
            enter(self.host, series, self.tail(c.after, self.spec.clips[c.after].cut), c.span)
            if c.step:
                steps(self.host, series, c.span)
        rate, far = getattr(self.spec, 'stride', None), getattr(self.spec, 'far', {}).get(slot)
        if far:                                                     # so many units up to the cut, with long steps
            self.added[slot] = lengthen(self.host, series, c.cut, far / c.cut, step=LONG_STEP)
        elif rate:
            square = SQUARES[0] <= slot <= SQUARES[1] or slot == 0x151
            until = c.cut if square or c.open else max(getattr(h, 'last', None) or h.first for h in c.hits)
            if square or slot in getattr(self.spec, 'on_foot', ()) or stays(self.host, series, until):
                self.added[slot] = lengthen(self.host, series, until, rate, getattr(self.spec, 'most', None) if square else None)
        self.finish(slot, series)

    def link_clip(self, slot, link):
        """from the cut of an attack into frame START of the first hit"""
        first, start = self.made[self.spec.first], self.spec.start
        old = self.tail(link.after, self.spec.clips[link.after].cut)
        old = [old[min(t, len(old) - 1)] for t in range(link.length + 1)]
        new = [first[max(start - link.length + t, 0)] for t in range(link.length + 1)]
        ws = [smooth((t - link.begin) / (link.length - link.begin)) for t in range(link.length + 1)]
        out, x, z = blend(self.host, old, new, ws), 0.0, 0.0
        for t, p in enumerate(out):
            if t:
                a, b = (add(s[t][1][1], s[t - 1][1][1], -1) for s in (old, new))
                x, z = x + a[0] + (b[0] - a[0]) * ws[t], z + a[2] + (b[2] - a[2]) * ws[t]
            p[1] = p[1][0], (x, p[1][1][1], z)
        if getattr(self.spec, 'link_steps', False):
            steps(self.host, out, link.length)
        self.finish(slot, out)

    # ---- records

    def record(self, slot, s):
        c = self.spec.clips[s.clip]
        length = len(self.made[s.clip]) - 1
        square = slot < 0x14E or slot == 0x151
        r = bytearray(self.role_att[rec(s.role):rec(s.role) + 64])
        if r[0x0C] == 0xFF:
            raise ValueError('attack %X: the stock attack %X hits nobody' % (slot, s.role))
        struct.pack_into('<H', r, 8, NONE if s.parent is None else s.parent)
        channel = bytes(r[0x0C:0x1A])
        both = isinstance(c.hits[0], Both)
        hits = [Swing(*c.hits[0], piece) for piece in (1, 0)] if both else c.hits
        r[3] = r[3] & 0xEF | (0x10 if both else 0)
        empty = b'\xff\xff\xff\x00' + channel[4:]
        for at, row_at, k in ((0x0C, 0x28, 0), (0x1A, 0x2B, 1)):
            hit = hits[k] if k < len(hits) else None
            r[at:at + 14] = channel if hit else empty
            r[row_at:row_at + 3] = b'\xff\x00\x00'
            if isinstance(hit, Swing):
                r[at], r[at + 1], r[at + 2] = hit.piece, hit.first, hit.last
            elif hit:
                r[at], r[at + 1], r[at + 2] = hit.type, hit.first, hit.first
                r[row_at] = s.row or hit.row
                if isinstance(hit, Shot):
                    shot(r, at, row_at, hit)
        if getattr(self.spec, 'waves', False):                      # the source has a wave where the stock attack has none
            waves = any(isinstance(h, WAVES) for h in hits)
            r[2], r[3] = r[2] & 0x7F | waves << 7, r[3] & 0xFB | waves << 2
        if s.power:
            first, second = s.power if isinstance(s.power, tuple) else (s.power, s.power)       # a pair: one for each hit
            r[0x0F] = first
            if len(hits) > 1:
                r[0x1D] = second
        # the kind of hit effect of the second channel: 0xFF without one
        r[0x32] = 0xFF if len(hits) < 2 else r[0x31] if r[0x32] == 0xFF else r[0x32]
        struck(r, hits)
        if square:
            r[0], r[11] = s.gate, c.cut
            r[10] = self.spec.start if slot == self.spec.first else 0xFF
        else:
            r[0] = 0x40 | s.gate
            r[1] = 1 if s.more else 0
            r[10] = c.cut if s.more else 0xFF
            r[11] = 0xFF if s.next else length - 10
        if r[0x2F] < 0x13:                                          # shout, two frames before the hit
            r[0x30] = max(1, c.hits[0].first - 2) if c.hits else 0xFF
        self.att[rec(slot):rec(slot) + 64] = r
        like = s.role if square else self.spec.strong_action
        a = bytearray(self.role_act[like * 64:like * 64 + 64])
        if not square:
            a[0] = (1 if s.more else 0) if s.next else 0x0F if s.square else 0x0E
            if a[0] & 1:                    # without this bit the game takes no button, whatever the action allows
                self.att[rec(slot) + 3] |= 1
        late = self.spec.late if slot not in self.spec.at_cut and not square else a[14]
        struct.pack_into('<IHB', a, 8, s.clip, s.next, late)
        cues = []
        for hit in c.hits:
            if isinstance(hit, Shot):
                cues += shot_cues(hit, not square)
                continue
            cues.append((self.spec.swing_cue, min(hit.first + 2, c.cut - 2)))
            if isinstance(hit, Wave):
                cues.append((self.spec.wave_cue, hit.first))
        self.act[slot * 64:slot * 64 + 64] = dw6tables.pack_cues(bytes(a), sorted(set(cues), key=lambda x: x[1])[:4])

    def plain_link(self, slot):
        """The officers with a club or a pole of the shared moves begin their chain again with a hit of its own (1C3-1C5); here
        the records of a link become like those of the others: no hit, the buttons are free, and it goes on in the first square"""
        a, r = bytearray(64), bytearray(64)
        a[0], a[2], a[0x11] = 0x0F, 0x20, 0xFF
        struct.pack_into('<IH', a, 8, slot, self.spec.first)
        struct.pack_into('<2I', a, 0x14, NONE, NONE)
        r[2], r[3], r[10], r[11] = 8, 1, 0xFF, 0xFF
        struct.pack_into('<H', r, 8, NONE)
        r[0x0C:0x28] = (b'\xff\xff\xff\x00\x00\xff\xff\x01\xff\xff\xff\x01\xff\xff') * 2
        r[0x28:0x34] = b'\xff\x00\x00\xff\x00\x00\xff\xff\xff\xff\xff\x00'
        self.act[slot * 64:slot * 64 + 64] = dw6tables.pack_cues(bytes(a), [])
        self.att[rec(slot):rec(slot) + 64] = r

    # ---- all

    def build(self):
        spec = self.spec
        new = set(spec.clips) | set(spec.links)
        mine = set(spec.slots) | set(spec.links) | set(range(ATTACKS, 0x14E)) | set(spec.cleared)
        # a stock clip that another action still plays moves to a free slot
        named = {self.clip_of(s) for s in range(512)} | new | mine
        free = [s for s in range(0x1FE, ATTACKS, -1) if not self.slots[s] and s not in named]
        moved = {}
        for s in range(512):
            old = self.clip_of(s)
            if old in new and s not in mine and self.slots[old]:
                if old not in moved:
                    moved[old] = free.pop(0)
                    self.slots[moved[old]] = self.slots[old]
                struct.pack_into('<I', self.act, s * 64 + 8, moved[old])
        self.moved = moved
        for s in spec.slots:                                        # no stock attack may be lost
            used = any(self.stock_act[s * 64:s * 64 + 8]) or struct.unpack_from('<I', self.stock_act, s * 64 + 8)[0] != NONE
            if used and s not in spec.replaced:
                raise ValueError('attack slot %X is in use' % s)
        self.windup = self.host.rig.sample(self.host.clips[WINDUP], frames(self.host.clips[WINDUP]))
        full = self.full(self) if self.full else None
        if full:                                                    # the stance, before the attacks start from it
            full.begin()
        for s, c in spec.clips.items():
            self.attack_clip(s, c)
        for s, link in spec.links.items():
            self.link_clip(s, link)
        for s, v in spec.slots.items():
            self.record(s, v)
        for s in [*range(ATTACKS, 0x14E), *spec.cleared]:           # attacks of the host that would get in the way
            if s not in spec.slots:
                self.att[rec(s):rec(s) + 8] = bytes(8)
                struct.pack_into('<H', self.att, rec(s) + 8, NONE)
                self.att[rec(s) + 0x28:rec(s) + 0x2E] = b'\xff\x00\x00' * 2    # nor its waves
                self.act[s * 64:s * 64 + 8] = bytes(8)
                struct.pack_into('<I', self.act, s * 64 + 8, NONE)
        if spec.stiff:                                              # no motion for the joints of the host's weapon
            for s in range(512):
                struct.pack_into('<2I', self.act, s * 64 + 0x14, NONE, NONE)
        for s, link in spec.links.items():
            if getattr(spec, 'plain_links', False):
                self.plain_link(s)
            self.att[rec(s)] = link.gate
            if s != 0x152:
                struct.pack_into('<H', self.att, rec(s) + 8, link.after)
            struct.pack_into('<I', self.act, s * 64 + 8, s)
        if full:
            full.finish()
            if getattr(spec, 'no_joints', False):                   # acts() starts from stock records, which have them again
                for s in range(512):
                    struct.pack_into('<2I', self.act, s * 64 + 0x14, NONE, NONE)
        if getattr(spec, 'shown', False):
            # An archer's records hide the arrow while it is not in her hand: from frame +0x1C to +0x1D (+0x1E, +0x1F: the other
            # hand), or, with the bits 14 and 15 of the flags, all but those (FUN_004e3d80).  Another weapon is always seen
            for s in range(512):
                self.act[s * 64 + 0x1C:s * 64 + 0x20] = b'\xff' * 4
                self.act[s * 64 + 5] &= 0x3F
        self.grown = set()
        if self.host.staff or self.host.beads:
            weapon = [b''] * 512
            if any(len(x) for x in dw6tables.sections(self.rest[0])):
                raise ValueError('the weapon of the host has motions of its own')
            for s, series in {**(full.new if full else {}), **self.made}.items():
                clip = self.growing(series)
                if clip:
                    self.grown.add(s)
                    weapon[s] = clip
            for a in range(512):
                if self.clip_of(a) in self.grown:
                    struct.pack_into('<I', self.act, a * 64 + 0x14, self.clip_of(a))
            self.rest[0] = build_container.pack_bank(weapon)
        banks = [build_container.pack_bank(self.slots)] + self.rest
        return build_container.pack_container([bytes(self.act), bytes(self.att)] + banks)
