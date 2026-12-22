"""Extract the PS2-only Musou / Free Mode text to readable UTF-8 files.

    python -I extract_text.py            -> extracted/port/text/*.txt

PS2 entries (STR tables = the PC .mes format: u32 n, u32 off[n], NUL-terminated Latin-1):
  1459  23 Musou story-select blurbs, PS2 Musou row order  (= PC ui/stsel_e.mes, 17, + 6 new)
  1460  63 Free Mode scenario blurbs, scenario order        (= PC ui/snsel_e.mes, 45, + 45-49 empty + 13 new)
  1461  276 Musou narration, 12 per row                     (= PC ui/narration_e.mes, 204, + 72 new)
The first 17 / 45 / 204 strings are byte-identical to the PC files.

Text escapes: ESC 'C' digit (colour) is written as <C#>, ESC 'R' (reset) as <R>; a line feed
inside a string is written as a real line break.  Each entry starts with a '=== ' header.
"""
import sys as _sys
_sys.dont_write_bytecode = True  # keep other tool folders free of __pycache__
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ps2map as M  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402

OUT = os.path.join(M.ROOT, 'extracted', 'port', 'text')
ROWS = {17: 'Cao Pi', 18: 'Zhang He', 19: 'Ling Tong', 20: 'Taishi Ci', 21: 'Ma Chao', 22: 'Yue Ying'}
ROW_CHAR = {17: 22, 18: 20, 19: 27, 20: 23, 21: 30, 22: 40}       # PC character id
PS2_MUSOU = 0x2AFD10        # ELF file offset: u8[23][6] Musou row -> scenario


def readable(b):
    s = b.decode('latin1')
    out, i = [], 0
    while i < len(s):
        if s[i] == '\x1b' and i + 1 < len(s):
            if s[i + 1] == 'C' and i + 2 < len(s):
                out.append('<C%s>' % s[i + 2])
                i += 3
                continue
            out.append('<%s>' % s[i + 1])
            i += 2
            continue
        out.append(s[i])
        i += 1
    return ''.join(out)


def mes(path):
    d = open(path, 'rb').read()
    n = struct.unpack_from('<I', d, 0)[0]
    return [d[o:d.index(b'\0', o)] for o in struct.unpack_from('<%dI' % n, d, 4)]


def battle_names():
    E = open(M.PS2_ELF, 'rb').read()
    # pointer table found by stages_ps2.py: first entry points at "The Yellow Turban Rebellion"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 're'))
    import stages_ps2 as P
    return P.names, E


def write(name, entries, header):
    path = os.path.join(OUT, name)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(header.rstrip() + '\n\n')
        for label, text in entries:
            f.write('=== %s\n%s\n\n' % (label, readable(text)))
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    stsel = ps2fmt.parse_strtab(ps2fmt.load(1459))
    snsel = ps2fmt.parse_strtab(ps2fmt.load(1460))
    narr = ps2fmt.parse_strtab(ps2fmt.load(1461))
    pc_root = os.path.join(M.ROOT, 'extracted', 'pc', 'ui')
    same = (sum(stsel[i] == x for i, x in enumerate(mes(os.path.join(pc_root, 'stsel_e.mes')))),
            sum(snsel[i] == x for i, x in enumerate(mes(os.path.join(pc_root, 'snsel_e.mes')))),
            sum(narr[i] == x for i, x in enumerate(mes(os.path.join(pc_root, 'narration_e.mes')))))
    names, E = battle_names()
    ps = M.ps2_tables()
    musou = [list(E[PS2_MUSOU + 6 * r:PS2_MUSOU + 6 * r + 6]) for r in range(23)]

    def scen_label(s):
        return 'scenario %d: %s (map %d, PS2 forces %s)' % (s, names[ps['battle'][s]], ps['map'][s], ps['force'][s])

    files = []
    files.append(write('musou_stsel_new.txt',
                       [('row %d %s (PC char %d) -> append to ui/stsel_e.mes' % (r, ROWS[r], ROW_CHAR[r]), stsel[r])
                        for r in range(17, 23)],
                       'PS2 entry 1459, rows 17-22: Musou story-select blurbs (PC ui/stsel_e.mes has rows 0-16;\n'
                       'PS2 0-16 are byte-identical to it: %d/17).' % same[0]))
    files.append(write('freemode_snsel_new.txt',
                       [(scen_label(s) + (' [on an existing PC map]' if ps['map'][s] < 23 else ' [NEW MAP]'), snsel[s])
                        for s in range(50, 63)],
                       'PS2 entry 1460, indexes 50-62: Free Mode scenario blurbs (PC ui/snsel_e.mes has 0-44;\n'
                       'PS2 0-44 are byte-identical to it: %d/45; PS2 45-49 are empty).' % same[1]))
    ent = []
    for r in range(17, 23):
        for c in range(6):
            s = musou[r][c]
            for p in range(2):
                i = r * 12 + c * 2 + p
                ent.append(('[%d] row %d %s, chapter %d page %d -- %s' % (i, r, ROWS[r], c + 1, p + 1, scen_label(s)), narr[i]))
    files.append(write('musou_narration_new.txt', ent,
                       'PS2 entry 1461, indexes 204-275: Musou narration for the six PS2 rows.\n'
                       'Index = row*12 + chapter*2 + page (2 pages before each of the 6 chapters; layout inferred\n'
                       'from the text of rows 0-16).  PC ui/narration_e.mes holds 0-203, byte-identical to PS2: %d/204.\n'
                       'Chapter scenarios from the PS2 ELF Musou table (file 0x2AFD10).' % same[2]))
    sys.path.insert(0, HERE)
    import scnfmt as F
    import re
    for s in (51, 54, 55, 59, 60, 61, 62):
        S = F.split(F.load_ps2(s))
        ent = [('sec3 base %d' % i, n) for i, n in enumerate(S[3].split(b'\0')) if n]
        ent += [('sec6 message %d' % i, m) for i, m in enumerate(F.parse_strtab(S[6]))]
        ent += [('sec8 dialogue %d' % i, d) for i, d in enumerate(F.parse_strtab(S[8]))]
        sub = S[10]
        n = struct.unpack_from('<I', sub, 0)[0]
        for k in range(n):
            o, z = struct.unpack_from('<II', sub, 4 + 8 * k)
            for m in re.finditer(rb'[\x1b\x20-\x7e][\x1b\x0a\x20-\x7e]{3,}', sub[o:o + z]):
                ent.append(('sec10 part %d' % k, m.group(0)))
        files.append(write('scenario_ps2_%02d.txt' % s, ent,
                           'PS2 scenario %d (LINKDATA entry %d), %s.\nAll in-battle English text as stored '
                           '(sec6 lines start with a 2-digit type code; sec8 lines end with @voice id).'
                           % (s, 65 + s, scen_label(s))))
    for f in files:
        print('wrote', f)


if __name__ == '__main__':
    main()
