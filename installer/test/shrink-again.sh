#!/bin/sh
# Shrinks an F2FS in use again and again: shrink-again.sh INSTALL-HELPER ROUNDS [FILES LINUX-SIZE]
# FILES of 100 MB are written, and all but the last two are deleted again. LINUX-SIZE is in MiB.
# Runs as root on Linux and on Android, on a disk that /dev/block/by-name/userdata is on. Its content is lost, and /data
# must be free to mount on, at least in this process' own view.
install=$1 rounds=$2 files=${3:-8} linux=${4:-600}
part=$(readlink -f /dev/block/by-name/userdata)
mkfs=mkfs.f2fs
[ -x /system/bin/make_f2fs ] && mkfs=make_f2fs
MIB=1048576
# Android's shell counts with 32 bits only.
size=$(expr "$linux" \* $MIB)
bad=0 round=0
while [ $((round += 1)) -le "$rounds" ]; do
    dmesg -C
    $mkfs -f "$part" >/dev/null 2>&1 || { echo "FAIL: mkfs"; exit 1; }
    mount -t f2fs -o discard "$part" /data || { echo "FAIL: mount"; exit 1; }
    # Files all over it, of which the first ones are deleted again.
    for i in $(seq "$files"); do dd if=/dev/urandom of=/data/$i bs=$MIB count=100 2>/dev/null; done
    sync
    for i in $(seq $((files - 2))); do rm "/data/$i"; done
    sync
    before=$(cat /data/$((files - 1)) "/data/$files" | sha256sum)
    (while :; do dd if=/dev/urandom of=/data/busy bs=$MIB count=5 2>/dev/null && mv /data/busy /data/busy2 || sleep 1; done) &
    plan=$("$install" plan "$size" $((64 * MIB)) $((64 * MIB)) $((400 * MIB)))
    start=${plan#*start=}; start=${start%%[!0-9]*}
    answer=$("$install" shrink "$start" $((64 * MIB)) $((64 * MIB)) test)
    # As if the handheld had restarted: nothing gets to the disk any more.
    kill $!
    wait
    until umount /data 2>/dev/null; do sleep 1; done
    check=good
    # Nor does the kernel remember old checkpoints, as it does here if something like udev has the disk open.
    blockdev --flushbufs "$part"
    fsck.f2fs "$part" >/dev/fsck.txt 2>&1 || check=bad
    mount -t f2fs -o discard "$part" /data || { echo "FAIL: mount after the shrink"; bad=1; }
    again=$("$install" shrink "$start" $((64 * MIB)) $((64 * MIB)) test)
    # More than enough to have the kernel go through its lists.
    for i in $(seq 20); do dd if=/dev/urandom of=/data/new$i bs=$MIB count=8 2>/dev/null; sync; rm /data/new$((i - 1)) 2>/dev/null; done
    status=$(cat /sys/fs/f2fs/"${part##*/}"/stat/sb_status 2>/dev/null)
    after=$(cat /data/$((files - 1)) "/data/$files" | sha256sum)
    umount /data
    blockdev --flushbufs "$part"
    fsck.f2fs "$part" >>/dev/fsck.txt 2>&1 || check=bad
    echo "$round: $answer then $again status=$status files=$([ "$before" = "$after" ] && echo same || echo CHANGED) fsck=$check"
    case $answer$again$check$status in
        *changed=1*restart=1*ok=1*changed=0*ok=1*good[01]|*changed=1*restart=1*ok=1*changed=0*ok=1*good) ;;
        *) bad=1; echo "$plan"; dmesg | grep -v audit | tail -40; grep -iE "assert|corrupt|fail" /dev/fsck.txt | head ;;
    esac
    [ "$before" = "$after" ] || bad=1
done
exit $bad
