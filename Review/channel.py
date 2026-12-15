"""Lossless board sensitivity study. No vendor component S-parameters. Run from Review."""
from pathlib import Path
import numpy as np,math,json,csv,collections,functools
from shapely.geometry import LineString
from Slice import solve
from Inner import inner
root=Path(__file__).resolve().parent
N=json.load(open(root/'Cfit-routes.json'))['nets']
def tab(f):return list(csv.reader(open(f,encoding='utf-8-sig')))[1:]
vias={(q[0],round(float(q[1]),3),round(float(q[2]),3)):(float(q[4]),float(q[6]))for q in tab(root/'Via3D.csv')}
pads={q[0]+'.'+q[1]:tuple(map(float,q[5:9]))for q in tab(root.parent/'Assembly/Pinmap.csv')}
@functools.lru_cache(None)
def curve(l,w):
 fn=inner if l==16 else solve
 grid=[.15,.175,.20,.23,.26,.3,.34,.4,.47,.58,.75,1,1.4,2,3]
 return grid,[fn(((-d/2-w,-d/2,.5),(d/2,d/2+w,-.5)),((-4,4),),10)[0]for d in grid]
@functools.lru_cache(None)
def path(n,src):
 net=N[n];q=list(net['segments']);v=list(net['vias']);start=next(k for k in net['pins']if k.startswith(src+'.'))
 end=next(k for k in net['pins']if k!=start)
 x,y,W,H=pads[start];pt=x,y;l=1;stages=[('pad',W*H)];length=0
 peer=N[n[:-1]+('N'if n.endswith('P')else 'P')]
 while q:
  item=next((s for s in q if s['layer']==l and min(math.dist(pt,s[i]) for i in 'ab')<.001),None)
  if item is None:
   via=next(a for a in v if math.dist(pt,a)<.001);v.remove(via)
   stages.append(('via',vias[n,round(pt[0],3),round(pt[1],3)]))
   l=next(i for i in net['layers']if i!=l);continue
  q.remove(item)
  endpt=item['a'] if math.dist(pt,item['b'])<.001 else item['b']
  geo=LineString([pt,endpt]);length+=geo.length
  w=round(item['widthMm'],3)
  gaps=[geo.interpolate(.5,normalized=True).distance(LineString([z['a'],z['b']]))-(w+z['widthMm'])/2 for z in peer['segments']if z['layer']==l]
  Z=np.interp(min(gaps,default=3),*curve(l,w))
  stages.append(('line',(geo.length,Z,6.99 if l==16 else 5.99)))
  pt=endpt
 x,y,W,H=pads[end];assert not v and math.dist(pt,(x,y))<.001
 stages.append(('pad',W*H))
 return stages,length
freq=np.arange(801)*50.;w=2*np.pi*freq*1e6
def cascade(M,a,b,c,d):
 A,B,C,D=M
 return A*a+B*c,A*b+B*d,C*a+D*c,C*b+D*d
def solvearm(parts,scale):
 M=(1,0,0,1);Z=45
 for kind,val in parts:
  if kind=='line':
   L,z,prop=val;z*=.5;phase=w*L*prop*1e-12
   U=np.cos(phase);V=1j*np.sin(phase);M=cascade(M,U,z*V,V/z,U)
  elif kind=='via':
   nH,pF=val;x=1j*w*nH*1e-9/2;y=1j*w*pF*1e-12
   M=cascade(M,1+x*y,2*x+x*x*y,y,1+x*y)
  else:
   M=cascade(M,1,0,1j*w*scale*val*.008854*4.1/.0994*1e-12,1)
 a,b,c,d=M;den=a+b/Z+c*Z+d
 return np.array([(a+b/Z-c*Z-d)/den,(d+b/Z-c*Z-a)/den])
def tdr(F,rise):
 sigma=rise/2.563103
 rho=np.cumsum(np.fft.irfft(F*np.exp(-.5*(w*1e-12*sigma)**2-1j*w*1e-12*2002.5),n=4000))[:1201]
 z=90*(1+rho)/(1-rho)
 return round(min(z),3),round(max(z),3),round(max(abs(z/90-1))*100,3)
paths={'B TX':'SOT SIT SBT','B RX':'SIR SBR','C POL0 TX':'SOT SIT SCT TXA','C POL0 RX':'SIR SCR RXB','C POL1 TX':'SOT SIT SCT TXB','C POL1 RX':'SIR SCR RXA'}
with open(root/'Channels.csv','w',encoding='utf-8-sig')as file:
 out=csv.writer(file);out.writerow('路径 分段 P线mm N线mm 差mm 每臂孔 焊盘系数 激励端 边沿ps 最低Ω 最高Ω 最大偏差%'.split())
 for name,series in paths.items():
  arms=[]
  for z in 'PN':
   parts=[];L=0
   for k in series.split():
    t,d=path(k+'_'+z,{'SOT':'J1','SIR':'J1','SIT':'C76' if z=='P' else 'C77'}.get(k,'U15' if k.startswith('S')else 'U8'))
    parts.extend(t);L+=d
   arms.append((parts,L))
  pl,nl=[t[1]for t in arms];nv=sum(t[0]=='via' for t in arms[0][0])
  for scale in [0,.5,1]:
   for source,S in zip(['核心板','接口'],sum(solvearm(t,scale)for t,d in arms)/2):
    for rise in [50,100,200]:
     out.writerow([name,series,round(pl,5),round(nl,5),round(abs(pl-nl),5),nv,scale,source,rise,*tdr(S,rise)])
