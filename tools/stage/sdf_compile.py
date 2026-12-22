"""Compile a PC terrain `stageNN.sdf` from a heightfield (format and loader: tools/stage/sdf.py).

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I sdf_compile.py stock NN [--far] [--keep-normals] [--out FILE]
        Recompile stock map NN from its own SDFV heights, SDFC cell flags and layer chunks, then compare
        it with the shipped file cell by cell (validation of the compiler).
    python -I sdf_compile.py stock all       the same for every stock stageNN.sdf and stageNNfar.sdf
    python -I sdf_compile.py ps2 K [--donor NN] [--smooth] [--obj]
        PS2 map K (23-27) -> extracted/port/stage/sdf/stage{K+1}.sdf, layers borrowed from PC map NN
    python -I sdf_compile.py new [--smooth] [--obj] [--jobs N]
        all five new maps with the default donors, plus extracted/port/stage/sdf/manifest.tsv; the maps are
        built side by side in N processes (default: env DW6_JOBS, else CPU threads - 1), the same bytes as one by one
    python -I sdf_compile.py holes new|NN ... [--list]
        terrain hole scan against NoEnter: closed local pits deeper than 300 units on walkable cells,
        walkable hole cells, uncovered solid cells, heights out of range (new maps: the compiled SDFs)

Triangulation (both levels, see docs/re/ps2_maps.md §8): the full regular grid, one triangle pair per
solid cell, with the cell's own diagonal. That is exactly the per-cell mesh the engine builds at run
time for the near-patch layer passes (FUN_004a2e40): the anti-diagonal (c+1,r)-(c,r+1) by default,
the diagonal (c,r)-(c+1,r+1) when (cell & 0x3000) == 0x2000, nothing when 0x4000 is clear. Rows of
cells with the same diagonal become strip runs joined by degenerate triangles; the winding matches
the stock files (negative signed area in patch (col,row) space). The map's outer ring of cells uses
the stock border pattern (border_ring) in the list (slot 1), and the skirt is generated with
sdf.skirt_from_edges(), the rule that reproduces every stock skirt. On every stock file the result
has exactly the stock fine-level triangle set.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sdf  # noqa: E402

ROOT = sdf.ROOT
OUT_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf')

# PS2 map k -> (PC map id, ground donor). Donors are the hosts named in docs/re/ps2_maps.md §5 route (c):
# He Bei -> Hu Lao and Jiang Dong -> Jing are backed by texture reuse (§4); the other three are guesses.
NEW_MAPS = {23: (24, 9), 24: (25, 1), 25: (26, 4), 26: (27, 10), 27: (28, 11)}

# PS2 part-0 vertex rgba -> PC SDFV rgba (same byte order), pooled least squares over the 18 base
# maps, every 3rd co-located vertex: r = 0.68 / 0.70 / 0.70. [low]
RGBA_FIT = ((0.717, 69.7), (0.747, 67.2), (0.793, 64.5))


# -------------------------------------------------------------------- geometry
def cell_diag_main(v):
    """True when the cell is split along (c,r)-(c+1,r+1) (FUN_004a2e40: (v & 0x3000) == 0x2000)."""
    return (v & 0x3000) == 0x2000


def _append_run(strip, run, pv):
    a, b, c = run[0], run[1], run[2]
    want = 0 if sdf.tri_area2((a, b, c), pv) < 0 else 1
    if strip:
        strip += [strip[-1], run[0]]
    if len(strip) % 2 != want:
        strip.append(run[0])
    strip += run


def patch_strip(cells_local, pv):
    """cells_local[r][c] = SDFC value of the patch's cells. -> strip index list (full grid)."""
    strip = []
    for r in range(pv - 1):
        c = 0
        while c < pv - 1:
            v = cells_local[r][c]
            if not v & sdf.SOLID:
                c += 1
                continue
            main = cell_diag_main(v)
            c1 = c
            while c1 + 1 < pv - 1 and cells_local[r][c1 + 1] & sdf.SOLID and \
                    cell_diag_main(cells_local[r][c1 + 1]) == main:
                c1 += 1
            run = []
            for q in range(c, c1 + 2):
                top, bot = r * pv + q, (r + 1) * pv + q
                run += [bot, top] if main else [top, bot]
            _append_run(strip, run, pv)
            c = c1 + 1
    return strip


def border_ring(cx, cz):
    """Stock fine-level triangles of the map's outer ring of cells (every stock file, both near and far):
    the outer row/column keeps only its even vertices. For each pair of edge cells there is one large
    triangle (outer 2j, inner 2j+1, outer 2j+2) and two unit triangles to the inner row, except where
    the inner vertex lies on another map edge (the corners, covered by the two large triangles).
    -> list of triangles as ((row, col), (row, col), (row, col)) in global vertex coordinates."""
    out = []
    # each edge: (outer vertex(i), inner vertex(i)) for i along the edge, i = 0..n
    edges = (
        (cx, lambda i: (0, i), lambda i: (1, i)),
        (cx, lambda i: (cz, i), lambda i: (cz - 1, i)),
        (cz, lambda i: (i, 0), lambda i: (i, 1)),
        (cz, lambda i: (i, cx), lambda i: (i, cx - 1)),
    )

    def on_edge(v):
        return v[0] in (0, cz) or v[1] in (0, cx)

    for n, outer, inner in edges:
        for j in range(n // 2):
            a, m, b = outer(2 * j), inner(2 * j + 1), outer(2 * j + 2)
            out.append((a, m, b))
            if not on_edge(inner(2 * j)):
                out.append((a, inner(2 * j), m))
            if not on_edge(inner(2 * j + 2)):
                out.append((b, m, inner(2 * j + 2)))
    return out


def build_levels(cx, cz, pv, lods, cells, ring=True):
    """Every level = the full grid: interior solid cells as strip runs (slot 0); with ring=True the
    map's outer ring of cells uses the stock border pattern (border_ring) in the list (slot 1)."""
    npx, npz = cx // (pv - 1), cz // (pv - 1)
    lists = collections.defaultdict(list)
    if ring:
        for t in border_ring(cx, cz):
            px = min(q[1] for q in t) // (pv - 1)
            pz = min(q[0] for q in t) // (pv - 1)
            loc = tuple((r - pz * (pv - 1)) * pv + (c - px * (pv - 1)) for r, c in t)
            if sdf.tri_area2(loc, pv) > 0:
                loc = (loc[1], loc[0], loc[2])
            lists[pz * npx + px].extend(loc)
    one = []
    for pz in range(npz):
        for px in range(npx):
            loc = []
            for r in range(pv - 1):
                gr = pz * (pv - 1) + r
                row = []
                for c in range(pv - 1):
                    gc = px * (pv - 1) + c
                    v = cells[gr * cx + gc]
                    if ring and (gr in (0, cz - 1) or gc in (0, cx - 1)):
                        v = 0  # drawn by the list
                    row.append(v)
                loc.append(row)
            a = patch_strip(loc, pv)
            b = lists[pz * npx + px]
            one.append([a, b, sdf.skirt_from_edges(pv, set(a) | set(b))])
    return [[[list(x) for x in p] for p in one] for _ in range(lods)]


def vertex_normals(cx, cz, cell, heights, hscale, cells):
    """Unweighted mean of the unit face normals around each vertex, using each cell's diagonal.
    Matches stock SDFV normals to a median of 0.05 degrees (Hu Lao)."""
    W = cx + 1
    y = [h * hscale for h in heights]
    acc = [[0.0, 0.0, 0.0] for _ in range(W * (cz + 1))]
    for r in range(cz):
        for c in range(cx):
            v = cells[r * cx + c]
            q = ((r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1))
            if cell_diag_main(v):
                tris = ((q[0], q[2], q[3]), (q[0], q[3], q[1]))
            else:
                tris = ((q[0], q[2], q[1]), (q[1], q[2], q[3]))
            for t in tris:
                p = [(cc * cell, y[rr * W + cc], rr * cell) for rr, cc in t]
                ux, uy, uz = p[1][0] - p[0][0], p[1][1] - p[0][1], p[1][2] - p[0][2]
                vx, vy, vz = p[2][0] - p[0][0], p[2][1] - p[0][1], p[2][2] - p[0][2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                if ny < 0:
                    nx, ny, nz = -nx, -ny, -nz
                ln = math.sqrt(nx * nx + ny * ny + nz * nz)
                for rr, cc in t:
                    a = acc[rr * W + cc]
                    a[0] += nx / ln
                    a[1] += ny / ln
                    a[2] += nz / ln
    out = []
    for a in acc:
        ln = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
        out.append(struct.pack('<3f', a[0] / ln, a[1] / ln, a[2] / ln))
    return out


def compile_sdf(template, cx, cz, heights, hscale, cells, patch_layers, rgba, normals=None):
    """template: an sdf.SDF whose SDFL constants (tex size, cell, pv, lods) and SDFX/SDFB/SDFM are kept."""
    s = sdf.SDF()
    s.hdr = template.hdr
    s.L = {k: v for k, v in template.L.items() if not k.startswith('_')}
    s.L.update(dyn=0, cells_x=cx, cells_z=cz, hscale=hscale)
    if hscale == template.L['hscale']:
        s.L['_raw_hscale'] = template.L['_raw_hscale']
    s.L['_raw_cell'] = template.L['_raw_cell']
    s.pads = {k: 0 for k in template.pads}
    s.layers = list(template.layers)
    s._x_raw = getattr(template, '_x_raw', None)
    s.patch_layers = [tuple(t) for t in patch_layers]
    s.B = template.B
    s._b_raw = getattr(template, '_b_raw', None)
    s.M = template.M
    s.C_pad16 = 0
    s.cells = list(cells)
    s.heights = list(heights)
    s.normals = normals if normals is not None else vertex_normals(cx, cz, s.L['cell'], heights, hscale, cells)
    s.rgba = list(rgba)
    s.set_level_lists(build_levels(cx, cz, s.L['pv'], s.L['lods'], cells))
    return s


# -------------------------------------------------------------------- validation against a stock file
def _tri_height(t, pv, base, y, x, z):
    pts = [(i % pv, i // pv) for i in t]
    (ax, az), (bx, bz), (qx, qz) = pts
    det = (bz - qz) * (ax - qx) + (qx - bx) * (az - qz)
    l1 = ((bz - qz) * (x - qx) + (qx - bx) * (z - qz)) / det
    l2 = ((qz - az) * (x - qx) + (ax - qx) * (z - qz)) / det
    l3 = 1 - l1 - l2
    return l1 * y(base, t[0]) + l2 * y(base, t[1]) + l3 * y(base, t[2])


SAMPLES = ((0.5, 0.25), (0.75, 0.5), (0.5, 0.75), (0.25, 0.5))


def surface_samples(s, level):
    """-> {(row, col, k): world height} for every half-cell sample covered by the level's triangles."""
    pv, cx = s.pv, s.cx
    W = cx + 1
    hs = s.L['hscale']

    def y(base, i):
        r0, c0 = base
        return s.heights[(r0 + i // pv) * W + c0 + i % pv] * hs

    out = {}
    for p, (a, b, _) in enumerate(s.level_lists()[level]):
        px, pz = p % s.npx, p // s.npx
        base = (pz * (pv - 1), px * (pv - 1))
        for t in list(sdf.strip_tris(a)) + list(sdf.list_tris(b)):
            pts = [(i % pv, i // pv) for i in t]
            for r in range(min(q[1] for q in pts), max(q[1] for q in pts)):
                for c in range(min(q[0] for q in pts), max(q[0] for q in pts)):
                    for k, (ox, oz) in enumerate(SAMPLES):
                        if sdf._inside(c + ox, r + oz, pts):
                            out[(base[0] + r, base[1] + c, k)] = _tri_height(t, pv, base, y, c + ox, r + oz)
    return out


def unit_cells(s, level):
    """-> {(row, col): frozenset of unit triangles (as global vertex sets)} for cells split into unit triangles."""
    pv = s.pv
    W = s.cx + 1
    out = collections.defaultdict(set)
    for p, (a, b, _) in enumerate(s.level_lists()[level]):
        px, pz = p % s.npx, p // s.npx
        for t in list(sdf.strip_tris(a)) + list(sdf.list_tris(b)):
            pts = [(i % pv, i // pv) for i in t]
            x0, z0 = min(q[0] for q in pts), min(q[1] for q in pts)
            if max(q[0] for q in pts) - x0 == 1 and max(q[1] for q in pts) - z0 == 1:
                g = frozenset((pz * (pv - 1) + q[1]) * W + px * (pv - 1) + q[0] for q in pts)
                out[(pz * (pv - 1) + z0, px * (pv - 1) + x0)].add(g)
    return out


def tri_set(s, level):
    """-> set of frozensets of global vertex ids of the level's non-degenerate triangles."""
    pv, W = s.pv, s.cx + 1
    out = set()
    for p, (a, b, _) in enumerate(s.level_lists()[level]):
        r0, c0 = (p // s.npx) * (pv - 1), (p % s.npx) * (pv - 1)
        for t in list(sdf.strip_tris(a)) + list(sdf.list_tris(b)):
            out.add(frozenset((r0 + i // pv) * W + c0 + i % pv for i in t))
    return out


def compare_with_stock(new, old):
    rep = collections.OrderedDict()
    rep['heights identical'] = new.heights == old.heights
    rep['chunks SDFL/X/T/B/M/C identical'] = sdf.write(new)[20:_v_offset(new)] == sdf.write(old)[20:_v_offset(old)]
    errs = sdf.check(new, strict_cover=True)
    rep['loader invariants (+ no overlaps)'] = 'ok' if not errs else errs[:4]
    fine = old.L['lods'] - 1
    # exact per-cell comparison with the stock fine level
    un, uo = unit_cells(new, fine), unit_cells(old, fine)
    solid = sum(1 for v in new.cells if v & sdf.SOLID)
    same = sum(1 for k, v in uo.items() if len(v) == 2 and un.get(k) == v)
    full_stock = sum(1 for v in uo.values() if len(v) == 2)
    rep['solid cells'] = solid
    rep['stock fine level: cells split into 2 unit triangles'] = full_stock
    rep['  ... of which identical in the compiled file'] = same
    hole_cells = [(r, c) for r in range(old.cz) for c in range(old.cx) if not old.cells[r * old.cx + c] & sdf.SOLID]
    sn = surface_samples(new, fine)
    so = surface_samples(old, fine)
    rep['hole cells (0x4000 clear)'] = len(hole_cells)
    rep['  ... with compiled triangles'] = sum(1 for r, c in hole_cells if any((r, c, k) in sn for k in range(4)))
    rep['  ... with stock fine-level triangles'] = sum(1 for r, c in hole_cells if any((r, c, k) in so for k in range(4)))
    want = {(r, c, k) for r in range(new.cz) for c in range(new.cx) if new.cells[r * new.cx + c] & sdf.SOLID for k in range(4)}
    rep['solid half-cell samples not covered by the compiled mesh'] = len(want - set(sn))
    tn, to = tri_set(new, fine), tri_set(old, fine)
    rep['fine level: triangle sets identical (unordered, global vertices)'] = (
        tn == to if tn == to else '%d compiled, %d stock, %d common' % (len(tn), len(to), len(tn & to)))
    for lv in range(old.L['lods']):
        sl = surface_samples(old, lv) if lv != fine else so
        common = [k for k in sl if k in sn]
        d = [abs(sn[k] - sl[k]) for k in common]
        nz = sum(1 for x in d if x > 1e-3)
        rep['stock level %d: samples %d, differing %d, max |dy| %.1f world units' % (
            lv, len(common), nz, max(d) if d else 0)] = ''
    na = []
    for i in range(0, len(new.normals), 7):
        a = struct.unpack('<3f', new.normals[i])
        b = struct.unpack('<3f', old.normals[i])
        na.append(math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)))))))
    na.sort()
    rep['normals vs stock (deg): median %.3f p90 %.3f p99 %.2f' % (
        na[len(na) // 2], na[int(len(na) * .9)], na[int(len(na) * .99)])] = ''
    a = [len(x[0]) + len(x[1]) for sl in new.level_lists() for x in sl]
    rep['compiled strip + list indices per patch: max %d (u16 indices, max index %d)' % (
        max(a), max(max(x[2]) for sl in new.level_lists() for x in sl if x[2]))] = ''
    rep['file size compiled / stock'] = '%d / %d' % (len(sdf.write(new)), len(sdf.write(old)))
    return rep


def _v_offset(s):
    d = sdf.write(s)
    return d.find(b'SDFV0010')


def cmd_stock(nn, far, keep_normals, out=None):
    old = sdf.load(sdf.stock_path(nn, far))
    new = compile_sdf(old, old.cx, old.cz, old.heights, old.L['hscale'], old.cells, old.patch_layers, old.rgba,
                      normals=list(old.normals) if keep_normals else None)
    data = sdf.write(new)
    back = sdf.parse(data)
    assert sdf.write(back) == data
    print('stage%02d%s.sdf recompiled from its own heights%s:' % (nn, 'far' if far else '',
                                                                   ' (stock normals kept)' if keep_normals else ''))
    for k, v in compare_with_stock(back, old).items():
        print('   %s%s' % (k, (': %s' % (v,)) if v != '' else ''))
    if out:
        with open(out, 'wb') as f:
            f.write(data)
        print('   wrote', out)


# -------------------------------------------------------------------- terrain hole / pit scan
def local_pits(W, H, y, depth_t=300.0, rmax=16):
    """Closed local pits of a vertex grid (W x H vertices, y world heights). From every local-minimum
    vertex, flood upward (lowest frontier vertex first) until the water spills (a popped vertex is lower
    than the level reached, or the map edge is reached). Floods that leave the (2*rmax+1)^2 window are
    basins, not pits, and are skipped. -> [(depth, min vertex, vertices below the spill level)] for
    depth > depth_t."""
    import heapq
    out, done = [], set()
    for j in range(W * H):
        r0, c0 = divmod(j, W)
        if j in done or r0 in (0, H - 1) or c0 in (0, W - 1):
            continue
        yj = y[j]
        if any(y[rr * W + cc] < yj for rr in (r0 - 1, r0, r0 + 1) for cc in (c0 - 1, c0, c0 + 1)):
            continue
        pq, seen, level, region, spill = [(yj, j)], {j}, yj, [], None
        while pq:
            h, q = heapq.heappop(pq)
            if h < level - 1e-6:
                spill = level
                break
            r, c = divmod(q, W)
            if abs(r - r0) > rmax or abs(c - c0) > rmax:
                break
            if r in (0, H - 1) or c in (0, W - 1):
                spill = max(h, level)
                break
            level = max(level, h)
            region.append(q)
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    n = rr * W + cc
                    if n not in seen:
                        seen.add(n)
                        heapq.heappush(pq, (y[n], n))
        if spill is None:
            continue
        reg = {q for q in region if y[q] < spill}
        done |= reg
        if spill - yj > depth_t:
            out.append((spill - yj, j, reg))
    return out


def hole_scan(s, noenter, depth_t=300.0):
    """Terrain holes of a compiled or stock SDF against its NoEnter codes (1 = blocked).
    -> dict: pits (list of dicts: depth, vertex row/col, world x/z, cells, walkable cells), walkable hole
    cells (0x4000 clear but NoEnter != 1), uncovered solid cells, heights out of range."""
    cx, cz, W = s.cx, s.cz, s.cx + 1
    hs, cell = s.L['hscale'], s.L['cell']
    y = [h * hs for h in s.heights]
    pits = []
    for d, j, reg in local_pits(W, cz + 1, y, depth_t):
        cells = set()
        for q in reg:
            r, c = divmod(q, W)
            cells.update((rr, cc) for rr in (r - 1, r) for cc in (c - 1, c) if 0 <= rr < cz and 0 <= cc < cx)
        walk = sorted(rc for rc in cells if noenter[rc[0] * cx + rc[1]] != 1)
        r, c = divmod(j, W)
        pits.append(dict(depth=d, row=r, col=c, x=c * cell, z=r * cell, y=y[j], cells=len(cells), walk=len(walk)))
    covered = {(r, c) for r, c, _ in surface_samples(s, s.L['lods'] - 1)}
    return dict(
        pits=pits,
        walk_pits=sum(1 for p in pits if p['walk']),
        walk_pit_cells=sum(p['walk'] for p in pits),
        walk_hole_cells=sum(1 for i, v in enumerate(s.cells) if not v & sdf.SOLID and noenter[i] != 1),
        uncovered_solid=sum(1 for r in range(cz) for c in range(cx)
                            if s.cells[r * cx + c] & sdf.SOLID and (r, c) not in covered),
        bad_heights=sum(1 for h in s.heights if not 0 <= h <= 4095))


def cmd_holes(args):
    """holes new | holes NN [NN ...] (stock maps, stock NoEnter) [--list]"""
    import stage_cells
    jobs = []
    if not args or args[0] == 'new':
        for k in sorted(NEW_MAPS):
            nn = NEW_MAPS[k][0]
            jobs.append(('new %02d' % nn, os.path.join(OUT_DIR, 'stage%02d.sdf' % nn), stage_cells.ps2_walk(k)[2]))
    else:
        for a in args:
            if a.isdigit():
                nn = int(a)
                jobs.append(('stock %02d' % nn, sdf.stock_path(nn), stage_cells.stock(nn, 'NoEnter')[2]))
    for name, path, ne in jobs:
        rep = hole_scan(sdf.load(path), ne)
        print('%s: pits > 300 units %d, on walkable cells %d (%d cells); walkable hole cells (0x4000 clear) %d; '
              'uncovered solid cells %d; heights out of range %d' % (
                  name, len(rep['pits']), rep['walk_pits'], rep['walk_pit_cells'], rep['walk_hole_cells'],
                  rep['uncovered_solid'], rep['bad_heights']))
        if '--list' in sys.argv:
            for p in sorted(rep['pits'], key=lambda p: (p['row'], p['col'])):
                print('   vertex row %3d col %3d  world x %6.0f z %6.0f  floor y %6.0f  depth %5.0f  cells %3d  '
                      'walkable %3d' % (p['row'], p['col'], p['x'], p['z'], p['y'], p['depth'], p['cells'], p['walk']))


# -------------------------------------------------------------------- PS2 -> PC
# PS2 part 0 stores y = 0.0 exactly at vertices that have no ground of their own (under buildings, gates,
# bridges; mostly walk code 0). They are isolated pits: on maps 23-27 every zero component has a rim of
# 3,100+ units, and on the shared maps 0-17 (except 6) the stock PC SDF puts them at rim height (Laplace
# fill below: median |PC - fill| 53 units over 3,136 vertices; left at 0 they are 2,000-5,700 units deep).
# Copied literally and upsampled 2x they became 4x4-cell craters that trap units (docs/re/ps2_maps.md §8.6).
# A zero component whose rim dips to rim_min or below is kept as genuine low ground (no such component on 23-27).
SENTINEL_RIM_MIN = 100.0
# Sentinels under the kit rail runs (ps2_maps.md 24.8). PS2 fences run along bank and cliff edges, and the sentinel
# vertices sit on those edges, so the harmonic fill drops the ground 100-570 under the run's middle and the rail
# floats (Tong Gate: the river-bank diagonals beside the floodgate). On stock maps 10, 11 and 17 the PC ground at the
# 118 sentinel vertices within RAIL_PIN_DIST of its own kit pieces is min(highest genuine 8-neighbour, base line -
# RAIL_PIN_SINK) to a median 13 (mean 21), against 190 (mean 206) for the fill. On RAIL_PIN maps those vertices are
# pinned to that height and held fixed through the fill and the breach; the rest of the fill relaxes against them.
# The 2x bilinear upsample still averages a pinned corner with the bank foot, so the run's PC vertices in between are
# raised the same way (rail_lift), and the cells the run crosses corner to corner take the diagonal along it
# (rail_diagonals; the engine's mesh and ground follow each cell's own diagonal), unless a PS2 half-cell walk code
# (2-5) fixes the diagonal.
RAIL_PIN = (23, 24, 25, 26, 27)
RAIL_PIN_DIST = 130.0
RAIL_PIN_SINK = 20.0
RAIL_PIN_CHAIN = (26, 27)  # also pin run sentinels with only pinned neighbours (rail_pins; ps2_maps.md 26.1, 27)
# Where a run follows a cliff top that is all sentinels, the highest genuine 8-neighbour is the cliff foot, and the
# cap pulls the pin hundreds below the fill (Ru Xu Kou (16500, 57500): pin 3,936 under a run based at 4,800, fill
# 4,437). Stock has one such case (S10 (21000, 33000)): its PC ground lies between the fill and the neighbour, far
# under the run. On RAIL_PIN_FILL maps the cap is max(highest genuine 8-neighbour, the unpinned harmonic fill), so a
# pin lowers the fill only where the run's base line is under it (ps2_maps.md 27).
RAIL_PIN_FILL = (24, 26)   # no effect on 23; 25 and 27 are installed without it
# On DECK_FILL maps the run points within RAIL_DECK_PAD of a converted walkway triangle are left out of the rail rules
# (_rail_pts). Rails on a deck stand on the deck, and pins under it would lift the ground through the deck floor or
# into the tunnels (Ru Xu Kou: pins of 5,700 under floors at 5,699; ps2_maps.md 27).
RAIL_DECK_PAD = 1000.0
# ... and the PC vertices within RAIL_DECK_KEEP of one keep their height without the rail rules (the fill around a pin
# still reaches under the deck through the sentinel component), as do the diagonals of the cells there.
RAIL_DECK_KEEP = 500.0
# A sentinel under a placed object floor (the Coll floor triangles of a non-kit part, stage_cells._placed_floor_tris,
# read from the objects-only layout, objects_dir) may be there because a structure stands on it. On
# RAIL_PIN_OPEN maps such a sentinel is not pinned when its pin would come within RAIL_PIN_SINK of the lowest of those
# floors (Ru Xu Kou (30000, 12000): a pin of 4,944 under a stair floor at 4,792 lifted the ground 600 through the
# stair; He Bei's ramp at (28000, 43500) the same). The low stone walls beside the fences (S20#23-30, tops 100-150
# over the pins) keep their pins. ps2_maps.md 27. On 25 and 27 no pin is under a floor.
RAIL_PIN_OPEN = (23, 24, 26)
_RAIL_FLOORS = {}
# PS2 cells a kit run crosses corner to corner (ps2_maps.md 26.1). The 2x bilinear upsample puts the PC vertex at the
# PS2 cell centre at the mean of all four corners, so where a run follows a cliff or bank edge diagonally the ground
# under the middle of each piece dips by half the drop across the edge (Jie Ting's summit: 100-250). On stock maps
# 10, 11 and 17, at the 226 such cells with |along-run mean - 4-corner mean| >= 30, the PC vertex is the mean of the
# two corners on the run to a median 22 (mean 25), against 78 (88) for the 4-corner mean, closer in 200 of 226; and
# all 452 PC cells the run crosses there take the diagonal along it. On RAIL_CROSS maps that centre vertex is set to
# the along-run mean (rail_cross_lift) and those PC cells take the diagonal along the run (rail_diagonals).
RAIL_CROSS = (23, 24, 26, 27)
RAIL_CROSS_CENTRE = 40.0   # cell centre within this of a run's top line
RAIL_CROSS_ON = 60.0       # ... the two corners on the run within this
RAIL_CROSS_OFF = 200.0     # ... and the two others farther than this from any run
_RAIL_PTS = {}


def _rail_pts(k):
    """Top-line points (x, top y, z) of the PS2 kit rail runs of map k (rail_check.ps2_runs), cached. On DECK_FILL
    maps without the points within RAIL_DECK_PAD of a walkway triangle (deck_tris)."""
    if k not in _RAIL_PTS:
        import rail_check
        pts = [p for _, run in rail_check.ps2_runs(k)[1] for p in run]
        if k in DECK_FILL and RAIL_DECK_PAD > 0:
            tris = deck_tris(k)
            pts = [p for p in pts if _tri_dist_xz(tris, p[0], p[2], RAIL_DECK_PAD) >= RAIL_DECK_PAD]
        _RAIL_PTS[k] = pts
    return _RAIL_PTS[k]


def _tri_dist_xz(tris, x, z, lim):
    """-> horizontal distance from (x, z) to the nearest of the triangles [(A, B, C, ny)], at most lim. A wall
    triangle (zero area in XZ) counts by its edges only."""
    def seg(ax, az, bx, bz):
        dx, dz = bx - ax, bz - az
        n = dx * dx + dz * dz
        t = 0.0 if n == 0 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / n))
        return math.hypot(x - ax - t * dx, z - az - t * dz)
    best = lim
    for A, B, C, _ny in tris:
        if (min(A[0], B[0], C[0]) - best > x or max(A[0], B[0], C[0]) + best < x or
                min(A[2], B[2], C[2]) - best > z or max(A[2], B[2], C[2]) + best < z):
            continue
        area = (B[0] - A[0]) * (C[2] - A[2]) - (C[0] - A[0]) * (B[2] - A[2])
        s = [(P[0] - x) * (Q[2] - z) - (Q[0] - x) * (P[2] - z) for P, Q in ((A, B), (B, C), (C, A))]
        if abs(area) > 1.0 and (min(s) >= 0 or max(s) <= 0):
            return 0.0
        best = min(best, seg(A[0], A[2], B[0], B[2]), seg(B[0], B[2], C[0], C[2]), seg(C[0], C[2], A[0], A[2]))
    return best


def _rail_floors(k):
    """Placed non-kit object floor triangles [(A, B, C)] of map k's object layout (objects_dir; RAIL_PIN_OPEN), cached."""
    if k not in _RAIL_FLOORS:
        import pc_stage
        import rail_check
        import stage_cells
        nn = k + 1
        od = objects_dir(k)
        donor = {}
        with open(os.path.join(od, 'manifest.tsv'), encoding='utf-8') as f:
            for line in f:
                c = line.rstrip('\n').split('\t')
                if c[0].isdigit() and c[1].startswith('S'):
                    donor[int(c[0])] = (int(c[1][1:]), int(c[2]))
        kit = rail_check.ps2_runs(k)[0]
        with open(os.path.join(od, 'S%02d-Opl2.bin' % nn), 'rb') as f:
            places = pc_stage.parse_opl2(f.read())['places']
        _RAIL_FLOORS[k] = [T for qi, _y, _t, T in stage_cells._placed_floor_tris(od, nn)
                           if donor.get(places[qi][9]) not in kit]
    return _RAIL_FLOORS[k]


def _floor_under(floors, x, z):
    """-> the lowest of the triangles `floors` at (x, z) (edges included), or None."""
    import stage_cells
    hs = [stage_cells._tri_y(T, x, z) for T in floors
          if min(p[0] for p in T) <= x <= max(p[0] for p in T) and min(p[2] for p in T) <= z <= max(p[2] for p in T)]
    hs = [h for h in hs if h is not None]
    return min(hs) if hs else None


def _rail_near(pts, x, z):
    """-> (distance, nearest run point) of the point (x, z); (1e9, None) without runs."""
    return min(((math.hypot(q[0] - x, q[2] - z), q) for q in pts if abs(q[0] - x) < RAIL_PIN_DIST and
                abs(q[2] - z) < RAIL_PIN_DIST), default=(1e9, None), key=lambda t: t[0])


def _rail_y(p, hmax):
    import rail_check
    return min(hmax, p[1] - rail_check.TOP - RAIL_PIN_SINK)


def rail_pins(k, nx, nz, ys, step=500.0, fill=None):
    """-> {PS2 vertex id: pinned y} for the sentinels of map k (PC-world PS2 grid, terrain.ps2_world) within
    RAIL_PIN_DIST of a PS2 kit rail run's top line (rail_check.ps2_runs) that have a genuine 8-neighbour.
    fill: the unpinned harmonic fill (fill_sentinels) on RAIL_PIN_FILL maps: the cap is never below it. The vertex
    set does not depend on fill."""
    pts = _rail_pts(k)
    pins = {}
    floors = _rail_floors(k) if k in RAIL_PIN_OPEN else []
    shut = set()   # sentinels whose pin would reach an object floor over them (RAIL_PIN_OPEN)

    def open_ground(j, y):
        f = _floor_under(floors, (j % nx) * step, (j // nx) * step) if floors else None
        if f is not None and y > f - RAIL_PIN_SINK:
            shut.add(j)
            return False
        return True
    for j, y in enumerate(ys):
        if y != 0.0:
            continue
        r, c = divmod(j, nx)
        d, p = _rail_near(pts, c * step, r * step)
        rim = [ys[rr * nx + cc] for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1)
               if 0 <= rr < nz and 0 <= cc < nx and ys[rr * nx + cc] != 0.0]
        if d < RAIL_PIN_DIST and rim:
            v = _rail_y(p, max(rim) if fill is None else max(max(rim), fill[j]))
            if open_ground(j, v):
                pins[j] = v
    if k in RAIL_PIN_CHAIN:
        # a run sentinel whose 8 neighbours are all sentinels takes the rule from its pinned neighbours, repeated
        # until nothing changes (Jie Ting (15500, 56500): a run's middle vertex inside a 3 x 3 sentinel block)
        while True:
            new = {}
            for j, y in enumerate(ys):
                if y != 0.0 or j in pins or j in shut:
                    continue
                r, c = divmod(j, nx)
                d, p = _rail_near(pts, c * step, r * step)
                rim = [pins[rr * nx + cc] for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1)
                       if 0 <= rr < nz and 0 <= cc < nx and rr * nx + cc in pins]
                if d < RAIL_PIN_DIST and rim:
                    v = _rail_y(p, max(rim) if fill is None else max(max(rim), fill[j]))
                    if open_ground(j, v):
                        new[j] = v
            if not new:
                break
            pins.update(new)
    return pins


def rail_vertices(k, px, pz, pins, reach=1):
    """-> {PC vertex id: nearest run point} for the PC vertices of map k within RAIL_PIN_DIST of a run and within
    `reach` PC vertices of a pinned PS2 vertex (pins: rail_pins). reach 1: the vertices whose 2x bilinear stencil
    holds the pin; reach 2: also the genuine vertices around them (the corners of every cell the pin reaches)."""
    pts = _rail_pts(k)
    W = 2 * (px - 1) + 1
    out = {}
    for j in pins:
        r, c = divmod(j, px)
        for R in range(2 * r - reach, 2 * r + reach + 1):
            for C in range(2 * c - reach, 2 * c + reach + 1):
                if 0 <= R <= 2 * (pz - 1) and 0 <= C < W and R * W + C not in out:
                    d, p = _rail_near(pts, C * 250.0, R * 250.0)
                    if d < RAIL_PIN_DIST:
                        out[R * W + C] = p
    return out


def rail_lift(k, px, pz, ys, out, pins):
    """Raise (never lower) the rail_vertices of the upsampled heights `out` to min(the highest PS2 corner of the
    stencil, the run's base line - RAIL_PIN_SINK); ys: the filled PS2 heights. In place. -> number raised"""
    W = 2 * (px - 1) + 1
    n = 0
    for v, p in rail_vertices(k, px, pz, pins).items():
        R, C = divmod(v, W)
        rr = (R // 2, min(R // 2 + 1, pz - 1)) if R % 2 else (R // 2,)
        cc = (C // 2, min(C // 2 + 1, px - 1)) if C % 2 else (C // 2,)
        y = _rail_y(p, max(ys[r * px + c] for r in rr for c in cc))
        if y > out[v]:
            out[v] = y
            n += 1
    return n


def rail_cross(k, px, pz, step=500.0):
    """-> {(c, r): True if the run crosses PS2 cell (c, r) along its (c, r)-(c+1, r+1) diagonal, False if along the
    other} for the PS2 cells of map k that a PS2 kit rail run crosses corner to corner (RAIL_CROSS_*)."""
    import rail_check
    pts = _rail_pts(k)
    grid = rail_check.Grid([(q, 0) for q in pts], cell=RAIL_CROSS_OFF)   # exact up to RAIL_CROSS_OFF

    def dist(x, z):
        return grid.near(x, z)[0]
    out = {}
    for c, r in sorted({(int(q[0] // step), int(q[2] // step)) for q in pts}):
        if not (0 <= c < px - 1 and 0 <= r < pz - 1) or dist((c + 0.5) * step, (r + 0.5) * step) > RAIL_CROSS_CENTRE:
            continue
        d = {(i, j): dist((c + i) * step, (r + j) * step) for i in (0, 1) for j in (0, 1)}
        for main, on, off in ((True, ((0, 0), (1, 1)), ((1, 0), (0, 1))), (False, ((1, 0), (0, 1)), ((0, 0), (1, 1)))):
            if all(d[p] < RAIL_CROSS_ON for p in on) and all(d[p] > RAIL_CROSS_OFF for p in off):
                out[(c, r)] = main
    return out


def rail_cross_lift(k, px, pz, ys, out):
    """Set the PC vertex at the centre of each rail_cross cell of map k to the mean of the cell's two PS2 corners on
    the run; ys: the filled PS2 heights, out: the upsampled PC heights (in place). -> (raised, lowered)"""
    W = 2 * (px - 1) + 1
    up = down = 0
    for (c, r), main in rail_cross(k, px, pz).items():
        a, b = ((c, r), (c + 1, r + 1)) if main else ((c + 1, r), (c, r + 1))
        y = (ys[a[1] * px + a[0]] + ys[b[1] * px + b[0]]) / 2
        v = (2 * r + 1) * W + 2 * c + 1
        if y > out[v]:
            up += 1
        elif y < out[v]:
            down += 1
        out[v] = y
    return up, down


def rail_diagonals(k, cx, cz, walk):
    """-> {cell id: True for the (c, r)-(c+1, r+1) diagonal, False for the default} for the cells of RAIL_PIN map k
    whose two corners on one diagonal are rail_vertices (reach 2) and on the other are not, where the PS2 walk code is 0 or 1.
    On RAIL_CROSS maps also the two PC cells on the run of each rail_cross cell (they override the first rule)."""
    import terrain
    px, pz, _, ys = terrain.ps2_world(k)
    rv = rail_vertices(k, px, pz, rail_pins(k, px, pz, ys), reach=2) if k in RAIL_PIN else {}
    W = cx + 1
    out = {}
    for v in rv:
        R, C = divmod(v, W)
        for r, c in ((R - 1, C - 1), (R - 1, C), (R, C - 1), (R, C)):
            if not (0 <= r < cz and 0 <= c < cx) or walk[r * cx + c] not in (0, 1):
                continue
            main = r * W + c in rv and (r + 1) * W + c + 1 in rv
            anti = r * W + c + 1 in rv and (r + 1) * W + c in rv
            if main != anti:
                out[r * cx + c] = main
    if k in RAIL_CROSS:
        for (c, r), main in rail_cross(k, px, pz).items():
            for C, R in (((2 * c, 2 * r), (2 * c + 1, 2 * r + 1)) if main else ((2 * c + 1, 2 * r), (2 * c, 2 * r + 1))):
                if 0 <= R < cz and 0 <= C < cx and walk[R * cx + C] in (0, 1):
                    out[R * cx + C] = main
    if k in DECK_FILL and RAIL_DECK_KEEP > 0 and out:
        tris = deck_tris(k)
        out = {i: m for i, m in out.items()
               if _tri_dist_xz(tris, (i % cx + 0.5) * 250.0, (i // cx + 0.5) * 250.0, RAIL_DECK_KEEP) >= RAIL_DECK_KEEP}
    return out


def zero_components(nx, nz, ys):
    """8-connected components of vertices with y == 0. -> [(vertex ids, rim vertex ids)]"""
    seen, out = set(), []
    for i, y in enumerate(ys):
        if y != 0 or i in seen:
            continue
        st, comp, rim = [i], [], set()
        seen.add(i)
        while st:
            j = st.pop()
            comp.append(j)
            r, c = divmod(j, nx)
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    if 0 <= rr < nz and 0 <= cc < nx:
                        q = rr * nx + cc
                        if ys[q] != 0:
                            rim.add(q)
                        elif q not in seen:
                            seen.add(q)
                            st.append(q)
        out.append((comp, sorted(rim)))
    return out


def fill_sentinels(nx, nz, ys, rim_min=SENTINEL_RIM_MIN, iters=300, breach=True, pins=None):
    """Replace the y == 0 sentinel vertices (zero components whose rim is entirely above rim_min) by a
    harmonic fill from the rim: onion-peel initialisation (mean of known 8-neighbours, layer by layer),
    then `iters` Gauss-Seidel sweeps of the 4-neighbour Laplace equation; then (breach=True) _breach() opens the
    pits that fill builds between two low areas. pins {vertex: y} (rail_pins): sentinels set to y first and held
    fixed, as genuine ground. -> (ys, stats)"""
    out = list(ys)
    todo, filled, kept = [], 0, 0
    for comp, rim in zero_components(nx, nz, ys):
        if rim and min(ys[q] for q in rim) > rim_min:
            todo.extend(comp)
            filled += 1
        else:
            kept += 1
    pinned = 0
    if pins:
        for j in todo:
            if j in pins:
                out[j] = pins[j]
                pinned += 1
        todo = [j for j in todo if j not in pins]
    known = [True] * len(ys)
    for j in todo:
        known[j] = False
    unk = sorted(todo)
    while unk:
        layer = []
        for j in unk:
            r, c = divmod(j, nx)
            acc = [out[rr * nx + cc] for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1)
                   if 0 <= rr < nz and 0 <= cc < nx and known[rr * nx + cc]]
            if acc:
                layer.append((j, sum(acc) / len(acc)))
        for j, v in layer:
            out[j] = v
            known[j] = True
        done = {j for j, _ in layer}
        unk = [j for j in unk if j not in done]
    _relax(nx, nz, out, todo, iters)
    carved = _breach(nx, nz, out, set(todo), iters) if breach else 0
    st = {'sentinel_verts': len(todo) + pinned, 'sentinel_comps': filled, 'zero_comps_kept': kept, 'carved': carved}
    if pins is not None:
        st['rail_pins'] = pinned
    return out, st


def _relax(nx, nz, out, free, iters):
    """Gauss-Seidel sweeps of the 4-neighbour Laplace equation over the vertices `free` (in place)."""
    cells = sorted(free)
    for _ in range(iters if cells else 0):
        for j in cells:
            r, c = divmod(j, nx)
            acc = [out[rr * nx + cc] for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                   if 0 <= rr < nz and 0 <= cc < nx]
            out[j] = sum(acc) / len(acc)


def _breach(nx, nz, out, filled, iters, depth_t=100.0, max_path=16, max_steps=32, rounds=20):
    """Open the closed pits the harmonic fill builds where a sentinel area separates two low areas (a channel
    under a bridge, a courtyard next to lower ground): the fill dams it. Stock does the opposite (He Fei, map 10:
    the PC keeps the channel low under the bridge band). For each local pit deeper than depth_t that touches a
    filled vertex, a 0-1 BFS from the pit bottom crosses filled vertices (cost 1) and genuine vertices no higher
    than the bottom (cost 0) to a genuine vertex outside the pit that is lower than the bottom, crossing at most
    max_path filled vertices in at most max_steps steps. The filled vertices on that path are lowered linearly from the bottom to the target and fixed; the
    rest of the fill is relaxed again. Genuine PS2 heights never change. In place. -> number of carved vertices"""
    import collections as _c
    free = set(filled)
    carved = 0
    for _ in range(rounds):
        done = False
        for d, j, reg in sorted(local_pits(nx, nz, out, depth_t), key=lambda t: -t[0]):
            near = {rr * nx + cc for q in reg for rr in (q // nx - 1, q // nx, q // nx + 1)
                    for cc in (q % nx - 1, q % nx, q % nx + 1) if 0 <= rr < nz and 0 <= cc < nx}
            if not near & filled:
                continue
            yb = out[j]
            dist, steps, prev, dq, tgt = {j: 0}, {j: 0}, {j: None}, _c.deque([j]), None
            while dq:
                q = dq.popleft()
                if q not in reg and q not in free and out[q] < yb - 1.0:
                    tgt = q
                    break
                if dist[q] >= max_path or steps[q] >= max_steps:
                    continue
                r, c = divmod(q, nx)
                for rr in (r - 1, r, r + 1):
                    for cc in (c - 1, c, c + 1):
                        n = rr * nx + cc
                        if not (0 <= rr < nz and 0 <= cc < nx) or n in dist:
                            continue
                        if n in free:
                            dist[n] = dist[q] + 1
                            dq.append(n)
                        elif out[n] <= yb + 1.0:
                            dist[n] = dist[q]
                            dq.appendleft(n)
                        else:
                            continue
                        prev[n] = q
                        steps[n] = steps[q] + 1
            if tgt is None:
                continue
            path = []
            q = tgt
            while q is not None:
                path.append(q)
                q = prev[q]
            path.reverse()
            for i, q in enumerate(path):
                if q in free:
                    out[q] = min(out[q], yb + (out[tgt] - yb) * i / (len(path) - 1))
                    free.discard(q)
                    carved += 1
            done = True
            break
        if not done:
            break
        _relax(nx, nz, out, free, iters)
    return carved


# ---------------------------------------------------------------- terrain under converted walkways (ps2_maps.md 22)
# Ru Xu Kou's three walkways (converted PS2 models: a deck at plateau height over a sunken road, with a tunnel for
# the road) stand on PS2 sentinel vertices: the PS2 has no ground there, the model's collision is the ground. The
# harmonic fill knows nothing of the model: it ramps the road up inside the tunnel (97: floor 4,250-4,600 under a
# 4,657 ceiling) and leaves ditches 400-650 deep beside and under the deck, and the engine only takes an object
# floor that is less than 90 above the unit (FUN_004b8420), so a unit in such a ditch walks under the deck.
# Rule, on the PC grid, from the placed Coll triangles of the converted collision-only parts (winding normal n):
#   tunnel  a vertex within DECK_TUNNEL_PAD of a ceiling triangle (n.y < -0.5) that has a floor above it. Filled
#           vertices there take the height of the nearest genuine tunnel vertex (the road), so the floor is flat
#           from wall to wall; genuine ones are kept.
#   solid   a vertex under a floor triangle (n.y >= DECK_FLOOR_NY), not tunnel, whose 8 neighbours are under a
#           floor too: raised to the floor - DECK_SINK (never lowered; genuine vertices too: under the deck the
#           PS2 ground is the cut the deck spans), so the ramp down to the rim and to the tunnel stays under the
#           deck. A filled vertex on the rim is raised as well, unless a wall or steep face of the model (n.y <
#           DECK_FLOOR_NY) that drops DECK_FACE_DROP below the floor passes within 200 of it: there the ground
#           outside is far below, and a raised rim would stick out of the wall.
#   rest    the filled vertices within DECK_MARGIN of the floors / ceilings are relaxed again (Laplace on the
#           PC grid) between the genuine ground and the new deck-flush / road-level vertices.
# Round 2 (DECK_APRON; ps2_maps.md 22.8). `rest` tilts the ground outside the model up to its walls (it relaxes the
# road against the deck-flush vertices): humps of 100-400 at the tunnel mouths and wall feet. Stock keeps the ground
# level up to the wall foot and steps it inside the wall (S08 ramparts). So, after `rest`, for the fill that touches
# the model (8-connected filled vertices within DECK_APRON):
#   apron   not under the model, with a slide-free cell at it (PS2 slop and walk codes both 0): harmonic between the
#           genuine ground and the tunnel floor, the vertices under the model and the slope vertices left out of
#           the stencil. Level road up to the walls; level plateau above a slide band. Where it comes out within
#           DECK_FACE_DROP of a deck-flush neighbour (plateau beside a deck), that neighbour joins the boundary.
#   skirt   under the model, not solid, not tunnel (a wall or steep face in front): the height of the nearest
#           vertex outside, capped under the face. The step to the deck-flush fill is one cell further in.
#   slope   not under the model, all four cells slide cells: relaxed last against all neighbours, one slope across
#           the slide band.
# The steep cells this leaves inside the model are slide cells (stage_cells.deck_slide_cells).
DECK_FILL = (26,)          # PS2 maps with the pass (S27); needs the map's Opl2 + Coll + converted.tsv (stage_layout)
DECK_OBJ_DIR = {}          # k -> folder with S##-Opl2.bin / S##-Coll.bin / converted.tsv (default: objects_dir(k))
# The object layout the terrain reads (RAIL_PIN_OPEN floors, DECK_FILL walkways) is stage_layout.py's objects-only
# build, extracted/port/stage_maps/objects/ps2_KK (stage_layout.py K --objects): placements, Coll, manifest.tsv and
# converted.tsv as the full layout writes them, without the water (stage_water reads this terrain) and with the
# rockslide boulders on a flat stand-in ground (they read this terrain too; they have no collision). Until
# 2026-12-21 the terrain read the full layout, stage_maps/ps2_KK, which is built from the terrain: a cycle that held
# on a machine with an earlier build and failed on a cold one (installer_pipeline.md). OBJ_MAPS: the maps that
# need it.
OBJ_MAPS = tuple(sorted(set(RAIL_PIN_OPEN) | set(DECK_FILL)))


def objects_dir(k):
    """-> the object-layout folder of map k the terrain reads (DECK_OBJ_DIR, else stage_maps/objects/ps2_KK). Fails
    when its Opl2 is missing: a terrain built without the objects would be wrong silently."""
    od = DECK_OBJ_DIR.get(k) or os.path.join(ROOT, 'extracted', 'port', 'stage_maps', 'objects', 'ps2_%02d' % k)
    if not os.path.exists(os.path.join(od, 'S%02d-Opl2.bin' % (k + 1))):
        raise SystemExit('sdf_compile: map %d needs its object layout in %s: run tools/stage/stage_layout.py %d --objects '
                         'first (build_all maps.sdf does)' % (k, od, k))
    return od
DECK_SINK = 20.0
DECK_FLOOR_NY = 0.3
DECK_TUNNEL_PAD = 250.0
DECK_MARGIN = 750.0
DECK_STEP = 62.5           # sample spacing (4 per cell)
DECK_FACE_DROP = 300.0
DECK_APRON = 0.0           # round 2: window of the apron pass around the model (0 = round 1: relax only). Round 2
                           # (3000, ps2_maps.md 22.8) was rolled back after the user test (22.9); the installed
                           # stage27.sdf is round 1, so 0 is the default (ps2_maps.md 27)
DECK_APRON_ITERS = 600
DECK_DEBUG = None          # a dict: receives the vertex classes of the last deck_terrain run


def _near_face(faces, x, z, ymax, r):
    """True when a triangle of `faces` that reaches below ymax passes within r (in XZ) of (x, z)."""
    for A, B, C, _ in faces:
        if min(A[1], B[1], C[1]) >= ymax:
            continue
        if (min(A[0], B[0], C[0]) - r > x or max(A[0], B[0], C[0]) + r < x or
                min(A[2], B[2], C[2]) - r > z or max(A[2], B[2], C[2]) + r < z):
            continue
        P = ((A[0], A[2]), (B[0], B[2]), (C[0], C[2]))
        d = [(P[b][0] - P[a][0]) * (z - P[a][1]) - (P[b][1] - P[a][1]) * (x - P[a][0]) for a, b in ((0, 1), (1, 2), (2, 0))]
        if all(v >= 0 for v in d) or all(v <= 0 for v in d):
            return True
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ex, ez = P[b][0] - P[a][0], P[b][1] - P[a][1]
            ll = ex * ex + ez * ez
            t = 0.0 if ll < 1e-9 else min(1.0, max(0.0, ((x - P[a][0]) * ex + (z - P[a][1]) * ez) / ll))
            if math.hypot(x - P[a][0] - t * ex, z - P[a][1] - t * ez) <= r:
                return True
    return False


def deck_tris(k, obj_dir=None):
    """-> [(A, B, C, ny)] world triangles of the converted (converted.tsv) collision-only tri-mesh parts of PS2 map
    k: sec4 H none, C present, type row +0x14 == 2 (FUN_004b8420's triangle floors)."""
    import pc_stage
    import stage_cells
    nn = k + 1
    od = obj_dir or objects_dir(k)
    tsv = os.path.join(od, 'converted.tsv')
    if not os.path.exists(tsv):
        if k in DECK_FILL:
            raise SystemExit('sdf_compile: %s is missing: map %d\'s walkways come from it' % (tsv, k))
        return []
    conv = set()
    with open(tsv) as f:
        for line in f:
            c = line.split('\t')
            if c[0].isdigit():
                conv.add(int(c[0]))
    rd = lambda n: open(os.path.join(od, 'S%02d-%s' % (nn, n)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    ents = pc_stage.colk_split(rd('Coll.bin'))
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    out = []
    for q in opl['places']:
        if q[9] not in conv:
            continue
        R = stage_cells._rot_y(q[5])
        for part, sc, rot, pp in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            h, _m, _l, c, t = pc_stage.sec4_lods(opl['sec4'][part])
            if h >= 0 or c < 0 or struct.unpack_from('<i', s5, o + 4 + 100 * t + 0x14)[0] != 2:
                continue
            Rp = stage_cells._rot_y(rot[1])

            def xf(x, y, z, Rp=Rp, sc=sc, pp=pp, R=R, q=q):
                x, y, z = Rp(x * sc[0], y * sc[1], z * sc[2])
                x, y, z = R(x + pp[0], y + pp[1], z + pp[2])
                return x + q[0], y + q[1], z + q[2]
            for A, B, C in stage_cells._colk_world_tris(ents[c], xf):
                ux, uy, uz = B[0] - A[0], B[1] - A[1], B[2] - A[2]
                vx, vy, vz = C[0] - A[0], C[1] - A[1], C[2] - A[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                ln = math.sqrt(nx * nx + ny * ny + nz * nz)
                if ln > 1e-6:
                    out.append((A, B, C, ny / ln))
    return out


def deck_samples(tris, cx, cz):
    """-> (floor, ceil, n): dicts (i, j) -> height on the DECK_STEP sample grid (sample (i, j) = world
    (i, j) * DECK_STEP): the highest floor triangle (n.y >= DECK_FLOOR_NY) and the lowest ceiling triangle
    (n.y < -0.5) over each sample; n = samples per PC vertex step."""
    import stage_cells
    n = int(round(250.0 / DECK_STEP))
    floor, ceil = {}, {}
    for A, B, C, ny in tris:
        if -0.5 <= ny < DECK_FLOOR_NY:
            continue
        i0 = max(0, int(math.ceil(min(A[0], B[0], C[0]) / DECK_STEP)))
        i1 = min(cx * n, int(math.floor(max(A[0], B[0], C[0]) / DECK_STEP)))
        j0 = max(0, int(math.ceil(min(A[2], B[2], C[2]) / DECK_STEP)))
        j1 = min(cz * n, int(math.floor(max(A[2], B[2], C[2]) / DECK_STEP)))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                h = stage_cells._tri_y((A, B, C), i * DECK_STEP, j * DECK_STEP)
                if h is None:
                    continue
                if ny > 0:
                    if h > floor.get((i, j), -1e30):
                        floor[(i, j)] = h
                elif h < ceil.get((i, j), 1e30):
                    ceil[(i, j)] = h
    return floor, ceil, n


def deck_terrain(k, cx, cz, out, infl, obj_dir=None):
    """The walkway pass (see above), in place on the PC vertex heights `out` ((cx + 1) x (cz + 1), rows = +z).
    infl: the vertices that came from the sentinel fill. -> stats"""
    st = {'deck_tris': 0, 'deck_solid': 0, 'deck_solid_genuine': 0, 'deck_tunnel': 0, 'deck_relaxed': 0,
          'deck_max_raise': 0.0, 'deck_max_lower': 0.0}
    import stage_cells
    tris = deck_tris(k, obj_dir)
    st['deck_tris'] = len(tris)
    if not tris:
        return st
    W = cx + 1
    floor, ceil, n = deck_samples(tris, cx, cz)
    pad = int(round(DECK_TUNNEL_PAD / DECK_STEP))
    # tunnel samples: a ceiling with a floor above it
    core = set()     # vertices right under a tunnel ceiling
    ring = set()     # vertices within DECK_TUNNEL_PAD of one
    for (i, j), hc in ceil.items():
        if floor.get((i, j), -1e30) <= hc:
            continue
        if i % n == 0 and j % n == 0:
            core.add((i // n, j // n))
        for vj in range(max(0, -(-(j - pad) // n)), min(cz, (j + pad) // n) + 1):
            for vi in range(max(0, -(-(i - pad) // n)), min(cx, (i + pad) // n) + 1):
                ring.add((vi, vj))
    vfloor = {(i // n, j // n): h for (i, j), h in floor.items() if i % n == 0 and j % n == 0}
    faces = [t for t in tris if -0.5 <= t[3] < DECK_FLOOR_NY]   # walls and steep faces
    solid = {}
    for (vi, vj), h in vfloor.items():
        if (vi, vj) in ring:
            continue
        if all((vi + di, vj + dj) in vfloor for dj in (-1, 0, 1) for di in (-1, 0, 1)) or (
                infl[vj * W + vi] and not _near_face(faces, vi * 250.0, vj * 250.0, h - DECK_FACE_DROP, 200.0)):
            solid[(vi, vj)] = h - DECK_SINK
    before = list(out)
    # tunnel floor: nearest genuine tunnel vertex, through the tunnel vertices
    seeds = [v for v in core if not infl[v[1] * W + v[0]]]
    val = {v: out[v[1] * W + v[0]] for v in seeds}
    fr = list(seeds)
    while fr:
        nf = []
        for vi, vj in fr:
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    u = (vi + di, vj + dj)
                    if u in ring and u not in val and infl[u[1] * W + u[0]]:
                        val[u] = val[(vi, vj)]
                        nf.append(u)
        fr = nf
    fixed = set()
    for (vi, vj), h in val.items():
        j = vj * W + vi
        if infl[j]:
            out[j] = h
            fixed.add(j)
            st['deck_tunnel'] += 1
    tunnel = set(fixed)                    # the tunnel floor (road height)
    for (vi, vj), h in solid.items():
        j = vj * W + vi
        if h > out[j]:
            out[j] = h
            st['deck_solid'] += 1
            st['deck_solid_genuine'] += not infl[j]
        fixed.add(j)
    # the filled vertices around the model (round 2, see the header): apron, skirt, rest
    near = set()   # vertices under a floor / ceiling sample
    for (i, j) in list(floor) + list(ceil):
        if i % n == 0 and j % n == 0:
            near.add((i // n, j // n))

    def grow(m):
        g = set()
        for vi, vj in near:
            for dj in range(-m, m + 1):
                for di in range(-m, m + 1):
                    if 0 < vi + di < cx and 0 < vj + dj < cz:
                        g.add((vi + di, vj + dj))
        return g
    # relax the rest of the fill inside the window (round 1)
    grown = grow(int(round(DECK_MARGIN / 250.0)))
    free = sorted(vj * W + vi for vi, vj in grown
                  if 0 < vi < cx and 0 < vj < cz and infl[vj * W + vi] and vj * W + vi not in fixed)
    _relax(W, cz + 1, out, free, 300)
    st['deck_relaxed'] = len(free)
    nz = cz + 1
    if DECK_APRON:
        cover = {vj * W + vi for vi, vj in near}
        solid_j = {vj * W + vi for vi, vj in solid}
        win = grow(int(round(DECK_APRON / 250.0)))
        # only the fill that touches the model (8-connected through filled vertices): other sentinel areas in
        # the window (gates, buildings) keep the first fill
        zone = {vj * W + vi for vi, vj in win if infl[vj * W + vi]}
        touch = set(q for q in zone if q in cover or q in tunnel)
        fr = list(touch)
        while fr:
            q = fr.pop()
            r, c = divmod(q, W)
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    u = rr * W + cc
                    if u in zone and u not in touch:
                        touch.add(u)
                        fr.append(u)
        # slide cells (PS2 slop, walk codes): a filled vertex with a slide-free cell at it is apron (level ground
        # up to the model); one inside the slide cells is slope (relaxed last, against all its neighbours)
        _, _, sl = stage_cells.ps2_slop(k)
        _, _, ne, _ = stage_cells.ps2_walk(k)

        def open_cell(q):
            r, c = divmod(q, W)
            return any(0 <= rr < cz and 0 <= cc < cx and not sl[rr * cx + cc] and not ne[rr * cx + cc]
                       for rr in (r - 1, r) for cc in (c - 1, c))
        apron = sorted(q for q in touch if q not in cover and q not in tunnel and open_cell(q))
        slope = {q for q in touch if q not in cover and q not in tunnel and not open_cell(q)}
        # harmonic over the apron; the vertices under the model are left out of the stencil (the model is a
        # mirror, not a 5,680 boundary), the tunnel floor and the genuine ground outside are the boundary
        skip = (cover - tunnel) | slope
        nb = {}
        for j in apron:
            r, c = divmod(j, W)
            nb[j] = [q for q in ((r - 1) * W + c, (r + 1) * W + c, j - 1, j + 1)
                     if 0 <= q < len(out) and q not in skip and (q % W - c) in (-1, 0, 1)]
        for _ in range(DECK_APRON_ITERS):
            for j in apron:
                if nb[j]:
                    out[j] = sum(out[q] for q in nb[j]) / len(nb[j])
        # where the apron comes out near deck level (the plateau beside a deck, not the road under it), the
        # deck-flush vertices next to it join the boundary, so the ground meets the deck rim instead of
        # passing DECK_SINK + 60-150 under it
        join = set()
        for j in apron:
            r, c = divmod(j, W)
            for q in ((r - 1) * W + c, (r + 1) * W + c, j - 1, j + 1):
                if q in solid_j and abs(out[q] - out[j]) <= DECK_FACE_DROP:
                    join.add(q)
        if join:
            for j in apron:
                r, c = divmod(j, W)
                nb[j] = [q for q in ((r - 1) * W + c, (r + 1) * W + c, j - 1, j + 1)
                         if 0 <= q < len(out) and (q not in skip or q in join) and (q % W - c) in (-1, 0, 1)]
            for _ in range(DECK_APRON_ITERS):
                for j in apron:
                    if nb[j]:
                        out[j] = sum(out[q] for q in nb[j]) / len(nb[j])
        st['deck_join'] = len(join)
        st['deck_apron'] = len(apron)
        st['deck_slope'] = len(slope)
        # skirt: under a face, not solid, not tunnel (a wall or a steep face stands in front): the height of the
        # nearest vertex outside the model, capped under the face
        skirt = {q for q in zone if q in cover and q not in tunnel and q not in solid_j}
        fr = []
        got = {}
        for j in skirt:
            r, c = divmod(j, W)
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    q = rr * W + cc
                    if 0 <= rr < nz and 0 <= cc < W and q not in cover and q not in slope and q not in got:
                        got[q] = out[q]
                        fr.append(q)
        while fr:
            nf = []
            for q in fr:
                r, c = divmod(q, W)
                for rr in (r - 1, r, r + 1):
                    for cc in (c - 1, c, c + 1):
                        u = rr * W + cc
                        if u in skirt and u not in got:
                            got[u] = got[q]
                            nf.append(u)
            fr = nf
        for j in skirt:
            if j in got:
                h = got[j]
                f = vfloor.get((j % W, j // W))
                if f is not None:
                    h = min(h, f - DECK_SINK)
                out[j] = h
                st['deck_skirt'] = st.get('deck_skirt', 0) + 1
        # the slide-cell vertices: one slope between the apron above and below them and the model
        _relax(W, nz, out, slope, 300)
        if DECK_DEBUG is not None:
            DECK_DEBUG.update(cover=cover, tunnel=tunnel, solid=solid_j, apron=set(apron), slope=slope, skirt=skirt,
                              got=set(got))
    d = [b - a for a, b in zip(before, out)]
    st['deck_max_raise'], st['deck_max_lower'] = max(d), -min(d)
    st['deck_changed'] = sum(1 for v in d if abs(v) > 0.5)
    return st


def ps2_heightfield(k, smooth=False, fill=True, stats=None, rails=True):
    """PS2 part 0 of map k, flipped to PC space, sentinels filled (fill_sentinels) and upsampled 2x
    (bilinear). -> (cx, cz, [y world]); `stats` (a dict) receives the fill counts. rails=False: without the
    RAIL_PIN / RAIL_CROSS rules."""
    import terrain
    px, pz, _, ys = terrain.ps2_world(k)
    zs = ys
    pins = None
    if fill and rails and k in RAIL_PIN:
        pins = rail_pins(k, px, pz, ys, fill=fill_sentinels(px, pz, ys)[0] if k in RAIL_PIN_FILL else None)
    if fill:
        ys, st = fill_sentinels(px, pz, ys, pins=pins)
        if stats is not None:
            stats.update(st)
    cx, cz = (px - 1) * 2, (pz - 1) * 2
    W = cx + 1
    out = [0.0] * (W * (cz + 1))
    for R in range(cz + 1):
        r0, fr = R // 2, (R % 2) * 0.5
        r1 = min(r0 + 1, pz - 1)
        for C in range(W):
            c0, fc = C // 2, (C % 2) * 0.5
            c1 = min(c0 + 1, px - 1)
            out[R * W + C] = ((ys[r0 * px + c0] * (1 - fc) + ys[r0 * px + c1] * fc) * (1 - fr) +
                              (ys[r1 * px + c0] * (1 - fc) + ys[r1 * px + c1] * fc) * fr)
    if fill and rails and k in RAIL_CROSS:   # before rail_lift, which only raises
        up, down = rail_cross_lift(k, px, pz, ys, out)
        if stats is not None:
            stats['rail_cross_up'], stats['rail_cross_down'] = up, down
    if pins:
        n = rail_lift(k, px, pz, ys, out, pins)
        if stats is not None:
            stats['rail_lift'] = n
    if fill and k in DECK_FILL:
        infl = [False] * len(out)   # PC vertices whose bilinear stencil holds a filled PS2 vertex
        for R in range(cz + 1):
            r0 = R // 2
            rr = (r0, min(r0 + 1, pz - 1)) if R % 2 else (r0,)
            for C in range(W):
                c0 = C // 2
                cc = (c0, min(c0 + 1, px - 1)) if C % 2 else (c0,)
                infl[R * W + C] = any(zs[r * px + c] == 0.0 and ys[r * px + c] != 0.0 for r in rr for c in cc)
        st = deck_terrain(k, cx, cz, out, infl)
        if stats is not None:
            stats.update(st)
        if rails and (k in RAIL_PIN or k in RAIL_CROSS) and RAIL_DECK_KEEP > 0:
            base = ps2_heightfield(k, False, fill, None, rails=False)[2]
            tris = deck_tris(k)
            kept = 0
            for v in range(len(out)):
                if out[v] != base[v] and _tri_dist_xz(tris, (v % W) * 250.0, (v // W) * 250.0,
                                                      RAIL_DECK_KEEP) < RAIL_DECK_KEEP:
                    out[v] = base[v]
                    kept += 1
            if stats is not None:
                stats['rail_deck_kept'] = kept
    if smooth:
        sm = list(out)
        for R in range(cz + 1):
            for C in range(W):
                acc = wsum = 0.0
                for dr, wr in ((-1, 1), (0, 2), (1, 1)):
                    for dc, wc in ((-1, 1), (0, 2), (1, 1)):
                        rr, cc = R + dr, C + dc
                        if 0 <= rr <= cz and 0 <= cc <= cx:
                            acc += out[rr * W + cc] * wr * wc
                            wsum += wr * wc
                sm[R * W + C] = acc / wsum
        out = sm
    return cx, cz, out


def ps2_rgba(k, cx, cz):
    import terrain
    p = terrain.ps2_part0(k)
    pw, ph = p['cx'] + 1, p['cz'] + 1
    W = cx + 1
    out = []
    for R in range(cz + 1):
        for C in range(W):
            # bilinear in PS2 space (rows flipped)
            fr, fc = (ph - 1) - R / 2.0, C / 2.0
            r0, c0 = int(math.floor(fr)), int(math.floor(fc))
            r1, c1 = min(r0 + 1, ph - 1), min(c0 + 1, pw - 1)
            tr, tc = fr - r0, fc - c0
            px = []
            for ch in range(3):
                v = ((p['recs'][r0 * pw + c0][2][ch] * (1 - tc) + p['recs'][r0 * pw + c1][2][ch] * tc) * (1 - tr) +
                     (p['recs'][r1 * pw + c0][2][ch] * (1 - tc) + p['recs'][r1 * pw + c1][2][ch] * tc) * tr)
                a, b = RGBA_FIT[ch]
                px.append(max(0, min(255, int(round(a * v + b)))))
            out.append(bytes(px + [255]))
    return out


def resample_layers(donor, cx, cz, pv):
    """Donor SDFC layer bits (bits 0-11 only) and SDFT at the same absolute cell / patch position.

    The layer blend maps live in the donor's stageNN.g1t (layer L = blend map L // 3, channel L % 3,
    2 texels per cell from texel (0, 0), no row flip; see the doc). A cell's layer bits must agree with
    those blend maps, so they are cropped, not rescaled: the new map must fit inside the donor (all five
    default donors do; outside it the nearest edge cell is used). Every new cell is solid with the
    default diagonal (0x4000 | bits). Donor cells without layer bits would take the bits of the
    nearest cell that has some (no stock donor has such cells: its hole cells keep their layer bits, and
    the donor blend maps have weight there)."""
    dcx, dcz = donor.cx, donor.cz
    bits = [v & 0xfff for v in donor.cells]
    filled = list(bits)
    if any(b == 0 for b in bits):
        frontier = [i for i, b in enumerate(bits) if b]
        seen = set(frontier)
        while frontier:
            nxt = []
            for i in frontier:
                r, c = divmod(i, dcx)
                for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if 0 <= rr < dcz and 0 <= cc < dcx:
                        j = rr * dcx + cc
                        if j not in seen:
                            seen.add(j)
                            filled[j] = filled[i]
                            nxt.append(j)
            frontier = nxt
    cells = []
    stats = collections.Counter()
    for r in range(cz):
        dr = min(dcz - 1, r)
        for c in range(cx):
            dc = min(dcx - 1, c)
            j = dr * dcx + dc
            stats['outside donor'] += (r >= dcz or c >= dcx)
            stats['donor hole cells made solid'] += not donor.cells[j] & sdf.SOLID
            stats['donor cells without layer bits (filled)'] += bits[j] == 0
            cells.append(sdf.SOLID | filled[j])
    npx, npz = cx // (pv - 1), cz // (pv - 1)
    pl = []
    for pz in range(npz):
        for px in range(npx):
            cnt = collections.Counter()
            for r in range(pz * (pv - 1), (pz + 1) * (pv - 1)):
                for c in range(px * (pv - 1), (px + 1) * (pv - 1)):
                    v = cells[r * cx + c]
                    for i in range(12):
                        if v >> i & 1:
                            cnt[i] += 1
            dp = min(donor.npz - 1, pz) * donor.npx + min(donor.npx - 1, px)
            first = list(donor.patch_layers[dp])
            # layers the donor patch does not draw: keep them out unless hole filling brought them in
            dcnt = collections.Counter()
            for r in range(pz * (pv - 1), (pz + 1) * (pv - 1)):
                for c in range(px * (pv - 1), (px + 1) * (pv - 1)):
                    v = bits[min(dcz - 1, r) * dcx + min(dcx - 1, c)]
                    for i in range(12):
                        if v >> i & 1:
                            dcnt[i] += 1
            rest = sorted((i for i in cnt if i not in first and not dcnt[i]), key=lambda i: (-cnt[i], i))
            if rest:
                stats['patches with extra layers from hole filling'] += 1
            pl.append(tuple(first + rest))
    return cells, pl, stats


def cmd_ps2(k, donor_nn=None, smooth=False, obj=False, quiet=False, paint=True):
    nn, dflt = NEW_MAPS[k] if k in NEW_MAPS else (k + 1, None)
    donor_nn = dflt if donor_nn is None else donor_nn
    donor = sdf.load(sdf.stock_path(donor_nn))
    fst = {}
    cx, cz, ys = ps2_heightfield(k, smooth, stats=fst)
    water_carved = 0
    if k in NEW_MAPS:  # water beds: carved by stage_wet.NEW_CARVE[k] (0 = PS2 shallow water; ps2_maps.md §13, §16)
        import stage_wet
        water_carved = stage_wet.carve(stage_wet.bodies(k, ys, cx, cz), ys, k)
    if cx % (donor.pv - 1) or cz % (donor.pv - 1):
        raise SystemExit('grid %dx%d is not a multiple of %d' % (cx, cz, donor.pv - 1))
    neg = sum(1 for v in ys if v < 0)
    ymax = max(ys)
    hscale = ymax / 4095.0
    hscale = struct.unpack('<f', struct.pack('<f', hscale))[0]
    heights = [min(4095, max(0, int(round(v / hscale)))) for v in ys]
    q_err = max(abs(h * hscale - max(v, 0)) for h, v in zip(heights, ys))
    cells, pl, lstats = resample_layers(donor, cx, cz, donor.pv)
    painted = None
    if paint and k in NEW_MAPS:  # the donor's layers, painted after the PS2 ground (ground_paint, ps2_maps.md §13)
        import ground_paint
        painted = ground_paint.paint(k, donor_nn, cx, cz, donor.pv, ps2_rgba(k, cx, cz))
        cells = [sdf.SOLID | b for b in painted['cells_bits']]
        pl = painted['patch_layers']
    # Cell diagonals from the PS2 walk codes: on the 23 stock maps, NoEnter codes 2/3 (split on lx = lz) carry
    # SDFC 0x2000 in 4,875 of 4,892 cells and codes 4/5 never do. Codes 0/1 keep the default diagonal.
    import stage_cells
    ww, wh, walk, _ = stage_cells.ps2_walk(k)
    assert (ww, wh) == (cx, cz), ((ww, wh), (cx, cz))
    diag = 0
    for i, code in enumerate(walk):
        if code in (2, 3):
            cells[i] = (cells[i] & ~0x3000) | sdf.DIAG
            diag += 1
        elif code in (4, 5):
            cells[i] &= ~0x3000
    rail_diag = 0
    if k in RAIL_PIN or k in RAIL_CROSS:   # the cells a pinned rail run crosses corner to corner take the diagonal along it
        for i, main in rail_diagonals(k, cx, cz, walk).items():
            v = (cells[i] & ~0x3000) | (sdf.DIAG if main else 0)
            if v != cells[i]:
                cells[i] = v
                rail_diag += 1
        fst['rail_diag'] = rail_diag
    rgba = ps2_rgba(k, cx, cz)
    s = compile_sdf(donor, cx, cz, heights, hscale, cells, pl, rgba)
    data = sdf.write(s)
    back = sdf.parse(data)
    assert sdf.write(back) == data
    errs = sdf.check(back, strict_cover=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, 'stage%02d.sdf' % nn)
    with open(path, 'wb') as f:
        f.write(data)
    for name, blob in (('stage%02d.g1t' % nn, painted and painted['g1t']), ('stage%02dlow.g1t' % nn, painted and painted['low'])):
        gp = os.path.join(OUT_DIR, name)      # stage_logic.py copies these, else the donor's pair
        if blob:
            with open(gp, 'wb') as f:
                f.write(blob)
        elif os.path.exists(gp):
            os.remove(gp)
    cover_ok = not (set((r, c, kk) for r in range(cz) for c in range(cx) for kk in range(4)) - set(surface_samples(back, 0)))
    row = dict(nn=nn, k=k, donor=donor_nn, cells='%dx%d' % (cx, cz), patches=back.npx * back.npz, hscale=hscale,
               ymax=ymax, neg=neg, qerr=q_err, size=len(data), check='ok' if not errs else '; '.join(errs[:3]),
               cover='full' if cover_ok else 'GAPS', layers_per_patch='%d-%d' % (min(map(len, pl)), max(map(len, pl))),
               holes_solid=lstats['donor hole cells made solid'], filled=lstats['donor cells without layer bits (filled)'],
               outside=lstats['outside donor'],
               extra=lstats['patches with extra layers from hole filling'], diag=diag,
               sentinels=fst['sentinel_verts'], zero_kept=fst['zero_comps_kept'], carved=fst['carved'],
               water_carved=water_carved)
    hs = hole_scan(back, walk)
    row.update(pits=len(hs['pits']), walk_pits=hs['walk_pits'], walk_pit_cells=hs['walk_pit_cells'])
    row.update({n: fst[n] for n in ('rail_lift', 'rail_diag', 'rail_cross_up', 'rail_cross_down', 'rail_deck_kept')
                if n in fst})
    if not quiet:
        print('PS2 %d -> %s: %s' % (k, path, row))
    if obj:
        import terrain
        op = os.path.join(OUT_DIR, 'stage%02d_terrain.obj' % nn)
        terrain.write_obj(op, cx + 1, cz + 1, back.L['cell'], [h * hscale for h in heights], 2, 'stage%02d' % nn)
    return row


def default_jobs():
    """Worker processes: DW6_JOBS, else one per CPU thread but one."""
    return int(os.environ.get('DW6_JOBS') or 0) or max(1, (os.cpu_count() or 2) - 1)


def _new_one(k, smooth, obj):
    """One map of `new` in a worker process: -> (row, what cmd_ps2 printed)."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        row = cmd_ps2(k, None, smooth, obj)
    return row, buf.getvalue()


def new_rows(ks, smooth, obj, jobs):
    """cmd_ps2 over the maps ks, in up to `jobs` processes. Each map is built in a fresh process of its own (the
    maps share no output file; module caches are per map) and the rows and printout come back in ks order, so the
    files and manifest.tsv are the serial build's whatever order the workers finish in."""
    jobs = min(jobs, len(ks))
    if jobs <= 1:
        return [cmd_ps2(k, None, smooth, obj) for k in ks]
    import concurrent.futures
    with concurrent.futures.ProcessPoolExecutor(jobs, max_tasks_per_child=1) as ex:
        futs = [ex.submit(_new_one, k, smooth, obj) for k in ks]
        rows = []
        for f in futs:
            row, text = f.result()
            sys.stdout.write(text)
            sys.stdout.flush()
            rows.append(row)
    return rows


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == 'stock':
        out = a[a.index('--out') + 1] if '--out' in a else None
        if a[1] == 'all':
            for p in sdf.stock_files():
                base = os.path.basename(p)
                cmd_stock(int(base[5:7]), 'far' in base, '--keep-normals' in a)
        else:
            cmd_stock(int(a[1]), '--far' in a, '--keep-normals' in a, out)
    elif cmd == 'ps2':
        donor = int(a[a.index('--donor') + 1]) if '--donor' in a else None
        cmd_ps2(int(a[1]), donor, '--smooth' in a, '--obj' in a)
    elif cmd == 'holes':
        cmd_holes([x for x in a[1:] if not x.startswith('--')])
    elif cmd == 'new':
        jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else default_jobs()
        rows = new_rows(sorted(NEW_MAPS), '--smooth' in a, '--obj' in a, jobs)
        cols = ['nn', 'k', 'donor', 'cells', 'patches', 'hscale', 'ymax', 'neg', 'qerr', 'layers_per_patch', 'holes_solid', 'filled',
                'outside', 'extra', 'diag', 'sentinels', 'zero_kept', 'carved', 'water_carved', 'pits', 'walk_pits',
                'walk_pit_cells', 'size', 'check', 'cover']
        with open(os.path.join(OUT_DIR, 'manifest.tsv'), 'w', newline='\n') as f:
            f.write('\t'.join(cols) + '\n')
            for r in rows:
                f.write('\t'.join(str(r[c]) for c in cols) + '\n')
        print('wrote', os.path.join(OUT_DIR, 'manifest.tsv'))


if __name__ == '__main__':
    main()
