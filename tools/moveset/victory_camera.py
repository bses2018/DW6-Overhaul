"""Victory / defeat cameras for the six PS2 movesets (static, stdlib only).

    python -I victory_camera.py build [--out FILE]   write extracted/port/camera/wlview.bin
    python -I victory_camera.py check [FILE ...]     validate the conversion and a built/kit wlview.bin

Background: docs/re/movesets.md section 7.

The PC win/lose camera is a G1A camera track (type 0x66, 9 curves) taken from camera/wlview.bin
(archive 0x15, loaded once by FUN_004026a0 into [[0x75C424]+0x2D0]).  FUN_00422cf0 picks entry
2*cam + mode, where cam comes from a 48-entry motion-set -> camera table built on the stack (stock:
28 cameras; the clone sets share their family's camera: 20/23/28/30/43 -> 24 spear, 22/29/36/41 -> 22,
19/21/24/27/44 -> 25, 40 -> 21).  Mode 0 is the stage-clear camera (scenario A170(2), slot 0x3C pose),
mode 1 the defeat camera (A170(3), slot 0x3E).

The PS2 keeps one camera per character id: LINKDATA 1353 + 41*mode + char (82 records, PS2 animation
format 0x51, bone 0 channels 9-16).  For every stock character the PS2 camera is the PC camera (sign
and channel map below; `check` measures it); for the six PS2 movesets it is their own.  The ports play
the PS2 victory poses, so they need the PS2 cameras: this tool appends them as cameras 28-33, and the
DLL (ps2content.cpp, C-WINCAM) points sets 20/22/23/27/30/40 at them when the loaded wlview has them.

PS2 -> PC (validated on the stock cameras; 20+ of them agree to < 1.2 units at every frame):
    PC curve 0..2 (eye)    = -ch9,  -ch10, +ch11
    PC curve 3..5 (target) = -ch12, -ch13, +ch14
    PC curve 6             =  ch16 (roll)        PC curve 7 = ch15 (fov, radians)
    PC curve 8             =  1.0 (constant in every stock camera)
    PS2 cubic segment (end frame, a, b, c, d) -> G1A key (a, b, c, d), time end/60 s (same u form).
    Duration nframes/60 (not (n-1)/60 as for body clips); G1A +0x0C = 1, flags 0x01, one group [(0, 0)].
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'anim'))
import ps2fmt  # noqa: E402
import g1a as G  # noqa: E402

PC_WLVIEW = os.path.join(ROOT, 'extracted', 'pc', 'camera', 'wlview.bin')
OUT = os.path.join(ROOT, 'extracted', 'port', 'camera', 'wlview.bin')
KIT = os.path.join(ROOT, 'extracted', 'port', 'kits', 'ALL', 'mods', 'camera', 'wlview.bin')

PS2_CAM = 1353          # + 41 * mode + char
PS2_CHARS = 41
STOCK_CAMS = 28         # PC wlview: 56 entries = 28 cameras x 2 modes
# motion set -> new camera index; must match kWinCamSet in src/game/ps2content.cpp (C-WINCAM)
PORT_CAMS = ((20, 28), (22, 29), (23, 30), (27, 31), (30, 32), (40, 33))
NAMES = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
# FUN_00422cf0 stack table (VA 0x422D48-0x422EC4): motion set 0..47 -> camera (-1 -> 0)
STOCK_MAP = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 26, 23, 25, 24, 25, 22, 24, 25, 26, 23, 25,
             24, 22, 24, 23, 26, 17, 18, 19, 22, 20, 15, -1, 21, 22, 23, 24, 25, 26, -1, 27]

CH_MAP = (9, 10, 11, 12, 13, 14, 16, 15)       # PC curves 0..7
CH_SIGN = (-1, -1, 1, -1, -1, 1, 1, 1)
F1 = G.f2bits(1.0)


def container(d):
    n = struct.unpack_from('<I', d, 0)[0]
    return [d[o:o + s] for o, s in (struct.unpack_from('<II', d, 4 + 8 * k) for k in range(n))]


def pack_container(blobs):
    hdr = 4 + 8 * len(blobs)
    out, off, table = [], hdr, []
    for b in blobs:
        table.append((off, len(b)))
        out.append(b)
        off += len(b)
    head = struct.pack('<I', len(blobs)) + b''.join(struct.pack('<II', o, s) for o, s in table)
    return head + b''.join(out)


def ps2_cam(char, mode):
    """-> (nframes, {channel: (type, count, floats)})"""
    d = ps2fmt.load(PS2_CAM + PS2_CHARS * mode + char)
    tag, nt, nf = struct.unpack_from('<III', d, 0)
    if tag != 0x51:
        raise ValueError('PS2 %d: tag %#x' % (PS2_CAM + PS2_CHARS * mode + char, tag))
    off, ch = 12, {}
    for _ in range(nt):
        desc = struct.unpack_from('<I', d, off)[0]
        typ, cnt, bone, c = (desc >> 13) & 7, desc >> 18, desc & 0xFF, (desc >> 8) & 31
        if bone != 0 or typ not in (0, 1, 5) or c in ch:
            raise ValueError('PS2 camera %d/%d: unexpected track %#x' % (char, mode, desc))
        ch[c] = (typ, cnt, struct.unpack_from('<%df' % (typ * cnt), d, off + 4))
        off += 4 + 4 * typ * cnt
    if off != len(d) or sorted(ch) != sorted(CH_MAP):
        raise ValueError('PS2 camera %d/%d: %d of %d bytes, channels %s' % (char, mode, off, len(d), sorted(ch)))
    return nf, ch


def _neg(bits):
    return bits ^ 0x80000000


def convert(char, mode):
    """PS2 camera (char, mode) -> PC G1A bytes, segment for segment (no resampling)."""
    nf, ch = ps2_cam(char, mode)
    dur = G.f2bits(nf / 60.0)
    curves = []
    for c, sign in zip(CH_MAP, CH_SIGN):
        typ, cnt, data = ch[c]
        if typ in (0, 1):
            v = data[0] if typ == 1 else 0.0
            keys = [(0, 0, 0, G.f2bits(v))]
            times = [dur]
        else:
            keys, times = [], []
            for k in range(cnt):
                e, a, b, cc, d = data[5 * k:5 * k + 5]
                keys.append(tuple(G.f2bits(x) for x in (a, b, cc, d)))
                times.append(G.f2bits(e / 60.0))
            if data[5 * (cnt - 1)] != nf:
                raise ValueError('PS2 camera %d/%d ch%d ends at %s, nframes %d' % (char, mode, c, data[5 * (cnt - 1)], nf))
            times[-1] = dur
        if sign < 0:
            keys = [tuple(_neg(x) if x else x for x in k) for k in keys]   # keep +0.0 as stock does for zeros
        curves.append(G.Curve(keys, times))
    curves.append(G.Curve([(0, 0, 0, F1)], [dur]))
    g = G.G1A()
    g.unk0c, g.flags, g.unk0f, g.duration = 1, 0x01, 0, dur
    g.tracks = [G.Track(0x66, curves)]
    g.groups = [[(0, 0)]]
    blob = G.write(g)
    G.parse(blob)            # strict: canonical layout
    return blob


# ---------------------------------------------------------------- evaluation (check)

def _seg(keys_times, t):
    st = 0.0
    for k, (key, e) in enumerate(keys_times):
        if e > t or k == len(keys_times) - 1:
            u = min(max((t - st) / (e - st), 0.0), 1.0) if e > st else 0.0
            a, b, c, d = key
            return ((a * u + b) * u + c) * u + d
        st = e


def g1a_eval(curve, t):
    return _seg([(tuple(G.bits2f(x) for x in k), G.bits2f(e)) for k, e in zip(curve.keys, curve.times)], t)


def g1a_samples(blob):
    g = G.parse(blob)
    n = round(g.fduration * 60)
    cs = g.tracks[0].curves
    pre = [[(tuple(G.bits2f(x) for x in k), G.bits2f(e)) for k, e in zip(c.keys, c.times)] for c in cs]
    return n, [[_seg(p, f / 60.0) for p in pre] for f in range(n + 1)]


def diff(a, b):
    na, sa = g1a_samples(a)
    nb, sb = g1a_samples(b)
    if na != nb:
        return None
    w = [0.0] * 9
    for fa, fb in zip(sa, sb):
        for i in range(9):
            w[i] = max(w[i], abs(fa[i] - fb[i]))
    return max(w[0:6]), max(w[6], w[7]), w[8]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build(out):
    stock = open(PC_WLVIEW, 'rb').read()
    ents = container(stock)
    assert len(ents) == 2 * STOCK_CAMS and pack_container(ents) == stock, 'stock wlview layout'
    for cam, (s, c) in enumerate(PORT_CAMS):
        assert c == STOCK_CAMS + cam
        for mode in (0, 1):
            ents.append(convert(s, mode))
    data = pack_container(ents)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'wb') as f:
        f.write(data)
    print('wrote %s: %d B, %d entries (%d cameras), md5 %s' % (out, len(data), len(ents), len(ents) // 2, md5(data)))
    for s, c in PORT_CAMS:
        print('  set %2d %-9s -> camera %d (entries %d/%d) from PS2 %d/%d' % (
            s, NAMES[s], c, 2 * c, 2 * c + 1, PS2_CAM + s, PS2_CAM + PS2_CHARS + s))
    return data


def check(paths):
    bad = []
    stock = open(PC_WLVIEW, 'rb').read()
    sents = container(stock)
    # 1. stock round-trip and stock cameras vs their PS2 source
    for k, b in enumerate(sents):
        if G.write(G.parse(b)) != b:
            bad.append('stock entry %d does not round-trip' % k)
    print('=== stock cameras vs the converted PS2 camera of the same character (max |diff| over every frame)')
    first = {}
    for s, cam in enumerate(STOCK_MAP[:PS2_CHARS]):
        if s not in NAMES and s != 28:      # 28 (Sun Ce) has his own PS2 camera, like the six ports
            first.setdefault(max(cam, 0), s)
    close = exact = 0
    for cam in range(STOCK_CAMS):
        s = first.get(cam)
        if s is None:
            print('  cam %2d: no PS2 character maps to it' % cam)
            continue
        for mode in (0, 1):
            conv = convert(s, mode)
            d = diff(conv, sents[2 * cam + mode])
            tag = 'length differs' if d is None else 'pos %.2f, angle %.4f, c8 %.3f' % d
            ok = d is not None and d[0] < 1.5 and d[1] < 0.05 and d[2] == 0
            close += ok
            exact += conv == sents[2 * cam + mode]
            print('  cam %2d mode %d (PS2 char %2d)%s: %s' % (cam, mode, s, ' (port set)' if s in NAMES else '',
                                                             tag + ('' if ok else '   <- re-authored on PC')))
    print('  %d of %d stock entries match their PS2 camera within 1.5 units / 0.05 rad (%d byte-exact)' % (
        close, 2 * STOCK_CAMS, exact))
    if close < 30:
        bad.append('only %d stock cameras match the PS2 transform' % close)
    # 2. clip lengths: the camera is authored for the pose it films
    print('=== port pose length (own sec2 slot 0x3C / 0x3E, frames) vs camera length (mode 0 / 1)')
    sys.path.insert(0, HERE)
    import dw6tables as T
    build_dir = os.path.join(ROOT, 'extracted', 'port', 'build')
    for s, c in PORT_CAMS:
        n0, n1 = ps2_cam(s, 0)[0], ps2_cam(s, 1)[0]
        old = STOCK_MAP[s]
        o0, o1 = (round(G.parse(sents[2 * old + m]).fduration * 60) for m in (0, 1))
        pose = '?'
        for f in sorted(os.listdir(build_dir)):
            if f[:2] == '%02d' % s and f.endswith('.bin') and f[2:3].isalpha() and 'rosetta' not in f:
                bank = T.sections(T.sections(open(os.path.join(build_dir, f), 'rb').read())[2])
                pose = '%d/%d' % tuple(round(G.parse(bank[x]).fduration * 60) for x in (0x3C, 0x3E))
        print('  set %2d %-9s pose %-7s PS2 camera %3d/%3d (new cam %d); stock clone camera %d = %3d/%3d' % (
            s, NAMES[s], pose, n0, n1, c, old, o0, o1))
    # 3. built files
    for p in paths:
        if not os.path.isfile(p):
            print('=== %s: missing' % p)
            continue
        d = open(p, 'rb').read()
        ents = container(d)
        print('=== %s: %d B, %d entries, md5 %s' % (p, len(d), len(ents), md5(d)))
        if pack_container(ents) != d:
            bad.append(p + ': not a packed container')
        if ents[:2 * STOCK_CAMS] != sents:
            bad.append(p + ': stock entries 0-55 changed')
        if len(ents) != 2 * (STOCK_CAMS + len(PORT_CAMS)):
            bad.append(p + ': %d entries' % len(ents))
        for s, c in PORT_CAMS:
            for mode in (0, 1):
                if 2 * c + mode < len(ents) and ents[2 * c + mode] != convert(s, mode):
                    bad.append('%s: entry %d is not the PS2 camera of set %d' % (p, 2 * c + mode, s))
    print('\nResult: %s' % ('OK' if not bad else 'FAIL'))
    for b in bad:
        print('  ' + b)
    return 1 if bad else 0


def main(argv):
    if not argv or argv[0] not in ('build', 'check'):
        print(__doc__)
        return 2
    if argv[0] == 'build':
        out = argv[argv.index('--out') + 1] if '--out' in argv else OUT
        build(out)
        return 0
    return check(argv[1:] or [OUT, KIT])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
