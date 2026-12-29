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


def state(name):
    show(); picture(name)
    print(quiet("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'; dumpsys window windows | grep -A14 -E 'Window #.*(android}|Autofill|Application)' | cut -c1-240; dumpsys SurfaceFlinger --list | grep -E 'android#|Autofill|Application|TID'; logcat -d -b events | grep input_focus | tail -8"), flush=True)


def save(name):
    """Name and password, then the prompt that asks whether to save them."""
    print(f"# {name}", flush=True)
    for one in d.windows(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
    time.sleep(1); quiet("am force-stop thor.check; logcat -b all -c")
    quiet("settings put secure autofill_service thor.check/.Fill; settings put global thorscreen Login")
    subprocess.Popen(["thor-android", "open", "thor.check"])
    if not d.wait("its window opens", ours, 20): return
    time.sleep(3)
    d.touch("top", 0.6, 0.62); time.sleep(4)
    state("fill-list")
    d.touch("top", 0.6, 0.17); time.sleep(2); state("fill-list-touched")
    print(quiet("logcat -d -s thorcheck"), flush=True)
    quiet("input keyevent 4"); time.sleep(1)
    d.touch("top", 0.6, 0.08); time.sleep(1)
    quiet("input text someone; sleep 0.5; input keyevent 61; sleep 0.5; input text secret"); time.sleep(1)
    picture("typed")
    d.touch("top", 0.6, 0.62); time.sleep(4)
    state("prompt")


def errors(hide):
    """An app that crashes again and again, and one that hangs. Do other apps still react?"""
    print(f"# errors, hidden {hide}", flush=True)
    quiet(f"settings put global hide_error_dialogs {hide}; settings put global thorscreen Plain; am force-stop thor.check; logcat -b all -c")
    subprocess.Popen(["thor-android", "open", "com.android.settings"]); time.sleep(5)
    for _ in range(3):
        subprocess.Popen(["thor-android", "open", "thor.check"]); d.wait("its window opens", ours, 20); time.sleep(3)
        print(quiet("am crash thor.check"), flush=True); time.sleep(4)
    state(f"crashed-{hide}")
    subprocess.Popen(["thor-android", "open", "thor.check"]); time.sleep(5)
    if ours():
        d.touch("top", 0.6, 0.62); time.sleep(3)
        react(f"after crashes, hidden {hide}")
    print("# it hangs", flush=True)
    quiet("kill -STOP $(pidof thor.check)")
    d.touch("top", 0.6, 0.62); time.sleep(1); d.touch("top", 0.6, 0.62); time.sleep(12)
    state(f"hangs-{hide}")
    subprocess.Popen(["thor-android", "open", "com.android.settings"]); time.sleep(4)
    state(f"another-{hide}")
    quiet("kill -CONT $(pidof thor.check)"); time.sleep(3)
    print(quiet("dumpsys window | grep mCurrentFocus; logcat -d -b events | grep -E 'am_anr|am_crash|am_kill|input_focus' | tail -40"), flush=True)


def main():
    begin()
    if not d.wait("Android is ready", READY.exists, 120):
        android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
    time.sleep(20)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    for name in ("first", "second", "third"):
        save(f"save prompt {name}")
        react(f"after the prompt, {name}"); react(f"after the prompt, {name} again")
        print(quiet("dumpsys window | grep mCurrentFocus; logcat -d -s thorcheck SaveUi | tail -30"), flush=True)
    errors(0)
    errors(1)


main()
