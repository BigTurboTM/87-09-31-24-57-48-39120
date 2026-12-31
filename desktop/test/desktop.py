#!/usr/bin/python3 -I
"""Start the Pond desktop as SDDM would and use it by touch."""

import base64
import json
import os
import pathlib
import pwd
import struct
import subprocess
import sys
import time
import zipfile

from PyQt6.QtGui import QImage

RESULTS = pathlib.Path("/results")
HOME = pathlib.Path(os.environ["HOME"])
CONFIG = HOME / ".config/niri"
CHOICES = HOME / ".config/pond-interface/bottom-screen.json"
ENV = dict(line.split("=", 1) for line in pathlib.Path("/run/test.env").read_text().split("\n") if line)
TOP, BOTTOM = ENV["TEST_TOP"], ENV["TEST_BOTTOM"]
SCREENS = [TOP, BOTTOM]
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
    explain(seconds)
    return None


def explain(seconds):
    """What niri said and what the screens show, in the log itself."""
    if not (RESULTS / "events").exists() or len(failures) > 6:
        return
    since = time.time() - seconds - 3
    fields = [line for line in (RESULTS / "events").read_text().splitlines() if "TextFieldChanged" in line][-12:]
    print("      text fields:", *(f"{float(line.split()[0]) - time.time():.1f} {'true' in line}" for line in fields), sep=" | ", flush=True)
    for line in (RESULTS / "events").read_text().splitlines():
        when, event = line.split(" ", 1)
        if float(when) > since:
            print(f"      {float(when) - time.time():.2f} {event[:260]}", flush=True)
    subprocess.run(["journalctl", "--user", "-t", "pond-shell", "--since", f"@{since:.0f}", "--no-pager", "-o", "cat"], check=False)
    for output in SCREENS:
        log_picture(output)


def log_picture(output):
    shot = subprocess.run(["grim", "-c", "-s", "0.6", "-t", "jpeg", "-q", "40", "-o", output, "-"], capture_output=True, check=False)
    # Nothing once the desktop is gone.
    print(f"PICTURE {output} {base64.b64encode(shot.stdout).decode()}", flush=True)


def picture(name):
    time.sleep(1.5)
    shown = {output: layers(output) for output in (TOP, BOTTOM)}
    print(f"      {name}: {shown}, windows: {[w['app_id'] for w in windows()]}", flush=True)
    for screen, output in (("top", TOP), ("bottom", BOTTOM)):
        subprocess.run(["grim", "-c", "-t", "jpeg", "-q", "88", "-o", output, RESULTS / f"{name}-{screen}.jpg"], check=False)


def snap(name, output):
    """A picture right now."""
    subprocess.run(["grim", "-t", "jpeg", "-q", "88", "-o", output, RESULTS / f"{name}.jpg"], check=False)


def touch(screen, x0, y0, x1=None, y1=None, seconds=0.08, fingers=1, pause=0.6):
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"{screen} {x0} {y0} {x0 if x1 is None else x1} {y0 if y1 is None else y1} {seconds} {fingers}\n")
    time.sleep(seconds + pause)


ROWS = ("qwertyuiop", 0.442, 0.06), ("asdfghjkl", 0.598, 0.113), ("zxcvbnm", 0.753, 0.205)
KEYS = {letter: (x + 0.0978 * i, y) for row, y, x in ROWS for i, letter in enumerate(row)} | {" ": (0.59, 0.909)}
# The first of the three suggestions on the strip.
SUGGESTION = (0.26, 0.055)
APPS, CLOSE = (0.928, 0.188), (0.928, 0.3)


def line(at, count):
    """The middle of a window's line on the strip, which is 496 wide like the screen."""
    return (78 + 340 * (at + 0.5) / count) / 496, 0.055


def type_fast(text, apart, held, interval=8):
    """Type with two thumbs, the next key going down before the last one is up if held is longer than apart."""
    taps, down = [], 0
    for i, letter in enumerate(text):
        x, y = KEYS[letter]
        taps.append(f"{x:.4f},{y},{down:.1f},{down + held:.1f}")
        # Thumbs aren't regular.
        down += apart * (0.7, 1.2, 0.9, 1.3)[i % 4]
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"type {interval} {' '.join(taps)}\n")
    time.sleep(down / 1000 + 1.5)


def mouse(*moves):
    for dx, dy in moves:
        with open("/pipes/touch", "w", encoding="ascii") as pipe:
            pipe.write(f"mouse {dx} {dy}\n")
        time.sleep(1)


def rest(seconds):
    """Rest a finger on the trackpad, and go on after half a second."""
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"rest {seconds}\n")
    time.sleep(0.5)


def pad(kind, code, value, seconds=0.1):
    """Hold something on the controller."""
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"pad {kind} {code} {value} {seconds}\n")
    time.sleep(seconds + 0.4)


def ayn(key="ayn"):
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"{key}\n")
    time.sleep(2)


def combo(first, second):
    """Hold one of the controller's buttons and press another."""
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"combo {first} {second}\n")
    time.sleep(0.8)


def lit(output):
    """Whether the kernel drives this panel."""
    return next(pathlib.Path("/sys/class/drm").glob(f"card*-{output}/enabled")).read_text().strip() == "enabled"


def screen(*args):
    env = os.environ | {"ARMADA_DEVICE_ENV": "/test/device-env"}
    done = subprocess.run(["thor-screen", *args], env=env, capture_output=True, text=True, check=False)
    return done.returncode == 0 and (done.stdout.strip() or True)


def lid_screens(state):
    env = os.environ | {"ARMADA_DEVICE_ENV": "/test/device-env", "THOR_HEADPHONES_DIR": os.environ["XDG_RUNTIME_DIR"]}
    subprocess.run(["/usr/libexec/thor/lid-screens", state], env=env, check=False)


def layers(output):
    return {layer["namespace"]: layer["layer"] for layer in niri("layers") if layer["output"] == output}


def windows():
    return niri("windows")


def shell(*args):
    subprocess.run(["qs", "-c", "pond-shell", "ipc", "call", *args], check=False,
                   env=os.environ | {"XDG_CONFIG_DIRS": "/usr/share/pond-interface/xdg:/etc/xdg"})


def sidebar():
    """A finger slides the sidebar away, and the window in use gets the whole screen."""
    size = lambda: next(w for w in windows() if w["is_focused"])["layout"]["tile_size"]
    slide = lambda x0, x1, y=240, seconds=0.25: touch("top", x0 / 853, y / 480, x1 / 853, y / 480, seconds)
    beside, whole = [687, 456], [853, 480]
    # With the thin edge around a window, and rounded to pixels.
    is_size = lambda want: all(abs(a - b) <= 1 for a, b in zip(size(), want))
    wait("a window has the place beside the sidebar", lambda: is_size(beside), 5)
    slide(130, 100, 60, 0.5)
    time.sleep(1)
    wait("a short slow swipe leaves the sidebar there", lambda: is_size(beside), 1)
    slide(130, 10, 60)
    wait("swiping the sidebar away gives a window the whole screen", lambda: is_size(whole), 5)
    snap("5-whole", TOP)
    time.sleep(3)
    picture("5-whole-later")
    niri("action", "focus-column-left")
    wait("the next one has it too", lambda: is_size(whole), 5)
    slide(300, 420)
    time.sleep(1)
    wait("a swipe in the middle belongs to the window", lambda: is_size(whole), 1)
    slide(12, 130)
    wait("a swipe from the left edge brings the sidebar back", lambda: is_size(beside), 5)
    picture("5-beside")
    # An app's picture is under the finger here.
    slide(110, 10, 104)
    wait("it can be swiped away by its apps too", lambda: is_size(whole), 5)
    slide(4, 130)
    wait("and comes back", lambda: is_size(beside), 5)
    touch("top", 127 / 853, 452 / 480)
    wait("its button hides it as well", lambda: is_size(whole), 5)
    time.sleep(3)
    slide(20, 140)
    wait("and it comes back after that", lambda: is_size(beside), 5)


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
    # The shell only notices changes to a file that was there when it started.
    CHOICES.parent.mkdir(exist_ok=True)
    CHOICES.write_text("{}")


def start():
    env = os.environ | {
        "ARMADA_DEVICE_ENV": "/test/device-env", "SHELL": "/bin/bash",
        "LIBSEAT_BACKEND": "seatd", "NIRI_ALLOW_SOFTWARE_EGL": "1", "LIBGL_ALWAYS_SOFTWARE": "1",
    }
    log = open(RESULTS / "session.log", "w", encoding="utf-8")
    return subprocess.Popen(["/usr/libexec/thor/pond-session"], env=env, stdout=log, stderr=log)


def pin(keys):
    """On the bottom screen, where digits take the place of the letters. "<" is Bksp and "." is Enter."""
    for key in keys:
        row, column = divmod("123456789<0.".index(key), 3)
        touch("bottom", 0.174 + 0.326 * column, 0.443 + 0.1555 * row)


def first_setup():
    """The first start asks for a name and a PIN before anything else."""
    # In the layout of the top screen, 853 x 480.
    def tap(x, y):
        touch("top", x / 853, y / 480)

    def step():
        return subprocess.run(["qs", "-c", "pond-shell", "ipc", "call", "account", "step"],
                              env=os.environ | {"XDG_CONFIG_DIRS": "/usr/share/pond-interface/xdg"},
                              capture_output=True, text=True, check=False).stdout.strip()

    # The buttons are in the middle: one, or two of them.
    only, second = (426, 435), (470, 435)
    wait("the first start opens the setup", lambda: layers(TOP).get("pond-setup") == "Overlay")
    if step() == "network":
        picture("0-network")
        tap(*only)
    wait("it asks for a name", lambda: step() == "name", 5)
    type_fast("alex", 250, 60)
    # Close to the upper edge of the field, before the first letter.
    tap(283, 182)
    type_fast("b", 250, 60)
    picture("0-name")
    tap(*second)
    wait("and then for a PIN", lambda: step() == "pin", 10)
    pin("129<05")
    picture("0-pin")
    pin(".")
    wait("twice", lambda: step() == "again", 5)
    pin("1204.")
    wait("two different ones don't count", lambda: step() == "pin", 5)
    pin("1205.1205.")
    wait("the PIN is saved", lambda: step() == "" and pathlib.Path("/var/lib/thor/pin").exists(), 15)
    wait("the name too, with a letter where the field was tapped",
         lambda: pwd.getpwnam("armada").pw_gecos.lower() == "balex", 1)
    wait("then the desktop is there", lambda: "pond-setup" not in layers(TOP), 5)


def questions():
    """Programs ask in our dialog, and the system for the PIN."""
    def tap(x, y):
        touch("top", x / 853, y / 480)

    def says(what):
        return subprocess.run(["qs", "-c", "pond-shell", "ipc", "call", "ask", what],
                              env=os.environ | {"XDG_CONFIG_DIRS": "/usr/share/pond-interface/xdg"},
                              capture_output=True, text=True, check=False).stdout.strip()

    def program(*args):
        return subprocess.Popen(args, stdout=subprocess.PIPE, text=True, env=os.environ | {"SUDO_ASKPASS": "/usr/libexec/thor/askpass"})

    def asked(what, kind, *args):
        started = program(*args)
        wait(what, lambda: says("kind") == kind and layers(TOP).get("pond-ask") == "Overlay", 10)
        # The first moment doesn't count.
        time.sleep(0.6)
        return started

    def ends(what, started, code, said=""):
        wait(what, lambda: started.poll() == code, 10)
        if started.poll() is None:
            started.kill()
        wait("and says so", lambda: started.stdout.read().strip() == said, 1)

    left, right, alone = (354, 272), (498, 272), (426, 288)
    question = asked("zenity asks in our dialog", "question", "zenity", "--question", "--title", "Close all tabs?",
                     "--text", "4 tabs are open.", "--ok-label", "Close tabs", "--cancel-label", "Cancel")
    picture("1-question")
    tap(*right)
    ends("the white button is yes", question, 0)
    question = asked("kdialog too", "question", "kdialog", "--title", "Delete Notes 1.txt?", "--warningcontinuecancel", "It can't be undone.")
    tap(*left)
    ends("the other one is no", question, 2)
    question = asked("a program can end", "question", "zenity", "--question", "--text", "Really?")
    question.kill()
    wait("which takes its question away", lambda: "pond-ask" not in layers(TOP), 5)
    question = asked("it can ask for a text", "text", "zenity", "--entry", "--text", "Pick a name")
    type_fast("save", 250, 60)
    # The Enter key.
    touch("bottom", 0.924, 0.909)
    wait("the text arrives", lambda: question.poll() == 0 and question.stdout.read().strip().lower() == "save", 5)

    allow = ["gdbus", "call", "--session", "--dest", "org.freedesktop.impl.portal.desktop.thor_questions",
             "--object-path", "/org/freedesktop/portal/desktop", "--method", "org.freedesktop.impl.portal.Access.AccessDialog",
             "/org/freedesktop/portal/desktop/request/1", "app", "", "Turn on the microphone?", "An app wants to use it.", "", "{}"]
    question = asked("apps ask for the microphone there", "question", *allow)
    picture("1-portal")
    tap(*right)
    ends("and may use it", question, 0, "(uint32 0, @a{sv} {})")

    # Something that only an administrator may do. As on the Thor, it has to belong to the
    # user's session, which this test itself doesn't.
    administrator = ["systemd-run", "--user", "-q", "--pipe", "--wait", "pkexec", "/usr/bin/echo", "done"]
    question = asked("the system asks for the PIN", "pin", *administrator)
    pin("12")
    wait("and names what asks", lambda: says("text") == "echo", 1)
    picture("1-pin")
    pin("34.")
    wait("a wrong one doesn't count", lambda: says("title") == "Wrong PIN", 10)
    pin("1205.")
    ends("the right one does", question, 0, "done")
    wait("then the prompt is gone", lambda: "pond-ask" not in layers(TOP), 5)
    question = asked("it asks again the next time", "pin", *administrator)
    tap(*alone)
    ends("it can be canceled", question, 126)
    asked("a program in a terminal asks for the PIN", "pin", "niri", "msg", "action", "spawn", "--", "kitty", "pkexec", "/usr/bin/true")
    wait("and is named after its window", lambda: says("text") == "Terminal", 1)
    picture("1-pin-terminal")
    tap(*alone)
    wait("the terminal closes", lambda: not windows(), 10)

    screen("bottom", "off")
    wait("the bottom screen is off", lambda: not lit(BOTTOM), 10)
    question = asked("sudo asks for the PIN too", "pin", "/usr/libexec/thor/askpass", "PIN: ")
    picture("1-pin-top")
    for digit in "1205":
        row, column = divmod("123456789 0".index(digit), 3)
        tap(343 + 84 * column, 182 + 54 * row)
    tap(498, 400)
    ends("the top screen has the digits then", question, 0, "1205")
    question = asked("a text can be asked for there too", "text", "zenity", "--entry", "--title", "Name", "--text", "Pick a name for the save.")
    tap(426, 245)
    wait("a tap on the field opens the small keyboard", lambda: "pond-top-keyboard" in layers(TOP), 5)
    time.sleep(0.5)
    # Its A.
    tap(497, 340)
    picture("1-text-top")
    tap(303, 300)
    wait("the question is beside it", lambda: question.poll() == 0 and question.stdout.read().strip().lower() == "a", 5)
    wait("and the keyboard goes too", lambda: "pond-top-keyboard" not in layers(TOP), 5)
    screen("bottom", "on")
    wait("the keyboard is back", lambda: lit(BOTTOM) and layers(BOTTOM).get("pond-deck") == "Top", 10)
    time.sleep(2)


def reflection():
    """The keys show the light of the top screen, also of the last thing that changed there."""
    page = ["qs", "-p", "/test/page.qml"]
    window = lambda: [w for w in windows() if w["title"] == "Page"]
    subprocess.run(["niri", "msg", "action", "spawn", "--", "env", f"TEST_TOP={TOP}", *page], check=False, stdout=subprocess.DEVNULL)
    wait("a page fills the top screen", window, 30)
    time.sleep(3)

    def light():
        """The average color of the trackpad, which shows the reflection clearly."""
        shot = subprocess.run(["grim", "-s", "0.1", "-t", "ppm", "-o", BOTTOM, "-"], capture_output=True, check=True).stdout
        size, pixels = shot.split(b"\n", 3)[1], shot.split(b"\n", 3)[3]
        width, height = map(int, size.split())
        middle = [pixels[3 * (y * width + x):][:3] for y in range(height // 25, height // 6)
                  for x in range(width // 3, width * 2 // 3)]
        return [sum(pixel[i] for pixel in middle) / len(middle) for i in range(3)]

    took = []
    for color, strong, weak in (("#e02020", 0, 2), ("#2020e0", 2, 0)) * 4:
        subprocess.run([*page, "ipc", "call", "page", "paint", color], check=False)
        start = time.monotonic()
        while (now := light())[strong] < 2.5 * now[weak] and time.monotonic() < start + 4:
            time.sleep(0.02)
        took.append(time.monotonic() - start)
        # Nothing moves until the next one.
        time.sleep(1)
    print(f"      seconds until the light of a new color: {[round(t, 2) for t in took]}", flush=True)
    picture("9-reflection")
    wait("the keys reflect every change of the top screen", lambda: max(took) < 2, 1)
    subprocess.run(["niri", "msg", "action", "close-window", "--id", str(window()[0]["id"])], check=False)
    wait("the page closes", lambda: not window(), 10)


def screenshots():
    """Back and R1 take a picture of both screens, and a tap keeps one of them."""
    folder = HOME / "Pictures/Screenshots"
    back, bumper = 0x116, 0x137
    both, top, bottom = (1920, 2160), (1920, 1080), (1240, 1080)

    def files():
        return sorted(folder.glob("*.png"), key=lambda path: path.stat().st_mtime)

    def size(data):
        return struct.unpack(">II", data[16:24])

    def card():
        return any("pond-screenshot" in layers(output) for output in (TOP, BOTTOM))

    # Its rows on the top screen, which is 853 x 480.
    def choose(row):
        touch("top", 1 - 70 / 853, 1 - (12 + 10 + 18 + 38 * (2 - row)) / 480)

    combo(back, bumper)
    if not wait("holding Back and pressing R1 saves a picture", files, 15):
        return
    shot = files()[0]
    wait("it has both screens with all their pixels", lambda: size(shot.read_bytes()) == both, 1)
    wait("its card shows on the top screen", lambda: "pond-screenshot" in layers(TOP), 10)
    picture("4-screenshot")
    for row, what, expected in ((1, "the top", top), (2, "the bottom", bottom), (0, "both", both)):
        choose(row)
        wait(f"a tap keeps {what}", lambda e=expected: size(shot.read_bytes()) == e, 10)
        if row == 2:
            picture("4-screenshot-bottom")
    pasted = lambda: subprocess.run(["wl-paste", "--type", "image/png"], capture_output=True, timeout=5, check=True).stdout
    wait("it can be pasted", lambda: pasted() == shot.read_bytes(), 5)
    combo(back, bumper)
    wait("another one is a new file", lambda: len(files()) == 2, 15)
    # Where the first one's card had a white button.
    corner = QImage(str(files()[-1])).pixelColor(round((853 - 120) * 2.25), round((480 - 116) * 2.25))
    wait("without the card of the first one", lambda: corner.lightness() < 200, 1)
    wait("its card leaves by itself", lambda: not card(), 20)
    screen("bottom", "off")
    combo(back, bumper)
    wait("with the bottom screen off, it has only the top one",
         lambda: len(files()) == 3 and size(files()[-1].read_bytes()) == top, 15)
    screen("bottom", "on")
    wait("and that card leaves too", lambda: not card(), 20)
    wait("the bottom screen is back", lambda: layers(BOTTOM).get("pond-deck") == "Top", 10)


def login():
    """The login screen, as SDDM's own test mode shows it, and the startup picture."""
    greeter = subprocess.Popen(["sddm-greeter-qt6", "--test-mode", "--theme", "/usr/share/sddm/themes/thor"],
                               env=os.environ | {"LIBGL_ALWAYS_SOFTWARE": "1"},
                               stdout=open(RESULTS / "login.log", "w", encoding="utf-8"), stderr=subprocess.STDOUT)
    window = lambda: [w for w in windows() if w["pid"] == greeter.pid]
    if wait("the login screen opens", window, 30):
        # It opens a window for each screen, and each then fills its screen by itself.
        full = lambda: next((w for w in window() if w["layout"]["window_size"] == [853, 480]), None)
        if one := wait("it fills the top screen", full, 20):
            subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(one["id"])], check=False)
        time.sleep(3)
        # 1, 2, delete, 0
        for x, y in ((342, 159), (427, 159), (511, 321), (427, 321)):
            touch("top", x / 853, y / 480)

        def dots():
            shot = subprocess.run(["grim", "-t", "png", "-o", TOP, "-"], capture_output=True, check=True).stdout
            image = QImage.fromData(shot)
            return [image.pixelColor(round((387.7 + 26 * n) * 2.25), round(111 * 2.25)).lightness() > 200 for n in range(4)]

        wait("its digits work by touch", lambda: dots() == [True, True, False, False], 5)
        picture("9-login")
    greeter.terminate()
    wait("the login screen closes", lambda: not window(), 10)
    status = RESULTS / "splash-status"
    status.write_text("Installing the update. Leave the Thor on.\n", encoding="utf-8")
    out = RESULTS / "startup.ppm"
    subprocess.run(["/usr/libexec/armada/armada-splash", "--backend", "ppm", "--width", "1920", "--height", "1080",
                    "--status", status, "--font", "/usr/share/armada/splash/font.ttf", "--out", out], check=False)
    startup = QImage(str(out))
    startup.save(str(RESULTS / "9-startup.jpg"))
    out.unlink(missing_ok=True)
    wait("the startup picture has the ribbon", lambda: startup.width() == 1920 and startup.pixelColor(1900, 1060).lightness() > 50, 1)


def updates():
    """An update is announced, and Settings leads to it."""
    root, tools = HOME / "update-root", HOME / "update-tools"
    image = pathlib.Path("/usr/share/thor/image").read_text().strip()
    system = {"booted": {"version": "v1", "image": f"{image}:stable"}, "staged": None}
    for path, text in ((root / "usr/lib/armada/armada_tools.py", f"def privileged_request(action):\n    return {system}\n"),
                       (root / "usr/lib/armada/version", "v1\n"), (root / "usr/share/thor/image", image),
                       (tools / "skopeo", "#!/bin/sh\necho v2\n")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (tools / "skopeo").chmod(0o755)
    timer = ["systemctl", "--user", "is-active", "--quiet", "thor-update-check.timer"]
    wait("the desktop looks for updates once a day", lambda: subprocess.run(timer, check=False).returncode == 0, 1)
    env = os.environ | {"THOR_ROOT": str(root), "PATH": f"{tools}:{os.environ['PATH']}"}
    subprocess.run(["thor-update", "background"], env=env, check=False)
    wait("an update is announced", lambda: "pond-island" in layers(TOP), 5)
    time.sleep(1.5)
    touch("top", 0.5, 0.02)
    wait("a tap on it opens Settings", lambda: f"pond-settings-{TOP}" in layers(TOP), 5)
    picture("7-update")
    shell("settings", "open", "system")
    picture("7-update-badge")
    shell("settings", "close")
    wait("and they close", lambda: f"pond-settings-{TOP}" not in layers(TOP), 10)


def in_window(x, y):
    """A place in a window beside the sidebar."""
    return (154 + x) / 853, (12 + y) / 480


def extract(app):
    """The one button of an archive's window."""
    count = lambda: [w["app_id"] for w in windows()].count(app)
    touch("top", *in_window(60, 30))
    wait("Extract asks for a folder", lambda: count() == 2, 5)
    picture("8-extract")
    size = next(w for w in windows() if w["is_focused"])["layout"]["window_size"]
    wait(f"its window fits the screen: {size}", lambda: size[0] <= 853 and size[1] <= 480, 1)
    subprocess.run(["niri", "msg", "action", "close-window"], check=False)
    wait("and closes", lambda: count() == 1, 5)


def own_panels():
    """Settings ask before they close all apps, and what a finger taps is large enough."""
    tap = lambda x, y: touch("top", x / 853, y / 480)
    asking = lambda: "pond-ask" in layers(TOP)
    settings = lambda: f"pond-settings-{TOP}" in layers(TOP)
    shell("settings", "open", "mouse")
    time.sleep(1)
    file = CONFIG / "cfg/input.kdl"
    before = file.read_text().count("natural-scroll")
    # On its name, not on the switch.
    tap(441, 333)
    wait("a tap on a row changes its switch", lambda: file.read_text().count("natural-scroll") != before, 5)
    tap(441, 333)
    wait("and once more changes it back", lambda: file.read_text().count("natural-scroll") == before, 5)
    picture("8-mouse")
    for name, x in (("Restart", 293), ("Shut down", 341)):
        tap(x, 387)
        wait(f"{name} asks first, as apps are open", asking, 5)
        time.sleep(0.6)
        picture(f"8-{name.split()[0].lower()}")
        # Cancel.
        tap(354, 272)
        wait("and Cancel goes back to the settings", lambda: not asking() and settings(), 5)
    shell("settings", "close")
    wait("the settings close", lambda: not settings(), 10)
    tap(60, 35)
    wait("the clock opens the calendar", lambda: f"pond-calendar-{TOP}" in layers(TOP), 5)
    tap(354, 33)
    picture("8-calendar-month-before")
    tap(600, 400)
    wait("a tap beside it closes it", lambda: f"pond-calendar-{TOP}" not in layers(TOP), 5)


def open_files():
    """Apps without an icon still open their files."""
    (HOME / "note.txt").write_text("hello\n")
    with zipfile.ZipFile(HOME / "files.zip", "w") as archive:
        archive.writestr("note.txt", "hello\n")
    subprocess.run(["grim", "-o", TOP, HOME / "picture.png"], check=True)
    for name, app in (("files.zip", "org.kde.ark"), ("picture.png", "org.kde.gwenview"), ("note.txt", "org.kde.kwrite")):
        subprocess.run(["niri", "msg", "action", "spawn", "--", "kde-open", str(HOME / name)],
                       check=False, stdout=subprocess.DEVNULL)
        wait(f"{name} opens in {app}", lambda a=app: a in [w["app_id"] for w in windows()], 40)
        picture(f"8-{app.rsplit('.', 1)[1]}")
        wait("it fits beside the sidebar", lambda a=app: next(w for w in windows() if w["app_id"] == a)["layout"]["window_size"][0] <= 687, 3)
        if app == "org.kde.ark":
            extract(app)
    subprocess.run(["niri", "msg", "action", "spawn", "--", "dolphin", str(HOME)], check=False)
    wait("a folder opens in the file manager", lambda: "org.kde.dolphin" in [w["app_id"] for w in windows()], 40)
    time.sleep(3)
    picture("8-files")
    # The blur needs this desktop, so its look can't be checked before.
    log_picture(TOP)
    # The places at its side, near the edge of a row too: Files once crashed there.
    shown = lambda: next((w["title"] for w in windows() if w["app_id"] == "org.kde.dolphin"), "")
    for place, spot in (("Downloads", 0.278), ("Trash", 0.716), ("Home", 0.162), ("Pictures", 0.35)):
        touch("top", 0.288, spot)
        wait(f"a tap on {place} opens it", lambda p=place: shown().startswith(p), 5)
    picture("8-files-place")
    touch("top", *in_window(657, 30))
    picture("8-files-menu")
    touch("top", *in_window(560, 76))
    asking = lambda: [w["app_id"] for w in windows()].count("org.kde.dolphin") == 2
    wait("the menu's first line makes a folder", asking, 5)
    subprocess.run(["niri", "msg", "action", "close-window"], check=False)
    wait("and that can be cancelled", lambda: not asking(), 5)
    touch("top", *in_window(569, 30))
    picture("8-files-select")
    touch("top", *in_window(569, 30))
    unused = [name for name in ("Desktop", "Public", "Templates") if (HOME / name).exists()]
    wait(f"a new home has no folders that nothing uses: {unused}", lambda: not unused, 1)


def choose_files():
    """Programs ask for files in our own window, whichever toolkit they use."""
    fruit = HOME / "Fruit"
    fruit.mkdir()
    (fruit / "Basket").mkdir()
    for age, name in enumerate(("Apple.txt", "Pear.txt", "Plum.txt")):
        (fruit / name).write_text("x\n")
        os.utime(fruit / name, (time.time() - 60 * (age + 1),) * 2)
    out = RESULTS / "chosen"
    key = lambda code: pad(1, code, 1)
    enter, escape, up, down, back = 0x130, 0x131, 0x220, 0x221, 0x116

    def ask(*command):
        out.unlink(missing_ok=True)
        subprocess.run(["niri", "msg", "action", "spawn", "--", "sh", "-c", f'"$@" >{out}.new; echo "exit $?" >>{out}.new; mv {out}.new {out}', "ask", *command],
                       check=False, stdout=subprocess.DEVNULL)
        shown = wait(f"{command[0]} asks in our window", lambda: "pond-files" in layers(TOP), 20)
        time.sleep(1)
        return shown

    def answer(what, *lines):
        wait(what, lambda: out.exists() and out.read_text().split("\n")[:-1] == list(lines), 10)
        if out.exists():
            print("      it got", out.read_text().split("\n"), flush=True)
        wait("the window closes", lambda: "pond-files" not in layers(TOP), 5)
        time.sleep(0.5)

    # In units of the top screen. Rows are 44 apart, folders first.
    tap = lambda x, y: touch("top", x / 853, y / 480)
    row = lambda n: (560, 122 + 44 * n)

    # By touch, also with a thumb on the trackpad.
    ask("kdialog", "--getopenfilename", str(fruit))
    picture("9-choose")
    rest(3)
    tap(*row(2))
    answer("a tap chooses a file", str(fruit / "Pear.txt"), "exit 0")
    time.sleep(2)

    # Several, with the controller: the first press only shows where it is.
    ask("kdialog", "--getopenfilename", str(fruit), "--multiple", "--separate-output")
    for code in (down, down, enter, down, down, enter):
        key(code)
    picture("9-several")
    for code in (up, up, up, up, enter):
        key(code)
    answer("the controller chooses several files", str(fruit / "Apple.txt"), str(fruit / "Plum.txt"), "exit 0")

    # Another name from our keyboard, in a folder below.
    ask("kdialog", "--getsavefilename", str(fruit / "Fig.txt"))
    tap(560, 122 + 48)
    tap(560, 122)
    type_fast("kiwi", 160, 60)
    picture("9-save")
    tap(700, 72)
    answer("a file can be saved", str(fruit / "Basket/kiwi.txt"), "exit 0")

    # A name that is taken.
    ask("kdialog", "--getsavefilename", str(fruit / "Plum.txt"))
    tap(700, 72)
    picture("9-replace")
    key(back)
    key(escape)
    answer("Back and B leave without an answer", "exit 1")
    ask("kdialog", "--getexistingdirectory", str(fruit))
    tap(*row(0))
    tap(700, 72)
    answer("a folder can be chosen", str(fruit / "Basket"), "exit 0")
    # GTK 4.
    ask("zenity", "--file-selection")
    key(back)
    answer("zenity hears that nothing was chosen", "exit 1")


def game_keyboard():
    """Game Mode's keyboard, started by Armada's service, on Xwayland like there.

    gamescope needs a real graphics chip, so the top screen stands in for it.
    """
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    seen, display = RESULTS / "game-keyboard", HOME / "display"
    service = "armada-bottom-screen.service"
    control = ["systemctl", "--user"]
    subprocess.run(["niri", "msg", "action", "spawn", "--", "sh", "-c", f"echo $DISPLAY >{display}"],
                   check=True, stdout=subprocess.DEVNULL)
    wait("there is an X11 display", lambda: display.read_text().strip() if display.exists() else None)
    subprocess.run([*control, "mask", "--runtime", "armada-bottom-gamescope.service"], check=False)
    (runtime / "armada-bottom-env").write_text(f"DISPLAY={display.read_text()}")
    before = len(windows())
    subprocess.run([*control, "start", service], check=False)
    if not wait("Game Mode's keyboard opens", lambda: len(windows()) > before, 30):
        subprocess.run([*control, "status", "--no-pager", "-l", service], check=False)
        return
    wait("the system sees a keyboard and a mouse", lambda: {"device keyboard KEYBOARD", "device trackpad MOUSE"}
         <= set(seen.read_text().splitlines()), 10)
    # gamescope always shows it like that.
    def shown():
        return next((w["id"] for w in windows() if w["title"] == "Keyboard"), None)

    keyboard = shown()
    subprocess.run(["niri", "msg", "action", "fullscreen-window", "--id", str(keyboard)], check=False)
    wait("it fills the screen", lambda: next(w for w in windows() if w["id"] == keyboard)["layout"]["window_size"] == [853, 480], 5)
    wait("Android games on the top screen keep the controller",
         lambda: not (runtime / "armada-bottom-screen-active").exists(), 1)
    picture("10-game-keyboard")

    def sent(what, expected, *touches):
        at = len(seen.read_text())
        for args, more in touches:
            touch("top", *args, **more)
        if not wait(what, lambda: expected(seen.read_text()[at:].splitlines()), 5):
            print(f"      it sent {seen.read_text()[at:].splitlines()}", flush=True)

    def key(code):
        return [f"keyboard {code} 1", f"keyboard {code} 0"]

    letter_e, letter_r, shift, left, wheel = 18, 19, 42, 272, 8
    sent("a key is typed", lambda got: got == key(letter_e), (KEYS["e"], {}))
    sent("Shift applies to one letter", lambda got: got[:2] == [f"keyboard {shift} 1", f"keyboard {letter_e} 1"]
         and sorted(got) == sorted(key(shift) + key(letter_e)),
         ((0.083, 0.753), {}), (KEYS["e"], {}))
    sent("two keys at once are both typed", lambda got: sorted(got) == sorted(key(letter_e) + key(letter_r)),
         (KEYS["e"], {"fingers": 2}))
    sent("the trackpad moves the mouse", lambda got: got and all(line.split()[:2] in (["trackpad", "0"], ["trackpad", "1"]) for line in got),
         ((0.4, 0.1, 0.5, 0.12, 0.2), {}))
    time.sleep(1)
    sent("a tap clicks", lambda got: got == [f"trackpad {left} 1", f"trackpad {left} 0"], ((0.5, 0.1), {}))
    sent("two fingers scroll", lambda got: any(line.startswith(f"trackpad {wheel} ") for line in got),
         ((0.4, 0.04, 0.4, 0.2, 0.2), {"fingers": 2}))

    # Through InputPlumber, like the real button. The desktop's own action center opens too.
    ayn("aynkey")
    picture("10-game-center")
    sent("the AYN button puts the action center in place of the letters", lambda got: not got, (KEYS["e"], {}))
    # Named like what Steam starts games with.
    game = subprocess.Popen(["bash", "-c", "exec -a 'reaper SteamLaunch AppId=1' sleep 600"])
    time.sleep(1)
    # Desktop Mode, and then Cancel. Without the question, the session would end here.
    touch("top", 0.83, 0.9)
    time.sleep(0.6)
    picture("10-game-question")
    touch("top", 0.27, 0.87)
    picture("10-game-question-cancelled")
    wait("Desktop Mode asks first while a game runs, and Cancel stays", lambda: game.poll() is None and shown(), 1)
    game.kill()
    game.wait()
    time.sleep(1)
    bottom_tile = (0.5, 0.9)
    touch("top", *bottom_tile)
    wait("which turns the bottom screen off", lambda: not shown(), 5)
    ayn("aynkey")
    keyboard = wait("the AYN button turns it on again", shown, 5)
    subprocess.run(["niri", "msg", "action", "fullscreen-window", "--id", str(keyboard)], check=False)
    time.sleep(1)
    sent("with the action center", lambda got: not got, (KEYS["e"], {}))
    ayn("aynkey")
    sent("and the next time, the letters are back", lambda got: got == key(letter_e), (KEYS["e"], {}))
    shell("deck", "close")
    subprocess.run([*control, "stop", service], check=False)
    wait("they are gone when Game Mode ends", lambda: {"gone keyboard", "gone trackpad"} <= set(seen.read_text().splitlines()), 10)
    wait("nothing was lost", lambda: " dropped " not in seen.read_text(), 1)


def strip(focused):
    """The windows of the current row, on the bottom screen's strip."""
    row = sorted((w["layout"]["pos_in_scrolling_layout"][0], w["id"]) for w in windows() if not w["is_floating"])
    ids = [number for _, number in row]
    in_use = lambda: niri("focused-window")["id"]
    # The suggestions are gone by then.
    time.sleep(3)
    snap("4-strip", BOTTOM)
    touch("bottom", *line(0, len(ids)))
    wait("tapping a line on the strip goes to its window", lambda: in_use() == ids[0], 5)
    time.sleep(1)
    (x, y), (after, _) = line(0, len(ids)), line(1, len(ids))
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"bottom {x} {y} {x + 0.7 * (after - x)} {y} 4 1\n")
    time.sleep(3)
    # The pictures can take longer than the finger stays down.
    wait("the focus stays while a finger slides on it", lambda: in_use() == ids[0], 1)
    for screen, output in (("top", TOP), ("bottom", BOTTOM)):
        snap(f"4-sliding-{screen}", output)
    wait("and goes to the nearest window as it lifts", lambda: in_use() == ids[1], 8)
    time.sleep(1)
    touch("bottom", x, y, x + 0.2 * (after - x), y, 1.5)
    wait("a short slow slide changes nothing", lambda: in_use() == ids[1], 1)
    touch("bottom", 0.2, y, 0.8, y, 0.5)
    wait("a long one goes to the last window and not further", lambda: in_use() == ids[-1], 5)
    touch("bottom", *line(ids.index(focused), len(ids)))
    wait("and a tap goes back", lambda: in_use() == focused, 5)
    time.sleep(1)


def connect():
    """Start the desktop, and talk to it from here on."""
    session = start()
    runtime = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
    socket = wait("niri starts", lambda: next(iter(runtime.glob("niri.*.sock")), None))
    if not socket:
        return None
    os.environ["NIRI_SOCKET"] = str(socket)
    os.environ["WAYLAND_DISPLAY"] = socket.name.split(".")[1]
    return session


def main():
    prepare()
    session = connect()
    if not session:
        return

    with open(RESULTS / "events", "w", encoding="utf-8") as events:
        subprocess.Popen(["sh", "-c", "niri msg -j event-stream | while read -r line; do echo \"$(date +%s.%N) $line\"; done"], stdout=events)

    wait("the top screen is upright", lambda: niri("outputs")[TOP]["logical"]["width"] == 853)
    wait("the bottom screen is upright", lambda: niri("outputs")[BOTTOM]["logical"]["width"] == 496)
    wait("the sidebar is on the top screen", lambda: "pond-sidebar" in layers(TOP))
    wait("the keyboard is on the bottom screen", lambda: layers(BOTTOM).get("pond-deck") == "Top")
    wait("the sidebar is only on the top screen", lambda: "pond-sidebar" not in layers(BOTTOM))
    first_setup()
    time.sleep(2)
    questions()
    picture("1-start")

    def playstation():
        return "Vendor=054c Product=0ce6" in pathlib.Path("/proc/bus/input/devices").read_text()

    wait("games get a PlayStation controller", playstation, 10)

    subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                    "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
                    "Steam", "0", "", "Download finished", "Ready to play", "[]", "{'urgency': <byte 0>}", "0"], check=False)
    wait("a notification comes down on the top screen", lambda: "pond-island" in layers(TOP), 5)
    picture("1-notification")
    wait("and leaves by itself", lambda: "pond-island" not in layers(TOP), 10)

    helper = subprocess.run(["python3", "/usr/share/pond-interface/shell/settings/system/control.py", "load"],
                            capture_output=True, text=True, check=False).stdout
    wait("the system settings can be read", lambda: "timezones" in json.loads(helper), 1)

    # The mouse goes to the bottom edge of the bottom screen, past the middle of the top one.
    mouse((-5000, -5000), (400, 0), (0, 5000), (0, -50))
    picture("2-mouse")
    palette = lambda: [output for output in (TOP, BOTTOM) if "pond-palette" in layers(output)]
    wait("the mouse is on the bottom screen", lambda: niri("output-under-cursor") == BOTTOM, 5)
    shell("deck", "toggle")
    wait("a key never opens the apps on the keyboard's screen", lambda: palette() == [TOP], 5)
    wait("and leaves the mouse there", lambda: niri("output-under-cursor") == BOTTOM, 1)
    shell("deck", "toggle")
    wait("and closes them", lambda: not palette(), 5)

    # Files, the first one. The first tap after using a mouse has to work.
    touch("bottom", *APPS)
    wait("a touch puts the mouse away", lambda: niri("output-under-cursor") is None, 1)
    picture("2-apps")
    wait("the Apps key opens them on its own screen", lambda: not palette(), 1)
    touch("bottom", 0.13, 0.54)
    wait("tapping an app opens it", lambda: len(windows()) == 1, 40)
    wait("it opens on the top screen", lambda: niri("focused-output")["name"] == TOP and windows()[0]["is_focused"])
    picture("2-opened")

    touch("bottom", *APPS)
    touch("bottom", 0.5, 0.434)
    for letter in "ter":
        touch("bottom", *KEYS[letter], pause=0.2)
    picture("2-search")
    touch("bottom", 0.913, 0.912)
    wait("typing an app's name finds it", lambda: "kitty" in [w["app_id"] for w in windows()], 40)
    subprocess.run(["pkill", "-x", "kitty"], check=False)
    wait("and it closes", lambda: len(windows()) == 1)

    # The last one also writes down what the mouse does.
    log = HOME / "typed"
    report = r"printf '\033[?1003h\033[?1006h'; stty raw -echo; "
    # Without a graphics chip, blurring what is behind kitty for every letter takes
    # so long that keys are let go late and repeat. Only the last kitty has its blur.
    plain = ("--class", "terminal", "-o", "background_opacity=1")
    for title in ("one", "two", "three"):
        subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty", *plain, "sh", "-c",
                        f"{report if title == 'three' else ''}cat > {log}-{title}"],
                       check=True, stdout=subprocess.DEVNULL)
        wait(f"terminal {title} opens", lambda n=len(windows()) + 1: len(windows()) >= n, 30)
    time.sleep(3)
    focused = niri("focused-window")
    log = HOME / "typed-three"

    def reported(what, check, *steps):
        """Do something on the bottom screen, and look at what the terminal got from it."""
        before = len(log.read_bytes())
        for step in steps:
            step()
        if not wait(what, lambda: check(log.read_bytes()[before:].decode()), 5):
            print(f"      it got {log.read_bytes()[before:].decode()!r}", flush=True)

    def tap(x, y, fingers=1):
        return lambda: touch("bottom", x, y, fingers=fingers)

    def swipe(x0, y0, x1, y1, seconds=0.2, fingers=1):
        return lambda: touch("bottom", x0, y0, x1, y1, seconds, fingers)

    e, t, u, a, h, space = (KEYS[letter] for letter in "etuah ")
    shift, ctrl, page = (0.083, 0.753), (0.19, 0.909), (0.074, 0.909)
    reported("its keys reach the window on the top screen", lambda got: got == "etu", tap(*e), tap(*t), tap(*u))
    reported("Shift applies to one letter", lambda got: got == "Aa", tap(*shift), tap(*a), tap(*a))
    reported("Ctrl makes a shortcut", lambda got: got == "\x05e", tap(*ctrl), tap(*e), tap(*e))
    reported("the second page has symbols", lambda got: got == "1[a", tap(*page), tap(*KEYS["q"]),
             tap(0.236, 0.598), tap(*page), tap(*a))
    reported("a swipe down on a letter types the symbol above it", lambda got: got == "3@",
             swipe(*e, e[0], e[1] + 0.12, 0.1), swipe(*a, a[0], a[1] + 0.12, 0.05))
    pangram = "the quick brown fox jumps over the lazy dog "
    # The last ones with a panel that is read slowly, like the Thor's.
    for apart, held, interval in ((130, 70, 8), (70, 100, 8), (45, 80, 8), (90, 62, 20), (70, 48, 20)):
        reported(f"fast typing: a key every {apart} ms for {held} ms, read every {interval} ms",
                 lambda got: got == pangram * 2, lambda: type_fast(pangram * 2, apart, held, interval))
    reported("double letters with two thumbs", lambda got: got == "balloon sleep little " * 2,
             lambda: type_fast("balloon sleep little " * 2, 70, 100))
    # Programs repeat it about 25 times a second until then.
    reported("a key whose finger doesn't move goes up by itself", lambda got: 1 < len(got) < 80 and set(got) == {"e"},
             lambda: touch("bottom", *e, seconds=6))
    # "teh" as a new word. It goes back over "eh ".
    reported("a word with a mistake can be fixed", lambda got: got == " teh \x7f\x7f\x7fhe ",
             tap(*space), tap(*t), tap(*e), tap(*h), tap(*space), tap(*SUGGESTION))
    # Until the next word is finished, the first place is for undoing the fix.
    reported("a word can be finished with a tap", lambda got: got == "keyboard ",
             *(tap(*KEYS[letter]) for letter in "keyb"), lambda: snap("3-word", BOTTOM), tap(0.5, SUGGESTION[1]))
    picture("3-keyboard")

    # xterm's mouse reports: ESC [ < what ; column ; row, then M for pressed and m for let go.
    move, left, right, drag = "\x1b[<35;", "\x1b[<0;", "\x1b[<2;", "\x1b[<32;"
    reported("the trackpad moves the mouse on the top screen", lambda got: move in got, swipe(0.5, 0.22, 0.6, 0.24))
    reported("a tap clicks", lambda got: got.count(left) == 2 and got.endswith("m"), tap(0.5, 0.22))
    reported("two fingers right-click", lambda got: right in got and left not in got, tap(0.4, 0.22, 2))
    reported("two fingers scroll", lambda got: "\x1b[<64;" in got or "\x1b[<65;" in got, swipe(0.4, 0.16, 0.4, 0.32, 0.2, 2))
    reported("a tap and a hold drag", lambda got: drag in got and got.endswith("m"),
             lambda: touch("bottom", 0.3, 0.22, pause=0.05), swipe(0.3, 0.22, 0.5, 0.24, 0.4))
    reported("a finger on the top screen clicks", lambda got: left in got and got.endswith("m"), lambda: touch("top", 0.6, 0.5))
    reported("also while a thumb rests on the trackpad", lambda got: left in got and got.endswith("m"),
             lambda: rest(2), lambda: touch("top", 0.6, 0.5), lambda: time.sleep(1.5))
    # Far past the bottom edge. How far a swipe goes depends on how fast the runner
    # is, so come back up in small steps until the click lands in the terminal.
    for _ in range(8):
        touch("bottom", 0.5, 0.15, 0.5, 0.32, 0.08)
    before, steps = len(log.read_bytes()), 0

    def clicked():
        nonlocal steps
        touch("bottom", 0.5, 0.22, pause=1.5)
        if left in log.read_bytes()[before:].decode():
            return True
        if steps < 4:
            steps += 1
            touch("bottom", 0.5, 0.27, 0.5, 0.17, 0.1)
        return False

    wait("the mouse stays on the top screen", clicked)
    print(f"      steps up from the edge: {steps}", flush=True)
    picture("4-trackpad")
    wait("the window keeps the focus",
         lambda: niri("focused-window")["id"] == focused["id"] and niri("focused-output")["name"] == TOP)
    strip(focused["id"])

    # InputPlumber gets these from the Thor's own controller, as its driver sends them.
    button, stick = 1, 3
    enter = lambda: pad(button, 0x130, 1)
    up, right_arrow = lambda: pad(button, 0x220, 1), lambda: pad(button, 0x223, 1)
    reported("the d-pad is the arrow keys", lambda got: got == "\x1b[A\x1b[C", up, right_arrow)
    reported("the lower button is Enter", lambda got: got == "\r", enter)
    # The driver names them by where they are: East is on the right, West on the left, North above.
    escape, top_button = lambda: pad(button, 0x131, 1), lambda: pad(button, 0x133, 1)
    l1, r1, select = lambda: pad(button, 0x136, 1), lambda: pad(button, 0x137, 1), lambda: pad(button, 0x13A, 1)
    home, back = lambda: pad(button, 0x13C, 1), lambda: pad(button, 0x116, 1)
    down = lambda: pad(button, 0x221, 1)
    reported("the right button is Escape", lambda got: got == "\x1b", escape)
    reported("the left button is Tab", lambda got: got == "\t", lambda: pad(button, 0x134, 1))
    reported("Back goes to the previous page", lambda got: got == "\x1b[1;3D", back)
    reported("the left stick moves the mouse", lambda got: move in got and left not in got, lambda: pad(stick, 0, -900, 0.15))
    reported("the right trigger clicks", lambda got: got.count(left) == 2 and got.endswith("m"), lambda: pad(stick, 5, 1408))
    reported("the left trigger right-clicks", lambda got: got.count(right) == 2 and left not in got, lambda: pad(stick, 2, 1408))

    touch("top", 0.5, 0.5)
    cursor = lambda: niri("output-under-cursor")
    wait("a touch on the top screen puts the mouse away", lambda: cursor() is None, 1)
    # Just past the dead zone, as a stick that drifts or a hand that shakes.
    for value in (160, 200):
        pad(stick, 0, value, 0.5)
        wait("a stick that hardly moves leaves it away", lambda: cursor() is None, 1)
    pad(stick, 0, 900, 0.3)
    wait("and one that is pushed brings it back", lambda: cursor() == TOP, 1)

    is_open = lambda: niri("overview-state")["is_open"]
    select()
    wait("Select opens the overview", is_open, 5)
    escape()
    wait("the right button closes it", lambda: not is_open(), 5)
    select()
    wait("and Select opens it again", is_open, 5)
    pad(button, 0x222, 1)
    enter()
    wait("the d-pad and Enter choose a window there",
         lambda: not is_open() and niri("focused-window")["id"] not in (None, focused["id"]), 5)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    home()
    wait("Home opens it too", is_open, 5)
    home()
    wait("and closes it", lambda: not is_open(), 5)
    r1()
    wait("R1 goes to the next window", lambda: niri("focused-window")["id"] != focused["id"], 5)
    l1()
    wait("L1 goes back to the one before", lambda: niri("focused-window")["id"] == focused["id"], 5)

    settings = lambda: any(name.startswith("pond-settings") for name in layers(TOP))
    shell("settings", "open", "system")
    wait("the settings open", settings, 5)
    time.sleep(1)
    down()
    picture("4-gamepad-settings")
    enter()
    # Enter takes the way through niri and Back doesn't, so while the machine is busy, Back can be first.
    time.sleep(1)
    back()
    time.sleep(1)
    wait("the d-pad and Enter went to a page in them, and Back only left that", settings, 1)
    back()
    wait("Back closes them", lambda: not settings(), 5)
    shell("settings", "open", "information")
    wait("the settings open", settings, 5)
    time.sleep(1)
    picture("4-controller-map")
    down()
    picture("4-about")
    up()
    time.sleep(0.5)
    picture("4-controller-map-again")
    down()
    enter()
    picture("4-factory-reset")
    back()
    time.sleep(1)
    wait("Back only closes the question about the factory reset", settings, 1)
    back()
    wait("and then the settings", lambda: not settings(), 5)
    # This container isn't an installed OS, so it is allowed to start but does nothing.
    reset = subprocess.run(["systemctl", "start", "--no-ask-password", "thor-factory-reset.service"],
                           capture_output=True, text=True, check=False)
    print(f"      {reset.stderr.strip()}", flush=True)
    wait("the desktop may start the factory reset", lambda: "Assertion failed" in reset.stderr, 1)

    before = {w["id"] for w in windows()}
    top_button()
    wait("the upper button opens the apps on the top screen", lambda: palette() == [TOP], 5)
    down()
    picture("4-gamepad-apps")
    up()
    enter()
    opened = wait("and Enter starts one", lambda: {w["id"] for w in windows()} - before, 40)
    time.sleep(2)
    pad(button, 0x13B, 1, 0.2)
    time.sleep(1)
    wait("a short press of Start does nothing", lambda: opened <= {w["id"] for w in windows()}, 1)
    pad(button, 0x13B, 1, 1)
    wait("holding it closes the window", lambda: not opened & {w["id"] for w in windows()}, 10)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    mouse((0, 5000))
    reported("the right stick scrolls the window with the focus, wherever the mouse is",
             lambda got: "\x1b[<65;" in got and "\x1b[<64;" not in got, lambda: pad(stick, 4, 1200, 0.3))
    reported("and back up", lambda got: "\x1b[<64;" in got and "\x1b[<65;" not in got, lambda: pad(stick, 4, -1200, 0.3))
    picture("4-gamepad")

    screenshots()
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)

    # A game is a program that has the controller open.
    # Its gyroscope and its touchpad are devices of their own.
    node = next(event.name for event in pathlib.Path("/sys/class/input").glob("event*")
                if (event / "device/id/product").read_text().strip() == "0ce6"
                and not (event / "device/name").read_text().strip().endswith((" Motion Sensors", " Touchpad")))
    with open(f"/dev/input/{node}", "rb") as opened:
        game = subprocess.Popen(["sleep", "1000"], stdin=opened)
    time.sleep(1)
    before = len(log.read_bytes())
    for step in (enter, up, lambda: pad(stick, 4, 1200, 0.3)):
        step()
    wait("a game has the controller for itself", lambda: len(log.read_bytes()) == before, 1)
    taken = len(list((HOME / "Pictures/Screenshots").glob("*.png")))
    combo(0x116, 0x137)
    wait("a screenshot works in a game", lambda: len(list((HOME / "Pictures/Screenshots").glob("*.png"))) > taken, 15)
    wait("and its card leaves", lambda: "pond-screenshot" not in layers(TOP), 20)
    web = HOME / "typed-web"
    subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty", "--class", "helium", "-o", "background_opacity=1",
                    "sh", "-c", f"stty raw -echo; cat > {web}"], check=True, stdout=subprocess.DEVNULL)
    wait("a browser opens", lambda: niri("focused-window")["app_id"] == "helium" and web.exists(), 30)
    time.sleep(1)
    enter()
    wait("the controller works in it all the same", lambda: web.read_bytes() == b"\r", 5)
    browser = niri("focused-window")["id"]
    subprocess.run(["niri", "msg", "action", "fullscreen-window", "--id", str(browser)], check=False)
    time.sleep(2)
    enter()
    wait("but not in a full-screen page that uses it", lambda: web.read_bytes() == b"\r", 1)
    # Asked to close, kitty would first ask about the program in it.
    subprocess.run(["pkill", "-f", "class helium"], check=False)
    game.kill()
    game.wait()
    wait("the browser closes", lambda: browser not in [w["id"] for w in windows()], 5)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    reported("after the game, the controller works again", lambda got: got == "\r", enter)

    # A stand-in for a full-screen Android app, which reads the controller itself.
    android = HOME / "typed-android"
    subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty", "--class", "waydroid.org.example.app", "-o", "background_opacity=1",
                    "sh", "-c", f"stty raw -echo; cat > {android}"], check=True, stdout=subprocess.DEVNULL)
    wait("an Android app opens", lambda: niri("focused-window")["app_id"] == "waydroid.org.example.app" and android.exists(), 30)
    app = niri("focused-window")["id"]
    subprocess.run(["niri", "msg", "action", "fullscreen-window", "--id", str(app)], check=False)
    time.sleep(1)

    def buttons(profile):
        """What android-windows does, with an Android to talk to."""
        subprocess.run(["sudo", "busctl", "call", "org.shadowblip.InputPlumber", "/org/shadowblip/InputPlumber/CompositeDevice0",
                        "org.shadowblip.Input.CompositeDevice", "LoadProfilePath", "s", profile], check=False)

    buttons("/usr/share/thor/android-buttons.yaml")
    enter()
    wait("a full-screen Android app has the controller for itself", lambda: not android.read_bytes(), 1)
    home()
    wait("but Home opens the overview over it", is_open, 5)
    back()
    wait("and Back closes that", lambda: not is_open(), 5)
    back()
    time.sleep(1)
    wait("Back goes to the app and types nothing else", lambda: not is_open() and not android.read_bytes(), 1)
    subprocess.run(["sudo", "/usr/libexec/thor/android-windows", "stopped"], check=False)
    subprocess.run(["pkill", "-f", "waydroid.org.example.app"], check=False)
    wait("it closes", lambda: app not in [w["id"] for w in windows()], 5)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    reported("after it, Back is the previous page again", lambda got: got == "\x1b[1;3D", back)

    reported("the Apps key brings the letters back too", lambda got: got == "e", tap(*APPS), tap(*APPS), tap(*e))

    def on_bottom():
        spaces = [w["id"] for w in niri("workspaces") if w["output"] == BOTTOM]
        return [w["id"] for w in windows() if w["workspace_id"] in spaces]

    def second():
        return [w for w in windows() if w["title"] == "Second" and w["id"] in on_bottom() and w["is_fullscreen"]]

    def two_screens(full):
        subprocess.run(["niri", "msg", "action", "spawn", "--", "env", f"FULL={full}", f"TEST_TOP={TOP}",
                        f"TEST_BOTTOM={BOTTOM}", "qs", "-p", "/test/two-screens.qml"], check=False)

    swipe_up = swipe(0.5, 0.995, 0.5, 0.7, 0.25)
    two_screens("1")
    wait("an app for both screens gets the bottom one", second, 30)
    time.sleep(4)
    wait("and keeps it", second, 1)
    picture("4-app-for-both")
    wait("behind it, the keyboard waits", lambda: layers(BOTTOM).get("pond-deck") == "Top", 1)
    ayn()
    wait("the AYN button shows the action center over it", lambda: layers(BOTTOM).get("pond-deck") == "Overlay", 3)
    ayn()
    wait("and puts it away", lambda: layers(BOTTOM).get("pond-deck") == "Top" and second(), 3)
    swipe_up()
    wait("a swipe up brings the keyboard over it", lambda: layers(BOTTOM).get("pond-deck") == "Overlay", 3)
    tap(*APPS)()
    picture("4-app-keyboard")
    swipe_up()
    wait("another one puts it away", lambda: layers(BOTTOM).get("pond-deck") == "Top" and second(), 3)
    CHOICES.write_text('{"org.quickshell": false}')
    wait("it can be kept from the bottom screen", lambda: not on_bottom(), 5)
    subprocess.run(["pkill", "-f", "two-screens.qml"], check=False)
    CHOICES.write_text('{"org.quickshell": true}')
    two_screens("")
    wait("one that opens two normal windows can get it too", second, 30)
    time.sleep(1)
    wait("with the first one in use", lambda: niri("focused-window")["title"] == "First", 3)
    subprocess.run(["pkill", "-f", "two-screens.qml"], check=False)
    wait("when it closes, the keyboard is back",
         lambda: "pond-deck-edge" not in layers(BOTTOM) and niri("focused-output")["name"] == TOP, 5)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    reported("and types", lambda got: got == "e", tap(*e))

    # niri starts the shell again when it's gone.
    x, y = KEYS["e"]
    with open("/pipes/touch", "w", encoding="ascii") as pipe:
        pipe.write(f"type 8 {x},{y},0,1500\n")
    time.sleep(1)
    subprocess.run(["pkill", "-KILL", "-x", "qs|quickshell"], check=False)

    def quiet():
        size = len(log.read_bytes())
        time.sleep(1)
        return len(log.read_bytes()) == size

    time.sleep(1)
    print(f"      the key still repeats without the shell: {not quiet()}", flush=True)
    wait("a key that was down when the shell crashed goes up", quiet)
    time.sleep(3)
    reported("and the keyboard is back", lambda got: got == "e", tap(*e))

    subprocess.run(["niri", "msg", "action", "move-window-to-monitor-down"], check=False)
    wait("a window moved to the bottom screen goes back", lambda: not on_bottom(), 5)
    wait("and keeps the focus", lambda: niri("focused-window")["id"] == focused["id"], 5)

    # Xwayland lists a screen that comes back later last.
    subprocess.run(["niri", "msg", "action", "spawn", "--", "sh", "-c",
                    f"/test/monitors.py >{HOME}/monitors.new 2>&1; mv {HOME}/monitors.new {HOME}/monitors"], check=False)
    monitors = HOME / "monitors"
    wait("X11 programs can ask for the screens", monitors.exists)
    print(f"      X11 screens: {monitors.read_text() if monitors.exists() else None}", flush=True)
    wait("X11 games see the top screen first", lambda: monitors.read_text().startswith(TOP), 1)

    # Closing and opening the lid, or a top screen that is late.
    subprocess.run(["niri", "msg", "output", TOP, "off"], check=False)
    wait("with the top screen off, windows are on the bottom one", lambda: len(on_bottom()) == len(windows()))
    wait("and the keyboard makes room for them", lambda: "pond-deck" not in layers(BOTTOM))
    subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty", "sleep", "1000"], check=False)
    wait("an app can start there", lambda: len(on_bottom()) == 5, 30)
    time.sleep(3)
    touch("bottom", 0.6, 0.3)
    wait("it gets a keyboard that opens for text", lambda: "pond-top-keyboard" in layers(BOTTOM))
    picture("4-one-screen")
    subprocess.run(["niri", "msg", "output", TOP, "on"], check=False)
    wait("once the top screen is back, all windows go there", lambda: len(windows()) == 5 and not on_bottom())
    wait("and the keyboard is back", lambda: layers(BOTTOM).get("pond-deck") == "Top" and "pond-top-keyboard" not in layers(BOTTOM))
    wait("the sidebar is back on top", lambda: "pond-sidebar" in layers(TOP) and "pond-sidebar" not in layers(BOTTOM))
    picture("4-both-again")
    subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty"], check=False)
    wait("a new terminal opens", lambda: len(windows()) == 6, 30)
    time.sleep(5)
    picture("4-new-terminal")
    subprocess.run(["niri", "msg", "action", "spawn", "--", "kitty", "sh", "-c",
                    f"sleep 3; stty size > {HOME}/terminal-size"], check=False)
    size = HOME / "terminal-size"
    wait("a terminal has room for the picture and its frame",
         lambda: size.exists() and (s := size.read_text().split()) and 23 <= int(s[0]) <= 25 and int(s[1]) >= 75, 20)
    print("      terminal:", size.read_text().strip(), "(rows, columns)")
    wait("and that terminal is gone", lambda: len(windows()) == 6, 10)
    # At its prompt, kitty closes without asking.
    subprocess.run(["niri", "msg", "action", "close-window"], check=False)
    wait("and closes without a question", lambda: len(windows()) == 5, 10)
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(1)
    reported("its keys still reach the top screen", lambda got: got == "e", tap(*e))
    reported("and so does the trackpad", lambda got: got.count(left) == 2, swipe(0.3, 0.22, 0.4, 0.24), tap(0.5, 0.22))

    # The AYN button, and turning each screen off.
    reported("the AYN button opens the action center in place of the letters", lambda got: got == "", ayn, tap(*e))
    reported("and closes it", lambda got: got == "e", ayn, tap(*e))
    reported("it opens again", lambda got: got == "", ayn, tap(*e))
    touch("top", 0.6, 0.3)
    reported("tapping a text field brings the letters back", lambda got: got == "e", tap(*e))
    reported("it opens after that too", lambda got: got == "", ayn, tap(*e))
    other = next(w["id"] for w in windows() if w["app_id"] == "terminal" and w["id"] != focused["id"])
    for number in (other, focused["id"]):
        subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(number)], check=False)
        time.sleep(1)
    reported("and so does a text field that gets the focus otherwise", lambda got: got == "e", tap(*e))
    top_tile, bottom_tile = (0.17, 0.89), (0.5, 0.89)
    wait("both screens are lit", lambda: lit(TOP) and lit(BOTTOM), 1)
    lid_screens("off")
    wait("both go dark in a closed lid", lambda: not lit(TOP) and not lit(BOTTOM), 3)
    touch("top", 0.6, 0.3)
    wait("and nothing wakes them", lambda: not lit(TOP) and not lit(BOTTOM), 1)
    lid_screens("on")
    wait("opening the lid does", lambda: lit(TOP) and lit(BOTTOM), 3)
    ayn()
    touch("bottom", *bottom_tile)
    wait("the bottom screen can be turned off there", lambda: screen("bottom") == "off", 5)
    wait("its panel is dark, the other one isn't", lambda: not lit(BOTTOM) and lit(TOP), 3)
    wait("the keyboard is gone with it", lambda: "pond-deck" not in layers(BOTTOM), 5)
    wait("the last screen stays on", lambda: not screen("top", "off") and lit(TOP), 1)
    reported("a dark screen can't be touched", lambda got: got == "", tap(*e), tap(*t))
    subprocess.run(["niri", "msg", "action", "move-window-to-monitor", BOTTOM], check=False)
    wait("windows don't stay on a dark screen", lambda: not on_bottom(), 5)
    subprocess.run(["niri", "msg", "action", "power-off-monitors"], check=False)
    wait("both go dark when idle", lambda: not lit(TOP) and not lit(BOTTOM), 3)
    touch("bottom", *e)
    wait("touching the one that is off wakes nothing", lambda: not lit(TOP) and not lit(BOTTOM), 1)
    touch("top", 0.6, 0.5)
    wait("only the other one comes back", lambda: lit(TOP) and not lit(BOTTOM), 3)
    # The small keyboard on the top screen. A terminal always has a text field in use.
    def small(x, y, left=453, top=220):
        """A place on it, at the lower right of the top screen, which is 853 x 480."""
        return (left + x) / 853, (top + y) / 480

    def on_top():
        return "pond-top-keyboard" in layers(TOP)

    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    time.sleep(3)
    wait("no keyboard covers the top screen by itself", lambda: not on_top(), 1)
    touch("top", 0.6, 0.2, 0.6, 0.4)
    time.sleep(1)
    wait("nor after a swipe", lambda: not on_top(), 1)
    touch("top", 0.6, 0.3)
    wait("a tap in a text field brings it", on_top, 5)
    time.sleep(2)
    wait("and it stays", on_top, 1)
    picture("4-top-keyboard")
    small_t, small_h, small_e, small_g = (small(*at) for at in ((171, 70), (228, 121), (95, 70), (190, 121)))
    reported("its keys type", lambda got: got == "the", *(lambda at=at: touch("top", *at) for at in (small_t, small_h, small_e)))
    reported("a swipe down types a symbol there too", lambda got: got == "*",
             lambda: touch("top", *small_g, small_g[0], small_g[1] + 24 / 480, 0.1))
    touch("top", *small(196, 6), *small(-220, 6), 0.4)
    time.sleep(1)
    moved = {"left": 8}
    reported("its handle moves it to the other side", lambda got: got == "t", lambda: touch("top", *small(171, 70, **moved)))
    picture("4-top-keyboard-left")
    touch("top", *small(372, 26, **moved))
    wait("its button puts it away", lambda: not on_top(), 5)
    time.sleep(2)
    wait("and it stays away", lambda: not on_top(), 1)
    # The last row below the open apps, in the sidebar.
    touch("top", 0.09, 0.325)
    wait("apps open over the top screen without the bottom one", lambda: "pond-palette" in layers(TOP), 5)
    picture("4-bottom-off")
    shell("deck", "close")
    wait("and close", lambda: "pond-palette" not in layers(TOP), 5)
    ayn()
    wait("the AYN button turns it back on", lambda: lit(BOTTOM) and screen("bottom") == "on", 5)
    time.sleep(3)
    reported("with the action center, though a text field was in use before", lambda got: got == "", tap(*e))
    touch("top", 0.09, 0.325)
    time.sleep(1)
    wait("tapping there opens the apps on the bottom screen when it is on", lambda: not palette(), 1)
    picture("4-list")
    ayn()
    wait("with the keyboard's place", lambda: layers(BOTTOM).get("pond-deck") == "Top" and "pond-deck" not in layers(TOP), 5)
    picture("4-ayn")
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(focused["id"])], check=False)
    reported("and shows the action center, not the letters", lambda got: got == "", tap(*e))
    touch("bottom", *top_tile)
    wait("the top screen can be turned off there", lambda: not lit(TOP) and lit(BOTTOM), 5)
    wait("its windows stay there", lambda: not on_bottom(), 1)
    reported("and can't be touched", lambda got: got == "", lambda: touch("top", 0.6, 0.5))
    picture("4-top-off")
    touch("bottom", *top_tile)
    wait("it can be turned on again", lambda: lit(TOP), 5)
    wait("a stuck one can be turned off and on", lambda: screen("fix", "auto"), 1)
    wait("both are lit after that", lambda: lit(TOP) and lit(BOTTOM), 5)
    screen("top", "off")
    subprocess.run(["pkill", "-STOP", "-x", "qs|quickshell"], check=False)
    ayn()
    wait("without the shell, the AYN button turns the top screen on", lambda: lit(TOP), 10)
    subprocess.run(["pkill", "-CONT", "-x", "qs|quickshell"], check=False)
    time.sleep(2)
    shell("deck", "close")
    reported("and everything works again", lambda got: got == "e", tap(*e))

    touch("top", 0.4, 0.995, 0.95, 0.985, 0.25)
    wait("swiping along the edge goes to another window", lambda: niri("focused-window")["id"] != focused["id"])
    picture("5-swiped")
    sidebar()
    touch("top", 0.5, 0.995, 0.5, 0.3, 0.25)
    wait("swiping up opens the overview", lambda: niri("overview-state")["is_open"])
    picture("6-overview")
    subprocess.run(["niri", "msg", "action", "close-overview"], check=False)

    dolphin = next(w["id"] for w in windows() if w["app_id"] == "org.kde.dolphin")
    subprocess.run(["niri", "msg", "action", "focus-window", "--id", str(dolphin)], check=False)
    time.sleep(2)
    touch("bottom", *CLOSE)
    wait("the Close key closes the app on the top screen", lambda: dolphin not in [w["id"] for w in windows()] and len(windows()) == 4, 10)

    # The Thor's kernel says how its screens are mounted. Here only pond-start turned them, which
    # niri forgets when Settings saves something, so write it down.
    display = CONFIG / "cfg/display.kdl"
    text = display.read_text()
    for name in (TOP, BOTTOM):
        turned = niri("outputs")[name]["logical"]["transform"]
        text = text.replace(f'output "{name}" {{\n', f'output "{name}" {{\n    transform "{turned}"\n')
    display.write_text(text)
    time.sleep(2)
    # The scale that the top screen starts with can be picked again after another one.
    for scale in ("2", "2.25"):
        answer = subprocess.run(["python3", "/usr/share/pond-interface/shell/settings/display/control.py", "scale", TOP, scale],
                                capture_output=True, text=True, check=False).stdout
        wait(f"the scale can be set to {scale}: {answer[:200] if 'error' in answer else 'no error'}",
             lambda: niri("outputs")[TOP]["logical"]["scale"] == float(scale), 5)
    updates()
    shell("settings", "open", "")
    picture("7-settings")
    for page in ("display", "bluetooth", "system", "information", "lock", "keybinds"):
        shell("settings", "open", page)
        picture(f"8-{page}")
    wait("the shell is still running", lambda: "pond-sidebar" in layers(TOP), 1)
    shell("settings", "close")
    wait("the settings close", lambda: f"pond-settings-{TOP}" not in layers(TOP), 10)

    own_panels()

    login()
    reflection()
    open_files()
    choose_files()
    game_keyboard()

    # steamos-manager leaves a desktop by stopping this target.
    subprocess.run(["systemctl", "--user", "stop", "graphical-session.target"], check=False)
    wait("leaving for Game Mode ends the session", lambda: session.poll() is not None)
    wait("and gives the controller back", lambda: not playstation(), 10)


if __name__ == "__main__":
    main()
    sys.exit(f"{len(failures)} checks failed" if failures else 0)
