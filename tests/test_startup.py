"""Tests what the startup picture says in Game Mode, against the shape of Armada's script."""
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

WORDS = Path(__file__).parent.parent / "startup/words.py"
RUN = "usr/libexec/armada/armada-splash-run"


class Words(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(WORDS))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, edits in self.module["EDITS"].items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(old if old.endswith("\n") else old + "\n" for old, _ in edits), encoding="utf-8")

    def test_steam_progress(self):
        new = next(new for old, new in self.module["EDITS"][RUN] if "Valve" in old)
        for raw, said in (("[ 45%] Downloading update (12 of 200 MB)...", "Updating Steam, 45%"),
                          ("[100%] Download complete.", "Updating Steam, 100%"),
                          ("[----] Extracting package...", "Updating Steam")):
            script = 'say() { printf %s "$*"; }\nraw=$1\ncase "$raw" in\n' + new + "esac\n"
            got = subprocess.run(["bash", "-c", script, "-", raw], capture_output=True, text=True, check=True).stdout
            self.assertEqual(got, said)

    def test_nothing_technical_is_left(self):
        self.module["main"](self.root)
        text = "".join(path.read_text(encoding="utf-8") for path in self.root.rglob("*") if path.is_file())
        for word in ("Armada\\n", "Preparing", "Waiting for", "launch failed", "Starting Steam"):
            self.assertNotIn(word, text)

    def test_stops_when_armada_changes_its_words(self):
        (self.root / RUN).write_text("something else\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.module["main"](self.root)


if __name__ == "__main__":
    unittest.main()
