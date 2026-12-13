import os, sys
from operator import ne 
import lap_model

st = lap_model.step
N= lap_model.N_SEGMENTS
D= lap_model.DIST
ES = lap_model.E_START
EM= lap_model.E_MAX
VM= lap_model.V_MAX

I= float('inf')

V0,DV,DE = 4.0,0.5,50000.0

NV= int(round((VM-V0)/DV))+1
NE =int(round(EM/DE))+1

VG=[V0 + DV*j for j in range(NV)]


def lap(p,v,rc):
    e,t,s,g=ES,0.0,0.0,0.0

    for i in range(N):
        w,dt,c,r= st(i,v,p[i]==1)
        if p[i]:
            if c>e:
                return i,t,s,g,e,v
            e-=c
            s+=c
        elif rc:
            g+=min(r,EM-e)
            e+min(EM,e+r)
        t+=dt
        v=w 
    return -1,t,s,g,e,v

def at(x):
    if x<= V0:
        return 0,0.0
    if x>=VM:
        return NV -2,1.0
    h = min(int((x-V0)/DV),NV-2)
    return h,  (x-VG[h])/DV

def row(W,h,w):
    if w == 0.0:
        return W[h]
    if w== 1.0:   
        return W[h+1]
    u=1.0-w
    return[u*x+w*y for x,y in zip(W[h],W[h+1])]

def dn(R,c,dt):
    s = c/DE
    q= int(s)
    if q>=NE:
        return [I]*NE
    f=s-q
    if f==0.0:
        return [I]*q+[dt + x for x in R[:NE-q]]
    g=1.0-f
    return [I]*(q+1)+[dt+(f*x+g*y)for x,y in zip(R[:NE-q-1],R[1:NE-q])]


def ix(x):
    return min(max(int(round((x-V0)/DV)),0),NV-1)

def up(R,r,dt):
    s = r/DE
    q= int(s)
    t=dt+R[NE-1]
    if q>=NE-1:
        return [t]*NE
    f=s-q
    if f==0.0:
        return [dt+x for x in R[q:]]+[t]*q
    g=1.0-f
    return [dt+(g*x+f*y) for x,y in zip(R[q:NE-1],R[q+1:])] +[t]*(q+1)

def dp(v1,v2):
    hi,lo = max(v1,v2), min(v1,v2)
    S,T= [set() for _ in range(N+1)],[]
    for i in range(N):
        S[i].update(range(ix(lo),ix(hi)+1))
        lo,hi =  st(i,lo, False)[0], st(i,hi,True)[0]
        t=[]
        for j in S[i]:
            a0,d0,_,r0 = st(i,VG[j],False)
            a1,d1,c1,_=st(i,VG[j], True)
            h0,w0=at(a0)
            h1,w1=at(a1)
            t.append((j,h0,w0,d0,r0,h1,w1,d1,c1))
            S[i+1].update((h0,h0+1,h1,h1+1))
        T.append(t)
    m= NV*NE
    PB,PC = bytearray(N*m), bytearray(N*m)
    B=C=NV*[[0.0]*NE]
    for i in range(N-1,-1,-1):
        nb,nc=[None]*NV,[None]*NV
        for j,h0,w0,d0,r0,h1,w1,d1,c1 in T[i]:
            kb  = [d0+x for x in row(B,h0,w0)]
            db = dn(row(B,h1,w1),c1,d1)
            kc = up(row(C,h0,w0),r0,d0)
            dc = dn(row(C,h1,w1),c1,d1)
            xb = [y if y<x-1e-12 else x for x,y in zip(kb,db)]
            xc = [y if y<x-1e-12 else x for x,y in zip(kc,dc)]
            o=(i*NV+j)*NE
            PB[o:o+NE]=bytes(map(ne,xb,kb))
            PC[o:o+NE]= bytes(map(ne,xc,kc))
            nb[j]=xb
            nc[j]=xc
        B=nb
        C=nc
    return PB,PC,S

def get(P,S,v,rc):
    e,p=ES,[0]*N
    for i in range(N):
        j= ix(v)
        assert j in S[i]
        k = min(max(int(round(e/DE)),0),NE-1)
        if P[(i*NV+ j)* NE+k]:
            w,dt,c,r=st(i,v,True)
            if 1e-9<c<=e:
                e-=c
                p[i]=1
                v=w
                continue
        w,dt,c,r=st(i,v,False)
        if rc:
            e=min(EM,e+r)
        v=w
    return p










def runs(p):
    r,i = [],0
    while i<N:
        if p[i]:
            j=i
            while j<N and p[j]:
                j+=1
            r.append((i,j-1))
            i=j
        else:
            i+=1
    return r
 
def wr(fn,h,ls):
    with open(fn, 'w') as f:
        f.write(h + '\n' + ''.join(ls))


def txt(x):
    return 'impossible in the element %d'% x[0] if x[0]>= 0 else '%0.6f s' % x[1]



def main():
    vn =lap_model.V_START_NO_DEPLOYMENT
    vb = lap_model.V_START_NO_RECHARGE
    vc = lap_model.V_START_WITH_RECHARGE

    if len(sys.argv) > 1 and sys.argv[1] == 'a':
        o= [txt(lap([0]*N,vn,False)),txt(lap([1]*100+[0]*(N-100),vb,False)),txt(lap([1]*N,vc,True))]
        sys.stdout.write('\n'.join(o)+'\n')
        return
    z=lap([0]*N, vn,False)
    PB,PC,S=dp(vb,vc)
    pb = get(PB,S,vb,False)
    pc = get(PC,S,vc,True)
    b = lap(pb,vb,False)
    c= lap(pc,vc,True)
    assert b[0] < 0 and c[0] < 0
    od = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    os.makedirs(od,exist_ok=True)
    wr(os.path.join(od, 'plan_no_recharge.csv'),'segment,deploy', ['%d,%d\n'% (i,pb[i]) for i in range(N)])
    wr(os.path.join(od, 'plan_with_recharge.csv'),'segment,deploy', ['%d,%d\n'% (i,pb[i]) for i in range(N)])

    w= runs(pc)
    L = D[N]
    wr(os.path.join(od,'ers_schedule.csv'), 'start_frac,end_frac', ['%.6f,%.6f\n'% (D[a]/L, D[q+1]/L) for a,q in w])
    F= len(PB) // (NV*NE)

    o=[
        "Suzuka 2026, Verstappen's qualifying lap: %d segments, battery %.2f MJ" %(N,ES/1e6),
        'No deployment    (start %.3f m/s: %.3f s)'%(vn,z[1]),
        'Withouth recharge(start %.3f m/s: %.3f s, deploy on %d segments, %.3f MJ used) '%(vb,b[1],sum(pb),b[2]/1e6),
        'With recharge    (start %.3f m/s: %.3f s, deploy on %d segments, %.3f MJ used, %.3f MJ recovered)  ' %(vc,c[1],sum(pc), c[2]/1e6, c[3]/1e6),
        'Deploy schedule: %d windows -> ers_planner/output/ers_schedule.csv' %len(w),
        'Table: %d x %d x %d = %d cells' %(F,NV, NE,F*NV*NE),
        'Real lap: %.3f s' %lap_model.REAL_LAP,
    ]

    sys.stdout.write('\n'.join(o) + '\n')


if __name__ == '__main__':
    main()