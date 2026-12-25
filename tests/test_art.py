"""Tests for thor-art, which colors the picture in a new terminal."""

import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "rootfs/usr/bin/thor-art"
ART = REPO / "rootfs/usr/share/thor/terminal-art"
DETAILS = REPO / "desktop/fastfetch.jsonc"
tool = runpy.run_path(str(SCRIPT))


def chunks(png):
    at = 8
    while at < len(png):
        size = int.from_bytes(png[at:at + 4], "big")
        yield png[at + 4:at + 8], png[at + 8:at + 8 + size], int.from_bytes(png[at + 8 + size:at + 12 + size], "big")
        at += 12 + size


class Colors(unittest.TestCase):
    def test_takes_the_second_color(self):
        blue, orange = (30, 60, 140), (220, 130, 50)
        r, g, b = tool["readable"](tool["second_color"]([blue] * 70 + [orange] * 30))
        self.assertGreater(r, b + 40)

    def test_dark_colors_become_readable_and_greys_stay_grey(self):
        for color in ("000000", "050510", "200000", "808080", "ffffff"):
            self.assertGreater(sum(tool["from_sky"](color)) / 3, 140, color)
        grey = tool["from_sky"]("404040")
        self.assertLess(max(grey) - min(grey), 3)

    def test_a_single_color_is_fine(self):
        tool["readable"](tool["second_color"]([(0, 0, 0)] * 50))


class Details(unittest.TestCase):
    def test_everything_takes_the_color(self):
        old = DETAILS.read_text()
        new = tool["recolor"](old, (10, 20, 30))
        self.assertEqual(old.count("38;2;"), new.count("38;2;10;20;30m") + new.count("38;2;7;14;21"))
        self.assertIn("38;2;10;20;30m", new)
        self.assertNotEqual(old.split("q=2;")[1][:60], new.split("q=2;")[1][:60])


class Picture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.picture = self.home / ".cache/thor/terminal-art.png"

    def run_tool(self, *args):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home), "THOR_ART": str(ART), "THOR_DETAILS": str(DETAILS)}
        return subprocess.run([sys.executable, SCRIPT, *args], env=env, text=True, capture_output=True)

    def test_only_the_palette_changes(self):
        mono = (ART / "mono.png").read_bytes()
        before, after = list(chunks(mono)), list(chunks(tool["tint"](mono, (200, 100, 50))))
        self.assertEqual(len(before), len(after))
        for old, new in zip(before, after):
            self.assertEqual(new[2], zlib.crc32(new[0] + new[1]))
            self.assertEqual(old[0] == b"PLTE", old != new)

    def test_switches_between_both_versions(self):
        self.assertEqual(self.run_tool().stdout, "mono\n")
        self.assertEqual(self.run_tool("update").returncode, 0)
        mono = self.picture.stat().st_size
        self.run_tool("color")
        self.run_tool("update")
        self.assertEqual(self.picture.read_bytes(), (ART / "color.png").read_bytes())
        self.run_tool("mono")
        self.run_tool("update")
        self.assertEqual(self.picture.stat().st_size, mono)

    def test_a_lost_or_broken_wallpaper_choice_gives_the_sky(self):
        saved = self.home / ".config/pond-interface/wallpaper.json"
        saved.parent.mkdir(parents=True)
        for text in ("{", "[]", json.dumps({"mode": "custom", "path": "/gone.jpg"})):
            saved.write_text(text)
            result = self.run_tool("update")
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            self.assertTrue(self.picture.exists())
            self.picture.unlink()

    def test_does_nothing_when_nothing_changed(self):
        self.run_tool("color")
        self.run_tool("update")
        self.picture.write_text("kept")
        self.run_tool("update")
        self.assertEqual(self.picture.read_text(), "kept")


if __name__ == "__main__":
    unittest.main()
