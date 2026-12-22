#!/usr/bin/env python3
"""Extract every Direct3D 9 shader embedded in DW6 files.

Scans files for shader version tokens followed by a CTAB comment, walks the
token stream to the END token, and writes each blob as
    <out>/0xCRC32.<ps|vs>_M_m.cso      (RenoDX naming: CRC32 of the bytecode)
    <out>/0xCRC32.<ps|vs>_M_m.asm      (fxc /dumpbin disassembly, if fxc found)
plus index.csv: hash, profile, size, source file, offset, constant names.

Usage: dump_shaders.py OUT_DIR FILE_OR_DIR [...]
"""
import csv
import glob
import os
import re
import struct
import subprocess
import sys
import zlib

END = 0x0000FFFF
COMMENT = 0xFFFE


def find_fxc():
    for p in sorted(glob.glob(r'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\fxc.exe'), reverse=True):
        return p
    return None


def parse_blob(d, off):
    """Return length in bytes of the shader starting at off, or None."""
    n = len(d)
    ver = struct.unpack_from('<I', d, off)[0]
    major = (ver >> 8) & 0xFF
    if (ver >> 16) not in (0xFFFF, 0xFFFE) or major not in (1, 2, 3):
        return None
    p = off + 4
    while p + 4 <= n:
        tok = struct.unpack_from('<I', d, p)[0]
        if tok == END:
            return p + 4 - off
        op = tok & 0xFFFF
        if op == COMMENT:
            p += 4 + ((tok >> 16) & 0x7FFF) * 4
        else:
            if major < 2:
                return None  # SM1 has no length field; DW6 doesn't use it
            p += 4 + ((tok >> 24) & 0x0F) * 4
        if p - off > 0x40000:
            return None
    return None


def ctab_names(blob):
    i = blob.find(b'CTAB')
    if i < 0:
        return []
    return sorted(set(n.decode() for n in re.findall(rb'([gs]_[A-Za-z0-9_]{2,40})\x00', blob[i:])))


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    files = []
    for a in sys.argv[2:]:
        if os.path.isdir(a):
            for root, _, fs in os.walk(a):
                files += [os.path.join(root, f) for f in fs]
        else:
            files.append(a)
    fxc = find_fxc()
    rows, seen = [], {}
    for path in files:
        d = open(path, 'rb').read()
        if b'CTAB' not in d:
            continue
        for m in re.finditer(rb'[\x00\x01][\x02\x03][\xfe\xff]\xff\xfe\xff', d):
            off = m.start()
            ln = parse_blob(d, off)
            if not ln:
                continue
            blob = d[off:off + ln]
            crc = zlib.crc32(blob) & 0xFFFFFFFF
            ver = struct.unpack_from('<I', blob, 0)[0]
            prof = ('ps' if ver >> 16 == 0xFFFF else 'vs') + f'_{(ver >> 8) & 0xFF}_{ver & 0xFF}'
            name = f'0x{crc:08X}.{prof}'
            rows.append((f'0x{crc:08X}', prof, ln, os.path.relpath(path).replace('\\', '/'), hex(off),
                         ' '.join(ctab_names(blob))))
            if name in seen:
                continue
            seen[name] = True
            cso = os.path.join(out, name + '.cso')
            open(cso, 'wb').write(blob)
            if fxc:
                r = subprocess.run([fxc, '/nologo', '/dumpbin', cso], capture_output=True, text=True)
                open(os.path.join(out, name + '.asm'), 'w').write(r.stdout or r.stderr)
    with open(os.path.join(out, 'index.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['hash', 'profile', 'size', 'source', 'offset', 'constants'])
        w.writerows(rows)
    print(f'{len(rows)} shader instances, {len(seen)} unique, fxc={"yes" if fxc else "no"}')


if __name__ == '__main__':
    main()
