#!/usr/bin/python3 -I
"""Give Helium's own pages our greys, and its first start one page instead of six.

Usage: helium-pages.py <resources.pak>

The settings, history, downloads and the rest share one file of colors, and the pages of the
first start have their own. Both are in resources.pak, and get our rules at their end. What is
left of the first start is its first page, which has the terms and says what yes to them turns
on. If Helium's files look different one day, they are left alone.
"""
import gzip
import struct
import sys

# Almost the grey of our windows. That exact one would be see-through.
PAGE, CARD, RAISED, CHOSEN, LINE = "#1c1c1e", "#262628", "#2e2e30", "#464648", "#4a4a4c"
TEXT, SECOND, OFF, WHITE = "#f2f2f4", "#bfc1c4", "#8e8e92", "#ffffff"
SYSTEM = {
    PAGE: "surface surface-container-low surface-container-lowest on-primary inverse-on-surface",
    CARD: "surface1 surface2 surface-container surface-section base-container neutral-container header",
    RAISED: "surface3 surface4 surface5 surface-container-high surface-container-highest surface-variant base "
            "base-container-elevated header-container omnibox-container",
    CHOSEN: "primary-container secondary-container tertiary-container tonal-container state-header-hover "
            "gradient-primary gradient-tertiary",
    LINE: "divider on-header-divider",
    TEXT: "on-surface on-primary-container on-secondary-container on-tertiary-container on-tonal-container "
          "on-surface-primary inverse-surface secondary tertiary",
    SECOND: "on-surface-variant on-surface-subtle on-surface-secondary",
    OFF: "outline tonal-outline neutral-outline",
    WHITE: "primary state-focus-ring on-header-primary surface-numbered-foreground",
}
# What Helium mixes from them for single parts.
PARTS = {
    PAGE: "webui-page-background webui-dialog-background settings-webui-page-background "
          "history-clusters-side-panel-dialog-background",
    CARD: "webui-card-background settings-info-card-background history-embeddings-background",
    RAISED: "webui-dialog-container-background list-item-url-favicon-background history-embeddings-image-background "
            "menu-button-background progress-bar-background textfield-filled-background",
    CHOSEN: "chip-background-selected list-item-folder-icon-background button-background-tonal "
            "button-background-tonal-focused history-embeddings-image-background-gradient-start "
            "history-embeddings-image-background-gradient-end",
    LINE: "history-page-separator history-embeddings-divider history-clusters-side-panel-divider chip-border",
    TEXT: "history-embeddings-foreground list-item-folder-icon-foreground button-foreground-tonal "
          "chip-foreground chip-foreground-selected chip-icon-selected toggle-button-thumb-on-hover",
    SECOND: "sys-on-header-primary-inactive textfield-foreground-icon textfield-foreground-label history-page-text history-embeddings-foreground-subtle icon-secondary",
    OFF: "checkbox-outline combobox-container-outline textfield-filled-underline toggle-button-track-on "
         "toggle-button-thumb-off toggle-button-shadow",
    WHITE: "history-page-bookmark-star settings-columned-section-description-header chip-icon checkbox-container "
           "progress-bar button-background-prominent button-background-prominent-focused focusable-border-focused "
           "toggle-button-thumb-on",
    "#1c1d1f": "checkbox-check button-foreground-prominent",
}
# From before those colors. The blues are for links, marks and switches.
OLDER = {
    "google-blue-50-rgb": "242,242,244", "google-blue-100-rgb": "242,242,244", "google-blue-200-rgb": "242,242,244",
    "google-blue-300-rgb": "255,255,255", "google-blue-400-rgb": "242,242,244", "google-blue-500-rgb": "191,193,196",
    "google-blue-600-rgb": "142,142,146", "google-blue-700-rgb": "116,117,121", "google-blue-800-rgb": "70,70,72",
    "google-blue-900-rgb": "46,46,48", "google-grey-400-rgb": "191,193,196", "google-grey-500-rgb": "160,160,164",
    "google-grey-600-rgb": "142,142,146", "google-grey-700-rgb": "100,100,104", "google-grey-800-rgb": "70,70,72",
    "google-grey-900-rgb": "28,28,30", "md-background-color": PAGE, "md-loading-message-color": SECOND,
}
COLORS = "\nhtml {%s}\n" % "".join(
    f"--{name}:{color}!important;" for name, color in
    [(f"color-sys-{name}", color) for color, names in SYSTEM.items() for name in names.split()]
    + [(f"color-{name}", color) for color, names in PARTS.items() for name in names.split()] + list(OLDER.items()))

FIRST_START = """
:root:root {
    --font: Inter, sans-serif; --primary: #f2f2f4; --secondary: #bfc1c4; --tertiary: #8e8e92; --white: #1c1c1e;
    --helium-blue: #fff; --helium-blue-hover: #fff; --helium-blue-press: #d4d5d8; --helium-elevated: #fff;
    --bg-surface: #1c1c1e; --bg-gradient-start: #1c1c1e; --bg-gradient-end: #1c1c1e;
    --intro-gradient-start: #1c1c1e; --intro-gradient-end: #1c1c1e; --tooltip-bg: #2e2e30;
}
#welcome-text p, #welcome-buttons button.primary { display: none !important; }
#welcome-buttons button { background: #fff !important; color: #1c1c1e !important; }
"""
CHANGES = (
    ("colors", (b"--md-toolbar-height:", b"--md-toolbar-border:", b"--md-background-color:"), COLORS),
    ("first start", (b"--helium-blue-press:", b"--bg-gradient-start:", b"@font-face"), FIRST_START),
)


def read(pack):
    """The head of the pack, the resources as [id, data], and the aliases after their list."""
    version, _, count, aliases = struct.unpack_from("<IIHH", pack)
    if version != 5:
        raise ValueError(f"version {version}")
    entries = [struct.unpack_from("<HI", pack, 12 + 6 * index) for index in range(count + 1)]
    after = 12 + 6 * (count + 1)
    if entries[0][1] != after + 4 * aliases or entries[-1][1] != len(pack):
        raise ValueError("another order")
    return pack[:12], [[name, pack[start:end]] for (name, start), (_, end) in zip(entries, entries[1:])], pack[after:after + 4 * aliases]


def write(head, resources, aliases):
    at = 12 + 6 * (len(resources) + 1) + len(aliases)
    table = b""
    for name, data in [*resources, (0, b"")]:
        table += struct.pack("<HI", name, at)
        at += len(data)
    return b"".join([head, table, aliases, *(data for _, data in resources)])


def change(pack):
    """The pack with our rules, and the names of those that found no place."""
    head, resources, aliases = read(pack)
    texts = {index: gzip.decompress(data) for index, (_, data) in enumerate(resources)
             if data[:2] == b"\x1f\x8b" and len(data) < 20_000}
    missing = []
    for name, has, rules in CHANGES:
        found = [index for index, text in texts.items() if all(part in text for part in has)]
        if len(found) != 1:
            missing.append(name)
            continue
        resources[found[0]][1] = gzip.compress(texts[found[0]] + rules.encode(), mtime=0)
    return write(head, resources, aliases), missing


def main(path):
    with open(path, "rb") as file:
        pack = file.read()
    try:
        changed, missing = change(pack)
    except (ValueError, struct.error, OSError, EOFError) as error:
        changed, missing = pack, [f"everything ({error})"]
    for name in missing:
        print(f"::warning::Helium's pages are built differently now and keep their own look: {name}")
    with open(path, "wb") as file:
        file.write(changed)


if __name__ == "__main__":
    main(sys.argv[1])
