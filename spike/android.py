#!/usr/bin/python3
"""Throwaway: Android apps on the Pond desktop."""
import base64, os, pathlib, subprocess, sys, time
sys.path.insert(0, "/test")
import desktop as d


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        out = (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        out = "TIMED OUT"
    print(f"$ {cmd}\n{out[-3000:]}", flush=True)
    return out


def android(cmd, seconds=60):
    return sh(f"sudo waydroid shell -- {cmd}", seconds)


def picture(name):
    time.sleep(2)
    for screen, output in (("top", d.TOP), ("bottom", d.BOTTOM)):
        shot = subprocess.run(["grim", "-c", "-t", "jpeg", "-q", "70", "-o", output, "-"], capture_output=True, check=False)
        print(f"PICTURE {name}-{screen} {base64.b64encode(shot.stdout).decode()}", flush=True)
    show()


def show():
    for w in d.windows():
        print("      window:", w["app_id"], "|", w["title"], "|", w["layout"]["window_size"], "focused" if w["is_focused"] else "", flush=True)


def status():
    out = subprocess.run(["waydroid", "status"], capture_output=True, text=True, check=False).stdout
    return out


def cpu(seconds, what):
    """CPU time of everything in Android's container."""
    script = "for p in $(sudo cat $(sudo find /sys/fs/cgroup -path '*waydroid*' -name cgroup.procs) 2>/dev/null | sort -u); do sudo cat /proc/$p/stat 2>/dev/null; done"
    def total():
        out = subprocess.run(script, shell=True, capture_output=True, text=True, check=False).stdout
        t = {}
        for line in out.splitlines():
            name = line[line.find("("):line.rfind(")") + 1]
            f = line[line.rfind(")") + 2:].split()
            t[line.split()[0] + name] = int(f[11]) + int(f[12])
        return t
    a = total(); start = time.time(); time.sleep(seconds); took = time.time() - start; b = total()
    used = sorted(((b[k] - a.get(k, 0), k) for k in b), reverse=True)
    print(f"CPU {what}: {sum(u for u, _ in used) / took:.2f}% of one core over {took:.0f} s, {len(b)} processes; most: {used[:8]}", flush=True)


def main():
    d.prepare()
    d.start()
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
    os.environ["NIRI_SOCKET"] = str(socket)
    os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
    d.wait("the sidebar is on the top screen", lambda: "pond-sidebar" in d.layers(d.TOP))
    time.sleep(4)
    free = sh("free -m")
    log = open("/results/waydroid-session.log", "w")
    began = time.time()
    subprocess.Popen(["waydroid", "session", "start"], stdout=log, stderr=log)
    ready = d.wait("Android starts", lambda: "RUNNING" in status() and subprocess.run(
        "sudo waydroid shell -- getprop sys.boot_completed", shell=True, capture_output=True, text=True, timeout=20).stdout.strip() == "1", 300)
    print(f"      after {time.time() - began:.0f} s")
    sh("waydroid status"); sh("tail -20 /results/waydroid-session.log")
    if not ready:
        android("logcat -d -t 80"); return
    time.sleep(30)
    sh("free -m")
    android("getprop persist.waydroid.multi_windows")
    show()
    sh("waydroid app install /var/home/armada/fdroid.apk", 120)
    time.sleep(15)
    sh("ls ~/.local/share/applications; cat ~/.local/share/applications/*fdroid*")
    print("# sizes")
    android("wm size"); android("wm density"); android("getprop | grep -i waydroid")
    watch = open("/results/notify", "w")
    subprocess.Popen(["dbus-monitor", "--session", "interface='org.freedesktop.Notifications'"], stdout=watch)
    def notified(what):
        text = pathlib.Path("/results/notify").read_text()
        hits = [l.strip() for l in text.splitlines() if l.strip().startswith("string") or "member=" in l]
        print(f"NOTIFY after {what}: {hits[-60:]}", flush=True)
        open("/results/notify", "a").close()
    print("# whole-screen apps")
    comps = {"settings": "com.android.settings/.Settings", "calc": "com.android.calculator2/.Calculator", "fdroid": "org.fdroid.fdroid/.views.main.MainActivity"}
    for name, comp in comps.items():
        android(f"am start --windowingMode 1 -n {comp}"); time.sleep(12); picture(f"full-{name}")
    android("am stack list")
    first = d.windows()[0]["id"]
    sh(f"niri msg action focus-window --id {first}"); time.sleep(4); picture("full-back")
    for app in ("com.android.settings", "com.android.calculator2", "org.fdroid.fdroid"): android(f"am force-stop {app}")
    time.sleep(4); show()
    print("# free windows, resized")
    sh("waydroid app launch com.android.calculator2"); time.sleep(8)
    sh("waydroid app launch com.android.settings"); time.sleep(8)
    out = android("am stack list")
    import re
    tasks = re.findall(r"taskId=(\d+): (\S+)", out)
    print("      tasks:", tasks)
    for t, n in tasks:
        if "calculator" in n or "settings" in n:
            android(f"am task resize {t} 0 0 1500 1080"); time.sleep(4)
    picture("resized")
    first = next(w["id"] for w in d.windows() if "calc" in w["app_id"])
    sh(f"niri msg action focus-window --id {first}"); time.sleep(3); picture("resized-calc")
    print("# touch and our keyboard")
    for x in (0.35, 0.45, 0.55): d.touch("top", x, 0.6)
    picture("calc-touched")
    sh("waydroid app launch com.android.settings"); time.sleep(5)
    d.touch("top", 0.45, 0.35); time.sleep(5)
    for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
    time.sleep(3); picture("typed")
    print("# app list, after the shell restarts")
    sh("pkill -x 'qs|quickshell'"); time.sleep(12)
    d.touch("bottom", 0.806, 0.068); picture("grid"); d.touch("bottom", 0.806, 0.068)
    print("# a real notification with no app open")
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(3); show()
    android("pm grant com.android.deskclock android.permission.POST_NOTIFICATIONS")
    android("am start -a android.intent.action.SET_TIMER --ei android.intent.extra.alarm.LENGTH 25 --es android.intent.extra.alarm.MESSAGE Tea --ez android.intent.extra.alarm.SKIP_UI true")
    time.sleep(6)
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    show(); time.sleep(17)
    for n in range(4): time.sleep(1); picture(f"timer{n}")
    notified("a timer")
    android("cmd notification post -t Hello spike Text"); time.sleep(3); notified("shell post")
    android("dumpsys notification --noredact | grep -E 'NotificationRecord|importance=|Listener' | head -40")
    android("logcat -d -t 400 | grep -iE 'notif|waydroid' | tail -40")
    print("# frozen, with a timer that ends while frozen")
    android("am force-stop com.android.deskclock")
    android("am start -a android.intent.action.SET_TIMER --ei android.intent.extra.alarm.LENGTH 20 --es android.intent.extra.alarm.MESSAGE Frozen --ez android.intent.extra.alarm.SKIP_UI true")
    time.sleep(5)
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    sh("sudo waydroid container freeze"); time.sleep(30); show(); notified("freezing")
    sh("sudo waydroid container unfreeze"); time.sleep(5); picture("thawed"); notified("thawing")
    sh("tail -40 /results/waydroid-session.log")


main()
