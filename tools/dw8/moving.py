"""Hair and cloth of a DW8 costume that move in DW6: DW8's strings (chains of joints) and cloths (nets of points) as records
of DW6's own chunks LLOC and ONUN.  Layout: docs/re/import_dw8_outfits.md, section 18.

The lengths, points and links are DW8's.  The settings (gravity, drag, stiffness) are those of DW6's own hair and capes,
because the two games compute with them differently.  The shapes that hair and cloth collide with are DW8's too: each costume
has some made for its own parts.  They are added to the officer's chunk LLOC, whose groups the moves use for other things.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('anim', 'weapon')]
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402

BASE_JOINTS, HEAD, HIP = 128, 22, 2
OLD = 20000                         # added to the numbers of cloths in the older chunk ONUN
SMALL = 0.05                        # a size of a string joint must not be 0; DW8's last joints can be
MAX_POINTS = 40                     # the shader that draws cloth has room for 40 points
MAX_JOINTS = 8                      # and for 8 joints in one draw
CLOTH_LAYOUT = [(0, 0, 3, 0, 0), (0, 16, 3, 1, 0), (0, 32, 13, 10, 0), (0, 36, 3, 7, 0), (0, 52, 3, 10, 1), (0, 68, 5, 2, 0),
                (0, 72, 5, 4, 0), (0, 76, 5, 11, 0), (0, 80, 5, 5, 5), (0, 84, 3, 3, 0), (0, 100, 1, 5, 0)]
CLOTH_STRIDE = 108
NAMES = ((2, 0), (4, 0), (11, 0), (5, 5))       # the four rows of point numbers; a second row of zeros = not on the net
# gravity, air drag, extra tip weights, twist, bend, bend, longest stretch, friction, steps a second; bytes 0x34-0x37
STRING = (1.0, 1.0, 0.0, 3.0, 10.0, 10.0, 1.5, 1.0, 60.0), bytes((2, 1, 1, 0))          # Zhao Yun's own hair
# gravity, drag, drag, stiffness across, along, bending, 1, friction, steps a second; u16 at 0x48, bytes 0x4A, 0x4B
CLOTHS = {HEAD: ((1.0, 0.2, 0.1, 5.0, 5.0, 0.0, 1.0, 1.0, 60.0), (2, 1, 1)),            # Diaochan's head cloth
          HIP: ((1.0, 0.2, 0.02, 5.0, 3.0, 2.0, 2.0, 1.0, 60.0), (2, 1, 1)),            # Sun Quan's hip cloth
          None: ((1.0, 0.4, 0.03, 3.0, 3.0, 3.0, 1.5, 1.0, 60.0), (3, 1, 1))}           # Zhao Yun's cape
# the same, but stiffer: for broad hair, which folds up with the settings of a head cloth
FIRM = {HEAD: ((1.0, 0.2, 0.1, 10.0, 10.0, 10.0, 1.0, 1.0, 60.0), (2, 1, 1)),
        HIP: ((1.0, 0.2, 0.02, 10.0, 10.0, 5.0, 2.0, 1.0, 60.0), (2, 1, 1)),
        None: ((1.0, 0.4, 0.03, 8.0, 8.0, 8.0, 1.5, 1.0, 60.0), (3, 1, 1))}


def back(q):
    return -q[0], -q[1], -q[2], q[3]


def into(place, p):
    """A point of the model in the space of a joint that stands at `place`."""
    return g1m_skel.qrot(back(place[0]), tuple(a - b for a, b in zip(p, place[1])))


def out_of(place, p):
    return tuple(a + b for a, b in zip(g1m_skel.qrot(place[0], p), place[1]))


def matrix(space, joint):
    """MM1G matrix, rows for row vectors: from the space of one joint to that of another, both in the rest pose."""
    rows = []
    for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        rows += g1m_skel.qrot(back(joint[0]), g1m_skel.qrot(space[0], axis)) + (0.0,)
    return rows + list(into(joint, space[1])) + [1.0]


def read_shapes(body):
    """The groups of collision shapes of a DW8 body: [[(kind, joint, half axes, rows of axes, middle)]].  Groups that a costume
    switches on in some states only (their id is not 1) come out empty."""
    out, d, q = [], body.chunks.get('LLOC'), 28
    for _ in range(struct.unpack_from('<I', d, 24)[0] if d else 0):
        name, n = struct.unpack_from('<2I', d, q)
        v = [struct.unpack_from('<Iii4x20f', d, q + 8 + 0x60 * i) for i in range(n)]
        out.append([(x[0], x[1], x[3:6], [x[7 + 4 * i:10 + 4 * i] for i in range(3)], x[19:22]) for x in v if name == 1])
        q += 8 + 0x60 * n
    return out


def shape(source, here, there, shift, joint):
    """A DW8 shape as DW6's record: on DW6 `joint` (at `here`) instead of DW8's (at `there`).  DW6 wants the axes times the
    half sizes."""
    kind, _, half, axes, middle = source
    d = struct.pack('<IiiI4f', kind, joint, -1, 0, *half, 0.0)
    for size, axis in zip(half, axes):
        d += struct.pack('<4f', *[size * x for x in g1m_skel.qrot(back(here[0]), g1m_skel.qrot(there[0], axis))], 0.0)
    return d + struct.pack('<4f', *into(here, tuple(a + b for a, b in zip(out_of(there, middle), shift))), 1.0)


def read(body):
    """({number: string}, {number: cloth}) of a DW8 body; numbers as in the mesh groups: cloths from 10000,
    those of the older chunk ONUN from OLD (the mesh groups count them from 0, as they do the strings)."""
    strings, cloths = {}, {}
    for tag in ('ONUN', 'VNUN'):
        d, p = body.chunks.get(tag), 16
        for _ in range(struct.unpack_from('<I', d, 12)[0] if d else 0):
            kind, _, size, count = struct.unpack_from('<HHII', d, p)
            q = p + 12
            for n in range(count):
                if kind == 2:
                    joint, _, points, shapes = struct.unpack_from('<iiII', d, q)
                    strings[n] = {'joint': joint, 'groups': struct.unpack_from('<%dI' % shapes, d, q + 0x50 + 32 * points),
                                  'points': [struct.unpack_from('<I12x3f', d, q + 0x50 + 32 * i) for i in range(points)]}
                    q += 0x50 + 32 * points + 4 * shapes
                elif kind == 1:
                    if tag == 'VNUN':
                        joint, points, pinned, shapes, palette = struct.unpack_from('<5I', d, q)
                        first, lists = 10000 + n, 0
                    else:                                       # with the two extra lists of DW6 before the groups
                        joint, points, pinned, one, two, shapes, _, _, palette = struct.unpack_from('<6I2fI', d, q)
                        first, lists = OLD + n, 4 * (one + two)
                    a, b = q + 0x64 + 16 * points, q + 0x64 + 40 * points
                    cloths[first] = {
                        'joint': joint, 'palette': body.palettes[palette], 'groups': struct.unpack_from('<%dI' % shapes, d, b + 48 * pinned + lists),
                        'points': [struct.unpack_from('<3f', d, q + 0x64 + 16 * i) for i in range(points)],
                        'links': [struct.unpack_from('<4i', d, a + 24 * i) for i in range(points)],
                        'pins': [struct.unpack_from('<3f4x4fI4B', d, b + 48 * i) for i in range(pinned)]}
                    q = b + 48 * pinned + lists + 4 * shapes
                else:
                    raise ValueError('an unknown list')
            if q != p + size:
                raise ValueError('a list that does not close')
            p += size
    return strings, cloths


# ------------------------------------------------------------------------------------------------------------- strings

class String:
    """A chain of joints; `first` = the DW6 number of its first joint.  The joints stand where DW8 has them, moved with the
    part of the body they hang on.  `head` = how far forwards DW6's head joint is."""

    settings = None                     # instead of STRING

    def __init__(self, record, first, anchor, rest8, shift, shapes, head):
        self.anchor, self.first = anchor, first
        self.sizes = [tuple(v if v > 0 else SMALL for v in p[1:]) for p in record['points']]
        self.places = [(rest8[p[0]][0], tuple(a + b for a, b in zip(rest8[p[0]][1], shift))) for p in record['points']]
        self.number = {p[0]: first + i for i, p in enumerate(record['points'])}
        if anchor == HEAD and self.places[0][1][2] > head:      # a lock in front: DW6's stance has a shoulder at the chin,
            shapes = [[x for x in g if struct.unpack_from('<i', x, 4)[0] == HEAD] for g in shapes]     # it would lie on it
        self.groups, self.shapes = [], shapes

    def joints(self, rest6):
        """The joints for SM1G: each hangs on the one before."""
        out, parent, before = [], self.anchor, rest6[self.anchor]
        for i, place in enumerate(self.places):
            out.append({'scale': [1.0] * 3, 'parent': parent, 'rot': list(g1m_skel.qmul(back(before[0]), place[0])),
                        'pos': list(into(before, place[1])) + [1.0]})
            parent, before = self.first + i, place
        return out

    def record(self):
        numbers, flags = self.settings or STRING
        d = struct.pack('<iiII9f', self.anchor, -1, len(self.sizes), len(self.groups), *numbers) + flags
        d += struct.pack('<2f', 0.0, 1 / 60)
        for i, s in enumerate(self.sizes):
            d += struct.pack('<4I4f', self.first + i, 0, 0, 0, *s, 0.0)
        return d + struct.pack('<%dI' % len(self.groups), *self.groups)


# --------------------------------------------------------------------------------------------------------------- cloth

def mean(shift, weights):
    """The shift of a place with [(joint, weight)]."""
    ways, total = [shift(j) for j, _ in weights], sum(w for _, w in weights)
    if len(set(ways)) == 1:             # the usual case, without rounding
        return ways[0]
    return tuple(sum(w * way[k] for (_, w), way in zip(weights, ways)) / total for k in range(3))


def lagrange(count, x):
    """(first node, weights, slopes) of the curve through up to four neighbouring nodes around x; nodes are 0, 1, 2 ..."""
    n = min(4, count)
    first = min(max(0, math.floor(x) - (n - 2) // 2), count - n)
    t, w, s = x - first, [], []
    for i in range(n):
        others = [j for j in range(n) if j != i]
        whole = math.prod(i - j for j in others)
        w.append(math.prod(t - j for j in others) / whole)
        s.append(sum(math.prod(t - j for j in others if j != k) for k in others) / whole)
    return first, w + [0.0] * (4 - n), s + [0.0] * (4 - n)


class Cloth:
    """A net of points, `wide` in a row; the first row is fixed to the body.  Points are in the space of joint `anchor`.
    shift(joint of the source) = how far the body moves there: what is fixed to the body moves as the body does, with its own
    weights, and each column of the net with its fixed point.  With the shift of the anchor alone the seam would open by up to
    9 units wherever the body beside it hangs on other joints (sleeves, capes)."""

    settings = None                     # instead of those in CLOTHS

    def __init__(self, record, anchor, rest6, rest8, shift, joint_of, shapes, mixed=True):
        self.anchor, self.palette, self.groups, self.shapes, self.joint_of = anchor, None, [], shapes, joint_of
        self.mixed = mixed
        self.wide = len(record['pins'])
        self.high = len(record['points']) // self.wide
        n = len(record['points'])
        for i, (a, b, c, e) in enumerate(record['links']):
            col, row = i % self.wide, i // self.wide
            want = (i - 1 if col else -1, i + 1 if col + 1 < self.wide else -1, i - self.wide if row else -1,
                    i + self.wide if i + self.wide < n else -1)
            if (a, b, c, e) != want:
                raise ValueError('a net that is not a rectangle')
        here, there = rest6[anchor], rest8[record['joint']]
        self.shift = shift
        self.move = lambda p, way: into(here, tuple(a + b for a, b in zip(out_of(there, p), way)))
        self.turn = lambda v: g1m_skel.qrot(back(here[0]), g1m_skel.qrot(there[0], v))
        self.pins, ways = [], []
        for x in record['pins']:
            weights = collections.defaultdict(float)
            for w, k in zip(x[3:7], x[8:8 + x[7]]):
                weights[joint_of(record['palette'][k])] += w
            self.pins.append((self.turn(x[:3]), dict(weights)))
            ways.append(mean(shift, [(record['palette'][k], w) for w, k in zip(x[3:7], x[8:8 + x[7]])]))
        self.points = [self.move(p, ways[i % self.wide]) for i, p in enumerate(record['points'])]
        self.old, self.full = (self.wide, self.high), (self.points, self.pins)
        self.thin(MAX_POINTS)

    def thin(self, limit):
        """Nets that are too large for DW6: fewer rows and columns through the same surface.  A fixed point between two of
        the old ones gets a mix of their weights, or without `mixed` those of the nearer one."""
        (wide, high), (old, pins) = self.old, self.full
        self.wide, self.high, self.points, self.pins = wide, high, old, pins
        sizes = [(w, h) for w in range(min(3, wide), wide + 1) for h in range(min(3, high), high + 1) if w * h <= limit]
        if len(old) <= limit or not sizes:
            return
        best = min(sizes, key=lambda s: sum(((a - 1) / max(b - 1, 1) - 1) ** 2 for a, b in zip((wide, high), s)))
        self.wide, self.high = best
        self.points, self.pins = [], []
        for r in range(self.high):
            y0, wy, _ = lagrange(high, r * (high - 1) / (self.high - 1))
            for c in range(self.wide):
                x = c * (wide - 1) / (self.wide - 1)
                x0, wx, _ = lagrange(wide, x)
                p = [0.0] * 3
                for i in range(4):
                    for k in range(4):
                        f = wy[i] * wx[k]
                        if f:
                            q = old[(y0 + i) * wide + x0 + k]
                            p = [a + f * b for a, b in zip(p, q)]
                self.points.append(tuple(p))
                if r:
                    continue
                if not self.mixed:
                    self.pins.append(pins[round(x)])
                    continue
                k, weights = min(int(x), wide - 2), collections.defaultdict(float)
                for (_, w), f in ((pins[k], 1 - x + k), (pins[k + 1], x - k)):
                    for j in w:
                        weights[j] += f * w[j]
                self.pins.append((pins[round(x)][0], {j: w for j, w in weights.items() if w > 1e-4}))

    def crowded(self):
        """Does the second row lie close below the fixed one?  Where a pose spreads the fixed points, it is pushed far to the
        side and tears the cloth there (Huang Zhong's DW4 look, one unit instead of 13; the only one of 199)."""
        rows = [sum(math.dist(self.points[i], self.points[i + self.wide]) for i in range(r, r + self.wide))
                for r in range(0, len(self.points) - self.wide, self.wide)]
        return len(rows) > 2 and rows[0] < 0.3 * sum(rows) / len(rows)

    def vertex(self, a, palette):
        """A DW8 vertex {semantic: values} of this cloth, as DW6 needs it; palette = the joints of its draw.  A vertex that is
        not on the net follows the body: it gets 'skin', its [(DW6 joint, weight)], and set_skin writes those."""
        a = dict(a)
        if not any(a[NAMES[1]]):
            weights = collections.defaultdict(float)
            own = [(palette[k // 3], w) for w, k in zip(a[1, 0], a[2, 0]) if w > 1e-4]
            for j, w in own:
                weights[self.joint_of(j)] += w
            total = sum(weights.values())
            if abs(total - 1) > 1e-2:
                raise ValueError('the weights of a fixed vertex')
            a['skin'] = [(j, w / total) for j, w in sorted(weights.items(), key=lambda x: -x[1])]
            a[0, 0] = self.move(a[0, 0][:3], mean(self.shift, own)) + (1.0,)
            a[3, 0] = self.turn(a[3, 0][:3]) + (0.0,)
            for k in ((7, 0), (10, 1)):
                a[k] = (0.0,) * 4
            for k in NAMES:
                a[k] = (0, 0, 0, 0)
            return a
        if self.old == (self.wide, self.high):
            return a
        wide, high = self.old
        x = sum(w * (n % wide) for w, n in zip(a[0, 0], a[NAMES[0]]) if w)
        y = sum(w * (min(n for n, c in zip(a[k], a[0, 0]) if c) // wide) for w, k in zip(a[1, 0], NAMES) if w)
        fx, fy = (self.wide - 1) / (wide - 1), (self.high - 1) / (high - 1)
        x0, wx, sx = lagrange(self.wide, x * fx)
        y0, wy, sy = lagrange(self.high, y * fy)
        a[0, 0], a[1, 0], a[7, 0], a[10, 1] = tuple(wx), tuple(wy), tuple(s * fx for s in sx), tuple(s * fy for s in sy)
        for r, k in enumerate(NAMES):       # the second row always: four zeros there would make it a fixed vertex
            # by the slopes too: exactly on a row or column its weight is 0 and its slope is not, and with point 0 the
            # normal was wrong there (dark spots)
            a[k] = tuple((y0 + r) * self.wide + x0 + c if (wx[c] or sx[c]) and (wy[r] or sy[r] or r == 1) else 0 for c in range(4))
        return a

    @staticmethod
    def set_skin(a, joints):
        """The vertex with the weights and joints of its skin written out; joints = the palette of its draw."""
        a = dict(a)
        skin = a.pop('skin', None)
        if skin:
            a[1, 0] = tuple([w for _, w in skin] + [0.0] * (4 - len(skin)))
            a[2, 0] = tuple([3 * joints.index(j) for j, _ in skin] + [0] * (4 - len(skin)))
        return a

    def place(self, a, points=None):
        """Where the shader draws a vertex, in the space of the cloth's joint."""
        if not any(a[NAMES[1]]):
            return a[0, 0][:3]
        points, p, u, v = points or self.points, [0.0] * 3, [0.0] * 3, [0.0] * 3
        for r, k in enumerate(NAMES):
            for c in range(4):
                q = points[a[k][c]]
                for i in range(3):
                    p[i] += a[1, 0][r] * a[0, 0][c] * q[i]
                    u[i] += a[1, 0][r] * a[7, 0][c] * q[i]
                    v[i] += a[10, 1][r] * a[0, 0][c] * q[i]
        n = v[1] * u[2] - v[2] * u[1], v[2] * u[0] - v[0] * u[2], v[0] * u[1] - v[1] * u[0]
        return tuple(x + a[3, 0][3] * y for x, y in zip(p, n))

    def links(self):
        out, n = [], len(self.points)
        for i, p in enumerate(self.points):
            near = [i - 1 if i % self.wide else -1, i + 1 if (i + 1) % self.wide else -1, i - self.wide if i >= self.wide else -1,
                    i + self.wide if i + self.wide < n else -1]
            out.append((near, [math.dist(p, self.points[k]) if k >= 0 else 0.0 for k in (near[1], near[3])]))
        return out

    def record(self, places):
        """places: the joints of the palette, in its order."""
        numbers, (times, a, b) = self.settings or CLOTHS.get(self.anchor, CLOTHS[None])
        links, pins = self.links(), len(self.pins)
        one = [i for i, (k, _) in enumerate(links) if k[2] < 0 <= k[3]]
        two = [i for i, (k, _) in enumerate(links) if i >= pins and k[0] < 0 <= k[1]]
        across, along = ([d[k] for _, d in links if d[k]] for k in (0, 1))
        d = struct.pack('<6I2fI9f', self.anchor, len(self.points), pins, len(one), len(two), len(self.groups),
                        sum(across) / len(across), sum(along) / len(along), self.palette, *numbers)
        d += struct.pack('<HBB2f', times, a, b, 0.0, 1 / 60)
        for p in self.points:
            d += struct.pack('<4f', *p, 1.0)
        for near, far in links:
            d += struct.pack('<4i2f', *near, *far)
        for normal, weights in self.pins:
            best = sorted(weights.items(), key=lambda x: -x[1])[:4]
            total = sum(w for _, w in best)
            row = [w / total for _, w in best] + [0.0] * (4 - len(best))
            d += struct.pack('<8fI4B2I', *normal, 0.0, *row, len(best), *[places.index(j) for j, _ in best],
                             *[0] * (4 - len(best)), 0, 0)
        return d + struct.pack('<%dI' % (len(one) + len(two) + len(self.groups)), *one, *two, *self.groups)


# -------------------------------------------------------------------------------------------------------------- chunks

def budget(sizes, total):
    """The largest number of points a net may have, so that nets of these sizes have `total` together; at least 20."""
    return next((n for n in range(MAX_POINTS, 20, -1) if sum(min(n, x) for x in sizes) <= total), 20)


def onun(cloths, strings, places):
    lists = []
    for kind, version, records in ((1, 0, [c.record(p) for c, p in zip(cloths, places)]), (2, 0, [s.record() for s in strings])):
        if records:
            body = b''.join(records)
            lists.append(struct.pack('<HHII', kind, version, 12 + len(body), len(records)) + body)
    return struct.pack('<I', len(lists)) + b''.join(lists)


def shapes(chunk):
    """[(id, [(kind, joint, joint)])] of an LLOC chunk (without its header)."""
    out, p = [], 4
    for _ in range(struct.unpack_from('<I', chunk)[0]):
        _, _, size, count = struct.unpack_from('<HHII', chunk, p)
        q = p + 12
        for _ in range(count):
            name, n = struct.unpack_from('<2I', chunk, q)
            out.append((name, [struct.unpack_from('<Iii', chunk, q + 8 + 0x60 * i) for i in range(n)]))
            q += 8 + 0x60 * n
        if q != p + size:
            raise ValueError('LLOC does not close')
        p += size
    if p != len(chunk):
        raise ValueError('LLOC does not close')
    return out


def collisions(chunk, parts):
    """The officer's chunk LLOC (without its header) with the parts' groups of shapes behind its own; sets their .groups.
    Xiahou Yuan (18) and Guan Ping (33) have none (None): nothing on their stock bodies moves.  They get a chunk like the
    others'.  The game finds shapes only through the group numbers of a cloth or string."""
    chunk = chunk or struct.pack('<IHHII', 1, 1, 2, 12, 0)
    if struct.unpack_from('<I', chunk)[0] != 1:
        raise ValueError('more than one list of shapes')
    kind, version, size, count = struct.unpack_from('<HHII', chunk, 4)
    new = []
    for part in parts:
        for group in part.shapes:
            if group and group not in new:
                new.append(group)
        part.groups = [count + new.index(group) for group in part.shapes if group]
    raw = b''.join(struct.pack('<2I', 1, len(g)) + b''.join(g) for g in new)
    return struct.pack('<IHHII', 1, kind, version, size + len(raw), count + len(new)) + chunk[16:] + raw


def parse(chunk):
    """(cloths, strings) of an ONUN chunk (without its header) as dicts, for the checks."""
    cloths, strings, p = [], [], 4
    U = struct.unpack_from
    for _ in range(U('<I', chunk)[0]):
        kind, _, size, count = U('<HHII', chunk, p)
        q = p + 12
        for _ in range(count):
            if kind == 1:
                joint, n, pins, one, two, groups = U('<6I', chunk, q)
                a, b = q + 0x54 + 16 * n, q + 0x54 + 40 * n
                c = b + 48 * pins
                rest = U('<%dI' % (one + two + groups), chunk, c)
                cloths.append({'joint': joint, 'points': n, 'palette': U('<I', chunk, q + 32)[0], 'settings': U('<9f', chunk, q + 36),
                               'steps': U('<H', chunk, q + 0x48)[0], 'links': [U('<4i2f', chunk, a + 24 * i) for i in range(n)],
                               'places': [U('<4f', chunk, q + 0x54 + 16 * i) for i in range(n)],
                               'pins': [U('<8fI4B', chunk, b + 48 * i) for i in range(pins)],
                               'one': rest[:one], 'two': rest[one:one + two], 'groups': rest[one + two:]})
                q = c + 4 * len(rest)
            else:
                joint, end, n, groups = U('<iiII', chunk, q)
                strings.append({'joint': joint, 'end': end, 'settings': U('<9f', chunk, q + 16), 'steps': chunk[q + 0x34],
                                'points': [U('<4I4f', chunk, q + 0x40 + 32 * i) for i in range(n)],
                                'groups': U('<%dI' % groups, chunk, q + 0x40 + 32 * n)})
                q += 0x40 + 32 * n + 4 * groups
        if q != p + size:
            raise ValueError('ONUN does not close')
        p += size
    if p != len(chunk):
        raise ValueError('ONUN does not close')
    return cloths, strings


def settings(chunk):
    """([settings of each cloth], [settings of each string]) of an ONUN chunk, as Cloth and String want them."""
    out, p = {1: [], 2: []}, 4
    for _ in range(struct.unpack_from('<I', chunk)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', chunk, p)
        q = p + 12
        for _ in range(count):
            if kind == 1:
                _, points, pins, a, b, c = struct.unpack_from('<6I', chunk, q)
                out[1].append((struct.unpack_from('<9f', chunk, q + 36), struct.unpack_from('<HBB', chunk, q + 72)))
                q += 0x54 + 40 * points + 48 * pins + 4 * (a + b + c)
            else:
                _, _, points, groups = struct.unpack_from('<iiII', chunk, q)
                out[2].append((struct.unpack_from('<9f', chunk, q + 16), chunk[q + 0x34:q + 0x38]))
                q += 0x40 + 32 * points + 4 * groups
        p += size
    return out[1], out[2]


def counts(m, f):
    """The words of FM1G that count LLOC and ONUN."""
    groups, (cloths, strings) = shapes(g1m_write.chunk(m, 'LLOC')), parse(g1m_write.chunk(m, 'ONUN'))
    f[21:31] = [len(groups), sum(len(s) for _, s in groups), len(strings), sum(len(s['groups']) for s in strings),
                sum(len(s['points']) for s in strings), len(cloths), sum(len(c['groups']) for c in cloths),
                sum(c['points'] for c in cloths), sum(len(c['pins']) for c in cloths),
                sum(len(c['one']) + len(c['two']) for c in cloths)]


def walk(links, start, way):
    """The points that the game visits from `start`: it goes on until -1."""
    seen, i = [], start
    while i >= 0:
        if i in seen:
            raise ValueError('a ring in the links')
        seen.append(i)
        i = links[i][way]
    return seen


def check(m, need):
    """The conditions of section 18.4 on the chunks LLOC and ONUN, and on what draws them."""
    s, groups = g1m_write.sections(m), shapes(g1m_write.chunk(m, 'LLOC'))
    cloths, strings = parse(g1m_write.chunk(m, 'ONUN'))
    skeletons = [c[2] for c in m['chunks'] if c[0] == 'SM1G']
    total = len(skeletons[0]['joints'])
    need(all(-1 <= j < total for _, g in groups for x in g for j in x[1:]), 'a joint of a collision shape')
    for skeleton in skeletons:
        layers = struct.unpack_from('<%dH' % skeleton['layers'], skeleton['gap'])
        need(skeleton['index'] == list(range(total)) and layers == (BASE_JOINTS - 1,) + tuple(len(x['points']) - 1 for x in strings),
             'the layers of the skeleton')
        j = BASE_JOINTS
        for x in strings:
            parent = x['joint']
            for p in x['points']:
                need(p[0] == j and skeleton['joints'][j]['parent'] == parent, 'the joints of a string')
                parent, j = j, j + 1
        need(j == total, 'joints without a string')
    for x in cloths + strings:
        need(all(math.isfinite(v) for v in x['settings']) and x['settings'][8] > 0 and x['steps'] > 0, 'the settings')
        need(x['joint'] < BASE_JOINTS and all(g < len(groups) for g in x['groups']), 'joint or collision group')
    for x in strings:
        need(all(min(p[4:7]) > 0 for p in x['points']), 'a size of a string')
    for x in cloths:
        n, pins, palette = x['points'], len(x['pins']), s[0x10006][x['palette']]
        need(0 < pins < n <= MAX_POINTS and all(-1 <= k < n for l in x['links'] for k in l[:4]), 'points and links')
        need(all(math.isfinite(v) for p in x['places'] for v in p), 'a place of a point')
        for i, l in enumerate(x['links']):
            for a, b in ((0, 1), (2, 3)):
                need(l[b] < 0 or x['links'][l[b]][a] == i, 'links that do not fit together')
                need((l[b] >= 0) == (l[4 + a // 2] > 0), 'the length of a link')
        along, across = [walk(x['links'], i, 3) for i in x['one']], [walk(x['links'], i, 1) for i in x['two']]
        need(sorted(sum(along, [])) == list(range(n)) and sorted(sum(across, [])) == list(range(pins, n)), 'the chains of a net')
        for p in x['pins']:
            need(1 <= p[8] <= 4 and all(k < len(palette) for k in p[9:9 + p[8]]) and abs(sum(p[4:4 + p[8]]) - 1) < 1e-4, 'a pin')
        need(all(t == x['joint'] for _, t, _ in palette), 'the space of the pins')
    for g in s[0x10009]:
        for e in g['entries']:
            if e['type'] == 0:
                need(e['ext'] == -1, 'a rigid entry')
                continue
            many = {1: cloths, 2: strings}[e['type']]
            need(0 <= e['ext'] < len(many), 'an entry without a record')
            x = many[e['ext']]
            for i in e['ids']:
                sub = s[0x10008][i]
                palette = s[0x10006][sub[2]]
                need(all(t == x['joint'] for _, t, _ in palette), 'the space of a moving part')
                if e['type'] == 1:
                    need(palette[0][2] == x['joint'] and len(palette) <= MAX_JOINTS and s[0x10005][sub[1]]['attrs'] == CLOTH_LAYOUT, 'the first joint of a cloth')
                    for a in g1m_write.decode_vertices(s[0x10004][sub[1]], s[0x10005][sub[1]])[sub[10]:sub[10] + sub[11]]:
                        if any(a[NAMES[1]]):
                            need(max(max(a[k]) for k in NAMES) < x['points'], 'a point that a vertex names')
                        else:
                            need(not any(a[10, 1]), 'a vertex of the net that looks like a fixed one')
                            need(all(k % 3 == 0 and k // 3 < len(palette) for k in a[2, 0]), 'a joint that a vertex names')
                            # the shader multiplies the place with these: without them the vertex is at the origin of the map
                            need(min(a[1, 0]) >= 0 and abs(sum(a[1, 0]) - 1) < 1e-4, 'the weights of a fixed vertex')
                        need(all(math.isfinite(v) for f in a.values() for v in f), 'not a number')
                else:
                    # the fixed end may follow any joint of the body, as in stock Sima Yi, Ling Tong and the horses
                    own = {p[0] for p in x['points']}
                    need(all(j in own or j < BASE_JOINTS for _, _, j in palette), 'a joint of another string')
    return {'cloths (points, fixed)': [(c['points'], len(c['pins'])) for c in cloths], 'strings (points)': [len(x['points']) for x in strings]}
