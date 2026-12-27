"""Tong Gate ship-deck layout fixes, applied by stage_layout.build (docs/re/tong_gate.md §4 "Deck pass").

Static, standard library only. Nothing is written under `DW6 PC/`.

    python stage_decks.py validate [K]     check the built S##-Opl2 / Coll of map K (default 25)

1. Player-only walls. The PS2 kind-33 groups 965-968 pair with stock S07 model 168, a 1,000 x 2,100 Coll quad of type
   240. That type's row +0x38 = 1 makes the wall loop (FUN_004b17c0, 0x4b1b65) apply it only to class 1 walkers: players
   on foot or mounted (unit vtable +0x108). They stand across the pier / plank routes onto the docked ships. On the PS2
   they sit on the area26 links that gimmick records 8 / 9 close at ev0 and ev49 and reopen at ev34. The PC never
   switches them, because FUN_005299f0 only rewrites the link bytes, so the player could never board.
   Fix: drop those placements. Boarding is then open all battle, which is looser than the PS2 (ev34 to ev49).
   Group 968, the plank from Cao Cao's shore to deck 4, was kept until 2026-12-26 because its link (84-22) is closed in
   both records. That link is for the AI only; the wall made the ships unreachable from Cao Cao's side (tong_gate.md 4,
   "Deck pass" 6).
2. Floor gap. The PC deck Coll (S07 model 140, part type 159) is a frame with a hole of local x 500..3500,
   z -7500..-1500. Stock Chi Bi fills that hole with raised terrain. The PS2 deck's hole is the smaller
   1000..3000 x -7000..-2000, filled exactly by the PS2 plate (kind-27 groups 957-960, converted, type 240). So on
   S26 a 500-unit ring around the plate had no floor above the 7,050 basin, 1,150 below the 8,200 deck.
   Fix: the plate's Coll becomes the frame hole plus PLATE_OVERLAP on each side (an overlap, so no seam).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PLATE_OVERLAP = 20.0
DECKS = {
    25: {
        'drop_groups': (965, 966, 967, 968),     # PS2 kind-33 player-only walls on links 57-80, 59-80, 59-86, 84-22
        'wall_kind': 33,
        'wall_src': (7, 168),                     # their pairing: stock S07 model 168 (type 240)
        'plate_groups': (957, 958, 959, 960),     # PS2 kind-27 cabin plates (one converted model)
        'plate_kind': 27,
        'plate_old': (1000.0, -7000.0, 3000.0, -2000.0),   # x0, z0, x1, z1 of the converted plate, model space, y 0
        'hole': (500.0, -7500.0, 3500.0, -1500.0),         # the PC deck frame's hole, same space
    },
}


def drop_walls(k, pm, placed):
    """-> placed without the player-only walls of DECKS[k]."""
    spec = DECKS[k]
    drop = set(spec['drop_groups'])
    out, n = [], 0
    for p in placed:
        if p['g'] in drop:
            g = pm.groups[p['g']]
            if g['kind'] != spec['wall_kind'] or tuple(p['src']) != spec['wall_src']:
                raise SystemExit('stage_decks: map %d group %d is kind %d / %s, not the expected wall' % (
                    k, p['g'], g['kind'], p['src']))
            n += 1
            continue
        out.append(p)
    if n != len(drop):
        raise SystemExit('stage_decks: map %d: %d of %d wall placements found' % (k, n, len(drop)))
    return out


def widen_plate(k, pm, props, stats):
    """Replace the converted plate's Coll by the deck frame's hole (plus PLATE_OVERLAP). -> props (in place)."""
    import ps2_props as PP
    import stage_gimmick
    spec = DECKS[k]
    hit = [pr for pr in props if sorted(pr.gis) == sorted(spec['plate_groups'])]
    if len(hit) != 1:
        raise SystemExit('stage_decks: map %d: plate prop not found (%d candidates)' % (k, len(hit)))
    pr = hit[0]
    if any(pm.groups[g]['kind'] != spec['plate_kind'] for g in pr.gis):
        raise SystemExit('stage_decks: map %d: plate groups are not kind %d' % (k, spec['plate_kind']))
    parts = [p for p in pr.parts if p.get('C') is not None]
    if len(parts) != 1 or len(pr.parts) != 1 or pr.parts[0].get('H') is not None:
        raise SystemExit('stage_decks: map %d: the plate should be one collision-only part' % k)
    part = parts[0]
    old = stage_gimmick.g1m_positions(part['C'])
    b = PP.fbox(old)
    x0, z0, x1, z1 = spec['plate_old']
    if not (abs(b[0] - x0) < 1 and abs(b[2] - z0) < 1 and abs(b[3] - x1) < 1 and abs(b[5] - z1) < 1
            and abs(b[1]) < 1 and abs(b[4]) < 1):
        raise SystemExit('stage_decks: map %d: plate Coll bbox %s, expected %s at y 0' % (k, b, spec['plate_old']))
    o = PLATE_OVERLAP
    hx0, hz0, hx1, hz1 = spec['hole']
    x0, z0, x1, z1 = hx0 - o, hz0 - o, hx1 + o, hz1 + o
    tris = []
    for t in (((x0, 0.0, z0), (x0, 0.0, z1), (x1, 0.0, z1)), ((x0, 0.0, z0), (x1, 0.0, z1), (x1, 0.0, z0))):
        if PP.face_normal(*t)[1] < 0:
            t = (t[0], t[2], t[1])
        tris.append(t)
    part['C'], part['colk'] = stage_gimmick.coll_mesh(tris)
    pr.bbox = PP.fbox([P for t in tris for P in t])
    pr.notes.append('deck plate widened to the PC deck frame hole x %g..%g z %g..%g (+%g overlap; stage_decks.py, '
                    'tong_gate.md 4)' % (hx0, hx1, hz0, hz1, o))
    stats['deck_plate_widened'] = stats.get('deck_plate_widened', 0) + 1
    return props


def apply_placed(k, pm, placed, stats):
    placed = drop_walls(k, pm, placed)
    stats['deck_walls_dropped'] = len(DECKS[k]['drop_groups'])
    return placed


# ---------------------------------------------------------------- validate
def validate(k=25):
    """Check the built files: the boarding walls gone, the plate's Coll = hole + overlap, and no
    floorless point inside any type-159 deck frame's hole at deck height."""
    import pc_stage
    import stage_cells as SC
    od = SC.out_dir(k)
    nn = k + 1
    rd = lambda s: open(os.path.join(od, 'S%02d-%s' % (nn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    row = lambda t: struct.unpack_from('<25i', s5, o + 4 + 100 * t)  # noqa: E731
    fails = []
    # walls: placements of a model whose only part is a C-only type-240 quad (the S07 168 copy)
    walls = []
    ybox = {m[8]: m[5] - m[1] for m in opl['models']}   # model-table bbox height (walls 2,100; plates 0)
    for q in opl['places']:
        parts = pc_stage.sec3_record(opl['sec3'][q[9]])[2]
        if len(parts) == 1 and ybox[q[9]] > 500:
            h, _, _, c, t = pc_stage.sec4_lods(opl['sec4'][parts[0][0]])
            if h < 0 and c >= 0 and t == 240 and row(t)[14] == 1:
                walls.append((round(q[0]), round(q[2]), round(q[5], 2)))
    print('player-only walls (C-only, type 240 with +0x38 = 1, taller than 500): %s' % walls)
    import pairing
    pm = pairing.PS2Map(k)
    dropped = {(round(pm.groups[g]['pos'][0]), round(pm.groups[g]['pos'][2])) for g in DECKS[k]['drop_groups']}
    kept = {(round(g['pos'][0]), round(g['pos'][2])) for gi, g in enumerate(pm.groups)
            if g['kind'] == DECKS[k]['wall_kind'] and gi not in DECKS[k]['drop_groups']}
    # the walls of stage_walls.py stand at the map's entrances, never here
    if any((x, z) in dropped for x, z, _ in walls):
        fails.append('a dropped wall is still placed')
    if not kept <= {(x, z) for x, z, _ in walls}:
        fails.append('a kept kind-%d wall is missing (%s)' % (DECKS[k]['wall_kind'], sorted(kept)))
    # deck holes covered: 25-unit samples over each deck frame's hole at deck y
    tris = SC._placed_floor_tris(od, nn)
    decks = {}
    for qi, y, t, T in tris:
        if t == SC.DECK_TYPE:
            decks.setdefault(qi, y)
    gaps = 0
    hx0, hz0, hx1, hz1 = DECKS[k]['hole']
    for qi, y in sorted(decks.items()):
        q = opl['places'][qi]
        R = SC._rot_y(q[5])
        cand = [T for _, yy, _, T in tris if abs(yy - y) < 1 and
                min(abs(P[0] - q[0]) for P in T) < 9000 and min(abs(P[2] - q[2]) for P in T) < 9000]
        n = miss = 0
        zz = hz0 + 12.5
        while zz < hz1:
            xx = hx0 + 12.5
            while xx < hx1:
                wx, _, wz = R(xx, 0.0, zz)
                wx, wz = wx + q[0], wz + q[2]
                n += 1
                if not any(h is not None and abs(h - y) <= SC.DECK_BAND for h in (SC._tri_y(T, wx, wz) for T in cand)):
                    miss += 1
                xx += 25.0
            zz += 25.0
        print('deck at (%d, %d): %d samples over the frame hole, %d without a floor at deck height' % (q[0], q[2], n, miss))
        gaps += miss
    if gaps:
        fails.append('%d floorless samples in the deck holes' % gaps)
    print('stage_decks validate %d: %s' % (k, 'ok' if not fails else 'FAIL: ' + '; '.join(fails)))
    return not fails


def main():
    a = sys.argv[1:]
    if a and a[0] == 'validate':
        sys.exit(0 if validate(int(a[1]) if len(a) > 1 else 25) else 1)
    print(__doc__)


if __name__ == '__main__':
    main()
