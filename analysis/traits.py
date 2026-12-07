import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common_io import official
from solver import NB
import json
def sym(cells, blues):
    xs=[x for x,y in cells]; ys=[y for x,y in cells]
    res={}
    for name in ('mirrorLR','mirrorTB','rot180'):
        best=(0,0)
        for cx in range(min(xs)+max(xs)-1, min(xs)+max(xs)+2):
            for cy in range(min(ys)+max(ys)-2, min(ys)+max(ys)+3):
                f={'mirrorLR':lambda p:(cx-p[0],p[1]),'mirrorTB':lambda p:(p[0],cy-p[1]),'rot180':lambda p:(cx-p[0],cy-p[1])}[name]
                s1=sum(f(p) in cells for p in cells)/len(cells)
                s2=sum(f(p) in blues for p in blues)/max(1,len(blues))
                best=max(best,(s1,s2))
        res[name]=best
    return res
def holes(cells):
    xs=[x for x,y in cells]; ys=[y for x,y in cells]
    box={(x,y) for x in range(min(xs)-1,max(xs)+2) for y in range(min(ys)-2,max(ys)+3) if (x+y)%2==(xs[0]+ys[0])%2}
    out={p for p in box if p not in cells}
    # flood from corner over non-cells
    start=min(out); seen={start}; st=[start]
    while st:
        x,y=st.pop()
        for dx,dy in NB:
            n=(x+dx,y+dy)
            if n in out and n not in seen: seen.add(n); st.append(n)
    return len(out-seen)
rows=[]
import sys
FN=sys.argv[1] if len(sys.argv)>1 else 'levels.json'
for i,lev in sorted(official(FN).items()):
    c=lev['cells']; N=len(c)
    blues={p for p,v in c.items() if v['blue']}
    blacks=[v for v in c.values() if not v['blue']]
    rev=sum(v['revealed'] for v in c.values())
    bclue=[v['clue'] for v in blacks if v['clue']]
    fl=sum(1 for v in c.values() if v['blue'] and v['clue'])
    s=sym(set(c),blues)
    r=dict(lvl=i,N=N,blue=round(len(blues)/N,2),rev0=rev,
      black_noclue=round(1-len(bclue)/max(1,len(blacks)),2),
      bc={'+':sum(1 for x in bclue if x[0]=='+'),'c':sum(1 for x in bclue if x[0]=='c'),'n':sum(1 for x in bclue if x[0]=='n')},
      flower=fl, cols=len(lev['cols']), colcn=sum(1 for x in lev['cols'] if x['clue'][0]!='+'),
      holes=holes(set(c)),
      sym={k:'%.2f/%.2f'%v for k,v in s.items()})
    rows.append(r); print(r)
json.dump(rows,open('traits_'+FN,'w'))
