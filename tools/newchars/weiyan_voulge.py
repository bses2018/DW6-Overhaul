"""Wei Yan with the double voulge and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 8, has the reasons for the numbers.
All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move, Stand, Walk, sway
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'weiyan', 'voulge'                       # folder under movesets/
TITLE = 'Double Voulge (Dynasty Warriors 8)'
ABOUT = 'His pole with a blade at each end, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '32Gien', 'N32_Gien.g1m', 32
WEAPON = 32                                             # of Dynasty Warriors 8
COSTUME = 'base:807'                                    # whose skeleton his clips are for
# The first five squares need 143 frames in the source, 130 so, 139 in his own chain.  Falls, throws, horse: as they are.
# 108 to 111 are short enough already
SPEED = 1.1
OWN_SPEED = {**{k: 1.0 for k in range(86)}, 108: 1.0, 109: 1.0, 110: 1.0, 111: 1.0}
TWO = False
# Curved Voulge, Master Voulge, Sky Voulge, and Hellish Voulge as the mythic one.  Not used: 7248, Wicked Voulge
WEAPONS = (7245, 7246, 7247, 7249)
NAMES = (2560, 2561, 2562, 2564)
WEAPON_FLAGS, WEAPON_STYLE = 2, 4                       # two ends, one hand
BOX = (-122.0, -5.0, -19.0, 287.0, 10.0, 38.0)

C2, C3, C3_TWO, C3_END, C6_END, C4, C5, C6 = range(0x1DF, 0x1E7)
# Stock rows: rings of 180, 252 and 304, and one of 425
SMALL, RING, GREAT, GREATEST = 49, 71, 50, 145
HIS_FLIGHT = 164                                        # of his stock held attack: 260 wide, flies 400

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(86, 0, None)], 22, [Swing(11, 17)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 28, [Swing(15, 23)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 25, [Swing(12, 18)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 25, [Swing(14, 21)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 30, [Swing(15, 26)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 47, [Swing(7, 17), Swing(33, 42)], 0x144, 6, 0x145),
    # The source ends here.  His third triangle attack is three turning steps that lead into one another without a seam
    # (108, 109, 110) and a last blow (111): they go on from the end of N6.  In the highest rank two of them and two moves of his
    # Musou (212, a leap; 214, a lunge) go round and round; 109 follows 108, and 214 follows 212, without a seam.  151 and 14D
    # end in the same frame of 108, so 14C fits behind both
    0x146: Clip([(108, 0, None)], 21, [Swing(12, 18)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(109, 0, None)], 23, [Swing(11, 21)], 0x146, 6, 0x147),
    0x148: Clip([(110, 0, None), (111, 0, None)], 53, [Swing(12, 19), Swing(43, 50)], 0x147, 6, 0x148),
    0x151: Clip([(108, 0, None)], 21, [Swing(10, 17)], 0x147, 6, 0x149),
    0x14C: Clip([(109, 0, None), (212, 4, None)], 52, [Swing(11, 21), Wave(47, RING, HIPS)], 0x151, 6, 0x147),
    0x14D: Clip([(214, 4, 34), (108, 4, None)], 46, [Wave(26, HIS_FLIGHT, HIPS), Swing(36, 43)], 0x14C, 6, 0x146),
    # triangle after a square hit
    C2: Clip([(107, 0, None)], 34, [Swing(20, 27)], 0x140, 6, 0x154),
    C3: Clip([(108, 0, None)], 21, [Swing(10, 17)], 0x141, 6, 0x144),
    C3_TWO: Clip([(109, 0, None)], 23, [Swing(11, 21)], C3, 6, 0x144),
    C3_END: Clip([(110, 0, None), (111, 0, None)], 56, [Swing(12, 19), Swing(43, 50)], C3_TWO, 6, 0x157),
    C4: Clip([(112, 0, None)], 50, [Swing(14, 28), Wave(30, RING, HIPS)], 0x142, 6, 0x155),
    C5: Clip([(113, 0, None)], 64, [Swing(32, 44), Swing(46, 60)], 0x143, 6, 0x15B),
    C6: Clip([(114, 0, None)], 72, [Wave(17, RING, HIPS), Swing(34, 54)], 0x144, 6, 0x144, True),
    C6_END: Clip([(115, 0, None)], 38, [Swing(12, 18), Wave(15, GREAT, HIPS)], C6, 6, 0x15B),
    # triangle alone: C2, C4, C5, the first half of C6 one after the other, then C1; held: C1
    0x154: Clip([(107, 9, None)], 28, [Swing(11, 18)], 'windup', 9, 0x154),
    0x155: Clip([(112, 8, None)], 42, [Swing(8, 20), Wave(22, RING, HIPS)], 0x154, 12, 0x155),
    0x157: Clip([(113, 14, None)], 50, [Swing(18, 30), Swing(32, 46)], 0x155, 12, 0x157),
    0x159: Clip([(114, 0, None)], 60, [Wave(17, RING, HIPS), Swing(34, 54)], 0x157, 12, 0x159),
    0x15B: Clip([(106, 0, None)], 54, [Swing(27, 34), Wave(34, GREATEST, HIPS)], 0x159, 12, 0x15B),
    0x15C: Clip([(106, 4, None)], 50, [Swing(23, 30), Wave(30, RING, HIPS)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x145, 0x12, 20, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
PLAIN = 0x141                                           # his stock record of a hit in the chain
UP, AWAY, SHOCK = 0x15A, 0x15C, 0x15B                   # throws up, throws away, with a wave
ONE, TWICE = 0x19, 0x11                                 # power of a square with one swing and of each of two
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=ONE),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=ONE), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=TWICE),
    0x146: Slot(0x146, 0x145, 0x1C, 0x147, power=ONE), 0x147: Slot(0x147, 0x146, 0x1C, 0x148, power=ONE),
    0x148: Slot(0x148, 0x147, 0x14, 0x14A, power=TWICE), 0x151: Slot(0x151, 0x147, 0x18, 0x149, power=ONE),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x1C), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1E),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x145, True, power=0x19), C3_TWO: Slot(C3_TWO, C3, 0xE, 0x145, True, power=0x19),
    C3_END: Slot(C3_END, C3_TWO, 0xC, AWAY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x28), C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x28),
    C6: Slot(C6, 0x144, 0xF, 0x145, False, C6_END, power=0x19), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x28), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x28),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, 0x159, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x32),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x37, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1A8, square=False, power=0x41, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_TWO, C3_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C3, 0x1C4, 0x1C5, 0x1C6),               # hits with which his own chain begins again
    plain_links=True, waves=True, link_steps=True, stiff=True, stride=4.0,       # units a frame; the source has 4.3
    way={0x14C: 0.8})                                   # the leap would take him past the enemies he fights

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.38                                              # of the loop of the Musou, which runs 15 units a frame; stock 4 to 6
LOOP, LET_GO = (215, 0, 50, 50, WAY), (213, 16, 0, 18, 0)       # out of the crouch, the way he came
MOVESET = {
    0x15D: Move([(94, 0, 7, 7, 1), (96, 0, 48, 48, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(126, 0, 70, 78, 1)], 0x15E, None, IDLE),
    0x15F: Move([(103, 0, 38, 38, 0.5), (104, 0, 18, 18, 1), (105, 8, 34, 26, 1)], 0x15F, (0x15E, 44), IDLE),
    0x163: Move([(98, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(97, 0, 32, 34, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(99, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(118, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(117, 0, 33, 32, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(119, 0, 49, 56, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(86, 3, 39, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 5, 46, 49, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(91, 5, 46, 52, 1), Stand(28)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(86, 4, 22, 18, 1), (86, 22, 39, 49, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(107, 0, 20, 49, 1), (107, 20, 28, 12, 1), (107, 28, 34, 8, 1)], 0x17E, (0x17D, 17), None, way=TRACK),
    0x1C2: Move([(91, 6, 15, 19, 1), (91, 15, 30, 16, 1), (91, 30, 46, 45, 1), Stand(40)], 0x1C2, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(88, 0, 12, 46, 1), (88, 12, 19, 8, 1), (88, 19, 44, 56, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(113, 0, 34, 50, 0), (113, 34, 60, 49, 0)], 0x180, (0x17F, 45), None, way=TRACK),
    0x1C0: Move([(107, 9, 20, 24, 1), (107, 20, 27, 7, 1), (107, 27, 68, 40, 1)], 0x1C0, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: N1, the end of N6, then the first half of C6
    0x192: Move([(86, 5, 11, 6, 1), (86, 11, 22, 14, 1), (93, 15, 33, 24, 1), (93, 33, 44, 9, 1), (93, 44, 60, 36, 1)],
                0x192, (0x1A0, 0), None, way=TRACK),
    0x1C1: Move([(114, 0, 14, 15, 1), (114, 14, 50, 60, 1), (114, 50, 72, 25, 1), (115, 30, 63, 30, 1)], 0x1C1, (0x192, -1), IDLE,
                way=TRACK),
    # before the stage: C1.  Victory: he walks in, lifts the weapon over his head with both hands and stays so
    0x3B: Move([Stand(30), (106, 0, 74, 80, 0), Stand(30)], 0x3B, None, IDLE),
    0x3D: Move(sway(210, 74, 90, 50), 0x3D, None, None, loop=True),
    0x3C: Move([Stand(140), Walk(128), (210, 0, 74, 80, 0), *sway(210, 74, 90, 50)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he turns over and over, on his hands and with the weapon, while the button is held.  185-18F and 191 are
    # a ring, each to its cut; when the button or the gauge ends, the cut leads into 194.  Every cut is the same pose
    0x185: Move([(210, 112, 136, 22, 1), (211, 0, 17, 14, 1), (213, 0, 16, 14, 1), LOOP, LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    # the end: a long thrust, he winds up, and one step with the last blow
    0x194: Move([(213, 16, 0, 12, 0), (214, 0, 34, 34, WAY)], 0x194),
    0x1CA: Move([(217, 0, 45, 24, 1), (217, 45, 114, 69, 0.8)], 0x1CA, None, IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(8, 30)], cut=44, power=30),
    0x15E: Act(hits=[Swing(22, 29), Wave(31, RING, HIPS)], follow=44, cut=68),
    0x15F: Act(hits=[Swing(16, 34), Swing(38, 48)], cut=66),
    0x161: Act(0x15E, hits=[Swing(22, 29), Wave(31, RING, HIPS)], cut=68),
    0x162: Act(hits=[Swing(1, 14)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 6), Wave(3, SMALL, HIPS)], cut=48, blend=3),
    0x17B: Act(hits=[Swing(12, 26)], cut=66), 0x17C: Act(0x17B, hits=[Swing(12, 26)], cut=66),
    0x17D: Act(hits=[Swing(7, 14)]), 0x17E: Act(hits=[Swing(49, 58)]), 0x1C2: Act(hits=[Swing(19, 30)]),
    0x17F: Act(hits=[Swing(46, 53)]), 0x1C0: Act(hits=[Swing(24, 31)]),
    0x1A2: Act(0x192, hits=[Swing(5, 12), Swing(44, 52)]), 0x1C1: Act(hits=[Wave(18, RING, HIPS), Swing(66, 77)]),
    0x185: Act(0x185, hits=[Swing(58, 74), Swing(80, 96)], start=50, cut=100, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=[Swing(8, 24), Swing(30, 46)], cut=50, power=(25, 25), base=s) for s in range(0x186, 0x190)},
    0x191: Act(0x191, hits=[Swing(8, 24), Swing(30, 46)], cut=50, power=(25, 25)),
    0x194: Act(next=0x1CA, hits=[Swing(14, 22), Swing(38, 46)], start=0, blend=0, power=(25, 25)),
    0x1CA: Act(hits=[Swing(29, 36), Wave(34, GREATEST, HIPS)], power=(50, 60), parent=0x1FF),
    0x181: Act(hits=[Swing(28, 38)], start=8, cut=44), 0x182: Act(hits=[Swing(13, 22)], cut=29),
    0x183: Act(hits=[Swing(14, 22)], cut=29),
    0x184: Act(hits=[Swing(37, 45), Swing(60, 68)], start=8),
    0x198: Act(0x198, hits=[Swing(22, 31), Swing(47, 56)], start=8, cut=59),
    0x199: Act(0x199, hits=[Swing(14, 23), Swing(39, 48)], cut=51),
    0x19A: Act(0x184, hits=[Swing(37, 45), Swing(60, 68)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(100, 0, 0, LEAD_IN, 0), (100, 0, 10, 7, 0), (101, 0, 50, 45, 0)], 0x182: [(102, 0, 39, 39, 0)],
    0x183: [(101, 0, 50, 45, 0)],
    0x184: [(116, 0, 0, LEAD_IN, 0), (116, 0, 95, 95, 0)],
    0x198: [(101, 0, 0, LEAD_IN, 0), (101, 0, 30, 27, 0), (102, 0, 27, 24, 0), (102, 27, 39, 15, 0)],
    0x199: [(101, 0, 30, 27, 0), (102, 0, 27, 24, 0), (102, 27, 39, 15, 0)],
}
FULL = SimpleNamespace(
    # In Dynasty Warriors 8 he stands and runs with the pole behind him, in one hand.  In his own stance both hands hold it in
    # front of him, and his stock clips hold the new weapon as well as the old one: they have the same shaft
    own_stance=True,
    windup=(107, 9), reaction=0x15C, coarse=1.0, run_swing=([(102, 0, 39, 32, 0)], 11, 18),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 44), 0x183: (0x182, 29), 0x199: (0x198, 59)},
    # The swing to his left goes 143 to 168 above the ground, over everybody there: he leans to that side
    lean={0x181: [(14, 0), (26, 14), (38, 14), (46, 0)], 0x183: [(4, 0), (12, 14), (22, 14), (30, 0)],
          0x198: [(10, 0), (20, 14), (31, 14), (40, 0)], 0x199: [(3, 0), (12, 14), (23, 14), (32, 0)]},
    cleared=(0x1C7, 0x1C8, 0x1C9), near=10, to_saddle=(0x50,),
    # his attacks that stay are those of a club: here with the swing and the hit of a blade
    regrip={'cues': {2: 1, 8: 1}, 'kinds': {8: 0}})
