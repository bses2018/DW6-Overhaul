"""Longer steps for attacks whose source hardly walks: the officers of Dynasty Warriors 6 go about 4 units a frame while they
strike, some weapons of Dynasty Warriors 8 less than 2.  Library of tools/newchars; docs/re/moveset_sets.md, section 3.

The way that is missing is added to the hips, evenly from the start to the cut.  Each foot stays where it is on the ground
and takes that way in steps, one foot after the other, when it has the most to do in the source anyway.  At the cut everything is as
in the source again, only further ahead, so whatever follows fits as before.  Squares: up to the cut; triangles that stay on
the ground: up to the end of the last hit.

`most` is for the opposite: a source that dashes with every square.  What is too far is taken away in the same steps, so no
foot slides back over the ground.
"""
import math

from orochi_chain import add, qinv, qmul, reach, smooth, unit
from retarget import LEGS

STEP = 72                       # units that one pair of steps can add
LONG_STEP = 150                 # the same for a table's `far`: a lunge, not a walk
PAIR = 14                       # frames that a pair of steps needs
SMALL = 6                       # not worth a step
LIFT, HIGH = 0.13, 10           # height of a step: share of its length, at most
STRETCH, SINK = 0.985, 14       # how far a leg may be stretched; how deep the hips may go for that
EASE = 0.2                      # of the time: to get going and to stop


AIR, LEAST = 6, 0.35             # toes this high are off the ground; how much of its way a flight keeps at least


def shorten(host, series, until, goal):
    """A run and a leap that go too far: `goal` units up to the frame `until`.  The flight becomes shorter first, for there no foot
    slides; what is still too much is taken from the ground, evenly"""
    until = min(until, len(series) - 1)
    worlds = [host.rig.world(p) for p in series]
    low = [min(w[leg[3]][1][1] for leg in LEGS) for w in worlds]
    base = min(low)
    flies = [1.0 if min(a, b) > base + AIR else 0.0 for a, b in zip(low, low[1:])]
    flies = [sum(flies[max(f - 1, 0):f + 2]) / len(flies[max(f - 1, 0):f + 2]) for f in range(len(flies))]       # no jerk
    z = [p[1][1][2] for p in series]
    ways = [b - a for a, b in zip(z, z[1:])]
    air, all_ = sum(v * f for v, f in zip(ways[:until], flies)), z[until] - z[0]
    if all_ <= goal:
        return
    share = max(LEAST, 1 - (all_ - goal) / air) if air > 0 else 1.0
    rest = goal / (all_ - air * (1 - share))
    at = z[0]
    for p, v, f in zip(series[1:], ways, flies):
        at += v * (1 - f * (1 - share)) * rest
        p[1] = p[1][0], (p[1][1][0], p[1][1][1], at)


def stays(host, series, until):
    """a triangle attack that neither leaps nor goes back: only then longer steps suit it"""
    worlds = [host.rig.world(p) for p in series[:until + 1]]
    lowest = [min(w[leg[3]][1][1] for leg in LEGS) for w in worlds]
    z = [w[1][1][2] for w in worlds]
    return max(lowest) < min(lowest) + 8 and z[-1] - z[0] > -20


def speed_up(t):
    """0 to 1: even speed, a soft start and a soft end"""
    t, e = min(max(t, 0.0), 1.0), EASE
    if t < e:
        return t * t / (2 * e * (1 - e))
    if t > 1 - e:
        return 1 - (1 - t) ** 2 / (2 * e * (1 - e))
    return (t - e / 2) / (1 - e)


def busy(path):
    """how much a foot moves by itself in each frame, 0 to 1: then a step is not seen"""
    low = min(p[1] for p in path)
    return [min(1.0, math.dist(path[f - 1][::2], path[f][::2]) / 4 + max(path[f][1] - low - 3, 0) / 10) if f else 0.0
            for f in range(len(path))]


def plan(paths, cut, pairs):
    """-> (which foot goes first, [first and last frame of every step])"""
    work, best = [busy(p) for p in paths], None
    n = 2 * pairs
    for first in (0, 1):
        for shift in (-0.12, 0.0, 0.12):
            marks = [1 + (cut - 2) * min(max((k + (shift if k % 2 else 0)) / n, 0), 1) for k in range(n + 1)]
            windows = [(round(a), round(b)) for a, b in zip(marks, marks[1:])]
            score = 0.0
            for k, (a, b) in enumerate(windows):
                foot = (first + k) % 2
                # its own way in the source belongs into the step; the other foot carries her meanwhile
                score += sum(work[foot][a:b + 1]) - sum(work[1 - foot][a:b + 1])
            if best is None or score > best[0] + 1e-6:
                best = score, first, windows
    return best[1:]


def lengthen(host, series, cut, rate, most=None, step=STEP):
    """series: poses of an attack that goes along z; rate, most: at least and at most so many units a frame up to the cut
    -> units added"""
    cut = min(cut, len(series) - 1)
    go = series[cut][1][1][2] - series[0][1][1][2]
    more = rate * cut - go
    pairs = min(max(1, math.ceil(more / step)), max(1, cut // PAIR))
    more = min(more, step * pairs)
    if most and go > most * cut:
        more, pairs = go - most * cut, max(1, cut // PAIR)
    else:
        most = None
    if more < SMALL:
        return 0.0
    rig = host.rig
    worlds = [rig.world(p) for p in series]
    paths = [[w[leg[2]][1] for w in worlds] for leg in LEGS]
    first, windows = plan(paths, cut, pairs)
    way = [more * speed_up((f - 1) / (cut - 2)) for f in range(cut + 1)]
    ahead, lift = [], []                                    # of each foot, in each frame
    for foot in (0, 1):
        mine = [w for k, w in enumerate(windows) if (first + k) % 2 == foot]
        a, up, at, low = [0.0] * (cut + 1), [0.0] * (cut + 1), 0.0, min(p[1] for p in paths[foot])
        for k, (start, end) in enumerate(mine):
            goal = more if k == len(mine) - 1 else min(more, way[end] + more / (4 * pairs))
            for f in range(start, cut + 1):
                t = min((f - start) / (end - start), 1.0)
                a[f] = at + (goal - at) * smooth(t)
                want = min((goal - at) * LIFT, HIGH) * math.sin(math.pi * t)
                up[f] = 0.0 if most else max(0.0, want - max(paths[foot][f][1] - low, 0))
            at = goal
        ahead.append([-v for v in a] if most else a)
        lift.append(up)
    if most:                                                # the hips go as in the source, only less far
        way = [-more * min(max((p[1][1][2] - series[0][1][1][2]) / go, 0.0), 1.0) for p in series[:cut + 1]]
        more = -more
    goals, sink = [], [0.0] * (cut + 1)
    for f in range(cut + 1):
        w, row = worlds[f], []
        for (hip, knee, ankle, _), a, up in zip(LEGS, ahead, lift):
            h, k, c = (w[j][1] for j in (hip, knee, ankle))
            goal = c[0], c[1] + up[f], c[2] + a[f]
            row.append(goal)
            long = max((math.dist(h, k) + math.dist(k, c)) * STRETCH, math.dist(h, c))
            flat = math.hypot(goal[0] - h[0], goal[2] - h[2] - way[f])
            sink[f] = max(sink[f], h[1] - goal[1] - math.sqrt(max(long * long - flat * flat, 0)))
        goals.append(row)
    wide = [max(sink[max(f - 2, 0):f + 3]) for f in range(cut + 1)]
    soft = [min(sum(wide[max(f - 2, 0):f + 3]) / len(wide[max(f - 2, 0):f + 3]), SINK) * smooth(f / 3) * smooth((cut - f) / 3)
            for f in range(cut + 1)]
    for f, p in enumerate(series):
        if f > cut:
            p[1] = p[1][0], add(p[1][1], (0, 0, more))
            continue
        if not f:
            continue
        p[1] = p[1][0], add(p[1][1], (0, -soft[f], way[f]))
        w = rig.world(p)
        for (hip, knee, ankle, _), goal in zip(LEGS, goals[f]):
            reach(w, hip, knee, ankle, goal)
            for j in (hip, knee, ankle):
                p[j] = unit(qmul(qinv(w[rig.parent[j]][0]), w[j][0])), p[j][1]
        host.legs(p)
    return more
