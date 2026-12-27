"""Two horses of Warriors Orochi 3 Ultimate on the skeleton of DW6's own Red Hare King: the Demonic Red Hare (burning mane,
tail and hooves, black armour) and Matsukaze, the horse of Keiji Maeda (black, silver mane, red
harness, tiger skin, a straw rope with paper streamers).  Writes body.g1m and texture.g1t for each.

  python -I tools/wo3u/demonic_horse.py make [horse] <WO3U folder> <extracted/pc> <mods folder>     -> <mods>/horses/<horse>/
  python -I tools/wo3u/demonic_horse.py check [horse] <extracted/pc> <mods folder>

[horse]: demonic or matsukaze; without it both.

Reads the player's own files only; what it writes is game data and must never be committed.

Both games use the same horse: joints 0-39 have the same numbers and rest places, so DW6's moves drive the mesh as it is.
Skeleton, reins and collision shapes stay those of H64_Horse5.  docs/re/king_horses.md, section 13.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('dw8', 'anim', 'weapon', 'g1t')]
import dw8_outfit as writer  # noqa: E402
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import moving  # noqa: E402
import orochi_body  # noqa: E402
import wo3u  # noqa: E402

# entries of LINKFILE_000 and their sizes: body, textures; the draws of the source with nothing but fire (mane, tail, hooves)
HORSES = {'demonic': ((8115, 364604), (8706, 655492), (7, 12, 13, 14)), 'matsukaze': ((8116, 455848), (8707, 655492), ())}
STOCK = os.path.join('action', 'unit', 'model', 'H64_Horse5.')
SAME, REINS = 40, ((40, 52), (52, 64))              # joints both games have; DW6's reins, x > 0 first
NEAR = 4.0                                          # units between a joint and its twin; the game's units are about 1 cm
PAGES = {0: 0, 2: 1}                                # colour pages of the source -> ours (1 and 3 are normal maps)
FIRE = [1.6, 1.6, 1.6, 1.0, 1.6, 1.6, 1.6]          # light on them: they shine, also in the shadow
OPAQUE, ALPHA, STRIDE = writer.OPAQUE, writer.ALPHA, writer.STRIDE


def twins(here, there, skeleton):
    """{WO3U joint: DW6 joint}"""
    out = {}
    for j in range(len(there)):
        if j < SAME:
            pool = [j]
        else:
            first, last = REINS[there[j][1][0] < 0]
            pool = range(first, last)
        k = min(pool, key=lambda k: math.dist(here[k][1], there[j][1]))
        up = skeleton.bones[j].parent
        if j < SAME or (up == 16 or up in out and out[up] >= SAME) and math.dist(here[k][1], there[j][1]) < NEAR:
            if math.dist(here[k][1], there[j][1]) > NEAR:
                raise ValueError('joint %d is not where the DW6 horse has it' % j)
            out[j] = k
        else:                                       # ears, saddle, tips of the hooves
            out[j] = out[up]
    if len({k for k in out.values() if k >= SAME}) != 24:
        raise ValueError('the reins do not fit')
    return out


def hanging(net, field, twin):
    """The skin of a vertex of a cloth that is stiff here: that of the pins its columns hang on."""
    place, names = field
    wide, skin = len(net['pins']), {}
    for share, k in zip(place, names):
        pin = net['pins'][k % wide]
        for w, j in zip(pin[3:7], pin[8:8 + pin[7]]):
            if share * w:
                j = twin[net['palette'][j]]
                skin[j] = skin.get(j, 0.0) + share * w
    skin = sorted(((j, w) for j, w in skin.items() if w > 1e-3), key=lambda x: -x[1])[:4]
    return [(j, w / sum(w for _, w in skin)) for j, w in skin]


def join_light(parts):
    """The end of the tail is a cloth and has normals of its own shape.  Where it touches the tail it takes the light of the
    tail, so that no edge shows."""
    spots = {}
    for cloth, part in parts:
        for p, n, _, _ in () if cloth else part[5].values():
            spots.setdefault(tuple(round(4 * x) for x in p), []).append(n)
    for cloth, part in parts:
        for v, (p, n, uv, skin) in part[5].items() if cloth and part[0] else ():
            same = max(spots.get(tuple(round(4 * x) for x in p), [n]), key=lambda x: sum(a * b for a, b in zip(x, n)))
            if sum(a * b for a, b in zip(same, n)) > 0:
                part[5][v] = p, same, uv, skin


def pieces(body, stock, flames=()):
    """[(see-through?, fire?, page, gloss, string or -1, {vertex: (place, normal, uv, [(DW6 joint, weight)])}, triangles)]"""
    here, there = g1m_skel.world(stock), g1m_skel.world(body.skeleton)
    twin = twins(here, there, body.skeleton)
    count, raw = body.sections[0x10001]
    gloss = [struct.unpack_from('<f', raw, 4 + 64 * k + 44)[0] for k in range(count)]
    out, cloths, nets, chains = [], [], orochi_body.nets(body), orochi_body.strings(body)
    for shader, number, ids in body.groups[0][1]:
        for i in ids:
            s, uvs, triangles = body.submeshes[i], body.field(i, 5), body.triangles(i)
            place, vertices, string, at = body.field(i, 0), {}, -1, there[body.space(i)]
            if shader.startswith(b'STD-CN'):           # stiff here, and as it hangs on the horse
                net, palette = nets[number], body.palettes[s[2]]
                fields = place, body.field(i, 1), body.field(i, 10, 1), [body.field(i, *k) for k in moving.NAMES]
                for v in place:
                    p = orochi_body.cloth_place(fields, v, net['points'])
                    if p:
                        skin = hanging(net, (place[v], fields[3][0][v]), twin)
                    else:                           # not on the net: fixed to the horse
                        skin = [(twin[palette[j // 3]], w) for j, w in zip(fields[3][0][v], fields[1][v]) if w > 1e-3]
                    vertices[v] = moving.out_of(at, p or place[v][:3]), (0.0, 1.0, 0.0), uvs[v][:2], skin
                writer.cloth_normals(vertices, triangles)
                triangles = writer.both_sides(vertices, triangles)
            else:
                normals, skins = body.field(i, 3), body.skin(i)
                loose = number >= 0                 # on a chain of joints: the reins, or a tassel, which is stiff here
                if loose and twin[first := chains[number]['points'][0][0]] >= SAME:
                    string = {REINS[0][0]: 0, REINS[1][0]: 1}[twin[first]]
                for v, p in place.items():
                    p, n, skin = p[:3], normals[v][:3], {}
                    if string >= 0:                 # both games keep reins in the space of the head
                        p = moving.into(here[16], moving.out_of(there[16], p))
                        n = g1m_skel.qrot(moving.back(here[16][0]), g1m_skel.qrot(there[16][0], n))
                    elif loose:
                        p, n = moving.out_of(at, p), g1m_skel.qrot(at[0], n)
                    for j, w in skins[v]:
                        skin[twin[j]] = skin.get(twin[j], 0.0) + w
                    total = sum(skin.values())
                    vertices[v] = p, writer.unit(n), uvs[v][:2], sorted(((j, w / total) for j, w in skin.items()), key=lambda x: -x[1])
            out.append((bool(s[0] & 8), i in flames, PAGES[body.materials[s[6]][0][0]], gloss[s[3]], string, vertices, triangles))
            cloths.append(shader.startswith(b'STD-CN'))
    if not flames:                                  # fire has no shade
        join_light(list(zip(cloths, out)))
    return out


def build(parts, stock):
    own, rest = g1m_write.parse(stock), g1m_skel.world(g1m_skel.parse(stock)[0])
    strings = moving.parse(g1m_write.chunk(own, 'ONUN'))[1]
    # The tassels of the stock horse have no twin.  Their strings stay, as does the whole skeleton, with an empty triangle.
    for n, x in enumerate(strings[2:], 2):
        middle = (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0), [(x['joint'], 1.0)]
        parts = parts + [(False, False, 1, 20.0, n, {0: middle, 1: middle, 2: middle}, None)]
    space = lambda string: strings[string]['joint'] if string >= 0 else 0  # noqa: E731
    used = sorted({(space(p[4]), j) for p in parts for a in p[5].values() for j, _ in a[3]})
    matrices = [moving.matrix(rest[t], rest[j]) if t else writer.inverse_rest(rest[j]) for t, j in used]
    lights = []
    buffers, indices, layouts, palettes, submeshes, low, high = [], [], [], [], [], [9e9] * 3, [-9e9] * 3
    draws = {}                                      # (see-through?, string): numbers
    for alpha, string in sorted({(p[0], p[4]) for p in parts}):
        data, index = [], []
        for _, fire, page, gloss, _, vertices, triangles in (p for p in parts if (p[0], p[4]) == (alpha, string)):
            order = sorted({v for t in triangles for v in t}) if triangles else sorted(vertices)
            place = {v: len(data) + k for k, v in enumerate(order)}
            joints = sorted({j for v in order for j, _ in vertices[v][3]})
            if len(joints) > writer.MAX_PALETTE:
                raise ValueError('%d joints in one draw' % len(joints))
            for v in order:
                p, n, uv, weights = vertices[v]
                data.append({(0, 0): p, (1, 0): ([w for _, w in weights] + [0.0] * 3)[:3], (3, 0): n, (10, 0): (255,) * 4,
                             (2, 0): [3 * joints.index(j) for j, _ in weights] + [0] * (4 - len(weights)), (5, 0): uv})
                if string < 0:
                    p = struct.unpack('<3f', struct.pack('<3f', *p))
                    low, high = [min(a, b) for a, b in zip(low, p)], [max(a, b) for a, b in zip(high, p)]
            strip = g1m_write.build_strip([tuple(place[v] for v in t) for t in triangles]) if triangles else list(place.values())
            light = dict(g1m_write.DEFAULT_LIGHT, power=min(writer.POWERS, key=lambda x: abs(x - gloss)), **({'a': FIRE} if fire else {}))
            if light not in lights:
                lights.append(light)
            draws.setdefault((alpha, string), []).append(len(submeshes))
            submeshes.append([ALPHA if alpha else OPAQUE, len(buffers), len(palettes), lights.index(light), 3, 0, page,
                              len(buffers), 1, 4, place[order[0]], len(order), len(index), len(strip)])
            palettes.append([(used.index((space(string), j)), space(string), j) for j in joints])
            index += strip
        layouts.append({'refs': [len(buffers)], 'attrs': list(writer.LAYOUT)})
        indices.append({'bits': 16, 'idx': index})
        buffers.append({'unk': 0, 'stride': STRIDE, 'count': len(data), 'data': g1m_write.encode_vertices(data, layouts[-1], STRIDE)})
    near = len(submeshes)
    submeshes += [s[:2] + [s[2] + near] + s[3:] for s in submeshes]
    palettes += [[(m + len(used), t, j) for m, t, j in p] for p in palettes]
    stock_groups, groups = g1m_write.sections(own)[0x10009], []
    for old in stock_groups:
        name, entries = old['entries'][0]['name'], []
        for (alpha, string), ids in sorted(draws.items()):
            entries.append({'name': name, 'type': 2 if string >= 0 else 0, 'ext': string, 'ids': [i + old['h'][0] * near for i in ids]})
        opaque = sum(not alpha for alpha, _ in draws)
        groups.append({'h': list(old['h']), 'n_opaque': opaque, 'n_alpha': len(entries) - opaque, 'entries': entries})
    mesh = {'platform': b'DX9\0', 'unk': 0, 'bbox': low + high, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': lights}),
        (0x10002, [{'hdr': [0, 1, 1, 0], 'tex': [[k, 0, 1, 4, 4, 4]]} for k in range(len(PAGES))]),
        (0x10003, {'n': 1, 'raw': bytes(4)}), (0x10004, buffers), (0x10005, layouts), (0x10006, palettes),
        (0x10007, indices), (0x10008, submeshes), (0x10009, groups)]}
    new = {'MM1G': matrices * 2, 'GM1G': mesh}
    # The second skeleton of the stock horse has other rest places for its reins.  Our two levels are one mesh.
    new['SM1G'] = g1m_write.chunk(own, 'SM1G')
    m = dict(own, chunks=[[c[0], c[1], new.get(c[0], c[2])] for c in own['chunks']])
    m['chunks'][0][2] = writer.counts(m)
    return g1m_write.write(m)


def pages(d):
    """GT1G 0500 with the two colour pages; the source has one level of each, the others are made here."""
    if d[:8] != b'GT1G0600':
        raise ValueError('not a texture of Warriors Orochi 3')
    table, out = struct.unpack_from('<I', d, 12)[0], []
    for k in PAGES:
        at = table + struct.unpack_from('<I', d, table + 4 * k)[0]
        w, h = 1 << (d[at + 2] & 15), 1 << (d[at + 2] >> 4)
        if d[at + 1] != 0x5B:
            raise ValueError('page %d is not DXT5' % k)
        size, at = d[at + 2], at + 8 + struct.unpack_from('<I', d, at + 8)[0]
        top = writer.solid(d[at:at + w * h])
        px = g1t_dump.decode('dxt5', w, h, top)
        levels = g1t_write.mip_chain(w, h, [tuple(px[i:i + 4]) for i in range(0, len(px), 4)], 128)
        blocks = [top] + [g1t_write.encode_dxt5(*x) for x in levels[1:]]
        out.append(struct.pack('<4BI', len(blocks) << 4, 8, size, 0, 0x00211000) + b''.join(blocks))
    at = [4 * len(out)]
    for x in out:
        at.append(at[-1] + len(x))
    body = struct.pack('<%dI' % len(out), *at[:-1]) + b''.join(out)
    head = 28 + 4 * len(out)
    return b'GT1G0500' + struct.pack('<5I', head + len(body), head, len(out), 0, 0) + struct.pack('<%dI' % len(out), *[1] * len(out)) + body


def check(body, texture, stock):
    """Raises on a file the game could trip over; returns the numbers for the report."""
    def need(ok, text):
        if not ok:
            raise ValueError(text)
    m, own = g1m_write.parse(body), g1m_write.parse(stock)
    s, s6 = g1m_write.sections(m), g1m_write.sections(own)
    need(g1m_write.write(m) == body, 'does not write back byte for byte')
    need(g1m_write.chunk(m, 'FM1G') == writer.counts(m), 'counts')
    for a, b in zip(m['chunks'], own['chunks']):
        same = g1m_write.chunk(own, 'SM1G') if a[0] == 'SM1G' else b[2]
        need(a[:2] == b[:2] and (a[0] in ('FM1G', 'MM1G', 'GM1G') or a[2] == same), 'chunk %s is not the stock one' % a[0])
    near = {s6[0x10008][i][2] for e in s6[0x10009][0]['entries'] for i in e['ids']}
    stock_matrix = {(t, j): g1m_write.chunk(own, 'MM1G')[i] for k in near for i, t, j in s6[0x10006][k]}
    off, tris = 0.0, 0
    for x in s[0x10008]:
        buffer, palette, strip = s[0x10004][x[1]], s[0x10006][x[2]], s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]]
        need(len(strip) == x[13] and min(strip) == x[10] and max(strip) == x[10] + x[11] - 1 < buffer['count'], 'a vertex range')
        need(x[3] < len(s[0x10001]['blocks']) and x[6] < len(PAGES) and len(palette) <= writer.MAX_PALETTE, 'a draw record')
        for i, t, j in palette:
            if (t, j) in stock_matrix:
                off = max([off] + [abs(a - b) for a, b in zip(g1m_write.chunk(m, 'MM1G')[i], stock_matrix[t, j])])
        view = dict(buffer, count=x[11], data=buffer['data'][x[10] * STRIDE:(x[10] + x[11]) * STRIDE])
        for v in g1m_write.decode_vertices(view, s[0x10005][x[1]]):
            need(all(math.isfinite(k) for f in v.values() for k in f), 'not a number')
            need(min(v[1, 0]) >= 0 and sum(v[1, 0]) < 1.00001 and all(k % 3 == 0 and k // 3 < len(palette) for k in v[2, 0]), 'a weight or joint')
        tris += len(g1m_write.strip_triangles(strip))
    need(off < 2e-3, 'a matrix differs from the stock one by %g' % off)
    for a, b in zip(s[0x10009], s6[0x10009]):
        need(a['h'] == b['h'] and {e['ext'] for e in b['entries']} <= {e['ext'] for e in a['entries']}, 'the mesh groups')
        need(all((s[0x10008][i][0] == ALPHA) == (k >= a['n_opaque']) for k, e in enumerate(a['entries']) for i in e['ids']), 'a see-through part')
    need(sorted(i for g in s[0x10009][:2] for e in g['entries'] for i in e['ids']) == list(range(len(s[0x10008]))), 'the draws')
    need(struct.unpack_from('<I', texture, 8)[0] == len(texture) and len(list(g1t_dump.textures(texture))) == len(PAGES), 'the texture')
    return {'body bytes': len(body), 'texture bytes': len(texture), 'triangles per level': tris // 2,
            'draws per level': len(s[0x10008]) // 2, 'vertices': sum(b['count'] for b in s[0x10004]),
            'largest palette': max(map(len, s[0x10006])), 'matrix against stock': round(off, 6),
            'box': [round(x, 1) for x in g1m_write.chunk(m, 'GM1G')['bbox']]}


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    horses = [a.pop(1)] if len(a) > 1 and a[1] in HORSES else list(HORSES)
    if len(a) != {'make': 4, 'check': 3}.get(a[0] if a else ''):
        print(__doc__)
        return 2
    with open(os.path.join(a[-2], STOCK + 'g1m'), 'rb') as f:
        stock = f.read()
    for horse in horses:
        model, picture, flames = HORSES[horse]
        folder = os.path.join(a[-1], 'horses', horse)
        names = [os.path.join(folder, x) for x in ('body.g1m', 'texture.g1t')]
        if a[0] == 'make':
            table = wo3u.index(a[1], '000')
            if any(i >= len(table) or table[i][1] != size for i, size in (model, picture)):
                print('this version of Warriors Orochi 3 Ultimate has other entry numbers: the horse keeps the look of the Red Hare King')
                return 1
            body = build(pieces(orochi_body.Body(wo3u.read_entry(a[1], '000', model[0])), g1m_skel.parse(stock)[0], flames), stock)
            texture = pages(wo3u.read_entry(a[1], '000', picture[0]))
            report = check(body, texture, stock)
            os.makedirs(folder, exist_ok=True)
            for name, d in zip(names, (body, texture)):
                with open(name, 'wb') as f:
                    f.write(d)
        else:
            report = check(*(open(x, 'rb').read() for x in names), stock)
        print(horse)
        for k, v in report.items():
            print('  %s: %s' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
