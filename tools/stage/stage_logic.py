"""PC per-map logic, sound and ground-texture files for the PS2-only maps 23-27 (PC maps 24-28),
plus files.tsv (all 23 archive files per map, with source, method and confidence).

Static, standard library only. Run with `python -I`. Nothing is written under `DW6 PC/`.

    python -I stage_logic.py build [K ...]     area, alg, Act, WinCamera, gimmickpac sub-file, sndstg,
                                               stageNN.g1t / stageNNlow.g1t (+ stageNN.sdf with finer hills)
                                               into extracted/port/stage_maps/ps2_KK/  (default 23-27),
                                               and extracted/port/stage_maps/gimmickpac.bin (29 entries)
    python -I stage_logic.py validate          every conversion rule against the stock maps 0-22, and the
                                               ground g1t copies against the compiled SDFs
    python -I stage_logic.py files [K ...]     write ps2_KK/files.tsv (run after stage_cells, minimap)

Formats (docs/re/ps2_maps.md §9):
  area/areaNN.bin    TBL of 5 sections (u32 n, {u32 off, size}[n]); PS2 entry 37+k is byte-identical to
                     PC on 20 of 23 maps -> copy.
  algo/algNN.bin     TBL of 4 sections: 0 and 1 are 384 x 384 1-bit grids (48 bytes per row, LSB = lowest
                     x, rows = cells along z, 1 = blocked), 2 (100 B) and 3 (256 B) are tables. PC rows
                     run +z; PS2 rows run in PS2 z, so PC row z = PS2 row H-1-z (H = PC cell rows); rows
                     >= H are 0xFF on every PC file -> convert (flip), sections 2-3 copied.
  WinCamera##.bin    24 x i32: 8 points (x, y, z) or (-1, ...); PC = (x, -y, rows*500 - z) (exact on 23/23).
  S##-Act.bin        4-byte records {action, kind, target, arg}; the empty form is 4 records with kind 0xFF.
  gimmickpac         common/gimmickpac.bin is a TBL indexed by map id, 1,720-byte records; PS2 entry 11
                     holds 28 (sub-file k = PS2 map k; 19 of 23 identical to PC).
  sndstgNN.bin       24-byte empty form (maps 0, 1, 5, 18, 19, 22 ship it).
"""
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hills  # noqa: E402
import horizon  # noqa: E402
import sdf  # noqa: E402
import terrain  # noqa: E402
import ps2fmt  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'g1t'))
import g1t_dump  # noqa: E402

ROOT = sdf.ROOT
PC = os.path.join(ROOT, 'extracted', 'pc')
SDF_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage', 'sdf')
MAPS_DIR = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
NEW = (23, 24, 25, 26, 27)
ACT_EMPTY = bytes.fromhex('00ffffff01ffffff02ffffff03ffffff')   # S01/S06/S08/S17/S19/S21-Act.bin
# Per-map Act tables (docs/re/ps2_maps.md 16.5, 17). Records {id, kind, b2, b3}; FUN_004cf310 loads size / 4 records
# and the lookup takes the first record whose byte 0 matches, so ids need not be contiguous. An id that is not in the
# file performs nothing and tests false.
ACT_TABLES = {
    # Tong Gate (scenario 54; gimmick record k performs Act k). Kind 0x43 = the flood (b3 0: dry -> rising,
    # 1: flooded -> draining; test b3 0 = flooded, 1 = dry; the DLL's X-FLOODINIT enables it), kind 0x40 = the
    # floodgate, stage_gimmick.py's 64xx Drawbridge, instance b2 = 0 (perform b3 0 = arm, state 0 -> 1; test b3 0 =
    # armed and standing, state 1/2; test b3 1 = state 0 or 4, i.e. broken once armed).
    #   Act 0 drain: ev0 performs it at the start, a no-op (state 0). Nothing tests it.
    #   Act 1 flood: ev49 performs it (ev41 fired and Act 5 true).
    #   Act 3 arm:   ev41 ("Hurry, destroy the floodgate!"); a no-op once armed. Also the health-bar act (state 1/2).
    #   Act 4 arm:   ev0 (prio 7000, battle start). It runs before ev48 (prio 4000) is first tested: the event list is
    #                sorted by priority (FUN_00541d60) and a fired event's actions run to the end before the walk
    #                resumes (FUN_005462e0); stock scenario 00 relies on the same order (ev17 arms its drawbridge with
    #                [570,0], ev30 tests the broken state [270,0,1,1] with no other guard).
    #   Act 5 broken: ev48 / ev49 test it.
    # Acts 2, 6-13 (ev0, ev47, ev49) are left out: they perform nothing.
    25: bytes.fromhex('00430001' '01430000' '03400000' '04400000' '05400001'),
    # Ru Xu Kou (scenario 57; gimmick record k performs Act k). The PS2 Act table is data (stage file 1032+k part 11,
    # stage_setpieces.py ps2act): Acts 0-5 start / stop three rockslide emitters, 6/7 and 10/11 reset / move the two
    # moving ships, 8/9 and 12/13 show / hide the static ones. PC: kind 0x48, the stock 72xx show / hide gimmick
    # (FUN_004cb390; b2 = instance = group - 7200, b3 0 show, 1 hide), on stage_setpieces.py's five placements
    # (ps2_maps.md 21): 7200 docks ship, 7201 landing ship, 7202-7204 the boulders below the three emitters.
    #   Acts 1/3/5 show the boulders (ev37 "rockslide"), Acts 0/2/4 hide them (ev40 "stopped").
    #   Both ships are drawn at load (type 190) with the show / hide state 0, and a hide needs state 1, so ev0 first
    #   performs a show on each: Act 6 on the docks ship (ev31 "abandon" performs 6 and 8 again), Act 10 on the
    #   landing ship; then Act 13 hides the landing ship (ev0 runs records 6, 10, 13 in that order: the setup queue
    #   drains in ascending record order). Act 9 hides the docks ship (ev29 "set sail"), Act 12 shows the landing
    #   ship (ev34 "surprise attack").
    # Acts 7 and 11 (the ships sailing) are left out: nothing moves on PC, and ps2_to_pc.fix_act_waits keeps ev34
    # waiting on ev33 (45 s after ev29) rather than on Act 11. Never add 11, nor as kind 0xFF (a test of an unknown
    # kind is true, so ev34 would fire at once).
    26: bytes.fromhex('00480201' '01480200' '02480301' '03480300' '04480401' '05480400'
                      '06480000' '08480000' '09480001' '0a480100' '0c480100' '0d480101'),
    # Jie Ting (scenarios 58 / 59 = PS2 57 / 58; gimmick record k performs Act k; ps2_maps.md 25). PS2 Acts 2-7 stop /
    # start three rock emitters each, Act 8 shows the open kind-0x19 set A and hides the cavalry blockade B, Act 9 the
    # reverse (PS2 58 ev25 "cavalry blockade"). stage_setpieces.py: 7200-7202 = one boulder mesh per Act's three
    # emitters (kind 0x48, type 206, hidden at load): Acts 3/5/7 show (PS2 58 ev36, PS2 57 ev39), 2/4/6 hide (PS2 58
    # ev0 (a no-op) and ev37). Act 9 = the stock 77xx variant switch on 7700 (kind 0x4D, instance 0, tag 1): hides A,
    # shows B (type 218). It is one-shot, so Act 8 (ev0 in both scenarios; A shown / B hidden is the load state) is left
    # out, and so are the global Acts 0 / 1 (the summit fire; PS2 57 ev23 / ev25, PS2 58 ev18 / ev20 / ev0).
    # Nothing in either scenario tests an Act (condition 270).
    27: bytes.fromhex('02480001' '03480000' '04480101' '05480100' '06480201' '07480200' '094d0001'),
}
ALG_GRID = 18432           # 384 rows x 48 bytes


def out_dir(k):
    return os.path.join(MAPS_DIR, 'ps2_%02d' % k)


def donor(k):
    """Ground donor of new map k, from the SDF compiler's manifest."""
    for line in open(os.path.join(SDF_DIR, 'manifest.tsv')):
        f = line.rstrip('\n').split('\t')
        if f[1] == str(k):
            return int(f[2])
    raise KeyError(k)


def tbl(d):
    n = struct.unpack_from('<I', d, 0)[0]
    return [struct.unpack_from('<II', d, 4 + 8 * i) for i in range(n)]


def pc_rows(k):
    p = terrain.ps2_part0(k)
    return 2 * p['cx'], 2 * p['cz']


# ---------------------------------------------------------------- conversions
def convert_alg(k, H=None):
    d = bytearray(ps2fmt.load(129 + k))
    secs = tbl(d)
    assert [s[1] for s in secs] == [ALG_GRID, ALG_GRID, 100, 256], secs
    if H is None:
        H = pc_rows(k)[1]
    for off, size in secs[:2]:
        src = bytes(d[off:off + size])
        out = bytearray(b'\xff' * size)
        for z in range(H):
            zz = H - 1 - z
            out[z * 48:(z + 1) * 48] = src[zz * 48:(zz + 1) * 48]
        d[off:off + size] = out
    return bytes(d)


def convert_camera(k):
    rows = pc_rows(k)[1] // 2
    v = struct.unpack('<24i', ps2fmt.load(889 + k))
    out = []
    for i in range(0, 24, 3):
        out += v[i:i + 3] if v[i] == -1 else [v[i], -v[i + 1], rows * 500 - v[i + 2]]
    return struct.pack('<24i', *out)


def gimmick_sub(k):
    d = ps2fmt.load(11)
    o, s = tbl(d)[k]
    return d[o:o + s]


def gimmickpac_extended():
    """Stock common/gimmickpac.bin (23 records) + an empty record at 23 + PS2 sub-files 23-27 at 24-28."""
    pc = open(os.path.join(PC, 'common', 'gimmickpac.bin'), 'rb').read()
    recs = [pc[o:o + s] for o, s in tbl(pc)]
    size = len(recs[0])
    recs.append(b'\xff' * size)              # map 23 = the engine's "none" map id: never loaded
    recs += [gimmick_sub(k) for k in NEW]
    hdr = 4 + 8 * len(recs)
    out = bytearray(struct.pack('<I', len(recs)))
    o = hdr
    for r in recs:
        out += struct.pack('<II', o, len(r))
        o += len(r)
    return bytes(out) + b''.join(recs)


def ground_check(k):
    """The stageNN.g1t / low.g1t that build() installs (ground_paint.py's pair, else the donor's) against the
    compiled SDF. -> (ok, text)"""
    nn, dn = k + 1, donor(k)
    s = sdf.load(os.path.join(SDF_DIR, 'stage%02d.sdf' % nn))
    pick = lambda a, b: a if os.path.exists(a) else b  # noqa: E731
    g = open(pick(os.path.join(SDF_DIR, 'stage%02d.g1t' % nn), os.path.join(PC, 'stage', 'ground', 'stage%02d.g1t' % dn)), 'rb').read()
    lo = open(pick(os.path.join(SDF_DIR, 'stage%02dlow.g1t' % nn), os.path.join(PC, 'stage', 'ground', 'stage%02dlow.g1t' % dn)), 'rb').read()
    tx = [(fid, w, h) for _, fid, _, w, h, _ in g1t_dump.textures(g)]
    tl = [(fid, w, h) for _, fid, _, w, h, _ in g1t_dump.textures(lo)]
    n = len(s.layers)
    nblend = -(-n // 3)
    ids = [l_[0] for l_ in s.layers]
    used = {x for t in s.patch_layers for x in t}
    used_bits = {b for v in s.cells for b in range(12) if v >> b & 1}
    checks = {
        'count = n + ceil(n/3)': len(tx) == n + nblend,
        'layers DXT5': all(t[0] == 8 for t in tx[:n]),
        'blend maps fmt 7 at SDFB w x h': all(t == (7, s.B[0], s.B[1]) for t in tx[n:]),
        'SDFX ids < n': all(i < n for i in ids),
        'SDFT ids < n': all(i < n for i in used),
        'SDFC bits < n': all(b < n for b in used_bits),
        'SDFX/SDFB/SDFM = donor': True,
        'low = one 2048^2 DXT5': tl == [(8, 2048, 2048)],
    }
    dsd = sdf.load(sdf.stock_path(dn))
    checks['SDFX/SDFB/SDFM = donor'] = (dsd.layers == s.layers and dsd.B == s.B and dsd.M == s.M and
                                        dsd.L['tex_w'] == s.L['tex_w'])
    txt = 'stage%02d.sdf: %d layers, SDFB %dx%d, tex_w %d; donor stage%02d.g1t: %d textures (%d layers + %d blend ' \
          '%dx%d); low %s' % (nn, n, s.B[0], s.B[1], s.L['tex_w'], dn, len(tx), sum(1 for t in tx if t[0] == 8),
                             sum(1 for t in tx if t[0] == 7), tx[-1][1], tx[-1][2], tl)
    bad = [c for c, v in checks.items() if not v]
    return not bad, txt + ('' if not bad else ' FAILED: ' + ', '.join(bad))


# ---------------------------------------------------------------- build
def build(k):
    nn = k + 1
    od = out_dir(k)
    os.makedirs(od, exist_ok=True)
    ok, txt = ground_check(k)
    print('k=%d ground: %s -> %s' % (k, 'ok' if ok else 'FAIL', txt))
    if not ok:
        raise SystemExit('ground textures do not agree with the SDF')
    dn = donor(k)
    for src, dst in (('stage%02d.g1t' % dn, 'stage%02d.g1t' % nn), ('stage%02dlow.g1t' % dn, 'stage%02dlow.g1t' % nn)):
        painted = os.path.join(SDF_DIR, dst)   # ground_paint.py's pair (sdf_compile.py writes it), else the donor's
        shutil.copyfile(painted if os.path.exists(painted) else os.path.join(PC, 'stage', 'ground', src),
                        os.path.join(od, dst))
    # the terrain with finer hills outside the walkable ground (hills.py, ps2_maps.md "Finer hills")
    s = sdf.load(os.path.join(SDF_DIR, 'stage%02d.sdf' % nn))
    rep = hills.finish(os.path.join(od, 'stage%02d-NoEnter.celbin' % nn), os.path.join(od, 'S%02d-Opl2.bin' % nn), nn, s)
    data = sdf.write(s)
    errs = sdf.check(sdf.parse(data), strict_cover=True)
    if errs:
        raise SystemExit('stage%02d.sdf: %s' % (nn, '; '.join(errs[:3])))
    with open(os.path.join(od, 'stage%02d.sdf' % nn), 'wb') as f:
        f.write(data)
    print('  hills: %s' % rep)
    far = horizon.from_pc(nn, os.path.join(PC, 'stage', 'ground'))     # mountains on the horizon, maps 26 and 27
    for name, blob in zip(('stage%02dfar.sdf', 'stage%02dfar.g1t'), far or ()):
        with open(os.path.join(od, name % nn), 'wb') as f:
            f.write(blob)
    files = {
        'area%02d.bin' % nn: ps2fmt.load(37 + k),
        'alg%02d.bin' % nn: convert_alg(k),
        'S%02d-Act.bin' % nn: ACT_TABLES.get(k, ACT_EMPTY),
        'WinCamera%02d.bin' % nn: convert_camera(k),
        'gimmickpac-%02d.bin' % nn: gimmick_sub(k),
        'sndstg%02d.bin' % nn: open(os.path.join(PC, 'sound', 'sndstg', 'sndstg00.bin'), 'rb').read(),
    }
    for name, data in files.items():
        with open(os.path.join(od, name), 'wb') as f:
            f.write(data)
    live = sum(1 for i in range(0, 1720, 43) if any(b != 0xFF for b in files['gimmickpac-%02d.bin' % nn][i + 1:i + 43]))
    print('k=%d logic: area %d B, alg %d B, WinCamera %s, gimmickpac records with data %d' % (
        k, len(files['area%02d.bin' % nn]), len(files['alg%02d.bin' % nn]),
        struct.unpack('<24i', files['WinCamera%02d.bin' % nn])[:6], live))


def build_all(ks):
    for k in ks:
        build(k)
    g = gimmickpac_extended()
    with open(os.path.join(MAPS_DIR, 'gimmickpac.bin'), 'wb') as f:
        f.write(g)
    print('gimmickpac.bin: %d records, %d bytes (0-22 stock, 23 empty, 24-28 = PS2 23-27)' % (len(tbl(g)), len(g)))


# ---------------------------------------------------------------- validation
def validate():
    print('area: PS2 37+k vs PC')
    same = [k for k in range(23) if ps2fmt.load(37 + k) == open(os.path.join(PC, 'area', 'area%02d.bin' % k), 'rb').read()]
    print('  identical on %d / 23 (differ: %s)' % (len(same), [k for k in range(23) if k not in same]))
    print('alg: PS2 129+k rows flipped within H vs PC (bit agreement in the map rectangle; sections 2-3 equality)')
    tot = [0, 0, 0]
    for k in range(23):
        W, H = pc_rows(k)
        a = convert_alg(k, H)
        p = open(os.path.join(PC, 'algo', 'alg%02d.bin' % k), 'rb').read()
        raw = ps2fmt.load(129 + k)
        res = []
        for si, (off, size) in enumerate(tbl(p)[:2]):
            for name, src in (('conv', a), ('copy', raw)):
                ag = sum(1 for z in range(H) for x in range(W)
                         if (src[off + z * 48 + x // 8] >> (x % 8) & 1) == (p[off + z * 48 + x // 8] >> (x % 8) & 1))
                res.append(ag / (W * H))
                if name == 'conv':
                    tot[si] += ag
            tail = a[off + H * 48:off + size] == p[off + H * 48:off + size]
            res.append(tail)
        tot[2] += W * H
        s23 = [a[o:o + s] == p[o:o + s] for o, s in tbl(p)[2:]]
        print('  %2d sec0 %.4f (as-is %.4f, rows>=H equal %s)  sec1 %.4f (as-is %.4f, rows>=H equal %s)  '
              'sec2/3 equal %s  whole file equal %s' % (k, res[0], res[1], res[2], res[3], res[4], res[5], s23, a == p))
    print('  pooled sec0 %.4f sec1 %.4f' % (tot[0] / tot[2], tot[1] / tot[2]))
    print('WinCamera: converted PS2 889+k == PC on %d / 23' % sum(
        convert_camera(k) == open(os.path.join(PC, 'action', 'location', 'WinCamera%02d.bin' % k), 'rb').read()
        for k in range(23)))
    pc = open(os.path.join(PC, 'common', 'gimmickpac.bin'), 'rb').read()
    same = [k for k in range(23) if gimmick_sub(k) == pc[tbl(pc)[k][0]:tbl(pc)[k][0] + tbl(pc)[k][1]]]
    print('gimmickpac: PS2 sub-file k == PC record k on %d / 23 (differ: %s)' % (
        len(same), [k for k in range(23) if k not in same]))
    acts = {k: open(os.path.join(PC, 'stage', 'action', 'S%02d-Act.bin' % k), 'rb').read() for k in range(23)}
    print('Act: the 16-byte empty form is shipped by maps %s' % [k for k, v in acts.items() if v == ACT_EMPTY])
    e24 = open(os.path.join(PC, 'sound', 'sndstg', 'sndstg00.bin'), 'rb').read()
    print('sndstg: 24-byte form %s shipped by maps %s' % (e24.hex(), [
        k for k in range(23) if open(os.path.join(PC, 'sound', 'sndstg', 'sndstg%02d.bin' % k), 'rb').read() == e24]))
    print('ground textures:')
    for k in NEW:
        ok, txt = ground_check(k)
        print('  k=%d %s %s' % (k, 'ok' if ok else 'FAIL', txt))


# ---------------------------------------------------------------- files.tsv
# (group, archive path pattern, local name pattern, method, source, confidence, note)
FILES = [
    ('ground', 'stage/ground/stage{nn}.sdf', 'stage{nn}.sdf', 'derive', 'PS2 1032+k part 0 heights; layers from PC donor S{dn}', 'med',
     'compiled by sdf_compile.py (§8), hills made finer by hills.py'),
    ('ground', 'stage/ground/stage{nn}.g1t', 'stage{nn}.g1t', 'derive', 'PC stage{dn}.g1t layers; blend maps painted from PS2 STEP 1144+k + briefing 948+k', 'med',
     'ground_paint.py (§13.3): the donor\'s DXT5 layers, new DXT3 blend maps; SDFT/SDFC from the same paint; verified against the SDF'),
    ('ground', 'stage/ground/stage{nn}low.g1t', 'stage{nn}low.g1t', 'derive', 'PC stage{dn}low.g1t fit + the painted weights', 'med',
     'ground_paint.py bake_low (§13.3): 2048^2 DXT5 of the painted ground; only drawn far away'),
    ('objects', 'stage/obj/S{nn}-ModelH.bin', 'S{nn}-ModelH.bin', 'borrow+convert', 'PC donors + PS2 part 3', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-ModelM.bin', 'S{nn}-ModelM.bin', 'borrow', 'PC donors', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-ModelL.bin', 'S{nn}-ModelL.bin', 'borrow+convert', 'PC donors + PS2 part 3', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-ModelC.bin', 'S{nn}-ModelC.bin', 'borrow+convert', 'PC donors + PS2 part 5', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-ModelR.bin', 'S{nn}-ModelR.bin', 'derive', 'stage_water.py: shallow water from PS2 STEP 0x?B (+ the Tong Gate sheet); empty pack on He Bei', 'med', '§11, §13'),
    ('objects', 'stage/obj/S{nn}-Model.g1t', 'S{nn}-Model.g1t', 'borrow+convert', 'PC donors + PS2 1004+k', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-Opl2.bin', 'S{nn}-Opl2.bin', 'convert', 'PS2 1032+k part 7 + ACT/POIN', 'med', '§6-7'),
    ('objects', 'stage/obj/S{nn}-Coll.bin', 'S{nn}-Coll.bin', 'derive', 'from ModelC', 'high', '§7.3'),
    ('cells', 'stage/cell/S{nn}-step.bin', 'S{nn}-step.bin', 'convert', 'PS2 STEP 1144+k', 'med',
     '2x, rows flipped, 0xBB->0x00 0x7B->0x70 0x8B->0x82; stock agreement 0.14-1.00 (pooled 0.59): PC re-painted codes'),
    ('cells', 'stage/cell/S{nn}-SlopeCell.bin', 'S{nn}-SlopeCell.bin', 'convert', 'PS2 1032+k part 0 vertex alpha', 'med',
     'same codes as NoEnter; stock SlopeCell = NoEnter + PC steep cells, agreement from PS2 0.70-0.98 (pooled 0.925)'),
    ('cells', 'stage/cell/S{nn}-BurnedCell.bin', 'S{nn}-BurnedCell.bin', 'derive', 'Opl2 + Coll footprints; PS2 STEP 0x?B (water)', 'med',
     'object-collision gates: bit 1 (0x02) floor-facing Coll cells, bit 2 (0x04) all Coll cells, 1-cell dilation '
     '(stage_cells.burned_cells; stock bit 1 P 0.91 R 0.85); all-zero disables every prop collision; bit 3 (water) = stage_wet.bit3_cells (§13)'),
    ('cells', 'stage/cell/stage{nn}-NoEnter.celbin', 'stage{nn}-NoEnter.celbin', 'convert', 'PS2 1032+k part 0 vertex alpha', 'high',
     'walk codes 0-5, one PS2 cell -> 2x2; stock agreement 0.96-1.00 on 21/23 maps (pooled 0.963)'),
    ('cells', 'stage/cell/stage{nn}-Slope.celbin', 'stage{nn}-Slope.celbin', 'convert', 'same as SlopeCell', 'med',
     'never loaded by the exe (no archive load of 0x298+map); written for completeness'),
    ('cells', 'stage/cell/stage{nn}-SoukaArea.celbin', 'stage{nn}-SoukaArea.celbin', 'author', 'all 1', 'med',
     'all-1 is the stock form on maps 0, 1, 5, 15, 18, 19, 22'),
    ('logic', 'area/area{nn}.bin', 'area{nn}.bin', 'copy', 'PS2 entry {area}', 'high', 'PS2 = PC on 20/23 maps'),
    ('logic', 'algo/alg{nn}.bin', 'alg{nn}.bin', 'convert', 'PS2 entry {alg}', 'high',
     'grid sections 0-1 rows flipped within H, sections 2-3 copied; stock agreement 0.93-1.00 (21/23)'),
    ('logic', 'stage/action/S{nn}-Act.bin', 'S{nn}-Act.bin', 'author', 'stock empty form (S01); S26, S27, S28: ACT_TABLES', 'med',
     'no gimmick actions, except Tong Gate (S26): flood 0x43 and floodgate 0x40 records (§16.5, §17); Ru Xu Kou (S27) '
     'and Jie Ting (S28): set pieces (§21, §25)'),
    ('logic', 'action/location/WinCamera{nn}.bin', 'WinCamera{nn}.bin', 'convert', 'PS2 entry {cam}', 'high',
     'transform exact on 23/23 stock maps'),
    ('logic', 'common/gimmickpac.bin [record {nn}]', 'gimmickpac-{nn}.bin', 'copy', 'PS2 entry 11 sub-file {k}', 'high',
     'PS2 = PC on 19/23; the assembled 29-record pack is ../gimmickpac.bin'),
    ('ui', 'ui/minimap/mm{nn}.lzp', 'mm{nn}.lzp', 'convert', 'PS2 entry 1445 (MMAP) picture {k}', 'med',
     'LZP2(G1T, bytes B,G,R,A), 1 px per cell, alpha = the PS2 picture\'s; colours fitted to stock PC tones (minimap.py, §13.4)'),
    ('sound', 'sound/sndstg/sndstg{nn}.bin', 'sndstg{nn}.bin', 'borrow', 'PC sndstg00.bin', 'high', 'stock 24-byte empty form'),
]


def write_files_tsv(k):
    nn, dn = k + 1, donor(k)
    od = out_dir(k)
    sc = ''
    rows = ['#\tgroup\tarchive path\tfile\tbytes\tsha1\tmethod\tsource\tconfidence\tnote']
    i = 0
    for grp, arch, local, method, src, conf, note in FILES:
        fmt = dict(nn='%02d' % nn, dn='%02d' % dn, k=k, area=37 + k, alg=129 + k, cam=889 + k, mm=976 + k, sc=sc)
        name = local.format(**fmt)
        p = os.path.join(od, name)
        size = os.path.getsize(p) if os.path.exists(p) else -1
        sha = hashlib.sha1(open(p, 'rb').read()).hexdigest()[:12] if size >= 0 else 'MISSING'
        if name.startswith('gimmickpac'):
            num = 'x'  # a record of the shared common/gimmickpac.bin, not an archive entry of its own
        else:
            i += 1
            num = str(i)
        rows.append('\t'.join((num, grp, arch.format(**fmt), name, str(size), sha, method, src.format(**fmt), conf,
                               note.format(**fmt))))
    if k == 25:
        p = os.path.join(od, 'S26-step2.bin')
        if os.path.exists(p):
            rows.append('x\tcells\tstage/cell/S26-step2.bin (no PC slot)\tS26-step2.bin\t%d\t%s\tconvert\tPS2 STEP 1174\t'
                        'low\toptional; the exe loads step2 only for maps 2 and 12 (FUN_004825e0)' % (
                            os.path.getsize(p), hashlib.sha1(open(p, 'rb').read()).hexdigest()[:12]))
    missing = [r for r in rows if '\tMISSING\t' in r]
    with open(os.path.join(od, 'files.tsv'), 'w', newline='\n', encoding='utf-8') as f:
        f.write('\n'.join(rows) + '\n')
    print('k=%d: files.tsv %d archive files + extras, missing %d' % (k, sum(1 for r in rows[1:] if not r.startswith('x')),
                                                                    len(missing)))
    for r in missing:
        print('  MISSING', r.split('\t')[3])


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'build'
    ks = [int(x) for x in a[1:]] or list(NEW)
    if cmd == 'build':
        build_all(ks)
    elif cmd == 'validate':
        validate()
    elif cmd == 'files':
        for k in ks:
            write_files_tsv(k)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
