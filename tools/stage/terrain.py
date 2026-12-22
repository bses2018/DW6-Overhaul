"""DW6 terrain heightfields: PC `stage/ground/stageNN.sdf` and PS2 geometry entry 1032+k part 0.

Static analysis, standard library only. Run with `python -I`.

    python -I terrain.py sdf    NN            chunk list of PC stageNN.sdf
    python -I terrain.py ps2    k             PS2 heightfield header / stats for stage k
    python -I terrain.py obj    pc|ps2 k out.obj [--step N]   heightfield -> OBJ in PC world units
    python -I terrain.py fit    k             PS2 vs PC height fit (full res, +-shift search, residuals)
    python -I terrain.py simps2 k [k ...]     PS2-vs-PS2 heightfield similarity, k against 0-27
    python -I terrain.py simpc  k [k ...]     PS2 k (upsampled to PC space) against every PC SDF

PC SDF ("SDF_0050"): a chain of tagged chunks, each `char tag[8], u32 size (bytes after the
size field... see chunks()), ...`. Decoded so far (FUN_004a9e30 reads them in this order):
  SDF_0050  u32 total, u32 0x14
  SDFL0020  u32 0x34, u32 0, u32 far(0/1)?, u32 0x200, u32 0x200, u32 cells_x, u32 cells_z,
            f32 cell_size (250.0), u32 patch_verts (33), u32 lods (2), f32 height_scale
  SDFX0010  u32 size, u32 0, u32 nlayer, {f32 u_tile, f32 v_tile, u32 0x100, u32 layer}[nlayer]
  SDFT0010  u32 size, u32 0, u32 npatch (= (cells/32)^2), u32 layer_id[npatch][...]  (per-patch layers)
  SDFB0010  blend map header (1024 x 1024, 1.0, 1.0, nlayer)
  SDFM0010  material floats
  SDFC0050  per-cell bytes (blend / colour), 2 bytes per cell
  SDFV0010  u32 size, u32 0, u32 nvert = (cells_x+1)*(cells_z+1), then
            {u32 height (0-4095, world = height * height_scale), f32 normal[3], u8 rgba[4]}[nvert]
  SDFI0010  u32 count, u32 flag, u32 local index[count] (0-1088 in a 33x33 patch); per level
            (2): two lists per patch (FUN_004a9620), then one more per patch (FUN_004a9720)
World: x = col * cell_size, z = row * cell_size, y = height * height_scale (FUN_004a9320 reads
`*(u16*)vertex * terrain[+0x7c]`, and +0x7c is the SDFL height_scale).

PS2 part 0 (OFS sub-file 0 of entry 1032+k):
  u32 cells_x, u32 cells_z, u32 0, u32 0, u32 0x00030014?, u32 0
  {u8 rgba2[4], f32 y, u32 0, u32 0, u32 flags, u8 rgba[4]}[(cells_x+1)*(cells_z+1)]   (24 B)
  then a texture-patch table (see ps2tex()).
  World (PS2): x = col * 500, z = row * 500, y down.  To PC: x, -y, cells_z*500 - z
  (the same transform that maps PS2 WinCamera/ACT/POIN onto PC, tools/stage/ps2_families.py).
"""
import math
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402

PC_GROUND = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'ground')
NAMES = {0: 'Yellow Turban', 1: 'Hu Lao Gate', 2: 'Xia Pi', 3: 'Wu/Yuan Shu', 4: 'Guan Du', 5: 'Xu Chang',
         6: 'Chang Ban', 7: 'Chi Bi', 8: 'Cheng Du', 9: 'Jing', 10: 'He Fei', 11: 'Ding Jun', 12: 'Fan Castle',
         13: 'Yi Ling', 14: 'Han Zhong', 15: 'Shi Ting', 16: 'He Fei Castle', 17: 'Wu Zhang',
         18: 'Ch RAMPAGE', 19: 'Ch SUDDEN DEATH', 20: 'Ch SPEED RUN', 21: 'Ch HAVOC', 22: 'Ch GAUNTLET',
         23: 'Jiang Dong', 24: 'He Bei', 25: 'Tong Gate', 26: 'Ru Xu Kou', 27: 'Jie Ting'}


# ---------------------------------------------------------------- PC SDF
def chunks(d):
    """Walk the tag chain. Every chunk is tag[8] + u32 size, and the next tag starts at
    tag + 8 + size... except SDF_ (header, fixed 0x14) and SDFL (0x34). Found empirically:
    next = start + 12 + size for SDFX/SDFT/SDFB/SDFM/SDFC/SDFI, and SDFV is start + 8 + size."""
    out = []
    o = 0
    while o + 12 <= len(d) and d[o:o + 3] == b'SDF':
        tag = d[o:o + 8].decode('ascii')
        size, = struct.unpack_from('<I', d, o + 8)
        out.append((o, tag, size))
        if tag.startswith('SDF_'):
            o += 0x14
        else:
            # find the next tag near the expected positions
            for cand in (o + 8 + size, o + 12 + size, o + 4 + size, o + size):
                if d[cand:cand + 3] == b'SDF' or cand == len(d):
                    o = cand
                    break
            else:
                k = d.find(b'SDF', o + 8)
                if k < 0:
                    break
                o = k
    return out


def sdf_path(nn, far=False):
    return os.path.join(PC_GROUND, 'stage%02d%s.sdf' % (nn, 'far' if far else ''))


def load_sdf(nn, far=False):
    d = open(sdf_path(nn, far), 'rb').read()
    ch = chunks(d)
    info = {'chunks': ch}
    for o, tag, size in ch:
        if tag == 'SDFL0020':
            v = struct.unpack_from('<7IfIIf', d, o + 8)
            info.update(far=v[2], tex_w=v[3], tex_h=v[4], cx=v[5], cz=v[6], cell=v[7], patch=v[8], lods=v[9],
                        hscale=v[10])
        elif tag == 'SDFV0010':
            n, = struct.unpack_from('<I', d, o + 16)
            base = o + 20
            h = [0] * n
            col = [None] * n
            nrm = [None] * n
            for i in range(n):
                hh, nx, ny, nz = struct.unpack_from('<I3f', d, base + 20 * i)
                h[i] = hh
                nrm[i] = (nx, ny, nz)
                col[i] = d[base + 20 * i + 16:base + 20 * i + 20]
            info.update(nvert=n, h=h, nrm=nrm, col=col)
    return info


def pc_world(nn):
    """-> (nx, nz, step, [y]) vertex grid in PC world units, row-major (row = z)."""
    s = load_sdf(nn)
    nx, nz = s['cx'] + 1, s['cz'] + 1
    assert s['nvert'] == nx * nz, (s['nvert'], nx, nz)
    return nx, nz, s['cell'], [v * s['hscale'] for v in s['h']]


# ---------------------------------------------------------------- PS2 part 0
def ps2_part0(k):
    d = ps2fmt.load(1032 + k)
    parts = ps2fmt.parse_ofs(d)
    o, size = parts[0]
    cx, cz = struct.unpack_from('<II', d, o)
    n = (cx + 1) * (cz + 1)
    recs = []
    for i in range(n):
        c2, y, a, b, fl = struct.unpack_from('<IfIII', d, o + 24 + 24 * i)
        recs.append((y, fl, d[o + 24 + 24 * i + 20:o + 24 + 24 * i + 24], c2))
    tail = d[o + 24 + 24 * n:o + size]
    return {'cx': cx, 'cz': cz, 'recs': recs, 'tail': tail, 'parts': parts, 'raw': d}


def ps2_world(k):
    """PS2 heightfield transformed to PC world: returns (nx, nz, 500, [y]) with row index = PC row
    (rows flipped) and y = -y_ps2."""
    p = ps2_part0(k)
    nx, nz = p['cx'] + 1, p['cz'] + 1
    ys = [0.0] * (nx * nz)
    for r in range(nz):
        for c in range(nx):
            ys[(nz - 1 - r) * nx + c] = -p['recs'][r * nx + c][0]
    return nx, nz, 500.0, ys


def write_obj(path, nx, nz, step, ys, every=1, name='terrain'):
    cols = list(range(0, nx, every))
    rows = list(range(0, nz, every))
    if cols[-1] != nx - 1:
        cols.append(nx - 1)
    if rows[-1] != nz - 1:
        rows.append(nz - 1)
    with open(path, 'w') as f:
        f.write('# %s: %dx%d vertices, %.0f units per cell, PC world space (x right, y up, z = row)\n' % (
            name, len(cols), len(rows), step * every))
        f.write('o %s\n' % name)
        for r in rows:
            for c in cols:
                f.write('v %.1f %.1f %.1f\n' % (c * step, ys[r * nx + c], r * step))
        w = len(cols)
        for i in range(len(rows) - 1):
            for j in range(w - 1):
                a = i * w + j + 1
                f.write('f %d %d %d\nf %d %d %d\n' % (a, a + w, a + 1, a + 1, a + w, a + w + 1))


# ---------------------------------------------------------------- statistics
def stats(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    r = sab / math.sqrt(saa * sbb) if saa and sbb else 0.0
    k = sab / saa if saa else 0.0
    off = mb - k * ma
    res = [y - (k * x + off) for x, y in zip(a, b)]
    rms = math.sqrt(sum(e * e for e in res) / n)
    return r, k, off, rms, res


def sample_ps2_at_pc(ps, px, pz, pstep, x, z):
    """Bilinear sample of a (px, pz, pstep, ys) grid at world (x, z); None if outside."""
    fx, fz = x / pstep, z / pstep
    c, r = int(math.floor(fx)), int(math.floor(fz))
    if c < 0 or r < 0 or c >= px - 1 or r >= pz - 1:
        if 0 <= fx <= px - 1 and 0 <= fz <= pz - 1:
            c, r = min(c, px - 2), min(r, pz - 2)
        else:
            return None
    tx, tz = fx - c, fz - r
    y00 = ps[r * px + c]
    y01 = ps[r * px + c + 1]
    y10 = ps[(r + 1) * px + c]
    y11 = ps[(r + 1) * px + c + 1]
    return (y00 * (1 - tx) + y01 * tx) * (1 - tz) + (y10 * (1 - tx) + y11 * tx) * tz


def cmd_fit(k):
    px, pz, pstep, ps = ps2_world(k)
    nx, nz, step, ys = pc_world(k)
    print('stage %d %s: PS2 %dx%d verts @%g, PC %dx%d verts @%g' % (k, NAMES.get(k, ''), px, pz, pstep, nx, nz, step))
    print('  PS2 y range %.0f..%.0f, PC y range %.0f..%.0f' % (min(ps), max(ps), min(ys), max(ys)))
    best = None
    # 1) co-located PC vertices (every 2nd), shift search in PC cells
    for dz in range(-3, 4):
        for dx in range(-3, 4):
            a, b = [], []
            for r in range(0, nz, 2):
                for c in range(0, nx, 2):
                    rr, cc = r + dz, c + dx
                    if 0 <= rr < nz and 0 <= cc < nx and r // 2 < pz and c // 2 < px:
                        a.append(ps[(r // 2) * px + c // 2])
                        b.append(ys[rr * nx + cc])
            st = stats(a, b)
            if best is None or st[0] > best[0][0]:
                best = (st, dx, dz)
    (r, kk, off, rms, _), dx, dz = best
    print('  best shift dx=%d dz=%d PC cells: r=%.4f  pc_y = %.4f * ps2_y(flipped) + %.1f  rms %.1f' % (dx, dz, r, kk, off, rms))
    # 2) full-res: every PC vertex against the bilinear PS2 surface, after the fit
    a, b, where = [], [], []
    for r in range(nz):
        for c in range(nx):
            v = sample_ps2_at_pc(ps, px, pz, pstep, c * step, r * step)
            if v is not None:
                a.append(v)
                b.append(ys[r * nx + c])
                where.append((r, c))
    r2, k2, off2, rms2, res = stats(a, b)
    print('  full-res bilinear: r=%.4f  pc_y = %.4f*ps2 + %.1f  rms %.1f (PC height quantum %.2f)' % (
        r2, k2, off2, rms2, load_sdf(k)['hscale']))
    # residual against slope: if misaligned, residual grows with slope
    slopes = []
    for (r, c) in where:
        c1, r1 = min(c + 1, nx - 1), min(r + 1, nz - 1)
        gx = (ys[r * nx + c1] - ys[r * nx + c]) / step
        gz = (ys[r1 * nx + c] - ys[r * nx + c]) / step
        slopes.append(math.hypot(gx, gz))
    order = sorted(range(len(res)), key=lambda i: slopes[i])
    q = len(order) // 4
    for qi in range(4):
        idx = order[qi * q:(qi + 1) * q]
        rr = math.sqrt(sum(res[i] ** 2 for i in idx) / len(idx))
        print('    slope quartile %d (slope %.2f-%.2f): residual rms %.1f' % (
            qi, slopes[idx[0]], slopes[idx[-1]], rr))
    # odd vs even PC vertices (does PC add detail between PS2 samples?)
    ev = [res[i] for i, (r, c) in enumerate(where) if r % 2 == 0 and c % 2 == 0]
    od = [res[i] for i, (r, c) in enumerate(where) if r % 2 == 1 and c % 2 == 1]
    print('    residual rms at co-located verts %.1f, at in-between verts %.1f' % (
        math.sqrt(sum(e * e for e in ev) / len(ev)), math.sqrt(sum(e * e for e in od) / len(od))))
    big = sum(1 for e in res if abs(e) > 500)
    print('    |residual| > 500 units: %d of %d (%.1f%%)' % (big, len(res), 100.0 * big / len(res)))
    # where are the big residuals: coarse 10x10 map
    G = 10
    grid = [[0.0] * G for _ in range(G)]
    cnt = [[0] * G for _ in range(G)]
    for i, (r, c) in enumerate(where):
        gi, gj = min(G - 1, r * G // nz), min(G - 1, c * G // nx)
        grid[gi][gj] += res[i] ** 2
        cnt[gi][gj] += 1
    print('    residual rms per 1/10 block (rows = PC z, high z first):')
    for gi in reversed(range(G)):
        print('     ' + ' '.join('%5.0f' % math.sqrt(grid[gi][gj] / max(1, cnt[gi][gj])) for gj in range(G)))


def grid_sim(a, b):
    """Correlation and rms of two equal-size height grids after removing the mean offset."""
    r, k, off, rms, _ = stats(a, b)
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    raw = math.sqrt(sum(((x - ma) - (y - mb)) ** 2 for x, y in zip(a, b)) / n)
    return r, raw


def cmd_simps2(ks):
    grids = {}
    for k in range(28):
        p = ps2_part0(k)
        grids[k] = (p['cx'] + 1, p['cz'] + 1, [rec[0] for rec in p['recs']])
    for k in ks:
        nx, nz, g = grids[k]
        print('PS2 stage %d %s (%dx%d verts) against every PS2 stage:' % (k, NAMES[k], nx, nz))
        rows = []
        for j in range(28):
            if j == k:
                continue
            mx, mz, h = grids[j]
            # compare on the overlapping window, with a +-8 cell shift search and 4 orientations
            best = None
            for orient in range(4):
                for dz in range(-8, 9, 2):
                    for dx in range(-8, 9, 2):
                        a, b = [], []
                        for r in range(0, nz, 3):
                            for c in range(0, nx, 3):
                                if orient == 0:
                                    rr, cc = r + dz, c + dx
                                elif orient == 1:
                                    rr, cc = mz - 1 - r + dz, c + dx
                                elif orient == 2:
                                    rr, cc = r + dz, mx - 1 - c + dx
                                else:
                                    rr, cc = mz - 1 - r + dz, mx - 1 - c + dx
                                if 0 <= rr < mz and 0 <= cc < mx:
                                    a.append(g[r * nx + c])
                                    b.append(h[rr * mx + cc])
                        if len(a) < 0.2 * (nx // 3) * (nz // 3):
                            continue
                        rr_, raw = grid_sim(a, b)
                        if best is None or rr_ > best[0]:
                            best = (rr_, raw, orient, dx, dz, len(a))
            if best:
                rows.append((best[0], j, best))
        rows.sort(reverse=True)
        for r, j, b in rows[:6]:
            print('   vs %2d %-16s r=%.3f  rms(mean-removed)=%6.0f  orient=%d shift=(%d,%d) n=%d' % (
                j, NAMES[j], b[0], b[1], b[2], b[3], b[4], b[5]))


def cmd_simpc(ks):
    pcs = {}
    for nn in range(23):
        nx, nz, step, ys = pc_world(nn)
        pcs[nn] = (nx, nz, step, ys)
    for k in ks:
        px, pz, pstep, ps = ps2_world(k)
        print('PS2 stage %d %s (PS2 %dx%d) against PC SDF 00-22 (PC verts sampled every 4th, same world xz):' % (
            k, NAMES[k], px, pz))
        rows = []
        for nn, (nx, nz, step, ys) in pcs.items():
            a, b = [], []
            for r in range(0, nz, 4):
                for c in range(0, nx, 4):
                    v = sample_ps2_at_pc(ps, px, pz, pstep, c * step, r * step)
                    if v is not None:
                        a.append(v)
                        b.append(ys[r * nx + c])
            if len(a) < 100:
                continue
            r_, raw = grid_sim(a, b)
            rows.append((r_, nn, raw, nx, nz))
        rows.sort(reverse=True)
        for r_, nn, raw, nx, nz in rows[:5]:
            print('   vs PC %02d %-16s (%dx%d) r=%.3f rms=%6.0f' % (nn, NAMES[nn], nx, nz, r_, raw))


STENCIL = ((4, 0), (0, 4), (4, 4), (8, 0), (0, 8), (8, 8), (-4, 4))


def oriented(nx, nz, g, o):
    """D4 orientation o (0-7) of a row-major grid -> (nx', nz', g')."""
    def get(r, c):
        return g[r * nx + c]
    if o & 4:  # transpose
        nx2, nz2 = nz, nx
        src = lambda r, c: get(c, r)  # noqa: E731
    else:
        nx2, nz2 = nx, nz
        src = get
    out = [0.0] * (nx2 * nz2)
    for r in range(nz2):
        for c in range(nx2):
            rr = nz2 - 1 - r if o & 1 else r
            cc = nx2 - 1 - c if o & 2 else c
            out[r * nx2 + c] = src(rr, cc)
    return nx2, nz2, out


def signatures(nx, nz, g, min_relief=60.0):
    """Exact height-difference signature at every vertex (PS2 heights are integral floats, so a
    copied terrain piece gives identical signatures whatever its vertical offset)."""
    sig = {}
    for r in range(nz):
        for c in range(nx):
            h0 = g[r * nx + c]
            key = []
            ok = True
            for dc, dr in STENCIL:
                rr, cc = r + dr, c + dc
                if not (0 <= rr < nz and 0 <= cc < nx):
                    ok = False
                    break
                key.append(g[rr * nx + cc] - h0)
            if ok and sum(abs(x) for x in key) >= min_relief:
                sig[(r, c)] = tuple(key)
    return sig


def cmd_reuse(ks, against):
    """Fraction of each map's (non-flat) vertices whose exact local shape occurs in another map,
    in any of the 8 orientations, with any xz shift and any vertical offset."""
    grids = {}
    for k in set(ks) | set(against):
        p = ps2_part0(k)
        grids[k] = (p['cx'] + 1, p['cz'] + 1, [rec[0] for rec in p['recs']])
    index = {}
    for j in against:
        nx, nz, g = grids[j]
        index[j] = {}
        for (r, c), s in signatures(nx, nz, g).items():
            index[j].setdefault(s, (r, c))
    for k in ks:
        nx, nz, g = grids[k]
        print('PS2 stage %d %s: share of non-flat vertices whose 8x8-cell neighbourhood shape exists elsewhere' % (
            k, NAMES[k]))
        res = []
        for j in against:
            if j == k:
                continue
            best = (0, 0, 0, None)
            for o in range(8):
                nx2, nz2, g2 = oriented(nx, nz, g, o)
                sig = signatures(nx2, nz2, g2)
                hits = [(rc, index[j][s]) for rc, s in sig.items() if s in index[j]]
                if len(hits) > best[0]:
                    # dominant shift among hits
                    sh = {}
                    for (r, c), (r2, c2) in hits:
                        sh[(r2 - r, c2 - c)] = sh.get((r2 - r, c2 - c), 0) + 1
                    top = max(sh.items(), key=lambda kv: kv[1]) if sh else (None, 0)
                    best = (len(hits), len(sig), o, top)
            res.append((best[0] / max(1, best[1]), j, best))
        res.sort(reverse=True)
        for frac, j, (h, n, o, top) in res[:4]:
            print('   in %2d %-16s %5.1f%% (%d of %d)  orient %d  dominant shift (dr,dc)=%s x%d' % (
                j, NAMES[j], 100 * frac, h, n, o, top[0], top[1]))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == 'sdf':
        nn = int(a[1])
        d = open(sdf_path(nn, '--far' in a), 'rb').read()
        for o, tag, size in chunks(d):
            print('%#09x %s size %d  %s' % (o, tag, size, d[o + 12:o + 44].hex(' ', 4)))
        s = load_sdf(nn, '--far' in a)
        print({k: v for k, v in s.items() if k not in ('chunks', 'h', 'nrm', 'col')})
        print('height range %d..%d' % (min(s['h']), max(s['h'])))
    elif cmd == 'ps2':
        k = int(a[1])
        p = ps2_part0(k)
        ys = [r[0] for r in p['recs']]
        print('stage %d %s: %dx%d cells, y %.0f..%.0f, tail %d bytes, parts %s' % (
            k, NAMES[k], p['cx'], p['cz'], min(ys), max(ys), len(p['tail']), [s for _, s in p['parts']]))
    elif cmd == 'obj':
        src, k, out = a[1], int(a[2]), a[3]
        every = int(a[a.index('--step') + 1]) if '--step' in a else 1
        if src == 'pc':
            nx, nz, step, ys = pc_world(k)
        else:
            nx, nz, step, ys = ps2_world(k)
        write_obj(out, nx, nz, step, ys, every, '%s_stage%02d' % (src, k))
        print('wrote', out, nx, nz, step)
    elif cmd == 'fit':
        for k in a[1:]:
            cmd_fit(int(k))
    elif cmd == 'simps2':
        cmd_simps2([int(x) for x in a[1:]])
    elif cmd == 'simpc':
        cmd_simpc([int(x) for x in a[1:]])
    elif cmd == 'reuse':
        ks = [int(x) for x in a[1:]] or [23, 24, 25, 26, 27]
        cmd_reuse(ks, list(range(28)))


if __name__ == '__main__':
    main()
