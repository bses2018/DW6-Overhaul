"""LZP2 decompression (Koei, Dynasty Warriors 6).

Reverse engineered from DW6_WIN.exe FUN_00520e80. A compressed LINKDATA entry
is a sequence of independent blocks, each padded to 0x800 bytes:

    char magic[4] = "LZP2"
    u32  version          (0x3F8147AE == 1.01f)
    u32  size             decompressed size of this block
    u32  zsize            compressed payload size
    u8   payload[zsize]   control-byte stream, terminated by 0x00

Control byte c:
    0x00            end of block
    0x01..0x3F      copy c literal bytes
    0x40..0x7F      fill: n = ((c & 0x3F) << 8 | next) + 4, value = byte after that
    0x80..0xFF      match: len = ((c >> 3) & 0xF) + 3,
                    dist = ((c & 7) << 8 | next) + 1, copy from output - dist
"""
import struct

MAGIC = b'LZP2'
BLOCK_ALIGN = 0x800


def decode_block(src, pos, end, out):
    while pos < end:
        c = src[pos]
        if c == 0:
            return pos + 1
        if c & 0x80:
            dist = ((c & 7) << 8 | src[pos + 1]) + 1
            n = ((c >> 3) & 0xF) + 3
            pos += 2
            start = len(out) - dist
            if start < 0:
                raise ValueError('LZP2 match before start of output')
            if dist >= n:
                out += out[start:start + n]
            else:  # overlapping copy
                for k in range(n):
                    out.append(out[start + k])
        elif c & 0x40:
            n = ((c & 0x3F) << 8 | src[pos + 1]) + 4
            out += bytes((src[pos + 2],)) * n
            pos += 3
        else:
            out += src[pos + 1:pos + 1 + c]
            pos += 1 + c
    return pos


def decompress(data, size, endian='<'):
    out = bytearray()
    pos = 0
    while len(out) < size:
        if data[pos:pos + 4] != MAGIC:
            raise ValueError(f'missing LZP2 block header at {pos:#x}')
        bsize, bzsize = struct.unpack_from(endian + 'II', data, pos + 8)
        before = len(out)
        decode_block(data, pos + 16, pos + 16 + bzsize, out)
        if len(out) - before != bsize:
            raise ValueError(f'block at {pos:#x}: got {len(out) - before:#x} bytes, expected {bsize:#x}')
        pos = (pos + 16 + bzsize + BLOCK_ALIGN - 1) & ~(BLOCK_ALIGN - 1)
    if len(out) != size:
        raise ValueError(f'decompressed {len(out):#x} bytes, expected {size:#x}')
    return bytes(out)


def compress(data, endian='<', block_size=0x80000):
    """Minimal LZP2 encoder (literals + fills + greedy matches) for repacking."""
    out = bytearray()
    for b0 in range(0, len(data), block_size):
        blk = data[b0:b0 + block_size]
        payload = _encode(blk)
        out += MAGIC + bytes.fromhex('ae47813f') if endian == '<' else MAGIC + bytes.fromhex('3f8147ae')
        out += struct.pack(endian + 'II', len(blk), len(payload)) + payload
        out += b'\0' * ((-len(out)) % BLOCK_ALIGN)
    return bytes(out)


def _encode(blk):
    res = bytearray()
    lit = bytearray()
    table = {}
    i, n = 0, len(blk)

    def flush():
        for k in range(0, len(lit), 0x3F):
            part = lit[k:k + 0x3F]
            res.append(len(part))
            res.extend(part)
        lit.clear()

    while i < n:
        # run of identical bytes -> fill
        r = 1
        while i + r < n and blk[i + r] == blk[i] and r < 0x3FFF + 4:
            r += 1
        if r >= 4:
            flush()
            v = r - 4
            res += bytes((0x40 | (v >> 8), v & 0xFF, blk[i]))
            i += r
            continue
        # greedy match within 2048 bytes, max length 18
        best_len, best_dist = 0, 0
        if i + 3 <= n:
            key = blk[i:i + 3]
            for cand in reversed(table.get(key, ())):
                d = i - cand
                if d > 0x800:
                    break
                ln = 3
                while ln < 18 and i + ln < n and blk[cand + ln] == blk[i + ln]:
                    ln += 1
                if ln > best_len:
                    best_len, best_dist = ln, d
                    if ln == 18:
                        break
        if best_len >= 3:
            flush()
            d = best_dist - 1
            res += bytes((0x80 | ((best_len - 3) << 3) | (d >> 8), d & 0xFF))
            step = best_len
        else:
            lit.append(blk[i])
            step = 1
        for k in range(i, min(i + step, n - 2)):
            table.setdefault(blk[k:k + 3], []).append(k)
        i += step
    flush()
    res.append(0)
    return bytes(res)
