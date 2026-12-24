#!/usr/bin/python3 -I
"""Check which screen Armada's Plasma desktops treat as the main one.

KWin runs with two screens of its own, the first being the bottom one, as on
the Thor. No Plasma shell is needed: KWin decides where windows open.
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

RESULTS = pathlib.Path("/results")
CONFIG = pathlib.Path(os.environ["HOME"]) / ".config"
LAYOUT = CONFIG / "kwinoutputconfig.json"
BEFORE_KWIN = "/usr/libexec/thor/plasma-screens"
# What programs that KWin starts get, such as where its X11 is.
SESSION = pathlib.Path("/tmp/plasma-session")
BOTTOM, TOP = "Virtual-0", "Virtual-1"
ASK = """
print("ASKED " + JSON.stringify({
    order: workspace.screenOrder.map(s => s.name),
    active: workspace.activeScreen.name,
    windows: workspace.windowList().filter(w => w.normalWindow).map(w => [w.caption, w.output.name]),
}));
"""
USE_BOTTOM = f"""
workspace.sendClientToScreen(workspace.activeWindow, workspace.screens.find(s => s.name === "{BOTTOM}"));
"""
failures = []


def check(what, ok, found):
    print(f"{'ok   ' if ok else 'FAIL '} {what}{'' if ok else f': {found}'}", flush=True)
    if not ok:
        failures.append(what)


class KWin:
    running = None

    def __init__(self, name, prepare=True):
        self.log = RESULTS / f"kwin-{name}.log"
        env = os.environ | {"ARMADA_DEVICE_ENV": "/run/plasma-device-env", "LIBGL_ALWAYS_SOFTWARE": "1",
                            "QT_LOGGING_RULES": "kwin_scripting.debug=true;js.debug=true",
                            "QT_FORCE_STDERR_LOGGING": "1", "XDG_CURRENT_DESKTOP": "KDE"}
        if prepare and os.path.exists(BEFORE_KWIN):
            subprocess.run([BEFORE_KWIN], env=env, check=True)
        SESSION.unlink(missing_ok=True)
        self.process = subprocess.Popen(
            ["kwin_wayland", "--virtual", "--output-count", "2", "--width", "1280", "--height", "720",
             "--socket", "plasma-test", "--no-lockscreen", "--xwayland", f"sh -c 'env -0 >{SESSION}'"],
            env=env, stdout=self.log.open("w"), stderr=subprocess.STDOUT)
        self.programs = []
        self.asked = 0
        KWin.running = self
        time.sleep(6)
        self.session = dict(word.split("=", 1) for word in SESSION.read_text().split("\0") if "=" in word)
        print(f"      {name}: X11 is {self.session.get('DISPLAY')}", flush=True)

    def scripting(self, *args):
        return subprocess.run(["busctl", "--user", "call", "org.kde.KWin", *args],
                              check=True, capture_output=True, text=True, timeout=10).stdout

    def run(self, script):
        self.asked += 1
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(script)
        os.chmod(f.name, 0o644)
        number = self.scripting("/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss",
                                f.name, f"test{self.asked}").split()[1]
        self.scripting(f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
        time.sleep(1)

    def ask(self):
        self.run(ASK)
        answers = [line.split("ASKED ", 1)[1] for line in self.log.read_text().splitlines() if "ASKED " in line]
        return json.loads(answers[-1])

    def open(self, title, backend):
        env = self.session | {"GDK_BACKEND": backend}
        self.programs.append(subprocess.Popen(["zenity", "--info", f"--title={title}", "--text=test"], env=env,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(3)
        return dict(self.ask()["windows"]).get(title)

    def x11_screens(self):
        try:
            done = subprocess.run(["/test/monitors.py"], env=self.session, capture_output=True, text=True,
                                  check=False, timeout=20)
        except subprocess.TimeoutExpired:
            return ["no answer"]
        return done.stdout.split("\n") if done.returncode == 0 else [done.stderr]

    def stop(self):
        KWin.running = None
        for process in [*self.programs, self.process]:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()


def main():
    LAYOUT.unlink(missing_ok=True)
    # Without help KWin puts the first connector first, which is what we're fixing.
    kwin = KWin("untouched", prepare=False)
    order = kwin.ask()["order"]
    check("the bottom screen comes first in KWin's own layout", order == [BOTTOM, TOP], order)
    kwin.stop()

    kwin = KWin("fixed")
    order = kwin.ask()["order"]
    check("the top screen is Plasma's main screen", order == [TOP, BOTTOM], order)
    screens = kwin.x11_screens()
    check("X11 games see the top screen as the main one", screens[0].startswith(f"{TOP} primary"), screens)

    kwin.open("first", "wayland")
    for backend in ("wayland", "x11"):
        # As after a tap on the keyboard there.
        kwin.run(USE_BOTTOM)
        active = kwin.ask()["active"]
        check("the bottom screen is in use", active == BOTTOM, active)
        where = kwin.open(f"{backend} window", backend)
        check(f"a new {backend} window opens on the top screen", where == TOP, where)

    kwin.stop()

    # Turned off in the settings. This also shows that the checks above can fail.
    settings = CONFIG / "kwinrc"
    with settings.open("a", encoding="utf-8") as f:
        f.write("\n[Plugins]\nthor-top-screenEnabled=false\n")
    kwin = KWin("off")
    kwin.open("first", "wayland")
    kwin.run(USE_BOTTOM)
    where = kwin.open("second", "wayland")
    check("with our script off, a new window opens on the bottom one", where == BOTTOM, where)
    kwin.stop()


try:
    main()
finally:
    if KWin.running:
        KWin.running.stop()
    for log in sorted(RESULTS.glob("kwin-*.log")) if failures or sys.exc_info()[0] else []:
        print(f"--- {log.name}", *log.read_text().splitlines()[-25:], sep="\n", flush=True)
    print(f"plasma: {len(failures)} failed", flush=True)
sys.exit(bool(failures))
