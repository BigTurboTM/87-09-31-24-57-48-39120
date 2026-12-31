#!/usr/bin/python3
"""Draw our icon theme for the programs of KDE: glass folders and files, white line signs.

Usage: icons.py <breeze-dark's directory> <empty output directory>

Whatever isn't drawn here comes from Breeze. Its colored folders and files are all
replaced, so none stands out: that is what its directory is read for.
"""
import re
import sys
from pathlib import Path

# Line signs, 24 x 24, in the manner of our own panels' icons.
FRAME = "M6 5h12a2.5 2.5 0 0 1 2.5 2.5v9A2.5 2.5 0 0 1 18 19H6a2.5 2.5 0 0 1-2.5-2.5v-9A2.5 2.5 0 0 1 6 5z"
BIN = ("M4.5 6.5h15M9.5 6.3V4h5v2.3M6.5 6.8l.8 12.2a1.5 1.5 0 0 0 1.5 1.5h6.4a1.5 1.5 0 0 0 1.5-1.5l.8-12.2"
       "M10.2 10.5v6M13.8 10.5v6")
BOX = "M5.5 8.5h13V19a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 19zM4 4.5h16v4H4z"
LENS = "M10.8 17.3a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.6 15.6 20 20"
SIGNS = {
    "home": "M4 11.2 12 4l8 7.2V19a1.5 1.5 0 0 1-1.5 1.5H15V15H9v5.5H5.5A1.5 1.5 0 0 1 4 19z",
    "down": "M12 4v11M7.5 10.8 12 15.2l4.5-4.4M5 20h14",
    "picture": FRAME + "M4 16.5l4.8-4.7 4 4 2.5-2.4 5 4.6M15.5 9.2v.1",
    "page": "M7.5 3.5H14l4.5 4.5v11a1.5 1.5 0 0 1-1.5 1.5H7.5A1.5 1.5 0 0 1 6 19V5a1.5 1.5 0 0 1 1.5-1.5zM14 3.8V8h4.3",
    "music": "M9 17.5V6.5l10-2v11M9 17.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM19 15.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z",
    "video": FRAME + "M10.2 9.2v5.6l4.6-2.8z",
    "desktop": "M5.5 4.5h13A1.5 1.5 0 0 1 20 6v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 15V6a1.5 1.5 0 0 1 1.5-1.5zM9 20h6",
    "trash": BIN,
    "folder": "M3.5 7A1.8 1.8 0 0 1 5.3 5.2h4l2.2 2.3h7.2A1.8 1.8 0 0 1 20.5 9.3v8.4a1.8 1.8 0 0 1-1.8 1.8H5.3a1.8 1.8 0 0 1-1.8-1.8z",
    "card": "M7 3.5h7l4 4V19a1.5 1.5 0 0 1-1.5 1.5h-9.5A1.5 1.5 0 0 1 5.5 19V5A1.5 1.5 0 0 1 7 3.5zM9 7.5v2M12 7.5v2",
    "back": "M14.5 5.5 8 12l6.5 6.5",
    "next": "M9.5 5.5 16 12l-6.5 6.5",
    "up": "M5.5 14.5 12 8l6.5 6.5",
    "find": LENS,
    "larger": LENS + "M10.8 8.3v5M8.3 10.8h5",
    "smaller": LENS + "M8.3 10.8h5",
    "menu": "M5 7.5h14M5 12h14M5 16.5h14",
    "grid": "M5 5h5.2v5.2H5zM13.8 5H19v5.2h-5.2zM5 13.8h5.2V19H5zM13.8 13.8H19V19h-5.2z",
    "list": "M9 6.5h10.5M9 12h10.5M9 17.5h10.5M4.7 6.5v.1M4.7 12v.1M4.7 17.5v.1",
    "cut": "M8.7 15.7 18 4.5M15.3 15.7 6 4.5M9 17.8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM20 17.8a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z",
    "copy": "M9.5 8.5h8A1.5 1.5 0 0 1 19 10v8.5a1.5 1.5 0 0 1-1.5 1.5h-8A1.5 1.5 0 0 1 8 18.5V10a1.5 1.5 0 0 1 1.5-1.5zM5 15.5V6A1.5 1.5 0 0 1 6.5 4.5H15",
    "paste": "M8.5 5.5h-2A1.5 1.5 0 0 0 5 7v12a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V7a1.5 1.5 0 0 0-1.5-1.5h-2M9 3.5h6v4H9z",
    "rename": "M5 19.5l1-4.2L16 5.2l3.2 3.2L9.2 18.5zM13.5 7.8l3.2 3.2",
    "info": "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17zM12 11.2v5M12 7.9v.1",
    "plus": "M12 5v14M5 12h14",
    "pack": BOX + "M10 12.5h4",
    "unpack": BOX + "M12 17.8v-6M9.5 14 12 11.5l2.5 2.5",
    "open": "M18 13.5V18a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 18V7.5A1.5 1.5 0 0 1 6 6h4.5M14 4.5h5.5V10M19.2 4.8 11 13",
    "share": "M12 15V4M8 7.5l4-3.7 4 3.7M7.5 11H6v9h12v-9h-1.5",
    "close": "M6.5 6.5l11 11M17.5 6.5l-11 11",
    "check": "M5 12.8l4.5 4.4L19 7.5",
    "sort": "M7.5 5v14M4.5 16l3 3 3-3M13.5 6.5h6M13.5 12h4.5M13.5 17.5h3",
    "tag": "M4 4.5h7.5l8.5 8.5-7 7L4.5 11.5zM8.3 8.7v.1",
    "save": "M6 4.5h10l3.5 3.5V18a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 18V6A1.5 1.5 0 0 1 6 4.5zM8 4.8v4h7v-4M8 19.2V14h8v5.2",
    "undo": "M8.5 5 4.5 9l4 4M5 9h9a5.5 5.5 0 0 1 0 11h-3.5",
    "redo": "M15.5 5l4 4-4 4M19 9h-9a5.5 5.5 0 0 0 0 11h3.5",
    "turn-left": "M4.5 5v5h5M5 9.8a7.5 7.5 0 1 1-.5 3.7",
    "turn-right": "M19.5 5v5h-5M19 9.8a7.5 7.5 0 1 0 .5 3.7",
    "whole": "M4.5 9V4.5H9M15 4.5h4.5V9M19.5 15v4.5H15M9 19.5H4.5V15",
    "settings": "M4 7.5h9M17 7.5h3M4 16.5h3M11 16.5h9M17 7.5a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM11 16.5a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
    "eye": "M3 12c2.4-4.3 5.4-6.5 9-6.5s6.6 2.2 9 6.5c-2.4 4.3-5.4 6.5-9 6.5S5.4 16.3 3 12zM14.8 12a2.8 2.8 0 1 1-5.6 0 2.8 2.8 0 0 1 5.6 0z",
    "column": FRAME + "M9.5 5v14",
    "select": "M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0zM8.4 12.3l2.5 2.5 4.8-5.2",
    "print": "M7.5 9V4.5h9V9M7.5 16.5H5V10a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v6.5h-2.5M7.5 14h9v5.5h-9z",
}

# On buttons, in menus and in the file manager's side column, by the names programs use.
SMALL = {
    "home": "go-home user-home",
    "down": "folder-download folder-downloads",
    "picture": "folder-image folder-pictures gwenview org.kde.gwenview view-preview viewimage",
    "page": "folder-documents",
    "music": "folder-music folder-sound",
    "video": "folder-video folder-videos",
    "desktop": "user-desktop",
    "trash": "archive-remove edit-delete edit-delete-remove trash-empty user-trash user-trash-full",
    "folder": "document-open-folder folder",
    "card": "media-flash media-flash-sd-mmc media-flash-memory-stick",
    "back": "arrow-left go-previous",
    "next": "arrow-right go-next",
    "up": "arrow-up go-up",
    "find": "edit-find search",
    "larger": "zoom-in",
    "smaller": "zoom-out",
    "menu": "application-menu open-menu-symbolic",
    "grid": "view-choose view-list-icons",
    "list": "view-list-details view-list-tree",
    "cut": "edit-cut",
    "copy": "edit-copy edit-copy-path",
    "paste": "edit-paste",
    "rename": "document-edit edit-image edit-rename",
    "info": "document-properties",
    "plus": "archive-insert bookmark-new document-new folder-new list-add",
    "pack": "ark",
    "unpack": "archive-extract",
    "open": "document-export document-open system-run",
    "share": "document-share",
    "close": "dialog-cancel dialog-close edit-clear-all window-close window-close-symbolic",
    "check": "dialog-ok dialog-ok-apply edit-select-all",
    "sort": "view-sort view-sort-ascending",
    "tag": "tag",
    "save": "document-save document-save-as",
    "undo": "edit-undo",
    "redo": "edit-redo",
    "turn-left": "object-rotate-left",
    "turn-right": "object-rotate-right",
    "whole": "view-fullscreen zoom-fit-best",
    "settings": "configure",
    "eye": "document-preview document-preview-archive view-hidden view-visible",
    "column": "sidebar-collapse sidebar-collapse-left sidebar-expand sidebar-expand-left",
    "select": "quickwizard",
    "print": "document-print",
}

# The sign on a folder.
FOLDERS = {
    "folder-documents": "page", "folder-download": "down", "folder-downloads": "down", "folder-image": "picture",
    "folder-music": "music", "folder-pictures": "picture", "folder-sound": "music", "folder-video": "video",
    "folder-videos": "video", "user-desktop": "desktop", "user-home": "home", "user-trash": "trash",
    "user-trash-full": "trash",
}

# What a file shows, by the first of these that its icon's name has.
FILES = [
    (r"pdf", "PDF"), (r"android", "APK"), (r"7z", "7Z"), (r"rar", "RAR"), (r"iso|cd-image|raw-disk", "ISO"),
    (r"tar|tgz|bzip|gzip|-xz|zstd|lzma", "TAR"), (r"zip|archive|compress|java", "ZIP"),
    (r"rpm|deb|package", "PKG"), (r"^audio|playlist", "music"), (r"^video|matroska", "video"),
    (r"^image|photoshop|krita|xcf", "picture"), (r"executable|x-ms-dos|desktop|appimage", "open"),
]

DEFS = """<linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" stop-opacity=".23"/></linearGradient>
<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset=".32" stop-color="#fff" stop-opacity=".24"/><stop offset=".72" stop-color="#fff" stop-opacity=".14"/><stop offset="1" stop-color="#fff" stop-opacity=".55"/></linearGradient>"""
FRONT = "M3 26.5A6.5 6.5 0 0 1 9.5 20h45a6.5 6.5 0 0 1 6.5 6.5V49a7.5 7.5 0 0 1-7.5 7.5h-43A7.5 7.5 0 0 1 3 49z"
FRONT_EDGE = "M3.6 26.5a5.9 5.9 0 0 1 5.9-5.9h45a5.9 5.9 0 0 1 5.9 5.9V49a6.9 6.9 0 0 1-6.9 6.9h-43A6.9 6.9 0 0 1 3.6 49z"


def svg(size, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">{body}</svg>\n'


def stroke(sign, width):
    return (f'<path d="{SIGNS[sign]}" fill="none" stroke="#fff" stroke-width="{width}" stroke-linecap="round" '
            'stroke-linejoin="round"/>')


def on_glass(sign, top):
    return f'<g transform="translate(20.5 {top}) scale(.96)">{stroke(sign, 1.9)}</g>'


def folder(sign=None):
    return svg(64, f"""<defs>{DEFS}
<linearGradient id="back" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".3"/><stop offset="1" stop-color="#fff" stop-opacity=".12"/></linearGradient></defs>
<path d="M4 15.5A6.5 6.5 0 0 1 10.5 9h11.3c1.9 0 3.7.8 4.9 2.3l2.6 3.2h24.2A6.5 6.5 0 0 1 60 21v8H4z" fill="url(#back)"/>
<path d="{FRONT}" fill="#1c1c1e" fill-opacity=".22"/><path d="{FRONT}" fill="url(#fill)"/>
<path d="{FRONT_EDGE}" fill="none" stroke="url(#edge)" stroke-width="1.1"/>{on_glass(sign, 26) if sign else ""}""")


def sheet(shown=None):
    if shown in SIGNS:
        content = on_glass(shown, 24.5)
    elif shown:
        content = (f'<text x="32" y="43" font-family="Inter" font-weight="600" font-size="11.5" letter-spacing=".3" '
                   f'text-anchor="middle" fill="#fff">{shown}</text>')
    else:
        content = ('<path d="M23 31h18M23 37.5h18M23 44h11" stroke="#fff" stroke-opacity=".9" stroke-width="2" '
                   'stroke-linecap="round"/>')
    return svg(64, f"""<defs>{DEFS}</defs>
<path d="M12 12.5A7.5 7.5 0 0 1 19.5 5H37l15 15v31.5a7.5 7.5 0 0 1-7.5 7.5h-25a7.5 7.5 0 0 1-7.5-7.5z" fill="url(#fill)"/>
<path d="M12.6 12.5a6.9 6.9 0 0 1 6.9-6.9h17.2L51.4 20.3v31.2a6.9 6.9 0 0 1-6.9 6.9h-25a6.9 6.9 0 0 1-6.9-6.9z" fill="none" stroke="url(#edge)" stroke-width="1.1"/>
<path d="M37 5.5V14a6 6 0 0 0 6 6h8.5z" fill="#fff" fill-opacity=".45"/>{content}""")


def question(mark):
    """What questions of programs show beside their text."""
    return svg(64, f"""<defs>{DEFS}</defs><circle cx="32" cy="32" r="27" fill="url(#fill)" fill-opacity=".6"/>
<circle cx="32" cy="32" r="26.4" fill="none" stroke="url(#edge)" stroke-width="1.2"/>
<path d="{mark}" fill="none" stroke="#fff" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>""")


STATUS = {
    "dialog-warning": "M32 18v17M32 45.5v.1", "dialog-error": "M23.5 23.5l17 17M40.5 23.5l-17 17",
    "dialog-information": "M32 29v17M32 18.5v.1",
    "dialog-question": "M25.5 25a6.5 6.5 0 1 1 9.7 5.7c-2.1 1.2-3.2 2.4-3.2 5.3M32 45.5v.1",
}


def names(breeze, kind):
    found = {path.stem for path in (breeze / kind / "64").glob("*.svg")}
    if not found:
        raise SystemExit(f"{breeze} has no {kind}/64")
    return found


def draw(breeze, out):
    def write(directory, drawings):
        """The first of the names that look the same is a file, the others link to it."""
        (out / directory).mkdir(parents=True)
        first = {}
        for name, drawing in sorted(drawings.items()):
            path = out / directory / f"{name}.svg"
            if drawing in first:
                path.symlink_to(first[drawing])
            else:
                path.write_text(drawing, encoding="utf-8")
                first[drawing] = path.name

    small = {name: svg(24, stroke(sign, 1.7)) for sign, all_names in SMALL.items() for name in all_names.split()}
    # Larger scales have directories of their own in Breeze, which would come first.
    for scale in ("", "@2x", "@3x"):
        write(f"small/22{scale}", small)
    write("places/64", {name: folder(FOLDERS.get(name)) for name in names(breeze, "places") | FOLDERS.keys()
                        if name.startswith(("folder", "user-", "inode-directory"))})
    files = names(breeze, "mimetypes") | {"text-plain", "text-x-generic", "application-octet-stream", "unknown"}
    files.add("utilities-file-archiver")
    write("mimetypes/64", {name: folder() if name == "inode-directory" else
                           sheet(next((shown for part, shown in FILES if re.search(part, name)), None))
                           for name in files | {"inode-directory"}})
    write("status/64", {name: question(mark) for name, mark in STATUS.items()})

    sections = [(f"small/22{scale}", 22, number, 8, 26) for scale, number in (("", 1), ("@2x", 2), ("@3x", 3))]
    sections += [("places/64", 64, 1, 28, 512), ("mimetypes/64", 64, 1, 28, 512), ("status/64", 64, 1, 16, 512)]
    index = ["[Icon Theme]", "Name=Glass", "Inherits=breeze-dark,hicolor",
             "Directories=" + ",".join(section[0] for section in sections)]
    for directory, size, scale, least, most in sections:
        index += ["", f"[{directory}]", f"Size={size}", f"Scale={scale}", f"MinSize={least}", f"MaxSize={most}",
                  "Type=Scalable"]
    (out / "index.theme").write_text("\n".join(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    draw(Path(sys.argv[1]), Path(sys.argv[2]))
