"""Sun Shang Xiang with the wheels and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Body, outfits, voice and numbers stay her own; the bow stays as long as the set is off.  docs/re/moveset_sets.md, section 19, has
the reasons for the numbers.  A wheel in each hand: Swing(first, last, R) or (..., L) is the one that strikes, Both the two together.
She throws them, and they come back: in the source the joints of the weapons fly, so a thrown wheel hits where it is seen.
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, IDLE, LEAD_IN, LEVEL, SCALE, FIT, TRACK, WHOLE, Act, Move, Walk
from moveset import HIPS, Both, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'sunshangxiang', 'wheels'                # folder under movesets/
TITLE = 'Wheels (Dynasty Warriors 8)'
ABOUT = 'Two bladed wheels instead of the bow: she cuts with them and throws them, with her moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '07Sonshoukou', 'P07_Sonshoukou.g1m', 7
RECORDS = '28Sonsaku'                                   # her own attacks are arrows: what a blow does comes from Sun Ce
WEAPON = 7                                              # of Dynasty Warriors 8
COSTUME = 'base:728'                                    # whose skeleton her clips are for
SPEED = 1.0
OWN_SPEED = {88: 1.2, 89: 1.25, 90: 1.2, 92: 1.1, 94: 1.5, 95: 1.4, 96: 1.1, 103: 1.1, 104: 1.4, 105: 1.4, 106: 1.5, 107: 1.3, 108: 1.5,
             109: 1.3, 111: 1.5, 113: 1.2, 123: 1.2, 202: 1.4, 213: 1.4, 214: 1.5, 216: 1.4, 217: 1.4, 218: 1.4, 221: 1.4, 222: 1.4,
             223: 1.3, 224: 2.2}
TWO = True
# The source has one model for both hands: a ring that lies along z, with the grip at 0.  The game wants a weapon along x
MODEL_TURN = 90
# Iron Hoops, Wind & Fire Wheels, Astral Wheels, and Princess Wheels as the mythic one.  Not used: 7070, Battle Hoops
WEAPONS = (7069, 7071, 7072, 7073)
NAMES = (2435, 2437, 2438, 2439)
WEAPON_FLAGS, WEAPON_STYLE = 1, 3                       # one in each hand; the style of Liu Bei, Gan Ning and Zhang Liao
BOX = (-6.0, -2.0, -30.0, 75.0, 4.0, 60.0)              # the game sweeps its diagonal: across the ring
R, L = 1, 0
FOOT = 13                                               # hit type of the right foot, for her kicks

C2, C2_END, C3, C3_END, C4, C5, C6, C6_END = range(0x1DF, 0x1E7)
# Stock rows: rings of 180, 252 and 304, one of 425, and one of 475 that looks like the second
SMALL, RING, GREAT, GREATEST, WIDEST = 49, 71, 50, 145, 53

CLIPS = {
    # square chain: N1-N6; at the end of the sixth both wheels fly out and come back
    0x140: Clip([(87, 0, None)], 20, [Swing(10, 15, R)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 23, [Swing(15, 20, L)], 0x140, 6, 0x141),
    0x142: Clip([(89, 0, None)], 26, [Swing(17, 23, L)], 0x141, 6, 0x142),
    0x143: Clip([(90, 0, None)], 26, [Swing(16, 23, R)], 0x142, 6, 0x143),
    0x144: Clip([(92, 0, None)], 28, [Both(15, 24)], 0x143, 6, 0x144),
    0x145: Clip([(94, 0, None)], 45, [Both(21, 41)], 0x144, 6, 0x145),
    # out of her Musou: she throws one, then the other, then the first again
    0x146: Clip([(216, 0, None)], 39, [Swing(16, 37, R)], 0x145, 9, 0x146, step=True),
    0x147: Clip([(217, 0, 22)], 22, [Swing(3, 18, L)], 0x146, 4, 0x147),
    0x148: Clip([(217, 22, None)], 22, [Swing(3, 19, R)], 0x147, 4, 0x148),
    # her attack out of the run, a flurry on one knee, a low cut with both
    0x149: Clip([(95, 4, None)], 23, [Both(1, 20)], 0x148, 8, 0x149, step=True),
    0x14A: Clip([(214, 27, 70)], 43, [Swing(4, 14, L), Swing(18, 40, L)], 0x149, 9, 0x14A, step=True),
    0x14B: Clip([(222, 20, None)], 30, [Swing(12, 26, R)], 0x14A, 8, 0x14B),
    # The highest rank, without end, out of her Musou.  A dash that ends with both wheels out leads in; then she leaps and brings them
    # down, lets them circle far ahead of her, and dashes again, in turn.  151 and 14D end in the same frame of 218, so 14C fits
    # behind both
    0x151: Clip([(218, 0, None)], 41, [Both(2, 37)], 0x14B, 8, 0x14B, step=True),
    0x14C: Clip([(221, 0, None)], 57, [Swing(19, 50, R), Wave(19, RING, HIPS)], 0x151, 5, 0x14C),
    0x14D: Clip([(224, 8, 46), (218, 0, None)], 79, [Wave(7, GREAT, HIPS), Swing(41, 75, L)], 0x14C, 8, 0x14D),
    # triangle after a square hit
    C2: Clip([(104, 0, 29)], 29, [Swing(24, 29, R)], 0x140, 6, 0x154, True),
    C2_END: Clip([(105, 1, None)], 48, [Swing(16, 40, L)], C2, 3, 0x154),
    C3: Clip([(106, 0, None)], 54, [Swing(21, 26, L), Swing(41, 53, FOOT)], 0x141, 6, 0x155, True),
    C3_END: Clip([(107, 0, None)], 40, [Swing(1, 14, L), Swing(6, 26, R)], C3, 4, 0x155),
    C4: Clip([(108, 0, None)], 52, [Swing(27, 48, R), Wave(28, SMALL, HIPS)], 0x142, 6, 0x157),
    C5: Clip([(109, 0, None), (110, 0, None)], 66, [Swing(27, 56, L), Wave(36, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(111, 0, 72)], 72, [Both(27, 58)], 0x144, 6, 0x159, True),
    C6_END: Clip([(223, 0, None)], 74, [Swing(33, 47, R), Wave(47, WIDEST, HIPS)], C6, 6, 0x15B),
    # triangle alone: the kick of C1, a leap with both wheels, the two throws of the Musou, handsprings back with the wheels all
    # over the place, the leap that brings them down; held: she lifts both
    0x154: Clip([(103, 0, None)], 32, [Swing(14, 19, FOOT)], 'windup', 5, 0x154),
    0x155: Clip([(123, 0, None)], 42, [Both(13, 20)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(217, 0, None)], 44, [Swing(3, 18, L), Swing(25, 41, R)], 0x155, 9, 0x157, step=True),
    0x159: Clip([(213, 0, None)], 52, [Swing(3, 44, R), Swing(7, 44, L)], 0x157, 9, 0x159, step=True),
    0x15B: Clip([(221, 0, None)], 64, [Swing(19, 50, R), Wave(19, GREAT, HIPS)], 0x159, 9, 0x15B, step=True),
    0x15C: Clip([(102, 0, None)], 40, [Swing(22, 38, R), Wave(28, RING, HIPS)], 'windup', 8, 0x15C),
}
# her own chain has the same lengths: 4, 8, 12 hits, and no end in rank 4
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK = 0x155, 0x157, 0x159, 0x15B    # Sun Ce's records: what the hit does to the other
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1F, 0x145),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146), 0x147: Slot(0x147, 0x146, 0x1F, 0x147), 0x148: Slot(0x148, 0x147, 0x1C, 0x148),
    0x149: Slot(0x149, 0x148, 0x1F, 0x149), 0x14A: Slot(0x14A, 0x149, 0x1F, 0x149), 0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14A),
    0x151: Slot(0x151, 0x14B, 0x18, 0x14A, power=0x1E),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x2A), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x2A),
    C2: Slot(C2, 0x140, 0xF, UP, False, C2_END, power=0x1E), C2_END: Slot(C2_END, None, 0xF, UP, power=0x28),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_END, power=0x1E), C3_END: Slot(C3_END, None, 0xF, AWAY, power=0x1E),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x28), C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, FLURRY, False, C6_END, power=0x28), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x28),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, 0x1A8, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_END, C3_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    thrown=True,                                        # a wheel that is still away at a cut is back at once
    shown=True,                                         # her records hide the arrow that is not in her hand
    way={0x149: 0.35, 0x151: 0.5, C6_END: 0.3, 0x159: 0.5},
    low={C6_END: 0.6})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws
WAY = 0.8                                               # of the loop of the Musou, which runs 6.1 units a frame; stock 4 to 6
LOOP, LET_GO = (217, 0, 44, 44, WAY), (217, 0, 22, 22, WAY)
MOVESET = {
    0x15D: Move([(95, 0, 44, 44, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(202, 0, 55, 58, 1.3), (0, 0, 20, 20, 0)], 0x15E, None, IDLE),
    0x163: Move([(97, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(96, 0, 41, 33, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(98, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(114, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(113, 0, 48, 46, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(115, 0, 29, 29, 1), (0, 0, 24, 24, 0)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 2, 37, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 2, 37, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(103, 0, 54, 54, 1), (0, 0, 15, 15, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of her stock records, because the other officer plays his own clip beside this one.  17E,
    # 180 and 1C1 are kicks and stay hers; what were arrows are now thrown wheels
    0x17D: Move([(217, 0, 6, 7, 1), (217, 6, 22, 17, 1), (0, 0, 27, 27, 0)], 0x17D, 0xC, 0xC, way=TRACK),
    0x1C0: Move([(111, 15, 26, 30, 1), (111, 26, 72, 46, 1), (0, 0, 25, 25, 0)], 0x1C0, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(216, 0, 17, 37, 1), (216, 17, 39, 24, 1), (0, 0, 27, 27, 0)], 0x17F, 0xC, 0xC, way=TRACK),
    # the clash is won: one wheel, the other, then both
    0x192: Move([(217, 0, 3, 8, 1), (217, 3, 9, 6, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(217, 9, 22, 13, 1), (217, 22, 26, 11, 1), (217, 26, 44, 21, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(218, 0, 13, 19, 1), (218, 13, 41, 33, 1), (0, 0, 68, 68, 0)], 0x1C3, (0x1C2, -1), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: her fall, which 42 leads into
    # before the stage: she lets the wheels turn and kneels; victory: she walks in and waves with one
    0x3B: Move([(0, 0, 20, 20, 0), (212, 0, 99, 99, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 20, 20, 0), Walk(50), (31, 0, 295, 230, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: she runs on and throws one wheel after the other while the button is held.  185-191 are a ring, each to its
    # cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(216, 19, 39, 20, WAY), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: she dashes and throws both, leaps and brings them down, then a wide low cut
    0x194: Move([(218, 0, 41, 41, WAY)], 0x194),
    0x1C4: Move([(221, 0, 68, 68, WAY)], 0x194, None, None, after=0x194),
    0x1C5: Move([(222, 0, 66, 66, 1)], 0x1C7, (0x1C4, -1), IDLE, after=0x1C4),
}
THROWS = [Swing(3, 18, L), Swing(25, 41, R)]
ACTS = {
    0x15D: Act(hits=[Both(3, 23)], cut=36),
    0x15E: Act(base=0x15E, hits=[Swing(4, 10, R), Wave(38, RING, HIPS)], cut=58),
    0x161: Act(0x15E, hits=[Swing(4, 10, R), Wave(38, GREAT, HIPS)], cut=58),
    0x162: Act(hits=[Both(2, 14)]),
    0x165: Act(0x165, next=0x166, hits=[Swing(21, 40, R), Swing(21, 40, L)]), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Wave(3, SMALL, HIPS)], cut=36, blend=3),
    0x17B: Act(hits=[Swing(14, 19, FOOT)], cut=59), 0x17C: Act(0x17B, hits=[Swing(14, 19, FOOT)], cut=59),
    0x17D: Act(hits=[Swing(7, 19, L)]), 0x1C0: Act(hits=[Swing(31, 60, R)]), 0x17F: Act(hits=[Swing(37, 58, R)]),
    0x1A2: Act(0x192, hits=[Swing(8, 13, L)]), 0x1C2: Act(hits=[Swing(25, 41, R)]), 0x1C3: Act(hits=[Swing(20, 45, L)]),
    0x185: Act(0x185, 0x186, [Swing(23, 38, L), Swing(45, 61, R)], start=20, cut=64, power=(25, 25), parent=0x191),
    **{s: Act(0x186, s + 1, THROWS, cut=44, power=(25, 25), base=0x186, parent=s - 1) for s in range(0x186, 0x191)},
    0x191: Act(0x186, 0x185, THROWS, cut=44, power=(25, 25), base=0x186, parent=0x190),
    0x194: Act(next=0x1C4, hits=[Swing(2, 37, R), Swing(2, 37, L)], start=0, blend=0, power=(25, 25)),
    0x1C4: Act(0x1C4, next=0x1C5, hits=[Swing(19, 50, R), Wave(19, GREAT, HIPS)], start=0, blend=0, power=(25, 40), base=0x194),
    0x1C5: Act(0x1C5, next=0, hits=[Swing(32, 46, R), Wave(36, GREATEST, HIPS)], start=0, blend=0, power=(50, 60), base=0x1C4),
    0x181: Act(hits=[Swing(25, 33, L)], start=8, cut=39), 0x182: Act(hits=[Swing(14, 22, R)], cut=30),
    0x183: Act(hits=[Swing(10, 18, L)], cut=26),
    0x184: Act(hits=[Swing(36, 62, R), Swing(36, 62, L)], start=8, cut=92),
    0x198: Act(0x198, hits=[Swing(18, 26, L)], start=8, cut=34),
    0x199: Act(0x199, hits=[Swing(14, 22, R)], cut=30),
    0x19A: Act(0x184, hits=[Swing(36, 62, R), Swing(36, 62, L)], start=8, cut=92, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(99, 0, 0, LEAD_IN, 0), (99, 0, 7, 7, 0), (100, 0, 43, 43, 0)], 0x182: [(101, 0, 49, 49, 0)],
    0x183: [(100, 0, 43, 43, 0)],
    0x184: [(112, 0, 0, LEAD_IN, 0), (112, 0, 93, 93, 0)],
    0x198: [(100, 0, 0, LEAD_IN, 0), (100, 0, 43, 43, 0)], 0x199: [(101, 0, 49, 49, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(103, 5), reaction=0x15C, coarse=1.0, run_swing=([(87, 0, 36, 30, 0)], 6, 12),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 39), 0x183: (0x182, 30), 0x199: (0x198, 34)},
    stock_records=(0x17D, 0x17E, 0x1C0, 0x17F, 0x180, 0x1C1, 0x1A2, 0x1C2, 0x1C3),
    # the second halves of her stock attacks, which are one clip here
    cleared=(0x1C6, 0x1C7, 0x1C8),
    near=10, to_saddle=(0x50,),
    # Her clips that stay hold a bow: the wheels lie in the hands as in the stance.  Swing and hit of a blade, for Sun Ce's pole and
    # for her arrows
    regrip={'cues': {1: 0, 7: 6, 14: 0, 15: 0}, 'kinds': {2: 0, 3: 1, 10: 0}, 'each': True})
