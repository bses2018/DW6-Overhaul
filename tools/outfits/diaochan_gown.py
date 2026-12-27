"""Diao Chan's evolved outfit: the spirit of ice and fire in a real gown.  Used by diaochan_evolved.py.

Her transformed form in Warriors Orochi 3 Ultimate is a bare body with painted flames.  Only its hair and the colours of its
face are taken; no surface of that body is ever read into the mesh.  Everything else comes from her other costumes there, which
stand on the same skeleton and have the same head:

  gown, leggings, shoes, sash and ribbon, head and hands   the costume of Dynasty Warriors 4
  shawl, wide sleeves, and the cloth under the gown's slit the costume of Dynasty Warriors 5
  hair, loose at the back                                  the transformed form

The page is 1024 x 2048: above the page of the gown with the face of the transformed form, below that of the sleeves with its
hair.  Both keep their sharpness.  The cloth is painted by its place on her body, so the flames go on over every seam.
"""
import collections
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'dw8', 'anim', 'weapon', 'g1t')]
import cloth_seams  # noqa: E402
import dw8_outfit as writer  # noqa: E402
import g1m_skel  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import moving  # noqa: E402
import orochi_body  # noqa: E402
import wo3u_outfit  # noqa: E402

OFFICER = 15
FORM, GOWN, SLEEVES = 'evolved', 'dw4', 'dw5'
SIZE = 1024                                         # of each source page
W, H = SIZE, 2 * SIZE
HEAD = 14                                           # joints of WO3U; the face has its own from 94 on
FACE_JOINTS = {13, HEAD, *range(94, 114)}
SKIN = (b'EYE-P', b'FSKN')
CLEAR = 8                                           # flag of a draw with see-through edges
POINTS = {GOWN: 78, SLEEVES: 28, FORM: 34}          # of the nets, together what wo3u_outfit allows a body
INSET = 3.5                                         # so much closer to the legs hangs the cloth under the gown


def components(triangles, places):
    """The triangles that hang together, seams of the page closed"""
    above = {}

    def root(k):
        while above.setdefault(k, k) != k:
            above[k] = above[above[k]]
            k = above[k]
        return k
    spot = {v: tuple(round(c, 2) for c in p) for v, p in places.items()}
    for t in triangles:
        for v in t[1:]:
            above[root(spot[t[0]])] = root(spot[v])
    out = collections.defaultdict(list)
    for t in triangles:
        out[root(spot[t[0]])].append(t)
    return list(out.values())


class Part(wo3u_outfit.Source):
    """What is taken of one costume.  choose(part, draw, shader, places) -> its triangles; everything else is not in the mesh."""

    def __init__(self, folder, look, skeleton, own, choose):
        data, page = wo3u_outfit.read(folder, look, OFFICER)
        self.look, self.page = look, wo3u_outfit.colour_page(page)
        super().__init__(data, skeleton, own)
        if self.page[:2] != (SIZE, SIZE):
            raise ValueError('a page of another size')
        self.kept, self.places, nets, strings, draws = {}, {}, set(), set(), []
        for shader, number, ids in self.body.groups[0][1]:
            net = shader.startswith(orochi_body.CLOTH)
            for i in ids:
                places = self.where(i, number if net else None)
                chosen = choose(self, i, shader, number, places)
                if chosen:
                    self.kept[i], self.places[i] = chosen, places
                    (nets if net else strings).add(number)
            draws.append((shader, number, [i for i in ids if i in self.kept]))
        self.body.groups = [(self.body.groups[0][0], draws)]
        self.body.triangles = self.kept.__getitem__
        self.nets = {n: r for n, r in self.nets.items() if n in nets}
        self.strings = {n: r for n, r in self.strings.items() if n in strings}

    def where(self, i, net):
        """{vertex: its place in the rest pose of the source}"""
        if net is not None:
            return wo3u_outfit.net_places(self, i, self.nets[net], self.body.field(i, 0))
        turn, at = self.space(i)
        return {v: moving.out_of((turn, at), p[:3]) for v, p in self.body.field(i, 0).items()}

    def move(self, p, skin):
        x, y, z = super().move(p, skin)
        r = math.hypot(x, z)
        if self.look != SLEEVES or p[1] > 112 or r < INSET:
            return x, y, z
        return x * (1 - INSET / r), y, z * (1 - INSET / r)

    def on_head(self, i, vertices):
        """Which part of these vertices follows the head"""
        skin = self.body.skin(i)
        return sum(w for v in vertices for j, w in skin[v] if j in FACE_JOINTS) / len(vertices)

    def joints(self, i, vertices):
        skin = self.body.skin(i)
        return {j for v in vertices for j, w in skin[v] if w > 1e-3}


def form(part, i, shader, number, places):
    """Of the transformed form: the hair.  Never a skin shader, and nothing that hangs on anything but the head."""
    if shader.startswith(SKIN) or not part.body.submeshes[i][0] & CLEAR:
        return []
    if shader.startswith(orochi_body.CLOTH):
        return part.body.triangles(i) if part.nets[number]['joint'] == HEAD else []
    return part.body.triangles(i) if part.joints(i, places) <= FACE_JOINTS else []


def gown(part, i, shader, number, places):
    """Of the costume of Dynasty Warriors 4: everything below the head, without the arms that are in the sleeves.  Its head
    is the same as that of the transformed form; hair and headdress stay behind."""
    triangles, uvs = part.body.triangles(i), part.body.field(i, 5)
    if shader.startswith(orochi_body.CLOTH):
        return triangles if part.nets[number]['joint'] != HEAD else []
    if number >= 0 and part.strings[number]['joint'] in FACE_JOINTS:
        return []
    if shader.startswith(SKIN):
        return [t for t in triangles if all(abs(places[v][0]) < 22 for v in t) or all(abs(places[v][0]) > 54 for v in t)]
    out = []
    for piece in components(triangles, places):
        used = {v for t in piece for v in t}
        if part.on_head(i, used) > 0.9:             # teeth and lashes are on the page of the face, ornaments are not
            if part.body.submeshes[i][0] & CLEAR or any(uvs[v][0] > 0.375 or uvs[v][1] > 0.25 for v in used):
                continue
        elif min(abs(places[v][0]) for v in used) > 20 and (max(abs(places[v][0]) for v in used) < 54 or
                                                            part.body.submeshes[i][0] & CLEAR):
            continue                                # in the sleeves, or a flower on the hand that would stick out of the cuff
        out += piece
    return out


def in_front(net, part):
    """Does this net hang from the belt before the legs?"""
    top = [moving.out_of(part.there[net['joint']], p) for p in net['points'][:len(net['pins'])]]
    return min(p[1] for p in top) > 70 and sum(p[2] for p in top) / len(top) > 5


def sleeves(part, i, shader, number, places):
    """Of the costume of Dynasty Warriors 5: the shawl over the shoulders, the sleeves, and the long cloth in front, which
    hangs under the gown and closes its slit"""
    if shader.startswith(orochi_body.CLOTH):
        return part.body.triangles(i) if in_front(part.nets[number], part) else []
    if shader.startswith(SKIN) or number >= 0:
        return []
    out = []
    for piece in components(part.body.triangles(i), places):
        used = {v for t in piece for v in t}
        x = [places[v][0] for v in used]
        if min(x) < -20 and max(x) > 20 and min(places[v][1] for v in used) > 120 and max(map(abs, x)) < 30:
            out += piece
        else:
            out += [t for t in piece if all(abs(places[v][0]) >= 17 and places[v][1] > 112 for v in t)]
    return out


def used_only(draws, places, move):
    """The draws without the vertices that no triangle uses, on their half of the page"""
    out, spots = [], []
    for draw, (plain, where) in zip(draws, places):
        used = {v for t in draw[3] for v in t}
        if len(draw) == 5 and isinstance(draw[4], moving.Cloth):
            vertices = {v: {**a, (5, 0): move(a[5, 0])} for v, a in draw[2].items() if v in used}
        else:
            vertices = {v: (p, n, move(uv), skin) for v, (p, n, uv, skin) in draw[2].items() if v in used}
        out.append((*draw[:2], vertices, *draw[3:]))
        spots.append((plain, {v: p for v, p in where.items() if v in used}))
    return out, spots


def shift(part):
    """Where a part is on the page: everything of the form is in the lower half, in the place of the hair of the sleeves"""
    low = 0.0 if part.look == GOWN else 0.5
    return lambda uv: (uv[0], low + uv[1] / 2)


def parts(folder, stock):
    """-> ([Part], the skeleton)"""
    own, skeleton = wo3u_outfit.skin_joints(stock), g1m_skel.parse(wo3u_outfit.complete(stock))[0]
    out = [Part(folder, look, skeleton, own, choose) for look, choose in ((GOWN, gown), (SLEEVES, sleeves), (FORM, form))]
    covered(out)
    return out, skeleton


def covered(chosen):
    """Stops when anything is not what it should be: the outfit is made of whole cloth or not at all."""
    dress, arms, spirit = chosen
    for i in spirit.kept:
        shader = next(s for s, _, ids in spirit.body.groups[0][1] if i in ids)
        if shader.startswith(SKIN) or min(spirit.places[i][v][1] for t in spirit.kept[i] for v in t) < 100:
            raise ValueError('a part of the transformed form that is no hair')
    for part in (dress, arms):
        for shader, _, ids in part.body.groups[0][1]:
            for i in ids if shader.startswith(SKIN) else ():
                low = [p for p in (part.places[i][v] for t in part.kept[i] for v in t) if abs(p[0]) < 54 and p[1] < 125]
                if low:
                    raise ValueError('skin below the shoulders')
            for i in ids:                           # lace, petals and fringes have holes, cloth has none
                if not part.body.submeshes[i][0] & CLEAR and writer.see_through(part.page, part.body.field(i, 5), part.kept[i]):
                    raise ValueError('cloth that is not solid')
    if len(dress.nets) != 3 or len(arms.nets) != 1 or len(spirit.nets) != 1 or arms.strings or spirit.strings:
        raise ValueError('this version of Warriors Orochi 3 Ultimate has other costumes for her')


def mesh(chosen, skeleton):
    """-> the draws of all parts for dw8_outfit.build"""
    draws, places = [], []
    for part in chosen:
        for again in (True, False):
            made, where = wo3u_outfit.pieces(part, part.page, POINTS[part.look])
            made, where = used_only(made, where, shift(part))
            gaps = [p for p in cloth_seams.pairs(None, made, skeleton, where) if p.kind == 'net' and p.gap > wo3u_outfit.SEAM]
            if not gaps or not again:
                break
            part.meet(gaps)
        draws += made
        places += where
    found = cloth_seams.pairs(None, draws, skeleton, places)
    worst = max(found, key=lambda p: p.gap, default=None)
    if worst and worst.gap > wo3u_outfit.SEAM:
        raise ValueError('a seam is open by %.2f at %s' % (worst.gap, worst.place))
    return wo3u_outfit.joined(draws), (len(found), round(worst.gap, 2) if worst else 0.0)


# ------------------------------------------------------------------------------------------------------------------ page
FACE, HAIR = (0, 0, 384, 256), (384, 0, 640, 256)   # on the page of the transformed form: only head and hair are there
HEM, BELT = 14.0, 96.0
PAD = 6                                             # the colours go on so far over the edge of a piece, for smoothing
EDGE = 8, 8, 34                                     # everything nobody sees


def leggings(part, i, shader):
    """The texels of the pieces that go from the hip down to the feet and stay close to the legs"""
    out = set()
    if shader.startswith((orochi_body.CLOTH, *SKIN)):
        return out
    for piece in components(part.kept[i], part.places[i]):
        p = [part.places[i][v] for t in piece for v in t]
        if min(q[1] for q in p) < 10 and max(q[1] for q in p) > 90 and max(abs(q[0]) for q in p) < 18:
            out |= {(x, y) for x, y, _ in raster(part, i, piece)}
    return out


def raster(part, i, triangles=None):
    """[(x, y on its page, place in the rest pose)] of a draw"""
    uvs, places, out = part.body.field(i, 5), part.places[i], []
    for t in triangles or part.kept[i]:
        (ax, ay), (bx, by), (cx, cy) = ((uvs[v][0] * SIZE - 0.5, uvs[v][1] * SIZE - 0.5) for v in t)
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        a, b, c = (places[v] for v in t)
        for y in range(max(0, math.ceil(min(ay, by, cy) - 0.5)), min(SIZE - 1, math.floor(max(ay, by, cy) + 0.5)) + 1):
            for x in range(max(0, math.ceil(min(ax, bx, cx) - 0.5)), min(SIZE - 1, math.floor(max(ax, bx, cx) + 0.5)) + 1):
                p = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / den
                q = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / den
                r = 1 - p - q
                if p >= -0.001 and q >= -0.001 and r >= -0.001:
                    out.append((x, y, tuple(p * d + q * e + r * f for d, e, f in zip(a, b, c))))
    return out


class Ice:
    """Her skin here as the skin of the transformed form: both have the same face on the same place of the page, so the colour
    that belongs to a brightness is measured there."""

    def __init__(self, here, there, texels):
        xs = [here.light(x, y) for x, y in texels]
        middle, self.line = sum(xs) / len(xs), []
        wide = sum((x - middle) ** 2 for x in xs) or 1.0
        for k in range(3):
            ys = [there.pixels[4 * (y * SIZE + x) + k] for x, y in texels]
            mean = sum(ys) / len(ys)
            slope = sum((a - middle) * (b - mean) for a, b in zip(xs, ys)) / wide
            slope = min(330.0, max(90.0, slope))
            self.line.append((mean - slope * middle, slope))

    def __call__(self, light):
        return tuple(a + b * light for a, b in self.line)


class Picture:
    def __init__(self, page):
        self.pixels = g1t_dump.decode('dxt5', SIZE, SIZE, page[2][0])

    def light(self, x, y):
        p, o = self.pixels, 4 * (y * SIZE + x)
        return (0.3 * p[o] + 0.59 * p[o + 1] + 0.11 * p[o + 2]) / 255


# tongues of flame that rise from a hem: (how many around it, height, colour of the edge, colour inside), the last in front
FIRES = ((13, 66.0, (176, 92, 255), (92, 46, 190)), (19, 46.0, (96, 150, 255), (50, 70, 214)),
         (27, 32.0, (226, 253, 255), (104, 196, 255)))


def chance(*key):
    return zlib.crc32(repr(key).encode()) % 1000 / 999


def burn(c, flame, around, up, size, rows=1.0):
    """The colour c with flames over it.  around: 0 to 1, once round the hem; up: height over the hem; size: height of the
    flames, 1.0 for the skirt; rows: share of the tongues that fit round this hem.  The streaks inside are those of the
    transformed form."""
    from diaochan_evolved import limit, mix
    for k, (many, high, edge, inside) in enumerate(FIRES):
        many, best = max(3, round(many * rows)), None
        for j in range(math.floor(around * many) - 1, math.floor(around * many) + 2):
            n = j % many
            tall = high * size * (0.62 + 0.38 * chance(k, n, 'tall'))
            if up >= tall:
                continue
            t = up / tall
            middle = j + 0.5 + 0.35 * (chance(k, n, 'place') - 0.5) + 0.42 * math.sin(4.2 * t + 6.3 * chance(k, n, 'bend')) * t
            wide = 0.66 * (1 - t) ** 0.75 * (1 + 0.25 * math.sin(9 * t + 6.3 * chance(k, n, 'waist')))
            inner = 1 - abs(around * many - middle) / wide
            if inner > 0 and (best is None or inner > best[0]):
                best = inner, t
        if best:
            inner, t = best
            rim = limit(inner * 9) * limit(1.25 - inner * 2.6)
            streak = flame(up * 3.4 + 40, (around * 97 % 1) * 200 + 60) if inner > 0.2 else 0.0
            c = mix(c, mix(inside, edge, limit(rim + 0.35 * streak)), limit(inner * 9) * (1 - 0.75 * t ** 1.5) * (0.66 + 0.34 * rim))
    return c


def dye(colours, flame, rgb, p, kind):
    """The new colour of a texel of cloth; p = where it is on her, in the rest pose; kind: gown, sleeve, under, legs"""
    from diaochan_evolved import at, limit, mix
    r, g, b = rgb
    x, y, z = p
    light, top = (0.3 * r + 0.59 * g + 0.11 * b) / 255, max(r, g, b) or 1
    gold = limit(((min(r, g) - b) / top - 0.14) * 7) * limit((light - 0.10) * 8)
    red = limit((r - (g + b) / 2) / top * 2.2 - 0.25)                       # embroidery, sash, flower
    angle = math.atan2(x, z)
    if kind == 'sleeve':
        out = min(1.0, max(0.0, (abs(x) - 18) / 44))                        # 0 at the shoulder, 1 at the wrist
        base = mix((66, 52, 158), (104, 176, 236), out ** 1.3)
        shade, red = 0.38 + 0.95 * light, limit((r - g) / top) * 0.6        # its silk is pink all over
    else:
        up = max(0.0, y - HEM)
        t = min(1.0, up / (BELT - HEM))
        base = mix((40, 58, 172), (54, 34, 122), limit(t * 1.4))
        if y > BELT:
            base = mix((54, 34, 122), (100, 98, 208), limit((y - BELT) / 36))
        shade = 0.30 + 1.05 * light
        if kind == 'under':
            base, shade = mix((66, 40, 176), (40, 22, 100), limit(t * 1.3)), 0.45 + 1.5 * light
        elif kind == 'legs':
            base = 34, 32, 96
    c = tuple(v * shade for v in base)
    if kind in ('gown', 'sleeve'):
        c = mix(c, at(colours.VIOLET, min(1.0, light * 1.2 + 0.36)), red * 0.85)
    if kind == 'sleeve':
        c = burn(c, flame, math.atan2(z, y - 138) / (2 * math.pi) + 0.5, max(0.0, 62 - abs(x)), 0.62, 0.5)
    elif kind != 'legs' and 10 < y < BELT:
        c = burn(c, flame, angle / (2 * math.pi) + 0.5, up, 1.0 if kind == 'gown' else 0.7)
    return mix(c, at(colours.SILVER, min(1.0, light * 1.5 + 0.08)), gold)


def paint(chosen, flame):
    """-> RGBA of the whole page"""
    import diaochan_evolved as colours
    dress, arms, spirit = chosen
    pictures = {p.look: Picture(p.page) for p in chosen}
    out, done = bytearray(4 * W * H), bytearray(W * H)

    def put(x, y, low, rgb, alpha):
        o = (y + SIZE * low) * W + x
        if not done[o]:
            done[o] = 1
            out[4 * o:4 * o + 4] = bytes([*(max(0, min(255, int(c + 0.5))) for c in rgb), alpha])

    skin, there = [], pictures[FORM]
    for shader, _, ids in dress.body.groups[0][1]:
        for i in ids:
            here, texels, legs = pictures[GOWN], raster(dress, i), leggings(dress, i, shader)
            on_face = shader.startswith(SKIN) or not shader.startswith(orochi_body.CLOTH) and dress.on_head(i, dress.places[i]) > 0.9
            for x, y, p in texels:
                o = 4 * (y * SIZE + x)
                if on_face and x < FACE[2] and y < FACE[3]:
                    put(x, y, 0, there.pixels[o:o + 3], there.pixels[o + 3])
                    if shader.startswith(b'FSKN') and p[1] < 150 and p[2] < 9:
                        skin.append((x, y))
                elif shader.startswith(SKIN):
                    continue
                else:
                    put(x, y, 0, dye(colours, flame, here.pixels[o:o + 3], p, 'legs' if (x, y) in legs else 'gown'), here.pixels[o + 3])
    ice = Ice(pictures[GOWN], there, skin)
    for shader, _, ids in dress.body.groups[0][1]:
        for i in ids if shader.startswith(SKIN) else ():
            for x, y, p in raster(dress, i):
                put(x, y, 0, ice(pictures[GOWN].light(x, y)), pictures[GOWN].pixels[4 * (y * SIZE + x) + 3])
    for shader, _, ids in spirit.body.groups[0][1]:
        for i in ids:
            for x, y, p in raster(spirit, i):
                if not (HAIR[0] <= x < HAIR[2] and y < HAIR[3]):
                    raise ValueError('hair of the transformed form in another place')
                o = 4 * (y * SIZE + x)
                put(x, y, 1, there.pixels[o:o + 3], there.pixels[o + 3])
    for shader, _, ids in arms.body.groups[0][1]:
        for i in ids:
            here, kind = pictures[SLEEVES], 'under' if shader.startswith(orochi_body.CLOTH) else 'sleeve'
            for x, y, p in raster(arms, i):
                o = 4 * (y * SIZE + x)
                put(x, y, 1, dye(colours, flame, here.pixels[o:o + 3], p, kind), here.pixels[o + 3])
    edge = [o for o in range(W * H) if done[o]]
    for _ in range(PAD):                            # around every piece, with the alpha of the piece
        more = []
        for o in edge:
            for k in (o - 1, o + 1, o - W, o + W):
                if 0 <= k < W * H and not done[k] and abs(k % W - o % W) < 2:
                    done[k] = 1
                    out[4 * k:4 * k + 4] = out[4 * o:4 * o + 4]
                    more.append(k)
        edge = more
    for o in range(W * H):
        if not done[o]:
            out[4 * o:4 * o + 4] = bytes([*EDGE, 128])
    return out


def make(folder, stock):
    """-> (body.g1m, texture.g1t, report); stock: her body of Dynasty Warriors 6"""
    import diaochan_evolved
    flame = diaochan_evolved.Flames(folder)
    chosen, skeleton = parts(folder, stock)
    draws, seams = mesh(chosen, skeleton)
    stock = wo3u_outfit.complete(stock)
    body = writer.build(draws, stock)
    picture = paint(chosen, flame)
    levels = g1t_write.mip_chain(W, H, [tuple(picture[k:k + 4]) for k in range(0, len(picture), 4)], 128)
    page = wo3u_outfit.texture((W, H, [g1t_write.encode_dxt5(*x) for x in levels]))
    report = writer.check(body, page, stock)
    report['welded pairs, widest at rest'] = seams
    return body, page, report
