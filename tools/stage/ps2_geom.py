"""PS2 stage geometry entry 1032+k: OFS pack of 13 parts (static, stdlib only, `python -I`).

    python -I ps2_geom.py parts  k                part table
    python -I ps2_geom.py models k [--v]          part-3 model table + VIF decode stats
    python -I ps2_geom.py sheet  k out.obj        every part-3 model, laid out on a grid, as OBJ
    python -I ps2_geom.py georeuse [k ...]        geometry-only model reuse (texture ids ignored)

Parts (k = 1 Hu Lao sizes):
   0  623,040  terrain heightfield (tools/stage/terrain.py) + 912-byte texture patch table
   1  341,568  spatial index (24x24 sector heads + offset lists), not decoded
   2    8,064  one 64-byte GS A+D setup per bank texture (MIPTBP1, TEX1, CLAMP_1, TEX0 = texture index)
   3 2,334,832 object models: first_off/48 records {u32 off, 0, u32 flags, 0, f32 bbmin[4], bbmax[4]},
               then per model one or more CHUNKS (one per texture): header {u32 chunk size in bytes
               (0xFFFFFFFF = last chunk), u32 TEXTURE = index into the stage bank 1004+k, u32 n, 0},
               then VIF: UNPACK V4-32 num 2 {u32 b (1-17, not the texture), 0, 0, u32 m} + GIFtag, or num 1
               GIFtag only; UNPACK V3-32 positions (num = nv, or 2*nv: the second half are unit normals),
               UNPACK V4-32 colours (f32 r g b a, 0x80 = 1.0), UNPACK V2-32 UVs; MSCAL ends a chunk.
               GIFtag: NLOOP = nv, PRIM 0x7C = triangle strip, 0x7B = triangle list; REGS 0x412.
               decode_model() reads a whole model as one VIF stream: the last chunk's 0xFFFFFFFF header
               parses as an UNPACK and that chunk is lost (about 9% of all vertices, 2,439 of 5,012 models).
               It is kept as is because geo_hash() and the pairing keys (cache/pairs*.json) are built on it;
               ps2_props.decode_chunks() is the complete decoder (docs/re/ps2_maps.md section 7).
   4    3,136  light / fog table (see tools/stage/ps2_families.py)
   5  235,552  per-instance collision (ps2_props.p5_entry): bbox, u32 ntri, u32 nvert, 0, 0, ntri x 32-byte
               planes, nvert x xyz1 (triangle soup), or ntri 1 / nvert 0 = primitive; offset 0x80000000 = none
   6  215,072  world-space collision / instance records (bbox, counts, normals): not decoded
   7  447,008  object instances: groups {48-byte header + n x 144-byte instance}; instance u32 at +132
               = part-3 model index (decoded in tools/stage/pairing.py)
   8-11        small tables (light grid 24x24 floats, 24x24 bytes, ...)
  12    1,216  "SSD__000" footer
"""
import hashlib
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402


def parts(k):
    d = ps2fmt.load(1032 + k)
    return d, ps2fmt.parse_ofs(d)


def model_table(k):
    d, P = parts(k)
    o, s = P[3]
    p = d[o:o + s]
    first, = struct.unpack_from('<I', p, 0)
    n = first // 48
    recs = [struct.unpack_from('<4I8f', p, 48 * i) for i in range(n)]
    # offset 0 = empty slot; a model ends at the next larger offset
    starts = sorted(set(r[0] for r in recs if r[0]) | {s})
    offs = []
    for r in recs:
        if r[0] == 0:
            offs.append((0, 0))
        else:
            offs.append((r[0], next(x for x in starts if x > r[0])))
    return p, recs, offs


def decode_model(p, a, e):
    """-> list of batches {tex, prim, pos[], uv[], col[]} from the VIF stream in p[a:e]."""
    hdr = struct.unpack_from('<4I', p, a)
    q = a + 16
    batches = []
    cur = None
    tex = None
    while q + 4 <= e:
        code, = struct.unpack_from('<I', p, q)
        cmd, num = code >> 24, (code >> 16) & 0xFF
        if cmd & 0x60 == 0x60:
            vn, vl = (cmd >> 2) & 3, cmd & 3
            size = (([4, 2, 1, 2][vl] * (vn + 1) * num) + 3) & ~3
            data = q + 4
            if cmd & 0x6F == 0x6C and num in (1, 2) and (cur is None or cur.get('pos')):
                g = data + 16 * (num - 1)
                if num == 2:
                    tex, = struct.unpack_from('<I', p, data)
                lo0, lo1, regs = struct.unpack_from('<III', p, g)
                if regs == 0x412:
                    cur = {'tex': tex, 'nv': lo0 & 0x7FFF, 'prim': (lo1 >> 15) & 0x7FF, 'pos': [], 'uv': [], 'col': []}
                    batches.append(cur)
                    q = data + size
                    continue
            if cur is not None:
                if cmd & 0x6F == 0x68:
                    cur['pos'] = [struct.unpack_from('<3f', p, data + 12 * i) for i in range(num)]
                elif cmd & 0x6F == 0x6C:
                    cur['col'] = [struct.unpack_from('<4f', p, data + 16 * i) for i in range(num)]
                elif cmd & 0x6F == 0x64:
                    cur['uv'] = [struct.unpack_from('<2f', p, data + 8 * i) for i in range(num)]
            q = data + size
        else:
            q += 4
            if cmd in (0x14, 0x15, 0x17) and q + 16 > e:
                break
    return hdr, batches


def tris(b):
    nv = b['nv']
    if (b['prim'] & 7) == 4:
        return [(i - 2, i - 1, i) if i % 2 == 0 else (i - 1, i - 2, i) for i in range(2, nv)]
    if (b['prim'] & 7) == 3:
        return [(i, i + 1, i + 2) for i in range(0, nv - 2, 3)]
    return []


def geo_hash(batches):
    h = hashlib.md5()
    for b in batches:
        for v in b['pos'][:b['nv']]:
            h.update(struct.pack('<3i', *(int(round(c)) for c in v)))
        h.update(struct.pack('<I', b['prim']))
    return h.hexdigest()


def cmd_models(k, verbose):
    p, recs, offs = model_table(k)
    nb = nv = 0
    prims = {}
    kinds = {}
    for i in range(len(recs)):
        hdr, bs = decode_model(p, *offs[i])
        kinds[hdr[2]] = kinds.get(hdr[2], 0) + 1
        nb += len(bs)
        for b in bs:
            nv += b['nv']
            prims[b['prim']] = prims.get(b['prim'], 0) + 1
            if len(b['pos']) < b['nv']:
                print('  model %d short batch' % i)
        if verbose and i < 10:
            print('  model %d hdr %s, %d batches, tex ids %s, bbox %s' % (
                i, hdr, len(bs), sorted(set(b['tex'] for b in bs)), ['%.0f' % x for x in recs[i][4:7] + recs[i][8:11]]))
    print('stage %d: %d models, %d batches, %d verts, prims %s, model kinds %s' % (
        k, len(recs), nb, nv, {hex(a): c for a, c in prims.items()}, kinds))


def cmd_sheet(k, out):
    p, recs, offs = model_table(k)
    n = len(recs)
    cols = int(n ** 0.5) + 1
    spacing = 3000.0
    vi = 1
    with open(out, 'w') as f:
        f.write('# PS2 stage %d part-3 models on a %d-wide grid, %g units apart; PC axes (y up)\n' % (k, cols, spacing))
        for i in range(n):
            hdr, bs = decode_model(p, *offs[i])
            ox, oz = (i % cols) * spacing, (i // cols) * spacing
            f.write('o model%03d\n' % i)
            for b in bs:
                pos = b['pos'][:b['nv']]
                uv = b['uv'][:b['nv']] + [(0.0, 0.0)] * (b['nv'] - len(b['uv']))
                for (x, y, z), (s, t) in zip(pos, uv):
                    f.write('v %.2f %.2f %.2f\nvt %.4f %.4f\n' % (x + ox, -y, oz - z, s, 1 - t))
                for a, b2, c in tris(b):
                    if c < len(pos):
                        f.write('f %d/%d %d/%d %d/%d\n' % (vi + a, vi + a, vi + c, vi + c, vi + b2, vi + b2))
                vi += len(pos)
    print('wrote', out)


def cmd_georeuse(ks):
    per = {}
    for k in range(28):
        p, recs, offs = model_table(k)
        per[k] = [geo_hash(decode_model(p, *offs[i])[1]) for i in range(len(recs)) if offs[i][0]]
    for k in ks:
        others = {}
        for j in range(28):
            if j != k:
                for h in set(per[j]):
                    others.setdefault(h, set()).add(j)
        hit = [h for h in per[k] if h in others]
        base = [h for h in per[k] if any(j < 23 for j in others.get(h, ()))]
        src = {}
        for h in set(hit):
            for j in others[h]:
                src[j] = src.get(j, 0) + 1
        top = sorted(src.items(), key=lambda kv: -kv[1])[:5]
        print('stage %d: %d models; geometry found in another stage %d (%.0f%%), in base maps 0-22 %d (%.0f%%); top %s' % (
            k, len(per[k]), len(hit), 100.0 * len(hit) / len(per[k]), len(base), 100.0 * len(base) / len(per[k]), top))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    if a[0] == 'parts':
        d, P = parts(int(a[1]))
        for i, (o, s) in enumerate(P):
            print('%2d %#09x %9d  %s' % (i, o, s, d[o:o + 32].hex(' ', 4)))
    elif a[0] == 'models':
        cmd_models(int(a[1]), '--v' in a)
    elif a[0] == 'sheet':
        cmd_sheet(int(a[1]), a[2])
    elif a[0] == 'georeuse':
        cmd_georeuse([int(x) for x in a[1:]] or [23, 24, 25, 26, 27, 1, 7, 20, 21])


if __name__ == '__main__':
    main()
