#!/usr/bin/env python3
"""按生产几何复核两版非均匀阻抗截面。仅使用标准库及 scipy。
示例  python compare_slices.py ../c14 ../c15r03 --out C15R03
每个输入目录需含 Cfit-si.json、SliceInput.json 和 Slice.csv。
"""
import argparse, collections, csv, hashlib, json, math
from pathlib import Path
from dataclasses import dataclass
from decimal import Decimal
from scipy.optimize import linear_sum_assignment

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('before',type=Path)
parser.add_argument('after',type=Path)
parser.add_argument('--out',type=Path,default=Path('.'))
args=parser.parse_args()
args.out.mkdir(parents=True,exist_ok=True)
Layer={1:'L1',16:'L3',2:'L6'}
DIRECT=0.00002
NEAR=0.15
LOCAL=0.30
DIRECTION=0.01
NEAR_DIRECTION=30.
SI=Decimal('10')
ORDER=Decimal('20')
def digest(p):
 return hashlib.sha256(p.read_bytes()).hexdigest()
def output(name,cols,rows):
 with (args.out/name).open('w',newline='',encoding='utf-8-sig')as f:
  w=csv.writer(f);w.writerow(cols.split());w.writerows(rows)
def point_segment(p,ab):
 (x,y),(u,v)=ab
 dx,dy=u-x,v-y
 f=max(0,min(1,((p[0]-x)*dx+(p[1]-y)*dy)/(dx**2+dy**2)))
 return math.dist(p,(x+f*dx,y+f*dy))
def bearing(ab):
 (x,y),(u,v)=ab
 return math.degrees(math.atan2(v-y,u-x))%180
def angle(u,v):return abs((u-v+90)%180-90)
def midpoint(ab):
 return tuple((a+b)*.5 for a,b in zip(*ab))
@dataclass
class Cut:
 net:str
 group:str
 seq:int
 layer:str
 pos:tuple
 axis:float
 kind:str
 mode:str
 ref:str
 width:str
 target:Decimal
 value:Decimal
 coarse:Decimal
 geometry:str
 @property
 def deviation(self):return (self.value-self.target)*100/self.target
 def outside(self,tolerance):
  return abs(self.value-self.target)*100>tolerance*self.target
 def unresolved(self,tolerance):
  return self.outside(tolerance)!=(abs(self.coarse-self.target)*100>tolerance*self.target)
 def detail(self):
  return [self.seq,self.layer,*[round(x,5) for x in self.pos],self.kind,self.mode,self.ref,self.width,
   self.target,self.value,round(self.deviation,4),'超' if self.outside(SI) else '内','超' if self.outside(ORDER)else '内',
   '跨线' if self.unresolved(SI)else '同侧','跨线' if self.unresolved(ORDER)else '同侧']
def load(dir):
 names=['Cfit-si.json','SliceInput.json','Slice.csv']
 for name in ('Slice.py','Inner.py','cam.json'):
  if (dir/name).is_file():names.append(name)
 hashes={n:digest(dir/n)for n in names}
 if 'cam.json'in names:
  for n,h in json.loads((dir/'cam.json').read_text()).get('inputsSha256',{}).items():
   if (dir/n).is_file()and h!=digest(dir/n):raise ValueError('生产文件与 CAM 哈希不符 '+str(dir/n))
   hashes[n]=h
 si=json.loads((dir/names[0]).read_text())
 byid={};paths=collections.defaultdict(list);targets={}
 for group in si['impedance']:
  if len(group['nets'])!=2: continue
  if Decimal(str(group['tolerancePercent']))!=SI:raise ValueError('两版须使用相同内部容差 10%')
  g=group['nets'][0][:-2]
  targets[g]=Decimal(str(group['targetOhm']))
  for j,s in enumerate(group['sections'],1):
   if 'holeMm'in s:continue
   ab=(s['a'],s['b'])
   paths[s['net']].append((Layer[s['layer']],ab,s['status'],j))
   if s['status']=='passed':continue
   if (g,j)in byid:raise ValueError('重复截面号')
   byid[g,j]=s
 data=json.loads((dir/names[1]).read_text())
 with (dir/names[2]).open(encoding='utf-8-sig')as f:rows=list(csv.reader(f))[1:]
 if len(data)!=len(rows)or len(rows)!=len(byid):raise ValueError('SI 非均匀截面清单与计算表行数不一致')
 cuts=[]
 for r,(header,electrodes,ref) in zip(rows,data):
  g,i,n,kind,lay,x,y,model,ground,width=r[:10];j=int(i)
  if any(str(a)!=str(b) for a,b in zip(r,header)):raise ValueError(('截面输入与输出不对应',r,header))
  s=byid.pop((g,j))
  ab=(s['a'],s['b']);mid=midpoint(ab)
  if s['net']!=n or Layer[s['layer']]!=lay or math.dist(mid,(float(x),float(y)))>DIRECT:
   raise ValueError('原始横切坐标或网络与输出不符')
  if model not in ('双导体','单端'):raise ValueError('未知模型')
  target=targets[g]/(2 if model=='单端' else 1)
  geom=hashlib.sha256(json.dumps([electrodes,ref],sort_keys=True).encode()).hexdigest()
  cuts.append(Cut(n,g,j,lay,mid,bearing(ab),kind,model,ground,width,target,Decimal(r[13]),Decimal(r[12]),geom))
 if any(digest(dir/n)!=hashes[n] for n in names):raise ValueError('复核期间输入改变')
 return cuts,paths,targets,hashes

old,oldpaths,ot,oh=load(args.before)
new,newpaths,nt,nh=load(args.after)
if ot!=nt:raise ValueError('两版阻抗目标不一致')
for name in ('Slice.py','Inner.py'):
 if name in oh and name in nh and oh[name]!=nh[name]:raise ValueError('求解器版本不同 '+name)
def candidates(a,b):
 if a.net!=b.net:return
 d=math.dist(a.pos,b.pos);da=angle(a.axis,b.axis)
 if a.layer==b.layer:
  if d<=DIRECT and da<=DIRECTION:return '直接' if a.mode==b.mode else '同点换模'
  if d<=NEAR and da<=NEAR_DIRECTION:return '近似' if a.mode==b.mode else '近似换模'
  if d<=LOCAL and da<=NEAR_DIRECTION:return '邻近改线'
 elif d<=LOCAL and da<=NEAR_DIRECTION:return '换层邻近'
stages=['直接','同点换模','近似','近似换模','邻近改线','换层邻近']
def match(A,B):
 pairs={};used=set()
 for n in sorted({a.net for a in A}):
  ai=[i for i,a in enumerate(A)if a.net==n];bj=[j for j,b in enumerate(B)if b.net==n]
  if not bj: continue
  choices={}
  for i in ai:
   for j in bj:
    k=candidates(A[i],B[j])
    if k:
     cost=math.dist(A[i].pos,B[j].pos)/LOCAL+.25*angle(A[i].axis,B[j].axis)/NEAR_DIRECTION
     choices[i,j]=(k,cost)
  # 包含原来达标的样本，避免多个旧点重复认领同一个新点。
  for level in stages:
   ii=[i for i in ai if i not in pairs]
   jj=[j for j in bj if j not in used]
   if not ii or not jj:break
   cost=[[choices[i,j][1]if (i,j)in choices and choices[i,j][0]==level else 1e6 for j in jj] for i in ii]
   u,v=linear_sum_assignment(cost)
   for m,l in zip(u,v):
    if cost[m][l]>=1e6:continue
    i,j=ii[m],jj[l]
    pairs[i]=(j,level);used.add(j)
 if len(used)!=len(pairs):raise ValueError('对应点重复')
 return pairs
pairs=match(old,new)
reverse={j:(i,level)for i,(j,level)in pairs.items()}
def bifurcation(a,origin,paths):
 # 原端点对应到两段首尾相接的新线，可直接识别中途增设的折点。
 start,end=next(ab for l,ab,status,q in origin[a.net]if q==a.seq)
 edges=[(i,o,u)for l,ab,status,i in paths[a.net]if l==a.layer for o,u in (ab,ab[::-1])]
 for i,o,u in edges:
  if math.dist(o,start)>DIRECT:continue
  for j,p,v in edges:
   if j!=i and math.dist(u,p)<=DIRECT and math.dist(v,end)<=DIRECT:
    return [i,j]
 return []
related={}
for A,B,idx,origin,target in [(old,new,pairs,oldpaths,newpaths),(new,old,reverse,newpaths,oldpaths)]:
 for i,a in enumerate(A):
  if i in idx:continue
  branches=bifurcation(a,origin,target)
  if branches:
   related[id(a)]=('拆成两段',','.join(map(str,branches)))
   for b in B:
    if a.net==b.net and b.seq in branches:related[id(b)]=('两段对应一段',str(a.seq))
def closest(a,paths):
 routes=[(point_segment(a.pos,ab),l,status,seq,angle(a.axis,bearing(ab)))for l,ab,status,seq in paths[a.net]]
 same=min((q for q in routes if q[1]==a.layer),default=None)
 other=min((q for q in routes if q[1]!=a.layer),default=None)
 if id(a)in related:k=related[id(a)][0]
 elif same and same[0]<=DIRECT and same[2]=='passed' and same[4]<=DIRECTION:k='改为均匀段'
 elif same and same[0]<=NEAR:k='同层重分段'
 elif same and same[0]<=LOCAL:k='改线无同点'
 elif other and other[0]<=LOCAL:k='异层线在附近'
 else:k='原处截面消失'
 return k,same,other
def compare(a,b,kind,paths):
 why,same,other=closest(a,paths)
 matched=kind if b else why
 if b:
  d=round(math.dist(a.pos,b.pos),6);da=round(angle(a.axis,b.axis),4)
  delta=round(abs(b.deviation)-abs(a.deviation),4)
  same_model='相同' if a.mode==b.mode else '不同'
  same_geometry='相同' if a.geometry==b.geometry else '不同'
 else:d=da=delta=same_model=same_geometry=''
 return [a.group,a.net,matched,*a.detail(),*(b.detail()if b else ['']*len(a.detail())),d,da,same_model,same_geometry,delta,
         round(same[0],6)if same else '',same[3]if same else '',round(other[0],6)if other else '',other[1]if other else '',
         related[id(a)][1]if id(a)in related and not b else '']
def forward(i):
 a=old[i]
 if i not in pairs:return compare(a,None,'',newpaths)
 j,k=pairs[i]
 return compare(a,new[j],k,newpaths)
def inverse(j):
 b=new[j]
 if j not in reverse:return compare(b,None,'',oldpaths)
 i,k=reverse[j]
 return compare(b,old[i],k,oldpaths)

def cols(tag):
 return ' '.join(tag+s for s in '原始序号 层 Xmm Ymm 类别 模型 地面 本线宽mm 目标Ω 细估Ω 偏差% 内部10% 对照20% 粗细对10% 粗细对20%'.split())
def labels(a,b):
 return '组 网络 几何匹配 '+cols(a)+' '+cols(b)+' 中点距mm 轴向差度 模型是否相同 截面输入是否相同 绝对偏差变化百分点 对版同层线段最小距离mm 对版最近同层原始序号 对版异层最小距离mm 对版最近异层 对版关联分段号'
full=[forward(i) for i in range(len(old))]
orig=[r for r,a in zip(full,old)if a.outside(SI)]
actual=[inverse(j)for j,b in enumerate(new)if b.outside(SI)]
if any(len(r)!=len(labels('基线','本版').split())for r in full+actual):raise ValueError('表头列不匹配')
output('SliceBaseline.csv',labels('基线','本版'),orig)
output('SliceForward.csv',labels('基线','本版'),full)
output('SliceCurrent.csv',labels('本版','基线'),actual)
def count(data):
 return dict(collections.Counter(data))
def profile(cuts,t):
 outside=[x for x in cuts if x.outside(t)]
 return dict(count=len(outside),categories=count(q.kind for q in outside),
             groups=count(q.group for q in outside),coarseFineDisagree=sum(q.unresolved(t)for q in cuts))
def flows(A,B,lookup,targetPaths,t):
 levels=collections.defaultdict(lambda:[0,0,0])
 for i,a in enumerate(A):
  if not a.outside(t):continue
  if i not in lookup:
   levels[closest(a,targetPaths)[0]][2]+=1
   continue
  j,k=lookup[i]
  levels[k][0 if B[j].outside(t)else 1]+=1
 summary={k:dict(outside=y[0],inside=y[1],noPair=y[2])for k,y in levels.items()}
 sums={p:sum(y[p]for y in summary.values())for p in ('outside','inside','noPair')}
 return dict(groups=summary,totals=sums)
def breakdown(t):
 report=dict(baseline=profile(old,t),current=profile(new,t),
             forward=flows(old,new,pairs,newpaths,t),reverse=flows(new,old,reverse,oldpaths,t))
 before=report['forward']['totals'];after=report['reverse']['totals']
 if before['outside']!=after['outside'] or sum(before.values())!=report['baseline']['count'] or sum(after.values())!=report['current']['count']:
  raise ValueError('双向核对失败')
 return report
A=breakdown(SI);B=breakdown(ORDER)
def tag(folder,hashes):
 name=next((Path(n).stem.removesuffix('-Gerber')for n in hashes if n.endswith('-Gerber.zip')),None)
 if name:return name
 version=list(folder.glob('C*-cam.json'))
 return version[0].stem.removesuffix('-cam') if len(version)==1 else folder.name
v0,v1=tag(args.before,oh),tag(args.after,nh)
fingerprint=dict(baseline=oh,current=nh)
stats=dict(inputSha256=fingerprint,baselineCuts=len(old),currentCuts=len(new),targetsOhm={k:float(x)for k,x in ot.items()},
           pairs=len(pairs),baselineUnpaired=len(old)-len(pairs),currentUnpaired=len(new)-len(pairs),
           geometricMatching=dict(directMm=DIRECT,directDirectionDeg=DIRECTION,nearMm=NEAR,localMm=LOCAL,localDirectionDeg=NEAR_DIRECTION),
           internal10=A,comparison20=B)
(args.out/'SliceSummary.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False)+'\n')
def entry(g):
 aa=[a for a in old if a.group==g];bb=[a for a in new if a.group==g]
 return [g,ot[g],len(aa),len(bb),*[sum(c.outside(t)for c in data)for t in (SI,ORDER)for data in (aa,bb)],
         *[sum(x.outside(SI)and x.kind==k for x in bb)for k in ('线身','宽度变化','焊盘或孔区')]]
bygroup=[entry(g)for g in ot]
output('SliceGroups.csv','组 差分目标Ω 基线截面 本版截面 基线超10% 本版超10% 基线超20% 本版超20% 本版线身超10% 本版宽度变化超10% 本版焊盘或孔区超10%',bygroup)
ix=[j for j,b in enumerate(new) if b.outside(SI)and
    (j not in reverse or not old[reverse[j][0]].outside(SI) or b.outside(ORDER)and not old[reverse[j][0]].outside(ORDER))]
ix.sort(key=lambda j:-abs(new[j].deviation))
output('SliceChanges.csv',labels('本版','基线'),[inverse(j)for j in ix])
md=[f'# {v0} 至 {v1} 的局部阻抗截面对照','',
 f"基线共 {len(old)} 个截面，本版 {len(new)} 个。由网络、层、坐标和线段轴向建立 {len(pairs)} 组一对一关系。未配对的基线截面 {len(old)-len(pairs)} 个、本版截面 {len(new)-len(pairs)} 个。换层、改线和模型变化单列，未配对项不计为改善。",'',
 '| 判据 | 基线超限 | 本版超限 | 配对两版均超限 | 配对由超到内 | 配对由内到超 | 基线超限未配对 | 本版超限未配对 |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for title,z in [('内部 ±10%',A),('工艺对照 ±20%',B)]:
 u=z['forward']['totals'];v=z['reverse']['totals']
 md.append(f"| {title} | {z['baseline']['count']} | {z['current']['count']} | {u['outside']} | {u['inside']} | {v['inside']} | {u['noPair']} | {v['noPair']} |")
md+=['','上表汇总包含邻近配对。能直接对照的同层、同模型、同横切位置数据只看下表的“直接”行。','',
 f"## 基线 {A['baseline']['count']} 个内部超限截面的去向",'',
 '| 几何对应 | 基线超限 | 本版仍超 | 本版在范围内 | 无一对一对应 |',
 '| --- | ---: | ---: | ---: | ---: |']
for k,y in sorted(A['forward']['groups'].items(),key=lambda q:-sum(q[1].values())):
 md.append(f"| {k} | {sum(y.values())} | {y['outside']} | {y['inside']} | {y['noPair']} |")
md+=['','## 本版超限分布','',
 '| 类别 | 内部 ±10% | 对照 ±20% |','| --- | ---: | ---: |']
for k in ('线身','宽度变化','焊盘或孔区'):
 md.append(f"| {k} | {A['current']['categories'].get(k,0)} | {B['current']['categories'].get(k,0)} |")
md+=['',f"本版有 {A['current']['coarseFineDisagree']} 个截面的粗细网格值分别落在 ±10% 界线两侧，±20% 对应 {B['current']['coarseFineDisagree']} 个。统计统一使用细网格，跨线项应加密复算。"]
if ix:
 md+=['','## 需要优先复看的变化','',
 '优先列出由范围内转超限、由超 ±10% 发展到超 ±20% 或无法一对一配对的本版超限截面，按本版绝对偏差排序。完整记录见 `SliceChanges.csv`。','',
 '| 网络 | 本版序号 | 层 | 横切中心 mm | 几何对应 | 基线偏差 | 本版偏差 |',
 '| --- | ---: | --- | --- | --- | ---: | ---: |']
 for j in ix[:12]:
  b=new[j];x,y=b.pos;row=inverse(j);k=row[2]
  oldvalue=f"{old[reverse[j][0]].deviation:+.2f}%"if j in reverse else '未配对'
  md.append(f"| {b.net} | {b.seq} | {b.layer} | {x:.5f}, {y:.5f} | {k} | {oldvalue} | {b.deviation:+.2f}% |")
md+=['','## 如何复查','',
 '- 从每版 `Cfit-si.json` 读取截面端点及每组目标，核对 `SliceInput.json` 和 `Slice.csv` 的横切位置、网络、层和输入字段。双导体按 90 Ω 或 100 Ω，单端用相应目标的一半。逐点比较细网格估算值，不调整原容差。',
 '- 先对全部截面按同网匹配，保留 P、N 极性。直接对应要求同层、同模型、中点距离不超过 0.00002 mm、无方向轴夹角不超过 0.01°。该距离只吸收坐标取整。“直接”允许宽度、地铜和邻线改变，截面输入是否相同另列。',
 '- 同层近似取中点距离不超过 0.15 mm，邻近改线和换层邻近取不超过 0.30 mm，方向差均不超过 30°。两个搜索距离分别为过孔半径和直径，仅作位置检索。模型变化单列。按直接、同点换模、近似、近似换模、邻近改线、换层邻近依次配对。每级先尽量增加对应数量，再最小化各对的距离除以 0.30 mm 与夹角除以 120° 之和。每个样点至多使用一次。',
 '- 未匹配时核对同网线段的端点。新线恰由两段接续原端点时列出关联号。其他情况记录最近同层和异层段距离。“原处截面消失”仅代表同网线段离该点超过 0.30 mm，不能推断网络消失或阻抗已达标。',
 '- `SliceBaseline.csv` 从基线内部超限点查本版，`SliceForward.csv` 覆盖所有基线点。`SliceCurrent.csv` 与 `SliceChanges.csv` 从本版查基线。绝对偏差变化均为后列版本减前列版本。分组及输入摘要见 `SliceGroups.csv` 与 `SliceSummary.json`。',
 '- 此处复核的是已有二维截面估算及其对应关系。原生均匀段、过孔纵向结构及焊接后的接插件未加入截面计数。局部截面超限不等于整线阻抗或板厂阻抗条超限，不能替代三维建模、TDR 或眼图测试。','']
(args.out/'SliceComparison.md').write_text('\n'.join(md))
print(json.dumps(dict(cuts=[len(old),len(new)],paired=len(pairs),internal10=[A['baseline']['count'],A['current']['count']],comparison20=[B['baseline']['count'],B['current']['count']],baselineFlows=A['forward']),ensure_ascii=False))
