#!/bin/bash
# Throwaway. desktop/test/run.sh, shortened, with Waydroid.
set -euo pipefail
image=$1 way=$2 results=$3 kind=$4
top=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$results"; chmod 0777 "$results"
modprobe vkms create_default_dev=0; modprobe uinput; modprobe uhid; modprobe loop || true
card=/sys/kernel/config/vkms/thor
mkdir "$card"
for n in 0 1; do
    mkdir "$card/planes/$n" "$card/crtcs/$n" "$card/encoders/$n" "$card/connectors/$n"
    echo 1 >"$card/planes/$n/type"
    ln -s "$card/crtcs/$n" "$card/planes/$n/possible_crtcs/"
    ln -s "$card/crtcs/$n" "$card/encoders/$n/possible_crtcs/"
    ln -s "$card/encoders/$n" "$card/connectors/$n/possible_encoders/"
done
echo 1 >"$card/enabled"
udevadm settle
pipes=$(mktemp -d); chmod 0755 "$pipes"
"$top/desktop/test/touch.py" "$pipes/touch" >"$results/touch.log" 2>&1 &
touch=$!
trap 'kill "$touch"; podman rm -f thor-test >/dev/null 2>&1 || true' EXIT
for _ in {1..50}; do [[ -p $pipes/touch ]] && break; sleep 0.1; done
udevadm settle
data=$(mktemp -d /var/tmp/wayXXXX); home=$(mktemp -d /var/tmp/homeXXXX); chmod 0755 "$data" "$home"
podman run -d --name thor-test --privileged --systemd=always --pids-limit=-1 \
    -v /run/udev:/run/udev:ro -v /lib/modules:/lib/modules:ro -v "$top/desktop/test:/test:ro" -v "$top/spike:/spike:ro" -v "$top:/repo:ro" \
    -v "$results:/results" -v "$pipes:/pipes" -v "$way:/way:ro" \
    -v "$data:/var/lib/waydroid" -v "$home:/var/home/armada" \
    --entrypoint /test/boot.sh "$image" >/dev/null
podman exec thor-test /spike/inside.sh "$kind" || { podman logs thor-test 2>&1 | tail -20; exit 1; }
