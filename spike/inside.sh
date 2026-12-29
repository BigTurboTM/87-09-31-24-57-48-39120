#!/bin/bash
# Throwaway.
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
systemctl stop thor-android-setup.service || true
install -m 0755 /repo/rootfs/usr/libexec/thor/android-windows /usr/libexec/thor/android-windows
if [[ -e /way/prompts.so ]]; then
    install -D -m 0644 /way/prompts.so /var/lib/waydroid/overlay/odm/lib64/hw/hwcomposer.waydroid.so
    install -m 0755 /repo/rootfs/usr/libexec/thor/pond-session /usr/libexec/thor/pond-session
fi
rm -f /etc/resolv.conf 2>/dev/null || true
printf 'nameserver 168.63.129.16\nnameserver 1.1.1.1\n' >/etc/resolv.conf || true
mkdir -p /var/lib/waydroid /etc/waydroid-extra; ln -s /way/images /etc/waydroid-extra/images
timeout 900 waydroid init 2>&1 | tr '\r' '\n' | tail -5
python3 -I - <<'END'
import configparser
p = "/var/lib/waydroid/waydroid.cfg"
c = configparser.ConfigParser(strict=False); c.read(p)
if not c.has_section("properties"): c.add_section("properties")
c["properties"].update({"ro.hardware.gralloc": "default", "ro.hardware.egl": "swiftshader",
    "persist.waydroid.multi_windows": "true", "persist.wm.debug.caption_on_shell": "true", "persist.waydroid.suspend": "false"})
with open(p, "w") as f: c.write(f)
END
waydroid upgrade --offline 2>&1 | tail -3
mount -o remount,rw /sys/fs/cgroup 2>/dev/null || true
chown -R armada: /var/home/armada
SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service
chmod a+rw /dev/uinput
runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PYTHONPATH=/test ARMADA_DEVICE_ENV=/test/device-env /spike/freeze.py || true
echo "== logs"
journalctl -b -u thor-android-windows -u waydroid-container --no-pager -o cat | tail -40
