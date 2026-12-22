"""Port the PS2 weapon cards of the six new movesets into the PC UI banks (stdlib only).

    python -I tools/ui/weapon_cards.py [--chars 20,22,23,27,30,40] [--src DIR] [--filter lanczos3|bicubic]
                                       [--out extracted/port/ui] [--check] [--narration]

What it does (docs/re/weapon_ui.md has the evidence):
  1. Reads the PS2 card art: entry 24, 123 TIM2 pictures of 128x88, index 3*char + variant
     (variant = WeaponData row % 3; per character the order is green, gold, blue).
     Writes the clean native source to <out>/ps2_cards/cCC_vV_128x88.png (alpha 0..255).
  2. Upscales the top 128x84 of each card 2x to the PC card cell (256x168), which is how the PC art
     relates to the PS2 art (fit against the shared character Zhao Yun: offset 0,0, scale 2).
     --src DIR overrides step 2 with your own 256x168 PNGs named cCC_vV_256x168.png (for an upscale
     pass, see the doc on larger atlases).
  3. Splices the cells into two PC banks by re-encoding only the DXT5 blocks under each cell:
       ui/chara/charaCC.lzp texture 0 (1024x1024): x 720, y = {v0: 336, v1: 0, v2: 168}
           sprite table DW6_WIN.exe 0x713850 + (row % 3) * 0x10   (Personal > Weapon, FUN_00570d50 /
           FUN_005eedf0 -> FUN_00570580)
       ui/camp_e.lzp texture 3 + char (256x512): x 0, y = 168 * variant
           sprite table 0x70f178 + row * 0x10                      (FUN_005e7620 -> FUN_00570580)
     All other bytes of the banks stay identical to stock.
  4. Re-wraps each bank as one LZP2 block. The exe always LZP2-decodes these files (FUN_00572d30 reads
     the size at +8 and decodes from +0x10 with no magic check), so a plain G1T is NOT accepted.
     Output: <out>/mods/ui/chara/charaCC.lzp and <out>/mods/ui/camp_e.lzp, ready to copy to
     <game>\\mods\\ui\\...  Also <out>/preview_cards.png (stock vs ported cells).

--check only verifies the round trip of the written banks (decode, compare untouched bytes to stock).
--narration instead builds <out>/mods/ui/narration/charaCC.lzp (Musou narration art, which also shows the
weapon) from PS2 entry 1437, 2x upscaled; sources in <out>/ps2_narration/. With --src DIR it takes
DIR/nCC_512x512.png (RGBA) instead of the 2x resample, e.g. from tools/upscale/upscale.py ps2art build.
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
import lzp2  # noqa: E402

PC_UI = os.path.join(ROOT, 'extracted', 'pc', 'ui')
SIX = (20, 22, 23, 27, 30, 40)
NAMES = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
CELL_W, CELL_H = 256, 168
CHARA_X, CHARA_Y = 720, {0: 336, 1: 0, 2: 168}   # exe 0x713850..0x713870
CAMP_TEX0 = 3                                     # exe 0x70f178: texture 3 + row // 3, y = 168 * (row % 3)
PS2_CARDS = 24


# ------------------------------------------------------------------------------------------ PS2 art

def ps2_cards():
    import ps2fmt
    import tim2png
    d = ps2fmt.load(PS2_CARDS)
    pics = list(tim2png.pictures(d))           # alpha already scaled to 0..255 (PS2 0x80 -> 255)
    if len(pics) != 123:
        raise SystemExit('PS2 entry %d: expected 123 cards, got %d' % (PS2_CARDS, len(pics)))
    return pics


def upscale_card(w, h, rgba, filt):
    """Top 128x84 of a PS2 card -> 256x168 RGBA bytes (Lanczos on premultiplied colour)."""
    import g1t_write
    ch = CELL_H // 2
    px = [tuple(rgba[(y * w + x) * 4:(y * w + x) * 4 + 4]) for y in range(ch) for x in range(w)]
    out = g1t_write.resample(w, ch, px, CELL_W, CELL_H, filt=filt, opaque=255)
    return bytes(c for p in out for c in p)


# ------------------------------------------------------------------------------------------ banks

def tex_info(g1t, index):
    """(data offset, format id, width, height) of texture `index` in a G1T 0500 bank."""
    _, table, count = struct.unpack_from('<III', g1t, 8)
    off = table + struct.unpack_from('<I', g1t, table + 4 * index)[0]
    mips, fmt, dims = g1t[off] >> 4, g1t[off + 1], g1t[off + 2]
    return off + 8, fmt, 1 << (dims & 0xF), 1 << (dims >> 4), mips


def dxt5_blocks(rgba, w, h):
    """Encode an RGBA cell (w, h multiples of 4) into a list of rows of 16-byte DXT5 blocks."""
    import g1t_write
    rows = []
    for by in range(0, h, 4):
        row = []
        for bx in range(0, w, 4):
            blk = [tuple(rgba[((by + y) * w + bx + x) * 4:((by + y) * w + bx + x) * 4 + 4])
                   for y in range(4) for x in range(4)]
            row.append(g1t_write._alpha_block([p[3] for p in blk]) + g1t_write._color_block([p[:3] for p in blk]))
        rows.append(row)
    return rows


def splice(g1t, index, x0, y0, blocks):
    data, fmt, w, h, mips = tex_info(g1t, index)
    if fmt != 0x08 or mips != 1:
        raise SystemExit('texture %d: expected one-level DXT5, got fmt %#x mips %d' % (index, fmt, mips))
    if x0 % 4 or y0 % 4 or x0 + CELL_W > w or y0 + CELL_H > h:
        raise SystemExit('cell (%d,%d) outside %dx%d or not block aligned' % (x0, y0, w, h))
    bw = w // 4
    for r, row in enumerate(blocks):
        for c, blk in enumerate(row):
            o = data + (((y0 // 4) + r) * bw + (x0 // 4) + c) * 16
            g1t[o:o + 16] = blk
    return (data, w, h)


def wrap(g1t):
    out = lzp2.compress(bytes(g1t), block_size=len(g1t))
    if g1t_dump.unwrap(out) != bytes(g1t):
        raise SystemExit('LZP2 round trip failed')
    return out


def decode_cell(g1t, index, x0, y0):
    data, fmt, w, h, _ = tex_info(g1t, index)
    sub = bytearray()
    for r in range(CELL_H // 4):                  # gather only the cell's blocks, decode as a small texture
        o = data + ((y0 // 4 + r) * (w // 4) + x0 // 4) * 16
        sub += g1t[o:o + (CELL_W // 4) * 16]
    return g1t_dump.decode('dxt5', CELL_W, CELL_H, bytes(sub))


# ------------------------------------------------------------------------------------------ main

def main():
    args = sys.argv[1:]

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return default
    chars = [int(c) for c in opt('--chars', ','.join(map(str, SIX))).split(',')]
    src = opt('--src')
    filt = opt('--filter', 'lanczos3')
    out = opt('--out', os.path.join(ROOT, 'extracted', 'port', 'ui'))
    check_only = '--check' in args

    src_dir = os.path.join(out, 'ps2_cards')
    mods = os.path.join(out, 'mods', 'ui')
    os.makedirs(src_dir, exist_ok=True)
    os.makedirs(os.path.join(mods, 'chara'), exist_ok=True)

    camp_stock = g1t_dump.unwrap(open(os.path.join(PC_UI, 'camp_e.lzp'), 'rb').read())

    if check_only:
        verify(chars, out, camp_stock)
        return
    if '--narration' in args:
        build_narration(chars, out, filt, src)
        return

    pics = ps2_cards()
    cells = {}
    for c in chars:
        for v in range(3):
            w, h, rgba, _ = pics[3 * c + v]
            pngio.write_png(os.path.join(src_dir, 'c%02d_v%d_%dx%d.png' % (c, v, w, h)), w, h, rgba)
            custom = src and os.path.join(src, 'c%02d_v%d_%dx%d.png' % (c, v, CELL_W, CELL_H))
            if custom and os.path.exists(custom):
                cw, chh, cell = pngio.read_png(custom)
                if (cw, chh) != (CELL_W, CELL_H):
                    raise SystemExit('%s: must be %dx%d' % (custom, CELL_W, CELL_H))
                cell = bytes(cell)
            else:
                cell = upscale_card(w, h, rgba, filt)
            pngio.write_png(os.path.join(src_dir, 'c%02d_v%d_%dx%d.png' % (c, v, CELL_W, CELL_H)),
                            CELL_W, CELL_H, cell)
            cells[c, v] = cell
            print('card %d/%d (%s) ready' % (c, v, NAMES.get(c, c)), flush=True)

    camp = bytearray(camp_stock)
    for c in chars:
        g1t = bytearray(g1t_dump.unwrap(open(os.path.join(PC_UI, 'chara', 'chara%02d.lzp' % c), 'rb').read()))
        for v in range(3):
            blocks = dxt5_blocks(cells[c, v], CELL_W, CELL_H)
            splice(g1t, 0, CHARA_X, CHARA_Y[v], blocks)
            splice(camp, CAMP_TEX0 + c, 0, CARD_Y(v), blocks)
        path = os.path.join(mods, 'chara', 'chara%02d.lzp' % c)
        open(path, 'wb').write(wrap(g1t))
        print('wrote', os.path.relpath(path, ROOT), flush=True)
    path = os.path.join(mods, 'camp_e.lzp')
    open(path, 'wb').write(wrap(camp))
    print('wrote', os.path.relpath(path, ROOT), flush=True)
    verify(chars, out, camp_stock)


def CARD_Y(v):
    return CELL_H * v


def build_narration(chars, out, filt, src=None):
    """ui/narration/charaCC.lzp (one 512x512 DXT5, Musou narration art showing the weapon) from PS2 entry
    1437 picture CC (256x256, same art at half size: fit against Zhao Yun gives offset 0, scale 2).
    The bank is loaded by FUN_005ae740 as archive 0x31 + char for the narration scene table at 0x711809."""
    import ps2fmt
    import tim2png
    import g1t_write
    pics = list(tim2png.pictures(ps2fmt.load(1437)))
    src_dir = os.path.join(out, 'ps2_narration')
    dst_dir = os.path.join(out, 'mods', 'ui', 'narration')
    os.makedirs(src_dir, exist_ok=True)
    os.makedirs(dst_dir, exist_ok=True)
    for c in chars:
        w, h, rgba, _ = pics[c]
        pngio.write_png(os.path.join(src_dir, 'c%02d_%dx%d.png' % (c, w, h)), w, h, rgba)
        custom = src and os.path.join(src, 'n%02d_%dx%d.png' % (c, 2 * w, 2 * h))
        if custom and os.path.exists(custom):
            cw, chh, flat = pngio.read_png(custom)
            if (cw, chh) != (2 * w, 2 * h):
                raise SystemExit('%s: must be %dx%d' % (custom, 2 * w, 2 * h))
            big = [tuple(flat[k:k + 4]) for k in range(0, len(flat), 4)]
        else:
            px = [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)]
            big = g1t_write.resample(w, h, px, 2 * w, 2 * h, filt=filt, opaque=255)
        flat = bytes(v for p in big for v in p)
        pngio.write_png(os.path.join(src_dir, 'c%02d_%dx%d.png' % (c, 2 * w, 2 * h)), 2 * w, 2 * h, flat)
        g1t = bytearray(g1t_dump.unwrap(open(os.path.join(PC_UI, 'narration', 'chara%02d.lzp' % c), 'rb').read()))
        data, fmt, tw, th, mips = tex_info(g1t, 0)
        if (fmt, tw, th, mips) != (0x08, 2 * w, 2 * h, 1):
            raise SystemExit('narration chara%02d: unexpected texture %#x %dx%d mips %d' % (c, fmt, tw, th, mips))
        enc = g1t_write.encode_dxt5(tw, th, big)
        g1t[data:data + len(enc)] = enc
        path = os.path.join(dst_dir, 'chara%02d.lzp' % c)
        open(path, 'wb').write(wrap(g1t))
        print('wrote', os.path.relpath(path, ROOT), flush=True)


def verify(chars, out, camp_stock):
    """Check that only the card cells changed, and write a stock/ported preview sheet."""
    mods = os.path.join(out, 'mods', 'ui')
    camp = g1t_dump.unwrap(open(os.path.join(mods, 'camp_e.lzp'), 'rb').read())
    if len(camp) != len(camp_stock):
        raise SystemExit('camp_e size changed')
    allowed = set()
    for c in chars:
        data, _, w, _, _ = tex_info(camp_stock, CAMP_TEX0 + c)
        for v in range(3):
            for r in range(CELL_H // 4):
                start = data + ((CARD_Y(v) // 4 + r) * (w // 4)) * 16
                allowed.update(range(start, start + (CELL_W // 4) * 16))
    bad = [i for i in range(len(camp)) if camp[i] != camp_stock[i] and i not in allowed]
    print('camp_e: %d bytes differ outside the card cells' % len(bad))
    sheet_w, sheet_h = CELL_W * 4, CELL_H * 3 * len(chars)
    sheet = bytearray(sheet_w * sheet_h * 4)
    for k, c in enumerate(chars):
        stock = g1t_dump.unwrap(open(os.path.join(PC_UI, 'chara', 'chara%02d.lzp' % c), 'rb').read())
        new = g1t_dump.unwrap(open(os.path.join(mods, 'chara', 'chara%02d.lzp' % c), 'rb').read())
        data, _, w, _, _ = tex_info(stock, 0)
        allowed = set()
        for v in range(3):
            for r in range(CELL_H // 4):
                start = data + ((CHARA_Y[v] // 4 + r) * (w // 4) + CHARA_X // 4) * 16
                allowed.update(range(start, start + (CELL_W // 4) * 16))
        bad = [i for i in range(len(new)) if new[i] != stock[i] and i not in allowed]
        print('chara%02d: %d bytes differ outside the card cells' % (c, len(bad)))
        for v in range(3):
            y = (k * 3 + v) * CELL_H
            pngio.paste(sheet_w, sheet, CELL_W, CELL_H, decode_cell(stock, 0, CHARA_X, CHARA_Y[v]), 0, y)
            pngio.paste(sheet_w, sheet, CELL_W, CELL_H, decode_cell(new, 0, CHARA_X, CHARA_Y[v]), CELL_W, y)
            pngio.paste(sheet_w, sheet, CELL_W, CELL_H, decode_cell(camp_stock, CAMP_TEX0 + c, 0, CARD_Y(v)),
                        2 * CELL_W, y)
            pngio.paste(sheet_w, sheet, CELL_W, CELL_H, decode_cell(camp, CAMP_TEX0 + c, 0, CARD_Y(v)),
                        3 * CELL_W, y)
    for i in range(0, len(sheet), 4):             # over grey, for viewing
        a = sheet[i + 3]
        sheet[i:i + 4] = bytes([(sheet[i + j] * a + 64 * (255 - a)) // 255 for j in range(3)] + [255])
    pngio.write_png(os.path.join(out, 'preview_cards.png'), sheet_w, sheet_h, sheet)
    print('preview: columns = chara stock, chara ported, camp_e stock, camp_e ported; rows = char x variant 0..2')


if __name__ == '__main__':
    main()
