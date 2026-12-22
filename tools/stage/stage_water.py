"""PC stage water: S##-Opl2w.bin (water placements) + S##-ModelR.bin (water meshes). Parser, writer, stock checks,
and the water of the PS2-only maps built from their PS2 water sheets (only Tong Gate, PS2 group kind 34 = sheet 180).

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I stage_water.py check            stock: parse -> rebuild byte-exact on the 17 water maps, and the
                                              invariants below (numbers for docs/re/ps2_maps.md, water section)
    python -I stage_water.py build [K ...]    write S##-ModelR.bin (+ S##-Opl2w.bin when the map has a PS2 water
                                              sheet) into extracted/port/stage_maps/ps2_KK/ (default: 23-27)
    python -I stage_water.py validate         the built files of maps 23-27 against the stock invariants, the PS2
                                              sheet and the terrain / cells
stage_layout.py calls files() for maps 23-27, so a layout rebuild keeps the water (it used to write an empty R).

S##-Opl2w.bin (loader FUN_0048b040, archive 0x1E0 + map, read only when the per-map water flag 0x74EB44 is set; the
flag is 1 on exactly the 17 maps that ship the file):
  0x00 u32 off2 (= 0x20 + 80 n), 12 zero; 0x10 u32 n, 12 zero
  0x20 n x 80 B {f32 pos[4] (x, 0, z, 1; x and z multiples of 4000), 16 zero (rotation), f32 bbmin[4], f32 bbmax[4]
       (w 1; = the G1M's GM1G bbox, local), u32 id (ModelR index; ids 0..n-1 in order), u32 0xFFFFFFFF, 0, 0}
  off2 u32 n2 (1-7), 12 zero, then n2 flow records {u32 index, u32 m, u32 size = 96 m - 16, f32 speed (0 on some),
       m x 3 points xyz1 (per cross-section: centre, right, left of the flow), 3 m - 2 planes {n xyz, d}: section 0,
       then per segment its left and right edge (normals inward) and the next section (normal = flow direction)}.
       The pointer is stored at [0x75C44C]+4 and never read (8 references, none reads +4): kept well-formed only.
  FUN_00494070 makes one 0x188-byte water object per entry (pos/rot -> +0xF0, bbox -> +0x40, world bbox +0x60/+0x70),
  binds ModelR[id] and inserts it into the draw grid. FUN_00485210 (the water height, used only where BurnedCell
  bit 3 is set) returns object 0's world bbox max y (+0x74), or searches the grid on maps 6, 8, 11 and 16.
S##-ModelR.bin: KLDM "IR", one G1M per entry. Every stock water G1M (1,478): one joint, one vertex buffer {pos,
  normal (0, 1, 0), colour (alpha 0 fades a shore edge), uv0 = uv1, sem 6 = flow direction xyz1}, one 16-bit strip,
  one submesh (flags 63), one material {tex 0 type 128, tex 1 type 129, tile 4 x 4} (the same on all 17 maps although
  their Model.g1t banks differ there, so it does not index the stage bank), shader params wtRfIdx / wtDep / wtRfCol /
  swSpd, one mesh group "SWATER" (alpha). Only the entry positions are on the 4000-unit grid: the meshes are not cut
  to it (S05's entry reaches local z -514, the largest bbox is 18,473 x 12,123); clipping to tiles here is a choice.
New maps: the PS2 sheet (part-7 group kind 34, no collision) is clipped to 4000-unit tiles. Each tile's G1M is the
  template TEMPLATE (S04 Guan Du's still pond, a dammed water like Tong Gate's) with its lighting, shader params,
  material and flow direction kept byte-exact and only the geometry replaced; uv = world (x, -z) / UV_UNIT (the
  template's texel density). The shallow water (bed tiles) and BurnedCell bit 3 come from stage_wet.py (§13).
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _d in (HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'weapon')):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import pc_stage  # noqa: E402
import g1m_write as G  # noqa: E402

MAPS_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
NEW = (23, 24, 25, 26, 27)
TILE = 4000.0
TEMPLATE = (4, 47)       # (stock map, ModelR index): S04's still pond at y 5765 (swSpd -2, wtDep 140)
UV_UNIT = 2700.0         # world units per uv unit in the template (2,613 across, 2,750 along)
PS2_SHEET_KIND = 34      # PS2 part-7 group kind of Tong Gate's water sheet (the only one on all 28 maps)


def out_dir(k):
    return os.path.join(MAPS_DIR, 'ps2_%02d' % k)


# ---------------------------------------------------------------- Opl2w
def parse_opl2w(d):
    off2, n = struct.unpack_from('<I', d, 0)[0], struct.unpack_from('<I', d, 0x10)[0]
    assert d[4:0x10] == bytes(12) and d[0x14:0x20] == bytes(12) and off2 == 0x20 + 80 * n
    ents = []
    for i in range(n):
        v = struct.unpack_from('<16f4I', d, 0x20 + 80 * i)
        ents.append({'pos': v[0:4], 'rot': v[4:8], 'bmin': v[8:12], 'bmax': v[12:16], 'id': v[16], 'tail': v[17:20]})
    n2 = struct.unpack_from('<I', d, off2)[0]
    assert d[off2 + 4:off2 + 16] == bytes(12)
    o = off2 + 16
    flows = []
    for _ in range(n2):
        idx, m, size, speed = struct.unpack_from('<4I', d, o)
        assert size == 96 * m - 16
        pts = [struct.unpack_from('<4f', d, o + 16 + 16 * j) for j in range(3 * m)]
        planes = [struct.unpack_from('<4f', d, o + 16 + 48 * m + 16 * j) for j in range(3 * m - 2)]
        flows.append({'index': idx, 'speed': speed, 'pts': pts, 'planes': planes})
        o += size
    assert o == len(d)
    return {'ents': ents, 'flows': flows}


def build_opl2w(p):
    n = len(p['ents'])
    out = bytearray(struct.pack('<I12xI12x', 0x20 + 80 * n, n))
    for e in p['ents']:
        out += struct.pack('<16f4I', *(tuple(e['pos']) + tuple(e['rot']) + tuple(e['bmin']) + tuple(e['bmax']) +
                                       (e['id'],) + tuple(e['tail'])))
    out += struct.pack('<I12x', len(p['flows']))
    for f in p['flows']:
        m = len(f['pts']) // 3
        assert len(f['pts']) == 3 * m and len(f['planes']) == 3 * m - 2
        out += struct.pack('<4I', f['index'], m, 96 * m - 16, f['speed'])
        for q in f['pts'] + f['planes']:
            out += struct.pack('<4f', *q)
    return bytes(out)


def flow_record(index, sections, y):
    """sections: [(centre xz, right xz, left xz)] along the flow -> a flow record in the stock layout."""
    pts, planes = [], []
    for c, r, l_ in sections:
        pts += [(c[0], y, c[1], 1.0), (r[0], y, r[1], 1.0), (l_[0], y, l_[1], 1.0)]

    def plane(n, p):
        ln = math.hypot(n[0], n[1]) or 1.0
        nx, nz = n[0] / ln, n[1] / ln
        return (nx, 0.0, nz, -(nx * p[0] + nz * p[1]))
    for i, (c, r, l_) in enumerate(sections):
        nxt = sections[min(i + 1, len(sections) - 1)][0]
        prv = sections[max(i - 1, 0)][0]
        f = (nxt[0] - prv[0], nxt[1] - prv[1])
        planes.append(plane(f, c))
        if i + 1 < len(sections):
            c2, r2, l2 = sections[i + 1]
            e = (l2[0] - l_[0], l2[1] - l_[1])            # left edge, inward normal points right
            planes.append(plane((-e[1], e[0]) if (r[0] - l_[0]) * -e[1] + (r[1] - l_[1]) * e[0] > 0 else (e[1], -e[0]), l_))
            e = (r2[0] - r[0], r2[1] - r[1])              # right edge, inward normal points left
            planes.append(plane((-e[1], e[0]) if (l_[0] - r[0]) * -e[1] + (l_[1] - r[1]) * e[0] > 0 else (e[1], -e[0]), r))
    return {'index': index, 'speed': 0, 'pts': pts, 'planes': planes}


def kldm_build(tag, blobs):
    return b'KLDM0060' + struct.pack('<I', len(blobs)) + tag.encode('ascii') + b'\0\0' + b''.join(blobs)


# ---------------------------------------------------------------- water G1M
def g1m_info(g):
    m = G.parse(g)
    s = G.sections(m)
    return m, s


def water_g1m(template, verts, tris):
    """Template water G1M with its geometry replaced. verts: [(local pos3, uv2[, alpha])], tris: oriented (+y) index
    triples. Vertex alpha 0 fades a shore edge, as on stock (default 255)."""
    m, s = g1m_info(template)
    lay = s[0x10005][0]
    vb = s[0x10004][0]
    tv = G.decode_vertices(vb, lay)[0]
    out_v = []
    for vt in verts:
        p, uv = vt[0], vt[1]
        v = dict(tv)
        v[(0, 0)] = tuple(f32(c) for c in p)
        v[(5, 0)] = tuple(f32(c) for c in uv)
        v[(5, 1)] = tuple(f32(c) for c in uv)
        v[(10, 0)] = (255, 255, 255, vt[2] if len(vt) > 2 else 255)
        out_v.append(v)
    strip = G.build_strip(tris)
    vb['count'] = len(out_v)
    vb['data'] = G.encode_vertices(out_v, lay, vb['stride'])
    ib = s[0x10007][0]
    ib['idx'] = strip
    ib.pop('pad', None)
    sub = s[0x10008][0]
    sub[10], sub[11], sub[12], sub[13] = 0, len(out_v), 0, len(strip)
    xs = [v[(0, 0)] for v in out_v]
    G.chunk(m, 'GM1G')['bbox'] = [min(p[0] for p in xs), min(p[1] for p in xs), min(p[2] for p in xs),
                                 max(p[0] for p in xs), max(p[1] for p in xs), max(p[2] for p in xs)]
    return G.write(m)


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def template_g1m():
    k, i = TEMPLATE
    return pc_stage.kldm(pc_stage.read(k, 'ModelR.bin'))[1][i]


# ---------------------------------------------------------------- PS2 water sheets
def ps2_sheets(k):
    """-> [(group index, [(A, B, C) PC world, oriented +y])] for the PS2 water sheets of map k."""
    import pairing
    import ps2_geom
    import ps2_props
    pm = pairing.PS2Map(k)
    p3, recs, offs = ps2_geom.model_table(k)
    out = []
    for gi, g in enumerate(pm.groups):
        if g['kind'] != PS2_SHEET_KIND:
            continue
        m0 = g['mem'][0]
        X, Y, Z = g['pos']
        c, s_ = math.cos(g['ry_pc']), math.sin(g['ry_pc'])
        tris = []
        for m in g['mem']:
            assert m['coll'] == ps2_props.NO_COLL, (k, gi)
            xf = ps2_props.rel_xform(m0, m)
            for _tex, _n, bs in ps2_props.decode_chunks(p3, *offs[m['model']]):
                for b in bs:
                    nv = b['nv']
                    P = [ps2_props.to_pc(v, xf) for v in b['pos'][:nv]]
                    for a, b1, c3 in ps2_geom.tris(b):
                        if c3 >= nv:
                            continue
                        t = []
                        for q in (P[a], P[c3], P[b1]):     # PC order (ps2_props.convert_member)
                            x, y, z = q
                            t.append((X + x * c + z * s_, Y + y, Z - x * s_ + z * c))
                        n_y = (t[1][2] - t[0][2]) * (t[2][0] - t[0][0]) - (t[1][0] - t[0][0]) * (t[2][2] - t[0][2])
                        if abs(n_y) < 1e-6:
                            continue
                        tris.append(tuple(t) if n_y > 0 else (t[0], t[2], t[1]))
        out.append((gi, tris))
    return out


def clip(poly, axis, v, keep_ge):
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ina = (a[axis] >= v) if keep_ge else (a[axis] <= v)
        inb = (b[axis] >= v) if keep_ge else (b[axis] <= v)
        if ina:
            out.append(a)
        if ina != inb:
            t = (v - a[axis]) / (b[axis] - a[axis])
            out.append(tuple(a[j] + t * (b[j] - a[j]) for j in range(3)))
    return out


def tiles_of(tris):
    """Clip world triangles to the 4000-unit grid -> {(tx, tz): [polygon]} (convex polygons, +y order kept)."""
    tiles = collections.defaultdict(list)
    for t in tris:
        xs = [p[0] for p in t]
        zs = [p[2] for p in t]
        for tx in range(int(math.floor(min(xs) / TILE)), int(math.floor((max(xs) - 1e-6) / TILE)) + 1):
            for tz in range(int(math.floor(min(zs) / TILE)), int(math.floor((max(zs) - 1e-6) / TILE)) + 1):
                p = list(t)
                for axis, v, ge in ((0, tx * TILE, True), (0, (tx + 1) * TILE, False),
                                    (2, tz * TILE, True), (2, (tz + 1) * TILE, False)):
                    p = clip(p, axis, v, ge)
                    if len(p) < 3:
                        break
                if len(p) >= 3 and area_xz(p) > 1.0:
                    tiles[(tx, tz)].append(p)
    return tiles


def area_xz(p):
    return 0.5 * abs(sum(p[i][2] * p[(i + 1) % len(p)][0] - p[i][0] * p[(i + 1) % len(p)][2] for i in range(len(p))))


def bed_tiles(k, templ, zmax):
    """The shallow water of the PS2 wet beds of map k (stage_wet, ps2_maps.md §13): one flat mesh per body at its
    surface, clipped to the TILE grid, on the carved terrain; per-cell quads at the edge (vertex alpha 0 where the
    terrain there is below the surface, as stock fades a shore), merged runs inside.
    -> ([(priority, body, ox, oz, G1M)], stats); priority sorts the reachable bodies first (entry 0 = the main one)."""
    import stage_cells
    import stage_wet
    B, cx, cz, ys = stage_wet.new_map(k)
    stats = collections.Counter()
    if not any(not b['sheet'] for b in B['bodies']):
        return [], stats
    ys = list(ys)
    stage_wet.carve(B, ys, k)
    W, H = cx, cz
    # The flood (stage_wet.FLOOD, ps2_maps.md §16.8): a flooding body's mesh is its carved core plus the fill below
    # the flooded level (water_cells / stage_wet.flood_cells), at the dry surface: the fill cells are under the
    # ground when dry, and FUN_004c99e0 raises the mesh by the body's rise.
    lab = stage_wet.water_cells(B, ys)
    _, _, walk, _ = stage_cells.ps2_walk(k)
    free = collections.Counter(lab[i] for i in range(W * H) if lab[i] >= 0 and walk[i] != 1)
    core = stage_wet.pc_core(B)
    for i, e in enumerate(lab):
        if e >= 0 and B['bodies'][e].get('floods') and core[i] < 0:
            stats['flood_fill_cells'] += 1
            stats['flood_fill_visible_dry'] += min(ys[(i // W + a) * (W + 1) + i % W + c]
                                                   for a in (0, 1) for c in (0, 1)) < B['bodies'][e]['surface']
    out = []
    per = int(TILE // 250)
    for j, b in enumerate(B['bodies']):
        if b['sheet']:
            continue
        y = b['surface']
        y_fade = y + b.get('rise', 0.0)   # a flooding body's edges: faded where the ground is below the flooded level

        def inb(x, z):
            return 0 <= x < W and 0 <= z < H and lab[z * W + x] == j

        def alpha(X, Z):   # vertex (X, Z): 0 on an exposed edge (below the dry surface implies below the flood)
            edge = not all(inb(X - a, Z - c) for a in (0, 1) for c in (0, 1))
            return 0 if edge and ys[Z * (W + 1) + X] < y_fade else 255
        for tz in range((H + per - 1) // per):
            for tx in range((W + per - 1) // per):
                ox, oz = tx * TILE, tz * TILE
                quads = []
                for z in range(tz * per, min(H, (tz + 1) * per)):
                    x = tx * per
                    while x < min(W, (tx + 1) * per):
                        if not inb(x, z):
                            x += 1
                            continue
                        x1 = x + 1
                        if all(alpha(x + a, z + c) == 255 for a in (0, 1) for c in (0, 1)):
                            while (x1 < min(W, (tx + 1) * per) and inb(x1, z) and
                                   alpha(x1 + 1, z) == 255 and alpha(x1 + 1, z + 1) == 255):
                                x1 += 1
                        quads.append((x, z, x1, z + 1))
                        x = x1
                if not quads:
                    continue
                index, verts, tl = {}, [], []

                def vid(X, Z):
                    if (X, Z) not in index:
                        index[(X, Z)] = len(verts)
                        wx, wz = X * 250.0, Z * 250.0
                        verts.append(((wx - ox, y, wz - oz), (wx / UV_UNIT, (zmax - wz) / UV_UNIT), alpha(X, Z)))
                    return index[(X, Z)]
                for x0, z0, x1, z1 in quads:
                    a, b_, c, d = vid(x0, z0), vid(x1, z0), vid(x1, z1), vid(x0, z1)
                    tl += [(a, d, c), (a, c, b_)]
                g = water_g1m(templ, verts, tl)
                out.append(((-free[j], -len(b['cells']), j), j, ox, oz, g))
                stats['bed_tiles'] += 1
                stats['bed_vertices'] += len(verts)
                stats['bed_triangles'] += len(tl)
                stats['bed_faded_vertices'] += sum(1 for v in verts if v[2] == 0)
        stats['bed_bodies'] += 1
    out.sort(key=lambda t: (t[0], t[2], t[3]))
    stats['bed_free_cells_body0'] = free[out[0][1]] if out else 0
    return out, stats


def build_water(k):
    """-> (ModelR bytes, Opl2w bytes, stats) for map k, or None when the PS2 has neither a water sheet nor a wet bed.
    Entries: the bed water first (the most walkable body first: entry 0 is what FUN_00485210 returns off the grid
    search), then the sheets."""
    sheets = ps2_sheets(k)
    templ = template_g1m()
    beds, bstats = bed_tiles(k, templ, 64 * TILE)
    if not sheets and not beds:
        return None
    blobs, ents, stats = [], [], collections.Counter(bstats)
    for _prio, j, ox, oz, g in beds:
        bb = G.chunk(G.parse(g), 'GM1G')['bbox']
        ents.append({'pos': (ox, 0.0, oz, 1.0), 'rot': (0.0, 0.0, 0.0, 0.0), 'bmin': tuple(bb[0:3]) + (1.0,),
                     'bmax': tuple(bb[3:6]) + (1.0,), 'id': len(blobs), 'tail': (0xFFFFFFFF, 0, 0)})
        blobs.append(g)
    zmax = max([p[2] for _, tris in sheets for t in tris for p in t] or [0.0])
    flows = []
    for gi, tris in sheets:
        ys = sorted(set(round(p[1], 3) for t in tris for p in t))
        assert len(ys) == 1, ('sheet not flat', k, gi, ys[:5])
        y = ys[0]
        stats['ps2_triangles'] += len(tris)
        stats['ps2_area'] += sum(area_xz(t) for t in tris)
        for (tx, tz), polys in sorted(tiles_of(tris).items()):
            ox, oz = tx * TILE, tz * TILE
            index, verts, tl = {}, [], []
            for p in polys:
                ids = []
                for q in p:
                    key = (round(q[0], 2), round(q[2], 2))
                    if key not in index:
                        index[key] = len(verts)
                        verts.append(((q[0] - ox, y, q[2] - oz), (q[0] / UV_UNIT, (zmax - q[2]) / UV_UNIT)))
                    ids.append(index[key])
                ids = [i for j, i in enumerate(ids) if i != ids[j - 1]]
                for j in range(1, len(ids) - 1):        # fan; the clipped polygon keeps the +y order
                    tl.append((ids[0], ids[j], ids[j + 1]))
            if not tl:
                continue
            g = water_g1m(templ, verts, tl)
            bb = G.chunk(G.parse(g), 'GM1G')['bbox']
            ents.append({'pos': (ox, 0.0, oz, 1.0), 'rot': (0.0, 0.0, 0.0, 0.0), 'bmin': tuple(bb[0:3]) + (1.0,),
                         'bmax': tuple(bb[3:6]) + (1.0,), 'id': len(blobs), 'tail': (0xFFFFFFFF, 0, 0)})
            blobs.append(g)
            stats['tiles'] += 1
            stats['vertices'] += len(verts)
            stats['triangles'] += len(tl)
            stats['area'] += sum(area_xz(p) for p in polys)
        # one flow record over the sheet, west -> east (the direction of the flood gate on Tong Gate)
        x0 = min(p[0] for t in tris for p in t)
        x1 = max(p[0] for t in tris for p in t)
        z0 = min(p[2] for t in tris for p in t)
        z1 = max(p[2] for t in tris for p in t)
        zc = (z0 + z1) / 2
        flows.append(flow_record(len(flows), [((x0, zc), (x0, z1), (x0, z0)), ((x1, zc), (x1, z1), (x1, z0))], y))
        stats['water_y'] = y
    if not flows:   # stock files carry 1-7 flow records (never read); one over entry 0's tile, west -> east
        e = ents[0]
        x0, x1 = e['pos'][0] + e['bmin'][0], e['pos'][0] + e['bmax'][0]
        z0, z1 = e['pos'][2] + e['bmin'][2], e['pos'][2] + e['bmax'][2]
        zc = (z0 + z1) / 2
        flows.append(flow_record(0, [((x0, zc), (x0, z1), (x0, z0)), ((x1, zc), (x1, z1), (x1, z0))], e['bmax'][1]))
    return kldm_build('IR', blobs), build_opl2w({'ents': ents, 'flows': flows}), stats


def flood_rise_file(k, opl2w):
    """S##-FloodRise.bin for the DLL (X-FLOODRISE, ps2_maps.md §16): one f32 per Opl2w entry, the rise
    FUN_004c99e0 adds to that entry's pos.y (0 = stays). None without a flood (stage_wet.FLOOD)."""
    import stage_wet
    if k not in stage_wet.FLOOD:
        return None
    B = stage_wet.new_map(k)[0]
    boxes = stage_wet.opl2w_boxes(opl2w)
    return struct.pack('<%df' % len(boxes), *stage_wet.flood_rises(B, k, boxes))


def files(k):
    """The water files of PS2 map k as stage_layout writes them: {name: bytes}."""
    sn = 'S%02d' % (k + 1)
    w = build_water(k)
    if w is None:
        return {sn + '-ModelR.bin': kldm_build('IR', [])}   # every PC map but S22 ships a 16-byte empty R
    return {sn + '-ModelR.bin': w[0], sn + '-Opl2w.bin': w[1]}


# ---------------------------------------------------------------- checks
def invariants(opl2w, modelr, label, tally=None):
    """Stock-format checks of one Opl2w + ModelR pair -> list of failures. tally (Counter) gets the triangle
    winding: stock water has both (13,246 up, 566 down by cross(b - a, c - a).y), so the face is drawn unculled."""
    bad = []
    tally = collections.Counter() if tally is None else tally
    p = parse_opl2w(opl2w)
    if build_opl2w(p) != opl2w:
        bad.append('Opl2w rebuild differs')
    tag, gs = pc_stage.kldm(modelr)
    if kldm_build('IR', gs) != modelr:
        bad.append('ModelR pack rebuild differs')
    if tag != 'IR':
        bad.append('ModelR tag %r' % tag)
    if len(gs) != len(p['ents']):
        bad.append('ModelR count %d != Opl2w count %d' % (len(gs), len(p['ents'])))
    if [e['id'] for e in p['ents']] != list(range(len(p['ents']))):
        bad.append('ids not 0..n-1 in order')
    for i, e in enumerate(p['ents']):
        if e['pos'][1] != 0.0 or e['pos'][3] != 1.0 or any(e['rot']) or e['tail'] != (0xFFFFFFFF, 0, 0):
            bad.append('entry %d pos/rot/tail %s %s %s' % (i, e['pos'], e['rot'], e['tail']))
        if e['pos'][0] % TILE or e['pos'][2] % TILE:
            bad.append('entry %d pos off the 4000 grid %s' % (i, e['pos']))
        if e['id'] < len(gs):
            g = gs[e['id']]
            m, s = g1m_info(g)
            if G.write(m) != g:
                bad.append('G1M %d rebuild differs' % i)
            bb = G.chunk(m, 'GM1G')['bbox']
            if tuple(bb) != tuple(e['bmin'][:3]) + tuple(e['bmax'][:3]) or e['bmin'][3] != 1.0 or e['bmax'][3] != 1.0:
                bad.append('entry %d bbox != G1M %d bbox' % (i, e['id']))
            mats = [[(t[0], t[2]) for t in mt['tex']] for mt in s[0x10002]]
            names = [x['name'].rstrip(b'\0') for lod in s[0x10009] for x in lod['entries']]
            if mats != [[(0, 128), (1, 129)]] or names != [b'SWATER'] or len(s[0x10004]) != 1:
                bad.append('G1M %d material / group %s %s' % (i, mats, names))
            dv = G.decode_vertices(s[0x10004][0], s[0x10005][0])
            if any(v[(3, 0)] != (0.0, 1.0, 0.0) for v in dv) or any(v[(5, 0)] != v[(5, 1)] for v in dv):
                bad.append('G1M %d normals / uv layers' % i)
            tris = G.strip_triangles(s[0x10007][0]['idx'])
            for a, b, c in tris:
                A, B, C = dv[a][(0, 0)], dv[b][(0, 0)], dv[c][(0, 0)]
                tally['down' if (B[2] - A[2]) * (C[0] - A[0]) - (B[0] - A[0]) * (C[2] - A[2]) < 0 else 'up'] += 1
    return bad


def cmd_check():
    tot = collections.Counter()
    for k in range(23):
        path = pc_stage.path(k, 'Opl2w.bin')
        r = pc_stage.read(k, 'ModelR.bin')
        if not os.path.exists(path):
            tot['maps_without'] += 1
            if len(r) != 16:
                print('  S%02d: no Opl2w but ModelR %d bytes' % (k, len(r)))
            continue
        d = open(path, 'rb').read()
        bad = invariants(d, r, 'S%02d' % k, tot)
        p = parse_opl2w(d)
        ys = collections.Counter(round(e['bmax'][1], 1) for e in p['ents'])
        tot['maps'] += 1
        tot['entries'] += len(p['ents'])
        tot['flows'] += len(p['flows'])
        print('  S%02d entries %3d flows %d water y %s | %s' % (k, len(p['ents']), len(p['flows']), dict(ys.most_common(3)),
                                                            'OK' if not bad else '; '.join(bad[:4])))
        tot['bad'] += len(bad)
    print('stock: %d water maps (%d entries, %d flow records), %d without water; triangles up %d, down %d; '
          'failures %d' % (tot['maps'], tot['entries'], tot['flows'], tot['maps_without'], tot['up'], tot['down'],
                           tot['bad']))
    # the template survives the geometry replacement byte-exact when given its own geometry
    m, s = g1m_info(template_g1m())
    dv = G.decode_vertices(s[0x10004][0], s[0x10005][0])
    print('template S%02d ModelR #%d: %d vertices, swSpd/wtDep kept byte-exact (shader params %d bytes)' % (
        TEMPLATE[0], TEMPLATE[1], len(dv), len(s[0x10003]['raw'])))
    return tot['bad']


def cmd_build(ks):
    for k in ks:
        od = out_dir(k)
        os.makedirs(od, exist_ok=True)
        fs = files(k)
        fr = flood_rise_file(k, fs['S%02d-Opl2w.bin' % (k + 1)]) if 'S%02d-Opl2w.bin' % (k + 1) in fs else None
        if fr is not None:   # read by the DLL only; not one of stage_layout's files
            fs = dict(fs, **{'S%02d-FloodRise.bin' % (k + 1): fr})
        for name, data in fs.items():
            with open(os.path.join(od, name), 'wb') as f:
                f.write(data)
        w = build_water(k) if len(fs) > 1 else None
        print('k=%d -> %s%s' % (k, ', '.join('%s %d B' % kv for kv in ((n, len(b)) for n, b in fs.items())),
                                 ' | %s' % dict(w[2]) if w else ' (no PS2 water sheet)'))


def cmd_validate():
    import sdf
    import stage_cells
    bad = 0
    for k in NEW:
        nn = k + 1
        od = out_dir(k)
        r = open(os.path.join(od, 'S%02d-ModelR.bin' % nn), 'rb').read()
        wp = os.path.join(od, 'S%02d-Opl2w.bin' % nn)
        sheets = ps2_sheets(k)
        import stage_wet
        B = stage_wet.new_map(k)[0]
        nbed = len(bed_tiles(k, template_g1m(), 64 * TILE)[0])
        if not os.path.exists(wp):
            ok = len(r) == 16 and not sheets and not nbed
            bad += not ok
            print('k=%d S%02d no Opl2w, ModelR %d B, PS2 sheets %d: %s' % (k, nn, len(r), len(sheets), 'OK' if ok else 'FAIL'))
            continue
        d = open(wp, 'rb').read()
        fails = invariants(d, r, 'S%02d' % nn)
        p = parse_opl2w(d)
        gs = pc_stage.kldm(r)[1]
        # the tiles cover exactly the PS2 sheet
        ps2_area = sum(area_xz(t) for _, tris in sheets for t in tris)
        area = 0.0
        tmpl = g1m_info(template_g1m())[1]
        for e in p['ents']:
            m, s = g1m_info(gs[e['id']])
            dv = G.decode_vertices(s[0x10004][0], s[0x10005][0])
            for a, b, c in G.strip_triangles(s[0x10007][0]['idx']):
                if e['id'] >= nbed:   # the bed water comes first (bed_tiles), the sheets after it
                    area += area_xz([dv[i][(0, 0)] for i in (a, b, c)])
            for t in (0x10001, 0x10002, 0x10003, 0x10006, 0x10009):
                if (t == 0x10003 and s[t]['raw'] != tmpl[t]['raw']) or (t != 0x10003 and s[t] != tmpl[t]):
                    fails.append('entry %d section %x differs from the template' % (e['id'], t))
        if abs(area - ps2_area) > 1e-4 * ps2_area:
            fails.append('tile area %.0f != PS2 sheet area %.0f' % (area, ps2_area))
        y0 = p['ents'][nbed]['bmax'][1] if len(p['ents']) > nbed else None   # the sheet's level
        # the bed water: every BurnedCell bit-3 cell's height lookup (FUN_00488b50: bbox of the entries) against its body
        lab = stage_wet.bit3_labels(B, boxes=stage_wet.opl2w_boxes(wp))   # as stage_cells.py sets it
        boxes = [(e['pos'][0] + e['bmin'][0], e['pos'][2] + e['bmin'][2], e['pos'][0] + e['bmax'][0],
                  e['pos'][2] + e['bmax'][2], round(e['bmax'][1])) for e in p['ents']]
        look = collections.Counter()
        for i, v in enumerate(lab):
            if v < 0:
                continue
            x, z = i % (2 * B['w']), i // (2 * B['w'])
            hs = set(b[4] for b in boxes if b[0] <= x * 250 + 125 <= b[2] and b[1] <= z * 250 + 125 <= b[3])
            look['no entry (dry)' if not hs else 'right' if hs == {round(B['bodies'][v]['surface'])}
                 else 'ambiguous' if round(B['bodies'][v]['surface']) in hs else 'wrong']+=1
        if look['wrong'] + look['ambiguous'] > 0.01 * sum(look.values()):
            fails.append('bit-3 height lookups %s' % dict(look))
        # terrain and cells under the water
        s = sdf.load(os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf', 'stage%02d.sdf' % nn))
        W, H, hy = stage_cells.sdf_heights(s)
        _, _, ne = stage_cells.read_celbin(os.path.join(od, 'stage%02d-NoEnter.celbin' % nn))
        bu = open(os.path.join(od, 'S%02d-BurnedCell.bin' % nn), 'rb').read()
        under = set()
        for _, tris in sheets:
            for t in tris:
                xs, zs = [q[0] for q in t], [q[2] for q in t]
                for cz in range(int(min(zs) // 250), int(max(zs) // 250) + 1):
                    for cx in range(int(min(xs) // 250), int(max(xs) // 250) + 1):
                        if 0 <= cx < W and 0 <= cz < H and _inside(cx * 250 + 125, cz * 250 + 125, t):
                            under.add(cz * W + cx)
        mean = lambda i: (hy[i // W * (W + 1) + i % W] + hy[i // W * (W + 1) + i % W + 1] +  # noqa: E731
                          hy[(i // W + 1) * (W + 1) + i % W] + hy[(i // W + 1) * (W + 1) + i % W + 1]) / 4
        wet = [i for i in under if mean(i) < y0]
        free_wet = [i for i in wet if ne[i] != 1]
        bit3 = sum(1 for v in bu if v & 8)
        if bit3 != sum(1 for v in lab if v >= 0):
            fails.append('BurnedCell bit 3 cells %d != stage_wet %d (rerun stage_cells.py build)' % (
                bit3, sum(1 for v in lab if v >= 0)))
        # a walkable cell under the surface must stand on an object floor (the bridge): BurnedCell 0x02
        sunk = [i for i in free_wet if not bu[i] & 2]
        if sunk:
            fails.append('%d NoEnter-free cells below the water have no object floor (first %s)' % (
                len(sunk), [(i % W, i // W) for i in sunk[:4]]))
        print('k=%d S%02d bed entries %d, bodies %d, bit-3 lookups %s' % (k, nn, nbed, sum(
            1 for b in B['bodies'] if not b['sheet']), dict(look)))
        print('k=%d S%02d entries %d (= ModelR %d), sheet water y %s, sheet tiles cover %.0f of the PS2 sheet\'s %.0f units^2 | cells '
              'under the sheet %d: terrain below the water %d (median depth %.0f), of those NoEnter-free %d; '
              'with an object floor (0x02) %d; BurnedCell bit 3 cells %d | %s' % (
                  k, nn, len(p['ents']), len(gs), y0, area, ps2_area, len(under), len(wet),
                  sorted(y0 - mean(i) for i in wet)[len(wet) // 2] if wet else 0, len(free_wet), len(free_wet) - len(sunk), bit3,
                  'OK' if not fails else '; '.join(fails[:4])))
        bad += len(fails)
    print('failures: %d' % bad)
    return bad


def _inside(px, pz, t):
    (ax, _, az), (bx, _, bz), (cx, _, cz) = t
    d1 = (px - bx) * (az - bz) - (ax - bx) * (pz - bz)
    d2 = (px - cx) * (bz - cz) - (bx - cx) * (pz - cz)
    d3 = (px - ax) * (cz - az) - (cx - ax) * (pz - az)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 0
    if a[0] == 'check':
        return 1 if cmd_check() else 0
    if a[0] == 'build':
        cmd_build([int(x) for x in a[1:]] or list(NEW))
        return 0
    if a[0] == 'validate':
        return 1 if cmd_validate() else 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
