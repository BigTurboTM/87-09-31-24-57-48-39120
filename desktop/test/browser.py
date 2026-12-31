#!/usr/bin/python3 -I
"""Use Helium by touch, with our keyboard and with the gamepad. Runs after desktop.py."""

import http.server
import json
import os
import pathlib
import subprocess
import sys
import threading
import time

sys.path.insert(0, "/test")
import desktop  # noqa: E402
from desktop import HOME, KEYS, RESULTS, TOP, ayn, layers, pad, touch, wait, windows  # noqa: E402

PAGE = b"""<!doctype html><meta name=viewport content="width=device-width"><title>start</title>
<style>body{margin:0;height:4000px;background:#fff}#t,#f{position:fixed;top:0;width:50%;height:45%;box-sizing:border-box}
#t{left:0}#f{right:0;background:#ddd}a{position:fixed;top:55%;left:0;width:50%;height:25%;font-size:28px}</style>
<textarea id=t></textarea><input type=file id=f><a href="/second">A link</a>
<button id=b style="position:fixed;top:55%;right:0;width:50%;height:15%">Save</button>
<script>const s=()=>{document.title=`${location.pathname} ${scrollY>0?'down':'up'} [${t.value}]`};
onscroll=t.oninput=onpageshow=s;s();
f.onchange=()=>{document.title='chosen '+f.files[0].name};
b.onclick=async()=>{const file=await (await showSaveFilePicker({suggestedName:'Kiwi.txt'})).createWritable();
await file.write('kiwi');await file.close();document.title='saved'}</script>"""
loads = []
PROFILE = HOME / ".config/net.imput.helium/Default/Preferences"
# On the page, as parts of the top screen.
TABS, FIRST_TAB, SECOND_TAB = (0.206, 0.063), (0.324, 0.3), (0.584, 0.3)
CLOSE_FIRST, CLOSE_SECOND = (0.422, 0.17), (0.682, 0.17)
USE_DEFAULTS, SETTINGS, MENU = (0.375, 0.619), (0.442, 0.904), (0.961, 0.067)
# The switch between the kinds of tabs. The chosen one is wider.
SHOW_NORMAL, SHOW_INCOGNITO, NEW_INCOGNITO = (0.852, 0.904), (0.938, 0.904), (0.926, 0.904)
EXTENSIONS, FIRST_EXTENSION = (0.51, 0.904), (0.302, 0.904)
FIELD, FILE, LINK, SAVE = (0.35, 0.35), (0.75, 0.35), (0.3, 0.68), (0.75, 0.65)


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)
        loads.append(self.path)

    def log_message(self, *args):
        pass


def browser():
    return next((w for w in windows() if w["app_id"] == "helium" and not w["layout"]["is_behind_tab"]), None)


def places():
    """How many windows Helium has, and on how many places."""
    layouts = [w["layout"] for w in windows() if w["app_id"] == "helium"]
    return len(layouts), sum(not layout["is_behind_tab"] for layout in layouts)


def title():
    return (browser() or {}).get("title") or ""


def key(letter):
    touch("bottom", *KEYS[letter])


def picture(name, output=TOP):
    time.sleep(1)
    subprocess.run(["grim", "-c", "-t", "jpeg", "-o", output, RESULTS / f"{name}.jpg"], check=False)


def color(x, y):
    """The color at a place in logical units on the top screen."""
    raw = subprocess.run(["grim", "-t", "ppm", "-s", "1", "-g", f"{x},{y} 1x1", "-"], capture_output=True, check=True).stdout
    return tuple(raw[-3:])


def main():
    # The last session's is gone, or it would be taken for the new one.
    for old in pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).glob("niri.*.sock"):
        old.unlink()
    session = desktop.connect()
    if not session:
        return
    wait("the shell", lambda: "pond-sidebar" in layers(TOP))
    time.sleep(4)
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8123), Page).serve_forever, daemon=True).start()

    # As any program opens a link.
    subprocess.run(["niri", "msg", "action", "spawn", "--", "xdg-open", "http://127.0.0.1:8123/"], check=True, stdout=subprocess.DEVNULL)
    if not wait("a link opens in Helium", lambda: "/ up" in title(), 60):
        return
    time.sleep(4)
    picture("browser-1-first")
    # Its own setup comes once, in a tab behind this one, and asks to agree to its terms.
    print("      the window:", browser()["layout"], flush=True)
    picture("browser-2-page")
    bars = [color(px, 12) for px in range(170, 840, 6)]
    see_through = [c for c in bars if max(c) < 120 and c != (26, 29, 28)]
    wait(f"the wallpaper shows through its bars ({len(see_through)} of {len(bars)} places, such as {see_through[:3]})",
         lambda: len(see_through) > len(bars) / 4, 1)
    wait("but not through the page", lambda: color(700, 400) == (255, 255, 255), 2)

    # Its setup is the second tab.
    touch("top", *TABS, pause=2)
    wait("the tab button opens the grid of tabs", lambda: title().startswith("Tabs"), 5)
    picture("browser-3-tabs")
    empty = color(735, 150)
    wait(f"which is see-through ({empty})", lambda: max(empty) < 120 and empty != (26, 29, 28), 1)
    touch("top", *SECOND_TAB, pause=2)
    wait("the grid of tabs goes to another tab", lambda: "Setup" in title(), 5)
    picture("browser-12-setup")
    wait("Helium's setup is grey", lambda: color(700, 420) == (28, 28, 30), 2)
    touch("top", *USE_DEFAULTS, pause=2)
    wait("and done after its first page", lambda: title().startswith("Tabs"), 5)
    touch("top", *SETTINGS, pause=3)
    picture("browser-13-settings")
    wait("its settings are grey too", lambda: "Settings" in title() and color(165, 420) == (28, 28, 30), 5)
    touch("top", *TABS, pause=2)
    touch("top", *FIRST_TAB, pause=2)
    wait("and back", lambda: "/ up" in title(), 5)

    # The menu used to be cut off at the screen's end.
    touch("top", *MENU, pause=1.5)
    picture("browser-14-menu")
    wait("the three dots open a menu that fits", lambda: max(color(760, 250)) < 120 and min(color(760, 450)) > 200, 3)
    touch("top", 0.3, 0.9, pause=1)
    wait("and a tap beside it closes it", lambda: min(color(760, 250)) > 200, 5)

    # Helium's own ad blocker is the first.
    touch("top", *TABS, pause=2)
    touch("top", *EXTENSIONS, pause=2)
    picture("browser-10-extensions")
    touch("top", *FIRST_EXTENSION, pause=2)
    wait("an extension opens over the page", lambda: "/ up" in title() and max(color(570, 300)) < 120, 5)
    picture("browser-11-extension")
    touch("top", 0.3, 0.9, pause=1)
    wait("and a tap beside it closes it", lambda: min(color(570, 300)) > 200, 5)

    touch("top", *TABS, pause=2)
    touch("top", *SHOW_INCOGNITO, pause=3)
    wait("incognito tabs have a window in the same place", lambda: places() == (2, 1) and title().startswith("Tabs"), 5)
    touch("top", *NEW_INCOGNITO, pause=2)
    wait("another tap opens an incognito tab", lambda: "Incognito" in title(), 5)
    touch("top", *TABS, pause=2)
    touch("top", *NEW_INCOGNITO, pause=2)
    touch("top", *TABS, pause=2)
    picture("browser-7-incognito")
    touch("top", *SECOND_TAB, pause=2)
    wait("and one more, in the same window", lambda: "Incognito" in title() and places() == (2, 1), 5)
    touch("top", *TABS, pause=2)
    touch("top", *SHOW_NORMAL, pause=2)
    picture("browser-8-normal")
    touch("top", *FIRST_TAB, pause=2)
    wait("the switch goes back to the normal tabs", lambda: "/ up" in title() and places() == (2, 1), 5)
    touch("top", *TABS, pause=2)
    touch("top", *SHOW_INCOGNITO, pause=2)
    touch("top", *CLOSE_FIRST, pause=1)
    picture("browser-15-undo")
    # "Undo" is in the middle of where the tab was.
    touch("top", *FIRST_TAB, pause=1)
    wait("a closed tab leaves an Undo", lambda: title().startswith("Tabs"), 1)
    touch("top", *FIRST_TAB, pause=2)
    wait("which brings it back", lambda: "Incognito" in title(), 5)
    touch("top", *TABS, pause=2)
    touch("top", *CLOSE_FIRST, pause=0.5)
    touch("top", *CLOSE_SECOND, pause=0.5)
    picture("browser-9-no-incognito")
    touch("top", *SHOW_NORMAL, pause=2)
    touch("top", *FIRST_TAB, pause=2)
    wait("without incognito tabs, their window is gone", lambda: "/ up" in title() and places() == (1, 1), 5)

    touch("top", *FIELD, pause=1.2)
    for letter in "etu":
        key(letter)
    wait("our keyboard types in a text field", lambda: "[etu]" in title(), 5)
    ayn()
    touch("top", *FIELD, pause=1.2)
    key("a")
    wait("and comes back over the action center", lambda: "[etua]" in title(), 5)

    touch("top", *LINK, pause=2)
    wait("a tap opens a link", lambda: title().startswith("/second"), 5)
    button, stick = 1, 3
    pad(button, 0x116, 1)
    wait("Back goes to the page before", lambda: title().startswith("/ "), 5)
    touch("top", 0.5, 0.35, pause=0.5)
    pad(stick, 4, 1200, 0.6)
    wait("the right stick scrolls", lambda: " down " in title(), 5)
    pad(stick, 4, -1200, 1.5)
    wait("and back up", lambda: " up " in title(), 5)

    before = len(loads)
    touch("top", 0.8, 0.5, 0.8, 0.9, 0.5, pause=2)
    wait("a swipe down at the top loads the page again", lambda: len(loads) > before, 5)
    touch("top", *LINK, pause=2)
    touch("top", 0.35, 0.85, 0.95, 0.85, 0.4, pause=2)
    wait("a swipe to the right goes to the page before", lambda: title().startswith("/ "), 5)

    # In our own window, see choose_files() in desktop.py for the places. Letters search the folder.
    for folder in (HOME, *(item for item in HOME.iterdir() if item.is_dir() and not item.name.startswith("."))):
        (folder / "zest.txt").write_text("x\n")
    touch("top", *FILE, pause=1)
    wait("a page asks for a file in our window", lambda: "pond-files" in layers(TOP), 20)
    time.sleep(1)
    for letter in "zes":
        key(letter)
    picture("browser-5-open")
    touch("top", 560 / 853, 122 / 480)
    wait("a tap chooses it", lambda: "zest.txt" in title(), 10)
    wait("and the window closes", lambda: "pond-files" not in layers(TOP), 5)
    touch("top", *SAVE, pause=1)
    wait("a page asks where to save in our window", lambda: "pond-files" in layers(TOP), 20)
    time.sleep(1)
    picture("browser-6-save")
    touch("top", 700 / 853, 72 / 480)
    wait("a tap saves it", lambda: "saved" in title(), 10)
    wait("and the file is there", lambda: any(path.read_text() == "kiwi" for path in HOME.rglob("Kiwi.txt")), 5)
    picture("browser-4-used")

    settings = json.loads(PROFILE.read_text())["helium"]["browser"]
    wait("it keeps our settings", lambda: settings["layout"] == 2 and settings["show_avatar_button"] is False, 1)
    subprocess.run(["systemctl", "--user", "stop", "graphical-session.target"], check=False)
    wait("the session ends", lambda: session.poll() is not None)


if __name__ == "__main__":
    main()
    sys.exit(f"{len(desktop.failures)} checks failed" if desktop.failures else 0)
