#!/usr/bin/python3
"""Throwaway: does an app's window freeze where it asks for a verification code?"""
import sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
SCREENS = "Code Portrait Fixed Single Full Clear Dialog Ime Web Surface Chooser".split()


def quiet(cmd):
    return subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", cmd], capture_output=True, text=True, check=False, timeout=60).stdout


def ours():
    return [w for w in d.windows() if w["app_id"] == "waydroid.thor.check"]


def shot():
    return subprocess.run(["grim", "-s", "0.5", "-t", "ppm", "-o", d.TOP, "-"], capture_output=True, check=False).stdout


def changed(a, b):
    # Parts of a tapped window's middle, away from our panels.
    return len(a) != len(b) or sum(x != y for x, y in zip(a[::97], b[::97])) > 300


def react(what):
    """Tap the window. Does the app get it, and does its picture change?"""
    before, count = shot(), quiet("logcat -d -s thorcheck").count(" tap ")
    d.touch("top", 0.6, 0.62); time.sleep(1.5)
    after, now = shot(), quiet("logcat -d -s thorcheck").count(" tap ")
    got, drew = now > count, changed(before, after)
    print(f"RESULT {what}: tap {'arrives' if got else 'LOST'}, picture {'changes' if drew else 'FROZEN'}", flush=True)
    if not (got and drew):
        picture(what.replace(" ", "-"))
        print(quiet("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp|mObscuring'; cmd activity stack list | grep -E 'taskId|bounds'; dumpsys SurfaceFlinger --list | grep -vE 'Background|Leaf|Splash' | tail -40; dumpsys input | grep -A3 -E 'FocusedWindows|FocusedApplications'"), flush=True)
    return got and drew


def flow(screen):
    print(f"# {screen}", flush=True)
    for one in d.windows(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
    time.sleep(1); quiet("am force-stop thor.check; logcat -b all -c")
    quiet(f"settings put global thorscreen {screen}")
    subprocess.Popen(["thor-android", "open", "thor.check"])
    if not d.wait("its window opens", ours, 20): return
    time.sleep(3)
    d.touch("top", 0.6, 0.62); time.sleep(4)
    show(); picture(screen)
    react(f"{screen} at first")
    print(quiet("input text 4; sleep 0.3; input text 8; sleep 0.3; input text 2; sleep 0.3; logcat -d -s thorcheck | grep -c typed"), flush=True)
    react(f"{screen} after typing")
    mine = [w["id"] for w in ours()]
    # Off to the mail, on the desktop, and back.
    subprocess.Popen(["kitty"]); d.wait("the terminal opens", lambda: any(w["app_id"] == "kitty" for w in d.windows()), 10); time.sleep(3)
    sh("printf 482913 | wl-copy")
    if mine: subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(mine[-1])], check=False)
    time.sleep(3); react(f"{screen} after the desktop")
    subprocess.Popen(["thor-android", "open", "com.android.settings"]); time.sleep(6)
    if mine: subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(mine[-1])], check=False)
    time.sleep(3); react(f"{screen} after another app"); show()
    print(quiet("logcat -d -s thorcheck AndroidRuntime:E ActivityManager:E | cut -c1-300 | tail -40; logcat -d -b events | grep -E 'am_anr|am_crash'"), flush=True)


def main():
    begin()
    if not d.wait("Android is ready", READY.exists, 120):
        android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
    time.sleep(20)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    for screen in SCREENS:
        try: flow(screen)
        except Exception as error: print("ERROR", screen, repr(error), flush=True)


main()
