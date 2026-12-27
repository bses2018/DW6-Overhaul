"""Build Meng Huo for his own slot (officer 41, src/game/slot42_content.cpp): body, costumes, moveset, stone
pillar and effects.

  python -I tools/ps3/menghuo_kit.py [--on-xu-zhu] <iso|folder> <extracted/pc> <base mods folder> [more ...] <out mods folder>

His own files go to guests/menghuo. The pillar takes weapon model 147, the "Soldier Rapier" no unit of the
game carries: weapon rows 144-146 already point at it with his grip class and attack values.
--on-xu-zhu builds the earlier test instead: moves and pillar on Xu Zhu's slot (set 17, weapon 54).

The base folders hold the merged six-character tables; a file comes from the first one that has it
(extracted/port/guests/six_effects/mods from effects_ps3.py, then extracted/port/kits/ALL/mods).
The rows those ports use are kept. See docs/re/character_import.md section 8 for each decision.
"""
import glob
import os
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'anim'), os.path.join(os.path.dirname(HERE), 'moveset')]
import empires  # noqa: E402
import effects_ps3 as fx  # noqa: E402
import g1a  # noqa: E402
import g1m_ps3  # noqa: E402
import moveset_ps3 as ms  # noqa: E402
import victory_camera as VC  # noqa: E402

PILLAR = 147, 'W147_SoldierRapier0', (144, 145, 146)       # weapon model, file, rows of WeaponData
ON_XU_ZHU = 54, 'W054_Kyocho0', (51, 52, 53)
PILLAR_BOX = 126                      # row in Empires' WeaponModelData
# Rows no motion file, chain or exe constant uses (0x30-0xEF), in the merged table as well.
FREE_ROWS = [84, 115, 116, 119, 120, 121, 131, 135, 140, 149, 156, 168, 173, 174, 178,
             198, 199, 200, 204, 208, 228, 229, 231, 234]
EMPIRES_ONLY = range(0x1B1, 0x1C0)    # officer tactics; blank on every PC set
ROCK = 174                            # stands in for the coconut (always loaded)
# Effects: PS3 197/198 are PC 192/193 (stock rows 51/53). The others go to PC effects that have
# count 0 and that no bullet row uses (the same slots as in SM5MOD).
EFFECT = {197: 192, 198: 193}
NEW_EFFECT = {199: 273, 200: 274, 233: 174, 234: 201, 235: 232, 276: 233, 277: 267, 292: 142, 293: 143}
EFFECT.update(NEW_EFFECT)
# Victory and defeat camera: Empires entry 688 holds 34 cameras x 2 (won, lost), number 33 is his. Here it follows the
# 28 cameras of the PC and the six of the PS2 movesets; must match g_wincam_own in src/game/ps2content.cpp.
CAMERAS, HIS_CAMERA, CAMERA = 688, 33, 34


def rec(block, r):
    return bytes(block[r * 64:r * 64 + 64])


def shared_sets(archive, pc_dir, remap):
    """(Empires, PC) block pairs of the sets both games own unchanged."""
    out = []
    for path in sorted(glob.glob(os.path.join(pc_dir, 'action/unit/motion/*.bin'))):
        k = os.path.basename(path)[:2]
        # 20, 22, 23, 27, 30, 40: clones on the PC; 2, 7, 16, 39: edited per character
        if not k.isdigit() or int(k) > 40 or int(k) in (2, 7, 16, 20, 22, 23, 27, 30, 39, 40):
            continue
        e = ms.split_5blk(ms.convert_moveset_5blk(archive.load(empires.MOVESET + int(k)), remap)[0], False)
        out.append((e, ms.split_5blk(open(path, 'rb').read(), False)))
    return out


def pc_rules(blocks, pairs, stock):
    """Generic records: take the PC record of the set that has the same Empires record.
    The PC sets have a clip of their own at 0x173/0x174/0x17A/0x19F where Empires reuses another
    one; he has only the reused clip, so an animation id he cannot play is not taken over."""
    own = {i for i, a in enumerate(ms.split_anim_block(blocks[2], False)[1]) if a}
    act, atk = bytearray(blocks[0]), bytearray(blocks[1])
    log = Counter()
    for sec, buf, base in ((0, act, 0), (1, atk, 0x140)):
        for r in range(len(buf) // 64):
            slot = base + r
            if slot in EMPIRES_ONLY:
                buf[r * 64:r * 64 + 64] = rec(stock[sec], r)
                log['blank'] += 1
                continue
            changed = [(rec(e[sec], r), rec(p[sec], r)) for e, p in pairs if rec(e[sec], r) != rec(p[sec], r)]
            if len(changed) < 25:
                continue
            mine = rec(buf, r)
            match = Counter(p for e, p in changed if e == mine)
            if match:
                new = bytearray(match.most_common(1)[0][0])
                if sec == 0:
                    old_id, new_id = (struct.unpack_from('<I', x, 8)[0] for x in (mine, new))
                    if old_id in own and new_id not in own and new_id != 0x1FF:
                        new[8:12] = mine[8:12]
                        log[f'own clip kept {slot:#x}'] += 1
                buf[r * 64:r * 64 + 64] = new
                log['matched'] += 1
                continue
            for o in range(64):       # his own record: only the bytes the PC changed on every set
                deltas = {(e[o], p[o]) for e, p in changed}
                if len(deltas) == 1 and mine[o] == next(iter(deltas))[0]:
                    buf[r * 64 + o] = next(iter(deltas))[1]
            log[f'by byte {slot:#x}'] += 1
    return bytes(act), bytes(atk), log


def bullet_row(p, effect):
    h = lambda o: struct.unpack_from('>H', p, o)[0]  # noqa: E731
    o = bytearray(96)
    struct.pack_into('<2I', o, 0, *struct.unpack_from('>2I', p, 0))
    for a in (0x08, 0x12, 0x16, 0x20, 0x24):
        struct.pack_into('<H', o, a, h(a))
    for a, b in ((0x0A, 0x12), (0x14, 0x16), (0x18, 0x20), (0x22, 0x24), (0x26, 0x28)):
        o[a:b] = p[a:b]
    o[0x28], o[0x29:0x2B], o[0x2B] = min(h(0x28), 255), p[0x2A:0x2C], min(h(0x2C), 255)
    o[0x2C:0x2E], o[0x2E:0x36] = p[0x2E:0x30], p[0x30:0x38]
    flags = struct.unpack_from('>I', p, 0x40)[0]
    struct.pack_into('<I', o, 0x40, (flags & 0x7FF) | ((flags >> 12) << 11))
    struct.pack_into('<2H', o, 0x44, h(0x44), h(0x46))
    o[0x48:0x4E] = p[0x48:0x4E]
    if h(0x4E) < 0xFF or h(0x50) < 0xFF:
        raise ValueError('chained bullet: not needed by Meng Huo, not handled')
    o[0x4E], o[0x4F] = 0, 0xFF
    if p[0x52] not in (0xFF, 204):
        raise ValueError(f'bullet model {p[0x52]}')
    o[0x50] = 0xFF if p[0x52] == 0xFF else ROCK
    o[0x51] = effect
    o[0x52], o[0x53] = p[0x54], p[0x55]
    return bytes(o)


def pc_layout(block):
    """His tracks are stored in another order than on the PC: rewrite each animation in the PC layout."""
    def content(g):
        return [[(bone, g.tracks[t].type, [(c.keys, c.times) for c in g.tracks[t].curves])
                 for bone, t in group] for group in g.groups], g.duration, g.flags
    items, top = [], 0
    for item in ms.split_anim_block(block, False)[1]:
        if item:
            old = g1a.parse(item, strict=False)
            item = g1a.write(old)
            if content(g1a.parse(item)) != content(old):
                raise SystemExit('animation changed when rewritten')
            top = max(top, ms.g1a_max_bone_id(item))
        items.append(item)
    return ms.pack_anim_block_le(items), top


def joint_ids(g1m):
    """Animation id -> joint table of a PC model (0xFFFF = none)."""
    off, = struct.unpack_from('<I', g1m, 12)
    while g1m[off:off + 4] != b'SM1G':
        off += struct.unpack_from('<I', g1m, off + 8)[0]
    count, = struct.unpack_from('<H', g1m, off + 22)
    return struct.unpack_from(f'<{count}H', g1m, off + 28)


def cameras(wlview, archive):
    """camera/wlview.bin with his camera. Without the PS2 disc the six places before it repeat the camera those
    movesets have without it, because the DLL uses the places as soon as they are there."""
    have = VC.container(wlview)[:2 * CAMERA]
    for motion_set, cam in VC.PORT_CAMS[len(have) // 2 - VC.STOCK_CAMS:]:
        if cam != len(have) // 2:
            raise SystemExit(f'wlview.bin: {len(have)} entries')
        have += have[2 * VC.STOCK_MAP[motion_set]:][:2]
    raw = archive.load(CAMERAS)
    for mode in (0, 1):
        start, size = struct.unpack_from('>2I', raw, 4 + 8 * (2 * HIS_CAMERA + mode))
        have.append(ms.convert_g1a(raw[start:start + size]))
    return VC.pack_container(have)


def main():
    on_xu_zhu = '--on-xu-zhu' in sys.argv
    if on_xu_zhu:
        sys.argv.remove('--on-xu-zhu')
    weapon, weapon_file, weapon_rows = ON_XU_ZHU if on_xu_zhu else PILLAR
    if len(sys.argv) < 5:
        print(__doc__)
        return 2
    archive, pc_dir, out = empires.Archive(sys.argv[1]), sys.argv[2], sys.argv[-1]
    base, pc = fx.reader(*sys.argv[3:-1], pc_dir), fx.reader(pc_dir)
    motion, model = 'action/unit/motion/', 'action/weapon/model/'
    table = bytearray(base(motion + 'BulletData.bin'))
    stock_table = pc(motion + 'BulletData.bin')
    stock = ms.split_5blk(pc(motion + '17Kyocho.bin'), False)

    # 1. which Empires bullets he really needs (outside the Empires-only slots)
    raw = archive.load(empires.MENG_HUO['moveset'])
    sec1, need = ms.split_5blk(raw, True)[1], set()
    for r in range(192):
        if 0x140 + r not in EMPIRES_ONLY:
            need |= {struct.unpack_from('>H', sec1, r * 64 + o)[0] for o in (0x28, 0x2C)}
    need = sorted(need - {0x1FF, 0xFFFF, 35})     # 35 is the PC's own row 35
    if len(need) > len(FREE_ROWS):
        raise SystemExit(f'{len(need)} bullets, {len(FREE_ROWS)} free rows')
    remap = dict(zip(need, FREE_ROWS))
    ps3 = archive.load(ms.BULLET_DATA)
    for src, dst in remap.items():
        if table[dst * 96:dst * 96 + 96] != stock_table[dst * 96:dst * 96 + 96]:
            raise SystemExit(f'row {dst} is already changed by another port')
        p = ps3[src * 96:src * 96 + 96]
        effect = 0xFF
        if p[0x53] != 0xFF and p[0x53] + 125 in EFFECT:
            effect = EFFECT[p[0x53] + 125] - 124
        table[dst * 96:dst * 96 + 96] = bullet_row(p, effect)

    # 2. moveset
    everything = {i: remap.get(i, 0xFE) for i in range(0x100, 0x140)} | remap
    blocks = ms.split_5blk(ms.convert_moveset_5blk(raw, everything)[0], False)
    pairs = shared_sets(archive, pc_dir, {i: 0xFE for i in range(0x100, 0x140)})
    act, atk, log = pc_rules(blocks, pairs, stock)
    act, swaps = bytearray(act), 0
    for r in range(512):
        if act[r * 64 + 0x11] in (4, 5):          # palm tree / mushroom: weapon row 174 on the PC
            act[r * 64 + 0x11], swaps = 0xFF, swaps + 1
    # sec3/sec4 animate the palm tree and the mushroom; the pillar has one joint
    body, top = pc_layout(blocks[2])
    if 0xFFFF in joint_ids(g1m_ps3.convert_g1m(archive.load(empires.MENG_HUO['body'])))[:top + 1]:
        raise SystemExit(f'the body has no joint for every animation id up to {top}')
    moveset = ms.pack_5blk_le([bytes(act), atk, body, stock[3], stock[4]])
    preview = ms.build_preview_bin2(moveset, pc(motion + '17Kyocho.bin2'))

    # 3. checks
    new = ms.split_5blk(moveset, False)
    used = {new[1][r * 64 + o] for r in range(192) for o in (0x28, 0x2B)} - {0xFF}
    if not used <= set(remap.values()) | {35}:
        raise SystemExit(f'unexpected bullet rows {sorted(used)}')

    # 4. weapon
    data, boxes = bytearray(base(model + 'WeaponData.bin')), bytearray(base(model + 'WeaponModelData.bin'))
    for row in weapon_rows:
        if data[row * 16:row * 16 + 2] != bytes((0xFF, weapon)):
            raise SystemExit(f'weapon row {row} is not the stock one')
        if on_xu_zhu:
            data[row * 16 + 2] = 1                # his grip class in Empires
        elif data[row * 16 + 2] != 1:
            raise SystemExit(f'weapon row {row} has another grip class')
    box = struct.unpack_from('>8f', archive.load(ms.WEAPON_MODEL_DATA), PILLAR_BOX * 32)
    struct.pack_into('<8f', boxes, weapon * 32, *box)

    files = {
        motion + 'BulletData.bin': bytes(table),
        model + 'WeaponModelData.bin': bytes(boxes),
        model + weapon_file + '.g1m': g1m_ps3.convert_g1m(archive.load(empires.MENG_HUO['weapons'][0])),
        model + weapon_file + '.g1t': g1m_ps3.convert_g1t(archive.load(empires.MENG_HUO['weapon_textures'][0])),
    }
    if on_xu_zhu:
        files |= {motion + '17Kyocho.bin': moveset, motion + '17Kyocho.bin2': preview,
                  model + 'WeaponData.bin': bytes(data)}
    else:
        mine = 'guests/menghuo/'
        costumes = [g1m_ps3.convert_g1t(archive.load(i)) for i in
                    (empires.MENG_HUO['costume_a'], empires.MENG_HUO['costume_b'])]
        files['camera/wlview.bin'] = cameras(base('camera/wlview.bin'), archive)
        files |= {mine + 'moves.bin': moveset, mine + 'preview.bin2': preview,
                  mine + 'body.g1m': g1m_ps3.convert_g1m(archive.load(empires.MENG_HUO['body'])),
                  mine + 'costume_a.g1t': costumes[0], mine + 'costume_b.g1t': costumes[1]}
    files.update(fx.effect_files(archive, base, NEW_EFFECT))
    fx.write_files(out, files)
    print('bullets', remap)
    print('records', dict(log), '| weapon swaps removed', swaps, '| highest bone', top, '| box', box[:6])
    return 0


if __name__ == '__main__':
    sys.exit(main())
