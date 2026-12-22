"""PS2 (SLUS-21774) per-stage file families versus PC ground truth (static, stdlib only).

    python -I ps2_families.py step   [k ...]   STEP vs PC S##-step.bin (2x upsample, row flip)
    python -I ps2_families.py place  [k ...]   ACT/POIN positions vs PC S##-Opl2.bin placements
    python -I ps2_families.py cam    [k ...]   WinCamera PS2 vs PC (world transform check)
    python -I ps2_families.py ident            area / alg / WinCamera byte identity, k = 0-27
    python -I ps2_families.py mm     [k ...]   minimap TIM2 vs PC ui/minimap/mmNN.lzp (luma correlation)
    python -I ps2_families.py texbank [k ...]  stage texture bank 1004+k: TIM2 list
    python -I ps2_families.py counts           per-family sizes/counts for every k (new maps 23-27)

World transform PS2 -> PC (confirmed on WinCamera, ACT and POIN):
    x_pc = x_ps2;  y_pc = -y_ps2;  z_pc = rows * 500 - z_ps2      (rows = PS2 STEP height)
Grid transform: PC cell (R, C) = PS2 cell (rows - 1 - R // 2, C // 2).

Layouts (see docs/re/ps2_maps.md):
  STEP  "STEP", u16 w, u16 h, 8 zero, u8 code[w*h]  (PC "PETS", 2x per axis)
  slop  "slop", u32 1, u32 w, u32 h, u8 nibble[w*h/2] (low nibble first; sparse 4-bit flags)
  ACT   "ACT ", u32 size, u32 0x10, u32 sieg_off;
        "BASE", u32 nb, 8 zero, {u32 idx, type, a, b, c, d, 0, 0}[nb],
        then {u32 id = base<<8 | part, u32 0, f32 rot_y, u32 0, f32 x, y, z, f32 0}[...] until sieg_off;
        "SIEG", u32 n, 8 zero, {32-byte header}[n], then the same 32-byte placements
  POIN  "POIN", u32 size, u32 off[4] -> ARCH / ENGI / CORP / LADD sections, each
        tag, u32 n, 8 zero, then ARCH/CORP {u32 id, u32 0, f32 rot_y, u32 0, f32 x, y, z} (28 B),
        LADD {u32 id, f32 top xyz, f32 bottom xyz, f32 dir xyz} (40 B), ENGI 52-byte pair records
  PC Opl2 "MDL ", u32 0, u32 size, u32 0, u32 nmodel, 12 zero,
        {f32 bbox_min[4], bbox_max[4], u32 model, u32 ?, 0, 0}[nmodel] (48 B),
        u32 nplace, 12 zero, {f32 pos[4] (w = 1), f32 rot[4], i32 group, u32 model, 0, 0}[nplace]
        group = -1 for scenery, base*100 + part for base structures (= PS2 ACT/POIN id).
"""
import collections
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'g1t'))
import ps2fmt  # noqa: E402
import tim2png  # noqa: E402
import g1t_dump  # noqa: E402

PC = os.path.join(ROOT, 'extracted', 'pc')
NEW = {23: 'Jiang Dong', 24: 'He Bei', 25: 'Tong Gate', 26: 'Ru Xu Kou', 27: 'Jie Ting'}


def pc(*p):
    return open(os.path.join(PC, *p), 'rb').read()


def step_grid(k):
    s = ps2fmt.load(1144 + k)
    w, h = struct.unpack_from('<HH', s, 4)
    return w, h, s[16:16 + w * h]


def rows(k):
    return step_grid(k)[1]


def to_pc(k, x, y, z):
    return x, -y, rows(k) * 500 - z


def act(k):
    d = ps2fmt.load(1060 + k)
    sieg = struct.unpack_from('<I', d, 12)[0]
    nb = struct.unpack_from('<I', d, 0x14)[0]
    hdr = [struct.unpack_from('<8I', d, 0x20 + 32 * i) for i in range(nb)]
    o = 0x20 + 32 * nb
    parts = []
    while o < sieg:
        parts.append(struct.unpack_from('<IIfIffff', d, o))
        o += 32
    ns = struct.unpack_from('<I', d, sieg + 4)[0] if sieg + 8 <= len(d) else 0
    o = sieg + 16 + 32 * ns
    sieg_parts = []
    while o + 32 <= len(d):
        sieg_parts.append(struct.unpack_from('<IIfIffff', d, o))
        o += 32
    return hdr, parts, ns, sieg_parts


def poin(k):
    d = ps2fmt.load(1088 + k)
    offs = struct.unpack_from('<4I', d, 8)
    ends = list(offs[1:]) + [len(d)]
    out = {}
    for o, e in zip(offs, ends):
        tag = d[o:o + 4].decode()
        n = struct.unpack_from('<I', d, o + 4)[0]
        body = d[o + 16:e]
        if tag in ('ARCH', 'CORP'):
            recs = [struct.unpack_from('<IIfIfff', body, 28 * i) for i in range(len(body) // 28)]
            pts = [(r[0], r[4], r[5], r[6]) for r in recs]
        elif tag == 'LADD':
            recs = [struct.unpack_from('<I9f', body, 40 * i) for i in range(len(body) // 40)]
            pts = [(r[0], r[1], r[2], r[3]) for r in recs]
        else:  # ENGI: pairs of {u32 0, f32 rot, u32 0, xyz} after a u32 id; take every float triple
            pts = []
            for i in range(0, len(body) - 24, 4):
                a, ang, z0, x, y, z = struct.unpack_from('<IfIfff', body, i)
                if z0 == 0 and 0 <= ang < 7 and -20000 < y < 5000 and 0 < x < 200000 and 0 < z < 200000 and y != 0:
                    pts.append((a, x, y, z))
        out[tag] = (n, len(body), pts)
    return out


def opl2(k):
    d = pc('stage', 'obj', 'S%02d-Opl2.bin' % k)
    n = struct.unpack_from('<I', d, 0x10)[0]
    o = 0x20 + 48 * n
    cnt = struct.unpack_from('<I', d, o)[0]
    o += 16
    out = []
    for _ in range(cnt):
        x, y, z, w = struct.unpack_from('<4f', d, o)
        ry = struct.unpack_from('<f', d, o + 20)[0]
        grp, mid = struct.unpack_from('<iI', d, o + 32)
        out.append((mid, x, y, z, ry, grp))
        o += 48
    return n, out


def cmd_step(ks):
    for k in ks:
        w, h, g = step_grid(k)
        p = pc('stage', 'cell', 'S%02d-step.bin' % k)
        W, H = struct.unpack_from('<HH', p, 4)
        G = p[16:16 + W * H]
        res = {}
        for name, fr in (('id', 0), ('rowflip', 1)):
            m = m2 = t2 = 0
            cm = collections.defaultdict(collections.Counter)
            for R in range(H):
                for C in range(W):
                    r = h - 1 - R // 2 if fr else R // 2
                    a, b = g[r * w + C // 2], G[R * W + C]
                    m += a == b
                    if b != 0x33:
                        t2 += 1
                        m2 += a == b
                    cm[a][b] += 1
            remap = sum(c.most_common(1)[0][1] for c in cm.values())
            res[name] = (round(m / (W * H), 3), round(m2 / max(t2, 1), 3), round(remap / (W * H), 3))
        print('k=%d ps2 %dx%d pc %dx%d  match(all, excl 0x33, majority-remap): id %s rowflip %s' % (
            k, w, h, W, H, res['id'], res['rowflip']))


def cmd_place(ks):
    for k in ks:
        if k > 22:
            print('k=%d: no PC Opl2 (new map); use "counts"' % k)
            continue
        n, P = opl2(k)
        hdr, parts, ns, sp = act(k)
        R = rows(k)

        def near(x, z, tol=150):
            return [p for p in P if abs(p[1] - x) < tol and abs(p[3] - (R * 500 - z)) < tol]

        hit = 0
        grp = collections.Counter()
        for a in parts:
            m = near(a[4], a[6])
            if m:
                hit += 1
                g = m[0][5]
                grp['group==base*100+part' if g == (a[0] >> 8) * 100 + (a[0] & 255) else 'group=%s' % ('-1' if g == -1 else 'other')] += 1
        print('k=%d rows=%d  Opl2: %d models, %d placements (%d with group != -1)' % (
            k, R, n, len(P), sum(1 for p in P if p[5] != -1)))
        print('  ACT BASE: %d bases, %d part placements, %d matched in Opl2 (+-150) %s' % (len(hdr), len(parts), hit, dict(grp)))
        sh = sum(1 for a in sp if near(a[4], a[6]))
        print('  ACT SIEG: %d groups, %d placements, %d matched' % (ns, len(sp), sh))
        for tag, (cnt, size, pts) in poin(k).items():
            h2 = sum(1 for p in pts if near(p[1], p[3]))
            print('  POIN %s: n=%d body=%d pts=%d matched=%d' % (tag, cnt, size, len(pts), h2))


def cmd_cam(ks):
    for k in ks:
        d = struct.unpack('<24i', ps2fmt.load(889 + k))
        q = struct.unpack('<24i', pc('action', 'location', 'WinCamera%02d.bin' % k))
        conv = []
        for i in range(0, 24, 3):
            if d[i] == -1:
                conv += d[i:i + 3]
            else:
                conv += [d[i], -d[i + 1], rows(k) * 500 - d[i + 2]]
        print('k=%d converted==pc: %s' % (k, tuple(conv) == q))


def cmd_ident():
    for name, base, fmt in (('area', 37, ('area', 'area%02d.bin')), ('alg', 129, ('algo', 'alg%02d.bin')),
                            ('WinCamera', 889, ('action', 'location', 'WinCamera%02d.bin'))):
        res = []
        for k in range(28):
            d = ps2fmt.load(base + k)
            p = os.path.join(PC, *fmt[:-1], fmt[-1] % k)
            if not os.path.exists(p):
                res.append('new(%d)' % len(d))
                continue
            q = open(p, 'rb').read()
            res.append('=' if d == q else ('%d/%d B differ' % (sum(a != b for a, b in zip(d, q)), len(q))
                                           if len(d) == len(q) else 'len %d/%d' % (len(d), len(q))))
        print(name, ' | '.join('%d:%s' % (k, r) for k, r in enumerate(res)))


def luma(rgba, w, h, W, H, flip=False):
    out = []
    for y in range(H):
        sy = (H - 1 - y) if flip else y
        sy = sy * h // H
        for x in range(W):
            o = 4 * (sy * w + x * w // W)
            out.append(rgba[o] * 0.3 + rgba[o + 1] * 0.59 + rgba[o + 2] * 0.11)
    return out


def corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sa = sum((x - ma) ** 2 for x in a) ** .5
    sb = sum((y - mb) ** 2 for y in b) ** .5
    return sab / (sa * sb) if sa and sb else 0


def cmd_mm(ks):
    for k in ks:
        w, h, rgba, info = next(tim2png.pictures(ps2fmt.load(976 + k)))
        g = ps2fmt.lzp2_unpack(pc('ui', 'minimap', 'mm%02d.lzp' % k))
        _, fid, fmt, W, H, data = next(g1t_dump.textures(g))
        prgba = g1t_dump.decode(fmt, W, H, data)
        a = luma(rgba, w, h, 64, 64)
        b = luma(prgba, W, H, 64, 64)
        bf = luma(prgba, W, H, 64, 64, flip=True)
        print('k=%d ps2 %dx%d type %d | pc %dx%d %s | luma corr %.3f (pc v-flipped %.3f)' % (
            k, w, h, info['type'], W, H, fmt, corr(a, b), corr(a, bf)))


def texbank(k):
    d = ps2fmt.load(1004 + k)
    n = struct.unpack_from('<I', d, 0)[0]
    pics = []
    pos = d.find(b'TIM2')
    while pos >= 0:
        for w, h, _, info in tim2png.pictures(d[pos:]):
            pics.append((w, h, info['type']))
            break
        pos = d.find(b'TIM2', pos + 4)
    return n, len(d), pics


def cmd_texbank(ks):
    for k in ks:
        n, size, pics = texbank(k)
        c = collections.Counter('%dx%d/t%d' % p for p in pics)
        print('k=%d size %d header count %d, TIM2 found %d: %s' % (k, size, n, len(pics), dict(c.most_common(8))))


def cmd_counts():
    print('k  STEP     ACT(bases/parts/sieg) POIN(ARCH/ENGI/CORP/LADD) slop  tex(n,bytes)  geom(bytes)  brief948(bytes) 920(n)')
    for k in range(28):
        w, h, _ = step_grid(k)
        try:
            hdr, parts, ns, sp = act(k)
            a = '%d/%d/%d' % (len(hdr), len(parts), len(sp))
        except Exception:
            a = 'empty'
        try:
            po = poin(k)
            p = '/'.join(str(po[t][0]) for t in ('ARCH', 'ENGI', 'CORP', 'LADD'))
        except Exception:
            p = 'empty'
        sl = ps2fmt.load(1116 + k)
        nz = sum(1 for b in sl[16:] for v in (b & 15, b >> 4) if v)
        n, size, pics = texbank(k)
        r = ps2fmt.load(920 + k)
        nr = 0
        while 16 * nr + 8 <= len(r) and struct.unpack_from('<I', r, 16 * nr + 4)[0] == 0x80000004:
            nr += 1
        print('%2d %3dx%-3d %-22s %-24s %4d  %3d %7d  %8d  %7d  %3d %s' % (
            k, w, h, a, p, nz, n, size, len(ps2fmt.load(1032 + k)), len(ps2fmt.load(948 + k)), nr, NEW.get(k, '')))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'counts'
    ks = [int(x) for x in sys.argv[2:]] or [1, 7]
    {'step': cmd_step, 'place': cmd_place, 'cam': cmd_cam, 'mm': cmd_mm, 'texbank': cmd_texbank}.get(
        cmd, lambda _: {'ident': cmd_ident, 'counts': cmd_counts}[cmd]())(ks)


if __name__ == '__main__':
    main()
