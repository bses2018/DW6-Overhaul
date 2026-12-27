"""Dian Wei with the axe and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 12, has the reasons for the numbers.
All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
In some moves the axe leaves his hand, flies in circles and comes back: 93, 101-103, 108, 222.
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move, Walk
from moveset import HIPS, RIGHT_HAND, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'dianwei', 'axe'                         # folder under movesets/
TITLE = 'Axe (Dynasty Warriors 8)'
ABOUT = 'The axe of the older games again, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '01Teni', 'P01_Teni.g1m', 1
WEAPON = 1                                              # of Dynasty Warriors 8
COSTUME = 'base:709'                                    # whose skeleton his clips are for
# The first six squares need 204 frames in the source, 172 so, 166 in his own chain.  Stance, runs, falls: as they are.
# 107 has a long wind-up, 109 is a storm of a second, 101-103 are the axe that flies round him
SPEED = 1.2
OWN_SPEED = {**{k: 1.0 for k in range(86)}, 101: 1.5, 102: 1.5, 103: 1.5, 107: 1.5, 109: 1.6}
TWO = False
# Iron Axe, Beast Slayer, Royal Axe, and Roaring Axe as the mythic one: his last in the source
WEAPONS = (7029, 7031, 7032, 7033)
NAMES = (2405, 2407, 2408, 2409)
WEAPON_FLAGS, WEAPON_STYLE = 0, 4                       # one end, one hand
BOX = (-37.0, -8.0, -39.0, 184.0, 16.0, 91.0)

C2, C3, _, C5_END, C4, _, C5, C6 = range(0x1DF, 0x1E7)
SMALL, RING, GREAT, GREATEST = 51, 71, 50, 145          # stock rows of BulletData: rings on the ground
HIS = 79                                                # of his own stock Musou: 352

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(86, 0, None)], 23, [Swing(15, 21)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 20, [Swing(13, 19)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 23, [Swing(17, 22)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 24, [Swing(18, 23)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 32, [Swing(20, 27)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 50, [Swing(22, 35), Swing(36, 48)], 0x144, 6, 0x145),
    # The source ends here.  N2 again, his leap of C3, N5 and the blow of C6; in the highest rank N3 leads in, then N4, a leap
    # with the axe into the ground (219), a throw of the axe, which comes back (220 + 222; all three out of his Musou) and N3 again go
    # round and round.  151 and 14D end in the same frame of 88, and 89 goes on from there in the source
    0x146: Clip([(87, 0, None)], 20, [Swing(13, 19)], 0x145, 9, 0x146, step=True),
    0x147: Clip([(107, 0, None)], 38, [Swing(30, 36)], 0x146, 6, 0x147),
    0x148: Clip([(91, 0, None)], 32, [Swing(20, 27)], 0x147, 10, 0x148, step=True),
    0x149: Clip([(111, 0, None)], 48, [Swing(29, 33), Wave(32, RING, RIGHT_HAND)], 0x148, 6, 0x149),
    0x151: Clip([(88, 0, None)], 23, [Swing(17, 22)], 0x148, 10, 0x142, step=True),
    0x14C: Clip([(89, 0, 24), (219, 24, 44)], 44, [Swing(18, 23), Wave(39, SMALL, HIPS)], 0x151, 6, 0x14C),
    0x14D: Clip([(220, 2, 12), (222, 0, None), (88, 4, None)], 55, [Swing(16, 32), Wave(52, HIS, HIPS)], 0x14C, 8, 0x142),
    # triangle after a square hit
    C2: Clip([(106, 0, None)], 38, [Swing(20, 28)], 0x140, 6, 0x154),
    C3: Clip([(107, 0, None)], 44, [Swing(30, 37)], 0x141, 6, 0x155),
    C4: Clip([(108, 0, None)], 56, [Swing(23, 36), Swing(37, 50)], 0x142, 6, 0x159),
    C5: Clip([(109, 0, 46)], 46, [Swing(20, 32), Swing(33, 45)], 0x143, 6, 0x14C, True),
    C5_END: Clip([(110, 0, None)], 34, [Swing(4, 9), Wave(8, RING, RIGHT_HAND)], C5, 6, 0x15B),
    C6: Clip([(111, 0, None)], 52, [Swing(29, 33), Wave(32, GREAT, RIGHT_HAND)], 0x144, 6, 0x15B),
    # triangle alone: C2, C4, C3, the storm of C5 and its end one after the other; held: the axe flies round him
    0x154: Clip([(106, 0, None)], 38, [Swing(20, 28)], 'windup', 12, 0x154, step=True),
    0x155: Clip([(108, 4, None)], 56, [Swing(19, 32), Swing(33, 46)], 0x154, 12, 0x159, step=True),
    0x157: Clip([(107, 4, None)], 46, [Swing(26, 33)], 0x155, 12, 0x155, step=True),
    0x159: Clip([(109, 0, None)], 46, [Swing(20, 32), Swing(33, 45)], 0x157, 12, 0x159, step=True),
    0x15B: Clip([(110, 0, None)], 34, [Swing(4, 9), Wave(8, GREATEST, RIGHT_HAND)], 0x159, 6, 0x15B),
    0x15C: Clip([(101, 8, None), (102, 0, None), (103, 0, None)], 70, [Swing(11, 37), Swing(38, 67)], 'windup', 8, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x12, 22, 0), 0x150: Link(0x149, 0x14, 22, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
LAUNCH, HARD, AWAY, SHOCK, HELD = 0x154, 0x155, 0x159, 0x15B, 0x15C     # his stock records: throws up, down, away, with a wave
ONE, TWICE = 0x20, 0x14                                 # power of a square with one swing (his own) and of each of two
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, 0x141, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=ONE),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=ONE), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=TWICE),
    0x146: Slot(0x146, 0x145, 0x1E, 0x146, power=ONE), 0x147: Slot(0x147, 0x146, 0x1E, 0x147, power=ONE),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148, power=ONE), 0x149: Slot(0x149, 0x148, 0x14, 0x149, power=ONE),
    0x151: Slot(0x151, 0x148, 0x18, 0x148, power=ONE),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x1D), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1D),
    C2: Slot(C2, 0x140, 0xF, LAUNCH, power=0x32), C3: Slot(C3, 0x141, 0xF, HARD, power=0x37),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x23),
    C5: Slot(C5, 0x143, 0xF, 0x144, False, C5_END, power=0x19), C5_END: Slot(C5_END, None, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, SHOCK, power=0x3C),
    0x154: Slot(0x154, None, 0, LAUNCH, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, AWAY, square=False, power=0x20), 0x156: Slot(0x155, 0x154, 0xE, 0x144, True, power=0x20),
    0x157: Slot(0x157, 0x156, 2, HARD, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, HARD, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x20), 0x15A: Slot(0x159, 0x158, 8, 0x144, True, power=0x20),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x37),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x3C),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x41),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x46),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=8, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C5_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    # The end of his held attack and of his Musou.  1C3 has to be empty: the exe starts an effect of his flail with it
    cleared=(0x1C2, 0x1C3, 0x1C4, 0x1C5, 0x1C6, 0x1C7, 0x1C8),
    waves=True, link_steps=True, stiff=True, no_joints=True, unwind=True,
    stride=4.0,                                         # units a frame; his own chain has 2.4
    on_foot={0x155},                                    # the hop into it is no leap: longer steps here too
    far={0x154: 330, 0x155: 520, 0x157: 640, 0x159: 580},  # triangle alone: his own go 365, 679, 718, 709
    way={0x147: 0.5, 0x14D: 0.6})                       # his leap would carry him 550 units in the middle of the chain, and
                                                        # the throw 400 in every round

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.9                                               # of the loop of the Musou, which then goes 5.5 units a frame
LOOP, LET_GO, THROW = (219, 0, 54, 54, WAY), (220, 0, 12, 12, WAY), (222, 0, 25, 25, .6)
NEXT = LET_GO, (222, 0, 12, 12, .6)                      # behind a cut: what comes when the button is let go
MOVESET = {
    0x15D: Move([(94, 0, 47, 49, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(225, 0, 84, 84, 1)], 0x15E, None, IDLE),
    0x163: Move([(96, 0, 1, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(95, 0, 0, 5, 0), (95, 0, 25, 30, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(97, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(114, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(113, 0, 25, 26, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(115, 0, 50, 52, .5)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(86, 4, 45, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 8, 40, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(91, 10, 50, 50, 1), (0, 0, 28, 28, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where that of the flail did
    0x17D: Move([(86, 0, 17, 28, 1), (86, 17, 45, 51, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(88, 6, 20, 26, 1), (88, 20, 26, 8, 1), (111, 10, 31, 52, 1), (111, 31, 82, 73, 1)], 0x17E, (0x17D, 33), IDLE,
                way=TRACK),
    0x17F: Move([(87, 2, 16, 38, 1), (87, 16, 22, 8, 1), (87, 22, 40, 53, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(107, 4, 32, 39, 1), (107, 32, 38, 9, 1), (107, 38, 65, 85, 1)], 0x180, (0x17F, 47), IDLE, way=TRACK),
    0x192: Move([(106, 8, 22, 48, 1), (106, 22, 30, 7, 1), (106, 30, 64, 45, 1)], 0x192, (0x1A0, 0), IDLE, way=TRACK),
    # before the stage; victory: he walks in, lifts the axe over his head and puts it on his shoulder
    0x3B: Move([(0, 0, 30, 30, 0), (31, 0, 295, 180, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 81, 81, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 40, 40, 0), Walk(48), (31, 0, 295, 295, 0), (28, 0, 141, 141, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: two blows into the ground on the run, again and again while the button is held.  185-18E and 191 are a
    # ring, each to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185
    # begins in frame 14, where its loop begins: so every cut is the same pose
    0x185: Move([(218, 103, 117, 14, 1), LOOP, *NEXT], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, *NEXT], 0x15E, None, IDLE),
    0x191: Move([LOOP, *NEXT], 0x15E, None, IDLE),
    # the end: the axe flies out twice, then two blows into the ground
    0x194: Move([LET_GO, THROW, THROW], 0x194),
    0x1C0: Move([(223, 0, 40, 40, WAY)], 0x1C0, None, None, after=0x194),
    0x1C1: Move([(223, 40, 74, 34, WAY), (224, 0, 25, 40, WAY)], 0x1C0, None, IDLE, after=0x1C0),
}
ACTS = {
    0x15D: Act(hits=[Swing(14, 28)], cut=44, power=30),
    0x15E: Act(hits=[Swing(14, 34), Wave(29, RING, HIPS)], cut=74),
    0x161: Act(0x15E, hits=[Swing(14, 34), Wave(29, RING, HIPS)], cut=74),
    0x162: Act(hits=[Swing(5, 13)]),
    0x164: Act(0x164, blend=5), 0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 7), Wave(3, SMALL, RIGHT_HAND)], cut=42, blend=3),
    0x17B: Act(hits=[Swing(11, 19)], cut=60), 0x17C: Act(0x17B, hits=[Swing(11, 19)], cut=60),
    0x17D: Act(hits=[Swing(26, 33)]), 0x17E: Act(hits=[Swing(24, 31), Swing(83, 90)]),
    0x17F: Act(hits=[Swing(36, 46)]), 0x180: Act(hits=[Swing(36, 47)]),
    0x1A2: Act(0x192, hits=[Swing(44, 53)], base=0x1A2),
    0x185: Act(0x185, hits=[Swing(25, 35), Swing(51, 59)], start=14, cut=68, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=[Swing(11, 21), Swing(37, 45)], cut=54, power=(25, 25), base=s) for s in range(0x186, 0x18F)},
    0x191: Act(0x191, 0x185, [Swing(11, 21), Swing(37, 45)], cut=54, power=(25, 25), base=0x18E, parent=0x18E),
    0x194: Act(next=0x1C0, hits=[Swing(18, 35), Swing(43, 60)], start=0, blend=0, power=(25, 25)),
    0x1C0: Act(next=0x1C1, hits=[Swing(19, 25), Wave(21, RING, RIGHT_HAND)], blend=0, power=(30, 30)),
    0x1C1: Act(0x1C1, 0, hits=[Swing(24, 30), Wave(27, GREATEST, RIGHT_HAND)], blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(18, 30)], start=8, cut=37), 0x182: Act(hits=[Swing(6, 15)], cut=22),
    0x183: Act(hits=[Swing(4, 14)], cut=22),
    0x184: Act(hits=[Swing(36, 48), Swing(62, 71)], start=8, blend=8),      # his own comes without a blend
    0x198: Act(0x198, hits=[Swing(12, 22), Swing(36, 46)], start=8, cut=52),
    0x199: Act(0x199, hits=[Swing(4, 14), Swing(28, 38)], cut=44),
    0x19A: Act(0x184, hits=[Swing(36, 48), Swing(62, 71)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(98, 0, 0, LEAD_IN, 0), (98, 0, 7, 7, 0), (99, 0, 35, 35, 0)], 0x182: [(100, 0, 35, 35, 0)],
    0x183: [(99, 0, 35, 35, 0)],
    0x184: [(112, 0, 0, LEAD_IN, 0), (112, 0, 104, 104, 0)],
    0x198: [(99, 0, 0, LEAD_IN, 0), (99, 0, 22, 22, 0), (100, 0, 35, 35, 0)],
    0x199: [(99, 0, 22, 22, 0), (100, 0, 35, 35, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(86, 9), reaction=0x162, coarse=1.0, run_swing=([(100, 0, 35, 32, 0)], 7, 15),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 37), 0x183: (0x182, 22), 0x199: (0x198, 52)},
    cleared=(), near=20, soles=True, to_saddle=(0x50,), to_stance=(0x169,),
    # His clips that stay hold a flail: the axe lies in the right hand as in the stance, with the swing (cue) and the hits
    # of Xu Huang's axe.  No chain (0xF0)
    regrip={'cues': {2: 1, 0xF0: 0xFF}, 'kinds': {8: 4, 9: 5}})
