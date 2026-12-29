#!/usr/bin/python3 -I
"""Light the bottom screen in Game Mode before anyone has signed in to Steam.

Runs inside the image. The bottom screen stays dark until Armada Control reports
that Steam isn't locked, so that nobody can use it past Steam's lock screen. It
waited for the services that Steam only starts after signing in, so there was no
keyboard to sign in with.

Steam shows its lock screen at startup only if it is set to lock on wake, and does
so before signing in. So without that setting, or once the lock screen is there,
Armada Control can start to report.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/")
CONTROL = ROOT / "usr/share/decky-plugins/armada-control/dist/index.js"

OLD = """    Promise.resolve(window.App?.WaitForServicesInitialized?.())
        .catch(() => { })
        .then(() => {
        if (!stopped)
            timer = window.setInterval(tick, 250);
"""
NEW = """    let early;
    const lockIsKnown = new Promise((resolve) => {
        early = window.setInterval(() => {
            const store = window.securitystore;
            if (store?.m_Settings && (!store.m_Settings.bLockOnWake || store.IsLockScreenActive?.()))
                resolve();
        }, 250);
    });
    Promise.race([lockIsKnown, window.App?.WaitForServicesInitialized?.()])
        .catch(() => { })
        .then(() => {
        window.clearInterval(early);
        if (!stopped)
            timer = window.setInterval(tick, 250);
"""


def main():
    text = CONTROL.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        sys.exit(f"{CONTROL} changed: check that the bottom screen is on while signing in to Steam")
    CONTROL.write_text(text.replace(OLD, NEW), encoding="utf-8")


if __name__ == "__main__":
    main()
