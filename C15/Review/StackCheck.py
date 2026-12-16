"""Run in Review. Compare the board library with the factory thickness assumption."""
import json,csv,collections
from Outer40 import solve
original=list(csv.reader(open('Slice.csv',encoding='utf-8-sig')))[1:]
rows=[]
for (row,e,r),previous in zip(json.load(open('SliceInput.json')),original,strict=True):
 group,i,net,category,l,x,y,mode=row[:8]
 assert (group,str(i),net)==tuple(previous[:3])
 target=90 if group in ['USB','C','B']or group.startswith('S') else 100
 factor=2 if mode=='单端'else 1
 z0=float(previous[13])*factor
 z1=solve(tuple(map(tuple,e)),tuple(map(tuple,r)),13)[0]*factor if l!='L3' else z0
 rows.append([group,i,net,x,y,l,target,round(z0,4),round(z1,4),round(z1-z0,4),int(abs(z0/target-1)>.1),int(abs(z1/target-1)>.1),int(abs(z1/target-1)>.2)])
print('cases',len(rows),'orig vs adjusted >10 >20',list(map(sum,zip(*(q[-3:]for q in rows)))),collections.Counter(tuple(q[-3:-1]) for q in rows))
with open('StackCheck.csv','w',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('组 序号 网络 X Y 层 目标Ω 35µm折算Ω 40.64µm折算Ω 偏移Ω 原超10% 调整超10% 调整超20%'.split());w.writerows(rows)
