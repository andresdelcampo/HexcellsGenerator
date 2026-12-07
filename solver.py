"""Logic-only Hexcells solver that plays like a human and grades each step.

Level model (dict):
  cells: {(x,y): {'blue':bool, 'revealed':bool, 'clue': None | ('+'|'c'|'n', int)}}
     black cell clue -> 6-neighbour count; blue cell clue -> radius-2 'flower' count ('+' only)
  cols:  [{'x','y','dir':'|' or '\\' or '/', 'clue':('+'|'c'|'n', int)}]
Coordinates follow SixCells: neighbours (0,+-2), (+-1,+-1).
"""
import itertools

NB = [(0, -2), (1, -1), (1, 1), (0, 2), (-1, 1), (-1, -1)]
FL = [(0, -2), (0, -4), (1, -3), (1, -1), (2, -2), (2, 0), (1, 1), (2, 2), (1, 3),
      (0, 2), (0, 4), (-1, 3), (-1, 1), (-2, 2), (-2, 0), (-1, -1), (-2, -2), (-1, -3)]
DIRS = {'|': (0, 1), '\\': (1, 1), '/': (-1, 1)}


def grouped(coords):
    coords = set(coords)
    if len(coords) <= 1:
        return True
    start = next(iter(coords)); seen = {start}; st = [start]
    while st:
        x, y = st.pop()
        for dx, dy in NB:
            n = (x + dx, y + dy)
            if n in coords and n not in seen:
                seen.add(n); st.append(n)
    return len(seen) == len(coords)


def col_members(cells, x, y, step):
    dx, dy = DIRS[step] if isinstance(step, str) else step
    out = []
    for _ in range(80):
        x += dx; y += dy
        if (x, y) in cells:
            out.append((x, y))
    return out


class Con:
    __slots__ = ('cells', 'count', 'typ', 'kind', 'src')

    def __init__(self, cells, count, typ, kind, src):
        self.cells = tuple(cells); self.count = count; self.typ = typ; self.kind = kind; self.src = src

    def ok_full(self, val, coords):
        """val: dict idx->0/1 covering all cells."""
        blues = [c for c in self.cells if val[c]]
        if len(blues) != self.count:
            return False
        if self.typ == '+' or self.count <= 1:
            return True if self.typ != 'n' else False
        if self.kind == 'col':
            seq = [val[c] for c in self.cells]
            runs = sum(1 for k, _ in itertools.groupby(seq) if k)
            return (runs == 1) == (self.typ == 'c')
        g = grouped([coords[c] for c in blues])
        return g == (self.typ == 'c')


class Level:
    def __init__(self, lev):
        self.coords = sorted(lev['cells'])
        self.idx = {c: i for i, c in enumerate(self.coords)}
        self.blue = [lev['cells'][c]['blue'] for c in self.coords]
        self.revealed0 = [lev['cells'][c]['revealed'] for c in self.coords]
        self.clue = [lev['cells'][c]['clue'] for c in self.coords]
        self.cols = []
        for col in lev.get('cols', []):
            mem = [self.idx[m] for m in col_members(lev['cells'], col['x'], col['y'], col.get('step') or col['dir'])]
            self.cols.append(Con(mem, col['clue'][1], col['clue'][0], 'col', ('col', col['x'], col['y'])))

    def cell_con(self, i):
        cl = self.clue[i]
        if not cl:
            return None
        x, y = self.coords[i]
        deltas = FL if self.blue[i] else NB
        mem = [self.idx[(x + dx, y + dy)] for dx, dy in deltas if (x + dx, y + dy) in self.idx]
        return Con(mem, cl[1], cl[0], 'flower' if self.blue[i] else 'ring', ('cell', i))


class _Budget(Exception):
    pass


ENUM_BUDGET = 5000  # search nodes per local deduction; beyond this a person would not find it either


_CACHE = {}


def clear_cache():
    """Free memory; results stay valid across boards (the key includes positions)."""
    _CACHE.clear()


def enum_forced(cons, known, coords, limit_vars=24, budget=ENUM_BUDGET):
    """Return {var: value} forced by the given constraints (local reasoning only).
    Gives up (returns {}) past `budget` search nodes, so grading stays conservative.
    Results are cached: the answer depends only on the clues and the known cells they touch."""
    cells = sorted({c for con in cons for c in con.cells})
    key = (tuple((tuple(con.cells), con.count, con.typ) for con in cons),
           tuple((c, known[c]) for c in cells if c in known), limit_vars, budget,
           tuple(coords[c] for c in cells))  # positions too: indices differ between boards
    hit = _CACHE.get(key)
    if hit is not None:
        return dict(hit)
    if len(_CACHE) > 300000:
        _CACHE.clear()
    res = _enum_forced(cons, known, coords, limit_vars, budget)
    _CACHE[key] = res
    return dict(res)


def _enum_forced(cons, known, coords, limit_vars, budget):
    vars_ = sorted({c for con in cons for c in con.cells if c not in known})
    if not vars_ or len(vars_) > limit_vars:
        return {}
    pos = {v: k for k, v in enumerate(vars_)}
    # precompute per constraint: known blue count, unknown list
    info = []
    for con in cons:
        kb = sum(known[c] for c in con.cells if c in known)
        unk = [pos[c] for c in con.cells if c not in known]
        info.append((con, kb, unk, max(unk) if unk else -1))
    seen = [0] * len(vars_)  # bitmask 1=saw black,2=saw blue
    assign = [0] * len(vars_)
    n = len(vars_)
    # constraints by last var for full checks
    by_last = {}
    for k, (con, kb, unk, last) in enumerate(info):
        by_last.setdefault(last, []).append(k)
    touching = [[] for _ in range(n)]
    for k, (con, kb, unk, last) in enumerate(info):
        for u in unk:
            touching[u].append(k)
    ub = [0] * len(info); ua = [len(u) for (_, _, u, _) in info]
    for k, (con, kb, unk, last) in enumerate(info):
        if kb > con.count or kb + len(unk) < con.count:
            return {}  # inconsistent (shouldn't happen)

    def full_ok(k):
        con = info[k][0]
        if con.typ == '+':
            return True
        val = {c: known[c] for c in con.cells if c in known}
        for c in con.cells:
            if c not in known:
                val[c] = assign[pos[c]]
        return con.ok_full(val, coords)

    found_any = [False]
    nodes = [0]

    def rec(i):
        nodes[0] += 1
        if nodes[0] > budget:
            raise _Budget
        if i == n:
            found_any[0] = True
            for j in range(n):
                seen[j] |= 2 if assign[j] else 1
            return all(s == 3 for s in seen)
        for v in (0, 1):
            assign[i] = v
            okk = True
            for k in touching[i]:
                ua[k] -= 1; ub[k] += v
            for k in touching[i]:
                con, kb, unk, last = info[k]
                b = kb + ub[k]
                if b > con.count or b + ua[k] < con.count:
                    okk = False; break
                if ua[k] == 0 and not full_ok(k):
                    okk = False; break
            if okk and rec(i + 1):
                for k in touching[i]:
                    ua[k] += 1; ub[k] -= v
                return True
            for k in touching[i]:
                ua[k] += 1; ub[k] -= v
        return False

    try:
        rec(0)
    except _Budget:
        return {}
    if not found_any[0]:
        return {}
    return {vars_[j]: (1 if seen[j] == 2 else 0) for j in range(n) if seen[j] in (1, 2)}


def solve(levobj, max_k=3, use_global=True, trace=False, probe3=False):
    """Play the level. Returns dict with steps list [(level, n_cells)] and solved flag."""
    L = levobj
    N = len(L.coords)
    known = {i: int(L.blue[i]) for i in range(N) if L.revealed0[i]}
    total_blue = sum(L.blue)
    steps = []
    shortcuts = 0
    while len(known) < N:
        active = [c for c in L.cols if any(m not in known for m in c.cells)]
        for i in list(known):
            con = L.cell_con(i)
            if con and any(m not in known for m in con.cells):
                active.append(con)
        forced = {}
        level = None
        # k=1
        for con in active:
            f = enum_forced([con], known, L.coords)
            forced.update(f)
        if forced:
            level = 1
        if not forced and max_k >= 2:
            # pairs sharing unknown cells
            unk_sets = [set(m for m in c.cells if m not in known) for c in active]
            for a, b in itertools.combinations(range(len(active)), 2):
                if unk_sets[a] & unk_sets[b]:
                    forced.update(enum_forced([active[a], active[b]], known, L.coords))
            if forced:
                level = 2
            if not forced and max_k >= 3:
                forced.update(triple_forced(active, known, L.coords, unk_sets))
                if forced:
                    level = 3
            elif forced and probe3:
                extra = triple_forced(active, known, L.coords, unk_sets)
                if any(i not in forced for i in extra):
                    shortcuts += 1
        if forced and level == 1 and probe3:
            unk_sets = [set(m for m in c.cells if m not in known) for c in active]
            easy = dict(forced)
            for a, b in itertools.combinations(range(len(active)), 2):
                if unk_sets[a] & unk_sets[b]:
                    easy.update(enum_forced([active[a], active[b]], known, L.coords))
            extra = triple_forced(active, known, L.coords, unk_sets)
            if any(i not in easy for i in extra):
                shortcuts += 1
        if not forced:
            # trivial remaining-blue counter: all remaining hidden cells share one colour
            unknown = [i for i in range(N) if i not in known]
            rem = total_blue - sum(known.values())
            if rem == 0 or rem == len(unknown):
                forced = {i: (1 if rem else 0) for i in unknown}
                level = 1
        if not forced and use_global:
            forced = global_forced(L, known, active, total_blue)
            if forced:
                level = 4
        if not forced:
            return dict(solved=False, steps=steps, known=len(known), N=N)
        for i, v in forced.items():
            assert v == int(L.blue[i]), ('solver contradiction', i)
            known[i] = v
        steps.append((level, len(forced)))
        if trace:
            print('step', len(steps), 'level', level, 'revealed', len(forced))
    return dict(solved=True, steps=steps, N=N, shortcuts=shortcuts)


def triple_forced(active, known, coords, unk_sets):
    forced = {}
    adj = {a: set() for a in range(len(active))}
    for a, b in itertools.combinations(range(len(active)), 2):
        if unk_sets[a] & unk_sets[b]:
            adj[a].add(b); adj[b].add(a)
    done = set()
    for a in range(len(active)):
        for b in adj[a]:
            for c in (adj[a] | adj[b]):
                t = tuple(sorted((a, b, c)))
                if len(set(t)) < 3 or t in done:
                    continue
                done.add(t)
                forced.update(enum_forced([active[x] for x in t], known, coords, limit_vars=16))
    return forced


def global_forced(L, known, active, total_blue):
    """Full reasoning: all visible constraints + remaining-blue counter."""
    N = len(L.coords)
    unknown = [i for i in range(N) if i not in known]
    cons = list(active)
    rem = total_blue - sum(known.values())
    cons.append(Con(unknown, rem, '+', 'total', ('total',)))
    forced = {}
    # probe each unknown cell: is the opposite value satisfiable?
    sol = sat_search(cons, known, L.coords, {})
    if sol is None:
        return {}
    both = set()
    for v in unknown:
        if v in both:
            continue
        alt = 1 - sol[v]
        s2 = sat_search(cons, known, L.coords, {v: alt})
        if s2 is None:
            forced[v] = sol[v]
        else:
            both.update(u for u in unknown if s2.get(u, sol.get(u)) != sol.get(u))
    return forced


def sat_search(cons, known, coords, extra, node_limit=2000000):
    """DPLL with count propagation. Returns full assignment dict for unknowns or None."""
    vars_ = sorted({c for con in cons for c in con.cells if c not in known})
    a = dict(extra)
    var_cons = {v: [] for v in vars_}
    for k, con in enumerate(cons):
        for c in con.cells:
            if c in var_cons:
                var_cons[c].append(k)
    nodes = [0]

    def propagate(a, trail):
        changed = True
        while changed:
            changed = False
            for con in cons:
                b = 0; un = []
                for c in con.cells:
                    if c in known:
                        b += known[c]
                    elif c in a:
                        b += a[c]
                    else:
                        un.append(c)
                if b > con.count or b + len(un) < con.count:
                    return False
                if un:
                    if b == con.count:
                        for c in un:
                            a[c] = 0; trail.append(c)
                        changed = True
                    elif b + len(un) == con.count:
                        for c in un:
                            a[c] = 1; trail.append(c)
                        changed = True
                elif con.typ != '+':
                    val = {c: (known[c] if c in known else a[c]) for c in con.cells}
                    if not con.ok_full(val, coords):
                        return False
        return True

    def rec(a):
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise RuntimeError('node limit')
        trail = []
        if not propagate(a, trail):
            for c in trail:
                del a[c]
            return None
        free = [v for v in vars_ if v not in a]
        if not free:
            return dict(a)
        # pick var in most constraints
        v = max(free, key=lambda x: len(var_cons[x]))
        for val in (1, 0):
            a[v] = val
            r = rec(a)
            del a[v]
            if r is not None:
                for c in trail:
                    del a[c]
                return r
        for c in trail:
            del a[c]
        return None

    return rec(a)


def play(lev):
    """Play one deduction at a time like a person: numbers just uncovered first, then the
    newest ones. Returns (moves, solved); each move is dict(kind, k, cells) where kind is
    'own' (the new number alone), 'linked' (new number + one nearby clue) or 'other'."""
    L = lev if isinstance(lev, Level) else Level(lev)
    N = len(L.coords)
    known = {i: int(L.blue[i]) for i in range(N) if L.revealed0[i]}
    when = {i: 0 for i in known}           # move number at which each cell was uncovered
    prev = set(known)
    total_blue = sum(L.blue)
    moves = []
    t = 0
    while len(known) < N:
        t += 1
        active = [c for c in L.cols if any(m not in known for m in c.cells)]
        for i in list(known):
            con = L.cell_con(i)
            if con and any(m not in known for m in con.cells):
                active.append(con)
        unk = [set(m for m in c.cells if m not in known) for c in active]
        src = [c.src[1] if c.src[0] == 'cell' else None for c in active]
        fresh = [k for k in range(len(active)) if src[k] in prev]
        # newest numbers first; column hints count as oldest
        order = sorted(range(len(active)), key=lambda k: -when.get(src[k], -1) if src[k] is not None else 1)
        move = None
        for k in fresh:                                           # own
            f = enum_forced([active[k]], known, L.coords)
            if f:
                move = ('own', 1, f); break
        if not move:                                              # linked
            for k in fresh:
                for j in order:
                    if j != k and unk[k] & unk[j]:
                        f = enum_forced([active[k], active[j]], known, L.coords)
                        if f:
                            move = ('linked', 2, f); break
                if move:
                    break
        if not move:                                              # elsewhere, one clue
            for k in order:
                f = enum_forced([active[k]], known, L.coords)
                if f:
                    move = ('other', 1, f); break
        if not move:                                              # elsewhere, two clues
            for a, b in itertools.combinations(order, 2):
                if unk[a] & unk[b]:
                    f = enum_forced([active[a], active[b]], known, L.coords)
                    if f:
                        move = ('other', 2, f); break
        if not move:
            f = triple_forced(active, known, L.coords, unk)
            if f:
                move = ('other', 3, f)
        if not move:
            unknown = [i for i in range(N) if i not in known]
            rem = total_blue - sum(known.values())
            if rem in (0, len(unknown)):
                move = ('other', 1, {i: int(rem > 0) for i in unknown})
        if not move:
            f = global_forced(L, known, active, total_blue)
            if not f:
                break
            move = ('other', 4, f)
        kind, k, f = move
        for i, v in f.items():
            known[i] = v; when[i] = t
        prev = set(f)
        moves.append(dict(kind=kind, k=k, cells=len(f)))
    return moves, len(known) == N


def flow_stats(moves):
    """Longest chain (run of moves each using the number the previous move uncovered),
    and the shares of chain moves that use the new number alone / with a nearby clue."""
    longest = run = own = linked = 0
    for mv in moves:
        if mv['kind'] == 'other':
            run = 0
        else:
            run += 1; longest = max(longest, run)
            own += mv['kind'] == 'own'; linked += mv['kind'] == 'linked'
    m = max(1, len(moves))
    return dict(chain=longest, own=own / m, linked=linked / m, fresh=(own + linked) / m)
