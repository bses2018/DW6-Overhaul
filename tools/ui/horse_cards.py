"""The pictures of the True king horses, the Demonic Red Hare and Matsukaze for the horse card, from the player's own copy of the game.

  python -I tools/ui/horse_cards.py [--textures <folder>] [--preview <png>] <extracted/pc> <mods folder> <out mods folder>

The card shows each horse in front of the same teal wall (station_e texture 32, 5 x 3 cells).  This makes one more sheet with the
same horses in front of a golden, a red or a violet one: the wall is told from the horse by its colour, and what the artist painted on it (the
frame, the lines, the shadows and the soft edge of the horse) stays as light and dark in the new colour.

The sheet becomes texture 45 of ui/station_e.lzp, behind the pictures of the PS2 battles (39, 40) and of the added officers
(41-44); where those are missing, empty 4 x 4 textures keep the numbers right.  It is 2048 x 1024: the cards look the same with
or without the 2x textures, and with them (--textures, or <mods folder>/textures) the horses are as sharp as before.
src/game/king_horses.cpp points the card to it.  A second run replaces the sheet.

The last place of the sheet has the golden marker "Mythic" of the mythic weapons, which stands where the others have "Standard",
"Strength" or "Skill" (src/game/mythic_weapons.cpp).  Its letters are those of two labels of the game.

The Demonic Red Hare and Matsukaze have models of their own (tools/wo3u/demonic_horse.py, <mods folder>/horses/<name>).  They are
drawn from them, in the pose and light of the others.  Without it a card shows the Red Hare King in front of the red or violet wall.
"""
import math
import os
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('ps3', 'g1t', 'linkdata')]
import battle_banners as bb  # noqa: E402
import g1t_dump  # noqa: E402
import horse_portrait  # noqa: E402
import menghuo_art as art  # noqa: E402
from menghuo_art import Image, Sheet, dds_sheet, pc_sheet  # noqa: E402
from stsel_art import append_textures, tex_record  # noqa: E402

STOCK, OWN, LABELS = 32, 45, 26                # textures of station_e
W, H, ACROSS = 400, 336, 5                     # a cell at 2x
SIZE = (2048, 1024)
# number of the True horse (king_horses.h) -> cell of the stock sheet; its own cell is number - 1
HORSES = {1: 14, 2: 13, 3: 12, 4: 7, 5: 6, 6: 8, 7: 9, 8: 14, 9: 14}
# "Mythic", 128 x 64 (twice the size of the stock markers) in the last place.  Letters: label, from, to; the labels are on sheet 26.
MARKER, MARKER_AT = (128, 64), (4 * W, 2 * H)
SEAL, SIGHT = (0, 576), (384, 608)             # "Mystic Seal", "Arrow Sight"
MYTHIC = ((SEAL, 20, 54), (SEAL, 54, 76), (SEAL, 96, 115), (SIGHT, 198, 220), (SEAL, 115, 122), (SEAL, 122, 146))
EDGE, EDGE_CUT = (7, 6, 380, 314), 32          # the dark frame of a picture: left, top, right, bottom; how far its corners are cut
LINE, LINE_CUT = (19.5, 18.5, 368.5, 302), 28  # the thin line inside
# dark to light: the wall in its new colour
GOLD = ((0.00, (22, 12, 2)), (0.25, (104, 62, 8)), (0.50, (196, 134, 26)), (0.75, (246, 204, 86)), (1.00, (255, 246, 206)))
RED = ((0.00, (10, 0, 2)), (0.25, (66, 4, 8)), (0.50, (150, 14, 14)), (0.75, (226, 48, 26)), (1.00, (255, 170, 110)))
VIOLET = ((0.00, (8, 2, 18)), (0.25, (46, 16, 92)), (0.50, (102, 50, 176)), (0.75, (168, 116, 238)), (1.00, (236, 216, 255)))
# number: folder of his model, wall, the light around him.  Violet for Matsukaze: his saddle cloth and the sheen of his black coat
# have it, his silver mane stands out against it, and it is far from gold, red and the teal of the stock cards.
OWN_LOOK = {8: ('demonic', RED, (255, 120, 30)), 9: ('matsukaze', VIOLET, (196, 176, 255))}


def step(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def ramp(colours, v):
    v = min(1.0, max(0.0, v))
    for (a, p), (b, q) in zip(colours, colours[1:]):
        if v <= b:
            t = (v - a) / (b - a)
            return [x + (y - x) * t for x, y in zip(p, q)]
    return list(colours[-1][1])


def blur(v, w, h, r):
    """box blur, twice"""
    for _ in range(2):
        for w2, h2, across in ((w, h, True), (h, w, False)):
            out = [0.0] * (w * h)
            for j in range(h2):
                line = v[j * w:(j + 1) * w] if across else v[j::w]
                total, n = sum(line[:r]), len(line)
                for i in range(n):
                    total += (line[i + r] if i + r < n else 0) - (line[i - r - 1] if i > r else 0)
                    k = total / (min(n - 1, i + r) - max(0, i - r) + 1)
                    out[j * w + i if across else i * w + j] = k
            v = out
    return v


def wall(im):
    """how much of each pixel is wall, 0-1.  The wall has as much blue as green and clearly less red.  Around the horse the artist
    let it fade into a pale glow; that is still a little greener than red, and it touches the wall.  A grey coat is not green,
    and the green bridle has too little blue."""
    w, h, n = im.w, im.h, im.w * im.h
    sure, maybe = [False] * n, [0.0] * n
    for i, (r, g, b, a) in enumerate(im.px):
        if a < 9 or g < 24:
            continue
        green, blue = (g - r) / g, (b - r) / g
        x, y = i % w, i // w
        frame = y < .09 * h or x < .08 * w or x > .92 * w and y < .42 * h   # bluer than the wall; no horse gets there
        if b > (1.6 if frame else 1.09) * g:   # a blue strap
            continue
        sure[i] = green > (.08 if frame else .16) and blue > max(.13, .62 * green)
        if blue > -.09 and blue > .55 * green - .09:
            maybe[i] = step(.025, .075, green)
    # The wall comes in large pieces, also between the reins.
    seen = [False] * n
    for i in range(n):
        if not sure[i] or seen[i]:
            continue
        seen[i], piece = True, [i]
        for j in piece:
            for k in (j - 1, j + 1, j - w, j + w):
                if 0 <= k < n and sure[k] and not seen[k]:
                    seen[k] = True
                    piece.append(k)
        if len(piece) < 90:
            for j in piece:
                sure[j] = False
    # Outwards from the wall through what may be glow, a limited way.
    part, todo = [0.0] * n, [i for i in range(n) if sure[i]]
    for i in todo:
        part[i] = 1.0
    for _ in range(26):
        more = []
        for i in todo:
            for k in (i - 1, i + 1, i - w, i + w):
                if 0 <= k < n and not part[k] and maybe[k] > .15:
                    part[k] = maybe[k]
                    more.append(k)
        todo = more
    # Single pixels are noise of the compression, or reflections on the horse.
    near = blur(part, w, h, 3)
    part = [v * step(.10, .34, m) + step(.70, .92, m) * (1 - v) for v, m in zip(part, near)]
    return [.6 * v + .4 * m for v, m in zip(part, blur(part, w, h, 1))]


def repaint(im, colours, part=None):
    """the picture with its wall in the new colours, lit from behind the horse"""
    w, h, part = im.w, im.h, part or wall(im)
    grey = [art.grey(*p[:3]) / max(p[3], 1.0) for p in im.px]
    cx, cy, out = .47 * w, .52 * h, []
    for i, (r, g, b, a) in enumerate(im.px):
        m = part[i]
        if m <= 0:
            out.append((r, g, b, a))
            continue
        x, y = i % w - cx, i // w - cy
        angle, far = math.atan2(y, x), math.hypot(x, y * 1.15) / (.62 * w)
        rays = .5 + .5 * math.sin(angle * 18 + .7 * math.sin(angle * 5))
        rays = .55 * rays * rays + .45 * (.5 + .5 * math.sin(angle * 31 + 1.3))
        light = (1.10 - .62 * step(.15, 1.05, far)) * (.80 + .34 * rays * step(.05, .45, far))
        c = ramp(colours, (grey[i] / .46) ** .85 * .62 * light)
        out.append(tuple(p * (1 - m) + v * m * a / 255 for p, v in zip((r, g, b), c)) + (a,))
    return Image(w, h, out)


def octagon(x, y, box, cut):
    """how far a point is inside a rectangle with cut corners; negative: outside"""
    left, top, right, bottom = box
    dx, dy = min(x - left, right - x), min(y - top, bottom - y)
    return min(dx, dy, (dx + dy - cut) * .7071)


def model_picture(im, colours, folder, glow):
    """The wall without the horse on it, and in front of it the horse of `folder`."""
    w, h, part = im.w, im.h, wall(im)
    sure = [v > .985 for v in blur(part, w, h, 11)]                 # well away from the horse and the pale glow around it
    line = [octagon(i % w + .5, i // w + .5, LINE, LINE_CUT) for i in range(w * h)]
    clip = [step(-1.0, .6, octagon(i % w + .5, i // w + .5, EDGE, EDGE_CUT)) for i in range(w * h)]
    px, rows = list(im.px), []
    for y in range(h):                              # the wall has lines across: a row is as light behind the horse as next to it
        known = [px[y * w + x] for x in range(w) if sure[y * w + x] and line[y * w + x] > 3]
        rows.append(tuple(sum(p[k] for p in known) / len(known) for k in range(3)) if len(known) > 12 else None)
    some = [y for y in range(h) if rows[y]]
    rows = [rows[min(some, key=lambda k: abs(k - y))] for y in range(h)]
    calm = [tuple(sum(p[k] for p in near) / len(near) for k in range(3)) for near in (rows[max(0, y - 40):y + 41] for y in range(h))]
    fine = [tuple(sum(p[k] for p in near) / len(near) for k in range(3)) for near in (rows[max(0, y - 5):y + 6] for y in range(h))]
    for y in range(h):                              # the lines of the row, without the steps where the next to it changes
        last = tuple(c + max(-12.0, min(12.0, r - f)) for c, r, f in zip(calm[y], rows[y], fine[y]))
        for x in range(w):
            i = y * w + x
            k = clip[i] * (1 if line[i] > 3 else 1 - part[i])       # outside the line the stock wall stays where there is one
            if k > 0:
                px[i] = tuple(p * (1 - k) + v * k for p, v in zip(px[i], last)) + (max(px[i][3], 255 * k),)
    plain = Image(w, h, px)
    behind = repaint(plain, colours, [max(a, b) for a, b in zip(part, clip)])
    front = horse_portrait.draw(*(open(os.path.join(folder, n), 'rb').read() for n in ('body.g1m', 'texture.g1t')), w, h)
    shape = [p[3] / 255 for p in front]
    near, wide, out = blur(shape, w, h, 3), blur(shape, w, h, 14), []
    for i, (r, g, b, a) in enumerate(behind.px):
        k = clip[i]
        dark = 1 - .45 * near[i] * k                # a soft dark edge, and his light around it
        c = [v * dark + f * .30 * wide[i] * (1 - near[i]) * k for v, f in zip((r, g, b), glow)]
        m = shape[i] * k
        c = [v * (1 - m) + f * m for v, f in zip(c, front[i])]
        m = .72 * max(0.0, 1 - abs(line[i]) / 1.25)
        out.append(tuple(min(255.0, v * (1 - m) + f * m) for v, f in zip(c, (226, 200, 150))) + (a,))
    return Image(w, h, out)


def twice(g1t, number, textures):
    """a function that gives a part of a texture at 2x: from the 2x textures, or enlarged"""
    one = pc_sheet(g1t, number)
    big = os.path.join(textures, '%s_%s_%dx%d.dds' % (one.crc(), one.fmt, one.w, one.h)) if textures else ''
    if big and os.path.exists(big):
        return dds_sheet(big, one)[1].get
    return lambda x, y, w, h: one.get(x // 2, y // 2, w // 2, h // 2).resize(w, h)


def marker(get):
    """the golden plate with "Mythic" on it"""
    (w, h), ink, at = MARKER, [], 0.0
    word = [0.0] * (w * h)                                         # the labels are as high as the marker
    labels = {o: [step(150, 60, art.grey(*p[:3]) * 255 / max(p[3], 1)) if p[3] > 99 else 0 for p in get(o[0] * 2, o[1] * 2, 256, 64).px]
              for o in (SEAL, SIGHT)}
    for label, a, b in MYTHIC:
        ink += [[labels[label][y * 256 + x] if 14 < y < 56 else 0 for y in range(64)] for x in range(a, b)]
    while not any(ink[0]):
        ink.pop(0)
    while not any(ink[-1]):
        ink.pop()
    room, left = 98, 12
    for x in range(room):                                          # narrower, as "Standard" is
        a, b = x * len(ink) / room, (x + 1) * len(ink) / room
        part = [(max(0, min(b, k + 1) - max(a, k)), ink[k]) for k in range(int(a), min(len(ink), int(b) + 1))]
        for y in range(h):
            word[y * w + left + x] = sum(m * c[y] for m, c in part) / (b - a)
    glow, px = blur(word, w, h, 3), []
    inside = lambda x, y: min(x - 2, 118 - x, y - 3, 58 - y, (x - 2 + y - 3 - 13) * .7071, (118 - x + 58 - y - 13) * .7071)
    for i in range(w * h):
        x, y = i % w + .5, i // w + .5
        d = inside(x, y)
        c = ramp(GOLD, .93 - .36 * (y - 3) / 55)
        lit = step(3.2, 1.2, d) * (1 if (x - 2) / 116 + (y - 3) / 55 < 1 else -1)           # light above and left, dark below and right
        c = [v + (255 - v) * .75 * lit if lit > 0 else v * (1 + .72 * lit) for v in c]
        line = .55 * max(0.0, 1 - abs(d - 6) / 1.3)
        c = [v * (1 - line) + f * line for v, f in zip(c, (150, 92, 14))]
        k = min(1.0, 1.5 * glow[i])
        c = [v * (1 - k) + f * k for v, f in zip(c, (255, 246, 200))]
        c = [v * (1 - word[i]) + f * word[i] for v, f in zip(c, (72, 30, 0))]
        m, dark = step(-.5, .5, d), .55 * step(-4.5, 0, inside(x - 2, y - 2))              # its shadow
        a = m + (1 - m) * dark
        px.append(tuple(min(255.0, max(0.0, v * m)) for v in c) + (255 * a,))              # colours times alpha, as in Image
    return Image(w, h, px)


def draw(job):
    path, textures, cell, colours, folder, glow = job
    g1t = g1t_dump.unwrap(open(path, 'rb').read())
    if cell is None:
        im = marker(twice(g1t, LABELS, textures))
        return im, art.encode((im.w, im.h, im.tuples()))
    im = twice(g1t, STOCK, textures)(cell % ACROSS * W, cell // ACROSS * H, W, H)
    im = model_picture(im, colours, folder, glow) if folder else repaint(im, colours)
    return im, art.encode((im.w, im.h, im.tuples()))


def with_sheet(g1t, data):
    """station_e with the sheet as texture 45"""
    record, count = tex_record(8, *SIZE, data), struct.unpack_from('<I', g1t, 16)[0]
    if count > OWN:
        o = bb.tex_offset(g1t, OWN)
        if g1t[o - 8:o] != record[:8]:
            raise ValueError('station_e: texture %d is not the one of the horses' % OWN)
        return g1t[:o] + data + g1t[o + len(data):]
    return append_textures(g1t, [tex_record(8, 4, 4, bytes(16))] * (OWN - count) + [record])


def main():
    args, opts = sys.argv[1:], {}
    while args and args[0].startswith('--'):
        opts[args[0][2:]] = args[1]
        args = args[2:]
    if len(args) != 3 or set(opts) - {'textures', 'preview'}:
        raise SystemExit(__doc__)
    pc, mods, out = args
    bank = os.path.join(mods, 'ui', 'station_e.lzp')
    if not os.path.exists(bank):
        bank = os.path.join(pc, 'ui', 'station_e.lzp')
    textures = opts.get('textures') or os.path.join(mods, 'textures')
    jobs = []
    for n, cell in HORSES.items():
        name, colours, glow = OWN_LOOK.get(n, (None, GOLD, None))
        own = name and os.path.join(mods, 'horses', name)
        if own and not all(os.path.exists(os.path.join(own, x)) for x in ('body.g1m', 'texture.g1t')):
            own = None
            print('horse cards: no model in horses/%s, his card shows the Red Hare King' % name)
        jobs.append((bank, textures, cell, colours, own, glow))
    sheet = Sheet('dxt5', *SIZE, bytes(SIZE[0] * SIZE[1]))
    with ProcessPoolExecutor(min(2, art.JOBS)) as pool:
        drawn = list(pool.map(draw, jobs + [(bank, textures, None, None, None, None)]))
    for number, (_, blocks) in zip(HORSES, drawn):
        sheet.put_blocks((number - 1) % ACROSS * W, (number - 1) // ACROSS * H, W, H, blocks)
    sheet.put_blocks(*MARKER_AT, *MARKER, drawn[-1][1])
    path = os.path.join(out, 'ui', 'station_e.lzp')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = bb.lzp_wrap(with_sheet(g1t_dump.unwrap(open(bank, 'rb').read()), bytes(sheet.data)))
    with open(path, 'wb') as f:
        f.write(new)
    if 'preview' in opts:
        art.save_preview(opts['preview'], [im for im, _ in drawn[:-1]])
    print('horse cards: %d pictures and the marker of the mythic weapons, %s' % (len(HORSES), path))


if __name__ == '__main__':
    main()
