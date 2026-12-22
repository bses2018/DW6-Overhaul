"""Read bytes at a virtual address from a PE file (static, read-only).
usage: python -I pe_read.py <exe> <va hex> <len> [fmt]
fmt: x (hex dump, default), b (u8 list), h (u16), i (u32), s (C string)"""
import struct, sys


def load(path):
    d = open(path, 'rb').read()
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    nsec = struct.unpack_from('<H', d, pe + 6)[0]
    opt = struct.unpack_from('<H', d, pe + 20)[0]
    base = struct.unpack_from('<I', d, pe + 24 + 28)[0]
    secs = []
    for i in range(nsec):
        o = pe + 24 + opt + i * 40
        vs, va, rs, ro = struct.unpack_from('<IIII', d, o + 8)
        secs.append((va, max(vs, rs), ro, rs))
    return d, base, secs


def read(img, va, n):
    d, base, secs = img
    rva = va - base
    for sva, sz, ro, rs in secs:
        if sva <= rva < sva + sz:
            off = rva - sva
            out = d[ro + off: ro + min(off + n, rs)]
            return out + b'\0' * (n - len(out))
    raise ValueError('VA %x not mapped' % va)


def off_of(img, va):
    d, base, secs = img
    rva = va - base
    for sva, sz, ro, rs in secs:
        if sva <= rva < sva + rs:
            return ro + rva - sva
    return None


if __name__ == '__main__':
    img = load(sys.argv[1])
    va = int(sys.argv[2], 16); n = int(sys.argv[3], 0)
    fmt = sys.argv[4] if len(sys.argv) > 4 else 'x'
    b = read(img, va, n)
    if fmt == 's':
        print(b.split(b'\0')[0].decode('latin1'))
    elif fmt in 'bhi':
        w = {'b': 1, 'h': 2, 'i': 4}[fmt]; c = {'b': 'B', 'h': 'H', 'i': 'I'}[fmt]
        v = struct.unpack('<%d%s' % (n // w, c), b[:n // w * w])
        print(' '.join(hex(x) for x in v))
    else:
        for i in range(0, n, 16):
            print('%08x: %s' % (va + i, b[i:i + 16].hex(' ')))
    print('file offset of VA: %s' % hex(off_of(img, va) or 0))
