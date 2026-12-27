"""Install, update and remove for the launcher: JSON lines out, "cancel" in (docs/launcher.md, "The command line").

    dw6manager.py install --json --settings FILE --parts a,b [--control]     these parts, on top of what is installed
    dw6manager.py install --json --settings FILE --update [--control]        what a newer version of the overhaul makes differently
    dw6manager.py remove  --json --settings FILE --parts a,b | --all [--control]
    dw6manager.py adopt   --json --settings FILE [--look] [--control]       take over an install made by hand (mgr_adopt.py); --look
                                                                            only says what is there
    dw6manager.py putback --json --settings FILE [--drop] [--control]       that install again as it was; --drop: delete its copies instead

A part is a component of mgr_components.py or a mod of mgr_mods.py. Lines, besides those of mgr_json.py:

    {"event": "progress", "done": 0..1, "text": what is being made, "left": seconds or null}
    {"event": "note", "text": something the player should know}
    {"event": "wait", "text": what the player has to do before it goes on}
    {"event": "found", "parts": [{"id", "files", "bytes", "same"}], "unknown": count, "names": [the first unknown files], "copies":
        bytes that taking over needs, "notes": [texts], "why": null or why it cannot be taken over}     adopt --look
    {"event": "left_out", "id": part, "why": in plain words}
    {"event": "log", "text": line for the log}
    {"event": "end", "ok": everything was done, "cancelled": bool, "code": exit code}

--control: a line "cancel" on standard input stops the job, and so does the end of the input: when the program that started the
job is gone, nobody could see it any more. Only one job at a time works on a game folder. Standard library only.
"""
import hashlib
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_adopt             # noqa: E402
import mgr_components as C   # noqa: E402
import mgr_install as M      # noqa: E402
import mgr_mods              # noqa: E402

B = M.B
# estimated seconds: copying a component, the texture pack, putting the sheets together (with pictures that stay 4x as large), making
# only the effects of an officer again, the walls behind the weapons for the first officer (tools/ui/keep.py)
COPY, PACK, SHEETS, TABLES = {'movies_x360': 60, 'movies_ps2': 40, 'ps2_voices': 6, 'ps2_music': 3}, 240, (50, 130), 4
WALLS = 60
TRUST = 60          # the estimates count as if so many seconds of them had been right already, until the real pace is known


class Lock:
    """One job per game folder. Windows drops the lock when the process ends, however it ends."""

    def __init__(self, game):
        name = hashlib.sha1(os.path.normcase(os.path.abspath(game)).encode()).hexdigest()[:16]
        self.f = open(os.path.join(tempfile.gettempdir(), 'dw6overhaul-%s.lock' % name), 'a+b')
        try:
            import msvcrt
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
        except ImportError:
            pass
        except OSError:
            self.f.close()
            raise RuntimeError('another install or uninstall is still working on this game folder')


def end_together():
    """Every converter this process starts ends with it, however it ends: one that went on alone would write into the work
    folder while the next job works there. The handle stays open until then."""
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes

    class Limits(ctypes.Structure):             # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('times', ctypes.c_int64 * 2), ('flags', wintypes.DWORD), ('sets', ctypes.c_size_t * 2),
                    ('processes', wintypes.DWORD), ('affinity', ctypes.c_size_t), ('classes', wintypes.DWORD * 2),
                    ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL('kernel32')
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    limits = Limits(flags=0x2000)               # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    job = kernel.CreateJobObjectW(None, None)
    if job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())


class Meter:
    """How far a job is and how long it still takes: from the estimates of build_all, what the manager tells, and how long the
    steps that are finished took in truth."""

    def __init__(self, say):
        self.say = say
        self.weight, self.phase, self.at = {}, None, 0.0        # {phase: estimated seconds}
        self.first = None                       # the first added officer that is made
        self.known, self.title_of = (), {}      # build steps of the components, and what they are part of
        self.steps, self.part, self.begun = {}, {}, {}          # of this phase: {step: estimated seconds, share done, start}
        self.title, self.text = '', ''
        self.done, self.sent, self.lock = 0.0, (0.0, ''), threading.RLock()
        self.since, self.idle, self.waits = None, 0.0, None     # start of the work; seconds waited for the player; since when
        self.pace = 1.0                         # seconds that an estimated second takes here
        threading.Thread(target=self.tick, daemon=True).start()

    def tick(self):
        """Many steps say nothing for a minute or more: they are taken to come along as estimated."""
        while True:
            time.sleep(1)
            with self.lock:
                if self.begun:
                    self.send()

    def plan(self, components, mods, steps=(), larger=False):
        self.known = list(steps)
        self.weight['build'] = sum(B.estimate(s) for s in self.known)
        self.weight['copy'] = sum(COPY.get(c, 2) for c in components)
        self.weight['pack'] = PACK if 'textures_pack' in components else 0
        self.first = next((i for i in mods if 'number' in (mgr_mods.BY_ID[i].row or ())), None)
        for i in mods:
            self.weight['mod:' + i] = sum(self.mod_steps(i).values())
        self.weight['compose'] = 2
        if mods:
            self.weight['sheets'] = SHEETS[larger]
        self.weight['remove'] = 0
        self.title_of = {s.id: C.BY_ID[C.BUILD_TO_COMPONENT[s.comp]].title for s in B.steps() if s.comp in C.BUILD_TO_COMPONENT}

    def mod_steps(self, i):
        steps = {s.id: B.estimate(s.id) for s in B.select([mgr_mods.BY_ID[i].build], None) if not s.id.startswith('base.')}
        if i == self.first:
            steps[i + '.art'] += WALLS
        return steps

    def stage(self, phase, title, tables=False, larger=False, **_more):
        now = time.time()
        self.go_on(now)
        self.since = self.since or now
        if tables:
            phase += ':tables'
        if self.phase and self.phase != phase:
            self.weight['over'] = self.weight.get('over', 0) + self.weight.pop(self.phase, 0)
            self.learn(now)
        self.phase, self.at, self.title, self.text = phase, 0.0, title, title
        if tables:
            self.steps = {}
            self.weight[phase] = TABLES
        elif phase.startswith('mod:'):
            self.steps = self.mod_steps(phase[4:])
            self.weight.setdefault(phase, sum(self.steps.values()))
        else:
            self.steps = {s: B.estimate(s) for s in self.known} if phase == 'build' else {}
            self.weight.setdefault(phase, 0)
        self.part, self.begun = {}, {}
        if phase == 'sheets':                   # says nothing on its way
            self.weight[phase] = self.steps[phase] = SHEETS[larger]
            self.begun[phase] = now
        self.send()

    def less(self, phase):
        """That one does not have to be made after all."""
        if phase != self.phase:
            self.weight.pop(phase, None)

    def wait(self):
        self.waits = self.waits or time.time()

    def go_on(self, now):
        if self.waits:
            self.idle, self.waits = self.idle + now - self.waits, None

    def learn(self, now):
        """The pace so far: another processor than that of the estimates, or several steps at once"""
        ready = self.weight.get('over', 0) + sum(e for s, e in self.steps.items() if self.part.get(s) == 1.0 and self.phase in self.weight)
        self.pace = min(5.0, max(0.1, (TRUST + now - self.since - self.idle) / (TRUST + ready)))

    def line(self, line):
        """A line of build_all."""
        with self.lock:
            self.build_line(line)

    def build_line(self, line):
        head, _, rest = line.partition(']')
        words = rest.split()
        if head not in ('[run', '[done', '[ok', '[part', '[skip', '[fail') or not words:
            return
        sid, now = words[0], time.time()
        title = self.title_of.get(sid, self.title) if self.phase == 'build' else self.title
        what = ''
        if head == '[part' and len(words) > 1 and '/' in words[1]:
            n, _, m = words[1].partition('/')
            if n.isdigit() and m.isdigit() and int(m):
                self.part[sid] = int(n) / int(m), (int(n) + 1) / int(m)
                what = ' '.join(words[2:])
        elif head == '[run':
            self.begun[sid] = now
        else:
            if head in ('[ok', '[skip') and sid in self.steps and self.phase in self.weight:      # up to date: it takes no time
                self.weight[self.phase] -= self.steps.pop(sid)
            self.part[sid] = 1.0
            self.begun.pop(sid, None)
            self.learn(now)
        if head in ('[run', '[part'):
            self.text = title + (': ' + what if what else '')
        self.send()

    def share(self):
        now, total = time.time(), sum(self.steps.values())

        def done(step, est):
            part = self.part.get(step, (0.0, 1.0) if step in self.begun else 0.0)
            if not isinstance(part, tuple):
                return part
            x = (now - self.begun.get(step, now)) / max(1, est * self.pace)     # as estimated; slower and slower when it takes longer
            return min(part[1], max(part[0], x if x < 0.9 else 1 - 0.09 / x))
        return sum(est * done(step, est) for step, est in self.steps.items()) / total if total else 0.0

    def progress(self, phase, done, total):
        self.go_on(time.time())
        if phase == 'pack' and self.phase == 'copy':
            self.stage('pack', 'HD textures')
        self.at = done / max(1, total)
        self.send()

    def send(self):
        if self.steps:
            self.at = self.share()
        total = sum(self.weight.values()) or 1
        ready = self.weight.get('over', 0) + self.weight.get(self.phase, 0) * min(1.0, self.at)
        self.done = max(self.done, min(0.999, ready / total))
        now = time.time()
        if self.text == self.sent[1] and now - self.sent[0] < 0.5:
            return
        self.sent = now, self.text
        spent = now - (self.since or now) - self.idle
        if len(self.weight) == 1:               # removing, looking, copying back: nothing but one count
            left = round(spent * (1 - self.done) / self.done) if self.done > 0.03 and spent > 10 else None
        else:
            left = max(5, round((total - ready) * self.pace))
        self.say('progress', done=round(self.done, 4), text=self.text, left=left)


def listen(m):
    """The other end of --control."""
    def wait():
        for line in sys.stdin:
            if line.strip() == 'cancel':
                break
        m.cancel()
    threading.Thread(target=wait, daemon=True).start()


def options(paths, a, **more):
    known = ('ps2', 'x360', 'jp', 'jp_ps2', 'empires', 'pack') + M.OTHER_GAMES
    return M.Options(game=paths['game'], bin_dir=a.bin_dir, ffmpeg=a.ffmpeg, **{k: paths.get(k) or None for k in known}, **more)


def outdated(m, inp=None):
    """The installed parts a newer version of the overhaul makes differently: [id]"""
    st = M.State(m.o.game)
    out = [c.id for c in C.COMPONENTS if c.id in st.d['components'] and st.d['components'][c.id].get('rev', 0) < c.rev and c.build]
    own = st.d.get('own')               # an install made by hand: its officers are made anew together with what they share
    if own:
        out += ([] if 'ps2_content' in out else ['ps2_content']) + own['mods']
    parts = {e['component'] for e in st.d['files'].values()}
    out += [c.id for c in C.COMPONENTS if c.id in parts and c.id not in st.d['components']]     # cut off while it was copied
    for name, (comp, _places) in M.BINARIES.items():
        src, ent = M.find_binary(name, m.o.bin_dir), st.d['files'].get(name)
        if src and ent and ent.get('ident') != '%d:%d' % (os.stat(src).st_size, os.stat(src).st_mtime_ns):
            out.append(comp)
    mods = mgr_mods.Mods(m)
    if mods.st.d.get('mods_busy') is not None:      # the last job was cut off: this finishes it
        return out + [x.id for x in mgr_mods.MODS if x.id in mods.st.d['mods_busy']]
    for i in mods.on():
        mod = mgr_mods.BY_ID[i]
        looks = mods.looks(mod)
        if not any(v['looks'] == looks for v in mods.variants(i).values()):
            out.append(i)
    return out


def prepare(a, paths, say):
    if not paths.get('game') or not os.path.isfile(os.path.join(paths['game'], 'DW6_WIN.exe')):
        raise ValueError('the game folder is not chosen, or DW6_WIN.exe is not in it')
    parts = [p for p in (a.parts or '').split(',') if p]
    wrong = [p for p in parts if p not in C.BY_ID and p not in mgr_mods.BY_ID]
    if wrong:
        raise ValueError('unknown part: %s' % ', '.join(wrong))
    meter = Meter(say)

    def tell(event, **values):
        if event not in ('stage', 'progress', 'plan', 'less'):
            if event == 'wait':
                with meter.lock:
                    meter.wait()
            return say(event, **values)
        with meter.lock:
            getattr(meter, event)(**values)
    return parts, meter, tell


def manager(o, meter, tell, say):
    def log(line):
        if line.startswith('       NOTE: '):        # of a converter, by way of build_all
            say('note', text=line.strip()[6:])
        say('log', text=line)
    m = M.Manager(o, log=log)
    m.tell = tell
    return m


def install(a, paths, say):
    parts, meter, tell = prepare(a, paths, say)
    lock = Lock(paths['game'])          # noqa: F841 - held until the end
    end_together()
    m = manager(options(paths, a), meter, tell, say)
    if a.control:
        listen(m)
    say('progress', done=0, text='Looking at your games', left=None)
    old, stuck = set(outdated(m)), False
    comps = [p for p in parts if p in C.BY_ID]
    if a.update:
        have = m.inputs().have()
        for c in [c for c in C.COMPONENTS if c.id in old]:
            lack = C.missing_needs(c, have)
            if lack:
                say('left_out', id=c.id, why='needs ' + ', '.join(C.NEED_TEXT.get(n, n) for n in lack))
                stuck = True
            else:
                comps.append(c.id)
    on = mgr_mods.Mods(m).on()
    new = [p for p in parts if p in mgr_mods.BY_ID and p not in on]
    if a.update and not comps and not old & set(on):
        if not stuck:
            say('note', text='Everything is up to date.')
        return 1 if stuck else 0
    m.o.components, m.o.mods = comps, on + new
    m.with_own()
    m.build_these = [i for i in m.o.mods if i not in on or i in old]
    code = m.install(on_line=meter.line)
    if a.update and not code and not stuck:
        say('note', text='The overhaul is up to date.')
    return code or (1 if stuck else 0)


def adopt(a, paths, say):
    _parts, meter, tell = prepare(a, paths, say)
    lock = Lock(paths['game'])          # noqa: F841
    m = manager(options(paths, a), meter, tell, say)
    if a.control:
        listen(m)
    meter.weight = {'look': 1} if a.look else {'look': 10, 'keep': 40}
    found = mgr_adopt.look(m)
    if not a.look:
        return mgr_adopt.take(m, found)
    count = {}
    for part in found.files.values():
        count[part] = count.get(part, 0) + 1
    say('found', why=found.no, unknown=len(found.unknown), names=found.unknown[:20], notes=found.notes,
        copies=0 if found.no else mgr_adopt.room(paths['game'], found), parts=[] if found.no else [
            {'id': i, 'files': count.get(i, count.get(mgr_adopt.OWN + i, 0)), 'bytes': found.size.get(i, found.size.get(mgr_adopt.OWN + i, 0)),
             'same': not found.differs.get(i)} for i in found.parts()])
    return 0


def putback(a, paths, say):
    _parts, meter, tell = prepare(a, paths, say)
    lock = Lock(paths['game'])          # noqa: F841
    m = manager(options(paths, a), meter, tell, say)
    if a.control:
        listen(m)
    if a.drop:
        return mgr_adopt.forget(m)
    meter.weight = {'remove': 20, 'back': 20}
    return mgr_adopt.put_back(m)


def remove(a, paths, say):
    parts, meter, tell = prepare(a, paths, say)
    if not parts and not a.all:
        raise ValueError('--parts or --all is missing')
    lock = Lock(paths['game'])          # noqa: F841
    end_together()
    m = manager(options(paths, a), meter, tell, say)
    if a.control:
        listen(m)
    meter.weight = {'remove': 1}
    if a.all:
        return m.uninstall()
    comps, mods = [p for p in parts if p in C.BY_ID], [p for p in parts if p in mgr_mods.BY_ID]
    return m.uninstall(comps, mods) if comps else m.remove_mods(mods)
