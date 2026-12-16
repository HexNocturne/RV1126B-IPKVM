#!/usr/bin/env python3
"""C16 DC positive copper only, linear triangular sheet FEM and plated barrels."""
import argparse, json, runpy, hashlib
from pathlib import Path
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
import shapely as sh
from shapely.geometry import Point, Polygon, box
import triangle
from gerbonara.ipc356 import Netlist
from gerbonara.utils import MM

layers=['.gtl','.g1','.g2','.g3','.g4','.gbl']
t=np.array([.035,.0152,.0152,.0152,.0152,.035])
dielectric=np.array([.0994,.55,.1088,.55,.0994])
z=np.r_[0.,np.cumsum(dielectric + (t[:-1]+t[1:])/2)]
T=60.
rho=.01724*(1+.00393*(T-20)) # mOhm mm
wall=.020
resolution=[.20,.10,.05]
a=argparse.ArgumentParser(description=__doc__)
a.add_argument('gerber',type=Path)
a.add_argument('ipc',type=Path)
a.add_argument('si',type=Path)
a.add_argument('output',type=Path)
a.add_argument('--dfm',type=Path,default=Path.home()/'.codex/skills/jlc-pcb-cli/scripts/production-dfm.py')
args=a.parse_args()
if args.output.suffix.lower()!='.json': a.error('output must be a JSON file')
power=next(r for r in json.loads(args.si.read_text())['power'] if r['net']=='ETH_3V3')
def ref(r):return r['ref']+'.'+r['pin']
cases={
 'SYS_5V':('L5.2',{'J1.A'+str(i):.25 for i in range(117,121)}),
 'ETH_3V3':(ref(power['sources'][0]),{ref(r):r['currentA'] for r in power['loads']}),
 'VIN':('D4.1',{'U14.3':1.}),
 'BARREL':('J7.1',{'D4.2':1.}),
}
if power['temperatureC']!=T or power['viaPlatingMm']!=wall:raise ValueError('Check power model parameters')
pads={}
for record in Netlist.from_string(args.ipc.read_text(encoding='utf-8-sig'),filename=args.ipc).test_records:
 if record.net_name in cases and record.ref_des:
  pads[record.ref_des+'.'+str(record.pin)]=(record.net_name,record.access_layer,record.unit.convert_to(MM,record.x),record.unit.convert_to(MM,record.y))
C={k:[] for k in cases}
H={k:[] for k in cases}
def capture(ext,islands):
 for geom,nets in islands:
  if len(nets)==1 and nets[0] in cases:C[nets[0]].append((layers.index(ext),geom))
def barrel(q,circle,ls,nets):
 if len(nets)==1 and nets[0] in cases and not any(q.equals(h) for h,_ in H[nets[0]]):
  H[nets[0]].append((q,sorted(layers.index(k) for k in ls)))
dfm=runpy.run_path(str(args.dfm))
cam=dfm['run'](args.gerber,args.ipc,expected_layers=6,inspect_copper=capture,inspect_barrel=barrel)
if cam['status']!='passed':raise ValueError(('CAM not clean',cam['issues'][:4]))
print('CAM extraction passed',flush=True)

def triangulate(g,step):
 points=[];edges=[];holes=[]
 for k,ring in enumerate([g.exterior,*g.interiors]):
  if k:
   seed=Polygon(ring).representative_point()
   holes.append((seed.x,seed.y))
  first=len(points);points.extend(list(ring.coords)[:-1])
  edges.extend((i,i+1 if i+1<len(points) else first) for i in range(first,len(points)))
 opts=dict(vertices=np.array(points),segments=np.array(edges,dtype=np.int32))
 if holes:opts['holes']=np.array(holes)
 mesh=triangle.triangulate(opts,'pq20a%.9fQ'%(step*step/2))
 pts=mesh['vertices'];tri=mesh['triangles']
 v=pts[tri]
 a,b=v[:,1]-v[:,0],v[:,2]-v[:,0]
 area=np.abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])/2
 if min(area)<=0 or abs(sum(area)-g.area)>1e-6:raise ValueError('bad mesh')
 return pts,tri,v,area

def solve(net,step):
 source,loads=cases[net]
 index={name:i for i,name in enumerate([source,*loads])}
 terminals={l:[] for l in range(6)}
 for name,id_ in index.items():
  n,l,x,y=pads[name]
  if n!=net:raise ValueError(('wrong terminal',name,n))
  if name=='J7.1':continue
  if l!=1:raise ValueError(('unexpected terminal layer',name,l))
  terminals[0].append((box(x-.06,y-.06,x+.06,y+.06),id_))
 links=[]
 n=len(index)
 for q,ls in H[net]:
  prev=None
  for l in ls:
   node=0 if l==0 and source=='J7.1' and q.covers(Point(*pads[source][2:])) else n
   n+=int(node==n)
   terminals[l].append((q,node))
   if prev is not None:
    dz=z[l]-z[prev]
    links.append((last,node,q.length*wall/(rho*dz)))
   last,prev=node,l
 ports=n
 I=[];J=[];G=[]
 for i,j,g in links:
  I.append(np.array([i]));J.append(np.array([j]));G.append(np.array([g]))
 num_tri=0;seen=set();old_area=0.;mesh_area=0.
 for layer,original in C[net]:
  g=original
  contacts=[]
  for q,port in terminals[layer]:
   if g.distance(q)<.0001:
    contacts.append((q,port))
    if port<len(index) and not(port==0 and source=='J7.1'):
     if not g.covers(q):raise ValueError(('electrode outside',net,port))
     g=g.difference(q)
  if not contacts:raise ValueError(('floating copper',net,layer,g.bounds))
  old_area+=g.area
  g=g.simplify(.0005,preserve_topology=True)
  mesh_area+=g.area
  pts,tris,coords,area=triangulate(g,step)
  num_tri+=len(tris)
  labels=np.full(len(pts),-1,dtype=int)
  points=sh.points(pts)
  for q,port in contacts:
   hit=sh.dwithin(points,q.boundary,.00065)
   if np.sum(hit)<3 or np.any(labels[hit]!=-1):raise ValueError(('contact error',port,int(np.sum(hit))))
   labels[hit]=port
   seen.add(port)
  missing=labels<0;count=int(missing.sum())
  labels[missing]=np.arange(n,n+count);n+=count
  for k in range(3):
   i,j=(k+1)%3,(k+2)%3
   a=coords[:,i]-coords[:,k];b=coords[:,j]-coords[:,k]
   I.append(labels[tris[:,i]]);J.append(labels[tris[:,j]])
   G.append((a*b).sum(axis=1)*t[layer]/(4*area*rho))
 if len(seen)!=ports:raise ValueError(('missing terminals',net,ports,seen))
 i,j,g=map(np.concatenate,[I,J,G])
 W=sp.coo_matrix((g,(i,j)),shape=(n,n)).tocsr()
 W=W+W.T
 A=sp.diags(W.sum(axis=1).A1)-W
 currents=np.zeros(n)
 for name,current in loads.items():currents[index[name]]=current
 currents[0]=-sum(loads.values())
 volt=np.r_[0.,spsolve(A[1:,1:].tocsc(),currents[1:])]
 err=float(np.max(abs(A@volt-currents)))
 if not np.isfinite(err) or err>1e-7:raise ValueError(('KCL',err))
 drops={name:round(float(volt[index[name]]),7) for name in loads}
 loss=float(np.sum(currents*volt))
 mismatch=abs(loss-float(np.sum(g*(volt[i]-volt[j])**2)))
 if mismatch>1e-6:raise ValueError(('energy imbalance mW',mismatch))
 return dict(meshScaleMm=step,nodes=n,triangles=num_tri,barrels=len(H[net]),kclMaxA=err,energyResidualMw=mismatch,
             areaChangePct=round(100*(mesh_area/old_area-1),6),loadDropMv=drops,
             maxDropMv=max(drops.values()),lossMw=round(loss,7))

result=dict(sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in [('gerber',args.gerber),('ipc',args.ipc),('si',args.si)]},
            temperatureC=T,wallMm=wall,layerCopperMm=t.tolist(),layerCentersMm=z.tolist(),rhoMilliOhmMm=rho,rails={})
for net,(source,loads) in cases.items():
 rows=[]
 for step in resolution:
  row=solve(net,step);rows.append(row)
  print(net,step,row['nodes'],row['maxDropMv'],flush=True)
 diff=max(abs(v-rows[-2]['loadDropMv'][key]) for key,v in rows[-1]['loadDropMv'].items())
 result['rails'][net]=dict(source=source,loadsA=loads,refinements=rows,
                           maxLastChangeMv=round(diff,7),maxLastChangePctOfPeak=round(100*diff/rows[-1]['maxDropMv'],5))
args.output.write_text(json.dumps(result,indent=2)+'\n')
report=['# C16 正端铜箔直流压降','',
        '用最终输入的 Gerber 铜层、钻孔和 IPC-D-356 测试点重新构建网络。下列各行独立施加负载，未列支路电流取零。压降为指定源点至最远负载的电位差。','',
        '|网络|起点|总负载 A|网格 0.20 mm|0.10 mm|0.05 mm|末两档最大差 / 细网格峰值|细网格铜耗 mW|',
        '|---|---|---|---|---|---|---|---|']
for name,spec in result['rails'].items():
 r=spec['refinements']
 report.append('|'+ '|'.join([name,spec['source'],f"{sum(spec['loadsA'].values()):.4f}",
                *(f"{v['maxDropMv']:.3f} mV" for v in r),
                f"{spec['maxLastChangePctOfPeak']:.3f}%",f"{r[-1]['lossMw']:.3f}"])+'|')
report+=['','|网络|负载点|负载 mA|细网格压降 mV|','|---|---|---|---|']
for name,spec in result['rails'].items():
 end=spec['refinements'][-1]
 for pin,current in spec['loadsA'].items():
  report.append(f"|{name}|{pin}|{1000*current:.1f}|{end['loadDropMv'][pin]:.3f}|")
rows=[r for rail in result['rails'].values() for r in rail['refinements']]
dsum=sum(result['rails'][n]['refinements'][-1]['maxDropMv'] for n in ['BARREL','VIN'])
report+=['',f'从 J7.1 经 D4 到 U14.3 的两段正端铜箔在 1 A 下共降约 {dsum:.3f} mV。还需加上 D4 正向压降、连接器和地回路压降。J1 四点强制均分 1 A。PHY 各脚电流来自 si.json，属于建模分配，实际分流和其他负载需实测。',
         '','## 模型及限制','',
         '- 各层用一阶三角形薄片有限元。外层铜 35 µm、内层铜 15.2 µm，介质厚度依次为 0.0994、0.55、0.1088、0.55、0.0994 mm。铜在 20 °C 下取 0.01724 mΩ·mm，温度系数 0.00393 /°C，统一按 60 °C 计算。',
         '- 同一实体镀孔在重复钻孔文件中只计一次。孔壁按实际周长乘 20 µm 镀层、相邻接触层的中心距建立串联电阻，同层孔口按等电位处理。J7.1 用顶层槽口注入，贴片端子采用 IPC 坐标中心 0.12 × 0.12 mm 等电位区域。',
         '- 三档网格以 h²/2 限制最大三角形面积。边界简化容差为 0.0005 mm。末两档最大差按各负载绝对变化的最大值除以细网格峰值计算，只描述离散化变化。',
         f"- 各档最大节点电流残差 {max(r['kclMaxA'] for r in rows):.2e} A，功率收支最大残差 {max(r['energyResidualMw'] for r in rows):.2e} mW。",
         '- 未解地回流，未计连接器接触、元件内阻、同时加载、启动瞬态、铜厚公差、自热与局部载流温升。测量前不能据此保证整板供电余量。','',
         f"输入 Gerber SHA-256 为 {result['sha256']['gerber']}。逐档数据与各输入摘要见 [{args.output.name}]({args.output.name})。"]
args.output.with_suffix('.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
