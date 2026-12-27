"""Read-only reader for the voices and texts of Warriors Orochi Z (PC, 2009): spoken lines and battle shouts, Japanese.

  python -I tools/woz/woz_voices.py list <game folder> <officer number>

Formats: docs/re/guest_voices.md. The numbers of officers, lines and scenarios are those of Warriors Orochi 2 for the
Xbox 360 (tools/x360/orochi2.py). Never commit what this tool prints: it is game text.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'x360')]
import orochi2  # noqa: E402
import woz  # noqa: E402

BANK_INDEX, BANK_DATA, VOICE_INDEX, SYSTEM, SCENARIO = 4056, 4057, 4058, 4084, 4251
VOICES, BANKS = 22665, 244
GENERAL = 0x428, 107                             # entry 4084: where the officers' lines are, officers
LINES, SCENARIOS = 71, 68                        # scenarios: S000-S067, those which the Xbox 360 disc has too
FIRST_VOICE = 12407                              # voice number = number behind the @ of a line + this
SHOUTS = 9                                       # bank of shouts = officer number + this
IMA = 0x11


def split(line):
    text, tag, number = line.rpartition(b'@')
    if not tag or not number.isdigit():
        return None
    return text[2:].decode('cp932', 'replace'), FIRST_VOICE + int(number)


class Game:
    def __init__(self, folder):
        """Raises ValueError or OSError when this is not the game."""
        self.folder, self.rows = folder, {n: woz.entries(folder, n) for n in (1, 2)}
        self.voice_file = os.path.join(folder, 'data', 'Sound', 'Voice', 'Voice.bin')
        d = self.entry(VOICE_INDEX)
        if struct.unpack_from('>I', d)[0] != VOICES or len(d) != 8 + 8 * VOICES:
            raise ValueError('unexpected index of voices')
        self.voices = [struct.unpack_from('>2I', d, 8 + 8 * i) for i in range(VOICES)]
        if os.path.getsize(self.voice_file) < max(a + n for a, n in self.voices):
            raise ValueError('%s is too short' % self.voice_file)
        self._officers, self._scenarios = None, {}

    def entry(self, n):
        first = len(self.rows[1])
        return woz.read_entry(self.folder, n if n < first else n - first, 1 if n < first else 2)

    def general(self, officer, line):
        """(text, voice number) of one of an officer's 71 lines, or None"""
        if self._officers is None:
            d = self.entry(SYSTEM)[GENERAL[0]:]
            if struct.unpack_from('<I', d)[0] != 8 * GENERAL[1]:
                raise ValueError('unexpected table of lines')
            self._officers = d
        at, size = struct.unpack_from('<2I', self._officers, 8 * officer)
        return split(orochi2.strings(self._officers[at:at + size], '<')[line])

    def scenario(self, number):
        """[(officers who say it, text, voice number) or None] of a scenario"""
        if not 0 <= number < SCENARIOS:
            raise ValueError('no scenario %d' % number)
        if number not in self._scenarios:
            self._scenarios[number] = orochi2.dialogue(self.entry(SCENARIO + number), '<', split)
        return self._scenarios[number]

    def voice(self, number):
        """a KOVS clip, as in Dynasty Warriors 6"""
        at, size = self.voices[number]
        with open(self.voice_file, 'rb') as f:
            f.seek(at)
            data = f.read(size)
        if data[:4] != b'KOVS':
            raise ValueError('voice %d is no KOVS clip' % number)
        return data

    def shouts(self, officer):
        """[(rate, WAV file with IMA ADPCM, samples)] of an officer's bank"""
        index = self.entry(BANK_INDEX)
        if struct.unpack_from('>I', index)[0] != BANKS:
            raise ValueError('unexpected index of banks')
        start, _, packed = self.rows[1][BANK_DATA]
        if packed:
            raise ValueError('the banks are packed')
        pair = []
        with open(os.path.join(self.folder, 'LINKDATA1.BIN'), 'rb') as f:
            for i in (0, 1):
                at, size = struct.unpack_from('>2I', index, 8 + 8 * (2 * (SHOUTS + officer) + i))
                f.seek(start + at)
                pair.append(f.read(size))
        return bank(*pair)


def bank(head, data):
    if head[:8] != b'_HBW0000' or data[:8] != b'_DBW0000':
        raise ValueError('not a bank of shouts')
    out = []
    for at in struct.unpack_from('<%dI' % struct.unpack_from('<H', head, 0x0E)[0], head, 0x14):
        if not at:
            out.append(None)
            continue
        at += 0x0C
        rate, _, block, per = struct.unpack_from('<4H', head, at + 4)
        samples, off, size = struct.unpack_from('<3I', head, at + 16)
        raw = data[12 + off:12 + off + size]
        if (block, per) != (512, 1017) or len(raw) != size or not 0 < samples <= size // block * per:
            raise ValueError('unexpected shout')
        form = struct.pack('<2H2I4H', IMA, 1, rate, rate * block // per, block, 4, 2, per)
        body = b'WAVEfmt ' + struct.pack('<I', len(form)) + form + b'fact' + struct.pack('<2I', 4, samples) + \
            b'data' + struct.pack('<I', len(raw)) + raw
        out.append((rate, b'RIFF' + struct.pack('<I', len(body)) + body, samples))
    return out


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) != 3 or a[0] != 'list':
        print(__doc__)
        return 2
    game, officer = Game(a[1]), int(a[2])
    for i in range(LINES):
        t = game.general(officer, i)
        if t:
            print('general %d: %s' % (i, t[0]))
    for s in range(SCENARIOS):
        for i, t in enumerate(game.scenario(s)):
            if t and officer in t[0]:
                print('scenario %d, %d: %s' % (s, i, t[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
