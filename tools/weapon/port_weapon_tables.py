"""Port the weapon tables of the six new PS2 movesets onto the PC tables (static, stdlib only).

    python -I port_weapon_tables.py [--chars 30,20,...] [--fx-sub N] [--out DIR]

Inputs (read only):
    extracted/pc/action/weapon/model/WeaponData.bin        (174 x 16 B, row = family*3 + variant)
    extracted/pc/action/weapon/model/WeaponModelData.bin   (193 x 32 B, row = weapon model id)
    extracted/pc/action/unit/motion/BulletData.bin         (256 x 96 B, row = bullet id)
    PS2 entries 14 (WeaponData), 15 (WeaponModelData), 919 (BulletData) via tools/ps2/ps2fmt.py

Outputs (default extracted/port/weapon/):
    WeaponData.bin, WeaponModelData.bin, BulletData.bin   patched copies of the PC files
    bullet_remap.csv                                        PS2 bullet id -> PC bullet id for sec1 +0x28/+0x2B

What is changed (see docs/re/weapons_hits_effects.md):
  * WeaponData rows family*3..+2: bytes 0-2 (model ids, grip class) from PS2; byte 3 kept from PC
    (PS2 changes byte 3 for every row in the table, so it is a global PS2 balance value).
  * WeaponModelData rows for the PS2 model ids of each character (the hit / trail box).
  * BulletData: every bullet row a new PS2 set references that is not identical to the PC row
    (ignoring the effect byte) is copied in. Rows that no PC motion set references keep their id;
    rows that collide with a PC bullet are moved to a free PC row and listed in bullet_remap.csv.
    The effect byte +0x51 is converted PS2 -> PC (PC = PS2 - 3); PS2 effects with no PC
    counterpart (PS2 effect id >= 294, i.e. byte >= 0xAA) become 0xFF (no effect) or --fx-sub.
"""
import glob
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402

PC = os.path.join(ROOT, 'extracted', 'pc')
CHARS = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
SET_B = 222   # PS2 motion set B (player) entry = 222 + k
SET_A = 157   # PS2 motion set A entry = 157 + k
FX_SHIFT = 3  # PS2 bullet effect byte = PC + 3 in 146 of 153 otherwise-identical rows
PC_FX_MAX = 0xA6  # FUN_004fc1b0 spawns the bullet effect only if byte < 0xA7 (effect 0x7C + byte)


def sections(d):
    n, = struct.unpack_from('<I', d, 0)
    sizes = struct.unpack_from('<%dI' % n, d, 4)
    off, out = ((n + 4) & ~3) * 4, []
    for s in sizes:
        out.append(d[off:off + s])
        off += s
    return out


def bullet_refs(sec1):
    refs = set()
    for i in range(192):
        for o in (0x28, 0x2B):
            b = sec1[i * 64 + o]
            if b != 0xFF:
                refs.add(b)
    return refs


def main():
    args = sys.argv[1:]
    out = os.path.join(ROOT, 'extracted', 'port', 'weapon')
    chars = sorted(CHARS)
    fx_sub = 0xFF
    if '--out' in args:
        out = args[args.index('--out') + 1]
    if '--chars' in args:
        chars = [int(x) for x in args[args.index('--chars') + 1].split(',')]
    if '--fx-sub' in args:
        fx_sub = int(args[args.index('--fx-sub') + 1], 0)
    os.makedirs(out, exist_ok=True)

    wd = bytearray(open(os.path.join(PC, 'action', 'weapon', 'model', 'WeaponData.bin'), 'rb').read())
    wmd = bytearray(open(os.path.join(PC, 'action', 'weapon', 'model', 'WeaponModelData.bin'), 'rb').read())
    bd = bytearray(open(os.path.join(PC, 'action', 'unit', 'motion', 'BulletData.bin'), 'rb').read())
    p_wd, p_wmd, p_bd = ps2fmt.load(14), ps2fmt.load(15), ps2fmt.load(919)

    # 1. WeaponData + WeaponModelData
    for k in chars:
        ids = set()
        for v in range(3):
            r = k * 3 + v
            old = bytes(wd[r * 16:r * 16 + 4])
            wd[r * 16:r * 16 + 3] = p_wd[r * 16:r * 16 + 3]
            print('%-9s WeaponData row %3d: %s -> %s' % (CHARS.get(k, k), r, old.hex(' '), bytes(wd[r * 16:r * 16 + 4]).hex(' ')))
            for b in p_wd[r * 16:r * 16 + 2]:
                if b != 0xFF:
                    ids.add(b)
        for m in sorted(ids):
            a = struct.unpack_from('<6f', wmd, m * 32)
            wmd[m * 32:m * 32 + 32] = p_wmd[m * 32:m * 32 + 32]
            b = struct.unpack_from('<6f', wmd, m * 32)
            print('          WeaponModelData %3d: %s -> %s' % (m, ' '.join('%g' % x for x in a), ' '.join('%g' % x for x in b)))

    # 2. BulletData
    pc_used = set()
    for f in glob.glob(os.path.join(PC, 'action', 'unit', 'motion', '[0-9][0-9]*.bin')):
        k = int(os.path.basename(f)[:2])
        if k in chars:
            continue  # this set's PC tables are being replaced by the PS2 ones
        s = sections(open(f, 'rb').read())
        if len(s) > 1 and len(s[1]) >= 0x3000:
            pc_used |= bullet_refs(s[1])
    new_refs = set()
    for k in chars:
        for base in (SET_B, SET_A):
            new_refs |= bullet_refs(sections(ps2fmt.load(base + k))[1])
    # Rows the exe fires by fixed id (docs/re/port_preflight.md): never reuse or overwrite them.
    # 7: FUN_004fd640 damage area every 10 ticks; 8: archers' special arrows (FUN_0051f600/0051e240).
    exe_fixed = set(range(0, 4)) | set(range(6, 11)) | {0x12, 0x14, 0x4A, 0x51} | set(range(0xF0, 0x100))
    # Rows below 0x30 hold the crossbow and Sun Shang Xiang arrow rows (10-31); keep clear of them too.
    free = [i for i in range(0x30, 256) if i not in pc_used and i not in new_refs and i not in exe_fixed]
    remap = []

    def strip_fx(row):
        row = bytearray(row)
        row[0x51] = 0
        return bytes(row)

    for b in sorted(new_refs):
        pc_row, ps_row = bytes(bd[b * 96:b * 96 + 96]), p_bd[b * 96:b * 96 + 96]
        if strip_fx(pc_row) == strip_fx(ps_row):
            continue  # same bullet on PC; its PC effect byte is already right
        dst = b
        if b in pc_used or b in exe_fixed:
            dst = free.pop(0)
        row = bytearray(ps_row)
        fx = row[0x51]
        if fx != 0xFF:
            pcfx = fx - FX_SHIFT
            row[0x51] = pcfx if 0 <= pcfx <= PC_FX_MAX else fx_sub
        bd[dst * 96:dst * 96 + 96] = row
        remap.append((b, dst, fx, row[0x51], 'moved' if dst != b else 'same id'))
        print('BulletData PS2 %3d -> PC %3d  fx PS2 %#04x -> PC %#04x  (%s)' % (b, dst, fx, row[0x51], remap[-1][4]))

    open(os.path.join(out, 'WeaponData.bin'), 'wb').write(wd)
    open(os.path.join(out, 'WeaponModelData.bin'), 'wb').write(wmd)
    open(os.path.join(out, 'BulletData.bin'), 'wb').write(bd)
    with open(os.path.join(out, 'bullet_remap.csv'), 'w') as f:
        f.write('ps2_bullet,pc_bullet,ps2_fx,pc_fx,note\n')
        for r in remap:
            f.write('%d,%d,%#04x,%#04x,%s\n' % r)
    print('wrote', out)


if __name__ == '__main__':
    main()
