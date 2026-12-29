#!/bin/bash
set -euo pipefail
for _ in {1..600}; do
    [[ -e /results/booting ]] && systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded' && break
    sleep 0.2
done
id -u armada >/dev/null 2>&1 || useradd -u 1000 -d /var/home/armada armada
chown armada: /var/home/armada
usermod -aG video,render,input,wheel armada 2>/dev/null || true
echo 'armada ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/zz-spike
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
TEST_DOCK=none
END
for n in {0..31}; do [[ -e /dev/loop$n ]] || mknod /dev/loop$n b 7 $n; done
rm -f /etc/resolv.conf 2>/dev/null || true
printf 'nameserver 168.63.129.16\nnameserver 1.1.1.1\n' >/etc/resolv.conf || true
mkdir -p /etc/waydroid-extra /var/lib/waydroid; ln -s /way/images /etc/waydroid-extra/images
python3 -I - <<'END'
import configparser
p = "/var/lib/waydroid/waydroid.cfg"
c = configparser.ConfigParser(strict=False); c.read(p)
if not c.has_section("properties"): c.add_section("properties")
c["properties"].update({"ro.hardware.gralloc": "default", "ro.hardware.egl": "swiftshader", "persist.waydroid.suspend": "false",
    "persist.waydroid.multi_windows": "true", "persist.wm.debug.caption_on_shell": "true"})
c.write(open(p, "w"))
END
timeout 300 waydroid init 2>&1 | tr '\r' '\n' | tail -5
grep -A9 '^.properties' /var/lib/waydroid/waydroid.cfg
mount -o remount,rw /sys/fs/cgroup 2>/dev/null || true
chown -R armada: /var/home/armada
SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service
chmod a+rw /dev/uinput
runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PYTHONPATH=/test ARMADA_DEVICE_ENV=/test/device-env /spike/sound.py || true
journalctl -b -u thor-android-windows -u waydroid-container --no-pager -o cat | tail -30
journalctl -b _UID=1000 --no-pager -o cat | grep -iE 'pipewire|wireplumber|android' | tail -30 || true
