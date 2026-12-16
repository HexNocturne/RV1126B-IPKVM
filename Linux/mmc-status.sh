#!/bin/sh
# Query only. Do not write media, regulators or controller registers.
set -eu
die(){ printf '%s\n' "$*" >&2;exit 1; }
test "$#" -eq 1 || die 'Usage: mmc-status.sh /dev/mmcblkN'
case "$1" in /dev/mmcblk*) ;; *) die 'Choose a whole SD card.';; esac
case "${1#/dev/mmcblk}" in ''|*[!0-9]*) die 'Choose a whole SD card.';; esac
p=/sys/class/block/${1##*/}/device
test -r "$p/type" && test "$(cat "$p/type")" = SD || die 'Expected an SD card.'
slot=$(basename "$(readlink -f "$p")")
host=${slot%%:*}
printf '%s\n' "$host" | grep -Eq '^mmc[0-9]+$' || die 'Cannot identify MMC host.'
ios=/sys/kernel/debug/$host/ios
printf 'device=%s host=%s card=%s\n' "$1" "$host" "$(cat "$p/name")"
if test -d "/sys/class/mmc_host/$host/device/of_node";then
    node=$(readlink -f "/sys/class/mmc_host/$host/device/of_node")
    printf 'device tree=%s\n' "$node"
    for prop in vmmc-supply vqmmc-supply no-1-8-v sd-uhs-sdr12 sd-uhs-sdr25 sd-uhs-sdr50 sd-uhs-ddr50 sd-uhs-sdr104;do
        if test -e "$node/$prop";then printf 'DT property: %s\n' "$prop";fi
    done
fi
test -r "$ios" || die 'MMC debugfs ios is unavailable. Check kernel settings and debugfs permissions.'
cat "$ios"
