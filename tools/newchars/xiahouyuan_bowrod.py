"""Xiahou Yuan with the bow and rod and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 18, has the reasons for the numbers.
The bow is in the left hand, the rod in the right one: he strikes with the rod, and for a strong shot he lays it on the bow
and shoots it off.  It flies as in the source, and is in his hand again a little later (SPEC.thrown).
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, LEFT_HAND, Clip, Link, Shot, Slot, Swing, Wave

OFFICER, SET = 'xiahouyuan', 'bowrod'                   # folder under movesets/
TITLE = 'Bow and rod (Dynasty Warriors 8)'
ABOUT = 'A bow and a rod instead of the blade, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '18Kakouen', 'N18_Kakouen.g1m', 18
WEAPON = 18                                             # of Dynasty Warriors 8
COSTUME = 'base:763'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {86: 1.1, 87: 1.1, 88: 1.15, 90: 1.15, 92: 1.15, 93: 1.2, 101: 1.2, 102: 1.3, 103: 1.3, 104: 1.5, 105: 1.4, 106: 1.3,
             107: 1.4, 108: 1.3, 109: 1.2, 110: 1.2, 111: 1.2, 123: 1.2, 208: 1.15, 209: 1.15, 212: 1.15, 213: 1.0, 214: 1.3}
TWO = True
WEAPONS = (7129, 7131, 7132, 7133)                      # the bows: Iron, Spiked, Heavenly, and that of Destruction as the mythic one
SECOND = (7139, 7141, 7142, 7143)                       # their rods, drawn out.  7134-7138: the same, 52 units shorter
NAMES = (2490, 2492, 2493, 2494)
WEAPON_FLAGS, WEAPON_STYLE = 16, 3                      # another model in the right hand; the style of all with one in each
BOX = (-120.0, -10.0, -10.0, 240.0, 20.0, 20.0)         # corner and size
SECOND_BOX = (-31.0, -10.0, -10.0, 199.0, 20.0, 20.0)   # to the tip of the rod at 168

ROD = 1                                                 # hit type: the piece in the right hand
# Stock rows (section 15).  THREE: an arrow that goes through two.  BURST: ring of 105 where it strikes.  STRONG: ring of 150 with
# power 50.  BLAST: ring of 350.  POINTED: three enemies, along the line of aim, with a trail of wind
THREE, BURST, STRONG, BLAST, POINTED = 18, 27, 29, 25, 31
RING = 71                                               # a ring on the ground around him, to 252 units


def shot(frame, row, left=0, up=0):
    """from the bow, for the rod is on its way by then"""
    return Shot(frame, row, LEFT_HAND, turn=(left, up))


C2, C3, C4, C5, C6, C2_UP, C3_END, C5_AIR, C6_AIR = range(0x1DF, 0x1E8)

CLIPS = {
    # square chain: N1-N6, then the whirls of his Musou, and a shot at the end
    0x140: Clip([(85, 0, None)], 21, [Swing(11, 17, ROD)], 'idle', 6, 0x140),
    0x141: Clip([(86, 0, None)], 23, [Swing(15, 20, ROD)], 0x140, 6, 0x141),
    0x142: Clip([(87, 0, None)], 23, [Swing(15, 20, ROD)], 0x141, 6, 0x142),
    0x143: Clip([(88, 0, None)], 26, [Swing(18, 24, ROD)], 0x142, 6, 0x143),
    0x144: Clip([(90, 0, None)], 28, [Swing(18, 25, ROD)], 0x143, 6, 0x144),
    0x145: Clip([(92, 0, None)], 44, [Swing(29, 36, ROD)], 0x144, 6, 0x145),
    0x146: Clip([(208, 0, None)], 29, [Swing(13, 26, ROD)], 0x145, 8, 0x146, step=True),
    0x147: Clip([(208, 29, None)], 24, [Swing(12, 23, ROD)], 0x146, 4, 0x147),
    0x148: Clip([(209, 0, None)], 29, [Swing(14, 26, ROD)], 0x147, 6, 0x148),
    0x149: Clip([(209, 29, None)], 19, [Swing(10, 18, ROD)], 0x148, 4, 0x149),
    0x14A: Clip([(212, 0, None)], 37, [Swing(14, 24, ROD)], 0x149, 8, 0x14A, step=True),
    0x14B: Clip([(107, 0, None)], 48, [shot(34, BURST, up=-18)], 0x14A, 8, 0x14B, step=True),
    # The highest rank, without end: four blows, each reaching farther.  Two whirls of his Musou, the second with a ring on the
    # ground; then he breaks through and shoots the rod off.  14D ends in the frame of clip 107 in which 14B ends, because 14C
    # follows both
    0x14C: Clip([(213, 4, None)], 47, [Swing(16, 26, ROD), Wave(41, RING, HIPS)], 0x14B, 8, 0x14C, step=True),
    0x14D: Clip([(214, 0, 46), (107, 20, None)], 74, [Swing(26, 34, ROD), shot(60, BLAST, up=-18)], 0x14C, 4, 0x14D),
    # triangle after a square hit
    C2: Clip([(102, 0, 33)], 33, [Swing(24, 30, ROD)], 0x140, 6, 0x154, True),
    C2_UP: Clip([(103, 0, None)], 44, [shot(25, THREE, up=45)], C2, 6, 0x155),
    C3: Clip([(104, 0, None), (105, 0, 17)], 34, [shot(26, THREE)], 0x141, 6, 0x155, True),
    C3_END: Clip([(106, 0, None)], 40, [shot(22, STRONG, up=-6)], C3, 6, 0x157),
    C4: Clip([(107, 0, None)], 50, [Shot(34, POINTED)], 0x142, 6, 0x159),
    C5: Clip([(108, 0, 38)], 38, [Swing(33, 38, ROD)], 0x143, 6, 0x159, True),
    C5_AIR: Clip([(109, 0, None)], 56, [shot(33, BLAST, up=-22)], C5, 6, 0x15B),
    C6: Clip([(110, 0, 37)], 37, [shot(34, BURST, up=-32)], 0x144, 6, 0x155, True),
    C6_AIR: Clip([(111, 0, None)], 54, [Shot(29, BURST, LEFT_HAND, last=41, every=6, turn=(0, -28))], C6, 4, 0x15B),
    # triangle alone: the lunge, the blow of C2, the two blows of his counter, C4, and C1: back out of them, and the great shot.
    # Held: two shots, one after the other
    0x154: Clip([(93, 3, None)], 30, [Swing(16, 26, ROD)], 'windup', 6, 0x154),
    0x155: Clip([(102, 0, None)], 34, [Swing(24, 30, ROD)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(123, 0, None)], 41, [Swing(12, 17, ROD), Swing(28, 36, ROD)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(107, 0, None)], 50, [shot(34, BLAST, up=-18)], 0x157, 8, 0x159, step=True),
    0x15B: Clip([(101, 0, None)], 52, [shot(34, BLAST, up=-14)], 0x159, 10, 0x15B, step=True),
    0x15C: Clip([(105, 0, None), (106, 0, None)], 66, [shot(9, THREE), shot(51, BLAST, up=-12)], 'windup', 8, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}               # his own chain has the same lengths: 4, 8, 12
UP, BACK_OFF, THROWN, SHOCK = 0x154, 0x155, 0x159, 0x15B    # his stock records: what the hit does to the other
# A shot that bursts has 10 to 14 itself, for the ring of the game comes on top (section 15)
SLOTS = {
    **{s: Slot(s, s - 1 if s > 0x140 else None, 0x1F, s) for s in range(0x140, 0x14C)},
    0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x148: Slot(0x148, 0x147, 0x1C, 0x148),
    0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14B, power=0x0A),
    0x14C: Slot(0x14C, 0x14B, 0x38, 0x14C, power=(0x28, 0x2D)), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=(0x2D, 0x0F)),
    C2: Slot(C2, 0x140, 0xF, UP, False, C2_UP, power=0x28), C2_UP: Slot(C2_UP, None, 0xF, BACK_OFF, power=0x28),
    C3: Slot(C3, 0x141, 0xF, BACK_OFF, False, C3_END, power=0x1E), C3_END: Slot(C3_END, None, 0xF, THROWN, power=0x0A),
    C4: Slot(C4, 0x142, 0xF, THROWN, power=0x32),
    C5: Slot(C5, 0x143, 0xF, UP, False, C5_AIR, power=0x28), C5_AIR: Slot(C5_AIR, None, 0xF, SHOCK, power=0x0A),
    C6: Slot(C6, 0x144, 0xF, UP, False, C6_AIR, power=0x0A), C6_AIR: Slot(C6_AIR, None, 0xF, SHOCK, power=0x0A),
    0x154: Slot(0x154, None, 0, UP, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, THROWN, square=False, power=0x0A), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x0A),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x0A),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=(0x1E, 0x0A)),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=(0x24, 0x0A)),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=(0x28, 0x0C)),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1A8, square=False, power=(0x2C, 0x0E)),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=4, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_UP, C3_END, C5_AIR, C6_AIR},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, thrown=True,
    stride=3.0, most=4.6,                               # the source goes 4.6 units a frame with N1-N6, his own chain 2.9
    leap={0x154: 260}, far={0x15C: 130, C2_UP: 60, C3: 70, C3_END: 80},      # he shoots, but he does not stand still
    way={C5_AIR: 0.6, C6: 0.6, C6_AIR: 0.6, 0x15B: 0.5},    # back out of them, but not so far that he is alone
    low={C5_AIR: 0.7, C6: 0.6, C6_AIR: 0.6})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.8                                               # of the loop of the Musou, which runs 6.8 units a frame; stock 4 to 6
LOOP, LET_GO = (213, 0, 51, 51, WAY), (213, 0, 22, 22, WAY)
MOVESET = {
    0x15D: Move([(93, 0, 47, 57, 1), (0, 0, 18, 18, 0)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(213, 0, 51, 50, 0.9), (214, 24, 90, 68, 0.9)], 0x15E, None, IDLE),
    0x163: Move([(95, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(94, 0, 27, 39, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(96, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(114, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(113, 0, 50, 50, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(115, 0, 32, 32, 1), (0, 0, 21, 21, 0)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(85, 0, 40, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(85, 0, 40, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(123, 7, 50, 43, 1), (0, 0, 26, 26, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1, N4, N6; the second: N5, N2, then the blow of C2 that throws him up
    0x17D: Move([(85, 0, 11, 14, 1), (85, 11, 17, 5, 1), (85, 17, 40, 44, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(88, 0, 18, 36, 1), (88, 18, 24, 5, 1), (88, 24, 49, 18, 1)], 0x17E, (0x17D, 20), None, way=TRACK),
    0x1C0: Move([(92, 19, 29, 12, 1), (92, 29, 36, 5, 1), (92, 36, 66, 73, 1)], 0x1C0, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(0, 0, 20, 20, 0), (90, 0, 18, 25, 1), (90, 18, 25, 4, 1), (90, 25, 49, 55, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(86, 0, 15, 30, 1), (86, 15, 20, 4, 1), (86, 20, 42, 25, 1)], 0x180, (0x17F, 49), None, way=TRACK),
    0x1C1: Move([(102, 6, 24, 26, 1), (102, 24, 30, 5, 1), (102, 30, 52, 44, 1)], 0x1C1, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: three blows of his Musou, then N6
    0x192: Move([(216, 0, 10, 15, 1), (216, 10, 28, 14, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(217, 0, 10, 15, 1), (217, 10, 29, 25, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(216, 3, 10, 7, 1), (216, 10, 28, 23, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(92, 24, 29, 6, 1), (92, 29, 36, 5, 1), (92, 36, 66, 89, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # before the stage: he shoots into the sky; victory
    0x3B: Move([(0, 0, 40, 40, 0), (103, 0, 66, 100, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 185, 185, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(28, 0, 131, 131, 0)], 0x3C, None, 0x3D),
    # The long Musou: he runs on in whirls while the button is held.  185-191 are a ring, each to its cut; when the button or
    # the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 16, where its loop begins
    0x185: Move([(213, 35, 51, 16, 0), LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, (0x185, 67), IDLE),
    # the end: he breaks through with a whirl, then draws the bow for the great shot
    0x194: Move([(214, 0, 63, 50, 0.7)], 0x194, (0x185, 67)),
    0x1C5: Move([(220, 30, 130, 84, 1)], 0x1C0, (0x194, -1), IDLE, after=0x194),
}
WHIRLS = [Swing(21, 33, ROD), Swing(43, 50, ROD)]
ACTS = {
    0x160: Act(next=6, hits=[Swing(8, 14, ROD)]),
    0x15D: Act(hits=[Swing(23, 36, ROD)]),
    0x15E: Act(hits=[Swing(21, 65, ROD), shot(100, THREE)], cut=108),
    0x161: Act(0x15E, hits=[Swing(21, 65, ROD), shot(100, BLAST, up=-12)], cut=108, power=(80, 20)),
    0x162: Act(hits=[Swing(10, 19, ROD)]),
    0x164: Act(0x164, blend=5),
    0x165: Act(0x165, next=0x166, hits=[shot(32, BLAST, up=-40)], power=5), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[], cut=40, blend=3),
    0x17B: Act(hits=[Swing(5, 11, ROD), Swing(20, 27, ROD)], cut=60, power=15), 0x17C: Act(0x17B, hits=[Swing(5, 11, ROD), Swing(20, 27, ROD)], cut=60, power=15),
    0x17D: Act(hits=[Swing(14, 19, ROD)]), 0x17E: Act(hits=[Swing(36, 41, ROD)]), 0x1C0: Act(hits=[Swing(12, 17, ROD)]),
    0x17F: Act(hits=[Swing(45, 49, ROD)]), 0x180: Act(hits=[Swing(30, 34, ROD)]), 0x1C1: Act(hits=[Swing(26, 31, ROD)]),
    0x1A2: Act(0x192, hits=[Swing(15, 22, ROD)], base=0x1A2), 0x1C2: Act(hits=[Swing(15, 23, ROD)]),
    0x1C3: Act(hits=[Swing(7, 14, ROD)]), 0x1C4: Act(hits=[Swing(6, 11, ROD)]),
    0x185: Act(0x185, hits=[Swing(37, 49, ROD), Swing(59, 66, ROD)], start=16, cut=67, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=WHIRLS, cut=51, power=(25, 25), base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x186, 0x185, WHIRLS, cut=51, power=(25, 25), base=0x190, parent=0x190),
    0x194: Act(hits=[Swing(22, 40, ROD)], start=0, blend=0, power=30),
    0x1C5: Act(base=0x1C8, next=0, hits=[shot(48, BLAST, up=-10)], start=0, blend=0, power=60),
    0x181: Act(hits=[Swing(14, 24, ROD)], start=8, cut=34), 0x182: Act(hits=[Swing(11, 18, ROD)], cut=28),
    0x183: Act(hits=[Swing(7, 17, ROD)], cut=28),
    0x184: Act(next=0x44, hits=[Swing(36, 42, ROD), shot(78, BLAST, 58, -41)], start=8, power=(40, 10)),
    0x198: Act(0x198, hits=[Swing(14, 24, ROD)], start=8, cut=34),
    0x199: Act(0x199, hits=[Swing(11, 18, ROD)], cut=28),
    0x19A: Act(0x184, next=0x44, hits=[Swing(36, 42, ROD), shot(78, BLAST, 58, -41)], start=8, blend=8, power=(40, 40)),
}
ON_HORSE = {
    0x44: [(36, 0, 29, 30, 0)],
    0x181: [(97, 0, 0, LEAD_IN, 0), (98, 0, 47, 53, 0)], 0x182: [(99, 0, 47, 56, 0)], 0x183: [(98, 0, 47, 56, 0)],
    0x184: [(112, 0, 0, LEAD_IN, 0), (112, 0, 107, 107, 0)],
    0x198: [(97, 0, 0, LEAD_IN, 0), (98, 0, 47, 53, 0)], 0x199: [(99, 0, 17, 20, 0), (97, 0, 0, 36, 0)],       # its cut is the pose in which 198 begins
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(93, 2), reaction=0x15D, coarse=1.0, run_swing=([(85, 2, 40, 34, 0)], 6, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 34), 0x183: (0x182, 28), 0x199: (0x198, 34)},
    # the second halves of his stock attacks, which are one clip here
    cleared=(0x1C6, 0x1C7, 0x1C8, 0x1C9),
    near=10, to_saddle=(0x50,),
    # his clips that stay hold a blade: bow and rod lie in the hands as in the stance.  The hits are of wood
    regrip={'cues': {0xEC: 1}, 'kinds': {0: 6, 1: 6, 2: 7}, 'each': True})
