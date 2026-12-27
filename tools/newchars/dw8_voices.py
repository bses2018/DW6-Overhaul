"""Read-only reader for the voices and texts of Dynasty Warriors 8 Xtreme Legends Complete Edition (Steam).

  python -I tools/newchars/dw8_voices.py list <game folder> <officer number>

English voices and text are in the game itself, the Japanese voices in its voice pack (files from D23150E of RES on).
Formats: docs/re/guest_voices.md. Officers are numbered as in tools/dw8/dw8.py.
Never commit what this tool prints: it is game text.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'dw8'), os.path.join(HERE, '..', 'wo3u')]
import dw8  # noqa: E402
import wo3u  # noqa: E402

TEXT, LINES = 3, 13310                           # archive entry with the spoken lines, one packed part per language
STREAMS, PACK_STREAMS, COUNT = 15666, 23150, 21  # the big files of voices; a line's number counts through all of them
VOICES = 23122
SHOUTS, PACK_SHOUTS, OFFICERS = 15187, 23179, 82
# Lines of an officer: first line of officer 0, lines per officer. Their order is that of the names in the game's
# gallery: enemy defeated, 1,000 K.O.s, critical, winning, losing, and so on.
BLOCKS = {'battle': (0, 16), 'friend': (1360, 24), 'duel': (3400, 28), 'base': (5780, 34)}
COEF = ((256, 0), (512, -256), (0, 0), (192, 64), (240, 0), (460, -208), (392, -232))


def texts(packed):
    """[(number of the voice or -1, text)]: table 'XL' of {i32 number, u32 offset of the text}"""
    d = wo3u.unpack(packed)
    columns, rows, width = struct.unpack_from('<3H', d, 6)
    first = struct.unpack_from('<I', d, 12)[0]
    if d[:2] != b'XL' or (columns, width) != (2, 8):
        raise ValueError('unexpected table of lines')
    out = []
    for i in range(rows):
        number, at = struct.unpack_from('<iI', d, first + 8 * i)
        out.append((number, d[first + at:d.index(b'\0', first + at)].decode('cp1252', 'replace')))
    return out


def shouts(entry):
    """[(rate, WAV file with MS ADPCM, samples) or None] by sound number; the first layer of each"""
    ho, hs, do, ds = struct.unpack_from('<4I', entry)
    head, data = entry[ho:ho + hs], entry[do:do + ds]
    if head[:8] != b'_HBW0000' or head[12:16] != b'KWB2' or data[:8] != b'_DBW0000':
        raise ValueError('not a bank of shouts')
    head, out = head[12:], []
    for at in struct.unpack_from('<%dI' % struct.unpack_from('<H', head, 6)[0], head, 24):
        if not at:
            out.append(None)
            continue
        rate, codec, channels, block, per, _, samples, off, size = struct.unpack_from('<H2B2H4I', head, at + 44)
        raw = data[12 + off:12 + off + size]
        if (codec, channels, block, per) != (0x10, 1, 22, 32) or len(raw) != size or not 0 < samples <= size // 22 * 32:
            raise ValueError('unexpected shout')
        form = struct.pack('<2H2I5H', 2, 1, rate, rate * 22 // 32, 22, 4, 32, 32, 7) + b''.join(
            struct.pack('<2h', *c) for c in COEF)
        body = b'WAVEfmt ' + struct.pack('<I', len(form)) + form + b'fact' + struct.pack('<2I', 4, samples) + \
            b'data' + struct.pack('<I', len(raw)) + raw
        out.append((rate, b'RIFF' + struct.pack('<I', len(body)) + body, samples))
    return out


class Game:
    """The text is English, the voices too, or with `japanese` those of the voice pack."""
    def __init__(self, folder, japanese=False):
        self.game, self.japanese = dw8.Game(folder), japanese
        self.streams, self.voices = [], []
        pack = [*range(PACK_STREAMS, PACK_STREAMS + COUNT), *range(PACK_SHOUTS, PACK_SHOUTS + OFFICERS)]
        if japanese and not all(os.path.isfile(self.game.loose(i)) for i in pack):
            raise ValueError('the Japanese voice pack is not installed')
        for i in range(COUNT):
            if japanese:
                path, start = self.game.loose(PACK_STREAMS + i), 0
            else:
                start, _, _, packed = self.game.table[STREAMS + i]
                if packed:
                    raise ValueError('the voices are packed')
                path = os.path.join(folder, 'LINKDATA%d.BIN' % sum(STREAMS + i >= s for s in self.game.starts))
            with open(path, 'rb') as f:
                f.seek(start)
                n = struct.unpack('<I', f.read(4))[0]
                if n > VOICES:
                    raise ValueError('unexpected file of voices')
                head = f.read(8 * n)
            self.streams.append((path, start))
            self.voices += [(i, *struct.unpack_from('<2I', head, 8 * k)) for k in range(n)]
        if len(self.voices) != VOICES:
            raise ValueError('%d voices, expected %d' % (len(self.voices), VOICES))
        self._lines = None

    def line(self, officer, block, number):
        """(text, voice number), or None"""
        if self._lines is None:
            d = self.game.entry(TEXT)
            at, size = struct.unpack_from('<2I', d, 4)
            self._lines = texts(d[at:at + size])
            if len(self._lines) != LINES:
                raise ValueError('%d lines, expected %d' % (len(self._lines), LINES))
        first, per = BLOCKS[block]
        if not 0 <= officer < OFFICERS or not 0 <= number < per:
            raise ValueError('no such line')
        voice, text = self._lines[first + per * officer + number]
        return (text, voice) if voice >= 0 and text else None

    def voice(self, number):
        """a KOVS clip"""
        stream, at, size = self.voices[number]
        path, start = self.streams[stream]
        with open(path, 'rb') as f:
            f.seek(start + at)
            data = f.read(size)
        if data[:4] != b'KOVS' or len(data) != size:
            raise ValueError('voice %d is no KOVS clip' % number)
        return data

    def shouts(self, officer):
        if not self.japanese:
            return shouts(self.game.entry(SHOUTS + officer))
        with open(self.game.loose(PACK_SHOUTS + officer), 'rb') as f:
            return shouts(f.read())


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) != 3 or a[0] != 'list':
        print(__doc__)
        return 2
    game, officer = Game(a[1]), int(a[2])
    for block, (_, per) in BLOCKS.items():
        for i in range(per):
            t = game.line(officer, block, i)
            if t:
                print('%s %d: %s' % (block, i, t[0]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
