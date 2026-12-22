"""Item-dropping pots and crates on maps 24-28 (PS2 23-27): sec4 type fix for an existing Opl2 (stdlib only).

    python stage_items.py stock                     the PS2 kind -> PC type rule, checked on the stock maps 0-22
    python stage_items.py check K OPL2              report map K's (PS2 index 23-27) breakables in OPL2
    python stage_items.py patch K IN OUT            retype map K's pots / crate in IN, write OUT (IN != OUT)
    python stage_items.py fix K [DIR]               the same in place on DIR/S##-Opl2.bin (default the layout's
                                                    extracted/port/stage_maps/ps2_KK): build_all maps.layout
    python stage_items.py build [K ...] [--src DIR] [--out DIR]
                                                    patch the live Opl2s (default --src: DW6 PC/mods/ps2/stage/obj)
                                                    into DIR/ps2_KK/ (default extracted/port/stage_maps/items_fix)

Why (docs/re/ps2_maps.md section 23). A breakable object drops an item only through its sec4 type's sec5 row
+0x34 ("role"): the break handlers FUN_0049D730 / FUN_0049DAE0 spawn item 0xD for role 13, item 2 for role 14 and
item 5 for role 15 (FUN_004FFA40), and nothing for roles 11 / 12. The 250-row type table is the same on every map:
type 46 = role 13 (the crate, one per story map), 140 = role 14 (pot), 139 = role 15 (pot with the better item),
and their Challenge-map twins 45 = role 11, 138 = role 12 (S21 HAVOC, no item). The rows differ only in +0x34.
The layout's pairing vote took the S21 pot and crate (about 190 placements each outvote the story maps' 1-11), so
every PS2 pot and crate became a no-item 138 / 45.

The PS2 says which is which: the part-7 group kind is 19 (crate), 20 (pot) or 21 (better pot). On the 18 story
maps every one of the 201 groups of those kinds sits on a PC placement of type 46 / 140 / 139 respectively
(`stock`). So the fix keys on the PS2 kind of the group under each placement.

The patch changes the u32 type at sec4 part +16 and nothing else, and it is idempotent: run it again on its own
output, or on a rebuilt Opl2 (another agent's collision rebuild of S27, say), and it gives the same result. It
refuses a part whose placements disagree (would need a part split), and a placement with no PS2 group under it.
Rows +0x10 / +0x14 / +0x2C are equal across each family, so BurnedCell (stage_cells) and the floor hash need no
rebuild.
"""
import collections
import hashlib
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pc_stage  # noqa: E402
import pairing as PR  # noqa: E402

KIND_TYPE = {19: 46, 20: 140, 21: 139}          # PS2 part-7 group kind -> stock PC sec4 type
FAMILY = {45: 'crate', 46: 'crate', 138: 'pot', 139: 'pot', 140: 'pot'}
KIND_FAMILY = {19: 'crate', 20: 'pot', 21: 'pot'}
ROLE_ITEM = {13: 0xD, 14: 2, 15: 5}              # sec5 row +0x34 -> item id spawned on break (0x49D9D7 ...)
TYPE_OFF = 16                                     # u32 type in a 960-byte sec4 part
MATCH = 5.0                                       # PS2 group position vs PC placement, game units
LIVE = os.path.join(PR.ROOT, 'DW6 PC', 'mods', 'ps2', 'stage', 'obj')
OUT = os.path.join(PR.OUT, 'items_fix')


def type_rows(opl):
    s5 = opl['sec5']
    o = 8 + 4 * struct.unpack_from('<I', s5, 4)[0]
    n = struct.unpack_from('<I', s5, o)[0]
    return [struct.unpack_from('<25i', s5, o + 4 + 100 * i) for i in range(n)]


def breakables(opl):
    """-> [(placement index, placement, sec4 part index, type)] for every placed part of an item family."""
    out = []
    for j, q in enumerate(opl['places']):
        for pt in pc_stage.sec3_record(opl['sec3'][q[9]])[2]:
            t = pc_stage.sec4_lods(opl['sec4'][pt[0]])[4]
            if t in FAMILY:
                out.append((j, q, pt[0], t))
    return out


def ps2_kind_at(pm, x, z):
    best = None
    for g in pm.groups:
        d = math.hypot(g['pos'][0] - x, g['pos'][2] - z)
        if best is None or d < best[0]:
            best = (d, g['kind'])
    return best[1] if best and best[0] <= MATCH else None


def plan(k, opl):
    """-> ({part: wanted type}, report lines, errors)."""
    pm = PR.PS2Map(k)
    want = collections.defaultdict(set)
    lines, errors = [], []
    seen_kinds = collections.Counter()
    for j, q, part, t in breakables(opl):
        kind = ps2_kind_at(pm, q[0], q[2])
        if kind not in KIND_TYPE:
            errors.append('placement %d (%d, %d) type %d: PS2 group kind %s is not 19-21' % (j, q[0], q[2], t, kind))
            continue
        if KIND_FAMILY[kind] != FAMILY[t]:
            errors.append('placement %d type %d (%s) sits on a PS2 kind-%d group (%s)' % (
                j, t, FAMILY[t], kind, KIND_FAMILY[kind]))
            continue
        seen_kinds[kind] += 1
        want[part].add(KIND_TYPE[kind])
    out = {}
    for part, ts in sorted(want.items()):
        if len(ts) != 1:
            errors.append('sec4 part %d: placements want types %s (needs a part split)' % (part, sorted(ts)))
        else:
            out[part] = ts.pop()
    ps2 = collections.Counter(g['kind'] for g in pm.groups if g['kind'] in KIND_TYPE)
    if ps2 != seen_kinds:
        errors.append('PS2 kinds 19-21 %s, PC placements on them %s' % (dict(ps2), dict(seen_kinds)))
    lines.append('PS2 groups: %s; PC placements on them: %s' % (dict(sorted(ps2.items())),
                                                                 dict(sorted(seen_kinds.items()))))
    return out, lines, errors


def patch_bytes(k, raw):
    """-> (new raw, changes [(part, old type, new type)], report lines). Raises on an error."""
    opl = pc_stage.parse_opl2(raw)
    if pc_stage.build_opl2(opl) != raw:
        raise ValueError('Opl2 does not round-trip')
    want, lines, errors = plan(k, opl)
    if errors:
        raise ValueError('map %d: %s' % (k, '; '.join(errors)))
    rows = type_rows(opl)
    changes = []
    for part, t in sorted(want.items()):
        old = pc_stage.sec4_lods(opl['sec4'][part])[4]
        a, b = list(rows[old]), list(rows[t])
        a[13] = b[13] = 0
        if a != b:
            raise ValueError('type rows %d and %d differ outside +0x34' % (old, t))
        if old != t:
            r = bytearray(opl['sec4'][part])
            struct.pack_into('<I', r, TYPE_OFF, t)
            opl['sec4'][part] = bytes(r)
            changes.append((part, old, t))
    out = pc_stage.build_opl2(opl)
    if len(out) != len(raw):
        raise ValueError('size changed')
    diff = [i for i in range(len(raw)) if raw[i] != out[i]]
    base = len(raw) - len(opl['sec5']) - 960 * len(opl['sec4'])     # first sec4 record
    allowed = set()
    for part, _, _ in changes:
        allowed.update(range(base + 960 * part + TYPE_OFF, base + 960 * part + TYPE_OFF + 4))
    if not set(diff) <= allowed:
        raise ValueError('bytes outside the sec4 type dwords changed: %s' % [hex(i) for i in diff if i not in allowed][:8])
    return out, changes, lines


def report(k, raw, label):
    opl = pc_stage.parse_opl2(raw)
    rows = type_rows(opl)
    by = collections.Counter()
    for j, q, part, t in breakables(opl):
        by[(t, rows[t][13], ROLE_ITEM.get(rows[t][13]))] += 1
    items = ', '.join('type %d role %d -> %s x%d' % (t, r, 'item %d' % it if it is not None else 'no item', n)
                      for (t, r, it), n in sorted(by.items()))
    print('  %s S%02d: %s' % (label, k + 1, items or 'no breakables'))
    return by


def md5(b):
    return hashlib.md5(b).hexdigest()


def cmd_stock():
    tot = collections.Counter()
    bad = 0
    for k in range(23):
        opl = PR.stage(k).opl
        pm = PR.PS2Map(k)
        c = collections.Counter()
        for j, q, part, t in breakables(opl):
            c[(t, ps2_kind_at(pm, q[0], q[2]))] += 1
        groups = collections.Counter(g['kind'] for g in pm.groups if g['kind'] in KIND_TYPE)
        on = collections.Counter(kind for (t, kind), n in c.items() for _ in range(n) if kind in KIND_TYPE)
        wrong = sum(n for (t, kind), n in c.items() if kind in KIND_TYPE and KIND_TYPE[kind] != t)
        bad += wrong
        tot.update(c)
        print('S%02d PC (type, PS2 kind) %s; PS2 groups %s%s' % (
            k, dict(sorted(c.items(), key=str)), dict(sorted(groups.items())),
            '' if not wrong else '  WRONG %d' % wrong))
        _ = on
    agree = sum(n for (t, kind), n in tot.items() if kind in KIND_TYPE and KIND_TYPE[kind] == t)
    print('placements on a PS2 kind-19/20/21 group with the rule type: %d, against the rule: %d' % (agree, bad))
    return bad == 0


def cmd_check(k, path):
    raw = open(path, 'rb').read()
    report(k, raw, 'now ')
    try:
        new, changes, lines = patch_bytes(k, raw)
    except ValueError as e:
        print('  ERROR', e)
        return False
    for ln in lines:
        print('  ' + ln)
    print('  %s' % ('already fixed' if not changes else 'needs %s' % changes))
    return True


def cmd_patch(k, src, dst):
    if os.path.abspath(src) == os.path.abspath(dst):
        raise SystemExit('refusing to overwrite the input')
    if os.path.exists(dst):
        raise SystemExit('refusing to overwrite %s' % dst)
    raw = open(src, 'rb').read()
    new, changes, lines = patch_bytes(k, raw)
    again, changes2, _ = patch_bytes(k, new)
    assert again == new and not changes2, 'not idempotent'
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, 'wb') as f:
        f.write(new)
    print('S%02d: %s -> %s' % (k + 1, src, dst))
    for ln in lines:
        print('  ' + ln)
    print('  changed parts (part, old type, new type): %s' % (changes or 'none'))
    report(k, raw, 'before')
    report(k, new, 'after ')
    print('  md5 in %s, out %s, %d bytes' % (md5(raw), md5(new), len(new)))
    return new


def cmd_fix(k, d=None):
    """In place on d/S##-Opl2.bin (default stage_layout's ps2_KK folder); a no-op on a fixed file."""
    path = os.path.join(d or os.path.join(PR.OUT, 'ps2_%02d' % k), 'S%02d-Opl2.bin' % (k + 1))
    raw = open(path, 'rb').read()
    new, changes, lines = patch_bytes(k, raw)
    again, changes2, _ = patch_bytes(k, new)
    assert again == new and not changes2, 'not idempotent'
    if new != raw:
        with open(path + '.tmp', 'wb') as f:
            f.write(new)
        os.replace(path + '.tmp', path)
    print('S%02d: %s: changed parts (part, old type, new type): %s; md5 %s -> %s'
          % (k + 1, path, changes or 'none', md5(raw), md5(new)))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else ''
    if cmd == 'fix':
        cmd_fix(int(a[1]), a[2] if len(a) > 2 else None)
        return
    if cmd == 'stock':
        sys.exit(0 if cmd_stock() else 1)
    elif cmd == 'check':
        sys.exit(0 if cmd_check(int(a[1]), a[2]) else 1)
    elif cmd == 'patch':
        cmd_patch(int(a[1]), a[2], a[3])
    elif cmd == 'build':
        src, out = LIVE, OUT
        if '--src' in a:
            i = a.index('--src')
            src = a[i + 1]
            a = a[:i] + a[i + 2:]
        if '--out' in a:
            i = a.index('--out')
            out = a[i + 1]
            a = a[:i] + a[i + 2:]
        for k in [int(x) for x in a[1:]] or list(PR.NEW):
            name = 'S%02d-Opl2.bin' % (k + 1)
            cmd_patch(k, os.path.join(src, name), os.path.join(out, 'ps2_%02d' % k, name))
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
