#!/usr/bin/env python3
"""Exercise the carrier templates on synthetic files only. Requires sh and dtc."""
import configparser, json, os, runpy, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

here=Path(__file__).resolve().parent
dtc=os.environ.get('DTC','dtc')

def require(cond, why):
    if not cond:
        raise RuntimeError(why)

def syntax():
    for name in ('kvm-gadget.sh','mmc-status.sh'):
        for shell in ('sh','dash'):
            if shutil.which(shell):
                subprocess.run([shell,'-n',str(here/name)], check=True)
                print('PASS',shell,'-n',name)
    for name in ('check-vqmmc.py','verify-local.py'):
        compile((here/name).read_text(),name,'exec')
        print('PASS Python syntax',name)
    config=configparser.ConfigParser(interpolation=None)
    config.read(here/'atk-kvm-boot.service')
    start=config['Service']['ExecStart'].split()
    require(start==['/usr/local/sbin/kvm-gadget.sh','start','${CARD}','ro','disk'],'Unexpected service profile')
    require(config['Service']['ExecStop'].split()==[start[0],'stop'],'Unexpected service stop')
    print('PASS unit structure and read-only invocation (not systemd-analyze)')

def fixture_dtb(tmp):
    template=(here/'sdmmc0.example.dtsi').read_text()
    base='''
/dts-v1/;
/ {
    model = "C14 synthetic fixture";
    #address-cells = <1>;
    #size-cells = <1>;
    gpio0: gpio@1000 {
        reg = <0x1000 0x100>;
        gpio-controller;
        #gpio-cells = <2>;
    };
    sdmmc0: mmc@2000 {
        status = "disabled";
        reg = <0x2000 0x100>;
        sd-uhs-sdr12;
        sd-uhs-sdr25;
        sd-uhs-sdr50;
        sd-uhs-ddr50;
        sd-uhs-sdr104;
    };
};
'''
    board=tmp/'fixture.dtb'
    subprocess.run([dtc,'-I','dts','-O','dtb','-o',str(board),'-'],input=base+template,text=True,check=True)
    ns=runpy.run_path(str(here/'check-vqmmc.py'))
    data=ns['tree'](board)
    host,=ns['check'](data)
    require(host['vmmc']=='/regulator-tf-3v3' and host['clockLimit']==50_000_000 and not host['modes'],'incorrect TF boot profile')
    require('no-1-8-v' in host['review'] and 'host disabled' not in host['review'],'incorrect voltage or status')
    reg=data[host['vmmc']]
    phandle, pin, flags=struct.unpack('>III',reg['gpio'])
    require(pin==8 and flags==0 and phandle==ns['cell'](data['/gpio@1000']['phandle']) and 'enable-active-high' in reg,'incorrect GPIO')
    require(all(ns['cell'](reg[f'regulator-{side}-microvolt'])==3300000 for side in ('min','max')),'incorrect TF voltage')
    version=subprocess.check_output([dtc,'-v'],text=True).strip()
    print('PASS',version,'C14 template, GPIO0_B0 active high, 3.3 V, 50 MHz, UHS disabled')
    checked=json.loads(subprocess.check_output([sys.executable,str(here/'check-vqmmc.py'),str(board),'--host','/mmc@2000'],text=True))
    require(checked==[host],'DTB CLI mismatch')
    for name in ('dual','fixed','blocked','unresolved','disabled','shared','no modes'):
        extras={
            'dual':'','fixed':'','blocked':'no-1-8-v;',
            'unresolved':'/delete-property/ vqmmc-supply;','disabled':'status = "disabled";',
            'shared':'vmmc-supply = <&vq>;','no modes':'/delete-property/ sd-uhs-sdr50;'
        }[name]
        text=base+template+'''
/ {
    vq: regulator-vq {
        regulator-min-microvolt = <1800000>;
        regulator-max-microvolt = <3300000>;
    };
};
&sdmmc0 {
    /delete-property/ no-1-8-v;
    sd-uhs-sdr50;
    vqmmc-supply = <&vq>;
};
'''
        if name=='fixed':
            text+='&vq { compatible = "regulator-fixed"; };'
        if extras:
            text+='&sdmmc0 { '+extras+' };'
        subprocess.run([dtc,'-I','dts','-O','dtb','-o',str(board),'-'],input=text,text=True,check=True)
        tree=ns['tree'](board)
        root=tmp/name
        for node,props in tree.items():
            d=root/node.lstrip('/')
            d.mkdir(parents=True,exist_ok=True)
            for key,val in props.items():
                (d/key).write_bytes(val)
        require(tree==ns['tree'](root),'DTB and directory tree differ')
        row,=ns['check'](tree)
        expectation={'dual':'DT candidate','fixed':'fixed supply','blocked':'no-1-8-v',
                     'disabled':'host disabled','unresolved':'unresolved vqmmc',
                     'shared':'shared vmmc/vqmmc','no modes':'no explicit UHS mode'}[name]
        require(any(x.startswith(expectation) for x in row['review']),name+str(row['review']))
        print('PASS simulated DTB + directory',name)

def fixture_mmc(tmp):
    p=tmp/'sys/class/block/mmcblk3'
    p.mkdir(parents=True)
    card=tmp/'mmc2:0001'
    card.mkdir()
    (p/'device').symlink_to(card)
    (card/'type').write_text('SD')
    (card/'name').write_text('MOCK')
    dbg=tmp/'sys/kernel/debug/mmc2'
    dbg.mkdir(parents=True)
    (dbg/'ios').write_text('synthetic 3.3 V High Speed')
    script=(here/'mmc-status.sh').read_text().replace('/sys/','$MOCK_ROOT/sys/')
    for name,ok in [('mmcblk3',True),('mmcblk3p1',False),('mmcblk2',False),('mmcblk3',False)]:
        if name=='mmcblk3' and not ok:
            (card/'type').write_text('MMC')
        r=subprocess.run(['sh','-c',script,'sh','/dev/'+name],env=dict(os.environ,MOCK_ROOT=str(tmp)),text=True,capture_output=True)
        require((r.returncode==0)==ok and (not ok or 'host=mmc2' in r.stdout),name)
        print('PASS mock status',name,'allowed' if ok else 'refused')

def fixture_gadget(tmp):
    for d in ('sys/kernel/config/usb_gadget','sys/class/udc/test','sys/class/block/mmcblk7/device',
              'sys/class/block/mmcblk7/holders','sys/class/block/mmcblk7p1/holders','proc/self','proc/100','run','dev'):
        (tmp/d).mkdir(parents=True)
    for key,value in {
        'proc/self/mountinfo':'','proc/100/mountinfo':'','proc/swaps':'','dev/mmcblk7':'',
        'sys/class/udc/test/maximum_speed':'super-speed','sys/class/udc/test/current_speed':'super-speed',
        'sys/class/udc/test/state':'configured','sys/class/block/mmcblk7/dev':'179:0','sys/class/block/mmcblk7p1/dev':'179:1',
        'sys/class/block/mmcblk7/ro':'0','sys/class/block/mmcblk7/device/type':'SD'
    }.items():
        (tmp/key).write_text(value)
    src=(here/'kvm-gadget.sh').read_text()
    src=src.replace('$(id -u)','0').replace('flock -n 9','true').replace('[ -b "$disk" ]','[ -f "$MOCK_ROOT$disk" ]')
    src=src.replace('mkdir "$g"','mkdir "$g"; mkdir "$g/functions" "$g/configs" "$g/strings"; touch "$g/UDC"')
    src=src.replace('mkdir "$f"\nprintf','mkdir -p "$f/lun.0"\nprintf')
    src=src.replace('mkdir configs/c.1\n','mkdir configs/c.1 configs/c.1/strings\n')
    for prefix in ('/sys/','/run/','/proc/'):
        src=src.replace(prefix,'"${MOCK_ROOT}"'+prefix)
    src=src.replace('""${MOCK_ROOT}"/', '"${MOCK_ROOT}/')
    src=src.replace('sync','true').replace('rmdir ','discard ')
    src='''discard() {
    "${PYTHON}" -c 'import pathlib,sys,shutil; p=pathlib.Path(sys.argv[1]).resolve(); base=pathlib.Path(sys.argv[2]).resolve(); base in p.parents or sys.exit(2); shutil.rmtree(p)' "$1" "$MOCK_ROOT"
}
'''+src
    script=tmp/'fixture.sh'
    script.write_text(src)
    env=dict(os.environ,VID='0x1234',PID='0x5678',SERIAL='fixture',UDC='test',MOCK_ROOT=str(tmp),PYTHON=sys.executable)
    def run(*args, fail=None):
        r=subprocess.run(['sh',str(script),*args],cwd=tmp,env=env,text=True,capture_output=True)
        require((r.returncode==0) if fail is None else (r.returncode!=0 and fail in r.stderr),str((args,r.stdout,r.stderr)))
        print('PASS mock',' '.join(args),fail or 'ok')
        return r.stdout
    disk='/dev/mmcblk7'
    g=tmp/'sys/kernel/config/usb_gadget/atk_kvm_c12'
    run('start',disk+'p1',fail='Specify the whole SD card')
    typ=tmp/'sys/class/block/mmcblk7/device/type'
    typ.write_text('MMC')
    run('start',disk,fail='Refusing non-SD media')
    typ.write_text('SD')
    for key,fail,value,reset in [('proc/100/mountinfo','Mounted or inaccessible','42 0 179:1 / /mnt/sd ro',''),
                                 ('proc/swaps','Swap active','/dev/mmcblk7p1 file 100 0 -2',''),
                                 ('sys/class/block/mmcblk7/ro','Write protected','1','0'),
                                 ('sys/class/udc/test/maximum_speed','UDC not SuperSpeed','high-speed','super-speed')]:
        (tmp/key).write_text(value)
        run('start',disk,'rw',fail=fail)
        (tmp/key).write_text(reset)
    held=tmp/'sys/class/block/mmcblk7p1/holders/dm-0'
    held.touch()
    run('start',disk,fail='Held by another device')
    held.unlink()
    run('start',disk)
    require((g/'functions/mass_storage.tf/lun.0/ro').read_text()=='1' and len(list((g/'functions').iterdir()))==1,'default mode')
    require((g/'strings/0x409/product').read_text()=='C14 SD disk','product string')
    run('start',disk,fail='already exists')
    run('stop')
    run('start',disk,'rw','kvm')
    require((g/'functions/mass_storage.tf/lun.0/ro').read_text()=='0' and (g/'max_speed').read_text()=='super-speed','requested mode')
    for k,length in [('kbd',63),('mouse',50)]:
        b=(g/('functions/hid.'+k+'/report_desc')).read_bytes()
        require(len(b)==length and b.startswith(bytes([5,1])) and b[-1]==192,'HID descriptor')
        print('PASS',k,length,'bytes')
    require('current_speed=super-speed' in run('status'),'status')
    run('stop',fail='Eject the disk')
    run('stop','--host-ejected')
    require(not g.exists(),'cleanup')

if __name__=='__main__':
    syntax()
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as t:
        tmp=Path(t)
        fixture_dtb(tmp)
        fixture_mmc(tmp)
        fixture_gadget(tmp)
