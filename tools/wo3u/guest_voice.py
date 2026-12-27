"""The voice of an added officer, from the player's own Warriors Orochi 3 Ultimate: guests/<name>/voice.bin.

  python -I tools/wo3u/guest_voice.py <name> <Warriors Orochi 3 Ultimate folder> <extracted/pc> <ffmpeg.exe>
                                      <out mods folder> [wav folder]

Characters: see CHARACTERS (a row each). voice.bin has the format of tools/ps3/menghuo_voice.py: 15 battle shouts, 51
spoken lines with their text, and the voices of the victory and defeat screens. The shouts are the character's own
(Japanese, as in the PC game). He has no spoken lines that fit this game's occasions, so these are the text of his
stand-in from the player's message_e.bin, with silence for as long as it takes to read them.

Loudness: one gain for all of a character's shouts. It brings their level to the middle of the 41 stock officers,
measured in the player's sound/se. The two clips of the result screens are matched to the stock clips there.
With a wav folder, every take of the character is written there, as shout<place>_<take>.wav at the level of the game,
and the 17 chosen ones as game<place>_<use>.wav.

Shouts in Warriors Orochi 3 Ultimate: LINKFILE_000 entry 6189 + character number. {u32 offset, size} of a head and of
its data. Head "_HBW0000": u16 places at 0x12, u32 record per place from 0x24 (relative to 0x0C, 0 = empty). Record:
u8 takes at 3, u16 start and step of its takes at 0x2C. Take: u16 rate, u8 codec (0x10 = MS ADPCM), u8 channels, u16
block, u16 samples per block, u32 0, u32 samples, u32 offset (behind the 12 bytes "_DBW0000" + size), u32 bytes.
"""
import array
import collections
import concurrent.futures as cf
import math
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'ps3'), os.path.join(HERE, '..', 'audio')]
import menghuo_voice  # noqa: E402
import se_port  # noqa: E402
import voice_port  # noqa: E402
import wo3u  # noqa: E402

VOICES = 6189                                    # LINKFILE_000: + character number
OFFICERS = 41
FIRST_ID, CLIPS = 8000, 53                       # voice numbers of row n of slot42_guests.h: 8000 + 53 * n and up
SCREENS = 0xE5D                                  # + 2 * officer: the voices of the victory and defeat screens
BLOCKS = ((3, 30, 30), (4, 42, 14), (5, 42, 7))  # message_e.bin: block, lines per officer, lines used
MAX_LINE = 199                                   # the game copies a line with its tag into 200 bytes
JOBS = 2
COEF = ((256, 0), (512, -256), (0, 0), (192, 64), (240, 0), (460, -208), (392, -232))

# The 15 places of a voice bank in Dynasty Warriors 6.
USES = ('attack', 'attack2', 'strong', 'strongest', 'hurt_light', 'hurt_medium', 'hurt_heavy', 'death', 'musou',
        'true_musou', 'true_musou_blow', 'special_attack', 'called_1', 'called_2', 'clash_won_or_throw')
# Places 0-9 mean the same in Warriors Orochi 3 Ultimate. Its characters 105 and up have nothing at 10 and 11.
SAME = {i: (i, 0) for i in range(10)}

Character = collections.namedtuple('Character', 'number guest stand_in words shouts victory defeat')
CHARACTERS = {
    # number: his in Warriors Orochi 3 Ultimate. guest: his row in slot42_guests.h. stand_in: whose text he speaks.
    # words: what to replace in it. shouts: place here <- (place there, take).
    # 12 = the last blow of his Musou there, 14 = the start of his other Musou, 13, 15, 16 and 17: calls.
    'orochi': Character(109, 1, 16, {b'Lu Bu': b'Orochi', b'Red Hare': b'the serpent'},
                        {**SAME, 10: (12, 0), 11: (14, 0), 12: (13, 0), 13: (17, 0), 14: (2, 1)}, (15, 0), (16, 0)),
}


def run(ffmpeg, args, data):
    r = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', 'pipe:0', *args, '-f', 's16le', 'pipe:1'],
                       input=data, capture_output=True)
    if r.returncode or not r.stdout:
        raise RuntimeError('ffmpeg: ' + r.stderr.decode(errors='replace')[-300:])
    return array.array('h', r.stdout[:len(r.stdout) // 2 * 2])


def bank(entry):
    """{(place, take): (rate, samples, MS ADPCM bytes)}"""
    ho, hs, do, ds = struct.unpack_from('<4I', entry)
    head, data = entry[ho:ho + hs], entry[do:do + ds]
    if len(head) != hs or len(data) != ds or head[:8] != b'_HBW0000' or data[:8] != b'_DBW0000':
        raise ValueError('not a voice bank')
    out = {}
    for place, at in enumerate(struct.unpack_from('<%dI' % struct.unpack_from('<H', head, 0x12)[0], head, 0x24)):
        if not at:
            continue
        at += 0x0C
        start, step = struct.unpack_from('<2H', head, at + 0x2C)
        for take in range(head[at + 3]):
            rate, codec, channels, block, per, _, samples, off, size = struct.unpack_from(
                '<HBBHHIIII', head, at + start + take * step)
            raw = data[12 + off:12 + off + size]
            if (codec, channels, block, per) != (0x10, 1, 22, 32) or not 8000 <= rate <= 48000 or len(raw) != size or \
                    not 0 < samples <= size // block * per:
                raise ValueError('place %d take %d: unexpected clip' % (place, take))
            out[place, take] = rate, samples, raw
    return out


def wav(clip):
    """a clip of bank() as a WAV file"""
    rate, samples, raw = clip
    fmt = struct.pack('<HHIIHHHHH', 2, 1, rate, rate * 22 // 32, 22, 4, 32, 32, 7) + b''.join(
        struct.pack('<2h', *c) for c in COEF)
    body = b'WAVEfmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(raw)) + raw
    return b'RIFF' + struct.pack('<I', len(body)) + body


def decode(ffmpeg, clip):
    return run(ffmpeg, [], wav(clip))[:clip[1]]


def level(pcm, rate):
    """dB below full scale of the loud part: the 10 ms steps within 20 dB of the loudest one"""
    n = rate // 100
    power = [sum(x * x for x in pcm[i:i + n]) / n for i in range(0, len(pcm) - n + 1, n)]
    loud = [p for p in power if p >= max(power) / 100]
    return 10 * math.log10(sum(loud) / len(loud) / 32768 ** 2) if max(power, default=0) else -120.0


def middle(values):
    values = sorted(values)
    return (values[len(values) // 2] + values[(len(values) - 1) // 2]) / 2


def stock_shouts(pc):
    """[mean level of the 15 shouts] per stock officer, and the size of their largest bank"""
    rows, out, most = se_port.load_bank(os.path.join(pc, 'sound', 'se'))[2], [], 0
    for officer in range(OFFICERS):
        head, data = rows[2 * (13 + officer)], rows[2 * (13 + officer) + 1]
        clips = se_port.parse_pair(head, data)
        if any(clips[i].rate != se_port.RATE for i in range(15)):
            raise ValueError('a shout of stock officer %d is not at %d Hz' % (officer, se_port.RATE))
        out.append(sum(level(array.array('h', clips[i].pcm), clips[i].rate) for i in range(15)) / 15)
        most = max(most, len(data))
    return out, most


def stock_screens(pc, ffmpeg):
    """levels of the victory and defeat clips of every third stock officer"""
    folder = os.path.join(pc, 'sound', 'voice')
    with open(os.path.join(folder, 'voiceidx.bin'), 'rb') as f:
        idx = f.read()
    clips = []
    with open(os.path.join(folder, 'voice.bin'), 'rb') as f:
        for n in (SCREENS + 2 * o + k for o in range(0, OFFICERS, 3) for k in (0, 1)):
            off, size = struct.unpack_from('<2I', idx, 8 + 8 * n)
            f.seek(off)
            clips.append(voice_port.kovs_unwrap(f.read(size)))
    with cf.ThreadPoolExecutor(JOBS) as pool:
        return list(pool.map(lambda c: level(run(ffmpeg, ['-ac', '1', '-ar', '48000'], c), 48000), clips))


def lines(pc, who):
    with open(os.path.join(pc, 'common', 'message_e.bin'), 'rb') as f:
        message = f.read()
    out = []
    for block, per, used in BLOCKS:
        off, size = struct.unpack_from('<2I', message, 4 + 8 * block)
        b = message[off:off + size]
        for i in range(who.stand_in * per, who.stand_in * per + used):
            at = struct.unpack_from('<I', b, 4 + 4 * i)[0]
            text, tag, number = b[at:b.index(0, at)].rpartition(b'@')
            if not tag or len(number) != 5 or not number.isdigit() or b'@' in text:
                raise ValueError('message_e.bin: unexpected line %d of block %d' % (i, block))
            for a, z in who.words.items():
                text = text.replace(a, z)
            text += b'@%05d' % (FIRST_ID + CLIPS * who.guest + len(out))
            if len(text) >= MAX_LINE:
                raise ValueError('line %d is too long' % len(out))
            out.append(text)
    return out


def silence(ffmpeg, seconds):
    return voice_port.kovs_wrap(voice_port.ff_encode(ffmpeg, [0] * (48000 * seconds), 48000))


def build(name, folder, pc, ffmpeg, wavs=None):
    who = CHARACTERS[name]
    takes = bank(wo3u.read_entry(folder, '000', VOICES + who.number))
    with cf.ThreadPoolExecutor(JOBS) as pool:
        pcm = dict(zip(takes, pool.map(lambda c: decode(ffmpeg, c), takes.values())))
        levels = {k: level(p, takes[k][0]) for k, p in pcm.items()}
        stock, largest = stock_shouts(pc)
        screens = stock_screens(pc, ffmpeg)
        now = sum(levels[who.shouts[i]] for i in range(15)) / 15
        gain = middle(stock) - now
        print('all %d stock shouts are at %d Hz, and so are these' % (15 * len(stock), se_port.RATE))
        print('shouts: %.1f dB; the stock officers %.1f to %.1f, middle %.1f: gain %.1f dB' % (
            now, min(stock), max(stock), middle(stock), gain))
        ready = dict(zip(takes, pool.map(
            lambda k: se_port.resample(ffmpeg, pcm[k], takes[k][0], 10 ** (gain / 20)), takes)))
        result = []
        for what, k in (('victory', who.victory), ('defeat', who.defeat)):
            up = middle(screens) - levels[k]
            data, used = se_port.resample(ffmpeg, pcm[k], takes[k][0], 10 ** (up / 20))
            print('%s: place %d take %d, %.1f dB; the stock clips %.1f: gain %.1f dB' % (
                what, *k, levels[k], middle(screens), 20 * math.log10(used)))
            result.append(array.array('h', data))
        texts = lines(pc, who)
        long = [min(7, max(2, math.ceil(len(t) / 15))) for t in texts]   # seconds, about the pace of the stock clips
        quiet = {n: silence(ffmpeg, n) for n in sorted(set(long))}
        clips = [quiet[n] for n in long] + [
            voice_port.kovs_wrap(voice_port.ff_encode(ffmpeg, p, 48000)) for p in result]
    for i in range(15):
        k = who.shouts[i]
        data, used = ready[k]
        p = array.array('h', data)
        print('  %2d %-18s <- place %2d take %d: %.2f s, %5.1f dB, peak %5d%s' % (
            i, USES[i], *k, len(p) / 48000, level(p, 48000), max(max(p), -min(p)),
            '' if abs(20 * math.log10(used) - gain) < 0.01 else ' (turned down)'))
    pair = menghuo_voice.build_bank({i: (ready[who.shouts[i]][0], se_port.RATE, 0) for i in range(15)})
    print('sound bank %.2f MB (the largest stock one %.2f), longest clip %d bytes' % (
        len(pair[1]) / 1e6, largest / 1e6, max(map(len, clips))))
    if wavs:
        for (place, take), (data, _) in ready.items():
            voice_port.write_wav(os.path.join(wavs, 'shout%02d_%d.wav' % (place, take)), array.array('h', data), 48000)
        for i in range(15):
            voice_port.write_wav(os.path.join(wavs, 'game%02d_%s.wav' % (i, USES[i])),
                                 array.array('h', ready[who.shouts[i]][0]), 48000)
        for what, p in zip(('game15_victory', 'game16_defeat'), result):
            voice_port.write_wav(os.path.join(wavs, what + '.wav'), p, 48000)
    return menghuo_voice.pack(pair, clips, texts)


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(a) not in (5, 6) or a[0] not in CHARACTERS:
        print(__doc__)
        print('characters:', ', '.join(CHARACTERS))
        return 2
    blob = build(*a[:4], *a[5:])
    path = os.path.join(a[4], 'guests', a[0], 'voice.bin')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(blob)
    print('%s: %d bytes' % (path, len(blob)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
