"""Sun Wukong (Warriors Orochi 3 Ultimate, character 112) for officer slot 48.  Command: tools/newchars/kit.py.

Body, moves, waves and staffs come from that game alone; the true effects of his waves from Musou Orochi Z
(tools/woz/orochi_effects.py).  docs/re/new_characters.md 12 has the reasons for the numbers.
Clip 200 + n is clip n of the second part (Musou, dash, air).
"""
from types import SimpleNamespace

from bullets import AREA, BALL, BLAST, PICTURE, RUN_PICTURE, Own, Row
from fullset import FALL, FAST, FIT, IDLE, LEAD_IN, LEVEL, RUN, TRACK, Act, Move
from moveset import HIPS, RIGHT_HAND, Clip, Drop, Link, Slot, Swing, Wave

MOVES, MOVES_2, SKELETON = 6904, 7227, 8050             # LINKFILE_000 of Warriors Orochi 3 Ultimate
HOST, HOST_BODY = '05Shuuyu', 'P05_Shuuyu.g1m'          # Zhou Yu: a staff, limbs of the same length
HOST_OFFICER = 5
WEAPONS = (10599, 10600, 10601, 10602)
# '' = outfits 1 and 2: red and white; then the bodies with their colours
BODIES = {'': (8050, (8606, 8607)), 'dw7': (8051, (8608,)), 'dw8': (8052, (8609,))}
SIZES = {6904: 2211216, 7227: 956304, 8050: 736980, 8051: 778524, 8052: 763812, 8606: 873892, 8609: 873892}
TWO = False
WEAPON_NAMES = 'Wooden Stick', 'Golden Staff', 'Nyoi-bo', 'Jingu Staff'
WEAPON_FLAGS = 2                                        # weapon.TWO_ENDS
STAFF = 120.0                                           # half its length at rest
BOX = (-120.0, -6.0, -6.0, 240.0, 12.0, 12.0)           # it lies along x and is held in the middle
# The staff grows: {clip: [(frame, length in front, behind)]}, from the same clips of the staff itself
GROW = {
    77: [(0, 120, 120), (22, 300, 300)], 78: [(0, 300, 300), (50, 300, 300), (65, 120, 120)],
    85: [(0, 120, 120), (9, 180, 180)], 86: [(0, 180, 180), (32, 180, 180), (44, 120, 120)],
    97: [(0, 120, 120), (32, 120, 120), (40, 240, 240), (72, 240, 240), (84, 120, 120)],
    98: [(0, 120, 120), (16, 120, 120), (64, 720, 120), (112, 120, 120)],
    99: [(0, 180, 180)], 100: [(0, 180, 180)], 101: [(0, 180, 180)], 102: [(0, 180, 180), (30, 180, 180), (44, 120, 120)],
}

C2, C3, C3_MORE, C3_LAST, C3_END, C4, C5, C6, C4_END = range(0x1DF, 0x1E8)
# his own bullet rows
FAR, LIGHT, DUST, BLADE, PILLARS, SHOCK, REACH, LONG_REACH, BURST = 20, 21, 22, 23, 24, 25, 26, 27, 28
CLOUD_SLOT, BURST_SLOT, LIGHT_SLOT, PILLAR_SLOT, BALL_SLOT = 113, 23, 27, 29, 164        # docs/re/guest_bullets.md

N4 = [(70, 0, None), (71, 0, None), (72, 0, None), (73, 0, None), (74, 0, None)]
C4_WAY = [(77, 16, None), (78, 0, None)]                # the leap with the long staff and the blow down
CLIPS = {
    # square chain N1-N6
    0x140: Clip([(67, 0, None)], 21, [Swing(7, 19)], 'idle', 6, 0x140),
    0x141: Clip([(68, 0, None)], 19, [Swing(1, 17)], 0x140, 6, 0x141),
    0x142: Clip([(69, 0, None)], 20, [Swing(12, 18)], 0x141, 6, 0x142),
    0x143: Clip(N4, 53, [Swing(19, 30), Swing(31, 51)], 0x142, 6, 0x143),
    0x144: Clip([(75, 0, None)], 18, [Swing(9, 17)], 0x143, 6, 0x144),
    0x145: Clip([(76, 0, None)], 30, [Swing(18, 29)], 0x144, 6, 0x145),
    # as in the source N2 and N3 again, then the leap of C4 ends the chain
    0x146: Clip([(68, 0, None)], 19, [Swing(2, 17)], 0x145, 6, 0x146),
    0x147: Clip([(69, 0, None)], 20, [Swing(12, 18)], 0x146, 6, 0x147),
    0x148: Clip(C4_WAY, 96, [Swing(22, 57), Wave(90, REACH)], 0x147, 6, 0x148),
    # the endless pair of the highest rank: N4, then N5 + N6 + N2 and N3 + N4 in turn
    0x151: Clip(N4, 53, [Swing(19, 30), Swing(31, 51)], 0x147, 6, 0x151),
    0x14C: Clip([(75, 0, 18), (76, 0, 30), (68, 0, None)], 67, [Swing(9, 18), Swing(36, 65)], 0x151, 6, 0x144),
    0x14D: Clip([(69, 0, 20), *N4], 73, [Swing(12, 18), Swing(39, 71)], 0x14C, 6, 0x145),
    # triangle after a square hit
    C2: Clip([(93, 0, None)], 44, [Swing(19, 34)], 0x140, 6, 0x154),
    C3: Clip([(94, 0, None)], 35, [Swing(16, 34)], 0x141, 6, 0x144, True),
    C3_MORE: Clip([(95, 0, None)], 27, [Swing(3, 26)], C3, 4, 0x144, True),
    C3_END: Clip([(96, 0, None)], 60, [Wave(41, DUST)], C3, 4, 0x148),
    C4: Clip([(77, 0, None)], 74, [Swing(38, 73)], 0x142, 6, 0x144, True),
    C4_END: Clip([(78, 0, None)], 60, [Wave(32, REACH), Swing(2, 38)], C4, 4, 0x148),
    C5: Clip([(97, 0, None), Drop(15, 0), (15, 0, None)], 90, [Wave(36, LIGHT)], 0x143, 6, 0x148),
    C6: Clip([(98, 0, None)], 116, [Swing(42, 80), Wave(60, LONG_REACH)], 0x144, 6, 0x154),
    # triangle alone: C2, N5 (C) of the source, the turn of 205, C4; held: C1
    0x154: Clip([(93, 4, None)], 42, [Swing(15, 30)], 'windup', 8, 0x154),
    0x155: Clip([(79, 0, None)], 46, [Wave(30, SHOCK)], 0x154, 8, 0x155),
    0x157: Clip([(205, 0, None)], 34, [Swing(8, 20)], 0x155, 10, 0x157),
    0x159: Clip(C4_WAY, 98, [Swing(22, 57), Wave(90, REACH)], 0x157, 10, 0x148),
    0x15B: Clip([(92, 0, 104)], 88, [Wave(32, FAR, RIGHT_HAND)], 0x159, 12, 0x15B),
    0x15C: Clip([(92, 6, 104)], 82, [Wave(26, FAR, RIGHT_HAND)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
# stock records of Zhou Yu: a blow that throws up, down, far away; the wave of his held attack
PLAIN, TWICE, UP, DOWN, AWAY, WAVE = 0x140, 0x144, 0x154, 0x157, 0x159, 0x1A7
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN), 0x141: Slot(0x141, 0x140, 0x1F, 0x141),
    0x142: Slot(0x142, 0x141, 0x1F, 0x146), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=0x14),
    0x144: Slot(0x144, 0x143, 0x1E, 0x147), 0x145: Slot(0x145, 0x144, 0x1E, 0x146, power=0x20),
    0x146: Slot(0x146, 0x145, 0x1C, 0x141), 0x147: Slot(0x147, 0x146, 0x1C, 0x146),
    0x148: Slot(0x148, 0x147, 0x14, 0x1C7, power=0x1E), 0x151: Slot(0x151, 0x147, 0x18, 0x143, power=0x14),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x144, power=0x14), 0x14D: Slot(0x14D, None, 0x38, 0x143, power=0x14),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x144, True, C3_END, power=0x14), C3_MORE: Slot(C3_MORE, C3, 0xE, 0x144, True, C3_END, power=0x14),
    C3_LAST: Slot(C3_MORE, C3_MORE, 0xC, 0x144, False, C3_END, power=0x14),
    C3_END: Slot(C3_END, None, 0xF, WAVE, power=0x2D),
    C4: Slot(C4, 0x142, 0xF, UP, False, C4_END, power=0x1E), C4_END: Slot(C4_END, None, 0xF, WAVE, power=0x28),
    C5: Slot(C5, 0x143, 0xF, WAVE, power=0x32), C6: Slot(C6, 0x144, 0xF, AWAY, power=0x32),
    0x154: Slot(0x154, None, 0, UP, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x155, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, DOWN, square=False), 0x158: Slot(0x157, 0x156, 0xC, DOWN, True),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, AWAY, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, WAVE, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, WAVE, square=False, power=0x32), 0x1A6: Slot(0x15C, 0x153, 2, WAVE, square=False, power=0x37),
    0x1A7: Slot(0x15C, 0x153, 4, WAVE, square=False, power=0x3C), 0x1A8: Slot(0x15C, 0x153, 8, WAVE, square=False, power=0x41),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C3_LAST, C3_END, C4_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x149, 0x14A, 0x1C0, 0x1C6, 0x1C7),        # Zhou Yu's own last squares and the end of his leap
    low={C5: 0.6}, waves=True, stiff=True)              # he goes up to 270 on his staff in the source, out of the picture

# number: (row of the source, kind, stock row with the picture and its scale and the slot of the own effect, second choice)
BULLETS = {
    FAR: Row(0x1218, BALL, (170, 30, BALL_SLOT), (204, 30)),                                    # C1: the dark ball
    LIGHT: Row(0x1219, BLAST, (67, 10, LIGHT_SLOT), (74, 30)),                                  # C5: the ring of light
    DUST: Row(0x121A, BLAST, (122, 14), (201, 24)),                                             # C3
    BLADE: Row(0x121F, BALL, (140, 8), (149, 8)),                                               # jump and square
    PILLARS: Row(0x1303, AREA, (68, 13, PILLAR_SLOT), (68, 13)),                                # end of the Musou
    SHOCK: Own(BLAST, (122, 10), (71, 8), 10, 30, 30, 120, 0, 0, 18),                           # the second strong attack
    # the grown staff: the hit box of a weapon does not grow with it.  No row of the source
    REACH: Own(AREA, (122, 12), (71, 8), 6, 40, 300, 250, 1),
    LONG_REACH: Own(AREA, (122, 14), (71, 8), 20, 40, 420, 250, 1),
    BURST: Row(0x121A, BLAST, (122, 14, BURST_SLOT), (201, 24)),                                # lands from the cloud
    RUN_PICTURE: Own(PICTURE, (64, 10, CLOUD_SLOT), (64, 10), 24, 0, 0, 0),                     # under his feet while he runs
}

# ---- everything beside the attacks above.  The run is a ride on a cloud: his feet are 54 above the ground
TURN = [(211, 0, 24, None, 0)]
# The Musou is one clip of 399 frames; 98-174 is a round that ends as it begins, 5.1 units a frame.  Two halves in turn
A, B, OUT = (220, 98, 136, None, 1), (220, 136, 174, None, 1), (220, 174, 198, None, 1)
MOVESET = {
    0x15D: Move([(80, 0, 12, None, 1), (81, 0, 55, None, 1)], 0x15D, None, IDLE, False, way=FIT),
    0x15E: Move([(200, 0, 9, None, 1), (201, 0, 18, None, 1), (203, 0, 34, None, 1)], 0x15E, None, None, False),
    0x1C1: Move([(204, 0, 96, None, 1)], 0x1C1, (0x15E, -1), IDLE, False),
    0x163: Move([(83, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(82, 0, 33, None, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(84, 0, 10, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(214, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(213, 0, 79, 40, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(215, 0, 24, None, 0), (0, 0, 20, None, 0)], 0x164, None, IDLE),
    0x76: Move([(56, 0, 85, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(68, 0, 35, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(68, 0, 35, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(93, 12, 64, 77, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where Zhou Yu's does
    0x17D: Move([(68, 0, 35, 51, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(69, 0, 20, 30, 1), (70, 12, 23, 19, 1)], 0x17E, (0x17D, 13), None, way=TRACK),
    0x1C8: Move([(93, 12, 64, 74, 1)], 0x1C8, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(76, 0, 18, 30, 1), (76, 18, 50, 59, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(75, 0, 18, 30, 1), (79, 12, 70, 74, 1)], 0x180, (0x17F, 33), IDLE, way=TRACK),
    0x192: Move([(67, 0, 21, 21, 1), (68, 0, 19, 28, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C5: Move([(79, 0, 30, 40, 1), (79, 30, 70, 50, 1)], 0x1C5, (0x192, -1), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(0, 0, 45, None, 0), (210, 0, 49, 55, 0), (0, 0, 40, None, 0)], 0x3B, None, IDLE),
    0x3D: Move([(62, 0, 40, 40, 0, True), (62, 40, 0, 40, 0, True)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 20, None, 0), (218, 0, 85, None, 0), (64, 0, 29, 34, 0), (62, 0, 40, None, 0), (62, 40, 0, 50, 0, True)],
               0x3C, None, 0x3D),
    # The long Musou goes forward while the button is held.  185-18E, 1C9 and 191 are a ring, each to its cut; when the button or
    # the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 67, where its half A begins
    0x185: Move([(219, 0, 29, None, 1), (220, 60, 98, None, 1), A, B], 0x15C, IDLE, IDLE),
    0x186: Move([B, (220, 98, 122, None, 1)], 0x15C, None, IDLE),
    0x187: Move([A, (220, 136, 160, None, 1)], 0x15C, None, IDLE),
    # the end: the same way on, a leap, the blow on the ground
    0x194: Move([(220, 250, 289, None, 1)], 0x15C),
    0x1C2: Move([(220, 289, 309, None, 1)], 0x15C, after=0x194),
    0x1C3: Move([(220, 309, 364, None, 1)], 0x15C, after=0x1C2),
    0x1C4: Move([(220, 364, 399, None, 1), (221, 0, 28, None, 1)], 0x1C4, None, IDLE, after=0x1C3),
}
ROUND = [Swing(1, 18), Swing(19, 36)]
ACTS = {
    0x15D: Act(hits=[Swing(12, 45)], cut=58, power=30),
    0x15E: Act(next=0x1C1, hits=[Swing(9, 58)], power=0x28), 0x161: Act(0x15E, 0x1C1, [Swing(9, 58)], power=0x32),
    0x1C1: Act(hits=[Wave(14, BURST)], power=0x3C),
    0x162: Act(hits=[Wave(11, BLADE)], power=30),
    0x165: Act(hits=[Swing(3, 36)], power=30, base=0x162, next=0x166), 0x166: Act(hits=[Swing(0, 1)], blend=4),
    0x167: Act(hits=[Wave(2, SHOCK)], cut=30, blend=3),
    0x179: Act(0x1A1),
    0x17B: Act(hits=[Swing(8, 28)], cut=62), 0x17C: Act(0x17B, hits=[Swing(8, 28)], cut=62),
    0x185: Act(0x185, hits=[Swing(30, 66), Swing(67, 104)], start=67, cut=105, power=(25, 30)),
    **{s: Act(0x186 + (s & 1), hits=ROUND, cut=38, power=(25, 30)) for s in range(0x186, 0x18F)},
    0x1C9: Act(0x187, 0x191, ROUND, cut=38, power=(25, 30)),
    0x191: Act(0x186, 0x185, ROUND, cut=38, power=(25, 30), base=0x18A, parent=0x1C9),
    0x194: Act(hits=[Swing(4, 37)], blend=8), 0x1C2: Act(hits=[Swing(1, 19)], blend=0),
    0x1C3: Act(hits=[Swing(4, 28), Swing(29, 53)], blend=0),
    0x1C4: Act(hits=[Wave(15, PILLARS), Swing(6, 15)], power=(60, 30), blend=0),
    0x181: Act(hits=[Swing(9, 45)], start=8, cut=46), 0x182: Act(hits=[Swing(1, 28)], cut=29),
    0x183: Act(hits=[Swing(1, 28)], cut=29),
    0x184: Act(hits=[Swing(10, 50), Swing(58, 84)], start=8),            # a wave of a rider is always that of the horse
    0x198: Act(hits=[Swing(9, 36)], start=8, cut=37), 0x199: Act(hits=[Swing(1, 28)], cut=29),
    0x19A: Act(0x184, hits=[Swing(10, 50), Swing(58, 84)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(26, 0, 116, 120, 0)],
    0x181: [(85, 0, 0, LEAD_IN, 0), (85, 0, 9, None, 0), (86, 0, 49, None, 0)], 0x182: [(86, 0, 49, None, 0)],
    0x183: [(86, 0, 49, None, 0)],
    0x184: [(99, 0, 0, LEAD_IN, 0), (99, 0, 48, None, 0), (100, 0, 14, None, 0), (101, 0, 14, None, 0), (102, 0, 48, None, 0)],
    0x198: [(86, 28, 29, LEAD_IN, 0), (86, 0, 49, None, 0)], 0x199: [(86, 0, 49, None, 0)],
    0x77: [(33, 0, 33, None, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    windup=(93, 4), hurt=range(47, 53), block=58, flip=(59, 60), press=(62, 40), reaction=0x162, coarse=1.2, glide=(RUN, FAST), to_stance=(0x169,),
    loops={RUN: (5, 30, Z), FAST: (5, 30, Z), 7: (7, 45, Z), 8: (8, 45, BACK), 9: (9, 45, SIDE_L), 0xA: (10, 45, SIDE_R),
           0x37: (7, 45, Z), 0x12: (7, 45, Z), 0x13: (8, 45, BACK), 0x14: (9, 45, SIDE_L), 0x15: (10, 45, SIDE_R)},
    run_swing=(TURN, 1, 22), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    after={0x182: (0x181, 46), 0x183: (0x182, 29), 0x199: (0x198, 37)}, cleared=())
