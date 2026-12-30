#!/bin/bash
# Throwaway: builds only niri, with the build's own recipe.
set -euo pipefail
sed -n '1,/^fetch() {/p;' /repo/desktop/build-programs.sh | sed '$d' >/tmp/a
{ cat /tmp/a; sed -n '/^fetch() {/,/^}/p; /^install_tools() {/,/^}/p; /^build_niri() {/,/^}/p' /repo/desktop/build-programs.sh
echo 'tools=(cargo clang lld gcc-c++ git-core patch pkgconf-pkg-config binutils wayland-devel libinput-devel libseat-devel mesa-libgbm-devel mesa-libEGL-devel pango-devel pipewire-devel libdisplay-info-devel systemd-devel libxkbcommon-devel glib2-devel cairo-gobject-devel gtk3-devel libdrm-devel dbus-devel)
install_tools "${tools[@]}" || install_tools "${tools[@]}" || { tail -50 "$work/dnf.log"; exit 1; }
build_niri'; } >/tmp/b
bash /tmp/b /repo /out
