"""Does the game make every bullet that a motion file names?

    python -I tools/moveset/check_bullets.py <folder with the stock motion files> <moves.bin> [more files ...]

The bullet makers FUN_0051e240 and FUN_0051f600 leave at once when bit 23 of the first word of the attack record is
clear, and FUN_0051bfa0 never opens a channel with hit type 0xFF.  Such a record names a row, but the officer makes no
bullet.  Six stock records are like this; a copy of one is not a fault of the file.
Bit 23 without a row does nothing (eleven stock records have it): it is printed, but it is not a fault.

A kit calls check(data, stock_quirks(folder)) and stops when the first list is not empty.  Exit code 1 = a fault.
"""
import os
import struct
import sys

RECORD, ACTIONS, FIRST = 0x40, 192, 0x140
CHANNELS = ((0x0C, 0x28), (0x1A, 0x2B))                    # hit type, number of the bullet row


def attacks(data):
    """the 192 attack records, or None: not a motion file"""
    if len(data) < 32:
        return None
    count, *sizes = struct.unpack_from('<8I', data)
    if not 2 <= count <= 7 or 32 + sum(sizes[:count]) != len(data) or sizes[1] != ACTIONS * RECORD:
        return None
    at = 32 + sizes[0]
    return [data[i:i + RECORD] for i in range(at, at + sizes[1], RECORD)]


def faults(records):
    """-> [(action, channel, row, reason)], [actions with bit 23 and no row]"""
    dead, idle = [], []
    for i, r in enumerate(records):
        makes = r[2] >> 7
        for c, (kind, row) in enumerate(CHANNELS):
            if r[row] != 0xFF and not makes:
                dead.append((FIRST + i, c, r[row], 'bit 23 is clear'))
            elif r[row] != 0xFF and r[kind] == 0xFF:
                dead.append((FIRST + i, c, r[row], 'the channel is off'))
        if makes and all(r[row] == 0xFF for _, row in CHANNELS):
            idle.append(FIRST + i)
    return dead, idle


def stock_quirks(folder):
    out = set()
    for name in sorted(os.listdir(folder)):
        if name.endswith('.bin'):
            with open(os.path.join(folder, name), 'rb') as f:
                records = attacks(f.read())
            if records:
                out |= set(faults(records)[0])
    return out


def check(data, quirks):
    """-> faults, the same ones as in the stock files, actions with bit 23 and no row"""
    records = attacks(data)
    if not records:
        raise ValueError('not a motion file')
    dead, idle = faults(records)
    return [d for d in dead if d not in quirks], [d for d in dead if d in quirks], idle


def main(a):
    if len(a) < 2:
        print(__doc__)
        return 2
    quirks, bad = stock_quirks(a[0]), 0
    show = lambda ds: ''.join('\n    action %X channel %d row %d: %s' % (s, c + 1, n, why) for s, c, n, why in ds)  # noqa: E731
    print('stock files: %d%s' % (len(quirks), show(sorted(quirks))))
    for path in a[1:]:
        with open(path, 'rb') as f:
            data = f.read()
        dead, same, idle = check(data, quirks)
        named = sum(r[row] != 0xFF for r in attacks(data) for _, row in CHANNELS)
        print('%s: %d bullets named, %d faults%s' % (path, named, len(dead), show(dead)))
        if same:
            print('  as in the stock files:' + show(same))
        if idle:
            print('  bit 23 without a bullet: ' + ' '.join('%X' % s for s in idle))
        bad += len(dead)
    return bad != 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
