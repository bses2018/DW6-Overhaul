"""bullets.bin of a new character: the waves and shots of the source as own rows (docs/re/guest_bullets.md).

Library of tools/newchars; a character file holds the table BULLETS.  Life, size, speed and growth come from the player's
own Warriors Orochi 3 Ultimate (LINKFILE_000 entry 6731, row n - 4000; the rows of Warriors Orochi Z are the same ones).
The picture, its sound and the flags come from a stock row of the same kind, or the picture is an effect that
tools/woz/orochi_effects.py put into a free slot: `first` then has the number of that slot as its third part.
"""
import collections
import os
import struct

import dw6tables
import g1a
import guest_bullets
import moveset
import wo3u
from orochi_chain import Rig, frames, qrot

TABLE, BASE, SOURCE_ROW = 6731, 4000, 176
# kind: flags of the row.  BALL flies where he looks, SHOT where the bone or the weapon points (flag 10, in the source
# as well).  ORB = flies slowly where he looks, touches nobody and leaves another row behind when its life ends.  Without
# flag 9 the game takes the way from him to the starting point as the direction, or with flag 11 the z axis of the bone:
# from a hand that is anywhere.
# PICTURE hits nobody and lies still: a second one of the same officer renews it (docs/re/guest_bullets.md)
# THROWN is the weapon in his right hand: it falls, bursts at the first enemy, at a wall, on the ground or when its life ends, and
# leaves the row `follow` there.  FLUNG is the same along the x axis of the bone: out of the hand of somebody who spins
RING, BLAST, AREA, BALL, SHOT, ORB, PICTURE = 'ring', 'blast', 'area', 'ball', 'shot', 'orb', 'picture'
THROWN, FLUNG = 'thrown', 'flung'
KINDS = {RING: {0, 3, 5, 8}, BLAST: {3, 5, 8}, AREA: {0, 5, 8}, BALL: {5, 9, 18}, SHOT: {5, 10, 18},
         ORB: {1, 4, 5, 9, 16, 18}, PICTURE: {0, 4, 5, 8, 9, 18}, THROWN: {2, 9, 13, 15, 16}, FLUNG: {2, 10, 13, 15, 16}}
IN_HAND = THROWN, FLUNG
GROWING = RING, BLAST
RUN_PICTURE = 254                       # number of the row that the DLL makes under him while he runs
Row = collections.namedtuple('Row', 'source kind first second follow power speed', defaults=(0, None, 0))    # speed: not the source's
# the same without a row of a source: all numbers by hand
Own = collections.namedtuple('Own', 'kind first second life power radius height shape speed growth follow', defaults=(0,) * 8)


def bullets(table, folder, pc, second=()):
    """-> bullets.bin; second = numbers that get the second choice of the picture"""
    source = None if all(isinstance(r, Own) for r in table.values()) else wo3u.read_entry(folder, '000', TABLE)
    with open(os.path.join(pc, 'action/unit/motion/BulletData.bin'), 'rb') as f:
        stock = f.read()
    out = {}
    for n, r in table.items():
        if isinstance(r, Own):
            s, (life, power, radius, height, shape, speed, growth, follow) = None, r[3:]
        else:
            at = (r.source - BASE) * SOURCE_ROW
            s = source[at:at + SOURCE_ROW]
            radius, height, shape, speed = struct.unpack_from('<HHBB', s, 0x68)
            # without flag 3 the source does not read the growth; Da Qiao's ring grows all the same
            growth = s[0x7B] if s[0x60] >> 3 & 1 or r.kind in GROWING else 0
            life, power, follow = s[0x15], s[0x19], struct.unpack_from('<H', s, 0x72)[0]
            power, speed = r.power if r.power is not None else power if power != 0xFF else 20, r.speed or speed
        base, scale, *effect = r.second if n in second else r.first
        row = stock[base * guest_bullets.ROW:(base + 1) * guest_bullets.ROW]
        have = {b for b in range(32) if struct.unpack_from('<I', row, 0x40)[0] >> b & 1}
        if (r.kind in GROWING) != bool(growth) or (r.kind in (BALL, SHOT, ORB, *IN_HAND)) != bool(speed) or not life \
                or not radius and r.kind != PICTURE \
                or bool(r.follow) != bool(follow):
            raise ValueError('the numbers of row %d are not those of a %s' % (n, r.kind))
        if r.kind not in (ORB, PICTURE, *IN_HAND) and have & {4, 10, 11, 13, 16} or r.kind == PICTURE and 4 not in have:
            raise ValueError('stock row %d is of another kind' % base)
        if s and r.kind in (BALL, SHOT) and (r.kind == SHOT) != bool(struct.unpack_from('<I', s, 0x60)[0] >> 10 & 1):
            raise ValueError('row %X of the source flies another way' % r.source)
        grows = r.kind in GROWING
        flags = KINDS[r.kind] - ({0} if n == RUN_PICTURE else set())      # that one goes with his feet, not with the ground
        if effect:                                      # it ends with the bullet and lies on the ground: flag 18 needs flag 9
            row, scale, flags = row[:0x51] + b'\xff' + row[0x52:], 10, flags | ({18} if r.kind == SHOT else {9, 18})
        out[n] = guest_bullets.row(row, start=radius if grows else 0, life=life, flags=sum(1 << b for b in flags),
                                   power=power, radius=growth if grows else radius, height=height, shape=shape, speed=speed,
                                   scale=scale, follow=r.follow,
                                   model=guest_bullets.IN_HAND if r.kind in IN_HAND else guest_bullets.NO_MODEL,
                                   effect=effect[0] if effect else 0)
    return guest_bullets.pack(out)


def named(moves, table):
    """numbers of own rows that the motion file names; a stock record must not name one by chance"""
    act, = struct.unpack_from('<I', moves, 4)
    at = 32 + act
    found = {}
    for i in range(192):
        r = moves[at + 64 * i:at + 64 * i + 64]
        for kind, row in ((0x0C, 0x28), (0x1A, 0x2B)):
            if r[row] != 0xFF and r[kind] != 0xFF:
                found.setdefault(r[row], []).append(0x140 + i)
                if r[row] in table and table[r[row]].kind == ORB and r[kind] == moveset.HIPS:
                    raise ValueError('the slow wave of attack %X would start inside the officer: use a hand' % (0x140 + i))
    missing = set(table) - set(found) - {r.follow for r in table.values()} - {RUN_PICTURE}
    if missing:
        raise ValueError('no attack names the own rows %s' % sorted(missing))
    return found


def hands(moves, model, table):
    """joints of the attacks with own rows, or with any row when there are none: u32 count, then per frame u16 action, u16 frame, 64 matrices (x, y, z, place)"""
    rig = Rig(model)
    sections = dw6tables.sections(moves)
    clips, out = dw6tables.sections(sections[2]), []
    for s in sorted({s for n, ss in named(moves, table).items() if n in table or not table for s in ss}):
        clip = g1a.parse(bytes(clips[struct.unpack_from('<I', sections[0], s * 64 + 8)[0]]))
        for f in range(min(frames(clip), 100) + 1):
            world, cells = rig.world(rig.sample(clip, f)), []
            for j in range(64):
                q, o = world.get(j, ((0, 0, 0, 1), (0, 0, 0)))
                for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                    cells += [*qrot(q, axis), 0]
                cells += [*o, 1]
            out.append(struct.pack('<HH1024f', s, f, *cells))
    return struct.pack('<I', len(out)) + b''.join(out)
