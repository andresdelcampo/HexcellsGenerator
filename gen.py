"""Hexcells-style level generator.

Pipeline: shape (see shapegen.py) -> random solution -> full clue set ->
simulated annealing over which clues are shown / marked {n} -n- / revealed / which
column hints exist, scored against a target profile. Every candidate is checked by the
logic-only solver, so a level never needs guessing.

Step difficulty (see solver.py): a "1-clue step" needs one clue on its own, a "2-clue
step" needs two clues combined, a "3-clue step" needs three. Profile targets say how many
of each the solve should contain.

CLI:  python gen.py --preset medium --seeds 1 2 3
"""
import random, math, copy, sys, json, argparse
from collections import Counter
from solver import Level, solve, NB, FL, grouped, col_members, clear_cache, play, flow_stats
import shapegen

STEPS = {'|': (0, 1), '\\': (1, 1), '/': (-1, 1)}

# Presets give a range (lo, hi) for most fields; every attempt draws its own values,
# so a batch of levels varies the way the official ones do (see README). A plain value
# is used as is. Counts are targets, not hard limits. "forced" 3-clue steps are moments
# where no easier move exists.
PRESETS = {
    'Easy': dict(n=(22, 40), density=(0.30, 0.45), rev_max=(4, 7), easy_open=4,
                 n2=(0, 1), n3=0, min_short=0, cps=(3.6, 5.0), cols=(0, 3), q=0, flowers=0, zeros=(0, 1), chain=(2, 7),
                 braces=True, max_cascade=(7, 9), markers=0, linked_max=0.12, iters=1200),
    'Medium': dict(n=(34, 58), density=(0.32, 0.50), rev_max=(3, 6), easy_open=3,
                   n2=(1, 4), n3=0, min_short=(0, 2), cps=(3.2, 4.4), cols=(2, 7), q=(0, 3), flowers=0, zeros=(0, 1), chain=(2, 9),
                   braces=True, max_cascade=(7, 9), markers=0, linked_max=0.12, iters=1500),
    'Hard': dict(n=(44, 75), density=(0.34, 0.52), rev_max=(3, 6), easy_open=3,
                 n2=(3, 6), n3=0, min_short=(1, 4), cps=(2.9, 3.8), cols=(4, 11), q=(2, 7), flowers=(0, 6), zeros=(0, 1), chain=(2, 10),
                 braces=True, max_cascade=(6, 8), markers=0, linked_max=0.12, iters=1800),
    'Expert': dict(n=(55, 95), density=(0.36, 0.55), rev_max=(2, 5), easy_open=2,
                   n2=(4, 8), n3=(0, 1), min_short=(2, 5), cps=(2.6, 3.5), cols=(6, 15), q=(4, 12), flowers=(2, 12), zeros=(0, 1), chain=(2, 10),
                   braces=True, max_cascade=(6, 8), markers=0, linked_max=0.12, iters=2000),
    # Modelled on the biggest, hardest official levels (Infinite 3-6, 4-5, 5-3, 5-6, 6-4, 6-5):
    # Expert's pacing over about twice the cells (up to 240; only Blob and Diamond outlines get
    # past about 220 on the board, others settle for less), with many "?" cells, column hints and optional shortcuts, {n}/-n- markers
    # used freely (not only where essential) and more chain moves
    # that lean on a nearby clue. The opening stays easy; 1-3 forced
    # 3-clue steps later on (the six levels: 0-5, about one per 25 steps).
    'Master': dict(n=(160, 240), density=(0.31, 0.42), rev_max=(4, 10), easy_open=3,
                   n2=(6, 10), n3=(1, 3), min_short=(20, 45), cps=(2.7, 3.8), cols=(10, 25), q=(20, 45),
                   flowers=(0, 30), zeros=(0, 2), chain=(4, 8), braces=True, max_cascade=(12, 20),
                   markers=(0.08, 0.16), linked_max=0.25, iters=900),
}

# Shape settings are independent of difficulty: presets leave them alone.
SHAPE_DEFAULTS = dict(shape='Surprise me', sym='any', holes=0.0, text='HEX')

FIELD_HELP = {
    'n': 'Number of cells',
    'density': 'Fraction of cells that are blue',
    'shape': 'Outline family (see the tooltip list in the README). "Surprise me" picks one at random',
    'sym': 'Outline symmetry for Blob shapes: any (random), mirror, mirror2 (both axes), rot3, rot6. The solution is never symmetric',
    'holes': 'Fraction of cells punched out as symmetric holes (0 = none)',
    'text': 'Word drawn by the Text shape (Cells is ignored then)',
    'rev_max': 'Most cells uncovered at the start',
    'easy_open': 'First N steps must be 1-clue steps',
    'n2': '2-clue steps (two clues combined) in the solve',
    'n3': '3-clue steps with no easier move available (0 = never forced)',
    'min_short': 'Optional 3-clue shortcuts (at least)',
    'cps': 'Pacing: cells uncovered per step (lower = more, smaller steps)',
    'cols': 'Column hints',
    'q': 'Black cells shown as ? (no number)',
    'chain': 'Longest chain: moves in a row where each uses the number the previous move just uncovered. '
             'Long domino runs need a lucky layout; the search gets as close as it can',
    'zeros': 'Short lines of 0 cells (2-5 long, hidden at the start): an easy break, as in about half '
             'the official levels',
    'flowers': 'Blue cells that show how many blue cells lie within 2 steps (as in the later official levels). '
               'Dots, Stripes and Islands outlines always get some',
    'braces': 'Allow {n} / -n- markers (kept only where essential)',
    'max_cascade': 'Largest batch of cells one step may uncover',
    'markers': 'Share of numbers shown as {n} / -n- even where not essential (only numbers of 2 or more can be) '
               '(0 = only where essential; the hardest official levels: about 0.08-0.16)',
    'linked_max': 'Most chain moves (as a share of all moves) that combine the new number with a '
                  'nearby clue before the score is penalised (official levels: 0.12, the hardest 0.25)',
    'iters': 'Search effort per attempt',
}

FREE_SIZE_MAX = 120  # Dots and Stripes outlines top out around 100-130 cells
FLOAT_FIELDS = {'density', 'cps', 'holes', 'markers', 'linked_max'}
SKEW_LOW = set()  # the search pulls long chain targets toward 3-5 anyway, so draw them evenly
CHAIN_W = 0.8
LINKED_OK = 0.12  # official levels: 5-11% of moves extend a chain with help from a nearby clue


def sample_profile(prof, seed):
    """Turn a profile with (lo, hi) ranges into fixed values, reproducibly per seed."""
    rng = random.Random(seed * 7919 + 17)
    out = dict(SHAPE_DEFAULTS)
    for k, v in prof.items():
        if isinstance(v, (tuple, list)) and len(v) == 2:
            lo, hi = sorted(v)
            if k in FLOAT_FIELDS:
                v = round(rng.uniform(lo, hi), 2)
            elif k in SKEW_LOW:  # smaller of two draws: short values common, long ones rarer
                v = min(rng.randint(int(lo), int(hi)), rng.randint(int(lo), int(hi)))
            else:
                v = rng.randint(int(lo), int(hi))
        out[k] = v
    if out['sym'] == 'any':
        out['sym'] = rng.choice(['mirror', 'mirror', 'mirror2', 'rot3', 'rot6'])
    return out


def zero_chains(cells, hidden_only=True):
    """Groups of 2+ adjacent black cells showing a plain 0 (hidden at the start)."""
    z = {p for p, v in cells.items() if not v['blue'] and v['clue'] == ('+', 0)
         and not (hidden_only and v['revealed'])}
    out, seen = [], set()
    for p in sorted(z):
        if p in seen:
            continue
        comp, st = {p}, [p]; seen.add(p)
        while st:
            x, y = st.pop()
            for dx, dy in NB:
                q = (x + dx, y + dy)
                if q in z and q not in seen:
                    seen.add(q); comp.add(q); st.append(q)
        if len(comp) >= 2:
            out.append(comp)
    return out


def carve_zero_chains(rng, shape, count, nblue):
    """Pick `count` short paths (2-5 cells; mostly straight, sometimes bending) whose cells
    and neighbours will all be black, so each shows 0. Skips any that would leave too few
    cells for the blue ones."""
    chains, blocked = [], set()
    for _ in range(count):
        for _try in range(60):
            L = rng.choice([2, 2, 3, 3, 3, 4, 5])
            bend = rng.random() < 0.3
            d = rng.randrange(6)
            p = rng.choice(sorted(shape))
            path = [p]
            while len(path) < L:
                if bend and rng.random() < 0.4:
                    d = (d + rng.choice([-1, 1])) % 6
                x, y = path[-1]
                q = (x + NB6[d][0], y + NB6[d][1])
                if q not in shape or q in path:
                    break
                path.append(q)
            if len(path) < L:
                continue
            zone = set(path) | {(x + dx, y + dy) for x, y in path for dx, dy in NB}
            if zone & blocked:
                continue
            if len(shape - blocked - (zone & shape)) < nblue + 3:
                return chains
            chains.append(set(path)); blocked |= zone
            break
    return chains


def sharpen_chains(rng, shape, chains, keep_black, chosen):
    """Cells around a 0 line should not show 0 themselves (that turns lines into clumps):
    give each one a blue neighbour outside the zone, moving a blue cell from elsewhere so
    the blue count stays the same."""
    path = set().union(*chains)
    ring = sorted(keep_black - path)
    for n in ring:
        x, y = n
        nbrs = [(x + dx, y + dy) for dx, dy in NB if (x + dx, y + dy) in shape]
        if any(q in chosen for q in nbrs):
            continue
        cand = [q for q in nbrs if q not in keep_black]
        if not cand:
            continue
        donors = [b for b in sorted(chosen) if b not in keep_black and
                  all(any(r in chosen and r != b for r in [(m[0] + dx, m[1] + dy) for dx, dy in NB])
                      for m in ring if abs(m[0] - b[0]) <= 1 and abs(m[1] - b[1]) <= 2)]
        if not donors:
            continue
        chosen.discard(rng.choice(donors)); chosen.add(rng.choice(cand))


# the six neighbour directions in rotational order (for bending paths)
NB6 = [(0, -2), (1, -1), (1, 1), (0, 2), (-1, 1), (-1, -1)]


def ring_clue(cells, blue, p):
    x, y = p
    mem = [(x + dx, y + dy) for dx, dy in NB if (x + dx, y + dy) in cells]
    bl = [m for m in mem if blue[m]]
    return len(bl), grouped(bl)


def col_candidates(cells, blue):
    out = []
    for name, (dx, dy) in STEPS.items():
        for (x, y) in cells:
            mx, my = (x - dx, y - dy) if name != '|' else (x, y - 2)
            if any((mx - k * dx, my - k * dy) in cells for k in range(0, 40)):
                continue
            mem = col_members(cells, mx, my, (dx, dy))
            if len(mem) < 3 or mem[0] != (x, y):
                continue
            seq = [blue[m] for m in mem]
            runs = sum(1 for i, b in enumerate(seq) if b and (i == 0 or not seq[i - 1]))
            out.append(dict(x=mx, y=my, step=(dx, dy), name=name, n=sum(seq), runs=runs))
    seen = set(); res = []
    for c in out:
        key = tuple(col_members(cells, c['x'], c['y'], c['step']))
        if key not in seen:
            seen.add(key); res.append(c)
    return res


class Cand:
    """Genome: per black cell show/typed flags, per blue cell flower flag, revealed set,
    chosen columns."""

    def __init__(self, cells, blue, cols):
        self.cells = cells; self.blue = blue; self.cols_all = cols
        self.blacks = sorted(p for p in cells if not blue[p])
        self.show = {p: True for p in self.blacks}
        self.typed = {p: False for p in self.blacks}
        self.blues = sorted(p for p in cells if blue[p])
        self.flower = {p: False for p in self.blues}
        self.rev = set()
        self.cols = []  # list of (index, typed)
        self.protected = set()

    def revealable(self):
        return [p for p in self.blacks if p not in self.protected] + [p for p in self.blues if self.flower[p]]

    def level(self):
        cells = {}
        for p in self.cells:
            clue = None
            if not self.blue[p] and self.show[p]:
                n, g = ring_clue(self.cells, self.blue, p)
                clue = (('c' if g else 'n'), n) if self.typed[p] and n >= 2 else ('+', n)
            elif self.blue[p] and self.flower[p]:
                x, y = p
                clue = ('+', sum(self.blue.get((x + dx, y + dy), False) for dx, dy in FL))
            cells[p] = dict(blue=self.blue[p], revealed=p in self.rev, clue=clue)
        cols = []
        for i, t in self.cols:
            c = self.cols_all[i]
            typ = ('c' if c['runs'] <= 1 else 'n') if t and c['n'] >= 2 else '+'
            cols.append(dict(x=c['x'], y=c['y'], step=c['step'], clue=(typ, c['n'])))
        return dict(cells=cells, cols=cols)


def marker_free(cand, i):
    """A column hint needs its own board square: two hints (different directions)
    can start from the same square, but the .hexcells format can hold only one."""
    c = cand.cols_all[i]
    return all((cand.cols_all[j]['x'], cand.cols_all[j]['y']) != (c['x'], c['y']) for j, _ in cand.cols)


def run_solver(lev, prof, probe=None):
    max_k = 3 if prof['n3'] > 0 else 2
    if probe is None:
        probe = prof['min_short'] > 0
    return solve(Level(lev), max_k=max_k, use_global=False, probe3=probe)


def stats(r):
    st = r['steps']
    c = Counter(l for l, n in st)
    return dict(cells=r['N'], steps=len(st), one=c.get(1, 0), two=c.get(2, 0), three=c.get(3, 0),
                shortcuts=r.get('shortcuts', 0), opening=[l for l, n in st[:5]],
                biggest=max(n for l, n in st) if st else 0)


def evaluate(cand, prof, probe=False):
    try:
        r = run_solver(cand.level(), prof, probe=probe)
    except RuntimeError:
        return None, None
    if not r['solved']:
        return None, r
    st = r['steps']
    nsteps = len(st)
    c2 = sum(1 for l, n in st if l == 2); c3 = sum(1 for l, n in st if l == 3)
    s = 0
    s += 3 * (r['N'] / max(1, nsteps) - prof['cps']) ** 2
    s += 1.5 * abs(c2 - prof['n2'])
    s += 4 * abs(c3 - prof['n3'])
    if probe and prof['min_short'] > 0:
        s += 2 * max(0, prof['min_short'] - r['shortcuts'])
    s += 10 * sum(1 for l, n in st[:prof['easy_open']] if l >= 2)
    s += 0.3 * max(0, max(n for l, n in st) - prof['max_cascade'])
    s += 0.6 * abs(sum(1 for p in cand.blacks if not cand.show[p]) - prof['q'])
    s += 1.5 * max(0, len(cand.rev) - prof['rev_max']) + 2 * (len(cand.rev) == 0)
    s += 0.3 * abs(len(cand.cols) - prof['cols'])
    s += 0.5 * abs(sum(cand.flower.values()) - prof.get('flowers', 0))
    if prof.get('chain'):
        fl = flow_stats(play(cand.level())[0])
        r['flow'] = fl
        s += CHAIN_W * abs(fl['chain'] - prof['chain'])
        s += 8 * max(0, fl['linked'] - prof.get('linked_max', LINKED_OK))
    return s, r


def full_profile(prof):
    p = dict(SHAPE_DEFAULTS, **prof)
    if 'symmetric' in prof and 'shape' not in prof:  # profiles from older versions
        p.update(shape='Blob', sym='mirror' if prof['symmetric'] else 'none')
    return p


def generate(seed, prof, progress=None):
    """One annealing attempt. Returns dict(score, cand, solve) or None."""
    rng = random.Random(seed)
    prof = sample_profile(full_profile(prof), seed)
    meta = {}
    for tries in range(200):
        if tries >= 50 and tries % 10 == 0:  # outline cannot reach this size: settle for smaller
            prof['n'] = max(8, round(prof['n'] * 0.93))
        shape = shapegen.make(rng, prof['shape'], prof['n'], prof['sym'], prof['holes'], prof['text'], meta)
        if shape and prof['shape'] == 'Surprise me' and not prof.get('flowers')                 and meta.get('family') in shapegen.SPARSE:
            continue  # flower-clue outlines only where the difficulty allows flowers
        if shape and prof['shape'] == 'Surprise me' and prof['n'] >= FREE_SIZE_MAX \
                and meta.get('family') in shapegen.FREE_SIZE and len(shape) < 0.6 * prof['n']:
            continue  # Dots / Stripes / Text cannot grow to Master sizes; pick another outline
        if shape and (meta.get('family') in shapegen.FREE_SIZE
                      or len(shape) >= 0.6 * prof['n']) and len(shape) >= 8:
            break
    else:
        return None
    clear_cache()  # free memory from the previous attempt
    nb = max(1, min(len(shape) - 3, round(len(shape) * prof['density'])))
    chains = carve_zero_chains(rng, shape, prof.get('zeros', 0), nb)
    keep_black = set().union(*chains) if chains else set()
    keep_black |= {(x + dx, y + dy) for x, y in keep_black for dx, dy in NB}
    chosen = set(rng.sample(sorted(shape - keep_black), nb))
    if chains:
        sharpen_chains(rng, shape, chains, keep_black, chosen)
    blue = {p: p in chosen for p in shape}
    cols = col_candidates(shape, blue)
    c = Cand(shape, blue, cols)
    if len(c.blacks) < 3:
        return None
    if meta.get('family') in shapegen.SPARSE:  # gaps between pieces need flower clues
        prof['flowers'] = max(prof.get('flowers', 0), round(0.4 * len(c.blues)))
    if prof.get('flowers', 0) > 0:  # start with every flower shown; the search trims them
        c.flower = {p: True for p in c.blues}
    c.protected = set().union(*chains) if chains else set()  # 0 chains: always numbered, never pre-revealed
    c.rev = set(rng.sample([p for p in c.blacks if p not in c.protected], min(2, len(c.blacks))))
    if cols and prof['cols']:
        for i in rng.sample(range(len(cols)), len(cols)):
            if len(c.cols) >= prof['cols']:
                break
            if marker_free(c, i):
                c.cols.append((i, False))
    score, r = evaluate(c, prof)
    tries = 0
    while score is None:
        hidden = [p for p in c.revealable() if p not in c.rev]
        if not hidden or tries > 80:
            return None
        c.rev.add(rng.choice(hidden)); tries += 1
        score, r = evaluate(c, prof)
    iters = prof['iters']
    use_flowers = prof.get('flowers', 0) > 0
    best = (score, copy.deepcopy(c), r)
    for it in range(iters):
        if progress and it % 100 == 0:
            progress(it / iters)
        T = 2.0 * (1 - it / iters) + 0.05
        m = copy.deepcopy(c)
        mv = rng.random()
        if use_flowers and m.blues and rng.random() < 0.2:
            p = rng.choice(m.blues); m.flower[p] = not m.flower[p]
            if not m.flower[p]:
                m.rev.discard(p)
        elif mv < 0.35:
            p = rng.choice(m.blacks)
            if p not in m.protected:
                m.show[p] = not m.show[p]
        elif mv < 0.55:
            if not prof['braces']:
                continue
            p = rng.choice(m.blacks); m.typed[p] = not m.typed[p]
        elif mv < 0.75:
            hidden = [p for p in m.revealable() if p not in m.rev]
            if m.rev and rng.random() < 0.6:
                m.rev.discard(rng.choice(sorted(m.rev)))
            elif hidden:
                m.rev.add(rng.choice(hidden))
        elif cols:
            if m.cols and rng.random() < 0.4:
                m.cols.pop(rng.randrange(len(m.cols)))
            elif m.cols and prof['braces'] and rng.random() < 0.5:
                k = rng.randrange(len(m.cols)); i, t = m.cols[k]; m.cols[k] = (i, not t)
            else:
                i = rng.randrange(len(cols))
                if marker_free(m, i):
                    m.cols.append((i, False))
        s2, r2 = evaluate(m, prof)
        if s2 is None:
            continue
        if s2 < score or rng.random() < math.exp(-(s2 - score) / T):
            c, score, r = m, s2, r2
            if score < best[0]:
                best = (score, copy.deepcopy(c), r)
    score, c, r = best
    # keep {n} / -n- markers only where they are essential
    for p in c.blacks:
        if c.typed[p]:
            c.typed[p] = False
            if not run_solver(c.level(), prof, probe=False)['solved']:
                c.typed[p] = True
    for k, (i, t) in enumerate(c.cols):
        if t:
            c.cols[k] = (i, False)
            if not run_solver(c.level(), prof, probe=False)['solved']:
                c.cols[k] = (i, True)
    add_markers(rng, c, prof.get('markers', 0) if prof['braces'] else 0)
    # final ranking includes the (slow) optional-shortcut count
    score, r = evaluate(c, prof, probe=prof['min_short'] > 0)
    if score is None:
        return None
    return dict(score=score, cand=c, solve=r, shape=meta.get('family', prof['shape']), prof=prof)


def add_markers(rng, c, share):
    """Show extra {n} / -n- markers until `share` of the black cells' numbers carry one, as
    the hardest official levels do (only numbers of 2 or more can). Markers only add information, so
    the level stays solvable; the final evaluation reflects any easier steps."""
    if share <= 0:
        return
    lev = c.level()['cells']
    shown = [p for p in c.blacks if c.show[p]]
    eligible = [p for p in shown if lev[p]['clue'][1] >= 2]
    want = round(share * len(shown)) - sum(1 for p in eligible if c.typed[p])
    pool = [p for p in eligible if not c.typed[p]]
    for p in rng.sample(pool, max(0, min(want, len(pool)))):
        c.typed[p] = True


def job(args):
    """Multiprocessing entry point: (seed, prof) -> picklable summary or None."""
    seed, prof = args
    g = generate(seed, prof)
    if not g:
        return None
    c = g['cand']
    st = stats(g['solve'])
    st.update(revealed=len(c.rev), columns=len(c.cols),
              q=sum(1 for p in c.blacks if not c.show[p]),
              blue=sum(c.blue.values()))
    lev = c.level()
    # final guard: the exported text must still be solvable exactly as the game reads it
    from roundtrip import parse
    try:
        back = parse(to_hexcells(lev, 'check', 'check'))
    except ValueError:
        return None
    if not run_solver(back, g['prof'], probe=False)['solved']:
        return None
    st['braces'] = (sum(1 for v in lev['cells'].values() if v['clue'] and v['clue'][0] in 'cn') +
                    sum(1 for col in lev['cols'] if col['clue'][0] in 'cn'))
    st['shape'] = g['shape']
    st['flowers'] = sum(c.flower.values())
    st['zeros'] = len(zero_chains(lev['cells']))
    fl = g['solve'].get('flow') or flow_stats(play(lev)[0])
    st.update(chain=fl['chain'], linked=round(fl['linked'], 2), fresh=round(fl['fresh'], 2))
    return dict(seed=seed, score=g['score'], level=lev, stats=st, steps=g['solve']['steps'], prof=g['prof'])


# ---------- output ----------

def to_hexcells(lev, title, author, info1='', info2=''):
    cells = lev['cells']
    pts = list(cells) + [(c['x'], c['y']) for c in lev['cols']]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    if max(xs) - min(xs) > 32 or max(ys) - min(ys) > 32:
        raise ValueError('Level is too large for the 33x33 Hexcells board')
    dx = 16 - (min(xs) + max(xs)) // 2
    dy = 16 - (min(ys) + max(ys)) // 2
    if (dx + dy) % 2:
        dy += 1 if max(ys) + dy + 1 <= 32 else -1
    grid = [['..' for _ in range(33)] for _ in range(33)]
    for (x, y), v in cells.items():
        k = 'x' if v['blue'] else 'o'
        if v['revealed']:
            k = k.upper()
        cl = v['clue']
        grid[y + dy][x + dx] = k + ('.' if not cl else cl[0])
    names = {(0, 1): '|', (1, 1): '\\', (-1, 1): '/'}
    for c in lev['cols']:
        if grid[c['y'] + dy][c['x'] + dx] != '..':
            raise ValueError('Two items share board square %r' % ((c['x'], c['y']),))
        grid[c['y'] + dy][c['x'] + dx] = names[tuple(c['step'])] + c['clue'][0]
    lines = ['Hexcells level v1', title, author, info1, info2] + [''.join(r) for r in grid]
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--preset', default='Medium', type=str.capitalize, choices=list(PRESETS))
    ap.add_argument('--seeds', type=int, nargs='+', default=[1])
    ap.add_argument('--out', default='levels')
    ap.add_argument('--shape', default='Surprise me', help='one of: ' + ', '.join(shapegen.FAMILIES))
    ap.add_argument('--sym', default='any', choices=['any'] + shapegen.SYMMETRIES)
    ap.add_argument('--holes', type=float, default=0.0)
    ap.add_argument('--text', default='HEX')
    a = ap.parse_args()
    import os
    os.makedirs(a.out, exist_ok=True)
    prof = dict(PRESETS[a.preset], shape=a.shape.capitalize() if a.shape.lower() != 'surprise me' else 'Surprise me',
                sym=a.sym, holes=a.holes, text=a.text)
    for sd in a.seeds:
        res = job((sd, prof))
        if not res:
            print(sd, 'failed'); continue
        name = f'{a.preset} {sd}'
        fn = os.path.join(a.out, name.replace(' ', '_').lower() + '.hexcells')
        with open(fn, 'w', newline='\r\n') as f:
            f.write(to_hexcells(res['level'], name, 'Hexcells Generator') + '\n')
        print(fn, res['stats'], flush=True)


if __name__ == '__main__':
    main()
