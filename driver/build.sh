#!/bin/bash
# Build Armada's rsinput.ko with our stick curve.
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
WORK_DIR=$work OUT_DIR=$work/out bash "$kernel/scripts/prepare-only.sh"

# shellcheck source=/dev/null
src=$work/linux-$(. "$kernel/BASE.env"; echo "$VERSION")
joystick=$src/drivers/input/joystick
patch -d "$src" -p1 --batch --forward -F0 <"$here/rsinput-curve.patch"
cp "$here/rsinput-curve.h" "$joystick/"

args=(-j"$(nproc)")
[[ $(uname -m) == aarch64 ]] || args+=(ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-)
# This helper only adds BTF debug data, which needs a full kernel build anyway,
# and it stops compiling when Fedora's headers are newer than the kernel.
printf 'all clean:\n\t@:\n.PHONY: all clean\n' >"$src/tools/bpf/resolve_btfids/Makefile"
make -C "$src" "${args[@]}" modules_prepare
# Symbols cannot be resolved without a full kernel build; verify-module.sh
# checks them against the module Armada ships instead.
make -C "$src" "${args[@]}" KBUILD_MODPOST_WARN=1 M=drivers/input/joystick rsinput.ko

mkdir -p "$out"
cp "$joystick/rsinput.ko" "$out/"
