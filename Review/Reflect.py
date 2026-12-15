import json,csv,collections,math
def pt(l,xy):return (l,*map(lambda v:round(v,4),xy))
def graph(z):
 g=collections.defaultdict(list)
 def add(a,b,id):g[a].append((b,id,1));g[b].append((a,id,-1))
 for s in z['segments']:add(pt(s['layer'],s['a']),pt(s['layer'],s['b']),s['id'])
 for u in z['vias']:add(pt(1,u),pt(2,u),pt(0,u))
 return g
from pathlib import Path
import numpy as np,sys
# python Reflect.py [Review] [csv_out]
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
def tab(f):return list(csv.reader(open(base/f,encoding='utf-8-sig')))[1:]
N=json.load(open(base/'Cfit-routes.json'))['nets']
states={q['nets'][0][:-2]:q['status']for q in json.load(open(base/'Cfit-si.json'))['impedance'] if len(q['nets'])==2 and not q['nets'][0].startswith('S')}
pads={(x[0]+'.'+x[1]):(x[3],float(x[5]),float(x[6]))for x in tab('../Assembly/Pinmap.csv')}
local=collections.defaultdict(list);holes={}
for x in tab('Local.csv'):local[x[3]].append((float(x[6]),float(x[8])/2))
for x in tab('Via3D.csv'):
 if not x[0].startswith('S'):holes[pt(0,map(float,x[1:3]))]=(x[0],float(x[4]),float(x[6]))
freq=np.arange(801)*50.;w=2*np.pi*freq*1e6
used=set()
def cascade(M,a,b,c,d):
 A,B,C,D=M
 return A*a+B*c,A*b+B*d,C*a+D*c,C*b+D*d
def simulate(n,connector,Z):
 g=graph(N[n])
 def pin(a):
  dist,k=min((math.dist(a[1:],p[1:]),k) for k,p in pads.items() if p[0]==n)
  assert dist<.001,(n,dist)
  return k
 ends={pin(k):k for k in g if len(g[k])==1}
 first={'B':'U5','C':'U5','AUX':'U7','USB':'J1'}.get(n[:-2],{'MDI':'U1','CSI':'J2','CAM':'U6'}.get(n[:3],'U7' if n.startswith('TM') else 'U8' if n.startswith('DP') else 'J9'))
 start=next(k for k in ends if k.startswith(first+'.'))
 end=next(k for k in ends if k!=start and (not connector or k.startswith('J9.'+connector)))
 extra=collections.defaultdict(float)
 for z in tab('../Assembly/Pinmap.csv'):
  if z[3]!=n:continue
  x,y,dx,dy=map(float,z[5:9]);a=min(g,key=lambda p:math.dist((x,y),p[1:]))
  assert math.dist((x,y),a[1:])<.001
  # Differential arm. First-order incremental land capacitance above the line already present.
  width=.157 if n in ("C_N","C_P")else .166 if Z==45 else .134
  area=(dx*dy if not z[9] else np.pi*(dx*dx-float(z[9])**2)/4)
  stem=0
  for b,_,_ in g[a]:
   vx=abs(a[1]-b[1]);vy=abs(a[2]-b[2]);length=np.hypot(vx,vy)
   if length>0:stem+=width*min(length,dx*.5*length/max(vx,1e-9),dy*.5*length/max(vy,1e-9))
  extra[a]+=max(0,area-stem)*.008854*4.1/.0994
 def walk(a,last=None):
  Y=1j*w*extra[a]*scale*1e-12
  if a==ends[end]:return True,(1,0,Y,1)
  through=False;main=(1,0,0,1)
  for b,key,sign in g[a]:
   if b==last:continue
   found,m=walk(b,a)
   used.add(key)
   if key in holes:
    name,L,C=holes[key];assert n==name
    s=1j*w*L*1e-9/2;y=1j*w*C*1e-12
    aa,bb,cc,dd=1+s*y,2*s+s*s*y,y,1+s*y
   else:
    aa,bb,cc,dd=1,0,0,1
    for l,z in local[key][::sign]:
     th=w*l*(5.990714 if Z==45 else 5.967584)*1e-12;u=np.cos(th);v=1j*np.sin(th)
     aa,bb,cc,dd=cascade((aa,bb,cc,dd),u,z*v,v/z,u)
   r=cascade((aa,bb,cc,dd),*m)
   if found:main=r;through=True
   else:Y+=r[2]/r[0]
  return through,cascade((1,0,Y,1),*main)
 seen,(a,b,c,d)=walk(ends[start]);assert seen
 den=a+b/Z+c*Z+d
 q=(a+b/Z-c*Z-d)/den;v=2/den
 assert np.max(abs(abs(q)**2+abs(v)**2-1))<1e-7
 return start+'→'+end,q,v,(d+b/Z-c*Z-a)/den

# Gaussian incident step, 50 MHz grid, zero padding to 5 ps resolution.
def tdr(F,rise,Z):
 sigma=rise/2.563103
 window=np.exp(-.5*(w*1e-12*sigma)**2-1j*w*1e-12*2002.5)
 rho=np.cumsum(np.fft.irfft(F*window,n=4000))
 assert abs(rho[-1])<1e-6 and abs(rho[0])<1e-4
 arg=np.argmax(abs(rho[:1201]))
 imp=2*Z*(1+rho[:1201])/(1-rho[:1201])
 return round(min(imp),4),round(max(imp),4),round(100*max(abs(imp/(2*Z)-1)),4),5*arg-2000
with open(sys.argv[2] if len(sys.argv)>2 else base/'Reflect.csv','w',encoding='utf-8-sig')as file:
 t=csv.writer(file);t.writerow('组 触点 起点到终点 方向 假设焊盘系数 10至90ps 目标Ω 最低Ω 最高Ω 最大偏差百分数 最大反射时刻ps 2700MHz内最差回损dB'.split())
 for scale in [.5,1,1.5]:
  for k in states:
   Z=45 if k in ('C','B','USB')else 50
   for j in ('AB' if k=='C' else ['']):
    n,p,f,r=simulate(k+'_P',j,Z);m,q,g,s=simulate(k+'_N',j,Z)
    F=(p+q)/2;R=(r+s)/2
    for direct,S in [('正',F),('反',R)]:
     for rise in [50,100,200]:
      t.writerow([k,j,n+' / '+m,direct,scale,rise,Z*2,*tdr(S,rise,Z),round(-20*math.log10(max(abs(S[:55]))),4)])
assert used==set(local)|set(holes)
