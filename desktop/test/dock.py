#!/usr/bin/python3 -I
"""Start the Pond desktop on a dock with a monitor, and close the lid. Runs after desktop.py."""

import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, "/test")
import desktop  # noqa: E402
from desktop import BOTTOM, ENV, RESULTS, TOP, layers, lit, niri, screen, shell, touch, wait, windows  # noqa: E402

DOCK = ENV["TEST_DOCK"]
desktop.SCREENS.append(DOCK)
# In the row above the letters.


def do(*args):
    subprocess.run(["niri", "msg", "action", *args], check=False)


def on(output):
    spaces = {space["id"]: space["output"] for space in niri("workspaces")}
    return [w["id"] for w in windows() if spaces[w["workspace_id"]] == output]


def opens(what, output):
    """Open a window, and check where it goes."""
    before = {w["id"] for w in windows()}
    do("spawn", "--", "kitty")
    new = wait("an app starts", lambda: {w["id"] for w in windows()} - before, 30)
    wait(what, lambda: new and new <= set(on(output)), 3)


def picture(name):
    time.sleep(1.5)
    for output in (TOP, BOTTOM, DOCK):
        if niri("outputs")[output]["logical"]:
            subprocess.run(["grim", "-c", "-t", "jpeg", "-o", output, RESULTS / f"{name}-{output}.jpg"], check=False)


def main():
    pathlib.Path("/pipes/dock").write_text("1\n", encoding="ascii")
    # The last session's is gone, or it would be taken for the new one.
    for old in pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).glob("niri.*.sock"):
        old.unlink()
    session = desktop.connect()
    if not session:
        return

    wait("the docked monitor is on", lambda: lit(DOCK) and niri("outputs")[DOCK]["logical"])
    wait("it has a sidebar, like the top screen", lambda: all("pond-sidebar" in layers(name) for name in (TOP, DOCK)))
    wait("the keyboard is on the bottom screen", lambda: "pond-deck" in layers(BOTTOM))
    wait("and nowhere else", lambda: not any("pond-deck" in layers(name) for name in (TOP, DOCK)), 1)
    time.sleep(3)
    do("focus-monitor", TOP)
    opens("on the top screen when that one is in use", TOP)
    do("focus-monitor", DOCK)
    opens("on the docked monitor when that one is in use", DOCK)
    do("focus-monitor", BOTTOM)
    opens("but not on the bottom screen", TOP)
    picture("dock-1-open")

    do("focus-monitor", DOCK)
    time.sleep(1)
    # The top screen has two windows, and this would be the first of them.
    touch("bottom", *desktop.line(0, 2))
    wait("the strip shows the windows of the monitor in use", lambda: niri("focused-window")["id"] in on(DOCK), 1)
    touch("bottom", *desktop.CLOSE)
    wait("the Close key closes the window of the monitor in use", lambda: not on(DOCK) and len(on(TOP)) == 2, 10)
    do("focus-monitor", DOCK)
    opens("another window opens there", DOCK)

    wait("both screens can be turned off", lambda: screen("bottom", "off") and screen("top", "off"), 5)
    wait("only the monitor is lit", lambda: lit(DOCK) and not lit(TOP) and not lit(BOTTOM), 5)
    time.sleep(3)
    wait("no on-screen keyboard comes instead", lambda: not any({"pond-top-keyboard", "pond-deck"} & set(layers(name)) for name in (TOP, BOTTOM, DOCK)), 1)
    wait("and on again", lambda: screen("top", "on") and screen("bottom", "on"), 5)

    # What niri does when the lid closes. It only knows the Thor's own screens by their names.
    for name in (BOTTOM, TOP):
        subprocess.run(["niri", "msg", "output", name, "off"], check=False)
    wait("with the lid closed, all windows are on the monitor", lambda: len(on(DOCK)) == 3, 10)
    wait("with the sidebar", lambda: "pond-sidebar" in layers(DOCK), 5)
    time.sleep(3)
    wait("and nothing of the bottom screen's", lambda: not {"pond-top-keyboard", "pond-deck", "pond-deck-edge"} & set(layers(DOCK)), 1)
    shell("deck", "open")
    wait("the apps open over it", lambda: "pond-palette" in layers(DOCK), 5)
    picture("dock-2-closed")
    shell("deck", "close")
    opens("a new app opens there too", DOCK)

    for name in (BOTTOM, TOP):
        subprocess.run(["niri", "msg", "output", name, "on"], check=False)
    wait("with the lid open again, the windows go back", lambda: len(on(TOP)) == 2 and len(on(DOCK)) == 2, 10)
    wait("and the keyboard is back", lambda: "pond-deck" in layers(BOTTOM), 10)
    picture("dock-3-open-again")
    subprocess.run(["systemctl", "--user", "stop", "graphical-session.target"], check=False)
    wait("the session ends", lambda: session.poll() is not None)


if __name__ == "__main__":
    main()
    sys.exit(f"{len(desktop.failures)} checks failed" if desktop.failures else 0)
