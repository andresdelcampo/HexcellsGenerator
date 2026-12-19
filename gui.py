"""Hexcells Generator - desktop GUI.

Run:  python gui.py
Pick a difficulty and an outline, press Generate. Several attempts run in parallel; pick one
from the result cards, check the preview, then copy it to the clipboard (use "Load Custom
Puzzle" in Hexcells Infinite) or save a .hexcells file.
"""
import math, os, random, queue
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ProcessPoolExecutor

import gen
import shapegen
from roundtrip import parse
from solver import Level, solve

# game colours (board)
COL = dict(bg='#e7e7e7', orange='#ffaf29', orange_b='#ff9f00', blue='#05a4eb', blue_b='#149cd8',
           black='#3e3e3e', black_b='#2c2f31', text='#ffffff', dark='#494949', start='#00e650')
# window theme
T = dict(win='#eef0f3', card='#ffffff', line='#dde1e6', ink='#24282c', muted='#6b7280', soft='#f5f6f8',
         accent='#05a4eb', accent_dk='#0388c4', accent_bg='#e3f4fc', header='#2c2f31', warn='#f59e0b',
         warn_bg='#fff4dc', ok='#16a34a', ok_bg='#e3f7e9', bad='#dc2626', bad_bg='#fde8e8')
DIFF_COL = {'Easy': '#4cc3f2', 'Medium': '#05a4eb', 'Hard': '#ffaf29', 'Expert': '#ff7a33', 'Master': '#3e3e3e'}
STEP_COL = {1: '#05a4eb', 2: '#ffaf29', 3: '#e5484d', 4: '#8e5bd6'}
STEP_NAME = {1: '1 clue', 2: '2 clues', 3: '3 clues'}
ATTEMPT_COL = {'run': COL['orange'], 'ok': COL['blue'], 'fail': '#9aa0a6', 'cancel': '#d6d9de'}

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
SHAPE_LABEL = {'Surprise me': 'Surprise'}


# ---------- drawing helpers ----------
def hex_poly(cx, cy, r):
    """Flat-topped hexagon, as in the game."""
    pts = []
    for k in range(6):
        a = math.radians(60 * k)
        pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


def round_rect(c, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
           x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


def fit(points, x0, y0, x1, y1, pad=0.7):
    """Scale and offset that fit SixCells (x, y) points into a box."""
    pts = [(x * 0.866, y * 0.5) for x, y in points]
    minx = min(p[0] for p in pts) - pad; maxx = max(p[0] for p in pts) + pad
    miny = min(p[1] for p in pts) - pad; maxy = max(p[1] for p in pts) + pad
    sc = min((x1 - x0) / (maxx - minx), (y1 - y0) / (maxy - miny))
    ox = x0 + ((x1 - x0) - (maxx - minx) * sc) / 2 - minx * sc
    oy = y0 + ((y1 - y0) - (maxy - miny) * sc) / 2 - miny * sc
    return sc, ox, oy


def draw_mini(c, cells, box, tags=(), outline=''):
    """cells: {(x, y): fill colour}, drawn to fit inside box."""
    if not cells:
        return
    sc, ox, oy = fit(cells, *box)
    r = 0.577 * sc * 0.88
    for (x, y), fill in cells.items():
        c.create_polygon(hex_poly(ox + x * 0.866 * sc, oy + y * 0.5 * sc, r), fill=fill, outline=outline, tags=tags)


def chip(c, x, y, text, fg, bg, font, padx=8, pady=3):
    """Rounded label at (x, y) top-left; returns its right edge."""
    t = c.create_text(x + padx, y + pady, text=text, anchor='nw', fill=fg, font=font)
    x0, y0, x1, y1 = c.bbox(t)
    bgid = round_rect(c, x, y, x1 + padx, y1 + pady, (y1 - y0) // 2 + pady, fill=bg, outline='')
    c.tag_lower(bgid, t)
    return x1 + padx


def step_bar(c, x0, y0, x1, h, steps, tags=()):
    """One coloured segment per solve step: blue 1 clue, orange 2, red 3."""
    n = len(steps)
    if not n:
        return
    w = (x1 - x0) / n
    gap = 1 if w >= 4 else 0
    for i, (lvl, _) in enumerate(steps):
        c.create_rectangle(x0 + i * w, y0, x0 + (i + 1) * w - gap, y0 + h,
                           fill=STEP_COL.get(lvl, '#999'), outline='', tags=tags)


FLOWER7 = [(0, 0), (0, -2), (1, -1), (1, 1), (0, 2), (-1, 1), (-1, -1)]


class App:
    def __init__(self, root):
        self.root = root
        root.title('Hexcells Generator')
        self.k = k = max(1.0, float(root.tk.call('tk', 'scaling')) / (96 / 72))
        root.geometry('%dx%d' % (1280 * k, 860 * k))
        root.minsize(int(1050 * k), int(760 * k))
        root.configure(bg=T['win'])
        self.F = ('Segoe UI', 10)
        self.FS = ('Segoe UI', 9)
        self.FT = ('Segoe UI', 8)
        self.FB = ('Segoe UI', 10, 'bold')
        self.FH = ('Segoe UI', 12, 'bold')
        self.FN = ('Segoe UI', 16, 'bold')
        self.user_selected = False
        self.vars = {}
        self.results = []
        self.current = None
        self.info = {}
        self.q = queue.Queue()
        self.executor = None
        self.pending = 0
        self.total = 0
        self.busy = False
        self.anim = 0
        self.attempt_state = []
        self.last_preset = 'Medium'
        self.thumbs = {}
        for fam in shapegen.FAMILIES[1:-1]:
            for s in range(10):
                cells = shapegen.make(random.Random(s), fam, 60, 'mirror', 0, 'HEX')
                if cells:
                    self.thumbs[fam] = cells; break
        self.build()
        self.load_preset('Medium')
        self.shape_changed()
        root.after(100, self.poll)
        root.after(120, self.tick)

    def S(self, v):
        return int(round(v * self.k))

    # ---------- layout ----------
    def card(self, parent, title, step=None, expand=False):
        S = self.S
        outer = tk.Frame(parent, bg=T['card'], highlightbackground=T['line'], highlightthickness=1)
        outer.pack(fill='both' if expand else 'x', expand=expand, pady=(0, S(10)))
        head = tk.Frame(outer, bg=T['card'])
        head.pack(fill='x', padx=S(12), pady=(S(10), S(6)))
        if step:
            d = S(22)
            b = tk.Canvas(head, width=d, height=d, bg=T['card'], highlightthickness=0)
            b.create_polygon(hex_poly(d / 2, d / 2, d / 2 - 1), fill=T['accent'], outline='')
            b.create_text(d / 2, d / 2, text=str(step), fill='white', font=('Segoe UI', 9, 'bold'))
            b.pack(side='left', padx=(0, S(8)))
        tk.Label(head, text=title, font=self.FH, bg=T['card'], fg=T['ink']).pack(side='left')
        body = tk.Frame(outer, bg=T['card'])
        body.pack(fill='both', expand=expand, padx=S(12), pady=(0, S(12)))
        return head, body

    def button(self, parent, text, cmd, kind='plain', **kw):
        bg, fg, act = {'primary': (T['accent'], 'white', T['accent_dk']),
                       'go': (COL['orange'], 'white', COL['orange_b']),
                       'plain': (T['soft'], T['ink'], T['line'])}[kind]
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=act, activeforeground=fg,
                      relief='flat', bd=0, cursor='hand2', font=self.FB if kind != 'plain' else self.F,
                      padx=self.S(12), pady=self.S(5), disabledforeground='#c8ccd2' if kind == 'plain' else '#eaf6fd',
                      highlightthickness=0, **kw)
        b._colors = (bg, act)
        b.bind('<Enter>', lambda e: b['state'] != 'disabled' and b.configure(bg=act))
        b.bind('<Leave>', lambda e: b.configure(bg=bg))
        return b

    def build(self):
        S = self.S
        # header
        head = tk.Frame(self.root, bg=T['header'])
        head.pack(fill='x')
        logo = tk.Canvas(head, width=S(44), height=S(44), bg=T['header'], highlightthickness=0)
        r = S(7.5)
        for i, (x, y) in enumerate(FLOWER7):
            fill = [COL['black'], COL['orange'], COL['blue'], COL['orange'], COL['blue'], COL['orange'], COL['blue']][i]
            logo.create_polygon(hex_poly(S(22) + x * 1.5 * r, S(22) + y * 0.866 * r, r * 0.92), fill=fill, outline='')
        logo.pack(side='left', padx=(S(14), S(10)), pady=S(8))
        tk.Label(head, text='Hexcells Generator', font=('Segoe UI', 15, 'bold'), bg=T['header'], fg='white').pack(side='left')
        tk.Label(head, text='   Logic-only puzzles for Hexcells Infinite: no guessing, ever',
                 font=self.F, bg=T['header'], fg='#aab2bb').pack(side='left', pady=(S(4), 0))

        body = tk.Frame(self.root, bg=T['win'])
        body.pack(fill='both', expand=True)
        side = tk.Frame(body, bg=T['win'], width=S(350))
        side.pack(side='left', fill='y', padx=(S(14), S(10)), pady=S(12))
        side.pack_propagate(False)
        main = tk.Frame(body, bg=T['win'])
        main.pack(side='left', fill='both', expand=True, padx=(0, S(14)), pady=S(12))
        self.IW = IW = S(350) - 2 * S(12) - 2

        # 1. difficulty
        h, b = self.card(side, 'Difficulty', 1)
        self.custom_lbl = tk.Label(h, text=' Custom ', bg=COL['orange'], fg='white', font=('Segoe UI', 8, 'bold'))
        self.preset = tk.StringVar()
        self.dr = IW / 5 * 0.44
        self.diff_cv = tk.Canvas(b, width=IW, height=int(1.732 * self.dr + S(26)), bg=T['card'], highlightthickness=0)
        self.diff_cv.pack()
        self.diff_help = tk.StringVar()
        tk.Label(b, textvariable=self.diff_help, wraplength=IW, justify='left', bg=T['card'], fg=T['muted'],
                 font=self.FS, height=2, anchor='nw').pack(fill='x', pady=(S(4), 0))

        # 2. outline
        h, b = self.card(side, 'Outline', 2)
        self.shape = tk.StringVar(value=gen.SHAPE_DEFAULTS['shape'])
        self.text_var = tk.StringVar(value=gen.SHAPE_DEFAULTS['text'])
        self.text_var.trace_add('write', lambda *a: self.draw_shapes())
        pitch = IW / 5
        self.shape_cv = tk.Canvas(b, width=IW, height=int(3 * pitch * 0.98), bg=T['card'], highlightthickness=0)
        self.shape_cv.pack()
        self.text_row = tk.Frame(b, bg=T['card'])
        tk.Label(self.text_row, text='Word:', bg=T['card'], fg=T['ink'], font=self.F).pack(side='left')
        tk.Entry(self.text_row, textvariable=self.text_var, width=14, relief='flat', font=self.F, bg=T['soft'],
                 highlightthickness=1, highlightbackground=T['line'], highlightcolor=T['accent']).pack(
            side='left', padx=(S(6), 0), ipady=S(2))
        self.shape_help = tk.StringVar()
        self.shape_help_lbl = tk.Label(b, textvariable=self.shape_help, wraplength=IW, justify='left', bg=T['card'],
                                       fg=T['muted'], font=self.FS, anchor='nw')
        self.shape_help_lbl.pack(fill='x', pady=(S(4), 0))

        # 3. name
        h, b = self.card(side, 'Level name', 3)
        self.title = tk.StringVar(value='Generated level')
        tk.Entry(b, textvariable=self.title, relief='flat', font=self.F, bg=T['soft'], highlightthickness=1,
                 highlightbackground=T['line'], highlightcolor=T['accent']).pack(fill='x', ipady=S(4))

        # generate
        row = tk.Frame(side, bg=T['win'])
        row.pack(fill='x', pady=(S(2), 0))
        self.gen_btn = self.button(row, '\u2b22  Generate', self.generate, 'go')
        self.gen_btn.configure(font=('Segoe UI', 12, 'bold'), pady=S(8))
        self.gen_btn.pack(side='left', fill='x', expand=True)
        self.stop_btn = self.button(row, '\u25a0  Stop', self.stop, state='disabled')
        self.stop_btn.configure(pady=S(8))
        self.stop_btn.pack(side='left', padx=(S(8), 0))
        self.prog_cv = tk.Canvas(side, width=IW, height=1, bg=T['win'], highlightthickness=0)
        self.prog_cv.pack(fill='x', pady=(S(8), 0))
        self.status = tk.StringVar(value='Pick a difficulty and press Generate.')
        tk.Label(side, textvariable=self.status, wraplength=IW, justify='left', bg=T['win'], fg=T['ink'],
                 font=self.FS, anchor='w').pack(fill='x', pady=(S(4), 0))
        adv = tk.Button(side, text='\u2699  Advanced settings', command=self.toggle_advanced, relief='flat', bd=0,
                        bg=T['win'], fg=T['accent_dk'], activebackground=T['win'], activeforeground=T['accent'],
                        cursor='hand2', font=self.F, anchor='w')
        adv.pack(side='bottom', anchor='w')

        # results
        h, b = self.card(main, 'Results')
        tk.Label(h, text='best match first; click a card to preview it', bg=T['card'], fg=T['muted'],
                 font=self.FS).pack(side='left', padx=(S(8), 0), pady=(S(3), 0))
        self.CW, self.CH = S(152), S(146)
        self.res_cv = tk.Canvas(b, height=self.CH + S(6), bg=T['card'], highlightthickness=0)
        self.res_cv.pack(fill='x')
        self.res_sb = ttk.Scrollbar(b, orient='horizontal', command=self.res_cv.xview)
        self.res_cv.configure(xscrollcommand=self.res_sb.set)
        self.res_cv.bind('<Configure>', lambda e: self.draw_results())
        self.res_cv.bind('<MouseWheel>', lambda e: self.res_cv.xview_scroll(-1 if e.delta > 0 else 1, 'units'))

        # preview
        h, b = self.card(main, 'Level', expand=True)
        self.copy_btn = self.button(h, '\u2398  Copy to clipboard', self.copy, 'primary')
        self.copy_btn.pack(side='right')
        self.save_btn = self.button(h, '\u2913  Save .hexcells', self.save)
        self.save_btn.pack(side='right', padx=(0, S(6)))
        self.button(h, '\u2714  Check level on clipboard', self.check_clipboard).pack(side='right', padx=(0, S(6)))
        self.show_sol = tk.BooleanVar(value=False)
        tk.Checkbutton(h, text='\u25d1  Show solution', variable=self.show_sol, command=self.redraw, indicatoron=False,
                       bg=T['soft'], selectcolor=T['accent_bg'], activebackground=T['line'], relief='flat',
                       offrelief='flat', bd=0, font=self.F, cursor='hand2', padx=S(12), pady=S(5)).pack(
            side='left', padx=(S(14), 0))
        self.dash = tk.Canvas(b, height=S(136), bg=T['card'], highlightthickness=0)
        self.dash.pack(fill='x')
        self.dash.bind('<Configure>', lambda e: self.draw_dash())
        self.canvas = tk.Canvas(b, bg=COL['bg'], highlightthickness=0)
        self.canvas.pack(fill='both', expand=True, pady=(S(6), 0))
        self.canvas.bind('<Configure>', lambda e: self.draw_board())

        self.build_advanced()

    def build_advanced(self):
        S = self.S
        self.adv = tk.Toplevel(self.root)
        self.adv.title('Advanced settings')
        self.adv.withdraw()
        self.adv.protocol('WM_DELETE_WINDOW', self.adv.withdraw)
        self.adv.transient(self.root)
        outer = ttk.Frame(self.adv, padding=12)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Each attempt picks its own value in every from-to range, as the official levels '
                              'vary. Set both ends equal to fix a value. Changing anything makes the difficulty '
                              '"Custom".', wraplength=S(470), foreground='#555').pack(anchor='w', pady=(0, 8))
        nb = ttk.Notebook(outer)
        nb.pack(fill='both', expand=True)
        tab = None; r = 0
        for f in ADVANCED:
            if f[1] is None:
                tab = ttk.Frame(nb, padding=12); nb.add(tab, text='  %s  ' % f[0]); r = 0
                tab.columnconfigure(0, weight=1)
                continue
            key, label, kind = f[0], f[1], f[2]
            if kind == 'bool':
                v = tk.BooleanVar()
                ttk.Checkbutton(tab, text=label, variable=v, command=self.mark_custom).grid(
                    row=r, column=0, columnspan=4, sticky='w', pady=(6, 0))
            elif kind == 'choice':
                v = tk.StringVar(value=gen.SHAPE_DEFAULTS[key])
                ttk.Label(tab, text=label, font=self.FB).grid(row=r, column=0, sticky='w', pady=(6, 0))
                ttk.Combobox(tab, textvariable=v, values=f[3], state='readonly', width=9).grid(
                    row=r, column=1, columnspan=3, sticky='w', padx=(8, 0), pady=(6, 0))
            elif kind == 'int':
                v = tk.StringVar()
                ttk.Label(tab, text=label, font=self.FB).grid(row=r, column=0, sticky='w', pady=(6, 0))
                sp = ttk.Spinbox(tab, from_=f[3], to=f[4], increment=f[5], textvariable=v, width=7, command=self.mark_custom)
                sp.grid(row=r, column=1, sticky='w', padx=(8, 0), pady=(6, 0))
                sp.bind('<KeyRelease>', lambda e: self.mark_custom())
            else:
                v = (tk.StringVar(), tk.StringVar())
                ttk.Label(tab, text=label, font=self.FB).grid(row=r, column=0, sticky='w', pady=(6, 0))
                for k, col in ((0, 1), (1, 3)):
                    sp = ttk.Spinbox(tab, from_=f[3], to=f[4], increment=f[5], textvariable=v[k], width=7,
                                     command=(self.mark_custom if key != 'holes' else None))
                    sp.grid(row=r, column=col, sticky='w', padx=(8 if col == 1 else 0, 0), pady=(6, 0))
                    if key != 'holes':
                        sp.bind('<KeyRelease>', lambda e: self.mark_custom())
                ttk.Label(tab, text='to').grid(row=r, column=2, padx=4, pady=(6, 0))
                if key == 'holes':
                    v[0].set('0'); v[1].set('0')
            self.vars[key] = (v, kind)
            r += 1
            tip = gen.FIELD_HELP.get(key)
            if tip:
                ttk.Label(tab, text=tip, wraplength=S(300), foreground='#777', font=self.FT).grid(
                    row=r, column=0, sticky='w', pady=(0, 2))
                r += 1
        tab = ttk.Frame(nb, padding=12); nb.add(tab, text='  Run  ')
        rows = [('Attempts', 'Levels made per run, in parallel; the best is shown first'),
                ('Seed', 'First seed (blank = random). The same seed and settings give the same level'),
                ('Author', 'Author line stored in the level')]
        self.attempts = tk.StringVar(value=str(min(8, os.cpu_count() or 4)))
        self.seed = tk.StringVar()
        self.author = tk.StringVar(value='Hexcells Generator')
        widgets = [ttk.Spinbox(tab, from_=1, to=64, textvariable=self.attempts, width=7),
                   ttk.Entry(tab, textvariable=self.seed, width=12),
                   ttk.Entry(tab, textvariable=self.author, width=24)]
        for i, ((label, tip), w) in enumerate(zip(rows, widgets)):
            ttk.Label(tab, text=label, font=self.FB).grid(row=2 * i, column=0, sticky='w', pady=(6, 0))
            w.grid(row=2 * i, column=1, sticky='w', padx=(8, 0), pady=(6, 0))
            ttk.Label(tab, text=tip, foreground='#777', font=self.FT, wraplength=S(300)).grid(
                row=2 * i + 1, column=0, columnspan=2, sticky='w')
        bar = ttk.Frame(outer); bar.pack(fill='x', pady=(10, 0))
        ttk.Button(bar, text='Close', command=self.adv.withdraw).pack(side='right')
        ttk.Button(bar, text='Reset to preset', command=lambda: self.load_preset(self.last_preset)).pack(side='right', padx=6)

    def toggle_advanced(self):
        if self.adv.state() == 'normal':
            self.adv.withdraw()
        else:
            self.adv.geometry('+%d+%d' % (self.root.winfo_rootx() + 60, self.root.winfo_rooty() + 60))
            self.adv.deiconify(); self.adv.lift()

    # ---------- sidebar graphics ----------
    def draw_diff(self):
        c = self.diff_cv; S = self.S
        c.delete('all')
        r = self.dr; pitch = self.IW / 5
        for i, name in enumerate(gen.PRESETS):
            tag = 'd%d' % i
            cx = pitch * (i + 0.5); cy = S(3) + 0.866 * r
            sel = self.preset.get() == name
            col = DIFF_COL.get(name, T['accent'])
            c.create_polygon(hex_poly(cx, cy, r), fill=col if sel else T['soft'], outline=col,
                             width=S(2), tags=tag)
            n = i + 1; pr = r * 0.12; gap = pr * 2.3
            for j in range(n):
                c.create_polygon(hex_poly(cx + (j - (n - 1) / 2) * gap, cy, pr), fill='white' if sel else col,
                                 outline='', tags=tag)
            c.create_text(cx, cy + 0.866 * r + S(12), text=name, fill=T['ink'] if sel else T['muted'],
                          font=self.FB if sel else self.FS, tags=tag)
            c.tag_bind(tag, '<Button-1>', lambda e, n=name: self.load_preset(n))
            c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2'))
            c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))

    def draw_shapes(self):
        c = self.shape_cv; S = self.S
        c.delete('all')
        pitch = self.IW / 5; th = pitch * 0.98
        for i, fam in enumerate(shapegen.FAMILIES):
            tag = 's%d' % i
            x0 = (i % 5) * pitch; y0 = (i // 5) * th
            sel = self.shape.get() == fam
            round_rect(c, x0 + S(2), y0 + S(2), x0 + pitch - S(2), y0 + th - S(2), S(8),
                       fill=T['accent_bg'] if sel else T['soft'], outline=T['accent'] if sel else '',
                       width=S(2), tags=tag)
            box = (x0 + S(6), y0 + S(5), x0 + pitch - S(6), y0 + th - S(19))
            fill = COL['blue'] if sel else COL['orange']
            if fam == 'Surprise me':
                cols = [COL['black'], COL['orange'], COL['blue'], COL['orange'], COL['blue'], COL['orange'], COL['blue']]
                draw_mini(c, dict(zip(FLOWER7, cols)), box, tags=tag)
                sc, ox, oy = fit(FLOWER7, *box)
                c.create_text(ox, oy, text='?', fill='white', font=('Segoe UI', 8, 'bold'), tags=tag)
            elif fam == 'Text':
                try:
                    cells = shapegen.make(random.Random(0), 'Text', 0, text=self.text_var.get() or 'HEX')
                except Exception:
                    cells = None
                if cells:
                    draw_mini(c, {p: fill for p in cells}, box, tags=tag)
                else:
                    c.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, text='Aa', font=self.FB,
                                  fill=T['muted'], tags=tag)
            else:
                draw_mini(c, {p: fill for p in self.thumbs.get(fam, ())}, box, tags=tag)
            c.create_text(x0 + pitch / 2, y0 + th - S(11), text=SHAPE_LABEL.get(fam, fam), font=self.FT,
                          fill=T['ink'] if sel else T['muted'], tags=tag)
            c.tag_bind(tag, '<Button-1>', lambda e, f=fam: (self.shape.set(f), self.shape_changed()))
            c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2'))
            c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))

    def draw_progress(self):
        c = self.prog_cv; S = self.S
        c.delete('all')
        n = len(self.attempt_state)
        if not n:
            c.configure(height=1); return
        r = S(8) if n <= 16 else S(6)
        px = r * 2.05; py = r * 1.9
        per = max(1, int((self.IW - r) // px))
        rows = (n + per - 1) // per
        c.configure(height=int(rows * py + r * 0.3))
        for i, st in enumerate(self.attempt_state):
            row, col = divmod(i, per)
            c.create_polygon(hex_poly(r + col * px, r * 0.95 + row * py, r * 0.92),
                             fill=ATTEMPT_COL[st], outline='')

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
        self.last_preset = name
        self.diff_help.set(DIFF_HELP[name])
        self.custom_lbl.pack_forget()
        self.draw_diff()

    def shape_changed(self):
        fam = self.shape.get()
        self.shape_help.set(shapegen.FAMILY_HELP.get(fam, 'A different outline family for every attempt.'))
        if fam == 'Text':
            self.text_row.pack(fill='x', pady=(self.S(6), 0), before=self.shape_help_lbl)
        else:
            self.text_row.pack_forget()
        self.draw_shapes()

    def mark_custom(self):
        def go():
            self.preset.set('Custom'); self.diff_help.set(DIFF_HELP['Custom'])
            self.custom_lbl.pack(side='right')
            self.draw_diff()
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
        self.results = []; self.current = None; self.user_selected = False; self.info = {}
        self.busy = True
        self.executor = ProcessPoolExecutor(max_workers=min(n, os.cpu_count() or 4))
        self.pending = self.total = n
        self.attempt_state = ['run'] * n
        self.status.set('Generating %d attempts (seeds %d-%d)...' % (n, base, base + n - 1))
        self.gen_btn.configure(state='disabled', bg='#ffd48a'); self.stop_btn.configure(state='normal')
        self.draw_progress()
        self.redraw()
        for i in range(n):
            fut = self.executor.submit(gen.job, (base + i, prof))
            fut.add_done_callback(lambda f, i=i: self.q.put((i, f)))

    def stop(self):
        if self.executor:
            self.executor.shutdown(wait=False, cancel_futures=True)
        self.attempt_state = ['cancel' if s == 'run' else s for s in self.attempt_state]
        self.finish('Stopped: %d level%s from the attempts that finished.' % (
            len(self.results), '' if len(self.results) == 1 else 's'))

    def finish(self, msg):
        # results stay hidden while a run is going, so no early level is shown and then replaced
        self.busy = False
        self.current = None
        self.executor = None
        self.gen_btn.configure(state='normal', bg=COL['orange']); self.stop_btn.configure(state='disabled')
        self.status.set(msg)
        if self.results:
            self.show(self.results[0])
        else:
            self.redraw()

    def poll(self):
        try:
            while True:
                i, f = self.q.get_nowait()
                if f.cancelled():
                    continue
                self.pending -= 1
                try:
                    res = f.result()
                except Exception as e:  # surface worker errors
                    res = None; self.status.set('An attempt failed: %s' % e)
                if i < len(self.attempt_state):
                    self.attempt_state[i] = 'ok' if res else 'fail'
                    self.draw_progress()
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

    def tick(self):
        if self.busy and not self.current:
            self.anim += 1
            self.draw_board()
        self.root.after(140, self.tick)

    def select(self, i):
        if not self.busy and i < len(self.results):
            self.user_selected = True
            self.show(self.results[i])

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
        aimed = ('Aimed for: %d cells, %d%% blue, %d two-clue steps, longest chain %d, %d column hints, '
                 '%d "?", %d flower clues' % (prof['n'], round(prof['density'] * 100), prof['n2'], prof.get('chain', 0),
                                              prof['cols'], prof['q'], prof.get('flowers', 0)))
        if 'fresh' in s:
            aimed = '%d%% of moves follow from the number just uncovered.   ' % round(100 * s['fresh']) + aimed
        self.info = dict(diffs=diffs, aimed=aimed, verdict=None)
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
        self.copy_btn.configure(text='\u2714  Copied!')
        self.root.after(1500, lambda: self.copy_btn.configure(text='\u2398  Copy to clipboard'))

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
        self.current = dict(seed=0, score=0, level=lev, stats=st, steps=r['steps'])
        self.info = dict(diffs=[], aimed='Level from the clipboard' + (
            ' (purple in the solve order = a step that needs the whole board)' if any(l >= 4 for l, n in r['steps']) else ''),
                         verdict=(r['solved'], 'Solvable without guessing' if r['solved']
                                  else 'Needs a guess: not solvable by logic from the start'))
        self.redraw()

    # ---------- drawing ----------
    def redraw(self):
        self.draw_results()
        self.draw_dash()
        self.draw_board()

    def draw_results(self):
        c = self.res_cv; S = self.S
        c.delete('all')
        CW, CH, G = self.CW, self.CH, S(10)
        if self.busy or not self.results:
            msg = ('Working on it... results appear when all attempts are done' if self.busy
                   else 'No levels yet. Press Generate.')
            c.create_text(c.winfo_width() / 2, CH / 2, text=msg, fill=T['muted'], font=self.F)
            c.configure(scrollregion=(0, 0, 0, 0)); self.res_sb.pack_forget()
            return
        for i, r in enumerate(self.results):
            tag = 'c%d' % i
            x0 = S(2) + i * (CW + G); y0 = S(3); x1 = x0 + CW; y1 = y0 + CH
            sel = r is self.current
            round_rect(c, x0, y0, x1, y1, S(10), fill=T['accent_bg'] if sel else T['soft'],
                       outline=T['accent'] if sel else T['line'], width=S(2) if sel else 1, tags=tag)
            cells = {p: (COL['orange'] if not v['revealed'] else COL['blue'] if v['blue'] else COL['black'])
                     for p, v in r['level']['cells'].items()}
            draw_mini(c, cells, (x0 + S(8), y0 + S(22), x1 - S(8), y0 + S(82)), tags=tag)
            if i == 0:
                chip(c, x0 + S(6), y0 + S(5), '\u2605 Best', 'white', T['ok'], ('Segoe UI', 7, 'bold'), S(5), S(1))
            else:
                c.create_text(x0 + S(10), y0 + S(6), text='#%d' % (i + 1), anchor='nw', fill=T['muted'],
                              font=('Segoe UI', 8, 'bold'), tags=tag)
            s = r['stats']
            c.create_text(x1 - S(9), y0 + S(6), text='seed %d' % r['seed'], anchor='ne', fill=T['muted'],
                          font=('Segoe UI', 7), tags=tag)
            c.create_text(x0 + S(10), y0 + S(92), text=s.get('shape', ''), anchor='w', fill=T['ink'],
                          font=('Segoe UI', 9, 'bold'), tags=tag)
            c.create_text(x0 + S(10), y0 + S(110), text='%d cells \u00b7 %d steps' % (s['cells'], s['steps']),
                          anchor='w', fill=T['muted'], font=self.FT, tags=tag)
            step_bar(c, x0 + S(10), y1 - S(18), x1 - S(10), S(7), r['steps'], tags=tag)
            c.tag_bind(tag, '<Button-1>', lambda e, i=i: self.select(i))
            c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2'))
            c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))
        total = S(4) + len(self.results) * (CW + G)
        c.configure(scrollregion=(0, 0, total, CH + S(6)))
        if total > c.winfo_width() > 1:
            self.res_sb.pack(fill='x', pady=(S(4), 0))
        else:
            self.res_sb.pack_forget()

    def draw_dash(self):
        c = self.dash; S = self.S
        c.delete('all')
        W = max(c.winfo_width(), 200)
        if not self.current:
            c.create_text(W / 2, S(60), text='Level details appear here: size, solve steps and clue types.',
                          fill=T['muted'], font=self.F)
            return
        s = self.current['stats']
        tiles = [('Cells', s['cells'], 'cells'), ('Blue', s.get('blue', 0), 'blue'),
                 ('Steps', s['steps'], 'steps'), ('Longest chain', s.get('chain', '-'), 'chain'),
                 ('Shortcuts', s.get('shortcuts', 0), 'short'), ('Uncovered at start', s.get('revealed', 0), 'start')]
        tw = W / len(tiles); ir = S(15)
        for i, (label, val, icon) in enumerate(tiles):
            x = i * tw; cx = x + S(4) + ir; cy = S(4) + ir
            self.icon(c, icon, cx, cy, ir)
            c.create_text(cx + ir + S(9), cy - S(6), text=str(val), anchor='w', fill=T['ink'], font=self.FN)
            c.create_text(cx + ir + S(10), cy + S(13), text=label, anchor='w', fill=T['muted'], font=self.FT)
        # solve order
        y = S(50)
        c.create_text(0, y + S(7), text='Solve order', anchor='w', fill=T['ink'], font=('Segoe UI', 9, 'bold'))
        lx = W
        for lvl in (3, 2, 1):
            t = c.create_text(lx, y + S(7), text=STEP_NAME[lvl], anchor='e', fill=T['muted'], font=self.FT)
            bx = c.bbox(t)[0]
            c.create_rectangle(bx - S(13), y + S(2), bx - S(4), y + S(11), fill=STEP_COL[lvl], outline='')
            lx = bx - S(22)
        c.create_rectangle(S(84), y, lx - S(4), y + S(14), fill=T['soft'], outline='')
        step_bar(c, S(84), y, lx - S(4), S(14), self.current['steps'])
        # clue chips + warnings
        x = 0; y = S(76); f = ('Segoe UI', 8)
        info = self.info
        if info.get('verdict'):
            ok, txt = info['verdict']
            x = chip(c, x, y, ('\u2714 ' if ok else '\u2716 ') + txt, T['ok'] if ok else T['bad'],
                     T['ok_bg'] if ok else T['bad_bg'], ('Segoe UI', 8, 'bold')) + S(6)
        parts = [(s.get('columns', 0), 'column hint'), (s.get('q', 0), '"?" cell'), (s.get('braces', 0), '{n} / -n- marker'),
                 (s.get('flowers', 0), 'flower clue'), (s.get('zeros', 0), 'line of 0s')]
        any_part = False
        for n, name in parts:
            if n:
                any_part = True
                plural = name.replace('line of', 'lines of') if name.startswith('line') else name + 's'
                x = chip(c, x, y, '%d %s' % (n, name if n == 1 else plural), T['ink'], T['soft'], f) + S(6)
        if not any_part:
            x = chip(c, x, y, 'Plain numbers only', T['muted'], T['soft'], f) + S(6)
        for d in info.get('diffs', []):
            if x > W - S(160):
                break
            x = chip(c, x, y, '\u26a0 ' + d, '#9a5b00', T['warn_bg'], f) + S(6)
        c.create_text(0, S(112), text=info.get('aimed', ''), anchor='w', fill=T['muted'], font=self.FT,
                      width=W)

    def icon(self, c, kind, cx, cy, r):
        if kind == 'cells':
            c.create_polygon(hex_poly(cx, cy, r), fill=COL['orange'], outline='')
        elif kind == 'blue':
            c.create_polygon(hex_poly(cx, cy, r), fill=COL['blue'], outline='')
        elif kind == 'start':
            c.create_polygon(hex_poly(cx, cy, r * 0.9), fill=COL['black'], outline=COL['start'], width=self.S(2))
        else:
            c.create_polygon(hex_poly(cx, cy, r), fill=T['soft'], outline='')
            if kind == 'steps':
                for j, lvl in enumerate((1, 2, 3)):
                    c.create_rectangle(cx - r * 0.5 + j * r * 0.36, cy + r * 0.4 - r * 0.25 * (j + 1),
                                       cx - r * 0.5 + j * r * 0.36 + r * 0.26, cy + r * 0.4, fill=STEP_COL[lvl], outline='')
            elif kind == 'chain':
                for j in range(3):
                    c.create_polygon(hex_poly(cx - r * 0.45 + j * r * 0.45, cy, r * 0.24),
                                     fill=COL['blue'] if j < 2 else COL['orange'], outline='')
            elif kind == 'short':
                c.create_text(cx, cy, text='\u00bb', fill=COL['orange_b'], font=('Segoe UI', 13, 'bold'))

    def draw_placeholder(self):
        c = self.canvas; S = self.S
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        r = S(32); cx, cy = W / 2, H / 2 - S(24)
        lit = self.anim % 7
        base = [COL['black'], COL['orange'], COL['blue'], COL['orange'], COL['blue'], COL['orange'], COL['blue']]
        for i, (x, y) in enumerate(FLOWER7):
            fill = (COL['blue'] if i == lit else COL['orange']) if self.busy else base[i]
            c.create_polygon(hex_poly(cx + x * 1.5 * r, cy + y * 0.866 * r, r * 0.93), fill=fill, outline='white',
                             width=S(2))
        msg = ('Generating... the best level appears when all attempts are done' if self.busy
               else 'Pick a difficulty and an outline, then press Generate')
        c.create_text(cx, cy + 3 * 0.866 * r + S(18), text=msg, fill=COL['dark'], font=('Segoe UI', 12))

    def draw_board(self):
        c = self.canvas
        c.delete('all')
        if not self.current:
            self.draw_placeholder()
            return
        lev = self.current['level']
        cells = lev['cells']; cols = lev['cols']
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        sc, ox, oy = fit(list(cells) + [(cc['x'], cc['y']) for cc in cols], 0, 0, W, H)
        R = 0.577 * 0.93 * sc
        sol = self.show_sol.get()
        font = ('Segoe UI', max(7, int(sc * 0.28)), 'bold')
        cfont = ('Segoe UI', max(6, int(sc * 0.2)), 'bold')
        for (x, y), v in cells.items():
            cx, cy = ox + x * 0.866 * sc, oy + y * 0.5 * sc
            shown = sol or v['revealed']
            if not shown:
                fill = COL['orange']
            elif v['blue']:
                fill = COL['blue']
            else:
                fill = COL['black']
            outline = COL['start'] if (sol and v['revealed']) else 'white'
            c.create_polygon(hex_poly(cx, cy, R), fill=fill, outline=outline, width=max(2, sc * 0.05))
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
            S = self.S
            c.create_polygon(hex_poly(S(16), H - S(14), S(7)), fill=COL['black'], outline=COL['start'], width=2)
            c.create_text(S(28), H - S(14), anchor='w', fill=COL['dark'], font=('Segoe UI', 9),
                          text='uncovered at the start')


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
