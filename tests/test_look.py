"""Tests for the values that all parts of the look share."""

import json
import re
import runpy
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

THEME = Path(__file__).resolve().parent.parent / "desktop/theme"
FILL = runpy.run_path(str(THEME / "fill.py"))


class Look(unittest.TestCase):
    def test_every_value_can_be_used_elsewhere(self):
        lines = re.findall(r"readonly property \w+ (\w+):", (THEME / "Look.qml").read_text())
        self.assertEqual(sorted(FILL["values"]()), sorted(lines))

    def test_forms(self):
        self.assertEqual(FILL["fill"]("@window@ @window:rgb@ @low@ @low:argb@ @menu:argb@ @panelRadius@px @font@"),
                         "#202022 32,32,34 rgba(255, 255, 255, 0.07) #12ffffff #ff2e2e30 16px Inter")

    def test_mistakes_stop_the_build(self):
        for text in ("@windwo@", "@low:rgb@", "@font:rgb@"):
            with self.subTest(text), self.assertRaises(SystemExit):
                FILL["fill"](text)

    def test_files_are_filled(self):
        for name in ("kdeglobals", "kitty.conf", "editor.theme", "gtk.css", "files/kwriterc", "qt/look.h.in",
                     "union/contents/css/glass.css"):
            with self.subTest(name):
                text = FILL["fill"]((THEME / name).read_text())
                self.assertIsNone(re.search(r"@\w+(:\w+)?@", text))
                self.assertGreater(len(text), 300)

    def test_editor_theme_is_json(self):
        self.assertIn("text-styles", json.loads(FILL["fill"]((THEME / "editor.theme").read_text())))

    def test_icons(self):
        with tempfile.TemporaryDirectory() as root:
            breeze, out = Path(root, "breeze"), Path(root, "out")
            for name in ("places/64/folder.svg", "places/64/folder-music.svg", "mimetypes/64/application-pdf.svg"):
                (breeze / name).parent.mkdir(parents=True, exist_ok=True)
                (breeze / name).write_text("<svg/>")
            out.mkdir()
            subprocess.run(["python3", "-I", THEME / "icons.py", breeze, out], check=True)
            for name in ("places/64/folder.svg", "mimetypes/64/application-pdf.svg"):
                ET.parse(out / name)
            index = (out / "index.theme").read_text()
            for folder in re.search("Directories=(.+)", index)[1].split(","):
                self.assertTrue((out / folder).is_dir(), folder)


if __name__ == "__main__":
    unittest.main()
