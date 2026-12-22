#!/usr/bin/env python3
"""Dump the textures in a Koei G1T bank (DW6 PC, "GT1G0500") to PNG.

Usage: g1t_dump.py [--preview] <out_dir> <file> [<file> ...]

--preview composites each texture over black (opaque PNG), which makes
white-on-alpha atlases such as fonts and button glyphs readable.

Input may be a raw G1T or an LZP2-compressed one (the ui/*.lzp files are
LZP2-wrapped G1T banks). No third-party modules: PNGs are written with zlib.

G1T v0500 as used by DW6 PC (reverse engineered from ui/*.lzp):
  0x00 "GT1G0500", u32 file_size, u32 table_offset, u32 count, u32 platform,
  u32 0, u32 flags[count]
  table_offset: u32 offsets[count], relative to table_offset
  texture header (8 bytes): u8 mips<<4, u8 format, u8 log2(h)<<4 | log2(w),
                            u8 0, u32 0x00011000 ; pixel data follows
  formats: 0x01 32-bit RGBA (8:8:8:8), 0x06 DXT1, 0x08 DXT5
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'linkdata'))
import lzp2  # noqa: E402

FORMATS = {0x01: ('rgba8', 4), 0x06: ('dxt1', 0.5), 0x08: ('dxt5', 1)}


def unwrap(data):
    if data[:4] != b'LZP2':
        return data
    total, pos = 0, 0
    while pos + 16 <= len(data) and data[pos:pos + 4] == b'LZP2':
        bsize, bzsize = struct.unpack_from('<II', data, pos + 8)
        total += bsize
        pos = (pos + 16 + bzsize + 0x7FF) & ~0x7FF
    return lzp2.decompress(data, total)


def rgb565(c):
    r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def color_block(blk, out, w, x, y, alpha=None, dxt1=True):
    c0, c1, bits = struct.unpack_from('<HHI', blk, 0)
    p0, p1 = rgb565(c0), rgb565(c1)
    if c0 > c1 or not dxt1:
        pal = [p0 + (255,), p1 + (255,),
               tuple((2 * a + b) // 3 for a, b in zip(p0, p1)) + (255,),
               tuple((a + 2 * b) // 3 for a, b in zip(p0, p1)) + (255,)]
    else:
        pal = [p0 + (255,), p1 + (255,), tuple((a + b) // 2 for a, b in zip(p0, p1)) + (255,), (0, 0, 0, 0)]
    for i in range(16):
        px = pal[(bits >> (2 * i)) & 3]
        if alpha is not None:
            px = px[:3] + (alpha[i],)
        o = ((y + i // 4) * w + x + i % 4) * 4
        out[o:o + 4] = bytes(px)


def dxt5_alpha(blk):
    a0, a1 = blk[0], blk[1]
    bits = int.from_bytes(blk[2:8], 'little')
    if a0 > a1:
        pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else:
        pal = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    return [pal[(bits >> (3 * i)) & 7] for i in range(16)]


def decode(fmt, w, h, data):
    out = bytearray(w * h * 4)
    if fmt == 'rgba8':
        out[:] = data[:w * h * 4]
        return out
    bs = 8 if fmt == 'dxt1' else 16
    pos = 0
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = data[pos:pos + bs]
            pos += bs
            if fmt == 'dxt1':
                color_block(blk, out, w, bx, by)
            else:
                color_block(blk[8:], out, w, bx, by, alpha=dxt5_alpha(blk), dxt1=False)
    return out


def write_png(path, w, h, rgba):
    raw = b''.join(b'\x00' + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body) & 0xFFFFFFFF)

    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 6)))
        f.write(chunk(b'IEND', b''))


def textures(g1t):
    if g1t[:8] != b'GT1G0500':
        raise ValueError('not a G1T v0500 bank')
    _, table, count = struct.unpack_from('<III', g1t, 8)
    for i, off in enumerate(struct.unpack_from(f'<{count}I', g1t, table)):
        h = table + off
        fmt_id, dims = g1t[h + 1], g1t[h + 2]
        w, hh = 1 << (dims & 0xF), 1 << (dims >> 4)
        fmt, bpp = FORMATS.get(fmt_id, (None, 0))
        yield i, fmt_id, fmt, w, hh, g1t[h + 8:h + 8 + int(w * hh * bpp)]


def over_black(rgba):
    for o in range(0, len(rgba), 4):
        a = rgba[o + 3]
        rgba[o:o + 4] = bytes((rgba[o] * a // 255, rgba[o + 1] * a // 255, rgba[o + 2] * a // 255, 255))
    return rgba


def main():
    args = sys.argv[1:]
    preview = '--preview' in args
    args = [a for a in args if a != '--preview']
    out_dir = args[0]
    os.makedirs(out_dir, exist_ok=True)
    for path in args[1:]:
        g1t = unwrap(open(path, 'rb').read())
        stem = os.path.splitext(os.path.basename(path))[0]
        for i, fmt_id, fmt, w, h, data in textures(g1t):
            if fmt is None:
                print(f'{stem}[{i}]: unknown format {fmt_id:#x} {w}x{h} - skipped')
                continue
            name = os.path.join(out_dir, f'{stem}_{i:02d}_{fmt}_{w}x{h}.png')
            pixels = decode(fmt, w, h, data)
            write_png(name, w, h, over_black(pixels) if preview else pixels)
            print(name)


if __name__ == '__main__':
    main()
