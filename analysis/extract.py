from scene import load
import json, re
import os
GAME=os.environ.get("HXGAME","Hexcells Infinite")
# Folder that holds your Steam games; set HXSTEAM if your library is elsewhere
STEAM=os.environ.get("HXSTEAM","C:/Program Files (x86)/Steam/steamapps/common")
D=f"{STEAM}/{GAME}/{GAME}_Data/level"
NLEV=int(os.environ.get("HXN","36"))
OUT=os.environ.get("HXOUT","levels.json")
NB=[(0,-2),(1,-1),(1,1),(0,2),(-1,1),(-1,-1)]
FL=[(0,-2),(0,-4),(1,-3),(1,-1),(2,-2),(2,0),(1,1),(2,2),(1,3),(0,2),(0,4),(-1,3),(-1,1),(-2,2),(-2,0),(-1,-1),(-2,-2),(-1,-3)]
def grouped(cells):
    cells=set(cells)
    if not cells: return True
    st=[next(iter(cells))]; seen={st[0]}
    while st:
        x,y=st.pop()
        for dx,dy in NB:
            n=(x+dx,y+dy)
            if n in cells and n not in seen: seen.add(n); st.append(n)
    return len(seen)==len(cells)
def extract(i):
    d,go,tr,tm,mb=load(D+str(i))
    go2tr={t['go']:pid for pid,t in tr.items()}
    def wpos(tid):
        x=y=0
        while tid and tid in tr:
            p=tr[tid]['pos']; x+=p[0]; y+=p[1]; tid=tr[tid]['fa']
        return x,y
    def g(xy): return (round(xy[0]/0.88), round(-xy[1]*2))
    def kids_text(tid):
        out=[]
        for c in tr[tid]['ch']:
            if c in tr:
                gg=go[tr[c]['go']]
                for comp in gg['comps']:
                    if comp in tm: out.append((gg['name'],tm[comp]['text'],gg['active']))
        return out
    cells={}; cols=[]; covers=set(); inactive=0
    for gid,o in go.items():
        if gid not in go2tr: continue
        tid=go2tr[gid]; n=o['name']
        if n.startswith('Orange Hex'): covers.add(g(wpos(tid))); continue
        if n in ('Black Hex','Blue Hex','Blue Hex (Flower)') or n.startswith('Column Number'):
            fa=tr[tid]['fa']
            if fa not in tr or go[tr[fa]['go']]['name'] not in ('Hex Grid','Columns Parent'): continue
            if not o['active']: inactive+=1; continue
            p=g(wpos(tid)); kt=kids_text(tid)
            if n.startswith('Column'):
                own=[tm[c]['text'] for c in o['comps'] if c in tm]
                import math
                q=tr[tid]['rot']; ang=round(math.degrees(2*math.atan2(q[2],q[3])))%360
                cols.append(dict(pos=p,kind=n,text=own[0] if own else None,raw=wpos(tid),ang=ang))
            else:
                cells[p]=dict(blue=n!='Black Hex',flower=n=='Blue Hex (Flower)',text=[k for k in kt])
    return cells,cols,covers,inactive
def norm(t):
    if t is None: return None
    t=t.strip()
    m=re.fullmatch(r'\{(\d+)\}',t)
    if m: return ('c',int(m[1]))
    m=re.fullmatch(r'-(\d+)-',t)
    if m: return ('n',int(m[1]))
    if t.isdigit(): return ('+',int(t))
    return ('?',t)
if __name__=='__main__':
    import sys
    allv={}
    for i in range(1,NLEV+1):
        cells,cols,covers,inact=extract(i)
        bad=[]; lev={'cells':[],'cols':[]}
        for p,c in cells.items():
            clue=None
            act=[t for t in c['text'] if t[2]]
            if act: clue=norm(act[0][1])
            if clue and clue[0]!='?':
                mem=[(p[0]+dx,p[1]+dy) for dx,dy in (FL if c['blue'] else NB)]
                blues=[m for m in mem if m in cells and cells[m]['blue']]
                ok=len(blues)==clue[1]
                if clue[0]=='c': ok&=grouped(blues)
                if clue[0]=='n': ok&=not grouped(blues)
                if not ok: bad.append((p,c['blue'],clue,len(blues)))
            lev['cells'].append(dict(x=p[0],y=p[1],blue=c['blue'],revealed=p not in covers,clue=clue,rawtext=[t[1] for t in c['text']]))
        STEP={0:(0,1),60:(1,1),300:(-1,1),120:(1,-1),240:(-1,-1)}
        for col in cols:
            clue=norm(col['text']); st=STEP.get(col['ang'])
            ok=False
            if st and clue and clue[0]!='?':
                x,y=col['pos']; mem=[]
                for _ in range(80):
                    x+=st[0];y+=st[1]
                    if (x,y) in cells: mem.append(cells[(x,y)]['blue'])
                runs=sum(1 for k in __import__('itertools').groupby(mem) if k[0])
                ok=bool(mem) and sum(mem)==clue[1] and (clue[0]=='+' or clue[1]<=1 or (runs==1)==(clue[0]=='c'))
            lev['cols'].append(dict(x=col['pos'][0],y=col['pos'][1],kind=col['kind'],clue=clue,step=st,raw=col['raw']))
            if not ok: bad.append(('col',col['pos'],col['kind'],col['ang'],clue))
        allv[i]=lev
        nb=sum(c['blue'] for c in lev['cells'])
        print(i,'cells',len(cells),'blue',nb,'cols',len(cols),'inactive',inact,'BAD',len(bad),bad[:3])
    json.dump(allv,open(OUT,'w'))
