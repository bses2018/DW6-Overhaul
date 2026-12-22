"""Convert PS2 movies to WMV for the PC movie path: the Python port of convert_movies.sh (same ffmpeg arguments).

    python -I tools/ps2/convert_movies.py <ffmpeg.exe> <pss dir> <out dir> <tmp dir> <map file> [<map file> ...]

<pss dir>/movieAAA.pss (AAA = LINKMOV archive index, as written by movies.py extract) becomes
<out dir>/movieNNN.wmv, named by PC id. Each map file (movie_ids.py maps: convert_map.txt for the Musou rows,
convert_map_battle.txt for the Tong Gate movies) has one "<archive> <pc id>" pair per line. Archive index !=
PC id: see docs/formats/ps2_movies.md.

Audio is PS-ADPCM, decoded by pss_audio.py (ffmpeg's mpeg demuxer does not expose it). Video: 640x336 ->
1280x672 lanczos, letterboxed to 1280x720; WMV2 12 Mbit/s + WMA2 192k (ffmpeg has no WMV3/VC-1 or WMA Pro
encoder). Idle process priority (what `start /low` in the bash script gives), 2 threads per ffmpeg.
Several movies convert at once (DW6_MOVIE_JOBS, default jobs() below): each movie is its own pss_audio + ffmpeg
pair writing its own files, and the thread count of each ffmpeg is fixed by its arguments (and the wmv2 encoder
has no threading), so the bytes do not depend on how many run side by side or on the machine's core count.
Existing non-empty outputs are skipped, so a run can be stopped and resumed. Standard library only.
"""
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
LOW = getattr(subprocess, 'IDLE_PRIORITY_CLASS', 0)     # Windows only; 0 elsewhere


def ffmpeg_args(ff, src, wav, dst):
    """The ffmpeg command line of convert_movies.sh, argument for argument."""
    return [ff, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-threads', '2', '-i', src, '-i', wav,
            '-map', '0:v', '-map', '1:a', '-vf', 'scale=1280:672:flags=lanczos,pad=1280:720:0:24',
            '-filter_threads', '2', '-threads', '2', '-c:v', 'wmv2', '-b:v', '12M', '-qmin', '1', '-qmax', '6',
            '-c:a', 'wmav2', '-b:a', '192k', dst]


def read_map(path):
    pairs = []
    for line in open(path, encoding='utf-8'):
        parts = line.split()
        if len(parts) >= 2:
            pairs.append((int(parts[0]), int(parts[1])))
    return pairs


def convert_one(ff, pss_dir, out, tmp, a, pc_id, log=print):
    src = os.path.join(pss_dir, 'movie%03d.pss' % a)
    n = 'movie%03d' % pc_id
    dst = os.path.join(out, n + '.wmv')
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        log('%s exists' % n)
        return 'exists'
    if not os.path.isfile(src):
        raise RuntimeError('%s: input missing: %s' % (n, src))
    wav, tw = os.path.join(tmp, n + '.wav'), os.path.join(tmp, n + '.wmv')
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'pss_audio.py'), src, wav],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, creationflags=LOW)
    if r.returncode:
        raise RuntimeError('%s: pss_audio.py failed (%d)' % (n, r.returncode))
    r = subprocess.run(ffmpeg_args(ff, src, wav, tw), stdin=subprocess.DEVNULL, creationflags=LOW)
    if r.returncode or not os.path.exists(tw) or os.path.getsize(tw) == 0:
        raise RuntimeError('%s FAILED (ffmpeg exit %d)' % (n, r.returncode))
    shutil.move(tw, dst)
    try:
        os.remove(wav)
    except OSError:
        pass
    log('%s <- archive %d done' % (n, a))
    return 'done'


def jobs():
    """Movies converted at once: DW6_MOVIE_JOBS, else a quarter of the logical CPUs (one ffmpeg keeps about 1.3
    cores busy), 1 to 4; DW6_JOBS, when set, caps it."""
    try:
        n = int(os.environ.get('DW6_MOVIE_JOBS') or 0)
    except ValueError:
        n = 0
    if n < 1:
        n = max(1, min(4, (os.cpu_count() or 4) // 4))
    try:
        cap = int(os.environ.get('DW6_JOBS') or 0)
    except ValueError:
        cap = 0
    return max(1, min(n, cap)) if cap > 0 else n


def main(argv):
    sys.stdout.reconfigure(encoding='utf-8')
    if len(argv) < 5:
        print(__doc__)
        return 2
    ff, pss_dir, out, tmp = argv[:4]
    os.makedirs(out, exist_ok=True)
    os.makedirs(tmp, exist_ok=True)
    todo = [ap for m in argv[4:] for ap in read_map(m)]
    lock = threading.Lock()
    stop = threading.Event()        # the first failure: start no further movies, let the running ones finish

    def log(s):
        with lock:
            print(s, flush=True)

    def one(ap):
        if stop.is_set():
            return False
        try:
            convert_one(ff, pss_dir, out, tmp, ap[0], ap[1], log=log)
            return True
        except RuntimeError as ex:
            stop.set()
            log(str(ex))
            return False
    n = jobs()
    log('%d movies, %d at a time' % (len(todo), n))
    with ThreadPoolExecutor(max_workers=n) as ex:
        ok = list(ex.map(one, todo))
    return 0 if all(ok) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
