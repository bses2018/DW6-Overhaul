#!/usr/bin/env python3
"""The poses of the transformation in battle ([Content] transform = 3; docs/re/more_outfits.md 13.13).

    python -I tools/anim/transform_poses.py <stock body .g1m> <out .inc>      writes src/game/transform_poses.inc

All of it is our own: the officer crouches and gathers his strength, then throws the arms open. A pose is given as
directions of the arms, turns of chest and head and a bend of the knees; this makes turns of joints of it. The rest pose
of the skeleton is the same in every officer (of the body file only that is read), so one table does for all.
src/game/transform_clip.cpp puts the poses on the stance of the motion set that the officer has.
"""
import math
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g1m_skel  # noqa: E402
from g1m_skel import qmul, qrot  # noqa: E402

JOINTS = (20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40)   # chest, neck, head, shoulders, upper arms, forearms, hands
ARMS = ((23, 25, 31, 39, -1), (24, 26, 32, 40, 1))      # right, left; the arms of the rest pose point to the sides
LEGS = ((5, 11), (6, 12))                               # thigh, shin

# chest and head: degrees forward. upper, fore: where upper arm and forearm of the right arm point (x: his left, y: up,
# z: ahead), the left arm is the mirror. dip: how far the hips go down, in lengths of a thigh.
GATHER = dict(chest=30, head=24, upper=(-.55, -.72, .42), fore=(.80, .28, .52), dip=.20)
DEEP = dict(chest=38, head=30, upper=(-.48, -.74, .46), fore=(.84, .20, .50), dip=.27)
BURST = dict(chest=-20, head=-22, upper=(-.86, -.36, -.36), fore=(-.93, -.20, .30), dip=.02)
OPEN = dict(chest=-13, head=-14, upper=(-.82, -.50, -.28), fore=(-.86, -.38, .33), dip=.05)
# (frame of 60 a second, pose or None for the stance, sudden: fast from the pose before)
KEYS = ((0, None, 0), (18, GATHER, 0), (32, DEEP, 0), (39, BURST, 1), (48, OPEN, 0), (66, OPEN, 0), (90, None, 0))


def inv(q):
    return (-q[0], -q[1], -q[2], q[3])


def norm(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def forward(degrees):
    a = math.radians(degrees) / 2
    return (math.sin(a), 0, 0, math.cos(a))


def arc(a, b):
    """the shortest turn from direction a to direction b"""
    a, b = norm(a), norm(b)
    return norm((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0],
                 1 + sum(x * y for x, y in zip(a, b))))


def turns(pose, rest, world):
    """{joint: turn from its parent}; the chest's as the officer's own axes have it, for his hips are the stance's"""
    out = {20: qmul(forward(pose['chest']), world[20])}
    for joint, parent, share in ((21, 20, .4), (22, 21, .6)):
        out[joint] = qmul(inv(world[parent]), qmul(forward(pose['head'] * share), world[joint]))
    for shoulder, upper, fore, hand, side in ARMS:
        a, b = pose['upper'], pose['fore']
        if side > 0:  # the left forearm goes over the right one
            a, b = (-a[0], a[1], a[2]), norm((-b[0], b[1] + .16, b[2] + .12))
        swing = arc((side, 0, 0), a)
        u = qmul(swing, world[upper])
        f = qmul(arc(a, b), qmul(swing, world[fore]))  # by the shortest way, so the elbow does not twist
        out.update({shoulder: rest[shoulder], upper: qmul(inv(world[shoulder]), u), fore: qmul(inv(u), f), hand: rest[hand]})
    return out


def main(a):
    if len(a) != 3:
        print(__doc__)
        return 2
    with open(a[1], 'rb') as f:
        skeleton = g1m_skel.parse(f.read())[0]
    rest = [b.rot for b in skeleton.bones]
    world = [w[0] for w in g1m_skel.world(skeleton)]
    row = lambda v: '{' + ', '.join('%.6ff' % (c + 0.0) for c in v) + '}'
    out = ['// Written by tools/anim/transform_poses.py: do not edit. Our own animation, no data of a game.\n',
           'constexpr int kPosed[] = {%s};\n' % ', '.join(map(str, JOINTS)),
           '// the way to the next joint, in the axes of right thigh, right shin, left thigh, left shin\n',
           'constexpr float kAlong[2][2][3] = {%s};\n' % ', '.join(
               '{%s}' % ', '.join(row(qrot(inv(world[j]), (0, -1, 0))) for j in leg) for leg in LEGS),
           '// the axis of the knee, in the axes of the thigh\n',
           'constexpr float kKnee[2][3] = {%s};\n' % ', '.join(row(qrot(inv(world[t]), (1, 0, 0))) for t, _ in LEGS),
           'constexpr Key kKeys[] = {\n']
    for frame, pose, sudden in KEYS:
        t = turns(pose, rest, world) if pose else {}
        out.append('    {%d, %s, %s, %.2ff,\n     {%s}},\n' % (
            frame, 'true' if pose else 'false', 'true' if sudden else 'false', pose['dip'] if pose else 0,
            ',\n      '.join(row(norm(t[j])) for j in JOINTS) if pose else ''))
    with open(a[2], 'w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(out) + '};\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
