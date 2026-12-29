#!/usr/bin/env python3
"""Offers a small made-up system like the container registry does: serve.py PORT FOLDER
The partitions are put into FOLDER too, to compare."""
import http.server
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.test_install_app import Registry, publish  # noqa: E402

for name, data in publish().items():
    Path(sys.argv[2], name).write_bytes(data)
Registry.delay = 3
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Registry).serve_forever()
