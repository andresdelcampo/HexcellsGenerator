"""Level outlines, modelled on the shape families found in the official levels.

Coordinates are SixCells grid coordinates (x, y) with x + y even; neighbours are
(0, +-2) and (+-1, +-1). Internally shapes are built in cube coordinates (q, r, s).

Families: blob, hexagon, diamond, triangle, band, rings, flowers, islands, star,
snowflake, text. Symmetry: none, mirror, mirror2 (left-right + top-bottom), rot3, rot6.
"""
import random

FAMILIES = ['Surprise me', 'Blob', 'Hexagon', 'Diamond', 'Triangle', 'Band', 'Rings',
            'Flowers', 'Islands', 'Dots', 'Stripes', 'Star', 'Snowflake', 'Text']
# Outlines whose pieces are separated by gaps: the generator gives them flower clues
# (blue cells counting blue cells within 2 steps), which reach across a one-cell gap.
SPARSE = {'Islands', 'Dots', 'Stripes'}
# Outlines whose size is fixed by their own rules rather than the Cells setting
FREE_SIZE = {'Text', 'Dots', 'Stripes'}
SYMMETRIES = ['none', 'mirror', 'mirror2', 'rot3', 'rot6']
FAMILY_HELP = {
    'Blob': 'Organic grown shape (uses the symmetry setting)',
    'Hexagon': 'One big hexagon',
    'Diamond': 'Rhombus standing on a point',
    'Triangle': 'Triangle',
    'Band': 'Wide rectangle band',
    'Rings': 'Concentric hexagonal rings with gaps',
    'Flowers': 'Hexagon of small hexagons (solid or ring petals)',
    'Islands': 'Separate copies of a small blob in a row or ring',
    'Dots': 'Cells spread out with one-cell gaps, sometimes linked; solved through flower clues and columns',
    'Stripes': 'Separate vertical stripes side by side, linked by flower clues',
    'Star': 'Hexagon centre with arms along the six axes',
    'Snowflake': 'Blob with full 6-fold symmetry and mirror',
    'Text': 'Your word drawn in cells (up to ~6 letters)',
}

MAX_W, MAX_H = 29, 30  # keep inside the 33x33 board with room for column hints


# ---------- coordinate helpers ----------
def to_cube(p):
    x, y = p
    q = x; r = (y - x) // 2
    return (q, r, -q - r)


def from_cube(c):
    q, r, s = c
    return (q, 2 * r + q)


def rot60(c):
    q, r, s = c
    return (-r, -s, -q)


def mirror_c(c):  # left-right mirror (x -> -x)
    x, y = from_cube(c)
    return to_cube((-x, y))


def flip_c(c):  # top-bottom mirror (y -> -y)
    x, y = from_cube(c)
    return to_cube((x, -y))


def dist(c):
    return max(abs(c[0]), abs(c[1]), abs(c[2]))


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


DIRS = [(1, -1, 0), (1, 0, -1), (0, 1, -1), (-1, 1, 0), (-1, 0, 1), (0, -1, 1)]


def orbit(c, sym):
    out = {c}
    if sym in ('rot3', 'rot6'):
        k = 1 if sym == 'rot6' else 2
        cur = c
        for _ in range(6 // k - 1):
            for _ in range(k):
                cur = rot60(cur)
            out.add(cur)
    if sym in ('mirror', 'mirror2'):
        out |= {mirror_c(o) for o in list(out)}
    if sym == 'mirror2':
        out |= {flip_c(o) for o in list(out)}
    return out


def hexagon(radius, center=(0, 0, 0)):
    out = set()
    for q in range(-radius, radius + 1):
        for r in range(max(-radius, -q - radius), min(radius, -q + radius) + 1):
            out.add(add(center, (q, r, -q - r)))
    return out


def ring(radius, center=(0, 0, 0)):
    return {c for c in hexagon(radius, center) if dist((c[0] - center[0], c[1] - center[1], c[2] - center[2])) == radius}


def symmetrize(cells, sym):
    out = set()
    for c in cells:
        out |= orbit(c, sym)
    return out


# ---------- families (all return cube-coordinate sets) ----------
def fam_blob(rng, n, sym, compact=False):
    cells = orbit((0, 0, 0), sym)
    while len(cells) < n:
        frontier = [add(c, d) for c in cells for d in DIRS if add(c, d) not in cells]
        if compact:  # favour cells that touch many others: rounder blobs
            w = [sum(add(f, d) in cells for d in DIRS) ** 2 for f in frontier]
            c = rng.choices(frontier, w)[0]
        else:
            c = rng.choice(frontier)
        cells |= orbit(c, sym)
    return cells


def fam_hexagon(rng, n, sym):
    r = 1
    while len(hexagon(r + 1)) <= n * 1.15:
        r += 1
    return hexagon(r)


def fam_diamond(rng, n, sym):
    # |x| + |y| <= k on the grid: a rhombus with points left/right and top/bottom
    k = 2
    while len(_diamond_xy(k + 1)) <= n * 1.15:
        k += 1
    return {to_cube(p) for p in _diamond_xy(k)}


def _diamond_xy(k):
    return {(x, y) for x in range(-k, k + 1) for y in range(-k, k + 1)
            if (x + y) % 2 == 0 and abs(x) + abs(y) <= k}


def fam_triangle(rng, n, sym):
    a = 2
    while (a + 1) * (a + 2) // 2 <= n * 1.1:
        a += 1
    cells = {(q, r, -q - r) for q in range(a) for r in range(a) if q + r < a}
    return cells


def fam_band(rng, n, sym):
    h = rng.choice([4, 5, 6])
    w = max(3, round(n / h))
    xy = {(x, y) for x in range(w) for y in range(0, 2 * h, 1) if (x + y) % 2 == 0}
    return {to_cube(p) for p in xy}


def fam_rings(rng, n, sym):
    gap = rng.choice([1, 2])
    period = 1 + gap
    R = 2
    while sum(len(ring(k)) for k in range(R + 2) if k % period == 0 or k == 0) <= n * 1.15:
        R += 1
    cells = set()
    for k in range(R + 1):
        if k % period == 0:
            cells |= ring(k) if k else {(0, 0, 0)}
    # join rings with spokes so the shape reads as one piece
    if rng.random() < 0.7:
        for d in DIRS[::2 if rng.random() < 0.5 else 1]:
            for k in range(1, R + 1):
                cells.add(scale(d, k))
    return cells


def fam_flowers(rng, n, sym):
    """Petals (small solid or hollow hexagons) on a hexagonal lattice: 1, 6, 7, 12, 18 or 19 of them."""
    petals = {('solid', 1): hexagon(1), ('hollow', 1): ring(1),
              ('solid', 2): hexagon(2), ('hollow', 2): hexagon(2) - {(0, 0, 0)},
              ('ring', 2): ring(2)}
    layouts = {'7': [0, 1], 'ring6': [1], '19': [0, 1, 2], 'ring12': [2], '18': [1, 2]}
    options = []
    for (kind, pr), petal in petals.items():
        for gap in (0, 1):
            d = 2 * pr + 1 + gap
            for name, ks in layouts.items():
                centers = set()
                for k in ks:
                    centers |= {scale(c, d) for c in ring(k)} if k else {(0, 0, 0)}
                cells = {add(c, p) for c in centers for p in petal}
                xy = [from_cube(c) for c in cells]
                w = max(p[0] for p in xy) - min(p[0] for p in xy)
                h = max(p[1] for p in xy) - min(p[1] for p in xy)
                if w <= MAX_W and h <= MAX_H:
                    options.append((abs(len(cells) - n) / n, rng.random(), cells))
    options.sort(key=lambda o: o[:2])
    good = [o for o in options if o[0] <= 0.2] or options[:1]
    return rng.choice(good)[2]


def fam_islands(rng, n, sym):
    count = rng.choice([3, 4, 4, 5, 7])
    size = max(4, n // count)
    blob = fam_blob(rng, size, rng.choice(['mirror', 'none', 'rot3']), compact=True)
    if count == 7:  # one in the middle, six around it
        rad = max(dist(c) for c in blob)
        step = 2 * rad + 2
        centers = {(0, 0, 0)} | {scale(d, step) for d in DIRS}
        return {add(c, b) for c in centers for b in blob}
    xy = [from_cube(c) for c in blob]
    bw = max(p[0] for p in xy) - min(p[0] for p in xy) + 1
    bh = max(p[1] for p in xy) - min(p[1] for p in xy) + 2
    dx = bw + 2 + (bw % 2)                  # even shifts keep x + y even
    dy = bh + 2 + (bh % 2)
    per_row = max(1, min(count, (MAX_W + 2) // dx))
    out = set()
    for i in range(count):
        row, col = divmod(i, per_row)
        # stagger rows like a honeycomb
        ox = col * dx + (dx // 2 if row % 2 else 0)
        ox += ox % 2
        for x, y in xy:
            out.add(to_cube((x + ox, y + row * dy)))
    return out


def fam_dots(rng, n, sym):
    link = rng.choice([0.0, 0.0, 0.15, 0.3])     # share of neighbouring dots joined by a cell
    m = max(7, min(37, round(n / (1 + 2.5 * link))))
    base = hexagon(3) if m >= 37 else fam_blob(rng, m, rng.choice(['mirror', 'rot6', 'mirror2']), compact=True)
    cells = {scale(c, 2) for c in base}
    if link:
        mids = sorted({add(scale(c, 2), d) for c in base for d in DIRS if add(c, d) in base})
        for mid in mids:
            if mid not in cells and rng.random() < link:
                cells |= {o for o in orbit(mid, 'mirror') if o in mids}
    return cells


def fam_stripes(rng, n, sym):
    k = rng.choice([5, 7, 7, 9])
    avg = max(2, min(14, round(n / k)))
    heights = {}
    for i in range(k // 2 + 1):
        h = max(2, min(15, avg + rng.randint(-2, 2)))
        off = rng.randint(-1, 1) if rng.random() < 0.5 else 0  # stagger, in cells
        heights[i] = heights[-i] = (h, off)
    xy = set()
    for i, (h, off) in heights.items():
        x = 2 * i
        for j in range(h):
            xy.add((x, 2 * (j + off) - h + (h % 2)))
    return {to_cube(p) for p in xy}


def fam_star(rng, n, sym):
    six = rng.random() < 0.6
    if six:   # six thin arms around a hexagon
        core = 2 if n >= 40 else 1
        body = hexagon(1) if n >= 45 else {(0, 0, 0)}
        arms = DIRS
    else:     # three thick arms
        core = 1 if n < 60 else 2
        body = hexagon(1)
        arms = DIRS[::2]
    cells = hexagon(core)
    L = core + 2
    while True:
        test = set(cells)
        for d in arms:
            for k in range(core + 1, L + 1):
                test |= {add(scale(d, k), o) for o in body}
        if len(test) >= n or L >= 14:
            return test
        L += 1


def fam_snowflake(rng, n, sym):
    # grow in one 30-degree wedge, then apply rot6 + mirror (dihedral, 12-fold)
    cells = {(0, 0, 0)}
    while len(cells) < n:
        frontier = [add(c, d) for c in cells for d in DIRS if add(c, d) not in cells]
        c = rng.choice(frontier)
        for o in orbit(c, 'rot6'):
            cells |= orbit(o, 'mirror')
    return cells


FONT = {  # 3x5 pixel font
    'A': ['010', '101', '111', '101', '101'], 'B': ['110', '101', '110', '101', '110'],
    'C': ['011', '100', '100', '100', '011'], 'D': ['110', '101', '101', '101', '110'],
    'E': ['111', '100', '110', '100', '111'], 'F': ['111', '100', '110', '100', '100'],
    'G': ['011', '100', '101', '101', '011'], 'H': ['101', '101', '111', '101', '101'],
    'I': ['111', '010', '010', '010', '111'], 'J': ['001', '001', '001', '101', '010'],
    'K': ['101', '101', '110', '101', '101'], 'L': ['100', '100', '100', '100', '111'],
    'M': ['101', '111', '111', '101', '101'], 'N': ['110', '101', '101', '101', '101'],
    'O': ['010', '101', '101', '101', '010'], 'P': ['110', '101', '110', '100', '100'],
    'Q': ['010', '101', '101', '110', '011'], 'R': ['110', '101', '110', '101', '101'],
    'S': ['011', '100', '010', '001', '110'], 'T': ['111', '010', '010', '010', '010'],
    'U': ['101', '101', '101', '101', '111'], 'V': ['101', '101', '101', '101', '010'],
    'W': ['101', '101', '111', '111', '101'], 'X': ['101', '101', '010', '101', '101'],
    'Y': ['101', '101', '010', '010', '010'], 'Z': ['111', '001', '010', '100', '111'],
    '0': ['111', '101', '101', '101', '111'], '1': ['010', '110', '010', '010', '111'],
    '2': ['110', '001', '010', '100', '111'], '3': ['110', '001', '010', '001', '110'],
    '4': ['101', '101', '111', '001', '001'], '5': ['111', '100', '110', '001', '110'],
    '6': ['011', '100', '111', '101', '111'], '7': ['111', '001', '010', '010', '010'],
    '8': ['111', '101', '111', '101', '111'], '9': ['111', '101', '111', '001', '110'],
    '!': ['1', '1', '1', '0', '1'], '?': ['110', '001', '010', '000', '010'],
    '-': ['000', '000', '111', '000', '000'], ' ': ['0', '0', '0', '0', '0'],
}


def text_cells(word):
    """Pixel font on the hex grid. Each pixel row is one cell-row (y step 2)."""
    xy = set(); x0 = 0
    for ch in word.upper():
        g = FONT.get(ch, FONT['?'])
        w = len(g[0])
        for row, line in enumerate(g):
            for col, bit in enumerate(line):
                if bit == '1':
                    x = x0 + col
                    xy.add((x, 2 * row + (x % 2)))
        x0 += w + 1
    return {to_cube(p) for p in xy}


# ---------- public ----------
def make(rng, family, n, sym='mirror', holes=0.0, text='HEX', meta=None):
    """Return a set of (x, y) cells, or None if the result is unusable.

    meta, if given, receives the family actually used (useful with 'Surprise me')."""
    if family == 'Surprise me':
        family = rng.choice(FAMILIES[1:-1])
        sym = rng.choice(['mirror', 'mirror', 'mirror2', 'rot3', 'rot6'])
        holes = rng.choice([0, 0, 0.08, 0.15])
    if meta is not None:
        meta['family'] = family
    f = {'Blob': fam_blob, 'Hexagon': fam_hexagon, 'Diamond': fam_diamond, 'Triangle': fam_triangle,
         'Band': fam_band, 'Rings': fam_rings, 'Flowers': fam_flowers, 'Islands': fam_islands,
         'Star': fam_star, 'Snowflake': fam_snowflake, 'Dots': fam_dots, 'Stripes': fam_stripes}.get(family)
    if family == 'Text':
        cells = text_cells(text or 'HEX')
    elif f is None:
        raise ValueError('unknown shape family %r' % family)
    else:
        cells = f(rng, n, sym)
    if holes > 0 and family != 'Text':
        # remove whole symmetry orbits so the outline keeps its symmetry; never empty the shape
        keep_sym = sym if family in ('Blob',) else 'mirror'
        target = int(len(cells) * holes)
        removed = 0; tries = 0
        while removed < target and tries < 2000:
            tries += 1
            c = rng.choice(sorted(cells))
            orb = {o for o in orbit(c, keep_sym) if o in cells}
            nb = sum(add(c, d) in cells for d in DIRS)
            if nb == 6 or (nb >= 4 and rng.random() < 0.3):  # prefer interior holes
                cells -= orb; removed += len(orb)
    xy = {from_cube(c) for c in cells}
    xs = [p[0] for p in xy]; ys = [p[1] for p in xy]
    if not xy or max(xs) - min(xs) > MAX_W or max(ys) - min(ys) > MAX_H:
        return None
    # recentre so x spans around 0 (keeps parity of x + y even)
    dx = -((min(xs) + max(xs)) // 2)
    dy = -((min(ys) + max(ys)) // 2)
    if (dx + dy) % 2:
        dy += 1
    return {(x + dx, y + dy) for x, y in xy}
