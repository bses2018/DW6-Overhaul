"""PS2 logical movie id -> LINKMOV archive entry, checks, and the new-row movie manifest.

The PS2 movie player (SLUS_217.74, call site 0x17D16C) turns a logical movie id into
an archive handle. Type is chosen inline (0x02000000 = LINKMOV0, archive type 6;
0x01000000 = LINKMOV1, type 7, decoded by 0x146B10). The entry comes from 0x17E810:

    id   0-2    LINKMOV0[id]        archive   0-2
    id   3-102  LINKMOV1[id - 3]    archive 116-215
    id 103-192  LINKMOV0[id - 100]  archive   3-92
    id 193-232  LINKMOV1[id - 93]   archive 216-255
    id 233-255  LINKMOV0[id - 140]  archive  93-115
    (id 256 falls through to LINKMOV1[0]; LINKMOV1[140] = archive 256 is unreachable)

"archive n" = LINKMOV0[n] for n < 116, else LINKMOV1[n - 116] (movies.py numbering).
Logical ids 0-191 are the PC movie ids.

Checks (all static):
  1. kNewMov* in src/game/ps2content.cpp == PS2 Musou movie tables rows 17-22;
  2. PC Musou movie tables rows 0-16 == PS2 rows 0-16 (same logical ids on both);
  3. movie_match.json content pairs vs the mapping;
  4. PC duration vs PS2 duration of the mapped entry, for all 192 PC movies
     (needs ffprobe; skipped if not given).
Writes <out dir>/manifest.json, manifest.csv and convert_map.txt (input for
convert_movies.sh: "<archive index> <pc id>" for the 60 movies rows 18-23 play).

usage: python -I movie_ids.py <repo root> <out dir> [ffprobe.exe]
       python -I movie_ids.py maps <SLUS_217.74> <out dir>
           only the two convert maps (convert_map.txt, convert_map_battle.txt), from the ELF alone
"""
import csv
import json
import os
import re
import struct
import subprocess
import sys

N_L0, N_L1 = 116, 141

# PS2 ELF file offsets of the Musou movie flow tables (rows 0-22, 6 chapters).
PS2_PRE, PS2_MID, PS2_POST, PS2_END = 0x2AFDA0, 0x2AFE30, 0x2AFF50, 0x2B0070
PS2_ROWS = 23
# PC exe VAs (u8, 17 rows, 0xC1 = none).
PC_PRE, PC_MID, PC_POST, PC_END = 0x716C30, 0x716C98, 0x716D00, 0x716D68
PC_ROWS = 17
NONE = None

ROW_CHAR = {18: 'Cao Pi', 19: 'Zhang He', 20: 'Ling Tong', 21: 'Taishi Ci', 22: 'Ma Chao', 23: 'Yue Ying'}


def logical_to_archive(i):
    """Logical movie id -> (archive file, entry, archive index). Mirrors 0x17D16C/0x17E810."""
    if i < 3:
        return 0, i, i
    if i < 103:
        return 1, i - 3, N_L0 + i - 3
    if i < 193:
        return 0, i - 100, i - 100
    if i < 233:
        return 1, i - 93, N_L0 + i - 93
    if i < 256:
        return 0, i - 140, i - 140
    return 1, 0, N_L0  # fall-through in 0x17E810


# Logical ids 253-255 (archive 113-115) are not in the Musou tables; the Tong Gate battle plays them
# (254 = the flood). Their map, convert_map_battle.txt, was hand-written before convert_maps() existed.
BATTLE_MOVIES = (253, 254, 255)


def convert_maps(elf):
    """([(archive, pc id)] for the new Musou rows 18-23, [(archive, pc id)] for the Tong Gate battle movies),
    the contents of convert_map.txt and convert_map_battle.txt. Needs only the PS2 ELF (no ffprobe,
    movie_match.json or ps2content.cpp, which main() uses for its checks)."""
    pre, mid, post, end = ps2_tables(elf)
    used = set()
    for r in range(17, 23):
        for t in (pre, mid, post):
            used.update(v for v in t[r] if v is not NONE)
        used.add(end[r])
    musou = [(logical_to_archive(i)[2], i) for i in range(192, 256) if i in used]
    return musou, [(logical_to_archive(i)[2], i) for i in BATTLE_MOVIES]


def write_maps(elf, out):
    """Write convert_map.txt + convert_map_battle.txt ("<archive> <pc id>" lines) into out."""
    musou, battle = convert_maps(elf)
    os.makedirs(out, exist_ok=True)
    for name, pairs in (('convert_map.txt', musou), ('convert_map_battle.txt', battle)):
        with open(os.path.join(out, name), 'w', newline='\n') as fo:
            for a, i in pairs:
                fo.write('%d %d\n' % (a, i))
    return musou, battle


def ps2_tables(elf):
    d = open(elf, 'rb').read()
    pre = [[d[PS2_PRE + r * 6 + c] for c in range(6)] for r in range(PS2_ROWS)]

    def u16(base):
        out = []
        for r in range(PS2_ROWS):
            row = []
            for c in range(6):
                v = struct.unpack_from('<H', d, base + (r * 6 + c) * 2)[0]
                row.append(NONE if v == 0x100 else v)
            out.append(row)
        return out
    return pre, u16(PS2_MID), u16(PS2_POST), [d[PS2_END + r] for r in range(PS2_ROWS)]


def pc_tables(exe):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 're'))
    import pe_read  # noqa: E402
    img = pe_read.load(exe)

    def grid(va):
        b = pe_read.read(img, va, PC_ROWS * 6)
        return [[NONE if b[r * 6 + c] == 0xC1 else b[r * 6 + c] for c in range(6)] for r in range(PC_ROWS)]
    e = pe_read.read(img, PC_END, PC_ROWS)
    return grid(PC_PRE), grid(PC_MID), grid(PC_POST), [NONE if x == 0xC1 else x for x in e]


def src_tables(cpp):
    s = open(cpp, encoding='utf-8').read()

    def arr(name):
        m = re.search(r'%s\[[^\]]*\](?:\[[^\]]*\])?\s*=\s*\{(.*?)\};' % name, s, re.S)
        vals = [NONE if t == 'N' else int(t) for t in re.findall(r'\b(N|\d+)\b', m.group(1))]
        return vals
    g = lambda v: [v[r * 6:r * 6 + 6] for r in range(6)]  # noqa: E731
    return g(arr('kNewMovPre')), g(arr('kNewMovMid')), g(arr('kNewMovPost')), arr('kNewMovEnd')


def probe_dur(ffprobe, path):
    r = subprocess.run([ffprobe, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def main():
    if len(sys.argv) == 4 and sys.argv[1] == 'maps':     # movie_ids.py maps <SLUS_217.74> <out dir>
        musou, battle = write_maps(sys.argv[2], sys.argv[3])
        print('convert_map.txt: %d movies (%d-%d); convert_map_battle.txt: %s'
              % (len(musou), musou[0][1], musou[-1][1], ', '.join(str(i) for _a, i in battle)))
        return 0
    root, out = sys.argv[1:3]
    ffprobe = sys.argv[3] if len(sys.argv) > 3 else None
    ok = True
    pre, mid, post, end = ps2_tables(os.path.join(root, 'extracted/ps2_disc/SLUS_217.74'))
    durs = [float(l.split()[2]) for l in open(os.path.join(root, 'extracted/lists/ps2_movies.txt'))]
    assert len(durs) == N_L0 + N_L1

    # 1. source tables vs PS2 rows 17-22
    spre, smid, spost, send = src_tables(os.path.join(root, 'src/game/ps2content.cpp'))
    for name, a, b in (('pre', spre, pre[17:23]), ('mid', smid, mid[17:23]), ('post', spost, post[17:23])):
        same = a == b
        ok &= same
        print('kNewMov%-4s == PS2 rows 17-22: %s' % (name.capitalize(), same))
    same = send == end[17:23]
    ok &= same
    print('kNewMovEnd  == PS2 rows 17-22: %s' % same)

    # 2. PC vanilla rows 0-16 vs PS2 rows 0-16
    pc_exe = os.path.join(root, 'DW6 PC/DW6_WIN.exe')
    if os.path.exists(pc_exe):
        cpre, cmid, cpost, cend = pc_tables(pc_exe)
        for name, a, b in (('pre', cpre, pre[:17]), ('mid', cmid, mid[:17]), ('post', cpost, post[:17]),
                           ('end', cend, end[:17])):
            print('PC %-4s rows 0-16 == PS2 rows 0-16: %s' % (name, a == b))
            ok &= a == b

    # 3. content matcher vs mapping
    mm = json.load(open(os.path.join(root, 'extracted/lists/movie_match.json')))
    agree = [int(k) for k, (j, _s) in mm['pc_to_ps2'].items() if logical_to_archive(int(k))[2] == j]
    disagree = {int(k): j for k, (j, _s) in mm['pc_to_ps2'].items() if logical_to_archive(int(k))[2] != j}
    print('matcher pairs agreeing with mapping: %d/%d; disagree (pc: matcher archive / mapped archive): %s'
          % (len(agree), len(mm['pc_to_ps2']), {k: (v, logical_to_archive(k)[2]) for k, v in disagree.items()}))
    um = sorted(logical_to_archive(i)[2] for i in mm['pc_unmatched'])
    scattered = [j for j in mm['ps2_only'] if j in um]
    print('PC unmatched -> mapped archives:', um, '; all in matcher ps2_only:', scattered == um)
    used = {logical_to_archive(i)[2] for i in range(192)}
    print('archives used by PC ids 0-191: %d distinct' % len(used))
    new_arch = sorted(set(range(N_L0 + N_L1)) - used)
    print('archives with no PC movie (%d): %s' % (len(new_arch), new_arch))

    # 4. durations
    if ffprobe:
        worst = []
        for i in range(192):
            pd = probe_dur(ffprobe, os.path.join(root, 'DW6 PC/movie/movie%03d.wmv' % i))
            a = logical_to_archive(i)[2]
            if pd is not None:
                worst.append((abs(pd - durs[a]), i, a, pd, durs[a]))
        worst.sort(reverse=True)
        print('PC vs mapped PS2 duration, worst 8 |d| (s, pc id, archive, pc dur, ps2 dur):')
        for w in worst[:8]:
            print('  %.2f  %3d  %3d  %.2f  %.2f' % w)
        print('  within 0.5 s: %d/%d' % (sum(1 for w in worst if w[0] < 0.5), len(worst)))

    # manifest: every logical id >= 192 plus where the Musou tables use it
    uses = {}
    slots = (('pre', pre), ('mid', mid), ('post', post))
    for r in range(17, 23):
        for name, t in slots:
            for c in range(6):
                if t[r][c] is not NONE:
                    uses.setdefault(t[r][c], []).append((r, c, name))
        uses.setdefault(end[r], []).append((r, None, 'end'))
    rows = []
    for lid in range(192, 256):
        f, e, a = logical_to_archive(lid)
        u = uses.get(lid, [])
        rows.append({
            'pc_id': lid, 'file': 'movie%03d.wmv' % lid if u else '',
            'ps2_archive': a, 'ps2_source': 'LINKMOV%d[%d]' % (f, e), 'duration_s': durs[a],
            'uses': [{'pc_row': r + 1, 'ps2_row': r, 'char': ROW_CHAR[r + 1],
                      'chapter': (c + 1) if c is not None else None, 'slot': s} for r, c, s in u]})
    rows.append({'pc_id': None, 'file': '', 'ps2_archive': 256, 'ps2_source': 'LINKMOV1[140]',
                 'duration_s': durs[256], 'uses': [], 'note': 'no logical id reaches it'})
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
    with open(os.path.join(out, 'manifest.csv'), 'w', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['pc_id', 'file', 'ps2_archive', 'ps2_source', 'duration_s', 'pc_row', 'char', 'chapter', 'slot'])
        for m in rows:
            for u in m['uses'] or [None]:
                w.writerow([m['pc_id'], m['file'], m['ps2_archive'], m['ps2_source'], m['duration_s'],
                            u and u['pc_row'], u and u['char'], u and u['chapter'], u and u['slot']])
    need = [m for m in rows if m['uses']]
    # input for convert_movies.sh: "<archive index> <pc id>" per movie the new rows play
    with open(os.path.join(out, 'convert_map.txt'), 'w', newline='\n') as fo:
        for m in need:
            fo.write('%d %d\n' % (m['ps2_archive'], m['pc_id']))
    print('manifest: %d ids used by rows 18-23 (%d-%d); unused new ids: %s'
          % (len(need), need[0]['pc_id'], need[-1]['pc_id'],
             [(m['pc_id'], m['ps2_archive']) for m in rows if not m['uses']]))
    print('ALL CHECKS OK' if ok else 'CHECK FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
