#!/usr/bin/python3 -I
"""Say only what helps while the Thor starts and shuts down. Runs inside the image.

Each edit has to find exactly the text it expects, so a release of Armada that changes one of
these files stops the build.
Usage: words.py [root]
"""

import pathlib
import sys

SCRIPTS = "usr/libexec/armada/"
EDITS = {
    # Starting needs no words. An empty line also takes away what stood there before.
    "usr/lib/dracut/modules.d/91armada-splash/armada-splash-initrd.service": [
        ('printf "Preparing Armada\\n"', 'printf "\\n"'),
    ],
    "usr/lib/systemd/system/armada-splash-early.service": [
        ("ExecStartPre=/usr/libexec/armada/armada-splash-progress Preparing Armada\n",
         "ExecStartPre=/usr/libexec/armada/armada-splash-progress\n"),
    ],
    # After 20 seconds. The journal says what it waits for.
    SCRIPTS + "armada-splash-stall": [
        ('armada-splash-progress "Waiting for ${job}"', 'armada-splash-progress "Still starting"'),
    ],
    SCRIPTS + "armada-splash-shutdown-msg": [
        ('msg="Applying update. Do not power off."', 'msg="Installing the update. Leave the Thor on."'),
    ],
    # Game Mode, until Steam is there.
    SCRIPTS + "armada-splash-run": [
        ('say "Starting Steam"\n', 'ARMADA_SPLASH_STATUS="$STATUS" "$PROGRESS"\n'),
        ('say "Still starting. First boot installs Steam and can take a few minutes."', 'say "Still starting"'),
        ('''        # Valve's wording; drop its trailing ellipsis to match the rest.
        *) say "$(sed -E 's/^\\[-+\\] *//; s/\\.\\.\\.$//' <<<"$raw")" ;;
''', '''        *)
            if [[ $raw =~ ^\\[\\ *([0-9]+)%\\] ]]; then say "Updating Steam, ${BASH_REMATCH[1]}%"
            else say "Updating Steam"; fi ;;
'''),
        ('say "Restarting Steam"', 'say "Updating Steam"'),
        # What went wrong is in last-steam-failure.log. After a restart, the desktop opens.
        ('''msg="!Steam launch failed (exit ${code})"
[[ -n "$tail_line" ]] && msg="${msg}"$'\\n'"!${tail_line}"
say "$msg"
''', '''say "Steam didn’t start. Restart the Thor."
'''),
    ],
}


def main(root="/"):
    for name, edits in EDITS.items():
        path = pathlib.Path(root) / name
        text = path.read_text(encoding="utf-8")
        for old, new in edits:
            if text.count(old) != 1:
                sys.exit(f"ERROR: {path} changed: look at what it says at startup")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
