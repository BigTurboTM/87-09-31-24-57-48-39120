#!/bin/bash
# Put a packed install image on a simulated disk with 4096-byte sectors, the way
# the installer does, and start it. Usage: try.sh <packed dir> <image without tag> <new dir for logs>
#
# The virtual machine has no Qualcomm hardware, so this covers what the
# bootloader reads, the file systems, the first start and updates, but no screen.
set -euo pipefail

packed=$1
image=$2
logs=$3
here=$(dirname "$(realpath "$0")")
GIB=$((1024 ** 3))
mkdir "$logs"
work=$(mktemp -d)
loop=
cleanup() {
    for dir in root esp; do
        ! mountpoint -q "$work/$dir" || umount "$work/$dir"
    done
    [[ -z $loop ]] || losetup -d "$loop"
    rm -rf "$work"
}
trap cleanup EXIT
die() { echo "ERROR: $*" >&2; exit 1; }

# --- A disk like a Thor's, with Android before our partitions ---
truncate -s $((48 * GIB)) "$work/disk"
loop=$(losetup --sector-size 4096 -fP --show "$work/disk")
sfdisk -q "$loop" <<'END'
label: gpt
size=256MiB, name=userdata
size=512MiB, name=ARMADA, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B
size=1GiB, name=ARMADA_BOOT
name=ARMADA_ROOT
END
udevadm settle
# Something else was there before. Pieces that are left out keep it.
dd if=/dev/urandom of="$work/old" bs=1M count=64 status=none
for part in 2 3 4; do
    size=$(blockdev --getsize64 "${loop}p$part")
    for ((at = 0; at + 64 * 1024 ** 2 <= size; at += 256 * 1024 ** 2)); do
        dd if="$work/old" of="${loop}p$part" bs=1M seek=$((at / 1024 ** 2)) conv=notrunc status=none
    done
done
"$here/pack.py" unpack "$packed" "ARMADA=${loop}p2" "ARMADA_BOOT=${loop}p3" "ARMADA_ROOT=${loop}p4"
sync

fsck.vfat -n "${loop}p2"
e2fsck -fn "${loop}p3"
btrfs check --readonly "${loop}p4"

# --- What the bootloader would start ---
mkdir "$work"/{esp,root}
mount -o ro "${loop}p2" "$work/esp"
find "$work/esp" -type f -printf '%P %s\n' | sort >"$logs/esp.txt"
[[ -s $work/esp/loader/loader.conf ]] || die "OpenABL has no menu"
/usr/bin/python3 -I - "$work/esp/KERNEL" "$work" <<'PY'
import struct, sys, zlib
from pathlib import Path
data, out = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2])
assert data[:8] == b"ANDROID!", "KERNEL is no Android boot image"
kernel, _, ramdisk = struct.unpack_from("<3I", data, 8)
page = struct.unpack_from("<I", data, 36)[0]
start = page + (kernel + page - 1) // page * page
(out / "kernel").write_bytes(zlib.decompressobj(31).decompress(data[page:page + kernel]))
(out / "ramdisk").write_bytes(data[start:start + ramdisk])
(out / "cmdline").write_text(data[64:576].rstrip(b"\0").decode())
PY
umount "$work/esp"
cat "$work/cmdline"; echo

# --- Have the first start describe itself ---
mount -o subvol=root "${loop}p4" "$work/root"
deploy=("$work"/root/ostree/deploy/default/deploy/*/)
[[ ${#deploy[@]} -eq 1 ]] || die "expected one version, found ${#deploy[@]}"
cat "${deploy[0]}/etc/fstab"
cat "${deploy[0]%/}.origin"
cat >"${deploy[0]}/etc/thor-try" <<'END'
#!/bin/bash
for path in /sysroot /var /var/home /boot /boot/efi; do
    echo "mount $path $(findmnt -no FSTYPE,FSROOT "$path" | tail -n 1 | tr -s ' ')"
done
echo "disk $(blockdev --getsize64 "$(findmnt -vno SOURCE /var)")"
echo "size $(df -B1 --output=size /var | tail -n 1 | tr -d ' ')"
echo "follows $(bootc status --json | jq -r '.status.booted.image.image.image')"
echo "digest $(bootc status --json | jq -r '.status.booted.image.imageDigest')"
echo "version $(. /usr/lib/os-release; echo "$IMAGE_VERSION")"
timeout 120 systemctl is-system-running --wait
for unit in $(systemctl --failed --no-legend --plain | cut -d ' ' -f 1); do
    echo "failed $unit"
    journalctl -b -u "$unit" -n 15 --no-pager -o cat
done
echo the-end
sync
systemctl poweroff --force
END
chmod +x "${deploy[0]}/etc/thor-try"
cat >"${deploy[0]}/etc/systemd/system/thor-try.service" <<'END'
[Unit]
After=local-fs.target sysinit.target basic.target
[Service]
ExecStart=/etc/thor-try
StandardOutput=truncate:/var/thor-try.txt
StandardError=inherit
END
mkdir -p "${deploy[0]}/etc/systemd/system/multi-user.target.wants"
ln -s ../thor-try.service "${deploy[0]}/etc/systemd/system/multi-user.target.wants/"
# An emulated processor is far slower than the Thor's, and the first start does
# the most. Without this, systemd gives up on disks that are only late.
mkdir -p "${deploy[0]}/etc/systemd/system.conf.d"
printf '[Manager]\nDefaultDeviceTimeoutSec=10min\nDefaultTimeoutStartSec=10min\n' \
    >"${deploy[0]}/etc/systemd/system.conf.d/thor-try.conf"
umount "$work/root"
losetup -d "$loop"
loop=

# --- Start it ---
timeout 1500 qemu-system-aarch64 -machine virt,gic-version=3 -cpu max,pauth-impdef=on -accel tcg,thread=multi \
    -smp "$(nproc)" -m 6G -display none -monitor none -serial "file:$logs/start.txt" -nic none -no-reboot \
    -kernel "$work/kernel" -initrd "$work/ramdisk" \
    -append "$(cat "$work/cmdline") console=ttyAMA0 loglevel=5 systemd.show_status=1" \
    -drive "file=$work/disk,format=raw,if=none,id=disk,cache=unsafe" \
    -device virtio-blk-pci,drive=disk,logical_block_size=4096,physical_block_size=4096 &
machine=$!
while kill -0 "$machine" 2>/dev/null; do
    # Nobody is there to help it.
    ! grep -q 'You are in emergency mode' "$logs/start.txt" 2>/dev/null || kill "$machine"
    sleep 5
done
wait "$machine" || echo "The virtual machine ended with $?"

loop=$(losetup --sector-size 4096 -fP --show "$work/disk")
udevadm settle
mount -o subvol=var "${loop}p4" "$work/root"
cp "$work/root/thor-try.txt" "$logs/report.txt" || true
journalctl -D "$work/root/log/journal" -o short-monotonic --no-pager >"$logs/journal.txt" || true
umount "$work/root"
report=$(cat "$logs/report.txt" 2>/dev/null || true)
[[ $report == *the-end* ]] || { tail -n 60 "$logs/start.txt"; die "it did not start"; }
echo "$report"
for line in 'mount /sysroot btrfs /root' 'mount /var btrfs /var' 'mount /var/home btrfs /home' \
    'mount /boot ext4 /' 'mount /boot/efi vfat /' "follows $image:stable"; do
    grep -qxF "$line" <<<"$report" || die "expected: $line"
done
disk=$(sed -n 's/^disk //p' <<<"$report")
size=$(sed -n 's/^size //p' <<<"$report")
((disk > 45 * GIB && size > disk - GIB)) || die "the root did not grow: $size of $disk"
echo "It starts, and fills its partition."
