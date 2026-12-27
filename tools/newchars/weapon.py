"""Weapons of Warriors Orochi 3 Ultimate with several joints and hanging parts, and of Dynasty Warriors 8, as stiff
Dynasty Warriors 6 weapons.

Library of tools/newchars.  tools/wo3u/orochi_weapon.py does the same for weapons of one joint; writer and texture are its.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', d) for d in ('wo3u', 'dw8', 'weapon', 'g1t', 'anim')]
import dw8  # noqa: E402
import dw8_moves  # noqa: E402
import dw8_outfit  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_skinned  # noqa: E402
import g1m_write  # noqa: E402
from orochi_body import Body  # noqa: E402
from orochi_weapon import convert_texture, split  # noqa: E402,F401


def parts(entry):
    """a weapon entry of Warriors Orochi 3 Ultimate: u32 count, count sizes, padding; the parts lie one behind the other"""
    n = struct.unpack_from('<I', entry)[0]
    at, out = 4 + 4 * n + 63 & ~63, []
    for size in struct.unpack_from('<%dI' % n, entry, 4):
        if size:
            out.append(entry[at:at + size])
            at += size
    return out


class Dw8Body(Body):
    """Weapons of Dynasty Warriors 8 are triangle strips, and most have no colours for their points"""

    def triangles(self, i):
        s = self.submeshes[i]
        if s[9] == 3:
            return super().triangles(i)
        return [t for t in g1m_write.strip_triangles(self.indices[s[7]][s[12]:s[12] + s[13]]) if len(set(t)) == 3]

    def field(self, i, use, *more):
        found = super().field(i, use, *more)
        return found if found is not None or use != 10 else {v: (255, 255, 255, 255) for v in super().field(i, 0)}


def bent(body, pose):
    """-> f(submesh, {vertex: (place, normal)}) of a weapon whose joints stand as in `pose`, {joint: (rotation, place)}, local"""
    old, new = g1m_skel.world(body.skeleton), {}
    for b in body.skeleton.bones:
        q, p = pose.get(b.id, (b.rot, b.pos))
        if b.parent >= 0:
            q0, p0 = new[b.parent]
            q, p = g1m_skinned.qmul(q0, q), tuple(a + c for a, c in zip(p0, g1m_skel.qrot(q0, p)))
        new[b.id] = q, p
    turns = {j: g1m_skinned.qmul(new[j][0], (*(-c for c in old[j][0][:3]), old[j][0][3])) for j in new}

    def move(i, points):
        skin, out = body.skin(i), {}
        for v, (place, normal) in points.items():
            joints = [(w, j) for j, w in skin[v] if w > 1e-4]
            total, p, n = sum(w for w, _ in joints), (0.0,) * 3, (0.0,) * 3
            for w, j in joints:
                at = g1m_skel.qrot(turns[j], tuple(a - b for a, b in zip(place, old[j][1])))
                p = tuple(a + w / total * (b + c) for a, b, c in zip(p, at, new[j][1]))
                n = tuple(a + w / total * b for a, b in zip(n, g1m_skel.qrot(turns[j], normal)))
            long = math.sqrt(sum(c * c for c in n)) or 1.0
            out[v] = p, tuple(c / long for c in n)
        return out
    return move


def geometry(model, kind=Body, pose=None):
    """[(see-through?, [(place, normal, colour, uv)], triangles)] in the rest pose of the weapon, or in `pose`"""
    body = kind(model)
    rest, out = g1m_skel.world(body.skeleton), []
    move = bent(body, pose) if pose else None
    for _, number, ids in body.groups[0][1]:
        for i in ids:
            place, normal, colour, uv = (body.field(i, use) for use in (0, 3, 10, 5))
            order = sorted(place)
            new = {v: k for k, v in enumerate(order)}
            verts, moved = [], {}
            if move:
                if number >= 0:
                    raise ValueError('a weapon with hanging parts cannot be bent')
                moved = move(i, {v: (tuple(place[v][:3]), tuple(normal[v][:3])) for v in order})
            for v in order:
                p, n = moved.get(v) or (tuple(place[v][:3]), tuple(normal[v][:3]))
                if number >= 0:                     # a hanging part, in the space of its joint
                    turned, at = rest[body.space(i)]
                    p = tuple(a + b for a, b in zip(at, g1m_skel.qrot(turned, p)))
                    n = g1m_skel.qrot(turned, n)
                verts.append((p, n, tuple(colour[v][:4]), tuple(uv[v][:2])))
            triangles = [tuple(new[v] for v in t) for t in body.triangles(i)]
            out.append((bool(body.submeshes[i][0] & 8), verts, triangles))
    return out


SPOTS = 6, 2, 3                         # joints of the source: the stick that flies, the one in the hand, the chain
STAFF = 120.0                           # half its length at rest


def staff(model):
    """A staff that grows: the source has one half (joint 1 in the middle, joint 2 at the end) and draws it twice, the second
    time turned around.  Here it is one weapon with three joints: the middle, the end in front (1) and the one behind (2)."""
    body, buffers = Body(model), []
    if [b.id for b in body.skeleton.bones] != [0, 1, 2] or abs(g1m_skel.world(body.skeleton)[2][1][0] - STAFF) > 0.01:
        raise ValueError('not a staff of two joints')
    for i in range(len(body.submeshes)):
        place, normal, colour, uv = (body.field(i, use) for use in (0, 3, 10, 5))
        skin, triangles, order = body.skin(i), body.triangles(i), sorted(place)
        new, verts, faces = {v: k for k, v in enumerate(order)}, [], []
        for half, sign in enumerate((1, -1)):                               # turned around y: x and z change their signs
            for v in order:
                (x, y, z), (a, b, c) = place[v][:3], normal[v][:3]
                out = sum(w for j, w in skin[v] if j == 2)
                far = 3 * (half + 1) if out > 1e-4 else 0
                joints = (far, 0) if out > 0.5 else (0, far)                # the larger weight first, as in stock weapons
                verts.append(((sign * x, y, sign * z), max(out, 1.0 - out), (*joints, 0, 0), (sign * a, b, sign * c),
                              tuple(colour[v][:4]), tuple(uv[v][:2])))
            faces += [tuple(new[v] + half * len(order) for v in t) for t in triangles]
        buffers.append({'verts': verts, 'idx': g1m_write.build_strip(faces), 'alpha': bool(body.submeshes[i][0] & 8),
                        'palette': [(j, j) for j in range(3)]})
    buffers.sort(key=lambda b: b['alpha'])
    ends = [0.0, STAFF, -STAFF]
    joints = [{'parent': -1 if not j else 0, 'rot': (0.0, 0.0, 0.0, 1.0), 'pos': (x, 0.0, 0.0)} for j, x in enumerate(ends)]
    flat = [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
    return g1m_write.write(g1m_skinned.build_skinned(joints, [g1m_skinned.mm1g_of(flat, (x, 0.0, 0.0)) for x in ends], buffers))


def beads(model, pose):
    """A string of beads: every joint of the source stays a joint.  pose = {joint: (rotation, place)}, local: what the weapon
    looks like when no clip plays.  The skeleton of the source has it as a circle, the hand holds it as a long loop."""
    body, buffers = Body(model), []
    parents = [b.parent for b in body.skeleton.bones]
    if [b.id for b in body.skeleton.bones] != list(range(13)) or parents != [-1, 0] + [1] * 11:
        raise ValueError('not the string of beads')
    old, new = g1m_skel.world(body.skeleton), []
    for j, parent in enumerate(parents):
        q, p = pose[j]
        if parent >= 0:
            q0, p0 = new[parent]
            q, p = g1m_skinned.qmul(q0, q), tuple(a + b for a, b in zip(p0, g1m_skel.qrot(q0, p)))
        new.append((q, p))
    for i in range(len(body.submeshes)):
        place, normal, colour, uv = (body.field(i, use) for use in (0, 3, 10, 5))
        skin, order, verts = body.skin(i), sorted(place), []
        number = {v: k for k, v in enumerate(order)}
        for v in order:
            joints = sorted(((w, j) for j, w in skin[v] if w > 1e-4), reverse=True)[:2]
            total, p, n = sum(w for w, _ in joints), (0.0,) * 3, (0.0,) * 3
            for w, j in joints:
                back = (*(-c for c in old[j][0][:3]), old[j][0][3])
                turn = g1m_skinned.qmul(new[j][0], back)
                at = g1m_skel.qrot(turn, tuple(a - b for a, b in zip(place[v][:3], old[j][1])))
                p = tuple(a + w / total * (b + c) for a, b, c in zip(p, at, new[j][1]))
                n = tuple(a + w / total * b for a, b in zip(n, g1m_skel.qrot(turn, tuple(normal[v][:3]))))
            ids = [3 * j for _, j in joints] + [0] * (2 - len(joints))
            verts.append((p, joints[0][0] / total, (*ids, 0, 0), n, tuple(colour[v][:4]), tuple(uv[v][:2])))
        faces = [tuple(number[v] for v in t) for t in body.triangles(i)]
        buffers.append({'verts': verts, 'idx': g1m_write.build_strip(faces), 'alpha': bool(body.submeshes[i][0] & 8),
                        'palette': [(j, j) for j in range(13)]})
    buffers.sort(key=lambda b: b['alpha'])
    joints = [{'parent': parents[j], 'rot': pose[j][0], 'pos': pose[j][1]} for j in range(13)]
    return g1m_write.write(g1m_skinned.build_skinned(joints, [g1m_skinned.mm1g_of(g1m_skinned.qmat(q), p) for q, p in new], buffers))


def chained(game, entry, stick, chain):
    """-> (.g1m, .g1t) of two sticks on a chain.  Joint 0 is the stick that flies, 1 the one in the hand, 2 the chain; stick, chain:
    their (rotation, place) in the space of the first one when no clip plays (Host.free_end).  Tassels hang still"""
    model, page = dw8.parts(game.entry(entry))[:2]
    body, buffers = Dw8Body(model), []
    old = g1m_skel.world(body.skeleton)
    above = {b.id: b.parent for b in body.skeleton.bones}

    def owner(j):
        while j not in SPOTS:
            j = above[j]
        return SPOTS.index(j)
    new = [((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0)), stick, chain]
    turns = [g1m_skinned.qmul(q, (*(-c for c in old[j][0][:3]), old[j][0][3])) for (q, _), j in zip(new, SPOTS)]
    for _, number, ids in body.groups[0][1]:
        for i in ids:
            place, normal, colour, uv = (body.field(i, use) for use in (0, 3, 10, 5))
            skin, order, verts = body.skin(i) if number < 0 else {}, sorted(place), []
            for v in order:
                p, n = tuple(place[v][:3]), tuple(normal[v][:3])
                if number >= 0:                     # a hanging part, in the space of its joint
                    k, (q, o) = owner(body.space(i)), old[body.space(i)]
                    p, n = tuple(a + b for a, b in zip(o, g1m_skel.qrot(q, p))), g1m_skel.qrot(q, n)
                else:
                    k = owner(max((w, j) for j, w in skin[v])[1])
                at = g1m_skel.qrot(turns[k], tuple(a - b for a, b in zip(p, old[SPOTS[k]][1])))
                verts.append((tuple(a + b for a, b in zip(at, new[k][1])), 1.0, (3 * k, 0, 0, 0), g1m_skel.qrot(turns[k], n),
                              tuple(colour[v][:4]), tuple(uv[v][:2])))
            numbers = {v: k for k, v in enumerate(order)}
            faces = [tuple(numbers[v] for v in t) for t in body.triangles(i)]
            buffers.append({'verts': verts, 'idx': g1m_write.build_strip(faces), 'alpha': bool(body.submeshes[i][0] & 8),
                            'palette': [(j, j) for j in range(3)]})
    buffers.sort(key=lambda b: b['alpha'])
    joints = [{'parent': -1 if not j else 0, 'rot': q, 'pos': p} for j, (q, p) in enumerate(new)]
    return (g1m_write.write(g1m_skinned.build_skinned(
        joints, [g1m_skinned.mm1g_of(g1m_skinned.qmat(q), p) for q, p in new], buffers)), dw8_outfit.texture(page))


def dw8_pose(game, entry, clip, frame=0):
    """{joint: (rotation, place)}: the weapon model as the clip of its own joints (dw8_moves.Clip) has it"""
    out = {}
    for b in Dw8Body(dw8.parts(game.entry(entry))[0]).skeleton.bones:
        turn, place = clip.value(b.id, dw8_moves.TURN, frame), clip.value(b.id, dw8_moves.PLACE, frame)
        out[b.id] = dw8_moves.quaternion(turn) if turn else b.rot, place or b.pos
    return out


def from_dw8(game, entry, angle=0, pose=None, size=1.0):
    """-> (.g1m, .g1t) of a weapon model of Dynasty Warriors 8: docs/re/new_characters.md 10.  angle: turned around y, in degrees;
    pose: how its own joints stand, see dw8_pose(); size: so much larger"""
    model, page = dw8.parts(game.entry(entry))[:2]
    zero = 0.0, 0.0, 0.0
    return convert(model, (angle, zero, zero, size) if angle or size != 1.0 else None, Dw8Body, pose), dw8_outfit.texture(page)


OPEN, NEARER = 26, 1.35                 # degrees between each of two sticks on a chain and the level; larger than a long weapon


def spread(model):
    """Two sticks on a chain (chained()) as a picture shows them, open, instead of folded: a function (joint, place or None, normal)"""
    skeleton, binds = g1m_write.chunk(model, 'SM1G')['joints'], g1m_write.chunk(model, 'MM1G')
    if len(skeleton) != 3:
        return None
    free, stick, chain = g1m_skinned.world_binds_pc(skeleton)
    begin = g1m_skinned.mm1g_apply(binds[1], chain[1])                  # the chain begins here on the stick in the hand
    long = math.dist(free[1], chain[1])
    c, s = math.cos(math.radians(OPEN)), math.sin(math.radians(OPEN))
    new = [((c, -s), (long, 0, 0)), ((c, s), (0, 0, 0)), ((1, 0), (0, 0, 0))]

    def moved(j, p, n):
        (a, b), at = new[j]
        m = binds[j]
        p = [v - (begin[i] if j == 1 else 0) for i, v in enumerate(g1m_skinned.mm1g_apply(m, p))]
        n = [sum(n[k] * m[4 * k + i] for k in range(3)) for i in range(3)]
        return (tuple(NEARER * v for v in (p[0] * a - p[1] * b + at[0], p[0] * b + p[1] * a, p[2])), (n[0] * a - n[1] * b, n[0] * b + n[1] * a, n[2]))
    return moved


def stiff(model):
    """like geometry(), of a weapon that convert() or chained() wrote"""
    model = g1m_write.parse(model)
    s, out = g1m_write.sections(model), []
    show = spread(model) or (lambda j, p, n: (p, n))
    for x in s[0x10008]:
        verts = [(*show(v.get((2, 0), (0,))[0] // 3, v[0, 0][:3], v[3, 0][:3]), None, v[5, 0][:2])
                 for v in g1m_write.decode_vertices(s[0x10004][x[1]], s[0x10005][x[1]])]
        out.append((None, verts, g1m_write.strip_triangles(s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]])))
    return out


WEAPON_FILE = struct.Struct('<4s3I6f32s32s32s32s')
# LEFT: the same model in both hands.  BOW: the model in the left hand, the arrow of the game in the right one.  PAIR: another
# model in the right hand, weapon2 and so on
LEFT, TWO_ENDS, FANS, BOW, PAIR = 1, 2, 4, 8, 16


def weapon_file(box, names, flags=0, style=1, second=None):
    """weapon.bin of a kit: what the DLL needs to know about another weapon than that of its table (slot42_weapons.h).
    second: the box of the model in the right hand, for PAIR"""
    names = [n.encode('ascii') for n in names]
    if len(names) != 4 or any(not 0 < len(n) < 32 for n in names):
        raise ValueError('four names of 1 to 31 letters')
    if bool(flags & PAIR) != bool(second):
        raise ValueError('a second box belongs to a pair of two models')
    return WEAPON_FILE.pack(b'DW6W', 1, flags, style, *box, *names) + (struct.pack('<6f', *second) if second else b'')


def convert(model, grip=None, kind=Body, pose=None):
    """grip = (turn around y in degrees, point of the source, its place in DW6, scale): another way to hold it"""
    parts = sorted(geometry(model, kind, pose), key=lambda p: p[0])
    if grip:
        angle, old, new, scale = grip
        half = math.radians(angle) / 2
        q = 0, math.sin(half), 0, math.cos(half)
        move = lambda p: tuple(b + scale * v for b, v in  # noqa: E731
                               zip(new, g1m_skel.qrot(q, tuple(a - o for a, o in zip(p, old)))))
        parts = [(see, [(move(p), g1m_skel.qrot(q, n), c, uv) for p, n, c, uv in verts], t) for see, verts, t in parts]
    data = g1m_write.write(g1m_write.build_rigid(
        [{'verts': v, 'idx': g1m_write.build_strip(t), 'alpha': see} for see, v, t in parts]))
    back = g1m_write.sections(g1m_write.parse(data))
    turn = lambda t: min(t, t[1:] + t[:1], t[2:] + t[:2])  # noqa: E731
    for (_, _, triangles), strip in zip(parts, back[0x10007]):
        if sorted(map(turn, triangles)) != sorted(map(turn, g1m_write.strip_triangles(strip['idx']))):
            raise ValueError('the strip has other triangles than the list')
    return data
