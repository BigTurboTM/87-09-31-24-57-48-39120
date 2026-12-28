#!/bin/bash
# Runs the helper as it runs on a handheld: a disk whose userdata holds an F2FS, mounted at /data through a device
# mapping as Android's encryption has it. Needs root and a kernel with F2FS. Uses a loop device and /data, /dev/block.
set -euo pipefail

[[ ! -e /data && ! -e /dev/block/by-name ]] || { echo "/data or /dev/block/by-name exists already"; exit 1; }
work=$(mktemp -d)
loop=
cleanup() {
    umount /data 2>/dev/null || true
    dmsetup remove check-userdata 2>/dev/null || true
    [[ -z $loop ]] || { losetup -d "$loop"; rm -f "/dev/block/${loop##*/}"; }
    rm -rf "$work" /dev/block/by-name
    rmdir /data 2>/dev/null || true
}
trap cleanup EXIT

cc -Wall -Wextra -Werror -o "$work/check" "$(dirname "$0")/../helper/check.c"
truncate -s 3G "$work/disk"
sgdisk -n1:2048:+8M -c1:misc -n2:0:+8M -c2:abl_a -n3:0:+8M -c3:abl_b -n4:0:+2G -c4:userdata "$work/disk" >/dev/null
loop=$(losetup -fP --show "$work/disk")
udevadm settle
mkdir -p /dev/block/by-name /data
ln -s "$loop" "/dev/block/${loop##*/}"
n=0
for name in misc abl_a abl_b userdata; do ln -s "${loop}p$((++n))" "/dev/block/by-name/$name"; done
printf 'OABLIMG1SM8550' | dd of="${loop}p2" conv=notrunc status=none
mkfs.f2fs -q "${loop}p4" >/dev/null
# As Android's fsck leaves it: the time in the first copy's version field, but not in the second's.
printf 'time' | dd of="${loop}p4" bs=1 seek=$((1024 + 1668 + 252)) conv=notrunc status=none
echo "0 $(blockdev --getsz "${loop}p4") linear ${loop}p4 0" | dmsetup create check-userdata
mount -t f2fs /dev/mapper/check-userdata /data
head -c 50M /dev/urandom >/data/file
sync
before=$(sha256sum /data/file "${loop}p1" "${loop}p2" "${loop}p3"; head -c 1M "$loop" | sha256sum; head -c 8192 "${loop}p4" | sha256sum)

answer=$("$work/check")
tr '|' '\n' <<<"$answer"
for want in uid=0 data_type=f2fs data_map=encrypted f2fs_copies=same shrink=yes table=good userdatas=1 after_userdata= \
    write_disk=yes write_abl_a=yes write_misc=yes abl_a=OpenABL abl_b=other end=1; do
    grep -qxF "$want" <(tr '|' '\n' <<<"$answer") || { echo "FAIL: no $want"; exit 1; }
done

# Another user gets no answer from the kernel, rather than a wrong one.
chmod 755 "$work" "$work/check"
! setpriv --reuid 65534 --clear-groups "$work/check" | tr '|' '\n' | grep -x shrink=yes || { echo "FAIL: shrink without root"; exit 1; }

sync
after=$(sha256sum /data/file "${loop}p1" "${loop}p2" "${loop}p3"; head -c 1M "$loop" | sha256sum; head -c 8192 "${loop}p4" | sha256sum)
[[ $before == "$after" ]] || { echo "FAIL: something was changed"; exit 1; }
umount /data
fsck.f2fs /dev/mapper/check-userdata >"$work/fsck" || { cat "$work/fsck"; exit 1; }
echo "All good, and nothing was changed."
