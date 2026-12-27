"""Ground painting of the PS2-only maps 23-27 (PC maps 24-28): layer blend maps that follow the PS2 ground.

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I ground_paint.py validate [DN ...]   hold-out test of the predictor on stock maps (default 4 1 9 10 11)
    python -I ground_paint.py preview K [...]     PNGs in extracted/port/stage/sdf/paint/: the PS2 briefing texture,
                                                  the donor crop the 2026-12-13 build used, and the new painting
sdf_compile.py ps2/new calls paint() for maps 23-27, writes the SDF with its SDFC layer bits / SDFT, and this
module's g1t pair next to it (stageNN.g1t / stageNNlow.g1t in extracted/port/stage/sdf/); stage_logic.py copies them.

Why: the 2026-12-13 SDFs cropped the donor's SDFC bits and used the donor's stageNN.g1t unchanged, so the
painting (roads, fields, river beds) was the donor's geography on the new relief (ps2_maps.md §8.5, §13).
Model (ps2_maps.md §13): the PC painting of a shared map follows its PS2 look. The donor map dn has both: PS2 features
per PC cell (STEP code 1144+dn, briefing ground texture 948+dn part 0 colour) and its own PC blend maps. A
bucket regressor (STEP code x PS2 blocked flag x PS2 relief bin x briefing colour, 512 -> 64 -> 1 colour bins,
then the code alone, then global) learns
the mean weight of every layer (map L // 3, channel L % 3: its share within the map x the map's alpha) per bucket on the donor,
and predicts them for the new map's cells from the new map's own PS2 features. The donor's layer textures stay
(same 12 layers, same SDFX / SDFB / SDFM), so only the blend maps, SDFC bits, SDFT and the low bake change.
  blend maps   DXT3 (G1T format 7) 1024^2, 9 mips, 2 texels per cell from texel 0, rows = +z (ps2_maps.md §8.2)
               The engine adds up colour x alpha of all maps, so the weights of a texel must add up to 1 (sm5mod_ps3maps.md §11):
               blend_images() writes them that way.  Until 2026-12-26 they did not, and near ground was 1.2-2 times too dark.
  SDFC bits    bit L where layer L has weight >= WMIN in the cell's 4 x 4 texel footprint (the stock rule, 97.5%)
  SDFT         the layers with a bit in the patch, in the donor's global order (mean rank over its SDFT records)
  low bake     stageNNlow.g1t, DXT5 2048^2 over the whole map (u = x / W, v = z / H, not flipped: the flipped fit is
               worse on maps 1 and 4), the only ground drawn past ~6,000-7,250 units (ps2_maps.md §20):
               bake_low_detail = the blend-weighted layer textures (tiled every LOW_PERIOD units, box-filtered),
               gain / offset moment-matched per channel to the donor's own low bake, alpha = a fit on luminance.
               (bake_low, the older per-cell colour fit c_0 + sum_L w_L c_L, gave a flat wash; kept for reference.)
    python ground_paint.py low [K ...]     rewrite only stageNNlow.g1t of the built maps (default 23-27)
    python ground_paint.py lowfit [DN ...] the bake_low_detail fit on donor DN's own low bake (numbers for §20)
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
for _p in ('tools/g1t', 'tools/ui', 'tools/ps2'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), _p))
import g1t_dump  # noqa: E402
import pngio  # noqa: E402
import ps2fmt  # noqa: E402

PC_GROUND = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'ground')
OUT_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf')
NCH = 16          # 4 blend maps x RGBA
WMIN = 24         # weights below this (of 255) are dropped before the SDFC bits are derived
SMOOTH = 1        # 3 x 3 box passes over the predicted cells


# ---------------------------------------------------------------- G1T / DXT
def g1t_entries(d):
    """-> [(header offset, fid, w, h, mips, data offset, data size)]"""
    size, to, n = struct.unpack_from('<III', d, 8)
    offs = struct.unpack_from('<%dI' % n, d, to)
    out = []
    for i, o in enumerate(offs):
        h = to + o
        mips, fid, dims = d[h] >> 4, d[h + 1], d[h + 2]
        w, hh = 1 << (dims & 15), 1 << (dims >> 4)
        end = (to + offs[i + 1]) if i + 1 < n else len(d)
        out.append((h, fid, w, hh, mips, h + 8, end - h - 8))
    return out


def dxt3_decode(w, h, data):
    out = bytearray(w * h * 4)
    pos = 0
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = data[pos:pos + 16]
            pos += 16
            al = [((blk[i // 2] >> (4 * (i & 1))) & 15) * 17 for i in range(16)]
            g1t_dump.color_block(blk[8:], out, w, bx, by, alpha=al, dxt1=False)
    return out


def _565(r, g, b):
    return ((r * 31 + 127) // 255) << 11 | ((g * 63 + 127) // 255) << 5 | ((b * 31 + 127) // 255)


def _un565(v):
    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def _fit(cols, w, e0, e1):
    """-> (weighted error, v0, v1, index of every texel) for these two end colours"""
    v0, v1 = _565(*e0), _565(*e1)
    if v0 < v1:
        v0, v1 = v1, v0
    p0, p1 = _un565(v0), _un565(v1)
    pal = [p0, p1, tuple((2 * a + b) // 3 for a, b in zip(p0, p1)), tuple((a + 2 * b) // 3 for a, b in zip(p0, p1))]
    if v0 == v1:
        pal = pal[:1]
    total, idx = 0, []
    for c, f in zip(cols, w):
        best, bi = 1 << 30, 0
        for j, p in enumerate(pal):
            dd = (c[0] - p[0]) ** 2 + (c[1] - p[1]) ** 2 + (c[2] - p[2]) ** 2
            if dd < best:
                best, bi = dd, j
        total += best * f
        idx.append(bi)
    return total, v0, v1, idx


def _colour_block(cols, w=None):
    """DXT colour block (4-colour mode).  The end colours are corners of the bounding box: the two between which the colours
    really run.  In a blend map one channel falls where another rises, so lowest to highest would be the wrong diagonal.
    With weights (the alpha of a blend map) the end colours are fitted once more by least squares."""
    lo = [min(c[k] for c in cols) for k in range(3)]
    hi = [max(c[k] for c in cols) for k in range(3)]
    if lo == hi:
        v = _565(*hi)
        return struct.pack('<HHI', v, v, 0)
    m = max(range(3), key=lambda k: hi[k] - lo[k])
    mid = [sum(c[k] for c in cols) / 16 for k in range(3)]
    for k in range(3):
        if k != m and sum((c[k] - mid[k]) * (c[m] - mid[m]) for c in cols) < 0:
            lo[k], hi[k] = hi[k], lo[k]
    best = _fit(cols, w or [1] * 16, hi, lo)
    for _ in range(3 if w else 0):
        if not best[0]:
            break
        aa = ab = bb = 0.0
        ac, bc = [0.0] * 3, [0.0] * 3
        for c, f, i in zip(cols, w, best[3]):
            t = (1.0, 0.0, 2 / 3, 1 / 3)[i]
            aa, ab, bb = aa + f * t * t, ab + f * t * (1 - t), bb + f * (1 - t) ** 2
            for k in range(3):
                ac[k] += f * t * c[k]
                bc[k] += f * (1 - t) * c[k]
        det = aa * bb - ab * ab
        if abs(det) < 1e-6:
            break
        e0 = [min(255, max(0, int((bb * u - ab * v) / det + .5))) for u, v in zip(ac, bc)]
        e1 = [min(255, max(0, int((aa * v - ab * u) / det + .5))) for u, v in zip(ac, bc)]
        new = _fit(cols, w, e0, e1)
        if new[0] >= best[0]:
            break
        best = new
    _, v0, v1, idx = best
    return struct.pack('<HHI', v0, v1, sum(i << 2 * k for k, i in enumerate(idx)))


def _alpha5(al):
    a0, a1 = max(al), min(al)
    if a0 == a1:
        return bytes((a0, a1)) + bytes(6)
    pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    bits = 0
    for i, a in enumerate(al):
        ds = [abs(a - p) for p in pal]
        bits |= ds.index(min(ds)) << (3 * i)
    return bytes((a0, a1)) + bits.to_bytes(6, 'little')


def encode(fmt, w, h, px):
    """px: bytearray RGBA w*h -> DXT3 / DXT5 blocks (identical blocks cached)."""
    out = bytearray()
    cache = {}
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = bytes(b''.join(px[4 * ((by + y) * w + bx):4 * ((by + y) * w + bx + 4)] for y in range(4)))
            e = cache.get(blk)
            if e is None:
                cols = [blk[4 * i:4 * i + 3] for i in range(16)]
                al = [blk[4 * i + 3] for i in range(16)]
                if fmt == 'dxt3':
                    a = bytearray(8)
                    for i, v in enumerate(al):
                        a[i // 2] |= ((v * 15 + 127) // 255) << (4 * (i & 1))
                    e = bytes(a) + _colour_block(cols, [max(8, v) for v in al])
                else:
                    e = _alpha5(al) + _colour_block(cols)
                if len(cache) < 200000:
                    cache[blk] = e
            out += e
    return bytes(out)


def mips(w, h, px, n):
    levels = [(w, h, px)]
    for _ in range(n - 1):
        nw, nh = w // 2, h // 2
        q = bytearray(nw * nh * 4)
        for y in range(nh):
            r0, r1 = 4 * (2 * y) * w, 4 * (2 * y + 1) * w
            for x in range(nw):
                o = 8 * x
                for c in range(4):
                    q[4 * (y * nw + x) + c] = (px[r0 + o + c] + px[r0 + o + 4 + c] + px[r1 + o + c] + px[r1 + o + 4 + c] + 2) // 4
        w, h, px = nw, nh, q
        levels.append((w, h, px))
    return levels


# ---------------------------------------------------------------- donor data
def donor_blend(dn):
    """-> (g1t bytes, entries, [weights() of each blend map], layer count)"""
    d = open(os.path.join(PC_GROUND, 'stage%02d.g1t' % dn), 'rb').read()
    ents = g1t_entries(d)
    bl = [e for e in ents if e[1] == 7]
    s = sdf.load(sdf.stock_path(dn))
    n = len(s.layers)
    assert len(bl) == (n + 2) // 3 and len(ents) == n + len(bl), (dn, len(ents), len(bl), n)
    return d, ents, [weights(dxt3_decode(e[2], e[3], d[e[5]:e[5] + e[2] * e[3]])) for e in bl], n


def weights(px):
    """A blend map with each colour times its alpha: what the engine gives the three layers."""
    out = bytearray(px)
    a = px[3::4]
    for c in range(3):
        out[c::4] = bytes((u * v + 127) // 255 for u, v in zip(px[c::4], a))
    return out


def blend_images(share, n, w, h, size):
    """Shares of the n layers (lists of w x h numbers, together 1) -> blend maps by DW6's rule, RGBA size x size: colour = share
    within the map, alpha = share of the map in steps of 1/15, all alphas of a texel together 1."""
    maps = [bytearray(size * size * 4) for _ in range((n + 2) // 3)]
    groups = [[(c, share[3 * m + c]) for c in range(3) if 3 * m + c < n] for m in range(len(maps))]
    for y in range(size):
        for x in range(size):
            i, o = min(y, h - 1) * w + min(x, w - 1), 4 * (y * size + x)       # outside the map: its edge
            part = [sum(t[i] for _, t in g) for g in groups]
            step = [int(15 * p + 1e-9) for p in part]
            for m in sorted(range(len(maps)), key=lambda m: step[m] - 15 * part[m])[:15 - sum(step)]:
                step[m] += 1
            for px, g, p, a in zip(maps, groups, part, step):
                if a:
                    for c, t in g:
                        px[o + c] = int(255 * t[i] / p + 0.5)
                    px[o + 3] = 17 * a
    # Colours run on a little where the share of a map ends (alpha 0), or the filter would draw dark borders there.
    for px in maps:
        have = {i for i in range(size * size) if px[4 * i + 3]}
        ring = have
        for _ in range(3):
            near = collections.defaultdict(list)
            for i in ring:
                x = i % size
                for j, ok in ((i - 1, x), (i + 1, x < size - 1), (i - size, i >= size), (i + size, i < size * (size - 1))):
                    if ok and j not in have:
                        near[j].append(i)
            for j, src in near.items():
                for c in range(3):
                    px[4 * j + c] = sum(px[4 * i + c] for i in src) // len(src)
            ring = set(near)
            have = have | ring
    return maps


def cell_targets(blend, tw, W, H):
    """Blend-map RGBA averaged over each cell's 2 x 2 texels -> [16 floats] per cell (row-major)."""
    out = []
    for z in range(H):
        for x in range(W):
            v = [0.0] * NCH
            for m, px in enumerate(blend):
                for dz in (0, 1):
                    o = 4 * ((2 * z + dz) * tw + 2 * x)
                    for c in range(4):
                        v[4 * m + c] += (px[o + c] + px[o + 4 + c]) / 4.0
            out.append(v)
    return out


def features(k, W, H):
    """PS2 features of map k per PC cell: (STEP code, briefing colour (r, g, b))."""
    import briefing
    s = ps2fmt.load(1144 + k)
    w, h = struct.unpack_from('<HH', s, 4)
    g = s[16:16 + w * h]
    assert (2 * w, 2 * h) == (W, H), ((w, h), (W, H))
    import stage_cells
    import terrain
    tw, th, tex = briefing.ps2_tim2(k)
    _, _, walk, _ = stage_cells.ps2_walk(k)
    px, pz, _, ys = terrain.ps2_world(k)          # PS2 vertex grid, PC row order (sentinels 0: relief only)
    out = []
    for z in range(H):
        code_row = (h - 1 - z // 2) * w
        v = min(th - 1, int((z + 0.5) * th / H))
        r = z // 2
        for x in range(W):
            u = min(tw - 1, int((x + 0.5) * tw / W))
            c = x // 2
            q = [ys[(r + a) * px + c + b] for a in (0, 1) for b in (0, 1)]
            q = [y for y in q if y] or [0.0]
            rel = max(q) - min(q)
            sl = 0 if rel < 150 else 1 if rel < 600 else 2
            out.append((g[code_row + x // 2], tex[v * tw + u][:3], 1 if walk[z * W + x] == 1 else 0, sl))
    return out


def _keys(f):
    code, (r, g, b), blk, sl = f
    return [(code, blk, sl, r >> 5, g >> 5, b >> 5), (code, blk, sl, r >> 6, g >> 6, b >> 6), (code, blk, sl),
            (code,), ()]


def train(feats, targets, idx):
    acc = collections.defaultdict(lambda: [0, [0.0] * NCH])
    for i in idx:
        for key in _keys(feats[i]):
            a = acc[key]
            a[0] += 1
            t = targets[i]
            s = a[1]
            for c in range(NCH):
                s[c] += t[c]
    return {k: (n, [v / n for v in s]) for k, (n, s) in acc.items()}


def predict(model, f, nmin=(4, 4, 4, 1, 1)):
    for key, m in zip(_keys(f), nmin):
        e = model.get(key)
        if e and e[0] >= m:
            return e[1], len(key)
    return [0.0] * NCH, -1


def smooth(W, H, vals, passes=SMOOTH):
    for _ in range(passes):
        out = []
        for z in range(H):
            for x in range(W):
                acc = [0.0] * NCH
                n = 0
                for dz in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        zz, xx = z + dz, x + dx
                        if 0 <= zz < H and 0 <= xx < W:
                            v = vals[zz * W + xx]
                            for c in range(NCH):
                                acc[c] += v[c]
                            n += 1
                out.append([a / n for a in acc])
        vals = out
    return vals


# ---------------------------------------------------------------- painting
def paint(k, dn, cx, cz, pv, rgba=None):
    """-> dict(cells_bits=[layer bits per cell], patch_layers=[...], g1t=bytes, low=bytes or None, stats=Counter)"""
    d, ents, blend, n = donor_blend(dn)
    donor = sdf.load(sdf.stock_path(dn))
    tw = ents[n][2]
    dW, dH = donor.L['cells_x'], donor.L['cells_z']
    stats = collections.Counter()
    model = train(features(dn, dW, dH), cell_targets(blend, tw, dW, dH), range(dW * dH))
    feats = features(k, cx, cz)
    vals = []
    for f in feats:
        v, lvl = predict(model, f)
        stats['bucket level %d' % lvl] += 1
        vals.append(v)
    vals = smooth(cx, cz, vals)
    # texel images: cells -> 2 texels each (bilinear between cell centres)
    w, h = min(tw, 2 * cx), min(tw, 2 * cz)
    place = [4 * (L // 3) + L % 3 for L in range(n)]
    share = [[0.0] * (w * h) for _ in range(n)]
    for ty in range(h):
        fz = min(cz - 1.0, max(0.0, (ty + 0.5) / 2.0 - 0.5))
        z0 = int(fz)
        z1 = min(cz - 1, z0 + 1)
        tz = fz - z0
        for tx in range(w):
            fx = min(cx - 1.0, max(0.0, (tx + 0.5) / 2.0 - 0.5))
            x0 = int(fx)
            x1 = min(cx - 1, x0 + 1)
            t = fx - x0
            a, b, c, e = vals[z0 * cx + x0], vals[z0 * cx + x1], vals[z1 * cx + x0], vals[z1 * cx + x1]
            v = [(a[j] * (1 - t) + b[j] * t) * (1 - tz) + (c[j] * (1 - t) + e[j] * t) * tz for j in place]
            most = max(v)
            v = [u if u >= WMIN or u == most else 0.0 for u in v]
            f = sum(v) or 1.0
            for L, u in enumerate(v):
                if u:
                    share[L][ty * w + tx] = u / f
    imgs = blend_images(share, n, w, h, tw)
    # SDFC layer bits (4 x 4 texel footprint) and SDFT
    bits = [0] * (cx * cz)
    for z in range(cz):
        for x in range(cx):
            bb = 0
            for L in range(n):
                px = imgs[L // 3]
                ch = L % 3
                hit = False
                for ty in range(max(0, 2 * z - 1), min(tw, 2 * z + 3)):
                    row = 4 * ty * tw
                    for tx in range(max(0, 2 * x - 1), min(tw, 2 * x + 3)):
                        if px[row + 4 * tx + ch] > 8 and px[row + 4 * tx + 3]:
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    bb |= 1 << L
            if not bb:   # every solid stock cell has a layer: take the strongest
                v = vals[z * cx + x]
                bb = 1 << max(range(n), key=lambda L: v[4 * (L // 3) + L % 3])
                stats['cells given their strongest layer'] += 1
            bits[z * cx + x] = bb
    rank = collections.defaultdict(list)
    for pl in donor.patch_layers:
        for i, L in enumerate(pl):
            rank[L].append(i / max(1, len(pl) - 1))
    order = sorted(range(n), key=lambda L: (sum(rank[L]) / len(rank[L]) if rank[L] else 2.0, L))
    npx, npz = cx // (pv - 1), cz // (pv - 1)
    patch_layers = []
    for pz in range(npz):
        for px_ in range(npx):
            used = 0
            for z in range(pz * (pv - 1), (pz + 1) * (pv - 1)):
                for x in range(px_ * (pv - 1), (px_ + 1) * (pv - 1)):
                    used |= bits[z * cx + x]
            patch_layers.append(tuple(L for L in order if used >> L & 1))
    stats['layers per patch max'] = max(len(p) for p in patch_layers)
    stats['layers per patch min'] = min(len(p) for p in patch_layers)
    # the stage g1t: donor layers, new blend maps
    g = bytearray(d)
    for m, e in enumerate(ents[n:]):
        h0, fid, w, hh, nm, do, ds = e
        data = b''.join(encode('dxt3', lw, lh, lp) for lw, lh, lp in mips(w, hh, imgs[m], nm))
        assert len(data) == ds, (len(data), ds)
        g[do:do + ds] = data
    # far ground: the textured low bake from the blend maps as encoded (bake_low_detail, ps2_maps.md §20; the
    # flat-colour bake_low() below made the distant ground of maps 24-28 a wash)
    g2 = bytes(g)
    e2 = g1t_entries(g2)
    dec = [weights(dxt3_decode(e[2], e[3], g2[e[5]:e[5] + e[2] * e[3]])) for e in e2[n:]]
    low = bake_low_detail(dn, g2, e2, n, dec, e2[n][2], cx, cz, stats=stats)
    return dict(cells_bits=bits, patch_layers=patch_layers, g1t=bytes(g), low=low, stats=stats, imgs=imgs, tw=tw,
                vals=vals, n=n)


def _lsq(rows, ncol):
    ata = [[0.0] * ncol for _ in range(ncol)]
    atb = [[0.0] * 3 for _ in range(ncol)]
    for a, b in rows:
        for i in range(ncol):
            if a[i]:
                for j in range(ncol):
                    ata[i][j] += a[i] * a[j]
                for j in range(3):
                    atb[i][j] += a[i] * b[j]
    for i in range(ncol):
        ata[i][i] += 1e-3
    out = []
    for c in range(3):
        m = [list(ata[i]) + [atb[i][c]] for i in range(ncol)]
        for col in range(ncol):
            piv = max(range(col, ncol), key=lambda r: abs(m[r][col]))
            m[col], m[piv] = m[piv], m[col]
            for r in range(ncol):
                if r != col and m[col][col]:
                    f = m[r][col] / m[col][col]
                    m[r] = [x - f * y for x, y in zip(m[r], m[col])]
        out.append([m[i][ncol] / m[i][i] if m[i][i] else 0.0 for i in range(ncol)])
    return out


def _cell_shade(s, x, z):
    W = s.L['cells_x'] + 1
    q = [s.rgba[(z + a) * W + x + b] for a in (0, 1) for b in (0, 1)]
    return [sum(v[c] for v in q) / (4 * 255.0) for c in range(3)]


def bake_low(dn, d, ents, n, blend, tw, donor, vals, cx, cz, rgba, stats):
    """Fit c_L (per layer colour) on the donor's low bake, then bake the new map. rgba: new SDFV colours or None."""
    lo_path = os.path.join(PC_GROUND, 'stage%02dlow.g1t' % dn)
    ld = open(lo_path, 'rb').read()
    le = g1t_entries(ld)[0]
    _, fid, LW, LH, nm, do, ds = le
    assert fid == 8
    lpx = g1t_dump.decode('dxt5', LW, LH, ld[do:do + LW * LH])
    dW, dH = donor.L['cells_x'], donor.L['cells_z']
    tg = cell_targets(blend, tw, dW, dH)
    rows = []
    for z in range(0, dH, 2):
        for x in range(0, dW, 2):
            u, v = int((x + 0.5) * LW / dW), int((z + 0.5) * LH / dH)
            o = 4 * (v * LW + u)
            w_ = [tg[z * dW + x][4 * (L // 3) + L % 3] / 255.0 for L in range(n)]
            rows.append((w_ + [1.0], lpx[o:o + 3]))
    C = _lsq(rows, n + 1)
    err = sum(abs(sum(C[c][i] * a[i] for i in range(n + 1)) - b[c]) for a, b in rows for c in range(3)) / (3 * len(rows))
    stats['low fit mean abs err'] = round(err, 1)
    if rgba is None:
        return None
    alpha = int(round(sum(lpx[3::4 * 97]) / len(lpx[3::4 * 97])))   # stock low alpha is low (16-28 on map 4):
    stats['low alpha (donor mean)'] = alpha                           # its use is unknown, keep the donor's mean
    cell = []
    for z in range(cz):
        for x in range(cx):
            val = vals[z * cx + x]
            a = [val[4 * (L // 3) + L % 3] / 255.0 for L in range(n)] + [1.0]
            cell.append([sum(C[c][i] * a[i] for i in range(n + 1)) for c in range(3)])
    out = bytearray(LW * LH * 4)
    for v in range(LH):     # bilinear between cell centres
        fz = min(cz - 1.0, max(0.0, (v + 0.5) * cz / LH - 0.5))
        z0 = int(fz)
        z1 = min(cz - 1, z0 + 1)
        tz = fz - z0
        for u in range(LW):
            fx = min(cx - 1.0, max(0.0, (u + 0.5) * cx / LW - 0.5))
            x0 = int(fx)
            x1 = min(cx - 1, x0 + 1)
            t = fx - x0
            A, B_, Cc, D = cell[z0 * cx + x0], cell[z0 * cx + x1], cell[z1 * cx + x0], cell[z1 * cx + x1]
            o = 4 * (v * LW + u)
            for c in range(3):
                out[o + c] = max(0, min(255, int((A[c] * (1 - t) + B_[c] * t) * (1 - tz) + (Cc[c] * (1 - t) + D[c] * t) * tz)))
            out[o + 3] = alpha
    data = b''.join(encode('dxt5', lw, lh, lp) for lw, lh, lp in mips(LW, LH, out, nm))
    assert len(data) == ds
    return ld[:do] + data + ld[do + ds:]


# ---------------------------------------------------------------- low bake with texture detail (ps2_maps.md §20)
# Beyond about 6,000-7,250 units the engine draws the ground with stageNNlow.g1t only (g_vLowTexBlendDistance,
# FUN_004aea90; Landscape+0x20 = 30 cells). bake_low() above gives one flat colour per cell: neighbour |d| 0.1-0.4
# against 7-11 on stock, so far ground on maps 24-28 is a smooth wash and the 6-7k ring pops. bake_low_detail()
# composites the donor's real layer textures, tiled at LOW_PERIOD world units and box-filtered to the texel, with
# the painted blend maps' weights at texel resolution; per-channel gain/offset and alpha (stock alpha ~ luminance,
# r = 0.97 on map 4) are fitted on the donor's own low bake. The stock bake's grain is not phase-coherent with any
# tiling of its layers (high-pass r <= 0.04 for periods 250-8,000), so only its statistics are matched.
LOW_PERIOD = 4000.0   # layer tile in the bake, world units: the donor rebuilt from its own blend maps looks closest
                      # to its stock bake at 2,000-4,000 (crops compared by eye; 1,000 gives a fine regular grain)


def layer_images(d, ents, n):
    """-> [(w, h, RGBA bytes)] level 0 of each ground layer."""
    out = []
    for e in ents[:n]:
        h0, fid, w, hh, nm, do, ds = e
        fmt = {8: 'dxt5', 6: 'dxt1'}[fid]
        bs = 16 if fmt == 'dxt5' else 8
        out.append((w, hh, bytes(g1t_dump.decode(fmt, w, hh, d[do:do + (w // 4) * (hh // 4) * bs]))))
    return out


def _box(w, h, px, f):
    nw, nh = max(1, w // f), max(1, h // f)
    out = [None] * (nw * nh)
    k = 1.0 / (f * f)
    for y in range(nh):
        for x in range(nw):
            r = g = b = 0
            for yy in range(y * f, y * f + f):
                o = 4 * (yy * w + x * f)
                for xx in range(f):
                    q = o + 4 * xx
                    r += px[q]
                    g += px[q + 1]
                    b += px[q + 2]
            out[y * nw + x] = (r * k, g * k, b * k)
    return nw, nh, out


class _LowComp:
    """Composite of tiled layer textures weighted by blend maps, at low-bake texel resolution."""

    def __init__(self, layers, blend, tw, n, cx, cz, LW, LH, period):
        self.n, self.blend, self.tw = n, blend, tw
        self.Wu, self.Hu, self.LW, self.LH, self.P = cx * 250.0, cz * 250.0, LW, LH, float(period)
        tpx = layers[0][0] * (self.Wu / LW) / self.P   # layer texels per low texel
        f = 1
        while f * 2 <= tpx and f < 64:
            f *= 2
        self.tex = [_box(w, h, px, f) for w, h, px in layers]
        self.mean = [tuple(sum(c[i] for c in t[2]) / len(t[2]) for i in range(3)) for t in self.tex]

    def texel(self, u, v):
        X = (u + 0.5) / self.LW * self.Wu
        Z = (v + 0.5) / self.LH * self.Hu
        tx, ty = X / 125.0 - 0.5, Z / 125.0 - 0.5   # blend maps: 2 texels per cell from texel 0, rows +z
        x0, y0 = int(math.floor(tx)), int(math.floor(ty))
        fx, fy = tx - x0, ty - y0
        tw = self.tw
        xa, xb = min(tw - 1, max(0, x0)), min(tw - 1, max(0, x0 + 1))
        ya, yb = min(tw - 1, max(0, y0)), min(tw - 1, max(0, y0 + 1))
        corners = ((4 * (ya * tw + xa), (1 - fx) * (1 - fy)), (4 * (ya * tw + xb), fx * (1 - fy)),
                   (4 * (yb * tw + xa), (1 - fx) * fy), (4 * (yb * tw + xb), fx * fy))
        r = g = b = s = 0.0
        for L in range(self.n):
            px = self.blend[L // 3]
            ch = L % 3
            w = sum(px[o + ch] * k for o, k in corners)
            if w <= 0:
                continue
            lw, lh, img = self.tex[L]
            c = img[(int(Z / self.P * lh) % lh) * lw + int(X / self.P * lw) % lw]
            r += c[0] * w
            g += c[1] * w
            b += c[2] * w
            s += w
        if s <= 0:
            return self.mean[0], self.mean[0]
        lr = lg = lb = 0.0
        for L in range(self.n):   # the same weights on the layers' mean colours: the smooth part
            w = sum(self.blend[L // 3][o + L % 3] * k for o, k in corners)
            if w > 0:
                m = self.mean[L]
                lr += m[0] * w
                lg += m[1] * w
                lb += m[2] * w
        return (r / s, g / s, b / s), (lr / s, lg / s, lb / s)


def _lum(c):
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def _apply_low(c, gain, m):
    full, sm = c
    return tuple(gain[ch][0] * (sm[ch] + m * (full[ch] - sm[ch])) + gain[ch][1] for ch in range(3))


def _fit_line(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return a, my - a * mx


def fit_low_detail(dn, crops=8, size=32):
    """Fit the period, per-channel gain/offset and alpha on donor dn's own stock low bake.
    -> dict(period, gain=[(a, b)] x 3, alpha=(a, b), stats)"""
    d, ents, blend, n = donor_blend(dn)
    s = sdf.load(sdf.stock_path(dn))
    cx, cz = s.L['cells_x'], s.L['cells_z']
    tw = ents[n][2]
    layers = layer_images(d, ents, n)
    ld = open(os.path.join(PC_GROUND, 'stage%02dlow.g1t' % dn), 'rb').read()
    _, fid, LW, LH, nm, do, ds = g1t_entries(ld)[0]
    lpx = g1t_dump.decode('dxt5', LW, LH, ld[do:do + LW * LH])
    # crops on a grid inside the painted area
    us = [int((i + 0.5) * LW / crops) - size // 2 for i in range(crops)]
    vs = [int((j + 0.5) * LH / crops) - size // 2 for j in range(crops)]
    pts = [(u + i, v + j) for u in us for v in vs for j in range(size) for i in range(size)]
    stock = [tuple(lpx[4 * (v * LW + u) + c] for c in range(4)) for u, v in pts]

    def nd(vals):   # mean |d| between horizontal neighbours inside the crops
        t = c = 0
        for k in range(len(pts) - 1):
            if pts[k + 1][0] == pts[k][0] + 1 and pts[k + 1][1] == pts[k][1]:
                t += abs(_lum(vals[k]) - _lum(vals[k + 1]))
                c += 1
        return t / c

    def block_err(vals):   # mean abs error of 8 x 8 block means (low-pass agreement), luminance
        acc = collections.defaultdict(lambda: [0.0, 0.0, 0])
        for k, (u, v) in enumerate(pts):
            a = acc[(u // 8, v // 8)]
            a[0] += _lum(vals[k])
            a[1] += _lum(stock[k])
            a[2] += 1
        return sum(abs(a[0] - a[1]) / a[2] for a in acc.values()) / len(acc)

    target = nd(stock)
    P = LOW_PERIOD
    comp = _LowComp(layers, blend, tw, n, cx, cz, LW, LH, P)
    cs = [comp.texel(u, v) for u, v in pts]
    # per channel, match the mean and spread of the composite to the stock bake (a least-squares slope would
    # shrink the contrast: the grain is not phase-coherent, so it only adds noise to the fit)
    gain = []
    for ch in range(3):
        xs = [c[0][ch] for c in cs]
        ys = [t[ch] for t in stock]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs) / len(xs))
        sy = math.sqrt(sum((y - my) ** 2 for y in ys) / len(ys))
        g = sy / sx if sx else 1.0
        gain.append((g, my - g * mx))
    out = [_apply_low(c, gain, 1.0) for c in cs]
    la = [_lum(t) for t in stock]
    al = [t[3] for t in stock]
    alpha = _fit_line(la, al)
    ma, mb = sum(la) / len(la), sum(al) / len(al)
    ra = sum((x - ma) * (y - mb) for x, y in zip(la, al)) / math.sqrt(
        max(1e-9, sum((x - ma) ** 2 for x in la) * sum((y - mb) ** 2 for y in al)))
    if ra < 0.5:   # alpha does not follow luminance on this donor: keep its mean
        alpha = (0.0, mb)
    flat = [tuple(sum(t[ch] for t in stock) / len(stock) for ch in range(3))] * len(stock)
    stats = {'period': P, 'neighbour |d| stock': round(target, 2), 'neighbour |d| detail': round(nd(out), 2),
             'neighbour |d| smooth only': round(nd([_apply_low(c, gain, 0.0) for c in cs]), 2),
             'block err detail': round(block_err(out), 2), 'block err constant': round(block_err(flat), 2),
             'alpha~lum r': round(ra, 3), 'gain': [tuple(round(x, 3) for x in g) for g in gain],
             'alpha': tuple(round(x, 3) for x in alpha)}
    m = 1.0
    return {'period': P, 'detail': m, 'gain': gain, 'alpha': alpha, 'stats': stats}


def bake_low_detail(dn, d, ents, n, blend, tw, cx, cz, fit=None, stats=None):
    """-> stageNNlow.g1t bytes for a map whose blend maps are `blend` (weights(), of the ones written to its
    stageNN.g1t) over cx x cz cells, with donor dn's layers and low-bake header."""
    fit = fit or fit_low_detail(dn)
    if stats is not None:
        for key, v in fit['stats'].items():   # not update(): paint() passes a Counter, which would add
            stats['low ' + key] = v
    ld = open(os.path.join(PC_GROUND, 'stage%02dlow.g1t' % dn), 'rb').read()
    _, fid, LW, LH, nm, do, ds = g1t_entries(ld)[0]
    assert fid == 8
    comp = _LowComp(layer_images(d, ents, n), blend, tw, n, cx, cz, LW, LH, fit['period'])
    (ga, gb), (gga, ggb), (ba, bb) = fit['gain']
    aa, ab = fit['alpha']
    m = fit['detail']
    out = bytearray(LW * LH * 4)
    for v in range(LH):
        row = 4 * v * LW
        for u in range(LW):
            (fr, fg, fb), (sr, sg, sb) = comp.texel(u, v)
            r = max(0, min(255, int(ga * (sr + m * (fr - sr)) + gb + 0.5)))
            g = max(0, min(255, int(gga * (sg + m * (fg - sg)) + ggb + 0.5)))
            b = max(0, min(255, int(ba * (sb + m * (fb - sb)) + bb + 0.5)))
            o = row + 4 * u
            out[o] = r
            out[o + 1] = g
            out[o + 2] = b
            out[o + 3] = max(0, min(255, int(aa * _lum((r, g, b)) + ab + 0.5)))
    data = b''.join(encode('dxt5', lw, lh, lp) for lw, lh, lp in mips(LW, LH, out, nm))
    assert len(data) == ds
    return ld[:do] + data + ld[do + ds:]


def rebake_low(k):
    """Rewrite stageNNlow.g1t of new map k (23-27) from its built stageNN.g1t / stageNN.sdf in OUT_DIR. Nothing
    else changes. -> (path, stats)"""
    import sdf_compile
    nn, dn = sdf_compile.NEW_MAPS[k]
    s = sdf.load(os.path.join(OUT_DIR, 'stage%02d.sdf' % nn))
    cx, cz = s.L['cells_x'], s.L['cells_z']
    d0, ents0, _, n = donor_blend(dn)
    g = open(os.path.join(OUT_DIR, 'stage%02d.g1t' % nn), 'rb').read()
    ents = g1t_entries(g)
    assert g[:ents[n][0]] == d0[:ents0[n][0]], 'stage%02d.g1t layers differ from donor %d' % (nn, dn)
    blend = [weights(dxt3_decode(e[2], e[3], g[e[5]:e[5] + e[2] * e[3]])) for e in ents[n:]]
    stats = {}
    low = bake_low_detail(dn, g, ents, n, blend, ents[n][2], cx, cz, stats=stats)
    p = os.path.join(OUT_DIR, 'stage%02dlow.g1t' % nn)
    with open(p, 'wb') as f:
        f.write(low)
    return p, stats


# ---------------------------------------------------------------- checks / previews
def validate(dns=(4, 1, 9, 10, 11)):
    print('Hold-out on stock maps: train on the west half (x < W/2), predict the east half from its PS2 features.')
    print('map | channel mean abs err: model / code only / global | dominant layer agreement: model / code / global')
    for dn in dns:
        d, ents, blend, n = donor_blend(dn)
        s = sdf.load(sdf.stock_path(dn))
        W, H = s.L['cells_x'], s.L['cells_z']
        tw = ents[n][2]
        F = features(dn, W, H)
        T = cell_targets(blend, tw, W, H)
        tr = [i for i in range(W * H) if i % W < W // 2]
        te = [i for i in range(W * H) if i % W >= W // 2]
        model = train(F, T, tr)
        res = []
        for mode in ('model', 'code', 'global'):
            e = agree = 0
            for i in te:
                if mode == 'model':
                    p = predict(model, F[i])[0]
                elif mode == 'code':
                    p = model.get((F[i][0],), model[()])[1]
                else:
                    p = model[()][1]
                e += sum(abs(p[4 * (L // 3) + L % 3] - T[i][4 * (L // 3) + L % 3]) for L in range(n)) / n
                dom = lambda v: max(range(n), key=lambda L: v[4 * (L // 3) + L % 3])  # noqa: E731
                agree += dom(p) == dom(T[i])
            res.append((e / len(te), agree / len(te)))
        print('%2d | %.1f / %.1f / %.1f | %.3f / %.3f / %.3f' % (dn, res[0][0], res[1][0], res[2][0], res[0][1], res[1][1],
                                                               res[2][1]))


def layer_colours(d, ents, n):
    out = []
    for e in ents[:n]:
        h0, fid, w, hh, nm, do, ds = e
        fmt = {8: 'dxt5', 6: 'dxt1'}[fid]
        # smallest mip >= 4: average it
        o, lw, lh = do, w, hh
        bs = 16 if fmt == 'dxt5' else 8
        for _ in range(nm - 1):
            o += max(1, lw // 4) * max(1, lh // 4) * bs
            lw, lh = lw // 2, lh // 2
        px = g1t_dump.decode(fmt, lw, lh, d[o:o + max(1, lw // 4) * max(1, lh // 4) * bs])
        out.append(tuple(sum(px[i + c] for i in range(0, len(px), 4)) / (len(px) / 4) for c in range(3)))
    return out


def composite(W, H, getw, cols, n):
    px = bytearray(W * H * 4)
    for i in range(W * H):
        w_ = getw(i)
        acc = [0.0, 0.0, 0.0]
        for L in range(n):
            acc = [acc[c] + cols[L][c] * w_[L] / 255.0 for c in range(3)]
        z, x = divmod(i, W)
        o = 4 * ((H - 1 - z) * W + x)   # north up
        px[o:o + 4] = bytes(min(255, int(v)) for v in acc) + b'\xff'
    return px


def preview(k):
    import briefing
    import sdf_compile
    nn, dn = sdf_compile.NEW_MAPS[k]
    d, ents, blend, n = donor_blend(dn)
    cols = layer_colours(d, ents, n)
    pdir = os.path.join(OUT_DIR, 'paint')
    os.makedirs(pdir, exist_ok=True)
    s = sdf.load(os.path.join(OUT_DIR, 'stage%02d.sdf' % nn))
    cx, cz = s.L['cells_x'], s.L['cells_z']
    tw = ents[n][2]
    old = cell_targets(blend, tw, cx, cz)
    pngio.write_png(os.path.join(pdir, 'stage%02d_donor_crop.png' % nn), cx, cz,
                    composite(cx, cz, lambda i: [old[i][4 * (L // 3) + L % 3] for L in range(n)], cols, n))
    g = open(os.path.join(OUT_DIR, 'stage%02d.g1t' % nn), 'rb').read()
    ne = g1t_entries(g)
    nb = [weights(dxt3_decode(e[2], e[3], g[e[5]:e[5] + e[2] * e[3]])) for e in ne[n:]]
    new = cell_targets(nb, tw, cx, cz)
    pngio.write_png(os.path.join(pdir, 'stage%02d_painted.png' % nn), cx, cz,
                    composite(cx, cz, lambda i: [new[i][4 * (L // 3) + L % 3] for L in range(n)], cols, n))
    w, h, tex = briefing.ps2_tim2(k)
    px = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            px[4 * ((h - 1 - y) * w + x):4 * ((h - 1 - y) * w + x) + 4] = bytes(tex[y * w + x][:3]) + b'\xff'
    pngio.write_png(os.path.join(pdir, 'stage%02d_ps2_briefing.png' % nn), w, h, px)
    lo = open(os.path.join(OUT_DIR, 'stage%02dlow.g1t' % nn), 'rb').read()
    e = g1t_entries(lo)[0]
    lp = g1t_dump.decode('dxt5', e[2], e[3], lo[e[5]:e[5] + e[2] * e[3]])
    sm = bytearray(256 * 256 * 4)
    for y in range(256):
        for x in range(256):
            o = 4 * ((y * e[3] // 256) * e[2] + x * e[2] // 256)
            sm[4 * ((255 - y) * 256 + x):4 * ((255 - y) * 256 + x) + 4] = bytes(lp[o:o + 3]) + b'\xff'
    pngio.write_png(os.path.join(pdir, 'stage%02d_low.png' % nn), 256, 256, sm)
    print('k=%d: previews in %s (north up)' % (k, pdir))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else ''
    if cmd == 'validate':
        validate(tuple(int(x) for x in a[1:]) or (4, 1, 9, 10, 11))
    elif cmd == 'preview':
        for k in [int(x) for x in a[1:]] or (23, 24, 25, 26, 27):
            preview(k)
    elif cmd == 'lowfit':
        for dn in [int(x) for x in a[1:]] or (4, 1, 9, 10, 11):
            print(dn, fit_low_detail(dn)['stats'])
    elif cmd == 'low':
        for k in [int(x) for x in a[1:]] or (23, 24, 25, 26, 27):
            p, st = rebake_low(k)
            print('k=%d: %s %s' % (k, p, st))
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
