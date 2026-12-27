"""How much of a battle's scene memory the motion sets take (docs/engine_fixes.md 3.12), and the list for its test.

  python -I tools/motion_memory.py                      a table: every battle with stock sets and with every moveset on
  python -I tools/motion_memory.py --list <folder>      also writes <folder>/battles.txt for tests/battle_memory_test.cpp
                                                        (and the game's own sets, taken from its archive, beside it)
  --mods <folder>   the mods folder with guests/ and movesets/ (default: the installed one)

A battle loads the set of every kind of unit in its scenario file, 13 sets of soldiers and guards (seen in one battle, taken for all),
and those of the players (FUN_004F0210). Without a player's choice the table takes the two largest added officers.
"""
import argparse
import glob
import os
import struct
import sys

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, 'tools'), os.path.join(REPO, 'tools', 'linkdata')]
import challenge_table  # noqa: E402
import linkdata  # noqa: E402

FIRST_ENTRY, SETS, UNIT = 0x4A7, 0x41, 0x48
MOST = 30   # FUN_0042ACA0 stops there
# Read from the dump of the crash of 2026-12-26 (Wu Zhang, scenario 43, as Lu Bu), in the game's order.
CRASH = [0x16, 0x33, 0x2D, 0x35, 0x30, 0x32, 0x29, 0x2A, 0x36, 0x02, 0x2C, 0x00, 0x14, 0x26, 0x37, 0x3B, 0x2B, 0x0E, 0x0D,
         0x3E, 0x20, 0x21, 0x28, 0x40, 0x3A, 0x39, 0x10]
CRASH_STAGE, CRASH_ON = 43, {'xiahoudun', 'dianwei', 'luxun', 'sunce', 'guanping', 'weiyan', 'huangzhong', 'xiahouyuan'}
ALWAYS = [0x33, 0x2D, 0x35, 0x30, 0x32, 0x36, 0x26, 0x37, 0x3B, 0x3E, 0x40, 0x3A, 0x39]


def parts(d, at):
    n = struct.unpack_from('<I', d, at)[0]
    sizes = struct.unpack_from('<%dI' % n, d, at + 4)
    at += ((n + 4) & ~3) * 4
    out = []
    for size in sizes:
        out.append((at, size))
        at += size
    return out


def need(d):
    """The memory of a set's clips: 32 bytes more than each clip, as FUN_00664AA0 and the allocator have it."""
    return sum(size + 32 for part, size in parts(d, 0)[2:5] if size for _, size in parts(d, part) if size)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--data', default=REPO)
    a.add_argument('--mods')
    a.add_argument('--list')
    a.add_argument('--that-day', help='a mods folder with the movesets as they were in the crash of 2026-12-26: they are smaller now')
    a = a.parse_args()
    game = os.path.join(a.data, 'DW6 PC')
    mods = a.mods or os.path.join(game, 'mods')
    with open(os.path.join(game, 'LINKDATA_UK.IDX'), 'rb') as f:
        index = f.read()
    with open(os.path.join(game, 'LINKDATA_UK.BIN'), 'rb') as f:
        class Bin:
            size = os.path.getsize(f.name)

            @staticmethod
            def read_at(at, n):
                f.seek(at)
                return f.read(n)
        archive = linkdata.HDArchive(index, Bin, '<')
        stock = {n: archive.read(archive.entries[FIRST_ENTRY + n]) for n in range(SETS)}
    with open(os.path.join(a.data, 'extracted', 'pc', 'common', 'unittype.bin'), 'rb') as f:
        units = f.read()
    names = challenge_table.unit_names(a.data)
    number = {''.join(c for c in n.lower() if c.isalpha()): u for u, n in names.items() if u < 41}
    def movesets(mods):
        out = {}
        for path in sorted(glob.glob(os.path.join(mods, 'movesets', '*', '*', 'moves.bin'))):
            who = os.path.basename(os.path.dirname(os.path.dirname(path)))
            if who in number:
                with open(path, 'rb') as f:
                    out[number[who]] = (who, path, need(f.read()))
        return out

    chosen, guests = movesets(mods), []
    then = movesets(a.that_day) if a.that_day else chosen
    for path in sorted(glob.glob(os.path.join(mods, 'guests', '*', 'moves.bin'))):
        with open(path, 'rb') as f:
            guests.append((need(f.read()), path))
    guests.sort(reverse=True)

    lines = []
    folder = a.list
    if folder:
        os.makedirs(folder, exist_ok=True)
        for n, d in stock.items():
            with open(os.path.join(folder, 'set%02x.bin' % n), 'wb') as f:
                f.write(d)

    def line(name, sets, on, players=(), chosen=chosen):
        out = [name]
        for n in sets:
            own = n in chosen and chosen[n][0] in on
            out.append('%d %s' % (n, chosen[n][1] if own else os.path.join(folder, 'set%02x.bin' % n)))
        lines.append('|'.join(out + ['%d %s' % (0x41, p) for p in players]))

    def total(sets, on, chosen=chosen):
        return sum(chosen[n][2] if n in chosen and chosen[n][0] in on else need(stock[n]) for n in sets if stock[n]) / 2**20

    every = {who for who, _, _ in chosen.values()}
    if folder:
        line('the crash of 2026-12-26', CRASH, CRASH_ON, chosen=then)
    print('the crash: %.1f MB with the game\'s sets, %.1f MB with the movesets of that day' % (total(CRASH, ()), total(CRASH, CRASH_ON, then)))
    print('players: +%.1f MB (%s)' % (sum(g for g, _ in guests[:2]) / 2**20,
                                      ', '.join(os.path.basename(os.path.dirname(p)) for _, p in guests[:2])))
    rows = []
    for stage in range(64):
        try:
            d = challenge_table.scenario(a.data, stage)
        except OSError:
            continue
        at, size = struct.unpack_from('<2I', d, 4 + 8)
        sets = []
        for place in range(size // 0x80):
            unit = struct.unpack_from('<i', d, at + place * 0x80 + 0x30)[0]
            if 0 <= unit < len(units) // UNIT:
                n = struct.unpack_from('<i', units, unit * UNIT + 0x10)[0]
                if 0 <= n < SETS and n not in sets:
                    sets.append(n)
        if stage == CRASH_STAGE and set(CRASH) - set(sets) - set(ALWAYS) - {0x10}:
            sys.exit('the sets of scenario %d are not those of the crash: %s' % (stage, sorted(set(CRASH) - set(sets) - set(ALWAYS))))
        sets = (sets + [n for n in ALWAYS if n not in sets])[:MOST]
        rows.append((total(sets, every), total(sets, ()), stage, len(sets)))
        if folder:
            line('scenario %d' % stage, sets, every, [p for _, p in guests[:2]])
    more = max(most - own for most, own, _, _ in rows) + sum(g for g, _ in guests[:2]) / 2**20
    print('beyond the game\'s own sets, players included: at most %.1f MB; the scene gets 64 more%s'
          % (more, '' if more < 64 else ' - TOO LITTLE'))
    for most, own, stage, count in sorted(rows, reverse=True):
        print('scenario %2d: %2d sets, the game\'s %5.1f MB, with every moveset %5.1f MB' % (stage, count, own, most))
    if folder:
        with open(os.path.join(folder, 'battles.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
