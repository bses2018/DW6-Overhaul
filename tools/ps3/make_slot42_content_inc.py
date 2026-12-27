"""Writes src/game/slot42_content.inc: the exe bytes at every place slot42_content.cpp changes.

usage: python -I tools/ps3/make_slot42_content_inc.py <DW6_WIN.exe> <out.inc>

The places come from SM5MOD (MIT, THIRD_PARTY_NOTICES.md) unless marked "ours" in slot42_content.cpp. The
bytes each one must start with are listed here as well, so a wrong address fails instead of being recorded.
"""
import struct
import sys

HOOKS = [  # name, address, bytes replaced, how they must start
    ('BODY', 0x4EF0F3, 6, '8db5a6030000'), ('TEX', 0x4EF187, 6, '8db5ee030000'),
    ('MOTION', 0x4EF207, 6, '8db5a7040000'), ('PREVIEW', 0x4EF28D, 6, '8db5e8040000'),
    ('TEXFLAGS', 0x4EF915, 9, '83c30181fba1000000'), ('WEAPONLOD', 0x4F074E, 7, 'c1e81f33c903c2'),
    ('STAGEHERO', 0x4F03AB, 5, '83fe427509'), ('COSTUME', 0x4FD985, 9, '83ff288b542434777e'),
    ('UNITMODEL', 0x4EEAE9, 7, '8b9c018c000000'), ('UNITMOTION', 0x4EEB99, 5, 'e8'),
    ('GENERIC', 0x50A18D, 8, '8b54240c8b4c9704'), ('SORTKEY', 0x507777, 7, 'bf480000002bfb'),
    ('GATE1', 0x4DA3BE, 10, '0fb6460a0f57c083f82e'), ('GATE2', 0x4DAD77, 7, '0fb6460a83f82e'),
    ('GATE3', 0x4DB0D0, 7, '0fb6460a83f82e'), ('GATE4', 0x4DB160, 7, '0fb6460a83f82e'),
    ('GATE5', 0x4DB550, 7, '0fb6460a83f82e'), ('GATE6', 0x508A99, 7, '0fb6460a83f82e'),
    ('GATE7', 0x50BBCF, 7, '0fb6410a83f82e'), ('GATE8', 0x50C246, 7, '0fb6410a83f82e'),
    ('GATE9', 0x52081A, 7, '0fb6430a83f82e'), ('KILLCAM', 0x5760C3, 7, '0fb6450a83f828'),
    ('HORSE', 0x4FE3D3, 8, '83f82f7e0983f83b'), ('MOTIONMEM', 0x50AF8E, 11, '83fa288b51040f9644240b'),
    ('STARTWEAPON', 0x60DDD8, 5, '8d0c7f3bce'), ('UNITTABLE', 0x406738, 5, 'e8'),
    ('UIPACK1', 0x571FAE, 5, 'e8'), ('UIPACK2', 0x571FF6, 5, 'e8'),
    ('STRIP', 0x55D8E8, 7, '8b8487c0070000'),
    # the interim save holds unit types (slot42_battles.h, ours)
    ('SNAPSHOT', 0x60E2D6, 5, 'e8'), ('ARMYBACK', 0x42A4B8, 5, 'e8'), ('UNITBACK', 0x42A4E4, 5, 'e8'),
    ('PLAYERBACK', 0x42A472, 5, 'e8'), ('PERSONBACK', 0x52F942, 10, '0fb75e1469c068020000'),
]
# The second part of each list is written only with an added officer behind Meng Huo (all ours).
HOOKS2 = [
    ('NAMEPIC', 0x5581AB, 8, '8bf881ff4b010000'),
    ('WEAPONG1M', 0x4EF311, 5, 'e8'), ('WEAPONG1T', 0x4EF3E0, 5, 'e8'), ('WEAPONDATA', 0x4EF66F, 6, '89879c000000'),
]
# Only with an officer on the picture sheets of their own (SheetFor), and only with one whose stand-in is Xiao Qiao.
SHEETS = [('SHEETICON', 0x570DCE, 5, 'e8'), ('SHEETFACE', 0x570E74, 5, 'e8'), ('SHEETPLATE', 0x570F14, 5, 'e8'),
          ('STRIPSHEET', 0x55D8F8, 6, '8b9284000000'), ('PORTRAIT', 0x5A8AAC, 5, 'e8'),
          ('STRIPCHOSEN', 0x55DA97, 6, '8b8084000000'), ('GALLERYPAGES', 0x5E20ED, 5, 'e8')]
FANS = [('FANEFFECT1', 0x57C23A, 5, '807e0c2f5e'), ('FANEFFECT2', 0x57C25F, 7, '80780c2f0f94c0')]
# Only with a weapon of another kind than its group has in the exe (weapon_kinds.cpp).
WIDE = [('FANTRAIL', 0x58B6BB, 8, '83f82775038d78db')]
ENDS = [('TRAILKIND', 0x58B3F2, 7, '8d4402ff83f825'), ('REACHUNITS', 0x51C849, 5, '83f8107570'),
        ('REACHOBJECTS', 0x51D605, 5, '83f810754b')]
# Only with a kingdom of more than 13 officers (slot42_lists.h).
ECX, EDX = '8bc86bc90d', '6bd20d03c2'             # mov ecx,eax; imul ecx,ecx,13 and imul edx,edx,13; add eax,edx
LISTS = [('SELECTROWS', 0x5A7AC0, 5, 'e8'), ('SELECTFILL', 0x5A7B23, 6, '83c50483c334'),
         *[(f'SELECTCELL{i}', a, 5, b) for i, (a, b) in enumerate((
             (0x5A7B6A, '8bc16bc00d'), (0x5A7C90, ECX), (0x5A7CFA, ECX), (0x5A7DEC, EDX), (0x5A7E2F, ECX), (0x5A7EA7, ECX),
             (0x5A7EC6, ECX), (0x5A7F4B, ECX), (0x5A8087, EDX), (0x5A80A4, ECX), (0x5A81CC, '8bc16bc00d'), (0x5A825D, ECX),
             (0x5A82A2, ECX), (0x5A82C2, ECX)), 1)],
         ('STRIPFILL', 0x55C7F6, 5, '8b1a6bff0d'), ('STRIPTIME', 0x55CA19, 11, 'c784889408000010000000'),
         ('STRIPDRAW', 0x55D38F, 5, 'e8'), ('STRIPROW', 0x55D8D7, 9, '6bc00d8b1588c57500'),
         ('STRIPLIST', 0x55CA95, 6, '8d8aa4040000'),
         ('GALLERYROWS', 0x5E2E34, 5, 'e8'), ('GALLERYCELL1', 0x5E2255, 5, ECX), ('GALLERYCELL2', 0x5E30C0, 5, ECX)]
FUNCS_SHEETS = [('NEXTOFFICER', 0x5E25B0, 6, '8b8e14300100'), ('PAGEMENU', 0x5E3500, 6, '5355565733ff')]
FUNCS_LISTS = [('KINGDOM', 0x423490, 6, '538b5c240855')]
FUNCS = [('MAPTEX', 0x4EF840, 5, '83f9280fb6'), ('COPYMODEL', 0x4F0A10, 6, '8b0d34c47500'),
         ('COPYMOTION', 0x4F02B0, 6, '8b0d34c47500'), ('SKILLROW', 0x423C10, 7, '6aff681e786c00'),
         ('ICON', 0x570D90, 6, '558bec83e4f8'), ('FACE', 0x570E40, 6, '558bec83e4f8')]
BYTES = [  # address, instruction bytes, offset, value for one guest, what each further one adds
    (0x42AB4B, '83f848', 2, 74, 1), (0x42AD57, '83fa41', 2, 66, 1),      # model and motion set counts
    (0x473EB8, '83fe28', 2, 0x29, 1), (0x473EBD, '83fe29', 2, 0x2A, 1), (0x432338, '83ff28', 2, 0x29, 1),
    (0x432674, '83fe28', 2, 0x29, 1), (0x42AF0E, '83fe28', 2, 0x29, 1), (0x5F9D5E, '833c1f28', 3, 0x29, 1),
    (0x4305E7, '83fe28', 2, 0x29, 1), (0x428AC4, '83f828', 2, 0x29, 1), (0x42A982, '83fa28', 2, 0x29, 1),
    (0x52D3F5, '83fb28', 2, 0x29, 1), (0x5076FA, '8d7b48', 2, 0x60), (0x507C16, '6683c248', 3, 0x60),
    # weapon names: the table reaches every id, so the "above 122 has no name" branches go
    (0x56EE22, '7607', 0, 0xEB), (0x570736, '7607', 0, 0xEB),
    (0x56929E, '7707', 0, 0x90), (0x56929F, '07', 0, 0x90), (0x5F4296, '7707', 0, 0x90), (0x5F4297, '07', 0, 0x90),
    (0x5E946D, '7707', 0, 0x90), (0x5E946E, '07', 0, 0x90),
    # padding after 41-entry byte tables: special skill 1, default icons 11, 4, 0 (as in the PSP Special)
    (0x70EA1D, '000000', 0, 1), (0x716E4D, '000000', 0, 11), (0x716F49, '000000', 0, 4),
]
JE, JNE, NOP = 0x74, 0x75, 0x90
BYTES2 = [
    # weapon groups: "below 58" lets every group of a byte through
    (0x42AF07, '83ff3a7d', 2, 0x7F), (0x52D3EE, '83fd3a7d', 2, 0x7F),
    # weapon rows: "below 174" becomes "not 174"
    (0x42AF36, '81faae0000007d', 6, JE), (0x42BBB0, '3dae0000007f06', 5, NOP), (0x42BBB0, '3dae0000007f06', 6, NOP),
    (0x431391, '3dae0000007c', 5, JNE), (0x569147, '81ffae0000008d9402848400000f8d', 14, 0x84),
    (0x5709B1, '3dae0000007c', 5, JNE), (0x572174, '813fae0000007d', 6, JE),
    (0x5E7DAB, '817c0808ae0000008d4408087d', 12, JE), (0x5E939C, '81f9ae0000000f8d', 7, 0x84),
    (0x5F41B9, '81f9ae0000008d4418080f8d', 11, 0x84), (0x5F447F, '817c0808ae0000007d', 8, JE),
    (0x5F46AC, '817c3008ae000000537d', 9, JE), (0x60B497, '8138ae0000007d', 6, JE), (0x60B7D7, '8139ae0000007d', 6, JE),
    (0x60B907, '8139ae0000007d', 6, JE), (0x60DFBB, '817c1808ae0000008d4418088944240c7d', 16, JE),
]
TABLES = [  # table, address, offset of the 32-bit address in it, value
    ('kStats', 0x60DB49, 4, 0x70EA24), ('kStats', 0x60DB5F, 4, 0x70EA26), ('kStats', 0x60DB76, 4, 0x70EA20),
    ('kStats', 0x60DB8D, 4, 0x70EA22),
    *[('kWeaponNames', a, 3, 0x750558) for a in (0x5692A0, 0x56EE2B, 0x57073F, 0x5E946F, 0x5F4298)],
    *[('kHeights', a, 3, 0x756288) for a in (0x4E27F3, 0x4E281B, 0x4ED584, 0x4ED59F)],
    ('kMotionBase', 0x4E2814, 3, 0x756710), ('kMotionBase', 0x4ED592, 3, 0x756710),
    ('kPortrait', 0x5A8A9F, 1, 0x711CB8), ('kPortraitX', 0x5A8A3D, 5, 0x711F48),
]
TABLES2 = [  # movzx reg, byte ptr [reg + table]
    *[('kSpecialSkill', a, 3, 0x70E9F4) for a in (0x4FF0F8, 0x52F401, 0x52FA02, 0x5A90B3, 0x5E44C3, 0x5EE7D6)],
    ('kIconA', 0x430609, 3, 0x716E24), ('kIconB', 0x430630, 3, 0x716F20), ('kIconC', 0x430658, 3, 0x716F4C),
    *[('kWeaponAttack', a, 3, 0x716F78) for a in (0x43139C, 0x52D644, 0x5709BC)],
]
BASE = {'kSpecialSkill': 0x70E9F4, 'kIconA': 0x716E24, 'kIconB': 0x716F20, 'kIconC': 0x716F4C, 'kWeaponAttack': 0x716F78,
        'kStats': 0x70EA20, 'kWeaponNames': 0x750558, 'kHeights': 0x756288, 'kMotionBase': 0x756710,
        'kPortrait': 0x711CB8, 'kPortraitX': 0x711F48}

exe, out = sys.argv[1:3]
d = open(exe, 'rb').read()
pe = struct.unpack_from('<I', d, 0x3C)[0]
nsec = struct.unpack_from('<H', d, pe + 6)[0]
sec0 = pe + 24 + struct.unpack_from('<H', d, pe + 20)[0]


def rd(va, n):
    for i in range(nsec):
        _, rva, rs, rp = struct.unpack_from('<4I', d, sec0 + 40 * i + 8)
        if rva + 0x400000 <= va and va + n <= rva + 0x400000 + rs:
            q = va - 0x400000 - rva + rp
            return d[q:q + n]
    raise SystemExit(f'{va:X} is not in the exe')


def lit(b):
    return '"' + ''.join(f'\\x{x:02X}' for x in b) + '"'


with open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write('// Generated by tools/ps3/make_slot42_content_inc.py - do not edit.\n')
    for macro, rows in (('HOOK', HOOKS), ('FUNC', FUNCS), ('HOOK_2', HOOKS2),
                        ('HOOK_SHEETS', SHEETS), ('HOOK_FANS', FANS), ('HOOK_ENDS', ENDS), ('HOOK_WIDE', WIDE), ('HOOK_LISTS', LISTS),
                        ('FUNC_SHEETS', FUNCS_SHEETS), ('FUNC_LISTS', FUNCS_LISTS)):
        f.write(f'#ifdef {macro}\n')
        for name, va, n, start in rows:
            b, s = rd(va, n), bytes.fromhex(start)
            assert b.startswith(s), (name, hex(va), b.hex())
            f.write(f'{macro}({name}, 0x{va:08X}, {n}, {lit(b)})\n')
        f.write('#endif\n')
    for macro, rows in (('BYTE_EDIT', BYTES), ('BYTE_EDIT_2', BYTES2)):
        f.write(f'#ifdef {macro}\n')
        for va, b, off, new, *grow in rows:
            b = bytes.fromhex(b)
            assert rd(va, len(b)) == b, (hex(va), rd(va, len(b)).hex())
            more = '' if macro.endswith('2') else f', {grow[0] if grow else 0}'
            f.write(f'{macro}(0x{va:08X}, {off}, 0x{b[off]:02X}, 0x{new:02X}{more})\n')
        f.write('#endif\n')
    for macro, rows in (('TABLE_REF', TABLES), ('TABLE_REF_2', TABLES2)):
        f.write(f'#ifdef {macro}\n')
        for name, va, off, value in rows:
            assert struct.unpack('<I', rd(va + off, 4))[0] == value, hex(va)
            f.write(f'{macro}({name}, 0x{va + off:08X}, 0x{value:08X}, {value - BASE[name]})\n')
        f.write('#endif\n')
for name, rows in (('hooks', HOOKS + HOOKS2 + SHEETS + FANS + ENDS + WIDE + LISTS), ('functions', FUNCS + FUNCS_SHEETS + FUNCS_LISTS), ('byte edits', BYTES + BYTES2),
                   ('table references', TABLES + TABLES2)):
    print(len(rows), name)
