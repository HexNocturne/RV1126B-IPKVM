"""Two-conductor quasi-TEM local diagnostic on widened real CAM cuts.
Run in Review. Electrodes are intervals on the same conductor layer.
Both excitation vectors share one factorization. Opposite arm absent at cut:
keep the one-line model separately, never infer mode conversion there.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
import numpy as np,csv,sys,json,math
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from Slice import grid
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
def field(x,y,K,V):
    nx,ny=len(x),len(y)
    idx=np.arange(nx*ny).reshape(ny,nx)
    dx,dy=np.diff(x),np.diff(y)
    ex=(np.r_[0,dy*K]+np.r_[dy*K,0])*.5
    ey=(np.r_[0,dx]+np.r_[dx,0])*.5
    a=np.r_[idx[:,:-1].ravel(),idx[:-1,:].ravel()]
    b=np.r_[idx[:,1:].ravel(),idx[1:,:].ravel()]
    g=np.r_[(ex[:,None]/dx).ravel(),((K/dy)[:,None]*ey).ravel()]
    A=coo_matrix((np.r_[g,g,-g,-g],(np.r_[a,b,a,b],np.r_[a,b,b,a])),shape=(nx*ny,nx*ny)).tocsr()
    V=V.reshape((-1,V.shape[-1])).copy();free=np.isnan(V[:,0])
    V[free]=0
    V[free]=spsolve(A[free,:][:,free],-(A@V)[free]).reshape((-1,V.shape[1]))
    U=V[a]-V[b]
    result=np.einsum('ij,i,ik->jk',U,g,U)
    assert np.all(np.isfinite(result))
    return result
def power(A,p):
    w,Q=np.linalg.eigh(A)
    assert min(w)>0
    return (Q*w**p)@Q.T
def pair(E,R,mesh,target,dual):
    inner=isinstance(R,dict)
    upper,lower=(R['upper'],R['lower'])if inner else ([],R)
    d=.0994/mesh
    x=grid([-5.,5.]+[v for item in E+upper+lower for v in item[:2]],d)
    h=.0152 if inner else .035
    y=grid([-.6746,-.1088,0,h,.5652,5.]if inner else[-.6746,-.0994,0,h,.0477,5.],d)
    m=(y[1:]+y[:-1])/2
    er=np.where(m<.5652,4.4,1.) if inner else np.select([m<-.0994,m<0,m<.0477],[4.4,4.1,3.8],default=1.)
    dim=2 if dual else 1
    V=np.full((len(y),len(x),dim),np.nan)
    V[0,:]=V[-1,:]=V[:,0]=V[:,-1]=0
    for z,metal in [(.5652,upper),(-.1088 if inner else -.0994,lower)]:
        for a,b in metal:V[np.ix_(abs(y-z)<1e-8,(x>=a)&(x<=b))]=0
    for i,(a,b,_) in enumerate(E):
        V[np.ix_((y>=-1e-12)&(y<=h+1e-12),(x>=a-1e-12)&(x<=b+1e-12))]=np.eye(dim)[i] if i<dim else 0
    C=field(x,y,er,V)
    L=376.730313668**2*np.linalg.inv(field(x,y,np.ones_like(er),V))
    A=power(C,.5);B=power(C,-.5)
    Z=B@power(A@L@A,.5)@B
    assert np.allclose(Z@C@Z,L)
    if not dual:return [2*Z[0,0]]
    T=np.array([[1,-1],[.5,.5]])
    P=T@Z@T.T
    D=np.diag([1,2])/np.sqrt(target);Q=D@P@D
    S=(Q-np.eye(2))@np.linalg.inv(Q+np.eye(2))
    return [P[0,0],P[1,1],P[0,1],S[0,0],S[1,0]]
def calculate(job):
    row,E,R,tar=job
    a,b=[pair(E,R,j,tar,row[7]=='双导体')for j in (7,13)]
    return [*row[:3],*row[4:8],tar,*[round(float(z),6)for z in [a[0],b[0],abs(a[0]-b[0]),*b[1:]]],*(['']*4 if len(b)==1 else [])]
if __name__=='__main__':
    G=json.load(open('Cfit-si.json'))
    T={g['nets'][0][:-2]:g['targetOhm'] for g in G['impedance']if len(g['nets'])==2}
    inputs=json.load(open('ModeInput.json'))
    with open('Modes.csv','w',encoding='utf-8-sig')as f,ProcessPoolExecutor(max_workers=5)as pool:
        w=csv.writer(f);w.writerow('组 序号 网络 层 X Y 模型 目标Ω 粗Zd或2ZΩ 细Zd或2ZΩ 网格差Ω ZcΩ ZcdΩ Sdd局部 Scd局部'.split())
        for i,q in enumerate(pool.map(calculate,[(r,e,g,T[r[0]]) for r,e,g in inputs],chunksize=4)):
            w.writerow(q)
            if i%50==0:print(i,flush=True);f.flush()
