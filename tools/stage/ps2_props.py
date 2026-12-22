"""PS2-only map props -> PC stage object data (G1M H/L/C, COLK, G1T), static, standard library only.

    python -I ps2_props.py selftest [k ...]       stock rebuild checks: stage G1M writer (H/M/L/C) and COLK
                                                  builder against the real PC files (default maps 0-22)
    python -I ps2_props.py convert K [--tex-scale N]  convert map K's unpaired groups and print a summary
                                                  (stage_layout.py K does this and writes the files)
    python -I ps2_props.py validate K             structural check of extracted/port/stage_maps/ps2_KK/
    python -I ps2_props.py obj K [--top n | members ...]  OBJ + MTL + PNG of converted props (members = the
                                                  ps2_members column of converted.tsv), decoded back from the
                                                  written ps2_KK files, into ps2_KK/obj/
    python -I ps2_props.py texlink                proof of the chunk texture index -> bank link (shared maps)
    python -I ps2_props.py crosscheck [k ...]     convert shared-map props that have a PC twin and compare with
                                                  the real PC G1M / ModelC / COLK (default maps 0-22)

Formats established here (docs/re/ps2_maps.md section 7):
  PS2 part-3 model = chunks. Chunk header {u32 size in bytes (0xFFFFFFFF = last chunk), u32 TEXTURE (index into
  bank 1004+k), u32 n, u32 0}, then VIF batches up to MSCAL. ps2_geom.decode_model() reads the whole model as one
  VIF stream and loses the last chunk (its 0xFFFFFFFF header parses as an UNPACK); decode_chunks() here does not.
  Batches with 2*nv V3-32 vectors carry unit normals in the second half.
  Bank 1004+k: u32 n, n x 20-byte records {u8 w?, u8 h?, u16, u32 tim2_offset, u32 0, u16 1, u16 4, u16 tbp,
  u16 index+1}; part 2 = n x 64-byte GS setups (TEX0 = index, CLAMP_1 at +32).
  PS2 -> PC: positions (x, -y, -z); strip triangle (a, b, c) -> PC (a, c, b) (normal = cross(b - a, c - a));
  UVs unchanged; vertex colour rgb unchanged (clamped to 255), alpha 0x80 -> 255.
  Part 5 (collision) at instance coll_off (0x80000000 = none): {f32 bbmin[4], bbmax[4], u32 ntri, u32 nvert, 0, 0,
  ntri x {f32 n[3], 1, f32 d, 0, 0, 0}, nvert x f32 xyz1}: a triangle soup (nvert = 3 ntri) in PC triangle order
  after the axis flip; or a primitive (ntri 1, nvert 0: {cx, 0, cz, 1}, {f32 r, u32 2, 0, 0}) that the PC turns
  into a 16-vertex, 8-triangle open box.
  PC ModelC G1M = that soup: stride 28 (pos, normal, colour), flat normals, welded by (pos, normal), one strip.
  COLK entry = derived from the ModelC G1M: {u32 nv, ni, ntri, align8(ni), 0x20, 0x40, 0x40 + 16 nv, off_planes},
  bbox max (xyz1), bbox min (xyz1), nv x trunc(pos) xyz1, ni u16 strip indices (zero pad to 16), ntri x plane
  {n, -n.a} of the non-degenerate strip triangles.
"""
import collections
import hashlib
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _d in (HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'weapon'), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'g1t')):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import ps2fmt  # noqa: E402
import ps2_geom  # noqa: E402
import pc_stage  # noqa: E402
import pairing as PR  # noqa: E402
import g1m_write as G  # noqa: E402

CACHE = os.path.join(PR.OUT, 'cache', 'ps2_props')
H_ATTRS = [(0, 0, 2, 0, 0), (0, 12, 2, 3, 0), (0, 24, 0xD, 0xA, 0), (0, 28, 1, 5, 0)]   # pos, normal, colour, uv
C_ATTRS = H_ATTRS[:3]                                                                  # pos, normal, colour
# the commonest stock prop lighting block (594 of 1,885 H G1Ms on S01/S13) and the stock collision block
H_LIGHT = {'a': [1.0] * 7, 'flags': 0x133, 'spec': [0.4] * 3, 'power': 20.0, 'b': [0.0] * 3, 'tail': (0xFFFF, 0)}
C_LIGHT = {'a': [1.0] * 7, 'flags': 0x33, 'spec': [0.0] * 3, 'power': 0.0, 'b': [0.0] * 3, 'tail': (0xFFFF, 0)}
CREASE = math.cos(math.radians(60))
G1T_FLAG = 2            # per-texture word of every stock S##-Model.g1t
SPEC_ALPHA = 144        # alpha of opaque texels (stock median; PS2 0x80 = opaque)
NO_COLL = 0x80000000
PRIM_TOP_PS2 = 4000.0    # the usual PS2 primitive-collision top (83 of the 88 paired primitives)
PRIM_TOP_PC = 1500.0     # what the converter writes instead (the most common PC top of those; inferred)


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


# ============================================================================== PS2 side
def decode_chunks(p, a, e):
    """Part-3 model p[a:e] -> [(texture index, chunk header word 2, batches)]."""
    out, q = [], a
    while q + 16 <= e:
        size, tex, n, _ = struct.unpack_from('<4I', p, q)
        end = e if size == 0xFFFFFFFF else q + size
        _, bs = ps2_geom.decode_model(p, q, end)
        out.append((tex, n, bs))
        if size == 0xFFFFFFFF or end >= e:
            break
        q = end
    return out


class Bank:
    """Stage texture bank 1004+k and the part-2 GS setups."""

    def __init__(self, k):
        self.k = k
        self.d = ps2fmt.load(1004 + k)
        self.n = struct.unpack_from('<I', self.d, 0)[0]
        self.offs = [struct.unpack_from('<I', self.d, 4 + 20 * i + 4)[0] for i in range(self.n)]
        g, P = ps2_geom.parts(k)
        o, s = P[2]
        self.gs = g[o:o + s]
        self._px = {}

    def clamp(self, i):
        """(wrap_u, wrap_v): CLAMP_1 WMS/WMT == 0 (repeat) in the part-2 setup of texture i."""
        v = struct.unpack_from('<Q', self.gs, 64 * i + 32)[0] if 64 * i + 40 <= len(self.gs) else 0
        return (v & 3) == 0, ((v >> 2) & 3) == 0

    def texture(self, i):
        """(w, h, [(r, g, b, a_raw)]) with the raw PS2 alpha (0x80 = opaque)."""
        if i not in self._px:
            import tim2png
            saved = tim2png._a
            tim2png._a = lambda v: v
            try:
                w, h, rgba, info = next(tim2png.pictures(self.d[self.offs[i]:]))
            finally:
                tim2png._a = saved
            self._px[i] = (w, h, [tuple(rgba[j:j + 4]) for j in range(0, len(rgba), 4)])
        return self._px[i]

    def is_alpha(self, i):
        w, h, px = self.texture(i)
        return sum(1 for q in px if q[3] < 0x78) > 0


def rel_xform(m0, m):
    """Member m's model space -> member 0's frame, PS2 axes (PS2Map.world then PS2Map.local), as (M, o)."""
    r0, r = m0['rot'], m['rot']
    R0 = [[r0[4 * j + i] for i in range(3)] for j in range(3)]
    Rm = [[r[4 * j + i] for i in range(3)] for j in range(3)]
    M = [[sum(R0[j][i] * Rm[c][i] for i in range(3)) for c in range(3)] for j in range(3)]
    d = [m['t'][i] - m0['t'][i] for i in range(3)]
    o = [sum(R0[j][i] * d[i] for i in range(3)) for j in range(3)]
    ident = m is m0 or (all(abs(M[j][c] - (j == c)) < 1e-9 for j in range(3) for c in range(3)) and all(abs(x) < 1e-9 for x in o))
    return None if ident else (M, o)


def to_pc(v, xf, vec=False):
    """PS2 model-space point (or direction) -> PC group space: member transform, then axes (x, -y, -z)."""
    if xf:
        M, o = xf
        v = [M[j][0] * v[0] + M[j][1] * v[1] + M[j][2] * v[2] + (0 if vec else o[j]) for j in range(3)]
    return (f32(v[0]), f32(-v[1]), f32(-v[2]))


def p5_entry(p5, off):
    """-> ('none', None) | ('tris', [(A, B, C) PS2 model space]) | ('prim', bbox6) | ('other', bbox6)."""
    if off >= NO_COLL or off + 48 > len(p5):
        return 'none', None
    bb = struct.unpack_from('<3f', p5, off) + struct.unpack_from('<3f', p5, off + 16)
    nt, nv = struct.unpack_from('<2I', p5, off + 32)
    if nv == 3 * nt and nt and off + 48 + 32 * nt + 16 * nv <= len(p5):
        base = off + 48 + 32 * nt
        P = [struct.unpack_from('<3f', p5, base + 16 * j) for j in range(nv)]
        return 'tris', [tuple(P[3 * j:3 * j + 3]) for j in range(nt)]
    if nt == 1 and nv == 0:
        return 'prim', bb
    return 'other', bb


# ============================================================================== geometry helpers
def cross(u, v):
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def norm(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / L, v[1] / L, v[2] / L) if L > 1e-12 else (0.0, 0.0, 0.0)


def face_normal(A, B, C):
    return cross(sub(B, A), sub(C, A))


def smooth_normals(tris):
    """tris: [(P0, P1, P2)] -> per-corner normals; area-weighted over faces at the same position within the
    crease angle (60 degrees)."""
    fn = [face_normal(*t) for t in tris]
    fu = [norm(n) for n in fn]
    at = collections.defaultdict(list)
    for i, t in enumerate(tris):
        for P in t:
            at[(round(P[0], 2), round(P[1], 2), round(P[2], 2))].append(i)
    out = []
    for i, t in enumerate(tris):
        cn = []
        for P in t:
            s = [0.0, 0.0, 0.0]
            for j in at[(round(P[0], 2), round(P[1], 2), round(P[2], 2))]:
                if fu[j][0] * fu[i][0] + fu[j][1] * fu[i][1] + fu[j][2] * fu[i][2] >= CREASE:
                    for c in range(3):
                        s[c] += fn[j][c]
            n = norm(s)
            cn.append(n if n != (0.0, 0.0, 0.0) else fu[i])
        out.append(cn)
    return out


def weld(corners):
    """corners: [vertex tuple] (3 per triangle) -> (verts, local triangles)."""
    idx, verts, tris = {}, [], []
    for i in range(0, len(corners), 3):
        t = []
        for v in corners[i:i + 3]:
            if v not in idx:
                idx[v] = len(verts)
                verts.append(v)
            t.append(idx[v])
        tris.append(tuple(t))
    return verts, tris


def fbox(points):
    return [min(p[i] for p in points) for i in range(3)] + [max(p[i] for p in points) for i in range(3)]


# ============================================================================== PC G1M (stage layout)
def build_stage(buffers, materials, lights, collision=False, joint=None, mm=None):
    """Stage prop G1M: one joint at the origin, identity MM1G, one vertex buffer + index buffer (triangle strip,
    16-bit) per entry of `buffers`, opaque buffers first.
    buffers: [{'verts': [(pos3, nrm3, rgba4, uv2)] (collision: no uv), 'idx': strip, 'alpha': bool,
               'parts': [(vstart, vcount, istart, icount, material, light)]}]
    materials: [texture index] (H/M/L) or ignored (collision: one empty material)
    Submesh record: {flags 0x37 opaque / 0x3F alpha / 0x17 collision, vbuf, layout, light, 0, 0, material, ibuf,
    1, 4, vstart, vcount, istart, icount}. Mesh groups STD and SHADOW: one entry per buffer.
    joint / mm: SM1G joint 0 and MM1G matrix (default identity; some stock files carry 1e-14 noise there)."""
    if [b['alpha'] for b in buffers] != sorted(b['alpha'] for b in buffers):
        raise ValueError('opaque buffers must come first')
    attrs, stride = (C_ATTRS, 28) if collision else (H_ATTRS, 36)
    lay = {'attrs': attrs}
    vbufs, layouts, pals, ibufs, subs, groups, allpos = [], [], [], [], [], [], []
    for i, b in enumerate(buffers):
        if len(b['verts']) > 0xFFFF:
            raise ValueError('16-bit indices: %d vertices' % len(b['verts']))
        vs = []
        for v in b['verts']:
            d = {(0, 0): tuple(v[0]), (3, 0): tuple(v[1]), (0xA, 0): tuple(v[2])}
            if not collision:
                d[(5, 0)] = tuple(v[3])
            vs.append(d)
        allpos += [v[0] for v in b['verts']]
        vbufs.append({'unk': 0, 'stride': stride, 'count': len(vs), 'data': G.encode_vertices(vs, lay, stride)})
        layouts.append({'refs': [i], 'attrs': list(attrs)})
        pals.append([(0, 0, 0)])
        ibufs.append({'bits': 16, 'idx': list(b['idx'])})
        ids = []
        for vstart, vcount, istart, icount, mat, light in b['parts']:
            ids.append(len(subs))
            flag = 0x17 if collision else 0x3F if b['alpha'] else 0x37
            subs.append([flag, i, i, light, 0, 0, mat, i, 1, 4, vstart, vcount, istart, icount])
        groups.append(ids)
    lods = []
    for lod, name in ((0, b'STD'), (1, b'SHADOW')):
        lods.append({'h': [0, lod, 0], 'n_opaque': sum(not b['alpha'] for b in buffers),
                     'n_alpha': sum(bool(b['alpha']) for b in buffers),
                     'entries': [{'name': name, 'type': 0, 'ext': -1, 'ids': ids} for ids in groups]})
    p32 = [tuple(f32(c) for c in p) for p in allpos]
    bbox = fbox(p32)
    mats = ([{'hdr': [0, 0, 0, 0xFFFFFFFF], 'tex': []}] if collision else
            [{'hdr': [0, 1, 1, 0], 'tex': [[t, 0, 1, 4, 4, 4]]} for t in materials])
    gm = {'platform': b'DX9\0', 'unk': 0, 'bbox': bbox, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': [dict(x) for x in lights]}),
        (0x10002, mats),
        (0x10003, {'n': 1, 'raw': b'\0\0\0\0'}),
        (0x10004, vbufs), (0x10005, layouts), (0x10006, pals), (0x10007, ibufs), (0x10008, subs), (0x10009, lods)]}
    sk = {'flags': 1, 'layers': 1, 'x': 0, 'index': [0], 'gap': b'\0\0',
          'joints': [joint or {'scale': [1.0, 1.0, 1.0], 'parent': -1, 'rot': [0.0, -0.0, 0.0, 1.0], 'pos': [0.0, 0.0, 0.0, 1.0]}]}
    m = {'version': b'2300', 'hdr_unk': 0, 'chunks': [
        ['FM1G', b'0200', None], ['SM1G', b'1300', sk],
        ['MM1G', b'0200', mm or [[1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]]],
        ['GM1G', b'0400', gm]]}
    m['chunks'][0][2] = G.fm1g_counts(m)
    return G.write(m)


def extract_stage(m):
    """Inputs of build_stage() from a stock stage G1M (for the rebuild self-test); None if not that layout."""
    s = G.sections(m)
    coll = all(len(x['attrs']) == 3 for x in s[0x10005])
    if any(x['attrs'] != (C_ATTRS if coll else H_ATTRS) for x in s[0x10005]):
        return None      # e.g. the 48-byte sway layout (extra f32x3 at +12, mesh groups STD-B1 / SM-B1c)
    if any(x['refs'] != [i] for i, x in enumerate(s[0x10005])) or len(s[0x10007]) != len(s[0x10004]):
        return None
    buffers = []
    for i, vb in enumerate(s[0x10004]):
        dv = G.decode_vertices(vb, s[0x10005][i])
        subs = [x for x in s[0x10008] if x[1] == i]
        if not subs or any(x[2] != i or x[7] != i for x in subs):
            return None
        verts = [(v[(0, 0)], v[(3, 0)], v[(0xA, 0)]) + (() if coll else (v[(5, 0)],)) for v in dv]
        buffers.append({'verts': verts, 'idx': s[0x10007][i]['idx'], 'alpha': bool(subs[0][0] & 8),
                        'parts': [tuple(x[10:14]) + (x[6], x[3]) for x in subs]})
    mats = [x['tex'][0][0] if x['tex'] else 0 for x in s[0x10002]]
    return buffers, mats, s[0x10001]['blocks'], coll, G.chunk(m, 'SM1G')['joints'][0], G.chunk(m, 'MM1G')


def mesh_triangles(g):
    """[(P0, P1, P2, N0, N1, N2, uv0, uv1, uv2, material)] of a G1M (bytes)."""
    m = G.parse(g)
    s = G.sections(m)
    out = []
    for sb in s[0x10008]:
        dv = G.decode_vertices(s[0x10004][sb[1]], s[0x10005][sb[2]])
        idx = s[0x10007][sb[7]]['idx'][sb[12]:sb[12] + sb[13]]
        for a, b, c in G.strip_triangles(idx):
            vs = [dv[j] for j in (a, b, c)]
            out.append(tuple(v[(0, 0)] for v in vs) + tuple(v[(3, 0)] for v in vs) +
                       tuple(v.get((5, 0), (0.0, 0.0)) for v in vs) + (sb[6],))
    return out


# ============================================================================== COLK
def colk_entry(g):
    """COLK entry of a ModelC G1M (bytes); header, bbox, vertices and indices are byte-exact on all 4,838 stock
    entries, planes agree to float rounding (selftest)."""
    m = G.parse(g)
    s = G.sections(m)
    dv = G.decode_vertices(s[0x10004][0], s[0x10005][0])
    idx = s[0x10007][0]['idx']
    bb = G.chunk(m, 'GM1G')['bbox']
    P = [tuple(float(math.trunc(c)) for c in v[(0, 0)]) for v in dv]
    tris = G.strip_triangles(idx)
    nv, ni = len(P), len(idx)
    ov = 0x40
    oi = ov + 16 * nv
    op = (oi + 2 * ni + 15) & ~15
    out = bytearray(struct.pack('<8I', nv, ni, len(tris), (ni + 7) & ~7, 0x20, ov, oi, op))
    out += struct.pack('<8f', bb[3], bb[4], bb[5], 1.0, bb[0], bb[1], bb[2], 1.0)
    for p in P:
        out += struct.pack('<4f', p[0], p[1], p[2], 1.0)
    out += struct.pack('<%dH' % ni, *idx)
    out += bytes(op - len(out))
    for a, b, c in tris:
        n = norm(face_normal(P[a], P[b], P[c]))
        out += struct.pack('<4f', n[0], n[1], n[2], -(n[0] * P[a][0] + n[1] * P[a][1] + n[2] * P[a][2]))
    return bytes(out)


# ============================================================================== textures
def _wrap_weights(n_in, n_out, kern, support, wrap):
    out = []
    for o in range(n_out):
        c = (o + 0.5) * n_in / n_out - 0.5
        lo, hi = int(math.floor(c - support)) + 1, int(math.floor(c + support))
        taps = [((i % n_in) if wrap else min(n_in - 1, max(0, i)), kern(i - c)) for i in range(lo, hi + 1)]
        s = sum(t[1] for t in taps)
        out.append([(i, wt / s) for i, wt in taps if wt])
    return out


def upscale(w, h, px, nw, nh, wrap_u, wrap_v):
    """Lanczos-3 on premultiplied colour (g1t_write conventions), wrapping the repeat axes like the PS2 sampler."""
    import g1t_write as T
    kern, support = T.FILTERS['lanczos3']
    img = [T.to_premul(px[y * w:(y + 1) * w], 128) for y in range(h)]
    wx = _wrap_weights(w, nw, kern, support, wrap_u)
    img = [[tuple(sum(row[i][c] * wt for i, wt in wl) for c in range(8)) for wl in wx] for row in img]
    wy = _wrap_weights(h, nh, kern, support, wrap_v)
    img = [[tuple(sum(img[i][x][c] * wt for i, wt in wl) for c in range(8)) for x in range(nw)] for wl in wy]
    return T.from_premul(img, 128)


def texture_blob(bank, i, scale):
    """One G1T texture record (8-byte header + DXT5 mips down to 4) for bank texture i, cached on disk."""
    import g1t_write as T
    w, h, px = bank.texture(i)
    wu, wv = bank.clamp(i)
    nw, nh = min(512, w * scale), min(512, h * scale)
    key = hashlib.md5(repr((w, h, px, nw, nh, wu, wv, SPEC_ALPHA, 1)).encode()).hexdigest()
    fn = os.path.join(CACHE, 'tex', key + '.bin')
    if os.path.exists(fn):
        with open(fn, 'rb') as f:
            return f.read()
    src = [(r, g, b, SPEC_ALPHA if a >= 0x80 else a) for r, g, b, a in px]
    out = upscale(w, h, src, nw, nh, wu, wv) if (nw, nh) != (w, h) else src
    levels = T.mip_chain(nw, nh, out, 128)
    data = b''.join(T.encode_dxt5(lw, lh, lp) for lw, lh, lp in levels)
    blob = bytes((len(levels) << 4, 0x08, (int(math.log2(nh)) << 4) | int(math.log2(nw)), 0)) + b'\x00\x10\x21\x00' + data
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    PR.write_cache(fn, blob)
    return blob


# ============================================================================== sec4 type
def plain_template():
    """The 928-byte body (sec4 bytes 32..960) shared by 4,762 of the 4,872 stock parts without points."""
    c = collections.Counter()
    for r in PR.stage(0).opl['sec4']:
        if not any(struct.unpack_from('<3I', r, 20)):
            c[r[32:]] += 1
    return c.most_common(1)[0][0]


def type_table():
    """-> (votes, combos). votes: (PS2 group kind, instance flags, H present, C present) -> Counter of PC sec4
    types, from the single-member / single-part pairs of the 23 shared maps, keyed by the paired PC part's own
    (H, C) combination; only types that stock parts use with the plain body are voted. combos: sec4 type ->
    Counter of (H present, C present) over every stock part (cached)."""
    fn = os.path.join(CACHE, 'types3.json')
    if os.path.exists(fn):
        with open(fn) as f:
            d = json.load(f)
        votes = {tuple(json.loads(k)): collections.Counter({int(t): n for t, n in v.items()}) for k, v in d['votes'].items()}
        combos = {int(t): collections.Counter({tuple(json.loads(c)): n for c, n in v.items()}) for t, v in d['combos'].items()}
        return votes, combos
    body = plain_template()
    plain, total = collections.Counter(), collections.Counter()
    combos = collections.defaultdict(collections.Counter)
    for k in PR.BASE:
        for r in PR.stage(k).opl['sec4']:
            t = struct.unpack_from('<I', r, 16)[0]
            total[t] += 1
            plain[t] += r[32:] == body and not any(struct.unpack_from('<3I', r, 20))
            h, _m, _l, c, _t = pc_stage.sec4_lods(r)
            combos[t][(h >= 0, c >= 0)] += 1
    ok = {t for t in total if plain[t] >= 0.9 * total[t]}
    table = collections.defaultdict(collections.Counter)
    for k in PR.BASE:
        pm = PR.PS2Map(k)
        st = PR.stage(k)
        with open(os.path.join(PR.CACHE, 'pairs%02d.json' % k)) as f:
            rec = json.load(f)
        for p in rec['pairs']:
            g = pm.groups[p['g']]
            if p['rotbad'] or len(g['mem']) != 1:
                continue
            _, _, parts = pc_stage.sec3_record(st.opl['sec3'][p['model']])
            if len(parts) != 1:
                continue
            h, _m, _l, c, t = pc_stage.sec4_lods(st.opl['sec4'][parts[0][0]])
            if t in ok:
                m = g['mem'][0]
                hc = (h >= 0, c >= 0)
                table[(g['kind'], m['flags']) + hc][t] += 1
                table[('flags', m['flags']) + hc][t] += 1
                table[('all',) + hc][t] += 1
    os.makedirs(CACHE, exist_ok=True)
    PR.write_cache(fn, json.dumps({'votes': {json.dumps(list(k)): dict(v) for k, v in table.items()},
                                   'combos': {str(t): {json.dumps(list(c)): n for c, n in v.items()}
                                              for t, v in combos.items()}}))
    return dict(table), dict(combos)


# C-only (no H) types whose sec5 row has +0x30 = 1 -> the nearest C-only type with +0x30 = 0. FUN_004d91a0 (the
# object-floor query) returns row+0x30 as the floor's slide flag, the way it returns the SlopeCell code
# (FUN_00482b00) for terrain, so a character cannot stand on such a floor. Stock gives the C-only slide type 37 only
# to invisible collision walls; a converted C-only part is the real collision of a visible PS2 prop (Ru Xu Kou's
# raised walkways, new models 97/98/100 on S27, all got 37 from the global vote and could not be walked on).
# 115 differs from 37 only at +0x0c and +0x30 (both 0) and is a stock C-only type (54 parts).
# Which parts: the PS2 member flag SLIDE_FLAG (ps2_maps.md 22). The PS2 ground query (0x19ca00) returns "slide" for
# an object floor when obj+0x88 & 0x1000 and "never slide" otherwise; on the 23 shared maps the C-only parts paired
# with a 0x1000 member have +0x30 = 1 in 78 of 82 cases and those without it +0x30 = 0 in 26 of 26. On S27 each
# walkway has one deck member without the flag (0x8084000) and two wall / embankment members with it (0x85000):
# the deck becomes 115, the walls and their 64-82 degree faces keep 37 and slide. (The engine's wall push only
# takes triangles with |n.y| < 0.0628, FUN_004b9ee0; a steeper face is a floor, and maps 24-28 have no 38-degree
# slide (T-SLIDE), so with 115 those faces could be walked and ridden up.)
NOSLIDE_C_ONLY = {37: 115}
SLIDE_FLAG = 0x1000


def pick_type(table, kind, flags, has_h=True, has_c=True):
    """Most voted type among the pairs whose PC part has the same (H present, C present) combination, and among
    types whose majority stock combination it is (a C-only part must not get a type stock gives to visible
    meshes, an H-only part not an H + C type). Fallback order: kind+flags, flags, global."""
    votes, combos = table
    combo = (has_h, has_c)

    def usual(t):
        c = combos.get(t)
        return bool(c) and c.most_common(1)[0][0] == combo
    for key, how in (((kind, flags), 'kind+flags'), (('flags', flags), 'flags'), (('all',), 'global')):
        c = collections.Counter({t: n for t, n in votes.get(key + combo, {}).items() if usual(t)})
        if c:
            t, n = c.most_common(1)[0]
            return t, how, n / sum(c.values())
    return 0, 'none', 0.0


# ============================================================================== conversion
class Prop:
    """One converted PS2 group = one PC Opl2 model."""

    def __init__(self, key, gis):
        self.key, self.gis = key, gis
        self.parts = []        # {'member', 'model', 'H', 'L', 'C', 'colk', 'type', 'type_how', 'type_share', 'src_bbox', 'coll'}
        self.bbox = None
        self.notes = []


def convert_member(pm, bank, k, m0, m, tex_ids, scale, stats):
    """-> part dict (H/L/C G1M bytes, COLK entry) for one PS2 group member, or None if it has nothing."""
    xf = rel_xform(m0, m)
    part = {'member': m['model'], 'H': None, 'L': None, 'C': None, 'colk': None, 'coll': 'none'}
    p3, recs, offs = pm.p3
    pos_all = []
    if m['model'] < len(offs) and offs[m['model']][0]:
        r = recs[m['model']]
        corners = []   # (pos, uv, rgba, tex, given normal or None)
        for tex, _n, bs in decode_chunks(p3, *offs[m['model']]):
            for b in bs:
                nv = b['nv']
                P = [to_pc(v, xf) for v in b['pos'][:nv]]
                N = [norm(to_pc(v, xf, vec=True)) for v in b['pos'][nv:2 * nv]] if len(b['pos']) >= 2 * nv else None
                for a, b1, c in ps2_geom.tris(b):
                    if c >= nv:
                        continue
                    tri = (a, c, b1)        # PS2 strip order reversed = PC order (normal = cross(b-a, c-a))
                    tp = [P[i] for i in tri]
                    fn = face_normal(*tp)
                    if fn[0] * fn[0] + fn[1] * fn[1] + fn[2] * fn[2] < 1e-8:
                        stats['degenerate'] += 1
                        continue
                    if N:   # the PS2 normals agree with this order on 99.9% of all stage triangles; follow them
                        vn = norm([N[a][q] + N[b1][q] + N[c][q] for q in range(3)])
                        if sum(x * y for x, y in zip(norm(fn), vn)) < -0.2:
                            tri = (a, b1, c)
                            tp = [P[i] for i in tri]
                            stats['flipped_to_ps2_normals'] += 1
                    for i in tri:
                        col = b['col'][i]
                        rgba = (min(255, int(round(col[0]))), min(255, int(round(col[1]))), min(255, int(round(col[2]))),
                                min(255, int(round(col[3] * 255 / 128))))
                        uv = tuple(f32(x) for x in b['uv'][i])
                        corners.append((tp[tri.index(i)], uv, rgba, tex, N[i] if N else None))
        ntri = len(corners) // 3
        stats['triangles'] += ntri
        if ntri:
            tris_p = [tuple(corners[3 * j + q][0] for q in range(3)) for j in range(ntri)]
            calc = smooth_normals(tris_p)
            # materials: one per PS2 texture; buffers: opaque, alpha
            texs = sorted(set(c[3] for c in corners))
            for t in texs:
                if t not in tex_ids:
                    tex_ids[t] = len(tex_ids)
            buffers = []
            for want_alpha in (False, True):
                sel_t = [t for t in texs if bank.is_alpha(t) == want_alpha]
                if not sel_t:
                    continue
                verts, idx, parts = [], [], []
                for mi, t in enumerate(sel_t):
                    cs = []
                    for j in range(ntri):
                        if corners[3 * j][3] != t:
                            continue
                        for q in range(3):
                            pos, uv, rgba, _, given = corners[3 * j + q]
                            n = given if given and given != (0.0, 0.0, 0.0) else calc[j][q]
                            cs.append((pos, tuple(f32(x) for x in n), rgba, uv))
                            stats['normals_ps2' if given else 'normals_computed'] += 1
                    vl, tl = weld(cs)
                    strip = G.build_strip(tl)
                    base_v = len(verts)
                    parts.append((base_v, len(vl), len(idx), len(strip), tex_ids[t], 0))
                    verts += vl
                    idx += [x + base_v for x in strip]
                buffers.append({'verts': verts, 'idx': idx, 'alpha': want_alpha, 'parts': parts})
                stats['alpha_buffers' if want_alpha else 'opaque_buffers'] += 1
            # materials = the map-local texture indices used (stage_layout adds the merged G1T base)
            mats_local = sorted(set(p[4] for b in buffers for p in b['parts']))
            remap = {t: n for n, t in enumerate(mats_local)}
            for b in buffers:
                b['parts'] = [p[:4] + (remap[p[4]], 0) for p in b['parts']]
            g = build_stage(buffers, mats_local, [H_LIGHT])
            part['H'] = g
            part['L'] = g          # LOD L = the same mesh (PS2 models are already low-poly); M is left out
            pos_all += [v[0] for b in buffers for v in b['verts']]
            src = []
            for cx in (r[4], r[8]):
                for cy in (r[5], r[9]):
                    for cz in (r[6], r[10]):
                        src.append(to_pc((cx, cy, cz), xf))
            part['src_bbox'] = fbox(src)
    # collision (part 5)
    kind, data = p5_entry(pm.p5, m['coll'])
    part['coll'] = kind
    ctris = []
    if kind == 'tris':
        for A, B, C in data:   # part-5 triangles are already in PC order after the axis flip
            ctris.append((to_pc(A, xf), to_pc(B, xf), to_pc(C, xf)))
    elif kind in ('prim', 'other'):
        lo, hi = data[0:3], data[3:6]
        y0, y1 = lo[1], hi[1]
        if kind == 'prim' and y0 <= -PRIM_TOP_PS2 + 1:
            # inferred: the PC tops of the 88 paired primitive boxes are authored (594..2000); a PS2 top of 4000
            # (83 of 88) became 1500 in 21 cases and is never kept, a top of 2000 (5) is kept every time
            y0 = -PRIM_TOP_PC
            stats['prim_top_capped'] += 1
        ring = [(lo[0], lo[2]), (hi[0], lo[2]), (hi[0], hi[2]), (lo[0], hi[2])]
        for i in range(4):
            (xa, za), (xb, zb) = ring[i], ring[(i + 1) % 4]
            a0, b0 = to_pc((xa, y0, za), xf), to_pc((xb, y0, zb), xf)
            a1, b1 = to_pc((xa, y1, za), xf), to_pc((xb, y1, zb), xf)
            ctris += [(a0, b0, b1), (a0, b1, a1)]
        cen = [sum(c) / 2 for c in zip(lo, hi)]
        cen = to_pc(cen, xf)
        # outward: flip triangles whose normal points at the box centre
        fixed = []
        for t in ctris:
            n = face_normal(*t)
            d = sub(t[0], cen)
            fixed.append(t if n[0] * d[0] + n[1] * d[1] + n[2] * d[2] >= 0 else (t[0], t[2], t[1]))
        ctris = fixed
    if ctris:
        # COLK stores truncated positions: build the C mesh from triangles that stay non-degenerate after truncation
        keep = []
        for t in ctris:
            tt = [tuple(float(math.trunc(c)) for c in P) for P in t]
            fn = face_normal(*tt)
            if fn[0] * fn[0] + fn[1] * fn[1] + fn[2] * fn[2] > 1e-6:
                keep.append(t)
            else:
                stats['coll_degenerate'] += 1
        if keep:
            cs = []
            for t in keep:
                n = tuple(f32(x) for x in norm(face_normal(*t)))
                cs += [(P, n, (255, 255, 255, 255)) for P in t]
            vl, tl = weld(cs)
            strip = G.build_strip(tl)
            c = build_stage([{'verts': vl, 'idx': strip, 'alpha': False, 'parts': [(0, len(vl), 0, len(strip), 0, 0)]}],
                            [], [C_LIGHT], collision=True)
            part['C'] = c
            part['colk'] = colk_entry(c)
            pos_all += [v[0] for v in vl]
            stats['coll_triangles'] += len(keep)
    if part['H'] is None and part['C'] is None:
        return None, pos_all
    return part, pos_all


def convert_map(k, missing, scale=2, log=None, sheets=False, extra=()):
    """missing: {group key: [group indices]} (stage_layout.plan) -> (props, textures, stats).
    textures: [(G1T flag, record blob)] in local index order; the H/L G1M material slots hold local indices.
    stats['skipped']: [(group key, reason)] for the groups left out (flat water-like sheets unless sheets=True).
    extra: [(key, [group indices])] converted after the missing groups, so their props and textures come last
    (stage_setpieces.py: the PS2 template groups plan() skips, e.g. Ru Xu Kou's rockslide rocks)."""
    pm = PR.PS2Map(k)
    pm.p3 = ps2_geom.model_table(k)
    bank = Bank(k)
    table = type_table()
    tex_ids = {}
    stats = collections.Counter()
    props = []
    skipped = []
    for key, gis in sorted(missing.items(), key=lambda kv: (-len(kv[1]), kv[0])) + list(extra):
        g = pm.groups[gis[0]]
        m0 = g['mem'][0]
        pr = Prop(key, gis)
        pos = []
        undo = (dict(tex_ids), collections.Counter(stats))
        for m in g['mem']:
            part, pp = convert_member(pm, bank, k, m0, m, tex_ids, scale, stats)
            if part is None:
                pr.notes.append('member %d: no mesh, no collision' % m['model'])
                continue
            t, how, share = pick_type(table, g['kind'], m['flags'], part['H'] is not None, part['C'] is not None)
            if part['H'] is None and t in NOSLIDE_C_ONLY and not m['flags'] & SLIDE_FLAG:
                t, how = NOSLIDE_C_ONLY[t], how + '>noslide'
            part.update({'type': t, 'type_how': how, 'type_share': round(share, 2)})
            pr.parts.append(part)
            pos += pp
        if not pr.parts:
            stats['groups_empty'] += 1
            continue
        pr.bbox = fbox(pos)
        ext = [pr.bbox[3 + q] - pr.bbox[q] for q in range(3)]
        if max(ext) < 10:
            pr.notes.append('questionable: tiny (%.0f units), marker or effect anchor?' % max(ext))
        if ext[1] < 1 and max(ext) > 5000 and all(p['C'] is None for p in pr.parts):
            why = ('flat %.0f x %.0f sheet without collision, probably a water surface (PC water is Opl2w + ModelR, '
                   'built by stage_water.py)' % (ext[0], ext[2]))
            if not sheets:
                tex_ids.clear()
                tex_ids.update(undo[0])
                stats.clear()
                stats.update(undo[1])
                skipped.append((key, why + '; not converted (stage_layout.py --sheets places it as an ordinary prop)'))
                stats['groups_skipped'] += 1
                continue
            pr.notes.append('questionable: ' + why + '; placed as an ordinary prop (--sheets)')
        props.append(pr)
        stats['groups'] += 1
        stats['instances'] += len(gis)
    # textures, in local index order
    textures = [None] * len(tex_ids)
    for t, n in tex_ids.items():
        if log:
            log('  texture %d/%d (bank %d)' % (n + 1, len(tex_ids), t))
        textures[n] = (G1T_FLAG, texture_blob(bank, t, scale))
    stats['textures'] = len(textures)
    stats['bank_textures'] = sorted(tex_ids)
    stats['skipped'] = skipped
    return props, textures, stats


class PropStage:
    """The converted props of one map behind the small part of the pc_stage.Stage interface stage_layout uses."""

    KS = 'ps2'

    def __init__(self, k, props, textures):
        self.k = k
        self.props = props
        self.packs = {'H': [], 'M': [], 'L': [], 'C': []}
        self.colk = []
        body = plain_template()
        sec3, sec4, models = [], [], []
        for a, pr in enumerate(props):
            rec = struct.pack('<4f', 0.0, 0.0, 0.0, 1.0) + bytes(16) + struct.pack('<4I', 0, len(pr.parts), 0, 0)
            for part in pr.parts:
                ids = []
                for t in 'HMLC':
                    blob = part.get(t)
                    if blob is None:
                        ids.append(0xFFFFFFFF)
                    else:
                        ids.append(len(self.packs[t]))
                        self.packs[t].append(blob)
                        if t == 'C':
                            self.colk.append(part['colk'])
                part['ids'] = ids
                pid = len(sec4)
                sec4.append(struct.pack('<8I', ids[0], ids[1], ids[2], ids[3], part['type'], 0, 0, 0) + body)
                lx, ly, lz = part.get('local') or (0.0, 0.0, 0.0)   # part-local position (stage_gimmick pivots)
                rec += struct.pack('<4I', pid, 0, 0, 0) + struct.pack('<4f', 1.0, 1.0, 1.0, 0.0) + bytes(16) + \
                    struct.pack('<4f', lx, ly, lz, 1.0)
            sec3.append(rec)
            b = pr.bbox
            models.append([b[0], b[1], b[2], 0.0, b[3], b[4], b[5], 0.0, a, 0, 0, 0])
        self.opl = {'sec3': sec3, 'sec4': sec4, 'models': models}
        self.by_id = {m[8]: m for m in models}
        self.textures = textures

    def pack(self, t):
        return self.packs[t]


# ============================================================================== self-test on stock data
def cmd_selftest(ks):
    c = collections.Counter()
    bad = []
    for k in ks:
        st = pc_stage.Stage(k)
        for t in 'HMLC':
            for i, g in enumerate(st.pack(t)):
                m = G.parse(g)
                c['fm1g_ok'] += G.fm1g_counts(m) == G.chunk(m, 'FM1G')
                c['fm1g_n'] += 1
                ex = extract_stage(m)
                if ex is None:
                    c['%s_other_layout' % t] += 1
                    continue
                buffers, mats, lights, coll, joint, mm = ex
                ok = build_stage(buffers, mats, lights, collision=coll, joint=joint, mm=mm) == g
                c['%s_rebuild_exact' % t] += ok
                c['%s_rebuild_total' % t] += 1
                if not ok and len(bad) < 5:
                    bad.append((k, t, i))
        E = pc_stage.colk_split(pc_stage.read(k, 'Coll.bin'))
        for i, g in enumerate(st.pack('C')):
            e = E[i]
            b = colk_entry(g)
            op = struct.unpack_from('<I', e, 28)[0]
            c['colk_total'] += 1
            c['colk_exact'] += b == e
            c['colk_head_bbox_verts_idx_exact'] += len(b) == len(e) and b[:op] == e[:op]
            if len(b) == len(e):
                worst = 0.0
                for j in range(op, len(e), 16):
                    x, y = struct.unpack_from('<4f', b, j), struct.unpack_from('<4f', e, j)
                    worst = max(worst, max(abs(x[q] - y[q]) for q in range(3)))
                c['colk_planes_within_1e-5'] += worst < 1e-5
        print('S%02d done' % k, flush=True)
    print(dict(c))
    if bad:
        print('first rebuild mismatches (stage, pack, index):', bad)


def cmd_texlink():
    """Chunk texture index -> bank: geometry-identical chunks on different maps must reference same-size TIM2s."""
    import reuse
    by = collections.defaultdict(list)
    for k in range(28):
        bank = Bank(k)
        T = reuse.tim2_blobs(bank.d)
        assert len(T) == bank.n
        p, recs, offs = ps2_geom.model_table(k)
        for i in range(len(recs)):
            if offs[i][0]:
                a, e = offs[i]
                q = a
                while q + 16 <= e:
                    size, tex = struct.unpack_from('<2I', p, q)
                    end = e if size == 0xFFFFFFFF else q + size
                    by[hashlib.md5(p[q + 16:end]).hexdigest()].append((k, tex, T))
                    if size == 0xFFFFFFFF:
                        break
                    q = end
    for shift in (0, 1, -1):
        pairs = same_px = same_sz = 0
        for key, L in by.items():
            first = {}
            for k, tex, T in L:
                first.setdefault(k, (tex, T))
            vals = list(first.values())
            for tex, T in vals[1:]:
                t0, T0 = vals[0]
                a, b = t0 + shift, tex + shift
                if not (0 <= a < len(T0) and 0 <= b < len(T)):
                    pairs += 1
                    continue
                pairs += 1
                same_px += T0[a][0] == T[b][0]
                same_sz += T0[a][2:4] == T[b][2:4]
        print('index shift %+d: %d cross-map pairs of identical chunks; same TIM2 size %d (%.1f%%), same pixels %d (%.1f%%)' % (
            shift, pairs, same_sz, 100.0 * same_sz / pairs, same_px, 100.0 * same_px / pairs))
    texlink_pc()


def texlink_pc():
    """PS2 chunk texture vs the texture of the PC submesh holding >= 95% of that chunk's vertex positions (PC twins of
    single-member groups on the shared maps): luma correlation on a 16x16 point sample, against a random PC texture."""
    import random
    import g1t_dump
    rnd = random.Random(1)
    key = lambda P: tuple(int(round(x)) for x in P)  # noqa: E731

    def small(w, h, get):
        return [get(int((y + 0.5) * h / 16) * w + int((x + 0.5) * w / 16)) for y in range(16) for x in range(16)]

    def corr(a, b):
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        va, vb = sum((x - ma) ** 2 for x in a), sum((x - mb) ** 2 for x in b)
        return 0.0 if va < 1e-9 or vb < 1e-9 else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)
    linked, ctrl = [], []
    for k in PR.BASE:
        pm = PR.PS2Map(k)
        st = PR.stage(k)
        bank = Bank(k)
        p, recs, offs = ps2_geom.model_table(k)
        with open(os.path.join(PR.CACHE, 'pairs%02d.json' % k)) as f:
            rec = json.load(f)
        pcg, seen = None, set()
        for pr in rec['pairs']:
            g = pm.groups[pr['g']]
            if pr['rotbad'] or len(g['mem']) != 1 or g['mem'][0]['model'] in seen or not offs[g['mem'][0]['model']][0]:
                continue
            mi = g['mem'][0]['model']
            seen.add(mi)
            _, _, parts = pc_stage.sec3_record(st.opl['sec3'][pr['model']])
            h = pc_stage.sec4_lods(st.opl['sec4'][parts[0][0]])[0] if len(parts) == 1 else -1
            if h < 0:
                continue
            m = G.parse(st.pack('H')[h])
            s = G.sections(m)
            subpos = []
            for sb in s[0x10008]:
                dv = G.decode_vertices(s[0x10004][sb[1]], s[0x10005][sb[2]])
                subpos.append(({key(dv[j][(0, 0)]) for j in range(sb[10], sb[10] + sb[11])}, s[0x10002][sb[6]]['tex'][0][0]))
            for tex, _n, bs in decode_chunks(p, *offs[mi]):
                ks = [key((x, -y, -z)) for b in bs for (x, y, z) in b['pos'][:b['nv']]]
                if not ks:
                    continue
                best = max(subpos, key=lambda sp: sum(1 for q in ks if q in sp[0]))
                if sum(1 for q in ks if q in best[0]) < 0.95 * len(ks):
                    continue
                if pcg is None:
                    pcg = list(g1t_dump.textures(pc_stage.read(k, 'Model.g1t')))

                def pc_luma(i):
                    _, fid, name, w, hh, data = pcg[i]
                    px = g1t_dump.decode(name, w, hh, data)
                    return small(w, hh, lambda o: 0.3 * px[4 * o] + 0.59 * px[4 * o + 1] + 0.11 * px[4 * o + 2])
                w, hh, px = bank.texture(tex)
                a = small(w, hh, lambda o: 0.3 * px[o][0] + 0.59 * px[o][1] + 0.11 * px[o][2])
                linked.append(corr(a, pc_luma(best[1])))
                ctrl.append(corr(a, pc_luma(rnd.randrange(len(pcg)))))
    linked.sort()
    ctrl.sort()
    print('PS2 chunk texture vs linked PC texture: %d chunks, median r %.3f, r > 0.5: %d; random PC texture: median r %.3f, r > 0.5: %d' % (
        len(linked), linked[len(linked) // 2], sum(1 for r in linked if r > 0.5), ctrl[len(ctrl) // 2], sum(1 for r in ctrl if r > 0.5)))


def cmd_crosscheck(ks):
    """Convert shared-map PS2 props that have a PC counterpart and compare with the real PC G1Ms (single-member
    groups paired one-to-one with a single-part PC model). H: share of converted triangles found in the PC mesh
    with the same winding, and the angle between converted and PC normals at matched corners. C: identical
    triangle sets, and COLK planes of the converted mesh found in the PC COLK entry."""
    c = collections.Counter()
    angles = []
    key = lambda P: tuple(int(round(x)) for x in P)  # noqa: E731

    def canon(t):
        i = t.index(min(t))
        return t[i:] + t[:i]
    for k in ks:
        pm = PR.PS2Map(k)
        pm.p3 = ps2_geom.model_table(k)
        bank = Bank(k)
        st = PR.stage(k)
        with open(os.path.join(PR.CACHE, 'pairs%02d.json' % k)) as f:
            rec = json.load(f)
        seen = set()
        for pr in rec['pairs']:
            g = pm.groups[pr['g']]
            if pr['rotbad'] or len(g['mem']) != 1 or g['mem'][0]['model'] in seen:
                continue
            m0 = g['mem'][0]
            seen.add(m0['model'])
            _, _, parts = pc_stage.sec3_record(st.opl['sec3'][pr['model']])
            if len(parts) != 1:
                continue
            h, _m, _l, ci, _t = pc_stage.sec4_lods(st.opl['sec4'][parts[0][0]])
            part, _ = convert_member(pm, bank, k, m0, m0, {}, 1, collections.Counter())
            if part is None:
                continue
            if part['H'] is not None and h >= 0:
                mine = mesh_triangles(part['H'])
                theirs = mesh_triangles(st.pack('H')[h])
                T = {}
                for t in theirs:
                    T.setdefault(canon(tuple(key(P) for P in t[0:3])), t)
                hit = 0
                for t in mine:
                    kk = canon(tuple(key(P) for P in t[0:3]))
                    if kk in T:
                        hit += 1
                        o = T[kk]
                        for q in range(3):
                            j = [key(P) for P in o[0:3]].index(key(t[q]))
                            d = sum(x * y for x, y in zip(norm(t[3 + q]), norm(o[3 + j])))
                            angles.append(math.degrees(math.acos(max(-1.0, min(1.0, d)))))
                    elif canon(tuple(key(P) for P in (t[0], t[2], t[1]))) in T:
                        c['H_tri_reversed'] += 1
                c['H_models'] += 1
                c['H_tris'] += len(mine)
                c['H_tri_found_same_winding'] += hit
                c['H_models_all_found'] += hit == len(mine)
            if part['C'] is not None and ci >= 0:
                mine = {canon(tuple(key(P) for P in t[0:3])) for t in mesh_triangles(part['C'])}
                theirs = {canon(tuple(key(P) for P in t[0:3])) for t in mesh_triangles(st.pack('C')[ci])}
                c['C_models'] += 1
                c['C_same_triangle_set'] += mine == theirs
                if mine == theirs:
                    e = pc_stage.colk_split(pc_stage.read(k, 'Coll.bin'))[ci]
                    mn = colk_entry(part['C'])

                    def planes(b):
                        nv, ni, nt, _, _, _, _, op = struct.unpack_from('<8I', b, 0)
                        return sorted(tuple(round(x, 3) for x in struct.unpack_from('<4f', b, op + 16 * j)) for j in range(nt))
                    c['C_colk_same_planes_3dp'] += planes(mn) == planes(e)
            elif part['C'] is None and ci >= 0:
                c['C_missing_vs_pc'] += 1
            elif part['C'] is not None and ci < 0:
                c['C_extra_vs_pc'] += 1
        print('S%02d done' % k, flush=True)
    angles.sort()
    print(dict(c))
    if angles:
        print('normal angle converted vs PC at matched corners: median %.1f deg, p90 %.1f deg, n %d' % (
            angles[len(angles) // 2], angles[9 * len(angles) // 10], len(angles)))


# ============================================================================== validation of written files
def out_dir(k):
    return os.path.join(PR.OUT, 'ps2_%02d' % k)


def read_converted(k):
    """Rows of converted.tsv (written by stage_layout.py)."""
    rows = []
    with open(os.path.join(out_dir(k), 'converted.tsv')) as f:
        hdr = None
        for line in f:
            if line.startswith('#'):
                continue
            cols = line.rstrip('\n').split('\t')
            if hdr is None:
                hdr = cols
                continue
            rows.append(dict(zip(hdr, cols)))
    return rows


def cmd_validate(k):
    import g1t_dump
    import stage_layout
    d = out_dir(k)
    sn = 'S%02d' % (k + 1)
    rd = lambda s: open(os.path.join(d, '%s-%s' % (sn, s)), 'rb').read()  # noqa: E731
    c = collections.Counter()
    problems = []

    def check(cond, what):
        c['checks'] += 1
        if not cond:
            c['FAILED'] += 1
            if len(problems) < 30:
                problems.append(what)

    opl_raw = rd('Opl2.bin')
    opl = pc_stage.parse_opl2(opl_raw)
    check(pc_stage.build_opl2(opl) == opl_raw, 'Opl2 round trip')
    packs = {}
    for t in 'HMLCR':
        raw = rd('Model%s.bin' % t)
        tag, blobs = pc_stage.kldm(raw)
        check(16 + sum(len(b) for b in blobs) == len(raw), 'KLDM %s sizes' % t)
        check(tag == {'H': 'IH', 'M': 'IM', 'L': 'OL', 'C': 'OC', 'R': 'IR'}[t], 'KLDM %s tag' % t)
        packs[t] = blobs
    coll = pc_stage.colk_split(rd('Coll.bin'))
    check(len(coll) == len(packs['C']), 'Coll count == ModelC count')
    g1t = rd('Model.g1t')
    items, _ = stage_layout.g1t_split(g1t)
    ntex = len(items)
    nm = len(opl['models'])
    check(sorted(m[8] for m in opl['models']) == list(range(nm)), 'model ids are a permutation')
    check(sum(m[9] for m in opl['models']) == len(opl['places']), 'nplace sum == placements')
    check(all(0 <= q[9] < nm for q in opl['places']), 'placement model ids in range')
    for r in opl['sec4']:
        h, m, l_, cc, _ = pc_stage.sec4_lods(r)
        check(h < len(packs['H']) and m < len(packs['M']) and l_ < len(packs['L']) and cc < len(packs['C']), 'sec4 index range')
    for r in opl['sec3']:
        for part, *_x in pc_stage.sec3_record(r)[2]:
            check(part < len(opl['sec4']), 'sec3 part index range')
    # every G1M: parse, write back byte-exact, texture indices in range
    for t in 'HMLC':
        for i, g in enumerate(packs[t]):
            m = G.parse(g)
            check(G.write(m) == g, 'G1M %s%d round trip' % (t, i))
            for x in G.sections(m)[0x10002]:
                for tx in x['tex']:
                    check(tx[0] < ntex, 'G1M %s%d texture %d < %d' % (t, i, tx[0], ntex))
    # converted props
    rows = read_converted(k)
    pm = PR.PS2Map(k)
    p3, recs, offs = ps2_geom.model_table(k)
    by_id = {m[8]: m for m in opl['models']}
    wind = collections.Counter()
    gaps = []
    for row in rows:
        a = int(row['new_model'])
        mm = by_id[a]
        nplace = sum(1 for q in opl['places'] if q[9] == a)
        check(nplace == int(row['instances']), 'model %d placements %d == instances %s' % (a, nplace, row['instances']))
        _, _, parts = pc_stage.sec3_record(opl['sec3'][a])
        allp = []
        gimmick = 'gimmick' in row.get('notes', '')   # stage_gimmick.py: pivot parts carry a part-local position
        for part, sc, rot, pos in parts:
            check(sc == (1.0, 1.0, 1.0, 0.0) and rot == (0.0, 0.0, 0.0, 0.0) and
                  (pos == (0.0, 0.0, 0.0, 1.0) or gimmick and pos[3] == 1.0), 'identity part transform')
            h, m_, l_, cc, ty = pc_stage.sec4_lods(opl['sec4'][part])
            check(m_ == -1, 'converted part has no M')
            for t, i in (('H', h), ('L', l_), ('C', cc)):
                if i < 0:
                    continue
                g = packs[t][i]
                gm = G.parse(g)
                s = G.sections(gm)
                check(G.fm1g_counts(gm) == G.chunk(gm, 'FM1G'), '%s%d FM1G counts' % (t, i))
                stride = 28 if t == 'C' else 36
                pos_ = []
                for vb, lay in zip(s[0x10004], s[0x10005]):
                    check(vb['stride'] == stride and len(vb['data']) == stride * vb['count'], '%s%d vertex buffer size' % (t, i))
                    pos_ += [v[(0, 0)] for v in G.decode_vertices(vb, lay)]
                for sb in s[0x10008]:
                    vb = s[0x10004][sb[1]]
                    ib = s[0x10007][sb[7]]['idx']
                    check(sb[12] + sb[13] <= len(ib) and sb[10] + sb[11] <= vb['count'], '%s%d submesh ranges' % (t, i))
                    seg = ib[sb[12]:sb[12] + sb[13]]
                    check(all(sb[10] <= x < sb[10] + sb[11] for x in seg), '%s%d indices inside the submesh vertex range' % (t, i))
                    check(sb[6] < len(s[0x10002]), '%s%d material index' % (t, i))
                bb = G.chunk(gm, 'GM1G')['bbox']
                check(bb == fbox(pos_), '%s%d bbox == vertex bounds' % (t, i))
                allp += pos_
                # winding / normals: stored vertex normals agree with cross(b - a, c - a)
                for tri in mesh_triangles(g):
                    n = face_normal(*tri[0:3])
                    if n[0] * n[0] + n[1] * n[1] + n[2] * n[2] < 1e-8:
                        wind[t + '_degenerate'] += 1
                        continue
                    vn = norm([tri[3][q] + tri[4][q] + tri[5][q] for q in range(3)])
                    dp = sum(x * y for x, y in zip(norm(n), vn))
                    # perpendicular: PS2-supplied normals that light a side face like a top face (kept as given)
                    wind[t + ('_agree' if dp > 0.2 else '_oppose' if dp < -0.2 else '_perpendicular')] += 1
                    check(dp >= -0.2, '%s%d triangle normal opposes its winding' % (t, i))
                if t == 'C':
                    check(colk_entry(g) == coll[i], 'Coll %d == COLK derived from ModelC %d' % (i, i))
        mb = list(mm[0:3]) + list(mm[4:7])
        lo_ok = all(mb[q] <= min(p[q] for p in allp) + 1e-3 for q in range(3)) and all(mb[3 + q] >= max(p[q] for p in allp) - 1e-3 for q in range(3))
        check(lo_ok, 'model %d table bbox covers its meshes' % a)
        # against the PS2 source: the H mesh must lie inside the PS2 part-3 bbox of its members (group frame)
        ps2b = [float(x) for x in row['ps2_bbox'].split(',')]
        hb = [float(x) for x in row['h_bbox'].split(',')] if row['h_bbox'] else None
        # stage_setpieces' boulder meshes are copies of the member strewn down a slope: not inside its bbox
        if hb and not row['type_how'].startswith('setpiece'):
            inside = all(hb[q] >= ps2b[q] - 1.0 for q in range(3)) and all(hb[3 + q] <= ps2b[3 + q] + 1.0 for q in range(3))
            check(inside, 'model %d H bbox inside the PS2 bbox' % a)
            gaps.append(max(abs(hb[q] - ps2b[q]) for q in range(6)))
    # textures decode
    for i, fid, name, w, h, data in g1t_dump.textures(g1t):
        check(name == 'dxt5' and w & (w - 1) == 0 and h & (h - 1) == 0, 'texture %d format/dims' % i)
    conv_tex = [int(x) for row in rows for x in row['textures'].split(',') if x]
    for i in set(conv_tex):
        check(i < ntex, 'converted texture index %d < %d' % (i, ntex))
    gaps.sort()
    print('S%02d (PS2 %d %s): %d checks, %d failed; converted models %d; triangle winding vs stored normals %s; '
          'H bbox vs PS2 group bbox, largest bound gap: median %.1f, max %.1f units' % (
              k + 1, k, PR.NAMES[k], c['checks'], c['FAILED'], len(rows), dict(wind),
              gaps[len(gaps) // 2] if gaps else 0, gaps[-1] if gaps else 0))
    for p in problems:
        print('   FAIL', p)
    return c['FAILED'] == 0


def cmd_obj(k, sel):
    """Decode converted props back from the written files to OBJ (+ MTL, PNG textures)."""
    import g1t_dump
    d = out_dir(k)
    sn = 'S%02d' % (k + 1)
    rd = lambda s: open(os.path.join(d, '%s-%s' % (sn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    packs = {t: pc_stage.kldm(rd('Model%s.bin' % t))[1] for t in 'HC'}
    texs = list(g1t_dump.textures(rd('Model.g1t')))
    rows = read_converted(k)
    if sel and sel[0] == '--top':
        rows = sorted(rows, key=lambda r: -int(r['instances']))[:int(sel[1])]
    elif sel:
        rows = [r for r in rows if r['ps2_members'] in sel]
    od = os.path.join(d, 'obj')
    os.makedirs(od, exist_ok=True)
    written = []
    for row in rows:
        a = int(row['new_model'])
        name = 'ps2_%02d_group_%s' % (k, row['ps2_members'].replace(',', '_'))
        used = set()
        lines = ['# PS2 map %d group %s -> %s model %d, decoded from the written ModelH/ModelC/Model.g1t' % (k, row['ps2_members'], sn, a),
                 'mtllib %s.mtl' % name]
        nv = 1
        for part, *_x in pc_stage.sec3_record(opl['sec3'][a])[2]:
            h, m_, l_, cc, ty = pc_stage.sec4_lods(opl['sec4'][part])
            for t, i in (('H', h), ('C', cc)):
                if i < 0:
                    continue
                g = packs[t][i]
                gm = G.parse(g)
                mats = G.sections(gm)[0x10002]
                lines.append('o part%d_%s%d' % (part, t, i))
                cur = None
                for tri in mesh_triangles(g):
                    mat = 'collision' if t == 'C' else 'tex%d' % mats[tri[9]]['tex'][0][0]
                    if mat != cur:
                        lines.append('usemtl ' + mat)
                        cur = mat
                        used.add(mat)
                    for q in range(3):
                        P, N, U = tri[q], tri[3 + q], tri[6 + q]
                        lines.append('v %.3f %.3f %.3f' % P)
                        lines.append('vn %.4f %.4f %.4f' % N)
                        lines.append('vt %.5f %.5f' % (U[0], 1 - U[1]))
                    lines.append('f %d/%d/%d %d/%d/%d %d/%d/%d' % (nv, nv, nv, nv + 1, nv + 1, nv + 1, nv + 2, nv + 2, nv + 2))
                    nv += 3
        with open(os.path.join(od, name + '.obj'), 'w', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
        mtl = []
        for mat in sorted(used):
            mtl.append('newmtl ' + mat)
            if mat == 'collision':
                mtl.append('Kd 1 0 0\nd 0.4')
                continue
            ti = int(mat[3:])
            png = '%s_t%d.png' % (sn, ti)
            if not os.path.exists(os.path.join(od, png)):
                _, fid, fmt, w, h, data = texs[ti]
                g1t_dump.write_png(os.path.join(od, png), w, h, g1t_dump.decode(fmt, w, h, data))
            mtl.append('Kd 1 1 1\nmap_Kd ' + png)
        with open(os.path.join(od, name + '.mtl'), 'w', newline='\n') as f:
            f.write('\n'.join(mtl) + '\n')
        written.append(os.path.join(od, name + '.obj'))
    for w in written:
        print(w)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == 'selftest':
        cmd_selftest([int(x) for x in a[1:]] or list(range(23)))
    elif cmd == 'texlink':
        cmd_texlink()
    elif cmd == 'crosscheck':
        cmd_crosscheck([int(x) for x in a[1:]] or list(PR.BASE))
    elif cmd == 'convert':
        import stage_layout
        k = int(a[1])
        scale = int(a[a.index('--tex-scale') + 1]) if '--tex-scale' in a else 2
        pm, placed, missing = stage_layout.plan(k, False)
        props, textures, stats = convert_map(k, missing, scale, log=print)
        print(dict(stats))
        for pr in props:
            print(pr.key[:60], len(pr.gis), [(p['member'], p['coll'], p['type'], p['type_how']) for p in pr.parts], pr.notes)
    elif cmd == 'validate':
        ok = True
        for k in [int(x) for x in a[1:]] or list(PR.NEW):
            ok = cmd_validate(k) and ok
        sys.exit(0 if ok else 1)
    elif cmd == 'obj':
        cmd_obj(int(a[1]), a[2:])
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
