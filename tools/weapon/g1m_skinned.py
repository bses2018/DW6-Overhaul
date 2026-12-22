"""PS2 -> PC skinned (flexible) weapons: G1M with a skeleton + weapon-object G1A banks (static, stdlib only).

    python -I g1m_skinned.py stock                         checks on every stock skinned weapon (MM1G = inverse
                                                           world bind, SM1G gap word, 44-B rebuild byte-exact)
    python -I g1m_skinned.py ps2 <entry> <out.g1m> [--alpha-split auto|off] [--tex <entry>]
    python -I g1m_skinned.py banks <k> <out_prefix>        weapon-object animation banks of PS2 motion set k ->
                                                           <out_prefix>_sec3/slotNNN.g1a, <out_prefix>_sec4/...
    python -I g1m_skinned.py check <entry> <g1m> <k> [--slots N] end-to-end: PS2 VU skinning of the PS2 animation
                                                           vs PC skinning of the written G1M + G1A, per frame
    python -I g1m_skinned.py validate <g1m> ...            structural checks (also passes on stock 44-B files)
    python -I g1m_skinned.py posed <g1m> <bank_dir> <out_dir> slot:frame ...   silhouettes, bind pose + posed

Format: docs/formats/g1m_skinned_weapon.md. Summary of what the converter relies on:
  * PS2 skinned VIF vertices store, per influence i, w_i * p_i and w_i * n_i with p_i, n_i in bone i's rest frame
    (tools/weapon/ps2_wmodel.py bind_vertices). The VU sums M_i (w_i p_i, w_i). Bind pose = rest world * p_i.
  * PC: model-space vertices, 44-B layout (POSITION, BLENDWEIGHT w0, BLENDINDICES 3*slot, NORMAL, COLOR, UV);
    the vertex shader (ActionRSTD 0xC6C39137, bSkin b1) blends M[i0] * w0 + M[i1] * (1 - w0) with
    M[i] = c4[3 * slot]; the engine fills slot k with joint_world(palette joint) * MM1G[palette mm index].
  * MM1G[k] = inverse rest world matrix of the joint, stored transposed (row-vector D3D: translation in [12:15]).
  * G (PS2 -> PC) = 180 deg about X: p -> (x, -y, -z), q -> (qx, -qy, -qz, qw).
  * PS2 weapon animation bone k drives model bone k + 1 (the root is never animated); PC G1A bone ids are joint
    ids (SM1G index is the identity), and stock weapon banks also carry joint 0 (identity), so it is written too.
"""
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'anim'))
import g1m_write as G  # noqa: E402

STOCK = G.STOCK
SKIN44_ATTRS = [(0, 0, 2, 0, 0), (0, 12, 0, 1, 0), (0, 16, 5, 2, 0), (0, 20, 2, 3, 0), (0, 32, 0xD, 0xA, 0),
                (0, 36, 1, 5, 0)]          # POSITION, BLENDWEIGHT, BLENDINDICES, NORMAL, COLOR, TEXCOORD (all 44-B stock)
SET_A, SET_B = 157, 222                     # PS2 motion set entries (157 + k, 222 + k)
SIX = ((270, 60), (312, 62))               # 6-section files: slots 60/61 and 62/63 (+ weapon-object A/B)

# --------------------------------------------------------------------------------------------- math


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def qmat(q):
    """3x3 rotation (row-major, column vectors) of a unit quaternion (x, y, z, w)."""
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def mmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mvec(a, v):
    return [sum(a[i][k] * v[k] for k in range(3)) for i in range(3)]


def transpose(a):
    return [[a[j][i] for j in range(3)] for i in range(3)]


def g_vec(v):
    return (v[0], -v[1], -v[2])


def g_quat(q):
    return (q[0], -q[1], -q[2], q[3])


def fk(parents, rots, poss):
    """World (R, t) per joint; local = T(pos) * R(rot), world = parent * local. rots are 3x3 matrices."""
    out = []
    for j, p in enumerate(parents):
        if p < 0:
            out.append((rots[j], list(poss[j])))
        else:
            R, t = out[p]
            o = mvec(R, poss[j])
            out.append((mmul(R, rots[j]), [t[k] + o[k] for k in range(3)]))
    return out


def mm1g_of(R, t):
    """MM1G entry (16 f32) = inverse of the world transform (R, t), stored transposed (row-vector form)."""
    Rt = transpose(R)
    it = [-c for c in mvec(Rt, t)]
    # row-vector matrix = transpose of the column-vector inverse [Rt | it]: rows 0-2 = columns of Rt = rows of R
    return [R[0][0], R[0][1], R[0][2], 0.0, R[1][0], R[1][1], R[1][2], 0.0, R[2][0], R[2][1], R[2][2], 0.0,
            it[0], it[1], it[2], 1.0]


def mm1g_apply(mm, p):
    """Row-vector p * MM (the bind-space -> joint-local transform)."""
    return [p[0] * mm[c] + p[1] * mm[4 + c] + p[2] * mm[8 + c] + mm[12 + c] for c in range(3)]


def sm1g_gap(joints, ic):
    """SM1G bytes between the index table and the joints: u16 (joint count - 1), zero pad to 4 (every
    one-layer stock file; checked by `stock`)."""
    g = struct.pack('<H', joints - 1)
    return g + b'\0' * (-(0x1C + 2 * ic + len(g)) % 4)

# --------------------------------------------------------------------------------------------- builder


def build_skinned(joints, mm, buffers, lights=None):
    """Build a skinned weapon G1M (44-B vertices, one palette per buffer, strips, material/texture 0).

    joints: [{'parent', 'rot' (x,y,z,w), 'pos' (x,y,z)}] (scale 1); SM1G index = identity.
    mm: MM1G list (16 f32 each).
    buffers: [{'verts': [(pos3, w0, idx4, nrm3, rgba4, uv2)], 'idx': strip, 'alpha': bool,
               'palette': [(mm_index, joint)], 'parts': [(vstart, vcount, istart, icount)] (optional)}]
    Opaque buffers first; idx4 are BLENDINDICES bytes (3 x palette position).
    """
    for b in buffers:
        b.setdefault('parts', [(0, len(b['verts']), 0, len(b['idx']))])
    if [b['alpha'] for b in buffers] != sorted(b['alpha'] for b in buffers):
        raise ValueError('opaque buffers must come first')
    if lights is None:
        lights = [G.ALPHA_LIGHT if b['alpha'] else G.DEFAULT_LIGHT for b in buffers for _ in b['parts']]
    lay = {'attrs': SKIN44_ATTRS}
    vbufs, layouts, pals, ibufs, subs, groups, allpos = [], [], [], [], [], [], []
    for i, b in enumerate(buffers):
        if len(b['verts']) > 0x10000:
            raise ValueError('16-bit indices: too many vertices')
        if len(b['palette']) > 32:
            raise ValueError('palette > 32 entries (mL2W holds 32 matrices)')
        verts = [{(0, 0): tuple(v[0]), (1, 0): (v[1],), (2, 0): tuple(v[2]), (3, 0): tuple(v[3]), (0xA, 0): tuple(v[4]),
                  (5, 0): tuple(v[5])} for v in b['verts']]
        allpos += [v[0] for v in b['verts']]
        vbufs.append({'unk': 0, 'stride': 44, 'count': len(verts), 'data': G.encode_vertices(verts, lay, 44)})
        layouts.append({'refs': [i], 'attrs': list(SKIN44_ATTRS)})
        pals.append([(k, 0, j) for k, j in b['palette']])
        ibufs.append({'bits': 16, 'idx': list(b['idx'])})
        ids = []
        for vstart, vcount, istart, icount in b['parts']:
            ids.append(len(subs))
            subs.append([0x3D if b['alpha'] else 0x35, i, i, len(subs), 1, 0, 0, i, 1, 4, vstart, vcount, istart, icount])
        groups.append(ids)
    assert len(subs) == len(lights)
    lods = []
    for lod, name in ((0, b'STD'), (1, b'SHADOW')):
        lods.append({'h': [0, lod, 0], 'n_opaque': sum(not b['alpha'] for b in buffers),
                     'n_alpha': sum(bool(b['alpha']) for b in buffers),
                     'entries': [{'name': name, 'type': 0, 'ext': -1, 'ids': ids} for ids in groups]})
    p32 = [struct.unpack('<3f', struct.pack('<3f', *p)) for p in allpos]
    bbox = [min(p[k] for p in p32) for k in range(3)] + [max(p[k] for p in p32) for k in range(3)]
    gm = {'platform': b'DX9\0', 'unk': 0, 'bbox': bbox, 'sections': [
        (0x10001, {'head': 0x100, 'blocks': [dict(x) for x in lights]}),
        (0x10002, [{'hdr': [0, 1, 1, 0], 'tex': [[0, 0, 1, 4, 4, 4]]}]),
        (0x10003, {'n': 1, 'raw': b'\0\0\0\0'}),
        (0x10004, vbufs), (0x10005, layouts), (0x10006, pals), (0x10007, ibufs), (0x10008, subs), (0x10009, lods)]}
    jc = len(joints)
    sk = {'flags': 1, 'layers': 1, 'x': 0, 'index': list(range(jc)), 'gap': sm1g_gap(jc, jc),
          'joints': [{'scale': list(j.get('scale', [1.0, 1.0, 1.0])), 'parent': j['parent'], 'rot': list(j['rot']),
                      'pos': list(j['pos'][:3]) + [1.0]} for j in joints]}
    m = {'version': b'2300', 'hdr_unk': 0, 'chunks': [['FM1G', b'0200', None], ['SM1G', b'1300', sk],
                                                       ['MM1G', b'0200', [list(x) for x in mm]], ['GM1G', b'0400', gm]]}
    m['chunks'][0][2] = G.fm1g_counts(m)
    return m


def extract_skinned(m):
    """Inputs of a stock one-layer 44-B file for build_skinned (the `stock` rebuild check)."""
    s = G.sections(m)
    sk = G.chunk(m, 'SM1G')
    joints = [{'parent': j['parent'], 'rot': j['rot'], 'pos': j['pos'][:3], 'scale': j['scale']} for j in sk['joints']]
    buffers = []
    for i, vb in enumerate(s[0x10004]):
        lay = next(x for x in s[0x10005] if x['refs'] == [i])
        dv = G.decode_vertices(vb, lay)
        subs = [x for x in s[0x10008] if x[1] == i]
        if any(x[7] != i or x[2] != i for x in subs) or not subs:
            raise ValueError('buffer %d: not the one-buffer-per-group layout' % i)
        buffers.append({'verts': [(v[(0, 0)], v[(1, 0)][0], v[(2, 0)], v[(3, 0)], v[(0xA, 0)], v[(5, 0)]) for v in dv],
                        'idx': s[0x10007][i]['idx'], 'alpha': bool(subs[0][0] & 8),
                        'palette': [(e[0], e[2]) for e in s[0x10006][i]], 'parts': [tuple(x[10:14]) for x in subs]})
    lights = [s[0x10001]['blocks'][x[3]] for x in s[0x10008]]
    return joints, G.chunk(m, 'MM1G'), buffers, lights


def world_binds_pc(joints):
    return fk([j['parent'] for j in joints], [qmat(j['rot']) for j in joints], [j['pos'][:3] for j in joints])

# --------------------------------------------------------------------------------------------- PS2 -> PC


def ps2_model(entry):
    import ps2fmt
    import ps2_wmodel
    sk, groups = ps2_wmodel.parse(ps2fmt.load(entry))
    ps2_wmodel.bind_vertices(sk, groups)
    return sk, groups


def pc_skeleton(sk):
    """PC joints from the PS2 skeleton: same order (PS2 bone b = PC joint b), rest local transform conjugated by G."""
    import ps2_skel
    out = []
    for b in sk['bones']:
        if any(abs(c - 1.0) > 1e-6 for c in b['rest_scale']):
            raise ValueError('bone %d has scale %s' % (b['id'], b['rest_scale']))
        q = g_quat(ps2_skel.euler_to_quat(*b['rest_euler']))
        if b['parent'] < 0 and q == (0.0, -0.0, -0.0, 1.0):
            q = (0.0, -0.0, 0.0, 1.0)          # stock root quaternion bits
        out.append({'parent': b['parent'], 'rot': tuple(f32(c) for c in q), 'pos': tuple(f32(c) for c in g_vec(b['rest_pos']))})
    return out


def skinned_triangles(groups):
    """(verts, tris) in PC space. vert = (pos, nrm, uv, infl) with infl = ((bone, w), ...) sorted by weight
    descending (bone = PS2 bone = PC joint); welded on all four; tris oriented by the bind normals."""
    keymap, verts, tris = {}, [], []
    stats = {'flipped': 0, 'kept': 0, 'degenerate': 0, 'ambiguous': 0, 'infl3+': 0}
    for g in groups:
        for b in g['batches']:
            vs = b['verts']
            ids = []
            for v in vs:
                infl = sorted(((bn, w) for bn, w, _p, _n in v['infl']), key=lambda x: (-x[1], x[0]))
                if len(infl) > 2:
                    stats['infl3+'] += 1
                key = (tuple(f32(c) for c in g_vec(v['bind_pos'])), tuple(f32(c) for c in g_vec(v['bind_nrm'])),
                       tuple(f32(c) for c in v['uv']), tuple((bn, f32(w)) for bn, w in infl))
                if key not in keymap:
                    keymap[key] = len(verts)
                    verts.append(key)
                ids.append(keymap[key])
            ptype = b['prim'] & 7
            for i in range(2, len(vs)):
                if ptype == 4:
                    if vs[i]['adc']:
                        continue
                elif ptype == 3:
                    if i % 3 != 2:
                        continue
                else:
                    raise ValueError('prim %d' % ptype)
                t = (ids[i - 2], ids[i - 1], ids[i])
                if len(set(t)) < 3 or len({verts[k][0] for k in t}) < 3:
                    stats['degenerate'] += 1
                    continue
                dp = G._orient_ok(t, verts)
                if abs(dp) < 1e-9:
                    stats['ambiguous'] += 1
                if dp < 0:
                    t = (t[0], t[2], t[1])
                    stats['flipped'] += 1
                else:
                    stats['kept'] += 1
                tris.append(t)
    return verts, tris, stats


def convert_ps2(entry, alpha_split='auto', tex_entry=None):
    """PS2 skinned weapon entry -> (G1M model, report)."""
    sk, groups = ps2_model(entry)
    if not sk['count']:
        raise ValueError('entry %d is rigid: use g1m_write.py ps2' % entry)
    joints = pc_skeleton(sk)
    verts, tris, stats = skinned_triangles(groups)
    used = sorted({bn for v in verts for bn, _w in v[3]})
    W = world_binds_pc(joints)
    mm_index = {j: k for k, j in enumerate(used)}
    mm = [[f32(c) for c in mm1g_of(*W[j])] for j in used]
    alpha_tri = set()
    if alpha_split == 'auto':
        import g1t_write
        w, h, alpha = g1t_write.ps2_alpha(tex_entry if tex_entry is not None else entry + 114)
        for n, t in enumerate(tris):
            if any(alpha[y * w + x] < 128 for x, y in G.uv_texels([verts[k][2] for k in t], w, h)):
                alpha_tri.add(n)
    bufs = []
    for want_alpha in (False, True):
        sel = [t for n, t in enumerate(tris) if (n in alpha_tri) == want_alpha]
        if not sel:
            continue
        vids = sorted({k for t in sel for k in t})
        remap = {k: i for i, k in enumerate(vids)}
        bones = sorted({bn for k in vids for bn, _w in verts[k][3]})
        slot = {bn: s for s, bn in enumerate(bones)}
        vlist = []
        for k in vids:
            pos, nrm, uv, infl = verts[k]
            if len(infl) == 1:
                w0, idx = 1.0, (3 * slot[infl[0][0]], 0, 0, 0)
            else:
                (b0, w0), (b1, w1) = infl[:2]
                if abs(w0 + w1 - 1.0) > 1e-4:
                    raise ValueError('weights %s do not sum to 1' % (infl,))
                idx = (3 * slot[b0], 3 * slot[b1], 0, 0)
            vlist.append((pos, w0, idx, nrm, (255, 255, 255, 255), uv))
        bufs.append({'verts': vlist, 'idx': G.build_strip([tuple(remap[k] for k in t) for t in sel]),
                     'alpha': want_alpha, 'palette': [(mm_index[bn], bn) for bn in bones]})
    m = build_skinned(joints, mm, bufs)
    rep = dict(stats, ps2_verts=sum(b['nv'] for g in groups for b in g['batches']), welded=len(verts),
               triangles=len(tris), joints=len(joints), palette_joints=used,
               buffers=[('alpha' if b['alpha'] else 'opaque', len(b['verts']), len(G.strip_triangles(b['idx'])),
                         len(b['idx']), [j for _k, j in b['palette']]) for b in bufs])
    return m, rep

# --------------------------------------------------------------------------------------------- animation banks


def ps2_weapon_blobs(k):
    """{(bank 3|4, slot): (source, blob)} of PS2 motion set k: set A, then set B (wins), then slots 60-63 from
    the 6-section files (sections 2+j = bank A, 4+j = bank B), mirroring tools/anim/bonemap_common.ps2_bank."""
    import ps2_anim
    import ps2fmt
    out = {}
    for base, tag in ((SET_A, 'A'), (SET_B, 'B')):
        secs = ps2_anim.sections(ps2fmt.load(base + k))
        for bi in (3, 4):
            if bi < len(secs) and len(secs[bi]) >= 4:
                for slot, blob in enumerate(ps2_anim.sections(secs[bi])):
                    if ps2_anim.is_anim(blob):
                        out[(bi, slot)] = ('%s%d.sec%d' % (tag, base + k, bi), blob)
    for base, first in SIX:
        e = base + k if k < 42 else base + 41
        secs = ps2_anim.sections(ps2fmt.load(e))
        for j in (0, 1):
            for bi, si in ((3, 2 + j), (4, 4 + j)):
                if si < len(secs) and ps2_anim.is_anim(secs[si]):
                    out[(bi, first + j)] = ('%d.sec%d' % (e, si), secs[si])
    return out


def ps2_weapon_pose(blob, sk, nframes=None):
    """Per frame, per PS2 model bone: (euler, pos) local, PS2 frame. Anim bone a drives model bone a + 1;
    a missing channel keeps the rest value, a type-0 channel is 0.0 (ELF 0x153750); bone 0 stays at rest."""
    import ps2_anim
    an = ps2_anim.parse(blob)
    n = nframes or an['nframes']
    by = {}
    for tr in an['tracks']:
        by.setdefault(tr['bone'] + 1, {})[tr['ch']] = tr
    if max(by) >= sk['count']:
        raise ValueError('animation drives bone %d, model has %d' % (max(by), sk['count']))
    frames = []
    for f in range(n):
        t = float(f)
        pose = []
        for b in sk['bones']:
            ch = by.get(b['id'], {})
            e = [ps2_anim.eval_track(ch[c], t) if c in ch else b['rest_euler'][c] for c in (0, 1, 2)]
            p = [ps2_anim.eval_track(ch[c], t) if c in ch else b['rest_pos'][c - 3] for c in (3, 4, 5)]
            pose.append((e, p))
        frames.append(pose)
    return frames, an


def convert_weapon_anim(blob, sk, tol_rot=1e-3, tol_pos=0.05):
    """One PS2 weapon-object blob -> G1A bytes (one group, every joint, type 4 = rotation + position)."""
    import ps2_skel
    import ps2_to_g1a
    import g1a
    frames, an = ps2_weapon_pose(blob, sk)
    n = len(frames)
    dur = (n - 1) / 60.0 if n > 1 else 1.0 / 60
    tracks = []
    for b in sk['bones']:
        rot, pos = [], []
        for pose in frames:
            e, p = pose[b['id']]
            rot.append(g_quat(ps2_skel.euler_to_quat(*e)))
            pos.append(g_vec(p))
        tracks.append({'bone': b['id'], 'rot': rot, 'pos': pos})
    g = ps2_to_g1a.build_g1a(dur, tracks, [[t['bone'] for t in tracks]], tol_rot, tol_pos)
    return g1a.write(g)


def write_banks(k, model_entry, prefix, tol_rot=1e-3, tol_pos=0.05):
    sk, _groups = ps2_model(model_entry)
    blobs = ps2_weapon_blobs(k)
    index = {}
    for (bi, slot), (src, blob) in sorted(blobs.items()):
        d = os.path.join('%s_sec%d' % (prefix, bi))
        os.makedirs(d, exist_ok=True)
        out = convert_weapon_anim(blob, sk, tol_rot, tol_pos)
        open(os.path.join(d, 'slot%03d.g1a' % slot), 'wb').write(out)
        index.setdefault('sec%d' % bi, {})[slot] = {'source': src, 'bytes': len(out)}
    for bi in (3, 4):
        if 'sec%d' % bi in index:
            json.dump({'k': k, 'model_entry': model_entry, 'tol_rot': tol_rot, 'tol_pos': tol_pos,
                       'bone_map': 'PS2 anim bone a -> joint a + 1; joint 0 identity',
                       'slots': index['sec%d' % bi]},
                      open(os.path.join('%s_sec%d' % (prefix, bi), 'index.json'), 'w'), indent=1)
    return index

# --------------------------------------------------------------------------------------------- checks


def ps2_skin_frame(sk, groups, pose):
    """PS2 VU skinning of every vertex for one pose (list of (euler, pos) per bone): sum M_i (w_i p_i, w_i)."""
    import ps2_skel
    rots = [ps2_skel.euler_to_mat(*e) for e, _p in pose]
    W = fk([b['parent'] for b in sk['bones']], rots, [p for _e, p in pose])
    out = []
    for g in groups:
        for b in g['batches']:
            for v in b['verts']:
                acc = [0.0, 0.0, 0.0]
                for bone, w, p, _n in v['infl']:
                    R, t = W[bone]
                    q = mvec(R, p)
                    for c in range(3):
                        acc[c] += q[c] + w * t[c]
                out.append(acc)
    return out


def pc_skin_frame(m, local):
    """PC skinning of every vertex of every buffer: local = {joint: (quat, pos)} (G1A sample, rest elsewhere)."""
    sk = G.chunk(m, 'SM1G')
    mm = G.chunk(m, 'MM1G')
    s = G.sections(m)
    js = sk['joints']
    rots, poss = [], []
    for j, jt in enumerate(js):
        q, p = local.get(j, (None, None))
        rots.append(qmat(q if q is not None else jt['rot']))
        poss.append(p if p is not None else jt['pos'][:3])
    W = fk([jt['parent'] for jt in js], rots, poss)
    out = []
    for i, vb in enumerate(s[0x10004]):
        lay = next(x for x in s[0x10005] if i in x['refs'])
        pal = s[0x10006][i]
        for v in G.decode_vertices(vb, lay):
            pos, w0, idx = v[(0, 0)], v[(1, 0)][0], v[(2, 0)]
            acc = [0.0, 0.0, 0.0]
            for slot_byte, w in ((idx[0], w0), (idx[1], 1.0 - w0)):
                if w == 0.0:
                    continue
                k, _z, joint = pal[slot_byte // 3]
                lp = mm1g_apply(mm[k], pos)
                R, t = W[joint]
                q = mvec(R, lp)
                for c in range(3):
                    acc[c] += w * (q[c] + t[c])
            out.append(acc)
    return out


def check_end_to_end(entry, g1m_path, k, max_slots=None, frames_per_slot=6):
    """Compare PS2 VU skinning (PS2 animation, PS2 frame, then G) with PC skinning (written G1A + G1M) on the
    vertex sets. Vertices are matched by bind position + uv + influences (welded on PC)."""
    import g1a
    sk, groups = ps2_model(entry)
    m = G.parse(open(g1m_path, 'rb').read())
    # PC vertex order -> key, PS2 vertex order -> key
    s = G.sections(m)
    pc_keys = []
    for i, vb in enumerate(s[0x10004]):
        lay = next(x for x in s[0x10005] if i in x['refs'])
        for v in G.decode_vertices(vb, lay):
            pc_keys.append((tuple(round(c, 3) for c in v[(0, 0)]), tuple(round(c, 5) for c in v[(5, 0)])))
    ps_keys = [(tuple(round(f32(c), 3) for c in g_vec(v['bind_pos'])), tuple(round(f32(c), 5) for c in v['uv']))
               for g in groups for b in g['batches'] for v in b['verts']]
    first = {}
    for i, key in enumerate(ps_keys):
        first.setdefault(key, i)
    pairs = [(i, first[key]) for i, key in enumerate(pc_keys) if key in first]
    blobs = ps2_weapon_blobs(k)
    worst = (0.0, None)
    n_frames = 0
    total = 0.0
    slots = sorted(blobs)[:max_slots] if max_slots else sorted(blobs)
    for (bi, slot) in slots:
        src, blob = blobs[(bi, slot)]
        gbytes = convert_weapon_anim(blob, sk)
        ga = g1a.parse(gbytes)
        frames, an = ps2_weapon_pose(blob, sk)
        step = max(1, len(frames) // frames_per_slot)
        for f in range(0, len(frames), step):
            ps = ps2_skin_frame(sk, groups, frames[f])
            smp = g1a.sample(ga, f / 60.0)
            local = {j: (p.rot, p.pos) for j, p in smp.items()}
            pc = pc_skin_frame(m, local)
            for a, b in pairs:
                e = math.sqrt(sum((x - y) ** 2 for x, y in zip(pc[a], g_vec(ps[b]))))
                total += e
                if e > worst[0]:
                    worst = (e, (bi, slot, f))
            n_frames += 1
    return {'matched_vertices': len(pairs), 'pc_vertices': len(pc_keys), 'slots': len(slots), 'frames': n_frames,
            'max_err': worst[0], 'at': worst[1], 'mean_err': total / max(1, n_frames * len(pairs))}


def stock_checks():
    """Checks of the format assumptions on every stock skinned weapon (no cloth needed for the first two)."""
    import glob
    mm_ok, mm_bad, mm_files, gap_ok, gap_bad, rb_ok, rb_tot, rb_bad = 0, [], 0, 0, [], 0, 0, []
    for f in sorted(glob.glob(os.path.join(STOCK, '*.g1m'))):
        name = os.path.basename(f)[:-4]
        d = open(f, 'rb').read()
        m = G.parse(d)
        sk = G.chunk(m, 'SM1G')
        jc = len(sk['joints'])
        if sk['layers'] == 1:
            if sk['gap'] == sm1g_gap(jc, len(sk['index'])):
                gap_ok += 1
            else:
                gap_bad.append((name, sk['gap'].hex()))
        if jc == 1:
            continue
        s = G.sections(m)
        W = world_binds_pc([{'parent': j['parent'], 'rot': j['rot'], 'pos': j['pos'][:3]} for j in sk['joints']])
        mm = G.chunk(m, 'MM1G')
        err = max(max(abs(a - b) for a, b in zip(mm1g_of(*W[joint]), mm[k])) for pal in s[0x10006] for k, _z, joint in pal)
        if err < 1e-3:
            mm_ok += 1
        else:
            mm_bad.append('%s(L%d %.3g)' % (name, sk['layers'], err))
        mm_files += 1
        names = [c[0] for c in m['chunks']]
        if names == ['FM1G', 'SM1G', 'MM1G', 'GM1G'] and all(v['stride'] == 44 for v in s[0x10004]) and sk['layers'] == 1:
            rb_tot += 1
            try:
                w2 = G.write(build_skinned(*extract_skinned(m)))
                if w2 == d:
                    rb_ok += 1
                else:
                    rb_bad.append((name, G.diff_summary(m, G.parse(w2))))
            except ValueError as e:
                rb_bad.append((name, str(e)))
    print('MM1G == inverse(rest world of the palette joint), stored transposed, within 1e-3: %d / %d skinned files;'
          ' others (L = SM1G layers, max abs err): %s' % (mm_ok, mm_files, ' '.join(mm_bad)))
    print('SM1G gap == u16(joints-1) + pad (one-layer files): %d ok, mismatches %s' % (gap_ok, gap_bad or 'none'))
    print('44-B one-layer files rebuilt byte-exact by build_skinned: %d / %d %s' % (rb_ok, rb_tot, rb_bad or ''))


def validate(path):
    """Structural checks of a one-layer 44-B skinned weapon (written or stock). Returns (problems, summary)."""
    d = open(path, 'rb').read()
    m = G.parse(d)
    p = []
    if G.write(m) != d:
        p.append('reserialisation differs')
    names = [c[0] for c in m['chunks']]
    if names != ['FM1G', 'SM1G', 'MM1G', 'GM1G']:
        p.append('chunks %s' % names)
    sk, mm, s = G.chunk(m, 'SM1G'), G.chunk(m, 'MM1G'), G.sections(m)
    jc = len(sk['joints'])
    if G.chunk(m, 'FM1G') != G.fm1g_counts(m):
        p.append('FM1G not derived')
    if sk['index'] != list(range(jc)) or sk['layers'] != 1 or sk['gap'] != sm1g_gap(jc, jc):
        p.append('SM1G index/layers/gap')
    if any(j['parent'] >= i for i, j in enumerate(sk['joints'])) or sk['joints'][0]['parent'] != -1:
        p.append('joint order not parent-first')
    if any(abs(sum(c * c for c in j['rot']) - 1) > 1e-5 for j in sk['joints']):
        p.append('non-unit joint quaternion')
    W = world_binds_pc([{'parent': j['parent'], 'rot': j['rot'], 'pos': j['pos'][:3]} for j in sk['joints']])
    pal_mm = {}
    for pal in s[0x10006]:
        for k, z, joint in pal:
            if z != 0 or not 0 <= joint < jc or not 0 <= k < len(mm):
                p.append('palette entry %s' % ((k, z, joint),))
                continue
            if pal_mm.setdefault(k, joint) != joint:
                p.append('MM1G %d shared by two joints' % k)
            if max(abs(a - b) for a, b in zip(mm1g_of(*W[joint]), mm[k])) > 1e-3:
                p.append('MM1G %d != inverse rest world of joint %d' % (k, joint))
    if len(mm) != len(pal_mm):
        p.append('MM1G count %d vs %d used' % (len(mm), len(pal_mm)))
    nv = 0
    for i, vb in enumerate(s[0x10004]):
        lay = next(x for x in s[0x10005] if i in x['refs'])
        if vb['stride'] != 44 or lay['attrs'] != SKIN44_ATTRS:
            p.append('vbuf %d layout' % i)
            continue
        subs = [x for x in s[0x10008] if x[1] == i]
        pal = s[0x10006][subs[0][2]]
        if len(pal) > 32:
            p.append('palette > 32')
        for v in G.decode_vertices(vb, lay):
            nv += 1
            w0, ix = v[(1, 0)][0], v[(2, 0)]
            if not 0.0 < w0 <= 1.0 or any(x % 3 or x // 3 >= len(pal) for x in ix) or ix[2:] != (0, 0):
                p.append('vertex weights/indices %s %s' % (w0, ix))
                break
            if abs(math.sqrt(sum(c * c for c in v[(3, 0)])) - 1) > 1e-3:
                p.append('non-unit normal')
                break
    for x in s[0x10008]:
        if x[0] not in (0x35, 0x3D) or x[4] != 1 or x[9] != 4 or x[8] != 1:
            p.append('submesh words %s' % x)
    # every edge shared by two triangles is traversed in opposite directions (consistent winding)
    dirs = {}
    for x in s[0x10008]:
        idx = s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]]
        for t in G.strip_triangles(idx):
            for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                dirs.setdefault((x[1], min(a_, b_), max(a_, b_)), []).append(a_ < b_)
    same_dir = sum(1 for v in dirs.values() if len(v) == 2 and v[0] == v[1])
    shared = sum(1 for v in dirs.values() if len(v) == 2)
    front, back = G.winding_stats(m)
    summ = {'bytes': len(d), 'joints': jc, 'mm1g': len(mm), 'vertices': nv, 'triangles': front + back,
            'front_facing': front, 'shared_edges': shared, 'same_direction_edges': same_dir,
            'submeshes': [(hex(x[0]), x[11], x[13]) for x in s[0x10008]],
            'bbox': [round(c, 1) for c in G.chunk(m, 'GM1G')['bbox']]}
    return p, summ


def posed_triangles(m, bank_dir, slot, t):
    """PC-skinned triangles of a G1M posed by a converted G1A (slot file in bank_dir) at time t (seconds)."""
    import g1a
    ga = g1a.parse(open(os.path.join(bank_dir, 'slot%03d.g1a' % slot), 'rb').read())
    local = {j: (q.rot, q.pos) for j, q in g1a.sample(ga, t).items()}
    pos = pc_skin_frame(m, local)
    s = G.sections(m)
    base, out = [], []
    n = 0
    for vb in s[0x10004]:
        base.append(n)
        n += vb['count']
    for x in s[0x10008]:
        idx = s[0x10007][x[7]]['idx'][x[12]:x[12] + x[13]]
        for t3 in G.strip_triangles(idx):
            out.append(tuple(tuple(pos[base[x[1]] + k]) for k in t3))
    return out


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    if a[0] == 'stock':
        stock_checks()
    elif a[0] == 'validate':
        for f in a[1:]:
            probs, summ = validate(f)
            print('%s: %s %s' % (os.path.basename(f), 'OK' if not probs else 'PROBLEMS %s' % probs, json.dumps(summ)))
    elif a[0] == 'posed':
        # posed <g1m> <bank_dir> <out_dir> slot:frame ...   silhouettes of the PC-skinned pose (60 fps frames)
        m = G.parse(open(a[1], 'rb').read())
        label = os.path.splitext(os.path.basename(a[1]))[0]
        items = [('g1m_%s_bind' % label, [t[:3] for t in G.mesh_triangles(m)])]
        for sf in a[4:]:
            slot, fr = (int(x) for x in sf.split(':'))
            items.append(('g1m_%s_slot%03d_f%d' % (label, slot, fr), posed_triangles(m, a[2], slot, fr / 60.0)))
        for path in G.silhouettes(a[3], items):
            print(path)
    elif a[0] == 'ps2':
        entry, out = int(a[1]), a[2]
        split = a[a.index('--alpha-split') + 1] if '--alpha-split' in a else 'auto'
        tex = int(a[a.index('--tex') + 1]) if '--tex' in a else None
        m, rep = convert_ps2(entry, split, tex)
        d = G.write(m)
        assert G.write(G.parse(d)) == d
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        open(out, 'wb').write(d)
        print('%s: %d bytes, %s, winding (front, back) = %s' % (out, len(d), rep, G.winding_stats(G.parse(d))))
    elif a[0] == 'banks':
        k, prefix = int(a[1]), a[2]
        entry = int(a[a.index('--model') + 1]) if '--model' in a else MODEL_OF[k]
        idx = write_banks(k, entry, prefix)
        for b, v in sorted(idx.items()):
            print('%s_%s: %d slots, %d bytes' % (prefix, b, len(v), sum(x['bytes'] for x in v.values())))
    elif a[0] == 'check':
        entry, path, k = int(a[1]), a[2], int(a[3])
        n = int(a[a.index('--slots') + 1]) if '--slots' in a else None
        print(json.dumps(check_end_to_end(entry, path, k, n)))
    else:
        print(__doc__)


MODEL_OF = {20: 737, 27: 750, 40: 767}     # variant-0 PS2 weapon model of the flexible-weapon sets

if __name__ == '__main__':
    main()
