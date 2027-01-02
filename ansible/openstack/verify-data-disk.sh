#!/usr/bin/env bash
set -euo pipefail
server=$1 volume=$2 size=$3 target=$4
[[ $(cat /sys/class/dmi/id/product_uuid) == "$server" ]]
disk=$(readlink -e "/dev/disk/by-id/virtio-${volume:0:20}")
[[ $disk == /dev/vdb && -b $disk ]]
[[ $(blockdev --getro "$disk") == 0 ]]
[[ -z $(ls -A /sys/class/block/vdb/holders) ]]
root=$(findmnt -nro SOURCE /)
parent=$(lsblk -ndo PKNAME "$root")
[[ $parent == vda && $disk != "/dev/$parent" ]]
[[ $(lsblk -nro TYPE "$disk") == disk ]]
[[ $(lsblk -ndo SERIAL "$disk") == "${volume:0:20}" ]]
[[ $(lsblk -bdno SIZE "$disk") == "$((size*1024**3))" ]]
[[ $(realpath -m "$target") == "$target" ]]
mounts=$(lsblk -nro MOUNTPOINTS "$disk")
if mountpoint -q "$target"; then
    [[ $mounts == "$target" && $(findmnt -nro SOURCE --mountpoint "$target") == "$disk" ]]
else
    [[ -z $mounts ]]
    if [[ -e $target ]]; then
        [[ -d $target && -z $(find "$target" -mindepth 1 -maxdepth 1 -print -quit) ]]
    fi
fi
signature=$(wipefs --no-act --noheadings --output TYPE "$disk" | xargs)
existing=$(awk -v path="$target" '$2==path {print $1}' /etc/fstab)
case "$signature" in
    '') [[ -z $existing && -z $mounts ]]; echo blank ;;
    ext4)
        uuid=$(blkid -s UUID -o value "$disk")
        [[ -n $uuid && ( -z $existing || $existing == "UUID=$uuid" ) ]]
        [[ $(blkid -c /dev/null -t "UUID=$uuid" -o device) == "$disk" ]]
        echo ext4 ;;
    *) exit 1 ;;
esac
