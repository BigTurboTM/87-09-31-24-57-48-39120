#!/bin/bash
# Check that the desktop's programs run on this image. Runs inside it.
set -euo pipefail

die() { echo "ERROR: $*" >&2; exit 1; }

export HOME XDG_RUNTIME_DIR
HOME=$(mktemp -d)
XDG_RUNTIME_DIR=$HOME

for file in /usr/bin/{niri,quickshell,xwayland-satellite,fastfetch} \
    /usr/lib64/qt6/plugins/{styles/thorglass,kf6/thumbcreator/thorpictures}.so /usr/lib64/qt6/qml/Thor/{Input,Files}/*.so /usr/lib64/qt6/qml/Pond/System/*.so /usr/lib64/qt6/qml/Pond/Screenshot/Native/*.so; do
    # A missing library or a newer symbol version than the image has.
    problems=$(ldd -r "$file" 2>&1 | grep -E 'not found|undefined symbol' || true)
    [[ -z "$problems" ]] || { echo "$file: $problems" >&2; broken=1; }
done
[[ -z "${broken:-}" ]] || die "libraries are missing or too old"
niri --version
quickshell --version
kitty --version
grep -qx "Name=Terminal" /usr/share/applications/kitty.desktop || die "kitty is not called Terminal"
[[ $(grep '^Name' /usr/share/applications/org.kde.dolphin.desktop) == Name=Files ]] || die "Dolphin is not called Files"
[[ -x /usr/bin/qs ]] || die "quickshell has no qs command"
[[ -f /usr/lib/systemd/user/niri.service && -x /usr/bin/niri-session ]] || die "niri's session files are gone"
[[ -d /usr/share/icons/breeze_cursors ]] || die "the cursor theme is gone"
[[ -f /usr/lib/systemd/user/plasma-kwin_wayland.service ]] || die "Plasma's KWin service is gone, so the top screen would not stay the main one"
# The shell shows the PIN prompt itself.
[[ -u /usr/lib/polkit-1/polkit-agent-helper-1 || -f /usr/lib/systemd/system/polkit-agent-helper.socket ]] || die "nothing checks the PIN for a prompt"
# And the questions of programs, which start what they know as zenity and kdialog.
for name in zenity kdialog; do
    [[ $(readlink /usr/bin/$name) == ../libexec/thor/questions && -x /usr/libexec/thor/dialogs/$name ]] || die "$name would not ask in our dialog"
done
grep -q '^org.freedesktop.impl.portal.Access=thor-questions;' /usr/share/xdg-desktop-portal/niri-portals.conf || die "apps would ask in another dialog"
/usr/bin/python3 -I -c 'import gi; gi.require_version("Gio", "2.0"); from gi.repository import Gio' || die "Python can't answer the portal"
# steam-default-session asks for it by name.
[[ -f /usr/lib/systemd/user/gamescope-session-plus@.service ]] || die "Game Mode runs as another unit now"
# Our keyboard takes the place of Plasma in Game Mode.
grep -qx 'ExecStart=/usr/bin/armada-run-bottom -- /usr/libexec/armada/armada-plasma-session bottom' \
    /usr/lib/systemd/user/armada-bottom-screen.service || die "Armada changed what it shows on the bottom screen in Game Mode"
[[ -f /usr/lib64/qt6/plugins/platforms/libqxcb.so ]] || die "Qt can't open X11 windows, which Game Mode's keyboard is"
for command in kitty dolphin zenity jq gsettings busctl wl-copy grim notify-send xdg-open steamos-session-select gamescopectl pgrep; do
    command -v "$command" >/dev/null || die "$command is gone"
done

[[ $(XDG_CONFIG_DIRS=/usr/share/pond-interface/xdg kreadconfig6 --file kdeglobals --group General --key TerminalService) == kitty.desktop ]] ||
    die "KDE's apps would not open kitty"
ldd /usr/lib/helium/helium | grep 'not found' && die "Helium needs something that the image doesn't have"
[[ $(XDG_CURRENT_DESKTOP=niri XDG_CONFIG_DIRS=/usr/share/pond-interface/xdg gio mime x-scheme-handler/https | head -1) == *helium.desktop* ]] ||
    die "links would not open in Helium"
jq -e . /usr/share/thor/helium/{*,tabs/*}.json >/dev/null || die "Helium's first settings are broken"
# Plasma may have saved colors for the user. Ours come first in Pond.
mkdir -p "$HOME/.config"
printf '[Colors:View]\nBackgroundNormal=255,255,255\n' >"$HOME/.config/kdeglobals"
[[ $(XDG_CONFIG_DIRS=/usr/share/pond-interface/xdg kreadconfig6 --file kdeglobals --group Colors:View --key BackgroundNormal) == 38,38,40 ]] ||
    die "KDE's apps would not be dark"
# A style that doesn't load would leave them in Qt's own, without a word.
[[ -f /usr/share/union/styles/breeze/metadata.json ]] || die "Plasma's Union style, which ours needs, is gone"
timeout 60 python3 -I - <<'PY' || die "the style of KDE's apps doesn't load"
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QPushButton, QStyleFactory
app = QApplication([])
app.setStyle(QStyleFactory.create("ThorGlass"))
assert app.style().metaObject().className() == "GlassStyle"
button = QPushButton("OK")
button.show()
assert button.sizeHint().height() == 36, button.sizeHint().height()
PY
[[ -f /usr/share/icons/ThorGlass/places/64/folder.svg ]] || die "the icons are missing"
[[ $(XDG_CURRENT_DESKTOP=niri GSETTINGS_BACKEND=memory gsettings get org.gnome.desktop.interface color-scheme) == "'prefer-dark'" ]] ||
    die "GTK's apps would not be dark"
# Not grep -q: fc-list fails when nobody reads the rest of its list.
fc-list | grep '/pond/inter/' >/dev/null || die "the theme's font is missing"
fc-list | grep 'LibertinusMono' >/dev/null || die "the terminal's font is missing"

# A new terminal's picture takes its color from the wallpaper. Any picture will do as one.
mkdir -p "$HOME/.config/pond-interface"
echo '{"mode": "custom", "path": "/usr/share/thor/terminal-art/color.png"}' >"$HOME/.config/pond-interface/wallpaper.json"
thor-art update || die "thor-art can't color the picture"

# What a new terminal shows. A mistake in the settings would bring back fastfetch's own.
XDG_CONFIG_DIRS=/usr/share/pond-interface/xdg fastfetch --show-errors | tee /dev/stderr | grep -q 'OS Age' || die "fastfetch doesn't use our settings"
XDG_CONFIG_DIRS=/usr/share/pond-interface/xdg fastfetch --logo none | grep -E 'Storage.* [0-9.]+ GiB / [0-9.]*[1-9][0-9.]* GiB \([0-9]+%\)' >/dev/null ||
    die "a new terminal doesn't show how full the disk is"
fastfetch --show-errors -c "$HOME/.cache/thor/details.jsonc" | grep -q 'OS Age' || die "fastfetch can't read what thor-art made"

# Pond's helpers are Python: everything they import has to be here.
python3 -I - /usr/share/pond-interface/{shell,wallpaper} <<'PY' || die "Pond's helpers miss Python modules"
import ast, importlib.util, pathlib, sys
# Where control.py finds Armada's own module.
sys.path.append("/usr/lib/armada")
missing = set()
for path in (p for folder in sys.argv[1:] for p in pathlib.Path(folder).rglob("*.py")):
    own = {p.stem for p in [*path.parent.glob("*.py"), *path.parent.parent.glob("*.py")]}
    for node in ast.walk(ast.parse(path.read_text())):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
            [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
        missing |= {f"{path.name}: {n}" for n in names
                    if n.split(".")[0] not in own and not importlib.util.find_spec(n.split(".")[0])}
sys.exit("\n".join(sorted(missing)) if missing else 0)
PY

# Choosing a wallpaper. The helper answers with an error as JSON, too.
python3 /usr/share/pond-interface/wallpaper/control.py set custom /usr/share/thor/terminal-art/color.png |
    jq -e '.mode == "custom"' >/dev/null || die "a wallpaper can't be chosen"
# The default one is named in two places.
default=$(python3 -Ic 'import runpy; print(runpy.run_path("/usr/bin/thor-art")["DEFAULT_WALLPAPER"])')
[[ -f $default ]] || die "the default wallpaper is missing"
grep -qF "\"$default\"" /usr/share/pond-interface/shell/settings/appearance/State.qml || die "the desktop has another default wallpaper than the terminal"

# The config the first start writes has to load.
export THOR_NIRI_SESSION=/usr/bin/true ARMADA_SYSTEMCTL=/usr/bin/true ARMADA_MODEL="AYN Thor"
/usr/libexec/thor/pond-session
niri validate -c "$HOME/.config/niri/config.kdl"
rm -rf "$HOME"
