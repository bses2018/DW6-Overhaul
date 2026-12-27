"""Hair of a DW8 costume that must stay stiff: finds the shape and the weights with which it hangs well in DW6's moves.

DW6 turns the head by up to 80 degrees against the chest in the fighting stance.  Hair that keeps DW8's rest shape and
goes over from the head to the chest then sinks into the back, or stands off.  So the hair is hung up in some frames of
the officer's own moves: from its root straight down, tilted outwards until it is clear of the body.  Then the one rest
shape and the weights on head, neck and chest that come closest to all of these are taken.  The standing pose counts
most.  This is the cheap way; hair that moves needs the game's own strings (docs/re/import_dw8_outfits.md, section 18).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', x) for x in ('anim', 'moveset')]
import g1a  # noqa: E402
import g1m_skel  # noqa: E402
import renbu_chain  # noqa: E402

HEAD, NECK, CHEST, WAIST = 22, 21, 20, 3
BONES = (HEAD, NECK, CHEST)
# (action, share of its length, weight): stance, run, then attacks and the rest pose with little weight
FRAMES = [(0x000, .1, 4), (0x000, .5, 4), (0x000, .85, 4), (0x007, .2, 2), (0x007, .7, 2), (0x140, .5, .5), (0x142, .5, .5),
          (0x144, .4, .5), (0x148, .5, .5), (None, 0, .5)]
MARGIN, STEP, BEND = 1.5, math.radians(5), math.radians(50)
ASIDE = 1.0                                 # the hair falls between the back of the head (0) and the middle of the back
REACH = 25.0                                # how far outside a plate or collar still counts as covering the hair


def add(a, b, f=1.0):
    return tuple(x + f * y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def unit(v):
    n = math.sqrt(dot(v, v)) or 1.0
    return tuple(x / n for x in v)


def back(q):
    return -q[0], -q[1], -q[2], q[3]


def between(a, b):
    """The smallest turn from direction a to direction b."""
    w = 1.0 + dot(a, b)
    if w < 1e-6:
        return 0.0, 1.0, 0.0, 0.0
    q = cross(a, b) + (w,)
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)


def posed(skeleton, sample):
    """[(turn, place)] of the 128 joints for a sampled clip, as the game builds them."""
    out = []
    for b in skeleton.bones[:128]:
        t = sample.get(b.id)
        r = unit4(t.rot) if t and t.rot else unit4(b.rot)
        p = t.pos if t and t.pos and b.id >= 1 else b.pos
        if b.parent >= 0:
            pr, pp = out[b.parent]
            r, p = unit4(g1m_skel.qmul(pr, r)), add(pp, g1m_skel.qrot(pr, p))
        out.append((r, tuple(p)))
    return out


def unit4(q):
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)


class Pose:
    def __init__(self, places, rest, body, low):
        self.move = []
        for (r, p), (r0, p0) in zip(places, rest):
            q = g1m_skel.qmul(r, back(r0))
            self.move.append((q, add(p, g1m_skel.qrot(q, p0), -1)))
        self.axis = [places[j][1] for j in (WAIST, CHEST, NECK, HEAD)]
        rows = {j: [g1m_skel.qrot(q, e) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))] + [t]
                for j, (q, t) in enumerate(self.move)}
        self.triangles = []
        for vertices, triangles in body:
            at = {}
            for v, (p, skin) in vertices.items():
                at[v] = tuple(sum(w * (p[0] * rows[j][0][k] + p[1] * rows[j][1][k] + p[2] * rows[j][2][k] + rows[j][3][k])
                                  for j, w in skin) for k in range(3))
            for t in triangles:
                a, b, c = (at[v] for v in t)
                if max(a[1], b[1], c[1]) > low:
                    self.triangles.append((a, add(b, a, -1), add(c, a, -1)))

    def near(self, p, r):
        """Only the triangles that a point within r of p can meet."""
        axis = [min(a[k] for a in self.axis) for k in range(3)], [max(a[k] for a in self.axis) for k in range(3)]
        low, high = [min(x - r, a) for x, a in zip(p, axis[0])], [max(x + r, a) for x, a in zip(p, axis[1])]
        out = []
        for a, e, f in self.triangles:
            if all(a[k] + max(0, e[k], f[k]) >= low[k] and a[k] + min(0, e[k], f[k]) <= high[k] for k in range(3)):
                out.append((a, e, f))
        return out

    def outward(self, p):
        """(distance, direction) of p from the line waist - chest - neck - head."""
        best = None
        for a, b in zip(self.axis, self.axis[1:]):
            d = add(b, a, -1)
            c = add(a, d, max(0.0, min(1.0, dot(add(p, a, -1), d) / dot(d, d))))
            if best is None or math.dist(c, p) < best[0]:
                best = math.dist(c, p), unit(add(p, c, -1))
        return best


def clear(p, pose, triangles, margin):
    """Is p outside the body, with nothing over it?"""
    far, d = pose.outward(p)
    for a, e, f in triangles:
        px = d[1] * f[2] - d[2] * f[1], d[2] * f[0] - d[0] * f[2], d[0] * f[1] - d[1] * f[0]
        det = dot(e, px)
        if abs(det) < 1e-9:
            continue
        t = add(p, a, -1)
        u = dot(t, px) / det
        if 0 <= u <= 1:
            q = cross(t, e)
            v = dot(d, q) / det
            if v >= 0 and u + v <= 1 and -min(margin, far) < dot(f, q) / det < REACH:
                return False
    return True


def drape(pose, spine, width):
    """The spine (points in DW6's rest pose) hung up in a pose -> [(turn against rest, place)] of its points."""
    turn, at = pose.move[HEAD]
    root = add(g1m_skel.qrot(turn, spine[0]), at)
    triangles = pose.near(root, sum(math.dist(a, b) for a, b in zip(spine, spine[1:])) + 5)
    ways, places, last = [unit(add(b, a, -1)) for a, b in zip(spine, spine[1:])], [root], None
    turns = []
    for way, a, b in zip(ways, spine, spine[1:]):
        ahead, length, p = g1m_skel.qrot(turn, way), math.dist(a, b), places[-1]
        last = last or ahead
        side = unit(cross(last, (0, 1, 0))) if width else (0, 0, 0)
        out, spin = pose.outward(p)[1], g1m_skel.qrot(pose.move[CHEST][0], (0, 0, -1))
        out = add(unit((out[0], 0.0, out[2])), unit((spin[0], 0.0, spin[2])), ASIDE)
        out = unit(out) if math.hypot(*out) > .3 else unit((spin[0], 0.0, spin[2]))
        best = None
        for k in range(29):
            d = add((0, -math.cos(k * STEP), 0), out, math.sin(k * STEP))
            bend = max(0.0, math.acos(max(-1.0, min(1.0, dot(d, last)))) - BEND)
            free = bend == 0 and all(clear(add(add(p, d, length * s), side, w), pose, triangles, MARGIN)
                                     for s in (.5, 1) for w in ((-width, 0, width) if width else (0,)))
            if free:
                best = (0, 0), d
                break
            if best is None or (bend, -k) < best[0]:
                best = (bend, -k), d
        last = best[1]
        turns.append(g1m_skel.qmul(between(ahead, last), turn))
        places.append(add(p, last, length))
    full = [turns[0]] + [unit4([x + y * (1 if sum(p * q for p, q in zip(a, b)) > 0 else -1) for x, y in zip(a, b)])
                         for a, b in zip(turns, turns[1:])] + [turns[-1]]
    full[0] = turn                          # the root stays joined to the head
    return list(zip(full, places))


def along(spine, p):
    """Where a vertex sits on the spine: (point number, share of the way to the next one)."""
    best = None
    for i, (a, b) in enumerate(zip(spine, spine[1:])):
        d = add(b, a, -1)
        t = max(0.0, min(1.0, dot(add(p, a, -1), d) / dot(d, d)))
        far = math.dist(add(a, d, t), p)
        if best is None or far < best[0] - 1e-6:
            best = far, i, t
    return best[1:]


def solve(rows, right):
    """3 x 3 equations, by Cramer."""
    a, b, c = rows
    det = dot(a, cross(b, c))
    columns = list(zip(*rows))
    out = []
    for k in range(3):
        m = list(columns)
        m[k] = right
        out.append(dot(m[0], cross(m[1], m[2])) / det)
    return tuple(out)


def fit(points, frames, weights):
    """The rest place that comes closest to `points` (one per frame) with these bone weights -> (error, place)."""
    left, right, all_ = [[0.0] * 3 for _ in range(3)], [0.0] * 3, []
    for (pose, much), goal in zip(frames, points):
        m, t = [[0.0] * 3 for _ in range(3)], [0.0] * 3
        for bone, w in zip(BONES, weights):
            if w:
                q, shift = pose.matrix[bone]
                for r in range(3):
                    t[r] += w * shift[r]
                    for c in range(3):
                        m[r][c] += w * q[r][c]
        all_.append((m, t))
        for r in range(3):
            g = goal[r] - t[r]
            for c in range(3):
                right[c] += much * m[r][c] * g
                for k in range(3):
                    left[c][k] += much * m[r][c] * m[r][k]
    for k in range(3):
        left[k][k] += 1e-6
    p = solve(left, right)
    error = 0.0
    for (_, much), goal, (m, t) in zip(frames, points, all_):
        error += much * sum((dot(m[r], p) + t[r] - goal[r]) ** 2 for r in range(3))
    return error, p


MIX = [(h / 8, (8 - h - c) / 8, c / 8) for h in range(9) for c in range(9 - h)]


def settle(skeleton, motion, hair, body):
    """hair: [(spine points, {vertex: (place, normal, uv, skin)})], root first; body: [(vertices, triangles)] of
    everything else.  All in DW6's rest pose.  Changes the hair's vertices."""
    moves, rest = renbu_chain.Set(motion), g1m_skel.world(skeleton)
    body = [({v: (a[0], a[3]) for v, a in vertices.items()}, triangles) for vertices, triangles in body]
    frames = []
    for action, share, much in FRAMES:
        clip = moves.clip[moves.anim(action)] if action is not None else None
        places = posed(skeleton, g1a.sample(clip, share * clip.fduration)) if clip else rest
        pose = Pose(places, rest, body, places[CHEST][1][1] - 60)
        pose.matrix = {j: (list(zip(*(g1m_skel.qrot(pose.move[j][0], e) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))))),
                           pose.move[j][1]) for j in BONES}
        frames.append((pose, much))
    for spine, vertices in hair:
        where = {v: along(spine, a[0]) for v, a in vertices.items()}
        width = 0.7 * max(abs(a[0][0] - spine[0][0]) for a in vertices.values())
        width = width if width > 3 else 0.0
        hung = [drape(pose, spine, width) for pose, _ in frames]
        skins, floor = [], (1.0, 0.0, 0.0)
        for i, point in enumerate(spine):   # weights for each point of the spine, from the head downwards
            goals = [[add(h[i][1], g1m_skel.qrot(h[i][0], e)) for h in hung]
                     for e in ((0, 0, 0), (width or 2, 0, 0), (0, 0, 2))]
            choice = [m for m in MIX if m[0] <= floor[0] and m[2] >= floor[2] and floor[0] - m[0] <= .5] if i else [floor]
            floor = min(choice, key=lambda m: sum(fit(g, frames, m)[0] for g in goals))
            skins.append(floor)
        for v, (p, n, uv, _) in vertices.items():
            i, t = where[v]
            goals = []
            for h in hung:
                two = [add(h[k][1], g1m_skel.qrot(h[k][0], add(p, spine[k], -1))) for k in (i, i + 1)]
                goals.append(add(tuple((1 - t) * x for x in two[0]), two[1], t))
            skin = tuple((1 - t) * x + t * y for x, y in zip(skins[i], skins[i + 1]))
            _, place = fit(goals, frames, skin)
            q = hung[1][i + (t > .5)][0]    # the normal is right in the stance
            bone = frames[1][0].move[BONES[skin.index(max(skin))]][0]
            n = g1m_skel.qrot(back(bone), g1m_skel.qrot(q, n))
            vertices[v] = place, unit(n), uv, sorted(((j, w) for j, w in zip(BONES, skin) if w > 1e-3), key=lambda x: -x[1])
        yield skins
