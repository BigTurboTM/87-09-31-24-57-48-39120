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

# One graphics card with two connectors, like the Thor.
modprobe vkms create_default_dev=0
modprobe uinput
card=/sys/kernel/config/vkms/thor
if [[ ! -d $card ]]; then
    mkdir "$card"
    for n in 0 1; do
        mkdir "$card/planes/$n" "$card/crtcs/$n" "$card/encoders/$n" "$card/connectors/$n"
        echo 1 >"$card/planes/$n/type"
        ln -s "$card/crtcs/$n" "$card/planes/$n/possible_crtcs/"
        ln -s "$card/crtcs/$n" "$card/encoders/$n/possible_crtcs/"
        ln -s "$card/encoders/$n" "$card/connectors/$n/possible_encoders/"
    done
    echo 1 >"$card/enabled"
fi
udevadm settle
for status in /sys/class/drm/card*-*/status; do echo "$status $(<"$status")"; done

# The touchscreens have to exist before the container copies /dev.
pipes=$(mktemp -d)
chmod 0755 "$pipes"
"$here/touch.py" "$pipes/touch" >"$results/touch.log" 2>&1 &
touch=$!
trap 'kill "$touch"; podman rm -f thor-test >/dev/null 2>&1 || true' EXIT
for _ in {1..50}; do [[ -p $pipes/touch ]] && break; sleep 0.1; done
udevadm settle

podman run -d --name thor-test --privileged --systemd=always \
    -v /run/udev:/run/udev:ro -v "$here:/test:ro" -v "$results:/results" -v "$pipes:/pipes" \
    --entrypoint /bin/bash "$image" -c "systemctl mask -q systemd-udevd.service systemd-udevd-{control,kernel}.socket systemd-udev-{trigger,settle}.service; exec /sbin/init --unit=basic.target" >/dev/null
podman exec thor-test /test/inside.sh
