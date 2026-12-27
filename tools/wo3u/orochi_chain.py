"""Test moveset: Orochi's square string (Warriors Orochi 3 Ultimate) as a Renbu chain on Lu Bu.

  python -I tools/wo3u/orochi_chain.py <WO3U folder> <16Ryofu.bin> <P16_Ryofu.g1m> <out.bin> [triangle]

Reads the player's own files only; the output is game data, never commit it.  Design C, docs/re/import_orochi.md
(sections 5.3, 7.3 and "Test build").  What changes in the container:
  * the clips and records of 140-148, 14C-152 (square chain, links, endless pair);
  * the long Musou (185-18D, 191) reuses those clips, so its stock clips move to free slots and stay the same.
Everything else is copied byte for byte.
With "triangle", also his triangle attacks: C1 (held), C2-C3 as the strong chain, and C2, C3, C4 as children of N1, N2,
N3.  Only the hook of src/game/test_orochi.cpp reaches those children; without it triangle gives the strong chain.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for d in ('anim', 'moveset', 'wo3u'):
    sys.path.insert(0, os.path.join(HERE, '..', d))
import build_container  # noqa: E402
import dw6tables  # noqa: E402
import g1a  # noqa: E402
import g1m_skel  # noqa: E402
import wo3u  # noqa: E402

qmul, qrot = g1m_skel.qmul, g1m_skel.qrot
MOVES, BODY = 6901, 8042                # Orochi in LINKFILE_000; orochix.py has the tables of Orochi X
MOVES_2, MUSOU_CLIP = 7224, 1000        # his Musou and jump attacks
OTHERS = ()                             # more move files: clip 2000 + n of the first one, 3000 + n of the second ...
IDLE = 0                                # animation slot of Lu Bu's idle
START = 10                              # frame at which N1 begins after another attack (record 140 +0x0A)
# After a link the game does not use START: it begins at frame 0 (= idle) with this blend (tests/move_flow_test.cpp).  The
# links of the test build on Lu Bu end in frame START and jump back; those of his own slot lead to frame 0.
INTO_N1 = 4

# DW6 joint <- WO3U joint (section 7.3), body only; hands, weapon and helper joints are handled below
MAP = {1: 1, 2: 2, 5: 4, 6: 3, 11: 6, 12: 5, 15: 8, 16: 7, 17: 10, 18: 9, 19: 11, 20: 12, 21: 13, 22: 14, 23: 16,
       24: 15, 25: 18, 26: 17, 31: 20, 32: 19, 39: 22, 40: 21}
LEGS = ((5, 11, 15, 17, 8, 10), (6, 12, 16, 18, 7, 9))      # hip, knee, ankle, toe; WO3U ankle, toe
HELPERS = {3: (5,), 4: (6,), 7: (11, 5), 8: (12, 6), 9: (5, 11), 10: (6, 12), 13: (11,), 14: (12,), 27: (25, 31),
           28: (26, 32), 29: (25, 31), 30: (26, 32), 33: (39,), 34: (40,), 35: (39,), 36: (40,), 37: (31, 39),
           38: (32, 40)}
WEAPON_SRC, HAND_R, HAND_L = 56, 22, 21

# slot: (source clips as (clip, first, last frame; None = end), cut, parent, gate, hits, stock slot of the same role)
# a hit is (first, last) for a weapon swing or a single frame for Lu Bu's stock shock wave
CHAIN = {
    0x140: ([(67, 0, None)], 21, None, 0x1F, [(15, 19)], 0x140),
    0x141: ([(68, 0, None)], 27, 0x140, 0x1F, [(10, 14)], 0x141),       # projectile at 22 in the source; its sweep
    0x142: ([(69, 0, None)], 27, 0x141, 0x1F, [(19, 25)], 0x142),
    0x143: ([(70, 0, None)], 27, 0x142, 0x1F, [(18, 24)], 0x143),
    0x144: ([(71, 0, None)], 24, 0x143, 0x1E, [(18, 22)], 0x144),
    0x145: ([(72, 0, None)], 27, 0x144, 0x1E, [(19, 25)], 0x145),
    0x146: ([(70, 0, None)], 27, 0x145, 0x1C, [(18, 24)], 0x146),
    0x147: ([(71, 0, None)], 24, 0x146, 0x1C, [(18, 22)], 0x147),
    0x148: ([(73, 0, None)], 60, 0x147, 0x14, [(31, 37)], 0x148),       # projectile at 36 in the source; its thrust
    0x151: ([(72, 0, None)], 27, 0x147, 0x18, [22], 0x151),
    0x14C: ([(70, 0, 27), (71, 0, None)], 51, 0x151, 0x3F, [21, 47], 0x14C),
    0x14D: ([(72, 0, None)], 27, None, 0x38, [22], 0x14D),
}
# after, gate, frames, frame at which the fade into N1 begins (after N6 the right hand first takes the shaft again)
LINKS = {0x14E: (0x143, 0x11, 24, 0), 0x14F: (0x145, 0x12, 28, 14), 0x150: (0x148, 0x14, 24, 0),
         0x152: (0x14D, 0x1F, 28, 14)}
ORDER = [0x140, 0x141, 0x142, 0x143, 0x144, 0x145, 0x146, 0x147, 0x148, 0x151, 0x14C, 0x14D, 0x14E, 0x14F, 0x150, 0x152]
BEFORE = {0x14D: 0x14C}
HANDS_BACK = {69: 43, 72: 43, 91: 70}    # N3, N6: the weapon changes hands after the cut; C1c: it hangs in the air

# Triangle attacks.  Clip: animation slot: (WO3U clip, hit, cut to the follow-up or None, clip at whose cut it begins,
# stock slot for cape and hair).  Hits: (first, last) = weapon; a list of frames = wave.
C1A, C1B, C1C, C2A, C2B, C2C, C3A, C3B, C3C, C4A, C4B, C4C = \
    0x15C, 0x1E3, 0x1E6, 0x1D4, 0x155, 0x157, 0x1D9, 0x1DB, 0x15B, 0x1DE, 0x1E0, 0x1E2
TRIANGLE = {
    C2A: (92, (37, 41), 50, 0x140, 0x154),              # projectile at 38 in the source; its blow to the ground
    C2B: (93, (32, 38), 39, C2A, 0x155),
    C2C: (94, (39, 45), 51, C2B, 0x157),
    C3A: (95, (30, 36), 42, 0x141, 0x155),              # projectile at 33; its sweep
    C3B: (96, (23, 30), 33, C3A, 0x155),                # projectile at 27; its sweep
    C3C: (97, (26, 42), None, C3B, 0x157),
    C4A: (98, (35, 41), 44, 0x142, 0x155),
    C4B: (99, (16, 23), 26, C4A, 0x157),
    C4C: (100, [30], None, C4B, 0x159),                 # growing circle
    C1A: (89, [60], 67, None, 0x15C),                   # growing circle
    C1B: (90, [27], 34, C1A, 0x159),                    # ball thrown forward
    C1C: (91, [36, 48], None, C1B, 0x159),              # six shots over the front half, 36-56
}
WINDUP = 0x153                          # stock clip before the strong chain and the held attack; both start in its end
C2A_SHORT, C2A_FROM, C1A_FROM, FADE = 0x154, 18, 24, 12
C3B_CHAIN = 0x159                       # C3b, but beginning at the cut of C2c
CHAINED = (C3B, C2C, 12, 0)             # what C3B_CHAIN is made of: attack, attack before it, frames of the change-over, first frame
HOP, HOP_FROM = {}, 0.0                 # attack: share of the way up; above this height of the hips
SETTLE = {}                             # attack: frame from which he goes back to the stance, if it is not the usual one
# wave: hit type (18 = hips) and stock BulletData row.  These rows stay in place and grow for 16-17 frames (flags bit
# 3: radius = frames x size) to 304 / 425 / 512; their pictures are flat round bursts that grow with them.
HELD = (0x15C, 0x1A6, 0x1A7, 0x1A8)     # stock held attack, rank 1-4
WAVES = {C1A: (18, 143), C1B: (18, 145), C1C: (18, 201), C4C: (18, 201)}
# attack slot: (clip, parent, gate, follow-up allowed, stock slot of the same role, square may follow)
STRONG = {
    0x154: (C2A_SHORT, None, 0, True, 0x154, True),
    0x155: (C2B, 0x154, 1, False, 0x155, False), 0x156: (C2B, 0x154, 0xE, True, 0x156, True),
    0x157: (C2C, 0x156, 2, False, 0x157, False), 0x158: (C2C, 0x156, 0xC, True, 0x158, True),
    0x159: (C3B_CHAIN, 0x158, 4, False, 0x157, False), 0x15A: (C3B_CHAIN, 0x158, 8, True, 0x158, True),
    0x15B: (C3C, 0x15A, 8, False, 0x157, False),
    0x15C: (C1A, WINDUP, 1, False, 0x15C, False), 0x1A6: (C1A, WINDUP, 2, True, 0x1A6, True),
    0x1A7: (C1A, WINDUP, 4, True, 0x1A7, True), 0x1A8: (C1A, WINDUP, 8, True, 0x1A8, True),
    0x1E3: (C1B, 0x1A6, 2, False, 0x1A6, True), 0x1E4: (C1B, 0x1A7, 4, True, 0x1A7, True),
    0x1E5: (C1B, 0x1A8, 8, True, 0x1A8, True), 0x1E6: (C1C, 0x1E4, 4, False, 0x1A7, True),
    0x1E7: (C1C, 0x1E5, 8, False, 0x1A8, True),
}
for _first, _parent, (_a, _b, _c) in ((0x1D4, 0x140, (C2A, C2B, C2C)), (0x1D9, 0x141, (C3A, C3B, C3C)),
                                      (0x1DE, 0x142, (C4A, C4B, C4C))):
    STRONG.update({_first: (_a, _parent, 1, False, 0x155, True), _first + 1: (_a, _parent, 0xE, True, 0x156, True),
                   _first + 2: (_b, _first + 1, 2, False, 0x155, True),
                   _first + 3: (_b, _first + 1, 0xC, True, 0x156, True),
                   _first + 4: (_c, _first + 3, 0xC, False, 0x157, True)})
MUSOU = list(range(0x185, 0x18E)) + [0x191]


# ---------------------------------------------------------------- small maths

def qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def unit(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def slerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = tuple(-x for x in b), -d
    if d > 0.9995:
        return unit(tuple(x + (y - x) * t for x, y in zip(a, b)))
    th = math.acos(d)
    s, u, v = math.sin(th), math.sin((1 - t) * th), math.sin(t * th)
    return tuple((x * u + y * v) / s for x, y in zip(a, b))


def qlog(q):
    if q[3] < 0:
        q = tuple(-c for c in q)
    n = math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2)
    k = 2 * math.atan2(n, q[3]) / n if n > 1e-9 else 2.0
    return tuple(c * k for c in q[:3])


def qexp(v):
    a = math.sqrt(sum(c * c for c in v))
    k = math.sin(a / 2) / a if a > 1e-9 else 0.5
    return (v[0] * k, v[1] * k, v[2] * k, math.cos(a / 2))


def add(a, b, k=1.0):
    return tuple(x + k * y for x, y in zip(a, b))


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def fade(a, b, weights):
    """Two equally long lists of poses -> one, from a (weight 0) to b (weight 1).  The turn between the two keeps its
    direction from frame to frame (the shorter way in the middle), so nothing flips when they are half a turn apart."""
    out = [{} for _ in a]
    middle = min(range(len(a)), key=lambda i: abs(weights[i] - 0.5))
    for j in a[0]:
        rel = [unit(qmul(qinv(p[j][0]), q[j][0])) for p, q in zip(a, b)]
        if rel[middle][3] < 0:
            rel[middle] = tuple(-c for c in rel[middle])
        for seq in (range(middle + 1, len(a)), range(middle - 1, -1, -1)):
            last = rel[middle]
            for i in seq:
                if dot(last, rel[i]) < 0:
                    rel[i] = tuple(-c for c in rel[i])
                last = rel[i]
        for i, w in enumerate(weights):
            x, y, z, c = rel[i]
            n = math.sqrt(x * x + y * y + z * z)
            half = math.atan2(n, c) * w
            k = math.sin(half) / n if n > 1e-9 else 0.0
            out[i][j] = (unit(qmul(a[i][j][0], (x * k, y * k, z * k, math.cos(half)))), lerp(a[i][j][1], b[i][j][1], w))
    return out


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def turn(a, b):
    """shortest rotation that takes direction a to direction b"""
    a, b = unit(a), unit(b)
    c = cross(a, b)
    return unit((c[0], c[1], c[2], 1 + dot(a, b)))


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- skeleton poses: {joint: (local rotation, local position)}

class Rig:
    def __init__(self, data):
        sk = g1m_skel.parse(data)[0]
        self.bones = [(b.id, b.parent, b.rot, b.pos) for b in sk.bones]
        self.parent = {b[0]: b[1] for b in self.bones}
        self.rest = {b[0]: (b[2], b[3]) for b in self.bones}
        self.rest_world = self.world({})

    def world(self, pose):
        out = {}
        for j, p, r, o in self.bones:
            r, o = pose.get(j, (r, o))
            if p < 0:
                out[j] = (r, o)
            else:
                R, P = out[p]
                out[j] = (qmul(R, r), add(P, qrot(R, o)))
        return out

    def sample(self, clip, frame):
        out = {}
        for j, p in g1a.sample(clip, frame / 60).items():
            if j in self.rest:
                out[j] = (p.rot or self.rest[j][0], p.pos or self.rest[j][1])
        return out


def frames(clip):
    return round(clip.fduration * 60)


def solve(rows, ys):
    """least squares with a tiny ridge; rows: feature lists, ys: 3-vectors -> 3 weight lists"""
    n = len(rows[0])
    m = [[sum(r[i] * r[j] for r in rows) + (1e-6 if i == j else 0) for j in range(n)] +
         [sum(r[i] * y[c] for r, y in zip(rows, ys)) for c in range(3)] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        m[i] = [x / m[i][i] for x in m[i]]
        for k in range(n):
            if k != i and m[k][i]:
                f = m[k][i]
                m[k] = [x - f * y for x, y in zip(m[k], m[i])]
    return [[m[i][n + c] for i in range(n)] for c in range(3)]


class Target:
    """Lu Bu: skeleton, stock clips, and what is learned from them (helper joints, hand poses)."""

    def __init__(self, model, clips, single=False):
        self.rig = Rig(model)
        self.single = single                                                # Orochi's weapon, not Lu Bu's
        self.clips = clips
        self.joints = [j for j, _ in clips[0x140].groups[0]]
        self.idle = self.rig.sample(clips[IDLE], 0)
        self.coarse = 1                                                     # tolerance of the keys
        self.windup = None                                                  # orochi_moves has its own
        rest = self.rig.rest
        poses = [self.rig.sample(clips[s], f) for s in range(0x140, 0x154) if s in clips
                 for f in range(0, frames(clips[s]) + 1, 3)]
        self.rules = {}
        for j, src in HELPERS.items():
            rows = [[1.0] + [v for s in src for v in self.dev(p, s)] for p in poses]
            ys = [self.dev(p, j) for p in poses]
            self.rules[j] = (src, solve(rows, ys), max(math.sqrt(dot(y, y)) for y in ys))
        self.error = max(sum(math.degrees(math.dist(self.rule(j, p), self.dev(p, j))) for p in poses) / len(poses)
                         for j in HELPERS)
        # finger poses from stock frames: right hand on the shaft / open, left hand on the shaft / open
        self.fingers = {39: (self.idle, self.rig.sample(clips[0x147], 24)),
                        40: (self.rig.sample(clips[0x146], 12), self.idle)}
        self.finger_joints = {h: [j for j in range(43, 73) if self.under(j, h)] for h in (39, 40)}
        self.second = qmul(qinv(self.rig.world(self.idle)[41][0]), self.rig.world(self.idle)[42][0])
        if single:
            self.second = (0.0, 0.0, 0.0, 1.0)                              # no second piece: 42 goes with 41
        assert all(rest[j][0] for j in MAP)

    def under(self, j, top):
        while j > 0 and j != top:
            j = self.rig.parent[j]
        return j == top

    def dev(self, pose, j):
        return qlog(qmul(qinv(self.rig.rest[j][0]), pose[j][0]))

    def rule(self, j, pose):
        src, w, most = self.rules[j]
        x = [1.0] + [v for s in src for v in self.dev(pose, s)]
        d = tuple(dot(row, x) for row in w)
        n = math.sqrt(dot(d, d))
        return tuple(c * most / n for c in d) if n > most else d


def reach(world, a, b, c, goal):
    """Two-bone chain a-b-c: bend at b, then swing at a, so that c lies on goal.  World rotations of a and b change."""
    A, B, C = world[a][1], world[b][1], world[c][1]
    u, v = add(B, A, -1), add(C, B, -1)
    l1, l2 = math.sqrt(dot(u, u)), math.sqrt(dot(v, v))
    gd = min(math.dist(A, goal), (l1 + l2) * 0.9999)
    want = math.acos(max(-1, min(1, (gd * gd - l1 * l1 - l2 * l2) / (2 * l1 * l2))))    # angle between u and v
    now = math.acos(max(-1, min(1, dot(u, v) / (l1 * l2))))
    n = cross(u, v)
    k = math.sqrt(dot(n, n))
    n = tuple(x / k for x in n) if k > 1e-3 else (1.0, 0.0, 0.0)
    h = (want - now) / 2
    bend = (n[0] * math.sin(h), n[1] * math.sin(h), n[2] * math.sin(h), math.cos(h))
    C2 = add(B, qrot(bend, v))
    swing = turn(add(C2, A, -1), add(goal, A, -1))
    ra, rb = qmul(swing, world[a][0]), qmul(swing, qmul(bend, world[b][0]))
    B2 = add(A, qrot(swing, u))
    world[a], world[b] = (ra, A), (rb, B2)
    world[c] = (world[c][0], add(B2, qrot(swing, qrot(bend, v))))


def grip(d):
    """1 = the hand holds the shaft; d = distance from the shaft"""
    return 1 - smooth((d - 15) / 20)


def retarget(tgt, src, pose):
    """WO3U pose (local) -> Lu Bu pose (local) for all joints except the accessories."""
    rig, sw = tgt.rig, src.world(pose)
    turned = {j: qmul(sw[s][0], qmul(qinv(src.rest_world[s][0]), rig.rest_world[j][0])) for j, s in MAP.items()}
    world = {}

    def place(j):
        p = rig.parent[j]
        r, o = rig.rest[j]
        if j == 1:
            world[1] = (turned[1], add(sw[1][1], (0, 0.8, 0)))
        elif p < 0:
            world[j] = (r, o)
        else:
            R, P = world[p]
            world[j] = (turned.get(j) or qmul(R, r), add(P, qrot(R, o)))
    for j, *_ in rig.bones:
        place(j)
    # feet: same place over the ground as in the source, although the feet have another size
    for hip, knee, ankle, toe, s_ankle, s_toe in LEGS:
        up = sw[s_toe][1][1] - src.rest_world[s_toe][1][1] + rig.rest_world[toe][1][1]
        y = up - qrot(world[ankle][0], rig.rest[toe][1])[1]
        reach(world, hip, knee, ankle, (sw[s_ankle][1][0], y, sw[s_ankle][1][2]))
    # weapon: Lu Bu holds his near the middle, Orochi slides up to the blade; limit the slide, but not with his own weapon
    wr, wp = sw[WEAPON_SRC]
    hold = {}
    for h, s in ((39, HAND_R), (40, HAND_L)):
        x, y, z = qrot(qinv(wr), add(sw[s][1], wp, -1))
        hold[h] = (x, y * 1.35, z * 1.35, grip(math.hypot(y, z)))
    (rx, ry, rz, gr), (lx, ly, lz, gl) = hold[39], hold[40]
    cr, cl = (rx, lx) if tgt.single else (min(max(rx, -25), 20), min(max(lx, -35), 55))
    by_right = add(world[39][1], qrot(wr, (cr, ry, rz)), -1)
    by_left = add(world[40][1], qrot(wr, (cl, ly, lz)), -1)
    at = lerp(lerp(add(wp, (0, 0.8, 0)), by_left, gl), by_right, gr)
    if gl > 0 and gr > 0:                                                     # both hands: left hand onto the shaft
        goal = add(at, qrot(wr, (lx if tgt.single else min(max(lx - rx + cr, -60), 60), ly, lz)))
        reach(world, 26, 32, 40, lerp(world[40][1], goal, gl * gr))
    world[41], world[42] = (wr, at), (qmul(wr, tgt.second), at)
    out = {}
    for j in list(MAP) + [41, 42]:
        R, P = world[rig.parent[j]]
        out[j] = (unit(qmul(qinv(R), world[j][0])), rig.rest[j][1])
        if j in (1, 41, 42):
            out[j] = (out[j][0], qrot(qinv(R), add(world[j][1], P, -1)))
    for j in HELPERS:
        out[j] = (unit(qmul(rig.rest[j][0], qexp(tgt.rule(j, out)))), rig.rest[j][1])
    for h, g in ((39, gr), (40, gl)):
        closed, opened = tgt.fingers[h]
        for j in tgt.finger_joints[h]:
            out[j] = (slerp(opened[j][0], closed[j][0], g), rig.rest[j][1])
    return out


# ---------------------------------------------------------------- source sequences

class Clips(dict):
    """clip number -> clip, read when it is asked for; MUSOU_CLIP + n = clip n of the second move file"""
    def __init__(self, folder):
        self.folder, self.raw = folder, {}

    def __missing__(self, k):
        entry = (MOVES, MOVES_2, *OTHERS)[k // MUSOU_CLIP]
        if entry not in self.raw:
            self.raw[entry] = wo3u.clips(wo3u.sections(wo3u.read_entry(self.folder, '000', entry))[3])
        self[k] = g1a.parse(self.raw[entry][k % MUSOU_CLIP], strict=False)
        return self[k]


class Source:
    def __init__(self, folder):
        self.rig = Rig(wo3u.read_entry(folder, '000', BODY))
        self.clips = Clips(folder)

    def pose(self, k, f):
        return self.rig.sample(self.clips[k], min(max(f, 0), frames(self.clips[k])))

    def series(self, parts):
        out, base = [], (0.0, 0.0)
        for k, first, last in parts:
            last = frames(self.clips[k]) if last is None else last
            if out:
                x, y, z = out.pop()[1][1]
                base = (x, z)
            for f in range(first, last + 1):
                p = self.pose(k, f)
                x, y, z = p[1][1]
                p[1] = (p[1][0], (x + base[0], y, z + base[1]))
                out.append(p)
        return out

    def link(self, k, cut, length, begin, start=START):
        """from frame `cut` of clip k into frame `start` of N1: the end of the old move fades into the start of the new"""
        old = [self.pose(k, cut + t) for t in range(length + 1)]
        new = [self.pose(67, start - length + t) for t in range(length + 1)]
        ws = [smooth((t - begin) / (length - begin)) for t in range(length + 1)]
        out, x, z = fade(old, new, ws), 0.0, 0.0
        for t, p in enumerate(out):
            if t:
                a, b = (add(s[t][1][1], s[t - 1][1][1], -1) for s in (old, new))
                x, z = x + a[0] + (b[0] - a[0]) * ws[t], z + a[2] + (b[2] - a[2]) * ws[t]
            p[1] = (p[1][0], (x, p[1][1][1], z))
        return out


# ---------------------------------------------------------------- finishing in Lu Bu's own pose space

def ground(series, like):
    """give the root the ground position of another series"""
    for p, q in zip(series, like):
        p[1] = (p[1][0], (q[1][1][0], p[1][1][1], q[1][1][2]))
    return series


def close(series, goal, at_end, span=8):
    """take the difference to `goal` at one end out over `span` frames"""
    n = len(series)
    first = dict(series[-1 if at_end else 0])                               # a copy: the loop changes this pose too
    for i in range(min(span, n)):
        w = 1 - smooth(i / span)
        k = n - 1 - i if at_end else i
        p = series[k]
        for j in p:
            q = slerp((0, 0, 0, 1), unit(qmul(qinv(first[j][0]), goal[j][0])), w)
            o = add(goal[j][1], first[j][1], -1)
            if j == 1:
                o = (0, o[1], 0)
            p[j] = (unit(qmul(p[j][0], q)), add(p[j][1], o, w))


def floor(tgt, series):
    """no foot below its height in a standing pose"""
    for p in series:
        w = tgt.rig.world(p)
        low = min(min(w[j][1][1] for j in (17, 18)) - 2.0, min(w[j][1][1] for j in (15, 16)) - 7.6)
        if low < 0:
            p[1] = (p[1][0], add(p[1][1], (0, -low, 0)))


def accessories(tgt, series, slot, cut, stock_cut):
    """cape, hair and feather joints: the stock clip of the same role, stretched so that the cuts agree"""
    clip = tgt.clips[slot]
    end, last = frames(clip), len(series) - 1
    names = [j for j in tgt.joints if j > 72]
    for f, p in enumerate(series):
        t = f * stock_cut / cut if f <= cut else stock_cut + (f - cut) * (end - stock_cut) / max(last - cut, 1)
        s = tgt.rig.sample(clip, t)
        for j in names:
            p[j] = s[j]


def settle(tgt, series, start):
    """back into Lu Bu's idle at the end, if the player stops"""
    n = len(series) - 1
    ws = [smooth((f - start) / (n - start)) for f in range(n + 1)]
    return ground(fade(series, [tgt.idle] * (n + 1), ws), series)


def cross_pieces(tgt, series):
    """keep the two crossed pieces of the weapon together: each hangs on another hand, so a fade pulls them apart"""
    for p in series:
        w = tgt.rig.world(p)
        r, at = w[41]
        hand, o = w[tgt.rig.parent[42]]
        p[42] = (unit(qmul(qinv(hand), qmul(r, tgt.second))), qrot(qinv(hand), add(at, o, -1)))


def to_clip(tgt, series):
    n = len(series)
    has_pos = {j for j, t in tgt.clips[0x140].groups[0] if tgt.clips[0x140].tracks[t].type == 4}
    tracks = [{'bone': j, 'rot': [p[j][0] for p in series], 'pos': [p[j][1] for p in series] if j in has_pos else None}
              for j in tgt.joints]
    g = g1a.from_samples((n - 1) / 60, 60, tracks, [tgt.joints, g1a.STOCK_GROUP1], tol_rot=0.003 * tgt.coarse,
                         tol_pos=0.15 * tgt.coarse)
    return g1a.write(g)


def first(hits):
    return hits[0]


def triangle_clips(tgt, src, made):
    """-> {animation slot: (series, hits, cut)}; `made` holds the series of the square chain"""
    out = {}
    windup = tgt.windup or tgt.rig.sample(tgt.clips[0x154], 0)              # = the end of the stock windup

    def finish(series, hits, cut, before, stretch):
        stock = tgt.stock[(stretch - 0x140) * 64 + 13]
        accessories(tgt, series, stretch, first(hits) if isinstance(first(hits), int) else first(hits)[0], stock)
        return series

    def from_windup(series, at, hits, cut):
        """leave the first `at` frames out and fade from the windup pose into the rest"""
        x, _, z = series[at][1][1]
        part = [dict(p) for p in series[at:]]
        for p in part:
            p[1] = (p[1][0], add(p[1][1], (-x, 0, -z)))
        part = fade([windup] * len(part), part, [smooth(f / FADE) for f in range(len(part))])
        cross_pieces(tgt, part)
        floor(tgt, part)
        close(part, windup, False, 1)
        return part, [h - at for h in hits] if isinstance(hits, list) else tuple(h - at for h in hits), cut and cut - at

    for slot, (k, hits, cut, before, stretch) in TRIANGLE.items():
        if isinstance(k, int):
            series, back = [retarget(tgt, src.rig, p) for p in src.series([(k, 0, None)])], HANDS_BACK.get(k, 0)
        else:
            series, back = tgt.pieces(tgt, src, k), 0
        for p in series if slot in HOP else ():
            x, y, z = p[1][1]
            p[1] = (p[1][0], (x, min(y, HOP_FROM + (y - HOP_FROM) * HOP[slot]), z))
        series = finish(series, hits, cut, before, stretch)
        n = len(series) - 1
        last = cut or (hits[-1] if isinstance(hits[-1], int) else hits[-1][-1])
        series = settle(tgt, series, SETTLE.get(slot) or max(last + 4, n - 24, back))
        cross_pieces(tgt, series)
        floor(tgt, series)
        if before:
            prior = made[before][CHAIN[before][1]] if before in CHAIN else out[before][0][-1 - out[before][3]]
            close(series, prior, False)
        # the pose at the cut is counted from the end, so that it is the same in a shortened copy
        out[slot] = [series, hits, cut, n - cut if cut else 0]
    series, hits, cut, _ = out[C2A]
    out[C2A_SHORT] = list(from_windup(series, C2A_FROM, hits, cut))
    series, hits, cut, back = out[C1A]
    out[C1A] = list(from_windup(series, C1A_FROM, hits, cut)) + [back]
    source, before, span, at = CHAINED
    series, hits, cut, _ = out[source]
    series, (x, _, z) = [dict(p) for p in series[at:]], series[at][1][1]
    for p in series if at else ():
        p[1] = (p[1][0], add(p[1][1], (-x, 0, -z)))
    close(series, out[before][0][out[before][2]], False, span)
    floor(tgt, series[1:])
    out[C3B_CHAIN] = [series, tuple(h - at for h in hits), cut - at]
    return {s: v[:3] for s, v in out.items()}


def strong_record(stock_att, clips, slot):
    """attack record and sound cues of a triangle attack; power and reaction are those of the stock slot `role`"""
    clip, parent, gate, more, role, _ = STRONG[slot]
    series, hits, cut = clips[clip]
    old = stock_att[(role - 0x140) * 64:(role - 0x140) * 64 + 64]
    wave = isinstance(hits, list)
    r = bytearray(stock_att[0x19 * 64:0x1A * 64] if wave else old)          # 159: Lu Bu's strong shock wave
    if wave:
        if role in HELD:
            r[2] |= old[2] & 0x14
        r[15] = old[15]                                                     # power by rank
        kind, row = WAVES[clip]
        r[12], r[13], r[14] = kind, hits[0], hits[0]
        r[0x28:0x2B] = bytes((row, 0, 0))
        if len(hits) == 2:
            r[0x1A:0x28] = r[0x0C:0x1A]
            r[0x1B] = r[0x1C] = hits[1]
            r[0x2B:0x2E] = r[0x28:0x2B]
        cues = [(1, hits[0])] + [(0xF3, h) for h in hits]
    elif isinstance(hits[0], int):
        for c, kind in ((0x0C, 1), (0x1A, 0)):                              # both pieces of the weapon, full length
            r[c], r[c + 1], r[c + 2] = kind, hits[0], hits[1]
        cues = [(1, hits[0] + 2)]
    else:                                                                   # two swings of one weapon, each hits for itself
        r[0x1A:0x28] = r[0x0C:0x1A]
        for c, window in ((0x0C, hits[0]), (0x1A, hits[1])):
            r[c:c + 3] = bytes((1, *window))
        r[3] &= 0xEF
        cues = [(1, h[0] + 1) for h in hits]
        hits = hits[0]
    r[0] = 0x40 | gate
    r[1] = r[1] & 0xFE | (1 if more else 0)
    struct.pack_into('<H', r, 8, 0x1FF if parent is None else parent)
    r[10] = cut if more else 0xFF
    r[11] = len(series) - 10
    if r[0x2F] != 0xFF:
        r[0x30] = max(1, hits[0] - 2)
    return bytes(r), cues


def add_triangle(tgt, src, made, act, att, slots, stock_act, stock_att):
    clips = triangle_clips(tgt, src, made)
    for s, (series, _, _) in clips.items():
        if slots[s] and s not in STRONG:
            raise ValueError('animation slot %X is in use' % s)
        slots[s] = to_clip(tgt, series)
    for s, (clip, _, _, _, role, square) in STRONG.items():
        r, cues = strong_record(stock_att, clips, s)
        att[(s - 0x140) * 64:(s - 0x140) * 64 + 64] = r
        a = bytearray(stock_act[role * 64:role * 64 + 64])
        a[0] = 0x0F if square else 0x0E
        struct.pack_into('<IHB', a, 8, clip, 0, 8 if s >= 0x1D4 else 0)     # blend: only for a late button
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(bytes(a), cues)


def one_piece(att):
    """Attack records for a weapon in the right hand only.  Hit types 0, 2 and 6 belong to the second piece: such a
    channel never hits and never starts a wave when that piece is missing.  Most records have both pieces in the same
    frames with flag bit 28 (one hit per enemy for both), so they lose nothing.  Every other one goes to the first piece.
Type 3 is the rear half of the first piece: a blade on Lu Bu's weapon, the handle here.  It becomes the whole piece.
    -> the changed (slot, channel) pairs"""
    changed = []
    for i in range(192):
        o = i * 64
        kinds = [att[o + 0x0C], att[o + 0x1A]]
        frames_ = [(att[o + c], att[o + c + 1]) for c in (0x0D, 0x1B)]
        waves = [att[o + b] for b in (0x28, 0x2B)]
        both = att[o + 3] >> 4 & 1
        for c in (0, 1):
            if kinds[c] == 3:
                att[o + (0x0C, 0x1A)[c]] = 1
                changed.append((0x140 + i, c))
            if kinds[c] not in (0, 2, 6):
                continue
            x, y = frames_[c], frames_[1 - c]
            if (both and waves[c] == waves[1 - c] == 0xFF and kinds[1 - c] in (1, 3, 7)
                    and y[0] <= x[0] and x[1] <= y[1]):
                continue
            att[o + (0x0C, 0x1A)[c]] = kinds[c] + 1 if kinds[c] != 2 else 1
            changed.append((0x140 + i, c))
    return changed


def build(folder, stock, model, triangle=False, single=False, own=None):
    """own: orochi_moves, for his own slot: also his stance and his other moves"""
    secs = dw6tables.sections(stock)
    act, att = bytearray(secs[0]), bytearray(secs[1])
    slots = [bytes(x) for x in dw6tables.sections(secs[2])]
    anim = lambda s: struct.unpack_from('<I', act, s * 64 + 8)[0]  # noqa: E731
    rec = lambda s: (s - 0x140) * 64  # noqa: E731
    if any(anim(s) != s for s in ORDER):
        raise ValueError('not the stock 16Ryofu.bin')
    tgt = Target(model, {s: g1a.parse(b) for s, b in enumerate(slots) if b and (own or s == IDLE or 0x140 <= s < 0x160)}, single)
    tgt.stock = bytes(secs[1])
    src = Source(folder)
    if own:
        tgt.raw, tgt.pieces = list(slots), own.pieces
        own.new_idle(tgt, src)

    # 1. the long Musou keeps its clips: move them to slots that no action names
    named = {anim(s) for s in range(512)}
    free = [s for s in range(511, 0x1C9, -1) if not slots[s] and s not in named and s != 0x1FF]
    moved = {}
    for s in MUSOU:
        old = anim(s)
        if old in ORDER:
            if old not in moved:
                moved[old] = free.pop()
                slots[moved[old]] = slots[old]
            struct.pack_into('<I', act, s * 64 + 8, moved[old])

    # 2. clips
    made = {}
    for s in ORDER:
        stock_cut = att[rec(s) + 11]
        if s in CHAIN:
            parts, cut = CHAIN[s][:2]
            series = [retarget(tgt, src.rig, p) for p in src.series(parts)]
            accessories(tgt, series, s, cut, stock_cut)
            n = len(series) - 1
            if s == 0x140:                              # out of Lu Bu's own idle
                series = fade([tgt.idle] * (n + 1), series, [smooth(f / START) for f in range(n + 1)])
            # and back into it, if the player stops; not before the right hand has the shaft again
            begin = max(cut + 4, n - 24, HANDS_BACK.get(parts[-1][0], 0))
            series = settle(tgt, series, begin)
            cross_pieces(tgt, series)
            before = BEFORE.get(s, CHAIN[s][2])
        else:
            before, _, length, begin = LINKS[s]
            k, first, _ = CHAIN[before][0][-1]
            cut = length
            parts = src.link(k, CHAIN[before][1] + first, *((length + INTO_N1, begin, 0) if own else (length, begin)))
            series = [retarget(tgt, src.rig, p) for p in parts]
            accessories(tgt, series, s, len(series) - 1, frames(tgt.clips[s]))
        floor(tgt, series)
        if before:
            close(series, made[before][CHAIN[before][1]], False)
        if s in LINKS:
            close(series, made[0x140][0 if own else START], True)
            if own:                                     # the rest of the way is the game's blend
                del series[-INTO_N1:]
        made[s] = series
        slots[s] = to_clip(tgt, series)

    # 3. records: everything stays as in the stock slot of the same role except cut, parent, gate, windows, cues
    for s, (_, cut, parent, gate, hits, role) in CHAIN.items():
        o = rec(s)
        r = bytearray(secs[1][rec(role):rec(role) + 64])
        shift = (hits[0] if isinstance(hits[0], int) else hits[0][0]) - r[13]
        r[0], r[11] = gate, cut
        struct.pack_into('<H', r, 8, parent if parent else 0x1FF)
        if isinstance(hits[0], int):
            r[13] = r[14] = hits[0]
            if len(hits) == 2:                          # second shock wave in the second channel
                r[0x1A:0x28] = r[0x0C:0x1A]
                r[0x1B] = r[0x1C] = hits[1]
                r[0x2B:0x2E] = r[0x28:0x2B]
        else:
            for c in (0x0D, 0x1B):
                r[c], r[c + 1] = hits[0]
        if r[0x2F] < 0x13:
            r[0x30] = max(1, r[0x30] + shift)           # shout
        if s == 0x140:
            r[10] = START
        att[o:o + 64] = r
        cues = [c for c in dw6tables.cues(act[s * 64:s * 64 + 64]) if c[0] != 0xFF]
        cues = [(i, min(f + shift, cut - 2)) for i, f in cues]          # a cue after the cut never plays
        if len(hits) == 2:
            cues += [(i, f + hits[1] - hits[0]) for i, f in cues]
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(act[s * 64:s * 64 + 64], cues)
    if triangle:
        add_triangle(tgt, src, made, act, att, slots, bytes(secs[0]), bytes(secs[1]))
    for s, (before, gate, _, _) in LINKS.items():
        att[rec(s)] = gate
        if s != 0x152:
            struct.pack_into('<H', att, rec(s) + 8, before)
    if own:
        own.add_moves(tgt, src, made, act, att, slots, STRONG)
    if single:
        moved['one piece'] = one_piece(att)
    banks = [build_container.pack_bank(slots)] + [bytes(x) for x in secs[3:]]
    return build_container.pack_container([bytes(act), bytes(att)] + banks), moved, tgt.error


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) != 4 and a[4:] != ['triangle']:
        print(__doc__)
        return 2
    if wo3u.index(a[0], '000')[MOVES][1] != wo3u.KNOWN[MOVES][0]:
        print('this version of Warriors Orochi 3 Ultimate has other entry numbers')
        return 1
    out, moved, error = build(a[0], open(a[1], 'rb').read(), open(a[2], 'rb').read(), len(a) == 5)
    os.makedirs(os.path.dirname(os.path.abspath(a[3])), exist_ok=True)
    with open(a[3], 'wb') as f:
        f.write(out)
    print('%s: %d bytes; helper joints within %.1f degrees of stock on average (worst joint)' % (a[3], len(out), error))
    print('Musou clips moved: ' + ', '.join('%X -> %X' % x for x in sorted(moved.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
