"""PS3 DW6 Empires models and textures -> DW6 PC (G1M_0034 -> _M1G2300, G1TG0050 -> GT1G0500).

The conversion functions are from SM5MOD (https://github.com/wxhwz/sm5mod,
tools/port_assets/common_readers.py), MIT License, Copyright (c) 2026 wxhwz.
The notice is in THIRD_PARTY_NOTICES.md. The check against the PC files is ours.

  python -I tools/ps3/g1m_ps3.py <iso|folder> check <extracted/pc/action/unit/model>
  python -I tools/ps3/g1m_ps3.py <iso|folder> body <character id 0-41> <out.g1m>
  python -I tools/ps3/g1m_ps3.py <iso|folder> texture <archive id> <out.g1t>
"""
import os
import struct
import sys
from typing import Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import empires  # noqa: E402

BITREV8 = bytes(int(f'{i:08b}'[::-1], 2) for i in range(256))
NIBSWAP8 = bytes((i >> 4) | ((i & 15) << 4) for i in range(256))


def bswap32_bytes(data: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return b""
    if (n & 3) != 0:
        raise ValueError(f"bswap32_bytes length {n} not multiple of 4")
    cnt = n >> 2
    vals = struct.unpack(f">{cnt}I", data)
    return struct.pack(f"<{cnt}I", *vals)


def bswap16_bytes(data: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return b""
    if (n & 1) != 0:
        raise ValueError(f"bswap16_bytes length {n} not multiple of 2")
    cnt = n >> 1
    vals = struct.unpack(f">{cnt}H", data)
    return struct.pack(f"<{cnt}H", *vals)


def convert_g1t(data: bytes, is_minimap: bool = False) -> bytes:
    """Convert PS3 G1TG 0050/0060 (plat=1) -> PC GT1G 0500 (plat=0).
    For 3D textures (DXT1/3/5), pixel payload is copied verbatim.
    For minimaps (fmt=0x01 ARGB8 linear), pixels are bswap32'd to BGRA8."""
    if not data:
        return b""
    magic, ver, total_sz, hdr_sz, tex_cnt, plat = struct.unpack_from(">4s4sIIII", data, 0)
    if magic != b"G1TG":
        raise ValueError(f"Bad G1T magic {magic!r}")
    if ver not in (b"0050", b"0060"):
        raise ValueError(f"Unexpected G1T version {ver!r}")
    if plat != 1:
        raise ValueError(f"Unexpected G1T platform {plat}")

    out = bytearray(data)
    struct.pack_into("<4s4sIIII", out, 0, b"GT1G", b"0500", total_sz, hdr_sz, tex_cnt, 0)
    table_end = hdr_sz + tex_cnt * 4
    out[24:table_end] = bswap32_bytes(data[24:table_end])

    offs = struct.unpack_from(f">{tex_cnt}I", data, hdr_sz)
    for i, rel_off in enumerate(offs):
        tex_pos = hdr_sz + rel_off
        next_pos = (hdr_sz + offs[i + 1]) if (i + 1 < tex_cnt) else len(data)
        b0, fmt, dim, b3, b4, b5, b6, b7 = data[tex_pos : tex_pos + 8]
        if b7 != 0:
            raise ValueError(f"Unsupported G1T ext_flag={b7:#x} in tex {i}")
        out[tex_pos + 0] = NIBSWAP8[b0]
        out[tex_pos + 1] = fmt
        out[tex_pos + 2] = NIBSWAP8[dim]
        out[tex_pos + 3] = NIBSWAP8[b3]
        out[tex_pos + 4] = NIBSWAP8[b4]
        out[tex_pos + 5] = NIBSWAP8[b5]
        out[tex_pos + 6] = NIBSWAP8[b6]
        out[tex_pos + 7] = b7

        if is_minimap:
            if fmt != 0x01:
                raise ValueError(f"Unexpected minimap G1T fmt={fmt:#x}")
            pix_start = tex_pos + 8
            out[pix_start:next_pos] = bswap32_bytes(data[pix_start:next_pos])
        else:
            if fmt not in (0x06, 0x07, 0x08):
                raise ValueError(f"Unexpected 3D G1T fmt={fmt:#x}")
    return bytes(out)


def convert_g1ms_0032(chunk: bytes) -> bytes:
    tag, ver, csz, hdr_sz = struct.unpack_from(">4s4sII", chunk, 0)
    if tag != b"G1MS" or ver not in (b"0031", b"0032"):
        raise ValueError(f"Unexpected G1MS {tag!r} {ver!r}")
    b0 = BITREV8[chunk[16]]
    n_bones, n_ids, n_groups, pad_u16 = struct.unpack_from(">HHHH", chunk, 20)
    out = bytearray(struct.pack("<4s4sII", b"SM1G", b"1300", csz, hdr_sz))
    out.extend(bytes((b0, chunk[17], chunk[18], chunk[19])))
    out.extend(struct.pack("<HHHH", n_bones, n_ids, n_groups, pad_u16))
    out.extend(bswap16_bytes(chunk[28:hdr_sz]))
    out.extend(bswap32_bytes(chunk[hdr_sz:]))
    if len(out) != len(chunk):
        raise ValueError(f"SM1G len mismatch: {len(out)} != {len(chunk)}")
    return bytes(out)


def convert_coll_0012(chunk: bytes) -> bytes:
    tag, ver, csz, cnt = struct.unpack_from(">4s4sII", chunk, 0)
    if tag != b"COLL" or ver != b"0012":
        raise ValueError(f"Unexpected COLL {tag!r} {ver!r}")
    out = bytearray(struct.pack("<4s4sII", b"LLOC", b"2100", csz, cnt))
    pos = 16
    for _ in range(cnt):
        sub_hi, sub_lo, ssz = struct.unpack_from(">HHI", chunk, pos)
        out.extend(struct.pack("<HHI", sub_lo, sub_hi, ssz))
        out.extend(bswap32_bytes(chunk[pos + 8 : pos + ssz]))
        pos += ssz
    if pos != csz:
        raise ValueError(f"COLL cursor mismatch: {pos} != {csz}")
    return bytes(out)


def convert_nuno_0024(chunk: bytes) -> bytes:
    """Convert PS3 NUNO 0024 -> PC ONUN 3200 (cloth & ponytail/tassel physics)."""
    tag, ver, csz, n_sub = struct.unpack_from(">4s4sII", chunk, 0)
    if tag != b"NUNO" or ver != b"0024":
        raise ValueError(f"Unexpected NUNO {tag!r} {ver!r}")
    subs_out = bytearray()
    pos = 16
    for _ in range(n_sub):
        sub_hi, sub_lo, ssz, cnt = struct.unpack_from(">HHII", chunk, pos)
        if sub_lo == 1:
            sub_body = bytearray()
            ep = pos + 12
            for _ in range(cnt):
                _u0, n_pts, n_w, n_i1, n_i2, n_coll = struct.unpack_from(">6I", chunk, ep)
                sub_body.extend(bswap32_bytes(chunk[ep : ep + 0x48]))
                h48, b4a, b4b = struct.unpack_from(">HBB", chunk, ep + 0x48)
                sub_body.extend(struct.pack("<HBB", h48, b4a, b4b))
                sub_body.extend(bswap32_bytes(chunk[ep + 0x4C : ep + 0x54]))
                ep += 0x64
                pts_sz = n_pts * 40
                sub_body.extend(bswap32_bytes(chunk[ep : ep + pts_sz]))
                ep += pts_sz
                for _ in range(n_w):
                    sub_body.extend(bswap32_bytes(chunk[ep : ep + 0x24]))
                    sub_body.extend(chunk[ep + 0x24 : ep + 0x28])
                    sub_body.extend(bswap32_bytes(chunk[ep + 0x28 : ep + 0x30]))
                    ep += 0x30
                tail_sz = (n_i1 + n_i2 + n_coll) * 4
                sub_body.extend(bswap32_bytes(chunk[ep : ep + tail_sz]))
                ep += tail_sz
            if ep != pos + ssz:
                raise ValueError(f"NUNO sub1 cursor mismatch: {ep} != {pos + ssz}")
            subs_out.extend(struct.pack("<HHII", sub_lo, sub_hi, 12 + len(sub_body), cnt))
            subs_out.extend(sub_body)
        elif sub_lo == 2:
            sub_body = bytearray()
            ep = pos + 12
            for _ in range(cnt):
                _parent_bone, _unk04, n_pts, n_coll = struct.unpack_from(">4I", chunk, ep)
                sub_body.extend(bswap32_bytes(chunk[ep : ep + 0x34]))
                sub_body.extend(chunk[ep + 0x34 : ep + 0x38])
                sub_body.extend(bswap32_bytes(chunk[ep + 0x38 : ep + 0x40]))
                ep += 0x50
                var_sz = n_pts * 32 + n_coll * 4
                sub_body.extend(bswap32_bytes(chunk[ep : ep + var_sz]))
                ep += var_sz
            if ep != pos + ssz:
                raise ValueError(f"NUNO sub2 cursor mismatch: {ep} != {pos + ssz}")
            subs_out.extend(struct.pack("<HHII", sub_lo, sub_hi, 12 + len(sub_body), cnt))
            subs_out.extend(sub_body)
        else:
            raise ValueError(f"Unsupported NUNO sub {sub_hi:#x}/{sub_lo:#x}")
        pos += ssz
    if pos != csz:
        raise ValueError(f"NUNO cursor mismatch: {pos} != {csz}")
    return struct.pack("<4s4sII", b"ONUN", b"3200", 16 + len(subs_out), n_sub) + bytes(subs_out)


def convert_g1mg(chunk: bytes) -> bytes:
    """Convert PS3 G1MG 0043 (rigid/skinned weapons & bodies) -> PC GM1G 0400 (DX9)."""
    tag, ver, csz = struct.unpack_from(">4s4sI", chunk, 0)
    if tag != b"G1MG" or ver != b"0043" or chunk[12:16] != b"PS3\x00":
        raise ValueError(f"Unexpected weapon G1MG header: {tag!r} {ver!r} {chunk[12:16]!r}")
    unk16 = struct.unpack_from(">I", chunk, 16)[0]
    bbox = struct.unpack_from(">6f", chunk, 20)
    n_sub = struct.unpack_from(">I", chunk, 44)[0]

    sub_list: List[Tuple[int, int, bytes]] = []
    sub_map: Dict[int, Tuple[int, bytes]] = {}
    spos = 48
    for _ in range(n_sub):
        st, ssz, scnt = struct.unpack_from(">III", chunk, spos)
        body = chunk[spos + 12 : spos + ssz]
        sub_list.append((st, scnt, body))
        sub_map[st] = (scnt, body)
        spos += ssz
    if spos != csz:
        raise ValueError(f"G1MG subchunk end mismatch: {spos} != {csz}")

    vd_cnt, vd_body = sub_map[0x10005]
    vb_cnt, vb_body = sub_map[0x10004]

    ps3_vbs = []
    p = 0
    for _ in range(vb_cnt):
        vb_unk, stride, nv, vb_flags = struct.unpack_from(">IIII", vb_body, p)
        p += 16
        raw_vb = vb_body[p : p + stride * nv]
        p += stride * nv
        ps3_vbs.append((vb_unk, stride, nv, vb_flags, raw_vb))
    if p != len(vb_body):
        raise ValueError("G1MG 0x10004 trailing bytes")

    ps3_vds = []
    vb_to_elements: Dict[int, List[Tuple[int, int, int, int, int, int]]] = {}
    p = 0
    for _ in range(vd_cnt):
        n_vb = struct.unpack_from(">I", vd_body, p)[0]
        p += 4
        vb_ids = list(struct.unpack_from(f">{n_vb}I", vd_body, p))
        p += n_vb * 4
        n_el = struct.unpack_from(">I", vd_body, p)[0]
        p += 4
        els = [struct.unpack_from(">HHBBBB", vd_body, p + k * 8) for k in range(n_el)]
        p += n_el * 8
        ps3_vds.append((vb_ids, els))
        for slot_i, vb_id in enumerate(vb_ids):
            vb_to_elements[vb_id] = [el for el in els if el[0] == slot_i]
    if p != len(vd_body):
        raise ValueError("G1MG 0x10005 trailing bytes")

    def map_elem(dt: int, sem: int) -> Tuple[int, int, int]:
        if dt == 0x02:
            return 0x02, 12, 12
        if dt == 0x0D:
            return 0x0D, 4, 4
        if dt == 0x05:
            return 0x05, 4, 4
        if dt == 0x0A:
            if sem == 0x01:
                return 0x00, 4, 4
            return 0x01, 4, 8
        if dt == 0x0B:
            if sem == 0x06:
                return 0x03, 8, 16
            return 0x02, 8, 12
        if dt == 0x01:
            return 0x01, 8, 8
        if dt == 0x03:
            return 0x03, 16, 16
        if dt == 0x00:
            return 0x00, 4, 4
        raise ValueError(f"Unsupported weapon vertex dtype={dt:#x} sem={sem:#x}")

    pc_sub4_out = bytearray()
    vb_new_el_map: Dict[int, Dict[Tuple[int, int, int], Tuple[int, int]]] = {}
    for vb_id, (vb_unk, old_stride, nv, _vb_flags, raw_vb) in enumerate(ps3_vbs):
        els_sorted = sorted(vb_to_elements.get(vb_id, []), key=lambda x: x[1])
        cur_off = 0
        ops = []
        el_remap = {}
        for _slot_i, old_off, old_dt, _pad, sem, sidx in els_sorted:
            new_dt, _old_sz, new_sz = map_elem(old_dt, sem)
            ops.append((old_off, cur_off, old_dt, new_dt))
            el_remap[(old_off, sem, sidx)] = (cur_off, new_dt)
            cur_off += new_sz
        new_stride = cur_off
        vb_new_el_map[vb_id] = el_remap
        pc_sub4_out.extend(struct.pack("<III", vb_unk, new_stride, nv))
        if nv == 0:
            continue
        in_fmt = ">"
        out_fmt = "<"
        for _oo, _no, old_dt, new_dt in ops:
            if old_dt == 0x02:
                in_fmt += "3f"; out_fmt += "3f"
            elif old_dt in (0x0D, 0x05):
                in_fmt += "4s"; out_fmt += "4s"
            elif old_dt == 0x0A and new_dt == 0x00:
                in_fmt += "e2x"; out_fmt += "f"
            elif old_dt == 0x0A and new_dt == 0x01:
                in_fmt += "2e"; out_fmt += "2f"
            elif old_dt == 0x0B and new_dt == 0x02:
                in_fmt += "3e2x"; out_fmt += "3f"
            elif old_dt == 0x0B and new_dt == 0x03:
                in_fmt += "4e"; out_fmt += "4f"
            elif old_dt == 0x01:
                in_fmt += "2f"; out_fmt += "2f"
            elif old_dt == 0x03:
                in_fmt += "4f"; out_fmt += "4f"
            elif old_dt == 0x00:
                in_fmt += "f"; out_fmt += "f"
            else:
                raise ValueError(f"Unhandled vertex op {old_dt:#x} -> {new_dt:#x}")
        in_st = struct.Struct(in_fmt)
        out_st = struct.Struct(out_fmt)
        if in_st.size != old_stride or out_st.size != new_stride:
            raise ValueError(f"VB stride mismatch: {in_st.size}!={old_stride} or {out_st.size}!={new_stride}")
        vbuf = bytearray(nv * new_stride)
        p_dst = 0
        for tup in in_st.iter_unpack(raw_vb):
            out_st.pack_into(vbuf, p_dst, *tup)
            p_dst += new_stride
        pc_sub4_out.extend(vbuf)

    pc_sub5_out = bytearray()
    for vb_ids, els in ps3_vds:
        pc_sub5_out.extend(struct.pack("<I", len(vb_ids)))
        for vid in vb_ids:
            pc_sub5_out.extend(struct.pack("<I", vid))
        pc_sub5_out.extend(struct.pack("<I", len(els)))
        for slot_i, old_off, _old_dt, pad, sem, sidx in els:
            new_off, new_dt = vb_new_el_map[vb_ids[slot_i]][(old_off, sem, sidx)]
            pc_sub5_out.extend(struct.pack("<HHBBBB", slot_i, new_off, new_dt, pad, sem, sidx))

    subs_out = bytearray()
    for st, scnt, body in sub_list:
        if st == 0x10001:
            buf = bytearray(bswap32_bytes(body[:4]))
            for k in range(scnt):
                rec = body[4 + k * 64 : 4 + (k + 1) * 64]
                buf.extend(bswap32_bytes(rec[:60]))
                buf.extend(bswap16_bytes(rec[60:64]))
            conv = bytes(buf)
        elif st == 0x10002:
            buf = bytearray()
            p = 0
            for _ in range(scnt):
                u0, n_tex, f14, f2 = struct.unpack_from(">IIII", body, p)
                p += 16
                buf.extend(struct.pack("<IIII", u0, n_tex, f14, f2))
                buf.extend(bswap16_bytes(body[p : p + n_tex * 12]))
                p += n_tex * 12
            conv = bytes(buf)
        elif st == 0x10003:
            buf = bytearray()
            p = 0
            for _ in range(scnt):
                n_par = struct.unpack_from(">I", body, p)[0]
                p += 4
                buf.extend(struct.pack("<I", n_par))
                for _ in range(n_par):
                    tsz, nsz, ptype, vcnt_u16, vtype_u16 = struct.unpack_from(">IIIHH", body, p)
                    buf.extend(struct.pack("<IIIHH", tsz, nsz, ptype, vcnt_u16, vtype_u16))
                    buf.extend(body[p + 16 : p + 16 + nsz])
                    buf.extend(bswap32_bytes(body[p + 16 + nsz : p + tsz]))
                    p += tsz
            conv = bytes(buf)
        elif st == 0x10004:
            conv = bytes(pc_sub4_out)
        elif st == 0x10005:
            conv = bytes(pc_sub5_out)
        elif st == 0x10006:
            conv = bswap32_bytes(body)
        elif st == 0x10007:
            buf = bytearray()
            p = 0
            for _ in range(scnt):
                n_idx, bits, _dyn = struct.unpack_from(">III", body, p)
                p += 12
                nbytes = n_idx * (bits >> 3)
                buf.extend(struct.pack("<II", n_idx, bits))
                buf.extend(bswap16_bytes(body[p : p + nbytes]) if bits == 16 else bswap32_bytes(body[p : p + nbytes]))
                pad = (-nbytes) & 3
                if pad:
                    buf.extend(b"\x00" * pad)
                p += nbytes + pad
            conv = bytes(buf)
        elif st == 0x10008:
            buf = bytearray()
            p = 0
            for _ in range(scnt):
                b0, b1, b2, b3 = body[p], body[p + 1], body[p + 2], body[p + 3]
                if b1 != 0 or b2 != 0:
                    raise ValueError(f"Unexpected non-zero middle bytes in 0x10008 flags: {b0:02X} {b1:02X} {b2:02X} {b3:02X}")
                f_lo = ((b0 >> 7) & 1) | (((b0 >> 6) & 1) << 1)
                f_hi = (b3 >> 4) & 0xF
                pc_flags = f_lo | (f_hi << 2)
                buf.extend(struct.pack("<I", pc_flags))
                buf.extend(bswap32_bytes(body[p + 4 : p + 36]))
                n_ent = struct.unpack_from(">I", body, p + 32)[0]
                p += 36
                buf.extend(bswap32_bytes(body[p : p + n_ent * 20]))
                p += n_ent * 20
            if p != len(body):
                raise ValueError("G1MG 0x10008 trailing bytes")
            conv = bytes(buf)
        elif st == 0x10009:
            buf = bytearray()
            p = 0
            for _ in range(scnt):
                hdr9 = struct.unpack_from(">9I", body, p)
                p += 36
                buf.extend(struct.pack("<5I", *hdr9[:5]))
                for _ in range(hdr9[3] + hdr9[4]):
                    buf.extend(body[p : p + 16])
                    v60, v61, v62 = struct.unpack_from(">III", body, p + 16)
                    p += 28
                    buf.extend(struct.pack("<III", v60, v61, v62))
                    if v62:
                        buf.extend(bswap32_bytes(body[p : p + v62 * 4]))
                        p += v62 * 4
            conv = bytes(buf)
        else:
            raise ValueError(f"Unknown weapon G1MG subchunk {st:#x}")

        subs_out.extend(struct.pack("<III", st, 12 + len(conv), scnt))
        subs_out.extend(conv)

    return (
        struct.pack("<4s4sI4sI6fI", b"GM1G", b"0400", 48 + len(subs_out), b"DX9\x00", unk16, *bbox, n_sub)
        + bytes(subs_out)
    )


def attach_layers(chunks: bytearray) -> None:
    """Second skeleton copy (ours, not SM5MOD's): PS3 leaves the roots of the accessory layers without
    a parent (-1); the PC files attach them to the body as the first copy does. Copy those joints."""
    skeletons, pos = [], 0
    while pos < len(chunks):
        if chunks[pos:pos + 4] == b"SM1G":
            skeletons.append(pos)
        pos += struct.unpack_from("<I", chunks, pos + 8)[0]
    if len(skeletons) != 2:  # weapons have one
        return
    (a, off_a, n_a), (b, off_b, n_b) = ((p, *struct.unpack_from("<I4xH", chunks, p + 12)) for p in skeletons)
    if n_a != n_b:  # Zhang He only (144 and 143 joints); his PC file has 143 in both
        return
    for i in range(n_a):
        ja, jb = a + off_a + i * 0x30, b + off_b + i * 0x30
        if struct.unpack_from("<i", chunks, jb + 12)[0] == -1 != struct.unpack_from("<i", chunks, ja + 12)[0]:
            chunks[jb:jb + 0x30] = chunks[ja:ja + 0x30]


def convert_g1m(blob: bytes) -> bytes:
    """Convert PS3 G1M_0034 weapon/character -> PC _M1G2300 (preserving LLOC & ONUN cloth)."""
    magic, ver, sz, hdr_sz, unk, n_chunks = struct.unpack_from(">4s4sIIII", blob, 0)
    if magic != b"G1M_" or ver != b"0034" or hdr_sz != 24 or sz != len(blob):
        raise ValueError(f"Unexpected PS3 weapon G1M header: {magic!r} {ver!r} hdr={hdr_sz} sz={sz}/{len(blob)}")
    chunks_out = bytearray()
    kept_chunks = 0
    pos = hdr_sz
    for _ in range(n_chunks):
        cm, cv, csz = struct.unpack_from(">4s4sI", blob, pos)
        cb = blob[pos : pos + csz]
        if cm == b"G1MF":
            if cv != b"0021" or csz != 144:
                raise ValueError(f"Unexpected G1MF {cv!r} len={csz}")
            chunks_out.extend(struct.pack("<4s4sI", b"FM1G", b"0200", 140))
            chunks_out.extend(bswap32_bytes(cb[12:140]))
            kept_chunks += 1
        elif cm == b"G1MS":
            chunks_out.extend(convert_g1ms_0032(cb))
            kept_chunks += 1
        elif cm == b"G1MM":
            if cv != b"0020":
                raise ValueError(f"Unexpected G1MM {cv!r}")
            chunks_out.extend(struct.pack("<4s4sI", b"MM1G", b"0200", csz))
            chunks_out.extend(bswap32_bytes(cb[12:]))
            kept_chunks += 1
        elif cm == b"G1MG":
            chunks_out.extend(convert_g1mg(cb))
            kept_chunks += 1
        elif cm == b"COLL":
            chunks_out.extend(convert_coll_0012(cb))
            kept_chunks += 1
        elif cm == b"NUNO":
            chunks_out.extend(convert_nuno_0024(cb))
            kept_chunks += 1
        elif cm == b"EXTR":
            pass
        else:
            raise ValueError(f"Unexpected PS3 weapon chunk {cm!r} {cv!r}")
        pos += csz
    if pos != len(blob):
        raise ValueError(f"G1M trailing bytes: {pos} != {len(blob)}")
    attach_layers(chunks_out)
    return (
        struct.pack("<4s4sIIII", b"_M1G", b"2300", hdr_sz + len(chunks_out), hdr_sz, unk, kept_chunks)
        + bytes(chunks_out)
    )


# ---- check against the PC game's own files (this project) ----

def _chunks(d):
    pos, n = struct.unpack_from('<I', d, 12)[0], struct.unpack_from('<I', d, 20)[0]
    out = []
    for _ in range(n):
        size = struct.unpack_from('<I', d, pos + 8)[0]
        out.append((d[pos:pos + 8].decode('latin1'), d[pos:pos + size]))
        pos += size
    if pos != len(d):
        raise ValueError(f'chunks end at {pos:#x}, file at {len(d):#x}')
    return out


def _floats_differ(a, b):
    """Largest difference of two equal-size chunks read as f32, or None when the sizes differ."""
    if len(a) != len(b):
        return None
    n = len(a) // 4
    return max((abs(x - y) for x, y in zip(struct.unpack(f'<{n}f', a[:n * 4]), struct.unpack(f'<{n}f', b[:n * 4]))
                if x == x and y == y), default=0.0)


def _sections(gm):
    pos, out = 48, {}
    for _ in range(struct.unpack_from('<I', gm, 44)[0]):
        t, size, count = struct.unpack_from('<III', gm, pos)
        out[t] = (count, gm[pos + 12:pos + size])
        pos += size
    return out


def _buffers(sec):
    count, b = sec
    pos, out = 0, []
    for _ in range(count):
        _, stride, n = struct.unpack_from('<III', b, pos)
        out.append((stride, n, b[pos + 12:pos + 12 + stride * n]))
        pos += 12 + stride * n
    return out


def check(arc, pc_dir):
    files = {int(n[1:3]): n for n in os.listdir(pc_dir) if n.endswith('.g1m') and n[0] in 'PN' and n[1:3].isdigit()}
    totals = {}
    for cid in sorted(files):
        pc = _chunks(open(os.path.join(pc_dir, files[cid]), 'rb').read())
        own = _chunks(convert_g1m(arc.load(empires.BODY + cid)))
        notes = []
        if [k for k, _ in pc] != [k for k, _ in own]:
            notes.append('chunk list differs: ' + ' '.join(k for k, _ in own))
        for (k, a), (k2, b) in zip(pc, own):
            if k != k2:
                break
            if a == b:
                totals[k] = totals.get(k, 0) + 1
                continue
            if k != 'GM1G0400':
                notes.append(f'{k} {len(a)}/{len(b)} max diff {_floats_differ(a, b)}')
                continue
            sa, sb = _sections(a), _sections(b)
            for t in sorted(set(sa) | set(sb)):
                if t not in sa or t not in sb:
                    notes.append(f'section {t:#x} only on one side')
                elif sa[t] == sb[t]:
                    totals[hex(t)] = totals.get(hex(t), 0) + 1
                elif t == 0x10004:
                    va, vb = _buffers(sa[t]), _buffers(sb[t])
                    if [x[:2] for x in va] != [x[:2] for x in vb]:
                        notes.append('vertex buffers PC ' + str([x[:2] for x in va][:6]) + ' own ' + str([x[:2] for x in vb][:6]))
                    else:
                        totals['vertex layout'] = totals.get('vertex layout', 0) + 1
                        worst = max(max(abs(p - q) for p, q in zip(struct.unpack_from('<3f', x[2], i * x[0]),
                                                                    struct.unpack_from('<3f', y[2], i * x[0])))
                                    for x, y in zip(va, vb) for i in range(x[1]))
                        notes.append(f'positions within {worst:.4g}')
                else:
                    notes.append(f'{t:#x} count {sa[t][0]}/{sb[t][0]} bytes {len(sa[t][1])}/{len(sb[t][1])}')
        print(files[cid], '|', '; '.join(notes) or 'identical')
    print('parts identical, of', len(files), 'models:', totals)


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) < 3:
        return print(__doc__)
    arc = empires.Archive(argv[0])
    if argv[1] == 'check':
        check(arc, argv[2])
    elif argv[1] == 'body':
        open(argv[3], 'wb').write(convert_g1m(arc.load(empires.BODY + int(argv[2]))))
    elif argv[1] == 'texture':
        open(argv[3], 'wb').write(convert_g1t(arc.load(int(argv[2]))))
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
