"""Replay in Review. Measure actual extended strokes against the full annular pads, on both sides."""
from pathlib import Path
import zipfile, csv, math, hashlib, json
from gerbonara import GerberFile, graphic_primitives as gp
from gerbonara.utils import MM
from shapely import STRtree
from shapely.geometry import Point,LineString
def layers(g):
 with zipfile.ZipFile(g)as z:
  for ext in ['GTO','GBO']:
   name,=[n for n in z.namelist() if n.endswith('.'+ext)]
   ink=[a for obj in GerberFile.from_string(z.read(name).decode('utf-8-sig')).objects for a in obj.to_primitives(unit=MM)]
   assert ink and all(type(p)==gp.Line and p.polarity_dark for p in ink)
   yield ext,ink
def line(p):return LineString([(p.x1,p.y1),(p.x2,p.y2)])
def measure(g,v,save):
 result=[];details=[]
 for ext,ink in layers(g):
  lines=list(map(line,ink));tree=STRtree(lines);half=max(p.width/2 for p in ink)
  for i,(net,x,y,dr,d,*_) in enumerate(v):
   x,y,dr,d=map(float,(x,y,dr,d));pt=Point(x,y)
   dist=pt.distance(lines[tree.nearest(pt)])
   close=tree.query(pt,predicate='dwithin',distance=dist+half+.0001)
   minD,j=min((pt.distance(lines[k])-ink[k].width/2,k)for k in close)
   result.append([ext,i,net,x,y,dr,d,round(minD-dr/2,6),round(minD-d/2,6),j])
  values=[q[-2]for q in result if q[0]==ext]
  details.append(dict(layer=ext,nVias=len(values),strokes=len(lines),minGap_mm=min(values),holeContact=sum(q[-3]<=0 for q in result if q[0]==ext),landContact=sum(m<=0 for m in values),under006=sum(m<.06 for m in values)))
 with open(save+'.csv','w',encoding='utf-8-sig')as f:
  w=csv.writer(f);w.writerow('layer viaIndex net x_mm y_mm drill_mm diameter_mm inkToDrill_mm inkToViaPad_mm strokeIndex'.split());w.writerows(result)
 Path(save+'.json').write_text(json.dumps(dict(gerberSha256=hashlib.sha256(Path(g).read_bytes()).hexdigest(),details=details),indent=2)+'\n')
 print(details)
 return result
if __name__=='__main__':
 via=list(csv.reader(open('Vias.csv',encoding='utf-8-sig')))[1:]
 assert len(via)==603
 measure('../Prototype/C16-Gerber.zip',via,'SilkVia')
