"""Lu Xun with the twin swords and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Body, outfits, voice and numbers stay Lu Xun's own.  docs/re/moveset_sets.md, section 11, has the reasons for the numbers.
A sword in each hand: Swing(first, last, R) or (..., L) is the hand that strikes, Both the two together.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, WHOLE, Act, Move, Walk, sway
from moveset import HIPS, Both, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'luxun', 'twinswords'                    # folder under movesets/
TITLE = 'Twin swords (Dynasty Warriors 8)'
ABOUT = 'A sword in each hand instead of one, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '06Rikuson', 'P06_Rikuson.g1m', 6
WEAPON = 6                                              # of Dynasty Warriors 8
COSTUME = 'base:725'                                    # whose skeleton his clips are for
SPEED = 1.0                                             # squares 1-6 need 162 frames up to their cuts, his own 147
OWN_SPEED = {119: 1.3, 125: 1.1, 127: 1.2}
TWO = True
# The source has two models for each pair, 7059-7063 for the left hand and 7064-7068 for the right one: the same sword, turned
# round its length.  Here the right one in both hands, and the left hand turns it.
# Aerial Blades, Swallow's Edge, Petrel Blades, and Crimson Swallow as the mythic one.  Not used: 7067, Swallow's Fury
TURN_LEFT = True
WEAPONS = (7064, 7065, 7066, 7068)
NAMES = (2430, 2431, 2432, 2434)
WEAPON_FLAGS, WEAPON_STYLE = 1, 3                       # one in each hand; the style of Liu Bei, Gan Ning and Zhang Liao
BOX = (-10.0, -5.0, -5.0, 135.0, 10.0, 10.0)            # from the hilt to the tip
R, L = 1, 0
FOOT = 13                                               # hit type of the right foot, for his kick

C2, C3, C3_TWO, C3_END, C4, C5, C6, C6_END = range(0x1DF, 0x1E7)
# Stock rows: rings of 180, 252 and 304, and one of 425
SMALL, RING, GREAT, GREATEST = 49, 71, 50, 145
# what flies from his own sword in the endless part and the strong attacks of his stock moves, through everybody and 600 far: 120
# and 230 wide
OWN, OWN_GREAT = 157, 161

CLIPS = {
    # square chain: N1-N6, then those of the other stance of the source
    0x140: Clip([(87, 0, None)], 22, [Both(4, 14)], 'idle', 6, 0x140),
    0x141: Clip([(89, 0, None)], 22, [Both(10, 17)], 0x140, 6, 0x141),
    0x142: Clip([(91, 0, None)], 28, [Swing(5, 18, L)], 0x141, 6, 0x142),
    0x143: Clip([(93, 0, None)], 26, [Swing(8, 16, R)], 0x142, 6, 0x143),
    0x144: Clip([(97, 0, None)], 22, [Swing(7, 18, R)], 0x143, 6, 0x144),
    0x145: Clip([(101, 0, None)], 42, [Both(29, 35)], 0x144, 6, 0x145),
    0x146: Clip([(88, 0, None)], 22, [Both(10, 16)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(90, 0, None)], 20, [Both(6, 13)], 0x146, 6, 0x147),
    0x148: Clip([(92, 0, None)], 28, [Swing(16, 23, L)], 0x147, 10, 0x148, step=True),
    # its fourth (94) strikes behind him: without it, and his leap of C1 at the end
    0x149: Clip([(98, 0, None)], 20, [Both(9, 13)], 0x148, 9, 0x149, step=True),
    0x14A: Clip([(102, 0, None)], 22, [Swing(8, 14, R)], 0x149, 6, 0x14A),
    0x14B: Clip([(115, 4, None)], 32, [Both(17, 22)], 0x14A, 9, 0x14B, step=True),
    # The highest rank, without end, out of his Musou.  A long cut with both swords leads in; then two whirls, a cut down out of a hop
    # and the long cut again, in turn.  151 and 14D end in the same frame of 226, so 14C fits behind both
    0x151: Clip([(226, 5, None)], 19, [Both(6, 13)], 0x14B, 6, 0x14B, step=True),
    0x14C: Clip([(205, 0, None)], 45, [Wave(24, OWN, R), Wave(41, RING, HIPS)], 0x151, 8, 0x14C, step=True),
    0x14D: Clip([(206, 0, 26), (226, 5, None)], 45, [Swing(11, 18, R), Wave(34, GREAT, HIPS)], 0x14C, 5, 0x14D),
    # triangle after a square hit
    C2: Clip([(117, 0, None)], 36, [Both(13, 24)], 0x140, 6, 0x154),
    C3: Clip([(119, 0, 33)], 33, [Swing(6, 13, L), Swing(14, 22, R)], 0x141, 6, 0x144, True),
    C3_TWO: Clip([(119, 33, None)], 35, [Swing(2, 14, R), Swing(17, 31, R)], C3, 4, 0x144, True),
    C3_END: Clip([(121, 0, None)], 60, [Swing(24, 38, FOOT), Wave(48, SMALL, HIPS)], C3_TWO, 4, 0x159),
    C4: Clip([(123, 0, None)], 40, [Swing(22, 28, R), Wave(24, OWN, R)], 0x142, 6, 0x155),
    C5: Clip([(125, 0, None)], 56, [Swing(37, 42, R), Wave(43, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(127, 0, 53)], 53, [Both(34, 41)], 0x144, 6, 0x155, True),
    C6_END: Clip([(127, 53, None)], 36, [Swing(18, 24, R), Wave(21, OWN_GREAT, R)], C6, 4, 0x15B),
    # triangle alone: C2, his leap with both swords, C5 and C4 of the other stance, C6 of the other stance; held: the long dash
    0x154: Clip([(117, 0, None)], 36, [Both(13, 24)], 'windup', 10, 0x154),
    0x155: Clip([(115, 3, None)], 30, [Both(18, 23)], 0x154, 9, 0x155, step=True),
    0x157: Clip([(126, 0, None)], 34, [Swing(10, 17, L), Swing(20, 28, L)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(124, 0, None)], 38, [Swing(22, 28, L), Wave(27, SMALL, HIPS)], 0x157, 8, 0x159),
    0x15B: Clip([(127, 40, None)], 52, [Swing(32, 37, R), Wave(36, GREAT, HIPS)], 0x159, 10, 0x15B),
    0x15C: Clip([(114, 14, None)], 34, [Swing(13, 22, L), Wave(20, RING, HIPS)], 'windup', 8, 0x15C),
}
# his own chain has the same lengths: 4, 7, 12 hits, and no end in rank 4
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x146, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK = 0x155, 0x157, 0x159, 0x15B    # his stock records: what the hit does to the other
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1F, 0x145),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146), 0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x1F, 0x148),
    0x149: Slot(0x149, 0x148, 0x1F, 0x149), 0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A), 0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14B),
    0x151: Slot(0x151, 0x14B, 0x18, 0x14B, power=0x1D),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x1B), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1B),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_TWO, power=0x14), C3_TWO: Slot(C3_TWO, None, 0xF, 0x144, False, C3_END, power=0x14),
    C3_END: Slot(C3_END, None, 0xF, AWAY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x3C), C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, FLURRY, False, C6_END, power=0x32), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x1CF, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1D0, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1D1, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1D2, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_TWO, C3_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    # Every square of the source is a dash, up to 11 units a frame; his own chain has 3.4, the fastest set 4.8
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    way={0x145: 0.5, 0x14B: 0.7, C2: 0.7, C4: 0.7, C5: 0.6, C6: 0.55, C6_END: 0.6, 0x154: 0.7, 0x155: 0.7, 0x157: 0.45,
         0x159: 0.6, 0x15B: 0.6, 0x15C: 0.4},
    low={C5: 0.6, C3_END: 0.3})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.5                                               # of the loop of the Musou, which runs 9.7 units a frame; stock 4 to 6
LOOP, LET_GO = (215, 0, 30, 30, WAY), (216, 0, 22, 22, WAY)
MOVESET = {
    0x15D: Move([(103, 0, 58, 58, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(126, 0, 86, 72, 0.6)], 0x15D, None, IDLE),
    0x163: Move([(105, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(104, 0, 24, 30, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(106, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(131, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(130, 0, 32, 34, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(132, 0, 57, 54, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 2, 36, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17B: Move([(89, 6, 40, 34, 1), (0, 0, 25, 25, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1 of the other stance, C2, then C4 of both stances
    0x17D: Move([(88, 0, 10, 9, 1), (88, 10, 17, 6, 1), (88, 17, 34, 36, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(117, 0, 13, 13, 1), (117, 13, 20, 6, 1), (117, 20, 24, 10, 1)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C4: Move([(123, 14, 22, 8, 1), (123, 22, 28, 10, 1), (123, 28, 30, 2, 1)], 0x1C4, (0x17E, -1), None, way=TRACK),
    0x1C5: Move([(124, 16, 22, 3, 1), (124, 22, 29, 7, 1), (124, 29, 72, 40, 1)], 0x1C5, (0x1C4, -1), IDLE, way=TRACK),
    # the second: N2, then the leap of C5
    0x17F: Move([(89, 0, 9, 37, 1), (89, 9, 18, 6, 1), (89, 18, 40, 46, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(125, 0, 8, 34, 1), (125, 8, 16, 15, 1)], 0x180, (0x17F, 45), None, way=TRACK),
    0x1C6: Move([(125, 16, 36, 30, 1)], 0x1C6, (0x180, -1), None, way=TRACK),
    0x1C7: Move([(125, 36, 43, 14, 1), (125, 43, 75, 72, 1)], 0x1C7, (0x1C6, -1), IDLE, way=TRACK),
    # the clash is won: the leap with both swords, then a whirl
    0x192: Move([(115, 0, 21, 43, 1), (115, 21, 25, 5, 1), (115, 25, 30, 12, 1), (226, 0, 10, 13, 1), (226, 10, 17, 6, 1),
                 (226, 17, 67, 81, 1)], 0x192, (0x1A0, 0), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: his fall, which 42 leads into
    # before the stage: he lets the swords whirl; victory: he walks in, raises one of them and holds it up
    0x3B: Move([(0, 0, 20, 20, 0), (225, 0, 119, 119, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(31, 110, 170, 80), 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 40, 40, 0), Walk(50), (31, 0, 110, 120, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he whirls both swords round himself and runs on while the button is held.  185-191 are a ring, each to its
    # cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 50, where
    # its second loop begins: so every cut is the same pose
    0x185: Move([(214, 112, 140, 20, 1), LOOP, LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: he swings out and dashes through, dashes once more, then the last blow
    0x194: Move([(216, 0, 50, 40, WAY)], 0x194),
    0x1CA: Move([(221, 0, 87, 66, 0.8)], 0x1CA, None, None, after=0x194),
    0x1CB: Move([(223, 0, 30, 18, 0.6), (223, 30, 50, 20, 0.6), (223, 50, 125, 66, 0.6)], 0x1CB, None, IDLE, after=0x1CA),
}
ACTS = {
    0x15D: Act(hits=[Both(16, 26)], cut=40),
    0x15E: Act(base=0x1C1, next=0, hits=[Swing(9, 22, L), Wave(20, RING, HIPS)], cut=56),
    0x161: Act(0x15E, base=0x1C3, next=0, hits=[Swing(9, 22, L), Wave(20, RING, HIPS)], cut=56),
    0x162: Act(hits=[Both(2, 16)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 12, L), Wave(3, SMALL, HIPS)], cut=44, blend=3),
    0x17B: Act(hits=[Swing(3, 12, R)], cut=52), 0x17C: Act(0x17B, hits=[Swing(3, 12, R)], cut=52),
    0x17D: Act(hits=[Swing(9, 15, L)]),
    0x185: Act(0x185, hits=[Swing(25, 34, R), Swing(62, 73, L)], start=50, cut=80, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=[Swing(5, 14, R), Swing(15, 23, L)], cut=30, power=(25, 25), base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x186, 0x185, [Swing(5, 14, R), Swing(15, 23, L)], cut=30, power=(25, 25), base=0x190, parent=0x190),
    0x194: Act(hits=[Swing(1, 7, L), Swing(28, 35, R)], start=0, blend=0, power=(25, 25)),
    0x1CA: Act(hits=[Swing(6, 22, R), Swing(31, 37, R)], start=0, blend=0, power=(25, 25)),
    0x1CB: Act(hits=[Swing(27, 34, R), Wave(31, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(28, 40, L)], start=8, cut=42), 0x182: Act(hits=[Swing(17, 27, R)], cut=28),
    0x183: Act(hits=[Swing(13, 25, L)], cut=27),
    0x184: Act(next=0x44, hits=[Swing(13, 23, R), Swing(33, 42, R)], start=8),
    0x198: Act(0x198, hits=[Swing(21, 33, L)], start=8, cut=35),
    0x199: Act(0x199, hits=[Swing(17, 27, R)], cut=28),
    0x19A: Act(0x184, next=0x44, hits=[Swing(13, 23, R), Swing(33, 42, R)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(107, 0, 0, LEAD_IN, 0), (107, 0, 8, 7, 0), (108, 0, 41, 41, 0)], 0x182: [(109, 0, 41, 41, 0)],
    0x183: [(108, 0, 41, 41, 0)],
    0x184: [(129, 0, 0, LEAD_IN, 0), (129, 0, 57, 62, 0)],
    0x198: [(108, 0, 0, LEAD_IN, 0), (108, 0, 41, 41, 0)], 0x199: [(109, 0, 41, 41, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(114, 10), reaction=0x15C, coarse=1.0, run_swing=([(87, 0, 36, 30, 0)], 3, 12),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 42), 0x183: (0x182, 28), 0x199: (0x198, 35)},
    # the second halves of his stock attacks, which are one clip here
    cleared=(0x1C0, 0x1C1, 0x1C2, 0x1C3, 0x1C8, 0x1C9, 0x1CC, 0x1CD, 0x1CE, 0x1CF, 0x1D0, 0x1D1, 0x1D2),
    near=10, to_saddle=(0x50,),
    # His clips that stay hold one sword: both new ones lie in their hands as in the stance
    regrip={'cues': {}, 'kinds': {}, 'each': True})
