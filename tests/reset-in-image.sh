#!/bin/bash
# Run the factory reset on a small copy of a Thor's file system, as Armada's
# installer lays it out and as it is on Armada's SD card.
# Needs root and loop devices, and runs inside the finished image.
set -euo pipefail

if [[ ${1:-} != inside ]]; then
    mkdir -p /sysroot
    exec unshare -m --propagation private "$0" inside
fi
reset=$(cd "$(dirname "$0")/.." && pwd)/rootfs/usr/libexec/thor/factory-reset
base=$(mktemp -d /run/reset-test.XXXXXX)
mkdir "$base/bin" "$base/top"
# Neither a crash of this test nor its success may restart anything.
printf '#!/bin/bash\necho "$*" >>%q\n' "$base/restarts" >"$base/bin/systemctl"
chmod +x "$base/bin/systemctl"
PATH=$base/bin:$PATH
export THOR_CMDLINE=$base/cmdline

fail() { echo "FAIL $*"; exit 1; }
expect() { local what=$1; shift; "$@" || fail "$what: $*"; echo "ok    $what"; }
not() { ! "$@"; }

unmount() {
    local path
    for path in /var/home /var /sysroot; do
        ! mountpoint -q "$path" || umount -l "$path"
    done
}
finish() { unmount; ! mountpoint -q "$base/top" || umount -l "$base/top"; rm -rf "$base"; }
trap finish EXIT

# What the OS's image holds.
image() { # <directory> <version>
    mkdir -p "$1"/usr/lib/modules/1 "$1/usr/etc/NetworkManager" "$1/var/lib/thing" "$1/var/home/armada/Desktop"
    echo "ID=test VERSION_ID=$2" >"$1/usr/lib/os-release"
    echo kernel >"$1/usr/lib/modules/1/vmlinuz"
    echo initramfs >"$1/usr/lib/modules/1/initramfs.img"
    echo "from the image $2" >"$1/usr/etc/passwd"
    echo "from the image" >"$1/var/lib/thing/file"
    chmod 0700 "$1/var/home/armada"
    chown -R 1000:1000 "$1/var/home/armada"
}

start_up() { # as after a restart
    unmount
    mount -o "loop,subvol=root" "$base/disk" /sysroot
    if [[ $layout == installed ]]; then
        mount -o "loop,subvol=var" "$base/disk" /var
        mount -o "loop,subvol=home" "$base/disk" /var/home
    else
        mount --bind /sysroot/ostree/deploy/default/var /var
    fi
    mount -o remount,bind,ro /sysroot
}

try() {
    layout=$1
    echo "--- $layout"
    truncate -s 600M "$base/disk"
    mkfs.btrfs -q -f "$base/disk"
    mount -o loop "$base/disk" "$base/top"
    btrfs -q subvolume create "$base/top/root"
    local root=$base/top/root name
    ostree admin init-fs --modern "$root"
    ostree admin os-init --sysroot="$root" default
    ostree config --repo="$root/ostree/repo" set sysroot.bootloader none
    # The version to roll back to, then the running one.
    for name in 1 2; do
        rm -rf "$base/image"
        image "$base/image" "$name"
        ostree commit --repo="$root/ostree/repo" -b "v$name" --tree=dir="$base/image" >/dev/null
        ostree admin deploy --sysroot="$root" --os=default "v$name" >/dev/null
    done
    booted=$(ostree rev-parse --repo="$root/ostree/repo" v2)
    for name in "$root"/ostree/boot.?/default/*/0; do
        [[ $(readlink "$name") != *"$booted"* ]] || link=${name#"$root"}
    done
    echo "quiet ostree=$link rw" >"$THOR_CMDLINE"
    if [[ $layout == installed ]]; then
        btrfs -q subvolume create "$base/top/var"
        btrfs -q subvolume create "$base/top/home"
        cp -a "$base/image/var/." "$base/top/var/"
        mv "$base/top/var/home/armada" "$base/top/home/"
    fi
    umount "$base/top"
    start_up

    # What someone did with it.
    mkdir -p /var/lib/waydroid /var/lib/bluetooth /var/home/armada/.local/share/Steam
    btrfs -q subvolume create /var/home/armada/.local/share/Steam/steamapps
    echo game >/var/home/armada/.local/share/Steam/steamapps/game
    echo changed >/var/lib/waydroid/data
    mount -o remount,bind,rw /sysroot
    for etc in /sysroot/ostree/deploy/default/deploy/*.0/etc; do
        echo "where /var is" >"$etc/fstab"
        echo changed >"$etc/passwd"
        echo secret >"$etc/NetworkManager/wifi"
    done
    mount -o remount,bind,ro /sysroot
    # Another drive inside the home folder.
    mkdir -p "$base/drive" /var/home/armada/drive
    echo keep >"$base/drive/file"
    mount --bind "$base/drive" /var/home/armada/drive

    # When it can't work, nothing changes.
    cp "$THOR_CMDLINE" "$base/right"
    echo "ostree=/ostree/nothing" >"$THOR_CMDLINE"
    : >"$base/restarts"
    expect "it stops if it can't tell what is running" not "$reset" 2>/dev/null
    cp "$base/right" "$THOR_CMDLINE"
    printf '#!/bin/bash\nexit 1\n' >"$base/bin/ostree"
    chmod +x "$base/bin/ostree"
    expect "it stops if the image can't be read" not "$reset" 2>/dev/null
    rm "$base/bin/ostree"
    expect "and doesn't restart then" not test -s "$base/restarts"
    umount /var/home/armada/drive
    start_up
    expect "or change anything" grep -q game /var/home/armada/.local/share/Steam/steamapps/game
    mount --bind "$base/drive" /var/home/armada/drive

    "$reset"
    expect "it restarts once" test "$(wc -l <"$base/restarts")" = 1
    expect "until then everything is still there" grep -q game /var/home/armada/.local/share/Steam/steamapps/game
    umount /var/home/armada/drive
    start_up
    expect "the home folder is new" test "$(cd /var/home && find . | sort | xargs)" = ". ./armada ./armada/Desktop"
    expect "and belongs to its user" test "$(stat -c '%u:%g %a' /var/home/armada)" = "1000:1000 700"
    expect "the system's data is new" not test -e /var/lib/waydroid
    expect "and comes from the image" grep -q "from the image" /var/lib/thing/file
    for etc in /sysroot/ostree/deploy/default/deploy/*.0/etc; do
        expect "the settings are the image's" grep -q "from the image" "$etc/passwd"
        expect "without the Wi-Fi password" not test -e "$etc/NetworkManager/wifi"
        expect "but still say where /var is" grep -q "where /var is" "$etc/fstab"
        expect "and are protected again" grep -q i <<<"$(lsattr -d "${etc%/etc}" | cut -d' ' -f1)"
    done
    expect "the old data waits to be deleted" test -e /var/lib/thor/reset-leftovers
    expect "both versions are still there" test "$(ostree admin status --sysroot=/sysroot | grep -c default)" = 2

    "$reset" cleanup
    expect "nothing says so any more" not test -e /var/lib/thor/reset-leftovers
    mount -o loop "$base/disk" "$base/top"
    expect "the old data is gone" test -z "$(find "$base/top" -name '*thor-reset*' -o -name game -o -name wifi)"
    umount "$base/top"
    expect "other drives keep theirs" grep -q keep "$base/drive/file"
    expect "and it works again" "$reset"
    unmount
}

try installed
try card
echo "The factory reset works"
