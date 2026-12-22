"""BGMLink.g1l: inspect, build the 43-stream file (PC 0-39 untouched + PS2 40-42), verify.

Format (docs/re/stages.md, "Porting the PS2 tracks"):
  header  "_L1G0000", u32 file size, u32 header size (0x18 + 4*count), u32 0, u32 count,
          u32 offset[count]  (absolute; streams packed back to back, no padding, first at header size)
  stream  KOVS: "KOVS", u32 ogg size, u32 loop start (samples; 0 = none), u32 0, 16 zero bytes,
          then Ogg Vorbis whose first 0x100 bytes are XORed with their index.
          The loop runs from loop start to the end of the stream (the engine's loop length is
          ov_pcm_total - loop start, FUN_00621b00); there is no loop-end field.
  PC 0-39: 48000 Hz stereo Vorbis, nominal 160 kbit/s, libVorbis 20050304, no comments.

usage (python -I tools/bgm/g1l.py CMD ...):
  info [FILE]                               header and per-stream table (default: the PC file)
  build --ffmpeg EXE [--quality Q] [--out FILE] [--wav-dir DIR]
                                            encode DIR/bgm40..42.wav (tools/bgm/ps2bgm.py wav 40 41 42)
                                            and write FILE (default extracted/port/bgm/BGMLink.g1l)
  verify [FILE] [--ffmpeg EXE]              prove streams 0-39 are byte-identical to the PC file,
                                            check the header and the new streams (with --ffmpeg:
                                            decode them and compare with the WAVs)
Reads DW6 PC/bgm/BGMLink.g1l, never writes it.
"""
import argparse
import array
import hashlib
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps2bgm  # noqa: E402

ROOT = ps2bgm.ROOT
PC_G1L = ps2bgm.PC_G1L
PORT_DIR = os.path.join(ROOT, 'extracted', 'port', 'bgm')
OUT_G1L = os.path.join(PORT_DIR, 'BGMLink.g1l')
WAV_DIR = ps2bgm.OUT_DIR
KOVS_DIR = os.path.join(PORT_DIR, 'kovs')
NEW_IDS = (40, 41, 42)
MAGIC = b'_L1G0000'


# ---------------------------------------------------------------- container

def parse(d):
    magic, fsize, hsize, zero, count = struct.unpack_from('<8sIIII', d, 0)
    if magic != MAGIC:
        raise ValueError('not a g1l (%r)' % magic)
    offs = list(struct.unpack_from('<%dI' % count, d, 0x18))
    streams = []
    for i, o in enumerate(offs):
        if d[o:o + 4] != b'KOVS':
            raise ValueError('stream %d at 0x%x: no KOVS' % (i, o))
        size, loop, x0c = struct.unpack_from('<III', d, o + 4)
        streams.append({'off': o, 'size': size, 'loop': loop, 'x0c': x0c, 'pad': d[o + 0x10:o + 0x20],
                        'blob': d[o:o + 0x20 + size]})
    return {'fsize': fsize, 'hsize': hsize, 'zero': zero, 'count': count, 'offs': offs, 'streams': streams}


def unxor(kovs_blob):
    size = struct.unpack_from('<I', kovs_blob, 4)[0]
    ogg = bytearray(kovs_blob[0x20:0x20 + size])
    for j in range(min(0x100, len(ogg))):
        ogg[j] ^= j
    return bytes(ogg)


def kovs_wrap(ogg, loop):
    if ogg[:4] != b'OggS':
        raise ValueError('not an Ogg stream')
    body = bytearray(ogg)
    for j in range(min(0x100, len(body))):
        body[j] ^= j
    return b'KOVS' + struct.pack('<III', len(ogg), loop, 0) + b'\0' * 0x10 + bytes(body)


def ogg_info(ogg):
    """(rate, channels, nominal bitrate, last granule, vendor)."""
    p = ogg.find(b'\x01vorbis')
    ver, ch, rate, bmax, bnom, bmin = struct.unpack_from('<IBIiii', ogg, p + 7)
    q = ogg.rfind(b'OggS')
    gran = struct.unpack_from('<q', ogg, q + 6)[0]
    v = ogg.find(b'\x03vorbis')
    vl = struct.unpack_from('<I', ogg, v + 7)[0]
    return rate, ch, bnom, gran, ogg[v + 11:v + 11 + vl].decode('ascii', 'replace')


def build_file(blobs):
    count = len(blobs)
    hsize = 0x18 + 4 * count
    offs = []
    o = hsize
    for b in blobs:
        offs.append(o)
        o += len(b)
    hdr = MAGIC + struct.pack('<IIII', o, hsize, 0, count) + struct.pack('<%dI' % count, *offs)
    return hdr + b''.join(blobs)


# ---------------------------------------------------------------- ffmpeg

def ff_encode(ffmpeg, stereo, quality):
    pcm = stereo
    if sys.byteorder != 'little':
        pcm = array.array('h', stereo)
        pcm.byteswap()
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', '48000', '-ac', '2',
           '-i', 'pipe:0', '-c:a', 'libvorbis', '-q:a', str(quality),
           '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', '-f', 'ogg', 'pipe:1']
    r = subprocess.run(cmd, input=pcm.tobytes(), capture_output=True)
    if r.returncode != 0 or r.stdout[:4] != b'OggS':
        raise RuntimeError('ffmpeg encode failed: %s' % r.stderr.decode(errors='replace')[-400:])
    return r.stdout


def check_decode(ffmpeg, ogg, ref, loop):
    """Decode `ogg` and compare with the interleaved source `ref`: length, lag-0 correlation, RMS, seam."""
    dec = ps2bgm.ff_decode_stereo(ffmpeg, ogg)
    n = len(ref) // 2
    nd = len(dec) // 2
    res = {'samples': nd, 'expected': n}
    ok = nd == n
    worst = 1.0
    for ch in (0, 1):
        a, b = ref[ch::2], dec[ch::2]
        # three 2 s windows: start of the loop, middle, last 2 s
        for s in (loop, n // 2, n - 96000):
            c = ps2bgm.corr(list(a[s:s + 96000]), list(b[s:s + 96000]))
            worst = min(worst, c)
        lag1 = ps2bgm.corr(list(a[n // 2:n // 2 + 48000]), list(b[n // 2 + 1:n // 2 + 48001]))
        res['lag+1_ch%d' % ch] = lag1
        res['rms_ratio_ch%d' % ch] = ps2bgm.rms(b[:nd]) / max(1.0, ps2bgm.rms(a))
    res['min_corr'] = worst
    ok = ok and worst > 0.95
    return ok, res


# ---------------------------------------------------------------- commands

def cmd_info(a):
    path = a.file or PC_G1L
    d = open(path, 'rb').read()
    g = parse(d)
    print('%s: %d bytes, size field %d, header 0x%x, field+0x10 %d, count %d' % (
        path, len(d), g['fsize'], g['hsize'], g['zero'], g['count']))
    for i, s in enumerate(g['streams']):
        rate, ch, bnom, gran, ven = ogg_info(unxor(s['blob']))
        print('%2d off 0x%08x ogg %8d loop %8d +0C %d  %d Hz %d ch %d bit/s  %9d samples %7.2fs  loop_len %9s  %s' % (
            i, s['off'], s['size'], s['loop'], s['x0c'], rate, ch, bnom, gran, gran / rate,
            gran - s['loop'] if s['loop'] else '-', ven))


def _under(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def refused_out(out):
    """True for an output in the game folder's own files: the stock bgm/BGMLink.g1l, or anything under the game
    folder that is not under the work folder (ROOT = DW6_ROOT). The installer's work folder is inside the game
    folder (<game>/dw6overhaul_install/work), so a plain "under the game folder" test refused every build there."""
    if _under(out, os.path.dirname(PC_G1L)):
        return True
    return _under(out, ps2bgm.GAME) and not _under(out, ROOT)


def cmd_build(a):
    base = open(PC_G1L, 'rb').read()
    g = parse(base)
    if g['count'] != 40:
        raise SystemExit('expected the stock 40-stream PC file, found %d streams' % g['count'])
    blobs = [s['blob'] for s in g['streams']]
    os.makedirs(KOVS_DIR, exist_ok=True)
    wav_dir = a.wav_dir or WAV_DIR
    all_ok = True
    for k in NEW_IDS:
        rate, ch, pcm, ls, le = ps2bgm.read_wav(os.path.join(wav_dir, ps2bgm.wav_name(k)))
        if rate != 48000 or ch != 2:
            raise SystemExit('bgm%02d.wav: need 48000 Hz stereo' % k)
        n = len(pcm) // 2
        if ls is None or le != n - 1:
            raise SystemExit('bgm%02d.wav: need a smpl loop that ends on the last sample' % k)
        ogg = ff_encode(a.ffmpeg, pcm, a.quality)
        orate, och, bnom, gran, ven = ogg_info(ogg)
        if (orate, och) != (48000, 2) or gran != n:
            raise SystemExit('bgm%02d: encoder output %d Hz %d ch, last granule %d (want %d)' % (k, orate, och, gran, n))
        ok, res = check_decode(a.ffmpeg, ogg, pcm, ls)
        all_ok &= ok
        blob = kovs_wrap(ogg, ls)
        with open(os.path.join(KOVS_DIR, 'bgm%02d.kovs' % k), 'wb') as f:
            f.write(blob)
        print('bgm%02d: %d samples (%.3f s), loop %d, loop length %d, ogg %d bytes (%.0f kbit/s), nominal %d, %s' % (
            k, n, n / 48000, ls, n - ls, len(ogg), len(ogg) * 8 / (n / 48000) / 1000, bnom, ven))
        print('        decode check %s: %s' % ('ok' if ok else 'FAILED',
                                               ', '.join('%s %s' % (x, ('%.4f' % y) if isinstance(y, float) else y)
                                                         for x, y in res.items())))
        blobs.append(blob)
    if not all_ok:
        raise SystemExit('decode check failed; nothing written')
    out = a.out or OUT_G1L
    if refused_out(out):
        raise SystemExit('refusing to write %s: it is in the game folder (%s) and not in the work folder (%s); '
                         'the stock bgm/BGMLink.g1l is only read' % (out, ps2bgm.GAME, ROOT))
    data = build_file(blobs)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'wb') as f:
        f.write(data)
    print('wrote %s (%d bytes, %d streams, header 0x%x)' % (out, len(data), len(blobs), 0x18 + 4 * len(blobs)))


def cmd_verify(a):
    path = a.file or OUT_G1L
    base = open(PC_G1L, 'rb').read()
    new = open(path, 'rb').read()
    gb, gn = parse(base), parse(new)
    errs = []

    def check(cond, msg):
        if not cond:
            errs.append(msg)
        return cond

    check(gn['count'] == 43, 'count %d != 43' % gn['count'])
    check(gn['hsize'] == 0x18 + 4 * gn['count'], 'header size 0x%x' % gn['hsize'])
    check(gn['fsize'] == len(new), 'size field %d != file size %d' % (gn['fsize'], len(new)))
    check(gn['zero'] == 0, 'field +0x10 = %d' % gn['zero'])
    check(new[:0x10][:8] == base[:8], 'magic')
    # packing: streams back to back from the header
    pos = gn['hsize']
    for i, s in enumerate(gn['streams']):
        check(s['off'] == pos, 'stream %d at 0x%x, expected 0x%x' % (i, s['off'], pos))
        pos = s['off'] + 0x20 + s['size']
    check(pos == len(new), 'trailing bytes after the last stream (%d)' % (len(new) - pos))
    shift = gn['hsize'] - gb['hsize']
    same = 0
    for i in range(gb['count']):
        sb, sn = gb['streams'][i], gn['streams'][i]
        hb = hashlib.sha256(sb['blob']).hexdigest()
        hn = hashlib.sha256(sn['blob']).hexdigest()
        if check(hb == hn and len(sb['blob']) == len(sn['blob']), 'stream %d differs from the PC file' % i):
            same += 1
        check(sn['off'] == sb['off'] + shift, 'stream %d offset 0x%x != PC 0x%x + 0x%x' % (i, sn['off'], sb['off'], shift))
    # the byte range holding streams 0-39 is the PC range moved by `shift`
    check(new[gn['hsize']:gn['streams'][40]['off']] == base[gb['hsize']:], 'stream area 0-39 not byte-identical')
    print('streams 0-%d: %d/%d byte-identical to %s (sha256 per KOVS blob, offsets +0x%x)' % (
        gb['count'] - 1, same, gb['count'], PC_G1L, shift))
    for k in range(gb['count'], gn['count']):
        s = gn['streams'][k]
        ogg = unxor(s['blob'])
        check(ogg[:4] == b'OggS', 'stream %d: bad Ogg after un-XOR' % k)
        rate, ch, bnom, gran, ven = ogg_info(ogg)
        check((rate, ch) == (48000, 2), 'stream %d: %d Hz %d ch' % (k, rate, ch))
        check(s['x0c'] == 0 and s['pad'] == b'\0' * 16, 'stream %d: KOVS reserved fields not zero' % k)
        check(0 < s['loop'] < gran, 'stream %d: loop %d outside 1..%d' % (k, s['loop'], gran))
        line = 'stream %d: %d samples (%.2f s), loop %d (loop length %d), ogg %d bytes, nominal %d' % (
            k, gran, gran / rate, s['loop'], gran - s['loop'], s['size'], bnom)
        wav = os.path.join(WAV_DIR, ps2bgm.wav_name(k))
        if os.path.exists(wav):
            wr, wc, pcm, ls, le = ps2bgm.read_wav(wav)
            check(gran == len(pcm) // 2, 'stream %d: %d samples, WAV has %d' % (k, gran, len(pcm) // 2))
            check(s['loop'] == ls, 'stream %d: loop %d, WAV loop %d' % (k, s['loop'], ls))
            if a.ffmpeg:
                ok, res = check_decode(a.ffmpeg, ogg, pcm, ls)
                check(ok, 'stream %d: decode check failed %r' % (k, res))
                line += ', decode ok (min corr %.4f, rms ratio %.3f/%.3f)' % (
                    res['min_corr'], res['rms_ratio_ch0'], res['rms_ratio_ch1'])
        print(line)
    if errs:
        print('VERIFY FAILED:')
        for e in errs:
            print('  ' + e)
        raise SystemExit(1)
    print('verify ok: %s' % path)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('info')
    p.add_argument('file', nargs='?')
    p = sub.add_parser('build')
    p.add_argument('--ffmpeg', required=True)
    p.add_argument('--quality', type=float, default=5)
    p.add_argument('--out')
    p.add_argument('--wav-dir')
    p = sub.add_parser('verify')
    p.add_argument('file', nargs='?')
    p.add_argument('--ffmpeg')
    a = ap.parse_args()
    {'info': cmd_info, 'build': cmd_build, 'verify': cmd_verify}[a.cmd](a)


if __name__ == '__main__':
    main()
