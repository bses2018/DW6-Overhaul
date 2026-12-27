"""Zhen Ji with the flute and the moves of Dynasty Warriors 8: a moveset set.  Command: tools/newchars/kit.py set.

Her whip and her moves of DW6 stay the default.  docs/re/moveset_sets.md, section 22, has the reasons for the numbers.
Body, outfits, voice and numbers stay her own.  The flute is a short staff: she strikes with it, kicks, and plays.  What she plays
is a ring around her or a wave that flies (Wave); the source hits everybody near her for half a second there.
Her stock whip has joints: `stiff` and `no_joints` leave them without motion (section 10).
All frame numbers are those of the faster clips (OWN_SPEED).  Clip 200 + n is clip n of the second part (Musou).
"""
from types import SimpleNamespace

from fullset import ENDS, FALL, FIT, IDLE, LEAD_IN, LEVEL, SCALE, TRACK, WHOLE, Act, Move, Walk
from moveset import HIPS, Clip, Link, Slot, Swing, Wave

OFFICER, SET = 'zhenji', 'flute'                        # folder under movesets/
TITLE = 'Flute (Dynasty Warriors 8)'
ABOUT = 'The flute of the other games: music that strikes everybody around her, and high kicks, with her moves and four ' \
        'weapons of Dynasty Warriors 8'
HOST, HOST_BODY, HOST_OFFICER = '38Shinki', 'N38_Shinki.g1m', 38
WEAPON = 38                                             # of Dynasty Warriors 8
COSTUME = 'base:825'                                    # whose skeleton her clips are for
SPEED = 1.0
OWN_SPEED = {91: 1.3, 92: 1.4, 94: 1.5, 95: 1.1, 102: 1.5, 103: 1.3, 104: 1.2, 105: 1.4, 106: 1.5, 107: 1.5, 108: 1.4, 110: 1.8,
             117: 1.3, 119: 1.4, 200: 1.7, 211: 1.3, 213: 1.7, 214: 1.3, 215: 1.35, 216: 1.8, 217: 1.6, 218: 1.5, 219: 1.4}
TWO = False
# Iron Flute, Spirit Song, Crimson Flute, and Pearl Flute as the mythic one.  Not used: 7276, Battle Flute
WEAPONS = (7275, 7277, 7278, 7279)
NAMES = (2590, 2592, 2593, 2594)
WEAPON_FLAGS, WEAPON_STYLE = 0, 4                       # one end, one hand
BOX = (-26.0, -17.0, -17.0, 116.0, 34.0, 34.0)          # the flute goes from -20 to 80
SHORT_WEAPON = True                                     # cards: a ground without the shadow of a longer weapon
FOOT_R, FOOT_L = 13, 12                                 # hit types of the feet, for her kicks

C2, C2_END, C3, C4, C4_END, C5, C6, C6_END = range(0x1DF, 0x1E7)
# Stock rows: rings of 180, 252 and 304, one of 425, and one of 475 that looks like the second
SMALL, RING, GREAT, GREATEST, WIDEST = 49, 71, 50, 145, 53
FLIES = 129                                             # flies through everybody: 150 wide, 800 far
HAND_WEAPON = 5                                         # hit type at which it starts

CLIPS = {
    # square chain: N1-N4, a blow, a blow, two kicks
    0x140: Clip([(87, 0, None)], 22, [Swing(8, 18)], 'idle', 6, 0x140),
    0x141: Clip([(88, 0, None)], 22, [Swing(6, 14)], 0x140, 6, 0x141),
    0x142: Clip([(89, 0, None)], 22, [Swing(9, 15, FOOT_L)], 0x141, 6, 0x142),
    0x143: Clip([(90, 0, None)], 24, [Swing(15, 21, FOOT_R)], 0x142, 6, 0x143),
    # N5 and N6: she plays; the long end of N4, two flying kicks; the blow of her run
    0x144: Clip([(92, 0, None)], 27, [Swing(12, 20), Wave(20, SMALL, HIPS)], 0x143, 6, 0x144),
    0x145: Clip([(94, 0, None)], 34, [Swing(12, 24), Wave(18, SMALL, HIPS)], 0x144, 6, 0x145),
    0x146: Clip([(91, 0, None)], 31, [Swing(15, 20, FOOT_L), Swing(24, 29, FOOT_R)], 0x145, 6, 0x146, step=True),
    0x147: Clip([(95, 7, None)], 34, [Swing(11, 20), Wave(18, RING, HIPS)], 0x146, 6, 0x147, step=True),
    # from her Musou and the second half of C4: a turn and a blow, a blow, a kick and a blow; then she plays as loud as she can
    0x148: Clip([(216, 3, None)], 48, [Swing(3, 10), Swing(38, 45)], 0x147, 6, 0x148, step=True),
    0x149: Clip([(219, 36, 64)], 24, [Swing(5, 17)], 0x148, 6, 0x149, step=True),
    0x14A: Clip([(219, 60, None)], 36, [Swing(13, 21, FOOT_R), Swing(27, 33)], 0x149, 4, 0x14A),
    0x14B: Clip([(117, 0, None)], 40, [Swing(6, 11), Wave(28, GREAT, HIPS)], 0x14A, 6, 0x14B, step=True),
    # The highest rank, without end: the end of her Musou, whose clips lead into one another without a seam.  A leap with a spin
    # leads in; then five kicks and a leap with a last one, and a ring where she lands; then she walks on and plays, and the leap
    # again.  151 and 14D end in the same frame of 213, so 14C fits behind both
    0x151: Clip([(213, 0, None)], 45, [Swing(6, 13), Wave(34, RING, HIPS)], 0x14B, 6, 0x14B, step=True),
    0x14C: Clip([(214, 0, None), (215, 0, 56)], 96, [Swing(20, 53, FOOT_R), Wave(88, RING, HIPS)], 0x151, 4, 0x14C),
    0x14D: Clip([(119, 3, 44), (213, 0, None)], 87, [Wave(20, GREAT, HIPS), Swing(47, 55)], 0x14C, 8, 0x14D, step=True),
    # triangle after a square hit
    C2: Clip([(103, 0, 46)], 46, [Swing(23, 40), Wave(25, SMALL, HIPS)], 0x140, 6, 0x154, True),
    C2_END: Clip([(217, 0, None)], 78, [Swing(20, 46), Swing(47, 74)], C2, 6, 0x155),
    C3: Clip([(104, 0, None)], 52, [Swing(14, 24), Wave(23, RING, HIPS)], 0x141, 6, 0x155),
    C4: Clip([(105, 0, 45)], 45, [Swing(24, 40), Wave(25, FLIES, HAND_WEAPON)], 0x142, 6, 0x159, True),
    C4_END: Clip([(218, 4, None)], 70, [Swing(20, 28), Swing(57, 64)], C4, 6, 0x159),
    C5: Clip([(106, 0, None)], 66, [Swing(22, 42), Wave(28, GREAT, HIPS)], 0x143, 6, 0x159),
    C6: Clip([(107, 0, 50)], 50, [Swing(23, 36), Wave(26, SMALL, HIPS)], 0x144, 6, 0x144, True),
    C6_END: Clip([(108, 0, None)], 88, [Swing(26, 47), Wave(68, WIDEST, HIPS)], C6, 6, 0x15B),
    # triangle alone: C1, the end of C7, the kicks of her Musou, then she walks on and plays, the turn of C6; held: the call before her Musou
    0x154: Clip([(102, 3, None)], 46, [Swing(8, 20), Wave(24, SMALL, HIPS)], 'windup', 6, 0x154),
    0x155: Clip([(108, 54, None)], 46, [Swing(10, 20)], 0x154, 8, 0x155, step=True),
    0x157: Clip([(214, 0, None), (215, 0, 16)], 55, [Swing(20, 32, FOOT_R), Swing(35, 53, FOOT_R)], 0x155, 8, 0x157, step=True),
    0x159: Clip([(119, 0, None)], 58, [Swing(5, 24), Wave(36, FLIES, HAND_WEAPON)], 0x157, 8, 0x159, step=True),
    0x15B: Clip([(107, 0, None)], 64, [Swing(23, 36), Wave(52, GREATEST, HIPS)], 0x159, 8, 0x15B, step=True),
    0x15C: Clip([(200, 58, 141)], 64, [Swing(22, 32), Wave(32, RING, HIPS)], 'windup', 8, 0x15C),
}
# her own chain has the same lengths: 4, 8, 12 hits, and no end in rank 4
LINKS = {0x14E: Link(0x143, 0x11, 20, 0), 0x14F: Link(0x147, 0x13, 20, 0), 0x150: Link(0x14B, 0x17, 20, 0),
         0x152: Link(0x14D, 0x1F, 20, 0)}
UP, FLURRY, AWAY, SHOCK, HELD = 0x155, 0x157, 0x159, 0x15B, 0x1A8       # her stock records: what the hit does to the other
TWICE = 0x19                                            # power of each of two blows
SLOTS = {
    0x140: Slot(0x140, None, 0x1F, 0x140), 0x141: Slot(0x141, 0x140, 0x1F, 0x141), 0x142: Slot(0x142, 0x141, 0x1F, 0x142),
    0x143: Slot(0x143, 0x142, 0x1F, 0x143), 0x144: Slot(0x144, 0x143, 0x1E, 0x144, power=0x12),
    0x145: Slot(0x145, 0x144, 0x1F, 0x145, power=0x14),
    0x146: Slot(0x146, 0x145, 0x1F, 0x146, power=0x14), 0x147: Slot(0x147, 0x146, 0x1F, 0x147, power=0x14),
    0x148: Slot(0x148, 0x147, 0x1C, 0x148, power=TWICE), 0x149: Slot(0x149, 0x148, 0x1F, 0x149, power=0x23),
    0x14A: Slot(0x14A, 0x149, 0x1F, 0x14A, power=TWICE),
    0x14B: Slot(0x14B, 0x14A, 0x1F, 0x14B, power=TWICE),
    0x151: Slot(0x151, 0x14B, 0x18, 0x14B, power=0x1E),
    0x14C: Slot(0x14C, 0x151, 0x38, 0x14C, power=0x37), 0x14D: Slot(0x14D, None, 0x38, 0x14D, power=0x32),
    C2: Slot(C2, 0x140, 0xF, 0x144, False, C2_END, power=0x14), C2_END: Slot(C2_END, None, 0xF, UP, power=0x1E),
    C3: Slot(C3, 0x141, 0xF, FLURRY, power=0x28),
    C4: Slot(C4, 0x142, 0xF, 0x144, False, C4_END, power=0x14), C4_END: Slot(C4_END, None, 0xF, AWAY, power=0x23),
    C5: Slot(C5, 0x143, 0xF, AWAY, power=0x28),
    C6: Slot(C6, 0x144, 0xF, 0x144, False, C6_END, power=0x14), C6_END: Slot(C6_END, None, 0xF, SHOCK, power=0x2D),
    0x154: Slot(0x154, None, 0, 0x154, True, power=0x1E),
    0x155: Slot(0x155, 0x154, 1, UP, square=False, power=0x32), 0x156: Slot(0x155, 0x154, 0xE, 0x156, True, power=0x32),
    0x157: Slot(0x157, 0x156, 2, FLURRY, square=False, power=0x23), 0x158: Slot(0x157, 0x156, 0xC, 0x158, True, power=0x23),
    0x159: Slot(0x159, 0x158, 4, AWAY, square=False, power=0x28), 0x15A: Slot(0x159, 0x158, 8, 0x15A, True, power=0x28),
    0x15B: Slot(0x15B, 0x15A, 8, SHOCK, square=False, power=0x32),
    0x15C: Slot(0x15C, 0x153, 1, HELD, square=False, power=0x32, row=RING),
    0x1A6: Slot(0x15C, 0x153, 2, HELD, square=False, power=0x3C, row=GREAT),
    0x1A7: Slot(0x15C, 0x153, 4, HELD, square=False, power=0x3C, row=GREAT),
    0x1A8: Slot(0x15C, 0x153, 8, HELD, square=False, power=0x46, row=GREATEST),
}
SPEC = SimpleNamespace(
    clips=CLIPS, links=LINKS, slots=SLOTS, first=0x140, start=6, blend=6, settle=24, late=8, strong_action=0x159,
    swing_cue=0, wave_cue=17, at_cut=set(range(0x154, 0x15D)) | {0x1A6, 0x1A7, 0x1A8, C2_END, C4_END, C6_END},
    replaced=set(range(0x140, 0x15D)) | {0x1A6, 0x1A7, 0x1A8},
    # second hits of her whip behind the squares 9 to 11 and in her Musou, and the hits with which her own chain begins again
    cleared=(*range(0x1C0, 0x1C5), *range(0x1CA, 0x1D0)),
    waves=True, link_steps=True, plain_links=True, stiff=True, no_joints=True, stride=3.5, most=4.4,
    far={0x148: 130, 0x14A: 80},                         # these clips turn on the spot: a long way would slide
    between={0x14D: 10})                                # out of her walk into the leap

BULLETS = {}                                            # only rows of the game

# Her music (move_sounds.py): slots 71 to 73 of bank 15176, which only this weapon plays, in the frames of the source.  One of
# them for each time she plays; there is no longer melody.  The kisses of the Musou and the kicks are silent there too
SOUNDS = (15176, (71, 72, 73), 7000)
NOTES = {
    0x144: ((0, 17),), 0x145: ((1, 15),), 0x148: ((2, 1),), 0x14B: ((2, 1),), 0x151: ((1, 4),), 0x14D: ((2, 6), (1, 45)),
    C2: ((1, 23),), C4: ((1, 23),), C5: ((1, 21),), C6: ((1, 23),), C6_END: ((1, 26),),
    0x154: ((0, 21),), 0x159: ((2, 9),), 0x15B: ((1, 23),), 0x15E: ((1, 15),), 0x165: ((2, 15),), 0x180: ((1, 24), (1, 83)),
    0x184: ((1, 38),), 0x194: ((1, 31),), 0x1C6: ((2, 74),),
}

# ---- everything beside the attacks above.  Not in the source: horse Musou, weapon against weapon, throws
WAY = 1.2                                               # of the loop of the Musou, which runs 3.2 units a frame; stock 4 to 6
LOOP, LET_GO = (211, 0, 45, 45, WAY), (212, 0, 20, 20, WAY)
MOVESET = {
    0x15D: Move([(95, 0, 49, 50, 1)], 0x15D, None, IDLE, way=SCALE),
    0x15E: Move([(106, 6, 84, 78, 1)], 0x15E, None, IDLE, way=SCALE),       # the slide on her knees
    0x163: Move([(97, 0, 1, 1, 0)], 0x163, None, None, False, way=LEVEL),
    0x162: Move([(96, 0, 36, 37, 0)], 0x162, FALL, 0x163, False, way=LEVEL),
    0x164: Move([(98, 0, 8, 11, 0)], 0x164, None, IDLE),
    0x166: Move([(111, 0, 1, 1, 0)], 0x166, None, None, False, way=LEVEL),
    0x165: Move([(110, 4, 49, 45, 0)], 0x165, FALL, 0x166, False, way=LEVEL),
    0x167: Move([(112, 0, 50, 50, 1)], 0x167, None, IDLE),
    0x76: Move([(74, 0, 86, 53, 1)], 0x76, None, IDLE, way=FIT),
    0x7C: Move([(74, 0, 86, 89, 1)], 0x7C, None, IDLE, way=FIT),
    0x1A1: Move([(87, 0, 42, 39, 1)], 0x1A1, None, IDLE, way=FIT),
    0x17A: Move([(87, 0, 42, 39, 1)], 0x17A, 0xC, IDLE, way=FIT),
    0x17B: Move([(88, 0, 42, 43, 1), (0, 0, 30, 30, 0)], 0x17B, 0xC, IDLE, way=FIT),
    # Throws: the hits stay in the frames of her stock records, because the other officer plays his own clip beside this one.
    # The first: N1, then N2 and the end of C7
    0x17D: Move([(87, 0, 9, 12, 1), (87, 9, 14, 4, 1), (87, 14, 42, 44, 1)], 0x17D, 0xC, 0xC, way=TRACK),
    0x17E: Move([(88, 0, 6, 23, 1), (88, 6, 14, 6, 1), (88, 14, 20, 7, 1), (108, 56, 65, 16, 1), (108, 65, 75, 10, 1),
                 (108, 75, 109, 51, 1)], 0x17E, (0x17D, 15), IDLE, way=TRACK),
    # the second: the kick of N4, then she turns and plays
    0x17F: Move([(90, 0, 15, 39, 1), (90, 15, 21, 6, 1), (90, 21, 48, 53, 1)], 0x17F, 0xC, 0xC, way=TRACK),
    0x180: Move([(107, 0, 23, 24, 1), (107, 23, 36, 22, 1), (108, 0, 26, 37, 1), (108, 26, 47, 40, 1), (108, 47, 50, 8, 1),
                 (0, 0, 25, 25, 0)], 0x180, (0x17F, 44), IDLE, way=TRACK),
    # the clash is won: the kicks of her Musou, in the four clips of her own
    0x192: Move([(214, 12, 20, 8, 1), (214, 20, 25, 8, 1), (214, 25, 26, 9, 1), (214, 26, 31, 7, 1), (214, 31, 34, 7, 1)],
                0x192, (0x1A0, 0), None, way=TRACK),
    0x1C7: Move([(214, 34, 40, 8, 1), (214, 40, 43, 17, 1)], 0x1C7, (0x192, -1), None, way=TRACK),
    0x1C8: Move([(215, 0, 9, 10, 1), (215, 9, 25, 25, 1)], 0x1C8, (0x1C7, -1), None, way=TRACK),
    0x1C9: Move([(215, 25, 33, 27, 1), (215, 33, 37, 6, 1), (215, 37, 49, 12, 1), (215, 49, 73, 36, 1)],
                0x1C9, (0x1C8, -1), IDLE, way=TRACK),
    0x43: Move([(23, 0, 0, 1, 0)], 0x43, FALL, FALL, False, way=WHOLE),      # off the horse: her fall, which 42 leads into
    # before the stage: she turns the flute in her hand; victory: she walks in and stands with the flute at her side
    0x3B: Move([(0, 0, 20, 20, 0), (209, 0, 149, 149, 0)], 0x3B, None, IDLE),
    0x3D: Move([(29, 0, 161, 161, 0)], 0x3D, None, None, loop=True),
    0x3C: Move([(0, 0, 50, 50, 0), Walk(50), (28, 0, 41, 41, 0)], 0x3C, None, 0x3D, way=ENDS),
    # The long Musou: she walks on and blows kisses while the button is held.  185-190 and 191 are a ring, each to its cut; when
    # the button or the gauge ends, the cut leads into 194.  From the second round on 185 begins where its loop begins
    0x185: Move([(210, 0, 21, 20, 1), LOOP, LET_GO], 0x15D, IDLE, IDLE),
    0x186: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    0x191: Move([LOOP, LET_GO], 0x15D, None, IDLE),
    # the end: she lifts the flute and leaps with a spin; four kicks; two more, and a last turn
    0x194: Move([(212, 0, 26, 27, 1), (213, 0, 45, 46, .6)], 0x194),
    0x1C5: Move([(214, 0, 43, 43, 1)], 0x194, None, None, after=0x194),
    0x1C6: Move([(215, 0, 73, 73, 1), (216, 0, 77, 77, 1)], 0x194, (0x1C5, -1), IDLE, after=0x1C5),
}
KISSES = [Wave(13, SMALL, HIPS), Wave(35, SMALL, HIPS)]
ACTS = {
    0x15D: Act(hits=[Swing(16, 27)], cut=36),
    0x15E: Act(hits=[Swing(16, 36), Wave(34, RING, HIPS)], cut=62),
    0x161: Act(0x15E, hits=[Swing(16, 36), Wave(34, GREAT, HIPS)], cut=62),
    0x162: Act(hits=[Swing(3, 11)]),
    0x164: Act(0x164, blend=5), 0x165: Act(0x165, next=0x166, hits=[Swing(14, 34)]), 0x166: Act(0x166, blend=4),
    0x167: Act(0x167, hits=[Wave(3, RING, HIPS)], cut=38, blend=3),
    0x17B: Act(hits=[Swing(6, 14)], cut=62), 0x17C: Act(0x17B, hits=[Swing(6, 14)], cut=62),
    0x17D: Act(hits=[Swing(11, 15)], cut=15), 0x17E: Act(hits=[Swing(23, 29), Swing(52, 62)]),
    0x17F: Act(hits=[Swing(39, 44, FOOT_R)], cut=44),
    0x180: Act(hits=[Swing(82, 90), Wave(83, RING, HIPS)], power=(88, 40)),
    0x1A2: Act(0x192, hits=[Swing(8, 16, FOOT_R), Swing(25, 32, FOOT_R)]),
    0x1C7: Act(hits=[Swing(1, 8, FOOT_R), Swing(17, 23, FOOT_R)]), 0x1C8: Act(hits=[Swing(4, 11, FOOT_R)], power=(25,)),
    0x1C9: Act(hits=[Swing(27, 33, FOOT_L), Wave(34, RING, HIPS)], power=(30, 40)),
    0x185: Act(0x185, 0x186, [Wave(33, SMALL, HIPS), Wave(55, SMALL, HIPS)], start=20, cut=65, power=(25, 25), parent=0x191),
    **{s: Act(0x186, s + 1, KISSES, cut=45, power=(25, 25), base=0x186, parent=s - 1) for s in range(0x186, 0x191)},
    0x191: Act(0x191, 0x185, KISSES, cut=45, power=(25, 25), base=0x186, parent=0x190),
    0x194: Act(next=0x1C5, hits=[Swing(33, 41), Wave(62, RING, HIPS)], start=0, blend=0, power=(25, 25)),
    0x1C5: Act(0x1C5, next=0x1C6, hits=[Swing(20, 31, FOOT_R), Swing(35, 42, FOOT_R)], start=0, blend=0, power=(25, 25), base=0x194),
    0x1C6: Act(0x1C6, next=0, hits=[Swing(4, 37, FOOT_R), Wave(45, GREATEST, HIPS)], start=0, blend=0, power=(50, 60)),
    0x181: Act(hits=[Swing(21, 29)], start=8, cut=38), 0x182: Act(hits=[Swing(8, 16)], cut=30),
    0x183: Act(hits=[Swing(6, 13)], cut=26),
    0x184: Act(hits=[Wave(40, RING, HIPS), Wave(56, GREAT, HIPS)], start=8, cut=78),
    0x198: Act(0x198, hits=[Swing(13, 21)], start=8, cut=32),
    0x199: Act(0x199, hits=[Swing(8, 16)], cut=30),
    0x19A: Act(0x184, hits=[Wave(40, RING, HIPS), Wave(56, GREAT, HIPS)], start=8, cut=78, blend=8),
}
ON_HORSE = {
    0x44: [(36, 0, 117, 120, 0)],
    0x181: [(99, 0, 0, LEAD_IN, 0), (99, 0, 8, 8, 0), (100, 0, 36, 36, 0)], 0x182: [(101, 0, 40, 40, 0)],
    0x183: [(100, 0, 36, 36, 0)],
    0x184: [(109, 0, 0, LEAD_IN, 0), (109, 0, 82, 82, 0)],
    0x198: [(100, 0, 0, LEAD_IN, 0), (100, 0, 36, 36, 0)], 0x199: [(101, 0, 40, 40, 0)],
}
Z, BACK, SIDE_L, SIDE_R = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
FULL = SimpleNamespace(
    # the same numbers for every weapon of Dynasty Warriors 8
    loops={7: (6, 90, Z), 8: (7, 90, BACK), 9: (8, 90, SIDE_L), 0xA: (9, 90, SIDE_R), 0x37: (6, 75, Z),
           0xE: (13, 34, Z), 0xF: (14, 34, BACK), 0x10: (15, 34, SIDE_L), 0x11: (16, 34, SIDE_R),
           0x12: (17, 90, Z), 0x13: (18, 90, BACK), 0x14: (19, 90, SIDE_L), 0x15: (20, 90, SIDE_R)},
    guard=11, air=(21, 22, 23, 24, 25), flip=(77, 78), hurt=range(63, 71), block=76, press=(17, 0),
    windup=(102, 1), reaction=0x15C, coarse=1.0, run_swing=([(87, 0, 36, 30, 0)], 7, 15),
    moves=MOVESET, acts=ACTS, horse=ON_HORSE, after={0x182: (0x181, 38), 0x183: (0x182, 30), 0x199: (0x198, 32)}, cleared=(),
    near=13, soles=True, to_saddle=(0x50,),
    # her clips that stay hold a whip: the flute lies in the right hand as in the stance, with the sound and the hits of a staff
    regrip={'cues': {5: 0, 1: 0}, 'kinds': {13: 6, 14: 7, 8: 7, 2: 6}})
