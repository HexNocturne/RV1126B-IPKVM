#!/bin/sh
# C14, self-powered RV1126B, Linux configfs. No formatting, partitioning or automatic mounting.
set -eu
die(){ printf '%s\n' "$*" >&2; exit 1; }
root=/sys/kernel/config/usb_gadget
# Preserve the historical configfs name and lock to avoid parallel exports.
g=$root/atk_kvm_c12
[ "$(id -u)" = 0 ] || die 'Run on the RV1126B as root.'
[ -d "$root" ] || die 'Enable configfs, libcomposite and the peripheral UDC first.'
exec 9>/run/atk-kvm-c12.lock
flock -n 9 || die 'Another operation is in progress.'
status(){
    if [ ! -d "$g" ]; then echo 'unbound';return;fi
    cd "$g"
    ctrl=$(cat UDC)
    printf 'UDC=%s\n' "$ctrl"
    if [ -n "$ctrl" ]; then
        for key in state maximum_speed current_speed; do
            printf '%s=%s\n' "$key" "$(cat "/sys/class/udc/$ctrl/$key")"
        done
    fi
    if [ -d functions/mass_storage.tf ];then
        printf 'disk=%s ro=%s\n' "$(cat functions/mass_storage.tf/lun.0/file)" "$(cat functions/mass_storage.tf/lun.0/ro)"
    fi
}
cleanup(){
    [ -d "$g" ] || return 0
    cd "$g"
    if [ -n "$(cat UDC)" ];then printf '\n' >UDC;fi
    for fn in hid.mouse hid.kbd mass_storage.tf;do
        if [ -L "configs/c.1/$fn" ];then unlink "configs/c.1/$fn";fi
        if [ -d "functions/$fn" ];then rmdir "functions/$fn";fi
    done
    for d in configs/c.1/strings/0x409 configs/c.1 strings/0x409;do
        if [ -d "$d" ];then rmdir "$d";fi
    done
    cd "$root"; rmdir "$g"
}
case "${1:-}" in
 status) status;exit;;
 stop)
    lun=$g/functions/mass_storage.tf/lun.0
    if [ -d "$lun" ] && [ "$(cat "$lun/ro")" = 0 ] && [ -n "$(cat "$lun/file")" ] && [ -n "$(cat "$g/UDC")" ];then
        [ "${2:-}" = --host-ejected ] || die 'Eject the disk on the host or shut the host down first. Then use stop --host-ejected.'
    fi
    cleanup;sync;exit;;
 start) [ "$#" -ge 2 ] && [ "$#" -le 4 ] || die 'start /dev/mmcblkN [ro|rw] [disk|kvm]';;
 *) die 'Usage: kvm-gadget.sh start /dev/mmcblkN [ro|rw] [disk|kvm] | status | stop [--host-ejected]';;
esac
disk=$2
case "${3:-ro}" in ro) ro=1;; rw) ro=0;; *)die 'Use ro or rw.';;esac
profile=${4:-disk}
case "$profile" in disk|kvm) ;; *) die 'Use disk or kvm.';;esac
: "${VID:?Supply an authorized VID}" "${PID:?Supply a PID for this profile}" "${UDC:?Select the RV1126B peripheral controller}" "${SERIAL:?Set a stable board serial number}"
case "$UDC" in ''|*/*|.|..) die 'Invalid UDC';;esac
for id in "$VID" "$PID";do
    case "$id" in 0x[[:xdigit:]][[:xdigit:]][[:xdigit:]][[:xdigit:]]) ;; *)die 'Expected 0xNNNN USB IDs.';;esac
done
case "$(cat "/sys/class/udc/$UDC/maximum_speed")" in super-speed*) ;; *) die 'UDC not SuperSpeed capable. Check PHY, BSP and device tree.';;esac
[ ! -e "$g" ] || die 'A carrier gadget already exists. Eject and stop first.'
case "$disk" in /dev/mmcblk*) ;; *) die 'Specify the whole SD card.';; esac
case "${disk#/dev/mmcblk}" in ''|*[!0-9]*) die 'Specify the whole SD card.';; esac
[ -b "$disk" ] || die 'Block device unavailable'
base=${disk##*/}
[ "$(cat "/sys/class/block/$base/device/type")" = SD ] || die 'Refusing non-SD media.'
if [ "$ro" = 0 ];then [ "$(cat "/sys/class/block/$base/ro")" = 0 ] || die 'Write protected.';fi
[ -r "/sys/class/block/$base/dev" ] || die 'Cannot read the SD device number.'
[ -r /proc/swaps ] && [ -r /proc/self/mountinfo ] || die 'Cannot check mounts or swap.'
for b in "/sys/class/block/$base" "/sys/class/block/${base}p"*;do
    [ -f "$b/dev" ] || continue
    devno=$(cat "$b/dev")
    for tab in /proc/self/mountinfo /proc/[0-9]*/mountinfo;do
        [ -e "$tab" ] || continue
        awk -v d="$devno" '$3==d{exit 1}' "$tab" || { [ ! -e "$tab" ] || die "Mounted or inaccessible: $b ($tab)"; }
    done
    if grep -q "^/dev/${b##*/}[[:space:]]" /proc/swaps;then die "Swap active: $b";fi
    holders=$(ls -A "$b/holders") || die "Cannot inspect holders: $b"
    [ -z "$holders" ] || die "Held by another device: $b"
    for backing in "$root"/*/functions/mass_storage.*/lun.*/file;do
        [ -f "$backing" ] || continue
        [ "$(cat "$backing")" != "/dev/${b##*/}" ] || die 'Already exported by another gadget.'
    done
done
sync
mkdir "$g"
trap 'rc=$?; trap - EXIT HUP INT TERM; cleanup; exit "$rc"' EXIT
trap 'exit 1' HUP INT TERM
cd "$g"
printf '%s' "$VID" >idVendor;printf '%s' "$PID" >idProduct
printf 'super-speed' >max_speed
mkdir strings/0x409
printf '%s' "$SERIAL" >strings/0x409/serialnumber
printf 'KVM Lab' >strings/0x409/manufacturer
printf 'C14 SD %s' "$profile" >strings/0x409/product
mkdir configs/c.1
printf '0xc0' >configs/c.1/bmAttributes
printf '2' >configs/c.1/MaxPower
f=functions/mass_storage.tf
mkdir "$f"
printf '1' >"$f/lun.0/removable"
printf '0' >"$f/lun.0/cdrom"
printf '%s' "$ro" >"$f/lun.0/ro"
printf '0' >"$f/lun.0/nofua"
printf '%s' "$disk" >"$f/lun.0/file"
[ "$(cat "$f/lun.0/ro")" = "$ro" ] || die 'Kernel refused requested access mode'
ln -s "$g/$f" configs/c.1/
hid() {
    f=functions/hid.$1
    mkdir "$f"
    printf '1' >"$f/subclass"
    printf '%s' "$2" >"$f/protocol"
    printf '%s' "$3" >"$f/report_length"
    printf '%b' "$4" >"$f/report_desc"
    ln -s "$g/$f" configs/c.1/
}
if [ "$profile" = kvm ];then
hid kbd 1 8 '\0005\0001\0011\0006\0241\0001\0005\0007\0031\0340\0051\0347\0025\0000\0045\0001\0165\0001\0225\0010\0201\0002\0225\0001\0165\0010\0201\0001\0225\0005\0165\0001\0005\0010\0031\0001\0051\0005\0221\0002\0225\0001\0165\0003\0221\0001\0225\0006\0165\0010\0025\0000\0045\0145\0005\0007\0031\0000\0051\0145\0201\0000\0300'
hid mouse 2 3 '\0005\0001\0011\0002\0241\0001\0011\0001\0241\0000\0005\0011\0031\0001\0051\0003\0025\0000\0045\0001\0225\0003\0165\0001\0201\0002\0225\0001\0165\0005\0201\0001\0005\0001\0011\0060\0011\0061\0025\0201\0045\0177\0165\0010\0225\0002\0201\0006\0300\0300'
fi
printf '%s' "$UDC" >UDC
trap - EXIT HUP INT TERM
status
