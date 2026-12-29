#!/usr/bin/python3
"""Throwaway: does the action center give way to the letters for text fields in Android?"""
import base64, json, os, pathlib, re, subprocess, sys, time
import desktop as d

READY = pathlib.Path("/run/thor-android/ready")


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        return (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return "TIMED OUT"


def android(cmd):
    return sh(f"sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid --clear-env -- /system/bin/sh -c \"export PATH=/system/bin; {cmd}\"")


def center():
    """Whether the bottom screen shows the action center: its left switch is a large white pill."""
    shot = subprocess.run(["grim", "-s", "0.4", "-t", "ppm", "-o", d.BOTTOM, "-"], capture_output=True, check=True).stdout
    _, size, _, pixels = shot.split(b"\n", 3)
    w, h = map(int, size.split())
    spots = [pixels[3 * (y * w + x)] > 230 for y in range(int(h * .82), int(h * .88)) for x in range(int(w * .2), int(w * .31))]
    return sum(spots) / len(spots) > 0.2


def show(what):
    print(f"-- {what}: center {center()}; {android('dumpsys input_method | grep mInputShown=')}", flush=True)
    for output in (d.TOP, d.BOTTOM):
        shot = subprocess.run(["grim", "-s", "0.4", "-t", "jpeg", "-q", "40", "-o", output, "-"], capture_output=True, check=False)
        print(f"PICTURE {what.replace(' ', '-')}-{output} {base64.b64encode(shot.stdout).decode()}", flush=True)


d.prepare(); d.start()
runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
os.environ["NIRI_SOCKET"] = str(socket)
os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
d.wait("the sidebar is there", lambda: "pond-sidebar" in d.layers(d.TOP))
print(sh("systemctl --user start thor-android; systemctl --user status thor-android | head -20"))
if not d.wait("Android is ready", READY.exists, 240):
    print(sh("waydroid status")); sys.exit(1)
time.sleep(20)
print(sh("thor-android open com.android.settings", 90))
d.wait("the settings have a window", lambda: [w for w in d.windows() if w["app_id"].startswith("waydroid.")], 30)
time.sleep(5)
show("settings")
d.wait("the letters show at first", lambda: not center(), 1)
d.ayn(); show("center")
d.wait("the action center opens", center, 1)
d.touch("top", 0.9, 0.95); time.sleep(3)
d.wait("a tap beside text fields leaves it", center, 1)
android("am start -a android.settings.APP_SEARCH_SETTINGS")
d.wait("a text field that gets the focus brings the letters", lambda: not center(), 15)
time.sleep(3); show("search")
d.ayn(); time.sleep(4); show("center over a field")
d.wait("the action center stays open over a field that was in use", center, 1)
d.touch("top", 0.6, 0.12)
d.wait("a tap on the field brings the letters", lambda: not center(), 5)
show("tapped"); d.touch("bottom", *d.KEYS["e"]); time.sleep(2); show("typed")
print(sh("journalctl -b -u thor-android-windows --no-pager -o cat | tail -20"))
sys.exit(f"{len(d.failures)} checks failed" if d.failures else 0)
