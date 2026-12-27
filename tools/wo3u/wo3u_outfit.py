"""A costume of Warriors Orochi 3 Ultimate as an extra outfit for Dynasty Warriors 6: writes body.g1m and texture.g1t.

  python -I tools/wo3u/wo3u_outfit.py make <WO3U folder> <look> <character> <DW6 body .g1m> <out folder>
  python -I tools/wo3u/wo3u_outfit.py check <DW6 body .g1m> <out folder>
  <look> = evolved (the transformed form of Dynasty Warriors: Strikeforce), dw3, dw4, dw5, dw6 or dw7; wo3u.py looks <WO3U
           folder> tells which of them are in a copy of the game
  <character> = number of the character in WO3U: 0-41 are DW6's officers and Meng Huo, 42 Cai Wenji, 43 Da Qiao, 44 Jiang Wei
  <DW6 body .g1m> = the body whose skeleton the officer moves with: his own stock body, for an added officer that of his host

Reads the player's own files only; what it writes is game data and must never be committed.

Skeleton, rest pose, hands and moves stay DW6's.  Before anything else the mesh, the nets and the strings are moved from
WO3U's rest pose to DW6's and get DW6's joint numbers (Source); from there on everything is built by the writer of
tools/dw8/dw8_outfit.py and the cloth code of tools/dw8/moving.py.  docs/re/import_wo3u_outfits.md
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('dw8', 'anim', 'weapon', 'g1t')]
import cloth_seams  # noqa: E402
import dw8_outfit as writer  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import moving  # noqa: E402
import orochi_body  # noqa: E402
import wo3u  # noqa: E402

DIAO_CHAN = 15                                      # her evolved form is a bare body: tools/outfits/diaochan_evolved.py
HEAD, CHEST, HIP = 22, 20, 2

# ---------------------------------------------------------------------------------------------------------------- joints
# WO3U joint -> DW6 joint that stands at the same place, for the places of the mesh
TWIN = {j: k for j, k in orochi_body.TWIN.items() if j not in (67, 68)}
# WO3U joint -> DW6 joint that the skin follows.  Thighs, arms and forearms have two joints at one place in DW6, and the
# skin of every stock body hangs on the second one.  Both games have the same helper joints, which their moves turn alike:
# half way at the knee and the elbow, with the collar bone, with a part of the wrist's turn, the shoulder plate
SKIN = {**TWIN, 3: 8, 4: 7, 17: 28, 18: 27, 19: 34, 20: 33, 59: 14, 60: 13, 65: 38, 66: 37, 67: 36, 68: 35,
        61: 24, 62: 23, 63: 24, 64: 23}
# The shoulder plates.  No move of WO3U turns their joints.  The evolved bodies of Strikeforce have the same plates on DW6's own
# joints: 96 and 95 if the officer's stock body uses them (Yuan Shao), else 30 and 29, which turn half as far as the arm (Ma
# Chao, Xiahou Yuan).  On the collar bone they would stay up when the arm goes down.  Only Xiahou Dun's is a collar.
PLATES, PLATES_ELSE, COLLAR_PLATES = {79: 96, 80: 95}, {79: 30, 80: 29}, {79: 24, 80: 23}
# Joints at the sides of the hips that follow the thigh by 70 %
SHARED = {77: ((8, 0.7), (HIP, 0.3)), 78: ((7, 0.7), (HIP, 0.3))}
FRONT, FRONTS = 75, (100, 97)                       # the cloth in front: that joint of the officer's own coat
FRONT_ELSE = (8, 0.35), (7, 0.35), (HIP, 0.3)
# The mesh between two joints moves by a mix of what both ends move: arms and legs have other lengths in DW6
NEXT = {3: 5, 4: 6, 5: 7, 6: 8, 11: 12, 12: 13, 13: 14, 17: 19, 18: 20, 19: 21, 20: 22}
FEET = (7, 8, 9, 10)                                # the sole must stay on the ground
COLLAR = {15: 17, 16: 18}                           # these start inside the chest, at another place in each game
LIKE = {59: 5, 60: 6, 65: 19, 66: 20, 67: 19, 68: 20, 61: 12, 62: 12, 63: 12, 64: 12, 79: 17, 80: 18, 41: 21, 42: 22}

SKIN_SHADERS = (b'EYE-P', b'FSKN')
JAWS = 0.6, 0.65                                    # from there on the forearm, and what is left of their length
METAL_POWER = 40.0                                  # of a material that is metal
# How much lighter the metal of an evolved outfit is on the page of Strikeforce, gold and silver: mean colour of the same
# places of the surface in both games, where it differs by 15 % or more (Lu Bu: in its hue).  The last three have no page to compare with: the mean
SAME = 1.0, 1.0, 1.0
METAL = {3: (SAME, (1.49, 1.49, 1.46)), 4: (SAME, (1.2, 1.22, 1.14)), 7: ((1.33, 1.4, 1.94), SAME), 8: ((1.89, 1.95, 1.3), SAME),
         9: ((1.71, 1.79, 1.52), (3.1, 3.02, 2.02)), 11: ((1.78, 1.63, 1.54), SAME), 12: ((1.65, 1.66, 2.25), SAME),
         13: ((1.14, 1.15, 1.15), SAME), 14: ((1.53, 1.44, 1.4), (1.7, 1.49, 1.07)), 16: ((1.0, 0.84, 0.66), (1.0, 0.92, 0.7)),
         18: (SAME, (1.42, 1.43, 1.36)),
         19: ((1.74, 1.69, 1.61), SAME), 21: ((1.35, 1.32, 1.42), (1.2, 1.15, 1.11)), 23: ((1.26, 1.42, 1.45), (1.28, 1.39, 1.47)),
         24: ((1.27, 1.22, 1.11), SAME), 25: ((1.06, 1.18, 1.25), SAME), 28: ((1.63, 1.5, 1.6), SAME),
         30: ((1.51, 1.46, 1.73), (1.54, 1.48, 1.41)), 33: ((1.35, 1.1, 0.71), SAME), 40: ((2.13, 2.1, 2.29), SAME),
         **{n: ((1.25,) * 3, (1.25,) * 3) for n in (41, 42, 43, 44)}}
POINTS = 140                                        # of all nets of a body together; the present Sima Yi has 136
STIFF = 8.0                                         # a net that is this stiff in the source is firm here too
SEAM = 0.35                                         # how far a seam may be open at rest


def complete(stock):
    """The body with all 128 base joints.  Zhang He lacks one (dw8_outfit.whole), Meng Huo many: his numbers 89-124 and 127.
    Nobody moves the new ones and no skin hangs on them, so they stand at the hip."""
    m = g1m_write.parse(stock)
    skeletons = [c[2] for c in m['chunks'] if c[0] == 'SM1G']
    lost = [n for n in range(writer.BASE_JOINTS) if skeletons[0]['index'][n] == writer.NO_JOINT]
    if len(lost) < 2:
        return writer.whole(stock)
    for s in skeletons:
        if [n for n in range(writer.BASE_JOINTS) if s['index'][n] == writer.NO_JOINT] != lost:
            raise ValueError('two skeletons with other joints')
        number = {place: n for n, place in enumerate(s['index']) if place != writer.NO_JOINT}
        none = {'scale': [1.0] * 3, 'parent': HIP, 'rot': [0.0, 0.0, 0.0, 1.0], 'pos': [0.0, 0.0, 0.0, 1.0]}
        joints = []
        for n in range(writer.BASE_JOINTS):
            j = dict(none if n in lost else s['joints'][s['index'][n]])
            if n not in lost and 0 <= j['parent'] < len(s['joints']):
                j['parent'] = number[j['parent']]
            joints.append(j)
        s['joints'], s['index'], s['layers'] = joints, list(range(writer.BASE_JOINTS)), 1
        s['gap'] = struct.pack('<2H', writer.BASE_JOINTS - 1, 0)
    # only its skeletons, matrices and the shapes that the moves use are read from here on
    for c in m['chunks']:
        if c[0] == 'ONUN':
            m['chunks'].remove(c)
            break
    return g1m_write.write(m)


def spot(p):
    return tuple(round(x * 20) for x in p)


class Larger(orochi_body.Body):
    """A body of WO3U in another size"""

    def __init__(self, data, size):
        super().__init__(data)
        self.size = size
        # Lu Meng's DW7 look has a patch without a place on the page under his belt; DW8's version of it has none
        self.groups = [(*g[:1], [(shader, number, [i for i in ids if super(Larger, self).field(i, 5)]) for shader, number, ids in g[1]],
                        *g[2:]) for g in self.groups]
        for b in self.skeleton.bones if size != 1.0 else ():
            b.pos = tuple(x * size for x in b.pos)

    def field(self, i, semantic, layer=0):
        out = super().field(i, semantic, layer)
        if self.size != 1.0 and out and (semantic, layer) in ((0, 0), (3, 0)):
            on = super().field(i, *moving.NAMES[1]) or {}
            for v, x in out.items():
                net = any(on.get(v, ()))                # there (0, 0) are weights and the last of (3, 0) is a distance
                if semantic == 0 and not net:
                    out[v] = (*(a * self.size for a in x[:3]), *x[3:])
                elif semantic == 3 and net:
                    out[v] = (*x[:3], x[3] * self.size)
        return out


class Source:
    """A body of WO3U in DW6's rest pose and with DW6's joint numbers."""

    def __init__(self, data, stock, own=(), plates=None, size=1.0, lift=(), shorter=None):
        """stock: DW6 skeleton; own: the joints that the skin of the officer's stock body uses; lift: {WO3U joint: how much
        higher the mesh of that joint goes}; shorter: {WO3U joint: (joint, next joint, start, share)}: beyond that part of the way from
        joint to next joint the mesh keeps only that share of its length"""
        self.body = Larger(data, size)
        self.skeleton = self.body.skeleton
        self.there, self.here = g1m_skel.world(self.skeleton), g1m_skel.world(stock)
        self.target = {j: ((k, 1.0),) for j, k in SKIN.items()}
        self.shorter = shorter or {}
        for j, k in (plates or (PLATES if own >= set(PLATES.values()) else PLATES_ELSE)).items():
            self.target[j] = ((k, 1.0),)
        self.target.update(SHARED)
        front = next((j for j in FRONTS if j in own and abs(self.here[j][1][0]) < 1 and self.here[j][1][2] > 5), None)
        self.target[FRONT] = ((front, 1.0),) if front else FRONT_ELSE
        self.ways = {j: tuple(a - b for a, b in zip(self.here[k][1], self.there[j][1])) for j, k in TWIN.items()}
        for j in FEET:
            self.ways[j] = self.ways[j][0], 0.0, self.ways[j][2]
        for j in lift:
            x, y, z = self.ways[j]
            self.ways[j] = x, y + lift[j], z
        self.nets, self.strings = orochi_body.nets(self.body), orochi_body.strings(self.body)
        for record in self.nets.values():
            record['points'] = [tuple(x * size for x in p) for p in record['points']]
        if size != 1.0 and self.strings:
            raise ValueError('strings of another size are not made yet')
        self.own = {p[0]: s['joint'] for s in self.strings.values() for p in s['points']}   # joint of a string: where it hangs
        self.same = {}
        self.same = self.together()

    def spots(self):
        """[(place in the rest pose, skin)] of every vertex that hangs on joints alone"""
        nets = {i: self.nets[number]['joint'] for shader, number, ids in self.body.groups[0][1]
                if shader.startswith(orochi_body.CLOTH) for i in ids}
        for _, i in self.body.drawn():
            joint, places = nets[i] if i in nets else self.body.space(i), self.body.field(i, 0)
            if i in nets:                               # only those that are not on the net
                palette = self.body.palettes[self.body.submeshes[i][2]]
                on, weights, numbers = (self.body.field(i, *k) for k in (moving.NAMES[1], (1, 0), (2, 0)))
                skins = {v: [(palette[k // 3], w) for w, k in zip(weights[v], numbers[v]) if w > 1e-4] for v in on if not any(on[v])}
            else:
                skins = self.body.skin(i)
            for v, skin in skins.items():
                yield moving.out_of(self.there[joint], places[v][:3]) if joint else places[v][:3], skin

    def together(self):
        """{place: way} where vertices with other weights lie at one place: with a way of their own a gap would open."""
        ways = collections.defaultdict(set)
        for p, skin in self.spots():
            ways[spot(p)].add(tuple(round(a - b, 5) for a, b in zip(self.move(p, skin), p)))
        return {k: tuple(sum(x) / len(w) for x in zip(*w)) for k, w in ways.items() if len(w) > 1}

    def meet(self, pairs):
        """The body goes to the net where a net with fewer points has left it (Lu Xun's DW7 look: 3 units at the belt)"""
        for p, skin in list(self.spots()):
            at = self.move(p, skin)
            for pair in pairs:
                if math.dist(at, pair.place) < pair.gap + 0.2 and abs(math.dist(at, pair.place) - pair.gap) < 0.1:
                    self.same[spot(p)] = tuple(a - b for a, b in zip(pair.place, p))

    def known(self, j, table):
        """the joint itself, or the nearest one above it that the table has"""
        while j not in table:
            j = self.skeleton.bones[j].parent
            if j < 0:
                return HIP
        return j

    def way(self, j, p):
        """How far a point of the mesh at p that follows WO3U joint j moves."""
        if j in self.shorter:
            a, b, start, share = self.shorter[j]
            bone = [y - x for x, y in zip(self.there[a][1], self.there[b][1])]
            t = sum((x - y) * z for x, y, z in zip(p, self.there[a][1], bone)) / sum(z * z for z in bone)
            back = (1 - share) * max(0.0, t - start)
            return tuple(x - back * z for x, z in zip(self.joint_way(j, p), bone))
        return self.joint_way(j, p)

    def joint_way(self, j, p):
        j = self.known(self.own.get(j, j), {**self.ways, **LIKE})
        j = LIKE.get(j, j)
        if j in COLLAR:                                 # from the chest out to the shoulder
            end, a = COLLAR[j], self.way(CHEST_, p)
            t = (p[0] - self.there[j][1][0]) / (self.there[end][1][0] - self.there[j][1][0])
            b = self.ways[end]
        elif j in NEXT:
            a, b = self.ways[j], self.ways[NEXT[j]]
            start, bone = self.there[j][1], [y - x for x, y in zip(self.there[j][1], self.there[NEXT[j]][1])]
            t = sum((x - y) * z for x, y, z in zip(p, start, bone)) / sum(z * z for z in bone)
        else:
            return self.ways[j]
        t = min(1.0, max(0.0, t))
        return tuple(x + t * (y - x) for x, y in zip(a, b))

    def move(self, p, skin):
        """A point of WO3U's rest pose, with its [(WO3U joint, weight)], in DW6's."""
        if spot(p) in self.same:
            return tuple(a + b for a, b in zip(p, self.same[spot(p)]))
        total, out = sum(w for _, w in skin) or 1.0, list(p)
        for j, w in skin:
            out = [a + w / total * b for a, b in zip(out, self.way(j, p))]
        return tuple(out)

    def follow(self, skin, number=()):
        """[(DW6 joint, weight)], the largest four; number = the joints of a string"""
        sums = collections.defaultdict(float)
        for j, w in skin:
            if j in number:
                sums[number[j]] += w
                continue
            for k, x in self.target[self.known(self.own.get(j, j), self.target)]:
                sums[k] += w * x
        best = sorted(sums.items(), key=lambda x: (-x[1], x[0]))[:4]
        total = sum(w for _, w in best)
        return [(j, w / total) for j, w in best]

    def anchor(self, j):
        return self.target[self.known(j, self.target)][0][0] if j not in (FRONT, 77, 78) else HIP

    # ---- parts that hang loose, for moving.Cloth and moving.String, which find nothing left to move

    def shapes(self):
        out = []
        for group in moving.read_shapes(self.body):
            made = []
            for x in group:
                size = self.body.size
                x = *x[:2], tuple(v * size for v in x[2]), x[3], tuple(v * size for v in x[4])
                k, middle = self.anchor(x[1]), moving.out_of(self.there[x[1]], x[4])
                way = tuple(a - b for a, b in zip(self.move(middle, [(x[1], 1.0)]), middle))
                made.append(moving.shape(x, self.here[k], self.there[x[1]], way, k))
            out.append(made)
        return out

    def net(self, record, shapes):
        """-> moving.Cloth"""
        if self.inwards(record):
            record = mirrored(record)
        record = opened(record)
        joint, anchor = record['joint'], self.anchor(record['joint'])
        here, there, wide = self.here[anchor], self.there[joint], len(record['pins'])
        palette, pins, points, skins = [], [], [], []
        for x in record['pins']:
            skins.append([(record['palette'][k], w) for w, k in zip(x[3:7], x[8:8 + x[7]]) if w > 1e-4])
            held = self.follow(skins[-1])
            palette += [j for j, _ in held if j not in palette]
            normal = g1m_skel.qrot(moving.back(here[0]), g1m_skel.qrot(there[0], x[:3]))
            pins.append((*normal, *[w for _, w in held], *[0.0] * (4 - len(held)), len(held), *[palette.index(j) for j, _ in held],
                         *[0] * (4 - len(held))))
        for i, p in enumerate(record['points']):        # a column moves as its fixed point does
            top = moving.out_of(there, record['points'][i % wide])
            way = [a - b for a, b in zip(self.move(top, skins[i % wide]), top)]
            points.append(moving.into(here, tuple(a + b for a, b in zip(moving.out_of(there, p), way))))
        made = dict(record, joint=anchor, palette=palette, pins=pins, points=points)
        same = lambda j: j  # noqa: E731
        return moving.Cloth(made, anchor, self.here, self.here, lambda _: (0.0, 0.0, 0.0), same, [shapes[k] for k in record['groups']])

    def inwards(self, record):
        """Do the normals of this net at the hip or the chest point to the body?  DW6's shader takes them from the direction
        of rows and columns and lights both sides with them: such a cape is dark from behind.  Stock's point outwards."""
        if self.anchor(record['joint']) not in (HIP, CHEST):
            return False
        there, wide, away = self.there[record['joint']], len(record['pins']), 0.0
        p = [moving.out_of(there, x) for x in record['points']]
        for i in range(len(p) - wide):
            if i % wide + 1 < wide:
                u, v = ([a - b for a, b in zip(p[i + k], p[i])] for k in (1, wide))
                n = v[1] * u[2] - v[2] * u[1], v[0] * u[1] - v[1] * u[0]        # across the floor: x and z
                away += (n[0] * p[i][0] + n[1] * p[i][2]) / (math.hypot(*n) * math.hypot(p[i][0], p[i][2]) or 1.0)
        return away < -0.5 * (wide - 1) * (len(p) // wide - 1)

    def string(self, record, shapes, first):
        """-> moving.String"""
        rest = {p[0]: (self.there[p[0]][0], self.move(self.there[p[0]][1], [(record['joint'], 1.0)])) for p in record['points']}
        return moving.String(record, first, self.anchor(record['joint']), rest, (0.0, 0.0, 0.0),
                             [shapes[k] for k in record['groups']], self.here[HEAD][1][2])

    def on_net(self, i, owner, record):
        """the vertices of a draw of a net, for the writer"""
        keys = [(0, 0), (1, 0), (2, 0), (7, 0), (10, 1), (3, 0), (5, 0), *moving.NAMES]
        fields = {k: self.body.field(i, *k) for k in keys}
        palette, out = self.body.palettes[self.body.submeshes[i][2]], {}
        here, there = self.here[owner.anchor], self.there[record['joint']]
        for v in fields[5, 0]:
            a, numbers = {k: f[v] for k, f in fields.items()}, []
            a[5, 0] = a[5, 0][:2]
            if any(a[moving.NAMES[1]]) and self.inwards(record):
                turned(a, len(record['pins']))
            if closed(record) and any(a[moving.NAMES[1]]):
                around(a, len(record['pins']), len(record['points']))
            if not any(a[moving.NAMES[1]]):             # not on the net: fixed to the body
                skin = [(palette[k // 3], w) for w, k in zip(a[1, 0], a[2, 0]) if w > 1e-4]
                held = self.follow(skin)
                numbers = [j for j, _ in held]
                a[0, 0] = moving.into(here, self.move(moving.out_of(there, a[0, 0][:3]), skin)) + (1.0,)
                a[3, 0] = g1m_skel.qrot(moving.back(here[0]), g1m_skel.qrot(there[0], a[3, 0][:3])) + (0.0,)
                a[1, 0] = tuple([w for _, w in held] + [0.0] * (4 - len(held)))
                a[2, 0] = tuple([3 * k for k in range(len(held))] + [0] * (4 - len(held)))
            out[v] = owner.vertex(a, numbers)
            out[v][10, 0] = (255,) * 4
        return out

    def on_string(self, i, owner, record):
        turn, at = self.there[self.body.space(i)]
        uvs, normals, skins, out = self.body.field(i, 5), self.body.field(i, 3), self.body.skin(i), {}
        here = self.here[owner.anchor]
        for v, p in self.body.field(i, 0).items():
            p = tuple(a + b for a, b in zip(at, g1m_skel.qrot(turn, p[:3])))
            n = g1m_skel.qrot(moving.back(here[0]), g1m_skel.qrot(turn, normals[v][:3]))
            out[v] = moving.into(here, self.move(p, skins[v])), writer.unit(n), uvs[v][:2], self.follow(skins[v], owner.number)
        return out

    def fixed(self, i):
        uvs, normals, skins = self.body.field(i, 5), self.body.field(i, 3), self.body.skin(i)
        turn, at = self.space(i)
        return {v: (self.move(moving.out_of((turn, at), p[:3]), skins[v]),
                    writer.unit(moving.out_of((turn, (0.0, 0.0, 0.0)), normals[v][:3])), uvs[v][:2], self.follow(skins[v]))
                for v, p in self.body.field(i, 0).items()}

    def space(self, i):
        """where the vertices of a part are: a string's are in the space of the joint it hangs on"""
        return self.there[self.body.space(i)] if self.body.space(i) else ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))


CHEST_, HEAD_ = 12, 14                               # WO3U's numbers of them
OWN_HEAD_UP = {39: -0.2}                             # Xiao Qiao's evolved face is not that of her other looks


def closed(record):
    """Is this net a ring?  The skirts of Xiao Qiao and Da Qiao are."""
    return record['links'][0][0] == len(record['pins']) - 1


def mirrored(record):
    """The same net with its columns in the other order"""
    wide = len(record['pins'])
    return dict(record, points=[record['points'][i - i % wide + wide - 1 - i % wide] for i in range(len(record['points']))],
                pins=record['pins'][::-1])


def turned(a, wide):
    """A vertex on a net that mirrored() made: the same place, the normal the other way"""
    for k in moving.NAMES:
        a[k] = tuple(n - n % wide + wide - 1 - n % wide if any(a[k]) and (w or slope) else 0
                     for n, w, slope in zip(a[k], a[0, 0], a[7, 0]))
    a[7, 0] = tuple(-x for x in a[7, 0])
    a[3, 0] = (*a[3, 0][:3], -a[3, 0][3])


def share(sheets, points):
    """Thins the nets so that they have `points` together: the one that lost most of its points gets the next ones."""
    limits = [min(20, len(x.full[0])) for x in sheets]
    for x, n in zip(sheets, limits):
        x.thin(n)
    open_ = set(range(len(sheets)))
    while open_:
        k = max(open_, key=lambda i: (len(sheets[i].full[0]) / limits[i], -i))
        x, before = sheets[k], len(sheets[k].points)
        if limits[k] >= min(moving.MAX_POINTS, len(x.full[0])):
            open_.discard(k)
            continue
        limits[k] += 1
        x.thin(limits[k])
        if sum(len(y.points) for y in sheets) > points:
            x.thin(before)
            open_.discard(k)


def opened(record):
    """A ring as a net with two ends: the first column once more at the end.  DW6 goes along a row until there is no next
    point, so a ring would hold it for ever.  The triangles across the join are still there and keep the skirt closed."""
    if not closed(record):
        return record
    wide, rows = len(record['pins']), []
    for r in range(0, len(record['points']), wide):
        rows += record['points'][r:r + wide] + record['points'][r:r + 1]
    n, wide = len(rows), wide + 1
    links = [(i - 1 if i % wide else -1, i + 1 if i % wide + 1 < wide else -1, i - wide if i >= wide else -1,
              i + wide if i + wide < n else -1) for i in range(n)]
    return dict(record, points=rows, links=links, pins=record['pins'] + record['pins'][:1])


def around(a, wide, points):
    """The place of a vertex on a ring, written again for the net that opened() made"""
    first = min(n % wide for n, w in zip(a[moving.NAMES[0]], a[0, 0]) if w)
    beyond = max(n % wide for n, w in zip(a[moving.NAMES[0]], a[0, 0]) if w) - first > 3        # it reaches over the join
    x = sum(w * (n % wide - (wide if beyond and n % wide > wide // 2 else 0)) for n, w in zip(a[moving.NAMES[0]], a[0, 0])) % wide
    y = sum(w * (min(n for n, c in zip(a[k], a[0, 0]) if c) // wide) for w, k in zip(a[1, 0], moving.NAMES) if w)
    x0, a[0, 0], a[7, 0] = moving.lagrange(wide + 1, x)
    y0, a[1, 0], a[10, 1] = moving.lagrange(points // wide, y)
    for r, k in enumerate(moving.NAMES):
        a[k] = tuple((y0 + r) * (wide + 1) + x0 + c if (a[0, 0][c] or a[7, 0][c]) and (a[1, 0][r] or a[10, 1][r] or r == 1) else 0
                     for c in range(4))


def how_firm(source, number):
    """The settings of a net.  WO3U's record has them in DW6's layout, 0x24 bytes behind its start.  They are taken as they
    are only where the source lets a net float (no gravity: feathers of a collar).  Else DW6's own ones, with which capes
    and sleeves were good in the game: the firm ones for nets that are stiff in the source too."""
    d, p, k = source.body.chunks['ONUN'], 16, 0
    for _ in range(struct.unpack_from('<I', d, 12)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', d, p)
        q = p + 12
        for _ in range(count if kind == 1 else 0):
            head = struct.unpack_from('<6I', d, q)
            if k == number:
                numbers = struct.unpack_from('<9f', d, q + 36)
                if numbers[0] == 0:
                    return numbers, struct.unpack_from('<HBB', d, q + 0x48)
                table = moving.FIRM if max(numbers[3:5]) >= STIFF else moving.CLOTHS
                anchor = source.anchor(head[0])
                return table.get(anchor, table[None])
            k += 1
            q += 0x74 + head[1] * 40 + head[2] * 48 + 4 * sum(head[3:6])
        p += size
    raise ValueError('no such net')


def string_settings(source):
    """[settings of each string] as WO3U has them: a plume or a horn is far stiffer than hair"""
    d, p, out = source.body.chunks.get('ONUN', bytes(16)), 16, []
    for _ in range(struct.unpack_from('<I', d, 12)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', d, p)
        q = p + 12
        for _ in range(count if kind == 2 else 0):
            _, _, points, groups = struct.unpack_from('<iiII', d, q)
            out.append((struct.unpack_from('<9f', d, q + 16), d[q + 0x34:q + 0x38]))
            q += 0x50 + 32 * points + 4 * groups
        p += size
    return out


def split(vertices, triangles, anchor):
    """A draw of a net may name eight joints.  -> [(vertices, triangles)], each within that"""
    left, out = list(triangles), []
    names = {v: {j for j, _ in a.get('skin', ())} for v, a in vertices.items()}
    while left:
        joints, now, later = {anchor}, [], []
        for t in left:
            more = joints.union(*(names[v] for v in t))
            if len(more) <= moving.MAX_JOINTS:
                joints = more
                now.append(t)
            else:
                later.append(t)
        out.append(({v: vertices[v] for t in now for v in t}, now))
        left = later
    return out


def joined(pieces):
    """Solid parts of one gloss in one draw, as far as 32 joints reach: the source has some draws more, for its relief maps."""
    out, open_ = [], {}
    for p in pieces:
        joints = {j for x in p[2].values() for j, _ in x[3]} if len(p) == 4 else ()
        if len(p) == 5 or p[0]:
            out.append(p)
            continue
        light = min(writer.POWERS, key=lambda k: abs(k - p[1]))
        last = open_.get(light)
        if last is None or len(last[1] | joints) > writer.MAX_PALETTE:
            last = open_[light] = [len(out), set()]
            out.append((False, light, {}, []))
        last[1] |= joints
        _, _, vertices, triangles = out[last[0]]
        first = max(vertices, default=-1) + 1
        number = {v: first + k for k, v in enumerate(p[2])}
        vertices.update({number[v]: x for v, x in p[2].items()})
        triangles += [tuple(number[v] for v in t) for t in p[3]]
    return out


def skin_joints(stock):
    """The joints that the skin of a DW6 body hangs on."""
    return {j for p in g1m_write.sections(g1m_write.parse(stock))[0x10006] for _, t, j in p if not t}


def pieces(source, page, points=POINTS):
    """The draws for dw8_outfit.build and what cloth_seams needs: [(is it the plain body?, {vertex: place in WO3U's rest pose})]"""
    body, out, places = source.body, [], []
    count, raw = body.sections[0x10001]
    gloss = [struct.unpack_from('<f', raw, 4 + 64 * k + 44)[0] for k in range(count)]
    shapes, owners, first = source.shapes(), {}, writer.BASE_JOINTS
    settings = string_settings(source)
    longest = sorted(source.strings.items(), key=lambda x: (-len(x[1]['points']), x[0]))[:writer.MAX_STRINGS]
    for n, record in sorted(longest, key=lambda x: x[0]):   # the shortest stay fixed (Lu Meng's DW4 look has 16 tassels)
        x = owners[False, n] = source.string(record, shapes, first)
        x.settings, first = settings[n], first + len(record['points'])
    for n, record in source.nets.items():
        owners[True, n] = source.net(record, shapes)
    sheets = [x for x in owners.values() if isinstance(x, moving.Cloth)]
    share(sheets, points)
    for x in sheets:
        if x.crowded():
            x.thin(len(x.points) * 2 // 3)
    for (net, n), x in owners.items():
        if net:
            x.settings = how_firm(source, n)
    for shader, number, ids in body.groups[0][1]:
        for i in ids:
            net = shader.startswith(orochi_body.CLOTH)
            owner, triangles = owners.get((net, number)) if number >= 0 else None, body.triangles(i)
            clear = bool(body.submeshes[i][0] & 8) or writer.see_through(page, body.field(i, 5), triangles)
            light = gloss[body.submeshes[i][3]]
            if net:
                record = source.nets[number]
                for vertices, faces in split(source.on_net(i, owner, record), triangles, owner.anchor):
                    out.append((clear, light, vertices, faces, owner))
                    places.append((False, net_places(source, i, record, vertices)))
                continue
            vertices = source.on_string(i, owner, source.strings[number]) if owner else source.fixed(i)
            turn, at = source.space(i)
            out.append((clear, light, vertices, triangles) + ((owner,) if owner else ()))
            places.append((owner is None, {v: moving.out_of((turn, at), p[:3]) for v, p in body.field(i, 0).items()}))
    return out, places


def net_places(source, i, record, wanted):
    """{vertex: place in WO3U's rest pose} of a draw of a net"""
    body, there = source.body, source.there[record['joint']]
    place, rows, slope = body.field(i, 0), body.field(i, 1), body.field(i, 10, 1)
    across, normal = body.field(i, 7), body.field(i, 3)
    names, points, out = [body.field(i, *k) for k in moving.NAMES], record['points'], {}
    for v in wanted:
        x = place[v][:3]
        if any(names[1][v]):
            x, u, w = [0.0] * 3, [0.0] * 3, [0.0] * 3
            for r in range(4):
                for c in range(4):
                    q = points[names[r][v][c]]
                    for a in range(3):
                        x[a] += rows[v][r] * place[v][c] * q[a]
                        u[a] += rows[v][r] * across[v][c] * q[a]
                        w[a] += slope[v][r] * place[v][c] * q[a]
            o = w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0]
            x = [a + normal[v][3] * b for a, b in zip(x, o)]
        out[v] = moving.out_of(there, x)
    return out


# ---------------------------------------------------------------------------------------------------------------- texture

def colour_page(d):
    """(width, height, [DXT5 blocks of each level]) of the first texture.  The source has one level only for most; the smaller
    ones are made here."""
    table = struct.unpack_from('<I', d, 12)[0]
    at = table + struct.unpack_from('<I', d, table)[0]
    if d[:8] != b'GT1G0600' or d[at + 1] not in (8, 0x5B):
        raise ValueError('the first texture is not a DXT5 page')
    w, h = 1 << (d[at + 2] & 15), 1 << (d[at + 2] >> 4)
    at += 8 + (struct.unpack_from('<I', d, at + 8)[0] if d[at + 7] >> 4 else 0)
    return w, h, [writer.solid(full(d[at:at + w * h]))]


def full(blocks):
    """Alpha 128 is solid.  Gan Ning's DW6 page alone has 64 for it, and he would be see-through: there it is doubled."""
    if collections.Counter(blocks[::16]).most_common(1)[0][0] not in range(60, 69):
        return blocks
    out = bytearray(blocks)
    for o in range(0, len(blocks), 16):
        out[o:o + 8] = g1t_write._alpha_block([min(255, 2 * x) for x in g1t_dump.dxt5_alpha(blocks[o:o + 8])])
    return bytes(out)


def shine(page, body, gains):
    """The metal of some evolved outfits is darker here than on the pages of Strikeforce, because WO3U's shader lights it and
    DW6 has no such shader.  gains: a factor for red, green and blue for the gold and the silver metal, METAL below.  A factor
    keeps the hue and the contrast; the same light added everywhere made gold dull and black armour grey."""
    w, h, levels = page
    count, raw = body.sections[0x10001]
    use = collections.defaultdict(collections.Counter)      # block: {factors: texels}
    for shader, i in body.drawn():
        light, metal = struct.unpack_from('<4f', raw, 4 + 64 * body.submeshes[i][3] + 32), None
        if not shader.startswith(SKIN_SHADERS) and light[3] >= METAL_POWER:
            metal = gains[0 if light[0] > light[2] else 1]
        uvs = body.field(i, 5)
        for t in body.triangles(i):
            for x, y in g1m_write.uv_texels([uvs[v] for v in t], w, h):
                use[x // 4 % (w // 4), y // 4 % (h // 4)][metal] += 1
    near = {}
    for (x, y), users in use.items():                       # and one block around, for the smoothing between texels
        for k in ((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)):
            near.setdefault(((x + k[0]) % (w // 4), (y + k[1]) % (h // 4)), collections.Counter()).update(users)
    out = bytearray(levels[0])
    for (x, y), users in {**near, **use}.items():
        gain = users.most_common(1)[0][0]
        if gain is None:
            continue
        o, pixels, new = 16 * (y * (w // 4) + x), bytearray(64), []
        g1t_dump.color_block(out[o + 8:o + 16], pixels, 4, 0, 0, dxt1=False)
        for i in range(0, 64, 4):
            c = [a * b for a, b in zip(pixels[i:i + 3], gain)]
            top = max(250.0, *pixels[i:i + 3])
            new.append(tuple(v * min(1.0, top / max(1.0, *c)) for v in c))
        out[o + 8:o + 16] = g1t_write._color_block(new)
    return w, h, [bytes(out)]


def smaller(page):
    """with all smaller levels"""
    w, h, levels = page
    rgba = g1t_dump.decode('dxt5', w, h, levels[0])
    chain = g1t_write.mip_chain(w, h, [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)], 128)
    return w, h, levels[:1] + [g1t_write.encode_dxt5(*x) for x in chain[1:]]


def texture(page):
    """GT1G 0500, as in the stock bodies with one page"""
    w, h, levels = page
    size = int(math.log2(h)) << 4 | int(math.log2(w))
    body = struct.pack('<I4BI', 4, len(levels) << 4, 8, size, 0, 0x00211000) + b''.join(levels)
    return b'GT1G0500' + struct.pack('<6I', 32 + len(body), 32, 1, 0, 0, 1) + body


# ---------------------------------------------------------------------------------------------------------------- entries

def read(folder, look, n, colour=0):
    archive, body, page = wo3u.look(look, n)
    return wo3u.read_entry(folder, archive, body), wo3u.read_entry(folder, archive, page + colour)


def special(look, n):
    """What the converter must know of this character beside his files: the last arguments of build"""
    up = {HEAD_: OWN_HEAD_UP.get(n, writer.HEAD_UP[n])} if n in writer.HEAD_UP else {}
    if look != 'evolved':
        return {'lift': up}
    return {'lift': up, 'metal': METAL.get(n, (SAME, SAME)), 'plates': COLLAR_PLATES if n == 0 else None,
            # Dong Zhuo is a smaller man in WO3U, with longer legs.  Measured against his body from Strikeforce
            **({'size': 1.25, 'lift': {HIP: 26.0, 11: 26.0, 3: 10.0, 4: 10.0, HEAD_: 2.5}} if n == 35 else {}),
            # Meng Huo's jaws of bone reach a hand's length over his fists; his pillar goes through the fists and would lie below them
            **({'shorter': {67: (19, 21, *JAWS), 68: (20, 22, *JAWS)}} if n == wo3u.MENG_HUO else {})}


def build(data, tex, stock, metal=None, plates=None, size=1.0, lift=(), shorter=None, points=POINTS):
    """-> (body.g1m, texture.g1t, report); metal: the factors for shine, or None: as for the looks from DW8"""
    own, stock = skin_joints(stock), complete(stock)
    skeleton = g1m_skel.parse(stock)[0]
    source, page = Source(data, skeleton, own, plates, size, lift, shorter), colour_page(tex)
    for again in (True, False):
        draws, places = pieces(source, page, points)
        found = cloth_seams.pairs(None, draws, skeleton, places)
        open_ = [p for p in found if p.kind == 'net' and p.gap > SEAM]
        if not open_ or not again:
            break
        source.meet(open_)
    worst = max(found, key=lambda p: p.gap, default=None)
    body = writer.build(joined(draws), stock)
    if metal:
        page = shine(page, source.body, metal)
    else:                                               # docs/re/import_dw8_outfits.md, section 17.1
        amount, (w, h, levels) = writer.metal_for(None, source.body, page), page
        page = w, h, [writer.brighten(levels[0], amount, w // 4, writer.skin_blocks(source.body, w, h))]
    page = texture(smaller(page))
    report = writer.check(body, page, stock)
    report['welded pairs, widest at rest'] = (len(found), round(worst.gap, 2) if worst else 0.0)
    if worst and worst.gap > SEAM:
        raise ValueError('a seam is open by %.2f at %s, joint %d (%s)' % (worst.gap, worst.place, worst.anchor, worst.kind))
    return body, page, report


def officer(folder, look, n, stock, colour=0):
    """-> (body.g1m, texture.g1t, report) of a look of character n on the skeleton of the DW6 body `stock`.  colour 1: the second one
    of dw7, whose page follows; no other look has one"""
    return build(*read(folder, look, n, colour), stock, **special(look, n))


def main(a):
    if len(a) == 6 and a[0] == 'make' and a[3].isdigit() and int(a[3]) < wo3u.CAST:
        look, n = a[2], int(a[3])
        if look == 'evolved' and n == DIAO_CHAN:
            print('her outfit is made by tools/outfits/diaochan_evolved.py')
            return 1
        with open(a[4], 'rb') as f:
            body, page, report = officer(a[1], look, n, f.read())
        os.makedirs(a[5], exist_ok=True)
        for name, d in (('body.g1m', body), ('texture.g1t', page)):
            with open(os.path.join(a[5], name), 'wb') as f:
                f.write(d)
    elif len(a) == 3 and a[0] == 'check':
        body, page, stock = (open(p, 'rb').read() for p in
                             (os.path.join(a[2], 'body.g1m'), os.path.join(a[2], 'texture.g1t'), a[1]))
        report = writer.check(body, page, complete(stock))
    else:
        print(__doc__)
        return 2
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
