"""The music of Warriors Orochi 3 Ultimate (Steam) for the music menu: a second music file for Dynasty Warriors 6.

  python -I tools/bgm/wo3u_bgm.py list <game folder>                                   which tracks would go in
  python -I tools/bgm/wo3u_bgm.py build <game folder> --ffmpeg EXE --out FILE [--quality Q]
  python -I tools/bgm/wo3u_bgm.py check FILE [--ffmpeg EXE]                            is the file whole?

build reads bgm/BGMLink.g1l and the track titles of the player's own copy, and bgm/BGMLink.g1l of Dynasty Warriors 6 (DW6_GAME)
to leave out the tracks that game has itself. FILE goes to mods\\bgm\\orochi3.g1l. It appears under its name only when it is
complete; an interrupted run goes on where it stopped (FILE.parts). Nothing of the two games is changed.

FILE is a g1l like the stock one (g1l.py) with one more block in its header, which the game itself does not read:
  "_L1G0000", u32 file size, u32 header size, u32 0, u32 count, u32 offset[count],
  "WO3U", u32 1, count x { u16 stream number in Warriors Orochi 3, u16 1 = fit for a random battle, char title[60] }, streams
Formats and what was chosen: docs/re/music_menu.md, section 7. Never commit what this tool prints or writes: it is game data.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'wo3u')]
import g1l  # noqa: E402
import wo3u  # noqa: E402

BANK, STREAMS = os.path.join('bgm', 'BGMLink.g1l'), 226
TEXT, SECTION, ROWS, FIRST = 33, 5, 17277, 8829      # LINKFILE_ENG / _JPN: entry, section, its rows, row of stream 0
LETTERS = {0xD4: 'U', 0xD6: 'O', 0xDB: 'o', 0xDC: 'u'}  # the game's own code for the long vowels of Japanese names
SHORTEST = 60                                        # seconds; what is shorter is a jingle or the music of a small menu
# Calm pieces and music of menus, which fit no battle (chosen by ear by the author). The three songs of PS2 battles, 55, 56 and
# 97, stay in the file: the DLL leaves them out when the PS2 music is there.
NOT_FOR_BATTLES = {3, 5, 6, 16, 38, 93, 99, 101, 109, 110, 116, 117, 118, 159, 160, 161, 162}
MENUS = 16                                           # streams 0-15: titles, menus, scenes, results
LOUDNESS, CALM = -13.6, -12.95                       # LUFS: the middle of DW6's 22 battle themes; what is no battle theme
ROOM = -0.3                                          # dBFS: no peak above this after the change of volume
FOLD = 'pan=stereo|c0=FL+0.707*FC+0.5*BL|c1=FR+0.707*FC+0.5*BR'
MARK, VERSION, RECORD, TITLE = b'WO3U', 1, struct.Struct('<HH60s'), 43
BATTLE = 1


class Track:
    def __init__(self, number, title, loop, samples):
        self.number, self.title, self.loop, self.samples = number, title, loop, samples


class Bank:
    """One stream at a time: the file has 1.1 GB."""

    def __init__(self, path):
        self.file = open(path, 'rb')
        head = self.file.read(0x18)
        if head[:8] != g1l.MAGIC:
            raise ValueError('not a music file: %s' % path)
        self.count = struct.unpack_from('<I', head, 0x14)[0]
        self.offsets = struct.unpack('<%dI' % self.count, self.file.read(4 * self.count))

    def kovs(self, i):
        """(ogg size, loop start), or None for an empty place."""
        self.file.seek(self.offsets[i])
        head = self.file.read(0x20)
        return struct.unpack_from('<II', head, 4) if head[:4] == b'KOVS' else None

    def ogg(self, i):
        size = self.kovs(i)[0]
        self.file.seek(self.offsets[i])
        return g1l.unxor(self.file.read(0x20 + size))

    def samples(self, i):
        size = self.kovs(i)[0]
        self.file.seek(self.offsets[i] + 0x20 + max(0, size - 0x10000))
        end = self.file.read(min(size, 0x10000))
        return struct.unpack_from('<q', end, end.rfind(b'OggS') + 6)[0]


def plain(raw, english):
    """A title in the letters DW6's font has, or '' ."""
    text = ''.join(LETTERS.get(c, chr(c)) for c in raw) if english else raw.decode('cp932', 'replace')
    text = unicodedata.normalize('NFKD', text)
    text = ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())
    text = re.sub(r'^DLC(?=\d)', 'DLC ', text)
    return text[:TITLE].rstrip() if all(' ' <= c <= '~' for c in text) else ''


def titles(folder):
    """The title of every stream. The downloaded tracks have none in the English text; there the Japanese one says "DLC 064"."""
    out = [''] * STREAMS
    for language in ('ENG', 'JPN'):
        try:
            d = wo3u.read_entry(folder, language, TEXT)
            at, size = struct.unpack_from('<II', d, 4 + 8 * SECTION)
            s = d[at:at + size]
            if s[:2] != b'XL' or struct.unpack_from('<H', s, 8)[0] != ROWS:
                raise ValueError('another text table')
            for i in range(STREAMS):
                a = 20 + struct.unpack_from('<I', s, 20 + 4 * (FIRST + i))[0]
                out[i] = out[i] or plain(s[a:s.index(b'\0', a)], language == 'ENG')
        except (OSError, IndexError, ValueError, struct.error, wo3u.zlib.error) as e:
            print('no titles in %s: %s' % (language, e))
    return out


def tracks(folder):
    path = os.path.join(folder, BANK)
    if not os.path.exists(path):
        raise SystemExit('Warriors Orochi 3 Ultimate is not in %s: there is no %s. Give the folder with WO3U.exe.' % (folder, BANK))
    bank = Bank(path)
    if bank.count != STREAMS:
        raise SystemExit('%s has %d tracks instead of %d: another version of the game, and the titles would not fit' % (
            path, bank.count, STREAMS))
    own = set()
    if os.path.exists(g1l.PC_G1L):
        dw6 = Bank(g1l.PC_G1L)
        own = {(dw6.kovs(i)[1], dw6.samples(i)) for i in range(dw6.count)}
    else:
        print('%s is not there: tracks that both games have will be in the list twice' % g1l.PC_G1L)
    out, seen = [], {}
    for i, title in enumerate(titles(folder)):
        k = bank.kovs(i)
        if not k or not title or i in NOT_FOR_BATTLES:
            continue
        samples = bank.samples(i)
        if samples < SHORTEST * 48000 or any(loop == k[1] and loop and abs(n - samples) < 4800 for loop, n in own):
            continue
        seen[title.lower()] = seen.get(title.lower(), 0) + 1
        if seen[title.lower()] > 1:
            title = '%s (%d)' % (title, seen[title.lower()])
        out.append(Track(i, title, k[1], samples))
    if not out:
        raise SystemExit('no track with a title in %s' % folder)
    return bank, out


def run(ffmpeg, args, data, kind=()):
    r = subprocess.run([ffmpeg, '-hide_banner', '-nostats', *kind, '-i', 'pipe:0'] + args, input=data, capture_output=True)
    if r.returncode:
        raise RuntimeError('ffmpeg failed: %s' % r.stderr.decode(errors='replace')[-400:])
    return r.stdout, r.stderr.decode(errors='replace')


def loudness(ffmpeg, ogg, fold=FOLD):
    """(LUFS of the whole track, highest sample in dBFS)."""
    text = run(ffmpeg, ['-af', (fold + ',' if fold else '') + 'ebur128=peak=sample', '-f', 'null', '-'], ogg)[1]
    text = text[text.rfind('Summary'):]
    return float(re.search(r'I:\s+(\S+) LUFS', text).group(1)), float(re.search(r'Peak:\s+(\S+) dBFS', text).group(1))


def convert(ffmpeg, quality, track, ogg):
    """The stream for DW6: two channels, no louder than its own battle themes. Calm tracks stay calm."""
    lufs, peak = loudness(ffmpeg, ogg)
    gain = min(0.0, LOUDNESS - lufs, ROOM - peak)
    # In two steps: in one, ffmpeg counts up to 320 samples behind the end of some tracks, and the loop goes to the last sample.
    raw = run(ffmpeg, ['-af', '%s,volume=%.2fdB' % (FOLD, gain), '-f', 'f32le', 'pipe:1'], ogg)[0]
    out = run(ffmpeg, ['-c:a', 'libvorbis', '-q:a', str(quality), '-ar', '48000',
                       '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', '-f', 'ogg', 'pipe:1'], raw, ['-f', 'f32le', '-ar', '48000', '-ac', '2'])[0]
    rate, channels, _, samples, _ = g1l.ogg_info(out)
    if (rate, channels, samples) != (48000, 2, track.samples):
        raise RuntimeError('track %d became %d Hz, %d channels, %d samples instead of %d' % (
            track.number, rate, channels, samples, track.samples))
    fit = track.number >= MENUS and track.loop > 0 and lufs > CALM
    return fit, gain, g1l.kovs_wrap(out, track.loop)


def header(records, sizes):
    """records: [(stream, flags, title)], sizes: of the streams."""
    count = len(records)
    size = 0x18 + 4 * count + 8 + RECORD.size * count
    offsets, at = [], size
    for n in sizes:
        offsets.append(at)
        at += n
    if at >= 1 << 32:
        raise SystemExit('the file would be larger than 4 GB')
    return b''.join([g1l.MAGIC, struct.pack('<4I', at, size, 0, count), struct.pack('<%dI' % count, *offsets),
                     MARK, struct.pack('<I', VERSION)] + [RECORD.pack(n, f, t.encode('ascii')) for n, f, t in records])


def read_pack(path):
    """[(stream, flags, title, offset, end)]; ValueError when the file is not whole. The DLL makes the same checks."""
    with open(path, 'rb') as f:
        real = os.fstat(f.fileno()).st_size
        head = f.read(0x18)
        if len(head) < 0x18 or head[:8] != g1l.MAGIC:
            raise ValueError('not a music file')
        size, hsize, _, count = struct.unpack_from('<4I', head, 8)
        if size != real:
            raise ValueError('it has %d bytes instead of %d' % (real, size))
        if not 0 < count <= 1000 or hsize != 0x18 + 4 * count + 8 + RECORD.size * count or hsize >= size:
            raise ValueError('the header is damaged')
        d = f.read(hsize - 0x18)
        offsets = struct.unpack_from('<%dI' % count, d) + (size,)
        if d[4 * count:4 * count + 8] != MARK + struct.pack('<I', VERSION):
            raise ValueError('no titles, or titles of another version')
        out = []
        for i in range(count):
            number, flags, title = RECORD.unpack_from(d, 4 * count + 8 + RECORD.size * i)
            title = title.rstrip(b'\0')
            if not title or len(title) > TITLE + 4 or any(not 32 <= c < 127 for c in title):
                raise ValueError('title %d is damaged' % i)
            f.seek(offsets[i])
            k = f.read(0x20)
            if k[:4] != b'KOVS' or offsets[i] + 0x20 + struct.unpack_from('<I', k, 4)[0] != offsets[i + 1]:
                raise ValueError('track %d is damaged' % i)
            out.append((number, flags, title.decode('ascii'), offsets[i], offsets[i + 1]))
    return out


def cmd_list(a):
    _, found = tracks(a.game)
    for t in found:
        print('%4d  %6.1f s  %s' % (t.number, t.samples / 48000, t.title))
    print('%d tracks, %.0f minutes' % (len(found), sum(t.samples for t in found) / 48000 / 60))


def cmd_build(a):
    if g1l.refused_out(a.out):
        raise SystemExit('refusing to write %s: it is in the game folder and not in the work folder' % a.out)
    bank, found = tracks(a.game)
    if not (os.path.exists(a.ffmpeg) or shutil.which(a.ffmpeg)):
        raise SystemExit('ffmpeg is not there: %s' % a.ffmpeg)
    parts, start = a.out + '.parts', time.time()
    os.makedirs(parts, exist_ok=True)

    def one(t, ogg):
        fit, gain, blob = convert(a.ffmpeg, a.quality, t, ogg)
        path = os.path.join(parts, '%d.%g.%d.kovs' % (t.number, a.quality, fit))
        with open(path + '.tmp', 'wb') as f:
            f.write(blob)
        os.replace(path + '.tmp', path)
        return gain, len(blob)

    def done():
        return {int(n.split('.')[0]): (int(n.split('.')[-2]), os.path.join(parts, n)) for n in os.listdir(parts)
                if n.endswith('.%g.%d.kovs' % (a.quality, 0)) or n.endswith('.%g.%d.kovs' % (a.quality, 1))}
    todo = [t for t in found if t.number not in done()]
    print('%d tracks, %d of them already converted' % (len(found), len(found) - len(todo)), flush=True)
    count = len(found) - len(todo)
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for k in range(0, len(todo), a.jobs):          # a few at a time: a track is 10 MB
            if a.seconds and time.time() - start > a.seconds:
                print('stopped after %d s; call it again to go on' % (time.time() - start))
                raise SystemExit(3)
            some = [(t, bank.ogg(t.number)) for t in todo[k:k + a.jobs]]
            for (t, _), (gain, size) in zip(some, pool.map(lambda x: one(*x), some)):
                count += 1
                print('@@ %d/%d %s' % (count, len(found), t.title))
                print('%4d  %+5.1f dB  %5.1f MB  %s' % (t.number, gain, size / 1e6, t.title), flush=True)
    files = done()
    # Battle themes first, then what is calm or belongs to menus and scenes, then the downloaded ones: they have numbers only.
    found.sort(key=lambda t: (t.title.startswith('DLC '), not files[t.number][0], t.number))
    head = header([(t.number, BATTLE if files[t.number][0] else 0, t.title) for t in found],
                  [os.path.getsize(files[t.number][1]) for t in found])
    with open(a.out + '.part', 'wb') as f:
        f.write(head)
        for t in found:
            with open(files[t.number][1], 'rb') as p:
                shutil.copyfileobj(p, f, 1 << 20)
    read_pack(a.out + '.part')
    os.replace(a.out + '.part', a.out)
    shutil.rmtree(parts, ignore_errors=True)
    print('wrote %s: %d tracks, %.0f MB, %d s' % (a.out, len(found), os.path.getsize(a.out) / 1e6, time.time() - start))


def cmd_check(a):
    try:
        found = read_pack(a.file)
    except (OSError, ValueError) as e:
        raise SystemExit('%s: %s' % (a.file, e))
    with open(a.file, 'rb') as f:
        for number, flags, title, at, end in found:
            f.seek(at)
            blob = f.read(end - at)
            ogg, loop = g1l.unxor(blob), struct.unpack_from('<I', blob, 8)[0]
            rate, channels, _, samples, _ = g1l.ogg_info(ogg)
            if (rate, channels) != (48000, 2) or loop >= samples:
                raise SystemExit('track %d: %d Hz, %d channels, loop %d of %d' % (number, rate, channels, loop, samples))
            if a.ffmpeg:
                print('%4d  %5.1f LUFS  peak %5.1f  %s%s' % (number, *loudness(a.ffmpeg, ogg, ''), title,
                                                             '' if flags & BATTLE else '  (not at random)'), flush=True)
    print('%s: %d tracks, whole' % (a.file, len(found)))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list')
    p.add_argument('game')
    p = sub.add_parser('build')
    p.add_argument('game')
    p.add_argument('--ffmpeg', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--quality', type=float, default=5)
    p.add_argument('--jobs', type=int, default=2, help='tracks at the same time')
    p.add_argument('--seconds', type=int, default=0, help='stop after this time; the next call goes on')
    p = sub.add_parser('check')
    p.add_argument('file')
    p.add_argument('--ffmpeg')
    a = ap.parse_args()
    {'list': cmd_list, 'build': cmd_build, 'check': cmd_check}[a.cmd](a)


if __name__ == '__main__':
    main()
