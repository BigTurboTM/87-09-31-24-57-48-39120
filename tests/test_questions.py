"""Tests for the program that asks the questions of others in our dialog."""

import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

QUESTIONS = Path(__file__).resolve().parent.parent / "rootfs/usr/libexec/thor/questions"


class QuestionsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "thor").mkdir()
        for name in ("zenity", "kdialog"):
            (self.root / name).symlink_to(QUESTIONS)
            real = self.root / "real" / name
            real.parent.mkdir(exist_ok=True)
            real.write_text('#!/bin/bash\necho "real ${0##*/} $*"\nexit 7\n')
            real.chmod(0o755)
        self.asked = None

    def desktop(self, button, text=""):
        """Answers one question. None closes the connection, and "never" leaves it open."""
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(self.root / "thor/ask"))
        server.listen()
        self.addCleanup(server.close)

        def serve():
            connection, _ = server.accept()
            with connection, connection.makefile("rwb") as file:
                self.asked = json.loads(file.readline())
                if button == "never":
                    file.readline()
                elif button is not None:
                    file.write(json.dumps({"button": button, "text": text}).encode() + b"\n")
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()

    def run_as(self, name, *args):
        done = subprocess.run([self.root / name, *args], capture_output=True, text=True, check=False, timeout=20,
                              env={"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(self.root), "THOR_REAL_DIALOGS": str(self.root / "real")})
        return done.returncode, done.stdout

    def test_zenity_question(self):
        self.desktop(1)
        self.assertEqual(self.run_as("zenity", "--question", "--title=Close?", "--text", "<b>4</b> tabs &amp; 1 window\\nare open",
                                     "--ok-label", "_Close", "--width=300"), (0, ""))
        self.assertEqual(self.asked, {"kind": "question", "value": "", "title": "Close?", "text": "4 tabs & 1 window\nare open",
                                      "buttons": ["No", "Close"], "main": 1, "cancel": 0})

    def test_zenity_buttons(self):
        for button, expected in ((0, (1, "")), (1, (1, "Later\n")), (2, (0, ""))):
            with self.subTest(button):
                self.desktop(button)
                self.assertEqual(self.run_as("zenity", "--question", "--text=Now?", "--extra-button", "Later"), expected)
                self.assertEqual(self.asked["buttons"], ["No", "Later", "Yes"])
                self.assertEqual((self.asked["title"], self.asked["text"]), ("Now?", ""))
                (self.root / "thor/ask").unlink()

    def test_zenity_text(self):
        self.desktop(1, "typed")
        self.assertEqual(self.run_as("zenity", "--entry", "--entry-text", "before"), (0, "typed\n"))
        self.assertEqual((self.asked["kind"], self.asked["value"]), ("text", "before"))

    def test_zenity_markup(self):
        self.desktop(0)
        self.run_as("zenity", "--info", "--no-markup", "--text", "a <b>")
        self.assertEqual(self.asked["title"], "a <b>")
        (self.root / "thor/ask").unlink()
        self.desktop(0)
        self.run_as("zenity", "--info", "--text", "1 < 2 & 3 > 2")
        self.assertEqual(self.asked["title"], "1 < 2 & 3 > 2")

    def test_zenity_timeout(self):
        self.desktop("never")
        self.assertEqual(self.run_as("zenity", "--question", "--timeout", "1"), (5, ""))

    def test_kdialog(self):
        for args, button, code, buttons in (
                (["--yesno", "Sure?"], 0, 1, ["No", "Yes"]),
                (["--warningcontinuecancel", "Sure?", "--continue-label", "&Delete"], 0, 2, ["Cancel", "Delete"]),
                (["--yesnocancel", "Sure?"], 0, 2, ["Cancel", "No", "Yes"]),
                (["--yesnocancel", "Sure?"], 2, 0, ["Cancel", "No", "Yes"]),
                (["--error", "Sure?"], 0, 0, ["OK"])):
            with self.subTest(args):
                self.desktop(button)
                self.assertEqual(self.run_as("kdialog", *args), (code, ""))
                self.assertEqual((self.asked["buttons"], self.asked["title"]), (buttons, "Sure?"))
                (self.root / "thor/ask").unlink()

    def test_kdialog_input(self):
        self.desktop(1, "new")
        self.assertEqual(self.run_as("kdialog", "--inputbox", "Name", "old"), (0, "new\n"))
        self.assertEqual((self.asked["kind"], self.asked["value"]), ("text", "old"))

    def test_the_real_ones(self):
        for name, args in (("zenity", ["--list", "--column", "a"]), ("zenity", ["--question", "--unknown"]), ("zenity", ["--version"]),
                           ("kdialog", ["--menu", "x", "a", "b"]), ("kdialog", ["--yesno", "Sure?", "--dontagain", "f:e"]),
                           # Nobody listens, as in Plasma.
                           ("zenity", ["--question", "--text=x y"])):
            with self.subTest(args):
                self.assertEqual(self.run_as(name, *args), (7, f"real {name} {' '.join(args)}\n"))

    def test_the_desktop_ends(self):
        self.desktop(None)
        self.assertEqual(self.run_as("zenity", "--info"), (7, "real zenity --info\n"))

    def test_askpass(self):
        askpass = [QUESTIONS, "askpass", "PIN: "]
        env = {"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(self.root)}
        self.desktop(1, "1205")
        self.assertEqual(subprocess.run(askpass, env=env, capture_output=True, text=True, check=False).stdout, "1205\n")
        self.assertEqual(self.asked["kind"], "pin")
        self.assertIn(os.getpid(), [program["pid"] for program in self.asked["family"]])
        (self.root / "thor/ask").unlink()
        self.assertNotEqual(subprocess.run(askpass, env=env, capture_output=True, check=False).returncode, 0)

    def test_family(self):
        script = self.root / "backup"
        script.write_text(f"#!/bin/bash\nsh -c '{QUESTIONS} family $PPID; :'\n")
        script.chmod(0o755)
        # A shell in between isn't worth a name.
        starts = f"import subprocess; subprocess.run(['bash', '-c', '{script}; :'])"
        found = json.loads(subprocess.run(["python3", "-c", starts], capture_output=True, text=True, check=True).stdout)
        self.assertEqual([program["name"] for program in found][:2], ["backup", "python3"])
        found = json.loads(subprocess.run(["bash", "-c", f"{script}; :"], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(found[1]["pid"], os.getpid())
        # The session itself has no name, so what it started is named.
        wait = self.root / "wait"
        wait.write_text("input()\n")
        with subprocess.Popen(["bash", "-c", f"exec -a pkexec python3 {wait}"], stdin=subprocess.PIPE) as asker:
            while Path(f"/proc/{asker.pid}/cmdline").read_bytes()[:6] != b"pkexec":
                time.sleep(0.01)
            found = json.loads(subprocess.run([QUESTIONS, "family", "1", str(asker.pid)], capture_output=True, text=True, check=True).stdout)
            asker.communicate(b"\n")
        self.assertEqual(found[0]["name"], "wait")
        for wrong in ("0", "x", "99999999"):
            self.assertEqual(subprocess.run([QUESTIONS, "family", wrong], capture_output=True, text=True, check=True).stdout, "[]\n")


if __name__ == "__main__":
    unittest.main()
