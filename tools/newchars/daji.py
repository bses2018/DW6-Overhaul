"""Da Ji (Warriors Orochi 3 Ultimate, character 110) for officer slot 46.  Command: tools/newchars/kit.py.

Body, moves, waves and orbs come from that game alone; the true effects of her waves from Musou Orochi Z
(tools/woz/orochi_effects.py).  docs/re/new_characters.md 13 has the reasons for the numbers.
Clip 200 + n is clip n of the second part (Musou, dash, air).
"""
from types import SimpleNamespace

from bullets import AREA, BALL, BLAST, Own, Row
from fullset import FALL, FAST, FIT, IDLE, LEAD_IN, LEVEL, RUN, TRACK, ENDS, Act, Move, sway
from moveset import LEFT_HAND, RIGHT_HAND, Both, Clip, Link, Slot, Swing, Wave

MOVES, MOVES_2, SKELETON = 6902, 7225, 8044             # LINKFILE_000 of Warriors Orochi 3 Ultimate
HOST, HOST_BODY = '47General_Fan', 'N39_Shoukyou.g1m'   # Xiao Qiao: a weapon for each hand, limbs of the same length
HOST_OFFICER = 39
WEAPONS = (10591, 10592, 10593, 10594)
GRIP = None
# '' = outfits 1 and 2: red, black with teal; then the bodies with their colours
BODIES = {'': (8044, (8598, 8599)), 'dw7': (8045, (8600,)), 'dw8': (8046, (8601,))}
SIZES = {6902: 1926688, 7225: 641888, 8044: 999716, 8045: 904620, 8046: 814528, 8598: 873892, 8601: 873892}
TWO = FLOATING = True                                   # no hand holds the two orbs: they go around her
TURNED = (75,)                                          # this clip runs towards -z in the source
WEAPON_NAMES = 'Marbles of Chaos', 'Globes of Atrophy', 'Spheres of Decay', 'Orbs of Ruin'
WEAPON_FLAGS = 1                                        # weapon.LEFT: one on each side
BOX = (-20.0, -20.0, -20.0, 40.0, 40.0, 40.0)           # a ball around its joint
RIGHT_ORB, LEFT_ORB = 1, 0

C2, C3, C3_MORE, C3_LAST, C3_END, C4, C5, C6 = range(0x1DF, 0x1E7)
DASH_END = 0x1C8                                        # behind 15E; free after Xiao Qiao's follow-ups are gone
# her own bullet rows
PILLAR, FIRE, SPARK, SPARK_LAST, BURST, BURST_LAST, SLAM, FINALE = range(20, 28)
PILLAR_SLOT, FIRE_SLOT, EMBER_SLOT = 31, 34, 40         # docs/re/guest_bullets.md

KICKS = [(92, 0, 15), (92, 0, 15)]                      # one turn with the leg up in 15 frames, a loop
C4_WAY = [(94, 0, None), (96, 0, 72)]                   # the leap, the turns, the blow at the landing
CLIPS = {
    # Square chain N1-N6.  N3 and N4 of the source (70, 71) are leaps in the split, 66 above the ground.  Here both feet stay down:
    # a thrust with both orbs (63, no attack in the source) and the low turn of C3
    0x140: Clip([(68, 0, None)], 24, [Both(11, 21)], 'idle', 6, 0x140),
    0x141: Clip([(69, 0, None)], 40, [Both(6, 36)], 0x140, 6, 0x141),
    0x142: Clip([(63, 0, None)], 26, [Both(5, 20)], 0x141, 6, 0x142),
    0x143: Clip([(91, 8, 45)], 32, [Both(10, 30)], 0x142, 6, 0x143),
    0x144: Clip([(72, 0, None)], 25, [Both(12, 22)], 0x143, 6, 0x144),
    0x145: Clip([(73, 0, None)], 44, [Both(27, 41)], 0x144, 6, 0x145),
    # as in the source N2 and N3 again, then N9
    0x146: Clip([(69, 0, None)], 40, [Both(6, 36)], 0x145, 6, 0x143),
    0x147: Clip([(63, 0, None)], 26, [Both(5, 20)], 0x146, 6, 0x144),
    0x148: Clip([(74, 0, None)], 60, [Both(23, 34)], 0x147, 6, 0x148),
    # the endless pair of the highest rank: N4, then N5 + N6 in one clip, and N2 again
    0x151: Clip([(91, 8, 45)], 32, [Both(10, 30)], 0x147, 6, 0x145),
    0x14C: Clip([(72, 0, 25), (73, 0, None)], 69, [Swing(12, 22), Swing(52, 66, LEFT_ORB)], 0x151, 6, 0x144),
    0x14D: Clip([(69, 0, None)], 40, [Both(6, 36)], 0x14C, 6, 0x145),
    # triangle after a square hit
    C2: Clip([(90, 0, None)], 46, [Both(15, 26)], 0x140, 6, 0x155),
    C3: Clip([(91, 0, None)], 59, [Swing(18, 38), Swing(39, 58, LEFT_ORB)], 0x141, 6, 0x144, True),
    C3_MORE: Clip(KICKS, 30, [Swing(1, 14), Swing(16, 29, LEFT_ORB)], C3, 4, 0x144, True),
    C3_END: Clip([(93, 0, None)], 56, [Both(24, 38)], C3, 4, 0x148),
    C4: Clip(C4_WAY, 90, [Swing(26, 43), Swing(45, 60, LEFT_ORB)], 0x142, 6, 0x155),
    C5: Clip([(97, 0, None)], 74, [Both(28, 53)], 0x143, 6, 0x154),
    C6: Clip([(98, 0, None)], 76, [Wave(23, FIRE, RIGHT_HAND)], 0x144, 6, 0x154),
    # triangle alone: C2, C1 (the pillar), C5, C4; held: the fire ball of C6
    0x154: Clip([(90, 4, None)], 42, [Both(11, 22)], 'windup', 8, 0x154),
    0x155: Clip([(89, 0, None)], 44, [Wave(18, PILLAR)], 0x154, 8, 0x155),
    0x157: Clip([(97, 0, None)], 74, [Both(28, 53)], 0x155, 10, 0x157),
    0x159: Clip(C4_WAY, 90, [Swing(26, 43), Swing(45, 60, LEFT_ORB)], 0x157, 10, 0x159),
    0x15B: Clip([(98, 0, None)], 76, [Wave(23, FIRE, RIGHT_HAND)], 0x159, 12, 0x15B),
    0x15C: Clip([(98, 4, None)], 72, [Wave(19, FIRE, RIGHT_HAND)], 'windup', 10, 0x15C),
}
LINKS = {0x14E: Link(0x143, 0x11, 18, 0), 0x14F: Link(0x145, 0x12, 18, 0), 0x150: Link(0x148, 0x14, 20, 0),
         0x152: Link(0x14D, 0x1F, 18, 0)}
PLAIN, END, FLURRY, STRONG, LAST, RING = 0x141, 0x142, 0x156, 0x156, 0x15A, 0x1A8      # stock records of the host, as for Da Qiao
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, PLAIN), 0x141: Slot(0x141, 0x140, 0x1F, PLAIN), 0x142: Slot(0x142, 0x141, 0x1F, PLAIN),
    0x143: Slot(0x143, 0x142, 0x1F, END, power=0x19), 0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=0x19),
    0x145: Slot(0x145, 0x144, 0x1E, 0x145), 0x146: Slot(0x146, 0x145, 0x1C, 0x146),
    0x147: Slot(0x147, 0x146, 0x1C, 0x147), 0x148: Slot(0x148, 0x147, 0x14, 0x148, power=0x23),
    0x151: Slot(0x151, 0x147, 0x18, 0x145), 0x14C: Slot(0x14C, 0x151, 0x3F, 0x14C, power=0x14),
    0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x19),
    C2: Slot(C2, 0x140, 0xF, STRONG, power=0x32),
    C3: Slot(C3, 0x141, 0xF, FLURRY, True, C3_END, power=0x14),
    C3_MORE: Slot(C3_MORE, C3, 0xE, FLURRY, True, C3_END, power=0x14),
    C3_LAST: Slot(C3_MORE, C3_MORE, 0xC, FLURRY, False, C3_END, power=0x14),
    C3_END: Slot(C3_END, None, 0xF, LAST, power=0x28),
    C4: Slot(C4, 0x142, 0xF, LAST, power=0x1E), C5: Slot(C5, 0x143, 0xF, STRONG, power=0x37),
    C6: Slot(C6, 0x144, 0xF, RING, power=0x37),
    0x154: Slot(0x154, None, 0, STRONG, True, power=0x32),
    0x155: Slot(0x155, 0x154, 1, RING, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, RING, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, LAST, square=False, power=0x32), 0x158: Slot(0x157, 0x156, 0xC, STRONG, True, power=0x32),
    0x159: Slot(0x159, 0x158, 4, LAST, square=False, power=0x1E), 0x15A: Slot(0x159, 0x158, 8, STRONG, True, power=0x1E),
    0x15B: Slot(0x15B, 0x15A, 8, RING, square=False, power=0x3C),
    0x15C: Slot(0x15C, 0x153, 1, RING, square=False, power=0x32), 0x1A6: Slot(0x15C, 0x153, 2, RING, square=False, power=0x37),
    0x1A7: Slot(0x15C, 0x153, 4, RING, square=False, power=0x3C), 0x1A8: Slot(0x15C, 0x153, 8, RING, square=False, power=0x41),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=8, settle=24, late=8, strong_action=0x159,
    swing_cue=4, wave_cue=0xF3, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C3_MORE, C3_LAST, C3_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    cleared=(0x1C6, 0x1C7, 0x1C8, 0x1C9),               # Xiao Qiao's follow-ups to 155-158
    # Her leaps are low: C4 goes up by 99 in the source, C5 by 81
    low={C4: 0.4, 0x159: 0.4, C5: 0.5, 0x157: 0.5},
    # share of the way over the ground: up to 12 units a frame in the source
    way={0x141: 0.65, 0x142: 1.4, 0x143: 0.75, 0x146: 0.65, 0x147: 1.4, 0x151: 0.75, 0x14D: 0.65, C3: 0.6, C3_MORE: 0.6,
         C4: 0.35, 0x159: 0.35, C5: 0.5, 0x157: 0.5},
    waves=True, stiff=True)                             # Xiao Qiao's fans open and close; an orb does not

# number: (row of the source, kind, stock row with the picture and its scale and the slot of the own effect, second choice)
BULLETS = {
    PILLAR: Row(0x1131, AREA, (68, 13, PILLAR_SLOT), (68, 13)),                                 # C1
    FIRE: Row(0x1132, BALL, (170, 30, FIRE_SLOT), (204, 30)),                                   # C6
    # thrown from the air: each bursts at its end
    SPARK: Row(0x1164, BALL, (170, 30, FIRE_SLOT), (204, 30), follow=BURST),
    SPARK_LAST: Row(0x118B, BALL, (170, 30, FIRE_SLOT), (204, 30), follow=BURST_LAST),
    BURST: Row(0x1166, AREA, (68, 26, EMBER_SLOT), (74, 30)),
    BURST_LAST: Row(0x136B, AREA, (68, 26, EMBER_SLOT), (74, 30)),
    SLAM: Own(AREA, (122, 14, EMBER_SLOT), (201, 24), 15, 40, 230, 255),                        # 10B3: triangle in the air
    FINALE: Own(BLAST, (68, 26, EMBER_SLOT), (74, 30), 12, 60, 60, 200, 1, 0, 20),              # 53F: end of the Musou
}

# ---- everything beside the attacks above
SWEEP = [(58, 0, 28, None, 0)]                          # both orbs from the one side to the other, before her
# The Musou goes forward in two halves in turn: a turn on one foot with the orbs far out, then the leg up
A, B = [(69, 4, 40, None, .6)], [(92, 0, 15, None, .6)] * 3
A_LONG, B_LONG = 36, 45
MOVESET = {
    0x15D: Move([(75, 0, 38, None, .45), (75, 38, 69, None, 0)], 0x15D, None, IDLE),
    0x15E: Move([(200, 0, 9, None, 1), (201, 0, 15, None, 1), (202, 0, 15, None, 1)], 0x15E, None, None, False),
    DASH_END: Move([(201, 0, 15, None, 1), (203, 0, 60, None, .4)], 0x15E, (0x15E, -1), IDLE, False),
    0x163: Move([(77, 0, 1, None, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(76, 0, 23, None, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(78, 0, 11, None, 0)], 0x164, None, IDLE),
    0x166: Move([(213, 0, 1, None, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(212, 0, 27, None, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(214, 0, 39, 55, .3)], 0x167, (0x166, 0), IDLE),
    0x76: Move([(56, 0, 85, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(56, 0, 85, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(68, 0, 46, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(68, 0, 46, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(90, 4, 56, 69, 1)], 0x17B, 0xC, IDLE, way=FIT),
    # throws and the clash: the clips of the other officer stay, so each blow comes where Xiao Qiao's does
    0x17D: Move([(68, 0, 28, 28, 1), (68, 28, 46, 31, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(70, 0, 14, 24, 1), (70, 14, 20, 6, 1), (70, 20, 47, 29, 1)], 0x17E, (0x17D, 15), None, way=TRACK),
    0x1C5: Move([(73, 16, 28, 12, 1), (73, 28, 52, 30, 1), (0, 0, 44, 44, 0)], 0x1C5, (0x17E, -1), IDLE, way=TRACK),
    0x17F: Move([(74, 0, 26, 38, 1), (74, 26, 75, 60, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(91, 0, 22, 44, 1), (91, 22, 44, 35, 1)], 0x180, (0x17F, 38), None, way=TRACK),
    0x1C0: Move([(92, 0, 15, 20, 1)], 0x1C0, (0x180, -1), None, way=TRACK),
    0x1C1: Move([(93, 0, 80, 89, 1)], 0x1C1, (0x1C0, -1), IDLE, way=TRACK),
    # the clash is won: N1, N2, N3, C6
    0x192: Move([(68, 0, 10, 18, 1), (68, 10, 21, 7, 1), (68, 21, 32, 14, 1)], 0x192, (0x1A0, 0), None, way=TRACK),
    0x1C2: Move([(69, 4, 24, 20, 1)], 0x1C2, (0x192, -1), None, way=TRACK),
    0x1C3: Move([(70, 0, 6, 18, 1), (70, 6, 25, 16, 1), (70, 25, 41, 16, 1)], 0x1C3, (0x1C2, -1), None, way=TRACK),
    0x1C4: Move([(98, 0, 23, 66, 1), (98, 23, 86, 63, 1), (0, 0, 46, 46, 0)], 0x1C4, (0x1C3, -1), IDLE, way=TRACK),
    # before the stage, victory
    0x3B: Move([(0, 0, 20, None, 0), (221, 0, 71, None, 0), (209, 0, 49, None, 0)], 0x3B, None, IDLE),
    0x3D: Move(sway(62, 60, 160, 90), 0x3D, None, None, loop=True),
    # she turns, kicks, and stands with a hand at her chin
    0x3C: Move([(0, 0, 25, None, 0), (69, 0, 62, None, 0), (221, 0, 71, None, 0), (62, 0, 60, None, 0), *sway(62, 60, 125, 60)],
               0x3C, None, 0x3D, way=ENDS),
    # The long Musou: 185-18D and 191 are a ring, each to its cut; when the button or the gauge ends, the cut leads into 194.
    # From the second round on 185 begins in frame 65, where its half A begins
    0x185: Move([(204, 0, 20, None, 1), *B, *A, *B], 0x15E, IDLE, IDLE),
    0x186: Move([*B, *A], 0x15E, (0x185, 65 + A_LONG), IDLE),
    0x187: Move([*A, *B], 0x15E, (0x186, B_LONG), IDLE),
    # the end as in the source: on her knees she lets the orbs go around, then everything bursts
    0x194: Move([(215, 0, 26, None, 1), (216, 0, 53, None, 1)], 0x15C),
    0x1CA: Move([(217, 0, 35, None, 1), (218, 0, 16, None, 1), (0, 0, 40, None, 0)], 0x1CA, None, IDLE, after=0x194),
}
ACTS = {
    0x15D: Act(hits=[Both(6, 36)], cut=48, power=30),
    0x15E: Act(next=DASH_END, hits=[Wave(12, SPARK, LEFT_HAND), Wave(27, SPARK, RIGHT_HAND)], cut=-1, power=0x1E),
    0x161: Act(0x15E, DASH_END, [Wave(12, SPARK, LEFT_HAND), Wave(27, SPARK, RIGHT_HAND)], cut=-1, power=0x28),
    DASH_END: Act(hits=[Wave(6, SPARK, RIGHT_HAND), Wave(29, SPARK_LAST, RIGHT_HAND)], cut=70, power=0x28, base=0x15E, next=0, blend=0),
    0x179: Act(0x1A1), 0x162: Act(hits=[Both(2, 14)]),
    0x165: Act(next=0x166), 0x166: Act(0x166), 0x167: Act(hits=[Wave(7, SLAM)], cut=44, power=40),
    0x17B: Act(hits=[Both(14, 28)], cut=62), 0x17C: Act(0x17B, hits=[Both(14, 28)], cut=62),
    0x185: Act(0x185, hits=[Swing(22, 64), Swing(66, 100, LEFT_ORB)], start=65, cut=101, power=(25, 30)),
    **{s: Act(0x186, hits=[Swing(1, 22), Swing(23, 44, LEFT_ORB)], cut=B_LONG, power=(25, 30)) for s in range(0x186, 0x18E, 2)},
    **{s: Act(0x187, hits=[Swing(1, 17), Swing(18, 35, LEFT_ORB)], cut=A_LONG, power=(25, 30)) for s in range(0x187, 0x18E, 2)},
    0x191: Act(0x186, 0x185, [Swing(1, 22), Swing(23, 44, LEFT_ORB)], cut=B_LONG, power=(25, 30), base=0x18A, parent=0x18D),
    0x194: Act(hits=[Swing(20, 50), Swing(51, 78, LEFT_ORB)], start=0, blend=8),
    0x1CA: Act(hits=[Wave(41, FINALE)], power=60, blend=0),
    0x181: Act(hits=[Both(17, 28)], start=8, cut=38), 0x182: Act(hits=[Both(4, 15)], cut=25),
    0x183: Act(hits=[Both(4, 15)], cut=25), 0x184: Act(hits=[Both(24, 46)], start=8),   # a wave of a rider is always that of the horse
    0x198: Act(0x198, hits=[Both(12, 23)], start=8, cut=33), 0x199: Act(0x199, hits=[Both(4, 15)], cut=25),
    0x19A: Act(0x184, hits=[Both(24, 46)], start=8, blend=8),
}
# Two swings in turn, as in the source: the game plays 181, then 182 and 183 in turn
ON_HORSE = {
    0x44: [(26, 0, 116, 120, 0)],
    0x181: [(79, 0, 0, LEAD_IN, 0), (79, 0, 5, None, 0), (80, 0, 41, None, 0)], 0x182: [(81, 0, 41, None, 0)],
    0x183: [(80, 0, 41, None, 0)],
    0x184: [(79, 0, 0, LEAD_IN, 0), (79, 0, 5, None, 0), (99, 0, 78, None, 0)],
    0x198: [(81, 25, 25, LEAD_IN, 0), (80, 0, 41, None, 0)], 0x199: [(81, 0, 41, None, 0)],
}
Z = (0, 0, 1)
FULL = SimpleNamespace(
    windup=(90, 4), loops={RUN: (5, 40, Z), FAST: (210, 24, Z)}, hurt=range(47, 53), block=58, flip=(59, 60), press=(62, 40),
    reaction=0x167, coarse=1.0, to_stance=(0x169,), low={0x15E: 0.2, DASH_END: 0.2},
    run_swing=(SWEEP, 4, 26), moves=MOVESET, acts=ACTS, horse=ON_HORSE,
    after={0x182: (0x181, 38), 0x183: (0x182, 25), 0x199: (0x198, 33)}, cleared=())
