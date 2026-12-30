"""Tests for running Android apps in the desktop."""

import concurrent.futures
import ctypes
import http.server
import json
import logging
import os
import pwd
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "rootfs/usr/bin/thor-android"
WINDOWS = REPO / "rootfs/usr/libexec/thor/android-windows"
FILES = REPO / "rootfs/usr/libexec/thor/android-files"
PIN = REPO / "rootfs/usr/libexec/thor/android-pin"
MANIFEST = REPO / "rootfs/usr/libexec/thor/android-manifest"
SLEEP = REPO / "rootfs/usr/lib/systemd/system-sleep/46-thor-android"
BLUETOOTH = REPO / "rootfs/usr/libexec/thor/android-bluetooth"
SETUP = REPO / "rootfs/usr/libexec/thor/android-setup"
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


class LayersTest(Case):
    """The library that chooses which window shows each of Android's layers. It works the same
    on any computer."""

    SET_NAME = "_ZN6vendor8waydroid7display4V1_214implementation15WaydroidDisplay12setLayerNameEjRKN7android8hardware11hidl_stringE"
    # What Waydroid does with a name.
    WAYDROID = """
        #include <string.h>
        struct name { const char *text; unsigned int size; };
        struct result { long space[5]; };
        char names[300][600];
        struct result %s(void *display, unsigned int place, const struct name *name) {
            memcpy(names[place], name->text, name->size);
            names[place][name->size] = 0;
            return (struct result){{(long)display, place, 3, 4, 5}};
        }""" % SET_NAME

    class Given(ctypes.Structure):
        _fields_ = [("text", ctypes.c_char_p), ("size", ctypes.c_uint32), ("owned", ctypes.c_bool)]

    class Result(ctypes.Structure):
        _fields_ = [("space", ctypes.c_long * 5)]

    def setUp(self):
        super().setUp()
        self.put("waydroid.c", self.WAYDROID)
        waydroid, library = self.root / "waydroid.so", self.root / "prompts.so"
        subprocess.run(["cc", "-shared", "-fPIC", "-o", waydroid, self.root / "waydroid.c"], check=True)
        subprocess.run(["cc", "-shared", "-fPIC", "-Os", "-Wall", "-Werror", "-o", library,
                        REPO / "desktop/android/prompts.c", "-Wl,--no-as-needed", waydroid], check=True)
        self.names = (ctypes.c_char * 600 * 300).in_dll(ctypes.CDLL(str(waydroid)), "names")
        self.function = ctypes.CDLL(str(library))[self.SET_NAME]
        self.function.restype = self.Result

    def tell(self, place, name):
        """Android tells a name, and gets what Waydroid returns."""
        given = self.Given(name, len(name))
        result = self.function(ctypes.c_void_p(7), ctypes.c_uint32(place), ctypes.byref(given))
        self.assertEqual(list(result.space), [7, place, 3, 4, 5])

    def shown(self, *names):
        for place, name in enumerate(names):
            self.tell(place, name)
        return [self.names[place].value for place in range(len(names))]

    def test_prompts_get_a_task_of_their_own(self):
        self.assertEqual(self.shown(b"BiometricPrompt#134", b"#164"), [b"TID:0#prompt/BiometricPrompt#134", b"TID:0#prompt/#164"])

    def test_other_names_stay(self):
        names = [b"", b"a", b"InputMethod#111", b"TID:11#Autofill UI#149", b"BiometricPrompt", b"StatusBar#94", b"x" * 500,
                 b"TID:7#com.example.app/com.example.app.Main#99", b"com.example.apps/com.example.app.Main(BLAST)#98"]
        self.assertEqual(self.shown(*names), names)

    def test_videos_and_pages_get_the_task_of_their_app(self):
        # From a real Thor: a page in Edge, and a video in YouTube.
        edge, youtube = b"com.microsoft.emmx/", b"com.google.android.youtube/"
        video = youtube + b"com.google.android.youtube.app.honeycomb.Shell$HomeActivity"
        names = [b"TID:35#" + edge + b"Background#102", b"TID:35#" + edge + b"com.microsoft.ruby.Main(BLAST)#112",
                 edge + b"ChromeNativeWindowSurface#114", edge + b"ChromeChildSurface#115", b"TID:35#" + edge + b"com.microsoft.ruby.Main#106",
                 b"Caption of Task=35#104", b"TID:36#" + youtube + b"Background#126", video + b"$Background#137", video + b"(BLAST)#136",
                 b"TID:36#" + video + b"#132", b"StatusBar#94"]
        shown = names.copy()
        for place, task in ((2, b"35"), (3, b"35"), (7, b"36"), (8, b"36")):
            shown[place] = b"TID:" + task + b"#" + names[place]
        self.assertEqual(self.shown(*names), shown)

    def test_the_window_above_counts_if_an_app_has_several(self):
        page, main = b"com.example.web/ChromeChildSurface#%d", b"TID:%d#com.example.web/com.example.web.Main#%d"
        self.assertEqual(self.shown(page % 51, main % (5, 44), page % 62, main % (8, 60)),
                         [b"TID:5#" + page % 51, main % (5, 44), b"TID:8#" + page % 62, main % (8, 60)])
        # The first one closes, and Android tells what moved.
        self.assertEqual(self.shown(page % 62, main % (8, 60)), [b"TID:8#" + page % 62, main % (8, 60)])
        # A new task with the same picture.
        self.tell(1, main % (9, 70))
        self.assertEqual(self.names[0].value, b"TID:9#" + page % 62)

    def test_layers_inside_a_task_belong_to_it(self):
        names = [b"Wallpaper BBQ wrapper#110", b"TID:13#com.example.home/com.example.Home#123", b"TID:14#com.example.video/Background#145",
                 b"bbq-wrapper#171", b"TID:14#com.example.video/com.example.Watch#158", b"InputMethod#111",
                 b"Caption of Task=14#147", b"TID:14#com.example.video/com.example.Dialog#160", b"StatusBar#104", b"Sprite#90"]
        shown = names.copy()
        shown[3] = b"TID:14#" + names[3]
        self.assertEqual(self.shown(*names), shown)
        # Two layers close. Android doesn't tell that the highest places are empty now.
        del names[5:7], shown[5:7]
        self.assertEqual(self.shown(*names), shown)
        del names[5], shown[5]
        self.assertEqual(self.shown(*names), shown)
        # The app closes, and its layers are still told above.
        names[2:5] = shown[2:5] = []
        self.assertEqual(self.shown(*names), shown)

    def test_many_layers(self):
        self.tell(255, b"TID:7#a.b/c#1")
        self.tell(299, b"a.b/c#2")
        self.assertEqual(self.names[299].value, b"a.b/c#2")


class WindowsTest(Case):
    """With a fake Android that writes down what it is told, and a fake niri."""

    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.tasks = self.put("tasks", "  taskId=7: com.example.app/com.example.app.Main bounds=[0,0][9,9]\n"
                                       "  taskId=8: com.example.app2/com.example.app2.Main bounds=[0,0][9,9]\n")
        attach = self.put("attach", f"""#!/bin/bash
dumpsys() {{
    [[ -e {self.root}/typing ]] && echo '  mInputShown=true' || echo '  mInputShown=false'
}}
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
        "package list packages"*) printf 'package:%s\n' android com.google.android.dialer com.google.android.contacts com.google.android.ims ;;
        "package uninstall"*) echo "$*" >>{self.log}; echo Success ;;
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
        # There is no ID the first time.
        self.put("bin/waydroid", f"#!/bin/bash\n[[ -e {self.root}/asked ]] && echo 1234567890123456789 || echo 'Error: no such table'\n"
                                 f"touch {self.root}/asked\n", 0o755)
        self.buttons = self.put("buttons", "")
        busctl = self.put("busctl", f'''#!/bin/bash
case "$*" in
    *" tree "*) printf '%s\n' /org /org/shadowblip/InputPlumber/CompositeDevice0 /org/shadowblip/InputPlumber/devices/target/gamepad0 ;;
    *) echo "${{*: -1}}" >>{self.buttons} ;;
esac
''', 0o755)
        source = self.put("android-windows", WINDOWS.read_text().replace("ASK_FOR_ID = 20", "ASK_FOR_ID = 0.3")
                          .replace("/data/local", str(self.root)), 0o755)
        process = subprocess.Popen([str(source)], env={**os.environ, "PATH": f"{self.root}/bin:{os.environ['PATH']}", "THOR_ATTACH": str(attach), "THOR_BUSCTL": str(busctl),
                                   "THOR_ANDROID_DIR": str(self.root / "run"),
                                   "THOR_ANDROID_PIN": str(self.put("pin", f"#!/bin/bash\n[[ ! -e {self.root}/run/ready ]] && echo unlock >>{self.log}\n", 0o755)), "THOR_USERS_DIR": str(self.root / "user")})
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
        # Before anyone is told that Android is ready.
        self.assertIn("unlock", self.log.read_text())
        self.assertIn("settings put global hide_error_dialogs 1", self.log.read_text())
        self.assertIn("media_session volume --stream 3 --set 15", self.log.read_text())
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

    def test_removes_apps_that_need_a_sim_card_once(self):
        self.wait((self.root / "run/ready").exists)
        # Not the one that isn't there, and not Contacts.
        self.assertEqual([line for line in self.log.read_text().splitlines() if "uninstall" in line],
                         [f"package uninstall --user 0 com.google.android.{name}" for name in ("dialer", "ims")])
        done = self.root / "thor-no-sim"
        self.assertTrue(done.exists())
        remove = runpy.run_path(str(WINDOWS))["remove_phone_apps"]

        class Android:
            def __init__(self, *answers):
                self.answers, self.asked = list(answers), []

            def run(self, command):
                self.asked.append(command)
                return self.answers.pop(0) if self.answers else ""

        # Done before, no answer, and one that fails.
        for answers, asked in ((["done"], 1), (["", ""], 2), (["", "package:android package:com.google.android.ims", "Failure"], 3)):
            android = Android(*answers)
            remove(android)
            self.assertEqual(len(android.asked), asked)
            self.assertFalse(any("touch" in command for command in android.asked))

    def test_saves_the_id_for_google_once_there_is_one(self):
        self.wait((self.root / "run/id").exists)
        self.assertEqual((self.root / "run/id").read_text(), "1234567890123456789\n")

    def test_tells_whether_a_text_field_is_in_use(self):
        self.wait((self.root / "run/ready").exists)
        # One after the other, as the action center opens again and again.
        for _ in range(2):
            with socket.socket(socket.AF_UNIX) as fields:
                fields.settimeout(10)
                fields.connect(str(self.root / "run/text-fields"))
                self.assertEqual(fields.recv(100), b"false\n")
                self.put("typing", "")
                self.assertEqual(fields.recv(100), b"true\n")
                (self.root / "typing").unlink()
                self.assertEqual(fields.recv(100), b"false\n")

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

    def test_home_and_back_are_keys_in_full_screen_apps(self):
        def chosen():
            return [line.rpartition("/")[2] for line in self.buttons.read_text().splitlines()]

        self.send("WindowOpenedOrChanged", window=window(2, "waydroid.com.example.app", (853, 480), full=True))
        self.wait(chosen)
        self.assertEqual(chosen(), ["android-buttons.yaml"])
        # The controller moves through the overview, but Home may still be held down.
        self.send("OverviewOpenedOrClosed", is_open=True)
        self.wait(self.gamepad_withheld.exists)
        self.assertEqual(chosen(), ["android-buttons.yaml"])
        self.send("OverviewOpenedOrClosed", is_open=False)
        self.wait(lambda: not self.gamepad_withheld.exists())
        self.send("WindowOpenedOrChanged", window=window(1, "kitty", full=True))
        self.wait(self.gamepad_withheld.exists)
        self.assertEqual(chosen(), ["android-buttons.yaml", "default.yaml"])


class ManifestTest(Case):
    OMX = """    <hal format="hidl">
        <name>android.hardware.media.omx</name>
        <fqname>@1.0::IOmx/default</fqname>
    </hal>
"""
    REST = """<manifest version="1.0">
    <hal format="hidl">
        <name>android.hardware.light</name>
    </hal>
%s    <hal format="hidl">
        <name>android.hardware.power</name>
    </hal>
</manifest>
"""

    def given(self, services, omx=OMX):
        self.put("list", self.REST % omx)
        self.put("services", services)
        self.put("bin/debugfs", f"#!/bin/bash\n[[ $3 == {self.root}/images/vendor.img ]] || exit 1\n"
                                f"[[ $2 == cat* ]] && cat {self.root}/list || cat {self.root}/services\n", 0o755)
        subprocess.run([MANIFEST], check=True, env={**os.environ, "PATH": f"{self.root}/bin:{os.environ['PATH']}",
                                                    "THOR_WAYDROID_DIR": str(self.root)})
        ours = self.root / "overlay/vendor/etc/vintf/manifest.xml"
        return ours.read_text() if ours.exists() else None

    def test_takes_the_missing_video_service_off_the_list(self):
        self.assertEqual(self.given("/power/"), self.REST % "")

    def test_goes_back_to_androids_own_list(self):
        self.given("/power/")
        self.assertIsNone(self.given("/android.hardware.media.omx@1.0-service/"))
        self.given("/power/")
        self.assertIsNone(self.given("/power/", omx=""))


class PinTest(Case):
    """With a fake Android that has a screen lock."""

    def setUp(self):
        super().setUp()
        self.attach = self.put("attach", f"""#!/bin/bash
cd {self.root}
touch wrong typed
getprop() {{ [[ -e off ]] || echo 1; }}
sleep() {{ :; }}
settings() {{ echo "$*" >settings; }}
wrong() {{ echo x >>wrong; echo "Old password '$1' didn't match"; }}
wm() {{ [[ -e slow ]] && rm slow || touch front; }}
dumpsys() {{
    case $1 in
        lock_settings) echo "    CredentialType: $([[ -s lock ]] && echo Pin || echo None)" ;;
        trust) echo ' User "Owner" (id=0, flags=0xc13) (current): trusted=0, deviceLocked='$([[ -e locked ]] && echo 1 || echo 0) ;;
        mount) echo "  VolumeInfo{{emulated;0}}:"; [[ -e storage ]] && echo "    mountUserId=0 state=MOUNTED " || {{ touch storage; echo "    mountUserId=0 state=CHECKING "; }} ;;
        window) [[ -e storage ]] || echo early >>wrong; [[ ! -e front ]] || echo "  mCurrentFocus=Window{{c5ade7f u0 NotificationShade}}" ;;
    esac
}}
locksettings() {{
    if [[ $2 == --old ]]; then
        [[ $3 == "$(cat lock)" ]] || {{ wrong "$3"; return; }}
        [[ $1 == verify ]] && echo "Lock credential verified successfully" && return
        shift 2
    elif [[ -s lock ]]; then
        echo "Error while executing command"; return
    fi
    echo "$2" >lock; echo "Pin set to '$2'"
}}
cmd() {{
    case $1 in window) wm ;; lock_settings) locksettings "${{@:2}}" ;; *) "$@" ;; esac
}}
input() {{
    [[ $1 == text ]] && printf %s "$2" >>typed
    [[ $* == "keyevent 67 "* ]] && : >typed
    [[ $* == "keyevent 66" && -s lock && $(cat typed) == "$(cat lock)" ]] && rm -f locked
}}
source <(grep -v ^export) 2>&1
""", 0o755)
        (self.root / "run").mkdir()
        self.put("lib/pin", "1357\n")

    def give(self):
        return subprocess.run([PIN], capture_output=True, text=True, check=False, env={
            **os.environ, "THOR_ATTACH": str(self.attach), "THOR_LIB_DIR": str(self.root / "lib"), "THOR_ANDROID_DIR": str(self.root / "run")})

    def has(self, name):
        path = self.root / name
        return path.read_text().strip() if path.exists() else None

    def test_gives_android_the_pin_once(self):
        self.assertEqual(self.give().returncode, 0)
        self.assertEqual((self.has("lock"), self.has("lib/pin-android"), self.has("typed")), ("1357", "1357", ""))
        self.assertEqual((self.root / "lib/pin-android").stat().st_mode & 0o777, 0o600)
        self.assertIn("lock_screen_lock_after_timeout", self.has("settings"))

    def test_opens_the_lock_after_a_start(self):
        self.give()
        self.put("locked", "")
        self.put("typed", "13")
        # Nothing is typed until the lock screen is in front.
        self.put("slow", "")
        done = self.give()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual((self.has("locked"), self.has("typed"), self.has("wrong")), (None, "1357", ""))

    def test_changes_the_pin(self):
        self.give()
        self.put("lib/pin", "24680\n")
        self.assertEqual(self.give().returncode, 0)
        self.assertEqual((self.has("lock"), self.has("lib/pin-android"), self.has("wrong")), ("24680", "24680", ""))

    def test_leaves_a_lock_alone_that_the_user_chose(self):
        self.put("lock", "9999\n")
        self.put("locked", "")
        self.assertIn("of its own", self.give().stderr)
        self.assertEqual((self.has("lock"), self.has("typed"), self.has("wrong")), ("9999", "", "x"))
        self.assertTrue((self.root / "run/own-lock").exists())
        # Until the Thor has the same one.
        self.put("lib/pin", "9999\n")
        self.assertEqual(self.give().returncode, 0)
        self.assertEqual((self.has("locked"), self.has("lib/pin-android")), (None, "9999"))
        self.assertFalse((self.root / "run/own-lock").exists())

    def test_does_nothing_without_a_pin_or_android(self):
        self.put("off", "")
        self.assertEqual(self.give().returncode, 0)
        (self.root / "off").unlink()
        (self.root / "lib/pin").unlink()
        self.assertEqual(self.give().returncode, 0)
        self.assertEqual(self.has("lock"), None)


class ToolTest(Case):
    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.put("niri.json", "[]")
        for name, does in {"niri": f'[[ "$*" != "msg -j windows" ]] || cat {self.root}/niri.json',
                           "systemctl": f'[[ $2 != *start ]] || touch {self.root}/run/ready; '
                                        f'[[ $2 != restart ]] || {{ touch -d "+1 minute" {self.root}/run/ready; rm -f {self.root}/hangs; }}',
                           "waydroid": f'[[ -e {self.root}/hangs ]] || echo \'[{{"id": 9, "app_id": "waydroid.new"}}]\' >{self.root}/niri.json',
                           "notify-send": "echo default", "sudo": "exit 9",
                           "systemd-run": ":", "wl-copy": ":", "xdg-open": ":"}.items():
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
                "THOR_ANDROID_PATIENCE": "3", "XDG_RUNTIME_DIR": str(self.root),
                "THOR_LIB_DIR": str(self.root / "lib"), "THOR_RUN_DIR": str(self.root / "thor")})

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

    def test_does_not_start_android_again_for_a_screen_lock(self):
        self.installed()
        self.put("run/ready", "")
        self.put("run/own-lock", "")
        self.put("hangs", "")
        self.open_up()
        self.assertNotEqual(self.tool("open", "org.a").returncode, 0)
        self.assertNotIn("restart", self.said())
        self.assertIn("own screen lock", self.said())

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

    def test_says_what_the_setup_waits_for(self):
        self.put("thor/android-setup", "internet\n")
        self.open_up()
        self.assertIn("waiting for the internet", self.tool().stdout)
        self.put("lib/android-removed", "")
        self.assertIn("was removed", self.tool().stdout)

    def test_a_new_android_starts_and_needs_nothing(self):
        # From an earlier version.
        entry = self.put("home/.local/share/applications/thor-android-register.desktop", "")
        self.installed()
        self.open_up()
        done = self.tool("news")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("start thor-android.service", self.said())
        self.assertNotIn("notify-send", self.said())
        self.assertFalse(entry.exists())

    def test_registers_by_hand(self):
        self.installed()
        self.put("run/id", "1234567890\n")
        self.open_up()
        self.assertNotEqual(self.tool("register", answer="\n").returncode, 0)
        self.assertNotIn("restart", self.said())
        done = self.tool("register", answer="y\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("1234567890", done.stdout)
        self.assertIn("restart", self.said())

    def test_passkeys_open_the_page_of_play_services(self):
        self.open_up()
        self.assertNotEqual(self.tool("passkeys").returncode, 0)
        self.installed()
        self.open_up()
        done = self.tool("passkeys")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("waydroid app intent android.intent.action.VIEW market://details?id=com.google.android.gms", self.said())
        self.assertIn("different phone or tablet", done.stdout)

    def test_says_once_that_there_is_no_space(self):
        self.open_up()
        self.tool("news")
        self.assertNotIn("notify-send", self.said())
        self.put("thor/android-setup", "space\n")
        for _ in range(2):
            self.assertEqual(self.tool("news").returncode, 0)
        self.assertEqual(self.said().count("notify-send"), 1)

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


class SetupTest(Case):
    """With a fake Waydroid that needs a second try."""

    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.free = self.put("free", "9000\n")
        self.metered = self.put("metered", "u 4\n")
        for name, does in {
                "df": f"echo Avail; cat {self.free}", "du": "echo -e '100\\tway'", "id": "echo armada", "nm-online": ":", "runuser": ":",
                "busctl": f"cat {self.metered}",
                "waydroid": f"""
grep -q '^persist.waydroid.multi_windows = true' {self.root}/way/waydroid.cfg || exit 5
[[ ! -e {self.root}/damaged ]] || echo "ERROR: Downloaded system image hash doesn't match, expected: 1" >>{self.root}/way/waydroid.log
[[ ! -e {self.root}/online ]] || touch {self.root}/way/waydroid_base.prop"""}.items():
            self.put(f"bin/{name}", f'#!/bin/bash\necho "{name} $*" >>{self.log}\n{does}\n', 0o755)
        bus = socket.socket(socket.AF_UNIX)
        self.addCleanup(bus.close)
        (self.root / "user/1000").mkdir(parents=True)
        bus.bind(str(self.root / "user/1000/bus"))

    def setup_android(self, *args):
        self.log.write_text("")
        done = subprocess.run([SETUP, *args], capture_output=True, text=True, check=False, env={
            "PATH": f"{self.root}/bin:{os.environ['PATH']}", "THOR_WAYDROID_DIR": str(self.root / "way"),
            "THOR_LIB_DIR": str(self.root / "lib"), "THOR_RUN_DIR": str(self.root / "run"),
            "THOR_USERS_DIR": str(self.root / "user")})
        state = self.root / "run/android-setup"
        return done.returncode, state.read_text().strip() if state.exists() else None, self.log.read_text()

    def test_goes_on_after_a_download_that_broke_off(self):
        code, state, said = self.setup_android()
        self.assertEqual((code, state), (1, "internet"))
        self.assertLess(said.index("nm-online"), said.index("waydroid init"))
        self.assertNotIn("runuser", said)
        self.put("online", "")
        code, state, said = self.setup_android()
        self.assertEqual((code, state), (0, None))
        self.assertIn("start thor-android-news.service", said)
        self.assertNotIn("waydroid", self.setup_android()[2])

    def test_waits_for_space(self):
        self.free.write_text("5000\n")
        self.put("lib/reset-leftovers", "")
        code, state, said = self.setup_android()
        self.assertEqual((code, state), (1, "reset"))
        self.assertNotIn("runuser", said)
        (self.root / "lib/reset-leftovers").unlink()
        code, state, said = self.setup_android()
        self.assertEqual((code, state), (1, "space"))
        self.assertIn("runuser", said)
        self.assertNotIn("waydroid", said)

    def test_leaves_a_hotspot_alone_unless_told(self):
        self.metered.write_text("u 3\n")
        self.put("online", "")
        code, state, said = self.setup_android()
        self.assertEqual((code, state), (1, "metered"))
        self.assertNotIn("waydroid", said)
        self.assertEqual(self.setup_android("now")[0], 0)

    def test_does_not_repeat_a_damaged_download(self):
        self.put("way/waydroid.log", "ERROR: Downloaded system image hash doesn't match, expected: 0\n")
        self.assertEqual(self.setup_android()[:2], (1, "internet"))
        self.put("damaged", "")
        self.assertEqual(self.setup_android()[:2], (3, "broken"))


class DownloadTest(Case):
    """What build/patch-waydroid.py adds to Waydroid, with a real curl."""

    def download(self, answer):
        """Download from a server that answers with what `answer` makes of a range."""
        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked = self.headers["Range"]
                first, last = map(int, asked[6:].split("-")) if asked else (0, None)
                status, length, body = answer(first, last)
                self.send_response(status)
                self.send_header("Content-Length", str(length))
                if status == 206:
                    self.send_header("Content-Range", f"bytes {first}-{last}/{len(self.WHOLE)}")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *_):
                pass

            WHOLE = self.WHOLE

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        space = {"os": os, "subprocess": subprocess, "sys": sys, "logging": logging, "shutil": shutil,
                 "threading": threading, "urllib": urllib, "concurrent": concurrent}
        # The test's server has no certificate, and nobody wants to wait.
        code = runpy.run_path(str(PATCH))["RESUME"]
        for old, new in (("=https", "=http"), ("64 << 20", "200000"), ("(5, 15, 30, 0)", "(0, 0, 0, 0)")):
            self.assertIn(old, code)
            code = code.replace(old, new)
        exec(code, space)  # pylint: disable=exec-used
        path = self.root / "cache/new"
        path.parent.mkdir(exist_ok=True)
        self.assertEqual(space["resume"](f"http://127.0.0.1:{server.server_port}/", str(path)), str(path))
        self.assertEqual(path.read_bytes(), self.WHOLE)
        self.assertEqual(os.listdir(path.parent), ["new"])

    WHOLE = bytes(range(256)) * 4000

    def test_goes_on_where_it_stopped(self):
        self.put("cache/old", "of an older Android")
        # From an earlier try: a whole piece, a part of one, and one that is too long.
        for start, length in ((0, 200000), (200000, 1000), (400000, 200001)):
            (self.root / f"cache/new.{start}").write_bytes(self.WHOLE[start:start + length])
        asked = []

        def answer(first, last):
            asked.append(first)
            body = self.WHOLE[first:last + 1]
            # Breaks off once.
            return 206, len(body), body[:5000] if first == 600000 else body
        self.download(answer)
        self.assertEqual(sorted(asked), [0, 201000, 400000, 600000, 605000, 800000, 1000000])

    def test_a_mirror_that_sends_everything_is_not_used(self):
        wrong = []

        def answer(first, last):
            if first == 200000 and not wrong:
                wrong.append(first)
                return 200, len(self.WHOLE), self.WHOLE
            return 206, last + 1 - first, self.WHOLE[first:last + 1]
        self.download(answer)
        self.assertTrue(wrong)

    def test_a_server_without_ranges(self):
        self.download(lambda first, last: (200, len(self.WHOLE), self.WHOLE))

    def test_gives_up_and_keeps_what_it_has(self):
        def answer(first, last):
            if first == 400000:
                return 503, 0, b""
            return 206, last + 1 - first, self.WHOLE[first:last + 1]
        with self.assertRaises(OSError):
            self.download(answer)
        self.assertEqual((self.root / "cache/new.0").read_bytes(), self.WHOLE[:200000])
        self.assertFalse((self.root / "cache/new").exists())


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


class FilesTest(Case):
    """The parts that don't need Android."""

    def setUp(self):
        super().setUp()
        self.files = runpy.run_path(str(FILES))
        self.user = pwd.getpwuid(os.getuid())

    def test_what_android_had_moves_in_and_replaces_nothing(self):
        for name in ("old/a.txt", "old/new.txt", "old/App/b.jpg", "old/.thumbnails/1.jpg"):
            self.put(name, "Android's")
        for name in ("new/a.txt", "new/App/c.jpg"):
            self.put(name, "the desktop's")
        (self.root / "old/link").symlink_to("/etc/passwd")
        self.files["move_in"](self.root / "old", self.root / "new", self.user)
        found = {str(path.relative_to(self.root / "new")): path.read_text()
                 for path in (self.root / "new").rglob("*") if path.is_file()}
        self.assertEqual(found, {"a.txt": "the desktop's", "a (2).txt": "Android's", "new.txt": "Android's",
                                 "App/b.jpg": "Android's", "App/c.jpg": "the desktop's"})
        self.assertEqual(sorted(os.listdir(self.root / "old")), [".thumbnails", "link"])

    def test_the_desktops_own_files_stay_as_they_are(self):
        self.put("new/a.txt", "")
        (self.root / "same").symlink_to("new")
        self.files["move_in"](self.root / "same", self.root / "new", self.user)
        self.assertEqual(os.listdir(self.root / "new"), ["a.txt"])

    def test_it_hears_of_new_moved_and_deleted_files(self):
        top = self.root / "Pictures"
        self.put("Pictures/old.png", "")
        self.put("Pictures/.thumbnails/1.jpg", "")
        watch = self.files["Watch"]()
        self.addCleanup(os.close, watch.fd)
        watch.add(top)
        self.put("Pictures/a.png", "x")
        self.put("Pictures/.hidden", "x")
        self.put("Pictures/.thumbnails/2.jpg", "x")
        (top / "old.png").rename(top / "b.png")
        self.assertEqual(watch.read(), {top / "a.png", top / "old.png", top / "b.png"})
        (top / "Screenshots").mkdir()
        self.assertEqual(watch.read(), {top / "Screenshots"})
        self.put("Pictures/Screenshots/c.png", "x")
        (top / "a.png").unlink()
        self.assertEqual(watch.read(), {top / "Screenshots/c.png", top / "a.png"})

    def test_android_looks_at_what_changed(self):
        log = self.put("log", "")
        self.put("bin/waydroid", f'#!/bin/bash\nprintf "%s\\n" "${{@: -1}}" >>{log}\necho "Result: Bundle"\n', 0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = f"{self.root}/bin:{old}"
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        folders = {Path("/home/x/Pictures"): "Pictures", Path("/home/x/Downloads"): "Download"}
        scan = "content call --uri content://media --method scan_file --arg "
        self.files["list_again"]({Path("/home/x/Downloads/it's.png")}, folders)
        self.assertEqual(log.read_text(), scan + "'/storage/emulated/0/Download/it'\"'\"'s.png'\n")
        log.write_text("")
        self.files["list_again"]({Path(f"/home/x/Pictures/{n}") for n in range(9)}, folders)
        self.assertEqual(log.read_text(), scan + "/storage/emulated/0/Pictures\n")


class ChipTest(unittest.TestCase):
    """What Android's Bluetooth software hears from us."""

    def setUp(self):
        self.asked = []
        self.chip = runpy.run_path(str(BLUETOOTH))["Chip"](self.asked.append)

    def send(self, code, values=b""):
        return self.chip.command(code.to_bytes(2, "little") + bytes((len(values),)) + values)

    def scan(self, pause, window):
        self.send(0x200B, b"\x01" + pause.to_bytes(2, "little") + window.to_bytes(2, "little") + b"\0\0")
        self.send(0x200C, b"\x01\0")

    def test_answers(self):
        self.assertEqual(self.send(0x0C03), bytes.fromhex("0e0401030c00"))
        self.assertEqual(self.send(0x1009), bytes.fromhex("0e0a01091000010000000002"))
        for code in self.chip.ANSWERS:
            answer = self.send(code)
            self.assertEqual(answer[1], len(answer) - 2)
        self.assertIsNone(self.chip.command(b"\x03"))

    def test_refuses_connections(self):
        self.assertEqual(self.send(0x200D, bytes(25)), bytes.fromhex("0f040c010d20"))

    def test_listens_for_someone_who_waits(self):
        self.scan(160, 160)
        self.assertEqual(self.asked, [True])
        self.send(0x200C, b"\0\0")
        self.assertEqual(self.asked, [True, False])

    def test_does_not_listen_in_the_background(self):
        self.scan(8192, 819)
        self.scan(0, 0)
        self.assertNotIn(True, self.asked)

    def test_passes_on_a_message(self):
        data = bytes(range(20))
        report = self.chip.report("5A:11:22:33:44:55", True, -60, 0xFFF9, data)
        self.assertEqual(report, bytes.fromhex("3e24020103015544332211 5a18 1716f9ff") + data + b"\xc4")
        self.assertIsNone(self.chip.report("5A:11:22:33:44:55", True, -60, 0xFFF9, bytes(28)))


class BluetoothFilesTest(Case):
    CALL = bytes.fromhex("20018052 e1031f2a")

    def library(self, calls=3):
        """Three calls of one function, and one of another."""
        code = b""
        for target in [1000] * calls + [2000]:
            place = len(code) // 4 + 2
            code += self.CALL + (0x94000000 | target - place).to_bytes(4, "little")
        return code

    def setUp(self):
        super().setUp()
        self.module = runpy.run_path(str(BLUETOOTH))

    def test_timers_do_not_wake_the_thor(self):
        old = self.library()
        new = self.module["without_alarms"](old)
        self.assertEqual([n for n in range(0, len(old), 4) if new[n:n + 4] != old[n:n + 4]], [0, 12, 24])
        self.assertEqual(new[:4], bytes.fromhex("e0008052"))

    def test_leaves_an_unknown_library(self):
        self.assertIsNone(self.module["without_alarms"](self.library(4)))
        self.assertIsNone(self.module["without_alarms"](b""))

    def prepare(self, build):
        self.put("library", "").write_bytes(self.library())
        self.put("bin/debugfs", f"""#!/bin/sh
case $2 in
*build.prop) echo ro.system.build.id={build} ;;
*.so) cat "{self.root}/library" ;;
esac
""", 0o755)
        return subprocess.run([str(BLUETOOTH), "prepare"], capture_output=True, text=True, check=False, env={
            **os.environ, "PATH": f"{self.root}/bin:{os.environ['PATH']}",
            "THOR_WAYDROID_DIR": str(self.root / "waydroid"), "THOR_ANDROID_FILES": str(REPO / "android")})

    def files(self):
        return [path for path in (self.root / "waydroid").rglob("*") if path.is_file()]

    def test_goes_away_with_another_android(self):
        done = self.prepare(self.module["BUILD"])
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual({path.name for path in self.files()},
                         {"Bluetooth.apk", "libbluetooth_jni.so", "thor-bluetooth.xml"})
        self.assertEqual(len(self.files()), 4)
        self.assertEqual(self.prepare("TQ3A.999").returncode, 1)
        self.assertEqual(self.files(), [])


if __name__ == "__main__":
    unittest.main()
