#!/usr/bin/python3 -I
"""Teach Armada's own switches about the Pond desktop.

Armada knows two desktops by name. Each edit has to find exactly the text it
expects, so a release that changes one of these files stops the build.
Usage: add-choice.py [root]
"""

import pathlib
import sys

EDITS = {
    # Armada Control's service, which stores the choice.
    "usr/libexec/armada/armada-control": [(
        '''    "mobile": "armada-plasma-mobile.desktop",
}''',
        '''    "mobile": "armada-plasma-mobile.desktop",
    "pond": "armada-pond.desktop",
}''',
    )],
    # Its page in Game Mode, which lists them.
    "usr/share/decky-plugins/armada-control/py_modules/armada_control/system.py": [(
        '''    "desktop": "Plasma Desktop"
}''',
        '''    "desktop": "Plasma Desktop",
    "pond": "Pond Desktop",
}''',
    ), (
        '''    modes = ["desktop", "mobile"]
''',
        '''    modes = ["desktop", "mobile", "pond"]
''',
    )],
    # The boot shortcut and the fallback for when steamos-manager is down.
    "usr/libexec/armada/session-control": [(
        '''    desktop_session=armada-plasma-mobile.desktop
fi
''',
        '''    desktop_session=armada-plasma-mobile.desktop
elif grep -Eqs '^desktop_session[[:space:]]*=[[:space:]]*"armada-pond\\.desktop"' "${STEAMOS_MANAGER_STATE}"; then
    desktop_session=armada-pond.desktop
fi
''',
    )],
}


def main(root="/"):
    for name, edits in EDITS.items():
        path = pathlib.Path(root) / name
        text = path.read_text(encoding="utf-8")
        for old, new in edits:
            if text.count(old) != 1:
                sys.exit(f"ERROR: {path} changed, cannot add the Pond desktop")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
