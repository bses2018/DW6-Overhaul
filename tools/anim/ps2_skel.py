"""PS2 (SLUS-21774) `PS2 ` model: skeleton block reader.

See docs/formats/ps2_anim.md. Standard library only; run with `python -I`.

Layout (little-endian), confirmed against the ELF skeleton loader at 0x1606f0:

    +0x00 char[4] "PS2 "
    +0x04 u32     0x10
    +0x08 u32     offset of the block after the skeleton (0x860 for 48 bones)
    +0x0C u32     0
    +0x10 u16     bone count n          (the loader reads u32: n | n << 16)
    +0x12 u16     n again
    +0x14 s32     parent[n]             (-1 = root)
    ...   s32     unknown[n]            (all -1 in every officer model checked)
    ...   9 x f32 per bone: rot x,y,z (radians), scale x,y,z, pos x,y,z
                                         (the loader skips scale)

Local bone matrix = T(pos) * Rz(rz) * Ry(ry) * Rx(rx), column vectors
(VU0 micro routine at VU0 address 364, called through VCALLMS 10).
World = parent_world * local. Units look like centimetres; -Y is up.

usage:
    python -I ps2_skel.py <entry id> [--json out.json]
"""
import json
import math
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402


def parse_skeleton(data):
    if data[:4] != b'PS2 ':
        raise ValueError('not a PS2 model')
    n, n2 = struct.unpack_from('<HH', data, 0x10)
    parents = list(struct.unpack_from('<%di' % n, data, 0x14))
    extra = list(struct.unpack_from('<%di' % n, data, 0x14 + 4 * n))
    base = 0x14 + 8 * n
    bones = []
    for i in range(n):
        f = struct.unpack_from('<9f', data, base + 36 * i)
        bones.append({'id': i, 'parent': parents[i], 'name': None,
                      'rest_euler': [f[0], f[1], f[2]],
                      'rest_scale': [f[3], f[4], f[5]],
                      'rest_pos': [f[6], f[7], f[8]]})
    return {'count': n, 'count2': n2, 'extra': extra, 'end': base + 36 * n, 'bones': bones}


# --- rotation helpers (shared with ps2_anim.py) -----------------------------

def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def euler_to_quat(rx, ry, rz):
    """Quaternion (x, y, z, w) of Rz(rz) * Ry(ry) * Rx(rx) (X applied first)."""
    qx = (math.sin(rx / 2), 0.0, 0.0, math.cos(rx / 2))
    qy = (0.0, math.sin(ry / 2), 0.0, math.cos(ry / 2))
    qz = (0.0, 0.0, math.sin(rz / 2), math.cos(rz / 2))
    q = quat_mul(qz, quat_mul(qy, qx))
    if q[3] < 0:
        q = tuple(-c for c in q)
    return q


def euler_to_mat(rx, ry, rz):
    """3x3 row-major matrix M = Rz * Ry * Rx (column-vector convention)."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    return [[cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
            [-sy, cy * sx, cy * cx]]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_vec(a, v):
    return [sum(a[i][k] * v[k] for k in range(3)) for i in range(3)]


def world_positions(parents, eulers, positions):
    """Forward kinematics; returns world joint positions (bones must be parent-first)."""
    W, P = [], []
    for i, p in enumerate(parents):
        L = euler_to_mat(*eulers[i])
        if p < 0:
            W.append(L)
            P.append(list(positions[i]))
        else:
            W.append(mat_mul(W[p], L))
            t = mat_vec(W[p], positions[i])
            P.append([P[p][k] + t[k] for k in range(3)])
    return P


def to_json(skel):
    out = []
    for b in skel['bones']:
        q = euler_to_quat(*b['rest_euler'])
        out.append({'id': b['id'], 'parent': b['parent'], 'name': b['name'],
                    'rest_rot': [round(c, 7) for c in q],
                    'rest_pos': [round(c, 5) for c in b['rest_pos']],
                    'rest_euler_xyz': [round(c, 7) for c in b['rest_euler']]})
    return {'source': 'ps2', 'convention': 'local = T * Rz*Ry*Rx (column vectors); -Y up; units ~cm',
            'bones': out}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    entry = int(sys.argv[1])
    skel = parse_skeleton(ps2fmt.load(entry))
    print('entry %d: %d bones (header %d/%d), block end %#x' % (entry, skel['count'], skel['count'], skel['count2'], skel['end']))
    P = world_positions([b['parent'] for b in skel['bones']], [b['rest_euler'] for b in skel['bones']],
                        [b['rest_pos'] for b in skel['bones']])
    for b in skel['bones']:
        print('%2d parent %2d  rot %s  pos %s  world %s' % (
            b['id'], b['parent'], ' '.join('%8.4f' % v for v in b['rest_euler']),
            ' '.join('%9.3f' % v for v in b['rest_pos']), ' '.join('%8.2f' % v for v in P[b['id']])))
    if '--json' in sys.argv:
        path = sys.argv[sys.argv.index('--json') + 1]
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(to_json(skel), f, indent=1)
        print('wrote', path)


if __name__ == '__main__':
    main()
