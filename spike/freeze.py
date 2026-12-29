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
    time.sleep(1); quiet("am force-stop thor.check; logcat -b main,system,events -c")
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
    time.sleep(1); quiet("am force-stop thor.check; logcat -b main,system,events -c")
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


def log():
    return quiet("logcat -d -s thorcheck | cut -c1-200 | tail -30")


def pin(screen):
    """An app asks for the PIN. Is the prompt there, and does it take the PIN?"""
    print(f"# {screen}", flush=True)
    for one in d.windows(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
    time.sleep(1); quiet("am force-stop thor.check; logcat -b main,system,events -c")
    quiet(f"settings put global thorscreen {screen}")
    subprocess.Popen(["thor-android", "open", "thor.check"])
    if not d.wait("its window opens", ours, 20): return
    time.sleep(3)
    d.touch("top", 0.6, 0.62); time.sleep(5)
    state(f"{screen}-asked")
    # The first digits on the prompt's own field, as a finger and a keyboard do it.
    quiet("input text 9999; input keyevent 66"); time.sleep(3)
    picture(f"{screen}-wrong")
    d.touch("top", 0.5, 0.5); time.sleep(1)
    quiet("input text pass; input keyevent 66"); time.sleep(4)
    state(f"{screen}-right"); print(log(), flush=True)
    print(f"RESULT {screen}: {'UNLOCKED' if 'UNLOCKED' in log() else 'still locked'}, window back: {[w['app_id'] for w in d.windows()]}", flush=True)
    react(f"{screen}, the app after it") if screen == "Confirm" else None


def crashes(what):
    """Did Android itself start over?"""
    print(f"RESULT {what}: Android's processes {quiet('pidof system_server surfaceflinger').split()}", flush=True)
    print(quiet("logcat -d -b crash | cut -c1-200 | tail -60; logcat -b crash -c; for t in /data/tombstones/tombstone_??; do head -60 $t; done; rm -f /data/tombstones/*"), flush=True)


def wayland(what):
    print(f"RESULT {what}: {quiet('cat /data/waydroid_hwc_wayland_error.txt').strip()!r}", flush=True)


def main():
    begin()
    if not d.wait("Android is ready", READY.exists, 120):
        android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash|hwcomposer|linker' | tail -80")
    time.sleep(20)
    print(quiet("ls -l /odm/lib64/hw"), flush=True)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    quiet("cmd lock_settings set-password pass; svc power stayon true")
    pid = quiet("pidof surfaceflinger")
    pin("Pin")
    print("# a password, typed on the bottom screen's keyboard", flush=True)
    quiet("logcat -b main -c"); d.touch("top", 0.6, 0.62); time.sleep(5)
    d.type_fast("pass", 200, 80); picture("typed-on-ours")
    print(quiet("dumpsys window | grep mCurrentFocus; screencap -p /data/shot.png; dumpsys activity service com.android.systemui/.SystemUIService | grep -iA5 'AuthController' | head -20"), flush=True)
    shot = subprocess.run(["sudo", "waydroid", "shell", "--", "cat", "/data/shot.png"], capture_output=True, check=False).stdout
    print("PICTURE screencap", base64.b64encode(shot).decode(), flush=True)
    d.pad(1, 0x130, 1); time.sleep(3)
    if "UNLOCKED" not in log(): print("the pad's Enter didn't arrive"); quiet("input keyevent 66"); time.sleep(3)
    print(f"RESULT typed on ours: {'UNLOCKED' if 'UNLOCKED' in log() else 'still locked'}", flush=True)
    wayland("before")
    for n in range(25):
        quiet("settings put global thorscreen Plain")
        subprocess.Popen(["thor-android", "open", "thor.check"])
        end = time.time() + 15
        while not ours() and time.time() < end: time.sleep(0.2)
        opened = bool(ours()); time.sleep(1.5)
        d.touch("top", 0.6, 0.62); time.sleep(1)
        for one in d.windows(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
        time.sleep(1)
        now = quiet("pidof surfaceflinger")
        if now != pid or not opened:
            wayland(f"round {n}: opened {opened}, {pid.strip()} -> {now.strip()}, time {time.strftime('%T')}"); pid = now; time.sleep(15)
    wayland("after 25 rounds")


main()
