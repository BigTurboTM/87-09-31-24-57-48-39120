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


def main():
    begin()
    boot("without a PIN"); android(SHORT)
    pin("1357", "armada"); android(SHORT); opens("an app opens with the new PIN", CALC)
    boot("with a PIN"); android(SHORT); opens("an app opens after a start", CALC)
    print("# asleep", flush=True)
    android("settings put system screen_off_timeout 10000"); close(CALC); time.sleep(30); android(SHORT)
    opens("an app opens after Android slept", SET); android(SHORT); close(SET)
    print("# another PIN", flush=True)
    pin("24680", "1357"); android(SHORT)
    boot("with the new PIN"); android(SHORT); opens("an app opens with the new PIN after a start", CALC); picture("new-pin")
    close(CALC)
    print("# a lock of the user", flush=True)
    lock("set-pin --old 24680 9999")
    boot("with a lock of the user"); android(SHORT); sh("ls -l /run/thor-android")
    opens("no app opens then", CALC, False); picture("own-lock")
    pin("9999", "24680"); android(SHORT); opens("it opens again with the same PIN", CALC)


main()
