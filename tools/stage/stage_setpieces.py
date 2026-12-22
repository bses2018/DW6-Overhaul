"""Set pieces of the PS2-only maps as stock show / hide gimmicks: Ru Xu Kou (PS2 map 26 -> PC S27), the boats and
the rockslide (docs/re/ps2_maps.md section 21); Jie Ting (PS2 map 27 -> PC S28), the rockslides and the cavalry
blockade (section 25).

Static, standard library only. Run with `python -I`.

    python -I stage_setpieces.py ps2act [K ...]          decode the PS2 Act table (stage file 1032+K part 11,
                                                         ELF 0x187010) of PS2 maps K (default 26 27)
    python -I stage_setpieces.py validate [K] [--dir D]  check the built S##-Opl2 / packs and S##-Act.bin of map K
                                                         (default 26, ps2_KK/ or D)

stage_layout.build() calls apply_placed() after plan() and apply_props() after ps2_props.convert_map() (which
converts extra_groups() last) for the maps in SETPIECES.

The PS2 side [high]: the Act table is data, part 11 of the stage file (1032 + k), relocated by ELF 0x187010 and
run by 0x2db5b0 -> 0x184d30: per Act a list of {objects, record}; an object is a part-7 group (its header offset),
a record is {u8 group kind, u8 precondition (table 0x373570 against the object's flags), u16 n, n x {u16 fn, u16 a,
u16 b}} and fn indexes the handler table 0x3734f0. On Ru Xu Kou:

    Acts 0-5    the three rockslide emitters, groups 1349 / 1348 / 1347 (kind 0x8000000C, one boulder template,
                model 119, no collision): odd Act = fn 0x1a start (0x18bdb0: a boulder drops 850 / 150 units above
                the emitter and rolls with sound 13, then the next one 90 frames after it stops), even Act = fn 0x1b
                stop (0x18bd10)
    Acts 6 / 7  group 1353 (kind 0x8000000B, the moving copy of the docks ship): reset / sail away
    Acts 8 / 9  group 1351 (kind 0x1F, the docks ship): fn 0 show / fn 1 hide
    Acts 10/11  group 1354 (kind 0x8000001A, the moving copy of the landing ship): reset / sail in (0x18e660: an
                active copy slides 8,600 units into place over 344 frames)
    Acts 12/13  group 1352 (kind 0x20, the landing ship): show / hide

PC [high on the engine, untested in game]: kind 0x48 (72xx, FUN_004c34a0 registers group % 100 into mgr+0x44
without a bound check, mgr+0x40 = the 72xx object count; FUN_004cb390: b3 0 shows (+0x160 = 0, state 0 -> 1),
b3 1 hides (+0x160 = 3, state 1 -> 0); the loader starts an object hidden when its type row +0x3C is not 0 or 2).
The moving ships and the rolling boulders have no PC counterpart (that would be new DLL code), so:

    7200  the docks ship (PS2 1351, PC model of S06 #114, type 190: drawn at load)
    7201  the landing ship (PS2 1352, the same model and type)
    7202  rockslide site of Acts 0/1 (PS2 1349), 7203 site 2/3 (1348), 7204 site 4/5 (1347): one H/L mesh each,
          boulders (PS2 model 119, converted) strewn down the slope below the emitter, no collision, type 206
          (S14's 72xx rock pile type: row +0x3C = 1, hidden at load)

The Act table (stage_logic.ACT_TABLES[26]) shows / hides them; Acts 7 and 11 are left out (nothing moves on PC),
so ps2_to_pc.fix_act_waits keeps ev34 on ev33 ("set sail" + 45 s).

Jie Ting (PS2 map 27, scenarios PS2 57 / 58 -> PC 58 / 59; gimmick record k performs Act k):

    Acts 0 / 1  global ops (precondition 0x12 / 0x11, switch 0x184e50): the summit fire. Not built.
    Acts 2-7    nine rock emitters (kind 0x8000000C, boulder template model 129), three per Act: even = fn 0x1b
                stop, odd = fn 0x1a start. Acts 2/3: groups 1397, 1400, 1401; 4/5: 1395, 1396, 1402; 6/7: 1394,
                1398, 1399.
    Act 8       show the nine kind-0x19 groups 1318-1326 (set A, members 125 / 126 / 127) and hide the nine kind-0x19
                groups 1461-1469 (set B, member 138, the same 2,000-unit tiles); Act 9 the reverse. PS2 58 ev25
                performs Act 9 with "The Wei Forces have set up a cavalry blockade!", so B is the blockade.

    A 0x48 Act toggles one object, so each rock site of an Act is one 72xx mesh holding the boulders of its three
    emitters: 7200 (Acts 2/3), 7201 (4/5), 7202 (6/7), placed on emitters 1400 / 1402 / 1394 (ry 0), type 206,
    hidden at load. The swap is the stock 77xx variant
    switch (kind 0x4D, FUN_004cb670 / FUN_004c3c80: one perform (instance, tag) sets every 77xx object of the instance
    once, +0x160 = 0 where its type row +0x60 == tag + 1, else 3): A and B on group 7700, A keeps its types (drawn at
    load, +0x60 0), B gets type 218 (the stock 77xx variant-2 type: +0x3C 1 hidden at load, +0x60 2). Act 9 =
    {9, 0x4D, 0, 1}. The switch is one-shot, so Act 8 (ev0 in both scenarios: A shown, B hidden, which is the load
    state) is left out.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairing as PR  # noqa: E402
import pc_stage  # noqa: E402
import ps2_props as PP  # noqa: E402

G = PP.G
TYPE_ROCK = 206          # S14 7200 (Han Zhong's rockslide pile): row +0x3C = 1, role 0, +0x58 0
TYPE_SHIP = 190          # the converted ship model (S06 #114): row +0x3C = 0
TYPE_VARIANT2 = 218      # stock 77xx variant type (S02-S15 7700 / 7701): row +0x3C = 1, +0x60 = 2 (shown by tag 1)
GROUP_SWAP = 7700        # 77xx instance 0 (FUN_004c34a0 appends every 77xx object to mgr+0x90; mgr+0x88 counts them)
SWAP_TAG = 1             # FUN_004cb670 tag: shows the parts whose type row +0x60 == 2, hides every other part

SETPIECES = {
    26: {
        'name': 'Ru Xu Kou',
        # PS2 group index -> 72xx placement group (instance = group % 100)
        'ships': {1351: 7200, 1352: 7201},
        # (PS2 rock template group, 72xx group): Acts 0/1, 2/3, 4/5 in the PS2 part-11 table
        'rocks': ((1349, 7202), (1348, 7203), (1347, 7204)),
        'rock_acts': ((0, 1), (2, 3), (4, 5)),     # (hide, show) per site
        'rock_kind': 0x8000000C,
        'rock_model': 119,
    },
    27: {
        'name': 'Jie Ting',
        'ships': {},
        # ((PS2 rock template groups of one Act), 72xx group): one mesh per Act, placed on the first emitter
        # (each mesh sits on an ry-0 emitter, so the copies of the other two do not depend on the rotation sense)
        'rocks': (((1400, 1397, 1401), 7200), ((1402, 1395, 1396), 7201), ((1394, 1398, 1399), 7202)),
        'rock_acts': ((2, 3), (4, 5), (6, 7)),
        'rock_kind': 0x8000000C,
        'rock_model': 129,
        # the boulders start along the PS2 push R(ry) (0, 0, -v) (PC (sin ry, cos ry)) before they follow the slope
        'push': True,
        # 77xx variant switch (Act 9): A shown at load and hidden by the switch, B hidden at load and shown by it
        'swap_shown': tuple(range(1318, 1327)),
        'swap_hidden': tuple(range(1461, 1470)),
        'swap_kind': 0x19,
        'swap_act': 9,
        # set A members whose collision is dropped (ps2_maps.md 26.2): 125, the low bundle line (drawn 21-108 above
        # the valley floor, median 62), has a box collision with vertical sides to 92 that walls off walking and
        # riding units (22.9 F4); 126, the straw strip (alpha fringe, to 124), has a 0-100 mound typed 103, a slide
        # floor (row +0x30 1, 20.3). The user read them as sand patches a horse cannot cross. 127 has none.
        'swap_shown_nocoll': (125, 126),
    },
}


def _emitters(gi):
    return gi if isinstance(gi, tuple) else (gi,)

# Boulders per site, along the steepest-descent path from the emitter: (distance along the path, lateral offset,
# scale, yaw, tilt). Deterministic; the last ones are dropped where the path is shorter.
BOULDERS = ((0, 0, 1.6, 0.0, 0.0), (220, 230, 1.2, 0.7, 0.4), (430, -250, 1.9, 1.4, -0.3),
            (650, 120, 1.0, 2.1, 0.2), (900, -320, 1.4, 2.8, 0.5), (1150, 260, 1.7, 3.5, -0.4),
            (1450, -140, 1.1, 4.2, 0.3), (1750, 300, 1.5, 4.9, -0.2), (2100, -230, 1.3, 5.6, 0.4),
            (2500, 110, 1.8, 0.4, -0.5))
PATH_STEP = 100.0
PATH_MAX = 2600.0
FLAT = 0.03              # stop the descent where the slope is gentler than this
EMBED = 0.25             # share of a boulder's height sunk into the ground
PUSH_MAX = 800.0         # 'push' maps: follow the PS2 push at most this far,
PUSH_DROP = 150.0        # until the ground is this far below the emitter's,
PUSH_RISE = 30.0         # and never onto ground this far above it


# ---------------------------------------------------------------- PS2 part 11 (the Act table)
def ps2_acts(k):
    """-> [[(group offsets in part 7, record bytes)] per Act] of PS2 map k (ELF 0x187010's layout)."""
    import ps2fmt
    d = ps2fmt.load(1032 + k)
    o, s = ps2fmt.parse_ofs(d)[11]
    b = d[o:o + s]
    a1 = struct.unpack_from('<i', b, 0)[0] * 4
    n = struct.unpack_from('<I', b, a1)[0]
    acts = []
    for i in range(n):
        off, cnt = struct.unpack_from('<II', b, a1 + 4 + 8 * i)
        ents = []
        for j in range(cnt):
            ol, ro = struct.unpack_from('<II', b, a1 + off + 8 * j)
            objs = []
            q = a1 + ol if ol else None
            while q is not None:
                v = struct.unpack_from('<I', b, q)[0]
                if v in (0x80000000, 0xFFFFFFFF):
                    break
                objs.append(v)
                q += 4
            nrec = struct.unpack_from('<H', b, a1 + ro + 2)[0]
            ents.append((objs, b[a1 + ro:a1 + ro + 4 + 6 * nrec]))
        acts.append(ents)
    return acts


def group_offsets(k):
    """part-7 byte offset of each group header -> group index (pairing.PS2Map's walk)."""
    import ps2fmt
    d = ps2fmt.load(1032 + k)
    o7, s7 = ps2fmt.parse_ofs(d)[7]
    p = d[o7:o7 + s7]
    q, gi, out = 0, 0, {}
    while q + 48 <= s7:
        n = struct.unpack_from('<I', p, q + 32)[0]
        if n == 0 or n > 64:
            break
        out[q] = gi
        q += 48 + 144 * n
        gi += 1
    return out


def cmd_ps2act(ks):
    for k in ks:
        pm = PR.PS2Map(k)
        go = group_offsets(k)
        acts = ps2_acts(k)
        print('PS2 map %d (%s): %d Acts' % (k, PR.NAMES[k], len(acts)))
        for i, ents in enumerate(acts):
            for objs, rec in ents:
                kind, cond, n = rec[0], rec[1], struct.unpack_from('<H', rec, 2)[0]
                steps = [struct.unpack_from('<3H', rec, 4 + 6 * j) for j in range(n)]
                gs = [go.get(v) for v in objs]
                desc = ', '.join('g%s kind %#x at (%d, %d)' % (g, pm.groups[g]['kind'], pm.groups[g]['pos'][0],
                                                              pm.groups[g]['pos'][2]) if g is not None else hex(v)
                                 for g, v in zip(gs, objs))
                print('  Act %2d: rec kind %#04x cond %#04x fn %s  objects: %s' % (
                    i, kind, cond, ' '.join('%#x(%d,%d)' % s for s in steps), desc or 'none (global)'))


# ---------------------------------------------------------------- layout hooks (stage_layout.build)
def extra_groups(k, pm):
    """[(key, [group])] for ps2_props.convert_map(extra=...): one entry per rock template group (plan() skips the
    PS2 high-bit template kinds)."""
    spec = SETPIECES[k]
    out = []
    for site, _grp in spec['rocks']:
        for gi in _emitters(site):
            g = pm.groups[gi]
            if g['kind'] != spec['rock_kind'] or [m['model'] for m in g['mem']] != [spec['rock_model']]:
                raise SystemExit('stage_setpieces: map %d group %d is not the rock template (kind %#x, members %s)' % (
                    k, gi, g['kind'], [m['model'] for m in g['mem']]))
        gi = _emitters(site)[0]    # a site is converted (and placed) once, on its first emitter
        out.append(('setpiece-rock-%d' % gi, [gi]))
    return out


def apply_placed(k, pm, placed):
    """Give the two static ships their 72xx groups. -> placed (changed in place)."""
    spec = SETPIECES[k]
    for gi, grp in spec.get('ships', {}).items():
        hit = [p for p in placed if p['g'] == gi]
        if len(hit) != 1 or hit[0]['grp'] != -1:
            raise SystemExit('stage_setpieces: map %d: ship group %d placed %d times (groups %s)' % (
                k, gi, len(hit), [p['grp'] for p in hit]))
        hit[0]['grp'] = grp
    return placed


def _rot(yaw, tilt):
    """Ry(yaw) x Rx(tilt) as rows (column vectors: v' = M v)."""
    cy, sy, cx, sx = math.cos(yaw), math.sin(yaw), math.cos(tilt), math.sin(tilt)
    ry = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rx = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    return tuple(tuple(sum(ry[i][q] * rx[q][j] for q in range(3)) for j in range(3)) for i in range(3))


def _mul(m, v):
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3))


def descent(gf, x, z, push=None):
    """Steepest-descent path over the ground from (x, z): [(x, z, distance)], PATH_STEP apart. push: an (x, z) unit
    direction followed first (the PS2 emitter's push), up to PUSH_MAX, until the ground is PUSH_DROP below the start,
    and never onto ground PUSH_RISE above it."""
    out = [(x, z, 0.0)]
    d = 0.0
    e = 50.0
    if push is not None:
        y0 = gf(x, z)
        while d + PATH_STEP <= PUSH_MAX and gf(x, z) > y0 - PUSH_DROP:
            nx, nz = x + PATH_STEP * push[0], z + PATH_STEP * push[1]
            if gf(nx, nz) > y0 + PUSH_RISE:
                break
            x, z = nx, nz
            d += PATH_STEP
            out.append((x, z, d))
    while d < PATH_MAX:
        gx = (gf(x + e, z) - gf(x - e, z)) / (2 * e)
        gz = (gf(x, z + e) - gf(x, z - e)) / (2 * e)
        g = math.hypot(gx, gz)
        if g < FLAT:
            break
        x, z = x - PATH_STEP * gx / g, z - PATH_STEP * gz / g
        d += PATH_STEP
        out.append((x, z, d))
    return out


def boulder_frames(gf, pos, ry, height, start=None, push=None):
    """-> [(rotation, scale, model-space offset)] for one site placed at pos with yaw ry: BOULDERS along descent()
    from start (default pos; another emitter of the same site). The engine places model point (lx, lz) at
    pos + (lx c + lz s, -lx s + lz c) (stage_layout.plan's rail pieces)."""
    c, s_ = math.cos(ry), math.sin(ry)
    start = start or pos
    path = descent(gf, start[0], start[2], push)
    out = []
    for dist, lat, s, yaw, tilt in BOULDERS:
        if dist > path[-1][2]:
            break
        i = min(range(len(path)), key=lambda j: abs(path[j][2] - dist))
        x, z, _ = path[i]
        a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz) or 1.0
        x, z = x - lat * dz / L, z + lat * dx / L          # lateral offset, perpendicular to the path
        y = gf(x, z) + (0.5 - EMBED) * height * s
        dx, dz = x - pos[0], z - pos[2]
        out.append((_rot(yaw, tilt), s, (dx * c - dz * s_, y - pos[1], dx * s_ + dz * c)))
    return out


def merge_copies(blob, frames, centre):
    """One converted H G1M (ps2_props.build_stage layout) -> one G1M holding a copy per frame (rotation and scale
    about `centre`, then the offset). Materials and the per-copy strips (one submesh each) are kept."""
    buffers, mats, lights, coll, joint, mm = PP.extract_stage(G.parse(blob))
    assert not coll, 'not a converted H mesh'
    out = []
    for b in buffers:
        verts, idx, parts = [], [], []
        for rot, s, off in frames:
            bv, bi = len(verts), len(idx)
            for v in b['verts']:
                p = _mul(rot, [v[0][q] - centre[q] for q in range(3)])
                n = _mul(rot, v[1])
                verts.append((tuple(PP.f32(p[q] * s + off[q]) for q in range(3)), tuple(PP.f32(c) for c in n), v[2], v[3]))
            idx += [x + bv for x in b['idx']]
            for vstart, vcount, istart, icount, mat, light in b['parts']:
                parts.append((vstart + bv, vcount, istart + bi, icount, mat, 0))
        out.append({'verts': verts, 'idx': idx, 'alpha': b['alpha'], 'parts': parts})
    return PP.build_stage(out, mats, [PP.H_LIGHT])


def apply_props(k, pm, props, stats, ground=None):
    """Replace each converted rock template prop by its site's boulder mesh (type 206, no collision, its 72xx
    group). ground: f(x, z) for the descent paths (default stage_layout.ground_sampler: the built terrain; the
    objects-only layout passes a flat stand-in). -> props."""
    import stage_layout
    spec = SETPIECES[k]
    gf = ground or stage_layout.ground_sampler(k)
    if gf is None:
        raise SystemExit('stage_setpieces: map %d: the rockslide paths need the built terrain '
                         '(extracted/port/stage/sdf/stage%02d.sdf, sdf_compile.py); build it first' % (k, k + 1))
    sites = {_emitters(site)[0]: (_emitters(site), grp) for site, grp in spec['rocks']}
    n = 0
    for pr in props:
        if not pr.key.startswith('setpiece-rock-'):
            continue
        (gi,) = pr.gis
        if len(pr.parts) != 1 or pr.parts[0]['H'] is None or pr.parts[0]['C'] is not None:
            raise SystemExit('stage_setpieces: map %d rock %d: expected one H-only part' % (k, gi))
        part = pr.parts[0]
        raw = [w[0] for b in PP.extract_stage(G.parse(part['H']))[0] for w in b['verts']]
        bb = PP.fbox(raw)
        centre = [(bb[q] + bb[3 + q]) / 2 for q in range(3)]
        g = pm.groups[gi]
        emitters, grp = sites[gi]
        frames = []
        for ei in emitters:
            e = pm.groups[ei]
            push = (math.sin(e['ry_pc']), math.cos(e['ry_pc'])) if spec.get('push') else None
            frames += boulder_frames(gf, g['pos'], g['ry_pc'], bb[4] - bb[1],
                                     start=e['pos'] if ei != gi else None, push=push)
        h = merge_copies(part['H'], frames, centre)
        pts = [v[0] for b in PP.extract_stage(G.parse(h))[0] for v in b['verts']]
        pr.parts = [dict(part, H=h, L=h, C=None, colk=None, coll='none', type=TYPE_ROCK, type_how='setpiece',
                         type_share=1.0)]
        pr.bbox = PP.fbox(pts)
        pr.group = grp
        if len(emitters) == 1:
            pr.notes.append('set piece %d (stage_setpieces.py, ps2_maps.md 21): %d boulders of PS2 model %d down the '
                            'slope below rockslide emitter group %d; type %d, no collision'
                            % (pr.group, len(frames), spec['rock_model'], gi, TYPE_ROCK))
        else:
            pr.notes.append('set piece %d (stage_setpieces.py, ps2_maps.md 25): %d boulders of PS2 model %d down the '
                            'slopes below rockslide emitter groups %s (one Act); type %d, no collision'
                            % (pr.group, len(frames), spec['rock_model'], '/'.join(map(str, emitters)), TYPE_ROCK))
        stats.setdefault('setpieces', []).append((gi, pr.group, len(frames)))
        n += 1
    if n != len(spec['rocks']):
        raise SystemExit('stage_setpieces: map %d: %d rock props converted, expected %d' % (k, n, len(spec['rocks'])))
    if 'swap_shown' in spec:
        apply_swap(k, pm, props, stats)
    return props


def apply_swap(k, pm, props, stats):
    """The 77xx variant switch (Jie Ting's cavalry blockade): every placement of the two converted kind-0x19 props on
    GROUP_SWAP; the shown set keeps its types (drawn at load, +0x60 0: hidden by the switch), every part of the hidden
    set gets TYPE_VARIANT2 (hidden at load, shown by tag SWAP_TAG)."""
    spec = SETPIECES[k]
    for want, hide in ((spec['swap_shown'], False), (spec['swap_hidden'], True)):
        if any(pm.groups[gi]['kind'] != spec['swap_kind'] for gi in want):
            raise SystemExit('stage_setpieces: map %d swap groups %s: not all kind %#x' % (k, want, spec['swap_kind']))
        hit = [pr for pr in props if set(pr.gis) & set(want)]
        if len(hit) != 1 or sorted(hit[0].gis) != sorted(want):
            raise SystemExit('stage_setpieces: map %d swap groups %s: converted as %s' % (
                k, want, [sorted(pr.gis) for pr in hit]))
        pr = hit[0]
        pr.group = GROUP_SWAP
        dropped = []
        if not hide:
            for part in pr.parts:
                if part['member'] in spec.get('swap_shown_nocoll', ()) and part['C'] is not None:
                    part['C'] = part['colk'] = None
                    part['coll'] += '>none'
                    dropped.append(part['member'])
            if dropped:
                stats['setpiece_coll_dropped'] = dropped
        if hide:
            for part in pr.parts:
                part['type'] = TYPE_VARIANT2
                part['type_how'] += '>setpiece-77xx'
        pr.notes.append('set piece %d (stage_setpieces.py, ps2_maps.md 25): 77xx variant switch, %s at load, %s by '
                        'Act %d (0x4D tag %d)%s%s' % (
                            GROUP_SWAP, 'hidden' if hide else 'shown', 'shown' if hide else 'hidden',
                            spec['swap_act'], SWAP_TAG, '; type %d' % TYPE_VARIANT2 if hide else '',
                            '; collision of members %s dropped (ps2_maps.md 26.2)' % '/'.join(map(str, dropped))
                            if dropped else ''))
        stats.setdefault('setpieces', []).append((pr.gis[0], GROUP_SWAP, len(pr.gis)))


# ---------------------------------------------------------------- validation of the built files
def _row(s5, t, off):
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0] + 4
    return struct.unpack_from('<i', s5, o + 100 * t + off)[0]


def validate(k, d=None, act=None):
    import stage_logic
    spec = SETPIECES[k]
    nn = k + 1
    d = d or os.path.join(PR.OUT, 'ps2_%02d' % k)
    rd = lambda s: open(os.path.join(d, 'S%02d-%s' % (nn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    s5 = opl['sec5']
    act = act if act is not None else stage_logic.ACT_TABLES[k]
    res = []

    def check(cond, what):
        res.append((bool(cond), what))

    g72, g77 = {}, []
    other = []
    for j, q in enumerate(opl['places']):
        parts = pc_stage.sec3_record(opl['sec3'][q[9]])[2]
        if 7200 <= q[8] < 7300:
            g72.setdefault(q[8], []).append((j, q, parts))
        elif 7700 <= q[8] < 7800 and 'swap_shown' in spec:
            g77.append((j, q, parts))
        elif 6400 <= q[8] < 7800 and q[8] // 100 not in (71,):
            other.append(q[8])
    want = sorted(list(spec['ships'].values()) + [g for _, g in spec['rocks']])
    check(sorted(g72) == want and all(len(v) == 1 for v in g72.values()),
          '72xx placements: one each in %s: %s' % (want, {g: len(v) for g, v in sorted(g72.items())}))
    check(want == list(range(7200, 7200 + len(want))), 'instances contiguous from 0 (mgr+0x44 has no bound check)')
    nparts = sum(len(v[0][2]) for v in g72.values())
    check(nparts == len(want), 'one part per 72xx placement (mgr+0x40 = %d objects, one per instance)' % nparts)
    check(not other, 'no other 64xx-77xx gimmick groups besides 71xx%s: %s' % (
        ', 72xx and 7700' if 'swap_shown' in spec else '', sorted(set(other))))
    types = {}
    for g, ((j, q, parts),) in sorted(g72.items()):
        h, m, l_, c, t = pc_stage.sec4_lods(opl['sec4'][parts[0][0]])
        types[g] = (t, h >= 0, c >= 0)
    ships = [types.get(g) for g in spec['ships'].values()]
    rocks = [types.get(g) for _, g in spec['rocks']]
    check(all(t == (TYPE_SHIP, True, True) for t in ships), 'ships: type %d with H and C: %s' % (TYPE_SHIP, ships))
    check(all(t == (TYPE_ROCK, True, False) for t in rocks), 'rocks: type %d, H, no C: %s' % (TYPE_ROCK, rocks))
    for t, vis in ((TYPE_SHIP, 0), (TYPE_ROCK, 1)) if spec['ships'] else ((TYPE_ROCK, 1),):
        row = (_row(s5, t, 0x34), _row(s5, t, 0x58), _row(s5, t, 0x3C))
        check(row[0] == 0 and row[1] == 0 and row[2] == vis,
              'type %d row: role %d (not 6, the 64xx HP role), +0x58 %d (not a 64xx slot 18-20), +0x3C %d (%s at '
              'load, loader 0x493DCE)' % (
                  t, row[0], row[1], row[2], 'drawn' if vis == 0 else 'hidden'))
        check(t not in range(3, 12), 'type %d is not one of FUN_004c34a0\'s special types 3-11' % t)
    # the ships sit on the PS2 static ships, the rocks on their (first) emitter
    pm = PR.PS2Map(k)
    for gi, g in list(spec['ships'].items()) + [(_emitters(gi)[0], g) for gi, g in spec['rocks']]:
        q = g72[g][0][1] if g in g72 else (1e9, 0, 1e9)
        p = pm.groups[gi]['pos']
        check(math.hypot(q[0] - p[0], q[2] - p[2]) < 1.0, 'group %d placed on PS2 group %d (%d, %d)' % (g, gi, p[0], p[2]))
    recs = [act[i:i + 4] for i in range(0, len(act), 4)]
    ids = [r[0] for r in recs]
    check(len(ids) == len(set(ids)), 'Act ids unique (FUN_004cf3c0 performs the first match only): %s' % ids)
    by = {r[0]: (r[1], r[2], r[3]) for r in recs}
    inst = {g: g - 7200 for g in want}
    life = []
    for (gi, g), (a_hide, a_show) in zip(spec['rocks'], spec['rock_acts']):
        life += [(a_show, (0x48, inst[g], 0)), (a_hide, (0x48, inst[g], 1))]
    if k == 26:
        # Act 11 absent (ev34 keeps waiting on ev33)
        check(all(r[1] == 0x48 and r[2] < len(want) and r[3] in (0, 1) for r in recs),
              'every Act is 0x48 on an instance < %d with b3 0 (show) or 1 (hide)' % len(want))
        check(11 not in ids and 7 not in ids, 'Acts 7 and 11 (the PS2 ship movements) are absent')
        ship_d, ship_l = inst[spec['ships'][1351]], inst[spec['ships'][1352]]
        life += [(6, (0x48, ship_d, 0)), (8, (0x48, ship_d, 0)), (9, (0x48, ship_d, 1)), (10, (0x48, ship_l, 0)),
                 (12, (0x48, ship_l, 0)), (13, (0x48, ship_l, 1))]
    if 'swap_shown' in spec:
        life.append((spec['swap_act'], (0x4D, GROUP_SWAP % 100, SWAP_TAG)))
        check(all(r[1] in (0x48, 0x4D) for r in recs) and
              all(r[2] < len(want) and r[3] in (0, 1) for r in recs if r[1] == 0x48),
              'every Act is 0x48 on an instance < %d with b3 0 / 1, or 0x4D' % len(want))
        check([r[0] for r in recs if r[1] == 0x4D] == [spec['swap_act']],
              'one 0x4D Act only (the 77xx switch is one-shot: state 0 -> 1 -> 2): %s' % [r.hex() for r in recs if r[1] == 0x4D])
        check(not set(ids) & {0, 1, spec['swap_act'] - 1},
              'Acts 0 / 1 (PS2 global ops) and %d (A shown / B hidden = the load state; would spend the one-shot) are '
              'absent' % (spec['swap_act'] - 1))
        # 77xx: FUN_004c1150 counts every object of group / 100 == 0x4D into mgr+0x88 unconditionally, FUN_004c34a0
        # appends only the objects that pass its screens, and FUN_004cb670 reads every entry's object (no null
        # check), so every 77xx part must pass: type not 3-11, row +0x34 != 6, +0x58 not in the screened set
        screened = {8, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x29, 0x2A} | set(range(0x12, 0x25))
        bad77, shown, hidden = [], collections.Counter(), collections.Counter()
        pos = {gi: pm.groups[gi]['pos'] for gi in spec['swap_shown'] + spec['swap_hidden']}
        on = collections.Counter()
        for j, q, parts in g77:
            is_b = any(pc_stage.sec4_lods(opl['sec4'][part])[4] == TYPE_VARIANT2 for part, *_r in parts)
            sel = spec['swap_hidden'] if is_b else spec['swap_shown']
            near = [gi for gi in sel if math.hypot(q[0] - pos[gi][0], q[2] - pos[gi][2]) < 1.0]
            for part, *_r in parts:
                h, m, l_, c, t = pc_stage.sec4_lods(opl['sec4'][part])
                ok_t = t not in range(3, 12) and _row(s5, t, 0x34) != 6 and _row(s5, t, 0x58) not in screened
                if not ok_t:
                    bad77.append((j, t))
                vis = _row(s5, t, 0x3C)
                v60 = _row(s5, t, 0x60)
                key = (t, vis, v60, c >= 0)
                (hidden if t == TYPE_VARIANT2 else shown)[key] += 1
            on[('hidden' if is_b else 'shown') if len(near) == 1 else 'off'] += 1
        check(all(q[8] == GROUP_SWAP for _, q, _p in g77), '77xx placements all on %d' % GROUP_SWAP)
        check(on == {'shown': len(spec['swap_shown']), 'hidden': len(spec['swap_hidden'])},
              '77xx placements: one on each PS2 kind-0x19 group of its set (B = the type-%d parts): %s' % (
                  TYPE_VARIANT2, dict(on)))
        check(not bad77, 'every 77xx part passes FUN_004c34a0\'s screens (else a null entry at mgr+0x90): %s' % bad77)
        check(all(vis in (0, 2) and v60 != SWAP_TAG + 1 for (t, vis, v60, c) in shown),
              'set A parts drawn at load (+0x3C 0 / 2) and hidden by tag %d (+0x60 != %d): %s' % (
                  SWAP_TAG, SWAP_TAG + 1, dict(shown)))
        check(hidden and all(vis == 1 and v60 == SWAP_TAG + 1 and c for (t, vis, v60, c) in hidden),
              'set B parts type %d: hidden at load (+0x3C 1), shown by tag %d (+0x60 %d), with C: %s' % (
                  TYPE_VARIANT2, SWAP_TAG, SWAP_TAG + 1, dict(hidden)))
        check(sum(shown.values()) + sum(hidden.values()) == sum(len(p) for _, _q, p in g77),
              '77xx objects (mgr+0x88): %d' % (sum(shown.values()) + sum(hidden.values())))
    bad = [(a, by.get(a), w) for a, w in life if by.get(a) != w]
    check(not bad, 'Act -> (kind, instance, op) as designed: %s' % (bad or 'ok'))
    check(len(recs) == len(life), 'no other Act records (%d, designed %d)' % (len(recs), len(life)))
    ok = all(c for c, _ in res)
    for c, what in res:
        print('  %s %s' % ('ok  ' if c else 'FAIL', what))
    print('stage_setpieces validate %d: %s (%d checks)' % (k, 'PASS' if ok else 'FAIL', len(res)))
    return ok


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'validate'
    d = None
    if '--dir' in a:
        i = a.index('--dir')
        d = a[i + 1]
        a = a[:i] + a[i + 2:]
    ks = [int(x) for x in a[1:]]
    if cmd == 'ps2act':
        cmd_ps2act(ks or [26, 27])
    elif cmd == 'validate':
        act = None
        if d and os.path.exists(os.path.join(d, 'S%02d-Act.bin' % ((ks or [26])[0] + 1))):
            act = open(os.path.join(d, 'S%02d-Act.bin' % ((ks or [26])[0] + 1)), 'rb').read()
        sys.exit(0 if all(validate(k, d, act) for k in (ks or [26])) else 1)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
