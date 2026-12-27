"""Orochi's own moves for officer slot 42: everything beside the square chain and the triangle attacks.

orochi_kit.py uses it; it has no command of its own.  The slots, their sources and what is still Lu Bu's: the table in
docs/re/import_orochi.md, "Every move of slot 42".

  stance    idle, start, turns, run, fast run, walk, guard, guard walk (WO3U clips 0-10)
  dash      square and triangle out of the run, the swing in the fast run
  air       jump, fall, landing, square and triangle in the air
  Musou     the long one (185-18D, 191) and the short strike (194, 1C1-1C6)
  horse     idle, ride, the attacks and the Musou on horseback: upper body only
  meeting   weapon clash, attacks out of the guard, throws, blocked and taken hits, poses

A stock clip that stays but begins or ends in Lu Bu's idle or guard pose is led into Orochi's.
"""
import math

import dw6tables
from orochi_chain import (LEGS, HELPERS, MAP, MUSOU_CLIP, accessories, add, close, cross_pieces, dot, fade, floor, frames, ground,
                          lerp, qexp, qinv, qmul, qrot, reach, retarget, slerp, smooth, to_clip, unit)

IDLE, RUN, FAST, GUARD_IN, GUARD, GUARD_OUT = 0, 5, 6, 0xB, 0xC, 0xD
ARMS = [j for j in range(23, 73)] + [41]                    # both arms with hands and weapon; collar bones stay
# slot: (WO3U clip, frames, step length against the source, direction)
#   the feet of the source move 13.2 units a frame in the run (40 frames) and 4.0 in the walk (60 frames); the numbers
#   here give the speed at which DW6 moves an officer in that slot
Z, BACK, LEFT, RIGHT = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
LOOPS = {
    RUN: (5, 39, 1.0, Z), FAST: (5, 29, 1.0, Z),            # the source has no fast run: his run, played faster
    0x7: (7, 90, 0.72, Z), 0x8: (8, 90, 0.74, BACK), 0x9: (9, 90, 0.68, LEFT), 0xA: (10, 90, 0.65, RIGHT),
    0xE: (7, 34, 1.12, Z), 0xF: (8, 34, 1.12, BACK), 0x10: (9, 34, 1.12, LEFT), 0x11: (10, 34, 1.12, RIGHT),
    0x37: (7, 75, 0.9, Z),                                  # walk of the stage scenes
    0x12: (7, 90, 0.72, Z), 0x13: (8, 90, 0.72, BACK), 0x14: (9, 90, 0.72, LEFT), 0x15: (10, 90, 0.72, RIGHT),
}
FREE_HANDS = (7, 8, 9, 0xA, 0x37)                                 # walk without guard: the arms of the idle
TURNS = {1: (1, 0), 2: (2, 180), 3: (3, 90), 4: (4, -90)}   # slot: (WO3U clip, turn in degrees)
STEP_CUES = {35: 16, 36: 15}                                # footstep sounds and their ankle joints
LED = []                                                    # the stock clips changed by lead()
STEP_LATE, ARMOUR, ARMOUR_LATE = 3, 79, 4                   # frames after the foot is down; the armour after the step


B = MUSOU_CLIP                                              # clips of the second move file
WINDUP, WINDUP_POSE = 0x153, (92, 18)                       # before the strong chain; that begins in C2a, frame 18
RECOVER, SPIN, JUMP, FALL = 0x197, 0x166, 0x17, 0x18
IN_AIR = 6                                                  # frame of the jump that is nearest to all its other poses
RING = (18, 143)                                            # hit type and stock BulletData row, as in the chain
# Attacks and other single moves.  slot: (parts, stock slot for cape and hair, first pose, last pose, on the ground)
#   part: (WO3U clip, first frame, last, number of frames or None, share of the way over the ground)
#   pose: name of a new slot (its frame 0), None = as the source has it
MOVES = {
    0x15D: ([(74, 0, 67, None, 0.9)], 0x15D, None, IDLE, True),
    0x15E: ([(B + 5, 6, 77, None, 1.5)], 0x15E, None, IDLE, True),          # leap and blow to the ground, with its ring
    0x15F: ([(B + 9, 0, 40, None, 0.8), (B + 7, 0, 55, None, 1.0)], 0x15F, 0x15E, IDLE, True),
    0x16: ([(11, 0, 9, 9, 1)], 0x16, None, None, False),
    0x17: ([(12, 0, 22, 22, 1)], 0x17, None, None, False),
    0x18: ([(13, 0, 1, 1, 1)], 0x18, None, None, False),
    0x19: ([(14, 0, 7, 11, 1)], 0x19, None, IDLE, True),
    0x1A: ([(15, 0, 20, 24, 1)], 0x1A, None, IDLE, True),
    0x162: ([(75, 0, 1, 4, 1), (75, 1, 23, 26, 1)], 0x162, JUMP, None, False),       # 4 frames to raise the scythe
    0x163: ([(76, 0, 1, 1, 1)], 0x163, None, None, False),
    0x164: ([(77, 0, 11, 11, 1)], 0x164, None, IDLE, True),
    0x165: ([(B + 18, 0, 32, None, 0)], 0x165, JUMP, None, False),
    0x166: ([(B + 19, 0, 13, None, 0)], 0x166, None, None, False),
    0x167: ([(B + 20, 0, 42, None, 0.3)], 0x167, None, IDLE, True),
}
# There and back in 2 x n frames: a pose that breathes
def sway(clip, a, b, n):
    return [(clip, a, b, n, 0, True), (clip, b, a, n, 0, True)]


POINT, KNEEL = 62, B + 4                                    # he points at the enemy; on one knee
BLOCKS = (0x16C, 0x16D, 0x16F, 0x172, 0x173, 0x174)
HURT = {0x68: 52, 0x69: 47, 0x6A: 50, 0x6B: 47, 0x6C: 48, 0x6D: 51, 0x6E: 49, 0x6F: 50, 0x70: 50, 0x71: 52, 0x72: 49,
        0x73: 50}                                           # by the direction in which the stock clip leans
MOVES.update({
    0x1B: ([(16, 0, 30, 30, 0)], 0x1B, None, None, False),                  # on the edge of a ledge
    0x1C: ([(17, 0, 30, 30, 0)], 0x1C, None, None, False),
    0x35: ([(B + 22, 0, 40, 45, 0)] * 2, 0x35, None, None, True),
    0x34: ([(B + 21, 0, 40, 39, 0)], 0x34, IDLE, 0x35, True),
    0x36: ([(B + 22, 0, 29, 29, 0)], 0x36, 0x35, IDLE, True),
    0x3B: ([(POINT, 0, 175, 140, 0)], 0x3B, IDLE, IDLE, True),
    0x3D: ([(POINT, 75, 175, 100, 0)], 0x3D, None, None, True),
    0x3F: (sway(KNEEL, 0, 25, 40), 0x3F, None, None, True),
    0x3E: ([(0, 0, 80, 90, 0), (B + 3, 5, 9, 45, 0)] + sway(KNEEL, 0, 25, 53) * 2 + [(KNEEL, 0, 0, 2, 0)], 0x3E, None, 0x3F,
           True),
    **{s: ([(58, 0, 28, 28, 0)], s, GUARD, GUARD, True) for s in BLOCKS},
    **{s: ([(clip, 0, 29, 33, 0)], s, None, IDLE, True) for s, clip in HURT.items()},
    0x76: ([(53, 0, 49, 53, 0)], 0x76, None, IDLE, True),
    0x7C: ([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, True),
    0x1A1: ([(67, 10, 19, 7, 0.2), (67, 19, 50, 32, 0.1)], 0x1A1, 0x1A0, IDLE, True),
    0x17A: ([(67, 10, 19, 6, 0.2), (67, 19, 50, 33, 0.2)], 0x17A, GUARD, IDLE, True),
    0x17B: ([(78, 0, 69, 79, 0.27)], 0x17B, GUARD, IDLE, True),
    0x17D: ([(74, 0, 67, 59, 0.85)], 0x17D, GUARD, GUARD, True),            # tries a throw: 17E when it meets
    0x17E: ([(74, 20, 30, 28, 0), (78, 0, 25, 33, 0.15), (78, 25, 33, 10, 0.15), (78, 33, 69, 47, 0.15)], 0x17E, None, IDLE,
            True),
    0x17F: ([(95, 0, 30, 31, 1.4), (95, 30, 36, 9, 1.4), (95, 36, 75, 44, 1.4)], 0x17F, GUARD, GUARD, True),     # -> 180
    0x180: ([(78, 16, 26, 7, 0.15), (78, 26, 42, 9, 0.15)] + sway(78, 42, 39, 30), 0x180, None, None, True),
    0x1C7: (sway(78, 42, 39, 21), 0x1C7, None, None, True),
    0x1C8: (sway(78, 42, 39, 21), 0x1C8, None, None, True),
    0x1C9: ([(92, 30, 41, 10, 0), (92, 41, 95, 52, 0)], 0x1C9, None, IDLE, True),
    # the clash is won (action 1A2): N1, C2a, the scythe raised; then the blow of the Musou's end
    0x192: ([(67, 0, 15, 28, 1.6), (67, 15, 19, 8, 0.4), (67, 19, 54, 34, 0.1), (92, 0, 37, 42, 0.2), (92, 37, 41, 8, 0.2),
             (92, 41, 95, 50, 0.2), (B + 23, 0, 69, 79, 0)], 0x192, None, None, True),
    0x1C0: ([(B + 24, 0, 10, 14, 0.3), (B + 24, 10, 20, 10, 0.3), (B + 24, 20, 77, 46, 0.3)], 0x1C0, None, IDLE, True),
})
# The Musou (WO3U actions 14A, 14D-150, clips 1-5 of the second file; WOZ 197, 211-213, 198 is the same): the left hand
# goes up, then he kneels down and lays it on the ground.  It stays there while the button is held, one circle every 40
# frames; then he rises with the last blow.  How DW6 plays it: 1A4 to its end, then 185-18D and 191 in a ring, each to its
# cut, and when the button or the gauge ends, from the cut into the strike 194, 1C1-1C6 (274 frames, as Lu Bu's).
# orochi_chain gave the ten actions of the ring the clips 1CA-1D3.
KNEEL_DOWN, PULSE, RAISED = 9, 40, 0x1F1                    # frames of the way down; between two circles; slot for 1A4
DOWN, HAND, LAST = B + 3, B + 4, B + 5
LONG = dict(zip(range(0x1CA, 0x1D4), (*range(0x185, 0x18E), 0x191)))        # slot of the clip: action
MOVES.update({
    RAISED: ([(B + 1, 0, 32, 38, 0), (B + 1, 32, 26, 21, 0, True), (B + 1, 26, 32, 21, 0, True)], 0, IDLE, None, True),
    0x1CA: ([(DOWN, 0, KNEEL_DOWN, None, 0), (HAND, 0, PULSE + 4, None, 0)], 0, None, None, True),
    **{s: ([(HAND, 0, PULSE + 4, None, 0)], 0, None, None, True) for s in list(LONG)[1:]},
    0x194: ([(HAND, 0, 39, None, 0)], 0, None, None, True),
    0x1C1: ([(HAND, 39, 40, None, 0), (HAND, 0, 29, None, 0)], 0, None, None, True),
    0x1C2: ([(HAND, 29, 40, None, 0), (HAND, 0, 19, None, 0)], 0, None, None, True),
    0x1C3: ([(HAND, 19, 40, None, 0), (HAND, 0, 33, None, 0)], 0, None, None, True),
    0x1C4: ([(HAND, 33, 40, None, 0), (LAST, 0, 14, None, 0)], 0, None, None, True),
    0x1C5: ([(LAST, 14, 34, None, 0)], 0, None, None, True),
    0x1C6: ([(LAST, 34, 77, None, 0), (0, 0, 37, None, 0)], 0x1C6, None, IDLE, True),
})
# On horseback: hips and legs of Lu Bu's mounted idle, the upper body of the source.  Clips 86 (to the left) and 87 (to the
# right) alternate; 86 at 19 is 87 at 0, and 87 at 23 is 86 at 0.  DW6 plays 181, 182, 183, 182, 183 ... (FUN_00511ba0),
# 198 and 199 in turn with the Musou.  181 and 184 begin in the idle pose: LEAD_IN frames, which another attack skips.
# After the hit the swings run a little slower, so that a round takes as long as Lu Bu's.
# The Musou on horseback: 1A5 to its end (the hand goes up, as on foot; Lu Bu sits still), then 198 from its frame 0.
# After another attack 184 and 19A begin in a later frame: their blend waits in one pose, which is the last one of 182.
SADDLE, LEAD_IN = 0x44, 8
HAND_UP, FIRST_SWING = 0x1F0, 0x1F2                         # slots for the clips of 1A5 and 198
LEFT_SWING, RIGHT_SWING = [(86, 0, 13, None, 0), (86, 13, 19, 11, 0)], [(87, 0, 16, None, 0), (87, 16, 23, 10, 0)]
HORSE = {
    SADDLE: [(26, 0, 116, 120, 0)],
    0x181: [(86, 0, 0, LEAD_IN, 0), *LEFT_SWING, (86, 19, 43, None, 0)],
    0x182: [*RIGHT_SWING, (87, 23, 46, None, 0)],
    0x183: [*LEFT_SWING, (86, 19, 43, None, 0)],
    0x184: [(103, 0, 0, LEAD_IN, 0), (103, 0, 85, None, 0)],
    HAND_UP: [(B + 1, 0, 32, 38, 0), *[(B + 1, 32, 26, 20, 0, True), (B + 1, 26, 32, 21, 0, True)] * 2],
    FIRST_SWING: [(86, 0, 0, LEAD_IN, 0), *LEFT_SWING, (86, 19, 43, None, 0)],
}
# riding, jumping, leaning: the right arm and the scythe as in his mounted idle
RIDE = (0x45, 0x46, 0x4D, 0x4E, 0x4F, 0x50, 0x51, 0x52, 0x53, 0x55, 0x57, 0x58, 0x59)
LOOPED = (0x1B, 0x1C, 0x35, 0x3D)
ENTER = 0x3C                                                # walks into the picture and points
PRESS, PRESS_POSE = 0x1A0, (98, 15)                         # weapon against weapon: this pose, with Lu Bu's pushing
PUSH, PUSH_TIME = 8.0, 45                                   # and a slow push with the whole body: degrees, frames there and back
PLACE = {0x3E: (18, 63)}                                    # where the stock clip stands
AFTER = {0x1C7: 0x180, 0x1C8: 0x1C7, 0x1C9: 0x1C8, 0x1C0: 0x192,
         **{s: s - 1 for s in range(0x1C2, 0x1C7)}, 0x1C1: 0x194}           # goes on at the place where the other ends
# slot of the action: windows of channel 1 and 2, cues; the rest of the record stays
TIMES = {
    0x17B: ((22, 38), (22, 38), [(11, 1), (1, 29)]), 0x17C: ((22, 38), (22, 38), [(11, 1), (1, 29)]),
    0x17D: ((11, 18), (11, 18), [(210, 9), (7, 17)]),
    0x17E: ((63, 71), (63, 71), [(1, 61)]),
    0x17F: ((31, 40), (31, 40), [(23, 1), (211, 27), (1, 30)]),
    0x1A2: ((28, 36), (112, 120), [(1, 28), (1, 111), (194, 116), (224, 200)]),
}
CONTINUES = {0x15F: (0x15E, 34), 0x17E: (0x17D, 15), 0x180: (0x17F, 36), 0x1C7: (0x180, -1), 0x1C8: (0x1C7, -1),
             0x1C9: (0x1C8, -1), 0x192: (0x1A0, 0), 0x1C0: (0x192, -1), 0x1CA: (RAISED, -1),
             0x17: (0x16, -1)}    # begins in this frame of the other move
# slot: (window of channel 1, window of channel 2 or None, follow-up frame, cancel frame, ring, cues)
#   a window of the weapon is (first, last); with a ring, channel 1 is the frame in which it starts
HITS = {
    0x15D: ((13, 20), None, None, 54, None, [(211, 10), (1, 15)]),
    0x15E: ((24, 24), None, 34, 60, RING, [(1, 20), (239, 26)]),
    0x161: ((24, 24), None, None, 60, RING, [(1, 20), (239, 26)]),
    0x15F: ((19, 25), (49, 53), None, 85, None, [(1, 21), (1, 50)]),
    0x160: ((8, 13), (25, 30), None, None, None, [(1, 10), (1, 27)]),
    0x162: ((7, 13), None, None, None, None, [(210, 6), (1, 8)]),
    0x167: ((1, 1), None, None, 33, RING, [(17, 1), (239, 2)]),
}
def circle(f, follow=None, cut=None):
    return (f, f), None, follow, cut, RING, [(17, f), (239, f + 1)]


HITS.update({
    0x185: circle(KNEEL_DOWN + 1, KNEEL_DOWN, KNEEL_DOWN + PULSE),
    **{s: circle(1, None, PULSE) for s in (*range(0x186, 0x18E), 0x191)},
    0x194: circle(1), 0x1C1: circle(2), 0x1C2: circle(12), 0x1C3: circle(22), 0x1C5: circle(16),
    **{s: (None, None, None, None, None, []) for s in (0x1C4, 0x1C6)},
})
# action: window, start frame after another attack, cut, cues (power and reaction stay)
RIDER = {
    0x181: ((16, 21), LEAD_IN, 32, [(1, 16)]), 0x182: ((11, 16), None, 26, [(1, 11)]), 0x183: ((8, 13), None, 24, [(1, 8)]),
    0x184: ((30, 36), 2 * LEAD_IN, None, [(23, 7), (1, 30)]), 0x198: ((16, 21), LEAD_IN, 32, [(1, 16)]),
    0x199: ((11, 16), None, 26, [(1, 11)]), 0x19A: ((33, 33), 2 * LEAD_IN, None, [(1, 30), (17, 35)]),
}
POWER = {**{s: 30 for s in (*range(0x185, 0x18E), 0x191, 0x194, 0x1C1, 0x1C2, 0x1C3)}, 0x1C5: 60,
         0x15D: 40}                                         # one blow, where Lu Bu has two (30 and 10)
CLIP = {0x198: FIRST_SWING, 0x199: 0x182, 0x1A4: RAISED, 0x1A5: HAND_UP}          # these actions show another clip
# Frames of the blend into an action, when no other number is given; the new clip stands still in them.  Lu Bu's 166 has
# 50, which suits the one pose that he holds while he falls; the strike of the horse Musou has none, a jump.
BLEND = {SPIN: 0, 0x167: 4, 0x19A: 8}
LATE_N1 = 4                                                 # N1 begins in this frame after another attack, whose end is near idle
RUN_SWING = [(86, 0, 14, None, 0), (87, 0, 36, None, 0)]    # in the fast run: the arms of his two swings on horseback
CHEST = [19, 20, 21, 22]
COARSE = 1.4                                                # tolerance of the keys: keeps the file below the largest stock set (9.1 MB)


def far(p, q):
    """largest turn between two poses, in degrees, body only"""
    return max(math.degrees(2 * math.acos(min(1, abs(dot(p[j][0], q[j][0]))))) for j in MAP)


def new_idle(tgt, src):
    """before the attacks are made: they start from tgt.idle and end in it"""
    tgt.old_idle, tgt.new = tgt.idle, {}
    tgt.coarse = COARSE
    own = retarget(tgt, src.rig, src.pose(0, 0))
    tgt.idle = {**tgt.old_idle, **own}
    tgt.windup = {**tgt.old_idle, **retarget(tgt, src.rig, src.pose(*WINDUP_POSE))}


def resample(tgt, src, clip, count):
    """a source clip in `count` frames, on Lu Bu's skeleton"""
    n = frames(src.clips[clip])
    return [retarget(tgt, src.rig, src.pose(clip, f * n / count)) for f in range(count + 1)]


def helpers(tgt, p):
    for j in HELPERS:
        p[j] = (unit(qmul(tgt.rig.rest[j][0], qexp(tgt.rule(j, p)))), tgt.rig.rest[j][1])


def restride(tgt, series, k):
    """longer or shorter steps: each foot keeps its height and the middle of its way over the ground"""
    worlds = [tgt.rig.world(p) for p in series]
    for hip, knee, ankle, *_ in LEGS:
        path = [w[ankle][1] for w in worlds[:-1]]
        mx, mz = sum(p[0] for p in path) / len(path), sum(p[2] for p in path) / len(path)
        for p, w in zip(series, worlds):
            x, y, z = w[ankle][1]
            reach(w, hip, knee, ankle, (mx + (x - mx) * k, y, mz + (z - mz) * k))
            for j in (hip, knee, ankle):
                parent = tgt.rig.parent[j]
                p[j] = (unit(qmul(qinv(w[parent][0]), w[j][0])), p[j][1])
    for p in series:
        helpers(tgt, p)


def dress(tgt, series, slot):
    """cape and hair of the stock clip"""
    last, end = len(series) - 1, frames(tgt.clips[slot])
    accessories(tgt, series, slot, last, end)


def footfalls(tgt, series, way):
    """frame at which each foot is furthest forward: there it comes down"""
    out = {}
    for cue, joint in STEP_CUES.items():
        out[cue] = max(range(len(series) - 1), key=lambda f: dot(tgt.rig.world(series[f])[joint][1], way))
    return out


def yaw(degrees):
    a = math.radians(degrees) / 2
    return (0.0, math.sin(a), 0.0, math.cos(a))


def heading(q):
    x, _, z = qrot(q, (0, 0, 1))
    return math.degrees(math.atan2(x, z))


def turn_clip(tgt, src, slot, run0):
    """start and turn: the source turns the officer at once and only plays the first steps.  DW6 wants the turn in the
    clip, so way and turn are those of the stock clip."""
    clip, final = TURNS[slot]
    stock = tgt.clips[slot]
    n = frames(stock)
    old = [tgt.rig.sample(stock, f) for f in range(n + 1)]
    series = resample(tgt, src, clip, n)
    way, last = [], 0.0
    for p in old:
        h = heading(qmul(p[1][0], qinv(old[-1][1][0]))) + final
        while h - last > 180:
            h -= 360
        while h - last < -180:
            h += 360
        way.append(h)
        last = h
    off = (way[0], way[-1] - final)
    if abs(off[1]) > 180:                                                   # it turns over the other side
        final += 360 * round(off[1] / 360)
        off = (way[0], way[-1] - final)
    dress(tgt, series, slot)
    close(series, tgt.idle, False, max(4, n - 2))
    close(series, run0, True, 4)
    for f, p in enumerate(series):
        h = way[f] - off[0] - (off[1] - off[0]) * f / n
        x, _, z = old[f][1][1]
        p[1] = (unit(qmul(yaw(h), p[1][0])), (x, p[1][1][1], z))
    return series


def stance(tgt, src, act):
    new = tgt.new
    new[IDLE] = resample(tgt, src, 0, 80)
    new[GUARD] = resample(tgt, src, 6, 60)
    for s, (clip, count, k, way) in LOOPS.items():
        series = resample(tgt, src, clip, count)
        if k != 1:
            restride(tgt, series, k)
        if s in FREE_HANDS:
            for f, p in enumerate(series):
                for j in ARMS:
                    p[j] = new[IDLE][f * 80 // count][j]
                helpers(tgt, p)
        new[s] = series
    for s, series in new.items():
        dress(tgt, series, s)
        cross_pieces(tgt, series)
        floor(tgt, series)
        close(series, series[0], True, 6)                                   # a loop
        if s not in LOOPS:
            continue
        cues = [c for c in dw6tables.cues(act[s * 64:s * 64 + 64]) if c[0] != 0xFF]
        if cues:
            down = footfalls(tgt, series, LOOPS[s][3])
            count = len(series) - 1
            cues = [(c, (f + STEP_LATE) % count or 1) for c, f in down.items()]
            cues += [(ARMOUR, (f + ARMOUR_LATE) % count or 1) for _, f in cues]
            act[s * 64:s * 64 + 64] = dw6tables.pack_cues(bytes(act[s * 64:s * 64 + 64]), sorted(cues))
    tgt.idle = new[IDLE][0]
    for s in TURNS:
        new[s] = turn_clip(tgt, src, s, new[RUN][0])
    a, b = new[IDLE][0], new[GUARD][0]
    for s, p, q in ((GUARD_IN, a, b), (GUARD_OUT, b, a)):
        n = frames(tgt.clips[s])
        new[s] = fade([p] * (n + 1), [q] * (n + 1), [smooth(f / n) for f in range(n + 1)])
        dress(tgt, new[s], s)
        close(new[s], p, False, 4)
        close(new[s], q, True, 4)
    for s in (*TURNS, GUARD_IN, GUARD_OUT):
        cross_pieces(tgt, new[s])
        floor(tgt, new[s])


def held(p):
    """place of the hand, seen from the weapon"""
    return qrot(qinv(p[41][0]), tuple(-x for x in p[41][1]))


def keep_hand(p, at):
    """the weapon turns in the hand, not beside it"""
    p[41] = (p[41][0], tuple(-x for x in qrot(p[41][0], at)))


def lead(tgt, slots, made):
    """stock clips that begin or end in Lu Bu's idle, guard or falling pose: take the difference to Orochi's out"""
    guard = tgt.rig.sample(tgt.clips[GUARD], 0)
    goals = ((tgt.old_idle, tgt.idle), (guard, tgt.new[GUARD][0]),
             (tgt.rig.sample(tgt.clips[SADDLE], 0), tgt.new[SADDLE][0]),
             (tgt.rig.sample(tgt.clips[FALL], 0), tgt.new[FALL][0]))
    out = []
    for s, clip in tgt.clips.items():
        if s in made or not slots[s] or tuple(j for j, _ in clip.groups[0]) != tuple(tgt.joints):
            continue
        n = frames(clip)
        ends = [(at_end, new, new[1][1][1] - old[1][1][1]) for at_end in (False, True) for old, new in goals
                if far(tgt.rig.sample(clip, n if at_end else 0), old) < 4]
        if not ends:
            continue
        series = [tgt.rig.sample(clip, f) for f in range(n + 1)]
        for at_end, goal, more in ends:
            span = min(16 if at_end else 10, max(n - 1, 1))
            heights = [p[1][1][1] for p in series]
            goal = {j: v for j, v in goal.items() if j < 73}
            part = [{j: p[j] for j in goal} for p in series]
            close(part, goal, at_end, span)
            for f in range(max(0, n - span), n + 1) if at_end else range(min(span, n) + 1):
                keep_hand(part[f], lerp(held(series[f]), held(goal), 1 - smooth((n - f if at_end else f) / span)))
                series[f].update(part[f])
                # as high as in the stock clip: the saddle pose is measured from the saddle, not from the ground
                q, (x, _, z) = series[f][1]
                series[f][1] = q, (x, heights[f] + more * (1 - smooth((n - f if at_end else f) / span)), z)
        cross_pieces(tgt, series)
        slots[s] = to_clip(tgt, series)
        tgt.new[s] = series
        out.append(s)
    return out


def pieces(tgt, src, parts):
    """one series out of parts of source clips; the end of one leads into the next"""
    out = []
    for clip, first, last, count, share, *ease in parts:
        count = count or last - first
        steps = [smooth(f / count) if ease else f / count for f in range(count + 1)]
        part = [retarget(tgt, src.rig, src.pose(clip, first + (last - first) * t)) for t in steps]
        x0, _, z0 = part[0][1][1]
        x1, _, z1 = out[-1][1][1] if out else (0, 0, 0)
        for p in part:
            x, y, z = p[1][1]
            p[1] = (p[1][0], (x1 + (x - x0) * share, y, z1 + (z - z0) * share))
        if out:
            last_pose = out.pop()
            close(part, {j: last_pose[j] for j in part[0]}, False, 8)
        out += part
    return out


def blend_in(series, pose, count):
    """the first `count` frames come out of `pose`"""
    start = {j: v for j, v in pose.items()}
    n = len(series)
    return ground(fade([start] * n, series, [smooth(f / count) for f in range(n)]), series)


def press(tgt, src):
    """the clash: his own pose; the small movements of the stock clip, so that the weapons stay together"""
    n = frames(tgt.clips[PRESS])
    old = [tgt.rig.sample(tgt.clips[PRESS], f) for f in range(n + 1)]
    still = retarget(tgt, src.rig, src.pose(*PRESS_POSE))
    after = retarget(tgt, src.rig, src.pose(PRESS_POSE[0], PRESS_POSE[1] + 1))
    share = PUSH / max(far(still, after), 1)
    series = []
    for f, p in enumerate(old):
        w = share * (1 - math.cos(2 * math.pi * f / PUSH_TIME)) / 2
        pose = {j: (slerp(v[0], after[j][0], w), lerp(v[1], after[j][1], w)) for j, v in still.items()}
        q = {j: (unit(qmul(v[0], qmul(qinv(old[90][j][0]), p[j][0]))) if j in MAP and j not in ARMS else v[0], v[1])
             for j, v in pose.items()}
        q[1] = (q[1][0], (p[1][1][0], pose[1][1][1] + p[1][1][1] - old[90][1][1][1], p[1][1][2]))
        helpers(tgt, q)
        series.append(q)
    dress(tgt, series, PRESS)
    cross_pieces(tgt, series)
    floor(tgt, series)
    return series


def enter(tgt, src):
    """the winner: as far as the stock clip walks, in his own walk; then he points and stays so"""
    n, steps, start, idle = frames(tgt.clips[ENTER]), 140, -181, tgt.new[IDLE]
    walk = [retarget(tgt, src.rig, src.pose(7, f * 60 / 90 % 60)) for f in range(steps + 1)]
    restride(tgt, walk, LOOPS[7][2])
    for f, p in enumerate(walk):
        for j in ARMS:
            p[j] = idle[f % 80][j]
        helpers(tgt, p)
        p[1] = (p[1][0], (p[1][1][0], p[1][1][1], start + 1.93 * f))
    stand = pieces(tgt, src, [(POINT, 0, 175, 165, 0), (POINT, 175, 75, n - steps - 165, 0, True)])
    for p in stand:
        p[1] = (p[1][0], add(p[1][1], (0, 0, walk[-1][1][1][2])))
    close(stand, {j: walk[-1][j] for j in stand[0]}, False, 14)
    series = walk[:-1] + stand
    dress(tgt, series, ENTER)
    close(series, tgt.new[0x3D][0], True, 12)
    cross_pieces(tgt, series)
    floor(tgt, series)
    return series


def saddle(tgt, base, p):
    """upper body of p on the hips and legs of base; the chest keeps its direction in the world"""
    out, top = dict(base), CHEST[0]
    out.update({j: p[j] for j in CHEST + ARMS + [42]})
    out[top] = (unit(qmul(qinv(tgt.rig.world(base)[tgt.rig.parent[top]][0]), tgt.rig.world(p)[top][0])), base[top][1])
    return out


def horse(tgt, src):
    new = tgt.new
    stock = [tgt.rig.sample(tgt.clips[SADDLE], f) for f in range(frames(tgt.clips[SADDLE]) + 1)]
    for s, parts in HORSE.items():
        series = [saddle(tgt, stock[f] if s == SADDLE else stock[0], p) for f, p in enumerate(pieces(tgt, src, parts))]
        dress(tgt, series, SADDLE if s in (HAND_UP, FIRST_SWING) else s)
        if s == SADDLE:
            close(series, series[0], True, 6)
        else:
            if s != HAND_UP:
                close(series, new[SADDLE][0], True, 10)
            if s in (0x181, 0x184, HAND_UP, FIRST_SWING):                   # these also begin without another attack
                series = blend_in(series, new[HAND_UP][-1] if s == FIRST_SWING else new[SADDLE][0], LEAD_IN)
        cross_pieces(tgt, series)
        new[s] = series
    arm = [j for j in ARMS + [42] if j in (41, 42) or tgt.under(j, 23)]
    idle = new[SADDLE][0]
    for s in RIDE:
        new[s] = [tgt.rig.sample(tgt.clips[s], f) for f in range(frames(tgt.clips[s]) + 1)]
        for p in new[s]:
            p.update({j: idle[j] for j in arm})
        cross_pieces(tgt, new[s])


def moves(tgt, src):
    new = tgt.new
    new[PRESS] = press(tgt, src)
    for s, (parts, look, begin, end, on_ground) in MOVES.items():
        series = pieces(tgt, src, parts)
        dress(tgt, series, look)
        if s in CONTINUES:
            other, f = CONTINUES[s]
            close(series, new[other][f], False, 10)
        elif begin is not None:
            series = blend_in(series, new[begin][IN_AIR if begin == JUMP else 0], 4 if s == 0x162 else 6)
        x0, z0 = PLACE.get(s, (0, 0))
        if s in AFTER:
            x0, _, z0 = new[AFTER[s]][-1][1][1]
        for p in series if x0 or z0 else ():
            p[1] = (p[1][0], add(p[1][1], (x0, 0, z0)))
        if end is not None and far(series[-1], new[end][0]) > 0.1:
            n = len(series) - 1
            series = ground(fade(series, [new[end][0]] * (n + 1),
                                 [smooth((f - max(n - 20, n / 2)) / (n - max(n - 20, n / 2))) for f in range(n + 1)]), series)
        cross_pieces(tgt, series)
        if on_ground:
            floor(tgt, series)
        if s == 0x1C:                                                       # the shaft goes through his leg in the source
            for p, q in zip(series, new[0x1B]):
                p.update({j: q[j] for j in ARMS})
        if s in LOOPED:
            close(series, series[0], True, 6)
        new[s] = series
    new[ENTER] = enter(tgt, src)
    horse(tgt, src)
    spin = new[SPIN]                                                        # a loop: the height too
    drop = spin[-1][1][1][1] - spin[0][1][1][1]
    for f, p in enumerate(spin):
        x, y, z = p[1][1]
        p[1] = (p[1][0], (x, y - drop * f / (len(spin) - 1), z))
    # the flip out of a throw into the air (196) stays; after it he falls like himself
    n = frames(tgt.clips[RECOVER])
    old = [tgt.rig.sample(tgt.clips[RECOVER], f) for f in range(n + 1)]
    goal = {j: new[0x18][0].get(j, old[-1][j]) for j in old[0]}
    new[RECOVER] = fade(old, [goal] * (n + 1), [smooth(f / n) for f in range(n + 1)])
    # the swing in the fast run: his running legs, the upper body of the swings
    legs = new[FAST][:-1] + new[FAST]
    swing = pieces(tgt, src, RUN_SWING)
    swing += [swing[-1]] * (len(legs) - len(swing))
    upper = []
    for p, q in zip(legs, swing):
        p = dict(p)
        for j in CHEST + ARMS:
            p[j] = q[j]
        helpers(tgt, p)
        upper.append(p)
    n = len(legs) - 1
    mix = [smooth(f / 5) * smooth((n - f) / 12) for f in range(n + 1)]
    new[0x160] = fade([dict(p) for p in legs], upper, mix)
    # before the strong chain and the held attack
    n = frames(tgt.clips[WINDUP])
    new[WINDUP] = fade([tgt.idle] * (n + 1), [tgt.windup] * (n + 1), [smooth(f / n) for f in range(n + 1)])
    dress(tgt, new[WINDUP], WINDUP)
    new[0x1A3] = [dict(new[IDLE][f]) for f in range(31)]                         # a computer officer waits before it
    close(new[0x1A3], tgt.idle, True, 8)
    for s in (0x160, RECOVER, WINDUP):
        cross_pieces(tgt, new[s])


def records(tgt, act, att):
    """hit windows, cuts and sounds of the new moves; power, reaction and flags stay those of the stock slot"""
    last, before = ((s - 0x140) * 64 for s in (0x191, 0x18D))               # Lu Bu's tenth part has no hit
    att[last:last + 64] = att[before:before + 8] + (0x18D).to_bytes(2, 'little') + att[before + 10:before + 64]
    for s, (one, two, follow, cut, ring, cues) in HITS.items():
        o = (s - 0x140) * 64
        r = bytearray(att[o:o + 64])
        first, second = (0x0C, 0x28), (0x1A, 0x2B)                          # places of a channel and of its bullet
        if r[first[0]] == 0xFF or (r[first[0]] == 5 and not ring):          # a stock wave that he does not have
            r[0x0C:0x1A] = r[0x1A:0x28] if r[0x1A] != 0xFF else r[0x0C:0x1A]
        r[0x28:0x2E] = b'\xff\0\0\xff\0\0'
        if not one:
            r[0x0C:0x0F] = r[0x1A:0x1D] = b'\xff\xff\xff'
        elif ring:
            r[0x0C:0x0F] = bytes((ring[0], one[0], one[0]))
            r[0x28] = ring[1]
            r[0x1A:0x1D] = b'\xff\xff\xff'
            if two:
                r[0x1A:0x28] = r[0x0C:0x1A]
                r[0x1B:0x1D] = bytes(two)
                r[0x2B] = ring[1]
                r[3] &= 0xEF                                                # each ring hits for itself
            r[2] |= 0x80                                                    # bit 23: the game makes the bullet only with it
            r[3] |= 4                                                       # power and reaction from this record
        else:
            r[0x0C:0x0F] = bytes((1, *one))
            if two:
                r[0x1A:0x28] = r[0x0C:0x1A]
                r[0x1B:0x1D] = bytes(two)
                r[3] &= 0xEF                                                # each swing hits for itself
            else:
                r[0x1A:0x1D] = b'\xff\xff\xff'
        r[10] = follow if follow is not None and r[10] != 0xFF else r[10]
        r[11] = cut if cut and r[11] != 0xFF else r[11]
        if s in POWER:
            r[0x0F] = POWER[s]
            if r[0x1A] != 0xFF:
                r[0x1D] = POWER[s]
        if r[0x2F] != 0xFF and one:
            r[0x30] = max(1, one[0] - 2)
        att[o:o + 64] = r
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(bytes(act[s * 64:s * 64 + 64]), cues)
    for s, (one, two, cues) in TIMES.items():
        o = (s - 0x140) * 64
        att[o + 0x0D:o + 0x0F], att[o + 0x1B:o + 0x1D] = bytes(one), bytes(two)
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(bytes(act[s * 64:s * 64 + 64]), cues)
    for s, (window, start, cut, cues) in RIDER.items():
        o = (s - 0x140) * 64
        for c in (0x0C, 0x1A):
            if att[o + c] != 0xFF:
                att[o + c + 1:o + c + 3] = bytes(window)
        att[o + 10] = start if start is not None and att[o + 10] != 0xFF else att[o + 10]
        att[o + 11] = cut or att[o + 11]
        if att[o + 0x2F] != 0xFF:
            att[o + 0x30] = max(1, window[0] - 2)
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(bytes(act[s * 64:s * 64 + 64]), cues)
    for s, slot in CLIP.items():
        act[s * 64 + 8:s * 64 + 12] = slot.to_bytes(4, 'little')
    for s, n in BLEND.items():
        act[s * 64 + 14] = n
    att[10] = LATE_N1


# Shouts: byte 0x2F of an attack record and its frame. 0 and 1 are short ones that come at random, 2 and 3 always come, 10
# is the last blow of the Musou (the game takes 2 or 3 outside the true Musou). It is also the grunt of who is hit.
NEVER = 255
SHOUTS = {
    0x148: (3, None), 0x15D: (2, NEVER), 0x15F: (2, None), 0x1C0: (3, None),
    **{s: (0, NEVER) for s in (*range(0x185, 0x18E), 0x191)},
    0x194: (1, NEVER), 0x1C1: (1, NEVER), 0x1C2: (1, None), 0x1C3: (2, NEVER), 0x1C4: (3, NEVER), 0x1C5: (10, None),
}
SHOUT_CUES = {0x15D: (2, 10), 0x15F: (2, 47)}               # the swing of the run; the second blow of the air chain
VOICE_CUE = 0xD2                                            # + place of his voice bank, up to 0xE4


def shouts(strong, act, att):
    """squares short, triangles strong, the last one of a chain strongest"""
    values = {s: (2 if follow else 3, None) for s, (_, _, _, follow, _, _) in strong.items()}
    values.update(SHOUTS)
    for s, (value, frame) in values.items():
        o = (s - 0x140) * 64
        if att[o + 0x2F] == 0xFF or att[o + 0x30] == NEVER and frame is None:
            raise ValueError('%X has no shout' % s)
        att[o + 0x2F] = value
        att[o + 0x30] = att[o + 0x30] if frame is None else frame
    for s, (place, frame) in SHOUT_CUES.items():
        r = bytes(act[s * 64:s * 64 + 64])
        cues = [c for c in dw6tables.cues(r) if c[0] != 0xFF and not 0 <= c[0] - VOICE_CUE < 19]
        if len(cues) > 3:
            raise ValueError('%X has no room for a shout' % s)
        act[s * 64:s * 64 + 64] = dw6tables.pack_cues(r, sorted(cues + [(VOICE_CUE + place, frame)], key=lambda c: c[1]))


def add_moves(tgt, src, made, act, att, slots, strong):
    """after the attacks of orochi_chain: `slots` holds their clips already, `strong` is its table of triangles"""
    own = {s for s, c in tgt.clips.items() if slots[s] != tgt.raw[s]}
    stance(tgt, src, act)
    moves(tgt, src)
    records(tgt, act, att)
    shouts(strong, act, att)
    for s, series in tgt.new.items():
        slots[s] = to_clip(tgt, series)
    LED[:] = lead(tgt, slots, own | set(tgt.new))
