from sf import parse, R
from collections import Counter
def load(path):
    d=parse(path); b=d['b']; be=d['be']
    go={}; tr={}; tm={}; mb={}
    def rd(off): return R(b,off,be)
    def pptr(r): fi=r.i32(); pid=r.i64(); return (fi,pid)
    def s(r):
        n=r.i32(); v=b[r.p:r.p+n].decode('utf8','replace'); r.p+=n; r.align(); return v
    for pid,off,sz,cid,sidx in d['objs']:
        r=rd(off)
        if cid==1:
            n=r.i32(); comps=[pptr(r) for _ in range(n)]; layer=r.u32(); name=s(r); tag=r.u('H',2); act=r.u8()
            go[pid]=dict(name=name,comps=[c[1] for c in comps],active=act)
        elif cid in (4,224):
            g=pptr(r); rot=[r.u('f',4) for _ in range(4)]; pos=[r.u('f',4) for _ in range(3)]; sc=[r.u('f',4) for _ in range(3)]
            n=r.i32(); ch=[pptr(r)[1] for _ in range(n)]; fa=pptr(r)[1]
            tr[pid]=dict(go=g[1],rot=rot,pos=pos,ch=ch,fa=fa)
        elif cid==102:
            g=pptr(r); txt=s(r); tm[pid]=dict(go=g[1],text=txt)
        elif cid==114:
            g=pptr(r); en=r.u8(); r.align(); scr=pptr(r); nm=s(r)
            mb[pid]=dict(go=g[1],script=scr,off=r.p,end=off+sz,sidx=sidx)
    return d,go,tr,tm,mb
if __name__=='__main__':
    import sys
    d,go,tr,tm,mb=load(sys.argv[1])
    print(Counter(g['name'] for g in go.values()).most_common(40))
    print([t['text'] for t in tm.values()])
    print(Counter((m['script']) for m in mb.values()).most_common(20))
