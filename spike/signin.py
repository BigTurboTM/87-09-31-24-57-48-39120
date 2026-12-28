#!/usr/bin/python3
"""Throwaway: does an app crash where it asks for a verification code?"""
import sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
SHELL = "sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid -u 2000 -g 2000 --clear-env -- /system/bin/service call clipboard"


def pids():
    android("sh -c 'for p in system_server com.android.systemui surfaceflinger com.google.android.gms; do echo $p $(pidof $p); done; ps -A -o PID,NAME | grep composer'")


def clipboard():
    for name, code in (("has", 6), ("description", 5), ("get", 4)):
        print(name, end=" ", flush=True); sh(f"{SHELL} {code} s16 com.android.shell i32 -1 i32 0 | head -12")


def look(screen, typed=True):
    subprocess.run(["niri", "msg", "action", "close-window"], check=False); time.sleep(1)
    print(f"# screen {screen}", flush=True)
    android("logcat -b all -c")
    android("am force-stop thor.check"); time.sleep(1)
    android(f"settings put global thorscreen {screen}")
    subprocess.Popen(["thor-android", "open", "thor.check"])
    d.wait("its window opens", lambda: any(w["app_id"] == "waydroid.thor.check" for w in d.windows()), 15)
    show(); time.sleep(4)
    if typed:
        d.touch("top", 0.5, 0.5 if screen == "dialog" else 0.1); time.sleep(1)
        android("input text 482913"); time.sleep(1)
    picture(screen)
    out = android("sh -c 'logcat -d -b crash; logcat -d -s thorcheck AndroidRuntime:E ActivityManager:E clipboard DEBUG'")
    print(f"RESULT {screen}: {'NOT OPENED' if 'thorcheck: opened' not in out else 'CRASHED' if 'FATAL' in out or 'Fatal signal' in out or 'fatal' in out else 'fine'}", flush=True)


def main():
    begin()
    sh("sed 's/{1..60}/1/' /usr/bin/thor-android >/tmp/setup; yes '' | timeout 90 bash /tmp/setup setup 2>&1 | tail -8", 200)
    if not d.wait("Android is ready", READY.exists, 60):
        android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
    time.sleep(20)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    if not any(pathlib.Path(d.HOME / ".local/share/applications").glob("waydroid.thor.check*")): sh("ls ~/.local/share/applications")
    pids()
    sh("printf 482913 | wl-copy")
    print("# from the start", flush=True); clipboard()
    look("clipboard", False)
    clipboard(); sh("wl-paste")
    look("listen", False)
    sh("wl-paste"); clipboard()
    print("# an app clears it", flush=True)
    look("clear", False); clipboard()
    sh("printf 736251 | wl-copy")
    look("clipboard", False); sh("wl-paste")
    print("# an app copies", flush=True)
    look("copy", False); sh("wl-paste"); look("clipboard", False)
    for screen in ("plain", "secret", "phone", "secure", "dialog", "tab"):
        look(screen)
    android("cmd device_config get clipboard auto_clear_enabled")
    android("logcat -d -b all | grep -iE 'wtf|clipboard' | tail -20")
    pids()


main()
