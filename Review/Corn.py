"""From Review/ run python3 Corn.py. Sensitivity only: try +/-10um total trace-width bias, fixed centers.
Keep nearby unrelated copper and ground fixed. Skip a corner if its geometry collapses.
"""
import numpy as np,csv,json,sys,os
from Inner import inner
from Slice import solve
from concurrent.futures import ProcessPoolExecutor
def case(item):
 row,E,R=item
 k,i,n,typ,layer,x,y,mode=row[:8]
 target=90 if k.startswith('S')or k in ('USB','B','C')else 100
 def get(delta):
  el=tuple((a-delta/2,b+delta/2,v)if v else (a,b,v)for a,b,v in E)
  if any(b-a<.001 for a,b,v in el):return ''
  t=sorted(el)
  if any(a[1]>=b[0]and (a[2] or b[2])for a,b in zip(t,t[1:])):return ''
  return round((inner(el,R,9)if layer=='L3'else solve(el,tuple(map(tuple,R)),9))[0]*(2 if mode=='单端'else 1),4)
 z=[get(d)for d in (-.010,0,.010)]
 def test(ref):
  if '' in z:return '几何不适用'
  return '超窗' if any(abs(t/ref-1)>.1 for t in z)else '窗内'
 return [k,i,n,layer,x,y,typ,mode,target,*z,test(target),test(90) if k in ('TXA','TXB','RXA','RXB')else '']
if __name__=='__main__':
 items=json.load(open('Every.json'))
 with open('Corners.csv','w',encoding='utf-8-sig') as f,ProcessPoolExecutor(max_workers=4)as pool:
  w=csv.writer(f);w.writerow('组 序号 网络 层 X Y 类别 模型 目标Ω 减10μmΩ 标称Ω 加10μmΩ 三档±10% 复用USB90Ω'.split())
  for j,r in enumerate(pool.map(case,items,chunksize=7)):
   w.writerow(r)
   if j%50==0:f.flush()
