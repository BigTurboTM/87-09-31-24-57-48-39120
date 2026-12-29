"""Tests the installer's steps on made-up disks, also with the power cut at every single write."""
import fcntl
import hashlib
import os
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

from tests.test_installer import INSTALLER, table

MIB = 1 << 20
SECTOR = 4096
SECTORS = 256 * MIB // SECTOR
LAST = SECTORS - 6  # the last sector that a partition can use
UD = 16 * MIB // SECTOR
ESP, BOOT = 4 * MIB, 8 * MIB
CUT = 99  # what the helper returns when the tests cut its power


class Disk:
    """A handheld's disk with misc, abl and userdata, as files. Linux is a list of (name, first, last)."""

    def __init__(self, folder, linux=(), userdata_last=None):
        self.folder = Path(folder)
        self.image = self.folder / "disk"
        first = min((first for _, first, _ in linux), default=LAST + 1)
        self.parts = [("misc", 256, 511), ("userdata", UD, userdata_last or first - 1), *linux]
        with open(self.image, "wb") as disk:
            disk.truncate(SECTORS * SECTOR)
        self.write_table(self.parts, False)
        self.write_table(self.parts, True)
        for name, size in ("abl_a", MIB), ("abl_b", MIB), ("misc", MIB):
            (self.folder / name).write_bytes(name.encode() * 10 + bytes(size - len(name) * 10))
        self.f2fs(self.parts[1][2] - UD + 1)

    def write_table(self, parts, spare):
        header, at, entries = table(SECTOR, SECTORS, parts, spare)
        with open(self.image, "r+b") as disk:
            disk.seek((SECTORS - 1 if spare else 1) * SECTOR)
            disk.write(header)
            disk.seek(at * SECTOR)
            disk.write(entries)

    def f2fs(self, blocks):
        """Android's storage as big as this."""
        sb = bytearray(8192)
        struct.pack_into("<I", sb, 1024, 0xF2F52010)
        struct.pack_into("<I", sb, 1024 + 24, 1)
        struct.pack_into("<Q", sb, 1024 + 36, blocks)
        (self.folder / "data").write_bytes(sb)

    def read(self, at, size):
        with open(self.image, "rb") as disk:
            disk.seek(at)
            return disk.read(size)

    def copy(self, spare):
        """The partitions in one copy of the table as (name, first, last), or None if it is damaged."""
        header = bytearray(self.read((SECTORS - 1 if spare else 1) * SECTOR, SECTOR))
        crc, = struct.unpack_from("<I", header, 16)
        struct.pack_into("<I", header, 16, 0)
        at, count, size, entries_crc = struct.unpack_from("<QIII", header, 72)
        if header[:8] != b"EFI PART" or zlib.crc32(header[:92]) != crc:
            return None
        entries = self.read(at * SECTOR, count * size)
        if zlib.crc32(entries) != entries_crc:
            return None
        here, other = struct.unpack_from("<QQ", header, 24)
        assert (here, other) == ((SECTORS - 1, 1) if spare else (1, SECTORS - 1))
        found = []
        for i in range(count):
            entry = entries[i * size:(i + 1) * size]
            if any(entry[:16]):
                first, last = struct.unpack_from("<QQ", entry, 32)
                found.append((entry[56:128].decode("utf-16le").rstrip("\0"), first, last))
        return found


class Steps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.shared.cleanup)
        cls.helper = Path(cls.shared.name) / "install"
        subprocess.run(["cc", "-DTEST", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-o", cls.helper,
                        INSTALLER / "helper/install.c"], check=True)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def disk(self, **options):
        self.d = Disk(self.folder, **options)
        return self.d

    def run_step(self, *args, cut=None):
        env = dict(os.environ, TEST_DIR=str(self.folder), SECTOR=str(SECTOR), ASAN_OPTIONS="detect_leaks=0")
        if cut is not None:
            env["CUT"] = str(cut)
        done = subprocess.run([self.helper, *map(str, args)], capture_output=True, text=True, env=env)
        self.assertEqual(done.stderr, "")
        if done.returncode == CUT:
            return None
        self.assertEqual((done.returncode, done.stdout.count("\n")), (0, 1), done.stdout)
        answer = dict(pair.split("=", 1) for pair in done.stdout.strip().split("|"))
        self.assertEqual(answer.pop("end"), "1")
        return answer

    def ok(self, *args, **options):
        answer = self.run_step(*args, **options)
        self.assertNotIn("error", answer)
        self.assertEqual(answer.pop("ok"), "1")
        return answer

    def changed(self):
        return [os.stat(self.folder / name).st_mtime_ns for name in ("disk", "abl_a", "abl_b", "misc")]

    def error(self, *args):
        before = self.changed()
        answer = self.run_step(*args)
        self.assertNotIn("ok", answer)
        self.assertEqual(self.changed(), before)
        return answer["error"]

    def every_cut(self, *args):
        """Runs a step with the power cut at its first write, its second and so on, until it gets through."""
        for cut in range(10000):
            if self.run_step(*args, cut=cut) is not None:
                self.assertGreater(cut, 0)
                return
            yield cut

    def linux(self, start=160 * MIB):
        """Where Linux's partitions should be."""
        at = start // SECTOR
        return [("ARMADA", at, at + ESP // SECTOR - 1),
                ("ARMADA_BOOT", at + ESP // SECTOR, at + (ESP + BOOT) // SECTOR - 1),
                ("ARMADA_ROOT", at + (ESP + BOOT) // SECTOR, LAST)]

    def new(self):
        """A stock disk with a plan for Linux, and Android's storage already shrunk."""
        self.disk()
        start = int(self.ok("plan", 80 * MIB, ESP, BOOT, 60 * MIB)["start"])
        blocks = (start // SECTOR - UD) // 512 * 512 - 3
        self.d.f2fs(blocks)
        # Exactly as big as its F2FS: resize.f2fs destroys a shrunk F2FS when it finds more room.
        return start, [self.d.parts[0], ("userdata", UD, UD + blocks - 1)] + self.linux(start)

    def test_step_from_a_file(self):
        """How the app gives the steps, since the root service cuts off long commands."""
        self.disk()
        file = self.folder / "step"
        details = ["plan", 80 * MIB, ESP, BOOT, 60 * MIB]
        text = "\n".join(map(str, details)) + "\nend\n"
        file.write_text(text)
        self.assertEqual(self.ok(f"@{file}"), self.ok(*details))
        for bad in "", "end\n", text[:-1], text[:-5], "\n" * 20 + "end\n", "x\n" * 3000 + "end\n":
            file.write_text(bad)
            self.assertEqual(self.error(f"@{file}"), "usage")
        self.assertEqual(self.error(f"@{file}x"), "io")

    # The plan

    def test_plan_on_a_stock_disk(self):
        self.disk()
        plan = self.ok("plan", 80 * MIB, ESP, BOOT, 60 * MIB)
        self.assertEqual(plan["mode"], "new")
        start = int(plan["start"])
        self.assertEqual(start % MIB, 0)
        size = (LAST + 1) * SECTOR - start
        self.assertTrue(80 * MIB <= size < 81 * MIB)
        self.assertEqual(int(plan["linux"]), size)
        self.assertEqual(int(plan["android"]), start - UD * SECTOR)

    def test_plan_replaces_linux_where_it_is(self):
        old = self.linux()
        self.disk(linux=[old[2], old[0], old[1]])
        plan = self.ok("plan", 1, ESP, BOOT, 60 * MIB)
        self.assertEqual((plan["mode"], int(plan["start"])), ("replace", 160 * MIB))

    def test_plan_after_android_was_shrunk_already(self):
        """Android can't grow again, so Linux gets all that is free, whatever was asked for."""
        disk = self.disk()
        disk.f2fs(60 * MIB // 4096 + 7)
        start = UD * SECTOR + 61 * MIB
        for want in 40 * MIB, (LAST + 1) * SECTOR - start, (LAST + 1 - UD - 60 * MIB // 4096 - 7) * SECTOR:
            self.assertEqual(self.ok("plan", want, ESP, BOOT, 20 * MIB)["start"], str(start))
        # More than that takes room from Android.
        want = (LAST + 1) * SECTOR - start + 5 * MIB
        self.assertLess(int(self.ok("plan", want, ESP, BOOT, 20 * MIB)["start"]), start)

    def test_plan_refuses(self):
        self.disk()
        self.assertEqual(self.error("plan", 80 * MIB, ESP, BOOT, 75 * MIB), "small")
        self.assertEqual(self.error("plan", 2000 * MIB, ESP, BOOT, 60 * MIB), "big")
        self.assertEqual(self.error("plan", 80 * MIB, ESP + 1, BOOT, 60 * MIB), "usage")
        self.d.write_table(self.d.parts[:1], True)
        self.assertEqual(self.error("plan", 80 * MIB, ESP, BOOT, 60 * MIB), "table")

    def test_plan_never_touches_unknown_partitions(self):
        self.disk(linux=[("something", 50000, 60000)])
        self.assertEqual(self.error("plan", 80 * MIB, ESP, BOOT, 60 * MIB), "unknown")
        # One that lies between the Linux ones, or an ARMADA twice, is just as unknown.
        old = self.linux()
        self.disk(linux=[*old[:2], ("ARMADA", *old[2][1:])])
        self.assertEqual(self.error("plan", 80 * MIB, ESP, BOOT, 60 * MIB), "unknown")

    # Writing the system

    def piece(self, data):
        (self.folder / "piece").write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest(), self.folder / "piece"

    def test_write(self):
        start, _ = self.new()
        data = os.urandom(3 * MIB)
        size, sha, file = self.piece(data)
        self.ok("write", start, ESP, BOOT, "ARMADA_BOOT", 2 * MIB, size, sha, file)
        self.assertEqual(self.d.read(start + ESP + 2 * MIB, size), data)
        self.assertEqual(self.d.copy(False), self.d.parts)
        self.ok("verify", start, ESP, BOOT, "ARMADA_BOOT", 2 * MIB, size, sha)
        self.assertEqual(self.error("verify", start, ESP, BOOT, "ARMADA_BOOT", 2 * MIB, size, "0" * 64), "differs")

    def test_write_zeros_over_what_was_there(self):
        start, _ = self.new()
        size, sha, file = self.piece(b"x" * 2 * MIB)
        self.ok("write", start, ESP, BOOT, "ARMADA", 0, size, sha, file)
        self.ok("zero", start, ESP, BOOT, "ARMADA", MIB, MIB)
        self.assertEqual(self.d.read(start, 2 * MIB), b"x" * MIB + bytes(MIB))

    def test_write_refuses(self):
        start, _ = self.new()
        size, sha, file = self.piece(b"x" * MIB)
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA", 0, size, "0" * 64, file), "piece")
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA", 0, 2 * MIB, sha, file), "piece")
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA", ESP, size, sha, file), "range")
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA_ROOT", 200 * MIB, size, sha, file), "range")
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA_ROOT", 2**64 - 4096, size, sha, file), "range")
        self.assertEqual(self.error("write", start, ESP, BOOT, "userdata", 0, size, sha, file), "range")
        self.assertEqual(self.error("write", UD * SECTOR, ESP, BOOT, "ARMADA", 0, size, sha, file), "layout")
        self.assertEqual(self.error("write", start + 512, ESP, BOOT, "ARMADA", 0, size, sha, file), "layout")

    def test_write_refuses_while_android_is_there(self):
        """Android grows its storage back when it starts before the installer is done."""
        start, _ = self.new()
        size, sha, file = self.piece(b"x" * MIB)
        self.d.f2fs(((start // SECTOR - UD) // 512 + 1) * 512)
        self.assertEqual(self.error("write", start, ESP, BOOT, "ARMADA", 0, size, sha, file), "android")
        self.assertEqual(self.error("zero", start, ESP, BOOT, "ARMADA", 0, size), "android")
        self.assertEqual(self.error("commit", start, ESP, BOOT), "android")

    def test_replacing_starts_where_linux_starts(self):
        self.disk(linux=self.linux())
        size, sha, file = self.piece(b"x" * MIB)
        self.assertEqual(self.error("write", 100 * MIB, ESP, BOOT, "ARMADA", 0, size, sha, file), "layout")
        self.ok("write", 160 * MIB, ESP, BOOT, "ARMADA", 0, size, sha, file)

    # The partition table

    def test_commit(self):
        start, planned = self.new()
        before = self.d.read(0, SECTOR), self.d.read(2 * SECTOR, 256)
        self.ok("commit", start, ESP, BOOT)
        self.assertEqual(self.d.copy(False), planned)
        self.assertEqual(self.d.copy(True), planned)
        # Nothing else about the older partitions changes, only userdata's end.
        entries = self.d.read(2 * SECTOR, 256)
        self.assertEqual((self.d.read(0, SECTOR), entries[:128 + 40], entries[128 + 48:]),
                         (before[0], before[1][:128 + 40], before[1][128 + 48:]))
        types = [self.d.read(2 * SECTOR + 128 * i, 16).hex() for i in (2, 3, 4)]
        self.assertEqual(types, ["28732ac11ff8d211ba4b00a0c93ec93b"] + ["af3dc60f838472478e793d69d8477de4"] * 2)
        self.assertEqual(len({self.d.read(2 * SECTOR + 128 * i + 16, 16) for i in range(5)}), 5)
        # Doing it again finds nothing to do.
        after = self.d.read(0, 8 * SECTOR)
        self.assertEqual(self.ok("commit", start, ESP, BOOT)["changed"], "0")
        self.assertEqual(self.d.read(0, 8 * SECTOR), after)

    def test_commit_over_another_linux(self):
        old = [("ARMADA", 40960, 41500), ("ARMADA_BOOT", 41501, 45000), ("ARMADA_ROOT", 45001, LAST)]
        self.disk(linux=old)
        self.ok("commit", 160 * MIB, ESP, BOOT)
        self.assertEqual(self.d.copy(False), self.d.parts[:2] + self.linux())
        self.assertEqual(self.d.copy(True), self.d.parts[:2] + self.linux())

    def test_power_cut_while_changing_the_table(self):
        start, planned = self.new()
        old = self.d.parts
        seen = set()
        for _ in self.every_cut("commit", start, ESP, BOOT):
            main, spare = self.d.copy(False), self.d.copy(True)
            seen.add((main and len(main), spare and len(spare)))
            # What the handheld starts with: the main copy, or the spare one if that is damaged.
            self.assertIn(main or spare, (old, planned))
            self.ok("repair")
            self.assertEqual(self.d.copy(False), main or spare)
            self.assertEqual(self.d.copy(True), main or spare)
            # And from there it can be finished.
            self.ok("commit", start, ESP, BOOT)
            self.assertEqual(self.d.copy(False), planned)
            self.d.write_table(old, False)
            self.d.write_table(old, True)
        # The cuts did hit everything between the old table and the new one.
        self.assertLessEqual({(2, None), (2, 5), (None, 5)}, seen)

    def test_repair(self):
        self.disk()
        self.assertEqual(self.ok("repair")["changed"], "0")
        for spare in False, True:
            with open(self.d.image, "r+b") as disk:
                disk.seek((SECTORS - 1 if spare else 1) * SECTOR + 60)
                disk.write(b"x")
            self.assertIsNone(self.d.copy(spare))
            self.assertEqual(self.ok("repair")["changed"], "1")
            self.assertEqual((self.d.copy(False), self.d.copy(True)), (self.d.parts, self.d.parts))
        with open(self.d.image, "r+b") as disk:
            for at in 1, SECTORS - 1:
                disk.seek(at * SECTOR)
                disk.write(b"x")
        self.assertEqual(self.error("repair"), "table")

    # The boot menu and its settings

    def menu(self):
        data = b"\x7fELF" + os.urandom(300000) + b"OABLIMG1SM8550\0\0"
        (self.folder / "menu").write_bytes(data)
        return self.folder / "menu", hashlib.sha256(data).hexdigest(), data

    def test_boot_menu(self):
        self.disk()
        file, sha, data = self.menu()
        self.ok("bootmenu", file, sha, "a")
        for name in "abl_a", "abl_b":
            written = (self.folder / name).read_bytes()
            self.assertEqual((written[:len(data)], len(written)), (data, MIB))
        self.assertEqual(self.ok("bootmenu", file, sha, "a")["changed"], "0")

    def test_boot_menu_refuses(self):
        self.disk()
        file, sha, _ = self.menu()
        self.assertEqual(self.error("bootmenu", file, "0" * 64, "a"), "file")
        self.assertEqual(self.error("bootmenu", file, sha, "c"), "usage")
        file.write_bytes(b"\x7fELF nothing")
        self.assertEqual(self.error("bootmenu", file, hashlib.sha256(file.read_bytes()).hexdigest(), "a"), "file")
        self.assertTrue((self.folder / "abl_a").read_bytes().startswith(b"abl_a"))

    def test_power_cut_while_writing_the_boot_menu(self):
        self.disk()
        file, sha, data = self.menu()
        old = {name: (self.folder / name).read_bytes() for name in ("abl_a", "abl_b")}
        for _ in self.every_cut("bootmenu", file, sha, "b"):
            now = {name: (self.folder / name).read_bytes() for name in old}
            whole = {name: now[name] == old[name] or now[name].startswith(data) for name in old}
            # The one in use stays as it was until the other one is whole.
            self.assertTrue(now["abl_b"] == old["abl_b"] or now["abl_a"].startswith(data))
            self.assertTrue(any(whole.values()))
            for name in old:
                (self.folder / name).write_bytes(old[name])

    def settings(self):
        store = (self.folder / "misc").read_bytes()[-4096:]
        self.assertEqual(store[:12], b"OABLVARS\x01\x00\x00\x10")
        self.assertEqual(struct.unpack_from("<I", store, 12)[0], zlib.crc32(store[16:]))
        at, found = 16, {}
        while at < 4096 and store[at]:
            name = store[at + 1:at + 1 + store[at]]
            at += 1 + len(name)
            size, = struct.unpack_from("<H", store, at)
            self.assertNotIn(name, found)
            found[name] = store[at + 2:at + 2 + size]
            at += 2 + size
        self.assertFalse(any(store[at:]))
        return found

    def put_settings(self, found):
        body = b"".join(bytes([len(name)]) + name + struct.pack("<H", len(value)) + value for name, value in found.items())
        body = body.ljust(4080, b"\0")
        with open(self.folder / "misc", "r+b") as misc:
            misc.seek(-4096, 2)
            misc.write(b"OABLVARS\x01\x00\x00\x10" + struct.pack("<I", zlib.crc32(body)) + body)

    def test_settings(self):
        self.disk()
        before = (self.folder / "misc").read_bytes()
        self.ok("settings", "AYN Thor")
        self.assertEqual(self.settings(), {b"DeviceModel": b"AYN Thor", b"BootMode": b"\x01"})
        self.assertEqual((self.folder / "misc").read_bytes()[:-4096], before[:-4096])

    def test_settings_keep_the_others(self):
        self.disk()
        self.put_settings({b"BootMode": b"\0", b"Language": b"de", b"DeviceModel": b"My choice"})
        self.ok("settings", "AYN Thor")
        self.assertEqual(self.settings(), {b"Language": b"de", b"DeviceModel": b"My choice", b"BootMode": b"\x01"})

    def test_settings_replace_a_damaged_store(self):
        self.disk()
        self.put_settings({b"Language": b"de"})
        with open(self.folder / "misc", "r+b") as misc:
            misc.seek(-4096 + 20, 2)
            misc.write(b"\xff")
        self.ok("settings", "AYN Thor")
        self.assertEqual(self.settings(), {b"DeviceModel": b"AYN Thor", b"BootMode": b"\x01"})
        # Records that lead out of the store, with a checksum that fits.
        body = (b"\xffname").ljust(4080, b"\xff")
        with open(self.folder / "misc", "r+b") as misc:
            misc.seek(-4096, 2)
            misc.write(b"OABLVARS\x01\x00\x00\x10" + struct.pack("<I", zlib.crc32(body)) + body)
        self.ok("settings", "AYN Thor")
        self.assertEqual(self.settings(), {b"DeviceModel": b"AYN Thor", b"BootMode": b"\x01"})

    # The copy of what was there

    def test_save(self):
        self.disk()
        file = self.folder / "saved"
        file.write_bytes(b"")
        for name in "abl_a", "abl_b":
            self.ok("save", name, file)
            self.assertEqual(file.read_bytes(), (self.folder / name).read_bytes())
        self.ok("save", "settings", file)
        self.assertEqual(file.read_bytes(), (self.folder / "misc").read_bytes()[-4096:])
        self.ok("save", "table", file)
        self.assertEqual(file.read_bytes(), self.d.read(0, 6 * SECTOR))
        self.ok("save", "spare-table", file)
        self.assertEqual(file.read_bytes(), self.d.read((SECTORS - 5) * SECTOR, 5 * SECTOR))
        self.assertEqual(self.error("save", "userdata", file), "usage")

    def test_only_one_at_a_time(self):
        self.disk()
        with open(self.d.image, "rb") as disk:
            fcntl.flock(disk, fcntl.LOCK_EX)
            self.assertEqual(self.error("repair"), "busy")


if __name__ == "__main__":
    unittest.main()
