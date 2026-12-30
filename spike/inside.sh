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
for file in usr/libexec/thor/android-windows usr/lib/systemd/system/thor-android-windows.service usr/libexec/thor/pond-session; do
    cp /repo/rootfs/$file /$file
done
cp /repo/rootfs/usr/bin/thor-android /usr/bin/thor-android
# The image is patched already, but not with this branch's change.
sed -i 's/^        "com.google.android.gms",$/        "com.google.android.contacts",\n&/' /usr/lib/waydroid/tools/services/user_manager.py
grep -c google.android.contacts /usr/lib/waydroid/tools/services/user_manager.py
sed -i 's/^import desktop.*//' /dev/null
find /usr/lib/waydroid/tools/services/__pycache__ -name 'user_manager*' -delete
systemctl daemon-reload
mkdir -p /var/lib/thor; [[ "$(cat /way/kind)" == setup ]] || { (umask 077; echo 1205 >/var/lib/thor/pin); }
mkdir -p /etc/systemd/user/niri.service.d
{ echo "[Service]"; [[ ! -e /way/debug ]] || echo "Environment=WAYLAND_DEBUG=server"; echo "StandardError=append:/results/niri.log"; echo "StandardOutput=append:/results/niri.log"; } >/etc/systemd/user/niri.service.d/log.conf
touch /results/niri.log; chmod 0666 /results/niri.log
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
if [[ -e /way/gbm ]]; then
    ls -l /dev/dri /usr/lib/waydroid/tools; grep -rn "gralloc" /usr/lib/waydroid /usr/libexec/armada /etc/waydroid* 2>/dev/null | head -40; find /usr/share /usr/lib -ipath '*waydroid*' -name '*.so' | head -40
    sed -i '/ro.hardware.gralloc/d; /ro.hardware.egl/d' /var/lib/waydroid/waydroid.cfg
fi
waydroid upgrade --offline 2>&1 | tail -3
mount -o remount,rw /sys/fs/cgroup 2>/dev/null || true
chown -R armada: /var/home/armada
[[ ! -e /way/gbm ]] || grep -iE 'gralloc|egl|vulkan' /var/lib/waydroid/waydroid_base.prop /var/lib/waydroid/waydroid.prop || true
SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service
chmod a+rw /dev/uinput
runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PYTHONPATH=/test ARMADA_DEVICE_ENV=/test/device-env KIND="$(cat /way/kind)" /spike/apps.py || true
echo "== logs"
journalctl -b -u thor-android-windows -u waydroid-container --no-pager -o cat | tail -40
echo "== wayland error"; cat /var/lib/waydroid/data/waydroid_hwc_wayland_error.txt /var/home/armada/.local/share/waydroid/data/waydroid_hwc_wayland_error.txt || true
journalctl -b _UID=1000 --no-pager -o short-precise | grep -iE "niri|protocol" | grep -viE "pond-shell|qml" | tail -60 || true
echo "== wrong sizes that niri corrected: $(grep -c 'Android shows' /results/niri.log)"; grep 'Android shows' /results/niri.log | head -20 || true
