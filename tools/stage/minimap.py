"""PC minimap `ui/minimap/mmNN.lzp` for the PS2-only maps 23-27 (PC maps 24-28), from the PS2 minimap.

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I minimap.py build [K ...]    write ps2_KK/mmNN.lzp (+ mmNN.png preview), default 23-27
    python -I minimap.py validate         writer round trip on the 23 stock files, PS2 registration,
                                          alpha rule against the stock walk masks
    python -I minimap.py glyphs           stamp the camp glyphs into the built mmNN.lzp (all five maps; build
                                          does it too), write src/game/ps2maps_glyphs.inc, then check
    python -I minimap.py glyphs check     offline composite + checks only (ps2_KK/mmNN-bases.png)

PC format (loader FUN_00561170, archive 0x9B + map; docs/re/ps2_maps.md §9, §13):
  one LZP2 block holding the whole G1T, no 0x800 padding after the last block;
  G1T "GT1G0500", one texture, format 0x01 8888, bytes B, G, R, A (stock R correlates with the PS2 art's B at
  0.83-0.93 and B with its R; the 2026-12-13 files were written R, G, B and showed blue land in game),
  power-of-two size >= the cell grid;
  the map is drawn at texel (0, 0) with 1 texel per cell, row = cell row (+z), not flipped; alpha is
  0 or 255 and 255 means walkable (stock alpha>0 vs NoEnter code != 1: 0.92-0.99 on 21 of 23 maps).
  The rest of the texture is an atlas of per-base and gimmick glyphs, addressed through the exe tables
  0x753B70 (per map: n gimmick glyphs, n base glyphs, map rect, first gimmick rect, first base rect,
  f32 cells w, h) and 0x713910 (rects {u16 0, u16 sub, u16 x, y, w, h, tex w, tex h}, 272 entries).
  Each new map's art reuses a stock map rect with the same W, H, TW, TH (src/game/ps2maps.cpp kNew.mm_rect;
  map_extension.md), so the texture size below follows that rect, not just the next power of two. Its base
  glyphs (stamp_glyphs, §19) go in the free area; their rects and positions are appended past 271 in the DLL's
  relocated copies of 0x713910 / 0x7655E8 (src/game/ps2maps_glyphs.inc, written here). No gimmick glyphs.
PS2: entry 976+k, one 256 x 256 8-bit TIM2 covering the whole map stretched (u = x * 256 / W,
  v = z * 256 / H, no flip; registered against the walk mask on maps 1, 4, 9, 17). That is a baked ground
  render, not the map art. The art is entry 1445 (`MMAP`): 28 TIM2 256^2 8-bit pictures, picture k = PS2 map k,
  1 px per PS2 cell (2 x 2 PC cells), bottom-anchored: PC cell (x, z) = picture (x / 2, z / 2 + 256 - H / 2),
  not flipped (stock alpha agreement 0.95-0.98 on maps 1, 4, 6, 13). The build uses it (mmap_art): Scale2x,
  alpha = the art's own alpha, colour = an affine fit of the stock PC colours on the PS2 art (maps 0-17).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sdf  # noqa: E402
ROOT = sdf.ROOT
for _p in ('tools/ps2', 'tools/g1t', 'tools/ui', 'tools/linkdata'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), _p))
import ps2fmt  # noqa: E402
import tim2png  # noqa: E402
import g1t_dump  # noqa: E402
import lzp2  # noqa: E402
import pngio  # noqa: E402
import stage_cells  # noqa: E402

PC_MM = os.path.join(ROOT, 'extracted', 'pc', 'ui', 'minimap')
NEW = (23, 24, 25, 26, 27)


def pow2(n):
    p = 1
    while p < n:
        p *= 2
    return p


def g1t_rgba8(w, h, rgba):
    """Single-texture G1T, RGBA8, no mips, laid out exactly like the stock minimaps."""
    assert len(rgba) == w * h * 4
    dims = (w.bit_length() - 1) | ((h.bit_length() - 1) << 4)
    tex = bytes((0x10, 0x01, dims, 0)) + b'\x00\x10\x01\x00' + bytes(rgba)
    head = b'GT1G0500' + struct.pack('<5I', 0x24 + len(tex), 0x20, 1, 0, 0) + struct.pack('<II', 1, 4)
    return head + tex


def lzp_wrap(g1t):
    """One LZP2 block, trailing pad removed (stock minimaps end right after the payload)."""
    packed = lzp2.compress(g1t, block_size=len(g1t))
    zsize = struct.unpack_from('<I', packed, 12)[0]
    packed = packed[:16 + zsize]
    assert g1t_dump.unwrap(packed) == g1t
    return packed


def ps2_rgb(k, W, H):
    w, h, rgba, info = next(tim2png.pictures(ps2fmt.load(976 + k)))
    out = bytearray(W * H * 3)
    for z in range(H):
        v = (z + 0.5) * h / H - 0.5
        v0 = max(0, min(h - 1, int(v // 1)))
        v1 = min(h - 1, v0 + 1)
        fv = min(1.0, max(0.0, v - v0))
        for x in range(W):
            u = (x + 0.5) * w / W - 0.5
            u0 = max(0, min(w - 1, int(u // 1)))
            u1 = min(w - 1, u0 + 1)
            fu = min(1.0, max(0.0, u - u0))
            for c in range(3):
                a = rgba[4 * (v0 * w + u0) + c] * (1 - fu) + rgba[4 * (v0 * w + u1) + c] * fu
                b = rgba[4 * (v1 * w + u0) + c] * (1 - fu) + rgba[4 * (v1 * w + u1) + c] * fu
                out[3 * (z * W + x) + c] = int(round(a * (1 - fv) + b * fv))
    return out


MMAP_ENTRY = 1445


def mmap_picture(k):
    """PS2 entry 1445 picture k -> (w, h, rgba): the pause-screen / minimap art of PS2 map k."""
    d = ps2fmt.load(MMAP_ENTRY)
    assert d[:4] == b'MMAP'
    offs = []
    p = d.find(b'TIM2')
    while p >= 0:
        offs.append(p)
        p = d.find(b'TIM2', p + 4)
    assert len(offs) == 28, len(offs)
    w, h, rgba, info = next(tim2png.pictures(d[offs[k]:]))
    return w, h, rgba


def scale2x(w, h, px):
    """EPX / Scale2x of a list of colour tuples: 2x without new colours (flat-colour map art)."""
    def g(x, y):
        return px[min(h - 1, max(0, y)) * w + min(w - 1, max(0, x))]
    out = [None] * (4 * w * h)
    W2 = 2 * w
    for y in range(h):
        for x in range(w):
            P, A, B, C, D = g(x, y), g(x, y - 1), g(x + 1, y), g(x - 1, y), g(x, y + 1)
            e0 = A if C == A and C != D and A != B else P
            e1 = B if A == B and A != C and B != D else P
            e2 = C if D == C and D != B and C != A else P
            e3 = D if B == D and B != A and D != C else P
            o = 2 * y * W2 + 2 * x
            out[o], out[o + 1], out[o + W2], out[o + W2 + 1] = e0, e1, e2, e3
    return out


def mmap_cells(k, W, H):
    """PS2 art of map k on the PC cell grid: [(r, g, b, a)] row-major, W x H (Scale2x, bottom-anchored)."""
    w, h, rgba = mmap_picture(k)
    up = scale2x(w, h, [tuple(rgba[4 * i:4 * i + 4]) for i in range(w * h)])
    z0 = 2 * h - H   # = 2 * (256 - H / 2)
    out = []
    for z in range(H):
        row = (z + z0) * 2 * w
        out += [up[row + x] if 0 <= z + z0 < 2 * h else (0, 0, 0, 0) for x in range(W)]
    return out


def _stock_rgba(k):
    g = g1t_dump.unwrap(open(os.path.join(PC_MM, 'mm%02d.lzp' % k), 'rb').read())
    _, fid, fmt, TW, TH, data = next(g1t_dump.textures(g))
    return TW, TH, data


def colour_fit(maps=range(18), step=2):
    """Least squares PC (R, G, B) = M (r, g, b, 1) of the PS2 art, over the cells opaque in both, on the stock maps.
    Stock bytes are B, G, R. -> (3 x 4 matrix, rms per channel, samples)."""
    ata = [[0.0] * 4 for _ in range(4)]
    atb = [[0.0] * 3 for _ in range(4)]
    rows = []
    for k in maps:
        TW, TH, p = _stock_rgba(k)
        W, H, _ = stage_cells.stock(k, 'NoEnter')
        art = mmap_cells(k, W, H)
        for z in range(0, H, step):
            for x in range(0, W, step):
                c = art[z * W + x]
                o = 4 * (z * TW + x)
                if c[3] and p[o + 3]:
                    a = (c[0], c[1], c[2], 1.0)
                    b = (p[o + 2], p[o + 1], p[o])
                    rows.append((a, b))
                    for i in range(4):
                        for j in range(4):
                            ata[i][j] += a[i] * a[j]
                        for j in range(3):
                            atb[i][j] += a[i] * b[j]
    M = [_solve4(ata, [atb[i][c] for i in range(4)]) for c in range(3)]
    rms = [(sum((sum(M[c][i] * a[i] for i in range(4)) - b[c]) ** 2 for a, b in rows) / len(rows)) ** .5
           for c in range(3)]
    return M, rms, len(rows)


def _solve4(A, b):
    n = 4
    m = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def colour_lut(maps=range(18), min_n=8):
    """PS2 art colour -> stock PC colour, learned per exact PS2 colour (the art is 8-bit palettised, so the PS2
    colours are a few hundred flat classes) on the stock maps: the most common PC colour (5-bit buckets) among
    the cells opaque in both, averaged within its bucket. The stock art is flat-colour too, so the mode keeps it
    crisp where the affine colour_fit() blurs classes together (dark, muddy maps; user 2026-12-19).
    -> ({ps2 rgb: pc rgb}, samples)."""
    acc = {}
    n = 0
    for k in maps:
        TW, TH, p = _stock_rgba(k)
        W, H, _ = stage_cells.stock(k, 'NoEnter')
        art = mmap_cells(k, W, H)
        for z in range(H):
            for x in range(W):
                c = art[z * W + x]
                o = 4 * (z * TW + x)
                if c[3] and p[o + 3]:
                    pc = (p[o + 2], p[o + 1], p[o])
                    h = acc.setdefault(c[:3], {})
                    b = h.setdefault((pc[0] >> 3, pc[1] >> 3, pc[2] >> 3), [0, 0, 0, 0])
                    b[0] += pc[0]
                    b[1] += pc[1]
                    b[2] += pc[2]
                    b[3] += 1
                    n += 1
    lut = {}
    for key, h in acc.items():
        if sum(b[3] for b in h.values()) < min_n:
            continue
        b = max(h.values(), key=lambda v: v[3])
        lut[key] = tuple(int(round(b[i] / b[3])) for i in range(3))
    return lut, n


_FIT = None
_LUT = None


def mmap_art(k, W, H):
    """-> W x H [(R, G, B, A)] in display colours: the PS2 art recoloured by colour_lut() (the nearest learned PS2
    colour within 24 RGB units), else by the affine colour_fit(); alpha 0 / 255."""
    global _FIT, _LUT
    if _FIT is None:
        _FIT = colour_fit()
        print('  colour fit on stock maps 0-17 (%d samples): rms R %.1f G %.1f B %.1f' % ((_FIT[2],) + tuple(_FIT[1])))
        _LUT = colour_lut()
        print('  colour table on stock maps 0-17: %d PS2 colours from %d samples' % (len(_LUT[0]), _LUT[1]))
    M = _FIT[0]
    lut = _LUT[0]
    keys = list(lut)
    memo = {}
    used = [0, 0]
    out = []
    for c in mmap_cells(k, W, H):
        if not c[3]:
            out.append((0, 0, 0, 0))
            continue
        key = c[:3]
        if key not in memo:
            best = min(keys, key=lambda q: sum((q[i] - key[i]) ** 2 for i in range(3)))
            if sum((best[i] - key[i]) ** 2 for i in range(3)) <= 24 * 24:
                memo[key] = (lut[best], 0)
            else:
                a = (key[0], key[1], key[2], 1.0)
                memo[key] = (tuple(max(0, min(255, int(round(sum(M[j][i] * a[i] for i in range(4))))))
                                   for j in range(3)), 1)
        col, src = memo[key]
        used[src] += 1
        out.append(col + (255,))
    print('  k=%d: %d texels from the colour table, %d from the affine fit (%d PS2 colours)' % (
        k, used[0], used[1], len(memo)))
    return out


# PS2 map k -> (stock rect index reused by the engine, its W, H, TW, TH). Keep in step with ps2maps.cpp.
STOCK_RECT = {23: (135, 320, 256, 512, 256), 24: (261, 256, 256, 512, 256), 25: (135, 320, 256, 512, 256),
              26: (270, 256, 320, 256, 512), 27: (15, 320, 320, 512, 512)}


def build(k):
    nn = k + 1
    od = stage_cells.out_dir(k)
    W, H, ne = stage_cells.read_celbin(os.path.join(od, 'stage%02d-NoEnter.celbin' % nn))
    _, rw, rh, TW, TH = STOCK_RECT[k]
    assert (W, H) == (rw, rh), ((W, H), (rw, rh))
    assert TW >= pow2(W) and TH >= pow2(H)
    # The PS2 map art (1445 picture k), not the 976+k ground bake; its own alpha, not NoEnter (§13).
    art = mmap_art(k, W, H)
    px = bytearray(TW * TH * 4)       # file order B, G, R, A
    view = bytearray(TW * TH * 4)     # preview PNG, R, G, B, A
    for z in range(H):
        for x in range(W):
            r, g_, b, a = art[z * W + x]
            if a:
                o = 4 * (z * TW + x)
                px[o:o + 4] = bytes((b, g_, r, 255))
                view[o:o + 4] = bytes((r, g_, b, 255))
    g = g1t_rgba8(TW, TH, px)
    data = lzp_wrap(g)
    with open(os.path.join(od, 'mm%02d.lzp' % nn), 'wb') as f:
        f.write(data)
    pngio.write_png(os.path.join(od, 'mm%02d.png' % nn), TW, TH, view)
    opaque = [art[i][3] > 0 for i in range(W * H)]
    agree = sum(1 for i in range(W * H) if opaque[i] == (ne[i] != 1)) / (W * H)
    print('k=%d mm%02d.lzp: %dx%d texture for %dx%d cells, %d opaque texels (alpha vs NoEnter != 1: %.3f), %d bytes '
          '(G1T %d); engine row (0, 0, R, R+1, R+1, %.1f, %.1f), rect R = (0, 0, 0, 0, %d, %d, %d, %d)' % (
              k, nn, TW, TH, W, H, sum(opaque), agree, len(data), len(g), W, H, W, H, TW, TH))
    stamp_glyphs(k)


# ---------------------------------------------------------------- base glyphs (ps2_maps.md §19)
# Stock minimaps carry one glyph per camp (area sec 3 order = the camp index the colour loop 0x561860 reads):
# a solid white (255, 255, 255, 255) silhouette at 4 texels per 1000-unit area cell, tinted per frame with the
# owner's force colour (0x561BC0, table 0x753B5C). Its rect (0x713910) is 4 x the bounding box of the camp's
# area-grid cells, and its position (0x7655E8, the glyph's top-left in map texels) is 4 x the bbox minimum: this
# holds for every stock glyph of maps 0-17 and 20 (map 2 camp 9 aside, drawn 8 texels wider). The shape is a
# filled box with one-cell gate nubs (glyph_shape: 98.2% of the stock glyph cells agree). The new atlases get
# the same glyphs packed into their free area; GLYPH_INC hands the rects and positions to ps2maps.cpp.
# DW6_GLYPH_INC: build_all writes it into its work folder and compares it with the checkout's copy (the DLL's).
GLYPH_INC = os.environ.get('DW6_GLYPH_INC') or os.path.join(ROOT, 'src', 'game', 'ps2maps_glyphs.inc')
GLYPH_GAP = 4      # texels between packed glyphs (stock packs them edge to edge; all white, so either works)
GLYPH_MAX = 20     # base sprite slots of the minimap object (+0x160..+0x570, stride 0x34) = area sec 3 rows


def area_camps(path):
    """area file -> [(type, area id, gate slot, set of (x, z) area cells)] for the sec 3 camps (area id != 128).
    Sections: u32 n, then n x (offset, size); sec 2 = 96 x 96 cells of 5 bytes (byte 1 = area id), sec 3 = 20 x 3."""
    d = open(path, 'rb').read()
    n = struct.unpack_from('<I', d, 0)[0]
    secs = [struct.unpack_from('<II', d, 4 + 8 * i) for i in range(n)]
    (g_off, g_len), (c_off, c_len) = secs[2], secs[3]
    assert g_len == 96 * 96 * 5 and c_len == 60, (g_len, c_len)
    grid = d[g_off:g_off + g_len]
    out = []
    for j in range(20):
        t, a, gs = d[c_off + 3 * j:c_off + 3 * j + 3]
        if a == 128:
            continue
        cells = set((x, z) for z in range(96) for x in range(96) if grid[(z * 96 + x) * 5 + 1] == a)
        out.append((t, a, gs, cells))
    return out


def glyph_shape(cells):
    """Camp cells -> (x0, z0, w, h, mask): bbox in area cells and the glyph's cells relative to (x0, z0). The body is
    the bbox with each edge line holding <= 1/3 camp cells peeled off; the peeled cells stay as nubs, joined to it."""
    xs = [c[0] for c in cells]
    zs = [c[1] for c in cells]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    bx0, bx1, bz0, bz1 = x0, x1, z0, z1
    nubs = set()
    changed = True
    while changed:
        changed = False
        for side in 'lrtb':
            if side in 'lr':
                if bx1 - bx0 < 2:
                    continue
                x = bx0 if side == 'l' else bx1
                line = [(x, z) for z in range(bz0, bz1 + 1) if (x, z) in cells]
                if len(line) * 3 <= bz1 - bz0 + 1:
                    nubs |= set(line)
                    changed = True
                    bx0, bx1 = (bx0 + 1, bx1) if side == 'l' else (bx0, bx1 - 1)
            else:
                if bz1 - bz0 < 2:
                    continue
                z = bz0 if side == 't' else bz1
                line = [(x, z) for x in range(bx0, bx1 + 1) if (x, z) in cells]
                if len(line) * 3 <= bx1 - bx0 + 1:
                    nubs |= set(line)
                    changed = True
                    bz0, bz1 = (bz0 + 1, bz1) if side == 't' else (bz0, bz1 - 1)
    mask = set((x - x0, z - z0) for z in range(bz0, bz1 + 1) for x in range(bx0, bx1 + 1))
    for x, z in nubs:
        mask.add((x - x0, z - z0))
        if bz0 <= z <= bz1:  # a side nub: join it to the body along its row
            for xx in list(range(x, bx0)) + list(range(bx1 + 1, x + 1)):
                mask.add((xx - x0, z - z0))
        if bx0 <= x <= bx1:  # a top / bottom nub: along its column
            for zz in list(range(z, bz0)) + list(range(bz1 + 1, z + 1)):
                mask.add((x - x0, zz - z0))
    return x0, z0, x1 - x0 + 1, z1 - z0 + 1, mask


def glyph_layout(k):
    """-> (TW, TH, W, H, [dict(j, x, y, w, h, px, py, mask)]): each camp's glyph, shelf-packed into the texture area
    the map does not use (right of it when that strip is >= 64 wide, else below it)."""
    _, W, H, TW, TH = STOCK_RECT[k]
    camps = area_camps(os.path.join(stage_cells.out_dir(k), 'area%02d.bin' % (k + 1)))
    assert 0 < len(camps) <= GLYPH_MAX, len(camps)
    fx, fy, fw, fh = (W, 0, TW - W, TH) if TW - W >= 64 else (0, H, TW, TH - H)
    gl = []
    for j, (t, a, gs, cells) in enumerate(camps):
        x0, z0, cw, ch, mask = glyph_shape(cells)
        gl.append(dict(j=j, type=t, w=4 * cw, h=4 * ch, px=4 * x0, py=4 * z0, mask=mask, cells=cells, x0=x0, z0=z0))
    cx = cy = shelf = 0
    for g in sorted(gl, key=lambda g: (-g['h'], -g['w'], g['j'])):
        if cx + g['w'] > fw:
            cx, cy, shelf = 0, cy + shelf + GLYPH_GAP, 0
        assert cy + g['h'] <= fh, 'map %d: glyphs do not fit the free area' % (k + 1)
        g['x'], g['y'] = fx + cx, fy + cy
        cx += g['w'] + GLYPH_GAP
        shelf = max(shelf, g['h'])
    for g in gl:
        assert g['px'] + g['w'] <= W and g['py'] + g['h'] <= H, ('glyph off the map', k, g['j'])
    return TW, TH, W, H, gl


def _read_atlas(path):
    g = g1t_dump.unwrap(open(path, 'rb').read())
    _, fid, fmt, TW, TH, data = next(g1t_dump.textures(g))
    assert fid == 0x01, fid
    return TW, TH, bytearray(data)


def stamp_glyphs(k):
    """Rewrite ps2_KK/mmNN.lzp (+ .png): texels outside the map area cleared, then the camp glyphs drawn. Only the
    built atlas is read (no cell files), so it can run on its own: `minimap.py glyphs`."""
    nn = k + 1
    od = stage_cells.out_dir(k)
    path = os.path.join(od, 'mm%02d.lzp' % nn)
    TW, TH, W, H, gl = glyph_layout(k)
    tw, th, px = _read_atlas(path)
    assert (tw, th) == (TW, TH), ((tw, th), (TW, TH))
    for y in range(TH):
        for x in range(TW):
            if x >= W or y >= H:
                px[4 * (y * TW + x):4 * (y * TW + x) + 4] = b'\0\0\0\0'
    for g in gl:
        for cx, cz in g['mask']:
            for dy in range(4):
                o = 4 * ((g['y'] + 4 * cz + dy) * TW + g['x'] + 4 * cx)
                px[o:o + 16] = b'\xff' * 16
    data = lzp_wrap(g1t_rgba8(TW, TH, px))
    with open(path, 'wb') as f:
        f.write(data)
    view = bytearray(px)
    for i in range(0, len(view), 4):
        view[i], view[i + 2] = view[i + 2], view[i]
    pngio.write_png(os.path.join(od, 'mm%02d.png' % nn), TW, TH, view)
    print('k=%d mm%02d.lzp: %d base glyphs stamped (%s), %d bytes' % (
        k, nn, len(gl), ' '.join('%dx%d' % (g['w'], g['h']) for g in gl), len(data)))
    return gl


def write_glyph_inc(layouts):
    """layouts: {k: [glyph]} -> GLYPH_INC, one {PC map, atlas x, y, w, h, map texel x, y} row per glyph."""
    rows = ['// Generated by tools/stage/minimap.py glyphs - do not edit. Base glyphs of the new maps\' minimaps',
            '// (docs/re/ps2_maps.md section 19), one per area sec 3 camp in camp order:',
            '// {PC map, atlas x, y, w, h, top-left in map texels x, y}. Kept in step with ui/minimap/mmNN.lzp.']
    for k in sorted(layouts):
        for g in layouts[k]:
            rows.append('{%d, %d, %d, %d, %d, %d, %d},' % (k + 1, g['x'], g['y'], g['w'], g['h'], g['px'], g['py']))
    os.makedirs(os.path.dirname(GLYPH_INC), exist_ok=True)
    with open(GLYPH_INC, 'w', newline='\n', encoding='utf-8') as f:
        f.write('\n'.join(rows) + '\n')
    print('%s: %d glyphs' % (os.path.relpath(GLYPH_INC, ROOT), sum(len(v) for v in layouts.values())))


def glyph_check():
    """Offline composite of what the engine draws: the rows of GLYPH_INC cut from the built atlases and pasted at
    their positions on the map (each camp tinted). Checks: the rect lies in the free area and is opaque where the
    layout says, it lies inside the map, it covers its camp's cells, and the count matches the camps. Writes
    ps2_KK/mmNN-bases.png. Returns the number of problems."""
    import re
    rows = [tuple(map(int, m)) for m in re.findall(r'\{(\d+), (\d+), (\d+), (\d+), (\d+), (\d+), (\d+)\},',
                                                     open(GLYPH_INC, encoding='utf-8').read())]
    bad = 0
    tints = [(255, 64, 48), (48, 112, 255), (64, 220, 64), (255, 200, 0)]
    for k in NEW:
        nn = k + 1
        mine = [r[1:] for r in rows if r[0] == nn]
        TW, TH, W, H, gl = glyph_layout(k)
        tw, th, px = _read_atlas(os.path.join(stage_cells.out_dir(k), 'mm%02d.lzp' % nn))
        if len(mine) != len(gl):
            print('  map %d: %d rows for %d camps' % (nn, len(mine), len(gl)))
            bad += 1
        view = bytearray(W * H * 4)
        for y in range(H):
            for x in range(W):
                o = 4 * (y * TW + x)
                b, g_, r, a = px[o:o + 4]
                view[4 * (y * W + x):4 * (y * W + x) + 4] = bytes((r // 2, g_ // 2, b // 2, 255))
        for j, (x, y, w, h, gx, gy) in enumerate(mine):
            issues = []
            if not (x >= W or y >= H) or x + w > TW or y + h > TH:
                issues.append('rect overlaps the map or leaves the texture')
            if gx + w > W or gy + h > H:
                issues.append('position off the map')
            cells = gl[j]['cells'] if j < len(gl) else set()
            miss = 0
            for cx, cz in cells:
                tx, ty = 4 * cx + 2 - gx, 4 * cz + 2 - gy
                if not (0 <= tx < w and 0 <= ty < h) or px[4 * ((y + ty) * TW + x + tx) + 3] == 0:
                    miss += 1
            if miss:
                issues.append('%d of %d camp cells uncovered' % (miss, len(cells)))
            t = tints[j % len(tints)]
            for ty in range(h):
                for tx in range(w):
                    if px[4 * ((y + ty) * TW + x + tx) + 3] and 0 <= gy + ty < H and 0 <= gx + tx < W:
                        o = 4 * ((gy + ty) * W + gx + tx)
                        view[o:o + 4] = bytes((t[0], t[1], t[2], 255))
            if issues:
                bad += 1
                print('  map %d glyph %d: %s' % (nn, j, '; '.join(issues)))
        out = os.path.join(stage_cells.out_dir(k), 'mm%02d-bases.png' % nn)
        pngio.write_png(out, W, H, view)
        print('  map %d: %d glyphs checked -> %s' % (nn, len(mine), os.path.relpath(out, ROOT)))
    print('glyph check: %d problem(s)' % bad)
    return bad


def validate():
    print('G1T writer + LZP2 framing on the 23 stock minimaps (rebuild from decoded pixels)')
    for k in range(23):
        raw = open(os.path.join(PC_MM, 'mm%02d.lzp' % k), 'rb').read()
        g = g1t_dump.unwrap(raw)
        _, fid, fmt, TW, TH, data = next(g1t_dump.textures(g))
        same = g1t_rgba8(TW, TH, data) == g
        nblk, pos = 0, 0
        while pos + 16 <= len(raw) and raw[pos:pos + 4] == b'LZP2':
            bs, zs = struct.unpack_from('<II', raw, pos + 8)
            nblk += 1
            end = pos + 16 + zs
            pos = (end + 0x7FF) & ~0x7FF
        print('  mm%02d %dx%d g1t rebuilt byte-exact %s; LZP2 blocks %d, file ends at payload end %s' % (
            k, TW, TH, same, nblk, end == len(raw)))
    print('PS2 976+k registration (luma vs walkable, 4-cell sampling): stretched, no flip, offset 0')
    for k in (1, 4, 9, 17, 0, 13) + NEW:
        if k in NEW:  # the derived walk mask of the new maps (run stage_cells.py build first)
            W, H, ne = stage_cells.read_celbin(os.path.join(stage_cells.out_dir(k), 'stage%02d-NoEnter.celbin' % (k + 1)))
        else:
            W, H, ne = stage_cells.stock(k, 'NoEnter')
        rgb = ps2_rgb(k, W, H)
        best = []
        for flip in (0, 1):
            for dx in (-6, 0, 6):
                for dz in (-6, 0, 6):
                    a, b = [], []
                    for z in range(0, H, 4):
                        for x in range(0, W, 4):
                            zz = (H - 1 - z) if flip else z
                            xs, zs = x + dx, zz + dz
                            if 0 <= xs < W and 0 <= zs < H:
                                i = 3 * (zs * W + xs)
                                a.append(rgb[i] * .3 + rgb[i + 1] * .59 + rgb[i + 2] * .11)
                                b.append(1.0 if ne[z * W + x] == 0 else 0.0)
                    best.append((_corr(a, b), flip, dx, dz))
        best.sort(reverse=True)
        print('  k=%d best r %.3f at flip %d dx %d dz %d; r(no flip, 0, 0) %.3f' % (
            (k,) + best[0] + ([r for r in best if r[1:] == (0, 0, 0)][0][0],)))
    print('PS2 art 1445 picture k on the PC grid (Scale2x, bottom-anchored): alpha agreement with the stock alpha, '
          'colour error |fit - stock| per channel (fit with map k left out), and the swapped-order control')
    for k in range(18):
        TW, TH, p = _stock_rgba(k)
        W, H, _ = stage_cells.stock(k, 'NoEnter')
        art = mmap_cells(k, W, H)
        M = colour_fit([m for m in range(18) if m != k], step=4)[0]
        ag = e = e_sw = n = 0
        for z in range(H):
            for x in range(W):
                c, o = art[z * W + x], 4 * (z * TW + x)
                ag += (c[3] > 0) == (p[o + 3] > 0)
                if c[3] and p[o + 3]:
                    f = [sum(M[j][i] * v for i, v in enumerate((c[0], c[1], c[2], 1.0))) for j in range(3)]
                    e += abs(f[0] - p[o + 2]) + abs(f[1] - p[o + 1]) + abs(f[2] - p[o])
                    e_sw += abs(f[0] - p[o]) + abs(f[1] - p[o + 1]) + abs(f[2] - p[o + 2])
                    n += 3
        print('  %2d alpha %.3f  err %.1f  (bytes read R, G, B: %.1f)' % (k, ag / (W * H), e / n, e_sw / n))
    print('alpha: stock alpha>0 vs stock NoEnter code != 1, and vs the PS2-derived NoEnter')
    for k in range(23):
        g = g1t_dump.unwrap(open(os.path.join(PC_MM, 'mm%02d.lzp' % k), 'rb').read())
        _, fid, fmt, TW, TH, data = next(g1t_dump.textures(g))
        W, H, ne = stage_cells.stock(k, 'NoEnter')
        _, _, pne, _ = stage_cells.ps2_walk(k)
        n = W * H
        a1 = sum(1 for z in range(H) for x in range(W) if (data[4 * (z * TW + x) + 3] > 0) == (ne[z * W + x] != 1))
        a2 = sum(1 for z in range(H) for x in range(W) if (data[4 * (z * TW + x) + 3] > 0) == (pne[z * W + x] != 1))
        print('  %2d %.3f %.3f' % (k, a1 / n, a2 / n), end='' if k % 4 != 3 else '\n')
    print()


def _corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sa = sum((x - ma) ** 2 for x in a) ** .5
    sb = sum((y - mb) ** 2 for y in b) ** .5
    return sab / (sa * sb) if sa and sb else 0.0


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'build'
    if cmd == 'build':
        ks = [int(x) for x in a[1:]] or NEW
        for k in ks:
            build(k)
        if set(ks) == set(NEW):
            write_glyph_inc({k: glyph_layout(k)[4] for k in NEW})
    elif cmd == 'glyphs':
        if a[1:2] == ['check']:
            sys.exit(1 if glyph_check() else 0)
        write_glyph_inc({k: stamp_glyphs(k) for k in NEW})
        glyph_check()
    elif cmd == 'validate':
        validate()
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
