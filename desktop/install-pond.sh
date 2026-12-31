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
git apply "$repo"/desktop/patches/{pond,pond-glass,pond-screenshot,pond-palette,pond-updates,pond-bottom,pond-dock,pond-android,pond-setup,pond-about,pond-headphones,pond-wallpapers,pond-look,pond-files,pond-ask,pond-windows,pond-tabs,pond-sidebar,pond-fixes}.patch

find . -name __pycache__ -prune -exec rm -r {} +
rm wallpaper/included/*.jpg
# Our one theme and Settings window replace these.
cd shell
rm themes/{Daylight,Hazel,North,Wisteria}.qml assets/appearance/*-symbol.svg assets/information/{arch,icons}.svg
rm settings/{CategoryButton,SessionButton}.qml settings/appearance/{Accordion,ThemeButton,WallpaperPicker}.qml
rm settings/information/Footer.qml settings/system/Time.qml battery/ProfileSelector.qml
rm assets/settings/{appearance,bluetooth,information,system}.svg
rm -r settings/manual assets/manual
cd ..
# Updates come from thor-update, not from Pond's package manager.
rm shell/updates/Badge.qml
cp "$repo/desktop/updates/State.qml" shell/updates/
cp "$repo/desktop/updates/Page.qml" shell/settings/system/Updates.qml
cp -r shell screenshot wallpaper config "$pond/"
cp -r "$repo/desktop/deck" "$pond/shell/deck"
# The backgrounds: only ours.
rm -rf "$pond/wallpaper/included"
install -D -m 0644 -t "$pond/wallpaper/included" "$repo"/desktop/wallpapers/*.jpg
cp "$repo/desktop/wallpapers/catalog.json" "$pond/wallpaper/"
[[ $(jq -r '.[].file' "$pond/wallpaper/catalog.json" | sort) == $(ls "$pond/wallpaper/included" | sort) ]] || {
    echo "ERROR: catalog.json doesn't list exactly the backgrounds there are" >&2
    exit 1
}
cp "$repo/desktop/game-mode.qml" "$pond/shell/"
# Our theme, for the shell, the terminal, KDE's apps and GTK's. Look.qml has the values they share.
theme=$repo/desktop/theme
cp "$theme/Look.qml" "$pond/shell/"
cp "$theme/Glass.qml" "$pond/shell/themes/"
cp -r "$theme/icons" "$pond/shell/assets/glass"
python3 -I "$theme/fill.py" "$theme/kitty.conf" >"$pond/config/kitty/current-theme.conf"
install -D -m 0644 "$theme/90-thor.gschema.override" -t "$out/usr/share/glib-2.0/schemas"
# KDE's icon loader crashes the shell if two threads use it, so only ordinary pictures may load in the background.
background=$(cd "$pond/shell" && grep -rlE 'asynchronous: *true' --include='*.qml' . | sed 's,^\./,,' | sort | xargs)
if [[ $background != "deck/FileIcon.qml media/Player.qml settings/appearance/WallpaperTile.qml" ]]; then
    echo "ERROR: icons may load in the background in one of: $background" >&2
    exit 1
fi
# Which program answers what apps ask the portal for.
cp -r "$repo/desktop/portal/." "$out/usr/share/"
# The words that the keyboard suggests.
cp "$repo"/desktop/input/pad/{words-en.txt,word-model-en.bin} "$pond/shell/deck/"
install -D -m 0644 "$repo/desktop/input/pad/words-en.LICENSE.txt" "$out/usr/share/licenses/thor-input/words-en.txt"
mkdir -p "$pond/xdg/quickshell"
ln -s ../../shell "$pond/xdg/quickshell/pond-shell"
# Also says which terminal Dolphin and other programs open.
python3 -I "$theme/fill.py" "$theme/kdeglobals" >"$pond/xdg/kdeglobals"
for settings in dolphinrc arkrc gwenviewrc kwriterc kservicemenurc; do
    python3 -I "$theme/fill.py" "$theme/files/$settings" >"$pond/xdg/$settings"
done
install -D -m 0644 -t "$out/usr/share/kxmlgui5/dolphin" "$theme/files/dolphinui.rc"
mkdir -p "$out"/usr/share/{themes/Glass/gtk-3.0,org.kde.syntax-highlighting/themes,union/styles}
python3 -I "$theme/fill.py" "$theme/editor.theme" >"$out/usr/share/org.kde.syntax-highlighting/themes/thor-glass.theme"
python3 -I "$theme/fill.py" "$theme/gtk.css" >"$out/usr/share/themes/Glass/gtk-3.0/gtk.css"
# "Union" is Plasma's own style, which ours is on top of.
cp -r "$theme/union" "$out/usr/share/union/styles/glass"
python3 -I "$theme/fill.py" "$theme/union/contents/css/glass.css" >"$out/usr/share/union/styles/glass/contents/css/glass.css"
echo kitty.desktop >"$pond/xdg/xdg-terminals.list"
# Helium opens web pages. One line for each kind keeps Dolphin's choices for the rest.
printf '[Default Applications]\n' >"$pond/xdg/mimeapps.list"
printf '%s=helium.desktop\n' x-scheme-handler/{http,https,about,unknown} text/html application/xhtml+xml application/pdf \
    >>"$pond/xdg/mimeapps.list"
# Its bars are solid, so our niri takes that one grey for see-through. They are 41 high in Helium's largest size.
# After the rules for all windows, and before the user's own.
cat >>"$pond/config/niri/shell/config.kdl" <<'END'

window-rule {
    match app-id="^helium$"
    glass-bars color="#1a1d1c9e" height=41
    // Incognito tabs have a window of their own. It takes the place of the other one, so they look like one.
    default-column-display "tabbed"
    open-over-own-app true
    tab-indicator {
        active-color "transparent"
        inactive-color "transparent"
        urgent-color "transparent"
    }
    background-effect {
        blur true
        xray true
    }
}
END
# kitty's file keeps its name, which tells its windows apart, but it looks like any terminal.
sed -i 's/^Name=kitty$/Name=Terminal/' "$out/usr/share/applications/kitty.desktop"
rm "$out/usr/share/icons/hicolor/256x256/apps/kitty.png"
cp "$theme/terminal.svg" "$out/usr/share/icons/hicolor/scalable/apps/kitty.svg"
# Dolphin gets its name in customize.sh, as Armada brings it.
install -D -m 0644 "$theme/files.svg" "$out/usr/share/icons/hicolor/scalable/apps/org.kde.dolphin.svg"
cat >>"$pond/config/kitty/etc/kitty.conf" <<'END'
# Its letters are wide and low: this size and height fit the picture and its frame on the top screen.
font_family Libertinus Mono
font_size 9.8
modify_font cell_height 125%
# A picture and details about the Thor when a terminal opens.
shell /usr/libexec/thor/terminal-shell
END
install -D -m 0644 "$repo/desktop/fastfetch.jsonc" "$pond/xdg/fastfetch/config.jsonc"
cp -r wallpaper/desktop "$qml/Wallpaper"
cp -r wallpaper/daylight "$qml/Daylight"
cp -r screenshot/{qmldir,*.qml,assets,clipboard.py} "$qml/Screenshot/"
install -D -m 0644 LICENSE "$out/usr/share/licenses/pond-interface/LICENSE"
