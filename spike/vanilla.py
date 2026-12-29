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


def stacks(name):
    out = subprocess.run("sudo waydroid shell -- sh -c 'debuggerd -j $(pidof system_server)'", shell=True, capture_output=True, text=True, timeout=40, check=False).stdout
    print(f"stacks {name}: {len(out)} characters", flush=True)
    import re
    for block in re.split(r"\n\n", out):
        head = block.split("\n", 1)[0]
        if re.search(r'"(main|ActivityManager|android\.|binder:|StorageManager|AppDataIso|LockSettings|PackageManager|batterystats|VoldConn|SyncHandler|Trust)', head):
            busy = "waiting to lock" in block or "held mutexes" in block and not re.search(r"at android.os.MessageQueue.nativePollOnce|IPCThreadState::getAndExecute|nativePollOnce", block[:900])
            if busy:
                lines = [l.strip()[:150] for l in block.split("\n") if l.strip().startswith(("at ", "- ", '"', "native:"))]
                print("\n".join(lines[:24]) + "\n", flush=True)


def main():
    begin()
    pin("1357", "armada")
    for n in range(6):
        print(f"\n#### PIN {n}", flush=True)
        boot("with a PIN")
        ready = time.time()
        sh(f"date +%T.%N; timeout 20 waydroid app launch {CALC}")
        d_open = None
        dumped = False
        while time.time() - ready < 45:
            if window(CALC):
                d_open = time.time() - ready; break
            if not dumped and time.time() - ready > 4:
                dumped = True; stacks("while it hangs")
            time.sleep(0.2)
        print(f"opened {d_open} s after the start", flush=True)
        if d_open is None or d_open > 6:
            sh("sudo waydroid shell -- logcat -d -v threadtime | grep -E 'Start proc|sys.boot_completed|START u0|Displayed|Killing|Timeout|timeout|KeyguardViewMediator|KeyguardUnlock|onUserUnlock|StorageManager|vold|ActivityManager: (Slow|Finish|Unlock|User)|Fuse|MediaProvider' | grep -v omx | cut -c7-220 | tail -150")


main()
