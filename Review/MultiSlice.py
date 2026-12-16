"""Read-only additional quasi-static checks for the six-layer RV1126B carrier.
By default use the archived MultiSliceInput.json and its recorded hashes. Use
--extract to re-slice actual plated and drilled geometry with production-dfm.py.
No pickle, no live EDA access. See MultiSlice.md.
"""
import argparse, collections, csv, functools, hashlib, json, math, os, runpy, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIGNAL = {1: ".gtl", 2: ".gbl", 16: ".g2"}
RETURN = {1: ".g1", 2: ".g4", 16: ".g3"}
LAYER = {1: "L1", 2: "L6", 16: "L3"}
SITES = (.25, .75)
VERSION = "rv6-multislice-v1"

def digest(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()

def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n", encoding="utf8")

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def extract(args, at_positions=None):
    import shapely as sh
    from shapely.geometry import LineString, Point
    si = read_json(args.si)
    if si.get("layerCount") != 6 or si.get("coordinateUnit") != "mm":
        raise ValueError("Expected 6-layer SI export with millimetre coordinates")
    layers, holes = {}, []
    def copper(ext, items):
        if ext in layers:
            raise ValueError("Duplicate CAM layer " + ext)
        layers[ext] = items
    def barrel(shape, details, contact_layers, names):
        holes.append((shape, tuple(contact_layers), tuple(names)))
    result = runpy.run_path(str(args.dfm))["run"](
        args.gerber, args.ipc, expected_layers=6, inspect_copper=copper, inspect_barrel=barrel)
    if result["status"] == "issues":
        raise RuntimeError("CAM issues require review before slicing: " + str(result.get("issues", [])[:3]))
    if set(SIGNAL.values()) | set(RETURN.values()) != set(layers):
        raise ValueError("Unexpected layer mapping " + repr(list(layers)))
    trees = {ext:sh.STRtree([g for g, _ in ls]) for ext, ls in layers.items()}
    drills = sh.STRtree([g for g, _, _ in holes])
    @functools.lru_cache(maxsize=4096)
    def tile(ext, idx, tx, ty):
        g = layers[ext][idx][0]
        if sh.get_num_coordinates(g) < 1000:
            return g
        return sh.clip_by_rect(g, 5*tx-2, 5*ty-2, 5*tx+7, 5*ty+7)

    def sample(point, vec, layer, name, other):
        ext = SIGNAL[layer]
        x,y = point
        p = Point(point)
        # Do not bridge a drilled void with invented trace or via copper.
        for i in drills.query(p):
            shape, _, names = holes[i]
            if shape.covers(p):
                return None, "own-drill" if name in names else "foreign-drill"
        dx,dy = vec
        line = LineString([(x-1.5*dx,y-1.5*dy),(x+1.5*dx,y+1.5*dy)])
        def intervals(layer_key, only_gnd=False):
            for idx in trees[layer_key].query(line):
                names = layers[layer_key][idx][1]
                if only_gnd and names != ("GND",):
                    continue
                geom = tile(layer_key, int(idx), math.floor(x/5), math.floor(y/5))
                for z in sh.get_parts(geom.intersection(line)):
                    if z.length < .003:
                        continue
                    a,b = sorted(round((u-x)*dx+(v-y)*dy,5) for u,v in (z.coords[0],z.coords[-1]))
                    yield a,b,names
        strips = sorted(intervals(ext))
        main = [(a,b) for a,b,ns in strips if a <= 0 <= b and name in ns]
        if len(main) != 1:
            return None, "centre-unresolved"
        companions = [(a,b) for a,b,ns in strips if other in ns and abs(a+b) < 2.5]
        mate = min(companions,key=lambda p:abs(sum(p)),default=None)
        el = [[*main[0],.5 if mate else 1.]]
        if mate:
            el.append([*mate,-.5])
        for a,b,ns in strips:
            if name not in ns and other not in ns and min(abs(a),abs(b))<1.35:
                el.append([a,b,0.])
        def plane(layer_no):
            return [[-3.45 if a<=-1.499 else a,3.45 if b>=1.499 else b]
                    for a,b,_ in sorted(intervals(RETURN[layer_no],True))]
        ref = plane(layer)
        if layer == 16:
            ref = {"upper":plane(1),"lower":ref}
        return {"electric":[LAYER[layer],el,ref],"peerCuts":len(companions)}, ""

    if at_positions is not None: return at_positions(sample)
    positions, barrel_checks, groups = [], [], []
    for grp in si["impedance"]:
        if len(grp["nets"]) != 2:
            continue
        pair = grp["nets"]
        group = os.path.commonprefix(pair).rstrip("_")
        if not group or group in groups:
            raise ValueError("Invalid or duplicate pair " + repr(pair))
        groups.append(group)
        for number, s in enumerate(grp["sections"],1):
            prefix = dict(group=group, section=number, net=s["net"], native=s["status"])
            if "holeMm" in s:
                barrel_checks.append(dict(**prefix,id=s["id"],x=s["x"],y=s["y"],drill=s["holeMm"]))
                continue
            if s["status"]=="passed" and not args.include_native_passed:
                continue
            name, layer = s["net"], s["layer"]
            other, = [n for n in pair if n != name]
            (x,y),(u,v) = s["a"],s["b"]
            length = math.hypot(u-x,v-y)
            if length <= 0 or layer not in SIGNAL:
                raise ValueError(("Unsupported section", group, number))
            vec = ((y-v)/length,(u-x)/length)
            for fraction in SITES:
                row = dict(**prefix,ids=s["ids"],target=grp["targetOhm"],layer=LAYER[layer],
                           length=round(length,7),a=s["a"],b=s["b"],fraction=fraction)
                shift = min(.03, .20*length)
                direction = 1 if fraction<.5 else -1
                initial = ""
                # A fourth attempt is on the same side, 30 µm from the midpoint.
                fallback = direction*(.25*length - min(.03,.125*length))
                for offset in dict.fromkeys((0.,direction*shift,-direction*shift,fallback)):
                    t = fraction + offset/length
                    pt = (x+(u-x)*t, y+(v-y)*t)
                    data, reason = sample(pt,vec,layer,name,other)
                    if offset == 0.:
                        initial = reason
                        row.update(x=round(pt[0],7),y=round(pt[1],7),offset=0.)
                    if data:
                        row.update(data,x=round(pt[0],7),y=round(pt[1],7),offset=round(offset,7))
                        break
                    if reason != "own-drill":
                        break
                row.update(initial=initial,unresolved="" if data else reason)
                positions.append(row)
    print(len(groups), "pairs,",len(positions),"additional sites,",len(barrel_checks),"barrel sections kept separate",flush=True)
    return dict(schema=VERSION,document=si.get("documentUuid"),source={k:digest(getattr(args,k)) for k in ("gerber","ipc","si","dfm")},
                cam=result["status"],includePassed=args.include_native_passed,groups=groups,
                sites=positions,barrels=barrel_checks)

def solve_one(job):
    folder,key = job
    if folder not in sys.path:
        sys.path.insert(0,folder)
    from Slice import solve
    from Inner import inner
    layer, el, ref = json.loads(key)
    electrodes = tuple(map(tuple,el))
    fn = inner if layer=="L3" else solve
    ref = ref if isinstance(ref,dict) else tuple(map(tuple,ref))
    try:
        z7,_ = fn(electrodes,ref,7)
        z13,ps = fn(electrodes,ref,13)
        if not all(math.isfinite(k) and k>0 for k in (z7,z13,ps)):
            raise ArithmeticError("nonphysical result")
        return [round(z7,5),round(z13,5),round(ps,6)]
    except (ArithmeticError,ValueError) as error:
        return str(error)

def model_key(e):
    return json.dumps(e,sort_keys=True,separators=(",",":"))

def run_fields(data,solver,jobs):
    # Deduplicate only identical geometry at the exact stored precision.
    keys = list(dict.fromkeys(model_key(s["electric"]) for s in data["sites"] if "electric" in s))
    print("unique geometries",len(keys),"workers",jobs,flush=True)
    payload = [(str(solver.resolve()),k)for k in keys]
    if jobs>1:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            values = list(pool.map(solve_one,payload,chunksize=6))
    else:
        values = list(map(solve_one,payload))
    return dict(zip(keys,values))

def write_csv(path, headings, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(headings.split())
        w.writerows(rows)

def summarize(data, values, out, solver):
    rows, totals = [], []
    counters = {g:collections.Counter() for g in data["groups"]}
    paired = collections.defaultdict(list)
    for s in data["barrels"]:
        counters[s["group"]]["barrels"] += 1
    for s in data["sites"]:
        c=counters[s["group"]]
        c["sites"]+=1
        prefix=[s["group"],s["section"],s["net"],s["layer"],"/".join(s["ids"]),s["fraction"],s["offset"],s["x"],s["y"]]
        status = s["unresolved"]
        if not status:
            electric = s["electric"]
            ans = values[model_key(electric)]
            if isinstance(ans,str):
                status = "field-error"
        key=(s["group"],s["section"])
        if status:
            c["unresolved"]+=1
            c[status]+=1
            paired[key].append(None)
            rows.append([*prefix,status]+[""]*12)
            continue
        c["solved"]+=1
        c["relocated" if s["offset"] else "direct"]+=1
        z7,z13,ps = ans
        dual=s["peerCuts"]>0
        mode="双导体" if dual else "单臂代理"
        c["dual" if dual else "single"]+=1
        if s["peerCuts"]>1:
            c["multiPeer"]+=1
        nominal=s["target"] if dual else s["target"]/2
        a,b=(100*(z/nominal-1) for z in (z7,z13))
        flip=any((abs(a)>t)!=(abs(b)>t) for t in (10,20))
        c["meshFlip"]+=int(flip)
        c["over10"]+=int(abs(b)>10.)
        c["over20"]+=int(abs(b)>20.)
        c["maxAbsPct"]=max(c["maxAbsPct"],round(abs(b),5))
        paired[key].append((mode,abs(b)))
        rows.append([*prefix,"偏移" if s["offset"] else "原位",mode,s["peerCuts"],nominal,z7,z13,
                     round(abs(z13-z7),5),round(b,5),int(abs(b)>10),int(abs(b)>20),int(flip),ps,s["initial"]])
    for (name,section), sides in paired.items():
        if len(sides)!=2:
            raise ValueError((name,section,"missing partner sample"))
        c=counters[name]
        c["sections"]+=1
        c["dualSiteSections" if None not in sides else "partialSections"]+=1
        c["noSiteSections"]+=int(sides==[None,None])
        c["changedMode"]+=int(None not in sides and sides[0][0]!=sides[1][0])
        for t in (10,20):
            c[f"sectionsOver{t}"]+=int(any(z is not None and z[1]>t for z in sides))
            c[f"split{t}"]+=int(None not in sides and (sides[0][1]>t)!=(sides[1][1]>t))
    keys="sections barrels sites direct relocated solved unresolved dual single multiPeer over10 over20 meshFlip dualSiteSections partialSections noSiteSections changedMode sectionsOver10 sectionsOver20 split10 split20 maxAbsPct".split()
    table={}
    for g,c in counters.items():
        if not (c["sites"]==2*c["sections"]==c["solved"]+c["unresolved"] and
                c["solved"]==c["dual"]+c["single"]==c["direct"]+c["relocated"]):
            raise ValueError(("sample accounting",g))
        table[g]={k:c[k] for k in keys}
        totals.append([g,*table[g].values()])
    write_csv(out/"MultiSlice.csv",
        "组 原始序号 网络 层 段ID 计划比例 轴向偏移mm Xmm Ymm 位置状态 模型 同层对侧铜段数 目标Ω 粗解Ω 细解Ω 网格差Ω 有符号偏差百分比 超10 超20 网格判定翻转 传播ps每mm 原位受阻原因",rows)
    write_csv(out/"MultiSlice35.csv",
        "组 分析段数 独立过孔项 计划点 原位求解 偏移求解 有数值 无数值 双导体点 单臂点 多个对侧铜段 超10点 超20点 网格翻转点 两点有解段 未满两点段 无解段 两点模型不同段 至少一点超10段 至少一点超20段 两点跨10段 两点跨20段 最大绝对偏差百分比",totals)
    sums={k:sum(d[k] for d in table.values()) for k in keys}
    sums["maxAbsPct"]=max(d["maxAbsPct"] for d in table.values())
    meta=dict(schema=VERSION,source=data["source"],document=data["document"],cam=data["cam"],
              solver={f:digest(solver/f) for f in ("Slice.py","Inner.py")},includePassed=data["includePassed"],
              groups=len(table),uniqueFields=len(values),summary=sums,
              unresolved=dict(collections.Counter(row[9]for row in rows if row[9] not in ("原位","偏移"))),
              byGroup=table)
    write_json(out/"MultiSlice.json",meta)
    print(json.dumps(sums,ensure_ascii=False),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract",action="store_true",help="read Gerber/IPC and Cfit-si.json")
    parser.add_argument("--include-native-passed",action="store_true")
    parser.add_argument("--input",type=Path,default=HERE/"MultiSliceInput.json")
    parser.add_argument("--solver",type=Path,default=HERE)
    parser.add_argument("--si",type=Path,default=HERE/"Cfit-si.json")
    parser.add_argument("--gerber",type=Path,default=HERE.parent/"Prototype/C17-Gerber.zip")
    parser.add_argument("--ipc",type=Path,default=HERE/"board.356")
    parser.add_argument("--dfm",type=Path,default=Path.home()/".codex/skills/jlc-pcb-cli/scripts/production-dfm.py")
    parser.add_argument("--out",type=Path,default=HERE)
    parser.add_argument("--jobs",type=int,default=min(os.cpu_count() or 1,4))
    args=parser.parse_args()
    if args.jobs<1 or (args.include_native_passed and not args.extract):
        parser.error("positive --jobs required, --include-native-passed requires --extract")
    args.out.mkdir(parents=True,exist_ok=True)
    if args.extract:
        data=extract(args)
        write_json(args.out/"MultiSliceInput.json",data)
    else:
        data=read_json(args.input)
        if data.get("schema")!=VERSION:
            raise ValueError("Unknown site input version")
        for k in ("si","gerber","ipc"):
            path=getattr(args,k)
            if path.exists() and digest(path)!=data["source"][k]:
                raise ValueError(f"Stored slice source mismatch for {path}, use --extract")
    values=run_fields(data,args.solver,args.jobs)
    summarize(data,values,args.out,args.solver)

if __name__=="__main__":
    main()
