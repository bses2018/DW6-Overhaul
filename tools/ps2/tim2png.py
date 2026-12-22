#!/usr/bin/env python3
"""Convert PS2 TIM2 images (from extracted/ps2 entries) to PNG. Standard library only.

Usage:
  python -I tim2png.py <entry-id or file> [more ...] -o OUTDIR

Handles 4/8-bit paletted (CSM1-swizzled or linear CLUT) and 16/24/32-bit direct
pictures. Every picture in the file is written (TIM2 'count' field, and also
TIM2 files concatenated back to back). PS2 alpha (0..0x80) is scaled to 0..0xFF.
"""
import argparse
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps2fmt  # noqa: E402


def _png(path, w, h, rgba):
    def chunk(t, b):
        c = struct.pack('>I', len(b)) + t + b
        return c + struct.pack('>I', zlib.crc32(t + b) & 0xFFFFFFFF)
    raw = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 6)))
        f.write(chunk(b'IEND', b''))


def _a(v):
    return min(255, v * 2)


def _color(fmt, b, o):
    if fmt == 1:  # 16-bit A1B5G5R5
        v = b[o] | b[o + 1] << 8
        return bytes(((v & 31) << 3, (v >> 5 & 31) << 3, (v >> 10 & 31) << 3, 255 if v & 0x8000 else 0))
    if fmt == 2:
        return bytes((b[o], b[o + 1], b[o + 2], 255))
    return bytes((b[o], b[o + 1], b[o + 2], _a(b[o + 3])))


_BPP = {1: 2, 2: 3, 3: 4}


def pictures(d):
    """Yield (width, height, rgba bytes, info) for every picture in a TIM2 blob."""
    pos = 0
    while pos + 16 <= len(d) and d[pos:pos + 4] == b'TIM2':
        count = struct.unpack_from('<H', d, pos + 6)[0]
        p = pos + 16 if d[pos + 5] == 0 else pos + 128
        for _ in range(count):
            total, clut_size, img_size, hdr_size, clut_colors, _pf, _mip, clut_type, img_type, w, h = \
                struct.unpack_from('<IIIHHBBBBHH', d, p)
            img = p + hdr_size
            clut = img + img_size
            out = bytearray()
            if img_type in (4, 5):
                cfmt = clut_type & 0x3F
                csz = _BPP.get(cfmt, 4)
                pal = [_color(cfmt, d, clut + k * csz) for k in range(clut_colors)]
                if img_type == 5 and not clut_type & 0x80 and clut_colors >= 256:
                    # CSM1: swap bits 3 and 4 of the index
                    pal = [pal[(k & 0xE7) | (k & 8) << 1 | (k & 16) >> 1] for k in range(256)] + pal[256:]
                black = b'\0\0\0\0'
                if img_type == 5:
                    for k in range(w * h):
                        i = d[img + k]
                        out += pal[i] if i < len(pal) else black
                else:
                    for k in range(w * h):
                        v = d[img + k // 2]
                        i = (v >> 4) if k & 1 else (v & 15)
                        out += pal[i] if i < len(pal) else black
            elif img_type in _BPP:
                bpp = _BPP[img_type]
                for k in range(w * h):
                    out += _color(img_type, d, img + k * bpp)
            else:
                out = bytearray(w * h * 4)
            yield w, h, bytes(out), dict(type=img_type, clut=clut_type, colors=clut_colors)
            p += total
        pos = (p + 15) & ~15
        while pos < len(d) and d[pos:pos + 4] != b'TIM2' and pos < len(d) and not any(d[pos:pos + 16]):
            pos += 16


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', nargs='+')
    ap.add_argument('-o', '--out', required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for s in a.src:
        if s.isdigit():
            d, stem = ps2fmt.load(int(s)), '%04d' % int(s)
        else:
            d, stem = open(s, 'rb').read(), os.path.splitext(os.path.basename(s))[0]
        start = d.find(b'TIM2')
        if start < 0:
            print(stem, 'no TIM2')
            continue
        for n, (w, h, rgba, info) in enumerate(pictures(d[start:])):
            path = os.path.join(a.out, '%s_%d.png' % (stem, n))
            _png(path, w, h, rgba)
            print(path, w, h, info)


if __name__ == '__main__':
    main()
