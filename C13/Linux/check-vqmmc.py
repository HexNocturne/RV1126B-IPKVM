#!/usr/bin/env python3
"""Read-only check of an ATK DTB or a live /sys/firmware/devicetree/base.
Use --host /.../mmc@... to select the controller. No regulator writes.
"""
import struct, argparse,json
from pathlib import Path
def cell(b):return struct.unpack('>I',b)[0]if len(b)==4 else None
def txt(b):return b.rstrip(b'\0').decode(errors='replace').replace('\0',',')
def tree(f):
 if f.is_dir():
  return {'/'+d.relative_to(f).as_posix().strip('.'): {p.name:p.read_bytes()for p in d.iterdir()if p.is_file()}for d in [f,*f.rglob('*')]if d.is_dir()}
 b=f.read_bytes()
 magic,size,offset,strings,_,_,_,_,ns,nd=struct.unpack('>10I',b[:40])
 if magic!=0xd00dfeed or max(strings+ns,offset+nd)>size or size>len(b):raise ValueError('not a complete DTB')
 data=b[offset:offset+nd];s=b[strings:strings+ns];i=0;stack=[];nodes={}
 def word():
  nonlocal i
  n=struct.unpack_from('>I',data,i)[0];i+=4;return n
 while i<len(data):
  t=word()
  if t==1:
   end=data.index(0,i);stack.append(txt(data[i:end]));i=(end+4)&~3;nodes['/'.join(stack)or '/']={}
  elif t==2:stack.pop()
  elif t==3:
   n=word();j=word();name=txt(s[j:s.index(0,j)])
   if i+n>len(data):raise ValueError('short property')
   nodes['/'.join(stack)or '/'][name]=data[i:i+n];i=(i+n+3)&~3
  elif t==4:continue
  elif t==9 and not stack:return nodes
  else:raise ValueError('invalid DT structure')
 raise ValueError('missing end tag')
def check(N,host=None):
 handles={cell(d[k]):p for p,d in N.items()for k in ('phandle','linux,phandle') if k in d and cell(d[k])}
 for p,d in N.items():
  if host and host!=p:continue
  if not host and not (p.rsplit('/',1)[-1].startswith(('mmc@','sdhci@','sdmmc@'))or 'vqmmc-supply'in d):continue
  off=any(txt(N.get('/'+'/'.join(p.strip('/').split('/')[:i]),{}).get('status',b'okay')) not in ('okay','ok') for i in range(1,len(p.split('/'))))
  m=handles.get(cell(d.get('vqmmc-supply',b'')));r=N.get(m,{})
  lo,hi=[cell(r.get('regulator-'+k+'-microvolt',b''))for k in ('min','max')]
  flags=sorted(k for k in d if k.startswith('sd-uhs-'))
  reasons=[]
  if off:reasons.append('host disabled')
  if 'no-1-8-v'in d:reasons.append('no-1-8-v')
  if 'non-removable'in d:reasons.append('verify slot identity')
  if not flags:reasons.append('no explicit UHS mode')
  if not m:reasons.append('unresolved vqmmc')
  if r.get('status',b'okay').rstrip(b'\0') not in (b'okay',b'ok'):reasons.append('regulator disabled')
  if b'regulator-fixed'in r.get('compatible',b''):reasons.append('fixed supply')
  if not (lo and hi and lo<=1800000 and hi>=3300000):reasons.append('1.8 and 3.3 V span not established')
  if m and d.get('vqmmc-supply')==d.get('vmmc-supply'):reasons.append('shared vmmc/vqmmc')
  yield dict(host=p,model=txt(N.get('/',{}).get('model',b'')),modes=flags,clockLimit=cell(d.get('max-frequency',b'')),vmmc=handles.get(cell(d.get('vmmc-supply',b''))),vqmmc=m,regulator=txt(r.get('regulator-name',b'')),uV=[lo,hi],review=reasons or ['DT candidate only, verify schematic, CMD11, waveforms and Linux ios'])
if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('source',type=Path,nargs='?',default=Path('/sys/firmware/devicetree/base'));a.add_argument('--host')
 args=a.parse_args();rows=list(check(tree(args.source),args.host))
 if not rows:raise SystemExit('No matching MMC host. Check source and path.')
 print(json.dumps(rows,indent=2,ensure_ascii=False))
