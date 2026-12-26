#!/usr/bin/python3
"""Throwaway: thor-android setup, with Google's apps."""
import sys
sys.path.insert(0, "/spike")
from common import *


def main():
    begin()
    began = time.time()
    # A terminal, as sudo and read want one.
    sh("(sleep 1; echo y; sleep 700; echo) | script -qec 'thor-android setup' /dev/null 2>&1 | tr '\\r' '\\n' | grep -v 'Downloading' | tail -60", 900) if False else None
    log = open("/results/setup.log", "w")
    setup = subprocess.Popen("script -qefc 'thor-android setup' /dev/null", shell=True, stdin=subprocess.PIPE, stdout=log, stderr=log, text=True)
    time.sleep(2); setup.stdin.write("y\n"); setup.stdin.flush()
    text = lambda: pathlib.Path("/results/setup.log").read_text(errors="replace").replace("\r", "\n")
    d.wait("the setup asks to register", lambda: "Press Enter" in text() or "no ID yet" in text() or setup.poll() is not None, 1100)
    print(f"      after {time.time() - began:.0f} s"); print(text()[-3000:])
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
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(60); cpu(60, "awake with Google's apps, no app open"); sh("free -m")
    sh("yes | thor-android remove", 90); sh("ls -la /var/lib/waydroid ~/.local/share/ ~/.local/share/applications; thor-android")


main()
