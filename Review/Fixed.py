"""Recheck C16 flags at identical locations and normals. Do not slide probes away from holes."""
from pathlib import Path
import csv,json,math,argparse,collections
import MultiSlice as m
def rows(p):return list(csv.reader(open(p,encoding='utf-8-sig')))[1:]
def extract(a):
 b=a.baseline
 si={g['nets'][0][:-2]:g for g in m.read_json(b/'Cfit-si.json')['impedance'] if len(g['nets'])==2}
 cases=[]
 for z in rows(b/'Slice.csv'):
  g=si[z[0]];z0=float(z[13])*(2 if z[7]=='单端'else 1)
  e=100*(z0/g['targetOhm']-1)
  if abs(e)>10:cases.append(('中点',z[0],int(z[1]),z[2],.5,*map(float,z[5:7]),round(e,5),z[7]))
 for z in rows(b/'MultiSlice.csv'):
  if z[18]=='1':cases.append(('四分点',z[0],int(z[1]),z[2],float(z[5]),float(z[7]),float(z[8]),float(z[16]),z[10]))
 assert len(cases)==223
 out=[]
 def collect(sample):
  for kind,g,i,n,f,x,y,old,model in cases:
   t=si[g]['sections'][i-1];assert n==t['net']
   peer,=[k for k in si[g]['nets'] if k!=n]
   (x0,y0),(x1,y1)=t['a'],t['b'];length=math.hypot(x0-x1,y0-y1);vec=((y0-y1)/length,(x1-x0)/length)
   item,err=sample((x,y),vec,t['layer'],n,peer)
   out.append(dict(**(item or {}),case=[kind,g,i,n,f,x,y,m.LAYER[t['layer']],old,model],target=si[g]['targetOhm'],error=err))
 m.extract(a,collect)
 return {'sites':out,'source':{f:m.digest(t) for f,t in [('gerber',a.gerber),('ipc',a.ipc),('si',a.si),('base',b/'Cfit-si.json'),('dfm',a.dfm)]}}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--baseline',type=Path,default=Path('Comparison/Baseline'))
 p.add_argument('--gerber',type=Path,default=Path('../Prototype/C17-Gerber.zip'))
 p.add_argument('--ipc',type=Path,default=Path('board.356'))
 p.add_argument('--si',type=Path,default=Path('Cfit-si.json'))
 p.add_argument('--dfm',type=Path,default=Path.home()/'.codex/skills/jlc-pcb-cli/scripts/production-dfm.py')
 p.add_argument('--extract',action='store_true');p.add_argument('--jobs',type=int,default=3)
 a=p.parse_args();fn=Path('FixedInput.json')
 if a.extract:m.write_json(fn,extract(a))
 data=m.read_json(fn)
 for i,t in [('gerber',a.gerber),('ipc',a.ipc),('si',a.si),('base',a.baseline/'Cfit-si.json')]:assert data['source'][i]==m.digest(t)
 v=m.run_fields(data,Path('.'),a.jobs)
 out=[];summary=collections.defaultdict(collections.Counter)
 for s in data['sites']:
  z=s['case'];cat='中点超10'if z[0]=='中点' else '四分点超20'
  new=err=mod='';status=s['error']
  if not status:
   e=s['electric'];value=v[m.model_key(e)];assert isinstance(value,list)
   paired=any(i[2]<0 for i in e[1])
   mod='双导体'if paired else '单端'
   new=value[1];err=round(100*(new*(1 if paired else 2)/s['target']-1),5)
   status='可定位'
  for name in [cat]+(['中点超20']if z[0]=='中点'and abs(z[8])>20 else []):
   test=10 if name=='中点超10'else 20
   summary[name][('仍超'if abs(err)>test else '范围内')if status=='可定位'else status]+=1
  out.append([*z,status,mod,new,err])
 m.write_csv(Path('Fixed.csv'),'C16类别 组 原段号 网络 原比例 Xmm Ymm 层 C16原偏差百分比 原模型 C17原位状态 C17原位模型 C17局部欧姆 C17偏差百分比',out)
 m.write_json(Path('Fixed.json'),dict(summary));print(dict(summary))
if __name__=='__main__':main()
