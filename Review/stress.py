"""Review/ 下运行，按同一路径、模型、端点和边沿配对。正数为回退。"""
from pathlib import Path
import csv,collections,json
def rows(p):
 with Path(p).open(encoding='utf-8-sig')as f:return list(csv.reader(f))[1:]
def write(p,h,x):
 with open(p,'w',encoding='utf-8-sig')as f:
  w=csv.writer(f);w.writerow(h.split());w.writerows(x)
def report(x):
 d=[r[-1]for r in x]
 return dict(total=len(d),improved=sum(t<0 for t in d),equal=d.count(0),worse=sum(t>0 for t in d),max_delta_pp=max(d),worst_row=max(x,key=lambda r:r[-1]))
M=collections.defaultdict(dict)
for p,n,v,k,e,r,t,*rest in rows('USB/UsbReflect.csv'):
 if not p.startswith('C ') or k.startswith('drop_'):continue
 key=(p,k,e,int(r));assert v not in M[key];M[key][v]=float(t)
assert len(M)==384 and all(set(a)=={'C15','C16'} for a in M.values())
Z=[[*k,v['C15'],v['C16'],round(v['C16']-v['C15'],6)]for k,v in M.items()]
H=[[p,int(g),k,int(r),float(x),float(y),round(float(y)-float(x),6)]for p,g,k,r,x,y,_ in rows('HoleComparison.csv')if p.startswith('C ')]
assert len(H)==96
write('Stress384.csv','path model end edge_ps C15_pct C16_pct delta_pp',Z)
Zm=[]
for p,k,e,r in M:
 if e=='far':continue
 pairs=[M[p,k,end,r]for end in ['near','far']]
 x,y=[max(q[i]for q in pairs)for i in ['C15','C16']]
 Zm.append([p,k,'max',r,x,y,round(y-x,6)])
assert len(Zm)==192
write('StressMax.csv','path model end edge_ps C15_pct C16_pct delta_pp',Zm)
write('StressHoles.csv','path grid_um model edge_ps C15_pct C16_pct delta_pp',H)
env=[[r[0],int(r[1]),float(r[5]),float(r[9]),round(float(r[9])-float(r[5]),6)]for r in rows('USB/UsbCompare.csv')if r[0].startswith('C ')]
assert len(env)==24
summaries={'逐端八工况':report(Z),'双端最大值':report(Zm),'逐孔两网格':report(H),'七工况包络':report(env)}
for model in sorted({t[1]for t in Z}):
 summaries[model]=report([t for t in Z if t[1]==model])
table=['# USB-C 两种插向的反射复核','','使用 USB/UsbReflect.csv 和 HoleComparison.csv 的原始输出精度逐项判定。峰值为 |ρ| × 100，差值为百分点。未设忽略小变化的阈值。各行有重叠，不能相加。','','|口径|项数|下降|持平|回退|最大变化（百分点）|','|---|---:|---:|---:|---:|---:|']
for name,a in summaries.items():table.append('|'+name+'|'+'|'.join(str(a[i])for i in ['total','improved','equal','worse','max_delta_pp'])+'|')
table+=['','[384 项逐端](Stress384.csv)包含两种插向的 D±、TX、RX，两个激励端和四个边沿。每端分别使用标称、焊盘负载 0.5 与 1.5 倍、过孔电容 0.8 与 1.1 倍、过孔电感 0.75 与 1.25 倍及成对回流。未选支路保留。移除元件的诊断试验另见[原始 CSV](USB/UsbReflect.csv)。','','[192 项极值](StressMax.csv)在同一工况下取两端较大者。[七工况包络](USB/UsbCompare.csv)再取除成对回流外的七种情况的最大值。每次只改变一种电气假设。','','[96 项逐孔](StressHoles.csv)取 30 和 40 µm 两档三维静电网格的独立孔容，使用标称与成对回流，各取双端最大值。统一孔与逐孔比较相互独立。未建模开关、连接器插针和实际线缆的宽带 S 参数，也没有实测眼图。','','## 发生回退的项目','','|路径|模型或孔网格|激励端或回流|边沿 ps|C15 %|C16 %|变化百分点|','|---|---|---|---:|---:|---:|---:|']
worse=sorted([t for t in Z+H if t[-1]>0],key=lambda r:-r[-1])
for t in worse:table.append('|'+'|'.join(map(str,t))+'|')
if not worse:table.append('|以上逐端与逐孔口径均无回退|—|—|—|—|—|—|')
table.extend(['','还需查看[回流与负载同时变化的 2,592 项组合](Combined.md)。单因素结果无法覆盖所有参数交互。'])
Path('Stress.md').write_text('\n'.join(table)+'\n')
Path('Stress.json').write_text(json.dumps(summaries,indent=1,ensure_ascii=False)+'\n')
for k,v in list(summaries.items())[:4]:print(k,v['improved'],v['equal'],v['worse'],v['max_delta_pp'])
