"""Run in a copy of Review. Classify cross-section centres against actual placement and drill coordinates."""
import csv,math,json,collections
from pathlib import Path
def rd(n):return list(csv.reader(open(n+'.csv',encoding='utf-8-sig')))[1:]
def save(n,h,L):
 with open(n+'.csv','w',encoding='utf-8-sig')as f:
  w=csv.writer(f);w.writerow(h.split());w.writerows(L)
def load(n):return json.loads(Path(n+'.json').read_text())
def fmt(x):return round(x,6)
vs=rd('Vias');ps=rd('../Assembly/Pinmap')
rows=[]
for rec in rd('Priority'):
 typ,grp,idx,n,x,y,tag,layer,kind,target,Z,err=rec[:12];x,y=float(x),float(y)
 holes=sorted((math.dist((x,y),(float(a),float(b))),i,float(d)/2,float(D)/2)for i,(net,a,b,d,D,*_)in enumerate(vs)if n==net)
 via,dh,dr,da='','','',''
 pad,padEdge='',''
 pads=[]
 for ref,k,_,net,L,a,b,w,h,drill,*_ in ps:
  if net!=n or drill or layer!={'顶面':'L1','底面':'L6'}.get(L):continue
  d1,d2=abs(x-float(a))-float(w)/2,abs(y-float(b))-float(h)/2
  dist=math.hypot(max(d1,0),max(d2,0)) if max(d1,d2)>0 else max(d1,d2)
  pads.append((dist,ref+'.'+k))
 if pads:
  pd,pad=min(pads);padEdge=fmt(pd)
 if holes:
  d,i,r,R=holes[0];via='v'+str(i);dh=fmt(d);dr=fmt(d-r);da=fmt(d-R)
 why=('孔内' if holes and dr<0 else '孔环投影' if holes and da<=0 else '贴片盘投影' if pads and padEdge<=0 else '孔盘外沿' if holes and da<.10 else '走线')
 rows.append([typ,n,idx,layer,x,y,kind,Z,err,why,via,dh,dr,da,pad,padEdge,*rec[12:14],rec[18]])
save('LandReview','中点分类 网络 段号 层 Xmm Ymm 模型 中点Ω 偏差% 中点位置 最近同网孔 孔心距mm 距孔边mm 距孔环外缘mm 最近同网同面贴片盘 距矩形盘边mm 第一补点偏差% 第二补点偏差% 30微米反相电容pF',rows)
old='Comparison/Baseline/'
v=load('Versions')
I=[]
for revision,prefix in [('C16',old),('C17','')]:
 s=load(prefix+'MultiSlice')
 assert s['document']==v[revision]['pcbId']
 for k,path in [('gerber','Prototype/'+revision+'-Gerber.zip'),('ipc','Review/board.356'),('si','Review/Cfit-si.json')]:
  assert s['source'][k]==v[revision]['source'][path]
 I.append(s)
assert I[0]['solver']==I[1]['solver'] and I[0]['source']['dfm']==I[1]['source']['dfm']
keys='sections sites solved unresolved over10 over20 sectionsOver20'.split()
def stats(t):return [t[k]for k in keys]
def side(q):return [*stats(q[0]),*stats(q[1])]
L=[[g,*side([s['byGroup'][g]for s in I])]for g in sorted(I[0]['byGroup'])]
assert len(L)==35 and all(sum(t[i+1]for t in L)==val for i,val in enumerate(side([s['summary']for s in I])))
L.append(['总计',*side([s['summary']for s in I])])
save('MultiCompare','组 '+' '.join(v+k for v in ('C16','C17')for k in '段数 计划点 有效点 无解点 超10点 超20点 至少一个点超20的段数'.split()),L)
high=[q for q in rows if q[0]=='超20']
dist=collections.Counter(q[9]for q in high)
A,B=[s['summary']for s in I]
table='\n'.join('|'+ '|'.join(map(str,[q[1],*q[2:4],*q[4:6],q[9],q[10] if q[9] in ['孔内','孔环投影','孔盘外沿']else q[14],q[6],q[7],*(z or '孔内' for z in q[16:18])]))+'|'for q in high)
Path('LandReview.md').write_text(f"""# 中点与实际孔盘位置

[全板定位](../index.html) · [中点及补点数据](LandReview.csv) · [两版分组统计](MultiCompare.csv) · [判据与整链路结果](Signoff.md)

按原始中点保留全部 {len(high)} 个超出 ±20% 的结果。按同网孔盘坐标分类为{'、'.join(k+' '+str(w)+' 处' for k,w in dist.items())}。下列坐标单位为 mm，补点为对目标阻抗的有符号偏差，取位于线段四分之一与四分之三处的截面或最近有效补点。

|网络|段号|层|X|Y|中点位置|邻近孔或盘|横切模型|中点估算 Ω|补点一 %|补点二 %|
|---|---:|---|---:|---:|---|---|---|---:|---:|---:|
{table}

- 孔内中点保留原始求解值以便对账。钻孔中心没有平面传输线，不能把该数值作为实物孔阻抗。先核对 [钻孔与空间场](DrillEvidence.md) 和 [三维反相电容](Cell.csv)。过孔焊环投影按外盘直径判定，内层实际铜形见制造包。
- 同网贴片焊盘按同面矩形外框计，落入外框时边距为负。孔编号为 [过孔表](Vias.csv) 从零起的数据行，距孔盘外沿不满 0.10 mm 的单列。该距离只用于区分位置。单端列按两倍单线阻抗记录，不能据此确认整对的差模阻抗。
- 先核验两个四分点均超限的过渡区以及仅有一个补点可解的孔区。上游与下游焊盘、孔壁和参考铜需放在同一个端口模型下求解。在受约束的标准焊盘上，仅缩焊盘、移采样点或把单臂代理视作双臂通过均不可取。

## 两版补点

沿用同一套几何提取和求解程序。C16 的 {A['solved']} 个有效补点中有 {A['over20']} 个超出 ±20%，分布在 {A['sectionsOver20']} 段。C17 的 {B['solved']} 个有效补点中有 {B['over20']} 个超出 ±20%，分布在 {B['sectionsOver20']} 段。两版分别有 {A['unresolved']} 和 {B['unresolved']} 个未解点。原始分段、位置和总数随改线而变，这里仅对比分布。单点是否改善看[中点逐项对应](Comparison/SliceComparison.md)，两类样本分列。

在工程副本的 Review 下执行 `python3 LandReview.py` 重建清单。C16 的补点输入与结果在 Comparison/Baseline 下。用 `python3 MultiSlice.py --input Comparison/Baseline/MultiSliceInput.json --si Comparison/Baseline/Cfit-si.json --ipc Comparison/Baseline/board.356 --gerber Comparison/Baseline/C16-Gerber.zip --out Replay16` 可复算旧版冻结截面。旧版制造文件未随包附带，脚本仅对实际存在的输入文件校验散列。[输入摘要](Versions.json)中保留两版制造文件的 SHA-256。
""")
if not high:
 f=Path('LandReview.md')
 s=f.read_text()
 f.write_text(s[:s.index('按原始中点')]+'''本版按新走线分段计算的中点均在 ±20% 范围内。仍需核对原版坐标与四分点。见 [原坐标复查](Fixed.csv) 和 [优先复核](Signoff.md)。钻孔中心无法直接按平面传输线估算。详见 [孔区静电分析](DrillEvidence.md)。
 
'''+s[s.index('- 同网贴片焊盘'):])
print('lands',dict(dist),L[-1])
