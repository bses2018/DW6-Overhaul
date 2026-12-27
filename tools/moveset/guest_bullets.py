"""bullets.bin of an added officer: his own rows of the bullet table (docs/re/guest_bullets.md).

    python -I tools/moveset/guest_bullets.py ranges <folder with the stock motion files> [more BulletData.bin ...]

prints src/game/guest_bullets.inc: the values that the game's own rows and attack records have at each place.  The DLL
refuses a row with any other value.  A kit imports pack().
"""
import os
import struct
import sys

ROW, RECORD, MAX_ROWS = 0x60, 0x40, 64
# kLowEffects of guest_bullets.cpp: free slots that a row cannot name by itself
LOW_EFFECTS = 99, 102, 105, 107, 112, 113, 23, 27, 29, 31, 34, 40, 51, 52, 101, 106, 122
NO_MODEL, IN_HAND = 0xFF, 0xFE
# numbers that the code only calculates with; guest_bullets.cpp has a rule of its own for each
FREE = {0x0E, 0x0F, *range(0x40, 0x48), 0x49, 0x4E, 0x50, 0x51, 0x52, 0x53}


def row(stock, start=0, effect=0, **fields):
    """a stock row with other values -> (row, start radius, effect) for pack()

    fields: life power flags radius height shape speed follow scale targets model; with flag 3 `radius` is the growth per frame.
    model: NO_MODEL or IN_HAND, what the officer holds in his right hand.
    effect: 0x7C to 0x122 or one of LOW_EFFECTS, 0 = as in the stock row.  scale: 10 = as large as the effect is made."""
    places = {'life': ('B', 0x0E), 'power': ('B', 0x0F), 'flags': ('<I', 0x40), 'radius': ('<H', 0x44),
              'height': ('<H', 0x46), 'shape': ('B', 0x48), 'speed': ('B', 0x49), 'follow': ('B', 0x4E),
              'scale': ('B', 0x52), 'targets': ('B', 0x53), 'model': ('B', 0x50)}
    out = bytearray(stock)
    for name, value in fields.items():
        struct.pack_into(places[name][0], out, places[name][1], value)
    return bytes(out), start, effect


def pack(rows):
    """{number 0-254, as the attack records name it: (row of 0x60 bytes, start radius, effect)} -> the file"""
    if not 1 <= len(rows) <= MAX_ROWS or any(not 0 <= n <= 254 or len(r[0]) != ROW for n, r in rows.items()):
        raise ValueError('1 to %d rows of %d bytes, numbers 0 to 254' % (MAX_ROWS, ROW))
    for n, r in rows.items():
        if r[2] and not 0x7C <= r[2] < 0x123 and r[2] not in LOW_EFFECTS:
            raise ValueError('row %d: effect %d' % (n, r[2]))
        # Flag 18: the effect takes the angles of the bullet.  A bullet that lies still gets them from its flags 9 (where the
        # officer looks), 10 or 11 (axis of the bone), else from the way from his feet to the starting point: straight up.
        flags, = struct.unpack_from('<I', r[0], 0x40)
        if flags >> 18 & 1 and flags >> 8 & 1 and not flags >> 9 & 7 and r[0][0x51] != 0xFF:
            raise ValueError('the effect of row %d would stand upright: set flag 9' % n)
    return b'DWBT' + struct.pack('<HH', 1, len(rows)) + b''.join(
        struct.pack('<BxHHxx', n, start, effect) + bytes(data) for n, (data, start, effect) in sorted(rows.items()))


def records(folder):
    """attack records of all officers"""
    for name in sorted(os.listdir(folder)):
        data = open(os.path.join(folder, name), 'rb').read()
        if len(data) < 32 or not name.endswith('.bin'):
            continue
        count, *sizes = struct.unpack_from('<8I', data)
        if not 2 <= count <= 7 or 32 + sum(sizes[:count]) != len(data) or sizes[1] != 192 * RECORD:
            continue
        at = 32 + sizes[0]
        yield from (data[i:i + RECORD] for i in range(at, at + sizes[1], RECORD))


def ranges(folder, tables):
    rows = []
    for path in [os.path.join(folder, 'BulletData.bin'), *tables]:
        data = open(path, 'rb').read()
        rows += [data[i:i + ROW] for i in range(0, 256 * ROW, ROW)]
    attacks = list(records(folder))
    if len(attacks) < 40 * 192:
        sys.exit('the motion files are missing')
    out = []
    for at in range(ROW):
        if at in FREE:
            continue
        seen = {r[at] for r in rows}
        if len(seen) > 1 and at < RECORD:       # the first part of a row is an attack record
            seen |= {r[at] for r in attacks}
        spans = []
        for v in sorted(seen):
            if spans and v == spans[-1][1] + 1:
                spans[-1][1] = v
            else:
                spans.append([v, v])
        out += ['{0x%02X, 0x%02X, 0x%02X},' % (at, lo, hi) for lo, hi in spans]
    return out


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] != 'ranges':
        sys.exit(__doc__)
    cells = ranges(sys.argv[2], sys.argv[3:])
    print('// Place in the row, lowest and highest value.  Made by tools/moveset/guest_bullets.py, do not edit.')
    for i in range(0, len(cells), 6):
        print(' '.join(cells[i:i + 6]))
