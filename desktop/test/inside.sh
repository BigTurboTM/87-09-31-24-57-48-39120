#!/bin/bash
# Runs in the booted test container, as root.
set -euo pipefail

for _ in {1..600}; do
    [[ -e /results/booting ]] && systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break
    sleep 0.2
done
id -u armada >/dev/null 2>&1 || useradd -u 1000 -d /var/home/armada armada
mkdir -p /var/home/armada
chown armada: /var/home/armada
usermod -aG video,render,input armada 2>/dev/null || true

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

# The top screen is the second connector on the Thor too.
cat >/run/test.env <<END
TEST_CARD=$ours
TEST_IGNORE=${others[*]:-}
ARMADA_MODEL="AYN Thor"
TEST_TOP=${names[1]}
TEST_BOTTOM=${names[0]}
END

SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service

run() { runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }

# steamos-manager keeps the choice of desktop. On the Thor, udev lets it open this.
chmod a+rw /dev/uinput
systemctl start steamos-manager.service

status=0
run /test/default.sh || status=$?
run /test/desktop.py || status=$?
# Armada's Plasma desktops, on two screens of KWin's own.
sed -e 's/=DSI-2$/=Virtual-1/' -e 's/=DSI-1$/=Virtual-0/' \
    < <(ARMADA_MODEL="AYN Thor" /usr/libexec/armada/device-env) >/run/plasma-env
printf '#!/bin/bash\ncat /run/plasma-env\n' >/run/plasma-device-env
chmod 0755 /run/plasma-device-env
run timeout -k 5 150 /test/plasma.py || status=$?
run journalctl --user -b --no-pager >/results/journal.log 2>&1 || true
journalctl -b --no-pager >>/results/journal.log 2>&1 || true
# TEMPORARY
grep -iE "SYN_DROPPED|lagging|libinput|too slow" /results/journal.log | tail -40 | sed 's/^/LAG /' || true
exit "$status"
