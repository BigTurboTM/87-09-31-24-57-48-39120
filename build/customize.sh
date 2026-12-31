#!/bin/bash
# Turn a running Armada container into our image. Runs inside the container.
# THOR_IMAGE and THOR_VERSION name the image being built.
# Usage: customize.sh <repo> <dir holding the built drivers and startup picture> <armada source> <dir from desktop/install-pond.sh>
#
# Every edit to one of Armada's files checks what it replaces, so an Armada
# release that changes it stops the build instead of shipping half a change.
set -euo pipefail

repo=$1
module=$2/rsinput.ko
armada=$3
desktop=$4

die() { echo "ERROR: $*" >&2; exit 1; }

# --- Stick driver ---
kernels=(/usr/lib/modules/*/)
[[ ${#kernels[@]} -eq 1 ]] || die "expected one kernel, found: ${kernels[*]}"
kver=$(basename "${kernels[0]}")
mapfile -t shipped < <(find "/usr/lib/modules/$kver" -name 'rsinput.ko*')
[[ ${#shipped[@]} -eq 1 ]] || die "expected one rsinput module, found: ${shipped[*]:-none}"
case ${shipped[0]} in
    *.ko) install -m 0644 "$module" "${shipped[0]}" ;;
    *.ko.zst) zstd -qf19 "$module" -o "${shipped[0]}" ;;
    *.ko.xz) xz --check=crc32 --lzma2=dict=2MiB -c "$module" >"${shipped[0]}" ;;
    *) die "unknown module compression: ${shipped[0]}" ;;
esac

# --- Touch driver ---
# Linux's own is part of the kernel. Ours takes the panel over from it while the
# Thor starts, see use-touch-driver.
mkdir -p "/usr/lib/modules/$kver/extra"
install -m 0644 "$2/thor-touch.ko" "/usr/lib/modules/$kver/extra/"
depmod -a "$kver"
modinfo -k "$kver" thor-touch >/dev/null || die "the touch driver isn't installed"
modinfo -k "$kver" -F parm rsinput | grep -q '^curve_left:' || die "the installed driver has no curve"

# --- Power converters may idle ---
"$repo/build/free-converters.py" "/usr/lib/modules/$kver/dtb/qcom/qcs8550-ayn-thor.dtb"

# --- Calibration sees the unshaped sticks ---
intercept=/usr/libexec/armada/inputplumber-intercept
grep -q 'InterceptMode' "$intercept" || die "$intercept changed"
mv "$intercept" "$intercept.armada"

# --- The AYN button is a key ---
# InputPlumber gives it to a controller button that neither the desktop nor Steam
# knows, so it does nothing. As this key, niri can start something with it.
buttons=/usr/share/inputplumber/capability_maps/ayn_type2.yaml
grep -qx '    capability_map_id: ayn2' /usr/share/inputplumber/devices/50-ayn_thor.yaml && grep -qx 'id: ayn2' "$buttons" ||
    die "InputPlumber uses other buttons for the Thor"
/usr/bin/python3 -I - "$buttons" <<'PY' || die "$buttons changed"
import pathlib, sys
path = pathlib.Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
code = "          event_code: KEY_F24\n          value_type: button\n    target_event:\n"
old, new = code + "      gamepad:\n        button: QuickAccess2\n", code + "      keyboard: KeyF14\n"
if text.count(old) != 1:
    sys.exit(1)
path.write_text(text.replace(old, new), encoding="utf-8")
PY

# --- Hold Back and press R1 for a screenshot ---
# Made here, it also works while a game or Steam has the controller. Neither of the two
# arrives then. Back alone arrives when it is let go, as it may still become this.
/usr/bin/python3 -I - "$buttons" <<'PY' || die "$buttons changed, so there is no button combination for screenshots"
import pathlib, sys
path = pathlib.Path(sys.argv[1])
text = path.read_text(encoding="utf-8")

def source(code):
    return f"      - evdev:\n          event_type: KEY\n          event_code: {code}\n          value_type: button\n"

def mapping(name, kind, sources, target):
    kind = f"    mapping_type:\n      evdev: {kind}\n" if kind else ""
    return f"  - name: {name}\n{kind}    source_events:\n{''.join(map(source, sources))}    target_event:\n{target}"

back = "      gamepad:\n        button: QuickAccess\n"
old = mapping("Back Button", "", ["BTN_BACK"], back)
if text.count(old) != 1 or "BTN_TR" in text:
    sys.exit(1)
# The first one that fits counts, so R1 alone comes last.
new = "\n".join((
    mapping("Back Button", "delayed_chord", ["BTN_BACK"], back),
    mapping("Screenshot", "chord", ["BTN_BACK", "BTN_TR"], "      keyboard: KeyF15\n"),
    mapping("Right Bumper", "chord", ["BTN_TR"], "      gamepad:\n        button: RightBumper\n")))
path.write_text(text.replace(old, new), encoding="utf-8")
PY

# --- Home and Back in full-screen Android apps ---
# Those have the controller, which has no button for Android's Back. android-windows
# chooses these then, and InputPlumber's usual ones after that.
profile=/usr/share/inputplumber/profiles/default.yaml
grep -qx 'mapping:' "$profile" && ! grep -qE 'button: QuickAccess$|^target_devices:' "$profile" &&
    ! grep -A3 'source_event:' "$profile" | grep -q 'button: Guide$' || die "$profile changed"
install -d /usr/share/thor
sed '/^mapping:$/r /dev/stdin' "$profile" >/usr/share/thor/android-buttons.yaml <<'YAML'
  - name: Home
    source_event:
      gamepad:
        button: Guide
    target_events:
      - keyboard: KeyF16
  - name: Back
    source_event:
      gamepad:
        button: QuickAccess
    target_events:
      - keyboard: KeyF17
YAML

# --- A controller for games in the desktop while Steam isn't running ---
# Steam gets the chosen one back when it starts, whichever way that happens.
steam=/usr/libexec/armada/launch-steam
[[ $(grep -cx '    steam_args=(-steamdeck)' "$steam") -eq 1 ]] || die "$steam changed"
sed -i 's|^    steam_args=(-steamdeck)$|&\n    systemctl --user --no-block start thor-desktop-steam.service 2>/dev/null \|\| true|' "$steam"
bash -n "$steam"
[[ -f /usr/lib/systemd/system/armada-controller-type.service ]] || die "armada-controller-type.service is gone"
grep -q '^CONTROLLER_TYPES = {' /usr/libexec/armada/controller-type && grep -q '"ds5"' /usr/libexec/armada/controller-type ||
    die "Armada has no PlayStation controller any more"
[[ $(/usr/libexec/armada/controller-type get) == deck-uhid ]] || die "Armada has another default controller"
for name in load_type available_types target_devices apply_with_retry; do
    grep -q "^def $name(" /usr/libexec/armada/controller-type || die "controller-type has no $name any more"
done

# --- Eco and Balanced use schedutil ---
profiles=/usr/share/armada/power-profiles.conf
for profile in eco balanced; do
    range="/^\[profile\.$profile\]\$/,/^\$/"
    [[ $(sed -n "${range}p" "$profiles" | grep -c '^cpu_governor=conservative$') -eq 1 ]] ||
        die "profile.$profile no longer uses the conservative governor"
    sed -i "${range}s/^cpu_governor=conservative\$/cpu_governor=schedutil/" "$profiles"
done

# --- Short realtime jobs don't need the fastest core at full speed ---
# rootfs/usr/lib/sysctl.d/60-thor-power.conf sets it. The image has no list of kernel
# options, but a kernel that knows the setting contains its name.
grep -aq 'sched_util_clamp_min_rt_default' "/usr/lib/modules/$kver/vmlinuz" ||
    die "the kernel has no setting for the speed of realtime jobs any more"
if grep -rqs 'sched_util_clamp_min_rt_default' /usr/lib/sysctl.d; then
    echo "::warning::Armada sets the speed of realtime jobs itself now: compare it with ours"
fi

# --- Battery estimates for Steam ---
# Ours is a rewrite, so a new version of Armada's has to be looked at first.
estimates=/usr/libexec/armada/armada-steam-charging-eta
sha256sum -c --quiet <<<"1ae1368aa4d4be418a44cefe6ee1f6275bbb61471331c5d8894197150f0f6f7b  $estimates" ||
    die "$estimates changed: compare it with ours, then update this checksum"

# --- Our files ---
[[ -f /usr/lib/systemd/system/inputplumber.service ]] || die "inputplumber.service is gone"
[[ -d /usr/lib/systemd/system-sleep ]] || die "system-sleep hooks are gone"
grep -qx 'ExecStart=/usr/libexec/armada/suspend-dispatch' /usr/lib/systemd/system/systemd-suspend.service.d/10-armada-suspend.conf ||
    die "Armada changed how it suspends"
while IFS= read -r file; do
    mode=0644
    [[ -x $repo/rootfs/$file ]] && mode=0755
    install -D -m "$mode" "$repo/rootfs/$file" "/$file"
done < <(cd "$repo/rootfs" && find . -type f -printf '%P\n')
# For Bluetooth in Android, which gets them from thor-android-bluetooth.service.
mkdir -p /usr/share/thor/android
cp -r "$repo/android/." /usr/share/thor/android/
chmod -R u=rwX,go=rX /usr/share/thor/android
command -v debugfs >/dev/null || die "debugfs is gone"
/usr/bin/python3 -I -c 'import dbus.mainloop.glib, gbinder; from gi.repository import GLib' || die "Python can't talk to Android or BlueZ any more"
mkdir -p /usr/lib/systemd/system/multi-user.target.wants
ln -sf ../thor-schedutil.service ../thor-touch.service ../thor-factory-reset-cleanup.service /usr/lib/systemd/system/multi-user.target.wants/
ln -sf ../thor-dock.service /usr/lib/systemd/system/multi-user.target.wants/
[[ -f /usr/lib/systemd/system/armada-powerd.service ]] || die "armada-powerd.service is gone"
systemd-analyze verify /usr/lib/systemd/system/thor-{schedutil,touch,android-windows,android-bluetooth,android-files,factory-reset,factory-reset-cleanup}.service
udevadm verify --no-summary /usr/lib/udev/rules.d/61-thor-controller.rules
# For user units it wants a runtime directory, and nobody is logged in here.
runtime=$(mktemp -d)
XDG_RUNTIME_DIR=$runtime systemd-analyze --user verify /usr/lib/systemd/user/thor-{desktop-pad,desktop-steam,android,update-check,update-install}.service \
    /usr/lib/systemd/user/thor-update-check.timer
rm -rf "$runtime"
[[ $(systemd-analyze cat-config systemd/logind.conf | grep '^HoldoffTimeoutSec=' | tail -n 1) == HoldoffTimeoutSec=5s ]] ||
    die "something else sets how long the lid is ignored"

# --- The lid while docked, or while listening ---
# In Game Mode, Steam sleeps for a closed lid. Not while a monitor or a Bluetooth audio
# device is connected.
buttond=/usr/libexec/armada/powerbuttond
[[ $(grep -cx ' *\*"(SW_LID), value 1"\*)' "$buttond") -eq 1 ]] || die "$buttond changed"
sed -i 's|^\( *\)\*"(SW_LID), value 1"\*)$|&\n\1    /usr/libexec/thor/docked \&\& continue\n\1    [[ ! -e /run/thor-headphones/connected ]] \|\| continue|' "$buttond"
bash -n "$buttond"
logind=$(systemd-analyze cat-config systemd/logind.conf | grep '^HandleLidSwitchDocked=' | tail -n 1)
[[ $logind == HandleLidSwitchDocked=ignore ]] || die "a docked Thor would sleep when the lid closes: $logind"
ln -sf ../thor-headphones.service /usr/lib/systemd/system/multi-user.target.wants/
systemd-analyze verify /usr/lib/systemd/system/thor-{dock,headphones}.service
for tool in gamescopectl armada-rgb; do command -v "$tool" >/dev/null || die "$tool is gone"; done
udevadm verify --no-summary /usr/lib/udev/rules.d/60-thor-dock.rules

# --- Screens ---
systemd-analyze verify /usr/lib/systemd/system/thor-{display-state,screen-check}.service
XDG_RUNTIME_DIR=/tmp systemd-analyze verify --user /usr/lib/systemd/user/thor-screen-fix.service

# --- Updates ---
"$repo/build/own-updates.py" "$THOR_IMAGE" "$THOR_VERSION"

# --- Name and PIN ---
for tool in pkexec chpasswd usermod; do command -v "$tool" >/dev/null || die "$tool is gone"; done
grep -q '^armada:' /etc/passwd || die "Armada's user has another name"
systemd-analyze verify /usr/lib/systemd/system/thor-android-pin.service
"$repo/build/use-pin.py"

# --- Android apps ---
"$repo/build/patch-waydroid.py"
# The setup runs from the first start on, see android-setup.
for tool in curl nm-online busctl runuser flock; do command -v "$tool" >/dev/null || die "$tool is gone"; done
ln -sf ../thor-android-setup.service /usr/lib/systemd/system/multi-user.target.wants/
systemd-analyze verify /usr/lib/systemd/system/thor-android-setup.service
runtime=$(mktemp -d)
XDG_RUNTIME_DIR=$runtime systemd-analyze --user verify /usr/lib/systemd/user/thor-android-news.service
rm -rf "$runtime"
# It runs with the desktop, not from the start of the Thor.
[[ $(systemctl is-enabled waydroid-container.service) == disabled ]] || die "Waydroid starts by itself now"
[[ -L /etc/systemd/system/waydroid-container.service.wants/armada-waydroid-input.service ]] || die "Waydroid gets no controller any more"

# --- Helium, the browser ---
# It is a layer of its own, see make-layer.py. What surrounds it is in ours.
# It would open pictures too, instead of Gwenview.
[[ -x /usr/lib/helium/helium-wrapper ]] || die "Helium is missing"
sed '/^GenericName\[/d; /^Comment\[/d; /^Name\[/d; /^#/d; /^Actions=/,$d; s/^Name=.*/Name=Helium Browser/; s#^MimeType=.*#MimeType=text/html;application/xhtml+xml;application/pdf;x-scheme-handler/http;x-scheme-handler/https;#' /usr/lib/helium/helium.desktop >/usr/share/applications/helium.desktop
chmod 0644 /usr/share/applications/helium.desktop
grep -qx 'Exec=helium %U' /usr/share/applications/helium.desktop || die "Helium starts differently now"
grep -qx 'Name=Helium Browser' /usr/share/applications/helium.desktop || die "Helium has no name"
grep -q '^Categories=.*WebBrowser' /usr/share/applications/helium.desktop || die "the gamepad would not know Helium as a browser"
install -D -m 0644 /usr/lib/helium/product_logo_256.png /usr/share/icons/hicolor/256x256/apps/helium.png
# Helium keeps the grid of tabs it knows until the version is another, and its worker
# until that has another name.
tabs=/usr/share/thor/helium/tabs
sum=$(cat "$tabs"/* | cksum | cut -d' ' -f1)
mv "$tabs/worker.js" "$tabs/worker-$sum.js"
sed -i "s/worker\.js/worker-$sum.js/; s/\"version\": \"1\"/\"version\": \"1.$((sum >> 16)).$((sum & 65535))\"/" "$tabs/manifest.json"
grep -q '"version": "1\.[0-9]' "$tabs/manifest.json" && grep -q "\"worker-$sum.js\"" "$tabs/manifest.json" || die "the grid of tabs has no version"
# Wherever Armada names Firefox, which is deleted below. /etc belongs to the user;
# programs skip its missing Firefox and find these.
grep -rlF org.mozilla.firefox.desktop /usr/share --include='*.list' --include='*rc' --include='*.js' --include='*.conf' 2>/dev/null |
    while read -r file; do
        echo "Helium takes Firefox's place in $file"
        sed -i 's/org\.mozilla\.firefox\.desktop/helium.desktop/g' "$file"
    done

# --- Pond desktop ---
cp -a --no-preserve=ownership "$desktop/usr/." /usr/
# Programs ask in our dialog. The real ones stay for what it can't show, and for Plasma.
mkdir -p /usr/libexec/thor/dialogs
for name in zenity kdialog; do
    [[ -x /usr/bin/$name && ! -L /usr/bin/$name ]] || die "$name is gone"
    mv "/usr/bin/$name" /usr/libexec/thor/dialogs/
    ln -s ../libexec/thor/questions "/usr/bin/$name"
done
glib-compile-schemas /usr/share/glib-2.0/schemas
# Dolphin's file keeps its name, which tells its windows apart, but it is listed as Files.
sed -i '/^Name\[/d; s/^Name=Dolphin$/Name=Files/' /usr/share/applications/org.kde.dolphin.desktop
# A new user's home starts without the folders that nothing here uses.
sed -i -E '/^(DESKTOP|TEMPLATES|PUBLICSHARE|PROJECTS)=/d' /etc/xdg/user-dirs.defaults
grep -qx 'DOWNLOAD=Downloads' /etc/xdg/user-dirs.defaults || die "a new home gets no usual folders any more"
"$repo/desktop/check.sh"
# Offer it beside the two Plasma desktops, and make it the default.
/usr/bin/python3 -I "$repo/desktop/add-choice.py"

# Plasma opens kitty too, and a new one gets its icon in place of Konsole's.
kde=/usr/share/kde-settings/kde-profile/default/xdg/kdeglobals
kwriteconfig6 --file "$kde" --group General --key TerminalApplication kitty
kwriteconfig6 --file "$kde" --group General --key TerminalService kitty.desktop
chmod 0644 "$kde"
grep -qx 'TerminalService=kitty.desktop' "$kde" || die "Plasma would not open kitty"
for file in /usr/share/kde-settings/kde-profile/default/xdg/kicker-extra-favoritesrc \
    /usr/share/plasma/shells/org.kde.plasma.desktop/contents/updates/armada-pins.js; do
    grep -qF org.kde.konsole.desktop "$file" || die "$file has no Konsole any more"
    sed -i 's/org\.kde\.konsole\.desktop/kitty.desktop/' "$file"
    # Bazaar is deleted below. It has a line of its own in one, and a place in a list in the other.
    sed -i -e '/^ *"applications:io\.github\.kolunmi\.Bazaar\.desktop",$/d' -e 's/io\.github\.kolunmi\.Bazaar\.desktop;//' "$file"
done

# --- Startup and shutdown picture, and the login screen ---
splash=/usr/libexec/armada/armada-splash
[[ -x $splash && -f /usr/share/armada/splash/font.ttf ]] || die "Armada has another startup picture"
install -m 0755 "$2/armada-splash" "$splash"
[[ $(ldd "$splash") != *'not found'* ]] || die "the startup picture misses a library"
"$repo/startup/words.py"
bash -n /usr/libexec/armada/armada-splash-run
inter=$(fc-list | sed -n 's/^\([^:]*\/pond\/inter\/[^:]*\.ttf\):.*/\1/p' | sort -u)
[[ -f $inter ]] || die "the theme's font is not one file: $inter"
install -m 0644 "$inter" /usr/share/armada/splash/font.ttf
login=/usr/share/sddm/themes/thor
mkdir -p "$login"
install -m 0644 "$repo"/startup/login/{Main.qml,metadata.desktop} "$repo/desktop/deck/Glass.qml" "$repo/desktop/deck/icons/erase.svg" "$login/"
install -m 0644 "$repo/startup/login/thor.conf" /usr/lib/sddm/sddm.conf.d/
[[ -x /usr/bin/sddm-greeter-qt6 ]] || die "SDDM has no login screen for Qt 6"
! grep -rqs '^Current=' /etc/sddm.conf /etc/sddm.conf.d || die "Armada sets its own login screen now"

# --- Default apps ---
"$repo/build/remove-apps.sh" "$repo/build/removed-apps.txt" /tmp/thor-deleted
# Plasma and its lock screen show the wallpaper named Default, which was Fedora's.
wallpaper=/usr/share/wallpapers/Thor
mkdir -p "$wallpaper/contents/images"
ln -s /usr/share/pond-interface/wallpaper/included/deer.jpg "$wallpaper/contents/images/2560x1440.jpg"
echo '{"KPlugin": {"Id": "Thor", "Name": "Deer", "License": "Unsplash License"}}' >"$wallpaper/metadata.json"
[[ -L /usr/share/wallpapers/Default ]] || die "Plasma's default wallpaper is set differently now"
ln -sfn Thor /usr/share/wallpapers/Default
[[ -f /usr/share/wallpapers/Fedora/contents/images/2560x1440.jpg ]] || die "Plasma has no wallpaper"
# Armada Store lists Heroic as part of the system.
/usr/bin/python3 -I - /usr/share/decky-plugins/armada-store/catalog.json <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    catalog = json.load(f)
kept = [app for app in catalog["apps"] if app["id"] != "heroic"]
if len(kept) == len(catalog["apps"]):
    print("::warning::Armada Store no longer lists Heroic: remove this step")
catalog["apps"] = kept
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(catalog, f, indent=2, ensure_ascii=False)
PY
"$repo/build/hide-apps.py" "$repo/build/hidden-apps.txt"

# --- Keyboard in Game Mode ---
# Armada Control's switch for the bottom screen now shows ours. Only a label, so not worth stopping for.
label="Run Plasma Mobile on the second display"
control=/usr/share/decky-plugins/armada-control/dist/index.js
if grep -qF "$label" "$control"; then
    sed -i "s/$label/Show the keyboard and trackpad on it in Game Mode/" "$control"
else
    echo "::warning::Armada Control describes its bottom screen switch differently now"
fi
# The keyboard is there to sign in to Steam with, too.
"$repo/build/unlock-before-sign-in.py"

# --- Background programs ---
# tuned sets its own CPU governor over the chosen power profile. Armada dropped
# it after 20261109, so it may be missing.
for unit in tuned.service tuned-ppd.service; do
    [[ ! -f /usr/lib/systemd/system/$unit ]] || ln -sf /dev/null "/usr/lib/systemd/system/$unit"
done
# tuned-ppd also connected Desktop Mode's power slider. Later Armada releases do
# that in armada-powerd; until then ours does.
if ! grep -q 'org.freedesktop.UPower.PowerProfiles' /usr/libexec/armada/armada-powerd; then
    cp -r --no-preserve=ownership "$repo/backports/power-slider/usr/." /usr/
    systemd-analyze verify /usr/lib/systemd/system/thor-power-slider.service
else
    echo "::warning::Armada connects the power slider itself now: remove backports/power-slider"
fi
# The rest stay off unless thor-background turns them on.
"$repo/build/background-conditions.sh" "$repo/rootfs/usr/share/thor/background.conf" /usr/lib/systemd

# --- Early boot image ---
# It carries its own copy of the stick driver, which is loaded first and would
# win. Rebuild it with Armada's script, after every change to the modules.
initramfs=/usr/lib/modules/$kver/initramfs.img
early=$(lsinitrd "$initramfs" | awk '$NF ~ /\/rsinput\.ko/ {print $NF}')
if [[ -n $early ]]; then
    bash "$armada/build_files/55-generate-initramfs.sh"
    check=$(mktemp -d)
    lsinitrd -f "$early" "$initramfs" >"$check/${early##*/}"
    parms=$(modinfo -F parm "$check/${early##*/}")
    grep -q '^curve_left:' <<<"$parms" || die "the early boot image still has the old stick driver"
    rm -rf "$check"
fi
[[ $(lsinitrd -f usr/libexec/armada/armada-splash "$initramfs" | sha256sum) == $(sha256sum <"$splash") ]] ||
    die "the early boot image has another startup picture"

bootc container lint
