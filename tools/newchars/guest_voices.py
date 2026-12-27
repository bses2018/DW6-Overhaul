"""The own voices of the added officers, from the player's own games: guests/<name>/voice.bin and voice_jp.bin.

  python -I tools/newchars/guest_voices.py <name> <extracted/pc> <ffmpeg.exe> <out mods folder> [options]

  --orochi2 <disc image or folder>  Warriors Orochi 2 (Xbox 360, USA): English voices and the English text
  --woz <folder>                    Warriors Orochi Z (PC): Japanese voices
  --wo3u <folder>                   Warriors Orochi 3 Ultimate (Steam): Japanese voices with the English text of each
                                    line, for the officers of tools/wo3u/spoken_lines.py; Orochi X has his own there
  --dw8 <folder>                    Dynasty Warriors 8 Xtreme Legends (Steam): English voices, and Japanese ones when
                                    its voice pack is installed
  --language english|japanese|both  what to write (both)
  --unsubtitled voice|silent        a Japanese line whose English text is missing, see below (voice)
  --wavs <folder>                   the same sounds to listen to, with a list of the lines

Orochi and the others of his game take --orochi2, --wo3u and --woz; Jiang Wei, Da Qiao and Cai Wenji take --dw8.
Japanese: --wo3u comes first and is enough. --woz adds the few occasions which that game has no line for, and is all
there is when --wo3u is missing.

voice.bin is the English voice and voice_jp.bin the Japanese one; the game takes the one of its voice language, and
the other when that is not there. The format is that of tools/ps3/menghuo_voice.py. No voice is ever needed: what the
player's games do not give is left out, and the last line per language says what was written and what is missing.

A spoken line is used where it fits one of the 51 occasions of Dynasty Warriors 6, with its own words as the subtitle.
Occasions without such a line keep the text of the officer who stands in, without a voice.
Subtitles are English in both languages, as in the game. Warriors Orochi 3 has its own English text for each line.
Warriors Orochi Z has none, so without the English disc its lines get the stand-in's text for the same occasion
("voice"), or are left out ("silent").

The table below holds numbers of lines, never their text. Formats and what is proven: docs/re/guest_voices.md.
"""
import argparse
import array
import collections
import concurrent.futures as cf
import math
import os
import re
import struct
import sys
import unicodedata
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'ps3', 'audio', 'x360', 'woz')]
import guest_voice as gv  # noqa: E402
import dw8_voices  # noqa: E402
import menghuo_voice  # noqa: E402
import orochi2  # noqa: E402
import se_port  # noqa: E402
import spoken_lines  # noqa: E402
import voice_port  # noqa: E402
import wo3u  # noqa: E402
import woz_voices  # noqa: E402

SPOKEN = spoken_lines.CHARACTERS                 # who has lines in Warriors Orochi 3 Ultimate
LANGUAGES = {'english': 'voice.bin', 'japanese': 'voice_jp.bin'}
CLIP_LIMIT = 0x4EF84                             # what the game reads a spoken line into
SHORTEST = orochi2.SHORTEST
JOBS = 2

# The spoken lines of an officer in Dynasty Warriors 6: 30 in battle, two sets of 7 to a friend, 7 in a duel.
OCCASIONS = (
    'an officer is defeated', 'a base is taken', 'the tide turns for us', 'the enemy is fierce',
    'the enemy is tougher than expected', 'near defeat', 'a true warrior', 'leaving the battle', 'death', 'charge',
    'hold this place', 'I will fight that officer', 'defend the base', 'all attack the main camp',
    'all defend the main camp', 'it is a trap', 'an ambush does not scare me', 'where did they come from',
    'enemy reinforcements', 'cut off from the others', 'an enemy came alone', 'wait for the others',
    'attack the base', 'forward', 'help the others', 'defend this area', 'back to the base', 'do not let them escape',
    'surprise attack', 'come back',
    'friend - praise', 'friend - thanks for the help', 'friend - I am here now', 'friend - leave them to me',
    'friend - well matched', 'friend - keep it up', 'friend - come with me',
    'friend - praise 2', 'friend - thanks for the help 2', 'friend - I am here now 2', 'friend - leave them to me 2',
    'friend - well matched 2', 'friend - keep it up 2', 'friend - come with me 2',
    'duel - you face me', 'duel - alone', 'duel - that is far enough', 'duel - halt', 'duel - I will not lose',
    'duel - fleeing', 'duel - slain')

# The 15 shouts <- places of a bank of Warriors Orochi. Told by their lengths over 96 officers, not proven
# (docs/re/guest_voices.md): 0-3 blows, 4-6 Musou, 7-9 hurt, 10 death, 11-16 the rest.
OROCHI_SHOUTS = (0, 1, 2, 3, 7, 8, 9, 10, 4, 5, 6, 11, 12, 13, 14)

# Dynasty Warriors 8, by the names in its gallery: 0-3 blows, 4-6 hurt, 7 K.O., 8 and 10 Musou, 11 EX, 13 True Rage,
# 14 Storm Rush, 15 Switch Counter, 17 Action. (9 Aerial Musou, 12 Rage and 16 Somersault are not used.)
DW8_SHOUTS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 13, 11, 17, 14, 15)
DW8_SPARE = {8: (10, 9), 10: (8, 9), 11: (12,), 17: (18, 12)}    # some officers lack one of these

# number: in the game named by `source`, a key of SOURCES. guest: row of slot42_guests.h, None: not in the game yet, only
# sounds to listen to are made. stand_in: whose text fills the gaps, words: what to replace in it. lines: {occasion:
# line}, victory and defeat: the result screens. Lines of Warriors Orochi: (officer, 0-70) for the general lines and 's',
# scenario, number for one of a scenario; both games number them alike. Lines of Dynasty Warriors 8: 'd', block, number.
Character = collections.namedtuple('Character', 'name source number guest stand_in words lines victory defeat shouts',
                                   defaults=(OROCHI_SHOUTS,))


def S(scenario, line):
    return 's', scenario, line


def D(block, number):
    return 'd', block, number


# The same lines for every officer of Dynasty Warriors 8: the game has a line of each for the same occasions.
DW8_LINES = {
    0: D('battle', 0), 1: D('battle', 9), 2: D('base', 11), 3: D('base', 15), 5: D('battle', 2), 6: D('battle', 1),
    7: D('battle', 7), 8: D('battle', 8), 9: D('battle', 10), 10: D('battle', 11), 11: D('battle', 13),
    15: D('battle', 5), 16: D('battle', 6), 22: D('battle', 15), 23: D('battle', 12), 24: D('battle', 14),
    25: D('base', 1),
    30: D('friend', 1), 31: D('friend', 2), 32: D('base', 3), 33: D('base', 13), 35: D('friend', 0), 36: D('base', 6),
    37: D('friend', 4), 38: D('friend', 5), 39: D('base', 2), 42: D('friend', 3), 43: D('base', 7),
    44: D('duel', 0), 45: D('duel', 1), 46: D('base', 10), 47: D('base', 12), 48: D('base', 14), 49: D('duel', 2),
    50: D('duel', 3),
}


def dw8_officer(name, number, guest, stand_in, words):
    return Character(name, 'dw8', number, guest, stand_in, words, DW8_LINES, D('battle', 3), D('battle', 4), DW8_SHOUTS)


def general(officer, lines):
    """The general lines of Warriors Orochi stand for the same thing with every officer."""
    same = {0: 0, 5: 7, 6: 1, 8: 15, 9: 70, 30: 2, 31: 8, 35: 5, 37: 3, 38: 9, 41: 4, 42: 6, 44: 10, 49: 13}
    return {**{i: (officer, n) for i, n in same.items()}, **lines}


# Orochi and Orochi X are one speaker in the source games: his row is below, with voice numbers of its own.
CHARACTERS = {
    'orochi': Character('Orochi', 'orochi', 77, 1, 16, {b'Lu Bu': b'Orochi', b'Red Hare': b'the serpent'}, {
        0: (77, 0), 1: S(32, 12), 2: S(39, 65), 3: S(32, 75), 4: (77, 13), 5: (77, 7), 6: (77, 1), 7: S(32, 76),
        8: (77, 15), 9: (77, 70), 10: S(7, 37), 11: S(32, 61), 13: S(32, 0), 15: S(33, 7), 16: S(32, 30),
        18: S(47, 22), 20: S(32, 42), 22: S(33, 0), 23: S(36, 0), 27: S(33, 54),
        30: (77, 2), 31: (77, 8), 34: (77, 4), 35: (77, 23), 37: (77, 6), 38: (77, 9), 41: (77, 5), 42: (77, 35),
        44: (77, 10), 45: S(47, 21), 46: S(37, 38), 47: S(39, 41), 48: S(39, 53), 50: S(36, 72),
        36: S(35, 35),
    }, S(12, 71), S(47, 38)),
    'jiangwei': dw8_officer('Jiang Wei', 44, 2, 10, {}),
    'daqiao': dw8_officer('Da Qiao', 43, 3, 39, {b'Zhou Yu': b'Sun Ce'}),
    'caiwenji': dw8_officer('Cai Wenji', 42, None, 39, {}),
    'daji': Character('Da Ji', 'orochi', 78, 5, 38, {}, general(78, {
        1: S(38, 33), 2: S(0, 6), 3: S(23, 19), 4: S(5, 15), 11: S(5, 57), 12: S(13, 21), 13: S(5, 45),
        15: S(38, 13), 16: S(32, 31), 18: S(5, 12), 22: S(6, 14), 23: S(7, 39), 27: S(38, 41),
        47: S(31, 21), 48: S(25, 64), 50: S(5, 77),
        7: S(25, 21), 14: S(61, 0), 17: S(51, 16), 20: S(32, 43), 26: S(5, 26), 28: S(5, 30), 33: S(5, 18), 39: S(0, 2),
        40: S(5, 9), 45: S(6, 38), 46: S(38, 75)}), S(0, 5), S(23, 16)),
    'wukong': Character('Sun Wukong', 'orochi', 80, 7, 5, {}, general(80, {
        2: S(3, 9), 3: S(28, 30), 4: S(6, 22), 11: S(4, 33), 18: S(3, 7), 20: S(8, 20), 22: S(28, 1),
        23: S(8, 22), 28: S(12, 26), 45: S(22, 28), 47: S(50, 11), 48: S(29, 27),
        50: (80, 15), 1: (80, 50), 7: S(8, 40), 12: S(63, 30), 13: S(12, 45), 14: S(63, 28), 16: S(28, 31), 17: S(26, 17),
        27: S(26, 3), 32: S(14, 38), 34: (80, 47), 46: S(3, 50)}), S(28, 0), S(4, 57)),
    'fuxi': Character('Fu Xi', 'orochi', 81, None, 0, {}, general(81, {
        3: S(24, 37), 4: S(39, 79), 7: S(39, 80), 11: S(39, 36), 15: S(26, 24), 17: S(31, 22), 32: S(26, 61),
        45: S(32, 52), 46: S(39, 52), 48: S(30, 34)}), S(34, 48), S(39, 75)),
    'nuwa': Character('Nuwa', 'orochi', 82, None, 16, {}, general(82, {
        4: S(39, 81), 5: S(39, 76), 7: (82, 7), 45: S(39, 66), 46: S(34, 43), 47: S(39, 67), 48: S(39, 37)}),
        S(36, 46), S(39, 82)),
    'kiyomori': Character('Kiyomori', 'orochi', 84, 6, 35, {}, general(84, {
        2: S(14, 2), 3: S(12, 23), 10: S(6, 29), 11: S(12, 42), 13: S(29, 8), 15: S(29, 14),
        16: S(14, 49), 18: S(44, 13), 20: S(12, 17), 22: S(29, 0), 23: S(29, 17), 26: S(29, 4), 33: S(6, 30),
        45: S(14, 3), 46: S(29, 42), 47: S(22, 61), 48: S(22, 69), 50: S(22, 51),
        1: S(12, 3), 4: S(12, 31), 7: S(29, 69), 21: S(12, 24), 27: S(44, 51), 28: S(29, 7), 34: S(50, 46), 36: (84, 52)}),
        S(19, 29), S(29, 68)),
    'tadakatsu': Character('Tadakatsu', 'orochi', 65, 8, 10, {}, general(65, {
        2: S(58, 27), 3: (65, 47), 4: S(43, 45), 7: S(43, 53), 10: (65, 46), 11: S(47, 28), 13: S(2, 43), 16: S(58, 26),
        20: S(47, 30), 32: S(58, 13), 34: (65, 32), 36: (65, 33), 38: S(4, 50), 39: S(2, 38), 45: S(40, 21),
        46: S(58, 23), 47: S(47, 32), 48: S(58, 25), 50: (65, 51), 1: (65, 50)}), S(58, 35), (65, 9)),
    'keiji': Character('Keiji', 'orochi', 49, 9, 12, {}, general(49, {
        1: (49, 50), 2: S(15, 8), 3: (49, 46), 4: S(39, 57), 7: S(13, 42), 11: S(15, 9), 16: S(13, 33), 18: S(32, 45),
        20: S(1, 40), 22: S(58, 12), 23: S(23, 22), 28: S(13, 37), 32: (49, 33), 33: S(44, 25), 34: (49, 30), 36: S(27, 65),
        45: S(35, 39), 46: S(23, 26), 47: S(34, 25), 48: S(31, 14), 50: S(58, 22)}), (49, 53), (49, 51)),
    # Only Warriors Orochi Z has a voice: the English disc has other words at these places.
    'sanzang': Character('Sanzang', 'orochi z', 94, None, 16, {}, general(94, {31: (94, 9), 38: (94, 8), 27: S(53, 64)}),
                         (94, 56), (94, 53)),
}
CHARACTERS['orochix'] = CHARACTERS['orochi']._replace(name='Orochi X', guest=4)


class English:
    """Warriors Orochi 2 (Xbox 360)"""
    def __init__(self, path):
        self.disc = orochi2.Disc(path)

    def line(self, who, key):
        """(text, voice number) or None"""
        return find(self.disc, key)

    text = line

    def clip(self, number):
        return self.disc.voice(number)

    def shouts(self, who):
        return self.disc.shouts(who.number)


class Japanese:
    """Warriors Orochi Z (PC)"""
    def __init__(self, path):
        self.game = woz_voices.Game(path)

    def line(self, who, key):
        return find(self.game, key)

    def clip(self, number):
        return voice_port.kovs_unwrap(self.game.voice(number))

    def shouts(self, who):
        return self.game.shouts(who.number)


class Orochi3:
    """Warriors Orochi 3 Ultimate (Steam), and for the occasions it has no line for `rest`, Warriors Orochi Z or None, with the
    text from `words`, Warriors Orochi 2 or None. Voices are ('3', number) and ('z', number): the two are not equally loud."""
    def __init__(self, path, who, rest=None, words=None):
        self.game, self.rest, self.words = spoken_lines.Game(path), rest, words
        self.takes = gv.bank(wo3u.read_entry(path, '000', gv.VOICES + who.number))
        for n in (*who.lines.values(), who.victory, who.defeat):
            self.game.line(who.number, n)
        self.game.voice(self.game.line(who.number, who.victory)[1])

    def plan(self, who, there):
        """`who` with the lines of this source, given his row for the other games"""
        lines = {i: ('3', there.number, n) for i, n in there.lines.items()}
        if self.rest:
            lines = {**who.lines, **lines}
        return who._replace(lines=lines, victory=('3', there.number, there.victory), defeat=('3', there.number, there.defeat),
                            shouts=tuple(range(15)))

    def line(self, who, key):
        if key[0] == '3':
            text, n = self.game.line(*key[1:])
            return text, ('3', n)
        line = self.rest.line(who, key)
        return line and (line[0], ('z', line[1]))

    def text(self, who, key):
        return self.line(who, key) if key[0] == '3' else self.words and self.words.text(who, key)

    def clip(self, number):
        return voice_port.kovs_unwrap(self.game.voice(number[1])) if number[0] == '3' else self.rest.clip(number[1])

    def shouts(self, who):
        """in the order of the 15 places of this game, as tools/wo3u/guest_voice.py chose them for Orochi"""
        out = []
        for place, take in gv.CHARACTERS['orochi'].shouts.values():
            clip = self.takes.get((place, take)) or self.takes[place, 0]
            out.append((clip[0], gv.wav(clip)))
        return out


class Dw8English:
    """Dynasty Warriors 8 Xtreme Legends (Steam)"""
    japanese = False

    def __init__(self, path):
        self.game = dw8_voices.Game(path, self.japanese)

    def line(self, who, key):
        return self.game.line(who.number, *key[1:])

    text = line

    def clip(self, number):
        clip = self.game.voice(number)      # a few have more than the size in their head; the clip is the same
        return voice_port.kovs_unwrap(clip[:8] + bytes(24) + clip[32:])

    def shouts(self, who):
        return self.game.shouts(who.number)


class Dw8Japanese(Dw8English):
    japanese = True


def find(game, key):
    if key[0] != 's':
        return game.general(*key)
    t = game.scenario(key[1])[key[2]]
    return t and t[1:]


def subtitle(text):
    """The words as the game's own lines are written, in ASCII, or None."""
    text = unicodedata.normalize('NFKD', text.replace('\u2019', "'").replace('\u2026', '...'))
    text = re.sub(r'\s+', ' ', ''.join(c for c in text if not unicodedata.combining(c))).strip()
    return text.encode() if text and text.isascii() and text.isprintable() and '@' not in text else None


def texts(pc, who, spoken):
    """The 51 lines with their voice numbers: the stand-in's, but for `spoken`, {occasion: words}"""
    out = gv.lines(pc, who)
    for i, words in spoken.items():
        out[i] = words + b'@' + out[i].rpartition(b'@')[2]
        if len(out[i]) >= gv.MAX_LINE:
            raise ValueError('line %d is too long' % i)
    return out


def decode(ffmpeg, clip):
    return gv.run(ffmpeg, ['-ac', '1', '-ar', '48000'], clip)


def gain_for(levels, target):
    return 10 ** ((target - sum(levels) / len(levels)) / 20)


def game_of(number):
    return number[0] if isinstance(number, tuple) else ''


def there(shouts, place):
    for i in (place, *DW8_SPARE.get(place, ())):
        if i < len(shouts) and shouts[i]:
            return i
    raise ValueError('shout %d is not there' % place)


def build(who, pc, ffmpeg, source, words=None, unsubtitled='voice', wavs=None):
    """(voice.bin or None, number of spoken occasions, how many of them have the stand-in's text). `words`: where the
    subtitles come from, None: nowhere."""
    wanted, spoken, stand_in = {}, {}, []
    for i, key in sorted(who.lines.items()):
        line = source.line(who, key)
        if not line:
            raise ValueError('%s: no line %s' % (who.name, key))
        text = words and words.text(who, key)
        text = text and subtitle(text[0])
        if text is None:
            if unsubtitled == 'silent':
                continue
            stand_in.append(i)
        else:
            spoken[i] = text
        wanted[i] = line[1]
    results = [source.line(who, k)[1] for k in (who.victory, who.defeat)]
    with cf.ThreadPoolExecutor(JOBS) as pool:
        shouts = source.shouts(who)
        who = who._replace(shouts=[there(shouts, i) for i in who.shouts])
        used = sorted(set(who.shouts) if not wavs else {i for i, s in enumerate(shouts) if s})
        pcm = dict(zip(used, pool.map(lambda i: decode(ffmpeg, shouts[i][1]), used)))
        stock, _ = gv.stock_shouts(pc)
        up = gain_for([gv.level(pcm[i], 48000) for i in who.shouts], gv.middle(stock))
        ready = dict(zip(used, pool.map(lambda i: se_port.resample(ffmpeg, pcm[i], 48000, up)[0], used)))

        numbers = sorted({*wanted.values(), *results})
        clips = dict(zip(numbers, pool.map(lambda n: decode(ffmpeg, source.clip(n)), numbers)))
        short = [n for n in numbers if len(clips[n]) < SHORTEST * 48000]
        if short:
            raise ValueError('%s: voices %s are too short to be spoken lines' % (who.name, short))
        target = gv.middle(gv.stock_screens(pc, ffmpeg))
        levels = {}                     # one gain per game: the lines keep their loudness against each other
        for n, p in clips.items():
            levels.setdefault(game_of(n), []).append(gv.level(p, 48000))
        gains = {game: gain_for(v, target) for game, v in levels.items()}
        loud = dict(zip(numbers, pool.map(
            lambda n: array.array('h', se_port.resample(ffmpeg, clips[n], 48000, gains[game_of(n)])[0]), numbers)))
        ogg = dict(zip(numbers, pool.map(
            lambda n: voice_port.kovs_wrap(voice_port.ff_encode(ffmpeg, loud[n], 48000)), numbers)))
        lines = texts(pc, who._replace(guest=who.guest or 0), spoken)
        wait = {i: min(7, max(2, math.ceil(len(t) / 15))) for i, t in enumerate(lines) if i not in wanted}
        quiet = {n: gv.silence(ffmpeg, n) for n in sorted(set(wait.values()))}
    order = [ogg[wanted[i]] if i in wanted else quiet[wait[i]] for i in range(len(lines))] + [ogg[n] for n in results]
    if max(map(len, order)) >= CLIP_LIMIT:
        raise ValueError('%s: a line is too long for the game' % who.name)
    if wavs:
        listen(wavs, who, ready, {i: loud[n] for i, n in wanted.items()}, [loud[n] for n in results], lines, stand_in)
    if who.guest is None:
        return None, len(wanted), len(stand_in)
    pair = menghuo_voice.build_bank({i: (ready[k], se_port.RATE, 0) for i, k in enumerate(who.shouts)})
    return menghuo_voice.pack(pair, order, lines), len(wanted), len(stand_in)


def listen(folder, who, shouts, spoken, results, lines, stand_in):
    os.makedirs(folder, exist_ok=True)
    for k, data in shouts.items():
        use = [gv.USES[i] for i, n in enumerate(who.shouts) if n == k]
        name = 'shout %02d - %s.wav' % (k, 'used for ' + use[0].replace('_', ' ') if use else 'not used')
        voice_port.write_wav(os.path.join(folder, name), array.array('h', data), 48000)
    rows = []
    for i, p in sorted(spoken.items()):
        voice_port.write_wav(os.path.join(folder, 'line %02d - %s.wav' % (i, OCCASIONS[i])), p, 48000)
    for what, p in zip(('victory', 'defeat'), results):
        voice_port.write_wav(os.path.join(folder, 'result screen - %s.wav' % what), p, 48000)
    for i, t in enumerate(lines):
        note = '(no voice)' if i not in spoken else '(voice, text of the stand-in)' if i in stand_in else ''
        rows.append('%02d  %-36s %s %s' % (i, OCCASIONS[i], t.rpartition(b'@')[0].decode('cp1252', 'replace'), note))
    with open(os.path.join(folder, 'lines.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(rows) + '\n')


# per kind of character: {language: (reader, its option, the name of the game)}
SOURCES = {
    'orochi': {'english': (English, 'orochi2', 'Warriors Orochi 2 for the Xbox 360'),
               'japanese': (Japanese, 'woz', 'Warriors Orochi Z')},
    'orochi z': {'japanese': (Japanese, 'woz', 'Warriors Orochi Z')},
    'dw8': {'english': (Dw8English, 'dw8', 'Dynasty Warriors 8 Xtreme Legends'),
            'japanese': (Dw8Japanese, 'dw8', 'Dynasty Warriors 8 Xtreme Legends with its Japanese voice pack')}}


def convert(name, pc, ffmpeg, out, paths, languages=tuple(LANGUAGES), unsubtitled='voice', wavs=None):
    """Writes what the given games allow. paths: {option: path or None}. Returns {language: line for the player}; a game
    that is missing or cannot be read never raises."""
    who, opened, why = CHARACTERS[name], {}, {'english': 'there is none in any of the games'}
    for language, (kind, option, game) in SOURCES[who.source].items():
        if not paths.get(option):
            why[language] = '%s was not given' % game
            continue
        try:
            opened[language] = kind(paths[option])
        except (OSError, ValueError, IndexError, struct.error) as e:
            why[language] = '%s could not be used (%s)' % (game, e)
    best, failed = None, ''
    if name in SPOKEN and paths.get('wo3u'):
        try:
            best = Orochi3(paths['wo3u'], SPOKEN[name], opened.get('japanese'), opened.get('english'))
            opened['japanese'] = opened.get('japanese', best)
        except (OSError, ValueError, KeyError, IndexError, struct.error, zlib.error) as e:
            failed = 'Warriors Orochi 3 Ultimate could not be used (%s)' % e
            why['japanese'] = '%s and %s' % (failed, why.get('japanese', ''))
    said = {}
    for language in languages:
        if language not in opened:
            said[language] = '%s: no %s voice, %s.' % (who.name, language.capitalize(), why[language])
            continue
        source, now = opened[language], who
        words = source if hasattr(source, 'text') else opened.get('english')
        if language == 'japanese' and best:
            source = words = best
            now = best.plan(who, SPOKEN[name])
        blob, count, borrowed = build(now, pc, ffmpeg, source, words, unsubtitled,
                                      wavs and os.path.join(wavs, name, language))
        what = '%s voice %s' % (language.capitalize(), 'written' if blob else 'made only to listen to')
        if blob:
            path = os.path.join(out, 'guests', name, LANGUAGES[language])
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.part', 'wb') as f:
                f.write(blob)
            os.replace(path + '.part', path)
        own = '; ' + failed if failed and language == 'japanese' else ''
        if best and source is best:
            of_z = sum(k[0] != '3' for k in now.lines.values())
            own = ', from Warriors Orochi 3 Ultimate' + (' (%d of them from Warriors Orochi Z)' % of_z if of_z else '')
        said[language] = '%s: %s, 15 shouts and %d of 51 spoken lines%s%s.' % (
            who.name, what, count, own, '; %d of them with the stand-in\'s subtitle%s' % (
                borrowed, '' if 'english' in opened else ', as %s' % why['english']) if borrowed else '')
    if not opened:
        said['none'] = '%s: nothing written. The character works without a voice.' % who.name
    return said


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('name', choices=CHARACTERS)
    for n in ('pc', 'ffmpeg', 'out'):
        p.add_argument(n)
    for n in ('--orochi2', '--woz', '--wo3u', '--dw8', '--wavs'):
        p.add_argument(n)
    p.add_argument('--language', choices=(*LANGUAGES, 'both'), default='both')
    p.add_argument('--unsubtitled', choices=('voice', 'silent'), default='voice')
    o = p.parse_args(a)
    said = convert(o.name, o.pc, o.ffmpeg, o.out, {'orochi2': o.orochi2, 'woz': o.woz, 'wo3u': o.wo3u, 'dw8': o.dw8},
                   tuple(LANGUAGES) if o.language == 'both' else (o.language,), o.unsubtitled, o.wavs)
    print('\n'.join(said.values()))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
