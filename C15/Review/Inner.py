from Slice import solve as outer
"""Recompute local quasi-static cross sections from section geometries, using numpy and scipy.
Each electrode interval is [left_mm,right_mm,V] on the outside layer. Unit voltage.
Run from Review with python3 Slice.py SliceInput.json replay.csv
"""
import numpy as np, math, csv, json, sys
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from functools import lru_cache
def grid(x,d):
    p=sorted(set(x));out=[p[0]]
    for a,b in zip(p,p[1:]):
        n=max(1,int(np.ceil(np.log1p(.24*(b-a)*.5/d)/np.log(1.24))))
        w=1.24**np.arange(n)
        y=.5*(b-a)*np.cumsum(w)/sum(w)
        out.extend(a+y);out.extend(b-y[-2::-1]);out.append(b)
    return np.asarray(out)
def energy(x,y,K,V):
    nx,ny=len(x),len(y)
    idx=np.arange(nx*ny).reshape(ny,nx)
    dx,dy=np.diff(x),np.diff(y)
    ex=(np.r_[0,dy*K]+np.r_[dy*K,0])*.5
    ey=(np.r_[0,dx]+np.r_[dx,0])*.5
    a=np.r_[idx[:,:-1].ravel(),idx[:-1,:].ravel()]
    b=np.r_[idx[:,1:].ravel(),idx[1:,:].ravel()]
    g=np.r_[(ex[:,None]/dx).ravel(),((K/dy)[:,None]*ey).ravel()]
    A=coo_matrix((np.r_[g,g,-g,-g],(np.r_[a,b,a,b],np.r_[a,b,b,a])),shape=(nx*ny,nx*ny)).tocsr()
    V=V.ravel().copy();free=np.isnan(V)
    V[free]=0.
    V[free]=spsolve(A[free,:][:,free],-(A@V)[free])
    return float(np.dot(g,(V[a]-V[b])**2))
def inner(electrodes,ref,mesh):
    upper=ref.get("upper",[]) if isinstance(ref,dict) else [[-6,6]]
    ref=ref["lower"] if isinstance(ref,dict) else ref
    d=.0994/mesh;far=3.5 if mesh<10 else 5.
    edges=[z for a,b,_ in electrodes for z in (a,b)]+[z for a,b in ref for z in (a,b)]
    x=grid([-far,far,*edges],d)
    y=grid([-.6746,-.1088,0,.0152,.5652,far],d)
    m=(y[1:]+y[:-1])/2
    er=np.select([m<-.1088,m<0,m<.5652],[4.4,4.4,4.4],default=1.)
    V=np.full((len(y),len(x)),np.nan)
    V[0,:]=V[-1,:]=V[:,0]=V[:,-1]=0
    for a,b in upper:V[np.ix_(abs(y-.5652)<1e-8,(x>=a)&(x<=b))]=0
    for a,b in ref:V[np.ix_(abs(y+.1088)<1e-8,(x>=a)&(x<=b))]=0
    for a,b,v in electrodes:V[np.ix_((y>=0)&(y<=.0152),(x>=a)&(x<=b))]=v
    C=energy(x,y,er,V);C0=energy(x,y,np.ones_like(er),V)
    return 376.730313668/math.sqrt(C*C0),math.sqrt(C/C0)/.299792458
def run(data,out):
    with open(out,'w',encoding='utf-8-sig')as f:
        t=csv.writer(f);t.writerow('组 原始序号 网络 类别 层 横切X 横切Y 截面模型 地面状态 本线宽mm 对侧宽mm 异网截面数量 粗估Ω 细估Ω 网格差Ω 细估ps每mm'.split())
        for row,e,r in data:
            solve=inner if row[4]=="L3" else outer
            el=tuple(map(tuple,e));ref=r if isinstance(r,dict) else tuple(map(tuple,r));a,b=solve(el,ref,7);z,v=solve(el,ref,13)
            t.writerow([*row,round(a,4),round(z,4),round(abs(z-a),4),round(v,6)])
if __name__=='__main__':run(json.load(open(sys.argv[1])),sys.argv[2])
