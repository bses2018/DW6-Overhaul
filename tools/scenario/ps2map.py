"""PS2 (SLUS-21774) -> PC (DW6_WIN.exe) id mapping for scenario files.

Standard library only.  Evidence and confidence are in docs/re/scenario_port.md.

    unit(ps2_id)          -> (pc_id or None, note)
    FORCE_MAP, ACT_TWIN, COND_TWIN, ACT_DROP, COND_FALSE
    UNIT_ARGS             -> {(kind, op): [arg positions holding unittype ids]}
    pc_tables() / ps2_tables() -> exe/ELF tables (scenario->map, forces, roster flag, names)
    main: python -I ps2map.py [--csv OUT]   writes the full unit-id table
"""
import sys as _sys
_sys.dont_write_bytecode = True  # keep other tool folders free of __pycache__
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PC_EXE = os.path.join(os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC'), 'DW6_WIN.exe')
PS2_ELF = os.path.join(ROOT, 'extracted', 'ps2_disc', 'SLUS_217.74')
PC_UNITTYPE = os.path.join(ROOT, 'extracted', 'pc', 'common', 'unittype.bin')
PS2_UNITTYPE = os.path.join(ROOT, 'extracted', 'ps2', '0004.bin')

# ---------------------------------------------------------------- unit ids
# PS2 unittype has 469 records: two placeholder records were inserted at 41-42.
# Every other PS2 record k >= 43 is PC record k-2 (439 of 467 byte-identical; the rest are
# balance/model edits).  PS2 328-332 are real officers (names 326-330) whose PC slots
# 326-330 are placeholder records (name id 0, which displays as "Xiahou Dun"); the PC name
# table has empty strings at 326-330.
PS2_INSERTED = (41, 42)
PS2_ONLY_NAMED = {328: 'Hou Xuan', 329: 'Cheng Yi', 330: 'Cheng Yin', 331: 'Yang Qiu', 332: 'Liang Xing'}
# Their looks on PC (docs/re/officer_names.md 9), keyed by PS2 unit id: (take the PS2 unittype record, colour).
#   record: True = the PS2 record (model, motion, weapon, stats), allowed only where another unit of the battle
#           already brings that model in that colour (ps2_units.py looks checks it); False = the PC placeholder
#           (model 42, G42_General1).
#   colour: sec 1 dword 4, the officer's texture variant 0-5 = _A.._F (blue, red, green, yellow, purple, black);
#           None = the force's colour. Written by ps2_to_pc.py. Tong Gate: Allied Forces yellow, Cao Cao blue.
PS2_ONLY_LOOK = {328: (False, 4),      # Hou Xuan   (ally):  General1, purple   (PS2: General2, force colour)
                 329: (False, 5),      # Cheng Yi   (ally):  General1, black    (PS2: General1, force colour)
                 330: (True, None),    # Cheng Yin  (ally):  General3, yellow   (as on the PS2)
                 331: (True, None),    # Yang Qiu   (enemy): General2, blue     (as on the PS2)
                 332: (False, 3)}      # Liang Xing (enemy): General1, yellow like Han Sui (PS2: force colour)
PC_UNIT_COUNT = 467            # unittype.bin records; 465/466 are the player-1/2 placeholders
                               # used by sec 1 records 0 and 1 in every PC scenario


def unit(v):
    """Map one PS2 unittype id to PC.  Returns (pc_id, None) or (pc_id_or_None, problem)."""
    if v < 0:
        return v, None
    if v < 41:
        return v, None
    if v in PS2_INSERTED:
        return None, 'PS2 unit %d is one of the two PS2-inserted placeholder records (no PC record)' % v
    pc = v - 2
    if v in PS2_ONLY_NAMED:
        return pc, 'PS2 unit %d (%s) -> PC %d is a placeholder on PC (name id 0 = "Xiahou Dun", generic stats)' % (
            v, PS2_ONLY_NAMED[v], pc)
    if pc >= 467:
        return None, 'PS2 unit %d -> %d is beyond the PC table (467 records)' % (v, pc)
    return pc, None


# Argument positions (dword index inside the record, op = index 0) that hold unittype ids.
# Found by aligning the 50 shared scenarios (PC vs PS2 +2 shift) and by the handlers:
#   280 (0x118, FUN_0053e190) arg2 is written into the slot record;
#   460/470/590 (FUN_0053e0a0/0053e0f0/0053e140) set bits in 336-bit officer bitsets
#   (0x6be40 / 0x6be6a / 0x6be94).
UNIT_ARGS = {('A', 280): [2], ('A', 460): [1], ('A', 470): [1], ('A', 590): [1]}
SEC1_UNIT_DWORDS = list(range(12, 32, 2))     # (unit, count) pairs in each 32-dword record
SEC2_UNIT_DWORDS = [0, 1]

# ---------------------------------------------------------------- forces
# PC force-name table 0x74F9F0 has 17 names (0x11 = none); PS2 adds 0x11 Cao Pi's Forces,
# 0x12 Yuan Tan's Forces, 0x13 Liu Yong's Forces (none = 0x14).  None has a PC name, so a
# converter can only substitute an existing label.
PC_FORCE_NAMES = ['Han Forces', 'Allied Forces', 'Wei Forces', 'Wu Forces', 'Shu Forces',
                  "Cao Cao's Forces", "Sun Jian's Forces", "Sun Ce's Forces", "Sun Quan's Forces",
                  "Liu Bei's Forces", "Dong Zhuo's Forces", "Lu Bu's Forces", "Yuan Shao's Forces",
                  'Yellow Turbans', "Liu Zhang's Forces", "Yuan Shu's Forces", "Sima Yi's Forces"]
FORCE_MAP = {0x11: (2, "Cao Pi's Forces -> Wei Forces"),
             0x12: (12, "Yuan Tan's Forces -> Yuan Shao's Forces"),
             0x13: (0, "Liu Yong's Forces -> Han Forces"),
             0x14: (0x11, 'none')}

# ---------------------------------------------------------------- PS2-only opcodes
# The PS2 action dispatcher (ELF VA 0x2c1490, compare chain at 0x2c14b8) and condition
# dispatcher (VA 0x2c6610) have cases the PC lacks.  Most are a PC op preceded by a
# "player redirect" prologue: if unit[slot]+766 has flag 0x8, slot := 0 (player 1) or 1.
# 620 -> 30 (2026-12-21): handler 0x2c42b0 is the prologue followed by action 30's body (PS2 case 0x2c19ec,
# instruction for instruction: slot 36 = player, skip a killed unit unless arg 2, then the minimap ping at the
# unit; PC FUN_0053d8a0 -> FUN_00561cf0 / FUN_0042f450). It was dropped before (docs/re/scenario_port.md 9.7).
ACT_TWIN = {620: 30, 640: 200, 650: 210, 660: 220, 670: 230, 680: 300, 690: 260, 700: 440, 710: 560, 730: 410}
COND_TWIN = {350: 80, 360: 110, 370: 130, 380: 300}
ACT_DROP = {630: 'var[a1] := officer-KO count (player +0xAC) of player a2 (2 = both); no PC equivalent',
            720: 'set/clear unit flag 0x4000; no PC equivalent',
            740: 'set unit flag 0x100 (case body has no sound call); no PC equivalent'}
COND_FALSE = {340: 'officer-KO count - var[a3] compared with (a4, a5); no PC equivalent'}
# 630/340 have no 1:1 PC op.  merge_char_events.py replaces a 630/340 pair with helper events on
# condition 310 (FUN_0053BD10: the same +0xAC count, summed over the players, against a constant;
# same compare modes as the PS2 helper 0x2CDB50).  This converter keeps the drop/false policy.
FALSE_LEAF = [99998, 1, 0, 0]      # empty AND (= true, FUN_0053b8a0) negated -> false

# Argument positions that index the scenario's own tables (checked for bounds).
MSG_ARGS = {('A', 0): 1}            # sec 6 system message
DLG_ARGS = {('A', 10): 2, ('A', 20): 5}   # sec 8 dialogue

PC_VOICE_COUNT = 4016               # sound/voice/voiceidx.bin, first dword
MES_MAX = 198                       # FUN_00573030 copies at most 199 bytes (strncpy, no NUL)


# ---------------------------------------------------------------- tables
def _cstr(d, o):
    return d[o:d.index(b'\0', o)].decode('latin1')


def pc_tables():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 're'))
    from stages_pe import PE
    p = PE(PC_EXE)
    t = {'map': list(p.read(0x716A94, 50)), 'battle': list(p.read(0x716A60, 50)),
         'force': [list(p.read(0x716AC8 + 3 * i, 3)) for i in range(50)],
         'stars': list(p.read(0x716B60, 50)), 'roster': list(p.read(0x716B94, 50))}
    t['names'] = [p.cstr(p.u32(0x74F3C8 + 4 * i)) for i in range(0x18A)]
    return t


def ps2_tables():
    E = open(PS2_ELF, 'rb').read()
    phoff = struct.unpack_from('<I', E, 0x1C)[0]
    phnum = struct.unpack_from('<H', E, 0x2C)[0]
    segs = [struct.unpack_from('<8I', E, phoff + 32 * i) for i in range(phnum)]

    def off(v):
        for ty, o, vv, pa, fs, ms, fl, al in segs:
            if ty == 1 and vv <= v < vv + fs:
                return o + v - vv
    t = {'battle': list(E[0x2AFA90:0x2AFA90 + 63]), 'map': list(E[0x2AFAD0:0x2AFAD0 + 63]),
         'force': [list(E[0x2AFB10 + 3 * i:0x2AFB13 + 3 * i]) for i in range(63)],
         'stars': list(E[0x2AFBD0:0x2AFBD0 + 63]),
         'roster': list(struct.unpack_from('<63I', E, 0x2AFC10))}
    names = []
    for i in range(0x18A + 2):
        o = off(struct.unpack_from('<I', E, 0x278F70 + 4 * i)[0])
        names.append(_cstr(E, o) if o is not None else '')
    t['names'] = names
    return t


def unittype_names():
    """(pc_names[467], ps2_names[469]) via unittype dword 0 (name id) and the name tables."""
    pcn, psn = pc_tables()['names'], ps2_tables()['names']
    pc = open(PC_UNITTYPE, 'rb').read()
    ps = open(PS2_UNITTYPE, 'rb').read()

    def nm(tab, data, i):
        k = struct.unpack_from('<i', data, i * 72)[0]
        return tab[k] if 0 <= k < len(tab) else ''
    return ([nm(pcn, pc, i) for i in range(len(pc) // 72)],
            [nm(psn, ps, i) for i in range(len(ps) // 72)])


def write_csv(path):
    pcu, psu = unittype_names()
    pc = open(PC_UNITTYPE, 'rb').read()
    ps = open(PS2_UNITTYPE, 'rb').read()
    rows = ['ps2_id,pc_id,ps2_name,pc_name,record,status']
    for v in range(len(ps) // 72):
        m, prob = unit(v)
        rec = ''
        if m is not None and m >= 0:
            rec = 'identical' if ps[v * 72:v * 72 + 72] == pc[m * 72:m * 72 + 72] else 'differs'
        status = 'ok' if prob is None else 'UNMAPPABLE' if m is None else 'WARN'
        rows.append('%d,%s,%s,%s,%s,%s%s' % (
            v, '' if m is None else m, psu[v].replace(',', ' '),
            pcu[m].replace(',', ' ') if m is not None and 0 <= m < len(pcu) else '',
            rec, status, (': ' + prob.replace(',', ';')) if prob else ''))
    open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(rows) + '\n')
    return len(rows) - 1


if __name__ == '__main__':
    out = sys.argv[sys.argv.index('--csv') + 1] if '--csv' in sys.argv else \
        os.path.join(ROOT, 'extracted', 'port', 'ps2_pc_unit_map.csv')
    print('wrote %d rows to %s' % (write_csv(out), out))
