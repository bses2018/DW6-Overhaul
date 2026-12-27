"""Read-only reader for the spoken lines of Warriors Orochi 3 Ultimate (Steam): Japanese voice, English text.

  python -I tools/wo3u/spoken_lines.py list <game folder> <character number>
  python -I tools/wo3u/spoken_lines.py check <game folder>        does every line of the table below belong to its speaker?

One table has all lines, row n of the text is voice n. A row names its speaker. The first 65 x 136 rows are the general lines:
65 per character, line k is said on the same occasion by everyone. The rest are the lines of the scenarios.
Formats and what is proven: docs/re/guest_voices.md, section 8. Never commit what this tool prints: it is game text.
"""
import collections
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wo3u  # noqa: E402

TEXT, ROWS = 34, 33994                           # LINKFILE_ENG
FIRST, LAST, VOICES = 14718, 14750, 33995        # LINKFILE_003; the last voice is an empty one behind the lines
PER = 65                                         # general lines per character
EMPTY = 4085                                     # size of the voice of a row without text
MARK = re.compile(rb'\x1b(?:R|..)', re.S)        # colours around names

# number: of the character. lines: {occasion of guest_voices.OCCASIONS: line}, victory and defeat: the result screens.
# A line below PER is a general one of the character, else a row of the whole table. Chosen by what is said in BOTH languages;
# lines that name somebody who is not there are left out, also when only the Japanese one does.
Character = collections.namedtuple('Character', 'number lines victory defeat')
GENERAL = {0: 0, 5: 7, 6: 1, 30: 2, 31: 11, 35: 10, 37: 9, 38: 12, 41: 24, 42: 23, 44: 13, 49: 28}
CHARACTERS = {
    'orochi': Character(109, {
        **GENERAL, 1: 25777, 2: 27219, 3: 13566, 4: 13572, 7: 14, 8: 17144, 9: 32449, 11: 13580, 13: 17156, 15: 17461, 16: 20030,
        20: 13565, 22: 30158, 23: 20055, 28: 30245, 32: 33694, 34: 24, 36: 13582, 40: 26, 41: 37, 45: 30267, 46: 29025, 48: 13570,
        50: 30280}, 27220, 20063),
    'orochix': Character(118, {
        **GENERAL, 1: 13894, 2: 13885, 7: 14, 8: 17488, 9: 23400, 11: 27, 13: 17351, 16: 13884, 18: 27247, 20: 17470, 22: 27246,
        23: 25922, 27: 17554, 28: 30469, 33: 25265, 34: 24, 36: 33703, 39: 26295, 41: 37, 45: 13881, 46: 13880, 47: 13882, 48: 30471,
        50: 30589}, 27248, 30476),
    'daji': Character(110, {
        **GENERAL, 1: 15020, 2: 16639, 3: 29112, 4: 29114, 5: 17126, 7: 15364, 8: 29120, 9: 15340, 11: 29036, 13: 31318, 14: 29613,
        16: 15448, 17: 15447, 19: 15224, 20: 15008, 21: 15429, 22: 29674, 23: 16088, 24: 14548, 26: 29247, 27: 29100, 28: 16755,
        29: 31452, 31: 25, 33: 14549, 34: 26, 36: 33695, 39: 26271, 43: 32655, 45: 13600, 46: 29034, 47: 29684, 48: 13601, 49: 14,
        50: 31322}, 25778, 31471),
    'wukong': Character(112, {
        **GENERAL, 1: 31500, 2: 15646, 3: 17464, 4: 13682, 7: 14, 8: 17988, 9: 16895, 10: 31491, 11: 30274, 13: 18352, 16: 13689,
        17: 14907, 18: 18357, 20: 15653, 22: 17699, 23: 15620, 26: 17989, 27: 31599, 28: 19496, 29: 14943, 32: 33697, 33: 32439,
        34: 28716, 36: 28719, 39: 16907, 45: 14934, 46: 30677, 47: 14906, 48: 16908, 49: 15638, 50: 28}, 25780, 31163),
    'kiyomori': Character(116, {
        **GENERAL, 1: 27241, 2: 19377, 3: 30781, 4: 31057, 7: 30782, 8: 31058, 9: 15528, 10: 17338, 11: 16771, 13: 31028, 15: 15707,
        16: 14643, 17: 31259, 18: 14569, 20: 17336, 22: 27240, 23: 14537, 24: 30774, 27: 31038, 28: 15509, 32: 33701, 33: 16735,
        34: 37, 36: 26, 38: 25, 39: 26289, 40: 30974, 45: 13810, 46: 13818, 47: 17541, 48: 15571, 50: 31062}, 25920, 17349),
    'tadakatsu': Character(81, {
        **GENERAL, 1: 27137, 2: 25885, 3: 12587, 4: 12601, 7: 42, 8: 19226, 9: 21423, 10: 12596, 11: 31816, 13: 19179, 15: 17168,
        16: 17433, 18: 19218, 20: 30306, 22: 19207, 23: 19190, 32: 33666, 33: 31699, 34: 34, 35: 9, 36: 26, 37: 23, 38: 25, 39: 26184,
        42: 10, 43: 31791, 45: 12600, 46: 27, 47: 16215, 48: 8, 49: 14, 50: 28}, 25749, 27136),
    'keiji': Character(66, {
        **GENERAL, 1: 18235, 2: 12062, 3: 30771, 4: 18240, 7: 15979, 8: 29620, 9: 12060, 11: 30762, 13: 17323, 15: 16795, 16: 18257,
        18: 12061, 19: 18226, 20: 12075, 22: 18218, 23: 25870, 24: 30634, 27: 31051, 28: 31026, 34: 18221, 36: 33651, 38: 25,
        39: 26139, 45: 27, 46: 17418, 47: 31081, 49: 14, 50: 28}, 27091, 30772),
}


def table(d):
    """[(speaker, text)]: table 'XL' of {u16 speaker, u16 mood, u32 offset of the text}"""
    columns, rows, width = struct.unpack_from('<3H', d, 6)
    first = struct.unpack_from('<I', d, 12)[0]
    if d[:2] != b'XL' or (columns, width) != (4, 8):
        raise ValueError('unexpected table of lines')
    out = []
    for at in range(first, first + 8 * rows, 8):
        speaker, _, text = struct.unpack_from('<2HI', d, at)
        out.append((speaker, MARK.sub(b'', d[first + text:d.index(b'\0', first + text)]).decode('utf-8', 'replace')))
    return out


def clips(f, start, size):
    """[(offset, bytes)] of the KOVS clips from `start` on, one after the other in steps of 512"""
    out, at = [], 0
    while at < size:
        f.seek(start + at)
        head = f.read(8)
        if head[:4] != b'KOVS':
            raise ValueError('no voice where one should be')
        n = 32 + struct.unpack_from('<I', head, 4)[0]
        out.append((start + at, n))
        at = (at + n + 511) & ~511
    return out


class Game:
    def __init__(self, folder):
        """Raises ValueError or OSError when this is not the game, or not the version we know."""
        self.folder, self.lines, self.voices = folder, table(wo3u.read_entry(folder, 'ENG', TEXT)), None
        if len(self.lines) != ROWS:
            raise ValueError('%d lines, expected %d' % (len(self.lines), ROWS))

    def line(self, character, n):
        """(English text, number of the voice) of a line of the table above"""
        row = PER * character + n if n < PER else n
        speaker, text = self.lines[row]
        if not text or speaker != character:
            raise ValueError('line %d is not one of character %d' % (row, character))
        return text, row

    def voice(self, n):
        """a KOVS clip"""
        path = os.path.join(self.folder, 'LINKFILE_003.BIN')
        with open(path, 'rb') as f:
            if self.voices is None:              # there is no index, so all have to be counted: a short head of each
                rows, found = wo3u.index(self.folder, '003'), []
                for start, size, _, packed in rows[FIRST:LAST + 1]:
                    if packed:
                        raise ValueError('the voices are packed')
                    found += clips(f, start, size)
                if len(found) != VOICES:
                    raise ValueError('%d voices, expected %d' % (len(found), VOICES))
                self.voices = found
            at, size = self.voices[n]
            if size <= EMPTY:
                raise ValueError('voice %d is empty' % n)
            f.seek(at)
            clip = f.read(size)
        return clip[:8] + bytes(24) + clip[32:]  # the rest of the head is not needed, and not the same in every clip


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) == 3 and a[0] == 'list':
        for i, (speaker, text) in enumerate(Game(a[1]).lines):
            if speaker == int(a[2]) and text:
                print('%d: %s' % (i, text.replace('\n', ' ')))
        return 0
    if len(a) == 2 and a[0] == 'check':
        game = Game(a[1])
        for name, c in CHARACTERS.items():
            for n in (*c.lines.values(), c.victory, c.defeat):
                game.voice(game.line(c.number, n)[1])
            print('%s: %d of 51 lines and both result screens are there' % (name, len(c.lines)))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
