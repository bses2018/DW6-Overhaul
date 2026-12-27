"""Costume bodies of Dynasty Warriors 8 (read only): mesh, skeleton and joint map to Dynasty Warriors 6.

  python -I tools/dw8/dw8_body.py stats <game folder> [<costume> ...]        one line per costume (default: all)
  python -I tools/dw8/dw8_body.py fit <game folder> <DW6 model folder>       rest pose of every costume against the
                                                                             DW6 body of the same officer
A costume is dlc:<file number> or base:<archive entry> (see dw8.py).  Layout: docs/re/import_dw8_outfits.md.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'anim')]
import dw8  # noqa: E402
import g1m_skel  # noqa: E402

FORMAT = {0: 'f', 1: '2f', 2: '3f', 3: '4f', 5: '4B', 13: '4B'}
POS, WEIGHT, INDEX, NORMAL, UV = 0, 1, 2, 3, 5      # vertex semantics
CLOTH = (b'STD-CN',)                                # shader of the simulated parts

# DW6 joint <- DW8 joint.  In both games the first of a pair is the side with x < 0.
BODY = {1: 1, 2: 2, 5: 4, 6: 3, 11: 6, 12: 5, 15: 8, 16: 7, 17: 26, 18: 25, 19: 9, 20: 10, 21: 11, 22: 12, 23: 14,
        24: 13, 25: 16, 26: 15, 31: 18, 32: 17, 39: 20, 40: 19, 41: 24, 42: 23}
FINGERS = {43: 54, 44: 56, 45: 58, 46: 53, 47: 55, 48: 57, 49: 30, 50: 32, 51: 34, 52: 29, 53: 31, 54: 33,
           55: 36, 56: 38, 57: 40, 58: 35, 59: 37, 60: 39, 61: 42, 62: 44, 63: 46, 64: 41, 65: 43, 66: 45,
           67: 48, 68: 50, 69: 52, 70: 47, 71: 49, 72: 51}
# DW8 joints without a DW6 twin: which group they are in
GROUPS = {'palm': (27, 28), 'face': range(59, 81), 'chest': (81, 82), 'twist': range(84, 94),
          'shoulder plate': (94, 95), 'collar': range(96, 102), 'skirt': range(102, 110)}


def group_of(joint):
    if joint in BODY.values():
        return 'body'
    if joint in FINGERS.values():
        return 'fingers'
    for name, ids in GROUPS.items():
        if joint in ids:
            return name
    return 'own'


class Body:
    def __init__(self, d):
        self.data = d
        self.chunks = {m: d[p:p + s] for m, _, p, s in g1m_skel.chunks(d)}
        self.versions = [m + v for m, v, _, _ in g1m_skel.chunks(d)]
        self.skeleton = g1m_skel.parse(d)[0]
        mesh = self.chunks['GM1G']
        self.platform = mesh[12:15]
        self.sections, pos = {}, 48
        for _ in range(struct.unpack_from('<I', mesh, 44)[0]):
            kind, size, count = struct.unpack_from('<III', mesh, pos)
            self.sections[kind] = (count, mesh[pos + 12:pos + size])
            pos += size
        self.materials = self._materials()
        self.buffers = self._buffers()
        self.layouts = self._layouts()
        self.palettes = self._palettes()
        self.indices = self._indices()
        count, d = self.sections[0x10008]
        self.submeshes = [struct.unpack_from('<14I', d, 56 * i) for i in range(count)]
        self.groups = self._groups()

    def _materials(self):
        count, d = self.sections[0x10002]
        out, pos = [], 0
        for _ in range(count):
            n = struct.unpack_from('<4I', d, pos)[1]
            out.append([struct.unpack_from('<6H', d, pos + 16 + 12 * k) for k in range(n)])     # texture, ?, kind
            pos += 16 + 12 * n
        return out

    def _buffers(self):
        count, d = self.sections[0x10004]
        out, pos = [], 0
        for _ in range(count):
            _, stride, n, _ = struct.unpack_from('<4I', d, pos)
            out.append((stride, n, d[pos + 16:pos + 16 + stride * n]))
            pos += 16 + stride * n
        return out

    def _layouts(self):
        count, d = self.sections[0x10005]
        out, pos = [], 0
        for _ in range(count):
            refs = struct.unpack_from('<I', d, pos)[0]
            pos += 4 + 4 * refs
            n = struct.unpack_from('<I', d, pos)[0]
            out.append({(s, layer): (off, kind) for _, off, kind, s, layer in
                        (struct.unpack_from('<HHHBB', d, pos + 4 + 8 * k) for k in range(n))})
            pos += 4 + 8 * n
        return out

    def _palettes(self):
        count, d = self.sections[0x10006]
        out, pos = [], 0
        for _ in range(count):
            n = struct.unpack_from('<I', d, pos)[0]
            out.append([struct.unpack_from('<3I', d, pos + 4 + 12 * k)[2] & 0xFFFF for k in range(n)])
            pos += 4 + 12 * n
        return out

    def space(self, i):
        """The joint in whose space the vertices of a cloth or string part are: the second word of its palette."""
        _, d = self.sections[0x10006]
        pos = 0
        for _ in range(self.submeshes[i][2]):
            pos += 4 + 12 * struct.unpack_from('<I', d, pos)[0]
        return struct.unpack_from('<I', d, pos + 8)[0]

    def _indices(self):
        count, d = self.sections[0x10007]
        out, pos = [], 0
        for _ in range(count):
            n, bits, _ = struct.unpack_from('<3I', d, pos)
            out.append(struct.unpack_from('<%d%s' % (n, 'H' if bits == 16 else 'I'), d, pos + 12))
            pos += 12 + (n * bits // 8 + 3 & ~3)
        return out

    def _groups(self):
        """[(detail level, [(shader, cloth number, submeshes)])]; the last word of a header is not used here."""
        count, d = self.sections[0x10009]
        out, pos = [], 0
        for _ in range(count):
            head = struct.unpack_from('<9I', d, pos)
            pos, entries = pos + 36, []
            for _ in range(head[3] + head[4]):
                cloth, n = struct.unpack_from('<iI', d, pos + 20)
                entries.append((d[pos:pos + 16].rstrip(b'\0'), cloth, struct.unpack_from('<%dI' % n, d, pos + 28)))
                pos += 28 + 4 * max(n, 1)
            out.append((head[1], entries))
        if pos != len(d):
            raise ValueError('mesh groups end at %d of %d' % (pos, len(d)))
        return out

    def drawn(self):
        """[(shader, submesh number)] of the first group, the one for the picture; the other is the shadow."""
        return [(shader, i) for shader, _, ids in self.groups[0][1] for i in ids]

    def triangles(self, i):
        s = self.submeshes[i]
        ix = self.indices[s[7]][s[12]:s[12] + s[13]]
        if s[9] != 4:
            raise ValueError('primitive type %d' % s[9])
        return [(ix[k], ix[k + 1], ix[k + 2]) if k & 1 == 0 else (ix[k + 1], ix[k], ix[k + 2])
                for k in range(len(ix) - 2) if len({ix[k], ix[k + 1], ix[k + 2]}) == 3]

    def field(self, i, semantic, layer=0):
        """One vertex field of a submesh: {vertex number: values}."""
        s = self.submeshes[i]
        stride, _, data = self.buffers[s[1]]
        spot = self.layouts[s[1]].get((semantic, layer))
        if spot is None:
            return None
        f = struct.Struct('<' + FORMAT[spot[1]])
        return {v: f.unpack_from(data, v * stride + spot[0]) for v in range(s[10], s[10] + s[11])}

    def skin(self, i):
        """{vertex number: [(joint, weight)]}; indices are 3 x palette position, the last weight is implied."""
        palette, out = self.palettes[self.submeshes[i][2]], {}
        weights, index = self.field(i, WEIGHT), self.field(i, INDEX)
        if index is None:                                               # a part on one joint
            return {v: [(palette[0], 1.0)] for v in self.field(i, POS)}
        weights = weights or {v: (1.0,) for v in index}
        for v, w in weights.items():
            w = list(w[:3]) + [1.0 - sum(w[:3])]        # one or three stored weights
            out[v] = [(palette[j // 3], x) for j, x in zip(index[v], w) if x > 1e-4]
        return out


def textures(d):
    """[(format, width, height, mips)] of a GT1G 0600."""
    table, count = struct.unpack_from('<II', d, 12)
    out = []
    for off in struct.unpack_from('<%dI' % count, d, table):
        mips, kind, size = d[table + off] >> 4, d[table + off + 1], d[table + off + 2]
        out.append((kind, 1 << (size & 15), 1 << (size >> 4), mips))
    return out


def stats(model, texture):
    b = Body(model)
    tri = cloth = 0
    share, four, total = {}, 0, 0
    for shader, i in b.drawn():
        n = len(b.triangles(i))
        tri += n
        if shader in CLOTH:
            cloth += n
            continue
        for w in b.skin(i).values():
            total += 1
            four += len(w) > 2
            for j, x in w:
                share[group_of(j)] = share.get(group_of(j), 0) + x
    return {'triangles': tri, 'cloth': cloth, 'draws': len(b.drawn()), 'joints': len(b.skeleton.bones),
            'vertices': sum(n for _, n, _ in b.buffers), 'palette': max(map(len, b.palettes)),
            'more than 2 weights': four / total, 'share': {k: v / total for k, v in share.items()},
            'shaders': sorted({s.decode() for s, _ in b.drawn()}), 'textures': textures(texture),
            'other chunks': [v for v in b.versions if v[:4] not in ('FM1G', 'SM1G', 'MM1G', 'GM1G')]}


def rest(skeleton):
    return [p for _, p in g1m_skel.world(skeleton)]


def fit(model, dw6):
    """Largest angle between the limbs of both rest poses, and lengths (DW8, DW6)."""
    a, b = rest(g1m_skel.parse(model)[0]), rest(g1m_skel.parse(dw6)[0])
    worst, size = (0, ''), {}
    for name, i, j in (('thigh', 5, 11), ('shin', 11, 15), ('foot', 15, 17), ('upper arm', 25, 31), ('forearm', 31, 39),
                       ('spine', 20, 21), ('index finger', 49, 51)):
        both = {**BODY, **FINGERS}
        u = [q - p for p, q in zip(a[both[i]], a[both[j]])]
        v = [q - p for p, q in zip(b[i], b[j])]
        cos = sum(x * y for x, y in zip(u, v)) / math.hypot(*u) / math.hypot(*v)
        worst = max(worst, (math.degrees(math.acos(min(1, cos))), name))
        size[name] = (math.hypot(*u), math.hypot(*v))
    size['hip height'] = (a[1][1], b[1][1])
    size['head height'] = (a[12][1], b[22][1])
    size['shoulder width'] = (2 * abs(a[15][0]), 2 * abs(b[26][0]))
    return worst, size


def every(game):
    for app in dw8.PACKS:
        for _, _, files in game.pack(app) or []:
            yield 'dlc:%d' % files[0][0]
    for i in range(dw8.BASE_FIRST[0], dw8.BASE_FIRST[-1]):
        yield 'base:%d' % i


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) >= 2 and a[0] == 'stats':
        game = dw8.Game(a[1])
        for what in a[2:] or every(game):
            s = stats(*game.costume(what))
            print('%-8s tri %5d cloth %4d verts %5d draws %2d joints %3d palette %2d >2w %2.0f%% %s | %s | %s | %s' % (
                what, s['triangles'], s['cloth'], s['vertices'], s['draws'], s['joints'], s['palette'],
                100 * s['more than 2 weights'],
                ' '.join('%s %.1f%%' % (k, 100 * v) for k, v in sorted(s['share'].items(), key=lambda x: -x[1])),
                ' '.join('%X:%dx%d' % t[:3] for t in s['textures']), ','.join(s['shaders']), ' '.join(s['other chunks'])),
                flush=True)
        return 0
    if len(a) == 3 and a[0] == 'fit':
        game = dw8.Game(a[1])
        own = {int(n[1:3]): n for n in os.listdir(a[2]) if n.endswith('.g1m') and n[0] in 'PN' and n[1:3].isdigit()}
        for app, name in dw8.PACKS.items():
            for officer, _, files in game.pack(app) or []:
                if officer in own:
                    with open(os.path.join(a[2], own[officer]), 'rb') as f:
                        worst, size = fit(game.costume('dlc:%d' % files[0][0])[0], f.read())
                    print('%s %-14s worst limb %4.1f deg (%s) ' % (name, own[officer][:-4], *worst),
                          ' '.join('%s %.0f/%.0f' % (k, *v) for k, v in size.items()))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
