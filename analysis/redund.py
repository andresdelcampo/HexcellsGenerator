import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
"""How many clues in a level are removable (level still solvable without them)?
And are the {}/-n- markers essential?"""
import sys, copy
from common_io import official
from solver import Level, solve
from baseline import make
import random


def ok(lev):
    try:
        return solve(Level(lev))['solved']
    except RuntimeError:
        return False


def analyse(lev):
    clues = [p for p, v in lev['cells'].items() if v['clue'] and not v['revealed']]
    rem = 0
    for p in clues:
        l2 = copy.deepcopy(lev); l2['cells'][p]['clue'] = None
        rem += ok(l2)
    colrem = 0
    for k in range(len(lev['cols'])):
        l2 = copy.deepcopy(lev); del l2['cols'][k]
        colrem += ok(l2)
    typed = [p for p, v in lev['cells'].items() if v['clue'] and v['clue'][0] in 'cn']
    typed_ess = 0
    for p in typed:
        l2 = copy.deepcopy(lev); l2['cells'][p]['clue'] = ('+', lev['cells'][p]['clue'][1])
        typed_ess += not ok(l2)
    return dict(clues=len(clues), removable=rem, cols=len(lev['cols']), cols_removable=colrem,
                typed=len(typed), typed_essential=typed_ess)


if __name__ == '__main__':
    import os
    offs = official(os.environ.get('HXF','levels.json'))
    rng = random.Random(7)
    for i in [int(a) for a in sys.argv[1:]]:
        a = analyse(offs[i])
        print(i, 'N', len(offs[i]['cells']), a, flush=True)
