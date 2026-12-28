#!/usr/bin/python3 -I
"""Install our OS on three empty partitions, the way Armada's installer does.

Usage: make.py <armada-installer> <image without tag> <digest> <esp> <boot> <root> <empty work dir>

Runs as root inside a container of the image itself, which has the tools. The
partitions are block devices with 4096-byte sectors. Armada's installer copies
the system that is running, so this first downloads ours to where it can copy it
from. All of the layout stays Armada's, so it follows changes there.
"""

import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SECTOR = 4096
# Only while the image is made: a smaller download, and just as fast to read.
COMPRESS = ("compress=zstd:1", "compress=zstd:9")


def replace_once(text, old, new):
    if text.count(old) != 1:
        sys.exit(f"ERROR: Armada's installer changed, cannot find: {old}")
    return text.replace(old, new)


def download(image, digest, repo):
    """Store the image in a new OSTree repository, and return its commit."""
    subprocess.run(["ostree", "init", f"--repo={repo}", "--mode=bare"], check=True)
    subprocess.run(["bootc", "internals", "ostree-container", "image", "pull", repo,
                    f"ostree-unverified-registry:{image}@{digest}"], check=True)
    refs = subprocess.run(["ostree", "refs", f"--repo={repo}", "--list", "ostree/container/image"],
                          check=True, stdout=subprocess.PIPE, text=True).stdout.split()
    if len(refs) != 1:
        sys.exit(f"ERROR: expected one downloaded image, found: {refs}")
    return subprocess.run(["ostree", "rev-parse", f"--repo={repo}", refs[0]],
                          check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def grow_at_start(fstab):
    """Let the file system fill its partition, which is bigger on a real device.

    Armada's service for that only does it when it could grow the partition too.
    """
    lines = fstab.splitlines()
    var = [i for i, line in enumerate(lines) if line.split()[1:3] == ["/var", "btrfs"]]
    if len(var) != 1:
        sys.exit("ERROR: Armada's installer writes another fstab now")
    fields = lines[var[0]].split()
    fields[3] += ",x-systemd.growfs"
    lines[var[0]] = " ".join(fields)
    return "\n".join(lines) + "\n"


def main(script, image, digest, esp, boot, root, work):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        sys.exit(f"ERROR: not a digest: {digest}")
    armada = runpy.run_path(script)
    gio, ostree = armada["ostree_api"]()
    from gi.repository import GLib

    repo_dir = f"{work}/repo"
    commit = download(image, digest, repo_dir)
    repo = ostree.Repo.new(gio.File.new_for_path(repo_dir))
    repo.open(None)

    # Stands in for the running system. Updates come from the stable tag.
    origin = GLib.KeyFile.new()
    origin.set_string("origin", "container-image-reference", f"ostree-unverified-registry:{image}:stable")
    running = SimpleNamespace(get_unlocked=lambda: ostree.DeploymentUnlockedState.NONE,
                              get_origin=lambda: origin, get_csum=lambda: commit)
    source = armada["SourceImage"].read(repo, running)

    # It finds partitions by number.
    device = f"{work}/disk0"
    for number, node in enumerate((esp, boot, root), 1):
        os.symlink(node, f"{device}p{number}")
    plan = SimpleNamespace(
        table=SimpleNamespace(device=device, sector_size=SECTOR),
        create=[armada["Partition"](number, 0, 0, "", "") for number in (1, 2, 3)])

    class Installation(armada["Installation"]):
        def mount(self, source, target, options=None):
            super().mount(source, target, replace_once(options, *COMPRESS) if options else None)

    job = Installation(plan)
    try:
        job.deploy(source, armada["base_kargs"]())
        fstabs = list((job.work / "target").glob("ostree/deploy/default/deploy/*/etc/fstab"))
        if len(fstabs) != 1:
            sys.exit(f"ERROR: expected one fstab, found: {fstabs}")
        fstabs[0].write_text(grow_at_start(fstabs[0].read_text(encoding="utf-8")), encoding="utf-8")
        # What was deleted again shouldn't be downloaded.
        subprocess.run(["sync"], check=True)
        for mount in ("target", "target/boot"):
            subprocess.run(["fstrim", "-v", job.work / mount], check=True)
        subprocess.run(["btrfs", "filesystem", "usage", job.work / "target"], check=True)
        subprocess.run(["df", "-h", job.work / "target/boot", job.work / "target/boot/efi"], check=True)
    finally:
        job.close()


if __name__ == "__main__":
    if len(sys.argv) != 8:
        sys.exit(__doc__)
    main(*sys.argv[1:])
