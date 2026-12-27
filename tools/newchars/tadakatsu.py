"""Tadakatsu Honda (Warriors Orochi 3 Ultimate, character 81) for officer slot 49.  Command: tools/newchars/kit.py.

Body, moves, waves and spears come from that game alone; the true effects of his waves from Musou Orochi Z
(tools/woz/orochi_effects.py).  docs/re/new_characters.md 15 has the reasons for the numbers.
Clip 200 + n is clip n of the second part (Musou, dash, air).
"""
from types import SimpleNamespace

from bullets import AREA, BLAST, Own
from fullset import FALL, FAST, FIT, IDLE, LEAD_IN, LEVEL, RUN, ENDS, Walk, sway, SCALE, TRACK, Act, Move
from moveset import Clip, Link, Slot, Swing, Wave

MOVES, MOVES_2, SKELETON = 6873, 7196, 7992             # LINKFILE_000 of Warriors Orochi 3 Ultimate
HOST, HOST_BODY = '16Ryofu', 'P16_Ryofu.g1m'            # Lu Bu: a tall man with a pole weapon, limbs of the same length
HOST_OFFICER = 16
WEAPONS = (10475, 10476, 10477, 10478)
# '' = outfits 1 and 2: dark blue and red; then the bodies with their colours: silver, gold
BODIES = {'': (7992, (8496, 8497)), 'dw7': (7991, (8494,)), 'dw8': (7990, (8495,))}
SIZES = {6873: 2253632, 7196: 883808, 7990: 859016, 7991: 858128, 7992: 839816, 8494: 873892, 8496: 873892}
TWO, GRIP = False, None
WEAPON_NAMES = 'Great Spear', 'Tiger Slayer', 'War Trident', 'Tonbo-giri'
WEAPON_FLAGS = 0
BOX = (-60.0, -17.0, -18.0, 365.0, 34.0, 36.0)

C2, C3, C3_END, C4, C4_END, C5, C6 = range(0x1DF, 0x1E6)
# more presses of triangle: the rest of the source's C4, three more sweeps, the twirl and the blow to the ground; the rest of its C2
C4_3, C4_4, C4_5, C4_SPIN, C4_LAST, C2_2, C2_3 = range(0x1E6, 0x1ED)
MUSOU_END, DASH_END = 0x1C1, 0x1C5
# his own bullet rows
GUST, SLAM, QUAKE, CHARGE, STAMP = range(20, 25)
GUST_SLOT, SLAM_SLOT = 122, 106                         # docs/re/guest_bullets.md

CLIPS = {
    # square chain N1-N5
    0x140: Clip([(67, 0, None)], 26, [Swing(11, 19)], 'idle', 6, 0x140),
    0x141: Clip([(68, 0, None)], 21, [Swing(9, 19)], 0x140, 8, 0x141),
    0x142: Clip([(69, 0, None)], 21, [Swing(9, 19)], 0x141, 8, 0x142),
    0x143: Clip([(70, 0, None), (72, 0, None)], 33, [Swing(17, 28)], 0x142, 8, 0x143),
    0x144: Clip([(73, 0, None)], 22, [Swing(5, 15)], 0x143, 6, 0x144),
    # N4 and N5 again as in the source, then the two sweeps of C4 and the last blow of its chain
    0x145: Clip([(72, 0, None)], 21, [Swing(6, 16)], 0x144, 6, 0x145),
    0x146: Clip([(73, 0, None)], 22, [Swing(5, 15)], 0x145, 6, 0x146),
    0x147: Clip([(105, 0, None)], 36, [Swing(19, 27)], 0x146, 8, 0x147),
    0x148: Clip([(74, 0, None)], 42, [Swing(19, 28)], 0x147, 8, 0x148),
    # the endless pair of the highest rank
    0x151: Clip([(106, 0, None)], 30, [Swing(13, 22)], 0x148, 8, 0x143),
    0x14C: Clip([(105, 0, 36), (106, 0, None)], 66, [Swing(19, 27), Swing(49, 58)], 0x151, 8, 0x147),
    0x14D: Clip([(72, 0, 21), (73, 0, None)], 43, [Swing(6, 16), Swing(26, 36)], 0x14C, 8, 0x144),
    # triangle after a square hit
    C2: Clip([(96, 0, None)], 38, [Swing(22, 29)], 0x140, 6, 0x154),
    # C3 and C4 go on by themselves: to the leap, to the wide sweep
    C3: Clip([(100, 0, 36), (101, 0, 46)], 82, [Swing(22, 31), Swing(58, 67)], 0x141, 6, 0x144, True),
    C3_END: Clip([(102, 0, None)], 80, [Wave(60, SLAM)], C3, 6, 0x15B),
    C4: Clip([(103, 0, 38)], 38, [Wave(26, SLAM)], 0x142, 6, 0x144, True),
    C4_END: Clip([(104, 0, None), (105, 0, None)], 52, [Swing(32, 40)], C4, 4, 0x157),
    C5: Clip([(110, 0, None)], 58, [Wave(37, GUST)], 0x143, 6, 0x15B),
    C6: Clip([(97, 0, None)], 70, [Wave(48, SLAM)], 0x144, 6, 0x15B),
    C4_3: Clip([(106, 0, None)], 30, [Swing(13, 22)], C4_END, 5, 0x143),
    C4_4: Clip([(105, 0, None)], 36, [Swing(19, 27)], C4_3, 5, 0x147),
    C4_5: Clip([(106, 0, None)], 30, [Swing(13, 22)], C4_4, 5, 0x143),
    C4_SPIN: Clip([(107, 0, None), (108, 0, None), (108, 0, None)], 66, [Swing(28, 46), Swing(47, 65)], C4_5, 6, 0x15B, True),
    C4_LAST: Clip([(108, 0, None), (109, 0, None), (111, 0, None)], 74, [Swing(1, 29), Wave(47, SLAM)], C4_SPIN, 4, 0x15B),
    C2_2: Clip([(97, 0, None)], 54, [Wave(48, SLAM)], C2, 6, 0x15B),
    C2_3: Clip([(98, 0, None), (99, 0, None)], 76, [Swing(34, 42), Wave(55, GUST)], C2_2, 6, 0x155),
    # triangle alone: C2, its two last blows, C5, the thrust of C1, the spin over his head; held: C1
    0x154: Clip([(96, 4, None)], 34, [Swing(18, 25)], 'windup', 8, 0x154),
    0x155: Clip([(98, 14, None), (99, 0, None)], 62, [Swing(20, 28), Wave(41, GUST)], 0x154, 8, 0x155),
    0x157: Clip([(110, 8, None)], 50, [Wave(29, GUST)], 0x155, 10, 0x157),
    0x159: Clip([(93, 44, None)], 44, [Swing(16, 25)], 0x157, 10, 0x159),
    0x15B: Clip([(107, 0, None), (108, 0, None), (108, 0, None), (109, 0, None), (111, 0, None)], 120,
                [Swing(28, 76), Wave(93, SLAM)], 0x159, 10, 0x15B),
    0x15C: Clip([(93, 38, None)], 52, [Swing(22, 31), Wave(30, SLAM)], 'windup', 10, 0x15B),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x146, 0x12, 20, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
# stock records of Lu Bu: a blow, the last ones of the chain; one that throws up, away; one with a wave
PLAIN, HARD, UP, AWAY, WAVE = 0x141, 0x148, 0x154, 0x158, 0x15B
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1E, 0x145),
    0x146: Slot(0x146, 0x145, 0x1E, 0x146), 0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x1C, HARD, power=0x23),
    0x151: Slot(0x151, 0x148, 0x18, HARD), 0x14C: Slot(0x14C, 0x151, 0x3F, HARD, power=0x19),
    0x14D: Slot(0x14D, None, 0x38, HARD, power=0x19),
    C2: Slot(C2, 0x140, 0xF, UP, True, power=0x32),
    C2_2: Slot(C2_2, C2, 0xF, WAVE, True, power=0x32), C2_3: Slot(C2_3, C2_2, 0xF, 0x155, power=0x37),
    C3: Slot(C3, 0x141, 0xF, 0x145, False, C3_END, power=0x1E),
    C3_END: Slot(C3_END, None, 0xF, WAVE, power=0x32),
    C4: Slot(C4, 0x142, 0xF, WAVE, False, C4_END, power=0x1E), C4_END: Slot(C4_END, None, 0xF, 0x145, True, power=0x28),
    # the enemies stay in reach until the last blow: only that one throws them away
    C4_3: Slot(C4_3, C4_END, 0xF, 0x145, True, power=0x23), C4_4: Slot(C4_4, C4_3, 0xF, 0x145, True, power=0x23),
    C4_5: Slot(C4_5, C4_4, 0xF, 0x145, True, power=0x23),
    C4_SPIN: Slot(C4_SPIN, C4_5, 0xF, 0x145, False, C4_LAST, power=0x19), C4_LAST: Slot(C4_LAST, None, 0xF, WAVE, power=0x3C),
    C5: Slot(C5, 0x143, 0xF, WAVE, power=0x37), C6: Slot(C6, 0x144, 0xF, WAVE, power=0x3C),
    0x154: Slot(0x154, None, 0, UP, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x23), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x23),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, AWAY, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, WAVE, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, WAVE, square=False, power=0x28), 0x1A6: Slot(0x15C, 0x153, 2, WAVE, square=False, power=0x2D),
    0x1A7: Slot(0x15C, 0x153, 4, WAVE, square=False, power=0x32), 0x1A8: Slot(0x15C, 0x153, 8, WAVE, square=False, power=0x37),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=7, blend=6, settle=24, late=8, strong_action=0x159, stride=4.0,
    swing_cue=1, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_END, C4_END, *range(C4_3, C2_3 + 1)},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, way={C3: 0.5},
    cleared=(0x15F, 0x1C2, 0x1C3, 0x1C4, 0x1C6),        # Lu Bu's second blow of the dash, his end of the Musou
    waves=True, stiff=True)

# number: (kind, stock row with the picture and its scale and the slot of the own effect, second choice, ...).  The attacks of
# the source have no rows of their own for these: a common one, whose numbers do not say how far it goes
BULLETS = {
    GUST: Own(BLAST, (122, 14, GUST_SLOT), (71, 8), 16, 45, 80, 160, 0, 0, 14),                 # the air that his spear pushes
    SLAM: Own(BLAST, (122, 14, SLAM_SLOT), (201, 24), 18, 50, 90, 160, 0, 0, 14),               # the spear hits the ground
    QUAKE: Own(BLAST, (122, 14, SLAM_SLOT), (201, 24), 40, 90, 150, 250, 1, 0, 11),             # the same at the end of the Musou
    CHARGE: Own(AREA, (122, 14, GUST_SLOT), (71, 8), 14, 30, 190, 180),                         # in front of his run
    STAMP: Own(AREA, (122, 14, SLAM_SLOT), (201, 24), 20, 50, 220, 200, 1),                     # from the air
}

# ---- everything beside the attacks above
SWEEP = [(75, 9, 46, None, 0)]
ROUND = (108, 0, 19, 21, 0)                             # over his head, while the other officer hangs in the air
# The Musou is a ring of two wide swings, 204 and 205, that go on into each other
LEAD, A, B, OUT = [(201, 0, 31, 20, 1), (203, 0, 11, None, 1)], (204, 0, 22, None, 1.4), (205, 0, 24, None, 1), (204, 0, 18, None, 1.4)
WHOLE, START = 46, 31 + 46                               # frames of one round; where the second one begins in 185
MOVESET = {
    0x15D: Move([(75, 0, 64, 62, 1)], 0x15D, None, IDLE, way=SCALE),
    # a run with the spear in front of him, then a wide swing
    0x15E: Move([(221, 0, 28, 16, 1), (222, 0, 29, None, 1), (222, 0, 29, None, 1)], 0x15E, None, None, way=FIT),
    DASH_END: Move([(223, 0, 115, None, 1)], 0x15F, (0x15E, -1), IDLE),
    0x163: Move([(77, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(76, 0, 22, 26, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(78, 0, 6, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(219, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(218, 0, 12, 18, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(220, 0, 48, 60, 1)], 0x167, (0x166, 0), IDLE, False),
    0x76: Move([(56, 0, 85, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(67, 0, 45, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(68, 0, 42, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(96, 6, 67, 79, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where Lu Bu's does
    0x17D: Move([(67, 0, 20, 21, 1), (67, 20, 45, 38, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(96, 0, 23, 61, 1), (96, 23, 29, 10, 1), (96, 29, 67, 47, 1)], 0x17E, (0x17D, 19), IDLE, way=TRACK),
    0x17F: Move([(68, 0, 10, 30, 1), (68, 10, 19, 10, 1), (68, 19, 42, 44, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(107, 0, 28, 34, 0), ROUND, ROUND], 0x180, (0x17F, 40), None, way=TRACK),
    0x1C7: Move([ROUND, ROUND], 0x1C7, (0x180, -1), None, way=TRACK),
    0x1C8: Move([ROUND, ROUND], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(109, 0, 12, 6, 1), (111, 14, 20, 6, 1), (111, 20, 67, 50, 1)], 0x1C9, (0x1C8, -1), IDLE, way=TRACK),
    # the clash is won: N1, a sweep, then the leap of the Musou's end
    0x192: Move([(67, 0, 12, 29, 1), (67, 12, 26, 15, 1), (105, 0, 20, 66, 1), (105, 20, 30, 16, 1), (207, 88, 158, 123, 1)],
                0x192, (0x1A0, 0), None, False, way=TRACK),
    0x1C0: Move([(207, 158, 166, 8, 1), (207, 166, 176, 10, 1), (208, 0, 59, 52, 1)], 0x1C0, (0x192, -1), IDLE, False, way=TRACK),
    # before the stage, victory
    0x3B: Move([(209, 0, 32, None, 0), (210, 0, 33, None, 0), (0, 0, 50, None, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(210, 0, 8, 60), 0x3D, None, None, loop=True),
    # he walks in, turns the spear over his head, takes his stance and stands the spear on the ground beside him
    0x3C: Move([Walk(95), (107, 0, 28, 34, 0), (108, 0, 19, 24, 0), (109, 0, 12, 14, 0), (62, 0, 60, None, 0), (209, 0, 32, 40, 0), *sway(210, 0, 8, 30)],
               0x3C, None, 0x3D, way=ENDS),
    # The long Musou: 185-18D and 191 are a ring, each to its cut; when the button or the gauge ends, the cut leads into 194.
    # From the second round on 185 begins in its second round
    0x185: Move([*LEAD, A, B, A, B, OUT], 0x15E, IDLE, IDLE),
    0x186: Move([A, B, OUT], 0x15E, (0x185, START + WHOLE), IDLE),
    # the end: he turns the spear once, crouches, leaps and drives it into the ground
    0x194: Move([(207, 86, 138, 44, 1)], 0x194),
    MUSOU_END: Move([(207, 138, 196, None, 1), (208, 0, 59, None, 1)], 0x1C6, None, IDLE, False, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(18, 26)], cut=46, power=30),
    0x15E: Act(next=DASH_END, hits=[Wave(18, CHARGE), Wave(46, CHARGE)], cut=-1, power=0x1E, base=0x161),
    0x161: Act(0x15E, DASH_END, [Wave(18, CHARGE), Wave(46, CHARGE)], cut=-1, power=0x28),
    DASH_END: Act(hits=[Swing(26, 38)], cut=84, power=0x37, base=0x161, next=0, blend=0),
    0x179: Act(0x1A1), 0x162: Act(hits=[Swing(13, 24)]),
    0x165: Act(next=0x166), 0x166: Act(0x166, blend=4), 0x167: Act(hits=[Wave(2, STAMP)], cut=46, blend=3, power=40),
    0x17B: Act(hits=[Swing(20, 30)], cut=64), 0x17C: Act(0x17B, hits=[Swing(20, 30)], cut=64),
    0x1C0: Act(hits=[Wave(8, SLAM)]),
    0x185: Act(0x185, hits=[Swing(34, 76), Swing(START + 3, START + 45)], start=START, cut=START + WHOLE, power=(25, 25),
               base=0x186),
    **{s: Act(0x186, hits=[Swing(3, 21), Swing(25, 45)], cut=WHOLE, power=(25, 25), base=s) for s in range(0x186, 0x18E)},
    0x191: Act(0x186, 0x185, [Swing(3, 21), Swing(25, 45)], cut=WHOLE, power=(25, 25), base=0x18D, parent=0x18D),
    0x194: Act(hits=[Swing(2, 16)], power=30, blend=8),
    MUSOU_END: Act(hits=[Wave(28, QUAKE)], next=0, power=70, blend=0, base=0x1C6),
    0x181: Act(hits=[Swing(23, 30)], start=8, cut=41), 0x182: Act(hits=[Swing(1, 8)], cut=20),
    0x183: Act(hits=[Swing(3, 11)], cut=21),
    0x184: Act(hits=[Swing(38, 56), Swing(57, 76)], start=8),            # a wave of a rider is always that of the horse
    0x198: Act(0x198, hits=[Swing(11, 18), Swing(30, 37)], start=8, cut=49),
    0x199: Act(0x199, hits=[Swing(3, 10), Swing(22, 29)], cut=41),
    0x19A: Act(0x184, hits=[Swing(38, 56), Swing(57, 76)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(26, 0, 115, 120, 0)],
    0x181: [(89, 0, 0, LEAD_IN, 0), (89, 0, 25, 12, 0), (90, 0, 65, None, 0)], 0x182: [(91, 0, 52, None, 0)],
    0x183: [(90, 0, 65, None, 0)],
    0x184: [(115, 0, 0, LEAD_IN, 0), (115, 0, 72, None, 0), (116, 0, 40, None, 0)],
    0x198: [(90, 0, 0, LEAD_IN, 0), (90, 0, 21, None, 0), (91, 0, 52, None, 0)],
    0x199: [(90, 0, 21, None, 0), (91, 0, 52, None, 0)],
}
Z = (0, 0, 1)
FULL = SimpleNamespace(
    windup=(96, 4), loops={RUN: (5, 37, Z), FAST: (216, 24, Z)}, hurt=range(47, 53), block=58, flip=(59, 60), press=(62, 40),
    reaction=0x162, coarse=1.0, near=20, to_stance=(0x169,), run_swing=(SWEEP, 11, 17), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    low={0x192: 0.8, 0x1C0: 0.8, MUSOU_END: 0.8},
    after={0x182: (0x181, 41), 0x183: (0x182, 20), 0x199: (0x198, 49)}, cleared=(),
    # Lu Bu's clips that stay have the two halves of his own weapon: the spear lies in the right hand as in the stance
    regrip={'cues': {}, 'kinds': {}})
