#!/usr/bin/python3 -I
"""Stop Linux holding the Thor's power converters in their high-power mode.

Usage: free-converters.py <qcs8550-ayn-thor.dtb>

Armada's device tree starts these converters in forced high-power mode, and
nothing takes that back, so they stay in it while the Thor sleeps. Android's
device tree for the same chip asks for no mode, which leaves the choice to the
power controller. This removes Armada's request.

bob1 is left alone: Armada already moves it to low power for sleep.
"""

import struct
import sys

CONVERTERS = {"b": ("bob2",), "e": ("smps4", "smps5"), "f": ("smps4",),
              "g": ("smps1", "smps2", "smps3", "smps4", "smps5", "smps6")}
HIGH_POWER = struct.pack(">I", 3)  # RPMH_REGULATOR_MODE_HPM
MAGIC, BEGIN_NODE, END_NODE, PROP, NOP, END = 0xD00DFEED, 1, 2, 3, 4, 9


def properties(tree):
    """Yield (PMIC letter, node, property, value, start, end) from the tree."""
    header = struct.unpack_from(">10I", tree)
    if header[0] != MAGIC:
        raise ValueError
    at, strings = header[2], header[3]
    path = []  # [node name, PMIC letter]
    while True:
        start = at
        token, = struct.unpack_from(">I", tree, at)
        at += 4
        if token == BEGIN_NODE:
            end = tree.index(b"\0", at)
            path.append([tree[at:end].decode(), None])
            at = (end + 4) & ~3
        elif token == END_NODE:
            path.pop()
        elif token == PROP:
            length, name_at = struct.unpack_from(">2I", tree, at)
            at += 8
            name = tree[strings + name_at:tree.index(b"\0", strings + name_at)].decode()
            value = bytes(tree[at:at + length])
            at = (at + length + 3) & ~3
            if name == "qcom,pmic-id":
                path[-1][1] = value.rstrip(b"\0").decode()
            yield path[-2][1] if len(path) > 1 else None, path[-1][0], name, value, start, at
        elif token == END:
            return
        elif token != NOP:
            raise ValueError


def main(dtb):
    with open(dtb, "rb") as f:
        tree = bytearray(f.read())
    try:
        found = {(pmic, node): (value, start, end)
                 for pmic, node, name, value, start, end in properties(tree)
                 if name == "regulator-initial-mode"}
    except (ValueError, IndexError, struct.error):
        sys.exit(f"ERROR: {dtb} is not a device tree")
    for pmic, nodes in CONVERTERS.items():
        for node in nodes:
            value, start, end = found.get((pmic, node), (None, 0, 0))
            if value != HIGH_POWER:
                sys.exit(f"ERROR: Armada changed the mode of {pmic}/{node}")
            tree[start:end] = struct.pack(">I", NOP) * ((end - start) // 4)
    with open(dtb, "r+b") as f:
        f.write(tree)
    print("\n".join(f"{pmic}/{node}" for pmic, nodes in CONVERTERS.items() for node in nodes))


if __name__ == "__main__":
    main(*sys.argv[1:])
