"""Parse .hexcells text exactly like SixCells' loader, rebuild the level, re-solve."""
import json, sys
from solver import Level, solve, NB, FL, grouped, col_members
def parse(text):
    lines=text.strip('\n').split('\n')
    assert lines[0].strip()=='Hexcells level v1'
    body=lines[5:]
    cells={}; cols=[]
    for y,line in enumerate(body):
        line=line.strip().replace(' ','')
        for x in range(len(line)//2):
            k,v=line[2*x:2*x+2]
            if k.lower() in 'ox':
                cells[(x,y)]=dict(blue=k.lower()=='x',revealed=k.isupper(),t=v)
            elif k in '|/'+chr(92):
                cols.append(dict(x=x,y=y,step={'|':(0,1),'/':(-1,1),chr(92):(1,1)}[k],t=v))
    for p,c in cells.items():
        if c['t']=='.': c['clue']=None; continue
        mem=[(p[0]+dx,p[1]+dy) for dx,dy in (FL if c['blue'] else NB) if (p[0]+dx,p[1]+dy) in cells]
        bl=[m for m in mem if cells[m]['blue']]
        c['clue']=({'+':'+','c':'c','n':'n'}[c['t']],len(bl))
        if c['t']=='c': assert grouped(bl), ('bad c',p)
        if c['t']=='n': assert not grouped(bl), ('bad n',p)
    for c in cols:
        mem=col_members(cells,c['x'],c['y'],c['step']); seq=[cells[m]['blue'] for m in mem]
        c['clue']=('+' if c['t']=='+' else c['t'],sum(seq))
    return dict(cells=cells,cols=cols)
if __name__=='__main__':
    d=json.load(open(sys.argv[1])); lev=parse(d['text'])
    r=solve(Level(lev))
    xs=[x for x,y in lev['cells']]; cx=min(xs)+max(xs)
    sym=all((cx-x,y) in lev['cells'] for x,y in lev['cells'])
    print('solved',r['solved'],'steps',r['steps'],'symmetric shape',sym,'blue',sum(c['blue'] for c in lev['cells'].values()),'/',len(lev['cells']))
