"""Read-only reader for Warriors Orochi 3 Ultimate Definitive Edition (Steam 1879330): entries and move tables.

  python -I tools/wo3u/wo3u.py check <game folder>                        are the known entries where we expect them?
  python -I tools/wo3u/wo3u.py get <game folder> <archive> <index> <out>  write one entry, decompressed (archive 000-003)
  python -I tools/wo3u/wo3u.py moves <game folder> <index>                attack table of a move container (archive 000)
  python -I tools/wo3u/wo3u.py looks <game folder>                        which costumes of the officers are in this copy?

The files have no names; the index is the identity.  Layout and proof: docs/re/import_orochi.md, section 6.2.
Never commit what this tool writes: it is game data.
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'anim'))
import g1a  # noqa: E402

FPS = 60    # unit of every frame number in the tables
NONE = 0x1FF
BUTTON = {0: '-', 1: 'square', 2: 'triangle', 4: 'special'}
# index in LINKFILE_000: (decompressed size, what it is)
KNOWN = {
    6873: (2253632, 'Tadakatsu moves'), 7196: (883808, 'Tadakatsu moves, second part'),
    6901: (1778800, 'Orochi moves'), 7224: (815264, 'Orochi moves, second part'),
    6910: (1803264, 'Orochi X moves'), 7233: (849456, 'Orochi X moves, second part'),
    7992: (839816, 'Tadakatsu body'), 8496: (873892, 'Tadakatsu texture'), 10475: (134064, 'Tadakatsu weapon'),
    8042: (906200, 'Orochi body'), 8588: (873892, 'Orochi texture'), 10587: (142656, 'Orochi weapon'),
    8115: (364604, 'Demonic Red Hare body'), 8706: (655492, 'Demonic Red Hare texture'),
    8068: (862400, 'Orochi X body'), 8630: (873892, 'Orochi X texture'), 10623: (142656, 'Orochi X weapon'),
}

# The costumes of 45 characters: 0-41 are DW6's officers and Meng Huo, 42 Cai Wenji, 43 Da Qiao, 44 Jiang Wei.
# docs/re/import_wo3u_outfits.md, section 1
CAST, MENG_HUO, CAI_WENJI = 45, 41, 42
DLC = {'dw4': 0, 'dw3': 1, 'evolved': 5}            # LINKFILE_003, body 22060 + 15 n + this, page 2175 further
GAME = {'dw7': (0, 0), 'dw6': (1, 2), 'dw5': (2, 3)}        # LINKFILE_000, (body, page) in the block of an officer
LOOKS = 'dw3', 'dw4', 'dw5', 'dw6', 'dw7', 'evolved'
PAGE = 1747708                                      # bytes of the texture entry of every one of these costumes


def look(name, n):
    """(archive, body, texture) of a costume of character n"""
    if not 0 <= n < CAST:
        raise ValueError('no character %d' % n)
    if name in DLC:
        body = 22060 + 15 * n + DLC[name]
        return '003', body, body + 2175
    body, page = GAME[name]
    if n > CAI_WENJI:                               # she has one body and two pages, the others three and four
        body, page = body - 2, page - 2
    elif n == CAI_WENJI and name != 'dw7':
        raise ValueError('Cai Wenji has no older costume')
    if (name, n) == ('dw7', 0):                     # 7796 is Xiahou Dun without the eyepatch, with the same page
        body = -1
    return '000', 7796 + 3 * n + body, 8202 + 4 * n + page


def looks(folder, name, numbers=range(MENG_HUO)):
    """The characters of `numbers` whose costume is in this copy of the game.  An officer who was not in that game has none."""
    out, table = [], {}
    for n in numbers:
        try:
            arc, body, page = look(name, n)
            if arc not in table:
                table[arc] = index(folder, arc)
            if table[arc][page][1] == PAGE and read_entry(folder, arc, body, table[arc])[:4] == b'_M1G':
                out.append(n)
        except (OSError, IndexError, ValueError, struct.error, zlib.error):
            pass
    return out


def index(folder, arc):
    """[(offset, size, stored size, packed)]; empty entries have size 0."""
    d = open(os.path.join(folder, 'LINKIDX_%s.BIN' % arc), 'rb').read()
    return [struct.unpack_from('<4Q', d, o) for o in range(0, len(d) - 31, 32)]


def unpack(raw):
    """chunk size, chunk count, total size, chunk sizes; every chunk at 0x80 steps: u32 length + zlib stream."""
    _, count, total = struct.unpack_from('<3I', raw)
    sizes = struct.unpack_from('<%dI' % count, raw, 12)
    pos, out = (12 + 4 * count + 0x7F) & ~0x7F, []
    for size in sizes:
        part = raw[pos:pos + size]
        out.append(zlib.decompress(part[4:4 + struct.unpack_from('<I', part)[0]]) if part[4:5] == b'\x78' else part)
        pos = (pos + size + 0x7F) & ~0x7F
    data = b''.join(out)
    if len(data) < total:
        raise ValueError('short entry: %d of %d' % (len(data), total))
    return data[:total]


def read_entry(folder, arc, i, table=None):
    off, size, stored, packed = (table or index(folder, arc))[i]
    if not size:
        raise ValueError('entry %d of %s is empty' % (i, arc))
    with open(os.path.join(folder, 'LINKFILE_%s.BIN' % arc), 'rb') as f:
        f.seek(off)
        raw = f.read(stored)
    return unpack(raw) if packed else raw


def sections(d):
    """The six sections: 320 actions of 64 B, 192 attacks of 96 B, rows of 16 B, clips, second bank, spare."""
    head = struct.unpack_from('<7I', d)
    if head[0] != 6 or 32 + sum(head[1:]) > len(d):
        raise ValueError('not a move container')
    out, pos = [], 32
    for size in head[1:]:
        out.append(d[pos:pos + size])
        pos += size
    return out


def clips(bank):
    """{slot: G1A bytes}; u32 count, u32 size[count] (0 = empty slot), then the clips at the end of the bank."""
    count = struct.unpack_from('<I', bank)[0]
    sizes = struct.unpack_from('<%dI' % count, bank, 4)
    pos, out = len(bank) - sum(sizes), {}
    for slot, size in enumerate(sizes):
        if size:
            out[slot] = bank[pos:pos + size]
            pos += size
    return out


def moves(d):
    actions, attacks, _, bank = sections(d)[:4]
    clip = clips(bank)
    # attack i belongs to action 0x80 + i; the second part of a moveset holds the actions 0x140-0x27F instead
    second = not struct.unpack_from('<H', attacks, 8)[0]
    for i in range(len(attacks) // 96):
        r = attacks[96 * i:96 * i + 96]
        number, row = (0x140 + i, i) if second else (0x80 + i, 0x80 + i)
        slot, follow = struct.unpack_from('<H2xH', actions, 64 * row + 8)
        if slot not in clip or not any(r[:8]):
            continue
        button, parent = struct.unpack_from('<bxH', r, 8)
        frames = round(struct.unpack_from('<f', clip[slot], 16)[0] * FPS)
        g = g1a.parse(clip[slot], strict=False)
        hips = g.tracks[dict(g.groups[0])[1]]
        way = g1a.track_pose(hips, frames / FPS).pos[2] - g1a.track_pose(hips, 0).pos[2]
        f = lambda v: '-' if v == 255 else str(v)  # noqa: E731
        print('%03X clip %3d (%3d) %-8s parent %-4s hit %3s-%-3s cut %-3s bullet at %-3s power %-3s next %-4s way %4d' % (
            number, slot, frames, BUTTON.get(button, button), '-' if parent == NONE else '%03X' % parent,
            f(r[20]), f(r[21]), f(r[15]), f(r[18]), f(r[25]), '%03X' % follow if follow else '-', round(way)))


def check(folder):
    table, bad = index(folder, '000'), 0
    for i, (size, what) in sorted(KNOWN.items()):
        good = i < len(table) and table[i][1] == size
        bad += not good
        print('%-5d %-30s %s' % (i, what, 'ok' if good else 'DIFFERENT: %s' % (table[i][1] if i < len(table) else 'none')))
    return bad


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) == 2 and a[0] == 'check':
        return 1 if check(a[1]) else 0
    if len(a) == 5 and a[0] == 'get':
        with open(a[4], 'wb') as f:
            f.write(read_entry(a[1], a[2], int(a[3])))
        return 0
    if len(a) == 3 and a[0] == 'moves':
        moves(read_entry(a[1], '000', int(a[2])))
        return 0
    if len(a) == 2 and a[0] == 'looks':
        for name in LOOKS:
            have = looks(a[1], name, range(CAST))
            print('%-8s %2d of %d, without: %s' % (name, len(have), CAST, ' '.join(str(n) for n in range(CAST) if n not in have) or '-'))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
