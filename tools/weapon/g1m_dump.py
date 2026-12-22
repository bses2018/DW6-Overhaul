"""DW6 PC weapon G1M dumper (static, standard library only).

    python -I g1m_dump.py <file.g1m> [-v]

Prints the chunk list and, for GM1G (version 0400, platform "DX9"), the
section table and a decode of the sections that matter for writing a new
weapon model: materials (0x10001), shader params (0x10002), vertex buffers
(0x10003), vertex layouts (0x10004), joint palettes (0x10005), index buffers
(0x10006), submeshes (0x10007) and mesh groups / LOD (0x10008).
See docs/re/weapons_hits_effects.md, "PC weapon G1M".
"""
import struct
import sys

SEC_NAMES = {0x10001: 'shader_consts', 0x10002: 'materials', 0x10003: 'shader_params',
             0x10004: 'vertex_buffers', 0x10005: 'vertex_layouts', 0x10006: 'joint_palettes',
             0x10007: 'index_buffers', 0x10008: 'submeshes', 0x10009: 'mesh_groups'}
ATTR_TYPES = {0: 'f32x1', 1: 'f32x2', 2: 'f32x3', 3: 'f32x4', 5: 'u8x4', 7: 'u16x2', 0xD: 'u8x4n',
              0xB: 'f16x4', 0xA: 'f16x2', 0xFF: 'none'}
ATTR_SEM = {0: 'POSITION', 1: 'BLENDWEIGHT', 2: 'BLENDINDICES', 3: 'NORMAL', 4: 'PSIZE', 5: 'TEXCOORD',
            6: 'TANGENT', 7: 'BINORMAL', 8: 'TESSFACTOR', 9: 'POSITIONT', 0xA: 'COLOR', 0xB: 'FOG',
            0xC: 'DEPTH', 0xD: 'SAMPLE'}


def chunks(d):
    if d[:4] != b'_M1G':
        raise ValueError('not a G1M')
    first, = struct.unpack_from('<I', d, 0xC)
    n, = struct.unpack_from('<I', d, 0x14)
    p, out = first, []
    for _ in range(n):
        m, v, s = struct.unpack_from('<4s4sI', d, p)
        out.append((m.decode('latin1'), v.decode('latin1'), p, s))
        p += s
    return out


def gm1g_sections(d, p):
    plat = d[p + 0xC:p + 0x10]
    bbox = struct.unpack_from('<6f', d, p + 0x14)
    n, = struct.unpack_from('<I', d, p + 0x2C)
    q, secs = p + 0x30, []
    for _ in range(n):
        t, s = struct.unpack_from('<II', d, q)
        secs.append((t, q, s))
        q += s
    return plat, bbox, secs


def dump_section(d, t, q, s, verbose):
    """GM1G 0400 (DW6 PC). Section ids are one higher than in later G1M versions."""
    body = q + 8
    n, = struct.unpack_from('<I', d, body)
    o = body + 4
    if t == 0x10002:  # materials: {u32 unk, u32 ntex, u32 unk, u32 unk} + ntex * 6 x u16
        for i in range(n):
            hdr = struct.unpack_from('<4I', d, o)
            o += 16
            texs = [struct.unpack_from('<6H', d, o + 12 * k) for k in range(hdr[1])]
            o += 12 * hdr[1]
            print('    mat %d: hdr=%s tex(g1t_idx,layer,type,sub,tileU,tileV)=%s' % (i, hdr, texs))
    elif t == 0x10004:  # vertex buffers: u32 unk, u32 stride, u32 count, data
        for i in range(n):
            u0, stride, count = struct.unpack_from('<3I', d, o)
            print('    vbuf %d: unk=%d stride=%d count=%d' % (i, u0, stride, count))
            if verbose:
                for k in range(min(count, 3)):
                    print('      v%d %s' % (k, d[o + 12 + stride * k:o + 12 + stride * (k + 1)].hex(' ')))
            o += 12 + stride * count
    elif t == 0x10005:  # layouts: u32 nref, u32 ref[], u32 nattr, {u16 buf,u16 off,u16 type,u8 sem,u8 layer}
        for i in range(n):
            nref, = struct.unpack_from('<I', d, o)
            refs = struct.unpack_from('<%dI' % nref, d, o + 4)
            o += 4 + 4 * nref
            na, = struct.unpack_from('<I', d, o)
            o += 4
            attrs = []
            for _ in range(na):
                buf, off, typ, sem, layer = struct.unpack_from('<HHHBB', d, o)
                attrs.append('b%d+%d %s %s%d' % (buf, off, ATTR_TYPES.get(typ, hex(typ)), ATTR_SEM.get(sem, hex(sem)), layer))
                o += 8
            print('    layout %d (vbufs %s): %s' % (i, list(refs), ' | '.join(attrs)))
    elif t == 0x10006:  # joint palettes: u32 k, {u32 a, u32 b, u32 joint}[k]
        for i in range(n):
            k, = struct.unpack_from('<I', d, o)
            ents = [struct.unpack_from('<3I', d, o + 4 + 12 * j) for j in range(k)]
            print('    palette %d: %s' % (i, ents))
            o += 4 + 12 * k
    elif t == 0x10007:  # index buffers: u32 count, u32 bits, data (padded to 4)
        for i in range(n):
            cnt, bits = struct.unpack_from('<II', d, o)
            w = bits // 8
            first = struct.unpack_from('<%d%s' % (min(cnt, 10), 'H' if w == 2 else 'I'), d, o + 8)
            print('    ibuf %d: count=%d bits=%d first=%s' % (i, cnt, bits, first))
            o += 8 + ((cnt * w + 3) & ~3)
    elif t == 0x10008:  # submeshes: 14 x u32
        names = ('flags', 'vbuf', 'palette', 'u3', 'u4', 'sparam', 'mat', 'ibuf', 'u8', 'prim',
                 'vstart', 'vcount', 'istart', 'icount')
        for i in range(n):
            v = struct.unpack_from('<14I', d, o + 56 * i)
            print('    submesh %d: %s' % (i, ' '.join('%s=%#x' % (a, b) if a == 'flags' else '%s=%d' % (a, b)
                                                   for a, b in zip(names, v))))
    elif verbose:
        print('    raw:', d[body:q + s].hex()[:400])


def main():
    path = sys.argv[1]
    verbose = '-v' in sys.argv
    d = open(path, 'rb').read()
    for m, v, p, s in chunks(d):
        print('%s %s @%#x size %d' % (m, v, p, s))
        if m == 'SM1G':
            boff, flags, jc, ic, nl = struct.unpack_from('<IIHHH', d, p + 0xC)
            idx = struct.unpack_from('<%dH' % ic, d, p + 0x1C)
            print('  joints=%d index=%s layers=%d' % (jc, list(idx), nl))
            for j in range(jc):
                sc = struct.unpack_from('<3f', d, p + boff + 0x30 * j)
                par, = struct.unpack_from('<i', d, p + boff + 0x30 * j + 12)
                rot = struct.unpack_from('<4f', d, p + boff + 0x30 * j + 16)
                pos = struct.unpack_from('<3f', d, p + boff + 0x30 * j + 32)
                print('    j%-2d parent %-2d pos (%7.2f %7.2f %7.2f) rot (%5.2f %5.2f %5.2f %5.2f)' % ((j, par) + pos + rot))
        elif m == 'GM1G':
            plat, bbox, secs = gm1g_sections(d, p)
            print('  platform %r bbox min (%.1f %.1f %.1f) max (%.1f %.1f %.1f)' % ((plat,) + bbox))
            for t, q, s in secs:
                print('  section %#x %-14s size %d' % (t, SEC_NAMES.get(t, '?'), s))
                try:
                    dump_section(d, t, q, s, verbose)
                except struct.error as e:
                    print('    (decode failed: %s)' % e)
        elif verbose:
            print('  raw:', d[p + 12:p + s].hex()[:256])


if __name__ == '__main__':
    main()
