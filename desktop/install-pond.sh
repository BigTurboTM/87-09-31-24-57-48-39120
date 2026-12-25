#!/bin/bash
# Add Pond's own files, with our changes, to what build-programs.sh made.
# Usage: install-pond.sh <repo> <directory>
set -euo pipefail

repo=$1
out=$2
pond=$out/usr/share/pond-interface
qml=$out/usr/lib64/qt6/qml/Pond
source "$repo/desktop/versions.env"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git init -q "$work"
cd "$work"
git fetch -q --depth 1 https://github.com/bflycomputer/pond-interface "$POND_COMMIT"
git checkout -q FETCH_HEAD
git apply "$repo/desktop/patches/pond.patch"

find . -name __pycache__ -prune -exec rm -r {} +
rm wallpaper/included/*.jpg
cp -r shell screenshot wallpaper config "$pond/"
cp -r "$repo/desktop/deck" "$pond/shell/deck"
# The words that the keyboard suggests.
cp "$repo/desktop/input/pad/words-en.txt" "$pond/shell/deck/"
install -D -m 0644 "$repo/desktop/input/pad/words-en.LICENSE.txt" "$out/usr/share/licenses/thor-input/words-en.txt"
mkdir -p "$pond/xdg/quickshell"
ln -s ../../shell "$pond/xdg/quickshell/pond-shell"
# The terminal that Dolphin and other programs open.
printf '[General]\nTerminalApplication=kitty\nTerminalService=kitty.desktop\n' >"$pond/xdg/kdeglobals"
echo kitty.desktop >"$pond/xdg/xdg-terminals.list"
# A picture and details about the Thor when a terminal opens.
echo 'shell /usr/libexec/thor/terminal-shell' >>"$pond/config/kitty/etc/kitty.conf"
install -D -m 0644 "$repo/desktop/fastfetch.jsonc" "$pond/xdg/fastfetch/config.jsonc"
install -D -m 0644 config/fastfetch/fastfetch-flowers.ttf -t "$out/usr/share/fonts/pond/fastfetch"
cp -r wallpaper/desktop "$qml/Wallpaper"
cp -r wallpaper/daylight "$qml/Daylight"
cp -r screenshot/{qmldir,*.qml,assets,clipboard.py} "$qml/Screenshot/"
install -D -m 0644 LICENSE "$out/usr/share/licenses/pond-interface/LICENSE"
