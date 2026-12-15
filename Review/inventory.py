"""Run under Review. Verify the section-to-evidence join and report nominal and sensitivity results separately."""
import csv,collections,json
from pathlib import Path
def read(key):return list(csv.reader(open(key+'.csv',encoding='utf-8-sig')))[1:]
def index(key):
 rows=read(key)
 d={(q[0],int(q[1])):q for q in rows}
 assert len(d)==len(rows)
 return d
def write(key,rows):
 with open(key+'.csv','w',encoding='utf-8-sig')as f:csv.writer(f).writerows(rows)
si=json.load(open('Cfit-si.json'));r=json.load(open('Cfit-routes.json'))
assert si['documentUuid']==r['pcbUuid']==json.load(open('export.json'))['uuid']
cor=index('Corners');mix=index('Mixed');ev=index('Evidence');cells=index('Cell')
v={(q[0],round(float(q[1]),3),round(float(q[2]),3)) for q in read('Via3D')}
out=[['组','原生结论','原生截面和换层总数','原生通过','原生告警','补算截面','补算换层','不等宽矩阵','局部超10%','局部超20%','线宽扫描数','扫描超窗含标称','扫描无有效几何','参考未确认','计算缺项','状态']]
seen=set();nums=collections.Counter()
for g in si['impedance']:
 if len(g['nets'])!=2:continue
 k=g['nets'][0][:-2]
 t=collections.Counter()
 for i,q in enumerate(g['sections'],1):
  key=k,i;seen.add(key);t['all']+=1;t[q['status']]+=1
  if q['status']!='passed':
   assert key in ev and key in cells and ev[key][2]==q['net']
   if 'holeMm'in q:
    t['v']+=1;assert (q['net'],round(q['x'],3),round(q['y'],3))in v
   else:
    t['z']+=1
    z=ev[key];t['out']+=z[12]=='偏离';t['loose']+=abs(float(z[11])/float(z[10])-1)>.2
  if 'holeMm'not in q:
   assert key in cor and cor[key][2]==q['net']
   t['scan']+=1;t['bad']+=cor[key][12]=='超窗';t['inv']+=cor[key][12]=='几何不适用'
  if 'unequal-width'in q.get('reason',''):
   assert key in mix;t['mixed']+=1
  if 'reference plane unverified'in q.get('reason',''):t['ref']+=1
 assert t['all']==t['passed']+t['z']+t['v'] and t['all']==t['scan']+t['v']
 out.append([k,g['status'],*[t[n]for n in 'all passed issues z v mixed out loose scan bad inv ref'.split()],t['inv'],'补算完成，待电气验证'if not t['inv'] else '部分扫描无效'])
 nums+=t
assert len(out)==36 and seen==set(ev)|set(cor) and len(ev)==len(cells) and len(mix)==nums['mixed']
write('Coverage35',out)
print(nums)
