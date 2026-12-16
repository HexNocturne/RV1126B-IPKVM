"""Quasi-TEM two-conductor impedance matrix from the supplied local slices.
Run in Review with Python, NumPy, SciPy. Values are local, not end-to-end S parameters.
"""
from Slice import solve as outer
from Inner import inner
import numpy as np,json,csv,sys
def powm(M,p):
 d,v=np.linalg.eigh(M);assert np.min(d)>0
 return (v*d**p)@v.T
def pair(E,R,res,target):
 def cap(u,v):
  e=tuple((a,b,t)for (a,b,_),t in zip(E,[u,v]+[0]*(len(E)-2)))
  Z,t=inner(e,R,res) if isinstance(R,dict) else outer(e,tuple(map(tuple,R)),res)
  a=t*.299792458
  return np.array([a,1/a])*376.730313668/Z
 A=cap(1,0);B=cap(0,1);M=(A+B-4*cap(.5,-.5))/2
 C,V=np.array([[A,M],[M,B]]).transpose(2,0,1)
 L=376.730313668**2*np.linalg.inv(V)
 R=powm(C,.5);H=powm(C,-.5)
 Z=H@powm(R@L@R,.5)@H
 assert np.allclose(Z@C@Z,L)
 T=np.array([[1,-1],[.5,.5]])
 Zm=T@Z@T.T
 D=np.diag([1,2])/np.sqrt(target);Q=D@Zm@D
 S=(Q-np.eye(2))@np.linalg.inv(Q+np.eye(2))
 return [Zm[0,0],Zm[1,1],Zm[1,0],S[0,0],S[1,0]]
g=json.load(open('Cfit-si.json'))
todo={(a['nets'][0][:-2],i) for a in g['impedance'] for i,k in enumerate(a['sections'],1) if k.get('reason','').startswith('unequal-width')}
with open(sys.argv[1] if len(sys.argv)>1 else 'Mixed.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('组 段序 网络 层 X Y 目标Ω 粗ZdΩ 细ZdΩ ZcΩ ZcdΩ Sdd局部 Scd局部 说明'.split())
 for row,E,R in json.load(open('WideInput.json')):
  if (row[0],row[1])not in todo:continue
  todo.remove((row[0],row[1]))
  target=90 if row[0].startswith('S') or row[0]in ['B','C','USB']else 100
  note='±2.7 mm 局部半无限均匀边界'
  if row[7]=='单端':
   raise ValueError(row)
  x=pair(E,R,7,target);y=pair(E,R,13,target)
  w.writerow([*row[:3],*row[4:7],target,*[round(v,6) for v in [x[0],*y]],note])
assert not todo
