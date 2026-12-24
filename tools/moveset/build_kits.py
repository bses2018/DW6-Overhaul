"""Assemble install-ready loose-file kits for the six PS2 movesets (static, stdlib only).

    python -I build_kits.py [--no-fx] [--standin-flex] [--out DIR]

Writes (default extracted/port/kits/):
    <Name>/mods/...          one kit per character (Zhang He, Cao Pi, Taishi Ci, Ling Tong, Ma Chao, Yue Ying)
    ALL/mods/...             all six together (this is what to install)
    ALL/manifest.csv         every file: path, bytes, md5, archive id, what it replaces, source
    ALL/MANIFEST.txt         the same as text, plus the install notes
    ALL/alt/...              fallbacks that are NOT installed (stock stand-ins for the converted weapons)

Inputs (read only):
    extracted/port/build/NN*.bin                 motion containers (stand-in tables, docs/re/moveset_tables.md)
    extracted/port/weapon/{WeaponData,WeaponModelData,BulletData}.bin, bullet_remap.csv
                                                 the all-six tables from tools/weapon/port_weapon_tables.py
    extracted/port/weapon/g1m/W069,W072,W093     converted rigid PS2 weapons (docs/formats/g1m_weapon.md)
    extracted/pc/action/weapon/model/*.g1m/.g1t  stock stand-ins for the flexible weapons
    extracted/pc/effect/efffix.bin               effect instance counts (the Yue Ying kit's copy: see EFFIX_COUNTS)
    extracted/port/camera/wlview.bin             victory/defeat cameras 0-27 stock + 28-33 PS2 (victory_camera.py build)
    extracted/port/weapon_kits/<Name>/mods/      the flexible weapons (tools/weapon/build_kits.py): converted G1M/G1T,
                                                 the motion container with the weapon banks and weapon refs on, and
                                                 the .bin2; used for Zhang He, Ling Tong, Yue Ying unless
                                                 --standin-flex.  Asserted to differ from build/ only in the sec0
                                                 weapon-slot fields (+0x14/+0x18) and the sec3/sec4 banks.

Shared tables. WeaponData, WeaponModelData and BulletData are whole-file overrides, so every kit
carries the SAME merged six-character copy; installing any set of kits in any order gives the same
bytes.  The merged copy changes the rows of all six families, so it is only fully right when all six
containers are installed (ALL).  See MANIFEST.txt.

Effects (docs/re/weapons_hits_effects.md, section "Missing PS2 effects"): PS2 bullet effects with no
PC record (PS2 id >= 294) are mapped to the closest loaded PC effect, unless --no-fx is given (then
they stay 0xFF = invisible, as port_weapon_tables.py writes them).
"""
import csv
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
PORT = os.path.join(ROOT, 'extracted', 'port')
PC = os.path.join(ROOT, 'extracted', 'pc')
BUILD = os.path.join(PORT, 'build')
WT = os.path.join(PORT, 'weapon')
WG1M = os.path.join(WT, 'g1m')
STOCK_W = os.path.join(PC, 'action', 'weapon', 'model')
MOT_REL = 'mods/action/unit/motion'
WPN_REL = 'mods/action/weapon/model'
CAM_REL = 'mods/camera/wlview.bin'
WKITS = os.path.join(PORT, 'weapon_kits')
SEC0_REC = 0x20


def check_flex_container(base, flex):
    """flex = base with weapon refs (+0x14/+0x18 of each sec0 record) and weapon banks; nothing else."""
    sys.path.insert(0, HERE)
    import build_container as BC
    a, _, _ = BC.split(base)
    b, _, _ = BC.split(flex)
    assert len(a) == len(b) == 5
    assert len(a[0]) == len(b[0]) and a[1] == b[1] and a[2] == b[2], 'sec1/sec2 differ'
    bad = [k for k in range(len(a[0])) if a[0][k] != b[0][k] and k % SEC0_REC not in (0x14, 0x15, 0x18, 0x19)]
    assert not bad, 'sec0 differs outside the weapon-slot fields at %s' % bad[:8]

# PS2 effect id -> (PC effect id, confidence, evidence).  Bullet effect = 0x7C + BulletData +0x51,
# spawned only for byte < 0xA7 (FUN_004fc1b0), so a target must be 124..290, and it must have a
# non-zero instance count in efffix.bin (the loader FUN_00583620 skips count-0 effects).
FX_MAP = {
    294: (224, 'med', 'the glow of the stock bow and crossbow bullets (rows 8 and 10): 50-200 units, 20 at once, like the '
                      'bolts of Empires (120-280, 20). Up to 1.0.2 it was 287, by its PS2 relatives, but on the PC that '
                      'one is 2,200-2,400 units: a purple shockwave'),
    298: (222, 'med', 'PS2 298 = PS2 225 (pool 1176) at ratio 0.98; PS2 225 = PC 222 by identical bullet rows 199-201'),
    299: (210, 'med', 'PS2 bullets 179/180 are byte-identical to PC bullets 76/77 except the effect byte (PS2 moved '
                      'the big one-shot areas from 76/77 to 179/180 and gave them the new effect); PC 76/77 use PC 210'),
    300: (190, 'high', 'PC renumbered PS2 bullet 75 to PC 49/209 for officers 6/12/16/18/24/25 (PC 209 differs from '
                       'PS2 75 only in +0x0E/+0x31/+0x44/+0x46/+0x51/+0x52); both use PC effect 190'),
    301: (191, 'high', 'PS2 bullet 76 = PC bullet 50 except +0x0E/+0x44/+0x46/+0x47/+0x51; PC 50 uses effect 191'),
}

FX_SCALE = {294: 10}     # BulletData +0x52 (x 0.1) of the stock rows with that effect; the PS2 rows have 2

# name, set id, container, weapon-model slot, source kind, source file(s)
CHARS = [
    ('ZhangHe', 20, '20Choukou.bin', 'W063_Choukou0', 'standin', 'W024_Kannei0'),
    ('CaoPi', 22, '22Souhi.bin', 'W069_Souhi0', 'converted', 'W069_Souhi0'),
    ('TaishiCi', 23, '23Taishiji.bin', 'W072_Taishiji0', 'converted', 'W072_Taishiji0'),
    ('LingTong', 27, '27Ryoutou.bin', 'W084_Ryoutou0', 'standin', 'W141_GeneralStaff0'),
    ('MaChao', 30, '30Bachou.bin', 'W093_Bachou0', 'converted', 'W093_Bachou0'),
    ('YueYing', 40, '40Getsuei.bin', 'W123_Getsuei0', 'standin', 'W159_SoldierBowgun0'),
]
# Fallback stand-ins for the converted weapons (weapons_hits_effects.md section 4).
ALT_STANDIN = {'W069_Souhi0': None,               # stock W069 is Cao Pi's own sword: just do not install
               'W072_Taishiji0': 'W138_GeneralHeavy0',
               'W093_Bachou0': 'W057_Kakouen0'}   # the stand-in of the 2026-12-12 in-game run
# Yue Ying kit, from when 287 stood in for her bolts (stock 2). Unused now; the file stays because the installer's
# Mods tab builds on it and an update has to replace the old one.
EFFIX_COUNTS = {287: 8}
EFFIX_REL = 'mods/effect/efffix.bin'


def md5(b):
    return hashlib.md5(b).hexdigest()


def archive_ids():
    ids = {}
    with open(os.path.join(ROOT, 'extracted', 'lists', 'pc.csv'), newline='') as f:
        for row in csv.reader(f):
            if len(row) >= 7 and row[0].isdigit():
                ids[row[6].lower()] = int(row[0])
    return ids


def remap_rows():
    rows = []
    with open(os.path.join(WT, 'bullet_remap.csv'), newline='') as f:
        for r in csv.DictReader(f):
            rows.append((int(r['ps2_bullet']), int(r['pc_bullet']), int(r['ps2_fx'], 16), int(r['pc_fx'], 16)))
    return rows


def patched_bullets(use_fx):
    bd = bytearray(open(os.path.join(WT, 'BulletData.bin'), 'rb').read())
    log = []
    for ps2_b, pc_b, ps2_fx, pc_fx in remap_rows():
        ps2_id = 0x7C + ps2_fx
        if ps2_id in FX_MAP and use_fx:
            new = FX_MAP[ps2_id][0] - 0x7C
            assert 0 <= new < 0xA7
            old = bd[pc_b * 0x60 + 0x51]
            assert old == 0xFF, (pc_b, old)
            bd[pc_b * 0x60 + 0x51] = new
            bd[pc_b * 0x60 + 0x52] = FX_SCALE.get(ps2_id, bd[pc_b * 0x60 + 0x52])
            log.append('BulletData row %3d (PS2 %3d): effect PS2 %d -> PC %d (byte %#04x)' % (pc_b, ps2_b, ps2_id, new + 0x7C, new))
    return bytes(bd), log


def wlview():
    """The extended camera file; checked against a fresh conversion (tools/moveset/victory_camera.py)."""
    sys.path.insert(0, HERE)
    import victory_camera as VC
    data = open(VC.OUT, 'rb').read()
    ents = VC.container(data)
    stock = VC.container(open(VC.PC_WLVIEW, 'rb').read())
    assert ents[:len(stock)] == stock, 'wlview.bin: stock cameras changed'
    assert ents[len(stock):] == [VC.convert(s, m) for s, _ in VC.PORT_CAMS for m in (0, 1)], 'wlview.bin is stale'
    return data


def bank_slots(bank):
    """512 G1A byte strings of one animation bank (u32 count, u32 size[count], pad to 0x810, then the G1As)."""
    n = struct.unpack_from('<I', bank, 0)[0]
    sizes = struct.unpack_from('<%dI' % n, bank, 4)
    pos, out = ((n + 4) & ~3) * 4, []
    for z in sizes:
        out.append(bank[pos:pos + z])
        pos += z
    return out


def bin2_with_idle(bin2, container):
    """The .bin2 (select-screen model view and camp: idle slot 0 only) with the body idle of the battle
    container, so the preview stands in the PS2 stance that goes with the PS2 weapon. Everything else
    (tables, weapon banks) stays as in bin2."""
    sys.path.insert(0, HERE)
    import build_container as BC
    from dw6tables import sections
    b2, c = sections(bin2), sections(container)
    slots = bank_slots(b2[2])
    idle = bank_slots(c[2])[0]
    if not idle:
        raise SystemExit('battle container has no idle (sec2 slot 0)')
    slots[0] = idle
    return BC.pack_container([b2[0], b2[1], BC.pack_bank(slots)] + list(b2[3:]))


def put(tree, rel, data, files):
    p = os.path.join(tree, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data)
    files[rel] = data


def main(argv):
    out = os.path.join(PORT, 'kits')
    if '--out' in argv:
        out = argv[argv.index('--out') + 1]
    use_fx = '--no-fx' not in argv
    flex_real = '--standin-flex' not in argv
    ids = archive_ids()

    bullets, fxlog = patched_bullets(use_fx)
    shared = {
        MOT_REL + '/BulletData.bin': (bullets, 'all six: PS2 bullet rows 12 42 48 54 57 58 70 75 76 77 82 90 134 179 180 181 216'
                                                + (' (effects mapped)' if use_fx else ' (new effects 0xFF)'),
                                      'extracted/port/weapon/BulletData.bin + build_kits FX_MAP'),
        WPN_REL + '/WeaponData.bin': (open(os.path.join(WT, 'WeaponData.bin'), 'rb').read(),
                                      'all six: rows 60-62, 66-71, 81-83, 90-92, 120-122', 'extracted/port/weapon/WeaponData.bin'),
        WPN_REL + '/WeaponModelData.bin': (open(os.path.join(WT, 'WeaponModelData.bin'), 'rb').read(),
                                           'all six: boxes 63-65, 69-74, 84-86, 93-95, 123-125',
                                           'extracted/port/weapon/WeaponModelData.bin'),
        CAM_REL: (wlview(), 'victory/defeat cameras: stock 0-27 + the PS2 cameras of all six as 28-33 '
                            '(used by the DLL, ps2content C-WINCAM)', 'extracted/port/camera/wlview.bin'),
    }

    fxb = bytearray(open(os.path.join(PC, 'effect', 'efffix.bin'), 'rb').read())
    for eid, n in EFFIX_COUNTS.items():
        assert struct.unpack_from('<I', fxb, 0x200 + eid * 8)[0] > 0
        struct.pack_into('<I', fxb, 0x200 + eid * 8, n)
    efffix = bytes(fxb)
    allfiles, meta = {}, {}
    all_tree = os.path.join(out, 'ALL')
    if os.path.isdir(all_tree):
        shutil.rmtree(all_tree)
    for name, k, cont, slot, kind, src in CHARS:
        tree = os.path.join(out, name)
        if os.path.isdir(tree):
            shutil.rmtree(tree)
        files = {}
        data = open(os.path.join(BUILD, cont), 'rb').read()
        rel = MOT_REL + '/' + cont
        wk = os.path.join(WKITS, name, 'mods')
        flex = kind == 'standin' and flex_real and os.path.isfile(os.path.join(wk, 'action', 'unit', 'motion', cont))
        if flex:
            fdata = open(os.path.join(wk, 'action', 'unit', 'motion', cont), 'rb').read()
            check_flex_container(data, fdata)
            put(tree, rel, fdata, files)
            meta[rel] = (name, 'motion set %d: PS2 moveset with PS2 weapon animations (sec3/sec4) and weapon refs on' % k,
                         'extracted/port/weapon_kits/%s/mods/action/unit/motion/%s' % (name, cont))
            rel2 = rel + '2'
            put(tree, rel2, bin2_with_idle(open(os.path.join(wk, 'action', 'unit', 'motion', cont + '2'), 'rb').read(), fdata),
                files)
            meta[rel2] = (name, 'select-screen / camp file: PS2 idle (sec2 slot 0 of the battle file) + weapon slot 0 (flexible weapon)',
                          'extracted/port/weapon_kits/%s/mods/action/unit/motion/%s2' % (name, cont))
        else:
            put(tree, rel, data, files)
            meta[rel] = (name, 'motion set %d: PS2 moveset (sec0/sec1 stand-in tables, sec2 PS2 body animations)' % k,
                         'extracted/port/build/' + cont)
            rel2 = rel + '2'
            put(tree, rel2, bin2_with_idle(open(os.path.join(PC, 'action', 'unit', 'motion', cont + '2'), 'rb').read(), data),
                files)
            meta[rel2] = (name, 'select-screen / camp file: stock .bin2 with the PS2 idle (sec2 slot 0 of the battle file)',
                          'extracted/pc/action/unit/motion/%s2 + extracted/port/build/%s' % (cont, cont))
        for ext in ('.g1m', '.g1t'):
            if flex:
                sp, how = os.path.join(wk, 'action', 'weapon', 'model', slot + ext), 'converted flexible PS2 weapon'
            elif kind == 'converted':
                sp, how = os.path.join(WG1M, src + ext), 'converted PS2 weapon (extracted/port/weapon/g1m/%s%s)' % (src, ext)
            else:
                sp, how = os.path.join(STOCK_W, src + ext), 'stock %s%s stand-in (flexible PS2 weapon not converted yet)' % (src, ext)
            rel = WPN_REL + '/' + slot + ext
            put(tree, rel, open(sp, 'rb').read(), files)
            meta[rel] = (name, how, os.path.relpath(sp, ROOT).replace('\\', '/'))
        for rel, (b, what, srcp) in shared.items():
            put(tree, rel, b, files)
            meta[rel] = ('shared', what, srcp)
        if k == 40 and use_fx:
            put(tree, EFFIX_REL, efffix, files)
            meta[EFFIX_REL] = (name, 'stock efffix with the instance count of effect %s raised to %s (bolt substitute; '
                               'stock allows 2 at once, she fires 3-6)' % (
                                   ','.join(map(str, EFFIX_COUNTS)), ','.join(map(str, EFFIX_COUNTS.values()))),
                               'extracted/pc/effect/efffix.bin + build_kits EFFIX_COUNTS')
        for rel, b in files.items():
            if rel in allfiles:
                assert allfiles[rel] == b, 'conflict on ' + rel
            allfiles[rel] = b
    for rel, b in allfiles.items():
        put(all_tree, rel, b, {})

    # alternates and optional overrides (outside mods/, not installed)
    alt = []
    for slot, sb in ALT_STANDIN.items():
        if sb is None:
            alt.append('%s: delete both files from mods/ to fall back to the stock PC weapon' % slot)
            continue
        for ext in ('.g1m', '.g1t'):
            rel = 'alt/standin/' + WPN_REL + '/' + slot + ext
            put(all_tree, rel, open(os.path.join(STOCK_W, sb + ext), 'rb').read(), {})
        alt.append('%s: alt/standin/%s/%s.g1m/.g1t = stock %s' % (slot, WPN_REL, slot, sb))

    # manifest
    rows = []
    for rel in sorted(allfiles):
        b = allfiles[rel]
        arc = rel[len('mods/'):].lower()
        who, what, srcp = meta[rel]
        stock = os.path.join(PC, arc)
        rows.append({'path': rel, 'bytes': len(b), 'md5': md5(b), 'archive_id': ids.get(arc, ''),
                     'replaces': rel[len('mods/'):] + (' (%d B stock)' % os.path.getsize(stock) if os.path.exists(stock) else ''),
                     'character': who, 'content': what, 'source': srcp})
    with open(os.path.join(all_tree, 'manifest.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(all_tree, 'MANIFEST.txt'), 'w', newline='\n') as f:
        f.write('DW6 PC: PS2 moveset kit, all six characters (generated by tools/moveset/build_kits.py)\n\n')
        f.write('Install: copy ALL/mods/* over "DW6 PC/mods/" (replaces the Ma Chao kit of 2026-12-12).\n')
        f.write('Keep the stock PtnData.bin. Each .bin2 (select screen, camp) carries the PS2 idle; the flexible weapons\' also add weapon slot 0.\n\n')
        for r in rows:
            f.write('%-48s %9d  %s  archive %-5s replaces %s\n    %s: %s\n    source: %s\n' % (
                r['path'], r['bytes'], r['md5'], r['archive_id'], r['replaces'], r['character'], r['content'], r['source']))
        f.write('\nEffect substitutions in BulletData (docs/re/weapons_hits_effects.md):\n')
        for line in fxlog or ['none (--no-fx)']:
            f.write('  ' + line + '\n')
        for ps2, (pcid, conf, ev) in sorted(FX_MAP.items()):
            f.write('  PS2 %d -> PC %d [%s]: %s\n' % (ps2, pcid, conf, ev))
        f.write('\nNot installed:\n')
        for a in alt:
            f.write('  ' + a + '\n')
        f.write('\nCaveats:\n'
                '  * The three tables are merged for all six; installing them without all six containers gives the\n'
                '    missing characters PS2 weapon rows on their stock clone movesets (e.g. stock Yue Ying loses her\n'
                '    second weapon object). Install ALL, or all three tables only together with all six containers.\n'
                + ('  * Zhang He, Ling Tong and Yue Ying use the converted flexible PS2 weapons with their weapon\n'
                   '    animations (extracted/port/weapon_kits, docs/formats/g1m_skinned_weapon.md); not yet seen in game.\n'
                   if flex_real else
                   '  * Zhang He, Ling Tong and Yue Ying use stock stand-in weapons (--standin-flex); their sec3/sec4\n'
                   '    weapon animations are off (every +0x14/+0x18 = 0x1FF).\n') +
                '  * Cao Pi, Taishi Ci and Ma Chao use the converted PS2 G1Ms (not yet seen in game); fallbacks in alt/.\n'
                '    For Ma Chao this replaces the W057 stand-in of the 2026-12-12 run; his container is unchanged.\n'
                '  * BulletData effect bytes are mapped (see above); 75/76/82 were 0xFF in the 2026-12-12 Ma Chao kit.\n'
                '  * mods/camera/wlview.bin adds the six PS2 victory/defeat cameras; only the DLL (ps2content, [Content]\n'
                '    ps2_content = 3) uses them. Without the DLL the ports keep their clone family\'s camera.\n'
                '  * mods/effect/efffix.bin (from the Yue Ying kit) only raises one instance count; delete it if the\n'
                '    game misbehaves at battle load (then at most 2 of Yue Ying\'s bolts glow at once).\n')
    print('\n'.join(fxlog))
    print('wrote %d files per ALL tree to %s' % (len(allfiles), all_tree))
    for r in rows:
        print('  %-48s %9d %s' % (r['path'], r['bytes'], r['md5']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
