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
    return [(" ".join(w[0] for w in ws), min(w[1] for w in ws), min(w[2] for w in ws), max(w[1] + w[3] for w in ws), max(w[2] + w[4] for w in ws), ws) for ws in lines.values()]

def ui(show=True):
    """What is written on the top screen, and where."""
    subprocess.run(["grim", "-o", d.TOP, "/tmp/ui.png"], check=False)
    found = read_picture("/tmp/ui.png")
    if show: print("UI", sorted({(t, (x + r) // 2, (y + b) // 2) for t, x, y, r, b, _ in found}, key=lambda f: f[2]), flush=True)
    return found

def pieces(found):
    """Also the parts of each line: two buttons side by side are read as one."""
    for line in found:
        for size in range(1, 6):
            for n in range(len(line[5]) - size + 1): yield line[5][n:n + size]

def tap(pattern, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        for ws in pieces(ui(False)):
            t, x, y, r, b = " ".join(w[0] for w in ws), ws[0][1], ws[0][2], ws[-1][1] + ws[-1][3], ws[-1][2] + ws[-1][4]
            if re.search(pattern, t, re.I):
                print("TAP", t, flush=True); d.touch("top", (x + r) / 2 / 1920, (y + b) / 2 / 1080); return True
        time.sleep(0.5)
    print("NOT FOUND", pattern[:40], flush=True); return False

PKG = pathlib.Path("/way/browser").read_text().strip()

def network():
    sh("systemctl is-active firewalld; sysctl net.ipv4.ip_forward; ip route; sudo nft list ruleset 2>&1 | head -60; sudo iptables -S FORWARD; sudo iptables -t nat -S; cat /etc/resolv.conf")
    print(raw("ip addr show eth0; ip route show table all | head -5; for u in http://1.1.1.1 https://webauthn.io https://www.google.com/generate_204; do curl -sS -m 8 -o /dev/null -w \"$u %{http_code}\\n\" $u 2>&1; done; nslookup webauthn.io 2>&1 | tail -3; dumpsys connectivity | grep -E 'NetworkAgentInfo|DnsAddresses' | head -5 | cut -c1-900", 60))

def script(code):
    """Run JavaScript in the page. Its picture doesn't arrive here without a graphics chip."""
    r = subprocess.run("sudo nsenter -n -t $(pgrep -f com.brave.browser | head -1) /usr/bin/python3 -I /spike/devtools.py webauthn.io \"$CODE\"", shell=True, env={**os.environ, "CODE": code}, capture_output=True, text=True, timeout=60, check=False)
    print("PAGE", (r.stdout + r.stderr[-300:]).strip(), flush=True); return r.stdout

def window():
    return next((w for w in d.windows() if w["app_id"].startswith("waydroid."+PKG)), None)

def phone():
    """Scan the QR code on the screen, if there is one, as a phone would."""
    for n, o in enumerate((d.TOP, d.TOP, d.TOP)):
        if n: d.touch("top", 0.27, 0.9, 0.27, 0.45, 0.4); time.sleep(1)
        subprocess.run(["grim", "-o", o, f"/tmp/qr-{o}.png"], check=False)
        url = subprocess.run(["zbarimg", "-q", "--raw", f"/tmp/qr-{o}.png"], capture_output=True, text=True, check=False).stdout.strip()
        print("QR", url[:400], flush=True)
        p = subprocess.Popen(["/way/phone/cable_tunnel", "--stdout", "--softtoken-path", "/tmp/token", *(["--cable-url", url] if url.startswith("FIDO:/") else ["--qr-image", f"/tmp/qr-{o}.png"])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "RUST_LOG": "info", "RUST_BACKTRACE": "0"})
        lines = []
        def read(p=p, lines=lines):
            for line in p.stdout:
                lines.append(line)
                if "panicked" in line or "RUST_BACKTRACE" in line or not line.strip(): continue
                print("PHONE", line.rstrip()[:600], flush=True)
                if m := re.search(r"payload: ([0-9a-f]+)", line): sh(f"echo {m[1]} | sudo tee /run/phone")
        threading.Thread(target=read, daemon=True).start()
        time.sleep(4)
        if p.poll() is None or any("payload" in l for l in lines): return p
    return None

def stay_awake():
    """The desktop turns its screens off when nobody touches them."""
    while True:
        subprocess.run(["niri", "msg", "action", "power-on-monitors"], capture_output=True, check=False)
        d.touch("top", 0.09, 0.65); time.sleep(45)

def main():
    threading.Thread(target=stay_awake, daemon=True).start()
    sh('sudo dnf5 -yq install tesseract python3-pillow zbar', 200)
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
    sh("cp /way/browser.apk /var/home/armada/; waydroid app install /var/home/armada/browser.apk", 180)
    d.wait("Firefox is there", lambda: PKG in raw("pm list packages"), 90)
    sh("sudo cp /way/gms.apk /var/home/armada/.local/share/waydroid/data/local/tmp/gms.apk")
    print("PLAY SERVICES", raw("dumpsys package com.google.android.gms | grep versionName; chmod 644 /data/local/tmp/gms.apk; pm install -r /data/local/tmp/gms.apk 2>&1; dumpsys package com.google.android.gms | grep versionName", 200), flush=True)
    sh("cd /tmp; /way/phone/softtoken create /tmp/token")
    made = subprocess.run(["/usr/bin/python3", "-I", "/spike/key.py", "/tmp/token"], capture_output=True, text=True, check=False)
    print("KEY", made.stdout, made.stderr[-500:], flush=True); key = made.stdout.split()[0]
    if setup.poll() is None: setup.kill()
    print(raw(f"cmd role add-role-holder android.app.role.BROWSER {PKG} 2>&1; pm grant {PKG} android.permission.POST_NOTIFICATIONS 2>&1"))
    # Skip the welcome pages: tell the browser that they were seen.
    names = ("first_run_flow", "first_run_tos_accepted", "Chrome.FirstRun.FlowComplete")
    prefs = "<map>" + "".join(f'<boolean name="{n}" value="true" />' for n in names) + "</map>"
    skip = f"""d=/data/data/{PKG}; u=$(stat -c %u $d); mkdir -p $d/shared_prefs
echo '{prefs}' > $d/shared_prefs/{PKG}_preferences.xml
chown -R $u:$u $d/shared_prefs; chmod 771 $d/shared_prefs; chmod 660 $d/shared_prefs/*
echo "_ --disable-fre --no-first-run --no-default-browser-check --remote-debugging-socket-name=chrome_devtools_remote" > /data/local/tmp/chrome-command-line; chmod 644 /data/local/tmp/chrome-command-line
settings put global adb_enabled 1; settings put global debug_app {PKG}
cat $d/shared_prefs/{PKG}_preferences.xml"""
    print(subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", skip], capture_output=True, text=True, timeout=60, check=False))
    subprocess.Popen(["thor-android", "open", PKG]); d.wait("it opens", window, 25) if False else None
    for n in range(4):
        time.sleep(15)
        if window(): break
        print(raw(f"monkey -p {PKG} -c android.intent.category.LAUNCHER 1 2>&1 | tail -2"))
    time.sleep(15)
    picture("first")
    print(raw(f"am start -a android.intent.action.VIEW -d https://webauthn.io {PKG} 2>&1")); time.sleep(12); picture("site")
    raw("screencap -p /data/local/tmp/s.png"); sh("sudo cp /var/home/armada/.local/share/waydroid/data/local/tmp/s.png /tmp/s.png; sudo chmod 644 /tmp/s.png")
    try: print("ANDROID ITSELF SHOWS", [t for t, *_ in read_picture("/tmp/s.png")][:30], flush=True)
    except Exception as e: print(repr(e))
    if "webauthn" not in script("document.title + ' ' + location.href + ' ' + document.visibilityState + ' ' + document.hasFocus() + ' ' + !!window.PublicKeyCredential"): return
    script("PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().then(a => window.uv = a)"); time.sleep(3); script("'platform: ' + window.uv")
    known = "[{type: 'public-key', id: Uint8Array.from('KEY'.match(/../g), x => parseInt(x, 16)), transports: ['hybrid', 'internal']}]".replace("KEY", key)
    print("LOCK", raw("locksettings set-pin 1357 2>&1"), flush=True); time.sleep(5)
    for label, allow, verify in (("pin", "[]", "preferred"), ("known", known, "preferred")):
        if label != pathlib.Path("/way/flow").read_text().strip(): continue
        if sign_in(label, allow, verify): break
        script("window.stop.abort()"); time.sleep(3); picture(f"{label}-end")
    sh("journalctl -u thor-android-bluetooth -u fake-bluez -o cat --no-pager | tail -40")
    android("logcat -d -v time | grep -iE 'fido|cable|hybrid|passkey|bt_btm|le_scan|GattService|ScanManager' | grep -v 'BoundBrokerSvc\\|Phenotype' | tail -100")

def sign_in(label, allow, verify):
    script("""window.result = 'waiting'; window.stop = new AbortController(); h = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); navigator.credentials.get({signal: window.stop.signal, publicKey: {rpId: 'webauthn.io', challenge: crypto.getRandomValues(new Uint8Array(32)), timeout: 290000, userVerification: 'VERIFY', allowCredentials: ALLOW}}).then(c => window.result = 'PASSKEY ' + c.id + ' ' + c.authenticatorAttachment + ' ' + h(c.response.authenticatorData) + ' ' + h(c.response.clientDataJSON) + ' ' + h(c.response.signature), e => window.result = 'ERROR ' + e); 1""".replace("ALLOW", allow).replace("VERIFY", verify))
    done = set(); p = None; time.sleep(5)
    for n in range(8):
        time.sleep(3); texts = ui(); picture(f"{label}-{n}")
        if "waiting" not in script("window.result"): break
        if any("Scan this QR" in t for t, *_ in texts):
            p = phone(); picture(f"{label}-scanned"); break
        for wish in ("different device|another device|other device|phone or tablet|different phone|use a phone|passkey from", "more options|other options|save another way|try another way|use another", "^(continue|next|get started|ok|allow|turn on|use passkey|create)$"):
            hit = next((f for f in texts if re.search(wish, f[0], re.I) and f[0].lower() not in done), None)
            if hit:
                t, x, y, r, b, _ = hit; done.add(t.lower()); print("TAP", t, flush=True); d.touch("top", (x + r) / 2 / 1920, (y + b) / 2 / 1080); break
        else:
            if any("Use your security key" in t for t, *_ in texts) and "start" not in done:
                done.add("start"); print("TAP get started", flush=True); d.touch("top", 1705 / 1920, 556 / 1080)
            elif n > 2: break
    if not p: return False
    for n in range(8):
        time.sleep(4); picture(f"{label}-phone-{n}")
        if n == 2: ui()
        if "waiting" not in (r := script("window.result")): return "PASSKEY" in r
    return False

if __name__ == "__main__": main()
