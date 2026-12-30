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
usermod -aG video,render,input,wheel armada 2>/dev/null || true
# default.sh acts as the system now and then.
echo 'armada ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/zz-test
chmod 0440 /etc/sudoers.d/zz-test

# So that the first setup only asks for a name and a PIN.
ln -sf ../usr/share/zoneinfo/Europe/Berlin /etc/localtime

# The card with three connectors, and any other one, which niri has to ignore.
for card in /dev/dri/card*; do
    connectors=("/sys/class/drm/${card##*/}"-Virtual-*)
    if ((${#connectors[@]} == 3)); then
        ours=$card
        names=()
        for connector in "${connectors[@]}"; do
            # Nothing is plugged into the dock yet.
            if [[ $(<"$connector/status") == disconnected ]]; then dock=${connector##*/card?-}
            else names+=("${connector##*/card?-}"); fi
        done
    else
        others+=("$card")
    fi
done
echo "screens: ${names[*]} on $ours, dock: $dock"

# The top screen is the second connector on the Thor too.
cat >/run/test.env <<END
TEST_CARD=$ours
TEST_IGNORE=${others[*]:-}
ARMADA_MODEL="AYN Thor"
TEST_TOP=${names[1]}
TEST_BOTTOM=${names[0]}
TEST_DOCK=$dock
END

SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service

run() { runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }

# steamos-manager keeps the choice of desktop. On the Thor, udev lets it open this.
chmod a+rw /dev/uinput
systemctl start steamos-manager.service

# InputPlumber as on the Thor, except that it can't recognize this machine as one.
mkdir -p /etc/inputplumber/devices.d
sed '/^matches:/,/^$/c matches: []\n' /usr/share/inputplumber/devices/50-ayn_thor.yaml >/etc/inputplumber/devices.d/00-test.yaml
mkdir -p /run/systemd/system/inputplumber.service.d
printf '[Service]\nEnvironment=LOG_LEVEL=debug\n' >/run/systemd/system/inputplumber.service.d/90-test.conf
systemctl daemon-reload
systemctl start inputplumber.service || true

# The container only has the devices from before it started. This brings the controllers that InputPlumber makes.
while sleep 0.3; do
    for node in /dev/input/{event,js}*; do
        [[ -e /sys/class/input/${node##*/} ]] || rm -f "$node" || true
    done
    for device in /sys/class/input/{event,js}*; do
        node=/dev/input/${device##*/}
        [[ ! -e $node ]] && IFS=: read -r major minor <"$device/dev" || continue
        mknod -m 0666 "$node" c "$major" "$minor" || true
    done
done 2>/dev/null &
nodes=$!
trap 'kill "$nodes"' EXIT

cat /pipes/core_pattern >/proc/sys/kernel/core_pattern

status=0
run /test/pad.sh || { status=$?; journalctl -b -u inputplumber --no-pager | tail -60; }
run /test/default.sh || status=$?
# The system only asks for the PIN in a session, which SDDM starts on the Thor.
rm -f /run/nologin
systemd-run -q --unit=test-session -p PAMName=login -p User=armada -E XDG_SESSION_TYPE=wayland -E XDG_SESSION_CLASS=user sleep infinity
for _ in {1..20}; do [[ -n $(loginctl show-user armada -P Display) ]] && break; sleep 0.25; done
loginctl list-sessions --no-pager
run /test/desktop.py || status=$?
systemctl stop test-session.service
run timeout -k 5 240 /test/browser.py || status=$?
run timeout -k 5 240 /test/dock.py || status=$?
((status == 0)) || journalctl -b -u inputplumber --no-pager | grep -iE 'target device|defer|error|warn' | tail -40 || true
# Armada's Plasma desktops, on two screens of KWin's own.
sed -e 's/=DSI-2$/=Virtual-1/' -e 's/=DSI-1$/=Virtual-0/' \
    < <(ARMADA_MODEL="AYN Thor" /usr/libexec/armada/device-env) >/run/plasma-env
printf '#!/bin/bash\ncat /run/plasma-env\n' >/run/plasma-device-env
chmod 0755 /run/plasma-device-env
run timeout -k 5 150 /test/plasma.py || status=$?
run journalctl --user -b --no-pager >/results/journal.log 2>&1 || true
journalctl -b --no-pager >>/results/journal.log 2>&1 || true
exit "$status"
