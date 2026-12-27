"""Everything beside the square chain and the triangle attacks: stance, runs, jump, dash and air attacks, Musou, horse,
clash, throws, hurt and poses.  Library of tools/newchars; a character file holds the table (its FULL).

moveset.Builder calls begin() before it makes the attacks, so that they start from the character's own stance and end in
it, and finish() behind them.  What the slots mean: docs/re/import_orochi.md, "Every move of slot 42".  Stock clips that
stay but begin or end in the stance of the host are led into the new one.
"""
import collections
import math
import struct

import dw6tables
from moveset import (ATTACKS, NONE, PIECE_L, PIECE_R, WAVES, WINDUP, Both, Drop, Shot, Swing, Wave, blend, drop, enter, lower, put, rec,
                     shift, shot, shot_cues, spread, struck)
from orochi_chain import add, dot, frames, qexp, qinv, qmul, qrot, reach, smooth, unit
from retarget import LAST_BODY, LEFT, LEGS, OWN, RIGHT, SHEATHED, convert

# parts: [(source clip, first frame, last, number of frames or None, share of its way over the ground)] or a list of poses
# like: stock slot that moves cape, hair and coat; begin, end: slot or (slot, frame) of a new clip, None = as it comes;
# ground = no foot below the ground; loop = the end leads into the first frame; after = goes on where that clip ends
# way over the ground: None = that of the source (times share); FIT = the same, but it ends where the stock clip ends;
# SCALE = as far forward as the stock clip; TRACK = the way of the stock clip, frame by frame (a partner clip runs beside)
# ENDS = the way of the source, moved as a whole so that it ends where the stock clip ends: the victory, whose camera is the
# host's.  Walk(n) as a part: n frames of the walk without guard (slot 37), at the speed of its own steps
# LEVEL = in the air the hips stay at the height of the falling pose, the game moves the officer up and down
Move = collections.namedtuple('Move', 'parts like begin end ground loop after way', defaults=(
    None, None, True, False, None, None))
FIT, SCALE, TRACK, WHOLE, LEVEL, ENDS = 'fit', 'scale', 'track', 'whole', 'level', 'ends'     # WHOLE = TRACK with the height
Walk = collections.namedtuple('Walk', 'frames')
Stand = collections.namedtuple('Stand', 'frames')                # as a part: n frames of the stance
STROLL = 0x37
# action: clip = its slot (None: the same number); base = stock action whose records it takes; follow, cut, start: frames
# gate = first byte of the attack record; square = low half of the first byte of the action record; blend: frames into it
# reach: the weapon hits 100 units further than it is long (bit 27, FUN_004e42d0), as every short weapon of the game does on a horse
Act = collections.namedtuple('Act', 'clip next hits follow cut start parent power base square gate blend reach', defaults=(None,) * 13)
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
IDLE, RUN, FAST, GUARD_IN, GUARD, GUARD_OUT, FALL, SADDLE = 0, 5, 6, 0xB, 0xC, 0xD, 0x18, 0x44
# slot: (source clip, frames, direction).  The steps get the length that fits the speed of the stock clip
LOOPS = {RUN: (5, 39, Z), FAST: (5, 29, Z), 7: (7, 90, Z), 8: (8, 90, BACK), 9: (9, 90, SIDE_L), 0xA: (10, 90, SIDE_R),
         0xE: (7, 34, Z), 0xF: (8, 34, BACK), 0x10: (9, 34, SIDE_L), 0x11: (10, 34, SIDE_R), 0x37: (7, 75, Z),
         0x12: (7, 90, Z), 0x13: (8, 90, BACK), 0x14: (9, 90, SIDE_L), 0x15: (10, 90, SIDE_R)}
FREE_HANDS = (7, 8, 9, 0xA, 0x37)                           # walk without guard: the arms of the stance
TURNS = {1: (1, 0), 2: (2, 180), 3: (3, 90), 4: (4, -90)}   # slot: (source clip, turn in degrees)
GUARD_CLIP, AIR = 6, (11, 12, 13, 14, 15)                   # source clips: guard; jump, turn, fall, landing, landing from high up
HURT = range(0x68, 0x74)
BLOCKS = (0x16C, 0x16D, 0x16F, 0x172, 0x173, 0x174)
JUMP = (0x16, 0x17, FALL, 0x19, 0x1A)
RIDE = (0x45, 0x46, 0x4D, 0x4E, 0x4F, 0x50, 0x51, 0x52, 0x53, 0x55, 0x57, 0x58, 0x59)
PARTNER = (0x7E, 0x7F, 0x80)                                # belong to the attack of the other officer
PRESS, FLIP, RECOVER, RUN_SWING = 0x1A0, 0x196, 0x197, 0x160
MUSOU = range(0x185, 0x192)                                 # the long one, step by step
LEAD_IN = 8                                                 # frames out of the saddle pose, which a swing behind another one skips
CHEST, ARMS = (19, 20, 21, 22), (*range(23, 73), PIECE_R, PIECE_L)
ANKLES = (15, 16)


def yaw(degrees):
    a = math.radians(degrees) / 2
    return 0.0, math.sin(a), 0.0, math.cos(a)


def heading(q):
    x, _, z = qrot(q, (0, 0, 1))
    return math.degrees(math.atan2(x, z))


def far(p, q, last=42):
    """largest turn between two poses in degrees, body and weapon (last = 40: without the weapon)"""
    return max(math.degrees(2 * math.acos(min(1, abs(dot(p[j][0], q[j][0]))))) for j in range(1, last + 1) if j in p and j in q)


def sway(clip, a, b, n):
    """there and back in 2 n frames: a pose that breathes"""
    return [(clip, a, b, n, 0, True), (clip, b, a, n, 0, True)]


class FullSet:
    def __init__(self, builder, table):
        self.b, self.host, self.src, self.t = builder, builder.host, builder.src, table
        self.new, self.led, self.log = {}, [], []
        self.floating = builder.host.floating
        self.other = getattr(table, 'regrip', False)
        self.own = getattr(table, 'own_stance', False)      # he stands, walks, runs, jumps, guards and staggers as in his stock
        self.kept = set()                                   # clips, which hold the new weapon well: only the attacks are new
        self.stock = dict(self.host.clips)

    # ---- small tools

    def pose(self, clip, frame):
        return {**self.host.idle, **convert(self.host, self.src, self.src.pose(clip, frame))}

    def old(self, slot, n=None):
        """a stock clip as poses, in its own number of frames or in n"""
        clip = self.stock[slot]
        end = frames(clip)
        n = end if n is None else n
        out = [{**self.old_idle, **self.host.rig.sample(clip, f * end / n)} for f in range(n + 1)]
        for p in out if self.other and not self.own else ():
            self.regrip(p)
        for p in out if self.floating else ():
            self.float_by(p, self.host.idle)
        return out

    def float_by(self, p, like):
        """Weapons that float: beside the hips as in the pose `like`, whatever the body does; open hands"""
        world, stance = self.host.rig.world(p), self.host.rig.world(like)
        for piece in (PIECE_R, PIECE_L):
            put(self.host, p, world, piece, stance[piece][0], add(world[1][1], add(stance[piece][1], stance[1][1], -1)))
        p.update({j: self.host.idle[j] for j in range(43, LAST_BODY + 1)})

    def regrip(self, p):
        """The host holds another kind of weapon in his stock clips: here the new one lies in the right hand as in the stance.
        regrip = {..., 'each': True}: one weapon in each hand, and both lie as in the stance"""
        world, idle = self.host.rig.world(p), self.host.rig.world(self.host.idle)
        if self.other.get('each'):
            for piece, hand in ((PIECE_R, RIGHT), (PIECE_L, LEFT)):
                back, (q, o) = qinv(idle[hand][0]), world[hand]
                put(self.host, p, world, piece, qmul(q, qmul(back, idle[piece][0])),
                    add(o, qrot(q, qrot(back, add(idle[piece][1], idle[hand][1], -1)))))
            p.update({j: self.host.idle[j] for j in (*range(43, LAST_BODY + 1), SHEATHED) if j in self.host.idle})
            return
        back = qinv(idle[RIGHT][0])
        turned = qmul(world[RIGHT][0], qmul(back, idle[PIECE_R][0]))
        at = add(world[RIGHT][1], qrot(world[RIGHT][0], qrot(back, add(idle[PIECE_R][1], idle[RIGHT][1], -1))))
        for piece in (PIECE_R, PIECE_L):
            q, o = world[self.host.rig.parent[piece]]
            p[piece] = unit(qmul(qinv(q), turned)), qrot(qinv(q), add(at, o, -1))
        p.update({j: self.host.idle[j] for j in range(43, LAST_BODY + 1)})

    def one_piece(self, p):
        """one weapon: the second joint goes with the first"""
        if not self.host.two:
            w = self.host.rig.world(p)
            q, o = w[self.host.rig.parent[PIECE_L]]
            p[PIECE_L] = unit(qmul(qinv(q), w[PIECE_R][0])), qrot(qinv(q), add(w[PIECE_R][1], o, -1))

    def dress(self, series, like):
        """cape, hair and coat: those of a stock clip, stretched"""
        clip, n = self.stock[like], len(series) - 1
        for f, p in enumerate(series):
            q = self.host.rig.sample(clip, f * frames(clip) / n)
            # clips that several officers share do not move every loose joint of each of them
            p.update({j: q.get(j) or self.host.rig.rest[j] for j in self.host.joints if j > LAST_BODY})

    def helpers(self, p):
        rig = self.host.rig
        for j in self.host.rules:
            p[j] = unit(qmul(rig.rest[j][0], qexp(self.host.helper(j, p)))), rig.rest[j][1]

    def at(self, ref):
        slot, f = ref if isinstance(ref, tuple) else (ref, 0)
        series = self.new.get(slot) or self.old(slot)                       # a stock clip that stays
        return series[min(f, len(series) - 1) if f >= 0 else len(series) + f]

    def lead_out(self, series, goal, span):
        n = len(series) - 1
        span = min(span, n)
        ws = [smooth((f - (n - span)) / max(span, 1)) if f >= n - span else 0.0 for f in range(n + 1)]
        out = blend(self.host, series, [goal] * (n + 1), ws)
        for p, q in zip(out, series):
            p[1] = p[1][0], (q[1][1][0], p[1][1][1], q[1][1][2])
        return out

    def pieces(self, parts):
        """one series out of parts of source clips; the end of one leads into the next"""
        out = []
        for part in parts:
            if isinstance(part, Drop):
                out += drop(self.host, out[-2:], self.pose(*part))[1:]
                continue
            if isinstance(part, Walk):
                steps = self.walk(part.frames, out[-1][1][1] if out else (0, 0, 0))
                if out and self.own:                                        # his stock walk holds the weapon in another way
                    enter(self.host, steps, out[-1:], 20)
                out += steps[1 if out else 0:]
                continue
            if isinstance(part, Stand):
                idle = self.new[IDLE]
                part, share = [dict(idle[f % (len(idle) - 1)]) for f in range(part.frames + 1)], 0
                k = None
            else:
                k, first, last, count, share, *ease = part
                part = self.piece_of(k, first, last, count, ease)
            x0, _, z0 = part[0][1][1]
            x1, _, z1 = out[-1][1][1] if out else (0, 0, 0)
            for p in part:
                x, y, z = p[1][1]
                p[1] = p[1][0], (x1 + (x - x0) * share, y, z1 + (z - z0) * share)
            if out:
                last = out.pop()
                if far(last, part[0], 40) > getattr(self.t, 'join', 25):    # else the source goes on like this, too
                    enter(self.host, part, [last], 8)
            out += part
        return out

    def piece_of(self, k, first, last, count, ease):
        count = count or last - first
        steps = [smooth(f / count) if ease else f / count for f in range(count + 1)]
        return [self.pose(k, first + (last - first) * t) for t in steps]

    def walk(self, n, start):
        steps = self.new[STROLL]
        speed = self.low_foot_speed(steps, Z)
        out = [dict(steps[f % (len(steps) - 1)]) for f in range(n + 1)]
        for f, p in enumerate(out):
            p[1] = p[1][0], add(p[1][1], (start[0], 0, start[2] + speed * f))
        return out

    # ---- stance

    def begin(self):
        """before the attacks are made"""
        self.old_idle = self.host.idle
        if self.own:
            self.b.windup = self.pose(*self.t.windup)
            return
        self.host.idle = self.pose(0, 0)
        self.host.floor([self.host.idle])
        if getattr(self.t, 'soles', False):                                 # shoes that are higher than the host's
            self.host.stand(self.host.idle)
        self.b.windup = self.pose(*self.t.windup)

    def low_foot_speed(self, series, way):
        """how fast the standing foot goes back, in units a frame"""
        worlds = [self.host.rig.world(p) for p in series]
        out = []
        for a, b in zip(worlds, worlds[1:]):
            foot = min(ANKLES, key=lambda j: a[j][1][1] + b[j][1][1])
            out.append(-dot(add(b[foot][1], a[foot][1], -1), way))
        out.sort()
        return sum(out[len(out) // 4:-(len(out) // 4)]) / len(out[len(out) // 4:-(len(out) // 4)])

    def restride(self, series, k):
        """longer or shorter steps: each foot keeps its height and the middle of its way over the ground"""
        rig = self.host.rig
        worlds = [rig.world(p) for p in series]
        for hip, knee, ankle, _ in LEGS:
            path = [w[ankle][1] for w in worlds[:-1]]
            mx, mz = sum(p[0] for p in path) / len(path), sum(p[2] for p in path) / len(path)
            for p, w in zip(series, worlds):
                x, y, z = w[ankle][1]
                reach(w, hip, knee, ankle, (mx + (x - mx) * k, y, mz + (z - mz) * k))
                for j in (hip, knee, ankle):
                    p[j] = unit(qmul(qinv(w[rig.parent[j]][0]), w[j][0])), p[j][1]
        for p in series:
            self.helpers(p)

    def falls(self, series, way):
        """the frame at which each foot is furthest forward: there it comes down"""
        return {j: max(range(len(series) - 1), key=lambda f: dot(self.host.rig.world(series[f])[j][1], way)) for j in ANKLES}

    def steps(self, slot, series, way):
        """footstep sounds: as far behind the step as in the stock clip"""
        a = bytes(self.b.act[slot * 64:slot * 64 + 64])
        old, count = self.old(slot), len(series) - 1
        n = len(old) - 1
        was, now, cues = self.falls(old, way), self.falls(series, way), []
        for c, f in dw6tables.cues(a):
            if c != 0xFF:
                j = min(ANKLES, key=lambda j: (f - was[j]) % n)
                cues.append((c, (now[j] + round((f - was[j]) % n * count / n)) % count or 1))
        if cues:
            self.b.act[slot * 64:slot * 64 + 64] = dw6tables.pack_cues(a, sorted(cues, key=lambda x: x[1]))

    def finish_loop(self, slot, series, on_ground=True):
        self.dress(series, slot)
        if on_ground:
            self.host.floor(series)
        series = self.lead_out(series, series[0], 6)
        if on_ground and min(self.host.lows(series)) < -1:  # the way back to the first pose can press a foot into the ground
            self.host.floor(series)
        self.new[slot] = series
        return series

    def turn(self, slot):
        """start and turn: the source turns the officer at once and only plays the first steps.  DW6 wants the turn in the
        clip, so way and turn are those of the stock clip."""
        k, final = {**TURNS, **getattr(self.t, 'turns', {})}[slot]
        old = self.old(slot)
        n, last, way = len(old) - 1, 0.0, []
        for p in old:
            h = heading(qmul(p[1][0], qinv(old[-1][1][0]))) + final
            h -= 360 * round((h - last) / 360)
            way.append(h)
            last = h
        off = way[0], way[-1] - final
        if abs(off[1]) > 180:                                               # it turns over the other side
            final += 360 * round(off[1] / 360)
            off = way[0], way[-1] - final
        series = self.pieces([(k, 0, self.src.length(k), n, 0)])
        self.dress(series, slot)
        enter(self.host, series, [self.host.idle], max(4, n - 2))
        series = self.lead_out(series, self.new[RUN][0], 4)
        for f, p in enumerate(series):
            h = way[f] - off[0] - (off[1] - off[0]) * f / n
            x, _, z = old[f][1][1]
            p[1] = unit(qmul(yaw(h), p[1][0])), (x, p[1][1][1], z)
        self.host.floor(series)
        self.new[slot] = series

    def keep(self):
        """own_stance: the stock clips stay as they are, and the new moves begin and end in them"""
        for s in (IDLE, GUARD_IN, GUARD, GUARD_OUT, *LOOPS, *TURNS, *JUMP, FLIP, RECOVER, *HURT, *BLOCKS, PRESS):
            if s in self.stock:
                self.new[s] = self.old(s)
                self.kept.add(s)

    def stance(self):
        n = self.src.length(0)
        idle = self.finish_loop(IDLE, self.pieces([(0, 0, n, None, 0)]))
        k = getattr(self.t, 'guard', GUARD_CLIP)
        self.finish_loop(GUARD, self.pieces([(k, 0, self.src.length(k), None, 0)]))
        for s, (k, count, way) in {**LOOPS, **self.t.loops}.items():
            series = self.pieces([(k, 0, self.src.length(k), count, 0)])
            if s in getattr(self.t, 'glide', ()):                           # he is carried: no steps and no feet on the ground
                self.finish_loop(s, series, False)
                a = bytes(self.b.act[s * 64:s * 64 + 64])
                self.b.act[s * 64:s * 64 + 64] = dw6tables.pack_cues(a, [])
                continue
            want, have = self.low_foot_speed(self.old(s), way), self.low_foot_speed(series, way)
            ratio = min(max(want / have, 0.6), 1.2)
            self.restride(series, ratio)
            if s in FREE_HANDS:
                for f, p in enumerate(series):
                    p.update({j: idle[f * (len(idle) - 1) // count][j] for j in ARMS})
                    self.helpers(p)
            series = self.finish_loop(s, series)
            self.steps(s, series, way)
            self.log.append('%X: %.1f a frame, stock %.1f, steps %d %%' % (s, self.low_foot_speed(series, way), want, ratio * 100))
        for s in TURNS:
            self.turn(s)
        a, b = self.new[IDLE][0], self.new[GUARD][0]
        for s, p, q in ((GUARD_IN, a, b), (GUARD_OUT, b, a)):
            n = frames(self.stock[s])
            self.new[s] = blend(self.host, [p] * (n + 1), [q] * (n + 1), [smooth(f / n) for f in range(n + 1)])
            self.dress(self.new[s], s)
            self.new[s][0], self.new[s][-1] = dict(p), dict(q)
            self.host.floor(self.new[s])

    # ---- single moves

    def lean(self, p):
        w = self.host.rig.world(p)
        x, _, z = add(w[22][1], w[1][1], -1)
        return x, z

    def hurt(self):
        """the hurt clip of the source that leans the way the stock clip does"""
        rest, own = self.lean(self.old_idle), self.lean(self.host.idle)
        found = {}
        for k in self.t.hurt:
            n = self.src.length(k)
            leans = [self.lean(self.pose(k, n * f / 10)) for f in range(1, 6)]
            found[k] = [(x - own[0], z - own[1]) for x, z in leans]
        for s in HURT:
            n = frames(self.stock[s])
            old = self.old(s)
            goal = [self.lean(old[round(n * f / 10)]) for f in range(1, 6)]
            goal = [(x - rest[0], z - rest[1]) for x, z in goal]
            k = min(found, key=lambda k: sum(math.dist(a, b) for a, b in zip(goal, found[k])))
            self.log.append('%X: hurt clip %d' % (s, k))
            self.move(s, Move([(k, 0, self.src.length(k), n, 1)], s, None, IDLE, way=FIT))

    def move(self, slot, m):
        series = self.pieces(m.parts) if isinstance(m.parts[0], tuple) else [dict(p) for p in m.parts]
        shift(series)
        if slot in getattr(self.t, 'low', ()):
            lower(series, self.host.idle[1][1][1], self.t.low[slot])
        n = len(series) - 1
        self.dress(series, m.like if m.like in self.stock else IDLE)
        if m.begin is not None:
            goal = self.at(m.begin)
            enter(self.host, series, [goal], min(8, n))
        if m.loop:
            series = self.lead_out(series, series[0], 6)
        elif m.end is not None and far(series[-1], self.at(m.end)) > 0.1:
            series = self.lead_out(series, self.at(m.end), min(20, max(n // 2, 1)))
        if m.way == LEVEL:
            self.level(series)
        elif m.way:
            self.travel(series, self.stock[m.like if m.like is not None else slot], m.way)
        if getattr(self.b.spec, 'fastest', None) and m.way in (None, SCALE, FIT):      # the other ways are those of a stock clip
            spread(series, self.b.spec.fastest)
        if m.after is not None:                                             # goes on at the place where the other ends
            x, _, z = self.new[m.after][-1][1][1]
            for p in series:
                p[1] = p[1][0], add(p[1][1], (x, 0, z))
        if m.ground:
            self.host.floor(series)
        self.new[slot] = series

    def level(self, series):
        n, base, sway = len(series) - 1, self.new[FALL][0][1][1][1], 15
        first, last = series[0][1][1][1], series[-1][1][1][1]
        for f, p in enumerate(series):
            x, y, z = p[1][1]
            p[1] = p[1][0], (x, base + sway * math.tanh((y - first - (last - first) * f / n) / sway), z)

    def travel(self, series, clip, way):
        n, end = len(series) - 1, frames(clip)
        old = [self.host.rig.sample(clip, f * end / n)[1][1] for f in range(n + 1)]
        x1, _, z1 = series[-1][1][1]
        if way == ENDS:
            for p in series:
                p[1] = p[1][0], add(p[1][1], (old[-1][0] - x1, 0, old[-1][2] - z1))
            return
        for f, (p, o) in enumerate(zip(series, old)):
            x, y, z = p[1][1]
            if way in (TRACK, WHOLE):
                p[1] = p[1][0], (o[0], o[1] if way == WHOLE else y, o[2])
            elif way == SCALE:
                p[1] = p[1][0], (x, y, z * old[-1][2] / z1)
            else:
                p[1] = p[1][0], (x + (old[-1][0] - x1) * f / n, y, z + (old[-1][2] - z1) * f / n)

    def press(self):
        """the clash: his own pose with the small movements of the stock clip, so that the weapons stay together"""
        old, pose, series = self.old(PRESS), self.pose(*self.t.press), []
        middle = old[len(old) // 2]
        for p in old:
            q = {j: (unit(qmul(v[0], qmul(qinv(middle[j][0]), p[j][0]))) if 1 <= j <= 22 else v[0], v[1])
                 for j, v in pose.items()}
            q[1] = q[1][0], (p[1][1][0], pose[1][1][1] + p[1][1][1] - middle[1][1][1], p[1][1][2])
            self.helpers(q)
            self.one_piece(q)
            series.append(q)
        self.dress(series, PRESS)
        self.host.floor(series)
        self.new[PRESS] = series

    def air(self):
        """jump, turn, fall, landing"""
        for s, k in zip(JUMP, getattr(self.t, 'air', AIR)):
            low = s in (0x19, 0x1A)
            self.move(s, Move([(k, 0, self.src.length(k), frames(self.stock[s]), 0)], s, (s - 1, -1) if s in (0x17, FALL) else None,
                              IDLE if low else None, low, s == FALL))

    def recover(self):
        """the flip out of a throw into the air"""
        a, b = frames(self.stock[FLIP]), frames(self.stock[RECOVER])
        height = [p[1][1][1] for p in self.old(FLIP)] + [p[1][1][1] for p in self.old(RECOVER)][1:]
        if self.t.flip:
            clips = self.t.flip if isinstance(self.t.flip, tuple) else (self.t.flip,)
            whole, done, parts = sum(self.src.length(k) for k in clips), 0, []
            for k in clips:                                                 # each its share of the frames
                part = round((done + self.src.length(k)) * (a + b) / whole) - round(done * (a + b) / whole)
                parts.append((k, 0, self.src.length(k), part, 0))
                done += self.src.length(k)
            series = self.pieces(parts)
            for f, p in enumerate(series):
                p[1] = p[1][0], (0, height[f], 0)
            self.dress(series, FLIP)
            series = self.lead_out(series, {**self.new[FALL][0], 1: (self.new[FALL][0][1][0], series[-1][1][1])}, 10)
            self.new[FLIP], self.new[RECOVER] = [dict(p) for p in series[:a + 1]], series[a:]
        else:
            old = self.old(RECOVER)
            self.new[RECOVER] = self.lead_out(old, {**self.new[FALL][0], 1: (self.new[FALL][0][1][0], old[-1][1][1])}, b)

    def run_swing(self):
        """the swing in the fast run: running legs, the upper body of a swing"""
        parts, first, last = self.t.run_swing
        run = self.new[FAST]
        n = len(run) - 1
        n *= math.ceil((last + 8) / n)                                      # whole steps: he runs on
        legs = [run[f % (len(run) - 1)] for f in range(n + 1)]
        swing = self.pieces(parts)
        swing += [swing[-1]] * (n + 1 - len(swing))
        upper = []
        for p, q in zip(legs, swing):
            p = dict(p)
            p.update({j: q[j] for j in (*CHEST, *ARMS, *OWN) if j in q})
            self.helpers(p)
            self.one_piece(p)
            upper.append(p)
        mix = [smooth(f / 5) * smooth((n - f) / 8) for f in range(n + 1)]
        self.new[RUN_SWING] = blend(self.host, [dict(p) for p in legs], upper, mix)
        self.act(RUN_SWING, Act(hits=[(Both if self.host.two else Swing)(first, last)]))

    # ---- on horseback

    def saddle(self, base, p):
        """upper body of p on the hips and legs of base; the chest keeps its direction in the world"""
        out, top, rig = dict(base), CHEST[0], self.host.rig
        out.update({j: p[j] for j in (*CHEST, *ARMS, *OWN) if j in p})
        out[top] = unit(qmul(qinv(rig.world(base)[rig.parent[top]][0]), rig.world(p)[top][0])), base[top][1]
        self.helpers_above(out)
        self.one_piece(out)
        return out

    def lean_over(self, series, keys):
        """The rider bends down to the enemies on the ground: chest, arms and weapon turn around his waist.
        keys: [(frame, degrees)], to his left with plus; between two of them in a soft line"""
        top, rig = CHEST[0], self.host.rig
        for f, p in enumerate(series):
            (a, u), (b, v) = next(((x, y) for x, y in zip(keys, keys[1:]) if x[0] <= f <= y[0]), (keys[-1] if f > keys[-1][0] else keys[0],) * 2)
            half = math.radians(-u - (v - u) * smooth((f - a) / max(b - a, 1))) / 2
            if half:
                q, above = (0.0, 0.0, math.sin(half), math.cos(half)), rig.world(p)
                p[top] = unit(qmul(qinv(above[rig.parent[top]][0]), qmul(q, above[top][0]))), p[top][1]
                self.helpers_above(p)
                self.one_piece(p)

    def helpers_above(self, p):
        rig = self.host.rig
        for j in self.host.rules:
            if j >= 27:
                p[j] = unit(qmul(rig.rest[j][0], qexp(self.host.helper(j, p)))), rig.rest[j][1]

    def horse(self):
        sit = self.old(SADDLE)
        for s, parts in self.t.horse.items():
            series = [self.saddle(sit[f % (len(sit) - 1)] if s == SADDLE else sit[0], p) for f, p in enumerate(self.pieces(parts))]
            if s in getattr(self.t, 'lean', ()):
                self.lean_over(series, self.t.lean[s])
            self.dress(series, s if s in self.stock else SADDLE)
            if s == SADDLE:
                series = self.lead_out(series, series[0], 6)
            else:
                series = self.lead_out(series, self.new[SADDLE][0], 14)
                if s in self.t.after:                                       # begins in the cut of another attack
                    other, f = self.t.after[s]
                    enter(self.host, series, [self.new[other][f]], 8)
                if s in (0x181, 0x184, 0x198):                              # these also begin without another attack
                    enter(self.host, series, [self.new[SADDLE][0]], LEAD_IN)
            self.new[s] = series
        right = [j for j in ARMS if j == PIECE_R or j == PIECE_L and not self.host.two or self.under(j, 23)]
        idle = self.new[SADDLE][0]
        for s in RIDE:
            series = self.old(s)
            for p in series:
                p.update({j: idle[j] for j in right})
                self.one_piece(p)
                if self.floating:
                    self.float_by(p, idle)
            self.new[s] = series

    def under(self, j, top):
        while j > 0:
            if j == top:
                return True
            j = self.host.rig.parent.get(j, -1)
        return False

    # ---- records

    def act(self, slot, a):
        b = self.b
        if not ATTACKS <= slot < ATTACKS + 192:
            raise ValueError('action %X has no attack record' % slot)
        base = slot if a.base is None else a.base
        # with the records of another officer (Builder.role_att), `own` are those that stay the host's: a partner clip runs beside them
        own = slot in getattr(self.t, 'stock_records', ())
        stock_act, stock_att = (b.stock_act, b.stock_att) if own else (b.role_act, b.role_att)
        act = bytearray(stock_act[base * 64:base * 64 + 64])
        clip = slot if a.clip is None else a.clip
        struct.pack_into('<I', act, 8, clip)
        if a.next is not None:
            struct.pack_into('<H', act, 12, a.next)
        if a.blend is not None:
            act[14] = a.blend
        r = bytearray(stock_att[rec(base):rec(base) + 64])
        if a.base is not None and not any(act[:8]) and struct.unpack_from('<I', stock_act, base * 64 + 8)[0] == NONE:
            raise ValueError('action %X: the stock action %X is empty' % (slot, base))
        if a.parent is not None:
            struct.pack_into('<H', r, 8, a.parent)
        made = self.new.get(clip) or self.b.made.get(clip)
        length = len(made) - 1 if made else frames(self.stock[clip])
        cues = [c for c in dw6tables.cues(bytes(act)) if c[0] != 0xFF]
        if a.hits is not None:
            self.channels(r, a)
            cues = []
            for h in a.hits:
                first = h.first
                if isinstance(h, Shot):
                    cues += shot_cues(h, slot not in MUSOU)
                    continue
                cues.append((b.spec.swing_cue, max(first - 1, 1)))
                if isinstance(h, Wave):
                    cues.append((b.spec.wave_cue, max(first, 1)))
        cues = [(c, min(f, max(length - 1, 1))) for c, f in cues]
        for at, value in ((10, a.start), (10, a.follow), (11, a.cut)):
            if value is not None:
                r[at] = value if value >= 0 else 0xFF
        if a.follow is not None:                                            # a button may go on from here
            act[0] |= 1
            r[1] |= 1
            r[3] |= 1
        if a.reach:
            r[3] |= 8
        if a.gate is not None:
            r[0] = a.gate
        if a.square is not None:
            act[0] = act[0] & 0xF0 | a.square
            if a.square & 1:
                r[3] |= 1
        if a.hits and r[0x2F] != 0xFF:
            r[0x30] = max(1, a.hits[0].first - 2)
        if slot in MUSOU and any(isinstance(h, WAVES) for h in a.hits or ()):
            r[4] |= 4                                                       # the stick turns him to the end of the step, not only up to
                                                                            # the last frame of a hit (0x50ECF0): a wave has one frame
        for at in (10, 11):
            if r[at] != 0xFF and r[at] > length:
                raise ValueError('action %X: frame %d behind the end %d' % (slot, r[at], length))
        for at in (0x0C, 0x1A):
            if r[at] != 0xFF and r[at + 2] > length:
                raise ValueError('action %X: hit in frame %d behind the end %d' % (slot, r[at + 2], length))
        b.act[slot * 64:slot * 64 + 64] = dw6tables.pack_cues(bytes(act), sorted(set(cues), key=lambda x: x[1])[:4])
        b.att[rec(slot):rec(slot) + 64] = r

    def channels(self, r, a):
        """hit windows; power and reaction are those of the stock record"""
        old = bytes(r[0x0C:0x1A]) if r[0x0C] != 0xFF else bytes(r[0x1A:0x28]) if r[0x1A] != 0xFF else None
        hits = a.hits
        if len(hits) > (1 if any(isinstance(h, Both) for h in hits) else 2):
            raise ValueError('an attack record has two channels')
        if hits and isinstance(hits[0], Both):
            hits = [Swing(*hits[0], piece) for piece in (1, 0)]
        if hits and old is None:                                            # the host does not hit here
            like = rec(self.t.reaction)
            old = bytes(self.b.role_att[like + 0x0C:like + 0x1A])
            r[0x31] = r[0x31] if r[0x31] != 0xFF else self.b.role_att[like + 0x31]
        empty = b'\xff\xff\xff\x00' + (old or bytes(r[0x0C:0x1A]))[4:]
        powers = a.power if isinstance(a.power, (list, tuple)) else [a.power] * 2
        waves = any(isinstance(h, WAVES) for h in hits)
        r[2] = r[2] | 0x80 if waves else r[2] & 0x7F
        r[3] = r[3] & 0xEF | (0x10 if a.hits and isinstance(a.hits[0], Both) else 0) | (4 if waves else 0)
        for at, row_at, k in ((0x0C, 0x28, 0), (0x1A, 0x2B, 1)):
            hit = hits[k] if k < len(hits) else None
            r[at:at + 14] = old if hit else empty
            r[row_at:row_at + 3] = b'\xff\x00\x00'
            if isinstance(hit, Swing):
                r[at], r[at + 1], r[at + 2] = hit.piece, hit.first, hit.last
            elif hit:
                r[at], r[at + 1], r[at + 2] = hit.type, hit.first, hit.first
                r[row_at] = hit.row
                if isinstance(hit, Shot):
                    shot(r, at, row_at, hit)
            if hit and powers[k] is not None:
                r[at + 3] = powers[k]
        r[0x32] = 0xFF if len(hits) < 2 else r[0x31] if r[0x32] == 0xFF else r[0x32]
        struck(r, hits)

    # ---- stock clips that stay

    def lead(self):
        """those that begin or end in the stance, the guard, the saddle or the fall of the host, or go on in a new clip"""
        goals = [(self.old(s)[0], self.new[s][0]) for s in (IDLE, GUARD, SADDLE, FALL) if s not in self.kept]
        height = lambda p: p[1][1][1]
        follows = {}
        for a in range(512):
            follows.setdefault(self.b.clip_of(a), struct.unpack_from('<H', self.b.act, a * 64 + 12)[0])
        joints, near = tuple(self.host.joints), getattr(self.t, 'near', 4)
        again = self.other and not self.own or self.floating                # another weapon: every clip is written again
        for s in sorted(self.stock):
            if s in self.new and s not in RIDE or s in self.b.made or s in PARTNER and not again or s not in follows:
                continue
            if tuple(j for j, _ in self.stock[s].groups[0]) != joints:
                continue
            if s in PARTNER:                                                # only the weapon is another one
                self.new[s] = self.old(s)
                continue
            old, series = self.old(s), self.new.get(s) or self.old(s)
            n, then = len(series) - 1, self.b.clip_of(follows[s])
            start, up = next(((new, height(new) - height(was)) for was, new in goals if far(old[0], was) < near), (None, 0))
            end, down = next(((new, height(new) - height(was)) for was, new in goals if far(old[-1], was) < near), (None, 0))
            if follows[s] and then != s and then in self.new and then not in self.kept and far(old[-1], self.old(then)[0]) < 70:
                end, was = self.new[then][0], self.old(then)[0]
                down = height(end) - height(was)
            if s in RIDE and follows[s] and then == s:                      # a loop
                continue
            if s in getattr(self.t, 'out_of', ()):                          # a stock clip that goes on from a new one
                start = self.at(self.t.out_of[s])
                up = height(start) - height(old[0])
            if s in getattr(self.t, 'to_stance', ()):
                end, down = self.new[IDLE][0], height(self.new[IDLE][0]) - height(old[-1])
            if s in getattr(self.t, 'to_saddle', ()):                       # another weapon is too far away to be found above
                end, down = self.new[SADDLE][0], height(self.new[SADDLE][0]) - height(self.old(SADDLE)[0])
            heights = [height(p) for p in series]
            if start:
                enter(self.host, series, [{**start, 1: (start[1][0], (0, start[1][1][1], 0))}], min(10, n))
            if end:
                series = self.lead_out(series, end, min(16, n))
            if start or end:
                self.led.append(s)
                # The hips stay as high as in the stock clip, but for what the new pose differs from the old one: the rider
                # poses are measured from the saddle, and who gets on a horse is 200 units above the ground at the end.
                for f, p in enumerate(series):
                    more = up * (1 - smooth(min(f / max(min(10, n), 1), 1))) + down * smooth(max(1 - (n - f) / max(min(16, n), 1), 0))
                    p[1] = p[1][0], (p[1][1][0], heights[f] + more, p[1][1][2])
                if getattr(self.t, 'soles', False) and min(self.host.lows(series)) > -12:      # neither lies nor rides
                    self.host.floor(series)
            if start or end or again:
                self.new[s] = series

    def sweep(self):
        """Another kind of weapon than the host's: stock records that stay name one weapon in the right hand, and all get
        its swing and its kind of hit.  regrip = {'cues': {old: new}, 'kinds': {old: new}}.  With 'each' the hands stay"""
        cues, kinds = self.other['cues'], self.other['kinds']
        for s in range(512):
            a = bytes(self.b.act[s * 64:s * 64 + 64])
            old = dw6tables.cues(a)
            if any(c in cues for c, _ in old):
                self.b.act[s * 64:s * 64 + 64] = dw6tables.pack_cues(a, [(cues.get(c, c), f) for c, f in old if c != 0xFF])
        for s in range(ATTACKS, ATTACKS + 192):
            r = bytearray(self.b.att[rec(s):rec(s) + 64])
            for at in (0x0C, 0x1A) if not self.other.get('each') else ():
                if r[at] in (0, 2, 4, 6):                                   # the left hand
                    r[at] += 1
            if not self.other.get('each') and r[0x0C] == r[0x1A] < 8 and r[3] & 0x10:      # both weapons at once: one is enough
                r[0x0D], r[0x0E] = min(r[0x0D], r[0x1B]), max(r[0x0E], r[0x1C])
                r[0x1A:0x1E], r[0x32], r[3] = b'\xff\xff\xff\x00', 0xFF, r[3] & 0xEF
            for at in (0x31, 0x32):
                r[at] = kinds.get(r[at], r[at])
            self.b.att[rec(s):rec(s) + 64] = r

    # ---- all

    def around(self):
        """everything that is no attack"""
        self.stance()
        self.air()
        self.recover()
        self.hurt()
        for s in (s for s in BLOCKS if s in self.stock):                    # Meng Huo has only four
            self.move(s, Move([(self.t.block, 0, self.src.length(self.t.block), frames(self.stock[s]), 1)], s, GUARD, GUARD,
                              way=FIT))
        self.press()

    def finish(self):
        self.keep() if self.own else self.around()
        n = frames(self.stock[WINDUP])                                      # before the strong chain and the held attack
        self.new[WINDUP] = blend(self.host, [self.host.idle] * (n + 1), [self.b.windup] * (n + 1),
                                 [smooth(f / n) for f in range(n + 1)])
        self.dress(self.new[WINDUP], WINDUP)
        self.host.floor(self.new[WINDUP])
        self.new[0x1A3] = [dict(self.new[IDLE][f]) for f in range(31)]       # a computer officer waits before it
        self.new[0x1A3] = self.lead_out(self.new[0x1A3], self.host.idle, 8)
        for s, m in self.t.moves.items():
            self.move(s, m)
        self.horse()
        self.run_swing()
        for s, a in self.t.acts.items():
            self.act(s, a)
        for s in self.t.cleared:
            if not ATTACKS <= s < ATTACKS + 192:
                raise ValueError('action %X has no attack record' % s)
            self.b.att[rec(s):rec(s) + 8] = bytes(8)
            struct.pack_into('<H', self.b.att, rec(s) + 8, NONE)
            self.b.att[rec(s) + 0x28:rec(s) + 0x2E] = b'\xff\x00\x00' * 2
            self.b.act[s * 64:s * 64 + 8] = bytes(8)
            struct.pack_into('<I', self.b.act, s * 64 + 8, NONE)
        self.lead()
        if self.other:
            self.sweep()
        for s, series in self.new.items():
            if s in self.kept:
                continue
            self.b.slots[s] = self.b.written(series, self.t.coarse)
        named = {self.b.clip_of(a) for a in range(512)}
        for s in range(512):                                                # clips that nobody plays any more
            if self.b.slots[s] and s not in named and (s in self.b.moved.values() or s in self.t.cleared):
                self.b.slots[s] = b''
