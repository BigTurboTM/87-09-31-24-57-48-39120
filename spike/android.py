#!/usr/bin/python3
"""Throwaway: does the action center give way to the letters for text fields in Android?"""
import base64, json, os, pathlib, re, subprocess, sys, time
import desktop as d

READY = pathlib.Path("/run/thor-android/ready")
EVENTS = pathlib.Path("/tmp/fields")


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        return (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return "TIMED OUT"


def android(cmd):
    return sh(f"sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid --clear-env -- /system/bin/sh -c \"export PATH=/system/bin; {cmd}\"")


def fields():
    """What niri said about text fields and taps since the last time."""
    lines = EVENTS.read_text().splitlines()
    new, fields.seen = lines[fields.seen:], len(lines)
    return new
fields.seen = 0


def layers():
    print(sh("journalctl --user -b --no-pager -o short-precise | grep -a THORDBG | cut -c1-220 | sed 's/^.* THORDBG/THORDBG/' | sort | uniq -c | tail -30"))
    print(android("dumpsys SurfaceFlinger --list | grep -iE 'inputmethod|intelligence|settings'"))
    print(android("dumpsys window InputMethod | grep -E 'Window #|mHasSurface|isOnScreen|isVisible|mViewVisibility|Requested w|Frames'"))
    print(android("uiautomator dump /data/local/tmp/ui; ls -l /data/local/tmp")[-400:])
    print(sh("date +%T.%N"), flush=True)


def typed():
    return re.findall(r'text="([^"]*)" resource-id="[^"]*(?:search_src_text|edit)', android("uiautomator dump /data/local/tmp/ui >/dev/null; cat /data/local/tmp/ui"))


def show(what):
    print(f"-- {what}: niri {fields()}; typed {typed()}; {android('dumpsys input_method | grep -m3 -E mInputShown=\\|mServedView=\\|mCurFocusedWindow=')}", flush=True)
    layers()
    for output in (d.TOP, d.BOTTOM):
        shot = subprocess.run(["grim", "-s", "0.4", "-t", "jpeg", "-q", "40", "-o", output, "-"], capture_output=True, check=False)
        print(f"PICTURE {what.replace(' ', '-')}-{output} {base64.b64encode(shot.stdout).decode()}", flush=True)


d.prepare(); d.start()
runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
os.environ["NIRI_SOCKET"] = str(socket)
os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
d.wait("the sidebar is there", lambda: "pond-sidebar" in d.layers(d.TOP))
subprocess.Popen(f"niri msg -j event-stream | grep --line-buffered -E 'TextField|FocusTapped' >{EVENTS}", shell=True)
print(sh("systemctl --user start thor-android; systemctl --user status thor-android | head -20"))
if not d.wait("Android is ready", READY.exists, 240):
    print(sh("waydroid status")); sys.exit(1)
time.sleep(20)
print(sh("thor-android open com.android.settings", 90))
d.wait("the settings have a window", lambda: [w for w in d.windows() if w["app_id"].startswith("waydroid.")], 30)
time.sleep(5)
E_KEY = d.KEYS["e"]
press = lambda: d.touch("bottom", *E_KEY)
last = lambda: json.loads(sh(f"grep TextField {EVENTS} | tail -1"))["TextFieldChanged"]["in_use"]
show("settings")
d.wait("no field is in use at first", lambda: not last(), 1)
d.ayn(); d.touch("top", 0.9, 0.95); time.sleep(1); show("center, tap beside fields")
android("am start -a android.settings.APP_SEARCH_SETTINGS"); time.sleep(6)
print([w["app_id"] for w in d.windows()])
show("search opened with the center open")
d.wait("a field is in use", last, 3)
press(); time.sleep(1); show("typed one letter")
d.wait("the letters are back by themselves", lambda: "e" in "".join(typed()), 8)
d.ayn(); press(); time.sleep(1); show("center again, letter must not be typed")
before = "".join(typed()).count("e")
d.touch("top", 0.6, 0.12); time.sleep(1); press(); time.sleep(1); show("tapped the field, one more letter")
d.wait("a tap brings them back", lambda: "".join(typed()).count("e") == before + 1, 8)
android("input keyevent 4"); time.sleep(2); show("Back once")
android("input keyevent 4"); time.sleep(3); show("Back twice")
d.wait("no field is in use at the end", lambda: not last(), 5)
sys.exit(f"{len(d.failures)} checks failed" if d.failures else 0)
