"""Match PS2 movies (extracted/ps2_movies or the disc) to PC movies by picture content.

The PS2 numbers its movies differently from the PC, so movie ids can't be compared
directly. For each movie this takes three frames (25/50/75 % of its duration),
centre-crops them to the PS2 aspect (640x336, 40:21), and shrinks them to 24x12
grayscale. It then pairs PS2 and PC movies whose fingerprints and durations agree.
PS2 movies with no PC partner are the PS2-only ones.

usage: python -I movie_match.py <ffmpeg.exe> <ps2.iso> <ps2_disc dir> <pc movie dir> <out.json>
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import movies  # noqa: E402

W, H = 24, 12


def frames(ff, src, dur, crop_pc):
    vf = ('crop=iw:iw*21/40,' if crop_pc else '') + 'scale=%d:%d:flags=area,format=gray' % (W, H)
    out = []
    for frac in (0.25, 0.5, 0.75):
        r = subprocess.run([ff, '-hide_banner', '-loglevel', 'error', '-ss', '%.2f' % (dur * frac), '-i', src,
                            '-frames:v', '1', '-vf', vf, '-f', 'rawvideo', '-'], capture_output=True)
        b = r.stdout[:W * H]
        out.append(list(b) if len(b) == W * H else None)
    return out


def dist(a, b):
    tot, n = 0.0, 0
    for x, y in zip(a, b):
        if x is None or y is None:
            continue
        mx, my = sum(x) / len(x), sum(y) / len(y)
        tot += sum(abs((p - mx) - (q - my)) for p, q in zip(x, y)) / len(x)
        n += 1
    return tot / n if n else 999.0


def main():
    ff, iso, disc, pcdir, out = sys.argv[1:6]
    ms = movies.movies(iso, disc)
    durs = [float(l.split()[2]) for l in open(os.path.join(os.path.dirname(out), 'ps2_movies.txt'))]
    tmp = tempfile.mkdtemp()
    ps2 = []
    for mid, src, off, size in ms:
        p = os.path.join(tmp, 'm.pss')
        with open(src, 'rb') as f:
            f.seek(off)
            with open(p, 'wb') as o:
                left = size
                while left:
                    c = f.read(min(left, 1 << 24))
                    o.write(c)
                    left -= len(c)
        ps2.append(frames(ff, p, durs[mid], False))
        print('ps2', mid, flush=True)
    os.remove(os.path.join(tmp, 'm.pss'))
    pc = []
    for i in range(192):
        p = os.path.join(pcdir, 'movie%03d.wmv' % i)
        r = subprocess.run([ff, '-hide_banner', '-i', p], capture_output=True, text=True)
        dur = 0.0
        for line in r.stderr.splitlines():
            if 'Duration:' in line:
                h, m, s = line.split('Duration:')[1].split(',')[0].strip().split(':')
                dur = int(h) * 3600 + int(m) * 60 + float(s)
        pc.append((dur, frames(ff, p, dur, True)))
        print('pc', i, flush=True)
    cands = sorted((dist(pc[i][1], ps2[j]) + abs(pc[i][0] - durs[j]) * 2, i, j)
                   for i in range(192) for j in range(len(ps2)))
    pc2ps, ps2pc = {}, {}
    for score, i, j in cands:
        if score > 25:
            break
        if i in pc2ps or j in ps2pc:
            continue
        pc2ps[i], ps2pc[j] = (j, round(score, 1)), i
    res = {'pc_to_ps2': pc2ps, 'ps2_only': [j for j in range(len(ps2)) if j not in ps2pc],
           'pc_unmatched': [i for i in range(192) if i not in pc2ps]}
    json.dump(res, open(out, 'w'), indent=0)
    print('matched', len(pc2ps), 'ps2_only', len(res['ps2_only']), 'pc_unmatched', res['pc_unmatched'])


if __name__ == '__main__':
    main()
