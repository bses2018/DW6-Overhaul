"""Musou select ring art for the six PS2 stories (PC rows 18-23), stdlib only.

    python -I tools/ui/stsel_art.py [--filter bicubic|lanczos3] [--src DIR] [--out extracted/port/ui]

The select ring (docs/re/story_select.md) draws each row from two textures of ui/stsel_e.lzp (archive
entry 0x1D, one G1T of 37 textures, one LZP2 block):
    texture 2r+2  1024x1024 DXT1  the render on black (front layer)
    texture 2r+3   512x512  DXT5  black silhouette in alpha (back of the ring, crossfaded)
reached through 16-byte descriptors (DW6_WIN.exe 0x712008, entry k -> texture k+1) that the DLL
relocates (R-WHEEL_ART). Rows 17-23 have no art in the PC pack.

Source: PS2 archive entry 1439 = 27 TIM2 pictures; pictures 3+k are the 512x512 renders of PS2 row k
(PS2 rows 17-22 = PC rows 18-23: Cao Pi, Zhang He, Ling Tong, Taishi Ci, Ma Chao, Yue Ying).
Placement: fitted on the 17 shared rows, PC silhouette (512 space) = PS2 render * 1.11, y - 35.5;
x per row (the PC centres each figure; the shift here keeps the figure inside the frame).

Output: <out>/mods/ui/stsel_e.lzp = stock pack + 12 textures appended (37..48: row r uses 37+2(r-18)
and 38+2(r-18)), stock textures byte-identical; <out>/stsel_new/ PNG previews.
The DLL points rows 18-23 at the new textures when this file is installed (ps2content.cpp).
--src DIR: use DIR/rowRR_1024.png (RGBA, figure on transparent) instead of the resampled PS2 art,
e.g. from an upscaler.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for sub in ('tools/ui', 'tools/ps2', 'tools/g1t', 'tools/linkdata', 'tools/weapon'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), sub))

import pngio  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import lzp2  # noqa: E402

PC_STSEL = os.path.join(ROOT, 'extracted', 'pc', 'ui', 'stsel_e.lzp')
PS2_ENTRY = 1439
NEW_ROWS = range(18, 24)          # PC rows; PS2 row = PC row - 1
STOCK_COUNT = 37
SCALE = 1.11                      # PS2 512 render -> PC 512 silhouette space
OFF_Y = -35.5
OFF_X = -15.0                     # typical; adjusted to keep the figure inside the frame
MARGIN = 6


def ps2_renders():
    import re
    import ps2fmt
    import tim2png
    d = ps2fmt.load(PS2_ENTRY)
    pos = [m.start() for m in re.finditer(b'TIM2', d)] + [len(d)]
    pics = [list(tim2png.pictures(d[pos[k]:pos[k + 1]]))[0] for k in range(len(pos) - 1)]
    if len(pics) != 27 or any(pics[3 + k][:2] != (512, 512) for k in range(23)):
        raise SystemExit('PS2 entry %d: unexpected layout' % PS2_ENTRY)
    return pics


def bbox(w, h, alpha, th=128):
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if alpha[y * w + x] > th:
                x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
    return x0, y0, x1, y1


def place(w, h, px, scale, ox, oy, size, filt):
    """Resample px (list of RGBA tuples) by scale and paste at (ox, oy) on a transparent size x size canvas."""
    nw, nh = round(w * scale), round(h * scale)
    big = g1t_write.resample(w, h, px, nw, nh, filt=filt, opaque=255)
    out = [(0, 0, 0, 0)] * (size * size)
    ox, oy = int(round(ox)), int(round(oy))
    for y in range(nh):
        ty = y + oy
        if 0 <= ty < size:
            for x in range(nw):
                tx = x + ox
                if 0 <= tx < size:
                    out[ty * size + tx] = big[y * nw + x]
    return out


def encode_dxt1(w, h, px):
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = [px[(by + y) * w + bx + x][:3] for y in range(4) for x in range(4)]
            out += g1t_write._color_block(blk)  # endpoints ordered c0 >= c1: 4-colour (opaque) mode
    return bytes(out)


def tex_record(fmt_id, w, h, data):
    dims = (w.bit_length() - 1) | ((h.bit_length() - 1) << 4)
    return bytes((0x10, fmt_id, dims, 0)) + b'\x00\x10\x01\x00' + data


def append_textures(g1t, records):
    magic, (size, table, count, z0, z1) = g1t[:8], struct.unpack_from('<5I', g1t, 8)
    if magic != b'GT1G0500' or table != 0x1C + 4 * count:
        raise SystemExit('unexpected G1T header')
    flags = list(struct.unpack_from('<%dI' % count, g1t, 0x1C))
    offs = list(struct.unpack_from('<%dI' % count, g1t, table))
    bodies = [g1t[table + o:(table + offs[i + 1]) if i + 1 < count else len(g1t)] for i, o in enumerate(offs)]
    bodies += records
    flags += [flags[-1] if flags else 1] * len(records)  # empty bank (count 0): stock flag 1
    n = len(bodies)
    ntable = 0x1C + 4 * n
    pos, noffs = 4 * n, []
    for b in bodies:
        noffs.append(pos)
        pos += len(b)
    out = bytearray(b'GT1G0500' + struct.pack('<5I', ntable + pos, ntable, n, z0, z1))
    out += struct.pack('<%dI' % n, *flags) + struct.pack('<%dI' % n, *noffs)
    for b in bodies:
        out += b
    return bytes(out)


def main():
    args = sys.argv[1:]

    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args else default

    filt = opt('--filter', 'bicubic')
    out = opt('--out', os.path.join(ROOT, 'extracted', 'port', 'ui'))
    src = opt('--src')
    prev = os.path.join(out, 'stsel_new')
    os.makedirs(prev, exist_ok=True)
    os.makedirs(os.path.join(out, 'mods', 'ui'), exist_ok=True)

    stock = g1t_dump.unwrap(open(PC_STSEL, 'rb').read())
    if struct.unpack_from('<I', stock, 0x10)[0] != STOCK_COUNT:
        raise SystemExit('stock stsel_e.lzp: expected %d textures' % STOCK_COUNT)
    pics = None if src else ps2_renders()
    records, manifest = [], []
    for r in NEW_ROWS:
        if src:
            w, h, flat = pngio.read_png(os.path.join(src, 'row%02d_1024.png' % r))
            render = [tuple(flat[k:k + 4]) for k in range(0, len(flat), 4)]
            if (w, h) != (1024, 1024):
                raise SystemExit('row%02d_1024.png must be 1024x1024' % r)
        else:
            w, h, rgba, _ = pics[3 + (r - 1)]
            px = [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)]
            x0, y0, x1, y1 = bbox(w, h, rgba[3::4])
            ox = OFF_X
            if x0 * SCALE + ox < MARGIN:
                ox = MARGIN - x0 * SCALE
            if x1 * SCALE + ox > 511 - MARGIN:
                ox = 511 - MARGIN - x1 * SCALE
            oy = OFF_Y
            if y0 * SCALE + oy < MARGIN:
                oy = MARGIN - y0 * SCALE
            if y1 * SCALE + oy > 511 - MARGIN:
                oy = 511 - MARGIN - y1 * SCALE
            render = place(w, h, px, 2 * SCALE, 2 * ox, 2 * oy, 1024, filt)
            manifest.append('row %d: PS2 picture %d, bbox %s, offset (%.1f, %.1f) in 512 space' % (
                r, 3 + r - 1, (x0, y0, x1, y1), ox, oy))
        # front: render over black; back: silhouette = alpha only (stock: black RGB)
        front = [(p[0] * p[3] // 255, p[1] * p[3] // 255, p[2] * p[3] // 255, 255) for p in render]
        sil = []
        for y in range(512):
            for x in range(512):
                a = sum(render[(2 * y + dy) * 1024 + 2 * x + dx][3] for dy in (0, 1) for dx in (0, 1)) // 4
                sil.append((0, 0, 0, a))
        pngio.write_png(os.path.join(prev, 'row%02d_front_1024.png' % r), 1024, 1024,
                        bytes(v for p in front for v in p))
        pngio.write_png(os.path.join(prev, 'row%02d_back_512.png' % r), 512, 512,
                        bytes(v for p in sil for v in p))
        records.append(tex_record(0x06, 1024, 1024, encode_dxt1(1024, 1024, front)))
        records.append(tex_record(0x08, 512, 512, g1t_write.encode_dxt5(512, 512, sil)))
        print('row %d encoded' % r, flush=True)

    g1t = append_textures(stock, records)
    # verify: stock textures unchanged, new ones decode to the right sizes
    old = list(g1t_dump.textures(stock))
    new = list(g1t_dump.textures(g1t))
    assert len(new) == STOCK_COUNT + 12
    for a, b in zip(old, new):
        assert a[1:5] == b[1:5] and a[5] == b[5], 'stock texture %d changed' % a[0]
    for i, r in enumerate(NEW_ROWS):
        assert new[37 + 2 * i][2:5] == ('dxt1', 1024, 1024) and new[38 + 2 * i][2:5] == ('dxt5', 512, 512)
    packed = lzp2.compress(g1t, block_size=len(g1t))
    if g1t_dump.unwrap(packed) != g1t:
        raise SystemExit('LZP2 round trip failed')
    path = os.path.join(out, 'mods', 'ui', 'stsel_e.lzp')
    open(path, 'wb').write(packed)
    with open(os.path.join(prev, 'manifest.txt'), 'w') as f:
        f.write('\n'.join(manifest) + '\n')
    print('wrote %s (%d bytes, G1T %d bytes, %d textures)' % (os.path.relpath(path, ROOT), len(packed), len(g1t),
                                                            len(new)))


if __name__ == '__main__':
    main()
