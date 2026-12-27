"""Ground of Jiang Dong, He Bei, Tong Gate and Ru Xu Kou from the player's own DW6 Empires disc (PS3).

    python -I tools/ps3/stage_ground.py build <iso|folder> <base folder> <out folder> [NN ...]
    python -I tools/ps3/stage_ground.py test  <iso|folder> <PC ground folder> [map ...]

build: NN = our file number (24-27, default all). <base folder> holds the stageNN.sdf made from the PS2 disc
(tools/stage/sdf_compile.py); <out folder> gets stageNN.sdf, stageNN.g1t and stageNNlow.g1t, for 25-27 also
stageNNfar.sdf and stageNNfar.g1t, the mountains on the horizon (tools/stage/horizon.py). The base files are only
read: they stay the version for players without the Empires disc.
test: converts regular maps and compares them with the PC's own files.

From Empires: layer textures, blend maps, tiling, layers per cell and patch, material values, baked vertex colours,
distant ground. These belong together and must not be mixed with the PS2 build's. The hills outside the walkable ground
are Empires' too (tools/stage/hills.py). From our file: all other heights, triangles, diagonals, so bases, gates,
collision and bridges do not move (docs/re/sm5mod_ps3maps.md 10). The hills need ../cell and ../obj next to the base
folder, as in the installed content; without them they stay ours.
Colours are taken as they are: Empires left the ground colours of the regular maps unchanged.
Standard library only.
"""
import array
import os
import struct
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'stage'))
import empires  # noqa: E402
import hills  # noqa: E402
import horizon  # noqa: E402
import sdf  # noqa: E402

TERRAIN, LAYERS, LOW = 1473, 1543, 1578     # + map number k of the disc
FAR, FAR_LAYERS = 1508, 1613                # mountains on the horizon
MAPS = {24: 23, 25: 24, 26: 25, 27: 26}     # our file number -> k (27 on the disc is not Jie Ting)
WMIN = 24                                   # a layer counts in a cell from this weight on (as in ground_paint.py)


def _swap(b, code):
    x = array.array(code, b)
    x.byteswap()
    return x.tobytes()


def terrain_to_pc(d):
    """'_FDS0500' (big-endian) -> 'SDF_0050'. Restart indices in the triangle lists stay: we use our own lists."""
    if d[:8] != b'_FDS0500':
        raise ValueError('not an Empires terrain')
    out, o = [_swap(d[:20], 'I')], 20
    while o < len(d):
        tag = _swap(d[o:o + 8], 'I')
        size, pad = struct.unpack_from('>II', d, o + 8)
        if size < 16 or o + size > len(d):
            raise ValueError('bad chunk at %#x' % o)
        b = d[o + 16:o + size]
        if tag == b'SDFC0050':
            r = _swap(b[:4], 'I') + _swap(b[4:], 'H')
        else:
            r = bytearray(_swap(b, 'I'))
            if tag == b'SDFV0010':          # u16 height, u16 0; the colour is four plain bytes
                for i in range(4, len(b), 20):
                    r[i:i + 4] = _swap(b[i:i + 4], 'H')
                    r[i + 16:i + 20] = b[i + 16:i + 20]
            elif tag == b'SDFX0010':        # flags are plain bytes
                for i in range(4, len(b), 16):
                    r[i + 12:i + 16] = b[i + 12:i + 16]
        out.append(tag + struct.pack('<II', size, pad) + bytes(r))
        o += size
    return b''.join(out)


def g1t_to_pc(d):
    """'G1TG0050' (big-endian, PS3) -> 'GT1G0500'. DXT blocks are the same on both."""
    if d[:4] != b'G1TG':
        raise ValueError('not an Empires texture file')
    size, table, n, _platform, ext = struct.unpack_from('>5I', d, 8)
    out = bytearray(d)
    out[:8] = _swap(d[:8], 'I')
    struct.pack_into('<5I', out, 8, size, table, n, 0, ext)
    out[28:table] = _swap(d[28:table], 'I')
    out[table:table + 4 * n] = _swap(d[table:table + 4 * n], 'I')
    for i in range(n):
        h = table + struct.unpack_from('>I', d, table + 4 * i)[0]
        for j in (0, 2, 4, 5, 6, 7):        # two 4-bit fields a byte, the other way round; byte 1 is the format
            out[h + j] = (d[h + j] & 15) << 4 | d[h + j] >> 4
        if out[h + 1] not in (6, 7, 8):
            raise ValueError('texture %d has format %d' % (i, out[h + 1]))
    return bytes(out)


def blend_cells(g, cx, cz, n):
    """Layer bits a cell from the blend maps (4 x 4 texels round the cell), for cells Empires leaves open."""
    import ground_paint as gp
    ents = gp.g1t_entries(g)
    img = [gp.dxt3_decode(e[2], e[3], g[e[5]:e[5] + e[2] * e[3]]) for e in ents[n:]]
    tw = ents[n][2]

    def bits(x, z):
        best = [0] * n
        for ty in range(max(0, 2 * z - 1), min(tw, 2 * z + 3)):
            for tx in range(max(0, 2 * x - 1), min(tw, 2 * x + 3)):
                for L in range(n):
                    best[L] = max(best[L], img[L // 3][4 * (ty * tw + tx) + L % 3])
        m = sum(1 << L for L in range(n) if best[L] >= WMIN)
        return m or 1 << max(range(n), key=lambda L: best[L])
    return bits


def merge(base, emp, g):
    """Our geometry with the Empires painting. -> (SDF, report)"""
    for f in ('cells_x', 'cells_z', 'cell', 'pv', 'lods', 'dyn'):
        if base.L[f] != emp.L[f]:
            raise ValueError('%s differs: %s and %s' % (f, base.L[f], emp.L[f]))
    n, cx, cz, pv = len(emp.layers), emp.cx, emp.cz, emp.pv
    allb = (1 << n) - 1
    bits, filled, cells = None, 0, []
    for i, (a, b) in enumerate(zip(base.cells, emp.cells)):
        m = b & allb
        if a & sdf.SOLID and not (m and b & sdf.SOLID):
            bits = bits or blend_cells(g, cx, cz, n)
            m |= bits(i % cx, i // cx)
            filled += 1
        cells.append(a & 0xF000 | m)
    base.cells = cells
    base.layers, base._x_raw = emp.layers, emp._x_raw
    base.B, base._b_raw, base.M, base.rgba = emp.B, emp._b_raw, emp.M, emp.rgba
    base.L['tex_w'], base.L['tex_h'] = emp.L['tex_w'], emp.L['tex_h']
    added = 0
    npx = cx // (pv - 1)
    pl = [list(p) for p in emp.patch_layers]
    if filled:      # the layers of filled cells must be drawn by their patch too
        for i, (a, b) in enumerate(zip(cells, emp.cells)):
            if a & allb != b & allb or not b & sdf.SOLID:
                p = pl[i // cx // (pv - 1) * npx + i % cx // (pv - 1)]
                for L in range(n):
                    if a >> L & 1 and L not in p:
                        p.append(L)
                        added += 1
    base.patch_layers = [tuple(p) for p in pl]
    return base, dict(filled_cells=filled, added_patch_layers=added, layers=n)


def build(src, base_dir, out, nns):
    arc = empires.Archive(src)
    os.makedirs(out, exist_ok=True)
    for nn in nns:
        k = MAPS[nn]
        base = sdf.load(os.path.join(base_dir, 'stage%02d.sdf' % nn))
        geo = [c & 0xF000 for c in base.cells], base.lists
        g = g1t_to_pc(arc.load(LAYERS + k))
        low = g1t_to_pc(arc.load(LOW + k))
        emp = sdf.parse(terrain_to_pc(arc.load(TERRAIN + k)))
        s, rep = merge(base, emp, g)
        around = hills.files(os.path.join(base_dir, '..'), nn)
        if all(os.path.exists(p) for p in around):
            rep['hills'] = hills.finish(*around, nn, s, emp)
        data = sdf.write(s)
        b = sdf.parse(data)
        if ([c & 0xF000 for c in b.cells], b.lists) != geo:
            raise ValueError('stage%02d: the triangles changed' % nn)
        errs = sdf.check(b, strict_cover=True)
        if errs:
            raise ValueError('stage%02d: %s' % (nn, '; '.join(errs[:3])))
        files = [('stage%02d.sdf', data), ('stage%02d.g1t', g), ('stage%02dlow.g1t', low)]
        if nn in horizon.LIFT:
            far = horizon.from_empires(nn, sdf.parse(terrain_to_pc(arc.load(FAR + k))), g1t_to_pc(arc.load(FAR_LAYERS + k)))
            files += zip(('stage%02dfar.sdf', 'stage%02dfar.g1t'), far)
        for name, blob in files:
            with open(os.path.join(out, name % nn), 'wb') as f:
                f.write(blob)
        print('stage%02d from Empires map %d: %s' % (nn, k, rep))


def test(src, pc, maps=range(23)):
    arc = empires.Archive(src)
    bad = 0
    for k in maps:
        a = g1t_to_pc(arc.load(LAYERS + k))
        b = open(os.path.join(pc, 'stage%02d.g1t' % k), 'rb').read()
        la = g1t_to_pc(arc.load(LOW + k))
        lb = open(os.path.join(pc, 'stage%02dlow.g1t' % k), 'rb').read()
        s, q = sdf.parse(terrain_to_pc(arc.load(TERRAIN + k))), sdf.load(os.path.join(pc, 'stage%02d.sdf' % k))
        head = a[:struct.unpack_from('<I', a, 12)[0] + 4 * struct.unpack_from('<I', a, 16)[0]]
        ok = head == b[:len(head)] and len(a) == len(b) and la[:0x2C] == lb[:0x2C] and len(la) == len(lb)
        for z in (s, q):                    # Empires lowered some maps and scaled their heights anew
            z.L.pop('hscale'), z.L.pop('_raw_hscale')
        ok = ok and (s.L, s.layers, s.B, s.M) == (q.L, q.layers, q.B, q.M)
        blocks = range(0x2C, len(la) - 15, 16)      # colour halves of the DXT5 blocks; Empires packed the alpha anew
        col = sum(la[i + 8:i + 16] == lb[i + 8:i + 16] for i in blocks) / len(blocks)
        ok = ok and col > 0.98
        bad += not ok
        print('%02d %s same colours in the distant ground %.3f' % (k, 'ok ' if ok else 'BAD', col))
    print('failed: %d' % bad)
    return bad


def main():
    if len(sys.argv) >= 5 and sys.argv[1] == 'build':
        build(sys.argv[2], sys.argv[3], sys.argv[4], [int(x) for x in sys.argv[5:]] or sorted(MAPS))
    elif len(sys.argv) >= 4 and sys.argv[1] == 'test':
        sys.exit(1 if test(sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4:]] or range(23)) else 0)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
