"""Extract the audio track of a PS2 PSS movie (Dynasty Warriors 6 PS2) to WAV.

PSS = MPEG-2 program stream. Audio rides in private stream 1 (PES 0xBD); each
payload starts with a 4-byte substream header (0xFF, substream id, 0, 0). The
concatenated substream data is:

  "SShd" u32 size(0x18)  u32 codec  u32 rate  u32 channels  u32 interleave  8 x 0xFF
  "SSbd" u32 size        data[size]

codec 0x10 = Sony PS-ADPCM (16-byte frames, 28 samples each), channels
interleaved in blocks of `interleave` bytes; codec 0x01 = PCM16LE.
ffmpeg's mpeg demuxer does not expose this stream, hence this tool.

usage: python -I pss_audio.py <in.pss> <out.wav>
"""
import struct
import sys
import wave

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def substream(data, want=None):
    out = bytearray()
    i, n = 0, len(data)
    while True:
        i = data.find(b'\x00\x00\x01', i)
        if i < 0 or i + 6 > n:
            break
        sid = data[i + 3]
        if sid == 0xBA:  # pack header (MPEG-2)
            i += 14 + (data[i + 13] & 7)
            continue
        if sid < 0xB9:
            i += 3
            continue
        ln = (data[i + 4] << 8) | data[i + 5]
        if sid == 0xBD:
            hl = data[i + 8]
            pay = data[i + 9 + hl:i + 6 + ln]
            if pay and pay[0] == 0xFF and (want is None or pay[1] == want):
                want = pay[1]
                out += pay[4:]
        i += 6 + ln
    return bytes(out)


def decode_psx(block_bytes, hist):
    """Decode PS-ADPCM frames in block_bytes; hist = [s1, s2] carried per channel."""
    s1, s2 = hist
    out = []
    for f in range(0, len(block_bytes) - 15, 16):
        hdr = block_bytes[f]
        shift, pred = hdr & 0x0F, (hdr >> 4) & 0x0F
        if pred > 4:
            pred = 0
        c1, c2 = COEF[pred]
        flag = block_bytes[f + 1]
        if flag == 7:  # end marker frame: silence
            out.extend([0] * 28)
            continue
        for b in block_bytes[f + 2:f + 16]:
            for nib in (b & 0x0F, b >> 4):
                s = nib - 16 if nib >= 8 else nib
                s = (s << 12) >> shift if shift <= 12 else 0
                s += (s1 * c1 + s2 * c2 + 32) >> 6
                s = -32768 if s < -32768 else 32767 if s > 32767 else s
                out.append(s)
                s2, s1 = s1, s
    hist[0], hist[1] = s1, s2
    return out


def convert(src, dst):
    sub = substream(open(src, 'rb').read())
    if sub[:4] != b'SShd':
        raise SystemExit('no SShd header in audio substream')
    hsize, codec, rate, ch, inter = struct.unpack_from('<5I', sub, 4)
    p = 8 + hsize
    if sub[p:p + 4] != b'SSbd':
        raise SystemExit('no SSbd block')
    size = struct.unpack_from('<I', sub, p + 4)[0]
    body = sub[p + 8:p + 8 + size]
    chans = [[] for _ in range(ch)]
    if codec == 0x10:
        hists = [[0, 0] for _ in range(ch)]
        step = inter * ch
        for b in range(0, len(body) - step + 1, step):
            for c in range(ch):
                chans[c].extend(decode_psx(body[b + c * inter:b + (c + 1) * inter], hists[c]))
    elif codec == 0x01:
        step = inter * ch
        for b in range(0, len(body) - step + 1, step):
            for c in range(ch):
                blk = body[b + c * inter:b + (c + 1) * inter]
                chans[c].extend(struct.unpack('<%dh' % (len(blk) // 2), blk))
    else:
        raise SystemExit('unknown codec %#x' % codec)
    n = min(len(c) for c in chans)
    pcm = bytearray(n * ch * 2)
    for c in range(ch):
        struct.pack_into('<%dh' % n, memoryview(pcm), 0, *chans[c][:n]) if ch == 1 else None
    if ch > 1:
        inter_samples = [s for frame in zip(*[c[:n] for c in chans]) for s in frame]
        pcm = struct.pack('<%dh' % len(inter_samples), *inter_samples)
    with wave.open(dst, 'wb') as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return dict(codec=codec, rate=rate, channels=ch, interleave=inter, seconds=n / rate)


if __name__ == '__main__':
    print(convert(sys.argv[1], sys.argv[2]))
