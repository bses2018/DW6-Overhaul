"""Prototype: build a PC object layout (Opl2 + merged KLDM H/M/L + merged G1T) for a PS2 map.

Static, standard library only. Run with `python -I` (or through pairing.py layout ...).

    python -I stage_layout.py K [--out DIR]          PS2 map K (23-27): pairing from all 23 shared maps
    python -I stage_layout.py K --objects [--out DIR] the same objects without the water (no ModelR / Opl2w) and with
                                                      the rockslide boulders on a flat stand-in ground, into
                                                      extracted/port/stage_maps/objects/ps2_KK: what
                                                      sdf_compile.py reads (objects_dir), so the terrain does not
                                                      depend on the full layout, which is built from it
    python -I stage_layout.py K K ... [options]       several maps side by side, each in a process of its own (up to
                                                      --jobs N, default env DW6_JOBS, else CPU threads - 1); the same
                                                      files as one run per map, the printout in the order given
    python -I stage_layout.py K --holdout [--verify]  shared map K rebuilt without its own votes, and
                                                      compared with the real PC S##-Opl2.bin
    python -I stage_layout.py K --insample --verify   same, with map K's own votes (writer upper bound)
    python -I stage_layout.py K --identity --verify   shared map K's real placements and models pushed through
                                                      the merge path only (first in-game test candidate)
    options: --no-props (new maps: leave the unpaired PS2 groups out instead of converting them),
             --props (shared maps: also convert their unpaired groups), --tex-scale N (converted textures, default 2),
             --sheets (also convert flat water-like sheets without collision; left in missing.tsv by default)
    python -I stage_layout.py gates                   the gate rule (gate_group) on the shared maps' kind-6
                                                      groups against their PC placements, and its picks on 23-27
    python -I stage_layout.py camps                   the camp slot rule (slot_group) against the shared maps' real
                                                      camp door / main / corner groups, and the ACT points 23-27 claim

Output in extracted/port/stage_maps/ps2_KK/ (nothing is written under DW6 PC/):
    S##-Opl2.bin       model table, placements, sec3/sec4 copied from the donors with remapped
                       part / G1M indices, sec5 from the primary donor with remapped H indices
    S##-ModelH/M/L/C.bin KLDM packs: only the G1Ms the layout uses, texture indices remapped
    S##-ModelR.bin     water meshes of S##-Opl2w.bin, from stage_water.py (an empty 16-byte pack on the maps
                       without a PS2 water sheet)
    S##-Opl2w.bin      water placements (stage_water.py; only Tong Gate has PS2 water)
    S##-Coll.bin       COLK entries matching ModelC (sec4 word 3 indexes both)
    S##-Model.g1t      only the textures those G1Ms use (byte-identical ones stored once)
    manifest.tsv       new model id -> donor stage, donor model, PS2 groups; and G1M / texture origins
    converted.tsv      PS2 groups with no PC model, converted from PS2 geometry by ps2_props.py (new model id,
                       new H/L/C G1M and texture indices, PS2 and H bounding boxes, sec4 type and how it was picked)
    missing.tsv        PS2 groups with no PC model that were not converted, with the reason (by default on the new
                       maps: only the flat water-like sheet of Tong Gate)
Not produced: every ground / cell / logic file.

Mapping rules (pairing.py): one PS2 part-7 group = one PC Opl2 model (+ extras the PC split off),
placed at (t0.x, -t0.y, rows*500 - t0.z) with ry = -ry_ps2. group field = base*100 + part when a
PS2 ACT part or POIN ARCH/CORP point lies within 2 units of the placement, else -1 (about half of
the real PC structure groups are recovered this way; see docs/re/ps2_maps.md).

Template models (not PS2 groups): every stock PC map places one collision-only model per sec4 part type 12-19 at
(0, 0, 0), ry 0, group -1. FUN_004bb680 looks these types up in COpl+0x20 (the sec4 parts) to register siege
weapons (12 catapult, 13 battering ram, 14 spread bow, 15 ballista, 16 tiger tank) and bullets 247/246/1+245
(17/18/19); a map without them crashes there (guard C-EFFECTID). The layout copies them from the primary donor
(TEMPLATE_TYPES; docs/re/ps2_maps.md section 12).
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
import ps2_families  # noqa: E402
import ps2_props  # noqa: E402
import stage_gimmick  # noqa: E402
import stage_setpieces  # noqa: E402
import stage_decks  # noqa: E402

G1T_HDR = 0x1C
# PS2 group kinds never matched to a PC structure placement on maps 1, 4, 7, 12, 17 (19-21 scenery fences, 102/112
# walls); groups of these kinds keep group -1 even when an ACT/POIN point is close.
NEVER_STRUCT = {19, 20, 21, 27, 33, 102, 111, 112}
# sec4 part types of the origin template models that all 23 stock maps carry (one model, one part, one placement
# each; identical sec4 record, model bbox and Coll entry on every map). Type 2 is the boat pool: one model with an H
# mesh and a C floor (bbox 166 x 131 x 657, identical sec4 body on all 23 maps), 16 placements at the origin.
# FUN_004c1150 counts the type-2 objects into CStageBoatManager [0x75C4B4]+8, FUN_004c0b50 hands each to it
# (FUN_004d0da0), and a boat unit takes one in FUN_004d0bd0 (water flag stage+0x27FC0 set). Without them no unit
# gets a boat (docs/re/ps2_maps.md section 14.5).
TEMPLATE_TYPES = (2,) + tuple(range(12, 20))


def template_models(st):
    """-> [(model id, [placement rows])] of stage st's origin template models (TEMPLATE_TYPES)."""
    by = collections.defaultdict(list)
    for q in st.opl['places']:
        by[q[9]].append(q)
    out = []
    for a in sorted(by):
        qs = by[a]
        if any(q[0] or q[1] or q[2] for q in qs):
            continue
        _, _, plist = pc_stage.sec3_record(st.opl['sec3'][a])
        types = [pc_stage.sec4_lods(st.opl['sec4'][x[0]])[4] for x in plist]
        if types and all(t in TEMPLATE_TYPES for t in types):
            out.append((a, qs))
    return out


# ---------------------------------------------------------------- G1M / G1T helpers
def g1m_tex_slots(g):
    """-> list of byte offsets of the u16 texture indices in the G1MG material section."""
    out = []
    hs = struct.unpack_from('<I', g, 12)[0]
    c = hs
    while c + 12 <= len(g):
        csz = struct.unpack_from('<I', g, c + 8)[0]
        if g[c:c + 4] == b'GM1G':
            nsec = struct.unpack_from('<I', g, c + 0x2C)[0]
            s = c + 0x30
            for _ in range(nsec):
                t, ss = struct.unpack_from('<II', g, s)
                if t == 0x10002:
                    nm = struct.unpack_from('<I', g, s + 8)[0]
                    q = s + 12
                    for _ in range(nm):
                        ntex = struct.unpack_from('<I', g, q + 4)[0]
                        for j in range(ntex):
                            out.append(q + 16 + 12 * j)
                        q += 16 + 12 * ntex
                s += ss
        c += csz
    return out


def g1t_split(d):
    """-> list of (flag, blob) per texture."""
    size, tab, cnt = struct.unpack_from('<3I', d, 8)
    flags = struct.unpack_from('<%dI' % cnt, d, G1T_HDR)
    offs = list(struct.unpack_from('<%dI' % cnt, d, tab)) + [size - tab]
    return [(flags[i], d[tab + offs[i]:tab + offs[i + 1]]) for i in range(cnt)], d[:G1T_HDR]


def g1t_build(hdr, items):
    n = len(items)
    tab = G1T_HDR + 4 * n
    out = bytearray(hdr[:G1T_HDR])
    out += struct.pack('<%dI' % n, *(f for f, _ in items))
    offs, o = [], 4 * n
    for _, b in items:
        offs.append(o)
        o += len(b)
    out += struct.pack('<%dI' % n, *offs)
    for _, b in items:
        out += b
    struct.pack_into('<3I', out, 8, len(out), tab, n)
    return bytes(out)


def kldm_build(tag, blobs):
    return b'KLDM0060' + struct.pack('<I', len(blobs)) + tag.encode('ascii') + b'\0\0' + b''.join(blobs)


# ---------------------------------------------------------------- layout
def act_groups(k):
    """PS2 ACT parts and POIN ARCH/CORP points -> [(x_pc, z_pc, group = base*100 + part)].
    On 5 shared maps these explain 807 of the 1,604 PC structure groups (ACT 639, CORP 101, ARCH 67)."""
    R = PR.rows(k)
    out = []
    try:
        hdr, parts, ns, sp = ps2_families.act(k)
        out += [(a[4], R * 500 - a[6], (a[0] >> 8) * 100 + (a[0] & 255)) for a in parts + sp]
    except Exception:
        pass
    try:
        po = ps2_families.poin(k)
        for tag in ('ARCH', 'CORP'):
            out += [(x, R * 500 - z, (i >> 8) * 100 + (i & 255)) for i, x, y, z in po[tag][2]]
    except Exception:
        pass
    return out


def struct_group(acts, g):
    """Opl2 group field of a PS2 group: base*100 + part of an ACT/POIN point within 2 units, else for a gate
    (kind 6) the gate point (base >= 32, part 1) inside its footprint, else -1."""
    if g['kind'] in NEVER_STRUCT:
        return -1
    X, Y, Z = g['pos']
    for ax, az, gid in acts:
        if abs(ax - X) < 2 and abs(az - Z) < 2:
            return gid
    return gate_group(acts, g) if g['kind'] == GATE_KIND else -1


GATE_KIND = 6


def gate_group(acts, g):
    """A stage gate's ACT point sits on the gate model (model-local (1500, 389-919) on the 14 stock gates), not at
    its origin, and every stock gate placement carries that point's group (32 + i)*100 + 1 (the object loader
    splits it at 0x493bc3 into gate index and part). -> the gid of the gate point inside the group's PC bbox
    (nearest its centre), or -1. On the shared maps this gives the PC group on 10 of 10 kind-6 groups the 2-unit
    match misses (stage_layout.py gates)."""
    X, Y, Z = g['pos']
    b = g['bbox_pc']
    c, s = math.cos(g['ry_pc']), math.sin(g['ry_pc'])
    best = None
    for ax, az, gid in acts:
        if gid // 100 < 32 or gid % 100 != 1:
            continue
        dx, dz = ax - X, az - Z
        lx, lz = dx * c - dz * s, dx * s + dz * c   # inverse of the placement rotation
        if b[0] - 1 <= lx <= b[3] + 1 and b[2] - 1 <= lz <= b[5] + 1:
            dd = math.hypot(lx - (b[0] + b[3]) / 2, lz - (b[2] + b[5]) / 2)
            if best is None or dd < best[0]:
                best = (dd, gid)
    return best[1] if best else -1


# sec5 +0x34 role of a part's type (the same 250-row column on all 23 stock maps) -> the base slot the camp manager
# FUN_004c1fd0 files the part under (base = group / 100 < 20, part = group % 100): role 1 (type 94) and 25 (type 92,
# a gate body) -> door slot [part], ACT parts 1-4; 19 (type 125) -> the base main object, ACT part 5; 22/23 (types
# 41/42, corner towers) -> the +0x18 list, ACT parts 6-9.
ROLE_SLOT = {1: 'door', 25: 'door', 19: 'main', 22: 'corner', 23: 'corner'}
_roles = {}


def part_slot(part):
    return 'door' if 1 <= part <= 4 else 'main' if part == 5 else 'corner' if 6 <= part <= 9 else None


def model_roles(ks, a):
    """sec5 +0x34 roles of donor model (ks, a)'s parts."""
    if (ks, a) not in _roles:
        opl = PR.stage(ks).opl
        s5 = opl['sec5']
        o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0] + 4
        _, _, parts = pc_stage.sec3_record(opl['sec3'][a])
        _roles[(ks, a)] = tuple(struct.unpack_from('<i', s5, o + 100 * pc_stage.sec4_lods(opl['sec4'][pt[0]])[4] + 0x34)[0]
                                for pt in parts)
    return _roles[(ks, a)]


def slot_group(acts, pos, ry, bbox, slot):
    """The ACT point of a base slot class (part_slot) inside a placed model's rotated bbox, nearest its centre.
    A camp's ACT door point sits in the gate opening (model-local (2500, -55) on the 14-member camp gate, (1500, 419)
    on a gate body), its corner points on the corner tower, not at the placement origin, so the 2-unit match misses
    them; every stock PC camp door, main object and corner tower carries that point's group (stage_layout.py camps)."""
    X, Z = pos[0], pos[2]
    c, s = math.cos(ry), math.sin(ry)
    best = None
    for ax, az, gid in acts:
        if not 0 <= gid < 2000 or part_slot(gid % 100) != slot:
            continue
        dx, dz = ax - X, az - Z
        lx, lz = dx * c - dz * s, dx * s + dz * c
        if bbox[0] - 1 <= lx <= bbox[3] + 1 and bbox[2] - 1 <= lz <= bbox[5] + 1:
            dd = math.hypot(lx - (bbox[0] + bbox[3]) / 2, lz - (bbox[2] + bbox[5]) / 2)
            if best is None or dd < best[0]:
                best = (dd, gid)
    return best[1] if best else -1


def model_group(acts, g, grp, ks, a):
    """Group field of donor model (ks, a) placed for PS2 group g whose group-level match is grp: a model with a camp
    slot role takes its own slot's ACT point (one PS2 camp gate group becomes door, corner and wall models with
    different groups); else grp."""
    if ks == 'ps2':
        return grp
    roles = model_roles(ks, a)
    slot = next((ROLE_SLOT[r] for r in roles if r in ROLE_SLOT), None)
    if slot is None or (25 in roles and grp // 100 >= 32):
        return grp
    gid = slot_group(acts, g['pos'], g['ry_pc'], PR.stage(ks).model_bbox(a), slot)
    return gid if gid != -1 else grp


def gimmick_gates(placed):
    """Gate bodies (a role-25 part) left without a stage gate or camp door group -> 7100, 7101, ... in placement
    order: every gate body on the 23 stock maps has a group, and the 14 with no ACT point are 71xx."""
    n = 0
    for p in placed:
        ks, a = p['src']
        if ks != 'ps2' and p['grp'] == -1 and 25 in model_roles(ks, a):
            p['grp'] = 7100 + n
            n += 1
    return n


def rail_chain(ps2, pc, tol=40):
    """Local (x, z) offsets of the extra copies of a short PC rail that fill a longer PS2 rail, or [].

    The PC remade the PS2 fence and rail runs (PS2 pieces 1,000 or 2,000 long, straight or a 1,000 x 1,000 corner)
    as pieces of half that size: on He Fei (S10) each PS2 1,000 rail is matched by a 490 PC rail at its pivot and a
    second PC piece at local +500 along the run (ps2_maps.md §20.4). The pairing sends one PS2 group to one PC model,
    so the new maps got only the first piece of each run: rails with a gap every other piece, which on curved
    mountain paths read as segments veering off. n = round(PS2 length / PC length) copies, stepped from the anchor
    bounds they share to the far PS2 bounds. Flat PS2 strips (height < 40) paired with a rail are a shape mismatch,
    not a chain."""
    la = max(ps2[3] - ps2[0], ps2[5] - ps2[2])
    lb = max(pc[3] - pc[0], pc[5] - pc[2])
    n = int(round(la / lb)) if lb > 0 else 1
    if n < 2 or n > 8 or (ps2[4] - ps2[1] < 40 and pc[4] - pc[1] > 60):
        return []
    step = []
    for lo_a, hi_a, lo_b, hi_b in ((ps2[0], ps2[3], pc[0], pc[3]), (ps2[2], ps2[5], pc[2], pc[5])):
        if abs(lo_a - lo_b) <= tol and abs(hi_a - hi_b) <= tol:
            step.append(0.0)
        elif abs(lo_a - lo_b) <= tol and hi_a > hi_b + tol:
            step.append((hi_a - hi_b) / (n - 1))
        elif abs(hi_a - hi_b) <= tol and lo_a < lo_b - tol:
            step.append((lo_a - lo_b) / (n - 1))
        else:
            return []
    return [(step[0] * i, step[1] * i) for i in range(1, n)]


RAIL_END = 60.0   # rail_rise: vertices this close to either end of the run (along the chain) give the end's top
_PS2_VERTS = {}


def ps2_model_verts(k, model):
    """Vertices of PS2 map k's part-3 model, in the PC axes of its own frame (x, -y, -z), as group_bbox_pc."""
    key = (k, model)
    if key not in _PS2_VERTS:
        import ps2_geom
        if k not in _PS2_VERTS:
            _PS2_VERTS[k] = ps2_geom.model_table(k)
        p3, recs, offs = _PS2_VERTS[k]
        vs = []
        if model < len(offs) and offs[model][0]:
            for b in ps2_geom.decode_model(p3, *offs[model])[1]:
                vs += [(x, -y, -z) for x, y, z in b['pos']]
        _PS2_VERTS[key] = vs
    return _PS2_VERTS[key]


def rail_rise(verts, far):
    """Rise of a PS2 rail run's top from its anchor end to its far end, along the chain direction `far` (the local
    offset of the last chain piece): the highest vertex within RAIL_END of each end. The PS2 run is one rigid
    piece, so its top line is the line the chained PC pieces follow (ps2_maps.md 24). 0 without vertices."""
    n = math.hypot(*far)
    if not verts or n == 0:
        return 0.0
    ux, uz = far[0] / n, far[1] / n
    ts = [(v[0] * ux + v[2] * uz, v[1]) for v in verts]
    t0, t1 = min(t for t, _ in ts), max(t for t, _ in ts)
    return (max(y for t, y in ts if t >= t1 - RAIL_END) -
            max(y for t, y in ts if t <= t0 + RAIL_END))


_GROUND = {}


def objects_dir(k):
    """The objects-only build of map k (build(objects=True)), read by sdf_compile.objects_dir."""
    return os.path.join(PR.OUT, 'objects', 'ps2_%02d' % k)


def ground_sampler(k):
    """-> f(x, z): bilinear SDF ground height of map k (the built PS2-derived SDF for 23-27, the stock one otherwise),
    or None when the file is missing. Used by stage_setpieces (the rockslide descent paths). The chained rail pieces
    stepped by it until ps2_maps.md 24; they follow the PS2 run's own top line now (rail_rise)."""
    if k not in _GROUND:
        import sdf
        p = (os.path.join(sdf.ROOT, 'extracted', 'port', 'stage', 'sdf', 'stage%02d.sdf' % (k + 1)) if k in PR.NEW
             else sdf.stock_path(k))
        f = None
        if os.path.exists(p):
            s = sdf.load(p)
            W, H, hs = s.L['cells_x'], s.L['cells_z'], s.L['hscale']
            Y = [v * hs for v in s.heights]   # (W + 1) x (H + 1) vertices, 250 apart, rows = +z

            def f(x, z, W=W, H=H, Y=Y):
                fx = min(max(x / 250.0, 0.0), W - 1e-3)
                fz = min(max(z / 250.0, 0.0), H - 1e-3)
                cx, cz = int(fx), int(fz)
                tx, tz = fx - cx, fz - cz
                j = cz * (W + 1) + cx
                return ((Y[j] * (1 - tx) + Y[j + 1] * tx) * (1 - tz) +
                        (Y[j + W + 1] * (1 - tx) + Y[j + W + 2] * tx) * tz)
        _GROUND[k] = f
    return _GROUND[k]


def plan(k, holdout):
    table, per = PR.load_table(exclude=(k,) if holdout else ())
    mt = PR.member_table(table)
    pm = PR.PS2Map(k)
    acts = act_groups(k)
    placed, missing = [], collections.defaultdict(list)
    for gi, g in enumerate(pm.groups):
        if g['kind'] & 0x80000000:
            # PS2 template objects at the map origin; the PC ones are ordinary Opl2 models placed at the
            # origin, copied from the primary donor in build() (TEMPLATE_TYPES)
            continue
        pr = PR.predict(table, g['key'])
        if pr is None and len(g['mem']) == 1:
            pr = PR.predict(mt, g['key'].split('@')[0])
        if pr is None:
            missing[g['key']].append(gi)
            continue
        (ks, a, extra, sig), share, n, nsig = pr
        grp = struct_group(acts, g)
        for m in (a,) + tuple(extra):
            placed.append({'g': gi, 'src': (ks, m), 'pos': g['pos'], 'ry': g['ry_pc'], 'grp': model_group(acts, g, grp, ks, m),
                           'sig': sig if m == a else None, 'share': share})
        # short PC rails filling a longer PS2 rail run (scenery only): same ry, offset along the run. Rotation sense
        # as the engine's (checked on S10: the stock second pieces sit at pivot + R(ry) (lx, lz)). y follows the PS2
        # run's own top line, piece i of n at pivot y + rise * i / n (rail_rise): the PS2 run is one rigid piece
        # standing where the PS2 put it, on the PS2 ground the map is built from. The 12-20 rule (pivot y + the
        # ground rise to the piece, capped at 0.4 per unit) dropped pieces by up to 330 where a run bridges lower
        # ground: a diagonal's second piece over the downhill side of a bend, a run along a wall top (ps2_maps.md 24).
        if not extra and grp == -1 and len(g['mem']) == 1 and placed[-1]['grp'] == -1:
            c, s = math.cos(g['ry_pc']), math.sin(g['ry_pc'])
            x, y, z = g['pos']
            offs = rail_chain(g['bbox_pc'], PR.stage(ks).model_bbox(a))
            rise = rail_rise(ps2_model_verts(k, g['mem'][0]['model']), offs[-1]) if offs else 0.0
            for i, (lx, lz) in enumerate(offs, 1):
                wx, wz = x + lx * c + lz * s, z - lx * s + lz * c
                wy = y + rise * i / (len(offs) + 1)
                placed.append({'g': gi, 'src': (ks, a), 'pos': (wx, wy, wz),
                               'ry': g['ry_pc'], 'grp': -1, 'sig': None, 'share': share, 'chain': True})
    gimmick_gates(placed)
    return pm, placed, missing


def identity_plan(k):
    """The real PC placements of shared map k, as a plan: rebuilding them exercises only the merge path."""
    st = PR.stage(k)
    placed = [{'g': j, 'src': (k, q[9]), 'pos': tuple(q[0:3]), 'ry': q[5], 'grp': q[8], 'sig': None, 'share': 1.0}
              for j, q in enumerate(st.opl['places'])]
    return PR.PS2Map(k), placed, {}


def build(k, holdout=False, out_dir=None, identity=False, props=None, tex_scale=2, log=None, sheets=False,
          objects=False):
    """props: convert the unpaired PS2 groups (ps2_props.py) and place them; default on for the new maps 23-27.
    The converted models are a pseudo-donor 'ps2' appended after the real donors, so everything before them is
    what the donor-only writer produced; they never become the primary donor.
    objects: the objects-only build for the terrain (--objects; sdf_compile.objects_dir): no water files (stage_water
    reads the terrain), the set-piece boulders on a flat ground (stage_setpieces reads the terrain; the boulders have
    no collision, so the placements, Coll, manifest.tsv and converted.tsv the terrain reads are the full build's)."""
    pm, placed, missing = identity_plan(k) if identity else plan(k, holdout)
    deck_stats = {}
    if not identity and not holdout and k in stage_decks.DECKS:
        # Tong Gate: drop the player-only walls across the ship boarding routes (stage_decks.py, tong_gate.md 4)
        placed = stage_decks.apply_placed(k, pm, placed, deck_stats)
    if not identity and not holdout and k in stage_setpieces.SETPIECES:
        # Ru Xu Kou: the two static ships become 72xx show / hide gimmicks (stage_setpieces.py, ps2_maps.md 21;
        # Jie Ting has no ships)
        placed = stage_setpieces.apply_placed(k, pm, placed)
    # origin template models (TEMPLATE_TYPES) from the primary donor, before the converted props so that the
    # donor parts stay ahead of the 'ps2' ones (identity plans already carry the map's own)
    # the rail_chain extras (ps2_maps.md 20.4) are not counted, so the primary donor stays what it was without them
    primary0 = collections.Counter(p['src'][0] for p in placed if not p.get('chain')).most_common(1)[0][0]
    n_templates = 0
    if not identity:
        for a, qs in template_models(PR.stage(primary0)):
            n_templates += 1
            for q in qs:
                placed.append({'g': -1, 'src': (primary0, a), 'pos': (0.0, 0.0, 0.0), 'ry': q[5], 'grp': q[8],
                               'sig': None, 'share': 1.0, 'template': True})
    if props is None:
        props = k in PR.NEW and not identity and not holdout
    ps = None
    conv_stats = {}
    if props and missing:
        extra = stage_setpieces.extra_groups(k, pm) if k in stage_setpieces.SETPIECES else ()
        cprops, ctex, conv_stats = ps2_props.convert_map(k, missing, tex_scale, log=log, sheets=sheets, extra=extra)
        if extra:
            # the rockslide rocks: boulder meshes on 72xx show / hide gimmicks (stage_setpieces.py, ps2_maps.md 21, 25);
            # Jie Ting's cavalry blockade: the 77xx variant switch (25)
            cprops = stage_setpieces.apply_props(k, pm, cprops, conv_stats,
                                                 ground=(lambda x, z: 0.0) if objects else None)
        if k in stage_gimmick.GIMMICKS:
            # Tong Gate's floodgate -> a 64xx Drawbridge gimmick model (stage_gimmick.py, docs/re/ps2_maps.md 17)
            cprops = stage_gimmick.apply(k, pm, cprops, conv_stats)
        if k in stage_decks.DECKS:
            # the deck plates' Coll fills the PC deck frame's hole (stage_decks.py, tong_gate.md 4)
            cprops = stage_decks.widen_plate(k, pm, cprops, deck_stats)
        ps = ps2_props.PropStage(k, cprops, ctex)
        acts = act_groups(k)
        for a, pr in enumerate(cprops):
            for gi in pr.gis:
                g = pm.groups[gi]
                grp = getattr(pr, 'group', None)   # stage_gimmick's fixed gimmick group, else the ACT/POIN match
                placed.append({'g': gi, 'src': ('ps2', a), 'pos': g['pos'], 'ry': g['ry_pc'],
                               'grp': struct_group(acts, g) if grp is None else grp,
                               'sig': None, 'share': None, 'conv': True})
            missing.pop(pr.key, None)   # stage_setpieces' extra groups are not in missing

    def stg(ks):
        return ps if ks == 'ps2' else PR.stage(ks)
    donors = collections.Counter(p['src'][0] for p in placed if p['src'][0] != 'ps2')
    primary = collections.Counter(p['src'][0] for p in placed if p['src'][0] != 'ps2' and not p.get('chain')).most_common(1)[0][0]
    assert primary == primary0, (primary, primary0)
    if ps:
        donors['ps2'] = sum(1 for p in placed if p['src'][0] == 'ps2')
    out_dir = out_dir or (objects_dir(k) if objects else
                          os.path.join(PR.OUT, ('identity_%02d' if identity else 'holdout_%02d' if holdout else 'ps2_%02d') % k))
    os.makedirs(out_dir, exist_ok=True)

    # new model ids, in first-use order
    models = []
    mid = {}
    if identity:  # keep the donor's own numbering, so the output can be compared byte for byte
        st0 = PR.stage(k)
        models = [(k, a) for a in range(len(st0.opl['models']))]
        mid = {src: n for n, src in enumerate(models)}
    for p in placed:
        if p['src'] not in mid:
            mid[p['src']] = len(models)
            models.append(p['src'])
    # parts and G1Ms
    parts, pid = [], {}
    g1ms = {'H': [], 'M': [], 'L': [], 'C': []}
    gid = {'H': {}, 'M': {}, 'L': {}, 'C': {}}
    if identity:
        parts = [(k, i) for i in range(len(st0.opl['sec4']))]
        pid = {src: n for n, src in enumerate(parts)}
        for t in 'HMLC':
            g1ms[t] = [(k, i) for i in range(len(st0.pack(t)))]
            gid[t] = {src: n for n, src in enumerate(g1ms[t])}

    def use_g1m(ks, t, i):
        if i < 0:
            return -1
        if (ks, i) not in gid[t]:
            gid[t][(ks, i)] = len(g1ms[t])
            g1ms[t].append((ks, i))
        return gid[t][(ks, i)]

    sec3 = []
    for ks, a in models:
        st = stg(ks)
        rec = bytearray(st.opl['sec3'][a])
        _, _, plist = pc_stage.sec3_record(bytes(rec))
        for j, (part, *_r) in enumerate(plist):
            if (ks, part) not in pid:
                pid[(ks, part)] = len(parts)
                parts.append((ks, part))
            struct.pack_into('<I', rec, 48 + 64 * j, pid[(ks, part)])
        sec3.append(bytes(rec))
    sec4 = []

    def sec4_rec(ks, part):
        r = bytearray(stg(ks).opl['sec4'][part])
        h, m, l_, c, _ = pc_stage.sec4_lods(bytes(r))
        vals = [use_g1m(ks, 'H', h), use_g1m(ks, 'M', m), use_g1m(ks, 'L', l_), use_g1m(ks, 'C', c)]
        struct.pack_into('<4I', r, 0, *[v & 0xFFFFFFFF for v in vals])
        return bytes(r)
    # converted parts come last (their models are last); their G1Ms are numbered after sec5's, so every pack,
    # the COLK and the G1T of the donor-only layout (--no-props) are a prefix of the files written with props
    sec4 = [sec4_rec(ks, part) for ks, part in parts if ks != 'ps2']
    # sec5 (global object slots -> H G1Ms) from the primary donor
    s5 = bytearray(PR.stage(primary).opl['sec5'])
    a5, b5 = struct.unpack_from('<2I', s5, 0)
    for j in range(b5):
        v = struct.unpack_from('<I', s5, 8 + 4 * j)[0]
        struct.pack_into('<I', s5, 8 + 4 * j, use_g1m(primary, 'H', v))
    sec4 += [sec4_rec(ks, part) for ks, part in parts if ks == 'ps2']
    assert len(sec4) == len(parts)
    # textures
    g1t_items, g1t_hdr, tex_id, tex_dedup = [], None, {}, {}
    g1t_cache = {}
    if ps:
        g1t_cache['ps2'] = (ps.textures, None)
    if identity:
        items0, g1t_hdr = g1t_split(pc_stage.read(k, 'Model.g1t'))
        g1t_cache[k] = (items0, g1t_hdr)
        for i, it in enumerate(items0):
            tex_dedup[(k, i)] = i
            tex_id[(k, i)] = i
            g1t_items.append(it)
    packs_out = {t: [None] * len(g1ms[t]) for t in 'HMLC'}
    # donor G1Ms first, converted ones after: the converted textures are numbered after every donor texture
    for t, n, ks, i in [(t, n, ks, i) for conv in (False, True) for t in 'HMLC'
                        for n, (ks, i) in enumerate(g1ms[t]) if (ks == 'ps2') == conv]:
        g = bytearray(stg(ks).pack(t)[i])
        for off in g1m_tex_slots(bytes(g)):
            old = struct.unpack_from('<H', g, off)[0]
            if (ks, old) not in tex_id:
                if ks not in g1t_cache:
                    g1t_cache[ks] = g1t_split(pc_stage.read(ks, 'Model.g1t'))
                items, hdr = g1t_cache[ks]
                g1t_hdr = g1t_hdr or hdr
                key = (ks, old) if identity else items[old]  # identical textures from two donors stored once
                if key not in tex_dedup:
                    tex_dedup[key] = len(g1t_items)
                    g1t_items.append(key)
                tex_id[(ks, old)] = tex_dedup[key]
            struct.pack_into('<H', g, off, tex_id[(ks, old)])
        packs_out[t][n] = bytes(g)
    # Opl2
    base = PR.stage(primary).opl
    # model table order: the donor's own (a permutation of ids) in identity mode, else id order
    order = [m[8] for m in st0.opl['models']] if identity else list(range(len(models)))
    pos_of = {n: i for i, n in enumerate(order)}
    places = sorted(placed, key=lambda p: pos_of[mid[p['src']]])
    count = collections.Counter(mid[p['src']] for p in placed)
    opl = {'hdr': base['hdr'], 'pl_hdr': base['pl_hdr'], 'sec3_z': base['sec3_z'],
           'sec3_pad': b'', 'sec4_hdr': base['sec4_hdr'], 'sec5': bytes(s5), 'sec3': sec3, 'sec4': sec4,
           'models': [], 'places': []}
    for n in order:
        ks, a = models[n]
        m = list(stg(ks).by_id[a])
        m[8], m[9] = n, count[n]
        opl['models'].append(m)
    for p in places:
        x, y, z = p['pos']
        opl['places'].append([x, y, z, 1.0, 0.0, p['ry'], 0.0, 0.0, p['grp'], mid[p['src']], 0, 0])
    sn = 'S%02d' % (k + 1 if k >= 23 else k)  # PS2 maps 23-27 become PC maps 24-28
    data = pc_stage.build_opl2(opl)
    files = {sn + '-Opl2.bin': data}
    tags = {'H': 'IH', 'M': 'IM', 'L': 'OL', 'C': 'OC'}  # as on all 23 PC maps
    for t in 'HMLC':
        files['%s-Model%s.bin' % (sn, t)] = kldm_build(tags[t], packs_out[t])
    if objects:
        pass   # no water: stage_water builds it from the terrain, which reads this build
    elif k >= 23:
        import stage_water
        files.update(stage_water.files(k))  # ModelR (+ Opl2w): water from the PS2 sheet, or an empty R
    else:
        files[sn + '-ModelR.bin'] = kldm_build('IR', [])  # every PC map but S22 ships a 16-byte empty R
    colls = {}
    entries = []
    if ps:
        colls['ps2'] = ps.colk
    for ks, i in g1ms['C']:
        if ks not in colls:
            colls[ks] = pc_stage.colk_split(pc_stage.read(ks, 'Coll.bin'))
        entries.append(colls[ks][i])
    files[sn + '-Coll.bin'] = pc_stage.colk_build(entries)
    files[sn + '-Model.g1t'] = g1t_build(g1t_hdr, g1t_items)
    for fn, b in files.items():
        with open(os.path.join(out_dir, fn), 'wb') as f:
            f.write(b)
    # self-check: the written Opl2 parses and round-trips, every index is in range
    p2 = pc_stage.parse_opl2(data)
    assert pc_stage.build_opl2(p2) == data
    for r in p2['sec4']:
        h, m, l_, c, _ = pc_stage.sec4_lods(r)
        assert h < len(packs_out['H']) and m < len(packs_out['M']) and l_ < len(packs_out['L'])
        assert c < len(packs_out['C'])
    # every model's parts land on records of the donor parts' types and LOD pattern (sec3 -> sec4 remap check)
    for n, (ks, a) in enumerate(models):
        src, dst = stg(ks).opl, p2
        sp = [x[0] for x in pc_stage.sec3_record(src['sec3'][a])[2]]
        dp = [x[0] for x in pc_stage.sec3_record(dst['sec3'][n])[2]]
        assert len(sp) == len(dp), n
        for i, j in zip(sp, dp):
            s4, d4 = pc_stage.sec4_lods(src['sec4'][i]), pc_stage.sec4_lods(dst['sec4'][j])
            assert s4[4] == d4[4] and [v < 0 for v in s4[:4]] == [v < 0 for v in d4[:4]], (n, i, j)
            assert src['sec4'][i][20:] == dst['sec4'][j][20:], (n, i, j)
    with open(os.path.join(out_dir, 'manifest.tsv'), 'w', newline='\n') as f:
        f.write('# %s object layout built from PS2 map %d (%s). Donor = PC stage the model is copied from.\n'
                % (sn, k, PR.NAMES[k]))
        f.write('# primary donor (sec5 / header): S%02d\n' % primary)
        f.write('new_model\tdonor_stage\tdonor_model\tplacements\tvote_share\tclass\tps2_group_example\n')
        ex = {}
        for p in placed:
            ex.setdefault(mid[p['src']], p)
        dn = lambda ks: 'PS2' if ks == 'ps2' else 'S%02d' % ks  # noqa: E731
        for n, (ks, a) in enumerate(models):
            sh = ex[n]['share']
            if ks == 'ps2':
                f.write('%d\tPS2\t%d\t%d\t\tconverted\t%d\n' % (n, a, count[n], ex[n]['g']))
                continue
            cls = ('template' if ex[n].get('template') else
                   'confident' if sh >= 0.8 else 'likely' if sh >= 0.5 else 'ambiguous')
            f.write('%d\tS%02d\t%d\t%d\t%.2f\t%s\t%d\n' % (n, ks, a, count[n], sh, cls, ex[n]['g']))
        for t in 'HMLC':
            f.write('# Model%s: new index -> donor stage (PS2 = converted), donor G1M index%s\n' % (t, ' (also the Coll.bin entry)' if t == 'C' else ''))
            for n, (ks, i) in enumerate(g1ms[t]):
                f.write('%s%d\t%s\t%d\n' % (t, n, dn(ks), i))
        f.write('# Model.g1t: new index -> donor stage (PS2 = converted, index = order in converted.tsv textures), donor texture index\n')
        for (ks, old), n in sorted(tex_id.items(), key=lambda kv: kv[1]):
            f.write('T%d\t%s\t%d\n' % (n, dn(ks), old))
    if ps:
        write_converted(out_dir, k, pm, ps, models, mid, count, gid, tex_id, conv_stats)
    with open(os.path.join(out_dir, 'missing.tsv'), 'w', newline='\n') as f:
        f.write('# PS2 groups with no PC model%s\n' % (' that were not converted (ps2_props.py)' if ps else
                                                       ': convert from PS2 geometry (ps2_props.py; stage_layout.py converts them by default on maps 23-27)'))
        f.write('ps2_members\tinstances\tbbox_pc_axes\tps2_verts\treason\n')
        why = dict(conv_stats.get('skipped', []))
        for key, gis in sorted(missing.items(), key=lambda kv: -len(kv[1])):
            g = pm.groups[gis[0]]
            mem = [m['model'] for m in g['mem']]
            nv = sum((pm.models[m] or {}).get('nv', 0) for m in mem)  # first-chunks-only count (ps2_geom.decode_model)
            f.write('%s\t%d\t%s\t%d\t%s\n' % (','.join(map(str, mem)), len(gis), ','.join('%d' % round(v) for v in g['bbox_pc']), nv,
                                               why.get(key, 'not converted (no --props)' if not ps else 'nothing to convert')))
    stats = {'groups': len(pm.groups), 'templates_skipped': sum(1 for g in pm.groups if g['kind'] & 0x80000000),
             'templates_added': n_templates,
             'placed_groups': len(set(p['g'] for p in placed if not p.get('template'))), 'placements': len(placed),
             'models': len(models), 'donors': donors.most_common(), 'primary': primary,
             'g1m': {t: len(g1ms[t]) for t in 'HMLC'}, 'textures': len(g1t_items),
             'missing_keys': len(missing), 'missing_instances': sum(len(v) for v in missing.values()),
             'act_groups': sum(1 for p in placed if p['grp'] != -1),
             'bytes': {fn: len(b) for fn, b in files.items()}}
    if ps:
        stats['converted'] = {'groups': len(ps.props), 'instances': sum(len(pr.gis) for pr in ps.props),
                              'g1m': {t: len(ps.packs[t]) for t in 'HMLC'}, 'textures': len(ps.textures),
                              'triangles': conv_stats['triangles'], 'collision_triangles': conv_stats['coll_triangles']}
        stats['placed_groups_without_props'] = stats['placed_groups'] - stats['converted']['instances']
    if deck_stats:
        stats['decks'] = deck_stats
    return out_dir, stats, placed, mid


def write_converted(out_dir, k, pm, ps, models, mid, count, gid, tex_id, cst):
    """converted.tsv: one row per converted PS2 group (read back by ps2_props.py validate / obj)."""
    with open(os.path.join(out_dir, 'converted.tsv'), 'w', newline='\n') as f:
        f.write('# PS2 map %d (%s): unpaired PS2 groups converted from PS2 geometry by tools/stage/ps2_props.py.\n' % (k, PR.NAMES[k]))
        f.write('# H = L (same mesh), M none; C/Coll from PS2 part 5. type = sec4 type voted from the shared maps '
                '(how: kind+flags / flags / global, share of the votes): inferred, not proven.\n')
        f.write('# conversion stats: %s\n' % json_safe(cst))
        f.write('new_model\tps2_members\tinstances\tparts\tH\tL\tC\ttextures\tps2_bbox\th_bbox\ttypes\ttype_how\tcollision\tnotes\n')
        for a, pr in enumerate(ps.props):
            n = mid[('ps2', a)]
            g = pm.groups[pr.gis[0]]
            cols = {'H': [], 'L': [], 'C': []}
            texs = set()
            hb = []
            for part in pr.parts:
                for t, i in zip('HMLC', part['ids']):
                    if t in cols and i != 0xFFFFFFFF:
                        cols[t].append(str(gid[t][('ps2', i)]))
                if part['H'] is not None:
                    gm = ps2_props.G.parse(part['H'])
                    for x in ps2_props.G.sections(gm)[0x10002]:
                        texs.add(tex_id[('ps2', x['tex'][0][0])])
                    # stage_gimmick's pre-rotated pivot parts report their upright model-space bbox
                    hb.append(part.get('h_bbox_model') or ps2_props.G.chunk(gm, 'GM1G')['bbox'])
            hbox = ([min(b[q] for b in hb) for q in range(3)] + [max(b[3 + q] for b in hb) for q in range(3)]) if hb else []
            f.write('\t'.join(str(x) for x in (
                n, ','.join(str(m['model']) for m in g['mem']), count[n], len(pr.parts),
                ','.join(cols['H']), ','.join(cols['L']), ','.join(cols['C']), ','.join(map(str, sorted(texs))),
                ','.join('%.3f' % v for v in g['bbox_pc']), ','.join('%.3f' % v for v in hbox),
                ','.join(str(p['type']) for p in pr.parts), ','.join('%s:%.2f' % (p['type_how'], p['type_share']) for p in pr.parts),
                ','.join(p['coll'] for p in pr.parts), '; '.join(pr.notes))) + '\n')


def json_safe(d):
    return ', '.join('%s=%s' % (key, d[key]) for key in sorted(d) if key not in ('bank_textures', 'skipped'))


def verify(k, placed):
    """Compare a hold-out rebuild of shared map k with the real PC S##-Opl2.bin."""
    st = PR.stage(k)
    real = st.opl['places']
    grid = collections.defaultdict(list)
    for j, q in enumerate(real):
        grid[(round(q[0]), round(q[2]))].append(j)
    c = collections.Counter()
    sigs = {}
    for p in placed:
        if p.get('conv'):
            c['converted_skipped'] += 1
            continue
        cand = []
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                cand += grid.get((round(p['pos'][0]) + dx, round(p['pos'][2]) + dz), [])
        c['out'] += 1
        if not cand:
            c['no_real_at_pos'] += 1
            continue
        c['real_at_pos'] += 1
        ks, a = p['src']
        if (ks, a) not in sigs:
            sigs[(ks, a)] = PR.pc_sig(ks, a)
        mine = sigs[(ks, a)]
        ok = False
        for j in cand:
            q = real[j]
            if (k, q[9]) not in sigs:
                sigs[(k, q[9])] = PR.pc_sig(k, q[9])
            if sigs[(k, q[9])] == mine:
                ok = True
                c['rot_ok'] += abs(PR.wrap(q[5] - p['ry'])) < 0.02
                c['grp_ok'] += q[8] == p['grp']
                c['grp_real_struct'] += q[8] != -1
                c['grp_struct_ok'] += q[8] != -1 and q[8] == p['grp']
                c['grp_false_struct'] += q[8] == -1 and p['grp'] != -1
                break
        c['same_asset'] += ok
        c['same_bbox'] += ok or any(sigs[(k, real[j][9])].split('/')[0] == mine.split('/')[0] for j in cand)
    c['real_total'] = len(real)
    c['real_struct'] = sum(1 for q in real if q[8] != -1)
    return c


def cmd_gates():
    """gate_group against the real PC group of the shared maps' kind-6 placements; its picks on the new maps."""
    right = wrong = 0
    for k in range(28):
        pm = PR.PS2Map(k)
        acts = act_groups(k)
        places = PR.stage(k).opl['places'] if k < 23 else None
        for gi, g in enumerate(pm.groups):
            if g['kind'] != GATE_KIND:
                continue
            gid = struct_group(acts, g)
            X, Y, Z = g['pos']
            near = sorted(set(q[8] for q in places if abs(q[0] - X) < 2 and abs(q[2] - Z) < 2)) if places else None
            if gid == -1 and near is None:
                continue
            if near is not None and gid != -1 and gid // 100 >= 32:
                # S16's third gate is placed 500 units off its PS2 spot on PC: accept the gid within 1000 units
                ok = gid in near or any(q[8] == gid and math.hypot(q[0] - X, q[2] - Z) < 1000 for q in places)
                right += ok
                wrong += not ok
            if gid != -1 and gid // 100 >= 32 or near and any(v // 100 >= 32 for v in near):
                print('  k%-2d group %3d at (%.0f, %.0f, %.0f) -> %d%s' % (
                    k, gi, X, Y, Z, gid, '' if near is None else '  PC %s' % near))
    print('gates: %d right, %d wrong on the shared maps' % (right, wrong))
    return wrong


def cmd_camps():
    """slot_group on every real placement of the shared maps whose model has a camp slot role, against its real
    group; then, on the new maps, the camp ACT door / main / corner points each plan claims (once each expected)."""
    c = collections.Counter()
    for k in range(23):
        st, acts = PR.stage(k), act_groups(k)
        for q in st.opl['places']:
            roles = model_roles(k, q[9])
            slot = next((ROLE_SLOT[r] for r in roles if r in ROLE_SLOT), None)
            if slot is None or q[8] >= 2000:
                continue
            gid = slot_group(acts, q[0:3], q[5], st.model_bbox(q[9]), slot)
            c[(slot, 'right' if gid == q[8] else 'none' if gid == -1 else 'stock -1' if q[8] == -1 else 'wrong')] += 1
    for key in sorted(c):
        print('  %-6s %-8s %d' % (key + (c[key],)))
    for k in PR.NEW:
        pm, placed, missing = plan(k, False)
        claims = collections.Counter(p['grp'] for p in placed if 0 <= p['grp'] < 2000 and part_slot(p['grp'] % 100))
        pts = set(gid for _, _, gid in act_groups(k) if 0 <= gid < 2000 and part_slot(gid % 100) == 'door')
        print('  k%d: %d camp slot placements; ACT door points %d, claimed %d, unclaimed %s, claimed twice %s; 71xx %s' % (
            k, sum(claims.values()), len(pts), len(pts & set(claims)), sorted(pts - set(claims)),
            sorted(g for g, n in claims.items() if n > 1 and part_slot(g % 100) == 'door'),
            sorted(p['grp'] for p in placed if p['grp'] // 100 == 71)))
    return c


def default_jobs():
    """Worker processes: DW6_JOBS, else one per CPU thread but one."""
    return int(os.environ.get('DW6_JOBS') or 0) or max(1, (os.cpu_count() or 2) - 1)


def _one_map(argv):
    """main(argv) in a worker process -> what it printed."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main(argv)
    return buf.getvalue()


def run_maps(ks, rest, jobs):
    """`stage_layout.py K1 K2 ... rest`: main([K] + rest) for each map, in up to `jobs` processes, each map in a fresh
    process (as one run per map). The maps write separate folders; the caches they share (pairing / ps2_props, under
    stage_maps/cache) are written whole and moved into place (pairing.write_cache). Printout in ks order. With one
    job too, each map gets a process of its own: one process never builds two maps (module state could carry over)."""
    import concurrent.futures
    with concurrent.futures.ProcessPoolExecutor(max(1, min(jobs, len(ks))), max_tasks_per_child=1) as ex:
        futs = [ex.submit(_one_map, [str(k)] + rest) for k in ks]
        for f in futs:
            sys.stdout.write(f.result())
            sys.stdout.flush()


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if not a:
        print(__doc__)
        return
    if a[0] == 'gates':
        sys.exit(1 if cmd_gates() else 0)
    if a[0] == 'camps':
        cmd_camps()
        return
    nk = next((i for i, x in enumerate(a) if not x.isdigit()), len(a))
    if nk > 1:
        if '--out' in a:
            raise SystemExit('--out takes one map')
        rest = a[nk:]
        if '--jobs' in rest:
            i = rest.index('--jobs')
            jobs, rest = int(rest[i + 1]), rest[:i] + rest[i + 2:]
        else:
            jobs = default_jobs()
        run_maps([int(x) for x in a[:nk]], rest, jobs)
        return
    k = int(a[0])
    identity = '--identity' in a
    holdout = '--holdout' in a or (k < 23 and '--insample' not in a and not identity)
    out = a[a.index('--out') + 1] if '--out' in a else None
    props = False if '--no-props' in a else True if '--props' in a else None
    scale = int(a[a.index('--tex-scale') + 1]) if '--tex-scale' in a else 2
    objects = '--objects' in a
    if objects and (k not in PR.NEW or identity or holdout):
        raise SystemExit('--objects: new maps 23-27 only')
    out_dir, stats, placed, mid = build(k, holdout, out, identity, props, scale, sheets='--sheets' in a,
                                        objects=objects)
    print('map %d %s -> %s' % (k, PR.NAMES[k], out_dir))
    for key, v in stats.items():
        print('  %s: %s' % (key, v))
    if k < 23 and '--verify' in a:
        c = verify(k, placed)
        print('  verify against real S%02d-Opl2.bin: %s' % (k, dict(c)))


if __name__ == '__main__':
    main()
