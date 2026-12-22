"""Convert a PS2 (SLUS-21774) scenario file to the PC scenario/NNsn_e.bin format.

    python -I ps2_to_pc.py PS2_ID [--slot PC_SLOT] [--out FILE] [--voice port|verified|keep|strip]
                           [--strict] [--quiet] [--maps DIR]
    python -I ps2_to_pc.py --all-seven        # 51 54 55 59 60 61 62 -> extracted/port/scenario/
    python -I ps2_to_pc.py --new-maps         # 50 52 53 56 57 58 (maps 23-27 -> PC 24-28) -> ps2_NN_as_pcMM.bin

The file holds no map id; the PC slot's map (exe 0x716A94) must equal the PS2 scenario's
map (ELF 0x2AFAD0), because base and unit coordinates are map-space.  Refuses otherwise.

What it changes (see docs/re/scenario_port.md):
  * unittype ids in sec 1 pairs, sec 2 dwords 0-1 and event args (ps2map.UNIT_ARGS): PS2 id
    >= 43 -> id-2.  PS2 41/42 (inserted placeholders) refuse.
  * sec 0 force-name ids >= 0x11 (PS2-only forces) -> nearest PC label, with a warning.
  * PS2-only event opcodes: twins rewritten (player-redirect prologue lost, warning);
    actions 630/720/740 dropped; condition 340 forced false.  --strict refuses instead.
    (620 is action 30 behind the prologue, a twin since 2026-12-21.)
  * voice tags "@NNNNN" in sec 8 (docs/re/voices.md): 'port' (default) keeps ids < 3677 and
    ids the PC uses for the same line, maps PS2 3677-4600 to PS2 id + 340 (clips in the ported
    bank, tools/audio/voice_port.py), and tags untagged lines @04016 (silent; an untagged line
    plays clip 0).  'verified' keeps a tag only if the PC uses the same id for the same line;
    'keep' keeps ids < 4016 (PC voiceidx count); 'strip' drops all PS2-only ids.  The last
    three drop ids >= 4016.
  * condition 270 (Act done) on an Act id that the PC map's S##-Act.bin lacks is false forever: it becomes
    "the event that starts the Act has fired" (fix_act_waits; Ru Xu Kou ev34), otherwise the file is refused.
  * opt-in only, not PS2 behaviour: --hebei-early-yuan-xi (PS2 52, with --out) lets He Bei's Yuan Xi arrive as soon
    as he has been sighted and Yuan Tan or Yuan Shang is down, instead of waiting out timer 5's 5:00
    (hebei_early_yuan_xi; scenario_port.md 9.6). The default build is unchanged.
  * sec 7 / sec 9 bits beyond the sec 6 / sec 8 string counts are cleared.  In all 50 PC
    files a bit is set exactly for the entries that events reference (actions 0 / 10 / 20),
    independent of voice tags, so the other bits are kept from the PS2 file.
The English text (base names, messages, dialogue, objectives) is kept as the PS2 file has it.
Output is validated with the PC opcode tables (no PS2-only opcode may survive) and rebuilt
byte-exact.
"""
import sys as _sys
_sys.dont_write_bytecode = True  # keep other tool folders free of __pycache__
import argparse
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scnfmt as F  # noqa: E402
import ps2map as M  # noqa: E402

SEVEN = {51: 8, 54: 18, 55: 19, 59: 12, 60: 38, 61: 43, 62: 3}   # default PC slot: same map and roster flag
OUT_DIR = os.path.join(M.ROOT, 'extracted', 'port', 'scenario')


class Report:
    def __init__(self):
        self.warn, self.err, self.info = [], [], []

    def w(self, s):
        self.warn.append(s)

    def e(self, s):
        self.err.append(s)


def pc_voice_lines():
    """{voice id: set(normalised text)} over the 50 PC scenarios."""
    out = {}
    for s in range(50):
        for t in F.parse_strtab(F.split(F.load_pc(s))[8]):
            m = re.search(rb'@(\d{5})$', t)
            if m:
                out.setdefault(int(m.group(1)), set()).add(_norm(t[:m.start()]))
    return out


def _norm(b):
    return re.sub(rb'\s+', b' ', b).strip()


def conv_units(words, positions, where, rep):
    for p in positions:
        if p >= len(words):
            continue
        v = words[p]
        m, prob = M.unit(v)
        if prob:
            (rep.e if m is None else rep.w)('%s: %s' % (where, prob))
        if m is not None:
            words[p] = m
            if m >= M.PC_UNIT_COUNT:
                rep.e('%s: PC unit %d >= %d (unittype.bin records)' % (where, m, M.PC_UNIT_COUNT))


MAPS_DIR = None   # --maps: read the new maps' S##-Act.bin / gimmickpac-##.bin from here (first) instead


def act_tables(ps2_map, rep):
    """(Act ids of the PC map's S##-Act.bin, {gimmick record: Act id}) or (None, None) if the files are missing.

    New maps (PS2 >= 23) use the built files in extracted/port/stage_maps/ps2_KK/ (stage_logic.py), stock maps
    the stock files; --maps DIR takes either file from DIR when it is there (e.g. a set-piece build).
    FUN_004cf560 (condition 270) is false for an Act id that is not in the table."""
    if ps2_map >= 23:
        d = os.path.join(M.ROOT, 'extracted', 'port', 'stage_maps', 'ps2_%02d' % ps2_map)
        act, gim = (os.path.join(d, f % (ps2_map + 1)) for f in ('S%02d-Act.bin', 'gimmickpac-%02d.bin'))
        if MAPS_DIR:
            alt = [os.path.join(MAPS_DIR, os.path.basename(p)) for p in (act, gim)]
            act, gim = (q if os.path.exists(q) else p for p, q in zip((act, gim), alt))
            rep.w('--maps %s: Act table %s, gimmick records %s' % (MAPS_DIR, act, gim))
    else:
        act = os.path.join(M.ROOT, 'extracted', 'pc', 'stage', 'action', 'S%02d-Act.bin' % ps2_map)
        gim = None
    if not os.path.exists(act):
        rep.w('Act table %s not found: condition 270 not checked' % act)
        return None, None
    a = open(act, 'rb').read()
    ids = {a[i] for i in range(0, len(a) - 3, 4)}
    recs = {}
    if gim and os.path.exists(gim):
        g = open(gim, 'rb').read()
        recs = {i // 43: g[i] for i in range(0, len(g), 43) if g[i] != 0xFF}
    return ids, recs


def fix_act_waits(evs, ps2_map, rep):
    """Condition 270 [270, neg, act, want] on an Act id the PC map does not have is false forever. On the new maps
    the PS2 Act table is data (stage file 1032+k part 11, docs/re/ps2_maps.md 21) but some of its Acts have no PC
    counterpart, so a scenario that waits for such an Act stalls (Ru Xu Kou, PS2 56 ev34: Act 11 = the moving ship's
    arrival, which stage_logic.ACT_TABLES[26] leaves out; Cao Cao's main force then waits until 50:00,
    docs/re/scenario_port.md 9). The wait becomes "the event that starts the Act has fired": C0(E, 1), the
    same 4 dwords, where E is the one event that performs the Act (action 380 [380, act], or action 570 of a
    gimmick record whose byte 0 is the Act id). Anything else (negated, want 0, no or several such events) refuses."""
    ids, recs = act_tables(ps2_map, rep)
    if ids is None:
        return
    starters = {}
    for e in evs:
        for a in e.actA + e.actB:
            act = a[1] if a[0] == 380 else recs.get(a[1]) if a[0] == 570 else None
            if act is not None:
                starters.setdefault(act, set()).add(e.id)
    for e in evs:
        for c in (e.condA, e.condB):
            for leaf in F.walk_conds(c):
                if leaf.op != 270 or leaf.w[2] in ids:
                    continue
                act, want = leaf.w[2], leaf.w[3]
                ev = starters.get(act, set())
                if leaf.w[1] or want != 1 or len(ev) != 1:
                    rep.e('ev %d: condition %s tests Act %d, which PC map %d lacks (always false); no rewrite '
                          '(negated %d, want %d, starting events %s)' % (e.id, leaf.w, act, ps2_map + (ps2_map >= 23),
                                                                         leaf.w[1], want, sorted(ev)))
                    continue
                (src,) = ev
                rep.w('ev %d: condition %s tests Act %d, which PC map %d lacks (always false) -> [0, 0, %d, 1] '
                      '(ev %d, which starts the Act, has fired)' % (e.id, leaf.w, act, ps2_map + (ps2_map >= 23),
                                                                    src, src))
                leaf.op = 0
                leaf.w = [0, 0, src, 1]


# He Bei (PS2 52) ev37, "Yuan Xi has arrived", without the succession battle (ev34 not fired). The PS2 data: Xu Huang
# (slot 3) defeated, timer 5 >= 5:00 (started by ev27 "Yuan Xi sighted"), or the player within 1,000 units of a living
# Yuan Tan (15) or Yuan Shang (17). Victory (ev63) needs Yuan Xi (16) defeated, so a player who has already beaten a
# son waits out the 5:00 (docs/re/scenario_port.md 9.6). ev34 needs both sons alive, so with one son down the
# succession battle can no longer happen and the window has no purpose.
HEBEI_EV37_NOSUCC = [[80, 0, 3, 2], [10, 0, 5, 5, 0, 3]]          # first two leaves of the ev34-not-fired branch
HEBEI_EARLY_XI = F.Cond(F.GROUP_AND, [F.GROUP_AND, 0, 3, 0], [     # ev23 (sons deployed) and ev27 (Yuan Xi sighted)
    F.Cond(0, [0, 0, 23, 1]), F.Cond(0, [0, 0, 27, 1]),          # fired, and Yuan Tan or Yuan Shang defeated
    F.Cond(F.GROUP_OR, [F.GROUP_OR, 0, 2, 0], [F.Cond(80, [80, 0, 15, 2]), F.Cond(80, [80, 0, 17, 2])])])


def hebei_early_yuan_xi(evs, rep):
    """Opt-in deviation from the PS2 (--hebei-early-yuan-xi): ev37's no-succession branch also fires once Yuan Xi has
    been sighted and a son is down, the same test ev37's succession branch already uses. Refuses on any other ev37."""
    e = evs[37] if len(evs) > 37 else None
    try:
        br = e.condA.kids[1]
        ok = (e.condA.op == F.GROUP_OR and len(e.condA.kids) == 2 and br.op == F.GROUP_AND
              and F.cond_words(br.kids[0]) == [0, 0, 34, 0] and br.kids[1].op == F.GROUP_OR
              and [F.cond_words(k) for k in br.kids[1].kids[:2]] == HEBEI_EV37_NOSUCC
              and [a[:2] for a in e.actA[:2]] == [[200, 16], [200, 18]])
    except (AttributeError, IndexError, TypeError):
        ok = False
    if not ok:
        rep.e('--hebei-early-yuan-xi: ev37 is not He Bei\'s "Yuan Xi has arrived" (PS2 52 only)')
        return
    br.kids[1].kids.append(HEBEI_EARLY_XI)
    rep.w('ev37: --hebei-early-yuan-xi (not PS2): no-succession branch also fires on %s' % F.cond_words(HEBEI_EARLY_XI))


def conv_cond(c, ev_id, rep, strict):
    if c.kids is not None:
        c.kids = [conv_cond(k, ev_id, rep, strict) for k in c.kids]
        return c
    op = c.op
    if op in M.COND_TWIN:
        rep.w('ev %d: condition %d -> %d (PS2 player-redirect prologue dropped)' % (ev_id, op, M.COND_TWIN[op]))
        c.w = [M.COND_TWIN[op]] + list(c.w[1:])
        c.op = M.COND_TWIN[op]
    elif op in M.COND_FALSE:
        msg = 'ev %d: condition %s unmappable (%s)' % (ev_id, c.w, M.COND_FALSE[op])
        if strict:
            rep.e(msg)
        else:
            rep.w(msg + ' -> forced false')
            return F.Cond(F.GROUP_AND, list(M.FALSE_LEAF), [])
    elif op not in F.COND_SIZE and op not in (F.GROUP_AND, F.GROUP_OR):
        rep.e('ev %d: unknown condition op %d' % (ev_id, op))
    return c


def conv_actions(acts, ev_id, rep, strict, n6, n8):
    out = []
    for a in acts:
        a = list(a)
        op = a[0]
        if op in M.ACT_TWIN:
            rep.w('ev %d: action %d -> %d (PS2 player-redirect prologue dropped) %s' % (ev_id, op, M.ACT_TWIN[op], a[1:]))
            a[0] = op = M.ACT_TWIN[op]
        elif op in M.ACT_DROP:
            msg = 'ev %d: action %s unmappable (%s)' % (ev_id, a, M.ACT_DROP[op])
            if strict:
                rep.e(msg)
            else:
                rep.w(msg + ' -> dropped')
            continue
        elif op not in F.ACT_SIZE:
            rep.e('ev %d: unknown action op %d' % (ev_id, op))
            continue
        conv_units(a, M.UNIT_ARGS.get(('A', op), []), 'ev %d action %d' % (ev_id, op), rep)
        if ('A', op) in M.MSG_ARGS and not 0 <= a[M.MSG_ARGS[('A', op)]] < n6:
            rep.e('ev %d: action %s message index out of range (%d messages)' % (ev_id, a, n6))
        if ('A', op) in M.DLG_ARGS and not 0 <= a[M.DLG_ARGS[('A', op)]] < n8:
            rep.e('ev %d: action %s dialogue index out of range (%d lines)' % (ev_id, a, n8))
        out.append(a)
    return out


VOICE_PORT_FIRST, VOICE_PORT_LAST, VOICE_PORT_SHIFT = 3677, 4600, 340  # PC 4017-4940
VOICE_SILENT = 4016  # 0.1 s silence in the ported bank; rejected (silent) by the stock bound


def voice_tag(t, pcv, policy):
    """One sec 8 line -> (new line, status); status in kept/ported/silenced/stripped/none."""
    m = re.search(rb'@(\d{5})$', t)
    if not m:
        if policy == 'port':
            return t + b'@%05d' % VOICE_SILENT, 'silenced'
        return t, 'none'
    vid, body = int(m.group(1)), t[:m.start()]
    if vid in pcv and _norm(body) in pcv[vid]:
        return t, 'kept'
    if policy == 'port':
        if vid < VOICE_PORT_FIRST:
            return t, 'kept'
        if vid <= VOICE_PORT_LAST:
            return body + b'@%05d' % (vid + VOICE_PORT_SHIFT), 'ported'
        return body.rstrip() + b'@%05d' % VOICE_SILENT, 'stripped'
    if policy == 'keep' and vid < M.PC_VOICE_COUNT:
        return t, 'kept'
    return body.rstrip(), 'stripped'


def convert(ps2_id, slot=None, voice='port', strict=False, early_yuan_xi=False):
    rep = Report()
    pc_t, ps_t = M.pc_tables(), M.ps2_tables()
    ps2_map = ps_t['map'][ps2_id]
    if slot is None:
        slot = SEVEN.get(ps2_id)
    if slot is None:
        cands = [s for s in range(45) if pc_t['map'][s] == ps2_map]
        slot = cands[0] if cands else None
    if ps2_map >= 23:
        # New maps: PS2 map k -> PC map k + 1 (src/game/ps2maps.cpp; the converted map keeps PS2 map space).
        # The scenario is served as PC id ps2_id + 1 (ps2content.cpp kNewScn), so there is no slot to match.
        slot = None
        rep.info.append('PS2 map %d is new: PC map %d (ps2maps.cpp), no slot check' % (ps2_map, ps2_map + 1))
    elif slot is None or pc_t['map'][slot] != ps2_map:
        rep.e('PC slot %s is on map %s, PS2 scenario %d is on map %d (coordinates are map-space)' % (
            slot, None if slot is None else pc_t['map'][slot], ps2_id, ps2_map))
    rep.info.append('PS2 %d: map %d, battle %d, ELF forces %s, roster flag %d; PC slot %s: forces %s, roster flag %s' % (
        ps2_id, ps2_map, ps_t['battle'][ps2_id], ps_t['force'][ps2_id], ps_t['roster'][ps2_id], slot,
        pc_t['force'][slot] if slot is not None else '-', pc_t['roster'][slot] if slot is not None else '-'))
    if slot is not None and ps2_map < 23 and ps_t['roster'][ps2_id] != pc_t['roster'][slot]:
        rep.w('roster flag differs (PS2 %d, PC slot %d has %d): FUN_0042a230 soldier model swap 0x34->0x35 '
              'follows the slot, not the file (cosmetic)' % (ps_t['roster'][ps2_id], slot, pc_t['roster'][slot]))
    for k, f in enumerate(ps_t['force'][ps2_id]):
        if f >= 0x11 and f != 0x14:
            rep.w('ELF force slot %d = 0x%x (%s): the PC menu label comes from the exe table of slot %s' % (
                k, f, M.FORCE_MAP[f][1], slot))

    raw = F.load_ps2(ps2_id)
    S = F.split(raw)
    secs = list(S)

    # sec 0: force header, 3 x 9 dwords, dword 0 = force-name id (clamped < 0x11 on PC)
    w0 = list(struct.unpack('<27i', S[0]))
    for k in (0, 9, 18):
        if w0[k] >= 0x11:
            new, note = M.FORCE_MAP.get(w0[k], (None, 'unknown'))
            if new is None:
                rep.e('sec0 force %d: id %d unknown' % (k // 9, w0[k]))
            else:
                rep.w('sec0 force %d: %s' % (k // 9, note))
                w0[k] = new
    secs[0] = struct.pack('<27i', *w0)

    # sec 1: 36 records x 32 dwords
    b = bytearray(S[1])
    for r in range(len(b) // 128):
        w = list(struct.unpack_from('<32i', b, r * 128))
        ps2_lead = w[M.SEC1_UNIT_DWORDS[0]]
        conv_units(w, M.SEC1_UNIT_DWORDS, 'sec1 record %d' % r, rep)
        # PS2-only named officers keep the PC placeholder unittype record (name id 0, which renders; the real
        # PS2 record with name id 326-330 spawned invisible on PC). Name them with the record's name override
        # (dword 0, used by 111 stock records); the DLL fills name-table entries 326-330.
        if ps2_lead in M.PS2_ONLY_NAMED and w[0] == -1:
            w[0] = ps2_lead - 2
            rep.info.append('sec1 record %d: name override %d (%s) for PS2 unit %d' % (r, w[0], M.PS2_ONLY_NAMED[ps2_lead], ps2_lead))
        # Their colour (dword 4, the texture variant read by the spawn FUN_00524250 into slot +0x50; 157 stock
        # records differ from their force's colour this way): all five share one model otherwise.
        colour = M.PS2_ONLY_LOOK.get(ps2_lead, (False, None))[1]
        if colour is not None and w[4] == -1:
            w[4] = colour
            rep.info.append('sec1 record %d: colour %d (%s) for %s' % (r, colour, 'ABCDEF'[colour], M.PS2_ONLY_NAMED[ps2_lead]))
        struct.pack_into('<32i', b, r * 128, *w)
    secs[1] = bytes(b)

    # sec 2: 25 dwords, 0-1 are unittype ids
    w2 = list(struct.unpack('<25i', S[2]))
    conv_units(w2, M.SEC2_UNIT_DWORDS, 'sec2', rep)
    secs[2] = struct.pack('<25i', *w2)

    # sec 10 sub-block 0 dword 0: victory type. PC FUN_00433270 sets the force
    # commanders for types 0 and 5 only (anything else: forces 1/2 -> unit 0x50,
    # out of range). The PS2 adds type 6 (same as 0) and 7 (entries 0-3, last
    # wins). Type 6 left as is makes C290(1,.) read garbage: instant win in PS2 51.
    # docs/re/scenario_victory.md.
    b10 = bytearray(S[10])
    sub0 = struct.unpack_from('<i', b10, 4)[0]
    vt = struct.unpack_from('<i', b10, sub0)[0]
    if vt == 6:
        struct.pack_into('<i', b10, sub0, 0)
        rep.info.append('sec10 victory type 6 -> 0 (PS2 treats 6 as 0 for the commander)')
    elif vt == 7:
        # PS2 0x282810: vt 7 sets the commander from victory entries 0-3, last write wins. Those
        # offsets (+4, +28, +52, +76) are in the parsed block at state+0x6BA78, NOT in this raw
        # 40-byte sub-block: copying raw sub0+76.. here wrote sub-block 1's text over sub0 dwords
        # 1-6, including the defeat type (dword 2), so force 0's commander became 0x50 and He Bei
        # (PS2 52 -> PC 53) was lost at once for a non-Cao Pi player (2026-12-14). vt 7 -> 0 only:
        # force 1's commander is victory entry 0 instead of entry 3 (scenario 53 reads C290(0,.) only).
        struct.pack_into('<i', b10, sub0, 0)
        rep.info.append('sec10 victory type 7 -> 0 (force 1 commander = victory entry 0, PS2 used entry 3)')
    elif not 0 <= vt <= 5:
        rep.e('sec10 victory type %d unknown' % vt)
    secs[10] = bytes(b10)

    # sec 6 / sec 8 strings (indexes are referenced by events: edit in place only)
    msgs = F.parse_strtab(S[6])
    dlg = F.parse_strtab(S[8])
    for i, t in enumerate(msgs):
        if len(t) < 2 or not (t[:2].isdigit()):
            rep.w('sec6 message %d has no 2-digit type prefix: %r' % (i, t[:20]))
        if len(t) - 2 > M.MES_MAX:
            rep.w('sec6 message %d is %d bytes (> %d, truncated by FUN_00573030)' % (i, len(t) - 2, M.MES_MAX))
    pcv = pc_voice_lines()
    counts = {}
    newdlg = []
    for i, t in enumerate(dlg):
        t, st = voice_tag(t, pcv, voice)
        counts[st] = counts.get(st, 0) + 1
        if len(t) > M.MES_MAX:
            # FUN_00573030 cuts at 199 bytes before it looks for the '@': a cut tag plays a wrong clip.
            msg = 'sec8 line %d is %d bytes (> %d): truncated in game, voice tag cut' % (i, len(t), M.MES_MAX)
            if re.search(rb'@\d{5}$', t):
                rep.e(msg)
            else:
                rep.w(msg)
        newdlg.append(t)
    rep.info.append('voice tags (policy %s): %s' % (voice, ', '.join('%d %s' % (v, k) for k, v in sorted(counts.items()))))
    if counts.get('stripped'):
        rep.w('%d dialogue lines lose their PS2 voice id (no PC audio for them)' % counts['stripped'])
    secs[8] = F.build_strtab(newdlg)
    secs[6] = F.build_strtab(msgs)

    # sec 7 / sec 9 bitmasks: one bit per sec 6 / sec 8 entry
    for k, n in ((7, len(msgs)), (9, len(dlg))):
        v = int.from_bytes(S[k], 'little')
        hi = v >> n
        if hi:
            rep.w('sec%d: cleared bits beyond %d entries (0x%x)' % (k, n, hi << n))
            v &= (1 << n) - 1
        secs[k] = v.to_bytes(16, 'little')

    # sec 5: event script
    evs = F.parse_events(S[5], ps2=True)
    for e in evs:
        e.condA = conv_cond(e.condA, e.id, rep, strict)
        e.condB = conv_cond(e.condB, e.id, rep, strict)
        e.actA = conv_actions(e.actA, e.id, rep, strict, len(msgs), len(dlg))
        e.actB = conv_actions(e.actB, e.id, rep, strict, len(msgs), len(dlg))
    fix_act_waits(evs, ps2_map, rep)
    if early_yuan_xi:
        hebei_early_yuan_xi(evs, rep)
    secs[5] = F.build_events(evs)

    # sec 4: per-map gimmick bytes must have this map's length
    if slot is not None:
        pc_sec4 = {len(F.split(F.load_pc(s))[4]) for s in range(45) if pc_t['map'][s] == ps2_map}
        if len(S[4]) not in pc_sec4:
            rep.e('sec4 length %d not used by any PC scenario on map %d (%s)' % (len(S[4]), ps2_map, sorted(pc_sec4)))

    out = F.join(secs)
    validate(out, rep)
    return out, rep, slot


def validate(out, rep):
    """The output must parse with the PC tables only and look like a PC file."""
    try:
        S = F.split(out)
        ev = F.parse_events(S[5], ps2=False)
        if F.build_events(ev) != S[5]:
            rep.e('sec5 does not rebuild byte-exact')
        for k in (6, 8):
            if F.build_strtab(F.parse_strtab(S[k])) != S[k]:
                rep.e('sec%d string table does not rebuild' % k)
        if F.join(S) != out:
            rep.e('container does not rebuild byte-exact')
    except Exception as ex:  # noqa: BLE001
        rep.e('output does not parse with the PC opcode tables: %s' % ex)
        return
    shape = [len(S[0]), len(S[1]), len(S[2]), len(S[7]), len(S[9])]
    if shape != [108, 4608, 100, 16, 16]:
        rep.e('fixed-size sections differ from PC: %s' % shape)
    tab = F.section_table(out)
    if any(o % 4 for o, z in tab):
        rep.e('section not 4-byte aligned')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('ps2_id', nargs='?', type=int)
    ap.add_argument('--slot', type=int)
    ap.add_argument('--out')
    ap.add_argument('--voice', choices=('port', 'verified', 'keep', 'strip'), default='port')
    ap.add_argument('--strict', action='store_true', help='refuse on any unmappable item')
    ap.add_argument('--all-seven', action='store_true')
    ap.add_argument('--new-maps', action='store_true')
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--maps', help='take the new maps\' S##-Act.bin / gimmickpac-##.bin from this folder when there')
    ap.add_argument('--hebei-early-yuan-xi', action='store_true',
                    help='PS2 52 only, not PS2 behaviour: Yuan Xi arrives once sighted and a son is down')
    a = ap.parse_args()
    if a.hebei_early_yuan_xi and (a.ps2_id != 52 or a.all_seven or a.new_maps or not a.out):
        ap.error('--hebei-early-yuan-xi needs PS2_ID 52 (and --out)')
    global MAPS_DIR
    MAPS_DIR = a.maps
    jobs = []
    if a.all_seven:
        jobs = [(k, v, os.path.join(OUT_DIR, 'ps2_%02d_as_pc%02d.bin' % (k, v))) for k, v in SEVEN.items()]
        jobs.append((59, 10, os.path.join(OUT_DIR, 'ps2_59_as_pc10.bin')))
        jobs = list(dict.fromkeys(jobs))
    elif a.new_maps:
        jobs = [(k, None, os.path.join(OUT_DIR, 'ps2_%02d_as_pc%02d.bin' % (k, k + 1))) for k in (50, 52, 53, 56, 57, 58)]
    elif a.ps2_id is not None:
        jobs = [(a.ps2_id, a.slot, a.out)]
    else:
        ap.error('give PS2_ID, --all-seven or --new-maps')
    rc = 0
    for pid, slot, out in jobs:
        data, rep, slot = convert(pid, slot, a.voice, a.strict, a.hebei_early_yuan_xi)
        out = out or os.path.join(OUT_DIR, 'ps2_%02d_as_pc%02d.bin' % (pid, slot if slot is not None else 99))
        print('== PS2 %d -> PC slot %s: %d warnings, %d errors' % (pid, slot, len(rep.warn), len(rep.err)))
        for s in rep.info:
            print('   info:', s)
        for s in rep.err:
            print('   ERROR:', s)
        if not a.quiet:
            for s in rep.warn:
                print('   warn:', s)
        if rep.err:
            print('   refused: nothing written')
            rc = 1
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, 'wb').write(data)
        print('   wrote %s (%d bytes)' % (out, len(data)))
    return rc


if __name__ == '__main__':
    sys.exit(main())
