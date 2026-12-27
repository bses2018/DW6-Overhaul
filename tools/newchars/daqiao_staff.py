"""Da Qiao with the staff and the moves of Dynasty Warriors 8, from that game alone.  Command: tools/newchars/kit.py.

The same officer, body, outfits, voice and pictures as daqiao.py; moves, waves, weapons and weapon cards are her own from
Dynasty Warriors 8.  Both kits write guests/daqiao, so only one of them is installed at a time; weapon.bin tells the DLL that
she holds one staff in the middle.  docs/re/new_characters.md 11 has the reasons for the numbers.

All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from bullets import BALL, BLAST, ORB, Own
from daqiao import FIRST, HOST, HOST_BODY, HOST_OFFICER, LOOKS, METAL, WO3U  # noqa: F401
from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, ORB_SPEED, RIGHT_HAND, Clip, Drop, Link, Slot, Swing, Wave

FOLDER = 'daqiao'                                       # of guests/
OFFICER, SET = 'daqiao', 'staff'                        # of movesets/
TITLE = 'Staff (Dynasty Warriors 8)'
ABOUT = 'Her pugil stick, with her moves and four weapons of Dynasty Warriors 8'
WEAPON = 43                                             # of Dynasty Warriors 8
COSTUME = 'base:841'                                    # whose skeleton her clips are for
# The sixth square needs 156 frames in the source, 130 so, 124 at Xiao Qiao's.  Stance, runs, falls: as they are.  215 is the
# loop of the long Musou: 40 frames
SPEED = 1.2
OWN_SPEED = {**{k: 1.0 for k in range(86)}, 215: 45 / 40}
TWO = False
# Budding Staff, Elegant Staff, Staff of Hearts, Butterfly Staff: models 7091 + 5 x 43 + n, names line 2400 + 5 x 43 + n
WEAPONS = (7306, 7307, 7308, 7310)
NAMES = (2615, 2616, 2617, 2619)
WEAPON_FLAGS = 2                                        # weapon.TWO_ENDS
BOX = (-70.0, -5.0, -5.0, 140.0, 10.0, 10.0)            # the staff lies along x and is held in the middle

C2, C3, C3_MORE, C4_END, C5_END, C4, C5, C6 = range(0x1DF, 0x1E7)
ORBS, MUSOU_BALL = (20, 21, 22, 23), 30
GROUND = 0x7A                                           # stock row: the ring on the ground where the host lands
MIDDLE, LANDS, GUST = 123, 124, 66                      # the same picture with 272 and 336; the gust of her held attack, 200
LANDING = Drop(25, 0), (25, 0, None)                    # the source lets her fall after some leaps

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(86, 0, None)], 23, [Swing(6, 16)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 22, [Swing(2, 13)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 27, [Swing(12, 26)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 27, [Swing(3, 13), Swing(14, 25)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 32, [Swing(9, 19), Swing(20, 31)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 38, [Swing(20, 34)], 0x144, 6, 0x145),
    # The source ends here, and nothing of it goes on from the end of N6 (docs 11): behind two steps of our own N3 to N6 again,
    # and in the highest rank N6, the thrust and the leap out of her Musou and N5 without end.  151 and 14D end in the same frame
    # of 91, which N6 follows in the source: so 14C fits behind both
    0x146: Clip([(88, 0, None)], 27, [Swing(12, 26)], 0x145, 12, 0x143, step=True),
    0x147: Clip([(89, 0, None)], 27, [Swing(3, 13), Swing(14, 25)], 0x146, 6, 0x144),
    0x148: Clip([(91, 0, 32), (93, 0, None)], 70, [Swing(9, 31), Swing(52, 66)], 0x147, 6, 0x148),
    0x151: Clip([(91, 0, None)], 32, [Swing(9, 19), Swing(20, 31)], 0x147, 6, 0x145),
    0x14C: Clip([(93, 4, 36), (220, 10, None)], 50, [Swing(16, 30), Wave(46, GUST, RIGHT_HAND)], 0x151, 6, 0x144),
    0x14D: Clip([(218, 4, 38), (91, 8, None)], 58, [Wave(33, LANDS, HIPS), Swing(35, 45)], 0x14C, 8, 0x145),
    # triangle after a square hit
    C2: Clip([(103, 0, None)], 38, [Swing(19, 29)], 0x140, 6, 0x155),
    C3: Clip([(104, 0, None)], 28, [Swing(21, 28)], 0x141, 6, 0x144),
    C3_MORE: Clip([(105, 0, None), *LANDING], 58, [Swing(17, 26), Wave(17, GROUND, HIPS)], C3, 6, 0x155),
    C4: Clip([(106, 0, None)], 32, [Swing(3, 10), Swing(21, 32)], 0x142, 6, 0x144, True),
    C4_END: Clip([(107, 0, None), (108, 0, None), (109, 0, None), (110, 0, None), (111, 0, None)], 44,
                 [Swing(1, 28), Wave(30, GUST, RIGHT_HAND)], C4, 6, 0x148),
    C5: Clip([(112, 0, 48)], 48, [Swing(25, 36), Swing(37, 48)], 0x143, 6, 0x144, True),
    C5_END: Clip([(113, 0, None)], 38, [Swing(17, 25), Wave(23, MIDDLE, HIPS)], C5, 8, 0x148),
    C6: Clip([(114, 0, None), *((k, 0, None) for k in range(115, 121)), *LANDING], 108,
             [Swing(20, 74), Wave(104, LANDS, HIPS)], 0x144, 8, 0x154),
    # triangle alone: C2, C3, the end of C5, C4 one after the other, then C1; held: C1
    0x154: Clip([(103, 4, None)], 36, [Swing(15, 25)], 'windup', 9, 0x154),
    0x155: Clip([(104, 0, None)], 36, [Swing(21, 29)], 0x154, 9, 0x155),
    0x157: Clip([(113, 0, None)], 36, [Swing(17, 25)], 0x155, 12, 0x157),
    0x159: Clip([(106, 0, None), (107, 0, None), (108, 0, None), (109, 0, None), (110, 0, None), (111, 0, None)], 74,
                [Swing(20, 36), Swing(37, 64)], 0x157, 10, 0x159),
    0x15B: Clip([(102, 0, None), *LANDING], 58, [Wave(22, ORBS[3], RIGHT_HAND), Swing(19, 27)], 0x159, 12, 0x15B),
    0x15C: Clip([(102, 2, None), *LANDING], 56, [Wave(20, ORBS[0], RIGHT_HAND), Swing(17, 25)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
PLAIN, END, STRONG, LAST, WAVE = 0x141, 0x142, 0x156, 0x15A, 0x1A8              # stock records of the host
ONE, TWICE = 0x19, 0x0F                                 # power of a square with one swing and of each of two
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, PLAIN, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, END, power=TWICE),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=TWICE), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=0x1E),
    0x146: Slot(0x146, 0x145, 0x1C, 0x146, power=ONE), 0x147: Slot(0x147, 0x146, 0x1C, 0x147, power=TWICE),
    0x148: Slot(0x148, 0x147, 0x14, 0x148, power=0x1C), 0x151: Slot(0x151, 0x147, 0x18, 0x145, power=0x14),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x1F), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1F),
    C2: Slot(C2, 0x140, 0xF, STRONG, power=0x32),
    C3: Slot(C3, 0x141, 0xF, STRONG, True, power=0x23), C3_MORE: Slot(C3_MORE, C3, 0xE, LAST, power=0x32),
    C4: Slot(C4, 0x142, 0xF, STRONG, False, C4_END, power=0x14), C4_END: Slot(C4_END, None, 0xF, LAST, power=0x1E),
    C5: Slot(C5, 0x143, 0xF, STRONG, False, C5_END, power=0x14), C5_END: Slot(C5_END, None, 0xF, LAST, power=0x32),
    C6: Slot(C6, 0x144, 0xF, LAST, power=0x2E),
    0x154: Slot(0x154, None, 0, STRONG, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, LAST, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, STRONG, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, LAST, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, STRONG, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, LAST, square=False, power=0x23), 0x15A: Slot(0x159, 0x158, 8, STRONG, True, power=0x23),
    0x15B: Slot(0x15B, 0x15A, 8, WAVE, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, WAVE, square=False, power=0x32, row=ORBS[0]),
    0x1A6: Slot(0x15C, 0x153, 2, WAVE, square=False, power=0x32, row=ORBS[1]),
    0x1A7: Slot(0x15C, 0x153, 4, WAVE, square=False, power=0x37, row=ORBS[2]),
    0x1A8: Slot(0x15C, 0x153, 8, WAVE, square=False, power=0x3C, row=ORBS[3]),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=5, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C4_END, C5_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C6, 0x1C7, 0x1C8, 0x1C9),               # Xiao Qiao's follow-ups to 155-158
    waves=True, way={0x14D: 0.5},                       # her leap in the Musou goes 500 units far
    low={C6: 0.65}, link_steps=True, stiff=True,        # she spins at three times her height in the source
    stride=4.0)                                         # units a frame; the source has 1.6 at this speed, Xiao Qiao 4.0

# Her moves of Dynasty Warriors 8 have no wave outside the Musou, but DW6 gives every officer one with the held attack
BULLETS = {
    **{n: Own(ORB, (99, 10), (202, 8), 119, 20, 30, 30, 0, ORB_SPEED, 0, n + 4) for n in ORBS},      # flies slowly ...
    **{n + 4: Own(BLAST, (68, 26), (74, 30), 8, p, 30, 100, 0, 0, 100) for n, p in zip(ORBS, (0x32, 0x37, 0x3C, 0x41))},
    MUSOU_BALL: Own(BALL, (170, 30), (204, 30), 59, 60, 150, 150, 0, 20),
}

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.45                                              # of the loop of the Musou, which runs 13 units a frame; stock 4 to 6
LOOP, LET_GO = (215, 0, 40, 40, WAY), (217, 0, 26, 30, WAY)
MOVESET = {
    0x15D: Move([(94, 0, 34, None, 1), Drop(25, 0), (25, 0, 21, None, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(129, 12, 68, None, 1.4)], 0x15E, None, IDLE),
    0x163: Move([(96, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(95, 0, 38, 34, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(97, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(123, 0, 4, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(122, 0, 38, 32, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(124, 0, 52, 52, 1)], 0x164, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(88, 4, 44, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 0, 38, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(88, 8, 44, 40, 1), (0, 0, 29, 29, 0)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(103, 12, 26, 14, 1), (103, 26, 51, 45, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(104, 0, 25, 27, 1), (104, 25, 50, 32, 1)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C5: Move([(113, 9, 20, 11, 1), (113, 20, 56, 75, 1)], 0x1C5, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(93, 0, 26, 39, 1), (93, 26, 54, 59, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(106, 0, 24, 48, 1), (106, 24, 32, 31, 1)], 0x180, (0x17F, 38), None, way=TRACK),
    0x1C0: Move([(87, 0, 22, 20, 1)], 0x1C0, (0x180, -1), None, way=TRACK),
    0x1C1: Move([(88, 18, 27, 9, 1), (88, 27, 44, 80, 1)], 0x1C1, (0x1C0, -1), IDLE, way=TRACK),
    # the clash is won: N1, N2, N5, the great blow of 224
    0x192: Move([(86, 0, 23, 39, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(87, 0, 22, 20, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(91, 0, 9, 18, 1), (91, 9, 31, 22, 1), (91, 31, 38, 10, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(224, 0, 70, 70, 1), (224, 70, 127, 105, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(0, 0, 36, 36, 0), (101, 0, 46, 55, 0), (0, 0, 49, 49, 0)], 0x3B, None, IDLE),
    0x3D: Move([(0, 0, 71, 71, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), (101, 0, 46, 60, 0), (219, 8, 79, 85, 0), (220, 0, 76, 93, 0), (0, 0, 71, 71, 0)],
               0x3C, None, 0x3D),
    # The long Musou: she whirls forward while the button is held.  185-18D and 191 are a ring, each to its cut; when the
    # button or the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 40,
    # where its loop begins: so every cut is the same pose
    0x185: Move([(213, 44, 66, 20, 1), (213, 106, 118, 8, 1), (214, 0, 12, 12, 1), LOOP, LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    # the end: she leaps, the staff turns over her head, one long thrust with a wave
    0x194: Move([(216, 0, 9, None, WAY), (218, 0, 42, None, WAY), (219, 0, 79, None, WAY)], 0x194),
    0x1CA: Move([(220, 0, 76, 80, WAY)], 0x1CA, None, IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(11, 20)], cut=54, power=30),
    0x15E: Act(hits=[Swing(14, 25)], cut=50), 0x161: Act(0x15E, hits=[Swing(14, 25)], cut=50),
    0x179: Act(0x1A1), 0x162: Act(hits=[Swing(2, 14)]),
    0x165: Act(hits=[Swing(5, 19)], power=30, base=0x162, next=0x166),
    0x166: Act(0x166, blend=4), 0x167: Act(0x167, hits=[Swing(0, 6), Wave(2, GROUND, 5)], cut=42, blend=3),
    0x17B: Act(hits=[Swing(6, 18)], cut=44), 0x17C: Act(0x17B, hits=[Swing(6, 18)], cut=44),
    0x185: Act(0x185, hits=[Swing(8, 39), Swing(48, 78)], start=40, cut=80, power=(25, 30)),
    **{s: Act(0x186, hits=[Swing(2, 19), Swing(20, 38)], cut=40, power=(25, 30)) for s in range(0x186, 0x18E)},
    0x191: Act(0x191, 0x185, [Swing(2, 19), Swing(20, 38)], cut=40, power=25, base=0x18A, parent=0x18D),
    0x194: Act(hits=[Swing(12, 48), Swing(60, 124)], start=0, blend=0),
    0x1CA: Act(hits=[Swing(18, 28), Wave(24, MUSOU_BALL, RIGHT_HAND)], power=60),
    0x181: Act(hits=[Swing(21, 35)], start=8, cut=40), 0x182: Act(hits=[Swing(3, 15)], cut=22),
    0x183: Act(hits=[Swing(1, 15)], cut=22),
    0x184: Act(hits=[Swing(15, 29), Swing(32, 45)], start=8, reach=True),
    0x198: Act(0x198, hits=[Swing(8, 27), Swing(28, 47)], start=8, cut=48),
    0x199: Act(0x199, hits=[Swing(0, 19), Swing(20, 39)], cut=40),
    0x19A: Act(0x184, hits=[Swing(15, 29), Swing(32, 45)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(98, 0, 0, LEAD_IN, 0), (98, 0, 12, 12, 0), (99, 0, 36, 36, 0)], 0x182: [(100, 0, 36, 36, 0)],
    0x183: [(99, 0, 36, 36, 0)],
    0x184: [(121, 0, 0, LEAD_IN, 0), (121, 0, 78, 78, 0)],
    0x198: [(99, 0, 0, LEAD_IN, 0), (99, 0, 22, 20, 0), (100, 0, 20, 20, 0), (100, 20, 36, 32, 0)],
    0x199: [(99, 0, 22, 20, 0), (100, 0, 20, 20, 0), (100, 20, 36, 32, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(103, 4), reaction=0x167, coarse=1.0, run_swing=([(100, 0, 36, 30, 0)], 3, 13),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 40), 0x183: (0x182, 22), 0x199: (0x198, 48)}, cleared=(),
    # the host's clips that stay hold two fans: her staff instead, its swing (cue) and its kind of hit
    regrip={'cues': {4: 0}, 'kinds': {0x0C: 6}})
