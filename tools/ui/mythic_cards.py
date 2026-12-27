"""The pictures of the mythic weapons for the weapon card: a golden wall behind the weapon, from the player's own copy of the game.

  python -I tools/ui/mythic_cards.py [--textures <folder>] [--preview <png>] [--only <numbers>] [--weapon <g1m without its end>]
      [--bank <station_e.lzp>] [--wall <file>] <extracted/pc> <mods folder> <out mods folder>

The card shows a weapon in front of a wall, green for the Standard ones.  The same painted wall is behind all 41 of them, so what
differs from it is the weapon, and the light around a weapon is the wall with some white in it.  The wall and the light are painted
gold here.  An added officer or a moveset set with a weapon_d.g1m gets a drawing of that model in front of the golden wall.

Four textures of ui/station_e.lzp behind the horses (45, horse_cards.py, which has to run first): 46 and 47 with 24 pictures,
48 and 49 with 12, each 512 x 336.  Places 0-51: officers; from 52: SETS.  src/game/mythic_weapons.cpp has the same numbers.
A fifth sheet needs its size in src/game/ps2content.cpp and STATION_SIZES of tools/manager/mgr_sheets.py too.
The pictures are at 2x, from the 2x textures where there are any (--textures, or <mods folder>/textures).

The installer draws the pictures of the game's officers once, and that of an added officer or a set together with the rest of that
officer (--only, --weapon: the model; --wall keeps the wall for the next one, it takes most of the time); tools/manager/mgr_sheets.py puts them together.  With --only the horses need not be there.
"""
import json
import math
import os
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('ps3', 'g1t', 'linkdata', 'newchars', 'wo3u')]
import battle_banners as bb  # noqa: E402
import g1t_dump  # noqa: E402
import menghuo_art as art  # noqa: E402
from horse_cards import GOLD, OWN, blur, ramp, step, twice  # noqa: E402
from keep import kept  # noqa: E402
from menghuo_art import Image, Sheet, pc_sheet  # noqa: E402
from stsel_art import append_textures, tex_record  # noqa: E402

FIRST, SHEETS = OWN + 1, ((2048, 2048), (2048, 2048), (2048, 1024), (2048, 1024))
OLD = 3                                         # so many of them had an install from before places 60-71
EACH, HALF, ACROSS = 24, 12, 4                  # pictures on a sheet of 2048, on one of 1024, and next to each other
W, H = 256, 168                                 # of a picture in the officer's pack
AT, N = (720, 336), W * H                       # the Standard one there
STOCK = 41
SETS = {('lubu', 'halberd'): 52, ('daqiao', 'staff'): 53, ('guanping', 'greatsword'): 54, ('xiahoudun', 'podao'): 55,
        ('weiyan', 'voulge'): 56, ('dianwei', 'axe'): 57,
        ('luxun', 'twinswords'): 58, ('sunce', 'tonfa'): 59,
        ('huangzhong', 'bow'): 61, ('xiahouyuan', 'bowrod'): 60,
        ('menghuo', 'gauntlets'): 63,
        ('dongzhuo', 'bomb'): 62,
        ('sunshangxiang', 'wheels'): 64, ('taishici', 'rods'): 65, ('lingtong', 'nunchaku'): 66,
        ('zhenji', 'flute'): 67, ('zhoutai', 'curvedsword'): 68}
ALONE = {63}                                    # two gloves are alike: only that of the left hand is drawn
VIEWS = {62: (2, 2.6, 191)}                     # CARD_VIEW of the set's table: a bomb is short, and its demon stands upright
GUESTS = {'menghuo': 41, 'orochi': 42, 'jiangwei': 43, 'daqiao': 44, 'orochix': 45, 'daji': 46, 'kiyomori': 47, 'wukong': 48,
          'tadakatsu': 49, 'keiji': 50}
OTHER = {20, 22, 23, 27, 30, 40, 41, 42}        # pictures that are not of the PC game
LIGHT = 236, 250, 222                           # around a weapon
NARROW = {13}                                   # Zhuge Liang's feathers are as pale and green as the light
POCKETS = {1, 4, 15, 21, 24, 28, 30, 34, 37, 42}  # weapons with closed holes that show the light; pale steel looks like it
SOLID = {1: (93, 107, 42), 41: (49, 38, 26)}    # as green as the wall: Dian Wei's ball, the head of Meng Huo's pillar; middle, radius


def near(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2]) < 24


class Wall:
    """the wall without a weapon, from the pictures of all officers"""
    def __init__(self, pictures):
        first, votes = [], []
        for i in range(N):
            v = [q[i][:3] for q in pictures if q[i][3] > 200]
            if len(v) < 20:                     # outside
                first.append(tuple(sorted(q[i][c] for q in pictures)[len(pictures) // 2] for c in range(3)))
                votes.append(-1)
                continue
            who = max(([b for b in v if near(a, b)] for a in v), key=len)
            first.append(tuple(sum(p[c] for p in who) / len(who) for c in range(3)))
            votes.append(len(who))
        bins = {}
        for g, v in zip(first, votes):
            if v >= 18:
                bins.setdefault(int(g[1]) // 6, []).append(g)
        self.line = {k: [sum(p[c] for p in b) / len(b) for c in range(3)] for k, b in bins.items() if len(b) > 20}
        # Across the middle nearly every officer has a weapon.  There: between the certain pixels evenly, and then the
        # darkest value of the wall's colours that three pictures agree on, because the light only makes it brighter.
        done = [g if v < 0 or v >= 14 and self.off(g) < 16 else None for g, v in zip(first, votes)]
        todo = [i for i in range(N) if done[i] is None]
        soft, base = [0.0 if g is None else 1.0 for g in done], {}
        parts = [[g[c] if g else 0.0 for g in done] for c in range(3)]
        for r in (3, 8, 20):
            weight, colour = blur(soft, W, H, r), [blur(p, W, H, r) for p in parts]
            for i in todo:
                if i not in base and weight[i] > .12:
                    base[i] = tuple(c[i] / weight[i] for c in colour)
        for i in todo:
            m = base.get(i, (100, 130, 106))
            fit = sorted((p for p in (q[i][:3] for q in pictures) if self.off(p) < 20 and abs(p[1] - m[1]) < 24), key=lambda p: p[1])
            who = next((fit[k:k + 3] for k in range(len(fit) - 2) if fit[k + 2][1] - fit[k][1] < 9), None)
            done[i] = tuple(sum(p[c] for p in who) / 3 for c in range(3)) if who else m
        self.px, self.unsure = done, set(todo)

    def off(self, p):
        """how far a colour is from the wall's colour of that brightness"""
        m = self.line[min(self.line, key=lambda k: abs(k - int(p[1]) // 6))]
        f = p[1] / m[1]
        return abs(p[0] - m[0] * f) + abs(p[2] - m[2] * f)


def pieces(inside):
    """-> lists of the indices that hang together"""
    seen = [False] * N
    for i in range(N):
        if seen[i] or not inside[i]:
            continue
        seen[i], piece = True, [i]
        for j in piece:
            for k in (j - 1, j + 1, j - W, j + W):
                if 0 <= k < N and inside[k] and not seen[k]:
                    seen[k] = True
                    piece.append(k)
        yield piece


def edge(x, y):
    """how far a point is inside the frame"""
    l, t, r, b = x - 4.5, y - 3.5, 246.5 - x, 155.5 - y
    return min(l, t, r, b, *((v - 26) * .7071 for v in (l + t, r + t, l + b, r + b)))


def weapon(q, wall, officer=-1, other=False):
    """how much of each pixel is weapon, 0-1; other: the wall is not quite that of the PC pictures (from the PS2, or drawn for an
    added officer), so only its colours count"""
    rest, light = [0.0] * N, [0.0] * N          # what neither wall nor light explains; how much light
    for i, (r, g, b, a) in enumerate(q):
        if a < 200:
            continue
        ground = wall.px[i]
        d, u = [x - y for x, y in zip((r, g, b), ground)], [x - y for x, y in zip(LIGHT, ground)]
        t = max(0.0, min(1.0, sum(x * y for x, y in zip(d, u)) / max(1, sum(y * y for y in u))))
        rest[i], light[i] = sum((x - t * y) ** 2 for x, y in zip(d, u)) ** .5, t
        if other:
            if t < .5 and g > r + 6 and wall.off((r, g, b)) < 26:
                rest[i], light[i] = min(rest[i], 10.0), min(light[i], .1)
        elif i in wall.unsure and rest[i] >= 14 and -34 < g - ground[1] < 20 and wall.off((r, g, b)) < 12:
            rest[i], light[i] = 8.0, 0.0
    if officer in SOLID:
        cx, cy, radius = SOLID[officer]
        for i in range(N):
            if math.hypot(i % W - cx, i // W - cy) < radius:
                rest[i] = max(rest[i], 40.0)
    # Outwards from the large quiet pieces of the wall, as wide as the light is, and through pale green further: the light
    # fills the pockets of a weapon.
    pale = [r < 24 and t > .1 and p[1] > p[0] + 5 and p[1] > p[2] + 2 for r, t, p in zip(rest, light, q)]
    behind = [False] * N
    for piece in pieces([r < 14 and t < .12 for r, t in zip(rest, light)]):
        if len(piece) >= 30:
            for i in piece:
                behind[i] = True
    if officer in POCKETS:
        for piece in pieces([r < 14 and t > .2 and p[1] > p[0] + 9 and p[1] > p[2] + 11 for r, t, p in zip(rest, light, q)]):
            if len(piece) >= 24:                # a pocket that is closed
                for i in piece:
                    behind[i] = True
    todo = [i for i in range(N) if behind[i]]
    for n in range(9 if officer in NARROW else 30):
        more = []
        for i in todo:
            for k in (i - 1, i + 1, i - W, i + W):
                if 0 <= k < N and not behind[k] and (rest[k] < 26 if n < 9 else pale[k]):
                    behind[k] = True
                    more.append(k)
        todo = more
    part = [step(16, 40, r) if s else 1.0 for s, r in zip(behind, rest)]
    for piece in pieces([v >= .3 for v in part]):
        if len(piece) < (400 if other else 160) and sum(q[j][1] > q[j][0] + 3 for j in piece) > .6 * len(piece):
            for j in piece:                     # a spot of the wall
                part[j] = 0.0
    for i in range(N):
        d = edge(i % W, i // W)
        if q[i][3] < 200:
            part[i] = 1.0
        elif d < 4:                             # the frame: its bright line is gold too, its dark edge stays
            part[i] = 0.0 if d > 1 else step(1, 0, d)
    return part


def golden(im, part):
    """a picture at 2x with its wall in gold; part at 1x"""
    big, out = Image(W, H, [(255 * v, 0.0, 0.0, 255.0) for v in part]).resize(im.w, im.h), []
    for i, (r, g, b, a) in enumerate(im.px):
        m = min(1.0, max(0.0, big.px[i][0] / 255))
        if m < 1 and a:
            far = math.hypot(i % im.w / im.w - .5, i // im.w / im.h - .47)
            c = ramp(GOLD, art.grey(r, g, b) / a * 1.02 * (1.16 - .42 * far) + .02)
            r, g, b = (v * m + e * (1 - m) * a / 255 for v, e in zip((r, g, b), c))
        out.append((r, g, b, a))
    return Image(im.w, im.h, out)


def pack_of(pc, mods, officer):
    """the officer's own picture pack: g1t, or None"""
    for path in (os.path.join(mods, 'ui/chara/chara%02d.lzp' % officer), os.path.join(pc, 'ui/chara/chara%02d.lzp' % officer)):
        if officer < STOCK and os.path.exists(path):
            return g1t_dump.unwrap(open(path, 'rb').read())
    for name, number in GUESTS.items():
        path = os.path.join(mods, 'guests', name, 'chara%d.lzp' % officer)
        if number == officer and os.path.exists(path):
            return g1t_dump.unwrap(open(path, 'rb').read())
    return None


def draw(job):
    """-> (place, Image, its DXT5 blocks)"""
    place, pc, mods, textures, model = job
    wall = draw.wall
    if model:
        import cards
        im = golden(Image(W, H, [tuple(p) + (a,) for p, a in zip(wall.px, draw.alpha)]).resize(2 * W, 2 * H), draw.empty)
        there = [model + e for e in ('.g1m', '.g1t', '2.g1m', '2.g1t')[:2 if place in ALONE else 4] if os.path.exists(model + e)]    # 2: right hand
        im.paste(cards.one([open(path, 'rb').read() for path in there], VIEWS.get(place, ())).crop(0, 0, 2 * W, 2 * H), 0, 0)
    else:
        g1t = pack_of(pc, mods, place)
        q = pc_sheet(g1t, 0).get(*AT, W, H).tuples()
        im = golden(twice(g1t, 0, textures)(2 * AT[0], 2 * AT[1], 2 * W, 2 * H), weapon(q, wall, place, place in OTHER))
    return place, im, art.encode((im.w, im.h, im.tuples()))


def the_wall(pc, path):
    """-> (the Wall, how solid each pixel of the picture is), from the file `path` when it is there"""
    def make():
        stock = [pc_sheet(pack_of(pc, pc, n), 0).get(*AT, W, H).tuples() for n in range(STOCK)]
        wall = Wall(stock)
        return wall.px, sorted(wall.unsure), list(wall.line.items()), [sorted(q[i][3] for q in stock)[STOCK // 2] for i in range(N)]
    px, unsure, line, alpha = kept(path, (__file__, art.__file__, g1t_dump.__file__), make)
    wall = Wall.__new__(Wall)
    wall.px, wall.unsure, wall.line = [tuple(p) for p in px], set(unsure), dict(map(tuple, line))
    return wall, alpha


def start(wall, alpha):
    draw.wall, draw.alpha = wall, alpha
    clean = [tuple(p) + (a,) for p, a in zip(wall.px, alpha)]
    draw.empty = [v if alpha[i] < 200 or edge(i % W, i // W) < 4 else 0.0 for i, v in enumerate(weapon(clean, wall))]


def with_sheets(g1t, sheets, alone=False):
    count = struct.unpack_from('<I', g1t, 16)[0]
    if count <= OWN and alone:
        g1t, count = append_textures(g1t, [tex_record(8, 4, 4, bytes(16))] * (FIRST - count)), FIRST
    if count <= OWN:
        raise ValueError('station_e has no sheet of the horses: run horse_cards.py first')
    records = [tex_record(8, *size, bytes(s.data)) for size, s in zip(SHEETS, sheets)]
    have = 0 if count == FIRST else len(SHEETS) if count >= FIRST + len(SHEETS) else OLD
    for n, record in enumerate(records[:have]):
        o = bb.tex_offset(g1t, FIRST + n)
        if g1t[o - 8:o] != record[:8]:
            raise ValueError('station_e: texture %d is not one of the mythic weapons' % (FIRST + n))
        g1t = g1t[:o] + record[8:] + g1t[o + len(record) - 8:]
    return append_textures(g1t, records[have:]) if have < len(SHEETS) else g1t


def cell(place):
    """-> (sheet, number of the picture on it)"""
    if place < 2 * EACH:
        return divmod(place, EACH)
    return 2 + (place - 2 * EACH) // HALF, (place - 2 * EACH) % HALF


def main():
    args, opts = sys.argv[1:], {}
    while args and args[0].startswith('--'):
        opts[args[0][2:]] = args[1]
        args = args[2:]
    if len(args) != 3 or set(opts) - {'textures', 'preview', 'only', 'weapon', 'bank', 'wall'}:
        raise SystemExit(__doc__)
    pc, mods, out = args
    textures = opts.get('textures') or os.path.join(mods, 'textures')
    bank = g1t_dump.unwrap(open(opts.get('bank') or os.path.join(mods, 'ui', 'station_e.lzp'), 'rb').read())
    jobs = [(n, pc, mods, textures, None) for n in range(STOCK)]
    for name, number in GUESTS.items():
        model = os.path.join(mods, 'guests', name, 'weapon_d')
        if os.path.exists(model + '.g1m') or pack_of(pc, mods, number):
            jobs.append((number, pc, mods, textures, model if os.path.exists(model + '.g1m') else None))
    for (officer, key), place in SETS.items():
        model = os.path.join(mods, 'movesets', officer, key, 'weapon_d')
        if os.path.exists(model + '.g1m'):
            jobs.append((place, pc, mods, textures, model))
    if 'only' in opts:                          # for a look at some: numbers with commas
        jobs = [j for j in jobs if str(j[0]) in opts['only'].split(',')]
    if 'weapon' in opts:
        jobs = [(int(opts['only']), pc, mods, textures, opts['weapon'])]
    sheets, shown = [Sheet('dxt5', w, h, bytes(w * h)) for w, h in SHEETS], []
    with ProcessPoolExecutor(min(len(jobs), art.JOBS), initializer=start, initargs=the_wall(pc, opts.get('wall'))) as pool:
        for place, im, blocks in pool.map(draw, jobs):
            sheet, n = cell(place)
            sheets[sheet].put_blocks(n % ACROSS * im.w, n // ACROSS * im.h, im.w, im.h, blocks)
            shown.append(im.half())
    path = os.path.join(out, 'ui', 'station_e.lzp')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = bb.lzp_wrap(with_sheets(bank, sheets, 'only' in opts))
    with open(path, 'wb') as f:
        f.write(new)
    if 'preview' in opts:
        sheet = Image(8 * (W + 4), -(-len(shown) // 8) * (H + 4), None)
        for n, im in enumerate(shown):
            sheet.paste(im, n % 8 * (W + 4), n // 8 * (H + 4))
        art.save_preview(opts['preview'], [sheet])
    print('mythic cards: %d pictures, %s' % (len(jobs), path))


if __name__ == '__main__':
    main()
