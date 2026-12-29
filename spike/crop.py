#!/usr/bin/python3
"""Throwaway: does an Android app fill its window?"""
import re, sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
NIRI = pathlib.Path("/results/niri.log")
KIND = os.environ.get("KIND", "events")


def quiet(cmd):
    return subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", cmd], capture_output=True, text=True, check=False, timeout=60).stdout.strip()


def ours():
    return [w for w in d.windows() if w["app_id"] == "waydroid.thor.check"]


def said(start, what, last=6):
    with open(NIRI, "rb") as f:
        f.seek(start); lines = f.read().decode(errors="replace").splitlines()
    for l in [l for l in lines if re.search(what, l)][-last:]: print("  NIRI", l[:220], flush=True)


def look(name, fresh=True):
    mark = NIRI.stat().st_size
    if fresh:
        for one in ours(): subprocess.run(["niri", "msg", "action", "close-window", "--id", str(one["id"])], check=False)
        time.sleep(1); quiet("am force-stop thor.check")
        subprocess.Popen(["thor-android", "open", "thor.check"])
        d.wait(f"{name}: its window opens", ours, 30); time.sleep(5)
    picture(name)
    size = ours()[0]["layout"]["window_size"] if ours() else [0, 0]
    task = quiet("cmd activity stack list | grep thor.check | grep -oE 'bounds=[^ ]*' | head -1")
    print(f"RESULT {name}: window {size}, task {task}, property {quiet('getprop waydroid.display_scale')}, "
          f"screen {quiet('wm size; wm density').split()}, persist {quiet('getprop persist.waydroid.width; getprop persist.waydroid.height').split()}, "
          f"display {quiet('getprop waydroid.display_width; getprop waydroid.display_height').split()}", flush=True)
    said(mark, "wp_viewport.*set_destination|preferred_scale|wl_output.*scale")
    # The button fills the app. A tap close to the lower right corner has to reach it.
    quiet("logcat -c")


def restart():
    sh("systemctl --user stop thor-android; sleep 5; systemctl --user start thor-android", 120); d.wait("Android is ready", READY.exists, 180); time.sleep(8)


def main():
    begin()
    if KIND == "setup":
        d.wait("Android is ready", READY.exists, 180) or print("not ready before the setup", flush=True)
        d.first_setup()
    d.wait("Android is ready", READY.exists, 180)
    said(0, "preferred_scale|wl_output.*\\.scale", 40)
    time.sleep(15)
    sh("waydroid app install /way/check.apk"); time.sleep(5)
    quiet("svc power stayon true; settings put global thorscreen Plain")
    look("1-first")
    if KIND == "setup":
        restart(); look("2-second-start"); return
    sh(f"thor-screen bottom off; sleep 2; thor-screen bottom on; sleep 2"); look("2-screen-off-on", False); look("2b-new-window")
    mark = NIRI.stat().st_size
    sh(f"niri msg output {d.BOTTOM} off; sleep 2; niri msg output {d.BOTTOM} on; sleep 3"); said(mark, "wl_output.*scale|global")
    look("3-output-again", False); look("3b-new-window")
    restart(); look("4-restarted")
    sh(f"niri msg output {d.TOP} scale 2; sleep 3"); look("5-scale-2", False); look("5b-new-window")
    sh(f"niri msg output {d.TOP} scale 2.25; sleep 3"); look("6-scale-back", False); look("6b-new-window")
    restart(); look("7-restarted")
    quiet("settings put global thorscreen Confirm"); d.touch("top", 0.6, 0.62); time.sleep(6); picture("8-prompt")
    print("RESULT prompt:", [w["app_id"] for w in d.windows()], flush=True)
    quiet("input text 1205; input keyevent 66"); time.sleep(4); print("RESULT", quiet("logcat -d -s thorcheck | tail -5"), flush=True)
    print("RESULT Android's processes", quiet("pidof surfaceflinger; cat /data/waydroid_hwc_wayland_error.txt"), flush=True)


main()
