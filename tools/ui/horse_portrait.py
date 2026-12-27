"""A horse of the game drawn for its card: horse_cards.py uses this for the Demonic Red Hare, who has no picture of his own.

draw(body.g1m, texture.g1t, width, height) -> [(red, green, blue, alpha)], colours not multiplied by alpha, 0-255.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', d) for d in ('dw8', 'anim', 'weapon', 'g1t')]
import g1m_skel  # noqa: E402
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import moving  # noqa: E402

FINE = 3                                            # samples across a pixel
EYE, AIM = (262.0, 276.0, 436.0), (31.0, 219.0, 156.0)      # as in the game's own pictures: from ahead, a little above
ZOOM = 1.42
LIGHT = (.55, .60, .58)
FRONT = -1                                          # sign of a triangle seen from outside


def unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / n for x in v)


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def pages(d):
    table, count = struct.unpack_from('<2I', d, 12)
    out = []
    for k in range(count):
        at = table + struct.unpack_from('<I', d, table + 4 * k)[0]
        w, h = 1 << (d[at + 2] & 15), 1 << (d[at + 2] >> 4)
        out.append((w, h, g1t_dump.decode('dxt5', w, h, d[at + 8:at + 8 + w * h])))
    return out


def parts(d):
    """[(see-through?, page, brightness, [((place, normal, uv) x 3)])] of the first detail level"""
    m = g1m_write.parse(d)
    s, rest, out = g1m_write.sections(m), g1m_skel.world(g1m_skel.parse(d)[0]), []
    group = s[0x10009][0]
    for n, entry in enumerate(group['entries']):
        for i in entry['ids']:
            x = s[0x10008][i]
            vertices, space = g1m_write.decode_vertices(s[0x10004][x[1]], s[0x10005][x[1]]), s[0x10006][x[2]][0][1]
            corners = {}
            triangles = g1m_write.strip_triangles(s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]])
            for v in {v for t in triangles for v in t}:
                p, q, uv = vertices[v][0, 0][:3], vertices[v][3, 0][:3], vertices[v][5, 0]
                if space:
                    p, q = moving.out_of(rest[space], p), g1m_skel.qrot(rest[space][0], q)
                corners[v] = p, q, uv
            out.append((n >= group['n_opaque'], s[0x10002][x[6]]['tex'][0][0], s[0x10001]['blocks'][x[3]]['a'][0],
                        [tuple(corners[v] for v in t) for t in triangles]))
    return sorted(out, key=lambda p: p[0])


def draw(body, texture, width, height):
    w, h = width * FINE, height * FINE
    colour, depth = [(0.0, 0.0, 0.0, 0.0)] * (w * h), [0.0] * (w * h)       # depth = 1 / distance
    ahead = unit(tuple(b - a for a, b in zip(EYE, AIM)))
    right = unit(cross(ahead, (0, 1, 0)))
    up, light = cross(right, ahead), unit(LIGHT)
    images = pages(texture)
    for clear, page, bright, triangles in parts(body):
        tw, th, px = images[page]
        for t in triangles:
            q = []
            for p, n, uv in t:
                v = tuple(a - b for a, b in zip(p, EYE))
                z = dot(v, ahead)
                if z < 20:
                    break
                shade = max(0.0, dot(n, light))
                shade = .52 + .40 * min(1.0, shade * 1.6) + .60 * max(0.0, shade - .35)     # painted: a broad light, a dark side
                edge = (1 - abs(dot(n, unit(v)))) ** 3 * 1.1                               # and a bright rim
                q.append((w / 2 + dot(v, right) / z * w * ZOOM, h / 2 - dot(v, up) / z * w * ZOOM, 1 / z, uv[0] / z, uv[1] / z, shade * bright + edge))
            if len(q) < 3:
                continue
            (ax, ay, *_), (bx, by, *_), (cx, cy, *_) = q
            area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(area) < 1e-6 or area * FRONT <= 0:
                continue
            for y in range(max(0, math.ceil(min(ay, by, cy) - .5)), min(h, int(max(ay, by, cy) + .5))):
                for x in range(max(0, math.ceil(min(ax, bx, cx) - .5)), min(w, int(max(ax, bx, cx) + .5))):
                    a = ((by - cy) * (x + .5 - cx) + (cx - bx) * (y + .5 - cy)) / area
                    b = ((cy - ay) * (x + .5 - cx) + (ax - cx) * (y + .5 - cy)) / area
                    c = 1 - a - b
                    if a < 0 or b < 0 or c < 0:
                        continue
                    near = a * q[0][2] + b * q[1][2] + c * q[2][2]
                    at = y * w + x
                    if near <= depth[at]:
                        continue
                    u, v, lit = ((a * q[0][k] + b * q[1][k] + c * q[2][k]) for k in (3, 4, 5))
                    fx, fy = u / near * tw - .5, v / near * th - .5
                    x0, y0 = math.floor(fx), math.floor(fy)
                    fx, fy, s = fx - x0, fy - y0, [0.0] * 4
                    for dx, dy, k in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                        o = 4 * ((y0 + dy) % th * tw + (x0 + dx) % tw)
                        for i in range(4):
                            s[i] += k * px[o + i]
                    alpha = min(1.0, s[3] / 128) if clear else 1.0
                    if alpha < .12:
                        continue
                    if alpha > .5:
                        depth[at] = near
                    old = colour[at]
                    colour[at] = tuple(min(255.0, s[i] * lit) * alpha + old[i] * (1 - alpha) for i in range(3)) + (alpha + old[3] * (1 - alpha),)
    out = []
    for y in range(height):
        for x in range(width):
            s = [0.0] * 4
            for j in range(FINE):
                for i in range(FINE):
                    p = colour[(y * FINE + j) * w + x * FINE + i]
                    s = [a + b for a, b in zip(s, p)]
            a = s[3]
            out.append(tuple(v / a for v in s[:3]) + (a * 255 / FINE ** 2,) if a > 0 else (0.0,) * 4)
    return out
