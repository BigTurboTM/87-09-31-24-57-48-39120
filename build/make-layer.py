#!/usr/bin/python3 -I
"""Pack what customize.sh changed in a container into one image layer.

Usage: make-layer.py <mounted container> <podman diff --format json> <layer.tar.gz>
                     [list of deleted files] [kernel-layer.tar.gz]

Only files on that list, from remove-apps.sh, may be missing. The layer hides
each with an empty .wh. file, which is how image layers delete.

Only our changes go in the layer. Armada's own layers are reused untouched, so
a Thor that already has them downloads just this one.

The kernel and its early boot image can go in a layer of their own, as they are
large and most updates leave them alone.
"""

import gzip
import json
import os
import sys
import tarfile

# podman and dnf-style tools leave these behind; none of them belong in the image.
IGNORED = ("/run", "/tmp", "/var", "/dev", "/proc", "/sys", "/root",
           "/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/etc/mtab",
           "/etc/.pwd.lock", "/etc/ld.so.cache", "/usr/share/containers",
           # One 100 MB file. It still lists the apps we delete, which harms nothing.
           "/usr/share/rpm")
KERNEL = "/usr/lib/modules/"


def ignored(path):
    return any(path == p or path.startswith(p + "/") for p in IGNORED)


def clean(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mtime = 0
    return info


def whiteouts(root, deleted):
    """The .wh. files for what is gone. One for a directory covers all of it."""
    for path in deleted:
        parent, name = os.path.split(path)
        if os.path.isdir(os.path.join(root, parent.lstrip("/"))):
            yield f"{parent}/.wh.{name}"


def write(output, root, paths, gone):
    """Write a layer, and return what it holds."""
    packed = []
    with open(output, "wb") as raw, \
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in paths:
            tar.add(os.path.join(root, path.lstrip("/")), arcname=path.lstrip("/"),
                    recursive=False, filter=clean)
            packed.append(path)
        for path in gone:
            tar.addfile(tarfile.TarInfo(path.lstrip("/")))
            packed.append(path)
    if not packed:
        sys.exit(f"ERROR: nothing changed for {output}")
    return packed


def main(root, diff_path, output, expected=None, kernel_output=None):
    with open(diff_path, encoding="utf-8") as f:
        diff = json.load(f)
    deleted = [p for p in diff.get("deleted") or [] if not ignored(p)]
    allowed = set()
    if expected:
        with open(expected, encoding="utf-8") as f:
            allowed = set(f.read().splitlines())
    if unexpected := sorted(set(deleted) - allowed):
        sys.exit(f"ERROR: these files are gone but were not meant to be: {unexpected}")
    added = {p for p in diff.get("added") or [] if not ignored(p)}
    changed = {p for p in diff.get("changed") or [] if not ignored(p)}
    paths = []
    for path in sorted(added | changed):
        source = os.path.join(root, path.lstrip("/"))
        if os.path.isdir(source) and not os.path.islink(source) and path not in added:
            continue  # an existing directory: only its contents changed
        if not path.startswith("/usr/"):
            sys.exit(f"ERROR: unexpected change outside /usr: {path}")
        paths.append(path)
    gone = sorted(whiteouts(root, deleted))
    if kernel_output:
        ours = [p for p in paths if p.startswith(KERNEL)]
        paths = [p for p in paths if not p.startswith(KERNEL)]
        print("\n".join(write(kernel_output, root, ours, [p for p in gone if p.startswith(KERNEL)])))
        gone = [p for p in gone if not p.startswith(KERNEL)]
    print("\n".join(write(output, root, paths, gone)))


if __name__ == "__main__":
    main(*sys.argv[1:])
