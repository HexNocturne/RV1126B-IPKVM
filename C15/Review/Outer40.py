"""Recompute local quasi-static cross sections from section geometries, using numpy and scipy.
Each electrode interval is [left_mm,right_mm,V] on the outside layer. Unit voltage.
Used by StackCheck.py. Outer copper 1.6 mil and coating over copper 0.6 mil.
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
@lru_cache(None)
def solve(electrodes,ref,mesh):
    d=.0994/mesh;far=3.5 if mesh<10 else 5.
    edges=[z for a,b,_ in electrodes for z in (a,b)]+[z for a,b in ref for z in (a,b)]
    x=grid([-far,far,*edges],d)
    y=grid([-.6746,-.0994,0,.04064,.05588,far],d)
    m=(y[1:]+y[:-1])/2
    er=np.select([m<-.0994,m<0,m<.05588],[4.4,4.1,3.8],default=1.)
    V=np.full((len(y),len(x)),np.nan)
    V[0,:]=V[-1,:]=V[:,0]=V[:,-1]=0
    for a,b in ref:V[np.ix_(abs(y+.0994)<1e-8,(x>=a)&(x<=b))]=0
    for a,b,v in electrodes:V[np.ix_((y>=0)&(y<=.04064),(x>=a)&(x<=b))]=v
    C=energy(x,y,er,V);C0=energy(x,y,np.ones_like(er),V)
    return 376.730313668/math.sqrt(C*C0),math.sqrt(C/C0)/.299792458
