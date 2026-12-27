"""Write a DW6 PC weapon G1T (GT1G0500, one texture) from a PS2 TIM2 weapon texture or a PNG (stdlib only).

    python -I g1t_write.py <src> <out.g1t> [--size WxH | --scale N | --native] [--filter lanczos3|bicubic]
                           [--format dxt5|rgba8] [--spec-alpha A] [--png preview.png]
        src = ps2:<entry> (TIM2, e.g. ps2:869) or an 8-bit RGB/RGBA PNG (alpha 0-255 written as is)

Defaults copy the stock weapon G1T: 256x256 DXT5 with 7 mip levels down to 4x4 (87,420 bytes, header
bytes identical to W093_Bachou0.g1t apart from the pixel data).

Alpha. The PC weapon pixel shader (ActionRSTD, extracted/shaders/0x9FB4F212.ps_2_0.asm) reads the texture
alpha twice through the constant vSAMap: opacity = sat(a*vSAMap.y + vSAMap.z) and specular mask =
sat(a*vSAMap.w + vSAMap.x). Stock textures keep the PS2 convention: cut-out/translucent texels use 0..128
(128 = opaque) and only appear on alpha submeshes (flag 0x08); opaque texels sit at 128..224 (median about
144), the part above 128 scaling the specular highlight. So a PS2 alpha byte (0..0x80) is written unscaled,
and fully opaque PS2 texels get --spec-alpha (default 144, the stock median; 128 = no specular).
tim2png.py doubles PS2 alpha for PNG viewing; this tool reads the raw value instead.

Upscaling: separable Lanczos-3 (or Catmull-Rom bicubic) on premultiplied colour, edges clamped like the PS2
(CLAMP_1 = 5), results clamped to 0..255. Mips: 2x2 box filter on premultiplied colour.
"""
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
STOCK = os.path.join(ROOT, 'extracted', 'pc', 'action', 'weapon', 'model')

# --------------------------------------------------------------------------------------------- input


def ps2_texture(entry):
    """(w, h, [(r, g, b, a_raw)]) of a PS2 TIM2 entry with the raw PS2 alpha (0x80 = opaque)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
    import ps2fmt
    import tim2png
    d = ps2fmt.load(entry)
    s = d.find(b'TIM2')
    if s < 0:
        raise ValueError('entry %d: no TIM2' % entry)
    saved = tim2png._a
    tim2png._a = lambda v: v  # raw alpha, not tim2png's 2x display scaling
    try:
        w, h, rgba, info = next(tim2png.pictures(d[s:]))
    finally:
        tim2png._a = saved
    return w, h, [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)]


def ps2_alpha(entry):
    """(w, h, raw PS2 alpha per texel) for the converter's opaque/alpha split (alpha < 0x80 = translucent)."""
    w, h, px = ps2_texture(entry)
    return w, h, [p[3] for p in px]


def read_png(path):
    d = open(path, 'rb').read()
    if d[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG')
    p, idat = 8, b''
    while p < len(d):
        n, t = struct.unpack_from('>I4s', d, p)
        body = d[p + 8:p + 8 + n]
        if t == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body)
        elif t == b'IDAT':
            idat += body
        p += 12 + n
    if depth != 8 or ctype not in (2, 6) or inter:
        raise ValueError('only 8-bit RGB/RGBA non-interlaced PNG')
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, o = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[o]
        line = bytearray(raw[o + 1:o + 1 + stride])
        o += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    px = []
    for line in rows:
        for x in range(w):
            q = line[x * bpp:(x + 1) * bpp]
            px.append(tuple(q) + ((255,) if bpp == 3 else ()))
    return w, h, px


def write_png(path, w, h, px):
    """px: w*h RGBA 4-tuples (the header always says colour type 6; RGB tuples would make a malformed file)."""
    if len(px) != w * h or any(len(px[i]) != 4 for i in (0, -1)):
        raise ValueError('write_png: need %d RGBA pixels' % (w * h))
    raw = b''.join(b'\0' + bytes(c for p in px[y * w:(y + 1) * w] for c in p) for y in range(h))

    def chunk(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xFFFFFFFF)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))

# --------------------------------------------------------------------------------------------- resample


def _lanczos3(x):
    if x == 0:
        return 1.0
    if abs(x) >= 3:
        return 0.0
    px = math.pi * x
    return 3 * math.sin(px) * math.sin(px / 3) / (px * px)


def _catmull_rom(x):
    x = abs(x)
    if x < 1:
        return 1.5 * x ** 3 - 2.5 * x ** 2 + 1
    if x < 2:
        return -0.5 * x ** 3 + 2.5 * x ** 2 - 4 * x + 2
    return 0.0


FILTERS = {'lanczos3': (_lanczos3, 3), 'bicubic': (_catmull_rom, 2)}


def _weights(n_in, n_out, kern, support):
    scale = max(1.0, n_in / n_out)  # widen the kernel when shrinking
    out = []
    for o in range(n_out):
        c = (o + 0.5) * n_in / n_out - 0.5
        lo, hi = int(math.floor(c - support * scale)) + 1, int(math.floor(c + support * scale))
        taps = [(min(n_in - 1, max(0, i)), kern((i - c) / scale)) for i in range(lo, hi + 1)]
        s = sum(t[1] for t in taps)
        out.append([(i, wt / s) for i, wt in taps if wt])
    return out


def _resample_axis(img, w, h, nw, nh, kern, support, horizontal):
    """img: list of rows of channel tuples."""
    if horizontal:
        ws = _weights(w, nw, kern, support)
        return [[tuple(sum(row[i][c] * wt for i, wt in wl) for c in range(len(row[0]))) for wl in ws] for row in img]
    ws = _weights(h, nh, kern, support)
    nc = len(img[0][0])
    return [[tuple(sum(img[i][x][c] * wt for i, wt in wl) for c in range(nc)) for x in range(w)] for wl in ws]


def to_premul(px, opaque):
    """(r*o, g*o, b*o, o, r, g, b, a) with o = opacity (a / opaque, clamped)."""
    out = []
    for r, g, b, a in px:
        o = min(1.0, a / opaque)
        out.append((r * o, g * o, b * o, o, r, g, b, a))
    return out


def from_premul(img, opaque):
    out = []
    for row in img:
        for q in row:
            o = q[3]
            if o > 1e-3:
                rgb = (q[0] / o, q[1] / o, q[2] / o)
            else:
                rgb = q[4:7]
            out.append(tuple(max(0, min(255, int(round(v)))) for v in rgb) + (max(0, min(255, int(round(q[7])))),))
    return out


def resample(w, h, px, nw, nh, filt='lanczos3', opaque=128):
    kern, support = FILTERS[filt]
    img = [to_premul(px[y * w:(y + 1) * w], opaque) for y in range(h)]
    img = _resample_axis(img, w, h, nw, h, kern, support, True)
    img = _resample_axis(img, nw, h, nw, nh, kern, support, False)
    return from_premul(img, opaque)


def mip_chain(w, h, px, opaque, min_dim=4):
    levels = [(w, h, px)]
    while min(w, h) > min_dim:
        nw, nh = w // 2, h // 2
        pm = to_premul(px, opaque)
        rows = []
        for y in range(nh):
            row = []
            for x in range(nw):
                qs = [pm[(2 * y + dy) * w + 2 * x + dx] for dy in (0, 1) for dx in (0, 1)]
                row.append(tuple(sum(q[c] for q in qs) / 4 for c in range(8)))
            rows.append(row)
        w, h, px = nw, nh, from_premul(rows, opaque)
        levels.append((w, h, px))
    return levels

# --------------------------------------------------------------------------------------------- DXT5


def _fit(cols, r0, g0, b0, r1, g1, b1):
    """(error, colour 0, colour 1, 16 indices) with these ends.  Written out by hand: it runs 100,000 times for one page.
    sum() where x + y + z would do, ** 2 where x * x would: they round differently, and the pages must stay the same."""
    c0 = ((max(0, min(255, round(r0))) * 31 + 127) // 255 << 11 | (max(0, min(255, round(g0))) * 63 + 127) // 255 << 5
          | (max(0, min(255, round(b0))) * 31 + 127) // 255)
    c1 = ((max(0, min(255, round(r1))) * 31 + 127) // 255 << 11 | (max(0, min(255, round(g1))) * 63 + 127) // 255 << 5
          | (max(0, min(255, round(b1))) * 31 + 127) // 255)
    if c0 < c1:
        c0, c1 = c1, c0
    r, g, b = c0 >> 11, c0 >> 5 & 63, c0 & 31
    r0, g0, b0 = r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2
    idx, err = [], 0.0
    if c0 == c1:
        for r, g, b in cols:
            r -= r0
            g -= g0
            b -= b0
            err += sum((r ** 2, g ** 2, b ** 2))
        return err, c0, c1, [0] * 16
    r, g, b = c1 >> 11, c1 >> 5 & 63, c1 & 31
    r1, g1, b1 = r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2
    r2, g2, b2 = (2 * r0 + r1) / 3, (2 * g0 + g1) / 3, (2 * b0 + b1) / 3
    r3, g3, b3 = (r0 + 2 * r1) / 3, (g0 + 2 * g1) / 3, (b0 + 2 * b1) / 3
    for r, g, b in cols:
        x, y, z = r - r0, g - g0, b - b0
        best, i = sum((x ** 2, y ** 2, z ** 2)), 0
        x, y, z = r - r1, g - g1, b - b1
        d = sum((x ** 2, y ** 2, z ** 2))
        if d < best:
            best, i = d, 1
        x, y, z = r - r2, g - g2, b - b2
        d = sum((x ** 2, y ** 2, z ** 2))
        if d < best:
            best, i = d, 2
        x, y, z = r - r3, g - g3, b - b3
        d = sum((x ** 2, y ** 2, z ** 2))
        if d < best:
            best, i = d, 3
        idx.append(i)
        err += best
    return err, c0, c1, idx


SHARE = 1.0, 0.0, 2 / 3, 1 / 3


def _color_block(cols):
    red, green, blue = zip(*cols)
    mr, mg, mb = sum(red) / 16, sum(green) / 16, sum(blue) / 16
    away = [(r - mr, g - mg, b - mb) for r, g, b in cols]
    rr, rg, rb = sum([r * r for r, _, _ in away]), sum([r * g for r, g, _ in away]), sum([r * b for r, _, b in away])
    gg, gb, bb = sum([g * g for _, g, _ in away]), sum([g * b for _, g, b in away]), sum([b * b for _, _, b in away])
    x = y = z = 1.0
    for _ in range(6):
        x, y, z = sum((rr * x, rg * y, rb * z)), sum((rg * x, gg * y, gb * z)), sum((rb * x, gb * y, bb * z))
        n = math.sqrt(sum((x * x, y * y, z * z)))
        if n < 1e-9:
            x = y = z = 0.577
            break
        x, y, z = x / n, y / n, z / n
    along = [sum((r * x, g * y, b * z)) for r, g, b in away]
    lo, hi = min(along), max(along)
    best = _fit(cols, mr + hi * x, mg + hi * y, mb + hi * z, mr + lo * x, mg + lo * y, mb + lo * z)
    # least-squares refinement of the endpoints from the chosen indices
    for _ in range(2):
        near = [SHARE[i] for i in best[3]]
        far = [1 - a for a in near]
        aa, bb, ab = sum([a * a for a in near]), sum([a ** 2 for a in far]), sum([a * b for a, b in zip(near, far)])
        det = aa * bb - ab * ab
        if abs(det) < 1e-9:
            break
        r0, g0, b0 = (sum([a * c for a, c in zip(near, x)]) for x in (red, green, blue))
        r1, g1, b1 = (sum([a * c for a, c in zip(far, x)]) for x in (red, green, blue))
        cand = _fit(cols, (bb * r0 - ab * r1) / det, (bb * g0 - ab * g1) / det, (bb * b0 - ab * b1) / det,
                    (aa * r1 - ab * r0) / det, (aa * g1 - ab * g0) / det, (aa * b1 - ab * b0) / det)
        if cand[0] < best[0]:
            best = cand
        else:
            break
    _, c0, c1, idx = best
    bits = 0
    for i, x in enumerate(idx):
        bits |= x << (2 * i)
    return struct.pack('<HHI', c0, c1, bits)


def _alpha_block(al):
    a0, a1 = max(al), min(al)
    if a0 == a1:
        return bytes((a0, a1)) + b'\0' * 6
    pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    bits = 0
    for i, a in enumerate(al):
        ds = [abs(a - p) for p in pal]
        bits |= ds.index(min(ds)) << (3 * i)
    return bytes((a0, a1)) + bits.to_bytes(6, 'little')


def encode_dxt5(w, h, px):
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = [px[min(h - 1, by + y) * w + min(w - 1, bx + x)] for y in range(4) for x in range(4)]
            out += _alpha_block([p[3] for p in blk]) + _color_block([p[:3] for p in blk])
    return bytes(out)

# --------------------------------------------------------------------------------------------- G1T


def build_g1t(levels, fmt='dxt5'):
    w, h, _ = levels[0]
    if w & (w - 1) or h & (h - 1):
        raise ValueError('texture size must be a power of two')
    fid = {'dxt5': 0x08, 'rgba8': 0x01}[fmt]
    data = b''
    for lw, lh, px in levels:
        data += encode_dxt5(lw, lh, px) if fmt == 'dxt5' else bytes(c for p in px for c in p)
    tex = bytes((len(levels) << 4, fid, (int(math.log2(h)) << 4) | int(math.log2(w)), 0)) + b'\x00\x10\x21\x00' + data
    body = struct.pack('<I', 4) + tex                   # offset table (relative to 0x20), then the texture
    hdr = b'GT1G0500' + struct.pack('<6I', 0x20 + len(body), 0x20, 1, 0, 0, 1)
    return hdr + body


def psnr(a, b, chans=(0, 1, 2)):
    se = sum((p[c] - q[c]) ** 2 for p, q in zip(a, b) for c in chans)
    mse = se / (len(a) * len(chans))
    return float('inf') if mse == 0 else 10 * math.log10(255 * 255 / mse)


def convert(src, size=None, scale=None, native=False, filt='lanczos3', fmt='dxt5', spec_alpha=144, preview=None):
    if src.startswith('ps2:'):
        w, h, px = ps2_texture(int(src[4:]))
        # PS2 alpha: 0..0x80 = opacity; fully opaque texels carry the specular mask value
        px = [(r, g, b, spec_alpha if a >= 0x80 else a) for r, g, b, a in px]
    else:
        w, h, px = read_png(src)
    if native:
        nw, nh = w, h
    elif scale:
        nw, nh = w * scale, h * scale
    elif size:
        nw, nh = size
    else:
        nw, nh = 256, 256
    out = resample(w, h, px, nw, nh, filt) if (nw, nh) != (w, h) else px
    levels = mip_chain(nw, nh, out, 128)
    g1t = build_g1t(levels, fmt)
    if preview:
        write_png(preview, nw, nh, out)
    rep = {'src': (w, h), 'out': (nw, nh), 'mips': len(levels), 'bytes': len(g1t)}
    # validate: decode our file with the existing reader and compare with what was encoded
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'g1t'))
    import g1t_dump
    i, fid, name, tw, th, data = next(g1t_dump.textures(g1t))
    dec = g1t_dump.decode(name, tw, th, data)
    decpx = [tuple(dec[k:k + 4]) for k in range(0, len(dec), 4)]
    rep['psnr_rgb_db'] = round(psnr(out, decpx), 2)
    rep['psnr_alpha_db'] = round(psnr(out, decpx, (3,)), 2)
    return g1t, rep


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return
    src, out = a[0], a[1]

    def opt(name, default=None):
        return a[a.index(name) + 1] if name in a else default
    size = tuple(int(x) for x in opt('--size').split('x')) if opt('--size') else None
    g1t, rep = convert(src, size=size, scale=int(opt('--scale', 0)) or None, native='--native' in a,
                       filt=opt('--filter', 'lanczos3'), fmt=opt('--format', 'dxt5'),
                       spec_alpha=int(opt('--spec-alpha', 144)), preview=opt('--png'))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, 'wb').write(g1t)
    print(out, rep)


if __name__ == '__main__':
    main()
