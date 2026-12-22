"""Check converted scenario files against the PC scenario format.

    python -I check_port.py [FILE ...]      default: extracted/port/scenario/*.bin

For each file: 11 sections, 4-byte aligned; fixed sizes 108/4608/100/16/16 as in every PC
file; sec 5 parses with the PC opcode tables only and rebuilds byte-exact; sec 6/8 string
tables rebuild; message/dialogue indexes in range; unit ids < 467.  Also prints the PC
size range of each section for comparison.
"""
import sys as _sys
_sys.dont_write_bytecode = True  # keep other tool folders free of __pycache__
import glob
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scnfmt as F  # noqa: E402
import ps2map as M  # noqa: E402


def check(data):
    errs = []
    S = F.split(data)
    tab = F.section_table(data)
    if any(o % 4 for o, z in tab):
        errs.append('unaligned section')
    if [len(S[k]) for k in (0, 1, 2, 7, 9)] != [108, 4608, 100, 16, 16]:
        errs.append('fixed section sizes differ')
    ev = F.parse_events(S[5], ps2=False)
    if F.build_events(ev) != S[5]:
        errs.append('sec5 rebuild differs')
    n6, n8 = len(F.parse_strtab(S[6])), len(F.parse_strtab(S[8]))
    for e in ev:
        for a in e.actA + e.actB:
            if ('A', a[0]) in M.MSG_ARGS and not 0 <= a[M.MSG_ARGS[('A', a[0])]] < n6:
                errs.append('ev %d message index %s' % (e.id, a))
            if ('A', a[0]) in M.DLG_ARGS and not 0 <= a[M.DLG_ARGS[('A', a[0])]] < n8:
                errs.append('ev %d dialogue index %s' % (e.id, a))
            for p in M.UNIT_ARGS.get(('A', a[0]), []):
                if not -1 <= a[p] < M.PC_UNIT_COUNT:
                    errs.append('ev %d unit %s' % (e.id, a))
    for r in range(36):
        w = struct.unpack_from('<32i', S[1], r * 128)
        for k in M.SEC1_UNIT_DWORDS:
            if not -1 <= w[k] < M.PC_UNIT_COUNT:
                errs.append('sec1 record %d unit %d' % (r, w[k]))
    return errs, [len(s) for s in S], len(ev), n6, n8


def main():
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(M.ROOT, 'extracted', 'port', 'scenario', '*.bin')))
    lo = [min(len(F.split(F.load_pc(s))[k]) for s in range(50)) for k in range(11)]
    hi = [max(len(F.split(F.load_pc(s))[k]) for s in range(50)) for k in range(11)]
    print('PC 0-49 section sizes: ' + ' '.join('%d-%d' % (a, b) for a, b in zip(lo, hi)))
    bad = 0
    for f in files:
        errs, sizes, nev, n6, n8 = check(open(f, 'rb').read())
        print('%-26s %s  sizes %s  events %d msgs %d dlg %d' % (
            os.path.basename(f), 'OK ' if not errs else 'BAD', ' '.join(map(str, sizes)), nev, n6, n8))
        for e in errs:
            print('    ', e)
        bad += bool(errs)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
