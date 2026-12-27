"""Diao Chan's evolved outfit: a covered one of our own.

  python -I tools/outfits/diaochan_evolved.py <Warriors Orochi 3 Ultimate> <extracted/pc> <out mods folder>
                                              [--repaint [--textures <mods/textures with the upscaled pack>] [--preview <.png>]]

Her transformed form in Dynasty Warriors: Strikeforce (and in Warriors Orochi 3) is a bare body with painted flames.  Here
she has the face and the loose silver hair of that form and wears a long gown with a shawl and wide sleeves, made from two of
her other costumes in Warriors Orochi 3 Ultimate, with the flames of that form rising from its hems: diaochan_gown.py.

If that cannot be made, or with --repaint, she wears her own costume of Dynasty Warriors 6 in the same colours instead.  Waist
and thighs, bare in the costume, are silk then.  The body file is the game's own there, and of Warriors Orochi 3 only the
flames are used.  With --textures that picture is made from the upscaled pack and is sharper.

Writes outfits/15/8/body.g1m, texture.g1t and aura.txt; for the repainted costume also textures/<key>.dds, the same picture at
twice the size.
All of it is the player's own game data and must never be committed.
"""
import argparse
import math
import os
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'weapon', 'g1t', 'strikeforce')]
import aura_colours  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import wo3u  # noqa: E402

# makes the large picture; it is no part of the release, and without it dds() does the same in Python
TOOL = os.environ.get('DW6TEX') or os.path.join(HERE, '..', '..', 'build', 'x86', 'Release', 'dw6tex.exe')
OFFICER, OUTFIT = 15, 8
STOCK_BODY = 'action/unit/model/P15_Chousen.g1m'
FLAMES = 24465                                      # LINKFILE_003: the page of her Strikeforce form
W, H = 1024, 2048                                   # twice the stock page
FIRST_ROW, FW, FH = 530, 480, 425                   # where the flames are on their page


def box_blur(a, w, h, r):
    out, b = [0.0] * (w * h), [0.0] * (w * h)
    for y in range(h):
        s = sum(a[y * w + min(w - 1, max(0, k))] for k in range(-r, r + 1))
        for x in range(w):
            out[y * w + x] = s / (2 * r + 1)
            s += a[y * w + min(w - 1, x + r + 1)] - a[y * w + max(0, x - r)]
    for x in range(w):
        s = sum(out[min(h - 1, max(0, k)) * w + x] for k in range(-r, r + 1))
        for y in range(h):
            b[y * w + x] = s / (2 * r + 1)
            s += out[min(h - 1, y + r + 1) * w + x] - out[max(0, y - r) * w + x]
    return b


def grey(p, i):
    return (0.3 * p[i] + 0.59 * p[i + 1] + 0.11 * p[i + 2]) / 255


def limit(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def mix(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b))


def ramp(*stops):
    """256 colours from (brightness, colour) pairs"""
    out = []
    for k in range(256):
        t = k / 255
        for (a, c), (b, e) in zip(stops, stops[1:]):
            if t <= b:
                out.append(mix(c, e, (t - a) / (b - a)))
                break
    return out


def at(colours, t):
    return colours[max(0, min(255, int(t * 255)))]


BLUE = ramp((0, (4, 8, 34)), (.12, (20, 36, 112)), (.3, (52, 88, 196)), (.6, (125, 180, 244)), (1, (235, 250, 255)))
VIOLET = ramp((0, (8, 4, 34)), (.1, (36, 20, 100)), (.28, (84, 48, 176)), (.55, (150, 115, 235)), (1, (240, 238, 255)))
SILVER = ramp((0, (16, 28, 60)), (.2, (78, 112, 170)), (.5, (170, 208, 238)), (1, (255, 255, 255)))
SKIN = ramp((0, (12, 26, 58)), (.25, (46, 96, 134)), (.5, (92, 164, 190)), (.72, (146, 206, 222)), (1, (222, 246, 252)))
HAIR = ramp((0, (38, 42, 62)), (.08, (96, 104, 130)), (.2, (172, 182, 204)), (.4, (230, 236, 248)), (1, (255, 255, 255)))
SKIRT = ramp((0, (96, 206, 226)), (.18, (66, 150, 226)), (.45, (84, 84, 214)), (.72, (150, 66, 208)), (1, (222, 84, 206)))
GLOW = 214, 244, 255


class Flames:
    """How strongly the painted flames shine at a place of their page; to the sides the picture is mirrored."""
    def __init__(self, folder):
        size = wo3u.index(folder, '003')[FLAMES][1]
        if size < 1 << 20:
            raise ValueError('this version of Warriors Orochi 3 Ultimate has other entry numbers')
        d = wo3u.read_entry(folder, '003', FLAMES)
        table = struct.unpack_from('<I', d, 12)[0]
        p = table + struct.unpack_from('<I', d, table)[0]
        if d[:8] != b'GT1G0600' or d[p + 1:p + 3] != b'\x5B\xAA':
            raise ValueError('her page in Warriors Orochi 3 Ultimate is not what it was')
        p += 8 + struct.unpack_from('<I', d, p + 8)[0]
        rows = g1t_dump.decode('dxt5', 1024, 1024, d[p:p + (1 << 20)])
        a = [grey(rows, 4 * ((y + FIRST_ROW) * 1024 + x)) for y in range(FH) for x in range(FW)]
        self.a = [limit((p - q) * 6 + 0.08) for p, q in zip(a, box_blur(a, FW, FH, 26))]

    def __call__(self, u, v):
        if not 0 <= v < FH - 1:
            return 0.0
        u %= 2 * FW - 2
        u = u if u < FW - 1 else 2 * FW - 2 - u
        x, y = int(u), int(v)
        a, b, i, n = u - x, v - y, y * FW + x, 1 if x < FW - 1 else 0
        s = self.a
        return (s[i] * (1 - a) + s[i + n] * a) * (1 - b) + (s[i + FW] * (1 - a) + s[i + FW + n] * a) * b


def source(pc, textures):
    """(stock file, RGBA of 1024 x 2048)"""
    with open(os.path.join(pc, 'action/unit/model/P15_Chousen_A.g1t'), 'rb') as f:
        stock = f.read()
    _, _, fmt, w, h, level = next(g1t_dump.textures(stock))
    level = level[:w * h]
    if (fmt, w, h) != ('dxt5', 512, 1024):
        raise ValueError('her stock texture is not 512 x 1024')
    path = os.path.join(textures or '', '%08x_dxt5_512x1024.dds' % zlib.crc32(level))
    if textures and os.path.isfile(path):
        with open(path, 'rb') as f:
            d = f.read()
        high, wide = struct.unpack_from('<2I', d, 12)
        p = 128
        while wide > W:
            p, wide, high = p + wide * high, wide // 2, high // 2
        if (wide, high) == (W, H) and d[84:88] == b'DXT5' and len(d) >= p + W * H:
            return stock, g1t_dump.decode('dxt5', W, H, d[p:p + W * H])
    small, out = g1t_dump.decode('dxt5', w, h, level), bytearray(4 * W * H)
    for y in range(H):                                                      # twice the size, straight between the points
        fy = min(max((y - 0.5) / 2, 0), h - 1.001)
        r0, r1, b = 4 * w * int(fy), 4 * w * (int(fy) + 1), fy % 1
        for x in range(W):
            fx = min(max((x - 0.5) / 2, 0), w - 1.001)
            i, a = 4 * int(fx), fx % 1
            for k in range(4):
                up = small[r0 + i + k] * (1 - a) + small[r0 + i + 4 + k] * a
                low = small[r1 + i + k] * (1 - a) + small[r1 + i + 4 + k] * a
                out[4 * (y * W + x) + k] = int(up * (1 - b) + low * b + 0.5)
    return stock, out


def paint(src, flame):
    """The places are those of the stock page of 512 x 1024."""
    out, n = bytearray(src), W * H
    light = [grey(src, i) for i in range(0, 4 * n, 4)]
    soft = box_blur(light, W, H, 10)
    bare = [0.0] * n                                                        # is it skin?
    for i in range(n):
        r, g, b = src[4 * i], src[4 * i + 1], src[4 * i + 2]
        if r > 24 and r >= g and r >= b and (g - b) / r > 0.03 and g / r < 0.845:
            bare[i] = 1.0
    bare = box_blur([float(v > 0.5) for v in box_blur(bare, W, H, 3)], W, H, 2)
    for j in range(H):
        y = j / 2
        for k in range(W):
            x, i = k / 2, j * W + k
            r, g, b, l = src[4 * i], src[4 * i + 1], src[4 * i + 2], light[i]
            top = max(r, g, b) or 1
            gold = limit(((min(r, g) - b) / top - 0.10) * 7) * limit((l - 0.16) * 8)
            if x < 192 and y < 256:                                         # face and neck, hair at the back of the head
                lips = limit(((r - g) / top - 0.42) * 7) * limit((top - 90) / 60) if x < 40 and 135 < y < 175 else 0
                hair = limit((0.30 - l) * 6) if x > 70 and y < 150 or y < 60 else 0
                c = at(SKIN, l * 1.02)
                if l <= 0.17 and not (y > 80 and x < 110):
                    c = mix(at(SKIN, l), at(HAIR, l * 0.9), limit((0.2 - l) * 10))
                c = mix(mix(c, at(HAIR, l * 0.8), hair), (150, 80, 190), lips * 0.8)
            elif 192 <= x < 256 and 32 <= y < 96:                           # eyes
                q = math.hypot(x - 224, y - 63)
                c = mix((232, 240, 255), (190, 120, 255), limit((18 - q) / 4))
                c = mix(mix(c, (255, 235, 255), limit((9 - q) / 5)), (110, 50, 190), limit(1 - abs(q - 16) / 2.5))
            elif 192 <= x < 256 and y < 32:                                 # mouth
                continue
            elif 192 <= x < 320 and y < 256:
                c = at(HAIR, l)
            elif 320 <= x < 488 and 184 <= y < 280:                         # arms
                c = at(SKIN, l * 0.97)
            elif x >= 160 and 372 < y < 526 and (bare[i] > 0.05 or y > 436):     # waist
                f = flame((x - (255 if x < 345 else 435)) * 1.35 + 240, (y - 372) * 1.45 - 6) * limit((y - 385) / 25)
                c = mix(at(VIOLET, soft[i] * 0.34), at(BLUE, soft[i] * 0.42), limit((y - 380) / 145))
                c = mix(c, GLOW, f * 0.9)
                if y <= 436:
                    c = mix(mix(at(VIOLET, l * 1.05), at(SILVER, l * 1.35), gold), c, bare[i])
            elif x >= 360 and 655 <= y < 790 and bare[i] > 0.05:            # thighs
                c = mix(at(VIOLET, soft[i] * 0.36), GLOW, flame((x - 436) * 1.6 + 240, (y - 655) * 1.5 + 120) * 0.8)
                c = mix(mix(at(VIOLET, l * 1.05), at(SILVER, l * 1.35), gold), c, bare[i])
            elif x < 360 and y >= 640:                                      # skirt, sash and veil
                shade = 0.34 + 1.45 * l
                c = tuple(min(255, q * shade) for q in at(SKIRT, (y - 640) / 384))
                f = flame(x * 1.33, (y - 800) * 1.9) * limit((y - 815) / 60) * (1 - gold)
                c = mix(mix(c, GLOW, f * 0.55), at(SILVER, l * 1.35), gold)
            elif x < 160 and 256 <= y < 560:                                # flowers and leaves
                c = mix(mix(at(BLUE, l * 0.95), (70, 196, 206), 0.35), at(VIOLET, l * 1.05), limit((r - g) / top * 3))
            else:
                violet = max(limit((max(r, b) - g) / top * 4), limit((0.2 - l) * 8))
                c = mix(mix((r, g, b), at(BLUE, l), 0.55), at(VIOLET, l * 1.05), violet)
                c = mix(c, at(SILVER, l * 1.35), gold)
            out[4 * i:4 * i + 3] = bytes(max(0, min(255, int(v))) for v in c)
    return out


def half(big):
    w, h = W // 2, H // 2
    out = []
    for y in range(h):
        for x in range(w):
            i = 4 * (2 * y * W + 2 * x)
            out.append(tuple((big[i + k] + big[i + 4 + k] + big[i + 4 * W + k] + big[i + 4 * W + 4 + k] + 2) // 4
                             for k in range(4)))
    return w, h, out


def dds(pixels):
    """DXT5 with all mip levels"""
    levels = g1t_write.mip_chain(W, H, [tuple(pixels[i:i + 4]) for i in range(0, len(pixels), 4)], 128)
    data = [g1t_write.encode_dxt5(*x) for x in levels]
    return (struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, H, W, len(data[0]), 0, len(data)) +
            struct.pack('<2I4s5I', 32, 4, b'DXT5', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x401008, 0, 0, 0, 0) + b''.join(data))


def in_gown(a):
    """The outfit of diaochan_gown.py; False if it cannot be made, then she gets the repainted costume."""
    try:
        import diaochan_gown
        with open(os.path.join(a.pc, STOCK_BODY), 'rb') as f:
            body, page, report = diaochan_gown.make(a.wo3u, f.read())
    except (Exception, SystemExit) as e:            # another version of the game must not cost her the outfit
        print('NOTE: Diao Chan gets her repainted costume, her gown could not be made (%s: %s)' % (type(e).__name__, e))
        return False
    folder = os.path.join(a.out, 'outfits', '%02d' % OFFICER, str(OUTFIT))
    os.makedirs(folder, exist_ok=True)
    for name, d in (('body.g1m', body), ('texture.g1t', page)):
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(d)
    aura_colours.main([os.path.join(a.out, 'outfits'), str(OFFICER)])
    for k, v in report.items():
        print('%s: %s' % (k, v))
    print('Diao Chan: %s' % folder)
    return True


def main(a):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('wo3u', 'pc', 'out'):
        p.add_argument(name)
    p.add_argument('--repaint', action='store_true')
    p.add_argument('--textures')
    p.add_argument('--preview')
    a = p.parse_args(a)
    if not a.repaint and in_gown(a):
        return 0
    flame = Flames(a.wo3u)
    stock, src = source(a.pc, a.textures)
    big = paint(src, flame)
    levels = g1t_write.mip_chain(*half(big), 128)
    data = b''.join(g1t_write.encode_dxt5(*x) for x in levels)
    start = len(stock) - 699040                                             # the header stays: 512 x 1024, 8 levels
    if len(data) != 699040 or stock[:8] != b'GT1G0500':
        raise ValueError('her stock texture file is not what it was')
    page = stock[:start] + data
    folder = os.path.join(a.out, 'outfits', '%02d' % OFFICER, str(OUTFIT))
    os.makedirs(folder, exist_ok=True)
    os.makedirs(os.path.join(a.out, 'textures'), exist_ok=True)
    with open(os.path.join(a.pc, STOCK_BODY), 'rb') as f:
        body = f.read()
    for name, d in (('body.g1m', body), ('texture.g1t', page)):
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(d)
    key = '%08x_dxt5_512x1024' % zlib.crc32(data[:512 * 1024])
    large = os.path.join(a.out, 'textures', key + '.dds')
    if not os.path.isfile(TOOL):
        with open(large, 'wb') as f:
            f.write(dds(big))
    with tempfile.TemporaryDirectory() as tmp:
        rgb, alpha = os.path.join(tmp, 'rgb.png'), os.path.join(tmp, 'alpha.png')
        solid, mask = bytearray(big), bytearray(b'\xff' * len(big))
        solid[3::4] = b'\xff' * (W * H)
        for k in range(3):
            mask[k::4] = big[3::4]
        g1t_dump.write_png(rgb, W, H, solid)
        g1t_dump.write_png(alpha, W, H, mask)
        if os.path.isfile(TOOL):
            subprocess.run([TOOL, *([] if os.path.basename(TOOL).lower().startswith('dw6tex') else ['--texture-tool']), 'convert', '--rgb', rgb, '--alpha', alpha, '--size', '%dx%d' % (W, H), '--alpha-mode', 'smooth',
                            '--mips', '0', '--fmt', 'dxt5', '--dds', large], check=True)
        if a.preview:
            g1t_dump.write_png(a.preview, W, H, solid)
    aura_colours.main([os.path.join(a.out, 'outfits'), str(OFFICER)])
    print('Diao Chan: %s, textures/%s.dds' % (folder, key))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
