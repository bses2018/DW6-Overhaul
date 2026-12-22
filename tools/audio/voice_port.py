"""Port PS2 battle-dialogue voice clips (LINKVOI) into the PC voice bank (voice.bin/voiceidx.bin).

Formats (docs/re/voices.md):
  PC  sound/voice/voiceidx.bin (LINKDATA entry 3): u32 count, u32 0, {u32 offset, u32 size}[count],
      zero-padded to 16. sound/voice/voice.bin (entry 1571): clips at 16-aligned offsets, zero gaps,
      file padded to 16. Clip = KOVS: "KOVS", u32 ogg_size, 0x18 zero bytes, then an Ogg Vorbis
      stream whose first 0x100 bytes are XORed with their index. 48 kHz mono, libvorbis ~70 kbit/s.
  PS2 LINKVOI.IDX: "LNKV", u32 count (4601), u32 total sectors, u32 ?, then
      {u32 sector, u32 sectors, u32 bytes, u32 rate}[count]; LINKVOI.BIN holds raw mono PS-ADPCM
      (16-byte frames, 28 samples) at sector*0x800. PS2 voice id N = LNKV entry N.

Id rule (the exe rejects ids >= 4016 unless the DLL patch in voices.md is applied):
  PS2 id < 3677          -> same PC id (same line; 64 of these ids are different takes/edits, PC clip kept)
  PS2 id 3677..4600      -> PC id = PS2 id + 340  (4017..4940; PC ids 3677..4015 hold other audio)
  PC id 4016             -> 0.1 s of silence: "@04016" is a silent tag with or without the patch
                            (unpatched: rejected by the bound; patched: plays silence)

usage (python -I tools/audio/voice_port.py CMD ...):
  map ID...                       print the PC id for PS2 ids
  audit                           PS2 scenario voice usage vs the PC bank
  ps2wav ID [--out F]             decode one PS2 clip to WAV (22050 Hz)
  pcclip ID [--out F.ogg]         extract one PC clip as plain Ogg Vorbis
  selftest --ffmpeg EXE           container / KOVS / decoder / encoder round-trip checks
  build --ffmpeg EXE [--jobs N] [--gain G|auto] [--out DIR]
                                  write DIR/mods/sound/voice/{voice.bin,voiceidx.bin} + voice_map.tsv
  narration [--out DIR]           DIR/narration_voice_map.tsv: Musou narration pages of the PS2 rows
                                  -> PC voice ids (LNKV 4325 + PS2 page; already in the built bank)
  jpbank [--jp DIR] [--en DIR] [--out DIR] [--tail used|all] [--extracted DIR] [--pc-only]
                                  Japanese bank: JP PC clips for ids 0..4015 + the built English bank's
                                  clips 4016+ -> DIR/mods/sound/voice_jp/{voice.bin,voiceidx.bin}.
                                  --tail used (default) keeps only the tail ids the PS2 scenarios tag,
                                  plus the narration 4869..4940; the rest point at the silent clip 4016.
                                  --pc-only: no PS2 disc. --en is the stock PC bank (4016 clips, default
                                  extracted/pc/sound/voice), and the bank has the 4016 PC ids only
Writes only under extracted/port/audio unless --out is given.
"""
import argparse
import concurrent.futures as cf
import hashlib
import io
import math
import os
import re
import struct
import subprocess
import sys
import threading
import wave

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PC_IDX = os.path.join(ROOT, 'extracted', 'pc', 'sound', 'voice', 'voiceidx.bin')
PC_BIN = os.path.join(ROOT, 'extracted', 'pc', 'sound', 'voice', 'voice.bin')
PS2_IDX = os.path.join(ROOT, 'extracted', 'ps2_disc', 'LINKVOI.IDX')
PS2_BIN = os.path.join(ROOT, 'extracted', 'ps2_disc', 'LINKVOI.BIN')
OUT_DIR = os.path.join(ROOT, 'extracted', 'port', 'audio')
JP_DIR = os.path.join(ROOT, 'extracted', 'jp_pc', 'voice')     # voiceidx_jp.bin, voice_jp.bin (voices.md, last section)

PC_COUNT = 4016          # voiceidx count; exe bound 0xfb0
PS2_TAIL = 3677          # first PS2 id whose audio differs from the PC clip with the same id
PC_SILENT = PC_COUNT        # 4016: reserved silent clip
ID_SHIFT = PC_SILENT + 1 - PS2_TAIL   # 340
CLIP_MAX = 0x4EF84       # per-channel read buffer (FUN_0059e8e0)
SECTOR = 0x800

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def ps2_to_pc_id(ps2_id):
    return ps2_id if ps2_id < PS2_TAIL else ps2_id + ID_SHIFT


# ---------------------------------------------------------------- PC bank

def read_pc_index(path=PC_IDX):
    d = open(path, 'rb').read()
    n = struct.unpack_from('<I', d, 0)[0]
    return [struct.unpack_from('<II', d, 8 + 8 * i) for i in range(n)], d


def build_index(entries):
    out = bytearray(struct.pack('<II', len(entries), 0))
    for off, size in entries:
        out += struct.pack('<II', off, size)
    out += b'\0' * (-len(out) % 16)
    return bytes(out)


def kovs_unwrap(clip):
    if clip[:4] != b'KOVS':
        raise ValueError('not a KOVS clip')
    size = struct.unpack_from('<I', clip, 4)[0]
    if size + 0x20 != len(clip):
        raise ValueError('KOVS size field %d + 0x20 != clip size %d' % (size, len(clip)))
    if any(clip[8:0x20]):
        raise ValueError('KOVS header bytes 8..0x1f not zero')
    body = bytearray(clip[0x20:])
    for k in range(min(0x100, len(body))):
        body[k] ^= k
    if body[:4] != b'OggS':
        raise ValueError('KOVS body is not Ogg after unXOR')
    return bytes(body)


def kovs_wrap(ogg):
    if ogg[:4] != b'OggS':
        raise ValueError('not an Ogg stream')
    body = bytearray(ogg)
    for k in range(min(0x100, len(body))):
        body[k] ^= k
    return b'KOVS' + struct.pack('<I', len(ogg)) + b'\0' * 0x18 + bytes(body)


def ogg_info(ogg):
    """(rate, channels, nominal bitrate, last granule) of a Vorbis-in-Ogg stream."""
    p = ogg.find(b'\x01vorbis')
    ver, ch, rate, bmax, bnom, bmin = struct.unpack_from('<IBIiii', ogg, p + 7)
    q = ogg.rfind(b'OggS')
    gran = struct.unpack_from('<q', ogg, q + 6)[0]
    return rate, ch, bnom, gran


class PCBank:
    def __init__(self):
        self.entries, self.raw_idx = read_pc_index()
        self.f = open(PC_BIN, 'rb')
        self.lock = threading.Lock()    # one file object: seek + read must not interleave across threads

    def clip(self, i):
        off, size = self.entries[i]
        with self.lock:
            self.f.seek(off)
            return self.f.read(size)


# ---------------------------------------------------------------- PS2 bank

def read_ps2_index(path=PS2_IDX):
    d = open(path, 'rb').read()
    if d[:4] != b'LNKV':
        raise ValueError('LINKVOI.IDX: bad magic')
    n = struct.unpack_from('<I', d, 4)[0]
    return [struct.unpack_from('<IIII', d, 16 + 16 * i) for i in range(n)]


class PS2Bank:
    def __init__(self):
        self.entries = read_ps2_index()
        self.f = open(PS2_BIN, 'rb')
        # build's job() reads clips from --jobs threads through this one file object. Without the lock a seek and
        # read could interleave with another thread's, and a clip got another clip's bytes (until 2026-12-22 the
        # PS2 tail of voice.bin differed from run to run).
        self.lock = threading.Lock()

    def raw(self, i):
        sec, nsec, size, rate = self.entries[i]
        with self.lock:
            self.f.seek(sec * SECTOR)
            return self.f.read(size), rate

    def duration(self, i):
        sec, nsec, size, rate = self.entries[i]
        return size // 16 * 28 / rate if rate else 0.0

    def pcm(self, i):
        data, rate = self.raw(i)
        return decode_psx(data), rate


def decode_psx(data):
    """Mono PS-ADPCM -> list of int16. Stops at the end flag (bit 0 of byte 1)."""
    s1 = s2 = 0
    out = []
    ap = out.append
    for f in range(0, len(data) - 15, 16):
        hdr = data[f]
        flag = data[f + 1]
        if flag == 7:
            break
        shift, pred = hdr & 0x0F, (hdr >> 4) & 0x0F
        c1, c2 = COEF[pred] if pred <= 4 else (0, 0)
        for b in data[f + 2:f + 16]:
            for nib in (b & 0x0F, b >> 4):
                s = nib - 16 if nib >= 8 else nib
                s = (s << 12) >> shift if shift <= 12 else 0
                s += (s1 * c1 + s2 * c2 + 32) >> 6
                if s < -32768:
                    s = -32768
                elif s > 32767:
                    s = 32767
                ap(s)
                s2, s1 = s1, s
        if flag & 1:
            break
    return out


def write_wav(path, pcm, rate):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack('<%dh' % len(pcm), *pcm))


# ---------------------------------------------------------------- ffmpeg

def ff_encode(ffmpeg, pcm, rate, gain=1.0, bitrate='70k'):
    """int16 mono PCM -> Ogg Vorbis 48 kHz mono bytes."""
    af = 'aresample=48000:resampler=soxr'
    if abs(gain - 1.0) > 1e-6:
        af += ',volume=%.4f' % gain
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(rate), '-ac', '1',
           '-i', 'pipe:0', '-af', af, '-ac', '1', '-c:a', 'libvorbis', '-b:a', bitrate,
           '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', '-f', 'ogg', 'pipe:1']
    r = subprocess.run(cmd, input=struct.pack('<%dh' % len(pcm), *pcm), capture_output=True)
    if r.returncode != 0 or r.stdout[:4] != b'OggS':
        raise RuntimeError('ffmpeg encode failed: %s' % r.stderr.decode(errors='replace')[-400:])
    return r.stdout


def ff_decode(ffmpeg, ogg, rate):
    """Ogg Vorbis bytes -> int16 mono PCM at `rate`."""
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'ogg', '-i', 'pipe:0',
           '-ac', '1', '-ar', str(rate), '-af', 'aresample=resampler=soxr', '-f', 's16le', 'pipe:1']
    r = subprocess.run(cmd, input=ogg, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg decode failed: %s' % r.stderr.decode(errors='replace')[-400:])
    b = r.stdout[:len(r.stdout) // 2 * 2]
    return list(struct.unpack('<%dh' % (len(b) // 2), b))


# ---------------------------------------------------------------- signal helpers

def envelope(pcm, rate, win_s=0.02):
    w = max(1, int(rate * win_s))
    return [(sum(x * x for x in pcm[i:i + w]) / w) ** 0.5 for i in range(0, len(pcm) - w + 1, w)]


def corr(a, b):
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sa = sum((x - ma) ** 2 for x in a) ** 0.5
    sb = sum((y - mb) ** 2 for y in b) ** 0.5
    return sab / (sa * sb) if sa and sb else 0.0


def best_lag_corr(a, b, maxlag=5):
    return max(corr(a[l:], b) if l >= 0 else corr(a, b[-l:]) for l in range(-maxlag, maxlag + 1))


def rms(pcm):
    return (sum(x * x for x in pcm) / len(pcm)) ** 0.5 if pcm else 0.0


# ---------------------------------------------------------------- scenario usage

def scenario_voice_usage():
    """PS2 and PC sec-8 voice tags: ({id: set(text)} PC, {id: set(text)} PS2, PS2 tagged-line count)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scenario'))
    import scnfmt as F

    def norm(b):
        return re.sub(rb'\s+', b' ', b).strip()
    pc, ps2 = {}, {}
    lines = {'same id+text': 0, 'PC id, other text': 0, 'id not used by PC': 0}
    for s in range(50):
        for t in F.parse_strtab(F.split(F.load_pc(s))[8]):
            m = re.search(rb'@(\d{5})$', t)
            if m:
                pc.setdefault(int(m.group(1)), set()).add(norm(t[:m.start()]))
    for s in range(63):
        for t in F.parse_strtab(F.split(F.load_ps2(s))[8]):
            m = re.search(rb'@(\d{5})$', t)
            if m:
                v, body = int(m.group(1)), norm(t[:m.start()])
                ps2.setdefault(v, set()).add(body)
                lines['same id+text' if v in pc and body in pc[v] else
                      'PC id, other text' if v in pc else 'id not used by PC'] += 1
    return pc, ps2, lines


# ---------------------------------------------------------------- commands

def cmd_map(a):
    for i in a.ids:
        print(i, ps2_to_pc_id(i))


def cmd_audit(a):
    pc, ps2, lines = scenario_voice_usage()
    pcb, p2 = PCBank(), PS2Bank()
    only = sorted(i for i in ps2 if not (i in pc and ps2[i] & pc[i]))
    pairs = sum(len(ps2[i] - pc.get(i, set())) for i in only)
    print('PS2 scenarios: %d tagged lines, %d distinct ids (%d..%d)'
          % (sum(lines.values()), len(ps2), min(ps2), max(ps2)))
    print('  lines: %s' % ', '.join('%s %d' % kv for kv in lines.items()))
    print('PS2 ids with no PC line of the same text: %d ids (%d of them PC ids with other text: %s), '
          '%d (id,text) pairs' % (len(only), len([i for i in only if i in pc]),
                                  [i for i in only if i in pc], pairs))
    low = [i for i in only if i < PS2_TAIL]
    tail = [i for i in only if i >= PS2_TAIL]
    print('  below %d (keep id): %d; %d and up (need port): %d, max %d -> PC %d'
          % (PS2_TAIL, len(low), PS2_TAIL, len(tail), max(tail), ps2_to_pc_id(max(tail))))
    bad = []
    for i in low:
        r, c, b, g = ogg_info(kovs_unwrap(pcb.clip(i)))
        if abs(g / r - p2.duration(i)) > 0.05:
            bad.append(i)
    print('  low ids whose PC and PS2 clip durations differ by > 50 ms: %s' % (bad or 'none'))
    mism = []
    for i in range(PS2_TAIL):
        r, c, b, g = ogg_info(kovs_unwrap(pcb.clip(i)))
        if abs(g / r - p2.duration(i)) > 0.05:
            mism.append(i)
    used = sorted(set(mism) & set(ps2))
    print('  ids < %d whose PC/PS2 durations differ: %d; used by PS2 scenarios: %s' % (PS2_TAIL, len(mism), used or 'none'))
    print('PS2 tail ids used by PS2 scenarios: %d of %d' % (len([i for i in ps2 if i >= PS2_TAIL]), len(p2.entries) - PS2_TAIL))

    def sec_per_char(ids):
        r = sorted(p2.duration(i) / max(1, len(next(iter(ps2[i])))) for i in ids)
        return r[len(r) // 2]
    shared = [i for i in ps2 if i in pc and ps2[i] & pc[i]]
    print('median PS2 seconds per text character: shared lines %.4f, tail lines %.4f (rate/mono sanity check)'
          % (sec_per_char(shared), sec_per_char([i for i in ps2 if i >= PS2_TAIL])))


def cmd_ps2wav(a):
    p2 = PS2Bank()
    pcm, rate = p2.pcm(a.id)
    out = a.out or os.path.join(OUT_DIR, 'ps2_voice_%05d.wav' % a.id)
    write_wav(out, pcm, rate)
    print('%s: %d samples @ %d Hz (%.2f s)' % (out, len(pcm), rate, len(pcm) / rate))


def cmd_pcclip(a):
    ogg = kovs_unwrap(PCBank().clip(a.id))
    out = a.out or os.path.join(OUT_DIR, 'pc_voice_%05d.ogg' % a.id)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, 'wb').write(ogg)
    r, c, b, g = ogg_info(ogg)
    print('%s: %d Hz, %d ch, nominal %d bit/s, %.2f s' % (out, r, c, b, g / r))


def cmd_selftest(a):
    pcb, p2 = PCBank(), PS2Bank()
    ok = True

    # 1. container rebuild with zero additions is byte-identical
    idx2 = build_index(pcb.entries)
    h = hashlib.sha1()
    pos = 0
    for i, (off, size) in enumerate(pcb.entries):
        if off < pos:
            raise SystemExit('clips overlap at %d' % i)
        h.update(b'\0' * (off - pos))
        clip = pcb.clip(i)
        # 2. KOVS unwrap/wrap identity + header rules, for every clip
        ogg = kovs_unwrap(clip)
        if kovs_wrap(ogg) != clip:
            print('FAIL KOVS rewrap differs at clip', i)
            ok = False
        if size > CLIP_MAX:
            print('FAIL clip %d larger than the read buffer' % i)
            ok = False
        h.update(clip)
        pos = off + size
    h.update(b'\0' * (-pos % 16))
    orig = hashlib.sha1()
    with open(PC_BIN, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            orig.update(chunk)
    same_bin = h.digest() == orig.digest()
    same_idx = idx2 == pcb.raw_idx
    print('container: voiceidx rebuild identical=%s, voice.bin rebuild identical=%s; '
          'KOVS unwrap->wrap identical for all %d clips=%s' % (same_idx, same_bin, len(pcb.entries), ok))
    ok = ok and same_bin and same_idx
    if not (all(off % 16 == 0 for off, _ in pcb.entries)):
        print('FAIL offsets not 16-aligned')
        ok = False

    if not a.ffmpeg:
        print('no --ffmpeg: codec checks skipped')
        return ok

    # 3. PS2 decoder + id mapping: envelope correlation PS2 vs PC for shared ids, +-1 control
    ids = [5, 99, 133, 501 - 1, 1000, 1500, 2000, 2500, 3000, 3182, 3400, 3600, 3676]
    same, ctrl, ratios = [], [], []
    for i in ids:
        pc_pcm = ff_decode(a.ffmpeg, kovs_unwrap(pcb.clip(i)), 22050)
        e_pc = envelope(pc_pcm, 22050)
        ps_pcm, rate = p2.pcm(i)
        same.append(best_lag_corr(envelope(ps_pcm, rate), e_pc))
        ctrl.append(best_lag_corr(envelope(p2.pcm(i + 1)[0], rate), e_pc))
        ratios.append(rms(pc_pcm) / max(1.0, rms(ps_pcm)))
    print('decoder/mapping: envelope r same id: %s' % ' '.join('%.2f' % x for x in same))
    print('                 envelope r id+1   : %s' % ' '.join('%.2f' % x for x in ctrl))
    ratios.sort()
    print('loudness PC/PS2 RMS ratio: median %.3f (min %.3f max %.3f)' % (ratios[len(ratios) // 2], ratios[0], ratios[-1]))
    if min(same) < 0.8 or max(ctrl) > min(same):
        print('FAIL decoder/mapping check')
        ok = False

    # 4. encoder round trip on a known PC clip: decode -> encode -> KOVS -> unwrap -> decode
    i = 1
    ogg = kovs_unwrap(pcb.clip(i))
    src = ff_decode(a.ffmpeg, ogg, 48000)
    ogg2 = ff_encode(a.ffmpeg, src, 48000)
    k = kovs_wrap(ogg2)
    back = kovs_unwrap(k)
    r, c, b, g = ogg_info(back)
    dec = ff_decode(a.ffmpeg, back, 48000)
    n = min(len(src), len(dec))
    err = sum((x - y) ** 2 for x, y in zip(src[:n], dec[:n]))
    snr = 10 * __import__('math').log10(sum(x * x for x in src[:n]) / max(1, err))
    print('encoder round trip (PC clip %d): %d Hz %d ch nominal %d, %d -> %d samples (granule %d), '
          'sample r=%.4f, SNR %.1f dB, KOVS %d bytes (orig %d)'
          % (i, r, c, b, len(src), len(dec), g, corr(src[:n], dec[:n]), snr, len(k), len(pcb.clip(i))))
    if r != 48000 or c != 1 or abs(len(dec) - len(src)) > 64 or corr(src[:n], dec[:n]) < 0.98:
        print('FAIL encoder round trip')
        ok = False

    # 5. PS2 clip through the full pipeline
    j = a.sample
    ps_pcm, rate = p2.pcm(j)
    k = kovs_wrap(ff_encode(a.ffmpeg, ps_pcm, rate))
    dec = ff_decode(a.ffmpeg, kovs_unwrap(k), rate)
    n = min(len(ps_pcm), len(dec))
    print('PS2 clip %d -> KOVS %d bytes, %.2f s -> %.2f s, sample r=%.4f'
          % (j, len(k), len(ps_pcm) / rate, len(dec) / rate, corr(ps_pcm[:n], dec[:n])))
    write_wav(os.path.join(OUT_DIR, 'ps2_voice_%05d.wav' % j), ps_pcm, rate)
    write_wav(os.path.join(OUT_DIR, 'ps2_voice_%05d_as_pc_kovs.wav' % j), ff_decode(a.ffmpeg, kovs_unwrap(k), 48000), 48000)
    print('wrote %s and the KOVS-round-tripped 48 kHz version' % os.path.join(OUT_DIR, 'ps2_voice_%05d.wav' % j))
    print('SELFTEST', 'OK' if ok else 'FAILED')
    return ok


def cmd_build(a):
    pcb, p2 = PCBank(), PS2Bank()
    last = len(p2.entries) - 1 if a.last is None else a.last
    ids = list(range(PS2_TAIL, last + 1))
    gain = a.gain
    if gain == 'auto':
        ratios = []
        for i in range(100, PS2_TAIL, 120):
            pc_pcm = ff_decode(a.ffmpeg, kovs_unwrap(pcb.clip(i)), 22050)
            ps_pcm, _ = p2.pcm(i)
            ratios.append(rms(pc_pcm) / max(1.0, rms(ps_pcm)))
        ratios.sort()
        gain = ratios[len(ratios) // 2]
        print('auto gain (median PC/PS2 RMS over %d shared clips): %.3f' % (len(ratios), gain))
    gain = float(gain)

    def job(i):
        pcm, rate = p2.pcm(i)
        if not pcm:
            pcm, rate = [0] * 2205, 22050      # empty PS2 entry: 0.1 s of silence keeps ids contiguous
        k = kovs_wrap(ff_encode(a.ffmpeg, pcm, rate, gain))
        if len(k) > CLIP_MAX:
            raise RuntimeError('clip %d: %d bytes > read buffer %d' % (i, len(k), CLIP_MAX))
        return i, k, len(pcm) / rate

    out_dir = os.path.join(a.out, 'mods', 'sound', 'voice')
    os.makedirs(out_dir, exist_ok=True)
    entries = list(pcb.entries)
    end = entries[-1][0] + entries[-1][1]
    bin_path = os.path.join(out_dir, 'voice.bin')
    rows = []
    silent = kovs_wrap(ff_encode(a.ffmpeg, [0] * 2205, 22050))
    with open(bin_path, 'wb') as fo:
        with open(PC_BIN, 'rb') as fi:
            for chunk in iter(lambda: fi.read(1 << 22), b''):
                fo.write(chunk)
        pos = fo.tell()
        assert pos == end + (-end % 16)
        entries.append((pos, len(silent)))          # PC id 4016: silent clip
        fo.write(silent)
        pos += len(silent)
        rows.append((-1, PC_SILENT, len(silent), 0.1))
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            for i, k, dur in ex.map(job, ids):
                fo.write(b'\0' * (-pos % 16))
                pos += -pos % 16
                entries.append((pos, len(k)))
                fo.write(k)
                pos += len(k)
                rows.append((i, ps2_to_pc_id(i), len(k), dur))
                if len(rows) % 100 == 0:
                    print('  %d/%d' % (len(rows), len(ids)))
        fo.write(b'\0' * (-pos % 16))
    assert len(entries) == ps2_to_pc_id(last) + 1
    open(os.path.join(out_dir, 'voiceidx.bin'), 'wb').write(build_index(entries))
    with open(os.path.join(a.out, 'voice_map.tsv'), 'w') as f:
        f.write('ps2_id\tpc_id\tkovs_bytes\tseconds\n')
        for r in rows:
            f.write('%d\t%d\t%d\t%.3f\n' % r)
    # verify what was written
    e2, _ = read_pc_index(os.path.join(out_dir, 'voiceidx.bin'))
    with open(bin_path, 'rb') as f:
        for n, (off, size) in enumerate(e2):
            if n < PC_COUNT and (off, size) != pcb.entries[n]:
                raise SystemExit('existing entry %d moved' % n)
        for n in (PC_SILENT, PC_SILENT + 1, len(e2) - 1):
            f.seek(e2[n][0])
            r_, c_, b_, g_ = ogg_info(kovs_unwrap(f.read(e2[n][1])))
            assert r_ == 48000 and c_ == 1
    print('wrote %s (%d bytes, %d clips, ids 0..%d) and voiceidx.bin; new count = %d (0x%X)'
          % (bin_path, os.path.getsize(bin_path), len(e2), len(e2) - 1, len(e2), len(e2)))
    print('the exe bound is still 4016: ids >= 4016 play only with the DLL bound patch (docs/re/voices.md)')


PS2_NARR_BASE = 4325     # OVL_00 0x76BF9C: last entry of the voice-group base table (voices.md section 7)
PC_NARR_BASE = 3812      # exe 0x5AE859 lea ebx,[esi+0xEE4]
NARR_STOCK = 17 * 12     # PC/PS2 narration pages 0..203 are the same pages
NARR_NEW_PC = 18 * 12    # first PC narration index of the PS2 rows (PC row 18 = PS2 row 17)
NARR_NEW = 6 * 12


def cmd_narration(a):
    """Narration page -> voice table for the PS2 rows; checks the built bank if present."""
    p2 = PS2Bank()
    built = os.path.join(a.out, 'mods', 'sound', 'voice')
    bidx = os.path.join(built, 'voiceidx.bin')
    be = read_pc_index(bidx)[0] if os.path.exists(bidx) else None
    bf = open(os.path.join(built, 'voice.bin'), 'rb') if be else None
    rows, worst = [], 0.0
    for k in range(NARR_NEW):
        pc_idx = NARR_NEW_PC + k
        ps2_idx = NARR_STOCK + k
        lnkv = PS2_NARR_BASE + ps2_idx
        pc_id = ps2_to_pc_id(lnkv)
        dur = p2.duration(lnkv)
        if be:
            if pc_id >= len(be):
                raise SystemExit('built bank has %d clips; narration needs id %d (rebuild without --last)' % (len(be), pc_id))
            bf.seek(be[pc_id][0])
            r_, c_, b_, g_ = ogg_info(kovs_unwrap(bf.read(be[pc_id][1])))
            worst = max(worst, abs(g_ / r_ - dur))
        rows.append((pc_idx, ps2_idx, lnkv, pc_id, dur))
    path = os.path.join(a.out, 'narration_voice_map.tsv')
    with open(path, 'w', newline='\n') as f:
        f.write('pc_narr_idx\tps2_narr_idx\tlnkv_id\tpc_voice_id\tseconds\n')
        for r in rows:
            f.write('%d\t%d\t%d\t%d\t%.3f\n' % r)
    print('wrote %s: PC narration %d..%d -> PC voice %d..%d (= index + %d)'
          % (path, rows[0][0], rows[-1][0], rows[0][3], rows[-1][3], rows[0][3] - rows[0][0]))
    if be:
        print('built bank: all %d clips present, worst duration delta vs PS2 %.3f s' % (len(rows), worst))
    else:
        print('no built bank under %s (run build first)' % built)
    return worst < 0.05


def _log_corr(a, b):
    return corr([math.log(max(x, 0.05)) for x in a], [math.log(max(x, 0.05)) for x in b])


def _jp_tail(a, en_e):
    """The English tail ids the Japanese bank keeps (cmd_jpbank)."""
    narr = set(ps2_to_pc_id(PS2_NARR_BASE + NARR_STOCK + k) for k in range(NARR_NEW))   # 4869..4940
    if a.tail == 'used':
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scenario'))
        import scnfmt
        scnfmt.PC_DIR = os.path.join(a.extracted, 'pc', 'scenario')
        scnfmt.PS2_DIR = os.path.join(a.extracted, 'ps2')
        _, ps2_tags, _ = scenario_voice_usage()
        tagged = set(ps2_to_pc_id(i) for i in ps2_tags if i >= PS2_TAIL)
        keep = set([PC_SILENT]) | tagged | narr
        print('tail: %d of %d ids kept (silent %d, %d tagged by the PS2 scenarios, %d narration %d..%d); '
              'the other %d point at the silent clip'
              % (len(keep), len(en_e) - PC_COUNT, PC_SILENT, len(tagged), len(narr), min(narr), max(narr),
                 len(en_e) - PC_COUNT - len(keep)))
    else:
        keep = set(range(PC_COUNT, len(en_e)))
    if max(keep) >= len(en_e):
        raise SystemExit('kept id %d is past the English bank (%d clips)' % (max(keep), len(en_e)))
    return keep


def cmd_jpbank(a):
    """Japanese voice bank for [Audio] voice_language=1 (voices.md, "Japanese PC voices").

    Ids 0..4015: the JP PC clips (same KOVS/Vorbis format, same id = same line). Ids 4016+: the built
    English bank's clips (silent 4016, PS2-only lines, PS2 Musou narration), since the PS2 disc has no
    Japanese track. voice_jp.bin is copied whole, so the JP clips keep their offsets; the English tail is
    appended at 16-aligned offsets. A JP clip that is missing, empty, unparsable, not 48 kHz mono or larger
    than the read buffer is replaced by the English clip with the same id.

    The JP bank is 41.5 MB larger than the English one, and the loose loader's address space below 2 GB
    is shared with the PS2 stage files, so by default (--tail used) the English tail keeps only the clips
    something can play: the PS2-only lines the PS2 scenarios tag, and the PS2 Musou narration 4869..4940
    (ps2content's narration cave; no scenario tags it). Every other tail id points at the silent clip 4016,
    so the count stays that of the English bank.

    --pc-only (no PS2 disc): --en is the stock PC bank (sound/voice, 4016 clips). The bank then holds ids
    0..4015 only: the JP clips, with the stock English clip where a JP clip is unusable. Nothing reads the
    PS2 data, and the voice id bound stays at 4016 (voice_bank.cpp), as there are no PS2 lines to play."""
    if a.en is None:
        a.en = os.path.dirname(PC_IDX) if a.pc_only else os.path.join(OUT_DIR, 'mods', 'sound', 'voice')
    jp_e, _ = read_pc_index(os.path.join(a.jp, 'voiceidx_jp.bin'))
    jp_bin = os.path.join(a.jp, 'voice_jp.bin')
    en_e, _ = read_pc_index(os.path.join(a.en, 'voiceidx.bin'))
    en_bin = os.path.join(a.en, 'voice.bin')
    if a.pc_only:
        if len(en_e) != PC_COUNT:
            raise SystemExit('--pc-only: English bank %s has %d clips, the stock PC bank has %d' % (a.en, len(en_e), PC_COUNT))
    elif len(en_e) <= PC_COUNT:
        raise SystemExit('English bank %s has %d clips: run build first (or --pc-only for the stock bank)' % (a.en, len(en_e)))
    jp_size = os.path.getsize(jp_bin)
    fj, fe = open(jp_bin, 'rb'), open(en_bin, 'rb')

    def read(f, e, i):
        f.seek(e[i][0])
        return f.read(e[i][1])

    def check(clip):
        """(seconds, format key) of a usable clip, or raise."""
        if not clip:
            raise ValueError('empty')
        if len(clip) > CLIP_MAX:
            raise ValueError('%d bytes > read buffer' % len(clip))
        ogg = kovs_unwrap(clip)
        r, c, b, g = ogg_info(ogg)
        if r != 48000 or c != 1 or g <= 0:
            raise ValueError('%d Hz, %d ch, granule %d' % (r, c, g))
        p = ogg.find(b'\x03vorbis')
        n = struct.unpack_from('<I', ogg, p + 7)[0]
        return g / r, (r, c, b, ogg[p + 11:p + 11 + n].decode('latin-1'))

    fmt_jp, fmt_en = {}, {}
    jd, ed, fallback, biggest = [], [], [], (0, 0)
    for i in range(PC_COUNT):
        e_dur, k = check(read(fe, en_e, i))
        fmt_en[k] = fmt_en.get(k, 0) + 1
        why = None
        if i >= len(jp_e):
            why = 'missing from the JP index'
        elif jp_e[i][0] + jp_e[i][1] > jp_size:
            why = 'past the end of voice_jp.bin'
        else:
            try:
                j_dur, k = check(read(fj, jp_e, i))
                fmt_jp[k] = fmt_jp.get(k, 0) + 1
                biggest = max(biggest, (jp_e[i][1], i))
            except (ValueError, struct.error) as ex:
                why = str(ex)
        if why:
            fallback.append((i, why))
            continue
        jd.append(j_dur)
        ed.append(e_dur)
    print('JP index: %d clips (%s), EN bank: %d clips (%s)' % (len(jp_e), a.jp, len(en_e), a.en))
    print('format JP ids 0..%d: %s' % (PC_COUNT - 1, fmt_jp))
    print('format EN ids 0..%d: %s' % (PC_COUNT - 1, fmt_en))
    print('largest JP clip: %d bytes (id %d), read buffer %d' % (biggest[0], biggest[1], CLIP_MAX))
    print('JP clips missing/unusable -> English fallback: %d %s' % (len(fallback), fallback or ''))
    # Same line per id: log-duration correlation per block, against the same block shifted by one id.
    bad_ids = set(i for i, _ in fallback)
    ok_ids = [i for i in range(PC_COUNT) if i not in bad_ids]
    dj, de = dict(zip(ok_ids, jd)), dict(zip(ok_ids, ed))
    for lo, hi, what in ((0, 3677, 'battle lines'), (3677, 3812, 'per-officer lines'), (3812, PC_COUNT, 'Musou narration')):
        ids = [i for i in range(lo, hi) if i in dj and i + 1 in de]
        same = _log_corr([dj[i] for i in ids], [de[i] for i in ids])
        shift = _log_corr([dj[i] for i in ids], [de[i + 1] for i in ids])
        print('  ids %d..%d (%s): JP/EN log-duration r = %.2f, shifted by one id %.2f' % (lo, hi - 1, what, same, shift))
    rat = sorted(x / y for x, y in zip(jd, ed) if y)
    n = len(rat)
    print('  JP/EN duration ratio: p10 %.2f, median %.2f, p90 %.2f' % (rat[n // 10], rat[n // 2], rat[9 * n // 10]))
    for i in a.spot:
        print('  spot id %5d: JP %.2f s, EN %.2f s' % (i, dj.get(i, 0), de.get(i, 0)))

    # English tail: every id, or only those something can play (the rest share the silent clip).
    if a.pc_only:
        keep = set()
        print('PC only: %d ids (no PS2 tail)' % PC_COUNT)
    else:
        keep = _jp_tail(a, en_e)

    out_dir = os.path.join(a.out, 'mods', 'sound', 'voice_jp')
    os.makedirs(out_dir, exist_ok=True)
    bin_path = os.path.join(out_dir, 'voice.bin')
    entries = list(jp_e[:PC_COUNT]) + [None] * (len(en_e) - PC_COUNT)
    with open(bin_path, 'wb') as fo:
        fj.seek(0)
        for chunk in iter(lambda: fj.read(1 << 22), b''):
            fo.write(chunk)
        pos = fo.tell()
        tail = [i for i, _ in fallback] + sorted(keep)
        for i in tail:
            clip = read(fe, en_e, i)
            if len(clip) > CLIP_MAX:
                raise SystemExit('EN clip %d: %d bytes > read buffer' % (i, len(clip)))
            fo.write(b'\0' * (-pos % 16))
            pos += -pos % 16
            entries[i] = (pos, len(clip))
            fo.write(clip)
            pos += len(clip)
        fo.write(b'\0' * (-pos % 16))
    for i in range(PC_COUNT, len(en_e)):
        if entries[i] is None:
            entries[i] = entries[PC_SILENT]
    open(os.path.join(out_dir, 'voiceidx.bin'), 'wb').write(build_index(entries))

    # Read back: JP bytes for 0..4015 (EN where it fell back), EN bytes for kept 4016+, else the silent clip.
    e2, _ = read_pc_index(os.path.join(out_dir, 'voiceidx.bin'))
    if len(e2) != len(en_e):
        raise SystemExit('built %d clips, English bank has %d' % (len(e2), len(en_e)))
    fb = set(i for i, _ in fallback)
    with open(bin_path, 'rb') as f:
        for i, (off, size) in enumerate(e2):
            src = i if (i < PC_COUNT or i in keep) else PC_SILENT
            want = read(fe, en_e, src) if (src >= PC_COUNT or src in fb) else read(fj, jp_e, src)
            f.seek(off)
            if off % 16 or size > CLIP_MAX or f.read(size) != want:
                raise SystemExit('read-back mismatch at id %d' % i)
    if a.pc_only:
        print('wrote %s (%d bytes) and voiceidx.bin (%d bytes): %d ids = %d JP + %d EN fallback (stock bank, no PS2 '
              'tail); read-back identical' % (bin_path, os.path.getsize(bin_path),
                                              os.path.getsize(os.path.join(out_dir, 'voiceidx.bin')), len(e2),
                                              PC_COUNT - len(fb), len(fb)))
    else:
        print('wrote %s (%d bytes) and voiceidx.bin (%d bytes): %d ids = %d JP + %d EN fallback + %d EN clips (ids %d..%d, '
              '%d of them silent); read-back identical'
              % (bin_path, os.path.getsize(bin_path), os.path.getsize(os.path.join(out_dir, 'voiceidx.bin')),
                 len(e2), PC_COUNT - len(fb), len(fb), len(keep), PC_COUNT, len(e2) - 1, len(e2) - PC_COUNT - len(keep)))
    print('size vs the English bank: %+d bytes' % (os.path.getsize(bin_path) - os.path.getsize(en_bin)))
    print('install: copy %s\\* to <game>\\mods\\sound\\voice_jp\\ and set [Audio] voice_language=1' % out_dir)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('map'); p.add_argument('ids', type=int, nargs='+'); p.set_defaults(f=cmd_map)
    p = sub.add_parser('audit'); p.set_defaults(f=cmd_audit)
    p = sub.add_parser('ps2wav'); p.add_argument('id', type=int); p.add_argument('--out'); p.set_defaults(f=cmd_ps2wav)
    p = sub.add_parser('pcclip'); p.add_argument('id', type=int); p.add_argument('--out'); p.set_defaults(f=cmd_pcclip)
    p = sub.add_parser('selftest'); p.add_argument('--ffmpeg'); p.add_argument('--sample', type=int, default=3681)
    p.set_defaults(f=cmd_selftest)
    p = sub.add_parser('build'); p.add_argument('--ffmpeg', required=True); p.add_argument('--jobs', type=int, default=8)
    p.add_argument('--gain', default='1.0'); p.add_argument('--last', type=int)
    p.add_argument('--out', default=OUT_DIR); p.set_defaults(f=cmd_build)
    p = sub.add_parser('narration'); p.add_argument('--out', default=OUT_DIR); p.set_defaults(f=cmd_narration)
    p = sub.add_parser('jpbank'); p.add_argument('--jp', default=JP_DIR)
    p.add_argument('--en', help='the English bank: the built one (default extracted/port/audio/mods/sound/voice), '
                   'or with --pc-only the stock one (default extracted/pc/sound/voice)')
    p.add_argument('--pc-only', action='store_true', help='no PS2 disc: build on the stock PC bank, ids 0..4015 only')
    p.add_argument('--out', default=OUT_DIR)
    p.add_argument('--spot', type=int, nargs='*', default=[0, 1, 1000, 3000, 3681, 3700, 3702, 3812, 4015])
    p.add_argument('--tail', choices=('used', 'all'), default='used')
    p.add_argument('--extracted', default=os.path.join(ROOT, 'extracted'), help='folder with pc/scenario and ps2 (--tail used)')
    p.set_defaults(f=cmd_jpbank)
    a = ap.parse_args()
    r = a.f(a)
    if r is False:
        sys.exit(1)


if __name__ == '__main__':
    main()
