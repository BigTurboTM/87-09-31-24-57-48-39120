#!/usr/bin/python3
"""Throwaway: a passkey from a simulated phone, in Firefox for Android."""
import re, sys, threading, xml.etree.ElementTree as ET
sys.path.insert(0, "/spike")
from common import *

def raw(cmd, seconds=40):
    try: return subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", cmd], capture_output=True, text=True, timeout=seconds, check=False).stdout
    except subprocess.TimeoutExpired: return "TIMED OUT"

def ui(show=True):
    out = raw("rm -f /data/local/tmp/ui.xml; uiautomator dump /data/local/tmp/ui.xml 2>&1; cat /data/local/tmp/ui.xml")
    found = []
    try:
        for n in ET.fromstring(out[out.index("<?xml"):]).iter("node"):
            t = n.get("text") or n.get("content-desc") or n.get("hint") or ""
            x = [int(v) for v in re.findall(r"-?\d+", n.get("bounds"))]
            if t or n.get("clickable") == "true": found.append((t, n.get("class").split(".")[-1], x, n.get("package")))
    except Exception as e: print("no ui:", e, out[-300:])
    if show:
        print("UI", flush=True)
        for f in found: print("   ", f, flush=True)
    return found

def tap(pattern, seconds=20, kind=None):
    end = time.time() + seconds
    while time.time() < end:
        for t, c, b, p in ui(False):
            if re.search(pattern, t, re.I) and (kind is None or kind in c):
                print("TAP", t, b, flush=True); raw(f"input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}"); return True
        time.sleep(1)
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
    print(raw("am start -a android.intent.action.VIEW -d https://webauthn.io org.mozilla.firefox 2>&1")); time.sleep(25); picture("first"); tasks()
    if not window(): sh("setsid -f thor-android open org.mozilla.firefox >/tmp/open 2>&1; sleep 15; cat /tmp/open"); print(raw("am start -a android.intent.action.VIEW -d https://webauthn.io org.mozilla.firefox 2>&1")); time.sleep(15); picture("site"); ui()
    tap("example_username|username", kind="EditText"); time.sleep(1); raw("input text thor"); time.sleep(1); picture("typed")
    if not tap("^register$"): return
    time.sleep(6); picture("register"); ui()
    for step in ("different device|another device|other device|phone or tablet|QR", "different device|another device|phone or tablet|QR"):
        if any("QR" in t for t, *_ in ui(False)): break
        tap(step, 15); time.sleep(4); picture("choose"); ui()
    android("logcat -d -v time | grep -iE 'fido|cable|hybrid|passkey|credential' | tail -60")
    p = phone("register")
    for n in range(4): time.sleep(5); picture(f"after-{n}")
    ui()
    sh("journalctl -u thor-android-bluetooth -u fake-bluez -o cat --no-pager | tail -40")
    android("logcat -d -v time | grep -iE 'fido|cable|hybrid|passkey|bt_btm|le_scan|GattService|ScanManager' | tail -100")

main()
