"""Finer hills for the maps made from the PS2 disc: only the heights outside the walkable ground change.

    python -I tools/stage/hills.py <stage folder> <out folder> [NN ...]

<stage folder> holds ground/stageNN.sdf, cell/stageNN-NoEnter.celbin and obj/SNN-Opl2.bin; <out folder> gets stageNN.sdf.

The PS2 has a height every 500 units, the PC one every 250. On the 23 regular maps KOEI kept every PS2 point and gave the
points between them a height of their own; our upsampling left them on the straight line, so distant hills looked like the
PS2's coarse mesh (docs/re/ps2_maps.md, "Finer hills"). `roughen` does what KOEI did, by the rule measured on maps
1, 4, 9 and 11. `take` uses the finer hills of another file (Empires) where there is one.
Walkable cells, one cell around them and the ground round every placed object keep their heights.
Same input, same output: the bumps come from the point's place, not from a random source. Standard library only.
"""
import collections
import math
import os
import statistics
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pc_stage  # noqa: E402
import sdf  # noqa: E402

KEEP = 1                        # points this many cells from the walkable ground never change
BUMPS, TAKE = 2, 7              # cells from there to the full effect: own bumps, other file's hills
ALONG, ACROSS, CENTRE = 0.176, 0.031, 1.884     # KOEI's rule; what is left over is EDGE / MID units (standard deviation)
EDGE, MID, MOST = 59.0, 43.0, 200.0
RELIEF = 300.0                  # height range around a point from which it gets the full bumps; flat ground stays flat


def walkable(path):
    d = open(path, 'rb').read()
    w, h = struct.unpack_from('<HH', d, 0)
    if len(d) != 4 + w * h:
        raise ValueError('%s: not a cell file' % path)
    return w, h, [v != 1 for v in d[4:]]        # 1 = closed; 2-5 are half open


def distance(seeds, w, h):
    """Cells to the next seed (diagonal steps count one)."""
    out = [1 << 30] * (w * h)
    q = collections.deque(i for i, v in enumerate(seeds) if v)
    for i in q:
        out[i] = 0
    while q:
        i = q.popleft()
        x, y, n = i % w, i // w, out[i] + 1
        for b in range(max(0, y - 1), min(h, y + 2)):
            for a in range(max(0, x - 1), min(w, x + 2)):
                if out[b * w + a] > n:
                    out[b * w + a] = n
                    q.append(b * w + a)
    return out


def under_objects(opl2, w, h, cell):
    """Cells below the placed objects (their boxes turned with them)."""
    o = pc_stage.parse_opl2(opl2)
    out = [False] * (w * h)
    for p in o['places']:
        x, y, z, ry = p[0], p[1], p[2], p[5]
        if (x, y, z) == (0.0, 0.0, 0.0) or not (0 <= x < w * cell and 0 <= z < h * cell):
            continue                            # templates the game copies from
        m = o['models'][p[9]]
        c, s = math.cos(ry), math.sin(ry)
        pts = [(x + a * c + b * s, z - a * s + b * c) for a in (m[0], m[4]) for b in (m[2], m[6])]
        x0, x1 = (int(f(q[0] for q in pts) / cell) for f in (min, max))
        z0, z1 = (int(f(q[1] for q in pts) / cell) for f in (min, max))
        for r in range(max(0, z0), min(h - 1, z1) + 1):
            for q in range(max(0, x0), min(w - 1, x1) + 1):
                out[r * w + q] = True
    return out


def room(cells, objects, s):
    """Cells between every vertex and the ground that must not move. cells, objects: the map's NoEnter and Opl2 files."""
    w, h, walk = walkable(cells)
    if (w, h) != (s.cx, s.cz):
        raise ValueError('%s: cells and terrain differ in size' % cells)
    objs = under_objects(open(objects, 'rb').read(), w, h, s.L['cell'])
    d = distance([a or b for a, b in zip(walk, objs)], w, h)
    out = []
    for z in range(h + 1):
        for x in range(w + 1):
            out.append(min(d[b * w + a] for b in (max(0, z - 1), min(h - 1, z)) for a in (max(0, x - 1), min(w - 1, x))))
    return out


def ramp(d, full):
    t = min(1.0, max(0.0, (d - KEEP) / full))
    return t * t * (3 - 2 * t)


def bump(x, z, seed):
    """Two-sided exponential value of deviation 1 (many small ones, few large ones, as in KOEI's)."""
    v = (x * 0x9E3779B1 ^ z * 0x85EBCA77 ^ seed * 0xC2B2AE3D) & 0xFFFFFFFF
    for m in (0x7FEB352D, 0x846CA68B):
        v = (v ^ v >> 15) * m & 0xFFFFFFFF
    v ^= v >> 16
    u = (v + 0.5) / (1 << 32) - 0.5
    return math.copysign(math.log(1 - 2 * abs(u)), -u) / -math.sqrt(2)


def roughen(ys, cx, cz, free, seed=0):
    """ys: heights on straight lines between the even points. -> new heights"""
    W, out = cx + 1, list(ys)

    def at(x, z):
        return ys[min(cz, max(0, z)) * W + min(cx, max(0, x))]

    def strength(x, z, i):
        k = ramp(free[i], BUMPS)
        if k:
            near = [at(x + a, z + b) for a in (-2, 0, 2) for b in (-2, 0, 2)]
            k *= min(1.0, (max(near) - min(near)) / RELIEF)
        return k

    def limit(v):
        return max(-MOST, min(MOST, v))

    for z in range(1, cz):
        for x in range(1, cx):
            if (x + z) & 1:
                i = z * W + x
                k = strength(x, z, i)
                if k:
                    a, b = (1, 0) if x & 1 else (0, 1)
                    l, r = at(x - a, z - b), at(x + a, z + b)
                    side = sum(at(x + p * a + q * b, z + p * b + q * a) for p in (-1, 1) for q in (-2, 2)) / 4 - (l + r) / 2
                    v = ALONG * (l + r - at(x - 3 * a, z - 3 * b) - at(x + 3 * a, z + 3 * b)) / 2 + ACROSS * side
                    out[i] = (l + r) / 2 * k + ys[i] * (1 - k) + k * limit(v + EDGE * bump(x, z, seed))
    for z in range(1, cz, 2):
        for x in range(1, cx, 2):
            i = z * W + x
            k = strength(x, z, i)
            if k:
                m = (ys[i - W - 1] + ys[i - W + 1] + ys[i + W - 1] + ys[i + W + 1]) / 4
                e = (out[i - 1] + out[i + 1] + out[i - W] + out[i + W]) / 4
                out[i] = ys[i] * (1 - k) + k * (m + limit(CENTRE * (e - m) + MID * bump(x, z, seed + 1)))
    return out


def take(ys, other, cx, cz, free, holes=()):
    """Blends into the heights of `other` (same grid, any offset). holes: cells of it without ground."""
    W = cx + 1
    near = [o - y for y, o, d in zip(ys, other, free) if d <= KEEP]
    off = statistics.median(near)
    if holes:
        seeds = [False] * (cx * cz)
        for i in holes:
            seeds[i] = True
        d = distance(seeds, cx, cz)
        free = [min(f, d[min(cz - 1, i // W) * cx + min(cx - 1, i % W)]) for i, f in enumerate(free)]
    out = []
    for y, o, d in zip(ys, other, free):
        k = ramp(d, TAKE)
        out.append(y + k * (o - off - y))
    return out, off


def store(s, ys):
    """Heights, normals and scale of the terrain. Points that did not move keep their height within a rounding step."""
    import sdf_compile
    top = 65535 if max(s.heights) > 4095 else 4095
    scale = s.L['hscale']
    if max(ys) / scale > top:
        scale = struct.unpack('<f', struct.pack('<f', max(ys) / top))[0]
        s.L['hscale'] = scale
        s.L.pop('_raw_hscale', None)
    s.heights = [min(top, max(0, int(v / scale + 0.5))) for v in ys]
    s.normals = sdf_compile.vertex_normals(s.cx, s.cz, s.L['cell'], s.heights, scale, s.cells)


def files(stage, nn):
    """Of an installed stage folder."""
    return os.path.join(stage, 'cell', 'stage%02d-NoEnter.celbin' % nn), os.path.join(stage, 'obj', 'S%02d-Opl2.bin' % nn)


def finish(cells, objects, nn, s, other=None):
    """s: terrain of map nn, changed in place: own bumps, or the hills of `other`, a finer terrain of the same map."""
    free = room(cells, objects, s)
    old = [h * s.L['hscale'] for h in s.heights]
    off = None
    if other is not None:
        ys, off = take(old, [h * other.L['hscale'] for h in other.heights], s.cx, s.cz, free,
                       [i for i, c in enumerate(other.cells) if not c & sdf.SOLID])
    else:
        top = max(old)                          # a new scale would round every height anew
        ys = [min(v, top) for v in roughen(old, s.cx, s.cz, free, nn)]
    store(s, ys)
    new = [h * s.L['hscale'] for h in s.heights]
    still = max([abs(a - b) for a, b, d in zip(old, new, free) if d <= KEEP])
    if still > 1.01 * s.L['hscale']:
        raise ValueError('stage%02d: walkable ground moved by %.1f' % (nn, still))
    moved = sorted(abs(a - b) for a, b in zip(old, new) if abs(a - b) > 1)
    return dict(points=len(old), moved=len(moved), half=round(moved[len(moved) // 2]) if moved else 0,
                most=round(moved[-1]) if moved else 0, offset=off and round(off), step=round(still, 2))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    stage, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    for nn in [int(a) for a in sys.argv[3:]] or range(24, 29):
        s = sdf.load(os.path.join(stage, 'ground', 'stage%02d.sdf' % nn))
        rep = finish(*files(stage, nn), nn, s)
        data = sdf.write(s)
        errs = sdf.check(sdf.parse(data), strict_cover=True)
        if errs:
            raise ValueError('stage%02d: %s' % (nn, '; '.join(errs[:3])))
        with open(os.path.join(out, 'stage%02d.sdf' % nn), 'wb') as f:
            f.write(data)
        print('stage%02d: %s' % (nn, rep))


if __name__ == '__main__':
    main()
