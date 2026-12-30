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

    def test_our_panels_have_no_values_of_their_own(self):
        desktop = THEME.parent
        # The setup's large keys and the picture of the Thor are drawn to their own measures.
        own = {"ControllerMap.qml", "PinPad.qml", "Setup.qml"}
        files = [*desktop.glob("deck/*.qml"), *desktop.glob("updates/*.qml"), desktop / "game-mode.qml"]
        for file in files:
            if file.name not in own:
                with self.subTest(file.name):
                    self.assertEqual(re.findall(r'pixelSize: *\d+|"#[0-9A-Fa-f]{6,8}"', file.read_text()), [])


if __name__ == "__main__":
    unittest.main()
