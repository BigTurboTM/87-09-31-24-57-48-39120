#!/usr/bin/python3
"""Throwaway: our look on Android's own prompts."""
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



KIND = os.environ["KIND"]
LOOK = "/usr/share/thor/thor-look-"


def log():
    return quiet("logcat -d -s thorcheck | cut -c1-200 | tail -8")


def quick(name, count=5):
    """What it looks like on its way."""
    shots = [subprocess.run(["grim", "-s", "0.35", "-t", "jpeg", "-q", "70", "-o", d.TOP, "-"], capture_output=True, check=False).stdout for _ in range(count)]
    for n, shot in enumerate(shots):
        print(f"PICTURE {name}-{n} {base64.b64encode(shot).decode()}", flush=True)


def start(screen):
    print(f"# {screen}", flush=True)
    for one in d.windows(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
    time.sleep(1); quiet("am force-stop thor.check; logcat -b main,system,events -c")
    quiet(f"settings put secure autofill_service thor.check/.Fill; settings put global thorscreen {screen}")
    subprocess.Popen(["thor-android", "open", "thor.check"])
    d.wait("its window opens", ours, 30); time.sleep(3)
    return NIRI.stat().st_size


NIRI = pathlib.Path("/results/niri.log")


def said(mark, what, most=30):
    with NIRI.open("rb") as f:
        f.seek(mark); lines = f.read().decode(errors="replace").splitlines()
    lines = [l[:220] for l in lines if __import__("re").search(what, l)]
    lines = [l for l in lines if not __import__("re").search("699, 471|1571.0000", l)]
    print("\n".join(lines[:most] + ["..."] + lines[-most:]), flush=True)


def prompts():
    return [w for w in d.windows() if w["app_id"] == "waydroid.prompt"]


def save(name, answer):
    start("Login")
    d.touch("top", 0.6, 0.62); time.sleep(4)
    quiet("input keyevent 4"); time.sleep(1)
    d.touch("top", 0.6, 0.08); time.sleep(1)
    quiet("input text someone; sleep 0.5; input keyevent 61; sleep 0.5; input text secret"); time.sleep(1)
    mark = NIRI.stat().st_size
    d.touch("top", 0.6, 0.62)
    quick(f"{name}-in", 7); time.sleep(3); picture(name)
    print(quiet("dumpsys window windows | grep -A12 -E 'Window #.*android}' | cut -c1-240; dumpsys window windows | grep -iE 'frames?:|Window #' | cut -c1-200; dumpsys SurfaceFlinger --list | grep '^#'"), flush=True)
    said(mark, "wl_subsurface.*set_position|wp_viewport.*set_(source|destination)|set_app_id|set_window_geometry|create_buffer|create_immed|wl_surface.*attach")
    d.touch("top", *answer); quick(f"{name}-out", 4); time.sleep(1.5)
    print(f"RESULT {name}: prompts left {len(prompts())}, {log()}", flush=True)


def pin(screen):
    mark = start(screen)
    d.touch("top", 0.6, 0.62)
    quick(f"{screen}-in", 6); time.sleep(3); picture(screen)
    said(mark, "wl_subsurface.*set_position|wp_viewport.*set_(source|destination)|set_app_id|set_window_geometry", 20)
    print(quiet("dumpsys window windows | grep -A12 -E 'BiometricPrompt' | cut -c1-240"), flush=True)
    quiet("input text 99"); time.sleep(1); picture(f"{screen}-typed")
    quiet("input text 99; input keyevent 66"); time.sleep(1); picture(f"{screen}-wrong")
    time.sleep(3); quiet("input text 1205; input keyevent 66"); quick(f"{screen}-out", 5); time.sleep(2)
    print(f"RESULT {screen}: {'UNLOCKED' if 'UNLOCKED' in log() else 'still locked'}, prompts left {len(prompts())}", flush=True)


def looks(what):
    print(f"# {what}", flush=True)
    print(quiet("cmd overlay list | grep -iE 'thor|^android$|^com.android.systemui$'; ls -l /product/overlay/thor* /data/resource-cache; "
                "logcat -d | grep -iE 'thor.look|idmap|overlay' | grep -vE 'IconPack|IconShape|Navigation|Cutout|Font' | cut -c1-240 | tail -30; "
                "cmd overlay lookup android android:style/Theme.DeviceDefault.Light.Autofill.Save 2>&1 | head -3; "
                "cmd overlay lookup com.android.systemui com.android.systemui:dimen/biometric_dialog_animation_translation_offset"), flush=True)


def restart():
    sh("systemctl --user stop thor-android; sleep 5; systemctl --user start thor-android", 120); d.wait("Android is ready", READY.exists, 240); time.sleep(15)


def main():
    begin()
    if KIND == "upgrade":
        # An Android that ran without the look before, as shan's did.
        sh("sudo mkdir /tmp/away; sudo mv " + LOOK + "* /tmp/away; sudo rm -f /var/lib/waydroid/overlay/system/product/overlay/thor*; ls /var/lib/waydroid/overlay/system/product/overlay")
        restart()
    d.wait("Android is ready", READY.exists, 240)
    time.sleep(20)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    quiet("svc power stayon true")
    if KIND == "upgrade":
        looks("without"); save("old", (0.1, 0.94)); sh("sudo mv /tmp/away/* /usr/share/thor/"); restart()
    looks("with")
    save("save", (0.92, 0.92)); save("decline", (0.09, 0.92))
    pin("Pin"); pin("Confirm")
    print(quiet("logcat -d -b crash | cut -c1-200 | tail -60"), flush=True)
    print("RESULT Android's processes", quiet("pidof system_server surfaceflinger com.android.systemui; cat /data/waydroid_hwc_wayland_error.txt"), flush=True)


main()
