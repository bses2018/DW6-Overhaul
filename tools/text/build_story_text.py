"""Build the extended .mes text files for the PS2 Musou rows and scenarios (loose-file overrides).

    python -I build_story_text.py [--out DIR] [--loading-src FILE] [--loading-page 1|2]

Writes, under DIR (default extracted/port/text_mods):
    mods/ui/stsel_e.mes       24 entries  story-select blurb, index = PC Musou row
    mods/ui/snsel_e.mes       64 entries  Free Mode blurb,     index = PC scenario id
    mods/ui/narration_e.mes  288 entries  Musou narration,     index = row*12 + chapter*2 + page
    mods/ui/loading_e.mes    105 entries  loading screen,      0-44 scenario, 45-49 challenge, 50-90 bio
                                          (50 + char), 91 "From OFFICERS", 92-104 = PC scenarios 51-63
    src/*.txt                             the same four files in mes.py text form (edit, then `mes.py pack`)
    src/loading_new.txt                   only the 13 new loading pages, with their source noted
Each `mods\\<archive path>` file replaces that LINKDATA entry through src/game/loose_files.cpp.

Id rule (docs/re/engine_extension.md 1.1): PS2 Musou rows 17-22 -> PC rows 18-23 (row 17 = empty pad),
PS2 scenarios 50-62 -> PC 51-63.  Every stock string stays at its stock index, byte for byte (asserted).
Sources: PC extracted/pc/ui/*.mes, PS2 LINKDATA 1459/1460/1461 (extracted/ps2), PS2 ELF Musou table.

Loading pages 92-104 have NO PS2 source (the PS2 has no loading text).  By default each one is page 2 of
the PS2 narration for the first Musou chapter that plays that scenario (the page that sets up the battle).
--loading-src FILE (mes.py text form, `=== <PC scenario id>` headers, 51-63) replaces them with
hand-written text.  See docs/re/story_text.md.
"""
import sys as _sys
_sys.dont_write_bytecode = True
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mes  # noqa: E402

ROOT = mes.ROOT
PC_UI = os.path.join(ROOT, 'extracted', 'pc', 'ui')
PS2 = os.path.join(ROOT, 'extracted', 'ps2')
PS2_ELF = os.path.join(ROOT, 'extracted', 'ps2_disc', 'SLUS_217.74')
PS2_MUSOU = 0x2AFD10            # ELF file offset: u8[23][6] Musou row -> scenario (PS2 ids)
OUT = os.path.join(ROOT, 'extracted', 'port', 'text_mods')
# Errors in the PS2 English text, fixed here (user 2026-12-20). PC 60 is Cao Pi vs Sima Yi's rebellion at
# Xu Chang (PS2 59), but its PS2 blurb says "Sima Yi lies in wait at Cheng Du".
SNSEL_FIX = {60: ((b'at Cheng Du.', b'at Xu Chang.'),)}

VAN_ROWS, ROWS = 17, 24         # PC rows 0-16 vanilla, 17 pad, 18-23 PS2 rows 17-22
VAN_SCN, NEW_SCN = 45, range(51, 64)
ROW_NAME = {18: 'Cao Pi', 19: 'Zhang He', 20: 'Ling Tong', 21: 'Taishi Ci', 22: 'Ma Chao', 23: 'Yue Ying'}
LOADING_BASE = 92               # C-LOADTXT (src/game/ps2content.cpp): PC scenario s 51-63 -> entry 92 + s - 51

# Glyph capacity passed to the text-layout call FUN_00557e20 at each fetch site (DW6_WIN.exe).
CAPS = {'stsel_e.mes': 0x100,       # 0x5A4C58
        'snsel_e.mes': 0x80,        # 0x5BB95B
        'narration_e.mes': 0x200,   # 0x5B002B
        'loading_e.mes': 0x258}     # 0x5AB595


def ps2_musou():
    e = open(PS2_ELF, 'rb').read()
    return [list(e[PS2_MUSOU + 6 * r:PS2_MUSOU + 6 * r + 6]) for r in range(23)]


def check_stock(name, built, stock):
    for i, s in enumerate(stock):
        if built[i] != s:
            raise SystemExit('%s: stock entry %d changed' % (name, i))


def build(loading_src=None, loading_page=2):
    pc = {n: mes.load(os.path.join(PC_UI, n)) for n in CAPS}
    p_stsel = mes.load(os.path.join(PS2, '1459.bin'))
    p_snsel = mes.load(os.path.join(PS2, '1460.bin'))
    p_narr = mes.load(os.path.join(PS2, '1461.bin'))
    # The PS2 tables are the PC tables plus appended entries: check that before trusting the layout.
    assert len(pc['stsel_e.mes']) == 17 and p_stsel[:17] == pc['stsel_e.mes'] and len(p_stsel) == 23
    assert len(pc['snsel_e.mes']) == 45 and p_snsel[:45] == pc['snsel_e.mes'] and len(p_snsel) == 63
    assert all(not s for s in p_snsel[45:50])
    assert len(pc['narration_e.mes']) == 204 and p_narr[:204] == pc['narration_e.mes'] and len(p_narr) == 276
    assert len(pc['loading_e.mes']) == 92

    out, notes = {}, []
    # stsel: index = PC row
    s = list(pc['stsel_e.mes']) + [b''] * (ROWS - VAN_ROWS)
    for r in range(18, 24):
        s[r] = p_stsel[r - 1]
    out['stsel_e.mes'] = s
    # snsel: index = PC scenario id
    s = list(pc['snsel_e.mes']) + [b''] * (64 - VAN_SCN)
    for sc in NEW_SCN:
        s[sc] = p_snsel[sc - 1]
        for bad, good in SNSEL_FIX.get(sc, ()):
            assert s[sc].count(bad) == 1, (sc, bad)
            s[sc] = s[sc].replace(bad, good)
    out['snsel_e.mes'] = s
    # narration: index = row*12 + chapter*2 + page
    s = list(pc['narration_e.mes']) + [b''] * (ROWS * 12 - 204)
    for r in range(18, 24):
        for k in range(12):
            s[r * 12 + k] = p_narr[(r - 1) * 12 + k]
    out['narration_e.mes'] = s
    # loading: 92 + (PC scenario - 51)
    musou = ps2_musou()
    first = {}
    for r in range(17, 23):
        for c, sc in enumerate(musou[r]):
            if sc >= 50 and sc not in first:
                first[sc] = (r, c)
    override = {}
    if loading_src:
        texts = mes.read_text(loading_src)        # headers 0..n-1 must be dense: use 0-63, 51-63 used
        override = {i: t for i, t in enumerate(texts) if i in NEW_SCN and t}
    s = list(pc['loading_e.mes'])
    new_loading = [b''] * 64
    for sc in NEW_SCN:
        ps2 = sc - 1
        if sc in override:
            t, src = override[sc], 'hand-written (%s)' % os.path.basename(loading_src)
        else:
            r, c = first[ps2]
            t = p_narr[r * 12 + c * 2 + (loading_page - 1)]
            src = 'derived: PS2 narration %d = PS2 row %d (%s) chapter %d page %d' % (
                r * 12 + c * 2 + loading_page - 1, r, ROW_NAME[r + 1], c + 1, loading_page)
        s.append(t)
        new_loading[sc] = t
        notes.append((sc, LOADING_BASE + sc - 51, src))
    out['loading_e.mes'] = s

    for n, strings in out.items():
        check_stock(n, strings, pc[n])
        longest = max(len(x) for x in strings)
        if longest > CAPS[n]:
            raise SystemExit('%s: a string of %d bytes exceeds the %d glyph cap' % (n, longest, CAPS[n]))
    assert len(out['stsel_e.mes']) == 24 and len(out['snsel_e.mes']) == 64
    assert len(out['narration_e.mes']) == 288 and len(out['loading_e.mes']) == 105
    return out, notes, new_loading


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--loading-src', help='mes text file with hand-written loading pages (=== 51 .. === 63)')
    ap.add_argument('--loading-page', type=int, choices=(1, 2), default=2,
                    help='narration page used for derived loading text (default 2)')
    a = ap.parse_args()
    out, notes, new_loading = build(a.loading_src, a.loading_page)
    mods = os.path.join(a.out, 'mods', 'ui')
    src = os.path.join(a.out, 'src')
    os.makedirs(src, exist_ok=True)
    for n, strings in out.items():
        d = mes.save(os.path.join(mods, n), strings)
        assert mes.parse(d) == [bytes(x) for x in strings]
        mes.write_text(os.path.join(src, n[:-4] + '.txt'), strings)
        print('wrote mods/ui/%-16s %3d entries %6d bytes' % (n, len(strings), len(d)))
    # Loading pages alone, in the --loading-src form (headers 0-63, 51-63 filled), plus where each came from.
    mes.write_text(os.path.join(src, 'loading_new.txt'), new_loading)
    with open(os.path.join(src, 'loading_new_sources.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('PC scenario -> loading_e.mes entry: source of the text\n')
        for sc, idx, how in notes:
            f.write('%d -> %d: %s\n' % (sc, idx, how))
    print('wrote src/*.txt, src/loading_new.txt, src/loading_new_sources.txt')


if __name__ == '__main__':
    main()
