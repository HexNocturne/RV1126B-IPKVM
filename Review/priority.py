from pathlib import Path
import collections,csv
def read(f):return list(csv.reader(open(f+'.csv',encoding='utf-8-sig')))[1:]
def key(q):return q[0],q[1]
branches=collections.defaultdict(list)
for q in read('MultiSlice'):branches[key(q)].append(q)
modes={key(t):t for t in read('Modes')}
hits=[]
for t in read('Evidence'):
 if t[12]!='偏离':continue
 q=branches[key(t)];m=modes[key(t)]
 assert len(q)==2 and t[2]==m[2] and all(t[2]==p[2]for p in q)
 e=[p[16]for p in q]
 cnt=sum(abs(float(v))>20 for v in e if v)
 z=float(m[9]);g=float(m[7]);cross=round((z/g-1)*100,4)
 err=(float(t[11])/float(t[10])-1)*100
 hits.append(['超20' if abs(err)>20 else '超10',*t[:6],t[7],t[8],t[10],t[11],round(err,4),*e,cnt,m[6],m[9],cross,t[14]])
hits.sort(key=lambda z:(z[0]!='超20',-z[14],-abs(z[11])))
with open('Priority.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('中点分类 组 原始序号 网络 Xmm Ymm 类别 层 中点模型 目标Ω 中点Ω 中点偏差% 第一补点偏差% 第二补点偏差% 补点超20数量 扩窗模型 扩窗Ω 扩窗偏差% 中点局部反相pF'.split());w.writerows(hits)
assert len(hits)==sum(int(q[6])for q in read('Summary'))
assert sum(q[0]=='超20'for q in hits)==sum(int(q[7])for q in read('Summary'))
print('priority',collections.Counter((q[0],q[14]) for q in hits))
