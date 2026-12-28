"""Tests for running Android apps in the desktop."""

import json
import os
import runpy
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "rootfs/usr/bin/thor-android"
WINDOWS = REPO / "rootfs/usr/libexec/thor/android-windows"
SLEEP = REPO / "rootfs/usr/lib/systemd/system-sleep/46-thor-android"
PATCH = REPO / "build/patch-waydroid.py"


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def put(self, path, text, mode=0o644):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def wait(self, check, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if value := check():
                return value
            time.sleep(0.02)
        return self.fail("it never happened")


def window(number, app, size=(709, 480), focused=True, full=False):
    return {"id": number, "app_id": app, "is_focused": focused, "is_fullscreen": full,
            "layout": {"window_size": list(size)}}


class WindowsTest(Case):
    """With a fake Android that writes down what it is told, and a fake niri."""

    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.tasks = self.put("tasks", "  taskId=7: com.example.app/com.example.app.Main bounds=[0,0][9,9]\n"
                                       "  taskId=8: com.example.app2/com.example.app2.Main bounds=[0,0][9,9]\n")
        attach = self.put("attach", f"""#!/bin/bash
getprop() {{ [[ $1 == sys.boot_completed ]] && echo 1 || echo 2.25; }}
setprop() {{ echo "$*" >>{self.log}; }}
service() {{
    case "$3" in
        5) [[ -e {self.root}/copied ]] && echo "Result: Parcel(00000000 00000001 ffffffff)" || echo "Result: Parcel(00000000 00000000   '........')" ;;
        1) touch {self.root}/copied; echo "$*" >>{self.log} ;;
    esac
}}
cmd() {{
    case "$*" in
        "activity stack list") cat {self.tasks} ;;
        *) echo "$*" >>{self.log} ;;
    esac
}}
while read -r line; do eval "${{line/export PATH=*bin; /}}"; done
""", 0o755)
        (self.root / "user/1000").mkdir(parents=True)
        (self.root / "run").mkdir()
        self.server = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.server.close)
        self.server.bind(str(self.root / "user/1000/niri.wayland-1.5.sock"))
        self.server.listen()
        self.server.settimeout(10)
        process = subprocess.Popen([str(WINDOWS)], env={**os.environ, "THOR_ATTACH": str(attach),
                                   "THOR_ANDROID_DIR": str(self.root / "run"), "THOR_USERS_DIR": str(self.root / "user")})
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertEqual(self.asked(), b'"Outputs"\n')
        self.niri.sendall(json.dumps({"Ok": {"Outputs": {
            "DSI-1": {"logical": {"width": 496, "height": 432}}, "DP-1": {"logical": None},
            "DSI-2": {"logical": {"width": 853, "height": 480}}}}}).encode() + b"\n")
        self.assertEqual(self.asked(), b'"EventStream"\n')
        self.events = self.niri
        self.gamepad_withheld = self.root / "run/no-gamepad"

    def asked(self):
        self.niri = self.server.accept()[0]
        self.addCleanup(self.niri.close)
        return self.niri.recv(100)

    def send(self, kind, **what):
        self.events.sendall(json.dumps({kind: what}).encode() + b"\n")

    def done(self):
        return [line for line in self.log.read_text().splitlines() if "resize" in line]

    def test_apps_get_the_size_of_their_window(self):
        self.wait((self.root / "run/ready").exists)
        self.assertIn("settings put secure show_ime_with_hard_keyboard 0", self.log.read_text())
        self.send("WindowsChanged", windows=[window(1, "kitty")])
        self.send("WindowOpenedOrChanged", window=window(2, "waydroid.com.example.app"))
        self.wait(self.done)
        # Only its own task.
        self.assertEqual(self.done(), ["activity task resize 7 0 0 1595 1080"])
        # Growing step by step is one change, and staying the same is none.
        self.send("WindowLayoutsChanged", changes=[[2, {"window_size": [500, 480]}]])
        self.send("WindowLayoutsChanged", changes=[[2, {"window_size": [354, 480]}]])
        self.wait(lambda: len(self.done()) > 1)
        self.send("WindowFocusChanged", id=1)
        time.sleep(0.4)
        self.assertEqual(self.done()[1:], ["activity task resize 7 0 0 796 1080"])

    def test_the_clipboard_is_never_without_a_description(self):
        def described():
            return self.log.read_text().count("call clipboard 1 ")

        self.wait((self.root / "run/ready").exists)
        self.assertEqual(described(), 1)
        self.send("WindowsChanged", windows=[window(1, "kitty"), window(2, "waydroid.com.example.app", focused=False)])
        self.send("WindowFocusChanged", id=2)
        self.wait(self.done)
        self.assertEqual(described(), 1)
        # An app cleared it.
        (self.root / "copied").unlink()
        self.send("WindowFocusChanged", id=1)
        self.wait(lambda: described() == 2)

    def test_android_gets_the_larger_screen(self):
        self.assertIn("persist.waydroid.width 853\npersist.waydroid.height 480\n", self.log.read_text())

    def test_waits_for_the_task(self):
        tasks = self.tasks.read_text()
        self.tasks.write_text("")
        self.send("WindowOpenedOrChanged", window=window(2, "waydroid.com.example.app"))
        time.sleep(0.5)
        self.assertEqual(self.done(), [])
        self.tasks.write_text(tasks)
        self.wait(self.done)

    def test_an_app_that_starts_over_keeps_its_size(self):
        for size, full, action in (((339, 480), False, {"SetWindowWidth": {"id": 9, "change": {"SetFixed": 339}}}),
                                   ((853, 480), True, {"FullscreenWindow": {"id": 9}})):
            self.send("WindowsChanged", windows=[window(2, "waydroid.com.example.app", size, full=full)])
            self.send("WindowClosed", id=2)
            self.send("WindowOpenedOrChanged", window=window(9, "waydroid.com.example.app"))
            self.assertEqual(json.loads(self.asked()), {"Action": action})
            self.niri.sendall(b'{"Ok":"Handled"}\n')
            self.send("WindowsChanged", windows=[])

    def test_other_windows_never_reach_android(self):
        for app in ("waydroid.InputMethod", "waydroid.a.b;reboot", "com.example.app", None):
            self.send("WindowOpenedOrChanged", window=window(3, app))
        self.send("WorkspacesChanged", workspaces=[])
        time.sleep(0.5)
        self.assertEqual(self.done(), [])

    def test_full_screen_apps_get_the_controller(self):
        self.send("WindowOpenedOrChanged", window=window(2, "waydroid.com.example.app"))
        self.wait(self.gamepad_withheld.exists)
        self.send("WindowOpenedOrChanged", window=window(2, "waydroid.com.example.app", (853, 480), full=True))
        self.wait(lambda: not self.gamepad_withheld.exists())
        self.send("WindowOpenedOrChanged", window=window(1, "kitty", full=True))
        self.wait(self.gamepad_withheld.exists)
        self.send("WindowFocusChanged", id=2)
        self.wait(lambda: not self.gamepad_withheld.exists())
        self.send("WindowClosed", id=2)
        self.wait(self.gamepad_withheld.exists)


class ToolTest(Case):
    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.put("niri.json", "[]")
        for name, does in {"niri": f'[[ "$*" != "msg -j windows" ]] || cat {self.root}/niri.json',
                           "systemctl": f'[[ $2 != *start ]] || touch {self.root}/run/ready; '
                                        f'[[ $2 != restart ]] || {{ touch -d "+1 minute" {self.root}/run/ready; rm -f {self.root}/hangs; }}',
                           "waydroid": f'[[ -e {self.root}/hangs ]] || echo \'[{{"id": 9, "app_id": "waydroid.new"}}]\' >{self.root}/niri.json', "notify-send": ":", "sudo": "exit 9"}.items():
            self.put(f"bin/{name}", f'#!/bin/bash\necho "{name} $*" >>{self.log}\n{does}\n', 0o755)
        (self.root / "run").mkdir()

    def installed(self):
        self.put("way/waydroid_base.prop", "")

    def tool(self, *args, answer=""):
        return subprocess.run(
            ["setpriv", "--reuid=65534", "--clear-groups", TOOL, *args] if os.geteuid() == 0 else [TOOL, *args],
            input=answer, capture_output=True, text=True, check=False, env={
                "PATH": f"{self.root}/bin:{os.environ['PATH']}", "HOME": str(self.root / "home"),
                "THOR_WAYDROID_DIR": str(self.root / "way"), "THOR_ANDROID_DIR": str(self.root / "run"),
                "THOR_ANDROID_PATIENCE": "3", "XDG_RUNTIME_DIR": str(self.root)})

    def said(self):
        return self.log.read_text()

    def open_up(self):
        """The tool never runs as root, but the tests may."""
        subprocess.run(["chmod", "-R", "a+rwX", self.root], check=True)

    def test_opening_an_open_app_goes_to_its_window(self):
        self.installed()
        self.put("niri.json", json.dumps([window(4, "waydroid.org.a.b"), window(5, "waydroid.org.a")]))
        self.open_up()
        self.assertEqual(self.tool("open", "org.a").returncode, 0)
        self.assertIn("focus-window --id 5", self.said())
        self.assertNotIn("launch", self.said())

    def test_opening_an_app_starts_android_first(self):
        self.installed()
        self.open_up()
        done = self.tool("open", "org.a")
        self.assertEqual(done.returncode, 0, done.stderr)
        said = self.said()
        self.assertLess(said.index("start thor-android.service"), said.index("waydroid app launch org.a"))
        self.assertIn("notify-send", said)

        self.assertNotIn("restart", said)

    def test_starts_android_again_when_it_hangs(self):
        self.installed()
        self.put("run/ready", "")
        self.put("hangs", "")
        self.open_up()
        done = self.tool("open", "org.a")
        self.assertEqual(done.returncode, 0, done.stderr)
        said = self.said()
        self.assertEqual(said.count("restart thor-android.service"), 1)
        self.assertGreater(said.rindex("waydroid app launch org.a"), said.index("restart"))

    def test_never_closes_other_apps_for_one_that_does_not_open(self):
        self.installed()
        self.put("run/ready", "")
        self.put("hangs", "")
        self.put("niri.json", json.dumps([window(4, "waydroid.org.b"), window(5, "kitty")]))
        self.open_up()
        self.assertNotEqual(self.tool("open", "org.a").returncode, 0)
        self.assertNotIn("restart", self.said())
        self.assertIn("didn't open", self.said())

    def test_only_opens_names_of_apps(self):
        self.installed()
        self.open_up()
        for bad in ("", "settings", "org.a; reboot", "--help"):
            self.assertNotEqual(self.tool("open", bad).returncode, 0, bad)
        self.assertEqual(self.said(), "")

    def test_off_and_on(self):
        self.open_up()
        self.assertIn("isn't set up", self.tool("off").stderr)
        self.installed()
        self.open_up()
        self.assertEqual(self.tool("off").returncode, 0)
        off = self.root / "home/.config/thor/android-off"
        self.assertTrue(off.exists())
        self.assertIn("when one of its apps", self.tool().stdout)
        self.assertEqual(self.tool("on").returncode, 0)
        self.assertFalse(off.exists())

    def test_asks_before_it_downloads_or_deletes(self):
        (self.root / "home/.local/share/waydroid").mkdir(parents=True)
        self.open_up()
        self.assertNotEqual(self.tool("setup", answer="\n").returncode, 0)
        self.assertNotEqual(self.tool("remove", answer="n\n").returncode, 0)
        self.assertNotIn("sudo", self.said())


class SleepTest(Case):
    def setUp(self):
        super().setUp()
        self.clocks = [self.put(f"rtc/rtc{n}/device/power/wakeup", text) for n, text in enumerate(("enabled\n", "disabled\n"))]

    def hook(self, *args):
        subprocess.run([str(SLEEP), *args], check=True, env={
            **os.environ, "THOR_RUN_DIR": str(self.root / "thor"), "THOR_RTC_DIR": str(self.root / "rtc"),
            "THOR_ANDROID_DIR": str(self.root / "android")})
        return [clock.read_text().strip() for clock in self.clocks]

    def test_the_clock_cannot_wake_the_thor_while_android_runs(self):
        (self.root / "android").mkdir()
        self.assertEqual(self.hook("pre", "suspend"), ["disabled", "disabled"])
        self.assertEqual(self.hook("post", "suspend"), ["enabled", "disabled"])

    def test_leaves_it_alone_without_android(self):
        self.assertEqual(self.hook("pre", "suspend"), ["enabled", "disabled"])
        self.assertEqual(self.hook("post", "suspend"), ["enabled", "disabled"])


class PatchTest(Case):
    def test_stops_when_waydroid_changed(self):
        changes = runpy.run_path(str(PATCH))["CHANGES"]
        for name, edits in changes.items():
            self.put(name, "".join(old + "\n" for old, _ in edits) if not name.endswith(".py") else "")
        done = subprocess.run([str(PATCH)], env={**os.environ, "THOR_ROOT": str(self.root)},
                              capture_output=True, text=True, check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("changed, cannot find", done.stderr)


if __name__ == "__main__":
    unittest.main()
