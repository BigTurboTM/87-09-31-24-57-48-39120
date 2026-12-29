#!/bin/bash
# Build the library that shows Android's own prompts. Usage: build.sh <output file>
# It is for Android, but uses nothing that would need Android's development kit.
set -euo pipefail

source=$(dirname "$0")/prompts.c
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
compile=(clang --target=aarch64-linux-android30 -shared -nostdlib -fuse-ld=lld -Wl,--hash-style=gnu -Wl,-z,max-page-size=16384)
# A stand-in for Waydroid's own, which is only there on the Thor.
"${compile[@]}" -Wl,-soname,hwcomposer.waydroid.so -o "$work/hwcomposer.waydroid.so" -x c /dev/null
"${compile[@]}" -Os -Wall -Wextra -Werror -ffreestanding -fPIC -fvisibility=hidden -Wl,-s \
    -Wl,-soname,hwcomposer.thor.so -Wl,-rpath,/vendor/lib64/hw -Wl,--enable-new-dtags -Wl,--no-as-needed \
    -o "$1" "$source" "$work/hwcomposer.waydroid.so"
