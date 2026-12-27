"""Huang Zhong with the bow and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 15, has the reasons for the numbers and
the rows of the arrows.  The bow is in the left hand, the arrow of the game in the right one.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, Clip, Link, Shot, Slot, Swing, Wave
from retarget import PIECE_R

OFFICER, SET = 'huangzhong', 'bow'                      # folder under movesets/
TITLE = 'Bow (Dynasty Warriors 8)'
ABOUT = 'The bow of his later years instead of the blade, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '31Kouchuu', 'N31_Kouchuu.g1m', 31
WEAPON = 31                                             # of Dynasty Warriors 8
COSTUME = 'base:804'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {87: 1.2, 88: 1.3, 89: 1.6, 90: 1.2, 97: 1.3, 98: 1.1, 99: 1.2, 100: 1.3, 101: 1.3, 102: 1.2, 105: 1.4, 216: 1.6}
TWO = True
FIXED = PIECE_R,                                        # the arrow stays in the hand, as with the archers of the game
WEAPONS = (7235, 7236, 7237, 7239)
NAMES = (2555, 2556, 2557, 2559)
WEAPON_FLAGS, WEAPON_STYLE = 8, 3                       # the bow left, the arrow 162 of the game right; the style of its archers
BOX = (-75.0, -10.0, -10.0, 150.0, 20.0, 20.0)          # corner and size

BOW = 0                                                 # hit type: the piece in the left hand
KICK, SLIDE = 12, 13                                    # his left foot, for the kick on the run; the right one, for the dash
# Stock rows (section 15).  NEAR: one enemy.  THREE: goes through two.  POINTED: three, along the arrow, with a trail of wind.
# BURST: ring of 105 where it strikes.  BLAST: ring of 350.  SKY + RAIN: the arrows that come down around him
NEAR, THREE, POINTED, BURST, BLAST, SKY, RAIN = 15, 18, 31, 27, 25, 64, 86
GREAT = 50                                              # a ring on the ground around him, to 304 units
OVER, AROUND = 4, 16                                    # hit types of those two

C2, C3, C4, C5, C6 = range(0x1DF, 0x1E4)

CLIPS = {
    # square chain: shots, and every fourth one goes at the enemy
    0x140: Clip([(87, 0, None)], 24, [Shot(14, NEAR)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 24, [Shot(15, NEAR)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 24, [Shot(15, NEAR)], 0x141, 6, 0x142),
    0x143: Clip([(90, 6, None)], 27, [Swing(14, 20, KICK)], 0x142, 6, 0x143, step=True),
    0x144: Clip([(88, 0, None)], 24, [Shot(15, NEAR)], 0x143, 8, 0x144, step=True),
    0x145: Clip([(89, 0, None)], 35, [Shot(26, THREE)], 0x144, 6, 0x145),
    0x146: Clip([(97, 4, None)], 34, [Swing(17, 21, BOW), Swing(26, 29, KICK)], 0x145, 8, 0x146, step=True),
    0x147: Clip([(99, 0, None)], 32, [Shot(22, THREE, turn=(2, 0))], 0x146, 8, 0x147, step=True),
    0x148: Clip([(216, 8, 44)], 29, [Swing(3, 18, BOW)], 0x147, 8, 0x148, step=True),
    0x149: Clip([(88, 0, None)], 24, [Shot(15, NEAR)], 0x148, 8, 0x149, step=True),
    0x14A: Clip([(100, 11, None)], 42, [Shot(18, NEAR, last=34, every=4)], 0x149, 8, 0x14A, step=True),
    0x14B: Clip([(101, 0, None)], 50, [Shot(32, BURST, turn=(0, -35))], 0x14A, 8, 0x14B),
    # The highest rank, without end: the dash with the bow, six arrows that go through three each, the kick on the run with
    # a ring where he lands (without it the crowd number was 269), and the arrow that bursts wide.  14D ends in the frame of clip 101 in which 14B ends, because 14C follows both
    0x14C: Clip([(216, 6, 46), (100, 0, None)], 92, [Swing(5, 20, BOW), Shot(69, THREE, last=89, every=4)], 0x14B, 8, 0x14C, step=True),
    0x14D: Clip([(90, 4, 40), (101, 6, None)], 80, [Wave(24, GREAT, HIPS), Shot(62, BLAST, turn=(0, -35))], 0x14C, 8, 0x14D, step=True),
    # triangle after a square hit
    C2: Clip([(98, 4, None)], 36, [Shot(21, THREE, turn=(0, -2))], 0x140, 6, 0x154),
    C3: Clip([(99, 0, None)], 34, [Shot(22, POINTED)], 0x141, 6, 0x155),
    C4: Clip([(100, 11, None)], 46, [Shot(18, NEAR, last=38, every=4)], 0x142, 6, 0x157),
    C5: Clip([(101, 0, None)], 50, [Shot(32, BLAST, turn=(0, -35))], 0x143, 6, 0x159),
    C6: Clip([(102, 0, None)], 60, [Shot(28, SKY, OVER), Shot(42, RAIN, AROUND)], 0x144, 6, 0x15B),
    # triangle alone: the leap with the bow, then C2, C3, C5 and C6 one after the other; held: C4
    0x154: Clip([(97, 6, None)], 34, [Swing(15, 19, BOW), Swing(24, 27, KICK)], 'windup', 8, 0x154),
    0x155: Clip([(98, 4, None)], 36, [Shot(21, THREE, turn=(0, -2))], 0x154, 10, 0x155, step=True),
    0x157: Clip([(99, 0, None)], 34, [Shot(22, POINTED)], 0x155, 10, 0x157, step=True),
    0x159: Clip([(101, 0, None)], 50, [Shot(32, BLAST, turn=(0, -35))], 0x157, 10, 0x159),
    0x15B: Clip([(102, 0, None)], 60, [Shot(28, SKY, OVER), Shot(42, RAIN, AROUND)], 0x159, 10, 0x15B, step=True),
    0x15C: Clip([(100, 6, None)], 52, [Shot(23, NEAR, last=43, every=4)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}               # his own chain has the same lengths: 4, 8, 12
UP, BACK_OFF, THROWN, SHOCK = 0x154, 0x155, 0x159, 0x15B    # his stock records: what the hit does to the other
ONE, FEW, HALF = 0x14, 0x0A, 0x0F                       # power of a shot, of each arrow of five, and of each half of a leap
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, 0x141, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, 0x143),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=ONE), 0x145: Slot(0x145, 0x144, 0x1F, 0x145, power=ONE),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146, power=HALF), 0x147: Slot(0x147, 0x146, 0x1F, 0x147, power=ONE),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148), 0x149: Slot(0x149, 0x148, 0x1F, 0x149, power=ONE),
    0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A, power=FEW), 0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14B, power=FEW),
    0x14C: Slot(0x14C, 0x14B, 0x38, 0x14C, power=(0x23, 0x14)), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=(0x28, 0x0F)),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x28), C3: Slot(C3, 0x141, 0xF, BACK_OFF, power=0x32),
    C4: Slot(C4, 0x142, 0xF, BACK_OFF, power=0x0F), C5: Slot(C5, 0x143, 0xF, THROWN, power=0x0A),
    C6: Slot(C6, 0x144, 0xF, SHOCK, power=0x1E),
    0x154: Slot(0x154, None, 0, UP, True, power=0x19),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x28), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x28),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, THROWN, square=False, power=0x0A), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x0A),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x1E),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x14),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x18),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x18, row=THREE),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1A8, square=False, power=0x1E, row=THREE),
}
SHOT_STEP = 2.2                                         # units a frame: he walks while he shoots
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=4, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=SHOT_STEP,
    # the source runs 543 units for a kick and 637 for a dash
    leap={0x143: 230, 0x14C: 330, 0x14D: 230, 0x146: 210, 0x148: 330, 0x154: 245},
    # triangle alone goes as far as with his blade; in the leaps he flies forward
    far={0x155: 130, 0x157: 160, 0x15B: 110, 0x15C: 130, C3: 110}, go={s: (12, 40, 4.0) for s in (0x14B, 0x159, C5)},
    low={0x146: 0.4, 0x154: 0.4})                       # the leap of the source passes the bow over their heads

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.45                                              # of the dash of the Musou, which then goes 5.6 units a frame
DASH = (216, 0, 51, 51, WAY)
MOVESET = {
    0x15D: Move([(114, 0, 79, 75, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(216, 0, 51, 60, 0.9), (224, 2, 67, 58, 1)], 0x15E, None, IDLE),
    0x163: Move([(92, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(91, 0, 21, 39, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(93, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(106, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(105, 0, 59, 50, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(107, 0, 13, 13, 1), (0, 0, 40, 40, 0)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 4, 49, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 4, 49, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(97, 14, 61, 47, 1), (0, 0, 22, 22, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: the kick, the leap with the bow, a blow; the second: the leap, the kick, a shot from close by
    0x17D: Move([(90, 0, 20, 13, 1), (90, 20, 26, 6, 1), (90, 26, 41, 44, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(97, 0, 29, 35, 1), (97, 29, 34, 6, 1), (97, 34, 45, 18, 1)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C0: Move([(90, 8, 20, 11, 1), (90, 20, 26, 6, 1), (90, 26, 41, 73, 1)], 0x1C0, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(97, 0, 29, 44, 1), (97, 29, 34, 5, 1), (97, 34, 61, 55, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(90, 0, 20, 30, 1), (90, 20, 26, 5, 1), (90, 26, 41, 24, 1)], 0x180, (0x17F, 45), None, way=TRACK),
    0x1C1: Move([(88, 0, 15, 26, 1), (88, 15, 42, 49, 1)], 0x1C1, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: three shots, then the leap with the bow
    0x192: Move([(88, 0, 24, 29, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(88, 0, 24, 40, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(88, 0, 24, 30, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(97, 23, 29, 5, 1), (97, 29, 34, 6, 1), (97, 34, 61, 89, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # before the stage: he shoots into the sky; victory
    0x3B: Move([(0, 0, 30, 30, 0), (102, 0, 77, 110, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(28, 0, 41, 60, 0)], 0x3C, None, 0x3D),
    # The long Musou: he dashes through with the bow and shoots at the end of each dash, while the button is held.  185-191 are a
    # ring, each to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185
    # begins in frame 16, where its dash begins: so every cut is the same pose
    0x185: Move([(216, 35, 51, 16, 0), DASH, (216, 0, 22, 22, WAY)], 0x15E, IDLE, IDLE),
    0x186: Move([DASH, (216, 0, 22, 22, WAY)], 0x15E, (0x185, 67), IDLE),
    # the end: he leaps through them, then the great arrow
    0x194: Move([(219, 0, 43, 43, 0.7)], 0x194, (0x185, 67)),
    0x1C5: Move([(221, 58, 136, 84, 1)], 0x1C0, (0x194, -1), IDLE, after=0x194),
}
ACTS = {
    0x160: Act(next=6, hits=[Shot(12, THREE)]),
    0x15D: Act(hits=[Shot(9, NEAR), Swing(15, 23, SLIDE)]),
    0x15E: Act(hits=[Swing(7, 29, BOW), Shot(66, THREE)], cut=106),
    0x161: Act(0x15E, hits=[Swing(7, 29, BOW), Shot(66, BLAST)], cut=106, power=(80, 20)),
    0x162: Act(hits=[Shot(11, NEAR, turn=(0, -22))]),
    0x164: Act(0x164, blend=5),
    0x165: Act(0x165, next=0x166, hits=[Shot(24, BLAST, turn=(0, -45))], power=5), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[], cut=40, blend=3),
    0x17B: Act(hits=[Swing(7, 11, BOW), Swing(16, 20, KICK)], cut=60, power=15), 0x17C: Act(0x17B, hits=[Swing(7, 11, BOW), Swing(16, 20, KICK)], cut=60, power=15),
    0x17D: Act(hits=[Swing(13, 19, KICK)]), 0x17E: Act(hits=[Swing(36, 41, KICK)]), 0x1C0: Act(hits=[Swing(11, 17, KICK)]),
    0x17F: Act(hits=[Swing(44, 49, KICK)]), 0x180: Act(hits=[Swing(30, 35, KICK)]), 0x1C1: Act(hits=[Shot(27, THREE)]),
    0x1A2: Act(0x192, hits=[Shot(18, POINTED)], base=0x1A2), 0x1C2: Act(hits=[Shot(25, POINTED)]),
    0x1C3: Act(hits=[Shot(19, POINTED)]), 0x1C4: Act(hits=[Swing(5, 11, KICK)]),
    0x185: Act(0x185, hits=[Swing(22, 41, BOW), Shot(64, THREE, turn=(2, 0))], start=16, cut=67, power=(30, 20), base=0x186),
    **{s: Act(0x186, hits=[Swing(6, 25, BOW), Shot(48, THREE, turn=(2, 0))], cut=51, power=(30, 20), base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x186, 0x185, [Swing(6, 25, BOW), Shot(48, THREE, turn=(2, 0))], cut=51, power=(30, 20), base=0x190, parent=0x190),
    0x194: Act(hits=[Swing(2, 9, BOW), Swing(34, 42, BOW)], start=0, blend=0, power=30),
    0x1C5: Act(base=0x1C8, next=0, hits=[Shot(30, BLAST)], start=0, blend=0, power=60),
    0x181: Act(hits=[Shot(16, BURST, turn=(0, -18))], start=8, cut=34), 0x182: Act(hits=[Shot(13, BURST, turn=(0, -18))], cut=28),
    0x183: Act(hits=[Shot(13, BURST, turn=(0, -18))], cut=28),
    0x184: Act(next=0x44, hits=[Shot(46, SKY, OVER), Shot(60, RAIN, AROUND)], start=8, power=(0, 5)),
    0x198: Act(0x198, hits=[Shot(16, BURST, turn=(0, -18))], start=8, cut=34),
    0x199: Act(0x199, hits=[Shot(13, BURST, turn=(0, -18))], cut=28),
    0x19A: Act(0x184, next=0x44, hits=[Shot(46, SKY, OVER), Shot(60, RAIN, AROUND)], start=8, blend=8, power=(0, 40)),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(94, 0, 0, LEAD_IN, 0), (95, 6, 59, 53, 0)], 0x182: [(95, 3, 59, 56, 0)], 0x183: [(95, 3, 59, 56, 0)],
    0x184: [(104, 0, 0, LEAD_IN, 0), (104, 0, 77, 77, 0)],
    0x198: [(94, 0, 0, LEAD_IN, 0), (95, 6, 59, 53, 0)], 0x199: [(95, 3, 23, 20, 0), (94, 0, 0, 36, 0)],       # its cut is the pose in which 198 begins
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(97, 5), reaction=0x15D, coarse=1.0, run_swing=([(88, 4, 42, 34, 0)], 6, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 34), 0x183: (0x182, 28), 0x199: (0x198, 34)},
    # the second halves of his stock attacks, which are one clip here
    cleared=(0x1C6, 0x1C7, 0x1C8, 0x1C9),
    near=10, to_saddle=(0x50,), low={s: 0.4 for s in (0x17B, 0x17E, 0x17F, 0x1C4)},
    # his clips that stay hold a blade: the bow and the arrow lie in the hands as in the stance.  The hits are of wood
    regrip={'cues': {0xEC: 1}, 'kinds': {0: 6, 1: 6, 2: 7}, 'each': True})
