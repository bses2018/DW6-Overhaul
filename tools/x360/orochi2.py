"""Read-only reader for the voices and texts of Warriors Orochi 2 (Xbox 360, USA): spoken lines, battle shouts, English.

  python -I tools/x360/orochi2.py list <disc image or extracted folder> <officer number>

The first argument is the disc image (.iso) or a folder with its files. Formats: docs/re/guest_voices.md. All of it is
big-endian, but for the bank of shouts. default.xex is not needed and not opened.
Never commit what this tool prints: it is game text.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import extract_movies  # noqa: E402

SECTOR = 2048
FILES = ('LINKDATA_ANS.IDX', 'LINK_VODAT.BDX', 'LINKDATA_ENS.IDX', 'LINKDATA_ENS.LNK', 'LINK_SEBANK.HDX',
         'LINK_SEBANK.BDX')
VOICES, TEXTS, BANKS = 10504, 277, 217           # what the USA disc holds
GENERAL, SCENARIO, SCENARIOS = 17, 103, 68       # LINKDATA_ENS: the officers' lines; the text of scenarios S000-S067
OFFICERS, LINES = 105, 71
FIRST_VOICE = 1643                               # voice number = number behind the @ of a line + this
SHOUTS = 8                                       # bank of shouts = officer number + this
XMA = 0x165
DIALOGUE = 38                                    # event action: officer, line
SHORTEST = 1.0                                   # seconds: the lines nobody speaks are clips of 0.62 s


class Disc:
    def __init__(self, path):
        """Raises ValueError when this is not the disc."""
        self.files, self.image = {}, None
        if os.path.isdir(path):
            for folder in (path, os.path.join(path, 'data')):
                for name in FILES:
                    p = os.path.join(folder, name)
                    if os.path.isfile(p):
                        self.files[name] = (p, 0, os.path.getsize(p))
        else:
            with open(path, 'rb') as f:
                try:
                    base = extract_movies.find_partition(f)
                except SystemExit as e:
                    raise ValueError(str(e))
                for name, (sector, size) in extract_movies.list_files(f, base).items():
                    folder, _, name = name.upper().rpartition('/')
                    if folder == '/DATA' and name in FILES:
                        self.files[name] = (path, base + sector * SECTOR, size)
        if len(self.files) != len(FILES):
            raise ValueError('not the disc of Warriors Orochi 2: no ' + ', '.join(sorted(set(FILES) - set(self.files))))
        voices, texts = self.read('LINKDATA_ANS.IDX'), self.read('LINKDATA_ENS.IDX')
        count = struct.unpack_from('>I', voices)[0], struct.unpack_from('>I', texts, 4)[0]
        if count != (VOICES, TEXTS):
            raise ValueError('not the USA disc of Warriors Orochi 2: %d voices and %d texts, expected %d and %d' % (
                *count, VOICES, TEXTS))
        self.voices = [struct.unpack_from('>5I', voices, 8 + 20 * i) for i in range(VOICES)]
        self.texts = [struct.unpack_from('>3I', texts, 16 + 16 * i) for i in range(TEXTS)]
        self._officers, self._scenarios, self._banks = None, {}, None

    def read(self, name, offset=0, size=None):
        path, start, length = self.files[name]
        size = length - offset if size is None else size
        if not 0 <= offset <= offset + size <= length:
            raise ValueError('%s: %d bytes at 0x%X lie outside the file' % (name, size, offset))
        with open(path, 'rb') as f:
            f.seek(start + offset)
            data = f.read(size)
        if len(data) != size:
            raise ValueError('%s ends early' % name)
        return data

    def entry(self, n):
        sector, _, size = self.texts[n]
        return self.read('LINKDATA_ENS.LNK', sector * SECTOR, size)

    def general(self, officer, line):
        """(text, voice number) of one of an officer's 71 lines, or None"""
        if self._officers is None:
            d = self.entry(GENERAL)
            at, size = struct.unpack_from('>2I', d, 20)
            self._officers = d[at:at + size]
        b = self._officers
        at, size = struct.unpack_from('>2I', b, 8 * officer)
        return split(strings(b[at:at + size], '>')[line])

    def scenario(self, number):
        """[(officers who say it, text, voice number) or None] of a scenario"""
        if not 0 <= number < SCENARIOS:
            raise ValueError('the disc has no scenario %d' % number)
        if number not in self._scenarios:
            self._scenarios[number] = dialogue(self.entry(SCENARIO + number), '>')
        return self._scenarios[number]

    def voice(self, number):
        """a RIFF file with XMA1"""
        _, sector, _, size, _ = self.voices[number]
        data = self.read('LINK_VODAT.BDX', sector * SECTOR, size)
        if data[:4] != b'RIFF' or data[20:22] != b'\x65\x01':
            raise ValueError('voice %d is no XMA clip' % number)
        return data

    def shouts(self, officer):
        """[(rate, RIFF file with XMA1)] of an officer's bank"""
        if self._banks is None:
            self._banks = banks(self.read('LINK_SEBANK.HDX'), self.files['LINK_SEBANK.BDX'][2])
        start, records = self._banks[SHOUTS + officer]
        return [(rate, riff(self.read('LINK_SEBANK.BDX', start + at, size), rate)) for at, rate, size in records]


def strings(block, end):
    n = struct.unpack_from(end + 'I', block)[0]
    return [block[at:block.index(b'\0', at)] for at in struct.unpack_from('%s%dI' % (end, n), block, 4)]


def split(line):
    """b'NN<text>@number' -> (text, voice number on this disc) or None"""
    text, tag, number = line.rpartition(b'@')
    if not tag or not number.isdigit():
        return None
    return text[2:].decode('cp932', 'replace'), FIRST_VOICE + int(number)


def speakers(events, end):
    """{line: set of officer numbers}: the event actions 38. Event: 6 bytes, conditions of 18, actions of 16 bytes."""
    n = struct.unpack_from(end + 'I', events, 8)[0]
    at = [*struct.unpack_from('%s%dI' % (end, n), events, 12), len(events)]
    out = {}
    for a, z in zip(at, at[1:]):
        first = a + 6 + 18 * events[a + 4]
        last = first + 16 * events[a + 5]
        if last > z:
            raise ValueError('an event is longer than its place')
        for r in range(first, last, 16):
            what, officer, line = struct.unpack_from(end + '3h', events, r)
            if what == DIALOGUE:
                out.setdefault(line, set()).add(officer)
    return out


def dialogue(entry, end, split=split):
    head = struct.unpack_from(end + '6I', entry)
    who = speakers(entry[head[2]:head[3]], end)
    out = []
    for i, s in enumerate(strings(entry[head[4]:], end)):
        t = split(s)
        out.append(t and (who.get(i, set()), *t))
    return out


def banks(head, total):
    """[(start in the .BDX, [(offset, rate, size)])] of the banks of LINK_SEBANK.HDX"""
    out, start = [], 0
    for p in range(0, len(head), SECTOR):
        if head[p:p + 8] != b'SDsdVers':
            continue
        s = p + struct.unpack_from('<I', head, p + 0x28)[0]
        if head[s:s + 8] != b'SDsdSmpl':
            raise ValueError('bank %d has no list of samples' % len(out))
        rows = [struct.unpack_from('<18I', head, s + 16 + 72 * i) for i in range(struct.unpack_from('<I', head, s + 12)[0])]
        out.append((start, [(r[0], r[13], r[17]) for r in rows]))
        start += max(r[0] + r[17] for r in rows) + SECTOR - 1 & -SECTOR
    if len(out) != BANKS or start != total:
        raise ValueError('%d banks with %d bytes, expected %d with %d' % (len(out), start, BANKS, total))
    return out


def riff(raw, rate):
    """XMA1 packets of one mono stream as a file ffmpeg reads"""
    form = struct.pack('<5H2B4I2BH', XMA, 16, 0x10D6, 0, 1, 0, 2, rate * 2, rate, 0, 0, 0, 1, 1)
    return b'RIFF' + struct.pack('<I', 28 + len(form) + len(raw)) + b'WAVEfmt ' + struct.pack('<I', len(form)) + form + \
        b'data' + struct.pack('<I', len(raw)) + raw


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) != 3 or a[0] != 'list':
        print(__doc__)
        return 2
    disc, officer = Disc(a[1]), int(a[2])
    for i in range(LINES):
        t = disc.general(officer, i)
        if t:
            print('general %d: %s' % (i, t[0]))
    for s in range(SCENARIOS):
        for i, t in enumerate(disc.scenario(s)):
            if t and officer in t[0]:
                print('scenario %d, %d: %s' % (s, i, t[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
