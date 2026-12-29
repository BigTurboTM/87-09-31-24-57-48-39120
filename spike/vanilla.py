#!/usr/bin/python3
"""Throwaway: what a PIN does to Android here."""
import sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
window = lambda pkg: next((w for w in d.windows() if w["app_id"] == f"waydroid.{pkg}"), None)
STATE = ("sh -c 'dumpsys trust | grep -iE \"deviceLocked|User \" | head -4; am get-started-user-state 0; "
         "dumpsys window | grep -iE \"keyguard|mCurrentFocus|dreaming\" | head -14; dumpsys power | grep -E \"mWakefulness=|mStayOn=|mScreenOffTimeout\"; "
         "dumpsys lock_settings | grep -iE \"credentialtype|quality\" | head; logcat -d -b crash | tail -15'")


def lock(args): return android(f"locksettings {args}")


def boot(what):
    began = time.time()
    sh("systemctl --user restart thor-android", 100)
    time.sleep(1)
    ok = d.wait(f"Android is ready ({what})", READY.exists, 200)
    print(f"      after {time.time() - began:.0f} s", flush=True)
    return ok


def opens(what, app, wanted=True):
    subprocess.Popen(["thor-android", "open", app])
    began = time.time()
    if wanted:
        d.wait(what, lambda: window(app), 25)
        print(f"      after {time.time() - began:.1f} s", flush=True)
        time.sleep(3)
    else:
        time.sleep(12); print("ok   " if not window(app) else "FAIL ", what, flush=True)
    show()


def pin(new, old=""):
    sh("echo '" + '{"name": "Tester", "pin": "%s", "old": "%s"}' % (new, old) + "' | sudo /usr/libexec/thor/account")
    time.sleep(6)
    sh("sudo journalctl -u thor-android-pin -o cat --no-pager | tail -4; sudo ls -l /var/lib/thor; sudo cat /var/lib/thor/pin-android")
    lock(f"verify --old {new}")


def close(app):
    while w := window(app):
        sh(f"niri msg action close-window --id {w['id']}")
        time.sleep(1)


CALC, SET = "com.android.calculator2", "com.android.settings"
SHORT = "sh -c 'dumpsys trust | grep deviceLocked; dumpsys power | grep mWakefulness=; dumpsys window | grep mCurrentFocus'"


def launch(what, seconds=12):
    began = time.time()
    sh(f"timeout 20 waydroid app launch {CALC}")
    while time.time() - began < seconds:
        if window(CALC):
            print("ok   ", what, f"after {time.time() - began:.1f} s", flush=True); return True
        time.sleep(0.1)
    print("LOST ", what, flush=True)


def blocks(process, pattern, lines=30):
    import re
    out = subprocess.run(f"sudo waydroid shell -- sh -c 'debuggerd -j $(pidof {process})'", shell=True, capture_output=True, text=True, timeout=40, check=False).stdout
    print(f"-- {process}: {len(out)} characters", flush=True)
    for block in re.split(r"\n\n", out):
        head = block.split("\n", 1)[0]
        if re.search(pattern, head) and "nativePollOnce" not in block and "getAndExecuteCommand" not in block:
            got = [l.strip()[:170] for l in block.split("\n") if l.strip().startswith(("at ", "- ", '"', "native:"))]
            print("\n".join(got[:lines]) + "\n", flush=True)


MOUNT = "dumpsys mount | grep -A 4 \"VolumeInfo{emulated;0}\" | grep -o \"state=[A-Z_]*\""


def watch(seconds, look):
    began = time.time(); last = None; looked = False
    while time.time() - began < seconds:
        out = subprocess.run(["sudo", "waydroid", "shell", "--", "sh", "-c", MOUNT], capture_output=True, text=True, check=False).stdout.split()
        if out != last:
            print(f"{time.time() - began:5.1f} s {time.strftime('%T')} {out}", flush=True); last = out
        if out[:1] == ["state=MOUNTED"]:
            return
        if look and not looked and time.time() - began > 4:
            looked = True
            blocks("com.android.providers.media.module", ".", 40)
            blocks("system_server", '"(main|ActivityManager|android\\.|binder:|StorageManager)')
            sh("sudo waydroid shell -- sh -c 'debuggerd -b $(pidof vold)' | cut -c1-200 | head -90")
        time.sleep(0.5)


def main():
    begin()
    for n in range(2):
        print(f"\n#### no PIN {n}", flush=True)
        boot("without a PIN"); watch(20, False)
    pin("1357", "armada")
    sh("sudo mv /var/lib/thor/pin /var/lib/thor/aside")
    for n in range(3):
        print(f"\n#### locked {n}", flush=True)
        boot("locked"); watch(45, n < 2)
        sh("sudo waydroid shell -- logcat -d -v threadtime | grep -E 'boot_completed|vold|StorageManager|StorageSession|StorageUser|FuseDaemon|MediaProvider|providers.media|UserLifecycle|state changed|Keyguard.*(show|Show)' | grep -v '	at ' | cut -c7-230 | head -90")


main()
