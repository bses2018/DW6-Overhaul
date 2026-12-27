"""Offline test of tools/newchars/guest_voices.py and its two readers, with made-up data: no game is needed.

  python -I tests/guest_voices_test.py <ffmpeg.exe>
"""
import array
import math
import os
import struct
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools', d) for d in ('newchars', 'x360', 'woz', 'dw8')]
import dw8_voices  # noqa: E402
import guest_voices as tool  # noqa: E402
import orochi2  # noqa: E402
import woz_voices  # noqa: E402

FFMPEG = sys.argv[1]
fails = 0


def check(what, ok):
    global fails
    fails += not ok
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))


def raises(kind, f, *a):
    try:
        f(*a)
    except kind:
        return True
    return False


# ---- readers
def table(lines, end):
    at, out, body = 4 + 4 * len(lines), [], b''
    for s in lines:
        out.append(at + len(body))
        body += s + b'\0'
    return struct.pack('%sI%dI' % (end, len(lines)), len(lines), *out) + body


for end, split, first in (('>', orochi2.split, 1643), ('<', woz_voices.split, 12407)):
    text = table([b'00Come.@0007', b'', b'01\x97\x88\x82\xa2@0009'], end)
    event = struct.pack(end + '4x2B', 1, 2) + bytes(18) + struct.pack(end + '8h', 38, 77, 0, 0, 0, 0, 0, 0) + \
        struct.pack(end + '8h', 38, 78, 2, 0, 0, 0, 0, 0)
    events = struct.pack(end + '4I', 0, 0, 1, 16) + event
    entry = struct.pack(end + '6I', 0, 0, 24, 24 + len(events), 24 + len(events), 0) + events + text
    check('dialogue ' + end, orochi2.dialogue(entry, end, split) == [
        ({77}, 'Come.', first + 7), None, ({78}, '\u6765\u3044', first + 9)])
    bad = bytearray(events)
    bad[16 + 5] = 9
    check('too long an event is refused ' + end, raises(ValueError, orochi2.speakers, bytes(bad), end))

raw = bytes(1024)
head = b'_HBW0000' + struct.pack('<IHHI2I', 0, 0, 2, 0, 16, 0) + struct.pack('<I4H4I', 0, 48000, 0, 512, 1017, 0, 2000, 0, 1024)
shouts = woz_voices.bank(head, b'_DBW0000' + struct.pack('<I', len(raw) + 12) + raw)
check('bank of shouts', len(shouts) == 2 and shouts[0][0] == 48000 and shouts[0][2] == 2000 and shouts[1] is None)
check('a bank cut short is refused', raises(ValueError, woz_voices.bank, head, b'_DBW0000' + bytes(4) + raw[:900]))
record = bytes(44) + struct.pack('<H2B2H4I', 48000, 0x10, 1, 22, 32, 4, 64, 0, 44) + bytes(48)
head = b'_HBW0000' + bytes(4) + b'KWB2' + struct.pack('<2H', 0x3200, 2) + bytes(16) + struct.pack('<2I', 0, 32) + record
data = b'_DBW0000' + struct.pack('<I', 56) + bytes(44)
entry = struct.pack('<4I', 16, len(head), 16 + len(head), len(data)) + head + data
shouts = dw8_voices.shouts(entry)
check('bank of shouts of Dynasty Warriors 8', shouts[0] is None and shouts[1][0] == 48000 and shouts[1][2] == 64)
check('... cut short is refused', raises(ValueError, dw8_voices.shouts, entry[:-30]))


def lines_of(columns):
    words = struct.pack('<2s5HI4x', b'XL', 0x13, 0, columns, 2, 8, 20) + struct.pack('<iIiI', 7, 16, -1, 22) + b'Hello\0\0'
    raw = zlib.compress(words)
    return struct.pack('<4I', 0x10000, 1, len(words), len(raw) + 4).ljust(128, b'\0') + struct.pack('<I', len(raw)) + raw


check('lines of Dynasty Warriors 8', dw8_voices.texts(lines_of(2)) == [(7, 'Hello'), (-1, '')])
check('... another table is refused', raises(ValueError, dw8_voices.texts, lines_of(4)))
check('not a disc image', raises(ValueError, orochi2.Disc, os.path.abspath(__file__)))
check('a folder without the files', raises(ValueError, orochi2.Disc, HERE))


# ---- what is written
def tone(seconds, hz):
    pcm = array.array('h', (round(9000 * math.sin(6.2832 * hz * i / 48000)) for i in range(int(48000 * seconds))))
    form = struct.pack('<2H2I2H', 1, 1, 48000, 96000, 2, 16)
    body = b'WAVEfmt ' + struct.pack('<I', 16) + form + b'data' + struct.pack('<I', 2 * len(pcm)) + pcm.tobytes()
    return b'RIFF' + struct.pack('<I', len(body)) + body


CLIP, SHOUT = tone(1.5, 300), tone(0.3, 500)


class Source:
    words = 'Words \u2026 \u016b'
    short = False

    def __init__(self, path):
        if path == 'broken':
            raise ValueError('not the disc')

    def line(self, who, key):
        return self.words, 5

    text = line

    def clip(self, number):
        return SHOUT if self.short else CLIP

    def shouts(self, who):
        return [(48000, SHOUT)] * 17


class Japan(Source):
    words = '\u6765\u3044'
    text = property()                            # it has none: hasattr() says no


tool.SOURCES['orochi'] = {'english': (Source, 'e', 'the English disc'), 'japanese': (Japan, 'j', 'the Japanese game')}
tool.SOURCES['orochi z'] = {'japanese': (Japan, 'j', 'the Japanese game')}
tool.SOURCES['dw8'] = {'english': (Source, 'd', 'the other game'), 'japanese': (Source, 'd', 'its voice pack')}
tool.gv.stock_shouts = lambda pc: ([-14.0], 0)
tool.gv.stock_screens = lambda pc, ffmpeg: [-15.0]
tool.gv.lines = lambda pc, who: [b'Stand-in %d@%05d' % (i, 8000 + 53 * who.guest + i) for i in range(51)]
who = tool.CHARACTERS['orochi']
count = len(who.lines)


def read(path):
    with open(path, 'rb') as f:
        d = f.read()
    n = struct.unpack_from('<I', d, 32)[0]
    clips = [struct.unpack_from('<2I', d, 36 + 8 * i) for i in range(n)]
    at = struct.unpack_from('<51I', d, 36 + 8 * n)
    assert d[:8] == b'DW6VOICE' and n == 53 and all(d[a:a + 4] == b'KOVS' and a + s <= len(d) for a, s in clips)
    return [d[a:d.index(b'\0', a)] for a in at], [d[a:a + s] for a, s in clips]


def run(paths, name='orochi', **k):
    with tempfile.TemporaryDirectory() as out:
        said = tool.convert(name, '', FFMPEG, out, paths, **k)
        folder = os.path.join(out, 'guests', name)
        return said, {n: read(os.path.join(folder, n)) for n in (os.listdir(folder) if os.path.isdir(folder) else ())}


said, files = run({'e': 'e', 'j': 'j'})
check('both games: both files', sorted(files) == ['voice.bin', 'voice_jp.bin'] and len(said) == 2)
for name, (lines, clips) in files.items():
    spoken = [i for i in range(51) if lines[i].startswith(b'Words ... u@')]
    check(name + ': own words where there is a line, the stand-in\'s elsewhere',
          spoken == sorted(who.lines) and all(lines[i].startswith(b'Stand-in') for i in range(51) if i not in spoken))
    check(name + ': every line names its clip', all(s.endswith(b'@%05d' % (8053 + i)) for i, s in enumerate(lines)))
    talk = clips[spoken[0]]
    check(name + ': a line without a voice is quiet', all((c == talk) == (i in spoken or i > 50) for i, c in enumerate(clips)))
said, files = run({'e': 'e'})
check('English only', list(files) == ['voice.bin'] and 'the Japanese game was not given' in said['japanese'])
said, files = run({'j': 'j'})
check('Japanese only', list(files) == ['voice_jp.bin'] and 'no English voice' in said['english'] and
      '%d of them with the stand-in\'s subtitle' % count in said['japanese'])
lines, clips = files['voice_jp.bin']
check('... has the voices with the stand-in\'s text', all(s.startswith(b'Stand-in') for s in lines) and
      sum(c == clips[51] for c in clips) == count + 2)
said, files = run({'j': 'j'}, unsubtitled='silent')
check('... or no voice', sum(c == files['voice_jp.bin'][1][51] for c in files['voice_jp.bin'][1]) == 2)
said, files = run({'j': 'j', 'e': 'broken'}, languages=('english',))
check('a wrong disc does not stop the tool', not files and 'could not be used (not the disc)' in said['english'])
said, files = run({})
check('no game: nothing is written, and it says so', not files and 'works without a voice' in said['none'])
said, files = run({'d': 'd'}, 'daqiao')
lines, clips = files['voice_jp.bin']
check('Da Qiao: both files, subtitles in both', len(files) == 2 and
      [i for i in range(51) if lines[i].startswith(b'Words')] == sorted(tool.CHARACTERS['daqiao'].lines) and
      lines[7].endswith(b'@%05d' % (8000 + 53 * 3 + 7)))


class NoPack(dw8_voices.dw8.Game):               # Dynasty Warriors 8 as most players have it
    def __init__(self, folder):
        self.folder = folder


stock, dw8_voices.dw8.Game = dw8_voices.dw8.Game, NoPack
tool.SOURCES['dw8']['japanese'] = (tool.Dw8Japanese, 'd', 'its voice pack')
said, files = run({'d': 'no such folder'}, 'daqiao')
check('Da Qiao without the Japanese voice pack: English, and it says so', list(files) == ['voice.bin'] and
      'English voice written' in said['english'] and 'no Japanese voice' in said['japanese'] and
      'pack is not installed' in said['japanese'])
dw8_voices.dw8.Game = stock
said, files = run({'j': 'j', 'e': 'e'}, 'sanzang')
check('no English voice in any game, no place yet: said, nothing written', not files and
      'none in any' in said['english'] and 'only to listen to' in said['japanese'])


# ---- Warriors Orochi 3 Ultimate: comes first, the older game fills the gaps
class Three(tool.Orochi3):
    def __init__(self, path, who, rest=None, words=None):
        if path == 'broken':
            raise ValueError('another version')
        self.rest, self.words, self.game = rest, words, self

    def line(self, who, key):
        return ('Third', ('3', 7)) if key[0] == '3' else super().line(who, key)

    def clip(self, number):
        return LOUD if number[0] == '3' else self.rest.clip(number[1])

    def shouts(self, who):
        return [(48000, SHOUT)] * 15


LOUD, real, tool.Orochi3 = tone(1.5, 700), tool.Orochi3, Three
mine = tool.SPOKEN['tadakatsu'].lines
said, files = run({'wo3u': 'w'}, 'tadakatsu')
lines, clips = files['voice_jp.bin']
check('Warriors Orochi 3 alone: a Japanese voice with its own subtitles', list(files) == ['voice_jp.bin'] and
      [i for i in range(51) if lines[i].startswith(b'Third@')] == sorted(mine) and 'from Warriors Orochi 3 Ultimate' in said['japanese'])
check('... each line names its clip, victory and defeat are there', all(s.endswith(b'@%05d' % (8000 + 53 * 8 + i)) for i, s in enumerate(lines)) and
      all((c == clips[51]) == (i in mine or i > 50) for i, c in enumerate(clips)))
said, files = run({'wo3u': 'w', 'j': 'j', 'e': 'e'}, 'orochi')
lines, gaps = files['voice_jp.bin'][0], sorted(set(tool.CHARACTERS['orochi'].lines) - set(tool.SPOKEN['orochi'].lines))
check('all three games: the older one only fills the gaps, with its own words', gaps and
      [i for i in range(51) if lines[i].startswith(b'Words')] == gaps and
      sum(s.startswith(b'Third@') for s in lines) == len(tool.SPOKEN['orochi'].lines) and
      '(%d of them from Warriors Orochi Z)' % len(gaps) in said['japanese'])
check('... English is not touched', all(not s.startswith(b'Third') for s in files['voice.bin'][0]))
said, files = run({'wo3u': 'w', 'j': 'j'}, 'orochi')
check('without the English disc only the gaps have the stand-in\'s subtitle', '%d of them with the stand-in\'s subtitle' % len(gaps) in said['japanese'] and
      sum(s.startswith(b'Third@') for s in files['voice_jp.bin'][0]) == len(tool.SPOKEN['orochi'].lines))
said, files = run({'wo3u': 'broken', 'j': 'j'}, 'orochi')
check('another version of the game: the older one, and it says so', list(files) == ['voice_jp.bin'] and
      'could not be used (another version)' in said['japanese'])
said, files = run({'wo3u': 'broken'}, 'orochi')
check('... and without that one none', not files and 'could not be used (another version)' in said['japanese'] and 'none' in said)
tool.Orochi3 = real

spoken = tool.spoken_lines
text = 'It is \x1bC2X\x1bR!'.encode()
rows = struct.pack('<2s5HI4x', b'XL', 0x13, 0, 4, 2, 8, 20) + struct.pack('<2HI2HI', 9, 1, 16, 0xFFFF, 0, 16 + len(text) + 1) + text + b'\0\0'
check('lines of Warriors Orochi 3, without the colours of names', spoken.table(rows) == [(9, 'It is X!'), (0xFFFF, '')])
check('... another table is refused', raises(ValueError, spoken.table, rows[:6] + b'\x02' + rows[7:]))
with tempfile.TemporaryFile() as f:
    one, two = b'KOVS' + struct.pack('<I', 600) + bytes(624), b'KOVS' + struct.pack('<I', 8) + bytes(32)
    f.write(b'before' + one.ljust(1024, b'\0') + two)
    check('voices one after the other', spoken.clips(f, 6, 1024 + 40) == [(6, 632), (1030, 40)])
    check('... something else between them is refused', raises(ValueError, spoken.clips, f, 0, 1024))
Source.short = True
check('a line nobody speaks is refused', raises(ValueError, run, {'e': 'e'}))

# ---- the table
for name, c in tool.CHARACTERS.items():
    ok = all(0 <= i < 51 for i in c.lines) and len(c.shouts) == 15 and len(tool.OCCASIONS) == 51
    # his last words may be the same in a duel (50) as elsewhere (8)
    keys = [*(v for k, v in c.lines.items() if k != 50 or v != c.lines.get(8)), c.victory, c.defeat]
    check('%s: no line is used twice' % name, ok and len(set(keys)) == len(keys))
    check('%s: no line that nobody speaks' % name,
          all(k[0] in 'sd' if isinstance(k[0], str) else not 16 <= k[1] <= 20 for k in keys))
print('%d FAILED' % fails if fails else 'all checks passed')
sys.exit(fails != 0)
