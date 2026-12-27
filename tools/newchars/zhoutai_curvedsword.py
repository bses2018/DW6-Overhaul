"""Zhou Tai with the curved sword and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own, and so does his own sword as long as the set is not chosen.
docs/re/moveset_sets.md, section 23, has the reasons for the numbers.  The scabbard is in the left hand, the sword in the right
one.  He draws for each cut and puts it back: the source says in which frames it is out (dw8_moves.drawn, SCABBARD).
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'zhoutai', 'curvedsword'                 # folder under movesets/
TITLE = 'Curved sword (Dynasty Warriors 8)'
ABOUT = 'A long curved sword that he draws for each cut and puts back into its scabbard, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '26Shuutai', 'N26_Shuutai.g1m', 26
WEAPON = 26                                             # of Dynasty Warriors 8
COSTUME = 'base:789'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {90: 1.1, 91: 1.1, 92: 1.15, 93: 1.4, 94: 1.25, 104: 1.3, 105: 1.2, 106: 1.15, 107: 1.1, 109: 1.2, 110: 1.3, 111: 1.25}
TWO = True
WEAPONS = (7205, 7207, 7208, 7209)                      # the empty scabbards: Claw Blade, Dawn, Twilight Blade, and Void as the mythic one
SECOND = (7210, 7212, 7213, 7214)                       # the swords, drawn.  7200-7204: both as one model; 7206 and 7211: Swift Blade
NAMES = (2530, 2532, 2533, 2534)
WEAPON_FLAGS, WEAPON_STYLE = 16, 3                      # another model in the right hand; the style of all with one in each
BOX = (-142.0, -6.0, -16.0, 152.0, 12.0, 16.0)          # corner and size, for the game sweeps the diagonal: along the scabbard
SECOND_BOX = (-24.0, -5.0, -12.0, 192.0, 10.0, 8.0)     # and from the end of the handle to the tip
SCABBARD = (0.0, 0.0, 1.0, 0.0), (34.0, 0.0, 0.0)       # the sword as the scabbard has it when it is in: turned round, 34 along it

CASE, BLADE = 0, 1                                      # hit types: the piece in the left hand, in the right one
# Stock rows: rings of 180, 252, 304, 425 and 475 on the ground around him; LEAP 216, STAMP 312.  FLIES: 150 wide, 800 far
SMALL, RING, GREAT, GREATEST, QUAKE = 49, 71, 50, 145, 53
LEAP, STAMP, FLIES = 51, 72, 129

C2, C2_END, C3, C3_TWO, C3_THREE, C3_END, C4, C4_END, C5, C6, C6_END = range(0x1DF, 0x1EA)

CLIPS = {
    # square chain: N1-N6, the three presses at the end of his C3, two long cuts, and the dash of his Musou
    0x140: Clip([(87, 0, None)], 24, [Swing(12, 17)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 29, [Swing(19, 25)], 0x140, 6, 0x141),
    0x142: Clip([(89, 0, None)], 31, [Swing(20, 26)], 0x141, 6, 0x142),
    0x143: Clip([(90, 0, None)], 32, [Swing(22, 27)], 0x142, 6, 0x143),
    0x144: Clip([(92, 0, None)], 35, [Swing(23, 29)], 0x143, 6, 0x144),
    0x145: Clip([(94, 0, None)], 38, [Swing(26, 31)], 0x144, 6, 0x145),
    0x146: Clip([(216, 14, None)], 37, [Swing(21, 26), Swing(31, 37)], 0x145, 8, 0x146, step=True),
    0x147: Clip([(217, 0, None)], 19, [Swing(2, 8), Swing(12, 18)], 0x146, 4, 0x147),
    0x148: Clip([(218, 2, None)], 40, [Swing(27, 34)], 0x147, 6, 0x148),
    0x149: Clip([(91, 0, None)], 32, [Swing(22, 27)], 0x148, 8, 0x149, step=True),
    0x14A: Clip([(93, 0, None)], 38, [Swing(25, 30)], 0x149, 8, 0x14A),
    0x14B: Clip([(212, 44, 50), (213, 0, None)], 45, [Swing(14, 19)], 0x14A, 8, 0x14B, step=True),
    # The highest rank, without end: four cuts of his Musou.  He begins each clip in the low stance with the sword put away and ends in it
    0x14C: Clip([(212, 0, None)], 46, [Swing(6, 11), Wave(26, RING, HIPS)], 0x14B, 4, 0x14C),
    0x14D: Clip([(214, 0, 68), (213, 32, None)], 75, [Swing(9, 14), Wave(44, GREAT, HIPS)], 0x14C, 4, 0x14D),
    # triangle after a square hit
    C2: Clip([(105, 0, 38)], 38, [Swing(30, 35, CASE)], 0x140, 6, 0x154, True),
    C2_END: Clip([(106, 0, None)], 44, [Swing(26, 34), Wave(30, SMALL, HIPS)], C2, 6, 0x155),
    C3: Clip([(107, 0, None), (108, 0, 15)], 52, [Swing(23, 32, CASE), Swing(42, 48, CASE)], 0x141, 6, 0x155, True),
    C3_TWO: Clip([(216, 18, None)], 33, [Swing(17, 22), Swing(27, 33)], C3, 6, 0x157, True),
    C3_THREE: Clip([(217, 0, None)], 19, [Swing(2, 8), Swing(12, 18)], C3_TWO, 4, 0x157, True),
    C3_END: Clip([(218, 0, None)], 46, [Swing(29, 36), Wave(33, STAMP, HIPS)], C3_THREE, 4, 0x159),
    C4: Clip([(109, 0, 44)], 44, [Swing(35, 40)], 0x142, 6, 0x159, True),
    C4_END: Clip([(219, 0, None)], 44, [Swing(24, 31), Wave(29, FLIES, HIPS)], C4, 6, 0x15B),
    C5: Clip([(110, 0, None)], 56, [Swing(41, 48), Wave(45, GREAT, HIPS)], 0x143, 6, 0x15B),
    C6: Clip([(111, 0, None)], 60, [Swing(38, 53)], 0x144, 6, 0x155, True),
    C6_END: Clip([(112, 0, None), (113, 0, None)], 70, [Swing(23, 29), Wave(58, GREATEST, HIPS)], C6, 4, 0x15B),
    # triangle alone: the lunge, the blow of C2 with the scabbard, two cuts of C3, the dash of C4, and C1: whoever stands around
    # him falls when the sword goes back in.  Held: the last cut of his Musou
    0x154: Clip([(103, 14, None)], 30, [Swing(10, 18)], 'windup', 6, 0x154),
    0x155: Clip([(105, 0, None)], 38, [Swing(30, 35, CASE)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(216, 14, None)], 37, [Swing(21, 26), Swing(31, 37)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(109, 0, None)], 46, [Swing(35, 40)], 0x157, 8, 0x159, step=True),
    0x15B: Clip([(104, 0, None)], 48, [Swing(4, 12), Wave(36, GREAT, HIPS)], 0x159, 8, 0x15B, step=True),
    0x15C: Clip([(213, 0, 3), (215, 28, 100)], 40, [Swing(8, 15), Wave(11, RING, HIPS)], 'windup', 4, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}               # his own chain has the same lengths: 4, 8, 12
UP, FLURRY, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x1A8       # his stock records: what the hit does to the other
TWICE = 0x14                                            # power of a square with two cuts, each
SLOTS = {
    **{s: Slot(s, s - 1 if s > 0x140 else None, 0x1F, s) for s in range(0x140, 0x14C)},
    0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x148: Slot(0x148, 0x147, 0x1C, 0x148),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146, power=TWICE), 0x147: Slot(0x147, 0x146, 0x1F, 0x147, power=TWICE),
    0x14C: Slot(0x14C, 0x14B, 0x38, 0x14C, power=0x24), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x24),
    C2: Slot(C2, 0x140, 0xF, UP, False, C2_END, power=0x1E), C2_END: Slot(C2_END, None, 0xF, AWAY, power=0x28),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_TWO, power=0x14), C3_TWO: Slot(C3_TWO, None, 0xF, FLURRY, False, C3_THREE, power=0x12),
    C3_THREE: Slot(C3_THREE, None, 0xF, FLURRY, False, C3_END, power=0x12), C3_END: Slot(C3_END, None, 0xF, AWAY, power=0x32),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=0x28), C4_END: Slot(C4_END, None, 0xF, AWAY, power=0x28),
    C5: Slot(C5, 0x143, 0xF, SHOCK, power=0x32),
    C6: Slot(C6, 0x144, 0xF, UP, False, C6_END, power=0x28), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x32), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x32),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, 0x15C, square=False, power=0x32),
    0x1A6: Slot(0x15C, 0x153, 2, 0x1A6, square=False, power=0x37, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, 0x1A7, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x41, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=4, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=0xEC, wave_cue=17,
    at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_END, C3_TWO, C3_THREE, C3_END, C4_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    # The dashes of the source go 25 to 55 units a frame, which looks like a jump from place to place.  His own have 27 at most
    fastest=24, way={0x14B: 0.5, 0x14D: 0.7, C3: 0.5, C4: 0.6, C5: 0.5, C6: 0.4, 0x154: 0.6, 0x159: 0.6})

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.8                                               # of the loop of the Musou, which runs 6.5 units a frame; stock 4 to 6
MOVESET = {
    0x15D: Move([(95, 0, 64, 64, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(103, 8, 43, 40, 0.6), (98, 0, 8, 8, 0.5), (99, 0, 31, 50, 0.5)], 0x15E, None, IDLE),
    0x163: Move([(203, 10, 10, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(202, 46, 75, 29, 0), (203, 0, 10, 10, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(24, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(117, 0, 2, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(116, 8, 38, 26, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(118, 0, 53, 53, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 0, 45, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 0, 45, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(87, 6, 24, 18, 1), (88, 10, 59, 51, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of his stock records, because the other officer plays his own clip beside this one.
    # The first: N1, N3, N5; the second: N4, N2, N6
    0x17D: Move([(87, 0, 12, 14, 1), (87, 12, 17, 5, 1), (87, 17, 51, 44, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(89, 0, 20, 36, 1), (89, 20, 26, 5, 1), (89, 26, 44, 18, 1)], 0x17E, (0x17D, 20), None, way=TRACK),
    0x1C0: Move([(92, 13, 24, 12, 1), (92, 24, 30, 5, 1), (92, 30, 58, 73, 1)], 0x1C0, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(0, 0, 20, 20, 0), (90, 0, 22, 25, 1), (90, 22, 27, 4, 1), (90, 27, 52, 55, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(88, 0, 19, 30, 1), (88, 19, 25, 4, 1), (88, 25, 46, 25, 1)], 0x180, (0x17F, 49), None, way=TRACK),
    0x1C1: Move([(94, 6, 26, 26, 1), (94, 26, 31, 5, 1), (94, 31, 68, 44, 1)], 0x1C1, (0x180, -1), IDLE, way=TRACK),
    # the clash is won: N2, N3, N4, then N6
    0x192: Move([(88, 6, 19, 15, 1), (88, 19, 30, 14, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(89, 6, 20, 15, 1), (89, 20, 42, 25, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(90, 14, 22, 7, 1), (90, 22, 40, 23, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(94, 20, 26, 6, 1), (94, 26, 31, 5, 1), (94, 31, 68, 89, 1)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # before the stage: he cuts once and puts the sword away; victory: he stands with the sword in its scabbard
    0x3B: Move([(0, 0, 40, 40, 0), (104, 0, 73, 100, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 185, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(28, 0, 41, 131, 0)], 0x3C, None, 0x3D),
    # The long Musou: he draws and cuts on the run, twice in each round, while the button is held.  185-191 are a ring, each to its
    # cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 16, where
    # its loop begins
    0x185: Move([(211, 141, 157, 16, 0), (212, 0, 52, 52, WAY), (212, 0, 22, 22, WAY)], 0x15E, IDLE, IDLE),
    0x186: Move([(212, 0, 52, 52, WAY), (212, 0, 22, 22, WAY)], 0x15E, (0x185, 68), IDLE),
    # the end: the dash, two low cuts, two quick ones, and the last
    0x194: Move([(213, 0, 43, 43, 0.5)], 0x194, (0x185, 68)),
    0x1C5: Move([(214, 0, 80, 74, 0.7)], 0x1C5, (0x194, -1), None, after=0x194),
    0x1C6: Move([(215, 0, 31, 31, 1)], 0x1C6, (0x1C5, -1), None, after=0x1C5),
    0x1C7: Move([(215, 31, 90, 59, 1), (215, 90, 205, 60, 1)], 0x1C0, None, IDLE, after=0x1C6),
}
CUTS = [Swing(6, 11), Swing(24, 30)]
ACTS = {
    0x160: Act(next=6, hits=[Swing(7, 12)]),
    0x15D: Act(hits=[Swing(18, 26, CASE)], cut=58),
    0x15E: Act(hits=[Swing(18, 29), Swing(40, 58)], cut=84),
    0x161: Act(0x15E, hits=[Swing(18, 29), Wave(52, GREAT, HIPS)], cut=84, power=(50, 50)),
    0x162: Act(hits=[Swing(9, 15), Swing(18, 24)]),
    0x164: Act(0x164, blend=5),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 8), Wave(1, RING, HIPS)], cut=50, blend=3),
    0x17B: Act(hits=[Swing(6, 11), Swing(27, 33)], cut=60, power=15), 0x17C: Act(0x17B, hits=[Swing(6, 11), Swing(27, 33)], cut=60, power=15),
    0x17D: Act(hits=[Swing(14, 19)]), 0x17E: Act(hits=[Swing(36, 41)]), 0x1C0: Act(hits=[Swing(12, 17)]),
    0x17F: Act(hits=[Swing(45, 49)]), 0x180: Act(hits=[Swing(30, 34)]), 0x1C1: Act(hits=[Swing(26, 31)]),
    0x1A2: Act(0x192, hits=[Swing(15, 22)], base=0x1A2), 0x1C2: Act(hits=[Swing(15, 22)]),
    0x1C3: Act(hits=[Swing(7, 13)]), 0x1C4: Act(hits=[Swing(6, 11)]),
    0x185: Act(0x185, hits=[Swing(22, 27), Swing(40, 46)], start=16, cut=68, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=CUTS, cut=52, power=(25, 25), base=s) for s in range(0x186, 0x191)},
    0x191: Act(0x186, 0x185, CUTS, cut=52, power=(25, 25), base=0x190, parent=0x190),
    0x194: Act(hits=[Swing(8, 14)], start=0, blend=0, power=30),
    0x1C5: Act(hits=[Swing(8, 14), Swing(38, 44)], start=0, blend=0, power=30),
    0x1C6: Act(hits=[Swing(6, 12), Swing(20, 25)], start=0, blend=0, power=25),
    0x1C7: Act(base=0x1C8, next=0, hits=[Swing(3, 11), Wave(6, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(11, 18)], start=8, cut=30), 0x182: Act(hits=[Swing(6, 16)], cut=28),
    0x183: Act(hits=[Swing(5, 15)], cut=28),
    0x184: Act(next=0x44, hits=[Swing(36, 44, CASE), Swing(58, 67)], start=8, power=(30, 45)),
    0x198: Act(0x198, hits=[Swing(11, 18)], start=8, cut=30),
    0x199: Act(0x199, hits=[Swing(6, 16)], cut=36),
    0x19A: Act(0x184, next=0x44, hits=[Swing(36, 44, CASE), Swing(58, 67)], start=8, blend=8, power=(40, 60)),
}
ON_HORSE = {
    0x44: [(36, 0, 90, 120, 0)],
    0x181: [(100, 0, 8, LEAD_IN, 0), (101, 0, 43, 46, 0)], 0x182: [(102, 4, 51, 47, 0)], 0x183: [(101, 0, 10, 15, 0), (101, 10, 43, 35, 0)],
    0x184: [(114, 0, 0, LEAD_IN, 0), (114, 0, 41, 41, 0), (115, 0, 63, 63, 0)],
    0x198: [(100, 0, 8, LEAD_IN, 0), (101, 0, 43, 46, 0)], 0x199: [(102, 4, 22, 18, 0), (101, 0, 0, 24, 0)],  # its cut is the pose in which 198 begins
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(213, 0), reaction=0x15D, coarse=1.0, run_swing=([(87, 4, 45, 36, 0)], 7, 12),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 30), 0x183: (0x182, 28), 0x199: (0x198, 30)},
    # the second halves of his stock attacks, which are one clip here
    cleared=(0x1C8, 0x1C9),
    near=10, soles=True, to_saddle=(0x50,),
    # his clips that stay hold one blade: here the sword is in its scabbard as in the stance.  Swing and hits are those of a blade already
    regrip={'cues': {}, 'kinds': {}, 'each': True})
