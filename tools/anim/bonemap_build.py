"""Build and verify the PS2 -> PC bone map from animated motion (and from rest pose).

See docs/formats/anim_retarget.md.  Standard library only; run with `python -I`.

    python -I bonemap_build.py motion <char> [--order zyx] [--jobs N]
                                                             map from shared animations
                                                             (char = caocao | zhaoyun); the bone-pair
                                                             scores in N worker processes (default:
                                                             env DW6_JOBS, else CPU threads - 1, at
                                                             most 4: each holds the ~0.8 GB samples),
                                                             the same bytes as with one
    python -I bonemap_build.py rest <char> [--ref caocao]    map from hierarchy + rest pose only
                                                             (machao; also run on caocao/zhaoyun
                                                             to check it agrees with the motion map)
    python -I bonemap_build.py orders <char>                 score all six Euler orders

Outputs extracted/anim/map/<char>_motion.json, <char>_rest.json, <char>_orders.json.

Method (motion map):
  * every shared slot is sampled at 60 fps on both sides; world rotations by FK;
  * world angular velocity per frame, v = log(W(t+1) W(t)^-1), which is invariant to any
    constant per-bone rest/axis offset W -> W*C;
  * pass 1 matches |v| (also invariant to the global axis change G); the best pairs give G
    by Horn's method on the v vectors; pass 2 scores the full vectors G v_ps2 vs v_pc;
  * ties (zero-length PC helpers that move with their parent) are broken by hierarchy
    (PC parent = map of PS2 parent) and rest-pose distance;
  * per-bone world offsets C_i with W_pc = G W_ps2 C_i are taken from the rest poses and
    checked against a least-squares fit over every animated frame.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bonemap_common as C  # noqa: E402

DEG = 180.0 / math.pi
MAX_JOBS = 4            # worker processes at most: each one rebuilds the sampled animations (~0.8 GB)


def load_shared(name, order='zyx', limit=None):
    mot, mdl = C.char_paths(name)
    k = C.CHARS[name]['k']
    ps = C.ps2_skeleton(C.CHARS[name]['ps2_model'], order)
    pc = C.pc_skeleton(mdl)
    bank = C.ps2_bank(k)
    pcs = C.pc_slots(mot)
    pairs = []
    for s in sorted(bank):
        if s not in pcs:
            continue
        a = C.ps2_sample(bank[s][1], ps, order)
        g = C.pc_sample(pcs[s])
        if a['n'] != g['n']:
            continue                       # frame-count mismatch (slot 419): not comparable
        pairs.append((s, a, g))
        if limit and len(pairs) >= limit:
            break
    return ps, pc, pairs


def norm3(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def prepare(ps, pc, pairs):
    """World rotations and world angular velocities per slot."""
    out = []
    for s, a, g in pairs:
        Wp = C.world_rots(ps['parents'], C.full_local(ps, a))
        Wc = C.world_rots(pc['parents'], C.full_local(pc, g))
        vp = [[C.qlog(C.qmul(w[t + 1], C.qinv(w[t]))) for t in range(len(w) - 1)] for w in Wp]
        vc = [[C.qlog(C.qmul(w[t + 1], C.qinv(w[t]))) for t in range(len(w) - 1)] for w in Wc]
        out.append({'slot': s, 'Wp': Wp, 'Wc': Wc, 'vp': vp, 'vc': vc})
    return out


def vel_score(prep, i, j, G=None, slots=None):
    """sqrt(sum |v_pc - G v_ps2|^2 / sum |v_ps2|^2); with G=None only the speeds."""
    num = den = 0.0
    for k, P in enumerate(prep):
        if slots is not None and k not in slots:
            continue
        for a, b in zip(P['vp'][i], P['vc'][j]):
            if G is None:
                d = norm3(a) - norm3(b)
                num += d * d
            else:
                ga = C.qrot(G, a)
                num += (ga[0] - b[0]) ** 2 + (ga[1] - b[1]) ** 2 + (ga[2] - b[2]) ** 2
            den += a[0] * a[0] + a[1] * a[1] + a[2] * a[2]
    return math.sqrt(num / den) if den else float('inf')


def world_fit(prep, i, j, G, slots=None):
    """Best constant C with W_pc = G W_ps2 C (Markley average) and its residuals (deg)."""
    smp = []
    for k, P in enumerate(prep):
        if slots is not None and k not in slots:
            continue
        for wp, wc in zip(P['Wp'][i], P['Wc'][j]):
            smp.append(C.qnorm(C.qmul(C.qinv(C.qmul(G, wp)), wc)))
    c = C.qavg(smp)
    res = [C.qangle(c, q) * DEG for q in smp]
    return c, sum(res) / len(res), max(res)


def default_jobs():
    """Worker processes: DW6_JOBS, else one per CPU thread but one; at most MAX_JOBS."""
    return min(MAX_JOBS, int(os.environ.get('DW6_JOBS') or 0) or max(1, (os.cpu_count() or 2) - 1))


_W = {}


def _init_worker(name, order):
    ps, pc, pairs = load_shared(name, order)
    _W['prep'] = prepare(ps, pc, pairs)


def _vel_row(args):
    i, js, G, slots = args
    return [vel_score(_W['prep'], i, j, G, slots) for j in js]


def _world_fit(args):
    i, j, G, slots = args
    return world_fit(_W['prep'], i, j, G, slots)


class Scorer:
    """vel_score / world_fit over many bone pairs; with jobs > 1 in worker processes, which rebuild prep from the
    same files with the same code (the same numbers). Every score is one whole call, as in the serial loop, and
    the results come back in submission order, so the dicts and the output are the serial ones bit for bit."""

    def __init__(self, name, order, jobs):
        self.prep, self.ex = None, None
        if jobs > 1:
            import concurrent.futures
            self.ex = concurrent.futures.ProcessPoolExecutor(jobs, initializer=_init_worker, initargs=(name, order))
            for _ in range(jobs):       # start the workers now: they load while this process does
                self.ex.submit(int)

    def vel(self, cand, js, G=None, slots=None):
        """{(i, j): vel_score(prep, i, j, G, slots)} for i in cand for j in js, in that order."""
        if self.ex:
            rows = list(self.ex.map(_vel_row, [(i, js, G, slots) for i in cand]))
        else:
            rows = [[vel_score(self.prep, i, j, G, slots) for j in js] for i in cand]
        return {(i, j): v for i, row in zip(cand, rows) for j, v in zip(js, row)}

    def fits(self, ijs, G, slots):
        """[world_fit(prep, i, j, G, slots) for (i, j) in ijs]."""
        if self.ex:
            return list(self.ex.map(_world_fit, [(i, j, G, slots) for i, j in ijs]))
        return [world_fit(self.prep, i, j, G, slots) for i, j in ijs]

    def close(self):
        if self.ex:
            self.ex.shutdown()


def build_motion(name, order='zyx', jobs=None):
    scorer = Scorer(name, order, default_jobs() if jobs is None else jobs)
    try:
        return _build_motion(name, order, scorer)
    finally:
        scorer.close()


def _build_motion(name, order, scorer):
    ps, pc, pairs = load_shared(name, order)
    nps, npc = len(ps['parents']), len(pc['parents'])
    prep = prepare(ps, pc, pairs)
    scorer.prep = prep
    allslots = set(range(len(prep)))
    rot_ps = sorted(set().union(*[a['rot_tracked'] for _, a, _ in pairs]))
    pos_ps = sorted(set().union(*[a['pos_tracked'] for _, a, _ in pairs]))
    rot_pc = sorted(set().union(*[set(g['rot']) for _, _, g in pairs]))
    pos_pc = sorted(set().union(*[set(g['pos']) for _, _, g in pairs]))
    # PS2 bones whose rotation is tracked but constant in world (bone 0) carry no signal
    cand_ps = [i for i in rot_ps if any(norm3(v) > 1e-6 for P in prep for v in P['vp'][i])]

    # pass 1: speed only (invariant to G and to per-bone offsets)
    mag = scorer.vel(cand_ps, rot_pc)
    best1 = {i: min(rot_pc, key=lambda j: mag[i, j]) for i in cand_ps}

    def fit_G(sel, slots):
        prs = [(a, b) for i, j in sel.items() for k, P in enumerate(prep) if k in slots
               for a, b in zip(P['vp'][i], P['vc'][j])]
        return C.horn(prs)
    G = fit_G({i: j for i, j in best1.items() if mag[i, j] < 0.3}, allslots)

    # slots whose PC animation is not the PS2 one: per-slot RMS angular-velocity error of
    # the pass-1 pairs in deg/frame (absolute, so near-static slots are not penalised)
    good = {i: j for i, j in best1.items() if mag[i, j] < 0.3}
    per_slot = []
    for P in prep:
        num = cnt = 0
        for i, j in good.items():
            for a, b in zip(P['vp'][i], P['vc'][j]):
                ga = C.qrot(G, a)
                num += (ga[0] - b[0]) ** 2 + (ga[1] - b[1]) ** 2 + (ga[2] - b[2]) ** 2
                cnt += 1
        per_slot.append(math.sqrt(num / cnt) * DEG if cnt else 0.0)
    med = sorted(per_slot)[len(per_slot) // 2]
    bad = {k for k, v in enumerate(per_slot) if v > max(4 * med, 1.0)}
    use = allslots - bad

    # pass 2: full vectors, refit G on the clean slots
    vec = scorer.vel(cand_ps, rot_pc, G, use)
    best2 = {i: min(rot_pc, key=lambda j: vec[i, j]) for i in cand_ps}
    G = fit_G({i: j for i, j in best2.items() if vec[i, j] < 0.3}, use)
    G_fit = G
    G_snap, snap_deg = C.snap_axis_rotation(G)
    if G_snap is not None:
        G = G_snap
    vec = scorer.vel(cand_ps, rot_pc, G, use)

    wps = C.world_rest(ps['parents'], ps['rest_rot'], ps['rest_pos'])
    wpc = C.world_rest(pc['parents'], pc['rest_rot'], pc['rest_pos'])

    mp, rows = {}, []
    for i in range(nps):
        par = ps['parents'][i]
        r = {'ps2': i}
        if i in cand_ps:
            free = [j for j in rot_pc if j not in mp.values()]
            ranked = sorted(free, key=lambda j: vec[i, j])
            # shortlist: the 12 best velocity scores plus every PC child of the mapped
            # parent; the pick is the smallest pose residual of the offset model
            short = ranked[:12] + [j for j in free if par >= 0 and pc['parents'][j] == mp.get(par)
                                   and j not in ranked[:12]]
            fits = dict(zip(short, scorer.fits([(i, j) for j in short], G, use)))

            def key(j):
                hier = 0 if (par < 0 or pc['parents'][j] == mp.get(par)) else 1
                return (round(fits[j][1], 1), hier, norm3(sub3(C.qrot(G, wps[i][1]), wpc[j][1])))
            short.sort(key=key)
            j = short[0]
            c, rmean, rmax = fits[j]
            r.update({'pc': j, 'method': 'motion', 'vel_score': round(vec[i, j], 4),
                      'vel_rank': ranked.index(j) + 1,
                      'speed_score': round(mag[i, j], 4), 'resid_mean_deg': round(rmean, 3),
                      'resid_max_deg': round(rmax, 3),
                      'runner_up': [short[1], round(fits[short[1]][1], 2)] if len(short) > 1 else None,
                      'alternatives': [[x, round(vec[i, x], 3), round(fits[x][1], 2)] for x in short[1:5]]})
            mp[i] = j
        rows.append(r)

    # position-only bones (PS2 bone 0 = root motion): match local translation magnitude
    for i in pos_ps:
        if i in mp:
            continue
        best = None
        for j in pos_pc:
            num = den = 0.0
            for k, (s, a, g) in enumerate(pairs):
                if k not in use or a['pos'][i] is None or j not in g['pos']:
                    continue
                for p, q in zip(a['pos'][i], g['pos'][j]):
                    num += (norm3(p) - norm3(q)) ** 2
                    den += 1
            sc = math.sqrt(num / den) if den else float('inf')
            if best is None or sc < best[0]:
                best = (sc, j)
        rows[i].update({'pc': best[1], 'method': 'translation |p| trajectory',
                        'pos_rms': round(best[0], 3)})
        mp[i] = best[1]

    # bones never animated on PS2: hierarchy + rest pose
    for r in rows:
        i = r['ps2']
        if i in mp:
            continue
        par = ps['parents'][i]
        cands = [j for j in range(npc) if pc['parents'][j] == mp.get(par) and j not in mp.values()]
        if not cands:
            r.update({'pc': None, 'method': 'static on PS2', 'note': 'no free PC child of the mapped parent'})
            continue

        def rk(j):
            return (norm3(sub3(C.qrot(G, wps[i][1]), wpc[j][1])),
                    C.qangle(C.qmul(C.qmul(G, wps[i][0]), G_snap or G), wpc[j][0]))
        ranked = sorted(cands, key=rk)
        j = ranked[0]
        d0 = rk(j)
        r.update({'pc': j, 'method': 'rest (never animated on PS2)', 'rest_dist': round(d0[0], 3),
                  'rest_rot_deg': round(d0[1] * DEG, 2),
                  'tied_with': [x for x in ranked[1:] if abs(rk(x)[0] - d0[0]) < 0.01 and abs(rk(x)[1] - d0[1]) < 0.01]})
        if d0[0] > 1.0:
            r.update({'pc': None, 'method': 'static on PS2', 'note': 'nearest free child is %d at %.1f' % (j, d0[0])})
            continue
        mp[i] = j

    # per-bone offsets: rest-derived vs fitted; parent consistency
    mot = [(r['ps2'], r['pc']) for r in rows if r.get('pc') is not None and r['method'] == 'motion']
    c_fits = dict(zip(mot, scorer.fits(mot, G, use)))
    for r in rows:
        i, j = r['ps2'], r.get('pc')
        if j is None:
            continue
        c_rest = C.qnorm(C.qmul(C.qinv(C.qmul(G, wps[i][0])), wpc[j][0]))
        r['C_rest'] = [round(x, 6) for x in c_rest]
        if r['method'] == 'motion':
            c_fit = c_fits[i, j][0]
            r['C_fit'] = [round(x, 6) for x in c_fit]
            r['C_rest_vs_fit_deg'] = round(C.qangle(c_rest, c_fit) * DEG, 3)
        par = ps['parents'][i]
        r['pc_parent'] = pc['parents'][j]
        r['parent_consistent'] = par < 0 or pc['parents'][j] == mp.get(par) or \
            (par == 0 and pc['parents'][j] == mp.get(0))
        rl, pl = ps['rest_pos'][i], pc['rest_pos'][j]
        r['rest_len'] = [round(norm3(rl), 4), round(norm3(pl), 4)]

    num = den = 0.0
    for i, j in mp.items():
        a, b = norm3(ps['rest_pos'][i]), norm3(pc['rest_pos'][j])
        num += a * b
        den += a * a
    scale = num / den if den else 1.0

    unmapped = sorted(set(range(npc)) - set(mp.values()))
    return {
        'char': name, 'order': order,
        'slots_used': [pairs[k][0] for k in sorted(use)],
        'slots_rejected': [[pairs[k][0], round(per_slot[k], 3)] for k in sorted(bad)],
        'slot_vel_err_deg': {str(pairs[k][0]): round(per_slot[k], 3) for k in range(len(pairs))},
        'slot_median_score': round(med, 4),
        'ps2_model': C.CHARS[name]['ps2_model'], 'pc_model': C.CHARS[name]['pc_model'],
        'G_fit': [round(x, 6) for x in G_fit], 'G': [round(x, 6) for x in G],
        'G_fit_vs_snapped_deg': round(snap_deg, 3),
        'pos_scale_rest': round(scale, 5),
        'map': {str(r['ps2']): r['pc'] for r in rows if r.get('pc') is not None},
        'rows': rows,
        'pc_rot_tracked': rot_pc, 'pc_pos_tracked': pos_pc,
        'ps2_rot_tracked': rot_ps, 'ps2_pos_tracked': pos_ps,
        'pc_unmapped': unmapped,
        'pc_unmapped_animated': [j for j in unmapped if j in rot_pc],
    }


# ---------------------------------------------------------------- rest-only map

def build_rest(name, G=None, scale=None, ref=None):
    """Hierarchy + rest pose only.  G and the common per-bone offset come from a
    reference motion map (a format property: the axis change), never per-bone fits."""
    _, mdl = C.char_paths(name)
    ps = C.ps2_skeleton(C.CHARS[name]['ps2_model'])
    pc = C.pc_skeleton(mdl)
    refd = json.load(open(os.path.join(C.MAP_DIR, '%s_motion.json' % ref))) if ref else None
    if G is None:
        G = tuple(refd['G']) if refd else (1.0, 0.0, 0.0, 0.0)
    offs = [tuple(r['C_rest']) for r in refd['rows'] if 'C_rest' in r] if refd else [(1.0, 0.0, 0.0, 0.0)]
    Cc = C.qavg(C.align(offs))                 # the consensus per-bone offset
    wps = C.world_rest(ps['parents'], ps['rest_rot'], ps['rest_pos'])
    wpc = C.world_rest(pc['parents'], pc['rest_rot'], pc['rest_pos'])
    nps, npc = len(ps['parents']), len(pc['parents'])
    # height ratio from the root rest translation (|PS2 bone 0| vs |PC joint 1|)
    if scale is None:
        scale = norm3(pc['rest_pos'][1]) / norm3(ps['rest_pos'][0])
    mp, rows = {}, []
    ref_targets = set(refd['map'].values()) if refd else set()

    def steps_below(j, anc):
        k, n = j, 0
        while k >= 0:
            if k == anc:
                return n
            k = pc['parents'][k]
            n += 1
        return None
    for i in range(nps):
        par = ps['parents'][i]
        target_p = C.qrot(G, wps[i][1])
        target_p = tuple(x * scale for x in target_p)
        target_r = C.qmul(C.qmul(G, wps[i][0]), Cc)
        if par < 0:
            cands = [1]                        # PC joint 0 is the fixed origin; 1 carries the root
            r = {'ps2': i, 'pc': 1, 'method': 'root rule'}
            mp[i] = 1
            rows.append(r)
            continue
        anc = mp.get(par)
        scored = []
        for j in range(npc):
            if j in mp.values():
                continue
            st = steps_below(j, anc) if anc is not None else None
            if st is None or st < 1 or st > 3:
                continue
            d = norm3([x - y for x, y in zip(target_p, wpc[j][1])])
            ang = C.qangle(target_r, wpc[j][0]) * DEG
            prior = 0.0 if j in ref_targets else 0.5      # tie-break only: zero-length twins
            scored.append((d + 0.2 * ang + 2.0 * (st - 1) + prior, d, ang, st, j))
        scored.sort()
        if not scored:
            rows.append({'ps2': i, 'pc': None, 'method': 'rest', 'note': 'no candidate'})
            continue
        sc, d, ang, st, j = scored[0]
        if d > 2.0 or ang > 10.0:
            rows.append({'ps2': i, 'pc': None, 'method': 'rest', 'note': 'no PC joint within 2 units / 10 deg',
                         'nearest': j, 'pos_err': round(d, 3), 'rot_err_deg': round(ang, 3)})
            continue
        r = {'ps2': i, 'pc': j, 'method': 'rest', 'cost': round(sc, 3), 'pos_err': round(d, 3),
             'rot_err_deg': round(ang, 3), 'depth': st,
             'runner_up': scored[1][4] if len(scored) > 1 else None,
             'runner_up_cost': round(scored[1][0], 3) if len(scored) > 1 else None}
        rows.append(r)
        mp[i] = j
    return {'char': name, 'ps2_model': C.CHARS[name]['ps2_model'], 'pc_model': C.CHARS[name]['pc_model'],
            'G': [round(x, 6) for x in G], 'common_offset': [round(x, 6) for x in Cc],
            'pos_scale': round(scale, 5), 'ref': ref,
            'map': {str(r['ps2']): r['pc'] for r in rows if r['pc'] is not None}, 'rows': rows}


# ---------------------------------------------------------------- Euler order test

def orders(name):
    mpath = os.path.join(C.MAP_DIR, '%s_motion.json' % name)
    m = json.load(open(mpath))
    mp = {int(k): v for k, v in m['map'].items()}
    G = tuple(m['G'])
    out = {}
    for order in C.EULER_ORDERS:
        ps, pc, pairs = load_shared(name, order)
        errs = []
        disc = []
        for s, a, g in pairs:
            Wp = C.world_rots(ps['parents'], C.full_local(ps, a))
            Wc = C.world_rots(pc['parents'], C.full_local(pc, g))
            wps = C.world_rest(ps['parents'], ps['rest_rot'], ps['rest_pos'])
            wpc = C.world_rest(pc['parents'], pc['rest_rot'], pc['rest_pos'])
            for i, j in mp.items():
                if i not in a['tracked']:
                    continue
                c = C.qmul(C.qinv(C.qmul(G, wps[i][0])), wpc[j][0])
                for t in range(a['n']):
                    e = C.qangle(C.qmul(C.qmul(G, Wp[i][t]), c), Wc[j][t]) * DEG
                    errs.append(e)
        errs.sort()
        n = len(errs)
        out[order] = {'n': n, 'mean_deg': round(sum(errs) / n, 4), 'p50': round(errs[n // 2], 4),
                      'p99': round(errs[int(n * 0.99)], 4), 'max': round(errs[-1], 3)}
        print(order, out[order], flush=True)
    return out


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd, name = argv[0], argv[1]
    os.makedirs(C.MAP_DIR, exist_ok=True)
    if cmd == 'motion':
        order = argv[argv.index('--order') + 1] if '--order' in argv else 'zyx'
        out = build_motion(name, order, int(argv[argv.index('--jobs') + 1]) if '--jobs' in argv else None)
        path = os.path.join(C.MAP_DIR, '%s_motion.json' % name)
    elif cmd == 'rest':
        ref = argv[argv.index('--ref') + 1] if '--ref' in argv else 'caocao'
        out = build_rest(name, ref=ref)
        path = os.path.join(C.MAP_DIR, '%s_rest.json' % name)
    elif cmd == 'orders':
        out = orders(name)
        path = os.path.join(C.MAP_DIR, '%s_orders.json' % name)
    else:
        print(__doc__)
        return 1
    json.dump(out, open(path, 'w'), indent=1)
    print('wrote', path)
    if cmd in ('motion', 'rest'):
        for r in out['rows']:
            print(json.dumps({k: v for k, v in r.items() if k not in ('C_fit',)}))
        print('G', out['G'], 'scale', out.get('pos_scale_rest', out.get('pos_scale')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
