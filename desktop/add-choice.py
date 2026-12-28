#!/usr/bin/python3 -I
"""Teach Armada's own switches about the Pond desktop, and make it the default.
The desktop may also set the bottom screen's brightness.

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
    "pond": "thor-pond.desktop",
}''',
    ), (
        '''    except OSError:
        return "desktop"

    match = re.search(r'(?m)^desktop_session''',
        '''    except OSError:
        return "pond"

    match = re.search(r'(?m)^desktop_session''',
    ), (
        '''        if session == mode_session:
            return mode
    return "desktop"
''',
        '''        if session == mode_session:
            return mode
    return "pond"
''',
    ), (
        # It keeps the bottom screen at the level it stored, so the desktop's slider has
        # to go through it. Only root could.
        '''    if action == "reapply_perf":
        return PERF.reapply()
''',
        '''    if action == "reapply_perf":
        return PERF.reapply()
    if action == "set_bottom_screen_brightness":
        return action_set_bottom_screen_brightness(request)
''',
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
        '''    modes = ["pond", "desktop", "mobile"]
''',
    )],
    # The boot shortcut and the fallback for when steamos-manager is down.
    "usr/libexec/armada/session-control": [(
        '''desktop_session=armada-plasma.desktop
if [[''',
        '''desktop_session=thor-pond.desktop
if [[''',
    ), (
        '''    desktop_session=armada-plasma-mobile.desktop
fi
''',
        '''    desktop_session=armada-plasma-mobile.desktop
elif grep -Eqs '^desktop_session[[:space:]]*=[[:space:]]*"armada-plasma\\.desktop"' "${STEAMOS_MANAGER_STATE}"; then
    desktop_session=armada-plasma.desktop
fi
''',
    )],
    # Runs at the start of every session and fills in the choice when there is none.
    # Armada filled in Plasma, which looks the same as choosing it, so that is
    # changed to Pond once. Choosing Plasma after that is kept.
    # On a system without Pond, Armada's own version of this script puts Plasma back,
    # but only when the name doesn't start with "armada-". So ours doesn't.
    "usr/libexec/armada/steam-default-session": [(
        "default_session=${ARMADA_DEFAULT_DESKTOP_SESSION:-armada-plasma.desktop}",
        '''default_session=${ARMADA_DEFAULT_DESKTOP_SESSION:-thor-pond.desktop}
pond_offered=${XDG_STATE_HOME:-$HOME/.local/state}/thor/pond-offered''',
    ), (
        '''case "${current}" in
    armada-*.desktop) exit 0 ;;
esac

"${steamosctl}" set-default-desktop-session "${default_session}"
''',
        '''case "${current}" in
    armada-plasma.desktop)
        [[ -e "${pond_offered}" ]] || "${steamosctl}" set-default-desktop-session thor-pond.desktop
        ;;
    thor-pond.desktop|armada-plasma-mobile.desktop) ;;
    *) "${steamosctl}" set-default-desktop-session "${default_session}" ;;
esac
mkdir -p "${pond_offered%/*}"
: >"${pond_offered}"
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
