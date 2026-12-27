"""Orochi X (Warriors Orochi 3 Ultimate, character 118) for officer slot 45: what is different from Orochi.

  python -I tools/wo3u/orochi_kit.py --who orochix ...

He has Orochi's squares, stance, run, jump and riding: 87 of the clips are the same in the two move files, so everything
that is not named here comes from Orochi's tables.  His own are the triangles C1 to C4, the Musou, the shot of N2 and N9,
the body and the effects.  use() puts these tables into the tools before they run.
Frames and hits: read from entries 6910 and 7233.  docs/re/import_orochi.md, "Orochi X".
"""
import orochi_body
import orochi_bullets as bullets
import orochi_chain as chain
import orochi_moves as moves

OWN, OWN_2 = 2000, 3000                                     # clips of the files 6910 and 7233
OFFICER, FOLDER, WEAPONS = 45, 'orochix', (10623, 10624, 10625, 10626)
SIZES = {8068: 862400, 8630: 873892, 8631: 873892, 6910: 1803264, 7233: 849456, 10623: 142656}

# ---- triangles
C1A, C2A, C2B, C2C, C3A, C4A, LAST = chain.C1A, chain.C2A, chain.C2B, chain.C2C, chain.C3A, chain.C4A, chain.C3C
LAND = (OWN + 91, 50, 73, None, 1)                          # the end of his leap: down to the ground and up
FIELD = [(OWN + 97, 0, 121, None, 1)]
TRIANGLE = {
    C2A: (OWN + 91, (29, 32), 33, 0x140, 0x154),            # out of the crouch into the air, the blade upwards
    C2B: ([(OWN + 92, 0, 17, None, 1), (OWN + 93, 0, 10, None, 1), LAND], ((8, 14), (19, 26)), 27, C2A, 0x155),
    C2C: ([(OWN + 94, 0, 9, None, 1), (OWN + 95, 0, 12, None, 1), LAND], ((1, 8), (11, 20)), 37, C2B, 0x157),
    # five dark domes run over the ground; the source then stands still for 50 frames, here for 8
    C3A: ([(OWN + 96, 0, 59, None, 1), (OWN + 96, 104, 144, None, 1)], (45, 54), 60, 0x141, 0x155),
    C4A: (FIELD, (45, 45), None, 0x142, 0x155),             # the pillar and the field round him
    LAST: (FIELD, (45, 45), None, C3A, 0x157),
    C1A: (OWN + 90, (39, 39), None, None, 0x15C),           # the red ray over the ground
}
RAY, DOMES, CHAIN_DOMES = 39 - 14, (45, 54), (31, 40)       # frames after the windup pose; in C3; in the strong chain
STRONG = {
    0x154: (chain.C2A_SHORT, None, 0, True, 0x154, True),
    0x155: (C2B, 0x154, 1, False, 0x155, False), 0x156: (C2B, 0x154, 0xE, True, 0x156, True),
    0x157: (C2C, 0x156, 2, False, 0x157, False), 0x158: (C2C, 0x156, 0xC, True, 0x158, True),
    0x159: (chain.C3B_CHAIN, 0x158, 4, False, 0x157, False), 0x15A: (chain.C3B_CHAIN, 0x158, 8, True, 0x158, True),
    0x15B: (LAST, 0x15A, 8, False, 0x157, False),
    0x15C: (C1A, chain.WINDUP, 1, False, 0x15C, False), 0x1A6: (C1A, chain.WINDUP, 2, False, 0x1A6, True),
    0x1A7: (C1A, chain.WINDUP, 4, False, 0x1A7, True), 0x1A8: (C1A, chain.WINDUP, 8, False, 0x1A8, True),
    0x1D4: (C2A, 0x140, 1, False, 0x155, True), 0x1D5: (C2A, 0x140, 0xE, True, 0x156, True),
    0x1D6: (C2B, 0x1D5, 2, False, 0x155, True), 0x1D7: (C2B, 0x1D5, 0xC, True, 0x156, True),
    0x1D8: (C2C, 0x1D7, 0xC, False, 0x157, True),
    0x1D9: (C3A, 0x141, 1, False, 0x155, True), 0x1DA: (C3A, 0x141, 0xE, False, 0x156, True),
    0x1DE: (C4A, 0x142, 1, False, 0x155, True), 0x1DF: (C4A, 0x142, 0xE, False, 0x156, True),
}

# ---- Musou (WO3U actions 172-174, clips 21-23 of 7233): he raises the scythe, drives it upright into the ground and holds it
# there while the button is held; then he pulls it out and turns with one great sweep.
RAISE, STAND, SWEEP = OWN_2 + 21, OWN_2 + 22, OWN_2 + 23
DRIVE, PULSE, SWAY = 16, moves.PULSE, 20                    # frames of the way down; between two hits; half a breath


def hold(first, last):
    """he stands with both hands on the scythe: frames `first` to `last` of a breath of 2 x SWAY frames"""
    out = []
    while first < last:
        end = min(last, (first // SWAY + 1) * SWAY)
        out.append((STAND, *(SWAY - abs(f % (2 * SWAY) - SWAY) for f in (first, end)), end - first, 0))
        first = end
    return out


RING = hold(0, PULSE + 4)
MUSOU = {
    moves.RAISED: ([(RAISE, 0, 28, 38, 1), (RAISE, 28, 24, 21, 1, True), (RAISE, 24, 28, 21, 1, True)], 0, moves.IDLE, None, True),
    0x1CA: ([(RAISE, 28, 44, DRIVE, 1), (RAISE, 44, 66, PULSE - DRIVE, 1), (STAND, 0, 4, 4, 0)], 0, None, None, True),
    **{s: (RING, 0, None, None, True) for s in list(moves.LONG)[1:]},
    0x194: (hold(0, 39), 0, None, None, True),
    0x1C1: (hold(39, 69), 0, None, None, True),
    0x1C2: (hold(69, 86) + [(SWEEP, 0, 13, None, 1)], 0, None, None, True),
    0x1C3: ([(SWEEP, 13, 53, None, 1)], 0, None, None, True),
    0x1C4: ([(SWEEP, 53, 74, None, 1)], 0, None, None, True),
    0x1C5: ([(SWEEP, 74, 94, None, 1)], 0, None, None, True),             # the sweep: frame 90
    0x1C6: ([(SWEEP, 94, 158, 73, 1), (0, 0, 7, None, 0)], 0x1C6, None, moves.IDLE, True),
}
HITS = {0x185: moves.circle(DRIVE + 1, DRIVE, PULSE)}

# ---- bullets
HIPS, LEFT, RIGHT = bullets.HIPS, bullets.LEFT, bullets.RIGHT
WAVE, AREA, BALL, RING_ = bullets.WAVE, bullets.AREA, bullets.BALL, bullets.RING
Row = bullets.Row
RAY_ROW, DOME, FIELD_HIT, BURST, BALL_ROW, AIR, FIELD_SHOW, PULSE_ROW, MUSOU_SHOW, END, END_SHOW, RUN = range(20, 32)
ROWS = {
    RAY_ROW: Row(0x1290, WAVE, (110, 10), (110, 10)),       # C1
    DOME: Row(0x1291, WAVE, (133, 15), (133, 15)),          # C3, five times
    FIELD_HIT: Row(0x1292, AREA, (187, 13), (187, 13)),     # C4; the source has one area for 89 frames, which hits once
    BURST: Row(0x116D, AREA, (187, 7), (187, 7)),           # N2
    BALL_ROW: Row(0x1309, BALL, (204, 10), (204, 10)),      # N9
    AIR: Row(0x1169, RING_, (201, 10), (201, 10)),          # triangle in the air, as Orochi's
    PULSE_ROW: Row(0x1293, AREA, (187, 13), (187, 13)),     # Musou: the area of his special attack
    END: Row((6729, 0x540), RING_, (201, 10), (201, 10)),   # the sweep at the end of the Musou
    RUN: Row(0x1184, RING_, (201, 10), (201, 10)),          # triangle in a run, as Orochi's
}
CIRCLES = bullets.CIRCLES
FIELDS, HELDS, FIVE = (0x1DE, 0x1DF, 0x15B), chain.HELD, (0x1D9, 0x1DA)
BULLETS = {
    'ROWS': ROWS, 'PICTURES': {FIELD_SHOW: 60, MUSOU_SHOW: 46, END_SHOW: 45},
    # the slots of tools/woz/orochi_effects.py
    'REAL': {RAY_ROW: 99, DOME: 105, FIELD_HIT: 0, BURST: 112, BALL_ROW: 151, AIR: 144, FIELD_SHOW: 107, PULSE_ROW: 0,
             MUSOU_SHOW: 102, END: 230, END_SHOW: 107, RUN: 230},
    'LIFE': {FIELD_HIT: 12, PULSE_ROW: 15, DOME: 34},
    'SHOTS': {
        0x141: (BURST, RIGHT, 22, 22, 0), 0x148: (BALL_ROW, HIPS, 31, 31, 0),
        **{s: (RAY_ROW, LEFT, RAY, RAY, 0) for s in HELDS}, **{s: (DOME, RIGHT, *DOMES, 2) for s in FIVE},
        **{s: (DOME, RIGHT, *CHAIN_DOMES, 2) for s in (0x159, 0x15A)}, **{s: (FIELD_HIT, HIPS, 45, 75, 10) for s in FIELDS},
    },
    'RINGS': {**dict.fromkeys((0x15E, 0x161), RUN), 0x167: AIR, **dict.fromkeys(CIRCLES, PULSE_ROW), 0x1C5: END},
    'SHOWS': {**dict.fromkeys(CIRCLES, MUSOU_SHOW), **dict.fromkeys(FIELDS, FIELD_SHOW), 0x1C5: END_SHOW},
    'POWER': {**dict.fromkeys(FIELDS, 25), **dict.fromkeys((*FIVE, 0x159, 0x15A), 20)},
}

CHAIN = {
    'OTHERS': (6910, 7233), 'TRIANGLE': TRIANGLE, 'STRONG': STRONG, 'C2A_FROM': 10, 'C1A_FROM': 14, 'WAVES': {},
    'CHAINED': (C3A, C2C, 12, 14),
    # he climbs 225 units above his stance in the source, out of reach of everybody on the ground
    'HOP': {C2A: 0.6, C2B: 0.6, C2C: 0.6}, 'HOP_FROM': 129.0, 'SETTLE': {C2B: 36, C2C: 38},
}


def use():
    for module, values in ((chain, CHAIN), (bullets, BULLETS), (orochi_body, BODY)):
        for name, value in values.items():
            if not hasattr(module, name):
                raise AttributeError(name)
            setattr(module, name, value)
    moves.MOVES.update(MUSOU)
    moves.HITS.update(HITS)
    moves.WINDUP_POSE = OWN + 91, 10


BODY = {'BODY': 8068, 'TEXTURE': 8630, 'TAIL': 1, 'LOOSE': True}
