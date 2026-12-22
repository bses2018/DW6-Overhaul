#!/usr/bin/env python3
"""Census of the PS2 (SLUS-21774) LINKDATA archive: what every entry is.

Reads extracted/ps2/NNNN.bin|.lzp2 (LZP2 entries are decompressed here; the
extractor left them compressed) and writes extracted/lists/ps2_census.csv with:

  id, stored, stored_size, size, magic, container, sub_count, sub_magics,
  category, label, pc_equiv, note

`container` is LINK, TBL (count + {offset,size}), OFS (offset list padded with
its own length), STR (string table) or SEC (count + section sizes, the motion
format shared with PC). `category`/`label`/`pc_equiv` come from the range map
below, which is derived in docs/formats/ps2_census.md; everything else is read
from the data.

Usage: python -I tools/ps2/census.py [-o extracted/lists/ps2_census.csv]
"""
import argparse
import collections
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps2fmt as P  # noqa: E402

# PC character order (action/unit/motion/NN<Name>.bin); PS2 uses the same order.
OFFICERS = ('Kakouton Teni Shibai Chouryou Sousou Shuuyu Rikuson Sonshoukou Kannei Sonken1 '
            'Chouun Kanu Chouhi Shokatsuryou Ryuubi Chousen Ryofu Kyocho Kakouen Jokou Choukou '
            'Soujin Souhi Taishiji Ryomou Kougai Shuutai Ryoutou Sonsaku Sonken2 Bachou Kouchuu '
            'Gien Kanpei Houtou Toutaku Enshou Choukaku Shinki Shoukyou Getsuei').split()
UNITS65 = OFFICERS + ('General_Sword General_Katana General_Spear General_Halberd General_Heavy '
                      'General_Staff General_Fan Soldier_Sword_Man Soldier_Sword_Man Soldier_Spear '
                      'Soldier_Halberd Soldier_Bow Soldier_Crossbow Flag_Bearer Engineer Horse Tiger '
                      'Wolf Soldier_Horseman Catapult Batteringram Spreadbow Ballista Tigertank').split()
NEW_MOVESETS = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
STAGES = ['Yellow Turban Rebellion', 'Hu Lao Gate', 'Xia Pi', 'Conquest of Wu / Yuan Shu', 'Guan Du',
          'Xu Chang', 'Chang Ban', 'Chi Bi', 'Cheng Du', 'Jing Province', 'He Fei', 'Mt. Ding Jun',
          'Fan Castle', 'Yi Ling', 'Han Zhong', 'Shi Ting', 'He Fei Castle', 'Wu Zhang Plains',
          'challenge arena 18', 'challenge arena 19', 'challenge 20', 'challenge 21 (Chi Bi map)',
          'challenge arena 22',
          'Jiang Dong (NEW)', 'He Bei (NEW)', 'Tong Gate (NEW)', 'Ru Xu Kou (NEW)', 'Jie Ting (NEW)']
# PS2 weapon model block 680-769: PC W000-W053 (3 per base officer, Liu Bei L+R), then one model
# per clone officer except the six new movesets, which have three each.
WEAPON_SLOTS = []
for k, n in enumerate(OFFICERS[:17]):
    WEAPON_SLOTS += ['W%s%d' % (n, j) for j in range(3)]
    if n == 'Ryuubi':
        WEAPON_SLOTS[-3:] = ['WRyuubil%d' % j for j in range(3)] + ['WRyuubir%d' % j for j in range(3)]
for k in range(17, 41):
    WEAPON_SLOTS += ['W%s%d' % (OFFICERS[k], j) for j in range(3 if k in NEW_MOVESETS else 1)]
WEAPON_SLOTS += ('GeneralSword GeneralKatana GeneralSpear GeneralHalberd GeneralHeavy GeneralStaff '
                 'SoldierSword SoldierRapier SoldierSpear SoldierHalberd SoldierBow SoldierBowgun Arrow '
                 'Hammer Ladder Shield Rock_Small BallistaArrow Shibai0 Shibai1 Shibai2 Oar Rock_Middle '
                 'Rock_Big').split()
assert len(WEAPON_SLOTS) == 114, len(WEAPON_SLOTS)


def stage_label(k):
    return 'stage %02d %s' % (k, STAGES[k])


# (first, last, category, label(k) or str, pc_equiv(k) or str, note)
RANGES = [
    (0, 3, 'ui', 'boot/UI images', '', 'TIM2 (0-1 LZP2-compressed TIM2)'),
    (4, 4, 'table', 'unit types', 'common/unittype.bin', 'header matches PC'),
    (5, 5, 'table', 'skills', 'common/skill.bin', 'header matches PC'),
    (6, 6, 'table', 'army formations', 'common/aform.bin', 'byte-identical to PC'),
    (7, 7, 'table', 'jobs', 'common/job.bin', 'header matches PC'),
    (8, 8, 'table', 'template armies', 'common/tmparmy.bin', 'header matches PC'),
    (9, 9, 'table', 'base spaces', 'common/basespace.bin', 'same size/layout as PC'),
    (10, 10, 'text', 'system messages (English)', 'common/message_e.bin', 'header matches PC'),
    (11, 11, 'stage', 'gimmick pack, 28 per-stage sub-files', 'common/gimmickpac.bin', 'PC has 23'),
    (12, 13, 'table', 'unknown tables', '', ''),
    (14, 14, 'table', 'weapon data', 'action/weapon/model/WeaponData.bin', 'same 174x16 layout; differs from PC only for officers 20/22/23/27/28/30/40 + stat byte'),
    (15, 15, 'table', 'weapon model data', 'action/weapon/model/WeaponModelData.bin', 'header matches PC'),
    (16, 32, 'ui', 'UI textures', '', 'TIM2; 19/25 are 60-slot packs, 23 a 15-slot pack, 30/32 LZP2'),
    (33, 33, 'ui', 'skill tree', 'ui/skill_tree.bin', 'byte-identical to PC'),
    (34, 36, 'table', 'unknown tables', '', '35/36 are 7-entry TBL packs'),
    (37, 64, 'stage', lambda k: 'area data, ' + stage_label(k), lambda k: 'area/area%02d.bin' % k if k < 23 else '(none: new)', '0-22 mostly byte-identical to PC'),
    (65, 127, 'text', lambda k: 'scenario %02d (battle script, base names, dialogue)' % k, lambda k: 'scenario/%02dsn_e.bin' % k if k < 50 else '(none: new)', '50-62 are new'),
    (128, 128, 'stage', 'AI data', 'algo/algdata.bin', 'byte-identical to PC'),
    (129, 156, 'stage', lambda k: 'AI data, ' + stage_label(k), lambda k: 'algo/alg%02d.bin' % k if k < 23 else '(none: new)', ''),
    (157, 221, 'motion', lambda k: 'motion set A ' + UNITS65[k], lambda k: 'action/unit/motion/%02d%s.bin' % (k, UNITS65[k]), 'SEC: same 5-section container as PC'),
    (222, 269, 'motion', lambda k: 'motion set B ' + UNITS65[k], lambda k: 'action/unit/motion/%02d%s.bin' % (k, UNITS65[k]), 'variant set; generals identical to set A'),
    (270, 310, 'motion', lambda k: 'per-officer 6-section data ' + OFFICERS[k], '', 'unknown format; clone groups byte-identical'),
    (311, 353, 'motion', 'per-unit 6-section data (order unverified)', '', '311 duplicates 309 (Shoukyou); not the PC 41-64 order'),
    (354, 354, 'motion', 'pattern data', 'action/unit/motion/PtnData.bin', 'header matches PC'),
    (355, 355, 'motion', 'pattern motions?', 'action/unit/motion/PtnMotion*.bin', 'unconfirmed'),
    (356, 396, 'motion', lambda k: 'motion .bin2 ' + OFFICERS[k], lambda k: 'action/unit/motion/%02d%s.bin2' % (k, OFFICERS[k]) if k != 39 else 'action/unit/motion/47General_Fan.bin2 (slot 39)', 'SEC'),
    (397, 437, 'model', lambda k: 'officer model ' + OFFICERS[k], lambda k: 'action/unit/model/%s%02d_%s.g1m' % ('P' if k < 17 else 'N', k, OFFICERS[k]), "'PS2 ' model"),
    (438, 443, 'model', lambda k: 'general model G%d' % (41 + k), '', ''),
    (444, 456, 'model', 'soldier/captain models', '', '13 entries; mapping to PC S47-S59 unverified'),
    (457, 467, 'model', 'horse/animal/siege models', '', 'order not confirmed'),
    (468, 631, 'texture', lambda k: 'officer texture %s %s' % (OFFICERS[k // 4], ('A', 'A half', 'B', 'B half')[k % 4]), lambda k: 'action/unit/model/%s%02d_%s_%s.g1t' % ('P' if k // 4 < 17 else 'N', k // 4, OFFICERS[k // 4], 'AABB'[k % 4]), 'tm3; 4 per officer: 256x384 + 256x192 for each of 2 costumes (A/B assumed)'),
    (632, 679, 'texture', 'generic unit textures', '', 'tm3 '),
    (680, 793, 'weapon', lambda k: 'weapon model ' + WEAPON_SLOTS[k], '', "'PS2 ' model"),
    (794, 883, 'weapon', lambda k: 'weapon texture ' + WEAPON_SLOTS[k], '', 'TIM2, 1:1 with 680-769'),
    (884, 888, 'weapon', 'shared weapon/prop textures', '', 'TIM2'),
    (889, 916, 'stage', lambda k: 'win camera, ' + stage_label(k), lambda k: 'action/location/WinCamera%02d.bin' % k if k < 23 else '(none: new)', '96 bytes, same layout as PC'),
    (917, 917, 'model', 'item models (18)', 'action/item/item.bin', 'header count matches PC'),
    (918, 918, 'texture', 'item textures', 'action/item/item.bin2', ''),
    (919, 919, 'motion', 'bullet data', 'action/unit/motion/BulletData.bin', 'header matches PC'),
    (920, 947, 'stage', lambda k: 'per-stage record table, ' + stage_label(k), '', 'unknown {offset, 0x80000004} records'),
    (948, 975, 'stage', lambda k: 'per-stage pack (256px TIM2 + data), ' + stage_label(k), '', 'OFS; maybe briefing/height map'),
    (976, 1003, 'stage', lambda k: 'minimap, ' + stage_label(k), lambda k: 'ui/minimap/mm%02d.lzp' % k if k < 23 else '(none: new)', 'TIM2 256x256 8bpp'),
    (1004, 1031, 'stage', lambda k: 'stage texture bank, ' + stage_label(k), '', '~100-140 TIM2'),
    (1032, 1059, 'stage', lambda k: 'stage geometry, ' + stage_label(k), lambda k: 'stage/ground + stage/obj S%02d' % k if k < 23 else '(none: new)', 'OFS, 13 parts'),
    (1060, 1087, 'stage', lambda k: 'ACT (BASE/SIEG), ' + stage_label(k), '', 'BASE count matches scenario base names'),
    (1088, 1115, 'stage', lambda k: 'POIN (ARCH/ENGI/CORP/LADD), ' + stage_label(k), '', ''),
    (1116, 1143, 'stage', lambda k: 'slop, ' + stage_label(k), '', ''),
    (1144, 1171, 'stage', lambda k: 'STEP, ' + stage_label(k), lambda k: 'stage/cell/S%02d-step.bin' % k if k < 23 else '(none: new)', 'half the PC grid size'),
    (1172, 1172, 'stage', 'STEP variant, stage 02 Xia Pi', 'stage/cell/S02-step2.bin', ''),
    (1173, 1173, 'stage', 'STEP variant, stage 12 Fan Castle', 'stage/cell/S12-step2.bin', ''),
    (1174, 1174, 'stage', 'STEP variant, stage 25 Tong Gate (NEW)', '(none: new)', 'differs from 1169 in 1231 bytes'),
    (1175, 1176, 'effect', 'KSEF pool (314)', '', 'LINK'),
    (1177, 1329, 'effect', 'KSEF subset', '', 'LINK; sub-file 0 lists pool ids'),
    (1330, 1345, 'effect', 'large KSEF subset', '', 'LINK'),
    (1346, 1349, 'effect', 'effect data', '', '1346/1347 CLT2 palettes, 1348 TIM2 pack'),
    (1350, 1350, 'effect', 'fixed effects', 'effect/efffix.bin', 'header matches PC'),
    (1351, 1352, 'effect', 'effect data', '', ''),
    (1353, 1434, 'unknown', "82 records with header 0x51", '', ''),
    (1435, 1458, 'ui', 'UI screens / fonts', 'ui/*.lzp', 'mostly LZP2; 1445 MMAP, 1450 DIC* dictionary'),
    (1459, 1459, 'text', 'Musou character bios (23)', 'ui/narration (bios)', 'STR'),
    (1460, 1460, 'text', 'scenario objectives (63)', 'ui/stsel/snsel .mes', 'STR; 45-49 empty, 50-62 new'),
    (1461, 1461, 'text', 'Musou narration (23 chars x 12)', 'ui/narration_e.mes', 'STR'),
    (1462, 1462, 'text', 'Japanese help text (Shift-JIS)', '', 'STR'),
]


def classify(i):
    for a, b, cat, lab, pc, note in RANGES:
        if a <= i <= b:
            k = i - a
            lab = lab(k) if callable(lab) else lab
            pc = pc(k) if callable(pc) else pc
            return cat, lab, pc, note
    return 'unknown', '', '', ''


def parse_sec(d):
    """u32 n, u32 size[n], data from 0x20 (motion container shared with PC)."""
    if len(d) < 32:
        return None
    n = P.u32(d, 0)
    if not 1 <= n <= 6:
        return None
    sizes = struct.unpack_from('<%dI' % n, d, 4)
    start = (4 + 4 * n + 15) & ~15
    if start + sum(sizes) != len(d):
        return None
    out, o = [], start
    for s in sizes:
        out.append((o, s))
        o += s
    return out


def container(d):
    r = P.parse_link(d)
    if r:
        return 'LINK', r
    s = P.parse_strtab(d)
    if s and sum(len(x) for x in s) > 0.5 * len(d):
        return 'STR', s
    r = parse_sec(d)
    if r:
        return 'SEC', r
    r = P.parse_tbl(d)
    if r:
        return 'TBL', r
    r = P.parse_ofs(d)
    if r:
        return 'OFS', r
    return '', None


def sub_magics(d, kind, ch):
    if kind == 'STR':
        return 'strings'
    c = collections.Counter()
    for o, s in ch:
        c['empty' if s == 0 else P.magic(d[o:o + s]) if s >= 4 else 'short'] += 1
    return ' '.join('%s*%d' % kv for kv in c.most_common(6))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-o', '--out', default=os.path.join(P.ROOT, 'extracted', 'lists', 'ps2_census.csv'))
    a = ap.parse_args()
    rows = []
    for i in range(P.COUNT):
        raw = P.load(i, raw=True)
        d = P.load(i)
        kind, ch = container(d)
        cat, lab, pc, note = classify(i)
        rows.append(dict(id=i, stored='lzp2' if raw[:4] == b'LZP2' else 'raw', stored_size=len(raw),
                         size=len(d), magic=P.magic(d), container=kind,
                         sub_count=len(ch) if ch else '', sub_magics=sub_magics(d, kind, ch) if ch else '',
                         category=cat, label=lab, pc_equiv=pc, note=note))
    with open(a.out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    c = collections.Counter(r['category'] for r in rows)
    print('wrote %d rows to %s' % (len(rows), a.out))
    print(' '.join('%s=%d' % kv for kv in sorted(c.items())))


if __name__ == '__main__':
    main()
