#!/usr/bin/python3 -I
"""Change what Waydroid does with notifications, apps, downloads and the controller.

Usage: patch-waydroid.py
"""

import os
import py_compile
import sys
from pathlib import Path

ROOT = Path(os.environ.get("THOR_ROOT", "/"))
SERVICES = "usr/lib/waydroid/tools/services"
RESUME = '''def resume(url, path):
    """Download a large file, from where an earlier try stopped."""
    folder = os.path.dirname(path)
    for name in os.listdir(folder):
        # Of an older Android.
        if os.path.join(folder, name) != path:
            os.remove(os.path.join(folder, name))
    logging.info("Downloading " + url)
    bar = ["--progress-bar"] if sys.stderr.isatty() else ["--silent", "--show-error"]
    for wait in (5, 15, 30, 0):
        # Gives up on a connection that stands still, as after sleep.
        code = subprocess.run(["curl", *bar, "--fail", "--location", "--proto", "=https", "--connect-timeout", "30",
                               "--speed-limit", "1000", "--speed-time", "60", "--continue-at", "-",
                               "--output", path, url], check=False).returncode
        if code == 0:
            return path
        # This server can't go on in the middle.
        if code in (33, 36) and os.path.exists(path):
            os.remove(path)
        time.sleep(wait)
    raise OSError(f"Download failed, curl said {code}")


'''
CODECS = '''def without_missing_codecs():
    """The Android for processors without 32-bit programs announces a service for video, but
    doesn't have it. Whatever asks for that service waits forever, Android's program for the
    shared files too, so that no app could open or save any."""
    vendor = tools.config.defaults["rootfs"] + "/vendor"
    ours = tools.config.defaults["overlay"] + "/vendor/etc/vintf/manifest.xml"
    if os.path.exists(ours):
        os.remove(ours)
    if glob.glob(vendor + "/bin/hw/android.hardware.media.omx@*"):
        return
    with open(vendor + "/etc/vintf/manifest.xml") as f:
        manifest = f.read()
    fixed = re.sub(r"\\s*<hal [^>]*>\\s*<name>android\\.hardware\\.media\\.omx</name>.*?</hal>", "", manifest, flags=re.DOTALL)
    if fixed != manifest:
        os.makedirs(os.path.dirname(ours), exist_ok=True)
        with open(ours, "w") as f:
            f.write(fixed)
        os.chmod(ours, 0o644)


'''
CHANGES = {
    # Android has the controller while this file is missing, see android-windows.
    # Armada's own file is for Game Mode, where our Android never runs.
    "usr/libexec/armada/waydroid-input-setup": [
        ('BOTTOM_SCREEN = Path("/run/user/1000/armada-bottom-screen-active")',
         'BOTTOM_SCREEN = Path("/run/thor-android/no-gamepad")')],
    # Android is over 1 GB. Waydroid would start over whenever the download breaks off.
    "usr/lib/waydroid/tools/helpers/http.py": [
        ("    if os.path.exists(path):\n        if cache:\n",
         "    if not cache:\n        return resume(url, path)\n    if os.path.exists(path):\n        if cache:\n"),
        ("def download(args, url, prefix,", RESUME + "def download(args, url, prefix,"),
        ("import shutil\n", "import shutil\nimport subprocess\nimport sys\n")],
    "usr/lib/waydroid/tools/helpers/images.py": [
        ("def mount_rootfs(", CODECS + "def mount_rootfs("),
        ('                           tools.config.defaults["rootfs"] + "/vendor")\n    if cfg["waydroid"]["mount_overlays"] == "True":\n',
         '                           tools.config.defaults["rootfs"] + "/vendor")\n    if cfg["waydroid"]["mount_overlays"] == "True":\n'
         '        without_missing_codecs()\n'),
        ("import os\n", "import glob\nimport os\nimport re\n")],
    # Goes to the window if the app is open already.
    f"{SERVICES}/user_manager.py": [('"Exec", f"waydroid app launch {packageName}")',
                                     '"Exec", f"thor-android open {packageName}")')],
    f"{SERVICES}/notification_manager.py": [
        # Our shell can restart, and then has a new address.
        ('get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications")',
         'get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications", follow_name_owner_changes=True)'),
        # Not Android's own, like the one about our keyboard, or Google's about setting up
        # a phone, and not the empty ones that stand for a group.
        ("        app_icon = \"\"\n",
         "        app_icon = \"\"\n"
         "        if package_name in (\"android\", \"com.android.systemui\", \"com.google.android.setupwizard\") or not (summary or body or image_data):\n"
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
