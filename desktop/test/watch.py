#!/usr/bin/python3 -I
"""Write down what the Game Mode keyboard and trackpad, and InputPlumber, send to the system.

One line each: "device <name> <what udev thinks it is>", then "<name> <code> <value>".
Usage: watch.py <file>
"""

import os
import pathlib
import selectors
import struct
import subprocess
import sys

NAMES = {"Bottom screen keyboard": "keyboard", "Bottom screen trackpad": "trackpad",
         "InputPlumber Keyboard": "inputplumber"}
EVENT = struct.Struct("llHHi")
EV_SYN, SYN_DROPPED = 0, 3


def main(path):
    selector = selectors.DefaultSelector()
    opened = {}
    with open(path, "w", encoding="utf-8", buffering=1) as log:
        while True:
            for device in pathlib.Path("/sys/class/input").glob("event*"):
                try:
                    name = NAMES.get((device / "device/name").read_text().strip())
                    if not name or device.name in opened:
                        continue
                    subprocess.run(["udevadm", "settle"], check=False)
                    fd = os.open(f"/dev/input/{device.name}", os.O_RDONLY | os.O_NONBLOCK)
                except OSError:
                    continue
                opened[device.name] = fd
                selector.register(fd, selectors.EVENT_READ, (name, device.name))
                known = subprocess.run(["udevadm", "info", "-q", "property", f"/dev/input/{device.name}"],
                                       capture_output=True, text=True, check=False).stdout.split()
                kinds = [kind for kind in ("KEYBOARD", "MOUSE") if f"ID_INPUT_{kind}=1" in known]
                print("device", name, *kinds, file=log)
            for key, _ in selector.select(0.2):
                name, event = key.data
                try:
                    data = os.read(key.fd, EVENT.size * 64)
                except OSError:
                    # The program ended.
                    selector.unregister(key.fd)
                    os.close(key.fd)
                    del opened[event]
                    print("gone", name, file=log)
                    continue
                for *_, kind, code, value in EVENT.iter_unpack(data):
                    if kind != EV_SYN or code == SYN_DROPPED:
                        print(name, code if kind != EV_SYN else "dropped", value, file=log)


if __name__ == "__main__":
    main(sys.argv[1])
