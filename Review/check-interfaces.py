#!/usr/bin/env python3
"""C16 接口交叉核验，Python 3.9+，只读正式导出的文件。默认放在 Review 下运行。"""
import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from collections import defaultdict


def read_native(data):
    pins, values = {}, {}
    for part in data['components'].values():
        ref = part['props']['Designator']
        if ref in values:
            raise ValueError(f'重复位号 {ref}')
        values[ref] = part['props']['Value']
        for item in part['pinInfoMap'].values():
            key = ref + '.' + str(item['number'])
            if key in pins:
                raise ValueError(f'重复脚 {key}')
            pins[key] = item['net'] or ''
    return pins, values


def check_usb2_c(routes, xy, data_file=None):
    """Follow the unique planar trace tree of each C16 D line. No EDA or solver dependency."""
    layers = {1:'L1_mm', 16:'L3_mm', 2:'L6_mm'}
    # JLC06161H-3313 copper centre distances for L1-L3-L6. These are geometric lengths only.
    z = {1:0., 16:.6897, 2:1.5034}
    csv_rows = {}
    if data_file is not None:
        with data_file.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                if row['version'] != 'C16' or row['net'] not in ('C_P','C_N'):
                    continue
                key = (row['net'], row['contact'])
                if key in csv_rows:
                    raise ValueError(f'USB 分支表重复 {key}')
                csv_rows[key] = row
        if set(csv_rows) != {(n,c) for n in ('C_P','C_N') for c in 'AB'}:
            raise ValueError('USB 分支表缺少 C16 双方向正负端或包含未知触点')

    def point(uv):
        # LCEDA native coordinates may be rounded on export. C16 vertices are at least 1 um apart.
        return tuple(round(float(v), 3) for v in uv)

    traces = {'A':{},'B':{}}
    totals = {}
    errors = []
    for net, source, contact_number in (('C_P','U5.4','6'),('C_N','U5.3','7')):
        route = routes[net]
        graph = defaultdict(list)
        def connect(a, b, kind, length):
            if a == b or length <= 0 or not math.isfinite(length):
                raise ValueError(f'{net} 含零长度或异常走线')
            graph[a].append((b,kind,length))
            graph[b].append((a,kind,length))

        total = 0.
        for t in route['segments']:
            layer = int(t['layer'])
            length = math.dist(t['a'], t['b'])
            total += length
            connect((layer,*point(t['a'])),(layer,*point(t['b'])),layers[layer],length)
        totals[net] = total
        for via in route['vias']:
            ends = [(layer,*point(via)) for layer in z if (layer,*point(via)) in graph]
            if len(ends) != 2:
                raise ValueError(f'{net} 过孔连接层数异常 {via}')
            connect(ends[0],ends[1],'via_barrel_mm',abs(z[ends[0][0]]-z[ends[1][0]]))
        if sum(map(len,graph.values())) != 2*(len(graph)-1):
            raise ValueError(f'{net} 的几何存在环路或断点，不能唯一分离支路')
        start = (2,*point(xy[source]))
        if start not in graph:
            raise ValueError(f'{source} 中心不在走线节点上')
        parents = {start:None}
        queue = [start]
        for vertex in queue:
            for dest, kind, length in graph[vertex]:
                if dest not in parents:
                    parents[dest] = vertex,kind,length
                    queue.append(dest)
        if len(parents) != len(graph):
            raise ValueError(f'{net} 含孤立几何')
        for contact in 'AB':
            sink = 'J9.'+contact+contact_number
            end = (1,*point(xy[sink]))
            if end not in parents:
                raise ValueError(f'{source} 到 {sink} 无法追踪')
            vals = dict.fromkeys(layers.values(),0.)
            vals.update(via_barrel_mm=0., active_vias=0)
            node = end
            while node != start:
                node,kind,length = parents[node]
                vals[kind] += length
                vals['active_vias'] += int(kind == 'via_barrel_mm')
            copper = sum(vals[key] for key in layers.values())
            vals['open_trace_mm'] = max(0.,total-copper)
            vals['open_via_mm'] = max(0.,len(route['vias'])*z[2]-vals['via_barrel_mm'])
            if data_file is not None:
                row = csv_rows[net,contact]
                if (row['start'],row['end']) != (source,sink):
                    errors.append(f'{net}/{contact} 分支表端点与几何不一致')
                expected = dict(vals,PTH_barrel_mm=0.,open_PTH_mm=0.)
                for key,val in expected.items():
                    if not math.isclose(float(row[key]),val,rel_tol=0.,abs_tol=.00005):
                        errors.append(f'{net}/{contact} 分支表 {key} 与几何不一致')
            traces[contact][net] = {key:round(value,6) for key,value in vals.items()}
            traces[contact][net].update(start=source,end=sink,activeCopperMm=round(copper,6))
    result = {'netTotalCopperMm':{n:round(x,6) for n,x in totals.items()},
              'netTotalAbsDiffMm':round(abs(totals['C_P']-totals['C_N']),6),
              'netTotalUsedAsPathSkew':False, 'activeCopperBudgetMm':.20,
              'branchesCsvChecked':data_file is not None, 'contacts':traces}
    for contact, branch in traces.items():
        active = [branch['C_'+pol]['activeCopperMm'] for pol in 'PN']
        barrel = [branch['C_'+pol]['via_barrel_mm'] for pol in 'PN']
        prefix = [sum(math.dist(s['a'],s['b']) for s in routes['USB_'+pol]['segments']) for pol in 'PN']
        branch['activeCopperAbsDiffMm'] = round(abs(active[0]-active[1]),6)
        branch['activeIncludingBarrelAbsDiffMm'] = round(abs((active[0]+barrel[0])-(active[1]+barrel[1])),6)
        branch['inclJ1ToU5CopperAbsDiffMm'] = round(abs((active[0]+prefix[0])-(active[1]+prefix[1])),6)
        if branch['activeCopperAbsDiffMm'] >= .20:
            errors.append(f'C {contact} 激活路径 P/N 铜长差达到或超过 0.20 mm')
        if abs(barrel[0]-barrel[1]) > .00005 or branch['C_P']['active_vias'] != branch['C_N']['active_vias']:
            errors.append(f'C {contact} 激活孔数或孔内长度不对称')
    return result, errors


def audit(pins, values, routes, xy=None, branch_csv=None):
    errors, checked, nets = [], set(), defaultdict(set)
    for pad, net in pins.items():
        if net:
            nets[net].add(pad)

    def ensure(ok, message):
        if not ok:
            errors.append(message)

    def ends(net, pads):
        target = set(pads.split())
        actual = nets.get(net, set())
        ensure(target == actual, f'{net} 缺少 {sorted(target-actual)} 多出 {sorted(actual-target)}')
        checked.add(net)

    # Exact endpoint sets disallow stubs and swaps even if CAD and schematic agree.
    controls = {
        'CT':'J4.4 J4.5 C2.1', 'BIAS':'U1.39 R5.1', 'CFG_EXT':'U1.32 R6.1',
        'LED1':'U1.33 R7.1 R4.1', 'LED2':'U1.34 R8.1 R3.1', 'SW':'U1.30 L1.1',
        'PHY_RST':'J1.A26 U1.12 R9.1 C3.1', 'MDC':'J1.A25 U1.13', 'MDIO':'J1.A24 U1.14 R10.1',
        'X1A':'U1.36 Y1.1 C4.1', 'X1B':'U1.37 Y1.3 C5.1',
        'CCA':'J9.A5 R29.1 U7.1', 'CCB':'J9.B5 R30.1 U7.68',
        'CAS':'R29.2 R31.1 U9.4', 'CBS':'R30.2 R32.1 U9.3',
        'FLIP':'U8.3 U9.1', 'DP_EN':'R28.1 U8.17', 'AMSEL':'R64.2 R65.1 U8.8',
        'VBUS':'J12.2 R1.1', 'VBUS_B':'J3.1 C1.1 J12.1',
        'VBUS_C':'J9.A4 J9.B4 J9.A9 J9.B9 J12.3 R50.1',
        'VBUS_DET':'J1.B62 R1.2 R2.1 C78.1', 'VCMON':'U7.67 R50.2 R51.1',
        'USB_SEL':'J12.5 U5.9 U15.9', 'C_P':'J9.A6 J9.B6 TV3.1 U5.4',
        'C_N':'J9.A7 J9.B7 TV4.1 U5.3', 'B_P':'J3.3 TV1.1 U5.2',
        'B_N':'J3.2 TV2.1 U5.1', 'USB_P':'J1.B66 U5.7', 'USB_N':'J1.B65 U5.8',
        'SNEG':'U8.13 C35.2', 'SPOS':'U8.14 C36.2', 'SBUA':'J9.A8 U8.11', 'SBUB':'J9.B8 U8.12',
        'AUX_N':'C35.1 U7.2', 'AUX_P':'C36.1 U7.3', 'HPD':'U6.23 U7.38',
        'CSLDO':'U7.30 U7.31 C49.1', 'CS18':'U7.11 C48.1',
        'CS_SDA':'U7.57 R54.1 J13.2', 'CS_SCL':'U7.56 R55.1 J13.1',
        'DDC_SDA':'U6.15 U7.39 R52.1', 'DDC_SCL':'U6.16 U7.40 R53.1',
        'SDA4':'J1.A98 Q3.2 R33.1', 'SCL4':'J1.A99 Q4.2 R34.1',
        'LT_SDA':'U6.22 R37.1 Q3.3', 'LT_SCL':'U6.21 R38.1 Q4.3',
        'LT_RST':'Q5.3 R39.1 U6.20 R49.1 C47.1', 'LT_IRQ':'Q6.3 R40.1 U6.26',
        'LT_RST_L':'J1.B119 Q5.2 R35.1', 'LT_IRQ_L':'J1.B115 Q6.2 R36.1',
        'XI':'U6.64 Y2.1 C45.1 R47.1', 'XO':'U6.63 Y2.3 C46.1 R47.2', 'REXT':'U6.61 R48.1',
        'SDA3':'J1.A100 J2.1', 'SCL3':'J1.A101 J2.2',
        'HD_RST':'J1.B118 J2.4', 'HD_INT':'J1.B114 J2.7', 'HD_DET':'J1.B113 J2.8',
    }
    for net, pads in controls.items():
        ends(net, pads)
    for j, (u, t) in enumerate(zip((1,2,4,5,6,7,9,10), (1,2,3,6,7,8,9,10))):
        ends(f"MDI{j//2}_{'PN'[j%2]}", f'U1.{u} J4.{t}')
    clock_data = ('C','EN','0','1','2','3')
    for j, suffix in enumerate(clock_data):
        ends('PRX'+suffix, f'U1.{27-j} R{58+j}.2')
        ends('RX'+suffix, f'R{58+j}.1 J1.A{10+j}')
        ends('TX'+suffix, f'U1.{20-j} J1.A{17 if j==0 else 18+j}')
    for j, sign in enumerate('PN'):
        usb = {
            'SOT':f'J1.B{71+j} C{76+j}.1', 'SIT':f'C{76+j}.2 U15.{3+j}',
            'SIR':f'J1.B{74+j} U15.{7+j}', 'SCT':f'U15.{15-j} U8.{26-j}',
            'SCR':f'U15.{13-j} U8.{28-j}', 'SBT':f'U15.{19-j} J3.{6-j}',
            'SBR':f'U15.{17-j} J3.{9-j}', 'RXB':f'U8.{1+j} J9.B{11-j}',
            'RXA':f'U8.{9+j} J9.A{11-j}', 'TXA':f'U8.{4+j} J9.A{2+j}',
            'TXB':f'U8.{6+j} J9.B{2+j}', 'DP0':f'U8.{19-j} U7.{6+j}',
            'DP1':f'U8.{16-j} U7.{9+j}'}
        for group, pads in usb.items():
            ends(group+'_'+sign, pads)
        for m, group in enumerate(('TMC','TM0','TM1','TM2')):
            ends(group+'_'+sign, f'U7.{45+2*m-j} U6.{3+3*m-j}')
        for m, group in enumerate(('D0','D1','CK','D2','D3')):
            ends('CAM_'+group+'_'+sign, f'U6.{49+2*m+j} J1.B{(92,89,86,77,80)[m]+j}')
            ends('CSI_'+group+'_'+sign, f'J2.{11+3*m+j} J1.B{(110,107,104,95,98)[m]+j}')
    pinned = {
        '':'J1.B56 U8.20 U8.21 U8.23 U8.24 U7.19 U7.20 U7.64 U7.65 U7.66 '
            + ' '.join('U6.'+str(k) for k in range(35,45)),
        'GND':'J9.A1 J9.B1 J9.A12 J9.B12 J9.S1 J9.S2 J9.S3 J9.S4 J3.4 J3.7 J12.4 '
              'U1.41 U1.42 U1.43 U1.44 U15.2 U15.5 U15.11 U15.20 U15.21 U5.5 U5.6 '
              'R2.2 C78.2 R5.2 R7.2 R8.2 C3.2 U8.29 U8.30 U9.2 R31.2 R32.2 R65.2 R51.2 '
              'U6.65 U6.66 U6.67 U6.68 U7.8 U7.14 U7.22 U7.63 U7.69 U7.70 U7.71 U7.72 R48.2',
        'ETH_3V3':'U1.11 U1.28 U1.29 U1.40 U2.5 U15.6 U5.10 R6.2 R9.2 R10.2 J12.6',
        'PHY_1V1':'U1.3 U1.8 U1.21 U1.38 L1.2',
        'SYS_5V':'J11.2 U2.1 U2.3', 'BRIDGE_5V':'J11.1 J2.29 J2.30',
        'VIDEO_5V':'J11.3 U11.1 U11.4 U7.32 U7.33',
        'VID33':'R28.2 R64.1 U9.5 U8.22 U7.4 U7.18 U7.37 U7.54 U7.55 '
                'U6.7 U6.14 U6.25 U6.32 U6.33 U6.45 U6.47 U6.62',
        'LT12':'U6.1 U6.4 U6.10 U6.13 U6.24 U6.30 U6.34 U6.46 U6.48 U6.59 U6.60',
        'CS10':'U7.5 U7.17 U7.21 U7.42 U7.43 U7.52 U7.53 U7.62',
    }
    for net, pads in pinned.items():
        for pad in pads.split():
            ensure(pins.get(pad) == net, f'{pad} 应为 {net or "NC"}，读到 {pins.get(pad)}')
    expected = {
        'R1':'10k', 'R2':'14.3k 1%', 'C78':'100n', 'R6':'2.2k', 'R7':'2.2k', 'R8':'2.2k', 'R9':'10k', 'R10':'1.5k', 'C3':'100n',
        'R28':'10k', 'R64':'10k', 'R65':'10k', 'R48':'7.68k 1%', 'R47':'1M',
        'C76':'100n', 'C77':'100n', 'C35':'100n', 'C36':'100n',
        'U1':'YT8531C', 'U15':'HD3SS3212RKSR', 'U8':'HD3SS460RHRR', 'U9':'TLV7031DBVR',
        'J9':'12401610E4#2A', 'J3':'KUSBX-BS1N9-1-BL30',
        **{f'R{k}':'22' for k in range(58,64)}, **{f'R{k}':'2.55k 1%' for k in range(29,33)}
    }
    for ref, val in expected.items():
        ensure(values.get(ref) == val, f'{ref} 标称值应为 {val}，读到 {values.get(ref)}')

    groups = 'AUX CSI_D0 CSI_D1 CSI_D2 CSI_D3 CSI_CK MDI0 MDI1 MDI2 MDI3 USB CAM_D0 CAM_D1 CAM_D2 CAM_D3 CAM_CK TXA TXB RXA RXB DP0 DP1 TMC TM0 TM1 TM2 B C SOT SIT SIR SBT SBR SCT SCR'.split()
    names = [f'{g}_{sign}' for g in groups for sign in 'PN'] + [g+k for g in ('RX','PRX','TX') for k in clock_data]
    lengths, spreads = {}, {}
    for n in names:
        if n not in routes:
            errors.append(f'{n} 无导出几何')
            continue
        route = routes[n]
        ensure(set(route['pins']) == nets[n], f'{n} 布线端点与网表不符')
        length = sum(math.dist(t['a'],t['b']) for t in route['segments'])
        ensure(length > 0 and abs(length-route['lengthMm']) < .00002, f'{n} 导出长度不能复算')
        lengths[n] = length
        if n.startswith(('MDI','PRX','RXC','RXEN','TXC','TXEN')) or n[:2] in ('RX','TX') and n[2:].isdigit():
            ensure(route['layers'] == [1] and not route['vias'], f'{n} 应全程顶层无过孔')
        if n.startswith('MDI'):
            ensure(length <= 20, f'{n} 超 20 mm')
        if n.startswith('PRX'):
            ensure(length <= 5, f'{n} 超 5 mm')
        if n.startswith('CAM_'):
            ensure(len(route['vias']) == 1 and length <= 40, f'{n} 换层或长度越限')
    for g in groups:
        if g+'_P' in lengths and g+'_N' in lengths:
            spread = abs(lengths[g+'_P']-lengths[g+'_N'])
            spreads[g] = round(spread,6)
            if g != 'C':  # D+/D− have shared traces. Their total copper is not the active path.
                ensure(spread < .2, f'{g} P/N 差 {spread:.4f} mm')
    report = {'status':'fail' if errors else 'pass', 'errors':errors, 'exactNets':len(checked),
              'pinChecks':sum(len(t.split()) for t in pinned.values()), 'valueChecks':len(expected),
              'routeCount':len(lengths), 'pairSkewMm':spreads,
              'lengthsMm':{n:round(x,6) for n,x in lengths.items()}}
    if len(lengths)==len(names):
        try:
            if xy is None:
                raise ValueError('未提供 J9、U5 坐标')
            report['usbCData'], branch_errors = check_usb2_c(routes,xy,branch_csv)
            errors.extend(branch_errors)
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(f'不能核验 C 口的两组触点 {exc}')
        rx = [lengths['PRX'+k]+lengths['RX'+k] for k in clock_data]
        tx = [lengths['TX'+k] for k in clock_data]
        report.update(maxMdiMm=round(max(x for n,x in lengths.items() if n.startswith('MDI')),6),
                      rxCopperSpreadMm=round(max(rx)-min(rx),6), txCopperSpreadMm=round(max(tx)-min(tx),6))
        report['mipiDataMinusClockMm'] = {}
        report['usbSsPaths'] = {}
        for port in ('CAM','CSI'):
            def avg(pair):
                return sum(lengths[f'{port}_{pair}_{p}'] for p in 'PN')/2
            for group in ('D0','D1','D2','D3'):
                delta = avg(group) - avg('CK')
                report['mipiDataMinusClockMm'][port+'_'+group] = round(delta,6)
                # A geometric regression budget only. Rockchip specifies a *delay* of <6 ps.
                ensure(abs(delta) < 0.70, f'{port} {group} 对时钟铜长偏差 {delta:.4f} mm')
        for path in ('SOT SIT SBT','SIR SBR','SOT SIT SCT TXA','SIR SCR RXB',
                     'SOT SIT SCT TXB','SIR SCR RXA'):
            pn = [sum(lengths[g+'_'+p] for g in path.split()) for p in 'PN']
            via = [sum(len(routes[g+'_'+p]['vias']) for g in path.split()) for p in 'PN']
            report['usbSsPaths'][path] = {
                'mmPN':[round(x,6) for x in pn], 'absDiffMm':round(abs(pn[0]-pn[1]),6),
                'viaCountPN':via, 'overTwoVias':max(via)>2}
        report['status'] = 'fail' if errors else 'pass'
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',nargs='?',type=Path,default=Path(__file__).resolve().parent.parent)
    root = cli.parse_args().root
    review = root/'Review'
    pcb, sch = review/'pcb-netlist.json', review/'schematic-netlist.json'
    geometry = review/'Cfit-routes.json'
    pin_csv = root/'Assembly'/'Pinmap.csv'
    def load(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))
    pins, values = read_native(load(pcb))
    other, _ = read_native(load(sch))
    routes = load(geometry)
    branch_csv = review/'USB'/'UsbBranches.csv'
    files = [pcb,sch,geometry,pin_csv]
    if branch_csv.is_file():
        files.append(branch_csv)
    else:
        branch_csv = None
    with pin_csv.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f))[1:]
        asm = {row[0]+'.'+row[1]:row[3] for row in rows}
        xy = {row[0]+'.'+row[1]:(float(row[5]),float(row[6])) for row in rows
              if row[0] in ('J9','U5')}
    report = audit(pins, values, routes['nets'],xy,branch_csv)
    if len(asm) != len(rows):
        report['errors'].append('装配引脚重复')
    if routes.get('status') != 'passed' or routes.get('issues'):
        report['errors'].append('导出布线检查未通过')

    for label, sheet in [('原理图',other),('装配',asm)]:
        diff = sorted(key for key in set(pins) | set(sheet) if pins.get(key)!=sheet.get(key))
        if diff:
            report['errors'].append(f'{label} 和 PCB 脚位不一致 {len(diff)}，前 20 项 {diff[:20]}')
    report['allPinCount'] = len(pins)
    report['sha256'] = {str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in files}
    report['status'] = 'fail' if report['errors'] else 'pass'
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(bool(report['errors']))


if __name__ == '__main__':
    sys.exit(main())
