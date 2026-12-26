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
    print("# apps as windows")
    for app in ("org.fdroid.fdroid", "com.android.settings", "com.android.calculator2"):
        sh(f"waydroid app launch {app}", 60)
        time.sleep(15)
        picture(f"app-{app}")
    sh("niri msg action toggle-overview"); picture("overview"); sh("niri msg action toggle-overview")
    print("# in the app grid")
    d.touch("bottom", 0.806, 0.068); picture("grid"); d.touch("bottom", 0.806, 0.068)
    print("# resizing and closing")
    w = d.windows()[0]["id"]
    sh(f"niri msg action focus-window --id {w}"); sh("niri msg action set-column-width 50%"); time.sleep(4); picture("half")
    for one in d.windows():
        sh(f"niri msg action close-window --id {one['id']}"); time.sleep(5); show()
    picture("closed")
    print("# notifications with no app open")
    android("cmd notification post -S bigtext -t 'Message from Android' spike 'No Android app is open right now'")
    time.sleep(1); picture("notification")
    android("ps -A -o NAME | grep -E 'fdroid|calc|settings'")
    cpu(60, "awake, no app open")
    sh("free -m")
    print("# does it freeze by itself?")
    android("settings get system screen_off_timeout")
    end = time.time() + 180
    while time.time() < end and "FROZEN" not in status(): time.sleep(5)
    sh("waydroid status")
    if "FROZEN" not in status(): sh("sudo waydroid container freeze")
    cpu(30, "frozen")
    began = time.time(); sh("sudo waydroid container unfreeze"); android("getprop sys.boot_completed"); print(f"      thawed after {time.time() - began:.2f} s")
    began = time.time(); android("cmd notification post -t 'After thawing' spike2 'It came through'"); picture("thawed-notification")
    began = time.time(); sh("waydroid app launch com.android.calculator2")
    d.wait("a warm app opens", lambda: d.windows(), 30); print(f"      after {time.time() - began:.1f} s")
    sh("tail -40 /results/waydroid-session.log")


main()
