"""Moves of Warriors Orochi Z, Warriors Orochi 3 Ultimate and Dynasty Warriors 8 on a Dynasty Warriors 6 skeleton: one pose at a time.

Library of tools/newchars; the maths comes from tools/wo3u/orochi_chain.py.  A pose is {joint: (rotation, place)}, local.
Joint maps: docs/re/import_orochi.md, 7.2 and 7.3.  Reads the player's own files only.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', d) for d in ('wo3u', 'woz', 'dw8', 'moveset', 'anim')]
import dw8_body  # noqa: E402
import dw8_moves  # noqa: E402
import g1a  # noqa: E402
import orochi_body  # noqa: E402
import wo3u  # noqa: E402
import woz  # noqa: E402
from orochi_chain import (Rig, add, dot, frames, lerp, qexp, qinv, qlog, qmul, qrot, reach, slerp, smooth,  # noqa: E402
                          solve, unit)

LAST_BODY = 72                          # joints behind it are cape, hair and coat
RIGHT, LEFT, PIECE_R, PIECE_L = 39, 40, 41, 42
GROW = 900                              # beside the joints: ((0, 0, 0, 1), (length of the staff in front, behind, 0))
BEAD = 900                              # BEAD + n: joint n (1 and higher) of a weapon with joints of its own, local
OWN = range(GROW, GROW + 32)            # all joints of the weapon itself
SHEATHED = GROW + 31                    # ((0, 0, 0, 1), (w, 0, 0)): the sword in the right hand is in the scabbard in the left one (w = 1)
SLIDE = 6                               # source frames in which it goes in or comes out
# Two sticks on a chain: the chain as the stick in the hand has it, and the other stick as the chain has it.  So a blend turns
# them and never makes the chain longer.  STICK, LINK, OTHER: joints of the source
CHAIN, FREE = BEAD + 1, BEAD + 2
STICK, LINK, OTHER = 2, 3, 6
LEGS = ((5, 11, 15, 17), (6, 12, 16, 18))                      # hip, knee, ankle, toe of DW6
# joints that only help the skin: found from their neighbours, as stock clips do it
HELPERS = {3: (5,), 4: (6,), 7: (11, 5), 8: (12, 6), 9: (5, 11), 10: (6, 12), 13: (11,), 14: (12,), 27: (25, 31),
           28: (26, 32), 29: (25, 31), 30: (26, 32), 33: (39,), 34: (40,), 35: (39,), 36: (40,), 37: (31, 39),
           38: (32, 40)}


class Game:
    """What differs between the source games"""

    def __init__(self, body, fingers, feet, hands, pieces):
        self.body, self.fingers, self.feet, self.hands, self.pieces = body, fingers, feet, hands, pieces


WOZ = Game({1: 1, 2: 3, 5: 5, 6: 7, 11: 8, 12: 9, 15: 11, 16: 13, 17: 47, 18: 49, 19: 15, 20: 17, 21: 19, 22: 21,
            23: 23, 24: 25, 25: 27, 26: 29, 31: 30, 32: 31, 39: 33, 40: 35},
           {43: 57, 44: 58, 46: 51, 47: 52, 49: 60, 50: 61, 52: 54, 53: 55, 55: 72, 56: 73, 58: 63, 59: 64, 61: 75,
            62: 76, 64: 66, 65: 67, 67: 78, 68: 79, 70: 69, 71: 70},
           ((11, 47), (13, 49)), (33, 35), (37, 39))
WO3U = Game({1: 1, 2: 2, 5: 4, 6: 3, 11: 6, 12: 5, 15: 8, 16: 7, 17: 10, 18: 9, 19: 11, 20: 12, 21: 13, 22: 14, 23: 16,
             24: 15, 25: 18, 26: 17, 31: 20, 32: 19, 39: 22, 40: 21},
            {}, ((8, 10), (7, 9)), (22, 21), (56, None))
# The same with the fingers of the source, and two weapons that float beside the body (joints 55 left, 56 right)
WO3U_FLOATING = Game(WO3U.body, {j: s for s, j in orochi_body.TWIN.items() if 43 <= j <= LAST_BODY}, WO3U.feet, WO3U.hands, (56, 55))
# Its joints 21 and 22 are the weapons; 41 and 42 of the body map are not moved by themselves there
DW8 = Game({k: v for k, v in dw8_body.BODY.items() if k not in (PIECE_R, PIECE_L)}, dw8_body.FINGERS,
           ((8, 26), (7, 25)), (20, 19), (22, 21))
STANDARD_HIPS = 116.8                   # height of the hips for which the clips of the first part are made
SECOND = 200                            # clip numbers of the second part of a set of moves (Musou), above those of the first


def seen(base, at):
    """a joint in the space of another one, both in the world"""
    back = qinv(base[0])
    return unit(qmul(back, at[0])), qrot(back, add(at[1], base[1], -1))


def placed(base, local):
    return qmul(base[0], local[0]), add(base[1], qrot(base[0], local[1]))


def angle(a, b):
    return 2 * math.degrees(math.acos(min(1.0, abs(dot(a, b)))))


class Source:
    """skeleton and clips of one character"""

    grow = {}               # {clip: [(frame, length of the staff in front, behind), ...]}; between two frames in even steps
    staff = None            # its length elsewhere, for each end

    beads = None            # Rig of a weapon with joints of its own, {number of its clip: clip}, {clip: number of its clip}

    turned = ()             # clips that go the other way (towards -z) in the source: turned around here
    turns = {}              # two weapons: {piece: rotation} where the model of the set lies another way than that of the source
    fixed = {}              # two weapons: {piece: rotation, place} of one that never leaves its hand
    drawn = None            # {clip: [first and last source frame in which the sword is out of its scabbard]}: SHEATHED
    goes_on = False         # a clip that follows another one by itself may begin at the place where that one ended

    def __init__(self, game, body, clips):
        self.game, self.rig, self.raw, self.parsed = game, Rig(body), clips, {}

    @classmethod
    def woz(cls, folder, moves, body):
        return cls(WOZ, woz.read_entry(folder, body), woz.act(woz.read_entry(folder, moves))[2])

    @classmethod
    def wo3u(cls, folder, moves, body, second=None, floating=False):
        """moves, second: both parts of a set of moves; the clips of the second one are numbered from SECOND on"""
        banks = [wo3u.clips(wo3u.sections(wo3u.read_entry(folder, '000', n))[3]) for n in (moves, second) if n]
        raw = {SECOND * part + k: d for part, bank in enumerate(banks) for k, d in bank.items()}
        return cls(WO3U_FLOATING if floating else WO3U, wo3u.read_entry(folder, '000', body), raw)

    @staticmethod
    def dw8(game, weapon, costume, speed=1.0, own=None):
        """game: dw8.Game; speed: how much faster than the source; own: {clip: other speed}"""
        return Dw8Source(game, weapon, costume, speed, own or {})

    def clip(self, k):
        if k not in self.parsed:
            self.parsed[k] = g1a.parse(self.raw[k], strict=False)
        return self.parsed[k]

    def length(self, k):
        return frames(self.clip(k))

    def pose(self, k, f):
        p = self.rig.sample(self.clip(k), min(max(f, 0), self.length(k)))
        if k in self.turned:
            q, (x, y, z) = p[1]
            p[1] = qmul((0.0, 1.0, 0.0, 0.0), q), (-x, y, -z)
        if self.staff:
            p[GROW] = (0, 0, 0, 1), self.size(k, f)
        if self.beads:
            p.update(self.string(k, f))
        return p

    def string(self, k, f):
        """the joints of the weapon itself in frame f of the clip k"""
        rig, clips, numbers = self.beads
        clip = clips[numbers.get(k, 0)]
        q = rig.sample(clip, min(max(f, 0), frames(clip)))
        return {BEAD + j: q[j] for j in sorted(q) if j}

    def size(self, k, f):
        last = None
        for t, *ends in self.grow.get(k, [(0, self.staff, self.staff)]):
            if f <= t:
                w = (f - last[0]) / (t - last[0]) if last else 1
                return (*(a + (b - a) * w for a, b in zip(last[1] if last else ends, ends)), 0.0)
            last = t, ends
        return (*last[1], 0.0)

    def series(self, parts):
        """[(clip, first, last frame or None)] -> poses; every part goes on where the one before it stopped"""
        out, base = [], (0.0, 0.0)
        for k, start, end in parts:
            if out:
                x, _, z = out.pop()[1][1]
                base = x, z
            x0, _, z0 = self.pose(k, start)[1][1] if start or self.goes_on else (0.0, 0.0, 0.0)
            for f in range(start, (self.length(k) if end is None else end) + 1):
                p = self.pose(k, f)
                x, y, z = p[1][1]
                p[1] = p[1][0], (x - x0 + base[0], y, z - z0 + base[1])
                out.append(p)
        return out


class Dw8Source(Source):
    """Both parts of a set of moves; the second one from SECOND on.  All frame numbers are those of the faster clip."""
    goes_on = True

    def __init__(self, game, weapon, costume, speed, own):
        banks = [dw8_moves.clips(dw8_moves.parts(game, dw8_moves.entry(w))[dw8_moves.CLIPS])
                 for w in (weapon, weapon + dw8_moves.WEAPONS)]
        raw = {**banks[0], **{SECOND + k: d for k, d in banks[1].items()}}
        super().__init__(DW8, game.costume(costume)[0], raw)
        self.speed, self.own = speed, own
        # The first part is for a body of standard size, the second for her own.  Without this she floats 17 units over the ground
        self.size = self.rig.rest_world[1][1][1] / STANDARD_HIPS

    def clip(self, k):
        if k not in self.parsed:
            self.parsed[k] = dw8_moves.Clip(self.raw[k])
        return self.parsed[k]

    def length(self, k):
        return max(1, round(self.clip(k).length / self.own.get(k, self.speed)))

    def pose(self, k, f):
        clip, end = self.clip(k), self.length(k)
        f, out = min(max(f, 0), end) * clip.length / end, {}
        for j, (r, p) in self.rig.rest.items():
            turn, place = clip.value(j, dw8_moves.TURN, f), clip.value(j, dw8_moves.PLACE, f)
            if turn or place:
                if j == 1 and place and k < SECOND:
                    place = tuple(v * self.size for v in place)
                out[j] = dw8_moves.quaternion(turn) if turn else r, place or p
        if self.beads:
            out.update(self.string(k, f))
        if self.drawn is not None:
            out[SHEATHED] = (0.0, 0.0, 0.0, 1.0), (self.sheathed(k, f), 0.0, 0.0)
        return out

    def sheathed(self, k, f):
        """The source shows the sword in its scabbard as one model, and two others only in the frames of `drawn`"""
        out = max((1 - smooth((max(a - f, f - b, 0)) / SLIDE) for a, b in self.drawn.get(k, ())), default=0.0)
        return 1 - out

    def string(self, k, f):
        """Two sticks on a chain.  beads = Rig of the weapon, {clip of the body: clip of the weapon, which runs beside it; None: that of all others}"""
        rig, numbers = self.beads
        end = self.length(k)
        clip, pose = self.clip(numbers.get(k, numbers[None])), {}
        f = min(max(f, 0), end) * clip.length / end
        for j, (r, p) in rig.rest.items():
            turn, place = clip.value(j, dw8_moves.TURN, f), clip.value(j, dw8_moves.PLACE, f)
            pose[j] = dw8_moves.quaternion(turn) if turn else r, place or p
        world = rig.world(pose)
        return {CHAIN: seen(world[STICK], world[LINK]), FREE: seen(world[LINK], world[OTHER])}


class Host:
    """The DW6 officer whose skeleton and stock moves the new character uses"""

    def __init__(self, model, clips, chain, idle=0, two_pieces=False):
        """clips: {animation slot: parsed clip}; chain: slots of his square chain, to learn the helper joints from"""
        self.rig, self.clips, self.two, self.staff = Rig(model), clips, two_pieces, None
        self.beads = None                       # {OWN number: place at rest} of a weapon with joints of its own
        self.chained = False                                    # two sticks on a chain: free_end()
        self.thrown = False                                     # one of the two leaves his hand as an arrow and is back a little later
        self.floating = False                                   # two weapons that no hand holds: they go around the body
        self.unwind = False                                     # moveset.blend: a weapon that has turned many times does not turn back
        self.closed = {}                                        # {finger joint: (rotation, place)} in every pose: close()
        self.scabbard = None                                    # (rotation, place) of the sword when it is in the piece in the left hand
        self.worn = {}                                          # {piece: (hand, rotation, place)}: gauntlets.  They stay on the hand
        self.pattern = clips[chain[0]]                          # joints and track types of a written clip
        self.joints = [j for j, _ in self.pattern.groups[0]]
        self.idle = self.rig.sample(clips[idle], 0)
        self.fist = {j: self.idle[j] for j in range(43, LAST_BODY + 1)}         # his hands around his own weapon
        poses = [self.rig.sample(clips[s], f) for s in chain for f in range(0, frames(clips[s]) + 1, 3)]
        self.rules = {}
        for j, by in HELPERS.items():
            if j not in self.joints:                            # the skeleton of Dong Zhuo has none of the legs
                continue
            rows = [[1.0] + [v for s in by for v in self.bend(p, s)] for p in poses]
            ys = [self.bend(p, j) for p in poses]
            self.rules[j] = by, solve(rows, ys), max(math.sqrt(dot(y, y)) for y in ys)
        self.error = max(sum(math.degrees(math.dist(self.helper(j, p), self.bend(p, j))) for p in poses) / len(poses)
                         for j in self.rules)
        self.stand(self.idle)

    def wear(self, series):
        """the gauntlets sit on the hands, also between two poses that were mixed"""
        for p in series if self.worn else ():
            world = self.rig.world(p)
            for piece, (hand, turned, place) in self.worn.items():
                (r, at), (q, o) = world[hand], world[self.rig.parent[piece]]
                p[piece] = unit(qmul(qinv(q), qmul(r, turned))), qrot(qinv(q), add(add(at, qrot(r, place)), o, -1))
            p.update(self.closed)

    def close(self, fingers, thumb):
        """Both hands are fists from now on.  fingers: how far each of the three joints bends, in degrees; thumb: the same around x, y, z,
        of the right hand"""
        for j in range(43, LAST_BODY + 1):
            finger, i = divmod(j - 43, 3)                       # thumb right, thumb left, first finger right, ...
            x, y, z = map(math.radians, thumb[i] if finger < 2 else (0, 0, fingers[i]))
            bend = (-x, -y, z) if finger % 2 else (x, y, z)
            self.closed[j] = unit(qmul(self.rig.rest[j][0], qexp(bend))), self.rig.rest[j][1]

    def free_end(self, p):
        """Two sticks on a chain, as the game gets them: the stick that flies is the weapon, so that its hit box and its light
        are there, and the one in the hand (1) and the chain (2) are joints of it"""
        world = self.rig.world(p)
        stick = world[PIECE_R]
        chain = placed(stick, p.get(CHAIN, self.beads[CHAIN]))
        free = placed(chain, p.get(FREE, self.beads[FREE]))
        return {**p, **{j: seen(world[self.rig.parent[j]], free) for j in (PIECE_R, PIECE_L)},
                BEAD + 1: seen(free, stick), BEAD + 2: seen(free, chain)}

    def in_scabbard(self, p):
        """SHEATHED: the sword goes with its scabbard, wherever the hands of this body are"""
        w = smooth(p[SHEATHED][1][0] / 0.4 - 1.5) if SHEATHED in p else 0       # in a slow change it stays in the hand, then goes in quickly
        if w <= 0:
            return p
        world = self.rig.world(p)
        (q, o), (r, at), (s, base) = placed(world[PIECE_L], self.scabbard), world[PIECE_R], world[self.rig.parent[PIECE_R]]
        return {**p, PIECE_R: (unit(qmul(qinv(s), slerp(r, q, w))), qrot(qinv(s), add(lerp(at, o, w), base, -1)))}

    def stand(self, pose):
        """in this pose both feet are on the ground"""
        world = self.rig.world(pose)
        self.sole = [(j, min(world[a][1][1] for a in pair)) for pair in ((17, 18), (15, 16)) for j in pair]

    def bend(self, pose, j):
        return qlog(qmul(qinv(self.rig.rest[j][0]), pose[j][0]))

    def helper(self, j, pose):
        by, weights, most = self.rules[j]
        x = [1.0] + [v for s in by for v in self.bend(pose, s)]
        d = tuple(dot(row, x) for row in weights)
        n = math.sqrt(dot(d, d))
        return tuple(c * most / n for c in d) if n > most else d

    def legs(self, pose):
        """the helper joints of the legs after a change of the pose"""
        for j in self.rules:
            if j < 19:
                pose[j] = unit(qmul(self.rig.rest[j][0], qexp(self.helper(j, pose)))), self.rig.rest[j][1]

    def lows(self, series):
        """how far the lower foot is above its place in the stance, frame by frame"""
        return [min(w[j][1][1] - y for j, y in self.sole) for w in map(self.rig.world, series)]

    def floor(self, series):
        """no foot below its place in the stance"""
        for p, low in zip(series, self.lows(series)):
            if low < 0:
                p[1] = p[1][0], add(p[1][1], (0, -low, 0))


def hold(distance):
    """1 = the hand holds the shaft"""
    return 1 - smooth((distance - 14) / 20)


def closed(distance):
    """1 = the fingers lie around the shaft"""
    return 1 - smooth((distance - 10) / 8)


def convert(host, src, pose):
    """source pose -> host pose for the body, the fingers and the weapon pieces (not cape, hair, coat)"""
    rig, game, sw = host.rig, src.game, src.rig.world(pose)
    pairs = {**game.body, **game.fingers}
    turned = {j: qmul(sw[s][0], qmul(qinv(src.rig.rest_world[s][0]), rig.rest_world[j][0])) for j, s in pairs.items()}
    lift = rig.rest_world[1][1][1] - src.rig.rest_world[1][1][1]
    world = {}
    for b, p, r, o in rig.bones:
        if b == 1:
            world[1] = turned[1], add(sw[1][1], (0, lift, 0))
        elif p < 0:
            world[b] = r, o
        else:
            R, P = world[p]
            world[b] = turned.get(b) or qmul(R, r), add(P, qrot(R, o))
    for (hip, knee, ankle, toe), (s_ankle, s_toe) in zip(LEGS, game.feet):
        # the toe keeps its height over the ground, although the feet have another size
        up = sw[s_toe][1][1] - src.rig.rest_world[s_toe][1][1] + rig.rest_world[toe][1][1]
        y = up - qrot(world[ankle][0], rig.rest[toe][1])[1]
        reach(world, hip, knee, ankle, (sw[s_ankle][1][0], y, sw[s_ankle][1][2]))
    held = []
    for hand, s_hand in zip((RIGHT, LEFT), game.hands):
        held.append({k: qrot(qinv(sw[k][0]), add(sw[s_hand][1], sw[k][1], -1)) for k in game.pieces if k})
    if host.two:
        for piece, hand, k, off in zip((PIECE_R, PIECE_L), (RIGHT, LEFT), game.pieces, held):
            r, at = sw[k]
            near = hold(math.sqrt(dot(off[k], off[k])))
            world[piece] = r, lerp(add(at, (0, lift, 0)), add(world[hand][1], qrot(r, off[k]), -1), near)
        for piece, turned in src.turns.items():
            r, at = world[piece]
            world[piece] = qmul(r, turned), at
        for piece, (hand, turned, place) in host.worn.items():
            r, at = world[hand]
            world[piece] = qmul(r, turned), add(at, qrot(r, place))
    else:
        k = game.pieces[0]
        r, at = sw[k]
        right, left = held[0][k], held[1][k]
        g_r, g_l = (hold(math.hypot(o[1], o[2])) for o in (right, left))
        shaft = [closed(math.hypot(o[1], o[2])) for o in (right, left)]
        by_r, by_l = add(world[RIGHT][1], qrot(r, right), -1), add(world[LEFT][1], qrot(r, left), -1)
        at = lerp(lerp(add(at, (0, lift, 0)), by_l, g_l), by_r, g_r)
        if g_l > 0 and g_r > 0:                                 # both hands on the shaft: the left one follows
            goal = add(at, qrot(r, left))
            reach(world, 26, 32, LEFT, lerp(world[LEFT][1], goal, g_l * g_r))
        world[PIECE_R] = world[PIECE_L] = r, at
    out = {}
    for j in list(pairs) + [PIECE_R, PIECE_L]:
        R, P = world[rig.parent[j]]
        out[j] = unit(qmul(qinv(R), world[j][0])), rig.rest[j][1]
        if j in (1, PIECE_R, PIECE_L):
            out[j] = out[j][0], qrot(qinv(R), add(world[j][1], P, -1))
    for j in host.rules:
        out[j] = unit(qmul(rig.rest[j][0], qexp(host.helper(j, out)))), rig.rest[j][1]
    for j in range(43, LAST_BODY + 1):                          # finger tips; all fingers without a map
        if j not in out:
            out[j] = host.idle[j]
    if not host.two:                                            # the source leaves some fingers straight beside the shaft
        for near, hand in zip(shaft, (RIGHT, LEFT)):
            for j in range(43, LAST_BODY + 1) if near else ():
                if (j - 43) // 3 % 2 == (hand == LEFT):
                    out[j] = unit(slerp(out[j][0], host.fist[j][0], near)), out[j][1]
    out.update(host.closed)
    out.update({j: pose[j] for j in OWN if j in pose})
    out.update(src.fixed)
    return out
