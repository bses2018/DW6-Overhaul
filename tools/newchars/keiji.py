"""Keiji Maeda (Warriors Orochi 3 Ultimate, character 66) for officer slot 50.  Command: tools/newchars/kit.py.

Body, moves, waves and spears come from that game alone; the true effects of his waves from Musou Orochi Z
(tools/woz/orochi_effects.py).  docs/re/new_characters.md 16 has the reasons for the numbers.
Clip 200 + n is clip n of the second part (Musou, dash, air).

Every charge combo is whole: triangle again and again leads to the last blow that the source has, at every rank of the
Renbu.
"""
from types import SimpleNamespace

from bullets import AREA, BLAST, Own
from fullset import FALL, FAST, FIT, IDLE, LEAD_IN, LEVEL, RUN, SCALE, TRACK, ENDS, Act, Move, Walk, sway
from moveset import Clip, Link, Slot, Swing, Wave

MOVES, MOVES_2, SKELETON = 6858, 7181, 7960             # LINKFILE_000 of Warriors Orochi 3 Ultimate
HOST, HOST_BODY = '16Ryofu', 'P16_Ryofu.g1m'            # Lu Bu: a tall man with a pole weapon, limbs of the same length
HOST_OFFICER = 16
WEAPONS = (10415, 10416, 10417, 10418)
WEAPON_NAMES = 'Double Pike', 'Snake Tongue', 'Ogre Horn', 'Divine Mandible'
# '' = outfits 1 and 2: red with fair hair, grey and green with dark red hair; then the other body in its two colours
BODIES = {'': (7960, (8436, 8437)), 'dw7': (7959, (8434,)), 'dw8': (7959, (8435,))}
SIZES = {6858: 2191280, 7181: 808304, 7959: 877176, 7960: 795552, 8434: 1747708, 8436: 873892}
TWO, GRIP = False, None
WEAPON_FLAGS = 0
BOX = (-75.0, -17.0, -20.0, 355.0, 34.0, 40.0)

(C2, C2_TWO, C2_END, C3, C3_TWO, C3_END, C4, C4_TWO, C4_THREE, C4_FOUR, C4_END, C5, C6, C6_END) = range(0x1DF, 0x1ED)
ONE, TWO_T, THREE = range(0x154, 0x157)                 # triangle alone: C1
MUSOU_END, DASH_END = 0x1C1, 0x1C5
# his own bullet rows
GUST, SLAM, QUAKE, STAMP = range(20, 24)
GUST_SLOT, SLAM_SLOT, GOLD_SLOT = 122, 141, 275         # docs/re/guest_bullets.md; the first is Tadakatsu's

CLIPS = {
    # square chain N1-N7 is that of the source, 72 and 73 are its endless pair
    0x140: Clip([(67, 0, None)], 21, [Swing(12, 20)], 'idle', 6, 0x140),
    0x141: Clip([(68, 0, None)], 27, [Swing(13, 22)], 0x140, 6, 0x141),
    0x142: Clip([(69, 0, None)], 27, [Swing(13, 22)], 0x141, 6, 0x142),
    0x143: Clip([(70, 0, None), (72, 0, None)], 29, [Swing(18, 26)], 0x142, 6, 0x143),
    0x144: Clip([(73, 0, None)], 25, [Swing(10, 18)], 0x143, 6, 0x144),
    0x145: Clip([(72, 0, None)], 16, [Swing(5, 13)], 0x144, 6, 0x145),
    0x146: Clip([(73, 0, None)], 25, [Swing(10, 18)], 0x145, 6, 0x146),
    # the last blow of the short chain, a deep sweep; then that of the long one, he whirls, leaps and strikes the ground
    0x147: Clip([(71, 14, None)], 22, [Swing(6, 16)], 0x146, 8, 0x147),
    0x148: Clip([(74, 0, None)], 54, [Swing(38, 47), Wave(46, GUST)], 0x147, 8, 0x148),
    # highest rank: out of the crouch, then the endless pair of the source, now and then with the deep sweep
    0x151: Clip([(100, 24, None)], 26, [Swing(14, 24)], 0x148, 8, 0x143),
    0x14C: Clip([(72, 0, 16), (73, 0, None)], 41, [Swing(5, 13), Swing(26, 34)], 0x151, 8, 0x147),
    0x14D: Clip([(72, 0, 16), (71, 14, None)], 38, [Swing(5, 13), Swing(22, 32)], 0x14C, 8, 0x144),
    # C2: up, a sweep out of the knees, a blow with a wave
    C2: Clip([(99, 0, None)], 34, [Swing(22, 32)], 0x140, 6, 0x154),
    C2_TWO: Clip([(100, 0, None)], 48, [Swing(38, 48)], C2, 6, 0x144),
    C2_END: Clip([(101, 0, None)], 56, [Swing(33, 42), Wave(40, GUST)], C2_TWO, 6, 0x157),
    # C3: over the shoulder, he whirls ahead, a leap into the ground
    C3: Clip([(102, 0, None)], 43, [Swing(25, 33)], 0x141, 6, 0x144),
    C3_TWO: Clip([(103, 0, None)], 52, [Swing(24, 34), Swing(35, 45)], C3, 6, 0x144),
    C3_END: Clip([(104, 0, None)], 54, [Swing(32, 40), Wave(40, SLAM)], C3_TWO, 6, 0x15B),
    # C4: the spear whirls round him, up to four times, and from every round the last wide blow
    C4: Clip([(105, 0, None), (106, 0, 27)], 50, [Swing(23, 36), Swing(37, 50)], 0x142, 6, 0x144, True),
    C4_TWO: Clip([(106, 0, 27)], 27, [Swing(1, 13), Swing(14, 26)], C4, 4, 0x144, True),
    C4_THREE: Clip([(106, 0, 27)], 27, [Swing(1, 13), Swing(14, 26)], C4_TWO, 4, 0x144, True),
    C4_FOUR: Clip([(106, 0, 27)], 27, [Swing(1, 13), Swing(14, 26)], C4_THREE, 4, 0x144, True),
    C4_END: Clip([(108, 0, None)], 46, [Swing(4, 31), Wave(30, SLAM)], C4_FOUR, 4, 0x15B),
    # C5: he whirls it over his head and drives it into the ground
    C5: Clip([(109, 0, None), (110, 0, None)], 60, [Swing(27, 36), Wave(30, SLAM)], 0x143, 6, 0x15B),
    # C6: the source has none.  Its second attack behind the third square, then the stamp of the Musou that waits
    C6: Clip([(107, 10, 54)], 43, [Swing(23, 36)], 0x144, 10, 0x144, True),
    C6_END: Clip([(207, 34, 104)], 56, [Wave(28, QUAKE)], C6, 14, 0x15B),
    # Triangle alone is C1: over his head, round and round, then he throws it up and plants it
    ONE: Clip([(94, 30, None)], 37, [Swing(8, 30)], 'windup', 6, 0x154),
    TWO_T: Clip([(95, 0, None), (96, 0, None)], 69, [Swing(18, 34), Swing(50, 66)], ONE, 6, 0x144),
    THREE: Clip([(97, 0, None), (98, 0, None)], 70, [Swing(9, 20), Swing(43, 50)], TWO_T, 6, 0x157),
    0x15C: Clip([(104, 8, None)], 48, [Swing(24, 32), Wave(32, SLAM)], 'windup', 10, 0x15B),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x146, 0x12, 20, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
# stock records of Lu Bu: a blow, the last ones of the chain; one that throws up, away; one with a wave
PLAIN, HARD, UP, AWAY, WAVE = 0x141, 0x148, 0x154, 0x158, 0x15B


def part(clip, parent, role, power, more=True, then=0):
    """a triangle attack: at every rank"""
    return Slot(clip, parent, 0xF if parent else 0, role, more, then, not then, power)


SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1E, 0x145),
    0x146: Slot(0x146, 0x145, 0x1E, 0x146), 0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x1C, HARD, power=0x28),
    0x151: Slot(0x151, 0x148, 0x18, HARD), 0x14C: Slot(0x14C, 0x151, 0x3F, HARD, power=0x19),
    0x14D: Slot(0x14D, None, 0x38, HARD, power=0x19),
    C2: part(C2, 0x140, UP, 0x28), C2_TWO: part(C2_TWO, C2, 0x145, 0x28), C2_END: part(C2_END, C2_TWO, WAVE, 0x32, False),
    C3: part(C3, 0x141, 0x145, 0x23), C3_TWO: part(C3_TWO, C3, 0x145, 0x1E), C3_END: part(C3_END, C3_TWO, WAVE, 0x37, False),
    C4: part(C4, 0x142, 0x145, 0x14, True, C4_END), C4_TWO: part(C4_TWO, C4, 0x145, 0x14, True, C4_END),
    C4_THREE: part(C4_THREE, C4_TWO, 0x145, 0x14, True, C4_END), C4_FOUR: part(C4_FOUR, C4_THREE, 0x145, 0x14, False, C4_END),
    C4_END: Slot(C4_END, None, 0xF, WAVE, power=0x32),
    C5: part(C5, 0x143, WAVE, 0x46, False),
    C6: part(C6, 0x144, 0x145, 0x28, False, C6_END), C6_END: Slot(C6_END, None, 0xF, WAVE, power=0x3C),
    ONE: part(ONE, None, 0x145, 0x28), TWO_T: part(TWO_T, ONE, 0x145, 0x23), THREE: part(THREE, TWO_T, AWAY, 0x37, False),
    0x15C: Slot(0x15C, 0x153, 1, WAVE, square=False, power=0x28), 0x1A6: Slot(0x15C, 0x153, 2, WAVE, square=False, power=0x2D),
    0x1A7: Slot(0x15C, 0x153, 4, WAVE, square=False, power=0x32), 0x1A8: Slot(0x15C, 0x153, 8, WAVE, square=False, power=0x37),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=9, blend=6, settle=24, late=8, strong_action=0x159, stride=4.0,
    swing_cue=1, wave_cue=0xF3, at_cut=set(SLOTS) - set(range(0x140, 0x152)) - {C2, C3, C4, C5, C6},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    low={0x148: 0.7},                                   # the leap of the last square, 110 in the source
    # Lu Bu's longer triangle chain (Keiji's has three parts), his second blow of the dash, his end of the Musou
    cleared=(*range(0x157, 0x15C), 0x15F, 0x1C2, 0x1C3, 0x1C4, 0x1C6),
    waves=True, stiff=True)

# number: (kind, stock row with the picture and its scale and the slot of the own effect, second choice, ...).  The attacks of
# the source have no rows of their own for these: a common one, whose numbers do not say how far it goes
BULLETS = {
    GUST: Own(BLAST, (122, 14, GUST_SLOT), (71, 8), 14, 45, 90, 200, 0, 0, 12),                 # last square, C2, dash
    SLAM: Own(BLAST, (122, 14, SLAM_SLOT), (201, 24), 18, 50, 100, 180, 0, 0, 14),              # the spear hits the ground
    QUAKE: Own(BLAST, (122, 14, GOLD_SLOT), (201, 24), 30, 80, 150, 240, 1, 0, 9),              # C6, end of the Musou
    STAMP: Own(AREA, (122, 14, SLAM_SLOT), (201, 24), 20, 50, 220, 200, 1),                     # from the air
}

# ---- everything beside the attacks above
SWEEP = [(75, 6, 44, None, 0)]
ROUND = (106, 0, 29, 21, 0)                             # the spear whirls, while the other officer hangs in the air
# The Musou: the two whirls of the source, where he stands, and the endless pair of the squares, where he strides ahead, in
# turn.  Each step is cut where the next begins
LEAD = [(201, 0, 31, 20, 1), (202, 14, 36, 8, 1), (203, 0, 4, None, 1)]
WHIRL, STRIDE = [(204, 0, 18, None, 1), (205, 0, 20, None, 1)], [(72, 0, 16, None, 1), (73, 0, 25, None, 1)]
WHOLE, WALK, FIRST = 38, 41, 32                          # frames of the whirls, of the strides, of the way into the first
START = FIRST + WHOLE                                    # where 185 begins from the second round on
MOVESET = {
    0x15D: Move([(75, 0, 64, 62, 1)], 0x15D, None, IDLE, way=SCALE),
    # he whirls the spear overhead on the run, leaps and strikes the ground
    0x15E: Move([(221, 8, 76, 46, 1)], 0x15E, None, None, way=FIT),
    DASH_END: Move([(222, 0, 83, None, 1)], 0x15F, (0x15E, -1), IDLE),
    0x163: Move([(77, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(76, 0, 13, 20, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(78, 0, 6, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(219, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(218, 0, 12, 18, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(220, 0, 48, 60, 1)], 0x167, (0x166, 0), IDLE),
    0x76: Move([(56, 0, 85, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(67, 0, 47, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(68, 0, 49, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(102, 10, 81, 79, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where Lu Bu's does
    0x17D: Move([(67, 0, 17, 21, 1), (67, 17, 47, 38, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(102, 0, 26, 61, 1), (102, 26, 34, 10, 1), (102, 34, 81, 47, 1)], 0x17E, (0x17D, 19), IDLE, way=TRACK),
    0x17F: Move([(68, 0, 13, 30, 1), (68, 13, 22, 10, 1), (68, 22, 49, 44, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(105, 0, 23, 34, 0), ROUND, ROUND], 0x180, (0x17F, 40), None, way=TRACK),
    0x1C7: Move([ROUND, ROUND], 0x1C7, (0x180, -1), None, way=TRACK),
    0x1C8: Move([ROUND, ROUND], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(108, 14, 22, 6, 1), (108, 22, 28, 6, 1), (108, 28, 75, 50, 1)], 0x1C9, (0x1C8, -1), IDLE, way=TRACK),
    # the clash is won: N1, C3, then the leap of the last square
    0x192: Move([(67, 0, 12, 29, 1), (67, 12, 20, 15, 1), (102, 0, 26, 66, 1), (102, 26, 34, 16, 1), (74, 0, 42, 123, 1)],
                0x192, (0x1A0, 0), None, way=TRACK),
    0x1C0: Move([(74, 42, 46, 8, 1), (74, 46, 56, 10, 1), (74, 56, 103, 52, 1)], 0x1C0, (0x192, -1), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(209, 0, 32, None, 0), (210, 0, 33, None, 0), (0, 0, 79, None, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(207, 200, 290, 90), 0x3D, None, None, loop=True),
    # he walks in, throws the pike up, stamps it on the ground and roars beside it
    0x3C: Move([Walk(95), (207, 8, 200, None, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: 185-18D and 191 are a ring, each to its cut; when the button or the gauge ends, the cut leads into 194.
    # From the second round on 185 begins in its second round
    0x185: Move([*LEAD, *WHIRL, *WHIRL, STRIDE[0]], 0x15E, IDLE, IDLE),
    0x186: Move([*STRIDE, WHIRL[0]], 0x15E, (0x185, START + WHOLE), IDLE),
    0x187: Move([*WHIRL, STRIDE[0]], 0x15E, (0x186, WALK), IDLE),
    # the end: he leaps and strikes the ground with all his weight
    0x194: Move([(206, 0, 24, 26, 1)], 0x194),
    MUSOU_END: Move([(206, 24, 72, None, 1)], 0x1C6, None, IDLE, after=0x194),
}
WHIRLS, STRIDES = [Swing(1, 17), Swing(18, 32)], [Swing(5, 13), Swing(26, 34)]


def step(slot, stride, follow=None, **more):
    """a step of the Musou"""
    return Act(0x186 if stride else 0x187, follow, STRIDES if stride else WHIRLS, cut=WALK if stride else WHOLE, power=(25, 25),
               base=slot, **more)


ACTS = {
    0x15D: Act(hits=[Swing(19, 28)], cut=40, power=30),
    0x15E: Act(next=DASH_END, hits=[Swing(6, 34)], cut=-1, power=0x28, base=0x161),
    0x161: Act(0x15E, DASH_END, [Swing(6, 34)], cut=-1, power=0x32),
    DASH_END: Act(hits=[Swing(1, 6), Wave(4, GUST)], cut=50, power=0x37, base=0x161, next=0, blend=0),
    0x179: Act(0x1A1), 0x162: Act(hits=[Swing(5, 16)]),
    0x165: Act(next=0x166), 0x166: Act(0x166, blend=4), 0x167: Act(hits=[Wave(2, STAMP)], cut=46, blend=3, power=40),
    0x17B: Act(hits=[Swing(16, 28)], cut=60), 0x17C: Act(0x17B, hits=[Swing(16, 28)], cut=60),
    0x1C0: Act(hits=[Wave(8, SLAM)]),
    0x185: Act(0x185, hits=[Swing(FIRST + 1, FIRST + 32), Swing(START + 1, START + 32)], start=START, cut=START + WHOLE,
               power=(25, 25), base=0x186),
    # the game goes 185, 187 .. 18D, 191, 185
    0x186: step(0x186, False), **{s: step(s, s % 2 == 1) for s in range(0x187, 0x18E)},
    0x191: Act(0x187, 0x185, WHIRLS, cut=WHOLE, power=(25, 25), base=0x18D, parent=0x18D),
    0x194: Act(hits=[Swing(4, 24)], power=30, blend=12),
    MUSOU_END: Act(hits=[Swing(1, 6), Wave(4, QUAKE)], next=0, power=70, blend=0, base=0x1C6),
    0x181: Act(hits=[Swing(20, 28), Swing(30, 41)], start=8, cut=49), 0x182: Act(hits=[Swing(1, 12)], cut=21),
    0x183: Act(hits=[Swing(1, 12)], cut=21),
    0x184: Act(hits=[Swing(42, 53)], start=8),                          # a wave of a rider is always that of the horse
    0x198: Act(0x198, hits=[Swing(9, 18), Swing(27, 35)], start=8, cut=42),
    0x199: Act(0x199, hits=[Swing(1, 10), Swing(19, 27)], cut=34),
    0x19A: Act(0x184, hits=[Swing(42, 53)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(26, 0, 115, 120, 0)],
    # his first swing, then his endless pair, a little slower: 182 and 183 go on in each other, 182 begins where both 181
    # and 183 are cut
    0x181: [(87, 0, 0, LEAD_IN, 0), (87, 0, 20, None, 0), (92, 0, 14, 21, 0), (92, 14, 57, None, 0)],
    0x182: [(91, 0, 14, 21, 0), (91, 14, 58, None, 0)], 0x183: [(92, 0, 14, 21, 0), (92, 14, 57, None, 0)],
    0x184: [(112, 0, 0, LEAD_IN, 0), (112, 0, 93, None, 0)],
    0x198: [(91, 0, 0, LEAD_IN, 0), (91, 0, 14, 18, 0), (92, 0, 57, 64, 0)],
    0x199: [(91, 0, 14, 18, 0), (92, 0, 57, 64, 0)],
}
Z = (0, 0, 1)
FULL = SimpleNamespace(
    windup=(94, 30), loops={RUN: (5, 37, Z), FAST: (216, 24, Z)}, hurt=range(47, 53), block=58, flip=(59, 60), press=(62, 40),
    reaction=0x162, coarse=1.0, near=20, join=8, to_stance=(0x169,), run_swing=(SWEEP, 12, 23), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    low={0x192: 0.7, 0x1C0: 0.7},
    after={0x182: (0x181, 49), 0x183: (0x182, 21), 0x199: (0x198, 42)}, cleared=(),
    # Lu Bu's clips that stay have the two halves of his own weapon: the spear lies in the right hand as in the stance
    regrip={'cues': {}, 'kinds': {}})
