"""HD textures made on the player's own graphics card: page "HD pack" of the launcher, command "hd".

    dw6manager.py hd --json --settings FILE --groups stages,officers,menus,added [--control]     make what is missing
    dw6manager.py hd --json --settings FILE --bench [--control]                                  how fast is this card?

The work is done by tools/upscale/hd_pack.py in a process of its own, below <game>\\dw6overhaul_install\\work_hd, which is deleted
afterwards. What it finished goes into the game also when it was stopped or failed half-way, so the next run goes on from there. The
files belong to the component "textures_gpu"; a texture pack and this can be installed together, each picture comes from the one
that was there first.

Real-ESRGAN is not part of the overhaul: it is downloaded from the page of its makers when the player asks for this, and checked
against the checksum of the version it was tested with. The tool that packs and unpacks textures is built into the launcher.

--bench answers with {"event": "bench", "card": seconds, "processor": seconds}; the launcher reckons the time of a run from it with
the numbers of the same textures on the PC the groups were timed on ("hd" in catalogue.json). Standard library only.
"""
import hashlib
import os
import shutil
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_inputs as I       # noqa: E402
import mgr_install as M      # noqa: E402

GROUPS = ('stages', 'officers', 'menus', 'added')
PART, WORK = 'textures_gpu', M.HD_DIR
ESRGAN_URL = ('https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/'
              'realesrgan-ncnn-vulkan-20220424-windows.zip')
ESRGAN_SHA256 = 'abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d'
ESRGAN_FILES = ('realesrgan-ncnn-vulkan.exe', 'vcomp140.dll', 'README_windows.md', 'models/realesrgan-x4plus.bin', 'models/realesrgan-x4plus.param',
                'models/realesrgan-x4plus-anime.bin', 'models/realesrgan-x4plus-anime.param')
ROOM = 6e9              # free on the drive of the game, at least: the unpacked archive and a slice of pictures
FULL = 10e9             # and what a first run makes of everything


def chosen(text):
    if not text:
        return list(GROUPS)
    out = [g for g in text.split(',') if g]
    wrong = [g for g in out if g not in GROUPS]
    if wrong:
        raise ValueError('unknown group: %s (known: %s)' % (', '.join(wrong), ', '.join(GROUPS)))
    return out


def fetch(m, url=ESRGAN_URL, sha=ESRGAN_SHA256):
    """Real-ESRGAN into <release>\\bin\\realesrgan, the files that are needed. -> None, or why not"""
    home = os.path.join(M.REPO, 'bin', 'realesrgan')
    part = home + '.part'
    M.remove_tree(part)
    zipped = os.path.join(part, 'download.zip')
    m.log('downloading Real-ESRGAN: ' + url)
    try:
        os.makedirs(part)
        h, got = hashlib.sha256(), 0
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'DW6-Overhaul'}), timeout=30) as src, open(zipped, 'wb') as dst:
            size = int(src.headers.get('Content-Length') or 0)
            for block in iter(lambda: src.read(1 << 18), b''):
                if m.cancelled:
                    return 'stopped'
                dst.write(block)
                h.update(block)
                got += len(block)
                m.hd_step('Downloading Real-ESRGAN, %d of %d MB' % (got >> 20, max(size, got) >> 20))
        if h.hexdigest() != sha:
            return 'the download of Real-ESRGAN is damaged or has changed. Try it again later'
        with zipfile.ZipFile(zipped) as z:
            for name in ESRGAN_FILES:
                path = os.path.join(part, *name.split('/'))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with z.open(name) as src, open(path, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
        os.remove(zipped)
        M.remove_tree(home)
        os.replace(part, home)
        return None
    except (OSError, KeyError, zipfile.BadZipFile) as ex:
        m.log('%s: %s' % (type(ex).__name__, ex))
        return 'Real-ESRGAN could not be downloaded from github.com. Is this PC online?'
    finally:
        M.remove_tree(part)


class Lines:
    """What hd_pack.py says, as progress."""

    def __init__(self, m):
        self.m, self.total, self.bench, self.made, self.last = m, 0.0, None, None, ''

    def __call__(self, line):
        if not line.startswith('[hd] '):
            self.last = line.strip() or self.last
            return
        word, _, rest = line[5:].partition(' ')
        if word == 'total':
            self.total = float(rest)
            self.m.tell('stage', phase='hd', title='HD textures')
        elif word == 'at':
            done, _, name = rest.partition(' ')
            self.m.hd_step(name)
            self.m.tell('progress', phase='hd', done=float(done), total=self.total)
        elif word == 'bench':
            self.bench = [float(x) for x in rest.split()]
        elif word == 'made':
            self.made = rest


def start(m, bench=False):
    """What has to be there first. -> why it cannot begin, or None"""
    game = m.o.game
    if not os.path.isfile(os.path.join(game, 'dinput8.dll')):
        return 'Install the overhaul first: it is what shows the HD textures in the game'
    tex, esr = I.gpu_tools()
    if not tex:
        return I.check_gpu().title
    if not bench:
        have = os.path.join(game, 'mods', 'textures')
        first = not os.path.isdir(have) or len(os.listdir(have)) < 1000
        need = ROOM + (FULL if first else 0)
        free = shutil.disk_usage(game).free
        if free < need:
            return 'Too little room: %.0f GB have to be free on the drive of the game, %.0f GB are' % (need / 1e9, free / 1e9)
    return None if esr else fetch(m)


def run(m, args, work):
    argv = [m.build_command()[0], '-I', '-B', '-X', 'utf8', '-u', os.path.join(M.TOOLS, 'upscale', 'hd_pack.py'), *args]
    lines = Lines(m)
    env = {'DW6_ROOT': work, 'DW6_GAME': m.o.game, 'DW6_MODS': os.path.join(m.o.game, 'mods'),
           'DW6_TEX_JOBS': os.environ.get('DW6_TEX_JOBS') or str(max(1, min(6, (os.cpu_count() or 2) // 2)))}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)          # build_env takes them from here
    try:
        return m.run_command(argv, lines), lines
    finally:
        for k, v in old.items():
            os.environ.pop(k) if v is None else os.environ.update({k: v})


def make(m, groups, bench=False):
    """Exit codes: 0 done, 1 not everything, 2 nothing to begin with, 3 stopped"""
    if not hasattr(m, 'hd_step'):
        m.hd_step = lambda text: None
    game = m.o.game
    if not game or not os.path.isfile(os.path.join(game, 'DW6_WIN.exe')):
        raise ValueError('the game folder is not chosen, or DW6_WIN.exe is not in it')
    m.hd_step('Getting ready')
    why = start(m, bench)
    if m.cancelled:
        return 3
    if why:
        raise RuntimeError(why)
    st = M.State(game)
    recorded, own = os.path.exists(st.path), os.path.isdir(st.dir)
    work = os.path.join(st.dir, WORK)
    done = os.path.join(work, 'done')
    if os.path.isdir(done):             # the PC went off during the last run
        put(m, st, done, None, recorded)
    M.remove_tree(work)
    os.makedirs(work)
    try:
        m.hd_step('Reading the textures of your game')
        code, lines = run(m, ['bench'] if bench else ['make', '--groups', ','.join(groups), '--out', done], work)
        if bench:
            if code == 0 and lines.bench:
                m.tell('bench', card=lines.bench[0], processor=lines.bench[1])
                return 0
        else:
            n = put(m, st, done, os.path.join(work, 'extracted', 'upscale', 'keys.txt') if code == 0 else None, recorded)
            m.log('%d HD textures went into the game' % n)
        if m.cancelled:
            return 3
        if code:
            raise RuntimeError(lines.last[:1].upper() + lines.last[1:] if code == 4 and lines.last else 'The textures could not be made: ' + (lines.last or 'no reason was given'))
        m.log('HD textures: ' + (lines.made or ''))
    finally:
        M.remove_tree(work)
        if not own and os.path.isdir(st.dir) and not os.listdir(st.dir):
            os.rmdir(st.dir)
    if recorded and 'added' in groups:
        m.hd_step('Pictures of the added officers')
        return m.sharpen(0)
    return 0


def put(m, st, done, keys, recorded):
    """The finished textures into the game, and out with those that were made for something that is no longer there. Moved, not
    copied: they are on the same drive. An install made by hand has no record, and gets none by this."""
    names = [os.path.relpath(os.path.join(dp, f), done).replace('\\', '/') for dp, _dn, fn in os.walk(done) for f in fn]
    keep = None
    if keys and os.path.exists(keys):
        with open(keys, encoding='ascii') as f:
            keep = set(f.read().split())
    old = [rel for rel, e in st.d['files'].items() if e['component'] == PART and rel.endswith('.dds') and keep
           and os.path.basename(rel)[:-4].lower() not in keep]
    pictures = sum(n.endswith('.dds') for n in names)
    stopped, m.cancelled = m.cancelled, False       # what is finished goes in all the same
    try:
        if pictures or old:
            m.before_writing()
        if m.cancelled:
            return 0
        for rel in sorted(names):
            path, dst = os.path.join(done, *rel.split('/')), os.path.join(m.o.game, 'mods', 'textures', *rel.split('/'))
            if recorded:
                s = os.stat(path)
                m._put(st, 'mods/textures/' + rel, lambda t, path=path: os.replace(path, t), PART, 'card', s.st_size, '%d:%d' % (s.st_size, s.st_mtime_ns))
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(path, dst)
        for rel in old:
            path = os.path.join(m.o.game, *rel.split('/'))
            if not st.d['files'][rel].get('under') and not st.d['files'][rel].get('backup'):
                if os.path.exists(path):
                    os.remove(path)
                del st.d['files'][rel]
        if recorded:
            if pictures or PART in st.d['components']:
                m.patch(st, [*([] if 'laa' in st.d['components'] else ['laa']), PART])
            st.save()
        elif pictures:
            M.ini_set(os.path.join(m.o.game, M.C.INI), 'Quality', 'texture_replace', '1')
        return pictures
    finally:
        m.cancelled = m.cancelled or stopped


def job(a, paths, say):
    """For the launcher (mgr_json.py)"""
    import mgr_jobs
    groups = chosen(a.groups)
    _parts, meter, tell = mgr_jobs.prepare(a, paths, say)
    lock = mgr_jobs.Lock(paths['game'])         # noqa: F841 - held until the end
    mgr_jobs.end_together()
    m = mgr_jobs.manager(mgr_jobs.options(paths, a), meter, tell, say)
    if a.control:
        mgr_jobs.listen(m)
    meter.weight = {'hd': 1}

    def step(text):
        if meter.phase:
            meter.text = text
        else:
            say('progress', done=0, text=text, left=None)
    m.hd_step = step
    return make(m, groups, a.bench)
