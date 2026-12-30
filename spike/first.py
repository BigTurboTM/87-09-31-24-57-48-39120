#!/usr/bin/python3
"""Throwaway: time every step of Android's first start."""
import pathlib, subprocess, threading, time
import common as c

APPS = pathlib.Path.home() / ".local/share/applications"
c.begin()
START = time.time()
def say(what): print(f"T {time.time() - START:6.1f} {what}", flush=True)
seen = {}
def watch():
    count = -1
    while True:
        for path in ("/var/lib/waydroid/images/system.img", "/var/lib/waydroid/images/vendor.img",
                     "/var/lib/waydroid/waydroid_base.prop", "/run/thor-android", "/run/thor-android/ready", "/run/thor-android/id"):
            if path not in seen and subprocess.run(["sudo", "test", "-e", path]).returncode == 0:
                seen[path] = 1; say(path)
        new = len(list(APPS.glob("waydroid.*.desktop")))
        if new != count: count = new; say(f"{new} app entries")
        time.sleep(0.5)
threading.Thread(target=watch, daemon=True).start()
# In the background, as on the Thor: nothing else to do, so its low priority doesn't matter.
c.sh("sudo systemd-run --wait --collect -p Nice=19 -p IOSchedulingClass=idle /usr/libexec/thor/android-setup now", 1500)
say("android-setup done")
c.sh("sudo grep -hE 'Download|Validat|Extract|ERROR' /var/lib/waydroid/waydroid.log")
c.sh("systemctl --user start thor-android-news.service")
end = time.time() + 240
while time.time() < end and "/run/thor-android/ready" not in seen: time.sleep(0.5)
time.sleep(15)
c.android("logcat -b events -d -v time | grep -E 'boot_progress|wm_boot'")
c.sh("grep bootanim /var/lib/waydroid/waydroid_base.prop")
say("opens an app"); c.sh("thor-android open com.android.calculator2", 60); say("it opened"); c.show()
c.sh("systemctl --user restart thor-android.service"); t = time.time(); time.sleep(3)
while time.time() < t + 120 and subprocess.run("test -e /run/thor-android/ready", shell=True).returncode: time.sleep(0.5)
print(f"T second start took {time.time() - t:.1f}", flush=True)
