"""Isolated uniform-section sensitivity. No pass/fail criterion. Run in Review."""
import csv,json,math
from pathlib import Path
base=Path(__file__).parent
si=json.load(open(base/'Cfit-si.json'))
pairs={g['nets'][0][:-2]:g for g in si['impedance']if len(g['nets'])==2}
def peak(z,L,tr):
 # Equal reference ports, lossless finite line, Gaussian edge t10-90.
 g=(z-1)/(z+1)
 sig=tr/2.563103
 def step(t):return .5*math.erfc(-t/(sig*math.sqrt(2)))
 def wave(t):return g*(step(t)-(1-g*g)*sum(g**(2*(k-1))*step(t-2*L*k)for k in range(1,22)))
 return round(100*max(abs(wave(i*sig/40)) for i in range(-160,201+math.ceil(80*L/sig))),5)
rows=[]
for x in list(csv.reader(open(base/'Evidence.csv',encoding='utf-8-sig')))[1:]:
 if x[12]!='偏离':continue
 s=pairs[x[0]]['sections'][int(x[1])-1]
 assert s['net']==x[2]
 travel=math.dist(s['a'],s['b']);ps=travel*(6.99 if s['layer']==16 else 5.99)
 z=float(x[11])/float(x[10])
 rows.append([*x[:6],x[7],x[10],x[11],round(travel,6),round(ps,5),*[peak(z,ps,t)for t in (50,100,200)]])
with open(base/'Pulse.csv','w',encoding='utf-8-sig')as out:
 wr=csv.writer(out);wr.writerow('组 段序 网络 Xmm Ymm 类别 层 目标Ω 局部模型Ω 假设均匀长度mm 单程ps 50ps峰值反射百分比 100ps峰值反射百分比 200ps峰值反射百分比'.split())
 wr.writerows(sorted(rows,key=lambda r:-r[-3]))
