"""PS3 DW6 Empires movesets and bullet rows -> DW6 PC (motion container, G1A_0042 -> _A1G2400).

The conversion functions are from SM5MOD (https://github.com/wxhwz/sm5mod,
tools/port_assets/common_readers.py), MIT License, Copyright (c) 2026 wxhwz.
The notice is in THIRD_PARTY_NOTICES.md. The check and the bullet remap argument are ours.

  python -I tools/ps3/moveset_ps3.py <iso|folder> check <extracted/pc/action/unit/motion>
  python -I tools/ps3/moveset_ps3.py <iso|folder> bullets <motion set id>
"""
import glob
import os
import struct
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empires  # noqa: E402
from g1m_ps3 import bswap32_bytes  # noqa: E402

BULLET_DATA = 5515        # 96-byte rows; ids 0-255 as on the PC, Empires' own rows after them
WEAPON_MODEL_DATA = 5478  # 32-byte rows, like the PC table


def split_5blk(blob: bytes, big_endian: bool) -> List[bytes]:
    e = ">" if big_endian else "<"
    hdr = struct.unpack_from(e + "8I", blob, 0)
    if hdr[0] != 5:
        raise ValueError(f"Expected 5-block header, got count={hdr[0]}")
    pos = 32
    blocks = []
    for sz in hdr[1:6]:
        blocks.append(blob[pos : pos + sz])
        pos += sz
    if pos != len(blob):
        raise ValueError(f"5-block size mismatch: {pos} != {len(blob)}")
    return blocks


def pack_5blk_le(blocks: List[bytes]) -> bytes:
    if len(blocks) != 5:
        raise ValueError(f"Expected 5 blocks, got {len(blocks)}")
    hdr = struct.pack("<8I", 5, *(len(b) for b in blocks), 0, 0)
    return hdr + b"".join(blocks)


def split_anim_block(blk: bytes, big_endian: bool) -> Tuple[int, List[bytes]]:
    e = ">" if big_endian else "<"
    cnt = struct.unpack_from(e + "I", blk, 0)[0]
    sizes = struct.unpack_from(f"{e}{cnt}I", blk, 4)
    pos = (4 + cnt * 4 + 15) & ~15
    items: List[bytes] = []
    for s in sizes:
        items.append(blk[pos : pos + s] if s else b"")
        pos += s
    if pos != len(blk):
        raise ValueError(f"Anim block cursor mismatch: {pos} != {len(blk)}")
    return cnt, items


def pack_anim_block_le(items: List[bytes]) -> bytes:
    cnt = len(items)
    hdr_end = (4 + cnt * 4 + 15) & ~15
    hdr = bytearray(hdr_end)
    struct.pack_into("<I", hdr, 0, cnt)
    for i, it in enumerate(items):
        if len(it) % 16 != 0:
            raise ValueError(f"Anim[{i}] size {len(it)} not 16B aligned")
        struct.pack_into("<I", hdr, 4 + i * 4, len(it))
    return bytes(hdr) + b"".join(items)


def convert_g1a(ps3_g1a: bytes, strip_bone0: bool = False) -> bytes:
    """Convert PS3 G1A_0042 -> PC _A1G2400 with optional virtual bone[0] strip."""
    if len(ps3_g1a) < 0x34 or ps3_g1a[:8] != b"G1A_0042":
        raise ValueError(f"Invalid PS3 G1A header: {ps3_g1a[:8]!r}")
    sz16 = struct.unpack_from(">I", ps3_g1a, 8)[0]
    if sz16 * 16 != len(ps3_g1a):
        raise ValueError(f"PS3 G1A size mismatch: {sz16 * 16} != {len(ps3_g1a)}")

    b12 = ps3_g1a[12]
    b13 = ps3_g1a[13]
    pc_b13 = ((b13 & 1) << 7) | (((b13 >> 1) & 7) << 4) | ((b13 >> 4) & 0xF)
    u0e = struct.unpack_from(">H", ps3_g1a, 14)[0]
    dur = struct.unpack_from(">f", ps3_g1a, 16)[0]
    data_off16 = struct.unpack_from(">I", ps3_g1a, 20)[0]
    n_sec = struct.unpack_from(">I", ps3_g1a, 0x20)[0]
    sub_off16 = struct.unpack_from(">I", ps3_g1a, 0x24)[0]

    nb1, maxb1 = struct.unpack_from(">2H", ps3_g1a, 0x30)
    t1_pairs = [struct.unpack_from(">2I", ps3_g1a, 0x34 + i * 8) for i in range(nb1)]

    has_bone0 = strip_bone0 and nb1 > 0 and t1_pairs[0][0] == 0
    if not has_bone0:
        out = bytearray(len(ps3_g1a))
        out[0:8] = b"_A1G2400"
        struct.pack_into("<IBBHfIII", out, 8, sz16, b12, pc_b13, u0e, dur, data_off16, 0, 0)
        out[0x20:] = bswap32_bytes(ps3_g1a[0x20:])
        struct.pack_into("<2H", out, 0x30, nb1, maxb1)
        if sub_off16 != 0:
            sub_pos = 0x20 + sub_off16 * 16
            nb2, maxb2 = struct.unpack_from(">2H", ps3_g1a, sub_pos)
            struct.pack_into("<2H", out, sub_pos, nb2, maxb2)
        return bytes(out)

    t1_new = t1_pairs[1:]
    has_t2 = sub_off16 != 0
    t2_pairs: List[Tuple[int, int]] = []
    t2_new: List[Tuple[int, int]] = []
    sub_pos = 0
    maxb2 = 0
    if has_t2:
        sub_pos = 0x20 + sub_off16 * 16
        nb2, maxb2 = struct.unpack_from(">2H", ps3_g1a, sub_pos)
        t2_pairs = [struct.unpack_from(">2I", ps3_g1a, sub_pos + 4 + i * 8) for i in range(nb2)]
        t2_new = [p for p in t2_pairs if p[0] != 0]

    old_data_base = data_off16 * 16
    old_bone0_off = 0x30 + t1_pairs[0][1] * 16
    all_t_offs = sorted(
        set(
            [0x30 + rel * 16 for _, rel in t1_pairs]
            + ([sub_pos + rel * 16 for _, rel in t2_pairs] if has_t2 else [])
        )
    )
    if all_t_offs[0] != old_bone0_off:
        raise ValueError(f"bone[0] track {old_bone0_off:#x} is not first track {all_t_offs[0]:#x}")
    old_bone1_off = all_t_offs[1] if len(all_t_offs) > 1 else old_data_base
    if len(all_t_offs) > 1:
        min_kept_srel16 = None
        for idx_o, toff in enumerate(all_t_offs[1:]):
            nxt_o = all_t_offs[idx_o + 2] if idx_o + 2 < len(all_t_offs) else old_data_base
            p = toff + 4
            while p + 8 <= nxt_o:
                kcnt, srel = struct.unpack_from(">2I", ps3_g1a, p)
                if kcnt == 0 and srel == 0:
                    break
                abs_spline_pos = toff + srel * 16
                if abs_spline_pos < old_data_base:
                    raise ValueError(f"Spline before data_base: {abs_spline_pos:#x} < {old_data_base:#x}")
                rel_from_data16 = (abs_spline_pos - old_data_base) // 16
                if min_kept_srel16 is None or rel_from_data16 < min_kept_srel16:
                    min_kept_srel16 = rel_from_data16
                p += 8
        b0_data_bytes = (min_kept_srel16 or 0) * 16
    else:
        b0_data_bytes = len(ps3_g1a) - old_data_base
    if b0_data_bytes < 0 or b0_data_bytes % 16 != 0:
        raise ValueError(f"Unexpected bone[0] keyframe payload span: {b0_data_bytes}")

    t1_end_raw = 0x30 + 4 + len(t1_new) * 8
    new_sub_pos = (t1_end_raw + 15) & ~15
    if has_t2:
        new_sub_off16 = (new_sub_pos - 0x20) // 16
        t2_end_raw = new_sub_pos + 4 + len(t2_new) * 8
        new_tracks_base = (t2_end_raw + 15) & ~15
    else:
        new_sub_off16 = 0
        new_tracks_base = new_sub_pos

    kept_tracks_bytes = old_data_base - old_bone1_off
    new_data_base = new_tracks_base + kept_tracks_bytes
    if new_data_base % 16 != 0:
        raise ValueError(f"Unaligned new_data_base: {new_data_base}")
    new_data_off16 = new_data_base // 16
    delta_spline16 = b0_data_bytes // 16

    kept_data = bswap32_bytes(ps3_g1a[old_data_base + b0_data_bytes :])
    total_len = new_data_base + len(kept_data)
    if total_len % 16 != 0:
        raise ValueError(f"Unaligned output G1A length: {total_len}")

    out = bytearray(total_len)
    out[0:8] = b"_A1G2400"
    struct.pack_into("<IBBHfIII", out, 8, total_len // 16, b12, pc_b13, u0e, dur, new_data_off16, 0, 0)
    struct.pack_into("<4I", out, 0x20, n_sec, new_sub_off16, 0, 0)

    struct.pack_into("<2H", out, 0x30, len(t1_new), maxb1)
    for i, (bid, old_rel16) in enumerate(t1_new):
        old_pos = 0x30 + old_rel16 * 16
        new_pos = (old_pos - old_bone1_off) + new_tracks_base
        struct.pack_into("<2I", out, 0x34 + i * 8, bid, (new_pos - 0x30) // 16)

    if has_t2:
        struct.pack_into("<2H", out, new_sub_pos, len(t2_new), maxb2)
        for i, (bid, old_rel16) in enumerate(t2_new):
            old_pos = sub_pos + old_rel16 * 16
            new_pos = (old_pos - old_bone1_off) + new_tracks_base
            struct.pack_into("<2I", out, new_sub_pos + 4 + i * 8, bid, (new_pos - new_sub_pos) // 16)

    track_bytes = bytearray(bswap32_bytes(ps3_g1a[old_bone1_off:old_data_base]))
    for idx_o, toff in enumerate(all_t_offs[1:]):
        rel_in_tb = toff - old_bone1_off
        next_rel = (
            all_t_offs[idx_o + 2] - old_bone1_off
            if idx_o + 2 < len(all_t_offs)
            else len(track_bytes)
        )
        p = rel_in_tb + 4
        while p + 8 <= next_rel:
            kcnt, srel = struct.unpack_from("<2I", track_bytes, p)
            if kcnt == 0 and srel == 0:
                break
            if srel < delta_spline16:
                raise ValueError(f"Track spline rel underflow: {srel} < {delta_spline16}")
            struct.pack_into("<I", track_bytes, p + 4, srel - delta_spline16)
            p += 8

    out[new_tracks_base:new_data_base] = track_bytes
    out[new_data_base:] = kept_data
    return bytes(out)


def g1a_max_bone_id(pc_g1a: bytes) -> int:
    if not pc_g1a:
        return -1
    nb1, _maxb1 = struct.unpack_from("<2H", pc_g1a, 0x30)
    mx = -1
    for i in range(nb1):
        bid = struct.unpack_from("<I", pc_g1a, 0x34 + i * 8)[0]
        if bid > mx:
            mx = bid
    return mx


def convert_mov_block(ps3_b0: bytes) -> bytes:
    if len(ps3_b0) != 512 * 64:
        raise ValueError(f"Unexpected MOV block size: {len(ps3_b0)}")
    out = bytearray(len(ps3_b0))
    for row in range(512):
        r = ps3_b0[row * 64 : (row + 1) * 64]
        f0, f1, anim_id = struct.unpack_from(">III", r, 0)
        h0c = struct.unpack_from(">H", r, 0x0C)[0]
        b0e_13 = r[0x0E:0x14]
        u14, u18 = struct.unpack_from(">II", r, 0x14)
        b1c_23 = r[0x1C:0x24]
        # Four pairs of sound cue and frame. No cue is 0x1FF on the disc and 0xFF on the PC, but the disc also has
        # a real cue 0xFF (six hits of Meng Huo): it becomes 0x101, see slot42_voice.cpp.
        shorts = list(struct.unpack_from(">8H", r, 0x24))
        for k in range(0, 8, 2):
            if shorts[k] == 0xFF and shorts[k + 1] < 0x1FF:
                shorts[k] = 0x101
        shorts = [0x00FF if x == 0x01FF else x for x in shorts]
        tail = struct.unpack_from(">3I", r, 0x34)

        if f1 & 0x10000000:
            f0 |= 0x00002000
        f1 &= ~0x18000000
        if 14 <= row <= 21 and (f0 != 0 or anim_id != 0):
            f0 |= 0x00002000

        if f0 != 0 or anim_id != 0:
            if row == 11:
                f0 |= 0x80000000
            elif row in (27, 28, 31, 32, 33, 34, 35, 36):
                f0 &= ~0x00000010
            elif row in (82, 83):
                f0 &= ~0x00000100
            elif row == 361:
                f0 |= 0x00080000
            elif row == 406:
                f1 &= ~0x00100000
                if b0e_13[2] == 5:
                    b0e_13 = b0e_13[:2] + b"\x00" + b0e_13[3:]

        struct.pack_into(
            "<IIIH6sII8s8H3I",
            out,
            row * 64,
            f0, f1, anim_id, h0c, b0e_13, u14, u18, b1c_23, *shorts, *tail,
        )
    return bytes(out)


def bullet_id(value: int, remap: Optional[Dict[int, int]], row: int) -> int:
    """PS3 bullet ids are u16, PC ones u8 (0xFF = no bullet)."""
    if value in (0x00FF, 0x01FF, 0xFFFF) and not (remap and value in remap):
        return 0xFF
    if remap and value in remap:
        return remap[value]
    if value > 0xFF:
        raise ValueError(f"attack record {0x140 + row:#x} uses Empires bullet {value}, which has no PC row")
    return value


def convert_atk_block(ps3_b1: bytes, bullet_remap: Optional[Dict[int, int]] = None) -> bytes:
    if len(ps3_b1) != 192 * 64:
        raise ValueError(f"Unexpected ATK block size: {len(ps3_b1)}")
    out = bytearray(len(ps3_b1))
    for row in range(192):
        r = ps3_b1[row * 64 : (row + 1) * 64]
        u00, u04 = struct.unpack_from(">II", r, 0)
        u08 = struct.unpack_from(">H", r, 0x08)[0]
        b0a_11 = r[0x0A:0x12]
        u12 = struct.unpack_from(">H", r, 0x12)[0]
        b14_15 = r[0x14:0x16]
        u16 = struct.unpack_from(">H", r, 0x16)[0]
        b18_1f = r[0x18:0x20]
        u20 = struct.unpack_from(">H", r, 0x20)[0]
        b22_23 = r[0x22:0x24]
        u24 = struct.unpack_from(">H", r, 0x24)[0]
        b26_27 = r[0x26:0x28]
        u28 = struct.unpack_from(">H", r, 0x28)[0]
        b2a_2b = r[0x2A:0x2C]
        u2c = struct.unpack_from(">H", r, 0x2C)[0]
        b2e_2f = r[0x2E:0x30]
        tail16 = r[0x30:0x40]
        b28 = bullet_id(u28, bullet_remap, row)
        b2c = bullet_id(u2c, bullet_remap, row)
        struct.pack_into(
            "<IIH8sH2sH8sH2sH2sB2sB2s16s2s",
            out,
            row * 64,
            u00, u04, u08, b0a_11, u12, b14_15, u16, b18_1f,
            u20, b22_23, u24, b26_27, b28, b2a_2b, b2c, b2e_2f,
            tail16, b"\x00\x00",
        )
    return bytes(out)


def convert_moveset_5blk(ps3_blob: bytes, bullet_remap: Optional[Dict[int, int]] = None) -> Tuple[bytes, dict]:
    blks = split_5blk(ps3_blob, big_endian=True)
    pc_b0 = convert_mov_block(blks[0])
    pc_b1 = convert_atk_block(blks[1], bullet_remap)

    out_anim_blks: List[bytes] = []
    anim_counts: List[int] = []
    max_body_bone = -1
    for bi in (2, 3, 4):
        _cnt, items = split_anim_block(blks[bi], big_endian=True)
        strip_b0 = (bi == 2)
        conv_items: List[bytes] = []
        non_empty = 0
        for it in items:
            if it:
                c = convert_g1a(it, strip_bone0=strip_b0)
                if bi == 2:
                    mb = g1a_max_bone_id(c)
                    if mb > max_body_bone:
                        max_body_bone = mb
                conv_items.append(c)
                non_empty += 1
            else:
                conv_items.append(b"")
        out_anim_blks.append(pack_anim_block_le(conv_items))
        anim_counts.append(non_empty)

    out_blob = pack_5blk_le([pc_b0, pc_b1, *out_anim_blks])
    return out_blob, {
        "bytes": len(out_blob),
        "b2_anims": anim_counts[0],
        "b3_anims": anim_counts[1],
        "b4_anims": anim_counts[2],
        "max_body_bone_id": max_body_bone,
    }


def build_preview_bin2(pc_moveset_blob: bytes, pc_template_bin2: bytes) -> bytes:
    """Build standard PC 5-block .bin2 preview motion from converted main moveset."""
    m_blks = split_5blk(pc_moveset_blob, big_endian=False)
    t_blks = split_5blk(pc_template_bin2, big_endian=False)

    b0 = bytearray(t_blks[0])
    b0[0:64] = m_blks[0][0:64]
    b1 = t_blks[1]

    out_anim: List[bytes] = []
    for bi in (2, 3, 4):
        cnt, items = split_anim_block(m_blks[bi], big_endian=False)
        only0 = [items[0]] + [b""] * (cnt - 1)
        out_anim.append(pack_anim_block_le(only0))
    return pack_5blk_le([bytes(b0), b1, *out_anim])



def check(archive, folder: str) -> int:
    """Convert every shared set and compare it with the PC game's own file."""
    import collections
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'anim'))
    import g1a
    act, atk, anims, parsed, bad = collections.Counter(), collections.Counter(), 0, 0, 0
    act_same = atk_same = act_used = atk_used = anim_equal = anim_both = 0
    for path in sorted(glob.glob(os.path.join(folder, '*.bin'))):
        name = os.path.basename(path)
        if not name[:2].isdigit() or int(name[:2]) > 40:
            continue
        k = int(name[:2])
        pc = split_5blk(open(path, 'rb').read(), False)
        blob, _ = convert_moveset_5blk(archive.load(empires.MOVESET + k), {n: 0xFE for n in range(0x100, 0x140)})
        ours = split_5blk(blob, False)
        for sec, rows, hist in ((0, 512, act), (1, 192, atk)):
            for r in range(rows):
                a, b = ours[sec][r * 64:r * 64 + 64], pc[sec][r * 64:r * 64 + 64]
                if not any(b) and not any(a):
                    continue
                same = a == b
                if sec == 0:
                    act_used += 1
                    act_same += same
                else:
                    atk_used += 1
                    atk_same += same
                hist.update(o for o in range(64) if a[o] != b[o])
        for sec in (2, 3, 4):
            _n, mine = split_anim_block(ours[sec], False)
            _n, theirs = split_anim_block(pc[sec], False)
            for a, b in zip(mine, theirs):
                if a:
                    anims += 1
                    try:
                        parsed += g1a.write(g1a.parse(a)) == a
                    except Exception as e:  # noqa: BLE001 - counted and shown
                        bad += 1
                        if bad < 5:
                            print(name, 'section', sec, e)
                if a and b:
                    anim_both += 1
                    anim_equal += a == b
    print(f'action records equal {act_same}/{act_used}; differing bytes', sorted((hex(o), n) for o, n in act.items()))
    print(f'attack records equal {atk_same}/{atk_used}; differing bytes', sorted((hex(o), n) for o, n in atk.items()))
    print(f'animations {anims}: parse and write back identical {parsed}, errors {bad}; '
          f'present on both {anim_both}, byte-identical {anim_equal}')
    return bad


def bullets(archive, set_id: int) -> None:
    table = archive.load(BULLET_DATA)
    sec1 = split_5blk(archive.load(empires.MOVESET + set_id), True)[1]
    refs: Dict[int, List[str]] = {}
    for r in range(192):
        for o in (0x28, 0x2C):
            v = struct.unpack_from('>H', sec1, r * 64 + o)[0]
            if v not in (0x1FF, 0xFFFF):
                refs.setdefault(v, []).append(f'{0x140 + r:#x}')
    for v, recs in sorted(refs.items()):
        row = table[v * 96:v * 96 + 96]
        size = struct.unpack_from('>2H', row, 0x44)
        print(v, 'flags %08x' % struct.unpack_from('>I', row, 0x40)[0], 'size', size, 'life', row[0x0E],
              'model', row[0x52], 'effect', row[0x53], ' '.join(recs))


def main() -> int:
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 4 or sys.argv[2] not in ('check', 'bullets'):
        print(__doc__)
        return 2
    archive = empires.Archive(sys.argv[1])
    if sys.argv[2] == 'check':
        return 1 if check(archive, sys.argv[3]) else 0
    bullets(archive, int(sys.argv[3]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
