"""DW6 PC G1M ("_M1G" 0023) skeleton reader (chunk "SM1G" 0013).

    python -I g1m_skel.py <model.g1m>                 summary + bone table
    python -I g1m_skel.py <model.g1m> json <out.json> dump intermediate skeleton JSON
    python -I g1m_skel.py cmp <a.g1m> <b.g1m>          compare two skeletons

Layout (see docs/formats/g1a.md, "G1M skeleton"):
  G1M header: "_M1G" "2300" u32 filesize, u32 first_chunk_off, u32 0, u32 nchunks
  chunk: char[4] magic, char[4] version, u32 size (incl. this 12-byte header)
  SM1G body (+0x0C from chunk start):
    u32 bone_off        offset of the bone array from the chunk start
    u32 unk             1 in every model checked
    u16 joint_count     number of 0x30-byte bones
    u16 index_count     length of the joint-index table (G1A bone ids index this)
    u16 layer_count     L
    u16 0               (run time: base joint count, computed by FUN_00663fd0)
    u16 index[index_count]     G1A bone id -> joint index (-1 / 0xFFFF = none)
    u16 layer_last[L]          per layer; the loader derives base joints as
                               joint_count - sum(1 + layer_last[i] for i >= 1)
    pad to bone_off
    bone[joint_count]: f32 scale[3], i32 parent (-1 root), f32 rot[4] (x,y,z,w),
                       f32 pos[3], f32 w (1.0)
"""
import json
import math
import struct
import sys


def chunks(d):
    if d[:4] != b'_M1G':
        raise ValueError('not a G1M')
    first, = struct.unpack_from('<I', d, 0xC)
    n, = struct.unpack_from('<I', d, 0x14)
    p = first
    out = []
    for _ in range(n):
        m, v, s = struct.unpack_from('<4s4sI', d, p)
        out.append((m.decode('latin1'), v.decode('latin1'), p, s))
        p += s
    return out


class Bone:
    __slots__ = ('id', 'parent', 'scale', 'rot', 'pos', 'posw')

    def __init__(self, i, scale, parent, rot, pos, posw):
        self.id, self.scale, self.parent, self.rot, self.pos, self.posw = i, scale, parent, rot, pos, posw


class Skeleton:
    def __init__(self):
        self.unk = 0
        self.index = []        # G1A bone id -> joint index (-1 = none)
        self.layer_last = []
        self.bones = []

    @property
    def base_joints(self):
        return len(self.bones) - sum(1 + x for x in self.layer_last[1:])

    def joint_for_g1a_id(self, bid):
        """Engine rule (FUN_00667c20): id < index_count and index[id] >= 0."""
        if bid < len(self.index) and self.index[bid] >= 0:
            return self.index[bid]
        return None


def parse_sm1g(d, p):
    m, v, size = struct.unpack_from('<4s4sI', d, p)
    assert m == b'SM1G', m
    bone_off, unk, jc, ic, nl, zero = struct.unpack_from('<IIHHHH', d, p + 0xC)
    sk = Skeleton()
    sk.unk = unk
    q = p + 0x1C
    sk.index = [x if x != 0xFFFF else -1 for x in struct.unpack_from('<%dH' % ic, d, q)]
    q += 2 * ic
    sk.layer_last = list(struct.unpack_from('<%dH' % nl, d, q))
    assert bone_off + jc * 0x30 == size, (hex(bone_off), jc, hex(size))
    for i in range(jc):
        sx, sy, sz, par, rx, ry, rz, rw, px, py, pz, pw = struct.unpack_from('<3fi4f4f', d, p + bone_off + 0x30 * i)
        sk.bones.append(Bone(i, (sx, sy, sz), par, (rx, ry, rz, rw), (px, py, pz), pw))
    return sk


def parse(d, which=0):
    """Return the skeleton from SM1G chunk number `which` (DW6 models carry two
    copies that differ only by float noise; the first is used by default)."""
    sms = [p for m, v, p, s in chunks(d) if m == 'SM1G']
    return parse_sm1g(d, sms[which]), len(sms)


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    # v' = q v q^-1
    tx = 2 * (y * vz - z * vy)
    ty = 2 * (z * vx - x * vz)
    tz = 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def world(sk):
    """Model-space (rot, pos) per joint.  Engine matrices are D3D row-vector
    (FUN_004dc810: local = R(q) * T, world = local * parent), which equals the usual
    column convention world = parent * local with q applied as q v q^-1."""
    out = [None] * len(sk.bones)
    for b in sk.bones:
        if b.parent < 0:
            out[b.id] = (b.rot, b.pos)
        else:
            pr, pp = out[b.parent]
            rp = qrot(pr, b.pos)
            out[b.id] = (qmul(pr, b.rot), tuple(a + c for a, c in zip(pp, rp)))
    return out


def to_json(sk):
    return {
        'source': 'G1M SM1G chunk 0',
        'index_count': len(sk.index),
        'g1a_id_to_joint': sk.index,
        'base_joints': sk.base_joints,
        'layer_last': sk.layer_last,
        'bones': [{'id': b.id, 'parent': b.parent, 'name': None,
                   'rest_rot': list(b.rot), 'rest_pos': list(b.pos),
                   'rest_scale': list(b.scale)} for b in sk.bones],
    }


def compare(a, b, n=None):
    n = n or min(len(a.bones), len(b.bones))
    par = [i for i in range(n) if a.bones[i].parent != b.bones[i].parent]
    drot = max(min(sum(abs(x - y) for x, y in zip(a.bones[i].rot, b.bones[i].rot)),
                   sum(abs(x + y) for x, y in zip(a.bones[i].rot, b.bones[i].rot))) for i in range(n))
    dpos = [(math.dist(a.bones[i].pos, b.bones[i].pos), i) for i in range(n)]
    return par, drot, dpos


def _main(argv):
    if not argv:
        print(__doc__)
        return 1
    if argv[0] == 'cmp':
        da, db = open(argv[1], 'rb').read(), open(argv[2], 'rb').read()
        a, _ = parse(da)
        b, _ = parse(db)
        print('A: %d joints, index %d, base %d, layers %s' % (len(a.bones), len(a.index), a.base_joints, a.layer_last))
        print('B: %d joints, index %d, base %d, layers %s' % (len(b.bones), len(b.index), b.base_joints, b.layer_last))
        n = min(a.base_joints, b.base_joints)
        par, drot, dpos = compare(a, b, n)
        print('first %d joints: parent mismatches %s' % (n, par))
        print('max rest-rot |dq| (sign-aware L1) %.4g' % drot)
        dpos.sort(reverse=True)
        print('largest rest-pos distances:', ['%d:%.2f' % (i, x) for x, i in dpos[:12]])
        return 0
    d = open(argv[0], 'rb').read()
    sk, nsm = parse(d)
    if len(argv) > 2 and argv[1] == 'json':
        with open(argv[2], 'w') as f:
            json.dump(to_json(sk), f, indent=1)
        print('wrote', argv[2])
        return 0
    print('%s: %d SM1G chunks; joints %d, index_count %d, base joints %d, layer_last %s, unk %d' % (
        argv[0], nsm, len(sk.bones), len(sk.index), sk.base_joints, sk.layer_last, sk.unk))
    ident = all(x == i for i, x in enumerate(sk.index))
    print('joint-index table identity:', ident)
    if nsm > 1:
        sk2, _ = parse(d, 1)
        md = 0.0
        for x, y in zip(sk.bones, sk2.bones):
            assert x.parent == y.parent
            md = max([md] + [abs(p - q) for p, q in zip(x.rot + x.pos + x.scale, y.rot + y.pos + y.scale)])
        print('max |difference| between SM1G copies: %.3g' % md)
    w = world(sk)
    for b in sk.bones:
        print('%3d parent %4d rot (%7.4f %7.4f %7.4f %7.4f) pos (%8.3f %8.3f %8.3f) world (%8.2f %8.2f %8.2f)%s' % (
            b.id, b.parent, *b.rot, *b.pos, *w[b.id][1],
            '' if b.scale == (1.0, 1.0, 1.0) else ' scale %s' % (b.scale,)))
    return 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
