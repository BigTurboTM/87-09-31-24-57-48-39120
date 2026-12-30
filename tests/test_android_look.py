"""The apps in desktop/android/look are what their sources say, and fit niri's glass."""

import hashlib
import pathlib
import re
import unittest
import zipfile

REPO = pathlib.Path(__file__).parent.parent
LOOK = REPO / "desktop/android/look"


def built_from(part):
    """As build.sh works it out."""
    files = sorted(str(path.relative_to(LOOK)) for folder in (part, "shared")
                   for path in (LOOK / folder).rglob("*") if path.is_file())
    lines = "".join(f"{hashlib.sha256((LOOK / name).read_bytes()).hexdigest()}  {name}\n" for name in files)
    return hashlib.sha256(lines.encode()).hexdigest()


class Look(unittest.TestCase):
    def test_apps_are_up_to_date(self):
        for part in ("android", "systemui"):
            with zipfile.ZipFile(LOOK / f"thor-look-{part}.apk") as app:
                self.assertEqual(app.read("sources").decode().strip(), built_from(part), f"run build.sh for {part}")

    def test_glass_has_the_same_sizes(self):
        patch = (REPO / "desktop/patches/niri-prompt-glass.patch").read_text()
        sheet = (LOOK / "android/res/layout/autofill_save.xml").read_text()
        card = (LOOK / "systemui/res/layout/auth_credential_password_view.xml").read_text()
        margin = re.search(r"PROMPT_SHEET_MARGIN: f64 = (\d+)\.", patch)[1]
        width, height = re.search(r"PROMPT_CARD: \(f64, f64\) = \((\d+)\., (\d+)\.\)", patch).groups()
        self.assertIn(f'android:padding="{margin}dp"', sheet)
        inner = card[card.index("<LinearLayout"):]
        self.assertEqual(re.findall(r'layout_(?:width|height)="(\d+)dp"', inner)[:2], [width, height])


if __name__ == "__main__":
    unittest.main()
