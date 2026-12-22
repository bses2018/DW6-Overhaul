"""PC per-map cell files for the PS2-only maps 23-27 (PC maps 24-28): decode, derive, validate.

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I stage_cells.py build [K ...] [--out DIR] [--obj DIR] [--sdf FILE]
                                                write the six cell files (+ S26-step2.bin, S26_2-*) into
                                                extracted/port/stage_maps/ps2_KK/   (default: 23-27), or into DIR;
                                                --obj: the folder with S##-Opl2 / Coll / Opl2w (one K), --sdf: its SDF
    python -I stage_cells.py validate stock     every rule against the 23 stock maps (numbers for §9)
    python -I stage_cells.py validate new       sanity checks of the written files on maps 23-27
    python -I stage_cells.py validate burned    the BurnedCell object-collision rule against the 23 stock maps
    python -I stage_cells.py validate slop      the PS2 slop grid (1116+k) against stock SlopeCell (ps2_maps.md §18)
    python -I stage_cells.py validate decks     the ship-deck rule (deck_cells) on the stock maps with type-159 decks

File formats (docs/re/ps2_maps.md §9; loader FUN_004825e0, cell struct at DAT_0075c440):
  stageNN-NoEnter.celbin    u16 w, u16 h, u8 code[w*h]   struct +0x00, archive 0x281+map
  stageNN-SoukaArea.celbin  same                          struct +0x04, archive 0x2AF+map (0 = special, 1 = normal)
  S##-SlopeCell.bin         same                          struct +0x08, archive 0x2DF+map
  S##-BurnedCell.bin        u8 bits[w*h], no header       struct +0x10, archive 0x2C6+map
  S##-step.bin              "PETS", u16 w, u16 h, 8 zero, u8 code[w*h]   struct +0x18, archive 0x2F8+map
  stageNN-Slope.celbin      same layout as NoEnter; archive 0x298+map is never loaded by the exe
Grid: cell (x, z) = (floor(x / 250), floor(z / 250)), row-major, rows = +z (the SDF cell grid; w, h
are the SDF cells). Walk codes (FUN_004828e0 / FUN_00482b00; lx, lz = position inside the cell, 0-250):
  0 free, 1 blocked, 2 blocked if lx <= lz, 3 blocked if lx > lz, 4 blocked if lx + lz < 250,
  5 blocked if lx + lz >= 250.
PS2 source of the walk codes: geometry entry 1032+k part 0, vertex record byte 23 (the last rgba
byte) & 0x7F of vertex (r, c) is the code of PS2 cell (r, c), in the same lx/lz sense once rows are
flipped; one PS2 cell becomes the 2x2 PC pattern UP[code].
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

ROOT = sdf.ROOT
PC_CELL = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'cell')
SDF_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf')
MAPS_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
NEW = (23, 24, 25, 26, 27)

# PS2 cell code -> PC 2x2 codes in the order (dr, dc) = (0,0), (0,1), (1,0), (1,1), rows = +z_pc.
# Each half code becomes the same half code at 2x scale: the two sub-cells on the diagonal keep it,
# the other two are fully blocked / free.
UP = {0: (0, 0, 0, 0), 1: (1, 1, 1, 1), 2: (2, 0, 1, 2), 3: (3, 1, 0, 3), 4: (1, 4, 4, 0), 5: (0, 5, 5, 1)}
SLOPE_T = 160.0      # relief rule for SlopeCell, fitted on stock (§9); not used by build (see build())
# SlopeCell = NoEnter | the PS2 `slop` grid (1116+k), the stock recipe (ps2_maps.md §18: free cells, P(stock SC | slop)
# 0.92, P(slop | stock SC) 0.83). It goes with the DLL's T-SLIDE (no 38-degree slide on maps 24-28, §18.4): with
# T-SLIDE and SlopeCell = NoEnter nothing slid at all, and every cliff could be walked and ridden up (§22).
# SLOP_SHORE: slop is dropped within this many cells of wading water (BurnedCell bit 3). The banks are where the
# horse stuck (§18); with 2 or more, every map keeps the shoreline exits it has with no slide cells at all.
# No angle rule on top: outside the shore band, the free cells of 55 degrees or more that slop leaves out lie under
# object floors (BurnedCell bit 1) but for 0-6 cells per map, and flagging those cuts He Bei's stairs (942 cells
# with three base points leave the main region).
SLOPECELL_SLOP = True
SLOP_SHORE = 3
# Walkway maps (sdf_compile.DECK_FILL, S27; §22 round 2): the PS2 has no ground under and around the converted
# walkways, so `slop` cannot flag the steep ground the compiler builds there (the step between the road-level
# apron and the deck-flush fill, mostly under the model's faces). Free cells with a filled vertex or a vertex under
# the model, within DECK_SLIDE_R cells of the model, of DECK_SLIDE_DEG or more (steeper triangle), become slide
# cells; the shore band stays out.
# WRONG, and off (DECK_SLIDE_ADD, section 22.9): "a unit on the deck is not affected" does not hold. A SlopeCell code
# is a 2D movement blocker with the same edge tests as NoEnter for every action whose row lacks 0x4000 / 0x8000
# (FUN_004d8c90 -> FUN_004ad220 -> FUN_00482820 / FUN_00482880 -> FUN_004832e0), whatever the unit stands on. The
# round-2 cells under the decks were the "invisible barrier" on the bridges. Only the clearing half stays on.
# FLOOR_COVER (section 22.9): stock maps 1-22 carry no slide code on a cell that lies wholly under a walkable
# tri-mesh floor (39 of 11,613 steep cells, against 93% in the open), so build() clears those (floor_cover_clear).
DECK_SLIDE_ADD = False
FLOOR_COVER = False   # off (2026-12-22): it clears 2 S27 cells and was never shipped; the installed, played
                      # S27-SlopeCell 41ee0d0c is the cold build with it off (it clears nothing on 23, 24, 25, 27)
FLOOR_COVER_SAMPLE = 5      # sample points per cell edge
FLOOR_COVER_NY = 0.8        # walkable floor triangle: unit normal y
FLOOR_COVER_RISE = 60.0     # ... and this far above the terrain at the sample point
DECK_SLIDE_R = 3
DECK_SLIDE_DEG = 45.0
DECK_LEVEL_RELIEF = 45.0    # a slide cell with a filled vertex and less relief than this (10 degrees) is cleared
DECK_SLIDE_RELIEF = 250.0   # cells with no filled vertex (genuine ground under the model) need this relief too
# PS2-only STEP codes (absent from all 23 PC step files) -> their most common PC code on the shared maps
STEP_REMAP = {0xBB: 0x00, 0x7B: 0x70, 0x8B: 0x82}


def out_dir(k):
    return os.path.join(MAPS_DIR, 'ps2_%02d' % k)


# ---------------------------------------------------------------- BurnedCell: object-collision gates
# The object-collision queries of the exe first test a BurnedCell bit and skip the object hash (DAT_00760d3c,
# filled by FUN_004b0d30 from FUN_00493610's Opl2 / Coll parts) when it is clear:
#   bit 1 (0x02), FUN_00482d40 with ECX = 1 at the query point: floor / height on objects (0x41af9e ->
#        FUN_004b24b0; 0x41b09e / 0x42d045 / 0x4635b1 / 0x463779 / 0x4d91f0 / 0x584cad -> FUN_004b1070)
#   bit 2 (0x04), FUN_00482e10 with arg 2 (both end cells of the move): wall push (FUN_004b17c0 at 0x4b1898;
#        FUN_00484970 at 0x48498a -> FUN_004b1ec0)
#   bit 2 or 1 on any cell along a segment (FUN_00483140): segment casts FUN_00485de0 -> FUN_004b26e0 and
#        FUN_00486070 -> FUN_004b2100
# (FUN_004b1470, called at 0x52df5d / 0x52fefe, has no gate; its use is not traced.) So an all-zero BurnedCell
# turns every prop into a ghost: walk-through walls, no standing on bridges or stairs.
# Rule: every placed Coll part that FUN_00493610 inserts into the hash (sec5 type row +0x10 or +0x14 != 0) marks
# bit 2 on every cell under any of its triangles and bit 1 under its |n.y| > 0.5 triangles (cell = floor(x / 250),
# floor(z / 250)), dilated by BURN_DILATE cells so the gate is open before a prop is reached. A spare bit costs one
# hash probe; a missing one makes a ghost. Against the 23 stock maps (validate burned): bit 1 P 0.91 / R 0.85
# pooled at dilation 0, R 0.96 at dilation 1; bit 2 P 0.85 at dilation 0 (stock bit 2 also covers ground away
# from any Coll, so its recall stays at 0.42-0.64). Bit 3 (water) comes from stage_wet (PS2 STEP 0x?B cells,
# §13). Bit 4 (0x10) gates FUN_00485170 (0x485192), the weapon / arrow hit query on breakable objects (melee
# FUN_0051d2e0, shots FUN_004fbbc0): with it clear, camp doors and stage gates cannot be damaged (§15). Rule: cells
# under the Coll triangles of parts whose sec5 type row +0x2C != 0 (destructible), dilated like bits 1 and 2;
# stock R 1.000 on all 23 maps at dilation 1 (P 0.54; P 0.99 / R 0.59 at dilation 0). Bits 6 and 7 stay 0: 7 makes
# FUN_004b1070 return its first hit instead of the highest; 6 (FUN_004b12c0) gates a query whose use is not traced.
BURN_FLOOR = 0x02
BURN_WALL = 0x04
BURN_WATER = 0x08    # maps 24-28 only: stage_wet.bit3_cells (stock P 0.83 / R 0.79 at dilation 1; §13)
BURN_BREAK = 0x10    # destructible parts (type row +0x2C != 0): FUN_00485170's hit gate (§15)
BURN_DILATE = 1


def _strip_tris(idx):
    out = []
    for i in range(2, len(idx)):
        a, b, c = idx[i - 2], idx[i - 1], idx[i]
        if len({a, b, c}) == 3:
            out.append((a, b, c) if i % 2 == 0 else (b, a, c))
    return out


def _colk_world_tris(e, xf):
    nv, ni, _, _, _, ov, oi, _ = struct.unpack_from('<8I', e, 0)
    vs = [xf(*struct.unpack_from('<3f', e, ov + 16 * i)) for i in range(nv)]
    return [(vs[a], vs[b], vs[c]) for a, b, c in _strip_tris(struct.unpack_from('<%dH' % ni, e, oi))]


def _rot_y(ry):
    """PC placement / part rotation (FUN_0048ec80 / FUN_0048b0e0; x and z rotation are 0 on every stock part).
    This sense matches the stock BurnedCell footprints (S01 bit 1 recall 0.94 against 0.67 for the other)."""
    import math
    c, s = math.cos(ry), math.sin(ry)
    return lambda x, y, z: (x * c + z * s, y, -x * s + z * c)


def object_footprint(obj_dir, nn):
    """-> (floor cells, all cells, breakable cells): sets of (cx, cz) covered by the placed Coll triangles of map nn
    whose part type has sec5 row +0x10 or +0x14 != 0 (the FUN_00493610 hash-insert test); the third set covers the
    parts whose type row has +0x2C != 0 (destructible). obj_dir holds S##-Opl2.bin and S##-Coll.bin."""
    import math
    import pc_stage
    rd = lambda s: open(os.path.join(obj_dir, 'S%02d-%s' % (nn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    ents = pc_stage.colk_split(rd('Coll.bin'))
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    ntype = struct.unpack_from('<I', s5, o)[0]
    walk = [struct.unpack_from('<2i', s5, o + 4 + 100 * t + 0x10) != (0, 0) for t in range(ntype)]
    brk = [struct.unpack_from('<i', s5, o + 4 + 100 * t + 0x2C)[0] != 0 for t in range(ntype)]
    floor, every, breakable = set(), set(), set()
    for q in opl['places']:
        R = _rot_y(q[5])
        for part, sc, rot, pp in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            c, t = pc_stage.sec4_lods(opl['sec4'][part])[3:]
            if c < 0 or not (walk[t] or brk[t]):
                continue
            assert abs(rot[0]) < 1e-6 and abs(rot[2]) < 1e-6, (nn, part, rot)
            Rp = _rot_y(rot[1])

            def xf(x, y, z, Rp=Rp, sc=sc, pp=pp, R=R, q=q):
                x, y, z = Rp(x * sc[0], y * sc[1], z * sc[2])
                x, y, z = R(x + pp[0], y + pp[1], z + pp[2])
                return x + q[0], y + q[1], z + q[2]
            for A, B, C in _colk_world_tris(ents[c], xf):
                ux, uy, uz = B[0] - A[0], B[1] - A[1], B[2] - A[2]
                vx, vy, vz = C[0] - A[0], C[1] - A[1], C[2] - A[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                flat = abs(ny) > 0.5 * (math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0)
                span = max(math.hypot(ux, uz), math.hypot(vx, vz), math.hypot(C[0] - B[0], C[2] - B[2]))
                n = int(span / 50.0) + 1  # sample every <= 50 units (cells are 250)
                cells = set()
                for i in range(n + 1):
                    for j in range(n + 1 - i):
                        x = A[0] + (i * ux + j * vx) / n
                        z = A[2] + (i * uz + j * vz) / n
                        cells.add((int(math.floor(x / 250.0)), int(math.floor(z / 250.0))))
                if brk[t]:
                    breakable |= cells
                if not walk[t]:
                    continue
                every |= cells
                if flat:
                    floor |= cells
    return floor, every, breakable


def burned_cells(W, H, obj_dir, nn, dilate=BURN_DILATE, flood=False):
    """-> bytes(W * H): BurnedCell with the object-collision gate bits (see above). flood: S##_2-BurnedCell.bin,
    the flooded state's bit 3 (stage_wet.bit3_labels_flood; ps2_maps.md §16); the other bits are the same."""
    floor, every, breakable = object_footprint(obj_dir, nn)
    out = bytearray(W * H)
    for cells, bit in ((floor, BURN_FLOOR), (every, BURN_WALL), (breakable, BURN_BREAK)):
        for x0, z0 in cells:
            for z in range(max(0, z0 - dilate), min(H, z0 + dilate + 1)):
                for x in range(max(0, x0 - dilate), min(W, x0 + dilate + 1)):
                    out[z * W + x] |= bit
    if nn - 1 in NEW:  # bit 3 = water (FUN_00485210): the PS2 wet cells of the levelled bodies (stage_wet, §13)
        import stage_wet
        B = stage_wet.new_map(nn - 1)[0]
        ow = os.path.join(obj_dir, 'S%02d-Opl2w.bin' % nn)   # stage_water.py's output: build it first
        boxes = stage_wet.opl2w_boxes(ow) if os.path.exists(ow) else None
        if flood:
            wet = bytes(1 if v >= 0 else 0 for v in stage_wet.bit3_labels_flood(B, nn - 1, boxes=boxes))
        else:
            wet = stage_wet.bit3_cells(B, boxes=boxes)
        assert len(wet) == W * H
        for i, v in enumerate(wet):
            if v:
                out[i] |= BURN_WATER
    return bytes(out)


# ---------------------------------------------------------------- ship decks (docs/re/tong_gate.md §4)
# Stock Chi Bi's seven decks (S07 model 140, deck part type 159) are NoEnter 0 and SlopeCell 0 on every cell, while the
# PS2 walk codes block a one-cell edge ring and the cabin (122-137 of 361 cells per deck); the PC relies on the object
# walls instead (railings type 160, cabin walls type 158, BurnedCell bits 1 / 2). The new maps copy the PS2 codes. Rule:
# on the maps in DECK_CLEAR, inside the floor outline of each type-159 deck placement, NoEnter and SlopeCell become 0 on
# the cells that object floor at deck height covers completely (DECK_SAMPLE^2 points per cell; floor = the flat Coll
# triangles of parts whose type row +0x14 != 0, the test of FUN_004b1070, the character ground query at 0x4d91f0).
# On S26 that is the cabin block, 96 cells per deck. The partly covered edge ring keeps its PS2 code: past it is a
# 1,150 drop into the NoEnter-blocked docks basin (Chi Bi's decks drop into open, walkable river), and the railings
# have gaps. Floorless cells keep theirs too (S26: the 500-unit gap between the deck frame and the cabin plate).
DECK_TYPE = 159
DECK_CLEAR = (25,)   # S26 Tong Gate. Not S24 Jiang Dong (k 23): its PS2 codes block its four decks whole.
DECK_BAND = 100.0    # floor heights accepted around the deck placement's y
DECK_SAMPLE = 10     # sample points per cell edge (25 units apart)


def _placed_floor_tris(obj_dir, nn):
    """-> [(placement index, placement y, part type, (A, B, C) world)] for the flat (|n.y| > 0.5) Coll triangles of the
    parts whose type row +0x14 != 0 (floors for FUN_004b1070)."""
    import math
    import pc_stage
    rd = lambda s: open(os.path.join(obj_dir, 'S%02d-%s' % (nn, s)), 'rb').read()  # noqa: E731
    opl = pc_stage.parse_opl2(rd('Opl2.bin'))
    ents = pc_stage.colk_split(rd('Coll.bin'))
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    ntype = struct.unpack_from('<I', s5, o)[0]
    floor_t = [struct.unpack_from('<i', s5, o + 4 + 100 * t + 0x14)[0] != 0 for t in range(ntype)]
    out = []
    for qi, q in enumerate(opl['places']):
        R = _rot_y(q[5])
        for part, sc, rot, pp in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            c, t = pc_stage.sec4_lods(opl['sec4'][part])[3:]
            if c < 0 or not floor_t[t]:
                continue
            Rp = _rot_y(rot[1])

            def xf(x, y, z, Rp=Rp, sc=sc, pp=pp, R=R, q=q):
                x, y, z = Rp(x * sc[0], y * sc[1], z * sc[2])
                x, y, z = R(x + pp[0], y + pp[1], z + pp[2])
                return x + q[0], y + q[1], z + q[2]
            for A, B, C in _colk_world_tris(ents[c], xf):
                ux, uy, uz = B[0] - A[0], B[1] - A[1], B[2] - A[2]
                vx, vy, vz = C[0] - A[0], C[1] - A[1], C[2] - A[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                if abs(ny) > 0.5 * (math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0):
                    out.append((qi, q[1], t, (A, B, C)))
    return out


def _tri_y(T, x, z):
    """Height of triangle T at (x, z), or None outside it (XZ barycentric, edges included)."""
    A, B, C = T
    d = (B[2] - C[2]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[2] - C[2])
    if abs(d) < 1e-9:
        return None
    a = ((B[2] - C[2]) * (x - C[0]) + (C[0] - B[0]) * (z - C[2])) / d
    b = ((C[2] - A[2]) * (x - C[0]) + (A[0] - C[0]) * (z - C[2])) / d
    if a < -1e-6 or b < -1e-6 or a + b > 1 + 1e-6:
        return None
    return a * A[1] + b * B[1] + (1 - a - b) * C[1]


def deck_cells(obj_dir, nn):
    """-> (set of (cx, cz) fully covered by deck-level floor inside the type-159 deck outlines, number of decks)."""
    tris = _placed_floor_tris(obj_dir, nn)
    decks = {}    # placement index -> [y, x0, z0, x1, z1] of its deck-floor triangles
    for qi, y, t, T in tris:
        if t == DECK_TYPE:
            b = decks.setdefault(qi, [y, 1e30, 1e30, -1e30, -1e30])
            b[1:] = [min(b[1], *(p[0] for p in T)), min(b[2], *(p[2] for p in T)),
                     max(b[3], *(p[0] for p in T)), max(b[4], *(p[2] for p in T))]
    outlines = [(b[0], b[1:]) for _, b in sorted(decks.items())]
    by_cell = collections.defaultdict(list)
    for _, _, _, T in tris:
        x0, z0 = min(p[0] for p in T), min(p[2] for p in T)
        x1, z1 = max(p[0] for p in T), max(p[2] for p in T)
        for cx in range(int(x0 // 250), int(x1 // 250) + 1):
            for cz in range(int(z0 // 250), int(z1 // 250) + 1):
                by_cell[(cx, cz)].append(T)
    out = set()
    step = 250.0 / DECK_SAMPLE
    for y, (x0, z0, x1, z1) in outlines:
        for cx in range(int(x0 // 250), int(x1 // 250) + 1):
            for cz in range(int(z0 // 250), int(z1 // 250) + 1):
                cand = by_cell.get((cx, cz), ())
                full = True
                for i in range(DECK_SAMPLE):
                    for j in range(DECK_SAMPLE):
                        x, z = cx * 250 + (i + 0.5) * step, cz * 250 + (j + 0.5) * step
                        if not (x0 <= x <= x1 and z0 <= z <= z1) or not any(
                                h is not None and abs(h - y) <= DECK_BAND for h in (_tri_y(T, x, z) for T in cand)):
                            full = False
                            break
                    if not full:
                        break
                if full:
                    out.add((cx, cz))
    return out, len(outlines)


# ---------------------------------------------------------------- readers / writers
def read_celbin(path):
    d = open(path, 'rb').read()
    w, h = struct.unpack_from('<HH', d, 0)
    assert len(d) == 4 + w * h, path
    return w, h, d[4:]


def read_step(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'PETS' and d[8:16] == bytes(8), path
    w, h = struct.unpack_from('<HH', d, 4)
    assert len(d) == 16 + w * h
    return w, h, d[16:]


def celbin(w, h, cells):
    assert len(cells) == w * h
    return struct.pack('<HH', w, h) + bytes(cells)


def stepbin(w, h, cells):
    assert len(cells) == w * h
    return b'PETS' + struct.pack('<HH', w, h) + bytes(8) + bytes(cells)


def stock(k, kind):
    """kind: NoEnter, Slope, SoukaArea (celbin), SlopeCell, step, BurnedCell -> (w, h, bytes)"""
    if kind in ('NoEnter', 'Slope', 'SoukaArea'):
        return read_celbin(os.path.join(PC_CELL, 'stage%02d-%s.celbin' % (k, kind)))
    if kind == 'SlopeCell':
        return read_celbin(os.path.join(PC_CELL, 'S%02d-SlopeCell.bin' % k))
    if kind == 'step':
        return read_step(os.path.join(PC_CELL, 'S%02d-step.bin' % k))
    d = open(os.path.join(PC_CELL, 'S%02d-BurnedCell.bin' % k), 'rb').read()
    w, h, _ = read_celbin(os.path.join(PC_CELL, 'stage%02d-NoEnter.celbin' % k))
    return w, h, d


# ---------------------------------------------------------------- derivations
def ps2_walk(k):
    """PS2 part-0 vertex alpha & 0x7F -> PC NoEnter codes. -> (w, h, bytearray, unknown-code count)"""
    p = terrain.ps2_part0(k)
    cx, cz = p['cx'], p['cz']
    nx = cx + 1
    W, H = 2 * cx, 2 * cz
    out = bytearray(W * H)
    unknown = 0
    for r in range(cz):
        R0 = (cz - 1 - r) * 2
        for c in range(cx):
            code = p['recs'][r * nx + c][2][3] & 0x7F
            if code not in UP:
                unknown += 1
                code = 1
            u = UP[code]
            C0 = 2 * c
            out[R0 * W + C0] = u[0]
            out[R0 * W + C0 + 1] = u[1]
            out[(R0 + 1) * W + C0] = u[2]
            out[(R0 + 1) * W + C0 + 1] = u[3]
    return W, H, out, unknown


def ps2_slop(k):
    """PS2 `slop` (geometry entry 1116+k) -> PC SlopeCell codes (w, h, bytearray). Layout: 'slop', u32 1, u32 w, u32 h,
    then w/2 bytes per PS2 row, two cells per byte: code = (byte >> 3 * (col & 1)) & 7 (bits 6-7 are 0 on all 28 maps).
    Reader: PS2 0x34eb20 (via the cell struct at gp-0x7438, +0 = 1116+k, built by 0x34ee70), called by the ground query
    0x19ca00, whose terrain flag (+0x4e8, the PC's +0x1e8) is code-blocked-at-the-point; the codes are the walk codes
    of FUN_00482b00 at 500-unit cells. Same row flip and 2x pattern (UP) as ps2_walk."""
    s = ps2fmt.load(1116 + k)
    assert s[:4] == b'slop', k
    one, w, h = struct.unpack_from('<III', s, 4)
    g = s[16:]
    assert one == 1 and len(g) == w * h // 2, (k, one, w, h, len(g))
    W, H = 2 * w, 2 * h
    out = bytearray(W * H)
    for r in range(h):
        R0 = (h - 1 - r) * 2
        for c in range(w):
            code = (g[r * (w // 2) + c // 2] >> (3 * (c & 1))) & 7
            u = UP.get(code, (1, 1, 1, 1))
            C0 = 2 * c
            out[R0 * W + C0] = u[0]
            out[R0 * W + C0 + 1] = u[1]
            out[(R0 + 1) * W + C0] = u[2]
            out[(R0 + 1) * W + C0 + 1] = u[3]
    return W, H, out


def cell_relief(W, H, y):
    """y = (W+1)*(H+1) world heights, row-major (row = +z). -> per cell max - min of its 4 corners."""
    out = [0.0] * (W * H)
    for z in range(H):
        j0 = z * (W + 1)
        for x in range(W):
            j = j0 + x
            a, b, c, d = y[j], y[j + 1], y[j + W + 1], y[j + W + 2]
            out[z * W + x] = max(a, b, c, d) - min(a, b, c, d)
    return out


def sdf_heights(s):
    hs = s.L['hscale']
    return s.L['cells_x'], s.L['cells_z'], [v * hs for v in s.heights]


def slopecell(noenter, relief, t=SLOPE_T):
    out = bytearray(noenter)
    for i, v in enumerate(noenter):
        if v == 0 and relief[i] > t:
            out[i] = 1
    return out


def ps2_step(k, entry=None):
    """PS2 STEP (1144+k, or `entry`) -> PC grid: 2x per axis, rows flipped, PS2-only codes remapped."""
    s = ps2fmt.load(entry if entry is not None else 1144 + k)
    assert s[:4] == b'STEP'
    w, h = struct.unpack_from('<HH', s, 4)
    g = s[16:16 + w * h]
    W, H = 2 * w, 2 * h
    out = bytearray(W * H)
    for R in range(H):
        row = (h - 1 - R // 2) * w
        for C in range(W):
            a = g[row + C // 2]
            out[R * W + C] = STEP_REMAP.get(a, a)
    return W, H, out


def near_cells(W, H, mask, r):
    """-> bytes: 1 on the cells within r cells (Chebyshev) of a set cell of mask."""
    out = bytearray(1 if v else 0 for v in mask)
    for _ in range(r):
        prev = bytes(out)
        for z in range(H):
            for x in range(W):
                if not prev[z * W + x] and any(prev[zz * W + xx] for zz in range(max(0, z - 1), min(H, z + 2))
                                               for xx in range(max(0, x - 1), min(W, x + 2))):
                    out[z * W + x] = 1
    return bytes(out)


def slope_cells(k, W, H, ne, water, stats=None):
    """SlopeCell of new map k: NoEnter, + the PS2 slop grid outside the shore band (see SLOPECELL_SLOP above).
    water: per cell, BurnedCell bit 3."""
    sc = bytearray(ne)
    st = collections.Counter()
    if not SLOPECELL_SLOP:
        return sc
    shore = near_cells(W, H, water, SLOP_SHORE)
    _, _, sl = ps2_slop(k)
    for i, v in enumerate(sl):
        if v and not sc[i]:
            if shore[i]:
                st['slop_shore_dropped'] += 1
            else:
                sc[i] = v
                st['slop'] += 1
    if stats is not None:
        stats.update(st)
    return sc


def deck_slide_cells(k, W, H, y, sdfc, ne, sc, water, obj_dir, stats=None):
    """The walkway rule above, in place on sc. y: (W+1)*(H+1) heights, sdfc: the SDFC cell words (diagonals)."""
    import math
    import sdf_compile
    if k not in sdf_compile.DECK_FILL:
        return
    tris = sdf_compile.deck_tris(k, obj_dir)
    if not tris:
        return
    floor, ceil, n = sdf_compile.deck_samples(tris, W, H)
    near = [0] * (W * H)
    cover = set()    # vertices under a floor or a ceiling of the model
    for (i, j) in list(floor) + list(ceil):
        if i % n == 0 and j % n == 0:
            cover.add((i // n, j // n))
            for cz in (j // n - 1, j // n):
                for cx in (i // n - 1, i // n):
                    if 0 <= cx < W and 0 <= cz < H:
                        near[cz * W + cx] = 1
    near = near_cells(W, H, near, DECK_SLIDE_R)
    shore = near_cells(W, H, water, SLOP_SHORE)
    px, pz, _, zs = terrain.ps2_world(k)
    assert ((px - 1) * 2, (pz - 1) * 2) == (W, H)

    def filled(C, R):   # sdf_compile.ps2_heightfield's infl: a sentinel PS2 vertex in the bilinear stencil
        rr = (R // 2, min(R // 2 + 1, pz - 1)) if R % 2 else (R // 2,)
        cc = (C // 2, min(C // 2 + 1, px - 1)) if C % 2 else (C // 2,)
        return any(zs[r * px + c] == 0.0 for r in rr for c in cc)
    cos_t = math.cos(math.radians(DECK_SLIDE_DEG))
    added = cleared = 0
    for cz in range(H):
        for cx in range(W):
            i = cz * W + cx
            if not near[i] or ne[i] or shore[i]:
                continue
            fill = any(filled(cx + a, cz + b) for a in (0, 1) for b in (0, 1))
            if sc[i]:
                # a PS2 slide cell (a half cell at a wing wall) that the apron made level: a slide flag on level
                # ground has no way down, so it is cleared
                j = cz * (W + 1) + cx
                if fill and max(y[j], y[j + 1], y[j + W + 1], y[j + W + 2]) - min(
                        y[j], y[j + 1], y[j + W + 1], y[j + W + 2]) < DECK_LEVEL_RELIEF:
                    sc[i] = 0
                    cleared += 1
                continue
            if not fill and not any((cx + a, cz + b) in cover for a in (0, 1) for b in (0, 1)):
                continue
            j = cz * (W + 1) + cx
            a, b, c, d = y[j], y[j + 1], y[j + W + 1], y[j + W + 2]
            if not fill and max(a, b, c, d) - min(a, b, c, d) < DECK_SLIDE_RELIEF:
                continue     # genuine ground at a wing wall: one raised corner, the rest is road
            if sdfc[i] & 0x3000 == 0x2000:
                ns = ((a - b, b - d), (c - d, a - c))
            else:
                ns = ((a - b, a - c), (c - d, b - d))
            if DECK_SLIDE_ADD and min(250.0 / math.sqrt(u * u + 62500.0 + v * v) for u, v in ns) <= cos_t:
                sc[i] = 1
                added += 1
    if stats is not None:
        stats['deck_slide'] = added
        stats['deck_level_cleared'] = cleared


def floor_cover_clear(W, H, y, ne, sc, obj_dir, nn, stats=None):
    """The FLOOR_COVER rule above, in place on sc: a NoEnter-free slide cell whose every sample point lies under a
    walkable floor triangle (tri-mesh type, row +0x14 == 2, not a slide type, row +0x30 != 1) loses its code.
    -> the cleared cells [(cx, cz)]."""
    import math
    import pc_stage
    with open(os.path.join(obj_dir, 'S%02d-Opl2.bin' % nn), 'rb') as f:
        s5 = pc_stage.parse_opl2(f.read())['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0] + 4
    n = FLOOR_COVER_SAMPLE
    st = 250.0 / n
    cov = collections.defaultdict(set)
    for _, _, t, T in _placed_floor_tris(obj_dir, nn):
        if struct.unpack_from('<i', s5, o + 100 * t + 0x14)[0] != 2 or s5[o + 100 * t + 0x30] == 1:
            continue
        A, B, C = T
        ux, uy, uz = B[0] - A[0], B[1] - A[1], B[2] - A[2]
        vx, vy, vz = C[0] - A[0], C[1] - A[1], C[2] - A[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if abs(ny) < FLOOR_COVER_NY * (math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0):
            continue
        for j in range(int(math.ceil((min(p[2] for p in T) - st / 2) / st)),
                       int(math.floor((max(p[2] for p in T) - st / 2) / st)) + 1):
            for i in range(int(math.ceil((min(p[0] for p in T) - st / 2) / st)),
                           int(math.floor((max(p[0] for p in T) - st / 2) / st)) + 1):
                cx, cz = i // n, j // n
                if not (0 <= cx < W and 0 <= cz < H) or not sc[cz * W + cx] or ne[cz * W + cx]:
                    continue
                x, z = i * st + st / 2, j * st + st / 2
                h = _tri_y(T, x, z)
                v = cz * (W + 1) + cx
                fx, fz = x / 250.0 - cx, z / 250.0 - cz
                g = ((y[v] * (1 - fx) + y[v + 1] * fx) * (1 - fz)
                     + (y[v + W + 1] * (1 - fx) + y[v + W + 2] * fx) * fz)    # bilinear: the cell's diagonal aside
                if h is not None and h - g >= FLOOR_COVER_RISE:
                    cov[(cx, cz)].add((i, j))
    out = sorted(c for c, pts in cov.items() if len(pts) == n * n)
    for cx, cz in out:
        sc[cz * W + cx] = 0
    if stats is not None:
        stats['floor_cover_cleared'] = len(out)
    return out


# ---------------------------------------------------------------- build
def build(k, dest=None, obj_dir=None, sdf_path=None):
    """dest: where the files go (default out_dir(k)); obj_dir: the folder with the map's S##-Opl2 / Coll / Opl2w
    (default out_dir(k)); sdf_path: its compiled SDF (default SDF_DIR)."""
    nn = k + 1
    od = obj_dir or out_dir(k)
    dest = dest or out_dir(k)
    os.makedirs(dest, exist_ok=True)
    s = sdf.load(sdf_path or os.path.join(SDF_DIR, 'stage%02d.sdf' % nn))
    W, H, y = sdf_heights(s)
    w2, h2, ne, unknown = ps2_walk(k)
    assert (w2, h2) == (W, H), ((w2, h2), (W, H))
    burned = burned_cells(W, H, od, nn)  # needs stage_layout.py's Opl2 + Coll in od
    # SlopeCell = the walk codes + the slide cells (slope_cells). The relief rule (slopecell) helps with the stock
    # PC heights (pooled 0.953 -> 0.973) but not with the PS2-derived heights the new SDFs use (0.925 -> 0.920).
    sst = collections.Counter()
    sc = slope_cells(k, W, H, ne, [b & BURN_WATER for b in burned], sst)
    deck_slide_cells(k, W, H, y, s.cells, ne, sc, [b & BURN_WATER for b in burned], od, sst)
    if FLOOR_COVER:
        floor_cover_clear(W, H, y, ne, sc, od, nn, sst)
    if k in DECK_CLEAR:
        # ship decks (deck_cells): after the SlopeCell recipe, so that `slop` cannot re-block them; S26_2-SlopeCell
        # below derives from sc and gets the same cells
        dc, ndeck = deck_cells(od, nn)   # needs stage_layout.py's Opl2 + Coll in od
        changed = 0
        for cx, cz in dc:
            i = cz * W + cx
            changed += ne[i] != 0 or sc[i] != 0
            ne[i] = 0
            sc[i] = 0
        print('k=%d ship decks: %d type-%d deck placements, %d fully floored cells, %d cleared (NoEnter / SlopeCell -> 0)'
              % (k, ndeck, DECK_TYPE, len(dc), changed))
    sw, sh, st = ps2_step(k)
    assert (sw, sh) == (W, H)
    files = {
        'stage%02d-NoEnter.celbin' % nn: celbin(W, H, ne),
        'stage%02d-Slope.celbin' % nn: celbin(W, H, sc),
        'stage%02d-SoukaArea.celbin' % nn: celbin(W, H, b'\x01' * (W * H)),
        'S%02d-SlopeCell.bin' % nn: celbin(W, H, sc),
        'S%02d-BurnedCell.bin' % nn: burned,
        'S%02d-step.bin' % nn: stepbin(W, H, st),
    }
    import stage_wet
    if k in stage_wet.FLOOD:
        # The flooded state (ps2_maps.md §16). FUN_004825e0 loads S##_2-BurnedCell / S##_2-SlopeCell / S##-step2
        # for maps 2 and 12 only (0x2DD/0x2F6/0x30F + map); the DLL's X-FLOODCELL serves these for Tong Gate.
        _, _, st2 = ps2_step(k, stage_wet.FLOOD[k]['entry'])
        # + the cells the risen water covers (stage_wet.flood_cells, §16.8) get the PS2 wet code as remapped
        # (0xBB -> 0x00), like the PS2's own flooded cells; stock S02/S12 write 0x44 there. A footstep material only.
        B = stage_wet.new_map(k)[0]
        st2 = bytearray(st2)
        for i, v in enumerate(stage_wet.flood_cells(B)):
            if v >= 0:
                st2[i] = STEP_REMAP[0xBB]
        files['S%02d-step2.bin' % nn] = stepbin(W, H, st2)
        burned2 = burned_cells(W, H, od, nn, flood=True)
        files['S%02d_2-BurnedCell.bin' % nn] = burned2
        # SlopeCell_2: stock S02/S12 clear the dry river beds (dry bit 3) to 0 when flooded (S02 1,182 of the 1,671
        # non-zero cells, S12 2,419 of 2,808; the newly wet cells keep theirs): here the beds of the flooding bodies.
        # The shore band follows the risen water too.
        B = stage_wet.new_map(k)[0]
        fb = set(stage_wet.flood_bodies(B, k))
        sc2 = slope_cells(k, W, H, ne, [(a | b) & BURN_WATER for a, b in zip(burned, burned2)])
        if FLOOR_COVER:
            floor_cover_clear(W, H, y, ne, sc2, od, nn)
        if k in DECK_CLEAR:
            for cx, cz in dc:
                sc2[cz * W + cx] = 0
        for i, v in enumerate(stage_wet.bit3_labels(B)):
            if v in fb:
                sc2[i] = 0
        files['S%02d_2-SlopeCell.bin' % nn] = celbin(W, H, sc2)
    for name, data in files.items():
        with open(os.path.join(dest, name), 'wb') as f:
            f.write(data)
    free = sum(1 for v in ne if v == 0)
    print('k=%d -> S%02d %dx%d: NoEnter free %d (%.1f%%), half %d, unknown PS2 codes %d; SlopeCell free %d (%s); '
          'step codes %s' % (k, nn, W, H, free, 100.0 * free / (W * H), sum(1 for v in ne if v > 1), unknown,
                             sum(1 for v in sc if v == 0), ', '.join('%s %d' % kv for kv in sorted(sst.items())),
                             ' '.join('%02x:%d' % kv for kv in sorted(collections.Counter(st).items()))))


# ---------------------------------------------------------------- validation
def _agree(a, b):
    n = len(a)
    exact = sum(1 for x, y in zip(a, b) if x == y) / n
    binary = sum(1 for x, y in zip(a, b) if (x == 0) == (y == 0)) / n
    return exact, binary


def validate_stock():
    import sdf_compile
    print('NoEnter = PS2 vertex-alpha walk codes, 2x patterns (exact code / free-vs-not agreement per cell)')
    rows = {}
    tot = collections.Counter()
    for k in range(23):
        W, H, ne, unk = ps2_walk(k)
        sw, sh, sne = stock(k, 'NoEnter')
        assert (W, H) == (sw, sh)
        _, _, ssc = stock(k, 'SlopeCell')
        _, _, ssl = stock(k, 'Slope')
        s = sdf.load(sdf.stock_path(k))
        _, _, ys = sdf_heights(s)
        rel_stock = cell_relief(W, H, ys)
        cx, cz, yp = sdf_compile.ps2_heightfield(k)
        assert (cx, cz) == (W, H)
        rel_ps2 = cell_relief(W, H, yp)
        rows[k] = (W, H, ne, sne, ssc, ssl, rel_stock, rel_ps2)
        e, b = _agree(ne, sne)
        tot['ne_e'] += e * W * H
        tot['ne_b'] += b * W * H
        tot['n'] += W * H
        print('  %2d %-16s %dx%d exact %.4f binary %.4f unknown codes %d' % (k, terrain.NAMES[k], W, H, e, b, unk))
    print('  pooled exact %.4f binary %.4f' % (tot['ne_e'] / tot['n'], tot['ne_b'] / tot['n']))

    print('SlopeCell = NoEnter, plus free cells with corner relief > T blocked; T fitted leave-one-map-out')
    TS = list(range(80, 420, 20))
    acc = {}
    for k, (W, H, ne, sne, ssc, ssl, rs, rp) in rows.items():
        acc[k] = {t: sum(1 for a, b, c in zip(ssc, sne, rs) if (a != 0) == ((b != 0) or c > t)) for t in TS}
    TE = list(range(160, 1300, 40))
    acc_e = {}
    for k, (W, H, ne, sne, ssc, ssl, rs, rp) in rows.items():
        acc_e[k] = {t: sum(1 for a, b, c in zip(ssc, ne, rp) if (a != 0) == ((b != 0) or c > t)) for t in TE + [1e9]}
    tot = collections.Counter()
    for k, (W, H, ne, sne, ssc, ssl, rs, rp) in rows.items():
        t = max(TS, key=lambda t: sum(acc[j][t] for j in rows if j != k))
        te = max(TE, key=lambda t: sum(acc_e[j][t] for j in rows if j != k))
        n = W * H
        base = sum(1 for a, b in zip(ssc, sne) if (a != 0) == (b != 0)) / n
        rule = acc[k][t] / n
        e2e = slopecell(ne, rp, te)
        e2e_sc = _agree(e2e, ssc)
        e2e_sl = _agree(e2e, ssl)
        ne_sc = _agree(ne, ssc)
        for key, v in (('base', base), ('rule', rule), ('e2e', e2e_sc[1]), ('ne_sc', ne_sc[1]), ('sl', e2e_sl[1])):
            tot[key] += v * n
        tot['n'] += n
        print('  %2d stock SDF: T=%d, NE as-is %.4f, rule %.4f | PS2 walk + PS2 heights: T=%d, SC binary %.4f '
              '(exact %.4f; walk only %.4f), Slope.celbin binary %.4f' % (k, t, base, rule, te, e2e_sc[1], e2e_sc[0],
                                                                         ne_sc[1], e2e_sl[1]))
    n = tot['n']
    print('  pooled: stock NE as-is %.4f, rule %.4f | from PS2: SC %.4f (walk only %.4f), Slope.celbin %.4f' % (
        tot['base'] / n, tot['rule'] / n, tot['e2e'] / n, tot['ne_sc'] / n, tot['sl'] / n))
    gl = max(TS, key=lambda t: sum(acc[j][t] for j in rows))
    ge = max(TE, key=lambda t: sum(acc_e[j][t] for j in rows))
    print('  global best T: stock heights %d, PS2 heights %d (SLOPE_T = %g, used with the compiled PS2 heights)' % (
        gl, ge, SLOPE_T))

    print('Slope.celbin vs SlopeCell on stock (free in Slope => free in SlopeCell?)')
    sub = sum(1 for k in rows for a, b in zip(rows[k][5], rows[k][4]) if a == 0 and b != 0)
    print('  Slope-free & SlopeCell-blocked cells over 23 maps: %d' % sub)

    print('step = PS2 STEP 2x, rows flipped, 0xBB/0x7B/0x8B remapped')
    tot = collections.Counter()
    for k in range(23):
        W, H, st = ps2_step(k)
        _, _, sst = stock(k, 'step')
        e = sum(1 for a, b in zip(st, sst) if a == b)
        tot['e'] += e
        tot['n'] += W * H
        print('  %2d %.3f' % (k, e / (W * H)), end='' if k % 6 != 5 else '\n')
    print('\n  pooled %.3f' % (tot['e'] / tot['n']))
    allpc = set()
    for k in range(23):
        allpc.update(stock(k, 'step')[2])
    for k in (2, 12):
        allpc.update(read_step(os.path.join(PC_CELL, 'S%02d-step2.bin' % k))[2])
    print('  PS2 codes absent from every PC step file:', sorted('%02x' % c for c in STEP_REMAP if c not in allpc))

    print('SoukaArea / BurnedCell on stock')
    for k in range(23):
        _, _, so = stock(k, 'SoukaArea')
        _, _, bu = stock(k, 'BurnedCell')
        bits = [sum(1 for v in bu if v >> b & 1) for b in range(8)]
        print('  %2d SoukaArea zeros %6d | BurnedCell bits 0-7 %s' % (k, so.count(0), bits))


def validate_burned():
    """The BurnedCell rule (burned_cells) against the 23 stock maps: precision / recall of bits 1 and 2."""
    obj = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'obj')
    tot = collections.Counter()
    print('BurnedCell from Opl2 + Coll footprints vs stock (bit 1 floor gate, bit 2 wall gate; d = dilation)')
    for k in range(23):
        W, H, bu = stock(k, 'BurnedCell')
        row = []
        for d in (0, BURN_DILATE):
            mine = burned_cells(W, H, obj, k, d)
            for bit in (BURN_FLOOR, BURN_WALL):
                tp = sum(1 for a, b in zip(mine, bu) if a & b & bit)
                np_ = sum(1 for a in mine if a & bit)
                ns = sum(1 for b in bu if b & bit)
                tot[(d, bit, 'tp')] += tp
                tot[(d, bit, 'p')] += np_
                tot[(d, bit, 's')] += ns
                row.append('d%d 0x%02x P %.2f R %.2f' % (d, bit, tp / max(1, np_), tp / max(1, ns)))
        print('  %2d %s' % (k, ' | '.join(row)))
    print('  pooled ' + ' | '.join('d%d 0x%02x P %.2f R %.2f' % (
        d, bit, tot[(d, bit, 'tp')] / tot[(d, bit, 'p')], tot[(d, bit, 'tp')] / tot[(d, bit, 's')])
        for d in (0, BURN_DILATE) for bit in (BURN_FLOOR, BURN_WALL)))


def _components(W, H, free):
    comp = [-1] * (W * H)
    sizes = []
    for i in range(W * H):
        if not free[i] or comp[i] >= 0:
            continue
        cid = len(sizes)
        stack = [i]
        comp[i] = cid
        n = 0
        while stack:
            j = stack.pop()
            n += 1
            z, x = divmod(j, W)
            for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                zz, xx = z + dz, x + dx
                if 0 <= zz < H and 0 <= xx < W:
                    q = zz * W + xx
                    if free[q] and comp[q] < 0:
                        comp[q] = cid
                        stack.append(q)
        sizes.append(n)
    return comp, sizes


def validate_new():
    import ps2_families as pf
    import stage_logic
    for k in NEW:
        nn = k + 1
        od = out_dir(k)
        s = sdf.load(os.path.join(SDF_DIR, 'stage%02d.sdf' % nn))
        W, H, y = sdf_heights(s)
        rel = cell_relief(W, H, y)
        res = []
        grids = {}
        for name in ('stage%02d-NoEnter.celbin', 'stage%02d-Slope.celbin', 'stage%02d-SoukaArea.celbin',
                     'S%02d-SlopeCell.bin'):
            w, h, d = read_celbin(os.path.join(od, name % nn))
            grids[name.split('-')[1]] = d
            res.append((w, h) == (W, H))
        w, h, st = read_step(os.path.join(od, 'S%02d-step.bin' % nn))
        res.append((w, h) == (W, H))
        res.append(os.path.getsize(os.path.join(od, 'S%02d-BurnedCell.bin' % nn)) == W * H)
        ne = grids['NoEnter.celbin']
        free = [v == 0 for v in ne]
        rf = sorted(rel[i] for i in range(W * H) if free[i])
        rb = sorted(rel[i] for i in range(W * H) if ne[i] == 1)
        # PS2 alg sec1 (flipped to PC rows) vs the derived NoEnter: two independent PS2 sources
        alg = stage_logic.convert_alg(k)
        sec1 = alg[18468:18468 + 18432]
        ag = sum(1 for z in range(H) for x in range(W)
                 if ((sec1[z * 48 + x // 8] >> (x % 8)) & 1) == (1 if ne[z * W + x] != 0 else 0))
        raw = ps2fmt.load(129 + k)[18468:18468 + 18432]
        ag_unflipped = sum(1 for z in range(H) for x in range(W)
                           if ((raw[z * 48 + x // 8] >> (x % 8)) & 1) == (1 if ne[z * W + x] != 0 else 0))
        # base points (ACT parts, POIN ARCH/CORP) on free cells, and in the main free component
        comp, sizes = _components(W, H, free)
        main = max(range(len(sizes)), key=lambda c: sizes[c])
        hdr, parts, ns, sp = pf.act(k)
        pts = [(a[4], a[6]) for a in parts + sp]
        po = pf.poin(k)
        for tag in ('ARCH', 'CORP'):
            pts += [(p[1], p[3]) for p in po[tag][2]]
        R = pf.rows(k)
        onfree = inmain = 0
        for x, z in pts:
            cxp, czp = int(x // 250), int((R * 500 - z) // 250)
            if not (0 <= cxp < W and 0 <= czp < H):
                continue
            near = [(czp + dz) * W + cxp + dx for dz in (-2, -1, 0, 1, 2) for dx in (-2, -1, 0, 1, 2)
                    if 0 <= czp + dz < H and 0 <= cxp + dx < W]
            onfree += free[czp * W + cxp]
            inmain += any(comp[q] == main for q in near)
        print('k=%d S%02d %dx%d grids match SDF: %s | relief median free %.0f / blocked %.0f | alg sec1 vs NoEnter '
              '%.3f (unflipped %.3f) | base points %d: on free cell %d, within 2 cells of the main free region %d '
              '(main %d cells, %d regions)' % (
                  k, nn, W, H, all(res), rf[len(rf) // 2], rb[len(rb) // 2], ag / (W * H), ag_unflipped / (W * H),
                  len(pts), onfree, inmain, sizes[main], len(sizes)))
        dc, ndeck = deck_cells(od, nn)
        if ndeck:
            sc = grids['SlopeCell.bin']
            bad = sum(1 for cx, cz in dc if ne[cz * W + cx] or sc[cz * W + cx])
            print('     ship decks: %d type-%d placements, %d fully floored cells, NoEnter or SlopeCell != 0 on %d (%s)' % (
                ndeck, DECK_TYPE, len(dc), bad, ('FAIL, expected 0' if bad else 'ok') if k in DECK_CLEAR else
                'not in DECK_CLEAR: PS2 codes kept'))


def validate_decks():
    """deck_cells on the stock maps: the stock NoEnter / SlopeCell and the PS2 walk codes on its cells (tong_gate.md §4)."""
    for k in range(23):
        od = os.path.join(ROOT, 'extracted', 'pc', 'stage', 'obj')
        dc, ndeck = deck_cells(od, k)
        if not ndeck:
            continue
        W, H, ne = stock(k, 'NoEnter')
        sc = stock(k, 'SlopeCell')[2]
        pw = ps2_walk(k)[2]
        print('  S%02d %-16s %d type-%d placements, %d fully floored cells: stock NoEnter != 0 on %d, SlopeCell != 0 on %d; '
              'PS2 walk code != 0 on %d' % (k, terrain.NAMES[k], ndeck, DECK_TYPE, len(dc),
                                            sum(1 for cx, cz in dc if ne[cz * W + cx]), sum(1 for cx, cz in dc if sc[cz * W + cx]),
                                            sum(1 for cx, cz in dc if pw[cz * W + cx])))


def validate_slop():
    """PS2 slop (ps2_slop) against stock SlopeCell on the NoEnter-free cells of the 23 shared maps (ps2_maps.md §18)."""
    print('PS2 slop vs stock SlopeCell, NoEnter-free cells: both / slop only / SC only; P(SC | slop), P(slop | SC), '
          'same code where both')
    tot = collections.Counter()
    for k in range(23):
        W, H, sl = ps2_slop(k)
        sw, sh, sc = stock(k, 'SlopeCell')
        _, _, ne = stock(k, 'NoEnter')
        assert (W, H) == (sw, sh), (k, W, H, sw, sh)
        c = collections.Counter()
        for a, s, n in zip(sl, sc, ne):
            if n == 0:
                c[(a != 0, s != 0)] += 1
                if a and s:
                    c['eq'] += a == s
        tot.update(c)
        tt, tf, ft = c[(True, True)], c[(True, False)], c[(False, True)]
        print('  %2d %-16s %5d %5d %5d   %.3f %.3f %.3f' % (k, terrain.NAMES[k], tt, tf, ft, tt / max(1, tt + tf),
                                                         tt / max(1, tt + ft), c['eq'] / max(1, tt)))
    tt, tf, ft = tot[(True, True)], tot[(True, False)], tot[(False, True)]
    print('  pooled P(SC | slop) %.3f  P(slop | SC) %.3f  same code %.3f' % (tt / (tt + tf), tt / (tt + ft), tot['eq'] / tt))


def main():
    a = sys.argv[1:]
    if not a or a[0] == 'build':
        opt = {}
        for o in ('--out', '--obj', '--sdf'):
            if o in a:
                i = a.index(o)
                opt[o] = a[i + 1]
                del a[i:i + 2]
        ks = [int(x) for x in a[1:]] or list(NEW)
        assert len(ks) == 1 or not ('--obj' in opt or '--sdf' in opt), '--obj / --sdf take one map'
        for k in ks:
            build(k, opt.get('--out'), opt.get('--obj'), opt.get('--sdf'))
    elif a[0] == 'validate':
        {'stock': validate_stock, 'new': validate_new, 'burned': validate_burned,
         'slop': validate_slop, 'decks': validate_decks}[a[1] if len(a) > 1 else 'stock']()
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
