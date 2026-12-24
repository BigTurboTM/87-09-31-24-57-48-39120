#!/usr/bin/python3 -I
"""Make Armada's updater follow our image only, and show our version.

Usage: own-updates.py <image without tag> <version>
"""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("THOR_ROOT", "/"))
LIB = ROOT / "usr/lib/armada/update-lib"
# When it cannot tell which image is running, Armada's updater installs
# Armada's own. For us that would replace the system, so it stops instead.
FALLBACK = '''    else
        repository="$ARMADA_CANONICAL_REGISTRY"
        desired="$(armada_desired_channel "$booted")"
    fi
'''
NO_FALLBACK = '''    else
        armada_update_log "cannot tell which image is running, so not updating"
        return 1
    fi
'''
# The channel picker in Steam offers these. We publish one.
CHANNELS = 'ARMADA_CHANNELS="stable beta testing"\n'
OUR_CHANNELS = 'ARMADA_CHANNELS="stable"\n'


def replace(text, old, new):
    if text.count(old) != 1:
        sys.exit(f"ERROR: {LIB} changed, cannot find:\n{old}")
    return text.replace(old, new)


def ask_updater(script):
    return subprocess.run(["bash", "-c", f'source "{LIB}"; {script}'],
                          capture_output=True, text=True, check=False)


def set_version(version):
    path = ROOT / "usr/lib/os-release"
    text = path.read_text(encoding="utf-8")
    old = re.search(r'^IMAGE_VERSION="([^"]+)"$', text, re.M)
    if not old or text.count(f'"{old[1]}"') < 3 or f'PRETTY_NAME="Armada {old[1]}"' not in text:
        sys.exit(f"ERROR: {path} changed")
    path.write_text(text.replace(old[1], version), encoding="utf-8")
    # Armada Control and the sleep report show this one.
    (ROOT / "usr/lib/armada/version").write_text(version + "\n", encoding="utf-8")


def main(image, version):
    if not re.fullmatch(r"[a-z0-9.-]+(/[a-z0-9._-]+)+", image) or not re.fullmatch(r"[a-z0-9._-]+", version):
        sys.exit(f"ERROR: bad image or version: {image} {version}")
    text = LIB.read_text(encoding="utf-8")
    text = replace(text, FALLBACK, NO_FALLBACK)
    text = replace(text, CHANNELS, OUR_CHANNELS)
    LIB.write_text(text, encoding="utf-8")
    marker = ROOT / "usr/share/thor/image"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(image + "\n", encoding="utf-8")
    set_version(version)

    # Ask the updater itself, whatever its text looks like.
    for ref in (f"ostree-unverified-registry:{image}:stable", f"ostree-image-signed:docker://{image}:stable"):
        answer = ask_updater(f'armada_update_target "{ref}"').stdout.strip()
        if answer != f"{image} stable":
            sys.exit(f"ERROR: from {ref} the updater would install '{answer}'")
    for ref in ("", "ostree-unverified-image:oci:/somewhere"):
        lost = ask_updater(f'armada_update_target "{ref}"')
        if lost.returncode == 0 or lost.stdout.strip():
            sys.exit(f"ERROR: from '{ref}' the updater would install '{lost.stdout.strip()}'")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
