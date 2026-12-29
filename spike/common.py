#!/usr/bin/python3
"""Throwaway, shared parts."""
import base64, os, pathlib, subprocess, sys, time
sys.path.insert(0, "/test")
import desktop as d


def sh(cmd, seconds=60):
    try:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=seconds, check=False)
        out = (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        out = "TIMED OUT"
    print(f"$ {cmd}\n{out[-6000:]}", flush=True)
    return out


def android(cmd, seconds=60):
    return sh(f"sudo waydroid shell -- {cmd}", seconds)


def begin():
    d.prepare()
    d.start()
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    socket = d.wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
    os.environ["NIRI_SOCKET"] = str(socket)
    os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
    d.wait("the sidebar is on the top screen", lambda: "pond-sidebar" in d.layers(d.TOP))
    time.sleep(3)


