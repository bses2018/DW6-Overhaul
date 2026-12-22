"""PC stage object files: S##-Opl2.bin, KLDM model packs (S##-ModelH/M/L/C/R.bin), G1M stats.

Static analysis, standard library only. Run with `python -I`.

    python -I pc_stage.py opl2  NN [--v]     Opl2 sections, model table, part table
    python -I pc_stage.py check              parse -> rebuild round trip and index-range checks, maps 0-22
    python -I pc_stage.py model NN A         one Opl2 model: bbox, parts, H/M/L G1M stats, textures

S##-Opl2.bin (parser FUN_0048af80; every field below holds on all 23 PC maps):
  0x00 "MDL ", u32 0, u32 size?, u32 0, u32 nmodel, 12 zero
  0x20 model table, nmodel x 48 B: {f32 bbmin[4], f32 bbmax[4], u32 id, u32 nplace, 0, 0}
       ids are a permutation of 0..nmodel-1 (the table is not in id order); nplace = length of
       this model's placement run. sec3 is indexed by id.
       Placement rotation: ry_pc = -ry_ps2 (PS2 part-7 instances, tools/stage/pairing.py).
  placements: u32 n, 12 zero, n x 48 B {f32 pos[4] (w 1), f32 rot[4] (0, ry, 0, 0), i32 group, u32 model, 0, 0}
       group -1 = scenery, base*100 + part = ACT/POIN structure. Sorted in runs, in model-table order.
  sec3 (model -> parts): u32 n (= nmodel), u32 s1, u32 s2, 0; u32 off[n] (s1 bytes, padded);
       s2 bytes of records at off[i]: {f32 pos[4], 16 zero, u32 flag, u32 nparts, 0, 0},
       then nparts x 64 B {u32 part, 0, 0, 0, f32 scale[4], f32 rot[4], f32 pos[4]}  (part-local transform)
  sec4 (parts): u32 n, 12 zero, n x 960 B {u32 H, u32 M, u32 L (G1M index in ModelH/M/L, -1 = none),
       u32 C (index into ModelC and Coll, -1 = none; max = their count - 1 on all 23 maps),
       u32 type (0-249, an index into the global table of sec5), u32, u32 (high half = n points), ...,
       from +512 n x f32 xyz (attach / emitter points, part space), from +896 n x u32 small codes (max 25
       on S01; read as type codes, not proven not to be indices)}
  sec5: u32 a, u32 b, u32 arr[b] (ModelH G1M indices: the meshes not referenced by sec4, e.g. spawned
       gimmick objects; sec4 H refs + arr cover all of ModelH), u32 250, then a 250 x 100-byte table that
       is byte-identical on all 23 maps.
S##-Coll.bin: "COLK0000", u32 n (= ModelC count), u32 header size (= align16(16 + 4n)), u32 off[n]
  (from file start; the first equals the header size); entry i runs to off[i+1] / end of file.
KLDM pack: "KLDM0060", u32 count, char tag[2] + 2 zero ("IH", "IM", "IL", "OC", "IR"), then count G1Ms
  ("_M1G", version, u32 size, ...) back to back. A 16-byte pack is empty. Tags are IH, IM, OL, OC, IR on
  every map. ModelR is non-empty exactly on the 17 maps that ship S##-Opl2w.bin, and its count equals the
  Opl2w count (S07: 155): R holds the water meshes placed by Opl2w.
G1M chunks: G1MF, G1MS, G1MM, G1MG. G1MG: "DX9\\0", 0, f32 bbox[6], u32 nsec, then sections
  {u32 type, u32 size}: 0x10002 materials {0, ntex, ?, ?, ntex x {u16 tex, u16 layer, u16 type, u16 sub,
  u16 tilex, u16 tiley}}, 0x10004 vertex buffers {u32 n, n x {0, stride, count} + data},
  0x10007 index buffers {u32 n, n x {count, type (0x10 = u16)} + data}.
"""
import hashlib
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OBJ = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'obj')


def path(k, suffix):
    return os.path.join(OBJ, 'S%02d-%s' % (k, suffix))


def read(k, suffix):
    with open(path(k, suffix), 'rb') as f:
        return f.read()


# ---------------------------------------------------------------- Opl2
def parse_opl2(d):
    """-> dict with every section; build_opl2(parse_opl2(d)) == d on all 23 PC maps."""
    n = struct.unpack_from('<I', d, 0x10)[0]
    hdr = d[:0x20]
    models = [list(struct.unpack_from('<8f4I', d, 0x20 + 48 * i)) for i in range(n)]
    o = 0x20 + 48 * n
    npl = struct.unpack_from('<I', d, o)[0]
    pl_hdr = d[o:o + 16]
    places = [list(struct.unpack_from('<8fiIII', d, o + 16 + 48 * i)) for i in range(npl)]
    o3 = o + 16 + 48 * npl
    n3, s1, s2, z3 = struct.unpack_from('<4I', d, o3)
    tab = o3 + 16
    offs = struct.unpack_from('<%dI' % n3, d, tab)
    data = tab + s1
    recs = []
    for i in range(n3):
        e = offs[i + 1] if i + 1 < n3 else s2
        recs.append(d[data + offs[i]:data + e])
    o4 = data + s2
    n4 = struct.unpack_from('<I', d, o4)[0]
    sec4_hdr = d[o4:o4 + 16]
    parts = [d[o4 + 16 + 960 * i:o4 + 16 + 960 * (i + 1)] for i in range(n4)]
    o5 = o4 + 16 + 960 * n4
    return {'hdr': hdr, 'models': models, 'pl_hdr': pl_hdr, 'places': places,
            'sec3_z': z3, 'sec3_pad': d[tab + 4 * n3:data], 'sec3': recs,
            'sec4_hdr': sec4_hdr, 'sec4': parts, 'sec5': d[o5:]}


def build_opl2(p):
    out = bytearray()
    hdr = bytearray(p['hdr'])
    struct.pack_into('<I', hdr, 0x10, len(p['models']))
    out += hdr
    for m in p['models']:
        out += struct.pack('<8f4I', *m)
    pl_hdr = bytearray(p['pl_hdr'])
    struct.pack_into('<I', pl_hdr, 0, len(p['places']))
    out += pl_hdr
    for q in p['places']:
        out += struct.pack('<8fiIII', *q)
    recs = p['sec3']
    n3 = len(recs)
    pad = p['sec3_pad']
    s1 = 4 * n3 + len(pad)
    if s1 % 16:  # keep the table 16-byte aligned as on PC (pad with zeros)
        pad = pad + bytes(16 - s1 % 16)
        s1 = 4 * n3 + len(pad)
    offs, o = [], 0
    for r in recs:
        offs.append(o)
        o += len(r)
    out += struct.pack('<4I', n3, s1, o, p['sec3_z'])
    out += struct.pack('<%dI' % n3, *offs) + pad
    for r in recs:
        out += r
    s4 = bytearray(p['sec4_hdr'])
    struct.pack_into('<I', s4, 0, len(p['sec4']))
    out += s4
    for r in p['sec4']:
        out += r
    out += p['sec5']
    struct.pack_into('<I', out, 8, struct.unpack_from('<I', p['hdr'], 8)[0])
    return bytes(out)


def sec3_record(r):
    """-> (pos[4], flag, [(part, scale[4], rot[4], pos[4])])"""
    pos = struct.unpack_from('<4f', r, 0)
    flag, npart = struct.unpack_from('<2I', r, 32)
    parts = []
    for j in range(npart):
        b = 48 + 64 * j
        parts.append((struct.unpack_from('<I', r, b)[0], struct.unpack_from('<4f', r, b + 16),
                      struct.unpack_from('<4f', r, b + 32), struct.unpack_from('<4f', r, b + 48)))
    return pos, flag, parts


def sec4_lods(r):
    """-> (H, M, L, C, type); -1 = none. C indexes both ModelC and Coll."""
    h, m, l_, c, kind = struct.unpack_from('<5I', r, 0)
    f = lambda v: -1 if v == 0xFFFFFFFF else v  # noqa: E731
    return f(h), f(m), f(l_), f(c), kind


def colk_split(d):
    n, hs = struct.unpack_from('<2I', d, 8)
    offs = list(struct.unpack_from('<%dI' % n, d, 16)) + [len(d)]
    return [d[offs[i]:offs[i + 1]] for i in range(n)]


def colk_build(entries):
    n = len(entries)
    hs = (16 + 4 * n + 15) & ~15
    offs, o = [], hs
    for e in entries:
        offs.append(o)
        o += len(e)
    head = b'COLK0000' + struct.pack('<2I', n, hs) + struct.pack('<%dI' % n, *offs)
    return head + bytes(hs - len(head)) + b''.join(entries)


# ---------------------------------------------------------------- KLDM / G1M
def kldm(d):
    """-> (tag, [g1m bytes])"""
    count = struct.unpack_from('<I', d, 8)[0]
    tag = d[12:14].decode('ascii', 'replace')
    out, q = [], 16
    for _ in range(count):
        size = struct.unpack_from('<I', d, q + 8)[0]
        out.append(d[q:q + size])
        q += size
    return tag, out


def g1m_stats(g, positions=False):
    """-> dict(nv, ni, bbox, tex[], nmat) from the G1MG chunk of one G1M; with positions=True also
    vhash (md5 of rounded positions) and vbox (position bounds)."""
    hs = struct.unpack_from('<I', g, 12)[0]
    c = hs
    res = {'nv': 0, 'ni': 0, 'bbox': None, 'vhash': '', 'tex': [], 'nmat': 0}
    while c + 12 <= len(g):
        tag = g[c:c + 4]
        csz = struct.unpack_from('<I', g, c + 8)[0]
        if tag == b'GM1G':
            res['bbox'] = struct.unpack_from('<6f', g, c + 0x14)
            nsec = struct.unpack_from('<I', g, c + 0x2C)[0]
            s = c + 0x30
            h = hashlib.md5()
            for _ in range(nsec):
                t, ss = struct.unpack_from('<II', g, s)
                body = s + 8
                if t == 0x10002:
                    nm = struct.unpack_from('<I', g, body)[0]
                    res['nmat'] = nm
                    q = body + 4
                    for _ in range(nm):
                        ntex = struct.unpack_from('<I', g, q + 4)[0]
                        for j in range(ntex):
                            tex, layer, ttype = struct.unpack_from('<3H', g, q + 16 + 12 * j)
                            res['tex'].append((tex, ttype))
                        q += 16 + 12 * ntex
                elif t == 0x10004:
                    nb = struct.unpack_from('<I', g, body)[0]
                    q = body + 4
                    for _ in range(nb):
                        _, stride, cnt = struct.unpack_from('<3I', g, q)
                        res['nv'] += cnt
                        # positions only (first 12 bytes of each vertex), rounded: texture-independent
                        for v in range(cnt if positions else 0):
                            x, y, z = struct.unpack_from('<3f', g, q + 12 + stride * v)
                            h.update(struct.pack('<3i', int(round(x)), int(round(y)), int(round(z))))
                            vb = res.setdefault('vbox', [x, y, z, x, y, z])
                            vb[:] = [min(vb[0], x), min(vb[1], y), min(vb[2], z), max(vb[3], x), max(vb[4], y), max(vb[5], z)]
                        q += 12 + stride * cnt
                elif t == 0x10007:
                    nb = struct.unpack_from('<I', g, body)[0]
                    q = body + 4
                    for _ in range(nb):
                        cnt, typ = struct.unpack_from('<2I', g, q)
                        res['ni'] += cnt
                        q += 8 + cnt * (2 if typ == 0x10 else 4 if typ == 0x20 else 1)
                        q = (q + 3) & ~3
                s += ss
            res['vhash'] = h.hexdigest()[:12]
        c += csz
    return res


class Stage:
    """One PC stage: Opl2 + KLDM packs (loaded lazily)."""

    def __init__(self, k):
        self.k = k
        self.raw = read(k, 'Opl2.bin')
        self.opl = parse_opl2(self.raw)
        self._packs = {}
        self._stats = {}
        self.by_id = {m[8]: m for m in self.opl['models']}

    def pack(self, t):
        if t not in self._packs:
            self._packs[t] = kldm(read(self.k, 'Model%s.bin' % t))[1]
        return self._packs[t]

    def g1m(self, t, i):
        key = (t, i)
        if key not in self._stats:
            self._stats[key] = g1m_stats(self.pack(t)[i])
        return self._stats[key]

    def model_bbox(self, a):
        m = self.by_id[a]
        return tuple(m[0:3]) + tuple(m[4:7])

    def model_parts(self, a):
        """-> [(part, (H, M, L), part pos)]"""
        _, _, parts = sec3_record(self.opl['sec3'][a])
        out = []
        for part, sc, rot, pos in parts:
            h, m, l_, _, _ = sec4_lods(self.opl['sec4'][part])
            out.append((part, (h, m, l_), pos[:3], rot[1]))
        return out

    def model_info(self, a):
        """-> dict(nv, ni, vkey, tex) summed over the parts' highest available LOD."""
        nv = ni = 0
        vk, tex, lods = [], [], []
        for part, (h, m, l_), pos, ry in self.model_parts(a):
            for t, i in (('H', h), ('M', m), ('L', l_)):
                if i >= 0:
                    s = self.g1m(t, i)
                    nv += s['nv']
                    ni += s['ni']
                    vk.append(s['vhash'])
                    tex += [x[0] for x in s['tex'] if x[1] == 1]
                    lods.append('%s%d' % (t, i))
                    break
        return {'nv': nv, 'ni': ni, 'vkey': hashlib.md5(' '.join(sorted(vk)).encode()).hexdigest()[:12] if vk else '',
                'tex': sorted(set(tex)), 'g1m': lods}


# ---------------------------------------------------------------- commands
def cmd_check():
    for k in range(23):
        d = read(k, 'Opl2.bin')
        p = parse_opl2(d)
        same = build_opl2(p) == d
        counts = {t: len(kldm(read(k, 'Model%s.bin' % t))[1]) for t in 'HMLC'}
        coll = read(k, 'Coll.bin')
        same_coll = colk_build(colk_split(coll)) == coll
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import stage_layout  # G1T split -> build round trip (the merged-bank writer)
        g1t = read(k, 'Model.g1t')
        items, hdr = stage_layout.g1t_split(g1t)
        same_coll = same_coll and stage_layout.g1t_build(hdr, items) == g1t
        bad = 0
        for r in p['sec4']:
            h, m, l_, c, _ = sec4_lods(r)
            for v, t in ((h, 'H'), (m, 'M'), (l_, 'L'), (c, 'C')):
                if v >= counts[t]:
                    bad += 1
        badp = sum(1 for r in p['sec3'] for part in sec3_record(r)[2] if part[0] >= len(p['sec4']))
        print('S%02d Opl2 round trip %s, Coll + G1T round trip %s; models %d, placements %d, parts %d; H/M/L/C %s; '
              'G1M/C index out of range %d, part index out of range %d' % (
                  k, 'OK' if same else 'DIFF', 'OK' if same_coll else 'DIFF', len(p['models']), len(p['places']),
                  len(p['sec4']), counts, bad, badp))


def cmd_opl2(k, verbose):
    st = Stage(k)
    p = st.opl
    print('S%02d: %d models, %d placements, %d parts, sec5 %d B' % (k, len(p['models']), len(p['places']), len(p['sec4']), len(p['sec5'])))
    if verbose:
        for a in range(len(p['models'])):
            print('  model %3d n=%4d bbox %s parts %s' % (a, st.by_id[a][9], ['%.0f' % v for v in st.model_bbox(a)],
                                                        [(q[0], q[1]) for q in st.model_parts(a)]))


def cmd_model(k, a):
    st = Stage(k)
    print('S%02d model %d bbox %s' % (k, a, ['%.0f' % v for v in st.model_bbox(a)]))
    for part, lods, pos, ry in st.model_parts(a):
        print('  part %d lods H/M/L %s at %s ry %.2f' % (part, lods, ['%.0f' % v for v in pos], ry))
    print('  ', st.model_info(a))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == 'check':
        cmd_check()
    elif a[0] == 'opl2':
        cmd_opl2(int(a[1]), '--v' in a)
    elif a[0] == 'model':
        cmd_model(int(a[1]), int(a[2]))


if __name__ == '__main__':
    main()
