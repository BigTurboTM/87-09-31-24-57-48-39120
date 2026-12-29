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


def lost():
    android(SHORT)
    sh("sudo waydroid shell -- logcat -d -v threadtime | awk '/START u0.*calculator2/{p=1} p' | cut -c7-240 | head -260")
    sh("sudo waydroid shell -- sh -c 'ps -A -o PID,PPID,STAT,WCHAN,NAME | grep -E \"calc|zygote|usap\"; p=$(pidof com.android.calculator2); cat /proc/$p/wchan; echo; cat /sys/fs/cgroup/uid_*/pid_$p/cgroup.freeze /sys/fs/cgroup/uid_*/pid_$p/cgroup.events; debuggerd -b $p | head -60'")
    launch("opens the second time", 15)


def main():
    begin()
    for n in range(3):
        print(f"\n#### no PIN {n}", flush=True)
        boot("without a PIN")
        if launch("opens") is None and n < 2: lost()
    pin("1357", "armada")
    shown = 0
    for n in range(5):
        print(f"\n#### PIN {n}", flush=True)
        boot("with a PIN")
        if launch("opens") is None and shown < 2:
            shown += 1; lost()


main()
