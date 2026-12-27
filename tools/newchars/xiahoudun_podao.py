"""Xiahou Dun with the podao and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 13, has the reasons for the numbers.
All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move, Walk
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'xiahoudun', 'podao'                     # folder under movesets/
TITLE = 'Podao (Dynasty Warriors 8)'
ABOUT = 'The broad curved sword of the older games again, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '00Kakouton', 'P00_Kakouton.g1m', 0
WEAPON = 0                                              # of Dynasty Warriors 8
COSTUME = 'base:703'                                    # whose skeleton his clips are for
# Squares 1-6 need 185 frames in the source, 168 so; most officers of the game need 115 to 180, his own slow club 236.
# Stance, runs, falls: as they are
SPEED = 1.1
OWN_SPEED = {k: 1.0 for k in range(86)}
TWO = False
# Cutlass, Qilin Blade, Blade of Darkness, and Demon Slayer as the mythic one.  Not used: 7025, Rebel's Cutlass
WEAPONS = (7024, 7026, 7027, 7028)
NAMES = (2400, 2402, 2403, 2404)
WEAPON_FLAGS, WEAPON_STYLE = 0, 1                       # one end; 1: all officers of the game with a sword
BOX = (-22.0, -7.0, -20.0, 169.0, 14.0, 43.0)           # all four: from the end of the handle to the tip; the edge is at +z

C2, C2_TWO, C2_THREE, C2_END, C3, C3_TWO, C3_END, C4, C5, C6 = range(0x1DF, 0x1E9)
# Stock rows: rings of 180, 252 and 304, and one of 425
SMALL, RING, GREAT, GREATEST = 49, 71, 50, 145
LEAP, STAMP, QUAKE = 51, 72, 53                         # of his own stock moves: 216, 312 and 475

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(88, 0, None)], 21, [Swing(14, 20)], 'idle', 6, 0x140),
    0x141: Clip([(89, 0, None)], 27, [Swing(20, 26)], 0x140, 6, 0x141),
    0x142: Clip([(90, 0, None)], 26, [Swing(19, 25)], 0x141, 6, 0x142),
    0x143: Clip([(91, 0, None)], 28, [Swing(20, 27)], 0x142, 6, 0x143),
    0x144: Clip([(93, 0, None)], 26, [Swing(19, 25)], 0x143, 6, 0x144),
    0x145: Clip([(95, 0, None)], 40, [Swing(30, 38)], 0x144, 6, 0x145),
    # The source ends here, with his back to the enemy, and nothing begins like that.  But it brings him round again by
    # itself, 100 units forward: hit 7 goes on in that turn and out of it into the two round swings of his Musou
    0x146: Clip([(95, 49, 65), (217, 0, None)], 37, [Swing(30, 36)], 0x145, 8, 0x146),
    0x147: Clip([(217, 21, None)], 18, [Swing(11, 17)], 0x146, 6, 0x147),
    0x148: Clip([(90, 2, None)], 24, [Swing(17, 23)], 0x147, 10, 0x148, step=True),
    0x149: Clip([(111, 8, None)], 31, [Swing(22, 30)], 0x148, 8, 0x149),
    # the highest rank, without end: these two again and again, and behind each of them a move of his Musou: the leap of 215 and
    # the low cut of 218, which follow one another in the source as well.  14D ends in the same frame of 111 as 149, so 14C
    # fits behind both
    0x14C: Clip([(90, 2, 26), (215, 10, None)], 51, [Swing(17, 23), Wave(42, LEAP, HIPS)], 0x149, 10, 0x14C, step=True),
    0x14D: Clip([(218, 2, 22), (111, 8, None)], 51, [Swing(11, 18), Wave(45, GREATEST, HIPS)], 0x14C, 6, 0x14D),
    # triangle after a square hit
    C2: Clip([(106, 0, None)], 35, [Swing(23, 31)], 0x140, 6, 0x154),
    C2_TWO: Clip([(107, 0, None)], 39, [Swing(29, 36), Wave(34, SMALL, HIPS)], C2, 6, 0x155),
    C2_THREE: Clip([(210, 0, None)], 59, [Swing(18, 28), Swing(38, 46)], C2_TWO, 6, 0x157, True),
    C2_END: Clip([(211, 0, None)], 40, [Swing(26, 36), Wave(33, RING, HIPS)], C2_THREE, 6, 0x159),
    C3: Clip([(108, 0, None), (109, 0, None)], 63, [Swing(23, 33), Swing(45, 55)], 0x141, 6, 0x144),
    C3_TWO: Clip([(110, 0, None)], 39, [Swing(25, 34), Wave(32, RING, HIPS)], C3, 6, 0x15B),
    C3_END: Clip([(209, 3, None)], 42, [Swing(29, 38), Wave(35, STAMP, HIPS)], C3_TWO, 12, 0x15C, step=True),
    C4: Clip([(111, 0, None)], 42, [Swing(28, 38), Wave(34, LEAP, HIPS)], 0x142, 6, 0x155),
    C5: Clip([(112, 0, None)], 60, [Swing(47, 54), Wave(50, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(113, 0, None)], 52, [Swing(38, 45), Wave(44, QUAKE, HIPS)], 0x144, 6, 0x15B),
    # triangle alone: C2 with its three presses one after the other, then the leap of C6; held: the round blow at the end of C3
    0x154: Clip([(88, 6, 20), (106, 0, None)], 49, [Swing(8, 14), Swing(37, 45)], 'windup', 5, 0x154),
    0x155: Clip([(107, 0, None)], 39, [Swing(29, 36), Wave(34, SMALL, HIPS)], 0x154, 6, 0x155),
    0x157: Clip([(210, 0, None)], 56, [Swing(18, 28), Swing(38, 46)], 0x155, 6, 0x157),
    0x159: Clip([(211, 0, None)], 52, [Swing(26, 36), Wave(33, RING, HIPS)], 0x157, 6, 0x159),
    0x15B: Clip([(113, 14, None)], 40, [Swing(24, 31), Wave(30, GREAT, HIPS)], 0x159, 12, 0x15B),
    0x15C: Clip([(209, 11, None)], 36, [Swing(21, 30), Wave(27, RING, HIPS)], 'windup', 11, 0x15C, step=True),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x12, 20, 0), 0x150: Link(0x149, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x1A8       # his stock records: what the hit does to the other
ONE = 0x19                                              # power of a square, as his own
SLOTS = {
    # his own chain has the same lengths: 4, 8, 10 hits, and no end in rank 4
    0x140: Slot(0x140, None, 0x1F, 0x140, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, 0x141, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=ONE),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=0x1E), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=0x1E),
    0x146: Slot(0x146, 0x145, 0x1E, 0x146, power=0x1E), 0x147: Slot(0x147, 0x146, 0x1E, 0x148, power=0x1E),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148, power=ONE), 0x149: Slot(0x149, 0x148, 0x1C, 0x149, power=ONE),
    0x14C: Slot(0x14C, 0x149, 0x38, 0x14C, power=0x1E), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1E),
    C2: Slot(C2, 0x140, 0xF, UP, True, power=0x28), C2_TWO: Slot(C2_TWO, C2, 0xF, UP, True, power=0x28),
    C2_THREE: Slot(C2_THREE, C2_TWO, 0xC, FLURRY, False, C2_END, power=0x19),
    C2_END: Slot(C2_END, None, 0xF, AWAY, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x144, True, power=0x19), C3_TWO: Slot(C3_TWO, C3, 0xF, UP, True, power=0x32),
    C3_END: Slot(C3_END, C3_TWO, 0xC, AWAY, power=0x32),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x32), C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x28),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, UP, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x32),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0xEC, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_TWO, C2_THREE, C2_END, C3_TWO, C3_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=4.0)        # units a frame; the source has 3.3 at this speed, his own chain 2.0

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.65                                              # of the loop of the Musou, which runs 8 units a frame; stock 4 to 6
LOOP, LET_GO = (214, 0, 26, 26, WAY), (215, 0, 22, 22, WAY)
MOVESET = {
    0x15D: Move([(96, 0, 50, 50, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(103, 3, 65, 66, 1.5)], 0x15E, None, IDLE),
    0x163: Move([(98, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(97, 0, 28, 34, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(99, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(116, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(115, 0, 28, 32, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(117, 0, 43, 50, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(89, 6, 48, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(88, 3, 44, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(91, 6, 50, 51, 1), (0, 0, 28, 28, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1; C2 throws him up, the blade follows and stays up; the blow into the ground
    0x17D: Move([(88, 4, 19, 15, 1), (88, 19, 45, 44, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(106, 0, 22, 39, 1), (106, 22, 27, 6, 1), (106, 27, 29, 19, 1)], 0x17E, (0x17D, 17), None, way=TRACK),
    0x1C0: Move([(106, 29, 34, 8, 1), (106, 34, 35, 27, 1)], 0x1C0, (0x17E, -1), None, way=TRACK),
    0x1C1: Move([(107, 0, 26, 17, 1), (107, 26, 36, 12, 1), (107, 36, 74, 46, 1)], 0x1C1, (0x1C0, -1), IDLE, way=TRACK),
    # the second: N3; a thrust with N4, held; he lifts him over his head and slams him down
    0x17F: Move([(90, 0, 17, 38, 1), (90, 17, 25, 9, 1), (90, 25, 52, 52, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(91, 4, 19, 21, 1), (91, 19, 27, 7, 1), (91, 27, 28, 11, 1)], 0x180, (0x17F, 47), None, way=TRACK),
    0x1C2: Move([(91, 28, 29, 40, 1)], 0x1C2, (0x180, -1), None, way=TRACK),
    0x1C3: Move([(112, 0, 14, 12, 1), (112, 14, 17, 8, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(110, 18, 25, 16, 1), (110, 25, 33, 8, 1), (110, 33, 68, 49, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # the clash is won: N1, then C2 with its blow into the ground
    0x192: Move([(88, 3, 13, 17, 1), (88, 13, 20, 10, 1), (88, 20, 21, 12, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C5: Move([(106, 0, 22, 18, 1), (106, 22, 34, 12, 1), (107, 0, 27, 14, 1), (107, 27, 36, 9, 1), (107, 36, 74, 59, 1)],
                0x1C5, (0x192, -1), IDLE, way=TRACK),
    # before the stage; victory: he walks in, the podao goes to his shoulder and stays there
    0x3B: Move([(0, 0, 20, 20, 0), (31, 10, 290, 160, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 185, 185, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), Walk(50), (28, 0, 131, 131, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he whirls the podao round himself and runs on while the button is held.  185-18E and 191 are a ring,
    # each to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins in
    # frame 44, where its loop begins: so every cut is the same pose
    0x185: Move([(212, 90, 100, 14, 1), (213, 0, 30, 30, WAY), LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    # the end: two swings on the run, two more on the spot, then the last blow
    0x194: Move([(215, 0, 37, None, WAY)], 0x194),
    0x1C6: Move([(218, 0, 54, None, WAY)], 0x1C6, None, None, after=0x194),
    0x1C7: Move([(219, 0, 36, None, WAY), (219, 36, 59, 44, WAY)], 0x1C7, None, IDLE, after=0x1C6),
}
ACTS = {
    0x15D: Act(hits=[Swing(14, 33)], cut=44, power=30),
    0x15E: Act(hits=[Swing(24, 35), Wave(33, RING, HIPS)], cut=60),
    0x161: Act(0x15E, hits=[Swing(24, 35), Wave(33, RING, HIPS)], cut=60),
    0x162: Act(hits=[Swing(1, 12)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 8), Wave(3, SMALL, HIPS)], cut=44, blend=3),
    0x17B: Act(hits=[Swing(16, 25)], cut=62), 0x17C: Act(0x17B, hits=[Swing(16, 25)], cut=62),
    0x185: Act(0x185, hits=[Swing(17, 32), Swing(46, 67)], start=44, cut=70, power=(30, 30), base=0x186),
    **{s: Act(0x186, hits=[Swing(2, 23)], cut=26, power=30, base=s) for s in range(0x186, 0x18F)},
    0x191: Act(0x191, 0x185, [Swing(2, 23)], cut=26, power=30, base=0x18E, parent=0x18E),
    0x194: Act(hits=[Swing(5, 18), Swing(24, 34)], start=0, blend=0, power=(25, 25)),
    0x1C6: Act(hits=[Swing(12, 21), Swing(28, 37)], start=0, blend=0, power=(25, 25)),
    0x1C7: Act(hits=[Swing(3, 11), Wave(8, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(19, 29)], start=8, cut=35, reach=True), 0x182: Act(hits=[Swing(7, 15)], cut=24, reach=True),
    0x183: Act(hits=[Swing(4, 14)], cut=20, reach=True),
    0x184: Act(hits=[Swing(34, 46), Swing(61, 74)], start=8, reach=True),
    0x198: Act(0x198, hits=[Swing(12, 22), Swing(35, 43)], start=8, cut=52, reach=True),
    0x199: Act(0x199, hits=[Swing(4, 14), Swing(27, 35)], cut=44, reach=True),
    0x19A: Act(0x184, hits=[Swing(34, 46), Swing(61, 74)], start=8, blend=8, reach=True),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(100, 0, 0, LEAD_IN, 0), (100, 0, 8, 7, 0), (101, 0, 30, 30, 0)], 0x182: [(102, 0, 37, 37, 0)],
    0x183: [(101, 0, 30, 30, 0)],
    0x184: [(114, 0, 0, LEAD_IN, 0), (114, 0, 88, 100, 0)],
    0x198: [(101, 0, 0, LEAD_IN, 0), (101, 0, 20, 20, 0), (102, 0, 24, 24, 0), (102, 24, 37, 13, 0)],
    0x199: [(101, 0, 20, 20, 0), (102, 0, 24, 24, 0), (102, 24, 37, 13, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(88, 6), reaction=0x15C, coarse=1.0, run_swing=([(102, 0, 37, 32, 0)], 6, 13),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 35), 0x183: (0x182, 24), 0x199: (0x198, 52)}, cleared=(),
    near=10, to_saddle=(0x50,),
    # His clips that stay hold the club in the left hand of the records: the sword lies in the right hand as in the stance, with the
    # swing (0xEC) and the cuts (0, strong 1) of the broad blades of Xiahou Yuan, Huang Zhong and Zhou Tai instead of a blunt weapon
    regrip={'cues': {2: 0xEC, 8: 0xEC}, 'kinds': {8: 0, 9: 1, 16: 0}})
