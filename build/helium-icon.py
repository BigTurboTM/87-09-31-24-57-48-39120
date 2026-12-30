#!/usr/bin/python3 -I
"""Draw Helium's home button, which opens our grid of tabs, as tabs instead of a house.

Usage: helium-icon.py <helium>

Helium's icons are lists of numbers in the program, and no setting changes them. This
swaps one list for another of the same length. If Helium draws its house differently
one day, nothing is changed and the house stays.
"""
import re
import struct
import sys

HOUSE = """CANVAS 24 FILL
MOVE 6 19 h 3 v -5 c 0 -0.28 0.1 -0.52 0.29 -0.71 ARC 0.96 0.96 0 0 1 10 13 h 4
c 0.28 0 0.52 0.1 0.71 0.29 c 0.19 0.19 0.29 0.43 0.29 0.71 v 5 h 3 v -9 l -6 -4.5 LINE 6 10 CLOSE
m -2 0 v -9 a 1.99 1.99 0 0 1 0.8 -1.6 l 6 -4.5 c 0.35 -0.26 0.75 -0.4 1.2 -0.4 c 0.45 0 0.85 0.13 1.2 0.4
l 6 4.5 ARC 1.99 1.99 0 0 1 20 10 v 9 c 0 0.55 -0.19 1.02 -0.59 1.41 c -0.39 0.39 -0.86 0.59 -1.41 0.59 h -4
a 0.96 0.96 0 0 1 -0.71 -0.29 ARC 0.96 0.96 0 0 1 13 20 v -5 h -2 v 5 c 0 0.28 -0.1 0.52 -0.29 0.71
ARC 0.96 0.96 0 0 1 10 21 H 6 c -0.55 0 -1.02 -0.19 -1.41 -0.59 ARC 1.94 1.94 0 0 1 4 19 CLOSE
m 8 -6.75 CLOSE""".split()
# One card, and the edge of another one behind it.
TABS = """CANVAS 24 FILL
MOVE 6 7 h 8 a 3 3 0 0 1 3 3 v 8 a 3 3 0 0 1 -3 3 h -8 a 3 3 0 0 1 -3 -3 v -8 a 3 3 0 0 1 3 -3 CLOSE
MOVE 6 9 a 1 1 0 0 0 -1 1 v 8 a 1 1 0 0 0 1 1 h 8 a 1 1 0 0 0 1 -1 v -8 a 1 1 0 0 0 -1 -1 CLOSE
MOVE 8 5 a 2 2 0 0 1 2 -2 h 8 a 3 3 0 0 1 3 3 v 8 a 2 2 0 0 1 -2 2 v -10 a 1 1 0 0 0 -1 -1 CLOSE""".split()


def is_number(part):
    return part.lstrip("-")[0].isdigit()


def swap(program):
    """The program with the other icon, or None if the house isn't there exactly once."""
    pattern = b"".join(re.escape(struct.pack("<f", float(part))) if is_number(part) else b"(.\0\0\0)" for part in HOUSE)
    found = list(re.finditer(pattern, program, re.DOTALL))
    if len(found) != 1:
        return None
    # The numbers of the drawing commands come from the house itself.
    codes = {}
    for name, code in zip((part for part in HOUSE if not is_number(part)), found[0].groups()):
        if codes.setdefault(name, code) != code:
            return None
    icon = b"".join(struct.pack("<f", float(part)) if is_number(part) else codes[part] for part in TABS)
    missing = len(found[0][0]) - len(icon)
    icon += codes["CLOSE"] * (missing // 4)
    return program[:found[0].start()] + icon + program[found[0].end():]


def main(path):
    with open(path, "rb") as file:
        changed = swap(file.read())
    if changed is None:
        print("::warning::Helium draws its home button differently now, so it shows a house instead of tabs")
        return
    with open(path, "r+b") as file:
        file.write(changed)


if __name__ == "__main__":
    main(sys.argv[1])
