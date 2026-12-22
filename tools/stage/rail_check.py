"""Static check of the rail / fence kit pieces on maps 24-28 (PS2 23-27) against the PS2 rail runs (stdlib only).

    python rail_check.py K [--opl FILE] [--manifest TSV] [--sdf FILE] [--list N]

K is the PS2 index (23-27). Defaults: the installed DW6 PC/mods/ps2/stage/obj/S##-Opl2.bin and ground/stage##.sdf; the
manifest (new model id -> donor stage / model) is taken from the Opl2's folder, else stage_maps/collision_fix2/ps2_KK,
else stage_maps/ps2_KK. Nothing is written.

What is measured (docs/re/ps2_maps.md 24). The kit models are the PC pieces stage_layout.rail_chain chains on the map;
every PC placement of one of them is a piece, and every single-member PS2 group placed with one is a PS2 run. Each
mesh is reduced to its top line: the highest vertex per 50 units along the piece (straight or 45-degree diagonal),
with bins that hold only post feet or bar undersides dropped. Per piece:
    off    largest horizontal distance from a point of the piece's top line to the nearest PS2 top-line point (> 60)
    dy     largest |PC top - PS2 top| at those points (> 40)
    float  base line (top - 54) above the surface at the piece's ends, beyond what the PS2 run floats there (> 40)
    bury   base line below the surface at the ends, beyond what the PS2 run is buried there (> 60)
    bury_abs  base line below the surface at the ends, whatever the PS2 does (> 60)
    air    base line above the surface at any top-line point, whatever the PS2 does (> 120). `float` cannot see a run
           that floats over filled sentinel ground: the PS2 run floats over the same fill (ps2_maps.md 24.8)
The surface is the SDF, raised to the converted walkway floors on sdf_compile.DECK_FILL maps. Per map: joints (two
piece ends within 60) whose tops differ by > 30 / > 60, the same for the PS2 runs' own run-to-run joints, and PS2
top-line points with no PC piece within 60 (gaps).
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairing as PR  # noqa: E402
import pc_stage  # noqa: E402
import sdf as SDF  # noqa: E402
import stage_layout as SL  # noqa: E402

LIVE = os.path.join(PR.ROOT, 'DW6 PC', 'mods', 'ps2', 'stage')
BIN = 50.0
TOP = 54.0          # top of the flat kit pieces above their pivot (S10#38: y -101..54)
OFF, DY, FLOAT, BURY, JOINT = 60.0, 40.0, 40.0, 60.0, 30.0
AIR = 120.0         # base line above the surface anywhere along the piece (on plateau the runs sit 52-73 over it)


def g1m_verts(g):
    """All vertex positions of one G1M (first 12 bytes of every vertex of every buffer)."""
    out = []
    c = struct.unpack_from('<I', g, 12)[0]
    while c + 12 <= len(g):
        csz = struct.unpack_from('<I', g, c + 8)[0]
        if g[c:c + 4] == b'GM1G':
            s = c + 0x30
            for _ in range(struct.unpack_from('<I', g, c + 0x2C)[0]):
                t, ss = struct.unpack_from('<II', g, s)
                if t == 0x10004:
                    q = s + 12
                    for _ in range(struct.unpack_from('<I', g, s + 8)[0]):
                        _, stride, cnt = struct.unpack_from('<3I', g, q)
                        out += [struct.unpack_from('<3f', g, q + 12 + stride * v) for v in range(cnt)]
                        q += 12 + stride * cnt
                s += ss
        c += csz
    return out


def pc_model_verts(st, a):
    """Model-frame vertices of PC model a of stage st (highest LOD present per part, part yaw + offset applied)."""
    out = []
    for part, lods, pos, ry in st.model_parts(a):
        vs = next((g1m_verts(st.pack(t)[i]) for t, i in zip('HML', lods) if i >= 0), [])
        c, s = math.cos(ry), math.sin(ry)
        out += [(pos[0] + x * c + z * s, pos[1] + y, pos[2] - x * s + z * c) for x, y, z in vs]
    return out


def profile(vs):
    """-> (dir, normal, lateral, [(t, top y)]) of one straight or diagonal rail piece in its local frame."""
    xs, zs = [v[0] for v in vs], [v[2] for v in vs]
    dx, dz = max(xs) - min(xs), max(zs) - min(zs)
    if dz > 3 * dx:
        d = (0.0, 1.0)
    elif dx > 3 * dz:
        d = (1.0, 0.0)
    else:
        mx, mz = sum(xs) / len(xs), sum(zs) / len(zs)
        r = 1 / math.sqrt(2)
        d = (r, r) if sum((x - mx) * (z - mz) for x, z in zip(xs, zs)) > 0 else (-r, r)
    n = (-d[1], d[0])
    ts = [v[0] * d[0] + v[2] * d[1] for v in vs]
    lat = sorted(v[0] * n[0] + v[2] * n[1] for v in vs)[len(vs) // 2]
    t0, t1 = min(ts), max(ts)
    bins = {}
    for v, t in zip(vs, ts):
        b = int((t - t0) // BIN)
        bins[b] = max(bins.get(b, -1e9), v[1])
    while True:   # upper envelope: drop bins that hold only low vertices (post feet, bar undersides)
        keys = sorted(bins)
        drop = [b for i, b in enumerate(keys[1:-1], 1)
                if bins[b] < min(bins[keys[i - 1]], bins[keys[i + 1]]) - 25
                or bins[b] < max(bins[keys[i - 1]], bins[keys[i + 1]]) - 60]
        if not drop:
            break
        for b in drop:
            del bins[b]
    keys = sorted(bins)
    pts = []
    for b in range(int((t1 - t0) // BIN) + 1):
        if b in bins:
            y = bins[b]
        else:
            lo, hi = max(x for x in keys if x < b), min(x for x in keys if x > b)
            y = bins[lo] + (bins[hi] - bins[lo]) * (b - lo) / (hi - lo)
        pts.append((t0 + (b + 0.5) * BIN, y))
    return d, n, lat, pts


def world_pts(pos, ry, prof):
    d, n, lat, pts = prof
    c, s = math.cos(ry), math.sin(ry)
    out = []
    for t, y in pts:
        lx, lz = d[0] * t + n[0] * lat, d[1] * t + n[1] * lat
        out.append((pos[0] + lx * c + lz * s, pos[1] + y, pos[2] - lx * s + lz * c))
    return out


def sampler(path):
    """-> f(x, z): the SDF ground on each cell's own triangle pair (SDFC diagonal, as FUN_004add30 and the mesh)."""
    s = SDF.load(path)
    W, H, hs = s.L['cells_x'], s.L['cells_z'], s.L['hscale']
    Y = [v * hs for v in s.heights]
    main = [(v & 0x3000) == SDF.DIAG for v in s.cells]

    def f(x, z):
        fx, fz = min(max(x / 250.0, 0.0), W - 1e-3), min(max(z / 250.0, 0.0), H - 1e-3)
        cx, cz = int(fx), int(fz)
        tx, tz = fx - cx, fz - cz
        j = cz * (W + 1) + cx
        y00, y10, y01, y11 = Y[j], Y[j + 1], Y[j + W + 1], Y[j + W + 2]
        if main[cz * W + cx]:     # (c, r)-(c+1, r+1)
            return y00 + (y10 - y00) * tx + (y11 - y10) * tz if tx >= tz else y00 + (y01 - y00) * tz + (y11 - y01) * tx
        if tx + tz <= 1:          # default (c+1, r)-(c, r+1)
            return y00 + (y10 - y00) * tx + (y01 - y00) * tz
        return y11 + (y01 - y11) * (1 - tx) + (y10 - y11) * (1 - tz)
    return f


def surface(k, gf):
    """gf raised to the converted walkway floors on the DECK_FILL maps (rails on a deck stand on the deck)."""
    import sdf_compile
    import stage_cells
    if k not in sdf_compile.DECK_FILL:
        return gf
    floors = [(A, B, C) for A, B, C, ny in sdf_compile.deck_tris(k) if ny >= sdf_compile.DECK_FLOOR_NY]

    def f(x, z):
        y = gf(x, z)
        for T in floors:
            if (min(p[0] for p in T) <= x <= max(p[0] for p in T) and min(p[2] for p in T) <= z <= max(p[2] for p in T)):
                h = stage_cells._tri_y(T, x, z)
                if h is not None and h > y:
                    y = h
        return y
    return f


class Grid:
    def __init__(self, items, cell=200):
        self.cell, self.h = cell, collections.defaultdict(list)
        for p, tag in items:
            self.h[(int(p[0] // cell), int(p[2] // cell))].append((p, tag))

    def near(self, x, z, skip=None):
        best = (1e9, None, None)
        cx, cz = int(x // self.cell), int(z // self.cell)
        for ix in (cx - 1, cx, cx + 1):
            for iz in (cz - 1, cz, cz + 1):
                for p, tag in self.h.get((ix, iz), ()):
                    d = math.hypot(p[0] - x, p[2] - z)
                    if tag != skip and d < best[0]:
                        best = (d, p, tag)
        return best


def find_manifest(k, opl_path):
    for d in (os.path.dirname(opl_path), os.path.join(PR.OUT, 'collision_fix2', 'ps2_%02d' % k),
              os.path.join(PR.OUT, 'ps2_%02d' % k)):
        if os.path.exists(os.path.join(d, 'manifest.tsv')):
            return os.path.join(d, 'manifest.tsv')
    raise SystemExit('no manifest.tsv for map %d' % k)


def ps2_runs(k):
    """-> (kit, [(PS2 group, world top-line points (x, top y, z))]): the PC kit models (donor stage, model) and the
    PS2 rail runs of map k (single-member PS2 groups placed with a kit model). Also read by sdf_compile.rail_pins."""
    pm, placed, _ = SL.plan(k, False)
    byg = collections.defaultdict(list)
    for p in placed:
        byg[p['g']].append(p)
    kit = {ps[0]['src'] for ps in byg.values() if any(p.get('chain') for p in ps)}
    runs = []
    for gi, ps in sorted(byg.items()):
        g = pm.groups[gi]
        if len(g['mem']) == 1 and ps[0]['src'] in kit:
            prof = profile(SL.ps2_model_verts(k, g['mem'][0]['model']))
            runs.append((gi, world_pts(g['pos'], g['ry_pc'], prof)))
    return kit, runs


def check(k, opl_path, man, sdf_path):
    donor = {}
    with open(man, encoding='utf-8') as f:
        for line in f:
            c = line.rstrip('\n').split('\t')
            if c[0].isdigit() and c[1].startswith('S'):
                donor[int(c[0])] = (int(c[1][1:]), int(c[2]))
    sf = surface(k, sampler(sdf_path))
    kit, runs = ps2_runs(k)
    ps2 = Grid([(p, gi) for gi, pts in runs for p in pts])
    opl = pc_stage.parse_opl2(open(opl_path, 'rb').read())
    profs, pieces = {}, []
    for j, q in enumerate(opl['places']):
        src = donor.get(q[9])
        if src in kit:
            if src not in profs:
                profs[src] = profile(pc_model_verts(PR.stage(src[0]), src[1]))
            pieces.append((j, src, q, world_pts(tuple(q[0:3]), q[5], profs[src])))
    cnt, rows = collections.Counter(), []
    for j, src, q, pts in pieces:
        dh, dy, fx, bx, ba = [], [], [], [], []
        for p in pts:
            d, pp, _ = ps2.near(p[0], p[2])
            dh.append(d)
            if d < OFF:
                dy.append(p[1] - pp[1])
        for p in (pts[0], pts[-1]):
            d, pp, _ = ps2.near(p[0], p[2])
            b_pc = p[1] - TOP - sf(p[0], p[2])
            b_ps = (pp[1] - TOP - sf(pp[0], pp[2])) if d < OFF else 0.0
            fx.append(b_pc - max(b_ps, 0.0))
            bx.append(-b_pc - max(-b_ps, 0.0))
            ba.append(-b_pc)
        r = {'j': j, 'src': 'S%02d#%d' % src, 'pos': (round(q[0]), round(q[1]), round(q[2])), 'off': round(max(dh)),
             'dy': round(max(dy, key=abs)) if dy else 0, 'float': round(max(fx)), 'bury': round(max(bx)),
             'bury_abs': round(max(ba)), 'air': round(max(p[1] - TOP - sf(p[0], p[2]) for p in pts))}
        r['bad'] = [n for n, v, t in (('off', r['off'], OFF), ('dy', abs(r['dy']), DY), ('float', r['float'], FLOAT),
                                      ('bury', r['bury'], BURY), ('bury_abs', r['bury_abs'], BURY),
                                      ('air', r['air'], AIR)) if v > t]
        cnt.update(r['bad'])
        rows.append(r)
    ends = Grid([(p, j) for j, _, _, pts in pieces for p in (pts[0], pts[-1])])
    joints = {}
    for j, _, _, pts in pieces:
        for p in (pts[0], pts[-1]):
            d, pp, j2 = ends.near(p[0], p[2], skip=j)
            if d < OFF:
                joints[(min(j, j2), max(j, j2))] = abs(pp[1] - p[1])
    rends = [(pts[0], gi) for gi, pts in runs] + [(pts[-1], gi) for gi, pts in runs]
    rgrid, pj = Grid(rends), {}
    for p, gi in rends:
        d, pp, g2 = rgrid.near(p[0], p[2], skip=gi)
        if d < OFF:
            pj[(min(gi, g2), max(gi, g2))] = abs(pp[1] - p[1])
    pcg = Grid([(p, j) for j, _, _, pts in pieces for p in pts])
    gaps = sum(1 for _, pts in runs for p in pts if pcg.near(p[0], p[2])[0] > OFF)
    return {'runs': len(runs), 'pieces': len(pieces), 'bad': dict(cnt), 'rows': rows, 'gaps': gaps,
            'joints': (len(joints), sum(v > JOINT for v in joints.values()), sum(v > 2 * JOINT for v in joints.values())),
            'ps2_joints': (len(pj), sum(v > JOINT for v in pj.values()), sum(v > 2 * JOINT for v in pj.values()))}


def main():
    a = sys.argv[1:]
    if not a or not a[0].isdigit():
        print(__doc__)
        return
    k = int(a[0])
    opt = lambda n, d: a[a.index(n) + 1] if n in a else d  # noqa: E731
    opl = opt('--opl', os.path.join(LIVE, 'obj', 'S%02d-Opl2.bin' % (k + 1)))
    res = check(k, opl, opt('--manifest', None) or find_manifest(k, opl),
                opt('--sdf', os.path.join(LIVE, 'ground', 'stage%02d.sdf' % (k + 1))))
    print('S%02d %s: %d PS2 runs, %d kit pieces; flagged pieces %s; gaps %d' % (
        k + 1, PR.NAMES[k], res['runs'], res['pieces'], res['bad'], res['gaps']))
    print('  joints %d, top step > %d: %d, > %d: %d; PS2 run-to-run joints %d, > %d: %d, > %d: %d' % (
        res['joints'][0], JOINT, res['joints'][1], 2 * JOINT, res['joints'][2],
        res['ps2_joints'][0], JOINT, res['ps2_joints'][1], 2 * JOINT, res['ps2_joints'][2]))
    rows = sorted((r for r in res['rows'] if r['bad']),
                  key=lambda r: -max(r['off'], abs(r['dy']), r['float'], r['bury'], r['bury_abs'], r['air']))
    for r in rows[:int(opt('--list', '20'))]:
        print('  placement %(j)d %(src)s at %(pos)s: off %(off)d dy %(dy)+d float %(float)d bury %(bury)d '
              'bury_abs %(bury_abs)d air %(air)d %(bad)s' % r)


if __name__ == '__main__':
    main()
