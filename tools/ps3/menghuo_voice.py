"""Meng Huo's voice for officer slot 41, from the player's own Dynasty Warriors 6: Empires (PS3, Europe) disc.

  python -I tools/ps3/menghuo_voice.py <iso|LINKDATA folder> <extracted/pc> <ffmpeg.exe> <out mods folder> [wav folder]

Writes guests/menghuo/voice.bin: his 15 battle shouts and 10 hit sounds (a _HBW/_DBW pair like those in
sound/se/se.bin), 51 spoken lines with their English text, and the voices of the victory and defeat screens. With a
wav folder the clips are also written there to listen to. The disc's shouts of four stock officers and some of its
hit sounds are compared with the PC's first.

Hit sounds: bank 3 of the disc is bank 3 of the PC (cues 0-80, sound cues up to 0xF4 of the moves) and 12 sounds
more, 81-92, for the cues 0xF5-0x100. 0xF5 and 0xF6 are Zhang He's and Yue Ying's; the others are his and go to
the places HIT_SLOT + 2 and up of his bank. slot42_voice.cpp has the way from a cue to its place.

voice.bin, little-endian, blocks 16-aligned:
  "DW6VOICE", u32 version 1, u32 size of this header with the texts,
  {u32 offset, size} of the _HBW block and of the _DBW block,
  u32 clips, {u32 offset, size} per clip (KOVS); clip n is voice number FIRST_ID + n,
  u32 text offset of each of the 30 + 14 + 7 lines (message_e.bin blocks 3, 4 and 5), then the texts.
"""
import concurrent.futures as cf
import math
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'audio')]
import empires  # noqa: E402
import se_port  # noqa: E402
import voice_port  # noqa: E402

SEIDX, SEBIN, VOICEIDX, VOICE, MESSAGE = 673, 674, 675, 5519, 12     # archive entries of the disc, English
BANK = 47                                        # + officer number: the disc's sound bank of an officer
OFFICER = 41
HIT_BANK, HITS = 3, range(81, 93)                # the disc's bank of hit sounds, and those the PC does not have
HIT_SLOT = 19                                    # where the first of them would be in his bank
HIT_CHECK = (0, 9, 29, 53, 72, 80)               # hit sounds to compare, with five different volumes
SCREENS = 3193                                   # + 2 * officer: voices of the victory and defeat screens
FIRST_ID = 8000                                  # voice number of his first clip on the PC (slot42_voice.cpp)

# Empires keeps 48 lines per officer (block 3 of message_e.bin), Dynasty Warriors 6 has 30 + 14 + 7 for other
# occasions. Which line fits which occasion: chosen by SM5MOD (MIT licence, THIRD_PARTY_NOTICES.md).
LINES = (
    (20, 6, 19, 13, 27, 22, 33, 14, 24, 25, 46, 0, 16, 15, 17, 5, 4, 2, 45, 40, 23, 9, 44, 12, 34, 18, 21, 32, 10, 41),
    (8, 29, 7, 35, 31, 42, 1, 43, 28, 47, 39, 36, 8, 18),
    (30, 11, 3, 26, 23, 38, 37),
)


def sounds(idx, data, bank, cues=range(15)):
    """[(rate, PCM, volume in 1/100 dB)] of cues of a PS3 sound bank (WBH/WBD: program -> tone -> wave)."""
    ho, hs, do, ds = struct.unpack_from('>4I', idx, 8 + bank * 16)
    h, d = data[ho:ho + hs], data[do:do + ds]
    if h[:8] != b'WBH_0000' or d[:8] != b'WBD_0000':
        raise ValueError('bank %d: not a WBH/WBD pair' % bank)
    prog, tone, wave = (0x0C + o for o in struct.unpack_from('>3I', h, 0x1C))

    def row(table, n):
        stride, _, low, high = struct.unpack_from('>4I', h, table + 8)
        if not low <= n <= high:
            raise ValueError('bank %d: index %d outside %d..%d' % (bank, n, low, high))
        return table + 0x20 + (n - low) * stride

    out = []
    for cue in cues:
        at = struct.unpack_from('>I', h, prog + 0x20 + 4 * cue)[0]
        if at == 0xFFFFFFFF:
            raise ValueError('bank %d: cue %d is empty' % (bank, cue))
        t = row(tone, struct.unpack_from('>I', h, 0x0C + at + 16)[0])
        off, rate, size = struct.unpack_from('>3I', h, row(wave, struct.unpack_from('>I', h, t)[0]))
        volume = struct.unpack_from('>I', h, t + 32)[0]
        if not 0 < volume <= 4096:
            raise ValueError('bank %d: cue %d has volume %d' % (bank, cue, volume))
        out.append((rate, voice_port.decode_psx(d[12 + off:12 + off + size]), round(2000 * math.log10(volume / 4096))))
    return out


def compare(disc, pc_dir):
    """The disc's shouts of four stock officers and some hit sounds are the PC's: length, loudness curve and level;
    of the hits also the volume (the shouts have one on the disc, which the PC leaves out)."""
    for pc_index, bank, cues in [(13 + o, BANK + o, range(15)) for o in (0, 1, 16, 39)] + [(3, HIT_BANK, HIT_CHECK)]:
        head = pc_bank(pc_dir)[pc_index][0]
        ours = se_port.parse_pair(*pc_bank(pc_dir)[pc_index])
        for cue, (rate, pcm, volume) in zip(cues, sounds(*disc, bank, cues)):
            pc = ours[cue].pcm
            pc = struct.unpack('<%dh' % (len(pc) // 2), pc)
            like = voice_port.best_lag_corr(voice_port.envelope(pcm, rate, .01),
                                            voice_port.envelope(pc, ours[cue].rate, .01))
            level = voice_port.rms(pcm) / max(1, voice_port.rms(pc))
            if like < 0.9 or not 0.8 < level < 1.25 or abs(len(pcm) / rate - len(pc) / ours[cue].rate) > 0.05 or \
                    bank == HIT_BANK and abs(struct.unpack_from('<h', head, ours[cue].rec + 0x22)[0] - volume) > 2:
                raise ValueError('bank %d cue %d differs from the PC: likeness %.2f, level %.2f' % (
                    bank, cue, like, level))
            yield like, level


_bank = []


def pc_bank(pc_dir):
    if not _bank:
        rows = se_port.load_bank(os.path.join(pc_dir, 'sound', 'se'))[2]
        _bank.extend((rows[2 * i], rows[2 * i + 1]) for i in range(len(rows) // 2))
    return _bank


def texts(message):
    """His 48 lines; each ends with the number of its voice, which is also its place in the table."""
    o, n = struct.unpack_from('>2I', message, 4 + 3 * 8)
    b = message[o:o + n]
    count = struct.unpack_from('>I', b)[0]
    if count != 66 * 48:
        raise ValueError('message_e.bin: %d lines' % count)
    out = []
    for i in range(OFFICER * 48, OFFICER * 48 + 48):
        at = struct.unpack_from('>I', b, 4 + 4 * i)[0]
        m = re.fullmatch(rb'([\x0a\x20-\x7e]*)@(\d{5})', b[at:b.index(0, at)])
        if not m or int(m[2]) != i:
            raise ValueError('message_e.bin: unexpected line %d' % i)
        out.append(m[1])
    if b'Meng Huo' not in out[1] or b'Meng Huo' not in out[23]:
        raise ValueError('message_e.bin: these are not his lines')
    return out


def pcm_of(ffmpeg, wav):
    if wav[:4] != b'RIFF' or wav[8:12] != b'WAVE':
        raise ValueError('not a RIFF clip')
    r = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', 'pipe:0', '-ac', '1', '-ar', '48000',
                        '-f', 's16le', 'pipe:1'], input=wav, capture_output=True)
    if r.returncode or len(r.stdout) < 4800:
        raise RuntimeError('ffmpeg: ' + r.stderr.decode(errors='replace')[-300:])
    return struct.unpack('<%dh' % (len(r.stdout) // 2), r.stdout)


def build_bank(clips):
    """_HBW/_DBW pair of {place: (PCM bytes, rate, volume)}. The format: se_port.py."""
    count = max(clips) + 1
    offsets, records, body = [0] * count, bytearray(), bytearray()
    for i, (pcm, rate, volume) in sorted(clips.items()):
        offsets[i] = 8 + 4 * count + len(records)
        records += struct.pack('<2H2I2H4IhhI', 0, 0x164, 0x48000000 | rate, 0x10002, 0, 0, len(pcm) // 2, len(body),
                               len(pcm), 0, 0, volume, 0x1000)
        body += pcm + bytes(-len(pcm) % 8)
    head = b'_HBW0000' + struct.pack('<I2BHI', 20 + 4 * count + len(records), 1, 50, count, len(body))
    return (head + struct.pack('<%dI' % count, *offsets) + records,
            b'_DBW0000' + struct.pack('<I', len(body) + 12) + body)


def pack(pair, clips, lines):
    head = 8 + 8 + 16 + 4 + 8 * len(clips) + 4 * len(lines)
    text, at = bytearray(), []
    for s in lines:
        at.append(head + len(text))
        text += s + b'\0'
    size = (head + len(text) + 15) & -16
    body, rows = bytearray(), []
    for b in (*pair, *clips):
        rows.append((size + len(body), len(b)))
        body += b + bytes(-len(b) % 16)
    out = b'DW6VOICE' + struct.pack('<2I', 1, size)
    out += b''.join(struct.pack('<2I', *r) for r in rows[:2]) + struct.pack('<I', len(clips))
    out += b''.join(struct.pack('<2I', *r) for r in rows[2:]) + struct.pack('<%dI' % len(at), *at) + text
    return out.ljust(size, b'\0') + body


def main():
    if len(sys.argv) not in (5, 6):
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding='utf-8')
    a, pc_dir, ffmpeg, out = empires.Archive(sys.argv[1]), *sys.argv[2:5]
    wavs = sys.argv[5] if len(sys.argv) == 6 else None
    disc = a.load(SEIDX), a.load(SEBIN)
    seen = list(compare(disc, pc_dir))
    print('shouts of 4 officers and %d hits against the PC: likeness %.3f or more, level %.2f-%.2f' % (
        len(HIT_CHECK), min(s[0] for s in seen), min(s[1] for s in seen), max(s[1] for s in seen)))

    lines, index = texts(a.load(MESSAGE)), a.load(VOICEIDX)
    order = [n for block in LINES for n in block]
    wanted = [OFFICER * 48 + n for n in order] + [SCREENS + 2 * OFFICER, SCREENS + 2 * OFFICER + 1]
    base, size = a.entries[VOICE][:2]
    raw = {}
    for v in sorted(set(wanted)):
        o, n = struct.unpack_from('>2I', index, 8 + 8 * v)
        if o + n > size:
            raise ValueError('voice %d lies outside voice.bin' % v)
        raw[v] = a._read(base + o, n)
    with cf.ThreadPoolExecutor(8) as pool:
        cues = list(pool.map(lambda c: se_port.resample(ffmpeg, c[1], c[0], 1.0)[0], sounds(*disc, BANK + OFFICER)))
        pcm = dict(zip(raw, pool.map(lambda w: pcm_of(ffmpeg, w), raw.values())))
        ogg = dict(zip(pcm, pool.map(lambda p: voice_port.kovs_wrap(voice_port.ff_encode(ffmpeg, p, 48000)),
                                     pcm.values())))
    bank = {i: (c, se_port.RATE, 0) for i, c in enumerate(cues)}
    hits = sounds(*disc, HIT_BANK, HITS)
    bank.update((HIT_SLOT + i, (struct.pack('<%dh' % len(p), *p), r, v)) for i, (r, p, v) in enumerate(hits) if i > 1)
    pair = build_bank(bank)
    tagged = [lines[n] + b'@%05d' % (FIRST_ID + i) for i, n in enumerate(order)]
    blob = pack(pair, [ogg[v] for v in wanted], tagged)
    path = os.path.join(out, 'guests', 'menghuo', 'voice.bin')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(blob)
    print('%s: %d bytes, sound bank %.2f MB, %d clips (longest %d bytes)' % (
        path, len(blob), len(pair[1]) / 1e6, len(wanted), max(map(len, ogg.values()))))
    if wavs:
        for i, c in enumerate(cues):
            voice_port.write_wav(os.path.join(wavs, 'shout%02d.wav' % i),
                                 struct.unpack('<%dh' % (len(c) // 2), c), 48000)
        for i, (rate, p, _) in enumerate(hits):
            voice_port.write_wav(os.path.join(wavs, 'hit%02d.wav' % i), p, rate)
        for v in raw:
            voice_port.write_wav(os.path.join(wavs, 'voice%04d.wav' % v), pcm[v], 48000)


if __name__ == '__main__':
    main()
