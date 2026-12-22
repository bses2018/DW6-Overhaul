"""Dump the PC and PS2 officer weapon-name tables and write the patch list for the six new movesets.

    python -I tools/ui/weapon_names.py [--all]   -> extracted/port/ui/weapon_names.csv

PC  DW6_WIN.exe  .data pointer table at VA 0x750558: char *name[row], row = WeaponData row = 3*char + variant
    (123 officer rows). Readers: 0x5692a3 (FUN_00569100), 0x56ee2e (FUN_0056ec90), 0x570742 (FUN_00570580,
    the weapon card), 0x5e9472 (FUN_005e9320), 0x5f429b (FUN_005f4160). Strings are drawn with the font,
    no texture holds weapon names.
PS2 SLUS_217.74  pointer table at file 0x27a220 (VA 0x379a20), same layout; file offset = VA - 0xff800.
Only the 18 rows of characters 20/22/23/27/30/40 differ. Reads the exe read-only.
"""
import csv
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 're'))
import pe_read  # noqa: E402

PC_EXE = os.path.join(os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC'), 'DW6_WIN.exe')
PS2_ELF = os.path.join(ROOT, 'extracted', 'ps2_disc', 'SLUS_217.74')
PC_TABLE, PS2_TABLE, PS2_DELTA, ROWS = 0x750558, 0x27a220, 0xff800, 123


def main():
    img = pe_read.load(PC_EXE)
    elf = open(PS2_ELF, 'rb').read()

    def pc(k):
        va = struct.unpack('<I', pe_read.read(img, PC_TABLE + 4 * k, 4))[0]
        b = pe_read.read(img, va, 96)
        return va, b[:b.index(b'\0')].decode('latin-1')

    def ps2(k):
        o = struct.unpack_from('<I', elf, PS2_TABLE + 4 * k)[0] - PS2_DELTA
        return elf[o:elf.index(b'\0', o)].decode('latin-1')

    out = os.path.join(ROOT, 'extracted', 'port', 'ui', 'weapon_names.csv')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['row', 'char', 'variant', 'slot_va', 'pc_string_va', 'pc_name', 'ps2_name'])
        for k in range(ROWS):
            sva, a = pc(k)
            b = ps2(k)
            if a != b or '--all' in sys.argv:
                w.writerow([k, k // 3, k % 3, '0x%06x' % (PC_TABLE + 4 * k), '0x%06x' % sva, a, b])
                print(k, k // 3, k % 3, '0x%06x' % (PC_TABLE + 4 * k), repr(a), '->', repr(b))
    print('wrote', os.path.relpath(out, ROOT))


if __name__ == '__main__':
    main()
