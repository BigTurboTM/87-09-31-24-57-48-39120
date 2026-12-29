"""Tests the installer app's own part: fetching the system and running the steps, against a made-up registry and disk."""
import gzip
import hashlib
import http.server
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tests.test_installer import INSTALLER
from tests.test_install_steps import BOOT, ESP, LAST, MIB, SECTOR, UD, Disk

SOURCE = INSTALLER / "app/src/io/github/bigturbotm/installer"
TOKEN = "anonymous"
ENV = {name: value for name, value in os.environ.items() if name not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Registry(http.server.BaseHTTPRequestHandler):
    """As much of ghcr.io as the installer uses. Blobs come from another host name, as they do there."""
    protocol_version = "HTTP/1.1"
    blobs, tags, log, cut = {}, {}, [], []
    delay = 0

    def log_message(self, *_):
        pass

    def answer(self, status, data=b"", **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        port = self.server.server_address[1]
        authorized = self.headers.get("Authorization")
        self.log.append((path, self.headers.get("Range")))
        if path == "/token":
            assert query == "scope=repository:someone/armada:pull", query
            return self.answer(200, json.dumps({"token": TOKEN}).encode())
        if path.startswith("/files/"):
            if authorized:
                return self.answer(400)
            time.sleep(self.delay)
            data = self.blobs[path[7:]]
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            part = data[start:]
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(part)))
            self.end_headers()
            if self.cut and len(part) > self.cut[-1]:
                self.cut.pop()
                part = part[:len(part) // 2]
                self.close_connection = True
            self.wfile.write(part)
            return None
        if authorized != f"Bearer {TOKEN}":
            return self.answer(401)
        kind, name = path.removeprefix("/v2/someone/armada/").split("/", 1)
        name = self.tags.get(name, name)
        if name not in self.blobs:
            return self.answer(404)
        if kind == "blobs":
            return self.answer(307, Location=f"http://localhost:{port}/files/{name}")
        return self.answer(200, self.blobs[name], Docker_Content_Digest=name)


def publish(**changes):
    """An image whose pieces are 2 MiB, with some of them left out because they are all zeros."""
    parts = {"ARMADA": os.urandom(MIB) + bytes(3 * MIB),
             "ARMADA_BOOT": bytes(2 * MIB) + os.urandom(2 * MIB) + bytes(4 * MIB),
             "ARMADA_ROOT": os.urandom(5 * MIB) + bytes(6 * MIB) + os.urandom(MIB)}
    pieces = []
    for name, data in parts.items():
        for at in range(0, len(data), 2 * MIB):
            raw = data[at:at + 2 * MIB]
            if any(raw):
                packed = gzip.compress(raw, 1)
                Registry.blobs[digest(packed)] = packed
                pieces.append({"partition": name, "offset": at, "size": len(raw), "sha256": digest(raw)[7:],
                               "digest": digest(packed), "compressed_size": len(packed)})
    config = json.dumps({"format": 1, "version": "test.1", "sector_size": 4096, "pieces": pieces,
                         "partitions": [{"name": name, "size": len(data)} for name, data in parts.items()]} | changes).encode()
    manifest = json.dumps({"schemaVersion": 2, "config": {"digest": digest(config), "size": len(config)}, "layers": []}).encode()
    Registry.blobs[digest(config)] = config
    Registry.blobs[digest(manifest)] = manifest
    Registry.tags["install"] = digest(manifest)
    return parts


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shared = tempfile.TemporaryDirectory()
        cls.addClassCleanup(shared.cleanup)
        cls.classes = Path(shared.name) / "classes"
        # As long as where Android puts it.
        cls.helper = Path(shared.name).resolve() / "lib"
        cls.helper /= "x" * (116 - len(str(cls.helper)) - len("//install"))
        cls.helper.mkdir(parents=True)
        cls.helper /= "install"
        plain = [path for path in SOURCE.glob("*.java") if "import android" not in path.read_text(encoding="utf-8")]
        subprocess.run(["javac", "--release", "11", "-Xlint:all,-options,-deprecation", "-Werror", "-d", cls.classes, *plain, INSTALLER / "test/RunInstall.java", INSTALLER / "test/ThorService.java"], check=True, env=ENV)
        subprocess.run(["cc", "-DTEST", "-O1", "-o", cls.helper, INSTALLER / "helper/install.c"], check=True)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Registry)
        cls.url = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "app").mkdir()
        self.menu = self.folder / "menu"
        self.menu.write_bytes(b"\x7fELF" + os.urandom(9000) + b"OABLIMG1SM8550\0\0")
        Registry.blobs, Registry.tags, Registry.log[:], Registry.cut[:] = {}, {}, [], []
        self.publish()

    def publish(self, **changes):
        self.parts = publish(**changes)

    def install(self, kill_at=-1, size=80 * MIB, lose=0):
        done = subprocess.run(["java", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-cp", self.classes,
                               "io.github.bigturbotm.installer.RunInstall", self.url, self.helper, self.folder / "app", self.menu,
                               digest(self.menu.read_bytes())[7:], str(size), str(kill_at)],
                              capture_output=True, text=True, env=dict(ENV, TEST_DIR=str(self.folder), SECTOR=str(SECTOR), LOSE=str(lose)))
        self.assertEqual(done.stderr, "")
        self.steps = [line.split()[1] for line in done.stdout.splitlines() if line.startswith("step ")]
        self.output = done.stdout.splitlines()
        if done.returncode == 8:
            # Android restarted and started the install again, which doesn't know the size any more.
            self.assertEqual(self.output[-1], "restarted true")
            steps, output = self.steps, self.output
            result = self.install(kill_at - len(steps) if kill_at >= 0 else -1, 0, lose)
            self.steps, self.output = steps + self.steps, output + self.output
            return result
        return self.output[-1] if done.returncode == 0 else "killed"

    def check(self, disk, first):
        """Everything is where it belongs."""
        at = first * SECTOR
        for name, size in ("ARMADA", ESP), ("ARMADA_BOOT", BOOT), ("ARMADA_ROOT", None):
            self.assertEqual(disk.read(at, len(self.parts[name])), self.parts[name], name)
            at += size or 0
        # Android's partition ends with its F2FS, which has whole sections of 512 blocks.
        last = first - 1 if disk.parts[2:] else UD + (first - UD) // 512 * 512 - 1
        table = [disk.parts[0], ("userdata", UD, last), ("ARMADA", first, first + ESP // SECTOR - 1),
                 ("ARMADA_BOOT", first + ESP // SECTOR, first + (ESP + BOOT) // SECTOR - 1),
                 ("ARMADA_ROOT", first + (ESP + BOOT) // SECTOR, LAST)]
        self.assertEqual((disk.copy(False), disk.copy(True)), (table, table))
        for name in "abl_a", "abl_b":
            self.assertTrue((self.folder / name).read_bytes().startswith(self.menu.read_bytes()))
        self.assertIn(b"AYN Thor", (self.folder / "misc").read_bytes()[-4096:])
        self.assertEqual(list((self.folder / "app").iterdir()), [])

    def fill(self, disk, first):
        """Old data where Linux goes."""
        with open(disk.image, "r+b") as file:
            file.seek(first * SECTOR)
            file.write(b"old " * (30 * MIB // 4))

    FIRST = (LAST + 1 - 80 * MIB // SECTOR) // 256 * 256

    def test_stock(self):
        disk = Disk(self.folder)
        self.fill(disk, self.FIRST)
        self.assertEqual(self.install(), "installed")
        self.check(disk, self.FIRST)
        # The table comes last, and nothing is written before the old state was kept and Android made room.
        self.assertEqual(self.steps[-3:], ["bootmenu", "settings", "commit"])
        self.assertLess(self.steps.index("save"), self.steps.index("shrink"))
        self.assertLess(self.steps.index("shrink"), min(self.steps.index("zero"), self.steps.index("write")))
        self.assertIn("backup abl_a.img=1048576 abl_b.img=1048576 settings.img=4096 table.img=24576 spare-table.img=20480", self.output)

    def test_replace(self):
        old = [("ARMADA", 40960, 41500), ("ARMADA_BOOT", 41501, 45000), ("ARMADA_ROOT", 45001, LAST)]
        disk = Disk(self.folder, linux=old)
        self.fill(disk, 40960)
        self.assertEqual(self.install(), "installed")
        self.check(disk, 40960)
        self.assertNotIn("shrink", self.steps)
        # Android is what starts while the old Linux is half gone.
        self.assertLess(self.steps.index("settings"), self.steps.index("zero"))

    def test_killed_at_every_step(self):
        """Android stops the app, or the battery runs out. The next try takes it from there."""
        for restart in False, True:
            with self.subTest(restart=restart):
                self.setUp()
                disk = Disk(self.folder)
                self.fill(disk, self.FIRST)
                downloads, kills = 0, 0
                while self.install(kills) == "killed":
                    kills += 1
                    downloads = max(downloads, sum(path.startswith("/files/") for path, _ in Registry.log))
                    if restart and disk.copy(False) == disk.parts:
                        # Android grows its storage again when it starts, over what was written there.
                        disk.f2fs((LAST + 1 - UD) // 512 * 512)
                        self.fill(disk, self.FIRST)
                self.assertEqual(self.output[-1], "installed")
                self.assertGreater(kills, 15)
                self.check(disk, self.FIRST)

    def test_begun_again_after_android_was_shrunk(self):
        """What the first try knew is gone, but Android has made room already."""
        disk = Disk(self.folder)
        self.fill(disk, self.FIRST)
        disk.f2fs((self.FIRST - UD) // 512 * 512)
        self.assertEqual(self.install(size=40 * MIB), "installed")
        self.assertNotIn("restarted true", self.output)
        self.check(disk, UD + (self.FIRST - UD) // 512 * 512)

    def test_finished_pieces_are_not_downloaded_again(self):
        Disk(self.folder)
        self.install()
        last = len(self.steps) - 1
        self.setUp()
        disk = Disk(self.folder)
        self.assertEqual(self.install(last), "killed")
        Registry.log.clear()
        self.assertEqual(self.install(), "installed")
        self.check(disk, self.FIRST)
        self.assertLessEqual(sum(path.startswith("/files/") for path, _ in Registry.log), 1)  # the description
        self.assertNotIn("write", self.steps)
        self.assertIn("verify", self.steps)
        self.assertFalse([line for line in self.output if line.startswith("backup")])

    def test_a_new_release_in_between(self):
        disk = Disk(self.folder)
        self.assertEqual(self.install(14), "killed")
        old = self.parts, dict(Registry.blobs)
        self.publish()
        new = self.parts, dict(Registry.blobs)
        # The old one is still there: it is finished.
        self.parts = old[0]
        self.assertEqual(self.install(), "installed")
        self.check(disk, self.FIRST)
        # It is gone: the new one is installed instead.
        self.setUp()
        disk = Disk(self.folder)
        self.assertEqual(self.install(14), "killed")
        Registry.blobs.clear()
        self.publish()
        self.assertEqual(self.install(), "installed")
        self.check(disk, self.FIRST)

    def test_its_files_disappear(self):
        """What was downloaded is gone before it could be written. It is fetched again, but not forever."""
        disk = Disk(self.folder)
        self.assertEqual(self.install(lose=2), "installed")
        self.check(disk, self.FIRST)
        self.setUp()
        disk = Disk(self.folder)
        result = self.install(lose=100)
        self.assertTrue(result.startswith("problem lost:"), result)
        self.assertEqual(disk.copy(False), disk.parts)

    def test_connection_breaks_off(self):
        disk = Disk(self.folder)
        Registry.cut[:] = [MIB // 4] * 4 + [1000]  # the description first, then pieces
        self.assertEqual(self.install(), "installed")
        self.check(disk, self.FIRST)
        self.assertEqual(sum(bool(start) for _, start in Registry.log), 8)

    def test_no_connection(self):
        disk = Disk(self.folder)
        Registry.tags.clear()
        self.assertTrue(self.install().startswith("problem network:"), self.output)
        self.assertEqual(disk.copy(False), disk.parts)
        self.assertNotIn("shrink", self.steps)

    def test_damaged_download(self):
        disk = Disk(self.folder)
        for name, data in list(Registry.blobs.items()):
            if len(data) > MIB:
                Registry.blobs[name] = data[:-1] + b"x"
        self.assertTrue(self.install().startswith("problem network:"), self.output)
        self.assertNotIn("write", self.steps)
        self.assertEqual(disk.copy(False), disk.parts)

    def test_stopped(self):
        disk = Disk(self.folder)
        (self.folder / "app/stop").touch()
        self.assertTrue(self.install().startswith("problem stopped:"), self.output)
        self.assertEqual(disk.copy(False), disk.parts)

    def test_refuses_unknown_images(self):
        disk = Disk(self.folder)
        good = json.loads(Registry.blobs[json.loads(Registry.blobs[Registry.tags["install"]])["config"]["digest"]])
        piece, parts = good["pieces"][0], good["partitions"]
        for changes in (dict(format=2), dict(sector_size=512), dict(partitions=parts[:2]), dict(partitions=parts[::-1]),
                        dict(pieces=[piece | {"offset": 2**40}]), dict(pieces=[piece | {"offset": -4096}]),
                        dict(pieces=[piece, piece]), dict(pieces=[piece | {"partition": "userdata"}]),
                        dict(pieces=[piece | {"sha256": "$(reboot)"}]), dict(pieces=[piece | {"size": 2**40}]),
                        dict(pieces=[piece | {"digest": "../../token"}])):
            with self.subTest(changes):
                self.publish(**changes)
                self.assertTrue(self.install().startswith("problem image:"), self.output)
                self.assertEqual(self.steps, ["repair"])
        self.assertEqual(disk.copy(False), disk.parts)


if __name__ == "__main__":
    unittest.main()
