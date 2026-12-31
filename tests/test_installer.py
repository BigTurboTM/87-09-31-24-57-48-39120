"""Tests the installer's check: the partition table reader on made-up disks, and what the app concludes from it."""
import os
import re
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

INSTALLER = Path(__file__).resolve().parent.parent / "installer"
GB = 1000**3


def table(sector, sectors, parts, spare=False, count=128):
    """One copy of a GPT, header first: parts are (name, first, last)."""
    entries = b"".join(
        bytes([1] * 16) + bytes([i + 1] * 16) + struct.pack("<QQQ", first, last, 0) + name.encode("utf-16le").ljust(72, b"\0")
        for i, (name, first, last) in enumerate(parts)
    ).ljust(count * 128, b"\0")
    size = count * 128 // sector
    here, other = (sectors - 1, 1) if spare else (1, sectors - 1)
    at = sectors - 1 - size if spare else 2
    fields = [b"EFI PART", 0x10000, 92, 0, 0, here, other, 2 + size, sectors - 2 - size, bytes([7] * 16), at, count, 128,
              zlib.crc32(entries)]
    header = struct.pack("<8sIIIIQQQQ16sQIII", *fields)
    fields[3] = zlib.crc32(header)
    return struct.pack("<8sIIIIQQQQ16sQIII", *fields).ljust(sector, b"\0"), at, entries


class Table(unittest.TestCase):
    PARTS = [("misc", 100, 199), ("userdata", 200, 999)]
    LINUX = [("ARMADA", 1000, 1099), ("ARMADA_BOOT", 1100, 1199), ("ARMADA_ROOT", 1200, 1899)]

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.helper = Path(cls.dir.name) / "check"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-o", cls.helper,
                        INSTALLER / "helper/check.c"], check=True)

    def check(self, parts, sector=512, spare_parts=None, damage=None):
        sectors = 2000
        disk = bytearray(sector * sectors)
        for spare, listed in ((False, parts), (True, parts if spare_parts is None else spare_parts)):
            header, at, entries = table(sector, sectors, listed, spare)
            here = (sectors - 1 if spare else 1) * sector
            disk[here:here + sector] = header
            disk[at * sector:at * sector + len(entries)] = entries
        for at in damage or ():
            disk[at] ^= 1
        image = Path(self.dir.name) / "disk"
        image.write_bytes(disk)
        answer = subprocess.run([self.helper, "table", image], check=True, capture_output=True, text=True,
                                env=dict(os.environ, SECTOR=str(sector))).stdout
        self.assertEqual(image.read_bytes(), disk)
        self.assertEqual(answer.count("\n"), 1)
        return dict(pair.split("=", 1) for pair in answer.strip().split("|"))

    def test_stock(self):
        for sector in 512, 4096:
            found = self.check(self.PARTS, sector)
            self.assertEqual(found["table"], "good")
            self.assertEqual(found["userdata_size"], str(800 * sector))
            self.assertEqual((found["after_userdata"], found["free_slots"]), ("", "126"))

    def test_linux(self):
        found = self.check(self.PARTS + self.LINUX, 4096)
        self.assertEqual(found["after_userdata"], "ARMADA,ARMADA_BOOT,ARMADA_ROOT")
        self.assertEqual(found["after_size"], str(900 * 4096))

    def test_damage(self):
        self.assertEqual(self.check(self.PARTS, damage=[512 + 60])["table"], "main copy damaged")
        self.assertEqual(self.check(self.PARTS, damage=[1024 + 5])["table"], "main copy damaged")
        self.assertEqual(self.check(self.PARTS, damage=[1999 * 512 + 60])["table"], "spare copy damaged")
        self.assertEqual(self.check(self.PARTS, damage=[512, 1999 * 512])["table"], "none")
        self.assertEqual(self.check(self.PARTS, spare_parts=self.PARTS[:1])["table"], "copies differ")

    def test_two_userdatas(self):
        self.assertEqual(self.check(self.PARTS + [("userdata", 1000, 1100)])["userdatas"], "2")


class Report(unittest.TestCase):
    STOCK = {
        "uid": 0, "data_type": "f2fs", "data_map": "encrypted", "data_size": 230 * GB, "data_used": 60 * GB,
        "f2fs_blocks": 230 * GB // 4096, "userdata_size": 230 * GB, "f2fs_section": 512, "f2fs_copies": "same", "shrink": "yes",
        "disk_size": 256 * GB, "table": "good", "free_slots": 40, "userdatas": 1, "after_userdata": "", "after_size": 0,
        "write_disk": "yes", "write_abl_a": "yes", "write_abl_b": "yes", "write_misc": "yes", "abl_a": "other",
        "abl_b": "other", "end": 1,
    }

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        subprocess.run(["javac", "-d", cls.dir.name, "-sourcepath", INSTALLER / "app/src", INSTALLER / "test/PrintReport.java", INSTALLER / "test/PrintWords.java"],
                       check=True, capture_output=True)

    def report(self, model="AYN Thor", chip="QCS8550", answer=None, **changes):
        if answer is None:
            answer = "|".join(f"{key}={value}" for key, value in (self.STOCK | changes).items() if value is not None) + "\n"
        out = subprocess.run(["java", "-cp", self.dir.name, "io.github.bigturbotm.installer.PrintReport", model, chip,
                              answer, *sorted((INSTALLER / "handhelds").glob("*.json"))], check=True, capture_output=True, text=True).stdout.splitlines()
        rows = {title: (state, text) for state, title, text in (line.split("|", 2) for line in out[:-2])}
        self.advice = out[-2] if rows else None
        return rows, out[-1]

    def refuses(self, row, advice, **changes):
        rows, verdict = self.report(**changes)
        self.assertEqual(self.advice, advice)
        self.assertEqual((rows[row][0], verdict), ("BAD", "NOT READY"), rows)

    def test_stock(self):
        rows, verdict = self.report()
        self.assertEqual(verdict, "READY")
        self.assertEqual({state for state, _ in rows.values()}, {"GOOD"})
        self.assertEqual(rows["Space"][1], "154 GB")

    def test_linux_is_replaced(self):
        linux = dict(after_userdata="ARMADA,ARMADA_BOOT,ARMADA_ROOT", after_size=120 * GB)
        rows, verdict = self.report(**linux)
        self.assertEqual((rows["Installed system"][0], verdict), ("NOTE", "READY"))
        self.assertEqual(rows["Space"][1], "120 GB")
        # Neither shrinking nor free space in Android is needed then.
        self.assertEqual(self.report(**linux, shrink="Permission denied", data_used=229 * GB)[1], "READY")

    def test_real_thor(self):
        # What a real one answered, on AYN's firmware 1.0.0.377.
        rows, verdict = self.report(answer=(INSTALLER / "test/thor-answer.txt").read_text())
        self.assertEqual(verdict, "READY", rows)
        self.assertEqual(rows["Space"][1], "907 GB")

    def test_android_was_shrunk_before(self):
        # The same Thor without Linux, after an install that stopped once Android had made room.
        rows, verdict = self.report(answer=(INSTALLER / "test/thor-shrunk-answer.txt").read_text())
        self.assertEqual(verdict, "READY", rows)
        self.assertEqual(rows["Space"], ("GOOD", "972 GB"))

    def test_refusals(self):
        firmware = "This firmware doesn't let the app install."
        table = "The partition table can't be used."
        storage = "Android's storage has a format that this app can't change."
        self.refuses("Device", "This device isn't supported yet.", model="AYN Thor Lite", chip="SM8250")
        self.refuses("Root", firmware, uid=2000)
        self.refuses("Boot menu", firmware, write_abl_b="Permission denied")
        self.refuses("Partitions", table, table="copies differ")
        self.refuses("Partitions", "The partition table is full.", free_slots=2)
        self.refuses("Partitions", firmware, write_disk=None)
        self.refuses("Installed system", "Remove the other installed system first.", after_userdata="something", after_size=GB)
        self.refuses("Installed system", "The storage can't be read.", after_userdata=None)
        self.refuses("Android storage", storage, data_type="ext4")
        self.refuses("Android storage", storage, data_map="partial")
        self.refuses("Android storage", storage, f2fs_blocks=0)
        self.refuses("Shrinking", "Android can't make room.", shrink="Inappropriate ioctl for device")
        self.refuses("Space", "Free up 1 GB in Android.", data_used=183 * GB)
        # Half a gigabyte more would not do.
        self.refuses("Space", "Free up 9 GB in Android.", data_used=190 * GB + GB // 2)
        self.refuses("Space", "The space of the installed system is 12 GB too small.",
                     after_userdata="ARMADA,ARMADA_BOOT,ARMADA_ROOT", after_size=20 * GB)
        self.assertEqual(self.report(data_used=182 * GB)[1], "READY")
        self.assertEqual(self.advice, "null")

    def words(self, *problems):
        return subprocess.run(["java", "-cp", self.dir.name, "io.github.bigturbotm.installer.PrintWords",
                               *(part for problem in problems for part in problem)],
                              check=True, capture_output=True, text=True).stdout.splitlines()

    def test_every_problem_has_words(self):
        source = (INSTALLER / "helper/install.c").read_text()
        codes = set(re.findall(r'\bfail\((?:[^";]*\? )?"(\w+)"', source)) | {"full", "check", "shrink", "small", "layout"}
        for file in (INSTALLER / "app/src").rglob("*.java"):
            codes |= set(re.findall(r'new Problem\("(\w+)"', file.read_text()))
        self.assertGreater(len(codes), 20)
        codes = sorted(codes)
        words = dict(zip(codes, self.words(*((code, "detail") for code in codes)), strict=True))
        self.assertEqual(words.pop("stopped"), "null")
        # Faults of the app itself.
        self.assertEqual({code for code, said in words.items() if said == "Something in this app went wrong."}, {"app", "usage", "range"})
        for said in words.values():
            self.assertRegex(said, r"^[A-Z][^.]*\.$")

    def test_missing_space(self):
        self.assertEqual(self.words(("full", f"shrink: bytes missing: {5 * GB + 1}"), ("small", f"plan: bytes missing: {3 * GB}"),
                                    ("full", "shrink: No space left on device")),
                         ["Free up 6 GB in Android.", "Free up 3 GB in Android.", "Free up 1 GB in Android."])

    def test_cut_off_answer(self):
        for answer in "", "uid=0|table=go", "sh: not found\n":
            self.assertEqual(self.report(answer=answer)[1], "NO ANSWER")


if __name__ == "__main__":
    unittest.main()
