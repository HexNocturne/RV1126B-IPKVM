"""Run in Review with cell.dylib built as specified in Cell.py."""
import sys,csv,math,json,concurrent.futures as cf
import numpy as np
from pathlib import Path
import Cell
sys.path.insert(0,'USB' if Path('USB').is_dir() else 'usb')
import UsbReflect as usb
usb.DATA=json.loads((Path(sys.path[0])/'UsbReflectInput.json').read_text())
def measure(job):
 row,A,B=job
 assert np.max(A)==np.max(B)==1
 # Only the target pad and its cylinder are driven at 0.5 V, other conductors at 0.
 # Cell computes sum eps*grad(V)^2. Divide by 0.5^2 for single-ended capacitance.
 a,b,c,d,_,_,res,it=Cell.run(([],A,B))
 assert a==b and c==d
 return [*row,round(4*a,6),round(4*c,6),round(4*abs(a-c),6),res,it]
with np.load('Holes.npz')as q,cf.ThreadPoolExecutor(max_workers=6)as pool:
 print(q['sources'])
 C=list(pool.map(measure,zip(q['rows'],q['coarse'],q['fine'])))
usb.dump_csv(Path('HoleCap.csv'),'version net label x y drill_mm pad_mm C40_pF C30_pF delta_pF residual_V iterations',C)
class HoleNet(usb.Net):
 def barrel(self,label,x,y,d,ret,cp):
  hit=[r for r in C if r[0]==self.ver and r[1]==self.name and math.dist([x,y],list(map(float,r[3:5])))<.0005]
  assert len(hit)==1
  return super().barrel(label,x,y,d,ret,hit[0][idx])
dst=[]
for idx in [7,8]:
 usb.MODELS={(v,n):HoleNet(v,n) for v in ('C15','C16')for n in sorted(usb.NETS)}
 usb.transform.cache_clear()
 for title,series in usb.CHANNELS.items():
  orient=title.split()[1] if title in ('C A HS','C B HS')else ''
  for test in ['nominal','paired_return']:
   results=[usb.reflect(v,series,orient,test) for v in ('C15','C16')]
   for rise in [50,100,200,500]:
    a,b=[max(usb.tdr(q,rise)[0]for q in ends)for ends in results]
    dst.append([title,40 if idx==7 else 30,test,rise,a,b,round(b-a,5)])
    if idx==8 and test=='nominal'and rise==50:print(dst[-1])
usb.dump_csv(Path('HoleComparison.csv'),'path grid_um return_model rise_ps C15_peak_pct C16_peak_pct delta_pp',dst)
