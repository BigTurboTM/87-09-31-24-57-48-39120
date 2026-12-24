#!/bin/bash
# Runs in the booted test container, as root.
set -euo pipefail

for _ in {1..50}; do
    systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break
    sleep 0.2
done
id -u armada >/dev/null 2>&1 || useradd -u 1000 -d /var/home/armada armada
mkdir -p /var/home/armada /tmp/tools
chown armada: /var/home/armada
usermod -aG video,render,input armada 2>/dev/null || true

# For the test only, never part of the image.
dnf5 -yq download --destdir /tmp/tools grim seatd
for rpm in /tmp/tools/*.rpm; do
    rpm2archive -n - <"$rpm" | tar -x -C / ./usr/bin
done

# The card with two connectors, and any other one, which niri has to ignore.
for card in /dev/dri/card*; do
    connectors=("/sys/class/drm/${card##*/}"-Virtual-*)
    if ((${#connectors[@]} == 2)); then
        ours=$card
        names=("${connectors[@]##*/card?-}")
    else
        others+=("$card")
    fi
done
echo "screens: ${names[*]} on $ours"

cat >/run/test.env <<END
TEST_CARD=$ours
TEST_IGNORE=${others[*]:-}
ARMADA_MODEL="AYN Thor"
TEST_TOP=${names[0]}
TEST_BOTTOM=${names[1]}
END

SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service

run() { runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }

status=0
run /test/desktop.py || status=$?
run journalctl --user -b --no-pager >/results/journal.log 2>&1 || true
journalctl -b --no-pager >>/results/journal.log 2>&1 || true
exit "$status"
