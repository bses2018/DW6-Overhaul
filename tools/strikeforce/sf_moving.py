"""Capes, robes and hair that move for an evolution body of Dynasty Warriors: Strikeforce (PS3) in Dynasty Warriors 6:
writes body.g1m and texture.g1t like sf_outfit.py, but its cloths and swinging parts are DW6's own moving cloth and strings.

  python -I tools/strikeforce/sf_moving.py make  <iso> <body entry> <DW6 body .g1m> <out folder> [--colour 1-4]
                                                                                [--settings source|stock|usual]
  python -I tools/strikeforce/sf_moving.py check <DW6 body .g1m> <out folder>
  <body entry> = tools/ps3/strikeforce.py list.  <DW6 body .g1m> = the same officer's own stock body.

Both sources are the player's own files; what this writes is game data and must never be committed.

Strikeforce keeps moving parts in records of DW6's own layout (docs/re/import_multiraid2.md, section 3.3).  Points, links,
settings and collision shapes stay as they are; only the joints get their DW6 numbers and places.  With --settings stock a
cloth takes its settings (gravity, drag, stiffness) from the one that the stock body has on the same joint, with --settings
usual from moving.CLOTHS (stock cloths of other officers on such a joint).  Without the option, choice() decides.
Nets of more than 40 points, more than DW6's shader can take, get fewer rows and columns (tools/dw8/moving.py).
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import sf_outfit  # noqa: E402
import empires  # noqa: E402  (sf_outfit sets the paths)
import g1m_ps3  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import moving  # noqa: E402
import strikeforce  # noqa: E402

writer = sf_outfit.writer
COLOUR, PLACE, NORMAL, WEIGHTS, SLOTS, UV = (sf_outfit.COLOUR, sf_outfit.PLACE, sf_outfit.NORMAL, sf_outfit.WEIGHTS,
                                             sf_outfit.SLOTS, sf_outfit.UV)

# Whose settings a cloth gets: chosen from the number of frames in which it is stretched over 1.5 times, in stance, run,
# attacks, fall and jump (docs/re/import_multiraid2.md, 3.3).  Sleeves, capes and hair hold their shape best with the usual
# ones, cloth at the hip with Strikeforce's.  The exceptions, by archive entry: one word, or one for each cloth.
SETTINGS = {1263: 'usual', 1303: 'source', 1393: ('stock', 'source'), 1423: 'usual', 1463: 'usual', 1473: 'stock',
            1553: 'stock'}
# Yuan Shao: one group of 61 shapes, down to the fingers, throws his cape to the front in the stance.  He gets the shapes of
# his stock cape, which fit this skeleton.
STOCK_SHAPES = {1653}

Part = collections.namedtuple('Part', 'alpha light page vertices triangles colours owner')      # owner: String, Cloth, None


def shapes(chunk, joint, there, here, shift):
    """The groups of collision shapes of an LLOC chunk as records of the DW6 body."""
    out, p = [], 4
    for _ in range(struct.unpack_from('<I', chunk)[0]):
        q = p + 12
        for _ in range(struct.unpack_from('<I', chunk, p + 8)[0]):
            name, n = struct.unpack_from('<2I', chunk, q)
            q, group = q + 8, []
            for _ in range(n):
                kind, own, other = struct.unpack_from('<Iii', chunk, q)
                if name != 1 or other != -1:
                    raise ValueError('an unknown group or shape')
                new = here[joint[own]]
                d = struct.pack('<Iii', kind, joint[own], -1) + chunk[q + 12:q + 32]
                for k in range(3):                      # the axes, already times the half sizes
                    axis = g1m_skel.qrot(there[own][0], struct.unpack_from('<3f', chunk, q + 32 + 16 * k))
                    d += struct.pack('<4f', *g1m_skel.qrot(moving.back(new[0]), axis), 0.0)
                middle = moving.out_of(there[own], struct.unpack_from('<3f', chunk, q + 80))
                group.append(d + struct.pack('<4f', *moving.into(new, tuple(a + b for a, b in zip(middle, shift[own]))), 1.0))
                q += 0x60
            out.append(group)
        p += struct.unpack_from('<I', chunk, p + 4)[0]
    return out


def shifts(skeleton, joint, there, here):
    """{Strikeforce joint: way to its DW6 place}; plates and joints of its own keep their place at the parent."""
    own, out = {skeleton.index[a] for a in strikeforce.WEIGHTS if a not in sf_outfit.PLATES}, {}
    for b in skeleton.bones:
        out[b.id] = tuple(p - q for p, q in zip(here[joint[b.id]][1], there[b.id][1])) if b.id in own else out[b.parent]
    return out


def stock_shapes(stock, joint):
    """The groups of shapes that always count (id 1) of the stock body's cloth on a joint, as raw records."""
    m = g1m_write.parse(stock)
    chunk, groups, q = g1m_write.chunk(m, 'LLOC'), [], 16
    for _ in range(struct.unpack_from('<I', chunk, 12)[0]):
        name, n = struct.unpack_from('<2I', chunk, q)
        groups.append((name, [chunk[q + 8 + 96 * k:q + 104 + 96 * k] for k in range(n)]))
        q += 8 + 96 * n
    cloth = next(x for x in moving.parse(g1m_write.chunk(m, 'ONUN'))[0] if x['joint'] == joint)
    return [groups[k][1] for k in cloth['groups'] if groups[k][0] == 1]


def choice(which, number, joint):
    """'source', 'stock' or 'usual' for a cloth; which = a value of SETTINGS or None."""
    if isinstance(which, tuple):
        return which[number]
    return which or ('source' if joint == moving.HIP else 'usual')


def parts(source, stock_skeleton, stock_onun=None, which='source'):
    """The draws of sf_outfit.pieces; those of cloths and strings are bound to their record and stay in its space.
    stock_onun: chunk ONUN of the stock body, to take settings from.  which: see choice()."""
    m, skeleton = g1m_write.parse(source), g1m_skel.parse(source)[0]
    if list(skeleton.index) != list(range(len(skeleton.bones))):
        raise ValueError('joint numbers that are not places')
    s, there, here = g1m_write.sections(m), g1m_skel.world(skeleton), g1m_skel.world(stock_skeleton)
    joint = sf_outfit.joint_map(skeleton, stock_skeleton)
    shift = shifts(skeleton, joint, there, here)
    cloths, strings = moving.parse(g1m_write.chunk(m, 'ONUN'))
    own = moving.settings(g1m_write.chunk(m, 'ONUN'))
    groups = shapes(g1m_write.chunk(m, 'LLOC'), joint, there, here, shift)
    instead = {}
    if stock_onun:
        instead = {x['joint']: y for x, y in zip(moving.parse(stock_onun)[0], moving.settings(stock_onun)[0])}
    owners, first = {}, moving.BASE_JOINTS
    for n, x in enumerate(strings):
        a = x['joint']
        owners[2, n] = part = moving.String({'points': [(p[0], *p[4:7]) for p in x['points']]}, first, joint[a], there, shift[a],
                                            [], 0.0)
        part.shapes = [groups[k] for k in x['groups']]
        part.settings = own[1][n]
        first += len(x['points'])
    for n, x in enumerate(cloths):
        record = {'joint': x['joint'], 'palette': [p[2] for p in s[0x10006][x['palette']]],
                  'points': [p[:3] for p in x['places']], 'links': [k[:4] for k in x['links']],
                  'pins': [p[:3] + p[4:13] for p in x['pins']]}
        owners[1, n] = part = moving.Cloth(record, joint[x['joint']], here, there, lambda _, a=x['joint']: shift[a], joint.get,
                                           [groups[k] for k in x['groups']], False)
        take = choice(which, n, part.anchor)
        part.settings = {'usual': None, 'stock': instead.get(part.anchor, own[0][n]), 'source': own[0][n]}[take]
    rigid = sf_outfit.pieces(source, stock_skeleton, 'head')
    draws = [(e, i) for e in s[0x10009][0]['entries'] for i in e['ids']]
    if len(rigid) != len(draws):
        raise ValueError('the draws of sf_outfit.pieces')
    out, buffers = [], {}
    for piece, (e, i) in zip(rigid, draws):
        kind = (e['type'] >> 16 or e['type']) if e['ext'] >= 0 else 0
        if not kind:
            fixed = {v: (*x[:3], rootless(x[3])) for v, x in piece.vertices.items()}
            out.append(Part(piece.alpha, piece.light, piece.page, fixed, piece.triangles, piece.colours, None))
            continue
        x, owner = s[0x10008][i], owners[kind, e['ext']]
        if x[1] not in buffers:
            buffers[x[1]] = g1m_write.decode_vertices(s[0x10004][x[1]], s[0x10005][x[1]])
        strip = s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]]
        palette, vertices, colours = s[0x10006][x[2]], {}, {}
        for v in sorted(set(strip)):
            a = buffers[x[1]][v]
            colours[v] = tuple(a[COLOUR])
            vertices[v] = (owner.vertex(a, [p[2] for p in palette]) if kind == 1 else
                           swinging(owner, a, palette, there, here, shift, joint))
        # the faces of the source: where both sides show, it has both
        out.append(Part(piece.alpha, piece.light, piece.page, vertices, g1m_write.strip_triangles(strip), colours, owner))
    return out


def rootless(skin):
    """Weights without the root joint, which no stock body uses: it stays behind when the officer moves (two points of Zhang
    He's hair have 5 % of it)."""
    rest = [(j, w) for j, w in skin if j]
    total = sum(w for _, w in rest)
    return skin if len(rest) in (0, len(skin)) else [(j, w / total) for j, w in rest]


def swinging(owner, a, palette, there, here, shift, joint):
    """(place, normal, uv, [(DW6 joint, weight)]) of a vertex of a string, in the space of the joint it hangs from.  Where it
    is fixed it can follow other joints too: Gan Ning's bell cords swing from the chest, but end at the hip."""
    turn, at = there[palette[0][1]]
    p = tuple(x + y + z for x, y, z in zip(g1m_skel.qrot(turn, a[PLACE][:3]), at, shift[palette[0][1]]))
    n = g1m_skel.qrot(moving.back(here[owner.anchor][0]), g1m_skel.qrot(turn, a[NORMAL][:3]))
    sums, w = collections.defaultdict(float), list(a[WEIGHTS])[:3]
    for slot, weight in zip(a[SLOTS], w + [1.0 - sum(w)]):
        if weight > 1e-4:
            j = palette[slot // 3][2]
            sums[owner.number.get(j, joint[j])] += weight
    total = sum(sums.values())
    return (moving.into(here[owner.anchor], p), writer.unit(n), a[UV],
            [(j, x / total) for j, x in sorted(sums.items(), key=lambda x: -x[1])])


def build(source, stock, which='source', own_shapes=False):
    """The G1M of tools/dw8/dw8_outfit.py, with the pages, lights and vertex colours of the source put in."""
    draws = parts(source, g1m_skel.parse(stock)[0],
                  g1m_write.chunk(g1m_write.parse(stock), 'ONUN'), which)
    owners = list(dict.fromkeys(p.owner for p in draws if p.owner))
    if own_shapes:
        for x in owners:
            if isinstance(x, moving.Cloth):
                x.shapes = stock_shapes(stock, x.anchor)
    # the order in which the writer stores them
    order = [p for alpha in (False, True) for p in draws if not p.owner and p.alpha == alpha]
    order += [p for x in owners for p in draws if p.owner is x]
    m = g1m_write.parse(writer.build([(p.alpha, p.light['power'], p.vertices, p.triangles) + ((p.owner,) if p.owner else ())
                                      for p in order], stock))
    s, count = g1m_write.sections(m), len(order)
    pages, lights, runs = sorted({p.page for p in order}), [], {}
    if len(s[0x10008]) != 2 * count:
        raise ValueError('unexpected draws')
    for p in order:
        if p.light not in lights:
            lights.append(p.light)
    s[0x10001]['blocks'][:] = lights
    s[0x10002][:] = [dict(s[0x10002][0], tex=[[page, 0, 1, 4, 4, 4]]) for page in pages]
    for i, x in enumerate(s[0x10008]):
        p = order[i % count]
        x[3], x[6] = lights.index(p.light), pages.index(p.page)
        if i < count:
            runs.setdefault(x[1], []).append((x, p))
    for b, both in runs.items():
        buffer, layout = s[0x10004][b], s[0x10005][b]
        vertices = g1m_write.decode_vertices(buffer, layout)
        for x, p in both:
            used = sorted({v for t in p.triangles for v in t})
            if x[11] != len(used):
                raise ValueError('the vertices of a draw')
            for k, v in enumerate(used):
                vertices[x[10] + k][COLOUR] = p.colours[v]
        buffer['data'] = g1m_write.encode_vertices(vertices, layout, buffer['stride'])
    g1m_write.chunk(m, 'FM1G')[:] = writer.counts(m)
    return g1m_write.write(m)


def main(a):
    colour, which = 1, None
    if '--settings' in a[:-1]:
        k = a.index('--settings')
        which = a[k + 1]
        del a[k:k + 2]
    if '--colour' in a[:-1]:
        k = a.index('--colour')
        colour = int(a[k + 1])
        del a[k:k + 2]
    if len(a) == 5 and a[0] == 'make' and 1 <= colour <= 4 and which in (None, 'source', 'stock', 'usual'):
        archive, entry = empires.Archive(a[1]), int(a[2])
        with open(a[3], 'rb') as f:
            stock = writer.whole(f.read())
        body = build(g1m_ps3.convert_g1m(archive.load(entry)), stock,
                     which or SETTINGS.get(entry), entry in STOCK_SHAPES)
        page = sf_outfit.texture(archive.load(entry + colour))
        report = sf_outfit.check(body, page, stock)
        os.makedirs(a[4], exist_ok=True)
        for name, d in (('body.g1m', body), ('texture.g1t', page)):
            with open(os.path.join(a[4], name), 'wb') as f:
                f.write(d)
    elif len(a) == 3 and a[0] == 'check':
        body, page, stock = (open(p, 'rb').read() for p in
                             (os.path.join(a[2], 'body.g1m'), os.path.join(a[2], 'texture.g1t'), a[1]))
        report = sf_outfit.check(body, page, writer.whole(stock))
    else:
        print(__doc__)
        return 2
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
