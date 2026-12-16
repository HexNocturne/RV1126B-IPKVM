"""Compare C13-calibrated, C15/C17 paired routes from frozen inputs using NumPy."""
import argparse,collections,csv,functools,hashlib,itertools,json,math,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
GROUPS='USB C B SOT SIT SIR SBT SBR SCT SCR TXA TXB RXA RXB'.split()
# Both HS D+/D- orientations and the four switch paths in the schematic.
CHANNELS={'B HS':'USB B','C A HS':'USB C','C B HS':'USB C',
 'B TX':'SOT SIT SBT','B RX':'SIR SBR','C POL0 TX':'SOT SIT SCT TXA',
 'C POL0 RX':'SIR SCR RXB','C POL1 TX':'SOT SIT SCT TXB','C POL1 RX':'SIR SCR RXA'}
START={'USB':'J1','B':'U5','C':'U5','SOT':'J1','SIR':'J1','SIT':'C7','SBT':'U15','SBR':'U15','SCT':'U15','SCR':'U15','TXA':'U8','TXB':'U8','RXA':'U8','RXB':'U8'}
NETS={k+'_'+j for k in GROUPS for j in 'PN'}
PHYS={1:'L1',16:'L3',2:'L6'}
# Copper layer centre distances based on the specified six-layer stack, in mm.
ZMM={1:0.,16:.0175+.0994+.0152+.5500+.0076,2:2*.0175+2*.0994+4*.0152+2*.55+.1088}
# Nominal and one-factor perturbations. "drop" scenarios are diagnostics only.
TESTS={'nominal':(1.,1.,1.,1.,True),'pads_0.5':(.5,.5,1.,1.,True),
       'pads_1.5':(1.5,1.5,1.,1.,True),'viaC_0.8':(1.,1.,.8,1.,True),
       'viaC_1.1':(1.,1.,1.1,1.,True),'viaL_0.75':(1.,1.,1.,.75,True),
       'viaL_1.25':(1.,1.,1.,1.25,True),'drop_J3_C':(1.,0.,1.,1.,True),
       'drop_open_AB':(1.,1.,1.,1.,False),'drop_SMD_C':(0.,1.,1.,1.,True),'paired_return':(1.,1.,1.,1.,True)}
GAPS=[.08,.10,.12,.135,.15,.175,.20,.23,.26,.30,.34,.40,.47,.58,.75,1,1.4,2,3]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def tab(path):return list(csv.reader(path.open(encoding='utf-8-sig')))[1:]
def dump_csv(path,header,rows):
 with path.open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(header.split());w.writerows(rows)
def key(l,w):return str('i' if l==16 else 'o')+str(round(float(w),5))
def extract(folder):
 import pickle
 raw=(folder/'raw').read_bytes()
 _,pads,_,routes,vias,_,_,_=pickle.loads(raw)
 ds=json.loads((folder/'diams.json').read_text())
 assert len(ds)==len(vias)
 returns=[[x,y,.30]for n,x,y in vias if n=='GND']+[[x,y,d]for n,x,y,l,w,h,d in pads.values()if n=='GND'and d]
 def near(x,y):return min(returns,key=lambda t:math.dist((x,y),t[:2]))
 subset={}
 for n in sorted(NETS):
    pins={k:q[1:]for k,q in pads.items() if q[0]==n}
    vv=[[x,y,.30,d,near(x,y)]for (net,x,y),d in zip(vias,ds)if net==n]
    assert all(t[3]==.4 for t in vv)
    subset[n]={'segments':[list(v[1:])for v in routes if v[0]==n],
             'pins':pins,'vias':vv,'pth_return':{k:near(x,y)for k,(x,y,l,w,h,d)in pins.items()if d}}
 return {'raw_sha256':hashlib.sha256(raw).hexdigest(),'diams_sha256':sha(folder/'diams.json'),'nets':subset}
def mainargs():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--out',type=Path,default=HERE)
 ap.add_argument('--input',type=Path,default=HERE/'UsbReflectInput.json')
 args=ap.parse_args()
 args.out.mkdir(exist_ok=True,parents=True)
 return args.out,json.loads(args.input.read_text())
if __name__=='__main__':OUT,DATA=mainargs()
def node(l,x,y):return (l,round(x,5),round(y,5))
def transmission(z,lprop):
 t=OMEGA*lprop*1e-12
 a=np.cos(t);b=1j*np.sin(t)
 return a,b*z,b/z,a
def casc(M,N):
 a,b,c,d=M;x,y,z,w=N
 return a*x+b*z,a*y+b*w,c*x+d*z,c*y+d*w
UNIT=(1.,0.,0.,1.)
OMEGA=2*np.pi*np.arange(801)*50e6
def line(l,w,x,y,X,Y,other):
 length=math.hypot(X-x,Y-y);assert length>0
 count=max(1,math.ceil(length/.18))
 mid=np.array([x,y])+((np.arange(count)+.5)/count)[:,None]*[X-x,Y-y]
 pair=np.asarray([[a,b,c,d,u]for layer,u,a,b,c,d in other if layer==l])
 gaps=np.full(count,3.)
 for a,b,c,d,u in pair:
    ray=np.array([c-a,d-b]);r=mid-[a,b]
    m=np.clip(r@ray/(ray@ray),0,1)
    gaps=np.minimum(gaps,np.hypot(*(r-m[:,None]*ray).T)-(u+w)*.5)
 if min(gaps)<min(DATA['gaps'])-.0001:raise ValueError(('gap outside interpolation table',l,x,y,gaps))
 z,prop=np.array(DATA['lut'][key(l,w)]).T
 zs=np.interp(gaps,DATA['gaps'],z)/2
 ds=np.interp(gaps,DATA['gaps'],prop)*length/count
 M=UNIT
 for zz,delay in zip(zs,ds):M=casc(M,transmission(zz,delay))
 # A reciprocal matrix has reverse orientation D,B,C,A.
 return (M,(M[3],M[1],M[2],M[0])),float(ds.sum()),float(min(gaps)),float(max(gaps))
def inductor(nH,pF):
 # Symmetric lossless T network with a central shunt.
 x=1j*OMEGA*nH*.5e-9;y=1j*OMEGA*pF*1e-12
 return (1+x*y,2*x+x*x*y,y,1+x*y)
def scatter(M):
 a,b,c,d=M
 den=a+b/45+c*45+d
 left=(a+b/45-c*45-d)/den;right=(d+b/45-c*45-a)/den
 S21=2/den
 for f in (left,right):
    assert np.all(np.isfinite(f)) and np.max(np.abs(np.abs(f)**2+np.abs(S21)**2-1))<1e-7
 return left,right
VIAS=[];PADS=[];SEG=[];ARMS=[]
class Net:
 def __init__(self,version,name):
    self.ver=version;self.name=name
    n=DATA[version]['nets'][name]
    self.g=collections.defaultdict(list);self.e=[];self.sh=collections.defaultdict(float)
    peer=DATA[version]['nets'][name[:-1]+('N'if name.endswith('P')else'P')]['segments']
    self.names={}
    self.pins={}
    for idx,(l,w,x,y,X,Y) in enumerate(n['segments']):
        M,delay,lo,hi=line(l,w,x,y,X,Y,peer)
        self.edge(node(l,x,y),node(l,X,Y),('line',M,math.hypot(X-x,Y-y),w,delay))
        SEG.append([version,name,idx,PHYS[l],x,y,X,Y,w,round(math.hypot(X-x,Y-y),6),round(lo,5),round(hi,5),round(delay,5)])
    for x,y,d,D,ret in n['vias']:
        self.barrel('via',x,y,d,ret,DATA['via_pF'])
    for pin,(x,y,l,w,h,d)in sorted(n['pins'].items()):
        if d:
            assert pin.startswith('J3.')
            self.barrel(pin,x,y,d,n['pth_return'][pin],DATA['J3_C13_pF'][pin])
            l=1
        a=node(l,x,y)
        assert a in self.g,(version,name,pin,a,list(self.g))
        self.pins[pin]=a;self.names[a]=pin
        if d:continue
        stem=0.
        for b,idx,sign in self.g[a]:
            edge=self.e[idx]
            if edge[0]!='line':continue
            dx=abs(a[1]-b[1]);dy=abs(a[2]-b[2]);L=edge[2]
            stem+=edge[3]*min(L,w*.5*L/max(dx,1e-12),h*.5*L/max(dy,1e-12))
        C=max(0,w*h-stem)*.008854*4.1/.0994
        self.sh[a]+=C
        PADS.append([version,name,pin,PHYS[l],x,y,w,h,round(stem,6),round(C,6)])
    # Refuse to analyze partial or non-tree nets.
    seen=set()
    def visit(a,prev):
        assert a not in seen,(self.ver,self.name,'cycle',a)
        seen.add(a)
        for b,i,s in self.g[a]:
            if b!=prev:visit(b,a)
    visit(next(iter(self.g)),None)
    assert len(seen)==len(self.g)==len(self.e)+1,(version,name,'open',len(self.g),len(seen))
    for a in self.g:
        if len(self.g[a])==1 and a not in self.names:
            assert self.e[self.g[a][0][1]][0]!='line',(version,name,'open trace',a)
 def edge(self,a,b,h):
    i=len(self.e);self.e.append(h)
    self.g[a].append((b,i,0));self.g[b].append((a,i,1))
 def barrel(self,label,x,y,d,ret,C):
    # Split physical through hole at L3 even where there is no signal tap,
    # preserving both possible open ends. Top contact for the J3 terminal.
    connected=[PHYS[l] for l in ZMM if node(l,x,y)in self.g]
    if label=='via':assert len(connected)>=2,(self.name,label,connected,x,y)
    else:assert len(connected)==1,(self.name,label,connected)
    dist=math.dist((x,y),ret[:2]);rho=dist/math.sqrt(d*ret[2])
    assert rho>1,(self.name,ret,d,x,y)
    total=.4*ZMM[2]*math.acosh(rho)
    # Alternative limiting case: odd-mode pair carries the return, using half
    # the loop inductance per arm. Do not apply to mismatched topology in C_N.
    alt=total
    peer=DATA[self.ver]['nets'][self.name[:-1]+('N' if self.name.endswith('P') else 'P')]
    candidates=[(u,v,dr)for u,v,dr,_,_ in peer['vias'] if label=='via']
    candidates.extend((u,v,dr)for u,v,_,_,_,dr in peer['pins'].values() if dr and label!='via')
    if candidates and self.name[:-2]!='C':
        if label=='via':
            own=DATA[self.ver]['nets'][self.name]['vias']
            assert len(own)==len(candidates)<=3
            match=min(itertools.permutations(candidates),key=lambda zs:sum(math.dist(a[:2],b[:2])for a,b in zip(own,zs)))
            u,v,dr=next(z for a,z in zip(own,match) if a[:2]==[x,y])
        else:
            (u,v,dr),=candidates
        distance=math.hypot(x-u,y-v)
        if distance<=2.5:alt=.2*ZMM[2]*math.acosh(distance/math.sqrt(d*dr))
    for a,b in [(1,16),(16,2)]:
        dz=ZMM[b]-ZMM[a];portion=dz/ZMM[2]
        self.edge(node(a,x,y),node(b,x,y),(label,total*portion,dz,C*portion,alt*portion))
        VIAS.append([self.ver,self.name,label,x,y,d,'/'.join(connected),PHYS[a],PHYS[b],round(dz,5),*ret,round(dist,5),round(total*portion,6),round(C*portion,6),round(alt*portion,6)])
 def terminals(self,orientation):
    group=self.name[:-2]
    a,=[i for i in self.pins if i.startswith(START[group])]
    b,=[i for i in self.pins if i!=a and not i.startswith('TV')and(group!='C'or i.startswith('J9.'+orientation))]
    return a,b
 def solve(self,orientation,test):
    smd,pth,vc,vl,use_branch=TESTS[test]
    start,end=self.terminals(orientation)
    target=self.pins[end];active=set()
    def walk(a,prev):
        through=a==target;main=UNIT
        load=1j*OMEGA*self.sh[a]*smd*1e-12
        has_other_pad=self.names.get(a,'').startswith('J9.')and not through
        for b,i,s in self.g[a]:
            if b==prev:continue
            take,child,other=walk(b,a)
            kind,u,h,v,*extra=self.e[i]
            if not take and other and not use_branch:continue
            has_other_pad|=other
            if kind=='line':tr=u[s]
            else:tr=inductor((extra[0] if test=='paired_return' else u)*vl,v*(vc if kind=='via'else pth))
            branch=casc(tr,child)
            if take:
                assert not through
                main=branch;through=True
                active.add(i)
            else:
                # An unterminated branch contributes its input admittance C/A.
                load=load+branch[2]/branch[0]
        return through,casc((1.,0.,load,1.),main),has_other_pad
    reaches,M,other=walk(self.pins[start],None)
    assert reaches
    if test=='nominal':
        lengths=collections.Counter();stubs=collections.Counter();holes=set()
        for a,items in self.g.items():
            for b,i,s in items:
                if s:continue
                kind,u,h,v,*_=self.e[i]
                what=PHYS[a[0]]if kind=='line'else('via'if kind=='via'else'PTH')
                (lengths if i in active else stubs)[what]+=h
                if kind=='via'and i in active:holes.add(a[1:])
        ARMS.append([self.ver,self.name,orientation,start,end,*[round(lengths[k],6)for k in ('L1','L3','L6','via','PTH')],len(holes),round(sum(stubs[k]for k in PHYS.values()),6),round(stubs['via'],6),round(stubs['PTH'],6)])
    return M

if __name__=='__main__':
 MODELS={(v,n):Net(v,n) for v in ('C15','C17') for n in sorted(NETS)}
 print('USB nets built',len(MODELS))
@functools.lru_cache(None)
def transform(ver,n,orient,test):
 return MODELS[ver,n].solve(orient,test)
def reflect(ver,series,orient,test):
 both=[]
 for arm in 'PN':
    mat=UNIT
    for g in series.split():
        mat=casc(mat,transform(ver,g+'_'+arm,orient if g=='C' else '',test))
    both.append(scatter(mat))
 return .5*(np.array(both[0])+both[1])
def tdr(F,rise):
 # 50 MHz grid to 40 GHz, 5 ps samples. Align incident step at 2 ns.
 filt=np.exp(-.5*(OMEGA*1e-12*rise/2.563103)**2-1j*OMEGA*2002.5e-12)
 response=np.cumsum(np.fft.irfft(F*filt,n=4000))
 assert abs(response[-1])<1e-6 and abs(response[0])<1e-4
 response=response[:1201];peak=np.argmax(abs(response))
 Z=90*(1+response)/(1-response)
 return [round(float(100*abs(response[peak])),4),int(peak)*5-2000,round(float(min(Z)),3),round(float(max(Z)),3),round(float(100*max(abs(Z/90-1))),4)]
def report(results):
 def peak(title,ver,test,rise=50):
    return max(results[title,ver,test,src,rise][0]for src in ('near','far'))
 def vs(title,rise,case='nominal'):
    return ' → '.join(f'{peak(title,v,case,rise):.2f}' for v in ('C15','C17'))
 def branchrow(ver,n,k):
    return next(row for row in ARMS if row[:3]==[ver,n,k])
 def worst(v,g):
    return max((row[13],row[1],row[3],row[4])for row in VIAS if row[0]==v and row[1][:-2]==g)
 rows=['# USB 走线反射敏感性对照','','本页用同一组假设重新计算 C15、C17 的走线。数值用于安排复测次序，不能据此判定 USB 合规、误码率、眼图余量或嘉立创的阻抗验收结果。','',
 '## 端到端比较','','每格按 C15 → C17 排列，单位为 %。数值为两激励端中较大的阶跃峰值 |ρ| × 100。50、100、200、500 ps 均为假设的 10% 至 90% 上升时间。末列另换回流假设，检验排序是否稳定。','',
 '| 通道 | 50 ps | 100 ps | 200 ps | 500 ps | 50 ps 成对回流 |',
 '| --- | ---: | ---: | ---: | ---: | ---: |']
 labels={'B HS':'USB-B D±','C A HS':'USB-C A6/A7','C B HS':'USB-C B6/B7','B TX':'USB-B SS TX','B RX':'USB-B SS RX',
         'C POL0 TX':'USB-C POL0 TXA','C POL0 RX':'USB-C POL0 RXB','C POL1 TX':'USB-C POL1 TXB','C POL1 RX':'USB-C POL1 RXA'}
 for title in CHANNELS:
    rows.append('| '+' | '.join([labels[title],*[vs(title,r)for r in (50,100,200,500)],vs(title,50,'paired_return')])+' |')
 rows+=['','## USB-C 分叉与回流','','下表只统计 U5 至 J9 的板面铜长。孔内导体单列于 [逐臂清单](UsbBranches.csv)。未被插头选中的另一组 D± 触点按开路处理。若该触点恰在主路上，则保留焊盘负载且不另计分支长度。移除试验只去除分出主路后通往闲置触点的支路，孤立孔尾仍计入模型。','',
 '| 版本与触点 | P / N 平面长度 mm | 长差 mm | P / N 开路平面段 mm | N 主路 L3 mm | 50 ps 原模型 → 假设移除开路支路 % |',
 '| --- | ---: | ---: | ---: | ---: | ---: |']
 for ver in ('C15','C17'):
    for k in 'AB':
        pp,nn=branchrow(ver,'C_P',k),branchrow(ver,'C_N',k)
        lp,ln=sum(pp[5:8]),sum(nn[5:8])
        q='C '+k+' HS'
        rows.append(f'| {ver} {k} | {lp:.3f} / {ln:.3f} | {abs(lp-ln):.3f} | {pp[11]:.3f} / {nn[11]:.3f} | {nn[6]:.3f} | {peak(q,ver,"nominal"):.2f} → {peak(q,ver,"drop_open_AB"):.2f} |')
 rows+=['','USB 3.x 采用 POL0 = TXA/RXB、POL1 = TXB/RXA 的理想开关组合。以下坐标是每组中距离最近地孔最远的信号孔，便于定位回流敏感处。地孔计入地网络通孔焊盘。','',
 '| 网络组 | C15 最远距离 mm | C17 最远距离 mm | C17 网络 | C17 孔中心 X、Y mm |',
 '| --- | ---: | ---: | --- | --- |']
 for g in ['C','TXB','RXB','RXA','SCT','SCR','SBR']:
    d,n,x,y=worst('C17',g)
    rows.append(f'| {g} | {worst("C15",g)[0]:.3f} | {d:.3f} | {n} | {x:.3f}、{y:.3f} |')
 rows+=['','## USB-B 通孔端','','将插头接触端设在 J3 顶面。D± 从 L6 进入整根通孔，SS TX 从 L1 进入并留下贯穿板厚的开路孔段，SS RX 从 L3 进入并留下通往 L6 的开路孔段。改变 J3 等效电容时仍保留孔的串联电感。','',
 '| C17 路径 | 50 ps 标称峰值 % | 假设仅移除 J3 电容 % | 假设仅移除贴片焊盘电容 % |',
 '| --- | ---: | ---: | ---: |']
 for title in ['B HS','B TX','B RX']:
    rows.append(f'| {labels[title]} | '+ ' | '.join(f'{peak(title,"C17",q):.2f}'for q in ('nominal','drop_J3_C','drop_SMD_C'))+' |')
 rows+=['','## 算法和适用范围','',
 '- 从输入抽取 14 组信号的两臂，逐点建立带层号的无环连通图，校验每个焊盘、线段和换层。层号 1、16、2 对应物理 L1、L3、L6。每条线按不超过 0.18 mm 离散，依据同层另一臂最近边距、当前线宽、外层或内层截面查表得到阻抗和传播时间。按相同线宽的局部平行对近似，弯折、非平行、不同宽和跨层耦合只有有限代表性。截面采用连续参考面，未从 CAM 提取实际避空、铺铜与其他邻线。线距超过 3 mm 时按 3 mm 估算。',
 '- 每个孔以 L3 为界拆成两段对称 T 型网络。层中心间距为 0.6897 和 0.8137 mm，按孔高比例分摊电感、电容。标称孔回路电感假设为 0.4 × 长度 × acosh(最近地孔中心距 / 两孔直径几何平均)，单位 nH、mm。未计多点回流。paired_return 假定两臂就近成对且相距不超过 2.5 mm 时各分摊一半差分回路电感，异形 C 分支仍用地孔模型。两种回流假设都不能充分描述真实回路。',
 f'- 信号过孔总电容统一采用 C13 对应 USB 孔估算中位数 {DATA["via_pF"]:.6f} pF。六个 J3 孔电容沿用 C13 Launch.csv 的 30 µm 反相激励估算值，两版使用同一组代理参数。另见 HoleComparison.csv 的两版独立孔模型，未包含插针。贴片焊盘按超出原迹线部分的铜面积 × 0.008854 × 4.1 / 0.0994 估算 pF，忽略边缘场和局部挖空。',
 '- 无损传输线与孔、焊盘按 ABCD 矩阵级联。开路支路按输入导纳 C/A 并联。每臂端接 45 Ω，两臂复反射取平均，再对 0 至 40 GHz、步长 50 MHz 的频域响应施加高斯步进滤波。逆变换步距 5 ps，取阶跃中心后 4 ns 内及其前 2 ns 的峰值。程序验证单臂无损功率守恒。该验证仅用于检验数值计算。',
 '- U5、U8、U15、C76/C77 均按理想直通处理，TV 器件仅含焊盘。未加入各开关的实际 S 参数、AC 耦合电容封装、ESD 管结电容、连接器内部、核心板、线缆、实际端接、损耗、串扰及模式转换。电路切换功能不在本模型的验证范围。两版结果须用本程序配对比较，不能与历史通道阻抗偏差百分数混用。','',
 '## 复算和文件','',
 '在本目录使用 Python 3 和 NumPy 执行以下命令即可复算全部 CSV。输出放入单独目录，便于逐文件比对。','',
 '    python3 UsbReflect.py --out replay','',
 '- [输入](UsbReflectInput.json) 含信号线段、焊盘、最近地孔、截面查表及来源摘要。',
 '- [对照](UsbCompare.csv) 中的 min/max 取标称、焊盘电容 0.5 和 1.5 倍、过孔电容 0.8 和 1.1 倍、孔电感 0.75 和 1.25 倍的单因素扫描包络，未包含特殊移除试验及成对回流。该包络不代表生产公差。delta_pp 为 C17 减 C15 的百分点差。',
 '- [逐场景结果](UsbReflect.csv) 中的 near 表示表列路径起点，far 表示接口方向。端到端路径以核心板为起点，各独立分段按逐臂清单中的 start、end 确定方向。peak_abs_rho_pct 为反射系数幅值百分数，peak_Z_error_pct 为按 90 Ω 归一化的阻抗峰值偏差。两者定义不同。',
 '- [分层路径](UsbBranches.csv)、[孔模型](UsbHoles.csv)、[贴片焊盘](UsbPads.csv)、[线段](UsbSections.csv) 可追溯模型输入。open_via_mm 汇总非主路孔段，含分支和悬空孔尾。','',
 '本次输入摘要采用 SHA-256。','']
 for ver in ('C15','C17'):
    rows.append(f'- {ver} raw {DATA[ver]["raw_sha256"]}')
 (OUT/'UsbReflection.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')

def run():
 matrix=[];result={};summary=[]
 channels=dict(CHANNELS)
 channels.update({'segment '+g:g for g in GROUPS if g!='C'})
 channels.update({'segment C A':'C','segment C B':'C'})
 for title,series in channels.items():
    orient=title.split()[1]if title in ('C A HS','C B HS')else title[-1]if series=='C'else''
    for ver in ['C15','C17']:
        for test in TESTS:
            if test=='drop_open_AB'and not orient:continue
            if test=='drop_J3_C'and not set(series.split())&{'SBR','SBT','B'}:continue
            for src,F in zip(['near','far'],reflect(ver,series,orient,test)):
                for rise in [50,100,200,500]:
                    metrics=tdr(F,rise)
                    matrix.append([title,series,ver,test,src,rise,*metrics])
                    result[title,ver,test,src,rise]=metrics
    for rise in [50,100,200,500]:
        vals=[]
        def worst(test,version):
            return max([(result[title,version,test,src,rise][0],src)for src in ['near','far']])
        for ver in ['C15','C17']:
            p,src=worst('nominal',ver)
            sensitivity=[worst(t,ver)[0]for t in TESTS if not t.startswith('drop') and t!='paired_return']
            vals.extend([p,src,min(sensitivity),max(sensitivity)])
        delta=round(vals[4]-vals[0],4)
        for ver in ['C15','C17']:
            vals.append(worst('paired_return',ver)[0])
        summary.append([title,rise,*vals,delta])
        if rise==50:print(title,vals[0],vals[4],delta)
 dump_csv(OUT/'UsbReflect.csv','path nets version scenario source rise_ps peak_abs_rho_pct peak_time_ps tdr_min_ohm tdr_max_ohm peak_Z_error_pct',matrix)
 dump_csv(OUT/'UsbCompare.csv','path rise_ps C15_peak_pct C15_end C15_min_pct C15_max_pct C17_peak_pct C17_end C17_min_pct C17_max_pct paired_C15_pct paired_C17_pct delta_pp',summary)
 dump_csv(OUT/'UsbBranches.csv','version net contact start end L1_mm L3_mm L6_mm via_barrel_mm PTH_barrel_mm active_vias open_trace_mm open_via_mm open_PTH_mm',ARMS)
 dump_csv(OUT/'UsbHoles.csv','version net label x y drill_mm wired_layers from to span_mm return_x return_y return_drill_mm distance_mm L_nH C_pF paired_L_nH',VIAS)
 dump_csv(OUT/'UsbPads.csv','version net pad layer x y width height trace_overlap_mm2 C_pF',PADS)
 dump_csv(OUT/'UsbSections.csv','version net index layer x1 y1 x2 y2 width_mm length_mm min_gap_mm max_gap_mm delay_ps',SEG)
 report(result)
 print('Rows:',len(matrix),len(summary),len(ARMS),len(VIAS),len(PADS),len(SEG))
if __name__=='__main__':
 assert abs(ZMM[2]-1.5034)<1e-9
 assert len(ARMS)==0
 assert abs(np.max(np.abs(scatter(transmission(45.,175.)))))<1e-12
 assert all(abs(tdr(S,50)[0])<1e-8 for S in scatter(UNIT))
 run()
 assert len(ARMS)==2*(len(NETS)+2)
 assert len(VIAS)==2*sum(len(n['vias'])+len(n['pth_return'])for v in ('C15','C17')for n in DATA[v]['nets'].values())

