"""Run inside Review. Repeat the unchanged USB transfer model with joint variations."""
import json, csv, collections, itertools
from pathlib import Path
from USB import UsbReflect as m
m.DATA=json.loads(Path('USB/UsbReflectInput.json').read_text())
m.MODELS={(v,n):m.Net(v,n)for v in ('C15','C17')for n in sorted(m.NETS)}
reference={(p,k,e,int(t)):(float(a),float(b))for p,k,e,t,a,b,_ in list(csv.reader(open('Stress384.csv',encoding='utf-8-sig')))[1:]}
assert len(reference)==384
orig=m.TESTS.copy()
rows=[];matched=set()
for ret,s,c,l in itertools.product(('nominal','paired_return'),(.5,1.,1.5),(.8,1.,1.1),(.75,1.,1.25)):
 m.transform.cache_clear()
 m.TESTS[ret]=(s,s,c,l,True)
 old=next((key for key,val in orig.items()if key!='paired_return' and val==m.TESTS[ret]),None)if ret=='nominal'else ('paired_return'if s==c==l==1. else None)
 for p,k in m.CHANNELS.items():
  if not p.startswith('C '):continue
  side=p.split()[1]if k=='USB C'else ''
  a,b=[m.reflect(v,k,side,ret)for v in ('C15','C17')]
  for end,F,G in zip(['near','far'],a,b):
   for t in (50,100,200,500):
    x,y=m.tdr(F,t)[0],m.tdr(G,t)[0]
    if old:
     key=(p,old,end,t);assert reference[key]==(x,y);matched.add(key)
    rows.append([p,ret,s,c,l,end,t,x,y,round(y-x,5)])
assert len(rows)==2592 and matched==set(reference)
with open('Combined.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('path return padC viaC viaL drive rise_ps C15_pct C17_pct delta_pp'.split());w.writerows(rows)
def info(qs):
 return dict(total=len(qs),better=sum(t[-1]<0 for t in qs),equal=sum(t[-1]==0 for t in qs),worse=sum(t[-1]>0 for t in qs),max_delta=max(t[-1]for t in qs),worst=max(qs,key=lambda r:r[-1]))
names=sorted(set(t[0]for t in rows))
envelope=[]
for k in names:
 for t in (50,100,200,500):
  q=[e for e in rows if e[0]==k and e[6]==t];assert len(q)==108
  a,b=[max(e[j]for e in q)for j in (7,8)]
  envelope.append([k,t,a,b,round(b-a,5)])
out={'all':info(rows),'paths':{n:info([e for e in rows if e[0]==n])for n in names},'envelope':info(envelope),'crosscheck':len(matched)}
Path('Combined.json').write_text(json.dumps(out,indent=2)+'\n')
with open('CombinedMax.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('path rise_ps C15_pct C17_pct delta_pp'.split());w.writerows(envelope)
print(out['all'],out['envelope'],collections.Counter(t[0]for t in rows if t[-1]>0))
aliases={'C A HS':'正插 D±','C B HS':'反插 D±','C POL0 TX':'正插 TXA','C POL0 RX':'正插 RXB','C POL1 TX':'反插 TXB','C POL1 RX':'反插 RXA'}
labels={'near':'核心板侧','far':'接口侧','nominal':'最近地孔','paired_return':'成对回流'}
a=out['all'];e=out['envelope'];worst=a['worst']
md=['# USB-C 组合压力测试','','[交互对照](Comparison.html) · [全部组合](Combined.csv) · [逐通路包络](CombinedMax.csv) · [原始八工况](Stress.md)','',
'把两种回流假设与三档焊盘电容、三档过孔电容、三档孔电感作全组合，形成 54 组假设。各通路在两端分别激励，边沿为 50、100、200、500 ps。对每个相同假设的两版峰值 |ρ| × 100 比较，升高记为回退，单位为百分点。', '',
f"共 {a['total']:,} 项，{a['better']:,} 项下降，{a['equal']} 项持平，{a['worse']} 项升高。包含原 384 项，已逐一与原表对账。按通路和边沿分别取双端及全部假设下的最大值，24 个包络中 {e['better']} 个下降，{e['equal']} 个持平，{e['worse']} 个升高。包络与同条件逐项比较应同时查看。",'',
'|通路|上升项数 / 432|差值最大时的回流假设|焊盘 C ×|孔 C ×|孔 L ×|激励|边沿 ps|C15 %|C17 %|变化百分点|','|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|']
for k,label in aliases.items():
 d=out['paths'][k];q=d['worst']
 md.append('|'+ '|'.join(map(str,[label,d['worse'],labels[q[1]],*q[2:5],labels[q[5]],*q[6:]]))+'|')
md+=['','## 模型范围','','使用 USB/UsbReflect.py 中原有的线段、支路、孔尾和回流公式，逐组清空传输矩阵缓存。不同回流模型只改变原脚本中可配对孔的回流电感。焊盘电容为标称的 0.5、1、1.5 倍，孔电容为 0.8、1、1.1 倍，孔电感为 0.75、1、1.25 倍。各项独立取极值，用于找敏感位置。未对组合赋概率，也没有把极端组合解释为量产分布。','',
'逐孔电容复算另见 [96 项网格结果](StressHoles.csv)。上述统一孔参数组合不包括实物连接器、线缆、切换芯片和收发器参数。先用端口测量校准假设，再用两种插向验证高速链路。','',
'在工程副本的 Review 下执行 `python3 -B Combined.py` 可重建表格和摘要。']
Path('Combined.md').write_text('\n'.join(md)+'\n')
