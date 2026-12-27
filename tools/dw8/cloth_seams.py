"""Seams between moving cloth and hair and the body: what is welded in Dynasty Warriors 8 must stay together in our body.

  python -I tools/dw8/cloth_seams.py <DW8 game folder> <costume> <DW6 body .g1m> [<DW6 motion .bin>]

A pair is a vertex of a cloth or string and a vertex of the body at the same place in DW8's OWN rest pose.  Looking for
pairs in our rest pose would leave out just the seams that are open.  Measured is how far the two are apart
  - in our rest pose: at most LIMIT, or what KNOWN allows by name (dw8_outfit.py make refuses the look otherwise);
  - with a motion file, in frames of the stance, the run and attacks, without the game's cloth code, so only vertices that
    are fixed to the body.  With the same weights on both sides a pair must stay together.  Where DW8 itself gives the two
    sides different weights they part in DW8 as well; those are printed as "DW8's own".
Exit code 1 above the limit.
"""
import collections
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'anim')]
import dw8  # noqa: E402
import dw8_body  # noqa: E402
import dw8_outfit  # noqa: E402
import g1m_skel  # noqa: E402
import moving  # noqa: E402

WELDED, LIMIT = 0.05, 0.3
# costume: how far a seam may be open at rest.  In all of them DW8 weights the two sides to different joints
KNOWN = {'base:713': 0.8,                   # Sima Yi DW7: front cloth on the hip, belt a quarter on the thighs
         'base:787': 3.0,                   # Huang Gai DW7: root of the braid on the head, the skin there on the neck
         'base:712': 0.9,                   # Sima Yi DW8: hair on the head, collar partly on the neck
         'dlc:383': 0.6,                    # Gan Ning DW5: hip cloth
         'dlc:845': 1.4, 'dlc:846': 1.4,    # Zhang Jiao DW3 and DW4: edge of the hair net, the neck beside it
         'dlc:943': 0.5}                    # Da Qiao DW5: front cloth on the hip, its net had to get fewer points
ACTIONS = '0:1', '7:1:500', '140', '142', '144'

Pair = collections.namedtuple('Pair', 'anchor kind place gap same loose body')      # loose, body: [(place in joint, weight, joint)]


def source_places(body):
    """[(is it the plain body?, {vertex: place in DW8's rest pose}, skin or None)] of every draw, as dw8_outfit.parts sees them."""
    rest = g1m_skel.world(body.skeleton)
    cloth, strings = dw8_outfit.records(body)
    out = []
    for shader, number, ids in body.groups[0][1]:
        for i in ids:
            joint = None
            if shader in dw8_body.CLOTH:
                joint, points = cloth[number]
                places = {v: p for v, (p, _) in dw8_outfit.cloth_places(body, i, points).items()}
            else:
                places = {v: p[:3] for v, p in body.field(i, 0).items()}
                if number in strings:
                    joint = body.space(i)
            if joint is not None:
                places = {v: moving.out_of(rest[joint], p) for v, p in places.items()}
            out.append((joint is None, places))
    return out


def hold(rest, place, skin):
    return [(moving.into(rest[j], place), w, j) for j, w in skin]


def pairs(body, pieces, skel6, source=None):
    """Every welded pair; pieces = dw8_outfit.parts(body, ...); source: source_places of a body from another game."""
    here, source = g1m_skel.world(skel6), source or source_places(body)
    if len(source) != len(pieces):
        raise ValueError('the draws of dw8_outfit.parts')
    grid = collections.defaultdict(list)
    for (plain, places), piece in zip(source, pieces):
        if plain and len(piece) == 4:
            for v, x in piece[2].items():
                grid[tuple(math.floor(c) for c in places[v])].append((places[v], x))
    out = {}
    for (_, places), piece in zip(source, pieces):
        if len(piece) == 4:
            continue
        owner = piece[4]
        for v, x in piece[2].items():
            cell = [math.floor(c) for c in places[v]]
            near = [(math.dist(places[v], p), n, y) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                    for n, (p, y) in enumerate(grid.get((cell[0] + a, cell[1] + b, cell[2] + c), ()))]
            if not near or min(near)[0] >= WELDED:
                continue
            other = min(near)[2]
            if isinstance(owner, moving.Cloth):
                skin, place = x.get('skin'), owner.place(x)
                kind = 'net' if skin is None else 'fixed'
            else:
                skin, place = x[3], x[0]
                kind = 'string' if any(j >= dw8_outfit.BASE_JOINTS for j, _ in skin) else 'fixed'
            place = moving.out_of(here[owner.anchor], place)
            weights, body_weights = dict(skin or ()), dict(other[3])
            same = kind == 'fixed' and all(abs(weights.get(j, 0) - body_weights.get(j, 0)) < 0.01 for j in {*weights, *body_weights})
            pair = Pair(owner.anchor, kind, tuple(round(c, 1) for c in place), math.dist(place, other[0]), same,
                        hold(here, place, skin) if kind == 'fixed' else None, hold(here, other[0], other[3]))
            out[owner.anchor, kind, pair.place, tuple(sorted(weights.items())), tuple(sorted(body_weights.items()))] = pair
    return list(out.values())


def check(costume, body, pieces, skel6):
    """The widest pair at rest, or None without pairs; ValueError above the limit."""
    found = pairs(body, pieces, skel6)
    worst = max(found, key=lambda p: p.gap, default=None)
    if worst and worst.gap > KNOWN.get(costume, LIMIT):
        raise ValueError('%s: a seam is open by %.2f units at rest, at %s on joint %d' % (costume, worst.gap, worst.place, worst.anchor))
    return worst


def posed(matrix, held):
    out = [0.0] * 3
    for p, w, j in held:
        m = matrix[16 * j:16 * j + 16]
        for k in range(3):
            out[k] += w * (p[0] * m[k] + p[1] * m[4 + k] + p[2] * m[8 + k] + m[12 + k])
    return out


def in_motion(found, skel6, motion, step=6):
    """{same weights?: (widest gap, action, place at rest)} over frames of ACTIONS."""
    import cloth_frames
    import renbu_chain
    clips, out, played = renbu_chain.Set(motion), {}, 0
    for name in ACTIONS:
        number, seconds, speed = (name.split(':') + ['1', '0'])[:3]
        try:
            clip = clips.clip[clips.anim(int(number, 16))]
        except (KeyError, IndexError, ValueError):
            continue
        played += 1
        for f in range(0, int(float(seconds) * cloth_frames.RATE), step):
            t = f / cloth_frames.RATE
            m = cloth_frames.matrices(skel6, cloth_frames.local(skel6, clip, t), float(speed) * t)
            for p in found:
                if p.loose:
                    gap = math.dist(posed(m, p.loose), posed(m, p.body))
                    if gap >= out.get(p.same, (0,))[0]:
                        out[p.same] = gap, name, p.place
    if not played:
        raise ValueError('no stance, run or attack in this motion file: take that of a general (41General_Sword.bin)')
    return out


def main(a):
    if len(a) not in (3, 4):
        print(__doc__)
        return 2
    model, tex = dw8.Game(a[0]).costume(a[1])
    with open(a[2], 'rb') as f:
        skel6 = g1m_skel.parse(dw8_outfit.whole(f.read()))[0]
    body = dw8_body.Body(model)
    found = pairs(body, dw8_outfit.parts(body, skel6, dw8_outfit.colour_page(tex), None, 'all'), skel6)
    worst, bad = {}, False
    for p in found:
        if p.gap >= worst.get(p.anchor, p).gap:
            worst[p.anchor] = p
    limit = KNOWN.get(a[1], LIMIT)
    print('%s: %d welded pairs, limit at rest %.2f' % (a[1], len(found), limit))
    for joint, p in sorted(worst.items()):
        bad |= p.gap > limit
        print('  joint %d: widest at rest %.2f (%s, %s)%s' % (joint, p.gap, p.kind, p.place, '  OPEN' if p.gap > limit else ''))
    for same, (gap, name, place) in sorted(in_motion(found, skel6, a[3]).items() if len(a) == 4 else ()):
        # the gap at rest stays in a pose
        bad |= same and gap > limit
        print('  in motion, %s: widest %.2f (action %s, %s)%s' % ('same weights' if same else "DW8's own other weights", gap, name,
                                                                  place, '  OPEN' if same and gap > limit else ''))
    return int(bad)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
