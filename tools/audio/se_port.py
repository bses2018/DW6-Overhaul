"""Japanese battle shouts and grunts: rebuild sound/se/se.bin with the Japanese voice clips (docs/re/voices.md,
"Battle shouts and grunts").

    python -I tools/audio/se_port.py build [--pc-se DIR] [--jp-pc DIR] [--jp-ps2 DIR] [--ffmpeg EXE] [--jobs N]
                                           [--repeat-cues] --out DIR
          writes DIR/mods/sound/se_jp/{seidx.bin,se.bin} and DIR/se_map.tsv (what every voice clip is)
    python -I tools/audio/se_port.py english --us DIR --ffmpeg EXE [--pc-se DIR] --out DIR
          the English shouts the PS2 release recorded again (RETAKES) in the English bank: DIR/mods/sound/se/
    python -I tools/audio/se_port.py selftest [--pc-se DIR]      parse + rebuild the stock bank: byte-identical
    python -I tools/audio/se_port.py prove --us DIR [--jp-ps2 DIR] [--pc-se DIR]
          the slot mapping by envelope correlation, PS2 clip against PC clip (needs the US disc's LINKSE)

--pc-se   the player's English sound/se folder (seidx.bin + se.bin; LINKDATA_UK entries 1 and 2)
--jp-pc   seidx_jp.bin + se_jp.bin of the Japanese PC release (jp_extract.py seextract)
--jp-ps2  LINKSE.IDX + LINKSE.BIN of the Japanese PS2 disc (jp_extract.py ps2seextract)

Formats
  PC  seidx.bin: u32 134, u32 0, {u32 offset, u32 size}[134]: 67 pairs of _HBW header + _DBW data, 16-aligned.
      _HBW: "_HBW0000", u32 size, u8 ?, u8 50, u16 slots, u32 data bytes, u32 record[slots] (relative to 0x0C,
      0 = empty slot). Record (0x28): u32 flags, u16 rate, u16 0x4800, u32, u32, u32 samples, u32 offset, u32 bytes,
      three more fields. _DBW: "_DBW0000", u32 size, then 16-bit mono PCM, each clip at a multiple of 8.
      Pairs 13-59: 47 officer voices x 15 slots; 60-64: five soldier voices, 19 slots of which 10 are used;
      65 and 66: a sixth soldier voice stored twice (10 slots, on no PS2 disc). Pairs 0-12 are ordinary effects.
  PS2 LINKSE.IDX: "SM4L", u32 314, .., {u32 sector, u32 sectors, u32 size, u32 0}[314]: 157 pairs of a Sony IECS
      header and its PS-ADPCM body. Cue c plays Sset[c] -> Smpl -> Vagi, so the clip order in the body does not matter
      (it differs between banks); Prog[c] byte 6 is the cue's volume.

Sources, per clip and in this order: the Japanese PC release (same slot, taken as it is; JP_RETAKES: the disc first),
the Japanese PS2 disc (pc_to_ps2), the English clip. Everything but the replaced clips keeps its stock bytes. The file is never larger than
the stock one: src/game/loose_files.cpp can only serve it in the stock entry's place, and the game's sound memory is a
fixed pool (0x3080000 bytes) that the stock banks fill to about 90%.
Standard library + ffmpeg (the PS2 clips are 18,000 or 11,025 Hz and are resampled to 48,000 Hz with soxr).
"""
import argparse
import array
import concurrent.futures as cf
import math
import operator
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_port as V  # noqa: E402  (PS-ADPCM decoder, envelope helpers)

ROOT = V.ROOT
PC_SE = os.path.join(ROOT, 'extracted', 'pc', 'sound', 'se')
ROWS, PAIRS = 134, 67
STOCK_SIZE = 72286144           # se.bin of the English release: the upper limit of the rebuilt file
VOICE_PAIRS = range(13, 67)
OFFICERS, GENERIC, SOLDIERS = range(13, 54), range(54, 60), range(60, 65)
RATE = 48000
FIT_RATE = 32000                # only for clips of a pair that must shrink (see fit)
POOL_SLACK = 0x100000           # allowed growth of that set; the stock banks leave about 5.8 MB of the pool free
POOL_BIG = 16                   # officer banks the exe holds at once (group 4); pairs 54+ share group 5
US_LINKSE = os.path.join(ROOT, 'extracted', 'ps2_disc')

# The PS2 bank of a PC pair, and {PC slot: PS2 cue}. The 41 officers have their full 15-cue bank. The six generic
# officers and the soldiers exist on the PS2 only as light banks: 13 (10) cues that share 5 (7) clips. The slots
# listed here are the ones whose PC clip is the light bank's clip (`prove`); ALIAS are the other cues the light bank
# answers with one of those clips again (--repeat-cues).
LIGHT = {1: 1, 2: 2, 5: 5, 6: 6, 7: 7}
SOLDIER = {**LIGHT, 17: 8, 18: 9}
ALIAS = {'generic': {0: 0, 3: 3, 4: 4, 8: 8, 9: 9, 10: 10, 11: 11, 12: 12}, 'soldier': {0: 0, 3: 3, 4: 4}}


# Shouts the PS2 release recorded again: one of Ma Chao's on both discs, all of Yue Ying's on the American one
# (`prove`: every other clip of an officer is the PC's own).
JP_RETAKES = {(43, 8)}
RETAKES = {(43, 8)} | {(53, s) for s in range(15)}


def pc_to_ps2(pair, repeat=False):
    """(PS2 bank, {PC slot: PS2 cue}) of a PC pair, or None when the disc has nothing for it."""
    if pair in OFFICERS:
        return pair - 5, {r: r for r in range(15)}
    if pair in GENERIC:
        return pair + 36, {**LIGHT, **(ALIAS['generic'] if repeat else {})}
    if pair in SOLDIERS:
        return pair + 36, {**SOLDIER, **(ALIAS['soldier'] if repeat else {})}
    return None


# Cue volumes (Prog byte 6) of the US disc's banks. The PC clip is the US PS2 clip at gain 1.00 (0.0 dB, all pairs)
# whatever this volume is, so the PC never applied it. The Japanese disc has other volumes where its recordings are
# louder (100 against 128, mostly), so a Japanese clip gets the ratio Japanese / US volume, at most 1.
_STD = [100] * 8 + [109] * 4 + [100] * 3
US_VOLUME = {8 + i: v for i, v in enumerate(
    [_STD] * 3 + [[128] * 15] * 3 + [[100, 100, 128, 128, 128, 100, 128, 128, 109, 109, 128, 109, 100, 100, 128]] +
    [[128] * 15] + [[100, 100, 128, 100, 100, 100, 100, 100, 109, 128, 109, 109, 100, 100, 128]] + [[128] * 15] +
    [[128] + [100] * 7 + [109] * 4 + [100, 100, 128]] + [_STD] + [[128] * 15] * 4 + [_STD] * 3 + [[128] * 15] +
    [_STD] + [[128] * 15] + [_STD] + [[128] * 15] + [_STD] + [[128] * 15] + [_STD] +
    [[100] * 8 + [109, 120, 109, 109, 100, 100, 100]] + [_STD] * 3 + [[128] * 15] * 4 + [_STD] + [[120] * 15] +
    [_STD] + [[128] * 15] * 3)}
US_VOLUME.update({b: [100] * 8 + [109] * 4 + [128] for b in range(90, 96)})
US_VOLUME.update({b: [100] * 8 + [128] * 2 for b in range(96, 101)})


# ------------------------------------------------------------------------------------------------- PC bank
class Clip:
    __slots__ = ('rec', 'rate', 'width', 'pcm', 'offset')

    def __init__(self, rec, rate, width, pcm, offset):
        self.rec, self.rate, self.width, self.pcm, self.offset = rec, rate, width, pcm, offset


def parse_index(idx, data_size):
    if len(idx) < 8 + 8 * ROWS or struct.unpack_from('<II', idx, 0) != (ROWS, 0):
        raise ValueError('seidx.bin: not an index of %d rows' % ROWS)
    rows = [struct.unpack_from('<II', idx, 8 + 8 * i) for i in range(ROWS)]
    if any(o + s > data_size for o, s in rows):
        raise ValueError('seidx.bin: a row lies outside se.bin')
    return rows


def parse_pair(head, data):
    """{slot: Clip} of one _HBW/_DBW pair. Raises ValueError when the layout is not the known one."""
    if head[:8] != b'_HBW0000' or data[:8] != b'_DBW0000':
        raise ValueError('not an _HBW/_DBW pair')
    if struct.unpack_from('<I', head, 8)[0] != len(head) or struct.unpack_from('<I', data, 8)[0] != len(data) or \
            struct.unpack_from('<I', head, 0x10)[0] != len(data) - 12:
        raise ValueError('size fields do not match the rows')
    n = struct.unpack_from('<H', head, 0x0E)[0]
    out = {}
    for slot, o in enumerate(struct.unpack_from('<%dI' % n, head, 0x14)):
        if not o:
            continue
        o += 0x0C
        rate = struct.unpack_from('<H', head, o + 4)[0]
        width = struct.unpack_from('<H', head, o + 8)[0]
        samples, off, size = struct.unpack_from('<3I', head, o + 0x10)
        if samples * width != size or 12 + off + size > len(data) or off % 8:
            raise ValueError('slot %d: bad record' % slot)
        out[slot] = Clip(o, rate, width, data[12 + off:12 + off + size], off)
    return out


def build_pair(head, data, new):
    """The pair with the clips of `new` ({slot: (PCM bytes, rate)}) in place of the stock ones. Clips keep their order
    in the data; every other header byte is the stock one. With new = {} the result is the input (selftest)."""
    clips = parse_pair(head, data)
    h, body, placed = bytearray(head), bytearray(), {}
    for slot in sorted(clips, key=lambda s: (clips[s].offset, s)):
        c = clips[slot]
        pcm, rate = new.get(slot, (c.pcm, c.rate))
        key = c.offset if slot not in new else ('new', slot)
        if key in placed:       # two slots on one stock clip
            off = placed[key]
        else:
            off = placed[key] = len(body)
            body += pcm
            body += b'\0' * (-len(body) % 8)
        struct.pack_into('<H', h, c.rec + 4, rate)
        struct.pack_into('<3I', h, c.rec + 0x10, len(pcm) // c.width, off, len(pcm))
    struct.pack_into('<I', h, 0x10, len(body))
    return bytes(h), b'_DBW0000' + struct.pack('<I', len(body) + 12) + bytes(body)


def build_bank(chunks):
    """(seidx.bin, se.bin) from the 134 chunks."""
    idx, out = bytearray(struct.pack('<II', len(chunks), 0)), bytearray()
    for c in chunks:
        idx += struct.pack('<II', len(out), len(c))
        out += c
        out += b'\0' * (-len(out) % 16)
    idx += b'\0' * (-len(idx) % 16)
    return bytes(idx), bytes(out)


def load_bank(folder, names=('seidx.bin', 'se.bin')):
    idx, data = (open(os.path.join(folder, n), 'rb').read() for n in names)
    return idx, data, [data[o:o + s] for o, s in parse_index(idx, len(data))]


# ------------------------------------------------------------------------------------------------- PS2 bank
class Linkse:
    def __init__(self, folder):
        self.idx = open(os.path.join(folder, 'LINKSE.IDX'), 'rb').read()
        self.bin = open(os.path.join(folder, 'LINKSE.BIN'), 'rb').read()
        if self.idx[:4] != b'SM4L':
            raise ValueError('LINKSE.IDX: bad magic')
        self.count = struct.unpack_from('<I', self.idx, 4)[0]
        self.cache = {}

    def entry(self, i):
        sec, _, size, _ = struct.unpack_from('<4I', self.idx, 16 + 16 * i)
        d = self.bin[sec * V.SECTOR:sec * V.SECTOR + size]
        if len(d) != size:
            raise ValueError('LINKSE.BIN is too short')
        return d

    def bank(self, b):
        """[(PS-ADPCM bytes, rate, volume) or None] per cue."""
        if b not in self.cache:
            head, body = self.entry(2 * b), self.entry(2 * b + 1)
            ch, p = {}, 0
            while head[p:p + 4] == b'IECS':
                n = struct.unpack_from('<I', head, p + 8)[0]
                ch[head[p + 4:p + 8][::-1].decode('latin1')] = head[p:p + n]
                p += n

            def recs(c):
                m = struct.unpack_from('<I', c, 12)[0] + 1
                return [None if o == 0xFFFFFFFF else o for o in struct.unpack_from('<%dI' % m, c, 16)]
            vagi = [None if o is None else struct.unpack_from('<IH', ch['Vagi'], o) for o in recs(ch['Vagi'])]
            ends = sorted({v[0] for v in vagi if v} | {len(body)})
            smpl = [None if o is None else struct.unpack_from('<H', ch['Smpl'], o)[0] for o in recs(ch['Smpl'])]
            prog = [None if o is None else ch['Prog'][o + 6] for o in recs(ch['Prog'])]
            cues = []
            for c, o in enumerate(recs(ch['Sset'])):
                if o is None:
                    cues.append(None)
                    continue
                off, rate = vagi[smpl[struct.unpack_from('<H', ch['Sset'], o + 4)[0]]]
                cues.append((body[off:ends[ends.index(off) + 1]], rate, prog[c]))
            self.cache[b] = cues
        return self.cache[b]


def resample(ffmpeg, pcm, rate, gain):
    """int16 mono PCM -> int16 mono bytes at 48,000 Hz. When the resampling overshoots full scale the clip is turned
    down to fit instead of clipping. Returns (bytes, gain applied)."""
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', 'pipe:0',
           '-af', 'aresample=%d:resampler=soxr:osf=flt' % RATE, '-f', 'f32le', 'pipe:1']
    r = subprocess.run(cmd, input=array.array('h', pcm).tobytes(), capture_output=True)
    if r.returncode or not r.stdout:
        raise RuntimeError('ffmpeg: %s' % r.stderr.decode(errors='replace')[-300:])
    f = array.array('f', r.stdout[:len(r.stdout) // 4 * 4])
    peak = max(max(f), -min(f))
    if peak * gain > 32767 / 32768:
        gain = 32767 / 32768 / peak
    k = 32768 * gain
    return array.array('h', [max(-32768, min(32767, round(x * k))) for x in f]).tobytes(), gain


# ------------------------------------------------------------------------------------------------- build
def pool_bytes(chunks):
    """Sound memory of the largest set of voice banks the game can hold: 16 officer banks + every pair from 54."""
    size = [len(chunks[2 * q]) + len(chunks[2 * q + 1]) for q in range(PAIRS)]
    return sum(sorted(size[13:54])[-POOL_BIG:]) + sum(size[54:])


def over(chunks, stock):
    return len(build_bank(chunks)[1]) > STOCK_SIZE or pool_bytes(chunks) > pool_bytes(stock) + POOL_SLACK


def to_32k(pcm):
    """48,000 -> 32,000 Hz (3:2, 48-tap windowed sinc). Plain Python so that the Japanese PC release needs no ffmpeg;
    about 0.1 s per second of sound."""
    half, cut = 24, 15000 / RATE
    taps = []
    for phase in (0.0, 0.5):
        k = [2 * cut * (math.sin(2 * math.pi * cut * x) / (2 * math.pi * cut * x) if x else 1.0) *
             (0.5 + 0.5 * math.cos(math.pi * x / (half + 1))) for x in (i - phase for i in range(1 - half, half + 1))]
        taps.append([v / sum(k) for v in k])
    src = [0] * half + list(array.array('h', pcm)) + [0] * (half + 2)
    n = len(pcm) // 2
    out = array.array('h')
    for i in range((2 * n + 2) // 3):
        at = i * 3 // 2 + 1         # src index of tap 0: input sample floor(1.5 i) + 1 - half, after `half` zeros
        v = round(sum(map(operator.mul, src[at:at + 2 * half], taps[i & 1])))
        out.append(max(-32768, min(32767, v)))
    return out.tobytes()


def fit(chunks, stock, new):
    """Shrink the bank until it fits (over): the replaced clips of the pair that grew most are taken down to 32,000 Hz;
    a pair where that was not enough goes back to English. Returns notes."""
    notes, done = [], set()
    while over(chunks, stock):
        grown = [q for q in new if new[q] and len(chunks[2 * q + 1]) > len(stock[2 * q + 1])]
        if not grown:
            raise SystemExit('se_port: the bank does not fit and no replaced pair is larger than the stock one')
        q = max((x for x in grown if x not in done), default=None,
                key=lambda x: len(chunks[2 * x + 1]) - len(stock[2 * x + 1]))
        if q is not None:
            done.add(q)
            for slot, (pcm, rate) in list(new[q].items()):
                if rate == RATE:
                    new[q][slot] = (to_32k(pcm), FIT_RATE)
            notes.append('pair %d: %d Hz to fit' % (q, FIT_RATE))
        else:
            q = max(grown, key=lambda x: len(chunks[2 * x + 1]) - len(stock[2 * x + 1]))
            new[q] = {}
            notes.append('pair %d: English, its new clips do not fit' % q)
        chunks[2 * q], chunks[2 * q + 1] = build_pair(stock[2 * q], stock[2 * q + 1], new[q])
    return notes


def cmd_build(a):
    out = os.path.join(a.out, 'mods', 'sound', 'se_jp')
    paths = [os.path.join(out, n) for n in ('seidx.bin', 'se.bin')]
    tsv = os.path.join(a.out, 'se_map.tsv')
    for p in paths + [tsv]:         # never leave an earlier source's bank behind
        if os.path.isfile(p):
            os.remove(p)
    jp_pc = jp_ps2 = None
    if a.jp_pc and all(os.path.isfile(os.path.join(a.jp_pc, n)) for n in ('seidx_jp.bin', 'se_jp.bin')):
        jp_pc = load_bank(a.jp_pc, ('seidx_jp.bin', 'se_jp.bin'))[2]
    if a.jp_ps2 and all(os.path.isfile(os.path.join(a.jp_ps2, n)) for n in ('LINKSE.IDX', 'LINKSE.BIN')):
        jp_ps2 = Linkse(a.jp_ps2)
        if not (a.ffmpeg and os.path.isfile(a.ffmpeg)):
            if not jp_pc:
                raise SystemExit('se_port: --ffmpeg is needed for the PS2 clips')
            print('  no ffmpeg: the Japanese PS2 disc is not used')
            jp_ps2 = None
    if not jp_pc and not jp_ps2:
        print('no Japanese sound bank in the given sources: nothing written, the shouts stay English')
        return 0
    idx, data, stock = load_bank(a.pc_se)
    if len(data) != STOCK_SIZE:
        raise SystemExit('se_port: %s/se.bin is %d bytes, not the English release\'s %d' %
                         (a.pc_se, len(data), STOCK_SIZE))
    new, src, jobs = {q: {} for q in VOICE_PAIRS}, {}, []
    problems = []
    for q in VOICE_PAIRS:
        en = parse_pair(stock[2 * q], stock[2 * q + 1])
        pc = {}
        if jp_pc:
            try:
                pc = parse_pair(jp_pc[2 * q], jp_pc[2 * q + 1])
            except (ValueError, struct.error) as ex:
                problems.append('Japanese PC pair %d: %s' % (q, ex))
        ps2 = pc_to_ps2(q, a.repeat_cues) if jp_ps2 else None
        try:
            cues = jp_ps2.bank(ps2[0]) if ps2 else []
        except (ValueError, KeyError, IndexError, TypeError, struct.error) as ex:
            problems.append('Japanese PS2 bank %d: %s' % (ps2[0], ex))
            cues = []
        for slot in en:
            c = pc.get(slot)
            again = (q, slot) in JP_RETAKES and ps2 and ps2[1].get(slot, len(cues)) < len(cues) and cues[ps2[1][slot]]
            if c and c.pcm and c.width == en[slot].width and 8000 <= c.rate <= RATE:
                if again:       # the disc's take; this one if the disc's does not convert
                    new[q][slot], src[q, slot] = (c.pcm, c.rate), ('jp_pc', c.rate, 1.0)
                elif c.pcm != en[slot].pcm:
                    new[q][slot], src[q, slot] = (c.pcm, c.rate), ('jp_pc', c.rate, 1.0)
                    continue
                else:
                    src[q, slot] = ('same', c.rate, 1.0)    # the English recording: the disc may still have another
            cue = ps2[1].get(slot) if ps2 else None
            if cue is not None and cue < len(cues) and cues[cue]:
                jobs.append((q, slot, cue, ps2[0]) + cues[cue])

    def job(j):
        q, slot, cue, b, adpcm, rate, vol = j
        try:
            pcm = V.decode_psx(adpcm)
            if len(pcm) < rate // 50 or not any(pcm):
                raise ValueError('empty clip')
            gain = min(1.0, vol / US_VOLUME[b][cue])
            return j, resample(a.ffmpeg, pcm, rate, gain), None
        except (ValueError, RuntimeError, OSError) as ex:
            return j, None, str(ex)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for j, r, why in ex.map(job, jobs):
            q, slot, cue, b, _, rate, _ = j
            if r is None:
                problems.append('Japanese PS2 bank %d cue %d: %s' % (b, cue, why))
                continue
            new[q][slot] = (r[0], RATE)
            real = slot in pc_to_ps2(q)[1]
            src[q, slot] = ('jp_ps2' if real else 'jp_ps2_repeat', rate, r[1])
    chunks = list(stock)
    for q in VOICE_PAIRS:
        if new[q]:
            chunks[2 * q], chunks[2 * q + 1] = build_pair(stock[2 * q], stock[2 * q + 1], new[q])
    notes = fit(chunks, stock, new)
    nidx, nbin = build_bank(chunks)
    lines, count = check(stock, nidx, nbin, new, src)
    if not any(new.values()):
        print('no clip differs from the English bank: nothing written')
        return 0
    os.makedirs(out, exist_ok=True)
    for p, d in ((paths[1], nbin), (paths[0], nidx)):
        with open(p + '.part', 'wb') as f:
            f.write(d)
        os.replace(p + '.part', p)
    with open(tsv, 'w', encoding='utf-8', newline='\n') as f:
        f.write('pair\tslot\tsource\tsource_rate\tgain_db\trate\tseconds\tenglish_seconds\n' + ''.join(lines))
    print('%s: %d bytes (stock %d); clips: %s' % (paths[1], len(nbin), STOCK_SIZE,
                                                 ', '.join('%s %d' % kv for kv in sorted(count.items()))))
    print('  largest set of voice banks in memory: %d bytes (stock %d)' % (pool_bytes(chunks), pool_bytes(stock)))
    for n in problems + notes:
        print('  ' + n)
    return 0


def cmd_english(a):
    out = os.path.join(a.out, 'mods', 'sound', 'se')
    paths = [os.path.join(out, n) for n in ('seidx.bin', 'se.bin')]
    for p in paths:
        if os.path.isfile(p):
            os.remove(p)
    _, data, stock = load_bank(a.pc_se)
    if len(data) != STOCK_SIZE:
        raise SystemExit('se_port: %s/se.bin is %d bytes, not the English release\'s %d' % (a.pc_se, len(data), STOCK_SIZE))
    us, new, src = Linkse(a.us), {}, {}
    for q, slot in sorted(RETAKES):
        b, cues = pc_to_ps2(q)
        adpcm, rate, _ = us.bank(b)[cues[slot]]
        pcm, gain = resample(a.ffmpeg, V.decode_psx(adpcm), rate, 1.0)
        new.setdefault(q, {})[slot], src[q, slot] = (pcm, RATE), ('us_ps2', rate, gain)
    chunks = list(stock)
    for q in new:
        chunks[2 * q], chunks[2 * q + 1] = build_pair(stock[2 * q], stock[2 * q + 1], new[q])
    notes = fit(chunks, stock, new)
    nidx, nbin = build_bank(chunks)
    _, count = check(stock, nidx, nbin, new, src)
    os.makedirs(out, exist_ok=True)
    for p, d in zip(paths, (nidx, nbin)):
        with open(p + '.part', 'wb') as f:
            f.write(d)
        os.replace(p + '.part', p)
    print('%s: %d bytes (stock %d); clips: %s' % (paths[1], len(nbin), STOCK_SIZE,
                                                 ', '.join('%s %d' % kv for kv in sorted(count.items()))))
    print('  largest set of voice banks in memory: %d bytes (stock %d)' % (pool_bytes(chunks), pool_bytes(stock)))
    for n in notes:
        print('  ' + n)
    return 0


def check(stock, nidx, nbin, new, src):
    """Read the finished bank back: every untouched pair and clip has its stock bytes, every replaced clip its new ones,
    and every header field but rate / samples / offset / size is the stock one. Returns (tsv lines, counts)."""
    if len(nbin) > STOCK_SIZE:
        raise SystemExit('se_port: %d bytes, more than the stock bank' % len(nbin))
    got = [nbin[o:o + s] for o, s in parse_index(nidx, len(nbin))]
    lines, count = [], {}
    for q in range(PAIRS):
        h0, d0, h1, d1 = stock[2 * q], stock[2 * q + 1], got[2 * q], got[2 * q + 1]
        if not new.get(q):
            if (h0, d0) != (h1, d1):
                raise SystemExit('se_port: pair %d changed' % q)
        c0, c1 = parse_pair(h0, d0), parse_pair(h1, d1)
        a, b = bytearray(h0), bytearray(h1)
        for h in (a, b):
            h[0x10:0x14] = bytes(4)
            for c in c0.values():
                h[c.rec + 4:c.rec + 6] = bytes(2)
                h[c.rec + 0x10:c.rec + 0x1C] = bytes(12)
        if a != b or set(c0) != set(c1):
            raise SystemExit('se_port: pair %d: header differs beyond the clip fields' % q)
        for slot in c0:
            want = new.get(q, {}).get(slot) or (c0[slot].pcm, c0[slot].rate)
            if (c1[slot].pcm, c1[slot].rate) != want:
                raise SystemExit('se_port: pair %d slot %d reads back wrong' % (q, slot))
            if q in VOICE_PAIRS:
                kind, rate, gain = src.get((q, slot), ('english', c0[slot].rate, 1.0))
                if kind not in ('english', 'same') and slot not in new[q]:
                    kind, rate, gain = 'english', c0[slot].rate, 1.0       # taken back by fit
                count[kind] = count.get(kind, 0) + 1
                lines.append('%d\t%d\t%s\t%d\t%.2f\t%d\t%.3f\t%.3f\n' % (
                    q, slot, kind, rate, 20 * math.log10(gain), c1[slot].rate, len(c1[slot].pcm) / 2 / c1[slot].rate,
                    len(c0[slot].pcm) / 2 / c0[slot].rate))
    return lines, count


# ------------------------------------------------------------------------------------------------- checks
def cmd_selftest(a):
    idx, data, stock = load_bank(a.pc_se)
    slots = 0
    for q in range(PAIRS):
        clips = parse_pair(stock[2 * q], stock[2 * q + 1])
        if q not in VOICE_PAIRS:
            continue            # effects are never rebuilt
        slots += len(clips)
        if build_pair(stock[2 * q], stock[2 * q + 1], {}) != (stock[2 * q], stock[2 * q + 1]):
            raise SystemExit('pair %d does not rebuild to the same bytes' % q)
    if build_bank(stock) != (idx, data):
        raise SystemExit('the bank does not rebuild to the same bytes')
    print('ok: 67 pairs parsed; the voice pairs 13-66 (%d clips) and the bank rebuild byte-identical' % slots)
    return 0


def similarity(a, b):
    """Envelope correlation over small lags, the shorter clip padded with silence."""
    n = max(len(a), len(b))
    return V.best_lag_corr(a + [0.0] * (n - len(a)), b + [0.0] * (n - len(b)), 4)


def cmd_prove(a):
    _, _, stock = load_bank(a.pc_se)
    us, jp = Linkse(a.us), Linkse(a.jp_ps2) if a.jp_ps2 else None
    total = good = 0
    for q in list(OFFICERS) + list(GENERIC) + list(SOLDIERS):
        b, cues = pc_to_ps2(q)
        pc = {s: V.envelope(array.array('h', c.pcm), c.rate, .01)
              for s, c in parse_pair(stock[2 * q], stock[2 * q + 1]).items()}
        bad = []
        for slot, cue in cues.items():
            adpcm, rate, vol = us.bank(b)[cue]
            if vol != US_VOLUME[b][cue]:
                raise SystemExit('US_VOLUME[%d][%d] is %d, the disc has %d' % (b, cue, US_VOLUME[b][cue], vol))
            e = V.envelope(V.decode_psx(adpcm), rate, .01)
            r = {s: similarity(e, x) for s, x in pc.items()}
            total += 1
            if r[slot] > .97:
                good += 1
            else:
                best = max(r, key=r.get)
                bad.append('slot %d r %.2f (best: slot %d, %.2f)' % (slot, r[slot], best, r[best]))
        if bad:
            print('  pair %d / PS2 bank %d: %s' % (q, b, '; '.join(bad)))
        if jp and len(jp.bank(b)) != len(us.bank(b)):
            print('  PS2 bank %d: %d cues on the US disc, %d on the Japanese one' %
                  (b, len(us.bank(b)), len(jp.bank(b))))
    print('%d of %d PC clips are the US PS2 clip of the same cue (envelope r > 0.97)' % (good, total))
    return 0


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('build')
    p.add_argument('--pc-se', default=PC_SE)
    p.add_argument('--jp-pc')
    p.add_argument('--jp-ps2')
    p.add_argument('--ffmpeg')
    p.add_argument('--jobs', type=int, default=2)
    p.add_argument('--repeat-cues', action='store_true',
                   help='generic officers and soldiers: also fill the slots the disc answers with a clip it already '
                   'used for another slot (as the PS2 game does), instead of keeping the English clip there')
    p.add_argument('--out', required=True)
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser('english')
    p.add_argument('--pc-se', default=PC_SE)
    p.add_argument('--us', default=US_LINKSE)
    p.add_argument('--ffmpeg', required=True)
    p.add_argument('--out', required=True)
    p.set_defaults(fn=cmd_english)
    p = sub.add_parser('selftest')
    p.add_argument('--pc-se', default=PC_SE)
    p.set_defaults(fn=cmd_selftest)
    p = sub.add_parser('prove')
    p.add_argument('--pc-se', default=PC_SE)
    p.add_argument('--us', default=US_LINKSE)
    p.add_argument('--jp-ps2')
    p.set_defaults(fn=cmd_prove)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
