"""DW6 PC G1A ("_A1G", version "0024") animation reader, writer and sampler.

Format: see docs/formats/g1a.md.  Standard library only.

    python -I g1a.py roundtrip <motion.bin> [...]   byte round-trip every G1A in sec2..4
    python -I g1a.py info <motion.bin> <sec> <slot> header / tracks summary
    python -I g1a.py check <motion.bin> [...]       spline continuity / quaternion norm stats

API:
    g = parse(data)        -> G1A
    data = write(g)        -> bytes (all offsets/sizes/padding recomputed)
    sample(g, t)           -> {bone_id: Pose}   (group 0, like the engine)
    sample_frames(g, fps)  -> (times, {bone_id: [Pose...]})
    from_samples(...)      -> G1A built from dense per-frame samples (for converters)
"""
import json
import math
import struct
import sys

MAGIC = b'_A1G'
VERSION = b'2400'          # stored bytes; the exe compares the u32 with 0x30303432

# channel-group ("track") type -> number of scalar curves, from FUN_00666270
#   0: none (rest pose)            1: rot euler xyz          2: rot quat xyzw
#   3: euler + pos                 4: quat + pos              5: scale + euler + pos
#   6: scale + quat + pos          0x65/0x66: 8 / 9 curves (FUN_006666e0, not skeletal)
NCURVES = {0: 0, 1: 3, 2: 4, 3: 6, 4: 7, 5: 9, 6: 10, 0x65: 8, 0x66: 9}
# curve slots for each type: (scale, rot, pos) as (start, length) or None
LAYOUT = {
    0: (None, None, None),
    1: (None, (0, 3), None),
    2: (None, (0, 4), None),
    3: (None, (0, 3), (3, 3)),
    4: (None, (0, 4), (4, 3)),
    5: ((0, 3), (3, 3), (6, 3)),
    6: ((0, 3), (3, 4), (7, 3)),
}

_f2u = struct.Struct('<f')


def f2bits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def bits2f(b):
    return struct.unpack('<f', struct.pack('<I', b))[0]


def pad16(n):
    return (n + 15) & ~15


class Curve:
    """One scalar channel: piecewise cubic.  keys[i] = (a, b, c, d) as raw u32 float
    bits, times[i] = segment end time (raw bits, seconds).  Segment i covers
    [times[i-1], times[i]) (times[-1] := 0); value = ((a*u + b)*u + c)*u + d with
    u = (t - t0) / (t1 - t0) in [0, 1]."""
    __slots__ = ('keys', 'times')

    def __init__(self, keys, times):
        self.keys = keys
        self.times = times

    def ftimes(self):
        return [bits2f(t) for t in self.times]

    def fkeys(self):
        return [tuple(bits2f(c) for c in k) for k in self.keys]

    def eval(self, t):
        return _eval(self.fkeys(), self.ftimes(), t)


def _find(times, t):
    """FUN_00669a90 (disassembly at 0x669A90): k = index of the first key time > t
    (it advances while time <= t), u = (t - time[k-1]) / (time[k] - time[k-1]).
    At t >= last time the engine would index one past the curve (stock last time ==
    duration); here that case returns the end of the last segment (k = n-1, u = 1)."""
    n = len(times)
    k = 0
    while k < n and times[k] <= t:
        k += 1
    if k >= n:
        return n - 1, 1.0
    if k > 0:
        t0 = times[k - 1]
        return k, (t - t0) / (times[k] - t0)
    return 0, (t / times[0]) if times[0] else 0.0


def _eval(fkeys, ftimes, t):
    k, u = _find(ftimes, t)
    a, b, c, d = fkeys[k]
    return ((a * u + b) * u + c) * u + d


class Track:
    """Channel group for one bone: type + curves (see NCURVES/LAYOUT)."""
    __slots__ = ('type', 'curves')

    def __init__(self, type_, curves):
        self.type = type_
        self.curves = curves


class G1A:
    def __init__(self):
        self.unk0c = 0        # u8 +0x0C (always 0 in DW6)
        self.flags = 0x21     # u8 +0x0D: 0x20 = quaternion rotations, 0x10 = scale
        self.unk0f = 0        # u8 +0x0F
        self.duration = 0     # raw bits of f32 +0x10 (seconds)
        self.tracks = []      # list[Track]
        self.groups = []      # list[list[(bone_id, track_index)]]

    @property
    def fduration(self):
        return bits2f(self.duration)


class FormatError(Exception):
    pass


def parse(data, strict=True):
    """Parse a G1A.  With strict=True every structural invariant that write() relies on
    is asserted, so parse+write proves the writer reproduces the layout."""
    d = bytes(data)
    if d[:4] != MAGIC or d[4:8] != VERSION:
        raise FormatError('not a G1A 0024: %r' % d[:8])
    size16, = struct.unpack_from('<I', d, 8)
    g = G1A()
    g.unk0c, g.flags, ngroups, g.unk0f = struct.unpack_from('<BBBB', d, 0xC)
    g.duration, data16 = struct.unpack_from('<II', d, 0x10)
    if strict:
        if size16 * 16 != len(d):
            raise FormatError('size field %#x != %#x' % (size16 * 16, len(d)))
        if d[0x18:0x20] != bytes(8):
            raise FormatError('nonzero +0x18')
    gofs = struct.unpack_from('<%dI' % ngroups, d, 0x20)
    desc_index = {}       # descriptor file offset -> track index
    order = []
    for gi in range(ngroups):
        go = (gofs[gi] + 2) * 16
        cnt, mx = struct.unpack_from('<HH', d, go)
        ents = []
        for i in range(cnt):
            bone, off = struct.unpack_from('<II', d, go + 4 + 8 * i)
            do = go + off * 16
            if do not in desc_index:
                desc_index[do] = len(order)
                order.append(do)
            ents.append((bone, desc_index[do]))
        if strict and cnt and mx != max(b for b, _ in ents):
            raise FormatError('group %d max id %d != %d' % (gi, mx, max(b for b, _ in ents)))
        g.groups.append(ents)
    for do in order:
        ty, = struct.unpack_from('<I', d, do)
        if ty not in NCURVES:
            raise FormatError('unknown track type %d at %#x' % (ty, do))
        curves = []
        for c in range(NCURVES[ty]):
            n, off = struct.unpack_from('<II', d, do + 4 + 8 * c)
            ko = do + off * 16
            keys = [struct.unpack_from('<4I', d, ko + 16 * k) for k in range(n)]
            times = list(struct.unpack_from('<%dI' % n, d, ko + 16 * n))
            curves.append(Curve(keys, times))
        g.tracks.append(Track(ty, curves))
    if strict:
        if write(g) != d:
            raise FormatError('non-canonical layout (write() differs)')
        if data16 * 16 != _layout(g)[1]:
            raise FormatError('+0x14 mismatch')
    return g


def _layout(g):
    """Compute offsets: returns (group_offsets, key_start, desc_offsets, curve_offsets, size)."""
    ng = len(g.groups)
    p = 0x20 + pad16(4 * ng)
    group_off = []
    for ents in g.groups:
        group_off.append(p)
        p += pad16(4 + 8 * len(ents))
    desc_off = []
    for tr in g.tracks:
        desc_off.append(p)
        p += pad16(4 + 8 * len(tr.curves))
    key_start = p
    curve_off = []
    for tr in g.tracks:
        co = []
        for cv in tr.curves:
            co.append(p)
            n = len(cv.keys)
            p += 16 * n + pad16(4 * n)
        curve_off.append(co)
    return group_off, key_start, desc_off, curve_off, p


def write(g):
    group_off, key_start, desc_off, curve_off, size = _layout(g)
    out = bytearray(size)
    out[0:8] = MAGIC + VERSION
    struct.pack_into('<IBBBBII', out, 8, size // 16, g.unk0c, g.flags, len(g.groups), g.unk0f,
                     g.duration, key_start // 16)
    for gi, go in enumerate(group_off):
        struct.pack_into('<I', out, 0x20 + 4 * gi, go // 16 - 2)
        ents = g.groups[gi]
        struct.pack_into('<HH', out, go, len(ents), max([b for b, _ in ents] or [0]))
        for i, (bone, ti) in enumerate(ents):
            struct.pack_into('<II', out, go + 4 + 8 * i, bone, (desc_off[ti] - go) // 16)
    for ti, tr in enumerate(g.tracks):
        do = desc_off[ti]
        struct.pack_into('<I', out, do, tr.type)
        for c, cv in enumerate(tr.curves):
            ko = curve_off[ti][c]
            n = len(cv.keys)
            struct.pack_into('<II', out, do + 4 + 8 * c, n, (ko - do) // 16)
            for k, key in enumerate(cv.keys):
                struct.pack_into('<4I', out, ko + 16 * k, *key)
            struct.pack_into('<%dI' % n, out, ko + 16 * n, *cv.times)
    return bytes(out)


# ---------------------------------------------------------------- sampling

class Pose:
    """Local pose of one bone.  rot: quaternion (x,y,z,w), normalised as the engine does
    for types 2/4/6; for euler types (1/3/5) rot is None and euler holds the raw xyz.
    pos/scale are None when the track does not animate them (engine keeps rest)."""
    __slots__ = ('rot', 'euler', 'pos', 'scale')

    def __init__(self):
        self.rot = self.euler = self.pos = self.scale = None


def _norm(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q) if n else (0.0, 0.0, 0.0, 1.0)


def track_pose(tr, t, cache=None):
    sl, rl, pl = LAYOUT[tr.type]
    vals = []
    for cv in tr.curves:
        if cache is not None:
            fk, ft = cache.setdefault(id(cv), (cv.fkeys(), cv.ftimes()))
        else:
            fk, ft = cv.fkeys(), cv.ftimes()
        vals.append(_eval(fk, ft, t))
    p = Pose()
    if sl:
        p.scale = tuple(vals[sl[0]:sl[0] + sl[1]])
    if pl:
        p.pos = tuple(vals[pl[0]:pl[0] + pl[1]])
    if rl:
        r = vals[rl[0]:rl[0] + rl[1]]
        if rl[1] == 4:
            p.rot = _norm(r)
        else:
            p.euler = tuple(r)
    return p


def sample(g, t, group=0, cache=None):
    t = min(max(t, 0.0), g.fduration)       # FUN_00667c20 clamps to [0, duration]
    return {bone: track_pose(g.tracks[ti], t, cache) for bone, ti in g.groups[group]}


def frame_count(g, fps=60):
    """Inclusive sample count: frames at t = i/fps for i = 0 .. round(duration*fps)."""
    return int(round(g.fduration * fps)) + 1


def sample_frames(g, fps=60, group=0):
    n = frame_count(g, fps)
    times = [min(i / fps, g.fduration) for i in range(n)]
    cache = {}
    out = {bone: [] for bone, _ in g.groups[group]}
    for t in times:
        for bone, p in sample(g, t, group, cache).items():
            out[bone].append(p)
    return times, out


def to_json(g, fps=60, group=0):
    """Intermediate dump: absolute local rotation (x,y,z,w) and local position per
    sampled frame (inclusive endpoint).  pos is null when the track has no position
    curves (the engine then uses the model's rest position)."""
    times, frames = sample_frames(g, fps, group)
    tracks = []
    for bone, ti in g.groups[group]:
        ps = frames[bone]
        tr = g.tracks[ti]
        if ps[0].rot is None:
            raise ValueError('euler track type %d not supported in dump' % tr.type)
        tracks.append({
            'bone': bone,
            'type': tr.type,
            'rot': [[round(c, 7) for c in p.rot] for p in ps],
            'pos': [[round(c, 5) for c in p.pos] for p in ps] if ps[0].pos is not None else None,
        })
    return {
        'fps': fps,
        'frames': len(times),
        'duration': g.fduration,
        'frame_times': 'i/fps for i in 0..frames-1 (last = duration)',
        'rotation_space': 'absolute local (replaces rest rotation; not relative to rest)',
        'quat_order': 'xyzw',
        'groups': [[b for b, _ in ents] for ents in g.groups],
        'tracks': tracks,
    }


# ---------------------------------------------------------------- building

def _align_quats(qs):
    out = []
    prev = None
    for q in qs:
        q = _norm(q)
        if prev is not None and sum(a * b for a, b in zip(prev, q)) < 0:
            q = tuple(-c for c in q)
        out.append(q)
        prev = q
    return out


def _linear_curve(values, times, tol=0.0):
    """Piecewise-linear curve through (times[i], values[i]); times[0] must be 0.
    With tol > 0 interior knots are dropped greedily while the max deviation stays
    <= tol.  Returns a Curve (raw float bits)."""
    n = len(values)
    if n == 1 or all(v == values[0] for v in values):
        end = times[-1] if times[-1] > 0 else 1.0 / 60
        return Curve([(0, 0, 0, f2bits(values[0]))], [f2bits(end)])
    knots = [0]
    i = 0
    while i < n - 1:
        j = i + 1
        if tol > 0:
            while j + 1 < n:
                cand = j + 1
                ok = True
                for m in range(i + 1, cand):
                    u = (times[m] - times[i]) / (times[cand] - times[i])
                    v = values[i] + (values[cand] - values[i]) * u
                    if abs(v - values[m]) > tol:
                        ok = False
                        break
                if not ok:
                    break
                j = cand
        knots.append(j)
        i = j
    keys, ts = [], []
    for a, b in zip(knots, knots[1:]):
        v0, v1 = values[a], values[b]
        keys.append((0, 0, f2bits(v1 - v0), f2bits(v0)))
        ts.append(f2bits(times[b]))
    return Curve(keys, ts)


def _cubic(values, times, a, b):
    """The cubic from knot a to knot b that passes through both and is nearest to the samples between (least squares):
    v0 + (v1 - v0) u + u (1 - u) (p + q u) -> p, q, largest deviation.  Half way between two samples it may leave the
    straight line only as much as the curve bends the same way on both sides of them: a joint that jumps from one
    frame to the next would else swing out before and after it, and the game does ask for times between the frames"""
    v0, d, t0, span = values[a], values[b] - values[a], times[a], times[b] - times[a]
    rows, aa, ab, bb, ay, by = [], 0.0, 0.0, 0.0, 0.0, 0.0
    for m in range(a + 1, b):
        u = (times[m] - t0) / span
        x = u * (1 - u)
        z, y = x * u, values[m] - v0 - d * u
        rows.append((x, z, y))
        aa, ab, bb, ay, by = aa + x * x, ab + x * z, bb + z * z, ay + x * y, by + z * y
    det = aa * bb - ab * ab
    if len(rows) >= 2 and det > 1e-12 * aa * bb:
        p, q = (ay * bb - by * ab) / det, (by * aa - ay * ab) / det
    else:
        p, q = (ay / aa if aa else 0.0), 0.0
    worst = max((abs(p * x + q * z - y) for x, z, y in rows), default=0.0)
    if rows:
        def bend(m):
            m = min(max(m, 1), len(values) - 2)
            return values[m - 1] - 2 * values[m] + values[m + 1]
        for m in range(a, b):
            u = ((times[m] + times[m + 1]) / 2 - t0) / span
            off = abs(v0 + d * u + u * (1 - u) * (p + q * u) - (values[m] + values[m + 1]) / 2)
            x, y = bend(m), bend(m + 1)
            worst = max(worst, off - (0.2 * min(abs(x), abs(y)) if x * y > 0 else 0.0))
    return p, q, worst


def _cubic_curve(values, times, tol):
    """As _linear_curve, with the cubic segments that the game's own files have: exact at the knots, elsewhere within tol.
    Fewer keys for the same moves, so a set takes less of the memory of a battle."""
    n = len(values)
    if n == 1 or all(v == values[0] for v in values):
        return _linear_curve(values, times)
    keys, ts, a = [], [], 0
    while a < n - 1:
        # the longest segment that is near enough: steps that double, then between the last good and the first bad one
        good, bad, step = a + 1, n, 2
        while good < n - 1:
            b = min(a + step, n - 1)
            step *= 2
            if b <= good:
                continue
            if _cubic(values, times, a, b)[2] > tol:
                bad = b
                break
            good = b
        while bad - good > 1:
            b = (good + bad) // 2
            if _cubic(values, times, a, b)[2] > tol:
                bad = b
            else:
                good = b
        p, q, _ = _cubic(values, times, a, good)
        keys.append((f2bits(-q), f2bits(q - p), f2bits(values[good] - values[a] + p), f2bits(values[a])))
        ts.append(f2bits(times[good]))
        a = good
    return Curve(keys, ts)


def from_samples(duration, fps, tracks, groups=None, flags=0x21, tol_rot=0.0, tol_pos=0.0):
    """Build a G1A from dense samples.

    tracks: list of dicts {"bone": id, "rot": [[x,y,z,w]...], "pos": [[x,y,z]...] or None}
            sampled at t = i/fps, i = 0..N-1 (inclusive endpoint, N = round(duration*fps)+1).
    groups: list of bone-id lists; default [all bones].  Group 1 of stock body
            animations is a subset of group 0 that shares its tracks.
    Rotations become type 2 (quat) or type 4 (quat + pos) tracks with one linear
    segment per frame, or with cubic ones as long as tol_* allows."""
    g = G1A()
    g.flags = flags
    g.duration = f2bits(duration)
    bone_track = {}
    tracks = sorted(tracks, key=lambda tr: tr['bone'])      # stock order: ascending id
    for tr in tracks:
        n = len(tr['rot'])
        times = [min(i / fps, duration) for i in range(n)]
        if n > 1:
            times[-1] = duration
        qs = _align_quats(tr['rot'])
        curves = [(_cubic_curve if tol_rot > 0 else _linear_curve)([q[c] for q in qs], times, tol_rot) for c in range(4)]
        ty = 2
        if tr.get('pos') is not None:
            ty = 4
            curves += [(_cubic_curve if tol_pos > 0 else _linear_curve)([p[c] for p in tr['pos']], times, tol_pos) for c in range(3)]
        bone_track[tr['bone']] = len(g.tracks)
        g.tracks.append(Track(ty, curves))
    if groups is None:
        groups = [[tr['bone'] for tr in tracks]]
    for bl in groups:
        missing = [b for b in bl if b not in bone_track]
        if missing:
            raise ValueError('group bones without a track: %s' % missing)
        g.groups.append([(b, bone_track[b]) for b in sorted(bl)])
    return g


# stock group-1 set of body animations (5,541 of 5,684 two-group files)
STOCK_GROUP1 = [1, 2, 5, 6, 11, 12, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40, 41, 42]


# ---------------------------------------------------------------- motion .bin helpers

def container(d, o=0):
    n, = struct.unpack_from('<I', d, o)
    sz = struct.unpack_from('<%dI' % n, d, o + 4)
    p = o + ((n + 4) & ~3) * 4
    out = []
    for s in sz:
        out.append((p, s))
        p += s
    return out


def motion_g1as(d):
    """Yield (section, slot, bytes) for every G1A in sec2..4 of a motion .bin."""
    for k, (p, s) in enumerate(container(d)):
        if k < 2:
            continue
        for slot, (q, t) in enumerate(container(d, p)):
            if t and d[q:q + 4] == MAGIC:
                yield k, slot, d[q:q + t]


def _main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == 'roundtrip':
        tot = ok = 0
        for f in argv[1:]:
            d = open(f, 'rb').read()
            for k, slot, b in motion_g1as(d):
                tot += 1
                try:
                    g = parse(b, strict=True)
                    if write(g) == b:
                        ok += 1
                    else:
                        print('MISMATCH', f, k, slot)
                except FormatError as e:
                    print('FAIL', f, k, slot, e)
        print('%d / %d G1A byte-exact' % (ok, tot))
        return 0 if ok == tot else 2
    if cmd == 'info':
        d = open(argv[1], 'rb').read()
        sec, slot = int(argv[2]), int(argv[3])
        b = dict(((k, s), x) for k, s, x in motion_g1as(d))[(sec, slot)]
        g = parse(b)
        print('size %d duration %.6f flags %#x groups %d tracks %d frames@60 %d' % (
            len(b), g.fduration, g.flags, len(g.groups), len(g.tracks), frame_count(g)))
        for gi, ents in enumerate(g.groups):
            print(' group %d: %d bones: %s' % (gi, len(ents), [x for x, _ in ents]))
        for bone, ti in g.groups[0]:
            tr = g.tracks[ti]
            print('  bone %3d type %d keys %s' % (bone, tr.type, [len(c.keys) for c in tr.curves]))
        return 0
    if cmd == 'dump':
        d = open(argv[1], 'rb').read()
        sec, slot, out = int(argv[2]), int(argv[3]), argv[4]
        fps = float(argv[5]) if len(argv) > 5 else 60
        b = dict(((k, s), x) for k, s, x in motion_g1as(d))[(sec, slot)]
        open(out, 'w').write(json.dumps(to_json(parse(b), fps)))
        print('wrote', out)
        return 0
    if cmd == 'check':
        maxc = 0.0
        maxq = 0.0
        lastt = 0.0
        nseg = 0
        for f in argv[1:]:
            d = open(f, 'rb').read()
            for k, slot, b in motion_g1as(d):
                g = parse(b, strict=False)
                dur = g.fduration
                for tr in g.tracks:
                    for cv in tr.curves:
                        fk, ft = cv.fkeys(), cv.ftimes()
                        lastt = max(lastt, abs(ft[-1] - dur))
                        for i in range(len(fk) - 1):
                            a, b_, c, dd = fk[i]
                            maxc = max(maxc, abs(a + b_ + c + dd - fk[i + 1][3]))
                            nseg += 1
                    sl, rl, pl = LAYOUT.get(tr.type, (None, None, None))
                    if rl and rl[1] == 4:
                        cs = tr.curves[rl[0]:rl[0] + 4]
                        knots = sorted(set(t for cv in cs for t in cv.ftimes()) | {0.0})
                        for t in knots:
                            q = [_eval(cv.fkeys(), cv.ftimes(), t) for cv in cs]
                            maxq = max(maxq, abs(math.sqrt(sum(x * x for x in q)) - 1))
        print('segments %d  max C0 jump %.3g  max |q|-1 at knots %.3g  max |last time - duration| %.3g'
              % (nseg, maxc, maxq, lastt))
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
