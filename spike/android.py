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
    android("wm size"); android("wm density"); android("getprop waydroid.open_windows")
    watch = open("/results/notify", "w")
    subprocess.Popen(["dbus-monitor", "--session", "interface='org.freedesktop.Notifications'"], stdout=watch)
    def notified(what):
        text = pathlib.Path("/results/notify").read_text()
        hits = [l.strip() for l in text.splitlines() if l.strip().startswith("string") or "member=" in l]
        print(f"NOTIFY after {what}: {hits[-60:]}", flush=True)
        open("/results/notify", "a").close()
    print("# our keyboard")
    sh("waydroid app launch com.android.settings"); time.sleep(12); picture("search-before")
    # The search field of a phone-shaped window.
    d.touch("top", 0.55, 0.35); time.sleep(8); picture("search-open")
    for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
    time.sleep(5); picture("typed")
    print("# notifications with no app open")
    for _ in range(4):
        for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
        time.sleep(3)
    show()
    def post(name, text):
        sh(f"sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid --clear-env -u 2000 -g 2000 -- /system/bin/cmd notification post -t 'Message {name}' {name} '{text}'")
    def island():
        end = time.time() + 5
        while time.time() < end:
            if "pond-island" in d.layers(d.TOP): return True
            time.sleep(0.1)
        return False
    for name, text in (("first", "No Android app is open"), ("second", "Again")):
        post(name, text)
        print("      island:", island(), flush=True); picture(f"note-{name}"); time.sleep(8)
    print("# posted right after thawing")
    sh("sudo waydroid container freeze"); time.sleep(20)
    sh("sudo waydroid container unfreeze")
    post("thawed", "After a freeze")
    print("      island:", island(), flush=True); picture("note-thawed")
    notified("everything")
    cpu(60, "awake, no app open")
    sh("free -m"); sh("tail -40 /results/waydroid-session.log")


main()
