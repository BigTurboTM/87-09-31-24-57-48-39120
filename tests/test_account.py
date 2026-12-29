"""Tests for the name and the PIN, and for giving the PIN to Android."""

import ctypes
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ACCOUNT = REPO / "rootfs/usr/libexec/thor/account"
USE_PIN = REPO / "build/use-pin.py"


def crypt():
    try:
        library = ctypes.CDLL("libcrypt.so.2")
    except OSError:
        library = ctypes.CDLL("libcrypt.so.1")
    library.crypt.restype = ctypes.c_char_p
    return lambda password, setting: library.crypt(password.encode(), setting.encode()).decode()


CRYPT = crypt()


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


class AccountTest(Case):
    def setUp(self):
        super().setUp()
        self.log = self.put("log", "")
        self.password("armada")
        shadow = self.root / "shadow"
        self.put("tools/chpasswd", f'#!/bin/sh\n[ "$1" = -e ] || exit 1\nIFS=: read -r name hash\n'
                                   f'echo "$name:$hash:1::::::" >{shadow}\necho "chpasswd" >>{self.log}\n', 0o755)
        for tool in "usermod", "systemctl":
            self.put(f"tools/{tool}", f'#!/bin/sh\necho "{tool} $*" >>{self.log}\n', 0o755)

    def password(self, password):
        self.put("shadow", f"root:*::0:::::\narmada:{CRYPT(password, '$5$saltsalt$')}:1::::::\n")

    def is_password(self, password):
        scrambled = (self.root / "shadow").read_text().split("armada:")[1].split(":")[0]
        return CRYPT(password, scrambled) == scrambled

    def account(self, **asked):
        env = {"THOR_SHADOW": str(self.root / "shadow"), "THOR_LIB_DIR": str(self.root / "lib"),
               "THOR_TOOLS": f"{self.root}/tools:/usr/bin:/bin", "PATH": os.environ["PATH"]}
        done = subprocess.run([ACCOUNT], input=json.dumps(asked), env=env, capture_output=True, text=True, check=False)
        answer = json.loads(done.stdout)
        self.assertEqual(done.returncode != 0, "error" in answer, done.stderr)
        return answer.get("error")

    def test_the_first_pin_replaces_armadas_password(self):
        self.assertIsNone(self.account(pin="1234"))
        self.assertTrue(self.is_password("1234"))
        pin = self.root / "lib/pin"
        self.assertEqual((pin.read_text(), pin.stat().st_mode & 0o777), ("1234\n", 0o600))
        self.assertIn("systemctl start --no-block thor-android-pin.service", self.log.read_text())

    def test_another_pin_needs_the_old_one(self):
        self.password("1234")
        self.assertEqual(self.account(pin="5678"), "old")
        self.assertEqual(self.account(pin="5678", old="4321"), "old")
        self.assertTrue(self.is_password("1234"))
        self.assertFalse((self.root / "lib/pin").exists())
        self.assertIsNone(self.account(pin="5678", old="1234"))
        self.assertTrue(self.is_password("5678"))

    def test_only_checks_without_a_new_pin(self):
        self.password("a word")
        self.assertEqual(self.account(old="another"), "old")
        self.assertIsNone(self.account(old="a word"))
        self.assertEqual(self.log.read_text(), "")

    def test_takes_nothing_but_4_to_8_digits(self):
        for pin in "", "123", "123456789", "12a4", "1234\n", "١٢٣٤":
            with self.subTest(pin):
                self.assertEqual(self.account(pin=pin), "pin")
        self.assertTrue(self.is_password("armada"))

    def test_names(self):
        self.assertIsNone(self.account(name=" Shän T "))
        self.assertEqual(self.log.read_text(), "usermod -c Shän T armada\n")
        for name in "a:b", "a\nb", "a,b", "x" * 41:
            with self.subTest(name):
                self.assertEqual(self.account(name=name), "name")

    def test_says_when_it_did_not_work(self):
        self.put("tools/chpasswd", "#!/bin/sh\nexit 1\n", 0o755)
        self.assertEqual(self.account(pin="1234"), "failed")
        self.assertFalse((self.root / "lib/pin").exists())


class UsePinTest(Case):
    def test_limits_ssh_only_where_it_knows_the_file(self):
        self.put("usr/lib64/security/pam_faillock.so", "")
        (self.root / "etc/sudoers.d").mkdir(parents=True)
        sshd = self.put("etc/pam.d/sshd", "#%PAM-1.0\nauth       substack     password-auth\naccount    required     pam_nologin.so\n")
        subprocess.run([USE_PIN, self.root], check=True)
        self.assertEqual(sshd.read_text().count("pam_faillock.so"), 3)
        self.assertTrue(sshd.read_text().endswith("account    required     pam_nologin.so\n"))
        self.assertNotEqual(subprocess.run([USE_PIN, self.root], capture_output=True, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
