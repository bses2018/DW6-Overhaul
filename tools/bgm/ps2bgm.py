"""PS2 battle music (LINKBGM.IDX/BIN): list, decode to WAV with loop points, compare with the PC streams.

Formats (docs/re/stages.md, "Porting the PS2 tracks"):
  LINKBGM.IDX  "SM4L", u32 count (43), u32 total sectors (143300), u32 0,
               then {u32 sector, u32 sectors, u32 bytes, u32 0}[count]. Entry k = BGM track k.
  LINKBGM.BIN  each track at sector*0x800: a 0x800-byte header
                 u32 data offset (0x800), u32 rate (48000), u32 channels (2), u32 interleave (0x10),
                 u32 end frame, u32 loop frame (1 = no loop), rest zero
               then PS-ADPCM, stereo interleaved every 0x10 bytes (one 16-byte frame L, one R).
               No frame carries a loop/end flag; the loop lives only in the header. Frame indices
               count 16-byte frames per channel from the start of the data, frame 0 is all zero.
  PCM convention used here (matches the PC streams 0-39 to within 13 samples of loop length):
    samples = frames 1 .. end-1 of each channel  -> (end - 1) * 28 samples
    loop    = [(loop - 1) * 28, end of stream)      (no loop when loop frame == 1)

usage (python -I tools/bgm/ps2bgm.py CMD ...):
  list                                  table of all tracks (rate, loop, length)
  wav ID... [--out DIR]                 decode to 16-bit stereo WAV with a 'smpl' loop chunk
                                        (default DIR extracted/port/bgm/wav)
  compare ID... --ffmpeg EXE            decode PS2 track and PC stream ID (< 40), report lag, envelope
                                        correlation, channel order and RMS ratio
Pure Python (no numpy). A 3-minute track takes roughly a minute to decode.
"""
import argparse
import array
import math
import os
import struct
import subprocess
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PS2_IDX = os.path.join(ROOT, 'extracted', 'ps2_disc', 'LINKBGM.IDX')
PS2_BIN = os.path.join(ROOT, 'extracted', 'ps2_disc', 'LINKBGM.BIN')
GAME = os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC')   # the PC game folder (read only)
PC_G1L = os.path.join(GAME, 'bgm', 'BGMLink.g1l')
OUT_DIR = os.path.join(ROOT, 'extracted', 'port', 'bgm', 'wav')
SECTOR = 0x800
FRAME = 16
SPF = 28  # samples per frame

# Gallery names (PS2 ELF 0x378E70) for the three PS2-only tracks.
NAMES = {40: 'Battle of Tong Gate', 41: 'Battle of Ru Xu Kou', 42: 'Battle of Jie Ting'}

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


# ---------------------------------------------------------------- container

def read_index(path=PS2_IDX):
    d = open(path, 'rb').read()
    magic, count, total, zero = struct.unpack_from('<4sIII', d, 0)
    if magic != b'SM4L':
        raise ValueError('LINKBGM.IDX: bad magic %r' % magic)
    return [struct.unpack_from('<IIII', d, 16 + 16 * i) for i in range(count)]


class Track:
    def __init__(self, k, entries=None, f=None):
        entries = entries or read_index()
        sec, nsec, size, _ = entries[k]
        own = f is None
        f = f or open(PS2_BIN, 'rb')
        f.seek(sec * SECTOR)
        self.raw = f.read(size)
        if own:
            f.close()
        (self.data_off, self.rate, self.channels, self.interleave,
         self.end_frame, self.loop_frame) = struct.unpack_from('<6I', self.raw, 0)
        if self.data_off != 0x800 or self.channels != 2 or self.interleave != 0x10:
            raise ValueError('track %d: unexpected header %r' % (k, self.raw[:24].hex()))
        self.id = k
        self.frames_per_channel = (size - self.data_off) // FRAME // self.channels
        if not (1 <= self.loop_frame < self.end_frame <= self.frames_per_channel):
            raise ValueError('track %d: loop/end out of range' % k)

    @property
    def loops(self):
        return self.loop_frame > 1

    @property
    def samples(self):  # per channel, after dropping frame 0 and cutting at the end frame
        return (self.end_frame - 1) * SPF

    @property
    def loop_start(self):  # sample index in the cut PCM, None when the track does not loop
        return (self.loop_frame - 1) * SPF if self.loops else None

    def channel_bytes(self, ch):
        """Frames 1 .. end-1 of one channel as contiguous mono PS-ADPCM."""
        body = memoryview(self.raw)[self.data_off:]
        step = FRAME * self.channels
        base = ch * FRAME
        return b''.join(body[base + i * step: base + i * step + FRAME] for i in range(1, self.end_frame))

    def pcm(self):
        """(left, right) as array('h'), each self.samples long."""
        out = []
        for ch in range(self.channels):
            out.append(decode_psx(self.channel_bytes(ch), self.channel_state(ch)))
        return out[0], out[1]

    def channel_state(self, ch):
        # frame 0 is all zero (checked here), so the predictor history entering frame 1 is (0, 0).
        z = self.raw[self.data_off + ch * FRAME: self.data_off + ch * FRAME + FRAME]
        if any(z):
            raise ValueError('track %d ch %d: frame 0 is not silent' % (self.id, ch))
        return (0, 0)


# ---------------------------------------------------------------- PS-ADPCM

def _nibble_tables():
    t = []
    for shift in range(16):
        lo = []
        hi = []
        for b in range(256):
            vals = []
            for nib in (b & 0x0F, b >> 4):
                s = nib - 16 if nib >= 8 else nib
                vals.append((s << 12) >> shift if shift <= 12 else 0)
            lo.append(vals[0])
            hi.append(vals[1])
        t.append((lo, hi))
    return t


_NIB = _nibble_tables()


def decode_psx(data, state=(0, 0)):
    """Mono PS-ADPCM (no flags honoured) -> array('h')."""
    s1, s2 = state
    out = array.array('h', bytes(2 * (len(data) // FRAME) * SPF))
    o = 0
    for f in range(0, len(data) - FRAME + 1, FRAME):
        hdr = data[f]
        shift, pred = hdr & 0x0F, hdr >> 4
        c1, c2 = COEF[pred] if pred <= 4 else (0, 0)
        lo, hi = _NIB[shift]
        for b in data[f + 2:f + FRAME]:
            s = lo[b] + ((s1 * c1 + s2 * c2 + 32) >> 6)
            if s < -32768:
                s = -32768
            elif s > 32767:
                s = 32767
            out[o] = s
            s2 = s1
            s1 = s
            s = hi[b] + ((s1 * c1 + s2 * c2 + 32) >> 6)
            if s < -32768:
                s = -32768
            elif s > 32767:
                s = 32767
            out[o + 1] = s
            s2 = s1
            s1 = s
            o += 2
    return out


def interleave(left, right):
    st = array.array('h', bytes(4 * len(left)))
    st[0::2] = left
    st[1::2] = right
    return st


# ---------------------------------------------------------------- WAV

def write_wav(path, stereo, rate, loop_start=None, loop_end=None):
    """16-bit stereo PCM WAV; a 'smpl' chunk carries the loop (end inclusive) when given."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if sys.byteorder != 'little':
        stereo = array.array('h', stereo)
        stereo.byteswap()
    data = stereo.tobytes()
    fmt = struct.pack('<HHIIHH', 1, 2, rate, rate * 4, 4, 16)
    chunks = [b'fmt ' + struct.pack('<I', len(fmt)) + fmt]
    if loop_start is not None:
        smpl = struct.pack('<9I', 0, 0, round(1e9 / rate), 60, 0, 0, 0, 1, 0)
        smpl += struct.pack('<6I', 0, 0, loop_start, loop_end, 0, 0)
        chunks.append(b'smpl' + struct.pack('<I', len(smpl)) + smpl)
    chunks.append(b'data' + struct.pack('<I', len(data)) + data)
    body = b'WAVE' + b''.join(chunks)
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', len(body)) + body)


def read_wav(path):
    """-> (rate, channels, array('h') interleaved, loop_start or None, loop_end or None)."""
    d = open(path, 'rb').read()
    if d[:4] != b'RIFF' or d[8:12] != b'WAVE':
        raise ValueError('%s: not a WAV' % path)
    p = 12
    rate = ch = None
    pcm = None
    ls = le = None
    while p + 8 <= len(d):
        cid, n = d[p:p + 4], struct.unpack_from('<I', d, p + 4)[0]
        c = d[p + 8:p + 8 + n]
        if cid == b'fmt ':
            tag, ch, rate, _, _, bits = struct.unpack_from('<HHIIHH', c, 0)
            if tag != 1 or bits != 16:
                raise ValueError('%s: need 16-bit PCM' % path)
        elif cid == b'data':
            pcm = array.array('h')
            pcm.frombytes(c)
            if sys.byteorder != 'little':
                pcm.byteswap()
        elif cid == b'smpl' and struct.unpack_from('<I', c, 28)[0] >= 1:
            ls, le = struct.unpack_from('<II', c, 36 + 8)
        p += 8 + n + (n & 1)
    return rate, ch, pcm, ls, le


def wav_name(k):
    return 'bgm%02d.wav' % k


# ---------------------------------------------------------------- PC side (for compare)

def pc_stream(k, path=PC_G1L):
    """(KOVS loop start, plain Ogg bytes) of PC stream k."""
    with open(path, 'rb') as f:
        hdr = f.read(0x18)
        count = struct.unpack_from('<I', hdr, 0x14)[0]
        f.seek(0x18 + 4 * k)
        off = struct.unpack('<I', f.read(4))[0]
        f.seek(off)
        kh = f.read(0x20)
        size, loop = struct.unpack_from('<II', kh, 4)
        ogg = bytearray(f.read(size))
    for j in range(min(0x100, len(ogg))):
        ogg[j] ^= j
    return loop, bytes(ogg)


def ff_decode_stereo(ffmpeg, ogg):
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'ogg', '-i', 'pipe:0',
           '-f', 's16le', '-ac', '2', '-ar', '48000', 'pipe:1']
    r = subprocess.run(cmd, input=ogg, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg decode failed: %s' % r.stderr.decode(errors='replace')[-400:])
    a = array.array('h')
    a.frombytes(r.stdout[:len(r.stdout) // 2 * 2])
    if sys.byteorder != 'little':
        a.byteswap()
    return a


def envelope(x, win):
    return [math.sqrt(sum(v * v for v in x[i:i + win]) / win) for i in range(0, len(x) - win + 1, win)]


def corr(a, b):
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va == 0 or vb == 0:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def best_lag(ps2, pc, lo, hi, n=48000 * 4, start=48000):
    """Lag L (pc[i] ~ ps2[i + L]) maximising sample correlation over n samples after `start`."""
    best = (-2.0, 0)
    seg_pc = pc[start:start + n]
    for lag in range(lo, hi + 1):
        if start + lag < 0:
            continue
        c = corr(seg_pc, ps2[start + lag:start + lag + n])
        if c > best[0]:
            best = (c, lag)
    return best


def rms(x):
    return math.sqrt(sum(v * v for v in x) / max(1, len(x)))


# ---------------------------------------------------------------- commands

def cmd_list(a):
    ents = read_index()
    with open(PS2_BIN, 'rb') as f:
        print('id  sector  bytes     rate  ch  end_fr  loop_fr  samples   length   loop_start  loop_len   name')
        for k in range(len(ents)):
            t = Track(k, ents, f)
            ls = t.loop_start
            print('%2d %7d %9d %6d %3d %7d %7d %9d %7.2fs %11s %9s   %s' % (
                k, ents[k][0], ents[k][2], t.rate, t.channels, t.end_frame, t.loop_frame, t.samples,
                t.samples / t.rate, ls if ls is not None else '-',
                (t.samples - ls) if ls is not None else '-', NAMES.get(k, '')))


def cmd_wav(a):
    ents = read_index()
    out = a.out or OUT_DIR
    with open(PS2_BIN, 'rb') as f:
        for k in a.ids:
            t = Track(k, ents, f)
            left, right = t.pcm()
            st = interleave(left, right)
            path = os.path.join(out, wav_name(k))
            ls = t.loop_start
            write_wav(path, st, t.rate, ls, t.samples - 1 if ls is not None else None)
            print('%s  %d Hz stereo  %d samples (%.3f s)  loop %s..%d  rms L %.0f R %.0f' % (
                path, t.rate, t.samples, t.samples / t.rate, ls if ls is not None else 'none',
                t.samples - 1, rms(left), rms(right)))


def cmd_compare(a):
    ents = read_index()
    with open(PS2_BIN, 'rb') as f:
        for k in a.ids:
            if k >= 40:
                print('%d: no PC stream' % k)
                continue
            t = Track(k, ents, f)
            left, right = t.pcm()
            loop, ogg = pc_stream(k)
            pc = ff_decode_stereo(a.ffmpeg, ogg)
            pl, pr = pc[0::2], pc[1::2]
            # The PC stream starts later than the PS2 one: pc[i] ~ ps2[i + lag], lag >= 0.
            # Coarse lag from 10 ms envelopes, then sample-exact.
            win = 480
            el, epl = envelope(left[:48000 * 40], win), envelope(pl[:48000 * 40], win)
            cbest = max((corr(epl[:2000], el[s:s + 2000]), s) for s in range(0, 40))
            lag0 = cbest[1] * win
            c, lag = best_lag(left, pl, lag0 - win, lag0 + win)
            cr, lagr = best_lag(right, pr, lag - 2, lag + 2)
            cx, _ = best_lag(right, pl, lag, lag)
            ps2_loop = t.loop_start
            exp_loop = (ps2_loop - lag) if ps2_loop is not None else 0
            n = min(len(pl), len(left) - lag)
            print('track %2d: lag %d (L r=%.4f, R lag %d r=%.4f, L/R swapped r=%.4f)' % (k, lag, c, lagr, cr, cx))
            print('          PS2 samples %d -> expected PC length %d, PC length %d (diff %+d)' % (
                t.samples, t.samples - lag, len(pl), len(pl) - (t.samples - lag)))
            print('          PS2 loop -> expected KOVS loop %d, PC KOVS loop %d (diff %+d)' % (
                exp_loop, loop, loop - exp_loop))
            print('          RMS PC/PS2  L %.4f  R %.4f' % (rms(pl[:n]) / max(1, rms(left[lag:lag + n])),
                                                        rms(pr[:n]) / max(1, rms(right[lag:lag + n]))))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    p = sub.add_parser('wav')
    p.add_argument('ids', type=int, nargs='+')
    p.add_argument('--out')
    p = sub.add_parser('compare')
    p.add_argument('ids', type=int, nargs='+')
    p.add_argument('--ffmpeg', required=True)
    a = ap.parse_args()
    {'list': cmd_list, 'wav': cmd_wav, 'compare': cmd_compare}[a.cmd](a)


if __name__ == '__main__':
    main()
