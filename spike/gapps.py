#!/usr/bin/python3
"""Throwaway: a passkey from a simulated phone, in Firefox for Android."""
import re, sys, threading, xml.etree.ElementTree as ET
sys.path.insert(0, "/spike")
from common import *

def raw(cmd, seconds=40):
    try: return subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", cmd], capture_output=True, text=True, timeout=seconds, check=False).stdout
    except subprocess.TimeoutExpired: return "TIMED OUT"

def read_picture(path):
    from PIL import Image
    im = Image.open(path).convert("L").crop((345, 0, 1920, 1080)); lines = {}
    for name, rule in (("light", lambda v: 0 if v > 150 else 255), ("dark", lambda v: 0 if v < 90 else 255)):
        im.point(rule).save(f"/tmp/{name}.png")
        for psm in ("11", "6"):
            out = subprocess.run(["tesseract", f"/tmp/{name}.png", "-", "--psm", psm, "tsv"], capture_output=True, text=True, check=False)
            for row in out.stdout.splitlines()[1:]:
                v = row.split("\t")
                if len(v) > 11 and re.search(r"\w", v[11]) and float(v[10]) > 30: lines.setdefault((name, psm, *v[1:5]), []).append((v[11], int(v[6]) + 345, *map(int, v[7:10])))
    return [(" ".join(w[0] for w in ws), min(w[1] for w in ws), min(w[2] for w in ws), max(w[1] + w[3] for w in ws), max(w[2] + w[4] for w in ws)) for ws in lines.values()]

def ui(show=True):
    """What is written on the top screen, and where."""
    subprocess.run(["grim", "-o", d.TOP, "/tmp/ui.png"], check=False)
    found = read_picture("/tmp/ui.png")
    if show: print("UI", sorted({(t, (x + r) // 2, (y + b) // 2) for t, x, y, r, b in found}, key=lambda f: f[2]), flush=True)
    return found

def tap(pattern, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        for t, x, y, r, b in ui(False):
            if re.search(pattern, t, re.I) and x > 340:
                print("TAP", t, flush=True); d.touch("top", (x + r) / 2 / 1920, (y + b) / 2 / 1080); return True
        time.sleep(0.5)
    print("NOT FOUND", pattern, flush=True); ui(); return False

def window():
    return next((w for w in d.windows() if w["app_id"].startswith("waydroid.org.mozilla")), None)

def phone(name):
    """Scan the QR code on the screen, as a phone would."""
    for attempt in range(6):
        for o in (d.TOP, d.BOTTOM):
            subprocess.run(["grim", "-o", o, f"/tmp/qr-{o}.png"], check=False)
            p = subprocess.Popen(["/way/phone/cable_tunnel", "--stdout", "--softtoken-path", "/tmp/token", "--qr-image", f"/tmp/qr-{o}.png"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "RUST_LOG": "info", "RUST_BACKTRACE": "0"})
            lines = []
            def read():
                for line in p.stdout:
                    lines.append(line); print("PHONE", line.rstrip()[:600], flush=True)
                    if m := re.search(r"payload: ([0-9a-f]+)", line): sh(f"echo {m[1]} | sudo tee /run/phone")
            threading.Thread(target=read, daemon=True).start()
            time.sleep(4)
            if p.poll() is None or any("payload" in l for l in lines): return p
        time.sleep(2)
    return None

def main():
    sh('sudo dnf5 -yq install tesseract python3-pillow', 200)
    begin()
    sh("sudo ln -sf /usr/bin/true /usr/bin/xdg-open")
    log = open("/results/setup.log", "w")
    setup = subprocess.Popen(["thor-android", "setup"], stdin=subprocess.PIPE, stdout=log, stderr=log, text=True)
    setup.stdin.write("y\n"); setup.stdin.flush()
    text = lambda: pathlib.Path("/results/setup.log").read_text(errors="replace").replace("\r", "\n").replace("[Downloading]", "")
    d.wait("Android starts", lambda: "takes a minute" in text(), 600)
    d.wait("ready", pathlib.Path("/run/thor-android/ready").exists, 200)
    d.wait("Android's Bluetooth is on", lambda: "state: ON" in raw("dumpsys bluetooth_manager"), 60)
    android("dumpsys bluetooth_manager | head -30")
    print(raw("grep Cap /proc/$(pidof com.android.bluetooth)/status /proc/$(pidof zygote64)/status; pidof com.android.bluetooth"))
    print(raw("logcat -d -b all | grep -E 'bluetooth|bt_' | grep -E ' [EF] ' | tail -60"))
    sh("journalctl -u thor-android-bluetooth -o cat --no-pager | tail -30")
    if "state: ON" not in raw("dumpsys bluetooth_manager"): return
    sh("cp /way/fenix.apk /var/home/armada/; waydroid app install /var/home/armada/fenix.apk", 180)
    d.wait("Firefox is there", lambda: "org.mozilla.firefox" in raw("pm list packages"), 90)
    sh("cd /tmp; /way/phone/softtoken create /tmp/token")
    if setup.poll() is None: setup.kill()
    subprocess.Popen(["thor-android", "open", "org.mozilla.firefox"]); d.wait("it opens", window, 20); print(raw("am start -a android.intent.action.VIEW -d https://webauthn.io org.mozilla.firefox 2>&1")); d.wait("it opens", window, 40); time.sleep(15)
    picture("first")
    for n in range(9):
        page = " ".join(t for t, *_ in ui(n > 0)); picture(f"welcome-{n}")
        if re.search("webauthn", page, re.I): break
        if not tap("^(continue|not now|skip|maybe later|start browsing|save and continue|save and start.*)$", 6): d.touch("top", 1123 / 1920, 1005 / 1080)
        time.sleep(3)
    print(raw("am start -a android.intent.action.VIEW -d https://webauthn.io org.mozilla.firefox 2>&1")); time.sleep(15); picture("site"); ui()
    tap("example_username|example.username"); time.sleep(2); raw("input text thor$(date +%s)"); time.sleep(2); picture("typed")
    if not tap("^register$"): return
    time.sleep(8); picture("register"); ui()
    for n in range(3):
        if any(re.search("scan|QR", t) for t, *_ in ui(False)): break
        tap("different device|another device|other device|phone or tablet|QR|different phone|^continue$", 10); time.sleep(5); picture(f"choose-{n}"); ui()
    android("logcat -d -v time | grep -iE 'fido|cable|hybrid|passkey|credential' | tail -60")
    p = phone("register")
    for n in range(4): time.sleep(5); picture(f"after-{n}")
    ui()
    sh("journalctl -u thor-android-bluetooth -u fake-bluez -o cat --no-pager | tail -40")
    android("logcat -d -v time | grep -iE 'fido|cable|hybrid|passkey|bt_btm|le_scan|GattService|ScanManager' | tail -100")

main()
