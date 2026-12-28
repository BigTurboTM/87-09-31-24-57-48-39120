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
    touch /data/run
    (while [ -e /data/run ]; do dd if=/dev/urandom of=/data/busy bs=$MIB count=5 2>/dev/null; mv /data/busy /data/busy2; done) &
    plan=$("$install" plan "$size" $((64 * MIB)) $((64 * MIB)) $((400 * MIB)))
    start=${plan#*start=}; start=${start%%[!0-9]*}
    answer=$("$install" shrink "$start" $((64 * MIB)) $((64 * MIB)))
    status=$(cat /sys/fs/f2fs/"${part##*/}"/stat/sb_status 2>/dev/null)
    rm /data/run
    wait
    after=$(cat /data/$((files - 1)) "/data/$files" | sha256sum)
    umount /data
    # As a start of Android does it, which only looks closely if the kernel asked for that.
    fsck.f2fs -a "$part" >/dev/null 2>&1
    check=good
    fsck.f2fs "$part" >/dev/fsck.txt 2>&1 || check=bad
    echo "$round: $answer status=$status files=$([ "$before" = "$after" ] && echo same || echo CHANGED) fsck=$check"
    case $answer$check$status in
        *"check=1"*ok=1*good*|*ok=1*good[01]|*ok=1*good) ;;
        *) bad=1; echo "$plan"; dmesg | grep -v audit | tail -40; grep -iE "assert|corrupt|fail" /dev/fsck.txt | head ;;
    esac
    [ "$before" = "$after" ] || bad=1
done
exit $bad
