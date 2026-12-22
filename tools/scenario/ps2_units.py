"""PC common/unittype.bin with the PS2-only named officers (docs/re/scenario_port.md 1.1).

SUPERSEDED 2026-12-18: with these records installed the five officers spawned INVISIBLE (killable) on PC.
Do not install the output. ps2_to_pc.py now keeps the PC placeholder records and names the officers through
the sec 1 record name override (dword 0) instead.

PS2 units 328-332 are Han Sui's generals at Tong Gate (name ids 326-330: Hou Xuan, Cheng Yi, Cheng Yin, Yang
Qiu, Liang Xing). Their PC slots 326-330 (PS2 id - 2) are placeholder records with name id 0, so scenario 54
showed five "Xiahou Dun"s. This copies the five PS2 records over the PC placeholders; the DLL (ps2content.cpp,
officer names) fills the empty name-table entries 326-330. Records are 72 bytes; the file size is unchanged.

    python -I ps2_units.py build     -> extracted/port/common/unittype.bin (install to DW6 PC/mods/common/)
    python -I ps2_units.py check     diff summary against the stock PC file
    python ps2_units.py names        -> the same path, but ONLY dword 0 (name id) of PC 326-330 set to 326-330;
                                        model, stats and every other field stay the PC placeholder's
                                        (2026-12-19: messages and results read dword 0; docs/re/officer_names.md 5)
    python -I ps2_units.py looks     -> extracted/port/officers_fix/unittype.bin: `names`, plus the whole PS2 record
                                        for the officers that ps2map.PS2_ONLY_LOOK marks (Cheng Yin = General3,
                                        Yang Qiu = General2). Refuses unless each such record equals a stock PC
                                        officer record apart from the name id, and another unit of Tong Gate
                                        (PS2 scenario 53) already brings its model in its colour
                                        (docs/re/officer_names.md 9). The colours are ps2_to_pc.py's part.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ps2map as M  # noqa: E402

REC = 72
OUT = os.path.join(M.ROOT, 'extracted', 'port', 'common', 'unittype.bin')
PS2_IDS = sorted(M.PS2_ONLY_NAMED)          # 328-332
SHIFT = 2                                    # PC = PS2 - 2 for PS2 ids >= 43


def build(names_only=False):
    pc = bytearray(open(M.PC_UNITTYPE, 'rb').read())
    ps2 = open(M.PS2_UNITTYPE, 'rb').read()
    for p in PS2_IDS:
        c = p - SHIFT
        old = struct.unpack_from('<I', pc, c * REC)[0]
        if old != 0:
            raise SystemExit('PC record %d is not a placeholder (name id %d)' % (c, old))
        rec = ps2[p * REC:(p + 1) * REC]
        name = struct.unpack_from('<I', rec, 0)[0]
        if name != c:
            raise SystemExit('PS2 record %d has name id %d, expected %d' % (p, name, c))
        if names_only:
            struct.pack_into('<I', pc, c * REC, c)
        else:
            pc[c * REC:(c + 1) * REC] = rec
    return bytes(pc)


LOOKS_OUT = os.path.join(M.ROOT, 'extracted', 'port', 'officers_fix', 'unittype.bin')
LOOKS_SCENARIO = 53                          # PS2 Tong Gate, the only scenario with these officers


def _rec(data, i):
    return struct.unpack_from('<18i', data, i * REC)


def looks():
    """`names`, plus the PS2 record of the officers marked in M.PS2_ONLY_LOOK. Returns (data, report lines)."""
    import ps2_to_pc
    pc = open(M.PC_UNITTYPE, 'rb').read()
    ps2 = open(M.PS2_UNITTYPE, 'rb').read()
    out = bytearray(build(names_only=True))
    secs = ps2_to_pc.F.split(ps2_to_pc.convert(LOOKS_SCENARIO)[0])
    sec0 = struct.unpack('<27i', secs[0])
    slots = [struct.unpack_from('<32i', secs[1], r * 128) for r in range(len(secs[1]) // 128)]
    ours = {p - SHIFT for p in PS2_IDS}

    def colour(w):                           # spawn FUN_00524250: dword 4, else the force's (sec 0 dword 6)
        return w[4] if w[4] != -1 else sec0[w[1] * 9 + 6]

    lines = []
    for p in PS2_IDS:
        c = p - SHIFT
        take, _ = M.PS2_ONLY_LOOK[p]
        mine = [w for w in slots if w[M.SEC1_UNIT_DWORDS[0]] == c]
        if len(mine) != 1:
            raise SystemExit('PC unit %d leads %d sec 1 records, expected 1' % (c, len(mine)))
        col = colour(mine[0])
        if take:
            rec = ps2[p * REC:(p + 1) * REC]
            r = _rec(rec, 0)
            twins = [i for i in range(41, 326) if _rec(pc, i)[1:] == r[1:]]
            if not twins:
                raise SystemExit('PS2 record %d has no stock PC twin' % p)
            # another unit of the battle with this model in this colour: its model, texture, motion set and
            # weapon are then loaded whatever this officer's own record does
            donors = sorted({w[k] for w in slots if w[M.SEC1_UNIT_DWORDS[0]] not in ours and colour(w) == col
                             for k in M.SEC1_UNIT_DWORDS if 41 <= w[k] < 332 and _rec(pc, w[k])[3] == r[3]})
            if not donors:
                raise SystemExit('%s: no other unit brings model %d in colour %s' % (M.PS2_ONLY_NAMED[p], r[3], 'ABCDEF'[col]))
            out[c * REC:(c + 1) * REC] = rec
            lines.append('PC %d %-10s PS2 record: model %d, colour %s; stock twin %d; also loaded by unit(s) %s'
                         % (c, M.PS2_ONLY_NAMED[p], r[3], 'ABCDEF'[col], twins[0], donors[:4]))
        else:
            lines.append('PC %d %-10s placeholder: model %d, colour %s' % (c, M.PS2_ONLY_NAMED[p], _rec(out, c)[3], 'ABCDEF'[col]))
    return bytes(out), lines


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if cmd == 'looks':
        data, lines = looks()
        print('\n'.join(lines))
        os.makedirs(os.path.dirname(LOOKS_OUT), exist_ok=True)
        open(LOOKS_OUT, 'wb').write(data)
        print('wrote', LOOKS_OUT)
        return
    data = build(names_only=cmd == 'names')
    stock = open(M.PC_UNITTYPE, 'rb').read()
    diff = [i // REC for i in range(0, len(stock), REC) if data[i:i + REC] != stock[i:i + REC]]
    for p in PS2_IDS:
        print('PC %d <- PS2 %d (%s)' % (p - SHIFT, p, M.PS2_ONLY_NAMED[p]))
    print('changed records:', diff, 'size', len(data), '(stock %d)' % len(stock))
    if cmd in ('build', 'names'):
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        open(OUT, 'wb').write(data)
        print('wrote', OUT)


if __name__ == '__main__':
    main()
