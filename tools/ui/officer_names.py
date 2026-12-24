"""Paint the five PS2-only officer names (Han Sui's generals) into the name image bank, stdlib + Windows GDI.

    python -I tools/ui/officer_names.py build     -> extracted/port/ui/name_e.lzp
                                                     extracted/port/textures/<crc>_dxt5_1024x512.dds (2048x1024 inside)
                                                     extracted/port/ui/preview/officer_names_{1x,2x}.png
    python -I tools/ui/officer_names.py guest <name_e.lzp> <textures folder> <out mods folder>
                                                  -> Meng Huo's name in cell 41, Yi Ji's moved to cell 331
                                                     (officer slot 42, docs/re/character_import.md 11)
Install: name_e.lzp as <game>\\mods\\ui\\name_e.lzp, the DDS into <game>\\mods\\textures\\ (next to the stock-key
upscale 07895702_dxt5_1024x512.dds, which other packs never match once texture 4 changes).

ui/name_e.lzp (BIN entry 8, FUN_00558390 -> FUN_00572d30(8); docs/re/officer_names.md): one LZP2 block over
a G1T of 6 DXT5 1024x512 textures. Name id n < 0x14C is cell (n % 5, (n % 80) / 5) of texture (n / 80) % 6,
cells 200x32 at (200 col, 32 row). Ids 326-330 (the PS2-only officers, unittype records 326-330 on the PC)
are blank in stock: texture 4 cells 1-4 of row 1 and cell 0 of row 2. The overhead name (FUN_00562060) and
the target gauge's second line (FUN_00556e90) take the unittype's name id; ps2content K-HUDID gives these
records their own ids there.
Style: the stock names are white text, alpha up to ~220, no halo or outline; coverage x that alpha.
Font Varela Round, size and width fitted so that "Ma Richan" matches its stock ink box. The installed
2x upscale (mods\\textures\\07895702_dxt5_1024x512.dds, 2048x1024) is repainted the same way at 400x64
cells, fitted on its own "Ma Richan", and written under texture 4's new CRC (zlib crc32 of the level-0
DXT data, texture_replace_core.h CrcRows).
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _sub in ('tools/ui', 'tools/ps2', 'tools/g1t', 'tools/linkdata', 'tools/weapon', 'tools/stage', 'tools/scenario'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), _sub))

import battle_banners as bb  # noqa: E402
import g1t_dump  # noqa: E402
import pngio  # noqa: E402

STOCK = os.path.join(ROOT, 'extracted', 'pc', 'ui', 'name_e.lzp')
UPSCALE = os.path.join(os.environ.get('DW6_MODS') or os.path.join(os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC'), 'mods'),
                       'textures', '07895702_dxt5_1024x512.dds')
OUT = os.path.join(ROOT, 'extracted', 'port')
TEX, W, H = 4, 1024, 512
NAMES = {326: 'Hou Xuan', 327: 'Cheng Yi', 328: 'Cheng Yin', 329: 'Yang Qiu', 330: 'Liang Xing'}
STYLE_IDS = [320, 321, 322, 323, 324, 325]   # stock cells of texture 4 (Zhuo Ying .. Ma Richan)
REF = (325, 'Ma Richan')
CHECK = [(321, 'Chen Lin'), (323, 'Yang Bo'), (322, 'Ding Feng')]  # rendered next to stock in the preview
BASE = dict(face='Varela Round', weight=400, italic=False, shear=0.0, bold=0.0, smooth=1, ink='light',
            left=None)


def cell(n, s=1):
    return (n % 5) * 200 * s, ((n % 80) // 5) * 32 * s, 200 * s, 32 * s


def get_blocks(data, tw, x0, y0, w, h):
    """DXT5 blocks of a rect (multiples of 4) as the data of a w x h texture."""
    bpr = tw // 4
    out = bytearray()
    for by in range(y0 // 4, (y0 + h) // 4):
        o = (by * bpr + x0 // 4) * 16
        out += data[o:o + (w // 4) * 16]
    return bytes(out)


def put_blocks(data, tw, x0, y0, w, h, blocks):
    bpr, rb = tw // 4, (w // 4) * 16
    for i, by in enumerate(range(y0 // 4, (y0 + h) // 4)):
        o = (by * bpr + x0 // 4) * 16
        data[o:o + rb] = blocks[i * rb:(i + 1) * rb]


def tuples(px):
    return [tuple(px[i:i + 4]) for i in range(0, len(px), 4)]


def painter(data, tw, s):
    """Style and fitted parameters from the stock cells of a texture (s = 1 stock, 2 upscale)."""
    regs = [tuples(g1t_dump.decode('dxt5', 200 * s, 32 * s, get_blocks(data, tw, *cell(n, s)))) for n in STYLE_IDS]
    st = dict(BASE, W=200 * s, H=32 * s, ref=(0, REF[1]))
    top = max(p[3] for r in regs for p in r)
    # fit() takes ink as opaque light texels: the stock text is white at alpha <= ~220 with no halo
    ref = [(255, 255, 255, 255) if p[3] >= top // 2 else (0, 0, 0, 0) for p in regs[STYLE_IDS.index(REF[0])]]
    prm = bb.fit(st, ref)
    return st, top, prm, regs


def paint(st, top, prm, text):
    w, h = st['W'], st['H']
    m = bb.render(text, st, prm['size'], prm['sx'], w, h, prm['left'], prm['base'])
    return [(255, 255, 255, int(round(top * min(1.0, v)))) if v > 0 else (0, 0, 0, 0) for v in m]


def preview(path, w, h, rows):
    """rows: lists of RGBA tuple cells (w x h), side by side, over alternating grey."""
    cols = max(len(r) for r in rows)
    out = bytearray()
    for r, cells in enumerate(rows):
        for y in range(h):
            for c in range(cols):
                bg = 60 if (r + c) % 2 else 110
                for x in range(w):
                    p = cells[c][y * w + x] if c < len(cells) else (0, 0, 0, 0)
                    out += bytes(((p[0] * p[3] + bg * (255 - p[3])) // 255, (p[1] * p[3] + bg * (255 - p[3])) // 255,
                                  (p[2] * p[3] + bg * (255 - p[3])) // 255, 255))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pngio.write_png(path, cols * w, len(rows) * h, out)


def repaint(data, tw, s, tag):
    st, top, prm, regs = painter(data, tw, s)
    print('%s: Varela Round size %d, x scale %.3f, left %s, baseline %s, stock ink box %s' % (
        tag, prm['size'], prm['sx'], prm['left'], prm['base'], prm['box']))
    check = []
    for n, text in CHECK:
        check += [regs[STYLE_IDS.index(n)], paint(st, top, prm, text)]
    new = []
    for n, text in sorted(NAMES.items()):
        x0, y0, w, h = cell(n, s)
        old = get_blocks(data, tw, x0, y0, w, h)
        if any(p[3] for p in tuples(g1t_dump.decode('dxt5', w, h, old))):
            raise SystemExit('%s: cell %d is not blank' % (tag, n))
        px = paint(st, top, prm, text)
        put_blocks(data, tw, x0, y0, w, h, bb.dxt5_region(w, h, px, w, h))
        new.append(tuples(g1t_dump.decode('dxt5', w, h, get_blocks(data, tw, x0, y0, w, h))))
        print('%s: cell %d = %s' % (tag, n, text), flush=True)
    preview(os.path.join(OUT, 'ui', 'preview', 'officer_names_%s.png' % tag), 200 * s, 32 * s,
            [check, regs[:3] + new[:3], regs[3:] + new[3:]])


def build():
    raw = open(STOCK, 'rb').read()
    g1t = bytearray(bb.read_g1t(STOCK))
    hdr, tex = bb.split(bytes(g1t))
    fid, tw, th = tex[TEX][:3]
    if (fid, tw, th) != (0x08, W, H):
        raise SystemExit('name_e texture %d: unexpected %s' % (TEX, (fid, tw, th)))
    o = bb.tex_offset(bytes(g1t), TEX)
    data = bytearray(g1t[o:o + W * H])
    old_crc = zlib.crc32(bytes(data))
    repaint(data, W, 1, '1x')
    g1t[o:o + W * H] = data
    crc = zlib.crc32(bytes(data))
    dst = os.path.join(OUT, 'ui', 'name_e.lzp')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    packed = bb.lzp_wrap(bytes(g1t))
    open(dst, 'wb').write(packed)
    print('name_e: stock %d bytes, wrote %s (%d bytes); texture %d crc %08x -> %08x' % (
        len(raw), os.path.relpath(dst, ROOT), len(packed), TEX, old_crc, crc))
    if not os.path.exists(UPSCALE):
        print('no installed upscale (%s): texture %d draws at 1024x512' % (os.path.relpath(UPSCALE, ROOT), TEX))
        return
    dds = bytearray(open(UPSCALE, 'rb').read())
    hh, ww, four = struct.unpack_from('<I', dds, 12)[0], struct.unpack_from('<I', dds, 16)[0], dds[84:88]
    if (ww, hh, four, len(dds)) != (2 * W, 2 * H, b'DXT5', 128 + 4 * W * H):
        raise SystemExit('upscale: unexpected %s' % ((ww, hh, four, len(dds)),))
    up = bytearray(dds[128:])
    repaint(up, 2 * W, 2, '2x')
    dds[128:] = up
    ddst = os.path.join(OUT, 'textures', '%08x_dxt5_%dx%d.dds' % (crc, W, H))
    os.makedirs(os.path.dirname(ddst), exist_ok=True)
    open(ddst, 'wb').write(dds)
    print('wrote %s' % os.path.relpath(ddst, ROOT))


def guest(src, textures, out):
    """Cell 41 (Yi Ji) moves to the blank cell 331 and becomes "Meng Huo"; both textures get new CRCs, so
    their installed 2x upscales are written again under the new names. Without `src` the stock file is used."""
    if not os.path.exists(src):
        src = STOCK
    g1t = bytearray(bb.read_g1t(src))
    at = {t: bb.tex_offset(bytes(g1t), t) for t in (0, TEX)}
    data = {t: bytearray(g1t[o:o + W * H]) for t, o in at.items()}
    old = {t: zlib.crc32(bytes(d)) for t, d in data.items()}

    def swap(first, last, s):
        """first = texture 0, last = texture 4"""
        x0, y0, w, h = cell(41, s)
        x1, y1, _, _ = cell(331, s)
        blocks = get_blocks(first, W * s, x0, y0, w, h)
        if any(p[3] for p in tuples(g1t_dump.decode('dxt5', w, h, get_blocks(last, W * s, x1, y1, w, h)))):
            raise SystemExit('cell 331 is not blank')
        st, top, prm, _ = painter(last, W * s, s)
        put_blocks(last, W * s, x1, y1, w, h, blocks)
        put_blocks(first, W * s, x0, y0, w, h, bb.dxt5_region(w, h, paint(st, top, prm, 'Meng Huo'), w, h))
        near = [tuples(g1t_dump.decode('dxt5', w, h, get_blocks(d, W * s, *cell(n, s))))
                for d, n in ((first, 40), (first, 41), (first, 42), (last, 325), (last, 331))]
        preview(os.path.join(OUT, 'ui', 'preview', 'guest_names_%dx.png' % s), w, h, [near[:3], near[3:]])

    swap(data[0], data[TEX], 1)
    for t, o in at.items():
        g1t[o:o + W * H] = data[t]
    dst = os.path.join(out, 'ui', 'name_e.lzp')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(bb.lzp_wrap(bytes(g1t)))
    print('wrote', dst)

    dds = {}
    for t in at:
        path = os.path.join(textures, '%08x_dxt5_%dx%d.dds' % (old[t], W, H))
        if not os.path.exists(path):
            print('no upscale %s: both textures draw at 1024x512' % path)
            return
        d = bytearray(open(path, 'rb').read())
        if (struct.unpack_from('<2I', d, 12), bytes(d[84:88]), len(d)) != ((2 * H, 2 * W), b'DXT5', 128 + 4 * W * H):
            raise SystemExit('unexpected upscale %s' % path)
        dds[t] = (d[:128], bytearray(d[128:]))
    swap(dds[0][1], dds[TEX][1], 2)
    os.makedirs(os.path.join(out, 'textures'), exist_ok=True)
    for t, (head, body) in dds.items():
        name = '%08x_dxt5_%dx%d.dds' % (zlib.crc32(bytes(data[t])), W, H)
        open(os.path.join(out, 'textures', name), 'wb').write(head + body)
        print('wrote', name, 'for', '%08x' % old[t])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1:2] == ['guest'] and len(sys.argv) == 5:
        guest(*sys.argv[2:])
        raise SystemExit
    if sys.argv[1:2] != ['build']:
        raise SystemExit(__doc__)
    build()
