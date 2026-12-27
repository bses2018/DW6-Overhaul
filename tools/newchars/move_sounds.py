"""Sounds of attacks from the player's own Dynasty Warriors 8, for a moveset set: sounds.bin beside moves.bin.

A table asks for them with
  SOUNDS = (entry, (slot, ...), level)      sound bank of Dynasty Warriors 8, up to three of its slots; see `loud`
  NOTES = {clip: ((which, frame), ...)}     when they are played: every action with this clip gets them

The bank: LINKDATA entries 15175 to 15374, each `offset, size` of a _HBW and a _DBW block.  Place k of the _HBW is at +24+4k;
there +3 = number of layers, and at +44 72 bytes for each: rate, codec, channels, bytes and samples of a block, samples,
offset and size in the _DBW.  The sounds are MS ADPCM with one channel.
The file: "DW6SOUND", version 1, size of this head (32), offset and size of the two halves of a bank of Dynasty Warriors 6
(tools/ps3/menghuo_voice.py).  Their places there and their cues are fixed in src/game/slot42_voice.cpp.
docs/re/moveset_sets.md, section 22.  What this writes is game data and must never be committed.
"""
import array
import math
import struct

import dw6tables
import menghuo_voice

PLACES, FIRST_CUE = (0, 1, 14), 0x102
STEPS = (230, 230, 230, 230, 307, 409, 512, 614, 768, 614, 512, 409, 307, 230, 230, 230)
LINES = ((256, 0), (512, -256), (0, 0), (192, 64), (240, 0), (460, -208), (392, -232))
FADE = 0.03                                             # seconds at the end, so that no sound stops with a click
PIECE = 0.1                                             # seconds over which the loudness is taken


def adpcm(raw, block, count):
    """Microsoft ADPCM, one channel -> [samples]"""
    out = []
    for at in range(0, len(raw) - 6, block):
        kind, step, one, two = struct.unpack_from('<Bhhh', raw, at)
        a, b = LINES[kind]
        out += [two, one]
        for byte in raw[at + 7:at + block]:
            for four in (byte >> 4, byte & 15):
                v = (one * a + two * b >> 8) + (four - 16 if four > 7 else four) * step
                one, two = max(-32768, min(32767, v)), one
                out.append(one)
                step = max(16, STEPS[four] * step >> 8)
    return out[:count]


def source(game, entry, slot):
    """one sound of Dynasty Warriors 8 -> (samples, rate)"""
    data = game.entry(entry)
    head, _, body, size = struct.unpack_from('<4I', data)
    if data[head:head + 8] != b'_HBW0000' or data[body:body + 8] != b'_DBW0000':
        raise ValueError('entry %d of Dynasty Warriors 8 is no sound bank' % entry)
    head, body = data[head + 12:], data[body + 12:body + size]
    at = struct.unpack_from('<I', head, 24 + 4 * slot)[0] if slot < struct.unpack_from('<H', head, 6)[0] else 0
    if not at or head[at + 3] != 1:
        raise ValueError('sound %d of entry %d is not there' % (slot, entry))
    rate, codec, channels, block, _, _, count, offset, size = struct.unpack_from('<H2B2H4I', head, at + 44)
    if codec != 16 or channels != 1:
        raise ValueError('sound %d of entry %d has another form' % (slot, entry))
    return adpcm(body[offset:offset + size], block, count), rate


def loud(samples, rate):
    """the loudest tenth of a second, as its root mean square"""
    n = max(1, min(len(samples), round(rate * PIECE)))
    total = best = sum(v * v for v in samples[:n])
    for i in range(n, len(samples)):
        total += samples[i] * samples[i] - samples[i - n] * samples[i - n]
        best = max(best, total)
    return math.sqrt(best / n)


def halved(samples):
    """half the rate; a short low-pass keeps what is above out of it"""
    taps = (-0.0322, 0.0, 0.2822, 0.5, 0.2822, 0.0, -0.0322)
    line = [0] * 3 + samples + [0] * 3
    return [sum(t * v for t, v in zip(taps, line[i:i + 7])) for i in range(0, len(samples), 2)]


def sounds(game, spec):
    """-> sounds.bin"""
    entry, slots, level = spec
    if len(slots) > len(PLACES):
        raise ValueError('at most %d sounds for a set' % len(PLACES))
    clips = {}
    for place, slot in zip(PLACES, slots):
        samples, rate = source(game, entry, slot)
        if rate > 32000:
            samples, rate = halved(samples), rate // 2
        n = min(len(samples), round(rate * FADE))
        for i in range(n):
            samples[-1 - i] *= i / n
        volume = min(0, round(2000 * math.log10(level / max(1.0, loud(samples, rate)))))
        clips[place] = array.array('h', [max(-32768, min(32767, round(v))) for v in samples]).tobytes(), rate, volume
    pair, out, body = menghuo_voice.build_bank(clips), b'DW6SOUND' + struct.pack('<2I', 1, 32), b''
    for half in pair:
        out += struct.pack('<2I', 32 + len(body), len(half))
        body += half + bytes(-len(half) % 16)
    return out + body


def noted(data, notes, keep=()):
    """moves.bin with the sounds in its actions.  An action has four at most: the one nearest to the note makes room, if there
    is another one not one of the cues `keep` (the waves)"""
    data, acts = bytearray(data), bytes(dw6tables.sections(data)[0])
    base, found, gone = bytes(data).index(acts), set(), []
    for s in range(len(acts) // 64):
        clip, = struct.unpack_from('<I', acts, s * 64 + 8)
        if clip not in notes:
            continue
        found.add(clip)
        cues = [c for c in dw6tables.cues(acts[s * 64:s * 64 + 64]) if c[0] != 0xFF]
        for which, frame in notes[clip]:
            if len(cues) == 4:
                near = min((c for c in cues if c[0] < FIRST_CUE), key=lambda c: (c[0] in keep, abs(c[1] - frame)))
                cues.remove(near)
                gone.append('%X: cue %d at %d' % (s, *near))
            cues.append((FIRST_CUE + which, frame))
        data[base + s * 64:base + s * 64 + 64] = dw6tables.pack_cues(acts[s * 64:s * 64 + 64], sorted(cues, key=lambda c: c[1]))
    if found != set(notes):
        raise ValueError('no action has the clips ' + ', '.join('%X' % c for c in sorted(set(notes) - found)))
    return bytes(data), gone
