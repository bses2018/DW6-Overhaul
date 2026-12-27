"""The interface pictures of the added officers with sheets of their own, from the player's Warriors Orochi 3 and PC files.

Used by kit.py.  Warriors Orochi 3 Ultimate has a portrait of each officer, 512 x 512 with a soft edge, a loading page with the
face at about three times that size, and a picture of each weapon.  The stock sheets have few free cells, so these officers
get four sheets of their own at the end of the bank, each as large as the stock sheet it stands for; the cell is the same in
all four (0 Jiang Wei, 1 Da Qiao, 2 Orochi X; OwnCell in src/game/slot42_guests.h):

  ui/station_e.lzp   41 round-the-map icon    as 29, 8 x 8 cells
                     42 dialogue face         as 30, 4 x 16
                     43 select-screen strip   as 33, 4 x 11
                     44 name plate            as 35, 4 x 11; the word is set from the letters of stock plates
  ui/charasel_e.lzp  9  large portrait        680 x 512, 3 x 2 places; the first is Orochi's, then cell 0 and up
                     10 the same from officer 48 on, see place()
  ui/name_e.lzp      4  name in battle        texture cell 13 + cell (name number 333 + cell)
  guests/<name>/chara<officer>.lzp            portrait, three weapon cards, black name, icon

The banks are the installed ones, whatever they have already; a second run draws over its own cells.  Textures 39 and 40 of
station_e belong to the PS2 battles: without them two empty 4 x 4 textures keep the numbers right, and the bank has another
size than the one that src/game/ps2content.cpp accepts for those pictures.
"""
import math
import os
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'ps3', 'ui', 'g1t', 'linkdata')]
import battle_banners as bb  # noqa: E402
import card_walls  # noqa: E402
import g1t_dump  # noqa: E402
import menghuo_art as art  # noqa: E402
import orochi_art as base  # noqa: E402
import wo3u  # noqa: E402
from menghuo_art import Image, Sheet, dds_sheet, pc_sheet  # noqa: E402
from stsel_art import append_textures, tex_record  # noqa: E402

FIRST = 41                                     # station_e: number of the first own sheet
SHEETS = (('icon', 29, 256, 256), ('face', 30, 512, 256), ('strip', 33, 128, 368), ('plate', 35, 512, 176))   # cells at 2x
FRAME = 60                                     # the empty icon
BIG = base.BIG                                 # charasel_e: the texture with the large portraits
KINGDOMS = dict(wei=(0, 1, 2, 3, 4, 17, 18, 19, 20, 21, 22, 38), wu=(5, 6, 8, 9, 23, 24, 25, 26, 27, 28, 29, 39),
                shu=(10, 11, 12, 13, 14, 30, 31, 32, 33, 34, 40), other=(15, 16, 35, 36, 37))


class Pictures:
    """portrait, page: entries of LINKFILE_000 and of the language file; cards: the first of the weapon pictures.
    nose: the bridge of the nose in the portrait; grow: size against Orochi's portrait; strip: corner of the half face in the page.
    word: (officer whose stock name has the letters, first and last piece of ink from the left, space before them);
    OROCHI instead of an officer: the word that orochi_art.py sets from "Diao Chan". A fifth part is a letter of STROKES that is made
    from this one.  narrow: width of the letters, as the game itself does it with long names"""
    def __init__(self, officer, name, kingdom, portrait, page, cards, nose, grow, strip, word, narrow=1.0):
        self.officer, self.name, self.kingdom, self.portrait, self.page = officer, name, kingdom, portrait, page
        self.cards, self.nose, self.grow, self.strip, self.word = cards, nose, grow, strip, word
        self.cell, self.narrow = officer - 43, narrow


OROCHI = 'orochi'                             # O, r, o, c, h, i and its dot: pieces 0 to 6
WHO = {
    # "Jian" of Sun Jian, "g" of Zhang Liao, "Wei" of Wei Yan
    'jiangwei': Pictures(43, 'Jiang Wei', 'shu', 1350, 471, 3308, (132, 138), 1.0, (1420, 90),
                         ((9, 3, 7, 0), (3, 4, 4, 9), (32, 0, 3, 34))),
    # "D" and "a" of Dian Wei, "Qiao" of Xiao Qiao
    'daqiao': Pictures(44, 'Da Qiao', 'wu', 1344, 465, 3288, (158, 143), 0.95, (1270, 90),
                       ((1, 0, 0, 0), (1, 3, 3, 8), (39, 5, 9, 32))),
    # "X" of Xiahou Dun
    'orochix': Pictures(45, 'Orochi X', 'other', 1794, 915, 3604, (148, 140), 1.0, (1425, 100),
                        ((OROCHI, 0, 6, 0), (0, 0, 0, 30))),
    # "D" and "a" of Dian Wei, "Ji" of Zhen Ji
    'daji': Pictures(46, 'Da Ji', 'other', 1746, 867, 3572, (130, 138), 1.0, (1375, 90),
                     ((1, 0, 0, 0), (1, 3, 3, 8), (38, 4, 6, 30))),
    # "Sun" of Sun Jian, "W" of Wei Yan, "u", "h" for the k and "o" of Zhou Yu, "n" of Sun Jian, "g" of Ling Tong
    'wukong': Pictures(48, 'Sun Wukong', 'other', 1758, 879, 3580, (141, 138), 1.0, (1360, 80),
                       ((9, 0, 2, 0), (32, 0, 0, 34), (5, 3, 3, -12), (5, 1, 1, 5, 'k'), (5, 2, 2, 3), (9, 2, 2, 5), (27, 8, 8, 5)), .74),
    # the stem of the H of Xu Huang for the K, "i" and "m" of Sima Yi, a small Y of Zhou Yu, "o", "r" and "i" of Orochi
    'kiyomori': Pictures(47, 'Kiyomori', 'other', 1782, 903, 3596, (156, 122), 1.0, (1395, 90),
                         ((19, 2, 2, 0, 'K'), (2, 1, 2, 5), (5, 4, 4, 5, 'y'), (OROCHI, 2, 2, 5), (2, 3, 3, 8), (OROCHI, 2, 2, 5),
                          (OROCHI, 1, 1, 7), (OROCHI, 5, 6, 5))),
    # "T", "s" and the i for the t of Taishi Ci, "a" of Dian Wei, also for the d, "h" for the k and "u" of Zhou Yu
    'tadakatsu': Pictures(49, 'Tadakatsu', 'other', 1572, 693, 3456, (150, 140), 1.0, (1400, 90),
                          ((23, 0, 0, 0), (1, 3, 3, -16), (1, 3, 3, 5, 'd'), (1, 3, 3, 5), (5, 1, 1, 5, 'k'), (1, 3, 3, 3),
                           (23, 2, 2, 3, 't'), (23, 4, 4, -9), (5, 3, 3, 5)), .9),
    # the K as for Kiyomori, "e" of Wei Yan, "i" of Orochi with its dot, the same with a tail for the j
    'keiji': Pictures(50, 'Keiji', 'other', 1482, 603, 3396, (134, 135), 1.0, (1405, 110),
                      ((19, 2, 2, 0, 'K'), (32, 1, 1, 5), (OROCHI, 5, 6, 5), (OROCHI, 5, 6, 7, 'j'), (OROCHI, 5, 6, 5))),
}
# Zhang Liao's plate without the 2x version of the sheet: two more of the letters touch, and the "g" is not the fifth piece
PIECES = {3: 9}
# Letters that no stock name has: what stays of the stock letter (right border at the top and at the foot) and the strokes that
# are added, each (x, y, half its width) at both ends; in parts of the letter's box, widths in parts of its height.  Then, for a
# small letter from a large one: its size, and how far it goes down, in parts of the height
STROKES = {
    'K': ((.42, .30), (((.30, .58, .035), (.88, .12, .080)), ((.40, .50, .070), (.94, .92, .055)))),
    'y': ((9, 9), (), .82, .42),
    'd': ((9, 9), (((1.06, -.62, .090), (.87, .70, .085)),)),
    't': ((9, 9), (((1.05, -.42, .090), (.60, .60, .095)), ((-.6, .04, .065), (2.1, -.05, .055)))),
    'j': ((9, 9), (((.42, .86, .060), (.30, 1.12, .055)), ((.30, 1.12, .055), (-.35, 1.26, .035)))),
    'k': ((.62, .30), (((.30, .66, .045), (.90, .40, .085)), ((.42, .60, .075), (.90, .94, .065)))),
}


def place(cell):
    """(texture of charasel_e, x, y) of a large portrait"""
    n = cell + 1
    return BIG + n // 6, n % 3 * 680, n // 3 % 2 * 512


def orochi_word(chan, big):
    """"Orochi" in the style of "Diao Chan": of the plates, or the black one of the packs"""
    if big:
        return base.lettering(chan, base.BLACK, 960, 224, 60, (0, 10, 10, 10, 10, 12), 4, True)
    return base.lettering(chan, base.GOLD, 512, 176, 22, (0, 7, 7, 8, 7, 8), 4, False)


# --- names --------------------------------------------------------------------------
def pieces(im, least=.5):
    """the separate pieces of ink from left to right: {pixel: ink}; the dot of an i comes after its stem"""
    w, h = im.w, im.h
    level = [base.ink(im, i // w, i % w, w, h) for i in range(w * h)]
    owner, found = [-1] * (w * h), []
    for i in range(w * h):
        if level[i] <= least or owner[i] >= 0:
            continue
        todo, own = [i], [i]
        owner[i] = len(found)
        while todo:
            x, y = todo[-1] % w, todo.pop() // w
            for k in [b * w + a for b in range(max(0, y - 1), min(h, y + 2)) for a in range(max(0, x - 1), min(w, x + 2))]:
                if level[k] > least and owner[k] < 0:
                    owner[k] = len(found)
                    todo.append(k)
                    own.append(k)
        found.append(own)
    out = []
    for n, own in enumerate(found):
        if len(own) < 60:                      # a scratch
            continue
        own = {(i % w, i // w): level[i] for i in own}
        for x, y in list(own):                 # the soft edge around it
            for k in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if k not in own and 0 <= k[0] < w and 0 <= k[1] < h and owner[k[1] * w + k[0]] in (-1, n):
                    own[k] = level[k[1] * w + k[0]]
        out.append(own)
    return sorted(out, key=lambda p: min(x for x, _ in p))


def field(images):
    """colour of the ink at a place of the word, from all names of one kind: f(x, y)"""
    sx, sy, w, h = 32, 8, images[0].w, images[0].h
    nx, ny = -(-w // sx), -(-h // sy)
    total = [[0.0] * 4 for _ in range(nx * ny)]
    for im in images:
        for i, (r, g, b, a) in enumerate(im.px):
            if a > 250 and base.ink(im, i // w, i % w, w, h) > .95:
                t = total[i // w // sy * nx + i % w // sx]
                for c, v in enumerate((r, g, b, 1)):
                    t[c] += v
    for _ in range(3):                         # smooth, and into the empty places
        total = [[sum(total[k][c] * (4 if k == j * nx + i else 1) for k in
                      [b * nx + a for b in range(max(0, j - 1), min(ny, j + 2)) for a in range(max(0, i - 1), min(nx, i + 2))])
                  for c in range(4)] for j in range(ny) for i in range(nx)]
    flat = [sum(t[c] for t in total) / sum(t[3] for t in total) for c in range(3)]
    grid = [[t[c] / t[3] for c in range(3)] if t[3] else flat for t in total]

    def at(x, y):
        u, v = min(nx - 1, max(0, x / sx - .5)), min(ny - 1, max(0, y / sy - .5))
        i, j = min(nx - 2, int(u)), min(ny - 2, int(v))
        u, v = u - i, v - j
        q = grid[j * nx + i], grid[j * nx + i + 1], grid[(j + 1) * nx + i], grid[(j + 1) * nx + i + 1]
        return [(q[0][c] * (1 - u) + q[1][c] * u) * (1 - v) + (q[2][c] * (1 - u) + q[3][c] * u) * v for c in range(3)]
    return at


def reshaped(ink, letter):
    """a letter of STROKES from the ink of a stock one"""
    (top, foot), strokes, *small = STROKES[letter]
    x0, x1 = min(k[0] for k in ink), max(k[0] for k in ink)
    y0, y1 = min(k[1] for k in ink), max(k[1] for k in ink)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    out = {}
    # a stroke may begin or end outside of the letter's box
    ends = [(x0 + x * w, y0 + y * h, r * h + 1, not 0 <= x <= 1, not 0 <= y <= 1) for stroke in strokes for x, y, r in stroke]
    left, right = ([x + k * r for x, _, r, out_x, _ in ends if out_x] for k in (-1, 1))
    high, deep = ([y + k * r for _, y, r, _, out_y in ends if out_y] for k in (-1, 1))
    for y in range(math.floor(min([y0, *high])), math.ceil(max([y1, *deep])) + 1):
        edge = x0 + (top + (foot - top) * (y - y0) / h) * w
        for x in range(math.floor(min([x0, *left])), math.ceil(max([x1, *right])) + 1):
            v = ink.get((x, y), 0.0) * min(1.0, max(0.0, edge - x + .5))
            for (ax, ay, a), (bx, by, b) in strokes:
                ax, ay, bx, by = x0 + ax * w, y0 + ay * h, x0 + bx * w, y0 + by * h
                t = min(1.0, max(0.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
                far = math.hypot(x - ax - (bx - ax) * t, y - ay - (by - ay) * t)
                v = max(v, min(1.0, max(0.0, (a + (b - a) * t) * h - far + .5)))
            if v:
                out[x, y] = v
    if small:
        out = lowered(out, x0, y0, w, h, *small)
    return out


def lowered(ink, x0, y0, w, h, size, down):
    """the letter at `size`, its top `down` of its height lower: each new pixel is the mean of nine points"""
    at = [(k + .5) / 3 for k in range(3)]
    out = {}
    for y in range(math.ceil(h * size)):
        for x in range(math.ceil(w * size)):
            v = sum(ink.get((x0 + int((x + a) / size), y0 + int((y + b) / size)), 0.0) for a in at for b in at) / 9
            if v:
                out[x0 + x, y0 + round(h * down) + y] = v
    return out


def squeezed(row, w, k):
    """a row of the picture at k times its width: each new pixel is the mean of what it covers"""
    out = []
    for x in range(w):
        a, b = x / k, min((x + 1) / k, len(row))
        out.append(sum(row[i] * (min(b, i + 1) - max(a, i)) for i in range(int(a), min(len(row), math.ceil(b)))) * k)
    return out


def lettering(names, word, colour, left, scale, glow, narrow=1.0):
    """a word from the letters of stock names: {officer: picture of the name}; scale: of the spaces"""
    room, h = names[word[0][0]].w, names[word[0][0]].h
    w = math.ceil(room / narrow)
    canvas, x = [[0.0] * w for _ in range(h)], round(left / narrow)
    for officer, first, last, space, *letter in word:
        found = pieces(names[officer])
        if len(found) < PIECES.get(officer, 0):
            found = pieces(names[officer], .6)
        if len(found) <= last:
            raise ValueError('the letters of a stock name are not separate')
        ink = {k: v for p in found[first:last + 1] for k, v in p.items()}
        if letter:
            ink = reshaped(ink, *letter)
        x0, x1 = min(k[0] for k in ink), max(k[0] for k in ink)
        x += round(space * scale)
        if x + x1 - x0 >= w:
            raise ValueError('the name is too long for its place')
        for (i, j), v in ink.items():
            canvas[j][x + i - x0] = max(canvas[j][x + i - x0], v)
        x += x1 - x0 + 1
    if narrow < 1:
        canvas, w = [squeezed(row, room, narrow) for row in canvas], room
    rim = base.grow(canvas, 4)
    soft = base.blur(rim, 4 if glow else 1)
    out = Image(w, h)
    for y in range(h):
        for x in range(w):
            k, e = canvas[y][x], rim[y][x]
            if glow:
                a = max(e, min(1.0, soft[y][x] * 1.1))
            else:                              # soft shadow to the lower right
                s = soft[y - 4][x - 3] * .35 if y > 3 and x > 2 else 0.0
                a = e + s * (1 - e)
            if a <= 0:
                continue
            c, white = colour(x, y), 252 * max(0.0, a - k) if glow else 246 * max(0.0, e - k)
            out.px[y * w + x] = tuple(min(255 * a, v * k + white) for v in c) + (255 * a,)
    return out


# --- pictures -----------------------------------------------------------------------
def load(folder, who):
    portrait = base.picture(wo3u.read_entry(folder, '000', who.portrait)).crop(0, 0, 296, 384)
    page = base.picture(wo3u.read_entry(folder, base.page_language(folder), who.page), 1152)
    return portrait, page


def posed(portrait, who, scale, w, h, x, y):
    """the portrait in a picture of w x h with the bridge of the nose at x, y"""
    scale *= who.grow
    big = portrait.resize(round(portrait.w * scale), round(portrait.h * scale))
    out = Image(w, h)
    out.paste(big, round(x - who.nose[0] * scale), round(y - who.nose[1] * scale))
    return out


def crc_name(sheet):
    return '%s_%s_%dx%d.dds' % (sheet.crc(), sheet.fmt, sheet.w, sheet.h)


class Own(base.Twice):
    """An own sheet with its 2x version. A player with a 2x version of the stock sheet gets one of this sheet too, also when
    the installed one is lost: then the other cells in use are drawn larger."""
    def __init__(self, sheet, stock, textures, cells):
        self.one, self.head, self.two = sheet, stock.head, None
        path = os.path.join(textures, self.name())
        if os.path.exists(path):
            self.head, self.two = dds_sheet(path, sheet)
        elif stock.two:
            self.two = Sheet(sheet.fmt, 2 * sheet.w, 2 * sheet.h, bytes(4 * len(sheet.data)))
            for x, y, w, h in cells:
                im = sheet.get(x, y, w, h)
                if any(p[3] for p in im.px):
                    self.two.put(2 * x, 2 * y, im.resize(2 * w, 2 * h))


def draw_cell(job):
    """one own sheet of station_e -> (its number, data, 2x files)"""
    folder, key, bank, textures, n = job
    who = WHO[key]
    kind, stock_tex, w, h = SHEETS[n]
    g1t = g1t_dump.unwrap(open(bank, 'rb').read())
    s = base.Twice(pc_sheet(g1t, stock_tex), textures)
    if kind == 'plate':
        names = {i: s.get(i % 4 * w, i // 4 * h, w, h) for i in {*KINGDOMS[who.kingdom], *(p[0] for p in who.word)} - {OROCHI}}
        names[OROCHI] = orochi_word(s.get(15 % 4 * w, 15 // 4 * h, w, h), False)
        im = lettering(names, who.word, field([names[i] for i in KINGDOMS[who.kingdom]]), 20, 1, False, who.narrow)
    else:
        portrait, page = load(folder, who)
        if kind == 'icon':
            im = art.icon(posed(portrait, who, 1.75, 712, 712, 345, 250), s.get(FRAME % 8 * w, FRAME // 8 * h, w, h), w)
        elif kind == 'face':
            im = base.fade(posed(portrait, who, 1.92, w, h, 252, 92), 60, 60, 0, 0)
        else:
            im = art.strip(SimpleCrop(page, who.strip), s)
    sheet = pc_sheet(g1t, FIRST + n) if texture_count(g1t) > FIRST + n else Sheet(s.one.fmt, s.one.w, s.one.h, bytes(len(s.one.data)))
    if (sheet.fmt, sheet.w, sheet.h) != (s.one.fmt, s.one.w, s.one.h):
        raise ValueError('station_e: texture %d is not one of the added officers' % (FIRST + n))
    across = s.one.w * 2 // w
    others = [(c % across * w // 2, c // across * h // 2, w // 2, h // 2) for c in range(16) if c != who.cell]
    own = Own(sheet, s, textures, others)
    own.put(who.cell % across * w, who.cell // across * h, im, free=False)
    return FIRST + n, bytes(own.one.data), own.files()


class SimpleCrop:
    """what menghuo_art.strip asks for a crop: the half face of the loading page"""
    def __init__(self, page, at):
        self.page, self.at = page, at

    def crop(self, *_):
        return self.page.crop(*self.at, 256, 736)


def larger(sheet, textures):
    """(DDS header, the sheet 2 or 4 times as large): the installed version of it, 4x after tools/upscale/select_portraits.py"""
    path = os.path.join(textures, crc_name(sheet))
    if not os.path.exists(path):
        return None, None
    with open(path, 'rb') as f:
        d = f.read()
    h, w = struct.unpack_from('<2I', d, 12)
    if w not in (2 * sheet.w, 4 * sheet.w) or h * sheet.w != w * sheet.h or len(d) != 128 + w * h:
        raise ValueError('%s: not a larger version of this sheet' % path)
    return d[:128], Sheet(sheet.fmt, w, h, d[128:])


def put_larger(sheet, x, y, im, times, strip=128, edge=8):
    """im at `times` its size, in strips: a picture of 2720 x 2048 in one piece takes a gigabyte"""
    for top in range(0, im.h, strip):
        part = im.crop(0, top - edge, im.w, strip + 2 * edge)
        for row in range(edge):                # outside the picture: its first or last row, not nothing
            if top - edge + row < 0:
                part.px[row * im.w:(row + 1) * im.w] = im.px[:im.w]
            if top + strip + row >= im.h:
                part.px[(edge + strip + row) * im.w:(edge + strip + row + 1) * im.w] = im.px[-im.w:]
        part = part.resize(times * part.w, times * part.h)
        sheet.put(x, y + times * top, part.crop(0, times * edge, part.w, times * strip))


def draw_bust(job):
    """texture 9 or 10 of charasel_e with the large portrait -> (data, 2x files)"""
    folder, key, bank, textures = job
    who = WHO[key]
    g1t = g1t_dump.unwrap(open(bank, 'rb').read())
    head, stock = larger(pc_sheet(g1t, BIG - 1), textures)
    number, x, y = place(who.cell)
    sheet = pc_sheet(g1t, number) if texture_count(g1t) > number else Sheet('dxt5', 2048, 1024, bytes(2048 * 1024))
    if (sheet.fmt, sheet.w, sheet.h) != ('dxt5', 2048, 1024):
        raise ValueError('charasel_e: texture %d is not one of the added officers' % number)
    im = base.fade(posed(load(folder, who)[0], who, 3.0, 1360, 1024, 690, 392), 0, 0, 24, 150)
    own_head, own = larger(sheet, textures)
    if own:
        head = own_head
    elif stock:                                # a new sheet, or its larger version is lost: the other places drawn larger
        own, k = Sheet('dxt5', stock.w, stock.h, bytes(len(stock.data))), stock.w // sheet.w
        for a, b in ((a, b) for b in (0, 512) for a in (0, 680, 1360) if (a, b) != (x, y)):
            old = sheet.get(a, b, 680, 512)
            if any(p[3] for p in old.px):
                put_larger(own, k * a, k * b, old, k)
    sheet.put(x, y, im.half())
    if not own:
        return bytes(sheet.data), {}
    k = own.w // sheet.w
    if k == 2:
        own.put(2 * x, 2 * y, im)
    else:
        put_larger(own, k * x, k * y, im, 2)
    return bytes(sheet.data), {'textures/' + crc_name(sheet): head + bytes(own.data)}


def draw_pack(job):
    """chara<officer>.lzp in the layout of the stock packs, and its 2x versions"""
    folder, key, pc, bank, textures = job
    who = WHO[key]

    def pack(n):
        return g1t_dump.unwrap(open(os.path.join(pc, 'ui/chara/chara%02d.lzp' % n), 'rb').read())
    portrait, _ = load(folder, who)
    station = base.Twice(pc_sheet(g1t_dump.unwrap(open(bank, 'rb').read()), 29), textures)
    out = bytearray(pack(15))
    stock = [base.Twice(pc_sheet(bytes(out), i), textures) for i in (0, 1)]
    names = {n: base.Twice(pc_sheet(pack(n), 0), textures).get(0, 1456, 960, 224) for n in {p[0] for p in who.word} - {OROCHI}}
    if any(p[0] == OROCHI for p in who.word):
        names[OROCHI] = orochi_word(stock[0].get(0, 1456, 960, 224), True)
    name = lettering(names, who.word, field(list(names.values())), 60, 1.6, True, who.narrow)
    cards = card_walls.draw(folder, pc, who.cards, base.picture)
    big, small = Image(2048, 2048), Image(512, 512)
    big.paste(base.fade(posed(portrait, who, 4.0, 1424, 1424, 760, 540), 60, 60, 24, 220), 0, 0)
    big.paste(cards, 1440, 0)
    big.paste(name, 0, 1456)
    frame = station.get(FRAME % 8 * 256, FRAME // 8 * 256, 256, 256).resize(416, 416)
    small.paste(art.icon(posed(portrait, who, 1.75, 712, 712, 345, 250), frame, 416), 16, 0)
    files = {}
    for i, (im, s) in enumerate(zip((big, small), stock)):
        one = Sheet(s.one.fmt, s.one.w, s.one.h, bytes(len(s.one.data)))
        two = Sheet(s.one.fmt, 2 * one.w, 2 * one.h, bytes(4 * len(one.data))) if s.head else None
        for x, y, w, h in ((0, 0, 712, 712), (720, 0, 304, 504), (0, 728, 480, 112)) if i == 0 else ((0, 0, 256, 256),):
            part = im.crop(2 * x, 2 * y, 2 * w, 2 * h)
            one.put(x, y, part.half())
            if two:
                two.put(2 * x, 2 * y, part)
        if two:
            files['textures/' + crc_name(one)] = s.head + bytes(two.data)
        o = bb.tex_offset(bytes(out), i)
        out[o:o + len(one.data)] = one.data
    files['guests/%s/chara%d.lzp' % (key, who.officer)] = bb.lzp_wrap(bytes(out))
    return files


# --- banks --------------------------------------------------------------------------
def texture_count(g1t):
    return struct.unpack_from('<I', g1t, 16)[0]


def with_sheets(g1t, drawn):
    """station_e with the four own sheets: {number: data}"""
    count = texture_count(g1t)
    if count not in (39, 41) and count < FIRST + len(SHEETS):   # more: the horses of tools/ui/horse_cards.py
        raise ValueError('station_e has %d textures' % count)
    more = [tex_record(8, 4, 4, bytes(16))] * max(0, FIRST - count)
    if count <= FIRST:
        for n, (_, stock, _, _) in enumerate(SHEETS):
            o = bb.tex_offset(g1t, stock)
            more.append(g1t[o - 8:o] + drawn[FIRST + n])
        return append_textures(g1t, more)
    out = bytearray(g1t)
    for n, data in drawn.items():
        o = bb.tex_offset(g1t, n)
        out[o:o + len(data)] = data
    return bytes(out)


def with_bust(g1t, number, data):
    while texture_count(g1t) < number:
        g1t = base.add_texture(g1t, bytes(len(data)))
    if texture_count(g1t) == number:
        return base.add_texture(g1t, data)
    o = bb.tex_offset(g1t, number)
    return g1t[:o] + data + g1t[o + len(data):]


def draw_all(key, folder, pc, mods, textures, jobs=2):
    """{path in the mods folder: bytes}.  mods: the installed folder with the banks, or '' for the stock ones"""
    os.environ['DW6_JOBS'] = '1'               # for the helpers of menghuo_art inside our workers
    who = WHO[key]
    table = wo3u.index(folder, '000')
    if table[who.portrait][1] != 1048632 or any(table[who.cards + n][1] != 32824 for n in range(3)):
        raise ValueError('this version of Warriors Orochi 3 Ultimate has other entry numbers')

    def bank(name):
        path = os.path.join(mods, 'ui', name) if mods else ''
        return path if os.path.exists(path) else os.path.join(pc, 'ui', name)
    station, select = bank('station_e.lzp'), bank('charasel_e.lzp')
    files = {}
    with ProcessPoolExecutor(jobs) as pool:
        pack = pool.submit(draw_pack, (folder, key, pc, station, textures))
        bust = pool.submit(draw_bust, (folder, key, select, textures))
        cells = [pool.submit(draw_cell, (folder, key, station, textures, n)) for n in range(len(SHEETS))]
        name = pool.submit(base.draw_name, bank('name_e.lzp'), textures, base.NAME + 1 + who.cell, who.name, False)
        files.update(pack.result())
        data, more = bust.result()
        files.update(more)
        files['ui/charasel_e.lzp'] = bb.lzp_wrap(with_bust(g1t_dump.unwrap(open(select, 'rb').read()), place(who.cell)[0], data))
        drawn = {}
        for job in cells:
            n, drawn[n], more = job.result()
            files.update(more)
        files['ui/station_e.lzp'] = bb.lzp_wrap(with_sheets(g1t_dump.unwrap(open(station, 'rb').read()), drawn))
        files.update(name.result())
    return files
