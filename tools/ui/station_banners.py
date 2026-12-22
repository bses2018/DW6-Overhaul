"""Info-panel "Legend of <name>" banners for the six PS2 Musou rows (PC rows 18-23), stdlib + Windows GDI.

    python -I tools/ui/station_banners.py [--face "Segoe Print"] [--out extracted/port/ui]

The story-select info panel draws row r's title from the 16-byte sprite descriptor at DW6_WIN.exe 0x7135C8 + 16r
(R-STSEL_ART; read by FUN_00566a20: u16 texture index into the global pack [[0x75C588]], u16 unused, u, v, w,
h, texture w, texture h).  The global pack is ui/station_e.lzp (39 textures); the 17 stock banners are 320x120
cells of texture 35 (1024x2048 DXT5).  The PS2 has no such banners for its new officers (PS2 1438 = stage
names, 1442 = Free Mode names), so they are made here:
    header  "Legend of" copied from a stock banner of the same kingdom (rows 0-40, glow faded to 46)
    name    rendered with a Windows font through GDI (synthetic oblique, like the stock brush lettering),
            then styled like the stock names: light rim, interior colour/grunge taken from the stock names
            of the same kingdom at the same cell position, tinted soft glow below.
Battle-name list: the stage name shown on the story-select and loading screens is row <battle id> of the
sprite at 0x7135B8 (texture 35, x 0-384, y 968-1880) sliced into 19 rows of 48 px (FUN_00566ba0, callers
0x57190C / 0x571998 / 0x5A20DF push 1 column x 0x13 rows).  The new battles are ids 25-29, past that list, so
texture 40 (512x2048 DXT5) holds 30 rows of 48 px: rows 0-18 copied from the stock list, 19-24 blank, 25-29
the PS2 titles (PS2 encyclopedia, entry 1450) rendered with Verdana in the stock style (navy ink, light glow).
Output: <out>/mods/ui/station_e.lzp = stock pack + texture 39 (1024x256 DXT5 banners; row r cell at
((r-18)%3*320, (r-18)//3*120)) + texture 40 (battle list); stock textures byte-identical.
<out>/station_new/ PNG previews.  The DLL uses both when this file is installed (ps2content.cpp,
kStationExtSize).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for sub in ('tools/ui', 'tools/g1t', 'tools/linkdata', 'tools/weapon'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), sub))

import pngio  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import lzp2  # noqa: E402
import gdi_text  # noqa: E402
from stsel_art import tex_record, append_textures  # noqa: E402

PC_STATION = os.path.join(ROOT, 'extracted', 'pc', 'ui', 'station_e.lzp')
STOCK_COUNT = 39
ATLAS = 35
CW, CH = 320, 120
NEW = [(18, 'Cao Pi', 'wei'), (19, 'Zhang He', 'wei'), (20, 'Ling Tong', 'wu'),
       (21, 'Taishi Ci', 'wu'), (22, 'Ma Chao', 'shu'), (23, 'Yue Ying', 'shu')]
DONORS = {'wei': [4, 0, 1, 2, 3], 'wu': [6, 5, 7, 8, 9], 'shu': [11, 10, 12, 13, 14]}  # first = header donor
TEX_W, TEX_H = 1024, 256
HEADER_END, HEADER_FADE = 40, 46
LIST_X, LIST_Y, LIST_W, LIST_ROWS, ROW_H = 0, 968, 384, 19, 48
NEW_BATTLES = {25: 'Battle of Jiang Dong', 26: 'Struggle at He Bei', 27: 'Battle of Tong Gate',
               28: 'Battle of Ru Xu Kou', 29: 'Battle of Jie Ting'}
BL_ROWS, BL_W, BL_H = 30, 512, 2048
BL_FACE, BL_CAP_TOP, BL_CAP, BL_XSCALE, BL_LEFT, BL_MAXW = 'Verdana', 10, 26, 1.17, 5, 372
BL_INK, BL_GLOW = (23, 25, 41), (224, 234, 217)
CAP_TOP, BASELINE = 50, 101      # stock capitals (ink incl. rim) span about rows 48-104
SHEAR = 0.12                     # stock lettering leans slightly right
BOLD = 1.2                       # extra stroke radius (stock strokes are heavier than the font's bold)
MAX_W = 300


def stock_cell(r):
    if r == 16:
        return 0, 1880
    return (384 if r % 2 == 0 else 704), 968 + 120 * (r // 2)


def load_atlas():
    g1t = g1t_dump.unwrap(open(PC_STATION, 'rb').read())
    if struct.unpack_from('<I', g1t, 0x10)[0] != STOCK_COUNT:
        raise SystemExit('stock station_e.lzp: expected %d textures' % STOCK_COUNT)
    for t in g1t_dump.textures(g1t):
        if t[0] == ATLAS:
            if t[2:5] != ('dxt5', 1024, 2048):
                raise SystemExit('texture 35: unexpected format %s' % (t[2:5],))
            return g1t, g1t_dump.decode(t[2], t[3], t[4], t[5])


def cell_px(atlas, r):
    u, v = stock_cell(r)
    return [tuple(atlas[((v + y) * 1024 + u + x) * 4:((v + y) * 1024 + u + x) * 4 + 4])
            for y in range(CH) for x in range(CW)]


def is_rim(p):
    return min(p[:3]) > 165


def kingdom_style(cells):
    """Interior colour lookup (per pixel from the donors, else the row average) and glow colour per row."""
    interior = {}
    rows = [[0, 0, 0, 0] for _ in range(CH)]
    glow = [[0, 0, 0, 0] for _ in range(CH)]
    for px in cells:
        for y in range(HEADER_FADE, CH):
            for x in range(CW):
                p = px[y * CW + x]
                if p[3] >= 250 and not is_rim(p):
                    interior.setdefault((x, y), p[:3])
                    acc = rows[y]
                elif 20 < p[3] < 200:
                    acc = glow[y]
                else:
                    continue
                acc[0] += p[0]
                acc[1] += p[1]
                acc[2] += p[2]
                acc[3] += 1

    def finish(acc):
        out = [None if a[3] == 0 else tuple(c / a[3] for c in a[:3]) for a in acc]
        known = [y for y in range(CH) if out[y]]
        return [out[min(known, key=lambda k: abs(k - y))] for y in range(CH)]
    return interior, finish(rows), finish(glow)


def dilate(w, h, a, r):
    """Max filter with a disc of radius r (float alpha lists)."""
    offs = [(dx, dy) for dy in range(-int(r), int(r) + 1) for dx in range(-int(r), int(r) + 1)
            if dx * dx + dy * dy <= r * r + 0.01]
    out = [0.0] * (w * h)
    for y in range(h):
        for x in range(w):
            m = 0.0
            for dx, dy in offs:
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h:
                    v = a[yy * w + xx]
                    if v > m:
                        m = v
            out[y * w + x] = m
    return out


def blur(w, h, a, r):
    for _ in range(3):  # three box passes ~ gaussian
        tmp = [0.0] * (w * h)
        for y in range(h):
            s = 0.0
            row = a[y * w:(y + 1) * w]
            for x in range(-r, w + r):
                if x + r < w:
                    s += row[x + r]
                if x - r - 1 >= 0:
                    s -= row[x - r - 1]
                if 0 <= x < w:
                    tmp[y * w + x] = s / (2 * r + 1)
        a = [0.0] * (w * h)
        for x in range(w):
            s = 0.0
            for y in range(-r, h + r):
                if y + r < h:
                    s += tmp[(y + r) * w + x]
                if y - r - 1 >= 0:
                    s -= tmp[(y - r - 1) * w + x]
                if 0 <= y < h:
                    a[y * w + x] = s / (2 * r + 1)
    return a


def over(dst, col, a):
    """dst = [r, g, b, a] floats 0-1 (straight); paint col (0-255 tuple) with alpha a over it."""
    if a <= 0:
        return
    da = dst[3]
    oa = a + da * (1 - a)
    for c in range(3):
        dst[c] = (col[c] / 255 * a + dst[c] * da * (1 - a)) / oa
    dst[3] = oa


def name_mask(name, face):
    """Name coverage (floats) placed on a CW x CH canvas: capitals CAP_TOP..BASELINE, centred, <= MAX_W wide."""
    probe = gdi_text.mask('H', face, 100, 700)
    cap_ratio = probe[4] / 100.0                     # baseline row in the trimmed 'H' = its cap height
    size = round((BASELINE - CAP_TOP - 2 * BOLD) / cap_ratio)
    while True:
        w, h, m, x0, base = gdi_text.mask(name, face, size, 700)
        sw = w + int(SHEAR * h) + 1
        # descenders: raise the baseline up to 5 px, else shrink (glow needs ~3 px below the ink)
        baseline = min(BASELINE, CH - 4 - BOLD - (h - base))
        if (sw + 2 * BOLD + 4 <= MAX_W and baseline >= BASELINE - 5) or size < 20:
            break
        size -= 1
    # shear about the baseline: x' = x + SHEAR * (base - y), linear resampling along x
    sheared = [0.0] * (sw * h)
    for y in range(h):
        sh = SHEAR * (base - y) + SHEAR * (h - base)        # >= 0 for every row
        for xd in range(sw):
            xs = xd - sh
            x0i = int(xs // 1)
            f = xs - x0i
            a = m[y * w + x0i] if 0 <= x0i < w else 0
            b = m[y * w + x0i + 1] if 0 <= x0i + 1 < w else 0
            sheared[y * sw + xd] = (a * (1 - f) + b * f) / 255.0
    ox = (CW - sw) // 2
    oy = int(round(baseline - base))
    out = [0.0] * (CW * CH)
    for y in range(h):
        for x in range(sw):
            ty, tx = y + oy, x + ox
            if 0 <= ty < CH and 0 <= tx < CW:
                out[ty * CW + tx] = sheared[y * sw + x]
    return dilate(CW, CH, out, BOLD), size


def banner(atlas, name, kingdom, face):
    donors = [cell_px(atlas, r) for r in DONORS[kingdom]]
    interior, row_col, glow_col = kingdom_style(donors)
    canvas = [[0.0, 0.0, 0.0, 0.0] for _ in range(CW * CH)]
    head = donors[0]
    for y in range(HEADER_FADE):
        f = 1.0 if y <= HEADER_END else (HEADER_FADE - y) / (HEADER_FADE - HEADER_END)
        for x in range(CW):
            p = head[y * CW + x]
            canvas[y * CW + x] = [p[0] / 255, p[1] / 255, p[2] / 255, p[3] / 255 * f]
    m, size = name_mask(name, face)
    shape = dilate(CW, CH, m, 1.5)                       # glyph incl. rim
    core = [max(0.0, 1.0 - (1.0 - v) * 2.5) for v in m]  # interior: slightly eroded coverage
    glow_src = dilate(CW, CH, m, 2.5)
    glow = blur(CW, CH, glow_src, 2)
    for y in range(CH):
        for x in range(CW):
            i = y * CW + x
            gy = y - 2                                       # glow sits lower (stock: heavier below)
            g = glow[gy * CW + x] if 0 <= gy < CH else 0.0
            if g > 0:
                over(canvas[i], glow_col[y], min(1.0, g * 0.85))
            if shape[i] > 0:
                over(canvas[i], (222, 219, 222), shape[i])
            if core[i] > 0:
                col = interior.get((x, y)) or row_col[y]
                over(canvas[i], col, core[i])
    return [tuple(int(round(c * 255)) for c in p) for p in canvas], size


def battle_row(name):
    """One 384x48 list row: navy ink, light glow, like the stock rows."""
    cap = gdi_text.mask('H', BL_FACE, 100, 400)[4] / 100.0
    size = round(BL_CAP / cap)
    w, h, m, x0, base = gdi_text.mask(name, BL_FACE, size, 400)
    sx = min(BL_XSCALE, BL_MAXW / float(w))
    nw = int(w * sx) + 1
    row = [0.0] * (LIST_W * ROW_H)
    oy = int(round(BL_CAP_TOP + BL_CAP - base))
    for y in range(h):
        ty = y + oy
        if not 0 <= ty < ROW_H:
            continue
        for xd in range(nw):
            xs = xd / sx
            xi = int(xs)
            f = xs - xi
            a = m[y * w + xi] if xi < w else 0
            b = m[y * w + xi + 1] if xi + 1 < w else 0
            tx = BL_LEFT + xd
            if tx < LIST_W:
                row[ty * LIST_W + tx] = (a * (1 - f) + b * f) / 255.0
    ink = dilate(LIST_W, ROW_H, row, 1.0)
    glow = blur(LIST_W, ROW_H, dilate(LIST_W, ROW_H, row, 2.0), 1)
    out = []
    for i in range(LIST_W * ROW_H):
        px = [0.0, 0.0, 0.0, 0.0]
        over(px, BL_GLOW, min(1.0, glow[i] * 2.2))
        over(px, BL_INK, ink[i])
        out.append(tuple(int(round(c * 255)) for c in px))
    return out


def battle_list(atlas):
    tex = [(0, 0, 0, 0)] * (BL_W * BL_H)
    for y in range(LIST_ROWS * ROW_H):
        for x in range(LIST_W):
            o = ((LIST_Y + y) * 1024 + LIST_X + x) * 4
            tex[y * BL_W + x] = tuple(atlas[o:o + 4])
    for bid, name in NEW_BATTLES.items():
        px = battle_row(name)
        for y in range(ROW_H):
            tex[(bid * ROW_H + y) * BL_W:(bid * ROW_H + y) * BL_W + LIST_W] = px[y * LIST_W:(y + 1) * LIST_W]
        print('battle %d: %s' % (bid, name), flush=True)
    return tex


def main():
    args = sys.argv[1:]

    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args else default

    face = opt('--face', 'Segoe Print')
    out = opt('--out', os.path.join(ROOT, 'extracted', 'port', 'ui'))
    prev = os.path.join(out, 'station_new')
    os.makedirs(prev, exist_ok=True)
    os.makedirs(os.path.join(out, 'mods', 'ui'), exist_ok=True)

    stock, atlas = load_atlas()
    tex = [(0, 0, 0, 0)] * (TEX_W * TEX_H)
    for k, (row, name, kingdom) in enumerate(NEW):
        px, size = banner(atlas, name, kingdom, face)
        ox, oy = (k % 3) * CW, (k // 3) * CH
        for y in range(CH):
            tex[(oy + y) * TEX_W + ox:(oy + y) * TEX_W + ox + CW] = px[y * CW:(y + 1) * CW]
        print('row %d %-10s %s  %s %dpx' % (row, name, kingdom, face, size), flush=True)
    pngio.write_png(os.path.join(prev, 'banners_1024x256.png'), TEX_W, TEX_H, bytes(v for p in tex for v in p))
    # preview on grey next to a stock banner of each kingdom
    stock_rows = [4, 6, 11]
    pw, ph = CW * 3, CH * 3
    grey = bytearray([110, 110, 110, 255] * (pw * ph))

    def put(px, gx, gy):
        for y in range(CH):
            for x in range(CW):
                r, g, b, a = px[y * CW + x]
                o = ((gy + y) * pw + gx + x) * 4
                for c, v in enumerate((r, g, b)):
                    grey[o + c] = (v * a + grey[o + c] * (255 - a)) // 255
    for i, r in enumerate(stock_rows):
        put(cell_px(atlas, r), i * CW, 0)
    for k in range(6):
        cell = [tex[((k // 3) * CH + y) * TEX_W + (k % 3) * CW + x] for y in range(CH) for x in range(CW)]
        put(cell, (k % 3) * CW, CH + (k // 3) * CH)
    pngio.write_png(os.path.join(prev, 'preview.png'), pw, ph, bytes(grey))

    bl = battle_list(atlas)
    pv = bytearray([90, 90, 90, 255] * (LIST_W * BL_ROWS * ROW_H))
    for y in range(BL_ROWS * ROW_H):
        for x in range(LIST_W):
            r, g, b, a = bl[y * BL_W + x]
            bg = 70 if (y // ROW_H) % 2 else 100
            pv[(y * LIST_W + x) * 4:(y * LIST_W + x) * 4 + 3] = bytes(
                ((r * a + bg * (255 - a)) // 255, (g * a + bg * (255 - a)) // 255, (b * a + bg * (255 - a)) // 255))
    pngio.write_png(os.path.join(prev, 'battle_list.png'), LIST_W, BL_ROWS * ROW_H, bytes(pv))
    g1t = append_textures(stock, [tex_record(0x08, TEX_W, TEX_H, g1t_write.encode_dxt5(TEX_W, TEX_H, tex)),
                                  tex_record(0x08, BL_W, BL_H, g1t_write.encode_dxt5(BL_W, BL_H, bl))])
    old = list(g1t_dump.textures(stock))
    new = list(g1t_dump.textures(g1t))
    assert len(new) == STOCK_COUNT + 2
    for a, b in zip(old, new):
        assert a[1:5] == b[1:5] and a[5] == b[5], 'stock texture %d changed' % a[0]
    assert new[STOCK_COUNT][2:5] == ('dxt5', TEX_W, TEX_H)
    assert new[STOCK_COUNT + 1][2:5] == ('dxt5', BL_W, BL_H)
    packed = lzp2.compress(g1t, block_size=len(g1t))
    if g1t_dump.unwrap(packed) != g1t:
        raise SystemExit('LZP2 round trip failed')
    path = os.path.join(out, 'mods', 'ui', 'station_e.lzp')
    open(path, 'wb').write(packed)
    print('wrote %s (%d bytes, G1T %d bytes, %d textures)' % (os.path.relpath(path, ROOT), len(packed), len(g1t),
                                                            len(new)))


if __name__ == '__main__':
    main()
