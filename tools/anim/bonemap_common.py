"""Shared loaders and quaternion maths for the PS2 -> PC animation retarget.

See docs/formats/anim_retarget.md.  Standard library only; run with `python -I`.

Everything returns plain lists so the scripts stay numpy-free:

    ps2 = ps2_skeleton(model_entry)           {'parents', 'rest_euler', 'rest_pos', 'rest_rot'}
    pc  = pc_skeleton(path_to_g1m)            {'parents', 'rest_rot', 'rest_pos'}
    ps2_slots(entry)                          {slot: blob} of sec2 (bank) or {section: blob} (6-section files)
    pc_slots(motion_bin)                      {slot: G1A bytes} of sec2
    a = ps2_sample(blob, skel, order='zyx')   {'n', 'rot': {bone: [q...]}, 'pos': {bone: [p...]}, 'tracked'}
    g = pc_sample(g1a_bytes)                  {'n', 'duration', 'rot': {bone: [q...]}, 'pos': {...}, 'groups'}

Quaternions are (x, y, z, w), Hamilton product, v' = q v q^-1 (same as g1m_skel / ps2_skel).
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import g1a  # noqa: E402
import g1m_skel  # noqa: E402
import ps2_anim  # noqa: E402
import ps2_skel  # noqa: E402
import ps2fmt  # noqa: E402

PC_MOTION = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'motion')
PC_MODEL = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'model')
MAP_DIR = os.path.join(ROOT, 'extracted', 'anim', 'map')

# ---------------------------------------------------------------- quaternions

IDQ = (0.0, 0.0, 0.0, 1.0)


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnorm(q):
    n = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n) if n else IDQ


def qdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]


def qangle(a, b):
    """Rotation angle (radians) between two unit quaternions, sign-agnostic."""
    d = abs(qdot(a, b))
    return 2.0 * math.acos(min(1.0, d))


def qlog(q):
    """Rotation vector (axis * angle) of a unit quaternion, shortest arc."""
    if q[3] < 0:
        q = (-q[0], -q[1], -q[2], -q[3])
    s = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2])
    if s < 1e-12:
        return (2 * q[0], 2 * q[1], 2 * q[2])
    a = 2.0 * math.atan2(s, q[3])
    return (q[0] / s * a, q[1] / s * a, q[2] / s * a)


def unwrap_rotvecs(vs):
    """Make a rotation-vector track continuous across the 180 deg wrap: each vector v (angle
    th about a) may be replaced by its equivalent a*(th - 2*pi) when that is closer to the
    previous one.  qlog alone flips a joint that passes 180 deg from its reference."""
    out = []
    prev = None
    for v in vs:
        if prev is not None:
            th = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            if th > 1e-9:
                f = (th - 2 * math.pi) / th
                alt = (v[0] * f, v[1] * f, v[2] * f)
                d0 = sum((a - b) ** 2 for a, b in zip(v, prev))
                d1 = sum((a - b) ** 2 for a, b in zip(alt, prev))
                if d1 < d0:
                    v = alt
        out.append(v)
        prev = v
    return out


def unwrap_toward(v, center):
    """Of the two equivalent rotation vectors a*th and a*(th - 2*pi), return the one nearer
    `center` (a fixed per-joint typical deviation).  Unlike the shortest arc this does not
    flip when a joint passes 180 deg from rest on the far side of its usual range, and unlike
    a temporal unwrap it does not depend on the first frame of the clip."""
    th = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if th < 1e-9:
        return v
    f = (th - 2 * math.pi) / th
    alt = (v[0] * f, v[1] * f, v[2] * f)
    d0 = sum((a - b) ** 2 for a, b in zip(v, center))
    d1 = sum((a - b) ** 2 for a, b in zip(alt, center))
    return alt if d1 < d0 else v


def qexp(v):
    a = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if a < 1e-12:
        return qnorm((v[0] / 2, v[1] / 2, v[2] / 2, 1.0))
    s = math.sin(a / 2) / a
    return (v[0] * s, v[1] * s, v[2] * s, math.cos(a / 2))


def qrot(q, v):
    return g1m_skel.qrot(q, v)


def snap_axis_rotation(q, tol_deg=3.0):
    """Nearest of the 24 signed-axis-permutation rotations, if within tol_deg."""
    best = None
    h = math.sqrt(0.5)
    cands = set()
    base = [(1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)]
    for a in range(4):
        for b in range(a + 1, 4):
            for sa in (1, -1):
                for sb in (1, -1):
                    v = [0.0] * 4
                    v[a], v[b] = sa * h, sb * h
                    cands.add(tuple(v))
    for v in base:
        cands.add(tuple(float(x) for x in v))
    for sx in (0.5, -0.5):
        for sy in (0.5, -0.5):
            for sz in (0.5, -0.5):
                cands.add((sx, sy, sz, 0.5))
    for c in cands:
        a = qangle(q, c)
        if best is None or a < best[0]:
            best = (a, c)
    if best[0] * 180 / math.pi <= tol_deg:
        c = best[1]
        if c[3] < 0 or (c[3] == 0 and qdot(c, q) < 0):
            c = tuple(-x for x in c)
        return c, best[0] * 180 / math.pi
    return None, best[0] * 180 / math.pi


def qaxis(axis, ang):
    s = math.sin(ang / 2)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(ang / 2))


def qmat(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def align(qs):
    """Hemisphere-continuous copy of a quaternion list."""
    out, prev = [], None
    for q in qs:
        if prev is not None and qdot(prev, q) < 0:
            q = (-q[0], -q[1], -q[2], -q[3])
        out.append(q)
        prev = q
    return out


def jacobi_eig(A, iters=100):
    """Eigen-decomposition of a small symmetric matrix: (values, vectors as columns)."""
    n = len(A)
    a = [list(r) for r in A]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(iters):
        off = sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j)
        if off < 1e-30:
            break
        for p in range(n):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-300:
                    continue
                th = (a[q][q] - a[p][p]) / (2 * a[p][q])
                t = (1.0 if th >= 0 else -1.0) / (abs(th) + math.sqrt(th * th + 1))
                c = 1 / math.sqrt(t * t + 1)
                s_ = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s_ * akq
                    a[k][q] = s_ * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s_ * aqk
                    a[q][k] = s_ * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp - s_ * vkq
                    v[k][q] = s_ * vkp + c * vkq
    return [a[i][i] for i in range(n)], v


def _top_eigvec(M):
    vals, vecs = jacobi_eig(M)
    i = max(range(len(vals)), key=lambda k: vals[k])
    return [vecs[r][i] for r in range(len(vals))]


def qavg(qs, weights=None):
    """Weighted average rotation (Markley): top eigenvector of sum w q q^T."""
    M = [[0.0] * 4 for _ in range(4)]
    for i, q in enumerate(qs):
        w = 1.0 if weights is None else weights[i]
        for r in range(4):
            for c in range(4):
                M[r][c] += w * q[r] * q[c]
    v = _top_eigvec(M)
    if v[3] < 0:
        v = [-x for x in v]
    return tuple(v)


def horn(pairs, weights=None):
    """Rotation q (x,y,z,w) minimising sum w |q a q^-1 - b|^2 over (a, b) vector pairs."""
    S = [[0.0] * 3 for _ in range(3)]
    for k, (a, b) in enumerate(pairs):
        w = 1.0 if weights is None else weights[k]
        for i in range(3):
            for j in range(3):
                S[i][j] += w * a[i] * b[j]
    (xx, xy, xz), (yx, yy, yz), (zx, zy, zz) = S
    N = [[xx + yy + zz, yz - zy, zx - xz, xy - yx],
         [yz - zy, xx - yy - zz, xy + yx, zx + xz],
         [zx - xz, xy + yx, -xx + yy - zz, yz + zy],
         [xy - yx, zx + xz, yz + zy, -xx - yy + zz]]
    w_, x, y, z = _top_eigvec(N)
    q = (x, y, z, w_)
    if q[3] < 0:
        q = tuple(-c for c in q)
    return qnorm(q)


# Euler orders.  'zyx' = Rz*Ry*Rx (column vectors, X applied first): the VU0 reading.
EULER_ORDERS = {
    'zyx': lambda qx, qy, qz: qmul(qz, qmul(qy, qx)),
    'yzx': lambda qx, qy, qz: qmul(qy, qmul(qz, qx)),
    'zxy': lambda qx, qy, qz: qmul(qz, qmul(qx, qy)),
    'xyz': lambda qx, qy, qz: qmul(qx, qmul(qy, qz)),
    'yxz': lambda qx, qy, qz: qmul(qy, qmul(qx, qz)),
    'xzy': lambda qx, qy, qz: qmul(qx, qmul(qz, qy)),
}


def euler_quat(e, order='zyx'):
    rx, ry, rz = e
    qx = (math.sin(rx / 2), 0.0, 0.0, math.cos(rx / 2))
    qy = (0.0, math.sin(ry / 2), 0.0, math.cos(ry / 2))
    qz = (0.0, 0.0, math.sin(rz / 2), math.cos(rz / 2))
    return EULER_ORDERS[order](qx, qy, qz)


# ---------------------------------------------------------------- skeletons

def ps2_skeleton(model, order='zyx'):
    sk = ps2_skel.parse_skeleton(ps2fmt.load(model))
    bones = sk['bones']
    return {
        'model': model,
        'parents': [b['parent'] for b in bones],
        'rest_euler': [tuple(b['rest_euler']) for b in bones],
        'rest_pos': [tuple(b['rest_pos']) for b in bones],
        'rest_rot': [euler_quat(b['rest_euler'], order) for b in bones],
        '_raw': sk,
    }


def pc_skeleton(path):
    sk, _ = g1m_skel.parse(open(path, 'rb').read())
    return {
        'path': path,
        'parents': [b.parent for b in sk.bones],
        'rest_rot': [qnorm(b.rot) for b in sk.bones],
        'rest_pos': [tuple(b.pos) for b in sk.bones],
        'index_count': len(sk.index),
    }


def world_rest(parents, rots, poss):
    """World (rot, pos) per joint; parents precede children."""
    W = []
    for i, p in enumerate(parents):
        if p < 0:
            W.append((rots[i], tuple(poss[i])))
        else:
            pr, pp = W[p]
            rp = qrot(pr, poss[i])
            W.append((qnorm(qmul(pr, rots[i])), (pp[0] + rp[0], pp[1] + rp[1], pp[2] + rp[2])))
    return W


def children(parents):
    ch = [[] for _ in parents]
    for i, p in enumerate(parents):
        if p >= 0:
            ch[p].append(i)
    return ch


# ---------------------------------------------------------------- animation sources

def ps2_slots(entry):
    """sec2 bank of a 5-section motion entry -> {slot: blob}; for the 6-section files
    (270-353) -> {section: blob}."""
    out = {}
    for (si, j), blob in ps2_anim.entry_anims(entry).items():
        if j is None:
            out[si] = blob
        elif si == 2:
            out[j] = blob
    return out


def pc_slots(path, sec=2):
    d = open(path, 'rb').read()
    out = {}
    for k, slot, blob in g1a.motion_g1as(d):
        if k == sec:
            out[slot] = blob
    return out


def ps2_sample(blob, skel, order='zyx', n=None):
    """Local pose per frame t = 0..nframes-1 for every skeleton bone (untracked = rest).
    n overrides the frame count; n = nframes + 1 samples through t = nframes, the end of
    the last segment (needed where the PC clip is one frame longer, e.g. Zhao Yun 12/14-17)."""
    an = ps2_anim.parse(blob)
    if n is not None:
        an['nframes'] = n
    raw = skel['_raw']
    s = ps2_anim.sample(an, raw)
    n = an['nframes']
    rot, pos, tracked = {}, {}, set()
    rot_tracked = {tr['bone'] for tr in an['tracks'] if tr['ch'] < 3}
    pos_tracked = {tr['bone'] for tr in an['tracks'] if 3 <= tr['ch'] < 6}
    for b, d in s.items():
        if d['animated']:
            tracked.add(b)
        rot[b] = align([euler_quat(e, order) for e in d['euler']])
        pos[b] = [tuple(p) for p in d['pos']] if d['pos'] is not None else None
    return {'n': n, 'rot': rot, 'pos': pos, 'tracked': tracked,
            'rot_tracked': rot_tracked, 'pos_tracked': pos_tracked}


def _curve_dense(cv, ts):
    """Values of one G1A curve at ascending times ts (same rule as g1a._find/_eval)."""
    fk, ft = cv.fkeys(), cv.ftimes()
    n = len(ft)
    out = []
    k = 0
    for t in ts:
        while k < n and ft[k] <= t:
            k += 1
        if k >= n:
            a, b, c, d = fk[n - 1]
            out.append(a + b + c + d)
            continue
        t0 = ft[k - 1] if k > 0 else 0.0
        u = (t - t0) / (ft[k] - t0) if ft[k] != t0 else 0.0
        a, b, c, d = fk[k]
        out.append(((a * u + b) * u + c) * u + d)
    return out


def pc_sample(blob, nframes=None):
    """Local pose per frame t = i/60 (inclusive endpoint) for the bones of group 0."""
    g = g1a.parse(blob) if isinstance(blob, (bytes, bytearray)) else blob
    n = g1a.frame_count(g) if nframes is None else nframes
    dur = g.fduration
    ts = [min(i / 60.0, dur) for i in range(n)]
    rot, pos = {}, {}
    for b, ti in g.groups[0]:
        tr = g.tracks[ti]
        sl, rl, pl = g1a.LAYOUT[tr.type]
        vals = [_curve_dense(cv, ts) for cv in tr.curves]
        r = vals[rl[0]:rl[0] + 4]
        rot[b] = align([qnorm((r[0][i], r[1][i], r[2][i], r[3][i])) for i in range(n)])
        if pl:
            p = vals[pl[0]:pl[0] + 3]
            pos[b] = [(p[0][i], p[1][i], p[2][i]) for i in range(n)]
    return {'n': n, 'duration': dur, 'rot': rot, 'pos': pos,
            'groups': [[b for b, _ in ents] for ents in g.groups], 'g1a': g}


def full_local(skel, anim, nbones=None):
    """Dense local rotations for every joint (rest where not animated)."""
    nb = len(skel['parents']) if nbones is None else nbones
    n = anim['n']
    out = []
    for j in range(nb):
        r = anim['rot'].get(j)
        out.append(r if r is not None else [skel['rest_rot'][j]] * n)
    return out


def world_rots(parents, local):
    """local[j][f] -> world[j][f] rotations (no positions needed)."""
    W = []
    for j, p in enumerate(parents):
        if p < 0:
            W.append(list(local[j]))
        else:
            W.append([qnorm(qmul(a, b)) for a, b in zip(W[p], local[j])])
    return W


# ---------------------------------------------------------------- characters

# k = motion set id.  PS2 entries: set B = 222+k, set A = 157+k, 6-section files
# 270+k (slots 60/61) and 312+k (62/63), model 397+k (docs/formats/ps2_anim.md).
CHARS = {
    'caocao': {'k': 4, 'ps2_model': 401, 'pc_motion': '04Sousou.bin', 'pc_model': 'P04_Sousou.g1m'},
    'zhaoyun': {'k': 10, 'ps2_model': 407, 'pc_motion': '10Chouun.bin', 'pc_model': 'P10_Chouun.g1m'},
    'machao': {'k': 30, 'ps2_model': 427, 'pc_motion': None, 'pc_model': 'N30_Bachou.g1m'},
    'zhanghe': {'k': 20, 'ps2_model': 417, 'pc_motion': None, 'pc_model': 'N20_Choukou.g1m'},
    'caopi': {'k': 22, 'ps2_model': 419, 'pc_motion': None, 'pc_model': 'N22_Souhi.g1m'},
    'taishici': {'k': 23, 'ps2_model': 420, 'pc_motion': None, 'pc_model': 'N23_Taishiji.g1m'},
    'lingtong': {'k': 27, 'ps2_model': 424, 'pc_motion': None, 'pc_model': 'N27_Ryoutou.g1m'},
    'yueying': {'k': 40, 'ps2_model': 437, 'pc_motion': None, 'pc_model': 'N40_Getsuei.g1m'},
}


def ps2_bank(k):
    """Every PS2 body animation of motion set k as {pc_slot: (source, blob)}:
    set B first, set-A-only slots, then slots 60-63 from the 6-section files."""
    out = {}
    for s, blob in ps2_slots(157 + k).items():
        out[s] = ('A%d' % (157 + k), blob)
    for s, blob in ps2_slots(222 + k).items():
        out[s] = ('B%d' % (222 + k), blob)          # B wins (A and B agree where both exist)
    for base, first in ((270, 60), (312, 62)):
        e = base + k if k < 42 else base + 41
        six = ps2_slots(e)
        for sec in (0, 1):
            if sec in six:
                out[first + sec] = ('%d.sec%d' % (e, sec), six[sec])
    return out


def char_paths(name):
    c = CHARS[name]
    return (os.path.join(PC_MOTION, c['pc_motion']) if c['pc_motion'] else None,
            os.path.join(PC_MODEL, c['pc_model']))
