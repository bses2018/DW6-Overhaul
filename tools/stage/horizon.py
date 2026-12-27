"""Mountains on the horizon (stageNNfar.sdf / stageNNfar.g1t) for the maps made from the PS2 disc.

15 of the 23 regular maps have a coarse ground of their own far outside the map; the added ones had none. On the Empires
disc Tong Gate has the one of map 11 and Ru Xu Kou the one of map 5 (heights byte for byte), so those two come from the
player's own PC game. He Bei has its own there (tools/ps3/stage_ground.py), Jiang Dong and Jie Ting have none.
docs/re/ps2_maps.md "Horizon". Standard library only.
"""
import os
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdf  # noqa: E402

LIKE = {26: 11, 27: 5}          # our file number -> regular map with the same mountains
LIFT = {25: 4000.0, 26: 4000.0, 27: 0.0}    # the ground of the PS2 disc lies this much higher than Empires'
RESTART = 0xFFFFFFFF


def lift(s, by):
    """Raises the terrain; heights stay within the 12 bits the game's own files use."""
    if not by:
        return
    ys = [h * s.L['hscale'] + by for h in s.heights]
    scale = struct.unpack('<f', struct.pack('<f', max(ys) / 4095))[0]
    s.L['hscale'] = scale
    s.L.pop('_raw_hscale', None)
    s.heights = [min(4095, max(0, int(y / scale + 0.5))) for y in ys]


def stitched(ix):
    """A strip with restart marks as one strip without them (repeated points draw nothing)."""
    out, run = [], []
    for v in ix + [RESTART]:
        if v != RESTART:
            run.append(v)
            continue
        if len(run) > 2:
            if out:
                out += [out[-1], run[0]]
                if len(out) & 1:
                    out.append(run[0])
            out += run
        run = []
    return out


def checked(s, name):
    data = sdf.write(s)
    b = sdf.parse(data)
    top = b.pv * b.pv + 8 * b.pv                # the skirt has two points for every border point
    if any(v >= top for _, _, ix in b.lists for v in ix) or max(b.heights) > 4095:
        raise ValueError('%s: bad terrain' % name)
    return data


def from_pc(nn, ground):
    """-> (sdf, g1t) of map nn from the regular map's files in <ground>, or None"""
    if nn not in LIKE:
        return None
    s = sdf.load(os.path.join(ground, 'stage%02dfar.sdf' % LIKE[nn]))
    lift(s, LIFT[nn])
    with open(os.path.join(ground, 'stage%02dfar.g1t' % LIKE[nn]), 'rb') as f:
        return checked(s, 'stage%02dfar' % nn), f.read()


def from_empires(nn, s, g1t):
    """s: Empires' far terrain in PC order, its strips still with restart marks."""
    s.lists = [(pad, flag, stitched(ix) if RESTART in ix else ix) for pad, flag, ix in s.lists]
    lift(s, LIFT[nn])
    return checked(s, 'stage%02dfar' % nn), g1t
