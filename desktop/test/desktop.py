#!/usr/bin/python3 -I
"""Start the Pond desktop as SDDM would and use it by touch."""

import json
import os
import pathlib
import subprocess
import sys
import time

RESULTS = pathlib.Path("/results")
HOME = pathlib.Path(os.environ["HOME"])
CONFIG = HOME / ".config/niri"
ENV = dict(line.split("=", 1) for line in pathlib.Path("/run/test.env").read_text().split("\n") if line)
TOP, BOTTOM = ENV["TEST_TOP"], ENV["TEST_BOTTOM"]
failures = []


def niri(*args):
    out = subprocess.run(["niri", "msg", "-j", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out) if out.strip() else None


def wait(what, check, seconds=20):
    """Wait for something to be true, and note it if it never is."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if value := check():
                print(f"ok    {what}", flush=True)
                return value
        except (subprocess.CalledProcessError, KeyError, IndexError, TypeError):
            pass
        time.sleep(0.25)
    print(f"FAIL  {what}", flush=True)
    failures.append(what)
    return None


def picture(name):
    time.sleep(1.5)
    shown = {output: layers(output) for output in (TOP, BOTTOM)}
    print(f"      {name}: {shown}, windows: {[w['app_id'] for w in windows()]}", flush=True)
    for screen, output in (("top", TOP), ("bottom", BOTTOM)):
        subprocess.run(["grim", "-c", "-t", "jpeg", "-q", "88", "-o", output, RESULTS / f"{name}-{screen}.jpg"], check=False)


def touch(screen, x0, y0, x1=None, y1=None, seconds=0.08):
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"{screen} {x0} {y0} {x0 if x1 is None else x1} {y0 if y1 is None else y1} {seconds}\n")
    time.sleep(seconds + 0.6)


def mouse(*moves):
    for dx, dy in moves:
        with open("/pipes/touch", "w", encoding="ascii") as pipe:
            pipe.write(f"mouse {dx} {dy}\n")
        time.sleep(1)


def layers(output):
    return {layer["namespace"]: layer["layer"] for layer in niri("layers") if layer["output"] == output}


def windows():
    return niri("windows")


def prepare():
    """What a real Thor has and the virtual one doesn't."""
    env = os.environ | {"ARMADA_DEVICE_ENV": "/test/device-env", "THOR_NIRI_SESSION": "/usr/bin/true",
                        "ARMADA_SYSTEMCTL": "/usr/bin/true"}
    subprocess.run(["/usr/libexec/thor/pond-session"], env=env, check=True)
    display = CONFIG / "cfg/display.kdl"
    text = display.read_text()
    for name, mode in ((TOP, "1080x1920@60"), (BOTTOM, "1080x1240@60")):
        text = text.replace(f'output "{name}" {{\n', f'output "{name}" {{\n    mode custom=true "{mode}"\n')
    display.write_text(text)
    debug = [f'render-drm-device "{ENV["TEST_CARD"]}"']
    debug += [f'ignore-drm-device "{card}"' for card in ENV["TEST_IGNORE"].split()]
    (CONFIG / "cfg/test.kdl").write_text("debug {\n    " + "\n    ".join(debug) + "\n}\n")
    with open(CONFIG / "config.kdl", "a", encoding="utf-8") as f:
        f.write('\ninclude "./cfg/test.kdl"\n')


def start():
    env = os.environ | {
        "ARMADA_DEVICE_ENV": "/test/device-env", "SHELL": "/bin/bash",
        "LIBSEAT_BACKEND": "seatd", "NIRI_ALLOW_SOFTWARE_EGL": "1", "LIBGL_ALWAYS_SOFTWARE": "1",
    }
    log = open(RESULTS / "session.log", "w", encoding="utf-8")
    return subprocess.Popen(["/usr/libexec/thor/pond-session"], env=env, stdout=log, stderr=log)


def main():
    prepare()
    session = start()
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    socket = wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
    if not socket:
        return
    os.environ["NIRI_SOCKET"] = str(socket)
    os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]

    wait("the top screen is upright", lambda: niri("outputs")[TOP]["logical"]["width"] == 853)
    wait("the bottom screen is upright", lambda: niri("outputs")[BOTTOM]["logical"]["width"] == 496)
    wait("the sidebar is on the top screen", lambda: "pond-sidebar" in layers(TOP))
    wait("the deck is on the bottom screen", lambda: layers(BOTTOM).get("pond-deck") == "Bottom")
    wait("the sidebar is only on the top screen", lambda: "pond-sidebar" not in layers(BOTTOM))
    time.sleep(4)
    picture("1-start")

    helper = subprocess.run(["python3", "/usr/share/pond-interface/shell/settings/system/control.py", "load"],
                            capture_output=True, text=True, check=False).stdout
    wait("the system settings can be read", lambda: "timezones" in json.loads(helper), 1)

    # The deck's first button.
    touch("bottom", 0.11, 0.87)
    wait("the Overview button opens the overview", lambda: niri("overview-state")["is_open"], 5)
    touch("bottom", 0.11, 0.87)
    wait("and closes it", lambda: not niri("overview-state")["is_open"], 5)

    # The mouse goes to the bottom edge of the bottom screen, past the middle of the top one.
    mouse((-5000, -5000), (400, 0), (0, 5000), (0, -50))
    picture("2-mouse")
    wait("the overview is closed before that tap", lambda: not niri("overview-state")["is_open"], 1)
    touch("bottom", 0.11, 0.87)
    wait("the first tap after using a mouse works", lambda: niri("overview-state")["is_open"], 5)
    subprocess.run(["niri", "msg", "action", "close-overview"], check=False)
    time.sleep(1)

    # Dolphin, at the end of the first row.
    touch("bottom", 0.87, 0.12)
    wait("tapping an app opens it", lambda: len(windows()) == 1, 40)
    wait("it opens on the top screen", lambda: niri("focused-output")["name"] == TOP and windows()[0]["is_focused"])
    picture("2-opened")

    typed = HOME / "typed"
    for title in ("one", "two", "three"):
        subprocess.run(["niri", "msg", "action", "spawn", "--", "konsole", "-e", "sh", "-c", f"stty -icanon; cat > {typed}-{title}"],
                       check=True, stdout=subprocess.DEVNULL)
        wait(f"terminal {title} opens", lambda n=len(windows()) + 1: len(windows()) >= n, 30)
    focused = niri("focused-window")
    wait("the keyboard opens on the bottom screen for text", lambda: "osk" in layers(BOTTOM))
    picture("3-keyboard")
    for x in (0.25, 0.45, 0.65):
        touch("bottom", x, 0.72)
    wait("its keys reach the window on the top screen", lambda: (HOME / "typed-three").read_text())
    wait("which keeps the focus",
         lambda: niri("focused-window")["id"] == focused["id"] and niri("focused-output")["name"] == TOP)
    picture("4-typed")
    subprocess.run(["/usr/libexec/thor/toggle-keyboard"], check=False)
    wait("the keyboard closes", lambda: "osk" not in layers(BOTTOM))
    # Between the two cards.
    touch("bottom", 0.5, 0.658)
    wait("tapping the bottom screen keeps the window's focus",
         lambda: niri("focused-window")["id"] == focused["id"] and niri("focused-output")["name"] == TOP)

    touch("top", 0.4, 0.995, 0.95, 0.985, 0.25)
    wait("swiping along the edge goes to another window", lambda: niri("focused-window")["id"] != focused["id"])
    picture("5-swiped")
    touch("top", 0.5, 0.995, 0.5, 0.3, 0.25)
    wait("swiping up opens the overview", lambda: niri("overview-state")["is_open"])
    picture("6-overview")
    subprocess.run(["niri", "msg", "action", "close-overview"], check=False)

    subprocess.run(["qs", "-c", "pond-shell", "ipc", "call", "settings", "open", ""], check=False,
                   env=os.environ | {"XDG_CONFIG_DIRS": "/usr/share/pond-interface/xdg:/etc/xdg"})
    picture("7-settings")
    subprocess.run(["qs", "-c", "pond-shell", "ipc", "call", "settings", "open", "system"], check=False,
                   env=os.environ | {"XDG_CONFIG_DIRS": "/usr/share/pond-interface/xdg:/etc/xdg"})
    picture("8-system")
    wait("the shell is still running", lambda: "pond-sidebar" in layers(TOP), 1)

    # steamos-manager leaves a desktop by stopping this target.
    subprocess.run(["systemctl", "--user", "stop", "graphical-session.target"], check=False)
    wait("leaving for Game Mode ends the session", lambda: session.poll() is not None)


if __name__ == "__main__":
    main()
    sys.exit(f"{len(failures)} checks failed" if failures else 0)
