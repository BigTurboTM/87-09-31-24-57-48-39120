#!/usr/bin/python3 -I
"""Take the icons of Armada's small apps out of the app grid and menus.

The apps stay installed: our layer sits on top of Armada's, so deleting them
would free no space, and NoDisplay keeps them able to open files.
Usage: hide-apps.py <list> [root]
"""

import pathlib
import re
import sys

HEADER = "[Desktop Entry]"


def main_group(text):
    """Where the [Desktop Entry] group's lines start and end."""
    start = re.search(rf"^{re.escape(HEADER)}[ \t]*\n", text, re.M)
    if not start:
        return None
    end = re.search(r"^\[", text[start.end():], re.M)
    return start.end(), start.end() + end.start() if end else len(text)


def value(text, key):
    found = re.search(rf"^{key}[ \t]*=[ \t]*(.*?)[ \t]*$", text, re.M)
    return found[1] if found else ""


def hide(text):
    start, end = main_group(text)
    group = re.sub(r"^NoDisplay[ \t]*=.*\n?", "", text[start:end], flags=re.M)
    return f"{text[:start]}NoDisplay=true\n{group}{text[end:]}"


def main(names, root="/"):
    apps = pathlib.Path(root) / "usr/share/applications"
    lines = pathlib.Path(names).read_text(encoding="utf-8").splitlines()
    for name in [line.strip() for line in lines if line.strip() and not line.startswith("#")]:
        path = apps / name
        if not path.is_file():
            # Nothing left to hide, or it has a new name and shows up again.
            print(f"::warning::Armada has no {name} any more: check build/hidden-apps.txt")
            continue
        text = path.read_text(encoding="utf-8")
        if not main_group(text):
            sys.exit(f"ERROR: {path} has no {HEADER}")
        path.write_text(hide(text), encoding="utf-8")

    print("Apps with an icon:")
    for path in sorted(apps.rglob("*.desktop")):
        text = path.read_text(encoding="utf-8")
        if group := main_group(text):
            entry = text[slice(*group)]
            if "true" not in (value(entry, "NoDisplay"), value(entry, "Hidden")):
                print(f"  {value(entry, 'Name')} ({path.name})")


if __name__ == "__main__":
    main(*sys.argv[1:])
