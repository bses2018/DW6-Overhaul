"""Render flat silhouettes of weapon meshes (PC G1M or PS2 `PS2 ` entry) to PNG.

    python -I silhouette.py <out_dir> <item> [<item> ...]
        item = path/to/W###.g1m  or  ps2:<entry>

Draws the blade plane (X = length, Z = width) above the edge view (X, Y), 1 px per unit,
with a grey grip marker at X = 0. Standard library only (zlib PNG writer).
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import g1m_dump  # noqa: E402
import ps2_wmodel  # noqa: E402
sys.path.insert(0, os.path.join(HERE, '..', 'ps2'))
import ps2fmt  # noqa: E402


def g1m_tris(path):
    d = open(path, 'rb').read()
    tris = []
    for m, v, p, s in g1m_dump.chunks(d):
        if m != 'GM1G':
            continue
        _, _, secs = g1m_dump.gm1g_sections(d, p)
        sec = {t: (q, s2) for t, q, s2 in secs}
        q, _ = sec[0x10004]
        n, = struct.unpack_from('<I', d, q + 8)
        o, vbufs = q + 12, []
        for _ in range(n):
            _u, stride, cnt = struct.unpack_from('<3I', d, o)
            vbufs.append([struct.unpack_from('<3f', d, o + 12 + stride * k) for k in range(cnt)])
            o += 12 + stride * cnt
        q, _ = sec[0x10007]
        n, = struct.unpack_from('<I', d, q + 8)
        o, ibufs = q + 12, []
        for _ in range(n):
            cnt, bits = struct.unpack_from('<II', d, o)
            w = bits // 8
            ibufs.append(struct.unpack_from('<%d%s' % (cnt, 'H' if w == 2 else 'I'), d, o + 8))
            o += 8 + ((cnt * w + 3) & ~3)
        q, _ = sec[0x10008]
        n, = struct.unpack_from('<I', d, q + 8)
        for i in range(n):
            f = struct.unpack_from('<14I', d, q + 12 + 56 * i)
            vb, ib, prim, vstart, vcount, istart, icount = f[1], f[7], f[9], f[10], f[11], f[12], f[13]
            idx = ibufs[ib][istart:istart + icount]
            verts = vbufs[vb]
            for k in range(2, len(idx)):
                if prim == 4:
                    a, b, c = idx[k - 2], idx[k - 1], idx[k]
                    if a == b or b == c or a == c:
                        continue
                elif k % 3 == 2:
                    a, b, c = idx[k - 2], idx[k - 1], idx[k]
                else:
                    continue
                if max(a, b, c) < len(verts):
                    tris.append((verts[a], verts[b], verts[c]))
    return tris


def ps2_tris(entry):
    sk, groups = ps2_wmodel.parse(ps2fmt.load(entry))
    ps2_wmodel.bind_vertices(sk, groups)      # skinned models: bind pose, not the raw per-bone positions
    tris = []
    for g in groups:
        for b in g['batches']:
            vs = b['verts']
            for i in range(2, len(vs)):
                if (b['prim'] & 7) == 4:
                    if not vs[i]['adc']:
                        tris.append((vs[i - 2]['bind_pos'], vs[i - 1]['bind_pos'], vs[i]['bind_pos']))
                elif i % 3 == 2:
                    tris.append((vs[i - 2]['bind_pos'], vs[i - 1]['bind_pos'], vs[i]['bind_pos']))
    return tris


def raster(tris, ax, ay, x0, y0, w, h, img, W, oy, col):
    for t in tris:
        pts = [(p[ax] - x0, p[ay] - y0) for p in t]
        minx = max(0, int(min(p[0] for p in pts)))
        maxx = min(w - 1, int(max(p[0] for p in pts)) + 1)
        miny = max(0, int(min(p[1] for p in pts)))
        maxy = min(h - 1, int(max(p[1] for p in pts)) + 1)
        (ax_, ay_), (bx, by), (cx, cy) = pts
        den = (by - cy) * (ax_ - cx) + (cx - bx) * (ay_ - cy)
        if abs(den) < 1e-9:
            continue
        for yy in range(miny, maxy + 1):
            for xx in range(minx, maxx + 1):
                px, py = xx + 0.5, yy + 0.5
                l1 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
                l2 = ((cy - ay_) * (px - cx) + (ax_ - cx) * (py - cy)) / den
                if l1 >= -0.02 and l2 >= -0.02 and 1 - l1 - l2 >= -0.02:
                    img[(oy + yy) * W + xx] = col


def write_png(path, W, H, img):
    raw = b''.join(b'\0' + bytes(c for px in img[y * W:(y + 1) * W] for c in px) for y in range(H))
    def chunk(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for item in sys.argv[2:]:
        if item.startswith('ps2:'):
            tris, name = ps2_tris(int(item[4:])), 'ps2_%s' % item[4:]
        else:
            tris, name = g1m_tris(item), os.path.splitext(os.path.basename(item))[0]
        x0, W = -100, 420
        H1, H2 = 120, 40
        img = [(255, 255, 255)] * (W * (H1 + H2 + 2))
        for yy in range(H1 + H2 + 2):
            img[yy * W - x0] = (200, 200, 200)
        for xx in range(W):
            img[(H1) * W + xx] = (200, 200, 200)
        raster(tris, 0, 2, x0, -H1 // 2, W, H1, img, W, 0, (20, 20, 120))
        raster(tris, 0, 1, x0, -H2 // 2, W, H2, img, W, H1 + 2, (120, 20, 20))
        write_png(os.path.join(out, name + '.png'), W, H1 + H2 + 2, img)
        print(name, len(tris), 'triangles')


if __name__ == '__main__':
    main()
