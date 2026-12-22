"""PS2 (SLUS-21774) `0x51` body animation -> DW6 PC G1A (0024).

See docs/formats/anim_retarget.md.  Standard library only; run with `python -I`.

    python -I ps2_to_g1a.py convert  <char> <slot> <out.g1a> [opts]   one slot of the PS2 bank
    python -I ps2_to_g1a.py validate <char> [opts] [--slots a,b,..]    convert every shared slot,
                                       compare with the stock PC G1A -> extracted/anim/map/validate_<char>.json
    python -I ps2_to_g1a.py port     <char> <outdir> [opts]            convert every PS2 slot of the
                                       bank (set B + set-A-only + 60-63) to <outdir>/slotNNN.g1a
  opts: --tol-rot R (quaternion component, default 3e-3)  --tol-pos P (units, default 0.15)
        --acc rest|idle-mean|idle-loop (accessory fill, default idle-mean)
        --map <file> (bone map JSON; default extracted/anim/map/<char>_motion.json, else _rest.json)

Chars: caocao, zhaoyun (validation, have stock PC animations), machao (port target).

Conversion (all derived in bonemap_build.py / bonemap_extra.py):
  * PS2 local Euler -> quaternion with Rz*Ry*Rx (settled: 0.73 deg median vs 35 deg for Ry*Rz*Rx);
  * world axes: PC = Rx(180) * PS2  (G = (1,0,0,0)); every mapped bone has the same rest-frame
    offset C = Rx(180), so the per-bone conversion is L_pc = C^-1 L_ps2 C, i.e. (x,y,z,w) ->
    (x,-y,-z,w), positions (x,y,z) -> (x,-y,-z), scale 1 (PC rest bone lengths = PS2 ones);
  * PS2 bone 0 translation (root motion) -> PC joint 1 position; PS2 24/25 -> PC 41/42;
  * PC joints without a PS2 source: helpers and third finger joints by the learned linear
    rules of helpers.json; face 76/83 constant at rest; the target character's accessory
    joints from its own PC idle (`.bin2` sec2 slot 0), as a constant mean pose by default.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bonemap_common as C  # noqa: E402
import g1a  # noqa: E402
import ps2_anim  # noqa: E402

DEG = 180.0 / math.pi
ROOT = C.ROOT
PLUS_ONE_SLOTS = {419}
# Experiment switch (RETARGET_BRANCH=1): branch-continuous source vectors near 180 deg.  Off by
# default: it removes the Cao Cao slot-60 spike but creates one in slot 455 (section 3 of the doc).
BRANCH = os.environ.get('RETARGET_BRANCH', '0') == '1'
TIPS = {45, 48, 51, 54, 57, 60, 63, 66, 69, 72}       # third finger phalanges


# ---------------------------------------------------------------- setup

class Target:
    """Everything the converter needs for one character: skeletons, map, rules, templates."""

    def __init__(self, name, map_path=None, acc='idle-mean'):
        self.name = name
        c = C.CHARS[name]
        self.ps = C.ps2_skeleton(c['ps2_model'])
        mot, mdl = C.char_paths(name)
        self.pc = C.pc_skeleton(mdl)
        if map_path is None:
            for suf in ('motion', 'rest'):
                p = os.path.join(C.MAP_DIR, '%s_%s.json' % (name, suf))
                if os.path.exists(p):
                    map_path = p
                    break
        self.map_path = map_path
        m = json.load(open(map_path))
        self.G = tuple(m['G'])
        self.map = {int(k): v for k, v in m['map'].items()}
        # per-bone world offset C_i (W_pc = G W_ps2 C_i), from the two rest poses
        wps = C.world_rest(self.ps['parents'], self.ps['rest_rot'], self.ps['rest_pos'])
        wpc = C.world_rest(self.pc['parents'], self.pc['rest_rot'], self.pc['rest_pos'])
        self.Coff = {i: C.qnorm(C.qmul(C.qinv(C.qmul(self.G, wps[i][0])), wpc[j][0]))
                     for i, j in self.map.items()}
        self.scale = m.get('pos_scale', m.get('pos_scale_rest', 1.0))
        h = json.load(open(os.path.join(C.MAP_DIR, 'helpers.json')))
        self.rules = [r for r in h['rules'] if r['joint'] < len(self.pc['parents'])]
        self.ref = {int(k): tuple(v) for k, v in h['ref'].items()}
        self.face = [j for j in h['face_const'] if j < len(self.pc['parents'])]
        self.acc_mode = acc
        self.acc = self._accessories(mot, c)

    def _accessories(self, mot, c):
        """Accessory joints = ids >= 73 that the character's own PC idle (.bin2 slot 0) animates,
        minus the constant face joints.  Returns {joint: (rot list, pos list|None)} at 60 fps."""
        base = c['pc_motion'] or ('%02d%s.bin' % (c['k'], c['pc_model'][4:-4]))
        p2 = os.path.join(C.PC_MOTION, base + '2')
        if not os.path.exists(p2):
            return {}
        d = open(p2, 'rb').read()
        secs = g1a.container(d)
        p, s = secs[2]
        sub = g1a.container(d, p)
        q, t = sub[0]
        g = C.pc_sample(d[q:q + t])
        self.idle_duration = g['duration']
        out = {}
        for j, rs in g['rot'].items():
            if j < 73 or j in self.face:
                continue
            out[j] = (rs, g['pos'].get(j))
        return out


def ps2_pose(tgt, blob, n=None):
    """Sample the PS2 blob and map it onto PC joints: {joint: [quat]}, {joint: [pos]}, n."""
    a = C.ps2_sample(blob, tgt.ps, 'zyx', n)
    n = a['n']
    rot, pos = {}, {}
    par = tgt.ps['parents']
    for i, j in tgt.map.items():
        if i not in a['rot_tracked'] and i not in a['pos_tracked']:
            continue
        ci = tgt.Coff[i]
        cp = tgt.Coff.get(par[i], tgt.G) if par[i] >= 0 else None
        if i in a['rot_tracked']:
            if par[i] >= 0:
                cpi = C.qinv(cp)
                rot[j] = C.align([C.qnorm(C.qmul(C.qmul(cpi, q), ci)) for q in a['rot'][i]])
            else:
                rot[j] = C.align([C.qnorm(C.qmul(C.qmul(tgt.G, q), ci)) for q in a['rot'][i]])
        if i in a['pos_tracked'] and a['pos'][i] is not None:
            # translation lives in the parent's frame: rotate by C_parent^-1 (root: by G)
            r = C.qinv(cp) if par[i] >= 0 else tgt.G
            pos[j] = [tuple(x * tgt.scale for x in C.qrot(r, p)) for p in a['pos'][i]]
    return rot, pos, n


def branch_continuous(vs, limit=2.6):
    """A source joint more than ~150 deg from rest has two equivalent rotation vectors (angle
    th and th - 2*pi about the same axis); the shortest arc flips between them at 180 deg and
    the linear rules then jump (Cao Cao slot 60, hand 39 at 179 deg: joint 35 off by 166 deg).
    Beyond `limit` take the branch nearer the previous frame; below it always the shortest arc."""
    out = []
    prev = None
    for v in vs:
        th = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        if prev is not None and th > limit:
            f = (th - 2 * math.pi) / th
            alt = (v[0] * f, v[1] * f, v[2] * f)
            if sum((a - b) ** 2 for a, b in zip(alt, prev)) < sum((a - b) ** 2 for a, b in zip(v, prev)):
                v = alt
        out.append(v)
        prev = v
    return out


def fill_unmapped(tgt, rot, n):
    """Helpers / fingertips by rule, face constant, accessories from the idle template."""
    pc = tgt.pc
    devs = {}

    def dev(k):
        if k not in devs:
            rr = C.qinv(tgt.ref[k])
            src = rot.get(k) or [pc['rest_rot'][k]] * n
            v = [C.qlog(C.qmul(rr, q)) for q in src]
            devs[k] = branch_continuous(v) if BRANCH else v
        return devs[k]
    extra_rot, extra_pos = {}, {}
    for r in tgt.rules:
        u = r['joint']
        if u in rot:
            continue
        W = r['W']
        ref = tgt.ref[u]
        srcs = [dev(k) for k in r['sources']]
        out = []
        for t in range(n):
            x = [1.0]
            for sv in srcs:
                x += sv[t]
            d = [sum(w * xi for w, xi in zip(W[o], x)) for o in range(3)]
            m = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
            if m > r['dmax']:                   # stay inside the range seen in stock data
                d = [c * r['dmax'] / m for c in d]
            out.append(C.qnorm(C.qmul(ref, C.qexp(d))))
        extra_rot[u] = C.align(out)
    for u in tgt.face:
        extra_rot[u] = [pc['rest_rot'][u]] * n
    for u, (rs, ps) in tgt.acc.items():
        if tgt.acc_mode == 'rest':
            continue
        if tgt.acc_mode == 'idle-loop':
            m = len(rs) - 1 if len(rs) > 1 else 1
            extra_rot[u] = C.align([rs[t % m] for t in range(n)])
            if ps:
                extra_pos[u] = [ps[t % m] for t in range(n)]
        else:
            q = C.qavg(C.align(rs))
            extra_rot[u] = [q] * n
            if ps:
                extra_pos[u] = [tuple(sum(p[c] for p in ps) / len(ps) for c in range(3))] * n
    return extra_rot, extra_pos


# ---------------------------------------------------------------- curve fitting

def _tangents(v, ts):
    n = len(v)
    out = []
    for i in range(n):
        a, b = max(0, i - 1), min(n - 1, i + 1)
        out.append((v[b] - v[a]) / (ts[b] - ts[a]) if b > a else 0.0)
    return out


def _hermite(p0, p1, m0, m1):
    """G1A key (a, b, c, d) of the cubic Hermite segment; m0/m1 already scaled by the span."""
    return (2 * (p0 - p1) + m0 + m1, 3 * (p1 - p0) - 2 * m0 - m1, m0, p0)


def fit_curve(v, ts, tol):
    """Greedy piecewise-cubic Hermite fit through the dense samples (knots on frames, C1 at
    knots, tangents by central differences).  Every sample stays within tol."""
    n = len(v)
    if n == 1 or max(v) - min(v) <= tol * 0.5:
        m = sum(v) / n if n > 1 else v[0]
        return g1a.Curve([(0, 0, 0, g1a.f2bits(m))], [g1a.f2bits(ts[-1] if ts[-1] > 0 else 1.0 / 60)])
    dv = _tangents(v, ts)
    keys, times = [], []
    i = 0
    while i < n - 1:
        best = i + 1
        j = i + 1
        while j < n:
            span = ts[j] - ts[i]
            a, b, c, d = _hermite(v[i], v[j], dv[i] * span, dv[j] * span)
            ok = True
            for m in range(i + 1, j):
                u = (ts[m] - ts[i]) / span
                if abs(((a * u + b) * u + c) * u + d - v[m]) > tol:
                    ok = False
                    break
            if not ok:
                break
            best = j
            j += 1
        span = ts[best] - ts[i]
        key = _hermite(v[i], v[best], dv[i] * span, dv[best] * span)
        keys.append(tuple(g1a.f2bits(x) for x in key))
        times.append(g1a.f2bits(ts[best]))
        i = best
    return g1a.Curve(keys, times)


def build_g1a(duration, tracks, groups, tol_rot, tol_pos):
    """Like g1a.from_samples, but with cubic Hermite segments (stock-like sizes)."""
    g = g1a.G1A()
    g.duration = g1a.f2bits(duration)
    index = {}
    for tr in sorted(tracks, key=lambda x: x['bone']):
        n = len(tr['rot'])
        ts = [min(i / 60.0, duration) for i in range(n)]
        if n > 1:
            ts[-1] = duration
        qs = C.align([C.qnorm(q) for q in tr['rot']])
        curves = [fit_curve([q[c] for q in qs], ts, tol_rot) for c in range(4)]
        ty = 2
        if tr.get('pos') is not None:
            ty = 4
            curves += [fit_curve([p[c] for p in tr['pos']], ts, tol_pos) for c in range(3)]
        index[tr['bone']] = len(g.tracks)
        g.tracks.append(g1a.Track(ty, curves))
    for bl in groups:
        g.groups.append([(b, index[b]) for b in sorted(bl)])
    return g


def convert(tgt, blob, tol_rot=3e-3, tol_pos=0.15, duration=None, dense=None, nframes=None):
    rot, pos, n = ps2_pose(tgt, blob, nframes)
    xr, xp = fill_unmapped(tgt, rot, n)
    rot.update(xr)
    for k, v in xp.items():
        pos.setdefault(k, v)
    dur = duration if duration is not None else (n - 1) / 60.0
    if n == 1:
        dur = duration or 1.0 / 60
    limit = tgt.pc['index_count']
    tracks = []
    for j in sorted(rot):
        if j >= limit or j == 0:
            continue
        tracks.append({'bone': j, 'rot': rot[j], 'pos': pos.get(j)})
    bones = {t['bone'] for t in tracks}
    groups = [sorted(bones), [b for b in g1a.STOCK_GROUP1 if b in bones]]
    g = build_g1a(dur, tracks, groups, tol_rot, tol_pos)
    if dense is not None:
        dense.update({t['bone']: t for t in tracks})
    return g1a.write(g)


# ---------------------------------------------------------------- validation

def fk_positions(parents, rest_pos, rots, poss, t):
    W = []
    for j, p in enumerate(parents):
        lp = poss[j][t] if poss.get(j) else rest_pos[j]
        if p < 0:
            W.append((rots[j][t], tuple(lp)))
        else:
            pr, pp = W[p]
            rp = C.qrot(pr, lp)
            W.append((C.qmul(pr, rots[j][t]), (pp[0] + rp[0], pp[1] + rp[1], pp[2] + rp[2])))
    return [w[1] for w in W]


def compare(tgt, out_bytes, stock_bytes, mapped_pc):
    """Error of the converted G1A (re-parsed and resampled) against the stock one."""
    got = C.pc_sample(out_bytes)
    ref = C.pc_sample(stock_bytes)
    n = ref['n']
    if got['n'] != n:
        return {'frame_mismatch': [got['n'], n]}
    pc = tgt.pc
    nb = len(pc['parents'])

    def dense(an):
        return [an['rot'].get(j) or [pc['rest_rot'][j]] * n for j in range(nb)]
    gr, rr = dense(got), dense(ref)
    res = {'frames': n, 'duration_stock': round(ref['duration'], 5), 'duration_out': round(got['duration'], 5),
           'bytes_out': len(out_bytes), 'bytes_stock': len(stock_bytes)}
    cls = {'mapped': mapped_pc, 'helper': [r['joint'] for r in tgt.rules if r['joint'] not in TIPS],
           'fingertip': [r['joint'] for r in tgt.rules if r['joint'] in TIPS],
           'accessory': sorted(j for j in ref['rot'] if j >= 73 and j not in tgt.face)}
    per_joint = {}
    for name, js in cls.items():
        allv = []
        for j in js:
            if j not in ref['rot'] and j not in got['rot']:
                continue
            e = [C.qangle(gr[j][t], rr[j][t]) * DEG for t in range(n)]
            per_joint[j] = (max(e), sum(e) / n)
            allv += e
        if allv:
            res[name] = {'mean_deg': round(sum(allv) / len(allv), 3), 'max_deg': round(max(allv), 2)}
    res['per_joint'] = {str(j): [round(a, 2), round(b, 3)] for j, (a, b) in per_joint.items()}
    # root (joint 1) position
    if 1 in ref['pos'] and 1 in got['pos']:
        d = [math.dist(a, b) for a, b in zip(got['pos'][1], ref['pos'][1])]
        res['root_pos'] = {'mean': round(sum(d) / n, 3), 'max': round(max(d), 3)}
    # world positions of the mapped joints (FK with the PC skeleton; worst joint)
    gp = {j: got['pos'][j] for j in got['pos']}
    rp = {j: ref['pos'][j] for j in ref['pos']}
    worst = 0.0
    tot = cnt = 0
    for t in range(0, n, max(1, n // 40)):
        A = fk_positions(pc['parents'], pc['rest_pos'], gr, gp, t)
        B = fk_positions(pc['parents'], pc['rest_pos'], rr, rp, t)
        for j in mapped_pc:
            d = math.dist(A[j], B[j])
            worst = max(worst, d)
            tot += d
            cnt += 1
    res['world_pos_mapped'] = {'mean': round(tot / cnt, 3), 'max': round(worst, 3)}
    return res


def compression_error(out_bytes, dense):
    """Max deviation of the written curves from the pre-compression samples at the frames."""
    got = C.pc_sample(out_bytes)
    er = ep = 0.0
    for j, tr in dense.items():
        for a, b in zip(got['rot'][j], tr['rot']):
            er = max(er, C.qangle(a, C.qnorm(b)) * DEG)
        if tr.get('pos'):
            for a, b in zip(got['pos'][j], tr['pos']):
                ep = max(ep, math.dist(a, b))
    return {'rot_deg': round(er, 3), 'pos': round(ep, 4)}


def opts(argv):
    o = {'tol_rot': 3e-3, 'tol_pos': 0.15, 'acc': 'idle-mean', 'map': None, 'slots': None}
    for i, a in enumerate(argv):
        if a == '--tol-rot':
            o['tol_rot'] = float(argv[i + 1])
        elif a == '--tol-pos':
            o['tol_pos'] = float(argv[i + 1])
        elif a == '--acc':
            o['acc'] = argv[i + 1]
        elif a == '--map':
            o['map'] = argv[i + 1]
        elif a == '--slots':
            o['slots'] = [int(x) for x in argv[i + 1].split(',')]
    return o


def cmd_validate(name, o):
    tgt = Target(name, o['map'], o['acc'])
    mot, _ = C.char_paths(name)
    stock = C.pc_slots(mot)
    bank = C.ps2_bank(C.CHARS[name]['k'])
    # joints that receive PS2 rotation data (PS2 20/21 -> PC 33/34 are never animated on
    # PS2, so those PC joints come from the helper rules instead)
    tracked = set()
    for s, (src, blob) in bank.items():
        if s in stock:
            tracked |= C.ps2_sample(blob, tgt.ps)['rot_tracked']
            break
    mapped_pc = sorted(j for i, j in tgt.map.items() if i in tracked and j != 1)
    rows = {}
    for s in sorted(bank):
        if s not in stock or (o['slots'] and s not in o['slots']):
            continue
        src, blob = bank[s]
        ref = g1a.parse(stock[s])
        dense = {}
        n_pc = g1a.frame_count(ref)
        n_ps2 = ps2_anim.parse(blob)['nframes']
        # PS2 nframes = PC frames for almost every slot; a few are one short (sampled to t = nframes)
        nfix = n_pc if n_ps2 == n_pc - 1 else None
        out = convert(tgt, blob, o['tol_rot'], o['tol_pos'], dense=dense, nframes=nfix)
        r = compare(tgt, out, stock[s], mapped_pc)
        if nfix:
            r['ps2_nframes_one_short'] = True
        r['compression_err'] = compression_error(out, dense)
        r['source'] = src
        rows[s] = r
        if 'frame_mismatch' in r:
            print(s, src, 'frame mismatch', r['frame_mismatch'], flush=True)
            continue
        print('%3d %-9s n=%3d mapped %6.2f/%6.2f helper %6.2f/%6.2f acc %s root %s wpos %s size %d/%d comp %s' % (
            s, src, r['frames'], r['mapped']['mean_deg'], r['mapped']['max_deg'],
            r.get('helper', {}).get('mean_deg', -1), r.get('helper', {}).get('max_deg', -1),
            r.get('accessory'), r.get('root_pos'), r['world_pos_mapped'], r['bytes_out'], r['bytes_stock'],
            r['compression_err']),
            flush=True)
    summ = summarize(rows)
    out = {'char': name, 'map': os.path.relpath(tgt.map_path, ROOT), 'opts': o, 'summary': summ,
           'slots': {str(k): v for k, v in rows.items()}}
    suf = '' if o['acc'] == 'idle-mean' else '_' + o['acc']
    if (o['tol_rot'], o['tol_pos']) != (3e-3, 0.15):
        suf += '_tol%g_%g' % (o['tol_rot'], o['tol_pos'])
    path = os.path.join(C.MAP_DIR, 'validate_%s%s.json' % (name, suf))
    json.dump(out, open(path, 'w'), indent=1)
    print(json.dumps(summ, indent=1))
    print('wrote', path)


def summarize(rows):
    ok = {s: r for s, r in rows.items() if 'frame_mismatch' not in r}
    s = {'slots_compared': len(ok), 'frame_mismatch': [k for k, r in rows.items() if 'frame_mismatch' in r]}
    for cls in ('mapped', 'helper', 'fingertip', 'accessory'):
        v = [(r[cls]['mean_deg'], r[cls]['max_deg'], r['frames'], k) for k, r in ok.items() if cls in r]
        if not v:
            continue
        fr = sum(x[2] for x in v)
        means = sorted(x[0] for x in v)
        s[cls] = {'frame_weighted_mean_deg': round(sum(x[0] * x[2] for x in v) / fr, 3),
                  'median_slot_mean_deg': means[len(means) // 2],
                  'median_slot_max_deg': sorted(x[1] for x in v)[len(v) // 2],
                  'worst_slots_by_mean': sorted(((x[0], x[3]) for x in v), reverse=True)[:8]}
    rp = [(r['root_pos']['mean'], r['root_pos']['max'], k) for k, r in ok.items() if 'root_pos' in r]
    if rp:
        s['root_pos'] = {'median_slot_mean': sorted(x[0] for x in rp)[len(rp) // 2],
                         'median_slot_max': sorted(x[1] for x in rp)[len(rp) // 2],
                         'worst': sorted(((x[1], x[2]) for x in rp), reverse=True)[:8]}
    wp = [(r['world_pos_mapped']['mean'], r['world_pos_mapped']['max'], k) for k, r in ok.items()]
    s['world_pos_mapped'] = {'median_slot_mean': sorted(x[0] for x in wp)[len(wp) // 2],
                             'median_slot_max': sorted(x[1] for x in wp)[len(wp) // 2],
                             'worst': sorted(((x[1], x[2]) for x in wp), reverse=True)[:8]}
    bo = sum(r['bytes_out'] for r in ok.values())
    bs = sum(r['bytes_stock'] for r in ok.values())
    s['size'] = {'out': bo, 'stock': bs, 'ratio': round(bo / bs, 3)}
    # per-joint aggregate over slots (one bad joint everywhere = a map/transform bug)
    pj = {}
    for r in ok.values():
        for j, (mx, mn) in r['per_joint'].items():
            a = pj.setdefault(j, [0.0, 0.0, 0])
            a[0] = max(a[0], mx)
            a[1] += mn * r['frames']
            a[2] += r['frames']
    s['per_joint_mean_deg'] = {j: [round(a[1] / a[2], 3), round(a[0], 1)] for j, a in
                               sorted(pj.items(), key=lambda x: int(x[0]))}
    return s


def cmd_convert(name, slot, path, o):
    tgt = Target(name, o['map'], o['acc'])
    bank = C.ps2_bank(C.CHARS[name]['k'])
    out = convert(tgt, bank[slot][1], o['tol_rot'], o['tol_pos'])
    open(path, 'wb').write(out)
    print('wrote', path, len(out), 'bytes from', bank[slot][0])


def cmd_port(name, outdir, o):
    tgt = Target(name, o['map'], o['acc'])
    bank = C.ps2_bank(C.CHARS[name]['k'])
    os.makedirs(outdir, exist_ok=True)
    index = {}
    for s in sorted(bank):
        src, blob = bank[s]
        nf = ps2_anim.parse(blob)['nframes']
        # slot 419 is one PS2 frame short of the PC clip for both reference characters
        # (Cao Cao, Zhao Yun): sample it through t = nframes.  Everything else: nframes.
        nfix = nf + 1 if s in PLUS_ONE_SLOTS else None
        out = convert(tgt, blob, o['tol_rot'], o['tol_pos'], nframes=nfix)
        g = g1a.parse(out)                     # strict: canonical layout
        p = os.path.join(outdir, 'slot%03d.g1a' % s)
        open(p, 'wb').write(out)
        index[s] = {'source': src, 'bytes': len(out), 'duration': round(g.fduration, 5),
                    'frames': g1a.frame_count(g), 'bones': len(g.groups[0])}
        print(s, index[s], flush=True)
    meta = {'char': name, 'map': os.path.relpath(tgt.map_path, ROOT), 'opts': o,
            'accessory_joints': sorted(tgt.acc), 'helper_joints': [r['joint'] for r in tgt.rules],
            'slots': index}
    json.dump(meta, open(os.path.join(outdir, 'index.json'), 'w'), indent=1)
    print('wrote', len(index), 'slots to', outdir)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    o = opts(argv)
    if argv[0] == 'validate':
        cmd_validate(argv[1], o)
    elif argv[0] == 'convert':
        cmd_convert(argv[1], int(argv[2]), argv[3], o)
    elif argv[0] == 'port':
        cmd_port(argv[1], argv[2], o)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
