"""Taishi Ci with the twin rods and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Not the rods of the DW6 Special kit: those are his own moves with the PS2 content, and stay the default.  The author finds them slow,
so this one is quick: most squares are 20 to 25 frames and lead into one another.  docs/re/moveset_sets.md, section 20.
Body, outfits, voice and numbers stay his own.  His file is that of Sun Ce with other powers: the same clips, chain and records.
A rod in each hand: Swing(first, last, R) or (..., L) is the one that strikes, Both the two together (they take both hit channels,
so where a wave or another blow comes with it one rod has the hit); he kicks as well.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, IDLE, LEAD_IN, LEVEL, SCALE, FIT, TRACK, WHOLE, Act, Move, Walk
from moveset import HIPS, Both, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'taishici', 'rods'                       # folder under movesets/
TITLE = 'Twin Rods (Dynasty Warriors 8)'
ABOUT = 'A heavy rod in each hand, quick and flowing, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '23Taishiji', 'N23_Taishiji.g1m', 23
WEAPON = 23                                             # of Dynasty Warriors 8
COSTUME = 'base:779'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {86: 1.3, 87: 1.5, 88: 1.4, 89: 1.6, 91: 1.3, 93: 1.5, 94: 1.3, 102: 1.4, 103: 1.4, 104: 1.5, 105: 1.3, 106: 1.5, 108: 1.5,
             109: 1.4, 110: 1.5, 111: 1.5, 112: 1.5, 113: 2.0, 114: 1.4, 129: 1.4, 211: 1.4, 212: 1.4, 214: 1.4, 215: 1.4, 216: 1.5,
             217: 1.5, 219: 1.6, 220: 1.4}
TWO = True
# One model for both hands; it lies along x already.  Twin Rods, Tiger & Wolf, Imperial Rods, and Demon Rods as the mythic one.
# Not used: 7185, Chaos Rods.  7174 to 7183, ten models, are the blades of the weapon before this one
WEAPONS = (7184, 7186, 7187, 7188)
NAMES = (2515, 2517, 2518, 2519)
WEAPON_FLAGS, WEAPON_STYLE = 1, 3                       # one in each hand; the style of Liu Bei, Gan Ning and Zhang Liao
BOX = (-22.0, -12.0, -12.0, 156.0, 24.0, 24.0)          # without the tassels
R, L = 1, 0
FOOT_R, FOOT_L = 13, 12                                 # hit types of the feet, for his kicks

C2, C3, C3_TWO, C3_END, C4, C5, C6, C6_END = range(0x1DF, 0x1E7)
# Stock rows: rings of 180, 252 and 304, one of 425, and one of 475 that looks like the second
SMALL, RING, GREAT, GREATEST, WIDEST = 49, 71, 50, 145, 53
# what flies from the spear of Sun Ce, through everybody: 150 wide, 800 far; and the smaller one
FLIES, FLIES_SMALL = 129, 128
HAND_WEAPON = 5                                         # hit type at which those start

CLIPS = {
    # square chain: N1-N6
    0x140: Clip([(86, 0, None)], 21, [Swing(13, 17, R)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 23, [Swing(16, 20, L)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 24, [Both(17, 21)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 27, [Swing(18, 21, L), Swing(22, 25, R)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 24, [Both(15, 21)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 31, [Both(20, 25)], 0x144, 6, 0x145),
    # his Musou, which runs without a seam: two thrusts, the whirl in two halves, then a lunge
    0x146: Clip([(211, 0, 20)], 20, [Both(10, 19)], 0x145, 8, 0x146, step=True),
    0x147: Clip([(211, 20, None), (212, 0, None)], 27, [Both(8, 17)], 0x146, 4, 0x147),
    0x148: Clip([(214, 0, 19)], 19, [Swing(5, 10, R)], 0x147, 4, 0x148),
    0x149: Clip([(214, 19, None)], 21, [Swing(4, 8, L)], 0x148, 4, 0x149),
    0x14A: Clip([(220, 14, 50)], 26, [Both(13, 20)], 0x149, 8, 0x14A, step=True),
    # The highest rank, without end: the end of his Musou.  A kick and a turn lead in; then a kick, a blow out of the turn and another
    # kick, a leap from which both rods come down, and the turn again.  215, 216 and 217 lead into one another without a seam, and 151
    # and 14D end in the same frame of 215, so 14C fits behind both
    0x151: Clip([(215, 0, None)], 38, [Swing(7, 11, FOOT_R), Swing(20, 25, L)], 0x14A, 6, 0x14A, step=True),
    0x14C: Clip([(216, 0, None)], 49, [Swing(21, 26, R), Wave(45, RING, HIPS)], 0x151, 4, 0x14C),
    0x14D: Clip([(217, 0, 40), (215, 14, None)], 64, [Wave(30, GREAT, HIPS), Swing(47, 52, L)], 0x14C, 4, 0x14D),
    # triangle after a square hit
    C2: Clip([(103, 0, None)], 38, [Both(20, 26)], 0x140, 6, 0x154),
    C3: Clip([(104, 0, None)], 31, [Both(25, 30)], 0x141, 6, 0x144, True),
    C3_TWO: Clip([(106, 0, None), (108, 0, 14)], 43, [Swing(17, 21, R), Swing(38, 42, L)], C3, 4, 0x144, True),
    C3_END: Clip([(109, 0, None)], 36, [Swing(10, 14, R), Wave(12, FLIES_SMALL, HAND_WEAPON)], C3_TWO, 6, 0x159),
    C4: Clip([(110, 0, None)], 50, [Swing(26, 36, R), Wave(28, FLIES, HAND_WEAPON)], 0x142, 6, 0x159),
    C5: Clip([(111, 0, None)], 52, [Swing(26, 37, R), Wave(29, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(112, 0, 26)], 26, [Both(21, 26)], 0x144, 6, 0x155, True),
    C6_END: Clip([(113, 0, None), (114, 0, None)], 62, [Swing(37, 44, R), Wave(39, WIDEST, HIPS)], C6, 6, 0x15B),
    # triangle alone: the lunge of C1, his counter, the whirl of the Musou, the low turn, the leap; held: a turn with both
    0x154: Clip([(102, 4, None)], 32, [Both(15, 23)], 'windup', 5, 0x154),
    0x155: Clip([(129, 0, None)], 36, [Both(16, 22)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(214, 0, None)], 36, [Swing(5, 10, R), Swing(23, 27, L)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(220, 48, None)], 40, [Swing(9, 30, R), Wave(12, SMALL, HIPS)], 0x157, 8, 0x159, step=True),
    0x15B: Clip([(219, 14, None)], 48, [Swing(19, 27, R), Wave(21, GREAT, HIPS)], 0x159, 8, 0x15B, step=True),
    0x15C: Clip([(105, 0, None)], 44, [Swing(19, 23, R), Wave(20, RING, HIPS)], 'windup', 8, 0x15C),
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
    0x151: Slot(0x151, 0x14A, 0x18, 0x14A, power=0x1E),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x26), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x26),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_TWO, power=0x1E), C3_TWO: Slot(C3_TWO, None, 0xF, 0x144, False, C3_END, power=0x1E),
    C3_END: Slot(C3_END, None, 0xF, AWAY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x32), C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, UP, False, C6_END, power=0x28), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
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
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_TWO, C3_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    plain_links=True,                                   # his own chain begins again with a hit of its own
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    way={C6_END: 0.5}, low={C6_END: 0.7})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws
WAY = 0.65                                              # of the loop of the Musou, which runs 7.5 units a frame; stock 4 to 6
LOOP, LET_GO = (214, 0, 40, 40, WAY), (214, 0, 20, 20, WAY)
MOVESET = {
    0x15D: Move([(94, 0, 33, 38, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(220, 14, 101, 92, 1.1)], 0x15E, None, IDLE),              # the lunge, and a low turn with both
    0x163: Move([(96, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(95, 0, 31, 31, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(97, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(120, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(118, 0, 10, 10, 0), (119, 0, 21, 21, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(121, 0, 37, 50, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(86, 2, 39, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(86, 2, 39, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(87, 8, 42, 40, 1), (0, 0, 29, 29, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1, N2, N3, then C2 throws him up
    0x17D: Move([(86, 0, 13, 12, 1), (86, 13, 17, 6, 1), (86, 17, 39, 41, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(87, 0, 16, 13, 1), (87, 16, 20, 9, 1), (87, 20, 21, 2, 1)], 0x17E, (0x17D, 18), None, way=TRACK),
    0x1C7: Move([(88, 10, 17, 7, 1), (88, 17, 21, 12, 1), (88, 21, 24, 6, 1)], 0x1C7, (0x17E, -1), None, way=TRACK),
    0x1C8: Move([(103, 4, 15, 20, 1)], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(103, 15, 20, 7, 1), (103, 20, 26, 6, 1), (103, 26, 34, 17, 1)], 0x1C9, (0x1C8, -1), None, way=TRACK),
    0x1CA: Move([(103, 34, 58, 40, 1)], 0x1CA, (0x1C9, -1), IDLE, way=TRACK),
    # the second: C1, then the whirl
    0x17F: Move([(102, 0, 19, 40, 1), (102, 19, 27, 7, 1), (102, 27, 44, 47, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(214, 0, 5, 19, 1), (214, 5, 10, 4, 1), (214, 10, 14, 6, 1)], 0x180, (0x17F, 47), None, way=TRACK),
    0x1C5: Move([(214, 14, 23, 13, 1), (214, 23, 27, 7, 1), (214, 27, 40, 43, 1)], 0x1C5, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: a blow down, then his counter
    0x192: Move([(106, 0, 17, 20, 1), (106, 17, 21, 8, 1), (106, 21, 25, 21, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C6: Move([(129, 0, 16, 30, 1), (129, 16, 22, 7, 1), (129, 22, 46, 41, 1)], 0x1C6, (0x192, -1), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: his fall, which 42 leads into
    # before the stage: he lets the rods whirl; victory: he walks in and stands with both at his side
    0x3B: Move([(0, 0, 20, 20, 0), (210, 66, 128, 95, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), Walk(50), (28, 0, 41, 41, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: he runs on in whirls while the button is held.  185-18F and 191 are a ring, each to its cut; when the
    # button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(212, 0, 11, 20, 1), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: a kick and a turn, a kick, a blow and a kick, then the leap from which both rods come down
    0x194: Move([(215, 0, 39, 39, WAY)], 0x194),
    0x1CB: Move([(216, 0, 49, 49, WAY)], 0x194, None, None, after=0x194),
    0x1C4: Move([(217, 0, 69, 69, 1)], 0x1C4, None, IDLE, after=0x1CB),
}
WHIRLS = [Swing(5, 10, R), Swing(23, 27, L)]
ACTS = {
    0x15D: Act(hits=[Swing(10, 21, R)], cut=32),
    0x15E: Act(hits=[Swing(13, 21, R), Wave(47, RING, HIPS)], cut=70),
    0x161: Act(0x15E, hits=[Swing(13, 21, R), Wave(47, RING, HIPS)], cut=70),
    0x162: Act(hits=[Swing(2, 11, R)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 8, R), Wave(3, SMALL, HIPS)], cut=40, blend=3),
    0x17B: Act(hits=[Swing(8, 13, L)], cut=59), 0x17C: Act(0x17B, hits=[Swing(8, 13, L)], cut=59),
    0x17E: Act(hits=[Swing(13, 22, L)]), 0x1C7: Act(hits=[Swing(7, 19, L)]), 0x1C9: Act(hits=[Swing(7, 13, L)]),
    0x1C5: Act(hits=[Swing(13, 21, L)]), 0x1A2: Act(0x192, hits=[Swing(20, 29, L)]),
    0x185: Act(0x185, hits=[Swing(25, 30, R), Swing(43, 47, L)], start=20, cut=60, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=WHIRLS, cut=40, power=(25, 25), base=s) for s in range(0x186, 0x190)},
    0x191: Act(0x191, hits=WHIRLS, cut=40, power=(25, 25), base=0x18F, next=0x185, parent=0x18F),
    0x194: Act(next=0x1CB, hits=[Swing(7, 11, FOOT_R), Swing(20, 25, L)], start=0, blend=0, power=(25, 25)),
    0x1CB: Act(0x1CB, next=0x1C4, hits=[Swing(21, 26, R), Swing(44, 49, FOOT_R)], start=0, blend=0, power=(25, 25), base=0x194),
    0x1C4: Act(hits=[Swing(28, 34, R), Wave(30, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Both(18, 25)], start=8, cut=38, reach=True), 0x182: Act(hits=[Both(5, 12)], cut=25, reach=True),
    0x183: Act(hits=[Both(5, 12)], cut=25, reach=True),
    0x184: Act(hits=[Both(32, 39)], start=8, cut=72, reach=True),
    0x198: Act(0x198, hits=[Both(13, 20)], start=8, cut=33, reach=True),
    0x199: Act(0x199, hits=[Both(5, 12)], cut=25, reach=True),
    0x19A: Act(0x184, hits=[Both(32, 39)], start=8, cut=72, blend=8, reach=True),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    # The squares of the source (99 and 100, the same clip twice) go upwards, 200 above the ground: from a horse of this game they hit
    # nobody.  So each square is the whirl of the triangle attack: both rods come down beside the horse, one on each side.
    # All of them are cut in frame 44 of the source, so each fits behind each
    0x181: [(117, 14, 14, LEAD_IN, 0), (117, 14, 62, 48, 0)], 0x182: [(117, 19, 62, 43, 0)], 0x183: [(117, 19, 62, 43, 0)],
    0x184: [(117, 0, 0, LEAD_IN, 0), (117, 0, 81, 81, 0)],
    0x198: [(117, 19, 19, LEAD_IN, 0), (117, 19, 62, 43, 0)], 0x199: [(117, 19, 62, 43, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(102, 4), reaction=0x15C, coarse=1.0, run_swing=([(86, 0, 38, 30, 0)], 10, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 38), 0x183: (0x182, 25), 0x199: (0x198, 33)},
    cleared=(0x1C0, 0x1C1, 0x1C2, 0x1C3),               # hits with which his own chain begins again
    near=10, soles=True, to_saddle=(0x50,),
    # His clips that stay hold a spear: both rods lie in their hands as in the stance, with the sound of a staff
    regrip={'cues': {1: 0, 7: 6}, 'kinds': {2: 6, 3: 7}, 'each': True})
