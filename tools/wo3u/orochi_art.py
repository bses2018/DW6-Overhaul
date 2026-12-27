"""Orochi's interface pictures for officer slot 42, from the player's own Warriors Orochi 3 and PC files.

Used by orochi_kit.py.  WO3U has six portraits of him, 512 x 512 with a soft edge (LINKFILE_000 1740-1745), and a loading
page with his face at about three times that size (861 of every language file).  The weapon cards are WO3U's pictures of his
first three scythes (3568-3570).  Every shared sheet has a free cell, so no other picture changes:

  ui/station_e.lzp   29 round-the-map icon   cell 62   frame of the empty icon 60 + portrait
                     30 dialogue face        cell 62
                     33 select-screen strip  cell 43
                     35 name plate           cell 42   "Orochi", set from the letters of "Diao Chan"
  ui/charasel_e.lzp  9  large portrait       a new texture; the place 0, 0, 680 x 512 (others: tools/newchars/art.py)
  ui/name_e.lzp      4  name in battle       cell 12 (name number 332)
  guests/orochi/chara42.lzp                  portrait, three weapon cards, black name, icon

A changed sheet has a new CRC, so its 2x version is written again under the new name (texture_replace).
"""
import math
import os
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('ps3', 'ui', 'g1t', 'linkdata')]
import battle_banners as bb  # noqa: E402
import card_walls  # noqa: E402
import g1t_dump  # noqa: E402
import menghuo_art as art  # noqa: E402
import wo3u  # noqa: E402
from menghuo_art import Image, Sheet, dds_sheet, pc_sheet  # noqa: E402

PORTRAIT, CARDS = 1740, 3568                   # LINKFILE_000: 512 x 512; his four weapons, 240 x 155
PAGE = 861                                     # LINKFILE_ENG (the same number in every language)
SIZES = {('000', PORTRAIT): 1048632, ('000', CARDS): 32824, ('ENG', PAGE): 2097208}
LANGUAGES = ('ENG', 'JPN', 'CHS', 'CHT')
OFFICER = 42
ICON, FACE, STRIP, PLATE, NAME = 62, 62, 43, 42, 12
BIG = 9                                        # charasel_e: the new texture
KINDS = {0x01: ('rgba8', 4), 0x59: ('dxt1', 0.5), 0x5B: ('dxt5', 1)}


def picture(d, rows=None):
    """first texture of a GT1G 0600 (one level) as an Image; rows: only the first so many"""
    table = struct.unpack_from('<I', d, 12)[0]
    at = table + struct.unpack_from('<I', d, table)[0]
    if d[:8] != b'GT1G0600' or d[at + 1] not in KINDS:
        raise ValueError('not a picture of the known kind')
    fmt, size = KINDS[d[at + 1]]
    w, h = 1 << (d[at + 2] & 15), 1 << (d[at + 2] >> 4)
    h = min(h, rows or h)
    at += 8 + struct.unpack_from('<I', d, at + 8)[0]
    raw = d[at:at + int(w * h * size)]
    if fmt == 'rgba8':                         # B, G, R, A
        return Image.from_rgba(w, h, raw, bgra=True)
    return Image.from_rgba(w, h, g1t_dump.decode(fmt, w, h, raw))


def page_language(folder):
    for lang in LANGUAGES:
        if os.path.exists(os.path.join(folder, 'LINKIDX_%s.BIN' % lang)):
            if wo3u.index(folder, lang)[PAGE][1] in (SIZES['ENG', PAGE], SIZES['ENG', PAGE] // 2):
                return lang
    raise ValueError('no language file with his loading page')


# --- letters -----------------------------------------------------------------------
# Pieces of "Diao Chan" at 2x: (rows from, to, columns from, to at the upper row, from, to at the lower row)
GOLD = dict(o=((80, 142, 146, 197, 144, 197),), C=((36, 57, 214, 292, 214, 292), (57, 142, 214, 288, 214, 282)),
            h=((56, 142, 289, 331, 281, 323),), n=((80, 142, 376, 424, 373, 424),),
            i=((56, 86, 85, 109, 84, 106), (86, 142, 83, 101, 79, 95)))
BLACK = dict(o=((74, 164, 253, 350, 253, 350),), C=((34, 164, 386, 492, 386, 489),),
             h=((34, 164, 502, 576, 489, 572),), n=((74, 164, 674, 758, 672, 758),),
             i=((34, 76, 136, 172, 142, 168), (76, 164, 132, 164, 128, 150)))


def ink(im, y, x, w, h):
    """how much of a pixel is lettering and not its white rim, 0-1"""
    r, g, b, a = im.px[y * w + x] if 0 <= x < w and 0 <= y < h else (0, 0, 0, 0)
    if a < 170:                                                # its shadow is dark too, but see-through
        return 0.0
    return min(1.0, (a - 170) / 60) * min(1.0, max(0.0, (205 - (r * .3 + g * .3 + b * .4) * 255 / a) / 110))


def letter(im, parts):
    """(rows from, columns from, [rows of ink])"""
    y0, y1 = min(p[0] for p in parts), max(p[1] for p in parts)
    x0, x1 = min(min(p[2], p[4]) for p in parts), max(max(p[3], p[5]) for p in parts)
    out = [[0.0] * (x1 - x0) for _ in range(y1 - y0)]
    for a, b, l0, r0, l1, r1 in parts:
        for y in range(a, b):
            t = (y - a) / (b - a)
            for x in range(round(l0 + (l1 - l0) * t), round(r0 + (r1 - r0) * t)):
                out[y - y0][x - x0] = ink(im, y, x, im.w, im.h)
    out = [[min(1.0, max(0.0, (v - .3) / .6)) for v in row] for row in out]
    used = [x for x in range(x1 - x0) if any(row[x] > .3 for row in out)]
    return y0, [row[used[0]:used[-1] + 1] for row in out]


def to_image(rows):
    return Image(len(rows[0]), len(rows), [(255 * v,) * 4 for row in rows for v in row])


def grow(rows, r):
    """r > 0: wider by r pixels, r < 0: thinner"""
    if r < 0:
        return [[1 - v for v in row] for row in grow([[1 - v for v in row] for row in rows], -r)]
    n, h, w = math.ceil(r) + 1, len(rows), len(rows[0])
    disc = [(dx, dy, min(1.0, max(0.0, r + .5 - math.hypot(dx, dy)))) for dy in range(-n, n + 1) for dx in range(-n, n + 1)]
    disc = [d for d in disc if d[2] > 0]
    out = [[0.0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            v = rows[y][x]
            if v > .02:
                for dx, dy, k in disc:
                    if 0 <= x + dx < w and 0 <= y + dy < h and out[y + dy][x + dx] < v * k:
                        out[y + dy][x + dx] = v * k
    return out


def blur(rows, r):
    """three box passes in each direction"""
    def once(rows):
        out = []
        for row in rows:
            total, line = sum(row[:r]), []
            for x in range(len(row)):
                total += (row[x + r] if x + r < len(row) else 0) - (row[x - r - 1] if x > r else 0)
                line.append(total / (2 * r + 1))
            out.append(line)
        return [list(c) for c in zip(*out)]
    for _ in range(6):
        rows = once(rows)
    return rows


def lettering(im, parts, w, h, left, gap, rim, glow):
    """"Orochi" in the style of the picture `im`, whose word gives the shapes and the colour of every row"""
    got = {k: letter(im, v) for k, v in parts.items()}
    base = max(y + max(j for j, row in enumerate(rows) if max(row) > .5) for y, rows in got.values())

    def scaled(rows, k, thin):
        pic = to_image([[0.0] * (len(rows[0]) + 8)] * 4 + [[0.0] * 4 + r + [0.0] * 4 for r in rows] + [[0.0] * (len(rows[0]) + 8)] * 4)
        pic = pic.resize(round(pic.w * k), round(pic.h * k))
        rows = [[min(1.0, max(0.0, (p[3] / 255 - .15) / .7)) for p in pic.px[y * pic.w:(y + 1) * pic.w]] for y in range(pic.h)]
        rows = [[min(1.0, max(0.0, (v - .25) / .5)) for v in row] for row in blur(grow(rows, thin), 1)]
        cols = [x for x in range(pic.w) if any(r[x] > .3 for r in rows)]
        return [r[cols[0]:cols[-1] + 1] for r in rows]
    small, (n0, n) = got['o'][1], got['n']
    cut = round(len(n[0]) * .66)                               # an n without its right leg is an r
    r_rows = [[v if x < len(n[0]) * .42 or y < len(n) * .45 else 0.0 for x, v in enumerate(row[:cut])]
              for y, row in enumerate(n)]
    word = [(scaled(small, 1.8, -rim * .5), None), (r_rows, n0), (small, got['o'][0]), (scaled(got['C'][1], .57, rim * .3), None),
            (got['h'][1], got['h'][0]), (got['i'][1], got['i'][0])]
    canvas, x = [[0.0] * w for _ in range(h)], left
    for (rows, top), space in zip(word, gap):
        if top is None:                                        # a scaled letter stands on the line of the others
            top = base - max(j for j, row in enumerate(rows) if max(row) > .5)
        x += space
        for j, row in enumerate(rows):
            for i, v in enumerate(row):
                if v > canvas[top + j][x + i]:
                    canvas[top + j][x + i] = v
        x += len(rows[0])
    # colour of a row: middle value of the ink in the source; the ground of the word is nearly black
    colour, last = [], None
    for y in range(h):
        row = [im.px[y * im.w + x] for x in range(im.w)] if y < im.h else []
        hits = sorted((p for x, p in enumerate(row) if p[3] > 250 and ink(im, y, x, im.w, im.h) > .9), key=sum)
        if len(hits) >= 8:
            last = tuple(sum(p[c] for p in hits) / len(hits) for c in range(3))
        colour.append(last)
    first = next(c for c in colour if c)
    white = grow(canvas, rim)
    halo = blur(white, 4) if glow else blur(white, 1)
    out = Image(w, h)
    for y in range(h):
        c = colour[y] or first
        for x in range(w):
            k, e = canvas[y][x], white[y][x]
            if glow:
                a = max(e, min(1.0, halo[y][x] * 1.1))
                px = tuple(c[i] * k + 252 * (a - k) for i in range(3)) if a > k else tuple(c[i] * k for i in range(3))
            else:                                              # soft shadow to the lower right
                s = halo[y - 4][x - 3] * .35 if y > 3 and x > 2 else 0.0
                a = e + s * (1 - e)
                px = tuple(c[i] * k + 246 * max(0.0, e - k) for i in range(3))
            out.px[y * w + x] = tuple(min(255 * a, v) for v in px) + (255 * a,)
    return out


# --- his cells, all at 2x -----------------------------------------------------------------
def posed(portrait, scale, w, h, x, y):
    """the portrait in a picture of w x h; (x, y) is where the bridge of his nose goes (144, 140 in the portrait)"""
    big = portrait.crop(0, 0, 296, 384).resize(round(296 * scale), round(384 * scale))
    out = Image(w, h)
    out.paste(big, round(x - 144 * scale), round(y - 140 * scale))
    return out


def fade(im, left, right, top, bottom):
    def k(i, n, a, b):
        return min(1.0, (i + .5) / a if a else 1, (n - i - .5) / b if b else 1)
    soft = lambda t: t * t * (3 - 2 * t)  # noqa: E731
    across = [soft(k(x, im.w, left, right)) for x in range(im.w)]
    down = [soft(k(y, im.h, top, bottom)) for y in range(im.h)]
    return Image(im.w, im.h, [tuple(v * across[i % im.w] * down[i // im.w] for v in p) for i, p in enumerate(im.px)])


class Half:
    """what menghuo_art.strip asks for a crop: the face of the loading page, with his nose near the left edge"""
    def __init__(self, page):
        self.page = page

    def crop(self, *_):
        return self.page.crop(1402, 128, 256, 736)


def load(folder):
    portrait = picture(wo3u.read_entry(folder, '000', PORTRAIT)).crop(0, 0, 296, 384)
    page = picture(wo3u.read_entry(folder, page_language(folder), PAGE), 1152)
    return portrait, page


class Twice:
    """A sheet with its 2x version, if the player has one; without it the 2x pictures are only averaged down."""
    def __init__(self, sheet, textures):
        self.one = sheet
        path = os.path.join(textures, self.name())
        self.head, self.two = dds_sheet(path, sheet) if os.path.exists(path) else (None, None)

    def name(self):
        return '%s_%s_%dx%d.dds' % (self.one.crc(), self.one.fmt, self.one.w, self.one.h)

    def get(self, x, y, w, h):                                 # in pixels of the 2x version
        if self.two:
            return self.two.get(x, y, w, h)
        return self.one.get(x // 2, y // 2, w // 2, h // 2).resize(w, h)

    def exact(self, x, y, w, h):
        """the same, but without a 2x version the pixels of the stock sheet as they are"""
        return self.get(x, y, w, h) if self.two else self.one.get(x // 2, y // 2, w // 2, h // 2).doubled()

    def put(self, x, y, im, free=True):
        small = im.half()
        if free and any(p[3] > 8 for p in self.one.get(x // 2, y // 2, small.w, small.h).px):
            raise ValueError('the place %d, %d is not empty' % (x // 2, y // 2))
        self.one.put(x // 2, y // 2, small)
        if self.two:
            self.two.put(x, y, im)

    def files(self):
        return {'textures/' + self.name(): self.head + bytes(self.two.data)} if self.two else {}


def draw_station(job):
    folder, bank, textures, cell = job
    portrait, page = load(folder)
    g1t = g1t_dump.unwrap(open(bank, 'rb').read())
    tex = dict(icon=29, face=30, strip=33, plate=35)[cell]
    s = Twice(pc_sheet(g1t, tex), textures)
    if cell == 'icon':
        frame = s.get(60 % 8 * 256, 60 // 8 * 256, 256, 256)
        at, im = (ICON % 8 * 256, ICON // 8 * 256), art.icon(posed(portrait, 1.75, 712, 712, 345, 250), frame, 256)
    elif cell == 'face':
        im = fade(posed(portrait, 1.92, 512, 256, 252, 92), 60, 60, 0, 0)
        at = FACE % 4 * 512, FACE // 4 * 256
    elif cell == 'strip':
        at, im = (STRIP % 4 * 128, STRIP // 4 * 368), art.strip(Half(page), s)
    else:
        im = lettering(s.get(15 % 4 * 512, 15 // 4 * 176, 512, 176), GOLD, 512, 176, 22, (0, 7, 7, 8, 7, 8), 4, False)
        at = PLATE % 4 * 512, PLATE // 4 * 176
    s.put(*at, im)
    return tex, bytes(s.one.data), s.files()


def draw_bust(job):
    """texture 9 of charasel_e, 2048 x 1024: his place is the first; the bank may already have it with other officers"""
    folder, textures, bank = job
    g1t = g1t_dump.unwrap(open(bank, 'rb').read())
    head = Twice(pc_sheet(g1t, BIG - 1), textures).head
    portrait, _ = load(folder)
    im = fade(posed(portrait, 3.0, 1360, 1024, 690, 392), 0, 0, 24, 150)
    one, two = (Sheet('dxt5', 2048 * k, 1024 * k, bytes(2048 * 1024 * k * k)) for k in (1, 2))
    if struct.unpack_from('<I', g1t, 16)[0] > BIG:
        old = Twice(pc_sheet(g1t, BIG), textures)
        one = old.one
        if old.two:
            two = old.two
        elif head:
            for x, y in ((680, 0), (1360, 0), (0, 512), (680, 512), (1360, 512)):
                two.put(2 * x, 2 * y, old.get(2 * x, 2 * y, 1360, 1024))
    one.put(0, 0, im.half())
    files = {}
    if head:
        two.put(0, 0, im)
        files['textures/%s_dxt5_2048x1024.dds' % one.crc()] = head + bytes(two.data)
    return bytes(one.data), files


def draw_pack(job):
    """chara42.lzp in the layout of the stock packs, and its 2x versions"""
    folder, pc_dir, bank, textures = job
    portrait, _ = load(folder)
    station = Twice(pc_sheet(g1t_dump.unwrap(open(bank, 'rb').read()), 29), textures)
    base = bytearray(g1t_dump.unwrap(open(os.path.join(pc_dir, 'ui/chara/chara15.lzp'), 'rb').read()))
    stock = [Twice(pc_sheet(bytes(base), i), textures) for i in (0, 1)]
    head = [s.head for s in stock]
    name = lettering(stock[0].get(0, 1456, 960, 224), BLACK, 960, 224, 60, (0, 10, 10, 10, 10, 12), 4, True)
    cards = card_walls.draw(folder, pc_dir, CARDS, picture)
    out = {}
    big, small = Image(2048, 2048), Image(512, 512)
    big.paste(fade(posed(portrait, 4.0, 1424, 1424, 760, 540), 60, 60, 24, 220), 0, 0)
    big.paste(cards, 1440, 0)
    big.paste(name, 0, 1456)
    frame = station.get(60 % 8 * 256, 60 // 8 * 256, 256, 256).resize(416, 416)
    small.paste(art.icon(posed(portrait, 1.75, 712, 712, 345, 250), frame, 416), 16, 0)
    for i, (im, s) in enumerate(((big, stock[0].one), (small, stock[1].one))):
        one = Sheet(s.fmt, s.w, s.h, bytes(len(s.data)))
        areas = ((0, 0, 712, 712), (720, 0, 304, 504), (0, 728, 480, 112)) if i == 0 else ((0, 0, 256, 256),)
        for x, y, w, h in areas:
            one.put(x, y, im.crop(2 * x, 2 * y, 2 * w, 2 * h).half())
        if head[i]:
            two = Sheet(s.fmt, 2 * s.w, 2 * s.h, bytes(4 * len(s.data)))
            for x, y, w, h in areas:
                two.put(2 * x, 2 * y, im.crop(2 * x, 2 * y, 2 * w, 2 * h))
            out['textures/%s_%s_%dx%d.dds' % (one.crc(), one.fmt, one.w, one.h)] = head[i] + bytes(two.data)
        o = bb.tex_offset(bytes(base), i)
        base[o:o + len(one.data)] = one.data
    out['guests/orochi/chara%d.lzp' % OFFICER] = bb.lzp_wrap(bytes(base))
    return out


def add_texture(g1t, data):
    """one more 2048 x 1024 DXT5 texture at the end of a bank; its header is the one of the texture before"""
    _, table, count = struct.unpack_from('<3I', g1t, 8)
    offsets = struct.unpack_from('<%dI' % count, g1t, table)
    if table != 28 + 4 * count or offsets[0] != 4 * count or len(g1t) != struct.unpack_from('<I', g1t, 8)[0]:
        raise ValueError('charasel_e has an unexpected layout')
    last = table + offsets[-1]
    if len(g1t) - last - 8 != len(data) or g1t[last + 1:last + 3] != b'\x08\xab':
        raise ValueError('charasel_e: the last texture is not DXT5 2048 x 1024')
    body = g1t[table + 4 * count:] + g1t[last:last + 8] + data
    offsets = [o + 4 for o in offsets] + [len(g1t) - table + 4]
    out = g1t[:8] + struct.pack('<3I', 0, table + 4, count + 1) + g1t[20:table] + g1t[table - 4:table] \
        + struct.pack('<%dI' % (count + 1), *offsets) + body
    return out[:8] + struct.pack('<I', len(out)) + out[12:]


def draw_name(bank, textures, at=NAME, text='Orochi', free=True):
    """name_e.lzp with the name in a cell of texture 4, in the lettering of the names around it; free: it must be empty"""
    import officer_names as names
    g1t = bytearray(g1t_dump.unwrap(open(bank, 'rb').read()))
    s = Twice(pc_sheet(bytes(g1t), names.TEX), textures)
    for k, sheet in ((1, s.one), (2, s.two)):
        if sheet:
            x, y, w, h = names.cell(at, k)
            if free and any(p[3] for p in sheet.get(x, y, w, h).px):
                raise ValueError('name cell %d is not empty' % at)
            style, top, fit, _ = names.painter(sheet.data, sheet.w, k)
            sheet.put_blocks(x, y, w, h, bb.dxt5_region(w, h, names.paint(style, top, fit, text), w, h))
    o = bb.tex_offset(bytes(g1t), names.TEX)
    g1t[o:o + len(s.one.data)] = s.one.data
    return dict(s.files(), **{'ui/name_e.lzp': bb.lzp_wrap(bytes(g1t))})


def draw_all(folder, pc_dir, mods, textures, jobs=2):
    """{path in the mods folder: bytes}"""
    os.environ['DW6_JOBS'] = '1'                               # for the helpers of menghuo_art inside our workers
    for (arc, i), size in SIZES.items():
        if arc == '000' and wo3u.index(folder, arc)[i][1] != size:
            raise ValueError('this version of Warriors Orochi 3 Ultimate has other entry numbers')

    def bank(name):
        path = os.path.join(mods, 'ui', name) if mods else ''
        return path if os.path.exists(path) else os.path.join(pc_dir, 'ui', name)
    station, select = bank('station_e.lzp'), bank('charasel_e.lzp')
    g1t = g1t_dump.unwrap(open(select, 'rb').read())
    count = struct.unpack_from('<I', g1t, 16)[0]
    if count not in (BIG, BIG + 1):
        raise ValueError('charasel_e has not the expected nine textures')
    files = {}
    with ProcessPoolExecutor(jobs) as pool:
        pack = pool.submit(draw_pack, (folder, pc_dir, station, textures))
        bust = pool.submit(draw_bust, (folder, textures, select))
        cells = [pool.submit(draw_station, (folder, station, textures, c)) for c in ('icon', 'face', 'strip', 'plate')]
        name = pool.submit(draw_name, bank('name_e.lzp'), textures)
        files.update(pack.result())
        data, more = bust.result()
        files.update(more)
        o = bb.tex_offset(g1t, BIG) if count > BIG else 0
        files['ui/charasel_e.lzp'] = bb.lzp_wrap(g1t[:o] + data + g1t[o + len(data):] if o else add_texture(g1t, data))
        g1t = bytearray(g1t_dump.unwrap(open(station, 'rb').read()))
        for job in cells:
            tex, data, more = job.result()
            o = bb.tex_offset(bytes(g1t), tex)
            g1t[o:o + len(data)] = data
            files.update(more)
        files['ui/station_e.lzp'] = bb.lzp_wrap(bytes(g1t))
        files.update(name.result())
    return files
