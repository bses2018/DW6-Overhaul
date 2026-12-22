"""PS2 (SLUS-21774) skeletal animation decoder (the `0x51` format).

See docs/formats/ps2_anim.md for the format and the ELF evidence.
Standard library only; run with `python -I`.

Animation blob (one per sec2 slot of a motion container, or one per section
of the 6-section files 270-353):

    u32 tag     = 0x51 (constant; skipped by the evaluator, which is passed blob+4)
    u32 ntracks
    u32 nframes                 time runs 0 .. nframes; sample t = 0 .. nframes-1 (60 fps)
    track[ntracks]:
        u32 desc   bits 0-7   bone index
                   bits 8-12  channel: 0,1,2 = rotation x,y,z (radians, Euler)
                                       3,4,5 = translation x,y,z
                   bits 13-15 floats per key: 0 = channel is 0.0 (no data)
                                              1 = constant (1 float)
                                              5 = cubic segments (end, a, b, c, d)
                   bits 18-31 key count
        f32 data[type * count]

Cubic segment k covers (end[k-1], end[k]] with end[-1] = 0; the evaluator picks
the first key with end > t, u = (t - start) / (end - start),
value = ((a*u + b)*u + c)*u + d.  (ELF 0x153750.)

Rotations are absolute local Euler angles; local matrix = T * Rz * Ry * Rx.
Bones without tracks keep their rest pose.

usage:
    python -I ps2_anim.py info  <entry> [slot]          header / track summary
    python -I ps2_anim.py scan  [first last]            validate every blob in entries 157-353
    python -I ps2_anim.py dump  <entry> <slot> <model entry> <out.json>
                                (slot = section index for the 6-section files 270-353)
    python -I ps2_anim.py check <entry> <slot> <model entry> [frame]   forward kinematics sanity check
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, HERE)
import ps2fmt  # noqa: E402
import ps2_skel  # noqa: E402

TAG = 0x51
FPS = 60


# --- containers -------------------------------------------------------------

def sections(data):
    """Motion container: u32 n, u32 size[n], header padded to ((n+4)&~3)*4."""
    n = struct.unpack_from('<I', data, 0)[0]
    sizes = struct.unpack_from('<%dI' % n, data, 4)
    off = ((n + 4) & ~3) * 4
    out = []
    for s in sizes:
        out.append(data[off:off + s])
        off += s
    return out


def is_anim(blob):
    return len(blob) >= 12 and struct.unpack_from('<I', blob, 0)[0] == TAG


def entry_anims(entry):
    """Return {(section, slot): blob} for every animation in a motion entry.

    Banks (sec2/3/4 of the 5-section files) give slot = bank index; the
    6-section files hold one animation per section (slot = None)."""
    data = ps2fmt.load(entry)
    out = {}
    for si, sec in enumerate(sections(data)):
        if is_anim(sec):
            out[(si, None)] = sec
        elif si >= 2 and len(sec) >= 4:
            for j, blob in enumerate(sections(sec)):
                if blob:
                    out[(si, j)] = blob
    return out


def get_anim(entry, slot, section=None):
    a = entry_anims(entry)
    if section is None:
        if (2, slot) in a:
            return a[(2, slot)]
        if (slot, None) in a:          # 6-section files: slot = section index
            return a[(slot, None)]
        raise KeyError('entry %d has no animation %s' % (entry, slot))
    return a[(section, slot)]


# --- parsing / evaluation ---------------------------------------------------

def parse(blob):
    tag, ntracks, nframes = struct.unpack_from('<3I', blob, 0)
    if tag != TAG:
        raise ValueError('tag %#x' % tag)
    o = 12
    tracks = []
    for _ in range(ntracks):
        desc = struct.unpack_from('<I', blob, o)[0]
        o += 4
        bone = desc & 0xFF
        ch = (desc >> 8) & 0x1F
        per = (desc >> 13) & 7
        count = (desc >> 18) & 0x3FFF
        n = per * count
        vals = struct.unpack_from('<%df' % n, blob, o) if n else ()
        o += 4 * n
        if per == 0:
            keys = None
        elif per == 1:
            keys = vals[0]
        elif per == 5:
            keys = [vals[5 * k:5 * k + 5] for k in range(count)]
        else:
            keys = ('raw', per, vals)   # never seen; kept so the walk stays aligned
        tracks.append({'bone': bone, 'ch': ch, 'type': per, 'count': count, 'keys': keys})
    return {'tag': tag, 'ntracks': ntracks, 'nframes': nframes, 'tracks': tracks,
            'end': o, 'size': len(blob)}


def eval_track(tr, t):
    if tr['type'] == 0:
        return 0.0
    if tr['type'] == 1:
        return tr['keys']
    if tr['type'] != 5:
        raise ValueError('unsupported key type %d' % tr['type'])
    keys = tr['keys']
    start = 0.0
    k = 0
    while k < len(keys) - 1 and keys[k][0] <= t:   # first key whose end > t
        start = keys[k][0]
        k += 1
    end, a, b, c, d = keys[k]
    u = (t - start) / (end - start) if end != start else 0.0
    return ((a * u + b) * u + c) * u + d


def sample(anim, skel=None, nbones=None):
    """Return per-bone per-frame Euler and position lists.

    out[bone] = {'euler': [[rx,ry,rz]...] , 'pos': [[x,y,z]...] or None, 'animated': bool}
    Missing channels take the rest value (the game resets bones to rest before evaluating)."""
    nf = anim['nframes']
    by_bone = {}
    for tr in anim['tracks']:
        by_bone.setdefault(tr['bone'], {})[tr['ch']] = tr
    if nbones is None:
        nbones = len(skel['bones']) if skel else max(by_bone) + 1
    out = {}
    for b in range(nbones):
        rest_e = skel['bones'][b]['rest_euler'] if skel and b < len(skel['bones']) else [0.0, 0.0, 0.0]
        rest_p = skel['bones'][b]['rest_pos'] if skel and b < len(skel['bones']) else [0.0, 0.0, 0.0]
        chans = by_bone.get(b, {})
        has_pos = any(c in chans for c in (3, 4, 5))
        eul, pos = [], []
        for f in range(nf):
            t = float(f)
            eul.append([eval_track(chans[c], t) if c in chans else rest_e[c] for c in (0, 1, 2)])
            if has_pos:
                pos.append([eval_track(chans[c], t) if c in chans else rest_p[c - 3] for c in (3, 4, 5)])
        out[b] = {'euler': eul, 'pos': pos if has_pos else None, 'animated': bool(chans)}
    return out


def to_json(anim, skel, meta=None):
    s = sample(anim, skel)
    tracks = []
    for b in sorted(s):
        rot, prev = [], None
        for e in s[b]['euler']:
            q = ps2_skel.euler_to_quat(*e)          # w >= 0 for the first frame
            if prev is not None and sum(x * y for x, y in zip(q, prev)) < 0:
                q = tuple(-c for c in q)            # keep the sign continuous across frames
            prev = q
            rot.append([round(c, 7) for c in q])
        pos = [[round(c, 5) for c in p] for p in s[b]['pos']] if s[b]['pos'] is not None else None
        tracks.append({'bone': b, 'rot': rot, 'pos': pos,
                       'src': 'anim' if s[b]['animated'] else 'rest'})
    d = {'fps': FPS, 'frames': anim['nframes'],
         'note': 'rot = absolute local quaternion (x,y,z,w) of Rz*Ry*Rx; pos = absolute local '
                 'translation, null = rest_pos; bone 0 pos = root motion; -Y up',
         'tracks': tracks}
    if meta:
        d['meta'] = meta
    return d


# --- CLI --------------------------------------------------------------------

def cmd_info(entry, slot=None):
    for (si, j), blob in sorted(entry_anims(entry).items(), key=lambda x: (x[0][0], -1 if x[0][1] is None else x[0][1])):
        if slot is not None and j != slot and not (j is None and si == slot):
            continue
        a = parse(blob)
        types = {}
        for tr in a['tracks']:
            types[tr['type']] = types.get(tr['type'], 0) + 1
        bones = sorted(set(tr['bone'] for tr in a['tracks']))
        pos_bones = sorted(set(tr['bone'] for tr in a['tracks'] if tr['ch'] >= 3))
        print('sec %d slot %-4s frames %4d tracks %3d types %s bones %d (max %d) pos-bones %s size %d end %d' % (
            si, j, a['nframes'], a['ntracks'], types, len(bones), bones[-1], pos_bones, a['size'], a['end']))


def cmd_scan(first=157, last=353):
    total = 0
    bad = []
    chmax = 0
    types = set()
    for e in range(first, last + 1):
        try:
            anims = entry_anims(e)
        except Exception as ex:   # noqa: BLE001
            bad.append((e, 'container', str(ex)))
            continue
        for key, blob in anims.items():
            total += 1
            try:
                a = parse(blob)
            except Exception as ex:   # noqa: BLE001
                bad.append((e, key, str(ex)))
                continue
            if a['end'] > a['size'] or a['size'] - a['end'] >= 16 or any(blob[a['end']:]):
                bad.append((e, key, 'tail %d..%d' % (a['end'], a['size'])))
            for tr in a['tracks']:
                types.add(tr['type'])
                if key[0] == 2:
                    chmax = max(chmax, tr['ch'])
                if tr['type'] == 5 and abs(tr['keys'][-1][0] - a['nframes']) > 1e-3:
                    bad.append((e, key, 'last key end %g != nframes %d' % (tr['keys'][-1][0], a['nframes'])))
                    break
    print('animations %d, problems %d, key types %s, max channel in body banks %d' % (total, len(bad), sorted(types), chmax))
    for b in bad[:30]:
        print('  ', b)


def cmd_check(entry, slot, model, frame=0):
    skel = ps2_skel.parse_skeleton(ps2fmt.load(model))
    anim = parse(get_anim(entry, slot))
    s = sample(anim, skel)
    parents = [b['parent'] for b in skel['bones']]
    eul = [s[b]['euler'][frame] for b in range(len(parents))]
    pos = [s[b]['pos'][frame] if s[b]['pos'] else skel['bones'][b]['rest_pos'] for b in range(len(parents))]
    P = ps2_skel.world_positions(parents, eul, pos)
    for i in range(len(P)):
        print('%2d %s' % (i, ' '.join('%8.2f' % v for v in P[i])))


def cmd_dump(entry, slot, model, path):
    skel = ps2_skel.parse_skeleton(ps2fmt.load(model))
    anim = parse(get_anim(entry, slot))
    d = to_json(anim, skel, {'entry': entry, 'slot': slot, 'model_entry': model,
                             'ntracks': anim['ntracks']})
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(d, f, separators=(',', ':'))
    print('wrote %s (%d frames, %d bones)' % (path, anim['nframes'], len(d['tracks'])))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    if a[0] == 'info':
        cmd_info(int(a[1]), int(a[2]) if len(a) > 2 else None)
    elif a[0] == 'scan':
        cmd_scan(*(int(x) for x in a[1:3]))
    elif a[0] == 'dump':
        cmd_dump(int(a[1]), int(a[2]), int(a[3]), a[4])
    elif a[0] == 'check':
        cmd_check(int(a[1]), int(a[2]), int(a[3]), int(a[4]) if len(a) > 4 else 0)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
