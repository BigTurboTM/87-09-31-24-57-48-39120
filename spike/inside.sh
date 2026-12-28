#!/bin/bash
set -euo pipefail
kind=$1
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
mkdir -p /etc/systemd/system/waydroid-container.service.wants
ln -sf /usr/lib/systemd/system/armada-waydroid-input.service /etc/systemd/system/waydroid-container.service.wants/
# This branch's files
cd /repo/rootfs
for f in usr/bin/thor-android usr/libexec/thor/{android-windows,pond-start,pond-session} usr/lib/systemd/system/thor-android-windows.service \
    usr/lib/systemd/user/thor-android.service usr/share/polkit-1/rules.d/60-thor-android.rules usr/libexec/thor/android-bluetooth usr/lib/systemd/system/thor-android-bluetooth.service; do
    mode=0644; [[ -x $f ]] && mode=0755; install -D -m $mode "$f" "/$f"
done
mkdir -p /usr/share/thor/android; cp -r /repo/android/. /usr/share/thor/android/
cp /spike/bluez.conf /etc/dbus-1/system.d/
cd /
/repo/build/patch-waydroid.py
systemctl daemon-reload
systemd-analyze verify /usr/lib/systemd/system/thor-android-windows.service || true
systemctl reload dbus-broker 2>/dev/null || systemctl reload dbus || true
systemctl mask bluetooth.service; systemctl stop bluetooth.service; systemd-run -u fake-bluez /spike/bluez.py; systemctl restart polkit 2>/dev/null || true
ls -l /etc/resolv.conf; ip -br addr || true
rm -f /etc/resolv.conf 2>/dev/null || true
printf 'nameserver 168.63.129.16\nnameserver 1.1.1.1\n' >/etc/resolv.conf || true
curl -sS -m 10 -o /dev/null -w 'network: %{http_code}\n' https://ota.waydro.id/ || true
mkdir -p /var/lib/waydroid
if [[ $kind == VANILLA ]]; then
    mkdir -p /etc/waydroid-extra; ln -s /way/images /etc/waydroid-extra/images
    timeout 900 waydroid init 2>&1 | tr '\r' '\n' | tail -5
    python3 -I - <<'END'
import configparser
p = "/var/lib/waydroid/waydroid.cfg"
c = configparser.ConfigParser(strict=False); c.read(p)
if not c.has_section("properties"): c.add_section("properties")
c["properties"].update({"ro.hardware.gralloc": "default", "ro.hardware.egl": "swiftshader"})
c.write(open(p, "w"))
END
    cp /way/fdroid.apk /var/home/armada/
else
    # The Thor's processor can't run 32-bit apps on all of its cores.
    sed -i 's/^def host():/def is_32bit_capable():\n    return False\n\n&/' /usr/lib/waydroid/tools/helpers/arch.py; rm -rf /usr/lib/waydroid/tools/helpers/__pycache__/arch*
    # No graphics chip here: Waydroid has to know before it starts.
    mkdir -p /etc/waydroid-extra
    sed -i 's|^    sudo waydroid upgrade --offline|    sudo /usr/bin/python3 -I -c "import configparser as c; p=\\"/var/lib/waydroid/waydroid.cfg\\"; x=c.ConfigParser(); x.read(p); x[\\"properties\\"][\\"ro.hardware.gralloc\\"]=\\"default\\"; x[\\"properties\\"][\\"ro.hardware.egl\\"]=\\"swiftshader\\"; x.write(open(p,\\"w\\"))"\n&|' /usr/bin/thor-android
    grep -n -A1 swiftshader /usr/bin/thor-android
fi
mount -o remount,rw /sys/fs/cgroup 2>/dev/null || true
chown -R armada: /var/home/armada
SEATD_VTBOUND=0 seatd -g video >/results/seatd.log 2>&1 &
loginctl enable-linger armada
systemctl start user@1000.service
chmod a+rw /dev/uinput
runuser -u armada -- env HOME=/var/home/armada XDG_RUNTIME_DIR=/run/user/1000 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PYTHONPATH=/test ARMADA_DEVICE_ENV=/test/device-env "/spike/${kind,,}.py" || true
echo "== logs"
journalctl -b -u thor-android-windows -u thor-android-bluetooth -u fake-bluez -u waydroid-container -u armada-waydroid-input --no-pager -o cat | tail -150
journalctl -b _UID=1000 --no-pager -o cat | grep -iE 'android|waydroid' | tail -40 || true
echo "== container log"; tail -40 /var/lib/waydroid/waydroid.log || true
