#!/usr/bin/python3
"""Throwaway: thor-android setup, with Google's apps."""
import sys
sys.path.insert(0, "/spike")
from common import *


def main():
    begin()
    began = time.time()
    log = open("/results/setup.log", "w")
    sh("df -h /var; which script")
    setup = subprocess.Popen(["thor-android", "setup"], stdin=subprocess.PIPE, stdout=log, stderr=log, text=True)
    time.sleep(2); print(setup.poll(), pathlib.Path("/results/setup.log").read_text()); setup.stdin.write("y\n"); setup.stdin.flush()
    text = lambda: pathlib.Path("/results/setup.log").read_text(errors="replace").replace("\r", "\n").replace("[Downloading]", "")
    d.wait("Android starts", lambda: "takes a minute" in text(), 600); time.sleep(75)
    if not pathlib.Path("/run/thor-android/ready").exists():
        sh("waydroid status"); android("getprop | grep -E 'boot|init.svc' | head -60"); android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
    d.wait("the setup asks to register", lambda: "copied already" in text() or "no ID yet" in text() or setup.poll() is not None, 1100)
    print(f"      after {time.time() - began:.0f} s"); print(text()[-900:])
    if "didn't start" in text():
        sh("waydroid status"); android("getprop | grep -E 'boot|init.svc' | head -60"); android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
        return
    picture("register"); sh("wl-paste | wc -c")
    if setup.poll() is None:
        setup.stdin.write("\n"); setup.stdin.flush()
        d.wait("the setup ends", lambda: setup.poll() is not None, 180)
    print(text()[-1200:])
    sh("ls ~/.local/share/applications; grep -L NoDisplay ~/.local/share/applications/waydroid.*")
    sh("free -m; df -h /var/lib/waydroid; sudo du -sh /var/lib/waydroid ~/.local/share/waydroid")
    android("ping -c1 -W3 google.com")
    time.sleep(20)
    d.shell("deck", "open"); picture("app-list"); d.shell("deck", "close")
    sh("thor-android open com.android.vending"); time.sleep(25); picture("play-store"); tasks()
    android("dumpsys notification --noredact | grep -E 'NotificationRecord\\(|android.title=|android.text=' | cut -c1-200 | head -40")
    android("ime list -s -a; pm list packages -d")
    sh("ls -la --full-time ~/.local/share/waydroid/data/icons 2>&1 | head -40; date; ls -la ~/.local/share/applications")
    android("logcat -d -v time | grep -iE 'finsky|vending|chimera|ANR|lowmem|died' | tail -60")
    for more in range(3):
        time.sleep(30); picture(f"play-store-{more}")
    sh("top -b -n1 | head -20; free -m")
    d.touch("top", 0.584, 0.722); time.sleep(100); picture("sign-in")
    for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
    time.sleep(3); picture("sign-in-typed")
    android("logcat -d -v time | grep -iE 'finsky|vending|chimera|ANR|lowmem|died' | tail -60")
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(270); cpu(60, "awake with Google's apps, no app open"); sh("free -m")
    sh("yes | thor-android remove", 90); sh("ls -la /var/lib/waydroid ~/.local/share/ ~/.local/share/applications; thor-android")


main()
