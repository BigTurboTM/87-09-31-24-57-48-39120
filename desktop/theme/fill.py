#!/usr/bin/python3
"""Put the values of Look.qml into another program's file.

Usage: fill.py <file>, which prints it. In the file, @window@ becomes #202022,
@window:rgb@ becomes 32,32,34, @low:argb@ becomes #14ffffff, and @panelRadius@ becomes 16.
"""
import pathlib
import re
import sys

LOOK = pathlib.Path(__file__).with_name("Look.qml")
VALUE = re.compile(r"^  readonly property (?:int|real|string|color) (\w+): (.+)$", re.M)
WHITE = re.compile(r"Qt\.rgba\(1, 1, 1, ([\d.]+)\)")


def values():
    found = {}
    for name, value in VALUE.findall(LOOK.read_text(encoding="utf-8")):
        if white := WHITE.fullmatch(value):
            value = f"rgba(255, 255, 255, {white[1]})"
        found[name] = value.strip('"')
    return found


def fill(text):
    known = values()

    def value(match):
        name, form = match.groups()
        if name not in known:
            raise SystemExit(f"Look.qml has no {name}")
        if not form:
            return known[name]
        if form == "argb" and known[name].startswith("rgba"):
            opacity = float(known[name].rsplit(" ", 1)[1].rstrip(")"))
            return f"#{round(opacity * 255):02x}ffffff"
        if not re.fullmatch("#[0-9A-Fa-f]{6}", known[name]):
            raise SystemExit(f"{name} is not a solid color")
        if form == "argb":
            return "#ff" + known[name][1:].lower()
        return ",".join(str(part) for part in bytes.fromhex(known[name][1:]))

    return re.sub(r"@(\w+)(?::(argb|rgb))?@", value, text)


if __name__ == "__main__":
    sys.stdout.write(fill(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")))
