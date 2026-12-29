"""Tests that the installer notices what a bug in Linux can leave in Android's storage, on a small F2FS that is changed by hand."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_installer import INSTALLER

BLOCK = 4096
PROGRAM = """#include "common.h"
#include "f2fs.h"
int main(int argc, char **argv)
{
	struct f2fs_state state;
	int fd = open(argv[1], O_RDWR);
	(void)by_name; (void)data_dir;
	if (f2fs_look(fd, &state, argc > 2))
		return 1;
	printf("%d %d", state.gone, state.need_fsck);
	return 0;
}
"""


@unittest.skipUnless(shutil.which("mkfs.f2fs"), "needs f2fs-tools")
class Journal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        (cls.folder / "look.c").write_text(PROGRAM)
        subprocess.run(["cc", "-Wno-unused-function", "-I", INSTALLER / "helper", "-o", cls.folder / "look", cls.folder / "look.c"], check=True)
        with open(cls.folder / "fresh", "wb") as image:
            image.truncate(100 << 20)
        subprocess.run(["mkfs.f2fs", "-q", cls.folder / "fresh"], check=True, stdout=subprocess.DEVNULL)

    def setUp(self):
        self.image = bytearray((self.folder / "fresh").read_bytes())
        self.segments, _, self.cp = struct.unpack_from("<3I", self.image, 1024 + 68)
        self.cp *= BLOCK

    def look(self, *repair):
        (self.folder / "image").write_bytes(self.image)
        run = subprocess.run([self.folder / "look", self.folder / "image", *repair], capture_output=True, text=True)
        return run.stdout if run.returncode == 0 else None

    def number(self, at, value=None):
        if value is not None:
            struct.pack_into("<I", self.image, at, value)
        return struct.unpack_from("<I", self.image, at)[0]

    def write_journal(self, at, *segments):
        struct.pack_into("<H", self.image, at, len(segments))
        for i, segment in enumerate(segments):
            self.number(at + 2 + 78 * i, segment)

    def compact(self):
        self.number(self.cp + 132, self.number(self.cp + 132) | 4)
        return self.cp + self.number(self.cp + 140) * BLOCK + 507

    def test_good(self):
        self.assertEqual(self.look(), "0 0")

    def test_gone_segments(self):
        at = self.compact()
        self.write_journal(at, 1, self.segments - 1)
        self.assertEqual(self.look(), "0 0")
        self.write_journal(at, 1, self.segments, self.segments + 7)
        self.assertEqual(self.look(), "2 0")

    def test_repair(self):
        at = self.compact()
        self.write_journal(at, 1, self.segments, 5, self.segments + 7, self.segments - 1)
        for i in range(5):
            self.image[at + 6 + 78 * i] = i
        before = bytes(self.image)
        self.assertEqual(self.look("repair"), "2 0")
        after = (self.folder / "image").read_bytes()
        self.assertEqual(struct.unpack_from("<HI", after, at), (3, 1))
        self.assertEqual([struct.unpack_from("<IB", after, at + 2 + 78 * i) for i in range(3)], [(1, 0), (5, 2), (self.segments - 1, 4)])
        self.assertEqual((after[:at], after[at + 507:]), (before[:at], before[at + 507:]))
        self.image = bytearray(after)
        self.assertEqual(self.look("repair"), "0 0")
        self.assertEqual((self.folder / "image").read_bytes(), after)

    def test_long_summaries(self):
        for flags, back in (0, 4), (1, 7):
            self.setUp()
            self.number(self.cp + 132, flags)
            block = self.cp + (self.number(self.cp + 136) - back + 2) * BLOCK
            self.write_journal(block + 3584, self.segments)
            self.assertEqual(self.look(), "1 0", flags)

    def test_flag(self):
        self.number(self.cp + 132, self.number(self.cp + 132) | 0x10)
        self.assertEqual(self.look(), "0 1")

    def test_newest_complete_checkpoint(self):
        self.write_journal(self.compact(), self.segments)
        size = self.number(self.cp + 136) * BLOCK
        second = self.cp + 512 * BLOCK
        self.image[second:second + size] = self.image[self.cp:self.cp + size]
        version = struct.unpack_from("<Q", self.image, self.cp)[0] + 1
        self.write_journal(second + self.number(self.cp + 140) * BLOCK + 507)
        struct.pack_into("<Q", self.image, second, version)
        self.assertEqual(self.look(), "1 0", "only half of the second one was written")
        struct.pack_into("<Q", self.image, second + size - BLOCK, version)
        self.assertEqual(self.look(), "0 0")

    def test_nonsense(self):
        struct.pack_into("<H", self.image, self.compact(), 9)
        self.assertIsNone(self.look())


if __name__ == "__main__":
    unittest.main()
