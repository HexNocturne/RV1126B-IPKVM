"""Review USB-B endpoint sensitivity separately from the hole comparison."""
from pathlib import Path
import csv,collections
def read(path):
    data={}
    for row in list(csv.reader(open(path,encoding='utf-8-sig')))[1:]:
        p,n,v,case,end,r=row[:6]
        if not p.startswith("B ") or case.startswith('drop_'):continue
        k=p,case,end,r
        assert k not in data.setdefault(v,{})
        data[v][k]=float(row[6])
    return data
base=read('Comparison/Baseline/UsbReflect.csv')
new=read('USB/UsbReflect.csv')
assert new['C15']==base['C15'] and len(new['C15'])==192
lines=[]
for key in sorted(new['C15']):
    x,y,z=new['C15'][key],base['C16'][key],new['C17'][key]
    lines.append([*key,x,y,z,round(z-x,6),round(z-y,6)])
with open('SideCases.csv','w',encoding='utf-8-sig',newline='')as f:
    w=csv.writer(f);w.writerow('通路 模型 激励 边沿ps C15% C16% C17% 比C15百分点 比C16百分点'.split())
    w.writerows(lines)
print('USB-B per endpoint',[(sum(t[k]>0 for t in lines),max(t[k]for t in lines))for k in [-2,-1]])
