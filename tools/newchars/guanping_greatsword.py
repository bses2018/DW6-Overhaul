"""Guan Ping with the great sword and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 7, has the reasons for the numbers.
All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, RIGHT_HAND, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'guanping', 'greatsword'                 # folder under movesets/
TITLE = 'Great Sword (Dynasty Warriors 8)'
ABOUT = 'The great sword of the older games again, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '33Kanpei', 'N33_Kanpei.g1m', 33
WEAPON = 33                                             # of Dynasty Warriors 8
COSTUME = 'base:810'                                    # whose skeleton his clips are for
# The first six squares need 222 frames in the source, 159 so, 158 in his own chain.  Stance, runs, falls: as they are.
# 109 is a long time of gathering strength
SPEED = 1.4
OWN_SPEED = {**{k: 1.0 for k in range(86)}, 109: 2.0, 110: 1.6}
TWO = False
# Horse Cleaver, Tiger Splitter, Rune Blade, and Soaring Dragon as the mythic one: his last in the source
WEAPONS = (7250, 7252, 7253, 7254)
NAMES = (2565, 2567, 2568, 2569)
WEAPON_FLAGS, WEAPON_STYLE = 0, 4                       # one end, one hand
BOX = (-36.0, -6.0, -26.0, 262.0, 12.0, 54.0)

C2, C3, C3_MORE, _, C5_END, C4, C5, C6 = range(0x1DF, 0x1E7)
SMALL, RING = 51, 80                                    # his own stock rows: where he lands, and the waves of his blows
MIDDLE = 79                                             # the same picture as RING, 352 instead of 480
FATHER = 133                                            # flies: a broader one of the wave of Guan Yu's stock dash, 1200 far

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(86, 0, None)], 23, [Swing(16, 22)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 21, [Swing(13, 20)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 27, [Swing(20, 26)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 28, [Swing(22, 27)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 29, [Swing(21, 28)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 31, [Swing(23, 30)], 0x144, 6, 0x145),
    # The source ends here.  From the end of N6 the second triangle attack fits best, from its end N3; the highest rank then
    # goes N5 and N4 without end (docs, section 7), with a whirl and a run with the blade in front out of his Musou between them.
    # 151 and 14D end in the same frame of 89, so 14C fits behind both
    0x146: Clip([(104, 4, None)], 27, [Swing(19, 26)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(88, 0, None)], 27, [Swing(20, 26)], 0x146, 10, 0x147, step=True),
    0x148: Clip([(89, 0, 28), (91, 0, None)], 57, [Swing(22, 27), Swing(49, 56)], 0x147, 6, 0x148),
    0x151: Clip([(89, 0, None)], 28, [Swing(22, 27)], 0x147, 6, 0x143),
    0x14C: Clip([(91, 0, 29), (206, 4, None)], 53, [Swing(21, 28), Wave(42, SMALL, HIPS)], 0x151, 6, 0x144),
    0x14D: Clip([(214, 17, 34), (89, 4, None)], 41, [Swing(5, 14), Wave(37, MIDDLE, RIGHT_HAND)], 0x14C, 8, 0x143, step=True),
    # triangle after a square hit
    C2: Clip([(104, 0, None)], 38, [Swing(23, 31)], 0x140, 6, 0x154),
    C3: Clip([(105, 0, None)], 44, [Swing(23, 31)], 0x141, 6, 0x155),
    C3_MORE: Clip([(103, 0, None)], 54, [Swing(35, 45), Wave(41, SMALL, RIGHT_HAND)], C3, 14, 0x157, step=True),
    C4: Clip([(106, 0, None)], 54, [Swing(31, 38), Swing(39, 48)], 0x142, 6, 0x155),
    C5: Clip([(107, 0, 62)], 62, [Swing(35, 46)], 0x143, 6, 0x144, True),
    C5_END: Clip([(108, 0, None)], 44, [Swing(17, 35), Wave(23, FATHER, RIGHT_HAND)], C5, 10, 0x159),
    C6: Clip([(109, 0, None), (110, 0, None)], 78, [Swing(54, 68), Wave(60, RING, RIGHT_HAND)], 0x144, 6, 0x15B),
    # triangle alone: C2, C3, the run of C1, C4 one after the other, then the leap at the end of C1; held: C1
    0x154: Clip([(104, 10, None)], 30, [Swing(13, 21)], 'windup', 9, 0x154),
    0x155: Clip([(105, 2, None)], 36, [Swing(21, 29)], 0x154, 10, 0x155),
    0x157: Clip([(102, 4, None)], 46, [Swing(24, 38)], 0x155, 12, 0x157, step=True),
    0x159: Clip([(106, 0, None)], 54, [Swing(31, 38), Swing(39, 48)], 0x157, 12, 0x159, step=True),
    0x15B: Clip([(103, 0, None)], 56, [Swing(35, 45), Wave(41, RING, RIGHT_HAND)], 0x159, 14, 0x15B, step=True),
    0x15C: Clip([(101, 0, None)], 50, [Wave(26, RING, RIGHT_HAND), Swing(24, 30)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x145, 0x12, 20, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
LAUNCH, AWAY, SHOCK, HELD = 0x154, 0x159, 0x15B, 0x1A8  # his stock records: throws up, throws away, with a wave
ONE, TWICE = 0x19, 0x12                                 # power of a square with one swing and of each of two
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, 0x141, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=0x1E), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=0x1E),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=ONE), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=0x1E),
    0x146: Slot(0x146, 0x145, 0x1C, 0x146, power=ONE), 0x147: Slot(0x147, 0x146, 0x1C, 0x147, power=0x1E),
    0x148: Slot(0x148, 0x147, 0x14, 0x14B, power=TWICE), 0x151: Slot(0x151, 0x147, 0x18, 0x149, power=ONE),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=ONE), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1E),
    C2: Slot(C2, 0x140, 0xF, LAUNCH, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x155, True, power=0x28), C3_MORE: Slot(C3_MORE, C3, 0xE, AWAY, power=0x3C),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x20),
    C5: Slot(C5, 0x143, 0xF, 0x155, False, C5_END, power=0x28), C5_END: Slot(C5_END, None, 0xF, AWAY, power=0x32),
    C6: Slot(C6, 0x144, 0xF, SHOCK, power=0x3C),
    0x154: Slot(0x154, None, 0, LAUNCH, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x20), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x20),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x32),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x37),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x3C),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x41),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=8, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C5_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=4.0,                # units a frame
    way={0x14D: 0.65},
    go={C3_MORE: (20, 37, 4.0)})                        # the leap goes forward, not only up

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.9                                               # of the loop of the Musou, which then goes 5.6 units a frame
LOOP, LET_GO = (209, 0, 33, 33, WAY), (213, 0, 24, 28, WAY)
MOVESET = {
    0x15D: Move([(94, 0, 33, 44, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(214, 0, 70, 80, 1.5)], 0x15E, None, IDLE),
    0x163: Move([(96, 0, 1, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(95, 0, 29, 34, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(97, 0, 10, 14, 0)], 0x164, None, IDLE),
    0x166: Move([(113, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(112, 0, 26, 30, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(114, 0, 40, 52, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 4, 43, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(86, 6, 45, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(91, 8, 49, 45, 1), (0, 0, 24, 24, 0)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(87, 4, 20, 16, 1), (87, 20, 43, 47, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(104, 0, 24, 72, 1), (104, 24, 31, 12, 1), (104, 31, 71, 79, 1)], 0x17E, (0x17D, 16), IDLE, way=TRACK),
    0x17F: Move([(93, 0, 24, 39, 1), (93, 24, 30, 8, 1), (93, 30, 72, 54, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(91, 8, 22, 17, 1), (91, 22, 29, 6, 1), (103, 14, 35, 36, 1), (103, 35, 45, 8, 1), (103, 45, 72, 35, 1)],
                0x180, (0x17F, 46), IDLE, way=TRACK),
    # the clash is won: N2, C4
    0x192: Move([(87, 8, 14, 10, 1), (87, 14, 20, 6, 1), (106, 0, 31, 62, 1), (106, 31, 48, 14, 1), (106, 48, 86, 57, 1)],
                0x192, (0x1A0, 0), IDLE, way=TRACK),
    # before the stage; victory: the sword goes to his shoulder and stays there
    0x3B: Move([(0, 0, 30, 30, 0), (31, 0, 295, 180, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 185, 185, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(28, 0, 131, 131, 0)], 0x3C, None, 0x3D),
    # The long Musou: one lunge with a blow into the ground after the other while the button is held.  185-190 and 191 are a
    # ring, each to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185
    # begins in frame 24, where its loop begins: so every cut is the same pose
    0x185: Move([(208, 60, 100, 24, 1), LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    # the end: two swings on the run, then the last blow
    0x194: Move([(210, 0, 10, None, WAY), (211, 0, 45, None, 0.7)], 0x194),
    0x1C0: Move([(213, 0, 77, 92, WAY)], 0x1C0, (0x194, -1), IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(12, 24)], cut=40, power=30),
    0x15E: Act(hits=[Swing(23, 42), Wave(40, RING, RIGHT_HAND)]),
    0x161: Act(0x15E, hits=[Swing(23, 42), Wave(40, RING, RIGHT_HAND)]),
    0x162: Act(hits=[Swing(4, 12)]),
    0x164: Act(0x164, blend=5), 0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 7), Wave(3, SMALL, 1)], cut=42, blend=3),
    0x17B: Act(hits=[Swing(14, 24)], cut=60), 0x17C: Act(0x17B, hits=[Swing(14, 24)], cut=60),
    0x17D: Act(hits=[Swing(8, 16)], cut=16), 0x17E: Act(hits=[Swing(72, 86)]),
    0x17F: Act(hits=[Swing(38, 46)], cut=46), 0x180: Act(hits=[Swing(16, 23), Swing(59, 67)]),
    0x1A2: Act(0x192, hits=[Swing(9, 16), Swing(78, 92)], base=0x1A2, power=(50, 80)),
    0x185: Act(0x185, hits=[Swing(43, 53)], start=24, cut=57, power=30, base=0x186),
    **{s: Act(0x186, hits=[Swing(19, 29)], cut=33, power=30, base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x191, 0x185, [Swing(19, 29)], cut=33, power=30, base=0x190, parent=0x190),
    0x194: Act(hits=[Swing(13, 20), Swing(37, 44)], start=0, blend=0, power=(25, 25)),
    0x1C0: Act(hits=[Swing(40, 47), Wave(44, RING, RIGHT_HAND)], power=(60, 60)),
    0x181: Act(hits=[Swing(18, 25)], start=8, cut=36), 0x182: Act(hits=[Swing(14, 19)], cut=26),
    0x183: Act(hits=[Swing(12, 19)], cut=28),
    0x184: Act(hits=[Swing(42, 48), Swing(71, 80)], start=8),
    0x198: Act(0x198, hits=[Swing(11, 17), Swing(44, 49)], start=8, cut=54),
    0x199: Act(0x199, hits=[Swing(14, 20)], cut=32),
    0x19A: Act(0x184, hits=[Swing(42, 48), Swing(71, 80)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(98, 0, 0, LEAD_IN, 0), (98, 0, 7, 7, 0), (99, 0, 38, 38, 0)], 0x182: [(111, 14, 58, 46, 0)],
    0x183: [(111, 40, 60, 20, 0), (99, 21, 21, 8, 0), (99, 21, 38, 18, 0)],     # its cut is the pose in which 182 begins
    0x184: [(111, 0, 0, LEAD_IN, 0), (111, 0, 86, 106, 0)],
    0x198: [(99, 0, 0, LEAD_IN, 0), (99, 0, 20, 20, 0), (111, 14, 58, 46, 0)],
    0x199: [(111, 38, 60, 22, 0), (99, 0, 0, 26, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(104, 10), reaction=0x167, coarse=1.0, run_swing=([(99, 0, 38, 32, 0)], 3, 10),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 36), 0x183: (0x182, 26), 0x199: (0x198, 54)}, cleared=(), near=13, soles=True,
    # his clips that stay hold a halberd: the great sword lies in the right hand as in the stance
    regrip={'cues': {}, 'kinds': {}})
