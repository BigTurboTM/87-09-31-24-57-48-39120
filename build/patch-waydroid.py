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
RESUME = '''PIECE = 64 << 20


def resume(url, path):
    """Download a large file over four connections, each to a mirror of its own if the server
    has some. One slow mirror doesn't hold everything up then. An earlier try's pieces stay."""
    folder = os.path.dirname(path)
    for name in os.listdir(folder):
        # Of an older Android.
        if not os.path.join(folder, name).startswith(path + "."):
            os.remove(os.path.join(folder, name))
    logging.info("Downloading " + url)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0"}), timeout=30) as answer:
        size = int(answer.headers["Content-Range"].split("/")[1]) if answer.status == 206 else None
    # One piece and no going on if the server only sends everything.
    pieces = {f"{path}.{start}": (start, min(start + PIECE, size)) for start in range(0, size, PIECE)} if size else {path + ".0": (0, None)}
    stop = threading.Event()

    def had(piece):
        return os.path.getsize(piece) if os.path.exists(piece) else 0

    def fetch(piece):
        start, end = pieces[piece]
        for wait in (5, 15, 30, 0):
            if end is None or had(piece) > end - start:
                open(piece, "wb").close()
            limits = []
            if end:
                if not (left := end - start - had(piece)):
                    return
                # The size keeps out a mirror that sends everything instead.
                limits = ["--range", f"{end - left}-{end - 1}", "--max-filesize", str(left)]
            with open(piece, "ab") as out:
                # Gives up on a connection that stands still, as after sleep.
                code = subprocess.run(["curl", "--silent", "--show-error", "--fail", "--location", "--proto", "=https",
                                       "--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "60",
                                       *limits, url], stdout=out, check=False).returncode
            if code == 0 and (end is None or had(piece) == end - start):
                return
            if stop.wait(wait):
                break
        raise OSError(f"Download failed, curl said {code}")

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(fetch, piece) for piece in pieces]
        try:
            left = jobs
            while left:
                done, left = concurrent.futures.wait(jobs, 2, concurrent.futures.FIRST_EXCEPTION)
                for job in done:
                    job.result()
                if size and sys.stderr.isatty():
                    print(f"\\r{sum(map(had, pieces)) * 100 // size}%", end="", file=sys.stderr, flush=True)
        finally:
            stop.set()
            pool.shutdown(wait=False, cancel_futures=True)
    with open(path + ".whole", "wb") as whole:
        for piece in pieces:
            with open(piece, "rb") as part:
                shutil.copyfileobj(part, whole, 1 << 20)
    os.replace(path + ".whole", path)
    for piece in pieces:
        os.remove(piece)
    return path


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
        ("import hashlib\n", "import concurrent.futures\nimport hashlib\n"),
        ("import shutil\n", "import shutil\nimport subprocess\nimport sys\n")],
    f"{SERVICES}/user_manager.py": [
        # No icon for it. Other apps need it to choose people, see android-windows.
        ('        "com.google.android.gms",\n', '        "com.google.android.contacts",\n        "com.google.android.gms",\n'),
        # Goes to the window if the app is open already.
        ('"Exec", f"waydroid app launch {packageName}")',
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
