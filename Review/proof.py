"""Run inside Review. Reconcile native sections to their local evidence by group, network and index."""
from pathlib import Path
import csv,json,math,hashlib,collections
def rows(f):return list(csv.reader(open(f,encoding='utf-8-sig')))[1:]
def keys(f):
 a=rows(f);d={(q[0],int(q[1])):q for q in a};assert len(d)==len(a)
 return d
g=json.load(open('Cfit-si.json'))['impedance']
e=keys('Evidence.csv');m=keys('Modes.csv');a=keys('Mixed.csv');z=keys('StackCheck.csv');c=keys('Cell.csv')
lines=[];seen=set();labels=[]
for group in g:
 if len(group['nets'])!=2:continue
 name=group['nets'][0][:-2];t=collections.Counter()
 for i,q in enumerate(group['sections'],1):
  k=name,i;t['n']+=1
  if q['status']=='passed':t['p']+=1;assert k not in e;continue
  assert k in e and k not in seen and k in c and q['net']==c[k][2]==e[k][2]
  seen.add(k)
  assert all(math.isfinite(float(b))for b in c[k][6:]) and float(c[k][8])>0
  if 'holeMm'in q:
   assert k not in m and k not in z
   assert math.dist([q['x'],q['y']],list(map(float,e[k][3:5])))<.00002
   t['v']+=1;continue
  point=[(x+y)/2 for x,y in zip(q['a'],q['b'])]
  assert k in m and k in z and q['net']==m[k][2]==z[k][2]
  for d in (m[k][4:6],z[k][3:5],e[k][3:5]):assert math.dist(point,list(map(float,d)))<.00002
  if q.get('reason','').startswith('unequal-width'):assert k in a;t['u']+=1
  t['d' if m[k][6]=='双导体'else 's']+=1
  assert len(m[k])==15 and all(math.isfinite(float(x))for x in m[k][7:] if x)
  assert math.isclose(float(z[k][7]),float(e[k][11]),abs_tol=.0002)
  target=group['targetOhm'];t['lo']+=int(z[k][10]);t['hi']+=int(z[k][11])
  t['mode']+=int(abs(float(m[k][9])/target-1)>.10)
  if m[k][6]=='双导体':
   assert len(m[k][-1]);t['cmax']=max(t['cmax'],abs(float(m[k][-1])))
 assert t['p']+t['d']+t['s']+t['v']==t['n']
 lines.append([name,*[t[x]for x in 'n p d s v u lo hi mode cmax'.split()],0])
assert len(lines)==35 and seen==e.keys()==c.keys()and set(m)==set(z)
assert sum(q[6]for q in lines)==len(a)
with open('Coverage35.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('组 原生总项 原生通过 扩窗双导体 扩窗单线代理 换层三维静电 其中原生不等宽 原口径超10% 外铜40.64超10% 扩窗模型超10% 最大局部Scd绝对值 未提供补充数据'.split())
 w.writerows(lines)
print(len(lines),list(map(sum,zip(*(q[1:-2]for q in lines)))))
