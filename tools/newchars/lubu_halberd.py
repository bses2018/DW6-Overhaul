"""Lu Bu with the halberd and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

His body, outfits, voice and numbers stay his own.  docs/re/moveset_sets.md, section 4, has the reasons for the numbers.
All frame numbers are those of the faster clips (SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, Act, Move
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'lubu', 'halberd'                        # folder under movesets/
TITLE = 'Halberd (Dynasty Warriors 8)'
ABOUT = 'His single halberd again, with his moves and four weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '16Ryofu', 'P16_Ryofu.g1m', 16
WEAPON = 16                                             # of Dynasty Warriors 8
COSTUME = 'base:757'                                    # whose skeleton his clips are for
# The first five squares need 146 frames in the source, 127 so, 127 in his own chain.  Stance, runs, falls: as they are.
# 110 and 111 are a storm of two seconds and a blow with a long wind-up
SPEED = 1.15
OWN_SPEED = {**{k: 1.0 for k in range(86)}, 110: 1.7, 111: 1.7}
TWO = False
# Light Halberd, Sturdy Halberd, Royal Halberd, and Sky Piercer as the mythic one: the weapon he has in the novel
WEAPONS = (7119, 7120, 7122, 7121)
NAMES = (2480, 2481, 2483, 2482)
WEAPON_FLAGS, WEAPON_STYLE = 0, 4                       # one end, one hand
BOX = (-80.0, -5.0, -24.0, 325.0, 10.0, 50.0)

C2, C3, C3_TWO, C3_END, C4, C5, C5_END, C6, C6_TWO, C6_END = range(0x1DF, 0x1E9)
# His own stock rows: rings of 180, 252 and 304, and one of 425 of another officer
SMALL, RING, GREAT, GREATEST = 49, 71, 50, 145
FLIGHT = 112                                            # the wave of the endless part of his stock chain: 140 wide, 750 far
LEAP = 51                                               # a stock ring of 216, where others come down from a leap

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(86, 0, None)], 21, [Swing(13, 19)], 'idle', 6, 0x140),
    0x141: Clip([(87, 0, None)], 24, [Swing(17, 22)], 0x140, 6, 0x141),
    0x142: Clip([(88, 0, None)], 22, [Swing(12, 20)], 0x141, 6, 0x142),
    0x143: Clip([(89, 0, None)], 30, [Swing(21, 28)], 0x142, 6, 0x143),
    0x144: Clip([(91, 0, None)], 31, [Swing(17, 27)], 0x143, 6, 0x144),
    0x145: Clip([(93, 0, None)], 27, [Swing(13, 21)], 0x144, 6, 0x145),
    # The source ends here.  From the end of N6 the swings of the sixth triangle attack fit (docs, section 4), from those the
    # turns of the third one or N3; in the highest rank N4 leads in, then one of those
    # swings, the low cut and the leap of his last Musou blow (222, 223) and N4 again go round and round.  151 and 14D end in
    # the same frame of 89
    0x146: Clip([(115, 0, None)], 25, [Swing(12, 23)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(116, 0, None)], 32, [Swing(4, 11), Swing(20, 27)], 0x146, 6, 0x147),
    0x148: Clip([(105, 0, None), (106, 0, None)], 47, [Swing(16, 25), Swing(41, 47)], 0x147, 8, 0x148),
    0x151: Clip([(89, 0, None)], 30, [Swing(21, 28)], 0x148, 10, 0x143, step=True),
    0x14C: Clip([(115, 3, 25), (222, 16, 34)], 40, [Swing(9, 20), Wave(33, FLIGHT, HIPS)], 0x151, 10, 0x147, step=True),
    0x14D: Clip([(223, 14, 38), (89, 4, None)], 50, [Wave(18, LEAP, HIPS), Swing(41, 48)], 0x14C, 8, 0x144),
    # triangle after a square hit
    C2: Clip([(104, 0, None)], 40, [Swing(28, 35)], 0x140, 6, 0x154),
    C3: Clip([(105, 0, None)], 25, [Swing(16, 25)], 0x141, 6, 0x144),
    C3_TWO: Clip([(106, 0, None)], 23, [Swing(16, 23)], C3, 6, 0x144),
    C3_END: Clip([(107, 0, None)], 36, [Swing(20, 30)], C3_TWO, 6, 0x157),
    C4: Clip([(108, 0, None)], 54, [Swing(41, 49), Wave(44, RING, HIPS)], 0x142, 6, 0x155),
    C5: Clip([(109, 0, 43)], 43, [Swing(33, 37), Swing(38, 43)], 0x143, 6, 0x144, True),
    C5_END: Clip([(110, 0, None), (111, 0, None)], 140, [Swing(14, 66), Wave(125, GREAT, HIPS)], C5, 8, 0x15C),
    C6: Clip([(114, 0, None), (115, 0, 25)], 69, [Swing(26, 36), Swing(56, 67)], 0x144, 6, 0x144, True),
    C6_TWO: Clip([(116, 0, 32)], 32, [Swing(4, 11), Swing(20, 27)], C6, 6, 0x144, True),
    C6_END: Clip([(117, 0, None)], 74, [Swing(6, 12), Wave(44, GREATEST, HIPS)], C6_TWO, 6, 0x15B),
    # triangle alone: C2, C4, the end of C3, the swings of C6 one after the other, then C1; held: C1
    0x154: Clip([(104, 14, None)], 28, [Swing(14, 21)], 'windup', 9, 0x154),
    0x155: Clip([(108, 22, None)], 33, [Swing(19, 27)], 0x154, 12, 0x155),
    0x157: Clip([(107, 4, None)], 32, [Swing(16, 26)], 0x155, 12, 0x157),
    0x159: Clip([(114, 14, None), (115, 0, None)], 55, [Swing(13, 22), Swing(42, 53)], 0x157, 12, 0x159),
    0x15B: Clip([(103, 8, None)], 46, [Wave(25, GREATEST, HIPS)], 0x159, 12, 0x15B),
    0x15C: Clip([(103, 0, None)], 54, [Wave(33, RING, HIPS)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x146, 0x12, 22, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
PLAIN, HARD = 0x141, 0x148                              # his stock records: a hit in the chain, the last ones
LAUNCH, AWAY, SHOCK = 0x154, 0x158, 0x15B               # throws up, throws away, with a wave
ONE, TWICE = 0x19, 0x11                                 # power of a square with one swing and of each of two
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN, power=ONE), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN, power=ONE),
    0x142: Slot(0x142, 0x141, 0x1F, PLAIN, power=ONE), 0x143: Slot(0x143, 0x142, 0x1F, PLAIN, power=ONE),
    0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=ONE), 0x145: Slot(0x145, 0x144, 0x1E, 0x145, power=ONE),
    0x146: Slot(0x146, 0x145, 0x1E, 0x146, power=ONE), 0x147: Slot(0x147, 0x146, 0x1C, 0x147, power=TWICE),
    0x148: Slot(0x148, 0x147, 0x1C, HARD, power=TWICE), 0x151: Slot(0x151, 0x148, 0x18, HARD, power=ONE),
    0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x1A), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x1A),
    C2: Slot(C2, 0x140, 0xF, LAUNCH, power=0x32),
    C3: Slot(C3, 0x141, 0xF, 0x145, True, power=0x19), C3_TWO: Slot(C3_TWO, C3, 0xF, 0x145, True, power=0x19),
    C3_END: Slot(C3_END, C3_TWO, 0xE, AWAY, power=0x32),
    C4: Slot(C4, 0x142, 0xF, AWAY, power=0x32),
    C5: Slot(C5, 0x143, 0xF, 0x145, False, C5_END, power=0x14), C5_END: Slot(C5_END, None, 0xF, SHOCK, power=0x28),
    C6: Slot(C6, 0x144, 0xF, 0x145, False, C6_TWO, power=0x19), C6_TWO: Slot(C6_TWO, None, 0xF, 0x145, False, C6_END, power=0x19),
    C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, LAUNCH, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, 0x155, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, 0x157, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x23), 0x15A: Slot(0x159, 0x158, 8, AWAY, True, power=0x23),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, SHOCK, square=False, power=0x32),
    0x1A6: Slot(0x15C, 0x153, 2, SHOCK, square=False, power=0x37, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, SHOCK, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, SHOCK, square=False, power=0x41, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=7, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_TWO, C3_END, C5_END, C6_TWO, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(0x1C2, 0x1C3, 0x1C4, 0x1C5, 0x1C6),
    waves=True, link_steps=True, stiff=True, stride=4.0)    # units a frame; the source has 3.5 at this speed, his own chain 3.6

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, counters, throws
WAY = 0.5                                               # of the loop of the Musou, which runs 9 units a frame; stock 4 to 6
LOOP, LET_GO = (211, 0, 50, 50, WAY), (213, 0, 15, 15, WAY)
SPIN = (110, 27, 46, 21, 0)                             # one round over his head, while the other officer hangs in the air
MOVESET = {
    0x15D: Move([(94, 0, 63, 60, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(127, 0, 70, 73, 1)], 0x15E, None, IDLE),
    0x15F: Move([(101, 12, 90, 78, 1)], 0x15F, (0x15E, 44), IDLE),
    0x163: Move([(96, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(95, 0, 24, 30, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(97, 0, 7, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(120, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(119, 0, 15, 32, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(121, 0, 56, 54, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 72, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 72, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(86, 4, 41, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 6, 46, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(91, 6, 50, 51, 1), (0, 0, 28, 28, 0)], 0x17B, 0xC, IDLE, way=FIT),
    0x17D: Move([(86, 1, 22, 21, 1), (86, 22, 41, 38, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(104, 0, 26, 61, 1), (104, 26, 34, 10, 1), (104, 34, 72, 47, 1)], 0x17E, (0x17D, 19), IDLE, way=TRACK),
    0x17F: Move([(88, 0, 12, 30, 1), (88, 12, 21, 10, 1), (88, 21, 46, 44, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(110, 0, 27, 34, 0), SPIN, SPIN], 0x180, (0x17F, 40), None, way=TRACK),
    0x1C7: Move([SPIN, SPIN], 0x1C7, (0x180, -1), None, way=TRACK),
    0x1C8: Move([SPIN, SPIN], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(111, 47, 57, 10, 1), (111, 57, 91, 52, 1)], 0x1C9, (0x1C8, -1), IDLE, way=TRACK),
    # the clash is won: N1, C4, then the end of the Musou
    0x192: Move([(86, 0, 12, 30, 1), (86, 12, 22, 14, 1), (108, 0, 40, 66, 1), (108, 40, 51, 16, 1), (108, 51, 91, 123, 1)],
                0x192, (0x1A0, 0), None, way=TRACK),
    0x1C0: Move([(223, 26, 32, 14, 1), (223, 32, 90, 56, 1)], 0x1C0, (0x192, -1), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(0, 0, 30, 30, 0), (103, 0, 76, 80, 0), (0, 0, 30, 30, 0)], 0x3B, None, IDLE),
    0x3D: Move([(0, 0, 81, 81, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), (209, 40, 122, 95, 0), (103, 0, 76, 90, 0), (0, 0, 81, 81, 0)], 0x3C, None, 0x3D),
    # The long Musou: he swings to both sides and runs on while the button is held.  185-18D and 191 are a ring, each to its
    # cut; when the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins in frame 44, where
    # its loop begins: so every cut is the same pose
    0x185: Move([(209, 100, 122, 20, 1), (210, 0, 36, 24, WAY), LOOP, LOOP, LET_GO], 0x15E, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15E, None, IDLE),
    # the end: two wide swings, then the blow into the ground
    0x194: Move([(213, 0, 15, None, WAY), (222, 0, 43, None, WAY)], 0x194),
    0x1C1: Move([(223, 0, 90, 90, WAY)], 0x1C6, None, IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Swing(20, 30)], cut=54, power=30),
    0x15E: Act(hits=[Swing(6, 12), Wave(35, RING, HIPS)], follow=44, cut=64),
    0x15F: Act(hits=[Swing(20, 31)], cut=70),
    0x161: Act(0x15E, hits=[Swing(6, 12), Wave(35, RING, HIPS)], cut=66),
    0x162: Act(hits=[Swing(1, 10)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 6), Wave(3, SMALL, HIPS)], cut=46, blend=3),
    0x17B: Act(hits=[Swing(12, 24)], cut=60), 0x17C: Act(0x17B, hits=[Swing(12, 24)], cut=60),
    0x1C0: Act(hits=[Wave(14, GREAT, HIPS)]),
    0x185: Act(0x185, hits=[Swing(54, 64), Swing(76, 90)], start=44, cut=94, power=(25, 25), base=0x186),
    **{s: Act(0x186, hits=[Swing(10, 20), Swing(32, 46)], cut=50, power=(25, 25), base=s) for s in range(0x186, 0x18E)},
    0x191: Act(0x191, 0x185, [Swing(10, 20), Swing(32, 46)], cut=50, power=25, base=0x18D, parent=0x18D),
    0x194: Act(hits=[Swing(25, 33), Swing(39, 45)], start=0, blend=0, power=(25, 25)),
    0x1C1: Act(0x1C1, 0, hits=[Swing(26, 31), Wave(31, GREATEST, HIPS)], power=(50, 60), base=0x1C6),
    0x181: Act(hits=[Swing(20, 28)], start=8, cut=39), 0x182: Act(hits=[Swing(9, 16)], cut=28),
    0x183: Act(hits=[Swing(8, 16)], cut=27),
    0x184: Act(hits=[Swing(37, 45), Swing(67, 75)], start=8),
    0x198: Act(0x198, hits=[Swing(15, 22), Swing(40, 46)], start=8, cut=56),
    0x199: Act(0x199, hits=[Swing(7, 14), Swing(32, 38)], cut=48),
    0x19A: Act(0x184, hits=[Swing(37, 45), Swing(67, 75)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(98, 0, 0, LEAD_IN, 0), (98, 0, 10, 7, 0), (99, 0, 9, 6, 0), (99, 9, 39, 30, 0)], 0x182: [(100, 0, 39, 39, 0)],
    0x183: [(99, 0, 39, 39, 0)],
    0x184: [(118, 0, 0, LEAD_IN, 0), (118, 0, 114, 114, 0)],
    0x198: [(99, 0, 0, LEAD_IN, 0), (99, 0, 27, 24, 0), (100, 0, 28, 24, 0), (100, 28, 39, 15, 0)],
    0x199: [(99, 0, 27, 24, 0), (100, 0, 28, 24, 0), (100, 28, 39, 15, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(104, 14), reaction=0x167, coarse=1.0, run_swing=([(100, 0, 39, 32, 0)], 7, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 39), 0x183: (0x182, 28), 0x199: (0x198, 56)}, cleared=(), near=10,
    # his clips that stay have the two halves of his own weapon: the halberd lies in the right hand as in the stance
    regrip={'cues': {}, 'kinds': {}})
