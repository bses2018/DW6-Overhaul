"""Orochi's rings, balls and areas: his own bullet rows, and the attacks that name them.

  python -I tools/wo3u/orochi_bullets.py <Warriors Orochi 3 Ultimate folder> <extracted/pc> <out bullets.bin> [numbers | real]
  python -I tools/wo3u/orochi_bullets.py hands <moves.bin> <P16_Ryofu.g1m> <out>

First form: the file alone; the rows with these numbers get the second choice of the picture, e.g. "21 24 27";
with "real" all rows show his own effects (REAL), which need the effect files in effect/ of the mods folder.
Second form: the joints of each attack with an own row, frame by frame, for tests/attack_bullets_test.cpp.

Life, size, speed, growth and power come from the player's own Orochi 3 (LINKFILE_000 entry 6731, row n - 4000).  The
picture, its sound and the flags come from a stock DW6 row of the same kind; REAL has the numbers of his own effects.  Format and limits of the file: docs/re/guest_bullets.md.  Why these pictures: docs/re/import_orochi.md.
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'moveset'), os.path.join(HERE, '..', 'anim')]
import dw6tables  # noqa: E402
import guest_bullets  # noqa: E402
import wo3u  # noqa: E402

TABLE, BASE, SOURCE_ROW = 6731, 4000, 176
RING, AREA, BALL, FAN, WAVE = 'ring', 'area', 'ball', 'fan', 'wave'
# flags that the stock row must have; a wave is a ball that runs over the ground
KINDS = {RING: {0, 3, 5, 8}, AREA: {0, 5, 8}, BALL: {5, 9, 18}, FAN: {5, 9, 18}, WAVE: {0, 5, 9, 18}}
HIPS, LEFT, RIGHT = 18, 8, 9                                # hit types: the joint at which the bullet starts

# source: a number of table 6731, or (another table, row in it).  first, second: stock row with the picture, its scale
Row = collections.namedtuple('Row', 'source kind first second')
ROWS = {
    20: Row(0x1169, RING, (201, 10), (248, 10)),            # C1a, triangle in the air
    21: Row(0x116A, BALL, (204, 30), (136, 19)),            # C1b
    22: Row(0x116B, FAN, (150, 10), (130, 8)),              # C1c
    23: Row(0x117E, AREA, (187, 9), (124, 11)),             # C2a
    24: Row(0x117F, BALL, (204, 10), (169, 10)),            # C3a
    25: Row(0x1167, AREA, (187, 5), (69, 6)),               # C3b, N2
    26: Row(0x1182, RING, (201, 12), (248, 12)),            # C4c
    27: Row(0x1168, BALL, (204, 18), (138, 11)),            # N9
    28: Row(0x1183, RING, (201, 10), (248, 10)),            # Musou: the circle round the hand on the ground, its hits
    29: Row(0x1184, RING, (201, 10), (248, 10)),            # triangle in a run, last blow of the Musou
}
# The picture of the Musou circle: a bullet that lies still and hits nobody, like stock row 64.  The source starts it as an
# effect of the action (cue 0x31D), together with each hit.  Here each hit renews the first one, so that it stays (Renew in
# src/game/guest_bullets.cpp); it lives a little longer than the 40 frames between two hits.  Without his effects it shows
# nothing.
CIRCLE, CIRCLE_ROW, NOTHING = 30, 64, 0xFF
PICTURES = {CIRCLE: 46}                                     # number: life
# number: effect, 0 = none.  The effects are endless, so all rows get flag 18 with them: the effect belongs to the
# bullet and ends with it.  Their size does not follow the scale of the row.
REAL = {20: 144, 21: 146, 22: 148, 23: 150, 24: 151, 25: 152, 26: 162, 27: 164, 28: 0, 29: 230, CIRCLE: 231}
LIFE, POWER = {}, {}                                        # number: instead of the source's; action: in its attack record
# action: (number, hit type, first frame, last frame, repeat every n frames)
SHOTS = {
    0x141: (25, RIGHT, 22, 22, 0), 0x148: (27, HIPS, 36, 36, 0),
    0x154: (23, HIPS, 20, 20, 0), 0x1D4: (23, HIPS, 38, 38, 0), 0x1D5: (23, HIPS, 38, 38, 0),
    0x1D9: (24, HIPS, 33, 33, 0), 0x1DA: (24, HIPS, 33, 33, 0),
    **{s: (25, LEFT, 27, 27, 0) for s in (0x1DB, 0x1DC, 0x159, 0x15A)},
    **{s: (21, LEFT, 27, 27, 0) for s in (0x1E3, 0x1E4, 0x1E5)},
    **{s: (22, RIGHT, 36, 56, 4) for s in (0x1E6, 0x1E7)},
}
CIRCLES = (*range(0x185, 0x18E), 0x191, 0x194, 0x1C1, 0x1C2, 0x1C3)          # the steps with the hand on the ground
# these had a stock ring in the same frame: only the number changes
RINGS = {**dict.fromkeys((0x15C, 0x1A6, 0x1A7, 0x1A8), 20), 0x1E2: 26, **dict.fromkeys((0x15E, 0x161, 0x1C5), 29), 0x167: 20,
         **dict.fromkeys(CIRCLES, 28)}
SHOWS = dict.fromkeys(CIRCLES, CIRCLE)                      # action: its picture, in the second channel
HELD = (0x15C, 0x1A6, 0x1A7, 0x1A8)                         # these keep two flags of the stock record
OFF = b'\xff\xff\xff\x00\x00\xff\xff\x01\xff\xff\xff\x01\xff\xff'      # a channel without a hit


def flags(row):
    value, = struct.unpack_from('<I', row, 0x40)
    return {b for b in range(32) if value >> b & 1}


def bullets(folder, pc, second=(), real=False):
    """-> bullets.bin; `second`: numbers that get the second choice of the picture; `real`: his own effects"""
    tables = {t: wo3u.read_entry(folder, '000', t) for t in {TABLE, *(r.source[0] for r in ROWS.values() if isinstance(r.source, tuple))}}
    with open(os.path.join(pc, 'action/unit/motion/BulletData.bin'), 'rb') as f:
        stock = f.read()
    out = {}
    for n, r in ROWS.items():
        table, number = r.source if isinstance(r.source, tuple) else (TABLE, r.source - BASE)
        s = tables[table][number * SOURCE_ROW:(number + 1) * SOURCE_ROW]
        radius, height, shape, speed = struct.unpack_from('<HHBB', s, 0x68)
        life, power, growth = LIFE.get(n, s[0x15]), s[0x19], s[0x7B]
        base, scale = r.second if n in second else r.first
        row = stock[base * guest_bullets.ROW:(base + 1) * guest_bullets.ROW]
        if (r.kind == RING) != bool(growth) or (r.kind in (BALL, FAN, WAVE)) != bool(speed) or not life or not radius:
            raise ValueError('row %s of the source is not a %s' % (r.source, r.kind))
        want = KINDS[r.kind] - ({9} if r.kind == FAN else set()) | ({10} if r.kind == FAN else set())
        ring = r.kind == RING
        out[n] = guest_bullets.row(row, start=radius if ring else 0, life=life, power=power if power != 0xFF else 20,
                                   flags=sum(1 << b for b in want), radius=growth if ring else radius, height=height,
                                   shape=shape, speed=speed, scale=scale)
        if not KINDS[r.kind] - {8} <= flags(row) | {0, 3, 8}:
            raise ValueError('stock row %d is of another kind' % base)
    row = stock[CIRCLE_ROW * guest_bullets.ROW:(CIRCLE_ROW + 1) * guest_bullets.ROW]
    if flags(row) != {0, 4, 5, 8} or any(row[0x44:0x48]):
        raise ValueError('stock row %d is not a picture without hits' % CIRCLE_ROW)
    for n, life in PICTURES.items():
        still = guest_bullets.row(row, life=life)
        out[n] = (still[0][:0x51] + bytes((NOTHING,)) + still[0][0x52:], *still[1:])
    for n, effect in REAL.items() if real else ():
        row = bytearray(out[n][0])
        low = 0 < effect < 0x7C                             # beyond the byte: the DLL reads it from the head of the row
        row[0x51:0x53] = bytes((effect - 0x7C if effect and not low else NOTHING, 10))
        row[0x42] |= 1 << 18 - 16
        if n in ROWS and ROWS[n].kind in (RING, AREA) or n in PICTURES:
            row[0x41] |= 1 << 9 - 8
        out[n] = (bytes(row), out[n][1], effect if low else 0)
    return guest_bullets.pack(out)


def arm(moves):
    """the finished motion file with his own rows in the attack records; clips and all other bytes stay"""
    data = bytearray(moves)
    act = 32
    att = act + struct.unpack_from('<I', data, 4)[0]
    for i in range(192):
        if {data[att + i * 64 + 0x28], data[att + i * 64 + 0x2B]} & {*ROWS, *PICTURES}:
            raise ValueError('action %X names a stock row with an own number' % (0x140 + i))
    for s, n in RINGS.items():
        o = att + (s - 0x140) * 64
        for kind, row in ((0x0C, 0x28), (0x1A, 0x2B)):
            if data[o + row] != 0xFF:
                if data[o + kind] != HIPS:
                    raise ValueError('action %X has no ring' % s)
                data[o + row] = n
    for s, (n, kind, first, last, repeat) in SHOTS.items():
        o = att + (s - 0x140) * 64
        r = data[o:o + 64]
        r[0x0C:0x0F] = bytes((kind, first, last))
        r[0x1A:0x28] = OFF
        r[0x28:0x2E] = bytes((n, 0, 0, 0xFF, 0, 0))
        if s < 0x1E3 or s > 0x1E7:                          # was a blow: the flags that stock bullets have in this place
            if s < 0x150:                                   # square
                r[2], r[3] = 0x82, 5
            else:
                r[2], r[3], r[4] = 0x92 | (r[2] & 0x14 if s in HELD else 0), 0x25, r[4] & 0xBF
        r[0x35] = repeat
        if r[0x2F] != 0xFF:
            r[0x30] = max(1, first - 2)
        data[o:o + 64] = r
        a = act + s * 64
        cues = [c for c in dw6tables.cues(data[a:a + 64]) if c[0] not in (0xFF, 0xF3)]
        data[a:a + 64] = dw6tables.pack_cues(bytes(data[a:a + 64]), cues + [(0xF3, f) for f in range(first, last + 1, 2 * repeat or 1)])
    for s, n in SHOWS.items():
        o = att + (s - 0x140) * 64
        data[o + 0x1A:o + 0x28] = data[o + 0x0C:o + 0x1A]
        data[o + 0x2B:o + 0x2E] = bytes((n, 0, 0))
    for s, power in POWER.items():
        data[att + (s - 0x140) * 64 + 0x0F] = power
    return bytes(data)


def hands(moves, model):
    """u32 count, then per frame: u16 action, u16 frame, 64 matrices (rows x, y, z, place)"""
    import g1a
    import orochi_chain
    rig = orochi_chain.Rig(model)
    sections = dw6tables.sections(moves)
    clips, out = dw6tables.sections(sections[2]), []
    for s in sorted({*SHOTS, *RINGS}):
        clip = g1a.parse(bytes(clips[struct.unpack_from('<I', sections[0], s * 64 + 8)[0]]))
        for f in range(min(orochi_chain.frames(clip), 80) + 1):
            world = rig.world(rig.sample(clip, f))
            cells = []
            for j in range(64):
                q, o = world.get(j, ((0, 0, 0, 1), (0, 0, 0)))
                for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                    cells += [*orochi_chain.qrot(q, axis), 0]
                cells += [*o, 1]
            out.append(struct.pack('<HH1024f', s, f, *cells))
    return struct.pack('<I', len(out)) + b''.join(out)


def main(a):
    def read(path):
        with open(path, 'rb') as f:
            return f.read()
    if len(a) == 4 and a[0] == 'hands':
        blob = hands(read(a[1]), read(a[2]))
    elif len(a) in (3, 4) and a[0] != 'hands':
        real = a[3:] == ['real']
        blob = bullets(a[0], a[1], {int(n) for n in a[3].split()} if len(a) == 4 and not real else (), real)
    else:
        print(__doc__)
        return 2
    with open(a[-1] if a[0] == 'hands' else a[2], 'wb') as f:
        f.write(blob)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
