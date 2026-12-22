"""Rules for the PC joints that have no PS2 counterpart.

See docs/formats/anim_retarget.md.  Standard library only; run with `python -I`.

    python -I bonemap_extra.py survey            which joints stock PC animations drive
    python -I bonemap_extra.py fit [--jobs N]    learn helper / fingertip rules -> extracted/anim/map/helpers.json
                                                 (the joints in N worker processes, default: env DW6_JOBS, else
                                                 CPU threads - 1, at most 4; the same bytes as with one)

Every stock PC body animation drives joints 1-72 (core rig, the zero-length deformation
helpers and the third finger phalanges), 76/83 (face, constant at rest) and a per-character
set of accessory ids (Cao Cao 93/94/103-108/127, Zhao Yun 91/92/100/114, ...).  PS2 has no
data for the helpers or the third phalanges, so they are predicted from mapped joints:

    d_u(t) = log(rest_u^-1 L_u(t))                    (local deviation from rest, rotation vector)
    d_u(t) ~ W [1, d_k1(t), d_k2(t)]                  (linear, k1/k2 = mapped PC joints)

Model choice per joint is by cross-character error (fit on Cao Cao, test on Zhao Yun and
vice versa); the final coefficients are fitted on both.  Candidates: rest, constant mean,
linear with 1 source, linear with 2 sources.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bonemap_common as C  # noqa: E402

DEG = 180.0 / math.pi
MAX_JOBS = 4            # worker processes at most: each one holds both characters' samples (~0.5 GB)
# PC joints that receive converted PS2 data (Cao Cao / Zhao Yun motion maps agree on these)
MAPPED_PC = [2, 5, 6, 11, 12, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40,
             41, 42, 43, 44, 46, 47, 49, 50, 52, 53, 55, 56, 58, 59, 61, 62, 64, 65, 67, 68, 70, 71]
HELPERS = [3, 4, 7, 8, 9, 10, 13, 14, 27, 28, 29, 30, 33, 34, 35, 36, 37, 38]
TIPS = [45, 48, 51, 54, 57, 60, 63, 66, 69, 72]
FACE_CONST = [76, 83]


def pc_locals(name):
    """{joint: {slot: [local quaternion...]}} of every stock PC slot."""
    mot, mdl = C.char_paths(name)
    out = {}
    for s, blob in sorted(C.pc_slots(mot).items()):
        g = C.pc_sample(blob)
        for b, rs in g['rot'].items():
            out.setdefault(b, {})[s] = rs
    return out


def reference_poses(*locs):
    """Per-joint mean local rotation over all frames of all given characters.  Deviations
    are taken from this pose rather than from rest, which keeps the rotation vectors far
    from the +-180 deg wrap (the hands reach 179 deg from rest)."""
    ref = {}
    joints = set().union(*[set(l) for l in locs])
    for j in joints:
        qs = [q for l in locs for rs in l.get(j, {}).values() for q in rs[::2]]
        ref[j] = C.qavg(C.align(qs))
    return ref


def devs(loc, ref, centers=None):
    """Rotation-vector deviations from ref.  With centers, each vector takes the 2*pi-equivalent
    nearest its joint's center (C.unwrap_toward), so poses near 180 deg from rest do not flip."""
    out = {}
    for j, slots in loc.items():
        rr = C.qinv(ref[j])
        c = centers.get(j) if centers else None
        out[j] = {}
        for s, rs in slots.items():
            v = [C.qlog(C.qmul(rr, q)) for q in rs]
            out[j][s] = [C.unwrap_toward(x, c) for x in v] if c else v
    return out


def centers_of(*ds):
    """Per-joint mean of the shortest-arc deviations over all frames."""
    cen = {}
    for j in set().union(*[set(d) for d in ds]):
        acc = [0.0, 0.0, 0.0]
        n = 0
        for d in ds:
            for v in d.get(j, {}).values():
                for x in v:
                    acc[0] += x[0]
                    acc[1] += x[1]
                    acc[2] += x[2]
                    n += 1
        cen[j] = tuple(a / n for a in acc) if n else (0.0, 0.0, 0.0)
    return cen


def solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                if f:
                    for k in range(c, n + 1):
                        M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def design(data, u, srcs):
    X, Y = [], []
    for s in data.get(u, {}):
        if any(s not in data.get(k, {}) for k in srcs):
            continue
        for t in range(len(data[u][s])):
            x = [1.0]
            for k in srcs:
                x += data[k][s][t]
            X.append(x)
            Y.append(data[u][s][t])
    return X, Y


def lsq(X, Y, lam=1e-4):
    n = len(X[0])
    A = [[0.0] * n for _ in range(n)]
    for x in X:
        for i in range(n):
            xi = x[i]
            row = A[i]
            for j in range(n):
                row[j] += xi * x[j]
    for i in range(1, n):
        A[i][i] += lam * len(X)          # mild ridge: keeps 2-source fits stable
    W = []
    for o in range(3):
        b = [sum(x[i] * y[o] for x, y in zip(X, Y)) for i in range(n)]
        W.append(solve(A, b))
    return W


def predict(W, x):
    return [sum(w * xi for w, xi in zip(W[o], x)) for o in range(3)]


def errs(W, X, Y):
    e = sorted(C.qangle(C.qexp(predict(W, x)), C.qexp(y)) * DEG for x, y in zip(X, Y))
    if not e:
        return None
    return {'mean': round(sum(e) / len(e), 3), 'p95': round(e[int(0.95 * len(e))], 2),
            'max': round(e[-1], 2), 'n': len(e)}


def merge(a, b):
    out = {}
    for d, tag in ((a, 'c'), (b, 'z')):
        for j, slots in d.items():
            for s, v in slots.items():
                out.setdefault(j, {})['%s%d' % (tag, s)] = v
    return out


_PARENTS = None


def neighbourhood(u, up=3, down=3):
    """Mapped PC joints near u in the tree: ancestors up to `up` levels and everything up to
    `down` levels below those ancestors (same limb), so a rule never reads the other side."""
    global _PARENTS
    if _PARENTS is None:
        _PARENTS = C.pc_skeleton(C.char_paths('caocao')[1])['parents']
    par = _PARENTS
    anc = []
    k = par[u]
    while k >= 0 and len(anc) < up:
        anc.append(k)
        k = par[k]
    out = set(a for a in anc if a in MAPPED_PC)
    ch = C.children(par)
    for a in anc[:2]:
        frontier = [a]
        for _ in range(down):
            frontier = [c for f in frontier for c in ch[f]]
            out |= {c for c in frontier if c in MAPPED_PC}
    return sorted(out)


def fit_joint(u, dc, dz, ref, rest):
    cands = []
    # rest pose and constant-mean predictors
    r0 = C.qlog(C.qmul(C.qinv(ref[u]), rest[u]))
    W_rest = [[r0[0]], [r0[1]], [r0[2]]]
    for nm, W_of in (('rest', lambda d: W_rest), ('mean', lambda d: lsq(*design(d, u, [])))):
        Wc, Wz = W_of(dc), W_of(dz)
        ec = errs(Wz, *design(dc, u, []))      # trained on Zhao Yun, tested on Cao Cao
        ez = errs(Wc, *design(dz, u, []))
        cands.append({'model': nm, 'sources': [], 'test_on_caocao': ec, 'test_on_zhaoyun': ez})
    # single-source search (trained on each character, both directions)
    single = []
    for k in neighbourhood(u):
        Xc, Yc = design(dc, u, [k])
        if not Xc:
            continue
        Wc = lsq(Xc, Yc)
        single.append((errs(Wc, Xc, Yc)['mean'], k))
    single.sort()
    tops = [k for _, k in single[:5]]
    for k in tops[:3]:
        Wc, Wz = lsq(*design(dc, u, [k])), lsq(*design(dz, u, [k]))
        cands.append({'model': 'linear1', 'sources': [k],
                      'test_on_caocao': errs(Wz, *design(dc, u, [k])),
                      'test_on_zhaoyun': errs(Wc, *design(dz, u, [k]))})
    for i in range(len(tops)):
        for j in range(i + 1, len(tops)):
            ks = [tops[i], tops[j]]
            Wc, Wz = lsq(*design(dc, u, ks)), lsq(*design(dz, u, ks))
            cands.append({'model': 'linear2', 'sources': ks,
                          'test_on_caocao': errs(Wz, *design(dc, u, ks)),
                          'test_on_zhaoyun': errs(Wc, *design(dz, u, ks))})
    for c in cands:
        c['cross_mean'] = round((c['test_on_caocao']['mean'] + c['test_on_zhaoyun']['mean']) / 2, 3)
    cands.sort(key=lambda c: c['cross_mean'])
    best = cands[0]
    both = merge(dc, dz)
    if best['model'] == 'rest':
        W = W_rest
    else:
        W = lsq(*design(both, u, best['sources']))
    dmax = max(math.sqrt(sum(c * c for c in y)) for y in design(both, u, [])[1])
    rule = {'joint': u, 'model': best['model'], 'sources': best['sources'],
            'dmax': round(dmax, 4),
            'W': [[round(w, 7) for w in row] for row in W],
            'cross_mean_deg': best['cross_mean'],
            'test_on_caocao': best['test_on_caocao'], 'test_on_zhaoyun': best['test_on_zhaoyun'],
            'rest_cross_mean_deg': next(c['cross_mean'] for c in cands if c['model'] == 'rest'),
            'candidates': [{k: c[k] for k in ('model', 'sources', 'cross_mean')} for c in cands[:6]]}
    return rule


def fit_inputs():
    """-> (dc, dz, ref, rest): the two characters' deviations, the reference and rest poses fit_joint reads."""
    lc, lz = pc_locals('caocao'), pc_locals('zhaoyun')
    rest = C.pc_skeleton(C.char_paths('caocao')[1])['rest_rot']
    # reference = rest pose.  (The mean stock pose was tried as reference to keep rotation
    # vectors away from the 180 deg wrap; cross-character error got worse for 33/35/37.)
    ref = {j: rest[j] for j in set(lc) | set(lz)}
    # plain shortest-arc deviations.  (Unwrapping toward a per-joint center, or along time,
    # was tried: cross-character error got worse for 33-38 and the 180 deg flip of the hand
    # sources remained; the converter handles that flip at apply time instead.)
    dc, dz = devs(lc, ref), devs(lz, ref)
    return dc, dz, ref, rest


_W = {}


def _init_worker():
    _W['in'] = fit_inputs()


def _fit_joint(u):
    return fit_joint(u, *_W['in'])


def default_jobs():
    """Worker processes: DW6_JOBS, else one per CPU thread but one; at most MAX_JOBS."""
    return min(MAX_JOBS, int(os.environ.get('DW6_JOBS') or 0) or max(1, (os.cpu_count() or 2) - 1))


def cmd_fit(jobs=None):
    # fit_joint reads its inputs only, so the joints can be fitted in worker processes (each builds the inputs
    # itself, the same numbers); the rules come back in HELPERS + TIPS order, the bytes of one by one
    jobs = min(default_jobs() if jobs is None else jobs, len(HELPERS + TIPS))
    ex = None
    if jobs > 1:
        import concurrent.futures
        ex = concurrent.futures.ProcessPoolExecutor(jobs, initializer=_init_worker)
        for _ in range(jobs):           # start the workers now: they load while this process does
            ex.submit(int)
    try:
        dc, dz, ref, rest = fit_inputs()
        found = ex.map(_fit_joint, HELPERS + TIPS) if ex else (fit_joint(u, dc, dz, ref, rest) for u in HELPERS + TIPS)
        rules = []
        for u, r in zip(HELPERS + TIPS, found):
            print(u, r['model'], r['sources'], 'cross %.2f' % r['cross_mean_deg'],
                  'rest %.2f' % r['rest_cross_mean_deg'], r['test_on_caocao'], r['test_on_zhaoyun'], flush=True)
            rules.append(r)
    finally:
        if ex:
            ex.shutdown()
    used = sorted({r['joint'] for r in rules} | {k for r in rules for k in r['sources']})
    out = {'note': 'd_j = log(ref_j^-1 L_j) (rotation vector, radians, joint-local; ref = rest '
                   'pose); d_u predicted (clamped to |d_u| <= dmax seen in training) as W [1, d_src...]; trained on stock PC Cao Cao + Zhao Yun',
           'ref': {str(j): [round(x, 7) for x in ref[j]] for j in used},
           'mapped_pc': MAPPED_PC, 'face_const': FACE_CONST, 'rules': rules}
    os.makedirs(C.MAP_DIR, exist_ok=True)
    path = os.path.join(C.MAP_DIR, 'helpers.json')
    json.dump(out, open(path, 'w'), indent=1)
    print('wrote', path)


def cmd_survey():
    import collections
    import struct
    import g1a
    files = sorted(f for f in os.listdir(C.PC_MOTION) if f.endswith(('.bin', '.bin2')))
    res = {}
    for f in files:
        d = open(os.path.join(C.PC_MOTION, f), 'rb').read()
        cnt, var, nb = collections.Counter(), collections.Counter(), 0
        i = 0
        while True:
            i = d.find(b'_A1G2400', i)
            if i < 0:
                break
            sz = struct.unpack_from('<I', d, i + 8)[0] * 16
            try:
                g = g1a.parse(d[i:i + sz])
            except Exception:
                i += 16
                continue
            i += sz
            if len(g.groups) < 2:
                continue
            nb += 1
            for bone, ti in g.groups[0]:
                cnt[bone] += 1
                if any(len(c.keys) > 1 for c in g.tracks[ti].curves):
                    var[bone] += 1
        if nb:
            res[f] = {'body_g1as': nb,
                      'core_missing': [k for k in range(1, 73) if cnt[k] < nb],
                      'ids_ge_73': {k: [cnt[k], var[k]] for k in sorted(cnt) if k >= 73}}
            print(f, nb, res[f]['core_missing'], res[f]['ids_ge_73'])
    path = os.path.join(C.MAP_DIR, 'pc_joint_survey.json')
    json.dump(res, open(path, 'w'), indent=1)
    print('wrote', path)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == 'fit':
        cmd_fit(int(sys.argv[sys.argv.index('--jobs') + 1]) if '--jobs' in sys.argv else None)
    else:
        {'survey': cmd_survey}[sys.argv[1]]()
