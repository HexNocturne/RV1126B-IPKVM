"""Correct the C14 paste artwork only when LCEDA emits both J1 patterns.

Usage: python stencil_fallback.py original.zip C14-Gerber.zip --report changes.json
   or: python stencil_fallback.py original.zip C14-STENCIL-ONLY.GTP
Keep the Gerber zip immutable. Refuses any pattern other than 240 exact J1
overlaid full-pad flashes and the 240 desired stencil windows.
"""
from pathlib import Path
from zipfile import ZipFile
import argparse, re, runpy, hashlib, json, io, zlib, struct
from shapely.geometry import box
from shapely.ops import unary_union

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('gerber', type=Path)
parser.add_argument('dest', type=Path)
parser.add_argument('--report', type=Path, help='SHA-256 comparison JSON')
parser.add_argument('--dfm', type=Path, default=Path.home()/'.codex/skills/jlc-pcb-cli/scripts/production-dfm.py')
args = parser.parse_args()
gerber, dest = args.gerber, args.dest
if dest.suffix.lower() not in ('.gtp', '.zip'):
    raise ValueError('Output must be a new .GTP or .zip file')
if dest.exists() or (args.report and (args.report.exists() or args.report.resolve()==dest.resolve())):
    raise FileExistsError('Use a new output and report name, preserving native Gerber data')
blob = gerber.read_bytes()
with ZipFile(io.BytesIO(blob)) as z:
    if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
        raise ValueError('Invalid archive or duplicate names')
    name, = [f for f in z.namelist() if f.lower().endswith('.gtp')]
    old = z.read(name)
if b'%FSLAX45Y45*%' not in old or b'%MOMM*%' not in old:
    raise ValueError('Expected absolute metric 4:5 LCEDA output')
target, = re.findall(rb'%ADD([0-9]+)R,0\.25X1\.8\*%', old)
centers, cuts, windows = set(), [], []
for x0,y0 in [(3605000,3702600),(3608800,7200000)]:
    for row in range(2):
        for col in range(60):
            a,b = x0+col*50000, y0+row*500000
            centers.add((a,b))
            x,y = a/1e5,b/1e5
            cuts.append(box(x-.125,y-.90,x+.125,y+.90))
            yc = y + (.225 if row else -.225)
            windows.append(box(x-.115,yc-.675,x+.115,yc+.675))
seen = set()
out = []
aperture = None
for line in old.splitlines(keepends=True):
    m = re.fullmatch(rb'G54D(\d+)\*',line.strip())
    if m:
        aperture = m[1]
    hit = re.fullmatch(rb'G01X(\d+)Y(\d+)D03\*',line.strip())
    if hit and aperture == target:
        center = int(hit[1]), int(hit[2])
        if center in centers:
            if center in seen:
                raise ValueError('Duplicate full-pad flash')
            seen.add(center)
            continue
    out.append(line)
if len(seen)!=240 or seen!=centers:
    raise ValueError(f'Found {len(seen)} full-pad flashes, expected 240. Check native GTP first.')
new = b''.join(out)
dfm = runpy.run_path(str(args.dfm))
art0, art1 = [dfm['composed'](s.decode('utf-8-sig')) for s in [old,new]]
cut_area, target_area = unary_union(cuts), unary_union(windows)
difference = art0.difference(cut_area).union(target_area).symmetric_difference(art1)
if difference.area > .0001:
    raise ValueError(f'Unexpected change {difference.area} mm^2 in output artwork')
for a,b in zip(cuts,windows):
    if a.difference(art0).area>.00001 or b.symmetric_difference(art1.intersection(a)).area>.00001:
        raise ValueError('Source pattern, replacement shape or position differ from P5K template')

def corrected_archive(source, filename, payload):
    """Narrow C14 non-ZIP64, no descriptor case. Copy unrelated local records intact."""
    with ZipFile(io.BytesIO(source)) as z:
        info = z.getinfo(filename)
        idx = z.infolist()
        base, cd = info.header_offset, z.start_dir
        if (info.compress_type!=8 or info.flag_bits & ~0x800 or z.comment or
                source[base:base+4] != b'PK\x03\x04' or source[-22:-18] != b'PK\x05\x06'
                or struct.unpack_from('<I', source, len(source)-6)[0]!=cd):
            raise ValueError('Expected LCEDA single-volume ZIP with deflated GTP and explicit lengths')
    compressed = zlib.compressobj(level=9,wbits=-15)
    packed = compressed.compress(payload) + compressed.flush()
    sizes = (zlib.crc32(payload),len(packed),len(payload))
    start = base+30+sum(struct.unpack_from('<HH',source,base+26))
    end = start+info.compress_size
    if zlib.decompress(source[start:end],-15)!=old:
        raise ValueError('Unrecognized GTP local record')
    delta = len(packed)-info.compress_size
    local = bytearray(source[base:start])
    struct.pack_into('<III',local,14,*sizes)
    tail = bytearray(source[cd:])
    p=0
    for entry in idx:
        if tail[p:p+4] != b'PK\x01\x02':
            raise ValueError('Unsupported central directory record')
        offset, = struct.unpack_from('<I',tail,p+42)
        if offset!=entry.header_offset:
            raise ValueError('Unexpected local-record offset')
        if offset == base:
            struct.pack_into('<III',tail,p+16,*sizes)
        elif offset > base:
            struct.pack_into('<I',tail,p+42,offset+delta)
        p += 46+sum(struct.unpack_from('<HHH',tail,p+28))
    if p!=len(tail)-22:
        raise ValueError('Unsupported central directory trailer')
    struct.pack_into('<I',tail,p+16,cd+delta)
    return source[:base]+local+packed+source[end:cd]+tail

def local_records(data,z):
    idx = sorted(z.infolist(),key=lambda t:t.header_offset)
    ends = [t.header_offset for t in idx[1:]]+[z.start_dir]
    return {i.filename:data[i.header_offset:end] for i,end in zip(idx,ends)}

def digest(data):
    return hashlib.sha256(data).hexdigest()

report = dict(nativeGerberSha256=digest(blob), originalGtpSha256=digest(old),
              finalGtpSha256=digest(new), removedFlashes=len(seen),
              stencilThicknessUm=120, apertureMm=[.23,1.35], rowOffsetMm=.225,
              unexpectedAreaChangeMm2=round(difference.area,9))
result = new
if dest.suffix.lower()=='.zip':
    result = corrected_archive(blob,name,new)
    rows, changed = [], []
    with ZipFile(io.BytesIO(blob)) as before, ZipFile(io.BytesIO(result)) as after:
        if after.testzip() or before.namelist()!=after.namelist() or after.read(name)!=new:
            raise ValueError('Output ZIP failed file list, CRC or GTP verification')
        original, final = local_records(blob,before), local_records(result,after)
        for item in before.namelist():
            a, b = before.read(item), after.read(item)
            rows.append(dict(member=item, nativeSha256=digest(a), finalSha256=digest(b),
                             bytesIdentical=(a==b), localRecordIdentical=(original[item]==final[item])))
            if a!=b or original[item]!=final[item]:
                changed.append(item)
    if changed != [name]:
        raise ValueError(f'Unexpected changes: {changed}')
    report.update(finalGerberSha256=digest(result),changedMembers=changed,
                  unchangedMembers=len(rows)-1,members=rows)
report['status']='passed'
with dest.open('xb') as f:
    f.write(result)
text = json.dumps(report,ensure_ascii=False,indent=2)
if args.report:
    with args.report.open('x',encoding='utf-8') as file:
        file.write(text+'\n')
print(text)
