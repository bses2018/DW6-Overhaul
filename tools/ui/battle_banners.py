"""Data for the five PS2-only battles (PC battles 25-29, docs/re/battle_ids.md), stdlib + Windows GDI.

    python -I tools/ui/battle_banners.py build   [NN ...]   loading banners btlNN_e.lzp (default 25-29)
    python -I tools/ui/battle_banners.py sides   [NN ...]   winner's name of the PS2 scenarios on stock battles
    python -I tools/ui/battle_banners.py view                common/viewdata.bin with 30 records
    python -I tools/ui/battle_banners.py names               name rows 19-23 of snsel_e.lzp / narration_e.lzp
                                                             (then the previews below)
    python -I tools/ui/battle_banners.py previews            Free Mode preview pictures appended to snsel_e.lzp
    python -I tools/ui/battle_banners.py all                 all of the above
    python -I tools/ui/battle_banners.py validate [--full]   writer round trip, PS2 art <-> battle mapping,
                                                             camera placement, checks on the built files
Options: --src DIR (art override, see below), --crop-y N (default 88), --out DIR (default extracted/port).
Nothing is written under `DW6 PC/` (it is only read, for an installed snsel/narration pack).

Outputs (<out> = extracted/port):
  ui/battle/btlNN_e.lzp            install as <game>\\mods\\ps2\\ui\\battle\\btlNN_e.lzp (ps2battles K-BTLFILE)
  ui/battle_sides/btlNN_e.lzp      install as <game>\\mods\\ui\\battle\\btlNN_e.lzp (loose copy of a stock banner)
  ui/battle/preview/*.png          every texture as built (decoded from the DXT data) + stock comparisons
  ui/battle/src/ps2_art_KK_512x384.png   the PS2 art before upscaling (KK = PS2 battle 24-28)
  common/viewdata.bin              install as <game>\\mods\\common\\viewdata.bin (B-VIEWBOUND)
  ui/snsel_e.lzp, ui/narration/narration_e.lzp   install under <game>\\mods\\ui\\ (same relative path)

Banner format (stock ui/battle/btlNN_e.lzp, archive 0x5A + battle): one LZP2 block (no 0x800 pad after the
payload) holding a G1T "GT1G0500" with 3 textures, flags 1, platform 0:
  0  DXT1 2048x1024  loading art at (0, 0) 1280x720 (desc 0x7137E0); every block outside it is 8 zero bytes
  1  DXT5 1024x64    battle title, used part 680x64 (desc 0x7137F0); blocks with x >= 680 are zero
  2  DXT5 512x512    four force-name cells 392x112 at y = 112k (desc 0x713800 + 16k); x >= 392, y >= 448 zero
Art: PS2 entry 22 = 29 TIM2 512x384, picture k = PS2 battle k (fitted on all 24 stock banners: the stock
art is the PS2 picture scaled x1.875 (720/384), usually centred (x 160..1120), the PC adding 160 px of
scene on each side). The PS2 has no side content, so the new art is a 16:9 window of the PS2 picture,
rows CROP_Y..CROP_Y+288 (keeps the PS2 lettering at about the stock height), upscaled x2.5 with a CPU
bicubic filter. --src DIR replaces the source: DIR/btlNN_art.png, either 1280x720 (used as is) or a 4:3
picture of any size (same window, resampled). The PS2 art is sepia-toned; the stock PC art is colour.
Title and force cells: the PS2 has none. Cells whose text exists in a stock banner are copied block for
block (same text, same art); the others are rendered with GDI and styled from stock measurements:
ink colour per row, halo alpha/colour by distance to the ink, cell interior grunge sampled from stock
cells. Font size and width are fitted so that a stock string rendered with the same font matches the
stock ink box (strip: "BATTLE OF HU LAO GATE"; cell: "Liu Bei's Forces").
Fonts: Courgette (titles), Ink Free (cells) and Varela Round (name rows). Courgette and Varela Round are
shipped in tools/fonts and loaded by gdi_text; Ink Free comes with Windows. A missing face is an error.
Name rows (RGBA8, written in place, every other byte of the packs unchanged):
  ui/snsel_e.lzp texture 20       rows 19-23 = y 760 + 40k, x < 392 (Free Mode list; C-FREELIST)
  ui/narration/narration_e.lzp texture 2   rows 19-23 = y 760 + 40k, x < 240 (narration list; C-NARRLIST)
Free Mode previews: ui/snsel_e.lzp gets textures 24-28 (DXT1 1024x512, picture in the top 1024x416, as the
stock 1-19) for battles 25-29 (ps2battles C-PREVIEW/R-PREVIEW). Source: a 512x208 window of the PS2 entry-22
picture above its lettering (PREVIEW_CROP), bicubic x2; --src DIR/btlNN_preview.png overrides it.
viewdata.bin: {u32 1, u32 0xC (offset of record 0), u32 n * 0x9C} + n records of 3 segments x 13 dwords
{u32 frames, i32 eye A xyz, eye B xyz, target A xyz, target B xyz}. FUN_00420850 returns 1 (no fly-over)
when the three durations are 0, so records 19-24 are zero. Records 25-29 = PS2 entry 34 records 19-23
with x, -y, H*250 - z (H = cells_z of PC map 24-28).
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _sub in ('tools/ui', 'tools/ps2', 'tools/g1t', 'tools/linkdata', 'tools/weapon', 'tools/stage', 'tools/scenario'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), _sub))

import pngio  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import lzp2  # noqa: E402
from stsel_art import tex_record, append_textures  # noqa: E402

PC = os.path.join(ROOT, 'extracted', 'pc')
GAME_MODS = os.environ.get('DW6_MODS') or os.path.join(os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC'), 'mods')
PS2_ART, PS2_VIEW = 22, 34
ART_STRIDE = 0x30800
CROP_Y = 88
# PC battle: (PS2 battle, title, place name for the narration list, PC map, force cells by scenario order)
NEW = {25: (24, 'Battle of Jiang Dong', 'Jiang Dong', 24, ["Liu Yong's Forces"]),
       26: (25, 'Struggle at He Bei', 'He Bei', 25, ["Cao Cao's Forces"]),
       27: (26, 'Battle of Tong Gate', 'Tong Gate', 26, ['Allied Forces']),
       28: (27, 'Battle of Ru Xu Kou', 'Ru Xu Kou', 27, ['Wu Forces']),
       29: (28, 'Battle of Jie Ting', 'Jie Ting', 28, ['Wei Forces', 'Shu Forces'])}
# stock cells reused verbatim: text -> (stock battle, cell); labels from 0x716A60 / 0x716AC8 / 0x74F9F0
STOCK_CELL = {"Cao Cao's Forces": (2, 0), 'Allied Forces': (1, 0), 'Wu Forces': (14, 0),
              'Wei Forces': (18, 0), 'Shu Forces': (18, 1), "Liu Bei's Forces": (4, 0), "Sun Ce's Forces": (6, 0)}
# PS2 scenarios on stock battles: PC battle -> (cell, winner shown, PC scenario). The cell is the scenario's place
# among the scenarios of its battle; stock fills the unused cells with the first name, so Cao Pi's win at Xu Chang
# read "Sun Ce's Forces". Names = the Free Mode labels (kNewScn and g_scn_forces in src/game/ps2content.cpp).
SIDES = {2: (3, "Sun Ce's Forces", 63), 5: (2, "Yuan Shao's Forces", 52), 6: (3, "Cao Pi's Forces", 60),
         9: (1, "Liu Zhang's Forces", 55), 10: (3, 'Shu Forces', 56), 16: (3, "Cao Pi's Forces", 61),
         18: (2, "Cao Pi's Forces", 62)}
EMPTY_G1T = b'GT1G0500' + struct.pack('<5I', 0x1C, 0x1C, 0, 0, 0)

# text styles: stock reference region, reference string, ink predicate, GDI face/weight/italic, shear, bold
STRIP = dict(W=680, H=64, ref=(1, 'BATTLE OF HU LAO GATE'), face='Courgette', weight=400, italic=False,
             shear=0.05, bold=1.5, smooth=1, ink='dark', left=None, band=True,
             subst={'I': ('Palatino Linotype', 700, True)})  # Courgette's I reads as a J
CELL = dict(W=392, H=112, ref=(4, "Liu Bei's Forces"), face='Ink Free', weight=700, italic=False,
            shear=0.1, bold=2.0, smooth=2, ink='dark', left=None)
SNSEL = dict(W=392, H=40, ref=(1, 'Battle of Hu Lao Gate'), face='Varela Round', weight=400, italic=False,
             shear=0.0, bold=0.9, smooth=1, ink='dark', left=None)
NARR = dict(W=240, H=40, ref=(1, 'Hu Lao Gate'), face='Varela Round', weight=400, italic=False,
            shear=0.0, bold=0.9, smooth=0, ink='light', left='center')


# ------------------------------------------------------------------------------------------ G1T / LZP2

def read_g1t(path):
    return g1t_dump.unwrap(open(path, 'rb').read())


def split(g1t):
    """Header fields and [(fmt_id, w, h, data, record bytes)] of a stock-layout G1T 0500."""
    size, table, count, z0, z1 = struct.unpack_from('<5I', g1t, 8)
    flags = struct.unpack_from('<%dI' % count, g1t, 0x1C)
    offs = struct.unpack_from('<%dI' % count, g1t, table)
    out = []
    for i, o in enumerate(offs):
        end = table + offs[i + 1] if i + 1 < count else len(g1t)
        rec = g1t[table + o:end]
        fid, dims = rec[1], rec[2]
        out.append((fid, 1 << (dims & 0xF), 1 << (dims >> 4), rec[8:], rec))
    return (size, table, count, z0, z1, flags), out


def pack(textures):
    """G1T from [(fmt_id, w, h, data)]: stsel_art.tex_record + append_textures on an empty bank."""
    return append_textures(EMPTY_G1T, [tex_record(f, w, h, d) for f, w, h, d in textures])


def lzp_wrap(g1t):
    """One LZP2 block over the whole G1T, no pad after the payload (as the stock banners and minimaps)."""
    packed = lzp2.compress(g1t, block_size=len(g1t))
    zsize = struct.unpack_from('<I', packed, 12)[0]
    packed = packed[:16 + zsize]
    if g1t_dump.unwrap(packed) != g1t:
        raise SystemExit('LZP2 round trip failed')
    return packed


def lzp_frame(raw):
    pos, blocks, end = 0, [], 0
    while pos + 16 <= len(raw) and raw[pos:pos + 4] == b'LZP2':
        ver, bs, zs = struct.unpack_from('<III', raw, pos + 4)
        blocks.append((ver, bs, zs))
        end = pos + 16 + zs
        pos = (end + 0x7FF) & ~0x7FF
    return blocks, end


def tex_offset(g1t, index):
    _, table, count = struct.unpack_from('<III', g1t, 8)
    return table + struct.unpack_from('<I', g1t, table + 4 * index)[0] + 8


# ------------------------------------------------------------------------------------------ pixels

def luma(p):
    return p[0] * .299 + p[1] * .587 + p[2] * .114


def is_ink(p, kind):
    return p[3] >= 250 and (luma(p) < 170 if kind == 'dark' else luma(p) > 110)


def region(px, W, x0, y0, w, h):
    """RGBA tuples of a w x h region of an RGBA byte buffer of width W."""
    return [tuple(px[((y0 + y) * W + x0 + x) * 4:((y0 + y) * W + x0 + x) * 4 + 4]) for y in range(h) for x in range(w)]


def chamfer(b, w, h):
    """Distance (1 / 1.4 chamfer) from every texel to the nearest True texel of b."""
    INF = 1e9
    d = [0.0 if v else INF for v in b]
    for y in range(h):
        for x in range(w):
            i = y * w + x
            v = d[i]
            if x and d[i - 1] + 1 < v:
                v = d[i - 1] + 1
            if y:
                if d[i - w] + 1 < v:
                    v = d[i - w] + 1
                if x and d[i - w - 1] + 1.4 < v:
                    v = d[i - w - 1] + 1.4
                if x < w - 1 and d[i - w + 1] + 1.4 < v:
                    v = d[i - w + 1] + 1.4
            d[i] = v
    for y in range(h - 1, -1, -1):
        for x in range(w - 1, -1, -1):
            i = y * w + x
            v = d[i]
            if x < w - 1 and d[i + 1] + 1 < v:
                v = d[i + 1] + 1
            if y < h - 1:
                if d[i + w] + 1 < v:
                    v = d[i + w] + 1
                if x < w - 1 and d[i + w + 1] + 1.4 < v:
                    v = d[i + w + 1] + 1.4
                if x and d[i + w - 1] + 1.4 < v:
                    v = d[i + w - 1] + 1.4
            d[i] = v
    return d


def box3(a, w, h):
    out = [0.0] * (w * h)
    for y in range(h):
        for x in range(w):
            s = n = 0
            for yy in range(max(0, y - 1), min(h, y + 2)):
                row = yy * w
                for xx in range(max(0, x - 1), min(w, x + 2)):
                    s += a[row + xx]
                    n += 1
            out[y * w + x] = s / n
    return out


def ink_box(b, w, h):
    xs = [i % w for i, v in enumerate(b) if v]
    ys = [i // w for i, v in enumerate(b) if v]
    return min(xs), min(ys), max(xs), max(ys)


class Style:
    """Text style measured on stock regions (lists of RGBA tuples, all w x h)."""
    DMAX = 14

    def __init__(self, regions, w, h, kind, smooth=2):
        self.w, self.h, self.kind, self.smooth = w, h, kind, smooth
        rows = [[0, 0, 0, 0] for _ in range(h)]
        halo = [[0, 0, 0, 0, 0] for _ in range(self.DMAX + 1)]
        self.donor = {}
        for px in regions:
            b = [is_ink(p, kind) for p in px]
            d = chamfer(b, w, h)
            for i, p in enumerate(px):
                if b[i]:
                    r = rows[i // w]
                    for c in range(3):
                        r[c] += p[c]
                    r[3] += 1
                    self.donor.setdefault(i, p[:3])
                else:
                    k = int(round(d[i]))
                    if k <= self.DMAX:
                        a = halo[k]
                        a[0] += p[3]
                        for c in range(3):
                            a[1 + c] += p[c] * p[3]
                        a[4] += 1
        known = [y for y in range(h) if rows[y][3]]
        self.rows = [None] * h
        for y in range(h):
            r = rows[min(known, key=lambda k: abs(k - y))]
            self.rows[y] = tuple(v / r[3] for v in r[:3])
        self.halo_a = [a[0] / a[4] / 255 if a[4] else 0.0 for a in halo]
        self.halo_c = [tuple(a[1 + c] / a[0] for c in range(3)) if a[0] else (0, 0, 0) for a in halo]
        self.halo_a[0] = 0.0
        self.halo_a[1] = max(self.halo_a[1], self.halo_a[2])  # d=1 is the AA edge; the ink covers it
        self.halo_c[1] = self.halo_c[2]
        self.halo_c[0] = self.halo_c[2]

    def _interp(self, d):
        k = int(d)
        if k >= self.DMAX:
            return 0.0
        f = d - k
        return self.halo_a[k] * (1 - f) + self.halo_a[k + 1] * f

    def apply(self, m, grunge=False):
        """m: float coverage list (w x h) -> RGBA tuples."""
        w, h = self.w, self.h
        b = [v >= 0.5 for v in m]
        d = chamfer(b, w, h)
        far = self.halo_c[2]
        ha = [self.halo_a[1] if b[i] else self._interp(d[i]) for i in range(w * h)]
        for _ in range(self.smooth):  # 3x3 box: the binary distance is jagged, the stock halo is smooth
            ha = box3(ha, w, h)
        out = []
        for i, cov in enumerate(m):
            k = int(round(d[i])) if not b[i] else 1
            ah = ha[i]
            ch = self.halo_c[min(k, self.DMAX)]
            if cov > 0:
                ci = self.donor.get(i) if grunge else None
                ci = ci or self.rows[i // w]
                a = cov + ah * (1 - cov)
                col = tuple((ci[c] * cov + ch[c] * ah * (1 - cov)) / a for c in range(3))
            else:
                a, col = ah, (ch if ah > 0 else far)
            out.append(tuple(max(0, min(255, int(round(v)))) for v in col) + (max(0, min(255, int(round(a * 255)))),))
        return out


def advance(text, face, size, weight, italic):
    """GDI advance width of `text` in pixels (gdi_text renders at 4x; same font parameters)."""
    import ctypes
    import gdi_text
    g = gdi_text.gdi32
    hdc = g.CreateCompatibleDC(None)
    font = g.CreateFontW(-size * 4, 0, 0, 0, weight, int(italic), 0, 0, 0, 0, 0, 4, 0, face)
    old = g.SelectObject(hdc, font)
    gdi_text.check_face(hdc, face)
    sz = gdi_text.SIZE()
    g.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(sz))
    g.SelectObject(hdc, old)
    g.DeleteObject(font)
    g.DeleteDC(hdc)
    return sz.cx / 4.0


def text_mask(text, st, size):
    """gdi_text.mask, except that characters in st['subst'] come from another face (same cap height),
    centred in the advance slot of the main face. Same return value: (w, h, coverage, x0, baseline)."""
    import gdi_text
    sub = st.get('subst') or {}
    face, wt, it = st['face'], st['weight'], st['italic']
    if not any(c in sub for c in text):
        return gdi_text.mask(text, face, size, wt, it)
    cap = gdi_text.mask('H', face, 100, wt, it)[4]
    pieces, i = [], 0
    while i < len(text):
        j = i
        if text[i] in sub:
            f2, w2, i2 = sub[text[i]]
            s2 = max(4, int(round(size * cap / gdi_text.mask('H', f2, 100, w2, i2)[4])))
            g = gdi_text.mask(text[i], f2, s2, w2, i2)
            slot = advance(text[i], face, size, wt, it)
            pieces.append((advance(text[:i], face, size, wt, it) + (slot - g[0]) / 2.0 - g[3], g))
            j = i + 1
        else:
            while j < len(text) and text[j] not in sub:
                j += 1
            if text[i:j].strip():
                pieces.append((advance(text[:i], face, size, wt, it), gdi_text.mask(text[i:j], face, size, wt, it)))
        i = j
    asc = max(g[4] for _, g in pieces)
    desc = max(g[1] - g[4] for _, g in pieces)
    lft = min(px - g[3] for px, g in pieces)
    rgt = max(px - g[3] + g[0] for px, g in pieces)
    W, H = int(math.ceil(rgt - lft)) + 2, int(math.ceil(asc + desc)) + 2
    out = bytearray(W * H)
    for px, (gw, gh, gm, gx0, gb) in pieces:
        ox = int(round(px - gx0 - lft))
        oy = int(round(asc - gb))
        for y in range(gh):
            for x in range(gw):
                v = gm[y * gw + x]
                if v and 0 <= ox + x < W and 0 <= oy + y < H:
                    q = (oy + y) * W + ox + x
                    out[q] = max(out[q], v)
    return W, H, bytes(out), -lft, asc


def render(text, st, size, sx, w, h, left, baseline):
    """GDI coverage of `text` on a w x h canvas: x scale sx, oblique shear, bold dilation; baseline row."""
    mw, mh, m, x0, base = text_mask(text, st, size)
    shear = st['shear']
    nw = int(math.ceil(mw * sx + shear * mh)) + 2
    out = [0.0] * (w * h)
    oy = int(round(baseline - base))
    tw = nw
    if left == 'center':
        left = (w - (mw * sx + shear * mh)) / 2.0
    for y in range(mh):
        ty = y + oy
        if not 0 <= ty < h:
            continue
        sh = shear * (base - y) + shear * (mh - base)
        for xd in range(tw):
            xs = (xd - sh) / sx
            xi = int(math.floor(xs))
            f = xs - xi
            a = m[y * mw + xi] if 0 <= xi < mw else 0
            c = m[y * mw + xi + 1] if 0 <= xi + 1 < mw else 0
            v = (a * (1 - f) + c * f) / 255.0
            tx = int(round(left)) + xd
            if v > 0 and 0 <= tx < w:
                out[ty * w + tx] = max(out[ty * w + tx], v)
    r = st['bold']
    if r > 0:  # soft dilation: max over a disc of radius r (fractional rim weighted)
        src = out
        out = list(src)
        rr = int(math.ceil(r))
        offs = [(dx, dy, min(1.0, r + 0.5 - math.hypot(dx, dy))) for dy in range(-rr, rr + 1)
                for dx in range(-rr, rr + 1) if (dx or dy) and math.hypot(dx, dy) < r + 0.5]
        for y in range(h):
            for x in range(w):
                best = src[y * w + x]
                for dx, dy, wt in offs:
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and 0 <= yy < h:
                        v = src[yy * w + xx] * wt
                        if v > best:
                            best = v
                out[y * w + x] = best
    return out


def band(b, w, h, frac=0.3):
    """(top, bottom) rows of the text body: rows holding >= frac of the busiest row's ink (drops swashes)."""
    cnt = [sum(b[y * w:(y + 1) * w]) for y in range(h)]
    rows = [y for y in range(h) if cnt[y] >= frac * max(cnt)]
    return rows[0], rows[-1]


def fit(st, stock_px):
    """Font size, x scale, left and baseline so that the reference string matches the stock ink: width from
    the ink box, height from the ink box (or from the text body band when st['band'])."""
    w, h = st['W'], st['H']
    sb = [is_ink(p, st['ink']) for p in stock_px]
    X0, Y0, X1, Y1 = ink_box(sb, w, h)
    if st.get('band'):
        Y0, Y1 = band(sb, w, h)
    text = st['ref'][1]
    size, sx, base = 40, 1.0, Y1
    cw = 3 * w                                         # measure on a wide canvas (no clipping)
    left = 'center' if st['left'] == 'center' else X0

    def box(size, sx, base):
        m = render(text, st, size, sx, cw, h, left if left != 'center' else 'center', base)
        b = [v >= 0.5 for v in m]
        x0, y0, x1, y1 = ink_box(b, cw, h)
        if st.get('band'):
            y0, y1 = band(b, cw, h)
        if left == 'center':
            x0, x1 = x0 - w, x1 - w
        return x0, y0, x1, y1
    for _ in range(4):
        x0, y0, x1, y1 = box(size, sx, base)
        size = max(6, int(round(size * (Y1 - Y0) / float(y1 - y0))))
        x0, y0, x1, y1 = box(size, sx, base)
        sx *= (X1 - X0) / float(x1 - x0)
        base += Y1 - y1
        if left != 'center':
            left += X0 - x0
    return dict(size=size, sx=sx, left=left, base=base, box=(X0, Y0, X1, Y1))


# ------------------------------------------------------------------------------------------ stock data

_stock_cache = {}


def stock_banner(b):
    if b not in _stock_cache:
        hdr, tex = split(read_g1t(os.path.join(PC, 'ui', 'battle', 'btl%02d_e.lzp' % b)))
        _stock_cache[b] = (hdr, tex)
    return _stock_cache[b]


def stock_strip(b):
    fid, w, h, data, _ = stock_banner(b)[1][1]
    return g1t_dump.decode('dxt5', w, h, data)


def stock_cells(b):
    fid, w, h, data, _ = stock_banner(b)[1][2]
    return g1t_dump.decode('dxt5', w, h, data)


def dxt5_region(W, H, px, used_w, used_h):
    """DXT5 of a W x H RGBA tuple list; blocks outside used_w x used_h are 16 zero bytes (stock layout)."""
    out = bytearray()
    for by in range(0, H, 4):
        for bx in range(0, W, 4):
            if bx >= used_w or by >= used_h:
                out += bytes(16)
                continue
            blk = [px[(by + y) * W + bx + x] for y in range(4) for x in range(4)]
            out += g1t_write._alpha_block([p[3] for p in blk]) + g1t_write._color_block([p[:3] for p in blk])
    return bytes(out)


def dxt1_region(W, H, rgb, used_w, used_h):
    """DXT1 (4-colour mode); rgb is a used_w x used_h list of RGB tuples; other blocks are 8 zero bytes."""
    out = bytearray()
    for by in range(0, H, 4):
        for bx in range(0, W, 4):
            if bx >= used_w or by >= used_h:
                out += bytes(8)
                continue
            out += g1t_write._color_block([rgb[(by + y) * used_w + bx + x] for y in range(4) for x in range(4)])
    return bytes(out)


# ------------------------------------------------------------------------------------------ texture 0 (art)

def ps2_art(k):
    import ps2fmt
    import tim2png
    d = ps2fmt.load(PS2_ART)
    if len(d) < 29 * ART_STRIDE:
        raise SystemExit('PS2 entry %d: unexpected size %d' % (PS2_ART, len(d)))
    w, h, rgba, _ = next(tim2png.pictures(d[k * ART_STRIDE:(k + 1) * ART_STRIDE]))
    if (w, h) != (512, 384):
        raise SystemExit('PS2 art %d: %dx%d' % (k, w, h))
    return w, h, rgba


def art_1280(bid, out, src, crop_y):
    k = NEW[bid][0]
    sdir = os.path.join(out, 'ui', 'battle', 'src')
    os.makedirs(sdir, exist_ok=True)
    w, h, rgba = ps2_art(k)
    pngio.write_png(os.path.join(sdir, 'ps2_art_%02d_512x384.png' % k), w, h, rgba)
    note = 'PS2 entry %d picture %d' % (PS2_ART, k)
    if src and os.path.exists(os.path.join(src, 'btl%02d_art.png' % bid)):
        w, h, rgba = pngio.read_png(os.path.join(src, 'btl%02d_art.png' % bid))
        note = os.path.join(src, 'btl%02d_art.png' % bid)
        if (w, h) == (1280, 720):
            return [tuple(rgba[i:i + 3]) for i in range(0, len(rgba), 4)], note + ' (as is)'
    y0 = int(round(crop_y * h / 384.0))
    ch = int(round(288 * h / 384.0))
    px = [tuple(rgba[((y0 + y) * w + x) * 4:((y0 + y) * w + x) * 4 + 3]) + (255,) for y in range(ch) for x in range(w)]
    big = g1t_write.resample(w, ch, px, 1280, 720, filt='bicubic', opaque=255)
    return [p[:3] for p in big], '%s, rows %d-%d of %d, bicubic to 1280x720' % (note, y0, y0 + ch, h)


# ------------------------------------------------------------------------------------------ textures 1, 2

_styles = {}


def strip_style():
    if 'strip' not in _styles:
        regs = [region(stock_strip(b), 1024, 0, 0, 680, 64) for b in (1, 2, 5, 7, 8, 11, 14, 15, 16)]
        sty = Style(regs, 680, 64, 'dark', STRIP['smooth'])
        prm = fit(STRIP, region(stock_strip(STRIP['ref'][0]), 1024, 0, 0, 680, 64))
        _styles['strip'] = (sty, prm)
    return _styles['strip']


def cell_style():
    if 'cell' not in _styles:
        regs = []
        for b in (4, 7, 9, 2, 5, 13):
            c = stock_cells(b)
            regs += [region(c, 512, 0, 112 * k, 392, 112) for k in range(4)]
        sty = Style(regs, 392, 112, 'dark', CELL['smooth'])
        rb, rk = STOCK_CELL[CELL['ref'][1]]
        prm = fit(CELL, region(stock_cells(rb), 512, 0, 112 * rk, 392, 112))
        _styles['cell'] = (sty, prm)
    return _styles['cell']


def wide_box(text, st, size, sx, left, base, w, h):
    """Ink box of the rendered text measured on a canvas 3x wider (nothing clipped on the right)."""
    m = render(text, st, size, sx, 3 * w, h, left, base)
    return ink_box([v >= 0.5 for v in m], 3 * w, h)


def title_strip(title):
    sty, prm = strip_style()
    text = title.upper()
    sx = prm['sx']
    x0, y0, x1, y1 = wide_box(text, STRIP, prm['size'], sx, prm['left'], prm['base'], 680, 64)
    if x1 > 668:  # narrow to fit, as the long stock titles are
        sx *= (668 - x0) / float(x1 - x0)
    m = render(text, STRIP, prm['size'], sx, 680, 64, prm['left'], prm['base'])
    return sty.apply(m), sx


def force_cell(text):
    if text in STOCK_CELL:
        return None
    sty, prm = cell_style()
    x0, y0, x1, y1 = wide_box(text, CELL, prm['size'], prm['sx'], prm['left'], prm['base'], 392, 112)
    X0, Y0, X1, Y1 = prm['box']
    sx = prm['sx'] * (X1 - X0) / float(x1 - x0)  # stock cells fill the same width whatever the text
    m = render(text, CELL, prm['size'], sx, 392, 112, prm['left'], prm['base'])
    return sty.apply(m, grunge=True)


def build_banner(bid, out, src=None, crop_y=CROP_Y):
    k, title, place, pc_map, forces = NEW[bid]
    bdir = os.path.join(out, 'ui', 'battle')
    pdir = os.path.join(bdir, 'preview')
    os.makedirs(pdir, exist_ok=True)
    rgb, note = art_1280(bid, out, src, crop_y)
    t0 = dxt1_region(2048, 1024, rgb, 1280, 720)
    strip, sx = title_strip(title)
    canvas = [(0, 0, 0, 0)] * (1024 * 64)
    for y in range(64):
        canvas[y * 1024:y * 1024 + 680] = strip[y * 680:(y + 1) * 680]
    t1 = dxt5_region(1024, 64, canvas, 680, 64)
    cells = (forces + [forces[0]] * 4)[:4]
    canvas = [(0, 0, 0, 0)] * (512 * 512)
    gen = {}
    for text in set(cells):
        gen[text] = force_cell(text)
    for n, text in enumerate(cells):
        if gen[text] is not None:
            for y in range(112):
                canvas[(112 * n + y) * 512:(112 * n + y) * 512 + 392] = gen[text][y * 392:(y + 1) * 392]
    t2 = bytearray(dxt5_region(512, 512, canvas, 392, 448))
    for n, text in enumerate(cells):
        if gen[text] is None:  # stock cell, copied block for block (28 block rows x 98 blocks)
            sb, sk = STOCK_CELL[text]
            src_data = stock_banner(sb)[1][2][3]
            for r in range(28):
                so = ((28 * sk + r) * 128) * 16
                do = ((28 * n + r) * 128) * 16
                t2[do:do + 98 * 16] = src_data[so:so + 98 * 16]
    g1t = pack([(0x06, 2048, 1024, t0), (0x08, 1024, 64, t1), (0x08, 512, 512, bytes(t2))])
    data = lzp_wrap(g1t)
    path = os.path.join(bdir, 'btl%02d_e.lzp' % bid)
    open(path, 'wb').write(data)
    # previews decoded from the written file
    _, tex = split(g1t_dump.unwrap(open(path, 'rb').read()))
    d0 = g1t_dump.decode('dxt1', 2048, 1024, tex[0][3])
    pngio.write_png(os.path.join(pdir, 'btl%02d_0_art_1280x720.png' % bid), 1280, 720,
                    pngio.crop(2048, 1024, d0, 0, 0, 1280, 720))
    d1 = g1t_dump.decode('dxt5', 1024, 64, tex[1][3])
    pngio.write_png(os.path.join(pdir, 'btl%02d_1_title_1024x64.png' % bid), 1024, 64, d1)
    d2 = g1t_dump.decode('dxt5', 512, 512, tex[2][3])
    pngio.write_png(os.path.join(pdir, 'btl%02d_2_forces_512x512.png' % bid), 512, 512, d2)
    print('btl%02d_e.lzp: %d bytes (G1T %d); art: %s; title "%s" x-scale %.2f; cells %s' % (
        bid, len(data), len(g1t), note, title.upper(), sx,
        ', '.join('%s (%s)' % (t, 'stock btl%02d cell %d' % STOCK_CELL[t] if gen[t] is None else 'generated')
                  for t in cells)), flush=True)


def stock_cell_blocks(battle, cell):
    data = stock_banner(battle)[1][2][3]
    return b''.join(data[((28 * cell + r) * 128) * 16:((28 * cell + r) * 128 + 98) * 16] for r in range(28))


def build_side(bid, out):
    """A stock banner with the winner's name of its PS2 scenario in the spare cell; every other byte is stock."""
    k, text, scn = SIDES[bid]
    path = os.path.join(PC, 'ui', 'battle', 'btl%02d_e.lzp' % bid)
    stock = read_g1t(path)
    if stock_cell_blocks(bid, k) != stock_cell_blocks(bid, 0):
        raise SystemExit('btl%02d cell %d is not a spare cell' % (bid, k))
    px = force_cell(text)
    blocks = stock_cell_blocks(*STOCK_CELL[text]) if px is None else dxt5_region(392, 112, px, 392, 112)
    g, o = bytearray(stock), tex_offset(stock, 2)
    for r in range(28):
        at = o + ((28 * k + r) * 128) * 16
        g[at:at + 98 * 16] = blocks[r * 98 * 16:(r + 1) * 98 * 16]
    bdir = os.path.join(out, 'ui', 'battle_sides')
    os.makedirs(os.path.join(bdir, 'preview'), exist_ok=True)
    data = lzp_wrap(bytes(g))
    if g1t_dump.unwrap(data) != g:
        raise SystemExit('btl%02d does not read back' % bid)
    open(os.path.join(bdir, 'btl%02d_e.lzp' % bid), 'wb').write(data)
    cells = g1t_dump.decode('dxt5', 512, 512, split(bytes(g))[1][2][3])
    pngio.write_png(os.path.join(bdir, 'preview', 'btl%02d.png' % bid), 400, 448,
                    over_grey(bytes(pngio.crop(512, 512, cells, 0, 0, 400, 448)), 400, 448))
    print('btl%02d_e.lzp: cell %d = %s (scenario %d, %s), %d bytes' % (
        bid, k, text, scn, 'stock art' if px is None else 'generated', len(data)), flush=True)


def over_grey(px, w, h, g=(70, 70, 70)):
    out = bytearray(w * h * 4)
    for i in range(w * h):
        p = px[i * 4:i * 4 + 4]
        for c in range(3):
            out[i * 4 + c] = (p[c] * p[3] + g[c] * (255 - p[3])) // 255
        out[i * 4 + 3] = 255
    return out


def comparison_sheets(out):
    """Stock strips/cells next to the new ones, over grey (preview/titles_vs_stock.png, forces_vs_stock.png)."""
    pdir = os.path.join(out, 'ui', 'battle', 'preview')
    rows = [('stock', b, stock_strip(b)) for b in (1, 5, 10, 15)]
    for bid in sorted(NEW):
        p = os.path.join(out, 'ui', 'battle', 'btl%02d_e.lzp' % bid)
        if os.path.exists(p):
            _, tex = split(read_g1t(p))
            rows.append(('new', bid, g1t_dump.decode('dxt5', 1024, 64, tex[1][3])))
    img = bytearray()
    for kind, b, px in rows:
        g = (70, 70, 70) if kind == 'stock' else (40, 70, 40)
        img += over_grey(bytes(pngio.crop(1024, 64, px, 0, 0, 700, 64)), 700, 64, g)
    pngio.write_png(os.path.join(pdir, 'titles_vs_stock.png'), 700, 64 * len(rows), img)
    cols = [stock_cells(b) for b in (4, 2)]
    for bid in sorted(NEW):
        p = os.path.join(out, 'ui', 'battle', 'btl%02d_e.lzp' % bid)
        if os.path.exists(p):
            _, tex = split(read_g1t(p))
            cols.append(g1t_dump.decode('dxt5', 512, 512, tex[2][3]))
    W = 400 * len(cols)
    img = bytearray(W * 448 * 4)
    for n, c in enumerate(cols):
        g = (70, 70, 70) if n < 2 else (40, 70, 40)
        part = over_grey(bytes(pngio.crop(512, 512, c, 0, 0, 400, 448)), 400, 448, g)
        pngio.paste(W, img, 400, 448, part, 400 * n, 0)
    pngio.write_png(os.path.join(pdir, 'forces_vs_stock.png'), W, 448, img)


# ------------------------------------------------------------------------------------------ viewdata

def view_records(path):
    d = open(path, 'rb').read()
    one, off, size = struct.unpack_from('<3I', d, 0)
    n = size // 0x9C
    return d, [[struct.unpack_from('<I12i', d, off + r * 0x9C + s * 52) for s in range(3)] for r in range(n)]


def sdf_map(m):
    import sdf
    p = sdf.stock_path(m) if m < 23 else os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf', 'stage%02d.sdf' % m)
    s = sdf.load(p)
    return s.cx, s.cz, s.L['cell'], s.L['hscale'], [v & 0xFFFF for v in s.heights]


def convert_record(rec, H):
    out = []
    for seg in rec:
        v = list(seg)
        for i in range(1, 13, 3):
            v[i + 1] = -v[i + 1]
            v[i + 2] = H * 250 - v[i + 2]
        out.append(tuple(v))
    return out


def build_view(out):
    stock, pc = view_records(os.path.join(PC, 'common', 'viewdata.bin'))
    ps2d = open(os.path.join(ROOT, 'extracted', 'ps2', '%04d.bin' % PS2_VIEW), 'rb').read()
    _, ps2 = view_records(os.path.join(ROOT, 'extracted', 'ps2', '%04d.bin' % PS2_VIEW))
    if len(pc) != 19 or len(ps2) != 24 or struct.unpack_from('<3I', ps2d, 0) != (1, 12, 24 * 0x9C):
        raise SystemExit('unexpected viewdata layouts: PC %d, PS2 %d records' % (len(pc), len(ps2)))
    body = bytearray(stock[12:12 + 19 * 0x9C])
    body += bytes(6 * 0x9C)                                   # battles 19-24: zero = no fly-over
    for bid in sorted(NEW):
        H = sdf_map(NEW[bid][3])[1]
        for seg in convert_record(ps2[19 + bid - 25], H):
            body += struct.pack('<I12i', *seg)
    data = struct.pack('<3I', 1, 12, 30 * 0x9C) + bytes(body)
    assert len(data) == 4692
    path = os.path.join(out, 'common', 'viewdata.bin')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').write(data)
    print('viewdata.bin: %d bytes, 30 records (0-18 stock, 19-24 zero, 25-29 = PS2 records 19-23 converted)' % len(data))


# ------------------------------------------------------------------------------------------ name rows

PACKS = {'snsel': (os.path.join('ui', 'snsel_e.lzp'), 20, 392, SNSEL),
         'narr': (os.path.join('ui', 'narration', 'narration_e.lzp'), 2, 240, NARR)}


def pack_base(rel):
    inst = os.path.join(GAME_MODS, rel)
    return (inst, 'installed copy') if os.path.exists(inst) else (os.path.join(PC, rel), 'stock')


def name_style(key, g1t):
    if key not in _styles:
        rel, ti, used, st = PACKS[key]
        o = tex_offset(g1t, ti)
        W = 512 if key == 'snsel' else 1024
        regs = [region(g1t[o:o + W * 1024 * 4], W, 0, 40 * r, used, 40) for r in range(19)]
        _styles[key] = (Style(regs, used, 40, st['ink'], st['smooth']), fit(dict(st, W=used), regs[st['ref'][0]]))
    return _styles[key]


def name_row_px(key, g1t, text):
    rel, ti, used, st = PACKS[key]
    sty, prm = name_style(key, g1t)
    st = dict(st, W=used)
    sx = prm['sx']
    if prm['left'] == 'center':
        m = render(text, st, prm['size'], sx, 3 * used, 40, 'center', prm['base'])
        x0, y0, x1, y1 = ink_box([v >= 0.5 for v in m], 3 * used, 40)
    else:
        x0, y0, x1, y1 = wide_box(text, st, prm['size'], sx, prm['left'], prm['base'], used, 40)
    if x1 - x0 > used - 14:
        sx *= (used - 14) / float(x1 - x0)
    m = render(text, st, prm['size'], sx, used, 40, prm['left'], prm['base'])
    return sty.apply(m)


def build_names(out):
    for key, (rel, ti, used, st) in PACKS.items():
        path, origin = pack_base(rel)
        g1t = bytearray(read_g1t(path))
        hdr, tex = split(bytes(g1t))
        fid, W, H = tex[ti][:3]
        if (fid, H) != (0x01, 1024) or len(tex[ti][3]) < W * H * 4:
            raise SystemExit('%s texture %d: unexpected %s' % (rel, ti, (fid, W, H)))
        o = tex_offset(bytes(g1t), ti)
        for row, bid in enumerate(sorted(NEW), 19):
            text = NEW[bid][1] if key == 'snsel' else NEW[bid][2]
            px = name_row_px(key, bytes(g1t), text)
            for y in range(40):
                for x in range(used):
                    q = o + ((40 * row + y) * W + x) * 4
                    g1t[q:q + 4] = bytes(px[y * used + x])
            print('%s row %d: %s' % (key, row, text), flush=True)
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data = lzp_wrap(bytes(g1t))
        open(dst, 'wb').write(data)
        pv = bytearray()
        tw = used
        for y in range(24 * 40):
            for x in range(tw):
                q = o + (y * W + x) * 4
                p = g1t[q:q + 4]
                bg = 70 if (y // 40) % 2 else 100
                pv += bytes(((p[0] * p[3] + bg * (255 - p[3])) // 255, (p[1] * p[3] + bg * (255 - p[3])) // 255,
                             (p[2] * p[3] + bg * (255 - p[3])) // 255, 255))
        pdir = os.path.join(out, 'ui', 'battle', 'preview')
        os.makedirs(pdir, exist_ok=True)
        pngio.write_png(os.path.join(pdir, 'names_%s_rows0-23.png' % key), tw, 24 * 40, pv)
        print('%s: from %s (%s), wrote %s (%d bytes, G1T %d)' % (key, os.path.relpath(path, ROOT), origin,
                                                                  os.path.relpath(dst, ROOT), len(data), len(g1t)))


# ------------------------------------------------------------------------------------------ Free Mode previews

# ui/snsel_e.lzp textures 1-19 are the Free Mode preview pictures of battles 0-18: DXT1 1024x512, the
# picture in the top 1024x416 (desc 0x7115D8 + 16*b = {tex, tex, 0, 0, 1024, 416, 1024, 512}; FUN_005baa20
# skips battles >= 0x13). Textures 24-28 are appended for battles 25-29 and reached through ps2battles'
# C-PREVIEW / R-PREVIEW, which recognise the pack by its LZP2 size field (SNSEL_EXT_G1T).
PREVIEW_FIRST = 24
SNSEL_STOCK_COUNT, SNSEL_STOCK_G1T = 24, 8552860
SNSEL_EXT_G1T = SNSEL_STOCK_G1T + len(NEW) * (8 + 8 + 1024 * 512 // 2)
# PS2 entry-22 window per battle: rows y..y+208 of the 512x384 picture (1024/416 aspect, upscaled x2).
# The PS2 lettering starts at about row 315, so every window ends above it.
PREVIEW_CROP = {25: 30, 26: 70, 27: 70, 28: 40, 29: 40}


def preview_rgb(bid, src):
    """1024x416 RGB tuples: --src DIR/btlNN_preview.png (1024x416 as is, other sizes resampled), else PS2 art."""
    k = NEW[bid][0]
    p = os.path.join(src, 'btl%02d_preview.png' % bid) if src else None
    if p and os.path.exists(p):
        w, h, rgba = pngio.read_png(p)
        px = [tuple(rgba[i:i + 3]) + (255,) for i in range(0, len(rgba), 4)]
        note = p
    else:
        w0, h0, rgba = ps2_art(k)
        y0 = PREVIEW_CROP[bid]
        w, h = w0, 208
        px = [tuple(rgba[((y0 + y) * w0 + x) * 4:((y0 + y) * w0 + x) * 4 + 3]) + (255,)
              for y in range(h) for x in range(w)]
        note = 'PS2 entry %d picture %d, rows %d-%d' % (PS2_ART, k, y0, y0 + h)
    if (w, h) != (1024, 416):
        px = g1t_write.resample(w, h, px, 1024, 416, filt='bicubic', opaque=255)
        note += ', bicubic %dx%d -> 1024x416' % (w, h)
    return [p_[:3] for p_ in px], note


def build_previews(out, src=None):
    rel = os.path.join('ui', 'snsel_e.lzp')
    path = os.path.join(out, rel)
    origin = 'names output'
    if not os.path.exists(path):
        path, origin = pack_base(rel)
    g1t = read_g1t(path)
    hdr, tex = split(g1t)
    count = hdr[2]
    if count not in (SNSEL_STOCK_COUNT, SNSEL_STOCK_COUNT + len(NEW)):
        raise SystemExit('%s: %d textures, expected %d or %d' % (path, count, SNSEL_STOCK_COUNT,
                                                                 SNSEL_STOCK_COUNT + len(NEW)))
    base = append_textures(EMPTY_G1T, [t[4] for t in tex[:SNSEL_STOCK_COUNT]])
    if count == SNSEL_STOCK_COUNT and base != g1t:
        raise SystemExit('%s: the 24-texture rebuild is not byte-identical' % path)
    if len(base) != SNSEL_STOCK_G1T:
        raise SystemExit('%s: 24-texture G1T is %d bytes, expected %d' % (path, len(base), SNSEL_STOCK_G1T))
    recs = []
    pdir = os.path.join(out, 'ui', 'battle', 'preview')
    os.makedirs(pdir, exist_ok=True)
    for n, bid in enumerate(sorted(NEW)):
        rgb, note = preview_rgb(bid, src)
        data = dxt1_region(1024, 512, rgb, 1024, 416)
        recs.append(tex_record(0x06, 1024, 512, data))
        dec = g1t_dump.decode('dxt1', 1024, 512, data)
        pngio.write_png(os.path.join(pdir, 'snsel%02d_preview_1024x416.png' % (PREVIEW_FIRST + n)), 1024, 416,
                        bytes(dec[:1024 * 416 * 4]))
        print('snsel texture %d = battle %d (%s): %s' % (PREVIEW_FIRST + n, bid, NEW[bid][1], note), flush=True)
    g = append_textures(base, recs)
    if len(g) != SNSEL_EXT_G1T:
        raise SystemExit('extended G1T is %d bytes, expected %d' % (len(g), SNSEL_EXT_G1T))
    dst = os.path.join(out, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    data = lzp_wrap(g)
    open(dst, 'wb').write(data)
    print('snsel previews: from %s (%s), wrote %s (%d bytes, G1T %d = LZP2 size field, %d textures)'
          % (os.path.relpath(path, ROOT), origin, os.path.relpath(dst, ROOT), len(data), len(g),
             SNSEL_STOCK_COUNT + len(NEW)))


# ------------------------------------------------------------------------------------------ validate

def corr(a, b):
    pr = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    n = len(pr)
    if n < 0.7 * len(a):
        return -1.0
    ma = sum(p[0] for p in pr) / n
    mb = sum(p[1] for p in pr) / n
    sab = sum((x - ma) * (y - mb) for x, y in pr)
    sa = math.sqrt(sum((x - ma) ** 2 for x, _ in pr))
    sb = math.sqrt(sum((y - mb) ** 2 for _, y in pr))
    return sab / (sa * sb) if sa and sb else 0.0


def highpass(v, w, h, r=3):
    out = []
    for y in range(h):
        for x in range(w):
            if v[y * w + x] is None:
                out.append(None)
                continue
            s = n = 0
            for yy in range(max(0, y - r), min(h, y + r + 1)):
                for xx in range(max(0, x - r), min(w, x + r + 1)):
                    q = v[yy * w + xx]
                    if q is not None:
                        s += q
                        n += 1
            out.append(v[y * w + x] - s / n)
    return out


def validate_mapping():
    """PS2 picture k vs stock texture-0 art b: 64x48 PS2 luma grid (8 px cells, high-passed) against the stock
    art sampled at x = 8s*gx + X0 (s = 720/384, X0 searched 0..320 step 16, y = 8s*gy)."""
    import ps2fmt
    import tim2png
    d = ps2fmt.load(PS2_ART)
    GW, GH = 64, 48
    P = []
    for k in range(29):
        _, _, p, _ = next(tim2png.pictures(d[k * ART_STRIDE:(k + 1) * ART_STRIDE]))
        g = []
        for gy in range(GH):
            for gx in range(GW):
                s = 0
                for y in range(gy * 8, gy * 8 + 8, 2):
                    for x in range(gx * 8, gx * 8 + 8, 2):
                        o = (y * 512 + x) * 4
                        s += p[o] * .299 + p[o + 1] * .587 + p[o + 2] * .114
                g.append(s / 16)
        P.append(highpass(g, GW, GH))
    s = 720 / 384.0
    print('PS2 entry 22 picture k vs stock btlNN texture 0 (r = correlation of high-passed luma; X0 = left edge '
          'of the PS2 picture in the 1280-wide stock art)')
    best_new = []
    for b in range(24):
        fid, w, h, data, _ = stock_banner(b)[1][0]
        px = g1t_dump.decode('dxt1', w, h, data)
        L = [0.0] * (320 * 180)
        for y in range(720):
            for x in range(1280):
                o = (y * 2048 + x) * 4
                L[(y // 4) * 320 + x // 4] += (px[o] * .299 + px[o + 1] * .587 + px[o + 2] * .114) / 16

        def samp(X, Y):
            x, y = X / 4 - 0.5, Y / 4 - 0.5
            if x < 0 or y < 0 or x > 319 or y > 179:
                return None
            x0, y0 = int(x), int(y)
            x1, y1 = min(319, x0 + 1), min(179, y0 + 1)
            fx, fy = x - x0, y - y0
            return ((L[y0 * 320 + x0] * (1 - fx) + L[y0 * 320 + x1] * fx) * (1 - fy) +
                    (L[y1 * 320 + x0] * (1 - fx) + L[y1 * 320 + x1] * fx) * fy)
        grids = []
        for X0 in range(0, 321, 16):
            g = []
            for gy in range(GH):
                for gx in range(GW):
                    cx, cy = (gx * 8 + 4) * s + X0, (gy * 8 + 4) * s
                    vals = [samp(cx + dx, cy + dy) for dx in (-2 * s, 2 * s) for dy in (-2 * s, 2 * s)]
                    g.append(None if None in vals else sum(vals) / 4)
            grids.append((X0, highpass(g, GW, GH)))
        row = [max((corr(P[k], g), X0) for X0, g in grids) for k in range(29)]
        rs = sorted(((r, k, X0) for k, (r, X0) in enumerate(row)), reverse=True)
        other = max(r for r, k, _ in rs if k != b)
        best_new.append(max(row[k][0] for k in range(24, 29)))
        print('  btl%02d: best PS2 %2d r %.3f (X0 %3d); r(same id) %.3f; best other %.3f %s' % (
            b, rs[0][1], rs[0][0], rs[0][2], row[b][0], other, 'OK' if rs[0][1] == b else 'MISMATCH'), flush=True)
    print('  PS2 24-28 against any stock banner: max r %.3f (no stock banner shows them)' % max(best_new))


def validate_camera():
    import sdf  # noqa: F401  (tools/stage)
    _, pc = view_records(os.path.join(PC, 'common', 'viewdata.bin'))
    _, ps2 = view_records(os.path.join(ROOT, 'extracted', 'ps2', '%04d.bin' % PS2_VIEW))
    maps = {}

    def M(m):
        if m not in maps:
            maps[m] = sdf_map(m)
        return maps[m]

    def ground(m, x, z):
        cx, cz, cell, hs, H = M(m)
        c, r = x / cell, z / cell
        if not (0 <= c <= cx and 0 <= r <= cz):
            return None
        c0, r0 = min(cx - 1, int(c)), min(cz - 1, int(r))
        fc, fr, W = c - c0, r - r0, cx + 1
        h = ((H[r0 * W + c0] * (1 - fc) + H[r0 * W + c0 + 1] * fc) * (1 - fr) +
             (H[(r0 + 1) * W + c0] * (1 - fc) + H[(r0 + 1) * W + c0 + 1] * fc) * fr)
        return h * hs

    def score(rec, m):
        ins = tot = 0
        eye, tgt = [], []
        for seg in rec:
            if seg[0] == 0:
                continue
            for t in (0, .25, .5, .75, 1):
                for base, lst in ((1, eye), (7, tgt)):
                    x = seg[base] * (1 - t) + seg[base + 3] * t
                    y = seg[base + 1] * (1 - t) + seg[base + 4] * t
                    z = seg[base + 2] * (1 - t) + seg[base + 5] * t
                    g = ground(m, x, z)
                    tot += 1
                    if g is not None:
                        ins += 1
                        lst.append(y - g)
        med = (lambda a: sorted(a)[len(a) // 2] if a else float('nan'))
        return ins / float(tot), med(eye), med([abs(v) for v in tgt]), (min(eye) if eye else float('nan'))

    bmap = (lambda b: b if b < 4 else (3 if b == 4 else b - 1))
    cand = list(range(18)) + list(range(24, 29))
    print('camera: inside = share of path samples on the map; eye = median eye height over the terrain; '
          '|t-g| = median |target - terrain|; min = lowest eye height (negative = under ground)')
    print('  stock PC records 0-18 on their own maps: eye %d..%d, |t-g| %d..%d, min eye %d..%d' % tuple(
        f(v) for v in zip(*[score(pc[b], bmap(b))[1:4] for b in range(19)]) for f in (min, max)))

    def rank(rec_fn, true):
        sc = []
        for m in cand:
            i, e, t, mn = score(rec_fn(M(m)[1]), m)
            sc.append((t if i > 0.99 and mn > -100 else 1e9, m, e, mn))
        sc.sort()
        return [x[1] for x in sc].index(true) + 1, sc
    ranks = [rank(lambda H, b=b: convert_record(ps2[b], H), bmap(b))[0] for b in range(19)]
    print('  control, PS2 records 0-18 converted: rank of the true map among %d maps by |t-g|: %s '
          '(rank 1 for %d of 19)' % (len(cand), ranks, ranks.count(1)))
    print('  PS2 records 19-23 converted with each new map (inside eye |t-g| min):')
    for r in range(19, 24):
        cells = []
        for m in range(24, 29):
            cells.append('m%d %.2f %5d %5d %5d' % ((m,) + tuple(int(v) if i else v for i, v in
                                                              enumerate(score(convert_record(ps2[r], M(m)[1]), m)))))
        rk, sc = rank(lambda H, r=r: convert_record(ps2[r], H), r + 5)
        print('   r%d -> map %d: rank %d of %d | %s' % (r, r + 5, rk, len(cand), ' | '.join(cells)))
    print('  Challenge-arena reading (records 19-23 = battles 19-23 on maps 18-22), inside share:',
          [round(score(convert_record(ps2[r], M(r - 1)[1]), r - 1)[0], 2) for r in range(19, 24)])


def validate(full, out):
    print('1. G1T writer and LZP2 framing on the stock banners btl00-23')
    ok = 0
    for b in range(24):
        raw = open(os.path.join(PC, 'ui', 'battle', 'btl%02d_e.lzp' % b), 'rb').read()
        g1t = g1t_dump.unwrap(raw)
        hdr, tex = split(g1t)
        rebuilt = pack([(f, w, h, d) for f, w, h, d, _ in tex])
        recs = all(tex_record(f, w, h, d) == rec for f, w, h, d, rec in tex)
        blocks, end = lzp_frame(raw)
        frame = len(blocks) == 1 and end == len(raw) and blocks[0][0] == 0x3F8147AE and blocks[0][1] == len(g1t)
        same = rebuilt == g1t
        ok += same and recs and frame
        line = '  btl%02d: G1T %d bytes rebuilt byte-exact %s, records %s, stock framing (1 block, no pad) %s' % (
            b, len(g1t), same, recs, frame)
        if full or b in (0, 23):
            ours = lzp_wrap(g1t)
            ob, oend = lzp_frame(ours)
            line += '; LZP2 ours %d vs stock %d bytes, our stream decodes to the G1T %s, stream identical %s' % (
                len(ours), len(raw), g1t_dump.unwrap(ours) == g1t, ours == raw)
        print(line, flush=True)
    print('  %d of 24 rebuilt byte-exact with stock framing' % ok)
    print('2. PS2 art <-> battle mapping')
    validate_mapping()
    print('3. Overview camera')
    validate_camera()
    print('4. Built files')
    for bid in sorted(NEW):
        p = os.path.join(out, 'ui', 'battle', 'btl%02d_e.lzp' % bid)
        if not os.path.exists(p):
            print('  btl%02d_e.lzp missing' % bid)
            continue
        raw = open(p, 'rb').read()
        g1t = g1t_dump.unwrap(raw)
        hdr, tex = split(g1t)
        sh, st = stock_banner(0)
        blocks, end = lzp_frame(raw)
        lay = [t[:3] for t in tex] == [t[:3] for t in st] and hdr == sh and len(g1t) == len(read_g1t(
            os.path.join(PC, 'ui', 'battle', 'btl00_e.lzp'))) and len(blocks) == 1 and end == len(raw)
        z0 = all(tex[0][3][((by * 512) + bx) * 8:((by * 512) + bx) * 8 + 8] == bytes(8)
                 for by in range(256) for bx in range(512) if bx >= 320 or by >= 180)
        print('  btl%02d_e.lzp: %d bytes, header/layout identical to stock %s, art-outside blocks zero %s' % (
            bid, len(raw), lay, z0))
    p = os.path.join(out, 'common', 'viewdata.bin')
    if os.path.exists(p):
        d = open(p, 'rb').read()
        stock = open(os.path.join(PC, 'common', 'viewdata.bin'), 'rb').read()
        print('  viewdata.bin: %d bytes (engine expects 4692), header %s, records 0-18 = stock %s, 19-24 zero %s' % (
            len(d), struct.unpack_from('<3I', d, 0), d[12:12 + 19 * 0x9C] == stock[12:],
            d[12 + 19 * 0x9C:12 + 25 * 0x9C] == bytes(6 * 0x9C)))
    for key, (rel, ti, used, st) in PACKS.items():
        p = os.path.join(out, rel)
        if not os.path.exists(p):
            print('  %s missing' % rel)
            continue
        base, origin = pack_base(rel)
        a, bb = read_g1t(base), read_g1t(p)
        if key == 'snsel':  # textures 24-28 (previews) are checked separately; compare the first 24
            full_bb = bb
            a, bb = [append_textures(EMPTY_G1T, [t[4] for t in split(g)[1][:SNSEL_STOCK_COUNT]]) for g in (a, bb)]
            hb, tb = split(full_bb)
            if hb[2] == SNSEL_STOCK_COUNT + len(NEW):
                okp = len(full_bb) == SNSEL_EXT_G1T and all(
                    t[4][:8] == tex_record(0x06, 1024, 512, b'') and len(t[3]) == 1024 * 512 // 2 and
                    t[3][104 * 256 * 8:] == bytes(24 * 256 * 8) for t in tb[SNSEL_STOCK_COUNT:])
                print('  %s: textures %d-%d (previews) DXT1 1024x512, rows >= 416 zero, G1T %d bytes (= %d) %s' % (
                    rel, PREVIEW_FIRST, PREVIEW_FIRST + len(NEW) - 1, len(full_bb), SNSEL_EXT_G1T, okp))
            else:
                print('  %s: %d textures, no previews (run `previews`)' % (rel, hb[2]))
        o = tex_offset(a, ti)
        W = 512 if key == 'snsel' else 1024
        diff = [i for i in range(len(a)) if a[i] != bb[i]] if len(a) == len(bb) else None
        inside = diff is not None and all(o <= i < o + W * 1024 * 4 and 760 <= (i - o) // 4 // W < 960 and
                                          (i - o) // 4 % W < used for i in diff)
        print('  %s: G1T same size %s, %d bytes differ from the %s pack, all inside rows 760-959 x < %d: %s' % (
            rel, len(a) == len(bb), len(diff or []), origin, used, inside))


# ------------------------------------------------------------------------------------------ main

def main():
    args = sys.argv[1:]

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return default
    out = opt('--out', os.path.join(ROOT, 'extracted', 'port'))
    src = opt('--src')
    crop_y = int(opt('--crop-y', CROP_Y))
    full = '--full' in args
    args = [a for a in args if a != '--full']
    cmd = args[0] if args else ''
    if cmd in ('build', 'all'):
        ids = [int(a) for a in args[1:]] or sorted(NEW)
        for bid in ids:
            build_banner(bid, out, src, crop_y)
        comparison_sheets(out)
    if cmd in ('sides', 'all'):
        for bid in [int(a) for a in args[1:]] or sorted(SIDES):
            build_side(bid, out)
    if cmd in ('view', 'all'):
        build_view(out)
    if cmd in ('names', 'all'):
        build_names(out)
    if cmd in ('names', 'previews', 'all'):  # after names: snsel_e.lzp carries both
        build_previews(out, src)
    if cmd == 'validate':
        validate(full, out)
    if cmd not in ('build', 'sides', 'view', 'names', 'previews', 'all', 'validate'):
        print(__doc__)


if __name__ == '__main__':
    main()
