#!/usr/bin/env python3
"""Unpack PS2 'LINK' sub-containers (and the headerless TBL/OFS/SEC packs) to loose files.

LINK layout (little-endian):
    char magic[4] = "LINK"
    u32  count
    u32  unit            // 0x10: offsets are stored in units of this many bytes
    u32  0
    struct { u32 offset_units, size_bytes; } entries[count]
    // data: entry k lives at offset_units * unit, sub-files are 16-byte aligned

In the KSEF subset containers (entries 1177-1345) sub-file 0 is an id list:
u16 n, u16 pool_id[n]; the pool is entry 1175. Sub-file k+1 is byte-identical to
pool entry pool_id[k] (checked for 1177/1178; 1330 matches 66 of 117, see census doc).

Usage:
  python -I link_unpack.py <entry-id | file> [...] -o OUTDIR [--any]
    --any   also unpack TBL / OFS / SEC packs (see ps2fmt.py / census.py)
Writes OUTDIR/<stem>/<kk>.<magic> and prints one line per sub-file.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps2fmt as P  # noqa: E402
import census  # noqa: E402


def ext(b):
    m = P.magic(b)
    if m.startswith('n') or m == 'short':
        return 'bin'
    return m.strip().lower() or 'bin'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', nargs='+')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--any', action='store_true')
    a = ap.parse_args()
    for s in a.src:
        if s.isdigit():
            d, stem = P.load(int(s)), '%04d' % int(s)
        else:
            d, stem = open(s, 'rb').read(), os.path.splitext(os.path.basename(s))[0]
        kind, ch = ('LINK', P.parse_link(d))
        if not ch and a.any:
            kind, ch = census.container(d)
            if kind == 'STR':
                ch = None
        if not ch:
            print(stem, 'not a LINK' + ('' if a.any else ' (try --any)'))
            continue
        od = os.path.join(a.out, stem)
        os.makedirs(od, exist_ok=True)
        for k, (o, n) in enumerate(ch):
            b = d[o:o + n]
            p = os.path.join(od, '%03d.%s' % (k, ext(b)))
            with open(p, 'wb') as f:
                f.write(b)
            print(stem, kind, k, hex(o), n, P.magic(b))


if __name__ == '__main__':
    main()
