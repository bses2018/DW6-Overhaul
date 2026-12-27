"""Ling Tong with the nunchaku and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His staff in three pieces from DW6 Special stays the default.  docs/re/moveset_sets.md, section 21.
Body, outfits, voice and numbers stay his own.  His file is that of Guan Ping with other powers: the same clips, chain and records.
One weapon of two sticks on a chain, and the only one of Dynasty Warriors 8 that has clips of its own beside those of the body
(CHAIN_CLIPS).  The stick in his hand is what the moves are made with; when they are written, the stick that flies becomes the
weapon, so that the hit box and the light of the game are there, and the other one hangs on it (retarget.Host.free_end).
Many of his blows are kicks: Swing(first, last, FOOT_R) or FOOT_L.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, IDLE, LEAD_IN, LEVEL, SCALE, FIT, TRACK, WHOLE, Act, Move, Walk
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'lingtong', 'nunchaku'                   # folder under movesets/
TITLE = 'Nunchaku (Dynasty Warriors 8)'
ABOUT = 'Two sticks on a chain, fast blows and high kicks, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '27Ryoutou', 'N27_Ryoutou.g1m', 27
WEAPON = 60                                             # of Dynasty Warriors 8
COSTUME = 'base:792'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {91: 1.3, 100: 1.3, 108: 1.1, 111: 1.6, 215: 1.3, 220: 1.7, 221: 1.2, 222: 1.3, 224: 1.4}
TWO = False
# Wood Nunchaku, Rising Phoenix, Crimson Wave, and Storm Wave as the mythic one.  Not used: 7397, Iron Nunchaku
WEAPONS = (7396, 7398, 7399, 7400)
NAMES = (2700, 2702, 2703, 2704)
WEAPON_FLAGS, WEAPON_STYLE = 0, 4                       # one end, one hand
BOX = (-14.0, -17.0, -17.0, 92.0, 34.0, 34.0)           # of the stick that flies: it is 50 long and begins at the chain
# clip of the body: clip of the weapon that runs beside it; None: that of the stance, for all others
CHAIN_CLIPS = {None: 131, 36: 143, 41: 144, 76: 145, 127: 176, 128: 177, 129: 176, 130: 177, **{k: k + 122 for k in range(10, 21)},
               **{k: k + 59 for k in range(87, 113)}, **{k: k + 58 for k in range(114, 118)}, **{k: k + 60 for k in range(118, 127)},
               **{200 + k: 216 + k for k in range(14, 22)}, 222: 229, 223: 238, 224: 239}
FOOT_R, FOOT_L = 13, 12                                 # hit types of the feet, for his kicks

C2, C2_END, C3, C4, C4_END, C5, C5_END, C6, C6_TWO, C6_END = range(0x1DF, 0x1E9)
# Stock rows: rings of 180, 252 and 304, one of 425, and one of 475 that looks like the second
SMALL, RING, GREAT, GREATEST, WIDEST = 49, 71, 50, 145, 53
FLIES = 129                                             # flies through everybody: 150 wide, 800 far
HAND_WEAPON = 5                                         # hit type at which it starts

CLIPS = {
    # square chain: N1-N6
    0x140: Clip([(87, 0, None)], 23, [Swing(10, 18)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 22, [Swing(10, 16)], 0x140, 6, 0x141),
    0x142: Clip([(89, 0, None)], 21, [Swing(8, 14)], 0x141, 6, 0x142),
    0x143: Clip([(90, 0, None)], 25, [Swing(9, 17)], 0x142, 6, 0x143),
    0x144: Clip([(92, 0, None)], 22, [Swing(8, 15)], 0x143, 6, 0x144),
    0x145: Clip([(94, 0, None)], 31, [Swing(18, 25)], 0x144, 6, 0x145),
    # the long ends of the source's N4 and N5, then his attack out of the run in two halves, a kick, and the way into his Musou
    0x146: Clip([(93, 0, None)], 39, [Swing(16, 22), Swing(30, 36)], 0x145, 6, 0x146, step=True),
    0x147: Clip([(91, 0, None)], 36, [Swing(11, 22)], 0x146, 6, 0x147, step=True),
    0x148: Clip([(95, 8, 44)], 36, [Swing(16, 28)], 0x147, 6, 0x148, step=True),
    0x149: Clip([(95, 44, None)], 30, [Swing(12, 24)], 0x148, 4, 0x149),
    0x14A: Clip([(207, 6, None)], 30, [Swing(15, 24, FOOT_R)], 0x149, 6, 0x14A, step=True),
    0x14B: Clip([(218, 0, None)], 39, [Swing(13, 19), Swing(30, 36)], 0x14A, 6, 0x14B, step=True),
    # The highest rank, without end: the end of his Musou, whose clips lead into one another without a seam.  A blow and a spin
    # kick lead in; then he lets the sticks whirl around him and kicks, leaps in a high somersault and strikes the ground, and
    # the spin kick again.  151 and 14D end in the same frame of 219, so 14C fits behind both
    0x151: Clip([(219, 0, None)], 49, [Swing(11, 17), Swing(33, 39, FOOT_R)], 0x14B, 4, 0x14B),
    0x14C: Clip([(220, 0, None), (221, 0, 20)], 65, [Swing(3, 40), Wave(56, RING, HIPS)], 0x151, 4, 0x14C),
    0x14D: Clip([(224, 34, 82), (219, 12, None)], 85, [Wave(38, GREAT, HIPS), Swing(69, 75, FOOT_R)], 0x14C, 6, 0x14D, step=True),
    # triangle after a square hit
    C2: Clip([(103, 0, 40)], 40, [Swing(18, 24), Swing(28, 34)], 0x140, 6, 0x154, True),
    C2_END: Clip([(104, 0, None)], 36, [Swing(12, 20)], C2, 5, 0x154),
    C3: Clip([(105, 0, None)], 48, [Swing(20, 24), Swing(32, 37)], 0x141, 6, 0x155),
    C4: Clip([(106, 0, 40)], 40, [Swing(29, 34, FOOT_R)], 0x142, 6, 0x144, True),
    C4_END: Clip([(107, 0, None)], 44, [Swing(16, 27), Wave(26, SMALL, HIPS)], C4, 6, 0x159),
    C5: Clip([(108, 0, 38)], 38, [Swing(24, 31, FOOT_R)], 0x143, 6, 0x144, True),
    C5_END: Clip([(109, 0, None)], 38, [Swing(12, 19), Wave(14, FLIES, HAND_WEAPON)], C5, 6, 0x159),
    C6: Clip([(110, 0, 32)], 32, [Swing(21, 29, FOOT_R)], 0x144, 6, 0x144, True),
    C6_TWO: Clip([(111, 0, None)], 53, [Swing(15, 44), Swing(45, 50)], C6, 5, 0x144, True),
    C6_END: Clip([(112, 0, None)], 56, [Swing(33, 44, FOOT_R), Wave(38, WIDEST, HIPS)], C6_TWO, 5, 0x15B),
    # triangle alone: C1, the turn of C7, two kicks, a slide with a high kick, two flying kicks; held: the leap at the end of C7
    0x154: Clip([(101, 0, None)], 50, [Swing(21, 33), Swing(38, 48)], 'windup', 6, 0x154),
    0x155: Clip([(114, 0, None)], 44, [Swing(22, 40)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(208, 0, None)], 60, [Swing(34, 40, FOOT_R), Swing(52, 58, FOOT_R)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(107, 0, None)], 48, [Swing(16, 27), Wave(26, SMALL, HIPS)], 0x157, 8, 0x159, step=True),
    0x15B: Clip([(222, 0, None)], 66, [Swing(29, 58, FOOT_R), Wave(46, GREAT, HIPS)], 0x159, 8, 0x15B, step=True),
    0x15C: Clip([(115, 0, None)], 56, [Swing(18, 30), Wave(40, RING, HIPS)], 'windup', 8, 0x15C),
}
# his own chain has the same lengths: 4, 8, 12 hits, and no end in rank 4
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x1A8       # his stock records: what the hit does to the other
TWICE = 0x19                                            # power of each of two blows
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1F, 0x145),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146, power=TWICE), 0x147: Slot(0x147, 0x146, 0x1F, 0x147, power=0x23),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148, power=0x23), 0x149: Slot(0x149, 0x148, 0x1F, 0x149, power=0x1E),
    0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A, power=0x1E),
    0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14B, power=TWICE),
    0x151: Slot(0x151, 0x14B, 0x18, 0x14B, power=0x1E),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x2D), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x2D),
    C2: Slot(C2, 0x140, 0xF, 0x144, False, C2_END, power=0x14), C2_END: Slot(C2_END, None, 0xF, UP, power=0x28),
    C3: Slot(C3, 0x141, 0xF, FLURRY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=0x1E), C4_END: Slot(C4_END, None, 0xF, AWAY, power=0x28),
    C5: Slot(C5, 0x143, 0xF, 0x144, False, C5_END, power=0x1E), C5_END: Slot(C5_END, None, 0xF, AWAY, power=0x32),
    C6: Slot(C6, 0x144, 0xF, 0x144, False, C6_TWO, power=0x1E), C6_TWO: Slot(C6_TWO, None, 0xF, 0x144, False, C6_END, power=0x1E),
    C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x1E),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=6, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_END, C4_END, C5_END, C6_TWO, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    between={0x14D: 12})                                # out of the crouch into the turn

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws
WAY = 0.55                                              # of the loop of the Musou, which runs 10.3 units a frame; stock 4 to 6
LOOP, LET_GO = (215, 0, 45, 45, WAY), (215, 0, 20, 20, WAY)
MOVESET = {
    0x15D: Move([(95, 8, 56, 48, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(223, 0, 91, 91, 1)], 0x15E, None, IDLE),                  # the slide with a high kick
    0x163: Move([(97, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(96, 6, 41, 32, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(98, 0, 9, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(119, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(118, 12, 52, 36, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(120, 0, 48, 46, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 0, 37, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 0, 37, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(88, 2, 37, 40, 1), (0, 0, 29, 29, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1, then C2 throws him up
    0x17D: Move([(87, 0, 10, 8, 1), (87, 10, 18, 8, 1), (87, 18, 37, 47, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(103, 0, 40, 60, 1), (104, 0, 12, 15, 1), (104, 12, 20, 11, 1), (104, 20, 59, 77, 1)], 0x17E, (0x17D, 16), IDLE, way=TRACK),
    # the second: the kick of C4, N5, then the wide blow of C5
    0x17F: Move([(106, 0, 29, 39, 1), (106, 29, 33, 7, 1), (106, 33, 55, 55, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(92, 0, 6, 17, 1), (92, 6, 14, 6, 1), (109, 0, 12, 36, 1), (109, 12, 18, 6, 1), (109, 18, 55, 37, 1)],
                0x180, (0x17F, 46), IDLE, way=TRACK),
    # the clash is won: N3, then the spin kick of C6
    0x192: Move([(89, 0, 6, 10, 1), (89, 6, 12, 5, 1), (112, 0, 33, 66, 1), (112, 33, 44, 7, 1), (112, 44, 83, 61, 1)],
                0x192, (0x1A0, 0), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: his fall, which 42 leads into
    # before the stage: the clip that begins his Musou in the source; victory: he walks in and stands with the sticks at his side
    0x3B: Move([(0, 0, 20, 20, 0), (214, 0, 95, 95, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), Walk(50), (28, 0, 41, 41, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he runs on with one flying kick after the other while the button is held.  185-190 and 191 are a ring, each
    # to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(214, 118, 141, 20, 1), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: two blows, a blow and a spin kick, then the whirl of the sticks and a last kick
    0x194: Move([(216, 0, 13, 13, 1), (218, 0, 39, 39, 1)], 0x194),
    0x1CB: Move([(219, 0, 49, 49, 1)], 0x194, None, None, after=0x194),
    0x1C0: Move([(220, 0, 47, 47, 1), (221, 0, 85, 85, 1)], 0x1C0, None, IDLE, after=0x1CB),
}
KICKS = [Swing(21, 30, FOOT_R), Swing(31, 37, FOOT_L)]
ACTS = {
    0x15D: Act(hits=[Swing(16, 28)], cut=38),
    0x15E: Act(hits=[Swing(6, 20, FOOT_R), Wave(33, RING, HIPS)], cut=60),
    0x161: Act(0x15E, hits=[Swing(6, 20, FOOT_R), Wave(33, GREAT, HIPS)], cut=60),
    0x162: Act(hits=[Swing(5, 16)]),
    0x164: Act(0x164, blend=5), 0x165: Act(0x165, next=0x166, hits=[Swing(13, 31)]), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Wave(3, SMALL, HIPS)], cut=38, blend=3),
    0x17B: Act(hits=[Swing(9, 16)], cut=59), 0x17C: Act(0x17B, hits=[Swing(9, 16)], cut=59),
    0x17D: Act(hits=[Swing(8, 16)], cut=16), 0x17E: Act(hits=[Swing(75, 86)]),
    0x17F: Act(hits=[Swing(39, 46, FOOT_R)], cut=46), 0x180: Act(hits=[Swing(17, 23), Swing(59, 65)]),
    0x1A2: Act(0x192, hits=[Swing(10, 15), Swing(81, 88, FOOT_R)], base=0x1A2, power=(50, 80)),
    0x185: Act(0x185, hits=[Swing(41, 50, FOOT_R), Swing(51, 57, FOOT_L)], start=20, cut=65, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=KICKS, cut=45, power=(25, 25), base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x191, 0x185, KICKS, cut=45, power=(25, 25), base=0x190, parent=0x190),
    0x194: Act(next=0x1CB, hits=[Swing(26, 32), Swing(43, 49)], start=0, blend=0, power=(25, 25)),
    0x1CB: Act(0x1CB, next=0x1C0, hits=[Swing(11, 17), Swing(33, 39, FOOT_R)], start=0, blend=0, power=(25, 25), base=0x194),
    0x1C0: Act(hits=[Swing(3, 40), Wave(55, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(19, 23), Swing(24, 34)], start=8, cut=43, reach=True), 0x182: Act(hits=[Swing(6, 12), Swing(18, 24)], cut=30, reach=True),
    0x183: Act(hits=[Swing(5, 9), Swing(10, 20)], cut=29, reach=True),
    0x184: Act(hits=[Swing(28, 34), Swing(54, 72)], start=8, cut=82, reach=True),
    0x198: Act(0x198, hits=[Swing(13, 17), Swing(18, 28)], start=8, cut=37, reach=True),
    0x199: Act(0x199, hits=[Swing(6, 12), Swing(18, 24)], cut=30, reach=True),
    0x19A: Act(0x184, hits=[Swing(28, 34), Swing(54, 72)], start=8, cut=82, blend=8, reach=True),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(99, 0, 0, LEAD_IN, 0), (99, 0, 6, 6, 0), (100, 0, 39, 39, 0)], 0x182: [(117, 0, 48, 48, 0)],
    0x183: [(100, 0, 39, 39, 0)],
    0x184: [(116, 0, 0, LEAD_IN, 0), (116, 0, 40, 40, 0), (117, 0, 48, 48, 0)],
    0x198: [(100, 0, 0, LEAD_IN, 0), (100, 0, 39, 39, 0)], 0x199: [(117, 0, 48, 48, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(101, 6), reaction=0x15C, coarse=1.0, run_swing=([(87, 0, 36, 30, 0)], 8, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 43), 0x183: (0x182, 30), 0x199: (0x198, 37)}, cleared=(),
    near=13, soles=True, to_saddle=(0x50,),
    # his clips that stay hold a sword on a pole: the sticks lie in the right hand as in the stance, with the sound of a staff
    regrip={'cues': {1: 0, 7: 6}, 'kinds': {4: 6, 8: 7, 5: 7}})
