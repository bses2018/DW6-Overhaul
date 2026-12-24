"""Convert PS2 (SLUS-21774) moveset tables to DW6 PC sec0/sec1.

sec0 = action table (512 x 0x40), sec1 = attack table (192 x 0x40).
See docs/re/moveset_tables.md for the field meanings and the rules used here.
Standard library only; run with `python -I`.

usage:
  python -I ps2_tables_to_pc.py validate [k ...]        leave-one-out vs real PC tables
                                                        (default: 0-16, then the clones)
  python -I ps2_tables_to_pc.py port [k ...]            the six PS2-exclusive movesets
                                                        -> extracted/port/moveset/NN_sec01.bin
  python -I ps2_tables_to_pc.py convert k out.bin [--pc-banks] [--standin-weapons]
                                                        [--no-events] [--weight=0a|0b|0c] [--loo]
                                                        [--bullets=bullet_remap.csv]
  port [--standin-weapons] also writes NN_sec01_standin.bin (= --standin-weapons: sec0 +0x14/+0x18 all 0x1FF,
  for stand-in PC weapon models) and port_report.txt.
Output file NN_sec01.bin = sec0 (0x8000) followed by sec1 (0x3000).
"""
import os
import struct
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dw6tables import (ATK_BASE, FLEX_FAMILIES, N_ACT, N_ATK, NAMES, REC, ROOT, SENT,  # noqa: E402
                       TARGETS, TRAIN_POOL, PS2Char, bank_slots, cues, empty, family_of,
                       live, pack_cues, pc_sections, recs, u32)

OUT_DIR = os.path.join(ROOT, 'extracted', 'port', 'moveset')

WEIGHT_IDS = (0x0A, 0x0B, 0x0C)   # PS2 0x0A -> PC 0x0A/0x0B/0x0C, per character
# +0x04 bit 14 fades weapon object 0 out (FUN_004e3d80, FUN_00507e50). On the PC's own Yue Ying object 0 is the
# loose arrow; on the PS2 it is the crossbow. These records come from the PC file (and set A has nothing but the
# flag in the victory/defeat poses 0x3C-0x3F, which the player's set B clears), so her weapon vanished there.
# Empires clears the flag in exactly these records and keeps it in the others (checked 2026-12-23).
HIDE_WEAPON_0 = 0x4000
YY_SHOW_WEAPON = (0x34, 0x35, 0x36, 0x37, 0x3C, 0x3D, 0x3E, 0x3F)
W = 0xFFFE                        # placeholder for "this character's weight-class cue id"
EVENT_MAX = 0x13                  # sec1 +0x2F event type is live if < 0x13 (FUN_0050fdf0)
CUE_MAX = 0xF4                    # FUN_00574be0 returns at once for a cue id > 0xF4
S1_ID_FIELDS = (0x28, 0x2B)       # sec1 bullet ids (BulletData rows) of hit channels 0/1; 0xFF = none
BULLET_CSV = os.path.join(ROOT, 'extracted', 'port', 'weapon', 'bullet_remap.csv')


def load_bullet_remap(path=BULLET_CSV):
    """PS2 bullet id -> PC bullet row, as written by tools/weapon port_weapon_tables.py."""
    import csv
    out = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            out[int(row['ps2_bullet'], 0)] = int(row['pc_bullet'], 0)
    return out


# --------------------------------------------------------------------------- helpers

def ps2_tokens(r):
    """Live cue tokens of a record as (position, id, frame)."""
    return [(p, i, f) for p, (i, f) in enumerate(cues(r)) if i != 0xFF and f != 0xFF]


def pair_partner(tokens, j):
    """PS2 writes some voice cues as 0x23@f followed by 0x24@f+3 (see doc)."""
    _, i, f = tokens[j]
    return i == 0x24 and any(t[1] == 0x23 and t[2] + 3 == f for t in tokens)


def token_keys(slot, tokens, j):
    _, i, f = tokens[j]
    ids = tuple(t[1] for t in tokens)
    ordn = sum(1 for t in tokens[:j] if t[1] == i)
    paired = any(t[1] == 0x24 and t[2] == f + 3 for t in tokens) if i == 0x23 else pair_partner(tokens, j)
    return [('s_ord_ids', slot, i, ordn, ids),
            ('s_ord', slot, i, ordn),
            ('s', slot, i, paired),
            ('g_pair', i, paired, ordn, sum(1 for t in tokens if t[1] == i)),
            ('g', i, paired),
            ('id', i)]


def align(m, c):
    """Align PS2 tokens of m with PC tokens of c by frame.

    Returns (outcomes, inserted): outcomes[j] = PC id for PS2 token j or None (deleted);
    inserted = PC tokens (pos, id, frame) with no PS2 counterpart."""
    a, b = ps2_tokens(m), ps2_tokens(c)
    used = set()
    out = []
    for j, (_, i, f) in enumerate(a):
        cand = [q for q, t in enumerate(b) if q not in used and t[2] == f]
        same = [q for q in cand if b[q][1] == i]
        q = (same or cand or [None])[0]
        if q is None or (pair_partner(a, j) and not same):
            out.append(None)
        else:
            used.add(q)
            out.append(b[q][1])
    ins = [t for q, t in enumerate(b) if q not in used]
    return a, out, ins


def weight_class_of_pc(ps2, pc0):
    """The PC id used for this character's PS2 0x0A cues (majority)."""
    c = Counter()
    for m, p in zip(ps2.M0, pc0):
        if empty(m) or empty(p):
            continue
        a, out, _ = align(m, p)
        for (_, i, _), o in zip(a, out):
            if i == 0x0A and o in WEIGHT_IDS:
                c[o] += 1
    return c.most_common(1)[0][0] if c else 0x0A


# --------------------------------------------------------------------------- model

# Record units for the per-field nearest-neighbour vote on restored records:
# halfwords, except the weapon-object refs (set from the output banks) and the cue block.
UNITS = [(o, 2) for o in range(0, 0x24, 2) if not 0x14 <= o < 0x1C] + [(0x24, 16)] + \
        [(o, 2) for o in range(0x34, 0x40, 2)]


class Model:
    """Statistics learned from (PS2, PC) table pairs of the training characters."""

    def __init__(self, pool):
        self.pool = sorted(pool)
        self.exact = defaultdict(Counter)       # (slot, ps2 cue bytes) -> PC cue bytes
        self.tok = defaultdict(Counter)         # token key -> PC id / None
        self.ins = defaultdict(Counter)         # slot -> (id, frame) inserted on PC
        self.ndef = Counter()                   # slot -> chars with both records defined
        self.restore = defaultdict(dict)        # slot -> {k: PC record} where PS2 cleared it
        self.nclr = Counter()                   # slot -> chars where PS2 cleared it
        self.clear = Counter()                  # slot -> chars where PC cleared a PS2 record
        self.ndef_ps2 = Counter()
        self.anim = defaultdict(Counter)        # slot -> PC +0x08 where PS2 +0x08 = 0x1FF
        self.s1_takeA = defaultdict(Counter)    # (slot, off) -> 'A' / 'B'
        self.s1_val = defaultdict(Counter)      # (off, PS2 value) -> PC value
        self.s1_val_slot = defaultdict(Counter) # (slot, off, PS2 value) -> PC value
        self.ev_restore = defaultdict(Counter)  # slot -> restored? True/False
        self.ev_off = Counter()                 # PC event frame - min cue frame
        self.ev_off_slot = defaultdict(Counter)
        self.weight = {}
        self.cols = {}
        self.pc_cue_ids = set()                 # cue ids any PC table uses
        self.pc_s1_ids = set()                  # sec1 +0x28 ids any PC table uses
        self.ps2_cue_ids = set()                # cue ids any PS2 table uses
        for k in self.pool:
            self._learn(k)
        for k in self.pool + [41, 42, 43, 44, 45, 46]:
            P = pc_sections(k)
            for r in recs(P[0]):
                self.pc_cue_ids.update(i for i, _ in live(cues(r)))
            self.pc_s1_ids.update(r[0x28] for r in recs(P[1]))
        for k in self.pool:
            for m in PS2Char(k).M0:
                self.ps2_cue_ids.update(i for i, _ in live(cues(m)))
        # PC-only ids: effects/sounds PC added (per character or per slot), never the
        # image of a PS2 cue (so not 0x37/0x3F/0x0B/0x0C)
        inserted = {i for c in self.ins.values() for (i, _) in c}
        mapped = {o for c in self.tok.values() for o in c if o is not None}
        self.pc_only_ids = inserted - mapped - self.ps2_cue_ids

    def _learn(self, k):
        ps2 = PS2Char(k)
        P = pc_sections(k)
        pc0, pc1 = recs(P[0]), recs(P[1])
        wcls = self.weight[k] = weight_class_of_pc(ps2, pc0)
        self.cols[k] = columns(ps2)
        for r in range(N_ACT):
            m, c = ps2.M0[r], pc0[r]
            if empty(m):
                self.nclr[r] += 1
                if not empty(c):
                    self.restore[r][k] = c
                continue
            self.ndef_ps2[r] += 1
            if empty(c):
                self.clear[r] += 1
                continue
            self.ndef[r] += 1
            if u32(m, 8) == SENT:
                self.anim[r][u32(c, 8)] += 1
            a, out, ins = align(m, c)
            pcq = bytes(c[0x24:0x34])
            if any(t[1] == 0x0A for t in a):
                pcq = pcq.replace(struct.pack('<H', wcls), struct.pack('<H', W))
            self.exact[(r, bytes(m[0x24:0x34]))][pcq] += 1
            for j, o in enumerate(out):
                if a[j][1] == 0x0A and o == wcls:
                    o = W
                for key in token_keys(r, a, j):
                    self.tok[key][o] += 1
            for _, i, f in ins:
                self.ins[r][(i, f)] += 1
        A1, B1 = ps2.A1, ps2.B1
        for r in range(N_ATK):
            a, b, p = A1[r], B1[r], pc1[r]
            for o in range(REC):
                if a[o] != b[o] and p[o] in (a[o], b[o]):
                    self.s1_takeA[(r, o)]['A' if p[o] == a[o] else 'B'] += 1
                if o in S1_ID_FIELDS:
                    self.s1_val[(o, b[o])][p[o]] += 1
                    self.s1_val_slot[(r, o, b[o])][p[o]] += 1
            if b[0x2F] < EVENT_MAX and b[0x30] == 0xFF and a[0x30] == 0xFF:
                ok = p[0x30] != 0xFF and p[0x2F] < EVENT_MAX
                self.ev_restore[r][ok] += 1
                if ok:
                    ref = event_ref(ps2.M0[ATK_BASE + r], b)
                    self.ev_off[p[0x30] - ref] += 1
                    self.ev_off_slot[r][p[0x30] - ref] += 1

    # ---- predictions

    def predict_token(self, r, a, j):
        for key in token_keys(r, a, j):
            c = self.tok.get(key)
            if not c:
                continue
            n = sum(c.values())
            if key[0].startswith('s') and n < 2:
                continue
            return c.most_common(1)[0][0], key[0]
        return a[j][1], 'none'

    def restore_record(self, r, cols_k):
        """Rebuild a record the PS2 cleared: per field, vote among the 3 training characters
        whose PS2 tables agree best with this character's in that field (column similarity)."""
        cand = self.restore[r]
        base = Counter(cand.values()).most_common(1)[0][0]
        out = bytearray(base)
        for off, size in UNITS:
            vals = {j: bytes(rec[off:off + size]) for j, rec in cand.items()}
            if len(set(vals.values())) == 1:
                continue
            sims = sorted(((similarity(cols_k[(off, size)], self.cols[j][(off, size)]), j) for j in vals),
                          reverse=True)
            top = sims[:3]
            votes = Counter(vals[j] for _, j in top)
            best = max(votes.items(), key=lambda kv: (kv[1], max(s for s, j in top if vals[j] == kv[0])))[0]
            out[off:off + size] = best
        return bytes(out)


def columns(ps2):
    """Per record unit, the values of all defined PS2 records (slot -> bytes)."""
    cols = {}
    for off, size in UNITS:
        cols[(off, size)] = {r: bytes(m[off:off + size]) for r, m in enumerate(ps2.M0) if not empty(m)}
    return cols


def similarity(a, b):
    common = a.keys() & b.keys()
    return sum(1 for r in common if a[r] == b[r]) / max(1, len(common))


def event_ref(s0rec, s1rec):
    fr = [f for _, i, f in ps2_tokens(s0rec)] if not empty(s0rec) else []
    return min(fr) if fr else s1rec[0x0D]


# --------------------------------------------------------------------------- conversion

class Options:
    def __init__(self, wbank=None, events=True, weight=None, weapon_anims=True, order='keep', clone=None,
                 bullets=None):
        self.wbank = wbank          # {3: slots, 4: slots} of the output container, or None = PS2 banks
        self.events = events
        self.weight = weight
        self.weapon_anims = weapon_anims
        self.order = order
        self.clone = clone          # ports: sec0 records of the character's own PC (clone) file
        self.bullets = bullets      # ports: {PS2 bullet: PC row} from bullet_remap.csv; replaces
                                    # the learned remap (the PS2 bullet rows are ported as such)


def convert(k, model, opt=None, log=None):
    """Return (sec0 bytes, sec1 bytes, notes)."""
    opt = opt or Options()
    log = log if log is not None else []
    ps2 = PS2Char(k)
    wbank = opt.wbank if opt.wbank is not None else ps2.wbank
    if not opt.weapon_anims:
        wbank = {3: set(), 4: set()}
    wcls = opt.weight
    if wcls is None:
        # Not recoverable from PS2 data (PS2 writes 0x0A for everyone); default = the
        # PS2 id itself (PC "medium"). Ports pass the PC clone file's class.
        wcls = 0x0A
        log.append(('weight', 'weight-class cue %#04x (default)' % wcls))
    cols_k = columns(ps2)
    out0 = []
    for r in range(N_ACT):
        m = ps2.B0[r] if k == 40 and r in range(0x3C, 0x40) else ps2.M0[r]     # see YY_SHOW_WEAPON
        if empty(m):
            n = model.nclr[r]
            if n and len(model.restore[r]) * 2 >= n:
                if opt.clone is not None and not empty(opt.clone[r]):
                    # the PC's own record for this character's model (generic slots)
                    rec = opt.clone[r]
                    if k == 40 and r in YY_SHOW_WEAPON:
                        rec = rec[:4] + struct.pack('<I', u32(rec, 4) & ~HIDE_WEAPON_0) + rec[8:]
                    log.append(('restored_clone', r))
                else:
                    rec = model.restore_record(r, cols_k)
                out0.append(fix_weapon(rec, r, wbank, k, restored=True))
                log.append(('restored', r))
            else:
                out0.append(fix_weapon(m, r, wbank, k, cleared=True))
            continue
        if model.ndef_ps2[r] and model.clear[r] * 2 > model.ndef_ps2[r]:
            # PC clears this record for most characters
            out0.append(fix_weapon(bytes(m[:0x24]) + b'\xff\x00' * 8 + bytes(m[0x34:]), r, wbank, k,
                                   cleared=True))
            log.append(('cleared', r))
            continue
        rec = convert_cues(m, r, model, wcls, log, opt.order)
        if u32(rec, 8) == SENT and model.anim[r]:
            v, n = model.anim[r].most_common(1)[0]
            if v != SENT and n * 2 > model.ndef[r]:
                rec = rec[:8] + struct.pack('<I', v) + rec[12:]
                log.append(('anim_restored', r, v))
        if opt.clone is not None and r < ATK_BASE:
            # generic (non-attack) actions only: attack slots are the PS2 moveset's own
            rec = clone_cues(rec, opt.clone[r], r, model, log)
        out0.append(fix_weapon(rec, r, wbank, k))
    out1 = []
    for r in range(N_ATK):
        a, b = ps2.A1[r], ps2.B1[r]
        o = bytearray(b)
        for off in range(REC):
            if a[off] != b[off]:
                c = model.s1_takeA.get((r, off))
                if c and c['A'] > c['B']:
                    o[off] = a[off]
                    log.append(('s1_fromA', ATK_BASE + r, off, b[off], a[off]))
        for off in S1_ID_FIELDS:
            v = o[off]
            if opt.bullets is not None:
                if v != 0xFF and opt.bullets.get(v, v) != v:
                    o[off] = opt.bullets[v]
                    log.append(('bullet_csv', ATK_BASE + r, off, v, o[off]))
                elif v != 0xFF:
                    log.append(('bullet_keep', ATK_BASE + r, off, v))
                continue
            c = model.s1_val.get((off, v))
            if v not in model.pc_s1_ids and not c:
                # kept: in leave-one-out, ids unique to one character survive on PC unchanged
                log.append(('s1_id_unknown', ATK_BASE + r, off, v))
                continue
            if c and c[v] == 0 and sum(c.values()) >= 2:
                # an id the PC never keeps: remap (slot-specific vote first)
                cs = model.s1_val_slot.get((r, off, v))
                new = (cs or c).most_common(1)[0][0]
                o[off] = new
                log.append(('s1_id_map', ATK_BASE + r, off, v, new))
        if opt.events and o[0x2F] < EVENT_MAX and o[0x30] == 0xFF:
            c = model.ev_restore.get(r)
            if a[0x30] != 0xFF and a[0x2F] == o[0x2F]:
                o[0x30] = a[0x30]
                log.append(('event_A', ATK_BASE + r))
            elif c and c[True] > c[False]:
                ref = event_ref(ps2.M0[ATK_BASE + r], b)
                cs = model.ev_off_slot.get(r)
                if cs and sum(cs.values()) >= 3:
                    off_ = sorted(cs.elements())[sum(cs.values()) // 2]   # per-slot median
                else:
                    off_ = model.ev_off.most_common(1)[0][0] if model.ev_off else 0
                o[0x30] = max(0, min(0xFE, ref + off_))
                log.append(('event_guess', ATK_BASE + r, o[0x2F], o[0x30]))
        out1.append(bytes(o))
    return b''.join(out0), b''.join(out1), log


def convert_cues(m, r, model, wcls, log, order='keep'):
    key = (r, bytes(m[0x24:0x34]))
    c = model.exact.get(key)
    a = ps2_tokens(m)
    if c:
        best, n = c.most_common(1)[0]
        if n * 2 > sum(c.values()) and (n >= 2 or sum(c.values()) == 1):
            best = best.replace(struct.pack('<H', W), struct.pack('<H', wcls))
            # keep a PC-only cue only if most characters carry it here; otherwise it is
            # one character's trait (e.g. 0x4F armour, 0x50 Gan Ning's bells)
            nd = model.ndef[r]
            toks = [struct.unpack_from('<HH', best, 4 * q) for q in range(4)]
            strip = [(i, f) for i, f in toks if i != 0xFF and f != 0xFF and i in model.pc_only_ids
                     and not (nd and model.ins[r][(i, f)] * 2 > nd)]
            if strip:
                for i, f in strip:
                    log.append(('trait_stripped', r, i, f))
                rec = pack_cues(m, [t for t in live(toks) if t not in strip])
            else:
                rec = bytes(m[:0x24]) + best + bytes(m[0x34:])
            if rec[0x24:0x34] != bytes(m[0x24:0x34]):
                log.append(('cue_exact', r))
            return rec
    toks = []
    for j, (pos, i, f) in enumerate(a):
        o, how = model.predict_token(r, a, j)
        if o == W:
            o = wcls
        if i > CUE_MAX:
            # FUN_00574be0 ignores ids > 0xF4: a PS2-only effect the PC cannot play
            log.append(('cue_unknown', r, i, f))
            continue
        if how == 'none' and i not in model.pc_cue_ids:
            log.append(('cue_unseen', r, i, f))
        if o is None:
            log.append(('cue_drop', r, i, f, how))
            continue
        if o != i:
            log.append(('cue_map', r, i, o, f, how))
        toks.append((o, f, i != o))
    # PC-only cues that most training characters carry in this slot
    n = model.ndef[r]
    for (i, f), cnt in model.ins[r].most_common():
        if n and cnt * 2 > n and len(toks) < 4 and (i, f) not in [t[:2] for t in toks]:
            toks.append((i, f, True))
            log.append(('cue_insert', r, i, f))
    if order == 'sort':
        toks.sort(key=lambda t: t[1])
    elif order == 'moved':
        # tokens the remap touched go back in frame order; untouched keep the PS2 order
        fixed = [t for t in toks if not t[2]]
        for t in [t for t in toks if t[2]]:
            pos = next((q for q, u in enumerate(fixed) if u[1] > t[1]), len(fixed))
            fixed.insert(pos, t)
        toks = fixed
    return pack_cues(m, [t[:2] for t in toks])


def clone_cues(rec, c, r, model, log):
    """Ports only: reuse the character's own PC record where it is the same action.

    If the converted record equals the PC clone record outside the cue block and every
    PS2-derived cue is in the clone's cue list, the clone's cues are the PC's tuning of this
    action for this model (e.g. 0xE8 frame at 0x40/0x41): adopt them. Otherwise carry the
    model's PC-only trait cues (0x4F armour, 0x50 bells ...) that follow a footstep cue."""
    if empty(c):
        return rec
    mask = lambda b: bytes(b[:0x14]) + bytes(b[0x1C:0x24]) + bytes(b[0x34:0x3C])
    mine = live(cues(rec))
    theirs = live(cues(c))
    derived = [t for t in mine if t[0] not in model.pc_only_ids]
    if mask(rec) == mask(c) and all(t in theirs for t in derived):
        if mine != theirs:
            log.append(('clone_cues', r))
        return bytes(rec[:0x24]) + bytes(c[0x24:0x34]) + bytes(rec[0x34:])
    add = []
    for i, f in theirs:
        if i not in model.pc_only_ids or any(t[0] == i for t in mine):
            continue
        refs = [(g, j) for j, g in theirs if j in (0x23, 0x24) and 0 <= f - g <= 8]
        if not refs:
            continue
        g, j = refs[0]
        mg = [h for jj, h in mine if jj == j]
        if mg:
            add.append((i, mg[0] + f - g))
    # one trait cue per footstep: pair them up in order
    add = sorted(set(add))
    if add and len(mine) + len(add) <= 4:
        log.append(('trait_carried', r, add))
        return pack_cues(rec, mine + add)
    return rec


def fix_weapon(rec, r, wbank, k, cleared=False, restored=False):
    """+0x14 / +0x18: weapon-object A / B animation slot (sec3 / sec4 bank).

    A reference must name a slot present in the output bank, else 0x1FF. Weapon families
    2/15/38 (flexible weapons, FUN_004e2330) use slot 0 as the default instead of 0x1FF."""
    b = bytearray(rec)
    for off, bi in ((0x14, 3), (0x18, 4)):
        v = u32(b, off)
        dflt = 0 if (k in FLEX_FAMILIES and 0 in wbank[bi]) else SENT
        if cleared:
            v = dflt
        elif restored:
            # FUN_004e2330 substitutes slot 0x18 for weapon family 2 (Sima Yi) in some states;
            # PC's restored records of set 2 name 0x18 directly
            busy = 0x18 if (k == 2 and 0x18 in wbank[bi]) else dflt
            v = r if r in wbank[bi] else busy
        elif v != SENT and v not in wbank[bi]:
            v = SENT
        struct.pack_into('<I', b, off, v)
    return bytes(b)


# --------------------------------------------------------------------------- validation

def classify0(o, p, r):
    if o == p:
        return None
    if empty(o) and not empty(p):
        return 'record cleared, PC defines it'
    if empty(p) and not empty(o):
        return 'PS2-only record (PC clears it)'
    offs = {x for x in range(REC) if o[x] != p[x]}
    cls = []
    if offs & set(range(0x24, 0x34)):
        lo, lp = live(cues(o)), live(cues(p))
        if sorted(lo) == sorted(lp):
            cls.append('cue order only')
        else:
            so, sp = Counter(lo), Counter(lp)
            miss, extra = sp - so, so - sp
            ids_m = sorted({i for i, _ in miss.elements()})
            ids_e = sorted({i for i, _ in extra.elements()})
            fo = sorted(f for _, f in miss.elements())
            fe = sorted(f for _, f in extra.elements())
            if set(ids_m) | set(ids_e) <= {0x37, 0x3F, 0x23, 0x24} and (0x37 in ids_m or 0x3F in ids_m):
                cls.append('cue 0x23->0x37/0x3F variant')
            elif fo == fe and fo:
                if set(ids_m) | set(ids_e) <= {0x37, 0x3F, 0x23}:
                    cls.append('cue 0x23->0x37/0x3F variant')
                elif set(ids_m) | set(ids_e) <= set(WEIGHT_IDS):
                    cls.append('cue weight class 0x0A/0B/0C')
                else:
                    cls.append('cue id other')
            elif not extra:
                cls.append('PC-only cue missing (%s)' % ','.join('%02x' % i for i in ids_m))
            elif not miss:
                cls.append('PS2 cue kept, PC drops it (%s)' % ','.join('%02x' % i for i in ids_e))
            elif sorted(ids_m) == sorted(ids_e):
                cls.append('cue frame differs (%s)' % ','.join('%02x' % i for i in ids_m))
            else:
                cls.append('cue mixed (PC %s / out %s)' % (','.join('%02x@%d' % t for t in sorted(miss.elements())),
                                                           ','.join('%02x@%d' % t for t in sorted(extra.elements()))))
    if offs & set(range(0x14, 0x1C)):
        cls.append('weapon-object slot')
    rest = sorted({x // 2 * 2 for x in offs if not (0x24 <= x < 0x34 or 0x14 <= x < 0x1C)})
    if rest:
        cls.append('field ' + ','.join('+%02X' % x for x in rest))
    return ' + '.join(cls)


def classify1(o, p, ps2b):
    if o == p:
        return None
    offs = [x for x in range(REC) if o[x] != p[x]]
    if offs == [0x30]:
        if ps2b[0x30] == 0xFF and o[0x30] != 0xFF and p[0x30] != 0xFF:
            return 'restored event frame off by %+d' % (o[0x30] - p[0x30])
        if o[0x30] == 0xFF:
            return 'event removed on PS2, not restored'
        if p[0x30] == 0xFF:
            return 'event restored, PC has none'
        return 'event frame changed on PS2'
    if set(offs) <= {0x2F, 0x30}:
        return 'event type/frame changed'
    return 'attack params ' + ','.join('+%02X' % x for x in offs[:8]) + ('...' if len(offs) > 8 else '')


def model_weight(k):
    """The weight-class cue id the real PC file uses (oracle, for the breakdown only)."""
    return weight_class_of_pc(PS2Char(k), recs(pc_sections(k)[0]))


BUCKETS = [
    ('W  weight-class cue (PC per-character choice, PS2 has 0x0A only)', ('weight class',)),
    ('V  0x23 -> 0x37/0x3F voice variant (lossy, PS2 merged two ids)', ('0x23->0x37', 'cue mixed')),
    ('P  PC-only cue added for this character (no PS2 counterpart)', ('PC-only cue missing',)),
    ('D  PS2 cue that PC removed for this character', ('PC drops it',)),
    ('F  cue frame differs (per-character timing of a PC cue)', ('cue frame differs',)),
    ('O  cue order only (same cues, other positions; no effect)', ('cue order only',)),
    ('I  other cue id', ('cue id other',)),
    ('R  record presence (PC adds or clears a whole record)', ('record cleared', 'PS2-only record')),
    ('X  weapon-object slot +0x14/+0x18', ('weapon-object slot',)),
    ('T  restored template: per-character field', ('field',)),
]
BUCKETS1 = [
    ('E1 restored attack-voice event: frame guessed', ('restored event frame',)),
    ('E2 event restored but PC has none / not restored', ('event restored, PC has none', 'not restored')),
    ('E3 event frame/type changed on PS2', ('event frame changed', 'event type/frame')),
    ('A  attack parameters changed on PS2 (balance/behaviour)', ('attack params',)),
]


def bucket(c, table):
    for name, keys in table:
        if any(x in c for x in keys):
            return name
    return '?  ' + c


def validate(ks, verbose=False, use_pc_banks=True, order='keep', weight_oracle=False):
    tot = Counter()
    allcls = Counter()
    rows = []
    for k in ks:
        pool = [x for x in TRAIN_POOL if x not in family_of(k)]
        model = Model(pool)
        P = pc_sections(k)
        wb = {3: bank_slots(P[3]), 4: bank_slots(P[4])} if use_pc_banks else None
        log = []
        wo = model_weight(k) if weight_oracle else None
        s0, s1, log = convert(k, model, Options(wbank=wb, order=order, weight=wo), log)
        o0, o1 = recs(s0), recs(s1)
        p0, p1 = recs(P[0]), recs(P[1])
        ps2 = PS2Char(k)
        # raw PS2 baseline: merged table, unconverted
        base0 = sum(1 for a, b in zip(ps2.M0, p0) if a != b)
        base1 = sum(1 for a, b in zip(ps2.B1, p1) if a != b)
        c0, c1 = Counter(), Counter()
        restored = {x[1] for x in log if x[0] == 'restored'}
        sem0 = 0
        for r in range(N_ACT):
            c = classify0(o0[r], p0[r], r)
            if c:
                if r in restored and not c.startswith('cue'):
                    c = 'field (restored record) ' + c
                c0[c] += 1
                if c != 'cue order only':
                    sem0 += 1
                if verbose:
                    print('   %2d %#05x %s\n        out %s\n        pc  %s' % (k, r, c, o0[r].hex(), p0[r].hex()))
        for r in range(N_ATK):
            c = classify1(o1[r], p1[r], ps2.B1[r])
            if c:
                c1[c] += 1
                if verbose:
                    print('   %2d s1 %#05x %s' % (k, ATK_BASE + r, c))
        d0, d1 = sum(c0.values()), sum(c1.values())
        rows.append((k, base0, d0, sem0, base1, d1))
        tot.update({'base0': base0, 'd0': d0, 'sem0': sem0, 'base1': base1, 'd1': d1})
        for c, n in c0.items():
            allcls['sec0: ' + c] += n
        for c, n in c1.items():
            allcls['sec1: ' + c] += n
        wl = [x for x in log if x[0] == 'weight']
        print('k=%2d sec0 raw %3d -> out %3d (semantic %3d)   sec1 raw %3d -> out %3d   %s' %
              (k, base0, d0, sem0, base1, d1, wl[0][1] if wl else ''))
    print('TOTAL', dict(tot))
    for c, n in sorted(allcls.items(), key=lambda x: -x[1]):
        print('  %5d  %s' % (n, c))
    bk = Counter()
    for c, n in allcls.items():
        sec, c2 = c.split(': ', 1)
        bk[(sec, bucket(c2, BUCKETS if sec == 'sec0' else BUCKETS1))] += n
    print('RESIDUAL FAMILIES')
    for (sec, b), n in sorted(bk.items()):
        print('  %s %5d  %s' % (sec, n, b))
    return rows, allcls


# --------------------------------------------------------------------------- CLI

WEIGHT_SLOTS = (0x7C, 0x7D, 0x179, 0x17A, 0x17B, 0x17C, 0x1A1)
SET40_SLOTS = list(range(0x140, 0x14E)) + [0x160, 0x162] + list(range(0x185, 0x191))  # FUN_0051f9e0


def clone_weight(k):
    """Weight-class cue id the PC clone file of k uses (0x0A/0x0B/0x0C)."""
    p0 = recs(pc_sections(k)[0])
    c = Counter(i for r in WEIGHT_SLOTS for i, _ in live(cues(p0[r])) if i in WEIGHT_IDS)
    return c.most_common(1)[0][0] if c else 0x0A


def port_report(k, model, s0, s1, log, opt):
    """Everything in the converted tables that could not be mapped with certainty."""
    ps2 = PS2Char(k)
    o0, o1 = recs(s0), recs(s1)
    pc_ids = set()
    for j in model.pool:
        for r in recs(pc_sections(j)[0]):
            pc_ids |= {i for i, _ in live(cues(r))}
    known = {key[1] for key in model.tok if key[0] == 'id'}
    L = []
    w = L.append
    w('# %02d %s: PS2 set B %d / set A %d, slots 60-63 from %d / %d' %
      (k, NAMES.get(k, ''), 222 + k, 157 + k, 270 + k, 312 + k))
    w('weight-class cue id: %#04x (from the PC clone file; PS2 has 0x0A only)' % opt.weight)
    # cue ids
    used = Counter()
    for m in ps2.M0:
        if not empty(m):
            used.update(i for i, _ in live(cues(m)))
    unk = sorted(i for i in used if i not in known)
    unkc = [x for x in log if x[0] == 'cue_unknown']
    w('PS2 cue ids > 0xF4 (PC dispatcher ignores them), dropped: %s' %
      (' '.join('%#05x:%02x@%d' % x[1:] for x in unkc) or 'none'))
    unks = [x for x in log if x[0] == 'cue_unseen']
    w('PS2 cue ids <= 0xF4 that no PC table uses, KEPT (PC meaning unknown): %s' %
      (' '.join('%#05x:%02x@%d' % x[1:] for x in unks) or 'none'))
    w('PS2 cue ids never seen in the training pairs: %s' %
      (', '.join('%#04x x%d%s' % (i, used[i], '' if i in pc_ids else ' (absent from every PC table)')
                 for i in unk) or 'none'))
    outids = Counter()
    for r in o0:
        if not empty(r):
            outids.update(i for i, _ in live(cues(r)))
    w('output cue ids absent from every PC table: %s' %
      (', '.join('%#04x' % i for i in sorted(outids) if i not in pc_ids) or 'none'))
    # guesses
    maps = [x for x in log if x[0] == 'cue_map']
    amb = [x for x in maps if x[2] == 0x23 and x[3] in (0x37, 0x3F)]
    w('0x23 -> 0x37/0x3F choices (lossy; slot, frame, choice, evidence): %d' % len(amb))
    for x in amb:
        w('    %#05x @%d -> %#04x (%s)' % (x[1], x[4], x[3], x[5]))
    other = [x for x in maps if x not in amb]
    w('other cue remaps: %d  %s' % (len(other), ' '.join('%#05x:%02x->%02x' % (x[1], x[2], x[3]) for x in other)))
    drops = [x for x in log if x[0] == 'cue_drop']
    w('PS2 cues dropped (PC has no counterpart): %d  %s' %
      (len(drops), ' '.join('%#05x:%02x@%d' % (x[1], x[2], x[3]) for x in drops)))
    ins = [x for x in log if x[0] == 'cue_insert']
    w('PC-only cues inserted (slot majority): %d  %s' %
      (len(ins), ' '.join('%#05x:%02x@%d' % (x[1], x[2], x[3]) for x in ins)))
    ex = [x for x in log if x[0] == 'cue_exact']
    w('records whose cue block came from an identical (slot, PS2 cues) training pair: %d' % len(ex))
    cl = [x[1] for x in log if x[0] == 'clone_cues']
    w('cue blocks adopted from the PC clone file (same action outside the cues): %d  %s' %
      (len(cl), ' '.join('%#x' % r for r in cl)))
    tc = [x for x in log if x[0] == 'trait_carried']
    w('model trait cues carried from the PC clone file: %s' %
      (' '.join('%#x:%s' % (x[1], ','.join('%02x@%d' % t for t in x[2])) for x in tc) or 'none'))
    ts = [x for x in log if x[0] == 'trait_stripped']
    w('other characters\' trait cues stripped from exact-match blocks: %d' % len(ts))
    rc = [x[1] for x in log if x[0] == 'restored_clone']
    w('cleared records restored from the PC clone file: %d  %s' % (len(rc), ' '.join('%#x' % r for r in rc)))
    rest = sorted({x[1] for x in log if x[0] in ('restored', 'restored_clone')})
    w('records restored (PS2 cleared them): %d  %s' % (len(rest), ' '.join('%#x' % r for r in rest)))
    for r in (0x3C, 0x3D, 0x3E, 0x3F):
        n = ps2.extra.get((2, r)) and frames_6sec(k, r)
        cf = [f for _, f in live(cues(o0[r]))]
        if cf and n and max(cf) > n:
            w('  WARNING slot %#x: cue frame %d beyond the PS2 animation length %d' % (r, max(cf), n))
        elif cf:
            w('  slot %#x: cues %s, PS2 animation %s frames' %
              (r, ' '.join('%02x@%d' % t for t in live(cues(o0[r]))), n))
    nosrc = []
    for r in rest:
        a = u32(o0[r], 8)
        if a != SENT and a not in ps2.body and not (0x1D <= a <= 0x24 or a in (0x12E, 0x133)):
            nosrc.append('%#x->anim %d' % (r, a))
    w('  ...of which reference an animation slot with no PS2 source: %s' % (' '.join(nosrc) or 'none'))
    clr = [x[1] for x in log if x[0] == 'cleared']
    w('records cleared because PC clears them for most characters: %s' % (' '.join('%#x' % r for r in clr) or 'none'))
    fa = [x for x in log if x[0] == 's1_fromA']
    w('sec1 bytes taken from set A instead of B: %s' %
      (' '.join('%#05x+%02X:%02x->%02x' % x[1:] for x in fa) or 'none'))
    an = [x for x in log if x[0] == 'anim_restored']
    w('animation slot restored where PS2 had 0x1FF: %s' % (' '.join('%#x' % x[1] for x in an) or 'none'))
    ev = [x for x in log if x[0] in ('event_guess', 'event_A')]
    w('sec1 attack-voice events restored (slot, type, frame guessed): %d' % len(ev))
    for x in ev:
        w('    %#05x %s' % (x[1], ('type %d frame %d' % (x[2], x[3])) if x[0] == 'event_guess' else 'from set A'))
    s1m = [x for x in log if x[0] in ('s1_id_map', 'bullet_csv')]
    w('sec1 bullet ids (+0x28/+0x2B) remapped: %s' %
      (' '.join('%#05x+%02X:%d->%d' % (x[1], x[2], x[3], x[4]) for x in s1m) or 'none'))
    bk = Counter(x[3] for x in log if x[0] == 'bullet_keep')
    w('sec1 bullet ids kept (same PC row; must exist in the ported BulletData): %s' %
      (' '.join('%d x%d' % kv for kv in sorted(bk.items())) or 'none'))
    # weapon-object banks
    refs = {3: Counter(), 4: Counter()}
    for r in o0:
        for off, bi in ((0x14, 3), (0x18, 4)):
            v = u32(r, off)
            if v != SENT:
                refs[bi][v] += 1
    w('weapon-object refs: sec3 %d records -> %d slots, sec4 %d records -> %d slots (banks assumed: sec3 %d, sec4 %d slots)' %
      (sum(refs[3].values()), len(refs[3]), sum(refs[4].values()), len(refs[4]), len(opt_wbank(opt, ps2)[3]),
       len(opt_wbank(opt, ps2)[4])))
    if k not in FLEX_FAMILIES and (refs[3] or refs[4]):
        w('  NOTE: weapon family %d is not one of the flexible families 2/15/38 that FUN_004e2330 special-cases;'
          ' the weapon object still plays +0x14/+0x18 through vtable+0x98 for any family.' % k)
    if k == 40:
        hit = [r for r in SET40_SLOTS if not empty(o0[r])]
        w('set-40 hard-code (FUN_0051f9e0 cmp al,0x28 at VA 0x51F9F4): overrides hit parameters of slots '
          '0x140-0x14D, 0x160, 0x162, 0x185-0x190 for sets 7/40; Yue Ying defines %d of them: %s' %
          (len(hit), ' '.join('%#x' % r for r in hit)))
        w('  and FUN_0051e240 (cmp eax,0x28 at VA 0x51E2AC) gives weapon family 40 variant 2 the set-7 bonus.')
        w('  Both checks are KEPT (her PS2 normals fire bullets; docs/re/weapons_hits_effects.md).'
          ' Her PS2 weapon animations go in sec3; the PC sec4 (bow) bank is dropped, so every +0x18 is 0x1FF.')
    # PC clone comparison: per-character cues the PC gives this model
    pcc = recs(pc_sections(k)[0])
    cid = Counter()
    for r in pcc:
        if not empty(r):
            cid.update(i for i, _ in live(cues(r)))
    miss = sorted(i for i in cid if i not in outids)
    w('cue ids in the PC clone file but not in the output: %s' %
      (', '.join('%#04x x%d' % (i, cid[i]) for i in miss) or 'none'))
    return '\n'.join(L)


def frames_6sec(k, slot):
    from dw6tables import ps2_sections
    base, j = (270, slot - 60) if slot < 62 else (312, slot - 62)
    sec = ps2_sections(base + k)[j]
    return u32(sec, 8) if len(sec) >= 12 else None


def opt_wbank(opt, ps2):
    if not opt.weapon_anims:
        return {3: set(), 4: set()}
    return opt.wbank if opt.wbank is not None else ps2.wbank


def port(ks, opt_kw=None):
    os.makedirs(OUT_DIR, exist_ok=True)
    model = Model(TRAIN_POOL)
    reports = []
    for k in ks:
        kw = dict(opt_kw or {})
        kw.setdefault('weight', clone_weight(k))
        kw.setdefault('clone', recs(pc_sections(k)[0]))
        kw.setdefault('bullets', load_bullet_remap())
        opt = Options(**kw)
        s0, s1, log = convert(k, model, opt, [])
        path = os.path.join(OUT_DIR, '%02d_sec01.bin' % k)
        with open(path, 'wb') as f:
            f.write(s0 + s1)
        rep = port_report(k, model, s0, s1, log, opt)
        # stand-in weapon models: weapon-object animation refs off (+0x14/+0x18 = 0x1FF)
        kw2 = dict(kw, weapon_anims=False)   # identical to s0 when --standin-weapons was given
        t0, t1, _ = convert(k, model, Options(**kw2), [])
        path2 = os.path.join(OUT_DIR, '%02d_sec01_standin.bin' % k)
        with open(path2, 'wb') as f:
            f.write(t0 + t1)
        nd = sum(1 for a, b in zip(recs(s0), recs(t0)) if a != b)
        rep += ('\n--standin-weapons variant: %s (%d sec0 records differ, only +0x14/+0x18; sec1 identical: %s)'
                % (os.path.basename(path2), nd, t1 == s1))
        reports.append(rep)
        print('wrote', path, path2, NAMES.get(k, ''))
    with open(os.path.join(OUT_DIR, 'port_report.txt'), 'w') as f:
        f.write('\n\n'.join(reports) + '\n')
    print('\n\n'.join(reports))


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    flags = {a for a in rest if a.startswith('--')}
    args = [a for a in rest if not a.startswith('--')]
    if cmd == 'validate':
        verbose = '--verbose' in flags
        kw = {'use_pc_banks': '--ps2-banks' not in flags, 'weight_oracle': '--weight-oracle' in flags}
        for a in rest:
            if a.startswith('--order='):
                kw['order'] = a.split('=')[1]
        ks = [int(a) for a in args] or list(range(17))
        validate(ks, verbose, **kw)
        if not args:
            print('\n--- non-target clones and set 47 (family excluded) ---')
            validate([k for k in TRAIN_POOL if k > 16], verbose, **kw)
    elif cmd == 'port':
        ks = [int(a) for a in args] or list(TARGETS)
        kw = {'events': '--no-events' not in flags}
        if '--standin-weapons' in flags:
            kw['weapon_anims'] = False
        port(ks, kw)
    elif cmd == 'convert':
        k, out = int(args[0]), args[1]
        kw = {'events': '--no-events' not in flags,
              'weapon_anims': not ({'--no-weapon-anims', '--standin-weapons'} & flags)}
        if k in TARGETS:
            kw['clone'] = recs(pc_sections(k)[0])
            kw['weight'] = clone_weight(k)
            kw['bullets'] = load_bullet_remap()
        for a in rest:
            if a.startswith('--bullets='):
                kw['bullets'] = load_bullet_remap(a.split('=', 1)[1])
            if a.startswith('--weight='):
                kw['weight'] = int(a.split('=')[1], 16)
        pool = [x for x in TRAIN_POOL if x not in family_of(k)] if '--loo' in flags else TRAIN_POOL
        model = Model(pool)
        if '--pc-banks' in flags:
            P = pc_sections(k)
            kw['wbank'] = {3: bank_slots(P[3]), 4: bank_slots(P[4])}
        s0, s1, log = convert(k, model, Options(**kw))
        with open(out, 'wb') as f:
            f.write(s0 + s1)
        print('wrote', out)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
