#!/bin/bash
# Find and unpack the newest Helium, our browser, from its own repository.
# Usage: helium.sh latest                               prints "<version> <checksum>"
#        helium.sh unpack <version> <checksum> <directory>
#
# Browsers need their security fixes, so the version isn't pinned: the daily
# build picks up a new one. Helium signs its list of packages, and helium.asc is
# the key: BE67 7C19 89D3 5EAB 2C5F 26C9 3516 01AD 01D6 378E.
set -euo pipefail

server=https://pkg.helium.computer/deb
here=$(dirname "$(readlink -f "$0")")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

die() { echo "ERROR: $*" >&2; exit 1; }
get() { curl -fsSL --retry 3 --connect-timeout 30 -o "$2" "$server/$1"; }

latest() {
    local list=main/binary-arm64/Packages checksum
    gpg --dearmor <"$here/helium.asc" >"$work/key.gpg"
    get dists/stable/InRelease "$work/InRelease"
    gpgv --quiet --keyring "$work/key.gpg" --output "$work/Release" "$work/InRelease" 2>"$work/gpgv.log" ||
        { cat "$work/gpgv.log" >&2; die "Helium's list of packages has no valid signature"; }
    checksum=$(awk -v list="$list" '/^SHA256:/ {on = 1; next} /^[^ ]/ {on = 0} on && $3 == list {print $1}' "$work/Release")
    get "dists/stable/$list" "$work/Packages"
    echo "$checksum  $work/Packages" | sha256sum -c --quiet - >&2
    awk '/^Package:/ {name = $2} /^Version:/ {version = $2} /^SHA256:/ {sum = $2}
         /^$/ {show()} END {show()}
         function show() { if (name == "helium-bin" && version != "") print version, sum; name = version = sum = "" }' "$work/Packages" |
        sort -V | tail -1 | grep -xE '[0-9][0-9.]*(-[0-9]+)? [0-9a-f]{64}' || die "Helium's list has no package for the Thor"
}

unpack() { # <version> <checksum> <directory>
    local app=$3/usr/lib/helium
    get "pool/main/h/helium-bin/helium-bin_$1_arm64.deb" "$work/helium.deb"
    echo "$2  $work/helium.deb" | sha256sum -c --quiet -
    dpkg-deb -x "$work/helium.deb" "$work/helium"
    mkdir -p "$3/usr/lib"
    mv "$work/helium/opt/helium" "$app"
    # For automatic tests of web pages.
    rm -f "$app/chromedriver"
    cp "$work/helium/usr/share/applications/helium.desktop" "$app/"
    [[ -x $app/helium && -x $app/helium-wrapper && -f $app/product_logo_256.png ]] || die "Helium's package looks different now"
    python3 -I "$here/helium-icon.py" "$app/helium"
    python3 -I "$here/helium-menu.py" "$app/helium"
    python3 -I "$here/helium-pages.py" "$app/resources.pak"
    chmod -R a+rX,go-w "$app"
}

case ${1:-} in
    latest) latest ;;
    unpack) unpack "$2" "$3" "$4" ;;
    *) die "usage: helium.sh latest | unpack <version> <checksum> <directory>" ;;
esac
