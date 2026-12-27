"""An evolution body of Dynasty Warriors: Strikeforce (PS3) as an extra outfit for Dynasty Warriors 6: writes
body.g1m and texture.g1t.

  python -I tools/strikeforce/sf_outfit.py make  <iso> <body entry> <DW6 body .g1m> <out folder> [--colour 1-4]
                                                                                                [--hair head|neck|chest]
  python -I tools/strikeforce/sf_outfit.py check <DW6 body .g1m> <out folder>
  <body entry> = tools/ps3/strikeforce.py list.  <DW6 body .g1m> = the same officer's own stock body.

Both sources are the player's own files; what this writes is game data and must never be committed.

The body keeps the DW6 officer's skeleton and rest pose.  Strikeforce has the same skeleton under other joint numbers
(docs/re/import_multiraid2.md, section 2.2), so the mesh only gets new numbers.  The writer and the checks are those of
tools/dw8/dw8_outfit.py; this adds the second texture page, the shading of the source and the vertex colours.
Cloth and swinging parts (hair, plumes, tails) are written as ordinary parts in their rest place, stiff on the joint
they hang from.  What hangs from the head stays with the head (--hair head) or goes over to the neck or the chest
below it, which turn less against the back.  Without --hair, HAIR decides.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', x) for x in ('dw8', 'ps3', 'anim', 'weapon', 'g1t')]
import dw8_outfit as writer  # noqa: E402
import empires  # noqa: E402
import g1m_ps3  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import strikeforce  # noqa: E402

PLACE, WEIGHTS, SLOTS, NORMAL, COLOUR, UV = (0, 0), (1, 0), (2, 0), (3, 0), (10, 0), (5, 0)

PLATES = 65, 66                             # shoulder plates: 3-10 units from their DW6 twins, 95 and 96
# Evolved bodies (archive entries) whose hair lies better on the back when it leaves the head, measured in the officer's own
# stance, run and three attacks: fewer points inside the body, or a smaller change of the distance to it.
HAIR = {1353: 'neck', 1363: 'chest', 1413: 'neck', 1443: 'neck', 1473: 'chest', 1483: 'chest', 1583: 'neck', 1623: 'neck'}
HANGS = {'head': writer.HEAD, 'neck': 21, 'chest': writer.CHEST}
BEHIND = 2.0                                # how far apart the layers of one cloth can lie
BAND = 5.0, -45.0                           # the band around the head joint in which hair goes over to the other joint

Piece = collections.namedtuple('Piece', 'alpha light page vertices triangles colours')


def loose_records(m):
    """([(joint, [points])] of the cloths, [joint] of the swinging parts) of a converted body.  The points of a cloth are
    in the space of its joint.  The joint of a swinging part is the one it hangs from; its vertices can be in the space of
    another one, the second word of the palette (Gan Ning, Dong Zhuo).  Joints have their Strikeforce numbers."""
    cloths, strings = [], []
    for name, _, d in m['chunks']:
        if name != 'ONUN':
            continue
        p = 4
        for _ in range(struct.unpack_from('<I', d, 0)[0]):
            kind, _, size, count = struct.unpack_from('<HHII', d, p)
            q = p + 12
            for _ in range(count):
                if kind == 1:
                    joint, points, shapes, a, b, c = struct.unpack_from('<6I', d, q)
                    cloths.append((joint, [struct.unpack_from('<3f', d, q + 0x54 + 16 * i) for i in range(points)]))
                    q += 0x54 + points * 40 + shapes * 0x30 + 4 * (a + b + c)
                elif kind == 2:
                    joint, _, points, shapes = struct.unpack_from('<iiII', d, q)
                    strings.append(joint)
                    q += 0x40 + points * 32 + shapes * 4
            if q != p + size:
                raise ValueError('a list of loose parts of kind %d has an unexpected size' % kind)
            p = q
    return cloths, strings


def cloth_place(a, points):
    """(place, normal) of a cloth vertex in the space of its joint, as the game's shader ActionRCSTD works them out: 4 x 4
    points of the net with weights, or fixed.  The normal's fourth value keeps the layers of one net apart (front, lining,
    trimmings).  Without it they lie at one depth and flicker."""
    if max(map(abs, a[10, 1])) < 1e-6:
        return a[PLACE][:3], a[NORMAL][:3]
    x, u, v = [0.0] * 3, [0.0] * 3, [0.0] * 3
    for row, slope, ids in zip(a[1, 0], a[10, 1], (a[2, 0], a[4, 0], a[11, 0], a[5, 5])):
        for column, across, i in zip(a[PLACE], a[7, 0], ids):
            q = points[i]
            x = [p + row * column * r for p, r in zip(x, q)]
            u = [p + row * across * r for p, r in zip(u, q)]
            v = [p + slope * column * r for p, r in zip(v, q)]
    out = v[1] * u[2] - v[2] * u[1], v[2] * u[0] - v[0] * u[2], v[0] * u[1] - v[1] * u[0]
    n = a[NORMAL]
    return tuple(p + n[3] * o for p, o in zip(x, out)), tuple(n[0] * p + n[1] * q + n[2] * o for p, q, o in zip(u, v, out))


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
            if not mm or dot(n, m) > -0.5 * math.sqrt(nn * mm) or abs(dot([b - a for a, b in zip(p, point)], m)) > BEHIND * math.sqrt(mm):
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


def joint_map(skeleton, stock_skeleton):
    """{Strikeforce joint: DW6 joint} for every joint of the body; a joint of its own goes to its nearest shared parent."""
    stray = writer.strays(stock_skeleton)
    out = {skeleton.index[a]: stray.get(b, b) for a, b in strikeforce.WEIGHTS.items()}
    for b in skeleton.bones:
        if b.id not in out:
            out[b.id] = out[b.parent]
    return out


def hang(joint, y, places, hair):
    """Weights of a point of a loose part, stiff for now."""
    if joint != writer.HEAD or HANGS[hair] == joint:
        return [(joint, 1.0)]
    top, low = (places[joint][1][1] + x for x in BAND)
    w = min(1.0, max(0.0, (y - low) / (top - low)))
    return [(j, x) for j, x in ((joint, w), (HANGS[hair], 1.0 - w)) if x > 0]


def pieces(source, stock_skeleton, hair):
    """The draws of a converted Strikeforce body, bound to the DW6 joints."""
    m = g1m_write.parse(source)
    cloths, strings = loose_records(m)
    s, skeleton = g1m_write.sections(m), g1m_skel.parse(source)[0]
    there, here = g1m_skel.world(skeleton), g1m_skel.world(stock_skeleton)
    joint, shift = joint_map(skeleton, stock_skeleton), {}
    own = {skeleton.index[a] for a in strikeforce.WEIGHTS if a not in PLATES}
    for b in skeleton.bones:                    # plates and joints of its own keep their place at the parent
        if b.id in own:
            shift[b.id] = tuple(p - q for p, q in zip(here[joint[b.id]][1], there[b.id][1]))
        else:
            shift[b.id] = shift[b.parent]

    def loose(j, p, anchor):
        """(place, weights) of a point of a loose part, given in the space of joint j.  It hangs from the joint anchor."""
        turn, at = there[j]
        p = tuple(a + b + c for a, b, c in zip(g1m_skel.qrot(turn, p), at, shift[j]))
        return p, hang(joint[anchor], p[1], here, hair)

    buffers, out = {}, []
    for e in s[0x10009][0]['entries']:
        for i in e['ids']:
            x = s[0x10008][i]
            if x[1] not in buffers:
                buffers[x[1]] = g1m_write.decode_vertices(s[0x10004][x[1]], s[0x10005][x[1]])
            strip = s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]]
            palette, vertices, colours = [p[2] for p in s[0x10006][x[2]]], {}, {}
            kind = (e['type'] >> 16 or e['type']) if e['ext'] >= 0 else 0
            triangles, cloth = g1m_write.strip_triangles(strip), kind == 1
            if kind not in (0, 1, 2):
                raise ValueError('a mesh group of type %#x' % e['type'])
            for v in sorted(set(strip)) if cloth else ():
                a, (own, points) = buffers[x[1]][v], cloths[e['ext']]
                j = skeleton.index[own]
                place, normal = cloth_place(a, points)
                place, skin = loose(j, place, j)
                vertices[v] = place, writer.unit(g1m_skel.qrot(there[j][0], normal)), a[UV], skin
                colours[v] = tuple(a[COLOUR])
            if cloth:
                backs, top = {}, max(vertices) + 1
                for t in lone_sides({v: a[0] for v, a in vertices.items()}, triangles):
                    triangles.append(tuple(backs.setdefault(v, top + len(backs)) for v in (t[0], t[2], t[1])))
                for v, b in backs.items():
                    place, normal, uv, skin = vertices[v]
                    vertices[b], colours[b] = (place, tuple(-q for q in normal), uv, skin), colours[v]
            for v in sorted(set(strip)) if kind == 2 else ():
                a, j = buffers[x[1]][v], s[0x10006][x[2]][0][1]
                place, skin = loose(j, a[PLACE][:3], skeleton.index[strings[e['ext']]])
                vertices[v] = place, writer.unit(g1m_skel.qrot(there[j][0], a[NORMAL][:3])), a[UV], skin
                colours[v] = tuple(a[COLOUR])
            for v in () if kind else sorted(set(strip)):
                a, sums, place = buffers[x[1]][v], collections.defaultdict(float), list(buffers[x[1]][v][PLACE])
                w = list(a[WEIGHTS])
                w.append(1.0 - sum(w))
                for slot, weight in zip(a[SLOTS], w):
                    if weight > 1e-4:
                        j = palette[slot // 3]
                        sums[joint[j]] += weight
                        place = [p + weight * q for p, q in zip(place, shift[j])]
                total = sum(sums.values())
                skin = sorted(((j, x / total) for j, x in sums.items()), key=lambda x: -x[1])
                vertices[v] = tuple(place), writer.unit(a[NORMAL]), a[UV], skin
                colours[v] = tuple(a[COLOUR])
            page = s[0x10002][x[6]]['tex'][0][0]
            out.append(Piece(bool(x[0] & 8), s[0x10001]['blocks'][x[3]], page, vertices,
                             triangles, colours))
    return out


def build(source, stock, hair='head'):
    """The G1M of tools/dw8/dw8_outfit.py, with the pages, lights and vertex colours of the source put in."""
    parts = pieces(source, g1m_skel.parse(stock)[0], hair)
    order = [p for alpha in (False, True) for p in parts if p.alpha == alpha]
    m = g1m_write.parse(writer.build([(p.alpha, p.light['power'], p.vertices, p.triangles) for p in order], stock))
    s, count = g1m_write.sections(m), len(order)
    draws, first = s[0x10008], {}
    if len(draws) != 2 * count:
        raise ValueError('unexpected draws')
    pages, lights = sorted({p.page for p in order}), []
    for p in order:
        if p.light not in lights:
            lights.append(p.light)
    s[0x10001]['blocks'][:] = lights
    s[0x10002][:] = [dict(s[0x10002][0], tex=[[page, 0, 1, 4, 4, 4]]) for page in pages]
    for i, x in enumerate(draws):
        x[3], x[6] = lights.index(order[i % count].light), pages.index(order[i % count].page)
    for p, x in zip(order, draws):
        first.setdefault(x[1], []).append((x[10], p))
    for b, runs in first.items():
        buffer, layout = s[0x10004][b], s[0x10005][b]
        vertices = g1m_write.decode_vertices(buffer, layout)
        for at, p in runs:
            for k, v in enumerate(sorted({v for t in p.triangles for v in t})):
                vertices[at + k][COLOUR] = p.colours[v]
        buffer['data'] = g1m_write.encode_vertices(vertices, layout, buffer['stride'])
    g1m_write.chunk(m, 'FM1G')[:] = writer.counts(m)
    return g1m_write.write(m)


def texture(blob):
    """GT1G 0500 with all pages.  Strikeforce has no smaller copies (mips); they are made here as in the stock files."""
    entries = []
    for w, h, kind, blocks in strikeforce.textures(blob):
        if kind != 'DXT5' or len(blocks) != w * h:
            raise ValueError('a page is not DXT5')
        pixels = g1t_dump.decode('dxt5', w, h, blocks)
        levels = g1t_write.mip_chain(w, h, [tuple(pixels[i:i + 4]) for i in range(0, 4 * w * h, 4)], 128)
        data = writer.solid(blocks) + b''.join(g1t_write.encode_dxt5(*x) for x in levels[1:])
        entries.append(struct.pack('<4BI', len(levels) << 4, 8, (h.bit_length() - 1) << 4 | w.bit_length() - 1, 0,
                                   0x00211000) + data)
    offsets, at = [], 4 * len(entries)
    for e in entries:
        offsets.append(at)
        at += len(e)
    n = len(entries)
    table = 28 + 4 * n
    return (b'GT1G0500' + struct.pack('<5I', table + at, table, n, 0, 0) + struct.pack('<%dI' % n, *[1] * n)
            + struct.pack('<%dI' % n, *offsets) + b''.join(entries))


def single(tex, page):
    """One page of a texture file as a file of its own: what the checks of dw8_outfit.py expect."""
    table, count = struct.unpack_from('<2I', tex, 12)
    offsets = [*struct.unpack_from('<%dI' % count, tex, table), len(tex) - table]
    return one_page(tex[table + offsets[page]:table + offsets[page + 1]])


def one_page(entry):
    return b'GT1G0500' + struct.pack('<7I', 36 + len(entry), 32, 1, 0, 0, 1, 4) + entry


def check(body, tex, stock):
    """The checks of dw8_outfit.py for the body and each page, then what this tool adds."""
    pages = list(g1t_dump.textures(tex))
    reports = [writer.check(body, single(tex, k), stock) for k in range(len(pages))]
    s = g1m_write.sections(g1m_write.parse(body))
    if struct.unpack_from('<I', tex, 8)[0] != len(tex):
        raise ValueError('the size of the texture file')
    if sorted(t[0] for x in s[0x10002] for t in x['tex']) != list(range(len(pages))):
        raise ValueError('pages and materials do not fit')
    return dict(reports[0], **{'texture bytes': len(tex), 'page': [r['page'] for r in reports],
                               'draws per page': dict(collections.Counter(
                                   s[0x10002][x[6]]['tex'][0][0] for x in s[0x10008][:len(s[0x10008]) // 2]))})


def main(a):
    colour, hair = 1, None
    if '--hair' in a[:-1]:
        k = a.index('--hair')
        hair = a[k + 1]
        del a[k:k + 2]
    if '--colour' in a[:-1]:
        k = a.index('--colour')
        colour = int(a[k + 1])
        del a[k:k + 2]
    if len(a) == 5 and a[0] == 'make' and 1 <= colour <= 4 and hair in (None, *HANGS):
        archive, entry = empires.Archive(a[1]), int(a[2])
        with open(a[3], 'rb') as f:
            stock = f.read()
        body = build(g1m_ps3.convert_g1m(archive.load(entry)), stock,
                     hair or HAIR.get(entry, 'head'))
        page = texture(archive.load(entry + colour))
        report = check(body, page, stock)
        os.makedirs(a[4], exist_ok=True)
        for name, d in (('body.g1m', body), ('texture.g1t', page)):
            with open(os.path.join(a[4], name), 'wb') as f:
                f.write(d)
    elif len(a) == 3 and a[0] == 'check':
        report = check(*(open(p, 'rb').read() for p in
                         (os.path.join(a[2], 'body.g1m'), os.path.join(a[2], 'texture.g1t'), a[1])))
    else:
        print(__doc__)
        return 2
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
