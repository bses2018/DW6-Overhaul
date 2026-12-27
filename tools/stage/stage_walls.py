"""Player-only walls at the troop entrances of maps 24-28 (PS2 23-27), and ramp ends a horse can climb (stdlib only).

    python stage_walls.py stock [NN ...]      the rule, counted on the stock maps 0-22
    python stage_walls.py derive K [DIR]      the entrances of new map K (PS2 index 23-27) from its area file and cells
    python stage_walls.py fix K [DIR]         put the walls into DIR/S##-Opl2 / Coll / ModelC.bin (default the layout's
                                              extracted/port/stage_maps/ps2_KK): build_all maps.layout
    python stage_walls.py validate K [DIR]    check the built files (and, when they are there, area file and cells)

Why (docs/re/ps2_maps.md section 28).
1. Troops arrive in and flee to small areas outside the field, listed in section 4 of area##.bin with ids below the first
   camp's. On all stock PC maps the mouth of such an area is closed by an invisible wall: a model with one part, no mesh,
   one Coll quad of 1,000 x 2,100, sec4 type 240. Row +0x38 of that type is 1, so the wall test (FUN_004b17c0) uses it
   only for players on foot and players' horses; every other unit walks through. The PS2 maps have no group for these
   walls (they are an addition of the PC version), so a layout made from the PS2 groups lacks them.
   Fix: one more model, a copy of stock S07 model 168, placed at every mouth of MOUTHS. The quad is one-sided: its front
   (+z, turned by ry) faces the field, so whoever stands inside can still walk out.
2. He Bei: the rampart base (stock S12 model 203) has side walls up to its own floor (local y 1000). A wall holds a walker
   whose feet are more than 10 below its top, and a horse is held 120 before the wall. The ramp of the inner fort is 43
   below the top there, so a horse could not ride up to the fort (on foot the radius is 50 and the gap 2). Fix: the side
   walls of that model end at LIP_TOP. They still stand far above a walker beside the rampart.

3. Ru Xu Kou: one more wall before a corner without a way out (POCKETS).

NoEnter / SlopeCell are not used for this on purpose: those cells stop every unit, soldiers included.
Run stage_cells.py build afterwards: a wall is only tested in cells with bit 2 of BurnedCell.
"""
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pc_stage  # noqa: E402

NEW = (23, 24, 25, 26, 27)
OUT = os.path.join(pc_stage.ROOT, 'extracted', 'port', 'stage_maps')
WALL_SRC = (7, 168)                  # stock donor: the same Coll as S01 model 205
WALL_TYPE = 240
WIDTH, FOOT, TOP = 1000.0, -100.0, 2000.0      # the donor's quad: x -500..500, y -100..2000, z 0, front +z
# k: (area id, axis of the line, line, from, to, side of the field, ground height)
MOUTHS = {
    23: ((1, 'x', 24000, 10000, 11000, -1, 5000), (2, 'x', 56000, 10000, 11000, -1, 5850),
         (3, 'x', 28000, 53500, 54500, 1, 6700), (4, 'z', 52000, 69000, 70000, -1, 7550)),
    24: ((1, 'z', 12000, 38000, 39000, 1, 5000), (2, 'z', 12000, 53000, 54000, 1, 5000),
         (3, 'x', 11000, 22000, 23000, 1, 7550), (4, 'z', 52000, 10000, 11000, -1, 5850),
         (5, 'x', 53000, 53000, 54000, -1, 5000)),
    25: ((1, 'z', 12000, 35000, 36000, 1, 8100), (2, 'x', 12000, 25000, 26000, 1, 8100),
         (3, 'x', 68000, 30500, 32500, -1, 8785), (4, 'z', 52000, 33000, 34000, -1, 8100)),
    26: ((1, 'z', 12000, 13000, 14000, 1, 4035), (2, 'x', 12000, 53500, 55500, 1, 4785),
         (3, 'z', 68000, 37000, 38000, -1, 3990)),
    27: ((1, 'x', 36000, 9000, 10000, 1, 5050), (2, 'x', 12000, 12000, 14000, 1, 3345),
         (3, 'z', 12000, 54000, 55000, 1, 5050), (4, 'z', 12000, 69500, 71000, 1, 5050),
         (5, 'x', 68000, 40000, 41500, -1, 5050), (6, 'x', 12000, 52500, 54000, 1, 5050),
         (6, 'z', 54000, 11000, 12000, 1, 5050), (7, 'x', 68000, 51500, 53500, -1, 3335),
         (8, 'z', 68000, 34500, 36000, -1, 5050), (9, 'z', 68000, 40500, 42000, -1, 4200),
         (10, 'x', 68000, 69000, 71500, -1, 4200)),
}
# (k, area id): from, to of the walls where the mouth is a funnel: its beveled rim cells are free on the line too, so a
# wall as wide as the area alone could be passed at its ends
FUNNELS = {(23, 2): (9500, 11500), (23, 4): (68500, 70500), (27, 3): (53500, 55500), (27, 8): (34500, 36500),
           (27, 9): (40500, 42500)}
# k: (x, y, z, ry) of single walls before a corner that a rider can drop into but not leave without a jump
# (Ru Xu Kou: behind a pile of 184 whose back is a wall, x 44,000-44,500, z 66,771-67,300)
POCKETS = {26: ((44250.0, 4000.0, 66771.0, math.pi),)}
# k: ((position of one placement of the model, stock donor, old top of its side walls),)
LIPS = {24: (((22000.0, 7550.0, 14500.0), (12, 203), 1000.0),)}
LIP_TOP = 890.0


def walls(k):
    """-> [(x, y, z, ry)]: 1,000-wide walls side by side over each mouth (the last ones overlap on odd widths), then
    those of POCKETS."""
    out = []
    for area, axis, line, lo, hi, side, y in MOUTHS[k]:
        lo, hi = FUNNELS.get((k, area), (lo, hi))
        n = int(math.ceil((hi - lo) / WIDTH))
        for i in range(n):
            t = lo + WIDTH / 2 + (hi - lo - WIDTH) * i / (n - 1) if n > 1 else (lo + hi) / 2.0
            # the model's front (0, 0, 1) turned by ry is (sin ry, 0, cos ry)
            ry = (0.0 if side > 0 else math.pi) if axis == 'z' else side * math.pi / 2
            out.append((t, float(y), float(line), ry) if axis == 'z' else (float(line), float(y), t, ry))
    return out + list(POCKETS.get(k, ()))


def _paths(k, d):
    d = d or os.path.join(OUT, 'ps2_%02d' % k)
    return [os.path.join(d, 'S%02d-%s.bin' % (k + 1, s)) for s in ('Opl2', 'Coll', 'ModelC')]


def _read(paths):
    out = []
    for p in paths:
        with open(p, 'rb') as f:
            out.append(f.read())
    return out


def _kldm_build(tag, blobs):
    return b'KLDM0060' + struct.pack('<I', len(blobs)) + tag.encode('ascii') + b'\0\0' + b''.join(blobs)


def _types(opl):
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    return [struct.unpack_from('<25i', s5, o + 4 + 100 * i) for i in range(struct.unpack_from('<I', s5, o)[0])]


def donor():
    """-> (model row, sec3 record, sec4 part, Coll entry, ModelC G1M) of the stock wall, checked."""
    nn, a = WALL_SRC
    opl = pc_stage.parse_opl2(pc_stage.read(nn, 'Opl2.bin'))
    parts = pc_stage.sec3_record(opl['sec3'][a])[2]
    h, m, l_, c, t = pc_stage.sec4_lods(opl['sec4'][parts[0][0]])
    row = _types(opl)[WALL_TYPE]
    if len(parts) != 1 or (h, m, l_) != (-1, -1, -1) or c < 0 or t != WALL_TYPE or row[14] != 1 or row[5] != 2:
        raise SystemExit('stage_walls: S%02d model %d is not the player-only wall' % WALL_SRC)
    model = next(x for x in opl['models'] if x[8] == a)
    return (model, opl['sec3'][a], opl['sec4'][parts[0][0]], pc_stage.colk_split(pc_stage.read(nn, 'Coll.bin'))[c],
            pc_stage.kldm(pc_stage.read(nn, 'ModelC.bin'))[1][c])


def wall_model(opl, coll, entry):
    """Model ids of opl that are the 1,000-wide player-only wall."""
    out = []
    for a, r in enumerate(opl['sec3']):
        parts = pc_stage.sec3_record(r)[2]
        if len(parts) == 1:
            h, _m, _l, c, t = pc_stage.sec4_lods(opl['sec4'][parts[0][0]])
            if t == WALL_TYPE and h < 0 and c >= 0 and coll[c] == entry:
                out.append(a)
    return out


def _lip_tris(entry):
    import stage_cells
    return stage_cells._colk_world_tris(entry, lambda x, y, z: (x, y, z))


def _is_wall(t):
    ax, ay, az = (t[1][i] - t[0][i] for i in range(3))
    bx, by, bz = (t[2][i] - t[0][i] for i in range(3))
    n = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
    return abs(n[1]) < 0.0628 * math.sqrt(sum(c * c for c in n))


def lip_entry(k, opl, pos):
    """-> Coll index of the model placed at pos; it must belong to that model alone."""
    hit = [q for q in opl['places'] if max(abs(q[i] - pos[i]) for i in range(3)) < 1]
    if len(hit) != 1:
        raise SystemExit('stage_walls: map %d: %d placements at %s' % (k, len(hit), pos))
    parts = pc_stage.sec3_record(opl['sec3'][hit[0][9]])[2]
    cs = [pc_stage.sec4_lods(opl['sec4'][p[0]])[3] for p in parts]
    users = sum(pc_stage.sec4_lods(s)[3] == cs[0] for s in opl['sec4'])
    if len(cs) != 1 or cs[0] < 0 or users != 1:
        raise SystemExit('stage_walls: map %d: the model at %s has parts %s, %d users' % (k, pos, cs, users))
    return hit[0][9], cs[0]


def patch(k, raw):
    """(Opl2, Coll, ModelC) bytes -> (the same patched, [what was done]). Unchanged on patched files."""
    import stage_gimmick
    opl, coll = pc_stage.parse_opl2(raw[0]), pc_stage.colk_split(raw[1])
    tag, packs = pc_stage.kldm(raw[2])
    log = []
    model, sec3, sec4, entry, g1m = donor()
    want = walls(k)
    have = wall_model(opl, coll, entry)
    old = [q for q in opl['places'] if q[9] in have]
    missing = [w for w in want if not any(max(abs(q[i] - w[i]) for i in range(3)) < 1 for q in old)]
    if missing and len(missing) != len(want):
        raise SystemExit('stage_walls: map %d: only some of the walls are there' % k)
    if missing:
        a, part, c = len(opl['models']), len(opl['sec4']), len(coll)
        assert c == len(packs) and sorted(m[8] for m in opl['models']) == list(range(a))
        rec, prt, row = bytearray(sec3), bytearray(sec4), list(model)
        struct.pack_into('<I', rec, 48, part)
        struct.pack_into('<I', prt, 12, c)
        row[8], row[9] = a, len(want)
        opl['models'].append(row)
        opl['sec3'].append(bytes(rec))
        opl['sec4'].append(bytes(prt))
        opl['places'] += [[x, y, z, 1.0, 0.0, ry, 0.0, 0.0, -1, a, 0, 0] for x, y, z, ry in want]
        coll.append(entry)
        packs.append(g1m)
        log.append('model %d: %d player-only walls at %d mouths and %d pockets' % (
            a, len(want), len(MOUTHS[k]), len(POCKETS.get(k, ()))))
    for pos, _src, top in LIPS.get(k, ()):
        a, c = lip_entry(k, opl, pos)
        tris = _lip_tris(coll[c])
        tops = {round(max(p[1] for p in t), 1) for t in tris if _is_wall(t)}
        if tops == {LIP_TOP}:
            continue
        if tops != {top}:
            raise SystemExit('stage_walls: map %d: side walls of model %d end at %s, expected %s' % (k, a, tops, top))
        new = [tuple((p[0], LIP_TOP if p[1] == top else p[1], p[2]) for p in t) if _is_wall(t) else t for t in tris]
        packs[c], coll[c] = stage_gimmick.coll_mesh(new)
        log.append('model %d: %d side wall triangles end at %g instead of %g' % (a, sum(map(_is_wall, tris)), LIP_TOP, top))
    if not log:
        return list(raw), log
    return [pc_stage.build_opl2(opl), pc_stage.colk_build(coll), _kldm_build(tag, packs)], log


def cmd_fix(k, d=None):
    paths = _paths(k, d)
    raw = _read(paths)
    new, log = patch(k, raw)
    again, log2 = patch(k, new)
    assert again == new and not log2, 'not idempotent'
    for p, a, b in zip(paths, raw, new):
        if a != b:
            with open(p + '.tmp', 'wb') as f:
                f.write(b)
            os.replace(p + '.tmp', p)
    print('S%02d: %s' % (k + 1, '; '.join(log) or 'already patched'))


# ---------------------------------------------------------------- the rule on the maps
def area_file(path):
    with open(path, 'rb') as f:
        d = f.read()
    s = [d[o:o + z] for o, z in (struct.unpack_from('<2I', d, 4 + 8 * i) for i in range(5))]
    cells = [s[2][5 * i + 1] for i in range(96 * 96)]
    camps = [s[3][3 * i + 1] for i in range(20) if s[3][3 * i + 1] != 128]
    first = min(camps) if camps else 0
    return cells, [a for a in s[4] if a != 128 and a < first]


def mouths(cells, areas, noenter):
    """Free cell edges between an edge area and the areas beside it -> {(area, axis, line, side, neighbour): [from..to]}"""
    W, H, ne = noenter
    at = lambda x, z: cells[(z // 4) * 96 + x // 4]  # noqa: E731
    out = collections.defaultdict(list)
    for z in range(H):
        for x in range(W):
            a = at(x, z)
            if a not in areas or ne[z * W + x] == 1:
                continue
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                u, v = x + dx, z + dz
                if 0 <= u < W and 0 <= v < H and at(u, v) != a and ne[v * W + u] != 1:
                    key = (a, 'x', max(x, u) * 250, dx) if dx else (a, 'z', max(z, v) * 250, dz)
                    out[key + (at(u, v),)].append((z if dx else x) * 250)
    return {key: (min(v), max(v) + 250) for key, v in out.items()}


def covered(places, axis, line, side, lo, hi, tol=1.0):
    """Share of the mouth lo..hi on `line` that player-only walls facing the field cover."""
    hit = 0
    n = int((hi - lo) // 50)
    for i in range(n):
        t = lo + 25 + 50 * i
        for q in places:
            x, z, ry = q[0], q[2], q[5]
            front = math.sin(ry) if axis == 'x' else math.cos(ry)
            p, along = (x, z) if axis == 'x' else (z, x)
            if abs(p - line) <= tol and front * side > 0.9 and abs(along - t) <= WIDTH / 2:
                hit += 1
                break
    return hit / max(n, 1)


def _noenter(path):
    import stage_cells
    return stage_cells.read_celbin(path)


def cmd_stock(nns):
    pc = os.path.join(pc_stage.ROOT, 'extracted', 'pc')
    _m, _r, _p, entry, _g = donor()
    total = closed = 0
    for nn in nns or range(23):
        cells, areas = area_file(os.path.join(pc, 'area', 'area%02d.bin' % nn))
        ms = mouths(cells, areas, _noenter(os.path.join(pc, 'stage', 'cell', 'stage%02d-NoEnter.celbin' % nn)))
        opl = pc_stage.parse_opl2(pc_stage.read(nn, 'Opl2.bin'))
        ids = wall_model(opl, pc_stage.colk_split(pc_stage.read(nn, 'Coll.bin')), entry)
        pl = [q for q in opl['places'] if q[9] in ids]
        bad = []
        for (a, axis, line, side, to), (lo, hi) in sorted(ms.items()):
            if to == 0:
                continue                      # a strip of rim cells beside the mouth, not a way
            total += 1
            c = covered(pl, axis, line, side, lo, hi, 130.0)
            closed += c > 0.99
            if c <= 0.99:
                bad.append('area %d %s=%d %d..%d: %.0f%%' % (a, axis, line, lo, hi, 100 * c))
        print('S%02d: edge areas %s, %d walls; open: %s' % (nn, areas, len(pl), bad or 'none'))
    print('%d of %d mouths closed' % (closed, total))


def _area_and_cells(k, d):
    d = d or os.path.join(OUT, 'ps2_%02d' % k)
    p = [os.path.join(d, 'area%02d.bin' % (k + 1)), os.path.join(d, 'stage%02d-NoEnter.celbin' % (k + 1))]
    return p if all(map(os.path.exists, p)) else None


def cmd_derive(k, d=None):
    p = _area_and_cells(k, d)
    if not p:
        raise SystemExit('no area file and NoEnter for map %d' % (k + 1))
    cells, areas = area_file(p[0])
    for (a, axis, line, side, to), (lo, hi) in sorted(mouths(cells, areas, _noenter(p[1])).items()):
        print('area %d: %s = %d, %d..%d, field side %+d, neighbour area %d%s' % (
            a, axis, line, lo, hi, side, to, '  (rim cells)' if to == 0 else ''))


def cmd_validate(k, d=None):
    fails = []
    raw = _read(_paths(k, d))
    opl, coll = pc_stage.parse_opl2(raw[0]), pc_stage.colk_split(raw[1])
    packs = pc_stage.kldm(raw[2])[1]
    _m, _r, _p, entry, g1m = donor()
    ids = wall_model(opl, coll, entry)
    pl = [q for q in opl['places'] if q[9] in ids]
    if len(coll) != len(packs):
        fails.append('%d Coll entries, %d ModelC' % (len(coll), len(packs)))
    if any(packs[pc_stage.sec4_lods(opl['sec4'][pc_stage.sec3_record(opl['sec3'][a])[2][0][0]])[3]] != g1m for a in ids):
        fails.append('wall ModelC differs from the donor')
    runs = [q[9] for q in opl['places']]
    if [m[8] for m in opl['models'] for _ in range(m[9])] != runs:
        fails.append('placements are not in runs of the model table')
    if any(not any(max(abs(q[i] - w[i]) for i in range(3)) < 1 for q in pl) for w in walls(k)):
        fails.append('a wall is not where it should be')
    if len(pl) != len(walls(k)):
        fails.append('%d walls, expected %d' % (len(pl), len(walls(k))))
    for a, axis, line, lo, hi, side, _y in MOUTHS[k]:
        lo, hi = FUNNELS.get((k, a), (lo, hi))
        if covered(pl, axis, line, side, lo, hi) < 1:
            fails.append('mouth %s=%d %d..%d is open' % (axis, line, lo, hi))
    p, seen = _area_and_cells(k, d), 'no area file / NoEnter there'
    if p:
        cells, areas = area_file(p[0])
        ms = {key: v for key, v in mouths(cells, areas, _noenter(p[1])).items() if key[4] != 0}
        got = {(a, axis, line, side, lo, hi) for (a, axis, line, side, _t), (lo, hi) in ms.items()}
        exp = {(a, axis, line, side, lo, hi) for a, axis, line, lo, hi, side, _y in MOUTHS[k]}
        if got != exp:
            fails.append('MOUTHS differs from the area file: %s' % sorted(got ^ exp))
        seen = 'the %d mouths of the area file' % len(got)
    for pos, _src, _top in LIPS.get(k, ()):
        c = lip_entry(k, opl, pos)[1]
        if {round(max(q[1] for q in t), 1) for t in _lip_tris(coll[c]) if _is_wall(t)} != {LIP_TOP}:
            fails.append('side walls at %s not lowered' % (pos,))
    print('S%02d: %d walls, %d mouths closed (%s), %d pockets; %s' % (
        k + 1, len(pl), len(MOUTHS[k]), seen, len(POCKETS.get(k, ())), fails or 'ok'))
    return not fails


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else ''
    if cmd == 'stock':
        cmd_stock([int(x) for x in a[1:]])
    elif cmd in ('fix', 'derive', 'validate') and len(a) > 1:
        r = {'fix': cmd_fix, 'derive': cmd_derive, 'validate': cmd_validate}[cmd](int(a[1]), a[2] if len(a) > 2 else None)
        sys.exit(1 if r is False else 0)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
