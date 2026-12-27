"""Sun Ce with the tonfas and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Body, outfits, voice and numbers stay Sun Ce's own.  docs/re/moveset_sets.md, section 14, has the reasons for the numbers.
A tonfa in each hand: Swing(first, last, R) or (..., L) is the hand that strikes, Both the two together; he kicks as well.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, IDLE, LEAD_IN, LEVEL, SCALE, FIT, TRACK, WHOLE, Act, Move, Walk
from moveset import HIPS, Both, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'sunce', 'tonfa'                         # folder under movesets/
TITLE = 'Tonfas (Dynasty Warriors 8)'
ABOUT = 'A tonfa in each hand instead of the spear, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '28Sonsaku', 'N28_Sonsaku.g1m', 28
WEAPON = 28                                             # of Dynasty Warriors 8
COSTUME = 'base:795'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {105: 1.1, 106: 1.4, 107: 1.1, 108: 1.2, 110: 1.5, 111: 1.15}
TWO = True
# The source has one model for both hands.  It lies along z with the long end towards -z; the game wants a weapon along x
MODEL_TURN = -90
# Oak Tonfa, Studded Tonfa, Infernal Tiger, and Conqueror's Roar as the mythic one.  Not used: 7222, Goblin Fist
WEAPONS = (7220, 7221, 7223, 7224)
NAMES = (2540, 2541, 2543, 2544)
WEAPON_FLAGS, WEAPON_STYLE = 1, 3                       # one in each hand; the style of Liu Bei, Gan Ning and Zhang Liao
BOX = (-31.0, -7.0, -20.0, 123.0, 14.0, 34.0)           # the whole tonfa: he thrusts with the short end and swings the long one
R, L = 1, 0
FOOT_R, FOOT_L = 13, 12                                 # hit types of the feet, for his kicks

C2, C3, C4, C4_END, C5, C6, C6_END = range(0x1DF, 0x1E6)
# Stock rows: rings of 180, 252 and 304, one of 425, and one of 475 that looks like the second
SMALL, RING, GREAT, GREATEST, WIDEST = 49, 71, 50, 145, 53
# what flies from his own spear in the endless part of his stock chain, through everybody: 150 wide, 800 far; and the smaller one
OWN, OWN_SMALL = 129, 128
HAND_WEAPON = 5                                         # hit type at which those start in his stock records

CLIPS = {
    # square chain: N1-N6
    0x140: Clip([(87, 0, None)], 21, [Swing(8, 14, R)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 22, [Swing(13, 19, L)], 0x140, 6, 0x141),
    0x142: Clip([(89, 0, None)], 22, [Swing(10, 16, L)], 0x141, 6, 0x142),
    0x143: Clip([(90, 0, None)], 24, [Swing(16, 21, R)], 0x142, 6, 0x143),
    0x144: Clip([(92, 0, None)], 30, [Swing(18, 23, FOOT_L)], 0x143, 6, 0x144),
    0x145: Clip([(94, 0, None)], 36, [Swing(23, 27, R)], 0x144, 6, 0x145),
    # his attack out of the run, a blow down and one up, then N2 and N3 again
    0x146: Clip([(102, 6, None)], 30, [Swing(18, 26, L)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(103, 0, None)], 19, [Swing(12, 16, L)], 0x146, 6, 0x147),
    0x148: Clip([(104, 0, None)], 28, [Swing(20, 25, R)], 0x147, 6, 0x148),
    0x149: Clip([(88, 4, None)], 18, [Swing(9, 15, L)], 0x148, 9, 0x149, step=True),
    0x14A: Clip([(89, 0, None)], 22, [Swing(10, 16, L)], 0x149, 6, 0x14A),
    # The highest rank, without end: the end of his Musou.  The lunge leads in; then two whirls, a high kick and the lunge again, in
    # turn.  151 and 14D end in the same frame of 220, so 14C fits behind both
    0x151: Clip([(220, 0, None)], 14, [Swing(4, 10, L)], 0x14A, 6, 0x14A, step=True),
    0x14C: Clip([(218, 0, None)], 41, [Wave(14, OWN, HAND_WEAPON), Wave(32, RING, HIPS)], 0x151, 8, 0x14C, step=True),
    0x14D: Clip([(219, 0, 42), (220, 0, None)], 56, [Swing(20, 25, FOOT_R), Wave(48, GREAT, HIPS)], 0x14C, 5, 0x14D),
    # triangle after a square hit
    C2: Clip([(106, 0, None)], 46, [Swing(30, 34, L)], 0x140, 6, 0x154),
    C3: Clip([(107, 0, None)], 44, [Swing(16, 21, L), Wave(24, OWN_SMALL, HAND_WEAPON)], 0x141, 6, 0x159),
    C4: Clip([(108, 0, None)], 40, [Swing(25, 29, R), Swing(30, 35, L)], 0x142, 6, 0x144, True),
    C4_END: Clip([(109, 0, None)], 34, [Swing(2, 6, L), Wave(8, SMALL, HIPS)], C4, 4, 0x159),
    C5: Clip([(110, 0, None)], 62, [Swing(40, 44, R), Wave(43, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(111, 0, 46)], 46, [Swing(27, 32, L), Wave(31, SMALL, HIPS)], 0x144, 6, 0x155, True),
    C6_END: Clip([(111, 46, None)], 26, [Swing(9, 16, FOOT_R), Wave(14, WIDEST, HIPS)], C6, 4, 0x15B),
    # triangle alone: C1; C6 with its kick; two whirls, a kick and a lunge, as at the end of his Musou; held: both tonfas down
    0x154: Clip([(105, 8, None)], 32, [Swing(14, 19, R)], 'windup', 5, 0x154),
    0x155: Clip([(111, 16, None)], 50, [Swing(11, 16, L), Swing(39, 46, FOOT_R)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(218, 5, None)], 33, [Swing(12, 16, R), Swing(25, 29, R)], 0x155, 9, 0x157, step=True),
    0x159: Clip([(219, 0, 50)], 40, [Swing(20, 25, FOOT_R), Wave(22, SMALL, HIPS)], 0x157, 6, 0x159),
    0x15B: Clip([(219, 40, None), (220, 0, None)], 44, [Swing(21, 26, L), Wave(23, GREAT, HIPS)], 0x159, 8, 0x15B),
    0x15C: Clip([(205, 22, None)], 50, [Swing(19, 26, L), Wave(23, RING, HIPS)], 'windup', 8, 0x15C),
}
# his own chain has the same lengths: 4, 8, 11 hits, and no end in rank 4
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14A, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK = 0x155, 0x157, 0x159, 0x15B    # his stock records: what the hit does to the other
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1F, 0x145),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146), 0x147: Slot(0x147, 0x146, 0x1F, 0x147), 0x148: Slot(0x148, 0x147, 0x1C, 0x148),
    0x149: Slot(0x149, 0x148, 0x1F, 0x149), 0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A),
    0x151: Slot(0x151, 0x14A, 0x18, 0x14A, power=0x1D),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x1D), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1D),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32), C3: Slot(C3, 0x141, 0xF, AWAY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=0x14), C4_END: Slot(C4_END, None, 0xF, AWAY, power=0x1E),
    C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, FLURRY, False, C6_END, power=0x28), C6_END: Slot(C6_END, None, 0xF, AWAY, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x28), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x28),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1A8, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C4_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    plain_links=True,                                   # his own chain begins again with a hit of its own
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    low={C5: 0.6, C6_END: 0.6})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.65                                              # of the loop of the Musou, which runs 7.7 units a frame; stock 4 to 6
LOOP, LET_GO = (213, 0, 51, 46, WAY), (215, 0, 22, 22, WAY)
MOVESET = {
    0x15D: Move([(95, 0, 75, 70, 1)], 0x15D, None, IDLE, way=SCALE),        # he dives forward and rolls
    0x15E: Move([(221, 0, 91, 80, 0.9)], 0x15E, None, IDLE),                # a flying kick
    0x163: Move([(97, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(96, 10, 50, 36, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(98, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(118, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(117, 0, 31, 32, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(119, 0, 58, 54, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 2, 36, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 2, 36, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(88, 6, 40, 40, 1), (0, 0, 29, 29, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1, N2, N3, then C2 throws him up
    0x17D: Move([(87, 0, 9, 12, 1), (87, 9, 14, 6, 1), (87, 14, 37, 41, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(88, 0, 13, 13, 1), (88, 13, 19, 9, 1), (88, 19, 20, 2, 1)], 0x17E, (0x17D, 18), None, way=TRACK),
    0x1C7: Move([(89, 4, 10, 7, 1), (89, 10, 16, 12, 1), (89, 16, 18, 6, 1)], 0x1C7, (0x17E, -1), None, way=TRACK),
    0x1C8: Move([(106, 10, 25, 20, 1)], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(106, 25, 30, 7, 1), (106, 30, 34, 6, 1), (106, 34, 42, 17, 1)], 0x1C9, (0x1C8, -1), None, way=TRACK),
    0x1CA: Move([(106, 42, 58, 40, 1)], 0x1CA, (0x1C9, -1), IDLE, way=TRACK),
    # the second: C1, then the two whirls
    0x17F: Move([(105, 0, 23, 40, 1), (105, 23, 27, 7, 1), (105, 27, 58, 47, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(213, 0, 15, 19, 1), (213, 15, 19, 4, 1), (213, 19, 27, 6, 1)], 0x180, (0x17F, 47), None, way=TRACK),
    0x1C5: Move([(213, 27, 38, 13, 1), (213, 38, 44, 7, 1), (213, 44, 51, 43, 1)], 0x1C5, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: a blow down, then one up
    0x192: Move([(103, 0, 12, 20, 1), (103, 12, 16, 8, 1), (103, 16, 21, 21, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C6: Move([(104, 0, 20, 30, 1), (104, 20, 25, 7, 1), (104, 25, 35, 41, 1)], 0x1C6, (0x192, -1), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: his fall, which 42 leads into
    # before the stage: he lets the tonfas whirl; victory: he walks in, one tonfa on his shoulder, and stays so
    0x3B: Move([(0, 0, 20, 20, 0), (212, 10, 105, 95, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), Walk(50), (28, 0, 41, 41, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he runs on in whirls while the button is held.  185-18F and 191 are a ring, each to its cut; when the
    # button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(212, 150, 170, 20, 1), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: a low dash with two thrusts and a third, two whirls and a kick, then the lunge
    0x194: Move([(214, 0, 16, 12, WAY), (216, 0, 39, 30, WAY), (217, 0, 19, 14, 1)], 0x194),
    0x1CB: Move([(218, 0, 41, 34, WAY), (219, 0, 44, 36, WAY)], 0x194, None, None, after=0x194),
    0x1C4: Move([(219, 44, 59, 12, 1), (220, 0, 57, 57, 1)], 0x1C4, None, IDLE, after=0x1CB),
}
WHIRLS = [Swing(14, 19, R), Swing(35, 40, L)]
ACTS = {
    0x15D: Act(hits=[Both(20, 34)], cut=58),
    0x15E: Act(hits=[Swing(25, 40, FOOT_R), Wave(41, RING, HIPS)], cut=62),
    0x161: Act(0x15E, hits=[Swing(25, 40, FOOT_R), Wave(41, RING, HIPS)], cut=62),
    0x162: Act(hits=[Swing(7, 20, R)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 8, R), Wave(3, SMALL, HIPS)], cut=44, blend=3),
    0x17B: Act(hits=[Swing(8, 16, L)], cut=59), 0x17C: Act(0x17B, hits=[Swing(8, 16, L)], cut=59),
    0x17E: Act(hits=[Swing(13, 22, L)]), 0x1C7: Act(hits=[Swing(7, 19, L)]), 0x1C9: Act(hits=[Swing(7, 13, L)]),
    0x1C5: Act(hits=[Swing(13, 21, L)]), 0x1A2: Act(0x192, hits=[Swing(20, 29, L)]),
    0x185: Act(0x185, hits=[Swing(34, 39, R), Swing(55, 60, L)], start=20, cut=66, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=WHIRLS, cut=46, power=(25, 25), base=s) for s in range(0x186, 0x190)},
    0x191: Act(0x191, hits=WHIRLS, cut=46, power=(25, 25), base=0x18F, next=0x185, parent=0x18F),
    0x194: Act(next=0x1CB, hits=[Swing(26, 31, L), Swing(37, 42, R)], start=0, blend=0, power=(25, 25)),
    0x1CB: Act(0x1CB, next=0x1C4, hits=[Swing(14, 18, R), Swing(50, 56, FOOT_R)], start=0, blend=0, power=(25, 25), base=0x194),
    0x1C4: Act(hits=[Swing(14, 19, L), Wave(16, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(23, 33, R)], start=8, cut=39, reach=True), 0x182: Act(hits=[Swing(6, 15, R)], cut=26, reach=True),
    0x183: Act(hits=[Swing(8, 18, R)], cut=26, reach=True),
    0x184: Act(hits=[Both(37, 42)], start=8, reach=True),
    0x198: Act(0x198, hits=[Swing(16, 26, R)], start=8, cut=34, reach=True),
    0x199: Act(0x199, hits=[Swing(6, 15, R)], cut=26, reach=True),
    0x19A: Act(0x184, hits=[Both(37, 42)], start=8, blend=8, reach=True),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(99, 0, 0, LEAD_IN, 0), (99, 0, 7, 7, 0), (100, 0, 43, 43, 0)], 0x182: [(101, 0, 43, 43, 0)],
    0x183: [(100, 0, 43, 43, 0)],
    0x184: [(115, 0, 0, LEAD_IN, 0), (115, 0, 45, 45, 0), (116, 0, 77, 72, 0)],
    0x198: [(100, 0, 0, LEAD_IN, 0), (100, 0, 43, 43, 0)], 0x199: [(101, 0, 43, 43, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(105, 8), reaction=0x15C, coarse=1.0, run_swing=([(87, 0, 36, 30, 0)], 6, 12),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 39), 0x183: (0x182, 26), 0x199: (0x198, 34)},
    cleared=(0x1C0, 0x1C1, 0x1C2, 0x1C3),               # hits with which his own chain begins again
    near=10, to_saddle=(0x50,),
    # His clips that stay hold a spear: both tonfas lie in their hands as in the stance, with the sound of a staff
    regrip={'cues': {1: 0, 7: 6}, 'kinds': {2: 6, 3: 7}, 'each': True})
