"""Weapon cards drawn from the weapon models of a kit, for an officer who has a picture pack already.

Library of tools/newchars.  The cards of the stock officers differ in the weapon only, so the middle value of all of them
is the empty card.  The weapon lies across it as on those, with their light around it.
"""
import math
import os
import struct
from concurrent.futures import ProcessPoolExecutor

import battle_banners as bb
import g1t_dump
import menghuo_art as art
import orochi_art as base
import weapon
from menghuo_art import Image, pc_sheet

AT, CARD, WHOLE = (720, 0), (608, 336), (608, 1008)     # the cards in the large sheet; one card and all three at 2x
MIDDLE, LENGTH, TILT = (254, 161), 455, 33              # of the weapon at 2x: place, length of 146 units, degrees
ROOM = 424, 288                                         # and the most it may take
PLACES = 1, 2, 0                                        # the rank whose card is at the top, in the middle, at the bottom:
                                                        # sprites 0x713850 of the game
GOLD = 1.45, 1.12, 0.5                                  # ground of the fourth weapon
FINE = 3                                                # pixels drawn for one


def page(g1t):
    """-> (width, height, bytes R, G, B, A) of the first texture"""
    _, _, kind, w, h, data = next(iter(g1t_dump.textures(g1t)))
    return w, h, g1t_dump.decode(kind, w, h, data)


def drawn(model, g1t, tilt=TILT, side=None, size=1.0):
    """The weapon from above its flat side, as large as a card at 2x: Image.  side: the axis to look along instead; size: a short
    weapon larger than the others"""
    w, h, rgba = page(g1t)
    W, H = CARD[0] * FINE, CARD[1] * FINE
    depth, colour = [-1e9] * (W * H), [None] * (W * H)
    c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    pieces = weapon.stiff(model)
    points = [p for _, verts, _ in pieces for p, _, _, _ in verts]
    wide = [max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)]
    deep = side or (1 if wide[1] <= wide[2] else 2)     # along x; the thinner of the other two goes into the picture
    flat = lambda x, y, z: (x * c - (y + z) * s, x * s + (y + z) * c)  # noqa: E731
    places = [flat(*(0 if i == deep else v for i, v in enumerate(p))) for p in points]
    low, high = ([f(p[i] for p in places) for i in (0, 1)] for f in (min, max))
    k = FINE * min(size * LENGTH / 146, *(r / (b - a) for r, a, b in zip(ROOM, low, high)))
    near = [(a + b) / 2 for a, b in zip(low, high)]     # the middle of what is seen
    for _, verts, triangles in pieces:
        seen = []
        for p, n, _, uv in verts:
            x, y = flat(*(0 if i == deep else v for i, v in enumerate(p)))
            seen.append((MIDDLE[0] * FINE + (x - near[0]) * k, MIDDLE[1] * FINE + (y - near[1]) * k, p[deep],
                         0.62 + 0.5 * abs(n[deep]) * (0.8 + 0.2 * n[3 - deep]), uv))
        for t in triangles:
            a, b, d = (seen[i] for i in t)
            area = (b[0] - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (b[1] - a[1])
            if abs(area) < 1e-9:
                continue
            for y in range(max(0, math.floor(min(a[1], b[1], d[1]))), min(H, math.ceil(max(a[1], b[1], d[1])) + 1)):
                for x in range(max(0, math.floor(min(a[0], b[0], d[0]))), min(W, math.ceil(max(a[0], b[0], d[0])) + 1)):
                    v = ((x - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (y - a[1])) / area
                    u = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / area
                    q = 1 - u - v
                    if min(q, u, v) < -1e-6:
                        continue
                    z = q * a[2] + v * b[2] + u * d[2]
                    if z <= depth[y * W + x]:
                        continue
                    i, j = (int((q * a[4][m] + v * b[4][m] + u * d[4][m]) * n) % n for m, n in ((0, w), (1, h)))
                    texel = rgba[4 * (j * w + i):4 * (j * w + i) + 4]
                    if texel[3] < 100:
                        continue
                    light = q * a[3] + v * b[3] + u * d[3]
                    depth[y * W + x], colour[y * W + x] = z, tuple(min(255.0, e * light) for e in texel[:3])
    out = []
    for y in range(CARD[1]):
        for x in range(CARD[0]):
            here = [colour[(y * FINE + j) * W + x * FINE + i] for j in range(FINE) for i in range(FINE)]
            here = [p for p in here if p]
            out.append(tuple(sum(p[m] for p in here) / FINE ** 2 for m in range(3)) + (255 * len(here) / FINE ** 2,))
    return Image(*CARD, out)


def lit(im):
    """with the pale light that the stock weapons have around them"""
    rows = [[p[3] / 255 for p in im.px[y * im.w:(y + 1) * im.w]] for y in range(im.h)]
    soft, out = base.blur(base.grow(rows, 3), 3), []
    for i, p in enumerate(im.px):
        a = min(1.0, soft[i // im.w][i % im.w] * 0.85) * (255 - p[3])
        out.append(tuple(v + a * e / 255 for v, e in zip(p, (250, 246, 226))) + (p[3] + a,))
    return Image(im.w, im.h, out)


def one(job, view=()):
    """job: (.g1m, .g1t) of a weapon, and of the one in the other hand if that is another: the two then lie crosswise"""
    tilt, view = (*view, TILT)[2] if len(view) > 1 else TILT, view[:2]
    first = drawn(*job[:2], -tilt if job[2:] else tilt, *view)
    if job[2:]:
        first.paste(drawn(*job[2:], tilt, *view), 0, 0)
    return lit(first)


def drawings(models, view=()):
    """models: [job of one()] -> [Image]: each weapon with its light, without a ground.  view: side and size for drawn(),
    and a tilt of its own if the weapon has an upper side"""
    with ProcessPoolExecutor(max(1, min(2, int(os.environ.get('DW6_JOBS') or 2)))) as pool:
        return list(pool.map(one, models, [view] * len(models)))


def grounds(pc):
    """The three cards of a pack without a weapon, one below the other, at 2x"""
    packs = [art.cards((os.path.join(pc, 'ui/chara/chara%02d.lzp' % n),)) for n in range(41)]
    return Image.from_rgba(304, 504, bytes(sorted(v)[len(packs) // 2] for v in zip(*packs))).resize(*WHOLE)


def bare(pc):
    """The same for a weapon that leaves much of the card free: where most officers have their weapon, its shadow stays in the middle
    value.  Here a place counts only if enough of them show the same colour, and the others are filled from around them"""
    packs = [art.cards((os.path.join(pc, 'ui/chara/chara%02d.lzp' % n),)) for n in range(41)]
    w, h = WHOLE[0] // 2, WHOLE[1] // 2
    out, sure = [], []
    for i in range(w * h):
        here = [tuple(p[4 * i:4 * i + 4]) for p in packs]
        group = max(([b for b in here if sum(abs(x - y) for x, y in zip(a, b)) < 22] for a in here[::4]), key=len)
        out.append([sum(p[c] for p in group) / len(group) for c in range(4)])
        sure.append(1.0 if len(group) >= 15 else 0.0)
    each = h // 3                                       # no colour of one card on the next
    for top in range(3):
        at = range(top * each * w, (top + 1) * each * w)
        rows = lambda v: [[v[i] for i in at[y * w:(y + 1) * w]] for y in range(each)]  # noqa: E731
        away = [v > .02 for line in base.blur(base.grow(rows([1 - s for s in sure]), 1), 1) for v in line]
        todo = [k for k in range(w * each) if away[k] and 1 < k % w < w - 2 and 1 < k // w < each - 2 and out[at[k]][3] > 250]
        hole = set(todo)
        keep = [0.0 if k in hole else 1.0 for k in range(w * each)]
        grid = lambda v: [v[y * w:(y + 1) * w] for y in range(each)]  # noqa: E731
        for c in range(3):
            v = [out[i][c] for i in at]
            soft, near = [p for line in base.blur(grid(v), 2) for p in line], {}
            for r in (4, 9, 20, 40):
                weight, part = (base.blur(grid(x), r) for x in (keep, [a * b for a, b in zip(keep, v)]))
                near.update({k: part[k // w][k % w] / weight[k // w][k % w] for k in todo if k not in near and weight[k // w][k % w] > .15})
            grain = [a - b for a, b in zip(v, soft)]
            for k in todo:
                v[k] = near.get(k, v[k])
            for _ in range(150):                        # as even as the edges allow
                for k in todo:
                    v[k] = (v[k - 1] + v[k + 1] + v[k - w] + v[k + w]) / 4
            for k in todo:                              # and with the grain of the card from beside it
                far = next((k + d * w for d in (46, -46, 58, -58, 70, -70) if 16 < k // w + d < each - 18 and k + d * w not in hole), None)
                out[at[k]][c] = v[k] + (max(-14, min(14, grain[far])) if far is not None else 0)
    return Image.from_rgba(w, h, bytes(min(255, max(0, round(v))) for p in out for v in p)).resize(*WHOLE)


def pack(old, weapons, empty, textures):
    """old: chara<officer>.lzp; weapons: the drawings of ranks 0-2; empty: grounds()
    -> {'chara': pack, 'textures/...': its 2x version}"""
    cards = empty.crop(0, 0, *WHOLE)
    for y, rank in enumerate(PLACES):
        cards.paste(weapons[rank], 0, CARD[1] * y)
    g1t = bytearray(g1t_dump.unwrap(old))
    sheet = base.Twice(pc_sheet(bytes(g1t), 0), textures)
    sheet.put(2 * AT[0], 2 * AT[1], cards, free=False)
    at = bb.tex_offset(bytes(g1t), 0)
    g1t[at:at + len(sheet.one.data)] = sheet.one.data
    return {'chara': bb.lzp_wrap(bytes(g1t)), **sheet.files()}


def camp(officer, weapons, empty, pc):
    """The cards of a stock officer in the camp menu, a picture of the bank that all officers share, so it is replaced by its
    key: {'textures/...': file}"""
    with open(os.path.join(pc, 'ui/camp_e.lzp'), 'rb') as f:
        old = pc_sheet(g1t_dump.unwrap(f.read()), 3 + officer)
    if (old.fmt, old.w, old.h) != ('dxt5', 256, 512):
        raise ValueError('camp_e.lzp: picture %d holds no weapon cards' % (3 + officer))
    new = Image(512, 1024)
    for rank in range(3):                               # here they are in the order of the ranks
        card = empty.crop(0, CARD[1] * PLACES.index(rank), 512, CARD[1])
        card.paste(weapons[rank], 0, 0)
        new.paste(card, 0, CARD[1] * rank)
    return {'textures/%s_dxt5_256x512.dds' % old.crc(): dds(new)}


def mythic(weapon_drawn, empty):
    """card_d.dds: the card of the fourth weapon, 512 x 336, on gold"""
    card = empty.crop(0, 0, 512, CARD[1]).map(lambda r, g, b: tuple(k * art.grey(r, g, b) for k in GOLD))
    card.paste(weapon_drawn, 0, 0)
    return dds(card)


def dds(im):
    sheet = art.Sheet('dxt5', im.w, im.h, bytes(im.w * im.h))
    sheet.put(0, 0, im)
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0x81007, im.h, im.w, len(sheet.data), 0, 1)
    return head + struct.pack('<2I4s20x4I4x', 32, 4, b'DXT5', 0x1000, 0, 0, 0) + bytes(sheet.data)


def names(lines, numbers):
    found = [lines[n] for n in numbers]
    if any(not 0 < len(n.encode('ascii', 'replace')) < 32 or '?' in n for n in found):
        raise ValueError('these lines of Dynasty Warriors 8 are no weapon names: %s' % found)
    return found


