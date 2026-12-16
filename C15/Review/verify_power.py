"""Audit C14 manufactured geometry, not the design intent, with jlc-pcb-cli.

Usage: python verify_power.py GERBER.zip board.356 [path/to/production-dfm.py]
Requires gerbonara, shapely 2. Output is JSON. Exit 1 indicates issues.
"""
from pathlib import Path
from zipfile import ZipFile
import json, sys, runpy, hashlib
from shapely.geometry import Point, box, LineString

gerber, ipc = map(Path, sys.argv[1:3])
script = Path(sys.argv[3]) if len(sys.argv)>3 else Path.home()/'.codex/skills/jlc-pcb-cli/scripts/production-dfm.py'
dfm = runpy.run_path(str(script))
issues = []
def check(ok, text):
    if not ok:
        issues.append(text)
def layer(ext):
    with ZipFile(gerber) as z:
        name, = [f for f in z.namelist() if f.lower().endswith('.'+ext)]
        return dfm['composed'](z.read(name).decode('utf-8-sig'))
def rounded(a):
    return [round(v, 5) for v in a]

report = dict(gerberSha256=hashlib.sha256(gerber.read_bytes()).hexdigest(),
              ipcSha256=hashlib.sha256(ipc.read_bytes()).hexdigest())
# Match aperture shape, position and actual area. Differences catch a second,
# superimposed original pad even if all 240 replacement flashes are present.
paste = layer('gtp')
bad, errors = [], []
for socket, x0, y0 in [('A',36.050,37.026),('B',36.088,72.)]:
    for row in (0,1):
        y = y0+row*5
        yc = y + (-.225 if row==0 else .225)
        for col in range(60):
            x = x0+col*.5
            expected = box(x-.115,yc-.675,x+.115,yc+.675)
            actual = paste.intersection(box(x-.19,y-1,x+.19,y+1))
            err = expected.symmetric_difference(actual).area
            errors.append(err)
            if err > .001:
                bad.append((socket,row,col,rounded(actual.bounds),round(err,6)))
report['J1'] = dict(aperturesChecked=len(errors), failed=len(bad), firstErrors=bad[:3],
                    worstAreaDifferenceMm2=round(max(errors),8))
check(not bad,'J1: incorrect stencil aperture shape or position')
mask = layer('gts')
def opening(x,y):
    areas = [a for a in dfm['parts'](mask) if a.covers(Point(x,y))]
    if len(areas)!=1:
        raise ValueError(f'Could not locate mask aperture at ({x},{y})')
    return areas[0]
l5 = opening(18.775, 51.5)
report['maskGapMm'] = {}
for ref,y in [('C28',53.81),('C74',50.1)]:
    distance = l5.distance(opening(20.64,y))
    report['maskGapMm']['L5.2_to_'+ref+'.1'] = round(distance,5)
    check(distance >= .10-1e-5, f'L5.2 to {ref}.1: mask dam < 0.10 mm')

# Foxconn 305-0000-2112 rectangular openings plus 0.20 mm length for round-ended slots.
spec = {
    'J7.1':('BARREL',85.45,40.90,.70,3.30),
    'J7.2':('GND',91.50,40.90,.50,2.70),
    'J7.3':('GND',88.55,45.60,2.80,.70),
}
drills, copper = [], {}
def barrel(poly, circle, layers, nets):
    drills.append((poly, circle, layers, nets))
def capture(ext, islands):
    copper[ext] = islands
cam = dfm['run'](gerber,ipc,expected_layers=6,inspect_barrel=barrel,inspect_copper=capture)
report.update(camStatus=cam['status'], camIssues=cam['issues'], camLimits=cam['limitations'], J7={})
check(cam['status']=='passed', 'Overall DFM check did not pass')
for ref, (net,x,y,w,h) in spec.items():
    matches = [(q,c,l,n) for q,c,l,n in drills if q.covers(Point(x,y))]
    if len(matches)!=1:
        issues.append(ref+': expected a single plated slot')
        continue
    q,c,contacts,nets = matches[0]
    dx,dy = max(0.,(w-h)/2),max(0.,(h-w)/2)
    shape = LineString([(x-dx,y-dy),(x+dx,y+dy)]).buffer(min(w,h)/2,quad_segs=64)
    check(c is None and q.hausdorff_distance(shape)<.002, ref+': slot profile mismatch')
    check(nets==(net,) and {'.gtl','.gbl'}.issubset(contacts), ref+': net or barrel contact mismatch')
    entry = report['J7'][ref] = dict(boundsMm=rounded(q.bounds),connectedLayers=contacts,
                                    nets=nets,otherNetClearanceMm={},annularRingMm={})
    for ext,islands in copper.items():
        if ext in ('.gtl','.gbl'):
            own = [poly for poly,ns in islands if ns==(net,) and poly.distance(q)<.001]
            if len(own)!=1:
                issues.append(ref+' '+ext+': noncontinuous pad')
                continue
            ring = q.distance(own[0].union(q).boundary)
            entry['annularRingMm'][ext] = round(ring,5)
            check(ring>=.35, ref+' '+ext+': ring <0.35 mm')
        else:
            gap = min((q.distance(poly) for poly,ns in islands if ns!=(net,)),default=None)
            entry['otherNetClearanceMm'][ext] = None if gap is None else round(gap,5)
            check(gap is None or gap>=.30, ref+' '+ext+': inner copper clearance <0.30 mm')
# A routing check can match an incorrect netlist. Check key powered nodes
# directly against the intended DC, reset, SD, PHY and selector assignments.
expected = {}
for ref,nets in {
        'J7':'BARREL GND GND', 'D4':'VIN BARREL', 'U14':'GND SW5 VIN FB5 - BOOT5',
        'L5':'SW5 SYS_5V', 'R56':'SYS_5V FB5', 'R57':'GND FB5', 'C73':'SYS_5V FB5',
        'C25':'VIN GND', 'C26':'VIN GND', 'C27':'VIN GND', 'C72':'BOOT5 SW5',
        'C28':'SYS_5V GND', 'C74':'SYS_5V GND', 'J5':'SYS_5V GND',
        'U2':'SYS_5V GND SYS_5V - ETH_3V3', 'U3':'SYS_5V GND SD_EN - SD_3V3',
        'R9':'PHY_RST ETH_3V3', 'C3':'PHY_RST GND', 'R16':'SD_EN GND',
        'J11':'BRIDGE_5V SYS_5V VIDEO_5V', 'J12':'VBUS_B VBUS VBUS_C GND USB_SEL ETH_3V3',
        'R1':'VBUS VBUS_DET', 'R2':'VBUS_DET GND', 'C78':'VBUS_DET GND', 'R50':'VBUS_C VCMON', 'R51':'VCMON GND'
}.items():
    expected.update({ref+'.'+str(i):(None if net=='-' else net)
                     for i,net in enumerate(nets.split(),1)})
expected.update({'J1.A'+str(i):'SYS_5V' for i in range(117,121)})
expected.update({'J1.A26':'PHY_RST','J1.A67':'BOOT','J1.A108':'RESET',
                 'J1.A110':None,'J1.A112':None,'J1.B30':'SD_EN','J1.B62':'VBUS_DET',
                 'J8.4':'SD_3V3','U1.12':'PHY_RST','L1.2':'PHY_1V1',
                 'U7.32':'VIDEO_5V','U7.33':'VIDEO_5V','U7.67':'VCMON',
                 'J2.29':'BRIDGE_5V','J2.30':'BRIDGE_5V','U8.22':'VID33','U9.5':'VID33'})
records = dfm['Netlist'].from_string(ipc.read_text(encoding='utf-8-sig'),filename=ipc).test_records
actual = {str(r.ref_des)+'.'+str(r.pin):r.net_name for r in records if r.ref_des}
for pin, net in sorted(expected.items()):
    check(pin in actual and actual[pin]==net, f'{pin} expected {net}, saw {actual.get(pin,"absent")}')
report['ipcAssignmentsChecked'] = len(expected)
# IPC does not carry component values. Verify companion exports if supplied.
feedback = {'R56':('102k 0.1%', 'RT0402BRD07102KL', 'C852473'),
            'R57':('13.7k 0.1%', 'ARG02BTC1372', 'C1509606')}
report['feedbackChecks']={}
for label in ('pcb','schematic'):
    path=ipc.with_name(label+'-netlist.json')
    if not path.exists():
        report['feedbackChecks'][label]={'status':'not provided'}
        continue
    components=json.loads(path.read_text(encoding='utf-8-sig'))['components']
    measured={}
    for ref, targets in feedback.items():
        props=components['KVM_'+ref]['props']
        triple=tuple(props.get(k) for k in ('Value','Manufacturer Part','Supplier Part'))
        measured[ref]=triple
        check(triple==targets, f'{label} {ref}: unexpected feedback part {triple}')
    report['feedbackChecks'][label]=dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                         values=measured)
def corner(reference, frac):
    return round(reference*(1+102/13.7*(1+frac)/(1-frac)),6)
report['calculatedSys5vAtVin12V'] = dict(minV=corner(.581,-.001), nominalV=corner(.596,0),
                                         maxV=corner(.611,.001), includesTempco=False,
                                         includesLoadAndTransientEffects=False)
report.update(issues=issues,status='failed' if issues else 'passed')
print(json.dumps(report,indent=2,ensure_ascii=False))
sys.exit(bool(issues))
