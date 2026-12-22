"""Shallow water of the PS2-only maps 23-27 (PC maps 24-28): wet cells, water levels, the carved bed.

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I stage_wet.py validate          the rules below against the shared maps (PS2 data -> stock PC files)
    python -I stage_wet.py report [K ...]    the water bodies of the new maps (default 23-27)
    python -I stage_wet.py props [K ...]     props of the built layout the carve leaves hovering (must be none)

PS2 (docs/re/ps2_maps.md §13): water is a ground material. STEP 1144+k code with low nibble 0xB (0xBB, plus 0x7B /
  0x8B) marks a wet PS2 cell; nothing else in the PS2 stage data marks it (part-0 flags and rgba do not), and only
  Tong Gate has a water mesh (sheet 180, §11). PS2 river beds are flat terraces (Tong Gate 8,000 and 7,050).
PC (stock maps 4, 6, 8, 9, 10, 11, 14, 17, 20): BurnedCell bit 3 on the wet cells; the terrain inside a wet area
  carved 251-272 below the PS2 bed (the cells on its rim are not); one flat Opl2w / ModelR water body per terrace
  at the PS2 bed + 30 (+50 on 6, 10, 17). FUN_00485210 returns the water height only where bit 3 is set.
This module derives the same from the PS2 data of a new map:
  core      PS2 wet cells whose bed (min of the 4 corners, sentinels filled) lies within LEVEL_TOL of a terrace
            level of their connected wet area (levels: bed heights with >= LEVEL_MIN cells); cells under a PS2 water
            sheet take the sheet's height instead (Tong Gate's lake, already 500 deep on the PS2: not carved).
  bit 3     core cells of every body, dilated by BIT3_DILATE PC cells (validate: precision / recall vs stock)
  carve     PC vertices whose 4 cells are all non-sheet core cells: y - CARVE on the stock maps (validate);
            y - NEW_CARVE[k] on the new maps (0: no carve, see NEW_CARVE); on a FLOOD map only the flooding
            bodies, and not inside FLOOD[k]['keep']
  surface   level + SURFACE (sheet: its own y); a carved body of a new map: level + SURFACE - its carve
  flood     FLOOD maps: the flooding bodies' water rises to FLOOD[k]['flooded'] and their mesh covers flood_cells
            (the core plus a height fill below that level), ps2_maps.md §16.8
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sdf  # noqa: E402
import terrain  # noqa: E402
import ps2fmt  # noqa: E402  (path set up by terrain)

NEW = (23, 24, 25, 26, 27)
CARVE = 260.0       # stock PC terrain - PS2 bed at interior wet vertices: median -251 to -272 (maps 4-20)
# The carve is the stock PC's *swimming* recipe: the character swims where water - ground > 150 (the double 150.0 at
# 0x724BC0; 0x4E3CCC floats the character, FUN_00501870 clamps ground to water - 150). Carved, the beds are 290
# deep and every river swims (user, Tong Gate 2026-12-18: "I swim (deep)"; on the PS2 it is shallow until the
# floodgate breaks). The PS2 STEP marks no deep water (every wet cell is 0xBB / 0x7B / 0x8B on all 28 maps, carved
# or not on the PC), so the PS2 water is the bed + SURFACE = 30 deep everywhere: wading, with splash footsteps
# (FUN_005785d0: material 4 for 0 < water - y <= 50). ps2_maps.md §16.
NEW_CARVE = {23: 0.0, 24: 0.0, 25: 250.0, 26: 0.0, 27: 0.0}   # per new map; 260.0 = the PC's swimmable rivers
# The carve's bank: the stock recipe drops the full depth inside one cell from the uncarved rim (45-71 degrees on
# Tong Gate's channel: units must climb it, and the horses already stick at steep banks, §18). CARVE_RAMP[k] = n
# carves the vertex n rings inside the rim by depth * min(1, ring / n): 2 gives 125 per cell (27-35 degrees, below
# the 38-degree slide even without the DLL's T-SLIDE).
CARVE_RAMP = {25: 2}
# Tong Gate (25) carves its flooding river (ps2_maps.md §16.8): on a FLOOD map only the flooding bodies are carved,
# and their dry water sits at the carved bed + SURFACE (8,000 - 250 + 30 = 7,780: still wading), so the flood can
# fill the lowered channel to the brim. Uncarved, the valley is flat: 402 of 473 cells bordering the old flooded
# mesh were 200-250 below its 8,280 top, so the risen sheet floated over the banks.
# The flood (Tong Gate's floodgate, ps2_maps.md §16). PS2 STEP 1169 is the dry map and 1174 the flooded one
# (step2: +1,229 wet PS2 cells, none lost). Only the bodies at `levels` flood (the 8,000 river; the 7,050 terrace
# and the PS2 lake stay, §16.7). `flooded`: the flooded water level. FUN_004c99e0 adds a rise to every water object
# (stock one value: S02 400, S12 500); here each flooding body's entries rise flooded - surface (8,100 - 7,780 = 320)
# and every other entry 0 (S26-FloodRise.bin, the DLL's X-FLOODRISE). flood_cells: the flooded mesh covers the
# core plus every cell with a corner below `flooded` that a 4-connected fill reaches from it, so no edge of the
# risen sheet lies above the ground, except at the falls: the fill does not enter cells with a corner below
# level - LEVEL_TOL (the cliffs down to the 7,050 terrace). The fill spills over the whole valley plain at 8,114
# (8,120: +11,244 cells): 8,100 keeps 14 units of margin over the SDF height step (about 3). `keep`: world
# rectangles (x0, z0, x1, z1) whose vertices are not carved: the floodgate (model 118 at 14,500 / 15,500: the
# flat unarmed gates at 7,920-7,980 and the armed gates' foot at 7,950 rest on the 7,999 ground) and the model
# 57 / 103 row across the river at x 16,000 (base 8,000), with one cell of margin; then the H-mesh footprints
# (snapped out to the vertex grid) of the props resting on the bed that the carve would leave hovering
# (`stage_wet.py props 25` lists them; it must report none): model 81 at (33500, 39000), (36000, 42000),
# (17500, 19000), (18500, 10500), (22500, 11500); models 81 / 96 / 97 at (44500-45837, 42305-43000) (with body 5,
# the 9-cell pool at the falls); model 96 at (41500, 43750); model 97 at (57524, 37724).
FLOOD = {25: {'entry': 1174, 'levels': (8000.0,), 'flooded': 8100.0,
              'keep': ((12500.0, 12500.0, 16500.0, 18750.0),
                       (32750.0, 38000.0, 33750.0, 39000.0), (35250.0, 41250.0, 36000.0, 42000.0),
                       (16750.0, 18000.0, 17500.0, 19000.0), (18750.0, 10500.0, 19500.0, 11000.0),
                       (22750.0, 11500.0, 23500.0, 12000.0), (44500.0, 41750.0, 47000.0, 43750.0),
                       (41000.0, 42750.0, 42000.0, 43750.0), (56750.0, 36500.0, 58000.0, 37750.0))}}
PROP_REST = 50.0    # `props`: a prop rests on the ground where its lowest H vertex in a cell is within this of it
SURFACE = 30.0      # stock water level - PS2 bed: +30 on 4, 8, 9, 11, 14, 20; +50 on 6, 10, 17
LEVEL_TOL = 60.0    # a cell belongs to a level when its bed is within this of it
LEVEL_MIN = 8       # PS2 cells at one height (10-unit bins) that make a level
BODY_MIN = 8        # smaller bodies (PS2 cells) are dropped: 2 x 2 pools on a sloped bed look wrong
BIT3_DILATE = 1     # PC cells
COVER = 3           # PC cells of water mesh beyond the core, where the terrain is below the surface


def ps2_wet(k, entry=None):
    """STEP of map k -> (w, h, wet) on the PS2 cell grid in PC row order (row 0 = PC rows 0-1)."""
    s = ps2fmt.load(entry if entry is not None else 1144 + k)
    assert s[:4] == b'STEP'
    w, h = struct.unpack_from('<HH', s, 4)
    g = s[16:16 + w * h]
    return w, h, [(g[(h - 1 - r) * w + c] & 0xF) == 0xB for r in range(h) for c in range(w)]


def _components(w, h, mask):
    lab = [-1] * (w * h)
    out = []
    for i in range(w * h):
        if not mask[i] or lab[i] >= 0:
            continue
        st, cur = [i], []
        lab[i] = len(out)
        while st:
            j = st.pop()
            cur.append(j)
            r, c = divmod(j, w)
            for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if 0 <= rr < h and 0 <= cc < w:
                    q = rr * w + cc
                    if mask[q] and lab[q] < 0:
                        lab[q] = len(out)
                        st.append(q)
        out.append(cur)
    return out


def _sheet_cover(k, w, h):
    """PS2 cells (PC row order) whose centre lies under a PS2 water sheet -> {cell: y}."""
    import stage_water
    out = {}
    for _gi, tris in stage_water.ps2_sheets(k):
        for t in tris:
            xs = [p[0] for p in t]
            zs = [p[2] for p in t]
            for r in range(max(0, int(min(zs) // 500)), min(h, int(max(zs) // 500) + 1)):
                for c in range(max(0, int(min(xs) // 500)), min(w, int(max(xs) // 500) + 1)):
                    if _inside((c + 0.5) * 500, (r + 0.5) * 500, t):
                        out[r * w + c] = t[0][1]
    return out


def _inside(px, pz, t):
    s = []
    for i in range(3):
        a, b = t[i], t[(i + 1) % 3]
        s.append((b[0] - a[0]) * (pz - a[2]) - (b[2] - a[2]) * (px - a[0]))
    return all(v >= 0 for v in s) or all(v <= 0 for v in s)


def bodies(k, ys, cx, cz, sheets=True):
    """ys: PC vertex heights (cx+1)*(cz+1), not carved (sdf_compile.ps2_heightfield). ->
    {'w', 'h', 'level': [PS2 cell -> body index or -1], 'bodies': [{'level', 'surface', 'sheet', 'cells'}],
     'wet': PS2 wet mask, 'slope': wet cells left without a level}"""
    w, h, wet = ps2_wet(k)
    assert (2 * w, 2 * h) == (cx, cz), ((w, h), (cx, cz))
    W = cx + 1
    bed = [min(ys[(2 * r + a) * W + 2 * c + b] for a in (0, 2) for b in (0, 2)) for r in range(h) for c in range(w)]
    cover = _sheet_cover(k, w, h) if sheets else {}
    assign = [None] * (w * h)       # (kind, value): ('sheet', y) or ('level', L)
    for i, y in cover.items():
        if wet[i]:
            assign[i] = ('sheet', y)
    for comp in _components(w, h, [wet[i] and assign[i] is None for i in range(w * h)]):
        hist = collections.Counter(int(round(bed[i] / 10.0)) * 10 for i in comp)
        levels = []
        for v, n in hist.most_common():
            if n < LEVEL_MIN:
                break
            if all(abs(v - L) > LEVEL_TOL for L in levels):
                levels.append(v)
        for i in comp:
            cand = [L for L in levels if abs(bed[i] - L) <= LEVEL_TOL]
            if cand:
                assign[i] = ('level', float(min(cand, key=lambda L: abs(bed[i] - L))))
    out_b, level = [], [-1] * (w * h)
    f = FLOOD.get(k)
    for key in sorted(set(a for a in assign if a), key=lambda a: (a[0], a[1])):
        for comp in _components(w, h, [assign[i] == key for i in range(w * h)]):
            if len(comp) < BODY_MIN:
                continue
            for i in comp:
                level[i] = len(out_b)
            sheet = key[0] == 'sheet'
            floods = bool(f) and not sheet and key[1] in f['levels']
            # carve: the new-map carve of this body (carve(B, ys, k)); 0 on the stock maps (validate: CARVE)
            cv = 0.0 if sheet or k not in NEW_CARVE or (f and not floods) else NEW_CARVE[k]
            surface = key[1] if sheet else key[1] + SURFACE - cv
            out_b.append({'level': key[1], 'surface': surface, 'sheet': sheet, 'cells': comp, 'carve': cv,
                          'floods': floods, 'rise': f['flooded'] - surface if floods else 0.0})
    slope = sum(1 for i in range(w * h) if wet[i] and level[i] < 0)
    return {'w': w, 'h': h, 'level': level, 'bodies': out_b, 'wet': wet, 'slope': slope, 'sheet_cells': set(cover),
            'k': k, 'ys': list(ys)}


def pc_core(B):
    """PS2-cell body labels -> PC cell labels (2 x 2 per PS2 cell), W x H list."""
    w, h = B['w'], B['h']
    W = 2 * w
    out = [-1] * (W * 2 * h)
    for r in range(h):
        for c in range(w):
            b = B['level'][r * w + c]
            if b >= 0:
                for a in (0, 1):
                    out[(2 * r + a) * W + 2 * c] = out[(2 * r + a) * W + 2 * c + 1] = b
    return out


def dilate_labels(W, H, lab, n):
    """Grow labels into unlabelled cells, n rings (8-neighbourhood), first label wins."""
    out = list(lab)
    for _ in range(n):
        nxt = list(out)
        for i, v in enumerate(out):
            if v >= 0:
                continue
            z, x = divmod(i, W)
            for dz in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    zz, xx = z + dz, x + dx
                    if 0 <= zz < H and 0 <= xx < W and out[zz * W + xx] >= 0:
                        nxt[i] = out[zz * W + xx]
                        break
                if nxt[i] >= 0:
                    break
        out = nxt
    return out


def opl2w_boxes(path):
    """World bboxes of a built S##-Opl2w.bin -> [(x0, z0, x1, z1, top y)] (FUN_00494070: pos + bbox; the entries
    written here have no rotation, so the world top +0x74 is pos.y + bmax.y)."""
    import stage_water
    p = stage_water.parse_opl2w(path if isinstance(path, bytes) else open(path, 'rb').read())   # or the bytes
    out = []
    for e in p['ents']:
        assert not any(e['rot'][:3]), 'rotated Opl2w entry: the axis-aligned bbox rule does not hold'
        out.append((e['pos'][0] + e['bmin'][0], e['pos'][2] + e['bmin'][2], e['pos'][0] + e['bmax'][0],
                    e['pos'][2] + e['bmax'][2], round(e['pos'][1] + e['bmax'][1])))
    return out


def grid_height(boxes, i, W):
    """FUN_00488b50 at the centre of PC cell i: the highest top of the bboxes over it, or None."""
    x, z = (i % W) * 250 + 125, (i // W) * 250 + 125
    hs = [b[4] for b in boxes if b[0] <= x <= b[2] and b[1] <= z <= b[3]]
    return max(hs) if hs else None


def bit3_labels(B, dilate=BIT3_DILATE, boxes=None):
    """-> PC cell body labels (-1 = dry) for BurnedCell bit 3: the core dilated. With boxes (opl2w_boxes of the built
    water), a cell whose lookup would return another height than its body's surface (a tile of a neighbouring body
    or of the sheet reaches over it; Tong Gate 64 cells, Ru Xu Kou 3) is left dry."""
    W, H = 2 * B['w'], 2 * B['h']
    lab = dilate_labels(W, H, pc_core(B), dilate)
    if boxes is not None:
        lab = [v if v >= 0 and grid_height(boxes, i, W) in (None, round(B['bodies'][v]['surface'])) else -1
               for i, v in enumerate(lab)]
    return lab


def bit3_cells(B, dilate=BIT3_DILATE, boxes=None):
    """-> PC cell mask (bytes 0/1) for BurnedCell bit 3 (see bit3_labels)."""
    return bytes(1 if v >= 0 else 0 for v in bit3_labels(B, dilate, boxes))


def carve(B, ys, k=None):
    """Lower the PC vertices inside non-sheet bodies by CARVE (in place); new map k: by each body's 'carve'
    (NEW_CARVE[k]; on a FLOOD map only the flooding bodies, and no vertex inside FLOOD[k]['keep']).
    -> number of vertices carved."""
    if k is None and not CARVE:
        return 0
    W, H = 2 * B['w'], 2 * B['h']
    core = pc_core(B)
    keep = FLOOD[k].get('keep', ()) if k in FLOOD else ()
    ramp = CARVE_RAMP.get(k, 1) if k is not None else 1
    todo = {}
    for R in range(1, H):
        for C in range(1, W):
            cells = (core[(R - 1) * W + C - 1], core[(R - 1) * W + C], core[R * W + C - 1], core[R * W + C])
            b = cells[0]
            if b >= 0 and all(v == b for v in cells) and not B['bodies'][b]['sheet']:
                depth = CARVE if k is None else B['bodies'][b]['carve']
                if not depth or any(x0 <= C * 250 <= x1 and z0 <= R * 250 <= z1 for x0, z0, x1, z1 in keep):
                    continue
                todo[(R, C)] = depth
    # ramp: a vertex r vertex rings (8-neighbourhood) inside the uncarved ones is carved depth * min(1, r / ramp)
    ring = {}
    if ramp > 1:
        front = [v for v in todo if any((v[0] + a, v[1] + c) not in todo for a in (-1, 0, 1) for c in (-1, 0, 1))]
        for v in front:
            ring[v] = 1
        r = 1
        while front and r < ramp:
            r += 1
            nxt = []
            for R, C in front:
                for a in (-1, 0, 1):
                    for c in (-1, 0, 1):
                        u = (R + a, C + c)
                        if u in todo and u not in ring:
                            ring[u] = r
                            nxt.append(u)
            front = nxt
    for (R, C), depth in todo.items():
        ys[R * (W + 1) + C] -= depth * min(1.0, ring.get((R, C), ramp) / float(ramp))
    return len(todo)


def water_cells(B, ys):
    """PC cells each body's water mesh covers: its core, grown COVER rings into cells that belong to no other body
    and whose lowest corner (ys: carved heights) is below the body's surface. A flooding body (FLOOD) does not
    grow: its mesh is flood_cells (its core plus the fill below the flooded level, which also covers the dry water
    in its carved channel). -> W x H labels."""
    W, H = 2 * B['w'], 2 * B['h']
    lab = pc_core(B)
    w = B['w']
    for _ in range(COVER):
        nxt = list(lab)
        for i, v in enumerate(lab):
            if v >= 0:
                continue
            z, x = divmod(i, W)
            if (z // 2) * w + x // 2 in B['sheet_cells']:   # under the PS2 sheet: its own mesh covers it
                continue
            lo = min(ys[(z + a) * (W + 1) + x + b] for a in (0, 1) for b in (0, 1))
            for zz, xx in ((z - 1, x), (z + 1, x), (z, x - 1), (z, x + 1)):
                if 0 <= zz < H and 0 <= xx < W and lab[zz * W + xx] >= 0:
                    b = lab[zz * W + xx]
                    if not B['bodies'][b].get('floods') and lo < B['bodies'][b]['surface']:
                        nxt[i] = b
                        break
        lab = nxt
    if any(b.get('floods') for b in B['bodies']):
        lab = [e if e >= 0 and v < 0 else v for v, e in zip(lab, _flood_fill(B, lab))]
    return lab


def flood_bodies(B, k):
    """-> the indices of the bodies of new map k that rise in the flood (FLOOD[k]['levels']); () without a flood."""
    return tuple(j for j, b in enumerate(B['bodies']) if FLOOD.get(k) and b.get('floods'))


def _cell_lo(ys, W, i):
    z, x = divmod(i, W)
    return min(ys[(z + a) * (W + 1) + x + b] for a in (0, 1) for b in (0, 1))


def _flood_fill(B, lab):
    """The cells a flooding body's water covers once risen, beyond its core: a 4-connected breadth-first fill from
    the core through cells with a corner below FLOOD[k]['flooded'] and none below level - LEVEL_TOL (a cliff
    down to a lower terrace: the falls), that no other body's mesh (lab) or the PS2 sheet covers. Uses the
    uncarved B['ys']: the carve lowers only vertices whose 4 cells are core cells, so no cell the fill tests
    changes. Every vertex on the edge of core + fill is then at or above the flooded level, except where the
    fill stopped at a cliff, another body or the sheet. -> W x H labels (-1 = none; core cells -1)."""
    W, H = 2 * B['w'], 2 * B['h']
    w = B['w']
    ys = B['ys']
    f = FLOOD[B['k']]
    core = pc_core(B)
    out = [-1] * (W * H)
    q = collections.deque(i for i, v in enumerate(core) if v >= 0 and B['bodies'][v]['floods'])
    seen = set(q)
    while q:
        i = q.popleft()
        b = core[i] if core[i] >= 0 else out[i]
        z, x = divmod(i, W)
        for zz, xx in ((z - 1, x), (z + 1, x), (z, x - 1), (z, x + 1)):
            j = zz * W + xx
            if not (0 <= zz < H and 0 <= xx < W) or j in seen or lab[j] >= 0 or \
                    (zz // 2) * w + xx // 2 in B['sheet_cells']:
                continue
            lo = _cell_lo(ys, W, j)
            if B['bodies'][b]['level'] - LEVEL_TOL <= lo < f['flooded']:
                seen.add(j)
                out[j] = b
                q.append(j)
    return out


def flood_cells(B):
    """-> W x H labels: the flooded water of the flooding bodies (core + _flood_fill; -1 elsewhere), as their
    meshes cover it (water_cells)."""
    return [v if v >= 0 and B['bodies'][v].get('floods') else -1 for v in water_cells(B, B['ys'])]


def flood_rises(B, k, boxes):
    """Per Opl2w entry (opl2w_boxes order): its rise in the flood. An entry rises when its top is the surface of a
    flooding body (the tops of Tong Gate's bodies are 7,080 / 7,780 / 8,500: distinct)."""
    rise = {round(B['bodies'][j]['surface']): B['bodies'][j]['rise'] for j in flood_bodies(B, k)}
    return [rise.get(b[4], 0.0) for b in boxes]


def bit3_labels_flood(B, k, dilate=BIT3_DILATE, boxes=None):
    """BurnedCell_2 bit 3 (read when the gimmick manager +0x74 == 2, FUN_00482d40): the dry core of every body plus
    the flooded cells (flood_cells), dilated, with the bbox lookup checked against the flooded tops (flooding
    bodies + their rise)."""
    W, H = 2 * B['w'], 2 * B['h']
    core = pc_core(B)
    ext = flood_cells(B) if FLOOD.get(k) else [-1] * (W * H)
    lab = dilate_labels(W, H, [c if c >= 0 else e for c, e in zip(core, ext)], dilate)
    if boxes is not None:
        rs = flood_rises(B, k, boxes)
        up = [b[:4] + (b[4] + round(r),) for b, r in zip(boxes, rs)]
        lab = [v if v >= 0 and grid_height(up, i, W) in (
            None, round(B['bodies'][v]['surface'] + B['bodies'][v]['rise'])) else -1 for i, v in enumerate(lab)]
    return lab


def carve_props(k):
    """Props of the built layout (ps2_KK/S##-Opl2.bin + ModelH) that the carve leaves hovering: per PC cell holding H
    vertices of a placement and touching a carved vertex, the lowest such vertex was within PROP_REST of the
    uncarved ground and is more than PROP_REST above the carved one. -> [(placement, model, (x, y, z), cells)]"""
    import math
    import pc_stage
    import stage_water
    B, cx, cz, ys = new_map(k)
    W = cx
    yc = list(ys)
    carve(B, yc, k)
    cut = set(i for i in range(len(ys)) if yc[i] != ys[i])
    if not cut:
        return []
    od = stage_water.out_dir(k)
    rd = lambda s: open(os.path.join(od, 'S%02d-%s' % (k + 1, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    packH = pc_stage.kldm(rd('ModelH.bin'))[1]
    G = stage_water.G

    def rot_y(ry):
        c, s = math.cos(ry), math.sin(ry)
        return lambda x, y, z: (x * c + z * s, y, -x * s + z * c)
    out = []
    for qi, q in enumerate(opl['places']):
        R = rot_y(q[5])
        low = {}
        for part, sc, rot, pp in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            h = pc_stage.sec4_lods(opl['sec4'][part])[0]
            if h < 0:
                continue
            Rp = rot_y(rot[1])
            s = G.sections(G.parse(packH[h]))
            for vb, lay in zip(s[0x10004], s[0x10005]):
                for v in G.decode_vertices(vb, lay):
                    p = v[(0, 0)]
                    x, y, z = Rp(p[0] * sc[0], p[1] * sc[1], p[2] * sc[2])
                    x, y, z = R(x + pp[0], y + pp[1], z + pp[2])
                    key = (int((x + q[0]) // 250), int((z + q[2]) // 250))
                    low[key] = min(low.get(key, 1e30), y + q[1])
        hov = 0
        for (c, r), y in low.items():
            vs = [(r + a) * (W + 1) + c + b for a in (0, 1) for b in (0, 1)]
            if 0 <= c < W and 0 <= r < cz and any(v in cut for v in vs) and \
                    y - min(ys[v] for v in vs) <= PROP_REST < y - min(yc[v] for v in vs):
                hov += 1
        if hov:
            out.append((qi, q[9], tuple(q[:3]), hov))
    return out


def new_map(k, ys=None):
    """Bodies of new map k from the uncarved PS2 heights. -> (B, cx, cz, ys uncarved)"""
    import sdf_compile
    if ys is None:
        cx, cz, ys = sdf_compile.ps2_heightfield(k)
    else:
        cx, cz = 2 * (terrain.ps2_part0(k)['cx']), 2 * (terrain.ps2_part0(k)['cz'])
    return bodies(k, ys, cx, cz), cx, cz, ys


# ---------------------------------------------------------------- validation on the shared maps
def _stock_water_objs(k):
    import stage_water
    p = os.path.join(sdf.ROOT, 'extracted', 'pc', 'stage', 'obj', 'S%02d-Opl2w.bin' % k)
    if not os.path.exists(p):
        return []
    ow = stage_water.parse_opl2w(open(p, 'rb').read())
    return [(e['pos'][0] + e['bmin'][0], e['pos'][2] + e['bmin'][2], e['pos'][0] + e['bmax'][0],
             e['pos'][2] + e['bmax'][2], e['bmax'][1]) for e in ow['ents']]


def _pct(a, q):
    a = sorted(a)
    return a[min(len(a) - 1, int(q * len(a)))] if a else float('nan')


def validate(maps=(2, 3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 16, 17, 20)):
    import sdf_compile
    import stage_cells
    print('Shared maps: the rules applied to the PS2 data, scored against the stock PC files.')
    print('map | wet PS2 cells, slope | bodies | bit3 P/R d0 | d1 | d2 | carve: PC-PS2 at carved vertices p10/50/90'
          ' | at wet uncarved | water obj - surface p10/50/90 (core cells)')
    tot = collections.Counter()
    for k in maps:
        cx, cz, ys = sdf_compile.ps2_heightfield(k)
        B = bodies(k, ys, cx, cz, sheets=False)
        W, H = cx, cz
        _, _, bc = stage_cells.stock(k, 'BurnedCell')
        st = sdf.load(sdf.stock_path(k))
        assert (st.L['cells_x'], st.L['cells_z']) == (W, H)
        pc = [v * st.L['hscale'] for v in st.heights]
        pr = []
        for d in (0, 1, 2):
            m = bit3_cells(B, d)
            tp = sum(1 for i in range(W * H) if m[i] and bc[i] & 8)
            pr.append((tp / max(1, sum(m)), tp / max(1, sum(1 for v in bc if v & 8))))
            tot['tp%d' % d] += tp
            tot['pos%d' % d] += sum(m)
        tot['ref'] += sum(1 for v in bc if v & 8)
        cy = list(ys)
        carve(B, cy)
        dc = [pc[i] - ys[i] for i in range(len(ys)) if cy[i] != ys[i]]
        core = pc_core(B)
        dn = []
        for R in range(H + 1):
            for C in range(W + 1):
                i = R * (W + 1) + C
                if cy[i] == ys[i] and any(0 <= R - a < H and 0 <= C - b < W and core[(R - a) * W + C - b] >= 0
                                          for a in (0, 1) for b in (0, 1)):
                    dn.append(pc[i] - ys[i])
        objs = _stock_water_objs(k)
        dw = []
        for i, b in enumerate(core):
            if b < 0:
                continue
            z, x = divmod(i, W)
            px, pz = (x + 0.5) * 250, (z + 0.5) * 250
            lv = [o[4] for o in objs if o[0] <= px <= o[2] and o[1] <= pz <= o[3]]
            if lv:
                dw.append(max(lv) - B['bodies'][b]['surface'])
        tot['dw_ok'] += sum(1 for v in dw if abs(v) <= 30)
        tot['dw_n'] += len(dw)
        print('%2d | %d, %d | %d | %.2f/%.2f | %.2f/%.2f | %.2f/%.2f | %s (%d) | %s | %s' % (
            k, sum(B['wet']), B['slope'], len(B['bodies']), pr[0][0], pr[0][1], pr[1][0], pr[1][1], pr[2][0], pr[2][1],
            '/'.join('%.0f' % _pct(dc, q) for q in (.1, .5, .9)), len(dc),
            '/'.join('%.0f' % _pct(dn, q) for q in (.1, .5, .9)),
            '/'.join('%.0f' % _pct(dw, q) for q in (.1, .5, .9))))
    for d in (0, 1, 2):
        print('pooled bit 3, dilation %d: precision %.3f recall %.3f' % (
            d, tot['tp%d' % d] / tot['pos%d' % d], tot['tp%d' % d] / tot['ref']))
    print('core cells whose stock water object is within 30 of the predicted surface: %d / %d (%.3f)' % (
        tot['dw_ok'], tot['dw_n'], tot['dw_ok'] / max(1, tot['dw_n'])))


def report(ks):
    for k in ks:
        B, cx, cz, ys = new_map(k)
        free = None
        try:
            import stage_cells
            _, _, ne = stage_cells.read_celbin(os.path.join(stage_cells.out_dir(k), 'stage%02d-NoEnter.celbin' % (k + 1)))
            free = ne
        except OSError:
            pass
        core = pc_core(B)
        print('k=%d: wet PS2 cells %d, slope (no level) %d, bodies %d' % (k, sum(B['wet']), B['slope'], len(B['bodies'])))
        for j, b in enumerate(B['bodies']):
            cells = [i for i, v in enumerate(core) if v == j]
            nfree = sum(1 for i in cells if free and free[i] != 1) if free else -1
            xs = [i % cx for i in cells]
            zs = [i // cx for i in cells]
            print('  body %d: %s level %.0f surface %.0f, PS2 cells %d, PC cells %d (NoEnter-free %d), x %d-%d z %d-%d' % (
                j, 'sheet' if b['sheet'] else 'bed', b['level'], b['surface'], len(b['cells']), len(cells), nfree,
                min(xs), max(xs), min(zs), max(zs)))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'report'
    if cmd == 'validate':
        validate()
    elif cmd == 'report':
        report([int(x) for x in a[1:]] or NEW)
    elif cmd == 'props':
        bad = 0
        for k in [int(x) for x in a[1:]] or NEW:
            hv = carve_props(k)
            bad += len(hv)
            print('k=%d: %d props left hovering by the carve%s' % (k, len(hv), ''.join(
                '\n  placement %d model %d at (%.0f, %.0f, %.0f): %d cells' % ((p, m) + xyz + (n,)) for p, m, xyz, n in hv)))
        sys.exit(1 if bad else 0)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
