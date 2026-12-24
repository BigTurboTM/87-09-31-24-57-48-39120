#!/usr/bin/python3 -I
"""Pack what customize.sh changed in a container into one image layer.

Usage: make-layer.py <mounted container> <podman diff --format json> <layer.tar.gz>

Only our changes go in the layer. Armada's own layers are reused untouched, so
a Thor that already has them downloads just this one.
"""

import gzip
import json
import os
import sys
import tarfile

# podman and dnf-style tools leave these behind; none of them belong in the image.
IGNORED = ("/run", "/tmp", "/var", "/dev", "/proc", "/sys", "/root",
           "/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/etc/mtab",
           "/etc/.pwd.lock", "/etc/ld.so.cache", "/usr/share/containers")


def ignored(path):
    return any(path == p or path.startswith(p + "/") for p in IGNORED)


def clean(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mtime = 0
    return info


def main(root, diff_path, output):
    with open(diff_path, encoding="utf-8") as f:
        diff = json.load(f)
    deleted = [p for p in diff.get("deleted") or [] if not ignored(p)]
    if deleted:
        sys.exit(f"ERROR: the layer cannot delete files: {deleted}")
    added = {p for p in diff.get("added") or [] if not ignored(p)}
    changed = {p for p in diff.get("changed") or [] if not ignored(p)}
    packed = []
    with open(output, "wb") as raw, \
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(added | changed):
            source = os.path.join(root, path.lstrip("/"))
            is_dir = os.path.isdir(source) and not os.path.islink(source)
            if is_dir and path not in added:
                continue  # an existing directory: only its contents changed
            if not path.startswith("/usr/"):
                sys.exit(f"ERROR: unexpected change outside /usr: {path}")
            tar.add(source, arcname=path.lstrip("/"), recursive=False, filter=clean)
            packed.append(path)
    if not packed:
        sys.exit("ERROR: nothing changed")
    print("\n".join(packed))


if __name__ == "__main__":
    main(*sys.argv[1:])
