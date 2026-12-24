#!/bin/bash
# Check that the desktop's programs run on this image. Runs inside it.
set -euo pipefail

die() { echo "ERROR: $*" >&2; exit 1; }

export HOME XDG_RUNTIME_DIR
HOME=$(mktemp -d)
XDG_RUNTIME_DIR=$HOME

for file in /usr/bin/{niri,quickshell,xwayland-satellite,wheekboard,fastfetch} \
    /usr/lib64/qt6/qml/Pond/System/*.so /usr/lib64/qt6/qml/Pond/Screenshot/Native/*.so; do
    # A missing library or a newer symbol version than the image has.
    problems=$(ldd -r "$file" 2>&1 | grep -E 'not found|undefined symbol' || true)
    [[ -z "$problems" ]] || { echo "$file: $problems" >&2; broken=1; }
done
[[ -z "${broken:-}" ]] || die "libraries are missing or too old"
niri --version
quickshell --version
[[ -x /usr/bin/qs ]] || die "quickshell has no qs command"
[[ -f /usr/lib/systemd/user/niri.service && -x /usr/bin/niri-session ]] || die "niri's session files are gone"
[[ -d /usr/share/icons/breeze_cursors ]] || die "the cursor theme is gone"
[[ -x /usr/libexec/kf6/polkit-kde-authentication-agent-1 ]] || die "the password prompt is gone"
for command in konsole dolphin zenity jq gsettings busctl wl-copy steamos-session-select; do
    command -v "$command" >/dev/null || die "$command is gone"
done

# The config the first start writes has to load.
export THOR_NIRI_SESSION=/usr/bin/true ARMADA_SYSTEMCTL=/usr/bin/true ARMADA_MODEL="AYN Thor"
/usr/libexec/thor/pond-session
niri validate -c "$HOME/.config/niri/config.kdl"
rm -rf "$HOME"
