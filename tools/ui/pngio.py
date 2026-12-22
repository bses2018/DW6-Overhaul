import struct, zlib
def read_png(path):
    d = open(path, 'rb').read()
    p, idat = 8, b''
    while p < len(d):
        n, t = struct.unpack_from('>I4s', d, p)
        body = d[p+8:p+8+n]
        if t == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body)
        elif t == b'IDAT':
            idat += body
        p += 12 + n
    bpp = {6:4, 2:3, 0:1, 4:2}[ctype]
    raw = zlib.decompress(idat); stride = w*bpp
    out = bytearray(); prev = bytearray(stride); o = 0
    for _ in range(h):
        f = raw[o]; line = bytearray(raw[o+1:o+1+stride]); o += 1+stride
        for i in range(stride):
            a = line[i-bpp] if i >= bpp else 0; b = prev[i]; c = prev[i-bpp] if i >= bpp else 0
            if f == 1: line[i] = (line[i]+a) & 255
            elif f == 2: line[i] = (line[i]+b) & 255
            elif f == 3: line[i] = (line[i]+((a+b)>>1)) & 255
            elif f == 4:
                pp = a+b-c; pa, pb, pc = abs(pp-a), abs(pp-b), abs(pp-c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line; prev = line
    if bpp != 4:
        rgba = bytearray()
        for i in range(w*h):
            px = out[i*bpp:(i+1)*bpp]
            if bpp == 3: rgba += px + b'\xff'
            elif bpp == 1: rgba += bytes((px[0],)*3) + b'\xff'
            else: rgba += bytes((px[0],)*3) + bytes((px[1],))
        out = rgba
    return w, h, out
def write_png(path, w, h, rgba):
    raw = b''.join(b'\x00' + bytes(rgba[y*w*4:(y+1)*w*4]) for y in range(h))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t+b) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
def crop(w, h, px, x0, y0, cw, ch):
    out = bytearray(cw*ch*4)
    for y in range(ch):
        out[y*cw*4:(y+1)*cw*4] = px[((y0+y)*w + x0)*4:((y0+y)*w + x0 + cw)*4]
    return out
def paste(dw, dst, sw, sh, src, x0, y0):
    for y in range(sh):
        dst[((y0+y)*dw + x0)*4:((y0+y)*dw + x0 + sw)*4] = src[y*sw*4:(y+1)*sw*4]
