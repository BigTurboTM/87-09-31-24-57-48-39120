#!/bin/sh
# Shrinks an F2FS in use again and again: shrink-again.sh INSTALL-HELPER ROUNDS
# Runs as root on Linux and on Android, on a disk that /dev/block/by-name/userdata is on. Its content is lost, and /data
# must be free to mount on, at least in this process' own view.
install=$1 rounds=$2
part=$(readlink -f /dev/block/by-name/userdata)
mkfs=mkfs.f2fs
[ -x /system/bin/make_f2fs ] && mkfs=make_f2fs
MIB=1048576
bad=0 round=0
while [ $((round += 1)) -le "$rounds" ]; do
    dmesg -C
    $mkfs -f "$part" >/dev/null 2>&1 || { echo "FAIL: mkfs"; exit 1; }
    mount -t f2fs -o discard "$part" /data || { echo "FAIL: mount"; exit 1; }
    # Files all over it, of which the first ones are deleted again.
    for i in 1 2 3 4 5 6 7 8; do dd if=/dev/urandom of=/data/$i bs=$MIB count=100 2>/dev/null; done
    sync
    rm /data/1 /data/2 /data/3 /data/4 /data/5 /data/6
    sync
    before=$(cat /data/7 /data/8 | sha256sum)
    touch /data/run
    (while [ -e /data/run ]; do dd if=/dev/urandom of=/data/busy bs=$MIB count=5 2>/dev/null; mv /data/busy /data/busy2; done) &
    plan=$("$install" plan $((600 * MIB)) $((64 * MIB)) $((64 * MIB)) $((400 * MIB)))
    start=${plan#*start=}; start=${start%%|*}
    answer=$("$install" shrink "$start" $((64 * MIB)) $((64 * MIB)))
    status=$(cat /sys/fs/f2fs/"${part##*/}"/stat/sb_status 2>/dev/null)
    rm /data/run
    wait
    after=$(cat /data/7 /data/8 | sha256sum)
    umount /data
    check=good
    fsck.f2fs "$part" >/tmp/fsck.txt 2>&1 || check=bad
    echo "$round: $answer status=$status files=$([ "$before" = "$after" ] && echo same || echo CHANGED) fsck=$check"
    case $answer$check$status in
        *ok=1*good[01]|*ok=1*good) ;;
        *) bad=1; echo "$plan"; dmesg | grep -v audit | tail -40; grep -iE "assert|corrupt|fail" /tmp/fsck.txt | head ;;
    esac
    [ "$before" = "$after" ] || bad=1
done
exit $bad
