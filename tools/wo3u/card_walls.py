"""The weapon cards of an added officer: Warriors Orochi 3's pictures of the weapons in front of the walls of Dynasty Warriors 6.

Library of tools/wo3u/orochi_art.py and tools/newchars/art.py.  Both games paint a weapon in front of a wall whose colour tells the
kind.  Here: green for Standard, brown red for Strength, blue for Skill; there: green, gold, purple for the first three weapons.
The same wall is behind every weapon of a kind, so the middle value of many pictures is the wall without a weapon.

The light around a weapon there is the wall made brighter, up to twice, and its shadow the wall made darker.  So a pixel that is a
multiple of the wall is wall, and how large the multiple is gives the light and the shadow for the new one.  What cannot be reached
from the open wall is the weapon and is taken as it is.

The walls are the same for every officer.  With DW6_WALLS=<file> they are kept there for the next one.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('ps3', 'g1t', 'ui')]
import g1t_dump  # noqa: E402
import menghuo_art as art  # noqa: E402
import horse_cards  # noqa: E402
import wo3u  # noqa: E402
from horse_cards import blur  # noqa: E402
from keep import kept  # noqa: E402
from menghuo_art import Image  # noqa: E402

FIRST, LAST, SIZE = 3132, 3845, 32824           # LINKFILE_000: four weapons for each officer
SAMPLES, ALIKE = 90, 24                         # pictures for a wall; how far their colours may be apart, r + g + b
AREA = 4, 4, 232, 147                           # of a picture, without its own rim
CARD, INSIDE = (608, 336), (502, 318)           # at 2x, in the frame of the stock card
LIGHT, GLOW = (250, 248, 238), 1.0              # around a weapon, as in the stock cards; how much brighter the old wall is where it is full
EDGE = 22                                       # how far a colour may be from that of the light
OPEN, SPECK = 40, 100                           # pixels: a piece of wall between parts of a weapon; what is too small for a weapon
STOCK = 41
CLOSED = {3288, 3290}                           # Da Qiao's fans: steel, and purple in front of the purple wall


def behind(pictures, w):
    """the wall from many pictures of the same size with different weapons: [(r, g, b)]"""
    n = len(pictures[0])
    done, sure = [], []
    for px in zip(*pictures):
        # Most officers have a weapon or its light across the middle, so not the middle value: the one that most agree on
        v = sorted((p[0] + p[1] + p[2], p) for p in px if min(p[:3]) < 225) or [(765, px[0])]      # white: the light
        first = last = best = 0
        for i in range(len(v)):
            while last < len(v) and v[last][0] - v[i][0] <= ALIKE:
                last += 1
            if last - i > best:
                first, best = i, last - i
        done.append(tuple(sum(p[c] for _, p in v[first:first + best]) / best for c in range(3)))
        sure.append(best >= .3 * len(px))
    # Where they do not agree it is a weapon that many have, or its light: from the certain places around
    soft = [float(v) for v in sure]
    parts = [[p[c] if v else 0.0 for p, v in zip(done, sure)] for c in range(3)]
    for r in (3, 8, 20, 40):
        weight, colour = blur(soft, w, n // w, r), [blur(c, w, n // w, r) for c in parts]
        for i in range(n):
            if not sure[i] and weight[i] > .15:
                done[i], sure[i] = tuple(c[i] / weight[i] for c in colour), True
    return done


def wall(folder, kind, picture):
    """the wall of Warriors Orochi 3 behind the weapons of one kind (0-2)"""
    table = wo3u.index(folder, '000')
    every = [i for i in range(FIRST + kind, LAST + 1, 4) if table[i][1] == SIZE]
    if len(every) < SAMPLES:
        raise ValueError('this version of Warriors Orochi 3 Ultimate has other entry numbers')
    every = [every[k * len(every) // SAMPLES] for k in range(SAMPLES)]
    return behind([picture(wo3u.read_entry(folder, '000', i), 156).crop(*AREA).px for i in every], AREA[2])


def multiple(p, w):
    """p = f * wall, as far as a colour can be bright: (f, how far it is from that)"""
    dark = [(a, b) for a, b in zip(p, w) if a < 250] or list(zip(p, w))
    f = sum(a * b for a, b in dark) / max(1, sum(b * b for _, b in dark))
    return f, sum((a - min(255, f * b)) ** 2 for a, b in zip(p, w)) ** .5


def tinted(p, w):
    """has the tint of the wall: where a weapon is before it in most pictures, the wall is only roughly known.  Steel has none"""
    a, b = [v - sum(p[:3]) / 3 for v in p[:3]], [v - sum(w) / 3 for v in w]
    aa, bb, ab = (sum(x * y for x, y in zip(u, v)) for u, v in ((a, a), (b, b), (a, b)))
    return ab > .75 * (aa * bb) ** .5 and aa > .09 * bb


def cut(im, ground, closed=False):
    """The weapon with its light and shadow, without the wall.  closed: it has the colour of the wall and no holes"""
    w, n = im.w, im.w * im.h
    parts = [multiple(p[:3], g) for p, g in zip(im.px, ground)]

    def around(i):
        x = i % w
        return [k for k in (i - w, i + w, i - 1 if x else -1, i + 1 if x < w - 1 else -1) if 0 <= k < n]
    # open: large quiet pieces of the wall, and from there on through light and shadow up to the dark edge of the weapon
    quiet = [rest < 16 and .86 < f < 1.16 for f, rest in parts]
    free, todo, seen = [False] * n, [], [False] * n
    for i in range(n):
        if seen[i] or not quiet[i]:
            continue
        seen[i], piece = True, [i]
        for j in piece:
            for k in around(j):
                if quiet[k] and not seen[k]:
                    seen[k] = True
                    piece.append(k)
        if len(piece) >= OPEN and (not closed or any(not 0 < k % w < w - 1 or not w <= k < n - w for k in piece)):
            todo += piece
    for i in todo:
        free[i] = True
    for i in todo:
        for k in around(i):
            f, rest = parts[k]
            if not free[k] and (rest < EDGE and f > .7 or rest < 3 * EDGE and f > .9 and not closed and tinted(im.px[k], ground[k])):
                free[k] = True
                todo.append(k)
    seen = list(free)
    for i in range(n):                          # specks
        if not seen[i]:
            seen[i], piece = True, [i]
            for j in piece:
                for k in around(j):
                    if not seen[k]:
                        seen[k] = True
                        piece.append(k)
            if len(piece) < SPECK:
                for j in piece:
                    free[j] = True
    out = []
    for i, p in enumerate(im.px):
        f, rest = parts[i]
        if not free[i]:
            # the shadow under the edge of the weapon
            a = 255 * (1 - f) if rest < 24 and f < .7 and any(free[k] for k in around(i)) else 255.0
            out.append(tuple(min(a, v) for v in p[:3]) + (a,) if a == 255 else (0.0, 0.0, 0.0, a))
        elif f < 1:
            out.append((0.0, 0.0, 0.0, 255 * max(0.0, .95 - f)))
        else:
            t = min(1.0, max(0.0, f - 1.06) / GLOW)
            out.append(tuple(t * v for v in LIGHT) + (255 * t,))
    return Image(im.w, im.h, out)


def empty(pc):
    """The three stock cards without a weapon, at 2x: Strength, Skill, Standard, as in the packs (0x713850)"""
    packs = [art.pc_sheet(g1t_dump.unwrap(open(os.path.join(pc, 'ui/chara/chara%02d.lzp' % n), 'rb').read()), 0) for n in range(STOCK)]
    areas = [p.get(720, 0, 304, 504) for p in packs]
    middle = [tuple(sorted(v)[STOCK // 2] for v in zip(*p)) for p in zip(*(a.px for a in areas))]    # frame and corners
    clean = behind([a.px for a in areas], 304)
    return Image(304, 504, [m if m[3] < 250 else tuple(c) + (m[3],) for m, c in zip(middle, clean)]).resize(608, 1008)


def mask(x, y):
    """inside the bright rim; the card has cut corners"""
    x, y = 251 - abs(x - 251), 159 - abs(y - 159)
    return min(1.0, max(0.0, min(x - 13, y - 11, (57 * x + 63 * y) / 85 - 56) / 4))


def draw(folder, pc, first, picture):
    """The three cards, 608 x 1008, of the officer whose weapon pictures begin at entry `first`"""
    def make():
        return empty(pc).px, [wall(folder, kind, picture) for kind in range(3)]
    card, walls = kept(os.environ.get('DW6_WALLS'), (__file__, art.__file__, wo3u.__file__, horse_cards.__file__, g1t_dump.__file__), make)
    out = Image(608, 1008, [tuple(p) for p in card])
    for kind in range(3):
        im = picture(wo3u.read_entry(folder, '000', first + kind), 156).crop(*AREA)
        out.paste(cut(im, walls[kind], first + kind in CLOSED).resize(*INSIDE), 0, CARD[1] * ((kind + 2) % 3), mask)
    return out
