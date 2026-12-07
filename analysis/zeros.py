"""Chains of adjacent black 0 cells in official levels (and generated ones)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collections import Counter
from common_io import official
from solver import NB


def zero_chains(cells):
    """cells: {(x,y): {'blue','clue',...}} -> list of components (sets) of black '+0' cells."""
    z = {p for p, v in cells.items() if not v['blue'] and v.get('clue') and v['clue'][0] == '+' and v['clue'][1] == 0}
    comps, seen = [], set()
    for p in z:
        if p in seen:
            continue
        comp, st = {p}, [p]; seen.add(p)
        while st:
            x, y = st.pop()
            for dx, dy in NB:
                q = (x + dx, y + dy)
                if q in z and q not in seen:
                    seen.add(q); comp.add(q); st.append(q)
        comps.append(comp)
    return comps


def kind(comp):
    """'line' = straight, 'string' = path with bends, 'clump' = branching / blob."""
    if len(comp) < 2:
        return 'single'
    deg = [sum((x + dx, y + dy) in comp for dx, dy in NB) for x, y in comp]
    if max(deg) > 2 or sum(d == 1 for d in deg) != 2:
        return 'clump'
    dirs = {(a[0] - b[0], a[1] - b[1]) for a in comp for b in comp if (a[0] - b[0], a[1] - b[1]) in NB}
    return 'line' if len(dirs) == 2 else 'string'


def report(levels, tag):
    per, sizes, kinds, rev = [], Counter(), Counter(), Counter()
    for lev in levels:
        cs = [c for c in zero_chains(lev['cells']) if len(c) >= 2]
        per.append(len(cs))
        for c in cs:
            sizes[len(c)] += 1; kinds[kind(c)] += 1
            rev['revealed at start' if any(lev['cells'][p]['revealed'] for p in c) else 'hidden'] += 1
    n = len(levels)
    print('%-10s levels %3d | with a 0-chain (2+): %2d%% | chains/level %.2f | sizes %s | kinds %s | %s' % (
        tag, n, round(100 * sum(1 for k in per if k) / n), sum(per) / n, dict(sorted(sizes.items())), dict(kinds), dict(rev)))


if __name__ == '__main__':
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
    for fn, tag in [('levels_h1.json', 'Hexcells'), ('levels_hp.json', 'Plus'), ('levels_hi.json', 'Infinite')]:
        L = official(os.path.join(base, fn))
        report(list(L.values()), tag)
