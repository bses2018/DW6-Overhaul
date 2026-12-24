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
import mgr_mods              # noqa: E402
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
     'the Japanese voices and battle shouts. Optional if you give the Japanese PS2 disc, but it sounds clearer: '
     'with both, its clips are '
     'used for the original game\'s lines.'),
    ('jp_ps2', 'Japanese PS2 disc (image or extracted folder)', 'iso', True, 'Your Japanese PS2 disc (Shin Sangoku '
     'Musou 5 Special, either of its two discs), for the Japanese voices. On its own it is enough: every Japanese '
     'line is converted from it (22 kHz audio, so the PC release sounds clearer). With the Japanese PC release too, '
     'it adds the PS2-only lines in Japanese when the PS2 voices are installed. Only its voice and sound files are '
     'read. Keep '
     'the North American disc in the PS2 disc field.'),
    ('pack', 'Texture pack', 'pack', True, 'The downloaded texture pack: one part (.zip / .7z), or the folder '
     'that holds all the parts.'),
]
MOD_FIELDS = [      # the same, on the Mods tab
    ('empires', 'Empires PS3 disc (image or folder)', 'iso', True, 'Your disc of Dynasty Warriors 6: Empires for the PS3 '
     '(European disc, BLES-00540): a decrypted .iso, or a folder with the disc\'s files. Only needed for the mods below.'),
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


def wrap(label, box, column=None, less=0):
    """Break the lines of `label` at the width of `box`, whatever the window's size: from the left edge of the grid
    column it is in (column), less `less` pixels."""
    def fit(_e=None):
        left = box.grid_bbox(column, 0)[0] if column is not None else 0
        width = max(200, box.winfo_width() - left - less)
        if width != int(str(label.cget('wraplength'))):
            label.configure(wraplength=width)
    box.bind('<Configure>', fit, add='+')


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = None            # the name of the running job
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
        self.vars = {k: tk.StringVar(value=s.get(k, '') or '') for k, *_ in FIELDS + MOD_FIELDS}
        self.comp_vars = {c.id: tk.BooleanVar(value=False) for c in C.COMPONENTS}
        self.user_choice = s.get('components')
        self.mod_vars = {m.id: tk.BooleanVar(value=False) for m in mgr_mods.MODS}
        self.option_vars = {k: tk.BooleanVar(value=False) for k in mgr_mods.OPTIONS}
        self.mods_state, self.mods_on = None, []
        self.mods_shown = None      # the game folder whose installed mods the ticks were set from
        self._build()
        self.root.after(100, self._poll)
        self.recheck()

    # ------------------------------------------------------------------------------------------ layout
    def _build(self):
        r = self.root
        low = ttk.Frame(r)      # the progress and the log, shared by both tabs
        low.pack(side='bottom', fill='x')
        self.tabs = ttk.Notebook(r)
        self.tabs.pack(fill='both', expand=True, padx=8, pady=(8, 4))
        page, mods_page = ttk.Frame(self.tabs), ttk.Frame(self.tabs)
        self.tabs.add(page, text='  Installer  ')
        self.tabs.add(mods_page, text='  Mods  ')
        self.status_labels, self.canvases, self.buttons = {}, [], {}

        top = ttk.LabelFrame(page, text='Your game files (only read, never changed)')
        top.pack(fill='x', padx=8, pady=(8, 4))
        self._fields(top, FIELDS)
        bar = ttk.Frame(page)           # the buttons before the list: in a low window the list shrinks, not they
        bar.pack(side='bottom', fill='x', padx=8, pady=(4, 8))
        mid = ttk.LabelFrame(page, text='Components')
        mid.pack(fill='both', expand=True, padx=8, pady=4)
        self.comp_frame = self._scrolled(mid)
        self._mods_tab(mods_page)
        r.bind_all('<MouseWheel>', self.wheel)
        self.comp_widgets = {}
        for i, c in enumerate(C.COMPONENTS):
            cb = ttk.Checkbutton(self.comp_frame, text=c.title, variable=self.comp_vars[c.id],
                                 command=lambda cid=c.id: self.toggled(cid))
            cb.grid(row=3 * i, column=0, sticky='w', padx=4, pady=(6, 0))
            extra = ', '.join(x for x in (c.size and 'size ' + c.size, c.time) if x)
            d = tk.Label(self.comp_frame, text=c.desc + (' [%s]' % extra if extra else ''), justify='left',
                         anchor='w', wraplength=960)
            d.grid(row=3 * i + 1, column=0, sticky='w', padx=28)
            wrap(d, self.canvases[0], less=60)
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

        for key, text, cmd in (('install', 'Install', self.install), ('uninstall_sel', 'Uninstall ticked', self.uninstall_sel),
                               ('uninstall_all', 'Uninstall all', self.uninstall_all), ('cancel', 'Cancel', self.cancel)):
            b = ttk.Button(bar, text=text, command=cmd)
            b.pack(side='left', padx=2)
            self.buttons[key] = b
        self.space = ttk.Label(bar, text='', foreground=GREY)
        self.space.pack(side='right')

        pf = ttk.Frame(low)
        pf.pack(fill='x', padx=8)
        self.prog = ttk.Progressbar(pf, mode='determinate')        # the whole job
        self.prog.pack(fill='x')
        self.activity = ttk.Progressbar(pf, mode='indeterminate')  # keeps moving while anything runs
        self.activity.pack(fill='x', pady=(2, 0))
        self.prog_text = ttk.Label(pf, text='', anchor='w')
        self.prog_text.pack(fill='x')
        self.log = ScrolledText(low, height=6, font=('Consolas', 9), state='disabled')
        self.log.pack(fill='both', expand=False, padx=8, pady=(4, 8))
        self.show_buttons()

    def _fields(self, top, fields):
        for i, (key, label, kind, optional, hint) in enumerate(fields):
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
            wrap(lab, top, 1, 16)
            self.status_labels[key] = lab
        top.columnconfigure(1, weight=1)

    def _scrolled(self, parent):
        """A scrolled area that fills `parent`; returns the frame to fill. One per tab, in tab order."""
        canvas = tk.Canvas(parent, highlightthickness=0, height=300)
        sb = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        frame = ttk.Frame(canvas)
        frame.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=frame, anchor='nw')
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.canvases.append(canvas)
        return frame

    def wheel(self, e):
        canvas = self.canvases[self.tabs.index('current')]
        if canvas.yview() != (0.0, 1.0):        # everything fits: nothing to scroll
            canvas.yview_scroll(int(-e.delta / 120), 'units')

    def _mods_tab(self, page):
        intro = tk.Label(page, text='Optional extras, made from your own disc of Dynasty Warriors 6: Empires for the PS3, on top of '
                 'the PS2 content. Without them the overhaul is complete. "Apply mods" turns the ticked ones on and the '
                 'others off. What was on once can be turned on again without the disc.',
                 justify='left', anchor='w', wraplength=980)
        intro.pack(fill='x', padx=8, pady=(8, 4))
        wrap(intro, page, less=24)
        disc = ttk.LabelFrame(page, text='Your Empires disc (only read, never changed)')
        disc.pack(fill='x', padx=8, pady=4)
        self._fields(disc, MOD_FIELDS)
        bar = ttk.Frame(page)
        bar.pack(side='bottom', fill='x', padx=8, pady=(4, 8))
        mid = ttk.LabelFrame(page, text='Mods')
        mid.pack(fill='both', expand=True, padx=8, pady=4)
        f = self._scrolled(mid)
        for key, text, cmd in (('mods', 'Apply mods', self.apply_mods), ('mods_cancel', 'Cancel', self.cancel)):
            self.buttons[key] = ttk.Button(bar, text=text, command=cmd)
            self.buttons[key].pack(side='left', padx=2)
        self.mods_note = tk.Label(bar, text='', fg=GREY, justify='left', anchor='w', wraplength=800)
        self.mods_note.pack(side='left', padx=8)
        self.mod_widgets, self.option_frames = {}, {}
        for i, m in enumerate(mgr_mods.MODS):
            box = ttk.Frame(f)
            box.grid(row=i, column=0, sticky='w')
            cb = ttk.Checkbutton(box, text=m.title, variable=self.mod_vars[m.id])
            cb.grid(row=0, column=0, sticky='w', padx=4, pady=(8, 0))
            desc = tk.Label(box, text=m.desc, justify='left', anchor='w', wraplength=960)
            desc.grid(row=1, column=0, sticky='w', padx=28)
            state = tk.Label(box, text='', fg=GREY, justify='left', anchor='w', wraplength=960)
            state.grid(row=2, column=0, sticky='w', padx=28)
            for lab in (desc, state):
                wrap(lab, self.canvases[1], less=60)
            self.mod_widgets[m.id] = (cb, state)
            if not m.options:
                continue
            opts = ttk.Frame(box)
            arrow = ttk.Button(box, text='Options \u25b8', command=lambda mid=m.id: self.show_options(mid))
            arrow.grid(row=3, column=0, sticky='w', padx=28, pady=2)
            self.option_frames[m.id] = (arrow, opts)
            for j, (key, title, text) in enumerate(m.options):
                ttk.Checkbutton(opts, text=title, variable=self.option_vars[key],
                                command=lambda k=key: self.option_toggled(k)).grid(row=2 * j, column=0, sticky='w')
                lab = tk.Label(opts, text=text, justify='left', anchor='w', fg=GREY, wraplength=900)
                lab.grid(row=2 * j + 1, column=0, sticky='w', padx=24)
                wrap(lab, self.canvases[1], less=110)

    def show_options(self, mid, on=None):
        arrow, frame = self.option_frames[mid]
        on = not frame.winfo_manager() if on is None else on
        if on:
            frame.grid(row=4, column=0, sticky='w', padx=48)
        else:
            frame.grid_forget()
        arrow.configure(text='Options \u25be' if on else 'Options \u25b8')

    # ------------------------------------------------------------------------------------------ helpers
    def options(self):
        v = {k: self.vars[k].get().strip() or None for k in self.vars}
        ids = [cid for cid, var in self.comp_vars.items() if var.get()]
        # the work and staging folders are internal (dw6overhaul_install\\ in the game folder, deleted after a
        # successful install); the command line can still choose them
        return M.Options(game=v['game'], ps2=v['ps2'], x360=v['x360'], jp=v['jp'], pack=v['pack'], components=ids,
                         jp_ps2=v['jp_ps2'], empires=v['empires'])      # the installed mods stay as they are

    # ------------------------------------------------------------------------------------------ mods
    def mods_ready(self):
        """The ticks stand for the game folder in the field (they are set from it once it is checked)."""
        return self.mods_shown is not None and self.mods_shown == self.vars['game'].get().strip()

    def mods_info(self, inp):
        """What the Mods tab shows; read in the worker thread. None without a usable game folder."""
        if not inp.pc.ok:
            return None
        mods = mgr_mods.Mods(M.Manager(inp.options, log=lambda _s: None))
        why = {m.id: mods.why_not(m, inp.empires, inp.ffmpeg) for m in mgr_mods.MODS}
        return {'game': inp.options.game, 'on': mods.on(), 'why': why, 'overhaul': mods.no_overhaul(), 'busy': mods.st.d.get('mods_busy') is not None,
                'built': [m.id for m in mgr_mods.MODS if mods.variants(m.id)],
                'foreign': [m.id for m in mgr_mods.MODS if mods.foreign(m)],
                'options': {k: mods.option(k) for k in mgr_mods.OPTIONS}}

    def show_mods(self, info):
        self.mods_state, self.mods_on = info, info['on'] if info else []
        if info and self.mods_shown != info['game']:
            self.mods_shown = info['game']
            for mid, var in self.mod_vars.items():
                var.set(mid in info['on'])
            for key, var in self.option_vars.items():
                var.set(info['options'][key])
            for mid in self.option_frames:
                if any(info['options'][k] for k, _t, _d in mgr_mods.BY_ID[mid].options):
                    self.show_options(mid, True)
        for m in mgr_mods.MODS:
            cb, state = self.mod_widgets[m.id]
            why = info['overhaul'] or info['why'][m.id] if info else 'choose the game folder first (Installer tab)'
            can = bool(info) and m.id not in info['foreign']
            cb.state(['!disabled'] if can else ['disabled'])
            if info and m.id in info['on']:
                text, colour = ('Not finished: apply again', AMBER) if info['busy'] else ('Installed', GREEN)
            elif why:
                text, colour = why[0].upper() + why[1:] + '.', AMBER if info and not can else GREY
            else:
                text = 'Ready to install (%s)' % ('at once, no disc needed' if m.id in info['built'] else m.time)
                colour = GREEN
            state.configure(text=text, fg=colour)
        self.show_buttons()

    def mods_shut(self):
        """Why "Apply mods" is greyed out, or None. With a mod on it stays usable, to turn that off."""
        if not self.mods_state:
            return 'Choose the game folder on the Installer tab first.'
        if self.mods_state['overhaul'] and not self.mods_on:
            return self.mods_state['overhaul'][0].upper() + self.mods_state['overhaul'][1:] + ' (Installer tab).'
        return None

    def option_toggled(self, key):
        if self.option_vars[key].get():     # an option means wanting him
            self.mod_vars[mgr_mods.OPTIONS[key].id].set(True)

    def apply_mods(self):
        if not self.mods_ready():
            messagebox.showinfo('DW6 Overhaul', 'Choose the game folder first.')
            return
        ids = [m.id for m in mgr_mods.MODS if self.mod_vars[m.id].get()]
        why = {i: self.mods_state['why'][i] for i in ids if self.mods_state['why'][i]}
        if why:
            messagebox.showinfo('DW6 Overhaul', '\n\n'.join('%s: %s.' % (mgr_mods.BY_ID[i].title, w) for i, w in why.items()))
            return
        names = lambda x: ', '.join(mgr_mods.BY_ID[i].title for i in x) or 'none'
        if not messagebox.askyesno('DW6 Overhaul', 'Mods that are on afterwards: %s.\nTurned off: %s.\n\nClose the game '
                                   'first. Go on?' % (names(ids), names([i for i in self.mods_on if i not in ids]))):
            return
        self.progress_total = M.Manager(self.options()).mod_step_count(ids) + 1
        options = {k: var.get() for k, var in self.option_vars.items()}

        def job(m):
            m.o.mods, m.o.mod_options = ids, options
            return m.apply_mods(on_line=self.on_build_line)
        self.run_job('mods', job)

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

    def set_busy(self, name):
        """name: the job that runs now, or None. No tab can start another one meanwhile."""
        self.busy = name
        self.show_buttons()

    def show_buttons(self):
        shut = self.mods_shut()
        for k, b in self.buttons.items():
            if k in ('cancel', 'mods_cancel'):      # each tab cancels its own job
                on = self.busy and (self.busy == 'mods') == (k == 'mods_cancel')
            else:
                on = not self.busy and not (k == 'mods' and shut)
            b.state(['!disabled'] if on else ['disabled'])
        if self.busy:
            text = 'Working: see the progress below.' if self.busy == 'mods' else 'The Installer tab is working: wait until it is done.'
        else:
            text = shut or 'On now: %s.' % (', '.join(mgr_mods.BY_ID[i].title for i in self.mods_on) or 'no mods')
        self.mods_note.configure(text=text, fg=AMBER if shut and not self.busy else GREY)

    # ------------------------------------------------------------------------------------------ checks
    def recheck(self):
        self.check_gen += 1
        gen = self.check_gen
        o = self.options()

        def work():
            inp = M.Inputs(o)
            inp.options = o
            try:
                inp.mods = self.mods_info(inp)
            except (OSError, ValueError, KeyError):
                inp.mods = None
            self.q.put(('inputs', gen, inp))
        threading.Thread(target=work, daemon=True).start()

    def show_inputs(self, inp):
        self.inputs = inp
        checks = {'game': inp.pc, 'ps2': inp.ps2, 'x360': inp.x360, 'jp': inp.jp, 'jp_ps2': inp.jp_ps2, 'empires': inp.empires}
        for key, *_rest in FIELDS + MOD_FIELDS:
            lab = self.status_labels[key]
            hint = [f for f in FIELDS + MOD_FIELDS if f[0] == key][0][4]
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
        self.show_mods(inp.mods)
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
        self.set_busy(name)
        o = self.options()
        self.mgr = M.Manager(o, log=lambda s: self.q.put(('log', s)))
        self.mgr.on_progress = lambda phase, done, total: self.q.put(('copy', phase, done, total))
        self.progress_done = 0
        self.phase = 'build' if name in ('install', 'mods') else None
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
                        {'copy': 'Copying the built files into the game', 'mods': 'Changing the mods'}.get(
                            phase, 'Installing the texture pack'),
                        done, total)
                elif msg[0] == 'done':
                    name, rc = msg[1], msg[2]
                    self.activity.stop()
                    self.job_t0 = None
                    self.set_busy(None)
                    if rc == 0:
                        self.mods_shown = None      # set the ticks from what is installed now
                    if name in ('install', 'mods'):
                        self.prog.configure(value=100 if rc == 0 else self.prog['value'])
                    self.prog_text.configure(text='%s: %s' % (name, 'done' if rc == 0 else 'finished with problems (see the log)'))
                    self.write('==== %s finished (%s) ====' % (name, rc))
                    if name in ('install', 'uninstall', 'mods'):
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
        if self.phase in ('copy', 'pack', 'mods'):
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
