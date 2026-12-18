"""Hexcells Generator - desktop GUI.

Run:  python gui.py
Pick a preset (Easy / Medium / Hard / Expert / Master) or edit any field, press Generate. Several
attempts run in parallel; pick one from the results list, check the preview, then copy it
to the clipboard (use "Load Custom Puzzle" in Hexcells Infinite) or save a .hexcells file.
"""
import math, os, random, queue, threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ProcessPoolExecutor

import gen
import shapegen
from roundtrip import parse
from solver import Level, solve

COL = dict(bg='#e7e7e7', orange='#ffaf29', orange_b='#ff9f00', blue='#05a4eb', blue_b='#149cd8',
           black='#3e3e3e', black_b='#2c2f31', text='#ffffff', dark='#494949', start='#00e650')

# Advanced settings. kind: 'range' (from-to; equal values = fixed), 'bool', 'choice', 'int'
ADVANCED = [
    ('Shape', None),
    ('sym', 'Symmetry (Blob)', 'choice', ['any'] + shapegen.SYMMETRIES),
    ('holes', 'Holes', 'range', 0.0, 0.3, 0.02),
    ('n', 'Cells', 'range', 12, 240, 1),
    ('density', 'Blue fraction', 'range', 0.2, 0.7, 0.02),
    ('Start', None),
    ('rev_max', 'Max cells uncovered at start', 'range', 1, 30, 1),
    ('easy_open', 'Easy opening (first N steps 1-clue)', 'range', 0, 10, 1),
    ('Steps', None),
    ('n2', '2-clue steps', 'range', 0, 30, 1),
    ('n3', '3-clue steps (forced)', 'range', 0, 10, 1),
    ('min_short', 'Optional 3-clue shortcuts (min)', 'range', 0, 60, 1),
    ('cps', 'Pacing: cells per step', 'range', 2.0, 8.0, 0.1),
    ('max_cascade', 'Max cells uncovered in one step', 'range', 2, 30, 1),
    ('chain', 'Longest chain (moves in a row)', 'range', 0, 20, 1),
    ('linked_max', 'Chain moves using a nearby clue (max share)', 'range', 0.0, 0.5, 0.01),
    ('Clues', None),
    ('cols', 'Column hints', 'range', 0, 40, 1),
    ('q', '"?" black cells (no number)', 'range', 0, 100, 1),
    ('flowers', 'Blue flower clues', 'range', 0, 60, 1),
    ('zeros', 'Lines of 0s (easy breaks)', 'range', 0, 5, 1),
    ('braces', 'Allow {n} / -n- markers', 'bool'),
    ('markers', 'Extra {n} / -n- markers (share of numbers)', 'range', 0.0, 0.3, 0.01),
    ('Search', None),
    ('iters', 'Effort per attempt', 'int', 100, 20000, 100),
]

DIFF_HELP = {
    'Easy': 'Small levels, every step needs just one clue.',
    'Medium': 'A few steps combine two clues; some line hints and "?" cells.',
    'Hard': 'Bigger levels, more two-clue steps, more hints; blue flower clues may appear.',
    'Expert': 'Large levels, many hints and "?" cells, occasionally one tough 3-clue step.',
    'Master': 'Huge levels like the hardest official ones: long solves, many "?" cells, column hints '
              'and {n} / -n- markers, and a few tough 3-clue steps. Takes a few minutes.',
    'Custom': 'Your own settings (see Advanced settings).',
}


def describe(stats):
    s = stats
    return ('%d cells, %d blue | %d steps: %d one-clue, %d two-clue, %d three-clue | '
            '%d optional shortcuts | start: %d uncovered | %d column hints, %d "?", %d braces, %d flower clues, %d lines of 0s'
            % (s['cells'], s.get('blue', 0), s['steps'], s['one'], s['two'], s['three'],
               s['shortcuts'], s.get('revealed', 0), s.get('columns', 0), s.get('q', 0), s.get('braces', 0),
               s.get('flowers', 0), s.get('zeros', 0)))


class App:
    def __init__(self, root):
        self.root = root
        root.title('Hexcells Generator')
        k = max(1.0, float(root.tk.call('tk', 'scaling')) / (96 / 72))
        root.geometry('%dx%d' % (1250 * k, 820 * k))
        root.minsize(int(1000 * k), int(650 * k))
        self.user_selected = False
        self.vars = {}
        self.results = []
        self.current = None
        self.q = queue.Queue()
        self.executor = None
        self.pending = 0
        self.total = 0
        self.build()
        self.load_preset('Medium')
        self.shape_changed()
        root.after(100, self.poll)

    # ---------- layout ----------
    def build(self):
        left = ttk.Frame(self.root, padding=10)
        left.pack(side='left', fill='y')
        right = ttk.Frame(self.root, padding=(0, 8, 8, 8))
        right.pack(side='left', fill='both', expand=True)
        bold = ('Segoe UI', 10, 'bold')

        # --- basic ---
        ttk.Label(left, text='Difficulty', font=bold).pack(anchor='w')
        row = ttk.Frame(left); row.pack(fill='x', pady=(2, 0))
        self.preset = tk.StringVar()
        for name in gen.PRESETS:
            ttk.Radiobutton(row, text=name, value=name, variable=self.preset, style='Toolbutton',
                            command=lambda n=name: self.load_preset(n)).pack(side='left', expand=True, fill='x')
        self.diff_help = tk.StringVar()
        ttk.Label(left, textvariable=self.diff_help, wraplength=340, foreground='#555').pack(anchor='w', pady=(2, 8))

        ttk.Label(left, text='Outline', font=bold).pack(anchor='w')
        row = ttk.Frame(left); row.pack(fill='x', pady=(2, 0))
        self.shape = tk.StringVar(value=gen.SHAPE_DEFAULTS['shape'])
        cb = ttk.Combobox(row, textvariable=self.shape, values=shapegen.FAMILIES, state='readonly', width=14)
        cb.pack(side='left')
        cb.bind('<<ComboboxSelected>>', lambda e: self.shape_changed())
        self.text_var = tk.StringVar(value=gen.SHAPE_DEFAULTS['text'])
        self.text_entry = ttk.Entry(row, textvariable=self.text_var, width=12)
        self.shape_help = tk.StringVar()
        ttk.Label(left, textvariable=self.shape_help, wraplength=340, foreground='#555').pack(anchor='w', pady=(2, 8))

        ttk.Label(left, text='Level name', font=bold).pack(anchor='w')
        self.title = tk.StringVar(value='Generated level')
        ttk.Entry(left, textvariable=self.title).pack(fill='x', pady=(2, 10))

        b = ttk.Frame(left); b.pack(fill='x')
        self.gen_btn = ttk.Button(b, text='Generate', command=self.generate)
        self.gen_btn.pack(side='left', expand=True, fill='x', ipady=4)
        self.stop_btn = ttk.Button(b, text='Stop', command=self.stop, state='disabled')
        self.stop_btn.pack(side='left', padx=(6, 0), ipady=4)
        self.prog = ttk.Progressbar(left, mode='determinate')
        self.prog.pack(fill='x', pady=(6, 0))
        self.status = tk.StringVar(value='Pick a difficulty and press Generate.')
        ttk.Label(left, textvariable=self.status, wraplength=340).pack(fill='x', pady=4)

        # --- advanced: a separate window, hidden until asked for ---
        self.adv_btn = ttk.Button(left, text='Advanced settings...', command=self.toggle_advanced)
        self.adv_btn.pack(anchor='w', pady=(8, 0))
        self.adv = tk.Toplevel(self.root)
        self.adv.title('Advanced settings')
        self.adv.withdraw()
        self.adv.protocol('WM_DELETE_WINDOW', self.adv.withdraw)
        self.adv.transient(self.root)
        inner = ttk.Frame(self.adv, padding=12); inner.pack(fill='both', expand=True)
        form = ttk.Frame(inner); form.pack(fill='x')
        ttk.Label(form, text='Each attempt picks its own value in every from-to range, as the official '
                             'levels vary. Set both equal to fix a value.', wraplength=340,
                  foreground='#555').grid(row=0, column=0, columnspan=4, sticky='w', pady=(4, 0))
        r = 1
        for f in ADVANCED:
            if f[1] is None:
                ttk.Label(form, text=f[0], font=bold).grid(row=r, column=0, sticky='w', pady=(8, 2))
                r += 1; continue
            key, label, kind = f[0], f[1], f[2]
            if kind == 'bool':
                v = tk.BooleanVar()
                ttk.Checkbutton(form, text=label, variable=v, command=self.mark_custom).grid(row=r, column=0, columnspan=4, sticky='w')
            elif kind == 'choice':
                v = tk.StringVar(value=gen.SHAPE_DEFAULTS[key])
                ttk.Label(form, text=label).grid(row=r, column=0, sticky='w')
                ttk.Combobox(form, textvariable=v, values=f[3], state='readonly', width=9).grid(
                    row=r, column=1, columnspan=3, sticky='w', padx=(8, 0))
            elif kind == 'int':
                v = tk.StringVar()
                ttk.Label(form, text=label).grid(row=r, column=0, sticky='w')
                sp = ttk.Spinbox(form, from_=f[3], to=f[4], increment=f[5], textvariable=v, width=6, command=self.mark_custom)
                sp.grid(row=r, column=1, sticky='w', padx=(8, 0))
                sp.bind('<KeyRelease>', lambda e: self.mark_custom())
            else:
                v = (tk.StringVar(), tk.StringVar())
                ttk.Label(form, text=label).grid(row=r, column=0, sticky='w')
                for k, col in ((0, 1), (1, 3)):
                    sp = ttk.Spinbox(form, from_=f[3], to=f[4], increment=f[5], textvariable=v[k], width=6,
                                     command=(self.mark_custom if key != 'holes' else None))
                    sp.grid(row=r, column=col, sticky='w', padx=(8 if col == 1 else 0, 0))
                    if key != 'holes':
                        sp.bind('<KeyRelease>', lambda e: self.mark_custom())
                ttk.Label(form, text='to').grid(row=r, column=2, padx=4)
                if key == 'holes':
                    v[0].set('0'); v[1].set('0')
            self.vars[key] = (v, kind)
            tip = gen.FIELD_HELP.get(key)
            if tip:
                Tooltip(form.grid_slaves(row=r, column=0)[0], tip)
            r += 1
        g = ttk.Frame(inner); g.pack(fill='x', pady=(8, 0))
        ttk.Label(g, text='Run', font=bold).grid(row=0, column=0, sticky='w')
        ttk.Label(g, text='Attempts').grid(row=1, column=0, sticky='w')
        self.attempts = tk.StringVar(value=str(min(8, os.cpu_count() or 4)))
        ttk.Spinbox(g, from_=1, to=64, textvariable=self.attempts, width=6).grid(row=1, column=1, sticky='w', padx=(8, 0))
        ttk.Label(g, text='Seed (blank = random)').grid(row=2, column=0, sticky='w')
        self.seed = tk.StringVar()
        ttk.Entry(g, textvariable=self.seed, width=10).grid(row=2, column=1, sticky='w', padx=(8, 0))
        ttk.Label(g, text='Author').grid(row=3, column=0, sticky='w')
        self.author = tk.StringVar(value='Hexcells Generator')
        ttk.Entry(g, textvariable=self.author, width=20).grid(row=3, column=1, sticky='w', padx=(8, 0))

        # results + preview
        top = ttk.Frame(right); top.pack(fill='x')
        ttk.Label(top, text='Results, best match first. Click any one to preview it; Copy and Save use the level shown.').pack(anchor='w')
        self.listbox = tk.Listbox(top, height=6, activestyle='none', font=('Consolas', 9))
        self.listbox.pack(fill='x')
        self.listbox.bind('<<ListboxSelect>>', self.on_select)

        bar = ttk.Frame(right); bar.pack(fill='x', pady=6)
        self.show_sol = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text='Show solution', variable=self.show_sol, command=self.redraw).pack(side='left')
        ttk.Button(bar, text='Copy to clipboard', command=self.copy).pack(side='right')
        ttk.Button(bar, text='Save .hexcells...', command=self.save).pack(side='right', padx=6)
        ttk.Button(bar, text='Check level from clipboard', command=self.check_clipboard).pack(side='right')

        self.info = tk.StringVar()
        ttk.Label(right, textvariable=self.info, wraplength=900, justify='left').pack(fill='x')
        self.canvas = tk.Canvas(right, bg=COL['bg'], highlightthickness=0)
        self.canvas.pack(fill='both', expand=True, pady=(6, 0))
        self.canvas.bind('<Configure>', lambda e: self.redraw())

    def toggle_advanced(self):
        if self.adv.state() == 'normal':
            self.adv.withdraw()
        else:
            self.adv.geometry('+%d+%d' % (self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 40))
            self.adv.deiconify(); self.adv.lift()

    # ---------- profile ----------
    def load_preset(self, name):
        for k, val in gen.PRESETS[name].items():
            if k in self.vars:
                v, kind = self.vars[k]
                if kind == 'range':
                    lo, hi = val if isinstance(val, (tuple, list)) else (val, val)
                    v[0].set(lo); v[1].set(hi)
                else:
                    v.set(val if kind != 'bool' else bool(val))
        self.preset.set(name)
        self.diff_help.set(DIFF_HELP[name])

    def shape_changed(self):
        fam = self.shape.get()
        self.shape_help.set(shapegen.FAMILY_HELP.get(fam, 'A different outline family for every attempt.'))
        if fam == 'Text':
            self.text_entry.pack(side='left', padx=(8, 0))
        else:
            self.text_entry.pack_forget()

    def mark_custom(self):
        def go():
            self.preset.set('Custom'); self.diff_help.set(DIFF_HELP['Custom'])
        self.root.after_idle(go)

    def profile(self):
        p = dict(shape=self.shape.get(), text=self.text_var.get())
        for k, (v, kind) in self.vars.items():
            if kind == 'bool':
                p[k] = bool(v.get())
            elif kind == 'choice':
                p[k] = v.get()
            elif kind == 'int':
                p[k] = int(float(v.get()))
            else:
                conv = float if k in gen.FLOAT_FIELDS else (lambda t: int(float(t)))
                lo, hi = sorted((conv(v[0].get()), conv(v[1].get())))
                p[k] = lo if lo == hi else (lo, hi)
        return p

    # ---------- generation ----------
    def generate(self):
        try:
            prof = self.profile()
            n = max(1, int(self.attempts.get()))
            base = int(self.seed.get()) if self.seed.get().strip() else random.randrange(10 ** 6)
        except ValueError as e:
            messagebox.showerror('Invalid value', str(e)); return
        if max(prof['n'] if isinstance(prof['n'], tuple) else (prof['n'],)) > 240:
            messagebox.showerror('Too large', 'Levels above ~240 cells do not fit the Hexcells board.'); return
        self.results = []; self.listbox.delete(0, 'end'); self.current = None; self.user_selected = False
        self.info.set(''); self.busy = True; self.redraw()
        self.executor = ProcessPoolExecutor(max_workers=min(n, os.cpu_count() or 4))
        self.pending = self.total = n
        self.prog.configure(maximum=n, value=0)
        self.status.set('Generating %d attempts (seeds %d-%d)...' % (n, base, base + n - 1))
        self.gen_btn.configure(state='disabled'); self.stop_btn.configure(state='normal')
        for i in range(n):
            fut = self.executor.submit(gen.job, (base + i, prof))
            fut.add_done_callback(lambda f: self.q.put(f))

    def stop(self):
        if self.executor:
            self.executor.shutdown(wait=False, cancel_futures=True)
        self.finish('Stopped: %d level%s from the attempts that finished.' % (
            len(self.results), '' if len(self.results) == 1 else 's'))

    def finish(self, msg):
        # results stay hidden while a run is going, so no early level is shown and then replaced
        self.busy = False
        self.current = None
        self.refresh_list()
        if not self.results:
            self.redraw()
        self.executor = None
        self.gen_btn.configure(state='normal'); self.stop_btn.configure(state='disabled')
        self.status.set(msg)

    def poll(self):
        try:
            while True:
                f = self.q.get_nowait()
                if f.cancelled():
                    continue
                self.pending -= 1
                self.prog.configure(value=self.total - self.pending)
                try:
                    res = f.result()
                except Exception as e:  # surface worker errors
                    res = None; self.status.set('An attempt failed: %s' % e)
                if res:
                    self.results.append(res)
                    self.results.sort(key=lambda r: r['score'])
                if self.executor and self.pending:
                    self.status.set('Generating... %d of %d attempts done.' % (self.total - self.pending, self.total))
                if self.pending == 0 and self.executor:
                    self.executor.shutdown(wait=False)
                    ok = len(self.results)
                    self.finish('Done: %d of %d attempts produced a level.%s' % (
                        ok, self.total, '' if ok else ' Try lower targets or more effort.'))
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def refresh_list(self):
        sel = self.current
        self.listbox.delete(0, 'end')
        for r in self.results:
            s = r['stats']
            self.listbox.insert('end', 'fit %5.1f  seed %-7d %-10s %3d cells  %2d steps  2-clue %d  3-clue %d  chain %2d  flowers %2d  start %d' % (
                r['score'], r['seed'], s.get('shape', ''), s['cells'], s['steps'], s['two'], s['three'], s.get('chain', 0),
                s.get('flowers', 0), s['revealed']))
        if sel is None and self.results:
            self.listbox.selection_set(0); self.show(self.results[0])
        elif sel is not None and sel in self.results:
            self.listbox.selection_set(self.results.index(sel))

    def on_select(self, _):
        idx = self.listbox.curselection()
        if idx:
            self.user_selected = True
            self.show(self.results[idx[0]])

    def show(self, res):
        self.current = res
        prof = res.get('prof') or self.profile()  # the values drawn for this attempt
        s = res['stats']
        diffs = []
        for key, label in (('two', '2-clue'), ('three', '3-clue')):
            want = prof['n2'] if key == 'two' else prof['n3']
            if s[key] != want:
                diffs.append('%s steps %d (asked %d)' % (label, s[key], want))
        if any(l >= 2 for l, n in res['steps'][:prof['easy_open']]):
            diffs.append('opening is not all 1-clue steps')
        if s.get('shortcuts', 0) < prof['min_short']:
            diffs.append('shortcuts %d (asked at least %d)' % (s['shortcuts'], prof['min_short']))
        order = ''.join({1: '1', 2: '2', 3: '3'}.get(l, '?') for l, n in res['steps'])
        drawn = ('This attempt aimed for: %d cells, %d%% blue, %d two-clue steps, longest chain %d, %d column hints, '
                 '%d "?", %d flower clues' % (prof['n'], round(prof['density'] * 100), prof['n2'], prof.get('chain', 0),
                                              prof['cols'], prof['q'], prof.get('flowers', 0)))
        if 'chain' in s:
            drawn = ('Flow: longest chain %d moves; %d%% of moves follow from the number just uncovered\n' % (
                s['chain'], round(100 * s['fresh']))) + drawn
        self.info.set(describe(s) + '\nSolve order (1/2/3 = clues needed per step): ' + order + '\n' + drawn +
                      ('\nOff target: ' + ', '.join(diffs) if diffs else ''))
        self.redraw()

    # ---------- output ----------
    def text(self):
        if not self.current:
            return None
        return gen.to_hexcells(self.current['level'], self.title.get().strip() or 'Generated level',
                               self.author.get().strip() or 'Hexcells Generator')

    def copy(self):
        t = self.text()
        if not t:
            return
        self.root.clipboard_clear(); self.root.clipboard_append(t + '\n')
        self.status.set('Copied. In Hexcells Infinite use "Load Custom Puzzle".')

    def save(self):
        t = self.text()
        if not t:
            return
        fn = filedialog.asksaveasfilename(defaultextension='.hexcells', initialdir=os.path.abspath('levels'),
                                          initialfile=(self.title.get().strip() or 'level').replace(' ', '_').lower(),
                                          filetypes=[('Hexcells level', '*.hexcells'), ('All files', '*.*')])
        if fn:
            with open(fn, 'w', newline='\r\n') as f:
                f.write(t + '\n')
            self.status.set('Saved %s' % fn)

    def check_clipboard(self):
        try:
            text = self.root.clipboard_get()
            lev = parse(text)
        except Exception as e:
            messagebox.showerror('No level', 'The clipboard does not hold a Hexcells level:\n%s' % e); return
        try:
            r = solve(Level(lev), max_k=3, use_global=True, probe3=True)
        except RuntimeError:
            messagebox.showerror('Too complex', 'The solver gave up on this level.'); return
        st = gen.stats(r) if r['steps'] else dict(cells=r['N'], steps=0, one=0, two=0, three=0, shortcuts=0)
        cells = lev['cells']
        st.update(blue=sum(c['blue'] for c in cells.values()), revealed=sum(c['revealed'] for c in cells.values()),
                  columns=len(lev['cols']), q=sum(1 for c in cells.values() if not c['blue'] and not c['clue']),
                  braces=sum(1 for c in cells.values() if c['clue'] and c['clue'][0] in 'cn'),
                  flowers=sum(1 for c in cells.values() if c['blue'] and c['clue']),
                  zeros=len(gen.zero_chains(cells)))
        res = dict(seed=0, score=0, level=lev, stats=st, steps=r['steps'])
        self.current = res
        order = ''.join({1: '1', 2: '2', 3: '3', 4: 'B'}.get(l, '?') for l, n in r['steps'])
        verdict = 'Solvable without guessing.' if r['solved'] else 'NOT solvable by logic from the start (needs a guess).'
        self.info.set('Clipboard level: ' + verdict + '\n' + describe(st) +
                      '\nSolve order (1/2/3 = clues needed, B = needs the whole board): ' + order)
        self.listbox.selection_clear(0, 'end')
        self.redraw()

    # ---------- drawing ----------
    def redraw(self):
        c = self.canvas
        c.delete('all')
        if not self.current:
            c.create_text(c.winfo_width() // 2, c.winfo_height() // 2,
                          text='Generating... the best level appears when all attempts are done'
                          if getattr(self, 'busy', False) else 'Press Generate',
                          fill=COL['dark'], font=('Segoe UI', 14))
            return
        lev = self.current['level']
        cells = lev['cells']; cols = lev['cols']
        pts = [(x * 0.866, y * 0.5) for x, y in cells] + [(cc['x'] * 0.866, cc['y'] * 0.5) for cc in cols]
        minx = min(p[0] for p in pts) - 0.7; maxx = max(p[0] for p in pts) + 0.7
        miny = min(p[1] for p in pts) - 0.7; maxy = max(p[1] for p in pts) + 0.7
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        sc = min(W / (maxx - minx), H / (maxy - miny))
        ox = (W - (maxx - minx) * sc) / 2 - minx * sc
        oy = (H - (maxy - miny) * sc) / 2 - miny * sc
        R = 0.577 * 0.93 * sc
        sol = self.show_sol.get()
        font = ('Segoe UI', max(7, int(sc * 0.28)), 'bold')
        cfont = ('Segoe UI', max(6, int(sc * 0.2)), 'bold')
        for (x, y), v in cells.items():
            cx, cy = ox + x * 0.866 * sc, oy + y * 0.5 * sc
            poly = []
            for k in range(6):
                a = math.radians(60 * k)
                poly += [cx + R * math.cos(a), cy + R * math.sin(a)]
            shown = sol or v['revealed']
            if not shown:
                fill, edge = COL['orange'], COL['orange_b']
            elif v['blue']:
                fill, edge = COL['blue'], COL['blue_b']
            else:
                fill, edge = COL['black'], COL['black_b']
            outline = COL['start'] if (sol and v['revealed']) else 'white'
            c.create_polygon(poly, fill=fill, outline=outline, width=max(2, sc * 0.05))
            if shown and not v['blue']:
                cl = v['clue']
                t = '?' if not cl else (str(cl[1]) if cl[0] == '+' else ('{%d}' % cl[1] if cl[0] == 'c' else '-%d-' % cl[1]))
                c.create_text(cx, cy, text=t, fill=COL['text'], font=font)
            elif shown and v['blue'] and v.get('clue'):
                c.create_text(cx, cy, text=str(v['clue'][1]), fill=COL['text'], font=font)
        angle = {(0, 1): 0, (1, 1): 60, (-1, 1): -60, (1, -1): 120, (-1, -1): -120}
        for cc in cols:
            cx, cy = ox + cc['x'] * 0.866 * sc, oy + cc['y'] * 0.5 * sc
            cl = cc['clue']
            t = str(cl[1]) if cl[0] == '+' else ('{%d}' % cl[1] if cl[0] == 'c' else '-%d-' % cl[1])
            c.create_text(cx, cy + 0.15 * sc, text=t, fill=COL['dark'], font=cfont,
                          angle=angle.get(tuple(cc['step']), 0))
        if sol:
            c.create_text(8, H - 8, anchor='sw', fill=COL['dark'], font=('Segoe UI', 9),
                          text='Green outline = uncovered at the start')


class Tooltip:
    def __init__(self, widget, text):
        self.w = widget; self.text = text; self.tip = None
        widget.bind('<Enter>', self.show); widget.bind('<Leave>', self.hide)

    def show(self, _):
        x = self.w.winfo_rootx() + 20; y = self.w.winfo_rooty() + 20
        self.tip = tk.Toplevel(self.w); self.tip.wm_overrideredirect(True); self.tip.geometry('+%d+%d' % (x, y))
        tk.Label(self.tip, text=self.text, bg='#ffffe0', relief='solid', bd=1, padx=4, pady=2).pack()

    def hide(self, _):
        if self.tip:
            self.tip.destroy(); self.tip = None


def main():
    try:  # crisp rendering on high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        # own taskbar entry and icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('HexcellsGenerator')
    except Exception:
        pass
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # levels/ and icon.ico, wherever it is started from
    root = tk.Tk()
    try:
        root.iconbitmap(default='icon.ico')
    except tk.TclError:
        pass
    try:
        ttk.Style().theme_use('vista')
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
