"""Run from Review after building cell.dylib as shown in RESULTS.md."""
from Cell import *
import sys
with open('Launch.csv','w',encoding='utf-8-sig')as file,cf.ThreadPoolExecutor(max_workers=4)as pool:
 w=csv.writer(file);w.writerow('版本 组 引脚 网络 Xmm Ymm 类别 40反相pF 40同相pF 30反相pF 30同相pF 反相网格差pF 30互容pF 最大末次更新V 最多迭代'.split())
 for version in ['C12','C13']:
  p=np.load(version+'Pads.npz')
  for r in pool.map(run,zip(p['cases'],p['coarse'],p['fine'])):w.writerow([version,*r])
