#!/usr/bin/python3
"""Throwaway, shared parts."""
import base64, os, pathlib, subprocess, sys, time
sys.path.insert(0, "/test")
import desktop as d


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        out = (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        out = "TIMED OUT"
    print(f"$ {cmd}\n{out[-40000:]}", flush=True)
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
        print("      window:", w["id"], w["app_id"], "|", w["title"], "|", w["layout"]["window_size"], "focused" if w["is_focused"] else "", "full screen" if w.get("is_fullscreen") else "", flush=True)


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



def begin():
    d.prepare()
    d.start()
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
    os.environ["NIRI_SOCKET"] = str(socket)
    os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
    d.wait("the sidebar is on the top screen", lambda: "pond-sidebar" in d.layers(d.TOP))
    time.sleep(3)


def island():
    end = time.time() + 6
    while time.time() < end:
        if "pond-island" in d.layers(d.TOP):
            return True
        time.sleep(0.1)
    return False


def tasks():
    android("cmd activity stack list | grep -E 'taskId|bounds' | cut -c1-200")
