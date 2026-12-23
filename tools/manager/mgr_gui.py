"""The DW6 Overhaul manager window (tkinter). All the work is in mgr_install / mgr_inputs / mgr_components; this
file only shows it. Long jobs (checks of disc images, the build, the copy) run in a worker thread, which talks
to the window through a queue polled with after(); the thread never touches a widget.
Standard library only.
"""
import json
import os
import queue
import shutil
import sys
import threading
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_components as C   # noqa: E402
import mgr_inputs as I       # noqa: E402
import mgr_install as M      # noqa: E402
from version import VERSION  # noqa: E402

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
except ImportError:     # a Python without Tk: the CLI still works
    tk = None

SETTINGS = M.SETTINGS        # next to the manager (the release folder)
GREEN, RED, GREY, AMBER = '#1b7a1b', '#b00020', '#6b6b6b', '#9a6a00'
FIELDS = [   # key, label, kind, optional, help
    ('game', 'Game folder', 'dir', False, 'The PC game folder, the one with DW6_WIN.exe (the English PC release).'),
    ('ps2', 'PS2 disc (image or extracted folder)', 'iso', True, 'Your PS2 disc (North American disc, SLUS-21774): '
     'the .iso, or a folder with the disc\'s files. Unlocks the PS2 components.'),
    ('x360', 'Xbox 360 disc (image or extracted folder)', 'iso', True, 'Your Xbox 360 disc, for the HD movies: '
     'the .iso, or a folder with the disc\'s files (default.xex and movie\\).'),
    ('jp', 'Japanese PC release', 'dir', True, 'The installed Japanese PC game folder (Shin Sangoku Musou 5), for '
     'the Japanese voices.'),
    ('pack', 'Texture pack', 'pack', True, 'The downloaded texture pack: one part (.zip / .7z), or the folder '
     'that holds all the parts.'),
]


def load_settings():
    try:
        with open(SETTINGS, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


def free_gb(path):
    p = path
    while p and not os.path.exists(p):
        np = os.path.dirname(p)
        if np == p:
            break
        p = np
    try:
        return shutil.disk_usage(p).free / 1e9
    except (OSError, TypeError, ValueError):
        return None


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        self.mgr = None
        self.inputs = None
        self.check_gen = 0
        self.progress_total = 0
        self.progress_done = 0
        self.phase = None            # meter: 'build' / 'copy' / 'pack'
        self.running = {}            # meter: build steps running now (build_all runs several at once): id -> start
        self.job_t0 = None
        self.copy_frac = 0.0
        root.title('DW6 Overhaul Manager %s' % VERSION)
        root.geometry('1060x900')
        root.minsize(860, 640)
        s = load_settings()
        self.vars = {k: tk.StringVar(value=s.get(k, '') or '') for k, *_ in FIELDS}
        self.comp_vars = {c.id: tk.BooleanVar(value=False) for c in C.COMPONENTS}
        self.user_choice = s.get('components')
        self._build()
        self.root.after(100, self._poll)
        self.recheck()

    # ------------------------------------------------------------------------------------------ layout
    def _build(self):
        r = self.root
        top = ttk.LabelFrame(r, text='Your game files (only read, never changed)')
        top.pack(fill='x', padx=8, pady=(8, 4))
        self.status_labels = {}
        for i, (key, label, kind, optional, hint) in enumerate(FIELDS):
            ttk.Label(top, text=label + (' (optional)' if optional else '')).grid(row=2 * i + 1, column=0, sticky='w', padx=6)
            e = ttk.Entry(top, textvariable=self.vars[key], width=70)
            e.grid(row=2 * i + 1, column=1, sticky='ew', padx=4, pady=1)
            e.bind('<FocusOut>', lambda _e: self.recheck())
            e.bind('<Return>', lambda _e: self.recheck())
            bf = ttk.Frame(top)
            bf.grid(row=2 * i + 1, column=2, sticky='w')
            ttk.Button(bf, text='Browse...', command=lambda k=key, kd=kind: self.browse(k, kd)).pack(side='left')
            if kind in ('pack', 'iso'):
                ttk.Button(bf, text='Folder...', command=lambda k=key: self.browse(k, 'dir')).pack(side='left')
            lab = tk.Label(top, text=hint, fg=GREY, anchor='w', justify='left', wraplength=760)
            lab.grid(row=2 * i + 2, column=1, columnspan=3, sticky='w', padx=4)
            self.status_labels[key] = lab
        top.columnconfigure(1, weight=1)

        mid = ttk.LabelFrame(r, text='Components')
        mid.pack(fill='both', expand=True, padx=8, pady=4)
        canvas = tk.Canvas(mid, highlightthickness=0, height=300)
        sb = ttk.Scrollbar(mid, orient='vertical', command=canvas.yview)
        self.comp_frame = ttk.Frame(canvas)
        self.comp_frame.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=self.comp_frame, anchor='nw')
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        canvas.bind_all('<MouseWheel>', lambda e: canvas.yview_scroll(int(-e.delta / 120), 'units'))
        self.comp_widgets = {}
        for i, c in enumerate(C.COMPONENTS):
            cb = ttk.Checkbutton(self.comp_frame, text=c.title, variable=self.comp_vars[c.id],
                                 command=lambda cid=c.id: self.toggled(cid))
            cb.grid(row=3 * i, column=0, sticky='w', padx=4, pady=(6, 0))
            extra = ', '.join(x for x in (c.size and 'size ' + c.size, c.time) if x)
            d = tk.Label(self.comp_frame, text=c.desc + (' [%s]' % extra if extra else ''), justify='left',
                         anchor='w', wraplength=960)
            d.grid(row=3 * i + 1, column=0, sticky='w', padx=28)
            row = ttk.Frame(self.comp_frame)
            row.grid(row=3 * i + 2, column=0, sticky='w', padx=28)
            why = tk.Label(row, text='', fg=RED, anchor='w', justify='left')
            why.pack(side='left')
            if c.id == 'hdr':      # ReShade is not ours to ship: say whether it is there, and link its download
                ttk.Button(row, text='Get ReShade with full add-on support (reshade.me)',
                           command=self.open_reshade).pack(side='left', padx=(0, 8))
                self.reshade_label = tk.Label(row, text='', fg=GREY, anchor='w')
                self.reshade_label.pack(side='left')
            self.comp_widgets[c.id] = (cb, d, why)

        bar = ttk.Frame(r)
        bar.pack(fill='x', padx=8, pady=4)
        self.buttons = {}
        for key, text, cmd in (('install', 'Install', self.install), ('uninstall_sel', 'Uninstall ticked', self.uninstall_sel),
                               ('uninstall_all', 'Uninstall all', self.uninstall_all), ('cancel', 'Cancel', self.cancel)):
            b = ttk.Button(bar, text=text, command=cmd)
            b.pack(side='left', padx=2)
            self.buttons[key] = b
        self.buttons['cancel'].state(['disabled'])
        self.space = ttk.Label(bar, text='', foreground=GREY)
        self.space.pack(side='right')

        pf = ttk.Frame(r)
        pf.pack(fill='x', padx=8)
        self.prog = ttk.Progressbar(pf, mode='determinate')        # the whole job
        self.prog.pack(fill='x')
        self.activity = ttk.Progressbar(pf, mode='indeterminate')  # keeps moving while anything runs
        self.activity.pack(fill='x', pady=(2, 0))
        self.prog_text = ttk.Label(pf, text='', anchor='w')
        self.prog_text.pack(fill='x')
        self.log = ScrolledText(r, height=12, font=('Consolas', 9), state='disabled')
        self.log.pack(fill='both', expand=False, padx=8, pady=(4, 8))

    # ------------------------------------------------------------------------------------------ helpers
    def options(self):
        v = {k: self.vars[k].get().strip() or None for k in self.vars}
        ids = [cid for cid, var in self.comp_vars.items() if var.get()]
        # the work and staging folders are internal (dw6overhaul_install\\ in the game folder, deleted after a
        # successful install); the command line can still choose them
        return M.Options(game=v['game'], ps2=v['ps2'], x360=v['x360'], jp=v['jp'], pack=v['pack'], components=ids)

    def write(self, line):
        self.log.configure(state='normal')
        self.log.insert('end', line + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def remember(self):
        d = {k: self.vars[k].get() for k in self.vars}
        d['components'] = [cid for cid, var in self.comp_vars.items() if var.get()]
        save_settings(d)

    def open_reshade(self):
        webbrowser.open(I.RESHADE_URL)
        self.write('opened %s: download "ReShade with full add-on support", run it, choose DW6_WIN.exe and '
                   'Direct3D 9 (no effect packages needed), then press Install here' % I.RESHADE_URL)

    def reshade_missing(self):
        return bool(self.vars['game'].get().strip()) and not I.reshade_present(self.vars['game'].get().strip())

    def show_reshade(self):
        game = self.vars['game'].get().strip()
        if not game or not os.path.isfile(os.path.join(game, 'DW6_WIN.exe')):
            self.reshade_label.configure(text='', fg=GREY)
        elif self.reshade_missing():
            self.reshade_label.configure(text='ReShade is not installed in the game folder yet (needed for HDR).',
                                         fg=AMBER)
        else:
            self.reshade_label.configure(text='ReShade found in the game folder (d3d9.dll).', fg=GREEN)

    def browse(self, key, kind):
        cur = self.vars[key].get()
        start = cur if os.path.isdir(cur) else os.path.dirname(cur) if cur else None
        if kind == 'dir':
            p = filedialog.askdirectory(initialdir=start, mustexist=True)
        elif kind == 'iso':
            p = filedialog.askopenfilename(initialdir=start, filetypes=[('Disc image', '*.iso'), ('All files', '*.*')])
        elif kind == 'pack':
            p = filedialog.askopenfilename(initialdir=start, filetypes=[('Texture pack', '*.zip *.7z'), ('All files', '*.*')])
        else:
            p = filedialog.askopenfilename(initialdir=start, filetypes=[('Program', '*.exe')])
        if p:
            self.vars[key].set(os.path.normpath(p))
            self.recheck()

    def set_busy(self, busy):
        self.busy = busy
        for k, b in self.buttons.items():
            if k == 'cancel':
                b.state(['!disabled'] if busy else ['disabled'])
            else:
                b.state(['disabled'] if busy else ['!disabled'])

    # ------------------------------------------------------------------------------------------ checks
    def recheck(self):
        self.check_gen += 1
        gen = self.check_gen
        o = self.options()

        def work():
            inp = M.Inputs(o)
            self.q.put(('inputs', gen, inp))
        threading.Thread(target=work, daemon=True).start()

    def show_inputs(self, inp):
        self.inputs = inp
        checks = {'game': inp.pc, 'ps2': inp.ps2, 'x360': inp.x360, 'jp': inp.jp}
        for key, *_rest in FIELDS:
            lab = self.status_labels[key]
            hint = [f for f in FIELDS if f[0] == key][0][4]
            c = checks.get(key)
            if key == 'pack':
                if inp.pack:
                    lab.configure(text='OK: %(title)s %(version)s, %(parts)d part(s), %(files)d files (%(ps2_files)d made '
                                  'from PS2 data, installed only with a valid PS2 disc)' % inp.pack, fg=GREEN)
                elif inp.pack_error:
                    lab.configure(text=inp.pack_error, fg=RED)
                else:
                    lab.configure(text=hint, fg=GREY)
                continue
            if c is None or not self.vars[key].get().strip():
                lab.configure(text=hint, fg=GREY)
                continue
            text = ('OK: ' if c.ok else 'Not usable: ') + c.title
            if c.details and not c.ok:
                text += '\n' + ' '.join(c.details)
            if c.warnings:
                text += '\nNote: ' + ' '.join(c.warnings)
            lab.configure(text=text, fg=(AMBER if c.warnings else GREEN) if c.ok else RED)
        have = inp.have()
        if self.user_choice is not None:
            ids, self.user_choice = self.user_choice, None
        elif any(v.get() for v in self.comp_vars.values()):
            ids = [cid for cid, v in self.comp_vars.items() if v.get()]
            ids += [cid for cid in C.defaults(have) if cid not in ids and C.BY_ID[cid].id in self._newly_possible(have)]
        else:
            ids = C.defaults(have)
        self._last_have = have
        self.apply_selection(ids, have)
        self.show_reshade()
        if self.vars['game'].get():
            gb = free_gb(self.vars['game'].get())
            done = M.Manager(self.options()).installed() if inp.pc.ok else set()
            self.space.configure(text='%sfree on the game drive: %s' % (
                'installed: %s.  ' % ', '.join(c.title for c in C.COMPONENTS if c.id in done) if done else '',
                '%.0f GB' % gb if gb is not None else '?'))

    def _newly_possible(self, have):
        """Components whose inputs just became available (tick them, as a fresh start would)."""
        old = getattr(self, '_last_have', {})
        return {c.id for c in C.COMPONENTS if not C.missing_needs(c, have) and C.missing_needs(c, old)}

    def apply_selection(self, ids, have):
        sel, bad = C.resolve(ids, have)
        for c in C.COMPONENTS:
            cb, _d, why = self.comp_widgets[c.id]
            miss = C.missing_needs(c, have)
            can = not miss
            self.comp_vars[c.id].set(c.id in sel and c.id not in bad and can)
            if c.required or not can:
                cb.state(['disabled'])
            else:
                cb.state(['!disabled'])
            reason = bad.get(c.id) or (('Needs ' + ', '.join(C.NEED_TEXT.get(n, n) for n in miss) + '.') if miss else '')
            req = [C.BY_ID[x].title for x in c.requires if x != 'core']
            why.configure(text=reason or ('Requires: ' + ', '.join(req) if req else ''), fg=RED if reason else GREY)

    def toggled(self, cid):
        have = getattr(self, '_last_have', {})
        ids = {x for x, v in self.comp_vars.items() if v.get()}
        if self.comp_vars[cid].get():
            ids |= set(C.closure([cid]))
            ids -= set(C.BY_ID[cid].excludes)
        else:
            ids -= {cid} | set(C.dependents(cid))
        self.apply_selection(sorted(ids), have)
        self.remember()
        if cid == 'hdr' and self.comp_vars['hdr'].get() and self.reshade_missing():
            if messagebox.askyesno('DW6 Overhaul', 'The HDR add-on is installed by the manager, but it runs inside '
                                   'ReShade, which comes from its own site.\n\nOpen the ReShade download page now? '
                                   'Pick "ReShade with full add-on support", choose DW6_WIN.exe and Direct3D 9.'):
                self.open_reshade()

    # ------------------------------------------------------------------------------------------ jobs
    def run_job(self, name, fn):
        if self.busy:
            return
        self.remember()
        self.set_busy(True)
        o = self.options()
        self.mgr = M.Manager(o, log=lambda s: self.q.put(('log', s)))
        self.mgr.on_progress = lambda phase, done, total: self.q.put(('copy', phase, done, total))
        self.progress_done = 0
        self.phase = 'build' if name == 'install' else None
        self.running, self.copy_frac = {}, 0.0
        self.job_t0 = time.time()
        self.prog.configure(value=0)
        self.activity.start(12)
        self.write('==== %s ====' % name)

        def work():
            try:
                rc = fn(self.mgr)
            except Exception as ex:       # show it; the record on disk is saved as the copy goes
                self.q.put(('log', 'ERROR: %s: %s' % (type(ex).__name__, ex)))
                rc = 99
            self.q.put(('done', name, rc))
        threading.Thread(target=work, daemon=True).start()

    def on_build_line(self, line):
        # build_all's step lines: [run] (a step starts; several can run at once), [done] / [fail] (it ended),
        # [ok] / [skip] / [todo] (nothing to do). A step counts as done when it ends.
        if line.startswith(('[run]', '[done]', '[fail]', '[ok]', '[skip]', '[todo]')):
            parts = line.split()
            self.q.put(('step', parts[0], parts[1] if len(parts) > 1 else ''))

    def install(self):
        o = self.options()
        sel, bad = C.resolve(o.components, getattr(self, '_last_have', {}))
        if bad:
            messagebox.showwarning('DW6 Overhaul', 'Some ticked components cannot be installed:\n\n' +
                                   '\n'.join('%s: %s' % (C.BY_ID[c].title, w) for c, w in bad.items()))
            return
        if 'hdr' in sel and self.reshade_missing():
            a = messagebox.askyesnocancel('DW6 Overhaul', 'ReShade is not installed in the game folder yet. The HDR '
                                          'add-on needs ReShade with full add-on support.\n\nYes: open the ReShade '
                                          'download page now. Install it (choose DW6_WIN.exe and Direct3D 9), then '
                                          'press Install here again.\n\nNo: install without it. The add-on is copied '
                                          'and the game runs in SDR until ReShade is installed.')
            if a is None:
                return
            if a:
                self.open_reshade()
                return
        n = M.Manager(o).step_count(sel)
        self.progress_total = n + 1
        if not messagebox.askyesno('DW6 Overhaul', 'Install %d component(s) into\n%s?\n\n%s\n\nThe converters run '
                                   'first (%d steps; the PS2 parts take a while). Files the overhaul replaces are '
                                   'backed up and come back on uninstall; the temporary build files are deleted '
                                   'when the install is done.' % (
                                       len(sel), o.game, ', '.join(C.BY_ID[c].title for c in sel), n)):
            return

        def job(m):
            rc = m.install(on_line=self.on_build_line)
            return rc
        self.run_job('install', job)

    def uninstall_sel(self):
        ids = [cid for cid, v in self.comp_vars.items() if v.get() and cid != 'core']
        if not ids:
            messagebox.showinfo('DW6 Overhaul', 'Tick the components to remove (or use Uninstall all).')
            return
        dep = sorted({d for c in ids for d in C.dependents(c)} - set(ids))
        if not messagebox.askyesno('DW6 Overhaul', 'Remove %s%s and restore the original files?' % (
                ', '.join(C.BY_ID[c].title for c in ids),
                (' (and %s, which need them)' % ', '.join(C.BY_ID[c].title for c in dep)) if dep else '')):
            return
        self.run_job('uninstall', lambda m: m.uninstall(ids))

    def uninstall_all(self):
        if not messagebox.askyesno('DW6 Overhaul', 'Remove everything the manager installed in\n%s\nand restore '
                                   'the original files? Saves are kept.' % self.vars['game'].get()):
            return
        self.run_job('uninstall', lambda m: m.uninstall(None))

    def cancel(self):
        if self.mgr:
            self.mgr.cancel()
            self.write('cancelling...')

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == 'log':
                    self.write(msg[1])
                elif msg[0] == 'inputs':
                    if msg[1] == self.check_gen:
                        self.show_inputs(msg[2])
                elif msg[0] == 'step':
                    kind, sid = msg[1], msg[2]
                    if kind == '[run]':
                        self.running[sid] = time.time()
                    else:
                        self.running.pop(sid, None)
                        self.progress_done += 1
                    if self.progress_total:     # the build is 90 % of the bar, copying the files the last 10 %
                        self.prog.configure(value=90.0 * min(self.progress_done, self.progress_total) / self.progress_total)
                elif msg[0] == 'copy':
                    _k, phase, done, total = msg
                    self.phase = phase
                    self.copy_frac = done / total if total else 1.0
                    self.prog.configure(value=90.0 + (5.0 if phase == 'pack' else 0.0) + 5.0 * self.copy_frac)
                    self.copy_text = '%s: %d of %d files' % (
                        'Copying the built files into the game' if phase == 'copy' else 'Installing the texture pack',
                        done, total)
                elif msg[0] == 'done':
                    name, rc = msg[1], msg[2]
                    self.activity.stop()
                    self.job_t0 = None
                    self.set_busy(False)
                    if name == 'install':
                        self.prog.configure(value=100 if rc == 0 else self.prog['value'])
                    self.prog_text.configure(text='%s: %s' % (name, 'done' if rc == 0 else 'finished with problems (see the log)'))
                    self.write('==== %s finished (%s) ====' % (name, rc))
                    if name in ('install', 'uninstall'):
                        self.recheck()
        except queue.Empty:
            pass
        self._meter()
        self.root.after(100, self._poll)

    def _meter(self):
        """The text under the bars, refreshed every 0.1 s while a job runs: what it is doing and for how long, so a
        long step (the terrain compiler, the movies: 10-30 minutes each) never looks stuck."""
        if not self.busy or self.job_t0 is None:
            return

        def mmss(s):
            s = int(s)
            return '%d:%02d:%02d' % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else '%d:%02d' % (s // 60, s % 60)
        total = mmss(time.time() - self.job_t0)
        if self.phase in ('copy', 'pack'):
            text = '%s  (%s so far)' % (getattr(self, 'copy_text', 'Copying'), total)
        elif self.phase == 'build' and self.progress_total:
            steps = self.progress_total - 1     # progress_total counts the copy as one more step
            text = 'Converting your game files: %d of %d steps done' % (min(self.progress_done, steps), steps)
            if self.running:
                now = time.time()
                text += ' (running: %s)' % ', '.join('%s %s' % (sid, mmss(now - t0)) for sid, t0 in
                                                     sorted(self.running.items(), key=lambda kv: kv[1]))
            text += ',  %s so far. Some steps take 10-30 minutes; the moving bar shows it is still working.' % total
        else:
            text = 'Working...  %s' % total
        self.prog_text.configure(text=text)


def main(argv=None):
    if tk is None:
        print('This Python has no tkinter; use the command line (dw6manager.py --help).')
        return 2
    root = tk.Tk()

    def callback_error(exc, val, tb):    # under pythonw.exe stderr goes nowhere: show it instead
        import traceback
        text = ''.join(traceback.format_exception(exc, val, tb))
        if sys.stderr is not None:
            sys.stderr.write(text)
        messagebox.showerror('DW6 Overhaul Manager', text[-1500:], parent=root)
    root.report_callback_exception = callback_error
    App(root)
    root.mainloop()
    return 0
