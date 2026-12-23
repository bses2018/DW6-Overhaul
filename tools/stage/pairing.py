"""PS2 map object -> PC stage model pairing (static, standard library only, `python -I`).

    python -I pairing.py p7      k            PS2 part-7 instance groups of map k (summary)
    python -I pairing.py base    [k ...]      match PS2 groups to PC Opl2 placements on shared maps 0-22
    python -I pairing.py holdout [k ...]      leave-one-map-out: predict map k's PC models from the others
    python -I pairing.py new     [k ...]      pairing tables for the PS2-only maps 23-27 (writes TSVs)
    python -I pairing.py layout  k [--donor N] [--holdout]
                                              write a PC Opl2 for PS2 map k (see layout docs below)

PS2 geometry entry 1032+k, OFS part 7 = the object instance list (decoded here):
  groups back to back until a group with count 0:
    {f32 bbmin[4], f32 bbmax[4] (world), u32 count, u32 kind, u32 c, u32 d}            48 B
    count x {f32 bbmin[4], f32 bbmax[4] (world), f32 rot[3][4] (rows), f32 t[4],
             f32 t2[4] (= t), f32 (0, ry, 0, 0), u32 coll_off (part 5), u32 model (part 3 index),
             u32 flags, u8 rgba[4]}                                                   144 B
  kind 0x80000000 = template object placed at the map origin (spawned gimmicks; the same 4-6
  groups end every map); on PC they are ordinary Opl2 models placed at the origin (sec4 types 2 and 12-19 on all
  23 maps; stage_layout.py copies 12-19 from the primary donor, docs/re/ps2_maps.md section 12).
  The instance bbox is the part-5 collision bbox of that model, transformed. After the groups
  come about 70-115 KB of a spatial index (offset lists), with no further instance records.
  tail[1] is the part-3 model index: 0 out-of-range ids on any map. Some ids point at empty
  part-3 slots (collision-only objects); they still have a part-5 record.
One PS2 group = one PC Opl2 model (the PC "parts" of sec3 are the PS2 group members):
  PC placement pos = (t0.x, -t0.y, rows*500 - t0.z), PC ry = -PS2 ry; model-space axes
  PC (x, y, z) = PS2 (x, -y, -z). Example: Hu Lao group (model 0 + model 1) = PC S01 model 182,
  bbox (-272, -100, -366)..(261, 1005, 333) exactly.

Keys:
  PS2 group key  = sorted member (geometry hash, offset from member 0 in its frame, rounded to 10),
                   geometry hash = tools/stage/ps2_geom.geo_hash (positions + primitive type; texture
                   ids ignored); empty part-3 slots use the part-5 collision bbox instead.
  PC model sig   = (bbox rounded to 1 unit, vertex count, index count) summed over the parts' best LOD.
                   Stage-independent: the same asset in two PC stages has the same sig.
"""
import collections
import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, HERE)
import ps2fmt  # noqa: E402
import ps2_geom  # noqa: E402
import pc_stage  # noqa: E402

OUT = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
CACHE = os.path.join(OUT, 'cache')
NAMES = {0: 'Yellow Turban', 1: 'Hu Lao Gate', 2: 'Xia Pi', 3: 'Wu/Yuan Shu', 4: 'Guan Du', 5: 'Xu Chang',
         6: 'Chang Ban', 7: 'Chi Bi', 8: 'Cheng Du', 9: 'Jing', 10: 'He Fei', 11: 'Ding Jun', 12: 'Fan Castle',
         13: 'Yi Ling', 14: 'Han Zhong', 15: 'Shi Ting', 16: 'He Fei Castle', 17: 'Wu Zhang',
         18: 'Ch RAMPAGE', 19: 'Ch SUDDEN DEATH', 20: 'Ch SPEED RUN', 21: 'Ch HAVOC', 22: 'Ch GAUNTLET',
         23: 'Jiang Dong', 24: 'He Bei', 25: 'Tong Gate', 26: 'Ru Xu Kou', 27: 'Jie Ting'}
NEW = (23, 24, 25, 26, 27)
BASE = tuple(range(23))
TWO_PI = 2 * math.pi


def rows(k):
    s = ps2fmt.load(1144 + k)
    return struct.unpack_from('<H', s, 6)[0]


def wrap(a):
    a = math.fmod(a, TWO_PI)
    if a > math.pi:
        a -= TWO_PI
    if a < -math.pi:
        a += TWO_PI
    return a


# ---------------------------------------------------------------- PS2 side
class PS2Map:
    def __init__(self, k):
        self.k = k
        self.rows = rows(k)
        d = ps2fmt.load(1032 + k)
        P = ps2fmt.parse_ofs(d)
        p3, recs, offs = ps2_geom.model_table(k)
        o5, s5 = P[5]
        self.p5 = d[o5:o5 + s5]
        self.models = []
        for i, r in enumerate(recs):
            if offs[i][0]:
                hdr, bs = ps2_geom.decode_model(p3, *offs[i])
                nv = sum(b['nv'] for b in bs)
                nt = sum(len(ps2_geom.tris(b)) for b in bs)
                self.models.append({'geo': ps2_geom.geo_hash(bs), 'bbox': r[4:7] + r[8:11], 'nv': nv, 'nt': nt,
                                    'nb': len(bs), 'tex': sorted(set(b['tex'] for b in bs if b['tex'] is not None))})
            else:
                self.models.append(None)
        o7, s7 = P[7]
        p = d[o7:o7 + s7]
        self.groups = []
        q = 0
        while q + 48 <= s7:
            n, kind, c, dd = struct.unpack_from('<4I', p, q + 32)
            if n == 0 or n > 64:
                break
            gb = struct.unpack_from('<8f', p, q)
            q += 48
            mem = []
            for _ in range(n):
                rot = struct.unpack_from('<12f', p, q + 32)
                t = struct.unpack_from('<3f', p, q + 80)
                ry = struct.unpack_from('<f', p, q + 116)[0]
                coll, model, flags = struct.unpack_from('<3I', p, q + 128)
                mem.append({'model': model, 'coll': coll, 't': t, 'ry': ry, 'rot': rot, 'flags': flags})
                q += 144
            self.groups.append({'kind': kind, 'c': c, 'wbox': gb[0:3] + gb[4:7], 'mem': mem})
        for g in self.groups:
            g['key'] = self.group_key(g)
            g['bbox_pc'] = self.group_bbox_pc(g)
            m0 = g['mem'][0]
            g['pos'] = (m0['t'][0], -m0['t'][1], self.rows * 500 - m0['t'][2])
            g['ry_pc'] = wrap(-m0['ry'])

    def coll_bbox(self, off):
        return struct.unpack_from('<3f', self.p5, off) + struct.unpack_from('<3f', self.p5, off + 16)

    def member_id(self, m):
        mod = self.models[m['model']] if m['model'] < len(self.models) else None
        if mod:
            return mod['geo'][:12]
        return 'coll:%d,%d,%d,%d,%d,%d' % tuple(round(v) for v in self.coll_bbox(m['coll']))

    def member_bbox(self, m):
        mod = self.models[m['model']] if m['model'] < len(self.models) else None
        return mod['bbox'] if mod else self.coll_bbox(m['coll'])

    @staticmethod
    def local(m0, w):
        """world point -> member-0 frame (rows of rot are the frame axes)."""
        d = [w[i] - m0['t'][i] for i in range(3)]
        r = m0['rot']
        return [r[4 * j] * d[0] + r[4 * j + 1] * d[1] + r[4 * j + 2] * d[2] for j in range(3)]

    @staticmethod
    def world(m, c):
        r = m['rot']
        return [r[i] * c[0] + r[4 + i] * c[1] + r[8 + i] * c[2] + m['t'][i] for i in range(3)]

    def group_key(self, g):
        m0 = g['mem'][0]
        out = []
        for m in g['mem']:
            rel = self.local(m0, m['t'])
            dry = wrap(m['ry'] - m0['ry'])
            out.append('%s@%d,%d,%d/%d' % (self.member_id(m), round(rel[0] / 10), round(rel[1] / 10),
                                           round(rel[2] / 10), round(dry * 100)))
        return '|'.join(sorted(out))

    def group_bbox_pc(self, g):
        """Group bbox in member 0's model frame, PC axes (x, -y, -z)."""
        m0 = g['mem'][0]
        lo, hi = [1e18] * 3, [-1e18] * 3
        for m in g['mem']:
            b = self.member_bbox(m)
            for cx in (b[0], b[3]):
                for cy in (b[1], b[4]):
                    for cz in (b[2], b[5]):
                        v = self.local(m0, self.world(m, (cx, cy, cz)))
                        v = (v[0], -v[1], -v[2])
                        lo = [min(lo[i], v[i]) for i in range(3)]
                        hi = [max(hi[i], v[i]) for i in range(3)]
        return tuple(lo) + tuple(hi)


# ---------------------------------------------------------------- PC side
_stages = {}


def stage(k):
    if k not in _stages:
        _stages[k] = pc_stage.Stage(k)
    return _stages[k]


def pc_sig(k, a):
    st = stage(k)
    info = st.model_info(a)
    bb = st.model_bbox(a)
    return '%d,%d,%d,%d,%d,%d/v%d/i%d' % (tuple(round(v) for v in bb) + (info['nv'], info['ni']))


def bbox_err(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def bbox_faces(a, b):
    """Number of the 6 bounds that agree within max(10 units, 3% of the larger extent).
    PC remakes often keep 5-6 bounds and extend one side (walkways, roofs), so this is
    more telling than the max error."""
    ext = max(max(a[3] - a[0], a[4] - a[1], a[5] - a[2]), max(b[3] - b[0], b[4] - b[1], b[5] - b[2]))
    tol = max(10.0, 0.03 * ext)
    return sum(1 for x, y in zip(a, b) if abs(x - y) <= tol)


# ---------------------------------------------------------------- matching on shared maps
def match_base(k, tol=2.0):
    """One-to-one PS2 group -> PC placement on a shared map. Returns (pairs, ps2map, stats)."""
    pm = PS2Map(k)
    st = stage(k)
    places = st.opl['places']
    grid = collections.defaultdict(list)
    for j, q in enumerate(places):
        grid[(int(q[0] // 100), int(q[2] // 100))].append(j)
    cands = []
    for gi, g in enumerate(pm.groups):
        X, _, Z = g['pos']
        for gx in (int(X // 100) - 1, int(X // 100), int(X // 100) + 1):
            for gz in (int(Z // 100) - 1, int(Z // 100), int(Z // 100) + 1):
                for j in grid[(gx, gz)]:
                    q = places[j]
                    dist = math.hypot(q[0] - X, q[2] - Z)
                    if dist > tol:
                        continue
                    drot = abs(wrap(q[5] - g['ry_pc']))
                    be = bbox_err(g['bbox_pc'], st.model_bbox(q[9]))
                    cands.append((drot > 0.02, 6 - bbox_faces(g['bbox_pc'], st.model_bbox(q[9])), dist, be, gi, j))
    cands.sort()
    used_g, used_p, pairs = set(), set(), {}
    for rotbad, bebad, dist, be, gi, j in cands:
        if gi in used_g or j in used_p:
            continue
        used_g.add(gi)
        used_p.add(j)
        pairs[gi] = {'place': j, 'model': places[j][9], 'rotbad': rotbad, 'dist': dist, 'bbox_err': be,
                     'extra': []}
    # PC placements left at the same spot as a matched group: the PC split the object
    for rotbad, bebad, dist, be, gi, j in cands:
        if j not in used_p and gi in pairs:
            pairs[gi]['extra'].append(places[j][9])
            used_p.add(j)
    nscen = sum(1 for j, q in enumerate(places) if j not in used_p and q[8] == -1)
    nstruct = sum(1 for j, q in enumerate(places) if j not in used_p and q[8] != -1)
    stats = {'groups': len(pm.groups), 'matched': len(pairs), 'rotbad': sum(1 for p in pairs.values() if p['rotbad']),
             'bbox_exact': sum(1 for p in pairs.values() if p['bbox_err'] <= 5),
             'bbox_5of6': sum(1 for gi, p in pairs.items()
                              if bbox_faces(pm.groups[gi]['bbox_pc'], st.model_bbox(p['model'])) >= 5),
             'pc_places': len(places),
             'pc_used': len(used_p), 'pc_left_scenery': nscen, 'pc_left_struct': nstruct,
             'split': sum(1 for p in pairs.values() if p['extra'])}
    return pairs, pm, stats


def build_table(ks):
    """key -> Counter of (k, primary model, extras tuple, sig)."""
    table = collections.defaultdict(collections.Counter)
    info = {}
    for k in ks:
        pairs, pm, stats = match_base(k)
        info[k] = stats
        for gi, p in pairs.items():
            if p['rotbad']:
                continue
            g = pm.groups[gi]
            table[g['key']][(k, p['model'], tuple(sorted(p['extra'])))] += 1
    return table, info


def write_cache(fn, data):
    """Write a cache file (str: text, bytes: binary) under a temporary name, then move it into place: object
    layouts of several maps built side by side (build_all maps.sdf) may fill the same cache at once, and a reader
    must never see a half-written file. The contents are a function of the key, so when another process got there
    first (and Windows refuses to replace a file that is open), its copy is kept."""
    tmp = '%s.%d.tmp' % (fn, os.getpid())
    with open(tmp, 'w' if isinstance(data, str) else 'wb') as f:
        f.write(data)
    if os.path.exists(fn):      # never replace a copy another process may be reading (its bytes are the same)
        os.remove(tmp)
        return
    try:
        os.replace(tmp, fn)
    except OSError:
        if not os.path.exists(fn):
            raise
        os.remove(tmp)


def read_cache(fn, binary=False):
    """Read a cache file that another process may be moving into place at this moment: on Windows an open in that
    instant fails with PermissionError (seen in a player's cold install: maps.sdf failed on pairs22.json, and the
    rerun passed). Retry for a few seconds before giving up."""
    import time
    for attempt in range(50):
        try:
            with open(fn, 'rb' if binary else 'r') as f:
                return f.read()
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.1)


def read_json_cache(fn):
    return json.loads(read_cache(fn))


def load_table(exclude=()):
    """Cached per-map pairs, so the hold-out runs do not redo the matching."""
    os.makedirs(CACHE, exist_ok=True)
    per = {}
    for k in BASE:
        fn = os.path.join(CACHE, 'pairs%02d.json' % k)
        if not os.path.exists(fn):
            pairs, pm, stats = match_base(k)
            rec = {'stats': stats, 'pairs': []}
            for gi, p in pairs.items():
                g = pm.groups[gi]
                rec['pairs'].append({'g': gi, 'key': g['key'], 'model': p['model'], 'extra': sorted(p['extra']),
                                     'rotbad': p['rotbad'], 'bbox_err': round(p['bbox_err'], 1),
                                     'sig': pc_sig(k, p['model'])})
            write_cache(fn, json.dumps(rec))
        per[k] = read_json_cache(fn)
    table = collections.defaultdict(collections.Counter)
    for k, rec in per.items():
        if k in exclude:
            continue
        for p in rec['pairs']:
            if not p['rotbad']:
                table[p['key']][(k, p['model'], tuple(p['extra']), p['sig'])] += 1
    return table, per


def member_table(table):
    """Single-member groups only: member id -> Counter of (k, model, extras, sig)."""
    mt = collections.defaultdict(collections.Counter)
    for key, c in table.items():
        if '|' not in key:
            mt[key.split('@')[0]].update(c)
    return mt


def predict(table, key):
    """-> (class, best (k, model, extras, sig), share of votes for its sig, n votes)"""
    c = table.get(key)
    if not c:
        return None
    by_sig = collections.Counter()
    for (k, m, ex, sig), n in c.items():
        by_sig[sig] += n
    sig, n = by_sig.most_common(1)[0]
    tot = sum(by_sig.values())
    best = max(((v, kk) for kk, v in c.items() if kk[3] == sig))[1]
    return best, n / tot, tot, len(by_sig)


# ---------------------------------------------------------------- commands
def cmd_p7(k):
    pm = PS2Map(k)
    kinds = collections.Counter(g['kind'] for g in pm.groups)
    n = sum(len(g['mem']) for g in pm.groups)
    empty = sum(1 for g in pm.groups for m in g['mem'] if pm.models[m['model']] is None)
    print('k=%d %s: %d groups, %d instances (%d on empty part-3 slots), %d distinct keys; group kinds %s' % (
        k, NAMES[k], len(pm.groups), n, empty, len(set(g['key'] for g in pm.groups)), kinds.most_common(8)))


def cmd_base(ks):
    tot = collections.Counter()
    for k in ks:
        pairs, pm, s = match_base(k)
        tot.update(s)
        print('k=%2d %-15s groups %4d matched %4d (rot off %3d, bbox exact %4d, 5-6 bounds %4d, PC split %3d) | PC placements %4d used %4d, left: scenery %4d, ACT/POIN %3d' % (
            k, NAMES[k], s['groups'], s['matched'], s['rotbad'], s['bbox_exact'], s['bbox_5of6'], s['split'], s['pc_places'],
            s['pc_used'], s['pc_left_scenery'], s['pc_left_struct']))
    print('total', dict(tot))


def cmd_holdout(ks):
    _, per = load_table()
    T = collections.Counter()
    for k in ks:
        table, _ = load_table(exclude=(k,))
        mt = member_table(table)
        c = collections.Counter()
        for p in per[k]['pairs']:
            if p['rotbad']:
                continue
            c['pairs'] += 1
            pr = predict(table, p['key'])
            if pr is None:
                # member fallback for single-member groups only
                if '|' not in p['key']:
                    pr = predict(mt, p['key'].split('@')[0])
                    if pr:
                        c['member_fallback'] += 1
            if pr is None:
                c['unseen'] += 1
                continue
            best, share, n, nsig = pr
            c['predicted'] += 1
            ok = best[3] == p['sig']
            c['correct'] += ok
            c['bbox_same'] += best[3].split('/')[0] == p['sig'].split('/')[0]
            if share >= 0.8:
                c['confident'] += 1
                c['confident_correct'] += ok
        T.update(c)
        print('k=%2d %-15s pairs %4d predicted %4d (%3.0f%%), correct %4d (%3.0f%% of predicted); confident %4d, correct %4d (%3.0f%%); unseen %d' % (
            k, NAMES[k], c['pairs'], c['predicted'], 100.0 * c['predicted'] / max(1, c['pairs']), c['correct'],
            100.0 * c['correct'] / max(1, c['predicted']), c['confident'], c['confident_correct'],
            100.0 * c['confident_correct'] / max(1, c['confident']), c['unseen']))
    print('all: pairs %d predicted %d correct %d (%.1f%%; same PC bbox %.1f%%); confident %d correct %d (%.1f%%)' % (
        T['pairs'], T['predicted'], T['correct'], 100.0 * T['correct'] / max(1, T['predicted']),
        100.0 * T['bbox_same'] / max(1, T['predicted']),
        T['confident'], T['confident_correct'], 100.0 * T['confident_correct'] / max(1, T['confident'])))


def pair_new(k, table, mt, base_geo):
    """-> list of rows, one per distinct PS2 group key on map k."""
    pm = PS2Map(k)
    by_key = collections.OrderedDict()
    for gi, g in enumerate(pm.groups):
        by_key.setdefault(g['key'], []).append(gi)
    rows_ = []
    for key, gis in by_key.items():
        g = pm.groups[gis[0]]
        mems = [m['model'] for m in g['mem']]
        pr = predict(table, key)
        how = 'group'
        if pr is None and len(g['mem']) == 1:
            pr = predict(mt, key.split('@')[0])
            how = 'member'
        geo_known = all(pm.member_id(m) in base_geo for m in g['mem'])
        row = {'key': key, 'groups': gis, 'n': len(gis), 'members': mems, 'kind': g['kind'],
               'bbox_ps2': [round(v) for v in g['bbox_pc']],
               'nv_ps2': sum((pm.models[m] or {}).get('nv', 0) for m in mems),
               'nt_ps2': sum((pm.models[m] or {}).get('nt', 0) for m in mems),
               'geo_in_base': geo_known}
        if pr:
            best, share, nvotes, nsig = pr
            kk, a, ex, sig = best
            st = stage(kk)
            info = st.model_info(a)
            row.update({'pc_stage': kk, 'pc_model': a, 'pc_extra': list(ex), 'sig': sig, 'share': round(share, 2),
                        'votes': nvotes, 'nsig': nsig, 'how': how,
                        'bbox_pc': [round(v) for v in st.model_bbox(a)],
                        'bbox_err': round(bbox_err(g['bbox_pc'], st.model_bbox(a)), 1),
                        'bbox_faces': bbox_faces(g['bbox_pc'], st.model_bbox(a)),
                        'nv_pc': info['nv'], 'ni_pc': info['ni'], 'pc_tex': info['tex'],
                        'alts': sorted({(x[0], x[1]) for x in (table.get(key) or mt.get(key.split('@')[0]) or {})})[:12]})
            row['class'] = 'confident' if share >= 0.8 and how == 'group' else 'likely' if share >= 0.5 else 'ambiguous'
        elif g['kind'] & 0x80000000:
            row['class'] = 'template'
        else:
            row['class'] = 'none-geometry-known' if geo_known else 'none-unique'
        rows_.append(row)
    return pm, rows_


def closest_pc(row, sig_index):
    """For an unpaired group: the PC model (any stage) with the nearest bbox."""
    bb = row['bbox_ps2']
    best = None
    for (k, a), b in sig_index.items():
        e = bbox_err(bb, b)
        if best is None or e < best[0]:
            best = (e, k, a)
    return best


def cmd_new(ks):
    table, per = load_table()
    mt = member_table(table)
    base_geo = set()
    for k in BASE:
        pm = PS2Map(k)
        for g in pm.groups:
            for m in g['mem']:
                base_geo.add(pm.member_id(m))
    sig_index = {}
    for k in BASE:
        st = stage(k)
        for a in range(len(st.opl['models'])):
            sig_index[(k, a)] = st.model_bbox(a)
    os.makedirs(OUT, exist_ok=True)
    summary = {}
    for k in ks:
        pm, rws = pair_new(k, table, mt, base_geo)
        for r in rws:
            if 'pc_model' not in r:
                c = closest_pc(r, sig_index)
                r['closest'] = {'stage': c[1], 'model': c[2], 'bbox_err': round(c[0], 1)}
        cls = collections.Counter()
        cls_i = collections.Counter()
        for r in rws:
            cls[r['class']] += 1
            cls_i[r['class']] += r['n']
        donors = collections.Counter()
        for r in rws:
            if 'pc_model' in r:
                donors[r['pc_stage']] += r['n']
        # unique PS2 models: members of groups with no pairing
        unpaired_models = sorted({m for r in rws if 'pc_model' not in r for m in r['members']})
        uniq = sorted({m for r in rws if r['class'] == 'none-unique' for m in r['members']
                       if pm.models[m] and pm.models[m]['geo'][:12] not in base_geo})
        summary[k] = {'name': NAMES[k], 'keys': len(rws), 'instances': sum(r['n'] for r in rws),
                      'classes_keys': dict(cls), 'classes_instances': dict(cls_i),
                      'donors_by_instances': donors.most_common(6), 'unpaired_models': unpaired_models,
                      'unique_geometry_models': uniq}
        fn = os.path.join(OUT, 'pairing_%02d.tsv' % k)
        with open(fn, 'w', newline='\n') as f:
            f.write('# PS2 map %d (%s) -> PC model pairing. One row per distinct PS2 group (same members, same offsets).\n' % (k, NAMES[k]))
            f.write('# class: confident = >=80% of base-map votes give one PC asset; likely = >=50%; ambiguous; '
                    'none-geometry-known = geometry exists on a base map but that group was never paired; none-unique = new geometry; '
                    'template = kind 0x80000000 object at the map origin (PC: origin-placed Opl2 models, copied by stage_layout.py).\n')
            f.write('ps2_members\tinstances\tkind\tclass\tpc_stage\tpc_model\tpc_extra\tvotes\tshare\thow\t'
                    'bbox_ps2(pc axes)\tbbox_pc\tbbox_err\tbounds_agree/6\tverts_ps2\ttris_ps2\tverts_pc\tidx_pc\tpc_textures\tclosest_if_none\talternatives\n')
            for r in sorted(rws, key=lambda r: (r['class'], -r['n'])):
                f.write('\t'.join(str(x) for x in (
                    ','.join(map(str, r['members'])), r['n'], r['kind'], r['class'],
                    r.get('pc_stage', ''), r.get('pc_model', ''), ','.join(map(str, r.get('pc_extra', []))),
                    r.get('votes', ''), r.get('share', ''), r.get('how', ''),
                    ','.join(map(str, r['bbox_ps2'])), ','.join(map(str, r.get('bbox_pc', []))), r.get('bbox_err', ''), r.get('bbox_faces', ''),
                    r['nv_ps2'], r['nt_ps2'], r.get('nv_pc', ''), r.get('ni_pc', ''),
                    ','.join(map(str, r.get('pc_tex', []))),
                    ('S%02d#%d err %.0f' % (r['closest']['stage'], r['closest']['model'], r['closest']['bbox_err']))
                    if 'closest' in r else '',
                    ' '.join('S%02d#%d' % a for a in r.get('alts', [])))) + '\n')
        with open(os.path.join(CACHE, 'new%02d.json' % k), 'w') as f:
            json.dump(rws, f)
        s = summary[k]
        print('k=%d %-10s keys %3d instances %4d | by keys %s | by instances %s | donors %s | unpaired PS2 models %d, new geometry %d %s' % (
            k, NAMES[k], s['keys'], s['instances'], s['classes_keys'], s['classes_instances'],
            s['donors_by_instances'], len(unpaired_models), len(uniq), uniq))
    with open(os.path.join(OUT, 'pairing_summary.json'), 'w', newline='\n') as f:
        json.dump(summary, f, indent=1)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    ks = [int(x) for x in a[1:] if not x.startswith('--')]
    if a[0] == 'p7':
        for k in ks or (1, 7) + NEW:
            cmd_p7(k)
    elif a[0] == 'base':
        cmd_base(ks or BASE)
    elif a[0] == 'holdout':
        cmd_holdout(ks or BASE)
    elif a[0] == 'new':
        cmd_new(ks or NEW)
    elif a[0] == 'layout':
        import stage_layout
        stage_layout.main(a[1:])


if __name__ == '__main__':
    main()
