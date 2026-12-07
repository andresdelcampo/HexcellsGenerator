import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""Naive random generator on the same shapes as the official levels, for comparison."""
import random, sys, json, time
from collections import Counter
from common_io import official
from solver import Level, solve, NB, FL, grouped, col_members


def clue_for(cells, p, blue):
    x, y = p
    if blue:
        mem = [(x + dx, y + dy) for dx, dy in FL if (x + dx, y + dy) in cells]
        return ('+', sum(cells[m]['blue'] for m in mem))
    mem = [(x + dx, y + dy) for dx, dy in NB if (x + dx, y + dy) in cells]
    bl = [m for m in mem if cells[m]['blue']]
    return ('+', len(bl)), ('c' if grouped(bl) else 'n', len(bl))


def make(off, rng):
    shape = list(off['cells'])
    dens = sum(v['blue'] for v in off['cells'].values()) / len(shape)
    cells = {p: dict(blue=rng.random() < dens, revealed=False, clue=None) for p in shape}
    for p, v in cells.items():
        if v['blue']:
            v['clue'] = None
        else:
            plain, typed = clue_for(cells, p, False)
            v['clue'] = typed if (typed[1] >= 2 and rng.random() < 0.25) else plain
    cols = []
    for c in off['cols']:
        mem = col_members(cells, c['x'], c['y'], c['step'])
        n = sum(cells[m]['blue'] for m in mem)
        cols.append(dict(x=c['x'], y=c['y'], step=c['step'], clue=('+', n)))
    # reveal the same number of starting cells as the official level, random blacks
    k = max(1, sum(v['revealed'] for v in off['cells'].values()))
    blacks = [p for p, v in cells.items() if not v['blue']]
    for p in rng.sample(blacks, min(k, len(blacks))):
        cells[p]['revealed'] = True
    lev = dict(cells=cells, cols=cols)
    # naive fix-up: while stuck, reveal a random hidden black cell (what simple generators do)
    added = 0
    while True:
        r = solve(Level(lev))
        if r['solved']:
            return lev, r, added
        hidden = [p for p, v in cells.items() if not v['revealed'] and not v['blue']]
        cells[rng.choice(hidden)]['revealed'] = True
        added += 1


if __name__ == '__main__':
    rng = random.Random(1)
    offs = official()
    out = []
    for i in [int(a) for a in sys.argv[1:]]:
        t = time.time()
        lev, r, added = make(offs[i], rng)
        c = Counter(l for l, n in r['steps'])
        print(i, 'N', r['N'], 'steps', len(r['steps']), dict(sorted(c.items())), 'extra reveals', added, '%.1fs' % (time.time() - t), flush=True)
