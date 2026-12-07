"""How levels 'flow': play one deduction at a time like a person and measure chains.

A move uncovers the cells forced by one deduction. A move is *fresh* when it uses a
number that the previous move just uncovered; a *chain* is a run of fresh moves, each
feeding the next. Fresh moves are split into:
  own    - the new number alone (a 1-clue step)
  linked - the new number plus one nearby clue (a 2-clue step)
The player always tries fresh numbers first, then the most recently uncovered ones.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from solver import play  # moved to solver.py so the generator can score flow


def summary(moves):
    m = len(moves)
    if not m:
        return None
    fresh = [x['kind'] in ('own', 'linked') for x in moves]
    chains, run = [], 0
    for f in fresh:
        if f:
            run += 1
        else:
            if run:
                chains.append(run)
            run = 0
    if run:
        chains.append(run)
    own = sum(1 for x in moves if x['kind'] == 'own')
    linked = sum(1 for x in moves if x['kind'] == 'linked')
    cells = sum(x['cells'] for x in moves)
    in_chain = sum(x['cells'] for x in moves if x['kind'] != 'other')
    return dict(moves=m, fresh=(own + linked) / m, own=own / m, linked=linked / m,
                chain_mean=sum(chains) / len(chains) if chains else 0,
                chain_max=max(chains) if chains else 0,
                cells_in_chains=in_chain / cells, cells_per_move=cells / m)


def report(levels, tag):
    rows = []
    for lev in levels:
        mv, ok = play(lev)
        s = summary(mv)
        if s:
            rows.append(s)
    def mean(k): return sum(r[k] for r in rows) / len(rows)
    def rng(k):
        v = sorted(r[k] for r in rows); return '%.2f-%.2f' % (v[len(v) // 10], v[-1 - len(v) // 10])
    print('%-10s n=%2d | fresh moves %2.0f%% (own %2.0f%%, linked %2.0f%%) | chain mean %.1f, longest %.1f avg | '
          'cells uncovered in chains %2.0f%% | cells/move %.1f | fresh range %s' % (
              tag, len(rows), 100 * mean('fresh'), 100 * mean('own'), 100 * mean('linked'), mean('chain_mean'),
              mean('chain_max'), 100 * mean('cells_in_chains'), mean('cells_per_move'), rng('fresh')))
    return rows


if __name__ == '__main__':
    from common_io import official
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
    for fn, tag in [('levels_h1.json', 'Hexcells'), ('levels_hp.json', 'Plus'), ('levels_hi.json', 'Infinite')]:
        L = official(os.path.join(base, fn))
        report([l for l in L.values() if len(l['cells']) <= 150], tag)
