"""Kiyomori Taira (Warriors Orochi 3 Ultimate, character 116) for officer slot 47.  Command: tools/newchars/kit.py.

Body, moves, waves and beads come from that game alone; the true effects of his waves from Musou Orochi Z
(tools/woz/orochi_effects.py).  docs/re/new_characters.md 14 has the reasons for the numbers.
Clip 200 + n is clip n of the second part (Musou, dash, air).
"""
from types import SimpleNamespace

from bullets import AREA, BALL, BLAST, Own, Row
from fullset import FALL, FAST, FIT, IDLE, LEAD_IN, LEVEL, RUN, ENDS, Walk, sway, TRACK, Act, Move
from moveset import RIGHT_HAND, Clip, Link, Slot, Swing, Wave

MOVES, MOVES_2, SKELETON = 6908, 7231, 8062             # LINKFILE_000 of Warriors Orochi 3 Ultimate
HOST, HOST_BODY = '01Teni', 'P01_Teni.g1m'              # Dian Wei: a big man, limbs of nearly the same length
HOST_OFFICER = 1
WEAPONS = (10615, 10616, 10617, 10618)
# '' = outfits 1 and 2: gold with a white beard, a dead grey; then the bodies with their colours
BODIES = {'': (8062, (8622, 8623)), 'dw7': (8063, (8624,)), 'dw8': (8064, (8625,))}
SIZES = {6908: 2309248, 7231: 947008, 8062: 885432, 8063: 906168, 8064: 1036248, 8622: 873892, 8625: 873892}
TWO = False
WEAPON_NAMES = 'Malevolence', 'Subterfuge', 'Iniquity', 'Tyranny'
WEAPON_FLAGS = 0
BOX = (-10.0, -25.0, -50.0, 160.0, 50.0, 100.0)         # the string as a long loop, held at its one end
# The string of beads moves by itself.  {clip of the body: clip of the string}; all others: 0, the long loop
BEADS = {5: 1, 81: 2, 87: 3, 88: 4, 89: 5, 90: 6, 93: 7, 96: 8, 97: 9, 98: 9, 99: 9, 102: 2, 105: 9, 106: 9, 107: 9, 108: 10,
         109: 11, 110: 11, 112: 2, 202: 201, 203: 202, 204: 203, 205: 204, 206: 205, 209: 206, 217: 207, 222: 208, 223: 209,
         224: 210}

C2, C3, C3_MORE, C3_LAST, C3_END, C4, C5, C6 = range(0x1DF, 0x1E7)
DASH_END = 0x1C5
# his own bullet rows
SOUL, SLOW_SOUL, STORM, RING, SLAM, BURST, SPIN, CIRCLE, SEAL = range(20, 29)
SOUL_SLOT, SLAM_SLOT, SEAL_SLOT, CIRCLE_SLOT = 51, 52, 101, 231      # docs/re/guest_bullets.md; the last one is Orochi's

CLIPS = {
    # Square chain N1-N5, then the first blow of C2.  The source plays N5 three times
    0x140: Clip([(75, 0, None)], 25, [Swing(11, 23)], 'idle', 6, 0x140),
    0x141: Clip([(76, 0, None)], 39, [Swing(20, 31)], 0x140, 6, 0x141),
    0x142: Clip([(77, 0, None)], 25, [Swing(11, 22)], 0x141, 6, 0x142),
    0x143: Clip([(78, 0, None)], 28, [Swing(14, 27)], 0x142, 6, 0x143),
    0x144: Clip([(80, 0, None)], 31, [Swing(17, 29)], 0x143, 6, 0x144),
    0x145: Clip([(100, 0, None)], 33, [Swing(20, 31)], 0x144, 6, 0x145),
    # N2 and N3 again, then the end of the source's chain: the beads come down on the ground
    0x146: Clip([(76, 0, None)], 39, [Swing(20, 31)], 0x145, 6, 0x146),
    0x147: Clip([(77, 0, None)], 25, [Swing(11, 22)], 0x146, 6, 0x147),
    0x148: Clip([(81, 0, None)], 56, [Wave(28, RING), Swing(20, 32)], 0x147, 6, 0x149),
    # the endless pair of the highest rank: N4, then N5 with the blow of C2, and N2 again
    0x151: Clip([(78, 0, None)], 28, [Swing(14, 27)], 0x147, 6, 0x143),
    0x14C: Clip([(80, 0, 31), (100, 0, None)], 63, [Swing(17, 29), Swing(51, 62)], 0x151, 6, 0x144),
    0x14D: Clip([(76, 0, None)], 39, [Swing(20, 31)], 0x14C, 6, 0x145),
    # triangle after a square hit
    C2: Clip([(101, 0, None)], 46, [Swing(20, 32)], 0x140, 6, 0x149),
    # C3: the second blow only for a second press, the others come by themselves
    C3: Clip([(103, 0, 32)], 28, [Swing(12, 26)], 0x141, 6, 0x144, True),
    C3_MORE: Clip([(104, 0, 42)], 37, [Swing(16, 32)], C3, 6, 0x144, True),
    C3_LAST: Clip([(105, 0, None)], 50, [Swing(18, 45), Wave(47, SPIN)], C3_MORE, 6, 0x144, True),
    C3_END: Clip([(106, 0, None), (107, 0, None)], 60, [Wave(33, RING)], C3_LAST, 6, 0x149),
    C4: Clip([(102, 0, None)], 62, [Wave(37, RING)], 0x142, 6, 0x149),
    C5: Clip([(79, 0, None)], 56, [Wave(29, SLAM), Swing(4, 28)], 0x143, 6, 0x149),
    C6: Clip([(97, 20, None)], 62, [Wave(39, SOUL, RIGHT_HAND)], 0x144, 6, 0x15B),
    # triangle alone: C2, the second and the last wave of C1, C4; held: the first wave of C1
    0x154: Clip([(101, 4, None)], 42, [Swing(16, 28)], 'windup', 8, 0x154),
    0x155: Clip([(98, 14, None)], 48, [Wave(25, SLOW_SOUL, RIGHT_HAND)], 0x154, 8, 0x155),
    0x157: Clip([(102, 10, None)], 52, [Wave(27, RING)], 0x155, 10, 0x157),
    0x159: Clip([(103, 0, 25), (105, 0, None)], 78, [Swing(12, 24), Swing(44, 74)], 0x157, 10, 0x159),
    0x15B: Clip([(110, 34, None), (111, 0, None), (112, 0, None)], 70, [Wave(28, STORM, RIGHT_HAND)], 0x159, 12, 0x15B),
    0x15C: Clip([(97, 24, None)], 60, [Wave(35, SOUL, RIGHT_HAND)], 'windup', 10, 0x15B),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
# stock records of Dian Wei: a blow; one that throws up, down, far away; the wave of his last strong attack
PLAIN, UP, DOWN, AWAY, WAVE = 0x141, 0x154, 0x155, 0x159, 0x15B
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1E, 0x145),
    0x146: Slot(0x146, 0x145, 0x1C, 0x146), 0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x14, 0x149, power=0x28),
    0x151: Slot(0x151, 0x147, 0x18, 0x148), 0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x19),
    0x14D: Slot(0x14D, None, 0x38, 0x14D),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32),
    C3: Slot(C3, 0x141, 0xF, PLAIN, True, C3_LAST, power=0x19), C3_MORE: Slot(C3_MORE, C3, 0xE, PLAIN, True, C3_LAST, power=0x19),
    C3_LAST: Slot(C3_LAST, None, 0xF, PLAIN, False, C3_END, power=0x19), C3_END: Slot(C3_END, None, 0xF, AWAY, power=0x32),
    C4: Slot(C4, 0x142, 0xF, DOWN, power=0x37), C5: Slot(C5, 0x143, 0xF, UP, power=0x32), C6: Slot(C6, 0x144, 0xF, WAVE, power=0x3C),
    0x154: Slot(0x154, None, 0, UP, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, WAVE, square=False, power=0x2D), 0x156: Slot(0x155, 0x154, 0xE, WAVE, True, power=0x2D),
    0x157: Slot(0x157, 0x156, 2, DOWN, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, DOWN, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, AWAY, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, WAVE, square=False, power=0x46),
    0x15C: Slot(0x15C, 0x153, 1, WAVE, square=False, power=0x37), 0x1A6: Slot(0x15C, 0x153, 2, WAVE, square=False, power=0x3C),
    0x1A7: Slot(0x15C, 0x153, 4, WAVE, square=False, power=0x41), 0x1A8: Slot(0x15C, 0x153, 8, WAVE, square=False, power=0x46),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=6, settle=24, late=8, strong_action=0x159, stride=4.0,
    swing_cue=2, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C3_LAST, C3_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C1, 0x1C2, 0x1C3, 0x1C4, 0x1C5, 0x1C6, 0x1C7, 0x1C8),    # Dian Wei's end of the Musou and of the held attack
    waves=True, stiff=True)

# number: (row of the source, kind, stock row with the picture and its scale and the slot of the own effect, second choice)
BULLETS = {
    SOUL: Row(0x122A, BALL, (170, 30, SOUL_SLOT), (204, 30)),                                   # C1, first wave
    SLOW_SOUL: Row(0x122B, BALL, (170, 30, SOUL_SLOT), (204, 30)),                              # C1, second wave
    STORM: Own(BALL, (170, 30, SOUL_SLOT), (204, 30), 70, 70, 130, 130, 0, 12),                 # as 1230, one blow
    RING: Row(0x12AD, BLAST, (122, 14, SLAM_SLOT), (201, 24)),                                  # end of C2, of C3, of the chain
    SLAM: Own(AREA, (122, 14, SLAM_SLOT), (201, 24), 24, 50, 200, 150, 1),                      # 12F1
    BURST: Own(AREA, (122, 14, SLAM_SLOT), (201, 24), 24, 50, 220, 200, 1),                     # 12BA, 12F1: dash, air
    SPIN: Own(AREA, (122, 12), (71, 8), 12, 20, 250, 200),                                      # 128B: the beads around him
    CIRCLE: Own(AREA, (122, 12, CIRCLE_SLOT), (71, 8), 27, 25, 280, 220),                       # the same in the Musou
    SEAL: Own(BLAST, (68, 26, SEAL_SLOT), (74, 30), 50, 90, 150, 250, 1, 0, 10),                # 53B: end of the Musou
}

# ---- everything beside the attacks above
SWEEP = [(80, 6, 34, None, 0)]
# The Musou goes forward with the beads far around him: the two steps of the dash in turn
LEAD, A, B = [(201, 0, 32, 20, 1), (202, 0, 3, None, 1), (203, 0, 20, None, 1)], (204, 0, 30, None, 1), (205, 0, 30, None, 1)
HALF = 30
MOVESET = {
    0x15D: Move([(82, 0, 90, None, .45)], 0x15D, None, IDLE, False),
    0x15E: Move([*LEAD, A, B], 0x15E, None, None, False),
    DASH_END: Move([(206, 0, 115, None, 1)], 0x15E, (0x15E, -1), IDLE, False),
    0x163: Move([(84, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(83, 0, 40, None, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(85, 0, 11, None, 0)], 0x164, None, IDLE),
    0x166: Move([(220, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(219, 0, 26, None, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(221, 0, 54, 72, .6)], 0x167, (0x166, 0), IDLE, False),
    0x76: Move([(56, 0, 85, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(75, 0, 46, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(75, 0, 46, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(101, 0, 82, 106, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where Dian Wei's does
    0x17D: Move([(75, 0, 16, 30, 1), (75, 16, 50, 49, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(100, 0, 26, 26, 1), (100, 26, 40, 22, 1), (102, 6, 37, 39, 1), (102, 37, 106, 72, 1)], 0x17E, (0x17D, 31), IDLE,
                way=TRACK),
    0x17F: Move([(76, 0, 25, 42, 1), (76, 25, 60, 57, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(105, 0, 48, 40, 1), (106, 0, 34, 34, 1), (107, 0, 54, 59, 1)], 0x180, (0x17F, 42), IDLE, way=TRACK),
    0x192: Move([(78, 0, 21, 50, 1), (78, 21, 60, 50, 1)], 0x192, (0x1A0, 0), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(0, 0, 20, None, 0), (209, 0, 43, 60, 0), (216, 0, 50, None, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(210, 27, 32, 60), 0x3D, None, None, loop=True),
    # he walks in, lets the beads fly around him, shows his hands and folds them
    0x3C: Move([Walk(40), (101, 0, 82, None, 0), (62, 0, 130, None, 0), (209, 0, 43, 55, 0), (210, 0, 32, 40, 0), *sway(210, 27, 32, 60)],
               0x3C, None, 0x3D, way=ENDS),
    # The long Musou: 185-18E and 191 are a ring, each to its cut; when the button or the gauge ends, the cut leads into 194.
    # From the second round on 185 begins where its half A begins
    0x185: Move([*LEAD, A, B, (204, 0, 20, None, 1)], 0x15E, IDLE, IDLE),
    0x186: Move([A, (205, 0, 20, None, 1)], 0x15E, None, IDLE),
    0x187: Move([B, (204, 0, 20, None, 1)], 0x15E, None, IDLE),
    # the end as in the source: the beads fly out wide while he prays, then the seal
    0x194: Move([(222, 38, 58, None, 1)], 0x15C, (0x186, 30)),
    0x1C0: Move([(222, 58, 165, None, 1)], 0x1C0, None, IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(8, 40)], cut=56, power=30),
    0x15E: Act(next=DASH_END, hits=[Wave(44, SPIN), Wave(74, SPIN)], cut=-1, power=0x1E),
    0x161: Act(0x15E, DASH_END, [Wave(44, SPIN), Wave(74, SPIN)], cut=-1, power=0x28),
    DASH_END: Act(hits=[Wave(24, BURST)], cut=84, power=0x3C, base=0x15E, next=0, blend=0),
    0x179: Act(0x1A1), 0x162: Act(hits=[Swing(8, 20)]),
    0x165: Act(next=0x166), 0x166: Act(0x166), 0x167: Act(hits=[Wave(2, BURST)], cut=56, power=40),
    0x17B: Act(hits=[Swing(26, 42)], cut=84), 0x17C: Act(0x17B, hits=[Swing(26, 42)], cut=84),
    0x181: Act(hits=[Swing(16, 24)], start=8, cut=38), 0x182: Act(hits=[Swing(7, 17)], cut=28),
    0x183: Act(hits=[Swing(7, 17)], cut=28), 0x184: Act(hits=[Swing(26, 48)], start=8),   # a wave of a rider is always that of the horse
    0x198: Act(0x198, hits=[Swing(15, 25)], start=8, cut=35), 0x199: Act(0x199, hits=[Swing(7, 17)], cut=28),
    0x19A: Act(0x184, hits=[Swing(26, 48)], start=8, blend=8),
}
START = 43                                          # of half A in 185
ACTS.update({
    0x185: Act(0x185, hits=[Wave(START, CIRCLE), Wave(START + HALF, CIRCLE)], start=START, cut=START + 2 * HALF, power=(25, 30)),
    **{s: Act(0x186 + (s & 1), hits=[Wave(1, CIRCLE)], cut=HALF, power=30) for s in range(0x186, 0x18F)},
    0x191: Act(0x187, 0x185, [Wave(1, CIRCLE)], cut=HALF, power=30, base=0x18A, parent=0x18E),
    0x194: Act(next=0x1C0, hits=[Wave(1, CIRCLE)], power=30, blend=8),
    0x1C0: Act(hits=[Wave(2, SEAL)], next=0, power=70, blend=0),
})
ON_HORSE = {
    0x44: [(26, 0, 116, 120, 0)],
    0x181: [(94, 0, 0, LEAD_IN, 0), (94, 0, 12, None, 0), (95, 9, 52, None, 0)], 0x182: [(95, 0, 52, None, 0)],
    0x183: [(95, 0, 52, None, 0)],
    0x184: [(114, 0, 0, LEAD_IN, 0), (114, 0, 80, None, 0)],
    0x198: [(95, 0, 0, LEAD_IN, 0), (95, 0, 52, None, 0)], 0x199: [(95, 0, 52, None, 0)],
}
Z = (0, 0, 1)
FULL = SimpleNamespace(
    windup=(101, 4), loops={RUN: (5, 44, Z), FAST: (217, 24, Z)}, hurt=range(47, 53), block=58, flip=(59, 60), press=(62, 40),
    reaction=0x162, coarse=1.0, soles=True, near=20, to_stance=(0x169,), run_swing=(SWEEP, 4, 26), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    after={0x182: (0x181, 38), 0x183: (0x182, 28), 0x199: (0x198, 35)}, cleared=())
