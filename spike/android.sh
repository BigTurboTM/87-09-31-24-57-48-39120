systemctl mask --now -q thor-android-setup.service || true
systemctl stop thor-android-setup.service || true
cp /built/usr/bin/niri /usr/bin/niri
cp -r /built/usr/lib64/qt6/qml/Thor/Input/. /usr/lib64/qt6/qml/Thor/Input/
cp /repo/rootfs/usr/libexec/thor/android-windows /usr/libexec/thor/
cp /repo/desktop/deck/*.qml /usr/share/pond-interface/shell/deck/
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
run env PYTHONPATH=/test timeout 1200 /test/android.py || status=$?
journalctl -b -u thor-android-windows -u waydroid-container --no-pager -o cat | tail -40
journalctl -b -u inputplumber --no-pager -o cat | grep -i profile | tail
set +e
sha256sum /usr/bin/niri /built/usr/bin/niri
{ cat /results/*.log; journalctl -b --no-pager -o cat; journalctl --user-unit niri --no-pager -o cat; runuser -u armada -- journalctl --user -b --no-pager -o cat; } 2>/dev/null | grep -a THORDBG | cut -c1-200 | uniq -c | head -300
exit "${status:-0}"
