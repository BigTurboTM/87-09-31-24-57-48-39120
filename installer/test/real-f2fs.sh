#!/bin/bash
# Runs the helpers as they run on a handheld: a disk whose userdata holds an F2FS, mounted at /data through a device
# mapping as Android's encryption has it. First the check, which must not change anything, and then a whole install while
# "Android" goes on writing. Needs root, a kernel with F2FS and 10 GB. Uses a loop device and /data, /dev/block.
set -euo pipefail

[[ ! -e /data && ! -e /dev/block/by-name ]] || { echo "/data or /dev/block/by-name exists already"; exit 1; }
work=$(mktemp -d)
loop=
writer=
cleanup() {
    [[ -z $writer ]] || kill "$writer" 2>/dev/null || true
    umount /data 2>/dev/null || true
    dmsetup remove check-userdata 2>/dev/null || true
    [[ -z $loop ]] || { losetup -d "$loop"; rm -f "/dev/block/${loop##*/}"; }
    rm -rf "$work" /dev/block/by-name
    rmdir /data 2>/dev/null || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*"; dmesg | grep -i f2fs | tail -30; exit 1; }

for helper in check install; do cc -O2 -Wall -Wextra -Werror -o "$work/$helper" "$(dirname "$0")/../helper/$helper.c"; done
truncate -s 8G "$work/disk"
# Sectors of 4096 bytes, as the Thor's storage has.
loop=$(losetup -f --show -b 4096 "$work/disk")
sgdisk -n1:2048:+8M -c1:misc -n2:0:+8M -c2:abl_a -n3:0:+8M -c3:abl_b -n4:0:0 -c4:userdata "$loop" >/dev/null
attach() {
    [[ -z $loop ]] || { losetup -d "$loop"; rm -f "/dev/block/${loop##*/}"; }
    loop=$(losetup -fP --show -b 4096 "$work/disk")
    udevadm settle
    ln -sf "$loop" "/dev/block/${loop##*/}"
    for n in {1..7}; do [[ ! -e ${loop}p$n ]] || ln -sf "${loop}p$n" "/dev/block/${loop##*/}p$n"; done
    n=0
    for name in misc abl_a abl_b userdata; do ln -sfn "$loop"p$((++n)) "/dev/block/by-name/$name"; done
}
start_android() {
    # Android does this at each start.
    fsck.f2fs -a "${loop}p4" >"$work/fsck-a" || true
    echo "0 $(blockdev --getsz "${loop}p4") linear ${loop}p4 0" | dmsetup create check-userdata
    mount -t f2fs -o discard /dev/mapper/check-userdata /data
}
stop_android() {
    # The writer's last command may still be at it.
    timeout 20 sh -c 'until umount /data 2>/dev/null; do sleep 0.2; done'
    dmsetup remove check-userdata
}
mkdir -p /dev/block/by-name /data
attach
printf 'OABLIMG1SM8550' | dd of="${loop}p2" conv=notrunc status=none
mkfs.f2fs -q "${loop}p4" >/dev/null
# As Android's fsck leaves it: the time in the first copy's version field, but not in the second's.
printf 'time' | dd of="${loop}p4" bs=1 seek=$((1024 + 1668 + 252)) conv=notrunc status=none
start_android
head -c 50M /dev/urandom >/data/file
sync
before=$(sha256sum /data/file "${loop}p1" "${loop}p2" "${loop}p3"; head -c 1M "$loop" | sha256sum; head -c 8192 "${loop}p4" | sha256sum)

answer=$("$work/check")
tr '|' '\n' <<<"$answer"
for want in uid=0 data_type=f2fs data_map=encrypted f2fs_copies=same shrink=yes table=good userdatas=1 after_userdata= \
    write_disk=yes write_abl_a=yes write_misc=yes abl_a=OpenABL abl_b=other end=1; do
    grep -qxF "$want" <(tr '|' '\n' <<<"$answer") || fail "no $want"
done

# Another user gets no answer from the kernel, rather than a wrong one.
chmod 755 "$work" "$work/check"
! setpriv --reuid 65534 --clear-groups "$work/check" | tr '|' '\n' | grep -x shrink=yes || fail "shrink without root"

sync
after=$(sha256sum /data/file "${loop}p1" "${loop}p2" "${loop}p3"; head -c 1M "$loop" | sha256sum; head -c 8192 "${loop}p4" | sha256sum)
[[ $before == "$after" ]] || fail "something was changed"
echo "The check is good, and it changed nothing."

# The install. Files all over the storage, some of them in the part that Linux gets.
MIB=$((1 << 20)) want=$((5 << 30)) esp=$((64 << 20)) boot=$((64 << 20))
step() {
    # udev locks the disk for a moment after each change.
    until answer=$("$work/install" "$@") && [[ $answer != "error=busy|"* ]]; do sleep 1; done
    [[ $answer == *"ok=1|end=1" ]] || fail "$1: $answer"
}
refused() {
    until answer=$("$work/install" "${@:2}") && [[ $answer != "error=busy|"* ]]; do sleep 1; done
    [[ $answer == "error=$1|"* ]] || fail "$2 said: $answer"
}
value() { tr '|' '\n' <<<"$answer" | sed -n "s/^$1=//p"; }
for i in {10..79}; do head -c 80M /dev/urandom >"/data/$i"; done
sync
rm /data/{10..69}
sync
files=$(cd /data && sha256sum file 7?)
start_writer() {
    (while :; do head -c 5M /dev/urandom >/data/busy && mv /data/busy /data/busy2 || sleep 1; done 2>/dev/null) &
    writer=$!
}
stop_writer() {
    kill $writer
    wait $writer 2>/dev/null || true
    writer=
}
# The helper restarts the handheld after it has shrunk the storage. Here it only keeps F2FS from writing anything more.
shrink() {
    step shrink "${layout[@]}" test
    [[ $(value changed) == 1 && $(value restart) == 1 ]] || fail "it was not shrunk: $answer"
    echo "Shrink: $answer"
    [[ -z $writer ]] || stop_writer
    stop_android
    fsck.f2fs "${loop}p4" >"$work/fsck" || { cat "$work/fsck"; fail "F2FS is damaged"; }
    start_android
    step shrink "${layout[@]}" test
    [[ $(value changed) == 0 ]] || fail "it was shrunk again: $answer"
}
start_writer

step plan $want $esp $boot $((4 << 30))
echo "Plan: $answer"
start=$(value start)
layout=("$start" $esp $boot)
refused android commit "${layout[@]}"
time shrink
echo "Android has $(df -h --output=size,used /data | tail -1)"
start_writer
[[ $(cd /data && sha256sum file 7?) == "$files" ]] || fail "Android's files changed"

# A small Linux: its three file systems, cut into pieces, over a disk that has other data there.
mkdir "$work/pieces"
truncate -s $esp "$work/ARMADA"; mkfs.vfat -F 16 -S 4096 -n ARMADA "$work/ARMADA" >/dev/null
truncate -s $boot "$work/ARMADA_BOOT"; mkfs.ext4 -q -b 4096 -L ARMADA_BOOT "$work/ARMADA_BOOT"
truncate -s 1G "$work/ARMADA_ROOT"; mkdir "$work/root"; head -c 300M /dev/urandom >"$work/root/system"
mkfs.ext4 -q -b 4096 -d "$work/root" "$work/ARMADA_ROOT"
install_linux() {
    local part at size=$((32 * MIB)) all sum zeros
    zeros=$(head -c $size /dev/zero | sha256sum | cut -d' ' -f1)
    for part in ARMADA ARMADA_BOOT ARMADA_ROOT; do
        all=$(stat -c %s "$work/$part")
        for ((at = 0; at < all; at += size)); do
            dd if="$work/$part" of="$work/piece" bs=1M skip=$((at / MIB)) count=32 status=none
            sum=$(sha256sum "$work/piece" | cut -d' ' -f1)
            if [[ $sum == "$zeros" ]]; then
                step zero "${layout[@]}" $part $at $size
            else
                step write "${layout[@]}" $part $at "$(stat -c %s "$work/piece")" "$sum" "$work/piece"
            fi
        done
    done
}
check_linux() {
    local part at=$start
    for part in ARMADA ARMADA_BOOT ARMADA_ROOT; do
        cmp -n "$(stat -c %s "$work/$part")" "$work/$part" <(dd if="$loop" bs=1M skip=$((at / MIB)) status=none) ||
            fail "$part is not what was written"
        [[ $part == ARMADA ]] && at=$((at + esp)) || at=$((at + boot))
    done
}
time install_linux
check_linux

# Android starts before the install is done, and takes its space back. So the shrinking has to be done again.
stop_writer
stop_android
resize.f2fs "${loop}p4" >/dev/null
attach
start_android
refused android commit "${layout[@]}"
refused android zero "${layout[@]}" ARMADA 0 $MIB
shrink
install_linux

{ printf '\177ELF'; head -c 500K /dev/urandom; printf 'OABLIMG1SM8550'; } >"$work/menu"
step bootmenu "$work/menu" "$(sha256sum "$work/menu" | cut -d' ' -f1)" a
step settings "AYN Thor"
step commit "${layout[@]}"
head -c 200M /dev/urandom >/data/last
files=$(cd /data && sha256sum file 7? last)

# The restart. What F2FS still does when it stops must not hurt Linux either.
stop_android
check_linux
attach
sgdisk -v "$loop" | tee "$work/verify"
grep -q "No problems found" "$work/verify" || fail "the partition table is bad"
lsblk -o NAME,SIZE,PARTLABEL,FSTYPE,LABEL "$loop"
cmp -n "$(stat -c %s "$work/menu")" "$work/menu" "${loop}p2"
cmp -n "$(stat -c %s "$work/menu")" "$work/menu" "${loop}p3"
resize.f2fs "${loop}p4" >"$work/resize"
start_android
grep -q "Nothing to resize" "$work/resize" || fail "resize.f2fs changed Android's storage"
[[ $(cd /data && sha256sum file 7? last) == "$files" ]] || fail "Android's files changed"
fsck.vfat -n "${loop}p5" >/dev/null
e2fsck -fn "${loop}p6" >/dev/null 2>&1
e2fsck -fn "${loop}p7" >/dev/null 2>&1

# Replacing that Linux. Android's storage stays as it is, and a Linux that is in use is left alone.
data=$(stat -f -c '%b %S' /data)
step plan 1 $esp $boot $((4 << 30))
[[ $(value mode) == replace && $(value start) == "$start" ]] || fail "plan: $answer"
mkdir "$work/mounted"
mount -o ro "${loop}p7" "$work/mounted"
refused mounted zero "${layout[@]}" ARMADA_ROOT 0 $MIB
umount "$work/mounted"
head -c 300M /dev/urandom >"$work/root/system"
rm "$work/ARMADA_ROOT"; truncate -s 1G "$work/ARMADA_ROOT"; mkfs.ext4 -q -b 4096 -d "$work/root" "$work/ARMADA_ROOT"
install_linux
step commit "${layout[@]}"
stop_android
fsck.f2fs "${loop}p4" >"$work/fsck" || { cat "$work/fsck"; exit 1; }
check_linux
attach
start_android
[[ $(stat -f -c '%b %S' /data) == "$data" && $(cd /data && sha256sum file 7? last) == "$files" ]] || fail "Android changed"
echo "All good."
