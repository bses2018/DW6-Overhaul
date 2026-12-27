"""Da Qiao for Dynasty Warriors 6: which files and moves she is made of.  Command: tools/newchars/kit.py.

Moves of Warriors Orochi Z on Xiao Qiao's skeleton, body of Dynasty Warriors 8, two fans of Warriors Orochi 3 Ultimate.
docs/re/new_characters.md has the reasons.
"""
from types import SimpleNamespace

from bullets import AREA, BALL, BLAST, ORB, RING as GROWS, Row
from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, WHOLE, ENDS, Act, Move, sway
from moveset import ORB_SPEED, RIGHT_HAND, Both, Clip, Link, Slot, Swing, Wave

MOVES, SKELETON = 1695, 246                             # LINKDATA1 of Warriors Orochi Z
HOST, HOST_BODY = '47General_Fan', 'N39_Shoukyou.g1m'   # Xiao Qiao: the set that the game gives her, a fan in each hand
HOST_OFFICER = 39
# LINKFILE_000 of Warriors Orochi 3 Ultimate: Xiao Qiao's pairs of fans.  Da Qiao's own weapon there is one large fan.
WEAPONS = (10307, 10308, 10309, 10310)
# Their middle points across the hand in the file; here along the fingers, as the fans of Warriors Orochi Z.
GRIP = -71.0, (3.0, 0.0, 1.0), (-2.0, 0.0, 0.0), 0.8
BOX = (0.0, -4.0, -55.0, 58.0, 8.0, 110.0)              # about the box of Xiao Qiao's fans
TWO = True
# Dynasty Warriors 8, as in jiangwei.py
FIRST = ('base:842', 'base:843')
LOOKS = {'dw3': ('dlc:941',), 'dw4': ('dlc:942',), 'dw5': ('dlc:943',), 'dw6': ('dlc:944',), 'dw8': ('base:841',)}
WO3U = 43                                               # her number in Warriors Orochi 3 Ultimate, for the looks
METAL = {}
WAIST = 16                                              # hit type of Xiao Qiao's stock waves; rows 66-68 are hers

# branch attacks: triangle after hit 1-5 (C2-C6 of the source), in slots that are free in the host's set
C2, C3, C3_MORE, C3_LAST, C3_END, C4, C5, C6 = 0x1DF, 0x1E0, 0x1E1, 0x1E2, 0x1E3, 0x1E4, 0x1E5, 0x1E6

# her own bullet rows: numbers of her bullets.bin
ORBS, BURST, SPREAD, MUSOU_BALL, IN_AIR = (20, 21, 22, 23), 28, 29, 30, 31      # an orb for each rank of the held attack

CLIPS = {
    # square chain: N1-N5, N6, then N4 and N5 again, N9
    0x140: Clip([(129, 0, None)], 20, [Both(8, 18)], 'idle', 7, 0x140),
    0x141: Clip([(130, 0, None)], 20, [Both(9, 15)], 0x140, 8, 0x141),
    0x142: Clip([(131, 0, None)], 20, [Both(9, 17)], 0x141, 5, 0x142),
    0x143: Clip([(133, 0, None)], 22, [Both(9, 20)], 0x142, 5, 0x143),
    0x144: Clip([(135, 0, None)], 20, [Both(5, 18)], 0x143, 5, 0x144),
    0x145: Clip([(143, 0, None)], 24, [Both(16, 21)], 0x144, 10, 0x145),
    0x146: Clip([(133, 0, None)], 22, [Both(9, 20)], 0x145, 5, 0x143),
    0x147: Clip([(135, 0, None)], 20, [Both(5, 18)], 0x146, 5, 0x144),
    0x148: Clip([(136, 0, None)], 66, [Both(18, 50)], 0x147, 10, 0x148),
    # the endless pair of the highest rank: N6, then N4 + N5 in one clip, and N6 again
    0x151: Clip([(143, 0, None)], 24, [Both(16, 21)], 0x147, 10, 0x145),
    0x14C: Clip([(133, 0, 22), (135, 0, None)], 42, [Swing(9, 20), Swing(27, 40, 0)], 0x151, 5, 0x144),
    0x14D: Clip([(143, 0, None)], 24, [Both(16, 21)], 0x14C, 10, 0x145),
    # triangle after a square hit
    C2: Clip([(138, 0, None)], 42, [Both(19, 31)], 0x140, 8, 0x155),
    C3: Clip([(139, 0, None), (164, 0, None), (165, 0, None)], 54, [Swing(18, 26), Swing(38, 46, 0)], 0x141, 8, 0x144, True),
    C3_MORE: Clip([(164, 0, None), (165, 0, None)], 39, [Swing(3, 11), Swing(23, 31, 0)], C3, 5, 0x144, True),
    C3_END: Clip([(166, 0, None)], 44, [Both(9, 35)], C3, 5, 0x148),
    C4: Clip([(140, 0, None)], 56, [Both(18, 33)], 0x142, 8, 0x155),
    C5: Clip([(141, 0, None)], 70, [Wave(28, BURST, WAIST)], 0x143, 8, 0x154),
    C6: Clip([(142, 0, None)], 80, [Wave(28, SPREAD, WAIST)], 0x144, 10, 0x154),
    # triangle alone: C2, the end of C3, C5, C4, C1 one after the other; held: C1
    0x154: Clip([(138, 6, None)], 40, [Both(13, 25)], 'windup', 9, 0x154),
    0x155: Clip([(166, 0, None)], 46, [Both(10, 35)], 0x154, 9, 0x155),
    0x157: Clip([(141, 0, None)], 60, [Wave(28, BURST, WAIST)], 0x155, 14, 0x157),
    0x159: Clip([(140, 0, None)], 64, [Both(18, 33)], 0x157, 14, 0x159),
    0x15B: Clip([(137, 10, None)], 70, [Wave(43, ORBS[3], RIGHT_HAND)], 0x159, 14, 0x15B),
    0x15C: Clip([(137, 14, None)], 66, [Wave(39, ORBS[0], RIGHT_HAND)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
PLAIN, END, FLURRY, STRONG, LAST, RING = 0x141, 0x142, 0x156, 0x156, 0x15A, 0x1A8      # stock records of the host
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN), 0x142: Slot(0x142, 0x141, 0x1F, PLAIN),
    0x143: Slot(0x143, 0x142, 0x1F, END, power=0x19), 0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=0x19),
    0x145: Slot(0x145, 0x144, 0x1E, 0x145), 0x146: Slot(0x146, 0x145, 0x1C, 0x146),
    0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x14, 0x148, power=0x23),
    0x151: Slot(0x151, 0x147, 0x18, 0x145), 0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x14),
    0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x19),
    C2: Slot(C2, 0x140, 0xF, STRONG, power=0x32),
    C3: Slot(C3, 0x141, 0xF, FLURRY, True, C3_END, power=0x14),
    C3_MORE: Slot(C3_MORE, C3, 0xE, FLURRY, True, C3_END, power=0x14),
    C3_LAST: Slot(C3_MORE, C3_MORE, 0xC, FLURRY, False, C3_END, power=0x14),
    C3_END: Slot(C3_END, None, 0xF, LAST, power=0x28),
    C4: Slot(C4, 0x142, 0xF, LAST, power=0x32), C5: Slot(C5, 0x143, 0xF, RING, power=0x32),
    C6: Slot(C6, 0x144, 0xF, RING, power=0x37),
    0x154: Slot(0x154, None, 0, STRONG, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, LAST, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, STRONG, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, RING, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, RING, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, LAST, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, STRONG, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, RING, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, RING, square=False, power=0x32, row=ORBS[0]),
    0x1A6: Slot(0x15C, 0x153, 2, RING, square=False, power=0x32, row=ORBS[1]),
    0x1A7: Slot(0x15C, 0x153, 4, RING, square=False, power=0x37, row=ORBS[2]),
    0x1A8: Slot(0x15C, 0x153, 8, RING, square=False, power=0x3C, row=ORBS[3]),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=7, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=4, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C3_LAST, C3_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C6, 0x1C7, 0x1C8, 0x1C9),               # Xiao Qiao's follow-ups to 155-158
    stiff=True)                                         # her fans open and close; these do not

# number: (row of the source, kind, stock row with the picture and its scale, second choice of both, more)
BULLETS = {
    **{n: Row(0x10DB, ORB, (99, 10), (202, 8), follow=n + 4, speed=ORB_SPEED) for n in ORBS},   # C1: flies slowly ...
    **{n + 4: Row(0x10E0, BLAST, (68, 26), (74, 30), power=p) for n, p in zip(ORBS, (0x32, 0x37, 0x3C, 0x41))},    # ... and bursts
    BURST: Row(0x10AE, AREA, (66, 5), (186, 4)),                                                # C5
    SPREAD: Row(0x10F0, GROWS, (67, 9), (187, 9)),                                              # C6
    MUSOU_BALL: Row(0x10A7, BALL, (170, 30), (204, 30)),
    IN_AIR: Row(0x10D5, BALL, (169, 12), (137, 8)),
}

# ---- everything beside the attacks above.  WOZ: 148 start of the Musou, 149 throws the fans, 150 they circle, 151 she
# catches them when the button is let go, 152 + 153 her end when the gauge is empty; 38-40 = weapon against weapon
CIRCLING = [(150, 0, 40, 40, 1), (151, 0, 96, 96, 1)]
MOVESET = {
    0x15D: Move([(144, 0, 52, None, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(140, 0, 80, None, 1)], 0x15E, None, IDLE, way=SCALE),
    0x163: Move([(146, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(145, 0, 29, None, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(147, 0, 8, 11, 0)], 0x164, None, IDLE),
    # WOZ 209-211: she turns over and throws the fans, falls and lands
    0x165: Move([(163, 0, 29, 22, 0), (163, 29, 50, 14, 0)], 0x165, FALL, None, False, way=LEVEL),
    0x166: Move([(146, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x167: Move([(147, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x76: Move([(25, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(40, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(39, 0, 35, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(130, 2, 37, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(131, 0, 24, 26, 1), (0, 0, 43, 43, 0)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(132, 5, 40, 37, 1), (132, 40, 63, 22, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(129, 0, 14, 24, 1), (129, 14, 20, 6, 1), (129, 20, 36, 29, 1)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C5: Move([(132, 4, 20, 16, 1), (132, 20, 63, 70, 1)], 0x1C5, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(166, 0, 32, 38, 1), (166, 32, 56, 60, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(148, 0, 11, 43, 1), (149, 0, 29, 36, 1)], 0x180, (0x17F, 38), None, way=TRACK),
    0x1C0: Move([(133, 0, 20, 20, 1)], 0x1C0, (0x180, -1), None, way=TRACK),
    0x1C1: Move([(135, 0, 20, 22, 1), (135, 20, 37, 67, 1)], 0x1C1, (0x1C0, -1), IDLE, way=TRACK),
    # the clash is won: N2, N3, N4, C6
    0x192: Move([(130, 0, 9, 18, 1), (130, 9, 16, 7, 1), (130, 16, 30, 14, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(131, 4, 24, 20, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(133, 0, 8, 18, 1), (133, 8, 22, 16, 1), (133, 22, 37, 16, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(142, 0, 28, 66, 1), (142, 28, 137, 109, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    0x43: Move([(37, 0, 1, 1, 1)], 0x43, None, None, False, way=WHOLE),
    0x42: Move([(36, 0, 23, 22, 1)], 0x42, None, 0x43, False, way=WHOLE),
    # before the stage, victory: she dances
    0x3B: Move([(0, 0, 36, 36, 0), (166, 0, 56, 60, 0), (0, 0, 44, 44, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(38, 60, 160, 90), 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 30, 30, 0), (148, 0, 11, 14, 0), (149, 0, 29, 29, 0), (150, 0, 40, 40, 0), (152, 0, 55, 55, 0),
                (38, 0, 60, 60, 0), *sway(38, 60, 125, 60)], 0x3C, None, 0x3D, way=ENDS),        # ... and holds up a fan
    # The long Musou: the fans circle while the button is held.  185-18D and 191 are a ring, each to its cut; when the button
    # or the gauge ends, the cut leads into 194.  From the second round on 185 begins in
    # frame 48, which is frame 8 of 150
    0x185: Move([(148, 0, 11, 11, 1), (149, 0, 29, 29, 1), *CIRCLING], 0x15E, IDLE, IDLE),
    0x186: Move(CIRCLING, 0x15E, None, IDLE),
    0x191: Move([CIRCLING[0], *CIRCLING], 0x15E, None, IDLE),
    # the strike at the end, as long as in the stock set: it goes on where 185-18B are cut, while the fans circle
    0x194: Move([(150, 0, 40, 40, 1), (150, 0, 40, 40, 1), (152, 0, 55, 59, 1)], 0x194),
    0x1CA: Move([(153, 0, 80, 95, 1)], 0x1CA, None, IDLE, after=0x194),
}
RIGHT_FAN, LEFT_FAN = 1, 0
ACTS = {
    0x15D: Act(hits=[Both(1, 17)], cut=42, power=30),
    0x15E: Act(hits=[Both(18, 33)], cut=66), 0x161: Act(0x15E, hits=[Both(18, 33)], cut=66),
    0x179: Act(0x1A1), 0x162: Act(hits=[Both(2, 19)]),
    0x165: Act(hits=[Wave(22, IN_AIR, RIGHT_HAND)], power=30),
    0x166: Act(0x166, blend=10), 0x167: Act(0x167, base=0x164, blend=4),
    0x17B: Act(hits=[Both(9, 19)], cut=52), 0x17C: Act(0x17B, hits=[Both(9, 19)], cut=52),
    0x185: Act(0x185, hits=[Swing(11, 39, RIGHT_FAN), Swing(40, 79, LEFT_FAN)], start=48, cut=80, power=(25, 40)),
    **{s: Act(0x186, hits=[Swing(0, 39, RIGHT_FAN), Swing(40, 93, LEFT_FAN)], cut=40, power=(25, 40))
       for s in range(0x186, 0x18E)},
    0x191: Act(0x191, 0x185, [Swing(0, 23, RIGHT_FAN), Swing(24, 47, LEFT_FAN)], cut=48, power=25, base=0x18A, parent=0x18D),
    0x194: Act(hits=[Swing(1, 79, RIGHT_FAN), Swing(80, 134, LEFT_FAN)], start=0, blend=0),
    0x1CA: Act(hits=[Wave(37, MUSOU_BALL, RIGHT_HAND)], power=60),
    0x181: Act(hits=[Both(16, 32)], start=8, cut=48), 0x182: Act(hits=[Both(8, 24)], cut=40),
    0x183: Act(hits=[Both(8, 24)], cut=40), 0x184: Act(hits=[Both(43, 79)], start=8),
    0x198: Act(0x198, hits=[Both(8, 31)], start=8, cut=48), 0x199: Act(0x199, hits=[Both(0, 23)], cut=40),
    0x19A: Act(0x184, hits=[Both(43, 79)], start=8, blend=8),
}
# Her swings on horseback are slow in the source (cut at 57); here at 1.4 times the speed.  Two in turn, as in the source:
# the game plays 181, then 182 and 183 in turn
ON_HORSE = {
    0x44: [(28, 0, 120, 120, 0)],
    0x181: [(155, 0, 0, LEAD_IN, 0), (155, 0, 57, 40, 0), (155, 57, 94, 30, 0)], 0x182: [(156, 0, 57, 40, 0), (156, 57, 94, 30, 0)],
    0x183: [(155, 0, 57, 40, 0), (155, 57, 94, 30, 0)],
    0x184: [(157, 0, 0, LEAD_IN, 0), (157, 0, 113, 113, 0)],
    0x198: [(159, 0, 5, LEAD_IN, 0), (160, 0, 40, 40, 0), (162, 0, 45, 45, 0)], 0x199: [(161, 0, 40, 40, 0), (162, 0, 45, 45, 0)],
    0x77: [(33, 0, 17, 34, 0)],
}
FULL = SimpleNamespace(
    windup=(138, 6), loops={}, hurt=range(19, 25), block=16, flip=None, press=(38, 90), reaction=0x167, coarse=1.0,
    run_swing=([(155, 0, 44, 32, 0)], 7, 22), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    after={0x182: (0x181, 48), 0x183: (0x182, 40), 0x199: (0x198, 48)}, cleared=())
