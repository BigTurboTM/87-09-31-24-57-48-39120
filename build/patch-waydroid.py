#!/usr/bin/python3 -I
"""Change what Waydroid does with notifications, apps, the controller and sleep.

Usage: patch-waydroid.py
"""

import os
import py_compile
import sys
from pathlib import Path

ROOT = Path(os.environ.get("THOR_ROOT", "/"))
SERVICES = "usr/lib/waydroid/tools/services"
CHANGES = {
    # Android must not keep the Thor awake. Its alarms still need wake_alarm, or they
    # would run late after sleep: see the sleep hook 46-thor-android.
    "usr/lib/waydroid/data/configs/config_base": [(" wake_alarm block_suspend sys_time", " wake_alarm sys_time")],
    # Android has the controller while this file is missing, see android-windows.
    # Armada's own file is for Game Mode, where our Android never runs.
    "usr/libexec/armada/waydroid-input-setup": [
        ('BOTTOM_SCREEN = Path("/run/user/1000/armada-bottom-screen-active")',
         'BOTTOM_SCREEN = Path("/run/thor-android/no-gamepad")')],
    # Goes to the window if the app is open already.
    f"{SERVICES}/user_manager.py": [('"Exec", f"waydroid app launch {packageName}")',
                                     '"Exec", f"thor-android open {packageName}")')],
    f"{SERVICES}/notification_manager.py": [
        # Our shell can restart, and then has a new address.
        ('get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications")',
         'get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications", follow_name_owner_changes=True)'),
        # Not Android's own, like the one about our keyboard, and not the empty ones
        # that stand for a group.
        ("        app_icon = \"\"\n",
         "        app_icon = \"\"\n"
         "        if package_name in (\"android\", \"com.android.systemui\") or not (summary or body or image_data):\n"
         "            return INotifications.ID_NONE\n"),
        ("            return dbus_proxy.Notify(app_name, replaces_id, app_icon, summary, body, actions_flat, hints, expire_timeout)\n",
         "            shown = dbus_proxy.Notify(app_name, replaces_id, app_icon, summary, body, actions_flat, hints, expire_timeout)\n"
         "            packages[int(shown)] = package_name\n"
         "            return shown\n"),
        ("            listener.onActionInvoked(int(notification_id), str(action_id), str(token))\n",
         "            listener.onActionInvoked(int(notification_id), str(action_id), str(token))\n"
         "        # The app may have a window already, which Android can't bring to the front.\n"
         "        if int(notification_id) in packages:\n"
         "            subprocess.Popen([\"/usr/bin/thor-android\", \"focus\", packages[int(notification_id)]])\n"),
        ("    pending_tokens = dict()\n", "    pending_tokens = dict()\n    packages = dict()\n"),
        ("import os\nimport threading\n", "import os\nimport subprocess\nimport threading\n"),
    ],
}


def main():
    for name, changes in CHANGES.items():
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        for old, new in changes:
            if text.count(old) != 1:
                sys.exit(f"ERROR: {path} changed, cannot find:\n{old}")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
        if path.suffix == ".py":
            # Python would go by the time of the file, which our image doesn't keep.
            for optimize in (0, 1):
                py_compile.compile(str(path), dfile=f"/{name}", doraise=True, optimize=optimize,
                                   invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


if __name__ == "__main__":
    main()
