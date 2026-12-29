#!/usr/bin/env python3
"""Offers a small made-up system like the container registry does: serve.py PORT FOLDER
The partitions are put into FOLDER too, to compare. While there is a file "slow" in it, a download takes some minutes."""
import http.server
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.test_install_app import Registry, publish  # noqa: E402

for name, data in publish().items():
    Path(sys.argv[2], name).write_bytes(data)


class Slow(Registry):
    delay = 3

    def do_GET(self):
        end = time.monotonic() + 17
        while self.path.startswith("/files/") and Path(sys.argv[2], "slow").exists() and time.monotonic() < end:
            time.sleep(0.2)
        super().do_GET()


http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Slow).serve_forever()
