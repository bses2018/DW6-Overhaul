"""Static pre-flight checks for the converted PS2 -> PC moveset files (no game run).

See docs/re/port_preflight.md.  Standard library only; run with `python -I`.

    python -I preflight.py tables   sec0/sec1 timing, references, bullets, hit types vs weapon objects
    python -I preflight.py g1a      every G1A of the built files: strict parse, bones, duration, NaN, |q|
    python -I preflight.py attach   weapon-attach joints 41/42: PS2 source vs converted vs stock
    python -I preflight.py sweep    per-frame step of the hit-carrying attach joint inside hit windows
    python -I preflight.py all
    python -I preflight.py kits [root]  install kits (extracted/port/kits): containers, merged tables,
                                      bullets and effects, weapon objects, weapon G1M/G1T files

Inputs (read only):
    extracted/port/build/{20Choukou,22Souhi,23Taishiji,27Ryoutou,30Bachou,40Getsuei}.bin,
    extracted/port/build/10Chouun_rosetta.bin, extracted/port/moveset/NN_sec01_standin.bin,
    extracted/pc/action/unit/motion/* (stock, PtnData, PtnMotion0N, BulletData),
    extracted/pc/action/weapon/model/WeaponData.bin, extracted/port/weapon/*.bin,
    extracted/pc/action/unit/model/*.g1m, PS2 entries through tools/ps2/ps2fmt.

Engine rules emulated (extracted/re/DW6_WIN.exe.decomp.c):
  * link (FUN_0050a960): own sec2 bank -> PtnMotion (FUN_0050a700, PtnData row of the set) ->
    record 0's resolved animation.  Not-player sets skip 14-17 and 60-63 (straight to record 0).
    Record 0 itself falls back to its own unresolved +0x08 value (a null pointer) if nothing
    resolves, and SetAction (FUN_004e1d80) dereferences it without a check.
  * time: actor +0x48 runs in 60 Hz frames and is compared directly with the u8/u16 frame
    fields (FUN_0050fdf0 cues and sec1 +0x30, FUN_0051bf80-ish hit windows +0x0D/+0x0E and
    +0x1B/+0x1C, FUN_00510660 & co. +0x0B, FUN_0050c2xx +0x0A).  0xFF = open / unused.
  * weapon hit types <= 7 use weapon object actor+0x264[bone == 42]: even types (bone 42) need
    object 1 = WeaponData byte 0, odd types (bone 41) need object 0 = byte 1.  A null object
    makes FUN_00520370 / FUN_0051fc20 / FUN_0058b340 return 0 (no hit, no bullet, no trail).
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'anim'))
import dw6tables as T  # noqa: E402
import g1a  # noqa: E402

MOT = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'motion')
MDL = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'model')
WPN_PC = os.path.join(ROOT, 'extracted', 'pc', 'action', 'weapon', 'model')
WPN_PORT = os.path.join(ROOT, 'extracted', 'port', 'weapon')
BUILD = os.path.join(ROOT, 'extracted', 'port', 'build')
MOVESET = os.path.join(ROOT, 'extracted', 'port', 'moveset')

PORTS = {20: ('20Choukou.bin', 'N20_Choukou.g1m', 'zhanghe'),
         22: ('22Souhi.bin', 'N22_Souhi.g1m', 'caopi'),
         23: ('23Taishiji.bin', 'N23_Taishiji.g1m', 'taishici'),
         27: ('27Ryoutou.bin', 'N27_Ryoutou.g1m', 'lingtong'),
         30: ('30Bachou.bin', 'N30_Bachou.g1m', 'machao'),
         40: ('40Getsuei.bin', 'N40_Getsuei.g1m', 'yueying')}
ROSETTA = ('10Chouun_rosetta.bin', 'P10_Chouun.g1m', 'zhaoyun')
SWIM = {50, 52, 53, 54, 55, 85, 87, 88, 89}
PLAYER_ONLY = set(range(14, 18)) | set(range(60, 64))


def u8(b, o):
    return b[o]


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


# ---------------------------------------------------------------- containers

def bank(sec):
    """512-slot bank -> {slot: g1a bytes} (empty if the section is empty)."""
    if len(sec) < 8:
        return {}
    subs, _, end = T.split(sec)
    if end != len(sec):
        raise ValueError('bank end %#x != size %#x' % (end, len(sec)))
    return {i: s for i, s in enumerate(subs) if len(s)}


class Motion:
    def __init__(self, path, set_id):
        self.path = path
        self.name = os.path.basename(path)
        self.k = set_id
        d = open(path, 'rb').read()
        self.size = len(d)
        secs, hdr, end = T.split(d)
        self.problems = []
        if len(secs) != 5:
            self.problems.append('section count %d' % len(secs))
        if end != len(d):
            self.problems.append('container end %#x != file size %#x' % (end, len(d)))
        if len(secs[0]) != 0x8000 or len(secs[1]) != 0x3000:
            self.problems.append('sec0/sec1 size %#x/%#x' % (len(secs[0]), len(secs[1])))
        self.sec0, self.sec1 = secs[0], secs[1]
        self.r0 = T.recs(secs[0])
        self.r1 = T.recs(secs[1])
        self.banks = []
        for i in (2, 3, 4):
            try:
                b = bank(secs[i]) if i < len(secs) else {}
                n = u32(secs[i], 0) if len(secs[i]) >= 4 else 0
                if len(secs[i]) and n != 512:
                    self.problems.append('sec%d bank count %d' % (i, n))
                for s, g in b.items():
                    if len(g) % 16:
                        self.problems.append('sec%d slot %d size %d not 16-aligned' % (i, s, len(g)))
            except ValueError as e:
                self.problems.append('sec%d: %s' % (i, e))
                b = {}
            self.banks.append(b)
        self.sec2, self.sec3, self.sec4 = self.banks


# ---------------------------------------------------------------- PtnData / PtnMotion (FUN_0050a160)

class Ptn:
    def __init__(self):
        d = open(os.path.join(MOT, 'PtnData.bin'), 'rb').read()
        S = T.sections(d)
        self.G, SL, self.V, NS = S[0][:4]
        rs = (SL * 2 + 15) // 16 * 16
        self.slots = []
        for g in range(self.G):
            ids = struct.unpack_from('<%dH' % SL, S[1], g * rs)
            out = []
            for i in ids:
                if i == 0x1FF:
                    break
                out.append(i)
            self.slots.append(out)
        self.labels = []
        for g in range(self.G):
            lab = []
            for b in S[2][g * 16:g * 16 + self.V]:
                if b == 0xFF:
                    break
                lab.append(b)
            self.labels.append(lab)
        rw = (self.G + 15) // 16 * 16
        self.rows = [list(S[3][m * rw:m * rw + self.G]) for m in range(NS)]
        self.files = []
        for f in range(len(S[4]) // 16):
            gs = []
            for x in struct.unpack_from('<8H', S[4], f * 16):
                if x == 0x1FF:
                    break
                gs.append(x)
            self.files.append(gs)
        self._file_cache = {}
        self._g1a = {}

    def group_of(self, slot):
        for g, ids in enumerate(self.slots):
            if slot in ids:
                return g
        return -1

    def file_of(self, g):
        for f, gs in enumerate(self.files):
            if g in gs:
                return f
        return -1

    def lookup(self, set_id, slot, row=None):
        """-> (g1a bytes, (group, variant, label)) or (None, why)."""
        g = self.group_of(slot)
        if g < 0:
            return None, 'no group'
        f = self.file_of(g)
        if f < 0:
            return None, 'no file'
        v = (row if row is not None else self.rows[set_id])[g]
        if v == 0xFF or v >= len(self.labels[g]):
            return None, 'row %d group %d = none' % (set_id, g)
        sec = sum(len(self.labels[gg]) for gg in self.files[f][:self.files[f].index(g)]) + v
        if f not in self._file_cache:
            d = open(os.path.join(MOT, 'PtnMotion%02d.bin' % f), 'rb').read()
            self._file_cache[f] = T.sections(d)
        secs = self._file_cache[f]
        if sec >= len(secs) or len(secs[sec]) < 8:
            return None, 'PtnMotion%02d section %d missing' % (f, sec)
        subs = T.sections(secs[sec])
        i = self.slots[g].index(slot)
        if i >= len(subs) or not subs[i]:
            return None, 'PtnMotion%02d sec %d entry %d empty' % (f, sec, i)
        return subs[i], (g, v, self.labels[g][v])


def g1a_frames(blob):
    """Duration in 60 Hz frames (float) from the G1A header."""
    return struct.unpack_from('<f', blob, 0x10)[0] * 60.0


class Linked:
    """FUN_0050a960 emulation: per sec0 record, where its animation comes from."""

    def __init__(self, m, ptn, player=True, row=None):
        self.m = m
        self.res = []        # (kind, frames, detail) kind: own/ptn/idle/none
        rec0 = None
        for i, r in enumerate(m.r0):
            slot = u32(r, 8)
            kind = None
            blob = None
            det = ''
            if slot in m.sec2 and (player or not (slot in PLAYER_ONLY)):
                kind, blob = 'own', m.sec2[slot]
            elif not player and slot in PLAYER_ONLY:
                kind = 'idle'
                det = 'not-player skip'
            else:
                b, why = ptn.lookup(m.k, slot, row)
                if b is not None:
                    kind, blob, det = 'ptn', b, 'g%d v%d label %d' % why
                else:
                    kind, det = 'idle', why
            if kind == 'idle':
                if i == 0:
                    kind, blob = 'none', None
                else:
                    blob = rec0
            if i == 0:
                rec0 = blob
            fr = g1a_frames(blob) if blob else None
            self.res.append((kind, fr, det))

    def frames(self, i):
        return self.res[i][1]


# ---------------------------------------------------------------- timing fields

def sec0_frame_fields(r):
    """[(name, value)] of frame-valued fields of an action record."""
    out = []
    for n, (cid, fr) in enumerate(T.cues(r)):
        if cid != 0xFF and fr != 0xFF:
            out.append(('cue%d(id %#x)' % (n, cid), fr))
    mode, f0, f1 = r[0x20], r[0x21], r[0x22]
    if mode not in (0, 0xFF):
        if f0 != 0xFF:
            out.append(('attach_from', f0))
        if f1 != 0xFF:
            out.append(('attach_to', f1))
    return out


def sec1_frame_fields(a):
    out = []
    if a[0x0A] != 0xFF:
        out.append(('+0A', a[0x0A]))
    if a[0x0B] != 0xFF:
        out.append(('+0B link', a[0x0B]))
    for c in (0, 1):
        o = 0x0C + 0x0E * c
        if a[o] != 0xFF:
            if a[o + 1] != 0xFF:
                out.append(('hit%d start' % c, a[o + 1]))
            if a[o + 2] != 0xFF:
                out.append(('hit%d end' % c, a[o + 2]))
    if a[0x2F] < 0x13 and a[0x30] != 0xFF:
        out.append(('voice +30', a[0x30]))
    return out


def field_key(name):
    return name.split('(')[0].rstrip('0123456789') if name.startswith('cue') else name


def timing_rows(m, L):
    """Every (record, field, value, frames, kind) whose record animates."""
    rows = []
    for i, r in enumerate(m.r0):
        if T.empty(r) or u32(r, 8) == T.SENT:
            continue
        fr = L.frames(i)
        if fr is None:
            continue
        for name, v in sec0_frame_fields(r):
            rows.append(('sec0', i, name, v, fr, L.res[i][0]))
        if i >= 0x140:
            a = m.r1[i - 0x140]
            for name, v in sec1_frame_fields(a):
                rows.append(('sec1', i, name, v, fr, L.res[i][0]))
    return rows


def ps2_native(k):
    """Over-length frame fields in the PS2 tables of set k against PS2's own clip lengths
    (records whose animation is in the PS2 set's own bank; 60-63 from the 6-section files)."""
    import bonemap_common as C
    c = T.PS2Char(k)
    fr = {s: u32(blob, 8) - 1 for s, (src, blob) in C.ps2_bank(k).items()}
    out = []
    for i, r in enumerate(c.M0):
        if T.empty(r) or u32(r, 8) not in fr:
            continue
        n = fr[u32(r, 8)]
        for name, v in sec0_frame_fields(r):
            if v - n > 0.5:
                out.append(('sec0', i, name, v, n))
        if i >= 0x140:
            for name, v in sec1_frame_fields(c.B1[i - 0x140]):
                if v - n > 0.5:
                    out.append(('sec1', i, name, v, n))
    return out


def stock_stats(rows_by_file):
    """field -> [n, n_over, max_over] over stock files."""
    st = {}
    for rows in rows_by_file:
        for sec, i, name, v, fr, kind in rows:
            k = (sec, field_key(name))
            s = st.setdefault(k, [0, 0, 0.0])
            s[0] += 1
            over = v - fr
            if over > 0.5:
                s[1] += 1
                s[2] = max(s[2], over)
    return st


# ---------------------------------------------------------------- tables check

def load_stock(ptn):
    out = {}
    for k, f in ((4, '04Sousou.bin'), (10, '10Chouun.bin'), (7, '07Sonshoukou.bin'),
                 (20, '20Choukou.bin'), (22, '22Souhi.bin'), (23, '23Taishiji.bin'),
                 (27, '27Ryoutou.bin'), (30, '30Bachou.bin'), (40, '40Getsuei.bin')):
        p = os.path.join(MOT, f)
        if os.path.exists(p):
            out[f] = Motion(p, k)
    return out


def pname(m):
    return 'port:' + m.name


def weapon_rows(path, fam):
    d = open(path, 'rb').read()
    return [d[(fam * 3 + v) * 16:(fam * 3 + v) * 16 + 4] for v in range(3)]


def hit_needs(m):
    """Count sec1 channels (of animating records) by needed weapon object."""
    need = {0: [], 1: []}
    for i in range(192):
        r = m.r0[0x140 + i]
        if T.empty(r):
            continue
        a = m.r1[i]
        for c in (0, 1):
            t = a[0x0C + 0x0E * c]
            if t <= 7:
                obj = 1 if t % 2 == 0 else 0
                bullet = a[0x28 + 3 * c] != 0xFF
                need[obj].append((0x140 + i, c, t, bullet))
    return need


def cmd_tables():
    ptn = Ptn()
    stock = load_stock(ptn)
    print('=== containers')
    ports = {}
    for k, (f, mdl, _) in PORTS.items():
        m = Motion(os.path.join(BUILD, f), k)
        ports[k] = m
        tab = open(os.path.join(MOVESET, '%d_sec01_standin.bin' % k), 'rb').read()
        same = (m.sec0 + m.sec1) == tab
        print('%-18s %9d B  sec2 %3d sec3 %d sec4 %d  tables==%d_sec01_standin: %s  %s' % (
            f, m.size, len(m.sec2), len(m.sec3), len(m.sec4), k, same, '; '.join(m.problems) or 'ok'))
    ros = Motion(os.path.join(BUILD, ROSETTA[0]), 10)
    st10 = stock['10Chouun.bin']
    print('%-18s %9d B  sec2 %3d sec3 %d sec4 %d  tables==stock 10: %s, sec3==stock: %s, sec4==stock: %s  %s' % (
        ros.name, ros.size, len(ros.sec2), len(ros.sec3), len(ros.sec4),
        ros.sec0 == st10.sec0 and ros.sec1 == st10.sec1, ros.sec3 == st10.sec3, ros.sec4 == st10.sec4,
        '; '.join(ros.problems) or 'ok'))
    only_stock = sorted(set(st10.sec2) - set(ros.sec2))
    only_ros = sorted(set(ros.sec2) - set(st10.sec2))
    print('  rosetta sec2 vs stock 10: stock-only slots %s, rosetta-only slots %s' % (only_stock, only_ros))
    dd = []
    for s in sorted(set(st10.sec2) & set(ros.sec2)):
        a, b = round(g1a_frames(st10.sec2[s])), round(g1a_frames(ros.sec2[s]))
        if a != b:
            dd.append('%d:%d->%d' % (s, a, b))
    print('  rosetta duration (frames) differs from stock in %d slots: %s' % (len(dd), ' '.join(dd)))
    for f, m in stock.items():
        print('  stock %-16s sec2 %3d sec3 %3d sec4 %3d, sec0 +14/+18 != 0x1FF: %d/%d' % (
            f, len(m.sec2), len(m.sec3), len(m.sec4),
            sum(1 for r in m.r0 if u32(r, 0x14) != T.SENT), sum(1 for r in m.r0 if u32(r, 0x18) != T.SENT)))

    # ---- link emulation, validated on stock
    print('\n=== link emulation (player mode); kinds: own / ptn / idle')
    links = {}
    for f, m in list(stock.items()) + [(pname(ports[k]), ports[k]) for k in PORTS] + [(ros.name, ros)]:
        L = Linked(m, ptn, True)
        links[f] = L
        cnt = {}
        for i, r in enumerate(m.r0):
            if u32(r, 8) == T.SENT:
                continue
            cnt[L.res[i][0]] = cnt.get(L.res[i][0], 0) + 1
        idle = [(i, u32(m.r0[i], 8)) for i, r in enumerate(m.r0)
                if u32(r, 8) != T.SENT and L.res[i][0] == 'idle']
        r0 = L.res[0]
        print('%-22s rec0 anim slot %d -> %s (%s frames)  counts %s' % (
            f, u32(m.r0[0], 8), r0[0], None if r0[1] is None else round(r0[1]), cnt))
        non_swim = [(i, s) for i, s in idle if s not in SWIM]
        print('    idle fallbacks: %d (swim %d); non-swim: %s' % (
            len(idle), len(idle) - len(non_swim), ' '.join('rec%#x->slot%d' % x for x in non_swim) or '-'))
    print('\n--- not-player mode (NPC copies): records that lose their animation to the 14-17/60-63 skip')
    for k in PORTS:
        m = ports[k]
        L = Linked(m, ptn, False)
        lost = [i for i, r in enumerate(m.r0) if u32(r, 8) != T.SENT and L.res[i][0] == 'idle'
                and links[pname(m)].res[i][0] != 'idle']
        print('  %s: %s' % (m.name, ' '.join('%#x(slot %d)' % (i, u32(m.r0[i], 8)) for i in lost) or '-'))

    print('\n--- port records whose animation comes from PtnMotion (clone-family clip, PS2 timing)')
    for k in PORTS:
        m = ports[k]
        L = links[pname(m)]
        by = {}
        for i, r in enumerate(m.r0):
            if u32(r, 8) != T.SENT and L.res[i][0] == 'ptn':
                by.setdefault(L.res[i][2], []).append('%#x/%d' % (i, u32(r, 8)))
        for det, lst in sorted(by.items()):
            print('  %s %s: %d records: %s' % (m.name, det, len(lst), ' '.join(lst)))

    # ---- references
    print('\n=== references')
    bd_port = open(os.path.join(WPN_PORT, 'BulletData.bin'), 'rb').read()
    bd_pc = open(os.path.join(MOT, 'BulletData.bin'), 'rb').read()
    for f, m in [(pname(ports[k]), ports[k]) for k in PORTS] + [(ros.name, ros)] + \
            [(x, stock[x]) for x in ('04Sousou.bin', '10Chouun.bin', '30Bachou.bin')]:
        w = [i for i, r in enumerate(m.r0) if u32(r, 0x14) != T.SENT or u32(r, 0x18) != T.SENT]
        nxt_bad = []
        for i, r in enumerate(m.r0):
            if T.empty(r):
                continue
            n = u16(r, 0x0C)
            if n < 512 and n != 0 and T.empty(m.r0[n]):
                nxt_bad.append('%#x->%#x' % (i, n))
            elif n >= 512 and n != 0xFFFF:
                nxt_bad.append('%#x->%#x(out of range)' % (i, n))
        par_bad = []
        bullets = {}
        for j, a in enumerate(m.r1):
            if T.empty(m.r0[0x140 + j]):
                continue
            p = u16(a, 8)
            if p != T.SENT and (p >= 512 or T.empty(m.r0[p])):
                par_bad.append('%#x<-%#x' % (0x140 + j, p))
            for o in (0x28, 0x2B):
                if a[o] != 0xFF:
                    bullets.setdefault(a[o], []).append(0x140 + j)
        print('%-20s weapon refs != 0x1FF: %d %s' % (f, len(w), ' '.join('%#x' % i for i in w[:12])))
        print('    next-action -> empty record: %s' % (' '.join(nxt_bad) or '-'))
        print('    sec1 parent -> empty record: %s' % (' '.join(par_bad) or '-'))
        bl = []
        bdx = bd_port if f.startswith('port:') else bd_pc
        for b in sorted(bullets):
            row = bdx[b * 0x60:(b + 1) * 0x60]
            pcrow = bd_pc[b * 0x60:(b + 1) * 0x60]
            st = 'EMPTY' if not any(row) else ('=pc' if row == pcrow else ('new' if not any(pcrow) else 'changed'))
            fx = row[0x51]
            vis = 'fx%#x' % fx if fx < 0xA7 else ('arrow-model' if row[0x40] & 0x80 else 'no-fx')
            bl.append('%d[%s,%s,x%d]' % (b, st, vis, len(bullets[b])))
        print('    bullets (%s BulletData): %s' % ('port' if bdx is bd_port else 'stock', ' '.join(bl) or '-'))

    # ---- hit types vs weapon objects
    print('\n=== weapon-hit channels vs weapon objects (type<=7: even->object 1 = WeaponData byte0, odd->object 0 = byte1)')
    wd_pc = os.path.join(WPN_PC, 'WeaponData.bin')
    wd_port = os.path.join(WPN_PORT, 'WeaponData.bin')
    for k in PORTS:
        m = ports[k]
        need = hit_needs(m)
        rp = weapon_rows(wd_port, k)
        rs = weapon_rows(wd_pc, k)
        sm = stock.get(PORTS[k][0])
        sneed = hit_needs(sm) if sm else {0: [], 1: []}
        n1 = need[1]
        print('%s: channels needing object 1: %d (%d bullet), object 0: %d (%d bullet); '
              'WeaponData port %s | stock %s; stock clone table needs object 1 in %d channels' % (
                  m.name, len(n1), sum(1 for x in n1 if x[3]), len(need[0]), sum(1 for x in need[0] if x[3]),
                  ' '.join(r.hex() for r in rp), ' '.join(r.hex() for r in rs), len(sneed[1])))
        if n1:
            print('    object-1 channels: %s' % ' '.join('%#x/c%d/t%d%s' % (s, c, t, 'B' if b else '')
                                                       for s, c, t, b in n1[:40]))

    # ---- timing
    print('\n=== timing (frames; field > animation length).  Stock calibration first.')
    stock_rows = {f: timing_rows(m, links[f]) for f, m in stock.items()}
    st = stock_stats(stock_rows.values())
    unit_ok = sum(1 for rows in stock_rows.values() for x in rows if x[3] <= x[4] + 0.5)
    unit_sec = sum(1 for rows in stock_rows.values() for x in rows if x[3] <= x[4] / 60.0 + 0.5)
    tot = sum(len(r) for r in stock_rows.values())
    print('units: of %d stock frame fields, %d fit the clip in 60 Hz frames, %d would fit in seconds' % (
        tot, unit_ok, unit_sec))
    for key in sorted(st):
        n, no, mx = st[key]
        print('  stock %-5s %-12s n=%5d over-length %4d (max +%.0f)' % (key[0], key[1], n, no, mx))
    print('\nPS2-native baseline (PS2 merged tables vs PS2 clip lengths, own-bank clips only):')
    for k in (4, 10) + tuple(PORTS):
        nat = ps2_native(k)
        print('  set %2d: %d over-length fields: %s' % (k, len(nat), ' '.join(
            '%s:%#x:%s=%d/%d' % (sec[3], i, name.split('(')[0], v, fr) for sec, i, name, v, fr in nat[:14])))
    for f, m in [(pname(ports[k]), ports[k]) for k in PORTS] + [(ros.name, ros)]:
        rows = timing_rows(m, links[f])
        over = [x for x in rows if x[3] - x[4] > 0.5]
        print('\n%s: %d frame fields, %d past the end of their clip' % (f, len(rows), len(over)))
        for sec, i, name, v, fr, kind in over:
            n, no, mx = st.get((sec, field_key(name)), [0, 0, 0])
            tag = 'stock-like' if (no and v - fr <= mx) else 'ANOMALY'
            print('  %s rec %#x (anim slot %d, %s, %d fr) %-14s = %3d (+%d)  [stock: %d/%d over, max +%.0f] %s' % (
                sec, i, u32(m.r0[i], 8), kind, round(fr), name, v, round(v - fr), no, n, mx, tag))
    return 0


# ---------------------------------------------------------------- G1A check

def _isbad(bits):
    return (bits & 0x7F800000) == 0x7F800000


def _dense(cv, ts):
    fk, ft = cv.fkeys(), cv.ftimes()
    n = len(ft)
    out = []
    k = 0
    for t in ts:
        while k < n and ft[k] <= t:
            k += 1
        if k >= n:
            a, b, c, d = fk[n - 1]
            out.append(a + b + c + d)
            continue
        t0 = ft[k - 1] if k > 0 else 0.0
        u = (t - t0) / (ft[k] - t0) if ft[k] != t0 else 0.0
        a, b, c, d = fk[k]
        out.append(((a * u + b) * u + c) * u + d)
    return out


def check_g1a(blob, index, expect_frames=None, plus_one=False):
    """-> dict of findings for one G1A."""
    out = {}
    try:
        g = g1a.parse(blob, strict=True)
    except Exception as e:      # noqa: BLE001
        return {'parse': str(e)}
    ids = set()
    for gi, ents in enumerate(g.groups):
        for b, _ in ents:
            ids.add(b)
            if b >= len(index) or index[b] < 0:
                out.setdefault('unmapped_ids', set()).add(b)
    out['max_id'] = max(ids) if ids else -1
    out['groups'] = len(g.groups)
    dur = g.fduration
    out['frames'] = dur * 60 + 1
    if expect_frames is not None:
        want = (expect_frames if plus_one else expect_frames - 1) / 60.0
        if struct.pack('<f', want) != struct.pack('<f', dur):
            out['dur_mismatch'] = (round(dur * 60, 3), expect_frames)
    bad = 0
    lastt = 0
    for tr in g.tracks:
        for cv in tr.curves:
            for k in cv.keys:
                bad += sum(1 for x in k if _isbad(x))
            bad += sum(1 for x in cv.times if _isbad(x))
            ft = cv.ftimes()
            if any(b <= a for a, b in zip(ft, ft[1:])) or (ft and ft[0] <= 0):
                out['times_not_increasing'] = out.get('times_not_increasing', 0) + 1
            if cv.times and cv.times[-1] != g.duration:
                lastt += 1
    if bad:
        out['nan_inf'] = bad
    if lastt:
        out['last_time_ne_duration'] = lastt
    # quaternion norms at every 60 Hz frame (raw, before the engine's normalisation)
    n = g1a.frame_count(g)
    ts = [min(i / 60.0, dur) for i in range(n)]
    worst = 0.0
    for tr in g.tracks:
        sl, rl, pl = g1a.LAYOUT[tr.type]
        if not rl or rl[1] != 4:
            continue
        cs = [_dense(tr.curves[rl[0] + j], ts) for j in range(4)]
        for i in range(n):
            nn = math.sqrt(cs[0][i] ** 2 + cs[1][i] ** 2 + cs[2][i] ** 2 + cs[3][i] ** 2)
            worst = max(worst, abs(nn - 1.0))
    out['qnorm_dev'] = worst
    return out


def model_index(name):
    import g1m_skel
    sk, _ = g1m_skel.parse(open(os.path.join(MDL, name), 'rb').read())
    return sk.index, len(sk.bones)


def ps2_frames(k):
    """{pc slot: PS2 nframes} from the PS2 source blobs (set B, set-A-only, 60-63)."""
    import bonemap_common as C
    return {s: u32(blob, 8) for s, (src, blob) in C.ps2_bank(k).items()}


def cmd_g1a(stock_ref=True):
    items = [(k,) + PORTS[k] for k in PORTS] + [(10,) + ROSETTA]
    for k, f, mdl, char in items:
        m = Motion(os.path.join(BUILD, f), k)
        index, nj = model_index(mdl)
        frames = ps2_frames(k)
        if f == ROSETTA[0]:
            st = Motion(os.path.join(MOT, '10Chouun.bin'), 10)
        else:
            st = None
        agg = {'parse': [], 'unmapped': set(), 'dur': [], 'nan': [], 'lastt': [], 'times': [],
               'maxq': (0, None), 'maxid': -1}
        for s, blob in sorted(m.sec2.items()):
            exp = frames.get(s)
            r = check_g1a(blob, index, exp, plus_one=(s == 419))
            if 'parse' in r:
                agg['parse'].append((s, r['parse']))
                continue
            agg['unmapped'] |= r.get('unmapped_ids', set())
            agg['maxid'] = max(agg['maxid'], r['max_id'])
            if exp is None:
                agg['dur'].append((s, 'no PS2 source'))
            elif 'dur_mismatch' in r:
                agg['dur'].append((s, r['dur_mismatch']))
            if 'nan_inf' in r:
                agg['nan'].append(s)
            if 'last_time_ne_duration' in r:
                agg['lastt'].append(s)
            if 'times_not_increasing' in r:
                agg['times'].append(s)
            if r['qnorm_dev'] > agg['maxq'][0]:
                agg['maxq'] = (r['qnorm_dev'], s)
        extra = sorted(set(frames) - set(m.sec2))
        print('%-22s model %s (index %d, joints %d): %d G1A; max bone id %d; ids without joint %s' % (
            f, mdl, len(index), nj, len(m.sec2), agg['maxid'], sorted(agg['unmapped']) or '-'))
        print('    strict-parse failures %s; NaN/inf %s; last key time != duration %s; non-increasing times %s' % (
            agg['parse'] or '-', agg['nan'] or '-', agg['lastt'] or '-', agg['times'] or '-'))
        print('    duration != PS2 frame count: %s' % (agg['dur'] or '-'))
        print('    PS2 slots not in sec2: %s' % (extra or '-'))
        print('    max | |q| - 1 | at frames: %.4f (slot %s)' % agg['maxq'])
        for b, nm in ((m.sec3, 'sec3'), (m.sec4, 'sec4')):
            for s, blob in b.items():
                r = check_g1a(blob, list(range(512)))
                if set(r) - {'max_id', 'groups', 'frames', 'qnorm_dev'}:
                    print('    %s slot %d: %s' % (nm, s, r))
        if st is not None:
            mq = 0
            for s, blob in sorted(st.sec2.items())[::8]:
                mq = max(mq, check_g1a(blob, index)['qnorm_dev'])
            print('    reference: stock 10Chouun max | |q| - 1 | (every 8th slot) %.4f' % mq)
    return 0


# ---------------------------------------------------------------- weapon attach 41/42

def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    x, y, z, w = q
    p = _qmul(_qmul(q, (v[0], v[1], v[2], 0.0)), (-x, -y, -z, w))
    return p[:3]


def _ang(a, b):
    d = abs(sum(x * y for x, y in zip(a, b)))
    return 2 * math.degrees(math.acos(min(1.0, d)))


def _vang(a, b):
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    c = sum(x * y for x, y in zip(a, b)) / (na * nb)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _world(parents, rest_rot, rest_pos, rot, pos, f, upto):
    """World (rot, pos) of joints 0..upto at frame f."""
    W = []
    for j in range(upto + 1):
        p = parents[j]
        lr = rot[j][f] if j in rot else rest_rot[j]
        lp = pos[j][f] if j in pos else rest_pos[j]
        if p < 0:
            W.append((lr, tuple(lp)))
        else:
            pr, pp = W[p]
            rp = _qrot(pr, lp)
            W.append((_qmul(pr, lr), (pp[0] + rp[0], pp[1] + rp[1], pp[2] + rp[2])))
    return W


def cmd_attach():
    import bonemap_common as C
    import ps2_to_g1a as P
    wmd = open(os.path.join(WPN_PC, 'WeaponModelData.bin'), 'rb').read()
    cases = [('caocao', [68, 99, 112, 113, 119], 12), ('zhaoyun', [352, 404, 462], 30)]
    ros = Motion(os.path.join(BUILD, ROSETTA[0]), 10)
    for char, slots, wmodel in cases:
        tgt = P.Target(char)
        k = C.CHARS[char]['k']
        mot, _ = C.char_paths(char)
        stock = C.pc_slots(mot)
        sm = Motion(mot, k)
        bankp = C.ps2_bank(k)
        x0, y0, z0, sx, sy, sz = struct.unpack_from('<6f', wmd, wmodel * 0x20)
        tip = x0 + sx
        par = tgt.pc['parents']
        print('=== %s (weapon model %d box x %.0f..%.0f; tip at x = %.0f in the attach-bone frame)' % (
            char, wmodel, x0, tip, tip))
        for s in slots:
            src, blob = bankp[s]
            ref = g1a.parse(stock[s])
            n_pc = g1a.frame_count(ref)
            n_ps2 = u32(blob, 8)
            nfix = n_pc if n_ps2 == n_pc - 1 else None
            if char == 'zhaoyun':
                conv = ros.sec2[s]
            else:
                conv = P.convert(tgt, blob, nframes=nfix)
            prot, ppos, n = P.ps2_pose(tgt, blob, nfix)
            cv = C.pc_sample(conv)
            sk = C.pc_sample(stock[s])
            n = min(n, cv['n'], sk['n'])
            r = m_rec = sm.r0[s]
            att = (r[0x20], r[0x21], r[0x22])
            hits = []
            if s >= 0x140:
                a = sm.r1[s - 0x140]
                for c in (0, 1):
                    t = a[0x0C + 0x0E * c]
                    if t != 0xFF:
                        hits.append('c%d type %d frames %d-%d' % (c, t, a[0x0D + 0x0E * c], a[0x0E + 0x0E * c]))
            print('-- slot %d (%s, %d frames) sec0 +20 attach switch %s; hits: %s' % (
                s, src, n, att, '; '.join(hits) or 'none (not an attack slot)'))
            for j in (41, 42):
                e_conv = [_ang(cv['rot'][j][f], prot[j][f]) for f in range(n)]
                e_stock = [_ang(sk['rot'][j][f], prot[j][f]) for f in range(n)]
                # blade direction (+X of the attach bone) in the hand frame
                ax = (1.0, 0.0, 0.0)
                aim = [_vang(_qrot(cv['rot'][j][f], ax), _qrot(sk['rot'][j][f], ax)) for f in range(n)]
                tot = [_ang(cv['rot'][j][f], sk['rot'][j][f]) for f in range(n)]
                dpos = [math.dist(cv['pos'][j][f], sk['pos'][j][f]) if j in cv['pos'] and j in sk['pos'] else 0.0
                        for f in range(n)]
                bad = [f for f in range(n) if tot[f] > 10]
                print('  joint %d: conv vs PS2 mean %.2f max %.2f deg | stock vs PS2 mean %.1f max %.1f deg | '
                      'conv vs stock: %d/%d frames > 10 deg, max total %.1f, max blade-aim %.1f deg, '
                      'max attach-pos diff %.2f' % (
                          j, sum(e_conv) / n, max(e_conv), sum(e_stock) / n, max(e_stock), len(bad), n,
                          max(tot), max(aim), max(dpos)))
                if bad:
                    # world tip displacement (FK on the PC skeleton), body from each source
                    wt = []
                    for f in bad:
                        Wc = _world(par, tgt.pc['rest_rot'], tgt.pc['rest_pos'], cv['rot'], cv['pos'], f, j)
                        Ws = _world(par, tgt.pc['rest_rot'], tgt.pc['rest_pos'], sk['rot'], sk['pos'], f, j)
                        tc = Wc[j][1][0] + _qrot(Wc[j][0], (tip, 0, 0))[0], \
                            Wc[j][1][1] + _qrot(Wc[j][0], (tip, 0, 0))[1], Wc[j][1][2] + _qrot(Wc[j][0], (tip, 0, 0))[2]
                        ts = Ws[j][1][0] + _qrot(Ws[j][0], (tip, 0, 0))[0], \
                            Ws[j][1][1] + _qrot(Ws[j][0], (tip, 0, 0))[1], Ws[j][1][2] + _qrot(Ws[j][0], (tip, 0, 0))[2]
                        wt.append((math.dist(tc, ts), f))
                    rng = '%d-%d' % (bad[0], bad[-1])
                    print('      frames %s: blade-aim diff there %.1f-%.1f deg (roll is the rest); world tip '
                          'displacement max %.0f u (frame %d), mean %.0f u' % (
                              rng, min(aim[f] for f in bad), max(aim[f] for f in bad),
                              max(wt)[0], max(wt)[1], sum(w for w, _ in wt) / len(wt)))
    return 0


def cmd_sweep():
    """Per-frame rotation step of the hit-carrying attach joint inside every active weapon
    hit window.  The hit test sweeps the box between the previous and current frame, so a
    large step inside a window widens the swept volume (reach)."""
    import bonemap_common as C
    files = [(pname(Motion(os.path.join(BUILD, PORTS[k][0]), k)), Motion(os.path.join(BUILD, PORTS[k][0]), k))
             for k in PORTS]
    files += [(ROSETTA[0], Motion(os.path.join(BUILD, ROSETTA[0]), 10))]
    files += [(f, Motion(os.path.join(MOT, f), k)) for k, f in ((4, '04Sousou.bin'), (10, '10Chouun.bin'))]
    for name, m in files:
        cache = {}
        steps = []
        for i in range(192):
            r = m.r0[0x140 + i]
            if T.empty(r):
                continue
            slot = u32(r, 8)
            if slot not in m.sec2:
                continue
            a = m.r1[i]
            for c in (0, 1):
                t = a[0x0C + 0x0E * c]
                if t > 7:
                    continue
                j = 42 if t % 2 == 0 else 41
                if slot not in cache:
                    cache[slot] = C.pc_sample(m.sec2[slot])
                sm = cache[slot]
                if j not in sm['rot']:
                    continue
                q = sm['rot'][j]
                n = len(q)
                f0 = a[0x0D + 0x0E * c]
                f1 = a[0x0E + 0x0E * c]
                f0 = 0 if f0 == 0xFF else f0
                f1 = n - 1 if f1 == 0xFF else min(f1, n - 1)
                best = (0.0, -1)
                for f in range(max(1, f0), f1 + 1):
                    d = _ang(q[f - 1], q[f])
                    if d > best[0]:
                        best = (d, f)
                steps.append((best[0], 0x140 + i, c, j, best[1], slot))
        steps.sort(reverse=True)
        big = [x for x in steps if x[0] > 45]
        print('%-22s %d weapon windows; max step %.1f deg/frame; > 45 deg: %d %s' % (
            name, len(steps), steps[0][0] if steps else 0, len(big),
            ' '.join('%#x/c%d/j%d@f%d(slot %d)=%.0f' % (s, c, j, f, sl, d) for d, s, c, j, f, sl in big[:10])))
    return 0


# ---------------------------------------------------------------- kit check

KITS = os.path.join(ROOT, 'extracted', 'port', 'kits')
KIT_NAMES = {20: 'ZhangHe', 22: 'CaoPi', 23: 'TaishiCi', 27: 'LingTong', 30: 'MaChao', 40: 'YueYing'}
# Bullet rows the exe spawns by constant id (port_preflight.md): a kit may not change them.
EXE_BULLETS = set(range(0, 4)) | set(range(6, 11)) | {0x12, 0x14, 0x4A, 0x51} | set(range(0xF0, 0x100))
MODEL_IDS = {20: (63, 64, 65), 22: (69, 70, 71), 23: (72, 73, 74), 27: (84, 85, 86), 30: (93, 94, 95),
             40: (123, 124, 125)}


def _weapon_archive(mid):
    """Weapon model id -> archive id of its .g1m (FUN_004ef2c0 / FUN_004ef760)."""
    return 0x51C + mid if mid < 0x36 else (mid - 0x36) // 3 + 0x552


def _pc_names():
    out = {}
    for line in open(os.path.join(ROOT, 'extracted', 'lists', 'pc.csv'), encoding='utf-8'):
        f = line.rstrip('\r\n').split(',')
        if len(f) >= 7 and f[0].isdigit():
            out[int(f[0])] = f[6]
    return out


def _kit_file(tree, rel):
    p = os.path.join(tree, 'mods', rel)
    return open(p, 'rb').read() if os.path.exists(p) else None


def cmd_kits(root=KITS):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'weapon'))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
    import g1m_write  # noqa: E402
    import ps2fmt  # noqa: E402
    names = _pc_names()
    bad = []

    def fail(msg):
        bad.append(msg)
        print('  FAIL ' + msg)

    st_wd = open(os.path.join(WPN_PC, 'WeaponData.bin'), 'rb').read()
    st_wmd = open(os.path.join(WPN_PC, 'WeaponModelData.bin'), 'rb').read()
    st_bd = open(os.path.join(MOT, 'BulletData.bin'), 'rb').read()
    p_wd, p_wmd, p_bd = ps2fmt.load(14), ps2fmt.load(15), ps2fmt.load(919)
    fx = _kit_file(os.path.join(root, 'ALL'), 'effect/efffix.bin')
    fx_src = 'kit' if fx is not None else 'stock'
    if fx is None:
        fx = open(os.path.join(ROOT, 'extracted', 'pc', 'effect', 'efffix.bin'), 'rb').read()
    st_fx = open(os.path.join(ROOT, 'extracted', 'pc', 'effect', 'efffix.bin'), 'rb').read()
    fx_diff = [i for i in range(0x123) if fx[0x200 + 8 * i:0x208 + 8 * i] != st_fx[0x200 + 8 * i:0x208 + 8 * i]]
    print('efffix: %s; entries changed vs stock: %s; other bytes changed: %s' % (
        fx_src, ['%d: %d -> %d' % (i, u32(st_fx, 0x200 + 8 * i), u32(fx, 0x200 + 8 * i)) for i in fx_diff],
        len(fx) != len(st_fx) or any(fx[o] != st_fx[o] for o in range(len(fx)) if not 0x200 <= o < 0x200 + 8 * 0x123)))
    if len(fx) != len(st_fx) or any(u32(fx, 0x200 + 8 * i) == 0 and u32(st_fx, 0x200 + 8 * i) != 0 for i in range(0x123)):
        bad.append('efffix shrinks or unloads a stock effect')
    fx_count = [u32(fx, 0x200 + 8 * i) for i in range(0x123)]
    remap = {}
    for line in open(os.path.join(WPN_PORT, 'bullet_remap.csv')).read().splitlines()[1:]:
        a = line.split(',')
        remap[int(a[1])] = int(a[0])
    TAB = ('action/unit/motion/BulletData.bin', 'action/weapon/model/WeaponData.bin',
           'action/weapon/model/WeaponModelData.bin')

    print('=== kit trees under %s' % root)
    trees = {k: os.path.join(root, n) for k, n in KIT_NAMES.items()}
    trees_all = os.path.join(root, 'ALL')
    shared = {}
    union = {}
    for k, tree in list(trees.items()) + [('ALL', trees_all)]:
        files = {}
        for dp, _, fs in os.walk(os.path.join(tree, 'mods')):
            for f in fs:
                rel = os.path.relpath(os.path.join(dp, f), os.path.join(tree, 'mods')).replace('\\', '/')
                files[rel] = open(os.path.join(dp, f), 'rb').read()
        print('%-8s %2d files' % (k, len(files)))
        for rel in TAB:
            if rel not in files:
                fail('%s: missing %s' % (k, rel))
            elif shared.setdefault(rel, files[rel]) != files[rel]:
                fail('%s: %s differs from the other kits (tables must be the one merged copy)' % (k, rel))
        if k == 'ALL':
            if set(files) != set(union):
                fail('ALL: file set differs from the union of the kits: %s' % sorted(set(files) ^ set(union)))
            for rel in union:
                if rel in files and files[rel] != union[rel]:
                    fail('ALL: %s differs from its kit' % rel)
        else:
            for rel, b in files.items():
                if rel in union and union[rel] != b:
                    fail('kits disagree on %s' % rel)
                union[rel] = b
            cont = 'action/unit/motion/' + PORTS[k][0]
            built = open(os.path.join(BUILD, PORTS[k][0]), 'rb').read()
            if files.get(cont) != built:
                # flexible weapons: the weapon kit's container = built + weapon refs and banks (build_kits.py)
                try:
                    import importlib.util
                    spec = importlib.util.spec_from_file_location(
                        'moveset_build_kits', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_kits.py'))
                    mbk = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mbk)
                    mbk.check_flex_container(built, files.get(cont) or b'')
                    if cont + '2' not in files:
                        fail('%s: %s has weapon banks but no .bin2' % (k, cont))
                except (AssertionError, ValueError) as e:
                    fail('%s: %s is not the built container (%s)' % (k, cont, e))
    bd, wd, wmd = (shared.get(r) for r in TAB)
    if None in (wd, wmd, bd):
        return 1

    print('\n=== merged tables against stock')
    fam_rows = {k * 3 + v for k in PORTS for v in range(3)}
    for r in range(len(st_wd) // 16):
        a, b = st_wd[r * 16:r * 16 + 16], wd[r * 16:r * 16 + 16]
        if a != b:
            ok = r in fam_rows and b[:3] == p_wd[r * 16:r * 16 + 3] and b[3:] == a[3:]
            print('  WeaponData row %3d (family %d): %s -> %s %s' % (r, r // 3, a[:4].hex(' '), b[:4].hex(' '),
                                                                      'ok' if ok else ''))
            if not ok:
                fail('WeaponData row %d changed outside the six families or not the PS2 row' % r)
    all_ids = {m for v in MODEL_IDS.values() for m in v}
    for m in range(len(st_wmd) // 32):
        a, b = st_wmd[m * 32:m * 32 + 32], wmd[m * 32:m * 32 + 32]
        if a != b and not (m in all_ids and b == p_wmd[m * 32:m * 32 + 32]):
            fail('WeaponModelData row %d changed outside the six model ids or not the PS2 box' % m)
    print('  WeaponModelData: changed rows %s' % [m for m in range(len(st_wmd) // 32)
                                                   if st_wmd[m * 32:m * 32 + 32] != wmd[m * 32:m * 32 + 32]])
    mc = os.path.join(ROOT, 'extracted', 'port', 'weapon_machao')
    if os.path.isdir(mc):
        o_wd, o_wmd, o_bd = (open(os.path.join(mc, f), 'rb').read() for f in
                             ('WeaponData.bin', 'WeaponModelData.bin', 'BulletData.bin'))
        same = (all(o_wd[r * 16:r * 16 + 16] == wd[r * 16:r * 16 + 16] for r in (90, 91, 92)) and
                all(o_wmd[m * 32:m * 32 + 32] == wmd[m * 32:m * 32 + 32] for m in (93, 94, 95)))
        fxonly = all(o_bd[b * 96:b * 96 + 0x51] == bd[b * 96:b * 96 + 0x51] and
                     o_bd[b * 96 + 0x52:b * 96 + 96] == bd[b * 96 + 0x52:b * 96 + 96] for b in (75, 76, 82))
        print('  Ma Chao rows of the tested 2026-12-12 tables kept: WeaponData/WeaponModelData %s, '
              'BulletData 75/76/82 equal except the effect byte %s' % (same, fxonly))
        if not (same and fxonly):
            fail('merged tables changed a row of the tested Ma Chao kit')
    for b in range(256):
        a, n = st_bd[b * 96:b * 96 + 96], bd[b * 96:b * 96 + 96]
        if a == n:
            continue
        src = remap.get(b)
        if src is None:
            fail('BulletData row %d changed but is not in bullet_remap.csv' % b)
            continue
        if b in EXE_BULLETS:
            fail('BulletData row %d is hard-coded in the exe' % b)
        ps = p_bd[src * 96:src * 96 + 96]
        same = n[:0x51] == ps[:0x51] and n[0x53:] == ps[0x53:] and (
            n[0x52] == ps[0x52] or n[0x51:0x53] == st_bd[8 * 96 + 0x51:8 * 96 + 0x53])       # her bolts: effect and size of stock row 8
        e = n[0x51]
        vis = 'none (0xFF)' if e == 0xFF else ('PC effect %d, instance count %d' % (0x7C + e, fx_count[0x7C + e])
                                               if e < 0xA7 else 'INVALID byte %#x' % e)
        print('  BulletData row %3d <- PS2 %3d (PS2 effect %d): PS2 row except the effect %s; effect %s' % (
            b, src, 0x7C + ps[0x51] if ps[0x51] != 0xFF else -1, same, vis))
        if not same:
            fail('BulletData row %d is not the PS2 row %d' % (b, src))
        if e != 0xFF and (e >= 0xA7 or fx_count[0x7C + e] == 0):
            fail('BulletData row %d effect byte %#x is never spawned or never loaded' % (b, e))

    print('\n=== per character: bullets, weapon objects, weapon models')
    for k in PORTS:
        tree = trees[k]
        m = Motion(os.path.join(tree, 'mods', 'action', 'unit', 'motion', PORTS[k][0]), k)
        ids = {}
        for j, a in enumerate(m.r1):
            if T.empty(m.r0[0x140 + j]):
                continue
            for o in (0x28, 0x2B):
                if a[o] != 0xFF:
                    ids.setdefault(a[o], []).append(0x140 + j)
        bl = []
        for b in sorted(ids):
            row = bd[b * 96:b * 96 + 96]
            if not any(row):
                fail('%s: bullet %d is an empty row' % (m.name, b))
            if b in EXE_BULLETS and row != st_bd[b * 96:b * 96 + 96]:
                fail('%s: bullet %d is exe-reserved and changed' % (m.name, b))
            e = row[0x51]
            bl.append('%d:%s' % (b, 'fx%d' % (0x7C + e) if e < 0xA7 else ('arrow' if row[0x40] & 0x80 else '-')))
        need = hit_needs(m)
        rows = [wd[(k * 3 + v) * 16:(k * 3 + v) * 16 + 2] for v in range(3)]
        for v, r in enumerate(rows):
            if need[1] and r[0] == 0xFF:
                fail('%s variant %d: %d channels need weapon object 1 but WeaponData byte 0 is 0xFF' % (m.name, v, len(need[1])))
            if need[0] and r[1] == 0xFF:
                fail('%s variant %d: weapon object 0 missing' % (m.name, v))
        mids = sorted({x for r in rows for x in r if x != 0xFF})
        mdesc = []
        for mid in mids:
            box = struct.unpack_from('<6f', wmd, mid * 32)
            if box[3] <= 0:
                fail('%s: WeaponModelData box %d has no length' % (m.name, mid))
            arc = _weapon_archive(mid)
            g1m = names.get(arc, '?')
            g1t = names.get(arc + (0x5BB - 0x552) if mid >= 0x36 else 0x585 + mid, '?')
            kb = _kit_file(tree, g1m)
            st = 'kit' if kb is not None else 'stock'
            if kb is None:
                kb = open(os.path.join(ROOT, 'extracted', 'pc', g1m), 'rb').read()
            try:
                gm = g1m_write.parse(kb)
                nj = len(g1m_write.chunk(gm, 'SM1G')['joints'])
                rt = g1m_write.write(gm) == kb
            except Exception as ex:  # noqa: BLE001
                fail('%s: %s does not parse: %s' % (m.name, g1m, ex))
                nj, rt = -1, False
            tb = _kit_file(tree, g1t)
            if tb is not None and tb[:8] != b'GT1G0500':
                fail('%s: %s is not a G1T 0500' % (m.name, g1t))
            mdesc.append('id %d -> %s (%s, %d joints, rewrite byte-exact %s) + %s (%s) box x %.0f..%.0f' % (
                mid, os.path.basename(g1m), st, nj, rt, os.path.basename(g1t), 'kit' if tb else 'stock',
                box[0], box[0] + box[3]))
        print('%s: WeaponData %s; object-1 channels %d, object-0 channels %d' % (
            m.name, ' '.join(r.hex() for r in rows), len(need[1]), len(need[0])))
        print('    bullets: %s' % ' '.join(bl))
        for d in mdesc:
            print('    weapon ' + d)
    print('\nkits: %s' % ('OK' if not bad else '%d FAILURES' % len(bad)))
    return 1 if bad else 0


def main(argv):
    cmd = argv[0] if argv else 'all'
    if cmd in ('tables', 'all'):
        cmd_tables()
    if cmd in ('g1a', 'all'):
        print('\n\n######## G1A')
        cmd_g1a()
    if cmd in ('attach', 'all'):
        print('\n\n######## weapon attach 41/42')
        cmd_attach()
    if cmd in ('sweep', 'all'):
        print('\n\n######## attach-joint step inside hit windows')
        cmd_sweep()
    if cmd == 'kits':
        return cmd_kits(argv[1] if len(argv) > 1 else KITS)
    if cmd not in ('tables', 'g1a', 'attach', 'sweep', 'all'):
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
