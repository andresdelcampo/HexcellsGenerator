import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys, time, json
from common_io import official
from solver import Level, solve
from collections import Counter
fn=sys.argv[1]; maxn=int(sys.argv[2]); skip={int(x) for x in sys.argv[3:]}
res={}
for i,lev in sorted(official(fn).items()):
    if i in skip or len(lev['cells'])>maxn: continue
    t=time.time()
    try: r=solve(Level(lev))
    except RuntimeError as e: print(i,'ERR',e,flush=True); continue
    c=Counter(l for l,n in r['steps'])
    res[i]=dict(N=r['N'],solved=r['solved'],steps=len(r['steps']),lv=dict(c))
    print(i,'N',r['N'],'solved',r['solved'],'steps',len(r['steps']),dict(sorted(c.items())),'%.1fs'%(time.time()-t),flush=True)
json.dump(res,open('solve_'+fn,'w'))
