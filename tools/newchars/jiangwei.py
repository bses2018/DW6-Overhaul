"""Jiang Wei for Dynasty Warriors 6: which files and moves he is made of.  Command: tools/newchars/kit.py.

Moves of Warriors Orochi Z on Zhao Yun's skeleton, body of Dynasty Warriors 8, spears of Warriors Orochi 3 Ultimate.
docs/re/new_characters.md has the reasons.
"""
from types import SimpleNamespace

from bullets import AREA, BALL, BLAST, ORB, SHOT, Row
from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, WHOLE, Act, Move, sway
from moveset import LEFT_HAND, ORB_SPEED, RIGHT_HAND, Clip, Link, Slot, Swing, Wave

MOVES, SKELETON = 1673, 202                             # LINKDATA1 of Warriors Orochi Z
HOST, HOST_BODY = '10Chouun', 'P10_Chouun.g1m'          # Zhao Yun: his own full set, one spear, nearest stance
HOST_OFFICER = 10
WEAPONS = (10327, 10328, 10329, 10330)                  # LINKFILE_000 of Warriors Orochi 3 Ultimate
# hit box along the spear; its thickness is Zhao Yun's
BOX = (-50.0, -17.0, -18.0, 300.0, 34.0, 36.0)
TWO, GRIP = False, None                                 # one weapon; held as it is
# Dynasty Warriors 8: outfits 1 and 2 are the two colours of the DW7 look, which he also has in Strikeforce 2: his evolved outfit
# belongs to it.  By folder the others; the older ones are costume packs.
FIRST = ('base:846', 'base:847')
LOOKS = {'dw3': ('dlc:957',), 'dw4': ('dlc:958',), 'dw5': ('dlc:959',), 'dw6': ('dlc:960',), 'dw8': ('base:844',)}
WO3U = 44                                               # his number there, for the looks (tools/wo3u/wo3u_outfit.py)
METAL = {'base:844': 0.2}                               # kit.METAL for the others; this armour is light already
POINT = 1                                               # hit type: the weapon in the right hand

# branch attacks: triangle after hit 1-5 (C2-C6 of the source), in slots that are free in Zhao Yun's set
C2, C3, C3_MORE, C3_LAST, C3_END, C4, C5, C6 = 0x1DF, 0x1E0, 0x1E1, 0x1E2, 0x1E3, 0x1E4, 0x1E5, 0x1E6

# his own bullet rows: numbers of his bullets.bin
ORBS, AT_TIP, MUSOU_BALL, IN_AIR = (20, 21, 22, 23), 28, 29, 30         # an orb for each rank of the held attack

CLIPS = {
    # square chain: N1-N5, N6, then N4 and N5 again, N9
    0x140: Clip([(129, 0, None)], 21, [Swing(11, 20)], 'idle', 8, 0x140),
    0x141: Clip([(130, 0, None)], 22, [Swing(12, 18)], 0x140, 8, 0x141),
    0x142: Clip([(131, 0, None)], 23, [Swing(7, 21)], 0x141, 7, 0x142),
    0x143: Clip([(133, 0, None)], 24, [Swing(12, 20)], 0x142, 8, 0x144),
    0x144: Clip([(135, 0, None)], 28, [Swing(11, 23)], 0x143, 8, 0x145),
    0x145: Clip([(143, 0, None)], 28, [Swing(12, 26)], 0x144, 8, 0x147),
    0x146: Clip([(133, 0, None)], 24, [Swing(12, 20)], 0x145, 8, 0x144),
    0x147: Clip([(135, 0, None)], 28, [Swing(11, 23)], 0x146, 8, 0x145),
    0x148: Clip([(136, 0, None)], 44, [Swing(14, 28)], 0x147, 8, 0x14A),
    # the endless pair of the highest rank: N6, then N4 + N5 in one clip, and N6 again
    0x151: Clip([(143, 0, None)], 28, [Swing(12, 26), Wave(18, 233)], 0x147, 8, 0x147),
    0x14C: Clip([(133, 0, 24), (135, 0, None)], 52, [Swing(12, 20), Swing(35, 47)], 0x151, 8, 0x145),
    0x14D: Clip([(143, 0, None)], 28, [Swing(12, 26), Wave(18, 233)], 0x14C, 8, 0x147),
    # triangle after a square hit
    C2: Clip([(138, 0, None)], 58, [Swing(35, 44)], 0x140, 8, 0x155),
    C3: Clip([(139, 0, None), (165, 0, None), (166, 0, None)], 53, [Swing(16, 24), Swing(36, 44)], 0x141, 8, 0x155, True),
    C3_MORE: Clip([(165, 0, None), (166, 0, None)], 39, [Swing(2, 10), Swing(22, 30)], C3, 5, 0x155, True),
    C3_END: Clip([(167, 0, None)], 34, [Swing(5, 20)], C3, 5, 0x157),
    C4: Clip([(140, 0, None)], 66, [Swing(30, 56)], 0x142, 10, 0x155),
    C5: Clip([(141, 0, None)], 44, [Wave(25, AT_TIP, POINT), Swing(18, 24)], 0x143, 8, 0x157),
    C6: Clip([(142, 0, None), (171, 0, None)], 86, [Swing(28, 39), Swing(64, 72)], 0x144, 8, 0x155),
    # triangle alone: C6, C5, C4, C1 one after the other; held: C1
    0x154: Clip([(142, 14, None)], 27, [Swing(14, 25)], 'windup', 10, 0x154),
    0x155: Clip([(171, 0, None)], 44, [Swing(22, 30)], 0x154, 8, 0x155),
    0x157: Clip([(141, 0, None)], 44, [Wave(25, AT_TIP, POINT), Swing(18, 24)], 0x155, 14, 0x157),
    0x159: Clip([(140, 8, None)], 66, [Swing(22, 48)], 0x157, 16, 0x159),
    0x15B: Clip([(137, 0, None)], 58, [Wave(38, ORBS[3], RIGHT_HAND)], 0x159, 14, 0x15B),
    0x15C: Clip([(137, 4, None)], 54, [Wave(34, ORBS[0], RIGHT_HAND)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
FLURRY, FINISH, STRONG, TIP, RING = 0x1D1, 0x1D5, 0x155, 0x157, 0x1A8       # stock records of Zhao Yun
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141),
    0x142: Slot(0x142, 0x141, 0x1F, 0x144), 0x143: Slot(0x143, 0x142, 0x1F, 0x142),
    0x144: Slot(0x144, 0x143, 0x1E, 0x145), 0x145: Slot(0x145, 0x144, 0x1E, 0x142, power=0x1E),
    0x146: Slot(0x146, 0x145, 0x1C, 0x147), 0x147: Slot(0x147, 0x146, 0x1C, 0x148),
    0x148: Slot(0x148, 0x147, 0x14, 0x142, power=0x23), 0x151: Slot(0x151, 0x147, 0x18, 0x14A),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x149), 0x14D: Slot(0x14D, None, 0x38, 0x14D),
    C2: Slot(C2, 0x140, 0xF, STRONG),
    C3: Slot(C3, 0x141, 0xF, FLURRY, True, C3_END, power=0x14),
    C3_MORE: Slot(C3_MORE, C3, 0xE, FLURRY, True, C3_END, power=0x14),
    C3_LAST: Slot(C3_MORE, C3_MORE, 0xC, FLURRY, False, C3_END, power=0x14),
    C3_END: Slot(C3_END, None, 0xF, FINISH),
    C4: Slot(C4, 0x142, 0xF, STRONG), C5: Slot(C5, 0x143, 0xF, TIP), C6: Slot(C6, 0x144, 0xF, STRONG),
    0x154: Slot(0x154, None, 0, STRONG, True),
    0x155: Slot(0x155, 0x154, 1, STRONG, square=False), 0x156: Slot(0x155, 0x154, 0xE, STRONG, True),
    0x157: Slot(0x157, 0x156, 2, TIP, square=False), 0x158: Slot(0x157, 0x156, 0xC, TIP, True),
    0x159: Slot(0x159, 0x158, 4, STRONG, square=False), 0x15A: Slot(0x159, 0x158, 8, STRONG, True),
    0x15B: Slot(0x15B, 0x15A, 8, RING, square=False),
    0x15C: Slot(0x15C, 0x153, 1, RING, square=False, power=0x32, row=ORBS[0]),
    0x1A6: Slot(0x15C, 0x153, 2, RING, square=False, power=0x37, row=ORBS[1]),
    0x1A7: Slot(0x15C, 0x153, 4, RING, square=False, power=0x3C, row=ORBS[2]),
    0x1A8: Slot(0x15C, 0x153, 8, RING, square=False, power=0x41, row=ORBS[3]),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=8, blend=5, settle=24, late=8, strong_action=0x155,
    swing_cue=1, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C3_LAST, C3_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(),
    stiff=True)                                         # some of Zhao Yun's attacks bend his spear; these spears are stiff

# number: (row of the source, kind, stock row with the picture and its scale, second choice of both, more)
BULLETS = {
    **{n: Row(0x10DB, ORB, (99, 10), (202, 8), follow=n + 4, speed=ORB_SPEED) for n in ORBS},   # C1: flies slowly ...
    **{n + 4: Row(0x10E0, BLAST, (74, 30), (201, 24), power=p) for n, p in zip(ORBS, (0x32, 0x37, 0x3C, 0x41))},   # ... and bursts
    AT_TIP: Row(0x10AB, AREA, (71, 6), (186, 4)),                                               # C5
    MUSOU_BALL: Row(0x10A7, BALL, (136, 19), (204, 30)),
    IN_AIR: Row(0x1162, SHOT, (140, 8), (149, 8)),
}


# ---- everything beside the attacks above.  WOZ: 148 start of the Musou, 149 + 150 turning spear, 151 its end when the
# button is let go, 152 its end when the gauge is empty; 38-40 = weapon against weapon: held, won, thrown back
TURNING, END = [(150, 0, 30, 30, 1), (151, 0, 86, 86, 1)], (0x186, 0x187, 0x189, 0x18A, 0x18B, 0x18C, 0x18D, 0x18E, 0x18F)
MOVESET = {
    0x15D: Move([(144, 0, 53, None, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(173, 0, 65, None, 1)], 0x15E, None, IDLE),
    0x15F: Move([(171, 0, 71, None, 1)], 0x15F, (0x15E, 40), IDLE),
    0x163: Move([(146, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(145, 0, 30, None, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(147, 0, 8, 11, 0)], 0x164, None, IDLE),
    # WOZ 209, 223, 224, 225: a turn and three thrusts downwards, each with a wave, one swing, then he falls and lands.
    # A jump of DW6 is over after 48 frames or so, and then the third thrust is the last that is seen
    0x165: Move([(162, 0, 22, 13, 0), (162, 22, 38, 14, 0), (168, 0, 10, None, 0)], 0x165, FALL, None, False, way=LEVEL),
    0x166: Move([(169, 0, 11, None, 0), (170, 0, 40, None, 0)], 0x166, None, 0x163, False, way=LEVEL),
    0x167: Move([(164, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x76: Move([(25, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(40, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(39, 0, 35, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(130, 6, 53, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(173, 12, 65, 74, 1)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(165, 8, 20, 9, 1), (166, 0, 20, 18, 1), (167, 24, 57, 32, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(139, 0, 5, 40, 0, True), (139, 5, 0, 39, 0, True)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C3: Move([(173, 16, 65, 71, 1)], 0x1C3, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(142, 0, 26, 37, 1), (142, 26, 42, 16, 1), (171, 0, 71, 46, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(172, 0, 8, 31, 1), (172, 8, 16, 8, 1)], 0x180, None, None, way=TRACK),
    0x1C0: Move([(172, 16, 36, 20, 1)], 0x1C0, None, None, way=TRACK),
    0x1C1: Move([(165, 0, 2, 9, 1), (165, 2, 20, 21, 1)], 0x1C1, (0x1C0, -1), None, way=TRACK),
    0x1C2: Move([(136, 5, 65, 81, 1)], 0x1C2, (0x1C1, -1), IDLE, way=TRACK),
    # the clash is won: N2, N4 + N5, N6, C6 with its leap
    0x192: Move([(130, 0, 9, 30, 1), (130, 9, 20, 11, 1), (130, 20, 28, 8, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C4: Move([(133, 6, 24, 18, 1), (135, 0, 28, 28, 1), (135, 28, 34, 14, 1)], 0x1C4, (0x192, -1), None, way=TRACK),
    0x1C5: Move([(143, 8, 28, 24, 1), (143, 28, 36, 16, 1)], 0x1C5, (0x1C4, -1), None, way=TRACK),
    0x1C6: Move([(142, 34, 42, 8, 1), (171, 4, 71, 78, 1)], 0x1C6, (0x1C5, -1), IDLE, way=TRACK),
    0x43: Move([(37, 0, 1, 1, 1)], 0x43, None, None, False, way=WHOLE),
    0x42: Move([(36, 0, 23, 22, 1)], 0x42, None, 0x43, False, way=WHOLE),
    # before the stage, victory
    0x3B: Move([(0, 0, 40, 40, 0), (132, 0, 69, 72, 0), (0, 0, 28, 28, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(38, 60, 160, 90), 0x3D, None, None, loop=True),
    # he waits as his host does, turns the spear and stands with it on his shoulder.  The camera is Zhao Yun's and comes so
    # near that he has to be exactly where the other one is (TRACK; less than one unit a frame)
    0x3C: Move([(0, 0, 70, 90, 0), (129, 0, 52, 52, 0), (130, 0, 53, 53, 0), (151, 0, 62, 62, 0),
                (38, 0, 60, 60, 0), *sway(38, 60, 90, 30)], 0x3C, None, 0x3D, way=TRACK),
    # The long Musou: the spear turns while the button is held.  185-18F and 191 are a ring, each to its cut; when the button
    # or the gauge ends, the cut leads into 194.  From the second round on 185 begins in
    # frame 34, which is frame 8 of 150
    0x185: Move([(148, 0, 3, 3, 1), (149, 0, 23, 23, 1), *TURNING], 0x15D, IDLE, IDLE),
    0x186: Move(TURNING, 0x15D, None, IDLE),
    0x191: Move([TURNING[0], *TURNING], 0x15D, None, IDLE),
    # the strike at the end, 215 frames as in the stock set: it goes on where 185-18E are cut, with the spear turning
    0x194: Move([(150, 0, 24, None, 0.4)], 0),
    0x1C8: Move([(150, 24, 30, None, 0.4), (150, 0, 8, None, 0.4)], 0, after=0x194),
    0x1C9: Move([(150, 8, 27, None, 0.4)], 0, after=0x1C8),
    0x1CA: Move([(150, 27, 30, None, 0.4), (150, 0, 16, None, 0.4)], 0, after=0x1C9),
    0x1CB: Move([(150, 16, 30, None, 0.4), (150, 0, 3, None, 0.4)], 0, after=0x1CA),
    0x1CC: Move([(150, 3, 30, 28, 0.4)], 0, after=0x1CB),
    0x1CD: Move([(152, 0, 24, 24, 0.4)], 0, after=0x1CC),
    0x1CE: Move([(152, 24, 110, 86, 0.4)], 0, None, IDLE, after=0x1CD),
}
ACTS = {
    0x15D: Act(hits=[Swing(19, 26)], cut=40, power=40),
    0x15E: Act(next=0, hits=[Swing(23, 35)], follow=40, power=50, square=0xF),
    0x161: Act(0x15E, 0, [Swing(23, 35)], power=80, square=0xE),
    0x15F: Act(next=0, hits=[Swing(22, 30)], parent=0x15E, power=50, base=0x1D5, square=0xE, gate=0x4E),
    0x162: Act(hits=[Swing(4, 11)]),
    0x165: Act(hits=[Wave(19, IN_AIR, POINT), Wave(28, IN_AIR, POINT)], power=30),
    0x166: Act(0x166, 0x163, [Wave(1, IN_AIR, POINT), Swing(31, 38)], power=30, base=0x165, blend=0),
    0x167: Act(0x167, base=0x164, blend=4),
    0x17B: Act(hits=[Swing(16, 32)], cut=66), 0x17C: Act(0x17B, hits=[Swing(16, 32)], cut=66),
    0x185: Act(0x185, hits=[Swing(3, 25), Swing(26, 55)], start=34, cut=56, power=(25, 30)),
    **{s: Act(0x186, hits=[Swing(0, 29), Swing(44, 64)], cut=30, power=(30, 60)) for s in END},
    0x191: Act(0x191, 0x185, [Swing(0, 37)], cut=38, power=30, base=0x18E, parent=0x18F),
    0x194: Act(hits=[Swing(3, 23)]),
    0x1CE: Act(hits=[Wave(20, MUSOU_BALL, LEFT_HAND), Swing(16, 22)], power=40),
    0x181: Act(hits=[Swing(17, 28)], start=8, cut=29), 0x182: Act(hits=[Swing(11, 26)], cut=30),
    0x183: Act(hits=[Swing(9, 20)], cut=21), 0x184: Act(hits=[Swing(40, 87)], start=8),
    0x198: Act(0x198, hits=[Swing(8, 26)], start=8, cut=27), 0x199: Act(0x199, hits=[Swing(0, 24)], cut=25),
    0x19A: Act(0x184, hits=[Swing(40, 87)], start=8, blend=8),
}
# two swings in turn, as in the source: the game plays 181, then 182 and 183 in turn.  154 in frame 21 is 155 in frame 0,
# 155 in frame 30 is 154 in frame 0
ON_HORSE = {
    0x44: [(28, 0, 120, 120, 0)],
    0x181: [(154, 0, 0, LEAD_IN, 0), (154, 0, 62, 62, 0)], 0x182: [(155, 0, 67, 67, 0)], 0x183: [(154, 0, 62, 62, 0)],
    0x184: [(156, 0, 0, LEAD_IN, 0), (156, 0, 127, 127, 0)],
    0x198: [(158, 0, 5, LEAD_IN, 0), (159, 0, 19, 19, 0), (161, 0, 48, 48, 0)], 0x199: [(160, 0, 25, 25, 0), (161, 0, 48, 48, 0)],
    0x77: [(33, 0, 17, 33, 0)],
}
FULL = SimpleNamespace(
    windup=(142, 14), loops={}, hurt=range(19, 25), block=16, flip=44, press=(38, 90), reaction=0x167, coarse=1.4,
    run_swing=([(154, 0, 20, None, 0), (155, 0, 40, None, 0)], 9, 21), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    after={0x182: (0x181, 29), 0x183: (0x182, 30), 0x199: (0x198, 27)},
    # follow-ups of Zhao Yun's flying thrust and of his strong chain
    cleared=(0x1CF, 0x1D0, *range(0x1D1, 0x1D7), *range(0x1DA, 0x1DF)))
