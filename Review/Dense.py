"""Recompute the largest local deviations and the two connector transitions on finer grids. Use a copy of Review."""
from pathlib import Path
import csv,json,os
from concurrent.futures import ProcessPoolExecutor
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import Slice,Inner
def compute(job):
    layer,e,r,nom=job
    method=Inner.inner if layer=='L3' else Slice.solve
    ref=r if isinstance(r,dict) else tuple(map(tuple,r))
    values=[round(float(method(tuple(map(tuple,e)),ref,x)[0]),5) for x in [21,34]]
    return [*values,round((values[-1]/nom-1)*100,5),int(abs(values[-1]/nom-1)>.2)]
def rd(filename):return list(csv.reader(open(filename,encoding='utf-8-sig')))[1:]
def j(filename):return json.loads(Path(filename).read_text())
if __name__=='__main__':
    nets={n:g['targetOhm']for g in j('Cfit-si.json')['impedance']if len(g['nets'])==2 for n in g['nets']}
    jobs=[]; loc=[]
    for q,(h,e,r) in zip(rd('Slice.csv'),j('SliceInput.json'),strict=True):
        assert q[:12]==list(map(str,h))
        nom=nets[q[2]]/(2 if q[7]=='单端' else 1)
        if abs(float(q[13])/nom-1)<.16 and (q[2],q[1])not in [('SCR_P','6'),('RXB_P','6')]:continue
        jobs.append((q[4],e,r,nom))
        loc.append(['中点',q[2],q[1],.5,q[4],q[5],q[6],q[7],nom,q[13]])
    for q,k in zip(rd('MultiSlice.csv'),j('MultiSliceInput.json')['sites'],strict=True):
        if not q[16] or abs(float(q[16]))<16:continue
        layer,e,r=k['electric']
        assert k['net']==q[2] and layer==q[3] and k['section']==int(q[1])
        nom=nets[q[2]]/(1 if any(i[-1]<0 for i in e)else 2)
        assert abs((float(q[14])/nom-1)*100-float(q[16]))<.0001
        jobs.append((layer,e,r,nom));loc.append(['四分点',q[2],q[1],q[5],layer,q[7],q[8],q[10],nom,q[14]])
    with ProcessPoolExecutor(4)as p:
        data=[a+b for a,b in zip(loc,p.map(compute,jobs),strict=True)]
    with open('Dense.csv','w',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow('位置 网络 段号 比例 层 Xmm Ymm 模型 目标Ω 网格13Ω 网格21Ω 网格34Ω 网格34偏差% 网格34超20'.split());w.writerows(data)
    print(len(loc),[x for x in data if x[0]=='中点'and (x[-1] or x[1]in ['RXB_P','SCR_P'])])
