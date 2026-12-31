#!/usr/bin/python3 -I
"""Make Helium's three dots menu fit the Thor: taller lines, and only what our grid of tabs lacks.

Usage: helium-menu.py <helium>

Helium has no settings for either. Two places in the program are changed: the space above
and below the text of a menu's line, and the function that fills the three dots menu, which
then skips two groups of lines. New tab to Extensions are in the grid, and the grid also has
the settings, where About is. If Helium is built differently one day, that place is left alone.
"""
import re
import struct
import sys

# From 6. A line is then 40 high, like ours.
MARGIN = 11
NEW_TAB, NEW_WINDOW, DOWNLOADS, CLEAR_DATA, PRINT, ABOUT, SETTINGS = 34014, 34000, 40012, 40013, 35003, 40018, 40015


def pack(*words):
    return struct.pack(f"<{len(words)}I", *words)


def put(number, register=1):
    """mov w<register>, #<number>"""
    return 0x52800000 | number << 5 | register


def find(program, pattern):
    """Where the pattern is, on whole instructions."""
    return [found.start() for found in re.finditer(pattern, program, re.DOTALL) if found.start() % 4 == 0]


def word(program, at):
    return struct.unpack_from("<I", program, at)[0]


def target(program, at):
    """Where the call at this place goes to, or None if it is no call."""
    code = word(program, at)
    if code >> 26 != 0b100101:
        return None
    far = code & 0x3FFFFFF
    return at + 4 * (far - (far >> 25 << 26))


def jump(start, end):
    return pack(0b000101 << 26 | (end - start) // 4 & 0x3FFFFFF)


def taller(program):
    """MenuConfig::InitCommon() sets five numbers in a row: 6, 12, 16, 17 and 4."""
    store = rb"..[\x00-\x3f]\xb9"
    pattern = re.escape(pack(put(6, 8))) + b"....(?:" + store + b")" + b"".join(
        re.escape(pack(put(number, 8))) + store for number in (12, 16, 17))
    found = find(program, pattern)
    return [(found[0], pack(put(MARGIN, 8)))] if len(found) == 1 else None


def shorter(program):
    """AppMenuModel::Build() adds the lines one after the other, each with its number."""
    menus = []
    for at in find(program, re.escape(pack(put(NEW_TAB)))):
        places = [at]
        for number in (NEW_WINDOW, DOWNLOADS, CLEAR_DATA, PRINT, ABOUT, SETTINGS):
            at = program.find(pack(put(number)), at + 4, at + 4000)
            if at < 0 or at % 4:
                break
            places.append(at)
        else:
            menus.append(places)
    if len(menus) != 1:
        return None
    new_tab, _, _, clear_data, _, about, settings = menus[0]

    # A line starts by asking which kind of icons to use, and ends by adding it to the menu.
    def start(at):
        return next((place for place in range(at - 4, at - 48, -4) if target(program, place) is not None), 0)

    starts = [start(at) for at in (new_tab, clear_data, about, settings)]
    if 0 in starts or len({target(program, at) for at in starts}) != 1:
        return None
    adds = [target(program, at + 8) for at in (new_tab, clear_data, about, settings)]
    if None in adds or len(set(adds)) != 1:
        return None
    # The menu stays in one register: mov x0, x19 is in each line, and first in the separator before About.
    menu = word(program, starts[2] - 12)
    if menu & 0xFFE0FFFF != 0xAA0003E0 or word(program, starts[2] - 8) != 0x2A1F03E1 or target(program, starts[2] - 4) is None:
        return None
    if any(pack(menu) not in program[one:two] for one, two in zip(starts, (new_tab, clear_data, about, settings))):
        return None
    return [(starts[0], jump(starts[0], starts[1])), (starts[2] - 12, jump(starts[2] - 12, settings + 12))]


def main(path):
    with open(path, "rb") as file:
        program = file.read()
    with open(path, "r+b") as file:
        for change, what in (taller, "lines are lower"), (shorter, "menu is longer"):
            places = change(program)
            if places is None:
                print(f"::warning::Helium's menus are built differently now, so their {what} than we want")
                continue
            for at, code in places:
                print(f"Helium's menus: {change.__name__} at {at:#x}")
                file.seek(at)
                file.write(code)


if __name__ == "__main__":
    main(sys.argv[1])
