"""Meng Huo's interface art for officer slot 41, from the player's own Empires disc and PC files.

  python -I tools/ps3/menghuo_art.py [--textures <folder>] <iso|folder> <extracted/pc> <mods folder> <out mods folder> [preview folder]

<mods folder> holds the installed station_e.lzp (or the stock one is used) and the 2x textures, if any
(--textures: they are in this folder instead). DW6_JOBS caps the worker processes.
Every sheet has a free cell, so no other officer's picture changes:

  ui/station_e.lzp   29 round-the-map icon   cell 61   frame of the empty icon 60 + his portrait
                     30 dialogue face        cell 61   Empires' own cell, copied without re-encoding
                     33 select-screen strip  cell 42   (41 is the highlight ring)
                     35 name plate           cell 41   "Meng" + "Hu" + "o" from three officers' plates
  ui/charasel_e.lzp  8  large portrait       the free third place of the bottom row
  guests/menghuo/chara41.lzp                 portrait, three weapon cards, black name, icon

A changed sheet has a new CRC, so its 2x version is written again under the new name (texture_replace).
Pure Python; each sheet is drawn at 2x first and averaged down for the game's own size.
"""
import math
import os
import struct
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE] + [os.path.join(ROOT, d) for d in ('ui', 'g1t', 'linkdata')]
import battle_banners as bb  # noqa: E402
import empires  # noqa: E402
import g1m_ps3  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import pngio  # noqa: E402

JOBS = max(1, int(os.environ.get('DW6_JOBS') or 6))
PACK, CARD, STATION, FACE_TEX, FACE_CELL = 773, 824, 3, 58, 41   # entries on the disc


class Image:
    """w x h pixels, a flat list of premultiplied [r, g, b, a] floats 0-255."""
    def __init__(self, w, h, px=None):
        self.w, self.h = w, h
        self.px = px if px is not None else [(0.0, 0.0, 0.0, 0.0)] * (w * h)

    @classmethod
    def from_rgba(cls, w, h, raw, bgra=False):
        px = []
        for o in range(0, w * h * 4, 4):
            r, g, b, a = raw[o:o + 4]
            if bgra:
                r, b = b, r
            f = a / 255
            px.append((r * f, g * f, b * f, float(a)))
        return cls(w, h, px)

    def crop(self, x, y, w, h):
        out = []
        for j in range(y, y + h):
            for i in range(x, x + w):
                out.append(self.px[j * self.w + i] if 0 <= i < self.w and 0 <= j < self.h else (0.0,) * 4)
        return Image(w, h, out)

    def resize(self, w, h):
        if (w, h) == (self.w, self.h):
            return self
        return self._pass(w)._turn()._pass(h)._turn()

    def _turn(self):
        return Image(self.h, self.w, [self.px[y * self.w + x] for x in range(self.w) for y in range(self.h)])

    def _pass(self, w):
        scale = self.w / w
        support = 2.0 * max(1.0, scale)
        taps = []
        for x in range(w):                       # Lanczos-2, widened when shrinking
            c = (x + 0.5) * scale - 0.5
            t = []
            for i in range(math.ceil(c - support), math.floor(c + support) + 1):
                d = (i - c) / max(1.0, scale)
                k = 1.0 if abs(d) < 1e-6 else 0.0 if abs(d) >= 2 else \
                    2 * math.sin(math.pi * d) * math.sin(math.pi * d / 2) / (math.pi * d) ** 2
                if k:
                    t.append((min(max(i, 0), self.w - 1), k))
            s = sum(k for _, k in t)
            taps.append([(i, k / s) for i, k in t])
        out = []
        for y in range(self.h):
            row = self.px[y * self.w:(y + 1) * self.w]
            for t in taps:
                r = g = b = a = 0.0
                for i, k in t:
                    p = row[i]
                    r += p[0] * k
                    g += p[1] * k
                    b += p[2] * k
                    a += p[3] * k
                a = min(max(a, 0.0), 255.0)
                out.append((min(max(r, 0.0), a), min(max(g, 0.0), a), min(max(b, 0.0), a), a))
        return Image(w, self.h, out)

    def doubled(self):
        """every pixel four times: half() gives exactly this picture back, which resize() does not"""
        return Image(2 * self.w, 2 * self.h, [self.px[y // 2 * self.w + x // 2] for y in range(2 * self.h) for x in range(2 * self.w)])

    def half(self):
        out, w = [], self.w
        for y in range(0, self.h, 2):
            for x in range(0, w, 2):
                q = (self.px[y * w + x], self.px[y * w + x + 1], self.px[(y + 1) * w + x], self.px[(y + 1) * w + x + 1])
                out.append(tuple(sum(p[c] for p in q) / 4 for c in range(4)))
        return Image(w // 2, self.h // 2, out)

    def paste(self, other, x0, y0, mask=None):
        """`other` over this image; mask(x, y) in other's pixels, 0-1."""
        for y in range(max(0, -y0), min(other.h, self.h - y0)):
            for x in range(max(0, -x0), min(other.w, self.w - x0)):
                p = other.px[y * other.w + x]
                m = 1.0 if mask is None else mask(x, y)
                if p[3] <= 0 or m <= 0:
                    continue
                o = (y + y0) * self.w + x + x0
                q, k = self.px[o], 1 - p[3] * m / 255
                self.px[o] = tuple(p[c] * m + q[c] * k for c in range(4))

    def map(self, f):
        """f(r, g, b) on the plain colours"""
        out = []
        for r, g, b, a in self.px:
            if a > 0:
                k = 255 / a
                r, g, b = (min(max(v, 0), 255) * a / 255 for v in f(r * k, g * k, b * k))
            out.append((r, g, b, a))
        return Image(self.w, self.h, out)

    def with_parts(self, *parts):
        for im, x in parts:
            self.paste(im, x, 0)
        return self

    def tuples(self):
        out = []
        for r, g, b, a in self.px:
            k = 255 / a if a > 0 else 0
            out.append(tuple(min(255, int(v + 0.5)) for v in (r * k, g * k, b * k, a)))
        return out


def grey(r, g, b):
    return 0.30 * r + 0.59 * g + 0.11 * b


# --- textures -----------------------------------------------------------------
def encode(part):
    w, h, px = part
    return bb.dxt5_region(w, h, px, w, h)


class Sheet:
    """One texture whose cells are read and written; fmt dxt5 or rgba8 (bytes B, G, R, A)."""
    def __init__(self, fmt, w, h, data):
        self.fmt, self.w, self.h, self.data = fmt, w, h, bytearray(data)

    def blocks(self, x, y, w, h):
        bpr = self.w // 4
        return b''.join(bytes(self.data[(by * bpr + x // 4) * 16:][:w // 4 * 16])
                        for by in range(y // 4, (y + h) // 4))

    def put_blocks(self, x, y, w, h, blocks):
        bpr, rb = self.w // 4, w // 4 * 16
        for i, by in enumerate(range(y // 4, (y + h) // 4)):
            o = (by * bpr + x // 4) * 16
            self.data[o:o + rb] = blocks[i * rb:(i + 1) * rb]

    def get(self, x, y, w, h):
        if self.fmt == 'dxt5':
            return Image.from_rgba(w, h, g1t_dump.decode('dxt5', w, h, self.blocks(x, y, w, h)))
        raw = b''.join(bytes(self.data[((y + j) * self.w + x) * 4:][:w * 4]) for j in range(h))
        return Image.from_rgba(w, h, raw, bgra=True)

    def put(self, x, y, im):
        px = im.tuples()
        if self.fmt == 'dxt5':
            n = 128 if im.w * im.h > 300000 else im.h       # large pictures in strips, side by side
            parts = [(im.w, min(n, im.h - j), px[j * im.w:(j + n) * im.w]) for j in range(0, im.h, n)]
            if len(parts) == 1:
                blocks = [encode(parts[0])]
            else:
                with ProcessPoolExecutor(min(4, JOBS)) as ex:
                    blocks = list(ex.map(encode, parts))
            self.put_blocks(x, y, im.w, im.h, b''.join(blocks))
            return
        for j in range(im.h):
            o = ((y + j) * self.w + x) * 4
            self.data[o:o + im.w * 4] = b''.join(bytes((p[2], p[1], p[0], p[3])) for p in px[j * im.w:(j + 1) * im.w])

    def crc(self):
        return '%08x' % zlib.crc32(bytes(self.data))


def pc_sheet(g1t, i):
    _, _, fmt, w, h, data = list(g1t_dump.textures(g1t))[i]
    return Sheet(fmt, w, h, data)


def ps3_sheet(blob, i):
    d = g1t_dump.unwrap(blob)
    hdr, n = struct.unpack_from('>2I', d, 12)
    p = hdr + struct.unpack_from(f'>{n}I', d, hdr)[i]
    fmt, bpp = g1t_dump.FORMATS[d[p + 1]]
    dim = g1m_ps3.NIBSWAP8[d[p + 2]]
    w, h = 1 << (dim & 15), 1 << (dim >> 4)
    data = d[p + 8:p + 8 + int(w * h * bpp)]
    return Sheet(fmt, w, h, g1m_ps3.bswap32_bytes(data) if fmt == 'rgba8' else data)


def dds_sheet(path, sheet):
    d = open(path, 'rb').read()
    h, w = struct.unpack_from('<2I', d, 12)
    if (w, h) != (2 * sheet.w, 2 * sheet.h) or len(d) != 128 + len(sheet.data) * 4:
        raise SystemExit(f'{path}: not a 2x version')
    return d[:128], Sheet(sheet.fmt, w, h, d[128:])


# --- the pictures, all at 2x -----------------------------------------------------
def icon(portrait, frame, size):
    """Diamond icon: warm, pale, the head in front of the upper edges, the chest behind the lower ones."""
    k = size / 256                                # the frame is drawn 256 wide
    s = 0.50 * k
    head = portrait.crop(0, 0, 712, 700).resize(round(712 * s), round(700 * s))
    # brightness of the stock icons; the portrait fades out at the top of the hair, the icons do not
    head = head.map(lambda r, g, b: tuple(255 * ((grey(r, g, b) * w + v * 0.42) / 255) ** 0.72
                                          for v, w in ((r, .62), (g, .585), (b, .53))))
    head.px = [tuple(v * min(255 / p[3], 2.2) for v in p) if p[3] > 0 else p for p in head.px]
    cx, cy, half = 131 * k, 134 * k, 92 * k       # centre and inner half diagonal of the frame
    ox, oy = round(cx - 345 * s), round(cy - 262 * s)

    def mask(x, y):
        x, y = x + ox - cx, y + oy - cy
        inside = (half - abs(x) - abs(y)) / (3 * k)
        ex, ey = x / (78 * k), (y + 40 * k) / (92 * k)
        over_edge = (1 - math.hypot(ex, ey)) * 14 if y < 12 * k else 0
        return min(1, max(0, inside, over_edge))
    out = Image(size, size, list(frame.resize(size, size).px))
    out.paste(head, ox, oy, mask)
    return out


def strip_frame(sheet):
    """What all 41 stock strips have in common, for each pixel: (share of the face, the rest: rim, outline and shadow).

    The rim is mixed with the face under it. How much of the face shows is how much the 41 pictures differ there, against
    how much they differ a little further in; what remains of their mean without that share is the rim.
    sheet.exact: without a 2x version the stock pixels as they are, so that the rim stays as sharp as theirs."""
    w, h, deep = 128, 368, 5
    cells = [sheet.exact(n % 4 * w, n // 4 * h, w, h).px for n in range(41)]
    alpha = [sum(c[i][3] for c in cells) / 41 for i in range(w * h)]
    full = [a > 250 for a in alpha]
    disc = sorted((x * x + y * y, x, y) for x in range(-deep, deep + 1) for y in range(-deep, deep + 1) if x * x + y * y <= deep * deep)
    core = set()
    for y in range(deep, h - deep):
        for x in range(deep, w - deep):
            if full[y * w + x] and all(full[(y + b) * w + x + a] for _, a, b in disc[-20:]):
                core.add((x, y))
    reach = sorted((x * x + y * y, x, y) for x in range(-12, 13) for y in range(-12, 13))
    known = {}

    def look(x, y):
        """mean of each colour, and how much the pictures differ"""
        if (x, y) not in known:
            v = [c[y * w + x] for c in cells]
            mean = [sum(p[c] for p in v) / 41 for c in range(3)]
            known[x, y] = mean, math.sqrt(sum((p[c] - mean[c]) ** 2 for p in v for c in range(3)) / 123)
        return known[x, y]
    out = []
    for i in range(w * h):
        x, y = i % w, i // w
        if (x, y) in core:
            out.append((1.0, (0.0, 0.0, 0.0, 255.0)))
            continue
        near = []
        if alpha[i] > 128:
            for _, a, b in reach:
                if (x + a, y + b) in core:
                    near.append(look(x + a, y + b))
                    if len(near) == 6:
                        break
        mean, spread = look(x, y)
        share, rest = 0.0, mean
        if near:
            share = min(1.0, spread / max(1.0, sum(n[1] for n in near) / len(near)))
            share = 0.0 if share < 0.05 else share
            rest = [max(0.0, mean[c] - share * sum(n[0][c] for n in near) / len(near)) for c in range(3)]
        out.append((share, (*rest, alpha[i])))
    return out


def strip(portrait, sheet):
    """The narrow half face, in the frame of the stock strips."""
    w, h = 128, 368
    dark = Image(w, h, [(26.0, 28.0, 34.0, 255.0)] * (w * h))
    s = 1.17
    dark.paste(portrait.crop(318, 96, round(w / s), round(h / s)).resize(w, h), 0, 0)
    return Image(w, h, [tuple(min(rest[3], rest[c] + share * p[c]) for c in range(3)) + (rest[3],)
                        for (share, rest), p in zip(strip_frame(sheet), dark.px)])


def row_colours(im, pick):
    out, last = [], None
    for y in range(im.h):
        hits = [p for p in im.px[y * im.w:(y + 1) * im.w] if p[3] > 250 and pick(p)]
        if len(hits) >= 6:
            hits.sort(key=lambda p: -max(p[:3]))
            hits = hits[:max(3, len(hits) // 2)]
            last = tuple(sum(p[c] for p in hits) / len(hits) for c in range(3))
        out.append(last)
    first = next(v for v in out if v)
    return [v or first for v in out]


def gold(im, red_ref, gold_ref):
    """Wu's red lettering in the gold of the officers without a kingdom; the white rim stays."""
    out = []
    for i, (r, g, b, a) in enumerate(im.px):
        y = i // im.w
        rr, gr = red_ref[y], gold_ref[y]
        k = min(1.6, max(0.0, (r - g) / max(20, rr[0] - rr[1])))
        low = min(g, b)
        out.append(tuple(min(a, low + k * v) for v in gr) + (a,))
    return Image(im.w, im.h, out)


def word(parts, w, h, x):
    """parts: (image, first column, last column, step back before it)"""
    out = Image(w, h)
    for im, a, b, back in parts:
        x -= back
        out.paste(im.crop(a, 0, b - a, h), x, 0,
                  lambda i, j, n=b - a: min(1.0, (i + 1) / 3, (n - i) / 3))
        x += b - a
    return out


def plate(sheet):
    cell = {n: sheet.get(n % 4 * 512, n // 4 * 176, 512, 176) for n in (24, 25, 35)}
    red = row_colours(cell[24], lambda p: p[0] - p[1] > 60)
    amber = row_colours(cell[35], lambda p: p[0] - p[2] > 60 and p[1] > p[2])
    wu = [gold(cell[n], red, amber) for n in (24, 25)]
    return word([(wu[0], 176, 432, 0), (wu[1], 14, 130, -24), (cell[35], 378, 436, 10)], 512, 176, 10)


def cards(job):
    """The card area of one stock officer pack."""
    path, = job
    s = pc_sheet(g1t_dump.unwrap(open(path, 'rb').read()), 0)
    raw = g1t_dump.decode('dxt5', 304, 504, s.blocks(720, 0, 304, 504))
    return bytes(raw)


def officer_pack(disc, pc_dir, frame):
    """chara41.lzp: his pack in the PC layout. frame: the empty icon at 2x."""
    arc = empires.Archive(disc)
    ps3_pack, card = ps3_sheet(arc.load(PACK), 0), ps3_sheet(arc.load(CARD), 0)
    icon_image = icon(ps3_pack.get(0, 0, 712, 712), frame, 256)
    base = bytearray(g1t_dump.unwrap(open(f'{pc_dir}/ui/chara/chara17.lzp', 'rb').read()))
    big = Sheet('dxt5', 1024, 1024, bytes(1024 * 1024))
    big.put_blocks(0, 0, 712, 712, ps3_pack.blocks(0, 0, 712, 712))
    # Card backgrounds: the middle value over all officers, whose weapons differ.
    packs = [(f'{pc_dir}/ui/chara/chara{n:02}.lzp',) for n in range(41)]
    with ProcessPoolExecutor(min(6, JOBS)) as ex:
        areas = list(ex.map(cards, packs))
    mid = bytes(sorted(v)[20] for v in zip(*areas))
    area = Image.from_rgba(304, 504, mid)
    green, his = area.crop(0, 336, 256, 168), card.get(0, 0, 256, 168)
    alpha = []
    for p, q in zip(his.px, green.px):
        alpha.append(min(1.0, max(0.0, (max(abs(p[c] - q[c]) for c in range(3)) - 14) / 26)) if q[3] > 250 else 0.0)
    solid = Image(256, 168, [(255 * v,) * 4 for v in alpha])
    for n, y in enumerate((0, 168, 336)):
        area.paste(his, 0, y, lambda x, j: solid.px[j * 256 + x][3] / 255)
    big.put(720, 0, area)
    names = {n: pc_sheet(g1t_dump.unwrap(open(f'{pc_dir}/ui/chara/chara{n}.lzp', 'rb').read()), 0)
             .get(0, 728, 480, 112) for n in (24, 25, 35)}
    big.put(0, 728, word([(names[24], 156, 352, 0), (names[25], 6, 101, -18), (names[35], 338, 392, 9)], 480, 112, 40))
    small = Sheet('rgba8', 256, 256, bytes(256 * 256 * 4))
    canvas = Image(256, 256)
    canvas.paste(icon_image.resize(208, 208), 8, 0)
    small.put(0, 0, canvas)
    for i, s in enumerate((big, small)):
        o = bb.tex_offset(bytes(base), i)
        base[o:o + len(s.data)] = s.data
    return bytes(base), Image(1284, 1024, None).with_parts((big.get(0, 0, 1024, 1024), 0), (small.get(0, 0, 256, 256), 1028))


# --- main ---------------------------------------------------------------------------
def draw(job):
    """One sheet: returns (label, new data at 1x, new 2x file or None, preview cells); 'pack': his menu pack."""
    label, disc, pc_dir, bank, tex, textures = job
    arc = empires.Archive(disc)
    pack = arc.load(PACK)
    portrait = ps3_sheet(pack, 0).get(0, 0, 712, 712)
    g1t = g1t_dump.unwrap(open(bank, 'rb').read())
    one = pc_sheet(g1t, tex)
    path = os.path.join(textures, f'{one.crc()}_{one.fmt}_{one.w}x{one.h}.dds')
    head, two = dds_sheet(path, one) if os.path.exists(path) else (None, None)
    if two is None:
        print(f'{label}: no 2x version installed')

    def source(x, y, w, h):                       # a stock cell at 2x
        return two.get(2 * x, 2 * y, 2 * w, 2 * h) if two else one.get(x, y, w, h).resize(2 * w, 2 * h)

    class Doubled:
        def get(self, x, y, w, h):
            return source(x // 2, y // 2, w // 2, h // 2)

        def exact(self, x, y, w, h):
            return self.get(x, y, w, h) if two else one.get(x // 2, y // 2, w // 2, h // 2).doubled()
    if label == 'pack':
        return (label, *officer_pack(disc, pc_dir, source(60 % 8 * 128, 60 // 8 * 128, 128, 128)))
    if label == 'icon':
        at, im = (61 % 8 * 128, 61 // 8 * 128), icon(portrait, source(60 % 8 * 128, 60 // 8 * 128, 128, 128), 256)
    elif label == 'face':
        at, blocks = (61 % 4 * 256, 61 // 4 * 128), None
        sheet = ps3_sheet(arc.load(STATION), FACE_TEX)
        blocks = sheet.blocks(FACE_CELL % 4 * 256, FACE_CELL // 4 * 128, 256, 128)
        im = sheet.get(FACE_CELL % 4 * 256, FACE_CELL // 4 * 128, 256, 128).resize(512, 256)
    elif label == 'strip':
        at, im = (42 % 4 * 64, 42 // 4 * 184), strip(portrait, Doubled())
    elif label == 'plate':
        at, im = (41 % 4 * 256, 41 // 4 * 88), plate(Doubled())
    else:
        at, im = (1360, 512), Image(1360, 1024)
        im.paste(portrait.resize(round(712 * 1.54), round(712 * 1.54)), 118, 4)
    small = im.half()
    if any(p[3] > 8 for p in one.get(*at, small.w, small.h).px):
        raise SystemExit(f'{label}: the cell at {at} is not empty')
    near = one.get(max(0, at[0] - small.w), at[1], small.w, small.h)
    if label == 'face':
        one.put_blocks(*at, 256, 128, blocks)
    else:
        one.put(*at, small)
    if two:
        two.put(2 * at[0], 2 * at[1], im)
    name = f'{one.crc()}_{one.fmt}_{one.w}x{one.h}.dds'
    return label, tex, bytes(one.data), (name, head + bytes(two.data)) if two else None, (near, one.get(*at, small.w, small.h))


def save_preview(path, images):
    w, h = sum(i.w + 4 for i in images), max(i.h for i in images)
    sheet = Image(w, h, [(90.0, 90.0, 90.0, 255.0)] * (w * h))
    x = 0
    for i in images:
        sheet.paste(i, x, 0)
        x += i.w + 4
    pngio.write_png(path, w, h, b''.join(bytes(p) for p in sheet.tuples()))


def main():
    textures = None
    if sys.argv[1:2] == ['--textures']:
        textures = sys.argv[2]
        del sys.argv[1:3]
    if len(sys.argv) not in (5, 6):
        print(__doc__)
        return 2
    disc, pc_dir, mods, out = sys.argv[1:5]
    preview = sys.argv[5] if len(sys.argv) == 6 else None
    textures = textures or os.path.join(mods, 'textures')

    def bank(name):
        p = os.path.join(mods, 'ui', name)
        return p if os.path.exists(p) else os.path.join(pc_dir, 'ui', name)
    station, select = bank('station_e.lzp'), bank('charasel_e.lzp')
    jobs = [('pack', disc, pc_dir, station, 29, textures), ('icon', disc, pc_dir, station, 29, textures), ('face', disc, pc_dir, station, 30, textures),
            ('strip', disc, pc_dir, station, 33, textures), ('plate', disc, pc_dir, station, 35, textures),
            ('bust', disc, pc_dir, select, 8, textures)]
    files, cells = {}, {}
    with ProcessPoolExecutor(min(6, JOBS)) as ex:
        (_, g1t, look), *done = ex.map(draw, jobs)
    files['guests/menghuo/chara41.lzp'] = bb.lzp_wrap(g1t)
    for path, labels in ((station, ('icon', 'face', 'strip', 'plate')), (select, ('bust',))):
        g1t = bytearray(g1t_dump.unwrap(open(path, 'rb').read()))
        for label, tex, data, big, near in done:
            if label not in labels:
                continue
            o = bb.tex_offset(bytes(g1t), tex)
            g1t[o:o + len(data)] = data
            cells[label] = near
            if big:
                files['textures/' + big[0]] = big[1]
        files['ui/' + os.path.basename(path)] = bb.lzp_wrap(bytes(g1t))
    for rel, blob in files.items():
        p = os.path.join(out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(blob)
        print(f'{len(blob):>10,}  {rel}')
    if preview:
        os.makedirs(preview, exist_ok=True)
        for label, near in cells.items():
            save_preview(os.path.join(preview, label + '.png'), near)
        save_preview(os.path.join(preview, 'pack.png'), [look])
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
