"""A costume of Dynasty Warriors 8 as an extra outfit for Dynasty Warriors 6: writes body.g1m and texture.g1t.

  python -I tools/dw8/dw8_outfit.py make <DW8 game folder> <costume> <DW6 body .g1m> <out folder> [--metal N]
                                       [--second <costume>] [--hair <DW6 motion .bin>] [--moving <parts>]
                                       [--settings <letters>] [--points N] [--head UNITS]
  python -I tools/dw8/dw8_outfit.py all <DW8 game folder> <folder with DW6 bodies> <out folder> [--looks 3,4,5,6,7]
                                       [--officers 0,1,...] [--jobs N]
  python -I tools/dw8/dw8_outfit.py check <DW6 body .g1m> <out folder>
  <costume> = base:<archive entry> or dlc:<file number> (dw8.py list).  <DW6 body .g1m> = the officer's own stock body.

Both sources are the player's own files; what this writes is game data and must never be committed.

The body keeps the DW6 officer's skeleton and rest pose; the DW8 mesh is moved onto it ("way B" of
docs/re/import_dw8_outfits.md, section 3.3).  So hands, weapon grips and every move are the stock ones.
Cloth and hair strings are written as ordinary parts, stiff: no cloth and no collision chunk, as in the
stock bodies of Xiahou Yuan and Guan Ping.  --metal brightens the glossy parts of the page: 0 = as in DW8,
0.5 = default, 0.9 = as light as stock Zhao Yun.
Pages that are light already need less (Zhao Yun's DW7 look: 0.2).
--hair takes the officer's own motion file and gives stiff hair a shape that hangs down in the game's stance
(hair_rest.py); without it the hair keeps DW8's rest shape.
--moving makes loose parts move with the game's own code (moving.py).  <parts> = all, or the numbers of the mesh groups: 0,1,... strings, 10000,10001,... cloths.
--settings has one letter for each moving cloth, or one for all: u = usual, those of moving.CLOTHS; f = firm, moving.FIRM;
h = HEAVY, long hair; s = those of the stock body's cloth on the same joint, where there is one.  Without it SETTINGS decides.
--points N: larger nets get fewer points until all cloths have about N together.  118 = the most a stock body has.
--head UNITS: how far the head goes up (all takes the officer's own number, HEAD_UP).
--metal auto takes the largest value up to 0.5 that does not turn much more of the surface near white.
all makes every look this copy of DW8 has: <out folder>/<officer>/<outfit number>/, 3 = DW3, 4 = DW4, 5 = DW5, 6 = DW7, 7 = DW8,
the same files as make with --moving all --points 118 --metal auto.  It prints a line for each finished look, "n/of all ...";
a look that fails does not stop the others (exit code 1).  --jobs: processes, normally half of the CPU's threads.
--second adds texture2.g1t, the page of a recolour that has the same model; --metal 0.2,0.5 gives each page its own.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('anim', 'weapon', 'g1t')]
import dw8  # noqa: E402
import dw8_body  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import moving  # noqa: E402

BASE_JOINTS, MAX_PALETTE, NO_JOINT = 128, 32, 0xFFFF
HEAD, NECK, CHEST, HIP, FEET = 22, 21, 20, 2, (15, 16, 17, 18)
# How far the head of an officer goes up, so that his face lies where it is in his DW6 body: the whole face laid on the stock
# one (0.3 units apart on average).  90 to 100 % of its points are the same in all his looks, and Warriors Orochi 3 needs the
# same numbers (tools/wo3u/wo3u_outfit.py)
HEAD_UP = {0: 4.3, 1: 3.0, 2: 2.3, 3: 2.5, 4: 2.5, 5: 3.3, 6: 3.2, 7: 1.1, 8: 2.5, 9: 4.8, 10: 1.3, 11: 3.3, 12: 1.2, 13: 2.3,
           14: 2.3, 15: 0.9, 16: 2.5, 17: 4.0, 18: 2.3, 19: 2.5, 20: 2.3, 21: 6.0, 22: 2.3, 23: 2.5, 24: 2.5, 25: 3.0, 26: 2.5,
           27: 2.3, 28: 1.8, 29: 2.3, 30: 2.4, 31: 2.6, 32: -0.5, 33: 4.2, 34: 3.0, 35: 4.7, 36: 3.1, 37: 2.5, 38: 1.7, 39: 1.5,
           40: 2.6}
# Without a number of his own:
IN_SKULL = 0.016                            # how much lower DW6's head joint is in the skull than DW8's, of its height
ROOT = 0, 1
MAX_STRINGS = 15                            # each is a layer of the skeleton; the loader takes 16 with the body's own
OPAQUE, ALPHA = 0x35, 0x3D                  # first word of a submesh; bit 3 = drawn in the pass with see-through parts

# DW6 joint <- DW8 joint without a twin of its own
HELPERS = {0: 1, 83: 2, 27: 40, 28: 39, 84: 28, 89: 27, 85: 34, 90: 33, 86: 32, 91: 31, 87: 12, 92: 11, 88: 6, 93: 5,
           94: 92, 95: 91,                  # shoulder plates: DW6's moves carry 91 and 92 for the officer's own plates
           81: CHEST, 82: CHEST, **dict.fromkeys(range(59, 81), HEAD), **dict.fromkeys(range(96, 102), CHEST),
           **dict.fromkeys(range(102, 110), HIP)}
# The arm and shoulder joints of HELPERS and BODY -> the shoulder they must hang from, x < 0 first
SIDES = {**dict.fromkeys((25, 27, 31, 33, 39, 91), 23), **dict.fromkeys((26, 28, 32, 34, 40, 92), 24)}
TWIN = {b: a for a, b in {**dw8_body.BODY, **dw8_body.FINGERS}.items()}

# f32x3 place, f32x3 weights (the fourth is what is left), 4 x u8 palette place x 3, f32x3 normal, colour, f32x2 UV
LAYOUT = [(0, 0, 2, 0, 0), (0, 12, 2, 1, 0), (0, 24, 5, 2, 0), (0, 28, 2, 3, 0), (0, 40, 13, 10, 0), (0, 44, 1, 5, 0)]
# Looks whose cloth keeps its shape better with other settings than the usual ones (docs/re/import_dw8_outfits.md, 18.9)
SETTINGS = {kind + k.split('=')[0]: k.split('=')[1] for kind, line in (
    ('base:', '703=uuffuu 705=uff 710=f 712=ufuuuuuuf 713=ufuuuu 720=f 722=f 726=s 728=uuus 732=f 736=fu '
        '741=ffuuuu 743=uffuu 746=uffff 748=uuuuuuuff 749=uuuuuuf 751=fuuufu 754=uusuuuus 755=uuuuusus '
        '757=uuufuuu 758=fuuf 761=uff 766=fuuf 767=fuuu 779=f 783=fu 789=uff 792=fu 795=fu 798=fuufuuu '
        '801=ufuuu 802=fu 804=ufsf 805=fuu 808=ffu 810=uuf 813=fuuu 814=fuu 816=fs 820=uuufufuuu '
        '822=fusufuu 823=fuuufu 830=uuuf 832=uufufuu 833=usu '),
    ('dlc:', '253=uuuh 254=uuh 255=f 269=fu 285=usuu 287=fufuu 301=f 318=usu 319=ufu 334=uuf 349=suuuuu '
        '350=uuuuf 351=uuusu 398=uff 414=f 429=ufffuuu 430=fuuufu 431=fuuuuu 445=ufu 446=fuu 447=uuf '
        '463=fuuuuu 478=usffu 479=uuf 493=uussfu 494=suuuu 495=sfs 511=ufu 557=ufu 558=uf 559=ffu 574=fu '
        '622=uuuf 623=fuf 639=ufuuuu 655=uf 671=fffu 686=ufu 687=ufuu 701=uuf 702=uuuuf 718=fuuu 733=f '
        '734=ufu 751=uuuff 765=uffuu 766=uuf 797=uufufuuu 798=uuuf 799=uufuu 830=ufuuuu 831=f 845=fuuuff '
        '846=sff 847=ffuuuf 861=f 862=ffu 877=uuuuf 879=uufu 894=uf 895=uuuufu ')) for k in line.split()}
NEAR_WHITE, NEW_WHITE = 170, 0.025          # light of 255, and the share of the surface that may newly get so light
LOOK_SLOTS = {'DW3': 3, 'DW4': 4, 'DW5': 5, 'DW7': 6, 'DW8': 7}
OFFICERS = 41                               # of DW6, 0-40; DW8 has the same numbers for them
HEAVY = (2.0, 0.2, 0.1, 5.0, 5.0, 5.0, 1.0, 1.0, 60.0), (2, 1, 1)   # long loose hair that must fall over a shoulder
SLACK = 1.1                                 # least longest stretch of a cloth
LAYERS = 2.0                                # how far apart the layers of one cloth can lie
STRIDE, STORED_WEIGHTS = 52, 3
SKIN = (b'EYE-P', b'STD-Nb')               # shaders of eyes and face
POWERS = (20.0, 40.0, 100.0, 160.0)         # gloss of the stock bodies, all with a white highlight


def whole(stock):
    """The officer's body with all 128 base joints.  Zhang He alone lacks one: number 81, a small joint of the face that
    neither his moves nor a converted mesh name.  It becomes a copy of its neighbour; his own joints keep their numbers,
    parents and rest poses."""
    m = g1m_write.parse(stock)
    skeletons = [c[2] for c in m['chunks'] if c[0] == 'SM1G']
    if NO_JOINT not in skeletons[0]['index'][:BASE_JOINTS]:
        return stock
    for s in skeletons:
        n = s['index'].index(NO_JOINT)
        joints = [dict(j, parent=j['parent'] + (j['parent'] >= n)) for j in s['joints']]
        if s['index'] != [*range(n), NO_JOINT, *range(n, len(joints))]:
            raise ValueError('more than one joint is missing')
        s['joints'] = joints[:n] + [dict(joints[n])] + joints[n:]
        s['index'] = list(range(len(s['joints'])))
        s['gap'] = struct.pack('<H', struct.unpack_from('<H', s['gap'])[0] + 1) + s['gap'][2:]
    return g1m_write.write(m)


def strays(skel6):
    """{joint: shoulder} for the arm and shoulder joints that do not hang from their shoulder in this officer.  Such a
    number is used for something else: 92 of Xu Zhu, Huang Gai and Wei Yan hangs from the hip."""
    out = {}
    for joint, shoulder in SIDES.items():
        j = joint
        while j >= 0 and j != shoulder:
            j = skel6.bones[j].parent
        if j < 0:
            out[joint] = shoulder
    return out


def plates(skel6):
    """{joint: arm helper} where the joints of the shoulder plates hang from the collar bone.  Only officers with plates of
    their own have moves for them (Sun Jian, Zhao Yun, Lu Bu ...), and there they hang from the arm; the others' lie still
    while the arm goes down, and the plate would stand off like a wing.  Koei's DW6 bodies for DW8 pair the same joints."""
    return {} if skel6.bones[91].parent == 25 else {91: 27, 92: 28}


def joint6(skeleton, j, stray):
    """The DW6 joint for a DW8 joint; an own joint of the costume goes to its nearest parent with one."""
    while j >= 0:
        if j in TWIN or j in HELPERS:
            k = TWIN[j] if j in TWIN else HELPERS[j]
            return stray.get(k, k)
        j = skeleton.bones[j].parent
    return HIP


def unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / n for x in v)


# ------------------------------------------------------------------------------------------------------ cloth, strings

def records(body):
    """({cloth number: (joint, points)}, {string number: joint}); numbers as in the mesh groups.  A cloth's vertices are in
    the space of its joint; for a string see Body.space."""
    cloth, strings = {}, {}
    for tag, base in (('VNUN', 10000), ('ONUN', 0)):
        d = body.chunks.get(tag)
        if d is None:
            continue
        p = 16
        for _ in range(struct.unpack_from('<I', d, 12)[0]):
            kind, _, size, count = struct.unpack_from('<HHII', d, p)
            q = p + 12
            for n in range(count):
                if kind == 1:
                    joint, points, shapes, i1, i2, i3 = struct.unpack_from('<6I', d, q)
                    cloth[base + n] = joint, [struct.unpack_from('<3f', d, q + 0x64 + 16 * i) for i in range(points)]
                    q += 0x64 + points * 40 + shapes * 0x30 + 4 * (i1 if tag == 'VNUN' else i1 + i2 + i3)
                elif kind == 2:
                    joint, _, points, shapes = struct.unpack_from('<iiII', d, q)
                    strings[base + n] = joint
                    q += 0x50 + points * 32 + shapes * 4
            if q != p + size:
                raise ValueError('%s: a record list of kind %d ends at %#x, not %#x' % (tag, kind, q, p + size))
            p += size
    return cloth, strings


def cloth_places(body, i, points):
    """{vertex: (place, normal)} of a cloth part in the space of its parent joint, as the game's shader works them out: a 4 x 4
    net of points, or fixed.  The normal's fourth value keeps the layers of one net apart; without it they flicker
    (docs/re/more_outfits.md, section 18)."""
    place, rows, normal = body.field(i, 0), body.field(i, 1), body.field(i, 3)
    across, along = body.field(i, 7), body.field(i, 10, 1)
    names = [body.field(i, *k) for k in ((2, 0), (4, 0), (11, 0), (5, 5))]
    out = {}
    for v, p in place.items():
        n = normal[v]
        if max(map(abs, along[v])) < 1e-6:
            out[v] = p[:3], n[:3]
            continue
        x, u, w = [0.0] * 3, [0.0] * 3, [0.0] * 3
        for r in range(4):
            for c in range(4):
                q = points[names[r][v][c]]
                for a in range(3):
                    x[a] += rows[v][r] * p[c] * q[a]
                    u[a] += rows[v][r] * across[v][c] * q[a]
                    w[a] += along[v][r] * p[c] * q[a]
        o = w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0]
        out[v] = (tuple(a + n[3] * b for a, b in zip(x, o)),
                  tuple(n[0] * a + n[1] * b + n[2] * d for a, b, d in zip(u, w, o)))
    return out


def spine(body, number):
    """The points of a hair piece from the root to the tip, in DW8's rest pose: the middle of each row of a cloth's net, or
    the joints of a string."""
    rest = g1m_skel.world(body.skeleton)
    joint, points = records(body)[0].get(number, (None, None))
    if points is None:
        d, at = body.chunks['ONUN'], []
        p = 16
        for _ in range(struct.unpack_from('<I', d, 12)[0]):
            kind, _, size, count = struct.unpack_from('<HHII', d, p)
            q = p + 12
            for n in range(count if kind == 2 else 0):
                total, shapes = struct.unpack_from('<II', d, q + 8)
                if n == number:
                    at = [rest[struct.unpack_from('<I', d, q + 0x50 + 32 * i)[0]][1] for i in range(total)]
                q += 0x50 + total * 32 + shapes * 4
            p += size
        return at
    turn, at = rest[joint]
    points = [tuple(a + b for a, b in zip(at, g1m_skel.qrot(turn, p))) for p in points]
    wide = pinned(body, number)
    return [tuple(sum(p[k] for p in points[i:i + wide]) / wide for k in range(3)) for i in range(0, len(points), wide)]


def pinned(body, number):
    """How many points of a cloth are fixed: its first row."""
    d, base = (body.chunks['VNUN'], 10000) if number >= 10000 else (body.chunks['ONUN'], 0)
    q = 28
    for n in range(number - base + 1):
        points, shapes, i1, i2, i3 = struct.unpack_from('<5I', d, q + 4)
        q += 0x64 + points * 40 + shapes * 0x30 + 4 * (i1 if base else i1 + i2 + i3)
    return shapes


def hang(joint, y, joints):
    """Weights of a loose part that is stiff for now: long hair goes over from the head to the back below the neck."""
    if joint != HEAD:
        return [(joint, 1.0)]
    top, low = joints[HEAD][1][1], joints[HEAD][1][1] - 30
    w = min(1.0, max(0.0, (y - low) / (top - low)))
    return [(j, x) for j, x in ((HEAD, w), (CHEST, 1.0 - w)) if x > 0]


def cloth_normals(vertices, triangles):
    """Normals from the shape.  The ones in the file are relative to the moving net, not a direction."""
    sums = {v: [0.0, 0.0, 0.0] for v in vertices}
    for t in triangles:
        a, b, c = (vertices[v][0] for v in t)
        u, w = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        face = u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]
        for v in t:
            sums[v] = [x + y for x, y in zip(sums[v], face)]
    spots = collections.defaultdict(list)       # front, back and texture seams have vertices of their own in one place
    for v in vertices:
        spots[tuple(round(4 * x) for x in vertices[v][0])].append(v)
    for same in spots.values():
        for v in same:
            near = [sums[o] for o in same if sum(x * y for x, y in zip(unit(sums[o]), unit(sums[v]))) > 0]
            p, _, uv, skin = vertices[v]
            vertices[v] = p, unit([sum(x) for x in zip(*near)] if near else (0.0, 1.0, 0.0)), uv, skin


def both_sides(vertices, triangles):
    """Cloth is drawn from both sides in DW8.  Adds a back to every triangle that has none yet."""
    spot = {v: tuple(round(4 * x) for x in a[0]) for v, a in vertices.items()}
    seen = collections.Counter(frozenset(spot[v] for v in t) for t in triangles)
    backs, new = {}, []
    for t in triangles:
        if seen[frozenset(spot[v] for v in t)] == 1:
            new.append(tuple(backs.setdefault(v, len(backs) + max(vertices) + 1) for v in (t[0], t[2], t[1])))
    for v, b in backs.items():
        p, n, uv, skin = vertices[v]
        vertices[b] = p, tuple(-x for x in n), uv, skin
    return triangles + new


def lone_sides(places, triangles):
    """The triangles of a cloth that have no other layer behind them.  DW6 leaves out back faces of officers, also in the
    see-through parts, so these need a back of their own.  The others must not get one: it would lie on the outer layer."""
    def cross(a, b):
        return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]

    def dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    faces = []
    for t in triangles:
        p, q, r = (places[v] for v in t)
        n = cross([b - a for a, b in zip(p, q)], [b - a for a, b in zip(p, r)])
        faces.append((t, (p, q, r), n, dot(n, n)))

    def behind(point, n, nn):
        for _, (p, q, r), m, mm in faces:
            if not mm or dot(n, m) > -0.5 * math.sqrt(nn * mm) or abs(dot([b - a for a, b in zip(p, point)], m)) > LAYERS * math.sqrt(mm):
                continue
            if all(dot(cross([b - a for a, b in zip(c, d)], [b - a for a, b in zip(c, point)]), m) > -0.02 * mm
                   for c, d in ((p, q), (q, r), (r, p))):
                return True
        return False

    out = []
    for t, corners, n, nn in faces:
        spots = [tuple(sum(w * c[k] for w, c in zip(mix, corners)) / 10 for k in range(3))
                 for mix in ((8, 1, 1), (1, 8, 1), (1, 1, 8), (4, 3, 3))]
        if nn and not all(behind(x, n, nn) for x in spots):
            out.append(t)
    return out


def backs(draws):
    """Adds a back to every part of a cloth that has none.  draws = all [vertices, triangles] of one net: its front and its
    back can be draws of their own (Xu Huang)."""
    lone = lone_sides({(k, v): x[0] for k, (vertices, _) in enumerate(draws) for v, x in vertices.items()},
                      [tuple((k, v) for v in t) for k, (_, triangles) in enumerate(draws) for t in triangles])
    for k, (vertices, triangles) in enumerate(draws):
        twin, first = {}, max(vertices) + 1
        triangles += [tuple(twin.setdefault(v, first + len(twin)) for v in (a, c, b))
                      for (n, a), (_, b), (_, c) in lone if n == k]
        for v, b in twin.items():
            p, n, uv, skin = vertices[v]
            vertices[b] = p, tuple(-x for x in n), uv, skin


# --------------------------------------------------------------------------------------------------------------- mesh

def shifts(skel6, skel8, up=None):
    """{DW6 joint: how far its part of the DW8 mesh moves}.  Joints without a twin keep their DW6 place in the parent.
    up: how far the head goes up, else IN_SKULL."""
    here, there, own = g1m_skel.world(skel6), g1m_skel.world(skel8), {}
    for b in skel6.bones[:BASE_JOINTS]:
        if b.id in dw8_body.BODY or b.id in dw8_body.FINGERS:
            other = there[{**dw8_body.BODY, **dw8_body.FINGERS}[b.id]][1]
            own[b.id] = tuple(p - q for p, q in zip(here[b.id][1], other))
        else:
            own[b.id] = own.get(b.parent, (0.0, 0.0, 0.0))
    for j in FEET:                          # DW8's ankle is higher; the sole must stay on the ground
        own[j] = own[j][0], 0.0, own[j][2]
    # Four joints stand elsewhere in the body, not only at another size: DW8's collar bones 5 units from the middle, DW6's in
    # the middle; DW8's chest 3 units back; DW6's head joint lower in the skull.  Clothes and head must not go along
    for j in (CHEST, NECK, HEAD):
        own[j] = own[j][0], own[j][1] + (0.0 if j != HEAD else IN_SKULL * here[HEAD][1][1] if up is None else up), 0.0
    for clavicle, arm, plate in ((23, 25, 91), (24, 26, 92)):
        own[clavicle] = own[arm][0] / 2, own[arm][1], own[arm][2] / 2
        own[plate] = own[arm]
    return own


def see_through(page, uvs, triangles):
    """Does the part show texels with holes or thin edges?  DW8 does not mark such parts (hair), DW6 must know them:
    it draws them after the others, with blending."""
    w, h, blocks = page[0], page[1], page[2][0]
    low = total = 0
    alpha = {}
    for t in triangles:
        for mix in ((1, 1, 1), (4, 1, 1), (1, 4, 1), (1, 1, 4)):
            u, v = (sum(m * uvs[k][c] for m, k in zip(mix, t)) / sum(mix) for c in (0, 1))
            x, y = int(u * w) % w, int(v * h) % h
            at = (y // 4 * (w // 4) + x // 4) * 16
            if at not in alpha:
                alpha[at] = g1t_dump.dxt5_alpha(blocks[at:at + 8])
            low += alpha[at][y % 4 * 4 + x % 4] < 120
            total += 1
    return low > total / 100


def parts(body, skel6, page, motion=None, loose_parts=(), points=0, up=None):
    """[(see-through?, gloss, {vertex: (place, normal, uv, [(DW6 joint, weight)])}, triangles)], standing as DW6 does.  With
    the officer's motion file, hair at the back of the head gets a shape that hangs down in the stance (hair_rest.py).
    The parts whose numbers are in loose_parts move: they get a fifth value, their String or Cloth, and their vertices are in
    the space of its joint; those of a cloth are {semantic: values}."""
    skel8, here = body.skeleton, g1m_skel.world(skel6)
    rest8, move = g1m_skel.world(skel8), shifts(skel6, skel8, up)
    cloth, strings, stray = *records(body), {**strays(skel6), **plates(skel6)}
    count, raw = body.sections[0x10001]
    gloss = [struct.unpack_from('<f', raw, 4 + 64 * k + 44)[0] for k in range(count)]
    out, hair, owners, sheets = [], [], {}, collections.defaultdict(list)
    if loose_parts:
        chains, nets = moving.read(body)
        ovals = [[moving.shape(x, here[j], rest8[x[1]], move[j], j) for x in group for j in [joint6(skel8, x[1], stray)]]
                 for group in moving.read_shapes(body)]
        first = BASE_JOINTS
        if loose_parts == 'all':            # the shortest stay fixed (Lu Meng's DW4 look has 16 tassels)
            chains = dict(sorted(chains.items(), key=lambda x: (-len(x[1]['points']), x[0]))[:MAX_STRINGS])
        for n in sorted(chains):
            if loose_parts == 'all' or n in loose_parts:
                anchor = joint6(skel8, chains[n]['joint'], stray)
                owners[n] = moving.String(chains[n], first, anchor, rest8, move[anchor],
                                          [ovals[k] for k in chains[n]['groups']], here[HEAD][1][2])
                first += len(owners[n].places)
        for n in sorted(nets):
            if loose_parts == 'all' or n in loose_parts:
                anchor = joint6(skel8, nets[n]['joint'], stray)
                owners[n] = moving.Cloth(nets[n], anchor, here, rest8, lambda j: move[joint6(skel8, j, stray)],
                                         lambda j: joint6(skel8, j, stray),
                                         [ovals[k] for k in nets[n]['groups']])
        sheet = [x for x in owners.values() if isinstance(x, moving.Cloth)]
        if points:
            limit = moving.budget([len(x.full[0]) for x in sheet], points)
            for x in sheet:
                x.thin(limit)
                if x.crowded():
                    x.thin(len(x.points) * 2 // 3)
    for shader, number, ids in body.groups[0][1]:
        for i in ids:
            owner = owners.get(number + moving.OLD if shader in dw8_body.CLOTH and 0 <= number < 10000 else number)
            if owner:
                alpha, vertices, triangles = moving_part(body, i, owner, here, rest8, move, page, stray)
                out.append((alpha, gloss[body.submeshes[i][3]], vertices, triangles, owner))
                continue
            normals, uvs, triangles = body.field(i, 3), body.field(i, 5), body.triangles(i)
            loose, string = None, False
            if shader in dw8_body.CLOTH:
                loose, points = cloth[number]
                both = cloth_places(body, i, points)
                places, normals = ({v: x[k] for v, x in both.items()} for k in (0, 1))
            else:
                places = {v: p[:3] for v, p in body.field(i, 0).items()}
                string = number in strings
                loose = body.space(i) if string else None
            line = spine(body, number) if motion and loose is not None and joint6(skel8, loose, stray) == HEAD else []
            line = line if line and line[0][2] < rest8[loose][1][2] else []         # not the locks at the temples
            vertices = {}
            skin = None if loose is not None and not string else body.skin(i)
            for v, p in places.items():
                n = normals[v][:3]
                if loose is not None:
                    turn, at = rest8[loose]
                    p = tuple(a + b for a, b in zip(at, g1m_skel.qrot(turn, p)))
                    n = g1m_skel.qrot(turn, n)
                sums = collections.defaultdict(float)
                if line:
                    weights = [(HEAD, 1.0)]
                elif skin is None:
                    weights = hang(joint6(skel8, loose, stray), p[1], here)
                else:
                    for j, w in skin[v]:
                        k = joint6(skel8, j, stray)
                        for k, x in hang(k, p[1], here) if string else [(k, 1.0)]:
                            sums[k] += w * x
                    weights = sorted(sums.items(), key=lambda x: -x[1])
                # not the root: no stock body uses it, it stays behind when the officer moves (one point of Gan Ning's DW7 neck)
                weights = [x for x in weights if x[0] not in ROOT] or weights
                total = sum(w for _, w in weights)
                weights = [(j, w / total) for j, w in weights]
                p = tuple(p[k] + sum(w * move[j][k] for j, w in weights) for k in range(3))
                vertices[v] = p, unit(n), uvs[v], weights
            if shader in dw8_body.CLOTH:
                sheets[number].append((vertices, triangles))
            out.append((see_through(page, uvs, body.triangles(i)), gloss[body.submeshes[i][3]], vertices, triangles))
            if line:
                hair.append((len(out) - 1, [tuple(a + b for a, b in zip(p, move[HEAD])) for p in line]))
    for draws in sheets.values():
        backs(draws)
    if hair:
        import hair_rest
        rest = [p[2:4] for k, p in enumerate(out) if k not in dict(hair) and len(p) == 4]
        for skins in hair_rest.settle(skel6, motion, [(line, out[k][2]) for k, line in hair], rest):
            print('hair on head, neck, chest from root to tip:', skins)
    return out


def moving_part(body, i, owner, here, rest8, move, page, stray):
    """(see-through?, vertices, triangles) of a part that hangs on a String or Cloth."""
    uvs, triangles, vertices = body.field(i, 5), body.triangles(i), {}
    alpha = see_through(page, uvs, triangles)
    if isinstance(owner, moving.Cloth):
        keys = [(0, 0), (1, 0), (7, 0), (10, 1), (3, 0), (5, 0), *moving.NAMES]
        fields = {k: body.field(i, *k) for k in keys}
        for v in uvs:
            vertices[v] = owner.vertex({k: f[v] for k, f in fields.items()}, body.palettes[body.submeshes[i][2]])
            vertices[v][10, 0] = (255,) * 4
        # the faces of DW8 as they are: a front and a back that lie a little apart.  More of them would lie in the same place
        # as others that face the same way, and flicker
        return alpha, vertices, triangles
    turn, at = rest8[body.space(i)]
    normals = body.field(i, 3)
    skin = body.skin(i)
    for v, p in body.field(i, 0).items():
        n = g1m_skel.qrot(moving.back(here[owner.anchor][0]), g1m_skel.qrot(turn, normals[v][:3]))
        sums = collections.defaultdict(float)
        for j, w in skin[v]:
            sums[owner.number.get(j, joint6(body.skeleton, j, stray))] += w
        total = sum(sums.values())
        way = moving.mean(lambda j: move[j if j < BASE_JOINTS else owner.anchor], list(sums.items()))
        p = tuple(a + b + c for a, b, c in zip(at, g1m_skel.qrot(turn, p[:3]), way))
        vertices[v] = (moving.into(here[owner.anchor], p), unit(n), uvs[v],
                       [(j, w / total) for j, w in sorted(sums.items(), key=lambda x: -x[1])])
    return alpha, vertices, triangles


def inverse_rest(place):
    """MM1G matrix of a joint, rows for row vectors: model space -> the joint's space in its rest pose."""
    turn, at = place
    back = (-turn[0], -turn[1], -turn[2], turn[3])
    rows = [g1m_skel.qrot(back, axis) + (0.0,) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return [x for r in rows for x in r] + [-x for x in g1m_skel.qrot(back, at)] + [1.0]


def base_skeleton(chunk, strings=(), rest6=None):
    """The stock skeleton without the joints of the officer's own cloth and strings (they come after the 128), and with
    those of `strings`, one layer each."""
    n = BASE_JOINTS
    if any(j['parent'] >= n for j in chunk['joints'][:n]) or chunk['index'][:n] != list(range(n)):
        raise ValueError('unexpected skeleton')
    joints = chunk['joints'][:n] + [j for x in strings for j in x.joints(rest6)]
    layers = [n - 1] + [len(x.places) - 1 for x in strings]
    gap = struct.pack('<%dH' % len(layers), *layers)
    gap += bytes(-(2 * len(joints) + len(gap)) % 4)
    return dict(chunk, layers=len(layers), index=list(range(len(joints))), gap=gap, joints=joints)


def counts(m):
    """FM1G.  The game computes the size of its memory block from these numbers.  The rule holds for every stock body
    without cloth; moving.counts has the rest."""
    f, skeletons = g1m_write.fm1g_counts(m), [c[2] for c in m['chunks'] if c[0] == 'SM1G']
    joints = sum(len(s['joints']) for s in skeletons)
    f[0], f[1], f[2], f[3], f[31] = (sum(s['layers'] for s in skeletons), joints, len(skeletons),
                                     len(g1m_write.chunk(m, 'MM1G')), sum(len(s['index']) for s in skeletons))
    if g1m_write.chunk(m, 'ONUN'):
        moving.counts(m, f)
    return f


def build(pieces, stock, settings=None):
    """The G1M: two detail levels and a shadow group for each.  Both levels draw the same buffers.  settings: letters as for
    --settings; None leaves what the cloths have already."""
    own, rest6 = g1m_write.parse(stock), g1m_skel.world(g1m_skel.parse(stock)[0])[:BASE_JOINTS]
    owners = []
    for p in pieces:
        if len(p) == 5 and p[4] not in owners:
            owners.append(p[4])
    strings = sorted((x for x in owners if isinstance(x, moving.String)), key=lambda x: x.first)
    cloths, onun = [x for x in owners if isinstance(x, moving.Cloth)], g1m_write.chunk(own, 'ONUN')
    same = {x['joint']: y for x, y in zip(moving.parse(onun)[0], moving.settings(onun)[0])} if onun else {}
    if settings and (len(settings) not in (1, len(cloths)) and cloths or set(settings) - set('ufsh')):
        raise ValueError('one letter for each of %d cloths: u, f, s or h' % len(cloths))
    for x, how in zip(cloths, (settings or '') * len(cloths)):
        x.settings = {'u': None, 'f': moving.FIRM.get(x.anchor, moving.FIRM[None]), 'h': HEAVY, 's': same.get(x.anchor)}[how]
    for x in (x for x in cloths if x.mixed):        # without slack the length limit pushes a net off to one side
        numbers, flags = x.settings or moving.CLOTHS.get(x.anchor, moving.CLOTHS[None])
        x.settings = numbers[:6] + (max(numbers[6], SLACK),) + numbers[7:], flags
    skeletons = [base_skeleton(c[2], strings, rest6) for c in own['chunks'] if c[0] == 'SM1G']
    if len(skeletons) != 2:
        raise ValueError('expected two skeletons, one per detail level')
    places = {0: rest6, **{x.anchor: rest6 + [p for y in strings for p in y.places] for x in owners}}
    # matrices: (space, joint); space 0 = the model
    used = sorted({(0, j) for p in pieces if len(p) == 4 for a in p[2].values() for j, _ in a[3]})
    more = {(x.anchor, x.anchor) for x in owners} | {(p[4].anchor, j) for p in pieces if len(p) == 5 and isinstance(p[4], moving.String)
             for a in p[2].values() for j, _ in a[3]}
    more |= {(p[4].anchor, j) for p in pieces if len(p) == 5 and isinstance(p[4], moving.Cloth)
             for a in p[2].values() for j, _ in a.get('skin', ())}
    used += sorted(more)
    level = len(used)                       # so many matrices for each detail level, then those of the pins alone
    used += sorted({(x.anchor, j) for x in cloths for _, w in x.pins for j in w} - more)
    matrices = [inverse_rest(rest6[j]) if not t else moving.matrix(rest6[t], places[t][j]) for t, j in used]
    matrices = matrices[:level] * 2 + matrices[level:]
    lights = [dict(g1m_write.DEFAULT_LIGHT, power=p) for p in POWERS]
    buffers, indices, layouts, palettes, submeshes, low, high = [], [], [], [], [], [9e9] * 3, [-9e9] * 3
    first = [], []
    drawn = {}                              # String or Cloth: (see-through?, its draws)
    chunks = [([p for p in pieces if len(p) == 4 and p[0] == alpha], alpha, None) for alpha in (False, True)]
    chunks += [([p for p in pieces if len(p) == 5 and p[4] is x], any(p[0] for p in pieces if len(p) == 5 and p[4] is x), x)
               for x in owners]
    for chosen, alpha, owner in chunks:
        if not chosen:
            continue
        data, index, net, space = [], [], isinstance(owner, moving.Cloth), owner.anchor if owner else 0
        for piece in chosen:
            _, gloss, vertices, triangles = piece[:4]
            order = sorted({v for t in triangles for v in t})
            place = {v: len(data) + k for k, v in enumerate(order)}
            if net:                         # its own joint first: the shader takes the first matrix for the net
                joints = [space] + sorted({j for v in order for j, _ in vertices[v].get('skin', ())} - {space})
                data += [owner.set_skin(vertices[v], joints) for v in order]
            else:
                joints = sorted({j for v in order for j, _ in vertices[v][3]})
                for v in order:
                    p, n, uv, weights = vertices[v]
                    slots = [3 * joints.index(j) for j, _ in weights] + [0] * (4 - len(weights))
                    stored = ([w for _, w in weights] + [0.0] * 3)[:STORED_WEIGHTS]
                    data.append({(0, 0): p, (1, 0): stored, (2, 0): slots, (3, 0): n, (10, 0): (255,) * 4, (5, 0): uv})
                    if not owner:
                        p = struct.unpack('<3f', struct.pack('<3f', *p))
                        low, high = [min(a, b) for a, b in zip(low, p)], [max(a, b) for a, b in zip(high, p)]
            if len(joints) > (moving.MAX_JOINTS if net else MAX_PALETTE):
                raise ValueError('%d joints in one draw' % len(joints))
            strip = g1m_write.build_strip([tuple(place[v] for v in t) for t in triangles])
            light = min(range(len(POWERS)), key=lambda k: abs(POWERS[k] - gloss))
            (drawn.setdefault(owner, (alpha, []))[1] if owner else first[alpha]).append(len(submeshes))
            submeshes.append([ALPHA if alpha else OPAQUE, len(buffers), len(palettes), light, STORED_WEIGHTS, 0, 0,
                              len(buffers), 1, 4, place[order[0]], len(order), len(index), len(strip)])
            palettes.append([(used.index((space, j)), space, j) for j in joints])
            index += strip
        if len(data) > 0xFFFF:
            raise ValueError('too many vertices')
        layouts.append({'refs': [len(buffers)], 'attrs': list(moving.CLOTH_LAYOUT if net else LAYOUT)})
        indices.append({'bits': 16, 'idx': index})
        stride = moving.CLOTH_STRIDE if net else STRIDE
        buffers.append({'unk': 0, 'stride': stride, 'count': len(data),
                        'data': g1m_write.encode_vertices(data, layouts[-1], stride)})
    near = len(submeshes)
    submeshes += [s[:2] + [s[2] + near] + s[3:] for s in submeshes]
    palettes += [[(m + level, t, j) for m, t, j in p] for p in palettes]
    pins = [sorted({j for _, w in x.pins for j in w}) for x in cloths]
    for x, joints in zip(cloths, pins):
        x.palette = len(palettes)
        at = [used.index((x.anchor, j)) for j in joints]
        palettes.append([(m if m < level else m + level, x.anchor, j) for m, j in zip(at, joints)])
    groups = []
    for shadow in (0, 1):
        for detail in (0, 1):
            entries = [[(alpha, b'SHADOW' if shadow else b'STD', 0, -1, first[alpha])] if first[alpha] else []
                       for alpha in (0, 1)]
            for kind, name, many in ((1, b'SDCTH' if shadow else b'CSTD', cloths), (2, b'SHADOW' if shadow else b'STD', strings)):
                for n, x in enumerate(many):
                    alpha, ids = drawn[x]
                    entries[alpha].append((alpha, name, kind, n, ids))
            groups.append({'h': [detail, shadow, detail], 'n_opaque': len(entries[0]), 'n_alpha': len(entries[1]),
                           'entries': [{'name': name.ljust(16, b'\0'), 'type': kind, 'ext': n,
                                        'ids': [i + detail * near for i in ids]} for _, name, kind, n, ids in entries[0] + entries[1]]})
    mesh = {'platform': b'DX9\0', 'unk': 0, 'bbox': low + high, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': lights}),
        (0x10002, [{'hdr': [0, 1, 1, 0], 'tex': [[0, 0, 1, 4, 4, 4]]}]),
        (0x10003, {'n': 1, 'raw': bytes(4)}), (0x10004, buffers), (0x10005, layouts), (0x10006, palettes),
        (0x10007, indices), (0x10008, submeshes), (0x10009, groups)]}
    m = {'version': b'2300', 'hdr_unk': 0, 'chunks': [
        ['FM1G', b'0200', None], ['SM1G', b'1300', skeletons[0]], ['SM1G', b'1300', skeletons[1]],
        ['MM1G', b'0200', matrices], ['GM1G', b'0400', mesh]]}
    if owners:
        collision = moving.collisions(g1m_write.chunk(own, 'LLOC'), owners)
        m['chunks'] += [['LLOC', b'2100', collision], ['ONUN', b'3200', moving.onun(cloths, strings, pins)]]
    m['chunks'][0][2] = counts(m)
    return g1m_write.write(m)


# ------------------------------------------------------------------------------------------------------------ texture

def colour_page(d):
    """(width, height, [DXT5 blocks of each mip]) of the first texture of a GT1G 0600."""
    table = struct.unpack_from('<I', d, 12)[0]
    at = table + struct.unpack_from('<I', d, table)[0]
    mips, kind, size, extra = d[at] >> 4, d[at + 1], d[at + 2], d[at + 7] >> 4
    if d[:8] != b'GT1G0600' or kind != 8:
        raise ValueError('the first texture is not a DXT5 page')
    w, h = 1 << (size & 15), 1 << (size >> 4)
    at += 8 + (struct.unpack_from('<I', d, at + 8)[0] if extra else 0)
    levels = []
    for k in range(mips):
        n = max(1, (w >> k) + 3 >> 2) * max(1, (h >> k) + 3 >> 2) * 16
        levels.append(d[at:at + n])
        at += n
    if min(w, h) >> mips - 1 != 4 or len(levels[-1]) != 16 * max(w, h) // min(w, h):
        raise ValueError('unexpected mips')
    return w, h, levels


def skin_blocks(body, w, h):
    """The 4 x 4 blocks of the page that eyes and face use, with one block around them."""
    w, h, found = w // 4, h // 4, set()
    for shader, i in body.drawn():
        if shader in SKIN:
            uvs = body.field(i, 5)
            for t in body.triangles(i):
                found.update(g1m_write.uv_texels([uvs[v] for v in t], w, h))
                found.update((int(uvs[v][0] * w) % w, int(uvs[v][1] * h) % h) for v in t)
    return {((x + a) % w, (y + b) % h) for x, y in found for a in (-1, 0, 1) for b in (-1, 0, 1)}


def solid(blocks):
    """Alpha 128 is solid in DW6, and stock pages keep to it.  DW8's solid cloth wavers between 120 and 128 from the
    compression: such blocks get 128 at least.  Blocks with a hole or an edge stay as they are."""
    out = bytearray(blocks)
    for o in range(0, len(blocks), 16):
        if min(blocks[o:o + 2]) < 128:
            alpha = g1t_dump.dxt5_alpha(blocks[o:o + 8])
            if 120 <= min(alpha) < 128:
                out[o:o + 8] = g1t_write._alpha_block([max(128, a) for a in alpha])
    return bytes(out)


def brighten(blocks, amount, width, keep):
    """Adds light where the page is glossy, because DW8's metal is darker on the page than DW6's.
    Alpha 128 is cloth and stays as it is; the full amount is reached at alpha 208.  Alpha itself is not touched,
    nor is any of the blocks in `keep`."""
    out = bytearray(blocks)
    for o in range(0, len(blocks), 16):
        if (o // 16 % width, o // 16 // width) in keep:
            continue
        alpha = g1t_dump.dxt5_alpha(blocks[o:o + 8])
        if max(alpha) <= 136:
            continue
        pixels = bytearray(64)
        g1t_dump.color_block(blocks[o + 8:o + 16], pixels, 4, 0, 0, dxt1=False)
        new = []
        for i, a in enumerate(alpha):
            g = 1.0 + amount * min(1.0, max(0.0, (a - 136) / 72))
            c = pixels[4 * i:4 * i + 3]
            g = min(g, 250 / max(1, *c)) if max(c) < 250 else 1.0     # keeps the hue of light spots
            new.append(tuple(x * g for x in c))
        out[o + 8:o + 16] = g1t_write._color_block(new)
    return bytes(out)


def metal_for(d, body, page=None):
    """The amount for brighten: the largest up to 0.5 with which at most NEW_WHITE of the surface newly gets near white.
    Fits the values set by eye for Zhao Yun's five looks: 0.2 for DW7, whose armour is light already, 0.5 for the others."""
    w, h, levels = page or colour_page(d)
    keep, pages, spots = skin_blocks(body, w, h), {}, []
    for shader, i in body.drawn():
        if shader in dw8_body.CLOTH or shader in SKIN:
            continue
        uvs, places = body.field(i, 5), body.field(i, 0)
        for t in body.triangles(i):
            a, b, c = (places[v][:3] for v in t)
            e, f = [y - x for x, y in zip(a, b)], [y - x for x, y in zip(a, c)]
            size = math.hypot(e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0])
            for mix in ((4, 1, 1), (1, 4, 1), (1, 1, 4), (2, 2, 2)):
                x, y = (int(sum(m * uvs[v][k] for m, v in zip(mix, t)) / 6 * n) % n for k, n in ((0, w), (1, h)))
                block = x // 4, y // 4
                if block in keep:
                    continue
                if block not in pages:
                    raw, pixels = levels[0][16 * (block[1] * (w // 4) + block[0]):][:16], bytearray(64)
                    g1t_dump.color_block(raw[8:], pixels, 4, 0, 0, dxt1=False)
                    pages[block] = pixels, g1t_dump.dxt5_alpha(raw[:8])
                k = 4 * (y % 4) + x % 4
                pixels, alpha = pages[block]
                spots.append((0.299 * pixels[4 * k] + 0.587 * pixels[4 * k + 1] + 0.114 * pixels[4 * k + 2],
                              min(1.0, max(0.0, (alpha[k] - 136) / 72)), size))
    total = sum(s for _, _, s in spots) or 1.0

    def new(amount):
        return sum(s for light, gloss, s in spots if light <= NEAR_WHITE < light * (1 + amount * gloss)) / total
    return max(m / 10 for m in range(6) if new(m / 10) <= NEW_WHITE)


def texture(d, metal=0.0, body=None):
    """GT1G 0500 with the colour page, header as in the stock bodies with one page."""
    w, h, levels = colour_page(d)
    levels = [solid(x) for x in levels]
    if metal:
        keep = skin_blocks(body, w, h)
        for k, blocks in enumerate(levels):
            levels[k] = brighten(blocks, metal, w // 4 >> k, {(x >> k, y >> k) for x, y in keep})
    size = int(math.log2(h)) << 4 | int(math.log2(w))
    body = struct.pack('<I4BI', 4, len(levels) << 4, 8, size, 0, 0x00211000) + b''.join(levels)
    return b'GT1G0500' + struct.pack('<6I', 32 + len(body), 32, 1, 0, 0, 1) + body


# -------------------------------------------------------------------------------------------------------------- check

def check(body, tex, stock):
    """Raises on a file the game could trip over; returns the numbers for the report."""
    def need(ok, text):
        if not ok:
            raise ValueError(text)
    m, own = g1m_write.parse(body), g1m_write.parse(stock)
    need(g1m_write.write(m) == body, 'does not write back byte for byte')
    s, mesh, matrices = g1m_write.sections(m), g1m_write.chunk(m, 'GM1G'), g1m_write.chunk(m, 'MM1G')
    moves = g1m_write.chunk(m, 'ONUN') is not None
    need([c[:2] for c in m['chunks']] == [[a, b] for a, b in (('FM1G', b'0200'), ('SM1G', b'1300'), ('SM1G', b'1300'),
                                                               ('MM1G', b'0200'), ('GM1G', b'0400'))
                                          + ((('LLOC', b'2100'), ('ONUN', b'3200')) if moves else ())], 'chunks')
    need(g1m_write.chunk(m, 'FM1G') == counts(m), 'counts')
    for a, b in zip(*([c[2] for c in x['chunks'] if c[0] == 'SM1G'] for x in (m, own))):
        need(a['joints'][:BASE_JOINTS] == b['joints'][:BASE_JOINTS] and (moves or len(a['joints']) == BASE_JOINTS), 'the skeleton is not the stock one')
    rest6 = g1m_skel.world(g1m_skel.parse(stock)[0])
    moved = moving.check(m, need) if moves else {}
    full = g1m_skel.world(g1m_skel.parse(body)[0])
    mine = {(i, t, j): matrices[i] for p in s[0x10006] for i, t, j in p}
    need(len({i for i, _, _ in mine}) == len(matrices) == len(mine), 'matrices')
    stocks = {j: g1m_write.chunk(own, 'MM1G')[i] for p in g1m_write.sections(own)[0x10006] for i, t, j in p if not t}
    off = max(abs(x - y) for (i, t, j), a in mine.items()
              for x, y in zip(a, moving.matrix(full[t], full[j]) if t else stocks.get(j) or inverse_rest(rest6[j])))
    need(off < 1e-3, 'a matrix differs from the stock one by %g' % off)
    low, high, far, tris = [9e9] * 3, [-9e9] * 3, 0.0, []
    for x in s[0x10008]:
        buffer, layout, palette, strip = s[0x10004][x[1]], s[0x10005][x[1]], s[0x10006][x[2]], s[0x10007][x[7]]['idx']
        need(x[12] + x[13] <= len(strip) and x[10] + x[11] <= buffer['count'] and x[3] < len(s[0x10001]['blocks'])
             and x[6] < len(s[0x10002]) and len(palette) <= MAX_PALETTE and x[8:10] == [1, 4], 'a draw record')
        strip = strip[x[12]:x[12] + x[13]]
        need(min(strip) == x[10] and max(strip) == x[10] + x[11] - 1, 'the vertex range of a draw')
        stride = buffer['stride']
        view = dict(buffer, count=x[11], data=buffer['data'][x[10] * stride:(x[10] + x[11]) * stride])
        vertices = g1m_write.decode_vertices(view, layout)
        if palette[0][1]:                   # a moving part, in the space of a joint
            tris.append(len(g1m_write.strip_triangles(strip)))
            need(stride == (STRIDE if layout['attrs'] == LAYOUT else moving.CLOTH_STRIDE), 'the vertices of a moving part')
            need(layout['attrs'] != LAYOUT or all(min(v[1, 0]) >= 0 and all(k % 3 == 0 and k // 3 < len(palette) for k in v[2, 0])
                                                  for v in vertices), 'a weight or joint of a moving part')
            continue
        for v in vertices:
            w = list(v[1, 0]) + [1 - sum(v[1, 0])]
            need(min(w) > -1e-5 and all(k % 3 == 0 and k // 3 < len(palette) for k in v[2, 0]), 'a weight or joint')
            need(all(math.isfinite(k) for f in v.values() for k in f), 'not a number')
            need(abs(math.hypot(*v[3, 0]) - 1) < 1e-3, 'a normal')
            low, high = [min(a, b) for a, b in zip(low, v[0, 0])], [max(a, b) for a, b in zip(high, v[0, 0])]
            far = max([far] + [abs(k) for k in v[5, 0]])
        tris.append(len(g1m_write.strip_triangles(strip)))
    need(mesh['bbox'] == low + high, 'the bounding box')
    lists = [[i for e in g['entries'] for i in e['ids']] for g in s[0x10009]]
    need(sorted(lists[0] + lists[1]) == list(range(len(tris))) and lists[:2] == lists[2:], 'the mesh groups')
    for g in s[0x10009]:
        for k, e in enumerate(g['entries']):
            need(all((s[0x10008][i][0] == ALPHA) == (k >= g['n_opaque']) for i in e['ids']), 'a see-through part')
    pages = list(g1t_dump.textures(tex))
    w, h = pages[0][3:5]
    whole = sum(max(1, w >> k + 2) * max(1, h >> k + 2) * 16 for k in range(tex[36] >> 4))
    need(len(pages) == 1 and struct.unpack_from('<I', tex, 8)[0] == len(tex) == 44 + whole, 'the texture')
    return {'body bytes': len(body), 'texture bytes': len(tex), 'page': (w, h), 'draws per level': len(tris) // 2,
            'triangles per level': sum(tris[:len(tris) // 2]), 'vertices': sum(b['count'] for b in s[0x10004]),
            'largest palette': max(map(len, s[0x10006])),
            'palette joints per level': sum(map(len, s[0x10006][:len(tris) // 2])), 'matrices': len(matrices),
            'see-through draws per level': sum(x[0] == ALPHA for x in s[0x10008]) // 2, 'box': [round(x, 1) for x in low + high], 'largest texture coordinate': round(far, 3),
            'matrix against stock': off, **moved}


def convert(game, costume, stock, option):
    """([(file name, bytes)], report): one costume on the stock body.  option: as from the command line."""
    metal = [x if x == 'auto' else float(x) for x in option['--metal'].split(',')]
    model, tex = game.costume(costume)
    source = dw8_body.Body(model)
    loose = option['--moving'] if option['--moving'] == 'all' else [int(x) for x in option['--moving'].split(',') if x]
    skel6 = g1m_skel.parse(stock)[0]
    pieces = parts(source, skel6, colour_page(tex), option['--hair'], loose, int(option['--points']),
                   float(option['--head']) if option['--head'] else None)
    if loose:
        import cloth_seams
        cloth_seams.check(costume, source, pieces, skel6)
    body = build(pieces, stock, option['--settings'] or SETTINGS.get(costume if loose == 'all' else '', 'u'))
    page = texture(tex, metal_for(tex, source) if metal[0] == 'auto' else metal[0], source)
    report, files = check(body, page, stock), [('body.g1m', body), ('texture.g1t', page)]
    if option['--second']:
        other, tex = game.costume(option['--second'])
        if other != model:
            raise ValueError('%s has another model than %s' % (option['--second'], costume))
        files.append(('texture2.g1t', texture(tex, metal_for(tex, source) if metal[-1] == 'auto' else metal[-1], source)))
        check(body, files[-1][1], stock)
    return files, report


def save(folder, files):
    """Each file appears under its name only when it is complete, so a run that is stopped leaves no half file."""
    os.makedirs(folder, exist_ok=True)
    for name, d in files:
        path = os.path.join(folder, name)
        with open(path + '.part', 'wb') as f:
            f.write(d)
        os.replace(path + '.part', path)


# --------------------------------------------------------------------------------------------------------- all looks

def looks(game):
    """[(officer, outfit number, costume)] of all looks this copy of DW8 has for DW6's officers."""
    out = []
    for app, name in dw8.PACKS.items():
        if name in LOOK_SLOTS:
            out += [(o, LOOK_SLOTS[name], 'dlc:%d' % files[0][0]) for o, _, files in game.pack(app) or [] if o < OFFICERS]
    for o in range(OFFICERS):
        base = dict(reversed(game.base(o)))
        out += [(o, LOOK_SLOTS[name], 'base:%d' % base[name]) for name in ('DW7', 'DW8')]
    return sorted(out)


def start(folder):
    global shared
    shared = dw8.Game(folder)
    if os.name == 'nt':                     # the player goes on using the PC meanwhile
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)      # below normal


def one(job):
    officer, slot, costume, body, folder, option = job
    try:
        with open(body, 'rb') as f:
            stock = whole(f.read())
        files, report = convert(shared, costume, stock, {**option, '--head': option['--head'] or HEAD_UP.get(officer)})
        save(folder, files)
        return officer, slot, costume, None, report['triangles per level']
    except Exception as e:                  # one bad look must not cost the others
        return officer, slot, costume, '%s: %s' % (type(e).__name__, e), 0


def every(folder, bodies, out, option):
    """The command `all`.  Prints a line for each finished look; returns how many failed."""
    import multiprocessing
    stock = {int(n[1:3]): os.path.join(bodies, n) for n in sorted(os.listdir(bodies), reverse=True)
             if n[1:3].isdigit() and n[3:4] == '_' and n.lower().endswith('.g1m')}
    want = {k: {int(x) for x in option[k].split(',') if x} for k in ('--looks', '--officers')}
    jobs = [(o, s, c, stock.get(o, ''), os.path.join(out, '%02d' % o, str(s)), option) for o, s, c in looks(dw8.Game(folder))
            if (not want['--looks'] or s in want['--looks']) and (not want['--officers'] or o in want['--officers'])]
    count, bad = max(1, min(int(option['--jobs']) or (os.cpu_count() or 2) // 2, len(jobs), 60)), 0
    print('%d looks, %d processes' % (len(jobs), count), flush=True)
    if not jobs:
        return 0
    with multiprocessing.get_context('spawn').Pool(count, start, (folder,)) as pool:
        for n, (o, s, c, error, size) in enumerate(pool.imap_unordered(one, jobs), 1):
            bad += error is not None
            print('%d/%d officer %02d outfit %d %s: %s' % (n, len(jobs), o, s, c, 'FAILED, ' + error if error else
                                                           '%d triangles' % size), flush=True)
    print('done, %d failed' % bad, flush=True)
    return bad


def main(a):
    option = {'--metal': '0.5', '--second': None, '--hair': None, '--moving': '', '--settings': None, '--points': '0',
              '--head': None, '--looks': '', '--officers': '', '--jobs': '0'}
    if a[:1] == ['all']:
        option.update({'--metal': 'auto', '--moving': 'all', '--points': '118'})
    for name in option:
        if name in a[:-1]:
            k = a.index(name)
            option[name] = a[k + 1]
            del a[k:k + 2]
    if len(a) == 4 and a[0] == 'all':
        return 1 if every(a[1], a[2], a[3], option) else 0
    if len(a) == 5 and a[0] == 'make':
        with open(a[3], 'rb') as f:
            stock = whole(f.read())
        files, report = convert(dw8.Game(a[1]), a[2], stock, option)
        save(a[4], files)
    elif len(a) == 3 and a[0] == 'check':
        body, page, stock = (open(p, 'rb').read() for p in
                             (os.path.join(a[2], 'body.g1m'), os.path.join(a[2], 'texture.g1t'), a[1]))
        report = check(body, page, whole(stock))
    else:
        print(__doc__)
        return 2
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
