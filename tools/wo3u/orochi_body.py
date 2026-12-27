"""Orochi's body (Warriors Orochi 3 Ultimate) on Lu Bu's skeleton as an extra outfit for Dynasty Warriors 6: writes
body.g1m and texture.g1t.

  python -I tools/wo3u/orochi_body.py make <WO3U folder> <stock P16_Ryofu.g1m> <out folder>
  python -I tools/wo3u/orochi_body.py check <stock P16_Ryofu.g1m> <out folder>

Reads the player's own files only; what it writes is game data and must never be committed.

Skeleton, rest pose, hands and moves stay Lu Bu's; the mesh only moves by the small differences between both rest
poses.  Writer and checks are those of tools/dw8/dw8_outfit.py.  docs/re/import_orochi.md, "Test build, part 4".
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('dw8', 'anim', 'weapon', 'g1t')]
import dw8_body  # noqa: E402
import dw8_outfit as writer  # noqa: E402
import g1m_skel  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import moving  # noqa: E402
import wo3u  # noqa: E402

BODY, TEXTURE = 8042, 8588                          # LINKFILE_000
HEAD, CHEST, HIP = 22, 20, 2
# WO3U joint -> DW6 joint, 7.3 of the document.  In both the pairs of one limb hang from each other in the same order.
TWIN = {1: 1, 2: 2, 3: 6, 4: 5, 5: 12, 6: 11, 7: 16, 8: 15, 9: 18, 10: 17, 11: 19, 12: 20, 13: 21, 14: 22, 15: 24,
        16: 23, 17: 26, 18: 25, 19: 32, 20: 31, 21: 40, 22: 39}
for _k, (_a, _b) in enumerate(((46, 43), (52, 49), (58, 55), (64, 61), (70, 67))):      # thumb ... little finger
    for _i, _j in enumerate(((23, 25, 27), (29, 31, 33), (35, 37, 39), (43, 45, 47), (49, 51, 53))[_k]):
        TWIN[_j], TWIN[_j + 1] = _a + _i, _b + _i
TWIN.update({41: 40, 42: 39, 67: 40, 68: 39})       # palm; wrist
FEET = (15, 16, 17, 18)
CLOTH = b'STD-C'                                    # shaders of cloths; other loose parts hang on strings of joints
TAIL = 0                                            # number of its cloth; the other one is hair
LOOSE = False                                       # True: both move with the game's own cloth code, else they are stiff
# The tail hangs on the coat joints behind the legs, which Lu Bu's own clips move: (height, left, right)
COAT = ((116.0, HIP, HIP), (101.0, 118, 122), (84.0, 119, 123), (67.0, 120, 124))
COAT_SIDE = 11.0
# Where the middle of the hanging tail runs: (height, z)
TAIL_LINE = ((137.0, -13.0), (120.0, -21.0), (100.0, -24.0), (20.0, -33.0))
TAIL_WIDEST = 26.0
TAIL_LENGTH = 0.60                                  # of the source: a stiff tail must not reach the ground

# The hair sheet at the neck: head above, chest below, the lower rows a little farther back.  Measured in 12 clips: 4 %
# of it is in the back, 16 % with the longer change-over of the DW8 bodies.
HAIR_TOP, HAIR_LOW, HAIR_BACK = 195.0, 180.0, 3.0


class Body(dw8_body.Body):
    def triangles(self, i):
        s = self.submeshes[i]
        ix = self.indices[s[7]][s[12]:s[12] + s[13]]
        if s[9] != 3:
            raise ValueError('not a triangle list')
        return [t for t in zip(ix[::3], ix[1::3], ix[2::3]) if len(set(t)) == 3]


def twin(skeleton, j):
    """The DW6 joint for a WO3U joint: its own, else that of the nearest parent (eyes, mouth and brows: the head)."""
    while j not in TWIN:
        j = skeleton.bones[j].parent
        if j < 0:
            return HIP
    return TWIN[j]


def cloths(body):
    """[(joint, points in a row, points in the joint's space)] of the ONUN 6200 chunk"""
    d, out, p = body.chunks['ONUN'], [], 16
    for _ in range(struct.unpack_from('<I', d, 12)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', d, p)
        q = p + 12
        for _ in range(count):
            if kind != 1:
                raise ValueError('a loose part of an unknown kind')
            joint, points, row, a, b, c = struct.unpack_from('<6I', d, q)
            out.append((joint, row, [struct.unpack_from('<3f', d, q + 0x74 + 16 * i) for i in range(points)]))
            q += 0x74 + points * 40 + row * 0x30 + 4 * (a + b + c)
        if q != p + size:
            raise ValueError('a cloth list has an unexpected size')
        p = q
    return out


def nets(body):
    """{number: cloth} of the ONUN 6200 chunk, as moving.Cloth wants them: its head is 0x74 long, the rest is DW6's layout"""
    d, out, p = body.chunks.get('ONUN', bytes(16)), {}, 16               # Xu Zhu's DW5 look has none
    for _ in range(struct.unpack_from('<I', d, 12)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', d, p)
        q = p + 12
        for _ in range(count if kind == 1 else 0):
            joint, points, row, one, two, groups, _, _, palette = struct.unpack_from('<6I2fI', d, q)
            a, b = q + 0x74 + 16 * points, q + 0x74 + 40 * points
            end = b + 48 * row + 4 * (one + two)
            out[len(out)] = {
                'joint': joint, 'palette': body.palettes[palette], 'groups': struct.unpack_from('<%dI' % groups, d, end),
                'points': [struct.unpack_from('<3f', d, q + 0x74 + 16 * i) for i in range(points)],
                'links': [struct.unpack_from('<4i', d, a + 24 * i) for i in range(points)],
                'pins': [struct.unpack_from('<3f4x4fI4B', d, b + 48 * i) for i in range(row)]}
            q = end + 4 * groups
        p += size
    return out


def strings(body):
    """{number: string} of the ONUN 6200 chunk, as moving.String wants them: the layout is that of DW8"""
    d, out, p = body.chunks.get('ONUN', bytes(16)), {}, 16               # Xu Zhu's DW5 look has none
    for _ in range(struct.unpack_from('<I', d, 12)[0]):
        kind, _, size, count = struct.unpack_from('<HHII', d, p)
        q = p + 12
        for n in range(count if kind == 2 else 0):
            joint, _, points, groups = struct.unpack_from('<iiII', d, q)
            out[n] = {'joint': joint, 'groups': struct.unpack_from('<%dI' % groups, d, q + 0x50 + 32 * points),
                      'points': [struct.unpack_from('<I12x3f', d, q + 0x50 + 32 * i) for i in range(points)]}
            q += 0x50 + 32 * points + 4 * groups
        if kind == 2 and q != p + size:
            raise ValueError('a list of strings has an unexpected size')
        p += size
    return out


def owners(body, skeleton, there, move):
    """{(is it cloth?, number): moving.Cloth or String}: hair, cloth and tail that move, with the collision shapes that the
    source made for them"""
    here = g1m_skel.world(skeleton)
    joint = lambda j: twin(body.skeleton, j)  # noqa: E731
    ovals = [[moving.shape(x, here[joint(x[1])], there[x[1]], move[joint(x[1])], joint(x[1])) for x in group]
             for group in moving.read_shapes(body)]
    out = {}
    for n, record in nets(body).items():
        anchor = joint(record['joint'])
        x = moving.Cloth(record, anchor, here, there, lambda j: move[joint(j)], joint, [ovals[k] for k in record['groups']])
        x.settings, out[True, n] = moving.FIRM.get(anchor, moving.FIRM[None]), x
    first = writer.BASE_JOINTS
    chains = sorted(strings(body).items(), key=lambda x: (-len(x[1]['points']), x[0]))[:writer.MAX_STRINGS]
    for n, record in sorted(chains):                                        # the shortest stay fixed, if there are too many
        anchor = joint(record['joint'])
        out[False, n] = moving.String(record, first, anchor, there, move[anchor], [ovals[k] for k in record['groups']],
                                      here[HEAD][1][2])
        first += len(record['points'])
    return out


def on_string(body, i, owner, stock, there, move):
    """{vertex: (place, normal, uv, weights)} of a part on a string, in the space of the joint it hangs on"""
    turn, at = there[body.space(i)]
    uvs, normals, skins, out = body.field(i, 5), body.field(i, 3), body.skin(i), {}
    here = g1m_skel.world(stock)[owner.anchor]
    for v, p in body.field(i, 0).items():
        sums = collections.defaultdict(float)
        for j, w in skins[v]:
            sums[owner.number.get(j) or twin(body.skeleton, j)] += w
        total = sum(sums.values())
        way = moving.mean(lambda j: move[j if j < writer.BASE_JOINTS else owner.anchor], list(sums.items()))
        p = tuple(a + b + c for a, b, c in zip(at, g1m_skel.qrot(turn, p[:3]), way))
        n = g1m_skel.qrot(moving.back(here[0]), g1m_skel.qrot(turn, normals[v][:3]))
        out[v] = (moving.into(here, p), writer.unit(n), uvs[v][:2],
                  [(j, w / total) for j, w in sorted(sums.items(), key=lambda x: -x[1])])
    return out


def line(table, y):
    """second column of a falling table at height y"""
    for (y0, a), (y1, b) in zip(table, table[1:]):
        if y >= y1:
            return a + (b - a) * min(1.0, max(0.0, (y0 - y) / (y0 - y1)))
    return table[-1][1]


def hang_tail(points, row):
    """WO3U keeps the tail far behind the legs at rest and lets it fall in the game.  Here it is stiff, so the net gets
    the fallen shape: the rows follow each other along TAIL_LINE, a little closer than in the source."""
    rows, out = [points[i:i + row] for i in range(0, len(points), row)], []
    y, old = None, None
    for r in rows:
        mid = r[row // 2]
        if old is None:
            y = mid[1]
        else:
            left = TAIL_LENGTH * sum((a - b) ** 2 for a, b in zip(mid, old)) ** 0.5
            while left > 0:                                                  # walk down the line by the same length
                dz = line(TAIL_LINE, y - 1.0) - line(TAIL_LINE, y)
                y, left = y - 1.0, left - (1.0 + dz * dz) ** 0.5
        old = mid
        wide = max(abs(p[0]) for p in r)
        shrink = min(1.0, TAIL_WIDEST / wide)
        # the edges curl around the legs a little, as the first rows do in the source
        out += [(p[0] * shrink, y, line(TAIL_LINE, y) + 6.0 * (p[0] * shrink / TAIL_WIDEST) ** 2) for p in r]
    return out


def coat_skin(x, y):
    """weights of a tail vertex: up and down between two joints of the coat, left and right between both chains"""
    k = next((k for k in range(len(COAT) - 1) if y >= COAT[k + 1][0]), len(COAT) - 2)
    (y0, *upper), (y1, *lower) = COAT[k], COAT[k + 1]
    down = min(1.0, max(0.0, (y0 - y) / (y0 - y1)))
    right = min(1.0, max(0.0, (x + COAT_SIDE) / (2 * COAT_SIDE)))
    out = collections.defaultdict(float)
    for pair, a in ((upper, 1 - down), (lower, down)):
        for j, b in zip(pair, (1 - right, right)):
            out[j] += a * b
    return [(j, w) for j, w in out.items() if w > 1e-4]


def cloth_place(fields, v, points):
    """A 4 x 4 net of points with weights, or a fixed place."""
    place, rows, slope, names = fields
    if max(map(abs, slope[v])) < 1e-6:
        return None
    x = [0.0, 0.0, 0.0]
    for r in range(4):
        for c in range(4):
            f = rows[v][r] * place[v][c]
            if f:
                x = [a + f * b for a, b in zip(x, points[names[r][v][c]])]
    return x


def shifts(stock, skeleton):
    """{DW6 joint: how far the skin on it moves}; joints without a twin move with their parent"""
    here, there = g1m_skel.world(stock), g1m_skel.world(skeleton)
    source, out = {}, {}
    for j, k in TWIN.items():
        source.setdefault(k, j)
    for b in stock.bones[:writer.BASE_JOINTS]:
        if b.id in source:
            out[b.id] = tuple(p - q for p, q in zip(here[b.id][1], there[source[b.id]][1]))
        else:
            out[b.id] = out.get(b.parent, (0.0, 0.0, 0.0))
    for j in FEET:                                  # the sole stays on the ground
        out[j] = out[j][0], 0.0, out[j][2]
    return out


def pieces(body, stock, page):
    """page = (width, height, [DXT5 blocks]).
    -> [(see-through?, gloss, {vertex: (place, normal, uv, [(DW6 joint, weight)])}, triangles)] for the writer"""
    there, move = g1m_skel.world(body.skeleton), shifts(stock, body.skeleton)
    count, raw = body.sections[0x10001]
    gloss = [struct.unpack_from('<f', raw, 4 + 64 * k + 44)[0] for k in range(count)]
    loose, out = {} if not LOOSE else owners(body, stock, there, move), []
    points_of = {} if LOOSE else cloths(body)
    for shader, number, ids in body.groups[0][1]:
        for i in ids:
            uvs, normals, triangles = body.field(i, 5), body.field(i, 3), body.triangles(i)
            vertices = {}
            owner = loose.get((shader.startswith(CLOTH), number))
            if isinstance(owner, moving.String):
                out.append((writer.see_through(page, uvs, triangles), gloss[body.submeshes[i][3]],
                            on_string(body, i, owner, stock, there, move), triangles, owner))
                continue
            if owner:
                keys = [(0, 0), (1, 0), (7, 0), (10, 1), (3, 0), (5, 0), *moving.NAMES]
                fields = {k: body.field(i, *k) for k in keys}
                for v in uvs:
                    vertices[v] = owner.vertex({k: f[v] for k, f in fields.items()}, body.palettes[body.submeshes[i][2]])
                    vertices[v][10, 0] = (255,) * 4
                clear = writer.see_through(page, uvs, triangles)
                out.append((clear, gloss[body.submeshes[i][3]], vertices, triangles, owner))
                continue
            if number >= 0 and shader.startswith(CLOTH):
                joint, row, points = points_of[number]
                turn, at = there[joint]
                world = lambda p: tuple(a + b for a, b in zip(at, g1m_skel.qrot(turn, p)))  # noqa: B023,E731
                points = [world(p) for p in points]
                if number == TAIL:
                    points = hang_tail(points, row)
                place = body.field(i, 0)
                fields = place, body.field(i, 1), body.field(i, 10, 1), [body.field(i, *k) for k in
                                                                         ((2, 0), (4, 0), (11, 0), (5, 5))]
                for v in place:
                    p = cloth_place(fields, v, points)
                    if p is None:
                        p = world(place[v][:3])
                    if number == TAIL:
                        skin, by = coat_skin(p[0], p[1]), move[HIP]
                    else:
                        by = move[HEAD]
                        y = p[1] + by[1]
                        w = min(1.0, max(0.0, (y - HAIR_LOW) / (HAIR_TOP - HAIR_LOW)))
                        skin = [(j, x) for j, x in ((HEAD, w), (CHEST, 1.0 - w)) if x > 0]
                        by = by[0], by[1], by[2] - HAIR_BACK * min(1.0, max(0.0, (HAIR_TOP - y) / 25.0))
                    vertices[v] = tuple(a + b for a, b in zip(p, by)), (0.0, 1.0, 0.0), uvs[v][:2], skin
                writer.cloth_normals(vertices, triangles)
                triangles = writer.both_sides(vertices, triangles)
            else:
                place, skins = body.field(i, 0), body.skin(i)
                for v, p in place.items():
                    sums = collections.defaultdict(float)
                    for j, w in skins[v]:
                        sums[twin(body.skeleton, j)] += w
                    total = sum(sums.values())
                    skin = sorted(((j, w / total) for j, w in sums.items()), key=lambda x: -x[1])
                    p = tuple(p[k] + sum(w * move[j][k] for j, w in skin) for k in range(3))
                    vertices[v] = p, writer.unit(normals[v][:3]), uvs[v][:2], skin
            # the brows have holes, but the source does not mark them
            clear = body.submeshes[i][0] & 8 or writer.see_through(page, uvs, body.triangles(i))
            out.append((bool(clear), gloss[body.submeshes[i][3]], vertices, triangles))
    return out


def colour_page(d):
    """(width, height, [blocks of each level]); the source has one level, the others are made here"""
    table = struct.unpack_from('<I', d, 12)[0]
    at = table + struct.unpack_from('<I', d, table)[0]
    if d[:8] != b'GT1G0600' or d[at + 1] != 0x5B or d[at + 2] not in (0xA9, 0xAA):
        raise ValueError('not a DXT5 page of 512 or 1024 x 1024')
    w, h = 1 << (d[at + 2] & 15), 1024
    at += 8 + struct.unpack_from('<I', d, at + 8)[0]
    top = writer.solid(d[at:at + w * h])
    rgba = g1t_dump.decode('dxt5', w, h, top)
    levels = g1t_write.mip_chain(w, h, [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)], 128)
    return w, h, [top] + [g1t_write.encode_dxt5(*x) for x in levels[1:]]


def texture(levels):
    """GT1G 0500, as in the stock bodies with one page"""
    body = struct.pack('<I4BI', 4, len(levels) << 4, 8, 0xA9 if len(levels[0]) == 512 * 1024 else 0xAA, 0, 0x00211000) + b''.join(levels)
    return b'GT1G0500' + struct.pack('<6I', 32 + len(body), 32, 1, 0, 0, 1) + body


def main(a):
    if len(a) == 4 and a[0] == 'make':
        if any(wo3u.index(a[1], '000')[i][1] != wo3u.KNOWN[i][0] for i in (BODY, TEXTURE)):
            print('this version of Warriors Orochi 3 Ultimate has other entry numbers')
            return 1
        with open(a[2], 'rb') as f:
            stock = f.read()
        source = Body(wo3u.read_entry(a[1], '000', BODY))
        page = colour_page(wo3u.read_entry(a[1], '000', TEXTURE))
        body = writer.build(pieces(source, g1m_skel.parse(stock)[0], page), stock)
        page = texture(page[2])
        report = writer.check(body, page, stock)
        os.makedirs(a[3], exist_ok=True)
        for name, d in (('body.g1m', body), ('texture.g1t', page)):
            with open(os.path.join(a[3], name), 'wb') as f:
                f.write(d)
    elif len(a) == 3 and a[0] == 'check':
        report = writer.check(*(open(p, 'rb').read() for p in
                                (os.path.join(a[2], 'body.g1m'), os.path.join(a[2], 'texture.g1t'), a[1])))
    else:
        print(__doc__)
        return 2
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
