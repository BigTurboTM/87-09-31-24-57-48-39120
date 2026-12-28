#!/bin/bash
# Which desktop is the default, and what the Thor starts with, with the image's own steamos-manager.
# Runs in the booted test container, as the user, before the desktop does.
set -uo pipefail

state=~/.config/steamos-manager/state.toml
failed=0

check() {
    if [[ $2 == "$3" ]]; then echo "ok    $1"; else echo "FAIL  $1: expected $3, got $2"; failed=1; fi
}
# What Armada runs at the start of every session.
session_starts() { systemctl --user restart armada-steam-default-session.service || failed=1; }

# What Armada runs at every boot, before anyone logs in.
login=/etc/sddm.conf.d
boots() { sudo -n systemctl restart armada-session-default.service || failed=1; }
starts_with() { sed -n 's/^Session=//p' "$login/zz-holo-autologin.conf"; }

# The bottom screen in Game Mode, which only a system with two screens has.
systemctl --user set-environment ARMADA_DEVICE_ENV=/test/device-env
bottom() { systemctl --user is-enabled armada-bottom-screen.service; }

check "Armada has the bottom screen off in Game Mode" "$(bottom)" disabled
boots
check "a new system starts in Pond" "$(starts_with)" thor-pond.desktop
session_starts
check "Pond is the default on a new system" "$(thor-desktop)" pond
check "and the bottom screen is on in Game Mode" "$(bottom)" enabled
systemctl --user disable -q armada-bottom-screen.service
session_starts
check "turning it off is kept" "$(bottom)" disabled

# A system from before Pond: Armada had filled in Plasma.
rm -rf ~/.local/state/thor
steamosctl set-default-desktop-session armada-plasma.desktop
boots
check "an older system starts in Pond" "$(starts_with)" thor-pond.desktop
session_starts
check "an older system changes to Pond" "$(thor-desktop)" pond
check "and it is stored" "$(grep -c '"thor-pond.desktop"' "$state")" 1

thor-desktop plasma >/dev/null
session_starts
check "choosing Plasma is kept" "$(thor-desktop)" plasma
boots
check "and the system starts in it" "$(starts_with)" armada-plasma.desktop

rm -rf ~/.local/state/thor
thor-desktop mobile >/dev/null
session_starts
check "Plasma Mobile is kept" "$(thor-desktop)" mobile
thor-desktop plasma >/dev/null
session_starts
check "also when Plasma follows it" "$(thor-desktop)" plasma

thor-desktop pond >/dev/null

# Game Mode can't run here, so this only answers yes when asked whether it does.
ARMADA_SYSTEMCTL=/usr/bin/true /usr/libexec/armada/steam-default-session || failed=1
check "Game Mode comes back when Steam restarts" "$(starts_with)" gamescope-wayland.desktop
echo '[Autologin]' | sudo -n tee "$login/zzt-holo-temp-login.conf" >/dev/null
boots
check "but the next boot is the desktop again" "$(starts_with)" thor-pond.desktop
check "whatever a switch left behind" "$(ls "$login" | grep -c zzt)" 0
session_starts
check "the desktop comes back too" "$(starts_with)" thor-pond.desktop
systemctl --user disable -q armada-bottom-screen.service
systemctl --user unset-environment ARMADA_DEVICE_ENV
exit "$failed"
