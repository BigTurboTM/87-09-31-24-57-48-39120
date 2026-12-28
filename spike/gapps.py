#!/usr/bin/python3
"""Throwaway: does Android's Bluetooth start on our chip?"""
import sys
sys.path.insert(0, "/spike")
from common import *

def main():
    begin()
    log = open("/results/setup.log", "w")
    setup = subprocess.Popen(["thor-android", "setup"], stdin=subprocess.PIPE, stdout=log, stderr=log, text=True)
    setup.stdin.write("y\n"); setup.stdin.flush()
    text = lambda: pathlib.Path("/results/setup.log").read_text(errors="replace").replace("\r", "\n").replace("[Downloading]", "")
    d.wait("Android starts", lambda: "takes a minute" in text(), 600)
    d.wait("ready", pathlib.Path("/run/thor-android/ready").exists, 200)
    time.sleep(40)
    sh("systemctl status thor-android-bluetooth --no-pager -n 80")
    android("pm path com.android.bluetooth"); android("pm list features | grep -i bluetooth"); android("cmd bluetooth_manager help | head -20"); android("settings get global bluetooth_on")
    android("dumpsys bluetooth_manager | head -60")
    android("logcat -d -b all | grep -iE 'bluetooth|bt_|hwservice' | tail -150")
    android("ps -A | grep -iE 'blue|gatekeeper'"); android("grep -E 'Cap' /proc/$(pidof com.android.bluetooth)/status")
    android("dumpsys package com.google.android.gms | grep versionName")

main()
