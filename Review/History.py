"""Regenerate from Review. Keep the original C15 reference and compare identical cases with C16, too."""
from pathlib import Path
import json,csv,collections
base=Path('Comparison/Baseline')
def rd(f):return list(csv.reader(open(f,encoding='utf-8-sig')))[1:]
stat={};details=[]
def add(tag,m,k,tol=0):
 assert m.keys()==k.keys(),tag
 a=[]
 for key in sorted(k):
  x,y=m[key];z,w=k[key];assert x==z,(key,x,z)
  d=round(w-z,8);e=round(w-y,8);orig=y-x>tol
  label=('延续' if orig else '新增') if d>tol else ('消除' if orig else '无')
  details.append([tag,' / '.join(key),*(round(u,8)for u in (x,y,w)),d,e,tol,label])
  a.append((orig,d>tol,e>tol,d,e))
 stat[tag]={'n':len(a),'initial':sum(i for i,*_ in a),'remaining':sum(i and j for i,j,*_ in a),'new':sum(not i and j for i,j,*_ in a),'vs15':sum(z[1]for z in a),'vs16':sum(z[2]for z in a),'max15':max(z[3]for z in a),'max16':max(z[4]for z in a)}
def case(folder,fn,prefix):
 data=rd(folder/(fn+'.csv'));q={tuple(z[:-3]):tuple(map(float,z[-3:-1]))for z in data if z[0].startswith(prefix)}
 assert len(q)==sum(z[0].startswith(prefix)for z in data)
 return q
for tag,fn,prefix in [('USB-C 组合','Combined','C '),('USB-C 包络','CombinedMax','C '),('USB-C 八工况','Stress384','C '),('USB-C 逐孔','HoleComparison','C '),('USB-B 逐孔','HoleComparison','B ')]:
 add(tag,case(base,fn,prefix),case(Path('.'),fn,prefix))
def sweep(p):return {tuple(z[:5]):max(abs(90-float(z[5])),abs(90-float(z[6])))*100/90 for z in rd(p)}
a,b,c=[sweep(f) for f in ('C15Sweep.csv',base/'C16Sweep.csv','C17Sweep.csv')]
assert a==sweep(base/'C15Sweep.csv') and a.keys()==b.keys()==c.keys() and len(c)==216
add('TDR',{k:(a[k],b[k])for k in a},{k:(a[k],c[k])for k in a},.002)
assert stat['TDR']['vs15']==len(json.load(open('SweepCheck.json'))['regressions'])
assert [z['initial']for z in stat.values()]==[63,0,0,0,11,4]
with open('History.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('检查 工况 C15百分比 C16百分比 C17百分比 比C15百分点 比C16百分点 容差百分点 相对C15'.split());w.writerows(details)
Path('History.json').write_text(json.dumps(stat,ensure_ascii=False,indent=2)+'\n')
for k,z in stat.items():print(k,*z.values())
