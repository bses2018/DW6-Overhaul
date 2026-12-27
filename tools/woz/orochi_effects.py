"""The own effects of Orochi, Orochi X, Sun Wukong, Da Ji and Kiyomori Taira, Tadakatsu Honda and Keiji Maeda: the pictures of their bullets, in effect slots of DW6 that nothing uses.

  python -I tools/woz/orochi_effects.py real    <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py demonic -                       <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py chosen  <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py orochix <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py orochix-demonic -               <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py wukong  <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py wukong-dw6 -                    <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py daji    <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py daji-dw6 -                      <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py kiyomori <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py kiyomori-dw6 -                  <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py tadakatsu <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py tadakatsu-dw6 -                 <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py keiji   <Musou Orochi Z folder> <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py keiji-dw6 -                     <installed mods> <extracted/pc> <out folder>
  python -I tools/woz/orochi_effects.py check   <mods> <extracted/pc>

real:     the effects that his attacks name in Musou Orochi Z, converted.  Entry 2852 has the effects, 2851 their textures.
demonic:  the same slots from parts of DW6 alone, in black, crimson and dark violet.  Needs no other game.
chosen:   the real set, but the ball of C3a (blue-white in the source) from the demonic set.  The choice for the mod.
orochix:  the slots of Orochi X instead, which are other ones: five effects of his in Musou Orochi Z, made darker and red.
          The slots of the other officer keep what they have, so the two runs can come in any order.  Three of his bullets
          show effects of Orochi: without those in the files the run writes them too (chosen).
orochix-demonic:  the same slots from parts of DW6 alone, for a player without Musou Orochi Z (Orochi's then: demonic).
wukong, wukong-dw6:  the same two for the slots of Sun Wukong: his cloud, its burst, a ring of light, pillars of light.  One of
          his bullets shows an effect of Orochi.
daji, daji-dw6:  the same two for the slots of Da Ji: a pillar of light, a ball of fire, a burst of embers.
kiyomori, kiyomori-dw6:  the same two for the slots of Kiyomori Taira: a dark soul, a dark burst on the ground, a seal.  The
          circle of his Musou is an effect of Orochi.
tadakatsu, tadakatsu-dw6:  the same two for the slots of Tadakatsu Honda: breaking ground, a burst of air.
keiji, keiji-dw6:  the same two for the slots of Keiji Maeda: a wall of dust, a golden burst.  One of his bullets shows the
          burst of air of Tadakatsu Honda: without it in the files the run writes that one, too.
check:    says which set the files have, or that a later layer has overwritten them.

Run it LAST, after the layers that write the same files (PS2 kits, Empires effects, Meng Huo): a file is taken from
<installed mods> if it is there, else from <extracted/pc>.  It can run again on its own result, also with the other set.
The slots and the rows that must name them: docs/re/orochi_effects.md.
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'ps3')]
import effects_ps3 as fx  # noqa: E402
import g1fx_ps3  # noqa: E402
import woz  # noqa: E402

ENTRY_TEXTURES, ENTRY_EFFECTS = 2851, 2852
BULLETS = 'action/unit/motion/BulletData.bin'
FILES = ('effect/efffix.bin', 'effect/effg1eidx.bin', 'effect/effg1e.bin', 'effect/effg1tidx.bin', 'effect/effg1t.bin')
FIRST, STOCK_TEXTURES, EMPIRES_TEXTURES = 0x7C, 122, 123           # effect number = 0x7C + byte 0x51 of the bullet row

# slot: (effect of Musou Orochi Z, copies, lift, size).  The copies are the most that are seen at one time.  The size is
# built in: the scale byte of a bullet row does nothing for these effects (their curves do not read it).
# lift: a bullet that starts on the ground is ON it in DW6, but 20 units above it in Musou Orochi Z (0x6CE418).  Both sets.
# red: the light layers keep this part of their green and blue, and the dark ones take less red away.  1 = as in the source.
# Three numbers instead: the colour of the light layers
Real = collections.namedtuple('Real', 'effect count lift size red', defaults=(0, 1, 1))
GROUND, LEAP = 20, 196                       # LEAP: his hips in frame 30 of C4c, when the ring starts: he is in a leap
REAL = {
    144: Real(301, 3, GROUND),   # C1a, triangle in the air
    146: Real(218, 2),           # C1b
    148: Real(247, 8),           # C1c: six shots
    150: Real(192, 2, GROUND),   # C2a
    151: Real(213, 2),           # C3a
    152: Real(299, 4, GROUND),   # C3b, N2
    162: Real(193, 2, LEAP),     # C4c: the source starts it at the hips, a ring of DW6 starts on the ground
    164: Real(300, 2),           # N9
    230: Real(297, 2, GROUND),   # triangle in a run, last blow of the Musou
    231: Real(301, 4, GROUND, 0.9),   # circle of the Musou, a new one every 40 frames; row 1183 of the source names it
}
# Orochi X.  Bullets name slots below 124 through the head of their file (docs/re/guest_bullets.md, "Low effect slots").
REAL_X = {
    99: Real(414, 3, GROUND, 1, 0.2),       # C1: the ray over the ground
    102: Real(415, 3, GROUND, 1.6, 0.2),    # Musou: the dark dome round him; it hits to 450
    105: Real(421, 8, GROUND, 1.7, 0.2),    # C3: five small domes; they hit to 180
    107: Real(423, 3, GROUND, 1, 0.2),      # C4 and the end of the Musou: the pillar and the cracked ground
    112: Real(160, 2, 0, 1, 0.2),           # N2: the burst
}
# Sun Wukong.  The cloud lies under his feet: its bullet is at the height of his ankles (RunPicture in guest_bullets.cpp)
REAL_W = {
    113: Real(430, 3, -46),      # the cloud that he rides, without an end
    23: Real(426, 3, GROUND),    # it bursts when he lands from it
    27: Real(145, 2, GROUND),    # C5: a ring of light
    29: Real(418, 2, GROUND),    # end of the Musou: pillars of light
}
# Da Ji: a pillar of spirits, fox fire, a circle of embers
REAL_D = {
    31: Real(144, 2, GROUND),            # C1: the pillar
    34: Real(212, 6, 0, 2.2, 0.5),       # C6 and the shots from the air: a ball of fire; it hits to 90
    40: Real(117, 6, GROUND, 0.55, 0.2),  # it bursts; triangle in the air, end of the Musou
}
# Kiyomori Taira: a violet soul with black smoke, a burst with a black crown, the seal of a monk
NIGHT = (0.35, 0.06, 1.0)
REAL_K = {
    51: Real(216, 6, 0, 2.6),                # C1, C6: the souls; they hit to 80, 100 and 130
    52: Real(299, 4, GROUND, 1.5, NIGHT),    # whatever comes down on the ground
    101: Real(306, 2, GROUND, 1.3, NIGHT),   # end of the Musou
}
# Tadakatsu Honda: the ground breaks under his spear, stones and glowing dust; the air that it pushes, grey
BRASS = (1.0, 0.7, 0.35)
REAL_T = {
    106: Real(180, 3, GROUND, 1.7, BRASS),
    122: Real(149, 3, GROUND, 1.7),
}
# Keiji Maeda: the ring and the wall of dust that his own rows name, and the golden burst of his strongest attack
REAL_M = {
    141: Real(150, 3, GROUND, 1.7),
    275: Real(118, 2, GROUND, 1.5),
}
CRIMSON, BLOOD, VIOLET, EMBER = (235, 10, 10), (120, 0, 8), (52, 4, 140), (255, 70, 30)
WHITE, SKY, JADE, LEAF, GOLD = (255, 255, 255), (120, 200, 255), (110, 255, 90), (30, 150, 60), (255, 200, 110)
# slot: ((stock effect, colour of the first, third ... light layer, colour of the others, strength of the light, size), ...)
DEMONIC = {
    144: ((286, CRIMSON, VIOLET, 1.0, 1), (221, CRIMSON, BLOOD, 0.6, 1), (181, EMBER, CRIMSON, 1.0, 1)),
    146: ((254, CRIMSON, BLOOD, 0.9, 1.6),),
    148: ((251, VIOLET, VIOLET, 1.0, 1.8),),
    150: ((223, CRIMSON, VIOLET, 0.6, 1), (221, CRIMSON, BLOOD, 0.6, 1)),
    151: ((253, VIOLET, VIOLET, 0.9, 1),),
    152: ((181, CRIMSON, EMBER, 1.0, 1), (192, CRIMSON, BLOOD, 0.6, 1)),
    162: ((286, CRIMSON, VIOLET, 1.0, 1.15), (221, CRIMSON, BLOOD, 0.6, 1)),
    164: ((254, BLOOD, CRIMSON, 0.9, 1.4),),
    230: ((222, CRIMSON, VIOLET, 0.6, 1), (221, CRIMSON, BLOOD, 0.6, 1)),
    231: ((158, CRIMSON, BLOOD, 0.8, 2.2), (200, EMBER, CRIMSON, 1.0, 1.5)),
}
# slot: {(stock effect, sprite): (texture, alpha, width, height)}: what turns a small burst into his circle and his bolts
SPECIAL = {
    148: {(251, 6): (67, 0xFF, 130, 260), (251, 7): (69, 0xFF, 160, 160), (251, 1): (67, 0xC0, 300, 300)},
    231: {(158, 0): (24, 0xFF, 1000, 1000), (158, 1): (15, 0x90, 1150, 1150), (158, 2): (15, 0xFF, 1200, 1200),
          (158, 4): (24, 0x60, 700, 700)},
}
DEMONIC_X = {
    99: ((235, CRIMSON, BLOOD, 1.0, 1),),
    102: ((239, CRIMSON, BLOOD, 0.8, 7), (221, CRIMSON, BLOOD, 0.6, 1)),
    105: ((239, CRIMSON, BLOOD, 1.0, 2.4),),
    107: ((192, CRIMSON, BLOOD, 1.0, 2.2), (286, CRIMSON, BLOOD, 1.0, 1.1), (181, EMBER, CRIMSON, 1.0, 1.4)),
    112: ((192, CRIMSON, BLOOD, 1.0, 1.3),),
}
STOCK_W = {
    113: ((154, WHITE, WHITE, 1.0, 2.5), (154, WHITE, WHITE, 1.0, 1)),
    23: ((192, WHITE, WHITE, 1.0, 1.4),),
    27: ((206, SKY, WHITE, 1.0, 1.3),),
    29: ((206, JADE, LEAF, 1.0, 1.6), (181, JADE, WHITE, 0.8, 1.5)),
}
STOCK_D = {
    31: ((206, SKY, VIOLET, 1.0, 0.9), (181, SKY, WHITE, 1.0, 1.2)),
    34: ((254, EMBER, CRIMSON, 1.0, 1.4),),
    40: ((192, EMBER, CRIMSON, 1.0, 1.8), (181, EMBER, CRIMSON, 0.8, 1.2)),
}
STOCK_K = {
    51: ((253, VIOLET, VIOLET, 1.0, 1.8),),
    52: ((286, VIOLET, CRIMSON, 1.0, 0.8), (192, VIOLET, BLOOD, 0.9, 1.6)),
    101: ((206, VIOLET, BLOOD, 1.0, 1.7), (181, VIOLET, CRIMSON, 1.0, 1.6)),
}
STOCK_T = {
    106: ((192, GOLD, WHITE, 1.0, 2.1),),
    122: ((192, GOLD, WHITE, 0.7, 1.4),),
}
STOCK_M = {
    141: ((192, GOLD, WHITE, 1.0, 2.1),),
    275: ((286, GOLD, EMBER, 1.0, 0.9), (192, GOLD, WHITE, 1.0, 1.6)),
}
STOCK_LIFT = {113: -30}                      # the parts have another middle than the effect of the source
SPECIAL[113] = {(154, 0): (63, 0xC0, 300, 200)}
# kind: (its slots, from Musou Orochi Z?)
ADDED = {'orochix': (REAL_X, True), 'orochix-demonic': (REAL_X, False), 'wukong': (REAL_W, True), 'wukong-dw6': (REAL_W, False),
         'daji': (REAL_D, True), 'daji-dw6': (REAL_D, False),
         'kiyomori': (REAL_K, True), 'kiyomori-dw6': (REAL_K, False),
         'tadakatsu': (REAL_T, True), 'tadakatsu-dw6': (REAL_T, False),
         'keiji': (REAL_M, True), 'keiji-dw6': (REAL_M, False)}
ALL = {**REAL, **REAL_X, **REAL_W, **REAL_D, **REAL_K, **REAL_T, **REAL_M}
STOCK = {**DEMONIC, **DEMONIC_X, **STOCK_W, **STOCK_D, **STOCK_K, **STOCK_T, **STOCK_M}
CHOSEN_DEMONIC = {151}                       # slots of the chosen set that come from the demonic one
SUBTRACT = 3


def trees(record):
    """offsets of the particle definitions, nested ones too"""
    def inner(base):
        yield base
        for element in items(record, base, 2):
            if struct.unpack_from('<I', record, element + 4)[0] == 3:
                yield from inner(element + 0x130)
    for part in struct.unpack_from('<%dI' % struct.unpack_from('<I', record, 12)[0], record, 16):
        at = part + 0x54
        for _ in range(struct.unpack_from('<I', record, part + 0x50)[0]):
            yield from inner(at + 0x54)
            at += 0x54 + struct.unpack_from('<I', record, at + 0x54)[0]


def items(record, base, kind):
    """offsets of the emitters (kind 0) or the sprites (kind 2) of one definition"""
    count, rel = (struct.unpack_from('<I', record, base + at + 4 * kind)[0] for at in (0x08, 0x18))
    for p in range(base + 0x18 + 4 * kind + rel, base + 0x18 + 4 * kind + rel + 4 * count, 4):
        yield p + struct.unpack_from('<i', record, p)[0]


def sprites(record):
    return [e for base in trees(record) for e in items(record, base, 2)]


def places(record):
    """offset of the matrix of every emitter of its own: where its particles start"""
    out = []
    for base in trees(record):
        for e in items(record, base, 0):
            at = e + 0x70 + struct.unpack_from('<I', record, e + 0x70)[0] + 0x10
            if at == e + 0x80:                                   # the short form, only in nested groups
                continue
            if struct.unpack_from('<f', record, at + 0x3C)[0] != 1:
                raise SystemExit('unknown emitter')
            out.append(at)
    return out


def material(record, element):
    """offset of the blend mode (u16); +4 texture (u16), +8 colour ARGB.  None for a group of sprites"""
    if struct.unpack_from('<I', record, element + 4)[0] > 2:
        return None
    return element + 0x14 + struct.unpack_from('<i', record, element + 0x14)[0] + 0x18


def parts(record):
    """the parts of a DW6 record; each is complete in itself"""
    total, count = struct.unpack_from('<2I', record, 8)
    at = [*struct.unpack_from('<%dI' % count, record, 16), total]
    return [record[a:b] for a, b in zip(at, at[1:])]


def join(items):
    at, offs = 16 + 4 * len(items), []
    for p in items:
        offs.append(at)
        at += len(p)
    return b'XF1G6100' + struct.pack('<2I', at, len(items)) + struct.pack('<%dI' % len(offs), *offs) + b''.join(items)


def resize(record, size):
    for at in places(record):
        struct.pack_into('<3f', record, at + 0x30, *(v * size for v in struct.unpack_from('<3f', record, at + 0x30)))
    for m in filter(None, (material(record, e) for e in sprites(record))):
        struct.pack_into('<2f', record, m + 12, *(v * size for v in struct.unpack_from('<2f', record, m + 12)))


def raise_by(record, lift):
    for at in places(record):
        height, = struct.unpack_from('<f', record, at + 0x34)
        struct.pack_into('<f', record, at + 0x34, height + lift)


def convert(source, lift=0, size=1):
    """an effect of Musou Orochi Z (XF1G 7100) as one of DW6 (XF1G 6100)"""
    if source[:8] != b'XF1G7100':
        raise SystemExit('not an effect of Musou Orochi Z')
    total, one, count = struct.unpack_from('<3I', source, 8)
    if one != 1 or not count:
        raise SystemExit('unknown effect header')
    at = [*struct.unpack_from('<%dI' % count, source, 20), total]
    record = bytearray(join([source[a:b] for a, b in zip(at, at[1:])]))
    for element in sprites(record):
        flags, = struct.unpack_from('<I', record, element + 8)
        if flags & 0x140 == 0x40:                                # as SM5MOD does for the same engine version
            struct.pack_into('<I', record, element + 8, flags & ~0x40)
        if struct.unpack_from('<I', record, element + 4)[0] == 3:
            raise SystemExit('nested sprites are not converted')
    resize(record, size)
    raise_by(record, lift)
    return record


def redden(record, keep):
    """light layers towards crimson, dark layers so that they leave black with a little red"""
    for m in filter(None, (material(record, e) for e in sprites(record))):
        alpha, r, g, b = struct.pack('>I', struct.unpack_from('<I', record, m + 8)[0])
        if struct.unpack_from('<H', record, m)[0] == SUBTRACT:
            top = max(r, g, b)
            r, g, b = round(top * 0.75), top, round(top * 0.96)
        elif isinstance(keep, tuple):
            r, g, b = (round(max(r, g, b) * v) for v in keep)
        else:
            r, g, b = max(r, g, b), round(g * keep), round(b * keep)
        struct.pack_into('<I', record, m + 8, alpha << 24 | r << 16 | g << 8 | b)


def recolour(record, special, first, second, strength, size):
    """light layers in the two colours, dark layers so that they leave black with a little red"""
    record, k = bytearray(record), 0
    resize(record, size)
    for i, m in enumerate(m for m in (material(record, e) for e in sprites(record)) if m is not None):
        blend, colour = struct.unpack_from('<H', record, m)[0], struct.unpack_from('<I', record, m + 8)[0]
        if blend == SUBTRACT:
            rgb = (190, 255, 245)
        else:
            rgb = second if k % 2 else first
            k += 1
        alpha = min(255, round((colour >> 24) * (1 if blend == SUBTRACT else strength)))
        if i in special:
            texture, alpha, *wide = special[i]
            struct.pack_into('<H', record, m + 4, texture)
            struct.pack_into('<2f', record, m + 12, *wide)
        struct.pack_into('<I', record, m + 8, alpha << 24 | rgb[0] << 16 | rgb[1] << 8 | rgb[2])
    return record


def ours(counts, slots=REAL):
    """the slots have exactly the copies that this tool writes"""
    return all(struct.unpack_from('<2I', counts, fx.COUNTS_AT + s * 8) == (r.count, 0) for s, r in slots.items())


def named(table, slots=REAL):
    """rows of the shared bullet table that name one of the slots"""
    return [k for k in range(len(table) // 96) if table[k * 96 + 0x51] + FIRST in slots]


def demonic(original, slot):
    out = []
    for effect, *how in STOCK[slot]:
        special = {sprite: v for (e, sprite), v in SPECIAL.get(slot, {}).items() if e == effect}
        record = recolour(original[effect], special, *how)
        raise_by(record, STOCK_LIFT.get(slot, ALL[slot].lift))
        out += parts(record)
    return bytes(join(out))


def records_of(index, bank):
    return [bank[o:o + s] for o, s in (struct.unpack_from('<2I', index, 8 + k * 8) for k in range(fx.EFFECTS))]


def build(kind, folder, read, stock):
    slots, source_too = ADDED.get(kind, (REAL, kind != 'demonic'))
    index, bank = read(FILES[1]), read(FILES[2])
    counts = bytearray(read(FILES[0]))
    records, original = records_of(index, bank), records_of(stock(FILES[1]), stock(FILES[2]))
    if fx.pack_effects(records, index) != (index, bank):
        raise SystemExit('the effect bank does not rebuild byte for byte')
    stock_counts = stock(FILES[0])
    added = {}

    tidx, tbank = read(FILES[3]), read(FILES[4])
    n, _, o0, s0, o1, s1 = struct.unpack_from('<6I', tidx, 0)
    first, second = tbank[o0:o0 + s0], tbank[o1:o1 + s1]
    textures = fx.split_textures(first)
    if n != 2 or fx.pack_textures(first, textures) != first:
        raise SystemExit('the effect texture bank does not rebuild byte for byte')
    if len(textures) < STOCK_TEXTURES:
        raise SystemExit('the effect texture bank is not the one of DW6')
    settings = textures[0][4:8]
    if source_too:
        source = woz.read_entry(folder, ENTRY_EFFECTS)
        number, = struct.unpack_from('<I', source, 0)
        offs = [*struct.unpack_from('<%dI' % number, source, 4), len(source)]
        pictures = fx.split_textures(woz.read_entry(folder, ENTRY_TEXTURES))
        if len(textures) == STOCK_TEXTURES:                      # number 122 is the whirlwind of the Empires layer
            textures.append(textures[0])
        known = {t: k for k, t in enumerate(textures) if k >= EMPIRES_TEXTURES}

    if named(read(BULLETS), slots):
        raise SystemExit('BulletData.bin already uses these slots, rows %s' % named(read(BULLETS), slots))
    mine = ours(counts, slots)
    for slot in slots:
        used, = struct.unpack_from('<I', counts, fx.COUNTS_AT + slot * 8)
        if struct.unpack_from('<I', stock_counts, fx.COUNTS_AT + slot * 8)[0] or used and not mine:
            raise SystemExit('effect slot %d is in use' % slot)
        if source_too and (kind != 'chosen' or slot not in CHOSEN_DEMONIC):
            effect, count, lift, size, red = slots[slot]
            record = convert(source[offs[effect]:offs[effect + 1]], lift, size)
            if red != 1:
                redden(record, red)
            for element in sprites(record):
                m = material(record, element)
                k, = struct.unpack_from('<H', record, m + 4)
                t = pictures[k][:4] + settings + pictures[k][8:]
                if t not in known:
                    known[t] = len(textures)
                    textures.append(t)
                    added[k] = known[t]
                struct.pack_into('<H', record, m + 4, known[t])
        else:
            count = slots[slot].count
            record = demonic(original, slot)
        g1fx_ps3.validate_pc_xf1g_strict(bytes(record), 'effect slot %d' % slot, len(textures), 16)
        records[slot] = bytes(record)
        struct.pack_into('<2I', counts, fx.COUNTS_AT + slot * 8, count, 0)
    new_index, new_bank = fx.pack_effects(records, index)
    blob = fx.pack_textures(first, textures)
    at = len(blob) + -len(blob) % 16
    whole = blob + bytes(at - len(blob)) + second
    files = dict(zip(FILES, (bytes(counts), new_index, new_bank, struct.pack('<6I', n, 0, 0, len(blob), at, s1) + tidx[24:],
                             whole + bytes(-len(whole) % 16))))
    total = sum(struct.unpack_from('<I', counts, fx.COUNTS_AT + k * 8)[0] for k in range(fx.EFFECTS))
    print('%d effects, %d objects, %d textures' % (
        sum(struct.unpack_from('<I', counts, fx.COUNTS_AT + k * 8)[0] > 0 for k in range(fx.EFFECTS)), total, len(textures)))
    print('new textures (source: number):', ', '.join('%d: %d' % kv for kv in sorted(added.items())) or 'none')
    return files


def check(read, stock):
    counts, records = read(FILES[0]), records_of(read(FILES[1]), read(FILES[2]))
    if not ours(counts):
        print("Orochi's effects are not in these files, or a later layer has overwritten them: run this tool again, last")
        return 1
    if named(read(BULLETS)):
        print('BulletData.bin uses the same slots, rows', named(read(BULLETS)))
        return 1
    o0, s0 = struct.unpack_from('<2I', read(FILES[3]), 8)
    number, = struct.unpack_from('<I', read(FILES[4]), o0 + 16)
    for slot in REAL:
        g1fx_ps3.validate_pc_xf1g_strict(records[slot], 'effect slot %d' % slot, number, 16)
    original = records_of(stock(FILES[1]), stock(FILES[2]))
    dark = {s for s in REAL if records[s] == demonic(original, s)}
    name = {(): 'real', tuple(sorted(REAL)): 'demonic', tuple(sorted(CHOSEN_DEMONIC)): 'chosen'}.get(tuple(sorted(dark)))
    if not name:
        print('mixed sets')
        return 1
    more = ''
    for who, slots in (('Orochi X', REAL_X), ('Sun Wukong', REAL_W), ('Da Ji', REAL_D), ('Kiyomori Taira', REAL_K),
                       ('Tadakatsu Honda', REAL_T), ('Keiji Maeda', REAL_M)):
        if not ours(counts, slots):
            continue
        for slot in slots:
            g1fx_ps3.validate_pc_xf1g_strict(records[slot], 'effect slot %d' % slot, number, 16)
        plain = {s for s in slots if records[s] == demonic(original, s)}
        if plain not in (set(), set(slots)):
            print('mixed sets in the slots of ' + who)
            return 1
        more += ', %s of %s' % ('the set from Dynasty Warriors 6 alone' if plain else 'the real set', who)
    print('ok: the %s set%s, %d textures' % (name, more, number))
    return 0


def main(a):
    if len(a) == 3 and a[0] == 'check':
        return check(fx.reader(a[1], a[2]), fx.reader(a[2]))
    if len(a) != 5 or a[0] not in ('real', 'demonic', 'chosen', *ADDED):
        print(__doc__)
        return 2
    read, stock = fx.reader(a[2], a[3]), fx.reader(a[3])
    done = {}                                                   # effects of others that some of his bullets show
    now = lambda rel: done.get(rel) or read(rel)  # noqa: E731
    if a[0] in ADDED and not ours(read(FILES[0])):
        done = build('chosen' if ADDED[a[0]][1] else 'demonic', a[1], now, stock)
    if a[0].startswith('keiji') and not ours(now(FILES[0]), REAL_T):
        done = build(a[0].replace('keiji', 'tadakatsu'), a[1], now, stock)
    fx.write_files(a[4], build(a[0], a[1], now, stock))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
