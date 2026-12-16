"""Compile with clang++ -O3 -std=c++17 -shared -fPIC Cell.cpp -o cell.dylib
Run python3 Cell.py from Review/ with NumPy. Optional output filename."""
import numpy as np,ctypes as ct,csv,sys,concurrent.futures as cf
lib=ct.CDLL('./cell.dylib');f=lib.solveCell;f.restype=ct.c_double
f.argtypes=[ct.c_int,ct.c_int,ct.c_double,ct.c_void_p,ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p]
def depth(h):
 z=[-.3127];K=[];layer=[]
 for d,er,mark in [(.30,1,None),(.0127,3.8,0),(.035,3.8,0),(.0994,4.1,1),(.0152,4.4,1),(.55,4.4,2),(.0152,4.4,2),(.1088,4.4,3),(.0152,4.4,3),(.55,4.4,4),(.0152,4.4,4),(.0994,4.1,5),(.035,3.8,5),(.0127,3.8,None),(.30,1,None)]:
  m=1 if d<.04 else max(2,round(d/h))
  z.extend(np.linspace(z[-1],z[-1]+d,m+1)[1:]);K.extend([er]*m)
  if mark is not None:layer.append((len(z)-1,mark))
 return np.array(z),np.array(K),layer
grids={h:depth(h)for h in [.04,.03]}
def run(case):
 row,A,B=case;vals=[];res=[];count=[]
 for h,mask in [(.04,A),(.03,B)]:
  z,eps,idx=grids[h];G=np.full((len(z),*mask.shape[1:]),-1,dtype=np.int8)
  for i,k in idx:G[i]=mask[k]
  via=mask[6];metal=via>=0
  G[idx[0][0]:idx[-1][0]+1,metal]=via[metal]
  for sign in [-1,1]:
   v=np.zeros(2);C=f(G.shape[1],len(z),h,z.ctypes.data,eps.ctypes.data,G.ctypes.data,sign,v.ctypes.data)
   vals.append(C);res.append(v[0]);count.append(int(v[1]))
 return [*row,*[round(x,7)for x in vals],round(abs(vals[0]-vals[2]),7),round(vals[2]-vals[3],7),max(res),max(count)]
def calculate(case):
 row,A,B=case
 sig=A.tobytes()+B.tobytes()
 if sig in cache:return [*row,*cache[sig]]
 return run(case)
if __name__=='__main__':
 from pathlib import Path
 cache={}
 p=np.load('Cells.npz')
 print('cached cases',sum(a.tobytes()+b.tobytes() in cache for a,b in zip(p['coarse'],p['fine'])),flush=True)
 with open(sys.argv[1]if len(sys.argv)>1 else 'Cell.csv','w',encoding='utf-8-sig')as file,cf.ThreadPoolExecutor(max_workers=7)as pool:
  t=csv.writer(file);t.writerow('组 原始序号 网络 Xmm Ymm 类别 40反相pF 40同相pF 30反相pF 30同相pF 反相网格差pF 30互容pF 最大末次更新V 最多迭代'.split())
  for j,r in enumerate(pool.map(calculate,zip(p['cases'],p['coarse'],p['fine']))):
   t.writerow(r)
   if j%10==0:file.flush();print(j,r[-2:],flush=True)
