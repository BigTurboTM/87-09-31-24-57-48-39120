#!/bin/bash
# Build Armada's startup picture program with our ribbon in place of its logo.
# Usage: build.sh <armada checkout at the image's commit> <output dir>
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
cp -r "$1/packages/armada-splash/." "$work/"
patch -d "$work" -p1 --batch --forward -F0 <"$here/splash.patch"
cp "$here/ribbon.h" "$work/src/"
make -C "$work"
install -D -m 0755 "$work/build/armada-splash" "$2/armada-splash"
rm -rf "$work"
