#!/bin/bash
# Try the desktop on two virtual screens with two virtual touchscreens.
# Usage: run.sh <image> <directory for pictures and logs>
#
# Needs root and a kernel with vkms and uinput, like GitHub's runners.
set -euo pipefail

image=$1
results=$2
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$results"
chmod 0777 "$results"

# One graphics card with two screens, like the Thor, and a dock without a monitor.
modprobe vkms create_default_dev=0
modprobe uinput
modprobe uhid
modprobe hid_playstation
# The machine's own udev looks at the controllers, so it needs our rules.
mkdir -p /run/udev/rules.d
cp "$here/../../rootfs/usr/lib/udev/rules.d/61-thor-controller.rules" /run/udev/rules.d/
udevadm control --reload
card=/sys/kernel/config/vkms/thor
if [[ ! -d $card ]]; then
    mkdir "$card"
    for n in 0 1 2; do
        mkdir "$card/planes/$n" "$card/crtcs/$n" "$card/encoders/$n" "$card/connectors/$n"
        echo 1 >"$card/planes/$n/type"
        ln -s "$card/crtcs/$n" "$card/planes/$n/possible_crtcs/"
        ln -s "$card/crtcs/$n" "$card/encoders/$n/possible_crtcs/"
        ln -s "$card/encoders/$n" "$card/connectors/$n/possible_encoders/"
    done
    echo 2 >"$card/connectors/2/status"
    echo 1 >"$card/enabled"
fi
udevadm settle
# On the Thor's chip any plane can serve either screen.
if [[ ! -d /sys/module/share_planes ]]; then
    module=$(mktemp -d)
    cp "$here"/share-planes/* "$module"
    make -sC "/lib/modules/$(uname -r)/build" M="$module" modules
    # Ours is the one with several screens.
    ours=$(basename -a /sys/class/drm/card*-Virtual-* | cut -d- -f1 | uniq -d)
    insmod "$module/share_planes.ko" card="/dev/dri/$ours"
fi
for status in /sys/class/drm/card*-*/status; do echo "$status $(<"$status")"; done

# Its Back button makes udev take the test's controller for a mouse, so niri would open it. The
# shell looks at it too, as it is as virtual as InputPlumber's, and would think that a game uses it.
rule=/run/udev/rules.d/99-thor-test.rules
mkdir -p "${rule%/*}"
echo 'SUBSYSTEM=="input", ATTRS{name}=="AYN Odin2 Gamepad", ENV{LIBINPUT_IGNORE_DEVICE}="1"' >"$rule"
udevadm control --reload

# The touchscreens have to exist before the container copies /dev.
pipes=$(mktemp -d)
chmod 0755 "$pipes"
"$here/touch.py" "$pipes/touch" >"$results/touch.log" 2>&1 &
touch=$!
# 1 plugs the docked monitor in, 2 unplugs it.
mkfifo -m 0666 "$pipes/dock"
while read -r state <"$pipes/dock"; do echo "$state" >"$card/connectors/2/status"; done &
dock=$!
"$here/watch.py" "$results/game-keyboard" 2>"$results/watch.log" &
watch=$!
trap 'kill "$touch" "$watch" "$dock"; chmod -R a+rX "$results"; podman rm -f thor-test >/dev/null 2>&1 || true' EXIT
for _ in {1..50}; do [[ -p $pipes/touch ]] && break; sleep 0.1; done
udevadm settle

# Write down where programs crash. systemd in the container sets its own way, so inside.sh sets this one.
command -v gdb >/dev/null || { apt-get update -q && apt-get install -yq gdb; } >"$results/apt.log" 2>&1
install -m 0755 "$here/crash.sh" /usr/local/bin/thor-crash
echo 4 >/proc/sys/kernel/core_pipe_limit
crashes=$(mktemp -d)
echo "|/usr/local/bin/thor-crash $crashes %P %e %s" >"$pipes/core_pattern"

podman run -d --name thor-test --privileged --systemd=always --pids-limit=-1 \
    -v /run/udev:/run/udev:ro -v "$here:/test:ro" -v "$results:/results" -v "$pipes:/pipes" \
    --entrypoint /test/boot.sh "$image" >/dev/null
podman exec thor-test /test/inside.sh && status=0 || status=$?

for _ in {1..60}; do [[ -z $(find "$crashes" -name '*.core') ]] && break; sleep 1; done
for crash in "$crashes"/*.txt; do
    [[ -f $crash ]] || continue
    cp "$crash" "$results/"
    echo "CRASH $(cut -c1-260 "$crash" | head -120)"
    # The desktop itself has to keep running.
    [[ $(head -1 "$crash") != *': '@(qs|*niri)' '* ]] || status=1
done
exit "$status"
