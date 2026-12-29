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


def main():
    begin()
    boot("without a PIN")
    pin("1357", "armada")
    sh("sudo waydroid shell -- sh -c 'cmd window dismiss-keyguard; echo --; cmd input keyevent 0; echo --; cmd input text 1; echo --'")
    for n, delay in enumerate((0, 0, 2, 5, 0)):
        print(f"\n#### {delay} s after the start", flush=True)
        boot("with a PIN"); time.sleep(delay)
        sh("date +%T.%N; sudo journalctl -u thor-android-windows -o short-precise --no-pager | tail -4")
        good = launch("opens")
        if good is None or n == 0:
            android(SHORT); android("sh -c 'cmd activity stack list | cut -c1-220'")
            android("sh -c 'getprop | grep waydroid'")
            sh("sudo waydroid shell -- logcat -d -v time | grep -vE 'dex2oat|chatty|PackageManager|Zygote|installd|BluetoothA|art ' | "
               "grep -iE 'keyguard|ActivityTaskManager|WindowManager|AndroidRuntime|SystemUI|hwc|waydroid|ActivityManager|PowerManager|calculator' | cut -c1-230 | tail -160")
            sh("sudo waydroid shell -- dumpsys window windows | grep -E 'Window #|isOnScreen|mViewVisib|mDrawState' | head -80")
        if good is None:
            picture(f"lost-{n}"); launch("opens the second time")


main()
