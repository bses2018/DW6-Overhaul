"""Assemble the PS2 weapon kits as loose-file trees (static, stdlib only).

    python -I build_kits.py [--out extracted/port/weapon_kits] [--no-motion]

Each kit mirrors the archive paths the loose loader serves (src/game/loose_files.cpp: <game>\\mods\\<path>
replaces the LINKDATA entry with that path):

  <out>/<Name>/mods/action/weapon/model/W0NN_<name>0.g1m/.g1t   converted PS2 model + texture (all six)
  <out>/<Name>/banks/NN<Name>_sec3|_sec4/slotNNN.g1a             weapon-object animation banks (Zhang He, Ling
                                                                 Tong, Yue Ying), for tools/moveset/build_container
  <out>/<Name>/tables/NN_sec01_weapon.bin                        sec0+sec1 re-ported WITH the PS2 weapon-object
                                                                 refs (+0x14/+0x18), plus slot 0 for the live
                                                                 records that have none (default_weapon_slot);
                                                                 otherwise identical to
                                                                 extracted/port/moveset/NN_sec01.bin
  <out>/<Name>/mods/action/unit/motion/NN<Name>.bin              full motion container: those tables, the
                                                                 animation port's sec2 (extracted/port/motion/
                                                                 NN<Name>_sec2) and the weapon banks
  <out>/<Name>/mods/action/unit/motion/NN<Name>.bin2             stock select-screen file + weapon slot 0 (rec 0
                                                                 +0x14/+0x18 = 0), as stock flexible weapons do
  <out>/_tables/mods/action/weapon/model/WeaponData.bin, WeaponModelData.bin,
  <out>/_tables/mods/action/unit/motion/BulletData.bin            the all-six tables (extracted/port/weapon/)

Inputs are the outputs of g1m_write.py / g1m_skinned.py / g1t_write.py in extracted/port/weapon/g1m and
extracted/port/weapon/banks (see docs/formats/g1m_skinned_weapon.md for the commands).
"""
import hashlib
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'moveset'))
PORT = os.path.join(ROOT, 'extracted', 'port')
G1M_DIR = os.path.join(PORT, 'weapon', 'g1m')
BANK_DIR = os.path.join(PORT, 'weapon', 'banks')
PC_MOTION = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'motion')

KITS = [  # name, k, model file, motion file stem, flexible
    ('MaChao', 30, 'W093_Bachou0', '30Bachou', False),
    ('CaoPi', 22, 'W069_Souhi0', '22Souhi', False),
    ('TaishiCi', 23, 'W072_Taishiji0', '23Taishiji', False),
    ('ZhangHe', 20, 'W063_Choukou0', '20Choukou', True),
    ('LingTong', 27, 'W084_Ryoutou0', '27Ryoutou', True),
    ('YueYing', 40, 'W123_Getsuei0', '40Getsuei', True),
]
MODEL_DIR = ('mods', 'action', 'weapon', 'model')
MOTION_DIR = ('mods', 'action', 'unit', 'motion')


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    return dst


def copytree(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def containers(d):
    n, = struct.unpack_from('<I', d, 0)
    sz = struct.unpack_from('<%dI' % n, d, 4)
    off = ((n + 4) & ~3) * 4
    out = []
    for s in sz:
        out.append(d[off:off + s])
        off += s
    return out


STOCK_NONE = {0x7E, 0x7F, 0x80}   # the only live records 15Chousen/38Shinki leave at 0x1FF


def default_weapon_slot(sec0, banks):
    """Live sec0 records (animation slot != 0x1FF) whose +0x14/+0x18 is 0x1FF get weapon slot 0, when that bank has
    slot 0. These are the records the moveset port restores from the PC clone (0x1D-0x24, 0x2A-0x2E, 0x32-0x37,
    0x54-0x5F, 0x12E, 0x133, ...; PS2 clears them). Stock flexible weapons (Diao Chan, Zhen Ji) point exactly these
    records at slot 0, and leave 0x1FF only in 0x7E-0x80; without it the weapon would keep its bind pose there
    (Ling Tong: a straight 276-unit staff) if the engine resets on 0x1FF (not traced)."""
    b = bytearray(sec0)
    patched = []
    for off, bank in ((0x14, 'sec3'), (0x18, 'sec4')):
        d = banks.get(bank)
        if not d or not os.path.exists(os.path.join(d, 'slot000.g1a')):
            continue
        for i in range(len(b) // 0x40):
            if i in STOCK_NONE:
                continue
            if struct.unpack_from('<H', b, 0x40 * i + 8)[0] == 0x1FF:
                continue
            if struct.unpack_from('<I', b, 0x40 * i + off)[0] == 0x1FF:
                struct.pack_into('<I', b, 0x40 * i + off, 0)
                patched.append((i, off))
    return bytes(b), patched


def bin2_with_weapon(stock_bin2, banks):
    """Stock .bin2 (select screen: idle slot 0 only) + weapon bank slot 0; rec 0 +0x14/+0x18 = 0 where the bank
    has slot 0 (15Chousen.bin2 / 38Shinki.bin2 / 02Shibai.bin2 do exactly this)."""
    import build_container as BC
    secs = containers(open(stock_bin2, 'rb').read())
    sec0 = bytearray(secs[0])
    out_banks = [secs[2]]
    for off, b in ((0x14, 'sec3'), (0x18, 'sec4')):
        d = banks.get(b)
        slot0 = os.path.join(d, 'slot000.g1a') if d else None
        slots = [b''] * BC.BANK_SLOTS
        if slot0 and os.path.exists(slot0):
            slots[0] = open(slot0, 'rb').read()
            struct.pack_into('<I', sec0, off, 0)
        else:
            struct.pack_into('<I', sec0, off, 0x1FF)
        out_banks.append(BC.pack_bank(slots))
    return BC.pack_container([bytes(sec0), secs[1]] + out_banks)


def main():
    a = sys.argv[1:]
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(PORT, 'weapon_kits')
    motion = '--no-motion' not in a
    import build_container as BC
    manifest = []
    for name, k, model, stem, flex in KITS:
        kit = os.path.join(out, name)
        for ext in ('.g1m', '.g1t'):
            manifest.append(copy(os.path.join(G1M_DIR, model + ext), os.path.join(kit, *MODEL_DIR, model + ext)))
        if not flex:
            continue
        banks = {}
        for b in ('sec3', 'sec4'):
            src = os.path.join(BANK_DIR, '%s_%s' % (stem, b))
            if os.path.isdir(src):
                banks[b] = copytree(src, os.path.join(kit, 'banks', '%s_%s' % (stem, b)))
        if not motion:
            continue
        tables = os.path.join(kit, 'tables', '%d_sec01_weapon.bin' % k)
        os.makedirs(os.path.dirname(tables), exist_ok=True)
        subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'moveset', 'ps2_tables_to_pc.py'),
                        'convert', str(k), tables], check=True, stdout=subprocess.DEVNULL)
        s0, s1 = BC.load_tables(tables)
        s0, patched = default_weapon_slot(s0, banks)
        open(tables, 'wb').write(s0 + s1)
        print('%s: %d live records without a weapon animation -> slot 0 (stock flexible-weapon default): %s'
              % (name, len(patched), ' '.join('%#x+%02X' % x for x in patched)))
        sec2 =os.path.join(PORT, 'motion', '%s_sec2' % stem)
        dirs = {'sec2': sec2 if os.path.isdir(sec2) else None, 'sec3': banks.get('sec3'), 'sec4': banks.get('sec4')}
        print('%s:' % name)
        data = BC.build(s0, s1, None, dirs=dirs, verbose=True)
        p = os.path.join(kit, *MOTION_DIR, stem + '.bin')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)
        manifest.append(p)
        p2 = os.path.join(kit, *MOTION_DIR, stem + '.bin2')
        open(p2, 'wb').write(bin2_with_weapon(os.path.join(PC_MOTION, stem + '.bin2'), banks))
        manifest.append(p2)
    tab = os.path.join(out, '_tables')
    for f in ('WeaponData.bin', 'WeaponModelData.bin'):
        manifest.append(copy(os.path.join(PORT, 'weapon', f), os.path.join(tab, *MODEL_DIR, f)))
    manifest.append(copy(os.path.join(PORT, 'weapon', 'BulletData.bin'), os.path.join(tab, *MOTION_DIR, 'BulletData.bin')))
    with open(os.path.join(out, 'MANIFEST.txt'), 'w') as f:
        f.write('# md5  bytes  path (relative to this folder); install = copy <Kit>/mods/* to <game>/mods/\n')
        for p in manifest:
            f.write('%s  %8d  %s\n' % (md5(p), os.path.getsize(p), os.path.relpath(p, out).replace(os.sep, '/')))
    print('wrote %d files, manifest %s' % (len(manifest), os.path.join(out, 'MANIFEST.txt')))


if __name__ == '__main__':
    main()
