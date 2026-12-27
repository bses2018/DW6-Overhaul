"""Dong Zhuo with the bombs and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 17, has the reasons for the numbers.
A bomb in each hand.  A thrown one flies as the weapon in his hand (docs/re/guest_bullets.md) and bursts where it comes down;
the next one is in the hand at once.  All frame numbers are those of the faster clips (OWN_SPEED).
Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

import bullets
from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move, Walk
from moveset import LEFT_HAND, RIGHT_HAND, Clip, Link, Slot, Step, Swing, Throw, Wave
from retarget import PIECE_L, PIECE_R

OFFICER, SET = 'dongzhuo', 'bomb'                       # folder under movesets/
TITLE = 'Bombs (Dynasty Warriors 8)'
ABOUT = 'He throws bombs instead of swinging the club, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '35Toutaku', 'N35_Toutaku.g1m', 35
WEAPON = 35                                             # of Dynasty Warriors 8
COSTUME = 'base:816'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {86: 1.2, 87: 1.3, 88: 1.3, 90: 1.25, 92: 1.2, 93: 1.3, 101: 1.3, 102: 1.25, 103: 1.3, 104: 1.2, 106: 1.4, 107: 1.3,
             109: 1.2, 110: 1.3, 116: 1.3, 117: 1.6, 130: 1.2, 210: 1.3}
TWO = True
FIXED = PIECE_R, PIECE_L                                # in the source the thrown bomb is the weapon itself, which leaves the hand
# Clay Bomb, Typhoon Grenade, Heavenly Star, and Demon Bomb as the mythic one.  Not used: Shard Bomb
WEAPONS = (7260, 7262, 7263, 7264)
NAMES = (2575, 2577, 2578, 2579)
WEAPON_FLAGS, WEAPON_STYLE = 1, 3                       # weapon.LEFT: one in each hand
BOX = (-32.0, -16.0, -32.0, 64.0, 64.0, 64.0)           # the bomb is a ball of 32 above the hand; half of that more all round
CARD_VIEW = 2, 2.6, 191                                 # on the cards: from the side, larger than a long weapon, the demon upright
R, L = RIGHT_HAND, LEFT_HAND
FIST, KICK = 1, 13                                      # hit types: the bomb in the right hand, his right foot

# A thrown bomb falls by 0.5 a frame more each frame.  The angles down let it land 330 to 420 units ahead of him, 15 to 25
# frames later; thrown level from over his head it flew over everybody near him.
# Own rows.  First the bombs, then what they leave behind.  Burst: the fire of the bursting arrows of the game
SMALL, BIG, GREAT, OUT, DOWN = range(200, 205)
POP, BURST, BLAST, HUGE, HAIL, PATTER = range(205, 211)
FUSE = 100                                              # frames; it lies on the ground long before
BULLETS = {
    SMALL: bullets.Own(bullets.THROWN, (23, 10), None, FUSE, 0, 24, 24, speed=16, follow=POP),
    BIG: bullets.Own(bullets.THROWN, (23, 10), None, FUSE, 0, 24, 24, speed=15, follow=BURST),
    GREAT: bullets.Own(bullets.THROWN, (23, 10), None, FUSE, 0, 24, 24, speed=16, follow=BLAST),
    OUT: bullets.Own(bullets.FLUNG, (23, 10), None, FUSE, 0, 24, 24, speed=9, follow=POP),
    DOWN: bullets.Own(bullets.THROWN, (23, 10), None, FUSE, 0, 24, 24, speed=30, follow=BURST),       # from the horse, which runs too
    POP: bullets.Own(bullets.RING, (24, 7), None, 12, 20, 36, 120, 1, 0, 8),
    BURST: bullets.Own(bullets.RING, (22, 10), None, 14, 32, 40, 160, 1, 0, 12),
    BLAST: bullets.Own(bullets.RING, (26, 10), None, 16, 28, 60, 300, 1, 0, 15),
    HUGE: bullets.Own(bullets.RING, (26, 14), None, 18, 60, 70, 350, 1, 0, 19),
    # the hail of C4: eight in a second on one place, so each of them is weak
    HAIL: bullets.Own(bullets.THROWN, (23, 10), None, FUSE, 0, 24, 24, speed=16, follow=PATTER),
    PATTER: bullets.Own(bullets.RING, (24, 5), None, 10, 6, 30, 100, 1, 0, 7),
}

LET, TURN = 25, 32                                      # in 14D: the bomb of the leap leaves the hand, the slam begins
C2, C3, C3_TWO, C3_END, C4, C4_END, C5, C5_END, C6 = range(0x1DF, 0x1E8)

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(85, 0, None)], 24, [Throw(15, SMALL, L, (0, -30))], 'idle', 6, 0x140),
    0x141: Clip([(86, 0, None)], 27, [Throw(18, SMALL, R, (0, -22))], 0x140, 6, 0x141),
    0x142: Clip([(87, 0, None)], 28, [Throw(19, SMALL, L, (0, -24))], 0x141, 6, 0x142),
    0x143: Clip([(88, 0, None)], 28, [Throw(19, SMALL, R, (0, -21))], 0x142, 6, 0x143),
    0x144: Clip([(90, 0, None)], 31, [Throw(17, SMALL, R, (0, -11)), Throw(22, SMALL, L, (0, -27))], 0x143, 6, 0x144),
    0x145: Clip([(92, 0, None)], 48, [Throw(23, SMALL, L, (0, -25)), Throw(28, BIG, R, (0, -16))], 0x144, 6, 0x145),
    # The source ends here.  Its throw on the run, a bomb into the ground, two at once, both hands over the head, N4 again
    0x146: Clip([(93, 0, None)], 34, [Throw(16, SMALL, R, (0, -26))], 0x145, 8, 0x146, step=True),
    0x147: Clip([(101, 0, None)], 34, [Swing(15, 21, FIST), Wave(19, BURST, R)], 0x146, 8, 0x147, step=True),
    0x148: Clip([(102, 0, None)], 40, [Throw(19, SMALL, R, (12, 0)), Throw(19, SMALL, R, (-12, 0))], 0x147, 8, 0x148, step=True),
    0x149: Clip([(107, 0, None), (109, 0, None)], 42, [Throw(26, SMALL, L, (4, -21)), Throw(26, SMALL, R, (-4, -21))], 0x148, 6, 0x149),
    0x14A: Clip([(88, 0, None)], 28, [Throw(19, SMALL, R, (0, -21))], 0x149, 8, 0x14A, step=True),
    # The highest rank: a slam as the way in, then four strong blows in turn, each farther than the one before: a whirl with bombs
    # to all sides, a throw out of the turn, a leap with the largest bomb, the slam.  151 and 14D end in the same pose
    0x151: Clip([(116, 34, None), (117, 0, None)], 30, [Swing(13, 19, FIST), Wave(17, BURST, R)], 0x14A, 8, 0x147, step=True),
    0x14C: Clip([(111, 0, None), (112, 0, None), (113, 0, None), (214, 0, None)], 44,
                [Throw(8, OUT, R, (0, 0), 20, 4), Throw(36, BIG, R, (0, -14))], 0x151, 8, 0x14C, step=True),
    0x14D: Clip([(210, 4, 36), Step(10), (116, 34, None), (117, 0, None)], TURN + 30, [Throw(LET, GREAT, R, (0, -14)), Wave(TURN + 17, HUGE, R)],
                0x14C, 8, 0x14C, step=True),
    # triangle after a square hit
    C2: Clip([(102, 0, None)], 45, [Throw(19, BIG, R, (9, 6)), Throw(19, BIG, R, (-9, 6))], 0x140, 6, 0x154),
    C3: Clip([(103, 0, None)], 28, [Throw(25, SMALL, L, (0, -15))], 0x141, 6, 0x142, True),
    C3_TWO: Clip([(104, 0, None)], 24, [Throw(11, SMALL, R, (0, -16)), Throw(20, SMALL, L, (0, -13))], C3, 4, 0x143, True),
    C3_END: Clip([(106, 0, None)], 60, [Throw(29, GREAT, KICK, (0, 8))], C3_TWO, 6, 0x157),
    C4: Clip([(107, 0, None)], 27, [Throw(25, BIG, L, (5, -9)), Throw(25, BIG, R, (-5, -9))], 0x142, 6, 0x159, True),
    C4_END: Clip([(108, 0, 3), (108, 0, 3), (108, 0, 3), (109, 0, None)], 44,
                 [Throw(1, HAIL, R, (-5, -12), 13, 4), Throw(3, HAIL, L, (5, -4), 15, 4)], C4, 4, 0x159),
    C5: Clip([(110, 0, None)], 38, [Throw(32, OUT), Throw(32, OUT, L)], 0x143, 6, 0x155, True),
    C5_END: Clip([(111, 0, None), (112, 0, None), (113, 0, None), (114, 0, None)], 50,
                 [Throw(2, OUT, R, (0, 0), 18, 4), Throw(4, OUT, L, (0, 0), 20, 4)], C5, 2, 0x155),
    C6: Clip([(116, 16, None), (117, 0, None)], 80, [Swing(31, 37, FIST), Wave(35, HUGE, R)], 0x144, 8, 0x15B),
    # triangle alone: the bomb into the ground, C2, C4, C5 and C6; held: the kick of C3
    0x154: Clip([(101, 6, None)], 36, [Swing(9, 15, FIST), Wave(13, BURST, R)], 'windup', 6, 0x154),
    0x155: Clip([(102, 0, None)], 42, [Throw(19, BIG, R, (9, 4)), Throw(19, BIG, R, (-9, 4))], 0x154, 10, 0x155, step=True),
    0x157: Clip([(107, 0, None), (109, 0, None)], 48, [Throw(26, BIG, L, (5, -16)), Throw(26, BIG, R, (-5, -16))], 0x155, 10, 0x157, step=True),
    0x159: Clip([(110, 0, None), (111, 0, None), (112, 0, None), (113, 0, None), (114, 0, None)], 80,
                [Throw(32, OUT, R, (0, 0), 56, 4), Throw(34, OUT, L, (0, 0), 58, 4)], 0x157, 10, 0x159, step=True),
    0x15B: Clip([(116, 16, None), (117, 0, None)], 80, [Swing(31, 37, FIST), Wave(35, HUGE, R)], 0x159, 10, 0x15B, step=True),
    0x15C: Clip([(106, 8, None)], 56, [Throw(21, GREAT, KICK, (0, 8))], 'windup', 8, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14A, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}               # his own chain has the same lengths: 4, 8, 11
UP, HARD, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x15C         # his stock records: what the hit does to the other
TOUCH, KNOCK = 0x08, 0x0C                               # power of a bomb that strikes somebody; the burst has the rest
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140, power=TOUCH), 0x141: Slot(0x141, 0x140, 0x1F, 0x141, power=TOUCH),
    0x142: Slot(0x142, 0x141, 0x1F, 0x142, power=TOUCH), 0x143: Slot(0x143, 0x142, 0x1F, 0x143, power=TOUCH),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=TOUCH), 0x145: Slot(0x145, 0x144, 0x1F, 0x145, power=TOUCH),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146, power=TOUCH), 0x147: Slot(0x147, 0x146, 0x1F, 0x147, power=TOUCH),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148, power=TOUCH), 0x149: Slot(0x149, 0x148, 0x1F, 0x149, power=TOUCH),
    0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A, power=TOUCH),
    0x151: Slot(0x151, 0x14A, 0x18, 0x14A, power=0x14),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=TOUCH), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=(TOUCH, 0x10)),
    C2: Slot(C2, 0x140, 0xF, UP, power=KNOCK),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_TWO, power=TOUCH), C3_TWO: Slot(C3_TWO, None, 0xF, 0x144, False, C3_END, power=TOUCH),
    C3_END: Slot(C3_END, None, 0xF, HARD, power=KNOCK),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=TOUCH), C4_END: Slot(C4_END, None, 0xF, HARD, power=3),
    C5: Slot(C5, 0x143, 0xF, 0x144, False, C5_END, power=TOUCH), C5_END: Slot(C5_END, None, 0xF, AWAY, power=TOUCH),
    C6: Slot(C6, 0x144, 0xF, SHOCK, power=0x26),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x1C),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=KNOCK), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=KNOCK),
    0x157: Slot(0x157, 0x156, 2, HARD, square=False, power=KNOCK), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=KNOCK),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=TOUCH), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=TOUCH),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x26),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x14),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x19),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x1E),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x23),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=4, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_TWO, C3_END, C4_END, C5_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C3, 0x1C4, 0x1C5, 0x1C6),        # hits with which his own chain begins again
    plain_links=True, waves=True, link_steps=True, stiff=True,
    stride=3.4,                                         # units a frame while he throws.  The source stands still, his own chain has 2.3
    leap={0x146: 190, 0x14D: 215})                                  # the source runs 330 units

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws
WAY = 0.9                                               # of the loop of the Musou, which then goes 4.6 units a frame; stock 2 to 4
# Its end is 33 degrees from its beginning (the hands), so every round goes from frame 16 to 16, with that change inside
HALF, LET_GO = (213, 0, 16, 16, WAY), (214, 0, 20, 22, 0)     # 20 frames or more: only behind the cut he turns to the stance
ROUND = (213, 16, 37, 21, WAY), HALF
SLAM = (116, 16, 55, 39, 1), (117, 0, 48, 48, 1)
MOVESET = {
    0x15D: Move([(125, 0, 10, 12, 0.9), (127, 0, 15, 8, 0), (128, 0, 32, 28, 0)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(130, 0, 86, 86, 0.9)], 0x15E, None, IDLE),
    0x163: Move([(95, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(94, 0, 29, 34, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(96, 0, 18, 14, 0)], 0x164, None, IDLE),
    0x166: Move([(123, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(122, 0, 48, 34, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(124, 0, 46, 46, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(85, 4, 43, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(85, 0, 43, 49, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(101, 2, 44, 48, 1), (0, 0, 32, 32, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws and the clash: the clips of the other officer stay, so each blow with the bomb comes where that of the club did
    0x17D: Move([(101, 4, 16, 8, 1), (101, 16, 21, 9, 1), (101, 21, 44, 50, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(101, 0, 16, 48, 1), (101, 16, 21, 8, 1), (101, 21, 34, 13, 1)], 0x17E, (0x17D, 17), None, way=TRACK),
    0x1C2: Move([(101, 0, 16, 18, 1), (101, 16, 21, 7, 1), (101, 21, 44, 55, 1), (0, 0, 40, 40, 0)], 0x1C2, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(101, 0, 16, 45, 1), (101, 16, 21, 8, 1), (101, 21, 44, 57, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(103, 0, 28, 44, 0), (104, 0, 24, 55, 0)], 0x180, (0x17F, 45), None, way=TRACK),
    0x1C0: Move([(101, 0, 16, 23, 1), (101, 16, 21, 7, 1), (101, 21, 44, 41, 1)], 0x1C0, (0x180, -1), IDLE, way=TRACK),
    0x192: Move([(101, 8, 16, 5, 1), (101, 16, 21, 6, 1), (101, 21, 28, 14, 1), (101, 8, 16, 18, 1), (101, 16, 21, 6, 1), (101, 21, 44, 40, 1)],
                0x192, (0x1A0, 0), None, way=TRACK),
    0x1C1: Move([(107, 0, 27, 15, 0), (109, 0, 38, 45, 0), (116, 16, 55, 30, 0), (117, 0, 48, 40, 0)], 0x1C1, (0x192, -1), IDLE, way=TRACK),
    # before the stage: he throws both arms up and claps the bombs together.  Victory: he walks in and plays with them
    0x3B: Move([(0, 0, 30, 30, 0), (202, 70, 202, 132, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 40, 40, 0), Walk(48), (31, 0, 296, 296, 0), (28, 0, 41, 41, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he walks on and throws, one hand after the other, while the button is held.  185-18F and 191 are a ring,
    # each to its cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its
    # loop begins: every cut is the same pose
    0x185: Move([(211, 17, 33, 16, 0), HALF, *ROUND, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([*ROUND, LET_GO], 0x15D, None, IDLE),
    0x191: Move([*ROUND, LET_GO], 0x15D, None, IDLE),
    # the end: two large ones, then one into the ground at his feet
    0x194: Move([(214, 0, 32, 32, .5), (215, 0, 32, 32, .5)], 0x194, (0x185, 69)),
    0x1CA: Move([*SLAM], 0x1CA, (0x194, -1), IDLE, after=0x194),
}
STEPS = [Throw(8, SMALL, R, (0, -14)), Throw(25, SMALL, L, (0, -20))]
ACTS = {
    0x160: Act(next=6, hits=[Throw(14, SMALL, L, (0, -28))]),
    0x15D: Act(hits=[Swing(3, 11, FIST), Throw(30, BIG, R, (0, -15))], cut=44, power=(20, TOUCH)),
    0x15E: Act(hits=[Throw(12, SMALL), Throw(54, GREAT, KICK, (0, 8))], power=(TOUCH, 0x14)),
    0x161: Act(0x15E, hits=[Throw(12, SMALL), Throw(54, GREAT, KICK, (0, 8))], power=(TOUCH, 0x1E)),
    0x162: Act(hits=[Throw(5, SMALL, L, (0, -50)), Throw(7, SMALL, R, (0, -42))], power=TOUCH),
    0x164: Act(0x164, blend=5),
    0x165: Act(0x165, next=0x166, hits=[Throw(15, BIG, L, (8, -58)), Throw(15, BIG, R, (-8, -58))], power=KNOCK), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[], cut=36, blend=3),
    0x17B: Act(hits=[Swing(13, 19, FIST), Wave(17, BURST, R)], cut=60, power=(20, 0)),
    0x17C: Act(0x17B, hits=[Swing(13, 19, FIST), Wave(17, BURST, R)], cut=60, power=(20, 0)),
    0x17D: Act(hits=[Swing(9, 17, FIST)]), 0x17E: Act(hits=[Swing(49, 56, FIST)]), 0x1C2: Act(hits=[Swing(19, 25, FIST)]),
    0x17F: Act(hits=[Swing(46, 53, FIST)]), 0x1C0: Act(hits=[Swing(24, 30, FIST)]),
    0x1A2: Act(0x192, hits=[Swing(6, 11, FIST), Swing(44, 49, FIST)]), 0x1C1: Act(hits=[Throw(15, SMALL, R, (0, -25)), Wave(77, HUGE, R)]),
    0x185: Act(0x185, hits=[Throw(40, SMALL, R, (0, -14)), Throw(20, SMALL, L, (0, -20), 57, 37)], start=32, cut=69, power=(TOUCH, TOUCH), base=0x186),
    **{s: Act(0x186, hits=STEPS, cut=37, power=(TOUCH, TOUCH), base=s) for s in range(0x186, 0x190)},
    0x191: Act(0x191, hits=STEPS, cut=37, power=(TOUCH, TOUCH)),
    0x194: Act(next=0x1CA, hits=[Throw(12, BIG, R, (0, -13)), Throw(44, BIG, L, (0, -8))], start=0, blend=0, power=(KNOCK, KNOCK)),
    0x1CA: Act(hits=[Swing(30, 37, FIST), Wave(35, HUGE, R)], power=(20, 0), parent=0x1FF),
    0x181: Act(hits=[Throw(23, DOWN, L, (0, -10))], start=8, cut=40), 0x182: Act(hits=[Throw(15, DOWN, R, (0, -10))], cut=28),
    0x183: Act(hits=[Throw(13, DOWN, L, (0, -10))], cut=28),
    0x184: Act(hits=[Throw(38, DOWN, L, (10, -10)), Throw(38, DOWN, R, (-10, -10))], start=8, power=(KNOCK, KNOCK)),
    0x198: Act(0x198, hits=[Throw(21, DOWN, L, (0, -10))], start=8, cut=36), 0x199: Act(0x199, hits=[Throw(15, DOWN, R, (0, -10))], cut=28),
    0x19A: Act(0x184, hits=[Throw(38, DOWN, L, (10, -10)), Throw(38, DOWN, R, (-10, -10))], start=8, blend=8, power=(KNOCK, KNOCK)),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(97, 0, 0, LEAD_IN, 0), (97, 13, 15, 2, 0), (98, 0, 41, 41, 0)], 0x182: [(99, 0, 41, 41, 0)], 0x183: [(98, 0, 41, 41, 0)],
    0x184: [(119, 0, 0, LEAD_IN, 0), (119, 0, 33, 33, 0), (120, 0, 5, 5, 0), (121, 0, 57, 57, 0)],
    0x198: [(98, 0, 0, LEAD_IN, 0), (98, 0, 41, 41, 0)], 0x199: [(99, 0, 41, 41, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(101, 6), reaction=0x15D, coarse=1.0, run_swing=([(85, 2, 40, 34, 0)], 7, 15),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 40), 0x183: (0x182, 28), 0x199: (0x198, 36)},
    cleared=(0x1C7, 0x1C8, 0x1C9), near=10, to_saddle=(0x50,),
    # his clips that stay hold a club: a bomb lies in each hand as in the stance, with a light swing and the hit of a fist
    regrip={'cues': {2: 1, 8: 1}, 'kinds': {8: 15, 9: 16}, 'each': True})
