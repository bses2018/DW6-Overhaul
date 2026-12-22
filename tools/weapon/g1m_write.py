"""DW6 PC weapon G1M reader/writer and PS2 -> PC rigid weapon converter (static, stdlib only).

    python -I g1m_write.py roundtrip [--rebuild] [file.g1m ...]    (default: every stock W/F *.g1m)
    python -I g1m_write.py ps2 <entry> <out.g1m> [--alpha-split auto|off] [--tex <entry>]
    python -I g1m_write.py silhouettes <out_dir> <W.g1m> <ps2_obj.obj> [<stock.g1m>]

Format notes: docs/formats/g1m_weapon.md. Summary:
  file   "_M1G" "2300", u32 file_size, u32 0x18, u32 0, u32 n_chunks; chunks {magic, ver, u32 size, body}
  FM1G   32 x u32 summary counts (derived from the other chunks, see fm1g_counts)
  SM1G   u32 bone_off, u32 1, u16 n_joints, u16 n_index, u16 layers, u16 0, u16 index[], gap, joints
         joint = f32 scale[3], s32 parent, f32 quat[4], f32 pos[4]  (0x30 bytes)
  MM1G   u32 n, n x f32[16]
  GM1G   "DX9\0", u32 0, f32 bbox_min[3], f32 bbox_max[3], u32 n_sections, sections {u32 type, u32 size, u32 n, ...}
         0x10001 lighting   u32 0x100, n x 64 B {f32[7], u32 flags, f32 spec[3], f32 power, f32[3], u16 0xFFFF, u16 0}
         0x10002 materials  {u32 0, u32 ntex, u32 1, u32 0} + ntex x u16[6]
         0x10003 shader params  (n = 1, one empty entry in every stock file; kept raw)
         0x10004 vertex bufs {u32 0, u32 stride, u32 count, data}
         0x10005 layouts    u32 nref, u32 ref[], u32 nattr, {u16 buf, u16 off, u16 type, u8 sem, u8 layer}
         0x10006 palettes   u32 k, {u32 mm1g_index, u32 0, u32 joint}[k]; BLENDINDICES = 3 x palette position
         0x10007 index bufs {u32 count, u32 bits, data padded to 4}
         0x10008 submeshes  14 x u32
         0x10009 mesh groups u32 n_lod (2: STD, SHADOW), per lod u32 0, u32 lod, u32 0, u32 n_opaque, u32 n_alpha,
                            then entries {char name[16], u32 type, s32 ext, u32 k, u32 ids[k]}; the opaque
                            entries list the submeshes without flag 0x08, the alpha entries those with it.

PS2 -> PC transform (derived from 40+ PS2/PC shared weapons): PC = (x, -y, -z), normals likewise, scale 1,
grip (joint 0) at the origin on both platforms.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
STOCK = os.path.join(ROOT, 'extracted', 'pc', 'action', 'weapon', 'model')

# --------------------------------------------------------------------------------------------- parse


def _u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


ATTR_FMT = {0: 'f', 1: '2f', 2: '3f', 3: '4f', 5: '4B', 0xD: '4B', 7: '2H', 0xA: '2e', 0xB: '4e'}


def _parse_gm1g(d, p, size):
    g = {'platform': d[p + 0xC:p + 0x10], 'unk': _u32(d, p + 0x10),
         'bbox': list(struct.unpack_from('<6f', d, p + 0x14)), 'sections': []}
    n = _u32(d, p + 0x2C)
    q = p + 0x30
    for _ in range(n):
        t, s = struct.unpack_from('<II', d, q)
        g['sections'].append((t, _parse_section(d, t, q, s)))
        q += s
    if q != p + size:
        g['tail'] = d[q:p + size]
    return g


def _parse_section(d, t, q, s):
    n = _u32(d, q + 8)
    o = q + 12
    end = q + s
    if t == 0x10001:
        head = _u32(d, o)
        o += 4
        blocks = []
        for _ in range(n):
            w = struct.unpack_from('<7fI3ff3fHH', d, o)
            blocks.append({'a': list(w[0:7]), 'flags': w[7], 'spec': list(w[8:11]), 'power': w[11],
                           'b': list(w[12:15]), 'tail': (w[15], w[16])})
            o += 64
        out = {'head': head, 'blocks': blocks}
    elif t == 0x10002:
        out = []
        for _ in range(n):
            hdr = list(struct.unpack_from('<4I', d, o))
            o += 16
            texs = [list(struct.unpack_from('<6H', d, o + 12 * k)) for k in range(hdr[1])]
            o += 12 * hdr[1]
            out.append({'hdr': hdr, 'tex': texs})
    elif t == 0x10004:
        out = []
        for _ in range(n):
            u0, stride, count = struct.unpack_from('<3I', d, o)
            out.append({'unk': u0, 'stride': stride, 'count': count, 'data': d[o + 12:o + 12 + stride * count]})
            o += 12 + stride * count
    elif t == 0x10005:
        out = []
        for _ in range(n):
            nref = _u32(d, o)
            refs = list(struct.unpack_from('<%dI' % nref, d, o + 4))
            o += 4 + 4 * nref
            na = _u32(d, o)
            o += 4
            attrs = [struct.unpack_from('<HHHBB', d, o + 8 * k) for k in range(na)]
            o += 8 * na
            out.append({'refs': refs, 'attrs': attrs})
    elif t == 0x10006:
        out = []
        for _ in range(n):
            k = _u32(d, o)
            out.append([struct.unpack_from('<3I', d, o + 4 + 12 * j) for j in range(k)])
            o += 4 + 12 * k
    elif t == 0x10007:
        out = []
        for _ in range(n):
            cnt, bits = struct.unpack_from('<II', d, o)
            w = bits // 8
            body = (cnt * w + 3) & ~3
            idx = list(struct.unpack_from('<%d%s' % (cnt, 'H' if w == 2 else 'I'), d, o + 8))
            pad = d[o + 8 + cnt * w:o + 8 + body]
            out.append({'bits': bits, 'idx': idx, 'pad': pad})
            o += 8 + body
    elif t == 0x10008:
        out = [list(struct.unpack_from('<14I', d, o + 56 * i)) for i in range(n)]
        o += 56 * n
    elif t == 0x10009:
        out = []
        for _ in range(n):
            h = list(struct.unpack_from('<5I', d, o))
            o += 20
            ents = []
            for _e in range(h[3] + h[4]):
                name = d[o:o + 16]
                ty, ext, k = struct.unpack_from('<IiI', d, o + 16)
                ids = list(struct.unpack_from('<%dI' % k, d, o + 28))
                o += 28 + 4 * k
                ents.append({'name': name, 'type': ty, 'ext': ext, 'ids': ids})
            out.append({'h': h[:3], 'n_opaque': h[3], 'n_alpha': h[4], 'entries': ents})
    else:
        out = {'n': n, 'raw': d[o:end]}
        o = end
    if o != end:
        raise ValueError('section %#x: decoded %d of %d bytes' % (t, o - q, s))
    return out


def parse(d):
    if d[:8] != b'_M1G2300':
        raise ValueError('not a G1M 2300')
    size, first, z, n = struct.unpack_from('<4I', d, 8)
    m = {'version': d[4:8], 'hdr_unk': z, 'chunks': []}
    p = first
    for _ in range(n):
        magic, ver, s = struct.unpack_from('<4s4sI', d, p)
        magic = magic.decode('latin1')
        if magic == 'FM1G':
            body = list(struct.unpack_from('<%dI' % ((s - 12) // 4), d, p + 12))
        elif magic == 'SM1G':
            boff, fl, jc, ic, nl, x = struct.unpack_from('<IIHHHH', d, p + 12)
            idx = list(struct.unpack_from('<%dH' % ic, d, p + 0x1C))
            joints = []
            for j in range(jc):
                o = p + boff + 0x30 * j
                joints.append({'scale': list(struct.unpack_from('<3f', d, o)), 'parent': struct.unpack_from('<i', d, o + 12)[0],
                               'rot': list(struct.unpack_from('<4f', d, o + 16)), 'pos': list(struct.unpack_from('<4f', d, o + 32))})
            body = {'flags': fl, 'layers': nl, 'x': x, 'index': idx, 'gap': d[p + 0x1C + 2 * ic:p + boff], 'joints': joints}
            if boff + 0x30 * jc != s:
                raise ValueError('SM1G size')
        elif magic == 'MM1G':
            k = _u32(d, p + 12)
            body = [list(struct.unpack_from('<16f', d, p + 16 + 64 * i)) for i in range(k)]
            if 16 + 64 * k != s:
                raise ValueError('MM1G size')
        elif magic == 'GM1G':
            body = _parse_gm1g(d, p, s)
        else:
            body = d[p + 12:p + s]
        m['chunks'].append([magic, ver, body])
        p += s
    if p != size or size != len(d):
        m['trailer'] = d[p:]
    return m

# --------------------------------------------------------------------------------------------- write


def _write_section(t, v):
    if t == 0x10001:
        n, b = len(v['blocks']), struct.pack('<I', v['head'])
        for k in v['blocks']:
            b += struct.pack('<7fI3ff3fHH', *(k['a'] + [k['flags']] + k['spec'] + [k['power']] + k['b'] + list(k['tail'])))
    elif t == 0x10002:
        n, b = len(v), b''
        for mat in v:
            b += struct.pack('<4I', *mat['hdr']) + b''.join(struct.pack('<6H', *x) for x in mat['tex'])
    elif t == 0x10004:
        n, b = len(v), b''
        for vb in v:
            b += struct.pack('<3I', vb['unk'], vb['stride'], vb['count']) + vb['data']
    elif t == 0x10005:
        n, b = len(v), b''
        for lay in v:
            b += struct.pack('<I%dI' % len(lay['refs']), len(lay['refs']), *lay['refs'])
            b += struct.pack('<I', len(lay['attrs'])) + b''.join(struct.pack('<HHHBB', *a) for a in lay['attrs'])
    elif t == 0x10006:
        n, b = len(v), b''
        for pal in v:
            b += struct.pack('<I', len(pal)) + b''.join(struct.pack('<3I', *e) for e in pal)
    elif t == 0x10007:
        n, b = len(v), b''
        for ib in v:
            w = ib['bits'] // 8
            data = struct.pack('<%d%s' % (len(ib['idx']), 'H' if w == 2 else 'I'), *ib['idx'])
            pad = ib.get('pad', b'\0' * (-len(data) % 4))
            b += struct.pack('<II', len(ib['idx']), ib['bits']) + data + pad
    elif t == 0x10008:
        n, b = len(v), b''.join(struct.pack('<14I', *s) for s in v)
    elif t == 0x10009:
        n, b = len(v), b''
        for lod in v:
            b += struct.pack('<5I', *(lod['h'] + [lod['n_opaque'], lod['n_alpha']]))
            for e in lod['entries']:
                b += e['name'].ljust(16, b'\0') + struct.pack('<IiI', e['type'], e['ext'], len(e['ids']))
                b += struct.pack('<%dI' % len(e['ids']), *e['ids'])
    else:
        n, b = v['n'], v['raw']
    return struct.pack('<III', t, 12 + len(b), n) + b


def write(m):
    out = []
    for magic, ver, body in m['chunks']:
        if magic == 'FM1G':
            b = struct.pack('<%dI' % len(body), *body)
        elif magic == 'SM1G':
            ic = len(body['index'])
            idx = struct.pack('<%dH' % ic, *body['index'])
            gap = body['gap'] if 'gap' in body else b'\0' * (-(0x1C + 2 * ic) % 4)
            boff = 0x1C + len(idx) + len(gap)
            b = struct.pack('<IIHHHH', boff, body['flags'], len(body['joints']), ic, body['layers'], body['x']) + idx + gap
            for j in body['joints']:
                b += struct.pack('<3fi4f4f', *(j['scale'] + [j['parent']] + j['rot'] + j['pos']))
        elif magic == 'MM1G':
            b = struct.pack('<I', len(body)) + b''.join(struct.pack('<16f', *mx) for mx in body)
        elif magic == 'GM1G':
            secs = b''.join(_write_section(t, v) for t, v in body['sections'])
            b = body['platform'] + struct.pack('<I6fI', body['unk'], *(body['bbox'] + [len(body['sections'])])) + secs
            b += body.get('tail', b'')
        else:
            b = body
        out.append(magic.encode('latin1') + ver + struct.pack('<I', 12 + len(b)) + b)
    data = b''.join(out) + m.get('trailer', b'')
    return b'_M1G' + m['version'] + struct.pack('<4I', 0x18 + len(data), 0x18, m['hdr_unk'], len(m['chunks'])) + data

# --------------------------------------------------------------------------------------------- helpers


def chunk(m, magic):
    for c in m['chunks']:
        if c[0] == magic:
            return c[2]
    return None


def sections(m):
    return dict(chunk(m, 'GM1G')['sections'])


def decode_vertices(vb, layout):
    """Decode one vertex buffer with its layout into a list of {semantic: tuple}."""
    out = []
    for k in range(vb['count']):
        base = vb['stride'] * k
        v = {}
        for buf, off, typ, sem, layer in layout['attrs']:
            if typ == 0xFF:
                continue
            v[(sem, layer)] = struct.unpack_from('<' + ATTR_FMT[typ], vb['data'], base + off)
        out.append(v)
    return out


def encode_vertices(verts, layout, stride):
    out = bytearray(stride * len(verts))
    for k, v in enumerate(verts):
        for buf, off, typ, sem, layer in layout['attrs']:
            if typ != 0xFF:
                struct.pack_into('<' + ATTR_FMT[typ], out, stride * k + off, *v[(sem, layer)])
    return bytes(out)


def fm1g_counts(m):
    """All 32 FM1G words derived from the rest of the model. Exact for every stock file without LLOC/ONUN
    (71 of 105); files with cloth (LLOC) differ in words 0, 3 and 21-31, which count the cloth parts.

    0 1 (1 + cloth parts with LLOC), 1 joints, 2 1, 3 distinct palette joints, 4 lighting blocks,
    5 materials, 6 shader params, 7-9 0, 10 vbufs, 11 layouts, 12 layout vbuf refs, 13 palettes,
    14 palette entries, 15 index bufs, 16 submeshes, 17 submeshes, 18 lods, 19 lod entries,
    20 lod submesh refs, 21-30 0 (cloth), 31 joints.
    """
    s = sections(m)
    sk = chunk(m, 'SM1G')
    lods = s[0x10009]
    pals = s[0x10006]
    jc = len(sk['joints'])
    subs = s[0x10008]
    return [1, jc, 1, len({e[2] for p in pals for e in p}), len(s[0x10001]['blocks']), len(s[0x10002]),
            s[0x10003]['n'], 0, 0, 0, len(s[0x10004]), len(s[0x10005]), sum(len(x['refs']) for x in s[0x10005]),
            len(pals), sum(len(p) for p in pals), len(s[0x10007]), len(subs), len(subs), len(lods),
            sum(len(l['entries']) for l in lods), sum(len(e['ids']) for l in lods for e in l['entries'])] + [0] * 10 + [jc]

# --------------------------------------------------------------------------------------------- strips


def _orient_ok(tri, vs):
    a, b, c = (vs[i] for i in tri)
    e1 = [b[0][k] - a[0][k] for k in range(3)]
    e2 = [c[0][k] - a[0][k] for k in range(3)]
    fn = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
    nn = [a[1][k] + b[1][k] + c[1][k] for k in range(3)]
    return sum(fn[k] * nn[k] for k in range(3))


def build_strip(tris):
    """Join oriented triangles into one D3D strip (even triangles keep their order, odd ones are reversed).
    Greedy: after each triangle, continue with an unused triangle across the strip's last edge when the
    parity gives it the right orientation; otherwise join to the next unused triangle with repeated indices
    (..., last, last, t0, [t0,] t0, t1, t2), as the stock strips do."""
    n = len(tris)
    edges = {}
    for i, t in enumerate(tris):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            edges.setdefault(frozenset((t[a], t[b])), []).append(i)
    used = [False] * n
    L = []

    def rotations(t):
        return (t, (t[1], t[2], t[0]), (t[2], t[0], t[1]))

    def next_from_end():
        k = len(L)
        for j in edges.get(frozenset((L[-2], L[-1])), ()):
            if used[j]:
                continue
            c = next(x for x in tris[j] if x not in (L[-2], L[-1]))
            cand = (L[-2], L[-1], c) if (k - 2) % 2 == 0 else (L[-1], L[-2], c)
            if cand in rotations(tris[j]):
                return j, c
        return None

    for s in range(n):
        if used[s]:
            continue
        # start rotation: prefer one whose last edge has an unused neighbour
        best = tris[s]
        for r in rotations(tris[s]):
            if any(not used[j] and j != s for j in edges[frozenset((r[1], r[2]))]):
                best = r
                break
        if L:
            L += [L[-1], best[0]]
            if len(L) % 2:
                L.append(best[0])
        L += list(best)
        used[s] = True
        while True:
            nx = next_from_end()
            if nx is None:
                break
            used[nx[0]] = True
            L.append(nx[1])
    return L


def strip_triangles(idx):
    """Effective (oriented) non-degenerate triangles of a strip."""
    out = []
    for k in range(2, len(idx)):
        a, b, c = idx[k - 2], idx[k - 1], idx[k]
        if len({a, b, c}) < 3:
            continue
        out.append((a, b, c) if (k - 2) % 2 == 0 else (b, a, c))
    return out

# --------------------------------------------------------------------------------------------- builder

RIGID_LAYOUT_ATTRS = [(0, 0, 2, 0, 0), (0, 12, 2, 3, 0), (0, 24, 0xD, 0xA, 0), (0, 28, 1, 5, 0)]
DEFAULT_LIGHT = {'a': [1.0] * 7, 'flags': 0x111, 'spec': [1.0] * 3, 'power': 100.0, 'b': [0.0] * 3, 'tail': (0xFFFF, 0)}
ALPHA_LIGHT = dict(DEFAULT_LIGHT, power=20.0)


def build_rigid(buffers, lights=None, joint_pos=(0.0, 0.0, 0.0), mm=None):
    """Build a rigid weapon G1M model: one joint (the grip, at the origin), 36-byte vertices
    (f32x3 POSITION, f32x3 NORMAL, u8x4n COLOR, f32x2 TEXCOORD), triangle strips, one material (G1T texture 0).

    buffers: [{'verts': [(pos3, nrm3, rgba4, uv2)], 'idx': strip (buffer-global indices), 'alpha': bool,
               'parts': [(vstart, vcount, istart, icount)] (optional, default one part = whole buffer)}]
    Opaque buffers come first. Each buffer gets its own vertex buffer, layout, palette [(0, 0, 0)], index
    buffer and one mesh-group entry per lod; each part is one submesh with its own lighting block
    (submesh word 3 = submesh index). This is the layout of every stock rigid weapon.
    lights: one 0x10001 block per submesh (default: power 100 opaque, 20 alpha).
    joint_pos / mm: joint 0 position and the MM1G matrix (identity; W036 has 1e-15 noise here).
    """
    for b in buffers:
        b.setdefault('parts', [(0, len(b['verts']), 0, len(b['idx']))])
    if [b['alpha'] for b in buffers] != sorted(b['alpha'] for b in buffers):
        raise ValueError('opaque buffers must come first')
    nsub = sum(len(b['parts']) for b in buffers)
    if lights is None:
        lights = [ALPHA_LIGHT if b['alpha'] else DEFAULT_LIGHT for b in buffers for _ in b['parts']]
    layout_base = {'attrs': RIGID_LAYOUT_ATTRS}
    vbufs, layouts, pals, ibufs, subs, groups = [], [], [], [], [], []
    allpos = []
    for i, b in enumerate(buffers):
        verts = [{(0, 0): tuple(v[0]), (3, 0): tuple(v[1]), (0xA, 0): tuple(v[2]), (5, 0): tuple(v[3])} for v in b['verts']]
        allpos += [v[0] for v in b['verts']]
        if len(verts) > 0x10000:
            raise ValueError('16-bit indices: too many vertices')
        vbufs.append({'unk': 0, 'stride': 36, 'count': len(verts), 'data': encode_vertices(verts, layout_base, 36)})
        layouts.append({'refs': [i], 'attrs': list(RIGID_LAYOUT_ATTRS)})
        pals.append([(0, 0, 0)])
        ibufs.append({'bits': 16, 'idx': list(b['idx'])})
        ids = []
        for vstart, vcount, istart, icount in b['parts']:
            ids.append(len(subs))
            subs.append([0x3F if b['alpha'] else 0x37, i, i, len(subs), 0, 0, 0, i, 1, 4, vstart, vcount, istart, icount])
        groups.append(ids)
    assert len(subs) == nsub == len(lights)
    lods = []
    for lod, name in ((0, b'STD'), (1, b'SHADOW')):
        ents = [{'name': name, 'type': 0, 'ext': -1, 'ids': ids} for ids in groups]
        lods.append({'h': [0, lod, 0], 'n_opaque': sum(not b['alpha'] for b in buffers),
                     'n_alpha': sum(bool(b['alpha']) for b in buffers), 'entries': ents})
    # bbox = exact f32 min/max of all positions (true for every stock weapon)
    f32 = [struct.unpack('<3f', struct.pack('<3f', *p)) for p in allpos]
    bbox = [min(p[k] for p in f32) for k in range(3)] + [max(p[k] for p in f32) for k in range(3)]
    gm = {'platform': b'DX9\0', 'unk': 0, 'bbox': bbox, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': [dict(x) for x in lights]}),
        (0x10002, [{'hdr': [0, 1, 1, 0], 'tex': [[0, 0, 1, 4, 4, 4]]}]),
        (0x10003, {'n': 1, 'raw': b'\0\0\0\0'}),
        (0x10004, vbufs), (0x10005, layouts), (0x10006, pals), (0x10007, ibufs), (0x10008, subs), (0x10009, lods)]}
    sk = {'flags': 1, 'layers': 1, 'x': 0, 'index': [0], 'gap': b'\0\0',
          'joints': [{'scale': [1.0, 1.0, 1.0], 'parent': -1, 'rot': [0.0, -0.0, 0.0, 1.0], 'pos': list(joint_pos) + [1.0]}]}
    mm = mm or [[1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]]
    m = {'version': b'2300', 'hdr_unk': 0, 'chunks': [['FM1G', b'0200', None], ['SM1G', b'1300', sk],
                                                       ['MM1G', b'0200', [list(x) for x in mm]], ['GM1G', b'0400', gm]]}
    m['chunks'][0][2] = fm1g_counts(m)
    return m


def extract_rigid(m):
    """Mesh inputs of a stock rigid file for build_rigid (vertices, strips, alpha flag, parts, lighting
    blocks, joint position, MM1G). Used by roundtrip --rebuild."""
    s = sections(m)
    buffers = []
    for i, vb in enumerate(s[0x10004]):
        lay = next(x for x in s[0x10005] if x['refs'] == [i])
        dv = decode_vertices(vb, lay)
        subs = [x for x in s[0x10008] if x[1] == i]
        if any(x[7] != i or x[2] != i for x in subs) or not subs:
            raise ValueError('buffer %d: not the one-buffer-per-group layout' % i)
        buffers.append({'verts': [(v[(0, 0)], v[(3, 0)], v[(0xA, 0)], v[(5, 0)]) for v in dv],
                        'idx': s[0x10007][i]['idx'], 'alpha': bool(subs[0][0] & 8),
                        'parts': [tuple(x[10:14]) for x in subs]})
    lights = [s[0x10001]['blocks'][x[3]] for x in s[0x10008]]
    return buffers, lights, chunk(m, 'SM1G')['joints'][0]['pos'][:3], chunk(m, 'MM1G')


def is_rigid_simple(m):
    """1 joint, no extra chunks (no cloth), every vertex buffer 36 bytes."""
    s = sections(m)
    names = [c[0] for c in m['chunks']]
    return (names == ['FM1G', 'SM1G', 'MM1G', 'GM1G'] and len(chunk(m, 'SM1G')['joints']) == 1
            and all(v['stride'] == 36 for v in s[0x10004]))

# --------------------------------------------------------------------------------------------- PS2


def ps2_to_pc(p):
    return (p[0], -p[1], -p[2])


def ps2_triangles(groups):
    """(verts, tris, group) from ps2_wmodel.parse groups, in PC space, welded, oriented by vertex normals."""
    keymap, verts, tris = {}, [], []
    stats = {'flipped': 0, 'kept': 0, 'degenerate': 0, 'ambiguous': 0}
    for gi, g in enumerate(groups):
        for b in g['batches']:
            vs = b['verts']
            ids = []
            for v in vs:
                key = (ps2_to_pc(v['pos']), ps2_to_pc(v['nrm']), tuple(v['uv']))
                key = tuple(tuple(struct.unpack('<%df' % len(x), struct.pack('<%df' % len(x), *x))) for x in key)
                if key not in keymap:
                    keymap[key] = len(verts)
                    verts.append(key)
                ids.append(keymap[key])
            ptype = b['prim'] & 7
            for i in range(2, len(vs)):
                if ptype == 4:
                    if vs[i]['adc']:
                        continue
                elif ptype == 3:
                    if i % 3 != 2:
                        continue
                else:
                    raise ValueError('prim %d' % ptype)
                t = (ids[i - 2], ids[i - 1], ids[i])
                if len(set(t)) < 3 or len({verts[k][0] for k in t}) < 3:
                    stats['degenerate'] += 1
                    continue
                dp = _orient_ok(t, verts)
                if abs(dp) < 1e-9:
                    stats['ambiguous'] += 1
                if dp < 0:
                    t = (t[0], t[2], t[1])
                    stats['flipped'] += 1
                else:
                    stats['kept'] += 1
                tris.append((t, gi))
    return verts, tris, stats


def convert_ps2(entry, alpha_split='auto', tex_entry=None):
    """PS2 rigid weapon entry -> (G1M model, report dict)."""
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
    import ps2fmt
    import ps2_wmodel
    sk, groups = ps2_wmodel.parse(ps2fmt.load(entry))
    if sk['count']:
        raise ValueError('entry %d is skinned (%d bones): rigid converter only' % (entry, sk['count']))
    verts, tris, stats = ps2_triangles(groups)
    alpha_tri = set()
    if alpha_split == 'auto':
        import g1t_write
        w, h, alpha = g1t_write.ps2_alpha(tex_entry if tex_entry is not None else entry + 114)
        for n, (t, gi) in enumerate(tris):
            uvs = [verts[k][2] for k in t]
            if any(alpha[y * w + x] < 128 for x, y in uv_texels(uvs, w, h)):
                alpha_tri.add(n)
    subs = []
    for want_alpha in (False, True):
        sel = [t for n, (t, gi) in enumerate(tris) if (n in alpha_tri) == want_alpha]
        if not sel:
            continue
        used = sorted({k for t in sel for k in t})
        remap = {k: i for i, k in enumerate(used)}
        local = [tuple(remap[k] for k in t) for t in sel]
        vlist = [(verts[k][0], verts[k][1], (255, 255, 255, 255), verts[k][2]) for k in used]
        idx = build_strip(local)
        if len(vlist) > 0xFFFF:
            raise ValueError('too many vertices')
        subs.append({'verts': vlist, 'idx': idx, 'alpha': want_alpha})
    m = build_rigid(subs)
    rep = dict(stats, ps2_verts=sum(b['nv'] for g in groups for b in g['batches']), welded=len(verts),
               triangles=len(tris), submeshes=[(('alpha' if s['alpha'] else 'opaque'), len(s['verts']),
                                                 len(strip_triangles(s['idx'])), len(s['idx'])) for s in subs])
    return m, rep


def uv_texels(uvs, w, h):
    """Texels whose centres lie inside a UV triangle (wrapped); at least the centroid texel."""
    pts = [(u * w, v * h) for u, v in uvs]
    (ax, ay), (bx, by), (cx, cy) = pts
    den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    out = []
    if abs(den) > 1e-12:
        for y in range(int(math.floor(min(p[1] for p in pts))), int(math.floor(max(p[1] for p in pts))) + 1):
            for x in range(int(math.floor(min(p[0] for p in pts))), int(math.floor(max(p[0] for p in pts))) + 1):
                px, py = x + 0.5, y + 0.5
                l1 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
                l2 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
                if l1 >= 0 and l2 >= 0 and 1 - l1 - l2 >= 0:
                    out.append((x % w, y % h))
    if not out:
        out = [(int(sum(p[0] for p in pts) / 3) % w, int(sum(p[1] for p in pts) / 3) % h)]
    return out

# --------------------------------------------------------------------------------------------- checks


def mesh_triangles(m):
    """[(p0, p1, p2, n0, n1, n2)] of every submesh, for checks and silhouettes."""
    s = sections(m)
    out = []
    for sub in s[0x10008]:
        vb = s[0x10004][sub[1]]
        lay = next(x for x in s[0x10005] if sub[1] in x['refs'])
        dv = decode_vertices(vb, lay)
        idx = s[0x10007][sub[7]]['idx'][sub[12]:sub[12] + sub[13]]
        for a, b, c in strip_triangles(idx):
            out.append(tuple(dv[k][(0, 0)] for k in (a, b, c)) + tuple(dv[k][(3, 0)] for k in (a, b, c)))
    return out


def winding_stats(m):
    pos = neg = 0
    for t in mesh_triangles(m):
        vs = [(t[k], t[k + 3]) for k in range(3)]
        if _orient_ok((0, 1, 2), vs) > 0:
            pos += 1
        else:
            neg += 1
    return pos, neg


def roundtrip(files, rebuild):
    exact = rb_exact = rb_total = 0
    fm_bad = []
    for f in files:
        d = open(f, 'rb').read()
        m = parse(d)
        w = write(m)
        ok = w == d
        exact += ok
        name = os.path.basename(f)
        names = [c[0] for c in m['chunks']]
        fm = fm1g_counts(m)
        stock_fm = chunk(m, 'FM1G')
        if 'LLOC' not in names:
            if fm != stock_fm:
                fm_bad.append((name, [(i, a, b) for i, (a, b) in enumerate(zip(fm, stock_fm)) if a != b]))
        line = '%-26s parse->write %s' % (name, 'byte-exact' if ok else 'DIFF')
        if rebuild and is_rigid_simple(m):
            rb_total += 1
            bufs, lights, jpos, mm = extract_rigid(m)
            w2 = write(build_rigid(bufs, lights, jpos, mm))
            same = w2 == d
            rb_exact += same
            line += ', rebuild %s' % ('byte-exact' if same else 'DIFF: ' + diff_summary(m, parse(w2)))
        if not ok or rebuild:
            print(line)
    print('parse->write byte-exact: %d / %d' % (exact, len(files)))
    if rebuild:
        print('rebuild via build_rigid byte-exact: %d / %d simple rigid files' % (rb_exact, rb_total))
    print('FM1G derived == stock (files without LLOC): %s' % ('all' if not fm_bad else fm_bad))


def diff_summary(a, b):
    out = []
    for (ma, va, ba), (mb, vb, bb) in zip(a['chunks'], b['chunks']):
        if ma != mb:
            out.append('chunk order')
            continue
        if ma == 'GM1G':
            if ba['bbox'] != bb['bbox']:
                out.append('bbox')
            for (ta, xa), (tb, xb) in zip(ba['sections'], bb['sections']):
                if xa != xb:
                    out.append('sec %#x' % ta)
        elif ba != bb:
            out.append(ma)
    return ','.join(out)

# --------------------------------------------------------------------------------------------- silhouettes


def obj_triangles(path):
    vs, tris = [], []
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == 'v':
            vs.append(tuple(float(x) for x in p[1:4]))
        elif p[0] == 'f':
            ids = [int(x.split('/')[0]) - 1 for x in p[1:]]
            for k in range(1, len(ids) - 1):
                tris.append((vs[ids[0]], vs[ids[k]], vs[ids[k + 1]]))
    return tris


def silhouettes(out_dir, items):
    """One PNG per item: top (blade plane X-Z) above side (edge view X-Y), 1 px/unit, grey grip line at X=0."""
    sys.path.insert(0, HERE)
    import silhouette as S
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for label, tris in items:
        x0, W, H1, H2 = -100, 420, 120, 40
        img = [(255, 255, 255)] * (W * (H1 + H2 + 2))
        for yy in range(H1 + H2 + 2):
            img[yy * W - x0] = (200, 200, 200)
        for xx in range(W):
            img[H1 * W + xx] = (200, 200, 200)
            img[(H1 // 2) * W + xx] = (235, 235, 235) if img[(H1 // 2) * W + xx] == (255, 255, 255) else img[(H1 // 2) * W + xx]
        S.raster(tris, 0, 2, x0, -H1 // 2, W, H1, img, W, 0, (20, 20, 120))
        S.raster(tris, 0, 1, x0, -H2 // 2, W, H2, img, W, H1 + 2, (120, 20, 20))
        path = os.path.join(out_dir, label + '.png')
        S.write_png(path, W, H1 + H2 + 2, img)
        paths.append(path)
    return paths


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    if a[0] == 'roundtrip':
        rebuild = '--rebuild' in a
        files = [x for x in a[1:] if not x.startswith('--')]
        if not files:
            import glob
            files = sorted(glob.glob(os.path.join(STOCK, '*.g1m')))
        roundtrip(files, rebuild)
    elif a[0] == 'ps2':
        entry, out = int(a[1]), a[2]
        split = a[a.index('--alpha-split') + 1] if '--alpha-split' in a else 'auto'
        tex = int(a[a.index('--tex') + 1]) if '--tex' in a else None
        m, rep = convert_ps2(entry, split, tex)
        d = write(m)
        assert write(parse(d)) == d
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        open(out, 'wb').write(d)
        print('%s: %d bytes, %s, winding (front, back) = %s' % (out, len(d), rep, winding_stats(parse(d))))
    elif a[0] == 'silhouettes':
        out_dir = a[1]
        items = []
        for p in a[2:]:
            label = os.path.splitext(os.path.basename(p))[0]
            if p.endswith('.obj'):
                items.append(('ps2obj_' + label, [t for t in obj_triangles(p)]))
            else:
                items.append(('g1m_' + label, [t[:3] for t in mesh_triangles(parse(open(p, 'rb').read()))]))
        for p in silhouettes(out_dir, items):
            print(p)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
