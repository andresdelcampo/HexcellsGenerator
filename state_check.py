"""Rebuild a mid-game board from a list of uncovered cells and list the forced moves."""
import sys, itertools
from roundtrip import parse
from solver import Level, enum_forced, triple_forced

def analyse(path, seen):
    lev = parse(open(path).read())
    c = lev['cells']; mx = min(x for x, y in c); my = min(y for x, y in c)
    shape = {}
    for x, y in c: shape.setdefault(x - mx, set()).add(y - my)
    L = Level(lev); known = {}
    for x, ys in seen.items():
        for y in ys:
            i = L.idx[(x + mx, y + my)]; known[i] = int(L.blue[i])
    name = lambda i: 'col%d/y%d' % (L.coords[i][0] - mx, L.coords[i][1] - my)
    active = [cc for cc in L.cols if any(m not in known for m in cc.cells)]
    for i in list(known):
        con = L.cell_con(i)
        if con and any(m not in known for m in con.cells): active.append(con)
    desc = lambda con: (('col@%d,%d' % (con.src[1] - mx, con.src[2] - my)) if con.kind == 'col' else con.kind + ' ' + name(con.src[1])) + ' %s%d' % (con.typ, con.count)
    for k in (1, 2, 3):
        res = []
        for combo in itertools.combinations(active, k):
            f = enum_forced(list(combo), known, L.coords)
            if f: res.append(([desc(x) for x in combo], {name(i): ('blue' if v else 'black') for i, v in f.items()}))
        print('k=%d:' % k, res if res else 'nothing')
        if res: break
    return shape
