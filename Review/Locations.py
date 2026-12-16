"""Locate over-limit quarter cuts against via, PTH and land dimensions. Run in Review."""
import csv, collections, math, json
from pathlib import Path
def rows(k):
    with open(k+'.csv',encoding='utf-8-sig') as f: return list(csv.reader(f))[1:]
vias=rows('Vias')
pins=rows('../Assembly/Pinmap')
def classify(q):
    net,layer=q[2:4]
    x,y=map(float,q[7:9])
    choices=[]
    for i,(n,a,b,diam,outer,*_) in enumerate(vias):
        if n==net:
            d=math.hypot(x-float(a),y-float(b))
            choices.append((d-float(outer)/2,'v'+str(i),'过孔',d-float(diam)/2))
    for ref,k,_,n,L,a,b,w,h,drill,*_ in pins:
        if n!=net: continue
        if drill:
            d=math.hypot(x-float(a),y-float(b))
            assert w==h
            choices.append((d-float(w)/2,ref+'.'+k,'通孔盘',d-float(drill)/2))
        elif layer=={'顶面':'L1','底面':'L6'}.get(L):
            u=abs(x-float(a))-float(w)/2
            v=abs(y-float(b))-float(h)/2
            edge=math.hypot(max(0,u),max(0,v)) if max(u,v)>0 else max(u,v)
            choices.append((edge,ref+'.'+k,'贴片盘',None))
    if not choices: return ['无同面盘或同网孔','','','','']
    gap,label,kind,wall=min(choices)
    area='盘内投影' if gap<=0 else '盘边0.10mm内' if gap<.10 else '盘外走线'
    return [area,label,kind,round(gap,6),round(wall,6) if wall is not None else '']
out=[]
raw=json.loads(Path('MultiSliceInput.json').read_text())['sites']
for q,site in zip(rows('MultiSlice'),raw,strict=True):
    if q[18]=='1':
        assert site['net']==q[2] and site['section']==int(q[1]) and site['fraction']==float(q[5])
        _,strips,planes=site['electric']
        refs=planes if isinstance(planes,dict) else {'L2' if q[3]=='L1' else 'L5':planes}
        missing=[{'upper':'L2','lower':'L4'}.get(side,side)for side,p in refs.items() if not any(a<=0<=b for a,b in p)]
        clipped=any(abs(max(abs(a),abs(b))-1.5)<1e-4 for a,b,v in strips if v<0)
        out.append([*q[:4],*q[5:11],q[16],q[19],*classify(q),' '.join(missing),int(clipped)])
out.sort(key=lambda v:-abs(float(v[10])))
assert len(out)==json.loads(Path('MultiSlice.json').read_text())['summary']['over20']
with open('Locations.csv','w',encoding='utf-8-sig',newline='')as f:
    w=csv.writer(f)
    w.writerow('组 段号 网络 层 计划比例 偏移mm Xmm Ymm 位置 模型 有符号偏差% 网格判定翻转 区域 最近盘或孔 类别 到盘边mm 到孔壁mm 中心无地铜层 对侧铜碰到截面边界'.split())
    w.writerows(out)
print('locations',collections.Counter(q[12]for q in out))
