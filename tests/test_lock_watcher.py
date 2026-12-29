"""The bottom screen in Game Mode: when Armada Control reports that Steam isn't locked."""

import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
PATCH = REPO / "build/unlock-before-sign-in.py"

# From Armada Control, as it is built for 20261109.
WATCHER = r"""
const RESUME_LOCK_GRACE_MS = 5000;
function registerLockWatcher() {
    let sent;
    let busy = false;
    let lockPending = false;
    let resumedAt;
    let timer;
    let stopped = false;
    const tick = () => {
        const store = window.securitystore;
        if (busy || !store?.IsLockScreenActive)
            return;
        const active = !!store.IsLockScreenActive();
        const suspending = !!window.SuspendResumeStore?.suspending;
        // Lock before sleeping: on wake the bottom screen lights before Steam shows its lock screen.
        if (suspending && store.m_Settings?.bLockOnWake && store.m_Settings?.strPIN) {
            lockPending = true;
            resumedAt = undefined;
        }
        if (active)
            lockPending = false;
        if (lockPending && !suspending) {
            resumedAt ?? (resumedAt = Date.now());
            if (Date.now() - resumedAt > RESUME_LOCK_GRACE_MS)
                lockPending = false;
        }
        const locked = active || lockPending;
        if (locked === sent)
            return;
        busy = true;
        setCompanionLocked(locked)
            .then(() => { sent = locked; })
            .catch(() => { })
            .finally(() => { busy = false; });
    };
    // gamescope keeps the bottom screen locked until the first report; an early
    // "unlocked" would beat the lock screen Steam shows on start.
    Promise.resolve(window.App?.WaitForServicesInitialized?.())
        .catch(() => { })
        .then(() => {
        if (!stopped)
            timer = window.setInterval(tick, 250);
    });
    return () => {
        stopped = true;
        window.clearInterval(timer);
    };
}
"""

# A clock that runs at once, and the parts of Steam that the watcher looks at.
STEAM = r"""
const reports = [];
const setCompanionLocked = (locked) => { reports.push(locked); return Promise.resolve(); };
const timers = new Map();
let now = 0, last = 0, signedIn;
Date.now = () => now;
globalThis.window = {
    setInterval: (run) => { timers.set(++last, run); return last; },
    clearInterval: (id) => timers.delete(id),
    App: { WaitForServicesInitialized: () => new Promise((resolve) => { signedIn = resolve; }) },
};
let locked = false;
const settings = (lock) => { window.securitystore = {
    m_Settings: lock === undefined ? undefined : { bLockOnWake: lock, strPIN: lock ? "123456" : "" },
    IsLockScreenActive: () => locked,
}; };
const pass = async () => {
    for (let i = 0; i < 8; i++) {
        now += 250;
        for (const run of [...timers.values()]) run();
        await new Promise((resolve) => setImmediate(resolve));
    }
};
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class LockWatcher(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.control = self.root / "usr/share/decky-plugins/armada-control/dist/index.js"
        self.control.parent.mkdir(parents=True)
        self.control.write_text(WATCHER)

    def patch(self):
        return subprocess.run([PATCH, self.root], capture_output=True, text=True)

    def reports(self, steps, patched=True):
        """What was reported after each step."""
        if patched:
            self.assertEqual(self.patch().returncode, 0)
        script = f"""{STEAM}{self.control.read_text()}
        (async () => {{
            const seen = [];
            const look = async () => {{ await pass(); seen.push([...reports]); }};
            {steps}
            console.log(JSON.stringify([seen, timers.size]));
        }})();"""
        out = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout
        seen, self.timers = json.loads(out)
        return seen

    def test_armada_waits_for_the_sign_in(self):
        steps = "settings(false); registerLockWatcher(); await look(); signedIn(true); await look();"
        self.assertEqual(self.reports(steps, patched=False), [[], [False]])

    def test_lit_before_the_sign_in(self):
        steps = "settings(false); registerLockWatcher(); await look(); signedIn(true); await look();"
        self.assertEqual(self.reports(steps), [[False], [False]])
        self.assertEqual(self.timers, 1)

    def test_dark_until_steam_knows_its_lock_setting(self):
        steps = "settings(undefined); registerLockWatcher(); await look(); settings(false); await look();"
        self.assertEqual(self.reports(steps), [[], [False]])

    def test_dark_behind_the_lock_screen(self):
        steps = """settings(true); registerLockWatcher(); await look();
            locked = true; await look();
            locked = false; await look();"""
        self.assertEqual(self.reports(steps), [[], [True], [True, False]])

    def test_the_sign_in_still_counts(self):
        steps = "settings(true); registerLockWatcher(); await look(); signedIn(true); await look();"
        self.assertEqual(self.reports(steps), [[], [False]])
        self.assertEqual(self.timers, 1)

    def test_stops(self):
        steps = "settings(false); const stop = registerLockWatcher(); stop(); await look();"
        self.assertEqual(self.reports(steps), [[]])
        self.assertEqual(self.timers, 0)

    def test_a_changed_armada_stops_the_build(self):
        self.control.write_text("something else")
        self.assertIn("changed", self.patch().stderr)


if __name__ == "__main__":
    unittest.main()
