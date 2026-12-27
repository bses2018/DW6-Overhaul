"""Ground of a DW6 map from the player's own Warriors Orochi 3 Ultimate, in the colours DW6 gives that map.

    python -I tools/wo3u/stage_ground.py build <game folder> <NN> <base stageNN.sdf> <look> <out folder>
    python -I tools/wo3u/stage_ground.py info  <game folder> <NN>

NN = our file number: 28 Jie Ting, 1 Hu Lao Gate, 6 Chang Ban. <look> says which colours the ground gets: ps2:27 = the map picture
on the PS2 disc (Jie Ting), or a stageNNlow.g1t = the game's own distant ground. Writes stageNN.sdf, stageNN.g1t and
stageNNlow.g1t. Heights, triangles and solid cells are those of <base>, so nothing that stands on the ground moves.

How it works (docs/re/sm5mod_ps3maps.md 11): both games divide the map alike (two blend texels a cell), but Orochi 3 stores one
blend map for every set of three layers that meet. The draw records name the layers of each. We add the layers up again and
write them the way DW6 wants them: three layers a map, colour = share within the map, alpha = share of the map; all alphas
of a texel add up to 1. Standard library only.
"""
import array
import collections
import math
import os
import struct
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('stage', 'g1t', 'ps2')]
import g1t_dump  # noqa: E402
import ground_paint as gp  # noqa: E402
import sdf  # noqa: E402
import wo3u  # noqa: E402

ARCHIVE, TERRAIN, LAYERS = '002', 12337, 12263      # + stage number of Orochi 3
STAGES = {28: 16, 1: 21, 6: 6}
CELL, TEXEL = 250.0, 125.0
MIPS = {2048: 10, 1024: 9, 512: 8, 256: 7}           # as many sizes as KOEI's files have
WMIN = 24 / 255.0                                   # smaller shares are dropped, as in ground_paint.py
# How KOEI turned the PS2's map pictures into the PC's grounds, fitted on 17 maps that have both (27,200 points): brightness =
# 0.37 x + 56; tone (colour / brightness - 1) of red, green and blue = factor x + shift, that is paler, but warmer.
PS2_TO_PC = (0.37, 56.0)
PS2_TONE = ((0.57, 0.04), (0.84, 0.0), (0.55, -0.13))
# Orochi 3 stores one layer a texel, without transitions, and leaves the rest to its shader. DW6 needs soft borders: a mean over
# EDGE texels to each side (twice) rounds the squares off, the power makes the borders firm again.
EDGE, FIRM = 2, 1.6
CALM = 0.5                                          # how far stray tones inside a layer are drawn to its mean tone


# ---------------------------------------------------------------- reading Orochi 3
def textures(b):
    """-> [(width, format, offset of the blocks, mips)]"""
    off, n = struct.unpack_from('<2I', b, 12)
    out = []
    for k in range(n):
        q = off + struct.unpack_from('<I', b, off + 4 * k)[0]
        if b[q + 2] & 15 != b[q + 2] >> 4 or struct.unpack_from('<I', b, q + 8)[0] != 12:
            raise ValueError('texture %d has another layout' % k)
        out.append((1 << (b[q + 2] & 15), b[q + 1], q + 20, b[q] >> 4))
    return out


def read_terrain(game, stage):
    d = wo3u.read_entry(game, ARCHIVE, TERRAIN + stage)
    o, s = struct.unpack_from('<2I', d, 4)
    p = d[o:o + s]
    if p[:8] != b'KFTK0620':
        raise ValueError('stage %d: not a terrain' % stage)
    n = struct.unpack_from('<I', p, 0x24)[0]
    layers = []
    for k in range(n):
        tex, _normal, _kind, _a, _b, su, sv = struct.unpack_from('<3H2B2f', p, 0xB0 + 32 * k)
        layers.append((tex, 1 / abs(su) / CELL, 1 / abs(sv) / CELL))        # cells a repeat, as in DW6's SDFX
    bank = p.index(b'GT1G0600')
    return p, layers, p[bank:]


def channels(p, n, maps):
    """The layer of every colour channel, from the draw records: {(map, channel): layer}"""
    votes = collections.defaultdict(collections.Counter)
    o, end = 0x170, p.index(b'GT1G0600')
    while o + 24 <= end:
        b = p[o:o + 8]
        k = b[4]
        if b[7] == 255 and k in (1, 2) and b[5] < n and (b[6] < n if k == 2 else b[6] == 255) and b[3] < maps:
            _v, count, _s, faces = struct.unpack_from('<4I', p, o + 8)
            if count and faces and max(count, faces) < 1 << 20:
                way = b[0] & 3
                if b[1] in (0x21, 0x23) and k == 2 and way:         # two layers at a time: R + G, G + B, B + R
                    votes[b[3], way - 1][b[5]] += faces
                    votes[b[3], way % 3][b[6]] += faces
                elif b[1] in (0x10, 0x12) and k == 1 and way < 3:    # one at a time, where more than three meet
                    votes[b[3], way][b[5]] += faces
                o += 24
                continue
        o += 4
    out = {}
    for key, c in votes.items():
        (layer, a), rest = c.most_common(1)[0], sum(c.values())
        if a < 0.95 * rest:
            raise ValueError('blend map %d channel %d is not clear: %s' % (key + (dict(c),)))
        out[key] = layer
    return out


def shares(bank, chan, n, w, h):
    """-> n lists of w x h shares (0-1, together 1) and the part of the texels no map covers"""
    out = [[0.0] * (w * h) for _ in range(n)]
    for m, (size, fmt, at, _) in enumerate(textures(bank)):
        mine = [(c, chan[m, c]) for c in range(3) if (m, c) in chan]
        if not mine:
            continue
        if fmt != 0x59 or w > size or h > size:
            raise ValueError('blend map %d: format %#x, size %d' % (m, fmt, size))
        px = bytearray(size * 4 * 4)
        for by in range(0, h, 4):
            for bx in range(0, w, 4):
                q = at + 8 * (by // 4 * (size // 4) + bx // 4)
                g1t_dump.color_block(bank[q:q + 8], px, size, bx, 0, alpha=None, dxt1=True)
            for y in range(min(4, h - by)):
                row = 4 * y * size
                for c, layer in mine:
                    t, o = out[layer], (by + y) * w
                    for x, v in enumerate(px[row + c:row + 4 * w:4]):
                        if v > 7 and v / 255.0 > t[o + x]:
                            t[o + x] = v / 255.0
    bare = [i for i in range(w * h) if sum(t[i] for t in out) < 0.2]
    todo, start = set(bare), len(bare)
    while todo:                                     # rare gaps take the ground next to them
        done = []
        for i in todo:
            x, y = i % w, i // w
            near = [j for j, ok in ((i - 1, x), (i + 1, x < w - 1), (i - w, y), (i + w, y < h - 1)) if ok and j not in todo]
            if near:
                done.append((i, [sum(t[j] for j in near) / len(near) for t in out]))
        if not done:
            raise ValueError('the blend maps are empty')
        for i, v in done:
            for t, u in zip(out, v):
                t[i] = u
            todo.discard(i)
    out = [[max(0.0, v) ** FIRM for v in soft(t, w, h, EDGE)] if any(t) else t for t in out]
    for i in range(w * h):
        s = sum(t[i] for t in out)
        v = [t[i] / s for t in out]
        v = [u if u >= WMIN else 0.0 for u in v]
        s = sum(v)
        for t, u in zip(out, v):
            t[i] = u / s
    return out, start / (w * h)


# ---------------------------------------------------------------- colours
def dxt5_decode(w, h, d, at=0):
    out = bytearray(w * h * 4)
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            b = d[at:at + 16]
            at += 16
            a0, a1 = b[0], b[1]
            pal = [a0, a1] + ([((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)] if a0 > a1 else
                              [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255])
            bits = int.from_bytes(b[2:8], 'little')
            g1t_dump.color_block(b[8:], out, w, x, y, alpha=[pal[bits >> 3 * i & 7] for i in range(16)], dxt1=False)
    return out


def mip(d, size, k):
    at = 0
    for _ in range(k):
        at += size * size
        size //= 2
    return size, dxt5_decode(size, size, d, at)


def mean(px):
    return [sum(px[c::4]) / (len(px) // 4) for c in range(4)]


def look(spec, w, h):
    """-> w x h colours (map from corner to corner)"""
    if spec.startswith('ps2:'):
        import briefing
        tw, th, tex = briefing.ps2_tim2(int(spec[4:]))

        def get(x, y):
            c = tex[y * tw + x][:3]
            lum = max(1.0, 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
            k, b = PS2_TO_PC
            return [max(0.0, (k * lum + b) * (1 + f * (v / lum - 1) + t)) for v, (f, t) in zip(c, PS2_TONE)]
    else:
        d = open(spec, 'rb').read()
        _, fid, tw, th, _, at, _ = gp.g1t_entries(d)[0]
        if (fid, tw, th) != (8, 2048, 2048):
            raise ValueError('%s: not a distant ground' % spec)
        tw, px = mip(d[at + 4:] if struct.unpack_from('<I', d, at)[0] == 4 else d[at:], 2048, 3)
        th = tw
        get = lambda x, y: px[4 * (y * tw + x):4 * (y * tw + x) + 3]  # noqa: E731
    return [get(min(tw - 1, int((x + .5) * tw / w)), min(th - 1, int((y + .5) * th / h))) for y in range(h) for x in range(w)]


def solve(a, b):
    n = len(b)
    m = [list(r) + [v] for r, v in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        for r in range(n):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [u - f * v for u, v in zip(m[r], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def targets(share, ref, n):
    """The colour of every layer so that the mix looks like ref: least squares, held near the mean colour under the layer."""
    a = [[0.0] * n for _ in range(n)]
    b = [[0.0] * n for _ in range(3)]
    for i, col in enumerate(ref):
        on = [(k, share[k][i]) for k in range(n) if share[k][i]]
        for k, v in on:
            for j, u in on:
                a[k][j] += v * u
            for c in range(3):
                b[c][k] += v * col[c]
    tot = [sum(r) for r in a]
    out = []
    for c in range(3):
        m = [b[c][k] / (tot[k] or 1) for k in range(n)]
        r = [[a[k][j] + (0.3 * tot[k] + 1e-6 if j == k else 0) for j in range(n)] for k in range(n)]
        out.append(solve(r, [b[c][k] + 0.3 * tot[k] * m[k] + 1e-6 * m[k] for k in range(n)]))
    return [[out[c][k] for c in range(3)] for k in range(n)]


def natural(goal, was):
    """Half way to the wanted colour: the full brightness, but only half of the tone, so grass stays grass; tint() does the rest."""
    lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]  # noqa: E731
    f = lum(goal) / max(1.0, lum(was))
    return [0.5 * g + 0.5 * w * f for g, w in zip(goal, was)]


def soft(v, w, h, r, times=2):
    """Box mean over 2r + 1 points, shrinking at the edges."""
    for _ in range(times):
        for dim in (0, 1):
            n, m = (w, h) if dim == 0 else (h, w)
            out = [0.0] * (w * h)
            for j in range(m):
                line = v[j * w:j * w + w] if dim == 0 else v[j::w]
                acc = [0.0]
                for u in line:
                    acc.append(acc[-1] + u)
                line = [(acc[min(n, i + r + 1)] - acc[max(0, i - r)]) / (min(n, i + r + 1) - max(0, i - r)) for i in range(n)]
                if dim == 0:
                    out[j * w:j * w + w] = line
                else:
                    out[j::w] = line
            v = out
    return v


def tint(s, share, ref, colours, n, w):
    """Large-scale colours of DW6 on top of the painting: the terrain's own vertex colours, times wanted / painted, both
    softened over about 2,000 units.  They work near and far alike."""
    cx, cz = s.cx, s.cz
    ratio = []
    for c in range(3):
        have = [0.0] * (cx * cz)
        for k in range(n):
            f, t = colours[k][c], share[k]
            have = [a + f * t[2 * z * w + 2 * x] for a, (z, x) in zip(have, ((z, x) for z in range(cz) for x in range(cx)))]
        want = [ref[2 * z * w + 2 * x][c] for z in range(cz) for x in range(cx)]
        ratio.append([min(1.6, max(0.6, a / b)) for a, b in zip(soft(want, cx, cz, 5), soft(have, cx, cz, 5))])
    out, full = [], 0
    for i, v in enumerate(s.rgba):
        z, x = divmod(i, cx + 1)
        j = min(z, cz - 1) * cx + min(x, cx - 1)
        r = [v[c] * ratio[c][j] for c in range(3)]
        full += max(r) > 255
        top = max(1.0, max(r) / 255)                    # too bright: darker, but in the right tone
        out.append(bytes([int(u / top + 0.5) for u in r]) + v[3:4])
    s.rgba = out
    return full / len(out)


def recolour(d, gain, goal, calm=CALM):
    """Multiply the colours of DXT5 blocks and draw stray tones (pink soil, violet stones) towards the tone of the layer at the
    same brightness. Only the two end colours of each block change, the detail stays bit for bit."""
    lum = lambda r, g, b: 0.299 * r + 0.587 * g + 0.114 * b  # noqa: E731
    tone = [v / max(1.0, lum(*goal)) for v in goal]
    lut = []
    for v in range(65536):
        c = [(v >> 11) * 255 / 31 * gain[0], (v >> 5 & 63) * 255 / 63 * gain[1], (v & 31) * 255 / 31 * gain[2]]
        l = lum(*c)
        r, g, b = [(1 - calm) * x + calm * l * t for x, t in zip(c, tone)]
        lut.append(min(31, int(r * 31 / 255 + .5)) << 11 | min(63, int(g * 63 / 255 + .5)) << 5 | min(31, int(b * 31 / 255 + .5)))
    a = array.array('H', d)
    for k in (4, 5):
        a[k::8] = array.array('H', map(lut.__getitem__, a[k::8]))
    return a.tobytes()


# ---------------------------------------------------------------- writing DW6
def g1t(items, tail=None):
    """[(format, size, mips, blocks)] -> GT1G0500"""
    n = len(items)
    table, body, offs = 0x1C + 4 * n, b'', []
    for fmt, size, nm, data in items:
        # The game reads the textures one behind the other, without the table: a wrong length ends in a crash.
        if len(data) != sum((size >> k) ** 2 for k in range(nm)):
            raise ValueError('texture of %d: %d bytes for %d sizes' % (size, len(data), nm))
        offs.append(4 * n + len(body))
        lg = size.bit_length() - 1
        body += bytes((nm << 4, fmt, lg << 4 | lg, 0)) + (tail or (b'\0\x10\x11\0' if fmt == 8 else b'\x11\x11\x21\0')) + data
    total = table + 4 * n + len(body)
    return b'GT1G0500' + struct.pack('<3I', total, table, n) + bytes(table - 20) + struct.pack('<%dI' % n, *offs) + body


def distant(share, n, w, h, layers, tex, cx, cz, size=2048):
    """The same mix over the whole map, as KOEI's own: distant colour = mix of the layers, alpha too."""
    img = []
    for (_, tu, _), (s, d) in zip(layers, tex):
        k = max(0, round(math.log2((cx + cz) / 2 / size / (tu / s))))
        img.append((tu,) + mip(d, s, k))
    out = bytearray(size * size * 4)
    fx = [min(w - 1.001, max(0.0, (x + .5) * w / size - .5)) for x in range(size)]
    xi = [(int(f), f - int(f)) for f in fx]
    cols = [[int((x + .5) * cx / size / tu * s) % s for x in range(size)] for tu, s, _ in img]
    for y in range(size):
        f = min(h - 1.001, max(0.0, (y + .5) * h / size - .5))
        y0, t = int(f), f - int(f)
        r = [0.0] * (4 * size)
        for k in range(n):
            a, b = share[k][y0 * w:y0 * w + w], share[k][y0 * w + w:y0 * w + 2 * w]
            if not any(a) and not any(b):
                continue
            v = [p + (q - p) * t for p, q in zip(a, b)]
            tu, s, px = img[k]
            base, col = int((y + .5) * cz / size / tu * s) % s * s, cols[k]
            for x, (i, g) in enumerate(xi):
                u = v[i] + (v[i + 1] - v[i]) * g
                if u:
                    q, o = 4 * (base + col[x]), 4 * x
                    r[o] += u * px[q]
                    r[o + 1] += u * px[q + 1]
                    r[o + 2] += u * px[q + 2]
                    r[o + 3] += u * px[q + 3]
        out[4 * size * y:4 * size * (y + 1)] = bytes(min(255, int(v + .5)) for v in r)
    return out


def cell_bits(img, n, cx, cz, size):
    """Layers of every cell from the finished blend maps: those with a share in the 4 x 4 texels around it."""
    row = []
    for y in range(size):
        r = []
        for x in range(size):
            o, m = 4 * (y * size + x), 0
            for k in range(n):
                if img[k // 3][o + 3] > 8 and img[k // 3][o + k % 3] > 8:
                    m |= 1 << k
            r.append(m)
        row.append([r[max(0, 2 * x - 1)] | r[2 * x] | r[2 * x + 1] | r[min(size - 1, 2 * x + 2)] for x in range(cx)])
    return [row[max(0, 2 * z - 1)][x] | row[2 * z][x] | row[2 * z + 1][x] | row[min(size - 1, 2 * z + 2)][x]
            for z in range(cz) for x in range(cx)]


def build(game, nn, base, spec, out):
    stage = STAGES[nn]
    s = sdf.load(base)
    if spec.startswith('ps2:') and len(s.layers) != 12:
        raise ValueError('%s has a ground of another game already; it must be the one made from the PS2 disc' % base)
    cx, cz, w, h = s.cx, s.cz, 2 * s.cx, 2 * s.cz
    p, layers, bank = read_terrain(game, stage)
    n = len(layers)
    chan = channels(p, n, len(textures(bank)))
    share, bare = shares(bank, chan, n, w, h)
    print('stage%02d from Orochi 3 stage %d: shares %s, gaps %.2f %%' % (
        nn, stage, ['%.3f' % (sum(t) / (w * h)) for t in share], 100 * bare))
    ref = look(spec, w, h)
    want = targets(share, ref, n)
    d = wo3u.read_entry(game, ARCHIVE, LAYERS + stage)
    bank2, tex, colours = textures(d), [], []
    for (t, tu, tv), goal in zip(layers, want):
        size, fmt, at, nm = bank2[t]
        if fmt != 0x5B:
            raise ValueError('layer %d has format %#x' % (t, fmt))
        if nm < MIPS[size]:
            raise ValueError('layer %d has %d sizes, DW6 needs %d' % (t, nm, MIPS[size]))
        end = at + sum((size >> k) ** 2 for k in range(MIPS[size]))
        blocks, small = d[at:end], size.bit_length() - 1 - 6
        was = mean(mip(blocks, size, small)[1])
        goal = natural(goal, was)
        gain = [min(2.0, max(0.5, g / max(1.0, v))) for g, v in zip(goal, was)]
        new = recolour(blocks, gain, goal)
        now = mean(mip(new, size, small)[1])
        gain = [g * min(1.2, max(0.8, a / max(1.0, b))) for g, a, b in zip(gain, goal, now)]     # what the limits cut off
        new = recolour(blocks, gain, goal)
        print('   layer %d: %d, %g cells, colour %s -> %s (wanted %s)' % (
            len(tex), size, tu, [round(v) for v in was[:3]], [round(v) for v in mean(mip(new, size, small)[1])[:3]],
            [round(v) for v in goal]))
        colours.append(mean(mip(new, size, small)[1]))
        tex.append((size, new))
    size = 1 << math.ceil(math.log2(max(w, h)))
    img = gp.blend_images(share, n, w, h, size)
    nm = MIPS
    items = [(8, sz, nm[sz], b[:sum((sz >> i) ** 2 for i in range(nm[sz]))]) for sz, b in tex]
    items += [(7, size, nm[size], b''.join(gp.encode('dxt3', *lv) for lv in gp.mips(size, size, px, nm[size]))) for px in img]
    bank3 = g1t(items)
    lo = distant(share, n, w, h, layers, tex, cx, cz)
    lblocks = b''.join(gp.encode('dxt5', *lv) for lv in gp.mips(2048, 2048, lo, 10))
    low = g1t([(8, 2048, 10, lblocks)], b'\x11\x11\x21\0')

    # terrain: only what belongs to the painting changes
    print('   vertex colours at their limit: %.1f %%' % (100 * tint(s, share, ref, colours, n, w)))
    dec = [gp.dxt3_decode(size, size, gp_blocks(bank3, n + m)) for m in range(len(img))]
    bits = cell_bits(dec, n, cx, cz, size)
    if not all(bits):
        raise ValueError('cells without a layer')
    s.cells = [c & 0xF000 | b for c, b in zip(s.cells, bits)]
    s.layers = [(k, tu, tv, 0x100) for k, (_, tu, tv) in enumerate(layers)]
    s._x_raw = None
    s.L['tex_w'] = s.L['tex_h'] = size // 2
    s.B, s._b_raw = (size, size, 1.0, 1.0, n), None
    q = s.pv - 1
    s.patch_layers = []
    for pz in range(cz // q):
        for px in range(cx // q):
            m = 0
            for z in range(pz * q, pz * q + q):
                for v in bits[z * cx + px * q:z * cx + px * q + q]:
                    m |= v
            s.patch_layers.append(tuple(k for k in range(n) if m >> k & 1))
    data = sdf.write(s)
    errs = sdf.check(sdf.parse(data), strict_cover=True)
    if errs:
        raise ValueError('; '.join(errs[:3]))
    os.makedirs(out, exist_ok=True)
    for name, blob in (('stage%02d.sdf', data), ('stage%02d.g1t', bank3), ('stage%02dlow.g1t', low)):
        with open(os.path.join(out, name % nn), 'wb') as f:
            f.write(blob)


def gp_blocks(g, k):
    e = gp.g1t_entries(g)[k]
    return g[e[5]:e[5] + e[2] * e[3]]


def main():
    a = sys.argv[1:]
    if len(a) == 6 and a[0] == 'build':
        build(a[1], int(a[2]), a[3], a[4], a[5])
    elif len(a) == 3 and a[0] == 'info':
        p, layers, bank = read_terrain(a[1], STAGES[int(a[2])])
        print('layers (texture, cells a repeat)', layers)
        print('channels', dict(sorted(channels(p, len(layers), len(textures(bank))).items())), 'blend maps', len(textures(bank)))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
