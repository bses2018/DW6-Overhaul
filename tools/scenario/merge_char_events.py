"""Merge the PS2's new-character content into a PC scenario that both versions share.

    python -I merge_char_events.py survey [N ...] [--verbose]   report for shared scenarios (default 0-44)
    python -I merge_char_events.py merge N [--out FILE] [--voice port|verified|keep|strip]
                                   [--chars 22,20,...] [--verbose]
          default output: extracted/port/scenario/merge_NN.bin

Base = the PC file, unchanged except for what is added.  From the PS2 file of the same id it
takes only content gated on a new Musou character (condition 50 on ids 20/22/23/27/30/40,
docs/re/scenario_char_variants.md), plus what that content needs:

  * new events: PS2 events with no PC counterpart that contain a character gate.  Appended
    after the PC events (PC event ids stay stable); event references remapped.
  * patches to PC events matched by alignment:
      - extra condA/condB children that contain a character gate or test a new event;
      - an else-branch: PC condB empty and actB empty, PS2 condB gated -> PS2 condB + actB;
      - actions the PS2 inserts that address a new slot (see below).
  * slots: PS2 sec 1 slots are mapped to PC slots first (same index and lead officer, same
    index and position, then a unique free PC slot with the same position, then the same lead
    officer; owner must agree), because the PS2 renumbered slots in 0, 10, 16 and 29.  All PS2
    slot arguments are rewritten through the map.  A hidden PS2 slot (dword 6 = 1) with no
    match is a new slot: copied into an empty PC record (unit remap) if merged content uses it.
    Visible records are never copied; content using an unmatched slot is MANUAL.
  * strings: sec 6/8 entries referenced by the merged content, matched to PC by text or
    appended (voice policy as ps2_to_pc.py); sec 7/9 bits set for them.
Everything else that differs (PS2 balance edits, ungated PS2 events, removed PC actions) is
reported and left as on PC.  PS2-only opcodes are converted with the ps2_to_pc.py policy.

Event ids are referenced by condition 0 [0, neg, event, done] and by action 150 [150, event]
(re-arm: FUN_0053dd70 queues the id, FUN_005419e0 clears its done bit and re-queues it).

Self-checks (merge): PC-table parse and byte-exact rebuild; per-priority-band event counts
(<= 128 each, see below); event refs, string refs and mask
bits; string length; PC equivalence: with every new-character gate evaluated as "not that
character", each merged event behaves as the PC event and each new event is dead; and PS2
fidelity: with the gate of each merged character true for player 1, every new or patched
event selects the same branch and actions as its PS2 event (differences are warnings).
Queue capacity: FUN_0049c380 called with EAX = 0x80 at 0x5466E5/0x546702/0x54671C sets the
+0x10 field of each queue header, which FUN_00541d60 compares with the count.
"""
import sys as _sys
_sys.dont_write_bytecode = True  # keep other tool folders free of __pycache__
import argparse
import collections
import copy
import difflib
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scnfmt as F  # noqa: E402
import ps2map as M  # noqa: E402
import ps2_to_pc as P  # noqa: E402

NEW_CHARS = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
ROW_CHAR = {17: 22, 18: 20, 19: 27, 20: 23, 21: 30, 22: 40}
PS2_MUSOU = 0x2AFD10            # ELF file offset, u8[23][6]
BAD_SLOT = 1000                 # marker: PS2 slot with no PC counterpart
KO_STEPS = 16                   # PS2 630/340 stand-in: officer-KO counts 0..15 at the 630 event
LADDER_FAN = 8                  # max alternatives per OR in the 340 stand-in (shipped PC max: 15 children)
QUEUE_CAP = 128                 # per band: prio >= 7000, 6000..6999, < 6000 (FUN_00546990)
OUT_DIR = os.path.join(M.ROOT, 'extracted', 'port', 'scenario')

# Argument positions holding a scenario slot (sec 1 record index; 36 = "any/player").
# From the argument ranges over all 50 PC files (always 0..36) and the handlers seen.
SLOT_ARGS = {('A', op): [1] for op in (10, 30, 200, 210, 220, 230, 240, 250, 260, 270, 280, 300,
                                       410, 430, 440, 450, 480, 490, 550, 560, 600)}
# Read in code: 430 (FUN_0053e1c0), 440 (FUN_0053e250), 450 (inline) and 490 (FUN_0053ec90) index
# the per-slot table at +0x33C34 with stride 0x84 by argument 1; 480 indexes the 0xF8-stride
# officer table, as condition 190 does.  The rest is inferred from argument ranges and from the
# aligned PC/PS2 pairs of the files whose slots were renumbered (0, 10, 16, 29).
SLOT_ARGS[('A', 220)] = [1, 5]                  # 220 = unit order: slot, ..., target slot (36 = player)
SLOT_ARGS.update({('C', 80): [2], ('C', 90): [2], ('C', 100): [2, 3], ('C', 110): [2],
                  ('C', 130): [2], ('C', 190): [2, 3], ('C', 300): [2], ('C', 10001): [2, 3]})
# C190 [190, neg, killer slot (36 = a human player), victim slot]: FUN_0053bbe0
FLAG_OPS = {('A', 140): 1, ('C', 30): 2}        # 32 battle flags at +0x1980
VAR_OPS = {('A', 120): 1, ('C', 120): 2}        # script variables

# Per-scenario decisions (docs/re/scenario_char_variants.md section 2.6).  Keys:
#   slots   {PS2 slot: PC slot}      fixed before the matching rules
#   unpair  [PS2 event]              never paired with a PC event
#   pairs   {PS2 event: PC event}    forced pair (replaces the alignment's)
#   anchors {PS2 event: PC event}    PS2 event refs resolve to this PC event; nothing is patched
#   decide  {PS2 event: reason}      gated content deliberately left as on PC (listed, not MANUAL)
#   patch   {PC event: fn(merge, i)} hand patch, after the automatic ones
L = lambda *w: F.Cond(w[0], list(w))  # noqa: E731  (a condition leaf, for the hand patches)
OVERRIDES = {
    16: {
        # PS2 25 Cao Zhang (185,515) has no PC twin; PC 22 Zhu Ling (185,495, same owner, unused) is
        # the officer next to Han Hao that Ling Tong's event 32 waits for
        'slots': {25: 22},
        # "I cannot concentrate on this prayer..." (03288); the fire ships, "Huang Gai has resumed
        # moving toward the fire ships!" (same branches on Zhuge Liang being played)
        'anchors': {54: 98, 64: 122},
        # Zhuge Liang withdraws (03297, "Zhuge Liang has withdrawn!"); PS2 69 gives Yue Ying an
        # else-branch where he stays and fights beside her (03780/03781)
        'pairs': {69: 117},
        'decide': {
            48: 'reproduced by the PC 76 hand patch (Yue Ying reaching the altar springs the ambush)',
            55: 'reproduced by the PC 99 hand patch (no "Anyone who is free, go to the altar" for Yue Ying)',
            71: "kept PC: PS2 Huang Gai stop/go loop (excluded for Ling Tong, whose event 68 orders "
                "Huang Gai instead); the PC loop is PC 124/125",
        },
        'patch': {
            # PC 118 [240,5] removes Zhuge Liang once 117 is done; on PS2 the withdrawal ([410,5]) is
            # in the not-Yue-Ying branch only
            118: lambda m, i: m.hand_child(i, [50, 1, 40, 0], 'PS2 69: Zhuge Liang stays for Yue Ying'),
            99: lambda m, i: m.hand_child(i, [50, 1, 40, 0], 'PS2 55 [50,1,40,0]'),
            # PS2 48 trigger alternative AND([50,0,40,0], OR(player near the altar)), with PC 76's
            # own context: Zhuge Liang not played (PC 4 = PS2 3) and the prayer started (PC 77 = PS2 43)
            76: lambda m, i: m.hand_or(i, [L(0, 0, 4, 0), L(0, 0, 77, 1), m.ps_child(48, (2, 2))],
                                       'PS2 48: Yue Ying reaching the altar springs the ambush'),
        },
    },
    29: {
        # PS2 4 Lu Meng (hidden) is PC 7 Lu Meng; PS2 12 Ding Feng is PC 12 Pan Zhang re-cast (both
        # hidden Wu reinforcements spawned with Lu Xun/Zhu Ran: PS2 61-62, PC 89-91).  Rule 3
        # (same position) would give PS2 4 -> PC 12.  PS2 27 (Wu Lan, a visible generic Shu
        # officer with no PC twin) is only used by Taishi Ci's content (start event 8 hides it and
        # makes it Huang Zhong, event 81 brings it back with Zhang Fei): PC 26 (Chen Zhen, the
        # nearest unused visible Shu slot, 305,395 vs 225,445) plays that part.
        'slots': {4: 7, 12: 12, 27: 26},
        # flood (same actions [60,186] [570,0] [70,21] [420,0]); Wu reinforcements arrive (PC 89 is
        # the variant for every player who is not Lu Xun)
        'anchors': {32: 78, 61: 89},
        # same lines: "Our allies have arrived!" (03469), "An unknown force is approaching!" (03127),
        # "Sorry I'm late!" (03349)
        'pairs': {67: 97, 60: 88, 81: 95, 70: 93},
        'unpair': [14],
        'drop_unmapped': [81],      # orders to PS2 25/26 (Guan Suo, Chen Dao; no PC slot) in both branches
        'decide': {
            14: "kept PC: Gan Ning's PS2 route (points 56,41 / 39,12 for Ling Tong) belongs to the PS2 "
                "AI script; PC events 15/21/28 order Gan Ning on PC",
            15: 'kept PC: second leg of the PS2 Gan Ning route of event 14 (Ling Tong)',
            21: 'kept PC: PS2-only "Allied Forces are on the move" message; Ling Tong only loses a camera cut',
            62: 'reproduced by the PC 91 hand patch (Lu Meng is not spawned again for Ling Tong)',
            64: 'kept PC: 2-player spawn of player 2 as Lu Xun/Lu Meng (PS2 script); PC 90/92 do this on PC',
            66: 'reproduced by the PC 91 hand patch (no Lu Meng arrival line for Ling Tong)',
            67: 'applied as on PS2 (Cao Pi, and Ling Tong while Lu Meng is down, skip the whole event); '
                'the PS2 also changed [310,0,20,1] to [310,0,20,0] for everyone, so with Lu Meng up Ling '
                'Tong gets the PC action',
        },
        'patch': {91: lambda m, i: m.hand_else(
            i, [50, 1, 27, 0], lambda a: 7 not in m._slots_of_action(a) and not (a[0] == 0 and a[1] == 10),
            'Ling Tong: Lu Meng is with the player from the start (PS2 11 [450,7,0]); PS2 62/66 skip his spawn and line')},
    },
}


def musou_rows():
    E = open(M.PS2_ELF, 'rb').read()
    return {ROW_CHAR[r]: list(E[PS2_MUSOU + 6 * r:PS2_MUSOU + 6 * r + 6]) for r in ROW_CHAR}


def _norm(b):
    return re.sub(rb'\s+', b' ', re.sub(rb'@\d{5}$', b'', b)).strip()


def readable(b):
    s = b.decode('latin1')
    s = re.sub('\x1bC(.)', lambda m: '<C%s>' % m.group(1), s)
    return s.replace('\x1bR', '<R>').replace('\n', '|')


def is_gate(w, chars):
    return w[0] == 50 and w[2] in chars


def leaves(c):
    return list(F.walk_conds(c))


def has_gate(c, chars):
    return any(is_gate(l.w, chars) for l in leaves(c))


EV_ACT_ARGS = {150: 1}    # action 150 [150, event]: re-arm event (FUN_0053dd70 -> ring at +0x1A24, FUN_005419e0)


def evrefs(e):
    """All event ids an event refers to: condition 0 targets and action 150 arguments."""
    return refs(e.condA) + refs(e.condB) + [a[EV_ACT_ARGS[a[0]]] for a in e.actA + e.actB if a[0] in EV_ACT_ARGS]


def refs(c):
    return [l.w[2] for l in leaves(c) if l.op == 0]


class Side:
    def __init__(self, plat, n):
        raw = F.load_pc(n) if plat == 'pc' else F.load_ps2(n)
        self.S = list(F.split(raw))
        self.ev = F.parse_events(self.S[5], ps2=(plat == 'ps2'))
        self.m = F.parse_strtab(self.S[6])
        self.d = F.parse_strtab(self.S[8])


# ------------------------------------------------------------------ normalised keys
def ckey(c, refmap=None):
    if c.kids is None:
        w = list(c.w)
        if w[0] == 0:
            w[2] = 'E' if refmap is None else refmap(w[2])
        return tuple(w)
    return (c.op, c.w[1], tuple(ckey(k, refmap) for k in c.kids))


def akey(a, m, d, refmap=None):
    a = list(a)
    if a[0] in EV_ACT_ARGS:
        p = EV_ACT_ARGS[a[0]]
        a[p] = 'E' if refmap is None else refmap(a[p])
    if a[0] == 0 and 0 <= a[1] < len(m):
        a[1] = _norm(m[a[1]])
    if a[0] == 10 and 0 <= a[2] < len(d):
        a[2] = _norm(d[a[2]])
    if a[0] == 20 and 0 <= a[5] < len(d):
        a[5] = _norm(d[a[5]])
    return tuple(a)


def ekey(e, m, d, refmap=None):
    return (e.prio, ckey(e.condA, refmap), ckey(e.condB, refmap),
            tuple(akey(a, m, d, refmap) for a in e.actA), tuple(akey(a, m, d, refmap) for a in e.actB))


# ------------------------------------------------------------------ alignment
def align(pc, ps):
    """PS2 index -> PC index.  Exact keys first (difflib), then similarity inside replace blocks."""
    a = [repr(ekey(e, pc.m, pc.d)) for e in pc.ev]
    b = [repr(ekey(e, ps.m, ps.d)) for e in ps.ev]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    pairs = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                pairs[j1 + k] = i1 + k
        elif tag == 'replace':
            cand = []
            for i in range(i1, i2):
                for j in range(j1, j2):
                    r = difflib.SequenceMatcher(None, a[i], b[j], autojunk=False).ratio()
                    if r >= 0.6:
                        cand.append((r, i, j))
            cand.sort(reverse=True)
            got = []
            for r, i, j in cand:
                if j in pairs or i in pairs.values():
                    continue
                if any((i - i0) * (j - j0) <= 0 for i0, j0 in got):   # keep order
                    continue
                pairs[j] = i
                got.append((i, j))
    return pairs


# ------------------------------------------------------------------ reduction (PC equivalence)
def reduce_c(c, val):
    """Partially evaluate: val(leaf) -> True/False/None.  Returns True/False or a key tuple."""
    if c.kids is None:
        v = val(c.w)
        if v is None:
            return ('L', tuple(c.w))
        return (not v) if c.w[1] else v
    kids = [reduce_c(k, val) for k in c.kids]
    if c.op == F.GROUP_AND:
        if any(k is False for k in kids):
            r = False
        else:
            kids = [k for k in kids if k is not True]
            r = True if not kids else (kids[0] if len(kids) == 1 else ('AND', tuple(kids)))
    else:
        if any(k is True for k in kids):
            r = True
        else:
            kids = [k for k in kids if k is not False]
            r = False if not kids else (kids[0] if len(kids) == 1 else ('OR', tuple(kids)))
    if c.w[1]:
        if r is True or r is False:
            return not r
        return ('NOT', r)
    return r


def val_as(c, decide_all=True):
    """Leaf values with character c as player 1.  Gates on the six new characters are decided
    (who=1/2 assume player 2 is not one of them: fidelity is checked for player 1); with
    decide_all, every who=0 gate is decided too.  Condition 40 is constant true (FUN_0053ce60
    case 0x28 calls 0x53BAF0, which stores 3), so the OR([40,0], ...) of PC 29 event 9 compares equal."""
    def val(w):
        if w[0] == 40:
            return True
        if w[0] == 50:
            if w[2] in NEW_CHARS:
                return w[2] == c and w[3] in (0, 2)
            if w[3] == 0 and decide_all:
                return False
        return None
    return val


def gates_false(w):
    return False if (w[0] == 50 and w[2] in NEW_CHARS) else None


def wild(k):
    """A reduce_c key with event ids replaced by 'E' (for comparing across the two id spaces)."""
    if isinstance(k, tuple):
        if len(k) == 2 and k[0] == 'L' and k[1] and k[1][0] == 0:
            w = list(k[1])
            w[2] = 'E'
            return ('L', tuple(w))
        return tuple(wild(x) for x in k)
    return k


# ------------------------------------------------------------------ the analysis
class Merge:
    def __init__(self, n, chars=None, voice='port'):
        self.n, self.voice = n, voice
        self.chars = set(chars or NEW_CHARS)
        self.rep = P.Report()
        self.notes = []          # applied items
        self.manual = []         # gated PS2 content that was not applied (needs a hand port)
        self.decided = []        # gated PS2 differences left as on PC, with the reason (no fidelity loss)
        self.ignored = []        # ungated PS2 differences, left as on PC
        self.ov = OVERRIDES.get(n, {})
        self.pc, self.ps = Side('pc', n), Side('ps2', n)
        self.ps2_ops, self.ko_expanded = {}, []
        for k, e in enumerate(self.ps.ev):
            ops = {('A', a[0]) for a in e.actA + e.actB if a[0] in F.PS2_ACT_SIZE}
            ops |= {('C', l.op) for l in leaves(e.condA) + leaves(e.condB) if l.op in F.PS2_COND_SIZE}
            self.ps2_ops[k] = ops
        self._convert_ps2()
        self._build_slotmap()
        self._remap_ps2_slots()
        self.dropped = []
        for j in self.ov.get('drop_unmapped', ()):
            e = self.ps.ev[j]
            for nm in ('actA', 'actB'):
                keep = [a for a in getattr(e, nm) if not self._bad_slots((), [a])]
                self.dropped += ['ps2 %d %s: %s' % (j, nm, a) for a in getattr(e, nm) if self._bad_slots((), [a])]
                setattr(e, nm, keep)
        self.pairs = align(self.pc, self.ps)
        self._unpair_char_only()
        for j in self.ov.get('unpair', ()):
            self.pairs.pop(j, None)
        for j, i in self.ov.get('pairs', {}).items():
            for jj in [jj for jj, ii in self.pairs.items() if ii == i]:
                del self.pairs[jj]
            self.pairs[j] = i
        self.anchors = {j: i for j, i in self.ov.get('anchors', {}).items() if j not in self.pairs}
        self.inv = {i: j for j, i in self.pairs.items()}
        self._check_pairs()
        self._classify()

    # PS2 -> PC ids/opcodes (ps2_to_pc policy)
    def _convert_ps2(self):
        rep = P.Report()
        n6, n8 = len(self.ps.m), len(self.ps.d)
        self._ko_ladder()
        for e in self.ps.ev:
            e.condA = P.conv_cond(e.condA, e.id, rep, False)
            e.condB = P.conv_cond(e.condB, e.id, rep, False)
            e.actA = P.conv_actions(e.actA, e.id, rep, False, n6, n8)
            e.actB = P.conv_actions(e.actB, e.id, rep, False, n6, n8)

    def _ko_ladder(self):
        """PS2 action 630 [630, var, who] stores player `who`'s officer-KO count (player record
        +0xAC; 2 = both players) in script variable `var` (handler 0x2C31B4 -> 0x2BBE00).
        Condition 340 [340, neg, who, var, N, mode] compares count - var[var] with N (0x2C7A00,
        compare 0x2CDB50: mode 0 <, 1 <=, 2 ==, 3 >=, 4 >).  The PC has no op that copies the count
        into a variable, but condition 310 [310, neg, N, mode] (FUN_0053BD10) compares the same
        +0xAC field, summed over the players in the battle, with a constant, with the same modes.
        Stand-in, exact in a 1-player battle while the count at the 630 event is below KO_STEPS:
        KO_STEPS helper events H_k (trigger: the 630 event has run, count == k, latch not run) and
        one latch event (trigger: the 630 event has run), all action-less, at the 630 event's
        priority and appended in that order, so exactly one H_k fires, in the pass in which the
        latch fires (the count has one value then).  "H_k done" records the count, and each 340
        leaf becomes OR_k AND(H_k done, [310, 0, k + N, mode]) (split into ORs of LADDER_FAN so no
        group is wider than shipped PC files): count - k <op> N is count <op> k + N for every
        mode.  Player 1 alone (who 0) is exact only in a 1-player battle; who 2 (both) is exact."""
        sets = {}                        # var -> (event, who)
        for e in self.ps.ev:
            for a in e.actA + e.actB:
                if a[0] == 630:
                    sets.setdefault(a[1], (e.id, a[2]))
        uses = [l for e in self.ps.ev for l in leaves(e.condA) + leaves(e.condB) if l.op == 340]
        self.ladders = {}
        if not uses:
            return
        base_id = len(self.ps.ev)
        for var, (j, who) in sorted(sets.items()):
            if not any(l.w[3] == var for l in uses):
                continue
            ids = list(range(base_id, base_id + KO_STEPS))
            latch = base_id + KO_STEPS
            base_id += KO_STEPS + 1
            prio = self.ps.ev[j].prio
            for k, h in enumerate(ids + [latch]):
                e = F.Event()
                e.id, e.prio = h, prio
                kids = [F.Cond(0, [0, 0, j, 1])]
                if h != latch:
                    kids += [F.Cond(310, [310, 0, k, 2]), F.Cond(0, [0, 0, latch, 0])]
                e.condA = F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 0, 0], kids)
                e.condB = F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 0, 0], [])
                e.actA, e.actB = [], []
                self.ps.ev.append(e)
            self.ladders[var] = (j, who, ids, latch)
        for e in self.ps.ev:
            for g in (e.condA, e.condB):
                self._expand_340(g)
        self.ps2_ops.update({h: set() for _, _, ids, lt in self.ladders.values() for h in ids + [lt]})

    def _expand_340(self, c):
        if c.kids is None:
            return
        for n, k in enumerate(c.kids):
            if k.op == 340 and k.w[3] in self.ladders:
                neg, who, var, N, mode = k.w[1:6]
                j, who0, ids, _ = self.ladders[var]
                if who not in (0, 2) or who0 not in (0, 2):
                    continue                 # player 2 alone: no PC stand-in (310 sums the players)
                alts = [F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 0, 0],
                               [F.Cond(0, [0, 0, h, 1]), F.Cond(310, [310, 0, kk + N, mode])])
                        for kk, h in enumerate(ids)]
                fans = [F.Cond(F.GROUP_OR, [F.GROUP_OR, 0, 0, 0], alts[i:i + LADDER_FAN])
                        for i in range(0, len(alts), LADDER_FAN)]
                c.kids[n] = F.Cond(F.GROUP_OR, [F.GROUP_OR, neg, 0, 0], fans)
                self.ko_expanded.append((var, N, mode))
            else:
                self._expand_340(k)

    def _unpair_char_only(self):
        """A PS2 event that only runs for new characters is not the twin of a PC event that runs for
        the others (difflib pairs them on shape: PS2 16 event 28, a Ling Tong start event, against
        PC 33, a Zhuge Liang one).  Such a pair is split and the PS2 event becomes a new event,
        unless the PS2 event is the PC event restricted to the character (same trigger with the
        gate taken as true), which would duplicate it."""
        self.unpaired = []
        for j, i in sorted(self.pairs.items()):
            q, p = self.ps.ev[j], self.pc.ev[i]
            if reduce_c(q.condA, gates_false) is not False or reduce_c(p.condA, gates_false) is False:
                continue
            cs = sorted({l.w[2] for l in leaves(q.condA) if is_gate(l.w, NEW_CHARS)})
            if any(wild(reduce_c(q.condA, val_as(c))) == wild(reduce_c(p.condA, val_as(c))) for c in cs):
                continue
            del self.pairs[j]
            self.unpaired.append((j, i))

    def _check_pairs(self):
        """A matched pair must test the same events (PS2 refs mapped through the alignment)."""
        self.bad_pairs = set()
        for j, i in sorted(self.pairs.items()):
            pr = evrefs(self.pc.ev[i])
            qr = [self.pairs[r] for r in evrefs(self.ps.ev[j]) if r in self.pairs]
            if any(r not in pr for r in qr) and j not in self.ov.get('pairs', {}):
                self.bad_pairs.add(j)

    def _hand_event(self, i):
        e = copy.deepcopy(self.patches.get(i, self.pc.ev[i]))
        self.patches[i] = e
        return e

    def hand_child(self, i, leaf, why):
        """Hand patch: add a condition leaf (true for the others) to PC event i's top-level AND condA."""
        e = self._hand_event(i)
        if e.condA.kids is None or e.condA.op != F.GROUP_AND or e.condA.w[1]:
            raise ValueError('hand_child: PC event %d condA is not an AND' % i)
        e.condA.kids.append(F.Cond(leaf[0], list(leaf)))
        self.notes.append('pc %d: hand patch: condA + %s (%s)' % (i, leaf, why))

    def hand_or(self, i, leaves_and, why):
        """Hand patch: add AND(leaves_and) as an alternative to PC event i's top-level OR condA."""
        e = self._hand_event(i)
        if e.condA.kids is None or e.condA.op != F.GROUP_OR or e.condA.w[1]:
            raise ValueError('hand_or: PC event %d condA is not an OR' % i)
        e.condA.kids.append(F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 0, 0], [copy.deepcopy(c) for c in leaves_and]))
        self.notes.append('pc %d: hand patch: condA OR + AND%s (%s)' % (i, [ckey(c, lambda r: r) for c in leaves_and], why))

    def ps_child(self, j, path):
        """A condition node of PS2 event j (slots and units already converted), by index path."""
        c = self.ps.ev[j].condA
        for k in path:
            c = c.kids[k]
        return self._remap_cond(copy.deepcopy(c))

    def hand_else(self, i, gate, keep, why):
        """Hand patch: PC event i gets condB = gate (true for the others) and actB = the PC actA
        actions for which keep(action) is true."""
        e = copy.deepcopy(self.patches.get(i, self.pc.ev[i]))
        if e.condB.kids != [] or e.actB:
            raise ValueError('hand_else: PC event %d already has a condB/actB' % i)
        e.condB = F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 0, 0], [F.Cond(50, list(gate))])
        e.actB = [copy.deepcopy(a) for a in e.actA if keep(a)]
        self.patches[i] = e
        self.notes.append('pc %d: hand patch: condB %s, actB = PC actA without %d actions (%s)' % (
            i, gate, len(e.actA) - len(e.actB), why))

    # ---------------------------------------------------------------- slots (sec 1 records)
    def _build_slotmap(self):
        """PS2 slot -> PC slot.  The PS2 re-orders and re-casts slots in several scenarios
        (0, 10, 16, 29), so slot arguments cannot be copied as they are.  Match by lead officer
        and owner, then by position and owner; a hidden PS2 slot with no PC counterpart becomes a
        new slot in an empty PC record.  Unmatched slots get no mapping."""
        pr = [struct.unpack_from('<32i', self.pc.S[1], r * 128) for r in range(36)]
        qr = [struct.unpack_from('<32i', self.ps.S[1], r * 128) for r in range(36)]
        filled = lambda w: any(w[p] != -1 for p in M.SEC1_UNIT_DWORDS)  # noqa: E731
        # PC records hold PC unit ids; only the PS2 lead goes through the PS2 -> PC unit map
        lead_pc = lambda w: w[12] if w[12] >= 0 else None                 # noqa: E731
        lead = lambda w: M.unit(w[12])[0] if w[12] >= 0 else None       # noqa: E731
        self.slotmap, self.slot_how, self.new_src = {0: 0, 1: 1, 36: 36}, {}, {}
        taken = {0, 1}
        for s, t in self.ov.get('slots', {}).items():
            self.slotmap[s], self.slot_how[s] = t, 'override'
            taken.add(t)
        order = [s for s in range(2, 36) if filled(qr[s])]
        rules = (
            ('same', lambda s, t: t == s and filled(pr[t]) and lead_pc(pr[t]) == lead(qr[s]) and pr[t][1] == qr[s][1]),
            ('roster', lambda s, t: t == s and filled(pr[t]) and pr[t][9:11] == qr[s][9:11] and pr[t][1] == qr[s][1]),
            ('moved', lambda s, t: filled(pr[t]) and pr[t][9:11] == qr[s][9:11] and pr[t][1] == qr[s][1]),
            ('moved', lambda s, t: filled(pr[t]) and lead_pc(pr[t]) == lead(qr[s]) and pr[t][1] == qr[s][1]),
        )
        for how, ok in rules:
            for s in order:
                if s in self.slotmap:
                    continue
                c = [t for t in range(2, 36) if t not in taken and ok(s, t)]
                if len(c) == 1:
                    self.slotmap[s], self.slot_how[s] = c[0], how
                    taken.add(c[0])
        empty = [t for t in range(2, 36) if not filled(pr[t])]
        for s in order:
            if s in self.slotmap or qr[s][6] != 1:
                continue
            c = [t for t in ([s] if s in empty else []) + empty if t not in taken]
            if c:
                self.slotmap[s], self.slot_how[s] = c[0], 'new'
                self.new_src[c[0]] = s
                taken.add(c[0])
        for s in range(2, 36):
            if s not in self.slotmap and not filled(qr[s]):
                if not filled(pr[s]) and s not in taken:
                    self.slotmap[s], self.slot_how[s] = s, 'empty'
        self.new_slots = set(self.new_src)

    def _map_slot(self, v):
        if not isinstance(v, int) or not 0 <= v <= 36:
            return v
        return self.slotmap.get(v, BAD_SLOT + v)

    def _remap_ps2_slots(self):
        for e in self.ps.ev:
            for l in leaves(e.condA) + leaves(e.condB):
                for p in SLOT_ARGS.get(('C', l.op), []):
                    if p < len(l.w):
                        l.w[p] = self._map_slot(l.w[p])
            for a in e.actA + e.actB:
                for p in SLOT_ARGS.get(('A', a[0]), []):
                    if p < len(a):
                        a[p] = self._map_slot(a[p])

    def _bad_slots(self, conds=(), acts=()):
        out = set()
        for c in conds:
            out |= {v - BAD_SLOT for v in self._slots_of_cond(c) if isinstance(v, int) and v >= BAD_SLOT}
        for a in acts:
            out |= {v - BAD_SLOT for v in self._slots_of_action(a) if isinstance(v, int) and v >= BAD_SLOT}
        return out

    # "the player is none of the new characters": every gate false; included new events never run
    def val_others(self, w):
        if w[0] == 50 and w[2] in NEW_CHARS:
            return False
        if w[0] == 0 and w[2] in self.dead:
            return w[3] == 0
        return None

    def _classify(self):
        ch = self.chars
        n_pc = len(self.pc.ev)
        known = lambda r, take: r in self.pairs or r in self.anchors or r in take  # noqa: E731
        unmatched = [j for j in range(len(self.ps.ev)) if j not in self.pairs]
        cand = [j for j in unmatched if has_gate(self.ps.ev[j].condA, ch) or has_gate(self.ps.ev[j].condB, ch)]
        # a new event is taken only if it never runs for the other characters (condA reduces to
        # false, also counting events that only follow taken ones, as PS2 36 events 41/42 follow
        # Yue Ying's 40) and every event it tests is matched or taken.  Iterate to a fixed point.
        self.dead = set()
        take = [j for j in cand if reduce_c(self.ps.ev[j].condA, gates_false) is False]
        changed = True
        while changed:
            changed = False
            ts = set(take)

            def v(w, ts=ts):
                if w[0] == 0 and w[2] in ts:
                    return w[3] == 0
                return gates_false(w)
            for j in unmatched:
                if j not in ts and reduce_c(self.ps.ev[j].condA, v) is False:
                    take.append(j)
                    changed = True
        self.chained = sorted(j for j in take if j not in cand)
        take.sort()
        for j in cand:
            if j not in take:
                self._manual_ev(j, 'gated, but its trigger is not character-only (would change the battle for others)')
        for j in list(take):
            e = self.ps.ev[j]
            bad = self._bad_slots((e.condA, e.condB), e.actA + e.actB)
            if bad:
                take.remove(j)
                self._manual_ev(j, 'uses PS2 slot(s) %s with no PC counterpart' % sorted(bad))
        changed = True
        while changed:
            changed = False
            for j in list(take):
                e = self.ps.ev[j]
                bad = [r for r in evrefs(e) if not known(r, take)]
                if bad:
                    take.remove(j)
                    self._manual_ev(j, 'tests PS2 event(s) %s that are not in the merge' % bad)
                    changed = True
        self.general = [j for j in unmatched if j not in cand and j not in take]
        self.new_ev = sorted(take)
        self.refmap = dict(self.pairs)
        self.refmap.update(self.anchors)
        for k, j in enumerate(self.new_ev):
            self.refmap[j] = n_pc + k
        self.dead = set(range(n_pc, n_pc + len(self.new_ev)))
        self.patches = {}
        for j, i in sorted(self.pairs.items()):
            self._diff_pair(j, i)
        for i, fn in self.ov.get('patch', {}).items():
            fn(self, i)

    def _manual_ev(self, j, why):
        msg = 'ps2 event %d: %s' % (j, why)
        if j in self.ov.get('decide', {}):
            self.decided.append('%s -> %s' % (msg, self.ov['decide'][j]))
        else:
            self.manual.append(msg)

    def _actor(self, a):
        """The slot an action operates on (argument 1), or None."""
        return a[1] if 1 in SLOT_ARGS.get(('A', a[0]), []) and isinstance(a[1], int) else None

    def _slots_of_action(self, a):
        return [a[p] for p in SLOT_ARGS.get(('A', a[0]), []) if p < len(a) and isinstance(a[p], int)]

    def _slots_of_cond(self, c):
        out = []
        for l in leaves(c):
            out += [l.w[p] for p in SLOT_ARGS.get(('C', l.op), []) if p < len(l.w)]
        return out

    def _ps_ref(self, r):
        return self.refmap.get(r, ('X', r))

    def _gated(self, j):
        e = self.ps.ev[j]
        return has_gate(e.condA, set(NEW_CHARS)) or has_gate(e.condB, set(NEW_CHARS))

    def _skip(self, j, i, where, why):
        """A PS2 difference not applied.  Classified when the pair is done (_flush)."""
        self._pending.append((where, why))

    # behaviour keys used to classify the differences that are not applied
    def _ak(self, a, m, d):
        a = list(a)
        for p, v in enumerate(a):
            if isinstance(v, tuple) and len(v) == 2 and v[0] in ('M', 'D'):
                a[p] = _norm((self.ps.m if v[0] == 'M' else self.ps.d)[v[1]])
        if a[0] == 0 and isinstance(a[1], int) and 0 <= a[1] < len(m):
            a[1] = _norm(m[a[1]])
        if a[0] == 10 and isinstance(a[2], int) and 0 <= a[2] < len(d):
            a[2] = _norm(d[a[2]])
        if a[0] == 20 and isinstance(a[5], int) and 0 <= a[5] < len(d):
            a[5] = _norm(d[a[5]])
        return tuple(a)

    def _eff(self, e, val, side):
        """What event e does under val: 'never' or (trigger, branch, actions); event ids as they are."""
        m, d = side.m, side.d
        ra = reduce_c(e.condA, val)
        if ra is False:
            return 'never'
        rb = reduce_c(e.condB, val)
        ka = [self._ak(a, m, d) for a in e.actA]
        kb = [self._ak(a, m, d) for a in e.actB]
        return (ra, ka if rb is True else kb if rb is False else (rb, ka, kb))

    def _ps_event(self, j):
        """PS2 event j with event ids remapped to the merge (unknown ids -> -1 - id)."""
        q = copy.deepcopy(self.ps.ev[j])
        self._remap_cond(q.condA)
        self._remap_cond(q.condB)
        q.actA = [self._remap_act(list(a)) for a in q.actA]
        q.actB = [self._remap_act(list(a)) for a in q.actB]
        return q

    def _dead_for(self, c):
        """PS2 ids of new events with c as player 1: (never run, run at once).  An event whose
        trigger is constant true for c (a start event: [40,0] and c's gate) has run before any
        later event looks at it; one whose trigger is false never runs.  Fixed point."""
        if not hasattr(self, '_dead_c'):
            self._dead_c = {}
        if c not in self._dead_c:
            dead, ran, base = set(), set(), val_as(c, False)

            def v(w):
                if w[0] == 0 and w[2] in dead | ran:
                    return (w[2] in ran) == (w[3] == 1)
                return base(w)
            changed = True
            while changed:
                changed = False
                for j in self.new_ev:
                    if j in dead or j in ran:
                        continue
                    r = reduce_c(self.ps.ev[j].condA, v)
                    if r is False or r is True:
                        (dead if r is False else ran).add(j)
                        changed = True
            self._dead_c[c] = (dead, ran)
        return self._dead_c[c]

    def _val_c(self, c, ps2_ids, decide_all=True):
        """val_as(c) that also knows which new events never ran / ran at once for c."""
        dc, rc = self._dead_for(c)
        if not ps2_ids:
            dc, rc = {self.refmap[j] for j in dc}, {self.refmap[j] for j in rc}
        base = val_as(c, decide_all)

        def val(w):
            if w[0] == 0 and w[2] in dc | rc:
                return (w[2] in rc) == (w[3] == 1)
            return base(w)
        return val

    def _delta(self, e, c, side, dead):
        """How event e treats new character c (player 1) differently from the other characters:
        per value of an undecided condB, (never for c, never for others, trigger changed, actions
        dropped, actions added).  Event ids are wildcards, strings compared as text; edits shared
        by everyone cancel out."""
        def others(w):
            if w[0] == 0 and w[2] in dead:
                return w[3] == 0
            if w[0] == 40:
                return True
            return gates_false(w)

        def branch(val, force):
            ra = reduce_c(e.condA, val)
            if ra is False:
                return False, None, collections.Counter()
            rb = reduce_c(e.condB, val)
            rb = force if rb not in (True, False) else rb
            return True, wild(ra), collections.Counter(self._akw(a, side) for a in (e.actA if rb else e.actB))
        mine = self._val_c(c, side is self.ps, False)
        out = []
        for force in (True, False):
            rc, tc, ac = branch(mine, force)
            ro, to, ao = branch(others, force)
            out.append((not rc, not ro, rc and ro and tc != to,
                        frozenset((ao - ac).items()) if rc else frozenset(),
                        frozenset((ac - ao).items()) if rc else frozenset()))
        return tuple(out)

    def _akw(self, a, side):
        k = list(self._ak(a, side.m, side.d))
        if k[0] in EV_ACT_ARGS:
            k[EV_ACT_ARGS[k[0]]] = 'E'
        return tuple(k)

    def _lost_for(self, j, merged, side=None):
        """New characters for whom the PS2 event's character-specific behaviour (its difference
        from what the others get) is not reproduced by the merged event."""
        q = self.ps.ev[j]
        qm = self._ps_event(j)
        out = []
        for c in sorted(self.chars):
            dq = self._delta(q, c, self.ps, set(self.new_ev))
            dm = self._delta(merged, c, side or self.pc, self.dead)
            if dq == dm:
                continue      # the character-specific part is reproduced (PS2-wide edits cancel out)
            em = self._eff(merged, self._val_c(c, False), side or self.pc)
            eq = self._eff(qm, self._val_c(c, False), self.pc)
            if em == eq or (em != 'never' and eq != 'never' and em[1] == eq[1] and (
                    [x[2] for x in dq] == [x[2] for x in dm] or wild(em[0]) == wild(eq[0]))):
                continue      # or it does what the PS2 event does for c (same actions; the trigger
                              # differs only where it differs for everyone: PS2 29 event 67)
            out.append(c)
        return out

    def _flush(self, j, i, merged):
        if not self._pending:
            return
        lost = self._lost_for(j, merged) if self._gated(j) else []
        for where, why in self._pending:
            msg = 'ps2 %d / pc %d %s: %s' % (j, i, where, why)
            if lost:
                if j in self.ov.get('decide', {}):
                    self.decided.append('%s -> %s' % (msg, self.ov['decide'][j]))
                else:
                    self.manual.append(msg + ' [as %s]' % ', '.join(NEW_CHARS[c] for c in lost))
            elif self._gated(j):
                self.decided.append(msg + ' -> kept as PC: no new character loses PS2 behaviour (PS2-wide edit, or not reached)')
            else:
                self.ignored.append(msg)
        self._pending = []

    def _neutral(self, c):
        """True if the PS2 child is always true for the other characters and refers only to merged events."""
        if any(r not in self.refmap for r in refs(c)) or self._bad_slots((c,)):
            return False
        return reduce_c(self._remap_cond(copy.deepcopy(c)), self.val_others) is True

    def _merge_group(self, pcg, psg, where, j, i):
        """PS2 group = PC group + extra children that are neutral for the others -> merged group."""
        if ckey(pcg, lambda r: r) == ckey(psg, self._ps_ref):
            return None, []
        # the PS2 condition reduces to the PC one for the others (for example a gate OR'ed onto a
        # PC child: PS2 19 event 32): take it whole
        if has_gate(psg, self.chars) and all(r in self.refmap for r in refs(psg)) and not self._bad_slots((psg,)):
            q = self._remap_cond(copy.deepcopy(psg))
            if reduce_c(q, self.val_others) == reduce_c(pcg, self.val_others):
                return q, ['%s = PS2 %s (reduces to the PC condition for the others)' % (where, ckey(psg, self._ps_ref))]
        if pcg.kids is None or psg.kids is None or pcg.op != F.GROUP_AND or psg.op != F.GROUP_AND or pcg.w[1] != psg.w[1]:
            self._skip(j, i, where, 'differs and is not an AND group on both sides')
            return None, []
        qk = [ckey(k, self._ps_ref) for k in psg.kids]
        pk = [ckey(k, lambda r: r) for k in pcg.kids]
        out, added, labels, p = [], [], [], 0
        for q, child in zip(qk, psg.kids):
            if p < len(pk) and pk[p] == q:
                out.append(pcg.kids[p])
                p += 1
            elif (has_gate(child, self.chars) or any(self.refmap.get(r, -1) >= len(self.pc.ev) for r in refs(child))) \
                    and self._neutral(child):
                g = self._remap_cond(copy.deepcopy(child))
                out.append(g)
                added.append(g)
                labels.append('%s + child %s' % (where, ckey(child, self._ps_ref)))
            elif has_gate(child, set(NEW_CHARS)):
                self._skip(j, i, where, 'gated child %s is not neutral for the others or outside --chars' % (q,))
            else:
                self.ignored.append('ps2 %d / pc %d %s: PS2-only child %s' % (j, i, where, q))
        if p != len(pk):
            if not added:
                self._skip(j, i, where, 'PC children are not a subsequence of the PS2 ones')
                return None, []
            # keep every PC child, add the neutral gated PS2 children at the end (PS2 27 event 25)
            self._skip(j, i, where, 'PC children are not a subsequence of the PS2 ones (PC children kept, gate added)')
            return F.Cond(pcg.op, list(pcg.w), list(pcg.kids) + added), labels
        if not labels:
            return None, []
        return F.Cond(pcg.op, list(pcg.w), out), labels

    def _apply_delta(self, pacts, pk, qacts, qk, drop, add):
        """PC action list minus `drop` (keys), plus the `add` actions of the PS2 list, each inserted
        after the action that precedes it in the PS2 list (or first)."""
        out, left = [], collections.Counter(drop)
        for a, k in zip(pacts, pk):
            if left[k]:
                left[k] -= 1
            else:
                out.append((k, copy.deepcopy(a)))
        need = collections.Counter(add)
        for n, (a, k) in enumerate(zip(qacts, qk)):
            if not need[k]:
                continue
            need[k] -= 1
            pos = 0
            if n:
                prev = qk[n - 1]
                hits = [x for x, (kk, _) in enumerate(out) if kk == prev]
                pos = hits[-1] + 1 if hits else len(out)
            out.insert(pos, (k, self._remap_act(list(a))))
        return [a for _, a in out]

    def _acts_key(self, side, acts):
        rm = (lambda r: r) if side is self.pc else self._ps_ref
        return [akey(a, side.m, side.d, rm) for a in acts]

    def _diff_pair(self, j, i):
        pe, qe = self.pc.ev[i], self.ps.ev[j]
        self._pending = []
        if ekey(pe, self.pc.m, self.pc.d, lambda r: r) == ekey(qe, self.ps.m, self.ps.d, self._ps_ref):
            return
        if j in self.bad_pairs and self._gated(j):
            self._skip(j, i, 'pair', 'alignment doubtful (event refs disagree); not patched')
            self._flush(j, i, pe)
            return
        ok = all(r in self.refmap for r in evrefs(qe)) and not self._bad_slots((qe.condA, qe.condB), qe.actA + qe.actB)
        # the PC event already runs only for new characters (their start pairs, PS2 33 event 7):
        # take the PS2 event whole
        if ok and reduce_c(pe.condA, self.val_others) is False and reduce_c(qe.condA, gates_false) is False:
            new = self._ps_event(j)
            new.id = pe.id
            self.patches[i] = new
            self.notes.append('pc %d (= ps2 %d): character-only on PC; PS2 event taken whole' % (i, j))
            return
        new = copy.deepcopy(pe)
        labels = []
        if pe.prio != qe.prio:
            self.ignored.append('ps2 %d / pc %d: priority %d -> %d' % (j, i, pe.prio, qe.prio))
        g, lab = self._merge_group(pe.condA, qe.condA, 'condA', j, i)
        if g is not None:
            new.condA, labels = g, labels + lab
        done = set()
        pa, qa, qb = self._acts_key(self.pc, pe.actA), self._acts_key(self.ps, qe.actA), self._acts_key(self.ps, qe.actB)
        news = lambda c: any(self.refmap.get(r, -1) >= len(self.pc.ev) for r in refs(c))  # noqa: E731
        ok_b = all(r in self.refmap for r in refs(qe.condB) + [a[EV_ACT_ARGS[a[0]]] for a in qe.actA + qe.actB
                                                                 if a[0] in EV_ACT_ARGS]) \
            and not self._bad_slots((qe.condB,), qe.actA + qe.actB)
        if pe.condB.kids == [] and not pe.actB and qe.condB.kids and ok_b and (has_gate(qe.condB, self.chars) or news(qe.condB)):
            rb = reduce_c(self._remap_cond(copy.deepcopy(qe.condB)), self.val_others)
            if rb is True:                        # others keep actA; new branch in actB
                new.condB = self._remap_cond(copy.deepcopy(qe.condB))
                drop = collections.Counter(qa) - collections.Counter(qb)
                add = collections.Counter(qb) - collections.Counter(qa)
                if qa != pa and not drop - collections.Counter(pa):
                    # the PS2 branch is its actA minus/plus a few actions (PS2 29 event 70 leaves out
                    # Cao Ren's line for Cao Pi; event 80 adds a marker for Taishi Ci).  The PS2 also
                    # edited actA for everyone, so apply the same difference to the PC actA instead
                    # (PC 93 keeps its message, morale and objective)
                    new.actB = self._apply_delta(pe.actA, pa, list(qe.actB), qb, drop, add)
                    labels.append('condB %s + else-branch actB = PC actA - %d + %d actions' % (
                        ckey(qe.condB, self._ps_ref), sum(drop.values()), sum(add.values())))
                else:
                    new.actB = [self._remap_act(list(a)) for a in qe.actB]
                    labels.append('condB %s + else-branch actB (%d actions)' % (ckey(qe.condB, self._ps_ref), len(qe.actB)))
                    if qa != pa:
                        self._skip(j, i, 'actA', 'PS2 changed the branch the others run; PC actA kept')
                done = {'condB', 'actA', 'actB'}
            elif rb is False:                     # others now run actB = the PC actA
                new.condB = self._remap_cond(copy.deepcopy(qe.condB))
                new.actA = [self._remap_act(list(a)) for a in qe.actA]
                new.actB = copy.deepcopy(pe.actA)
                labels.append('condB %s; actA = new branch (%d actions), actB = PC actA' % (ckey(qe.condB, self._ps_ref), len(qe.actA)))
                done = {'condB', 'actA', 'actB'}
                if qb != pa:
                    self._skip(j, i, 'actB', 'PS2 changed the branch the others run (%s); PC actA kept' % (qb,))
        if 'condB' not in done:
            g, lab = self._merge_group(pe.condB, qe.condB, 'condB', j, i)
            if g is not None:
                new.condB, labels = g, labels + lab
        for nm in ('actA', 'actB'):
            if nm in done:
                continue
            p_, q_ = self._acts_key(self.pc, getattr(pe, nm)), self._acts_key(self.ps, getattr(qe, nm))
            if p_ == q_:
                continue
            merged = list(copy.deepcopy(getattr(pe, nm)))
            ins = 0
            for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, p_, q_, autojunk=False).get_opcodes():
                if tag == 'equal':
                    continue
                if tag == 'insert':
                    for jj in range(j1, j2):
                        a = list(getattr(qe, nm)[jj])
                        sl = {self._actor(a)} - {None}
                        if sl and sl <= self.new_slots:
                            merged.insert(i1 + ins, self._remap_act(a))
                            ins += 1
                            labels.append('%s + %s (new slot)' % (nm, a))
                        else:
                            self._skip(j, i, nm, 'PS2 inserts %s' % (a,))
                else:
                    self._skip(j, i, nm, '%s PC %s -> PS2 %s' % (tag, p_[i1:i2], q_[j1:j2]))
            setattr(new, nm, merged)
        if labels:
            self.patches[i] = new
            self.notes.append('pc %d (= ps2 %d): %s' % (i, j, '; '.join(labels)))
        self._flush(j, i, new)

    # ---------------------------------------------------------------- remapping helpers
    def _remap_cond(self, c):
        for l in leaves(c):
            if l.op == 0:
                l.w[2] = self.refmap[l.w[2]] if l.w[2] in self.refmap else -1 - l.w[2]
        return c

    def _remap_act(self, a):
        if a[0] in EV_ACT_ARGS:
            p = EV_ACT_ARGS[a[0]]
            a[p] = self.refmap[a[p]] if a[p] in self.refmap else -1 - a[p]
        if a[0] == 0:
            a[1] = ('M', a[1])
        elif a[0] == 10:
            a[2] = ('D', a[2])
        elif a[0] == 20:
            a[5] = ('D', a[5])
        return a

    # ---------------------------------------------------------------- build
    def build(self):
        pc, ps = self.pc, self.ps
        evs = [self.patches.get(i, pc.ev[i]) for i in range(len(pc.ev))]
        for k, j in enumerate(self.new_ev):
            e = copy.deepcopy(ps.ev[j])
            e.id = len(pc.ev) + k
            self._remap_cond(e.condA)
            self._remap_cond(e.condB)
            e.actA = [self._remap_act(list(a)) for a in e.actA]
            e.actB = [self._remap_act(list(a)) for a in e.actB]
            evs.append(e)
            self.notes.append('new event %d = ps2 %d (prio %d)' % (e.id, j, e.prio))
            if self.ps2_ops.get(j):
                ops = sorted(self.ps2_ops[j])
                ko = [o for o in ops if o in (('A', 630), ('C', 340))] if self.ladders else []
                rest = [o for o in ops if o not in ko]
                if ko:
                    self.notes.append('new event %d = ps2 %d: %s -> officer-KO ladder (KO_STEPS helper events + latch, condition 310)' % (e.id, j, ko))
                if rest:
                    self.rep.w('new event ps2 %d uses PS2-only ops %s (ps2_to_pc policy applied)' % (j, rest))
        for i in self.patches:
            j = self.inv.get(i)
            if j is not None and self.ps2_ops.get(j):
                self.rep.w('patched pc %d (ps2 %d): PS2 event uses PS2-only ops %s' % (i, j, sorted(self.ps2_ops[j])))
        for e in evs:
            for r in evrefs(e):
                if r < 0:
                    self.rep.e('event %d refers to PS2 event %d, which is not in the merge' % (e.id, -1 - r))
        # strings: match by text, else append
        msgs, dlg = list(pc.m), list(pc.d)
        mmap, dmap = {}, {}
        pcv = P.pc_voice_lines()

        def str_ref(kind, idx):
            src, tab, mp = (ps.m, msgs, mmap) if kind == 'M' else (ps.d, dlg, dmap)
            if idx in mp:
                return mp[idx]
            s = src[idx]
            k = next((x for x, t in enumerate(tab) if _norm(t) == _norm(s)), None)
            if k is None:
                if kind == 'D':
                    s = self._voice(s, pcv)
                tab.append(s)
                k = len(tab) - 1
                self.notes.append('sec %d +[%d] %s' % (6 if kind == 'M' else 8, k, readable(s)[:110]))
            mp[idx] = k
            return k
        used_m, used_d = set(), set()
        for e in evs:
            for a in e.actA + e.actB:
                for p in range(len(a)):
                    if isinstance(a[p], tuple):
                        a[p] = str_ref(*a[p])
                if a[0] == 0:
                    used_m.add(a[1])
                if a[0] == 10:
                    used_d.add(a[2])
                if a[0] == 20:
                    used_d.add(a[5])
        secs = list(pc.S)
        secs[5] = F.build_events(evs)
        secs[6] = F.build_strtab(msgs)
        secs[8] = F.build_strtab(dlg)
        for k, n, used, base in ((7, len(msgs), used_m, len(pc.m)), (9, len(dlg), used_d, len(pc.d))):
            v = int.from_bytes(pc.S[k], 'little')
            for u in used:
                if u >= base:
                    v |= 1 << u
            if n > 128:
                self.rep.e('sec %d: %d entries > 128 mask bits' % (k - 1, n))
            secs[k] = (v & ((1 << 128) - 1)).to_bytes(16, 'little')
        # new slots referenced by the merged content
        need = set()
        for e in evs[len(pc.ev):] + list(self.patches.values()):
            for a in e.actA + e.actB:
                need |= set(self._slots_of_action(a))
            need |= set(self._slots_of_cond(e.condA)) | set(self._slots_of_cond(e.condB))
        b1 = bytearray(pc.S[1])
        self.copied = sorted(need & self.new_slots)
        bad = self._bad_slots([e.condA for e in evs] + [e.condB for e in evs], [a for e in evs for a in e.actA + e.actB])
        if bad:
            self.rep.e('merged content uses PS2 slots with no PC counterpart: %s' % sorted(bad))
        for r in self.copied:
            w = list(struct.unpack_from('<32i', ps.S[1], self.new_src[r] * 128))
            P.conv_units(w, M.SEC1_UNIT_DWORDS, 'sec1 record %d' % r, self.rep)
            struct.pack_into('<32i', b1, r * 128, *w)
            self.notes.append('sec 1 record %d <- PS2 record %d (lead unit %d %s, dword6 hidden=%d)' % (
                r, self.new_src[r], w[12], self._uname(w[12]), w[6]))
            if w[6] != 1:
                self.rep.w('new slot %d is not hidden (dword 6 = %d): it is on the field for every character' % (r, w[6]))
            for k, e in enumerate(pc.ev):
                used = set(sum((self._slots_of_action(a) for a in e.actA + e.actB), [])) | \
                    set(self._slots_of_cond(e.condA) + self._slots_of_cond(e.condB))
                if r in used:
                    self.rep.e('new slot %d is already used by PC event %d' % (r, k))
        secs[1] = bytes(b1)
        self.evs, self.msgs, self.dlg = evs, msgs, dlg
        self.out = F.join(secs)
        self._slot_identity(need)
        self.check()
        self.fidelity()
        return self.out

    def _uname(self, u):
        if not hasattr(Merge, '_names'):
            Merge._names = M.unittype_names()[0]
        return Merge._names[u] if 0 <= u < len(Merge._names) else '?'

    def _voice(self, s, pcv):
        out, st = P.voice_tag(s, pcv, self.voice)
        if st == 'stripped':
            m = re.search(rb'@(\d{5})$', s)
            self.rep.w('dialogue "%s..." loses PS2 voice id %05d' % (readable(s[:m.start()])[:44], int(m.group(1))))
        if len(out) > M.MES_MAX and re.search(rb'@\d{5}$', out):
            self.rep.e('dialogue "%s..." is %d bytes (> %d): its voice tag would be cut' % (
                readable(out)[:44], len(out), M.MES_MAX))
        return out

    def _slot_identity(self, need):
        back = {t: s for s, t in self.slotmap.items()}
        for r in sorted(need):
            if r >= 36 or r in self.new_slots or r in (0, 1) or r not in back:
                continue
            a = struct.unpack_from('<32i', self.pc.S[1], r * 128)[12]
            b = M.unit(struct.unpack_from('<32i', self.ps.S[1], back[r] * 128)[12])[0]
            if a != b:
                self.rep.w('slot %d: PC officer %d %s, PS2 officer %s %s: check merged lines that name it' % (
                    r, a, self._uname(a), b, self._uname(b) if b is not None else '?'))

    # ---------------------------------------------------------------- self-check
    def _inert(self, acts):
        """Drop actions on copied new slots (hidden until a gated event spawns them)."""
        return [a for a in acts if self._actor(a) not in set(self.copied)]

    def _effective(self, e):
        """What event e does for the other characters: (trigger, [(branch cond, actions)])."""
        ra = reduce_c(e.condA, self.val_others)
        if ra is False:
            return ('never',)
        rb = reduce_c(e.condB, self.val_others)
        aA, aB = self._inert(e.actA), self._inert(e.actB)
        if rb is True:
            return (e.prio, ra, aA)
        if rb is False:
            return (e.prio, ra, aB)
        return (e.prio, ra, rb, aA, aB)

    def check(self):
        rep, out, n_pc = self.rep, self.out, len(self.pc.ev)
        try:
            S = F.split(out)
            ev = F.parse_events(S[5], ps2=False)
            if F.build_events(ev) != S[5] or F.join(S) != out:
                rep.e('does not rebuild byte-exact')
        except Exception as ex:  # noqa: BLE001
            rep.e('does not parse with the PC tables: %s' % ex)
            return
        if [len(S[k]) for k in (0, 1, 2, 7, 9)] != [108, 4608, 100, 16, 16]:
            rep.e('fixed section sizes differ')
        self.bands = [sum(e.prio >= 7000 for e in ev), sum(6000 <= e.prio < 7000 for e in ev), sum(e.prio < 6000 for e in ev)]
        if max(self.bands) > QUEUE_CAP:
            rep.e('priority band over the %d-event queue: %s' % (QUEUE_CAP, self.bands))
        if len(ev) > 191:
            rep.w('%d events: more than any shipped PC file (191); the 256-bit re-queue set at +0xC4 is the hard limit' % len(ev))
        m, d = F.parse_strtab(S[6]), F.parse_strtab(S[8])
        mm, dm = int.from_bytes(S[7], 'little'), int.from_bytes(S[9], 'little')
        if mm >> len(m) or dm >> len(d):
            rep.e('mask bits beyond the string count')
        for k, e in enumerate(ev):
            if e.id != k:
                rep.e('event %d has id %d' % (k, e.id))
            for r in evrefs(e):
                if not 0 <= r < len(ev):
                    rep.e('event %d: event ref %d out of range' % (k, r))
            for a in e.actA + e.actB:
                if a[0] == 0 and not (0 <= a[1] < len(m) and mm >> a[1] & 1):
                    rep.e('event %d: message %d out of range or mask bit clear' % (k, a[1]))
                for p in ((2,) if a[0] == 10 else (5,) if a[0] == 20 else ()):
                    if not (0 <= a[p] < len(d) and dm >> a[p] & 1):
                        rep.e('event %d: dialogue %d out of range or mask bit clear' % (k, a[p]))
        for t in m[len(self.pc.m):] + d[len(self.pc.d):]:
            if len(t) > M.MES_MAX:
                rep.w('appended string of %d bytes (> %d): %r' % (len(t), M.MES_MAX, t[:30]))
        for t in m[len(self.pc.m):]:
            if not t[:2].isdigit():
                rep.e('appended message without the 2-digit type prefix: %r' % t[:30])
        # PC equivalence for the other characters
        for k in range(n_pc, len(ev)):
            if reduce_c(ev[k].condA, self.val_others) is not False:
                rep.e('new event %d can run for the other characters' % k)
        self.equiv_bad = []
        for k in range(n_pc):
            if self._effective(ev[k]) != self._effective(self.pc.ev[k]):
                self.equiv_bad.append(k)
                rep.e('merged event %d does not behave as PC event %d for the other characters' % (k, k))
        # PC file untouched where nothing was applied
        P0 = self.pc.S
        for k in (0, 2, 3, 4, 10):
            if S[k] != P0[k]:
                rep.e('sec %d changed' % k)
        for r in range(36):
            if r not in self.copied and S[1][r * 128:r * 128 + 128] != P0[1][r * 128:r * 128 + 128]:
                rep.e('sec 1 record %d changed' % r)
        if m[:len(self.pc.m)] != self.pc.m or d[:len(self.pc.d)] != self.pc.d:
            rep.e('PC strings changed')

    def fidelity(self):
        """As each merged character (player 1), new/patched events must act as their PS2 events."""
        out = {}
        chars = sorted({l.w[2] for e in self.evs[len(self.pc.ev):] + list(self.patches.values())
                        for l in leaves(e.condA) + leaves(e.condB) if is_gate(l.w, self.chars)})
        S = F.split(self.out)
        ev, m, d = F.parse_events(S[5]), F.parse_strtab(S[6]), F.parse_strtab(S[8])
        back = {v: k for k, v in self.refmap.items()}
        touched = sorted(self.patches) + list(range(len(self.pc.ev), len(ev)))
        side = argparse.Namespace(m=m, d=d)
        self.kept = {}
        for c in chars:
            val = val_as(c)
            bad, kept = [], []
            for k in touched:
                if k < len(self.pc.ev) and k not in self.inv:
                    continue          # hand patch of a PC-only event (OVERRIDES): no PS2 twin
                j = back[k] if k >= len(self.pc.ev) else self.inv[k]
                q = copy.deepcopy(self.ps.ev[j])
                self._remap_cond(q.condA)
                self._remap_cond(q.condB)

                def eff(e, mm, dd, rm):
                    ra = reduce_c(e.condA, val)
                    if ra is False:
                        return 'never'
                    rb = reduce_c(e.condB, val)
                    ka = [akey(a, mm, dd, rm) for a in e.actA]
                    kb = [akey(a, mm, dd, rm) for a in e.actB]
                    return (e.prio, ra, ka if rb is True else kb if rb is False else (rb, ka, kb))
                if eff(ev[k], m, d, lambda r: r) != eff(q, self.ps.m, self.ps.d, self._ps_ref):
                    if c in self._lost_for(j, ev[k], side) and j not in self.ov.get('decide', {}):
                        bad.append((k, j))
                    else:
                        kept.append((k, j))     # PS2-wide edit that c shares with everyone: PC kept
            out[c] = (len(touched), bad)
            self.kept[c] = kept
            for k, j in bad:
                self.rep.w('as %s: merged event %d differs from PS2 event %d (a MANUAL item)' % (NEW_CHARS[c], k, j))
        self.fid = out
        return out

    # ---------------------------------------------------------------- report
    def summary(self, verbose=False):
        ps, pc = self.ps, self.pc
        gl = []
        for j in self.new_ev:
            gl += leaves(ps.ev[j].condA) + leaves(ps.ev[j].condB)
        for i in self.patches:
            gl += leaves(self.patches[i].condA) + leaves(self.patches[i].condB)
        gated_chars = sorted({l.w[2] for l in gl if is_gate(l.w, self.chars)})
        lines = ['scenario %d: PC %d events, PS2 %d, matched %d; new events from PS2 %s; patched PC events %s; characters %s' % (
            self.n, len(pc.ev), len(ps.ev), len(self.pairs), self.new_ev, sorted(self.patches),
            ', '.join('%d %s' % (c, NEW_CHARS[c]) for c in gated_chars) or '-')]
        lines.append('  ungated PS2-only events (left out): %s' % self.general)
        lines.append('  PC-only events: %s' % [i for i in range(len(pc.ev)) if i not in self.inv])
        moved = {s: t for s, t in self.slotmap.items() if self.slot_how.get(s) == 'moved'}
        if moved:
            lines.append('  PS2 slot -> PC slot (moved): %s' % moved)
        if self.new_slots:
            lines.append('  hidden PS2 slots with no PC counterpart -> new PC slots: %s' % {self.new_src[t]: t for t in sorted(self.new_slots)})
        unm = [s for s in range(2, 36) if s not in self.slotmap]
        if unm:
            lines.append('  PS2 slots with no PC counterpart: %s' % unm)
        if self.bad_pairs:
            lines.append('  alignment: %d pairs whose event refs disagree: %s' % (len(self.bad_pairs), sorted(self.bad_pairs)))
        if self.unpaired:
            lines.append('  unpaired (PS2 event character-only, PC event not): %s' % ', '.join('ps2 %d / pc %d' % x for x in self.unpaired))
        if self.chained:
            lines.append('  new events that only follow new events (ungated): %s' % self.chained)
        if self.anchors:
            lines.append('  anchors (PS2 event refs -> PC event, not patched): %s' % self.anchors)
        for d in self.dropped:
            lines.append('  dropped (PS2 slot with no PC counterpart, override): ' + d)
        for s in self.manual:
            lines.append('  MANUAL: ' + s)
        for s in self.decided:
            lines.append('  decided: ' + s)
        if verbose:
            for s in self.notes:
                lines.append('  apply: ' + s)
            for s in self.ignored:
                lines.append('  ignored: ' + s)
        return '\n'.join(lines)


def survey(ids, verbose=False):
    sys.stdout.reconfigure(encoding='utf-8')
    rows = musou_rows()
    users = {}
    for c, sc in rows.items():
        for s in sc:
            users.setdefault(s, []).append(NEW_CHARS[c])
    for n in ids:
        mg = Merge(n)
        try:
            mg.build()
            print(mg.summary(verbose=verbose))
            print('  PS2 Musou use: %s' % (', '.join(users.get(n, [])) or '-'))
            print('  merge: %d events (bands >=7000/6000s/<6000: %s), %d msgs, %d dialogue, %d errors, %d warnings, %d manual, %d decided' % (
                len(mg.evs), mg.bands, len(mg.msgs), len(mg.dlg), len(mg.rep.err), len(mg.rep.warn), len(mg.manual), len(mg.decided)))
            for c, (nt, bad) in sorted(mg.fid.items()):
                print('  as %s: %d new/patched events, %d differ from PS2 %s; PS2-wide edits kept as PC %s' % (
                    NEW_CHARS[c], nt, len(bad), bad, mg.kept.get(c, [])))
            for s in mg.rep.err:
                print('  ERROR: ' + s)
            if verbose:
                for s in mg.rep.warn:
                    print('  warn: ' + s)
        except Exception as ex:  # noqa: BLE001
            print('  merge failed: %r' % ex)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cmd', choices=('survey', 'merge'))
    ap.add_argument('ids', nargs='*', type=int)
    ap.add_argument('--out')
    ap.add_argument('--voice', choices=('port', 'verified', 'keep', 'strip'), default='port')
    ap.add_argument('--chars', help='comma list of character ids (default: all six)')
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    chars = [int(x) for x in a.chars.split(',')] if a.chars else None
    if a.cmd == 'survey':
        survey(a.ids or list(range(45)), a.verbose)
        return 0
    if len(a.ids) != 1:
        ap.error('merge takes one scenario id')
    n = a.ids[0]
    mg = Merge(n, chars, a.voice)
    data = mg.build()
    print(mg.summary(verbose=True))
    print('events %d (bands %s), messages %d, dialogue %d' % (len(mg.evs), mg.bands, len(mg.msgs), len(mg.dlg)))
    for c, (nt, bad) in sorted(mg.fid.items()):
        print('as %s: %d new/patched events, %d differ from PS2 %s; PS2-wide edits kept as PC %s' % (
            NEW_CHARS[c], nt, len(bad), bad, mg.kept.get(c, [])))
    for s in mg.rep.warn:
        print('  warn: ' + s)
    for s in mg.rep.err:
        print('  ERROR: ' + s)
    if mg.rep.err:
        print('refused: nothing written')
        return 1
    out = a.out or os.path.join(OUT_DIR, 'merge_%02d.bin' % n)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(data)
    print('wrote %s (%d bytes)' % (out, len(data)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
