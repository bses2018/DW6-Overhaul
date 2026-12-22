"""Stage gimmicks rebuilt from PS2 props for the new maps (docs/re/ps2_maps.md section 17).

Static, standard library only. Run with `python -I`.

    python -I stage_gimmick.py validate [K ...] [--dir D]  check the built S##-Opl2 / Coll / Model packs of the
                                                  gimmick maps (default: every map in GIMMICKS, in ps2_KK/)

stage_layout.build() calls apply() for the maps in GIMMICKS, after ps2_props.convert_map() and before the
converted props are placed.

Tong Gate's floodgate (PS2 map 25 -> PC S26) becomes a stock 64xx "Drawbridge" gimmick (FUN_004c34a0 registers it,
FUN_004c3fb0 runs it). The PS2 floodgate is group 202 (kind 114, members 56 frame + 57/58 side gates) with a companion
group 942 (kind 109, members 168/169, the two central leaves) at the same spot. One PC model replaces both, placed
once with group 6400 (base 0x40, instance 0), and keeps the stock part pattern of S00/S03/S08/S10 model 71/86/95/92:

    part  type  role / +0x58   slot (record = mgr+8 + 0x2C * instance)   mesh / Coll
    frame  47   -              -                                         member 56 H/L + its Coll, as converted
    HP     95   role 6         +0x10 hit points, rot.x driven            gates H/L, pre-rotated; gate boxes Coll
    96     96   +0x58 = 20     +0x14 drawn before arming / after break   the same pre-rotated gates H/L, no Coll
    97     97   +0x58 = 18     +0x18 collision-only while armed          gate boxes Coll, no H
    98     98   +0x58 = 19     +0x1C collision-only while breaking       gate boxes Coll, no H

Why the gates are pre-rotated: arming (FUN_0049ee30, role 6) sets the HP object's animation rotation +0x100 to
(pi/2, 0, 0), applied in object space before the placement (FUN_0049f1d0: M(+0x100, +0xF0) x M(+0x120, +0x110)); the
first hit makes it absolute (pi/2, ry, 0) at the original position, and damage eases rot.x towards
pi/2 - (1 - hp/max) * pi/6 (FUN_004c3fb0 state 2). The stock deck is authored lying flat and stands up when armed.
FUN_0048ec80 builds Rx (y' = y cos - z sin, z' = y sin + z cos) before Ry, so a mesh stored as Rx(-90) of the upright
gates, (x, y, z) -> (x, z, -y) about the pivot, is upright when armed, leans up to 30 degrees towards its local -z as
it is damaged, and is moved to the map origin when broken (state 2 -> 3). The pivot is the gates' bottom edge, so
the unarmed / broken pose (part 96, and the HP part before arming) lies flat 50 units under Tong Gate's ground
(7,999) and is not seen. Initial visibility (loader 0x493DCE): +0x160 = 3 (hidden) when the type row +0x3C is not 0 or
2, so 97 and 98 (row 1) start hidden, 95 and 96 (0 / 2) start shown. +0x160: 0 drawn + collides, 1 drawn only,
2 collides only (FUN_004b1161 / FUN_004b2b76 test 0 or 2), 3 neither.

Every slot must be filled: FUN_004c41c0 (arm) and FUN_004c3fb0 write through +0x14, +0x18 and +0x1C without a null
test. mgr+4 (the record count) is the number of role-6 objects on the map in any group (FUN_004c1150), and
FUN_004c3c80 steps every record, so the map must carry exactly one role-6 part and it must be in group 64xx with
part 0 (validate checks both).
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

# Model-space boxes (x0, y0, z0, x1, y1, z1) of the floodgate's three gate openings: the side gates (members 57/58,
# x 980-2120 either side, y -800..1068 / 1061, plane z 560-620) and the central leaves (members 168/169,
# x -620..620, y -800..200), widened to 120 deep around the plane z = 590.
FLOOD_BOXES = ((-2120.0, -800.0, 530.0, -980.0, 1068.0, 650.0),
               (-620.0, -800.0, 530.0, 620.0, 200.0, 650.0),
               (980.0, -800.0, 530.0, 2120.0, 1068.0, 650.0))

GIMMICKS = {
    25: {
        'name': 'Floodgate',
        'kind': 114,              # PS2 group kind of the floodgate (group 202; unique on the 28 PS2 maps)
        'frame': (56,),           # members kept as the static frame part
        'gates': (57, 58),        # members of the same group that become the breakable gates
        'companion_kind': 109,    # PS2 group 942 at the same spot: the central leaves, merged into the gates
        'companion': (168, 169),
        'group': 6400,            # base 0x40 (Drawbridge), instance 0: Act {id, 0x40, 0, op}
        'pivot': (0.0, -800.0, 590.0),
        'boxes': FLOOD_BOXES,
    },
}
TYPE_HP, TYPE_PRE, TYPE_ARMED, TYPE_BREAK = 95, 96, 97, 98


def pre_rotate(p, pivot):
    """Model-space point -> part space of a pivot part stored as Rx(-90) (upright once rot.x = pi/2)."""
    x, y, z = p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2]
    return (x, z, -y)


def post_rotate(p, rx):
    """Part-space point -> after the engine's Rx(rx) (FUN_0048ec80, row vectors)."""
    c, s = math.cos(rx), math.sin(rx)
    return (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)


def merge_meshes(blobs, xf_pos, xf_nrm):
    """Several converted H G1Ms (ps2_props.build_stage layout) -> one, with positions / normals transformed.
    Materials are map-local texture indices: the merged list is their sorted union."""
    srcs = [PP.extract_stage(G.parse(b)) for b in blobs]
    assert all(s is not None and not s[3] for s in srcs), 'not a converted H mesh'
    mats = sorted(set(t for s in srcs for t in s[1]))
    remap = {t: n for n, t in enumerate(mats)}
    out = []
    for want_alpha in (False, True):
        verts, idx, parts = [], [], []
        for buffers, smats, lights, coll, joint, mm in srcs:
            for b in buffers:
                if b['alpha'] != want_alpha:
                    continue
                bv, bi = len(verts), len(idx)
                for v in b['verts']:
                    verts.append((tuple(PP.f32(c) for c in xf_pos(v[0])), tuple(PP.f32(c) for c in xf_nrm(v[1])), v[2], v[3]))
                idx += [x + bv for x in b['idx']]
                for vstart, vcount, istart, icount, mat, light in b['parts']:
                    parts.append((vstart + bv, vcount, istart + bi, icount, remap[smats[mat]], 0))
        if verts:
            out.append({'verts': verts, 'idx': idx, 'alpha': want_alpha, 'parts': parts})
    return PP.build_stage(out, mats, [PP.H_LIGHT])


def box_tris(b):
    """Outward-facing triangles of an axis-aligned box (x0, y0, z0, x1, y1, z1)."""
    x0, y0, z0, x1, y1, z1 = b
    c = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]   # index = 4 ix + 2 iy + iz
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    cen = [(b[q] + b[3 + q]) / 2 for q in range(3)]
    out = []
    for q in quads:
        for t in ((c[q[0]], c[q[1]], c[q[2]]), (c[q[0]], c[q[2]], c[q[3]])):
            n = PP.face_normal(*t)
            d = PP.sub(t[0], cen)
            out.append(t if n[0] * d[0] + n[1] * d[1] + n[2] * d[2] >= 0 else (t[0], t[2], t[1]))
    return out


def coll_mesh(tris):
    """Triangles -> (ModelC G1M, COLK entry), as ps2_props.convert_member builds them."""
    cs = []
    for t in tris:
        n = tuple(PP.f32(x) for x in PP.norm(PP.face_normal(*t)))
        cs += [(tuple(PP.f32(c) for c in P), n, (255, 255, 255, 255)) for P in t]
    vl, tl = PP.weld(cs)
    strip = G.build_strip(tl)
    c = PP.build_stage([{'verts': vl, 'idx': strip, 'alpha': False, 'parts': [(0, len(vl), 0, len(strip), 0, 0)]}],
                       [], [PP.C_LIGHT], collision=True)
    return c, PP.colk_entry(c)


def g1m_positions(blob):
    s = G.sections(G.parse(blob))
    return [v[(0, 0)] for vb, lay in zip(s[0x10004], s[0x10005]) for v in G.decode_vertices(vb, lay)]


def _find(props, pm, kind, members):
    for i, pr in enumerate(props):
        if pm.groups[pr.gis[0]]['kind'] == kind and tuple(p['member'] for p in pr.parts) == tuple(members):
            return i
    return None


def apply(k, pm, props, stats):
    """Replace the PS2 floodgate props of map k by the gimmick model. -> the new prop list. The companion prop is
    dropped (its key stays in stage_layout's `missing`, with the reason in stats['skipped'])."""
    spec = GIMMICKS[k]
    members = spec['frame'] + spec['gates']
    i = _find(props, pm, spec['kind'], members)
    j = _find(props, pm, spec['companion_kind'], spec['companion'])
    if i is None or j is None:
        raise SystemExit('stage_gimmick: map %d: floodgate props not found (%s / %s)' % (k, i, j))
    gate, comp = props[i], props[j]
    if len(gate.gis) != 1 or len(comp.gis) != 1:
        raise SystemExit('stage_gimmick: map %d: the floodgate must be placed once (%d / %d)' % (k, len(gate.gis), len(comp.gis)))
    by_member = {p['member']: p for p in gate.parts + comp.parts}
    pivot = spec['pivot']
    gate_blobs = [by_member[m]['H'] for m in spec['gates'] + spec['companion']]
    upright = [p for b in gate_blobs for p in g1m_positions(b)]
    hp_h = merge_meshes(gate_blobs, lambda p: pre_rotate(p, pivot), lambda n: (n[0], n[2], -n[1]))
    box_up = [t for b in spec['boxes'] for t in box_tris(b)]
    hp_c, hp_k = coll_mesh([tuple(pre_rotate(P, pivot) for P in t) for t in box_up])
    up_c, up_k = coll_mesh(box_up)
    common = {'type_how': 'gimmick', 'type_share': 1.0, 'src_bbox': None}
    frame = dict(by_member[spec['frame'][0]])
    hbox = PP.fbox(upright)
    parts = [frame,
             dict(common, member=-1, H=hp_h, L=hp_h, C=hp_c, colk=hp_k, coll='box', type=TYPE_HP, local=pivot,
                  h_bbox_model=hbox),
             dict(common, member=-1, H=hp_h, L=hp_h, C=None, colk=None, coll='none', type=TYPE_PRE, local=pivot,
                  h_bbox_model=hbox),
             dict(common, member=-1, H=None, L=None, C=up_c, colk=up_k, coll='box', type=TYPE_ARMED),
             dict(common, member=-1, H=None, L=None, C=up_c, colk=up_k, coll='box', type=TYPE_BREAK)]
    # model table bbox: the frame, the upright gates, the flat (unarmed) pose and the raw part-space meshes
    pts = list(upright) + [P for t in box_up for P in t]
    for blob in (frame['H'], frame['C'], hp_h, hp_c):
        if blob is not None:
            raw = g1m_positions(blob)
            pts += raw
            if blob in (hp_h, hp_c):
                pts += [tuple(P[q] + pivot[q] for q in range(3)) for P in raw]
    gate.parts = parts
    gate.bbox = PP.fbox(pts)
    gate.group = spec['group']
    gate.notes.append('gimmick %d %s (stage_gimmick.py, ps2_maps.md 17): frame + types %d/%d/%d/%d; PS2 groups of kind '
                      '%d and %d merged' % (spec['group'], spec['name'], TYPE_HP, TYPE_PRE, TYPE_ARMED, TYPE_BREAK,
                                            spec['kind'], spec['companion_kind']))
    stats.setdefault('skipped', []).append((comp.key, 'merged into the %s gimmick (stage_gimmick.py): its leaves are '
                                                      'part of the type-95 gate mesh' % spec['name']))
    return [p for n, p in enumerate(props) if n != j]


# ---------------------------------------------------------------- validation of the built files
def _row(s5, t, off):
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0] + 4
    return struct.unpack_from('<i', s5, o + 100 * t + off)[0]


def validate(k, d=None):
    spec = GIMMICKS[k]
    nn = k + 1
    d = d or os.path.join(PR.OUT, 'ps2_%02d' % k)
    rd = lambda s: open(os.path.join(d, 'S%02d-%s' % (nn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    packs = {t: pc_stage.kldm(rd('Model%s.bin' % t))[1] for t in 'HLC'}
    coll = pc_stage.colk_split(rd('Coll.bin'))
    s5 = opl['sec5']
    ok = True
    res = collections.OrderedDict()

    def check(cond, what):
        nonlocal ok
        res[what] = bool(cond)
        ok &= bool(cond)

    role6, slots, g64 = [], collections.Counter(), []
    for j, q in enumerate(opl['places']):
        for part, sc, rot, pp in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            t = pc_stage.sec4_lods(opl['sec4'][part])[4]
            if _row(s5, t, 0x34) == 6:
                role6.append((j, q[8], t))
            if q[8] // 100 == spec['group'] // 100:
                g64.append((j, q[8], t))
            if q[8] // 100 == 0x40 and q[8] % 100 < 4:
                r = 'hp' if _row(s5, t, 0x34) == 6 else {20: '+14', 18: '+18', 19: '+1C'}.get(_row(s5, t, 0x58))
                if r:
                    slots[(q[8] % 100, r)] += 1
    check(len(role6) == 1 and role6[0][1] == spec['group'] and role6[0][2] == TYPE_HP,
          'exactly one role-6 part on the map, type 95 in group %d (mgr+4 = 1): %s' % (spec['group'], role6))
    check(dict(slots) == {(0, 'hp'): 1, (0, '+14'): 1, (0, '+18'): 1, (0, '+1C'): 1},
          'instance 0 fills each slot +0x10/+0x14/+0x18/+0x1C once: %s' % dict(slots))
    check(sorted(set(g for _, g, _ in g64)) == [spec['group']], 'no other group with base %d on the map: %s' % (
        spec['group'] // 100, sorted(set(g for _, g, _ in g64))))
    places = [q for q in opl['places'] if q[8] == spec['group']]
    check(len(places) == 1, 'one placement in group %d' % spec['group'])
    q = places[0]
    parts = pc_stage.sec3_record(opl['sec3'][q[9]])[2]
    types = [pc_stage.sec4_lods(opl['sec4'][p[0]])[4] for p in parts]
    lods = {pc_stage.sec4_lods(opl['sec4'][p[0]])[4]: pc_stage.sec4_lods(opl['sec4'][p[0]]) for p in parts}
    check(sorted(types[1:]) == [TYPE_HP, TYPE_PRE, TYPE_ARMED, TYPE_BREAK], 'model parts: frame + 95/96/97/98: %s' % types)
    # stock pattern: 95 H+L+C, 96 H+L no C, 97/98 C only
    pat = {t: tuple(v >= 0 for v in lods[t][:4]) for t in (TYPE_HP, TYPE_PRE, TYPE_ARMED, TYPE_BREAK)}
    check(pat == {95: (True, False, True, True), 96: (True, False, True, False), 97: (False, False, False, True),
                  98: (False, False, False, True)}, 'stock H/M/L/C pattern per type: %s' % pat)
    check(_row(s5, TYPE_HP, 0x2C) != 0 and _row(s5, TYPE_HP, 0x14) != 0, 'type 95 is destructible and hashed (+0x2C, +0x14)')
    # the pre-rotated gates are upright when armed: Rx(pi/2) of the HP mesh + pivot == the upright gate bbox
    hp = next(p for p in parts if pc_stage.sec4_lods(opl['sec4'][p[0]])[4] == TYPE_HP)
    pivot = hp[3][:3]
    hpos = g1m_positions(packs['H'][lods[TYPE_HP][0]])
    up = [tuple(a + b for a, b in zip(post_rotate(P, math.pi / 2), pivot)) for P in hpos]
    ub = PP.fbox(up)
    want = [min(b[q] for b in spec['boxes']) for q in range(3)] + [max(b[3 + q] for b in spec['boxes']) for q in range(3)]
    check(all(want[q] - 1 <= ub[q] and ub[3 + q] <= want[3 + q] + 1 for q in range(3)) and ub[1] < -790 and ub[4] > 1000,
          'armed (rot.x = pi/2) gates upright inside the gate boxes: %s' % [round(v) for v in ub])
    cb = PP.fbox([tuple(a + b for a, b in zip(post_rotate(P, math.pi / 2), pivot)) for P in g1m_positions(packs['C'][lods[TYPE_HP][3]])])
    check(all(abs(cb[q] - want[q]) < 1.5 for q in range(6)), 'armed HP Coll == the gate boxes: %s' % [round(v) for v in cb])
    for t in (TYPE_HP, TYPE_ARMED, TYPE_BREAK):
        check(PP.colk_entry(packs['C'][lods[t][3]]) == coll[lods[t][3]], 'Coll entry of type %d derived from its ModelC' % t)
    print('S%02d %s gimmick at (%.0f, %.0f, %.0f) ry %.3f group %d, model %d:' % (nn, spec['name'], q[0], q[1], q[2], q[5],
                                                                                q[8], q[9]))
    for what, v in res.items():
        print('  %s %s' % ('ok  ' if v else 'FAIL', what))
    return ok


def main():
    a = sys.argv[1:]
    if not a or a[0] != 'validate':
        print(__doc__)
        return 0
    d = a[a.index('--dir') + 1] if '--dir' in a else None
    ks = [int(x) for x in a[1:] if x.isdigit()] or sorted(GIMMICKS)
    return 0 if all([validate(k, d) for k in ks]) else 1


if __name__ == '__main__':
    sys.exit(main())
