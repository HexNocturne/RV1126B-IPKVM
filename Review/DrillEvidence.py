"""Reconcile unavailable 2-D samples with actual plated holes and local 3-D models.
See DrillEvidence.md. Report-only by default. Optional --recompute uses the board
package's trusted Cell.py and a locally compiled cell.dylib (see Cell.py).
"""
from pathlib import Path
import argparse, collections, csv, hashlib, importlib.util, json, math, os, re, sys, zipfile
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
COORD_TOL = 0.00003
IPC_TOL = 0.004
LN = {1:"L1",16:"L3",2:"L6"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def rows(file):
    with file.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.reader(f))[1:]

def require(ok,message):
    if not ok:
        raise ValueError(message)

def one(items,label):
    items=list(items)
    require(len(items)==1,f"{label} has {len(items)} matches")
    return items[0]

def drill_files(gerber):
    # EasyEDA Pro exports both the complete PTH file and its via-only subset.
    # Keep them separate. These boards use absolute, decimal, metric coordinates.
    def parse(z,name):
        lines=z.read(name).decode("ascii").splitlines()
        require("G90" in lines and "METRIC,LZ,0000.00000" in lines and
                ";TYPE=PLATED" in lines and "G91" not in lines, "Unsupported NC format in "+name)
        tools={}
        records=[]
        for i,s in enumerate(lines,1):
            tool=re.fullmatch(r"T(\d+)C([.0-9]+)",s)
            if tool:
                tools[tool[1]]=float(tool[2])
            elif re.fullmatch(r"T\d+",s):
                d=tools[s[1:]]
            elif s.startswith("X") and "G85" not in s:
                hit=re.fullmatch(r"X(-?\d+\.\d+)Y(-?\d+\.\d+)",s)
                require(hit is not None,"Unexpected drill record "+s)
                records.append((float(hit[1]),float(hit[2]),d,i))
        return records
    with zipfile.ZipFile(gerber)as z:
        return (parse(z,"Drill_PTH_Through.DRL"),parse(z,"Drill_PTH_Through_Via.DRL"))

def ipc_drills(file):
    lines=file.read_text(encoding="utf-8-sig").splitlines()
    require(any("UNITS  CUST 0" in t for t in lines),"Expected IPC-D-356A in 0.0001 inches")
    for number,t in enumerate(lines,1):
        if t.startswith("317") and t[32]=="D" and t[37]=="P":
            ref,pin=t[20:26].strip(),t[27:31].strip()
            yield (int(t[42:49])*.00254,int(t[50:57])*.00254,int(t[33:37])*.00254,
                   t[3:17].strip(),ref if ref=="VIA" else ref+"."+pin,number)

def within(h,pt,diam,tol):
    return math.dist(h[:2],pt)<=tol and abs(h[2]-diam)<=tol

def values(row,via):
    q=tuple(map(float,row[6:11] if via else row[7:10]))
    a,b,c,d,delta=q if via else (q[0],None,q[1],None,q[2])
    require(all(math.isfinite(x) and x>=0 for x in q) and min(a,c)>0,"Invalid capacitance")
    require(abs(abs(a-c)-delta)<(2e-7 if via else 2e-6),"Inconsistent mesh delta")
    return [a,c,delta,round(100*delta/c,5),b,d]

def collect(args):
    root=args.review
    multi=args.multi or root
    ipc=args.ipc or root/"board.356"
    sources=dict(gerber=args.gerber,ipc=ipc,si=root/"Cfit-si.json",routes=root/"Cfit-routes.json",
                 sites=multi/"MultiSliceInput.json",samples=multi/"MultiSlice.csv",cell=root/"Cell.csv",
                 holecap=root/"HoleCap.csv")
    digests={k:digest(p)for k,p in sources.items()}
    data=read(sources["sites"])
    for k in ("gerber","ipc","si"):
        require(data["source"][k]==digests[k],"Mismatched MultiSlice source "+k)
    si=read(sources["si"])
    routes=read(sources["routes"])
    require(data["document"]==si["documentUuid"]==routes["pcbUuid"],"Different PCB documents")
    physical, via_subset=drill_files(args.gerber)
    contacts=list(ipc_drills(ipc))
    cells=rows(sources["cell"])
    caps=rows(sources["holecap"])
    sites=[s for s in data["sites"] if s["unresolved"]=="own-drill"]
    pending=[x for x in rows(sources["samples"])if x[9]=="own-drill"]
    require(len(pending)==len(sites),"Unmatched drill count")
    evidence, jobs, holes = [],{},set()
    for site in sites:
        group,number,net=site["group"],site["section"],site["net"]
        sample=one((z for z in pending if (z[0],int(z[1]),z[2],float(z[5]))==
                    (group,number,net,site["fraction"])),"MultiSlice row")
        require(not any(sample[10:]),"Do not mix drill evidence and 2-D values")
        gr=one((g for g in si["impedance"] if net in g["nets"] and len(g["nets"])==2),"signal group")
        seg=gr["sections"][number-1]
        require(seg["ids"]==site["ids"] and net==seg["net"] and LN[seg["layer"]]==site["layer"]==sample[3],
                "Segment identity mismatch")
        def on_segment(f):
            return tuple(a+(b-a)*f for a,b in zip(seg["a"],seg["b"]))
        pt=on_segment(site["fraction"])
        require(abs(site["offset"])<1e-9 and math.dist(pt,(site["x"],site["y"]))<2e-7
                and math.dist(pt,tuple(map(float,sample[7:9])))<2e-7,"Unresolved sample moved")
        x,y,d,ncline=one((h for h in physical if math.dist(pt,h[:2])<=h[2]/2),"NC hole at sample")
        X,Y,D,ipcnet,label,ipcline=one((h for h in contacts if within(h,(x,y),d,IPC_TOL)),"IPC hole at NC centre")
        require(ipcnet==net,"Foreign IPC net at drill")
        via=label=="VIA"
        def cell(key,centre):
            pos,q=one(((i,z)for i,z in enumerate(cells)
                      if (z[0],int(z[1]),z[2])==(group,key,net)),"Cell.csv")
            require(math.dist(tuple(map(float,q[3:5])),centre)<=COORD_TOL,"Mismatched Cell centre")
            jobs["cell",pos]=q
            return q
        mid=cell(number,on_segment(.5))
        require(mid[5]!="过孔","Expected a 3-D cell at the segment midpoint")
        midval=values(mid,True)
        origins=[b for b in data["barrels"] if b["net"]==net and within((b["x"],b["y"],b["drill"]),(x,y),d,COORD_TOL)]
        subset=[h for h in via_subset if within(h,(x,y),d,COORD_TOL)]
        if via:
            via_line=one(subset,"via subset")[3]
            v=one(origins,"native via")
            key=v["section"]
            s=gr["sections"][key-1]
            require(group==v["group"] and s["net"]==net and s["id"]==v["id"] and
                    within((s["x"],s["y"],s["holeMm"]),(x,y),d,COORD_TOL),"Native via mismatch")
            one((t for t in routes["nets"][net]["vias"] if math.dist(t,(x,y))<=COORD_TOL),"centreline via")
            row=cell(key,(x,y))
            require(row[5]=="过孔","Wrong via cell category")
            source,tag="Cell.csv",str(key)
        else:
            require(not origins and not subset and label in routes["nets"][net]["pins"],"Inconsistent PTH pin")
            pos,row=one(((i,z)for i,z in enumerate(caps)if z[:3]==[args.version,net,label]
                        and within(tuple(map(float,z[3:6])),(x,y),d,COORD_TOL)),"PTH HoleCap.csv")
            jobs["pth",pos]=row
            via_line,source,tag="","HoleCap.csv",label
        holeval=values(row,via)
        holes.add((net,x,y,d,label))
        offset=math.dist(pt,(x,y))
        evidence.append([group,number,net,site["layer"],site["fraction"],*map(lambda a:round(a,7),pt),
                         "own-drill",label,x,y,d,round(offset,7),round(d/2-offset,7),
                         ncline,via_line,ipcline,source,tag,*holeval,mid[5],*midval[:3]])
    unique=collections.Counter("via" if h[-1]=="VIA" else "pth" for h in holes)
    summary=dict(version=args.version,document=data["document"],source=digests,samples=len(evidence),
                 segments=len({(z[0],z[1]) for z in evidence}),viaSamples=sum(z[8]=="VIA" for z in evidence),
                 pthSamples=sum(z[8]!="VIA" for z in evidence),uniqueHoles=len(holes),
                 uniqueVias=unique["via"],uniquePTH=unique["pth"],fieldCases=len(jobs),
                 otherUnresolved=sum(bool(z["unresolved"]) and z["unresolved"]!="own-drill" for z in data["sites"]),
                 maxViaMeshDeltaPf=max((z[21] for z in evidence if z[8]=="VIA"),default=None),
                 maxPTHMeshDeltaPf=max((z[21] for z in evidence if z[8]!="VIA"),default=None),
                 recomputed=False)
    return evidence,jobs,summary

def recompute(root, jobs, summary, workers):
    import numpy as np
    # Explicit opt-in only. Cell.py reads ./cell.dylib, relative to its folder.
    root=root.resolve()
    for name in ("Cell.py","Cell.cpp","Cells.npz","Holes.npz"):
        summary["source"][name]=digest(root/name)
    modspec=importlib.util.spec_from_file_location("board_cell", root/"Cell.py")
    mod=importlib.util.module_from_spec(modspec)
    cwd=os.getcwd()
    try:
        sys.dont_write_bytecode=True
        os.chdir(root)
        modspec.loader.exec_module(mod)
    finally:
        os.chdir(cwd)
    work=[]
    for kind,file,labels in (("cell","Cells.npz","cases"),("pth","Holes.npz","rows")):
        with np.load(root/file,allow_pickle=False) as archive:
            metadata=archive[labels].tolist()
            A,B=archive["coarse"],archive["fine"]
            for (typ,pos),row in jobs.items():
                if typ!=kind:
                    continue
                k=one((j for j,tag in enumerate(metadata)if tag==row[:len(tag)]),"voxel metadata")
                coarse,fine=A[k],B[k]
                for grid in (coarse,fine):
                    require(grid.ndim==3 and grid.shape[0]==7 and np.any(grid==1),"Empty field problem")
                    if kind=="pth" or row[5]=="过孔":
                        require(grid[6,grid.shape[1]//2,grid.shape[2]//2]==1,"Missing driven barrel at centre")
                work.append((kind,row,coarse,fine))
    require(len(work)==len(jobs),"Missing 3-D grid metadata")
    def calculate(job):
        kind,row,A,B=job
        z=mod.run(([],A,B))
        if kind=="cell":
            expected=list(map(float,row[6:12]))
            actual=z[:6]
            tol=2e-7
        else:
            require(z[0]==z[1] and z[2]==z[3],"Unexpected second PTH drive")
            expected=list(map(float,row[7:10]))
            actual=[round(z[0]*4,6),round(z[2]*4,6),round(abs(z[0]-z[2])*4,6)]
            tol=2e-6
        err=max(abs(a-b) for a,b in zip(expected,actual))
        require(err<=tol,("Cell re-solve mismatch",row[:6],expected,actual))
        return err
    with ThreadPoolExecutor(max_workers=workers)as pool:
        diffs=list(pool.map(calculate,work))
    summary.update(recomputed=True,matchedFieldCases=len(diffs),maxReplayDifferencePf=max(diffs,default=0.))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--review",type=Path,default=HERE)
    cli.add_argument("--multi",type=Path,help="Folder containing MultiSliceInput.json and MultiSlice.csv")
    cli.add_argument("--gerber",type=Path)
    cli.add_argument("--ipc",type=Path)
    cli.add_argument("--version",default="C16")
    cli.add_argument("--out",type=Path)
    cli.add_argument("--recompute",action="store_true")
    cli.add_argument("--jobs",type=int,default=4)
    args=cli.parse_args()
    if args.jobs<1:
        cli.error("positive --jobs required")
    out=args.out or args.review
    args.gerber=args.gerber or args.review.parent/"Prototype"/(args.version+"-Gerber.zip")
    evidence,jobs,summary=collect(args)
    if args.recompute:
        recompute(args.review,jobs,summary,args.jobs)
    heads=("组 线段序号 网络 层 计划比例 Xmm Ymm 二维状态 孔标识 孔心Xmm 孔心Ymm 孔径mm 距孔心mm 至孔边内余量mm "
           "总钻带行 过孔钻带行 IPC行 孔心来源 孔序号或引脚 孔C40pF 孔C30pF 两网格差pF 差占C30百分比 "
           "同相C40pF 同相C30pF 线段中点区域 中点反相C40pF 中点反相C30pF 中点网格差pF").split()
    require(all(len(r)==len(heads)for r in evidence),"Inconsistent row width")
    out.mkdir(parents=True,exist_ok=True)
    with (out/"DrillEvidence.csv").open("w",encoding="utf-8-sig",newline="")as f:
        writer=csv.writer(f)
        writer.writerow(heads)
        writer.writerows(evidence)
    (out/"DrillEvidence.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in summary.items()if k!="source"}))
if __name__=="__main__":
    main()
