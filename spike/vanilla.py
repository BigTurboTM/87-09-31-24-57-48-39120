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


def main():
    begin()
    if not boot("first"):
        android("logcat -d -b all -t 3000 | grep -E ' [EF] |FATAL' | tail -60"); return
    time.sleep(10)
    android(STATE)
    android("settings get system screen_off_timeout"); android("settings get secure lock_screen_lock_after_timeout")
    lock("get-disabled"); lock("verify"); lock("verify --old 9999")
    lock("set-pin 1357"); lock("verify"); lock("verify --old 9999"); lock("verify --old 1357")
    android("dumpsys lock_settings | head -40")
    android(STATE)
    subprocess.Popen(["thor-android", "open", "com.android.settings"])
    d.wait("Settings opens after setting the PIN", lambda: window("com.android.settings"), 20); picture("same-start")
    boot("with a PIN")
    time.sleep(6)
    android(STATE); picture("restarted")
    subprocess.Popen(["thor-android", "open", "com.android.calculator2"])
    d.wait("the calculator opens while locked", lambda: window("com.android.calculator2"), 25); time.sleep(3); picture("locked-app"); android(STATE)
    print("# get past it", flush=True)
    android("wm dismiss-keyguard"); time.sleep(2); picture("dismiss"); android(STATE)
    android("sh -c 'input text 1357; input keyevent 66'"); time.sleep(3); picture("typed"); android(STATE)
    subprocess.Popen(["thor-android", "open", "com.android.calculator2"])
    d.wait("the calculator opens once unlocked", lambda: window("com.android.calculator2"), 25); time.sleep(3); picture("unlocked-app")
    print("# in one go, right after the start", flush=True)
    boot("again")
    android("sh -c 'locksettings verify --old 1357; dumpsys trust | grep deviceLocked'")
    android("sh -c 'wm dismiss-keyguard; sleep 0.5; input text 1357; input keyevent 66; sleep 1; dumpsys trust | grep deviceLocked'")
    time.sleep(2); android(STATE)
    subprocess.Popen(["thor-android", "open", "com.android.calculator2"])
    d.wait("the calculator opens", lambda: window("com.android.calculator2"), 25); time.sleep(3); picture("one-go")
    print("# the screen goes off", flush=True)
    android("input keyevent 223"); time.sleep(8); android(STATE)
    android("input keyevent 224"); time.sleep(3); android(STATE); picture("woken")
    print("# another PIN", flush=True)
    lock("set-pin --old 1357 24680"); lock("verify --old 24680"); lock("set-pin 1111"); lock("clear --old 24680"); lock("verify")


main()
