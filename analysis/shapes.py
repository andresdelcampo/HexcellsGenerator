"""Shape statistics of official levels (silhouette only)."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from solver import NB
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')

def load(fn):
    raw = json.load(open(os.path.join(D, fn)))
    return {int(k): {(c['x'], c['y']) for c in v['cells']} for k, v in raw.items()}

def to_cube(p):
    x, y = p; q = x; r = (y - x) // 2; return q, r, -q - r
def from_cube(c):
    q, r, s = c; return (q, 2 * r + q)
def rot60(c):
    q, r, s = c; return (-r, -s, -q)

def components(cells):
    cells = set(cells); comps = 0
    while cells:
        st = [cells.pop()]; comps += 1
        while st:
            x, y = st.pop()
            for dx, dy in NB:
                n = (x + dx, y + dy)
                if n in cells: cells.remove(n); st.append(n)
    return comps

def holes(cells):
    xs = [x for x, y in cells]; ys = [y for x, y in cells]
    par = (xs[0] + ys[0]) % 2
    box = {(x, y) for x in range(min(xs) - 1, max(xs) + 2) for y in range(min(ys) - 2, max(ys) + 3) if (x + y) % 2 == par}
    out = box - cells
    start = min(out); seen = {start}; st = [start]
    while st:
        x, y = st.pop()
        for dx, dy in NB:
            n = (x + dx, y + dy)
            if n in out and n not in seen: seen.add(n); st.append(n)
    rest = out - seen
    return components(rest) if rest else 0, len(rest)

def best_match(cells, f):
    """max over translations of fraction of cells mapped onto cells by transform f (cube space)."""
    cc = [to_cube(p) for p in cells]; S = set(cc); best = 0
    img = [f(c) for c in cc]
    # align by trying all offsets that map some image cell to cell 0
    for t in {(a[0] - img[0][0] + 0, a[1] - img[0][1], a[2] - img[0][2]) for a in cc}:
        m = sum((i[0] + t[0], i[1] + t[1], i[2] + t[2]) in S for i in img)
        best = max(best, m / len(cc))
    return best

def mirror(c):  # left-right mirror in our x/y: x -> -x
    x, y = from_cube(c); return to_cube((-x, y))
def flipv(c):
    x, y = from_cube(c); return to_cube((x, -y))

def traits(cells):
    n = len(cells)
    deg = [sum((x + dx, y + dy) in cells for dx, dy in NB) for x, y in cells]
    perim = sum(6 - d for d in deg)
    hc, hcells = holes(cells)
    xs = [x for x, y in cells]; ys = [y for x, y in cells]
    sym = dict(LR=best_match(cells, mirror), TB=best_match(cells, flipv),
               R180=best_match(cells, lambda c: rot60(rot60(rot60(c)))),
               R120=best_match(cells, lambda c: rot60(rot60(c))), R60=best_match(cells, rot60))
    return dict(n=n, comps=components(cells), holes=hc, hole_cells=hcells,
                perim_per_cell=round(perim / n, 2), thin=round(sum(d <= 2 for d in deg) / n, 2),
                interior=round(sum(d == 6 for d in deg) / n, 2),
                w=max(xs) - min(xs) + 1, h=(max(ys) - min(ys)) // 2 + 1,
                fill=round(n / ((max(xs) - min(xs) + 1) * ((max(ys) - min(ys)) // 2 + 1)), 2),
                sym={k: round(v, 2) for k, v in sym.items()})

if __name__ == '__main__':
    from collections import Counter
    allt = {}
    for fn, g in (('levels_h1.json', 'H1'), ('levels_hp.json', 'HP'), ('levels_hi.json', 'HI')):
        for i, cells in sorted(load(fn).items()):
            t = traits(cells); allt['%s-%02d' % (g, i)] = t
            print(g, i, t)
    json.dump(allt, open(os.path.join(D, 'shape_traits.json'), 'w'))
