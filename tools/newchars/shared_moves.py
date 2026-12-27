"""The stock moves of an officer who has no motion file of his own: 17 of the game's 41 officers share theirs.  Library of tools/newchars.

Their .bin holds only the tables; the clips are in PtnMotion0N.bin, and a row of PtnData.bin says which of them belong to
whom (docs/re/movesets.md, section 2).  whole() puts them where the other officers have them, so that a new set of moves
starts from everything he does.  The game looks into the officer's own file first, so such a file works like any other.

  python -I tools/newchars/shared_moves.py <extracted/pc> <host, e.g. 32Gien> <out .bin>      for check.py
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', d) for d in ('moveset',)]
import build_container  # noqa: E402
import dw6tables  # noqa: E402

FIRST_GROUP = 4                 # 0-3: reactions that nobody has in his own file


def read(folder, name):
    with open(os.path.join(folder, name), 'rb') as f:
        return f.read()


def shared(folder, number):
    """{slot: clip} of the motion set `number`"""
    head = dw6tables.sections(read(folder, 'PtnData.bin'))
    groups, wide, variants, sets = head[0][:4]
    out, row = {}, (groups + 15) // 16 * 16
    if number >= sets:
        return out
    count = [sum(b != 0xFF for b in head[2][g * 16:g * 16 + variants]) for g in range(groups)]
    chosen = head[3][number * row:number * row + groups]
    for f in range(len(head[4]) // 16):
        held, at, secs = [g for g in struct.unpack_from('<8H', head[4], f * 16) if g != dw6tables.SENT], 0, None
        for g in held:
            if g >= FIRST_GROUP and chosen[g] != 0xFF:
                secs = secs or dw6tables.sections(read(folder, 'PtnMotion%02d.bin' % f))
                slots = struct.unpack_from('<%dH' % wide, head[1], g * ((wide * 2 + 15) // 16 * 16))
                out.update({s: bytes(c) for s, c in zip(slots, dw6tables.sections(secs[at + chosen[g]]))
                            if s != dw6tables.SENT and len(c)})
            at += count[g]
    return out


def whole(folder, stock, number):
    """the motion file `stock` of the set `number` with the clips that it leaves to the shared files"""
    secs = [bytes(s) for s in dw6tables.sections(stock)]
    bank, more = [bytes(c) for c in dw6tables.sections(secs[2])], shared(folder, number)
    missing = [s for s in more if not bank[s]]
    if not missing:
        return stock
    for s in missing:
        bank[s] = more[s]
    secs[2] = build_container.pack_bank(bank)
    return build_container.pack_container(secs)


def main(a):
    if len(a) != 3:
        print(__doc__)
        return 2
    folder = os.path.join(a[0], 'action', 'unit', 'motion')
    with open(a[2], 'wb') as f:
        f.write(whole(folder, read(folder, a[1] + '.bin'), int(a[1][:2])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
