"""Meng Huo with the gauntlets and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Meng Huo is an added officer: body, outfits, voice and stock moves are those of mods/guests/menghuo, which has to be there.
docs/re/moveset_sets.md, section 16, has the reasons for the numbers.  He wears the gauntlets: each lies on its hand in every
frame, and the hand below it is a fist (WORN).  Swing(first, last, R) or (..., L) is the hand that strikes.
Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import FALL, IDLE, LEAD_IN, LEVEL, FIT, TRACK, WHOLE, Act, Move
from moveset import HIPS, Both, Clip, Link, Slot, Step, Swing, Wave

OFFICER, SET = 'menghuo', 'gauntlets'                   # folder under movesets/
TITLE = 'Gauntlets (Dynasty Warriors 8)'
ABOUT = 'Iron gauntlets on both fists instead of the pillar, with his moves and four weapons of Dynasty Warriors 8'
HOST_FOLDER = FOLDER = 'menghuo'                        # of guests/: whose moves, body and pictures they start from
NUMBER = HOST_OFFICER = 41
WEAPON = 41                                             # of Dynasty Warriors 8
COSTUME = 'base:838'                                    # whose skeleton his clips are for
SPEED = 1.0
OWN_SPEED = {}
TWO = True
# The gauntlets lie along z; the game wants a weapon along x
MODEL_TURN = -90
# Battle Gloves, Iron Gloves, Badger Gauntlets, and Shaman's Gloves as the mythic one.  Not used: Royal Gloves
WEAPONS, SECOND = (7291, 7292, 7293, 7295), (7296, 7297, 7298, 7300)            # the left and the right hand
NAMES = (2605, 2606, 2607, 2609)
WEAPON_FLAGS, WEAPON_STYLE = 16, 3                      # weapon.PAIR: another model in each hand
BOX = SECOND_BOX = (-22.0, -26.0, -34.0, 97.0, 52.0, 68.0)           # the gauntlet ends at 53: a fist's width more all round
# clips: the fist of the source for the right and the left model.  place, turn: in the space of the hand, z is that of the
# right one.  size: his fists are larger than those of the source.  fingers, thumb: bends of the joints
WORN = SimpleNamespace(place=(8.0, -0.5, -1.8), turn=(.5, .5, .5, .5), size=1.35, fingers=(75, 105, 80),
                       thumb=((20, 45, 10), (0, 0, 60), (0, 0, 50)), clips=(149, 150))
CARD_VIEW = 1, 1.5                                      # on the cards: the back of the hand, larger than a long weapon
R, L = 1, 0
FOOT_R, FOOT_L = 13, 12                                 # hit types of the feet

C2, C3, C3_END, C4, C4_END, C5, C6, C6_END = range(0x1DF, 0x1E7)
SMALL, RING, GREAT, GREATEST = 49, 71, 50, 145          # stock rows: rings of 180, 252 and 304, and one of 425
SHOVE, RISE = 16, 26                                    # in 14C and 14D: where the second source clip begins

CLIPS = {
    # square chain N1-N6
    0x140: Clip([(92, 0, None)], 23, [Swing(12, 18, L)], 'idle', 6, 0x140),
    0x141: Clip([(93, 0, None)], 30, [Swing(20, 26, R)], 0x140, 6, 0x141),
    0x142: Clip([(94, 0, None)], 26, [Swing(16, 22, L)], 0x141, 6, 0x142),
    0x143: Clip([(95, 0, None)], 30, [Swing(20, 26, R)], 0x142, 6, 0x143),
    0x144: Clip([(97, 0, None)], 34, [Swing(18, 30, L)], 0x143, 6, 0x144),
    0x145: Clip([(99, 0, None)], 50, [Both(37, 45)], 0x144, 8, 0x145),
    # The source ends here.  Its other fifth hit, then the blows of C6, C2 and C3
    0x146: Clip([(98, 6, None)], 38, [Swing(22, 34, L)], 0x145, 10, 0x146, step=True),
    0x147: Clip([(129, 0, None)], 38, [Swing(24, 34, L)], 0x146, 4, 0x147),
    0x148: Clip([(130, 0, None)], 67, [Swing(34, 46, R), Swing(55, 64, L)], 0x147, 6, 0x148),
    0x149: Clip([(117, 0, None)], 36, [Swing(24, 32, R)], 0x148, 10, 0x149, step=True),
    0x14A: Clip([(120, 2, None)], 34, [Swing(24, 30, L)], 0x149, 8, 0x14A),
    0x14B: Clip([(121, 0, None)], 50, [Swing(38, 46, L)], 0x14A, 6, 0x14B),
    # The highest rank: four strong blows in turn, each farther than the one before: both fists into the ground, a step and
    # both fists forward, a leap with a blow, the turn with the upper cut of 14B; the last three with a ring.  So 14B and 14D end in the same pose
    0x14C: Clip([(123, 18, 34), Step(8), (142, 20, None)], SHOVE + 26, [Swing(8, 16, R), Wave(SHOVE + 20, SMALL, HIPS)], 0x14B, 8, 0x14C, step=True),
    0x14D: Clip([(218, 26, 52), Step(8), (121, 14, None)], RISE + 36, [Wave(21, RING, HIPS), Wave(RISE + 26, GREATEST, HIPS)], 0x14C, 8, 0x14C, step=True),
    # triangle after a square hit
    C2: Clip([(117, 0, 35), (118, 0, None)], 88, [Swing(24, 32, R), Swing(69, 82, R)], 0x140, 6, 0x154),
    C3: Clip([(120, 0, 35)], 35, [Swing(26, 32, L)], 0x141, 6, 0x155, True),
    C3_END: Clip([(121, 0, None)], 50, [Swing(38, 46, L), Wave(40, SMALL, HIPS)], C3, 6, 0x157),
    C4: Clip([(123, 0, 41)], 41, [Swing(26, 36, R), Wave(33, SMALL, HIPS)], 0x142, 6, 0x159, True),
    C4_END: Clip([(124, 0, None)], 100, [Swing(32, 46, L), Swing(80, 91, L)], C4, 4, 0x159),
    C5: Clip([(126, 0, None)], 50, [Swing(28, 37, FOOT_R), Wave(37, GREAT, HIPS)], 0x143, 6, 0x155),
    C6: Clip([(129, 0, 38)], 38, [Swing(24, 34, L)], 0x144, 6, 0x157, True),
    C6_END: Clip([(130, 0, None)], 115, [Swing(55, 64, L), Wave(106, GREATEST, HIPS)], C6, 6, 0x15B),
    # triangle alone: C2 and its upper cut, C3's turn, C4 and its turns; held: both fists down as at the end of his Musou
    0x154: Clip([(117, 6, None)], 36, [Swing(18, 26, R)], 'windup', 5, 0x154),
    0x155: Clip([(118, 0, None)], 52, [Swing(34, 47, R)], 0x154, 6, 0x155),
    0x157: Clip([(121, 0, None)], 50, [Swing(38, 46, L)], 0x155, 10, 0x157, step=True),
    0x159: Clip([(123, 0, None)], 44, [Swing(26, 36, R), Wave(33, SMALL, HIPS)], 0x157, 10, 0x159, step=True),
    0x15B: Clip([(124, 0, None)], 100, [Swing(32, 46, L), Swing(80, 91, L)], 0x159, 6, 0x159),
    0x15C: Clip([(219, 80, None)], 40, [Swing(23, 30, R), Wave(29, RING, HIPS)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, HARD, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x15C         # his stock records: what the hit does to the other
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144), 0x145: Slot(0x145, 0x144, 0x1F, 0x145),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146), 0x147: Slot(0x147, 0x146, 0x1F, 0x147), 0x148: Slot(0x148, 0x147, 0x1C, 0x148),
    0x149: Slot(0x149, 0x148, 0x1F, 0x149), 0x14A: Slot(0x14A, 0x149, 0x1F, 0x149), 0x14B: Slot(0x14B, 0x14A, 0x1F, 0x146),
    0x14C: Slot(0x14C, 0x14B, 0x38, 0x149, power=(0x24, 0x20)), 0x14D: Slot(0x14D, None, 0x38, 0x149, power=(0x1E, 0x1A)),
    C2: Slot(C2, 0x140, 0xF, UP, power=0x1E),
    C3: Slot(C3, 0x141, 0xF, 0x144, False, C3_END, power=0x1E), C3_END: Slot(C3_END, None, 0xF, HARD, power=0x28),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=0x1E), C4_END: Slot(C4_END, None, 0xF, AWAY, power=0x1E),
    C5: Slot(C5, 0x143, 0xF, AWAY, power=0x32),
    C6: Slot(C6, 0x144, 0xF, 0x144, False, C6_END, power=0x1E), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x32),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x28), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x28),
    0x157: Slot(0x157, 0x156, 2, HARD, square=False, power=0x28), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x28),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x1E),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x37, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=5, settle=24, late=8, strong_action=0x159,
    swing_cue=1, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_END, C4_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8}, cleared=(0x151,),
    waves=True, link_steps=True, stiff=True, stride=4.0, most=4.8,
    far={0x154: 330, 0x155: 360, 0x157: 380, 0x159: 360})   # triangle alone: his own go 349, 376, 392, 574

BULLETS = {}                                            # only rows of the game

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws.  The two throws
# and the won clash stay his own, because in them he grips the other officer with bare hands
WAY = 0.85                                              # of the loop of the Musou, which runs 6.1 units a frame; stock 4 to 6
LOOP, LET_GO = (210, 0, 65, 65, WAY), (211, 0, 33, 33, WAY)
MOVESET = {
    0x15D: Move([(100, 0, 58, 58, 0.7), (0, 0, 14, 14, 0)], 0x15D, None, IDLE),     # he throws himself forward and rolls
    0x15E: Move([(218, 0, 62, 62, 1), (218, 88, 133, 45, 1)], 0x15E, None, IDLE),   # a leap with a blow on the ground
    0x163: Move([(113, 0, 2, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(112, 0, 24, 30, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(114, 0, 33, 33, 0.4)], 0x164, None, IDLE),
    0x166: Move([(135, 0, 0, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(133, 0, 10, 10, 0), (134, 0, 21, 21, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(136, 0, 46, 46, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 48, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 84, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(92, 2, 36, 34, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17B: Move([(93, 8, 50, 42, 1), (0, 0, 32, 32, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # The blow before each throw: the hit stays in the frames of his stock record, because the other officer plays his own clip
    0x17D: Move([(93, 0, 19, 35, 1), (93, 19, 26, 6, 1), (93, 26, 57, 73, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17F: Move([(97, 0, 18, 40, 1), (97, 18, 28, 9, 1), (97, 28, 55, 56, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, None, False, way=WHOLE),      # off the horse: his fall, which 42 leads into
    # The long Musou: one fist, then the other, while the button is held.  185-190 and 191 are a ring, each to its cut; when the
    # button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(210, 0, 1, 16, 0), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: two blows and a run with the shoulder, a leap with a blow, then both fists into the ground
    0x194: Move([(216, 0, 35, 35, 0.6), (217, 0, 25, 25, 0.6), (218, 0, 62, 62, 0.6)], 0x194),
    0x1C9: Move([(218, 88, 102, 14, 0.6), (219, 80, 187, 107, 0.6)], 0x1C9, (0x194, -1), IDLE, after=0x194),
}
BLOWS = [Swing(24, 34, L), Swing(56, 64, R)]
ACTS = {
    0x15D: Act(hits=[Both(18, 28)], cut=60),
    0x15E: Act(hits=[Swing(42, 49, R), Wave(47, RING, HIPS)]),
    0x161: Act(0x15E, hits=[Swing(42, 49, R), Wave(47, RING, HIPS)]),
    0x162: Act(hits=[Swing(5, 16, R), Swing(20, 29, L)]), 0x164: Act(hits=[Swing(0, 12, L)]),
    0x165: Act(0x165, next=0x166), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Swing(0, 12, R), Wave(3, RING, HIPS)], blend=3),
    0x17B: Act(hits=[Swing(12, 20, R)]), 0x17C: Act(0x17B, hits=[Swing(12, 20, R)]),
    0x17D: Act(hits=[Swing(35, 40, R)]), 0x17F: Act(hits=[Swing(40, 49, L)]),
    0x185: Act(0x185, hits=[Swing(40, 50, L), Swing(72, 80, R)], start=16, cut=81, power=(30, 30), base=0x186),
    **{s: Act(0x186, hits=BLOWS, cut=65, power=(30, 30), base=min(s, 0x18E), parent=s - 1) for s in range(0x186, 0x191)},
    0x191: Act(0x191, hits=BLOWS, cut=65, power=(30, 30), base=0x18E, next=0x185, parent=0x190),
    0x194: Act(hits=[Swing(11, 22, R), Swing(102, 109, R)], start=0, blend=0, power=(25, 40)),
    0x1C9: Act(hits=[Swing(37, 44, R), Wave(43, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(33, 39, L)], start=8, cut=45), 0x182: Act(hits=[Swing(12, 18, R)], cut=26),
    0x183: Act(hits=[Swing(14, 20, L)], cut=28),
    0x184: Act(hits=[Swing(36, 44, L)], start=8),
    0x198: Act(0x198, hits=[Swing(22, 28, L)], start=8, cut=36),
    0x199: Act(0x199, hits=[Swing(12, 18, R)], cut=26),
    0x19A: Act(0x184, hits=[Swing(36, 44, L)], start=8, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(108, 0, 0, LEAD_IN, 0), (108, 0, 11, 11, 0), (109, 0, 47, 47, 0)], 0x182: [(110, 0, 51, 51, 0)],
    0x183: [(109, 0, 47, 47, 0)],
    0x184: [(132, 0, 0, LEAD_IN, 0), (132, 0, 67, 67, 0)],
    0x198: [(109, 0, 0, LEAD_IN, 0), (109, 0, 47, 47, 0)], 0x199: [(110, 0, 51, 51, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(117, 6), reaction=0x15C, coarse=1.0, run_swing=([(92, 4, 40, 34, 0)], 7, 14),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 45), 0x183: (0x182, 26), 0x199: (0x198, 36)},
    cleared=(0x1A9, 0x1AA, 0x1AB, 0x1AC, 0x1AD, 0x1C0, 0x1C5, 0x1C8, 0x1CA),       # what followed his own attacks
    near=10, to_saddle=(0x50,), to_stance=(0x36, 0x61, 0x65, 0x169, 0x180, 0x192), out_of={0x3B: (0, 0), 0x17E: (0x17D, 40), 0x180: (0x17F, 49), 0x192: (0x1A0, 0)},
    # His clips that stay hold a pillar: the swing of a light weapon, and the hits of a fist instead of those of a club
    regrip={'cues': {2: 1}, 'kinds': {8: 15, 9: 16}, 'each': True})
