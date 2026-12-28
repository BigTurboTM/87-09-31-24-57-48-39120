#!/usr/bin/python3
"""Throwaway: do Android apps open after a restart?"""
import sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
window = lambda pkg: next((w for w in d.windows() if w["app_id"] == f"waydroid.{pkg}"), None)
APPS = "com.android.calculator2", "com.android.settings", "org.lineageos.etar"
results = []


def state():
    sh("thor-android; waydroid status; ls /run/thor-android; systemctl is-active thor-android-windows waydroid-container")
    android("getprop | grep -E 'waydroid|boot_completed|bootanim|zygote|surfaceflinger|composer' | grep -v product")
    tasks()


def logs():
    android("logcat -d -b all -t 6000 | grep -iE 'FATAL|died|crash|hwcomposer|wayland-hwc|HWC|hotplug|SurfaceFlinger|ActivityTaskManager|DisplayManager|WaydroidPlat' | tail -90", 90)
    sh("cat ~/.local/share/waydroid/data/waydroid_hwc_wayland_error.txt")


def try_apps(label):
    good = 0
    for app in APPS:
        began = time.time()
        sh(f"timeout 60 thor-android open {app}", 70)
        launched = time.time()
        while time.time() < launched + 15 and not window(app):
            time.sleep(0.1)
        opened = time.time() - began
        if not window(app):
            results.append(f"{label}: {app} NEVER OPENED"); print(results[-1], flush=True); continue
        time.sleep(6)
        stays = bool(window(app)); good += stays
        results.append(f"{label}: {app} opened after {opened:.1f} s, still there: {stays}"); print(results[-1], flush=True)
    show(); state()
    if good < len(APPS):
        logs(); picture(label.replace(" ", "-"))
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(2)


def restart(label, wait=True):
    print(f"\n#### {label}", flush=True)
    sh("systemctl --user restart thor-android", 60)
    began = time.time()
    if wait:
        if not d.wait("Android is ready", READY.exists, 150):
            state(); logs(); results.append(f"{label}: never ready"); return
        print(f"      after {time.time() - began:.0f} s")
    try_apps(label)


def scale(x):
    sh(f"niri msg output {d.TOP} scale {x}"); time.sleep(2)
    sh("niri msg -j outputs | jq -c '.[]|[.name,.logical]'")


def main():
    begin()
    sh("sed 's/{1..60}/1/' /usr/bin/thor-android >/tmp/setup; yes '' | timeout 200 bash /tmp/setup setup 2>&1 | tail -30", 220)
    d.wait("Android is ready", READY.exists, 90)
    if not READY.exists():
        state(); logs(); return
    try_apps("after setup")
    restart("opened at once", wait=False)
    breaks = {
        "surfaceflinger dies": "waydroid shell -- sh -c 'kill -9 $(pidof surfaceflinger)'",
        "hwcomposer dies": "waydroid shell -- sh -c 'kill -9 $(pidof android.hardware.graphics.composer@2.1-service)'",
        "system_server dies": "waydroid shell -- sh -c 'kill -9 $(pidof system_server)'",
        "Android restarts itself": "waydroid shell -- svc power reboot",
        "init restarts": "waydroid shell -- setprop sys.powerctl reboot",
        "Android turns off": "waydroid shell -- svc power shutdown",
        "its container dies": "lxc-stop -P /var/lib/waydroid/lxc -n waydroid -k",
        "Waydroid's service dies": "systemctl kill -s KILL waydroid-container",
    }
    for name, how in breaks.items():
        print(f"\n#### {name}", flush=True)
        sh(f"sudo {how}"); time.sleep(3)
        sh("thor-android; waydroid status | head -3; ls /run/thor-android")
        time.sleep(45)
        sh("systemctl --user is-active thor-android")
        try_apps(name)
        sh("thor-android; waydroid status | head -3; systemctl --user is-active thor-android")
        restart(f"restart after: {name}")
    print("\n#### the desktop ends and starts at once", flush=True)
    sh("niri msg action quit --skip-confirmation"); time.sleep(1)
    os.environ.pop("NIRI_SOCKET"); os.environ.pop("WAYLAND_DISPLAY")
    old = set(pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).glob("niri.*.sock"))
    d.start()
    socket = d.wait("niri starts", lambda: next(iter(set(pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).glob("niri.*.sock")) - old), None))
    os.environ["NIRI_SOCKET"] = str(socket); os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
    d.wait("Android is ready", READY.exists, 150)
    try_apps("new desktop")
    print("\nRESULTS\n" + "\n".join(results))


main()
