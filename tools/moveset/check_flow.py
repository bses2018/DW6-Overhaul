"""Poses of a motion file in the order in which the game shows them: jumps, stops and restarts.

  python -I tools/moveset/check_flow.py <flow.txt> <moves.bin> <model.g1m> [scenario ...]
  python -I tools/moveset/check_flow.py edges <flow.txt> <moves.bin> <model.g1m>

flow.txt is the output of tests/move_flow_test.cpp for that motion file.  A step is the largest turn of a body part from
one tick to the next in the world, in degrees; "sword" is that of the weapon.
First form: per scenario each change of the action with its step, the step before and after it, and each time in which
he stands still for more than 6 ticks inside an attack or in the air.
Second form: the same for what comes after every action, and still parts inside every clip of an attack.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'anim'), os.path.join(HERE, '..', 'wo3u')]
import dw6tables  # noqa: E402
import g1a  # noqa: E402
import orochi_chain as chain  # noqa: E402

BODY = [j for j in chain.MAP]
WEAPON = 41
STILL, LONGEST = 0.35, 6                                    # degrees a tick; ticks


class Poses:
    def __init__(self, moves, model):
        sections = dw6tables.sections(moves)
        self.rig = chain.Rig(model)
        self.actions, self.bank = sections[0], dw6tables.sections(sections[2])
        self.clips, self.seen = {}, {}

    def clip(self, action):
        n, = struct.unpack_from('<I', self.actions, action * 64 + 8)
        if n not in self.clips:
            self.clips[n] = g1a.parse(bytes(self.bank[n]), strict=False) if n < len(self.bank) and self.bank[n] else None
        return self.clips[n]

    def local(self, action, frame):
        key = action, round(frame, 2)
        if key not in self.seen:
            self.seen[key] = self.rig.sample(self.clip(action), max(frame, 0))
        return self.seen[key]

    def shown(self, t):
        """the pose of one tick, as FUN_004e2b60 mixes it"""
        _, action, frame, blend, start, old, old_frame, older, older_frame, share, _ = t
        now = self.local(action, frame if frame >= 0 else start)
        if frame >= 0 or old == 0xFFFF:
            return now
        was = self.local(old, old_frame)
        if older != 0xFFFF:
            was = mix(was, self.local(older, older_frame), share)
        return mix(was, now, frame / blend + 1)

    def world(self, t):
        return self.rig.world(self.shown(t))


def mix(a, b, w):
    return {j: (chain.slerp(a[j][0], b[j][0], w), chain.lerp(a[j][1], b[j][1], w)) if j in b else a[j] for j in a}


def step(a, b, joints=BODY):
    return max(math.degrees(2 * math.acos(min(1, abs(chain.dot(a[j][0], b[j][0]))))) for j in joints)


def moved(a, b):
    """largest way of a hand, foot or the head, seen from the hips"""
    return max(math.dist(chain.add(a[j][1], a[1][1], -1), chain.add(b[j][1], b[1][1], -1)) for j in (17, 18, 22, 39, 40))


def tick(line):
    p = line.split()
    return (int(p[1]), int(p[2], 16), float(p[3]), float(p[4]), float(p[5]), int(p[6], 16), float(p[7]), int(p[8], 16),
            float(p[9]), float(p[10]), float(p[11]))


def scenarios(path):
    out, edges, last = [], [], None
    with open(path, encoding='ascii') as f:
        for line in f:
            if line[0] == 'S':
                out.append((line[2:].strip(), []))
                last = out[-1][1]
            elif line[0] == 'E':
                _, action, kind = line.split()
                edges.append([int(action, 16), kind, None, None])
                last = None
            elif line[0] == 'T':
                if last is None:
                    edges[-1][2] = tick(line)
                else:
                    last.append(tick(line))
            elif line[0] == 'B':
                edges[-1][3] = float(line.split()[1])
    return out, edges


def play(poses, name, ticks):
    worlds = [poses.world(t) for t in ticks]
    steps = [step(a, b) for a, b in zip(worlds, worlds[1:])]
    swords = [step(a, b, [WEAPON]) for a, b in zip(worlds, worlds[1:])]
    print(name)
    run = 0
    for i, t in enumerate(ticks):
        if i and i + 1 < len(ticks) and (t[1] != ticks[i - 1][1] or t[2] < ticks[i - 1][2]):
            around = max(steps[max(0, i - 3):i - 1] + steps[i:i + 2])
            print('  tick %3d %3X at %4.1f -> %3X at %4.1f  step %5.1f sword %5.1f way %5.1f   around it %5.1f' % (
                t[0], ticks[i - 1][1], ticks[i - 1][2], t[1], t[2], steps[i - 1], swords[i - 1], moved(worlds[i - 1], worlds[i]), around))
        attack = t[1] >= 0x140
        still = attack and i and max(steps[i - 1], swords[i - 1]) < STILL
        if not still and run > LONGEST:
            print('  STILL for %d ticks before tick %d, in %X' % (run, t[0], ticks[i - 1][1]))
        run = run + 1 if still else 0


def check_edges(poses, edges):
    for action, kind, t, before in edges:
        if not t or before is None or not poses.clip(action) or not poses.clip(t[1]):
            continue
        a = [poses.rig.world(poses.local(action, max(0, before - k))) for k in (1, 0)]
        b = poses.world(t)
        begin = t[2] if t[2] >= 0 else t[4]
        c = poses.rig.world(poses.local(t[1], begin + 1))
        print('%3X at %5.1f %-8s -> %3X at %5.1f blend %2d  step %5.1f sword %5.1f   before %5.1f' % (
            action, before, kind, t[1], t[2], t[3], step(a[1], b), step(a[1], b, [WEAPON]), step(a[0], a[1])), end='')
        print('   after %5.1f' % step(poses.rig.world(poses.local(t[1], begin)), c))
    for action in range(0x140, 0x200):
        clip = poses.clip(action)
        if not clip:
            continue
        n = chain.frames(clip)
        worlds = [poses.rig.world(poses.local(action, f)) for f in range(n + 1)]
        run = 0
        for f in range(1, n + 2):
            still = f <= n and step(worlds[f - 1], worlds[f], BODY + [WEAPON]) < STILL
            if not still and run > LONGEST:
                print('%3X still in frames %d-%d of %d' % (action, f - 1 - run, f - 1, n))
            run = run + 1 if still else 0


def main(a):
    edges_only = a[:1] == ['edges']
    a = a[edges_only:]
    if len(a) < 3:
        print(__doc__)
        return 2
    with open(a[1], 'rb') as f, open(a[2], 'rb') as g:
        poses = Poses(f.read(), g.read())
    plays, edges = scenarios(a[0])
    if edges_only:
        check_edges(poses, edges)
        return 0
    for name, ticks in plays:
        if len(a) == 3 or name in a[3:]:
            play(poses, name, ticks)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
