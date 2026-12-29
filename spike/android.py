#!/usr/bin/python3
"""Throwaway: the Thor's Back button in a real Android."""
import os, pathlib, subprocess, sys, time
import desktop as d

READY = pathlib.Path("/run/thor-android/ready")
button = 1
BACK, HOME, A, B = 0x116, 0x13C, 0x130, 0x131


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        return (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return "TIMED OUT"


def android(cmd):
    return sh(f"sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid --clear-env -- /system/bin/sh -c \"export PATH=/system/bin; {cmd}\"")


def resumed():
    return android("dumpsys activity activities | grep -m1 topResumedActivity")


def keys(what):
    print(f"-- {what}:", android("dumpsys input | sed -n '/RecentQueue/,/PendingEvent/p' | grep Key | tail -4 | cut -c1-230"), flush=True)


window = lambda: next((w for w in d.windows() if w["app_id"] == "waydroid.com.android.settings" and w["is_focused"]), None)
is_open = lambda: d.niri("overview-state")["is_open"]
sub = lambda: "SubSettings" in resumed()
main_page = lambda: "com.android.settings/" in resumed() and not sub()


def page():
    android("am start -n com.android.settings/.Settings\\\\\\$WifiSettingsActivity; am start -a android.settings.SETTINGS")
    time.sleep(2)
    for y in (0.5, 0.6, 0.7, 0.4):
        d.touch("top", 0.35, y); time.sleep(3)
        if sub(): break
    return d.wait("a page in Android's settings is open", sub, 3)


d.prepare(); d.start()
runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
os.environ["NIRI_SOCKET"] = str(socket)
os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
d.wait("the sidebar is there", lambda: "pond-sidebar" in d.layers(d.TOP))
time.sleep(5)
# niri may have looked before the container had the file of this new keyboard.
print(sh("for d in /sys/class/input/event*; do grep -q '^InputPlumber Keyboard' $d/device/name && ls -l /dev/input/${d##*/} && echo add | sudo tee $d/uevent; done"))
time.sleep(2)
shots = lambda: list((d.HOME / "Pictures/Screenshots").glob("*.png"))
d.combo(BACK, 0x137); d.wait("niri has InputPlumber's keyboard", shots, 10); time.sleep(9)
print(sh("systemctl --user start thor-android; systemctl --user status thor-android | head -20"))
if not d.wait("Android is ready", READY.exists, 240):
    print(android("getprop | grep -E 'boot|init.svc' | head -60")); print(sh("waydroid status")); sys.exit(1)
time.sleep(20)
print(sh("thor-android open com.android.settings", 90))
d.wait("the settings have a window", window, 30)
time.sleep(5); d.picture("a-settings")
print(resumed())

page(); d.picture("a-page"); print(resumed())
d.pad(button, BACK, 1); keys("Back in a window")
d.wait("Back leaves it, in a window", main_page, 5); print(resumed())

print(sh(f"niri msg action fullscreen-window --id {window()['id']}")); time.sleep(3)
d.wait("Android may have the controller", lambda: not pathlib.Path("/run/thor-android/no-gamepad").exists(), 5)
page(); d.picture("a-full")
d.pad(button, BACK, 1); time.sleep(1); keys("Back in full screen")
d.wait("Back leaves it, in full screen", main_page, 5); print(resumed())
d.pad(button, HOME, 1)
d.wait("Home opens the overview", is_open, 5); d.picture("a-overview")
d.wait("and takes the controller from Android", pathlib.Path("/run/thor-android/no-gamepad").exists, 5)
d.pad(button, BACK, 1)
d.wait("Back closes it", lambda: not is_open(), 5)
d.wait("Android has the controller again", lambda: not pathlib.Path("/run/thor-android/no-gamepad").exists(), 5)
d.pad(button, HOME, 1); d.wait("Home opens it again", is_open, 5)
d.pad(button, B, 1); d.wait("B closes it", lambda: not is_open(), 5)
print(sh(f"niri msg action fullscreen-window --id {window()['id']}")); time.sleep(2)
d.wait("in a window, the desktop has the controller", pathlib.Path("/run/thor-android/no-gamepad").exists, 5)
d.pad(button, HOME, 1); d.wait("Home still opens the overview", is_open, 5)
d.pad(button, HOME, 1); d.wait("and closes it", lambda: not is_open(), 5)
# A text field, where Escape may be lost.
search = lambda: "SearchActivity" in resumed()
def about(what):
    print("--", what, [(w["app_id"], w["is_focused"]) for w in d.windows()], resumed()[:120], flush=True)
    print(android("dumpsys input_method | grep -E 'mInputShown|mImeWindowVis|mBackDisposition|mWindowVisible|mDecorViewVisible' | head; dumpsys window | grep -E 'mCurrentFocus|mTopFocused'"), flush=True)
for name, code in (("Back", BACK), ("Escape", B)):
    android("am start -a android.settings.APP_SEARCH_SETTINGS"); time.sleep(4); d.picture("a-search"); about(f"search, for {name}")
    for n in range(2):
        d.pad(button, code, 1); time.sleep(2); about(f"{name} {n + 1}")
        if not search(): break
    print("-- the same with Android's own Back"); android("logcat -c; input keyevent 4"); time.sleep(2); about("keyevent")
    print(android("logcat -d -b all | grep -iE 'back|SearchActivity|finish|wm_' | tail -15"), flush=True)
    d.shell("deck", "close"); sh("niri msg action close-window"); time.sleep(3)
print(sh("systemctl --user stop thor-android; sleep 3; journalctl -b --no-pager -o cat | grep -i 'profile' | tail -5"))
sys.exit(f"{len(d.failures)} checks failed" if d.failures else 0)
