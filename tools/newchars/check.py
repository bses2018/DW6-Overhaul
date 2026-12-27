"""Checks a motion file made by tools/newchars against the stock file of its host officer.

  python -I tools/newchars/check.py <new .bin> <stock .bin> <host body .g1m> [weapon x from, to | pair]

Joins of every attack to its parent, of the endless part of rank 4 to itself, and of every other action to the one that follows by itself, loops, jumps between two
frames, feet, hit windows, hands and shaft; and a list of what is still stock.  pair = a weapon in each hand: their place
in the hand instead of the shaft.  The end line says how many faults there are.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'moveset', 'anim')]
import dw6tables  # noqa: E402
import g1a  # noqa: E402
import renbu_audit  # noqa: E402
from orochi_chain import Rig, add, dot, frames, qinv, qrot  # noqa: E402
from retarget import angle  # noqa: E402

NONE, BASE = 0x1FF, 0x140
RESERVED = 0x125                                        # action and clip: the DLL puts the called-up transformation there
BODY = [1, 2, 5, 6, 11, 12, 15, 16, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 39, 40, 41]
SPINE = ((1, 2), (1, 19), (19, 20), (20, 21), (21, 22), (5, 11), (6, 12), (11, 15), (12, 16))


class File:
    def __init__(self, path, rig):
        with open(path, 'rb') as f:
            secs = dw6tables.sections(f.read())
        self.act, self.att, self.rig = bytes(secs[0]), bytes(secs[1]), rig
        self.rest = [bytes(x) for x in secs[3:]]
        self.bank = [bytes(x) for x in dw6tables.sections(secs[2])]
        self.parsed = {}

    def clip_of(self, s):
        return struct.unpack_from('<I', self.act, s * 64 + 8)[0]

    def data(self, s):
        c = self.clip_of(s)
        return self.bank[c] if c < 512 else b''

    def clip(self, s):
        c = self.clip_of(s)
        if c not in self.parsed:
            self.parsed[c] = g1a.parse(self.bank[c])
        return self.parsed[c]

    def length(self, s):
        return frames(self.clip(s))

    def pose(self, s, f):
        return self.rig.sample(self.clip(s), min(f, self.length(s)))

    def action(self, s):
        """the record without the clip number and the motion of the weapon's own joints"""
        a = self.act[s * 64:s * 64 + 64]
        return a[:8] + a[12:0x14] + a[0x1C:]

    def joints_of_weapon(self, s):
        return self.act[s * 64 + 0x14:s * 64 + 0x1C]

    def attack(self, s):
        return self.att[(s - BASE) * 64:(s - BASE) * 64 + 64]

    def parent(self, s):
        return struct.unpack_from('<H', self.attack(s), 8)[0]


# what may stay the host's, and why
LATE = (*range(0x181, 0x184), *range(0x185, 0x190), 0x198, 0x199)
AIR = (0x18, 0x2F, 0x30, 0x32, 0x33, 0x162, 0x163, 0x165, 0x166, 0x168, 0x169, *range(0x181, 0x185), 0x196, 0x197, 0x198, 0x199, 0x19A, 0x1A5)
STAYS = {
    'belongs to the attack of the other officer': (0x7E, 0x7F, 0x80),
    'falls, gets up, rolls, climbs, waits, is beaten': (0x1B, 0x1C, 0x2F, *range(0x30, 0x37), 0x3E, 0x3F, *range(0x60, 0x68), 0x168,
                                              0x169),
    'horse: mounts, hurt, guard': (*range(0x40, 0x44), *range(0x47, 0x4D), 0x5A, 0x77, 0x78, 0x7D, 0x84, 0x85, 0x86, 0x19E, 0x19F)}
# own_stance of fullset.py: he stands and moves as in his stock clips.  Then all of them stay, not only some.
# 81-83, 1A3, 1A4: begin and end in that stance as they are
OWN = (*range(0x1B), 0x37, *range(0x68, 0x74), 0x16C, 0x16D, 0x16F, 0x172, 0x173, 0x174, 0x196, 0x197, 0x1A0)
OWN_MORE = (0x81, 0x82, 0x83, 0x1A3, 0x1A4)


def rest(new, old, faults):
    """the actions beside the attacks: what is still stock, joins, loops, feet"""
    live = [s for s in range(512) if new.data(s)]
    same = [s for s in live if new.clip(s).__dict__ and new.data(s) == old.data(s)]
    led = []
    for s in live:
        if s in same or not old.data(s) or new.clip_of(s) != old.clip_of(s):
            continue
        n = new.length(s)
        if n == old.length(s) and n > 6 and turn(new.pose(s, n // 2), old.pose(s, n // 2), BODY[:-1])[0] < 1:
            led.append(s)
    room = 12 + abs(new.pose(0, 0)[1][1][1] - old.pose(0, 0)[1][1][1])          # some stand taller than their host
    for s in led:                                               # turns alone do not show it: a rider who sank through the horse
        n = new.length(s)
        far, f = max((abs(new.pose(s, f)[1][1][1] - old.pose(s, f)[1][1][1]), f) for f in range(0, n + 1, 2))
        if far > room:
            faults.append('%X: the hips are %.0f units off the height of the stock clip in frame %d' % (s, far, f))
    own = OWN + OWN_MORE if 0 in same else ()
    if own:
        print('his own stance: every clip that is no attack is that of the stock file')
        faults += ['%X: another clip than the stock one, but the stance is stock' % s for s in OWN if s in live and s not in same]
    known = {s: why for why, group in STAYS.items() for s in group}
    for why in STAYS:
        print('%s: stock %s; led into the new stance %s' % (
            why, ' '.join('%X' % s for s in same if known.get(s) == why) or '-', ' '.join('%X' % s for s in led if known.get(s) == why) or '-'))
    missed = [s for s in same + led if s not in known and s not in own]
    print('still stock: ' + (' '.join('%X' % s for s in missed) or '-'))
    faults += ['%X: still the move of the host' % s for s in missed]
    idle, guard, ride, relaxed = (new.pose(s, 0) for s in (0, 0xC, 0x44, 0x35))
    sole = min(new.rig.world(idle)[j][1][1] for j in (17, 18))
    for s in live:
        if s in STAYS['belongs to the attack of the other officer']:
            continue
        n, follows = new.length(s), struct.unpack_from('<H', new.act, s * 64 + 12)[0]
        end = new.pose(s, new.attack(s)[11] if (s in LATE or s == 0x191) and s > 0x184 else n)
        if follows and follows < 512 and new.data(follows):
            goals, where = [new.pose(follows, 0)], '%X' % follows
            r = new.attack(follows) if BASE <= follows < BASE + 192 else None
            if r and r[10] != 0xFF and not r[0] & 0x40:
                goals.append(new.pose(follows, r[10]))
        else:
            goals, where = [idle, guard, ride, relaxed], 'the stance'
        joints = BODY[:-1] if 0x185 <= s <= 0x1D9 else BODY         # the weapon turns on
        far = min(turn(end, g, joints) for g in goals)
        if old.data(s) and old.data(follows or 0):
            was = turn(old.pose(s, old.length(s)), old.pose(follows or 0, 0), BODY)[0]
        else:
            was = 0
        if far[0] > max(20 if 0x185 <= s <= 0x1D9 else 6, was + 8):   # the source has steps in its Musou
            faults.append('%X: %.0f degrees from its end to %s (joint %d; stock %.0f)' % (s, *far[:1], where, far[1], was))
        if s < BASE or s in same:
            jump, p, low = (0, 0, 0), new.pose(s, 0), 1e9
            for f in range(1, n + 1):
                q = new.pose(s, f)
                jump = max(jump, (*turn(p, q, BODY), f))
                p = q
                w = new.rig.world(q)
                low = min(low, w[17][1][1], w[18][1][1])
            if s not in same and jump[0] > 60:
                print('  %X: joint %d turns %.0f degrees in frame %d' % (s, jump[1], jump[0], jump[2]))
            if s not in same and s not in led and s < 0x40 and s not in AIR and low < sole - 2.5:
                faults.append('%X: a foot at %.1f, stance %.1f' % (s, low, sole))


def turn(p, q, joints):
    return max((angle(p[j][0], q[j][0]), j) for j in joints)


def segment_gap(a, b, c, d):
    """shortest distance of two segments, sampled"""
    best = 1e9
    for i in range(9):
        p = tuple(x + (y - x) * i / 8 for x, y in zip(c, d))
        u, v = add(b, a, -1), add(p, a, -1)
        t = max(0.0, min(1.0, dot(u, v) / max(dot(u, u), 1e-9)))
        best = min(best, math.dist(p, add(a, u, t)))
    return best


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    pair = a[3:] == ['pair']
    a = a[:3] if pair else a
    if len(a) not in (3, 5):
        print(__doc__)
        return 2
    with open(a[2], 'rb') as f:
        rig = Rig(f.read())
    new, old = File(a[0], rig), File(a[1], rig)
    x0, x1 = (float(x) for x in a[3:]) if len(a) == 5 else (-40.0, 230.0)
    global LATE
    if new.parent(0x1C9) == 0x18E:                              # the ring of the Musou is one longer
        LATE += (0x1C9,)
    faults = []
    changed = [s for s in range(512) if new.action(s) != old.action(s) or new.data(s) != old.data(s)
               or s >= BASE and s < BASE + 192 and new.attack(s) != old.attack(s)]
    print('changed actions: ' + ' '.join('%X' % s for s in changed))
    still = [s for s in range(512) if new.joints_of_weapon(s) != old.joints_of_weapon(s)]
    if still:
        own, bank = [s for s in still if new.joints_of_weapon(s) != struct.pack('<2I', NONE, NONE)], dw6tables.sections(new.rest[0])
        for s in own:                                           # a staff that grows: as long as the clip of the body
            c, = struct.unpack_from('<I', new.joints_of_weapon(s))
            if c != new.clip_of(s) or not len(bank[c]) or frames(g1a.parse(bytes(bank[c]))) != new.length(s):
                faults.append('%X: other motion for the joints of the weapon' % s)
        print('no motion for the joints of the weapon any more: %d actions; own motion: %s' % (
            len(still) - len(own), ' '.join('%X' % s for s in own) or '-'))
    if new.rest[1:] != old.rest[1:]:
        faults.append('something behind the clips has changed')
    live = [s for s in changed if new.data(s) and s >= BASE]
    if {0x14C, 0x14D} & set(live) and new.attack(0x14D)[0] & 0x20:         # 14C follows 14D too, which is not its parent
        far = turn(new.pose(0x14D, new.attack(0x14D)[11]), new.pose(0x14C, 0), [j for j in new.pose(0x14C, 0) if j <= 72 and (pair or j != 42)])
        print('without end: 14D into 14C again: %.1f degrees (joint %d)' % far)
        if far[0] > 6:
            faults.append('14D: join of %.0f degrees back into 14C' % far[0])
    idle = new.pose(0, 0)
    stance = rig.world(idle)
    sole = min(stance[17][1][1], stance[18][1][1])
    print('slot clip frames cut  gate parent  join: mean / max (joint)  jump: max (joint, frame)  toe  shaft: free hand, in body')
    for s in live:
        r, n = new.attack(s), new.length(s)
        strong = r[0] & 0x40 and s not in LATE
        cut = r[10] if strong else r[11]
        end = min(cut, n)
        parent = new.parent(s)
        text = '-'
        if BASE <= parent < BASE + 192 and parent not in (0x153, NONE) and not new.data(parent):
            faults.append('%X follows %X, which has no clip' % (s, parent))
            before = None
        elif BASE <= parent < BASE + 191 and parent != 0x153:
            q = new.attack(parent)
            at = q[10] if q[0] & 0x40 and parent not in LATE else q[11]
            before = new.pose(parent, at)
        elif parent == 0x153:
            before = new.pose(0x153, 99)
        else:
            before = None
        start = new.pose(s, r[10] if s in LATE and r[10] < n else 0)   # behind another one it begins there
        if before:
            d = [angle(before[j][0], start[j][0]) for j in BODY]
            chain = s < 0x15D or s > 0x1D9                          # elsewhere the source has steps, a weapon that turns
            worst = turn(before, start, [j for j in start if j <= (72 if chain else 40) and (pair or j != 42)])
            text = '%4.1f / %4.1f (%d)' % (sum(d) / len(d), *worst)
            if worst[0] > (3 if chain else 30):
                faults.append('%X: join of %.0f degrees' % (s, worst[0]))
        jump, low, free, inside, p = (0, 0, 0), 1e9, 0, 0, start
        for f in range(0, n + 1):
            q = new.pose(s, f)
            if f:
                jump = max(jump, (*turn(p, q, BODY + [42] * pair), f))
            p = q
            w = rig.world(q)
            low = min(low, w[17][1][1], w[18][1][1])
            if f <= end:
                turned, at = w[41]
                if pair:
                    free = max(free, math.dist(w[39][1], at), math.dist(w[40][1], w[42][1]))
                    continue
                gap = min(math.hypot(*qrot(qinv(turned), add(w[h][1], at, -1))[1:]) for h in (39, 40))
                free = max(free, gap)
                tip, back = (add(at, qrot(turned, (x, 0, 0))) for x in (x1, x0))
                inside += min(segment_gap(w[i][1], w[j][1], back, tip) for i, j in SPINE) < 6
        for k, row in ((0x0C, 0x28), (0x1A, 0x2B)):
            # the Musou goes on at the cut; let go, the clip runs on, and a hit behind the cut is its last blow
            if r[k] != 0xFF and r != old.attack(s) and not (r[k + 1] <= r[k + 2] and r[k + 2] <= (n if strong or s in LATE else min(cut, n))):
                faults.append('%X: hit window %d-%d, cut %d, length %d' % (s, r[k + 1], r[k + 2], cut, n))
        if new.act[s * 64] & 1 and not r[3] & 1 and old.attack(s)[3] & 1 == 0 and old.act[s * 64] != new.act[s * 64]:
            faults.append('%X: the action takes buttons, the attack does not' % s)
        # a stock clip in which only the arms got a new grip keeps its own feet
        if low < sole - 1.5 and s not in AIR and not (old.data(s) and old.length(s) == n and all(
                angle(new.pose(s, f)[j][0], old.pose(s, f)[j][0]) < 0.1 for f in (0, n // 2, n) for j in (17, 18, 1))):
            faults.append('%X: a foot at %.1f' % (s, low))
        print('%3X  %3X  %4d  %3s  %02X   %3X  %-22s %5.0f (%d, %d)  %4.1f  %4.0f  %d of %d' % (
            s, new.clip_of(s), n, '-' if cut == 255 else cut, r[0], parent, text, *jump, low, free, inside, min(end, n) + 1))
    for s in range(BASE, 0x1FF):                                # a stock attack behind a new one
        if s not in changed and new.data(s) and new.parent(s) in live and new.parent(s) != 0x153:
            faults.append('stock attack %X still follows %X' % (s, new.parent(s)))
    if new.bank[RESERVED] or any(new.clip_of(s) == RESERVED for s in range(512)) or new.clip_of(RESERVED) != NONE:
        faults.append('%X: this action and this clip belong to the transformation' % RESERVED)
    with open(a[0], 'rb') as f, open(a[2], 'rb') as g:           # 14D goes back to 14C, whose parent is another hit
        ring = renbu_audit.File(f.read(), g.read(), {}, None).joins()
    print('endless part, mean angle: ' + ', '.join('%X to %X %.0f' % x[:3] for x in ring))
    faults += ['%X to %X: %.0f degrees, the endless part jumps' % x[:3] for x in ring if x[2] > renbu_audit.OPEN]
    rest(new, old, faults)
    print('%d faults' % len(faults))
    for x in faults:
        print('  ' + x)
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
