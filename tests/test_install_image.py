"""Tests for the pieces of the install image: python3 -m unittest discover tests"""

import json
import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PACK = REPO / "install-image/pack.py"
MIB = 1024**2


class Pack(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def run_pack(self, *arguments):
        return subprocess.run([PACK, *map(str, arguments)], capture_output=True, text=True, check=False)

    def make(self):
        """Two partitions: a small one, and one with data in the first and last of its three pieces."""
        self.small, self.big = self.root / "small", self.root / "big"
        self.small.write_bytes(os.urandom(8192))
        with open(self.big, "wb") as f:
            f.truncate(520 * MIB)
            f.seek(5 * MIB)
            f.write(b"first" * 1000)
            f.seek(300 * MIB)
            f.write(bytes(4096))  # Zeros that aren't a hole.
            f.seek(520 * MIB - 4096)
            f.write(os.urandom(4096))
        done = self.run_pack("pack", "v1", "example/os@sha256:0", self.root / "out", f"A={self.small}", f"B={self.big}")
        self.assertEqual(done.returncode, 0, done.stderr)
        return runpy.run_path(str(PACK))["read_config"](self.root / "out")

    def test_layout(self):
        config = self.make()
        self.assertEqual((config["format"], config["version"], config["sector_size"]), (1, "v1", 4096))
        self.assertEqual(config["partitions"], [{"name": "A", "size": 8192}, {"name": "B", "size": 520 * MIB}])
        self.assertEqual([(p["partition"], p["offset"], p["size"]) for p in config["pieces"]],
                         [("A", 0, 8192), ("B", 0, 256 * MIB), ("B", 512 * MIB, 8 * MIB)])

    def test_round_trip(self):
        self.make()
        new = self.root / "new-small", self.root / "new-big"
        for path, size in zip(new, (8192, 600 * MIB)):
            with open(path, "wb") as f:
                f.truncate(size)
        done = self.run_pack("unpack", self.root / "out", f"A={new[0]}", f"B={new[1]}")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(new[0].read_bytes(), self.small.read_bytes())
        done = subprocess.run(["cmp", "-n", str(520 * MIB), self.big, new[1]], check=False)
        self.assertEqual(done.returncode, 0)

    def test_damage_is_found(self):
        config = self.make()
        blob = self.root / "out/blobs/sha256" / config["pieces"][0]["digest"].removeprefix("sha256:")
        data = bytearray(blob.read_bytes())
        data[100] ^= 1
        blob.write_bytes(data)
        done = self.run_pack("unpack", self.root / "out", f"A={self.small}", f"B={self.big}")
        self.assertNotEqual(done.returncode, 0)

    def test_manifest_matches_the_blobs(self):
        self.make()
        out = self.root / "out"
        index = json.loads((out / "index.json").read_text())["manifests"][0]
        manifest = json.loads((out / "blobs/sha256" / index["digest"][7:]).read_text())
        for entry in [index, manifest["config"], *manifest["layers"]]:
            self.assertEqual((out / "blobs/sha256" / entry["digest"][7:]).stat().st_size, entry["size"])


if __name__ == "__main__":
    unittest.main()
