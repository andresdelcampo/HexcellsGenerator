import struct, sys
class R:
    def __init__(s,b,p=0,be=True): s.b=b; s.p=p; s.be=be
    def u(s,fmt,n):
        v=struct.unpack_from(('>' if s.be else '<')+fmt,s.b,s.p)[0]; s.p+=n; return v
    def i32(s): return s.u('i',4)
    def u32(s): return s.u('I',4)
    def i16(s): return s.u('h',2)
    def i64(s): return s.u('q',8)
    def u8(s): v=s.b[s.p]; s.p+=1; return v
    def cstr(s):
        e=s.b.index(b'\0',s.p); v=s.b[s.p:e].decode('utf8','replace'); s.p=e+1; return v
    def align(s): s.p=(s.p+3)&~3
def parse(path):
    b=open(path,'rb').read(); r=R(b)
    msize=r.u32(); fsize=r.u32(); ver=r.u32(); doff=r.u32(); endian=r.u8(); r.p+=3
    r.be = endian==1
    uver=r.cstr(); plat=r.i32(); tt=r.u8(); tc=r.i32()
    types=[]
    for _ in range(tc):
        cid=r.i32(); strip=r.u8(); sidx=r.i16()
        if cid==114: r.p+=16
        r.p+=16
        if tt: raise Exception('typetree present')
        types.append((cid,sidx))
    oc=r.i32(); objs=[]
    for _ in range(oc):
        r.align(); pid=r.i64(); st=r.u32(); sz=r.u32(); ti=r.i32()
        objs.append((pid,doff+st,sz,types[ti][0],types[ti][1]))
    sc=r.i32(); scripts=[]
    for _ in range(sc):
        fi=r.i32(); r.align(); pid=r.i64(); scripts.append((fi,pid))
    ec=r.i32(); ext=[]
    for _ in range(ec):
        r.cstr(); r.p+=16; r.i32(); ext.append(r.cstr())
    return dict(b=b,ver=ver,uver=uver,tt=tt,objs=objs,scripts=scripts,ext=ext,be=r.be)
if __name__=='__main__':
    d=parse(sys.argv[1]); print(d['ver'],d['uver'],'typetree',d['tt'],'objs',len(d['objs']),'ext',d['ext'])
    from collections import Counter; print(Counter(o[3] for o in d['objs']))
