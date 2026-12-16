#!/usr/bin/env python3
"""单独细查在粗、细网格间跨过 ±10% 或 ±20% 的截面。保留原 13 网格判定。
示例  python refine_crossings.py ../c15r04 --out C15R04
"""
import argparse, csv, hashlib, importlib.util, json, os, sys
from decimal import Decimal
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
sys.dont_write_bytecode=True
arg=argparse.ArgumentParser(description=__doc__)
arg.add_argument('folder',type=Path)
arg.add_argument('--out',type=Path,default=Path('.'))
arg.add_argument('--near',action='store_true',help='独立补查距判据不超过粗细网格差的截面，写入 SliceBoundary 文件')
args=arg.parse_args()
method='SliceBoundary' if args.near else 'SliceMesh' 
root=args.folder
args.out.mkdir(exist_ok=True,parents=True)
expected={'Slice.py':'5833d02c1f664c0f9b403fea87f7f8fb094064f265d9cb275f921eaf2f421451',
          'Inner.py':'a52d826211210a23c6c0c58847f74e49d475812aa89b3563d8f3e73f459c567d'}
files=[*expected,'SliceInput.json','Slice.csv','Cfit-si.json']
def hashes():
 return {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in files}
initial=hashes()
for name,h in expected.items():
 if initial[name]!=h:raise ValueError('求解器有变，须核实源码后再复算 '+name)
def module(name):
 spec=importlib.util.spec_from_file_location(name,root/(name+'.py'))
 mod=importlib.util.module_from_spec(spec)
 sys.modules[name]=mod
 spec.loader.exec_module(mod)
 return mod
outer=module('Slice').solve
inner=module('Inner').inner
target={n:Decimal(str(group['targetOhm'])) for group in json.loads((root/'Cfit-si.json').read_text())['impedance'] if len(group['nets'])==2 for n in group['nets']}
with (root/'Slice.csv').open(encoding='utf-8-sig')as f:rows=list(csv.reader(f))[1:]
items=json.loads((root/'SliceInput.json').read_text())
def flag(z,t,pct):return int(abs(z-t)*100>pct*t)
result=[];summary={}
for row,(header,e,r) in zip(rows,items,strict=True):
 if list(map(str,header))!=row[:12]:raise ValueError(('横切表与输入不一致',row,header))
 t=target[row[2]]/(2 if row[7]=='单端'else 1)
 limits=[pct for pct in (10,20)if flag(Decimal(row[12]),t,pct)!=flag(Decimal(row[13]),t,pct)]
 if args.near:
  low,fine=map(Decimal,row[12:14])
  limits=[pct for pct in (10,20)if abs(abs(fine-t)*100-t*pct)<=abs(low-fine)*100]
 if not limits:continue
 solve=inner if row[4]=='L3'else outer
 electrode=tuple(map(tuple,e))
 ref=r if isinstance(r,dict)else tuple(map(tuple,r))
 values=[Decimal(str(round(float(solve(electrode,ref,m)[0]),4)))for m in (7,13,21,34)]
 if any(abs(v-Decimal(q))>Decimal('.0001')for v,q in zip(values,row[12:14])):raise ValueError(('原始求解值未复现',row,values))
 flags=[[flag(v,t,p)for v in values] for p in (10,20)]
 result.append([*row[:9],t,','.join(map(str,limits)),*values,abs(values[3]-values[2]),*flags[0],*flags[1]])
if initial!=hashes():raise ValueError('求解期间输入变化')
with (args.out/(method+'.csv')).open('w',newline='',encoding='utf-8-sig')as f:
 w=csv.writer(f);w.writerow('组 序号 网络 类别 层 Xmm Ymm 模型 地面 目标Ω 原跨线百分比 网格7Ω 网格13Ω 网格21Ω 网格34Ω 后两档差Ω 网格7超10 网格13超10 网格21超10 网格34超10 网格7超20 网格13超20 网格21超20 网格34超20'.replace('原跨线百分比','邻界百分比' if args.near else '原跨线百分比').split());w.writerows(result)
for p,k in ((10,16),(20,20)):
 subset=[r for r in result if str(p) in r[10].split(',')]
 summary[p]=dict(initialCrossings=sum(r[k]!=r[k+1]for r in subset),differentFromOriginal=sum(r[k+1]!=r[k+3]for r in subset),
                 stillCrossing=sum(r[k+2]!=r[k+3]for r in subset),outsideAt34=sum(r[k+3]for r in subset))
 if args.near:summary[p]['selected']=len(subset)
stats={'inputSha256':initial,'total':len(items),'selected':len(result),'thresholds':summary,
       'maxLastChangeOhm':float(max((r[15]for r in result),default=0))}
(args.out/(method+'.json')).write_text(json.dumps(stats,indent=2)+'\n')
md=['# 截面临界值的网格复算','',
 f"在原始 {len(items)} 个二维截面中，选出 {len(result)} 个在网格参数 7 与 13 之间跨过判据的截面。逐项复核两档原始估算值，再用同一求解器复算参数 21 和 34。保留原统计的参数 13 判定。",'',
 '| 判据 | 7 与 13 异侧 | 34 与 13 异侧 | 34 仍超限 | 21 与 34 异侧 |',
 '| --- | ---: | ---: | ---: | ---: |']
for p,z in summary.items():md.append(f"| ±{p}% | {z['initialCrossings']} | {z['differentFromOriginal']} | {z['outsideAt34']} | {z['stillCrossing']} |")
md+=['',f"每行只统计在该判据两侧的入选样本。入选样本网格参数 21 与 34 之间的最大变化为 {stats['maxLastChangeOhm']:.4f} Ω。明细见 `SliceMesh.csv`，超限记为 1。",'',
 '求解器用 0.0994 mm 除以网格参数确定网格细度，参数 7 使用 3.5 mm 边界，其余使用 5 mm 边界。原两档差异同时包含边界与网格变化。加密只检验入选点对数值设置的敏感度，无法排除其他样点在更细网格下跨线。叠层、铜厚、接插件和三维结构的不确定性另计。','']
if args.near:
 md=['# 邻近判据的网格复算','',
     f"从 {len(items)} 个原始截面中，选出 {len(result)} 个细网格值距 ±10% 或 ±20% 界线不超过本截面 7 与 13 两档估算差的样本。包含原始两档跨线的样本。判据与原统计保持不变，继续使用参数 13 的估算值。",'',
     '| 判据 | 入选 | 7 与 13 异侧 | 34 与 13 异侧 | 21 与 34 异侧 |','| --- | ---: | ---: | ---: | ---: |']
 for p,z in summary.items():
  md.append(f"| ±{p}% | {z['selected']} | {z['initialCrossings']} | {z['differentFromOriginal']} | {z['stillCrossing']} |")
 changes=[r for r in result if any(r[k+1]!=r[k+3]or r[k+2]!=r[k+3] for k in (16,20))]
 if changes:
  md+=['','以下列出参数 34 与 13 或 21 判定不同的截面，单位 Ω。','',
       '| 网络 | 序号 | 模型 | 目标 | 网格 7 | 网格 13 | 网格 21 | 网格 34 |','| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |']
  for r in changes:md.append('| '+' | '.join(map(str,[r[2],r[1],r[7],r[9],*r[11:15]]))+' |')
 md+=['','参数 7 的计算边界为 3.5 mm，13、21 与 34 的计算边界为 5 mm。筛选距离仅用于挑选加密样点，无法界定全板数值误差或实物公差。明细见 `SliceBoundary.csv`。','']
(args.out/(method+'.md')).write_text('\n'.join(md))
print('网格敏感度',len(result),summary)
