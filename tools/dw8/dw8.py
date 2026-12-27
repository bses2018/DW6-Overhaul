"""Read-only reader for Dynasty Warriors 8: Xtreme Legends Complete Edition (Steam 278080): costumes.

  python -I tools/dw8/dw8.py check <game folder>                 which costume sources are there and complete?
  python -I tools/dw8/dw8.py list <game folder>                  every costume: officer, pack or base entry, file
  python -I tools/dw8/dw8.py get <game folder> <costume> <out>   writes <out>.g1m and <out>.g1t
                             <costume> = dlc:<file number> (from a pack) or base:<archive entry>

Packs are taken from RES only: Steam puts a pack's list and files there when the player owns it.  The game also
ships a second folder with the data of every pack, owned or not; this tool does not use it on purpose.
Formats and proof: docs/re/import_dw8_outfits.md.  Never commit what this tool writes: it is game data.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'wo3u'))
import wo3u  # noqa: E402  (same 32-byte index records and the same zlib chunks)

PACKS = {316442: 'DW3', 316443: 'DW4', 316444: 'DW5', 316445: 'DW6'}
FIRST_COSTUME, SLOTS = 250, 16      # item id = 250 + 16 * officer + slot; slot 3-6 = DW3-DW6
NAME_ENTRY, NAME_FIRST = 1, 200     # archive entry with the text tables; officer n = English line 200 + n
OFFICERS = 82
# first archive entry of each officer's costumes in the base game; the next officer's first entry ends the range
BASE_FIRST = [703, 709, 712, 715, 719, 722, 725, 728, 732, 735, 738, 741, 745, 748, 751, 754, 757, 760, 763, 766, 769,
              773, 776, 779, 783, 786, 789, 792, 795, 798, 801, 804, 807, 810, 813, 816, 819, 822, 825, 829, 832, 835, 838]


def parts(d):
    """u32 count, count x (u32 offset, u32 size)."""
    count = struct.unpack_from('<I', d)[0]
    if not 0 < count < 4096:
        raise ValueError('not a container')
    return [d[o:o + s] for o, s in (struct.unpack_from('<II', d, 4 + 8 * i) for i in range(count))]


def lines(t):
    """Text table: 'XL', u16 0x13, u32 size, u16 count, u16 columns, u16 data offset; then u32 string offsets."""
    if t[:2] != b'XL':
        raise ValueError('not a text table')
    count, base = struct.unpack_from('<H2xH', t, 8)
    return [t[base + o:t.index(b'\0', base + o)].decode('cp1252', 'replace')
            for o in struct.unpack_from('<%dI' % count, t, base)]


class Game:
    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, 'LINKDATA.IDX'), 'rb') as f:
            d = f.read()
        self.table = [struct.unpack_from('<4Q', d, o) for o in range(0, len(d) - 31, 32)]
        # the offsets start again at every archive file
        self.starts = [i for i in range(1, len(self.table)) if self.table[i][0] < self.table[i - 1][0]]

    def entry(self, i):
        off, _, stored, packed = self.table[i]
        name = 'LINKDATA%d.BIN' % sum(i >= s for s in self.starts)
        with open(os.path.join(self.folder, name), 'rb') as f:
            f.seek(off)
            raw = f.read(stored)
        return wo3u.unpack(raw) if packed else raw

    def loose(self, number):
        return os.path.join(self.folder, 'RES', 'D%05dE.bin' % number)

    def names(self):
        return lines(parts(parts(self.entry(NAME_ENTRY))[0])[5])[NAME_FIRST:NAME_FIRST + OFFICERS]

    def pack(self, app):
        """[(officer, slot, [(file number, size)])], or None when the player does not have the pack."""
        path = os.path.join(self.folder, 'RES', '%dE.bin' % app)
        if not os.path.isfile(path):
            return None
        out = []
        with open(path, 'rb') as f:
            items = parts(f.read())
        for item in items:
            head = parts(item)[0]
            number, count = struct.unpack_from('<iI', head)
            files = [struct.unpack_from('<II', head, 8 + 8 * k) for k in range(count)]
            out.append(((number - FIRST_COSTUME) // SLOTS, (number - FIRST_COSTUME) % SLOTS, files))
        return out

    def costume(self, what):
        """(G1M bytes, G1T bytes) of 'dlc:<n>' or 'base:<n>'."""
        kind, number = what.split(':')
        if kind == 'dlc':
            with open(self.loose(int(number)), 'rb') as f:
                d = f.read()
        else:
            d = self.entry(int(number))
        model, texture = parts(d)[:2]
        if model[:4] != b'_M1G' or texture[:4] != b'GT1G':
            raise ValueError('%s is not a costume' % what)
        return model, texture

    def base(self, officer):
        """[(look, archive entry)] of the base game, for the 42 officers of BASE_FIRST.  The DW8 look comes first; the
        last two are DW7's look and its recolour, one model with two textures.  Runs of four have a recolour of the DW8
        look as well.  Xiahou Dun has each DW7 texture, and the DW8 look, with and without the eyepatch."""
        run = range(BASE_FIRST[officer], BASE_FIRST[officer + 1])
        looks = {3: ('DW8', 'DW7', 'DW7b'), 4: ('DW8', 'DW8b', 'DW7', 'DW7b'),
                 6: ('DW8', 'DW8-no-patch', 'DW7', 'DW7b', 'DW7-no-patch', 'DW7b-no-patch')}[len(run)]
        return list(zip(looks, run))


def check(game):
    names, bad = game.names(), 0
    good = names[0] == 'Xiahou Dun' and names[16] == 'Lu Bu' and names[41] == 'Meng Huo'
    bad += not good
    print('officer names: %s' % ('ok' if good else 'DIFFERENT'))
    for i in BASE_FIRST[:-1]:
        try:
            game.costume('base:%d' % i)
        except (ValueError, struct.error, IndexError) as e:
            bad += 1
            print('base entry %d: DIFFERENT (%s)' % (i, e))
    for app, name in PACKS.items():
        items = game.pack(app)
        if items is None:
            print('%s costumes (%d): not owned or not installed' % (name, app))
            continue
        lost = [n for _, _, files in items for n, size in files
                if not os.path.isfile(game.loose(n)) or os.path.getsize(game.loose(n)) != size]
        bad += len(lost)
        print('%s costumes (%d): %d, %s' % (name, app, len(items), 'complete' if not lost else 'DAMAGED: %s' % lost[:5]))
    return bad


def listing(game):
    names = game.names()
    rows = {}
    for app, name in PACKS.items():
        for officer, _, files in game.pack(app) or []:
            rows.setdefault(officer, []).append('%s dlc:%d' % (name, files[0][0]))
    for officer, name in enumerate(names):
        base = ['%s base:%d' % x for x in game.base(officer)] if officer < len(BASE_FIRST) - 1 else []
        if base or officer in rows:
            print('%2d %-14s %s' % (officer, name, '  '.join(rows.get(officer, []) + base)))


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) == 2 and a[0] == 'check':
        return 1 if check(Game(a[1])) else 0
    if len(a) == 2 and a[0] == 'list':
        listing(Game(a[1]))
        return 0
    if len(a) == 4 and a[0] == 'get':
        for ext, data in zip(('.g1m', '.g1t'), Game(a[1]).costume(a[2])):
            with open(a[3] + ext, 'wb') as f:
                f.write(data)
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
