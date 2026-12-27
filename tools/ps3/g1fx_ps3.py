"""PS3 DW6 Empires effects -> DW6 PC (G1FX0017 -> XF1G6100).

The conversion functions are from SM5MOD (https://github.com/wxhwz/sm5mod,
tools/port_assets/common_readers.py), MIT License, Copyright (c) 2026 wxhwz.
The notice is in THIRD_PARTY_NOTICES.md.
"""
import os
import struct
import sys
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from g1m_ps3 import bswap32_bytes  # noqa: E402


def _g1fx_fix_pe_tree(
    out: bytearray, pe_base: int, hdr_off: int, delta: int, raw_sub: bytes, raw_delta: int
) -> None:
    cA, cB, cC, _cD, rA, rB, rC, _rD = struct.unpack_from("<8I", out, pe_base + hdr_off + 0x08)

    arr_A = pe_base + hdr_off + 0x18 + rA
    for i in range(cA):
        p = arr_A + i * 4
        elem = p + struct.unpack_from("<i", out, p)[0]
        bp = struct.unpack_from("<i", out, elem + 0x84)[0]
        if elem + 0x84 + bp + delta == pe_base:
            struct.pack_into("<i", out, elem + 0x84, bp + delta)

    arr_B = pe_base + hdr_off + 0x1C + rB
    for i in range(cB):
        p = arr_B + i * 4
        elem = p + struct.unpack_from("<i", out, p)[0]
        bp = struct.unpack_from("<i", out, elem + 0x64)[0]
        if elem + 0x64 + bp + delta == pe_base:
            struct.pack_into("<i", out, elem + 0x64, bp + delta)

    arr_C = pe_base + hdr_off + 0x20 + rC
    for i in range(cC):
        p = arr_C + i * 4
        elem = p + struct.unpack_from("<i", out, p)[0]
        _esz, ctype, cflags, _c3, _c4, c5, c6, c7 = struct.unpack_from("<6IiI", out, elem)
        if (cflags & 0x140) == 0x40:
            struct.pack_into("<I", out, elem + 0x08, cflags & ~0x40)
        if elem + 0x18 + c6 + delta == pe_base:
            struct.pack_into("<i", out, elem + 0x18, c6 + delta)

        par_off = elem + 0x1C + c7
        npar = struct.unpack_from("<I", out, par_off)[0]
        raw_par = par_off + raw_delta
        pairs = [struct.unpack_from(">2H", raw_sub, raw_par + 4 + k * 4) for k in range(npar)]
        if ctype == 3 and (5, 5) in pairs:
            pairs = [pr for pr in pairs if pr != (5, 5)]
            struct.pack_into("<I", out, par_off, len(pairs))
            for k in range(npar):
                if k < len(pairs):
                    struct.pack_into("<2H", out, par_off + 4 + k * 4, pairs[k][0], pairs[k][1])
                else:
                    struct.pack_into("<I", out, par_off + 4 + k * 4, 0)
        else:
            for k, (pk, pv) in enumerate(pairs):
                struct.pack_into("<2H", out, par_off + 4 + k * 4, pk, pv)

        mat_off = elem + 0x14 + c5
        raw_mat = mat_off + raw_delta
        u0, u1 = struct.unpack_from(">2H", raw_sub, raw_mat + 0x04)
        struct.pack_into("<2H", out, mat_off + 0x04, u0, u1)

        if ctype in (0, 1, 2):
            v0, v1 = struct.unpack_from(">2H", raw_sub, raw_mat + 0x18)
            struct.pack_into("<2H", out, mat_off + 0x18, v0, v1)
            w0 = struct.unpack_from(">H", raw_sub, raw_mat + 0x1C)[0]
            b2, b3 = raw_sub[raw_mat + 0x1E], raw_sub[raw_mat + 0x1F]
            struct.pack_into("<HBB", out, mat_off + 0x1C, w0, b2, b3)
            r, g, b, a = raw_sub[raw_mat + 0x20 : raw_mat + 0x24]
            out[mat_off + 0x20 : mat_off + 0x24] = bytes((b, g, r, a))
        elif ctype == 3:
            out[mat_off + 0x60 : mat_off + 0xE0] = raw_sub[raw_mat + 0x60 : raw_mat + 0xE0]
            _g1fx_fix_pe_tree(out, pe_base, (elem - pe_base) + 0x130, delta, raw_sub, raw_delta)


def convert_g1fx_0017_to_0016(ps3_blob: bytes) -> bytes:
    """Convert PS3 Empires G1FX0017 (BE) -> PC XF1G6100 (G1FX0016 LE)."""
    magic, ver, total_sz, hdr_sz, n_sub = struct.unpack_from(">4s4sIII", ps3_blob, 0)
    if magic != b"G1FX" or ver != b"0017" or hdr_sz != 0x10 or total_sz != len(ps3_blob):
        raise ValueError(f"Bad PS3 G1FX header: {magic!r} {ver!r} hdr={hdr_sz} sz={total_sz}/{len(ps3_blob)}")
    in_offs = list(struct.unpack_from(f">{n_sub}I", ps3_blob, 20))
    sub_outs: List[bytes] = []
    for k in range(n_sub):
        s_start = in_offs[k]
        s_end = in_offs[k + 1] if k + 1 < n_sub else total_sz
        sub_raw = ps3_blob[s_start:s_end]
        if len(sub_raw) < 0x54:
            raise ValueError(f"PS3 G1FX sub[{k}] too short: {len(sub_raw)}")
        n_eff = struct.unpack_from(">I", sub_raw, 0x50)[0]
        if n_eff == 0 or n_eff > 32:
            raise ValueError(f"Unexpected PS3 G1FX sub[{k}] child_count={n_eff}")
        out_sub = bytearray(bswap32_bytes(sub_raw[:0x54]))
        cur = 0x54
        for ei in range(n_eff):
            etype = struct.unpack_from(">I", sub_raw, cur)[0]
            if etype != 1:
                raise ValueError(f"Unsupported PS3 G1FX child etype={etype} at sub[{k}].eff[{ei}]")
            eff_hdr = sub_raw[cur : cur + 0x54]
            pe_off = cur + 0x54
            pe_sz, _u04, _cA, _cB, _cC, _cD, rA, rB, rC, rD = struct.unpack_from(">10I", sub_raw, pe_off)
            if pe_sz < 0x50 or pe_off + pe_sz > len(sub_raw):
                raise ValueError(f"Bad PS3 G1FX pe_sz={pe_sz:#x} at sub[{k}].eff[{ei}]")
            pe_raw = sub_raw[pe_off : pe_off + pe_sz]
            delta = rA - 0x38
            if delta < 0:
                raise ValueError(f"Unexpected PS3 G1FX rA={rA:#x} < 0x38 at sub[{k}].eff[{ei}]")
            pe_trimmed = pe_raw[:0x50] + pe_raw[0x50 + delta :]
            eff_out = bytearray(bswap32_bytes(eff_hdr) + bswap32_bytes(pe_trimmed))
            struct.pack_into("<I", eff_out, 0x54 + 0x00, pe_sz - delta)
            struct.pack_into("<4I", eff_out, 0x54 + 0x18, rA - delta, rB - delta, rC - delta, rD - delta)
            h0, h1 = struct.unpack_from(">2H", pe_raw, 0x28)
            struct.pack_into("<2H", eff_out, 0x54 + 0x28, h0, h1)
            eff_raw = sub_raw[cur : pe_off + pe_sz]
            _g1fx_fix_pe_tree(eff_out, 0x54, 0, delta, eff_raw, delta)
            out_sub.extend(eff_out)
            cur = pe_off + pe_sz
        if cur != len(sub_raw):
            raise ValueError(f"PS3 G1FX sub[{k}] unconsumed tail: cur={cur:#x} != len={len(sub_raw):#x}")
        sub_outs.append(bytes(out_sub))

    out_hdr_sz = 16 + n_sub * 4
    out_offs: List[int] = []
    cur = out_hdr_sz
    for sb in sub_outs:
        out_offs.append(cur)
        cur += len(sb)
    hdr = struct.pack("<4s4sII", b"XF1G", b"6100", cur, n_sub) + struct.pack(f"<{n_sub}I", *out_offs)
    return hdr + b"".join(sub_outs)


def validate_pc_xf1g_strict(xf_blob: bytes, label: str = "", max_tex_count: int = 125, last_op: int = 15) -> dict:
    """Strictly validate a PC XF1G6100 blob.  15 of the stock effects also have the op key 16: last_op=16."""
    if len(xf_blob) < 20:
        raise ValueError(f"{label}: XF1G too small ({len(xf_blob)} B)")
    magic, ver, total_sz, n_sub = struct.unpack_from("<4s4sII", xf_blob, 0)
    if magic != b"XF1G" or ver != b"6100" or total_sz != len(xf_blob) or n_sub == 0:
        raise ValueError(f"{label}: bad XF1G header {magic!r} {ver!r} sz={total_sz}/{len(xf_blob)} n_sub={n_sub}")
    offs = struct.unpack_from(f"<{n_sub}I", xf_blob, 16)
    total_effs = 0
    total_c = 0
    max_tex = -1

    for k in range(n_sub):
        s0 = offs[k]
        s1 = offs[k + 1] if k + 1 < n_sub else total_sz
        sub = xf_blob[s0:s1]
        if len(sub) < 0x54:
            raise ValueError(f"{label}: sub[{k}] truncated ({len(sub)} B)")
        n_eff = struct.unpack_from("<I", sub, 0x50)[0]
        if n_eff == 0 or n_eff > 32:
            raise ValueError(f"{label}: sub[{k}] invalid child_count={n_eff}")
        cur = 0x54
        for ei in range(n_eff):
            etype = struct.unpack_from("<I", sub, cur)[0]
            if etype != 1:
                raise ValueError(f"{label}: sub[{k}].eff[{ei}] unsupported etype={etype}")
            pe_base = cur + 0x54
            pe_sz, _u04, _cA, _cB, _cC, _cD, rA, _rB, _rC, _rD = struct.unpack_from("<10I", sub, pe_base)
            if pe_sz < 0x50 or pe_base + pe_sz > len(sub):
                raise ValueError(f"{label}: sub[{k}].eff[{ei}] invalid pe_sz={pe_sz:#x}")
            if rA != 0x38:
                raise ValueError(f"{label}: sub[{k}].eff[{ei}] unstripped SPU block (rA={rA:#x})")
            total_effs += 1

            def _walk_check(hdr_off: int) -> None:
                nonlocal total_c, max_tex
                base = pe_base + hdr_off
                _lcA, _lcB, lcC, _lcD, _lrA, _lrB, lrC, _lrD = struct.unpack_from("<8I", sub, base + 0x08)
                arr_C = base + 0x20 + lrC
                for ci in range(lcC):
                    p = arr_C + ci * 4
                    ce = p + struct.unpack_from("<i", sub, p)[0]
                    ints = struct.unpack_from("<44i", sub, ce)
                    ct, fl, c5, _c6, c7 = ints[1], ints[2], ints[5], ints[6], ints[7]
                    total_c += 1
                    if (fl & 0x140) == 0x40:
                        raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] bad PS3 cflags={fl:#x}")
                    par = ce + 0x1C + c7
                    npar = struct.unpack_from("<I", sub, par)[0]
                    if npar > 64:
                        raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] bad npar={npar}")
                    for j in range(npar):
                        pk, pv = struct.unpack_from("<2h", sub, par + 4 + j * 4)
                        if not (0 <= pk <= last_op):
                            raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] invalid op key ({pk}, {pv})")
                        if pk == 1 and pv == 2 and ints[20] < 0:
                            raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] op (1,2) invalid")
                        if pk == 8 and (ints[24] < 0 or ints[38] < 0 or ints[39] < 0 or ints[40] < 0):
                            raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] op (8,{pv}) missing scale slot")
                        if pk == 9 and (ints[13] < 0 or ints[23] < 0 or ints[24] < 0):
                            raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] op (9,{pv}) missing slot")
                        if pk == 12 and (pv < 0 or pv + 8 >= 44 or ints[pv + 8] < 0):
                            raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] op (12,{pv}) invalid matrix slot")
                    mat = ce + 0x14 + c5
                    if ct in (0, 1, 2):
                        tid = struct.unpack_from("<H", sub, mat + 0x1C)[0]
                        if tid != 0xFFFF:
                            if tid >= max_tex_count:
                                raise ValueError(f"{label}: sub[{k}].eff[{ei}].C[{ci}] tex_id={tid} >= {max_tex_count}")
                            if tid > max_tex:
                                max_tex = tid
                    elif ct == 3:
                        _walk_check((ce - pe_base) + 0x130)

            _walk_check(0)
            cur = pe_base + pe_sz
        if cur != len(sub):
            raise ValueError(f"{label}: sub[{k}] trailing bytes cur={cur:#x} != len={len(sub):#x}")

    return {"bytes": total_sz, "n_sub": n_sub, "n_effs": total_effs, "n_c_elems": total_c, "max_tex": max_tex}
