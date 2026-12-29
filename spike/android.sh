systemctl mask --now -q thor-android-setup.service || true
systemctl stop thor-android-setup.service || true
cd /repo/rootfs
install -m 0755 usr/libexec/thor/android-windows /usr/libexec/thor/
install -m 0644 usr/lib/systemd/system/thor-android-windows.service /usr/lib/systemd/system/
cp /repo/desktop/deck/State.qml /usr/share/pond-interface/shell/deck/
grep '^+  ' /repo/desktop/patches/pond-android.patch | cut -c2- >/tmp/keys
sed -i '/^    XF86Launch6 /r /tmp/keys' /usr/share/pond-interface/config/niri/shell/config.kdl
grep XF86 /usr/share/pond-interface/config/niri/shell/config.kdl
{ echo 'die() { echo "DIE $*"; exit 1; }'; sed -n '/^# --- Home and Back in/,/^YAML/p' /repo/build/customize.sh; } >/tmp/part.sh
bash -euo pipefail /tmp/part.sh
systemctl daemon-reload
for n in {0..31}; do [[ -e /dev/loop$n ]] || mknod /dev/loop$n b 7 $n; done
rm -f /etc/resolv.conf || true
printf 'nameserver 168.63.129.16\nnameserver 1.1.1.1\n' >/etc/resolv.conf || true
mount -o remount,rw /sys/fs/cgroup || true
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
ls /var/lib/waydroid; [[ -e /var/lib/waydroid/waydroid_base.prop ]] || echo "no base.prop"
chown armada: /var/home/armada
run systemctl --user start thor-desktop-pad.service; sleep 5
run env PYTHONPATH=/test timeout 1200 /test/android.py || status=$?
journalctl -b -u thor-android-windows -u waydroid-container --no-pager -o cat | tail -40
journalctl -b -u inputplumber --no-pager -o cat | grep -i profile | tail
exit "$status"
