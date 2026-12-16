"""Run from Review using the frozen USB comparison and jlc-pcb-cli."""
from pathlib import Path
import csv,json,sys,subprocess
file=Path('USB/UsbReflect.csv')
paths={'B HS':'USB B','C A HS':'USB C','C B HS':'USB C','B TX':'SOT SIT SBT','B RX':'SIR SBR','C POL0 TX':'SOT SIT SCT TXA','C POL0 RX':'SIR SCR RXB','C POL1 TX':'SOT SIT SCT TXB','C POL1 RX':'SIR SCR RXA'}
cases={'nominal':1,'pads_0.5':.5,'pads_1.5':1.5}
config=dict(routes={k:dict(segments=v,targetOhm=90) for k,v in paths.items()},ends=['near','far'],padFactors=[.5,1,1.5],edgesPs=[50,100,200,500],deltaTolerancePp=.002)
spec=Path('Sweep.json')
spec.write_text(json.dumps(config,indent=2)+'\n')
for ver in ['C15','C16']:
 with open(ver+'Sweep.csv','w',encoding='utf-8-sig')as f:
  w=csv.writer(f);w.writerow('path segments end padFactor edgePs minOhm maxOhm'.split())
  for t in list(csv.reader(file.open(encoding='utf-8-sig')))[1:]:
   k,n,v,c,src,ps=t[:6]
   if k not in paths or v!=ver or c not in cases:continue
   w.writerow([k,n,src,cases[c],ps,t[8],t[9]])
tool=Path(sys.argv[1])if len(sys.argv)>1 else Path.home()/'.codex/skills/jlc-pcb-cli/scripts/check-channel-matrix.py'
q=subprocess.run([sys.executable,tool,spec,'C16Sweep.csv','--baseline','C15Sweep.csv'],text=True,capture_output=True)
assert not q.returncode,q.stderr
result=json.loads(q.stdout)
assert result['cases']==result['comparedCases']==216
Path('SweepCheck.json').write_text(json.dumps(result,indent=1,ensure_ascii=False)+'\n')
print(result['cases'],len(result['regressions']))
