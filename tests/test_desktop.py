"""Tests for the desktop's own scripts. desktop/test runs the desktop itself."""

import json
import os
import runpy
import socket
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SESSION = REPO / "rootfs/usr/libexec/thor/pond-session"
PLACES = REPO / "rootfs/usr/libexec/thor/files-places"
SCREEN = REPO / "rootfs/usr/bin/thor-screen"
SCREEN_CHECK = REPO / "rootfs/usr/libexec/thor/screen-check"
DISPLAY_STATE = REPO / "rootfs/usr/libexec/thor/display-state"
PAD = REPO / "rootfs/usr/libexec/thor/desktop-pad"
AYN = REPO / "rootfs/usr/libexec/thor/ayn-button"
GAME_TOP = REPO / "rootfs/usr/libexec/thor/game-top-screen"
GAME_BOTTOM = REPO / "rootfs/usr/libexec/thor/bottom-keyboard"
CONTROLLER = REPO / "rootfs/usr/bin/thor-controller"
CHOOSE = REPO / "rootfs/usr/bin/thor-desktop"
SCREENS = REPO / "rootfs/usr/libexec/thor/plasma-screens"
ADD_CHOICE = REPO / "desktop/add-choice.py"

THOR = """
ARMADA_PRIMARY_CONNECTOR=DSI-2
ARMADA_PRIMARY_TOUCHSCREEN=top_touchscreen
ARMADA_SECONDARY_CONNECTOR=DSI-1
ARMADA_SECONDARY_TOUCHSCREEN=bottom_touchscreen
"""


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

    def script(self, path, text):
        return self.put(path, f"#!/bin/bash\n{text}\n", 0o755)


class SessionTest(Case):
    def setUp(self):
        super().setUp()
        self.put("pond/config/niri/config.kdl", "pond config")
        self.put("pond/config/niri/cfg/display.kdl", "a laptop")
        self.put("pond/config/niri/cfg/misc.kdl", "pond misc")
        self.put("pond/config/niri/cfg/keybinds.kdl", "pond keys")
        self.put("pond/config/niri/cfg/rules.kdl", "pond rules")
        self.put("pond/config/kitty/kitty.conf", "pond kitty")
        self.niri = self.root / "home/.config/niri"

    def start(self, device=THOR, valid=True):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root / "home"),
            "THOR_POND": str(self.root / "pond"),
            "ARMADA_DEVICE_ENV": str(self.script("device-env", f"cat <<'END'{device}END")),
            "THOR_NIRI": "/bin/true" if valid else str(self.script("niri", '! grep -q broken "$3"')),
            "THOR_NIRI_SESSION": str(self.script("niri-session", f"env >{self.root}/env")),
            "THOR_FILES_PLACES": str(PLACES),
            "ARMADA_SYSTEMCTL": "/bin/true",
            "ARMADA_TOUCHSCREEN_INHIBIT": str(self.script("inhibit", f'echo "$@" >{self.root}/inhibit.log')),
        }
        subprocess.run([SESSION], env=env, check=True)

    def test_first_start(self):
        self.start()
        device = (self.niri / "shell/device.kdl").read_text()
        self.assertIn('device "top_touchscreen" { map-to-output "DSI-2"; }', device)
        self.assertIn('device "bottom_touchscreen" { map-to-output "DSI-1"; }', device)
        self.assertIn('\nkeyboard-output "DSI-1"\n', device)
        self.assertEqual((self.niri / "config.kdl").read_text(), "pond config")
        self.assertEqual((self.niri / "cfg/misc.kdl").read_text(), "pond misc")
        display = (self.niri / "cfg/display.kdl").read_text()
        self.assertIn('output "DSI-2" {', display)
        self.assertIn('output "DSI-1" {', display)
        self.assertEqual((self.root / "inhibit.log").read_text(), "bottom_touchscreen 0\n")
        self.assertIn(f"XDG_CONFIG_DIRS={self.root}/pond/xdg:", (self.root / "env").read_text())

    def test_the_system_handles_the_power_button(self):
        self.start()
        self.assertRegex((self.niri / "shell/device.kdl").read_text(), r"input \{\n    disable-power-key-handling\n")

    def test_keeps_the_users_settings(self):
        self.start()
        for name in ("display", "misc"):
            (self.niri / f"cfg/{name}.kdl").write_text("mine")
        (self.niri / "shell/device.kdl").write_text("old")
        self.start()
        for name in ("display", "misc"):
            self.assertEqual((self.niri / f"cfg/{name}.kdl").read_text(), "mine")
        self.assertIn("top_touchscreen", (self.niri / "shell/device.kdl").read_text())

    def test_kitty_replaces_konsole(self):
        self.start()
        kitty = self.niri.parent / "kitty/kitty.conf"
        self.assertEqual(kitty.read_text(), "pond kitty")
        kitty.write_text("mine")
        line = '    Mod+Return                          hotkey-overlay-title="Open Terminal: {}" {{ spawn "{}"; }}\n'
        keys = self.niri / "cfg/keybinds.kdl"
        for before, after in ((("Konsole", "konsole"), ("Kitty", "kitty")), (("Mine", "konsole"), ("Mine", "konsole"))):
            keys.write_text("binds {\n" + line.format(*before) + "}\n")
            self.start()
            self.assertEqual(keys.read_text(), "binds {\n" + line.format(*after) + "}\n")
        self.assertEqual(kitty.read_text(), "mine")

    def test_corners_follow_the_theme(self):
        self.start()
        rules = self.niri / "cfg/rules.kdl"
        for before, after in ((12, 16), (0, 0), (8, 8)):
            rules.write_text(f"window-rule {{\n    geometry-corner-radius {before}\n}}\n")
            self.start()
            self.assertEqual(rules.read_text(), f"window-rule {{\n    geometry-corner-radius {after}\n}}\n")

    def test_sets_a_broken_config_aside(self):
        self.start()
        (self.niri / "config.kdl").write_text("broken")
        self.start(valid=False)
        self.assertEqual((self.niri / "config.kdl").read_text(), "pond config")
        kept = list(self.niri.parent.glob("niri.broken-*"))
        self.assertEqual([(path / "config.kdl").read_text() for path in kept], ["broken"])

    def test_one_screen(self):
        self.start("\nARMADA_PRIMARY_CONNECTOR=DSI-1\n")
        self.assertNotIn("device ", (self.niri / "shell/device.kdl").read_text())
        self.assertNotIn("keyboard-output", (self.niri / "shell/device.kdl").read_text())
        self.assertEqual((self.niri / "cfg/display.kdl").read_text().count("output "), 1)

    def test_the_folders_beside_the_files(self):
        places = self.root / "home/.local/share/user-places.xbel"
        self.put("home/.local/share/user-places.xbel", """<xbel>
            <bookmark href="file:///old"><title>Old</title><info><metadata><isSystemItem>true</isSystemItem></metadata></info></bookmark>
            <bookmark href="file:///games"><title>Games &amp; more</title></bookmark></xbel>""")
        self.start()
        found = [entry.findtext("title") for entry in ET.parse(places).getroot().findall("bookmark")]
        self.assertEqual(found, ["Home", "Downloads", "Pictures", "Documents", "Music", "Videos", "Trash", "Games & more"])
        self.assertIn(f'href="{(self.root / "home/Downloads").as_uri()}"', places.read_text())
        # Whatever the user changes later stays.
        places.write_text("mine")
        self.start()
        self.assertEqual(places.read_text(), "mine")

    def test_no_desktop_folder_for_one_link(self):
        link = self.put("home/Desktop/armada-return-to-gamemode.desktop", "link")
        self.start()
        self.assertFalse(link.parent.exists())

    def test_keeps_a_desktop_folder_in_use(self):
        link = self.put("home/Desktop/armada-return-to-gamemode.desktop", "link")
        self.put("home/Desktop/letter.txt", "mine")
        self.start()
        self.assertTrue(link.exists())


class GameModeTest(Case):
    """What the action center does in Game Mode, with a gamescope for each screen."""

    def test_top_screen(self):
        for name in ("gamescope-0", "gamescope-0.lock", "gamescope-1", "gamescope-1.lock", "gamescope-stats"):
            self.put(name, "")
        (self.root / "gamescope-secondary").symlink_to("gamescope-1")
        control = self.script("control", f'echo "$GAMESCOPE_WAYLAND_DISPLAY $*" >>{self.root}/log')
        env = {"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(self.root), "THOR_GAMESCOPECTL": str(control)}

        def sent(*args):
            (self.root / "log").write_text("")
            self.assertEqual(subprocess.run([GAME_TOP, *args], env=env, check=False).returncode, 0)
            return (self.root / "log").read_text().splitlines()

        first, *rest = sent("off")
        self.assertEqual(first, "gamescope-0 drm_sleep_internal_screen 1")
        # The bottom one goes to sleep with it, so it has to be woken after that.
        self.assertEqual(set(rest), {"gamescope-1 drm_sleep_internal_screen 0"})
        self.assertEqual(sent("on"), ["gamescope-0 drm_sleep_internal_screen 0"])

    def test_bottom_window_knows_the_screens(self):
        device = self.script("device-env", f"cat <<'END'{THOR}ARMADA_PRIMARY_BACKLIGHT=top\nEND")
        env = {"PATH": os.environ["PATH"], "DISPLAY": ":5", "LD_PRELOAD": "", "STEAM": "1",
               "ARMADA_DEVICE_ENV": str(device), "THOR_QUICKSHELL": str(self.script("qs", 'env; echo "args $*"')),
               "THOR_POND": "/pond"}
        out = subprocess.run([GAME_BOTTOM], env=env, capture_output=True, text=True, check=True).stdout.splitlines()
        for line in ("DISPLAY=:5", "ARMADA_PRIMARY_CONNECTOR=DSI-2", "ARMADA_SECONDARY_CONNECTOR=DSI-1",
                     "ARMADA_PRIMARY_BACKLIGHT=top", "args -p /pond/shell/game-mode.qml"):
            self.assertIn(line, out)
        self.assertNotIn("STEAM=1", out)


class ScreenTest(Case):
    """thor-screen and the AYN button, with a niri that only remembers what is off."""

    def setUp(self):
        super().setUp()
        self.script("bin/niri", f"""cd {self.root}
            echo "$@" >>log
            off() {{ [[ -e off-$1 ]] && echo true || echo false; }}
            case "$*" in
                "msg -j focused-output") echo "{{\\"name\\": \\"$(cat focused)\\"}}" ;;
                "msg action focus-monitor "*) echo "$4" >focused ;;
                "msg -j outputs") for c in DSI-1 DSI-2 $(cat docked 2>/dev/null); do
                    echo "{{\\"$c\\": {{\\"logical\\": {{}}, \\"is_powered_off\\": $(off $c)}}}}"; done | jq -s add ;;
                *power-off) [[ -e stuck ]] || touch "off-$3" ;;
                *power-on) rm -f "off-$3" ;;
            esac""")
        self.put("focused", "DSI-1\n")
        self.script("bin/logger", "")
        self.script("bin/qs", f'echo "$@" >>{self.root}/shell; [[ ! -e {self.root}/crashed ]]')
        self.env = {"PATH": f"{self.root}/bin:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.root),
                    "ARMADA_DEVICE_ENV": str(self.script("device-env", f"cat <<'END'{THOR}END")),
                    "THOR_SCREEN_COMMAND": str(SCREEN)}

    def screen(self, *args):
        return subprocess.run([SCREEN, *args], env=self.env, capture_output=True, text=True)

    def press(self):
        (self.root / "shell").unlink(missing_ok=True)
        subprocess.run([AYN], env=self.env, capture_output=True, check=False)
        return (self.root / "shell").read_text().split()[-2:]

    def saved(self):
        return json.loads((self.root / "thor/screens.json").read_text())

    def test_off_and_on(self):
        self.assertEqual(self.screen("bottom", "off").returncode, 0)
        self.assertEqual(self.saved(), {"top": True, "bottom": False})
        self.assertEqual(self.screen().stdout, "top on\nbottom off\n")
        self.assertIn("msg action focus-monitor DSI-2", (self.root / "log").read_text())
        self.assertEqual(self.screen("bottom", "on").returncode, 0)
        self.assertEqual(self.saved(), {"top": True, "bottom": True})

    def test_one_always_stays_on(self):
        for first, second in (("top", "bottom"), ("bottom", "top")):
            self.screen(first, "off")
            self.assertNotEqual(self.screen(second, "off").returncode, 0)
            self.assertEqual(self.screen(second).stdout, "on\n")
            self.screen(first, "on")

    def test_a_docked_monitor_is_enough(self):
        self.put("docked", "DP-1\n")
        self.assertEqual(self.screen("top", "off").returncode, 0)
        self.assertEqual(self.screen("bottom", "off").returncode, 0)
        self.assertEqual(self.saved(), {"top": False, "bottom": False})
        self.assertEqual((self.root / "focused").read_text(), "DP-1\n")

    def test_leaves_the_monitor_in_use_focused(self):
        self.put("docked", "DP-1\n")
        self.put("focused", "DP-1\n")
        self.assertEqual(self.screen("bottom", "off").returncode, 0)
        self.assertNotIn("focus-monitor", (self.root / "log").read_text())

    def test_two_at_once(self):
        both = [subprocess.Popen([SCREEN, name, "off"], env=self.env, stderr=subprocess.DEVNULL) for name in ("top", "bottom")]
        self.assertEqual(sorted(p.wait() for p in both), [0, 1])

    def test_says_when_it_did_not_work(self):
        self.put("stuck", "")
        self.assertNotEqual(self.screen("top", "off").returncode, 0)
        self.assertFalse((self.root / "thor/screens.json").exists())

    def test_refuses_unknown(self):
        for args in (("left",), ("top", "maybe"), ("top", "on", "now")):
            self.assertNotEqual(self.screen(*args).returncode, 0)
        self.assertFalse((self.root / "log").exists())

    def fix(self, *args, start=""):
        self.script("bin/systemctl", f'echo "$*" >>{self.root}/log; {start}')
        self.script("bin/xdg-user-dir", f"echo {self.root}/Documents")
        self.script("bin/sleep", "")
        self.env["THOR_DISPLAY_STATE"] = str(self.root / "state.txt")
        self.env["THOR_GAME_TOP_SCREEN"] = str(self.script("game-top", f'echo "game $*" >>{self.root}/log'))
        (self.root / "log").unlink(missing_ok=True)
        done = self.screen("fix", *args)
        log = (self.root / "log").read_text().splitlines()
        return done, [line for line in log if line.startswith(("start", "game")) or "power" in line]

    TWICE = ["msg output DSI-2 power-off", "msg output DSI-2 power-on"] * 2

    def test_fix(self):
        done, changes = self.fix(start=f"echo registers >{self.root}/state.txt")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(changes, ["start thor-display-state.service", *self.TWICE])
        report, = (self.root / "Documents").iterdir()
        self.assertEqual(report.read_text(), "registers\n")
        self.assertEqual(done.stdout, f"Report: {report}\n")

    def test_fix_without_a_report(self):
        done, changes = self.fix(start="exit 1")
        self.assertEqual((done.returncode, changes[1:]), (0, self.TWICE))
        self.assertIn("could not save", done.stderr)

    def test_fix_leaves_the_rest_as_it_was(self):
        self.screen("bottom", "off")
        done, changes = self.fix("auto")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(changes, ["msg output DSI-1 power-on", *self.TWICE, "msg output DSI-1 power-off"])
        self.assertEqual(self.saved(), {"top": True, "bottom": False})

    def test_fix_leaves_the_focus_on_the_top_screen(self):
        self.put("docked", "DP-1\n")
        self.put("focused", "DSI-2\n")
        self.assertEqual(self.fix("auto")[0].returncode, 0)
        self.assertEqual((self.root / "focused").read_text(), "DSI-2\n")

    def test_fix_in_game_mode(self):
        self.script("bin/niri", "exit 1")
        self.assertEqual(self.fix("auto")[1], ["game off", "game on"] * 2)

    def check(self, *kernel):
        """After waking, with these lines in the kernel's log. Returns what was started, and by whom."""
        (self.root / "log").write_text("")
        self.put("kernel", "\n".join(kernel) + "\n")
        self.script("bin/journalctl", f"cat {self.root}/kernel")
        self.script("bin/runuser", f'echo "$*" >>{self.root}/log')
        self.script("bin/id", '[[ $2 == 1000 ]] && echo armada')
        for user in (1000, 1001):
            (self.root / f"users/{user}").mkdir(parents=True, exist_ok=True)
        with socket.socket(socket.AF_UNIX) as bus:
            (self.root / "users/1000/bus").unlink(missing_ok=True)
            bus.bind(str(self.root / "users/1000/bus"))
            env = self.env | {"THOR_SCREEN_WAITS": "0 0", "THOR_USERS_DIR": str(self.root / "users"),
                              "THOR_DISPLAY_STATE_COMMAND": str(self.script("state", f"echo state >>{self.root}/log"))}
            subprocess.run([SCREEN_CHECK], env=env, check=True, capture_output=True)
        return (self.root / "log").read_text().splitlines()

    def test_check_after_waking(self):
        # From a real Thor's log.
        stuck = ("[drm:_dpu_encoder_phys_cmd_handle_ppdone_timeout.isra.0] *ERROR* "
                 "id:38 pp:0 kickoff timeout 0 cnt 1 koff_cnt 1")
        self.assertEqual(self.check("PM: suspend exit"), [])
        self.assertEqual(self.check("PM: suspend exit", stuck),
                         ["state", f"-u armada -- env XDG_RUNTIME_DIR={self.root}/users/1000 "
                                   "systemctl --user --no-block start thor-screen-fix.service"])

    def test_display_state(self):
        self.script("bin/journalctl", 'echo "dsi_err_worker: status=4"; echo "wlan0: a network"')
        self.put("dri/0/state", "plane\n")
        self.put("dri/0/kms", "dsc_0\n")
        (self.root / "dri/a600000.display").symlink_to("0")
        env = self.env | {"THOR_DISPLAY_STATE": str(self.root / "state.txt"), "THOR_DRI": str(self.root / "dri")}
        subprocess.run([DISPLAY_STATE], env=env, check=True)
        text = (self.root / "state.txt").read_text()
        self.assertEqual([text.count(word) for word in ("dsi_err_worker", "plane", "dsc_0", "wlan0")], [1, 1, 1, 0])

    def test_button(self):
        self.assertEqual(self.press(), ["ayn", "false"])
        self.screen("bottom", "off")
        self.assertEqual(self.press(), ["ayn", "true"])
        self.assertEqual(self.screen("bottom").stdout, "on\n")

    def test_button_without_the_shell(self):
        self.put("crashed", "")
        self.screen("top", "off")
        self.press()
        self.assertEqual(self.screen("top").stdout, "on\n")


class PadTest(Case):
    """The controller in the desktop, with Armada's script replaced by one that writes down what it applies."""

    def setUp(self):
        super().setUp()
        self.log = self.root / "log"
        self.pad = self.root / "input/input9/id"
        self.pad.mkdir(parents=True)
        (self.pad / "vendor").write_text("0001\n")
        (self.pad / "product").write_text("0b12\n")
        self.uhid = self.root / "misc/uhid"
        # A real one over Bluetooth.
        (self.uhid / "0005:054C:0CE6.0001/input/input3").mkdir(parents=True)
        self.env = {"PATH": f"{self.root}:{os.environ['PATH']}", "HOME": str(self.root / "home"),
                    "THOR_DESKTOP_PAD": str(PAD), "THOR_CONTROLLER_TYPE": str(self.root / "controller-type"),
                    "THOR_PROC": str(self.root / "proc"), "THOR_STEAM_GRACE": "1",
                    "THOR_VIRTUAL_DEVICES": str(self.root), "THOR_SYSTEMCTL": str(self.root / "restart")}

    def start(self, what, chosen="deck-uhid", stuck=""):
        """stuck: InputPlumber does nothing until the restart that ends it."""
        if stuck:
            (self.root / "stuck").write_text(stuck)
        self.script("restart", f"""
echo "$*" >>{self.log}.restarts
[[ $(wc -l <{self.log}.restarts) -lt $(<{self.root}/stuck) ]] || rm {self.root}/stuck
""")
        self.put("controller-type", f"""
def available_types(): return ["deck-uhid", "xbox-series", "ds5"]
def load_type(types): return "{chosen}"
def target_devices(value): return [value, "keyboard", "mouse", "touchpad"]
def apply_with_retry(value):
    assert target_devices(value) == [value, "keyboard", "mouse"]
    import os, shutil
    print(value, file=open("{self.log}", "a"))
    if not os.path.exists("{self.root}/stuck"):
        print("045e" if value == "xbox-series" else "0001", file=open("{self.pad}/vendor", "w"))
        ours = "{self.uhid}/0003:054C:0CE6.0002"
        shutil.rmtree(ours, ignore_errors=True)
        if value == "ds5":
            os.makedirs(ours + "/input/input10")
    return True
""")
        (self.root / "proc").mkdir(exist_ok=True)
        return subprocess.Popen([PAD, what], env=self.env)

    def choose(self, *what, steam=False):
        """steam: whether it runs, with the desktop started."""
        self.script("systemctl", '[[ $* == *thor-desktop-pad.service || -n "$STEAM" ]]')
        return subprocess.run([CONTROLLER, *what], env=self.env | {"STEAM": "1" if steam else ""},
                              capture_output=True, text=True, check=False)

    def applied(self):
        return self.log.read_text().split() if self.log.exists() else []

    def test_switches(self):
        self.assertEqual([self.start("games").wait(), self.start("chosen").wait()], [0, 0])
        self.assertEqual(self.applied(), ["ds5", "deck-uhid"])

    def test_the_choice_for_games(self):
        self.assertEqual(self.choose().stdout, "playstation\n")
        self.assertEqual(self.start("games").wait(), 0)
        self.assertEqual(self.choose("xbox").stdout, "xbox\n")
        self.assertEqual(self.choose().stdout, "xbox\n")
        self.assertEqual(self.choose("playstation").returncode, 0)
        self.assertEqual(self.applied(), ["ds5", "xbox-series", "ds5"])
        self.assertEqual(self.choose("xbox", steam=True).returncode, 0)
        self.assertEqual(self.applied(), ["ds5", "xbox-series", "ds5"])
        self.assertEqual(self.start("games").wait(), 0)
        self.assertEqual(self.applied()[3:], ["xbox-series"])
        self.assertEqual(self.choose("nintendo").returncode, 2)
        self.assertEqual(self.choose().stdout, "xbox\n")

    def test_restarts_a_stuck_inputplumber(self):
        restarts = self.root / "log.restarts"
        self.assertEqual(self.start("games", stuck="1").wait(), 0)
        self.assertEqual(self.applied(), ["ds5"] * 2)
        self.assertEqual(restarts.read_text().split("restart ")[1:], ["inputplumber.service armada-controller-type.service\n"])
        restarts.unlink()
        # So that there is something to change back.
        self.assertEqual(self.start("games").wait(), 0)
        self.assertEqual(self.start("chosen", stuck="9").wait(), 1)
        self.assertEqual(len(restarts.read_text().splitlines()), 3)

    def test_leaves_other_types_alone(self):
        for what in ("games", "chosen"):
            self.assertEqual(self.start(what, "xbox-series").wait(), 0)
        self.assertEqual(self.applied(), [])

    def test_while_steam_runs(self):
        steam = subprocess.Popen(["sleep", "2.5"])
        entry = self.root / f"proc/{steam.pid}"
        entry.mkdir(parents=True)
        (entry / "exe").symlink_to("/home/x/Steam/steamrtarm64/steam")
        pad = self.start("steam")
        steam.wait()
        self.assertEqual(self.applied(), ["deck-uhid"])
        (entry / "exe").unlink()
        self.assertEqual(pad.wait(10), 0)
        self.assertEqual(self.applied(), ["deck-uhid", "ds5"])

    def test_steam_that_never_starts(self):
        self.assertEqual(self.start("steam").wait(10), 0)
        self.assertEqual(self.applied(), ["deck-uhid", "ds5"])


class PlasmaScreensTest(Case):
    def layout(self, *setups, names=("DSI-1", "DSI-2", "DP-1")):
        """Each setup lists the priorities of the screens in it, by name."""
        return [
            {"name": "outputs", "data": [{"connectorName": name, "scale": 1.5} for name in names]},
            {"name": "setups", "data": [
                {"lidClosed": False, "outputs": [
                    {"enabled": True, "outputIndex": names.index(name), "priority": priority}
                    for name, priority in setup.items()]}
                for setup in setups]},
        ]

    def fix(self, text, device=THOR):
        """Returns the new layout, and whether Armada's first setup still counts as done."""
        layout = self.put("home/.config/kwinoutputconfig.json", text)
        done = self.put("home/.config/armada/desktop-dual-screen.done", "v1")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.root / "home"),
               "ARMADA_DEVICE_ENV": str(self.script("device-env", f"cat <<'END'{device}END"))}
        subprocess.run([SCREENS], env=env, check=True)
        return layout.read_text(), done.exists()

    def test_puts_the_top_screen_first(self):
        text, done = self.fix(json.dumps(self.layout({"DSI-1": 0, "DSI-2": 1}, {"DP-1": 0, "DSI-1": 1, "DSI-2": 2})))
        self.assertEqual(json.loads(text), self.layout({"DSI-1": 1, "DSI-2": 0}, {"DP-1": 0, "DSI-1": 2, "DSI-2": 1}))
        self.assertTrue(done)

    def test_leaves_a_good_layout_alone(self):
        before = json.dumps(self.layout({"DSI-1": 1, "DSI-2": 0}, {"DP-1": 0}))
        self.assertEqual(self.fix(before), (before, True))

    def test_has_armada_set_up_a_lost_layout_again(self):
        for text in ("", "{}", "[]", json.dumps(self.layout({"DP-1": 0}))):
            with self.subTest(text):
                self.assertEqual(self.fix(text), (text, False))

    def test_one_screen(self):
        self.assertEqual(self.fix("[]", "\nARMADA_PRIMARY_CONNECTOR=DSI-1\n"), ("[]", True))


class ChooseTest(Case):
    def choose(self, *args, current="armada-plasma.desktop"):
        fake = self.script("steamosctl", f'echo "$@" >>{self.root}/log; echo {current}')
        return subprocess.run([CHOOSE, *args], capture_output=True, text=True,
                              env={**os.environ, "ARMADA_STEAMOSCTL": str(fake)})

    def test_sets(self):
        for name, session in (("pond", "thor-pond"), ("plasma", "armada-plasma"),
                              ("mobile", "armada-plasma-mobile")):
            self.assertEqual(self.choose(name).returncode, 0)
            self.assertEqual((self.root / "log").read_text().splitlines()[-1],
                             f"set-default-desktop-session {session}.desktop")

    def test_shows(self):
        self.assertEqual(self.choose().stdout, "plasma\n")
        self.assertEqual(self.choose(current="thor-pond.desktop").stdout, "pond\n")
        self.assertEqual(self.choose(current="").stdout, "pond\n")

    def test_shows_nothing_when_it_cannot_tell(self):
        fake = self.script("steamosctl", "exit 1")
        result = subprocess.run([CHOOSE], capture_output=True, text=True, env={**os.environ, "ARMADA_STEAMOSCTL": str(fake)})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_refuses_unknown(self):
        self.assertNotEqual(self.choose("gnome").returncode, 0)
        self.assertFalse((self.root / "log").exists())


class AddChoiceTest(Case):
    def setUp(self):
        super().setUp()
        self.edits = runpy.run_path(str(ADD_CHOICE))["EDITS"]
        for name, edits in self.edits.items():
            self.put(name, "\n".join(old for old, _ in edits))

    def add(self):
        return subprocess.run([ADD_CHOICE, self.root], capture_output=True, text=True)

    def test_adds(self):
        self.assertEqual(self.add().returncode, 0)
        for name, edits in self.edits.items():
            self.assertEqual((self.root / name).read_text(), "\n".join(new for _, new in edits))

    def test_stops_when_armada_changed(self):
        name = next(iter(self.edits))
        self.put(name, "something else")
        result = self.add()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(name, result.stderr)


class ShareTest(unittest.TestCase):
    """Who gets the bottom screen."""

    def ask(self, call, windows, **state):
        state = {"uses": {}, "accepted": [], **state}
        code = (REPO / "desktop/deck/share.js").read_text().replace(".pragma library", "")
        fields = ("id", "app", "output", "full", "asked", "floating")
        given = [dict(zip(fields, (*window, *(False, "", False)[len(window) - 3:]))) for window in windows]
        code += f"""
            const windows = {json.dumps(given)}, state = {json.dumps(state)};
            console.log(JSON.stringify({call}));"""
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)

    def decide(self, *windows, **state):
        return self.ask('decide(windows, "bottom", state.uses, state.accepted)', windows, **state)

    def assertPlan(self, plan, guest=0, bring=0, leave=0):
        self.assertEqual(plan, {"guest": guest, "bring": bring, "leave": leave})

    def test_normal_apps_stay_on_top(self):
        self.assertPlan(self.decide((1, "files", "top"), (2, "files", "top")))
        self.assertPlan(self.decide((1, "files", "top"), (2, "files", "bottom")), leave=2)
        self.assertPlan(self.decide((1, "files", "top"), (2, "files", "bottom", True)), leave=2)

    def test_app_that_fills_both_screens(self):
        first = (1, "client", "top", True, "top")
        self.assertPlan(self.decide(first, (2, "client", "top", True, "bottom")), bring=2)
        self.assertPlan(self.decide(first, (2, "client", "bottom", True, "bottom")), guest=2)
        self.assertPlan(self.decide(first, (2, "client", "top", True, "bottom"), uses={"client": False}))
        self.assertPlan(self.decide(first, (2, "client", "bottom", True, "bottom"), uses={"client": False}), leave=2)
        # Whichever comes first.
        self.assertPlan(self.decide((2, "client", "top", True, "top"), (1, "client", "top", True, "bottom")), bring=1)

    def test_full_screen_app_that_chose_the_wrong_screen(self):
        self.assertPlan(self.decide((1, "game", "top", True, "bottom")))
        self.assertPlan(self.decide((1, "game", "bottom", True, "bottom")), leave=1)
        self.assertPlan(self.decide((1, "game", "top"), (2, "game", "top", True, "bottom")))
        self.assertPlan(self.decide((1, "game", "top", True, "bottom"), (2, "game", "top", True, "bottom")))

    def test_first_window_comes_back(self):
        self.assertPlan(self.decide((2, "client", "bottom", True, "bottom"), accepted=[2]), guest=2)

    def test_app_with_two_normal_windows(self):
        uses = {"emulator": True}
        first = (1, "emulator", "top")
        self.assertPlan(self.decide(first, uses=uses))
        self.assertPlan(self.decide(first, (2, "emulator", "top", False, "", True), uses=uses))
        self.assertPlan(self.decide(first, (3, "emulator", "top"), uses=uses), bring=3)
        self.assertPlan(self.decide(first, (3, "emulator", "bottom"), uses=uses), bring=3)
        self.assertPlan(self.decide(first, (3, "emulator", "bottom", True), uses=uses, accepted=[3]), guest=3)
        # It has the bottom screen already, whatever opened first.
        self.assertPlan(self.decide((1, "emulator", "bottom", True), (3, "emulator", "top", True), uses=uses), guest=1)
        # Dragged back to the top screen.
        self.assertPlan(self.decide(first, (3, "emulator", "top", True), uses=uses, accepted=[3]))

    def test_other_windows_still_leave(self):
        self.assertPlan(self.decide((1, "client", "top", True), (2, "client", "bottom", True), (3, "files", "bottom")),
                        guest=2, leave=3)

    def test_search(self):
        def search(text):
            names = ["Dolphin", "Firefox", "kitty", "Pond Settings", "Steam", "Test Fire"]
            return self.ask(f"search({json.dumps(names)}, {json.dumps(text)}, name => name)", [])
        self.assertEqual(len(search(" ")), 6)
        self.assertEqual(search("s"), ["Pond Settings", "Steam", "Test Fire"])
        self.assertEqual(search("FI"), ["Firefox", "Test Fire"])
        self.assertEqual(search("tt"), ["kitty", "Pond Settings"])
        self.assertEqual(search("x y"), [])

    def test_choice(self):
        def choice(windows, guest, top, **state):
            return self.ask(f"choice(windows, {guest}, {top}, state.uses)", windows, **state)
        one, two = (1, "files", "top"), (2, "files", "top")
        self.assertEqual(choice([one], 0, 1), "")
        self.assertEqual(choice([one, two], 0, 1), "files")
        self.assertEqual(choice([one], 0, 1, uses={"files": False}), "files")
        self.assertEqual(choice([one, (3, "client", "bottom")], 3, 1), "client")
        self.assertEqual(choice([one], 0, 0), "")


if __name__ == "__main__":
    unittest.main()
