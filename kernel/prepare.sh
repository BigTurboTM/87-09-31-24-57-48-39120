#!/bin/bash
# Put together the recipe for our kernel: Armada's, with our patches after theirs.
#
# Usage: prepare.sh <armada checkout at the image's commit> <new directory>
#
# The result is laid out like an Armada checkout, so driver/build.sh can use it too.
set -euo pipefail

armada=$(realpath "$1")
out=$2
here=$(cd "$(dirname "$0")" && pwd)

version_in() { (. "$1/packages/kernel/BASE.env" && echo "$VERSION"); }

# shellcheck source=kernel/source.env
. "$here/source.env"
released=$(version_in "$armada")
if [[ $(printf '%s\n' "$released" "$VERSION" | sort -V | tail -n 1) == "$released" ]]; then
    echo "This Armada release has Linux $released: using its recipe"
    [[ $released == "$VERSION" ]] || echo "::warning::Armada moved on to Linux $released: check if kernel/patches is still needed"
    mkdir "$out"
    cp -a "$armada/packages" "$out/"
else
    echo "This Armada release has Linux $released: using the recipe of a newer Armada, $ARMADA_REVISION"
    git init -q "$out"
    fetch() { timeout 120 git -C "$out" fetch -q --depth 1 "${ARMADA_SOURCE:-https://github.com/armada-os/armada}" "$ARMADA_REVISION"; }
    fetch || fetch || fetch
    git -C "$out" checkout -q FETCH_HEAD
    [[ $(version_in "$out") == "$VERSION" ]] || { echo "ERROR: that commit has another Linux version" >&2; exit 1; }
fi

kernel=$out/packages/kernel
mkdir "$kernel/patches/thor"
# Armada's build only warns about a listed patch that is missing.
while read -r patch; do
    [[ -n $patch && $patch != \#* ]] || continue
    install -D -m 0644 "$here/patches/$patch" "$kernel/patches/thor/$patch"
    echo "thor/$patch" >>"$kernel/patches/series"
done <"$here/patches/series"
