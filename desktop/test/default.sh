#!/bin/bash
# Which desktop is the default, with the image's own steamos-manager.
# Runs in the booted test container, as the user, before the desktop does.
set -uo pipefail

state=~/.config/steamos-manager/state.toml
failed=0

check() {
    if [[ $2 == "$3" ]]; then echo "ok    $1"; else echo "FAIL  $1: expected $3, got $2"; failed=1; fi
}
# What Armada runs at the start of every session.
session_starts() { systemctl --user restart armada-steam-default-session.service || failed=1; }

session_starts
check "Pond is the default on a new system" "$(thor-desktop)" pond

# A system from before Pond: Armada had filled in Plasma.
rm -rf ~/.local/state/thor
steamosctl set-default-desktop-session armada-plasma.desktop
session_starts
check "an older system changes to Pond" "$(thor-desktop)" pond
check "and it is stored" "$(grep -c '"thor-pond.desktop"' "$state")" 1

thor-desktop plasma >/dev/null
session_starts
check "choosing Plasma is kept" "$(thor-desktop)" plasma

rm -rf ~/.local/state/thor
thor-desktop mobile >/dev/null
session_starts
check "Plasma Mobile is kept" "$(thor-desktop)" mobile
thor-desktop plasma >/dev/null
session_starts
check "also when Plasma follows it" "$(thor-desktop)" plasma

thor-desktop pond >/dev/null
exit "$failed"
