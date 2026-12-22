"""PS2 (SLUS-21774) `PS2 ` weapon model: skeleton + VIF mesh reader (static, stdlib only).

    python -I ps2_wmodel.py <entry> [--obj out.obj [--tex texture.png]] [--v]

Layout (see docs/re/weapons_hits_effects.md, "PS2 weapon model"):
    +0x00 "PS2 ", u32 0x10, u32 mesh_off, u32 0
    +0x10 skeleton (tools/anim/ps2_skel.py): u16 n, u16 n, parents, extra, 9 f32/bone
    mesh_off: u32 ngroups, u32 0, u32 0, u32 0
    per group: u32 a, u32 qwc, u32 qwc+1, u32 0      (a = 1 in every file checked)
               then qwc quadwords of VIF code (UNPACK V4-32 batches + MSCAL)
    batch: VIF UNPACK V4-32 (cmd 0x6C, num = 4 + 3*nv, addr 0x8000|...)
           qw0   GIFtag NLOOP=2 A+D  (CLAMP_1 = 5, TEX2_1 / palette)
           qw1-2 A+D data
           qw3   GIFtag NLOOP=nv|EOP, PRIM (strip 0x7C / list 0x7B), REGS ST,RGBAQ,XYZF2
           nv x  ST     (f32 s, f32 t, i32 -4, 0)
           nv x  {NORMAL (f32 nx,ny,nz, u32 flags: 0x8000 = ADC, no kick), POS (f32 x,y,z, f32 w)}
           VIF MSCAL 0x0A
Skinned weapons (MSCAL 0x02) interleave per vertex: ST(s,t,flags,k) + k x {N(.w = bone*4), P(.w = weight)}.
N and P.xyz are in the influence bone's rest frame, pre-multiplied by the weight; bind_vertices() gives the
model-space bind pose (the influences agree exactly on all nine skinned models).
"""
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'anim'))
import ps2fmt  # noqa: E402
import ps2_skel  # noqa: E402


def parse(d):
    sk = ps2_skel.parse_skeleton(d)
    mesh_off, = struct.unpack_from('<I', d, 8)
    ngroups, = struct.unpack_from('<I', d, mesh_off)
    p = mesh_off + 16
    groups = []
    for g in range(ngroups):
        a, qwc, qwc1, z = struct.unpack_from('<4I', d, p)
        start, end = p + 16, p + 16 + qwc * 16
        batches = []
        o = start
        while o + 4 <= end:
            code, = struct.unpack_from('<I', d, o)
            cmd, num, imm = code >> 24, (code >> 16) & 0xFF, code & 0xFFFF
            o += 4
            if (cmd & 0x6F) == 0x6C:  # UNPACK V4-32
                data = o
                o += 16 * num
                tag_lo, tag_hi = struct.unpack_from('<II', d, data + 48)
                nloop = tag_lo & 0x7FFF
                prim = (tag_hi >> 15) & 0x7FF
                verts = []
                q = data + 64
                nxt = struct.unpack_from('<I', d, data + 16 * num)[0] if data + 16 * num + 4 <= len(d) else 0
                if (nxt >> 24) != 0x14 or (nxt & 0xFFFF) != 0x02:
                    # rigid layout (MSCAL 0x0A): nv ST qwords, then nv {NORMAL, POS} pairs
                    nv = (num - 4) // 3
                    st = [struct.unpack_from('<2f', d, q + 16 * i) for i in range(nv)]
                    for i in range(nv):
                        b = q + 16 * nv + 32 * i
                        nx, ny, nz, flag = struct.unpack_from('<3fI', d, b)
                        x, y, z, w = struct.unpack_from('<4f', d, b + 16)
                        verts.append({'pos': (x, y, z), 'nrm': (nx, ny, nz), 'uv': st[i],
                                      'adc': bool(flag & 0x8000), 'bones': [(0, 1.0)]})
                    layout = 'rigid'
                else:
                    # skinned layout (MSCAL 0x02): per vertex ST(s, t, flags, k) then k x
                    # {NORMAL(nx, ny, nz, bone*4), POS(x, y, z, weight)}. Each influence stores its
                    # own position and normal in the BONE's rest frame, PRE-MULTIPLIED by the weight
                    # (so the VU sums M_i * (w_i p_i, w_i)). 'pos'/'nrm' below are the first raw
                    # influence; use bind_vertices() for the model-space bind pose.
                    while q < data + 16 * num:
                        s_, t_, flag, k = struct.unpack_from('<2fII', d, q)
                        q += 16
                        infl, raw = [], []
                        pos = nrm = None
                        for j in range(k):
                            nx, ny, nz, bref = struct.unpack_from('<3fI', d, q)
                            x, y, z, w = struct.unpack_from('<4f', d, q + 16)
                            infl.append((bref // 4, w))
                            raw.append((bref // 4, w, (x, y, z), (nx, ny, nz)))
                            if pos is None:
                                pos, nrm = (x, y, z), (nx, ny, nz)
                            q += 32
                        verts.append({'pos': pos, 'nrm': nrm, 'uv': (s_, t_), 'adc': bool(flag & 0x8000), 'bones': infl,
                                      'infl': raw})
                    layout = 'skinned'
                ad = struct.unpack_from('<4Q', d, data + 16)
                batches.append({'off': data - 4, 'nv': len(verts), 'nloop': nloop, 'prim': prim, 'ad': ad,
                                'layout': layout, 'verts': verts})
            elif cmd in (0x00, 0x14, 0x15, 0x17, 0x10, 0x11, 0x13, 0x01, 0x05, 0x06):
                continue  # NOP / MSCAL / MSCALF / MSCNT / FLUSHE / FLUSH / FLUSHA / STCYCL / STMOD / STMASK
            else:
                break
        groups.append({'a': a, 'qwc': qwc, 'batches': batches})
        p = end
    return sk, groups


def rest_world(sk):
    """PS2 rest world transforms [(R 3x3 row-major, column vectors), t] per bone:
    local = T(pos) * Rz * Ry * Rx, world = parent_world * local (tools/anim/ps2_skel.py)."""
    out = []
    for b in sk['bones']:
        L = ps2_skel.euler_to_mat(*b['rest_euler'])
        if b['parent'] < 0:
            out.append((L, list(b['rest_pos'])))
        else:
            R, t = out[b['parent']]
            o = ps2_skel.mat_vec(R, b['rest_pos'])
            out.append((ps2_skel.mat_mul(R, L), [t[k] + o[k] for k in range(3)]))
    return out


def bind_vertices(sk, groups):
    """Model-space bind pose (PS2 frame) of every skinned vertex, in place: v['bind_pos'], v['bind_nrm'],
    v['bind_dev'] (largest disagreement between the influences' world positions; 0 on all 9 models).
    Rigid vertices are already model space."""
    W = rest_world(sk) if sk['count'] else []
    for g in groups:
        for b in g['batches']:
            for v in b['verts']:
                if 'infl' not in v:
                    v['bind_pos'], v['bind_nrm'], v['bind_dev'] = v['pos'], v['nrm'], 0.0
                    continue
                ps, ns = [], []
                for bone, w, p, n in v['infl']:
                    R, t = W[bone]
                    lp = ps2_skel.mat_vec(R, [c / w for c in p])
                    ps.append([lp[k] + t[k] for k in range(3)])
                    ns.append(ps2_skel.mat_vec(R, list(n)))        # sum of w_i R_i n_i
                v['bind_pos'] = tuple(ps[0])
                nn = [sum(x[k] for x in ns) for k in range(3)]
                ln = sum(c * c for c in nn) ** 0.5 or 1.0
                v['bind_nrm'] = tuple(c / ln for c in nn)
                v['bind_dev'] = max((abs(a - c) for q in ps[1:] for a, c in zip(ps[0], q)), default=0.0)
    return groups


def to_obj(groups, path, texture=None):
    out = open(path, 'w')
    if texture:
        mtl = os.path.splitext(path)[0] + '.mtl'
        open(mtl, 'w').write('newmtl weapon\nKd 1 1 1\nmap_Kd %s\n' % texture)
        out.write('mtllib %s\nusemtl weapon\n' % os.path.basename(mtl))
    vi = 1
    for gi, g in enumerate(groups):
        out.write('g group%d\n' % gi)
        for b in g['batches']:
            vs = b['verts']
            for v in vs:
                pos, nrm = tuple(v.get('bind_pos', v['pos'])), tuple(v.get('bind_nrm', v['nrm']))
                out.write('v %f %f %f\nvt %f %f\nvn %f %f %f\n' % (pos + (v['uv'][0], 1 - v['uv'][1]) + nrm))
            ptype = b['prim'] & 7
            for i in range(len(vs)):
                if ptype == 4:  # strip: kick on every vertex without ADC, from the third on
                    if i >= 2 and not vs[i]['adc']:
                        a, c = (vi + i - 2, vi + i - 1) if i % 2 == 0 else (vi + i - 1, vi + i - 2)
                        out.write('f %d/%d/%d %d/%d/%d %d/%d/%d\n' % (a, a, a, c, c, c, vi + i, vi + i, vi + i))
                elif ptype == 3 and i % 3 == 2:
                    out.write('f %d/%d/%d %d/%d/%d %d/%d/%d\n' % tuple(x for k in (vi + i - 2, vi + i - 1, vi + i) for x in (k, k, k)))
            vi += len(vs)
    out.close()


def main():
    e = int(sys.argv[1])
    d = ps2fmt.load(e)
    sk, groups = parse(d)
    bind_vertices(sk, groups)
    allv = [v for g in groups for b in g['batches'] for v in b['verts']]
    xs = [v['bind_pos'] for v in allv]
    print('entry %d: %d bytes, %d bones, %d groups, %d batches, %d verts' % (
        e, len(d), sk['count'], len(groups), sum(len(g['batches']) for g in groups), len(allv)))
    if xs:
        mn = [min(p[i] for p in xs) for i in range(3)]
        mx = [max(p[i] for p in xs) for i in range(3)]
        print('  bind-pose bbox (PS2 frame) min (%.1f %.1f %.1f) max (%.1f %.1f %.1f); influence disagreement %.2g' % tuple(
            mn + mx + [max(v['bind_dev'] for v in allv)]))
    for gi, g in enumerate(groups):
        prims = sorted(set(b['prim'] for b in g['batches']))
        print('  group %d: a=%d qwc=%d batches=%d prims=%s' % (gi, g['a'], g['qwc'], len(g['batches']), [hex(x) for x in prims]))
    lay = {}
    for g in groups:
        for b in g['batches']:
            lay[b['layout']] = lay.get(b['layout'], 0) + 1
    infl = {}
    for v in allv:
        for bi, w in v['bones']:
            infl[bi] = infl.get(bi, 0) + 1
    print('  batch layouts %s; bone influences (bone -> count) %s; nloop==nv: %s' % (
        lay, dict(sorted(infl.items())), all(b['nloop'] == b['nv'] for g in groups for b in g['batches'])))
    if '--v' in sys.argv:
        for g in groups:
            for b in g['batches'][:3]:
                print('  batch @%#x nv=%d prim=%#x A+D=%s' % (b['off'], b['nv'], b['prim'], ['%#x' % x for x in b['ad']]))
    if '--obj' in sys.argv:
        tex = sys.argv[sys.argv.index('--tex') + 1] if '--tex' in sys.argv else None
        to_obj(groups, sys.argv[sys.argv.index('--obj') + 1], tex)


if __name__ == '__main__':
    main()
