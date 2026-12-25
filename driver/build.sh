#!/bin/bash
# Build Armada's rsinput.ko with our stick curve, and our thor-touch.ko.
#
# Usage: build.sh <armada checkout at the image's commit> <output dir>
#
# Runs in Armada's own builder image so the compiler and kernel config match
# the kernel the module is loaded into.
set -euo pipefail

armada=$(realpath "$1")
out=$(realpath -m "$2")
here=$(cd "$(dirname "$0")" && pwd)
kernel=$armada/packages/kernel
work=${WORK_DIR:-/var/tmp/rsinput-build}
script=$kernel/scripts/build-kernel.sh
marker='^# ---------- 5\. Build ----------$'

# Reuse Armada's fetch, patch and config steps, and stop before it compiles
# the whole kernel.
if [[ $(grep -c "$marker" "$script") -ne 1 ]]; then
    echo "ERROR: build-kernel.sh changed shape; update driver/build.sh" >&2
    exit 1
fi
sed "/$marker/,\$d" "$script" >"$kernel/scripts/prepare-only.sh"
mkdir -p "$work"

# shellcheck source=/dev/null disable=SC2153
version=$(. "$kernel/BASE.env"; echo "$VERSION")
tarball=$work/linux-$version.tar.xz
# Armada's script uses a tarball that is already there. Fetching it here lets a
# stalled download give up and move on to the mirror instead of hanging.
if [[ $version != *-rc* && ! -f $tarball ]]; then
    for url in "https://cdn.kernel.org/pub/linux/kernel/v${version%%.*}.x/linux-$version.tar.xz" \
               "https://github.com/gregkh/linux/archive/refs/tags/v$version.tar.gz"; do
        echo "==> Downloading $url"
        curl -fsSL --retry 2 --connect-timeout 20 --speed-limit 1000000 --speed-time 20 \
            -o "$tarball.part" "$url" && mv "$tarball.part" "$tarball" && break
    done
fi
WORK_DIR=$work OUT_DIR=$work/out bash "$kernel/scripts/prepare-only.sh"

src=$work/linux-$version
joystick=$src/drivers/input/joystick
patch -d "$src" -p1 --batch --forward -F0 <"$here/rsinput-curve.patch"
cp "$here/rsinput-curve.h" "$joystick/"

args=(-j"$(nproc)")
[[ $(uname -m) == aarch64 ]] || args+=(ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-)
# This helper only adds BTF debug data, which needs a full kernel build anyway,
# and it stops compiling when Fedora's headers are newer than the kernel.
printf 'all clean:\n\t@:\n.PHONY: all clean\n' >"$src/tools/bpf/resolve_btfids/Makefile"
make -C "$src" "${args[@]}" modules_prepare
# Tell modpost which module the rumble functions come from, so ours names the
# same dependency as Armada's.
haptics=drivers/input/misc/qcom-hv-haptics
symbols=$work/haptics.symvers
sed -nE "s#^(EXPORT_SYMBOL(_GPL)?)\((\w+)\);#0x00000000\t\3\t$haptics\t\1\t#p" "$src/$haptics.c" >"$symbols"
# The kernel's own symbols cannot be resolved without a full build;
# verify-module.sh checks them against the module Armada ships instead.
make -C "$src" "${args[@]}" KBUILD_MODPOST_WARN=1 KBUILD_EXTRA_SYMBOLS="$symbols" \
    M=drivers/input/joystick rsinput.ko

touch=$work/touch
mkdir -p "$touch" "$out"
cp "$here"/thor-touch* "$touch/"
echo 'obj-m := thor-touch.o' >"$touch/Makefile"
make -C "$src" "${args[@]}" KBUILD_MODPOST_WARN=1 KCFLAGS=-Werror M="$touch" modules

cp "$joystick/rsinput.ko" "$touch/thor-touch.ko" "$out/"
