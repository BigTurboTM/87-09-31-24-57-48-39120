"""Tests for the desktop's own scripts. desktop/test runs the desktop itself."""

import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SESSION = REPO / "rootfs/usr/libexec/thor/pond-session"
CHOOSE = REPO / "rootfs/usr/bin/thor-desktop"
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
        self.niri = self.root / "home/.config/niri"

    def start(self, device=THOR, valid=True):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root / "home"),
            "THOR_POND": str(self.root / "pond"),
            "ARMADA_DEVICE_ENV": str(self.script("device-env", f"cat <<'END'{device}END")),
            "THOR_NIRI": "/bin/true" if valid else str(self.script("niri", '! grep -q broken "$3"')),
            "THOR_NIRI_SESSION": str(self.script("niri-session", f"env >{self.root}/env")),
            "ARMADA_SYSTEMCTL": "/bin/true",
            "ARMADA_TOUCHSCREEN_INHIBIT": str(self.script("inhibit", f'echo "$@" >{self.root}/inhibit.log')),
        }
        subprocess.run([SESSION], env=env, check=True)

    def test_first_start(self):
        self.start()
        device = (self.niri / "shell/device.kdl").read_text()
        self.assertIn('device "top_touchscreen" { map-to-output "DSI-2"; }', device)
        self.assertIn('device "bottom_touchscreen" { map-to-output "DSI-1"; }', device)
        self.assertEqual((self.niri / "config.kdl").read_text(), "pond config")
        self.assertEqual((self.niri / "cfg/misc.kdl").read_text(), "pond misc")
        display = (self.niri / "cfg/display.kdl").read_text()
        self.assertIn('output "DSI-2" {', display)
        self.assertIn('output "DSI-1" {', display)
        self.assertEqual((self.root / "inhibit.log").read_text(), "bottom_touchscreen 0\n")
        self.assertIn(f"XDG_CONFIG_DIRS={self.root}/pond/xdg:", (self.root / "env").read_text())

    def test_keeps_the_users_settings(self):
        self.start()
        for name in ("display", "misc"):
            (self.niri / f"cfg/{name}.kdl").write_text("mine")
        (self.niri / "shell/device.kdl").write_text("old")
        self.start()
        for name in ("display", "misc"):
            self.assertEqual((self.niri / f"cfg/{name}.kdl").read_text(), "mine")
        self.assertIn("top_touchscreen", (self.niri / "shell/device.kdl").read_text())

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
        self.assertEqual((self.niri / "cfg/display.kdl").read_text().count("output "), 1)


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
            self.put(name, "".join(old for old, _ in edits))

    def add(self):
        return subprocess.run([ADD_CHOICE, self.root], capture_output=True, text=True)

    def test_adds(self):
        self.assertEqual(self.add().returncode, 0)
        for name, edits in self.edits.items():
            self.assertEqual((self.root / name).read_text(), "".join(new for _, new in edits))

    def test_stops_when_armada_changed(self):
        name = next(iter(self.edits))
        self.put(name, "something else")
        result = self.add()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(name, result.stderr)


if __name__ == "__main__":
    unittest.main()
