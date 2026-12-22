"""PC briefing sets (preparation screen OVERVIEW / BATTLEGROUND INFO 3D map) for the PS2-only maps 23-27
(PC maps 24-28). Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I briefing.py stock             writer round trip on all 18 stock sets (every G1M rebuilt byte-exact
                                            through brief_g1m, KLDM packs, HIMP rule against the stock ground)
    python -I briefing.py build [K ...] [--out DIR] [--art DIR]
                                            write the five files into extracted/port/stage_maps/ps2_KK/ (23-27), or
                                            DIR/ps2_KK/; --art DIR reads DIR/up/gKK.png instead of brief/up/
    python -I briefing.py validate [K ...] [--out DIR]  structural and height checks of the written files
    python -I briefing.py export-ground [DIR]  PS2 ground pictures (256^2, RGBA) -> extracted/upscale/ps2art/brief/in/
                                            gKK.png (or DIR/gKK.png) for a Real-ESRGAN x4 by hand (no script yet);
                                            build then takes brief/up/gKK.png (1024^2) when present AND its 4x box
                                            reduction matches the PS2 picture (PSNR >= UP_MIN_PSNR), else the Lanczos
                                            x4 of the PS2 picture

Engine (DW6_WIN.exe; docs/re/ps2_maps.md section 10): FUN_0048b890 (from FUN_005f98d0) loads, for map m <= 17,
  0x34A+m S##-BriefingGround.g1t and 0x338+m S##-BriefingBase.g1t (FUN_0048d150 -> [obj+0x274+slot*4]),
  0x312 BriefingMarker.g1t, 0x326+m S##-BriefingGround.bin and 0x314+m S##-BriefingBase.bin (FUN_0048cea0:
  KLDM -> G1M array [obj+0x29A4+slot*4], count [obj+0x4330+slot*4]), 0x311 BriefingMarker.bin, 0x313
  briefing_light.bin (18 x 0x60 rows, row m used) and 0x35C+m S##-HeightMap.bin ([obj+0x420]).
  Ground: G1M 0 of the ground pack is drawn; maps 0/2/3/7/10/12/13/14 also draw their extra ground G1Ms.
  Bases: for b < count/3, G1M 3*b + owner (owner from the live base table, b < 20).
  HeightMap sampler FUN_0048cb50: col = int(x * 0.1), row = int(z * 0.1), clamped, returns the SIGNED byte.

Formats (all 18 stock sets):
  S##-BriefingGround.bin  KLDM "KLDM0060", u32 n, "RG\\0\\0", n G1Ms back to back. G1M 0 = the ground: one opaque
                          vertex buffer (stride 36: pos, normal, u8 colour, uv), STD mesh group only, submeshes:
                          main ground (1024^2 texture, u = x/W, v = z/H), skirt (256x128 texture, sides down to
                          y = 0), walls/roads (small textures), water (alpha buffer). 1 unit = 100 world units.
  S##-BriefingBase.bin    KLDM "AB": 3 G1Ms per base (material texture 0/1/2 = the three side colours), each a
                          flat-shaded slab outline ~2.4 units thick; material word [t, 0, 1, 2, 4, 4].
  S##-BriefingBase.g1t    three 8x8 DXT5 colours; byte-identical on all 18 maps.
  S##-BriefingGround.g1t  GT1G0500, DXT5, 1 mip level, texture flag 1.
  S##-HeightMap.bin       "HIMP", u16 w = cells_x/4 + 1, u16 h = cells_z/4 + 1, f32 10.0, u32 0, u8 height[h][w]:
                          the ground height (briefing units) at x = 10c, z = 10r; must stay <= 127 (signed read).
PS2 sources (SLUS-21774):
  948+k  offset pack: part 0 = one 256^2 8-bit TIM2 (the ground texture, same layout as the PC: u = x/W, v = z/H after
         the axis flip), part 3 = ground mesh (VIF triangle lists, V3 positions then normals, V2 uv), part 4 = sides,
         part 5 = walls (no uv), part 7 = a (cells/16+1)^2 f32 height grid.
  920+k  one record per base {u32 off, 0x80000004, 0, 0}; each a chunk of VIF triangle lists (GIFtag NREG 2,
         REGS 0x41: NLOOP positions then NLOOP colours) = the base slab outline, in record = base order.
  PS2 -> PC: x, -y, H - z (H = cells_z * 2.5); a rotation, so the winding is kept. The PS2 briefing ground sits at
  world/100 + b (b = -0.6 .. -1.2 on the new maps); the files here use the ported SDF heights, the same b, and one
  per-map shift that brings the ground down to y ~ 2 (the HIMP byte is signed).
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _d in (HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'weapon'), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'),
           os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'g1t')):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import ps2fmt  # noqa: E402
import tim2png  # noqa: E402
import terrain  # noqa: E402
import g1m_write as G  # noqa: E402
import g1t_write as T  # noqa: E402

STOCK = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'briefing')
SDF_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf')
MAPS_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
NEW = (23, 24, 25, 26, 27)
DONOR = {23: 9, 24: 1, 25: 4, 26: 10, 27: 11}   # PC donor map per PS2 map (src/game/ps2maps.cpp kNew)
WALL_TEX = (4, 0)        # stock S04 texture 0: the 64x32 wall texture shared by maps 4, 9, 10 ('a5d5af9d')
ATTRS = [(0, 0, 2, 0, 0), (0, 12, 2, 3, 0), (0, 24, 0xD, 0xA, 0), (0, 28, 1, 5, 0)]   # pos, normal, colour, uv
STEP = 2                 # ground grid: one vertex every 2 SDF cells (5 units)
TEX_SIZE = 512           # main ground texture (PS2 source is 256^2)
TEX_ALPHA = 150          # stock ground texels: alpha 140-160
HIMP_MAX = 127
UP_MIN_PSNR = 24.0       # upscale accepted when its 4x box reduction is this close to the PS2 picture (dB):
                         # real Real-ESRGAN x4 of other PS2 art (ps2art/in -> up: btl25-29, c20/c22) 32.7-39.2, a Lanczos
                         # x4 ~39, the same shifted by 2 source pixels ~21, the broken 2026-12-19 set 11-15


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def stock(name):
    return open(os.path.join(STOCK, name), 'rb').read()


def out_dir(k):
    return os.path.join(MAPS_DIR, 'ps2_%02d' % k)


# ================================================================================================ containers
def kldm_split(d):
    """-> (tag bytes[4], [g1m bytes])"""
    if d[:8] != b'KLDM0060':
        raise ValueError('not KLDM0060')
    n, = struct.unpack_from('<I', d, 8)
    out, q = [], 16
    for _ in range(n):
        size, = struct.unpack_from('<I', d, q + 8)
        out.append(d[q:q + size])
        q += size
    if q != len(d):
        raise ValueError('KLDM: %d trailing bytes' % (len(d) - q))
    return d[12:16], out


def kldm_build(tag, g1ms):
    return b'KLDM0060' + struct.pack('<I', len(g1ms)) + tag + b''.join(g1ms)


def g1t_split(d):
    """-> [(flag, texture bytes incl. 8-byte header)]"""
    if d[:8] != b'GT1G0500':
        raise ValueError('not GT1G0500')
    size, table, n, plat, z = struct.unpack_from('<5I', d, 8)
    flags = struct.unpack_from('<%dI' % n, d, 0x1C)
    offs = list(struct.unpack_from('<%dI' % n, d, table)) + [len(d) - table]
    return [(flags[i], d[table + offs[i]:table + offs[i + 1]]) for i in range(n)]


def g1t_build(texs):
    n = len(texs)
    table = 0x1C + 4 * n
    offs, body, o = [], b'', 4 * n
    for _, t in texs:
        offs.append(o)
        body += t
        o += len(t)
    hdr = b'GT1G0500' + struct.pack('<5I', table + 4 * n + len(body), table, n, 0, 0)
    return hdr + struct.pack('<%dI' % n, *(f for f, _ in texs)) + struct.pack('<%dI' % n, *offs) + body


def himp_build(w, h, vals):
    return b'HIMP' + struct.pack('<HHfI', w, h, 10.0, 0) + bytes(vals)


def himp_parse(d):
    if d[:4] != b'HIMP':
        raise ValueError('not HIMP')
    w, h, sc, z = struct.unpack_from('<HHfI', d, 4)
    return w, h, sc, z, list(d[16:16 + w * h])


# ================================================================================================ G1M
def brief_g1m(buffers, mats, lights, template):
    """Briefing G1M. buffers: [{'verts': [(pos3, nrm3, rgba4, uv2)], 'idx': strip (buffer indices), 'alpha': bool,
    'parts': [(vstart, vcount, istart, icount, material, light)]}], opaque first; mats: [(texture, mode)] -> material
    {hdr 0 1 1 0, tex [t, 0, 1, mode, 4, 4]}; lights: 64-byte blocks; template: a stock briefing G1M (parsed) whose
    SM1G / MM1G are copied. One mesh group per LOD list (STD only), one entry per buffer, as in every stock file."""
    if [b['alpha'] for b in buffers] != sorted(b['alpha'] for b in buffers):
        raise ValueError('opaque buffers first')
    lay = {'attrs': ATTRS}
    vbufs, layouts, pals, ibufs, subs, groups, allpos = [], [], [], [], [], [], []
    for i, b in enumerate(buffers):
        if len(b['verts']) > 0xFFFF:
            raise ValueError('16-bit indices: %d vertices' % len(b['verts']))
        vs = [{(0, 0): tuple(v[0]), (3, 0): tuple(v[1]), (0xA, 0): tuple(v[2]), (5, 0): tuple(v[3])} for v in b['verts']]
        allpos += [v[0] for v in b['verts']]
        vbufs.append({'unk': 0, 'stride': 36, 'count': len(vs), 'data': G.encode_vertices(vs, lay, 36)})
        layouts.append({'refs': [i], 'attrs': list(ATTRS)})
        pals.append([(0, 0, 0)])
        ibufs.append({'bits': 16, 'idx': list(b['idx'])})
        ids = []
        for vstart, vcount, istart, icount, mat, light in b['parts']:
            ids.append(len(subs))
            subs.append([0x3F if b['alpha'] else 0x37, i, i, light, 0, 0, mat, i, 1, 4, vstart, vcount, istart, icount])
        groups.append(ids)
    lods = [{'h': [0, 0, 0], 'n_opaque': sum(not b['alpha'] for b in buffers),
             'n_alpha': sum(bool(b['alpha']) for b in buffers),
             'entries': [{'name': b'STD', 'type': 0, 'ext': -1, 'ids': ids} for ids in groups]}]
    p32 = [tuple(f32(c) for c in p) for p in allpos]
    bbox = [min(p[i] for p in p32) for i in range(3)] + [max(p[i] for p in p32) for i in range(3)]
    gm = {'platform': b'DX9\0', 'unk': 0, 'bbox': bbox, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': [dict(x) for x in lights]}),
        (0x10002, [{'hdr': [0, 1, 1, 0], 'tex': [[t, 0, 1, mode, 4, 4]]} for t, mode in mats]),
        (0x10003, {'n': 1, 'raw': b'\0\0\0\0'}),
        (0x10004, vbufs), (0x10005, layouts), (0x10006, pals), (0x10007, ibufs), (0x10008, subs), (0x10009, lods)]}
    m = {'version': b'2300', 'hdr_unk': 0, 'chunks': [
        ['FM1G', b'0200', None], ['SM1G', b'1300', G.chunk(template, 'SM1G')],
        ['MM1G', b'0200', G.chunk(template, 'MM1G')], ['GM1G', b'0400', gm]]}
    m['chunks'][0][2] = G.fm1g_counts(m)
    return G.write(m)


def extract(g):
    """Inputs of brief_g1m() from a stock briefing G1M, or None when it does not fit that layout."""
    m = G.parse(g)
    s = G.sections(m)
    if any(x['attrs'] != ATTRS for x in s[0x10005]) or any(x['refs'] != [i] for i, x in enumerate(s[0x10005])):
        return None
    buffers = []
    for i, vb in enumerate(s[0x10004]):
        dv = G.decode_vertices(vb, s[0x10005][i])
        subs = [x for x in s[0x10008] if x[1] == i]
        if not subs or any(x[2] != i or x[7] != i or x[8:10] != [1, 4] for x in subs):
            return None
        buffers.append({'verts': [(v[(0, 0)], v[(3, 0)], v[(0xA, 0)], v[(5, 0)]) for v in dv],
                        'idx': s[0x10007][i]['idx'], 'alpha': bool(subs[0][0] & 8),
                        'parts': [tuple(x[10:14]) + (x[6], x[3]) for x in subs]})
    mats = []
    for x in s[0x10002]:
        if x['hdr'] != [0, 1, 1, 0] or len(x['tex']) != 1 or x['tex'][0][1:3] != [0, 1] or x['tex'][0][4:] != [4, 4]:
            return None
        mats.append((x['tex'][0][0], x['tex'][0][3]))
    return buffers, mats, s[0x10001]['blocks'], m


# ================================================================================================ geometry helpers
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(u, v):
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def dot(u, v):
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def norm(v):
    n = math.sqrt(dot(v, v))
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-12 else (0.0, 1.0, 0.0)


def oriented(tri, P, want):
    """tri (index triple) wound so that cross(b - a, c - a) points along `want` (the stock front face)."""
    a, b, c = tri
    return tri if dot(cross(sub(P[b], P[a]), sub(P[c], P[a])), want) >= 0 else (a, c, b)


# ================================================================================================ PS2 readers
def vif_batches(p, a, e):
    """VIF stream after a 16-byte chunk header -> [{'pos', 'extra', 'uv', 'nloop', 'prim'}]: each V3-32 unpack holds
    NLOOP positions followed by NLOOP per-vertex vectors (normals or colours, per the GIFtag of the preceding V4)."""
    q, out, gif = a + 16, [], None
    while q + 4 <= e:
        code, = struct.unpack_from('<I', p, q)
        cmd, num = code >> 24, (code >> 16) & 0xFF
        if cmd & 0x60 == 0x60:
            vn, vl = (cmd >> 2) & 3, cmd & 3
            size = (([4, 2, 1, 2][vl] * (vn + 1) * num) + 3) & ~3
            data, t = q + 4, cmd & 0x6F
            if t == 0x6C and num in (1, 2):
                gif = struct.unpack_from('<4I', p, data + 16 * (num - 1))
            elif t == 0x68:
                n = (gif[0] & 0x7FFF) if gif else num
                out.append({'pos': [struct.unpack_from('<3f', p, data + 12 * i) for i in range(min(n, num))],
                            'extra': [struct.unpack_from('<3f', p, data + 12 * i) for i in range(n, num)],
                            'uv': [], 'nloop': n, 'prim': ((gif[1] >> 15) & 0x7FF) if gif else None})
            elif t == 0x64 and out:
                out[-1]['uv'] = [struct.unpack_from('<2f', p, data + 8 * i) for i in range(num)]
            q = data + size
        else:
            q += 4
    return out


def records(p):
    """{u32 off, u32 0x8000000N, 0, 0} table up to the first offset -> [(off, end)]; offset 0 = no data -> (0, 0)."""
    first, = struct.unpack_from('<I', p, 0)
    offs = [struct.unpack_from('<I', p, 16 * i)[0] for i in range(first // 16)]
    starts = sorted(set(o for o in offs if o)) + [len(p)]
    return [(o, starts[starts.index(o) + 1]) if o else (0, 0) for o in offs]


def parts948(d):
    n = struct.unpack_from('<I', d, 0)[0] // 4
    offs = struct.unpack_from('<%dI' % n, d, 0)
    real = sorted(o for o in offs if o and o < len(d))
    return [None if (not o or o >= len(d)) else (o, min([x for x in real if x > o] + [len(d)])) for o in offs]


def tri_list(batches, H, dy):
    """Triangle-list batches -> [(P0, P1, P2)] in PC briefing space (x, -y - dy, H - z)."""
    out = []
    for b in batches:
        if b['prim'] is not None and (b['prim'] & 7) != 3:
            raise ValueError('not a triangle list: prim %#x' % b['prim'])
        P = [(f32(v[0]), f32(-v[1] - dy), f32(H - v[2])) for v in b['pos']]
        out += [tuple(P[i:i + 3]) for i in range(0, len(P) - 2, 3)]
    return out


def ps2_ground_points(k):
    d = ps2fmt.load(948 + k)
    a, e = parts948(d)[3]
    p = d[a:e]
    pts = []
    for o, end in records(p):
        for b in vif_batches(p, o, end):
            pts += b['pos']
    return pts


def ps2_tim2(k):
    d = ps2fmt.load(948 + k)
    a, e = parts948(d)[0]
    blob = d[a:e]
    w, h, rgba, info = next(tim2png.pictures(blob[blob.find(b'TIM2'):]))
    return w, h, [tuple(rgba[i:i + 3]) + (255,) for i in range(0, len(rgba), 4)]


def ps2_walls(k, H, dy):
    d = ps2fmt.load(948 + k)
    P = parts948(d)
    if not P[5]:
        return []
    a, e = P[5]
    p = d[a:e]
    tris = []
    for o, end in records(p):
        tris += tri_list(vif_batches(p, o, end), H, dy)
    return tris


def ps2_bases(k, H, dy):
    """Per base record, its slab triangles. Trailing empty records (offset 0) are dropped, as the PC does on map 16
    (16 PS2 records, the last empty -> 15 bases x 3 G1Ms); an empty record before a real one is an error."""
    p = ps2fmt.load(920 + k)
    recs = records(p)
    while recs and recs[-1] == (0, 0):
        recs.pop()
    if any(r == (0, 0) for r in recs):
        raise ValueError('920+%d: empty base record before the last one' % k)
    return [tri_list(vif_batches(p, o, end), H, dy) for o, end in recs]


# ================================================================================================ terrain
def load_sdf(pc_map):
    saved = terrain.sdf_path
    terrain.sdf_path = lambda nn, far=False: os.path.join(SDF_DIR, 'stage%02d.sdf' % nn)
    try:
        s = terrain.load_sdf(pc_map)
    finally:
        terrain.sdf_path = saved
    return s


def bilinear(nx, nz, step, ys, x, z):
    fx = min(max(x / step, 0.0), nx - 1.0001)
    fz = min(max(z / step, 0.0), nz - 1.0001)
    c, r = int(fx), int(fz)
    tx, tz = fx - c, fz - r
    y = lambda rr, cc: ys[rr * nx + cc]  # noqa: E731
    return (y(r, c) * (1 - tx) + y(r, c + 1) * tx) * (1 - tz) + (y(r + 1, c) * (1 - tx) + y(r + 1, c + 1) * tx) * tz


def height_offset(k, s):
    """b of PS2 ground = SDF / 100 + b (least squares over the 948+k part-3 vertices), with rms and p90."""
    nx, nz = s['cx'] + 1, s['cz'] + 1
    ys = [v * s['hscale'] for v in s['h']]
    H = s['cz'] * s['cell'] / 100.0
    res = []
    for x, y, z in ps2_ground_points(k):
        res.append(-y - bilinear(nx, nz, s['cell'], ys, x * 100.0, (H - z) * 100.0) / 100.0)
    b = sum(res) / len(res)
    dev = sorted(abs(r - b) for r in res)
    return b, math.sqrt(sum((r - b) ** 2 for r in res) / len(res)), dev[int(0.9 * len(dev))]


# ================================================================================================ build
LIGHT_WALL = 0
LIGHT_GROUND = 1


def build_ground(s, shift_b, walls, tpl):
    """-> (G1M bytes, ground y grid at STEP, stats). shift_b = b - shift (briefing y = world / 100 + shift_b)."""
    cx, cz, cell = s['cx'], s['cz'], s['cell']
    nx = cx + 1
    W, H = cx * cell / 100.0, cz * cell / 100.0
    gx, gz = cx // STEP + 1, cz // STEP + 1
    sp = STEP * cell / 100.0
    Y = [[s['h'][(r * STEP) * nx + c * STEP] * s['hscale'] / 100.0 + shift_b for c in range(gx)] for r in range(gz)]
    verts, P = [], []
    for r in range(gz):
        for c in range(gx):
            x, z, y = c * sp, r * sp, Y[r][c]
            dx = (Y[r][min(c + 1, gx - 1)] - Y[r][max(c - 1, 0)]) / (sp * (min(c + 1, gx - 1) - max(c - 1, 0)))
            dz = (Y[min(r + 1, gz - 1)][c] - Y[max(r - 1, 0)][c]) / (sp * (min(r + 1, gz - 1) - max(r - 1, 0)))
            col = s['col'][(r * STEP) * nx + c * STEP]
            g = (col[0] + col[1] + col[2]) / 3.0
            gc = max(0, min(255, int(round(255 - (255 - g) * 0.5))))
            pos = (f32(x), f32(y), f32(z))
            verts.append((pos, tuple(f32(t) for t in norm((-dx, 1.0, -dz))), (gc, gc, gc, 255),
                          (f32(x / W), f32(z / H))))
            P.append(pos)
    vid = lambda r, c: r * gx + c  # noqa: E731
    tris = []
    for r in range(gz - 1):
        for c in range(gx - 1):
            a, b, cc, d = vid(r, c), vid(r, c + 1), vid(r + 1, c), vid(r + 1, c + 1)
            tris.append(oriented((a, cc, b), P, (0, 1, 0)))
            tris.append(oriented((b, cc, d), P, (0, 1, 0)))
    ground_idx = G.build_strip(tris)
    parts, idx = [(0, len(verts), 0, len(ground_idx), 0, LIGHT_GROUND)], list(ground_idx)

    # skirt: the four sides from the ground edge down to y = 0, u = perimeter / 200, v = -y / 64
    v0 = len(verts)
    stris, perim = [], 0.0
    sides = [([(0, c) for c in range(gx)], (0, 0, -1)), ([(r, gx - 1) for r in range(gz)], (1, 0, 0)),
             ([(gz - 1, c) for c in range(gx - 1, -1, -1)], (0, 0, 1)), ([(r, 0) for r in range(gz - 1, -1, -1)], (-1, 0, 0))]
    for cells, n in sides:
        base = len(verts)
        for j, (r, c) in enumerate(cells):
            x, z, y = c * sp, r * sp, Y[r][c]
            u = f32((perim + j * sp) / 200.0)
            verts.append(((f32(x), f32(y), f32(z)), n, (192, 192, 192, 255), (u, f32(-y / 64.0))))
            verts.append(((f32(x), 0.0, f32(z)), n, (192, 192, 192, 255), (u, 0.0)))
            P.append(verts[-2][0])
            P.append(verts[-1][0])
        for j in range(len(cells) - 1):
            t0, b0, t1, b1 = base + 2 * j, base + 2 * j + 1, base + 2 * j + 2, base + 2 * j + 3
            stris.append(oriented((t0, b0, t1), P, n))
            stris.append(oriented((t1, b0, b1), P, n))
        perim += (len(cells) - 1) * sp
    sidx = G.build_strip([t for t in stris if len(set(P[i] for i in t)) == 3])
    parts.append((v0, len(verts) - v0, len(idx), len(sidx), 1, LIGHT_GROUND))
    idx += sidx

    # walls (PS2 948+k part 5): flat, both faces, box-projected uv on the 64x32 wall texture
    nwall = 0
    if walls:
        v1 = len(verts)
        wtris = []
        for A, B_, C in walls:
            fn = cross(sub(B_, A), sub(C, A))
            if dot(fn, fn) < 1e-12:
                continue
            n = norm(fn)
            for face, nn in (((A, B_, C), n), ((A, C, B_), (-n[0], -n[1], -n[2]))):
                base = len(verts)
                for p in face:
                    if abs(nn[1]) > 0.7:
                        uv = (p[0] / 16.0, p[2] / 16.0)
                    elif abs(nn[0]) > abs(nn[2]):
                        uv = (p[2] / 16.0, -p[1] / 8.0)
                    else:
                        uv = (p[0] / 16.0, -p[1] / 8.0)
                    verts.append((p, tuple(f32(t) for t in nn), (255, 255, 255, 255), (f32(uv[0]), f32(uv[1]))))
                    P.append(p)
                wtris.append(oriented((base, base + 1, base + 2), P, nn))
                nwall += 1
        if wtris:
            widx = G.build_strip(wtris)
            parts.append((v1, len(verts) - v1, len(idx), len(widx), 2, LIGHT_WALL))
            idx += widx
    lights = tpl['lights']
    g = brief_g1m([{'verts': verts, 'idx': idx, 'alpha': False, 'parts': parts}],
                  [(0, 4), (1, 4), (2, 4)], lights, tpl['ground'])
    return g, Y, {'verts': len(verts), 'ground_tris': len(tris), 'skirt_tris': len(stris), 'wall_tris': nwall,
                  'W': W, 'H': H}


def build_bases(bases, tpl):
    """3 G1Ms per base record (texture 0, 1, 2), flat-shaded, faces wound away from the record centroid."""
    out, stats = [], []
    for tris in bases:
        if not tris:
            raise ValueError('empty base record')
        pts = [p for t in tris for p in t]
        ctr = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
        key, verts, P, idx3 = {}, [], [], []
        for t in tris:
            fn = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            if dot(fn, fn) < 1e-12:
                continue
            n = norm(fn)
            tc = tuple(sum(p[i] for p in t) / 3 for i in range(3))
            if dot(n, sub(tc, ctr)) < 0 and abs(n[1]) < 0.5:
                n = (-n[0], -n[1], -n[2])
            n = tuple(f32(round(c, 6)) for c in n)
            ids = []
            for p in t:
                kk = (p, n)
                if kk not in key:
                    key[kk] = len(verts)
                    verts.append((p, n, (255, 255, 255, 255), (0.5, 0.5)))
                    P.append(p)
                ids.append(key[kk])
            idx3.append(oriented(tuple(ids), P, n))
        strip = G.build_strip(idx3)
        for colour in range(3):
            out.append(brief_g1m([{'verts': verts, 'idx': strip, 'alpha': False,
                                   'parts': [(0, len(verts), 0, len(strip), 0, 0)]}],
                                 [(colour, 2)], tpl['base_lights'], tpl['base']))
        bb = [min(p[i] for p in P) for i in range(3)] + [max(p[i] for p in P) for i in range(3)]
        stats.append((len(verts), len(idx3), bb))
    return out, stats


BRIEF_ART = os.path.join(ROOT, 'extracted', 'upscale', 'ps2art', 'brief')


def export_ground(dest=None):
    """RGBA 4-tuples: T.write_png always declares colour type 6. Until 2026-12-20 this passed RGB 3-tuples, so every
    in/gKK.png held RGB rows under an RGBA header; Real-ESRGAN read them as RGBA (stripes, the last 64 rows empty) and
    the up/ PNGs made from them are unusable (ps2_maps.md section 10.6)."""
    dest = dest or os.path.join(BRIEF_ART, 'in')
    os.makedirs(dest, exist_ok=True)
    for k in NEW:
        w, h, px = ps2_tim2(k)
        path = os.path.join(dest, 'g%02d.png' % k)
        T.write_png(path, w, h, px)
        if T.read_png(path) != (w, h, px):
            raise ValueError('k=%d: PNG read-back differs' % k)
        print('k=%d: %dx%d -> %s' % (k, w, h, path))


def box_down(w, h, px, f):
    out = []
    for y in range(0, h - f + 1, f):
        for x in range(0, w - f + 1, f):
            acc = [0, 0, 0]
            for yy in range(y, y + f):
                for p in px[yy * w + x:yy * w + x + f]:
                    acc[0] += p[0]
                    acc[1] += p[1]
                    acc[2] += p[2]
            out.append(tuple((a + f * f // 2) // (f * f) for a in acc) + (255,))
    return out


def main_texture(k, art=None):
    w, h, px = ps2_tim2(k)
    up = os.path.join(art or BRIEF_ART, 'up', 'g%02d.png' % k)
    if os.path.exists(up):
        uw, uh, upx = T.read_png(up)
        q = T.psnr(box_down(uw, uh, upx, 4), px) if (uw, uh) == (4 * w, 4 * h) else 0.0
        if q >= UP_MIN_PSNR:
            print('  k=%d: ground texture from %s (box/4 vs PS2 %.1f dB)' % (k, up, q))
            w, h, px = uw, uh, [tuple(p[:3]) + (255,) for p in upx]
        else:
            print('  k=%d: REJECTED %s (%dx%d, box/4 vs PS2 %.1f dB < %.0f): Lanczos from the PS2 picture' % (
                k, up, uw, uh, q, UP_MIN_PSNR))
    if (w, h) != (TEX_SIZE, TEX_SIZE):
        px = T.resample(w, h, px, TEX_SIZE, TEX_SIZE, 'lanczos3', opaque=255)
    px = [(p[0], p[1], p[2], TEX_ALPHA) for p in px]
    dims = (int(math.log2(TEX_SIZE)) << 4) | int(math.log2(TEX_SIZE))
    return bytes((0x10, 0x08, dims, 0)) + b'\x00\x10\x21\x00' + T.encode_dxt5(TEX_SIZE, TEX_SIZE, px), (w, h)


def texture_dims(t):
    return 1 << (t[2] & 15), 1 << (t[2] >> 4)


def templates():
    _, gs = kldm_split(stock('S04-BriefingGround.bin'))
    _, bs = kldm_split(stock('S01-BriefingBase.bin'))
    gm, bm = G.parse(gs[0]), G.parse(bs[0])
    gl = G.sections(gm)[0x10001]['blocks']        # S04: wall 0.6, ground 1.0, water 0.7
    return {'ground': gm, 'base': bm, 'lights': [gl[0], gl[1]], 'base_lights': G.sections(bm)[0x10001]['blocks']}


def build(k, od=None, art=None):
    pc_map = k + 1
    s = load_sdf(pc_map)
    b, rms, p90 = height_offset(k, s)
    wmin = min(s['h']) * s['hscale'] / 100.0 + b
    shift = math.floor(wmin) - 2
    shift_b = b - shift
    H = s['cz'] * s['cell'] / 100.0
    tpl = templates()
    walls = ps2_walls(k, H, shift)
    gbin, Y, gst = build_ground(s, shift_b, walls, tpl)
    bases, bst = build_bases(ps2_bases(k, H, shift), tpl)
    # HIMP at x = 10c, z = 10r (every 4 cells = every 2nd ground vertex)
    w, h = s['cx'] // 4 + 1, s['cz'] // 4 + 1
    vals = []
    for r in range(h):
        for c in range(w):
            v = int(math.floor(Y[r * 4 // STEP][c * 4 // STEP] + 0.5))
            if not 0 <= v <= HIMP_MAX:
                raise ValueError('map %d: HIMP value %d out of 0..%d' % (pc_map, v, HIMP_MAX))
            vals.append(v)
    himp = himp_build(w, h, vals)
    # textures: main (PS2 TIM2), skirt (donor's 256x128), wall (S04)
    main, src = main_texture(k, art)
    donor_tex = g1t_split(stock('S%02d-BriefingGround.g1t' % DONOR[k]))
    skirt = [t for f, t in donor_tex if texture_dims(t) == (256, 128)]
    wall = g1t_split(stock('S%02d-BriefingGround.g1t' % WALL_TEX[0]))[WALL_TEX[1]][1]
    if len(skirt) != 1 or texture_dims(wall) != (64, 32):
        raise ValueError('stock texture lookup failed')
    gtex = g1t_build([(1, main), (1, skirt[0]), (1, wall)])
    files = {
        'S%02d-BriefingGround.bin' % pc_map: kldm_build(b'RG\0\0', [gbin]),
        'S%02d-BriefingBase.bin' % pc_map: kldm_build(b'AB\0\0', bases),
        'S%02d-BriefingGround.g1t' % pc_map: gtex,
        'S%02d-BriefingBase.g1t' % pc_map: stock('S00-BriefingBase.g1t'),
        'S%02d-HeightMap.bin' % pc_map: himp,
    }
    od = od or out_dir(k)
    os.makedirs(od, exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(od, name), 'wb') as f:
            f.write(data)
    print('PS2 %d -> PC %d: b %.2f (rms %.2f, p90 %.2f), shift %d, ground y %.1f..%.1f, HIMP %dx%d max %d, '
          'verts %d, tris ground %d skirt %d wall %d, bases %d (G1Ms %d), texture %dx%d -> %d^2' % (
              k, pc_map, b, rms, p90, shift, min(min(r) for r in Y), max(max(r) for r in Y), w, h, max(vals),
              gst['verts'], gst['ground_tris'], gst['skirt_tris'], gst['wall_tris'], len(bst), len(bases),
              src[0], src[1], TEX_SIZE))
    for name in sorted(files):
        print('   %-26s %8d bytes' % (name, len(files[name])))


# ================================================================================================ checks
def cmd_stock():
    ok = bad = skipped = 0
    for m in range(18):
        for kind in ('Ground', 'Base'):
            d = stock('S%02d-Briefing%s.bin' % (m, kind))
            tag, gs = kldm_split(d)
            if kldm_build(tag, gs) != d:
                print('S%02d %s: KLDM rebuild differs' % (m, kind))
                bad += 1
            for i, g in enumerate(gs):
                x = extract(g)
                if x is None:
                    skipped += 1
                    continue
                buffers, mats, lights, tm = x
                if brief_g1m(buffers, mats, lights, tm) == g:
                    ok += 1
                else:
                    bad += 1
                    print('S%02d %s G1M %d: rebuild differs' % (m, kind, i))
        for kind in ('Ground', 'Base'):
            d = stock('S%02d-Briefing%s.g1t' % (m, kind))
            if g1t_build(g1t_split(d)) != d:
                print('S%02d %s.g1t: G1T rebuild differs' % (m, kind))
                bad += 1
        w, h, sc, z, v = himp_parse(stock('S%02d-HeightMap.bin' % m))
        if max(v) > HIMP_MAX or sc != 10.0 or z != 0:
            print('S%02d HIMP: max %d, scale %g, word %d' % (m, max(v), sc, z))
    print('stock G1Ms rebuilt byte-exact: %d, differing: %d, other layout (not rebuilt): %d' % (ok, bad, skipped))


def cmd_validate(ks, root=None):
    for k in ks:
        pc_map = k + 1
        od = os.path.join(root, 'ps2_%02d' % k) if root else out_dir(k)
        rd = lambda n: open(os.path.join(od, n % pc_map), 'rb').read()  # noqa: E731
        s = load_sdf(pc_map)
        tag, gs = kldm_split(rd('S%02d-BriefingGround.bin'))
        btag, bs = kldm_split(rd('S%02d-BriefingBase.bin'))
        gt = g1t_split(rd('S%02d-BriefingGround.g1t'))
        bt = rd('S%02d-BriefingBase.g1t')
        w, h, sc, z, vals = himp_parse(rd('S%02d-HeightMap.bin'))
        errs = []
        if tag != b'RG\0\0' or len(gs) != 1:
            errs.append('ground pack tag/count')
        if btag != b'AB\0\0' or len(bs) % 3 or not bs:
            errs.append('base pack tag/count')
        if bt != stock('S00-BriefingBase.g1t'):
            errs.append('base g1t differs from stock')
        if (w, h, sc, z) != (s['cx'] // 4 + 1, s['cz'] // 4 + 1, 10.0, 0) or max(vals) > HIMP_MAX:
            errs.append('HIMP header/range')
        m = G.parse(gs[0])
        sec = G.sections(m)
        ntex = len(gt)
        for mat in sec[0x10002]:
            if mat['tex'][0][0] >= ntex:
                errs.append('material texture %d >= %d' % (mat['tex'][0][0], ntex))
        for g in bs:
            bm = G.parse(g)
            if G.sections(bm)[0x10002][0]['tex'][0][0] > 2:
                errs.append('base texture index')
        # round trip through the generic parser
        for g in gs + bs:
            if G.write(G.parse(g)) != g:
                errs.append('G1M parse/write round trip')
                break
        # HIMP against the shipped ground vertices (exact by construction) and against the SDF
        dv = G.decode_vertices(sec[0x10004][0], sec[0x10005][0])
        sub0 = sec[0x10008][0]
        gx = s['cx'] // STEP + 1
        Yv = {}
        for v in dv[sub0[10]:sub0[10] + sub0[11]]:
            p = v[(0, 0)]
            Yv[(int(round(p[2] / (STEP * 2.5))), int(round(p[0] / (STEP * 2.5))))] = p[1]
        diff = [vals[r * w + c] - Yv[(r * 4 // STEP, c * 4 // STEP)] for r in range(h) for c in range(w)]
        nx = s['cx'] + 1
        sdfv = [s['h'][(4 * r) * nx + 4 * c] * s['hscale'] / 100.0 for r in range(h) for c in range(w)]
        n = len(vals)
        ma, mb = sum(vals) / n, sum(sdfv) / n
        corr = sum((a - ma) * (b_ - mb) for a, b_ in zip(vals, sdfv)) / math.sqrt(
            sum((a - ma) ** 2 for a in vals) * sum((b_ - mb) ** 2 for b_ in sdfv))
        # base slabs against the ground under them
        sink = []
        for i in range(0, len(bs), 3):
            bm = G.parse(bs[i])
            bb = G.chunk(bm, 'GM1G')['bbox']
            cxm, czm = (bb[0] + bb[3]) / 2, (bb[2] + bb[5]) / 2
            r, c = int(round(czm / (STEP * 2.5))), int(round(cxm / (STEP * 2.5)))
            gy = Yv.get((r, c))
            if gy is not None:
                sink.append(bb[1] - gy)
        print('PC %d: %s; G1Ms ground 1 + base %d (%d bases), textures %s, HIMP %dx%d max %d |HIMP-mesh| max %.2f, '
              'r(HIMP, SDF) %.4f; base slab bottom - ground: min %.1f median %.1f max %.1f' % (
                  pc_map, 'OK' if not errs else 'ERRORS ' + ', '.join(errs), len(bs), len(bs) // 3,
                  ['%dx%d' % texture_dims(t) for _, t in gt], w, h, max(vals), max(abs(x) for x in diff), corr,
                  min(sink), sorted(sink)[len(sink) // 2], max(sink)))


def main():
    a = sys.argv[1:]
    if a[:1] == ['export-ground']:
        export_ground(a[1] if len(a) > 1 else None)
        return 0
    opt = {}
    for key in ('--out', '--art'):
        if key in a:
            i = a.index(key)
            opt[key] = os.path.abspath(a[i + 1])
            del a[i:i + 2]
    if not a or a[0] not in ('stock', 'build', 'validate'):
        print(__doc__)
        return 1
    ks = [int(x) for x in a[1:]] or list(NEW)
    if any(k not in NEW for k in ks):
        print('K must be one of %s' % (NEW,))
        return 1
    if a[0] == 'stock':
        cmd_stock()
    elif a[0] == 'build':
        for k in ks:
            build(k, os.path.join(opt['--out'], 'ps2_%02d' % k) if '--out' in opt else None, opt.get('--art'))
    else:
        cmd_validate(ks, opt.get('--out'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
