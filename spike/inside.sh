#!/bin/bash
set -euo pipefail
for _ in {1..600}; do
    [[ -e /results/booting ]] && systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break
    sleep 0.2
done
id -u armada >/dev/null 2>&1 || useradd -u 1000 -d /var/home/armada armada
chown armada: /var/home/armada
usermod -aG video,render,input,wheel armada 2>/dev/null || true
echo 'armada ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/spike
for card in /dev/dri/card*; do
    connectors=("/sys/class/drm/${card##*/}"-Virtual-*)
    if ((${#connectors[@]} == 2)); then ours=$card; names=("${connectors[@]##*/card?-}"); else others+=("$card"); fi
done
cat >/run/test.env <<END
TEST_CARD=$ours
TEST_IGNORE=${others[*]:-}
ARMADA_MODEL="AYN Thor"
TEST_TOP=${names[1]}
TEST_BOTTOM=${names[0]}
END
for n in {0..31}; do [[ -e /dev/loop$n ]] || mknod /dev/loop$n b 7 $n; done
tar -xf /way/waydroid.tar -C / --exclude='usr/lib/systemd/system/waydroid-container.service.d*'
systemctl daemon-reload
systemctl reload dbus-broker 2>/dev/null || systemctl reload dbus || true
echo "== init"
mkdir -p /etc/waydroid-extra; ln -s /way/images /etc/waydroid-extra/images
timeout 900 waydroid init 2>&1 | tr '\r' '\n' | grep -v Downloading | tail -20
cat >>/var/lib/waydroid/waydroid.cfg <<END

[properties]
persist.waydroid.multi_windows=true
ro.hardware.gralloc=default
ro.hardware.egl=swiftshader
END
python3 - <<'END'
import configparser
p="/var/lib/waydroid/waydroid.cfg"
c=configparser.ConfigParser(strict=False); c.read(p); c.write(open(p,"w")); print(open(p).read())
END
waydroid upgrade -o 2>&1 | tail -5
systemctl start waydroid-container.service || journalctl -b -u waydroid-container --no-pager | tail -30
cp /way/fdroid.apk /var/home/armada/; chown armada: /var/home/armada/fdroid.apk
SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service
chmod a+rw /dev/uinput
runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PYTHONPATH=/test /spike/android.py || true
echo "== container log"; tail -40 /var/lib/waydroid/waydroid.log || true
journalctl -b -u waydroid-container --no-pager | tail -20
