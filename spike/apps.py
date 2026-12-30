#!/usr/bin/python3
"""Throwaway: which apps are there after the first start, and does Google let an unregistered one sign in?"""
import sys, threading, json
sys.path.insert(0, "/spike")
from common import *

APPS = pathlib.Path.home() / ".local/share/applications"
READY = pathlib.Path("/run/thor-android/ready")
start = time.time()

def icons():
    out = set()
    for f in APPS.glob("waydroid.*.desktop"):
        try:
            if "NoDisplay=true" not in f.read_text(): out.add(f.name[9:-8])
        except OSError: pass
    return out

def follow():
    before, ready = set(), False
    while True:
        now = icons()
        if now != before: print(f"[{time.time()-start:.1f}] icons +{sorted(now-before)} -{sorted(before-now)}", flush=True)
        if READY.exists() != ready: ready = not ready; print(f"[{time.time()-start:.1f}] ready: {ready}", flush=True)
        before = now; time.sleep(0.2)

def packages(what):
    print(what); android("sh -c 'pm list packages --user 0 | grep -E \"dialer|contacts|messaging|android.ims|telecom|telephony|phone\"; ls -la /data/local; getprop sys.boot_completed'")

def main():
    begin()
    threading.Thread(target=follow, daemon=True).start()
    sh("systemctl --user start thor-android.service")
    d.wait("Android is ready", READY.exists, 500)
    time.sleep(15); packages("== first start")
    sh("journalctl -b -u thor-android-windows --no-pager -o short-precise | tail -30")
    # Google.
    for _ in range(30):
        if pathlib.Path("/run/thor-android/id").exists(): break
        time.sleep(10)
    print("has an ID:", pathlib.Path("/run/thor-android/id").exists(), f"{time.time()-start:.0f} s")
    time.sleep(30)
    sh("thor-android open com.android.vending", 60)
    time.sleep(45); picture("store")
    d.touch("top", 0.584, 0.723)
    for n in range(4): time.sleep(30); picture(f"sign-in-{n}")
    android("sh -c 'dumpsys window | grep mCurrentFocus; cmd activity stack list | grep taskId'")
    android("sh -c 'dumpsys notification --noredact | grep -E \"NotificationRecord\\(|android.title=|android.text=\" | cut -c1-220 | head -30'")

main()
