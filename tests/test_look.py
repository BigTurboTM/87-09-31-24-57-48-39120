"""Tests for the values that all parts of the look share."""

import re
import runpy
import unittest
from pathlib import Path

THEME = Path(__file__).resolve().parent.parent / "desktop/theme"
FILL = runpy.run_path(str(THEME / "fill.py"))


class Look(unittest.TestCase):
    def test_every_value_can_be_used_elsewhere(self):
        lines = re.findall(r"readonly property \w+ (\w+):", (THEME / "Look.qml").read_text())
        self.assertEqual(sorted(FILL["values"]()), sorted(lines))

    def test_forms(self):
        self.assertEqual(FILL["fill"]("@window@ @window:rgb@ @low@ @panelRadius@px @font@"),
                         "#202022 32,32,34 rgba(255, 255, 255, 0.07) 16px Inter")

    def test_mistakes_stop_the_build(self):
        for text in ("@windwo@", "@low:rgb@", "@font:rgb@"):
            with self.subTest(text), self.assertRaises(SystemExit):
                FILL["fill"](text)

    def test_files_are_filled(self):
        for name in ("kdeglobals", "kitty.conf"):
            with self.subTest(name):
                text = FILL["fill"]((THEME / name).read_text())
                self.assertNotIn("@", text)
                self.assertGreater(len(text), 500)


if __name__ == "__main__":
    unittest.main()
