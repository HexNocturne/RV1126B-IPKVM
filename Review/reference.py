from pathlib import Path
import csv,json,collections
def rows(f):return list(csv.reader(open(f,encoding='utf-8-sig')))[1:]
raw=rows('Continuous.csv')
pairs={(a[1],a[3]):a for a in raw}
assert len(pairs)==len(raw)
allrefs=[]
for g in json.load(open("Cfit-si.json"))['impedance']:
 for key,ly in g['referenceEvidence'].items():
  for layer,t in ly.items():
   q=pairs[key,layer]
   assert q[0]in g['nets'] and float(q[5])==0
   allrefs.append([*q[:4],{True:'连续',False:'投影缺铜',None:'需复核'}[t['continuous']],t.get('reason',''),*q[4:]])
with open('Reference.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('网络 原生段号 信号层 参考层 原生判读 注记 铜长mm 扣本孔后缺铜mm 中心线参考缺地mm 扣本网络焊盘和孔邻域后缺地mm 余缺地包围框'.split())
 w.writerows(allrefs)
print(collections.Counter((a[4],float(a[8])>0,float(a[9])>.05)for a in allrefs))
for a in (allrefs,raw):
 print('count',len(a),'covered',sum(float(q[-3])==0 for q in a),'loss>.05',sum(float(q[-2])>.05 for q in a),'loss>.1',sum(float(q[-2])>.1 for q in a))
