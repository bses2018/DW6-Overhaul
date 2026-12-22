"""PC terrain `stage/ground/stageNN.sdf` (and `stageNNfar.sdf`): parser, writer and checker.

Static analysis, standard library only. Run with `python -I`.

    python -I sdf.py info  NN|path [--far]   chunk summary, SDFL fields, list statistics
    python -I sdf.py test                    parse -> write round trip (byte-exact) and the loader
                                             invariants on every stock stageNN.sdf / stageNNfar.sdf
    python -I sdf.py check path [...]        loader invariants on any .sdf (compiled ones too)

Loader: FUN_004a9e30 (Terrain::Landscape). Every chunk is `char tag[8], u32 size (whole chunk, tag
included), u32 0, ...` except the file header. The loader reads the chunks strictly in this order and
checks only the tags (sizes are not used to seek; each chunk's body is read by its own count):

  SDF_0050  u32 total file size, u32 0x14, u32 0                                         (20 bytes)
  SDFL0020  size 0x34, u32 0 (unused), u32 dyn (!= 0: Landscape+6, no SDFI chunks are read and the
            patches use the runtime tessellator instead; 0 on every stock file), u32 tex_w (+0x10),
            u32 tex_h (+0x14), u32 cells_x (+0x18), u32 cells_z (+0x1c), f32 cell (+0x08, 1/cell at
            +0x0c), u32 patch_verts pv (+0x74), u32 lods (+0x78), f32 height_scale (+0x7c).
            patches_x = round(cells_x / (pv - 1)) (+0x80), patches_z likewise (+0x84).
  SDFX0010  u32 n, then n x {u32 id, f32 u_tile, f32 v_tile, u32 0x100}   ground layer table (+0x98)
  SDFT0010  u32 npatch, then npatch x {u32 k, u32 layer[k]}: the SDFX entries a patch draws, row-major
            (patch i -> px = i % patches_x, pz = i / patches_x). Read into a buffer of n*4 bytes, so
            k <= n; each layer < n (FUN_004a9820 copies id, u_tile, v_tile of SDFX[layer]).
  SDFB0010  u32 w (+0xb0), u32 h (+0xb4), f32 (+0xb8), f32 (+0xbc), u32 nlayer (not stored). w, h =
            2 * tex_w, tex_h = the size of the blend maps in stageNN.g1t: after the nlayer layer textures
            come ceil(nlayer / 3) blend maps (G1T format 7), layer L = map L // 3, channel L % 3 (RGB),
            2 texels per cell from texel (0, 0), rows not flipped (so tex_w = 2^ceil(log2(max cells))).
  SDFM0010  13 x f32, read straight into Landscape+0x40..+0x73 (material constants)
  SDFC0050  u32 n = cells_x * cells_z, u16 0, then u16 cell[n] (Landscape+0x2c, row-major cells):
            bits 0-11 a layer mask (bit L ~ layer L has blend weight in or next to the cell; it selects
            the cells drawn in layer pass L), 0x4000 the cell is solid (clear = hole: no triangles),
            (cell & 0x3000) == 0x2000 the cell's diagonal is (c,r)-(c+1,r+1) instead of (c+1,r)-(c,r+1)
            (FUN_004a2e40); any of 0x3000 set, or 0x4000 clear, forces full subdivision of the cell in
            the runtime LOD mask (FUN_004aaf70 / FUN_004a1350).
  SDFV0010  u32 n = (cells_x+1)(cells_z+1), then n x {u32 height, f32 normal[3], u8 rgba[4]} row-major.
            Only the low u16 of the height is kept (+0xa4, used for collision / height queries); the
            patch vertex packs col (10 bits), row (10 bits) and height (12 bits), so heights must be
            0..4095 and the vertex grid at most 1024 wide. World y = height * height_scale.
  SDFI0010  u32 count, u32 flag, u32 index[count] (stored as u16). For each level 0..lods-1: for each
            patch (row-major) a triangle STRIP (FUN_004a9620 slot 0; drawn as D3DPT_TRIANGLESTRIP, count-2
            primitives, NumVertices pv*pv) and a triangle LIST (slot 1; D3DPT_TRIANGLELIST, count/3); then
            for each patch the SKIRT strip (FUN_004a9720; D3DPT_TRIANGLESTRIP over (pv+8)*pv vertices).
            The flag word is not read by the loader (stock: 0 on strips, 1 on lists).
            Patch-local index = row*pv + col for 0..pv*pv-1. Skirt slots pv*pv + 2*(e*pv + i) + {0 top,
            1 bottom}: e0 row 0 col i, e1 col pv-1 row i, e2 row pv-1 col pv-1-i, e3 col 0 row pv-1-i.
            The skirt vertices are built by the engine (FUN_004a3640): the top one is the edge vertex,
            the bottom one is the same column/row at height 0.
"""
import collections
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PC_GROUND = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'ground')

CHUNK_ORDER = ('SDFL0020', 'SDFX0010', 'SDFT0010', 'SDFB0010', 'SDFM0010', 'SDFC0050', 'SDFV0010')
SOLID, DIAG, BIT12 = 0x4000, 0x2000, 0x1000


class SDF:
    """Decoded SDF. Every field needed to rewrite the file byte-exactly is kept."""

    def __init__(self):
        self.hdr = (0x14, 0)            # u32 0x14, u32 0 after the total size
        self.L = {}                     # SDFL fields
        self.pads = {}                  # tag -> the u32 after the size field (0 on stock files)
        self.layers = []                # SDFX: [(id, u_tile, v_tile, flags)]
        self.patch_layers = []          # SDFT: [tuple(layer ids)]
        self.B = ()                     # SDFB: (w, h, f0, f1, nlayer)
        self.M = ()                     # SDFM: 13 floats (raw u32 bits)
        self.C_pad16 = 0
        self.cells = []                 # SDFC: u16 per cell
        self.heights = []               # SDFV: u32 per vertex
        self.normals = []               # SDFV: raw 12 bytes per vertex (exact float bits)
        self.rgba = []                  # SDFV: 4 bytes per vertex
        self.lists = []                 # SDFI: [(pad, flag, [index])] in file order

    # ---------------------------------------------------------------- geometry helpers
    @property
    def cx(self):
        return self.L['cells_x']

    @property
    def cz(self):
        return self.L['cells_z']

    @property
    def pv(self):
        return self.L['pv']

    @property
    def npx(self):
        return int(round(self.cx / float(self.pv - 1)))

    @property
    def npz(self):
        return int(round(self.cz / float(self.pv - 1)))

    def level_lists(self):
        """-> [level][patch] = (strip, list, skirt) index lists (SDFI order decoded)."""
        P = self.npx * self.npz
        out = []
        it = iter(self.lists)
        for _ in range(self.L['lods']):
            sl = []
            for _ in range(P):
                a = next(it)[2]
                b = next(it)[2]
                sl.append([a, b, None])
            for p in range(P):
                sl[p][2] = next(it)[2]
            out.append(sl)
        return out

    def set_level_lists(self, levels, flags=(0, 1, 0)):
        self.lists = []
        for sl in levels:
            for a, b, _ in sl:
                self.lists.append((0, flags[0], list(a)))
                self.lists.append((0, flags[1], list(b)))
            for _, _, c in sl:
                self.lists.append((0, flags[2], list(c)))


# -------------------------------------------------------------------- parse / write
def _tag(d, o):
    return d[o:o + 8].decode('ascii', 'replace')


def parse(d):
    s = SDF()
    if d[:8] != b'SDF_0050':
        raise ValueError('not an SDF')
    total, h0, h1 = struct.unpack_from('<3I', d, 8)
    if total != len(d):
        raise ValueError('SDF_ total %d != file size %d' % (total, len(d)))
    s.hdr = (h0, h1)
    o = 0x14
    for tag in CHUNK_ORDER:
        if _tag(d, o) != tag:
            raise ValueError('expected %s at %#x, got %r' % (tag, o, _tag(d, o)))
        size, pad = struct.unpack_from('<II', d, o + 8)
        s.pads[tag] = pad
        b = o + 16
        if tag == 'SDFL0020':
            v = struct.unpack_from('<5IfIIf', d, b)
            s.L = dict(dyn=v[0], tex_w=v[1], tex_h=v[2], cells_x=v[3], cells_z=v[4], cell=v[5], pv=v[6],
                       lods=v[7], hscale=v[8])
            s.L['_raw_cell'] = d[b + 20:b + 24]
            s.L['_raw_hscale'] = d[b + 32:b + 36]
            body = 36
        elif tag == 'SDFX0010':
            n, = struct.unpack_from('<I', d, b)
            s.layers = [struct.unpack_from('<IffI', d, b + 4 + 16 * i) for i in range(n)]
            s._x_raw = d[b + 4:b + 4 + 16 * n]
            body = 4 + 16 * n
        elif tag == 'SDFT0010':
            n, = struct.unpack_from('<I', d, b)
            q = b + 4
            s.patch_layers = []
            for _ in range(n):
                k, = struct.unpack_from('<I', d, q)
                s.patch_layers.append(struct.unpack_from('<%dI' % k, d, q + 4))
                q += 4 + 4 * k
            body = q - b
        elif tag == 'SDFB0010':
            s.B = struct.unpack_from('<IIffI', d, b)
            s._b_raw = d[b:b + 20]
            body = 20
        elif tag == 'SDFM0010':
            s.M = struct.unpack_from('<13I', d, b)
            body = 52
        elif tag == 'SDFC0050':
            n, s.C_pad16 = struct.unpack_from('<IH', d, b)
            s.cells = list(struct.unpack_from('<%dH' % n, d, b + 6))
            body = 6 + 2 * n
        elif tag == 'SDFV0010':
            n, = struct.unpack_from('<I', d, b)
            q = b + 4
            s.heights = [0] * n
            s.normals = [b''] * n
            s.rgba = [b''] * n
            for i in range(n):
                s.heights[i] = struct.unpack_from('<I', d, q)[0]
                s.normals[i] = d[q + 4:q + 16]
                s.rgba[i] = d[q + 16:q + 20]
                q += 20
            body = 4 + 20 * n
        if size != 16 + body:
            raise ValueError('%s at %#x: size %d, body says %d' % (tag, o, size, 16 + body))
        o += size
    s.lists = []
    while o < len(d):
        if _tag(d, o) != 'SDFI0010':
            raise ValueError('expected SDFI0010 at %#x, got %r' % (o, _tag(d, o)))
        size, pad, n, flag = struct.unpack_from('<4I', d, o + 8)
        if size != 24 + 4 * n:
            raise ValueError('SDFI at %#x: size %d, count %d' % (o, size, n))
        s.lists.append((pad, flag, list(struct.unpack_from('<%dI' % n, d, o + 24))))
        o += size
    if o != len(d):
        raise ValueError('trailing bytes')
    return s


def _chunk(tag, pad, body):
    return tag.encode('ascii') + struct.pack('<II', 16 + len(body), pad) + body


def write(s):
    out = []
    L = s.L
    cell = L.get('_raw_cell') or struct.pack('<f', L['cell'])
    hsc = L.get('_raw_hscale') or struct.pack('<f', L['hscale'])
    body = struct.pack('<5I', L['dyn'], L['tex_w'], L['tex_h'], L['cells_x'], L['cells_z']) + cell + \
        struct.pack('<II', L['pv'], L['lods']) + hsc
    out.append(_chunk('SDFL0020', s.pads.get('SDFL0020', 0), body))
    xr = getattr(s, '_x_raw', None)
    if xr is None or len(xr) != 16 * len(s.layers):
        xr = b''.join(struct.pack('<IffI', *r) for r in s.layers)
    out.append(_chunk('SDFX0010', s.pads.get('SDFX0010', 0), struct.pack('<I', len(s.layers)) + xr))
    body = bytearray(struct.pack('<I', len(s.patch_layers)))
    for t in s.patch_layers:
        body += struct.pack('<I%dI' % len(t), len(t), *t)
    out.append(_chunk('SDFT0010', s.pads.get('SDFT0010', 0), bytes(body)))
    br = getattr(s, '_b_raw', None)
    if br is None:
        br = struct.pack('<IIffI', *s.B)
    out.append(_chunk('SDFB0010', s.pads.get('SDFB0010', 0), br))
    out.append(_chunk('SDFM0010', s.pads.get('SDFM0010', 0), struct.pack('<13I', *s.M)))
    out.append(_chunk('SDFC0050', s.pads.get('SDFC0050', 0),
                      struct.pack('<IH', len(s.cells), s.C_pad16) + struct.pack('<%dH' % len(s.cells), *s.cells)))
    n = len(s.heights)
    body = bytearray(struct.pack('<I', n))
    for i in range(n):
        body += struct.pack('<I', s.heights[i]) + s.normals[i] + s.rgba[i]
    out.append(_chunk('SDFV0010', s.pads.get('SDFV0010', 0), bytes(body)))
    for pad, flag, idx in s.lists:
        out.append(b'SDFI0010' + struct.pack('<4I', 24 + 4 * len(idx), pad, len(idx), flag) +
                   struct.pack('<%dI' % len(idx), *idx))
    data = b''.join(out)
    return b'SDF_0050' + struct.pack('<3I', 0x14 + len(data), s.hdr[0], s.hdr[1]) + data


def load(path):
    with open(path, 'rb') as f:
        return parse(f.read())


def stock_path(nn, far=False):
    return os.path.join(PC_GROUND, 'stage%02d%s.sdf' % (nn, 'far' if far else ''))


# -------------------------------------------------------------------- triangles and checks
def strip_tris(ix):
    """Triangles of a D3D strip, in D3D winding order (odd triangles swapped), degenerates dropped."""
    for i in range(len(ix) - 2):
        a, b, c = ix[i], ix[i + 1], ix[i + 2]
        if a == b or b == c or a == c:
            continue
        yield (a, b, c) if i % 2 == 0 else (b, a, c)


def list_tris(ix):
    for i in range(0, len(ix) - 2, 3):
        yield (ix[i], ix[i + 1], ix[i + 2])


def tri_area2(t, pv):
    """Twice the signed area in (col, row) patch coordinates. Every stock triangle is negative."""
    (a, b, c) = t
    ax, az = a % pv, a // pv
    bx, bz = b % pv, b // pv
    cx, cz = c % pv, c // pv
    return (bx - ax) * (cz - az) - (bz - az) * (cx - ax)


def skirt_from_edges(pv, used):
    """Skirt strip for a patch whose triangulation uses the local vertex set `used`: a loop around the
    patch border (e0..e3) through (top, bottom) slot pairs. The 8 corner pairs (each corner is the last
    vertex of one edge and the first of the next) are always present and are doubled when the corner is
    used; other edge vertices appear once when used. Checked against every stock skirt (sdf.py test)."""
    base = pv * pv
    edges = (
        [i for i in range(pv)],                                  # e0: row 0, col i
        [i * pv + (pv - 1) for i in range(pv)],                  # e1: col pv-1, row i
        [(pv - 1) * pv + (pv - 1 - i) for i in range(pv)],       # e2: row pv-1, col pv-1-i
        [(pv - 1 - i) * pv for i in range(pv)],                  # e3: col 0, row pv-1-i
    )
    out = []
    for e, verts in enumerate(edges):
        for i, v in enumerate(verts):
            corner = i == 0 or i == pv - 1
            if not corner and v not in used:
                continue
            pair = (base + 2 * (e * pv + i), base + 2 * (e * pv + i) + 1)
            out.extend(pair)
            if corner and v in used:
                out.extend(pair)
    return out


def check(s, strict_cover=False):
    """Loader invariants (FUN_004a9e30 and callees). Returns a list of problems (empty = valid)."""
    errs = []
    L = s.L
    pv, cx, cz, lods = L['pv'], L['cells_x'], L['cells_z'], L['lods']
    if pv < 3 or (pv - 1) & (pv - 2):
        errs.append('patch verts %d is not 2^k + 1' % pv)
    if cx % (pv - 1) or cz % (pv - 1):
        errs.append('cells %dx%d not a multiple of %d' % (cx, cz, pv - 1))
    if cx + 1 > 1024 or cz + 1 > 1024:
        errs.append('grid wider than the 10-bit packed vertex column/row')
    if not 1 <= lods <= 4:
        # per-patch tables hold 8 levels (16 strip/list + 8 skirt buffers); the vertex has 4 morph
        # bytes (+0x18..+0x1b, one per level, FUN_004a2840), so 4 is the usable bound. Stock: 2.
        errs.append('lods %d outside 1..4' % lods)
    if not L['hscale'] > 0:
        errs.append('height scale %r' % L['hscale'])
    nl = len(s.layers)
    P = s.npx * s.npz
    if nl < 1:
        errs.append('no SDFX layers')
    if len(s.patch_layers) != P:
        errs.append('SDFT has %d patch records, %d patches' % (len(s.patch_layers), P))
    for i, t in enumerate(s.patch_layers):
        if len(t) > nl:
            errs.append('SDFT patch %d: %d layers > SDFX count %d (loader buffer overflow)' % (i, len(t), nl))
        if any(x >= nl for x in t):
            errs.append('SDFT patch %d: layer id out of range %r' % (i, t))
    if s.B and s.B[4] != nl:
        errs.append('SDFB layer count %d != SDFX %d' % (s.B[4], nl))
    if len(s.cells) != cx * cz:
        errs.append('SDFC %d cells, grid has %d' % (len(s.cells), cx * cz))
    # data invariants that hold on all 37 stock files (not loader requirements)
    if any((v & 0xfff) >> nl for v in s.cells):
        errs.append('SDFC layer bit >= SDFX count')
    if any(v & SOLID and not v & 0xfff for v in s.cells):
        errs.append('SDFC solid cell without a layer bit')
    nv = (cx + 1) * (cz + 1)
    if len(s.heights) != nv:
        errs.append('SDFV %d vertices, grid has %d' % (len(s.heights), nv))
    if s.heights and max(s.heights) > 4095:
        errs.append('height %d > 4095 (12-bit packed vertex)' % max(s.heights))
    if L['dyn']:
        if s.lists:
            errs.append('dyn flag set but SDFI chunks present (the loader would not read them)')
        return errs
    if len(s.lists) != lods * 3 * P:
        errs.append('SDFI count %d, expected lods*3*patches = %d' % (len(s.lists), lods * 3 * P))
        return errs
    lv = s.level_lists()
    n2 = pv * pv
    for li, sl in enumerate(lv):
        for p, (a, b, c) in enumerate(sl):
            tag = 'level %d patch %d' % (li, p)
            if any(x >= n2 for x in a) or any(x >= n2 for x in b):
                errs.append(tag + ': strip/list index >= pv*pv')
                continue
            if len(b) % 3:
                errs.append(tag + ': list count %d not a multiple of 3' % len(b))
            if 0 < len(a) < 3 or 0 < len(b) < 3 or 0 < len(c) < 3:
                errs.append(tag + ': list shorter than one triangle (not drawn)')
            if any(not n2 <= x < n2 + 8 * pv for x in c):
                errs.append(tag + ': skirt index outside [pv*pv, pv*pv+8*pv)')
            tris = list(strip_tris(a)) + list(list_tris(b))
            if any(tri_area2(t, pv) >= 0 for t in tris if len(set(t)) == 3):
                errs.append(tag + ': triangle with the wrong winding or zero area')
            used = set(a) | set(b)
            if c != skirt_from_edges(pv, used):
                errs.append(tag + ': skirt does not follow the used edge vertices')
            if strict_cover:
                bad = [k for k, n in cover(tris, pv).items() if n > 1]
                if bad:
                    errs.append(tag + ': %d overlapping half-cells' % len(bad))
    return errs


def cover(tris, pv):
    """Count how many triangles cover each half-cell sample point (4 per cell). -> {(r, c, k): n}"""
    cnt = collections.Counter()
    for t in tris:
        pts = [(i % pv, i // pv) for i in t]
        x0 = min(p[0] for p in pts)
        x1 = max(p[0] for p in pts)
        z0 = min(p[1] for p in pts)
        z1 = max(p[1] for p in pts)
        for r in range(z0, z1):
            for c in range(x0, x1):
                for k, (ox, oz) in enumerate(((0.5, 0.25), (0.75, 0.5), (0.5, 0.75), (0.25, 0.5))):
                    if _inside(c + ox, r + oz, pts):
                        cnt[(r, c, k)] += 1
    return cnt


def _inside(x, z, pts):
    (ax, az), (bx, bz), (cx, cz) = pts
    d1 = (x - bx) * (az - bz) - (ax - bx) * (z - bz)
    d2 = (x - cx) * (bz - cz) - (bx - cx) * (z - cz)
    d3 = (x - ax) * (cz - az) - (cx - ax) * (z - az)
    return (d1 < 0 and d2 < 0 and d3 < 0) or (d1 > 0 and d2 > 0 and d3 > 0)


# -------------------------------------------------------------------- CLI
def summary(s):
    L = s.L
    lv = s.level_lists() if not L['dyn'] else []
    lines = ['SDFL dyn=%d tex=%dx%d cells=%dx%d cell=%g pv=%d lods=%d hscale=%.6f patches=%dx%d' % (
        L['dyn'], L['tex_w'], L['tex_h'], L['cells_x'], L['cells_z'], L['cell'], L['pv'], L['lods'], L['hscale'],
        s.npx, s.npz)]
    lines.append('SDFX %d layers %s' % (len(s.layers), [(i, round(u, 3), round(v, 3), f) for i, u, v, f in s.layers]))
    lines.append('SDFT layers per patch: min %d max %d' % (min(map(len, s.patch_layers)), max(map(len, s.patch_layers))))
    lines.append('SDFB %r' % (s.B,))
    lines.append('SDFM %s' % ' '.join('%.4g' % struct.unpack('<f', struct.pack('<I', x))[0] for x in s.M))
    nib = collections.Counter(c >> 12 for c in s.cells)
    lines.append('SDFC high nibble %s' % dict(sorted(nib.items())))
    lines.append('SDFV %d verts, height %d..%d' % (len(s.heights), min(s.heights), max(s.heights)))
    for li, sl in enumerate(lv):
        a = [len(x[0]) for x in sl]
        b = [len(x[1]) for x in sl]
        c = [len(x[2]) for x in sl]
        lines.append('level %d: strip %d-%d (avg %.0f), list %d-%d, skirt %d-%d' % (
            li, min(a), max(a), sum(a) / len(a), min(b), max(b), min(c), max(c)))
    return '\n'.join(lines)


def stock_files():
    out = []
    for nn in range(23):
        for far in (False, True):
            p = stock_path(nn, far)
            if os.path.exists(p) and os.path.getsize(p):
                out.append(p)
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == 'info':
        p = a[1]
        if p.isdigit():
            p = stock_path(int(p), '--far' in a)
        print(summary(load(p)))
    elif cmd == 'test':
        files = stock_files()
        ok = 0
        clean = 0
        for p in files:
            d = open(p, 'rb').read()
            s = parse(d)
            same = write(s) == d
            ok += same
            errs = check(s)
            clean += not errs
            print('%-16s %s  %s' % (os.path.basename(p), 'byte-exact' if same else 'DIFFERS',
                                    'invariants ok' if not errs else '%d problems: %s' % (len(errs), errs[:3])))
        print('round trip: %d/%d byte-exact; loader invariants: %d/%d clean' % (ok, len(files), clean, len(files)))
    elif cmd == 'check':
        for p in a[1:]:
            errs = check(load(p))
            print(p, 'ok' if not errs else errs)


if __name__ == '__main__':
    main()
